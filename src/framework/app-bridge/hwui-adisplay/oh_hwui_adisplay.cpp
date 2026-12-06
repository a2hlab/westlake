/*
 * oh_hwui_adisplay.cpp -- the four ADisplay_* entry points, for a process with
 * no SurfaceFlinger.
 *
 * Why this file exists
 * --------------------
 * DeviceInfo::updateDisplayInfo() (libs/hwui/DeviceInfo.cpp:41) calls
 * ADisplay_acquirePhysicalDisplays and aborts outright when it returns <= 0:
 *
 *     LOG_ALWAYS_FATAL("Failed to acquire physical displays for WCG support!");
 *
 * AOSP's implementation (frameworks/native/libs/nativedisplay/ADisplay.cpp:122)
 * answers from SurfaceComposerClient::getPhysicalDisplayIds(), i.e. from
 * SurfaceFlinger.  There is none in this process, so that implementation can
 * only fail -- into that LOG_ALWAYS_FATAL.
 *
 * Compiled into libhwui itself, so these definitions satisfy libhwui's own
 * references instead of libnativedisplay's.  The placement is inherited from
 * the direction-1 build (hwui_oh_abi_patch.cpp:489-615), which met the same
 * abort the same way; the four bodies below are ported from it.
 *
 * Linkage
 * -------
 * These are NOT extern "C".  The real declarations live in namespace android
 * with C++ linkage (frameworks/native/libs/nativedisplay/include/apex/display.h
 * :28,63-85), so libhwui references them mangled, e.g.
 *   _ZN7android32ADisplay_acquirePhysicalDisplaysEPPPNS_8ADisplayE
 * An extern "C" definition produces a different symbol entirely and silently
 * fails to displace anything -- the reference stays bound to libnativedisplay.
 * The header is included rather than the prototypes retyped, so the signatures
 * cannot drift out of match.
 *
 * What changed from direction 1, and why
 * --------------------------------------
 * Direction 1 declared OH's display NDK extern "C" and linked it directly, its
 * libhwui being cross-compiled in the same (musl) world as OH.  Direction 2's
 * libhwui is built by AOSP Soong, which knows nothing about the OH kits, so the
 * OH query is reached with dlsym on liboh_adapter_bridge.so
 * (framework/app-bridge/window/jni/display_manager_adapter_jni.cpp).  That is
 * the cross-.so technique direction 1 used for its own hwui hooks; only the
 * transport differs, not the answer.
 *
 * Logging is a bring-up probe, so it goes through OH_PROBE (log/oh_probe.h):
 * off by default, opened with "hilog -b D -T Adapter_Probe" (T-7 switch,
 * debug_bridge_design_v2.html 3.6).  It used to be fprintf(stderr) from the
 * days when hwui's liblog output did not reach hilogd; the liblog transport
 * now carries it.
 */
#include <apex/display.h>

#include <dlfcn.h>
#include <log/oh_probe.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

namespace {

constexpr uint32_t kAdisplayMagic = 0x41444953;  // 'ADIS'

// hwui hands back the same opaque pointer it received from acquire, so each
// display is wrapped in a handle we own.  Magic + pointer identity let release
// and getDisplayType reject anything that did not come from here.
struct OhAdisplayHandle {
    uint32_t magic;
    int      valid;        // 0 = OH reported no display; the SDR fallback path
    uint64_t id;
    int32_t  width;
    int32_t  height;
    uint32_t refreshRate;
};

typedef int (*QueryPrimaryFn)(uint64_t*, int32_t*, int32_t*, uint32_t*);
typedef int (*DefaultIdFn)(uint64_t*);

// RTLD_NOLOAD: attach to the bridge only if the process already loaded it.
// This must never be the thing that pulls it in.
void* bridgeHandle() {
    static void* h = dlopen("liboh_adapter_bridge.so", RTLD_NOW | RTLD_NOLOAD);
    return h;
}

template <typename Fn>
Fn bridgeSym(const char* name) {
    void* h = bridgeHandle();
    if (h == nullptr) return nullptr;
    return reinterpret_cast<Fn>(dlsym(h, name));
}

}  // namespace

