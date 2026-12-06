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

#include "display_manager_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace Rosen {

ErrCode DisplayManagerProxy::GetDefaultDisplayInfo(
    sptr<DisplayInfo>& displayInfo)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DEFAULT_DISPLAY_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DEFAULT_DISPLAY_INFO));
        return errCode;
    }

    displayInfo = sptr<DisplayInfo>(reply.ReadParcelable<DisplayInfo>());
    if (!displayInfo) {
        HiLog::Error(LABEL, "Read [DisplayInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetDisplayInfoById(
    uint64_t displayId,
    sptr<DisplayInfo>& displayInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_INFO_BY_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_INFO_BY_ID));
        return errCode;
    }

    displayInfo = sptr<DisplayInfo>(reply.ReadParcelable<DisplayInfo>());
    if (!displayInfo) {
        HiLog::Error(LABEL, "Read [DisplayInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetVisibleAreaDisplayInfoById(
    uint64_t displayId,
    sptr<DisplayInfo>& displayInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_VISIBLE_AREA_DISPLAY_INFO_BY_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_VISIBLE_AREA_DISPLAY_INFO_BY_ID));
        return errCode;
    }

    displayInfo = sptr<DisplayInfo>(reply.ReadParcelable<DisplayInfo>());
    if (!displayInfo) {
        HiLog::Error(LABEL, "Read [DisplayInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetDisplayInfoByScreen(
    uint64_t screenId,
    sptr<DisplayInfo>& displayInfo)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_INFO_BY_SCREEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_INFO_BY_SCREEN));
        return errCode;
    }

    displayInfo = sptr<DisplayInfo>(reply.ReadParcelable<DisplayInfo>());
    if (!displayInfo) {
        HiLog::Error(LABEL, "Read [DisplayInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::CreateVirtualScreen(
    const DmVirtualScreenOption& virtualOption,
    const sptr<IRemoteObject>& displayManagerAgent,
    uint64_t& screenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&virtualOption)) {
        HiLog::Error(LABEL, "Write [virtualOption] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(displayManagerAgent)) {
        HiLog::Error(LABEL, "Write [displayManagerAgent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_CREATE_VIRTUAL_SCREEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_CREATE_VIRTUAL_SCREEN));
        return errCode;
    }

    screenId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::CreateVirtualScreen(
    const DmVirtualScreenOption& virtualOption,
    const sptr<IRemoteObject>& displayManagerAgent,
    uint64_t& screenId,
    const sptr<IBufferProducer>& surface)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&virtualOption)) {
        HiLog::Error(LABEL, "Write [virtualOption] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(displayManagerAgent)) {
        HiLog::Error(LABEL, "Write [displayManagerAgent] failed!");
        return ERR_INVALID_DATA;
    }
    if (surface == nullptr) {
        HiLog::Error(LABEL, "surface is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(surface->AsObject())) {
        HiLog::Error(LABEL, "Write [surface] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_CREATE_VIRTUAL_SCREEN_IN_DMVIRTUALSCREENOPTION_IN_IREMOTEOBJECT_OUT_UNSIGNED_LONG_IN_IBUFFERPRODUCER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_CREATE_VIRTUAL_SCREEN_IN_DMVIRTUALSCREENOPTION_IN_IREMOTEOBJECT_OUT_UNSIGNED_LONG_IN_IBUFFERPRODUCER));
        return errCode;
    }

    screenId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::DestroyVirtualScreen(
    uint64_t screenId,
    int32_t& dmError)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_DESTROY_VIRTUAL_SCREEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_DESTROY_VIRTUAL_SCREEN));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetVirtualScreenSurface(
    uint64_t screenId,
    const sptr<IBufferProducer>& surface,
    int32_t& dmError)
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
    if (surface == nullptr) {
        HiLog::Error(LABEL, "surface is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(surface->AsObject())) {
        HiLog::Error(LABEL, "Write [surface] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_SCREEN_SURFACE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_SCREEN_SURFACE));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetOrientation(
    uint64_t screenId,
    uint32_t orientation,
    int32_t& dmError)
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
    if (!data.WriteUint32(orientation)) {
        HiLog::Error(LABEL, "Write [orientation] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_ORIENTATION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_ORIENTATION));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetDisplaySnapshot(
    uint64_t displayId,
    int32_t& errorCode,
    bool isUseDma,
    bool isCaptureFullOfScreen,
    std::shared_ptr<PixelMap>& pixelMap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isUseDma ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isUseDma] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isCaptureFullOfScreen ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isCaptureFullOfScreen] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_SNAPSHOT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_SNAPSHOT));
        return errCode;
    }

    errorCode = reply.ReadInt32();
    pixelMap = std::shared_ptr<PixelMap>(reply.ReadParcelable<PixelMap>());
    if (!pixelMap) {
        HiLog::Error(LABEL, "Read [PixelMap] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenSupportedColorGamuts(
    uint64_t screenId,
    std::vector<uint32_t>& colorGamuts,
    int32_t& dmError)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_SUPPORTED_COLOR_GAMUTS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_SUPPORTED_COLOR_GAMUTS));
        return errCode;
    }

    int32_t colorGamutsSize = reply.ReadInt32();
    if (colorGamutsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < colorGamutsSize; ++i1) {
        uint32_t value1 = reply.ReadUint32();
        colorGamuts.push_back(value1);
    }
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenColorGamut(
    uint64_t screenId,
    uint32_t& colorGamut,
    int32_t& dmError)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_COLOR_GAMUT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_COLOR_GAMUT));
        return errCode;
    }

    colorGamut = reply.ReadUint32();
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenColorGamut(
    uint64_t screenId,
    int32_t colorGamutIdx,
    int32_t& dmError)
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
    if (!data.WriteInt32(colorGamutIdx)) {
        HiLog::Error(LABEL, "Write [colorGamutIdx] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_COLOR_GAMUT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_COLOR_GAMUT));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenGamutMap(
    uint64_t screenId,
    uint32_t& gamutMap,
    int32_t& dmError)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_GAMUT_MAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_GAMUT_MAP));
        return errCode;
    }

    gamutMap = reply.ReadUint32();
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenGamutMap(
    uint64_t screenId,
    uint32_t gamutMap,
    int32_t& dmError)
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
    if (!data.WriteUint32(gamutMap)) {
        HiLog::Error(LABEL, "Write [gamutMap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_GAMUT_MAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_GAMUT_MAP));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenColorTransform(
    uint64_t screenId)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_COLOR_TRANSFORM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_COLOR_TRANSFORM));
        return errCode;
    }

    return ERR_OK;
}

