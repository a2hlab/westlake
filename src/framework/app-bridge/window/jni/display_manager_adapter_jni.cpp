// ============================================================================
// display_manager_adapter_jni.cpp
//
// JNI bridge for adapter.window.DisplayManagerAdapter → OH Rosen DisplayManager.
// Compiled into liboh_adapter_bridge.so; loaded by OHEnvironment static init.
//
// Authoritative spec: doc/window_manager_ipc_adapter_design.html §1.1
//
// Registered through register_DisplayManagerAdapter (adapter_bridge.cpp JNI
// table) with short implementation names; the Java natives are short too
// (nativeWidth, nativeCutouts, ...).  Methods are non-instance / non-CRITICAL,
// regular ABI: (JNIEnv*, jclass).
//
// Display-info snapshot (2026-09-16).  On Android, Display.getRealMetrics /
// getRotation / getRefreshRate never leave the process: DisplayManagerGlobal
// keeps a PropertyInvalidatedCache keyed on cache_key.display_info, and DMS in
// system_server bumps that nonce (DisplayInfoProxy.set) whenever a display
// changes.  Here that nonce was never written (no DMS, not in the zygote seed
// table), so every one of those calls came through getDisplayInfo() -- and
// every native below used to do DisplayManager::GetDefaultDisplay() (one IPC)
// plus a Display getter that re-fetches DisplayInfo (a second IPC).  Measured
// 2026-09-16 on the Toutiao cold start: 806 of the main thread's 888 startup
// binder transactions were DMS GetDisplayInfo, issued from measure / resume /
// relayout.  This file now restores both halves of the contract:
//   - one snapshot of the default display, filled with GetDefaultDisplaySync +
//     GetDisplayInfoWithCache and the few extra queries (available area,
//     cutout, rounded corners, colour spaces, HDR), served to every accessor
//     without IPC;
//   - an OH IDisplayListener that, on OnCreate / OnDestroy / OnChange, drops
//     the snapshot, bumps cache_key.display_info (the DMS duty) and forwards
//     the event to the Java side for the registered IDisplayManagerCallbacks.
// While the listener is not registered the snapshot is not served (bypass),
// exactly the rule PropertyInvalidatedCache applies to an unset nonce.
//
// All accessors are guarded against a missing display to avoid SEGV during
// early-boot adapter init when OH DisplayManagerService may not be ready.
// ============================================================================

#include <jni.h>
#include <android/log.h>
#include <mutex>
#include <vector>

#include "display_manager.h"
#include "display.h"
#include "display_info.h"
#include "dm_common.h"
#include "cutout_info.h"

#include "adapter_bridge.h"
#include "package_cache_invalidator.h"   // AdapterNonceBump / AdapterNonceDisable

#define LOG_TAG "OH_DisplayMgrAdapter"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace {
// No fallback display values (SceneBoard_Window_Bridge_design ch.10, P1.3):
// a missing OH display is reported, never replaced by an invented 1280x720.

constexpr const char* kDisplayInfoNonceKey = "cache_key.display_info";

// Android DisplayManagerGlobal.EVENT_DISPLAY_* (the IDisplayManagerCallback
// contract), mapped from IDisplayListener::OnCreate / OnChange / OnDestroy.
constexpr int kEventDisplayAdded   = 1;
constexpr int kEventDisplayChanged = 2;
constexpr int kEventDisplayRemoved = 3;

struct DisplaySnapshot {
    bool valid = false;
    uint64_t id = 0;
    int32_t width = 0;
    int32_t height = 0;
    uint32_t refreshRate = 0;
    int32_t dpi = 0;
    float xDpi = 0.f;
    float yDpi = 0.f;
    float density = 0.f;
    uint32_t rotation = 0;
    int32_t state = 0;                 // Android Display.STATE_*
    int32_t avail[4] = {0, 0, 0, 0};   // x, y, w, h
    std::vector<uint32_t> refreshRates;
    std::vector<uint32_t> colorSpaces;
    std::vector<uint32_t> hdrFormats;
    int32_t corners[4] = {0, 0, 0, 0}; // TL, TR, BL, BR radii
    std::vector<int32_t> cutouts;      // (x, y, w, h) * N
};

