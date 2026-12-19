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

#include "multimodal_input_connect_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace MMI {

ErrCode MultimodalInputConnectProxy::AllocSocketFd(
    const std::string& programName,
    int32_t moduleType,
    int& socketFd,
    int32_t& tokenType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(programName))) {
        HiLog::Error(LABEL, "Write [programName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(moduleType)) {
        HiLog::Error(LABEL, "Write [moduleType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ALLOC_SOCKET_FD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ALLOC_SOCKET_FD));
        return errCode;
    }

    socketFd = reply.ReadFileDescriptor();
    tokenType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddInputEventFilter(
    const sptr<IEventFilter>& filter,
    int32_t filterId,
    int32_t priority,
    uint32_t deviceTags)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (filter == nullptr) {
        HiLog::Error(LABEL, "filter is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(filter->AsObject())) {
        HiLog::Error(LABEL, "Write [filter] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(filterId)) {
        HiLog::Error(LABEL, "Write [filterId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priority)) {
        HiLog::Error(LABEL, "Write [priority] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(deviceTags)) {
        HiLog::Error(LABEL, "Write [deviceTags] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_FILTER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_FILTER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::NotifyNapOnline()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_NOTIFY_NAP_ONLINE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_NOTIFY_NAP_ONLINE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveInputEventObserver()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_OBSERVER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_OBSERVER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveInputEventFilter(
    int32_t filterId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(filterId)) {
        HiLog::Error(LABEL, "Write [filterId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_FILTER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_FILTER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseScrollRows(
    int32_t rows)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(rows)) {
        HiLog::Error(LABEL, "Write [rows] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_ROWS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_ROWS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetMouseScrollRows(
    int32_t& rows)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_ROWS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_ROWS));
        return errCode;
    }

    rows = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetCustomCursorPixelMap(
    int32_t windowId,
    int32_t focusX,
    int32_t focusY,
    const CursorPixelMap& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(focusX)) {
        HiLog::Error(LABEL, "Write [focusX] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(focusY)) {
        HiLog::Error(LABEL, "Write [focusY] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&pixelMap)) {
        HiLog::Error(LABEL, "Write [pixelMap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR_PIXEL_MAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR_PIXEL_MAP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetCustomCursor(
    int32_t windowId,
    const CustomCursorParcel& curParcel,
    const CursorOptionsParcel& cOptionParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&curParcel)) {
        HiLog::Error(LABEL, "Write [curParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&cOptionParcel)) {
        HiLog::Error(LABEL, "Write [cOptionParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CUSTOM_CURSOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetUIExtensionCustomCursor(
    int32_t windowId,
    const CustomCursorParcel& curParcel,
    const CursorOptionsParcel& cOptionParcel,
    const sptr<IRemoteObject>& token)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&curParcel)) {
        HiLog::Error(LABEL, "Write [curParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&cOptionParcel)) {
        HiLog::Error(LABEL, "Write [cOptionParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(token)) {
        HiLog::Error(LABEL, "Write [token] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_CUSTOM_CURSOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_CUSTOM_CURSOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseIcon(
    int32_t windowId,
    const CursorPixelMap& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&pixelMap)) {
        HiLog::Error(LABEL, "Write [pixelMap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ICON), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ICON));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerSize(
    int32_t size)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(size)) {
        HiLog::Error(LABEL, "Write [size] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SIZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SIZE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetNapStatus(
    int32_t pid,
    int32_t uid,
    const std::string& bundleName,
    int32_t napStatus)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        HiLog::Error(LABEL, "Write [bundleName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(napStatus)) {
        HiLog::Error(LABEL, "Write [napStatus] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_NAP_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_NAP_STATUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetPointerSize(
    int32_t& size)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SIZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SIZE));
        return errCode;
    }

    size = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetCursorSurfaceId(
    uint64_t& surfaceId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_CURSOR_SURFACE_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_CURSOR_SURFACE_ID));
        return errCode;
    }

    surfaceId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseHotSpot(
    int32_t pid,
    int32_t windowId,
    int32_t hotSpotX,
    int32_t hotSpotY)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(hotSpotX)) {
        HiLog::Error(LABEL, "Write [hotSpotX] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(hotSpotY)) {
        HiLog::Error(LABEL, "Write [hotSpotY] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_HOT_SPOT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_HOT_SPOT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMousePrimaryButton(
    int32_t primaryButton)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(primaryButton)) {
        HiLog::Error(LABEL, "Write [primaryButton] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_PRIMARY_BUTTON), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_PRIMARY_BUTTON));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetMousePrimaryButton(
    int32_t& primaryButton)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_PRIMARY_BUTTON), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_PRIMARY_BUTTON));
        return errCode;
    }

    primaryButton = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetHoverScrollState(
    bool state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(state ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_HOVER_SCROLL_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_HOVER_SCROLL_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetHoverScrollState(
    bool& state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_HOVER_SCROLL_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_HOVER_SCROLL_STATE));
        return errCode;
    }

    state = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerVisible(
    bool visible,
    int32_t priority)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(visible ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [visible] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priority)) {
        HiLog::Error(LABEL, "Write [priority] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_VISIBLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_VISIBLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::IsPointerVisible(
    bool& visible)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_VISIBLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_VISIBLE));
        return errCode;
    }

    visible = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::MarkProcessed(
    int32_t eventType,
    int32_t eventId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(eventId)) {
        HiLog::Error(LABEL, "Write [eventId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MARK_PROCESSED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MARK_PROCESSED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerColor(
    int32_t color)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(color)) {
        HiLog::Error(LABEL, "Write [color] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_COLOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_COLOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetPointerColor(
    int32_t& color)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_COLOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_COLOR));
        return errCode;
    }

    color = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::EnableCombineKey(
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_COMBINE_KEY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_COMBINE_KEY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerSpeed(
    int32_t speed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(speed)) {
        HiLog::Error(LABEL, "Write [speed] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SPEED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_SPEED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetPointerSpeed(
    int32_t& speed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SPEED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SPEED));
        return errCode;
    }

    speed = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerStyle(
    int32_t windowId,
    const PointerStyle& pointerStyle)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&pointerStyle)) {
        HiLog::Error(LABEL, "Write [pointerStyle] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_STYLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_STYLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetUIExtensionPointerStyle(
    int32_t windowId,
    const PointerStyle& pointerStyle,
    const sptr<IRemoteObject>& token)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&pointerStyle)) {
        HiLog::Error(LABEL, "Write [pointerStyle] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(token)) {
        HiLog::Error(LABEL, "Write [token] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_POINTER_STYLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_U_I_EXTENSION_POINTER_STYLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetPointerStyle(
    int32_t windowId,
    PointerStyle& pointerStyle)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_STYLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_STYLE));
        return errCode;
    }

    std::unique_ptr<PointerStyle> pointerStyleInfo(reply.ReadParcelable<PointerStyle>());
    if (pointerStyleInfo != nullptr) {
        pointerStyle = *pointerStyleInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetUIExtensionPointerStyle(
    int32_t windowId,
    PointerStyle& pointerStyle,
    const sptr<IRemoteObject>& token)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(token)) {
        HiLog::Error(LABEL, "Write [token] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_U_I_EXTENSION_POINTER_STYLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_U_I_EXTENSION_POINTER_STYLE));
        return errCode;
    }

    std::unique_ptr<PointerStyle> pointerStyleInfo(reply.ReadParcelable<PointerStyle>());
    if (pointerStyleInfo != nullptr) {
        pointerStyle = *pointerStyleInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SupportKeys(
    int32_t deviceId,
    const std::vector<int32_t>& keys,
    std::vector<bool>& keystroke)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }
    if (keys.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(keys.size());
    for (auto it1 = keys.begin(); it1 != keys.end(); ++it1) {
        if (!data.WriteInt32((*it1))) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUPPORT_KEYS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUPPORT_KEYS));
        return errCode;
    }

    int32_t keystrokeSize = reply.ReadInt32();
    if (keystrokeSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < keystrokeSize; ++i2) {
        bool value2 = reply.ReadInt32() == 1 ? true : false;
        keystroke.push_back(value2);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetDeviceIds(
    std::vector<int32_t>& ids)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE_IDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE_IDS));
        return errCode;
    }

    int32_t idsSize = reply.ReadInt32();
    if (idsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i3 = 0; i3 < idsSize; ++i3) {
        int32_t value3 = reply.ReadInt32();
        ids.push_back(value3);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetDevice(
    int32_t deviceId,
    InputDevice& inputDevice)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DEVICE));
        return errCode;
    }

    std::unique_ptr<InputDevice> inputDeviceInfo(reply.ReadParcelable<InputDevice>());
    if (inputDeviceInfo != nullptr) {
        inputDevice = *inputDeviceInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RegisterDevListener()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REGISTER_DEV_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REGISTER_DEV_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnregisterDevListener()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNREGISTER_DEV_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNREGISTER_DEV_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetKeyboardType(
    int32_t deviceId,
    int32_t& keyboardType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_TYPE));
        return errCode;
    }

    keyboardType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetKeyboardRepeatDelay(
    int32_t delay)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(delay)) {
        HiLog::Error(LABEL, "Write [delay] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_DELAY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_DELAY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetKeyboardRepeatRate(
    int32_t rate)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(rate)) {
        HiLog::Error(LABEL, "Write [rate] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_RATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEYBOARD_REPEAT_RATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetKeyboardRepeatDelay(
    int32_t& delay)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_DELAY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_DELAY));
        return errCode;
    }

    delay = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetKeyboardRepeatRate(
    int32_t& rate)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_RATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEYBOARD_REPEAT_RATE));
        return errCode;
    }

    rate = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddInputHandler(
    int32_t handlerType,
    uint32_t eventType,
    int32_t priority,
    uint32_t deviceTags,
    const std::vector<int32_t>& actionsType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerType)) {
        HiLog::Error(LABEL, "Write [handlerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priority)) {
        HiLog::Error(LABEL, "Write [priority] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(deviceTags)) {
        HiLog::Error(LABEL, "Write [deviceTags] failed!");
        return ERR_INVALID_DATA;
    }
    if (actionsType.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(actionsType.size());
    for (auto it4 = actionsType.begin(); it4 != actionsType.end(); ++it4) {
        if (!data.WriteInt32((*it4))) {
            HiLog::Error(LABEL, "Write [(*it4)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_HANDLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_HANDLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveInputHandler(
    int32_t handlerType,
    uint32_t eventType,
    int32_t priority,
    uint32_t deviceTags,
    const std::vector<int32_t>& actionsType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerType)) {
        HiLog::Error(LABEL, "Write [handlerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priority)) {
        HiLog::Error(LABEL, "Write [priority] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(deviceTags)) {
        HiLog::Error(LABEL, "Write [deviceTags] failed!");
        return ERR_INVALID_DATA;
    }
    if (actionsType.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(actionsType.size());
    for (auto it5 = actionsType.begin(); it5 != actionsType.end(); ++it5) {
        if (!data.WriteInt32((*it5))) {
            HiLog::Error(LABEL, "Write [(*it5)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_HANDLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_HANDLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddPreInputHandler(
    int32_t handlerId,
    uint32_t eventType,
    const std::vector<int32_t>& keys)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerId)) {
        HiLog::Error(LABEL, "Write [handlerId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (keys.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(keys.size());
    for (auto it6 = keys.begin(); it6 != keys.end(); ++it6) {
        if (!data.WriteInt32((*it6))) {
            HiLog::Error(LABEL, "Write [(*it6)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_PRE_INPUT_HANDLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_PRE_INPUT_HANDLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemovePreInputHandler(
    int32_t handlerId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerId)) {
        HiLog::Error(LABEL, "Write [handlerId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_PRE_INPUT_HANDLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_PRE_INPUT_HANDLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddGestureMonitor(
    int32_t handlerType,
    uint32_t eventType,
    uint32_t gestureType,
    int32_t fingers)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerType)) {
        HiLog::Error(LABEL, "Write [handlerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(gestureType)) {
        HiLog::Error(LABEL, "Write [gestureType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(fingers)) {
        HiLog::Error(LABEL, "Write [fingers] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_GESTURE_MONITOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_GESTURE_MONITOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveGestureMonitor(
    int32_t handlerType,
    uint32_t eventType,
    uint32_t gestureType,
    int32_t fingers)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(handlerType)) {
        HiLog::Error(LABEL, "Write [handlerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(gestureType)) {
        HiLog::Error(LABEL, "Write [gestureType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(fingers)) {
        HiLog::Error(LABEL, "Write [fingers] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_GESTURE_MONITOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_GESTURE_MONITOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::MarkEventConsumed(
    int32_t eventId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(eventId)) {
        HiLog::Error(LABEL, "Write [eventId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MARK_EVENT_CONSUMED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MARK_EVENT_CONSUMED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::MoveMouseEvent(
    int32_t offsetX,
    int32_t offsetY)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(offsetX)) {
        HiLog::Error(LABEL, "Write [offsetX] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(offsetY)) {
        HiLog::Error(LABEL, "Write [offsetY] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MOVE_MOUSE_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_MOVE_MOUSE_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::InjectKeyEvent(
    const KeyEvent& keyEvent,
    bool isNativeInject)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&keyEvent)) {
        HiLog::Error(LABEL, "Write [keyEvent] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isNativeInject ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isNativeInject] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_KEY_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_KEY_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SubscribeKeyEvent(
    int32_t subscribeId,
    const KeyOption& keyOption)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&keyOption)) {
        HiLog::Error(LABEL, "Write [keyOption] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribeKeyEvent(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SubscribeHotkey(
    int32_t subscribeId,
    const KeyOption& keyOption)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&keyOption)) {
        HiLog::Error(LABEL, "Write [keyOption] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_HOTKEY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_HOTKEY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribeHotkey(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_HOTKEY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_HOTKEY));
        return errCode;
    }

    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
ErrCode MultimodalInputConnectProxy::SubscribeKeyMonitor(
    const KeyMonitorOption& keyOption)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&keyOption)) {
        HiLog::Error(LABEL, "Write [keyOption] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_MONITOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_KEY_MONITOR));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef OHOS_BUILD_ENABLE_KEY_PRESSED_HANDLER
ErrCode MultimodalInputConnectProxy::UnsubscribeKeyMonitor(
    const KeyMonitorOption& keyOption)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&keyOption)) {
        HiLog::Error(LABEL, "Write [keyOption] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_MONITOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_KEY_MONITOR));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::SubscribeSwitchEvent(
    int32_t subscribeId,
    int32_t switchType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(switchType)) {
        HiLog::Error(LABEL, "Write [switchType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_SWITCH_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_SWITCH_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribeSwitchEvent(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_SWITCH_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_SWITCH_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SubscribeTabletProximity(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_TABLET_PROXIMITY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_TABLET_PROXIMITY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribetabletProximity(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBETABLET_PROXIMITY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBETABLET_PROXIMITY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SubscribeLongPressEvent(
    int32_t subscribeId,
    const LongPressRequest& longPressRequest)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&longPressRequest)) {
        HiLog::Error(LABEL, "Write [longPressRequest] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_LONG_PRESS_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_LONG_PRESS_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribeLongPressEvent(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_LONG_PRESS_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_LONG_PRESS_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::InjectPointerEvent(
    const PointerEvent& pointerEvent,
    bool isNativeInject,
    int32_t useCoordinate)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&pointerEvent)) {
        HiLog::Error(LABEL, "Write [pointerEvent] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isNativeInject ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isNativeInject] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(useCoordinate)) {
        HiLog::Error(LABEL, "Write [useCoordinate] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_POINTER_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_POINTER_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::InjectTouchPadEvent(
    const PointerEvent& pointerEvent,
    const TouchpadCDG& touchpadCDG,
    bool isNativeInject)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&pointerEvent)) {
        HiLog::Error(LABEL, "Write [pointerEvent] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&touchpadCDG)) {
        HiLog::Error(LABEL, "Write [touchpadCDG] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isNativeInject ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isNativeInject] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_TOUCH_PAD_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_INJECT_TOUCH_PAD_EVENT));
        return errCode;
    }

    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_CONTROLLER_INJECT
ErrCode MultimodalInputConnectProxy::CreateTouchController()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_TOUCH_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_TOUCH_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::CreateMouseController()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_MOUSE_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_MOUSE_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::CreateKeyboardController()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_KEYBOARD_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_KEYBOARD_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetAnrObserver()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_ANR_OBSERVER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_ANR_OBSERVER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetDisplayBindInfo(
    std::vector<DisplayBindInfo>& infos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DISPLAY_BIND_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_DISPLAY_BIND_INFO));
        return errCode;
    }

    int32_t infosSize = reply.ReadInt32();
    if (infosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i7 = 0; i7 < infosSize; ++i7) {
        std::unique_ptr<DisplayBindInfo> value7(reply.ReadParcelable<DisplayBindInfo>());
        if (!value7) {
            HiLog::Error(LABEL, "Read [DisplayBindInfo] failed!");
            return ERR_INVALID_DATA;
        }

        infos.push_back(*value7);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMoveEventFilters(
    bool flag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(flag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [flag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOVE_EVENT_FILTERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOVE_EVENT_FILTERS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetCurrentUser(
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CURRENT_USER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CURRENT_USER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadThreeFingersTapSwitch(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadThreeFingersTapSwitch(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_THREE_FINGERS_TAP_SWITCH));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddVirtualInputDevice(
    const InputDevice& device,
    int32_t& deviceId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&device)) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_VIRTUAL_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_VIRTUAL_INPUT_DEVICE));
        return errCode;
    }

    deviceId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveVirtualInputDevice(
    int32_t deviceId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_VIRTUAL_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_VIRTUAL_INPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::EnableHardwareCursorStats(
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_HARDWARE_CURSOR_STATS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_HARDWARE_CURSOR_STATS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetHardwareCursorStats(
    uint32_t& frameCount,
    uint32_t& vsyncCount)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_HARDWARE_CURSOR_STATS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_HARDWARE_CURSOR_STATS));
        return errCode;
    }

    frameCount = reply.ReadUint32();
    vsyncCount = reply.ReadUint32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetAllMmiSubscribedEvents(
    MmiEventMap& mmiEventMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_MMI_SUBSCRIBED_EVENTS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_MMI_SUBSCRIBED_EVENTS));
        return errCode;
    }

    std::unique_ptr<MmiEventMap> mmiEventMapInfo(reply.ReadParcelable<MmiEventMap>());
    if (mmiEventMapInfo != nullptr) {
        mmiEventMap = *mmiEventMapInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetDisplayBind(
    int32_t deviceId,
    int32_t displayId,
    std::string& msg)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_DISPLAY_BIND), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_DISPLAY_BIND));
        return errCode;
    }

    msg = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetFunctionKeyState(
    int32_t funckey,
    bool& state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(funckey)) {
        HiLog::Error(LABEL, "Write [funckey] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_FUNCTION_KEY_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_FUNCTION_KEY_STATE));
        return errCode;
    }

    state = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetFunctionKeyState(
    int32_t funcKey,
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(funcKey)) {
        HiLog::Error(LABEL, "Write [funcKey] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_FUNCTION_KEY_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_FUNCTION_KEY_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetPointerLocation(
    int32_t x,
    int32_t y,
    int32_t displayId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(x)) {
        HiLog::Error(LABEL, "Write [x] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(y)) {
        HiLog::Error(LABEL, "Write [y] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_LOCATION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_POINTER_LOCATION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetPointerLocation(
    int32_t& displayId,
    double& displayX,
    double& displayY)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_LOCATION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_LOCATION));
        return errCode;
    }

    displayId = reply.ReadInt32();
    displayX = reply.ReadDouble();
    displayY = reply.ReadDouble();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::ClearWindowPointerStyle(
    int32_t pid,
    int32_t windowId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CLEAR_WINDOW_POINTER_STYLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CLEAR_WINDOW_POINTER_STYLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseCaptureMode(
    int32_t windowId,
    bool isCaptureMode)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isCaptureMode ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isCaptureMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_CAPTURE_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_CAPTURE_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetWindowPid(
    int32_t windowId,
    int32_t& windowPid)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_WINDOW_PID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_WINDOW_PID));
        return errCode;
    }

    windowPid = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AppendExtraData(
    const ExtraData& extraData)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&extraData)) {
        HiLog::Error(LABEL, "Write [extraData] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_APPEND_EXTRA_DATA), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_APPEND_EXTRA_DATA));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::EnableInputDevice(
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetKeyDownDuration(
    const std::string& businessId,
    int32_t delay)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(businessId))) {
        HiLog::Error(LABEL, "Write [businessId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(delay)) {
        HiLog::Error(LABEL, "Write [delay] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_DOWN_DURATION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_DOWN_DURATION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadScrollSwitch(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadScrollSwitch(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_SWITCH));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadScrollDirection(
    bool state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(state ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_DIRECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_DIRECTION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadScrollDirection(
    bool& state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_DIRECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_DIRECTION));
        return errCode;
    }

    state = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadTapSwitch(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_TAP_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_TAP_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadTapSwitch(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_TAP_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_TAP_SWITCH));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadPointerSpeed(
    int32_t speed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(speed)) {
        HiLog::Error(LABEL, "Write [speed] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_POINTER_SPEED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_POINTER_SPEED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadPointerSpeed(
    int32_t& speed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_POINTER_SPEED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_POINTER_SPEED));
        return errCode;
    }

    speed = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadCDG(
    TouchpadCDG& touchpadCDG)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_C_D_G), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_C_D_G));
        return errCode;
    }

    std::unique_ptr<TouchpadCDG> touchpadCDGInfo(reply.ReadParcelable<TouchpadCDG>());
    if (touchpadCDGInfo != nullptr) {
        touchpadCDG = *touchpadCDGInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadPinchSwitch(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_PINCH_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_PINCH_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadPinchSwitch(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_PINCH_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_PINCH_SWITCH));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadSwipeSwitch(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SWIPE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SWIPE_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadSwipeSwitch(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SWIPE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SWIPE_SWITCH));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadRightClickType(
    int32_t type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_RIGHT_CLICK_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_RIGHT_CLICK_TYPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadRightClickType(
    int32_t& type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_RIGHT_CLICK_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_RIGHT_CLICK_TYPE));
        return errCode;
    }

    type = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadRotateSwitch(
    bool rotateSwitch)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(rotateSwitch ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [rotateSwitch] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_ROTATE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_ROTATE_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadRotateSwitch(
    bool& rotateSwitch)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_ROTATE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_ROTATE_SWITCH));
        return errCode;
    }

    rotateSwitch = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadDoubleTapAndDragState(
    bool switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [switchFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadDoubleTapAndDragState(
    bool& switchFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_DOUBLE_TAP_AND_DRAG_STATE));
        return errCode;
    }

    switchFlag = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetShieldStatus(
    int32_t shieldMode,
    bool isShield)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(shieldMode)) {
        HiLog::Error(LABEL, "Write [shieldMode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isShield ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isShield] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_SHIELD_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_SHIELD_STATUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetShieldStatus(
    int32_t shieldMode,
    bool& isShield)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(shieldMode)) {
        HiLog::Error(LABEL, "Write [shieldMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_SHIELD_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_SHIELD_STATUS));
        return errCode;
    }

    isShield = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetKeyState(
    std::vector<int32_t>& pressedKeys,
    std::unordered_map<int32_t, int32_t>& specialKeysState)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEY_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KEY_STATE));
        return errCode;
    }

    int32_t pressedKeysSize = reply.ReadInt32();
    if (pressedKeysSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i8 = 0; i8 < pressedKeysSize; ++i8) {
        int32_t value8 = reply.ReadInt32();
        pressedKeys.push_back(value8);
    }
    int32_t specialKeysStateSize = reply.ReadInt32();
    if (specialKeysStateSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        HiLog::Error(LABEL, "The map size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i9 = 0; i9 < specialKeysStateSize; ++i9) {
        int32_t key9 = reply.ReadInt32();
        int32_t value9 = reply.ReadInt32();
        specialKeysState[key9] = value9;
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::Authorize(
    bool isAuthorize)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isAuthorize ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isAuthorize] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_AUTHORIZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_AUTHORIZE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::CancelInjection()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CANCEL_INJECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CANCEL_INJECTION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RequestInjection(
    int32_t& status,
    int32_t& reqId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REQUEST_INJECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REQUEST_INJECTION));
        return errCode;
    }

    status = reply.ReadInt32();
    reqId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::QueryAuthorizedStatus(
    int32_t& status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_AUTHORIZED_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_AUTHORIZED_STATUS));
        return errCode;
    }

    status = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::HasIrEmitter(
    bool& hasIrEmitter)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_HAS_IR_EMITTER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_HAS_IR_EMITTER));
        return errCode;
    }

    hasIrEmitter = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetInfraredFrequencies(
    std::vector<InfraredFrequency>& requencys)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_INFRARED_FREQUENCIES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_INFRARED_FREQUENCIES));
        return errCode;
    }

    int32_t requencysSize = reply.ReadInt32();
    if (requencysSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i10 = 0; i10 < requencysSize; ++i10) {
        std::unique_ptr<InfraredFrequency> value10(reply.ReadParcelable<InfraredFrequency>());
        if (!value10) {
            HiLog::Error(LABEL, "Read [InfraredFrequency] failed!");
            return ERR_INVALID_DATA;
        }

        requencys.push_back(*value10);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::TransmitInfrared(
    int64_t number,
    const std::vector<int64_t>& pattern)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(number)) {
        HiLog::Error(LABEL, "Write [number] failed!");
        return ERR_INVALID_DATA;
    }
    if (pattern.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(pattern.size());
    for (auto it11 = pattern.begin(); it11 != pattern.end(); ++it11) {
        if (!data.WriteInt64((*it11))) {
            HiLog::Error(LABEL, "Write [(*it11)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_TRANSMIT_INFRARED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_TRANSMIT_INFRARED));
        return errCode;
    }

    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_VKEYBOARD
ErrCode MultimodalInputConnectProxy::CreateVKeyboardDevice(
    sptr<IRemoteObject>& vkeyboardDevice)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_V_KEYBOARD_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CREATE_V_KEYBOARD_DEVICE));
        return errCode;
    }

    vkeyboardDevice = reply.ReadRemoteObject();

    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::SetPixelMapData(
    int32_t infoId,
    const CursorPixelMap& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(infoId)) {
        HiLog::Error(LABEL, "Write [infoId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&pixelMap)) {
        HiLog::Error(LABEL, "Write [pixelMap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_PIXEL_MAP_DATA), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_PIXEL_MAP_DATA));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetTouchpadScrollRows(
    int32_t rows)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(rows)) {
        HiLog::Error(LABEL, "Write [rows] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_ROWS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_TOUCHPAD_SCROLL_ROWS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetTouchpadScrollRows(
    int32_t& rows)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_ROWS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_TOUCHPAD_SCROLL_ROWS));
        return errCode;
    }

    rows = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseScrollDirection(
    bool state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(state ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_DIRECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_SCROLL_DIRECTION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetMouseScrollDirection(
    bool& state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_DIRECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MOUSE_SCROLL_DIRECTION));
        return errCode;
    }

    state = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetClientInfo(
    int32_t pid,
    uint64_t readThreadId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(readThreadId)) {
        HiLog::Error(LABEL, "Write [readThreadId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CLIENT_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_CLIENT_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetIntervalSinceLastInput(
    int64_t& timeInterval)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_INTERVAL_SINCE_LAST_INPUT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_INTERVAL_SINCE_LAST_INPUT));
        return errCode;
    }

    timeInterval = reply.ReadInt64();
    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_MAGICCURSOR
