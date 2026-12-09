/*
 * Copyright (c) 2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef OHOS_MMI_MULTIMODALINPUTCONNECTPROXY_H
#define OHOS_MMI_MULTIMODALINPUTCONNECTPROXY_H

#include <iremote_proxy.h>
#include "imultimodal_input_connect.h"

namespace OHOS {
namespace MMI {

class MultimodalInputConnectProxy : public IRemoteProxy<IMultimodalInputConnect> {
public:
    explicit MultimodalInputConnectProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IMultimodalInputConnect>(remote)
    {}

    virtual ~MultimodalInputConnectProxy()
    {}

    ErrCode AllocSocketFd(
        const std::string& programName,
        int32_t moduleType,
        int& socketFd,
        int32_t& tokenType) override;

    ErrCode AddInputEventFilter(
        const sptr<IEventFilter>& filter,
        int32_t filterId,
        int32_t priority,
        uint32_t deviceTags) override;

    ErrCode NotifyNapOnline() override;

    ErrCode RemoveInputEventObserver() override;

    ErrCode RemoveInputEventFilter(
        int32_t filterId) override;

    ErrCode SetMouseScrollRows(
        int32_t rows) override;

    ErrCode GetMouseScrollRows(
        int32_t& rows) override;

    ErrCode SetCustomCursorPixelMap(
        int32_t windowId,
        int32_t focusX,
        int32_t focusY,
        const CursorPixelMap& pixelMap) override;

    ErrCode SetCustomCursor(
        int32_t windowId,
        const CustomCursorParcel& curParcel,
        const CursorOptionsParcel& cOptionParcel) override;

    ErrCode SetUIExtensionCustomCursor(
        int32_t windowId,
        const CustomCursorParcel& curParcel,
        const CursorOptionsParcel& cOptionParcel,
        const sptr<IRemoteObject>& token) override;

    ErrCode SetMouseIcon(
        int32_t windowId,
        const CursorPixelMap& pixelMap) override;

    ErrCode SetPointerSize(
        int32_t size) override;

    ErrCode SetNapStatus(
        int32_t pid,
        int32_t uid,
        const std::string& bundleName,
        int32_t napStatus) override;

    ErrCode GetPointerSize(
        int32_t& size) override;

    ErrCode GetCursorSurfaceId(
        uint64_t& surfaceId) override;

    ErrCode SetMouseHotSpot(
        int32_t pid,
        int32_t windowId,
        int32_t hotSpotX,
        int32_t hotSpotY) override;

    ErrCode SetMousePrimaryButton(
        int32_t primaryButton) override;

    ErrCode GetMousePrimaryButton(
        int32_t& primaryButton) override;

    ErrCode SetHoverScrollState(
        bool state) override;

    ErrCode GetHoverScrollState(
        bool& state) override;

    ErrCode SetPointerVisible(
        bool visible,
        int32_t priority) override;

    ErrCode IsPointerVisible(
        bool& visible) override;

    ErrCode MarkProcessed(
        int32_t eventType,
        int32_t eventId) override;

    ErrCode SetPointerColor(
        int32_t color) override;

    ErrCode GetPointerColor(
        int32_t& color) override;

    ErrCode EnableCombineKey(
        bool enable) override;

    ErrCode SetPointerSpeed(
        int32_t speed) override;

    ErrCode GetPointerSpeed(
        int32_t& speed) override;

    ErrCode SetPointerStyle(
        int32_t windowId,
        const PointerStyle& pointerStyle) override;

    ErrCode SetUIExtensionPointerStyle(
        int32_t windowId,
        const PointerStyle& pointerStyle,
        const sptr<IRemoteObject>& token) override;

    ErrCode GetPointerStyle(
        int32_t windowId,
        PointerStyle& pointerStyle) override;

    ErrCode GetUIExtensionPointerStyle(
        int32_t windowId,
        PointerStyle& pointerStyle,
        const sptr<IRemoteObject>& token) override;

    ErrCode SupportKeys(
        int32_t deviceId,
        const std::vector<int32_t>& keys,
        std::vector<bool>& keystroke) override;

    ErrCode GetDeviceIds(
        std::vector<int32_t>& ids) override;

    ErrCode GetDevice(
        int32_t deviceId,
        InputDevice& inputDevice) override;

    ErrCode RegisterDevListener() override;

    ErrCode UnregisterDevListener() override;

    ErrCode GetKeyboardType(
        int32_t deviceId,
        int32_t& keyboardType) override;

    ErrCode SetKeyboardRepeatDelay(
        int32_t delay) override;

    ErrCode SetKeyboardRepeatRate(
        int32_t rate) override;

    ErrCode GetKeyboardRepeatDelay(
        int32_t& delay) override;

    ErrCode GetKeyboardRepeatRate(
        int32_t& rate) override;

    ErrCode AddInputHandler(
        int32_t handlerType,
        uint32_t eventType,
        int32_t priority,
        uint32_t deviceTags,
        const std::vector<int32_t>& actionsType) override;

    ErrCode RemoveInputHandler(
        int32_t handlerType,
        uint32_t eventType,
        int32_t priority,
        uint32_t deviceTags,
        const std::vector<int32_t>& actionsType) override;

    ErrCode AddPreInputHandler(
        int32_t handlerId,
        uint32_t eventType,
        const std::vector<int32_t>& keys) override;

    ErrCode RemovePreInputHandler(
        int32_t handlerId) override;

    ErrCode AddGestureMonitor(
        int32_t handlerType,
        uint32_t eventType,
        uint32_t gestureType,
        int32_t fingers) override;

    ErrCode RemoveGestureMonitor(
        int32_t handlerType,
        uint32_t eventType,
        uint32_t gestureType,
        int32_t fingers) override;

    ErrCode MarkEventConsumed(
        int32_t eventId) override;

    ErrCode MoveMouseEvent(
        int32_t offsetX,
        int32_t offsetY) override;

    ErrCode InjectKeyEvent(
        const KeyEvent& keyEvent,
        bool isNativeInject) override;

    ErrCode SubscribeKeyEvent(
        int32_t subscribeId,
        const KeyOption& keyOption) override;

    ErrCode UnsubscribeKeyEvent(
        int32_t subscribeId) override;

    ErrCode SubscribeHotkey(
        int32_t subscribeId,
        const KeyOption& keyOption) override;

    ErrCode UnsubscribeHotkey(
        int32_t subscribeId) override;

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
    ErrCode SubscribeKeyMonitor(
        const KeyMonitorOption& keyOption) override;
#endif

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
    ErrCode UnsubscribeKeyMonitor(
        const KeyMonitorOption& keyOption) override;
#endif

    ErrCode SubscribeSwitchEvent(
        int32_t subscribeId,
        int32_t switchType) override;

    ErrCode UnsubscribeSwitchEvent(
        int32_t subscribeId) override;

    ErrCode SubscribeTabletProximity(
        int32_t subscribeId) override;

    ErrCode UnsubscribetabletProximity(
        int32_t subscribeId) override;

    ErrCode SubscribeLongPressEvent(
        int32_t subscribeId,
        const LongPressRequest& longPressRequest) override;

    ErrCode UnsubscribeLongPressEvent(
        int32_t subscribeId) override;

    ErrCode InjectPointerEvent(
        const PointerEvent& pointerEvent,
        bool isNativeInject,
        int32_t useCoordinate) override;

    ErrCode InjectTouchPadEvent(
        const PointerEvent& pointerEvent,
        const TouchpadCDG& touchpadCDG,
        bool isNativeInject) override;

#ifdef OHOS_BUILD_ENABLE_CONTROLLER_INJECT
    ErrCode CreateTouchController() override;
#endif

    ErrCode CreateMouseController() override;

    ErrCode CreateKeyboardController() override;

    ErrCode SetAnrObserver() override;

    ErrCode GetDisplayBindInfo(
        std::vector<DisplayBindInfo>& infos) override;

    ErrCode SetMoveEventFilters(
        bool flag) override;

    ErrCode SetCurrentUser(
        int32_t userId) override;

    ErrCode SetTouchpadThreeFingersTapSwitch(
        bool switchFlag) override;

    ErrCode GetTouchpadThreeFingersTapSwitch(
        bool& switchFlag) override;

    ErrCode AddVirtualInputDevice(
        const InputDevice& device,
        int32_t& deviceId) override;

    ErrCode RemoveVirtualInputDevice(
        int32_t deviceId) override;

    ErrCode EnableHardwareCursorStats(
        bool enable) override;

    ErrCode GetHardwareCursorStats(
        uint32_t& frameCount,
        uint32_t& vsyncCount) override;

    ErrCode GetAllMmiSubscribedEvents(
        MmiEventMap& mmiEventMap) override;

    ErrCode SetDisplayBind(
        int32_t deviceId,
        int32_t displayId,
        std::string& msg) override;

    ErrCode GetFunctionKeyState(
        int32_t funckey,
        bool& state) override;

    ErrCode SetFunctionKeyState(
        int32_t funcKey,
        bool enable) override;

    ErrCode SetPointerLocation(
        int32_t x,
        int32_t y,
        int32_t displayId) override;

    ErrCode GetPointerLocation(
        int32_t& displayId,
        double& displayX,
        double& displayY) override;

    ErrCode ClearWindowPointerStyle(
        int32_t pid,
        int32_t windowId) override;

    ErrCode SetMouseCaptureMode(
        int32_t windowId,
        bool isCaptureMode) override;

    ErrCode GetWindowPid(
        int32_t windowId,
        int32_t& windowPid) override;

    ErrCode AppendExtraData(
        const ExtraData& extraData) override;

    ErrCode EnableInputDevice(
        bool enable) override;

    ErrCode SetKeyDownDuration(
        const std::string& businessId,
        int32_t delay) override;

    ErrCode SetTouchpadScrollSwitch(
        bool switchFlag) override;

    ErrCode GetTouchpadScrollSwitch(
        bool& switchFlag) override;

    ErrCode SetTouchpadScrollDirection(
        bool state) override;

    ErrCode GetTouchpadScrollDirection(
        bool& state) override;

    ErrCode SetTouchpadTapSwitch(
        bool switchFlag) override;

    ErrCode GetTouchpadTapSwitch(
        bool& switchFlag) override;

    ErrCode SetTouchpadPointerSpeed(
        int32_t speed) override;

    ErrCode GetTouchpadPointerSpeed(
        int32_t& speed) override;

    ErrCode GetTouchpadCDG(
        TouchpadCDG& touchpadCDG) override;

    ErrCode SetTouchpadPinchSwitch(
        bool switchFlag) override;

    ErrCode GetTouchpadPinchSwitch(
        bool& switchFlag) override;

    ErrCode SetTouchpadSwipeSwitch(
        bool switchFlag) override;

    ErrCode GetTouchpadSwipeSwitch(
        bool& switchFlag) override;

    ErrCode SetTouchpadRightClickType(
        int32_t type) override;

    ErrCode GetTouchpadRightClickType(
        int32_t& type) override;

    ErrCode SetTouchpadRotateSwitch(
        bool rotateSwitch) override;

    ErrCode GetTouchpadRotateSwitch(
        bool& rotateSwitch) override;

    ErrCode SetTouchpadDoubleTapAndDragState(
        bool switchFlag) override;

    ErrCode GetTouchpadDoubleTapAndDragState(
        bool& switchFlag) override;

    ErrCode SetShieldStatus(
        int32_t shieldMode,
        bool isShield) override;

    ErrCode GetShieldStatus(
        int32_t shieldMode,
        bool& isShield) override;

    ErrCode GetKeyState(
        std::vector<int32_t>& pressedKeys,
        std::unordered_map<int32_t, int32_t>& specialKeysState) override;

    ErrCode Authorize(
        bool isAuthorize) override;

    ErrCode CancelInjection() override;

    ErrCode RequestInjection(
        int32_t& status,
        int32_t& reqId) override;

    ErrCode QueryAuthorizedStatus(
        int32_t& status) override;

    ErrCode HasIrEmitter(
        bool& hasIrEmitter) override;

    ErrCode GetInfraredFrequencies(
        std::vector<InfraredFrequency>& requencys) override;

    ErrCode TransmitInfrared(
        int64_t number,
        const std::vector<int64_t>& pattern) override;

#ifdef OHOS_BUILD_ENABLE_VKEYBOARD
    ErrCode CreateVKeyboardDevice(
        sptr<IRemoteObject>& vkeyboardDevice) override;
#endif

    ErrCode SetPixelMapData(
        int32_t infoId,
        const CursorPixelMap& pixelMap) override;

    ErrCode SetTouchpadScrollRows(
        int32_t rows) override;

    ErrCode GetTouchpadScrollRows(
        int32_t& rows) override;

    ErrCode SetMouseScrollDirection(
        bool state) override;

    ErrCode GetMouseScrollDirection(
        bool& state) override;

    ErrCode SetClientInfo(
        int32_t pid,
        uint64_t readThreadId) override;

    ErrCode GetIntervalSinceLastInput(
        int64_t& timeInterval) override;

#ifdef OHOS_BUILD_ENABLE_MAGICCURSOR
    ErrCode GetPointerSnapshot(
        CursorPixelMap& pixelMap) override;
#endif

    ErrCode TransferBinderClientSrv(
        const sptr<IRemoteObject>& binderClientObject) override;

    ErrCode SkipPointerLayer(
        bool isSkip) override;

#ifdef OHOS_BUILD_ENABLE_ANCO
    ErrCode AncoAddChannel(
        const sptr<IAncoChannel>& channel) override;
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
    ErrCode AncoRemoveChannel(
        const sptr<IAncoChannel>& channel) override;
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
    ErrCode CheckKnuckleEvent(
        float pointX,
        float pointY,
        bool& isKnuckleType) override;
#endif

    ErrCode GetAllSystemHotkeys(
        std::vector<KeyOption>& keyOptions) override;

    ErrCode SetInputDeviceEnabled(
        int32_t deviceId,
        bool enable,
        int32_t index) override;

    ErrCode DisableInputEventDispatch(
        bool disabled) override;

    ErrCode EnableInputExtension(
        const std::string& uuid,
        bool enabled) override;

    ErrCode ShiftAppPointerEvent(
        const ShiftWindowParam& param,
        bool autoGenDown) override;

    ErrCode SetMultiWindowScreenId(
        uint64_t screenId,
        uint64_t displayNodeScreenId) override;

    ErrCode QuerySwitchStatus(
        int32_t switchType,
        int32_t& status) override;

    ErrCode SetKnuckleSwitch(
        bool isKnuckleSwitch) override;

    ErrCode GetKnuckleSwitch(
        bool& isKnuckleSwitch) override;

    ErrCode LaunchAiScreenAbility() override;

    ErrCode GetMaxMultiTouchPointNum(
        int32_t& pointNum) override;

    ErrCode SubscribeInputActive(
        int32_t subscribeId,
        int64_t interval) override;

    ErrCode UnsubscribeInputActive(
        int32_t subscribeId) override;

    ErrCode SetMouseAccelerateMotionSwitch(
        int32_t deviceId,
        bool enable) override;

    ErrCode SwitchScreenCapturePermission(
        uint32_t permissionType,
        bool enable) override;

    ErrCode ClearMouseHideFlag(
        int32_t eventId) override;

    ErrCode QueryPointerRecord(
        int32_t count,
        std::vector<std::shared_ptr<PointerEvent>>& pointerList) override;

    ErrCode AddKeyEventHook(
        int32_t& hookId) override;

    ErrCode RemoveKeyEventHook(
        int32_t hookId) override;

    ErrCode DispatchToNextHandler(
        int32_t eventId) override;

    ErrCode GetExternalObject(
        const std::string& pluginName,
        sptr<IRemoteObject>& pluginRemoteStub) override;

    ErrCode AddInputEventHook(
        uint32_t hookEventType) override;

    ErrCode RemoveInputEventHook(
        uint32_t hookEventType) override;

    ErrCode DispatchToNextHandler(
        const KeyEvent& keyEvent) override;

    ErrCode DispatchToNextHandler(
        const PointerEvent& pointerEvent) override;

    ErrCode SetKeyStatusRecord(
        bool enable,
        int32_t timeout) override;

    ErrCode GetCurrentCursorInfo(
        bool& visible,
        PointerStyle& pointerStyle) override;

    ErrCode GetUserDefinedCursorPixelMap(
        std::shared_ptr<PixelMap>& pixelMap) override;

    ErrCode IsPointerInit(
        bool& status) override;

#ifdef OHOS_BUILD_ENABLE_ANCO_GAME_EVENT_MAPPING
    ErrCode ControlMouseEventToAnco(
        int32_t windowId,
        bool enable) override;
#endif

    ErrCode DeliverNonce(
        const std::string& nonce) override;

    ErrCode RedispatchInputEvent(
        const PointerEvent& pointerEvent) override;

    ErrCode UpdateUIExtensionInfo(
        const std::vector<UIExtensionInfo>& uiExtensionInfos) override;

private:
    static inline BrokerDelegator<MultimodalInputConnectProxy> delegator_;
};
} // namespace MMI
} // namespace OHOS
#endif // OHOS_MMI_MULTIMODALINPUTCONNECTPROXY_H

