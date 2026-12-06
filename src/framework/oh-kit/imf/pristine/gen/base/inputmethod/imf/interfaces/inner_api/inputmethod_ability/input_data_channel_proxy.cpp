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

#include "input_data_channel_proxy.h"

namespace OHOS {
namespace MiscServices {

ErrCode InputDataChannelProxy::InsertText(
    const std::string& text,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(text))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_INSERT_TEXT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::DeleteForward(
    int32_t length,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(length)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_DELETE_FORWARD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::DeleteBackward(
    int32_t length,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(length)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_DELETE_BACKWARD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetTextBeforeCursor(
    int32_t number,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(number)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_TEXT_BEFORE_CURSOR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetTextAfterCursor(
    int32_t number,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(number)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_TEXT_AFTER_CURSOR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetTextConfig(
    TextTotalConfigInner& textConfiginner)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_TEXT_CONFIG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<TextTotalConfigInner> textConfiginnerInfo(reply.ReadParcelable<TextTotalConfigInner>());
    if (textConfiginnerInfo != nullptr) {
        textConfiginner = *textConfiginnerInfo;
    }

    return ERR_OK;
}

ErrCode InputDataChannelProxy::SendKeyboardStatus(
    int32_t status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(status)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SEND_KEYBOARD_STATUS), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::SendFunctionKey(
    int32_t funcKey,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(funcKey)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SEND_FUNCTION_KEY), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::MoveCursor(
    int32_t keyCode,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(keyCode)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_MOVE_CURSOR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetEnterKeyType(
    int32_t& keyType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_ENTER_KEY_TYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    keyType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetInputPattern(
    int32_t& inputPattern)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_INPUT_PATTERN), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    inputPattern = reply.ReadInt32();
    return ERR_OK;
}

ErrCode InputDataChannelProxy::SelectByRange(
    int32_t start,
    int32_t end,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(start)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(end)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SELECT_BY_RANGE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::SelectByMovement(
    int32_t direction,
    int32_t cursorMoveSkip,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(direction)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(cursorMoveSkip)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SELECT_BY_MOVEMENT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::HandleExtendAction(
    int32_t action,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(action)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_HANDLE_EXTEND_ACTION), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::GetTextIndexAtCursor(
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_GET_TEXT_INDEX_AT_CURSOR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::NotifyPanelStatusInfo(
    const PanelStatusInfoInner& info)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&info)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_NOTIFY_PANEL_STATUS_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::NotifyKeyboardHeight(
    uint32_t height)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(height)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_NOTIFY_KEYBOARD_HEIGHT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::SendPrivateCommand(
    const Value& value)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&value)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SEND_PRIVATE_COMMAND), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputDataChannelProxy::SetPreviewText(
    const std::string& text,
    const RangeInner& rangeInner,
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(text))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&rangeInner)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SET_PREVIEW_TEXT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::FinishTextPreview(
    uint64_t msgId,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(msgId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_FINISH_TEXT_PREVIEW), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputDataChannelProxy::SendMessage(
    const ArrayBuffer& arraybuffer)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&arraybuffer)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_SEND_MESSAGE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputDataChannelProxy::HandleKeyEventResult(
    uint64_t cbId,
    bool consumeResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(cbId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(consumeResult ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputDataChannelIpcCode::COMMAND_HANDLE_KEY_EVENT_RESULT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}
} // namespace MiscServices
} // namespace OHOS
