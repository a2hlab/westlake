/*
 * oh_media_codec.cpp
 *
 * Unified MediaCodecList + MediaCodec JNI bridge:
 *   - MediaCodecList: enumerates real OH hardware video decoders via
 *     liboh_kit_avcodec.so (OH_AVCodec_GetCapabilityList) PLUS real FFmpeg
 *     software audio decoders (AAC, MP3, Opus, Vorbis, FLAC, AMR-NB, AMR-WB).
 *   - MediaCodec:
 *       - Audio decoders ("audio/" or "c2.oh.*"): real FFmpeg libavcodec +
 *         libswresample decoding to interleaved S16LE PCM (sync + async).
 *       - Video decoders ("video/" or "OH.Media.Codec.*"): delegates directly
 *         to libmediandk.so (AMediaCodec_* -> android::MediaCodec -> OhCodec ->
 *         OH_VideoDecoder), preserving full OH hardware decode & oh_anw_wrap
 *         Surface rendering.
 */

#include "oh_media_bridge_common.h"
#include "oh_avc_encoder.h"

#include <android/native_window.h>
#include <dlfcn.h>
#include <media/NdkMediaCodec.h>
#include <media/NdkMediaError.h>
#include <media/NdkMediaFormat.h>
#include <stdio.h>
#include <string.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

static const char* kTag = "OH_MediaCodec";

namespace oh_media {

namespace {

// ============================================================================
// Part 1: OH_AVCapability dynamic bindings (for MediaCodecList video codecs)
// ============================================================================

struct OH_AVCapability;
struct OH_AVCodec;
struct OH_AVRange {
    int32_t minVal;
    int32_t maxVal;
};

struct OhCapApi {
    OH_AVCapability* (*GetCapability)(const char* mime, bool isEncoder) = nullptr;
    OH_AVCapability* (*GetCapabilityByCategory)(const char* mime, bool isEncoder, int category) = nullptr;
    bool (*IsHardware)(OH_AVCapability*) = nullptr;
    const char* (*GetName)(OH_AVCapability*) = nullptr;
    int32_t (*GetMaxSupportedInstances)(OH_AVCapability*) = nullptr;
    int32_t (*GetVideoWidthAlignment)(OH_AVCapability*, int32_t*) = nullptr;
    int32_t (*GetVideoHeightAlignment)(OH_AVCapability*, int32_t*) = nullptr;
    int32_t (*GetVideoWidthRange)(OH_AVCapability*, OH_AVRange*) = nullptr;
    int32_t (*GetVideoHeightRange)(OH_AVCapability*, OH_AVRange*) = nullptr;
    int32_t (*GetVideoFrameRateRange)(OH_AVCapability*, OH_AVRange*) = nullptr;
    OH_AVCodec* (*VideoDecoderCreateByName)(const char* name) = nullptr;
    int32_t (*VideoDecoderDestroy)(OH_AVCodec* codec) = nullptr;
    bool ok = false;
};

OhCapApi& ohCapApi() {
    static OhCapApi api;
    static std::once_flag once;
    std::call_once(once, [] {
        void* h = dlopen("liboh_kit_avcodec.so", RTLD_NOW);
        if (!h) {
            MBLOGW(kTag, "dlopen(liboh_kit_avcodec.so) failed: %s", dlerror());
            return;
        }
        api.GetCapability = reinterpret_cast<decltype(api.GetCapability)>(
            dlsym(h, "OH_AVCodec_GetCapability"));
        api.GetCapabilityByCategory = reinterpret_cast<decltype(api.GetCapabilityByCategory)>(
            dlsym(h, "OH_AVCodec_GetCapabilityByCategory"));
        api.IsHardware = reinterpret_cast<decltype(api.IsHardware)>(
            dlsym(h, "OH_AVCapability_IsHardware"));
        api.GetName = reinterpret_cast<decltype(api.GetName)>(
            dlsym(h, "OH_AVCapability_GetName"));
        api.GetMaxSupportedInstances = reinterpret_cast<decltype(api.GetMaxSupportedInstances)>(
            dlsym(h, "OH_AVCapability_GetMaxSupportedInstances"));
        api.GetVideoWidthAlignment = reinterpret_cast<decltype(api.GetVideoWidthAlignment)>(
            dlsym(h, "OH_AVCapability_GetVideoWidthAlignment"));
        api.GetVideoHeightAlignment = reinterpret_cast<decltype(api.GetVideoHeightAlignment)>(
            dlsym(h, "OH_AVCapability_GetVideoHeightAlignment"));
        api.GetVideoWidthRange = reinterpret_cast<decltype(api.GetVideoWidthRange)>(
            dlsym(h, "OH_AVCapability_GetVideoWidthRange"));
        api.GetVideoHeightRange = reinterpret_cast<decltype(api.GetVideoHeightRange)>(
            dlsym(h, "OH_AVCapability_GetVideoHeightRange"));
        api.GetVideoFrameRateRange = reinterpret_cast<decltype(api.GetVideoFrameRateRange)>(
            dlsym(h, "OH_AVCapability_GetVideoFrameRateRange"));
        api.VideoDecoderCreateByName = reinterpret_cast<decltype(api.VideoDecoderCreateByName)>(
            dlsym(h, "OH_VideoDecoder_CreateByName"));
        api.VideoDecoderDestroy = reinterpret_cast<decltype(api.VideoDecoderDestroy)>(
            dlsym(h, "OH_VideoDecoder_Destroy"));
        api.ok = (api.GetCapability != nullptr && api.GetName != nullptr);
    });
    return api;
}

// Probe each advertised OH hardware video decoder before listing it so phantom
// vendor HDF entries (e.g. OMX.rk.video_decoder.* on non-Rockchip devices) do
// not shadow working OH software decoders (OH.Media.Codec.Decoder.Video.*).
bool probeHardwareDecoderCreatable(const OhCapApi& api, const char* name) {
    if (!name || !name[0]) return false;
    if (!api.VideoDecoderCreateByName || !api.VideoDecoderDestroy) {
        MBLOGW(kTag, "HW decoder probe symbols absent; omitting HW decoder '%s'", name);
        return false;
    }
    OH_AVCodec* probe = api.VideoDecoderCreateByName(name);
    if (!probe) {
        probe = api.VideoDecoderCreateByName(name);
    }
    if (!probe) {
        MBLOGW(kTag, "OH hardware decoder '%s' probe failed; omitting so SW fallback wins", name);
        return false;
    }
    int32_t rc = api.VideoDecoderDestroy(probe);
    if (rc != 0) {
        MBLOGW(kTag, "OH hardware decoder '%s' probe Destroy rc=%d (keeping listed)", name, rc);
    }
    return true;
}

// Codec entry advertised in MediaCodecList.
struct CodecEntry {
    std::string name;
    std::string mime;
    bool isAudio = false;
    bool isEncoder = false;
    bool isHardware = false;
    int32_t minW = 64, maxW = 4096;
    int32_t minH = 64, maxH = 2160;
    int32_t alignW = 2, alignH = 2;
    int32_t minFps = 1, maxFps = 60;
    int32_t maxInstances = 16;
};

std::mutex gCodecListMu;
bool gCodecListBuilt = false;
std::vector<CodecEntry> gCodecs;

void ensureCodecListLocked() {
    if (gCodecListBuilt) return;
    gCodecListBuilt = true;

    // 1. Discover real OH video decoders via OH_AVCodec_GetCapability, probing
    //    hardware entries before listing and falling back to software category=1.
    auto& capApi = ohCapApi();
    static const char* kVideoMimes[] = {
        "video/avc",
        "video/hevc",
        "video/x-vnd.on2.vp8",
        "video/x-vnd.on2.vp9",
        "video/mp4v-es",
        "video/mpeg2",
    };
    auto tryAddVideoCap = [&](OH_AVCapability* cap, const char* mime) -> bool {
        if (!cap) return false;
        const char* cname = capApi.GetName(cap);
        if (!cname || !cname[0]) return false;
        bool isHw = capApi.IsHardware ? capApi.IsHardware(cap) : false;
        if (isHw && !probeHardwareDecoderCreatable(capApi, cname)) {
            return false;
        }
        for (const auto& existing : gCodecs) {
            if (!existing.isEncoder && existing.name == cname && existing.mime == mime) {
                return true;
            }
        }

        CodecEntry e;
        e.name = cname;
        e.mime = mime;
        e.isAudio = false;
        e.isEncoder = false;
        e.isHardware = isHw;
        if (capApi.GetMaxSupportedInstances) {
            int32_t mi = capApi.GetMaxSupportedInstances(cap);
            if (mi > 0) e.maxInstances = mi;
        }
        OH_AVRange r{};
        if (capApi.GetVideoWidthRange && capApi.GetVideoWidthRange(cap, &r) == 0 && r.maxVal > 0) {
            e.minW = std::max(16, r.minVal);
            e.maxW = r.maxVal;
        }
        if (capApi.GetVideoHeightRange && capApi.GetVideoHeightRange(cap, &r) == 0 && r.maxVal > 0) {
            e.minH = std::max(16, r.minVal);
            e.maxH = r.maxVal;
        }
        if (capApi.GetVideoWidthAlignment) {
            int32_t a = 2;
            if (capApi.GetVideoWidthAlignment(cap, &a) == 0 && a > 0) e.alignW = a;
        }
        if (capApi.GetVideoHeightAlignment) {
            int32_t a = 2;
            if (capApi.GetVideoHeightAlignment(cap, &a) == 0 && a > 0) e.alignH = a;
        }
        if (capApi.GetVideoFrameRateRange && capApi.GetVideoFrameRateRange(cap, &r) == 0 && r.maxVal > 0) {
            e.minFps = std::max(1, r.minVal);
            e.maxFps = r.maxVal;
        }
        MBLOGI(kTag, "Listed OH video decoder: %s (%s, %s)",
               e.name.c_str(), e.mime.c_str(), e.isHardware ? "hw" : "sw");
        gCodecs.push_back(std::move(e));
        return true;
    };
    if (capApi.ok) {
        for (const char* mime : kVideoMimes) {
            bool addedAny = false;
            if (capApi.GetCapabilityByCategory) {
                // Category 0 = HARDWARE, Category 1 = SOFTWARE.
                if (tryAddVideoCap(capApi.GetCapabilityByCategory(mime, false, 0), mime)) {
                    addedAny = true;
                }
                if (tryAddVideoCap(capApi.GetCapabilityByCategory(mime, false, 1), mime)) {
                    addedAny = true;
                }
            }
            if (!addedAny) {
                tryAddVideoCap(capApi.GetCapability(mime, false), mime);
            }
        }
    }

    // 2. Append our real FFmpeg audio decoders.
    struct AudioDef { const char* name; const char* mime; };
    static const AudioDef kAudioDefs[] = {
        {"c2.oh.aac.decoder",    "audio/mp4a-latm"},
        {"c2.oh.mp3.decoder",    "audio/mpeg"},
        {"c2.oh.opus.decoder",   "audio/opus"},
        {"c2.oh.vorbis.decoder", "audio/vorbis"},
        {"c2.oh.flac.decoder",   "audio/flac"},
        {"c2.oh.amrnb.decoder",  "audio/3gpp"},
        {"c2.oh.amrwb.decoder",  "audio/amr-wb"},
    };
    for (const auto& ad : kAudioDefs) {
        if (avcodec_find_decoder(mimeToAvCodecId(ad.mime)) != nullptr) {
            CodecEntry e;
            e.name = ad.name;
            e.mime = ad.mime;
            e.isAudio = true;
            e.isEncoder = false;
            e.isHardware = false;
            gCodecs.push_back(std::move(e));
        }
    }

    // 3. Append our real software H.264 encoder (AOSP Ittiam libavcenc).
    {
        CodecEntry e;
        e.name = "c2.oh.avc.encoder";
        e.mime = "video/avc";
        e.isAudio = false;
        e.isEncoder = true;
        e.isHardware = false;
        e.minW = 64;   e.maxW = 1920;
        e.minH = 64;   e.maxH = 1080;
        e.alignW = 2;  e.alignH = 2;
        e.minFps = 1;  e.maxFps = 60;
        e.maxInstances = 8;
        gCodecs.push_back(std::move(e));
    }

    MBLOGI(kTag, "MediaCodecList built: %zu total codecs", gCodecs.size());
}

// Cached JNI IDs for MediaCodecList / MediaCodecInfo / MediaCodec.
struct McJni {
    jclass capsCls = nullptr;
    jmethodID capsInit = nullptr;
    jclass legacyImplCls = nullptr;
    jmethodID legacyImplInit = nullptr;
    jclass profLevCls = nullptr;
    jmethodID profLevInit = nullptr;
    jfieldID profLevProfile = nullptr;
    jfieldID profLevLevel = nullptr;

