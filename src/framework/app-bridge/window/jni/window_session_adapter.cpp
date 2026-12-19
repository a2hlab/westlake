/*
 * window_session_adapter.cpp
 *
 * JNI registration for adapter.window.WindowSessionAdapter via RegisterNatives.
 * Replaces the legacy Java_adapter_window_WindowSessionAdapter_* exports
 * previously in framework/core/jni/adapter_bridge.cpp.
 *
 * Class:  adapter/window/WindowSessionAdapter  (BCP - oh-adapter-framework.jar)
 * Registered from adapter_bridge.cpp's JNI_OnLoad via
 *   register_WindowSessionAdapter(env).
 *
 * Natives: session management (incl. nativeRequestFocus /
 * nativeRequestFocusByOhToken, design focus_key_dispatch_design_v2 6.1 L2,
 * and nativeAttachSessionToSc) + surface/buffer management.  The method count
 * is whatever kMethods holds -- see the registration log line.
 */

#include "adapter_bridge.h"
#include "oh_scene_session_client.h"   // P1.3: SceneBoard main-window client
#include "oh_session_registry.h"       // OH ability token -> SessionInfo (persistentId)
#include "oh_input_bridge.h"
#include "oh_surface_bridge.h"
#include "oh_graphic_buffer_producer.h"

#include <android/log.h>
#include <atomic>
#include <cstdint>
#include <jni.h>
#include <string>
#include <surface.h>   // OHOS::Surface complete type for sptr<Surface> dtors in this TU

#define TAG "OH_WSAJNI"
#define LOG_TAG TAG
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// surfacecontrol_bridge.cpp (same .so, different TU): authoritative session
// stamp for a relayout-built SurfaceControl.  See that definition for why the
// creation-time last-session guess is not enough once a process owns two
// window sessions.
extern "C" int oh_sc_attach_session(long long handle, int32_t sessionId);

using namespace oh_adapter;

