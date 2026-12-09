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

#include "mock_session_manager_interface_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace Rosen {

ErrCode MockSessionManagerInterfaceProxy::GetSessionManagerService(
    sptr<IRemoteObject>& sessionManageService)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SESSION_MANAGER_SERVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SESSION_MANAGER_SERVICE));
        return errCode;
    }

    sessionManageService = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::GetSessionManagerServiceByUserId(
    int32_t userId,
    sptr<IRemoteObject>& sessionManageService)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SESSION_MANAGER_SERVICE_BY_USER_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SESSION_MANAGER_SERVICE_BY_USER_ID));
        return errCode;
    }

    sessionManageService = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::GetScreenSessionManagerLite(
    sptr<IRemoteObject>& screenSessionManagerLite)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCREEN_SESSION_MANAGER_LITE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCREEN_SESSION_MANAGER_LITE));
        return errCode;
    }

    screenSessionManagerLite = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::NotifySceneBoardAvailable()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_NOTIFY_SCENE_BOARD_AVAILABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::RegisterSMSRecoverListener(
    int32_t userId,
    bool isLite,
    const sptr<IRemoteObject>& listener)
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
    if (!data.WriteInt32(isLite ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isLite] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(listener)) {
        HiLog::Error(LABEL, "Write [listener] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_REGISTER_S_M_S_RECOVER_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_REGISTER_S_M_S_RECOVER_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::UnregisterSMSRecoverListener(
    int32_t userId,
    bool isLite)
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
    if (!data.WriteInt32(isLite ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isLite] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_UNREGISTER_S_M_S_RECOVER_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_UNREGISTER_S_M_S_RECOVER_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::SetSnapshotSkipByUserIdAndBundleNames(
    int32_t userId,
    const std::vector<std::string>& bundleNameList)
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
    if (bundleNameList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(bundleNameList.size());
    for (auto it1 = bundleNameList.begin(); it1 != bundleNameList.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_SET_SNAPSHOT_SKIP_BY_USER_ID_AND_BUNDLE_NAMES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_SET_SNAPSHOT_SKIP_BY_USER_ID_AND_BUNDLE_NAMES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::SetSnapshotSkipByIdNamesMap(
    const std::unordered_map<int32_t, std::vector<std::string>>& userIdAndBundleNames)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (userIdAndBundleNames.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
        HiLog::Error(LABEL, "The map size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }

    data.WriteInt32(userIdAndBundleNames.size());
    for (auto it2 = userIdAndBundleNames.begin(); it2 != userIdAndBundleNames.end(); ++it2) {
        if (!data.WriteInt32((it2->first))) {
            HiLog::Error(LABEL, "Write [(it2->first)] failed!");
            return ERR_INVALID_DATA;
        }
        if ((it2->second).size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
            HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }
        data.WriteInt32((it2->second).size());
        for (auto it3 = (it2->second).begin(); it3 != (it2->second).end(); ++it3) {
            if (!data.WriteString16(Str8ToStr16((*it3)))) {
                HiLog::Error(LABEL, "Write [(*it3)] failed!");
                return ERR_INVALID_DATA;
            }
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_SET_SNAPSHOT_SKIP_BY_ID_NAMES_MAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_SET_SNAPSHOT_SKIP_BY_ID_NAMES_MAP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::GetSceneSessionManagerLiteByClient(
    int32_t userId,
    sptr<IRemoteObject>& sceneSessionManagerLite)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCENE_SESSION_MANAGER_LITE_BY_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCENE_SESSION_MANAGER_LITE_BY_CLIENT));
        return errCode;
    }

    sceneSessionManagerLite = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::GetSceneSessionManagerByClient(
    int32_t userId,
    sptr<IRemoteObject>& sceneSessionManager)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCENE_SESSION_MANAGER_BY_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_SCENE_SESSION_MANAGER_BY_CLIENT));
        return errCode;
    }

    sceneSessionManager = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::NotifySetSpecificWindowZIndex()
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_NOTIFY_SET_SPECIFIC_WINDOW_Z_INDEX), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_NOTIFY_SET_SPECIFIC_WINDOW_Z_INDEX));
        return errCode;
    }

    return ERR_OK;
}

ErrCode MockSessionManagerInterfaceProxy::GetActiveUserIds(
    std::vector<int32_t>& activeUserIds)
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
        static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_ACTIVE_USER_IDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IMockSessionManagerInterfaceIpcCode::COMMAND_GET_ACTIVE_USER_IDS));
        return errCode;
    }

    int32_t activeUserIdsSize = reply.ReadInt32();
    if (activeUserIdsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < activeUserIdsSize; ++i4) {
        int32_t value4 = reply.ReadInt32();
        activeUserIds.push_back(value4);
    }
    return ERR_OK;
}
} // namespace Rosen
} // namespace OHOS