    jclass codecInfoCls = nullptr;
    jmethodID codecInfoInit = nullptr;

    jclass codecCls = nullptr;
    jfieldID codecNativeCtx = nullptr;
    jmethodID codecPostEvent = nullptr;

    jclass bufInfoCls = nullptr;
    jfieldID biOffset = nullptr;
    jfieldID biSize = nullptr;
    jfieldID biPts = nullptr;
    jfieldID biFlags = nullptr;
    jmethodID biInit = nullptr;

    // RC-67: MediaCodec$CodecException for non-null CB_ERROR delivery.
    jclass codecExcCls = nullptr;
    jmethodID codecExcInit = nullptr;

    jclass stringCls = nullptr;
    jclass integerCls = nullptr;
    jmethodID intValue = nullptr;
    jclass longCls = nullptr;
    jmethodID longValue = nullptr;
    jclass floatCls = nullptr;
    jmethodID floatValue = nullptr;
    jclass byteBufferCls = nullptr;
    jmethodID bbOrder = nullptr;
    jmethodID bbSetPos = nullptr;
    jmethodID bbSetLim = nullptr;
    jclass byteOrderCls = nullptr;
    jmethodID boNativeOrder = nullptr;
};

McJni gMc;

jobject makeCodecCapabilities(JNIEnv* env, const CodecEntry& e, const std::string& mime) {
    jobject defMap = createHashMap(env);
    jobject infoMap = createHashMap(env);
    mapPutString(env, defMap, "mime", mime.c_str());
    mapPutString(env, infoMap, "mime", mime.c_str());

    char buf[128];
    snprintf(buf, sizeof(buf), "%d", e.maxInstances);
    mapPutString(env, infoMap, "max-concurrent-instances", buf);

    jintArray colFmts = nullptr;
    jobjectArray profLevs = nullptr;

    if (e.isAudio) {
        mapPutString(env, infoMap, "sample-rate-ranges", "8000-96000");
        mapPutString(env, infoMap, "max-channel-count", "8");
        mapPutString(env, infoMap, "bitrate-range", "1-1536000");
        colFmts = env->NewIntArray(0);
        if (mime == "audio/mp4a-latm") {
            static const int kAacProfs[] = {2, 5, 29, 39};  // LC, HE, HEv2, ELD
            profLevs = env->NewObjectArray(4, gMc.profLevCls, nullptr);
            for (int i = 0; i < 4; ++i) {
                jobject pl = env->NewObject(gMc.profLevCls, gMc.profLevInit);
                env->SetIntField(pl, gMc.profLevProfile, kAacProfs[i]);
                env->SetIntField(pl, gMc.profLevLevel, 0);
                env->SetObjectArrayElement(profLevs, i, pl);
                env->DeleteLocalRef(pl);
            }
        } else {
            profLevs = env->NewObjectArray(0, gMc.profLevCls, nullptr);
        }
    } else {
        snprintf(buf, sizeof(buf), "%dx%d-%dx%d", e.minW, e.minH, e.maxW, e.maxH);
        mapPutString(env, infoMap, "size-range", buf);
        snprintf(buf, sizeof(buf), "%dx%d", e.alignW, e.alignH);
        mapPutString(env, infoMap, "alignment", buf);
        mapPutString(env, infoMap, "block-size", "16x16");
        snprintf(buf, sizeof(buf), "%d-%d", e.minFps, e.maxFps);
        mapPutString(env, infoMap, "frame-rate-range", buf);
        if (e.isEncoder) {
            mapPutString(env, infoMap, "bitrate-range", "1-20000000");
            static const jint kEncCols[] = {
                0x7f420888,  // COLOR_FormatYUV420Flexible
                19,          // COLOR_FormatYUV420Planar (I420)
                21,          // COLOR_FormatYUV420SemiPlanar (NV12)
            };
            colFmts = env->NewIntArray(3);
            env->SetIntArrayRegion(colFmts, 0, 3, kEncCols);
        } else {
            mapPutString(env, infoMap, "bitrate-range", "1-100000000");
            static const jint kVideoCols[] = {
                0x7f420888,  // COLOR_FormatYUV420Flexible
                21,          // COLOR_FormatYUV420SemiPlanar (NV12)
                0x7f000789,  // COLOR_FormatSurface
            };
            colFmts = env->NewIntArray(3);
            env->SetIntArrayRegion(colFmts, 0, 3, kVideoCols);
        }

        if (mime == "video/avc") {
            static const int kAvcProfs[] = {1, 2, 8};  // Baseline, Main, High
            profLevs = env->NewObjectArray(3, gMc.profLevCls, nullptr);
            for (int i = 0; i < 3; ++i) {
                jobject pl = env->NewObject(gMc.profLevCls, gMc.profLevInit);
                env->SetIntField(pl, gMc.profLevProfile, kAvcProfs[i]);
                env->SetIntField(pl, gMc.profLevLevel, 65536 /* AVCLevel52 */);
                env->SetObjectArrayElement(profLevs, i, pl);
                env->DeleteLocalRef(pl);
            }
        } else if (mime == "video/hevc") {
            static const int kHevcProfs[] = {1, 2};  // Main, Main10
            profLevs = env->NewObjectArray(2, gMc.profLevCls, nullptr);
            for (int i = 0; i < 2; ++i) {
                jobject pl = env->NewObject(gMc.profLevCls, gMc.profLevInit);
                env->SetIntField(pl, gMc.profLevProfile, kHevcProfs[i]);
                env->SetIntField(pl, gMc.profLevLevel, 16384 /* HEVCMainTierLevel51 */);
                env->SetObjectArrayElement(profLevs, i, pl);
                env->DeleteLocalRef(pl);
            }
        } else {
            profLevs = env->NewObjectArray(0, gMc.profLevCls, nullptr);
        }
    }

    jobject legacyImpl = env->NewObject(gMc.legacyImplCls, gMc.legacyImplInit,
                                        profLevs, colFmts,
                                        e.isEncoder ? JNI_TRUE : JNI_FALSE,
                                        defMap, infoMap);
    jobject caps = nullptr;
    if (legacyImpl && !env->ExceptionCheck()) {
        caps = env->NewObject(gMc.capsCls, gMc.capsInit, legacyImpl);
    }
    if (env->ExceptionCheck()) {
        MBLOGE(kTag, "makeCodecCapabilities(%s, %s) threw Java exception", e.name.c_str(), mime.c_str());
        env->ExceptionClear();
        caps = nullptr;
    }

    if (legacyImpl) env->DeleteLocalRef(legacyImpl);
    if (profLevs) env->DeleteLocalRef(profLevs);
    if (colFmts) env->DeleteLocalRef(colFmts);
    if (defMap) env->DeleteLocalRef(defMap);
    if (infoMap) env->DeleteLocalRef(infoMap);
    return caps;
}

// --- MediaCodecList JNI methods ---

void MclNativeInit(JNIEnv*, jclass) {}

jint MclGetCodecCount(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    return static_cast<jint>(gCodecs.size());
}

jstring MclGetCodecName(JNIEnv* env, jclass, jint idx) {
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    if (idx < 0 || static_cast<size_t>(idx) >= gCodecs.size()) return nullptr;
    return env->NewStringUTF(gCodecs[idx].name.c_str());
}

jstring MclGetCanonicalName(JNIEnv* env, jclass clazz, jint idx) {
    return MclGetCodecName(env, clazz, idx);
}

jint MclGetAttributes(JNIEnv*, jclass, jint idx) {
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    if (idx < 0 || static_cast<size_t>(idx) >= gCodecs.size()) return 0;
    // FLAG_IS_ENCODER=1, FLAG_IS_VENDOR=2, FLAG_IS_SOFTWARE_ONLY=4, FLAG_IS_HARDWARE_ACCELERATED=8
    jint flags = gCodecs[idx].isHardware ? (2 | 8) : 4;
    if (gCodecs[idx].isEncoder) flags |= 1;
    return flags;
}

jobjectArray MclGetSupportedTypes(JNIEnv* env, jclass, jint idx) {
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    if (idx < 0 || static_cast<size_t>(idx) >= gCodecs.size()) {
        return env->NewObjectArray(0, gMc.stringCls, nullptr);
    }
    jobjectArray arr = env->NewObjectArray(1, gMc.stringCls, nullptr);
    jstring m = env->NewStringUTF(gCodecs[idx].mime.c_str());
    env->SetObjectArrayElement(arr, 0, m);
    env->DeleteLocalRef(m);
    return arr;
}

jobject MclGetCodecCapabilities(JNIEnv* env, jclass, jint idx, jstring jmime) {
    CodecEntry entry;
    {
        std::lock_guard<std::mutex> lk(gCodecListMu);
        ensureCodecListLocked();
        if (idx < 0 || static_cast<size_t>(idx) >= gCodecs.size()) return nullptr;
        entry = gCodecs[idx];
    }
    std::string mime = jstringToString(env, jmime);
    if (mime.empty()) mime = entry.mime;
    return makeCodecCapabilities(env, entry, mime);
}

jint MclGetSecurityModel(JNIEnv*, jclass, jint) {
    return 0;  // SECURITY_MODEL_SANDBOXED
}

jint MclFindCodecByName(JNIEnv* env, jclass, jstring jname) {
    std::string name = jstringToString(env, jname);
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    for (size_t i = 0; i < gCodecs.size(); ++i) {
        if (gCodecs[i].name == name) return static_cast<jint>(i);
    }
    return -1;
}

jobject MclGetGlobalSettings(JNIEnv* env, jclass) {
    return createHashMap(env);
}

// ============================================================================
// Part 2: MediaCodec dual backend (FFmpeg Audio + AMediaCodec/OhCodec Video)
// ============================================================================

constexpr jint kInfoTryAgainLater        = -1;
constexpr jint kInfoOutputFormatChanged  = -2;
constexpr jint kBufferFlagKeyFrame       = 1;
constexpr jint kBufferFlagCodecConfig    = 2;
constexpr jint kBufferFlagEndOfStream    = 4;

// MediaCodec.postEventFromNative event constants.
constexpr jint kEventCallback            = 1;
constexpr jint kCbInputAvailable         = 1;
constexpr jint kCbOutputAvailable        = 2;
constexpr jint kCbError                  = 3;
constexpr jint kCbOutputFormatChanged    = 4;

jobject makeDirectByteBufferNativeOrder(JNIEnv* env, void* ptr, size_t len,
                                        int pos = 0, int lim = -1) {
    if (!ptr || len == 0) return nullptr;
    jobject bb = env->NewDirectByteBuffer(ptr, static_cast<jlong>(len));
    if (!bb || env->ExceptionCheck()) return nullptr;
    jobject order = env->CallStaticObjectMethod(gMc.byteOrderCls, gMc.boNativeOrder);
    if (order) {
        jobject r = env->CallObjectMethod(bb, gMc.bbOrder, order);
        if (r) env->DeleteLocalRef(r);
        env->DeleteLocalRef(order);
    }
    if (lim >= 0 && lim <= static_cast<int>(len)) {
        jobject r1 = env->CallObjectMethod(bb, gMc.bbSetLim, lim);
        if (r1) env->DeleteLocalRef(r1);
    }
    if (pos > 0 && pos <= static_cast<int>(len)) {
        jobject r2 = env->CallObjectMethod(bb, gMc.bbSetPos, pos);
        if (r2) env->DeleteLocalRef(r2);
    }
    return bb;
}

jobject amediaFormatToHashMap(JNIEnv* env, AMediaFormat* amf) {
    jobject map = createHashMap(env);
    if (!map || !amf) return map;

    static const char* kStrKeys[] = {"mime", "language"};
    for (const char* k : kStrKeys) {
        const char* v = nullptr;
        if (AMediaFormat_getString(amf, k, &v) && v) {
            mapPutString(env, map, k, v);
        }
    }

    static const char* kIntKeys[] = {
        "width", "height", "stride", "slice-height", "color-format",
        "crop-left", "crop-top", "crop-right", "crop-bottom",
        "sample-rate", "channel-count", "pcm-encoding", "frame-rate",
        "bitrate", "max-input-size", "rotation-degrees",
        "color-standard", "color-range", "color-transfer",
        "aac-profile", "profile", "level", "is-adts",
        "sar-width", "sar-height", "display-width", "display-height",
    };
    for (const char* k : kIntKeys) {
        int32_t v = 0;
        if (AMediaFormat_getInt32(amf, k, &v)) {
            mapPutInt(env, map, k, v);
        }
    }

    int32_t cl = 0, ct = 0, cr = 0, cb = 0;
    if (AMediaFormat_getRect(amf, "crop", &cl, &ct, &cr, &cb)) {
        mapPutInt(env, map, "crop-left", cl);
        mapPutInt(env, map, "crop-top", ct);
        mapPutInt(env, map, "crop-right", cr);
        mapPutInt(env, map, "crop-bottom", cb);
    }

    int64_t dur = 0;
    if (AMediaFormat_getInt64(amf, "durationUs", &dur)) {
        mapPutLong(env, map, "durationUs", dur);
    }

    static const char* kBufKeys[] = {"csd-0", "csd-1", "csd-2"};
    for (const char* k : kBufKeys) {
        void* data = nullptr;
        size_t size = 0;
        if (AMediaFormat_getBuffer(amf, k, &data, &size) && data && size > 0) {
            mapPutByteBuffer(env, map, k, static_cast<const uint8_t*>(data), size);
        }
    }
    return map;
}

AMediaFormat* keysValuesToAMediaFormat(JNIEnv* env, jobjectArray keys, jobjectArray vals) {
    AMediaFormat* amf = AMediaFormat_new();
    if (!keys || !vals) return amf;
    jsize n = env->GetArrayLength(keys);
    for (jsize i = 0; i < n; ++i) {
        auto jk = static_cast<jstring>(env->GetObjectArrayElement(keys, i));
        jobject jv = env->GetObjectArrayElement(vals, i);
        if (!jk || !jv) {
            if (jk) env->DeleteLocalRef(jk);
            if (jv) env->DeleteLocalRef(jv);
            continue;
        }
        std::string key = jstringToString(env, jk);
        if (env->IsInstanceOf(jv, gMc.stringCls)) {
            std::string sv = jstringToString(env, static_cast<jstring>(jv));
            AMediaFormat_setString(amf, key.c_str(), sv.c_str());
        } else if (env->IsInstanceOf(jv, gMc.integerCls)) {
            jint iv = env->CallIntMethod(jv, gMc.intValue);
            AMediaFormat_setInt32(amf, key.c_str(), iv);
        } else if (env->IsInstanceOf(jv, gMc.longCls)) {
            jlong lv = env->CallLongMethod(jv, gMc.longValue);
            AMediaFormat_setInt64(amf, key.c_str(), lv);
        } else if (env->IsInstanceOf(jv, gMc.floatCls)) {
            jfloat fv = env->CallFloatMethod(jv, gMc.floatValue);
            AMediaFormat_setFloat(amf, key.c_str(), fv);
        } else if (env->IsInstanceOf(jv, gMc.byteBufferCls)) {
            std::vector<uint8_t> bytes;
            if (readJavaByteBuffer(env, jv, bytes) && !bytes.empty()) {
                AMediaFormat_setBuffer(amf, key.c_str(), bytes.data(), bytes.size());
            }
        }
        env->DeleteLocalRef(jk);
        env->DeleteLocalRef(jv);
    }
    return amf;
}

struct PendingAudioOut {
    std::vector<uint8_t> pcm;
    int64_t ptsUs = 0;
    int32_t flags = 0;
};

struct CodecCtx {
    std::mutex mu;
    std::condition_variable cv;

