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

#ifndef OHOS_MMI_IMULTIMODALINPUTCONNECT_H
#define OHOS_MMI_IMULTIMODALINPUTCONNECT_H

#include <cstdint>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "extra_data.h"
#include "hilog/log.h"
#include "ianco_channel.h"
#include "ievent_filter.h"
#include "infrared_frequency_info.h"
#include "input_device.h"
#include "key_event.h"
#include "key_option.h"
#include "long_press_event.h"
#include "mmi_event_map.h"
#include "pixel_map.h"
#include "pointer_event.h"
#include "pointer_style.h"
#include "shift_info.h"
#include "touchpad_control_display_gain.h"
#include "window_info.h"

using OHOS::MMI::InputDevice;
using OHOS::MMI::KeyEvent;
using OHOS::MMI::KeyOption;
using OHOS::MMI::LongPressRequest;
using OHOS::MMI::PointerEvent;
using OHOS::Media::PixelMap;
using OHOS::MMI::ShiftWindowParam;
using OHOS::MMI::ExtraData;
using OHOS::MMI::MmiEventMap;
using OHOS::MMI::TouchpadCDG;
using OHOS::MMI::InfraredFrequency;
using OHOS::MMI::CustomCursorParcel;
using OHOS::MMI::CursorOptionsParcel;
using OHOS::MMI::CursorPixelMap;
using OHOS::MMI::DisplayBindInfo;
using OHOS::MMI::UIExtensionInfo;
using OHOS::MMI::PointerStyle;
using OHOS::MMI::KeyMonitorOption;
using OHOS::MMI::IAncoChannel;
using OHOS::MMI::IEventFilter;

