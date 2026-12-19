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

#include "watcher_manager_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace init_param {
using namespace OHOS::init_param;

ErrCode WatcherManagerProxy::AddWatcher(
    const std::string& keyPrefix,
    uint32_t remoteWatcherId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(keyPrefix))) {
        HiLog::Error(LABEL, "Write [keyPrefix] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(remoteWatcherId)) {
        HiLog::Error(LABEL, "Write [remoteWatcherId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_ADD_WATCHER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_ADD_WATCHER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WatcherManagerProxy::DelWatcher(
    const std::string& keyPrefix,
    uint32_t remoteWatcherId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(keyPrefix))) {
        HiLog::Error(LABEL, "Write [keyPrefix] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(remoteWatcherId)) {
        HiLog::Error(LABEL, "Write [remoteWatcherId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_DEL_WATCHER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_DEL_WATCHER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WatcherManagerProxy::AddRemoteWatcher(
    uint32_t id,
    uint32_t& watcherId,
    const sptr<IWatcher>& watcher)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(id)) {
        HiLog::Error(LABEL, "Write [id] failed!");
        return ERR_INVALID_DATA;
    }
    if (watcher == nullptr) {
        HiLog::Error(LABEL, "watcher is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(watcher->AsObject())) {
        HiLog::Error(LABEL, "Write [watcher] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_ADD_REMOTE_WATCHER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_ADD_REMOTE_WATCHER));
        return errCode;
    }

    watcherId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode WatcherManagerProxy::DelRemoteWatcher(
    uint32_t remoteWatcherId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(remoteWatcherId)) {
        HiLog::Error(LABEL, "Write [remoteWatcherId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_DEL_REMOTE_WATCHER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_DEL_REMOTE_WATCHER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WatcherManagerProxy::RefreshWatcher(
    const std::string& keyPrefix,
    uint32_t remoteWatcherId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(keyPrefix))) {
        HiLog::Error(LABEL, "Write [keyPrefix] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(remoteWatcherId)) {
        HiLog::Error(LABEL, "Write [remoteWatcherId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_REFRESH_WATCHER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWatcherManagerIpcCode::COMMAND_REFRESH_WATCHER));
        return errCode;
    }

    return ERR_OK;
}
} // namespace init_param
} // namespace OHOS
