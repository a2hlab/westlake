#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_p27_mediacodec_hw_probe_test.py src/framework/app-bridge/media/jni/oh_mediacodec_list_builder.cpp
"""Compile and execute unmodified oh_mediacodec_list_builder.cpp against mock liboh_kit_avcodec.so.

Verifies U3 / PR-M7 (fix45):
1. Phantom HW decoders (e.g. OMX.rk.video_decoder.* on SDM845 where CreateByName returns null)
   are probed live (with one immediate bounded retry), skipped when both fail, never passed to
   Destroy, and do not shadow working SW decoders.
2. Transient single-miss CreateByName (1st null, 2nd succeeds) recovers within the SAME build
   without sleeping or timers (bounded retry once).
3. SW-only capability profile (no HW video decoder advertised) never invokes CreateByName/Destroy
   and preserves identical MediaCodecList output (audio + SW video decoders).
4. Working HW decoders (e.g. RK3588 where CreateByName returns non-null) are probed live,
   immediately destroyed (zero leaked instances, single-slot safe), and listed with hardware rank
   (0x10) and flags.
5. Destroy returning non-AV_ERR_OK keeps the working HW decoder listed (already proven creatable),
   logs a warning, and mock semantics accurately leave liveInstances==1 when Destroy fails.
6. Mixed phantom HW + working HW + SW lists only working HW + SW + audio decoders in capability order.
7. Transient CreateByName failures (OOM / IPC) are never permanently negative-cached, and live
   probes also drop HW decoders if av_codec later stops instantiating them (no stale positive cache).
8. Concurrent MediaCodecList builds (8 threads behind a barrier) probe lock-free with zero data
   race (verified with TSan on Linux).
9. Older liboh_kit_avcodec.so missing OH_VideoDecoder_CreateByName or OH_VideoDecoder_Destroy
   fails closed for HW decoders (not advertised; matching oh_codec.cpp requirement) while SW
   decoders stay unaffected.
10. Eight mutation kills (--selftest-mutations, wired via mutanchors.py).
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "src/framework/app-bridge/media/jni"
BUILDER_CPP = MEDIA / "oh_mediacodec_list_builder.cpp"
KIT = ROOT / "src/framework/oh-kit"
OH_INCLUDES = (
    KIT / "avcodec/pristine/foundation/multimedia/av_codec/interfaces/kits/c",
    KIT / "media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c",
    KIT / "surface/pristine/foundation/graphic/graphic_surface/interfaces/inner_api/surface",
)

MUTANTS = [
    ("HP1_drop_hw_probe_gate",
     "if (hw && !probeHardwareDecoderCreatable(oh, name)) {\n            continue;\n        }",
     "if (false && hw && !probeHardwareDecoderCreatable(oh, name)) {\n            continue;\n        }"),
    ("HP2_leak_probe_destroy",
     "OH_AVErrCode destroyRc = oh.OH_VideoDecoder_Destroy(probe);",
     "OH_AVErrCode destroyRc = AV_ERR_OK; /* mutant: leak probed HW codec instance */"),
    ("HP3_missing_sym_advertises_hw",
     "if (oh.OH_VideoDecoder_CreateByName == nullptr ||\n        oh.OH_VideoDecoder_Destroy == nullptr) {\n        return false;\n    }",
     "if (oh.OH_VideoDecoder_CreateByName == nullptr ||\n        oh.OH_VideoDecoder_Destroy == nullptr) {\n        return true;\n    }"),
    ("HP4_return_status_broken",
     "    ALOGI(\"OH codec list: %u video decoders\", listed);\n    return OK;\n}",
     "    ALOGI(\"OH codec list: %u video decoders\", listed);\n    return -1;\n}"),
    ("HP5_probe_sw_decoders_too",
     "if (hw && !probeHardwareDecoderCreatable(oh, name)) {",
     "if (!probeHardwareDecoderCreatable(oh, name)) {"),
    ("HP6_cache_negative_probe_forever",
     "    OH_AVCodec* probe = oh.OH_VideoDecoder_CreateByName(name);\n"
     "    if (probe == nullptr) {\n"
     "        probe = oh.OH_VideoDecoder_CreateByName(name);\n"
     "    }\n"
     "    if (probe == nullptr) {\n"
     "        ALOGW(\"OH hardware decoder '%s' probe failed twice (CreateByName returned null); omitting\",\n"
     "              name);\n"
     "        return false;\n"
     "    }",
     "    static std::mutex negMu; static std::string negName;\n"
     "    { std::lock_guard<std::mutex> lk(negMu); if (negName == name) return false; }\n"
     "    OH_AVCodec* probe = oh.OH_VideoDecoder_CreateByName(name);\n"
     "    if (probe == nullptr) {\n"
     "        probe = oh.OH_VideoDecoder_CreateByName(name);\n"
     "    }\n"
     "    if (probe == nullptr) {\n"
     "        { std::lock_guard<std::mutex> lk(negMu); negName = name; }\n"
     "        return false;\n"
     "    }"),
    ("HP7_destroy_error_drops_hw",
     "    if (destroyRc != AV_ERR_OK) {\n"
     "        ALOGW(\"OH hardware decoder '%s' probe passed but Destroy returned %d; keeping listed\",\n"
     "              name, static_cast<int>(destroyRc));\n"
     "    } else {",
     "    if (destroyRc != AV_ERR_OK) {\n"
     "        ALOGW(\"OH hardware decoder '%s' probe passed but Destroy returned %d; keeping listed\",\n"
     "              name, static_cast<int>(destroyRc));\n"
     "        return false;\n"
     "    } else {"),
    ("HP8_no_single_retry_on_null",
     "    if (probe == nullptr) {\n"
     "        probe = oh.OH_VideoDecoder_CreateByName(name);\n"
     "    }",
     "    /* mutant: drop single immediate retry on null CreateByName */"),
]

STUB_HEADERS = {
    "utils/Log.h": r"""#pragma once