    jobject javaCodecRef = nullptr;  // GlobalRef to MediaCodec (for async callbacks)
    bool isAudio = false;
    bool isSwVideoEnc = false;
    bool createdByType = false;
    bool isEncoder = false;
    std::string initArg;
    std::string codecName;
    std::string mime;

    // --- Backend B: AMediaCodec (OH video decoder) ---
    AMediaCodec* amc = nullptr;
    bool asyncEnabled = false;

    // --- Backend C: In-process Software H.264 Encoder (AOSP Ittiam libavcenc) ---
    AvcSoftEncoder avcEnc;
    int encW = 320;
    int encH = 240;
    int encBitrate = 500000;
    int encFps = 30;
    int encIFrameInt = 1;
    int encColorFmt = 0x7f420888;
    int encStride = 0;
    int encSliceHeight = 0;

    bool isSwCodec() const { return isAudio || isSwVideoEnc; }

    // --- Backend A: FFmpeg Audio Decoder ---
    AVCodecID audioCodecId = AV_CODEC_ID_NONE;
    AVCodecContext* avDec = nullptr;
    SwrContext* swr = nullptr;
    int configuredSr = 44100;
    int configuredCh = 2;
    int outSr = 44100;
    int outCh = 2;
    std::vector<uint8_t> csd0;
    std::vector<uint8_t> csd1;
    bool formatChangedSent = false;
    bool formatChangedPending = false;
    bool audioStarted = false;

    static constexpr int kNumInBufs = 4;
    static constexpr int kNumOutBufs = 8;
    static constexpr size_t kBufCap = 262144;

    std::vector<std::vector<uint8_t>> inBufs;
    std::deque<int> freeIn;
    std::vector<std::vector<uint8_t>> outBufs;
    std::vector<int32_t> outBufSizes;
    std::deque<int> freeOut;
    std::deque<PendingAudioOut> readyOut;

    ~CodecCtx() {
        releaseAll();
    }

    void releaseAll() {
        AMediaCodec* localAmc = nullptr;
        jobject localRef = nullptr;
        {
            std::lock_guard<std::mutex> lk(mu);
            localAmc = amc;
            amc = nullptr;
            localRef = javaCodecRef;
            javaCodecRef = nullptr;
            closeAudioLocked();
        }
        if (localAmc) {
            AMediaCodec_delete(localAmc);
        }
        if (localRef) {
            JniEnvGuard guard;
            if (guard.valid()) guard.env()->DeleteGlobalRef(localRef);
        }
    }

    void closeAudioLocked() {
        if (swr) { swr_free(&swr); swr = nullptr; }
        if (avDec) { avcodec_free_context(&avDec); avDec = nullptr; }
        avcEnc.release();
        audioStarted = false;
        formatChangedSent = false;
        formatChangedPending = false;
        freeIn.clear();
        freeOut.clear();
        readyOut.clear();
    }

    bool openAudioDecoderLocked() {
        if (swr) { swr_free(&swr); swr = nullptr; }
        if (avDec) { avcodec_free_context(&avDec); avDec = nullptr; }

        const AVCodec* codec = avcodec_find_decoder(audioCodecId);
        if (!codec) {
            MBLOGE(kTag, "No FFmpeg audio decoder for codec_id=%d (%s)", audioCodecId, mime.c_str());
            return false;
        }
        avDec = avcodec_alloc_context3(codec);
        if (!avDec) return false;

        avDec->sample_rate = configuredSr > 0 ? configuredSr : 44100;
        ffSetDefaultChannels(avDec, configuredCh > 0 ? configuredCh : 2);

        // Attach extradata (csd-0; for Vorbis combine csd-0 + empty comment + csd-1 in Xiph format).
        std::vector<uint8_t> extra;
        if (audioCodecId == AV_CODEC_ID_VORBIS && !csd0.empty() && !csd1.empty()) {
            // Minimal valid Vorbis comment header packet (type 3 + "vorbis" + 0 vendor + 0 comments + framing).
            static const uint8_t kVorbisComment[] = {
                0x03, 'v', 'o', 'r', 'b', 'i', 's',
                0, 0, 0, 0,  0, 0, 0, 0,  0x01
            };
            auto pushLace = [&](size_t sz) {
                while (sz >= 255) { extra.push_back(255); sz -= 255; }
                extra.push_back(static_cast<uint8_t>(sz));
            };
            extra.push_back(2);
            pushLace(csd0.size());
            pushLace(sizeof(kVorbisComment));
            extra.insert(extra.end(), csd0.begin(), csd0.end());
            extra.insert(extra.end(), kVorbisComment, kVorbisComment + sizeof(kVorbisComment));
            extra.insert(extra.end(), csd1.begin(), csd1.end());
        } else if (!csd0.empty()) {
            extra = csd0;
        }

        if (!extra.empty()) {
            avDec->extradata = static_cast<uint8_t*>(
                av_mallocz(extra.size() + AV_INPUT_BUFFER_PADDING_SIZE));
            if (avDec->extradata) {
                memcpy(avDec->extradata, extra.data(), extra.size());
                avDec->extradata_size = static_cast<int>(extra.size());
            }
        }

        int rc = avcodec_open2(avDec, codec, nullptr);
        if (rc < 0) {
            char err[128] = {};
            av_strerror(rc, err, sizeof(err));
            MBLOGE(kTag, "avcodec_open2(%s) failed: %s", mime.c_str(), err);
            avcodec_free_context(&avDec);
            return false;
        }
        outSr = avDec->sample_rate > 0 ? avDec->sample_rate : configuredSr;
        outCh = ffGetChannels(avDec) > 0 ? ffGetChannels(avDec) : configuredCh;
        return true;
    }

