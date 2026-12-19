/*
 * oh_session_stage.h
 *
 * ISessionStage stub for an Android main window under SceneBoard (7.0.0.39).
 * SceneBoard calls these on binder threads; each method is overridden
 * explicitly - none relies on the OH base-class default.
 *
 * Design: SceneBoard_Window_Bridge_design.html ch.7 (115 methods,
 * classes R / S / D / internal, return-value and log rules in 7.1).
 *
 * R methods update the session record (OhSceneSessionClient::on*) and then
 * call the Java WindowCallbackBridge, whose methods only post to the main
 * thread (design 4.3): a binder thread never waits for the Java main thread.
 */
#ifndef OH_SESSION_STAGE_H
#define OH_SESSION_STAGE_H

#include <jni.h>

#include <atomic>
#include <cstdint>
#include <list>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "session_stage_stub.h"

namespace oh_adapter {

class OhSessionStage : public OHOS::Rosen::SessionStageStub {
public:
    // androidWindow: the Android IWindow (ViewRootImpl.W); a Java
    // WindowCallbackBridge is built around it and held as a global ref.
    OhSessionStage(int32_t persistentId, JavaVM* jvm, jobject androidWindow);
    ~OhSessionStage() override;

    // Stage of a live session, for the event channel's focus events.
    static OHOS::sptr<OhSessionStage> Find(int32_t persistentId);
    // P2.2: a sub session's persistentId is known only from the
    // CreateAndConnectSpecificSession reply (OH WindowSessionImpl sets it the
    // same way after the call); re-keys the stage in the Find registry.
    void setPersistentId(int32_t persistentId);

    // Java bridge calls usable by the event channel.
    void BridgeFocus(bool focused, const char* source);

    // ---- 8.1 lifecycle / visibility -----------------------------------------
    OHOS::Rosen::WSError SetActive(bool active) override;
    void NotifySessionForeground(uint32_t reason, bool withAnimation) override;
    void NotifySessionBackground(uint32_t reason, bool withAnimation, bool isFromInnerkits) override;
    OHOS::Rosen::WSError NotifyWindowVisibility(bool isVisible) override;
    OHOS::Rosen::WSError NotifyDestroy() override;
    OHOS::Rosen::WSError NotifyParentLifecycleEvent(OHOS::Rosen::ParentLifeCycleEvent eventType) override;
    OHOS::Rosen::WSError NotifyWindowOcclusionState(const OHOS::Rosen::WindowVisibilityState state) override;
    void NotifyForegroundInteractiveStatus(bool interactive) override;
    void NotifyLifecyclePausedStatus() override;
    void NotifyAppUseControlStatus(bool isUseControl) override;
    OHOS::Rosen::WSError NotifyDialogStateChange(bool isForeground) override;
    OHOS::Rosen::WSError NotifyWindowAttachStateChange(bool isAttach) override;
    OHOS::Rosen::WSError UpdateLSState(bool isLSState) override;