#include <cstdio>
#define ALOGI(...) do { if (false) std::printf(__VA_ARGS__); } while (0)
#define ALOGW(...) do { if (false) std::printf(__VA_ARGS__); } while (0)
#define ALOGE(...) do { if (false) std::printf(__VA_ARGS__); } while (0)
""",
    "media/MediaCodecInfo.h": r"""#pragma once
#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace android {
using status_t = int;
constexpr status_t OK = 0;

struct MediaCodecInfo {
    enum Attributes : uint32_t {
        kFlagIsVendor = 1u << 1,
        kFlagIsSoftwareOnly = 1u << 2,
        kFlagIsHardwareAccelerated = 1u << 3,
    };

    struct CapabilitiesWriter {
        std::string mime;
        std::map<std::string, std::string> strDetails;
        std::map<std::string, int32_t> intDetails;
        std::vector<std::pair<uint32_t, uint32_t>> profileLevels;
        std::vector<uint32_t> colorFormats;

        void addDetail(const char* k, const char* v) { strDetails[k] = v ? v : ""; }
        void addDetail(const char* k, int32_t v) { intDetails[k] = v; }
        void addProfileLevel(uint32_t p, uint32_t l) { profileLevels.emplace_back(p, l); }
        void addColorFormat(uint32_t cf) { colorFormats.push_back(cf); }
    };
};

struct MediaCodecInfoWriter {
    struct Record {
        std::string name;
        std::string owner;
        uint32_t attrs = 0;
        uint32_t rank = 0;
        std::vector<std::string> mimes;
    };
    Record* rec = nullptr;
    void setName(const char* n) { rec->name = n ? n : ""; }
    void setOwner(const char* o) { rec->owner = o ? o : ""; }
    void setAttributes(uint32_t a) { rec->attrs = a; }
    void setRank(uint32_t r) { rec->rank = r; }
    std::unique_ptr<MediaCodecInfo::CapabilitiesWriter> addMediaType(const char* m) {
        rec->mimes.emplace_back(m ? m : "");
        auto cw = std::make_unique<MediaCodecInfo::CapabilitiesWriter>();
        cw->mime = m ? m : "";
        return cw;
    }
};
}  // namespace android
""",
    "media/stagefright/MediaCodecConstants.h": r"""#pragma once
namespace android {
enum {
    AACObjectLC = 2,
    AACObjectHE = 5,
    AACObjectHE_PS = 29,
    AACObjectELD = 39,
    AVCProfileBaseline = 0x01,
    AVCProfileMain = 0x02,
    AVCProfileHigh = 0x08,
    AVCLevel1 = 0x01,
    HEVCProfileMain = 0x01,
    HEVCProfileMain10 = 0x02,
    HEVCProfileMainStill = 0x04,
    HEVCProfileMain10HDR10 = 0x1000,
    HEVCProfileMain10HDR10Plus = 0x2000,
    HEVCMainTierLevel1 = 0x01,
    COLOR_FormatYUV420Planar = 19,
    COLOR_FormatYUV420SemiPlanar = 21,
    COLOR_FormatSurface = 0x7F000789,
    COLOR_Format32bitABGR8888 = 0x7F00A000,
    COLOR_FormatYUV420Flexible = 0x7F420888,
};
}  // namespace android
""",
    "media/stagefright/MediaCodecListWriter.h": r"""#pragma once
#include <memory>
#include <vector>
#include "media/MediaCodecInfo.h"

namespace android {
struct MediaCodecListWriter {
    std::vector<std::unique_ptr<MediaCodecInfoWriter::Record>> records;
    std::unique_ptr<MediaCodecInfoWriter> addMediaCodecInfo() {
        auto r = std::make_unique<MediaCodecInfoWriter::Record>();
        auto w = std::make_unique<MediaCodecInfoWriter>();
        w->rec = r.get();
        records.push_back(std::move(r));
        return w;
    }
};
}  // namespace android
""",
    "media/stagefright/MediaCodecList.h": r"""#pragma once
#include "media/stagefright/MediaCodecListWriter.h"

namespace android {
class MediaCodecListBuilderBase {
public:
    virtual ~MediaCodecListBuilderBase() = default;
    virtual status_t buildMediaCodecList(MediaCodecListWriter* writer) = 0;
};
}  // namespace android
""",
}

MOCK_BRIDGE_CPP = r"""extern "C" int oh_bridge_marker() { return 1; }
"""

MOCK_AVCODEC_CPP = r"""#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

#include "native_avcapability.h"
#include "native_avcodec_videodecoder.h"

struct OH_AVCapability {
    std::string name;
    std::string mime;
    bool hardware;
    bool creatable;
};

struct OH_AVCodec {
    std::string name;
    bool destroyed = false;
};

