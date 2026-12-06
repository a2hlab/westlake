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

#include "deferred_video_processing_session_proxy.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

ErrCode DeferredVideoProcessingSessionProxy::BeginSynchronize()
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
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
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_BEGIN_SYNCHRONIZE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::EndSynchronize()
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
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
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_END_SYNCHRONIZE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::AddVideo(
    const std::string& videoId,
    const std::string& srcPath,
    const std::string& temp1Path,
    const std::string& temp2Path)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(srcPath))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp1Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp2Path))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::RemoveVideo(
    const std::string& videoId,
    bool restorable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(restorable ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_REMOVE_VIDEO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::RestoreVideo(
    const std::string& videoId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_RESTORE_VIDEO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::AddVideo(
    const std::string& videoId,
    const std::string& srcPath,
    const std::string& temp1Path,
    const std::string& temp2Path,
    const std::string& editPath)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(srcPath))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp1Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp2Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(editPath))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_STRING_IN_STRING_IN_STRING_IN_STRING), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::ProcessVideo(
    const std::string& appName,
    const std::string& videoId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(appName))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_PROCESS_VIDEO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::CancelProcessVideo(
    const std::string& videoId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_CANCEL_PROCESS_VIDEO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::AddVideo(
    const std::string& videoId,
    const std::vector<std::string>& srcPaths,
    const std::string& temp1Path,
    const std::string& temp2Path)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }
    if (srcPaths.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(srcPaths.size());
    for (auto it1 = srcPaths.begin(); it1 != srcPaths.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteString16(Str8ToStr16(temp1Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp2Path))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredVideoProcessingSessionProxy::AddVideo(
    const std::string& videoId,
    const std::vector<std::string>& srcPaths,
    const std::string& temp1Path,
    const std::string& temp2Path,
    const std::string& editPath)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(videoId))) {
        return ERR_INVALID_DATA;
    }
    if (srcPaths.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(srcPaths.size());
    for (auto it2 = srcPaths.begin(); it2 != srcPaths.end(); ++it2) {
        if (!data.WriteString16(Str8ToStr16((*it2)))) {
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteString16(Str8ToStr16(temp1Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(temp2Path))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(editPath))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING_IN_STRING), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