    void ensureSwrLocked(const AVFrame* frame) {
        int inSr = frame->sample_rate > 0 ? frame->sample_rate : outSr;
        int inCh = ffGetChannels(frame) > 0 ? ffGetChannels(frame) : outCh;
        if (inSr <= 0) inSr = 44100;
        if (inCh <= 0) inCh = 2;
        if (!swr || inSr != outSr || inCh != outCh) {
            if (swr) swr_free(&swr);
            outSr = inSr;
            outCh = inCh;
            int64_t inLayout = ffGetChannelLayoutMask(frame);
            swr = ffAllocSwrToS16(outCh, outSr, inLayout, inCh,
                                  static_cast<AVSampleFormat>(frame->format), inSr);
            if (swr) swr_init(swr);
            if (!formatChangedSent) {
                formatChangedSent = true;
                formatChangedPending = true;
            }
        }
    }

    void drainAudioFramesLocked(int64_t fallbackPtsUs) {
        if (!avDec) return;
        AVFrame* frame = av_frame_alloc();
        if (!frame) return;
        while (avcodec_receive_frame(avDec, frame) == 0) {
            ensureSwrLocked(frame);
            if (swr && frame->nb_samples > 0) {
                int maxOut = static_cast<int>(
                    av_rescale_rnd(swr_get_delay(swr, outSr) + frame->nb_samples,
                                   outSr, outSr, AV_ROUND_UP));
                PendingAudioOut item;
                item.pcm.resize(static_cast<size_t>(maxOut) * outCh * 2);
                uint8_t* outPtr[1] = {item.pcm.data()};
                int got = swr_convert(swr, outPtr, maxOut,
                                      const_cast<const uint8_t**>(frame->extended_data),
                                      frame->nb_samples);
                if (got > 0) {
                    item.pcm.resize(static_cast<size_t>(got) * outCh * 2);
                    item.ptsUs = (frame->pts != AV_NOPTS_VALUE) ? frame->pts : fallbackPtsUs;
                    item.flags = 0;
                    readyOut.push_back(std::move(item));
                }
            }
            av_frame_unref(frame);
        }
        av_frame_free(&frame);
    }

    void postAsyncAudioEvents(JNIEnv* env) {
        if (!asyncEnabled || !javaCodecRef || !gMc.codecPostEvent) return;
        // Post output format changed / available outputs / available inputs.
        while (true) {
            int whatCb = 0;
            int idx = -1;
            jobject extraObj = nullptr;
            {
                std::lock_guard<std::mutex> lk(mu);
                if (!audioStarted) break;
                if (formatChangedPending) {
                    formatChangedPending = false;
                    whatCb = kCbOutputFormatChanged;
                } else if (!readyOut.empty() && !freeOut.empty()) {
                    idx = freeOut.front();
                    freeOut.pop_front();
                    PendingAudioOut item = std::move(readyOut.front());
                    readyOut.pop_front();
                    if (outBufs[idx].size() < item.pcm.size()) outBufs[idx].resize(item.pcm.size());
                    if (!item.pcm.empty()) memcpy(outBufs[idx].data(), item.pcm.data(), item.pcm.size());
                    outBufSizes[idx] = static_cast<int32_t>(item.pcm.size());
                    whatCb = kCbOutputAvailable;
                    extraObj = env->NewObject(gMc.bufInfoCls, gMc.biInit);
                    if (extraObj) {
                        env->SetIntField(extraObj, gMc.biOffset, 0);
                        env->SetIntField(extraObj, gMc.biSize, static_cast<jint>(item.pcm.size()));
                        env->SetLongField(extraObj, gMc.biPts, item.ptsUs);
                        env->SetIntField(extraObj, gMc.biFlags, item.flags);
                    }
                } else if (!freeIn.empty()) {
                    idx = freeIn.front();
                    freeIn.pop_front();
                    whatCb = kCbInputAvailable;
                } else {
                    break;
                }
            }
            if (whatCb == kCbOutputFormatChanged) {
                jobject map = createHashMap(env);
                if (isSwVideoEnc) {
                    mapPutString(env, map, "mime", "video/avc");
                    mapPutInt(env, map, "width", avcEnc.width());
                    mapPutInt(env, map, "height", avcEnc.height());
                    if (!avcEnc.csd0().empty()) {
                        mapPutByteBuffer(env, map, "csd-0",
                                         avcEnc.csd0().data(), avcEnc.csd0().size());
                    }
                    if (!avcEnc.csd1().empty()) {
                        mapPutByteBuffer(env, map, "csd-1",
                                         avcEnc.csd1().data(), avcEnc.csd1().size());
                    }
                } else {
                    mapPutString(env, map, "mime", "audio/raw");
                    mapPutInt(env, map, "sample-rate", outSr);
                    mapPutInt(env, map, "channel-count", outCh);
                    mapPutInt(env, map, "pcm-encoding", 2);
                }
                env->CallVoidMethod(javaCodecRef, gMc.codecPostEvent,
                                    kEventCallback, kCbOutputFormatChanged, 0, map);
                env->DeleteLocalRef(map);
            } else if (whatCb == kCbOutputAvailable) {
                env->CallVoidMethod(javaCodecRef, gMc.codecPostEvent,
                                    kEventCallback, kCbOutputAvailable, idx, extraObj);
                if (extraObj) env->DeleteLocalRef(extraObj);
            } else if (whatCb == kCbInputAvailable) {
                env->CallVoidMethod(javaCodecRef, gMc.codecPostEvent,
                                    kEventCallback, kCbInputAvailable, idx, nullptr);
            }
            if (env->ExceptionCheck()) env->ExceptionClear();
        }
    }
};

// --- AMediaCodec async callbacks (Backend B -> Java postEventFromNative) ---

void onAmcInputAvailable(AMediaCodec*, void* userdata, int32_t index) {
    auto* ctx = static_cast<CodecCtx*>(userdata);
    if (!ctx || !ctx->javaCodecRef) return;
    JniEnvGuard guard;
    if (!guard.valid()) return;
    JNIEnv* env = guard.env();
    env->CallVoidMethod(ctx->javaCodecRef, gMc.codecPostEvent,
                        kEventCallback, kCbInputAvailable, index, nullptr);
    if (env->ExceptionCheck()) env->ExceptionClear();
}

void onAmcOutputAvailable(AMediaCodec*, void* userdata, int32_t index,
                          AMediaCodecBufferInfo* bufferInfo) {
    auto* ctx = static_cast<CodecCtx*>(userdata);
    if (!ctx || !ctx->javaCodecRef || !bufferInfo) return;
    JniEnvGuard guard;
    if (!guard.valid()) return;
    JNIEnv* env = guard.env();
    jobject bi = env->NewObject(gMc.bufInfoCls, gMc.biInit);
    if (bi) {
        env->SetIntField(bi, gMc.biOffset, bufferInfo->offset);
        env->SetIntField(bi, gMc.biSize, bufferInfo->size);
        env->SetLongField(bi, gMc.biPts, bufferInfo->presentationTimeUs);
        env->SetIntField(bi, gMc.biFlags, bufferInfo->flags);
        env->CallVoidMethod(ctx->javaCodecRef, gMc.codecPostEvent,
                            kEventCallback, kCbOutputAvailable, index, bi);
        env->DeleteLocalRef(bi);
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
}

void onAmcFormatChanged(AMediaCodec*, void* userdata, AMediaFormat* format) {
    auto* ctx = static_cast<CodecCtx*>(userdata);
    if (!ctx || !ctx->javaCodecRef || !format) return;
    JniEnvGuard guard;
    if (!guard.valid()) return;
    JNIEnv* env = guard.env();
    jobject map = amediaFormatToHashMap(env, format);
    env->CallVoidMethod(ctx->javaCodecRef, gMc.codecPostEvent,
                        kEventCallback, kCbOutputFormatChanged, 0, map);
    if (map) env->DeleteLocalRef(map);
    if (env->ExceptionCheck()) env->ExceptionClear();
}

void onAmcError(AMediaCodec*, void* userdata, media_status_t error,
                int32_t actionCode, const char* detail) {
    auto* ctx = static_cast<CodecCtx*>(userdata);
    if (!ctx || !ctx->javaCodecRef) return;
    JniEnvGuard guard;
    if (!guard.valid()) return;
    JNIEnv* env = guard.env();
    // RC-67: MediaCodec.Callback.onError(@NonNull MediaCodec, @NonNull CodecException)
    // requires a non-null MediaCodec$CodecException; Chromium WebView immediately calls
    // e.getDiagnosticInfo() and crashes with NPE if obj is null.
    jobject exc = nullptr;
    if (gMc.codecExcCls && gMc.codecExcInit) {
        const char* msg = (detail && detail[0] != '\0') ? detail : "MediaCodec native error";
        jstring jmsg = env->NewStringUTF(msg);
        exc = env->NewObject(gMc.codecExcCls, gMc.codecExcInit,
                             static_cast<jint>(error), static_cast<jint>(actionCode), jmsg);
        if (jmsg) env->DeleteLocalRef(jmsg);
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            exc = nullptr;
        }
    }
    env->CallVoidMethod(ctx->javaCodecRef, gMc.codecPostEvent,
                        kEventCallback, kCbError, static_cast<jint>(error), exc);
    if (exc) env->DeleteLocalRef(exc);
    if (env->ExceptionCheck()) env->ExceptionClear();
}

CodecCtx* getMcCtx(JNIEnv* env, jobject thiz) {
    if (!gMc.codecNativeCtx) return nullptr;
    return reinterpret_cast<CodecCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gMc.codecNativeCtx)));
}