ErrCode DisplayManagerProxy::RegisterDisplayManagerAgent(
    const sptr<IDisplayManagerAgent>& displayManagerAgent,
    uint32_t type,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (displayManagerAgent == nullptr) {
        HiLog::Error(LABEL, "displayManagerAgent is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(displayManagerAgent->AsObject())) {
        HiLog::Error(LABEL, "Write [displayManagerAgent] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REGISTER_DISPLAY_MANAGER_AGENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REGISTER_DISPLAY_MANAGER_AGENT));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::UnregisterDisplayManagerAgent(
    const sptr<IDisplayManagerAgent>& displayManagerAgent,
    uint32_t type,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (displayManagerAgent == nullptr) {
        HiLog::Error(LABEL, "displayManagerAgent is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(displayManagerAgent->AsObject())) {
        HiLog::Error(LABEL, "Write [displayManagerAgent] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_UNREGISTER_DISPLAY_MANAGER_AGENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_UNREGISTER_DISPLAY_MANAGER_AGENT));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::WakeUpBegin(
    uint32_t reason,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_WAKE_UP_BEGIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_WAKE_UP_BEGIN));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::WakeUpEnd(
    bool& isSucc)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_WAKE_UP_END), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_WAKE_UP_END));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SuspendBegin(
    uint32_t reason,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SUSPEND_BEGIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SUSPEND_BEGIN));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SuspendEnd(
    bool& isSucc)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SUSPEND_END), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SUSPEND_END));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenPowerForAll(
    uint32_t screenPowerState,
    uint32_t reason,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(screenPowerState)) {
        HiLog::Error(LABEL, "Write [screenPowerState] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_POWER_FOR_ALL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_POWER_FOR_ALL));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetSpecifiedScreenPower(
    uint64_t screenId,
    uint32_t screenPowerState,
    uint32_t reason,
    bool& isSucc)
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
    if (!data.WriteUint32(screenPowerState)) {
        HiLog::Error(LABEL, "Write [screenPowerState] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SPECIFIED_SCREEN_POWER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SPECIFIED_SCREEN_POWER));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenPower(
    uint64_t dmsScreenId,
    uint32_t& screenPowerState)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(dmsScreenId)) {
        HiLog::Error(LABEL, "Write [dmsScreenId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_POWER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_POWER));
        return errCode;
    }

    screenPowerState = reply.ReadUint32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetDisplayState(
    uint32_t displayState,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(displayState)) {
        HiLog::Error(LABEL, "Write [displayState] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_DISPLAY_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_DISPLAY_STATE));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetDisplayState(
    uint64_t displayId,
    uint32_t& displayState)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DISPLAY_STATE));
        return errCode;
    }

    displayState = reply.ReadUint32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::TryToCancelScreenOff(
    bool& isSucc)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_TRY_TO_CANCEL_SCREEN_OFF), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_TRY_TO_CANCEL_SCREEN_OFF));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetAllDisplayIds(
    std::vector<uint64_t>& displayIds)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_DISPLAY_IDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_DISPLAY_IDS));
        return errCode;
    }

    int32_t displayIdsSize = reply.ReadInt32();
    if (displayIdsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < displayIdsSize; ++i2) {
        uint64_t value2 = reply.ReadUint64();
        displayIds.push_back(value2);
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetCutoutInfo(
    uint64_t displayId,
    sptr<CutoutInfo>& cutoutInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_CUTOUT_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_CUTOUT_INFO));
        return errCode;
    }

    cutoutInfo = sptr<CutoutInfo>(reply.ReadParcelable<CutoutInfo>());
    if (!cutoutInfo) {
        HiLog::Error(LABEL, "Read [CutoutInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::AddSurfaceNodeToDisplay(
    uint64_t displayId,
    const std::shared_ptr<DmRsSurfaceNode>& dmRsSurfaceNode,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(dmRsSurfaceNode.get())) {
        HiLog::Error(LABEL, "Write [dmRsSurfaceNode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_ADD_SURFACE_NODE_TO_DISPLAY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_ADD_SURFACE_NODE_TO_DISPLAY));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::RemoveSurfaceNodeFromDisplay(
    uint64_t displayId,
    const std::shared_ptr<DmRsSurfaceNode>& dmRsSurfaceNode,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(dmRsSurfaceNode.get())) {
        HiLog::Error(LABEL, "Write [dmRsSurfaceNode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REMOVE_SURFACE_NODE_FROM_DISPLAY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REMOVE_SURFACE_NODE_FROM_DISPLAY));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::HasPrivateWindow(
    uint64_t displayId,
    bool& hasPrivateWindow,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_HAS_PRIVATE_WINDOW), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_HAS_PRIVATE_WINDOW));
        return errCode;
    }

    hasPrivateWindow = reply.ReadInt32() == 1 ? true : false;
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::NotifyDisplayEvent(
    uint32_t displayEvent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(displayEvent)) {
        HiLog::Error(LABEL, "Write [displayEvent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_NOTIFY_DISPLAY_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_NOTIFY_DISPLAY_EVENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetFreeze(
    const std::vector<uint64_t>& displayIds,
    bool isFreeze,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (displayIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(displayIds.size());
    for (auto it3 = displayIds.begin(); it3 != displayIds.end(); ++it3) {
        if (!data.WriteUint64((*it3))) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(isFreeze ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isFreeze] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_FREEZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_FREEZE));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::MakeMirror(
    uint64_t mainScreenId,
    const std::vector<uint64_t>& mirrorScreenId,
    uint64_t& screenGroupId,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(mainScreenId)) {
        HiLog::Error(LABEL, "Write [mainScreenId] failed!");
        return ERR_INVALID_DATA;
    }
    if (mirrorScreenId.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(mirrorScreenId.size());
    for (auto it4 = mirrorScreenId.begin(); it4 != mirrorScreenId.end(); ++it4) {
        if (!data.WriteUint64((*it4))) {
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_MAKE_MIRROR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_MAKE_MIRROR));
        return errCode;
    }

    screenGroupId = reply.ReadUint64();
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::StopMirror(
    const std::vector<uint64_t>& mirrorScreenIds,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (mirrorScreenIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(mirrorScreenIds.size());
    for (auto it5 = mirrorScreenIds.begin(); it5 != mirrorScreenIds.end(); ++it5) {
        if (!data.WriteUint64((*it5))) {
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_STOP_MIRROR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_STOP_MIRROR));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenInfoById(
    uint64_t screenId,
    sptr<ScreenInfo>& screenInfo)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_INFO_BY_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_INFO_BY_ID));
        return errCode;
    }

    screenInfo = sptr<ScreenInfo>(reply.ReadParcelable<ScreenInfo>());
    if (!screenInfo) {
        HiLog::Error(LABEL, "Read [ScreenInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenGroupInfoById(
    uint64_t screenId,
    sptr<ScreenGroupInfo>& screenGroupInfo)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_GROUP_INFO_BY_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_GROUP_INFO_BY_ID));
        return errCode;
    }

    screenGroupInfo = sptr<ScreenGroupInfo>(reply.ReadParcelable<ScreenGroupInfo>());
    if (!screenGroupInfo) {
        HiLog::Error(LABEL, "Read [ScreenGroupInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetAllScreenInfos(
    std::vector<sptr<ScreenInfo>>& screenInfos,
    int32_t& dmError)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_SCREEN_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_SCREEN_INFOS));
        return errCode;
    }

    int32_t screenInfosSize = reply.ReadInt32();
    if (screenInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < screenInfosSize; ++i6) {
        sptr<ScreenInfo> value6 = sptr<ScreenInfo>(reply.ReadParcelable<ScreenInfo>());
        if (!value6) {
            HiLog::Error(LABEL, "Read [ScreenInfo] failed!");
            return ERR_INVALID_DATA;
        }
        screenInfos.push_back(value6);
    }
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::MakeExpand(
    const std::vector<uint64_t>& screenId,
    const std::vector<Point>& startPoint,
    uint64_t& screenGroupId,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (screenId.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(screenId.size());
    for (auto it7 = screenId.begin(); it7 != screenId.end(); ++it7) {
        if (!data.WriteUint64((*it7))) {
            HiLog::Error(LABEL, "Write [(*it7)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (startPoint.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(startPoint.size());
    for (auto it8 = startPoint.begin(); it8 != startPoint.end(); ++it8) {
        if (!data.WriteParcelable(&(*it8))) {
            HiLog::Error(LABEL, "Write [(*it8)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_MAKE_EXPAND), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_MAKE_EXPAND));
        return errCode;
    }

    screenGroupId = reply.ReadUint64();
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::StopExpand(
    const std::vector<uint64_t>& expandScreenIds,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (expandScreenIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(expandScreenIds.size());
    for (auto it9 = expandScreenIds.begin(); it9 != expandScreenIds.end(); ++it9) {
        if (!data.WriteUint64((*it9))) {
            HiLog::Error(LABEL, "Write [(*it9)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_STOP_EXPAND), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_STOP_EXPAND));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::RemoveVirtualScreenFromGroup(
    const std::vector<uint64_t>& screens)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (screens.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(screens.size());
    for (auto it10 = screens.begin(); it10 != screens.end(); ++it10) {
        if (!data.WriteUint64((*it10))) {
            HiLog::Error(LABEL, "Write [(*it10)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REMOVE_VIRTUAL_SCREEN_FROM_GROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_REMOVE_VIRTUAL_SCREEN_FROM_GROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenActiveMode(
    uint64_t screenId,
    uint32_t modeId,
    int32_t& dmError)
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
    if (!data.WriteUint32(modeId)) {
        HiLog::Error(LABEL, "Write [modeId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ACTIVE_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ACTIVE_MODE));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetVirtualPixelRatio(
    uint64_t screenId,
    float virtualPixelRatio,
    int32_t& dmError)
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
    if (!data.WriteFloat(virtualPixelRatio)) {
        HiLog::Error(LABEL, "Write [virtualPixelRatio] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_PIXEL_RATIO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_PIXEL_RATIO));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetResolution(
    uint64_t screenId,
    uint32_t width,
    uint32_t height,
    float virtualPixelRatio,
    int32_t& dmError)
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
    if (!data.WriteUint32(width)) {
        HiLog::Error(LABEL, "Write [width] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(height)) {
        HiLog::Error(LABEL, "Write [height] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteFloat(virtualPixelRatio)) {
        HiLog::Error(LABEL, "Write [virtualPixelRatio] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_RESOLUTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_RESOLUTION));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetDensityInCurResolution(
    uint64_t screenId,
    float& virtualPixelRatio,
    int32_t& dmError)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DENSITY_IN_CUR_RESOLUTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_DENSITY_IN_CUR_RESOLUTION));
        return errCode;
    }

    virtualPixelRatio = reply.ReadFloat();
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::IsScreenRotationLocked(
    bool& isLocked,
    int32_t& dmError)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_IS_SCREEN_ROTATION_LOCKED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_IS_SCREEN_ROTATION_LOCKED));
        return errCode;
    }

    isLocked = reply.ReadInt32() == 1 ? true : false;
    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenRotationLocked(
    bool isLocked,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isLocked ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isLocked] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ROTATION_LOCKED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ROTATION_LOCKED));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenRotationLockedFromJs(
    bool isLocked,
    int32_t& dmError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isLocked ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isLocked] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ROTATION_LOCKED_FROM_JS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_ROTATION_LOCKED_FROM_JS));
        return errCode;
    }

    dmError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetAllDisplayPhysicalResolution(
    std::vector<DisplayPhysicalResolution>& displayPhysicalResolutions)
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
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_DISPLAY_PHYSICAL_RESOLUTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_ALL_DISPLAY_PHYSICAL_RESOLUTION));
        return errCode;
    }

    int32_t displayPhysicalResolutionsSize = reply.ReadInt32();
    if (displayPhysicalResolutionsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i11 = 0; i11 < displayPhysicalResolutionsSize; ++i11) {
        std::unique_ptr<DisplayPhysicalResolution> value11(reply.ReadParcelable<DisplayPhysicalResolution>());
        if (!value11) {
            HiLog::Error(LABEL, "Read [DisplayPhysicalResolution] failed!");
            return ERR_INVALID_DATA;
        }

        displayPhysicalResolutions.push_back(*value11);
    }
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetScreenBrightness(
    const DmsScreenBrightnessData& brightnessData,
    bool& isSucc)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&brightnessData)) {
        HiLog::Error(LABEL, "Write [brightnessData] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_BRIGHTNESS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_SCREEN_BRIGHTNESS));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode DisplayManagerProxy::GetScreenBrightness(
    uint64_t screenId,
    uint32_t& level)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_BRIGHTNESS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_GET_SCREEN_BRIGHTNESS));
        return errCode;
    }

    level = reply.ReadUint32();
    return ERR_OK;
}

ErrCode DisplayManagerProxy::SetVirtualScreenAsDefault(
    uint64_t screenId,
    bool& isSucc)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_SCREEN_AS_DEFAULT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IDisplayManagerIpcCode::COMMAND_SET_VIRTUAL_SCREEN_AS_DEFAULT));
        return errCode;
    }

    isSucc = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}
} // namespace Rosen
} // namespace OHOS