namespace OHOS {
namespace MMI {

enum class IMultimodalInputConnectIpcCode {
    COMMAND_ALLOC_SOCKET_FD = MIN_TRANSACTION_ID,
    COMMAND_ADD_INPUT_EVENT_FILTER,
    COMMAND_NOTIFY_NAP_ONLINE,
    COMMAND_REMOVE_INPUT_EVENT_OBSERVER,
    COMMAND_REMOVE_INPUT_EVENT_FILTER,
    COMMAND_SET_MOUSE_SCROLL_ROWS,
    COMMAND_GET_MOUSE_SCROLL_ROWS,
    COMMAND_SET_CUSTOM_CURSOR_PIXEL_MAP,
    COMMAND_SET_CUSTOM_CURSOR,
    COMMAND_SET_U_I_EXTENSION_CUSTOM_CURSOR,
    COMMAND_SET_MOUSE_ICON,
    COMMAND_SET_POINTER_SIZE,
    COMMAND_SET_NAP_STATUS,
    COMMAND_GET_POINTER_SIZE,
    COMMAND_GET_CURSOR_SURFACE_ID,
    COMMAND_SET_MOUSE_HOT_SPOT,
    COMMAND_SET_MOUSE_PRIMARY_BUTTON,
    COMMAND_GET_MOUSE_PRIMARY_BUTTON,
    COMMAND_SET_HOVER_SCROLL_STATE,
    COMMAND_GET_HOVER_SCROLL_STATE,
    COMMAND_SET_POINTER_VISIBLE,
    COMMAND_IS_POINTER_VISIBLE,
    COMMAND_MARK_PROCESSED,
    COMMAND_SET_POINTER_COLOR,
    COMMAND_GET_POINTER_COLOR,
    COMMAND_ENABLE_COMBINE_KEY,
    COMMAND_SET_POINTER_SPEED,
    COMMAND_GET_POINTER_SPEED,
    COMMAND_SET_POINTER_STYLE,
    COMMAND_SET_U_I_EXTENSION_POINTER_STYLE,
    COMMAND_GET_POINTER_STYLE,
    COMMAND_GET_U_I_EXTENSION_POINTER_STYLE,
    COMMAND_SUPPORT_KEYS,
    COMMAND_GET_DEVICE_IDS,
    COMMAND_GET_DEVICE,
    COMMAND_REGISTER_DEV_LISTENER,
    COMMAND_UNREGISTER_DEV_LISTENER,
    COMMAND_GET_KEYBOARD_TYPE,
    COMMAND_SET_KEYBOARD_REPEAT_DELAY,
    COMMAND_SET_KEYBOARD_REPEAT_RATE,
    COMMAND_GET_KEYBOARD_REPEAT_DELAY,
    COMMAND_GET_KEYBOARD_REPEAT_RATE,
    COMMAND_ADD_INPUT_HANDLER,
    COMMAND_REMOVE_INPUT_HANDLER,
    COMMAND_ADD_PRE_INPUT_HANDLER,
    COMMAND_REMOVE_PRE_INPUT_HANDLER,
    COMMAND_ADD_GESTURE_MONITOR,
    COMMAND_REMOVE_GESTURE_MONITOR,
    COMMAND_MARK_EVENT_CONSUMED,
    COMMAND_MOVE_MOUSE_EVENT,
    COMMAND_INJECT_KEY_EVENT,
    COMMAND_SUBSCRIBE_KEY_EVENT,
    COMMAND_UNSUBSCRIBE_KEY_EVENT,
    COMMAND_SUBSCRIBE_HOTKEY,
    COMMAND_UNSUBSCRIBE_HOTKEY,
    COMMAND_SUBSCRIBE_KEY_MONITOR,
    COMMAND_UNSUBSCRIBE_KEY_MONITOR,
    COMMAND_SUBSCRIBE_SWITCH_EVENT,
    COMMAND_UNSUBSCRIBE_SWITCH_EVENT,
    COMMAND_SUBSCRIBE_TABLET_PROXIMITY,
    COMMAND_UNSUBSCRIBETABLET_PROXIMITY,
    COMMAND_SUBSCRIBE_LONG_PRESS_EVENT,
    COMMAND_UNSUBSCRIBE_LONG_PRESS_EVENT,
    COMMAND_INJECT_POINTER_EVENT,
    COMMAND_INJECT_TOUCH_PAD_EVENT,
    COMMAND_CREATE_TOUCH_CONTROLLER,
    COMMAND_CREATE_MOUSE_CONTROLLER,
    COMMAND_CREATE_KEYBOARD_CONTROLLER,
    COMMAND_SET_ANR_OBSERVER,
    COMMAND_GET_DISPLAY_BIND_INFO,
    COMMAND_SET_MOVE_EVENT_FILTERS,
    COMMAND_SET_CURRENT_USER,
    COMMAND_SET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH,
    COMMAND_GET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH,
    COMMAND_ADD_VIRTUAL_INPUT_DEVICE,
    COMMAND_REMOVE_VIRTUAL_INPUT_DEVICE,
    COMMAND_ENABLE_HARDWARE_CURSOR_STATS,
    COMMAND_GET_HARDWARE_CURSOR_STATS,
    COMMAND_GET_ALL_MMI_SUBSCRIBED_EVENTS,
    COMMAND_SET_DISPLAY_BIND,
    COMMAND_GET_FUNCTION_KEY_STATE,
    COMMAND_SET_FUNCTION_KEY_STATE,
    COMMAND_SET_POINTER_LOCATION,
    COMMAND_GET_POINTER_LOCATION,
    COMMAND_CLEAR_WINDOW_POINTER_STYLE,
    COMMAND_SET_MOUSE_CAPTURE_MODE,
    COMMAND_GET_WINDOW_PID,
    COMMAND_APPEND_EXTRA_DATA,
    COMMAND_ENABLE_INPUT_DEVICE,
    COMMAND_SET_KEY_DOWN_DURATION,
    COMMAND_SET_TOUCHPAD_SCROLL_SWITCH,
    COMMAND_GET_TOUCHPAD_SCROLL_SWITCH,
    COMMAND_SET_TOUCHPAD_SCROLL_DIRECTION,
    COMMAND_GET_TOUCHPAD_SCROLL_DIRECTION,
    COMMAND_SET_TOUCHPAD_TAP_SWITCH,
    COMMAND_GET_TOUCHPAD_TAP_SWITCH,
    COMMAND_SET_TOUCHPAD_POINTER_SPEED,
    COMMAND_GET_TOUCHPAD_POINTER_SPEED,
    COMMAND_GET_TOUCHPAD_C_D_G,
    COMMAND_SET_TOUCHPAD_PINCH_SWITCH,
    COMMAND_GET_TOUCHPAD_PINCH_SWITCH,
    COMMAND_SET_TOUCHPAD_SWIPE_SWITCH,
    COMMAND_GET_TOUCHPAD_SWIPE_SWITCH,
    COMMAND_SET_TOUCHPAD_RIGHT_CLICK_TYPE,
    COMMAND_GET_TOUCHPAD_RIGHT_CLICK_TYPE,
    COMMAND_SET_TOUCHPAD_ROTATE_SWITCH,
    COMMAND_GET_TOUCHPAD_ROTATE_SWITCH,
    COMMAND_SET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE,
    COMMAND_GET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE,
    COMMAND_SET_SHIELD_STATUS,
    COMMAND_GET_SHIELD_STATUS,
    COMMAND_GET_KEY_STATE,
    COMMAND_AUTHORIZE,
    COMMAND_CANCEL_INJECTION,
    COMMAND_REQUEST_INJECTION,
    COMMAND_QUERY_AUTHORIZED_STATUS,
    COMMAND_HAS_IR_EMITTER,
    COMMAND_GET_INFRARED_FREQUENCIES,
    COMMAND_TRANSMIT_INFRARED,
    COMMAND_CREATE_V_KEYBOARD_DEVICE,
    COMMAND_SET_PIXEL_MAP_DATA,
    COMMAND_SET_TOUCHPAD_SCROLL_ROWS,
    COMMAND_GET_TOUCHPAD_SCROLL_ROWS,
    COMMAND_SET_MOUSE_SCROLL_DIRECTION,
    COMMAND_GET_MOUSE_SCROLL_DIRECTION,
    COMMAND_SET_CLIENT_INFO,
    COMMAND_GET_INTERVAL_SINCE_LAST_INPUT,
    COMMAND_GET_POINTER_SNAPSHOT,
    COMMAND_TRANSFER_BINDER_CLIENT_SRV,
    COMMAND_SKIP_POINTER_LAYER,
    COMMAND_ANCO_ADD_CHANNEL,
    COMMAND_ANCO_REMOVE_CHANNEL,
    COMMAND_CHECK_KNUCKLE_EVENT,
    COMMAND_GET_ALL_SYSTEM_HOTKEYS,
    COMMAND_SET_INPUT_DEVICE_ENABLED,
    COMMAND_DISABLE_INPUT_EVENT_DISPATCH,
    COMMAND_ENABLE_INPUT_EXTENSION,
    COMMAND_SHIFT_APP_POINTER_EVENT,
    COMMAND_SET_MULTI_WINDOW_SCREEN_ID,
    COMMAND_QUERY_SWITCH_STATUS,
    COMMAND_SET_KNUCKLE_SWITCH,
    COMMAND_GET_KNUCKLE_SWITCH,
    COMMAND_LAUNCH_AI_SCREEN_ABILITY,
    COMMAND_GET_MAX_MULTI_TOUCH_POINT_NUM,
    COMMAND_SUBSCRIBE_INPUT_ACTIVE,
    COMMAND_UNSUBSCRIBE_INPUT_ACTIVE,
    COMMAND_SET_MOUSE_ACCELERATE_MOTION_SWITCH,
    COMMAND_SWITCH_SCREEN_CAPTURE_PERMISSION,
    COMMAND_CLEAR_MOUSE_HIDE_FLAG,
    COMMAND_QUERY_POINTER_RECORD,
    COMMAND_ADD_KEY_EVENT_HOOK,
    COMMAND_REMOVE_KEY_EVENT_HOOK,
    COMMAND_DISPATCH_TO_NEXT_HANDLER,
    COMMAND_GET_EXTERNAL_OBJECT,
    COMMAND_ADD_INPUT_EVENT_HOOK,
    COMMAND_REMOVE_INPUT_EVENT_HOOK,
    COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_KEYEVENT,
    COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_POINTEREVENT,
    COMMAND_SET_KEY_STATUS_RECORD,
    COMMAND_GET_CURRENT_CURSOR_INFO,
    COMMAND_GET_USER_DEFINED_CURSOR_PIXEL_MAP,
    COMMAND_IS_POINTER_INIT,
    COMMAND_CONTROL_MOUSE_EVENT_TO_ANCO,
    COMMAND_DELIVER_NONCE,
    COMMAND_REDISPATCH_INPUT_EVENT,
    COMMAND_UPDATE_U_I_EXTENSION_INFO,
};

class IMultimodalInputConnect : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MMI.IMultimodalInputConnect");