void setMcCtx(JNIEnv* env, jobject thiz, CodecCtx* ctx) {
    if (gMc.codecNativeCtx) {
        env->SetLongField(thiz, gMc.codecNativeCtx,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

bool matchAudioCodec(const std::string& arg, bool nameIsType, bool encoder,
                     std::string& outName, std::string& outMime, AVCodecID& outId) {
    if (encoder) return false;
    std::lock_guard<std::mutex> lk(gCodecListMu);
    ensureCodecListLocked();
    for (const auto& e : gCodecs) {
        if (!e.isAudio) continue;
        if ((nameIsType && e.mime == arg) || (!nameIsType && e.name == arg)) {
            outName = e.name;
            outMime = e.mime;
            outId = mimeToAvCodecId(e.mime);
            return outId != AV_CODEC_ID_NONE;
        }
    }
    return false;
}

bool matchSwVideoEncoder(const std::string& arg, bool nameIsType, bool encoder,
                         std::string& outName, std::string& outMime) {
    if ((nameIsType && encoder && arg == "video/avc") ||
        (!nameIsType && arg == "c2.oh.avc.encoder")) {
        outName = "c2.oh.avc.encoder";
        outMime = "video/avc";
        return true;
    }
    return false;
}

// --- MediaCodec JNI methods ---

void McNativeInit(JNIEnv*, jclass) {}

void McNativeSetup(JNIEnv* env, jobject thiz, jstring jname,
                   jboolean nameIsType, jboolean encoder, jint /*pid*/, jint /*uid*/) {
    std::string arg = jstringToString(env, jname);
    if (arg.empty()) {
        throwIllegalArgument(env, "Codec name/type is empty");
        return;
    }

    auto* ctx = new CodecCtx();
    ctx->initArg = arg;
    ctx->createdByType = (nameIsType == JNI_TRUE);
    ctx->isEncoder = (encoder == JNI_TRUE);
    ctx->javaCodecRef = env->NewGlobalRef(thiz);

    std::string aName, aMime;
    AVCodecID aId = AV_CODEC_ID_NONE;
    if (matchAudioCodec(arg, ctx->createdByType, ctx->isEncoder, aName, aMime, aId)) {
        ctx->isAudio = true;
        ctx->codecName = aName;
        ctx->mime = aMime;
        ctx->audioCodecId = aId;
        setMcCtx(env, thiz, ctx);
        MBLOGI(kTag, "MediaCodec setup (FFmpeg audio): %s (%s)", aName.c_str(), aMime.c_str());
        return;
    }

    std::string encName, encMime;
    if (matchSwVideoEncoder(arg, ctx->createdByType, ctx->isEncoder, encName, encMime)) {
        ctx->isSwVideoEnc = true;
        ctx->isEncoder = true;
        ctx->codecName = encName;
        ctx->mime = encMime;
        setMcCtx(env, thiz, ctx);
        MBLOGI(kTag, "MediaCodec setup (libavcenc H.264 sw encoder): %s (%s)",
               encName.c_str(), encMime.c_str());
        return;
    }

    // Video / OH hardware codec via libmediandk.so (AMediaCodec -> OhCodec).
    if (ctx->createdByType) {
        ctx->amc = ctx->isEncoder ? AMediaCodec_createEncoderByType(arg.c_str())
                                  : AMediaCodec_createDecoderByType(arg.c_str());
        ctx->mime = arg;
    } else {
        ctx->amc = AMediaCodec_createCodecByName(arg.c_str());
        ctx->codecName = arg;
    }
    if (!ctx->amc) {
        delete ctx;
        throwIOException(env, ("Failed to create MediaCodec: " + arg).c_str());
        return;
    }
    char* realName = nullptr;
    if (AMediaCodec_getName(ctx->amc, &realName) == AMEDIA_OK && realName) {
        ctx->codecName = realName;
        AMediaCodec_releaseName(ctx->amc, realName);
    }
    setMcCtx(env, thiz, ctx);
    MBLOGI(kTag, "MediaCodec setup (AMediaCodec/OH): arg=%s -> %s",
           arg.c_str(), ctx->codecName.c_str());
}

void McNativeConfigure(JNIEnv* env, jobject thiz, jobjectArray keys, jobjectArray vals,
                       jobject surface, jobject /*crypto*/, jobject /*descrambler*/, jint flags) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) { throwIllegalState(env, "MediaCodec released"); return; }

    if (ctx->isAudio) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        ctx->csd0.clear();
        ctx->csd1.clear();
        if (keys && vals) {
            jsize n = env->GetArrayLength(keys);
            for (jsize i = 0; i < n; ++i) {
                auto jk = static_cast<jstring>(env->GetObjectArrayElement(keys, i));
                jobject jv = env->GetObjectArrayElement(vals, i);
                if (jk && jv) {
                    std::string k = jstringToString(env, jk);
                    if (k == "sample-rate" && env->IsInstanceOf(jv, gMc.integerCls)) {
                        ctx->configuredSr = env->CallIntMethod(jv, gMc.intValue);
                    } else if (k == "channel-count" && env->IsInstanceOf(jv, gMc.integerCls)) {
                        ctx->configuredCh = env->CallIntMethod(jv, gMc.intValue);
                    } else if (k == "csd-0" && env->IsInstanceOf(jv, gMc.byteBufferCls)) {
                        readJavaByteBuffer(env, jv, ctx->csd0);
                    } else if (k == "csd-1" && env->IsInstanceOf(jv, gMc.byteBufferCls)) {
                        readJavaByteBuffer(env, jv, ctx->csd1);
                    }
                }
                if (jk) env->DeleteLocalRef(jk);
                if (jv) env->DeleteLocalRef(jv);
            }
        }
        if (!ctx->openAudioDecoderLocked()) {
            throwIllegalState(env, "Failed to open FFmpeg audio decoder");
            return;
        }
        MBLOGI(kTag, "Audio MediaCodec configured: %s sr=%d ch=%d csd0=%zu",
               ctx->codecName.c_str(), ctx->configuredSr, ctx->configuredCh, ctx->csd0.size());
        return;
    }

    if (ctx->isSwVideoEnc) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        ctx->encW = 320;
        ctx->encH = 240;
        ctx->encBitrate = 500000;
        ctx->encFps = 30;
        ctx->encIFrameInt = 1;
        ctx->encColorFmt = 0x7f420888;
        ctx->encStride = 0;
        ctx->encSliceHeight = 0;
        if (keys && vals) {
            jsize n = env->GetArrayLength(keys);
            for (jsize i = 0; i < n; ++i) {
                auto jk = static_cast<jstring>(env->GetObjectArrayElement(keys, i));
                jobject jv = env->GetObjectArrayElement(vals, i);
                if (jk && jv) {
                    std::string k = jstringToString(env, jk);
                    auto readIntOrFloat = [&](int& dst) {
                        if (env->IsInstanceOf(jv, gMc.integerCls)) {
                            dst = env->CallIntMethod(jv, gMc.intValue);
                        } else if (env->IsInstanceOf(jv, gMc.floatCls)) {
                            dst = static_cast<int>(env->CallFloatMethod(jv, gMc.floatValue));
                        }
                    };
                    if (k == "width") readIntOrFloat(ctx->encW);
                    else if (k == "height") readIntOrFloat(ctx->encH);
                    else if (k == "bitrate") readIntOrFloat(ctx->encBitrate);
                    else if (k == "frame-rate") readIntOrFloat(ctx->encFps);
                    else if (k == "i-frame-interval") readIntOrFloat(ctx->encIFrameInt);
                    else if (k == "color-format") readIntOrFloat(ctx->encColorFmt);
                    else if (k == "stride") readIntOrFloat(ctx->encStride);
                    else if (k == "slice-height") readIntOrFloat(ctx->encSliceHeight);
                }
                if (jk) env->DeleteLocalRef(jk);
                if (jv) env->DeleteLocalRef(jv);
            }
        }
        if (!ctx->avcEnc.init(ctx->encW, ctx->encH, ctx->encBitrate, ctx->encFps,
                              ctx->encIFrameInt, ctx->encColorFmt,
                              ctx->encStride, ctx->encSliceHeight)) {
            throwIllegalState(env, "Failed to initialize software H.264 encoder");
            return;
        }
        MBLOGI(kTag, "SW H.264 encoder configured: %dx%d bitrate=%d fps=%d fmt=0x%x sps=%zu pps=%zu",
               ctx->avcEnc.width(), ctx->avcEnc.height(), ctx->encBitrate, ctx->encFps,
               ctx->encColorFmt, ctx->avcEnc.csd0().size(), ctx->avcEnc.csd1().size());
        return;
    }

    if (!ctx->amc) { throwIllegalState(env, "AMediaCodec null"); return; }
    AMediaFormat* amf = keysValuesToAMediaFormat(env, keys, vals);
    ANativeWindow* anw = acquireSurfaceNativeWindow(env, surface);
    media_status_t st = AMediaCodec_configure(ctx->amc, amf, anw, nullptr,
                                              static_cast<uint32_t>(flags));
    if (anw) ANativeWindow_release(anw);
    AMediaFormat_delete(amf);
    if (st != AMEDIA_OK) {
        MBLOGE(kTag, "AMediaCodec_configure(%s, anw=%p) failed: %d",
               ctx->codecName.c_str(), anw, st);
        throwIllegalState(env, "AMediaCodec_configure failed");
    }
}

void McNativeStart(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) { throwIllegalState(env, "MediaCodec released"); return; }

    if (ctx->isSwCodec()) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            size_t inCap = CodecCtx::kBufCap;
            size_t outCap = CodecCtx::kBufCap;
            if (ctx->isSwVideoEnc) {
                size_t yuvBytes = static_cast<size_t>(std::max(16, ctx->avcEnc.stride())) *
                                  static_cast<size_t>(std::max(16, ctx->avcEnc.sliceHeight())) * 3 / 2;
                inCap = std::max<size_t>(CodecCtx::kBufCap, yuvBytes + 4096);
                outCap = std::max<size_t>(CodecCtx::kBufCap, yuvBytes);
            }
            ctx->inBufs.assign(CodecCtx::kNumInBufs, std::vector<uint8_t>(inCap));
            ctx->outBufs.assign(CodecCtx::kNumOutBufs, std::vector<uint8_t>(outCap));
            ctx->outBufSizes.assign(CodecCtx::kNumOutBufs, 0);
            ctx->freeIn.clear();
            ctx->freeOut.clear();
            ctx->readyOut.clear();
            for (int i = 0; i < CodecCtx::kNumInBufs; ++i) ctx->freeIn.push_back(i);
            for (int i = 0; i < CodecCtx::kNumOutBufs; ++i) ctx->freeOut.push_back(i);
            ctx->formatChangedSent = ctx->isSwVideoEnc;
            ctx->formatChangedPending = ctx->isSwVideoEnc;
            if (ctx->isSwVideoEnc && !ctx->avcEnc.headerAnnexB().empty()) {
                PendingAudioOut csdItem;
                csdItem.pcm = ctx->avcEnc.headerAnnexB();
                csdItem.ptsUs = 0;
                csdItem.flags = kBufferFlagCodecConfig;
                ctx->readyOut.push_back(std::move(csdItem));
            }
            ctx->audioStarted = true;
        }
        ctx->postAsyncAudioEvents(env);
        return;
    }

    if (!ctx->amc) { throwIllegalState(env, "AMediaCodec null"); return; }
    media_status_t st = AMediaCodec_start(ctx->amc);
    if (st != AMEDIA_OK) {
        MBLOGE(kTag, "AMediaCodec_start(%s) failed: %d", ctx->codecName.c_str(), st);
        throwIllegalState(env, "AMediaCodec_start failed");
    }
}