namespace {

// OH WSError::WS_ERROR_DEVICE_NOT_SUPPORT (ws_common.h) - reported for window
// kinds not connected yet (system / float windows: P2.5); the Java side maps it
// to ADD_INVALID_TYPE.
constexpr int32_t kWsErrorDeviceNotSupport = 801;
// android.view.WindowManager.LayoutParams window types / flags
constexpr int32_t kTypeBaseApplication = 1;
constexpr int32_t kTypeApplication = 2;          // Dialog (Activity token)
constexpr int32_t kFirstSubWindow = 1000;        // PopupWindow panels, attached dialog ...
constexpr int32_t kLastSubWindow = 1999;
constexpr int32_t kTypeToast = 2005;             // TYPE_TOAST (P2.3)
constexpr uint32_t kFlagNotFocusable = 0x00000008;
constexpr uint32_t kFlagNotTouchable = 0x00000010;

bool isAppSubSessionType(int32_t t)
{
    return t == kTypeApplication || (t >= kFirstSubWindow && t <= kLastSubWindow);
}
// P2.4: z band of an app sub session under its SceneBoard parent, AOSP order.
// A child window (1000..1999) sits on its parent in sub-layer order
// (WindowManagerPolicy.getSubWindowLayerFromTypeLw: MEDIA -2, MEDIA_OVERLAY -1,
// PANEL / ATTACHED_DIALOG / CAPTION_BAR 1, SUB_PANEL 2, ABOVE_SUB_PANEL 3,
// unknown 0), a later one above an earlier one of the same layer.  A Dialog
// (TYPE_APPLICATION) is no child of the main window but its sibling under the
// ActivityRecord, so it sits above the main window together with all of the
// main window's children.  OH stacks every sub session above its parent: the
// two negative sub layers cannot go below it (registered difference; SurfaceView
// no longer uses these window types).  Each band is 100 levels wide (step 2,
// odd levels are the dim layer's).
int32_t aospZBand(int32_t t)
{
    if (t == kTypeApplication) return 1000;
    switch (t) {
        case 1001: return 100;   // TYPE_APPLICATION_MEDIA          -2
        case 1004: return 200;   // TYPE_APPLICATION_MEDIA_OVERLAY  -1
        case 1000:               // TYPE_APPLICATION_PANEL           1
        case 1003:               // TYPE_APPLICATION_ATTACHED_DIALOG 1
        case 1006: return 400;   // TYPE_APPLICATION_CAPTION_BAR     1
        case 1002: return 500;   // TYPE_APPLICATION_SUB_PANEL       2
        case 1005: return 600;   // TYPE_APPLICATION_ABOVE_SUB_PANEL 3
        default:   return 300;   // unknown sub window type          0
    }
}
// ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
constexpr int32_t kOrientationUnspecified = -1;

std::string jstr(JNIEnv* env, jstring s) {
    if (!s) return "";
    const char* raw = env->GetStringUTFChars(s, nullptr);
    std::string result(raw);
    env->ReleaseStringUTFChars(s, raw);
    return result;
}

// -------- session (SceneBoard_Window_Bridge_design 5.2 / 5.4) --------
// Session key on every native below: the SceneBoard persistentId.

jlong nativeGetOHSessionService_impl(JNIEnv*, jclass) {
    return (jlong)&OhSceneSessionClient::getInstance();
}

// Returns int[6]: {persistentId, 0, displayId, w, h, wsErrCode}.  Slot 1 used
// to carry a 32-bit surfaceNodeId; node ids are 64-bit (pid << 32 | counter),
// use nativeGetSurfaceNodeId for the buffer node.
jintArray nativeCreateSession_impl(JNIEnv* env, jclass,
                                   jobject androidWindow,
                                   jstring bundleNameJ, jstring abilityNameJ,
                                   jstring moduleNameJ, jstring windowNameJ,
                                   jint androidWindowType, jint displayId,
                                   jint requestedWidth, jint requestedHeight,
                                   jint androidOrientation,
                                   jint androidWindowFlags,
                                   jlong ohTokenAddrJ,
                                   jint parentWindowId) {
    std::string bundleName  = jstr(env, bundleNameJ);
    std::string abilityName = jstr(env, abilityNameJ);
    std::string moduleName  = jstr(env, moduleNameJ);
    std::string windowName  = jstr(env, windowNameJ);
    if (moduleName.empty()) moduleName = "entry";          // HAP default
    if (abilityName.empty()) abilityName = "MainAbility";
    if (windowName.empty()) windowName = "AndroidWindow";

    jint info[6] = { -1, 0, 0, 0, 0, kWsErrorDeviceNotSupport };
    const bool isToast = androidWindowType == kTypeToast;
    if (isAppSubSessionType(androidWindowType) || isToast) {
        // P2.2 (design 7.4): Dialog / PopupWindow / attached dialog -> SceneBoard
        // sub session under parentWindowId.  The request rect is the add-time
        // size at the origin; relayout sends the AOSP-computed frame before Show.
        // P2.3: TYPE_TOAST -> the app toast of OH's own apps under SceneBoard
        // (ArkUI SubwindowOhos: APP_SUB_WINDOW + FLOATING + WINDOW_FLAG_IS_TOAST,
        // subWindowZLevel TOAST_SUB_WINDOW_Z_LEVEL); a normal app may not create
        // a WINDOW_TYPE_TOAST system window (CheckSystemWindowPermission).
        const uint32_t flags = static_cast<uint32_t>(androidWindowFlags);
        JavaVM* jvm = AdapterBridge::getInstance().getJavaVM();
        OhMainSessionResult r = OhSceneSessionClient::getInstance().connectSubSession(
                parentWindowId, (flags & kFlagNotFocusable) == 0, (flags & kFlagNotTouchable) == 0,
                windowName, 0, 0, requestedWidth, requestedHeight, jvm, androidWindow,
                false,
                isToast ? OHOS::Rosen::TOAST_SUB_WINDOW_Z_LEVEL : 0,
                isToast ? static_cast<uint32_t>(OHOS::Rosen::WindowFlag::WINDOW_FLAG_IS_TOAST) : 0u,
                isToast ? 0 : aospZBand(androidWindowType));
        info[0] = r.persistentId;
        info[2] = r.displayId;
        info[3] = r.width;
        info[4] = r.height;
        info[5] = r.wsErr;
        if (r.valid) {
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
            OHInputBridge::getInstance().subscribeMmi(r.persistentId);
#else
            LOGE("subscribeMmi staged out (OH_BRIDGE_MOD_MMI off): sub session %{public}d gets no input",
                 r.persistentId);
#endif
        }
    } else if (androidWindowType != kTypeBaseApplication) {
        // System / float windows (P2.5) are not connected yet.
        LOGW("[deferred] nativeCreateSession: androidType=%{public}d name=%{public}s parent=%{public}d "
             "flags=0x%{public}x not connected (system / float windows: P2.5)",
             (int)androidWindowType, windowName.c_str(), (int)parentWindowId, (unsigned)androidWindowFlags);
    } else {
        JavaVM* jvm = AdapterBridge::getInstance().getJavaVM();
        OhMainSessionResult r = OhSceneSessionClient::getInstance().connectMainSession(
                static_cast<uint64_t>(ohTokenAddrJ), bundleName, moduleName, abilityName, windowName,
                displayId, requestedWidth, requestedHeight, jvm, androidWindow);
        info[0] = r.persistentId;
        info[2] = r.displayId;
        info[3] = r.width;
        info[4] = r.height;
        info[5] = r.wsErr;
        if (r.valid) {
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
            // Process-level MMI consumer (once), routed by agentWindowId ==
            // persistentId; mirrors OH InputTransferStation::AddInputWindow.
            OHInputBridge::getInstance().subscribeMmi(r.persistentId);
#else
            LOGE("subscribeMmi staged out (OH_BRIDGE_MOD_MMI off): session %{public}d gets no input",
                 r.persistentId);
#endif
            if (androidOrientation != kOrientationUnspecified) {
                OhSceneSessionClient::getInstance().updateOrientation(r.persistentId, androidOrientation);
            }
        }
    }

    jintArray result = env->NewIntArray(6);
    env->SetIntArrayRegion(result, 0, 6, info);
    return result;
}

// Sub session (P2.2): the AOSP-computed frame is its request rect (OH MoveTo /
// Resize -> UpdateSessionRect).  Main-window geometry is SceneBoard's
// (UpdateRect); OH's own client does not push it either: accepted, not forwarded.
jint nativeUpdateSessionRect_impl(JNIEnv*, jclass,
                                  jint sessionId, jint x, jint y,
                                  jint width, jint height) {
    int32_t rc = OhSceneSessionClient::getInstance().updateSessionRect(sessionId, x, y, width, height);
    if (rc != 1) {
        return rc;
    }
    static std::atomic<bool> s_once { false };
    if (!s_once.exchange(true)) {
        LOGI("[noEquiv] nativeUpdateSessionRect(session=%{public}d [%{public}d,%{public}d %{public}dx%{public}d]): "
             "main-window rect comes from SceneBoard UpdateRect, not pushed by the client",
             (int)sessionId, (int)x, (int)y, (int)width, (int)height);
    }
    return 0;
}

// Input truth layer (Input_Adapter_design_v2 ch8.7): hotRects is a flat
// {x, y, w, h} tuple array (window-relative); empty/null means whole-window
// hit area.  See OhSceneSessionClient::updateInputTruth.
jint nativeUpdateInputTruth_impl(JNIEnv* env, jclass,
                                 jint sessionId, jboolean touchable,
                                 jintArray hotRects) {
    jint* elems = nullptr;
    jsize n = 0;
    if (hotRects != nullptr) {
        n = env->GetArrayLength(hotRects);
        elems = env->GetIntArrayElements(hotRects, nullptr);
    }
    int rc = OhSceneSessionClient::getInstance().updateInputTruth(
            sessionId, touchable == JNI_TRUE,
            reinterpret_cast<const int32_t*>(elems), static_cast<int32_t>(n));
    if (elems != nullptr) {
        env->ReleaseIntArrayElements(hotRects, elems, JNI_ABORT);
    }
    return rc;
}

// First drawn frame: DrawingCompleted + RemoveStartingWindow (once per session).
jint nativeNotifyDrawingCompleted_impl(JNIEnv*, jclass, jint sessionId) {
    return OhSceneSessionClient::getInstance().notifyFirstFrame(sessionId);
}

void nativeDestroySession_impl(JNIEnv*, jclass, jint sessionId) {
    OhSceneSessionClient::getInstance().disconnect(sessionId);
}

// Visibility: Background / Foreground (idempotent in the client).
jint nativeHideWindow_impl(JNIEnv*, jclass, jint sessionId) {
    return OhSceneSessionClient::getInstance().hide(sessionId);
}

jint nativeShowWindow_impl(JNIEnv*, jclass, jint sessionId) {
    return OhSceneSessionClient::getInstance().show(sessionId);
}

jint nativeRequestFocus_impl(JNIEnv*, jclass, jint sessionId) {
    return OhSceneSessionClient::getInstance().requestFocus(sessionId);
}

jint nativeRequestSessionBack_impl(JNIEnv*, jclass, jint sessionId, jboolean moveToBackground) {
    return OhSceneSessionClient::getInstance().requestSessionBack(sessionId, moveToBackground == JNI_TRUE);
}

jint nativeTerminateSession_impl(JNIEnv*, jclass, jint sessionId, jint resultCode) {
    return OhSceneSessionClient::getInstance().terminateSession(sessionId, resultCode);
}

jint nativeTerminateSessionWithResult_impl(JNIEnv* env, jclass, jint sessionId, jint resultCode,
        jstring jAction, jstring jUri, jstring jType, jstring jExtrasJson, jboolean jHasData) {
    auto toStr = [env](jstring s) -> std::string {
        if (!s) return {};
        const char* p = env->GetStringUTFChars(s, nullptr);
        std::string out = p ? p : "";
        if (p) env->ReleaseStringUTFChars(s, p);
        return out;
    };
    return OhSceneSessionClient::getInstance().terminateSessionWithResult(
            sessionId, resultCode,
            toStr(jAction), toStr(jUri), toStr(jType), toStr(jExtrasJson),
            jHasData == JNI_TRUE);
}

jint nativeRequestFocusByOhToken_impl(JNIEnv*, jclass, jlong ohTokenAddr) {
    return OhSceneSessionClient::getInstance().requestFocusByOhToken(
            static_cast<uint64_t>(ohTokenAddr));
}

// Runtime setRequestedOrientation for an existing main window
// (WindowSessionAdapter.applyRequestedOrientation).
jint ws_update_orientation(JNIEnv*, jclass, jint sessionId, jint androidOrientation) {
    return OhSceneSessionClient::getInstance().updateOrientation(sessionId, androidOrientation);
}

// App-requested system bar visibility for a main window
// (WindowSessionAdapter.applySystemBarRequest, design 5.12).
jint ws_set_system_bar(JNIEnv*, jclass, jint sessionId, jboolean statusEnable, jboolean navEnable) {
    return OhSceneSessionClient::getInstance().setSystemBarEnable(
            sessionId, statusEnable == JNI_TRUE, navEnable == JNI_TRUE);
}

// The buffer node (adapter SELF_DRAWING child), 0 for an unknown session.
jlong nativeGetSurfaceNodeId_impl(JNIEnv*, jclass, jint sessionId) {
    return static_cast<jlong>(OhSceneSessionClient::getInstance().getChildNodeId(sessionId));
}

// P5-41 semantic alignment: return this window's system-bar avoid area as an
// int[8] {statusL,statusT,statusR,statusB, navL,navT,navR,navB} (AOSP l/t/r/b)
// so WindowSessionAdapter.relayout can build the AOSP InsetsState.
jintArray nativeGetSystemBarInsets_impl(JNIEnv* env, jclass, jint sessionId) {
    int32_t rects[8];
    OhSceneSessionClient::getInstance().getSystemBarInsets(sessionId, rects);
    jintArray arr = env->NewIntArray(8);
    if (arr != nullptr) {
        env->SetIntArrayRegion(arr, 0, 8, rects);
    }
    return arr;
}
jint nativeInjectTouchEvent_impl(JNIEnv*, jclass,
                                 jint sessionId, jint action,
                                 jfloat x, jfloat y,
                                 jlong downTime, jlong eventTime) {
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
    // Single-pointer by construction: the Java native signature carries one
    // (x, y) pair.  See oh_input_bridge.h TouchPointer.
    oh_adapter::TouchPointer p;
    p.id = 0;
    p.toolType = 1;      // AMOTION_EVENT_TOOL_TYPE_FINGER
    p.x = x;
    p.y = y;
    p.pressure = 1.0f;
    return OHInputBridge::getInstance().injectTouchEvent(
            sessionId, action, /*source=*/0x00001002 /* AINPUT_SOURCE_TOUCHSCREEN */,
            &p, 1, downTime, eventTime);
#else
    // MMI bridge lands at 6.6 (OH_BRIDGE_MOD_MMI). Injection is the
    // Android-side input path; staged out it must fail loudly rather
    // than report a delivered event.
    LOGE("injectTouchEvent staged out (OH_BRIDGE_MOD_MMI off): session %{public}d", sessionId);
    return -1;   // explicit error: 0 would read as success to the Java caller
#endif
}

// Stamps the authoritative sessionId onto a relayout-built SurfaceControl.
// Called by WindowSessionAdapter.relayout right after Builder.build(); the
// stamp then rides every nativeCopyFromSurfaceControl copy, so BBQ resolves
// the correct per-session OHNativeWindow instead of guessing from the
// process-global last-created session (wrong for multi-window processes).
void nativeAttachSessionToSc_impl(JNIEnv*, jclass, jlong scHandle, jint sessionId) {
    if (oh_sc_attach_session(static_cast<long long>(scHandle), sessionId) != 0) {
        LOGE("nativeAttachSessionToSc: invalid SurfaceControl handle 0x%{public}llx (session=%{public}d)",
             (unsigned long long)scHandle, (int)sessionId);
    }
}

// -------- task windows (Android task in-process, stage T1) --------
// Window key: the root window keeps its persistentId; every other Activity of
// the same task gets an adapter alias window id (OhSceneSessionClient).

// Extra SELF_DRAWING child appended on top under sessionId's root node.
// Returns int[6] in the nativeCreateSession layout:
// {windowId, 0, displayId, w, h, wsErrCode}; windowId = -1 on failure.
jintArray nativeAttachTaskWindow_impl(JNIEnv* env, jclass, jint sessionId, jstring windowNameJ) {
    std::string windowName = jstr(env, windowNameJ);
    if (windowName.empty()) windowName = "AndroidWindow";
    OhMainSessionResult r;
    const int32_t windowId = OhSceneSessionClient::getInstance().attachTaskWindow(
            sessionId, windowName, &r);
    jint info[6] = { windowId >= 0 ? windowId : -1, 0, r.displayId, r.width, r.height, r.wsErr };
    jintArray result = env->NewIntArray(6);
    if (result != nullptr) {
        env->SetIntArrayRegion(result, 0, 6, info);
    }
    return result;
}

void nativeDetachTaskWindow_impl(JNIEnv*, jclass, jint windowId) {
    OhSceneSessionClient::getInstance().detachTaskWindow(windowId);
}

// Child-node visibility of one window (root id or alias); 0 / -1.
jint nativeSetTaskWindowVisible_impl(JNIEnv*, jclass, jint windowId, jboolean visible) {
    return OhSceneSessionClient::getInstance().setTaskWindowVisible(windowId, visible == JNI_TRUE);
}

// REORDER_TO_FRONT: move a window's child node to the top of its session; 0 / -1.
jint nativeMoveTaskWindowToTop_impl(JNIEnv*, jclass, jint windowId) {
    return OhSceneSessionClient::getInstance().moveTaskWindowToTop(windowId);
}

// SceneBoard persistentId of the main session AMS delivered for an OH ability
// token (the OhSessionRegistry entry connectMainSession uses); -1 if unknown.
jint nativeGetPersistentIdForOhToken_impl(JNIEnv*, jclass, jlong ohTokenAddr) {
    OhAbilitySessionRecord info;
    if (ohTokenAddr == 0 ||
        !OhSessionRegistry::GetInstance().Find(static_cast<uint64_t>(ohTokenAddr), info)) {
        return -1;
    }
    return info.persistentId;
}

// -------- surface / buffer --------

jboolean nativeCreateOHSurface_impl(JNIEnv* env, jclass,
                                    jint sessionId, jstring windowName,
                                    jint width, jint height, jint format,
                                    jint siL, jint siT, jint siR, jint siB) {
    std::string name = jstr(env, windowName);
    bool result = OHSurfaceBridge::getInstance().createSurface(
            sessionId, name.c_str(), width, height, format,
            siL, siT, siR, siB);
    return (jboolean)result;
}

jlong nativeGetSurfaceHandle_impl(JNIEnv*, jclass,
                                  jint sessionId, jint width, jint height,
                                  jint format) {
    return OHSurfaceBridge::getInstance().getSurfaceHandle(
            sessionId, width, height, format);
}

void nativeNotifySurfaceDrawingCompleted_impl(JNIEnv*, jclass, jint sessionId) {
    OHSurfaceBridge::getInstance().notifyDrawingCompleted(sessionId);
}

void nativeUpdateSurfaceSize_impl(JNIEnv*, jclass,
                                  jint sessionId, jint x, jint y, jint width, jint height) {
    OHSurfaceBridge::getInstance().updateSurfaceSize(sessionId, x, y, width, height);
}

void nativeDestroyOHSurface_impl(JNIEnv*, jclass, jint sessionId) {
    OHSurfaceBridge::getInstance().destroySurface(sessionId);
}

// Dim / blur-behind layer (P2.2, AOSP Dimmer): one frame of the dim
// appearance of the Task that windowId belongs to (WindowSessionAdapter +
// DimAnimator drive it; any thread - RSTransactionProxy locks internally).
jint nativeSetDim_impl(JNIEnv*, jclass, jint taskKey, jint windowId, jint rgb, jfloat alpha,
                       jfloat blurRadius) {
    return OhSceneSessionClient::getInstance().setDim(taskKey, windowId, static_cast<uint32_t>(rgb), alpha,
                                                      blurRadius);
}

jintArray nativeDequeueBuffer_impl(JNIEnv* env, jclass,
                                   jlong producerHandle, jint width, jint height,
                                   jint format, jlong usage) {
    auto* producer = reinterpret_cast<OHGraphicBufferProducer*>(producerHandle);
    if (!producer) {
        LOGE("nativeDequeueBuffer: null producer handle");
        return nullptr;
    }
    int slot = -1, fenceFd = -1;
    int ret = producer->dequeueBuffer(&slot, &fenceFd, width, height, format, usage);
    if (ret != 0) {
        LOGE("nativeDequeueBuffer: dequeueBuffer failed (ret=%{public}d)", ret);
        return nullptr;
    }
    int32_t bufWidth = 0, bufHeight = 0, stride = 0, bufFormat = 0;
    producer->getBufferInfo(slot, &bufWidth, &bufHeight, &stride, &bufFormat);
    int dmabufFd = producer->getBufferFd(slot);

    jintArray result = env->NewIntArray(6);
    jint info[6] = { slot, fenceFd, dmabufFd, bufWidth, bufHeight, stride };
    env->SetIntArrayRegion(result, 0, 6, info);
    return result;
}

jint nativeQueueBuffer_impl(JNIEnv*, jclass,
                            jlong producerHandle, jint slot, jint fenceFd,
                            jlong timestamp,
                            jint cropLeft, jint cropTop, jint cropRight,
                            jint cropBottom) {
    auto* producer = reinterpret_cast<OHGraphicBufferProducer*>(producerHandle);
    if (!producer) {
        LOGE("nativeQueueBuffer: null producer handle");
        return -1;
    }
    return producer->queueBuffer(slot, fenceFd, timestamp,
                                 cropLeft, cropTop, cropRight, cropBottom);
}

jint nativeCancelBuffer_impl(JNIEnv*, jclass,
                             jlong producerHandle, jint slot, jint fenceFd) {
    auto* producer = reinterpret_cast<OHGraphicBufferProducer*>(producerHandle);
    if (!producer) {
        LOGE("nativeCancelBuffer: null producer handle");
        return -1;
    }
    return producer->cancelBuffer(slot, fenceFd);
}

const JNINativeMethod kMethods[] = {
    // session
    {"nativeGetOHSessionService", "()J", (void*)nativeGetOHSessionService_impl},
    {"nativeCreateSession",
        "(Ljava/lang/Object;Ljava/lang/String;Ljava/lang/String;"
        "Ljava/lang/String;Ljava/lang/String;IIIIIIJI)[I",
        (void*)nativeCreateSession_impl},
    {"nativeUpdateSessionRect",        "(IIIII)I",   (void*)nativeUpdateSessionRect_impl},
    {"nativeUpdateInputTruth",         "(IZ[I)I",    (void*)nativeUpdateInputTruth_impl},
    {"nativeNotifyDrawingCompleted",   "(I)I",       (void*)nativeNotifyDrawingCompleted_impl},
    {"nativeDestroySession",           "(I)V",       (void*)nativeDestroySession_impl},
    {"nativeHideWindow",               "(I)I",       (void*)nativeHideWindow_impl},
    {"nativeShowWindow",               "(I)I",       (void*)nativeShowWindow_impl},
    {"nativeRequestFocus",             "(I)I",       (void*)nativeRequestFocus_impl},
    {"nativeRequestFocusByOhToken",    "(J)I",       (void*)nativeRequestFocusByOhToken_impl},
    {"nativeRequestSessionBack",       "(IZ)I",      (void*)nativeRequestSessionBack_impl},
    {"nativeTerminateSession",         "(II)I",      (void*)nativeTerminateSession_impl},
    {"nativeTerminateSessionWithResult",
        "(IILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Z)I",
        (void*)nativeTerminateSessionWithResult_impl},
    {"nativeUpdateSessionOrientation", "(II)I",      (void*)ws_update_orientation},
    {"nativeSetSystemBarEnable",       "(IZZ)I",     (void*)ws_set_system_bar},
    {"nativeGetSurfaceNodeId",         "(I)J",       (void*)nativeGetSurfaceNodeId_impl},
    {"nativeGetSystemBarInsets",       "(I)[I",      (void*)nativeGetSystemBarInsets_impl},
    {"nativeInjectTouchEvent",         "(IIFFJJ)I",  (void*)nativeInjectTouchEvent_impl},
    {"nativeAttachSessionToSc",        "(JI)V",      (void*)nativeAttachSessionToSc_impl},

    // task windows (stage T1)
    {"nativeAttachTaskWindow",         "(ILjava/lang/String;)[I", (void*)nativeAttachTaskWindow_impl},
    {"nativeDetachTaskWindow",         "(I)V",       (void*)nativeDetachTaskWindow_impl},
    {"nativeSetTaskWindowVisible",     "(IZ)I",      (void*)nativeSetTaskWindowVisible_impl},
    {"nativeMoveTaskWindowToTop",      "(I)I",       (void*)nativeMoveTaskWindowToTop_impl},
    {"nativeGetPersistentIdForOhToken", "(J)I",      (void*)nativeGetPersistentIdForOhToken_impl},

    // surface / buffer
    {"nativeCreateOHSurface",
        "(ILjava/lang/String;IIIIIII)Z",
        (void*)nativeCreateOHSurface_impl},
    {"nativeGetSurfaceHandle",         "(IIII)J",    (void*)nativeGetSurfaceHandle_impl},
    {"nativeNotifySurfaceDrawingCompleted", "(I)V",  (void*)nativeNotifySurfaceDrawingCompleted_impl},
    {"nativeUpdateSurfaceSize",        "(IIIII)V",   (void*)nativeUpdateSurfaceSize_impl},
    {"nativeDestroyOHSurface",         "(I)V",       (void*)nativeDestroyOHSurface_impl},
    {"nativeSetDim",                   "(IIIFF)I",   (void*)nativeSetDim_impl},
    {"nativeDequeueBuffer",            "(JIIIJ)[I",  (void*)nativeDequeueBuffer_impl},
    {"nativeQueueBuffer",              "(JIIJIIII)I",(void*)nativeQueueBuffer_impl},
    {"nativeCancelBuffer",             "(JII)I",     (void*)nativeCancelBuffer_impl},
};

}  // namespace

int register_WindowSessionAdapter(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/window/WindowSessionAdapter");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_WindowSessionAdapter: FindClass returned null");
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(clazz);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        LOGE("register_WindowSessionAdapter: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_WindowSessionAdapter: OK %{public}d methods",
             (int)(sizeof(kMethods) / sizeof(kMethods[0])));
    }
    return rc;
}
