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

#include "input_data_channel_stub.h"

namespace OHOS {
namespace MiscServices {

int32_t InputDataChannelStub::OnRemoteRequest(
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
    switch (static_cast<IInputDataChannelIpcCode>(code)) {
        case IInputDataChannelIpcCode::COMMAND_INSERT_TEXT: {
            std::string text = Str16ToStr8(data.ReadString16());
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = InsertText(text, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_DELETE_FORWARD: {
            int32_t length = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = DeleteForward(length, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_DELETE_BACKWARD: {
            int32_t length = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = DeleteBackward(length, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_TEXT_BEFORE_CURSOR: {
            int32_t number = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = GetTextBeforeCursor(number, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_TEXT_AFTER_CURSOR: {
            int32_t number = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = GetTextAfterCursor(number, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_TEXT_CONFIG: {
            TextTotalConfigInner textConfiginner;
            ErrCode errCode = GetTextConfig(textConfiginner);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&textConfiginner)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SEND_KEYBOARD_STATUS: {
            int32_t status = data.ReadInt32();
            ErrCode errCode = SendKeyboardStatus(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SEND_FUNCTION_KEY: {
            int32_t funcKey = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SendFunctionKey(funcKey, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_MOVE_CURSOR: {
            int32_t keyCode = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = MoveCursor(keyCode, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_ENTER_KEY_TYPE: {
            int32_t keyType;
            ErrCode errCode = GetEnterKeyType(keyType);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(keyType)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_INPUT_PATTERN: {
            int32_t inputPattern;
            ErrCode errCode = GetInputPattern(inputPattern);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(inputPattern)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SELECT_BY_RANGE: {
            int32_t start = data.ReadInt32();
            int32_t end = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SelectByRange(start, end, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SELECT_BY_MOVEMENT: {
            int32_t direction = data.ReadInt32();
            int32_t cursorMoveSkip = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SelectByMovement(direction, cursorMoveSkip, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_HANDLE_EXTEND_ACTION: {
            int32_t action = data.ReadInt32();
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = HandleExtendAction(action, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_GET_TEXT_INDEX_AT_CURSOR: {
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = GetTextIndexAtCursor(msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_NOTIFY_PANEL_STATUS_INFO: {
            std::unique_ptr<PanelStatusInfoInner> info(data.ReadParcelable<PanelStatusInfoInner>());
            if (!info) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifyPanelStatusInfo(*info);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_NOTIFY_KEYBOARD_HEIGHT: {
            uint32_t height = data.ReadUint32();
            ErrCode errCode = NotifyKeyboardHeight(height);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SEND_PRIVATE_COMMAND: {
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
        case IInputDataChannelIpcCode::COMMAND_SET_PREVIEW_TEXT: {
            std::string text = Str16ToStr8(data.ReadString16());
            std::unique_ptr<RangeInner> rangeInner(data.ReadParcelable<RangeInner>());
            if (!rangeInner) {
                return ERR_INVALID_DATA;
            }

            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPreviewText(text, *rangeInner, msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_FINISH_TEXT_PREVIEW: {
            uint64_t msgId = data.ReadUint64();
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = FinishTextPreview(msgId, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputDataChannelIpcCode::COMMAND_SEND_MESSAGE: {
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
        case IInputDataChannelIpcCode::COMMAND_HANDLE_KEY_EVENT_RESULT: {
            uint64_t cbId = data.ReadUint64();
            bool consumeResult = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = HandleKeyEventResult(cbId, consumeResult);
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