    virtual ErrCode AllocSocketFd(
        const std::string& programName,
        int32_t moduleType,
        int& socketFd,
        int32_t& tokenType) = 0;

    virtual ErrCode AddInputEventFilter(
        const sptr<IEventFilter>& filter,
        int32_t filterId,
        int32_t priority,
        uint32_t deviceTags) = 0;

    virtual ErrCode NotifyNapOnline() = 0;

    virtual ErrCode RemoveInputEventObserver() = 0;

    virtual ErrCode RemoveInputEventFilter(
        int32_t filterId) = 0;

    virtual ErrCode SetMouseScrollRows(
        int32_t rows) = 0;

    virtual ErrCode GetMouseScrollRows(
        int32_t& rows) = 0;

    virtual ErrCode SetCustomCursorPixelMap(
        int32_t windowId,
        int32_t focusX,
        int32_t focusY,
        const CursorPixelMap& pixelMap) = 0;

    virtual ErrCode SetCustomCursor(
        int32_t windowId,
        const CustomCursorParcel& curParcel,
        const CursorOptionsParcel& cOptionParcel) = 0;

    virtual ErrCode SetUIExtensionCustomCursor(
        int32_t windowId,
        const CustomCursorParcel& curParcel,
        const CursorOptionsParcel& cOptionParcel,
        const sptr<IRemoteObject>& token) = 0;