std::mutex g_mu;
DisplaySnapshot g_snap;
bool g_listenerUp = false;
bool g_nonceDisabled = false;
jclass g_javaClass = nullptr;
jmethodID g_onOhDisplayEvent = nullptr;

int32_t ToAndroidState(OHOS::Rosen::DisplayState s) {
    using OHOS::Rosen::DisplayState;
    switch (s) {
        case DisplayState::ON:           return 2;  // STATE_ON
        case DisplayState::OFF:          return 1;  // STATE_OFF
        case DisplayState::DOZE:         return 3;
        case DisplayState::DOZE_SUSPEND: return 4;
        case DisplayState::VR:           return 5;
        case DisplayState::ON_SUSPEND:   return 6;
        case DisplayState::UNKNOWN:
        default:                         return 0;  // STATE_UNKNOWN
    }
}

// Forward the OH event to DisplayManagerAdapter.onOhDisplayEvent(long, int),
// which fans it out to the IDisplayManagerCallbacks the app registered.  The
// class object is bound at registration time (register_DisplayManagerAdapter);
// a binder thread's FindClass would work for a BCP class too, but the bound
// ref is the one that cannot go wrong.
void NotifyJava(uint64_t displayId, int event) {
    if (!g_javaClass || !g_onOhDisplayEvent) {
        LOGW("display event %{public}d before the Java side was seen; callbacks not notified", event);
        return;
    }
    JNIEnv* env = oh_adapter::AdapterBridge::getInstance().getEnv();
    if (!env) {
        LOGE("onOhDisplayEvent: no JNIEnv on this thread");
        return;
    }
    env->CallStaticVoidMethod(g_javaClass, g_onOhDisplayEvent,
                              static_cast<jlong>(displayId), static_cast<jint>(event));
    if (env->ExceptionCheck()) {
        LOGE("onOhDisplayEvent: Java exception");
        env->ExceptionClear();
    }
}

void OnDisplayEvent(OHOS::Rosen::DisplayId id, int event, const char* why) {
    {
        std::lock_guard<std::mutex> lk(g_mu);
        g_snap.valid = false;
    }
    LOGI("display %{public}llu %{public}s: snapshot dropped", static_cast<unsigned long long>(id), why);
    // The DMS duty: every process's DisplayManagerGlobal cache is invalid now.
    oh_adapter::AdapterNonceBump(kDisplayInfoNonceKey, why);
    NotifyJava(static_cast<uint64_t>(id), event);
}

class AdapterDisplayListener : public OHOS::Rosen::DisplayManager::IDisplayListener {
public:
    void OnCreate(OHOS::Rosen::DisplayId id) override { OnDisplayEvent(id, kEventDisplayAdded, "OnCreate"); }
    void OnDestroy(OHOS::Rosen::DisplayId id) override { OnDisplayEvent(id, kEventDisplayRemoved, "OnDestroy"); }
    void OnChange(OHOS::Rosen::DisplayId id) override { OnDisplayEvent(id, kEventDisplayChanged, "OnChange"); }
};

OHOS::sptr<AdapterDisplayListener> g_listener;

// Bring up the change source.  Called under g_mu.  A failure leaves the
// snapshot in bypass and parks the AOSP cache system-wide (NONCE_DISABLED),
// so nothing can serve a stale display; retried on the next fill.
bool EnsureListenerLocked() {
    if (g_listenerUp) return true;
    if (!g_listener) g_listener = new AdapterDisplayListener();
    auto rc = OHOS::Rosen::DisplayManager::GetInstance().RegisterDisplayListener(g_listener);
    if (rc != OHOS::Rosen::DMError::DM_OK) {
        LOGE("RegisterDisplayListener failed rc=%{public}d -- display snapshot stays in bypass",
             static_cast<int>(rc));
        if (!g_nonceDisabled) {
            oh_adapter::AdapterNonceDisable(kDisplayInfoNonceKey, "RegisterDisplayListener failed");
            g_nonceDisabled = true;
        }
        return false;
    }
    g_listenerUp = true;
    g_nonceDisabled = false;
    LOGI("registered OH IDisplayListener; cache_key.display_info now driven from this process");
    // The DMS start-up duty: whoever cached before this process existed may
    // hold a stale display (e.g. across a zygote restart).
    oh_adapter::AdapterNonceBump(kDisplayInfoNonceKey, "display listener up");
    return true;
}

