/*
 * oh_session_stage.cpp
 *
 * See oh_session_stage.h.  Design: SceneBoard_Window_Bridge_design.html ch.7
 * (per-method classes R / S / D / internal; rules in 7.1).
 *
 * Log vocabulary (7.1): "bridged" for R, "noEquiv" for S, "deferred" for D.
 */
#include "oh_session_stage.h"

#include <cstdarg>
#include <ctime>
#include <mutex>

#include "oh_scene_session_client.h"

#define LOG_TAG "OH_SessionStage"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

// oh_input_bridge.cpp (MMI module): inject into the window's Android
// InputChannel.  Declared here so this TU does not need the AOSP input headers.
int32_t OhInputInjectKey(int32_t sessionId, int32_t action, int32_t keyCode,
                         int64_t downTime, int64_t eventTime, uint32_t* outSeq);
// Stage T1 input route: the window (root persistentId or task-window alias)
// that input addressed to this session currently goes to.
int32_t OhInputResolveTarget(int32_t sessionId);

namespace {

using OHOS::Rosen::WSError;
using OHOS::Rosen::WMError;

constexpr int32_t kAndroidKeyBack = 4;      // KeyEvent.KEYCODE_BACK
constexpr int32_t kAndroidActionDown = 0;
constexpr int32_t kAndroidActionUp = 1;

int64_t NowNs()
{
    struct timespec ts {};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

// RAII attach for binder threads; detaches only if this scope attached.
class ScopedEnv {
public:
    explicit ScopedEnv(JavaVM* jvm) : jvm_(jvm)
    {
        if (jvm_ == nullptr) {
            return;
        }
        if (jvm_->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6) == JNI_EDETACHED) {
            if (jvm_->AttachCurrentThread(&env_, nullptr) == JNI_OK) {
                attached_ = true;
            } else {
                env_ = nullptr;
            }
        }
    }
    ~ScopedEnv()
    {
        if (attached_) {
            jvm_->DetachCurrentThread();
        }
    }
    JNIEnv* env() const { return env_; }

private:
    JavaVM* jvm_ = nullptr;
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

std::mutex g_stagesMutex;
std::map<int32_t, OHOS::wptr<OhSessionStage>> g_stages;

#define NO_EQUIV(why)                                                        \
    do {                                                                     \
        static std::atomic<bool> s_once { false };                           \
        LogOnce(s_once, __func__, "noEquiv", why);                           \
    } while (0)

#define DEFERRED(why)                                                        \
    do {                                                                     \
        static std::atomic<bool> s_once { false };                           \
        LogOnce(s_once, __func__, "deferred", why);                          \
    } while (0)

}  // namespace

// ============================================================================
// Construction / plumbing
// ============================================================================

OhSessionStage::OhSessionStage(int32_t persistentId, JavaVM* jvm, jobject androidWindow)
    : persistentId_(persistentId), jvm_(jvm)
{
    ScopedEnv scoped(jvm_);
    JNIEnv* env = scoped.env();
    if (env == nullptr || androidWindow == nullptr) {
        LOGE("OhSessionStage(%{public}d): no JNIEnv or androidWindow - Java callbacks disabled",
             persistentId_.load());
    } else {
        jclass local = env->FindClass("adapter/window/WindowCallbackBridge");
        if (local == nullptr) {
            env->ExceptionClear();
            LOGE("OhSessionStage(%{public}d): FindClass(adapter/window/WindowCallbackBridge) failed",
                 persistentId_.load());
        } else {
            bridgeClass_ = reinterpret_cast<jclass>(env->NewGlobalRef(local));
            env->DeleteLocalRef(local);
            jmethodID ctor = env->GetMethodID(bridgeClass_, "<init>", "(Ljava/lang/Object;)V");
            jobject obj = ctor != nullptr ? env->NewObject(bridgeClass_, ctor, androidWindow) : nullptr;
            if (obj == nullptr) {
                env->ExceptionClear();
                LOGE("OhSessionStage(%{public}d): WindowCallbackBridge construction failed", persistentId_.load());
            } else {
                bridge_ = env->NewGlobalRef(obj);
                env->DeleteLocalRef(obj);
            }
        }
    }
    std::lock_guard<std::mutex> lock(g_stagesMutex);
    g_stages[persistentId_.load()] = OHOS::wptr<OhSessionStage>(this);
    LOGI("OhSessionStage(%{public}d) created bridge=%{public}p", persistentId_.load(), (void*)bridge_);
}

OhSessionStage::~OhSessionStage()
{
    {
        std::lock_guard<std::mutex> lock(g_stagesMutex);
        auto it = g_stages.find(persistentId_.load());
        if (it != g_stages.end() && it->second.GetRefPtr() == this) {
            g_stages.erase(it);
        }
    }
    ScopedEnv scoped(jvm_);
    if (JNIEnv* env = scoped.env()) {
        if (bridge_ != nullptr) {
            env->DeleteGlobalRef(bridge_);
        }
        if (bridgeClass_ != nullptr) {
            env->DeleteGlobalRef(bridgeClass_);
        }
    }
    LOGI("OhSessionStage(%{public}d) destroyed", persistentId_.load());
}

void OhSessionStage::setPersistentId(int32_t persistentId)
{
    std::lock_guard<std::mutex> lock(g_stagesMutex);
    const int32_t old = persistentId_.exchange(persistentId);
    auto it = g_stages.find(old);
    if (it != g_stages.end() && it->second.GetRefPtr() == this) {
        g_stages.erase(it);
    }
    g_stages[persistentId] = OHOS::wptr<OhSessionStage>(this);
    LOGI("OhSessionStage(%{public}d) keyed (was %{public}d)", persistentId, old);
}

OHOS::sptr<OhSessionStage> OhSessionStage::Find(int32_t persistentId)
{
    std::lock_guard<std::mutex> lock(g_stagesMutex);
    auto it = g_stages.find(persistentId);
    return it == g_stages.end() ? nullptr : it->second.promote();
}

void OhSessionStage::CallJava(const char* method, const char* sig, ...)
{
    if (bridge_ == nullptr || bridgeClass_ == nullptr) {
        LOGE("CallJava(%{public}s): no Java bridge for persistentId=%{public}d", method, persistentId_.load());
        return;
    }
    ScopedEnv scoped(jvm_);
    JNIEnv* env = scoped.env();
    if (env == nullptr) {
        LOGE("CallJava(%{public}s): no JNIEnv", method);
        return;
    }
    jmethodID mid = env->GetMethodID(bridgeClass_, method, sig);
    if (mid == nullptr) {
        env->ExceptionClear();
        LOGE("CallJava: WindowCallbackBridge.%{public}s%{public}s not found", method, sig);
        return;
    }
    va_list args;
    va_start(args, sig);
    env->CallVoidMethodV(bridge_, mid, args);
    va_end(args);
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
        LOGE("CallJava: WindowCallbackBridge.%{public}s threw", method);
    }
}