    virtual ErrCode SetMouseIcon(
        int32_t windowId,
        const CursorPixelMap& pixelMap) = 0;

    virtual ErrCode SetPointerSize(
        int32_t size) = 0;

    virtual ErrCode SetNapStatus(
        int32_t pid,
        int32_t uid,
        const std::string& bundleName,
        int32_t napStatus) = 0;

    virtual ErrCode GetPointerSize(
        int32_t& size) = 0;

    virtual ErrCode GetCursorSurfaceId(
        uint64_t& surfaceId) = 0;

    virtual ErrCode SetMouseHotSpot(
        int32_t pid,
        int32_t windowId,
        int32_t hotSpotX,
        int32_t hotSpotY) = 0;

    virtual ErrCode SetMousePrimaryButton(
        int32_t primaryButton) = 0;

    virtual ErrCode GetMousePrimaryButton(
        int32_t& primaryButton) = 0;

    virtual ErrCode SetHoverScrollState(
        bool state) = 0;

    virtual ErrCode GetHoverScrollState(
        bool& state) = 0;

    virtual ErrCode SetPointerVisible(
        bool visible,
        int32_t priority) = 0;

    virtual ErrCode IsPointerVisible(
        bool& visible) = 0;

    virtual ErrCode MarkProcessed(
        int32_t eventType,
        int32_t eventId) = 0;

    virtual ErrCode SetPointerColor(
        int32_t color) = 0;

    virtual ErrCode GetPointerColor(
        int32_t& color) = 0;