// Fill the snapshot from OH.  Called under g_mu.  Returns false when OH
// reports no default display (the caller then answers its documented default
// and nothing is cached).
bool FillLocked() {
    auto d = OHOS::Rosen::DisplayManager::GetInstance().GetDefaultDisplaySync();
    if (!d) {
        LOGW("OH GetDefaultDisplaySync() returned null");
        return false;
    }
    auto info = d->GetDisplayInfoWithCache();
    if (!info) info = d->GetDisplayInfo();
    if (!info) {
        LOGW("OH Display::GetDisplayInfo() returned null");
        return false;
    }
    DisplaySnapshot s;
    s.id = static_cast<uint64_t>(info->GetDisplayId());
    s.width = info->GetWidth();
    s.height = info->GetHeight();
    s.refreshRate = info->GetRefreshRate();
    s.dpi = info->GetDpi();
    // OH Display only exposes a single dpi for both axes; DisplayInfo carries
    // per-axis values, use them when present.
    s.xDpi = info->GetXDpi() > 0.f ? info->GetXDpi() : static_cast<float>(s.dpi);
    s.yDpi = info->GetYDpi() > 0.f ? info->GetYDpi() : static_cast<float>(s.dpi);
    s.density = info->GetVirtualPixelRatio();
    // OH Rosen::Rotation enum values 0..3 align with Android Surface.ROTATION_*.
    s.rotation = static_cast<uint32_t>(info->GetRotation());
    s.state = ToAndroidState(info->GetDisplayState());
    s.refreshRates = info->GetSupportedRefreshRate();
    s.colorSpaces = info->GetColorSpaces();
    s.hdrFormats = info->GetHdrFormats();
    if (s.colorSpaces.empty()) (void)d->GetSupportedColorSpaces(s.colorSpaces);
    if (s.hdrFormats.empty()) (void)d->GetSupportedHDRFormats(s.hdrFormats);

    OHOS::Rosen::DMRect rect;
    if (d->GetAvailableArea(rect) == OHOS::Rosen::DMError::DM_OK) {
        s.avail[0] = rect.posX_;  s.avail[1] = rect.posY_;
        s.avail[2] = static_cast<int32_t>(rect.width_);  s.avail[3] = static_cast<int32_t>(rect.height_);
    } else {
        s.avail[2] = s.width;  s.avail[3] = s.height;
    }
    std::vector<OHOS::Rosen::RoundedCorner> corners;
    if (d->GetRoundedCorner(corners) == OHOS::Rosen::DMError::DM_OK) {
        for (auto& c : corners) {
            int r = static_cast<int>(c.radius);
            switch (c.type) {
                case OHOS::Rosen::CornerType::TOP_LEFT:     s.corners[0] = r; break;
                case OHOS::Rosen::CornerType::TOP_RIGHT:    s.corners[1] = r; break;
                case OHOS::Rosen::CornerType::BOTTOM_LEFT:  s.corners[2] = r; break;
                case OHOS::Rosen::CornerType::BOTTOM_RIGHT: s.corners[3] = r; break;
                default: break;
            }
        }
    }
    auto cutout = d->GetCutoutInfo(info);
    if (cutout) {
        for (const auto& r : cutout->GetBoundingRects()) {
            s.cutouts.push_back(r.posX_);
            s.cutouts.push_back(r.posY_);
            s.cutouts.push_back(static_cast<int32_t>(r.width_));
            s.cutouts.push_back(static_cast<int32_t>(r.height_));
        }
    }
    s.valid = true;
    g_snap = s;
    LOGI("display snapshot: id=%{public}llu %{public}dx%{public}d @%{public}u dpi=%{public}d "
         "density=%{public}.2f rot=%{public}u state=%{public}d avail=[%{public}d,%{public}d,%{public}d,%{public}d]",
         static_cast<unsigned long long>(s.id), s.width, s.height, s.refreshRate, s.dpi, s.density,
         s.rotation, s.state, s.avail[0], s.avail[1], s.avail[2], s.avail[3]);
    return true;
}