void OhSessionStage::LogOnce(std::atomic<bool>& flag, const char* method, const char* klass, const char* why)
{
    if (!flag.exchange(true)) {
        LOGI("[%{public}s] %{public}s persistentId=%{public}d: %{public}s", klass, method, persistentId_.load(), why);
    }
}

void OhSessionStage::BridgeFocus(bool focused, const char* source)
{
    LOGI("[bridged] %{public}s(%{public}d) persistentId=%{public}d -> windowFocusChanged",
         source, focused ? 1 : 0, persistentId_.load());
    CallJava("onUpdateFocusStatus", "(Z)V", static_cast<jboolean>(focused));
}

// ============================================================================
// 8.1 lifecycle / visibility
// ============================================================================

WSError OhSessionStage::SetActive(bool active)
{
    LOGI("[bridged] SetActive(%{public}d) persistentId=%{public}d", active ? 1 : 0, persistentId_.load());
    CallJava("onUpdateActiveStatus", "(ZI)V", static_cast<jboolean>(active), static_cast<jint>(1));
    return WSError::WS_OK;
}

void OhSessionStage::NotifySessionForeground(uint32_t reason, bool withAnimation)
{
    LOGI("[bridged] NotifySessionForeground reason=%{public}u anim=%{public}d persistentId=%{public}d",
         reason, withAnimation ? 1 : 0, persistentId_.load());
    OhSceneSessionClient::getInstance().onForeground(persistentId_.load());
    CallJava("onNotifyForeground", "()V");
}

void OhSessionStage::NotifySessionBackground(uint32_t reason, bool withAnimation, bool isFromInnerkits)
{
    LOGI("[bridged] NotifySessionBackground reason=%{public}u anim=%{public}d innerkits=%{public}d "
         "persistentId=%{public}d", reason, withAnimation ? 1 : 0, isFromInnerkits ? 1 : 0, persistentId_.load());
    OhSceneSessionClient::getInstance().onBackground(persistentId_.load());
    CallJava("onNotifyBackground", "()V");
}