    virtual ErrCode EnableCombineKey(
        bool enable) = 0;

    virtual ErrCode SetPointerSpeed(
        int32_t speed) = 0;

    virtual ErrCode GetPointerSpeed(
        int32_t& speed) = 0;

    virtual ErrCode SetPointerStyle(
        int32_t windowId,
        const PointerStyle& pointerStyle) = 0;

    virtual ErrCode SetUIExtensionPointerStyle(
        int32_t windowId,
        const PointerStyle& pointerStyle,
        const sptr<IRemoteObject>& token) = 0;

    virtual ErrCode GetPointerStyle(
        int32_t windowId,
        PointerStyle& pointerStyle) = 0;

    virtual ErrCode GetUIExtensionPointerStyle(
        int32_t windowId,
        PointerStyle& pointerStyle,
        const sptr<IRemoteObject>& token) = 0;

    virtual ErrCode SupportKeys(
        int32_t deviceId,
        const std::vector<int32_t>& keys,
        std::vector<bool>& keystroke) = 0;

    virtual ErrCode GetDeviceIds(
        std::vector<int32_t>& ids) = 0;

    virtual ErrCode GetDevice(
        int32_t deviceId,
        InputDevice& inputDevice) = 0;

    virtual ErrCode RegisterDevListener() = 0;

    virtual ErrCode UnregisterDevListener() = 0;

    virtual ErrCode GetKeyboardType(
        int32_t deviceId,
        int32_t& keyboardType) = 0;

    virtual ErrCode SetKeyboardRepeatDelay(
        int32_t delay) = 0;

    virtual ErrCode SetKeyboardRepeatRate(
        int32_t rate) = 0;

    virtual ErrCode GetKeyboardRepeatDelay(
        int32_t& delay) = 0;

    virtual ErrCode GetKeyboardRepeatRate(
        int32_t& rate) = 0;

    virtual ErrCode AddInputHandler(
        int32_t handlerType,
        uint32_t eventType,
        int32_t priority,
        uint32_t deviceTags,
        const std::vector<int32_t>& actionsType) = 0;

    virtual ErrCode RemoveInputHandler(
        int32_t handlerType,
        uint32_t eventType,
        int32_t priority,
        uint32_t deviceTags,
        const std::vector<int32_t>& actionsType) = 0;

    virtual ErrCode AddPreInputHandler(
        int32_t handlerId,
        uint32_t eventType,
        const std::vector<int32_t>& keys) = 0;

    virtual ErrCode RemovePreInputHandler(
        int32_t handlerId) = 0;

    virtual ErrCode AddGestureMonitor(
        int32_t handlerType,
        uint32_t eventType,
        uint32_t gestureType,
        int32_t fingers) = 0;

    virtual ErrCode RemoveGestureMonitor(
        int32_t handlerType,
        uint32_t eventType,
        uint32_t gestureType,
        int32_t fingers) = 0;

    virtual ErrCode MarkEventConsumed(
        int32_t eventId) = 0;

    virtual ErrCode MoveMouseEvent(
        int32_t offsetX,
        int32_t offsetY) = 0;

    virtual ErrCode InjectKeyEvent(
        const KeyEvent& keyEvent,
        bool isNativeInject) = 0;

    virtual ErrCode SubscribeKeyEvent(
        int32_t subscribeId,
        const KeyOption& keyOption) = 0;

    virtual ErrCode UnsubscribeKeyEvent(
        int32_t subscribeId) = 0;

    virtual ErrCode SubscribeHotkey(
        int32_t subscribeId,
        const KeyOption& keyOption) = 0;

    virtual ErrCode UnsubscribeHotkey(
        int32_t subscribeId) = 0;

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
    virtual ErrCode SubscribeKeyMonitor(
        const KeyMonitorOption& keyOption) = 0;
#endif

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
    virtual ErrCode UnsubscribeKeyMonitor(
        const KeyMonitorOption& keyOption) = 0;
#endif