// Copy of the current snapshot.  `valid` is false when OH has no display or
// the change source is down (bypass: filled from OH each call, not stored).
DisplaySnapshot Get() {
    std::lock_guard<std::mutex> lk(g_mu);
    const bool cacheable = EnsureListenerLocked();
    if (g_snap.valid && cacheable) return g_snap;
    if (!FillLocked()) {
        DisplaySnapshot none;
        return none;
    }
    DisplaySnapshot copy = g_snap;
    if (!cacheable) g_snap.valid = false;
    return copy;
}

void BindJava(JNIEnv* env, jclass clazz) {
    if (g_javaClass || !env || !clazz) return;
    jmethodID m = env->GetStaticMethodID(clazz, "onOhDisplayEvent", "(JI)V");
    if (m == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGW("DisplayManagerAdapter.onOhDisplayEvent not found -- runtime jar predates the display "
             "change bridge; IDisplayManagerCallbacks will not be notified");
        return;
    }
    g_javaClass = static_cast<jclass>(env->NewGlobalRef(clazz));
    g_onOhDisplayEvent = m;
}

jintArray ToIntArray(JNIEnv* env, const std::vector<uint32_t>& v) {
    jintArray arr = env->NewIntArray(static_cast<jsize>(v.size()));
    if (!v.empty() && arr) {
        std::vector<jint> tmp(v.begin(), v.end());
        env->SetIntArrayRegion(arr, 0, static_cast<jsize>(tmp.size()), tmp.data());
    }
    return arr;
}
}  // namespace

extern "C" {

// ---- C entry for the libhwui ADisplay bridge -------------------------------
//
// frameworks/base/libs/hwui/oh_hwui_adisplay.cpp implements the four ADisplay_*
// NDK functions DeviceInfo::updateDisplayInfo() needs.  That file cannot link
// against OH's DisplayManager -- libhwui is built by AOSP Soong and knows
// nothing about the OH kits -- so it reaches this entry point through dlsym on
// liboh_adapter_bridge.so instead.  Direction 1 could declare the OH NDK
// extern "C" and link it directly; that is the one thing which does not carry
// over, and dlsym is the cross-.so technique direction 1 itself used elsewhere.
//
// Returns 0 and fills the out params when OH reports a display, non-zero
// otherwise.  It never invents one: an honest failure lets the caller take its
// documented SDR fallback instead of reporting hardware that is not there.
// The Java accessors below follow the same rule: no display -> ERROR log and
// IllegalStateException (P1.3; they used to answer invented defaults).
__attribute__((visibility("default")))
int oh_display_query_primary(uint64_t* outId, int32_t* outWidth, int32_t* outHeight,
                             uint32_t* outRefreshRate) {
    DisplaySnapshot s = Get();
    if (!s.valid) return -1;
    if (outId) *outId = s.id;
    if (outWidth) *outWidth = s.width;
    if (outHeight) *outHeight = s.height;
    if (outRefreshRate) *outRefreshRate = s.refreshRate;
    return 0;
}

// Default display id, for the INTERNAL/EXTERNAL decision in
// ADisplay_getDisplayType.  On a single-panel device this equals the id above;
// keeping it a separate call preserves the distinction on multi-display OH
// devices rather than assuming they can never differ.
__attribute__((visibility("default")))
int oh_display_default_id(uint64_t* outId) {
    DisplaySnapshot s = Get();
    if (!s.valid || !outId) return -1;
    *outId = s.id;
    return 0;
}

}  // extern "C"

