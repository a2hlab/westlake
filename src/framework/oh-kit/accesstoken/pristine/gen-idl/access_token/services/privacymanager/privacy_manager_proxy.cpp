/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#include "privacy_manager_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace Security {
namespace AccessToken {

ErrCode PrivacyManagerProxy::AddPermissionUsedRecord(
    const AddPermParamInfoParcel& infoParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_PERMISSION_USED_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_PERMISSION_USED_RECORD));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::AddPermissionUsedRecordAsync(
    const AddPermParamInfoParcel& infoParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_PERMISSION_USED_RECORD_ASYNC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::StartUsingPermission(
    const PermissionUsedTypeInfoParcel& infoParcel,
    const sptr<IRemoteObject>& anonyStub)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(anonyStub)) {
        HiLog::Error(LABEL, "Write [anonyStub] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::StartUsingPermissionCallback(
    const PermissionUsedTypeInfoParcel& infoParcel,
    const sptr<IRemoteObject>& cb,
    const sptr<IRemoteObject>& anonyStub)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(cb)) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(anonyStub)) {
        HiLog::Error(LABEL, "Write [anonyStub] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::StopUsingPermission(
    uint32_t tokenID,
    int32_t pid,
    const std::string& permissionName,
    const std::string& enhancedIdentity)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(tokenID)) {
        HiLog::Error(LABEL, "Write [tokenID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(enhancedIdentity))) {
        HiLog::Error(LABEL, "Write [enhancedIdentity] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_USING_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_USING_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::RemovePermissionUsedRecords(
    uint32_t tokenID,
    const std::string& enhancedIdentity)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(tokenID)) {
        HiLog::Error(LABEL, "Write [tokenID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(enhancedIdentity))) {
        HiLog::Error(LABEL, "Write [enhancedIdentity] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REMOVE_PERMISSION_USED_RECORDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REMOVE_PERMISSION_USED_RECORDS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetPermissionUsedRecords(
    const PermissionUsedRequestParcel& request,
    PermissionUsedResultParcel& resultParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&request)) {
        HiLog::Error(LABEL, "Write [request] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORDS));
        return errCode;
    }

    std::unique_ptr<PermissionUsedResultParcel> resultParcelInfo(reply.ReadParcelable<PermissionUsedResultParcel>());
    if (resultParcelInfo != nullptr) {
        resultParcel = *resultParcelInfo;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetPermissionUsedRecordsAsync(
    const PermissionUsedRequestParcel& request,
    const sptr<OnPermissionUsedRecordCallback>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&request)) {
        HiLog::Error(LABEL, "Write [request] failed!");
        return ERR_INVALID_DATA;
    }
    if (cb == nullptr) {
        HiLog::Error(LABEL, "cb is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(cb->AsObject())) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORDS_ASYNC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORDS_ASYNC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::RegisterPermActiveStatusCallback(
    const std::vector<std::string>& permList,
    const sptr<IRemoteObject>& cb,
    int32_t type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (permList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permList.size());
    for (auto it1 = permList.begin(); it1 != permList.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteRemoteObject(cb)) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REGISTER_PERM_ACTIVE_STATUS_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REGISTER_PERM_ACTIVE_STATUS_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::UnRegisterPermActiveStatusCallback(
    const sptr<IRemoteObject>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(cb)) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_UN_REGISTER_PERM_ACTIVE_STATUS_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_UN_REGISTER_PERM_ACTIVE_STATUS_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::IsAllowedUsingPermission(
    uint32_t tokenID,
    const std::string& permissionName,
    int32_t pid,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(tokenID)) {
        HiLog::Error(LABEL, "Write [tokenID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_IS_ALLOWED_USING_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_IS_ALLOWED_USING_PERMISSION));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetPermissionUsedTypeInfos(
    uint32_t tokenId,
    const std::string& permissionName,
    std::vector<PermissionUsedTypeInfoParcel>& resultsParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(tokenId)) {
        HiLog::Error(LABEL, "Write [tokenId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_TYPE_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_TYPE_INFOS));
        return errCode;
    }

    int32_t resultsParcelSize = reply.ReadInt32();
    if (resultsParcelSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < resultsParcelSize; ++i2) {
        std::unique_ptr<PermissionUsedTypeInfoParcel> value2(reply.ReadParcelable<PermissionUsedTypeInfoParcel>());
        if (!value2) {
            HiLog::Error(LABEL, "Read [PermissionUsedTypeInfoParcel] failed!");
            return ERR_INVALID_DATA;
        }

        resultsParcel.push_back(*value2);
    }
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::SetMutePolicy(
    uint32_t policyType,
    uint32_t callerType,
    bool isMute,
    uint32_t tokenID)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(policyType)) {
        HiLog::Error(LABEL, "Write [policyType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(callerType)) {
        HiLog::Error(LABEL, "Write [callerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMute] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(tokenID)) {
        HiLog::Error(LABEL, "Write [tokenID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_MUTE_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_MUTE_POLICY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::SetHapWithFGReminder(
    uint32_t tokenId,
    bool isAllowed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(tokenId)) {
        HiLog::Error(LABEL, "Write [tokenId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isAllowed ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isAllowed] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_HAP_WITH_F_G_REMINDER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_HAP_WITH_F_G_REMINDER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::SetPermissionUsedRecordToggleStatus(
    int32_t userID,
    bool status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userID)) {
        HiLog::Error(LABEL, "Write [userID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(status ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [status] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_PERMISSION_USED_RECORD_TOGGLE_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_PERMISSION_USED_RECORD_TOGGLE_STATUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetPermissionUsedRecordToggleStatus(
    int32_t userID,
    bool& status)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userID)) {
        HiLog::Error(LABEL, "Write [userID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORD_TOGGLE_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_PERMISSION_USED_RECORD_TOGGLE_STATUS));
        return errCode;
    }

    status = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::SetDisablePolicy(
    const std::string& permissionName,
    bool isDisable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isDisable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isDisable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_DISABLE_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_SET_DISABLE_POLICY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetDisablePolicy(
    const std::string& permissionName,
    bool& isDisable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_DISABLE_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_DISABLE_POLICY));
        return errCode;
    }

    isDisable = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::RegisterPermDisablePolicyCallback(
    const std::vector<std::string>& permList,
    const sptr<IRemoteObject>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (permList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permList.size());
    for (auto it3 = permList.begin(); it3 != permList.end(); ++it3) {
        if (!data.WriteString16(Str8ToStr16((*it3)))) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteRemoteObject(cb)) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REGISTER_PERM_DISABLE_POLICY_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_REGISTER_PERM_DISABLE_POLICY_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::UnRegisterPermDisablePolicyCallback(
    const sptr<IRemoteObject>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(cb)) {
        HiLog::Error(LABEL, "Write [cb] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_UN_REGISTER_PERM_DISABLE_POLICY_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_UN_REGISTER_PERM_DISABLE_POLICY_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode PrivacyManagerProxy::GetCurrUsingPermInfo(
    std::vector<ActiveChangeResponseParcel>& resultsParcel)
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
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_CURR_USING_PERM_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_CURR_USING_PERM_INFO));
        return errCode;
    }

    int32_t resultsParcelSize = reply.ReadInt32();
    if (resultsParcelSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < resultsParcelSize; ++i4) {
        std::unique_ptr<ActiveChangeResponseParcel> value4(reply.ReadParcelable<ActiveChangeResponseParcel>());
        if (!value4) {
            HiLog::Error(LABEL, "Read [ActiveChangeResponseParcel] failed!");
            return ERR_INVALID_DATA;
        }

        resultsParcel.push_back(*value4);
    }
    return ERR_OK;
}

ErrCode PrivacyManagerProxy::CheckPermissionInUse(
    const std::string& permissionName,
    bool& isUsing)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_CHECK_PERMISSION_IN_USE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_CHECK_PERMISSION_IN_USE));
        return errCode;
    }

    isUsing = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

#ifdef REMOTE_PRIVACY_ENABLE
ErrCode PrivacyManagerProxy::StartRemoteUsingPermission(
    const RemotePermissionUsedInfoParcel& infoParcel,
    const sptr<IRemoteObject>& anonyStub)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(anonyStub)) {
        HiLog::Error(LABEL, "Write [anonyStub] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_REMOTE_USING_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_REMOTE_USING_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef REMOTE_PRIVACY_ENABLE
ErrCode PrivacyManagerProxy::StopRemoteUsingPermission(
    const std::string& remoteDeviceId,
    const std::string& remoteDeviceName,
    const std::string& permissionName)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(remoteDeviceId))) {
        HiLog::Error(LABEL, "Write [remoteDeviceId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(remoteDeviceName))) {
        HiLog::Error(LABEL, "Write [remoteDeviceName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_REMOTE_USING_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_REMOTE_USING_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef REMOTE_PRIVACY_ENABLE
ErrCode PrivacyManagerProxy::AddRemotePermissionUsedRecord(
    const RemoteAddPermParamInfoParcel& infoParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_REMOTE_PERMISSION_USED_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_REMOTE_PERMISSION_USED_RECORD));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef REMOTE_PRIVACY_ENABLE
ErrCode PrivacyManagerProxy::AddRemotePermissionUsedRecordAsync(
    const RemoteAddPermParamInfoParcel& infoParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&infoParcel)) {
        HiLog::Error(LABEL, "Write [infoParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_ADD_REMOTE_PERMISSION_USED_RECORD_ASYNC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}
#endif

#ifdef REMOTE_PRIVACY_ENABLE
ErrCode PrivacyManagerProxy::GetRemotePermissionUsedRecords(
    const PermissionUsedRequestParcel& request,
    PermissionUsedResultParcel& resultParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&request)) {
        HiLog::Error(LABEL, "Write [request] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_REMOTE_PERMISSION_USED_RECORDS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_GET_REMOTE_PERMISSION_USED_RECORDS));
        return errCode;
    }

    std::unique_ptr<PermissionUsedResultParcel> resultParcelInfo(reply.ReadParcelable<PermissionUsedResultParcel>());
    if (resultParcelInfo != nullptr) {
        resultParcel = *resultParcelInfo;
    }

    return ERR_OK;
}
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
ErrCode PrivacyManagerProxy::StartUsingPermission(
    const std::string& bundleName,
    const std::string& permissionName,
    const sptr<IRemoteObject>& anonyStub)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        HiLog::Error(LABEL, "Write [bundleName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(anonyStub)) {
        HiLog::Error(LABEL, "Write [anonyStub] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION_IN_STRING_IN_STRING_IN_IREMOTEOBJECT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_START_USING_PERMISSION_IN_STRING_IN_STRING_IN_IREMOTEOBJECT));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
ErrCode PrivacyManagerProxy::StopUsingPermission(
    const std::string& bundleName,
    const std::string& permissionName)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        HiLog::Error(LABEL, "Write [bundleName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(permissionName))) {
        HiLog::Error(LABEL, "Write [permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_USING_PERMISSION_IN_STRING_IN_STRING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IPrivacyManagerIpcCode::COMMAND_STOP_USING_PERMISSION_IN_STRING_IN_STRING));
        return errCode;
    }

    return ERR_OK;
}
#endif
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