void McNativeStop(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwCodec()) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        ctx->audioStarted = false;
        ctx->readyOut.clear();
        return;
    }
    if (ctx->amc) AMediaCodec_stop(ctx->amc);
}

void McNativeFlush(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwCodec()) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            if (ctx->avDec) avcodec_flush_buffers(ctx->avDec);
            if (ctx->isSwVideoEnc) ctx->avcEnc.requestSyncFrame();
            ctx->readyOut.clear();
            ctx->freeIn.clear();
            ctx->freeOut.clear();
            for (int i = 0; i < CodecCtx::kNumInBufs; ++i) ctx->freeIn.push_back(i);
            for (int i = 0; i < CodecCtx::kNumOutBufs; ++i) ctx->freeOut.push_back(i);
        }
        ctx->postAsyncAudioEvents(env);
        return;
    }
    if (ctx->amc) AMediaCodec_flush(ctx->amc);
}

void McNativeReset(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwCodec()) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        ctx->closeAudioLocked();
        return;
    }
    if (ctx->amc) {
        AMediaCodec_delete(ctx->amc);
        ctx->amc = ctx->createdByType
            ? (ctx->isEncoder ? AMediaCodec_createEncoderByType(ctx->initArg.c_str())
                              : AMediaCodec_createDecoderByType(ctx->initArg.c_str()))
            : AMediaCodec_createCodecByName(ctx->initArg.c_str());
    }
}

void McNativeRelease(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (ctx) {
        setMcCtx(env, thiz, nullptr);
        delete ctx;
    }
}

void McNativeFinalize(JNIEnv* env, jobject thiz) {
    McNativeRelease(env, thiz);
}

jint McDequeueInputBuffer(JNIEnv* env, jobject thiz, jlong timeoutUs) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return kInfoTryAgainLater;
    if (ctx->isSwCodec()) {
        std::unique_lock<std::mutex> lk(ctx->mu);
        if (!ctx->audioStarted) return kInfoTryAgainLater;
        if (ctx->freeIn.empty() && timeoutUs > 0) {
            ctx->cv.wait_for(lk, std::chrono::microseconds(timeoutUs),
                             [&] { return !ctx->freeIn.empty() || !ctx->audioStarted; });
        }
        if (ctx->freeIn.empty()) return kInfoTryAgainLater;
        int idx = ctx->freeIn.front();
        ctx->freeIn.pop_front();
        return idx;
    }
    if (!ctx->amc) return kInfoTryAgainLater;
    return static_cast<jint>(AMediaCodec_dequeueInputBuffer(ctx->amc, timeoutUs));
}

void McQueueInputBuffer(JNIEnv* env, jobject thiz, jint index, jint offset, jint size,
                        jlong ptsUs, jint flags) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwVideoEnc) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            if (index < 0 || index >= static_cast<int>(ctx->inBufs.size())) return;
            const uint8_t* data = ctx->inBufs[index].data() + std::max(0, offset);
            size_t avail = (offset >= 0 && static_cast<size_t>(offset) < ctx->inBufs[index].size())
                ? (ctx->inBufs[index].size() - offset) : 0;
            size_t len = std::min<size_t>(std::max(0, size), avail);

            std::vector<AvcEncodedPacket> pkts;
            if (len > 0 && ctx->avcEnc.isInitialized()) {
                ctx->avcEnc.encodeFrame(data, len, ptsUs, pkts);
            }
            if (flags & kBufferFlagEndOfStream) {
                if (ctx->avcEnc.isInitialized()) {
                    ctx->avcEnc.flushEos(pkts);
                }
            }
            for (auto& p : pkts) {
                PendingAudioOut item;
                item.pcm = std::move(p.data);
                item.ptsUs = p.ptsUs;
                item.flags = 0;
                if (p.isKeyFrame) item.flags |= kBufferFlagKeyFrame;
                if (p.isCodecConfig) item.flags |= kBufferFlagCodecConfig;
                ctx->readyOut.push_back(std::move(item));
            }
            if (flags & kBufferFlagEndOfStream) {
                PendingAudioOut eosItem;
                eosItem.ptsUs = ptsUs;
                eosItem.flags = kBufferFlagEndOfStream;
                ctx->readyOut.push_back(std::move(eosItem));
            }
            ctx->freeIn.push_back(index);
        }
        ctx->cv.notify_all();
        ctx->postAsyncAudioEvents(env);
        return;
    }
    if (ctx->isAudio) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            if (index < 0 || index >= static_cast<int>(ctx->inBufs.size())) return;
            const uint8_t* data = ctx->inBufs[index].data() + std::max(0, offset);
            size_t avail = (offset >= 0 && static_cast<size_t>(offset) < ctx->inBufs[index].size())
                ? (ctx->inBufs[index].size() - offset) : 0;
            size_t len = std::min<size_t>(std::max(0, size), avail);

            if ((flags & kBufferFlagCodecConfig) && len > 0) {
                ctx->csd0.assign(data, data + len);
                if (!ctx->formatChangedSent) {
                    ctx->openAudioDecoderLocked();
                }
            } else {
                if (len > 0 && ctx->avDec) {
                    AVPacket* pkt = av_packet_alloc();
                    if (pkt && av_new_packet(pkt, static_cast<int>(len)) == 0) {
                        memcpy(pkt->data, data, len);
                        pkt->pts = ptsUs;
                        pkt->dts = ptsUs;
                        if (avcodec_send_packet(ctx->avDec, pkt) == 0) {
                            ctx->drainAudioFramesLocked(ptsUs);
                        }
                    }
                    if (pkt) av_packet_free(&pkt);
                }
                if (flags & kBufferFlagEndOfStream) {
                    if (ctx->avDec) {
                        avcodec_send_packet(ctx->avDec, nullptr);
                        ctx->drainAudioFramesLocked(ptsUs);
                    }
                    PendingAudioOut eosItem;
                    eosItem.ptsUs = ptsUs;
                    eosItem.flags = kBufferFlagEndOfStream;
                    ctx->readyOut.push_back(std::move(eosItem));
                }
            }
            ctx->freeIn.push_back(index);
        }
        ctx->cv.notify_all();
        ctx->postAsyncAudioEvents(env);
        return;
    }

    if (!ctx->amc) return;
    media_status_t st = AMediaCodec_queueInputBuffer(
        ctx->amc, static_cast<size_t>(index), static_cast<off_t>(offset),
        static_cast<size_t>(size), static_cast<uint64_t>(ptsUs),
        static_cast<uint32_t>(flags));
    if (st != AMEDIA_OK) {
        MBLOGW(kTag, "AMediaCodec_queueInputBuffer failed: %d", st);
    }
}

jint McDequeueOutputBuffer(JNIEnv* env, jobject thiz, jobject bufferInfo, jlong timeoutUs) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return kInfoTryAgainLater;
    if (ctx->isSwCodec()) {
        std::unique_lock<std::mutex> lk(ctx->mu);
        if (!ctx->audioStarted) return kInfoTryAgainLater;
        if (ctx->formatChangedPending) {
            ctx->formatChangedPending = false;
            return kInfoOutputFormatChanged;
        }
        if ((ctx->readyOut.empty() || ctx->freeOut.empty()) && timeoutUs > 0) {
            ctx->cv.wait_for(lk, std::chrono::microseconds(timeoutUs), [&] {
                return ctx->formatChangedPending ||
                       (!ctx->readyOut.empty() && !ctx->freeOut.empty()) ||
                       !ctx->audioStarted;
            });
            if (ctx->formatChangedPending) {
                ctx->formatChangedPending = false;
                return kInfoOutputFormatChanged;
            }
        }
        if (ctx->readyOut.empty() || ctx->freeOut.empty()) {
            return kInfoTryAgainLater;
        }
        int outIdx = ctx->freeOut.front();
        ctx->freeOut.pop_front();
        PendingAudioOut item = std::move(ctx->readyOut.front());
        ctx->readyOut.pop_front();
        if (ctx->outBufs[outIdx].size() < item.pcm.size()) {
            ctx->outBufs[outIdx].resize(item.pcm.size());
        }
        if (!item.pcm.empty()) {
            memcpy(ctx->outBufs[outIdx].data(), item.pcm.data(), item.pcm.size());
        }
        ctx->outBufSizes[outIdx] = static_cast<int32_t>(item.pcm.size());
        if (bufferInfo) {
            env->SetIntField(bufferInfo, gMc.biOffset, 0);
            env->SetIntField(bufferInfo, gMc.biSize, static_cast<jint>(item.pcm.size()));
            env->SetLongField(bufferInfo, gMc.biPts, item.ptsUs);
            env->SetIntField(bufferInfo, gMc.biFlags, item.flags);
        }
        return outIdx;
    }

    if (!ctx->amc) return kInfoTryAgainLater;
    AMediaCodecBufferInfo info{};
    ssize_t idx = AMediaCodec_dequeueOutputBuffer(ctx->amc, &info, timeoutUs);
    if (idx >= 0 && bufferInfo) {
        env->SetIntField(bufferInfo, gMc.biOffset, info.offset);
        env->SetIntField(bufferInfo, gMc.biSize, info.size);
        env->SetLongField(bufferInfo, gMc.biPts, info.presentationTimeUs);
        env->SetIntField(bufferInfo, gMc.biFlags, static_cast<jint>(info.flags));
    }
    return static_cast<jint>(idx);
}

jobject McGetBuffer(JNIEnv* env, jobject thiz, jboolean isInput, jint index) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx || index < 0) return nullptr;
    if (ctx->isSwCodec()) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        if (isInput) {
            if (index >= static_cast<int>(ctx->inBufs.size())) return nullptr;
            return makeDirectByteBufferNativeOrder(
                env, ctx->inBufs[index].data(), ctx->inBufs[index].size());
        } else {
            if (index >= static_cast<int>(ctx->outBufs.size())) return nullptr;
            int lim = ctx->outBufSizes[index];
            return makeDirectByteBufferNativeOrder(
                env, ctx->outBufs[index].data(), ctx->outBufs[index].size(), 0, lim);
        }
    }
    if (!ctx->amc) return nullptr;
    size_t sz = 0;
    uint8_t* ptr = isInput ? AMediaCodec_getInputBuffer(ctx->amc, static_cast<size_t>(index), &sz)
                           : AMediaCodec_getOutputBuffer(ctx->amc, static_cast<size_t>(index), &sz);
    return makeDirectByteBufferNativeOrder(env, ptr, sz);
}