    // ---- 8.2 layout / configuration -----------------------------------------
    OHOS::Rosen::WSError UpdateRect(const OHOS::Rosen::WSRect& rect, OHOS::Rosen::SizeChangeReason reason,
        const OHOS::Rosen::SceneAnimationConfig& config,
        const std::map<OHOS::Rosen::AvoidAreaType, OHOS::Rosen::AvoidArea>& avoidAreas) override;
    OHOS::Rosen::WSError UpdateGlobalDisplayRectFromServer(const OHOS::Rosen::WSRect& rect,
        OHOS::Rosen::SizeChangeReason reason) override;
    void UpdateDensity() override;
    OHOS::Rosen::WSError UpdateOrientation() override;
    OHOS::Rosen::WSError SetCurrentRotation(int32_t currentRotation) override;
    OHOS::Rosen::WSError UpdateDisplayId(uint64_t displayId) override;
    void NotifyDisplayMove(OHOS::Rosen::DisplayId from, OHOS::Rosen::DisplayId to) override;
    OHOS::Rosen::WSError UpdateWindowMode(const OHOS::Rosen::WindowModeInfo& windowModeInfo) override;
    void SetUniqueVirtualPixelRatio(bool useUniqueDensity, float virtualPixelRatio) override;
    void UpdateAnimationSpeed(float speed) override;
    OHOS::Rosen::WSError NotifySubWindowAfterParentWindowSizeChange(OHOS::Rosen::Rect rect) override;
    OHOS::Rosen::WSError UpdateMaximizeMode(OHOS::Rosen::MaximizeMode mode) override;
    OHOS::Rosen::WSError NotifyLayoutFinishAfterWindowModeChange(OHOS::Rosen::WindowMode mode) override;
    OHOS::Rosen::WSError NotifySubWindowAfterParentWindowStatusChange(OHOS::Rosen::WindowMode mode,
        OHOS::Rosen::MaximizeMode maximizeMode, bool isLayoutFullScreen) override;
    void NotifyTransformChange(const OHOS::Rosen::Transform& transform) override;
    void NotifySingleHandTransformChange(const OHOS::Rosen::SingleHandTransform& singleHandTransform) override;
    void NotifyGlobalScaledRectChange(const OHOS::Rosen::Rect& globalScaledRect) override;
    OHOS::Rosen::WSError UpdateSessionViewportConfig(const OHOS::Rosen::SessionViewportConfig& config) override;
    OHOS::Rosen::WSError NotifyDensityFollowHost(bool isFollowHost, float densityValue) override;
    void NotifyWindowCrossAxisChange(OHOS::Rosen::CrossAxisState state) override;
    OHOS::Rosen::WSError NotifyCompatibleModePropertyChange(
        const OHOS::sptr<OHOS::Rosen::CompatibleModeProperty> property) override;
    void NotifySessionFullScreen(bool fullScreen) override;
    OHOS::Rosen::RotationChangeResult NotifyRotationChange(
        const OHOS::Rosen::RotationChangeInfo& rotationChangeInfo) override;
    OHOS::Rosen::WSError NotifyTargetRotationInfo(OHOS::Rosen::OrientationInfo& info,
        OHOS::Rosen::OrientationInfo& currentInfo) override;
    OHOS::Rosen::WSError NotifyPageRotationIsIgnored() override;
    OHOS::Rosen::WSError NotifyOrientationExecutionResult(uint32_t promiseId,
        OHOS::Rosen::OrientationExecutionResult result) override;
    OHOS::Rosen::WSError UpdateAttachedWindowLimits(int32_t sourcePersistentId,
        const OHOS::Rosen::WindowLimits& attachedWindowLimits, bool isIntersectedHeightLimit,
        bool isIntersectedWidthLimit) override;
    OHOS::Rosen::WSError RemoveAttachedWindowLimits(int32_t sourcePersistentId) override;
    OHOS::Rosen::WSError SyncAllAttachedLimitsToChild(
        const std::vector<std::pair<int32_t, OHOS::Rosen::WindowLimits>>& limitsList,
        const std::vector<std::pair<int32_t, OHOS::Rosen::AttachLimitOptions>>& optionsList) override;
    OHOS::Rosen::WSError NotifyRebindAttachAfterParentChange(int32_t newParentWindowId) override;
    OHOS::Rosen::WSError UpdateBrightness(float brightness) override;

    // ---- 8.3 avoid area / IME -----------------------------------------------
    OHOS::Rosen::WSError UpdateAvoidArea(const OHOS::sptr<OHOS::Rosen::AvoidArea>& avoidArea,
        OHOS::Rosen::AvoidAreaType type) override;
    void NotifyOccupiedAreaChangeInfo(OHOS::sptr<OHOS::Rosen::OccupiedAreaChangeInfo> info,
        const std::shared_ptr<OHOS::Rosen::RSTransaction>& rsTransaction,
        const OHOS::Rosen::Rect& callingSessionRect,
        const std::map<OHOS::Rosen::AvoidAreaType, OHOS::Rosen::AvoidArea>& avoidAreas) override;
    void NotifyKeyboardPanelInfoChange(const OHOS::Rosen::KeyboardPanelInfo& keyboardPanelInfo) override;
    void NotifyKeyboardAnimationWillBegin(const OHOS::Rosen::KeyboardAnimationInfo& keyboardAnimationInfo,
        const std::shared_ptr<OHOS::Rosen::RSTransaction>& rsTransaction) override;
    void NotifyKeyboardAnimationCompleted(const OHOS::Rosen::KeyboardPanelInfo& keyboardPanelInfo) override;

