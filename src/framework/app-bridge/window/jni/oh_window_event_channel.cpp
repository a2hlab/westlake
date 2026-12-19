/*
 * oh_window_event_channel.cpp
 *
 * See oh_window_event_channel.h.  Design: SceneBoard_Window_Bridge_design.html 7.9.
 */
#include "oh_window_event_channel.h"

#include <atomic>
#include <ctime>

#include "iremote_proxy.h"
#include "key_event.h"            // MMI::KeyEvent::GetId
#include "oh_session_stage.h"

#define LOG_TAG "OH_WindowEventChannel"
#include "oh_adapter_log.h"       // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

// oh_input_bridge.cpp (MMI module).  Declared here so this TU does not need the
// AOSP input headers.  Return 0 on success; *outSeq is the InputPublisher seq
// of the (last) published event, 0 when nothing was published.
int32_t OhInputDispatchOhKeyEvent(int32_t sessionId, const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
                                  uint32_t* outSeq);
int32_t OhInputDispatchOhPointerEvent(int32_t sessionId,
                                      const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent);
int32_t OhInputInjectKey(int32_t sessionId, int32_t action, int32_t keyCode,
                         int64_t downTime, int64_t eventTime, uint32_t* outSeq);
// Waits up to timeoutMs for the Finished reply of seq; false on timeout.
bool OhInputAwaitFinished(int32_t sessionId, uint32_t seq, int32_t timeoutMs, bool* handled);
// Stage T1 input route: the window (root persistentId or task-window alias)
// that input addressed to this session currently goes to.
int32_t OhInputResolveTarget(int32_t sessionId);

namespace {

using OHOS::Rosen::WSError;

// Same bound as Connect / foreground ack (SceneBoard_Window_Bridge_design 7.9; user decision 2026-11-05).
constexpr int32_t kConsumeTimeoutMs = 1000;
constexpr int32_t kAndroidKeyBack = 4;      // KeyEvent.KEYCODE_BACK
constexpr int32_t kAndroidActionDown = 0;
constexpr int32_t kAndroidActionUp = 1;

int64_t NowNs()
{
    struct timespec ts {};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

// Caller side of IWindowEventChannelListener (implemented by SceneBoard).
// Same wire as OH's WindowEventChannelListenerProxy (7.0.0.39
// window_event_channel.cpp:39-75), which lives in a TU the wm shim does not
// port: interface token, int32 keyEventId, bool isPreImeEvent, bool isConsumed,
// int32 retCode; TF_ASYNC, code TRANS_ID_ON_TRANSFER_KEY_EVENT_FOR_CONSUMED_ASYNC.
class OhEventChannelListenerProxy : public OHOS::IRemoteProxy<OHOS::Rosen::IWindowEventChannelListener> {
public:
    explicit OhEventChannelListenerProxy(const OHOS::sptr<OHOS::IRemoteObject>& impl)
        : OHOS::IRemoteProxy<OHOS::Rosen::IWindowEventChannelListener>(impl) {}

    void OnTransferKeyEventForConsumed(int32_t keyEventId, bool isPreImeEvent, bool isConsumed,
                                       WSError retCode) override
    {
        OHOS::MessageParcel data;
        OHOS::MessageParcel reply;
        OHOS::MessageOption option(OHOS::MessageOption::TF_ASYNC);
        if (!data.WriteInterfaceToken(GetDescriptor()) || !data.WriteInt32(keyEventId) ||
            !data.WriteBool(isPreImeEvent) || !data.WriteBool(isConsumed) ||
            !data.WriteInt32(static_cast<int32_t>(retCode))) {
            LOGE("listener: parcel write failed keyEventId=%{public}d", keyEventId);
            return;
        }
        OHOS::sptr<OHOS::IRemoteObject> remote = Remote();
        if (remote == nullptr) {
            LOGE("listener: remote is null keyEventId=%{public}d", keyEventId);
            return;
        }
        int rc = remote->SendRequest(static_cast<uint32_t>(OHOS::Rosen::IWindowEventChannelListener::
            WindowEventChannelListenerMessage::TRANS_ID_ON_TRANSFER_KEY_EVENT_FOR_CONSUMED_ASYNC), data, reply, option);
        if (rc != OHOS::ERR_NONE) {
            LOGE("listener: SendRequest failed rc=%{public}d keyEventId=%{public}d", rc, keyEventId);
        }
    }
};

void LogDeferredOnce(std::atomic<bool>& flag, const char* method, int32_t persistentId)
{
    if (!flag.exchange(true)) {
        LOGI("[deferred] %{public}s persistentId=%{public}d: no OH accessibility <-> Android "
             "AccessibilityManager bridge", method, persistentId);
    }
}

}  // namespace

OhWindowEventChannel::OhWindowEventChannel(int32_t persistentId) : persistentId_(persistentId) {}

WSError OhWindowEventChannel::TransferKeyEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent)
{
    if (keyEvent == nullptr) {
        return WSError::WS_ERROR_NULLPTR;
    }
    const int32_t target = OhInputResolveTarget(persistentId_.load());
    int32_t rc = OhInputDispatchOhKeyEvent(target, keyEvent, nullptr);
    LOGD("[bridged] TransferKeyEvent persistentId=%{public}d target=%{public}d rc=%{public}d",
         persistentId_.load(), target, rc);
    return rc == 0 ? WSError::WS_OK : WSError::WS_ERROR_INVALID_SESSION;
}