jobjectArray McGetBuffers(JNIEnv* env, jobject thiz, jboolean isInput) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return nullptr;
    if (ctx->isSwCodec()) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        auto& pool = isInput ? ctx->inBufs : ctx->outBufs;
        jobjectArray arr = env->NewObjectArray(static_cast<jsize>(pool.size()),
                                               gMc.byteBufferCls, nullptr);
        for (size_t i = 0; i < pool.size(); ++i) {
            jobject bb = makeDirectByteBufferNativeOrder(env, pool[i].data(), pool[i].size());
            env->SetObjectArrayElement(arr, static_cast<jsize>(i), bb);
            if (bb) env->DeleteLocalRef(bb);
        }
        return arr;
    }
    // For AMediaCodec, return empty array (modern apps use getInputBuffer/getOutputBuffer).
    return env->NewObjectArray(0, gMc.byteBufferCls, nullptr);
}

void McReleaseOutputBuffer(JNIEnv* env, jobject thiz, jint index, jboolean render,
                           jboolean updatePts, jlong renderPtsNs) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx || index < 0) return;
    if (ctx->isSwCodec()) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            if (index < static_cast<int>(ctx->outBufs.size())) {
                ctx->freeOut.push_back(index);
            }
        }
        ctx->cv.notify_all();
        ctx->postAsyncAudioEvents(env);
        return;
    }
    if (!ctx->amc) return;
    if (render && updatePts) {
        AMediaCodec_releaseOutputBufferAtTime(ctx->amc, static_cast<size_t>(index), renderPtsNs);
    } else {
        AMediaCodec_releaseOutputBuffer(ctx->amc, static_cast<size_t>(index), render == JNI_TRUE);
    }
}

jobject McGetFormatNative(JNIEnv* env, jobject thiz, jboolean isInput) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return createHashMap(env);
    if (ctx->isSwVideoEnc) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        jobject map = createHashMap(env);
        mapPutString(env, map, "mime", "video/avc");
        mapPutInt(env, map, "width", ctx->avcEnc.width());
        mapPutInt(env, map, "height", ctx->avcEnc.height());
        if (isInput) {
            mapPutInt(env, map, "stride", ctx->avcEnc.stride());
            mapPutInt(env, map, "slice-height", ctx->avcEnc.sliceHeight());
            mapPutInt(env, map, "color-format", ctx->encColorFmt);
            mapPutInt(env, map, "bitrate", ctx->encBitrate);
            mapPutInt(env, map, "frame-rate", ctx->encFps);
        } else {
            if (!ctx->avcEnc.csd0().empty()) {
                mapPutByteBuffer(env, map, "csd-0",
                                 ctx->avcEnc.csd0().data(), ctx->avcEnc.csd0().size());
            }
            if (!ctx->avcEnc.csd1().empty()) {
                mapPutByteBuffer(env, map, "csd-1",
                                 ctx->avcEnc.csd1().data(), ctx->avcEnc.csd1().size());
            }
        }
        return map;
    }
    if (ctx->isAudio) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        jobject map = createHashMap(env);
        if (isInput) {
            mapPutString(env, map, "mime", ctx->mime.c_str());
            mapPutInt(env, map, "sample-rate", ctx->configuredSr);
            mapPutInt(env, map, "channel-count", ctx->configuredCh);
        } else {
            mapPutString(env, map, "mime", "audio/raw");
            mapPutInt(env, map, "sample-rate", ctx->outSr);
            mapPutInt(env, map, "channel-count", ctx->outCh);
            mapPutInt(env, map, "pcm-encoding", 2);  // ENCODING_PCM_16BIT
        }
        return map;
    }
    if (!ctx->amc) return createHashMap(env);
    AMediaFormat* amf = isInput ? AMediaCodec_getInputFormat(ctx->amc)
                                : AMediaCodec_getOutputFormat(ctx->amc);
    jobject map = amediaFormatToHashMap(env, amf);
    if (amf) AMediaFormat_delete(amf);
    return map;
}

jobject McGetOutputFormatNative(JNIEnv* env, jobject thiz, jint index) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return createHashMap(env);
    if (ctx->isSwCodec()) {
        return McGetFormatNative(env, thiz, JNI_FALSE);
    }
    if (!ctx->amc) return createHashMap(env);
    AMediaFormat* amf = AMediaCodec_getBufferFormat(ctx->amc, static_cast<size_t>(index));
    if (!amf) amf = AMediaCodec_getOutputFormat(ctx->amc);
    jobject map = amediaFormatToHashMap(env, amf);
    if (amf) AMediaFormat_delete(amf);
    return map;
}

jstring McGetCanonicalName(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return env->NewStringUTF("");
    return env->NewStringUTF(ctx->codecName.c_str());
}

jobject McGetOwnCodecInfo(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx || !gMc.codecInfoCls || !gMc.codecInfoInit) return nullptr;
    CodecEntry entry;
    bool found = false;
    {
        std::lock_guard<std::mutex> lk(gCodecListMu);
        ensureCodecListLocked();
        for (const auto& e : gCodecs) {
            if (e.name == ctx->codecName) {
                entry = e;
                found = true;
                break;
            }
        }
    }
    if (!found) {
        entry.name = ctx->codecName;
        entry.mime = ctx->mime.empty() ? "video/avc" : ctx->mime;
        entry.isAudio = ctx->isAudio;
        entry.isEncoder = ctx->isEncoder;
        entry.isHardware = !ctx->isSwCodec();
    }
    jobject caps = makeCodecCapabilities(env, entry, entry.mime);
    if (!caps) return nullptr;
    jobjectArray capsArr = env->NewObjectArray(1, gMc.capsCls, caps);
    env->DeleteLocalRef(caps);
    jstring jname = env->NewStringUTF(entry.name.c_str());
    jint flags = entry.isHardware ? (2 | 8) : 4;
    if (entry.isEncoder) flags |= 1;
    jobject info = env->NewObject(gMc.codecInfoCls, gMc.codecInfoInit,
                                  jname, jname, flags, capsArr);
    env->DeleteLocalRef(jname);
    env->DeleteLocalRef(capsArr);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        return nullptr;
    }
    return info;
}

void McNativeSetSurface(JNIEnv* env, jobject thiz, jobject surface) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx || ctx->isSwCodec() || !ctx->amc) return;
    ANativeWindow* anw = acquireSurfaceNativeWindow(env, surface);
    if (anw) {
        AMediaCodec_setOutputSurface(ctx->amc, anw);
        ANativeWindow_release(anw);
    }
}

void McNativeSetCallback(JNIEnv* env, jobject thiz, jobject callback) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    ctx->asyncEnabled = (callback != nullptr);
    if (!ctx->isSwCodec() && ctx->amc) {
        AMediaCodecOnAsyncNotifyCallback cb{};
        if (callback) {
            cb.onAsyncInputAvailable = onAmcInputAvailable;
            cb.onAsyncOutputAvailable = onAmcOutputAvailable;
            cb.onAsyncFormatChanged = onAmcFormatChanged;
            cb.onAsyncError = onAmcError;
        }
        AMediaCodec_setAsyncNotifyCallback(ctx->amc, cb, callback ? ctx : nullptr);
    }
}

void McSetParameters(JNIEnv* env, jobject thiz, jobjectArray keys, jobjectArray vals) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwVideoEnc) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        if (keys && vals) {
            jsize n = env->GetArrayLength(keys);
            for (jsize i = 0; i < n; ++i) {
                auto jk = static_cast<jstring>(env->GetObjectArrayElement(keys, i));
                jobject jv = env->GetObjectArrayElement(vals, i);
                if (jk && jv) {
                    std::string k = jstringToString(env, jk);
                    if (k == "request-sync") {
                        ctx->avcEnc.requestSyncFrame();
                    } else if (k == "video-bitrate" && env->IsInstanceOf(jv, gMc.integerCls)) {
                        int br = env->CallIntMethod(jv, gMc.intValue);
                        ctx->encBitrate = br;
                        ctx->avcEnc.setBitrate(br);
                    }
                }
                if (jk) env->DeleteLocalRef(jk);
                if (jv) env->DeleteLocalRef(jv);
            }
        }
        return;
    }
    if (ctx->isAudio || !ctx->amc) return;
    AMediaFormat* amf = keysValuesToAMediaFormat(env, keys, vals);
    AMediaCodec_setParameters(ctx->amc, amf);
    AMediaFormat_delete(amf);
}

void McSignalEndOfInputStream(JNIEnv* env, jobject thiz) {
    CodecCtx* ctx = getMcCtx(env, thiz);
    if (!ctx) return;
    if (ctx->isSwVideoEnc) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            std::vector<AvcEncodedPacket> pkts;
            if (ctx->avcEnc.isInitialized()) {
                ctx->avcEnc.flushEos(pkts);
            }
            for (auto& p : pkts) {
                PendingAudioOut item;
                item.pcm = std::move(p.data);
                item.ptsUs = p.ptsUs;
                item.flags = 0;
                if (p.isKeyFrame) item.flags |= kBufferFlagKeyFrame;
                if (p.isCodecConfig) item.flags |= kBufferFlagCodecConfig;
                ctx->readyOut.push_back(std::move(item));
            }
            PendingAudioOut eosItem;
            eosItem.ptsUs = 0;
            eosItem.flags = kBufferFlagEndOfStream;
            ctx->readyOut.push_back(std::move(eosItem));
        }
        ctx->cv.notify_all();
        ctx->postAsyncAudioEvents(env);
        return;
    }
    if (ctx->isAudio || !ctx->amc) return;
    AMediaCodec_signalEndOfInputStream(ctx->amc);
}

void McSetVideoScalingMode(JNIEnv*, jobject, jint) {}
void McDetachOutputSurface(JNIEnv*, jobject) {}
void McEnableListener(JNIEnv*, jobject, jboolean) {}
void McSetAudioPresentation(JNIEnv*, jobject, jint, jint) {}
jobject McGetImage(JNIEnv*, jobject, jboolean, jint) { return nullptr; }
jobject McCreateInputSurface(JNIEnv*, jobject) { return nullptr; }
void McSetInputSurface(JNIEnv*, jobject, jobject) {}
jobject McGetMetrics(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("android/os/PersistableBundle");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject b = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return b;
}
jobject McEmptyArrayList(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("java/util/ArrayList");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject l = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return l;
}
jobject McEmptyArrayListStatic(JNIEnv* env, jclass) {
    return McEmptyArrayList(env, nullptr);
}
void McVoidObj(JNIEnv*, jobject, jobject) {}
void McQueueSecure(JNIEnv* env, jobject thiz, jint idx, jint off, jobject /*crypto*/,
                   jlong pts, jint flags) {
    // Fallback for clear-only frames.
    McQueueInputBuffer(env, thiz, idx, off, 0, pts, flags);
}