    // ---- 8.4 focus / input ---------------------------------------------------
    OHOS::Rosen::WSError UpdateFocus(const OHOS::sptr<OHOS::Rosen::FocusNotifyInfo>& focusNotifyInfo,
        bool isFocused) override;
    OHOS::Rosen::WSError NotifyTouchOutside() override;
    OHOS::Rosen::WSError HandleBackEvent() override;
    OHOS::Rosen::WSError MarkProcessed(int32_t eventId) override;
    OHOS::Rosen::WSError NotifyHighlightChange(const OHOS::sptr<OHOS::Rosen::HighlightNotifyInfo>& highlightNotifyInfo,
        bool isHighlight) override;
    void NotifyPointerEvent(const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent) override;
    void NotifyKeyEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent, bool& isConsumed,
        bool notifyInputMethod) override;
    void NotifyFocusActiveEvent(bool isFocusActive) override;
    void NotifyFocusStateEvent(bool focusState) override;
    bool NotifyOnKeyPreImeEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent) override;
    void NotifyBackpressedEvent(bool& isConsumed) override;
    int32_t GetPersistentId() const override;

    // ---- 8.5 accessibility / screenshot / debug ------------------------------
    OHOS::Rosen::WSError NotifyAccessibilityHoverEvent(float pointX, float pointY, int32_t sourceType,
        int32_t eventType, int64_t timeMs) override;
    OHOS::Rosen::WSError NotifyAccessibilityChildTreeRegister(uint32_t windowId, int32_t treeId,
        int64_t accessibilityId) override;
    OHOS::Rosen::WSError NotifyAccessibilityChildTreeUnregister() override;
    OHOS::Rosen::WSError NotifyAccessibilityDumpChildInfo(const std::vector<std::string>& params,
        std::vector<std::string>& info) override;
    void NotifyScreenshot() override;
    OHOS::Rosen::WSError NotifyScreenshotAppEvent(OHOS::Rosen::ScreenshotEventType type) override;
    void DumpSessionElementInfo(const std::vector<std::string>& params) override;
    OHOS::Rosen::WSError NotifyDumpInfo(const std::vector<std::string>& params,
        std::vector<std::string>& info) override;
    OHOS::Rosen::WMError UpdateWindowModeForUITest(int32_t updateMode) override;

    // ---- 8.6 queries -----------------------------------------------------------
    OHOS::Rosen::WSError GetTopNavDestinationName(std::string& topNavDestName) override;
    OHOS::Rosen::WMError GetRouterStackInfo(std::string& routerStackInfo) override;
    OHOS::Rosen::WSError GetUIContentRemoteObj(OHOS::sptr<OHOS::IRemoteObject>& uiContentRemoteObj) override;
    OHOS::Rosen::WSError GetSceneNodeCount(uint32_t& nodeCount) override;
    OHOS::Rosen::WSError GetSceneNodeCount(const OHOS::sptr<OHOS::IRemoteObject>& callback) override;
    OHOS::Rosen::WSError LinkKeyFrameNode() override;
    OHOS::Rosen::WSError SetStageKeyFramePolicy(const OHOS::Rosen::KeyFramePolicy& keyFramePolicy) override;

    // ---- 8.7 OH-specific features ---------------------------------------------
    OHOS::Rosen::WSError SendExtensionData(OHOS::MessageParcel& data, OHOS::MessageParcel& reply,
        OHOS::MessageOption& option) override;
    OHOS::Rosen::WSError NotifyExtensionSecureLimitChange(bool isLimit) override;
    OHOS::Rosen::WSError NotifyTransferComponentData(const OHOS::AAFwk::WantParams& wantParams) override;
    OHOS::Rosen::WSErrorCode NotifyTransferComponentDataSync(const OHOS::AAFwk::WantParams& wantParams,
        OHOS::AAFwk::WantParams& reWantParams) override;
    OHOS::Rosen::WSError SetUIExtensionTransparent() override;
    OHOS::Rosen::WSError NotifyCloseExistPipWindow() override;
    OHOS::Rosen::WSError SetPipActionEvent(const std::string& action, int32_t status) override;
    OHOS::Rosen::WSError NotifyPipWindowSizeChange(double width, double height, double scale) override;
    OHOS::Rosen::WSError NotifyPiPActiveStatusChange(bool status) override;
    OHOS::Rosen::WSError SetPiPControlEvent(OHOS::Rosen::WsPiPControlType controlType,
        OHOS::Rosen::WsPiPControlStatus status) override;
    OHOS::Rosen::WSError SendFbActionEvent(const std::string& action, const std::string& reason) override;
    OHOS::Rosen::WSError SendFvActionEvent(const std::string& action, const std::string& reason) override;
    OHOS::Rosen::WSError SyncFvWindowInfo(const OHOS::Rosen::FloatViewWindowInfo& windowInfo,
        const std::string& reason) override;
    OHOS::Rosen::WSError SyncFvLimits(const std::map<uint32_t, OHOS::Rosen::FloatViewLimits>& limits) override;
    OHOS::Rosen::WSError SwitchFreeMultiWindow(bool enable,
        const std::set<OHOS::Rosen::ScreenId>& supportMultiWindowScreenSet) override;
    OHOS::Rosen::WSError UpdateScreenSupportMultiWindow(
        const std::set<OHOS::Rosen::ScreenId>& supportMultiWindowScreenSet) override;
    OHOS::Rosen::WSError ConfigDockAutoHide(bool isDockAutoHide) override;
    OHOS::Rosen::WSError PcAppInPadNormalClose() override;
    OHOS::Rosen::WSError UpdateTitleInTargetPos(bool isShow, int32_t height) override;
    OHOS::Rosen::WSError SetSplitButtonVisible(bool isVisible) override;
    OHOS::Rosen::WSError SetEnableDragBySystem(bool dragEnable) override;
    OHOS::Rosen::WSError SetDragActivated(uint32_t dragActivatedBitmap) override;
    OHOS::Rosen::WSError SetFullScreenWaterfallMode(bool isWaterfallMode) override;
    OHOS::Rosen::WSError SetSupportEnterWaterfallMode(bool isSupportEnter) override;
    OHOS::Rosen::WSError SendContainerModalEvent(const std::string& eventName, const std::string& eventValue) override;
    OHOS::Rosen::WSError UpdateIsShowDecorInFreeMultiWindow(bool isShow) override;
    OHOS::Rosen::WSError AddSidebarBlur() override;
    OHOS::Rosen::WSError SetSidebarBlurStyleWithType(OHOS::Rosen::SidebarBlurType type) override;
    OHOS::Rosen::WSError UpdateWindowUIType(OHOS::Rosen::WindowUIType windowUIType) override;
    OHOS::Rosen::WSError UpdatePropertyWhenTriggerMode(
        const OHOS::sptr<OHOS::Rosen::WindowSessionProperty>& property) override;
    OHOS::Rosen::WSError SetForceSplitEnable(bool isForceSplitEnabled, bool needUpdateViewport,
        OHOS::Rosen::SelectMode selectMode) override;
    OHOS::Rosen::WSError NotifyAppForceLandscapeConfigUpdated() override;
    OHOS::Rosen::WSError UpdateAppHookWindowInfo(const OHOS::Rosen::HookWindowInfo& hookWindowInfo) override;
    OHOS::Rosen::WSError HideSubWindowZLevelAboveParentLoosened() override;
    OHOS::Rosen::WSError ShowSubWindowZLevelAboveParentLoosened() override;
    OHOS::Rosen::WSError DestroySubWindowZLevelAboveParentLoosened() override;
    OHOS::Rosen::WSError SetIsStartMoving(bool isStartMoving) override;
    OHOS::Rosen::WSError CloseSpecificScene() override;

private:
    // Calls a void method on the Java WindowCallbackBridge (attaches the
    // binder thread if needed).  A missing method or a thrown exception is
    // logged as ERROR and cleared, never propagated.
    void CallJava(const char* method, const char* sig, ...);
    // One noEquiv / deferred log line per method per process (flag is a
    // function-local static at each call site).
    void LogOnce(std::atomic<bool>& flag, const char* method, const char* klass, const char* why);

    std::atomic<int32_t> persistentId_;   // 0 until a sub session is keyed (setPersistentId)
    JavaVM* jvm_ = nullptr;
    jobject bridge_ = nullptr;      // global ref to adapter.window.WindowCallbackBridge
    jclass bridgeClass_ = nullptr;  // global ref
    std::atomic<uint64_t> displayId_{0};
};

}  // namespace oh_adapter

#endif  // OH_SESSION_STAGE_H