WSError OhSessionStage::NotifyWindowVisibility(bool isVisible)
{
    LOGI("[bridged] NotifyWindowVisibility(%{public}d) persistentId=%{public}d", isVisible ? 1 : 0,
         persistentId_.load());
    CallJava("onNotifyWindowVisibility", "(Z)V", static_cast<jboolean>(isVisible));
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyDestroy()
{
    LOGI("[bridged] NotifyDestroy persistentId=%{public}d", persistentId_.load());
    OhSceneSessionClient::getInstance().onDestroy(persistentId_.load());
    CallJava("onNotifyDestroy", "()V");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyParentLifecycleEvent(OHOS::Rosen::ParentLifeCycleEvent eventType)
{
    // Sub-window only (P2); a main window has no parent.
    LOGW("NotifyParentLifecycleEvent(%{public}d) on main window persistentId=%{public}d - unexpected, ignored",
         static_cast<int32_t>(eventType), persistentId_.load());
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyWindowOcclusionState(const OHOS::Rosen::WindowVisibilityState state)
{
    NO_EQUIV("Android has no app-facing occlusion callback; occlusion-driven stop arrives as an AMS transaction");
    return WSError::WS_OK;
}

void OhSessionStage::NotifyForegroundInteractiveStatus(bool interactive)
{
    NO_EQUIV("pause / resume arrive through AMS ScheduleAbilityTransaction");
}

void OhSessionStage::NotifyLifecyclePausedStatus()
{
    NO_EQUIV("pause arrives through AMS ScheduleAbilityTransaction");
}

void OhSessionStage::NotifyAppUseControlStatus(bool isUseControl)
{
    NO_EQUIV("OH app-use control has no Android counterpart");
}

WSError OhSessionStage::NotifyDialogStateChange(bool isForeground)
{
    NO_EQUIV("OH dialog state notification has no Android counterpart");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyWindowAttachStateChange(bool isAttach)
{
    NO_EQUIV("sent only to clients that registered an attach listener; the adapter does not");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateLSState(bool isLSState)
{
    NO_EQUIV("lock-screen state has no window-level Android callback");
    return WSError::WS_OK;
}

// ============================================================================
// 8.2 layout / configuration
// ============================================================================

WSError OhSessionStage::UpdateRect(const OHOS::Rosen::WSRect& rect, OHOS::Rosen::SizeChangeReason reason,
    const OHOS::Rosen::SceneAnimationConfig& /*config*/,
    const std::map<OHOS::Rosen::AvoidAreaType, OHOS::Rosen::AvoidArea>& avoidAreas)
{
    // Answered on the binder thread (design 4.3): Connect waits for the first one.
    OhSceneSessionClient::getInstance().onUpdateRect(persistentId_.load(), rect.posX_, rect.posY_,
        rect.width_, rect.height_, static_cast<uint32_t>(reason));
    CallJava("onUpdateWindowRect", "(IIIIZI)V",
             static_cast<jint>(rect.posX_), static_cast<jint>(rect.posY_),
             static_cast<jint>(rect.posX_ + rect.width_), static_cast<jint>(rect.posY_ + rect.height_),
             static_cast<jboolean>(false), static_cast<jint>(reason));
    for (const auto& kv : avoidAreas) {
        const OHOS::Rosen::AvoidArea& a = kv.second;
        CallJava("onUpdateAvoidArea", "(IIIII)V", static_cast<jint>(kv.first),
                 static_cast<jint>(a.topRect_.posX_), static_cast<jint>(a.topRect_.posY_),
                 static_cast<jint>(a.bottomRect_.posX_ + static_cast<int32_t>(a.bottomRect_.width_)),
                 static_cast<jint>(a.bottomRect_.posY_ + static_cast<int32_t>(a.bottomRect_.height_)));
    }
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateGlobalDisplayRectFromServer(const OHOS::Rosen::WSRect& rect,
    OHOS::Rosen::SizeChangeReason reason)
{
    LOGI("[bridged] UpdateGlobalDisplayRectFromServer [%{public}d,%{public}d %{public}dx%{public}d] "
         "reason=%{public}u persistentId=%{public}d", rect.posX_, rect.posY_, rect.width_, rect.height_,
         static_cast<uint32_t>(reason), persistentId_.load());
    CallJava("onUpdateGlobalDisplayRect", "(IIII)V",
             static_cast<jint>(rect.posX_), static_cast<jint>(rect.posY_),
             static_cast<jint>(rect.posX_ + rect.width_), static_cast<jint>(rect.posY_ + rect.height_));
    return WSError::WS_OK;
}

void OhSessionStage::UpdateDensity()
{
    LOGI("[bridged] UpdateDensity persistentId=%{public}d", persistentId_.load());
    CallJava("onUpdateDensity", "()V");
}

WSError OhSessionStage::UpdateOrientation()
{
    LOGI("[bridged] UpdateOrientation persistentId=%{public}d", persistentId_.load());
    CallJava("onUpdateOrientation", "()V");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetCurrentRotation(int32_t currentRotation)
{
    // Also sent by the server inside Connect (Session::ConnectInner).
    LOGI("[bridged] SetCurrentRotation(%{public}d) persistentId=%{public}d", currentRotation, persistentId_.load());
    CallJava("onSetCurrentRotation", "(I)V", static_cast<jint>(currentRotation));
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateDisplayId(uint64_t displayId)
{
    const uint64_t from = displayId_.exchange(displayId);
    LOGI("[bridged] UpdateDisplayId %{public}llu -> %{public}llu persistentId=%{public}d",
         (unsigned long long)from, (unsigned long long)displayId, persistentId_.load());
    CallJava("onUpdateDisplayId", "(JJ)V", static_cast<jlong>(from), static_cast<jlong>(displayId));
    return WSError::WS_OK;
}

void OhSessionStage::NotifyDisplayMove(OHOS::Rosen::DisplayId from, OHOS::Rosen::DisplayId to)
{
    displayId_.store(to);
    LOGI("[bridged] NotifyDisplayMove %{public}llu -> %{public}llu persistentId=%{public}d",
         (unsigned long long)from, (unsigned long long)to, persistentId_.load());
    CallJava("onUpdateDisplayId", "(JJ)V", static_cast<jlong>(from), static_cast<jlong>(to));
}

WSError OhSessionStage::UpdateWindowMode(const OHOS::Rosen::WindowModeInfo& windowModeInfo)
{
    LOGI("[bridged] UpdateWindowMode(%{public}u) persistentId=%{public}d",
         static_cast<uint32_t>(windowModeInfo.windowMode), persistentId_.load());
    CallJava("onUpdateWindowMode", "(I)V", static_cast<jint>(windowModeInfo.windowMode));
    return WSError::WS_OK;
}

void OhSessionStage::SetUniqueVirtualPixelRatio(bool useUniqueDensity, float virtualPixelRatio)
{
    LOGI("[bridged] SetUniqueVirtualPixelRatio(%{public}d, %{public}f) persistentId=%{public}d",
         useUniqueDensity ? 1 : 0, virtualPixelRatio, persistentId_.load());
    CallJava("onSetUniqueVirtualPixelRatio", "(ZF)V", static_cast<jboolean>(useUniqueDensity),
             static_cast<jfloat>(virtualPixelRatio));
}

void OhSessionStage::UpdateAnimationSpeed(float speed)
{
    LOGI("[bridged] UpdateAnimationSpeed(%{public}f) persistentId=%{public}d", speed, persistentId_.load());
    CallJava("onUpdateAnimationSpeed", "(F)V", static_cast<jfloat>(speed));
}

WSError OhSessionStage::NotifySubWindowAfterParentWindowSizeChange(OHOS::Rosen::Rect rect)
{
    // Sub-window only (P2).
    LOGW("NotifySubWindowAfterParentWindowSizeChange on main window persistentId=%{public}d - unexpected, ignored",
         persistentId_.load());
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateMaximizeMode(OHOS::Rosen::MaximizeMode mode)
{
    NO_EQUIV("PC maximize mode");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyLayoutFinishAfterWindowModeChange(OHOS::Rosen::WindowMode mode)
{
    NO_EQUIV("OH mode-switch layout-finished notification");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifySubWindowAfterParentWindowStatusChange(OHOS::Rosen::WindowMode mode,
    OHOS::Rosen::MaximizeMode maximizeMode, bool isLayoutFullScreen)
{
    NO_EQUIV("PC / free-multi-window sub-window status");
    return WSError::WS_OK;
}

void OhSessionStage::NotifyTransformChange(const OHOS::Rosen::Transform& transform)
{
    NO_EQUIV("SceneBoard scale transform has no Android counterpart");
}

void OhSessionStage::NotifySingleHandTransformChange(const OHOS::Rosen::SingleHandTransform& singleHandTransform)
{
    NO_EQUIV("single-hand mode transform");
}

void OhSessionStage::NotifyGlobalScaledRectChange(const OHOS::Rosen::Rect& globalScaledRect)
{
    NO_EQUIV("scaled global rect");
}

WSError OhSessionStage::UpdateSessionViewportConfig(const OHOS::Rosen::SessionViewportConfig& config)
{
    NO_EQUIV("UIExtension viewport");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyDensityFollowHost(bool isFollowHost, float densityValue)
{
    NO_EQUIV("UIExtension density follows host");
    return WSError::WS_OK;
}

void OhSessionStage::NotifyWindowCrossAxisChange(OHOS::Rosen::CrossAxisState state)
{
    NO_EQUIV("foldable cross-axis state");
}

WSError OhSessionStage::NotifyCompatibleModePropertyChange(const OHOS::sptr<OHOS::Rosen::CompatibleModeProperty> property)
{
    NO_EQUIV("OH compatible mode");
    return WSError::WS_OK;
}

void OhSessionStage::NotifySessionFullScreen(bool fullScreen)
{
    NO_EQUIV("PC full-screen state");
}

OHOS::Rosen::RotationChangeResult OhSessionStage::NotifyRotationChange(
    const OHOS::Rosen::RotationChangeInfo& rotationChangeInfo)
{
    NO_EQUIV("sent only after UpdateRotationChangeRegistered; the adapter does not register");
    return { OHOS::Rosen::RectType::RELATIVE_TO_SCREEN, { 0, 0, 0, 0 } };   // OH interface default
}

WSError OhSessionStage::NotifyTargetRotationInfo(OHOS::Rosen::OrientationInfo& info,
    OHOS::Rosen::OrientationInfo& currentInfo)
{
    NO_EQUIV("OH page rotation negotiation");
    return WSError::WS_DO_NOTHING;   // OH interface default
}

WSError OhSessionStage::NotifyPageRotationIsIgnored()
{
    NO_EQUIV("OH page rotation negotiation");
    return WSError::WS_DO_NOTHING;   // OH interface default
}

WSError OhSessionStage::NotifyOrientationExecutionResult(uint32_t promiseId,
    OHOS::Rosen::OrientationExecutionResult result)
{
    NO_EQUIV("answers SetPreferredOrientationWithResult only; the adapter sets orientation by property action");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateAttachedWindowLimits(int32_t sourcePersistentId,
    const OHOS::Rosen::WindowLimits& attachedWindowLimits, bool isIntersectedHeightLimit,
    bool isIntersectedWidthLimit)
{
    NO_EQUIV("OH attached-window size limits");
    return WSError::WS_OK;
}

WSError OhSessionStage::RemoveAttachedWindowLimits(int32_t sourcePersistentId)
{
    NO_EQUIV("OH attached-window size limits");
    return WSError::WS_OK;
}

WSError OhSessionStage::SyncAllAttachedLimitsToChild(
    const std::vector<std::pair<int32_t, OHOS::Rosen::WindowLimits>>& limitsList,
    const std::vector<std::pair<int32_t, OHOS::Rosen::AttachLimitOptions>>& optionsList)
{
    NO_EQUIV("OH attached-window size limits");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyRebindAttachAfterParentChange(int32_t newParentWindowId)
{
    NO_EQUIV("OH attached-window size limits");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateBrightness(float brightness)
{
    NO_EQUIV("screen brightness change has no window-level Android callback");
    return WSError::WS_OK;
}

// ============================================================================
// 8.3 avoid area / IME
// ============================================================================

WSError OhSessionStage::UpdateAvoidArea(const OHOS::sptr<OHOS::Rosen::AvoidArea>& avoidArea,
    OHOS::Rosen::AvoidAreaType type)
{
    if (avoidArea == nullptr) {
        LOGW("UpdateAvoidArea(type=%{public}u): null area persistentId=%{public}d",
             static_cast<uint32_t>(type), persistentId_.load());
        return WSError::WS_ERROR_NULLPTR;
    }
    LOGI("[bridged] UpdateAvoidArea(type=%{public}u) persistentId=%{public}d", static_cast<uint32_t>(type),
         persistentId_.load());
    CallJava("onUpdateAvoidArea", "(IIIII)V", static_cast<jint>(type),
             static_cast<jint>(avoidArea->topRect_.posX_), static_cast<jint>(avoidArea->topRect_.posY_),
             static_cast<jint>(avoidArea->bottomRect_.posX_ + static_cast<int32_t>(avoidArea->bottomRect_.width_)),
             static_cast<jint>(avoidArea->bottomRect_.posY_ + static_cast<int32_t>(avoidArea->bottomRect_.height_)));
    return WSError::WS_OK;
}

void OhSessionStage::NotifyOccupiedAreaChangeInfo(OHOS::sptr<OHOS::Rosen::OccupiedAreaChangeInfo> info,
    const std::shared_ptr<OHOS::Rosen::RSTransaction>& /*rsTransaction*/,
    const OHOS::Rosen::Rect& callingSessionRect,
    const std::map<OHOS::Rosen::AvoidAreaType, OHOS::Rosen::AvoidArea>& /*avoidAreas*/)
{
    int32_t x = 0, y = 0, w = 0, h = 0;
    if (info != nullptr) {
        x = info->rect_.posX_;
        y = info->rect_.posY_;
        w = static_cast<int32_t>(info->rect_.width_);
        h = static_cast<int32_t>(info->rect_.height_);
    }
    // SceneBoard computes the overlap in SCREEN coordinates
    // (KeyboardSession::CalculateOccupiedArea: GetOverlap(panel, callingRect, 0, 0));
    // legacy WMS delivered it in the window's LOCAL coordinates, which is what
    // WindowSessionAdapter.setImeInsets converts from.  Translate back to local so
    // both paths keep one meaning (SceneBoard_Window_Bridge_design.html 13 V9).
    // A zero rect means the keyboard is gone and stays zero.
    if (w > 0 && h > 0) {
        x -= callingSessionRect.posX_;
        y -= callingSessionRect.posY_;
    }
    LOGI("[bridged] NotifyOccupiedAreaChangeInfo rect=[%{public}d,%{public}d %{public}dx%{public}d] "
         "callingRect=[%{public}d,%{public}d %{public}ux%{public}u] persistentId=%{public}d",
         x, y, w, h, callingSessionRect.posX_, callingSessionRect.posY_, callingSessionRect.width_,
         callingSessionRect.height_, persistentId_.load());
    CallJava("onUpdateOccupiedAreaChangeInfo", "(IIII)V", static_cast<jint>(x), static_cast<jint>(y),
             static_cast<jint>(w), static_cast<jint>(h));
}

void OhSessionStage::NotifyKeyboardPanelInfoChange(const OHOS::Rosen::KeyboardPanelInfo& keyboardPanelInfo)
{
    const OHOS::Rosen::Rect& r = keyboardPanelInfo.rect_;
    LOGI("[bridged] NotifyKeyboardPanelInfoChange showing=%{public}d rect=[%{public}d,%{public}d %{public}ux%{public}u] "
         "persistentId=%{public}d", keyboardPanelInfo.isShowing_ ? 1 : 0, r.posX_, r.posY_, r.width_, r.height_,
         persistentId_.load());
    CallJava("onKeyboardPanelInfoChange", "(ZIIII)V", static_cast<jboolean>(keyboardPanelInfo.isShowing_),
             static_cast<jint>(r.posX_), static_cast<jint>(r.posY_), static_cast<jint>(r.width_),
             static_cast<jint>(r.height_));
}

void OhSessionStage::NotifyKeyboardAnimationWillBegin(const OHOS::Rosen::KeyboardAnimationInfo& keyboardAnimationInfo,
    const std::shared_ptr<OHOS::Rosen::RSTransaction>& rsTransaction)
{
    DEFERRED("no WindowInsetsAnimation driver yet: IME insets jump without a transition");
}

void OhSessionStage::NotifyKeyboardAnimationCompleted(const OHOS::Rosen::KeyboardPanelInfo& keyboardPanelInfo)
{
    DEFERRED("no WindowInsetsAnimation driver yet: IME insets jump without a transition");
}

// ============================================================================
// 8.4 focus / input
// ============================================================================

WSError OhSessionStage::UpdateFocus(const OHOS::sptr<OHOS::Rosen::FocusNotifyInfo>& /*focusNotifyInfo*/,
    bool isFocused)
{
    BridgeFocus(isFocused, "UpdateFocus");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyTouchOutside()
{
    LOGI("[bridged] NotifyTouchOutside persistentId=%{public}d", persistentId_.load());
    CallJava("onNotifyTouchOutside", "()V");
    return WSError::WS_OK;
}

WSError OhSessionStage::HandleBackEvent()
{
    // KEYCODE_BACK down + up into this window's InputChannel.  Whether
    // SceneBoard ALSO lets MMI deliver the same BACK directly (which would
    // double it) is not established from source; to be checked on device (P1.6).
    // Resolved once so DOWN and UP address the same window (stage T1 route).
    const int32_t target = OhInputResolveTarget(persistentId_.load());
    const int64_t now = NowNs();
    int32_t r1 = OhInputInjectKey(target, kAndroidActionDown, kAndroidKeyBack, now, now, nullptr);
    int32_t r2 = OhInputInjectKey(target, kAndroidActionUp, kAndroidKeyBack, now, NowNs(), nullptr);
    LOGI("[bridged] HandleBackEvent persistentId=%{public}d target=%{public}d -> KEYCODE_BACK inject "
         "rc=%{public}d/%{public}d", persistentId_.load(), target, r1, r2);
    return (r1 == 0 && r2 == 0) ? WSError::WS_OK : WSError::WS_ERROR_INVALID_SESSION;
}

WSError OhSessionStage::MarkProcessed(int32_t eventId)
{
    NO_EQUIV("OH event-processed ack; the adapter does not use OH event ids");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyHighlightChange(const OHOS::sptr<OHOS::Rosen::HighlightNotifyInfo>& highlightNotifyInfo,
    bool isHighlight)
{
    NO_EQUIV("OH highlight window");
    return WSError::WS_OK;
}

void OhSessionStage::NotifyPointerEvent(const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent)
{
    NO_EQUIV("in-process hook of OH's own event channel; adapter pointer input uses MMI / TransferPointerEvent");
}

void OhSessionStage::NotifyKeyEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent, bool& isConsumed,
    bool notifyInputMethod)
{
    NO_EQUIV("in-process hook of OH's own event channel; isConsumed stays false");
    isConsumed = false;
}

void OhSessionStage::NotifyFocusActiveEvent(bool isFocusActive)
{
    NO_EQUIV("in-process hook of OH's own event channel");
}

void OhSessionStage::NotifyFocusStateEvent(bool focusState)
{
    NO_EQUIV("in-process hook of OH's own event channel");
}

bool OhSessionStage::NotifyOnKeyPreImeEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent)
{
    NO_EQUIV("in-process hook of OH's own event channel; not consumed");
    return false;
}

void OhSessionStage::NotifyBackpressedEvent(bool& isConsumed)
{
    NO_EQUIV("in-process hook of OH's own event channel; isConsumed stays false");
    isConsumed = false;
}

int32_t OhSessionStage::GetPersistentId() const
{
    return persistentId_.load();
}

// ============================================================================
// 8.5 accessibility / screenshot / debug
// ============================================================================

WSError OhSessionStage::NotifyAccessibilityHoverEvent(float pointX, float pointY, int32_t sourceType,
    int32_t eventType, int64_t timeMs)
{
    DEFERRED("no OH accessibility <-> Android AccessibilityManager bridge");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyAccessibilityChildTreeRegister(uint32_t windowId, int32_t treeId,
    int64_t accessibilityId)
{
    DEFERRED("no OH accessibility <-> Android AccessibilityManager bridge");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyAccessibilityChildTreeUnregister()
{
    DEFERRED("no OH accessibility <-> Android AccessibilityManager bridge");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyAccessibilityDumpChildInfo(const std::vector<std::string>& params,
    std::vector<std::string>& info)
{
    DEFERRED("no OH accessibility <-> Android AccessibilityManager bridge; info left empty");
    info.clear();
    return WSError::WS_OK;
}

void OhSessionStage::NotifyScreenshot()
{
    DEFERRED("Activity.registerScreenCaptureCallback delivery not bridged yet");
}

WSError OhSessionStage::NotifyScreenshotAppEvent(OHOS::Rosen::ScreenshotEventType type)
{
    DEFERRED("Activity.registerScreenCaptureCallback delivery not bridged yet");
    return WSError::WS_OK;
}

void OhSessionStage::DumpSessionElementInfo(const std::vector<std::string>& params)
{
    LOGI("[noEquiv] DumpSessionElementInfo: adapter main window persistentId=%{public}d display=%{public}llu "
         "(no ArkUI element tree)", persistentId_.load(), (unsigned long long)displayId_.load());
}

WSError OhSessionStage::NotifyDumpInfo(const std::vector<std::string>& params, std::vector<std::string>& info)
{
    info.clear();
    info.push_back("adapter OhSessionStage persistentId=" + std::to_string(persistentId_.load()) +
                   " displayId=" + std::to_string(displayId_.load()) +
                   " javaBridge=" + (bridge_ != nullptr ? "yes" : "no"));
    return WSError::WS_OK;
}

WMError OhSessionStage::UpdateWindowModeForUITest(int32_t updateMode)
{
    NO_EQUIV("OH UI-test only");
    return WMError::WM_ERROR_DEVICE_NOT_SUPPORT;
}

// ============================================================================
// 8.6 queries: outputs cleared, OH "not supported"
// ============================================================================

WSError OhSessionStage::GetTopNavDestinationName(std::string& topNavDestName)
{
    NO_EQUIV("ArkUI navigation stack");
    topNavDestName.clear();
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WMError OhSessionStage::GetRouterStackInfo(std::string& routerStackInfo)
{
    NO_EQUIV("ArkUI router stack");
    routerStackInfo.clear();
    return WMError::WM_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::GetUIContentRemoteObj(OHOS::sptr<OHOS::IRemoteObject>& uiContentRemoteObj)
{
    NO_EQUIV("ArkUI UIContent remote object");
    uiContentRemoteObj = nullptr;
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::GetSceneNodeCount(uint32_t& nodeCount)
{
    NO_EQUIV("ArkUI node count");
    nodeCount = 0;
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::GetSceneNodeCount(const OHOS::sptr<OHOS::IRemoteObject>& callback)
{
    NO_EQUIV("ArkUI node count (async)");
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::LinkKeyFrameNode()
{
    NO_EQUIV("OH key-frame animation");
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::SetStageKeyFramePolicy(const OHOS::Rosen::KeyFramePolicy& keyFramePolicy)
{
    NO_EQUIV("OH key-frame animation");
    return WSError::WS_ERROR_DEVICE_NOT_SUPPORT;
}

// ============================================================================
// 8.7 OH-specific features (S): UIExtension, PiP / floating ball / FloatView,
// PC / free multi-window / split / decoration.  The adapter never creates
// these window kinds; DAYU600 is a phone form factor.
// ============================================================================

WSError OhSessionStage::SendExtensionData(OHOS::MessageParcel& data, OHOS::MessageParcel& reply,
    OHOS::MessageOption& option)
{
    NO_EQUIV("UIExtension only");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyExtensionSecureLimitChange(bool isLimit)
{
    NO_EQUIV("UIExtension only");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyTransferComponentData(const OHOS::AAFwk::WantParams& wantParams)
{
    NO_EQUIV("UIExtension only");
    return WSError::WS_OK;
}

OHOS::Rosen::WSErrorCode OhSessionStage::NotifyTransferComponentDataSync(const OHOS::AAFwk::WantParams& wantParams,
    OHOS::AAFwk::WantParams& reWantParams)
{
    NO_EQUIV("UIExtension only; reWantParams not filled");
    return OHOS::Rosen::WSErrorCode::WS_ERROR_DEVICE_NOT_SUPPORT;
}

WSError OhSessionStage::SetUIExtensionTransparent()
{
    NO_EQUIV("UIExtension only");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyCloseExistPipWindow()
{
    NO_EQUIV("OH PiP window only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetPipActionEvent(const std::string& action, int32_t status)
{
    NO_EQUIV("OH PiP window only");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyPipWindowSizeChange(double width, double height, double scale)
{
    NO_EQUIV("OH PiP window only");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyPiPActiveStatusChange(bool status)
{
    NO_EQUIV("OH PiP window only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetPiPControlEvent(OHOS::Rosen::WsPiPControlType controlType,
    OHOS::Rosen::WsPiPControlStatus status)
{
    NO_EQUIV("OH PiP window only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SendFbActionEvent(const std::string& action, const std::string& reason)
{
    NO_EQUIV("OH floating ball only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SendFvActionEvent(const std::string& action, const std::string& reason)
{
    NO_EQUIV("OH FloatView only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SyncFvWindowInfo(const OHOS::Rosen::FloatViewWindowInfo& windowInfo,
    const std::string& reason)
{
    NO_EQUIV("OH FloatView only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SyncFvLimits(const std::map<uint32_t, OHOS::Rosen::FloatViewLimits>& limits)
{
    NO_EQUIV("OH FloatView only");
    return WSError::WS_OK;
}

WSError OhSessionStage::SwitchFreeMultiWindow(bool enable,
    const std::set<OHOS::Rosen::ScreenId>& supportMultiWindowScreenSet)
{
    NO_EQUIV("PC / free multi-window");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateScreenSupportMultiWindow(const std::set<OHOS::Rosen::ScreenId>& supportMultiWindowScreenSet)
{
    NO_EQUIV("PC / free multi-window");
    return WSError::WS_OK;
}

WSError OhSessionStage::ConfigDockAutoHide(bool isDockAutoHide)
{
    NO_EQUIV("PC dock");
    return WSError::WS_OK;
}

WSError OhSessionStage::PcAppInPadNormalClose()
{
    NO_EQUIV("PC app in pad");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateTitleInTargetPos(bool isShow, int32_t height)
{
    NO_EQUIV("OH decoration title bar");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetSplitButtonVisible(bool isVisible)
{
    NO_EQUIV("OH decoration split button");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetEnableDragBySystem(bool dragEnable)
{
    NO_EQUIV("PC window drag");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetDragActivated(uint32_t dragActivatedBitmap)
{
    NO_EQUIV("PC window drag");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetFullScreenWaterfallMode(bool isWaterfallMode)
{
    NO_EQUIV("PC waterfall mode");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetSupportEnterWaterfallMode(bool isSupportEnter)
{
    NO_EQUIV("PC waterfall mode");
    return WSError::WS_OK;
}

WSError OhSessionStage::SendContainerModalEvent(const std::string& eventName, const std::string& eventValue)
{
    NO_EQUIV("OH container modal (decoration)");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateIsShowDecorInFreeMultiWindow(bool isShow)
{
    NO_EQUIV("OH decoration in free multi-window");
    return WSError::WS_OK;
}

WSError OhSessionStage::AddSidebarBlur()
{
    NO_EQUIV("PC sidebar blur");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetSidebarBlurStyleWithType(OHOS::Rosen::SidebarBlurType type)
{
    NO_EQUIV("PC sidebar blur");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateWindowUIType(OHOS::Rosen::WindowUIType windowUIType)
{
    NO_EQUIV("OH window UI type (PC / pad / phone recovery)");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdatePropertyWhenTriggerMode(const OHOS::sptr<OHOS::Rosen::WindowSessionProperty>& property)
{
    NO_EQUIV("PC trigger-mode property sync");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetForceSplitEnable(bool isForceSplitEnabled, bool needUpdateViewport,
    OHOS::Rosen::SelectMode selectMode)
{
    NO_EQUIV("OH forced split");
    return WSError::WS_OK;
}

WSError OhSessionStage::NotifyAppForceLandscapeConfigUpdated()
{
    NO_EQUIV("OH forced landscape config");
    return WSError::WS_OK;
}

WSError OhSessionStage::UpdateAppHookWindowInfo(const OHOS::Rosen::HookWindowInfo& hookWindowInfo)
{
    NO_EQUIV("OH app hook window info");
    return WSError::WS_OK;
}

WSError OhSessionStage::HideSubWindowZLevelAboveParentLoosened()
{
    NO_EQUIV("OH loosened sub-window z-level");
    return WSError::WS_OK;
}

WSError OhSessionStage::ShowSubWindowZLevelAboveParentLoosened()
{
    NO_EQUIV("OH loosened sub-window z-level");
    return WSError::WS_OK;
}

WSError OhSessionStage::DestroySubWindowZLevelAboveParentLoosened()
{
    NO_EQUIV("OH loosened sub-window z-level");
    return WSError::WS_OK;
}

WSError OhSessionStage::SetIsStartMoving(bool isStartMoving)
{
    NO_EQUIV("PC window moving");
    return WSError::WS_OK;
}

WSError OhSessionStage::CloseSpecificScene()
{
    NO_EQUIV("OH specific scene close");
    return WSError::WS_OK;
}

}  // namespace oh_adapter