namespace {
struct MockState {
    std::mutex mu;
    std::vector<OH_AVCapability> storage;
    std::vector<OH_AVCapability*> ptrs;
    std::atomic<int> createCalls{0};
    std::atomic<int> destroyCalls{0};
    std::atomic<int> liveInstances{0};
    std::atomic<int> nullDestroyCalls{0};
    std::atomic<int> doubleDestroyCalls{0};
    std::atomic<int> createDelayMs{0};
    std::atomic<int> maxLiveSlots{0};  // 0 = unlimited; >0 = hard hardware slot limit
    std::atomic<int> destroyFailRc{0};  // 0 = AV_ERR_OK; non-zero = simulate Release/Destroy error (instance remains live)
    std::unordered_map<std::string, int> createByName;
    std::unordered_map<std::string, int> failFirstN;
};

MockState& st() {
    static MockState* s = new MockState();
    return *s;
}
}  // namespace

extern "C" {

void mock_reset(int delay_ms) {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    s.storage.clear();
    s.ptrs.clear();
    s.createCalls.store(0);
    s.destroyCalls.store(0);
    s.liveInstances.store(0);
    s.nullDestroyCalls.store(0);
    s.doubleDestroyCalls.store(0);
    s.createDelayMs.store(delay_ms);
    s.maxLiveSlots.store(0);
    s.destroyFailRc.store(0);
    s.createByName.clear();
    s.failFirstN.clear();
}

void mock_set_max_live_slots(int slots) {
    st().maxLiveSlots.store(slots);
}

void mock_set_destroy_fail(int rc) {
    st().destroyFailRc.store(rc);
}

void mock_set_fail_first_n(const char* name, int n) {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    s.failFirstN[name ? name : ""] = n;
}

void mock_add_cap(const char* name, const char* mime, int hardware, int creatable) {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    s.storage.push_back(OH_AVCapability{name, mime, hardware != 0, creatable != 0});
}

void mock_finalize_caps() {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    s.ptrs.clear();
    for (auto& c : s.storage) s.ptrs.push_back(&c);
}

int mock_create_calls() { return st().createCalls.load(); }
int mock_destroy_calls() { return st().destroyCalls.load(); }
int mock_live_instances() { return st().liveInstances.load(); }
int mock_null_destroy_calls() { return st().nullDestroyCalls.load(); }
int mock_double_destroy_calls() { return st().doubleDestroyCalls.load(); }
int mock_create_calls_for(const char* name) {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    auto it = s.createByName.find(name);
    return it == s.createByName.end() ? 0 : it->second;
}

void mock_set_creatable(const char* name, int creatable) {
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    for (auto& c : s.storage) {
        if (name && c.name == name) {
            c.creatable = (creatable != 0);
        }
    }
}

OH_AVCapability** OH_AVCodec_GetCapabilityList(OH_AVCodecType codecType, uint32_t* count) {
    if (count == nullptr) return nullptr;
    if (codecType != OH_AVCODEC_TYPE_VIDEO_DECODER) {
        *count = 0;
        return nullptr;
    }
    auto& s = st();
    std::lock_guard<std::mutex> lk(s.mu);
    *count = static_cast<uint32_t>(s.ptrs.size());
    return s.ptrs.empty() ? nullptr : s.ptrs.data();
}

bool OH_AVCapability_IsHardware(OH_AVCapability* cap) { return cap && cap->hardware; }
const char* OH_AVCapability_GetName(OH_AVCapability* cap) { return cap ? cap->name.c_str() : nullptr; }
const char* OH_AVCapability_GetMimeType(OH_AVCapability* cap) { return cap ? cap->mime.c_str() : nullptr; }
int32_t OH_AVCapability_GetMaxSupportedInstances(OH_AVCapability*) { return 4; }
OH_AVErrCode OH_AVCapability_GetVideoWidthAlignment(OH_AVCapability*, int32_t* out) { *out = 16; return AV_ERR_OK; }
OH_AVErrCode OH_AVCapability_GetVideoHeightAlignment(OH_AVCapability*, int32_t* out) { *out = 16; return AV_ERR_OK; }
OH_AVErrCode OH_AVCapability_GetVideoWidthRange(OH_AVCapability*, OH_AVRange* r) { *r = {64, 3840}; return AV_ERR_OK; }
OH_AVErrCode OH_AVCapability_GetVideoHeightRange(OH_AVCapability*, OH_AVRange* r) { *r = {64, 2160}; return AV_ERR_OK; }
OH_AVErrCode OH_AVCapability_GetVideoFrameRateRange(OH_AVCapability*, OH_AVRange* r) { *r = {1, 60}; return AV_ERR_OK; }
OH_AVErrCode OH_AVCapability_GetVideoSupportedPixelFormats(OH_AVCapability*, const int32_t** out, uint32_t* n) {
    static const int32_t fmts[] = {AV_PIXEL_FORMAT_NV12};
    *out = fmts; *n = 1; return AV_ERR_OK;
}
OH_AVErrCode OH_AVCapability_GetSupportedProfiles(OH_AVCapability*, const int32_t** out, uint32_t* n) {
    static const int32_t profs[] = {AVC_PROFILE_HIGH};
    *out = profs; *n = 1; return AV_ERR_OK;
}
OH_AVErrCode OH_AVCapability_GetSupportedLevelsForProfile(OH_AVCapability*, int32_t, const int32_t** out, uint32_t* n) {
    static const int32_t lvls[] = {AVC_LEVEL_41};
    *out = lvls; *n = 1; return AV_ERR_OK;
}
bool OH_AVCapability_IsFeatureSupported(OH_AVCapability*, OH_AVCapabilityFeature) { return false; }

#if !defined(MOCK_OMIT_PROBE_SYMBOLS) && !defined(MOCK_OMIT_CREATE_ONLY)
OH_AVCodec* OH_VideoDecoder_CreateByName(const char* name) {
    auto& s = st();
    int delay = s.createDelayMs.load();
    if (delay > 0) {
        std::this_thread::sleep_for(std::chrono::milliseconds(delay));
    }
    s.createCalls.fetch_add(1);
    bool creatable = false;
    bool transientFail = false;
    {
        std::lock_guard<std::mutex> lk(s.mu);
        const std::string key = name ? name : "";
        s.createByName[key]++;
        auto fit = s.failFirstN.find(key);
        if (fit != s.failFirstN.end() && fit->second > 0) {
            fit->second--;
            transientFail = true;
        }
        for (const auto& c : s.storage) {
            if (name && c.name == name) {
                creatable = c.creatable;
                break;
            }
        }
    }
    if (transientFail || !creatable) return nullptr;
    int limit = s.maxLiveSlots.load();
    int prev = s.liveInstances.fetch_add(1);
    if (limit > 0 && prev >= limit) {
        s.liveInstances.fetch_sub(1);
        return nullptr;
    }
    return new OH_AVCodec{name ? name : "", false};
}
#endif

#if !defined(MOCK_OMIT_PROBE_SYMBOLS) && !defined(MOCK_OMIT_DESTROY_ONLY)
OH_AVErrCode OH_VideoDecoder_Destroy(OH_AVCodec* codec) {
    auto& s = st();
    s.destroyCalls.fetch_add(1);
    if (codec == nullptr) {
        s.nullDestroyCalls.fetch_add(1);
        return AV_ERR_INVALID_VAL;
    }
    if (codec->destroyed) {
        s.doubleDestroyCalls.fetch_add(1);
        return AV_ERR_NO_MEMORY;
    }
    int failRc = s.destroyFailRc.load();
    if (failRc != 0) {
        // Real OH native_video_decoder.cpp:479 deletes the local wrapper even on Release() error,
        // while the remote backend/HW instance may remain unreleased (liveInstances NOT decremented).
        codec->destroyed = true;
        delete codec;
        return static_cast<OH_AVErrCode>(failRc);
    }
    codec->destroyed = true;
    s.liveInstances.fetch_sub(1);
    delete codec;
    return AV_ERR_OK;
}
#endif

}  // extern "C"
"""

DRIVER_CPP = r"""#include <atomic>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