    virtual ErrCode SubscribeSwitchEvent(
        int32_t subscribeId,
        int32_t switchType) = 0;

    virtual ErrCode UnsubscribeSwitchEvent(
        int32_t subscribeId) = 0;

    virtual ErrCode SubscribeTabletProximity(
        int32_t subscribeId) = 0;

    virtual ErrCode UnsubscribetabletProximity(
        int32_t subscribeId) = 0;

    virtual ErrCode SubscribeLongPressEvent(
        int32_t subscribeId,
        const LongPressRequest& longPressRequest) = 0;

    virtual ErrCode UnsubscribeLongPressEvent(
        int32_t subscribeId) = 0;

    virtual ErrCode InjectPointerEvent(
        const PointerEvent& pointerEvent,
        bool isNativeInject,
        int32_t useCoordinate) = 0;

    virtual ErrCode InjectTouchPadEvent(
        const PointerEvent& pointerEvent,
        const TouchpadCDG& touchpadCDG,
        bool isNativeInject) = 0;

#ifdef OHOS_BUILD_ENABLE_CONTROLLER_INJECT
    virtual ErrCode CreateTouchController() = 0;
#endif

    virtual ErrCode CreateMouseController() = 0;

    virtual ErrCode CreateKeyboardController() = 0;

    virtual ErrCode SetAnrObserver() = 0;

    virtual ErrCode GetDisplayBindInfo(
        std::vector<DisplayBindInfo>& infos) = 0;

    virtual ErrCode SetMoveEventFilters(
        bool flag) = 0;

    virtual ErrCode SetCurrentUser(
        int32_t userId) = 0;