namespace android {

int ADisplay_acquirePhysicalDisplays(ADisplay*** outDisplays) {
    if (outDisplays == nullptr) return -1;

    OhAdisplayHandle* h = static_cast<OhAdisplayHandle*>(malloc(sizeof(OhAdisplayHandle)));
    if (h == nullptr) return -1;
    h->magic = kAdisplayMagic;
    h->valid = 0;
    h->id = 0;
    h->width = 0;
    h->height = 0;
    h->refreshRate = 0;

    static QueryPrimaryFn query = bridgeSym<QueryPrimaryFn>("oh_display_query_primary");
    int rc = (query != nullptr) ? query(&h->id, &h->width, &h->height, &h->refreshRate) : -1;
    if (rc == 0) {
        h->valid = 1;
        OH_PROBE("[OH_ADisplay] acquirePhysicalDisplays via OH -> id=%llu %dx%d %uHz",
                 (unsigned long long)h->id, h->width, h->height, h->refreshRate);
    } else {
        // The OH query failed (or the bridge is not loaded yet).  Keep the handle
        // with valid=0 so getPreferredWideColorFormat reports the SDR default and
        // hwui starts; say so loudly rather than letting a zero-display answer
        // turn into LOG_ALWAYS_FATAL.
        OH_PROBE("[OH_ADisplay] acquirePhysicalDisplays: OH query rc=%d (bridge=%p)"
                 " - using SDR fallback (sRGB + R8G8B8A8)",
                 rc, bridgeHandle());
    }

    ADisplay** arr = static_cast<ADisplay**>(malloc(sizeof(ADisplay*)));
    if (arr == nullptr) {
        free(h);
        return -1;
    }
    arr[0] = reinterpret_cast<ADisplay*>(h);
    *outDisplays = arr;
    return 1;
}

ADisplayType ADisplay_getDisplayType(ADisplay* display) {
    // OH exposes no INTERNAL/EXTERNAL split, so the mapping direction 1 settled
    // on is: the default display is the built-in panel, anything else is
    // external.  On this device (single MIPI panel) that is always INTERNAL, and
    // it still scales to a multi-display OH device instead of hard-coding it.
    OhAdisplayHandle* h = reinterpret_cast<OhAdisplayHandle*>(display);
    if (h == nullptr || h->magic != kAdisplayMagic || h->valid == 0) {
        // Fallback or foreign handle: hwui needs exactly one INTERNAL display to
        // drive WCG init, and INTERNAL is the safe reading of "unknown".
        return DISPLAY_TYPE_INTERNAL;
    }

    static DefaultIdFn defaultId = bridgeSym<DefaultIdFn>("oh_display_default_id");
    uint64_t def = 0;
    if (defaultId == nullptr || defaultId(&def) != 0) {
        OH_PROBE("[OH_ADisplay] default display id unavailable - reporting INTERNAL");
        return DISPLAY_TYPE_INTERNAL;
    }
    return (h->id == def) ? DISPLAY_TYPE_INTERNAL : DISPLAY_TYPE_EXTERNAL;
}

void ADisplay_getPreferredWideColorFormat(ADisplay* /*display*/, ADataSpace* outDataspace,
                                          AHardwareBuffer_Format* outPixelFormat) {
    // sRGB + R8G8B8A8 unconditionally.
    //
    // Direction 1 walked OH's advertised colour spaces here and reported
    // DISPLAY_P3 when it found it.  That query is not reproduced because OH
    // answers it with DM_ERROR_DEVICE_NOT_SUPPORT on this device -- observed as
    // "DMS: GetSupportedColorSpaces: ret 801" -- so the walk had exactly one
    // possible outcome, the one below.  sRGB is therefore the measured answer,
    // not a placeholder; a device that does advertise P3 is the extension point,
    // and it belongs with a real colour-space query rather than a loop over data
    // we cannot obtain.
    //
    // The pixel format stays R8G8B8A8 regardless: hwui's F16 path needs an
    // F16-capable EGL config, which this GPU does not advertise.
    if (outDataspace != nullptr) *outDataspace = ADATASPACE_SRGB;
    if (outPixelFormat != nullptr) *outPixelFormat = AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM;
}

void ADisplay_release(ADisplay** displays) {
    if (displays == nullptr) return;
    OhAdisplayHandle* h = reinterpret_cast<OhAdisplayHandle*>(displays[0]);
    if (h != nullptr && h->magic == kAdisplayMagic) {
        h->magic = 0;
        free(h);
    }
    free(displays);
}

}  // namespace android