WSError OhWindowEventChannel::TransferPointerEvent(const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent)
{
    if (pointerEvent == nullptr) {
        return WSError::WS_ERROR_NULLPTR;
    }
    // The stage T1 route is resolved inside OhInputDispatchOhPointerEvent,
    // latched per gesture (shared with the MMI consumer), so the session's own
    // id is passed here.
    int32_t rc = OhInputDispatchOhPointerEvent(persistentId_.load(), pointerEvent);
    LOGD("[bridged] TransferPointerEvent persistentId=%{public}d rc=%{public}d", persistentId_.load(), rc);
    return rc == 0 ? WSError::WS_OK : WSError::WS_ERROR_INVALID_SESSION;
}

WSError OhWindowEventChannel::TransferBackpressedEventForConsumed(bool& isConsumed)
{
    // KEYCODE_BACK down + up; the UP's Finished(handled) is the answer
    // (Activity.onBackPressed / OnBackInvokedDispatcher consume it in-app).
    isConsumed = false;
    // Resolved once: DOWN, UP and the Finished wait address the same window.
    const int32_t target = OhInputResolveTarget(persistentId_.load());
    const int64_t down = NowNs();
    uint32_t seqUp = 0;
    int32_t r1 = OhInputInjectKey(target, kAndroidActionDown, kAndroidKeyBack, down, down, nullptr);
    int32_t r2 = OhInputInjectKey(target, kAndroidActionUp, kAndroidKeyBack, down, NowNs(), &seqUp);
    if (r1 != 0 || r2 != 0 || seqUp == 0) {
        LOGE("TransferBackpressedEventForConsumed: inject failed rc=%{public}d/%{public}d persistentId=%{public}d "
             "target=%{public}d", r1, r2, persistentId_.load(), target);
        return WSError::WS_ERROR_INVALID_SESSION;
    }
    bool handled = false;
    if (!OhInputAwaitFinished(target, seqUp, kConsumeTimeoutMs, &handled)) {
        LOGW("TransferBackpressedEventForConsumed: no Finished within %{public}d ms -> not consumed "
             "persistentId=%{public}d target=%{public}d", kConsumeTimeoutMs, persistentId_.load(), target);
        return WSError::WS_OK;
    }
    isConsumed = handled;
    LOGI("[bridged] TransferBackpressedEventForConsumed persistentId=%{public}d target=%{public}d consumed=%{public}d",
         persistentId_.load(), target, handled ? 1 : 0);
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferKeyEventForConsumed(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
    bool& isConsumed, bool isPreImeEvent)
{
    isConsumed = false;
    if (keyEvent == nullptr) {
        return WSError::WS_ERROR_NULLPTR;
    }
    // Resolved once: the publish and the Finished wait address the same window.
    const int32_t target = OhInputResolveTarget(persistentId_.load());
    uint32_t seq = 0;
    int32_t rc = OhInputDispatchOhKeyEvent(target, keyEvent, &seq);
    if (rc != 0 || seq == 0) {
        LOGW("TransferKeyEventForConsumed: not published rc=%{public}d persistentId=%{public}d target=%{public}d "
             "-> not consumed", rc, persistentId_.load(), target);
        return WSError::WS_OK;
    }
    bool handled = false;
    if (!OhInputAwaitFinished(target, seq, kConsumeTimeoutMs, &handled)) {
        LOGW("TransferKeyEventForConsumed: no Finished within %{public}d ms -> not consumed "
             "keyEventId=%{public}d persistentId=%{public}d target=%{public}d", kConsumeTimeoutMs,
             keyEvent->GetId(), persistentId_.load(), target);
        return WSError::WS_OK;
    }
    isConsumed = handled;
    LOGD("[bridged] TransferKeyEventForConsumed keyEventId=%{public}d preIme=%{public}d consumed=%{public}d",
         keyEvent->GetId(), isPreImeEvent ? 1 : 0, handled ? 1 : 0);
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferKeyEventForConsumedAsync(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
    bool isPreImeEvent, const OHOS::sptr<OHOS::IRemoteObject>& listener)
{
    // Same shape as OH's WindowEventChannel::TransferKeyEventForConsumedAsync:
    // compute synchronously, then report through the listener.
    bool isConsumed = false;
    WSError ret = TransferKeyEventForConsumed(keyEvent, isConsumed, isPreImeEvent);
    if (listener == nullptr || keyEvent == nullptr) {
        LOGE("TransferKeyEventForConsumedAsync: null listener or event persistentId=%{public}d", persistentId_.load());
        return ret;
    }
    OHOS::sptr<OhEventChannelListenerProxy> proxy = new OhEventChannelListenerProxy(listener);
    proxy->OnTransferKeyEventForConsumed(keyEvent->GetId(), isPreImeEvent, isConsumed, ret);
    return ret;
}

WSError OhWindowEventChannel::TransferFocusActiveEvent(bool isFocusActive)
{
    OHOS::sptr<OhSessionStage> stage = OhSessionStage::Find(persistentId_.load());
    if (stage == nullptr) {
        LOGW("TransferFocusActiveEvent: no stage for persistentId=%{public}d", persistentId_.load());
        return WSError::WS_ERROR_NULLPTR;
    }
    stage->BridgeFocus(isFocusActive, "TransferFocusActiveEvent");
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferFocusState(bool focusState)
{
    OHOS::sptr<OhSessionStage> stage = OhSessionStage::Find(persistentId_.load());
    if (stage == nullptr) {
        LOGW("TransferFocusState: no stage for persistentId=%{public}d", persistentId_.load());
        return WSError::WS_ERROR_NULLPTR;
    }
    stage->BridgeFocus(focusState, "TransferFocusState");
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferAccessibilityHoverEvent(float pointX, float pointY, int32_t sourceType,
    int32_t eventType, int64_t timeMs)
{
    static std::atomic<bool> s_once { false };
    LogDeferredOnce(s_once, __func__, persistentId_.load());
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferAccessibilityChildTreeRegister(uint32_t windowId, int32_t treeId,
    int64_t accessibilityId)
{
    static std::atomic<bool> s_once { false };
    LogDeferredOnce(s_once, __func__, persistentId_.load());
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferAccessibilityChildTreeUnregister()
{
    static std::atomic<bool> s_once { false };
    LogDeferredOnce(s_once, __func__, persistentId_.load());
    return WSError::WS_OK;
}

WSError OhWindowEventChannel::TransferAccessibilityDumpChildInfo(const std::vector<std::string>& params,
    std::vector<std::string>& info)
{
    static std::atomic<bool> s_once { false };
    LogDeferredOnce(s_once, __func__, persistentId_.load());
    info.clear();
    return WSError::WS_OK;
}

}  // namespace oh_adapter
