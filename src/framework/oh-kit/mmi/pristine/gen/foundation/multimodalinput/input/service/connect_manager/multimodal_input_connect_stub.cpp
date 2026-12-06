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

#include "multimodal_input_connect_stub.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace MMI {

int32_t MultimodalInputConnectStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IMultimodalInputConnectIpcCode>(code)) {
        case IMultimodalInputConnectIpcCode::COMMAND_ALLOC_SOCKET_FD: {
            std::string programName = Str16ToStr8(data.ReadString16());
            int32_t moduleType = data.ReadInt32();
            int socketFd;
            int32_t tokenType;
            ErrCode errCode = AllocSocketFd(programName, moduleType, socketFd, tokenType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFileDescriptor(socketFd)) {
                    HiLog::Error(LABEL, "Write [socketFd] failed!");
                    if (socketFd >= 0) {
                        fdsan_close_with_tag(socketFd, 0xD002801);
                    }
                    return ERR_INVALID_DATA;
                }
                if (socketFd >= 0) {
                    fdsan_close_with_tag(socketFd, 0xD002801);
                }
                if (!reply.WriteInt32(tokenType)) {
                    HiLog::Error(LABEL, "Write [tokenType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_FILTER: {
            sptr<IEventFilter> filter = iface_cast<IEventFilter>(data.ReadRemoteObject());
            if (filter == nullptr) {
                HiLog::Error(LABEL, "Read [filter] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t filterId = data.ReadInt32();
            int32_t priority = data.ReadInt32();
            uint32_t deviceTags = data.ReadUint32();
            ErrCode errCode = AddInputEventFilter(filter, filterId, priority, deviceTags);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_NOTIFY_NAP_ONLINE: {
            ErrCode errCode = NotifyNapOnline();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_OBSERVER: {
            ErrCode errCode = RemoveInputEventObserver();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_FILTER: {
            int32_t filterId = data.ReadInt32();
            ErrCode errCode = RemoveInputEventFilter(filterId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_ROWS: {
            int32_t rows = data.ReadInt32();
            ErrCode errCode = SetMouseScrollRows(rows);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_ROWS: {
            int32_t rows;
            ErrCode errCode = GetMouseScrollRows(rows);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(rows)) {
                    HiLog::Error(LABEL, "Write [rows] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR_PIXEL_MAP: {
            int32_t windowId = data.ReadInt32();
            int32_t focusX = data.ReadInt32();
            int32_t focusY = data.ReadInt32();
            std::unique_ptr<CursorPixelMap> pixelMap(data.ReadParcelable<CursorPixelMap>());
            if (!pixelMap) {
                HiLog::Error(LABEL, "Read [CursorPixelMap] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCustomCursorPixelMap(windowId, focusX, focusY, *pixelMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR: {
            int32_t windowId = data.ReadInt32();
            std::unique_ptr<CustomCursorParcel> curParcel(data.ReadParcelable<CustomCursorParcel>());
            if (!curParcel) {
                HiLog::Error(LABEL, "Read [CustomCursorParcel] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CursorOptionsParcel> cOptionParcel(data.ReadParcelable<CursorOptionsParcel>());
            if (!cOptionParcel) {
                HiLog::Error(LABEL, "Read [CursorOptionsParcel] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCustomCursor(windowId, *curParcel, *cOptionParcel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_CUSTOM_CURSOR: {
            int32_t windowId = data.ReadInt32();
            std::unique_ptr<CustomCursorParcel> curParcel(data.ReadParcelable<CustomCursorParcel>());
            if (!curParcel) {
                HiLog::Error(LABEL, "Read [CustomCursorParcel] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CursorOptionsParcel> cOptionParcel(data.ReadParcelable<CursorOptionsParcel>());
            if (!cOptionParcel) {
                HiLog::Error(LABEL, "Read [CursorOptionsParcel] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> token = data.ReadRemoteObject();
            if (!token) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetUIExtensionCustomCursor(windowId, *curParcel, *cOptionParcel, token);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ICON: {
            int32_t windowId = data.ReadInt32();
            std::unique_ptr<CursorPixelMap> pixelMap(data.ReadParcelable<CursorPixelMap>());
            if (!pixelMap) {
                HiLog::Error(LABEL, "Read [CursorPixelMap] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetMouseIcon(windowId, *pixelMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SIZE: {
            int32_t size = data.ReadInt32();
            ErrCode errCode = SetPointerSize(size);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_NAP_STATUS: {
            int32_t pid = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            std::string bundleName = Str16ToStr8(data.ReadString16());
            int32_t napStatus = data.ReadInt32();
            ErrCode errCode = SetNapStatus(pid, uid, bundleName, napStatus);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SIZE: {
            int32_t size;
            ErrCode errCode = GetPointerSize(size);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(size)) {
                    HiLog::Error(LABEL, "Write [size] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_CURSOR_SURFACE_ID: {
            uint64_t surfaceId;
            ErrCode errCode = GetCursorSurfaceId(surfaceId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(surfaceId)) {
                    HiLog::Error(LABEL, "Write [surfaceId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_HOT_SPOT: {
            int32_t pid = data.ReadInt32();
            int32_t windowId = data.ReadInt32();
            int32_t hotSpotX = data.ReadInt32();
            int32_t hotSpotY = data.ReadInt32();
            ErrCode errCode = SetMouseHotSpot(pid, windowId, hotSpotX, hotSpotY);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_PRIMARY_BUTTON: {
            int32_t primaryButton = data.ReadInt32();
            ErrCode errCode = SetMousePrimaryButton(primaryButton);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_PRIMARY_BUTTON: {
            int32_t primaryButton;
            ErrCode errCode = GetMousePrimaryButton(primaryButton);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(primaryButton)) {
                    HiLog::Error(LABEL, "Write [primaryButton] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_HOVER_SCROLL_STATE: {
            bool state = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetHoverScrollState(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_HOVER_SCROLL_STATE: {
            bool state;
            ErrCode errCode = GetHoverScrollState(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(state ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [state] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_VISIBLE: {
            bool visible = data.ReadInt32() == 1 ? true : false;
            int32_t priority = data.ReadInt32();
            ErrCode errCode = SetPointerVisible(visible, priority);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_VISIBLE: {
            bool visible;
            ErrCode errCode = IsPointerVisible(visible);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(visible ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [visible] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_MARK_PROCESSED: {
            int32_t eventType = data.ReadInt32();
            int32_t eventId = data.ReadInt32();
            ErrCode errCode = MarkProcessed(eventType, eventId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_COLOR: {
            int32_t color = data.ReadInt32();
            ErrCode errCode = SetPointerColor(color);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_COLOR: {
            int32_t color;
            ErrCode errCode = GetPointerColor(color);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(color)) {
                    HiLog::Error(LABEL, "Write [color] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ENABLE_COMBINE_KEY: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableCombineKey(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SPEED: {
            int32_t speed = data.ReadInt32();
            ErrCode errCode = SetPointerSpeed(speed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SPEED: {
            int32_t speed;
            ErrCode errCode = GetPointerSpeed(speed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(speed)) {
                    HiLog::Error(LABEL, "Write [speed] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_STYLE: {
            int32_t windowId = data.ReadInt32();
            std::unique_ptr<PointerStyle> pointerStyle(data.ReadParcelable<PointerStyle>());
            if (!pointerStyle) {
                HiLog::Error(LABEL, "Read [PointerStyle] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPointerStyle(windowId, *pointerStyle);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_POINTER_STYLE: {
            int32_t windowId = data.ReadInt32();
            std::unique_ptr<PointerStyle> pointerStyle(data.ReadParcelable<PointerStyle>());
            if (!pointerStyle) {
                HiLog::Error(LABEL, "Read [PointerStyle] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> token = data.ReadRemoteObject();
            if (!token) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetUIExtensionPointerStyle(windowId, *pointerStyle, token);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_STYLE: {
            int32_t windowId = data.ReadInt32();
            PointerStyle pointerStyle;
            ErrCode errCode = GetPointerStyle(windowId, pointerStyle);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&pointerStyle)) {
                    HiLog::Error(LABEL, "Write [pointerStyle] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_U_I_EXTENSION_POINTER_STYLE: {
            int32_t windowId = data.ReadInt32();
            PointerStyle pointerStyle;
            sptr<IRemoteObject> token = data.ReadRemoteObject();
            if (!token) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = GetUIExtensionPointerStyle(windowId, pointerStyle, token);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&pointerStyle)) {
                    HiLog::Error(LABEL, "Write [pointerStyle] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUPPORT_KEYS: {
            int32_t deviceId = data.ReadInt32();
            std::vector<int32_t> keys;
            int32_t keysSize = data.ReadInt32();
            if (keysSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < keysSize; ++i1) {
                int32_t value1 = data.ReadInt32();
                keys.push_back(value1);
            }
            std::vector<bool> keystroke;
            ErrCode errCode = SupportKeys(deviceId, keys, keystroke);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (keystroke.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(keystroke.size());
                for (auto it2 = keystroke.begin(); it2 != keystroke.end(); ++it2) {
                    if (!reply.WriteInt32((*it2) ? 1 : 0)) {
                        HiLog::Error(LABEL, "Write [(*it2)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE_IDS: {
            std::vector<int32_t> ids;
            ErrCode errCode = GetDeviceIds(ids);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (ids.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(ids.size());
                for (auto it3 = ids.begin(); it3 != ids.end(); ++it3) {
                    if (!reply.WriteInt32((*it3))) {
                        HiLog::Error(LABEL, "Write [(*it3)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE: {
            int32_t deviceId = data.ReadInt32();
            InputDevice inputDevice;
            ErrCode errCode = GetDevice(deviceId, inputDevice);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&inputDevice)) {
                    HiLog::Error(LABEL, "Write [inputDevice] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REGISTER_DEV_LISTENER: {
            ErrCode errCode = RegisterDevListener();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNREGISTER_DEV_LISTENER: {
            ErrCode errCode = UnregisterDevListener();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_TYPE: {
            int32_t deviceId = data.ReadInt32();
            int32_t keyboardType;
            ErrCode errCode = GetKeyboardType(deviceId, keyboardType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(keyboardType)) {
                    HiLog::Error(LABEL, "Write [keyboardType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_DELAY: {
            int32_t delay = data.ReadInt32();
            ErrCode errCode = SetKeyboardRepeatDelay(delay);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_RATE: {
            int32_t rate = data.ReadInt32();
            ErrCode errCode = SetKeyboardRepeatRate(rate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_DELAY: {
            int32_t delay;
            ErrCode errCode = GetKeyboardRepeatDelay(delay);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(delay)) {
                    HiLog::Error(LABEL, "Write [delay] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_RATE: {
            int32_t rate;
            ErrCode errCode = GetKeyboardRepeatRate(rate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(rate)) {
                    HiLog::Error(LABEL, "Write [rate] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_HANDLER: {
            int32_t handlerType = data.ReadInt32();
            uint32_t eventType = data.ReadUint32();
            int32_t priority = data.ReadInt32();
            uint32_t deviceTags = data.ReadUint32();
            std::vector<int32_t> actionsType;
            int32_t actionsTypeSize = data.ReadInt32();
            if (actionsTypeSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i4 = 0; i4 < actionsTypeSize; ++i4) {
                int32_t value4 = data.ReadInt32();
                actionsType.push_back(value4);
            }
            ErrCode errCode = AddInputHandler(handlerType, eventType, priority, deviceTags, actionsType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_HANDLER: {
            int32_t handlerType = data.ReadInt32();
            uint32_t eventType = data.ReadUint32();
            int32_t priority = data.ReadInt32();
            uint32_t deviceTags = data.ReadUint32();
            std::vector<int32_t> actionsType;
            int32_t actionsTypeSize = data.ReadInt32();
            if (actionsTypeSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i5 = 0; i5 < actionsTypeSize; ++i5) {
                int32_t value5 = data.ReadInt32();
                actionsType.push_back(value5);
            }
            ErrCode errCode = RemoveInputHandler(handlerType, eventType, priority, deviceTags, actionsType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_PRE_INPUT_HANDLER: {
            int32_t handlerId = data.ReadInt32();
            uint32_t eventType = data.ReadUint32();
            std::vector<int32_t> keys;
            int32_t keysSize = data.ReadInt32();
            if (keysSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i6 = 0; i6 < keysSize; ++i6) {
                int32_t value6 = data.ReadInt32();
                keys.push_back(value6);
            }
            ErrCode errCode = AddPreInputHandler(handlerId, eventType, keys);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_PRE_INPUT_HANDLER: {
            int32_t handlerId = data.ReadInt32();
            ErrCode errCode = RemovePreInputHandler(handlerId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_GESTURE_MONITOR: {
            int32_t handlerType = data.ReadInt32();
            uint32_t eventType = data.ReadUint32();
            uint32_t gestureType = data.ReadUint32();
            int32_t fingers = data.ReadInt32();
            ErrCode errCode = AddGestureMonitor(handlerType, eventType, gestureType, fingers);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_GESTURE_MONITOR: {
            int32_t handlerType = data.ReadInt32();
            uint32_t eventType = data.ReadUint32();
            uint32_t gestureType = data.ReadUint32();
            int32_t fingers = data.ReadInt32();
            ErrCode errCode = RemoveGestureMonitor(handlerType, eventType, gestureType, fingers);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_MARK_EVENT_CONSUMED: {
            int32_t eventId = data.ReadInt32();
            ErrCode errCode = MarkEventConsumed(eventId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_MOVE_MOUSE_EVENT: {
            int32_t offsetX = data.ReadInt32();
            int32_t offsetY = data.ReadInt32();
            ErrCode errCode = MoveMouseEvent(offsetX, offsetY);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_INJECT_KEY_EVENT: {
            std::unique_ptr<KeyEvent> keyEvent(data.ReadParcelable<KeyEvent>());
            if (!keyEvent) {
                HiLog::Error(LABEL, "Read [KeyEvent] failed!");
                return ERR_INVALID_DATA;
            }

            bool isNativeInject = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = InjectKeyEvent(*keyEvent, isNativeInject);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            std::unique_ptr<KeyOption> keyOption(data.ReadParcelable<KeyOption>());
            if (!keyOption) {
                HiLog::Error(LABEL, "Read [KeyOption] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SubscribeKeyEvent(subscribeId, *keyOption);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribeKeyEvent(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_HOTKEY: {
            int32_t subscribeId = data.ReadInt32();
            std::unique_ptr<KeyOption> keyOption(data.ReadParcelable<KeyOption>());
            if (!keyOption) {
                HiLog::Error(LABEL, "Read [KeyOption] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SubscribeHotkey(subscribeId, *keyOption);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_HOTKEY: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribeHotkey(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_MONITOR: {
            std::unique_ptr<KeyMonitorOption> keyOption(data.ReadParcelable<KeyMonitorOption>());
            if (!keyOption) {
                HiLog::Error(LABEL, "Read [KeyMonitorOption] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SubscribeKeyMonitor(*keyOption);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_MONITOR: {
            std::unique_ptr<KeyMonitorOption> keyOption(data.ReadParcelable<KeyMonitorOption>());
            if (!keyOption) {
                HiLog::Error(LABEL, "Read [KeyMonitorOption] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UnsubscribeKeyMonitor(*keyOption);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_SWITCH_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            int32_t switchType = data.ReadInt32();
            ErrCode errCode = SubscribeSwitchEvent(subscribeId, switchType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_SWITCH_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribeSwitchEvent(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_TABLET_PROXIMITY: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = SubscribeTabletProximity(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBETABLET_PROXIMITY: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribetabletProximity(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_LONG_PRESS_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            std::unique_ptr<LongPressRequest> longPressRequest(data.ReadParcelable<LongPressRequest>());
            if (!longPressRequest) {
                HiLog::Error(LABEL, "Read [LongPressRequest] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SubscribeLongPressEvent(subscribeId, *longPressRequest);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_LONG_PRESS_EVENT: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribeLongPressEvent(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_INJECT_POINTER_EVENT: {
            std::unique_ptr<PointerEvent> pointerEvent(data.ReadParcelable<PointerEvent>());
            if (!pointerEvent) {
                HiLog::Error(LABEL, "Read [PointerEvent] failed!");
                return ERR_INVALID_DATA;
            }

            bool isNativeInject = data.ReadInt32() == 1 ? true : false;
            int32_t useCoordinate = data.ReadInt32();
            ErrCode errCode = InjectPointerEvent(*pointerEvent, isNativeInject, useCoordinate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_INJECT_TOUCH_PAD_EVENT: {
            std::unique_ptr<PointerEvent> pointerEvent(data.ReadParcelable<PointerEvent>());
            if (!pointerEvent) {
                HiLog::Error(LABEL, "Read [PointerEvent] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<TouchpadCDG> touchpadCDG(data.ReadParcelable<TouchpadCDG>());
            if (!touchpadCDG) {
                HiLog::Error(LABEL, "Read [TouchpadCDG] failed!");
                return ERR_INVALID_DATA;
            }

            bool isNativeInject = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = InjectTouchPadEvent(*pointerEvent, *touchpadCDG, isNativeInject);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_CONTROLLER_INJECT
        case IMultimodalInputConnectIpcCode::COMMAND_CREATE_TOUCH_CONTROLLER: {
            ErrCode errCode = CreateTouchController();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_CREATE_MOUSE_CONTROLLER: {
            ErrCode errCode = CreateMouseController();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_CREATE_KEYBOARD_CONTROLLER: {
            ErrCode errCode = CreateKeyboardController();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_ANR_OBSERVER: {
            ErrCode errCode = SetAnrObserver();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_DISPLAY_BIND_INFO: {
            std::vector<DisplayBindInfo> infos;
            ErrCode errCode = GetDisplayBindInfo(infos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (infos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(infos.size());
                for (auto it7 = infos.begin(); it7 != infos.end(); ++it7) {
                    if (!reply.WriteParcelable(&(*it7))) {
                        HiLog::Error(LABEL, "Write [(*it7)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOVE_EVENT_FILTERS: {
            bool flag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMoveEventFilters(flag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_CURRENT_USER: {
            int32_t userId = data.ReadInt32();
            ErrCode errCode = SetCurrentUser(userId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadThreeFingersTapSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadThreeFingersTapSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_VIRTUAL_INPUT_DEVICE: {
            std::unique_ptr<InputDevice> device(data.ReadParcelable<InputDevice>());
            if (!device) {
                HiLog::Error(LABEL, "Read [InputDevice] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t deviceId;
            ErrCode errCode = AddVirtualInputDevice(*device, deviceId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(deviceId)) {
                    HiLog::Error(LABEL, "Write [deviceId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_VIRTUAL_INPUT_DEVICE: {
            int32_t deviceId = data.ReadInt32();
            ErrCode errCode = RemoveVirtualInputDevice(deviceId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ENABLE_HARDWARE_CURSOR_STATS: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableHardwareCursorStats(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_HARDWARE_CURSOR_STATS: {
            uint32_t frameCount;
            uint32_t vsyncCount;
            ErrCode errCode = GetHardwareCursorStats(frameCount, vsyncCount);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(frameCount)) {
                    HiLog::Error(LABEL, "Write [frameCount] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(vsyncCount)) {
                    HiLog::Error(LABEL, "Write [vsyncCount] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_MMI_SUBSCRIBED_EVENTS: {
            MmiEventMap mmiEventMap;
            ErrCode errCode = GetAllMmiSubscribedEvents(mmiEventMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&mmiEventMap)) {
                    HiLog::Error(LABEL, "Write [mmiEventMap] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_DISPLAY_BIND: {
            int32_t deviceId = data.ReadInt32();
            int32_t displayId = data.ReadInt32();
            std::string msg;
            ErrCode errCode = SetDisplayBind(deviceId, displayId, msg);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(msg))) {
                    HiLog::Error(LABEL, "Write [msg] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_FUNCTION_KEY_STATE: {
            int32_t funckey = data.ReadInt32();
            bool state;
            ErrCode errCode = GetFunctionKeyState(funckey, state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(state ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [state] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_FUNCTION_KEY_STATE: {
            int32_t funcKey = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetFunctionKeyState(funcKey, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_LOCATION: {
            int32_t x = data.ReadInt32();
            int32_t y = data.ReadInt32();
            int32_t displayId = data.ReadInt32();
            ErrCode errCode = SetPointerLocation(x, y, displayId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_LOCATION: {
            int32_t displayId;
            double displayX;
            double displayY;
            ErrCode errCode = GetPointerLocation(displayId, displayX, displayY);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(displayId)) {
                    HiLog::Error(LABEL, "Write [displayId] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteDouble(displayX)) {
                    HiLog::Error(LABEL, "Write [displayX] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteDouble(displayY)) {
                    HiLog::Error(LABEL, "Write [displayY] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_CLEAR_WINDOW_POINTER_STYLE: {
            int32_t pid = data.ReadInt32();
            int32_t windowId = data.ReadInt32();
            ErrCode errCode = ClearWindowPointerStyle(pid, windowId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_CAPTURE_MODE: {
            int32_t windowId = data.ReadInt32();
            bool isCaptureMode = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMouseCaptureMode(windowId, isCaptureMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_WINDOW_PID: {
            int32_t windowId = data.ReadInt32();
            int32_t windowPid;
            ErrCode errCode = GetWindowPid(windowId, windowPid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(windowPid)) {
                    HiLog::Error(LABEL, "Write [windowPid] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_APPEND_EXTRA_DATA: {
            std::unique_ptr<ExtraData> extraData(data.ReadParcelable<ExtraData>());
            if (!extraData) {
                HiLog::Error(LABEL, "Read [ExtraData] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AppendExtraData(*extraData);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_DEVICE: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableInputDevice(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_DOWN_DURATION: {
            std::string businessId = Str16ToStr8(data.ReadString16());
            int32_t delay = data.ReadInt32();
            ErrCode errCode = SetKeyDownDuration(businessId, delay);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_SWITCH: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadScrollSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_SWITCH: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadScrollSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_DIRECTION: {
            bool state = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadScrollDirection(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_DIRECTION: {
            bool state;
            ErrCode errCode = GetTouchpadScrollDirection(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(state ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [state] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_TAP_SWITCH: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadTapSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_TAP_SWITCH: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadTapSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_POINTER_SPEED: {
            int32_t speed = data.ReadInt32();
            ErrCode errCode = SetTouchpadPointerSpeed(speed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_POINTER_SPEED: {
            int32_t speed;
            ErrCode errCode = GetTouchpadPointerSpeed(speed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(speed)) {
                    HiLog::Error(LABEL, "Write [speed] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_C_D_G: {
            TouchpadCDG touchpadCDG;
            ErrCode errCode = GetTouchpadCDG(touchpadCDG);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&touchpadCDG)) {
                    HiLog::Error(LABEL, "Write [touchpadCDG] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_PINCH_SWITCH: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadPinchSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_PINCH_SWITCH: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadPinchSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SWIPE_SWITCH: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadSwipeSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SWIPE_SWITCH: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadSwipeSwitch(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_RIGHT_CLICK_TYPE: {
            int32_t type = data.ReadInt32();
            ErrCode errCode = SetTouchpadRightClickType(type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_RIGHT_CLICK_TYPE: {
            int32_t type;
            ErrCode errCode = GetTouchpadRightClickType(type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(type)) {
                    HiLog::Error(LABEL, "Write [type] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_ROTATE_SWITCH: {
            bool rotateSwitch = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadRotateSwitch(rotateSwitch);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_ROTATE_SWITCH: {
            bool rotateSwitch;
            ErrCode errCode = GetTouchpadRotateSwitch(rotateSwitch);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(rotateSwitch ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [rotateSwitch] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE: {
            bool switchFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetTouchpadDoubleTapAndDragState(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE: {
            bool switchFlag;
            ErrCode errCode = GetTouchpadDoubleTapAndDragState(switchFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(switchFlag ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [switchFlag] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_SHIELD_STATUS: {
            int32_t shieldMode = data.ReadInt32();
            bool isShield = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetShieldStatus(shieldMode, isShield);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_SHIELD_STATUS: {
            int32_t shieldMode = data.ReadInt32();
            bool isShield;
            ErrCode errCode = GetShieldStatus(shieldMode, isShield);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isShield ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isShield] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_KEY_STATE: {
            std::vector<int32_t> pressedKeys;
            std::unordered_map<int32_t, int32_t> specialKeysState;
            ErrCode errCode = GetKeyState(pressedKeys, specialKeysState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (pressedKeys.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(pressedKeys.size());
                for (auto it8 = pressedKeys.begin(); it8 != pressedKeys.end(); ++it8) {
                    if (!reply.WriteInt32((*it8))) {
                        HiLog::Error(LABEL, "Write [(*it8)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
                if (specialKeysState.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The map size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(specialKeysState.size());
                for (auto it9 = specialKeysState.begin(); it9 != specialKeysState.end(); ++it9) {
                    if (!reply.WriteInt32((it9->first))) {
                        HiLog::Error(LABEL, "Write [(it9->first)] failed!");
                        return ERR_INVALID_DATA;
                    }
                    if (!reply.WriteInt32((it9->second))) {
                        HiLog::Error(LABEL, "Write [(it9->second)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_AUTHORIZE: {
            bool isAuthorize = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Authorize(isAuthorize);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_CANCEL_INJECTION: {
            ErrCode errCode = CancelInjection();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REQUEST_INJECTION: {
            int32_t status;
            int32_t reqId;
            ErrCode errCode = RequestInjection(status, reqId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status)) {
                    HiLog::Error(LABEL, "Write [status] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(reqId)) {
                    HiLog::Error(LABEL, "Write [reqId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_QUERY_AUTHORIZED_STATUS: {
            int32_t status;
            ErrCode errCode = QueryAuthorizedStatus(status);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status)) {
                    HiLog::Error(LABEL, "Write [status] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_HAS_IR_EMITTER: {
            bool hasIrEmitter;
            ErrCode errCode = HasIrEmitter(hasIrEmitter);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(hasIrEmitter ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [hasIrEmitter] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_INFRARED_FREQUENCIES: {
            std::vector<InfraredFrequency> requencys;
            ErrCode errCode = GetInfraredFrequencies(requencys);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (requencys.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(requencys.size());
                for (auto it10 = requencys.begin(); it10 != requencys.end(); ++it10) {
                    if (!reply.WriteParcelable(&(*it10))) {
                        HiLog::Error(LABEL, "Write [(*it10)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_TRANSMIT_INFRARED: {
            int64_t number = data.ReadInt64();
            std::vector<int64_t> pattern;
            int32_t patternSize = data.ReadInt32();
            if (patternSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i11 = 0; i11 < patternSize; ++i11) {
                int64_t value11 = data.ReadInt64();
                pattern.push_back(value11);
            }
            ErrCode errCode = TransmitInfrared(number, pattern);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_VKEYBOARD
        case IMultimodalInputConnectIpcCode::COMMAND_CREATE_V_KEYBOARD_DEVICE: {
            sptr<IRemoteObject> vkeyboardDevice;
            ErrCode errCode = CreateVKeyboardDevice(vkeyboardDevice);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(vkeyboardDevice)) {
                    HiLog::Error(LABEL, "Write [vkeyboardDevice] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_SET_PIXEL_MAP_DATA: {
            int32_t infoId = data.ReadInt32();
            std::unique_ptr<CursorPixelMap> pixelMap(data.ReadParcelable<CursorPixelMap>());
            if (!pixelMap) {
                HiLog::Error(LABEL, "Read [CursorPixelMap] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPixelMapData(infoId, *pixelMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_ROWS: {
            int32_t rows = data.ReadInt32();
            ErrCode errCode = SetTouchpadScrollRows(rows);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_ROWS: {
            int32_t rows;
            ErrCode errCode = GetTouchpadScrollRows(rows);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(rows)) {
                    HiLog::Error(LABEL, "Write [rows] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_DIRECTION: {
            bool state = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMouseScrollDirection(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_DIRECTION: {
            bool state;
            ErrCode errCode = GetMouseScrollDirection(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(state ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [state] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_CLIENT_INFO: {
            int32_t pid = data.ReadInt32();
            uint64_t readThreadId = data.ReadUint64();
            ErrCode errCode = SetClientInfo(pid, readThreadId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_INTERVAL_SINCE_LAST_INPUT: {
            int64_t timeInterval;
            ErrCode errCode = GetIntervalSinceLastInput(timeInterval);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt64(timeInterval)) {
                    HiLog::Error(LABEL, "Write [timeInterval] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_MAGICCURSOR
        case IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SNAPSHOT: {
            CursorPixelMap pixelMap;
            ErrCode errCode = GetPointerSnapshot(pixelMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&pixelMap)) {
                    HiLog::Error(LABEL, "Write [pixelMap] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_TRANSFER_BINDER_CLIENT_SRV: {
            sptr<IRemoteObject> binderClientObject = data.ReadRemoteObject();
            if (!binderClientObject) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = TransferBinderClientSrv(binderClientObject);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SKIP_POINTER_LAYER: {
            bool isSkip = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SkipPointerLayer(isSkip);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_ANCO
        case IMultimodalInputConnectIpcCode::COMMAND_ANCO_ADD_CHANNEL: {
            sptr<IAncoChannel> channel = iface_cast<IAncoChannel>(data.ReadRemoteObject());
            if (channel == nullptr) {
                HiLog::Error(LABEL, "Read [channel] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AncoAddChannel(channel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
#ifdef OHOS_BUILD_ENABLE_ANCO
        case IMultimodalInputConnectIpcCode::COMMAND_ANCO_REMOVE_CHANNEL: {
            sptr<IAncoChannel> channel = iface_cast<IAncoChannel>(data.ReadRemoteObject());
            if (channel == nullptr) {
                HiLog::Error(LABEL, "Read [channel] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AncoRemoveChannel(channel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
#ifdef OHOS_BUILD_ENABLE_ANCO
        case IMultimodalInputConnectIpcCode::COMMAND_CHECK_KNUCKLE_EVENT: {
            float pointX = data.ReadFloat();
            float pointY = data.ReadFloat();
            bool isKnuckleType;
            ErrCode errCode = CheckKnuckleEvent(pointX, pointY, isKnuckleType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isKnuckleType ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isKnuckleType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_SYSTEM_HOTKEYS: {
            std::vector<KeyOption> keyOptions;
            ErrCode errCode = GetAllSystemHotkeys(keyOptions);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (keyOptions.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(keyOptions.size());
                for (auto it12 = keyOptions.begin(); it12 != keyOptions.end(); ++it12) {
                    if (!reply.WriteParcelable(&(*it12))) {
                        HiLog::Error(LABEL, "Write [(*it12)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_INPUT_DEVICE_ENABLED: {
            int32_t deviceId = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            int32_t index = data.ReadInt32();
            ErrCode errCode = SetInputDeviceEnabled(deviceId, enable, index);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_DISABLE_INPUT_EVENT_DISPATCH: {
            bool disabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = DisableInputEventDispatch(disabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_EXTENSION: {
            std::string uuid = Str16ToStr8(data.ReadString16());
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableInputExtension(uuid, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SHIFT_APP_POINTER_EVENT: {
            std::unique_ptr<ShiftWindowParam> param(data.ReadParcelable<ShiftWindowParam>());
            if (!param) {
                HiLog::Error(LABEL, "Read [ShiftWindowParam] failed!");
                return ERR_INVALID_DATA;
            }

            bool autoGenDown = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ShiftAppPointerEvent(*param, autoGenDown);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MULTI_WINDOW_SCREEN_ID: {
            uint64_t screenId = data.ReadUint64();
            uint64_t displayNodeScreenId = data.ReadUint64();
            ErrCode errCode = SetMultiWindowScreenId(screenId, displayNodeScreenId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_QUERY_SWITCH_STATUS: {
            int32_t switchType = data.ReadInt32();
            int32_t status;
            ErrCode errCode = QuerySwitchStatus(switchType, status);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status)) {
                    HiLog::Error(LABEL, "Write [status] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_KNUCKLE_SWITCH: {
            bool isKnuckleSwitch = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetKnuckleSwitch(isKnuckleSwitch);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_KNUCKLE_SWITCH: {
            bool isKnuckleSwitch;
            ErrCode errCode = GetKnuckleSwitch(isKnuckleSwitch);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isKnuckleSwitch ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isKnuckleSwitch] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_LAUNCH_AI_SCREEN_ABILITY: {
            ErrCode errCode = LaunchAiScreenAbility();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_MAX_MULTI_TOUCH_POINT_NUM: {
            int32_t pointNum;
            ErrCode errCode = GetMaxMultiTouchPointNum(pointNum);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(pointNum)) {
                    HiLog::Error(LABEL, "Write [pointNum] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_INPUT_ACTIVE: {
            int32_t subscribeId = data.ReadInt32();
            int64_t interval = data.ReadInt64();
            ErrCode errCode = SubscribeInputActive(subscribeId, interval);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_INPUT_ACTIVE: {
            int32_t subscribeId = data.ReadInt32();
            ErrCode errCode = UnsubscribeInputActive(subscribeId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ACCELERATE_MOTION_SWITCH: {
            int32_t deviceId = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMouseAccelerateMotionSwitch(deviceId, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SWITCH_SCREEN_CAPTURE_PERMISSION: {
            uint32_t permissionType = data.ReadUint32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SwitchScreenCapturePermission(permissionType, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_CLEAR_MOUSE_HIDE_FLAG: {
            int32_t eventId = data.ReadInt32();
            ErrCode errCode = ClearMouseHideFlag(eventId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_QUERY_POINTER_RECORD: {
            int32_t count = data.ReadInt32();
            std::vector<std::shared_ptr<PointerEvent>> pointerList;
            ErrCode errCode = QueryPointerRecord(count, pointerList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (pointerList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(pointerList.size());
                for (auto it13 = pointerList.begin(); it13 != pointerList.end(); ++it13) {
                    if (!reply.WriteParcelable((*it13).get())) {
                        HiLog::Error(LABEL, "Write [(*it13)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_KEY_EVENT_HOOK: {
            int32_t hookId;
            ErrCode errCode = AddKeyEventHook(hookId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(hookId)) {
                    HiLog::Error(LABEL, "Write [hookId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_KEY_EVENT_HOOK: {
            int32_t hookId = data.ReadInt32();
            ErrCode errCode = RemoveKeyEventHook(hookId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER: {
            int32_t eventId = data.ReadInt32();
            ErrCode errCode = DispatchToNextHandler(eventId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_EXTERNAL_OBJECT: {
            std::string pluginName = Str16ToStr8(data.ReadString16());
            sptr<IRemoteObject> pluginRemoteStub;
            ErrCode errCode = GetExternalObject(pluginName, pluginRemoteStub);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(pluginRemoteStub)) {
                    HiLog::Error(LABEL, "Write [pluginRemoteStub] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_HOOK: {
            uint32_t hookEventType = data.ReadUint32();
            ErrCode errCode = AddInputEventHook(hookEventType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_HOOK: {
            uint32_t hookEventType = data.ReadUint32();
            ErrCode errCode = RemoveInputEventHook(hookEventType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_KEYEVENT: {
            std::unique_ptr<KeyEvent> keyEvent(data.ReadParcelable<KeyEvent>());
            if (!keyEvent) {
                HiLog::Error(LABEL, "Read [KeyEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = DispatchToNextHandler(*keyEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_POINTEREVENT: {
            std::unique_ptr<PointerEvent> pointerEvent(data.ReadParcelable<PointerEvent>());
            if (!pointerEvent) {
                HiLog::Error(LABEL, "Read [PointerEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = DispatchToNextHandler(*pointerEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_STATUS_RECORD: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            int32_t timeout = data.ReadInt32();
            ErrCode errCode = SetKeyStatusRecord(enable, timeout);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_CURRENT_CURSOR_INFO: {
            bool visible;
            PointerStyle pointerStyle;
            ErrCode errCode = GetCurrentCursorInfo(visible, pointerStyle);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(visible ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [visible] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteParcelable(&pointerStyle)) {
                    HiLog::Error(LABEL, "Write [pointerStyle] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_GET_USER_DEFINED_CURSOR_PIXEL_MAP: {
            std::shared_ptr<PixelMap> pixelMap;
            ErrCode errCode = GetUserDefinedCursorPixelMap(pixelMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(pixelMap.get())) {
                    HiLog::Error(LABEL, "Write [pixelMap] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_INIT: {
            bool status;
            ErrCode errCode = IsPointerInit(status);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [status] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#ifdef OHOS_BUILD_ENABLE_ANCO_GAME_EVENT_MAPPING
        case IMultimodalInputConnectIpcCode::COMMAND_CONTROL_MOUSE_EVENT_TO_ANCO: {
            int32_t windowId = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ControlMouseEventToAnco(windowId, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
#endif
        case IMultimodalInputConnectIpcCode::COMMAND_DELIVER_NONCE: {
            std::string nonce = Str16ToStr8(data.ReadString16());
            ErrCode errCode = DeliverNonce(nonce);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_REDISPATCH_INPUT_EVENT: {
            std::unique_ptr<PointerEvent> pointerEvent(data.ReadParcelable<PointerEvent>());
            if (!pointerEvent) {
                HiLog::Error(LABEL, "Read [PointerEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RedispatchInputEvent(*pointerEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMultimodalInputConnectIpcCode::COMMAND_UPDATE_U_I_EXTENSION_INFO: {
            std::vector<UIExtensionInfo> uiExtensionInfos;
            int32_t uiExtensionInfosSize = data.ReadInt32();
            if (uiExtensionInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i14 = 0; i14 < uiExtensionInfosSize; ++i14) {
                std::unique_ptr<UIExtensionInfo> value14(data.ReadParcelable<UIExtensionInfo>());
                if (!value14) {
                    HiLog::Error(LABEL, "Read [UIExtensionInfo] failed!");
                    return ERR_INVALID_DATA;
                }

                uiExtensionInfos.push_back(*value14);
            }
            ErrCode errCode = UpdateUIExtensionInfo(uiExtensionInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace MMI
} // namespace OHOS
