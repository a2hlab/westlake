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

#include "input_client_proxy.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

ErrCode InputClientProxy::OnInputReady(
    const sptr<IRemoteObject>& agent,
    const BindImeInfo& imeInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }
    if (BindImeInfoBlockMarshalling(data, imeInfo) != ERR_NONE) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_INPUT_READY), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::OnInputStop(
    bool isStopInactiveClient,
    const sptr<IRemoteObject>& object,
    bool isSendKeyboardStatus)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isStopInactiveClient ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isSendKeyboardStatus ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_INPUT_STOP), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputClientProxy::OnInputStopAsync(
    bool isStopInactiveClient,
    bool isSendKeyboardStatus)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isStopInactiveClient ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isSendKeyboardStatus ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_INPUT_STOP_ASYNC), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputClientProxy::OnSwitchInput(
    const Property& property,
    const SubProperty& subProperty,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&property)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&subProperty)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_SWITCH_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::OnPanelStatusChange(
    uint32_t status,
    const ImeWindowInfo& info)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(status)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&info)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_PANEL_STATUS_CHANGE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::NotifyInputStart(
    const InputStartInfo& inputStartInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inputStartInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_NOTIFY_INPUT_START), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::NotifyInputStop(
    const InputStopInfo& inputStopInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inputStopInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_NOTIFY_INPUT_STOP), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::NotifySoftKeyBoardInfoChanged(
    int32_t userId,
    const BoundImeInfo& oldImeInfo,
    const BoundImeInfo& newImeInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&oldImeInfo)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&newImeInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputClientProxy::DeactivateClient()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_DEACTIVATE_CLIENT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputClientProxy::OnImeMirrorStop(
    const sptr<IRemoteObject>& object)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_ON_IME_MIRROR_STOP), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputClientProxy::GetCurrentCursorInfo(
    CursorInfoInner& cursorInfo)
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
        static_cast<uint32_t>(IInputClientIpcCode::COMMAND_GET_CURRENT_CURSOR_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<CursorInfoInner> cursorInfoInfo(reply.ReadParcelable<CursorInfoInner>());
    if (cursorInfoInfo != nullptr) {
        cursorInfo = *cursorInfoInfo;
    }

    return ERR_OK;
}
} // namespace MiscServices
} // namespace OHOS