const JNINativeMethod kMclMethods[] = {
    {"native_init", "()V", reinterpret_cast<void*>(MclNativeInit)},
    {"native_getCodecCount", "()I", reinterpret_cast<void*>(MclGetCodecCount)},
    {"getCodecName", "(I)Ljava/lang/String;", reinterpret_cast<void*>(MclGetCodecName)},
    {"getCanonicalName", "(I)Ljava/lang/String;", reinterpret_cast<void*>(MclGetCanonicalName)},
    {"getAttributes", "(I)I", reinterpret_cast<void*>(MclGetAttributes)},
    {"getSupportedTypes", "(I)[Ljava/lang/String;", reinterpret_cast<void*>(MclGetSupportedTypes)},
    {"getCodecCapabilities", "(ILjava/lang/String;)Landroid/media/MediaCodecInfo$CodecCapabilities;",
     reinterpret_cast<void*>(MclGetCodecCapabilities)},
    {"getSecurityModel", "(I)I", reinterpret_cast<void*>(MclGetSecurityModel)},
    {"findCodecByName", "(Ljava/lang/String;)I", reinterpret_cast<void*>(MclFindCodecByName)},
    {"native_getGlobalSettings", "()Ljava/util/Map;", reinterpret_cast<void*>(MclGetGlobalSettings)},
};

const JNINativeMethod kMcMethods[] = {
    {"native_init", "()V", reinterpret_cast<void*>(McNativeInit)},
    {"native_setup", "(Ljava/lang/String;ZZII)V", reinterpret_cast<void*>(McNativeSetup)},
    {"native_configure",
     "([Ljava/lang/String;[Ljava/lang/Object;Landroid/view/Surface;Landroid/media/MediaCrypto;Landroid/os/IHwBinder;I)V",
     reinterpret_cast<void*>(McNativeConfigure)},
    {"native_start", "()V", reinterpret_cast<void*>(McNativeStart)},
    {"native_stop", "()V", reinterpret_cast<void*>(McNativeStop)},
    {"native_flush", "()V", reinterpret_cast<void*>(McNativeFlush)},
    {"native_reset", "()V", reinterpret_cast<void*>(McNativeReset)},
    {"native_release", "()V", reinterpret_cast<void*>(McNativeRelease)},
    {"native_finalize", "()V", reinterpret_cast<void*>(McNativeFinalize)},
    {"native_dequeueInputBuffer", "(J)I", reinterpret_cast<void*>(McDequeueInputBuffer)},
    {"native_queueInputBuffer", "(IIIJI)V", reinterpret_cast<void*>(McQueueInputBuffer)},
    {"native_queueSecureInputBuffer", "(IILandroid/media/MediaCodec$CryptoInfo;JI)V",
     reinterpret_cast<void*>(McQueueSecure)},
    {"native_dequeueOutputBuffer", "(Landroid/media/MediaCodec$BufferInfo;J)I",
     reinterpret_cast<void*>(McDequeueOutputBuffer)},
    {"getBuffer", "(ZI)Ljava/nio/ByteBuffer;", reinterpret_cast<void*>(McGetBuffer)},
    {"getBuffers", "(Z)[Ljava/nio/ByteBuffer;", reinterpret_cast<void*>(McGetBuffers)},
    {"releaseOutputBuffer", "(IZZJ)V", reinterpret_cast<void*>(McReleaseOutputBuffer)},
    {"getFormatNative", "(Z)Ljava/util/Map;", reinterpret_cast<void*>(McGetFormatNative)},
    {"getOutputFormatNative", "(I)Ljava/util/Map;", reinterpret_cast<void*>(McGetOutputFormatNative)},
    {"getCanonicalName", "()Ljava/lang/String;", reinterpret_cast<void*>(McGetCanonicalName)},
    {"getOwnCodecInfo", "()Landroid/media/MediaCodecInfo;", reinterpret_cast<void*>(McGetOwnCodecInfo)},
    {"native_setSurface", "(Landroid/view/Surface;)V", reinterpret_cast<void*>(McNativeSetSurface)},
    {"native_detachOutputSurface", "()V", reinterpret_cast<void*>(McDetachOutputSurface)},
    {"native_setCallback", "(Landroid/media/MediaCodec$Callback;)V",
     reinterpret_cast<void*>(McNativeSetCallback)},
    {"setParameters", "([Ljava/lang/String;[Ljava/lang/Object;)V",
     reinterpret_cast<void*>(McSetParameters)},
    {"signalEndOfInputStream", "()V", reinterpret_cast<void*>(McSignalEndOfInputStream)},
    {"setVideoScalingMode", "(I)V", reinterpret_cast<void*>(McSetVideoScalingMode)},
    {"native_enableOnFrameRenderedListener", "(Z)V", reinterpret_cast<void*>(McEnableListener)},
    {"native_enableOnFirstTunnelFrameReadyListener", "(Z)V", reinterpret_cast<void*>(McEnableListener)},
    {"native_setAudioPresentation", "(II)V", reinterpret_cast<void*>(McSetAudioPresentation)},
    {"getImage", "(ZI)Landroid/media/Image;", reinterpret_cast<void*>(McGetImage)},
    {"createInputSurface", "()Landroid/view/Surface;", reinterpret_cast<void*>(McCreateInputSurface)},
    {"native_setInputSurface", "(Landroid/view/Surface;)V", reinterpret_cast<void*>(McSetInputSurface)},
    {"native_getMetrics", "()Landroid/os/PersistableBundle;", reinterpret_cast<void*>(McGetMetrics)},
    {"native_getSupportedVendorParameters", "()Ljava/util/List;",
     reinterpret_cast<void*>(McEmptyArrayList)},
    {"native_getRequiredResources", "()Ljava/util/List;",
     reinterpret_cast<void*>(McEmptyArrayList)},
    {"native_getGloballyAvailableResources", "()Ljava/util/List;",
     reinterpret_cast<void*>(McEmptyArrayListStatic)},
    {"native_subscribeToVendorParameters", "(Ljava/util/List;)V",
     reinterpret_cast<void*>(McVoidObj)},
    {"native_unsubscribeFromVendorParameters", "(Ljava/util/List;)V",
     reinterpret_cast<void*>(McVoidObj)},
};

}  // namespace

bool registerMediaCodec(JNIEnv* env) {
    auto cacheGlobal = [&](const char* name) -> jclass {
        jclass local = env->FindClass(name);
        if (!local) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            MBLOGE(kTag, "FindClass(%s) failed", name);
            return nullptr;
        }
        if (env->ExceptionCheck()) env->ExceptionClear();
        jclass g = static_cast<jclass>(env->NewGlobalRef(local));
        env->DeleteLocalRef(local);
        return g;
    };

    jclass mclCls = cacheGlobal("android/media/MediaCodecList");
    gMc.codecCls = cacheGlobal("android/media/MediaCodec");
    gMc.codecInfoCls = cacheGlobal("android/media/MediaCodecInfo");
    gMc.capsCls = cacheGlobal("android/media/MediaCodecInfo$CodecCapabilities");
    gMc.legacyImplCls = cacheGlobal("android/media/MediaCodecInfo$CodecCapabilities$CodecCapsLegacyImpl");
    gMc.profLevCls = cacheGlobal("android/media/MediaCodecInfo$CodecProfileLevel");
    gMc.bufInfoCls = cacheGlobal("android/media/MediaCodec$BufferInfo");
    gMc.codecExcCls = cacheGlobal("android/media/MediaCodec$CodecException");
    gMc.stringCls = cacheGlobal("java/lang/String");
    gMc.integerCls = cacheGlobal("java/lang/Integer");
    gMc.longCls = cacheGlobal("java/lang/Long");
    gMc.floatCls = cacheGlobal("java/lang/Float");
    gMc.byteBufferCls = cacheGlobal("java/nio/ByteBuffer");
    gMc.byteOrderCls = cacheGlobal("java/nio/ByteOrder");

    if (!mclCls || !gMc.codecCls || !gMc.capsCls || !gMc.legacyImplCls || !gMc.profLevCls || !gMc.bufInfoCls) {
        if (mclCls) env->DeleteGlobalRef(mclCls);
        return false;
    }

    gMc.capsInit = env->GetMethodID(
        gMc.capsCls, "<init>",
        "(Landroid/media/MediaCodecInfo$CodecCapabilities$CodecCapsIntf;)V");
    gMc.legacyImplInit = env->GetMethodID(
        gMc.legacyImplCls, "<init>",
        "([Landroid/media/MediaCodecInfo$CodecProfileLevel;[IZLjava/util/Map;Ljava/util/Map;)V");
    gMc.profLevInit = env->GetMethodID(gMc.profLevCls, "<init>", "()V");
    gMc.profLevProfile = env->GetFieldID(gMc.profLevCls, "profile", "I");
    gMc.profLevLevel = env->GetFieldID(gMc.profLevCls, "level", "I");

    gMc.codecInfoInit = env->GetMethodID(
        gMc.codecInfoCls, "<init>",
        "(Ljava/lang/String;Ljava/lang/String;I[Landroid/media/MediaCodecInfo$CodecCapabilities;)V");

    gMc.codecNativeCtx = env->GetFieldID(gMc.codecCls, "mNativeContext", "J");
    gMc.codecPostEvent = env->GetMethodID(gMc.codecCls, "postEventFromNative",
                                          "(IIILjava/lang/Object;)V");

    gMc.biInit = env->GetMethodID(gMc.bufInfoCls, "<init>", "()V");
    gMc.biOffset = env->GetFieldID(gMc.bufInfoCls, "offset", "I");
    gMc.biSize = env->GetFieldID(gMc.bufInfoCls, "size", "I");
    gMc.biPts = env->GetFieldID(gMc.bufInfoCls, "presentationTimeUs", "J");
    gMc.biFlags = env->GetFieldID(gMc.bufInfoCls, "flags", "I");
    if (gMc.codecExcCls) {
        gMc.codecExcInit = env->GetMethodID(gMc.codecExcCls, "<init>",
                                            "(IILjava/lang/String;)V");
    }

    gMc.intValue = env->GetMethodID(gMc.integerCls, "intValue", "()I");
    gMc.longValue = env->GetMethodID(gMc.longCls, "longValue", "()J");
    gMc.floatValue = env->GetMethodID(gMc.floatCls, "floatValue", "()F");
    gMc.bbOrder = env->GetMethodID(gMc.byteBufferCls, "order",
                                   "(Ljava/nio/ByteOrder;)Ljava/nio/ByteBuffer;");
    gMc.bbSetPos = env->GetMethodID(gMc.byteBufferCls, "position", "(I)Ljava/nio/Buffer;");
    gMc.bbSetLim = env->GetMethodID(gMc.byteBufferCls, "limit", "(I)Ljava/nio/Buffer;");
    gMc.boNativeOrder = env->GetStaticMethodID(gMc.byteOrderCls, "nativeOrder",
                                               "()Ljava/nio/ByteOrder;");

    if (env->ExceptionCheck()) env->ExceptionClear();

    jint rc1 = env->RegisterNatives(mclCls, kMclMethods,
                                    static_cast<jint>(sizeof(kMclMethods) / sizeof(kMclMethods[0])));
    jint rc2 = env->RegisterNatives(gMc.codecCls, kMcMethods,
                                    static_cast<jint>(sizeof(kMcMethods) / sizeof(kMcMethods[0])));
    env->DeleteGlobalRef(mclCls);
    if (rc1 != JNI_OK || rc2 != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(MediaCodec/List) failed: rc1=%d rc2=%d", rc1, rc2);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