    virtual ErrCode SetTouchpadThreeFingersTapSwitch(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadThreeFingersTapSwitch(
        bool& switchFlag) = 0;

    virtual ErrCode AddVirtualInputDevice(
        const InputDevice& device,
        int32_t& deviceId) = 0;

    virtual ErrCode RemoveVirtualInputDevice(
        int32_t deviceId) = 0;

    virtual ErrCode EnableHardwareCursorStats(
        bool enable) = 0;

    virtual ErrCode GetHardwareCursorStats(
        uint32_t& frameCount,
        uint32_t& vsyncCount) = 0;

    virtual ErrCode GetAllMmiSubscribedEvents(
        MmiEventMap& mmiEventMap) = 0;

    virtual ErrCode SetDisplayBind(
        int32_t deviceId,
        int32_t displayId,
        std::string& msg) = 0;

    virtual ErrCode GetFunctionKeyState(
        int32_t funckey,
        bool& state) = 0;

    virtual ErrCode SetFunctionKeyState(
        int32_t funcKey,
        bool enable) = 0;

    virtual ErrCode SetPointerLocation(
        int32_t x,
        int32_t y,
        int32_t displayId) = 0;

    virtual ErrCode GetPointerLocation(
        int32_t& displayId,
        double& displayX,
        double& displayY) = 0;

    virtual ErrCode ClearWindowPointerStyle(
        int32_t pid,
        int32_t windowId) = 0;

    virtual ErrCode SetMouseCaptureMode(
        int32_t windowId,
        bool isCaptureMode) = 0;

    virtual ErrCode GetWindowPid(
        int32_t windowId,
        int32_t& windowPid) = 0;

    virtual ErrCode AppendExtraData(
        const ExtraData& extraData) = 0;

    virtual ErrCode EnableInputDevice(
        bool enable) = 0;

    virtual ErrCode SetKeyDownDuration(
        const std::string& businessId,
        int32_t delay) = 0;

    virtual ErrCode SetTouchpadScrollSwitch(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadScrollSwitch(
        bool& switchFlag) = 0;

    virtual ErrCode SetTouchpadScrollDirection(
        bool state) = 0;

    virtual ErrCode GetTouchpadScrollDirection(
        bool& state) = 0;

    virtual ErrCode SetTouchpadTapSwitch(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadTapSwitch(
        bool& switchFlag) = 0;

    virtual ErrCode SetTouchpadPointerSpeed(
        int32_t speed) = 0;

    virtual ErrCode GetTouchpadPointerSpeed(
        int32_t& speed) = 0;

    virtual ErrCode GetTouchpadCDG(
        TouchpadCDG& touchpadCDG) = 0;

    virtual ErrCode SetTouchpadPinchSwitch(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadPinchSwitch(
        bool& switchFlag) = 0;

    virtual ErrCode SetTouchpadSwipeSwitch(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadSwipeSwitch(
        bool& switchFlag) = 0;

    virtual ErrCode SetTouchpadRightClickType(
        int32_t type) = 0;

    virtual ErrCode GetTouchpadRightClickType(
        int32_t& type) = 0;

    virtual ErrCode SetTouchpadRotateSwitch(
        bool rotateSwitch) = 0;

    virtual ErrCode GetTouchpadRotateSwitch(
        bool& rotateSwitch) = 0;

    virtual ErrCode SetTouchpadDoubleTapAndDragState(
        bool switchFlag) = 0;

    virtual ErrCode GetTouchpadDoubleTapAndDragState(
        bool& switchFlag) = 0;

    virtual ErrCode SetShieldStatus(
        int32_t shieldMode,
        bool isShield) = 0;

    virtual ErrCode GetShieldStatus(
        int32_t shieldMode,
        bool& isShield) = 0;

    virtual ErrCode GetKeyState(
        std::vector<int32_t>& pressedKeys,
        std::unordered_map<int32_t, int32_t>& specialKeysState) = 0;

    virtual ErrCode Authorize(
        bool isAuthorize) = 0;

    virtual ErrCode CancelInjection() = 0;

    virtual ErrCode RequestInjection(
        int32_t& status,
        int32_t& reqId) = 0;

    virtual ErrCode QueryAuthorizedStatus(
        int32_t& status) = 0;

    virtual ErrCode HasIrEmitter(
        bool& hasIrEmitter) = 0;

    virtual ErrCode GetInfraredFrequencies(
        std::vector<InfraredFrequency>& requencys) = 0;

    virtual ErrCode TransmitInfrared(
        int64_t number,
        const std::vector<int64_t>& pattern) = 0;

#ifdef OHOS_BUILD_ENABLE_VKEYBOARD
    virtual ErrCode CreateVKeyboardDevice(
        sptr<IRemoteObject>& vkeyboardDevice) = 0;
#endif

    virtual ErrCode SetPixelMapData(
        int32_t infoId,
        const CursorPixelMap& pixelMap) = 0;

    virtual ErrCode SetTouchpadScrollRows(
        int32_t rows) = 0;

    virtual ErrCode GetTouchpadScrollRows(
        int32_t& rows) = 0;

    virtual ErrCode SetMouseScrollDirection(
        bool state) = 0;

    virtual ErrCode GetMouseScrollDirection(
        bool& state) = 0;

    virtual ErrCode SetClientInfo(
        int32_t pid,
        uint64_t readThreadId) = 0;

    virtual ErrCode GetIntervalSinceLastInput(
        int64_t& timeInterval) = 0;

#ifdef OHOS_BUILD_ENABLE_MAGICCURSOR
    virtual ErrCode GetPointerSnapshot(
        CursorPixelMap& pixelMap) = 0;
#endif

    virtual ErrCode TransferBinderClientSrv(
        const sptr<IRemoteObject>& binderClientObject) = 0;

    virtual ErrCode SkipPointerLayer(
        bool isSkip) = 0;

#ifdef OHOS_BUILD_ENABLE_ANCO
    virtual ErrCode AncoAddChannel(
        const sptr<IAncoChannel>& channel) = 0;
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
    virtual ErrCode AncoRemoveChannel(
        const sptr<IAncoChannel>& channel) = 0;
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
    virtual ErrCode CheckKnuckleEvent(
        float pointX,
        float pointY,
        bool& isKnuckleType) = 0;
#endif

    virtual ErrCode GetAllSystemHotkeys(
        std::vector<KeyOption>& keyOptions) = 0;

    virtual ErrCode SetInputDeviceEnabled(
        int32_t deviceId,
        bool enable,
        int32_t index) = 0;

    virtual ErrCode DisableInputEventDispatch(
        bool disabled) = 0;

    virtual ErrCode EnableInputExtension(
        const std::string& uuid,
        bool enabled) = 0;

    virtual ErrCode ShiftAppPointerEvent(
        const ShiftWindowParam& param,
        bool autoGenDown) = 0;

    virtual ErrCode SetMultiWindowScreenId(
        uint64_t screenId,
        uint64_t displayNodeScreenId) = 0;

    virtual ErrCode QuerySwitchStatus(
        int32_t switchType,
        int32_t& status) = 0;

    virtual ErrCode SetKnuckleSwitch(
        bool isKnuckleSwitch) = 0;

    virtual ErrCode GetKnuckleSwitch(
        bool& isKnuckleSwitch) = 0;

    virtual ErrCode LaunchAiScreenAbility() = 0;

    virtual ErrCode GetMaxMultiTouchPointNum(
        int32_t& pointNum) = 0;

    virtual ErrCode SubscribeInputActive(
        int32_t subscribeId,
        int64_t interval) = 0;

    virtual ErrCode UnsubscribeInputActive(
        int32_t subscribeId) = 0;

    virtual ErrCode SetMouseAccelerateMotionSwitch(
        int32_t deviceId,
        bool enable) = 0;

    virtual ErrCode SwitchScreenCapturePermission(
        uint32_t permissionType,
        bool enable) = 0;

    virtual ErrCode ClearMouseHideFlag(
        int32_t eventId) = 0;

    virtual ErrCode QueryPointerRecord(
        int32_t count,
        std::vector<std::shared_ptr<PointerEvent>>& pointerList) = 0;

    virtual ErrCode AddKeyEventHook(
        int32_t& hookId) = 0;

    virtual ErrCode RemoveKeyEventHook(
        int32_t hookId) = 0;

    virtual ErrCode DispatchToNextHandler(
        int32_t eventId) = 0;

    virtual ErrCode GetExternalObject(
        const std::string& pluginName,
        sptr<IRemoteObject>& pluginRemoteStub) = 0;

    virtual ErrCode AddInputEventHook(
        uint32_t hookEventType) = 0;

    virtual ErrCode RemoveInputEventHook(
        uint32_t hookEventType) = 0;

    virtual ErrCode DispatchToNextHandler(
        const KeyEvent& keyEvent) = 0;

    virtual ErrCode DispatchToNextHandler(
        const PointerEvent& pointerEvent) = 0;

    virtual ErrCode SetKeyStatusRecord(
        bool enable,
        int32_t timeout) = 0;

    virtual ErrCode GetCurrentCursorInfo(
        bool& visible,
        PointerStyle& pointerStyle) = 0;

    virtual ErrCode GetUserDefinedCursorPixelMap(
        std::shared_ptr<PixelMap>& pixelMap) = 0;

    virtual ErrCode IsPointerInit(
        bool& status) = 0;

#ifdef OHOS_BUILD_ENABLE_ANCO_GAME_EVENT_MAPPING
    virtual ErrCode ControlMouseEventToAnco(
        int32_t windowId,
        bool enable) = 0;
#endif

    virtual ErrCode DeliverNonce(
        const std::string& nonce) = 0;

    virtual ErrCode RedispatchInputEvent(
        const PointerEvent& pointerEvent) = 0;

    virtual ErrCode UpdateUIExtensionInfo(
        const std::vector<UIExtensionInfo>& uiExtensionInfos) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002801, "MultimodalInputConnect"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MMI
} // namespace OHOS
#endif // OHOS_MMI_IMULTIMODALINPUTCONNECT_H