// ---------------------------------------------------------------------------
// Java natives (adapter.window.DisplayManagerAdapter).  Basic 8 + the G2.0
// extras (window_manager_ipc_adapter_design §1.1.5.2) so DisplayInfo can be
// populated completely enough for setContentView / findMode / Choreographer
// not to throw.  Every one serves from the snapshot.
// ---------------------------------------------------------------------------
namespace {

// Snapshot of a real display, or ERROR + pending IllegalStateException (the
// caller then returns 0, which Java never sees past the exception).
bool Require(JNIEnv* env, DisplaySnapshot& s, const char* what) {
    s = Get();
    if (s.valid) return true;
    LOGE("%{public}s: OH default display unavailable - no fallback value is invented", what);
    jclass ise = env->FindClass("java/lang/IllegalStateException");
    if (ise != nullptr) {
        env->ThrowNew(ise, "OH default display unavailable");
        env->DeleteLocalRef(ise);
    }
    return false;
}

jintArray dm_windowContextGeometry(JNIEnv* env, jclass) {
    DisplaySnapshot s;
    if (!Require(env, s, "nativeWindowContextGeometry")) return nullptr;
    const jint values[] = {s.width, s.height, s.dpi, static_cast<jint>(s.rotation)};
    jintArray result = env->NewIntArray(4);
    if (result) env->SetIntArrayRegion(result, 0, 4, values);
    return result;
}

jint dm_width(JNIEnv* env, jclass)       { DisplaySnapshot s; return Require(env, s, "nativeWidth") ? s.width : 0; }
jint dm_height(JNIEnv* env, jclass)      { DisplaySnapshot s; return Require(env, s, "nativeHeight") ? s.height : 0; }
jint dm_refreshRate(JNIEnv* env, jclass) { DisplaySnapshot s; return Require(env, s, "nativeRefreshRate") ? static_cast<jint>(s.refreshRate) : 0; }
jint dm_dpi(JNIEnv* env, jclass)         { DisplaySnapshot s; return Require(env, s, "nativeDpi") ? s.dpi : 0; }
jint dm_rotation(JNIEnv* env, jclass)    { DisplaySnapshot s; return Require(env, s, "nativeRotation") ? static_cast<jint>(s.rotation) : 0; }
jfloat dm_xDpi(JNIEnv* env, jclass)      { DisplaySnapshot s; return Require(env, s, "nativeXDpi") ? s.xDpi : 0.f; }
jfloat dm_yDpi(JNIEnv* env, jclass)      { DisplaySnapshot s; return Require(env, s, "nativeYDpi") ? s.yDpi : 0.f; }
jfloat dm_density(JNIEnv* env, jclass)   { DisplaySnapshot s; return Require(env, s, "nativeDensity") ? s.density : 0.f; }
// STATE_UNKNOWN (0) is Android's own answer for an unknown display state.
jint dm_state(JNIEnv*, jclass)           { DisplaySnapshot s = Get(); return s.valid ? s.state : 0; }
jlong dm_id(JNIEnv* env, jclass)         { DisplaySnapshot s; return Require(env, s, "nativeId") ? static_cast<jlong>(s.id) : 0L; }

// Empty array on failure; Java falls back to [current refresh rate].
jintArray dm_refreshRates(JNIEnv* env, jclass) {
    DisplaySnapshot s = Get();
    return ToIntArray(env, s.valid ? s.refreshRates : std::vector<uint32_t>());
}

// {x, y, width, height}; the whole display when OH reports no available area
// (FillLocked); no display at all -> IllegalStateException.
jintArray dm_availableArea(JNIEnv* env, jclass) {
    DisplaySnapshot s;
    if (!Require(env, s, "nativeAvailableArea")) return nullptr;
    jint vals[4] = { 0, 0, 0, 0 };
    for (int i = 0; i < 4; ++i) vals[i] = s.avail[i];
    jintArray arr = env->NewIntArray(4);
    if (arr) env->SetIntArrayRegion(arr, 0, 4, vals);
    return arr;
}

// Java uses these for DisplayInfo.supportedColorModes (or falls back to [DEFAULT]).
jintArray dm_colorSpaces(JNIEnv* env, jclass) {
    DisplaySnapshot s = Get();
    return ToIntArray(env, s.valid ? s.colorSpaces : std::vector<uint32_t>());
}

jintArray dm_hdrFormats(JNIEnv* env, jclass) {
    DisplaySnapshot s = Get();
    return ToIntArray(env, s.valid ? s.hdrFormats : std::vector<uint32_t>());
}

// {topLeft, topRight, bottomLeft, bottomRight} radii; zeros without rounded corners.
jintArray dm_roundedCorners(JNIEnv* env, jclass) {
    DisplaySnapshot s = Get();
    jint radii[4] = { 0, 0, 0, 0 };
    if (s.valid) { for (int i = 0; i < 4; ++i) radii[i] = s.corners[i]; }
    jintArray arr = env->NewIntArray(4);
    if (arr) env->SetIntArrayRegion(arr, 0, 4, radii);
    return arr;
}

// Cutout bounding rects flattened as (x,y,w,h)*N; empty without a cutout.
jintArray dm_cutouts(JNIEnv* env, jclass) {
    DisplaySnapshot s = Get();
    const std::vector<int32_t>& flat = s.cutouts;
    jintArray arr = env->NewIntArray(static_cast<jsize>(s.valid ? flat.size() : 0));
    if (s.valid && !flat.empty() && arr) {
        env->SetIntArrayRegion(arr, 0, static_cast<jsize>(flat.size()), flat.data());
    }
    return arr;
}

const JNINativeMethod kWindowContextMethod = {
    "nativeWindowContextGeometry", "()[I", (void*)dm_windowContextGeometry
};

const JNINativeMethod kMethods[] = {
    {"nativeWidth",          "()I",  (void*)dm_width},
    {"nativeHeight",         "()I",  (void*)dm_height},
    {"nativeRefreshRate",    "()I",  (void*)dm_refreshRate},
    {"nativeDpi",            "()I",  (void*)dm_dpi},
    {"nativeRotation",       "()I",  (void*)dm_rotation},
    {"nativeXDpi",           "()F",  (void*)dm_xDpi},
    {"nativeYDpi",           "()F",  (void*)dm_yDpi},
    {"nativeDensity",        "()F",  (void*)dm_density},
    {"nativeRefreshRates",   "()[I", (void*)dm_refreshRates},
    {"nativeAvailableArea",  "()[I", (void*)dm_availableArea},
    {"nativeState",          "()I",  (void*)dm_state},
    {"nativeId",             "()J",  (void*)dm_id},
    {"nativeColorSpaces",    "()[I", (void*)dm_colorSpaces},
    {"nativeHdrFormats",     "()[I", (void*)dm_hdrFormats},
    {"nativeRoundedCorners", "()[I", (void*)dm_roundedCorners},
    {"nativeCutouts",        "()[I", (void*)dm_cutouts},
};

}  // namespace

int register_DisplayManagerAdapter(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/window/DisplayManagerAdapter");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_DisplayManagerAdapter: FindClass returned null");
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, kMethods, sizeof(kMethods) / sizeof(kMethods[0]));
    if (rc == JNI_OK) {
        // The bridge can also run with older Java jars that lack WindowContext geometry.
        if (env->GetStaticMethodID(clazz, kWindowContextMethod.name, kWindowContextMethod.signature)) {
            rc = env->RegisterNatives(clazz, &kWindowContextMethod, 1);
        } else if (env->ExceptionCheck()) {
            env->ExceptionClear();
        }
    }
    if (rc == JNI_OK) {
        BindJava(env, clazz);
    } else {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        LOGE("register_DisplayManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
    }
    env->DeleteLocalRef(clazz);
    return rc == JNI_OK ? JNI_OK : JNI_ERR;
}
