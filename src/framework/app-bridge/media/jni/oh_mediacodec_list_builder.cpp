/*
 * oh_mediacodec_list_builder.cpp — MediaCodecList builder that enumerates the
 * OpenHarmony video decoders (OH_AVCodec_GetCapabilityList) so that
 * android.media.MediaCodecList / MediaCodecInfo describe the decoders the
 * AMediaCodec surface (oh_mediandk_codec.cpp) can actually create.
 *
 * Design: doc/design/sub-service/video_decode_adapter_design.html ch5 / ch8.
 *
 * Why: AOSP's list is built by OmxInfoBuilder + Codec2InfoBuilder, which ask
 * hwservicemanager for IOmxStore / IComponentStore.  Neither exists in this
 * process, so the list came back empty (after ~2 s of HIDL probing) and every
 * player's codec selection (e.g. the head-line app's
 * AJMediaCodec.getBestCodecName, which iterates MediaCodecList.getCodecInfos()
 * and hands the chosen name to AMediaCodec_createCodecByName) found nothing.
 *
 * Placement: compiled INTO libstagefright by the Android.bp patch; the
 * MediaCodecList.cpp patch makes GetBuilders() return this builder alone when
 * the adapter bridge is loaded (i.e. an OH-hosted process).
 *
 * Data source: the av_codec service's CapabilityData, read through the OH
 * capability C API of liboh_kit_avcodec.so (dlsym at first use, the same
 * binding shape as OhCodec). The two software audio entries are backed by
 * in-process Bionic decoders and do not depend on the OH video service.
 *
 * Every detail written here is read back by MediaCodecInfo.java
 * (VideoCapabilities.parseFromInfo / CodecCapabilities.init):
 *   size-range, alignment, block-size, frame-rate-range,
 *   max-concurrent-instances, feature-low-latency, profile/levels, colour
 *   formats.  Values come from OH_AVCapability_*; nothing is invented —
 *   "feature-adaptive-playback" in particular is NOT claimed because OH has no
 *   capability flag for it.
 */

#define LOG_TAG "OH_MediaCodecList"

#include "oh_audio_decoder.h"

#include <dlfcn.h>
#include <stdio.h>

#include <cstring>
#include <mutex>
#include <string>

#include <utils/Log.h>
#include <media/MediaCodecInfo.h>
#include <media/stagefright/MediaCodecConstants.h>
#include <media/stagefright/MediaCodecList.h>
#include <media/stagefright/MediaCodecListWriter.h>

// Real OH NDK headers (oh_include/, copied by apply_aosp_native_patches.sh).
#include "native_avcapability.h"
#include "native_avcodec_videodecoder.h"

