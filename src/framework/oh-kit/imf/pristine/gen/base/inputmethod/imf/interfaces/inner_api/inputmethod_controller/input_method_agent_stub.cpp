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

#include "input_method_agent_stub.h"

namespace OHOS {
namespace MiscServices {

int32_t InputMethodAgentStub::OnRemoteRequest(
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
    switch (static_cast<IInputMethodAgentIpcCode>(code)) {
        case IInputMethodAgentIpcCode::COMMAND_DISPATCH_KEY_EVENT: {
            std::unique_ptr<KeyEventValue> keyEvent(data.ReadParcelable<KeyEventValue>());
            if (!keyEvent) {
                return ERR_INVALID_DATA;
            }

            uint64_t cbId = data.ReadUint64();
            sptr<IRemoteObject> channelObject = data.ReadRemoteObject();
            if (!channelObject) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = DispatchKeyEvent(*keyEvent, cbId, channelObject);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_ON_CURSOR_UPDATE: {
            int32_t positionX = data.ReadInt32();
            int32_t positionY = data.ReadInt32();
            int32_t height = data.ReadInt32();
            ErrCode errCode = OnCursorUpdate(positionX, positionY, height);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_ON_SELECTION_CHANGE: {
            std::string text = Str16ToStr8(data.ReadString16());
            int32_t oldBegin = data.ReadInt32();
            int32_t oldEnd = data.ReadInt32();
            int32_t newBegin = data.ReadInt32();
            int32_t newEnd = data.ReadInt32();
            ErrCode errCode = OnSelectionChange(text, oldBegin, oldEnd, newBegin, newEnd);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_SET_CALLING_WINDOW: {
            uint32_t windowId = data.ReadUint32();
            ErrCode errCode = SetCallingWindow(windowId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_ON_ATTRIBUTE_CHANGE: {
            std::unique_ptr<InputAttributeInner> attributeInner(data.ReadParcelable<InputAttributeInner>());
            if (!attributeInner) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAttributeChange(*attributeInner);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_SEND_PRIVATE_COMMAND: {
            std::unique_ptr<Value> value(data.ReadParcelable<Value>());
            if (!value) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SendPrivateCommand(*value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_SEND_MESSAGE: {
            std::unique_ptr<ArrayBuffer> arraybuffer(data.ReadParcelable<ArrayBuffer>());
            if (!arraybuffer) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SendMessage(*arraybuffer);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_DISCARD_TYPING_TEXT: {
            ErrCode errCode = DiscardTypingText();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_RESPONSE_DATA_CHANNEL: {
            uint64_t msgId = data.ReadUint64();
            int32_t code = data.ReadInt32();
            std::unique_ptr<ResponseDataInner> msg(data.ReadParcelable<ResponseDataInner>());
            if (!msg) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = ResponseDataChannel(msgId, code, *msg);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodAgentIpcCode::COMMAND_ON_FUNCTION_KEY: {
            int32_t funcKey = data.ReadInt32();
            ErrCode errCode = OnFunctionKey(funcKey);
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