ErrCode MultimodalInputConnectProxy::GetPointerSnapshot(
    CursorPixelMap& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SNAPSHOT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_POINTER_SNAPSHOT));
        return errCode;
    }

    std::unique_ptr<CursorPixelMap> pixelMapInfo(reply.ReadParcelable<CursorPixelMap>());
    if (pixelMapInfo != nullptr) {
        pixelMap = *pixelMapInfo;
    }

    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::TransferBinderClientSrv(
    const sptr<IRemoteObject>& binderClientObject)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(binderClientObject)) {
        HiLog::Error(LABEL, "Write [binderClientObject] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_TRANSFER_BINDER_CLIENT_SRV), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_TRANSFER_BINDER_CLIENT_SRV));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SkipPointerLayer(
    bool isSkip)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isSkip ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSkip] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SKIP_POINTER_LAYER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SKIP_POINTER_LAYER));
        return errCode;
    }

    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_ANCO
ErrCode MultimodalInputConnectProxy::AncoAddChannel(
    const sptr<IAncoChannel>& channel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (channel == nullptr) {
        HiLog::Error(LABEL, "channel is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(channel->AsObject())) {
        HiLog::Error(LABEL, "Write [channel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ANCO_ADD_CHANNEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ANCO_ADD_CHANNEL));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
ErrCode MultimodalInputConnectProxy::AncoRemoveChannel(
    const sptr<IAncoChannel>& channel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (channel == nullptr) {
        HiLog::Error(LABEL, "channel is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(channel->AsObject())) {
        HiLog::Error(LABEL, "Write [channel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ANCO_REMOVE_CHANNEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ANCO_REMOVE_CHANNEL));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef OHOS_BUILD_ENABLE_ANCO
ErrCode MultimodalInputConnectProxy::CheckKnuckleEvent(
    float pointX,
    float pointY,
    bool& isKnuckleType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteFloat(pointX)) {
        HiLog::Error(LABEL, "Write [pointX] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteFloat(pointY)) {
        HiLog::Error(LABEL, "Write [pointY] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CHECK_KNUCKLE_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CHECK_KNUCKLE_EVENT));
        return errCode;
    }

    isKnuckleType = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::GetAllSystemHotkeys(
    std::vector<KeyOption>& keyOptions)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_SYSTEM_HOTKEYS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_ALL_SYSTEM_HOTKEYS));
        return errCode;
    }

    int32_t keyOptionsSize = reply.ReadInt32();
    if (keyOptionsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i12 = 0; i12 < keyOptionsSize; ++i12) {
        std::unique_ptr<KeyOption> value12(reply.ReadParcelable<KeyOption>());
        if (!value12) {
            HiLog::Error(LABEL, "Read [KeyOption] failed!");
            return ERR_INVALID_DATA;
        }

        keyOptions.push_back(*value12);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetInputDeviceEnabled(
    int32_t deviceId,
    bool enable,
    int32_t index)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(index)) {
        HiLog::Error(LABEL, "Write [index] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_INPUT_DEVICE_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_INPUT_DEVICE_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::DisableInputEventDispatch(
    bool disabled)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(disabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [disabled] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISABLE_INPUT_EVENT_DISPATCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISABLE_INPUT_EVENT_DISPATCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::EnableInputExtension(
    const std::string& uuid,
    bool enabled)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(uuid))) {
        HiLog::Error(LABEL, "Write [uuid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enabled] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_EXTENSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ENABLE_INPUT_EXTENSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::ShiftAppPointerEvent(
    const ShiftWindowParam& param,
    bool autoGenDown)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&param)) {
        HiLog::Error(LABEL, "Write [param] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(autoGenDown ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [autoGenDown] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SHIFT_APP_POINTER_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SHIFT_APP_POINTER_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMultiWindowScreenId(
    uint64_t screenId,
    uint64_t displayNodeScreenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(screenId)) {
        HiLog::Error(LABEL, "Write [screenId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(displayNodeScreenId)) {
        HiLog::Error(LABEL, "Write [displayNodeScreenId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MULTI_WINDOW_SCREEN_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MULTI_WINDOW_SCREEN_ID));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::QuerySwitchStatus(
    int32_t switchType,
    int32_t& status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(switchType)) {
        HiLog::Error(LABEL, "Write [switchType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_SWITCH_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_SWITCH_STATUS));
        return errCode;
    }

    status = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetKnuckleSwitch(
    bool isKnuckleSwitch)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isKnuckleSwitch ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isKnuckleSwitch] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KNUCKLE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KNUCKLE_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetKnuckleSwitch(
    bool& isKnuckleSwitch)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KNUCKLE_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_KNUCKLE_SWITCH));
        return errCode;
    }

    isKnuckleSwitch = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::LaunchAiScreenAbility()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_LAUNCH_AI_SCREEN_ABILITY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_LAUNCH_AI_SCREEN_ABILITY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetMaxMultiTouchPointNum(
    int32_t& pointNum)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MAX_MULTI_TOUCH_POINT_NUM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_MAX_MULTI_TOUCH_POINT_NUM));
        return errCode;
    }

    pointNum = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SubscribeInputActive(
    int32_t subscribeId,
    int64_t interval)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(interval)) {
        HiLog::Error(LABEL, "Write [interval] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_INPUT_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SUBSCRIBE_INPUT_ACTIVE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UnsubscribeInputActive(
    int32_t subscribeId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(subscribeId)) {
        HiLog::Error(LABEL, "Write [subscribeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_INPUT_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UNSUBSCRIBE_INPUT_ACTIVE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetMouseAccelerateMotionSwitch(
    int32_t deviceId,
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ACCELERATE_MOTION_SWITCH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_MOUSE_ACCELERATE_MOTION_SWITCH));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SwitchScreenCapturePermission(
    uint32_t permissionType,
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(permissionType)) {
        HiLog::Error(LABEL, "Write [permissionType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SWITCH_SCREEN_CAPTURE_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SWITCH_SCREEN_CAPTURE_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::ClearMouseHideFlag(
    int32_t eventId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(eventId)) {
        HiLog::Error(LABEL, "Write [eventId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CLEAR_MOUSE_HIDE_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CLEAR_MOUSE_HIDE_FLAG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::QueryPointerRecord(
    int32_t count,
    std::vector<std::shared_ptr<PointerEvent>>& pointerList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(count)) {
        HiLog::Error(LABEL, "Write [count] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_POINTER_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_QUERY_POINTER_RECORD));
        return errCode;
    }

    int32_t pointerListSize = reply.ReadInt32();
    if (pointerListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i13 = 0; i13 < pointerListSize; ++i13) {
        std::shared_ptr<PointerEvent> value13 = std::shared_ptr<PointerEvent>(reply.ReadParcelable<PointerEvent>());
        if (!value13) {
            HiLog::Error(LABEL, "Read [PointerEvent] failed!");
            return ERR_INVALID_DATA;
        }
        pointerList.push_back(value13);
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddKeyEventHook(
    int32_t& hookId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_KEY_EVENT_HOOK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_KEY_EVENT_HOOK));
        return errCode;
    }

    hookId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveKeyEventHook(
    int32_t hookId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(hookId)) {
        HiLog::Error(LABEL, "Write [hookId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_KEY_EVENT_HOOK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_KEY_EVENT_HOOK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::DispatchToNextHandler(
    int32_t eventId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(eventId)) {
        HiLog::Error(LABEL, "Write [eventId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetExternalObject(
    const std::string& pluginName,
    sptr<IRemoteObject>& pluginRemoteStub)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(pluginName))) {
        HiLog::Error(LABEL, "Write [pluginName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_EXTERNAL_OBJECT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_EXTERNAL_OBJECT));
        return errCode;
    }

    pluginRemoteStub = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::AddInputEventHook(
    uint32_t hookEventType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(hookEventType)) {
        HiLog::Error(LABEL, "Write [hookEventType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_HOOK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_ADD_INPUT_EVENT_HOOK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RemoveInputEventHook(
    uint32_t hookEventType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(hookEventType)) {
        HiLog::Error(LABEL, "Write [hookEventType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_HOOK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REMOVE_INPUT_EVENT_HOOK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::DispatchToNextHandler(
    const KeyEvent& keyEvent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&keyEvent)) {
        HiLog::Error(LABEL, "Write [keyEvent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_KEYEVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_KEYEVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::DispatchToNextHandler(
    const PointerEvent& pointerEvent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&pointerEvent)) {
        HiLog::Error(LABEL, "Write [pointerEvent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_POINTEREVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DISPATCH_TO_NEXT_HANDLER_IN_POINTEREVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::SetKeyStatusRecord(
    bool enable,
    int32_t timeout)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(timeout)) {
        HiLog::Error(LABEL, "Write [timeout] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_STATUS_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_SET_KEY_STATUS_RECORD));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetCurrentCursorInfo(
    bool& visible,
    PointerStyle& pointerStyle)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_CURRENT_CURSOR_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_CURRENT_CURSOR_INFO));
        return errCode;
    }

    visible = reply.ReadInt32() == 1 ? true : false;
    std::unique_ptr<PointerStyle> pointerStyleInfo(reply.ReadParcelable<PointerStyle>());
    if (pointerStyleInfo != nullptr) {
        pointerStyle = *pointerStyleInfo;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::GetUserDefinedCursorPixelMap(
    std::shared_ptr<PixelMap>& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_USER_DEFINED_CURSOR_PIXEL_MAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_GET_USER_DEFINED_CURSOR_PIXEL_MAP));
        return errCode;
    }

    pixelMap = std::shared_ptr<PixelMap>(reply.ReadParcelable<PixelMap>());
    if (!pixelMap) {
        HiLog::Error(LABEL, "Read [PixelMap] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::IsPointerInit(
    bool& status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_INIT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_IS_POINTER_INIT));
        return errCode;
    }

    status = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

#ifdef OHOS_BUILD_ENABLE_ANCO_GAME_EVENT_MAPPING
ErrCode MultimodalInputConnectProxy::ControlMouseEventToAnco(
    int32_t windowId,
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(windowId)) {
        HiLog::Error(LABEL, "Write [windowId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CONTROL_MOUSE_EVENT_TO_ANCO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_CONTROL_MOUSE_EVENT_TO_ANCO));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode MultimodalInputConnectProxy::DeliverNonce(
    const std::string& nonce)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(nonce))) {
        HiLog::Error(LABEL, "Write [nonce] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DELIVER_NONCE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_DELIVER_NONCE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::RedispatchInputEvent(
    const PointerEvent& pointerEvent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&pointerEvent)) {
        HiLog::Error(LABEL, "Write [pointerEvent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REDISPATCH_INPUT_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_REDISPATCH_INPUT_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MultimodalInputConnectProxy::UpdateUIExtensionInfo(
    const std::vector<UIExtensionInfo>& uiExtensionInfos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (uiExtensionInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(uiExtensionInfos.size());
    for (auto it14 = uiExtensionInfos.begin(); it14 != uiExtensionInfos.end(); ++it14) {
        if (!data.WriteParcelable(&(*it14))) {
            HiLog::Error(LABEL, "Write [(*it14)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UPDATE_U_I_EXTENSION_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMultimodalInputConnectIpcCode::COMMAND_UPDATE_U_I_EXTENSION_INFO));
        return errCode;
    }

    return ERR_OK;
}
} // namespace MMI
} // namespace OHOS
