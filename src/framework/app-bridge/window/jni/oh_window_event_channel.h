/*
 * oh_window_event_channel.h
 *
 * IWindowEventChannel stub for an Android main window under SceneBoard
 * (7.0.0.39, 11 methods).  Design: SceneBoard_Window_Bridge_design.html 7.9.
 *
 * Input that SceneBoard routes through the channel (instead of MMI's direct
 * delivery) is converted with the same OH -> Android code the MMI consumer
 * uses (oh_input_bridge.cpp) and published into the window's InputChannel.
 * The "ForConsumed" variants wait for the InputChannel Finished reply to learn
 * whether the app handled the event.
 *
 * Note: IWindowEventChannelListener::OnTransferKeyEventForConsumed is NOT part
 * of this interface - SceneBoard implements the listener; this channel calls it
 * to report an async result (see OhEventChannelListenerProxy in the .cpp).
 */
#ifndef OH_WINDOW_EVENT_CHANNEL_H
#define OH_WINDOW_EVENT_CHANNEL_H

#include <atomic>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "window_event_channel_stub.h"

namespace oh_adapter {

class OhWindowEventChannel : public OHOS::Rosen::WindowEventChannelStub {
public:
    explicit OhWindowEventChannel(int32_t persistentId);
    ~OhWindowEventChannel() override = default;
    // P2.2: keyed after the CreateAndConnectSpecificSession reply (sub session).
    void setPersistentId(int32_t persistentId) { persistentId_.store(persistentId); }

    OHOS::Rosen::WSError TransferKeyEvent(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent) override;
    OHOS::Rosen::WSError TransferPointerEvent(const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent) override;
    OHOS::Rosen::WSError TransferBackpressedEventForConsumed(bool& isConsumed) override;
    OHOS::Rosen::WSError TransferKeyEventForConsumed(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
        bool& isConsumed, bool isPreImeEvent) override;
    OHOS::Rosen::WSError TransferKeyEventForConsumedAsync(const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
        bool isPreImeEvent, const OHOS::sptr<OHOS::IRemoteObject>& listener) override;
    OHOS::Rosen::WSError TransferFocusActiveEvent(bool isFocusActive) override;
    OHOS::Rosen::WSError TransferFocusState(bool focusState) override;
    OHOS::Rosen::WSError TransferAccessibilityHoverEvent(float pointX, float pointY, int32_t sourceType,
        int32_t eventType, int64_t timeMs) override;
    OHOS::Rosen::WSError TransferAccessibilityChildTreeRegister(uint32_t windowId, int32_t treeId,
        int64_t accessibilityId) override;
    OHOS::Rosen::WSError TransferAccessibilityChildTreeUnregister() override;
    OHOS::Rosen::WSError TransferAccessibilityDumpChildInfo(const std::vector<std::string>& params,
        std::vector<std::string>& info) override;

private:
    std::atomic<int32_t> persistentId_;   // 0 until a sub session is keyed
};

}  // namespace oh_adapter

#endif  // OH_WINDOW_EVENT_CHANNEL_H
