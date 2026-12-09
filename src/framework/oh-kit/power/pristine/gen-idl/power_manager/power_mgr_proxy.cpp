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

#include "power_mgr_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace PowerMgr {

ErrCode PowerMgrProxy::CreateRunningLockIpc(
    const sptr<IRemoteObject>& remoteObj,
    const RunningLockInfo& runningLockInfo,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&runningLockInfo)) {
        HiLog::Error(LABEL, "Write [runningLockInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_CREATE_RUNNING_LOCK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_CREATE_RUNNING_LOCK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::ReleaseRunningLockIpc(
    const sptr<IRemoteObject>& remoteObj,
    const std::string& name)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(name))) {
        HiLog::Error(LABEL, "Write [name] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RELEASE_RUNNING_LOCK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RELEASE_RUNNING_LOCK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::IsRunningLockTypeSupportedIpc(
    int32_t lockType,
    bool& lockTypesSupported)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(lockType)) {
        HiLog::Error(LABEL, "Write [lockType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_RUNNING_LOCK_TYPE_SUPPORTED_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_RUNNING_LOCK_TYPE_SUPPORTED_IPC));
        return errCode;
    }

    lockTypesSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::UpdateWorkSourceIpc(
    const sptr<IRemoteObject>& remoteObj,
    const std::vector<int32_t>& workSources)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }
    if (workSources.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(workSources.size());
    for (auto it1 = workSources.begin(); it1 != workSources.end(); ++it1) {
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UPDATE_WORK_SOURCE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode PowerMgrProxy::LockIpc(
    const sptr<IRemoteObject>& remoteObj,
    int32_t timeOutMs,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(timeOutMs)) {
        HiLog::Error(LABEL, "Write [timeOutMs] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::UnLockIpc(
    const sptr<IRemoteObject>& remoteObj,
    const std::string& name,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(name))) {
        HiLog::Error(LABEL, "Write [name] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_LOCK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_LOCK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::QueryRunningLockListsIpc(
    uint64_t displayId,
    std::map<std::string, RunningLockInfo>& runningLockLists)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_QUERY_RUNNING_LOCK_LISTS_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_QUERY_RUNNING_LOCK_LISTS_IPC));
        return errCode;
    }

    int32_t runningLockListsSize = reply.ReadInt32();
    if (runningLockListsSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        HiLog::Error(LABEL, "The map size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }

    for (int32_t i2 = 0; i2 < runningLockListsSize; ++i2) {
        std::string key2 = Str16ToStr8(reply.ReadString16());
        std::unique_ptr<RunningLockInfo> value2(reply.ReadParcelable<RunningLockInfo>());
        if (!value2) {
            HiLog::Error(LABEL, "Read [RunningLockInfo] failed!");
            return ERR_INVALID_DATA;
        }

        runningLockLists[key2] = *value2;
    }
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsUsedIpc(
    const sptr<IRemoteObject>& remoteObj,
    bool& isUsed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(remoteObj)) {
        HiLog::Error(LABEL, "Write [remoteObj] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_USED_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_USED_IPC));
        return errCode;
    }

    isUsed = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::ProxyRunningLockIpc(
    bool isProxied,
    int32_t pid,
    int32_t uid)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isProxied ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isProxied] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_PROXY_RUNNING_LOCK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_PROXY_RUNNING_LOCK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::ProxyRunningLocksIpc(
    bool isProxied,
    const VectorPair& vectorPairInfos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isProxied ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isProxied] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&vectorPairInfos)) {
        HiLog::Error(LABEL, "Write [vectorPairInfos] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_PROXY_RUNNING_LOCKS_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_PROXY_RUNNING_LOCKS_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::ResetRunningLocksIpc()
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RESET_RUNNING_LOCKS_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RESET_RUNNING_LOCKS_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RebootDeviceIpc(
    const std::string& reason,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REBOOT_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REBOOT_DEVICE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RebootDeviceForDeprecatedIpc(
    const std::string& reason,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REBOOT_DEVICE_FOR_DEPRECATED_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REBOOT_DEVICE_FOR_DEPRECATED_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::ForceRebootDeviceIpc(
    const std::string& reason,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_FORCE_REBOOT_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_FORCE_REBOOT_DEVICE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::ShutDownDeviceIpc(
    const std::string& reason,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SHUT_DOWN_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SHUT_DOWN_DEVICE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetSuspendTagIpc(
    const std::string& tag,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(tag))) {
        HiLog::Error(LABEL, "Write [tag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_SUSPEND_TAG_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_SUSPEND_TAG_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SuspendDeviceIpc(
    int64_t callTimeMs,
    int32_t reasonValue,
    bool suspendImmed,
    const std::string& apiVersion,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(reasonValue)) {
        HiLog::Error(LABEL, "Write [reasonValue] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(suspendImmed ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [suspendImmed] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SUSPEND_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SUSPEND_DEVICE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::WakeupDeviceIpc(
    int64_t callTimeMs,
    int32_t reasonValue,
    const std::string& details,
    const std::string& apiVersion,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(reasonValue)) {
        HiLog::Error(LABEL, "Write [reasonValue] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(details))) {
        HiLog::Error(LABEL, "Write [details] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_WAKEUP_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_WAKEUP_DEVICE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::WakeupDeviceAsyncIpc(
    int64_t callTimeMs,
    int32_t reasonValue,
    const std::string& details,
    const std::string& apiVersion)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(reasonValue)) {
        HiLog::Error(LABEL, "Write [reasonValue] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(details))) {
        HiLog::Error(LABEL, "Write [details] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_WAKEUP_DEVICE_ASYNC_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode PowerMgrProxy::RefreshActivityIpc(
    int64_t callTimeMs,
    int32_t activityType,
    bool needChangeBacklight)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(activityType)) {
        HiLog::Error(LABEL, "Write [activityType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(needChangeBacklight ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [needChangeBacklight] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REFRESH_ACTIVITY_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REFRESH_ACTIVITY_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::OverrideScreenOffTimeIpc(
    int64_t timeout,
    const std::string& apiVersion,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(timeout)) {
        HiLog::Error(LABEL, "Write [timeout] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_OVERRIDE_SCREEN_OFF_TIME_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_OVERRIDE_SCREEN_OFF_TIME_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RestoreScreenOffTimeIpc(
    const std::string& apiVersion,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RESTORE_SCREEN_OFF_TIME_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_RESTORE_SCREEN_OFF_TIME_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::GetStateIpc(
    int32_t& powerState)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_STATE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_STATE_IPC));
        return errCode;
    }

    powerState = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsScreenOnIpc(
    bool needPrintLog,
    bool& isScreenOn)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(needPrintLog ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [needPrintLog] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_SCREEN_ON_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_SCREEN_ON_IPC));
        return errCode;
    }

    isScreenOn = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsFoldScreenOnIpc(
    bool& screenOn)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_FOLD_SCREEN_ON_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_FOLD_SCREEN_ON_IPC));
        return errCode;
    }

    screenOn = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsCollaborationScreenOnIpc(
    bool& collaborationScreenOn)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_COLLABORATION_SCREEN_ON_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_COLLABORATION_SCREEN_ON_IPC));
        return errCode;
    }

    collaborationScreenOn = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::ForceSuspendDeviceIpc(
    int64_t callTimeMs,
    const std::string& apiVersion,
    const sptr<IPowerMgrAsync>& powerProxy)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }
    if (powerProxy == nullptr) {
        HiLog::Error(LABEL, "powerProxy is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerProxy->AsObject())) {
        HiLog::Error(LABEL, "Write [powerProxy] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_FORCE_SUSPEND_DEVICE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterPowerStateCallbackIpc(
    const sptr<IPowerStateCallback>& powerCallback,
    bool isSync)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isSync ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSync] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_POWER_STATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_POWER_STATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterPowerStateCallbackIpc(
    const sptr<IPowerStateCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_POWER_STATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_POWER_STATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterSyncSleepCallbackIpc(
    const sptr<ISyncSleepCallback>& powerCallback,
    int32_t priorityValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SYNC_SLEEP_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SYNC_SLEEP_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterSyncSleepCallbackIpc(
    const sptr<ISyncSleepCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SYNC_SLEEP_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SYNC_SLEEP_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterSuspendTakeoverCallbackIpc(
    const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback,
    int32_t priority)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (takeOverSuspendCallback == nullptr) {
        HiLog::Error(LABEL, "takeOverSuspendCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(takeOverSuspendCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [takeOverSuspendCallback] failed!");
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterSuspendTakeoverCallbackIpc(
    const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (takeOverSuspendCallback == nullptr) {
        HiLog::Error(LABEL, "takeOverSuspendCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(takeOverSuspendCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [takeOverSuspendCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterSyncHibernateCallbackIpc(
    const sptr<ISyncHibernateCallback>& powerCallback,
    int32_t priorityValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterSyncHibernateCallbackIpc(
    const sptr<ISyncHibernateCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterPowerModeCallbackIpc(
    const sptr<IPowerModeCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_POWER_MODE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_POWER_MODE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterPowerModeCallbackIpc(
    const sptr<IPowerModeCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_POWER_MODE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_POWER_MODE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterScreenStateCallbackIpc(
    int32_t remainTime,
    const sptr<IScreenOffPreCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(remainTime)) {
        HiLog::Error(LABEL, "Write [remainTime] failed!");
        return ERR_INVALID_DATA;
    }
    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SCREEN_STATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SCREEN_STATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterScreenStateCallbackIpc(
    const sptr<IScreenOffPreCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SCREEN_STATE_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SCREEN_STATE_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::SetDisplaySuspendIpc(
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_DISPLAY_SUSPEND_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_DISPLAY_SUSPEND_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::HibernateIpc(
    bool clearMemory,
    const std::string& reason,
    const std::string& apiVersion,
    const sptr<IPowerMgrAsync>& powerProxy)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clearMemory ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [clearMemory] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(apiVersion))) {
        HiLog::Error(LABEL, "Write [apiVersion] failed!");
        return ERR_INVALID_DATA;
    }
    if (powerProxy == nullptr) {
        HiLog::Error(LABEL, "powerProxy is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerProxy->AsObject())) {
        HiLog::Error(LABEL, "Write [powerProxy] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_HIBERNATE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetDeviceModeIpc(
    int32_t modeValue,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(modeValue)) {
        HiLog::Error(LABEL, "Write [modeValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_DEVICE_MODE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_DEVICE_MODE_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::GetDeviceModeIpc(
    int32_t& powerMode)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_DEVICE_MODE_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_DEVICE_MODE_IPC));
        return errCode;
    }

    powerMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::ShellDumpIpc(
    const std::vector<std::string>& args,
    uint32_t argc,
    std::string& returnDump)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (args.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(args.size());
    for (auto it3 = args.begin(); it3 != args.end(); ++it3) {
        if (!data.WriteString16(Str8ToStr16((*it3)))) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteUint32(argc)) {
        HiLog::Error(LABEL, "Write [argc] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SHELL_DUMP_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SHELL_DUMP_IPC));
        return errCode;
    }

    returnDump = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsStandbyIpc(
    bool& isStandby,
    int32_t& powerError)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_STANDBY_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_STANDBY_IPC));
        return errCode;
    }

    isStandby = reply.ReadInt32() == 1 ? true : false;
    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetForceTimingOutIpc(
    bool enabled,
    const sptr<IRemoteObject>& token,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enabled] failed!");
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_FORCE_TIMING_OUT_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_FORCE_TIMING_OUT_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::LockScreenAfterTimingOutIpc(
    bool enabledLockScreen,
    bool checkLock,
    bool sendScreenOffEvent,
    const sptr<IRemoteObject>& token,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enabledLockScreen ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enabledLockScreen] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(checkLock ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [checkLock] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(sendScreenOffEvent ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [sendScreenOffEvent] failed!");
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::LockScreenAfterTimingOutWithAppidIpc(
    int32_t appid,
    bool lockScreen,
    const sptr<IRemoteObject>& token,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appid)) {
        HiLog::Error(LABEL, "Write [appid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(lockScreen ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [lockScreen] failed!");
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_WITH_APPID_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_WITH_APPID_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterShutdownCallbackIpc(
    const sptr<ITakeOverShutdownCallback>& powerCallback,
    int32_t priorityValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterShutdownCallbackIpc(
    const sptr<ITakeOverShutdownCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterShutdownCallbackIpc(
    const sptr<IAsyncShutdownCallback>& powerCallback,
    int32_t priorityValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK_IN_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK_IN_INT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterShutdownCallbackIpc(
    const sptr<IAsyncShutdownCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterShutdownCallbackIpc(
    const sptr<ISyncShutdownCallback>& powerCallback,
    int32_t priorityValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK_IN_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK_IN_INT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterShutdownCallbackIpc(
    const sptr<ISyncShutdownCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterRunningLockCallbackIpc(
    const sptr<IPowerRunninglockCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_RUNNING_LOCK_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_RUNNING_LOCK_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterRunningLockCallbackIpc(
    const sptr<IPowerRunninglockCallback>& powerCallback)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_RUNNING_LOCK_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_RUNNING_LOCK_CALLBACK_IPC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PowerMgrProxy::IsRunningLockEnabledIpc(
    int32_t lockType,
    uint64_t displayId,
    bool& lockEnabledResult,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(lockType)) {
        HiLog::Error(LABEL, "Write [lockType] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_RUNNING_LOCK_ENABLED_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_RUNNING_LOCK_ENABLED_IPC));
        return errCode;
    }

    lockEnabledResult = reply.ReadInt32() == 1 ? true : false;
    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::IsForceSleepingIpc(
    bool& isForceSleeping)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_FORCE_SLEEPING_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_IS_FORCE_SLEEPING_IPC));
        return errCode;
    }

    isForceSleeping = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PowerMgrProxy::RefreshActivityIpc(
    int64_t callTimeMs,
    int32_t activityType,
    const std::string& refreshReason,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt64(callTimeMs)) {
        HiLog::Error(LABEL, "Write [callTimeMs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(activityType)) {
        HiLog::Error(LABEL, "Write [activityType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(refreshReason))) {
        HiLog::Error(LABEL, "Write [refreshReason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REFRESH_ACTIVITY_IPC_IN_LONG_IN_INT_IN_STRING_OUT_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REFRESH_ACTIVITY_IPC_IN_LONG_IN_INT_IN_STRING_OUT_INT));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetPowerKeyFilteringStrategyIpc(
    int32_t strategy,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(strategy)) {
        HiLog::Error(LABEL, "Write [strategy] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_POWER_KEY_FILTERING_STRATEGY_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_POWER_KEY_FILTERING_STRATEGY_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::GetShutdownReasonIpc(
    std::string& reason,
    int32_t& powerError)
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_SHUTDOWN_REASON_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_SHUTDOWN_REASON_IPC));
        return errCode;
    }

    reason = Str16ToStr8(reply.ReadString16());
    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterUlsrCallbackIpc(
    const sptr<IUlsrCallback>& ulsrCallback,
    int32_t priorityValue,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (ulsrCallback == nullptr) {
        HiLog::Error(LABEL, "ulsrCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(ulsrCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [ulsrCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_ULSR_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_ULSR_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterUlsrCallbackIpc(
    const sptr<IUlsrCallback>& ulsrCallback,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (ulsrCallback == nullptr) {
        HiLog::Error(LABEL, "ulsrCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(ulsrCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [ulsrCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_ULSR_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_ULSR_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterAsyncShutdownCallbackIpc(
    const sptr<IAsyncShutdownCallback>& powerCallback,
    int32_t priorityValue,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(priorityValue)) {
        HiLog::Error(LABEL, "Write [priorityValue] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterAsyncShutdownCallbackIpc(
    const sptr<IAsyncShutdownCallback>& powerCallback,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetProxFilteringStrategyIpc(
    int32_t strategy,
    const sptr<IRemoteObject>& token,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(strategy)) {
        HiLog::Error(LABEL, "Write [strategy] failed!");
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_PROX_FILTERING_STRATEGY_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_PROX_FILTERING_STRATEGY_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::GetPowerConfigIpc(
    const std::string& sceneName,
    std::string& configVal,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sceneName))) {
        HiLog::Error(LABEL, "Write [sceneName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_POWER_CONFIG_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_GET_POWER_CONFIG_IPC));
        return errCode;
    }

    configVal = Str16ToStr8(reply.ReadString16());
    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::SetPowerConfigIpc(
    const std::string& sceneName,
    const std::string& configVal,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sceneName))) {
        HiLog::Error(LABEL, "Write [sceneName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(configVal))) {
        HiLog::Error(LABEL, "Write [configVal] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_POWER_CONFIG_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_SET_POWER_CONFIG_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::RegisterRunningLockChangedCallbackIpc(
    const sptr<IRunningLockChangedCallback>& powerCallback,
    uint64_t displayId,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}

ErrCode PowerMgrProxy::UnRegisterRunningLockChangedCallbackIpc(
    const sptr<IRunningLockChangedCallback>& powerCallback,
    uint64_t displayId,
    int32_t& powerError)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (powerCallback == nullptr) {
        HiLog::Error(LABEL, "powerCallback is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(powerCallback->AsObject())) {
        HiLog::Error(LABEL, "Write [powerCallback] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPowerMgrIpcCode::COMMAND_UN_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC));
        return errCode;
    }

    powerError = reply.ReadInt32();
    return ERR_OK;
}
} // namespace PowerMgr
} // namespace OHOS