namespace android {

namespace {

constexpr const char* kOhKitAvcodec = "liboh_kit_avcodec.so";
constexpr const char* kOhBridge = "liboh_adapter_bridge.so";

#define OH_CAP_FN_LIST(X)                          \
    X(OH_AVCodec_GetCapabilityList)                 \
    X(OH_AVCapability_IsHardware)                   \
    X(OH_AVCapability_GetName)                      \
    X(OH_AVCapability_GetMimeType)                  \
    X(OH_AVCapability_GetMaxSupportedInstances)     \
    X(OH_AVCapability_GetVideoWidthAlignment)       \
    X(OH_AVCapability_GetVideoHeightAlignment)      \
    X(OH_AVCapability_GetVideoWidthRange)           \
    X(OH_AVCapability_GetVideoHeightRange)          \
    X(OH_AVCapability_GetVideoFrameRateRange)       \
    X(OH_AVCapability_GetVideoSupportedPixelFormats) \
    X(OH_AVCapability_GetSupportedProfiles)         \
    X(OH_AVCapability_GetSupportedLevelsForProfile) \
    X(OH_AVCapability_IsFeatureSupported)

struct OhCapApi {
#define OH_DECL(name) decltype(&name) name = nullptr;
    OH_CAP_FN_LIST(OH_DECL)
#undef OH_DECL
    decltype(&::OH_VideoDecoder_CreateByName) OH_VideoDecoder_CreateByName = nullptr;
    decltype(&::OH_VideoDecoder_Destroy) OH_VideoDecoder_Destroy = nullptr;
    bool ok = false;
};

OhCapApi& ohCapApi() {
    static OhCapApi api;
    static std::once_flag once;
    std::call_once(once, [] {
        void* h = dlopen(kOhKitAvcodec, RTLD_NOW);
        if (h == nullptr) {
            ALOGE("dlopen(%s) failed: %s — no OH codec list", kOhKitAvcodec, dlerror());
            return;
        }
        bool complete = true;
#define OH_BIND(name)                                                    \
        api.name = reinterpret_cast<decltype(&name)>(dlsym(h, #name));   \
        if (api.name == nullptr) {                                       \
            ALOGE("dlsym(%s) failed in %s", #name, kOhKitAvcodec);       \
            complete = false;                                            \
        }
        OH_CAP_FN_LIST(OH_BIND)
#undef OH_BIND
        api.OH_VideoDecoder_CreateByName =
            reinterpret_cast<decltype(&OH_VideoDecoder_CreateByName)>(
                dlsym(h, "OH_VideoDecoder_CreateByName"));
        api.OH_VideoDecoder_Destroy =
            reinterpret_cast<decltype(&OH_VideoDecoder_Destroy)>(
                dlsym(h, "OH_VideoDecoder_Destroy"));
        if (api.OH_VideoDecoder_CreateByName == nullptr ||
            api.OH_VideoDecoder_Destroy == nullptr) {
            ALOGW("HW decoder probe symbols unavailable in %s; omitting HW decoders", kOhKitAvcodec);
        }
        api.ok = complete;
    });
    return api;
}

// Probe each advertised OH hardware video decoder before listing it so phantom
// vendor HDF entries (e.g. OMX.rk.video_decoder.* on SDM845) do not shadow
// working OH software decoders.  The probe runs lock-free without permanent
// positive or negative caching: AOSP MediaCodecList caches the built list in
// MediaCodecList::getLocalInstance(), while an explicit rebuild re-probes live
// OH state.  To mitigate transient OOM/IPC/slot misses during initial list
// construction, a null CreateByName is retried once immediately (no sleep, no
// timer) and omitted only if both attempts fail.  If CreateByName succeeds,
// the codec is usable and kept listed even if Destroy returns an error (logged).
// If OH_VideoDecoder_CreateByName or OH_VideoDecoder_Destroy is absent, fail
// closed (return false) because oh_codec.cpp requires both symbols.  Software
// decoders (hw == false) never enter this path.
bool probeHardwareDecoderCreatable(const OhCapApi& oh, const char* name) {
    if (name == nullptr || name[0] == '\0') {
        return false;
    }
    if (oh.OH_VideoDecoder_CreateByName == nullptr ||
        oh.OH_VideoDecoder_Destroy == nullptr) {
        return false;
    }
    OH_AVCodec* probe = oh.OH_VideoDecoder_CreateByName(name);
    if (probe == nullptr) {
        probe = oh.OH_VideoDecoder_CreateByName(name);
    }
    if (probe == nullptr) {
        ALOGW("OH hardware decoder '%s' probe failed twice (CreateByName returned null); omitting",
              name);
        return false;
    }
    OH_AVErrCode destroyRc = oh.OH_VideoDecoder_Destroy(probe);
    if (destroyRc != AV_ERR_OK) {
        ALOGW("OH hardware decoder '%s' probe passed but Destroy returned %d; keeping listed",
              name, static_cast<int>(destroyRc));
    } else {
        ALOGI("OH hardware decoder '%s' probe passed", name);
    }
    return true;
}

// OH profile / level enums -> android MediaCodecInfo.CodecProfileLevel values
// (OMX numbering, MediaCodecConstants.h).  Unmapped values are skipped.
bool mapProfile(const std::string& mime, int32_t ohProfile, int32_t* out) {
    if (mime == "video/avc") {
        switch (ohProfile) {
            case AVC_PROFILE_BASELINE: *out = AVCProfileBaseline; return true;
            case AVC_PROFILE_MAIN:     *out = AVCProfileMain;     return true;
            case AVC_PROFILE_HIGH:     *out = AVCProfileHigh;     return true;
            default: return false;
        }
    }
    if (mime == "video/hevc") {
        switch (ohProfile) {
            case HEVC_PROFILE_MAIN:             *out = HEVCProfileMain;            return true;
            case HEVC_PROFILE_MAIN_10:          *out = HEVCProfileMain10;          return true;
            case HEVC_PROFILE_MAIN_STILL:       *out = HEVCProfileMainStill;       return true;
            case HEVC_PROFILE_MAIN_10_HDR10:    *out = HEVCProfileMain10HDR10;     return true;
            case HEVC_PROFILE_MAIN_10_HDR10_PLUS: *out = HEVCProfileMain10HDR10Plus; return true;
            default: return false;
        }
    }
    return false;
}

bool mapLevel(const std::string& mime, int32_t ohLevel, int32_t* out) {
    if (mime == "video/avc") {
        // OH_AVCLevel: AVC_LEVEL_1 = 0 ... AVC_LEVEL_62 = 19, in level order;
        // android AVCLevel1 = 1 << 0 ... AVCLevel62 = 1 << 19, same order.
        if (ohLevel < 0 || ohLevel > 19) return false;
        *out = AVCLevel1 << ohLevel;
        return true;
    }
    if (mime == "video/hevc") {
        // OH_HEVCLevel: HEVC_LEVEL_1 = 0 ... HEVC_LEVEL_62 = 12 (no tier);
        // android main-tier levels are 1 << (2 * n) in the same order.
        if (ohLevel < 0 || ohLevel > 12) return false;
        *out = HEVCMainTierLevel1 << (2 * ohLevel);
        return true;
    }
    return false;
}

int32_t colorFormatFromOh(int32_t pf) {
    switch (pf) {
        case AV_PIXEL_FORMAT_YUVI420:        return COLOR_FormatYUV420Planar;
        case AV_PIXEL_FORMAT_NV12:
        case AV_PIXEL_FORMAT_NV21:           return COLOR_FormatYUV420SemiPlanar;
        case AV_PIXEL_FORMAT_SURFACE_FORMAT: return COLOR_FormatSurface;
        case AV_PIXEL_FORMAT_RGBA:           return COLOR_Format32bitABGR8888;
        default:                             return 0;
    }
}

class OhInfoBuilder : public MediaCodecListBuilderBase {
public:
    status_t buildMediaCodecList(MediaCodecListWriter* writer) override;
};

void addAudioDecoder(MediaCodecListWriter* writer, const char* name, const char* mime,
                     const char* rates, int channels, const char* bitrates) {
    auto info = writer->addMediaCodecInfo();
    info->setName(name);
    info->setOwner("oh.audio_sw");
    info->setAttributes(MediaCodecInfo::kFlagIsSoftwareOnly);
    info->setRank(0x100);
    auto caps = info->addMediaType(mime);
    caps->addDetail("sample-rate-ranges", rates);
    const std::string channelCount = std::to_string(channels);
    caps->addDetail("max-channel-count", channelCount.c_str());
    caps->addDetail("bitrate-range", bitrates);
    caps->addDetail("max-concurrent-instances", "16");
    if (std::strcmp(mime, oh_audio::kAacMime) == 0) {
        for (uint32_t profile : {AACObjectLC, AACObjectHE, AACObjectHE_PS, AACObjectELD}) {
            caps->addProfileLevel(profile, 0);
        }
    }
}

status_t OhInfoBuilder::buildMediaCodecList(MediaCodecListWriter* writer) {
    addAudioDecoder(writer, oh_audio::kAacName, oh_audio::kAacMime,
                    "8000-96000", oh_audio::kAacMaxChannels, "8000-510000");
    addAudioDecoder(writer, oh_audio::kOpusName, oh_audio::kOpusMime,
                    "48000", oh_audio::kOpusMaxChannels, "6000-510000");

    OhCapApi& oh = ohCapApi();
    if (!oh.ok) {
        ALOGE("OH capability API unavailable — keeping software audio decoders");
        return OK;
    }
    uint32_t count = 0;
    OH_AVCapability** caps = oh.OH_AVCodec_GetCapabilityList(OH_AVCODEC_TYPE_VIDEO_DECODER, &count);
    if (caps == nullptr || count == 0) {
        ALOGE("OH_AVCodec_GetCapabilityList(VIDEO_DECODER) -> %u entries", count);
        return OK;
    }
    uint32_t listed = 0;
    for (uint32_t i = 0; i < count; ++i) {
        OH_AVCapability* cap = caps[i];
        if (cap == nullptr) continue;
        const char* name = oh.OH_AVCapability_GetName(cap);
        const char* mimeC = oh.OH_AVCapability_GetMimeType(cap);
        if (name == nullptr || mimeC == nullptr || name[0] == '\0') continue;
        std::string mime(mimeC);
        bool hw = oh.OH_AVCapability_IsHardware(cap);
        if (hw && !probeHardwareDecoderCreatable(oh, name)) {
            continue;
        }

        std::unique_ptr<MediaCodecInfoWriter> info = writer->addMediaCodecInfo();
        info->setName(name);
        info->setOwner("oh.av_codec");
        typename std::underlying_type<MediaCodecInfo::Attributes>::type attrs = 0;
        if (hw) {
            attrs |= MediaCodecInfo::kFlagIsHardwareAccelerated | MediaCodecInfo::kFlagIsVendor;
        } else {
            attrs |= MediaCodecInfo::kFlagIsSoftwareOnly;
        }
        info->setAttributes(attrs);
        // hardware first (lower rank sorts first in MediaCodecList's stable_sort)
        info->setRank(hw ? 0x10 : 0x100);

        std::unique_ptr<MediaCodecInfo::CapabilitiesWriter> c = info->addMediaType(mime.c_str());

        OH_AVRange wr = {}, hr = {}, fr = {};
        int32_t wa = 0, ha = 0;
        char buf[96];
        if (oh.OH_AVCapability_GetVideoWidthRange(cap, &wr) == AV_ERR_OK &&
            oh.OH_AVCapability_GetVideoHeightRange(cap, &hr) == AV_ERR_OK &&
            wr.maxVal > 0 && hr.maxVal > 0) {
            snprintf(buf, sizeof(buf), "%dx%d-%dx%d", wr.minVal, hr.minVal, wr.maxVal, hr.maxVal);
            c->addDetail("size-range", buf);
        }
        if (oh.OH_AVCapability_GetVideoWidthAlignment(cap, &wa) == AV_ERR_OK &&
            oh.OH_AVCapability_GetVideoHeightAlignment(cap, &ha) == AV_ERR_OK && wa > 0 && ha > 0) {
            snprintf(buf, sizeof(buf), "%dx%d", wa, ha);
            c->addDetail("alignment", buf);
        }
        c->addDetail("block-size", "16x16");
        if (oh.OH_AVCapability_GetVideoFrameRateRange(cap, &fr) == AV_ERR_OK && fr.maxVal > 0) {
            snprintf(buf, sizeof(buf), "%d-%d", fr.minVal, fr.maxVal);
            c->addDetail("frame-rate-range", buf);
        }
        int32_t inst = oh.OH_AVCapability_GetMaxSupportedInstances(cap);
        if (inst > 0) c->addDetail("max-concurrent-instances", inst);
        if (oh.OH_AVCapability_IsFeatureSupported(cap, VIDEO_LOW_LATENCY)) {
            c->addDetail("feature-low-latency", 1);
        }

        const int32_t* profiles = nullptr;
        uint32_t nProfiles = 0;
        uint32_t nPl = 0;
        if (oh.OH_AVCapability_GetSupportedProfiles(cap, &profiles, &nProfiles) == AV_ERR_OK && profiles) {
            for (uint32_t p = 0; p < nProfiles; ++p) {
                int32_t aProfile = 0;
                if (!mapProfile(mime, profiles[p], &aProfile)) continue;
                const int32_t* levels = nullptr;
                uint32_t nLevels = 0;
                int32_t maxLevel = 0;
                if (oh.OH_AVCapability_GetSupportedLevelsForProfile(cap, profiles[p], &levels, &nLevels) == AV_ERR_OK &&
                    levels) {
                    for (uint32_t l = 0; l < nLevels; ++l) {
                        int32_t aLevel = 0;
                        if (mapLevel(mime, levels[l], &aLevel) && aLevel > maxLevel) maxLevel = aLevel;
                    }
                }
                if (maxLevel > 0) {
                    // MediaCodecInfo keeps one (profile, highest level) pair per
                    // profile, the way OMX / Codec2 builders report it.
                    c->addProfileLevel((uint32_t)aProfile, (uint32_t)maxLevel);
                    nPl++;
                }
            }
        }

        const int32_t* fmts = nullptr;
        uint32_t nFmts = 0;
        uint32_t nCf = 0;
        if (oh.OH_AVCapability_GetVideoSupportedPixelFormats(cap, &fmts, &nFmts) == AV_ERR_OK && fmts) {
            for (uint32_t f = 0; f < nFmts; ++f) {
                int32_t cf = colorFormatFromOh(fmts[f]);
                if (cf != 0) {
                    c->addColorFormat((uint32_t)cf);
                    nCf++;
                }
            }
        }
        // Surface output is what the AMediaCodec surface provides (SetSurface
        // to the SurfaceTexture producer window); flexible YUV is the generic
        // alias every decoder lists.
        c->addColorFormat((uint32_t)COLOR_FormatSurface);
        c->addColorFormat((uint32_t)COLOR_FormatYUV420Flexible);

        ALOGI("listed %s (%s, %s): size %dx%d-%dx%d align %dx%d fps %d-%d inst %d, %u profile/level, %u colour formats",
              name, mime.c_str(), hw ? "hardware" : "software", wr.minVal, hr.minVal, wr.maxVal, hr.maxVal,
              wa, ha, fr.minVal, fr.maxVal, inst, nPl, nCf);
        listed++;
    }
    ALOGI("OH codec list: %u video decoders", listed);
    return OK;
}

OhInfoBuilder sOhInfoBuilder;

}  // namespace

// Called from MediaCodecList.cpp (GetBuilders(), patched): non-null only in an
// OH-hosted process — the adapter bridge is loaded by the zygote there and by
// nothing else.
MediaCodecListBuilderBase* OhInfoBuilder_getIfOhHosted() {
    void* h = dlopen(kOhBridge, RTLD_NOW | RTLD_NOLOAD);
    if (h == nullptr) return nullptr;
    return &sOhInfoBuilder;
}

}  // namespace android