#include "media/stagefright/MediaCodecList.h"
#include "oh_audio_decoder.h"

namespace android {
MediaCodecListBuilderBase* OhInfoBuilder_getIfOhHosted();
}  // namespace android

static void fail(const char* code, const std::string& msg) {
    std::cerr << code << ": " << msg << "\n";
    std::exit(42);
}

static bool hasCodec(const android::MediaCodecListWriter& w, const std::string& name) {
    for (const auto& r : w.records) {
        if (r->name == name) return true;
    }
    return false;
}

static const android::MediaCodecInfoWriter::Record* findCodec(
    const android::MediaCodecListWriter& w, const std::string& name) {
    for (const auto& r : w.records) {
        if (r->name == name) return r.get();
    }
    return nullptr;
}

int main(int argc, char** argv) {
    if (argc < 2) fail("USAGE", "missing scenario");
    const std::string scenario = argv[1];

    // Load mock liboh_adapter_bridge.so so OhInfoBuilder_getIfOhHosted() returns non-null.
    void* bridge = dlopen("liboh_adapter_bridge.so", RTLD_NOW | RTLD_GLOBAL);
    if (!bridge) { const char* e = dlerror(); fail("DLOPEN_BRIDGE", e ? e : "null"); }
    void* av = dlopen("liboh_kit_avcodec.so", RTLD_NOW | RTLD_GLOBAL);
    if (!av) { const char* e = dlerror(); fail("DLOPEN_AVCODEC", e ? e : "null"); }

    auto mock_reset = reinterpret_cast<void (*)(int)>(dlsym(av, "mock_reset"));
    auto mock_add_cap = reinterpret_cast<void (*)(const char*, const char*, int, int)>(dlsym(av, "mock_add_cap"));
    auto mock_finalize_caps = reinterpret_cast<void (*)()>(dlsym(av, "mock_finalize_caps"));
    auto mock_create_calls = reinterpret_cast<int (*)()>(dlsym(av, "mock_create_calls"));
    auto mock_destroy_calls = reinterpret_cast<int (*)()>(dlsym(av, "mock_destroy_calls"));
    auto mock_live_instances = reinterpret_cast<int (*)()>(dlsym(av, "mock_live_instances"));
    auto mock_null_destroy_calls = reinterpret_cast<int (*)()>(dlsym(av, "mock_null_destroy_calls"));
    auto mock_double_destroy_calls = reinterpret_cast<int (*)()>(dlsym(av, "mock_double_destroy_calls"));
    auto mock_create_calls_for = reinterpret_cast<int (*)(const char*)>(dlsym(av, "mock_create_calls_for"));
    auto mock_set_creatable = reinterpret_cast<void (*)(const char*, int)>(dlsym(av, "mock_set_creatable"));
    auto mock_set_max_live_slots = reinterpret_cast<void (*)(int)>(dlsym(av, "mock_set_max_live_slots"));
    auto mock_set_destroy_fail = reinterpret_cast<void (*)(int)>(dlsym(av, "mock_set_destroy_fail"));
    auto mock_set_fail_first_n = reinterpret_cast<void (*)(const char*, int)>(dlsym(av, "mock_set_fail_first_n"));

    android::MediaCodecListBuilderBase* builder = android::OhInfoBuilder_getIfOhHosted();
    if (!builder) fail("BUILDER_NULL", "OhInfoBuilder_getIfOhHosted returned null");

    auto mustBuild = [&](android::MediaCodecListWriter* w) {
        android::status_t st = builder->buildMediaCodecList(w);
        if (st != android::OK) fail("HP4", "buildMediaCodecList returned non-OK status");
    };

    if (scenario == "sdm845_phantom_hw_skipped") {
        mock_reset(0);
        mock_add_cap("OMX.rk.video_decoder.avc", "video/avc", 1, 0);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w1;
        mustBuild(&w1);
        if (hasCodec(w1, "OMX.rk.video_decoder.avc"))
            fail("HP1", "phantom HW decoder OMX.rk.video_decoder.avc must be skipped");
        if (!hasCodec(w1, "OH.Media.Codec.Decoder.Video.AVC"))
            fail("SW_MISSING", "working SW video decoder must remain listed");
        if (!hasCodec(w1, android::oh_audio::kAacName) || !hasCodec(w1, android::oh_audio::kOpusName))
            fail("AUDIO_MISSING", "software audio decoders must remain listed");
        if (mock_create_calls() != 2 || mock_create_calls_for("OMX.rk.video_decoder.avc") != 2)
            fail("PROBE_COUNT", "phantom HW must be probed twice (initial + 1 bounded retry)");
        if (mock_create_calls_for("OH.Media.Codec.Decoder.Video.AVC") != 0)
            fail("HP5", "SW decoder must never be probed");
        if (mock_destroy_calls() != 0 || mock_null_destroy_calls() != 0)
            fail("DESTROY_ON_NULL", "Destroy must not be called when CreateByName returned null");

        // Second build re-probes (no permanent negative cache) and still skips phantom HW.
        android::MediaCodecListWriter w2;
        mustBuild(&w2);
        if (hasCodec(w2, "OMX.rk.video_decoder.avc"))
            fail("HP1", "phantom HW decoder must stay skipped on second build");
        if (mock_create_calls() != 4)
            fail("HP6", "negative probe must not be permanently cached");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "transient_create_retry_recovers_within_single_build") {
        // Bounded retry once (no sleep/timer): 1st CreateByName returns null, 2nd succeeds -> listed!
        mock_reset(0);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();
        mock_set_fail_first_n("OMX.qcom.video.decoder.avc", 1);

        android::MediaCodecListWriter w1;
        mustBuild(&w1);
        if (!hasCodec(w1, "OMX.qcom.video.decoder.avc"))
            fail("HP8", "single immediate retry must recover from one transient null CreateByName");
        if (mock_create_calls_for("OMX.qcom.video.decoder.avc") != 2 ||
            mock_destroy_calls() != 1 || mock_live_instances() != 0)
            fail("RETRY_COUNTS", "expected 2 creates (1 null + 1 ok), 1 destroy, 0 live");

        // Two consecutive nulls MUST fail bounded retry (never loop >2) and omit for that build.
        mock_reset(0);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();
        mock_set_fail_first_n("OMX.qcom.video.decoder.avc", 2);

        android::MediaCodecListWriter w2;
        mustBuild(&w2);
        if (hasCodec(w2, "OMX.qcom.video.decoder.avc"))
            fail("RETRY_UNBOUNDED", "two consecutive null CreateByName must omit HW (bounded to 1 retry)");
        if (mock_create_calls_for("OMX.qcom.video.decoder.avc") != 2 || mock_destroy_calls() != 0)
            fail("RETRY_BOUND_COUNT", "expected strictly 2 create calls when both attempts return null");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "transient_hw_failure_recovers_on_rebuild") {
        mock_reset(0);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 0);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        // Build 1: transient OOM/IPC failure -> both attempts return nullptr -> omitted for this build.
        android::MediaCodecListWriter w1;
        mustBuild(&w1);
        if (hasCodec(w1, "OMX.qcom.video.decoder.avc"))
            fail("HP1", "transiently failing HW decoder must be omitted in failing build");
        if (!hasCodec(w1, "OH.Media.Codec.Decoder.Video.AVC"))
            fail("SW_MISSING", "SW decoder must remain listed during transient HW failure");
        if (mock_create_calls_for("OMX.qcom.video.decoder.avc") != 2 || mock_destroy_calls() != 0)
            fail("TRANSIENT_PROBE1", "expected 2 failed probes (initial + 1 retry) and 0 destroys on build 1");

        // Resources/service recover: Build 2 MUST re-probe, succeed, destroy probe, and list HW decoder.
        mock_set_creatable("OMX.qcom.video.decoder.avc", 1);
        android::MediaCodecListWriter w2;
        mustBuild(&w2);
        if (!hasCodec(w2, "OMX.qcom.video.decoder.avc"))
            fail("HP6", "recovered HW decoder must be re-probed and listed after transient failure");
        if (mock_create_calls_for("OMX.qcom.video.decoder.avc") != 3 ||
            mock_destroy_calls() != 1 || mock_live_instances() != 0)
            fail("HP2", "recovered HW decoder must be probed once more and cleanly destroyed");

        // Service restart with HDF now broken: Build 3 MUST re-probe live state and drop broken HW!
        mock_set_creatable("OMX.qcom.video.decoder.avc", 0);
        android::MediaCodecListWriter w3;
        mustBuild(&w3);
        if (hasCodec(w3, "OMX.qcom.video.decoder.avc"))
            fail("STALE_POS", "positive probe must not survive service restart when HW breaks");
        if (mock_create_calls_for("OMX.qcom.video.decoder.avc") != 5 || mock_destroy_calls() != 1)
            fail("REPROBE3", "rebuild after service restart must re-probe live OH state");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "two_hw_decoders_single_slot") {
        // Two working HW decoders sharing ONE hardware slot: Destroy(probe1) MUST run BEFORE CreateByName(probe2).
        mock_reset(0);
        mock_set_max_live_slots(1);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OMX.qcom.video.decoder.hevc", "video/hevc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w;
        mustBuild(&w);
        if (w.records.size() != 5 ||
            w.records[2]->name != "OMX.qcom.video.decoder.avc" ||
            w.records[3]->name != "OMX.qcom.video.decoder.hevc" ||
            w.records[4]->name != "OH.Media.Codec.Decoder.Video.AVC")
            fail("HP2", "both single-slot HW decoders must succeed in capability order when each probe is destroyed immediately");
        if (mock_create_calls() != 2 || mock_destroy_calls() != 2 || mock_live_instances() != 0)
            fail("HP2", "expected 2 probes, 2 immediate destroys, 0 live instances");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "destroy_failure_keeps_hw_listed") {
        // CreateByName succeeded -> codec is usable -> keep listed even when Destroy returns non-OK.
        // Mock deletes local wrapper per OH native_video_decoder.cpp:479 while leaving liveInstances==1
        // to reflect an unreleased remote backend instance on Release() failure (AV_ERR_UNKNOWN == 6).
        mock_reset(0);
        mock_set_destroy_fail(6 /* AV_ERR_UNKNOWN per native_averrors.h */);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w;
        mustBuild(&w);
        if (!hasCodec(w, "OMX.qcom.video.decoder.avc"))
            fail("HP7", "HW decoder that succeeded CreateByName must stay listed when Destroy returns non-OK");
        if (!hasCodec(w, "OH.Media.Codec.Decoder.Video.AVC"))
            fail("SW_MISSING", "SW decoder must remain listed when HW Destroy fails");
        if (mock_create_calls() != 1 || mock_destroy_calls() != 1 || mock_double_destroy_calls() != 0)
            fail("DESTROY_FAIL_COUNTS", "expected 1 create, 1 destroy, 0 double-destroy");
        if (mock_live_instances() != 1)
            fail("DESTROY_FAIL_LIVE", "mock Destroy failure must accurately preserve liveInstances==1");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "d600_sw_only_unchanged") {
        mock_reset(0);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 0);
        mock_add_cap("OH.Media.Codec.Decoder.Video.HEVC", "video/hevc", 0, 0);
        mock_finalize_caps();

        android::MediaCodecListWriter w;
        mustBuild(&w);
        if (!hasCodec(w, "OH.Media.Codec.Decoder.Video.AVC") ||
            !hasCodec(w, "OH.Media.Codec.Decoder.Video.HEVC") ||
            !hasCodec(w, android::oh_audio::kAacName) ||
            !hasCodec(w, android::oh_audio::kOpusName))
            fail("HP5", "D600 SW-only decoders must all be listed identically");
        if (mock_create_calls() != 0 || mock_destroy_calls() != 0)
            fail("HP5", "D600 SW-only path must never call OH_VideoDecoder_CreateByName/Destroy");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "working_hw_probed_once_and_destroyed") {
        mock_reset(0);
        mock_add_cap("OMX.rk.video_decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w1;
        mustBuild(&w1);
        const auto* hwRec = findCodec(w1, "OMX.rk.video_decoder.avc");
        const auto* swRec = findCodec(w1, "OH.Media.Codec.Decoder.Video.AVC");
        if (!hwRec || !swRec) fail("WORKING_HW_MISSING", "both working HW and SW must be listed");
        if (hwRec->rank != 0x10 || swRec->rank != 0x100) fail("RANK", "unexpected codec rank");
        if (!(hwRec->attrs & android::MediaCodecInfo::kFlagIsHardwareAccelerated))
            fail("ATTRS", "working HW missing hardware flag");
        if (mock_create_calls() != 1) fail("CREATE_COUNT", "working HW must be probed once");
        if (mock_destroy_calls() != 1 || mock_live_instances() != 0 || mock_double_destroy_calls() != 0)
            fail("HP2", "working HW probe instance leaked or destroy mismatch");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "mixed_phantom_and_working_hw") {
        mock_reset(0);
        mock_add_cap("OMX.rk.video_decoder.avc", "video/avc", 1, 0);
        mock_add_cap("OMX.qcom.video.decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w;
        mustBuild(&w);
        if (hasCodec(w, "OMX.rk.video_decoder.avc")) fail("HP1", "phantom HW must be skipped");
        if (w.records.size() != 4 ||
            w.records[2]->name != "OMX.qcom.video.decoder.avc" ||
            w.records[3]->name != "OH.Media.Codec.Decoder.Video.AVC")
            fail("ORDER", "mixed listing must preserve capability order (working HW then SW)");
        if (mock_create_calls() != 3 || mock_destroy_calls() != 1 || mock_live_instances() != 0)
            fail("HP2", "expected 3 probes (2 phantom + 1 working), 1 destroy, 0 live");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "concurrent_8_threads_lockfree") {
        mock_reset(15);  // 15ms inside CreateByName to verify lock-free TSan safety
        mock_add_cap("OMX.qcom.video.decoder.hevc", "video/hevc", 1, 1);
        mock_add_cap("OMX.rk.video_decoder.hevc", "video/hevc", 1, 0);
        mock_add_cap("OH.Media.Codec.Decoder.Video.HEVC", "video/hevc", 0, 1);
        mock_finalize_caps();

        constexpr int kThreads = 8;
        std::atomic<int> ready{0};
        std::atomic<bool> go{false};
        std::vector<std::thread> threads;
        std::vector<int> listedCounts(kThreads, 0);
        for (int i = 0; i < kThreads; ++i) {
            threads.emplace_back([&, i] {
                ready.fetch_add(1);
                while (!go.load()) std::this_thread::yield();
                android::MediaCodecListWriter w;
                mustBuild(&w);
                if (hasCodec(w, "OMX.rk.video_decoder.hevc")) fail("HP1", "phantom listed concurrently");
                if (!hasCodec(w, "OMX.qcom.video.decoder.hevc")) fail("QCOM_CONC", "working HW missing concurrently");
                if (!hasCodec(w, "OH.Media.Codec.Decoder.Video.HEVC")) fail("SW_CONC", "SW missing concurrently");
                listedCounts[i] = static_cast<int>(w.records.size());
            });
        }
        while (ready.load() < kThreads) std::this_thread::yield();
        go.store(true);
        for (auto& t : threads) t.join();

        for (int c : listedCounts) {
            if (c != 4) fail("CONC_COUNT", "expected 2 audio + 1 working HW + 1 SW = 4");
        }
        if (mock_create_calls_for("OMX.qcom.video.decoder.hevc") != kThreads ||
            mock_destroy_calls() != kThreads || mock_live_instances() != 0)
            fail("HP2", "concurrent destroy/leak mismatch");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    if (scenario == "missing_probe_symbols_fail_closed") {
        mock_reset(0);
        mock_add_cap("OMX.rk.video_decoder.avc", "video/avc", 1, 1);
        mock_add_cap("OH.Media.Codec.Decoder.Video.AVC", "video/avc", 0, 1);
        mock_finalize_caps();

        android::MediaCodecListWriter w;
        mustBuild(&w);
        if (hasCodec(w, "OMX.rk.video_decoder.avc"))
            fail("HP3", "missing probe symbols must fail closed and omit unusable HW decoder");
        if (!hasCodec(w, "OH.Media.Codec.Decoder.Video.AVC"))
            fail("SW_MISSING", "SW decoder must remain listed when probe symbols missing");
        if (mock_create_calls() != 0 || mock_destroy_calls() != 0 || mock_live_instances() != 0)
            fail("PARTIAL_SYM_CALL", "partial/missing probe symbols must never invoke CreateByName or Destroy");
        std::cout << "PASS " << scenario << "\n";
        return 0;
    }

    fail("UNKNOWN_SCENARIO", scenario);
    return 1;
}
"""

SCENARIOS_FULL = (
    "sdm845_phantom_hw_skipped",
    "transient_create_retry_recovers_within_single_build",
    "transient_hw_failure_recovers_on_rebuild",
    "two_hw_decoders_single_slot",
    "destroy_failure_keeps_hw_listed",
    "d600_sw_only_unchanged",
    "working_hw_probed_once_and_destroyed",
    "mixed_phantom_and_working_hw",
    "concurrent_8_threads_lockfree",
)


def pick_compiler():
    env_cxx = os.environ.get("CXX")
    if env_cxx:
        resolved = shutil.which(env_cxx)
        if not resolved:
            raise RuntimeError(f"explicit CXX={env_cxx!r} not found")
        return resolved
    found = shutil.which("clang++")
    if found:
        return found
    for root in (
        Path(os.environ.get("AOSP_ROOT", "")),
        Path.home() / "team_workspace/aosp.17.0.0.r1",
        Path("/data/src/aosp.17.0.0.r1"),
    ):
        cand = root / "prebuilts/clang/host/linux-x86/clang-r584948b/bin/clang++"
        if root != Path("") and cand.is_file():
            return str(cand)
    return shutil.which("c++")


def build_variant(compiler, temp_dir, builder_src, variant_name, omit_mode=None, tsan=False, is_gcc=False):
    vdir = temp_dir / variant_name
    vdir.mkdir(parents=True, exist_ok=True)
    inc = temp_dir / "stub_inc"
    common = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter"]
    if is_gcc:
        common.append("-Wno-changes-meaning")
    if tsan:
        common += ["-fsanitize=thread", "-g", "-O1"]

    bridge_cpp = vdir / "mock_bridge.cpp"
    bridge_cpp.write_text(MOCK_BRIDGE_CPP)
    bridge_so = vdir / "liboh_adapter_bridge.so"
    subprocess.run([*common, "-shared", "-fPIC", str(bridge_cpp), "-o", str(bridge_so)],
                   check=True, timeout=30)

    av_cpp = vdir / "mock_avcodec.cpp"
    av_cpp.write_text(MOCK_AVCODEC_CPP)
    av_so = vdir / "liboh_kit_avcodec.so"
    av_flags = [*common, "-shared", "-fPIC", *(f"-I{p}" for p in OH_INCLUDES)]
    if omit_mode == "both":
        av_flags.append("-DMOCK_OMIT_PROBE_SYMBOLS")
    elif omit_mode == "create":
        av_flags.append("-DMOCK_OMIT_CREATE_ONLY")
    elif omit_mode == "destroy":
        av_flags.append("-DMOCK_OMIT_DESTROY_ONLY")
    subprocess.run([*av_flags, str(av_cpp), "-o", str(av_so)], check=True, timeout=30)

    driver_cpp = vdir / "driver.cpp"
    driver_cpp.write_text(DRIVER_CPP)
    runner = vdir / "runner"
    link_flags = [
        *common, "-pthread",
        f"-I{inc}", f"-I{MEDIA}", *(f"-I{p}" for p in OH_INCLUDES),
        str(builder_src), str(driver_cpp),
        f"-Wl,-rpath,{vdir}",
    ]
    if sys.platform.startswith("linux"):
        link_flags.append("-ldl")
    subprocess.run([*link_flags, "-o", str(runner)], check=True, timeout=45)
    return runner


def run_scenario(runner, scenario):
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(runner.parent)
    env["DYLD_LIBRARY_PATH"] = str(runner.parent)
    return subprocess.run([str(runner), scenario], timeout=20, text=True, capture_output=True, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    parser.add_argument("--tsan", action="store_true")
    args = parser.parse_args()

    source = BUILDER_CPP.read_text(encoding="utf-8")
    if args.selftest_mutations:
        if mutanchors is None:
            raise RuntimeError("mutation checks require mutanchors.py")
        anchors_only = mutanchors.only()
        for label, old, _ in MUTANTS:
            if not mutanchors.check(label, source, old) and not anchors_only:
                raise RuntimeError(f"{label}: mutation anchor changed")
        if anchors_only:
            return mutanchors.done(len(MUTANTS))

    compiler = pick_compiler()
    if compiler is None:
        hostreq.skip(Path(__file__).name, "no C++ compiler")
    # GCC 13+ rejects pre-existing `decltype(&name) name` in OH_CAP_FN_LIST with -Wchanges-meaning.
    # Fail closed if the compiler version probe fails (Rule 16: never swallow exit codes).
    ver_out = subprocess.run([compiler, "--version"], text=True, capture_output=True, check=True, timeout=15).stdout
    is_gcc = "clang" not in ver_out.lower() and ("g++" in ver_out.lower() or "gcc" in ver_out.lower() or "free software foundation" in ver_out.lower())

    with tempfile.TemporaryDirectory(prefix="oh-mc-hwprobe-") as tmp:
        tdir = Path(tmp)
        for rel, body in STUB_HEADERS.items():
            p = tdir / "stub_inc" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)

        runner_full = build_variant(compiler, tdir, BUILDER_CPP, "full", omit_mode=None, tsan=args.tsan, is_gcc=is_gcc)
        for sc in SCENARIOS_FULL:
            res = run_scenario(runner_full, sc)
            print(res.stdout, end="")
            print(res.stderr, end="", file=sys.stderr)
            if res.returncode != 0:
                raise RuntimeError(f"scenario {sc} failed rc={res.returncode}")

        for mode_name in ("both", "create", "destroy"):
            runner_nosym = build_variant(
                compiler, tdir, BUILDER_CPP, f"nosym_{mode_name}", omit_mode=mode_name, tsan=args.tsan, is_gcc=is_gcc
            )
            res_nosym = run_scenario(runner_nosym, "missing_probe_symbols_fail_closed")
            print(res_nosym.stdout.rstrip() + f" [{mode_name}]")
            print(res_nosym.stderr, end="", file=sys.stderr)
            if res_nosym.returncode != 0:
                raise RuntimeError(f"scenario missing_probe_symbols_fail_closed[{mode_name}] failed rc={res_nosym.returncode}")

        if args.selftest_mutations:
            mutant_targets = {
                "HP1_drop_hw_probe_gate": (None, "sdm845_phantom_hw_skipped", "HP1:"),
                "HP2_leak_probe_destroy": (None, "two_hw_decoders_single_slot", "HP2:"),
                "HP3_missing_sym_advertises_hw": ("destroy", "missing_probe_symbols_fail_closed", "HP3:"),
                "HP4_return_status_broken": (None, "working_hw_probed_once_and_destroyed", "HP4:"),
                "HP5_probe_sw_decoders_too": (None, "d600_sw_only_unchanged", "HP5:"),
                "HP6_cache_negative_probe_forever": (None, "transient_hw_failure_recovers_on_rebuild", "HP6:"),
                "HP7_destroy_error_drops_hw": (None, "destroy_failure_keeps_hw_listed", "HP7:"),
                "HP8_no_single_retry_on_null": (None, "transient_create_retry_recovers_within_single_build", "HP8:"),
            }
            for label, old, new in MUTANTS:
                if source.count(old) != 1:
                    raise RuntimeError(f"{label} anchor not unique (count={source.count(old)})")
                msrc = tdir / f"{label}.cpp"
                msrc.write_text(source.replace(old, new, 1), encoding="utf-8")
                omit_mode, sc, marker = mutant_targets[label]
                mrunner = build_variant(
                    compiler, tdir, msrc, f"mut_{label}",
                    omit_mode=omit_mode, tsan=False, is_gcc=is_gcc,
                )
                mres = run_scenario(mrunner, sc)
                if mres.returncode != 42 or not mres.stderr.startswith(marker):
                    raise RuntimeError(
                        f"{label} survived or wrong marker: rc={mres.returncode} stderr={mres.stderr!r}"
                    )
                print(f"KILLED {label} ({mres.stderr.strip()})")
            print(f"{len(MUTANTS)}/{len(MUTANTS)} mutations killed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
