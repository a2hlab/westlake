/*
 * Copyright (c) 2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#include "input_method_core_stub.h"

namespace OHOS {
namespace MiscServices {

int32_t InputMethodCoreStub::OnRemoteRequest(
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
    switch (static_cast<IInputMethodCoreIpcCode>(code)) {
        case IInputMethodCoreIpcCode::COMMAND_START_INPUT: {
            std::unique_ptr<InputClientInfoInner> clientInfoInner(data.ReadParcelable<InputClientInfoInner>());
            if (!clientInfoInner) {
                return ERR_INVALID_DATA;
            }

            bool isBindFromClient = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = StartInput(*clientInfoInner, isBindFromClient);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_STOP_INPUT: {
            sptr<IRemoteObject> channel = data.ReadRemoteObject();
            if (!channel) {
                return ERR_INVALID_DATA;
            }

            uint32_t sessionId = data.ReadUint32();
            int32_t clientSessionId = data.ReadInt32();
            ErrCode errCode = StopInput(channel, sessionId, clientSessionId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_SHOW_KEYBOARD: {
            int32_t requestKeyboardReason = data.ReadInt32();
            ErrCode errCode = ShowKeyboard(requestKeyboardReason);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_HIDE_KEYBOARD: {
            ErrCode errCode = HideKeyboard();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_INIT_INPUT_CONTROL_CHANNEL: {
            sptr<IInputControlChannel> inputControlChannel = iface_cast<IInputControlChannel>(data.ReadRemoteObject());
            if (inputControlChannel == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = InitInputControlChannel(inputControlChannel);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_STOP_INPUT_SERVICE: {
            bool isTerminateIme = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = StopInputService(isTerminateIme);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_SET_SUBTYPE: {
            std::unique_ptr<SubProperty> property(data.ReadParcelable<SubProperty>());
            if (!property) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetSubtype(*property);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_IS_ENABLE: {
            bool resultValue;
            uint64_t displayId = data.ReadUint64();
            ErrCode errCode = IsEnable(resultValue, displayId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_IS_PANEL_SHOWN: {
            std::unique_ptr<PanelInfo> panelInfo(data.ReadParcelable<PanelInfo>());
            if (!panelInfo) {
                return ERR_INVALID_DATA;
            }

            bool isShown;
            ErrCode errCode = IsPanelShown(*panelInfo, isShown);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isShown ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_SECURITY_CHANGE: {
            int32_t security = data.ReadInt32();
            ErrCode errCode = OnSecurityChange(security);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_CONNECT_SYSTEM_CMD: {
            sptr<IRemoteObject> channel = data.ReadRemoteObject();
            if (!channel) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnConnectSystemCmd(channel);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_CLIENT_INACTIVE: {
            sptr<IRemoteObject> channel = data.ReadRemoteObject();
            if (!channel) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnClientInactive(channel);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_SET_INPUT_TYPE: {
            int32_t inputType = data.ReadInt32();
            uint64_t displayId = data.ReadUint64();
            ErrCode errCode = OnSetInputType(inputType, displayId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_CALLING_DISPLAY_ID_CHANGED: {
            uint64_t editorDisplayId = data.ReadUint64();
            uint64_t keyboardDisplayId = data.ReadUint64();
            ErrCode errCode = OnCallingDisplayIdChanged(editorDisplayId, keyboardDisplayId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_CALLING_WINDOW_ID_CHANGED: {
            uint32_t rawEditorWindowId = data.ReadUint32();
            std::unique_ptr<FocusedInfo> focusedInfo(data.ReadParcelable<FocusedInfo>());
            if (!focusedInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnCallingWindowIdChanged(rawEditorWindowId, *focusedInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_GET_SOFT_KEYBOARD_INFO: {
            BoundImeInfo imeInfo;
            ErrCode errCode = GetSoftKeyboardInfo(imeInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&imeInfo)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_ON_SEND_PRIVATE_DATA: {
            std::unique_ptr<Value> value(data.ReadParcelable<Value>());
            if (!value) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnSendPrivateData(*value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodCoreIpcCode::COMMAND_NOTIFY_PREEMPTION: {
            ErrCode errCode = NotifyPreemption();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace MiscServices
} // namespace OHOS
