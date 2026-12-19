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

#include "access_token_manager_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace Security {
namespace AccessToken {
using namespace OHOS::Security::AccessToken;

ErrCode AccessTokenManagerProxy::VerifyAccessToken(
    uint32_t tokenID,
    const std::string& permissionName,
    int32_t& state)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_VERIFY_ACCESS_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_VERIFY_ACCESS_TOKEN));
        return errCode;
    }

    state = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetDefPermission(
    const std::string& permissionName,
    PermissionDefParcel& permissionDefResult)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_DEF_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_DEF_PERMISSION));
        return errCode;
    }

    std::unique_ptr<PermissionDefParcel> permissionDefResultInfo(reply.ReadParcelable<PermissionDefParcel>());
    if (permissionDefResultInfo != nullptr) {
        permissionDefResult = *permissionDefResultInfo;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetReqPermissions(
    uint32_t tokenID,
    std::vector<PermissionStatusParcel>& reqPermList,
    bool isSystemGrant)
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
    if (!data.WriteInt32(isSystemGrant ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSystemGrant] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REQ_PERMISSIONS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REQ_PERMISSIONS));
        return errCode;
    }

    int32_t reqPermListSize = reply.ReadInt32();
    if (reqPermListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < reqPermListSize; ++i1) {
        std::unique_ptr<PermissionStatusParcel> value1(reply.ReadParcelable<PermissionStatusParcel>());
        if (!value1) {
            HiLog::Error(LABEL, "Read [PermissionStatusParcel] failed!");
            return ERR_INVALID_DATA;
        }

        reqPermList.push_back(*value1);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionFlag(
    uint32_t tokenID,
    const std::string& permissionName,
    uint32_t& flag)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_FLAG));
        return errCode;
    }

    flag = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GrantPermission(
    uint32_t tokenID,
    const std::string& permissionName,
    uint32_t flag,
    int32_t updateFlag)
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
    if (!data.WriteUint32(flag)) {
        HiLog::Error(LABEL, "Write [flag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(updateFlag)) {
        HiLog::Error(LABEL, "Write [updateFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GRANT_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GRANT_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::RevokePermission(
    uint32_t tokenID,
    const std::string& permissionName,
    uint32_t flag,
    int32_t updateFlag,
    bool killProcess)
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
    if (!data.WriteUint32(flag)) {
        HiLog::Error(LABEL, "Write [flag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(updateFlag)) {
        HiLog::Error(LABEL, "Write [updateFlag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(killProcess ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [killProcess] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REVOKE_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REVOKE_PERMISSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::ClearUserGrantedPermissionState(
    uint32_t tokenID)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_GRANTED_PERMISSION_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_GRANTED_PERMISSION_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::AllocHapToken(
    const HapInfoParcel& hapInfo,
    const HapPolicyParcel& policyParcel,
    uint64_t& fullTokenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&hapInfo)) {
        HiLog::Error(LABEL, "Write [hapInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&policyParcel)) {
        HiLog::Error(LABEL, "Write [policyParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_ALLOC_HAP_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_ALLOC_HAP_TOKEN));
        return errCode;
    }

    fullTokenId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::DeleteToken(
    uint32_t tokenID,
    bool isTokenReserved)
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
    if (!data.WriteInt32(isTokenReserved ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isTokenReserved] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_TOKEN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::InitHapToken(
    const HapInfoParcel& info,
    const HapPolicyParcel& policy,
    uint64_t& fullTokenId,
    HapInfoCheckResultIdl& resultInfoIdl)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&info)) {
        HiLog::Error(LABEL, "Write [info] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&policy)) {
        HiLog::Error(LABEL, "Write [policy] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_INIT_HAP_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_INIT_HAP_TOKEN));
        return errCode;
    }

    fullTokenId = reply.ReadUint64();
    if (HapInfoCheckResultIdlBlockUnmarshalling(reply, resultInfoIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [resultInfoIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::SetPermissionRequestToggleStatus(
    const std::string& permissionName,
    uint32_t status,
    int32_t userID)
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
    if (!data.WriteUint32(status)) {
        HiLog::Error(LABEL, "Write [status] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERMISSION_REQUEST_TOGGLE_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERMISSION_REQUEST_TOGGLE_STATUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionRequestToggleStatus(
    const std::string& permissionName,
    uint32_t& status,
    int32_t userID)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_REQUEST_TOGGLE_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_REQUEST_TOGGLE_STATUS));
        return errCode;
    }

    status = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GrantPermissionForSpecifiedTime(
    uint32_t tokenID,
    const std::string& permissionName,
    uint32_t onceTime)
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
    if (!data.WriteUint32(onceTime)) {
        HiLog::Error(LABEL, "Write [onceTime] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GRANT_PERMISSION_FOR_SPECIFIED_TIME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GRANT_PERMISSION_FOR_SPECIFIED_TIME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::RequestAppPermOnSetting(
    uint32_t tokenID)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REQUEST_APP_PERM_ON_SETTING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REQUEST_APP_PERM_ON_SETTING));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::ClearUserGrantedPermStateByBundle(
    const std::string& bundleName)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_GRANTED_PERM_STATE_BY_BUNDLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_GRANTED_PERM_STATE_BY_BUNDLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetTokenType(
    uint32_t tokenID,
    int32_t& tokenType)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_TOKEN_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_TOKEN_TYPE));
        return errCode;
    }

    tokenType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetHapTokenID(
    int32_t userID,
    const std::string& bundleName,
    int32_t instIndex,
    uint64_t& fullTokenId)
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
    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        HiLog::Error(LABEL, "Write [bundleName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(instIndex)) {
        HiLog::Error(LABEL, "Write [instIndex] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_I_D), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_I_D));
        return errCode;
    }

    fullTokenId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::AllocLocalTokenID(
    const std::string& remoteDeviceID,
    uint32_t remoteTokenID,
    uint64_t& tokenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(remoteDeviceID))) {
        HiLog::Error(LABEL, "Write [remoteDeviceID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(remoteTokenID)) {
        HiLog::Error(LABEL, "Write [remoteTokenID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_ALLOC_LOCAL_TOKEN_I_D), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_ALLOC_LOCAL_TOKEN_I_D));
        return errCode;
    }

    tokenId = reply.ReadUint64();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetNativeTokenInfo(
    uint32_t tokenID,
    NativeTokenInfoParcel& nativeTokenInfoRes)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_NATIVE_TOKEN_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_NATIVE_TOKEN_INFO));
        return errCode;
    }

    std::unique_ptr<NativeTokenInfoParcel> nativeTokenInfoResInfo(reply.ReadParcelable<NativeTokenInfoParcel>());
    if (nativeTokenInfoResInfo != nullptr) {
        nativeTokenInfoRes = *nativeTokenInfoResInfo;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetHapTokenInfo(
    uint32_t tokenID,
    HapTokenInfoParcel& hapTokenInfoRes)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO));
        return errCode;
    }

    std::unique_ptr<HapTokenInfoParcel> hapTokenInfoResInfo(reply.ReadParcelable<HapTokenInfoParcel>());
    if (hapTokenInfoResInfo != nullptr) {
        hapTokenInfoRes = *hapTokenInfoResInfo;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::UpdateHapToken(
    uint64_t& fullTokenId,
    const UpdateHapInfoParamsIdl& infoIdl,
    const HapPolicyParcel& policyParcel,
    HapInfoCheckResultIdl& resultInfoIdl)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(fullTokenId)) {
        HiLog::Error(LABEL, "Write [fullTokenId] failed!");
        return ERR_INVALID_DATA;
    }
    if (UpdateHapInfoParamsIdlBlockMarshalling(data, infoIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Write [infoIdl] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&policyParcel)) {
        HiLog::Error(LABEL, "Write [policyParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_HAP_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_HAP_TOKEN));
        return errCode;
    }

    fullTokenId = reply.ReadUint64();
    if (HapInfoCheckResultIdlBlockUnmarshalling(reply, resultInfoIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [resultInfoIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetTokenIDByUserID(
    int32_t userID,
    std::vector<uint32_t>& tokenIdList)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_TOKEN_I_D_BY_USER_I_D), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_TOKEN_I_D_BY_USER_I_D));
        return errCode;
    }

    int32_t tokenIdListSize = reply.ReadInt32();
    if (tokenIdListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < tokenIdListSize; ++i2) {
        uint32_t value2 = reply.ReadUint32();
        tokenIdList.push_back(value2);
    }
    return ERR_OK;
}

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::GetHapTokenInfoFromRemote(
    uint32_t tokenID,
    HapTokenInfoForSyncParcel& hapSyncParcel)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_FROM_REMOTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_FROM_REMOTE));
        return errCode;
    }

    std::unique_ptr<HapTokenInfoForSyncParcel> hapSyncParcelInfo(reply.ReadParcelable<HapTokenInfoForSyncParcel>());
    if (hapSyncParcelInfo != nullptr) {
        hapSyncParcel = *hapSyncParcelInfo;
    }

    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::SetRemoteHapTokenInfo(
    const std::string& deviceID,
    const HapTokenInfoForSyncParcel& hapSyncParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceID))) {
        HiLog::Error(LABEL, "Write [deviceID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&hapSyncParcel)) {
        HiLog::Error(LABEL, "Write [hapSyncParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_REMOTE_HAP_TOKEN_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_REMOTE_HAP_TOKEN_INFO));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::DeleteRemoteToken(
    const std::string& deviceID,
    uint32_t tokenID)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceID))) {
        HiLog::Error(LABEL, "Write [deviceID] failed!");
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_REMOTE_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_REMOTE_TOKEN));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::DeleteRemoteDeviceTokens(
    const std::string& deviceID)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceID))) {
        HiLog::Error(LABEL, "Write [deviceID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_REMOTE_DEVICE_TOKENS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_REMOTE_DEVICE_TOKENS));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::GetRemoteNativeTokenID(
    const std::string& deviceID,
    uint32_t tokenID,
    uint32_t& tokenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceID))) {
        HiLog::Error(LABEL, "Write [deviceID] failed!");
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REMOTE_NATIVE_TOKEN_I_D), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REMOTE_NATIVE_TOKEN_I_D));
        return errCode;
    }

    tokenId = reply.ReadUint32();
    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::RegisterTokenSyncCallback(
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_TOKEN_SYNC_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_TOKEN_SYNC_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef TOKEN_SYNC_ENABLE
ErrCode AccessTokenManagerProxy::UnRegisterTokenSyncCallback()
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_TOKEN_SYNC_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_TOKEN_SYNC_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode AccessTokenManagerProxy::DumpTokenInfo(
    const AtmToolsParamInfoParcel& infoParcel,
    std::string& tokenInfo)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DUMP_TOKEN_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DUMP_TOKEN_INFO));
        return errCode;
    }

    tokenInfo = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetSelfPermissionsState(
    std::vector<PermissionListStateParcel>& permListParcel,
    PermissionGrantInfoParcel& infoParcel,
    int32_t& permOper)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (permListParcel.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permListParcel.size());
    for (auto it3 = permListParcel.begin(); it3 != permListParcel.end(); ++it3) {
        if (!data.WriteParcelable(&(*it3))) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SELF_PERMISSIONS_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SELF_PERMISSIONS_STATE));
        return errCode;
    }

    permListParcel.clear();
    int32_t permListParcelSize = reply.ReadInt32();
    if (permListParcelSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < permListParcelSize; ++i4) {
        std::unique_ptr<PermissionListStateParcel> value4(reply.ReadParcelable<PermissionListStateParcel>());
        if (!value4) {
            HiLog::Error(LABEL, "Read [PermissionListStateParcel] failed!");
            return ERR_INVALID_DATA;
        }

        permListParcel.push_back(*value4);
    }
    std::unique_ptr<PermissionGrantInfoParcel> infoParcelInfo(reply.ReadParcelable<PermissionGrantInfoParcel>());
    if (infoParcelInfo != nullptr) {
        infoParcel = *infoParcelInfo;
    }

    permOper = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionsStatus(
    uint32_t tokenID,
    std::vector<PermissionListStateParcel>& permListParcel)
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
    if (permListParcel.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permListParcel.size());
    for (auto it5 = permListParcel.begin(); it5 != permListParcel.end(); ++it5) {
        if (!data.WriteParcelable(&(*it5))) {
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSIONS_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSIONS_STATUS));
        return errCode;
    }

    permListParcel.clear();
    int32_t permListParcelSize = reply.ReadInt32();
    if (permListParcelSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < permListParcelSize; ++i6) {
        std::unique_ptr<PermissionListStateParcel> value6(reply.ReadParcelable<PermissionListStateParcel>());
        if (!value6) {
            HiLog::Error(LABEL, "Read [PermissionListStateParcel] failed!");
            return ERR_INVALID_DATA;
        }

        permListParcel.push_back(*value6);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::RegisterPermStateChangeCallback(
    const PermStateChangeScopeParcel& scope,
    const sptr<IRemoteObject>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&scope)) {
        HiLog::Error(LABEL, "Write [scope] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_PERM_STATE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_PERM_STATE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::UnRegisterPermStateChangeCallback(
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_PERM_STATE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_PERM_STATE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

#ifndef ATM_BUILD_VARIANT_USER_ENABLE
ErrCode AccessTokenManagerProxy::ReloadNativeTokenInfo()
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_RELOAD_NATIVE_TOKEN_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_RELOAD_NATIVE_TOKEN_INFO));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode AccessTokenManagerProxy::GetNativeTokenId(
    const std::string& processName,
    uint32_t& tokenID)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(processName))) {
        HiLog::Error(LABEL, "Write [processName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_NATIVE_TOKEN_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_NATIVE_TOKEN_ID));
        return errCode;
    }

    tokenID = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::SetPermDialogCap(
    const HapBaseInfoParcel& hapBaseInfoParcel,
    bool enable)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&hapBaseInfoParcel)) {
        HiLog::Error(LABEL, "Write [hapBaseInfoParcel] failed!");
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERM_DIALOG_CAP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERM_DIALOG_CAP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionUsedType(
    uint32_t tokenID,
    const std::string& permissionName,
    int32_t& permUsedType)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_USED_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_USED_TYPE));
        return errCode;
    }

    permUsedType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetVersion(
    uint32_t& version)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_VERSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_VERSION));
        return errCode;
    }

    version = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionManagerInfo(
    PermissionGrantInfoParcel& infoParcel)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_MANAGER_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_MANAGER_INFO));
        return errCode;
    }

    std::unique_ptr<PermissionGrantInfoParcel> infoParcelInfo(reply.ReadParcelable<PermissionGrantInfoParcel>());
    if (infoParcelInfo != nullptr) {
        infoParcel = *infoParcelInfo;
    }

    return ERR_OK;
}

#ifdef SUPPORT_MANAGE_USER_POLICY
ErrCode AccessTokenManagerProxy::SetUserPolicy(
    const std::vector<UserPermissionPolicyIdl>& userPermissionList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (userPermissionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(userPermissionList.size());
    for (auto it7 = userPermissionList.begin(); it7 != userPermissionList.end(); ++it7) {
        if (UserPermissionPolicyIdlBlockMarshalling(data, (*it7)) != ERR_NONE) {
            HiLog::Error(LABEL, "Write [(*it7)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_USER_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_USER_POLICY));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
ErrCode AccessTokenManagerProxy::ClearUserPolicy(
    const std::vector<std::string>& permissionList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (permissionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permissionList.size());
    for (auto it8 = permissionList.begin(); it8 != permissionList.end(); ++it8) {
        if (!data.WriteString16(Str8ToStr16((*it8)))) {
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_CLEAR_USER_POLICY));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
ErrCode AccessTokenManagerProxy::UpdatePolicyWhiteList(
    uint32_t tokenId,
    uint32_t permCode,
    int32_t type)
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
    if (!data.WriteUint32(permCode)) {
        HiLog::Error(LABEL, "Write [permCode] failed!");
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_POLICY_WHITE_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_POLICY_WHITE_LIST));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
ErrCode AccessTokenManagerProxy::GetPolicyWhiteList(
    uint32_t permCode,
    std::vector<uint32_t>& tokenIdList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(permCode)) {
        HiLog::Error(LABEL, "Write [permCode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_POLICY_WHITE_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_POLICY_WHITE_LIST));
        return errCode;
    }

    int32_t tokenIdListSize = reply.ReadInt32();
    if (tokenIdListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i9 = 0; i9 < tokenIdListSize; ++i9) {
        uint32_t value9 = reply.ReadUint32();
        tokenIdList.push_back(value9);
    }
    return ERR_OK;
}
#endif

ErrCode AccessTokenManagerProxy::GetHapTokenInfoExtension(
    uint32_t tokenID,
    HapTokenInfoParcel& hapTokenInfoRes,
    std::string& appID)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_EXTENSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_EXTENSION));
        return errCode;
    }

    std::unique_ptr<HapTokenInfoParcel> hapTokenInfoResInfo(reply.ReadParcelable<HapTokenInfoParcel>());
    if (hapTokenInfoResInfo != nullptr) {
        hapTokenInfoRes = *hapTokenInfoResInfo;
    }

    appID = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::RegisterSelfPermStateChangeCallback(
    const PermStateChangeScopeParcel& scope,
    const sptr<IRemoteObject>& cb)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&scope)) {
        HiLog::Error(LABEL, "Write [scope] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::UnRegisterSelfPermStateChangeCallback(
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UN_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetKernelPermissions(
    uint32_t tokenId,
    std::vector<PermissionWithValueIdl>& kernelPermIdlList)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_KERNEL_PERMISSIONS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_KERNEL_PERMISSIONS));
        return errCode;
    }

    int32_t kernelPermIdlListSize = reply.ReadInt32();
    if (kernelPermIdlListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i10 = 0; i10 < kernelPermIdlListSize; ++i10) {
        PermissionWithValueIdl value10;
        if (PermissionWithValueIdlBlockUnmarshalling(reply, value10) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value10] failed!");
            return ERR_INVALID_DATA;
        }
        kernelPermIdlList.push_back(value10);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetReqPermissionByName(
    uint32_t tokenId,
    const std::string& permissionName,
    std::string& value)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REQ_PERMISSION_BY_NAME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_REQ_PERMISSION_BY_NAME));
        return errCode;
    }

    value = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::InitCliToken(
    const CliInitInfoIdl& initInfoIdl,
    uint64_t& fullTokenId,
    std::vector<PermissionWithValueIdl>& kernelPermIdlList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (CliInitInfoIdlBlockMarshalling(data, initInfoIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Write [initInfoIdl] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_INIT_CLI_TOKEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_INIT_CLI_TOKEN));
        return errCode;
    }

    fullTokenId = reply.ReadUint64();
    int32_t kernelPermIdlListSize = reply.ReadInt32();
    if (kernelPermIdlListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i11 = 0; i11 < kernelPermIdlListSize; ++i11) {
        PermissionWithValueIdl value11;
        if (PermissionWithValueIdlBlockUnmarshalling(reply, value11) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value11] failed!");
            return ERR_INVALID_DATA;
        }
        kernelPermIdlList.push_back(value11);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::DeleteToolTokenByPid(
    int32_t pid)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_TOOL_TOKEN_BY_PID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_DELETE_TOOL_TOKEN_BY_PID));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetHostTokenId(
    uint32_t toolTokenId,
    uint32_t& hostTokenId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(toolTokenId)) {
        HiLog::Error(LABEL, "Write [toolTokenId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HOST_TOKEN_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HOST_TOKEN_ID));
        return errCode;
    }

    hostTokenId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::VerifyAccessToken(
    uint32_t tokenID,
    const std::vector<std::string>& permissionList,
    std::vector<int32_t>& permStateList)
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
    if (permissionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permissionList.size());
    for (auto it12 = permissionList.begin(); it12 != permissionList.end(); ++it12) {
        if (!data.WriteString16(Str8ToStr16((*it12)))) {
            HiLog::Error(LABEL, "Write [(*it12)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_VERIFY_ACCESS_TOKEN_IN_UNSIGNED_INT_IN_LIST_STRING_OUT_LIST_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_VERIFY_ACCESS_TOKEN_IN_UNSIGNED_INT_IN_LIST_STRING_OUT_LIST_INT));
        return errCode;
    }

    int32_t permStateListSize = reply.ReadInt32();
    if (permStateListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i13 = 0; i13 < permStateListSize; ++i13) {
        int32_t value13 = reply.ReadInt32();
        permStateList.push_back(value13);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetSelfPermissionStatus(
    const std::string& permissionName,
    int32_t& status)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SELF_PERMISSION_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SELF_PERMISSION_STATUS));
        return errCode;
    }

    status = reply.ReadInt32();
    return ERR_OK;
}

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
ErrCode AccessTokenManagerProxy::RegisterSecCompEnhance(
    const SecCompEnhanceDataParcel& enhanceParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&enhanceParcel)) {
        HiLog::Error(LABEL, "Write [enhanceParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_REGISTER_SEC_COMP_ENHANCE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
ErrCode AccessTokenManagerProxy::UpdateSecCompEnhance(
    int32_t pid,
    uint32_t seqNum)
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
    if (!data.WriteUint32(seqNum)) {
        HiLog::Error(LABEL, "Write [seqNum] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_SEC_COMP_ENHANCE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_UPDATE_SEC_COMP_ENHANCE));
        return errCode;
    }

    return ERR_OK;
}
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
ErrCode AccessTokenManagerProxy::GetSecCompEnhance(
    int32_t pid,
    SecCompEnhanceDataParcel& enhanceParcel)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SEC_COMP_ENHANCE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SEC_COMP_ENHANCE));
        return errCode;
    }

    std::unique_ptr<SecCompEnhanceDataParcel> enhanceParcelInfo(reply.ReadParcelable<SecCompEnhanceDataParcel>());
    if (enhanceParcelInfo != nullptr) {
        enhanceParcel = *enhanceParcelInfo;
    }

    return ERR_OK;
}
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
ErrCode AccessTokenManagerProxy::StoreSecCompEnhanceKey(
    const SecCompEnhanceKeyParcel& enhanceKeyParcel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&enhanceKeyParcel)) {
        HiLog::Error(LABEL, "Write [enhanceKeyParcel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_STORE_SEC_COMP_ENHANCE_KEY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_STORE_SEC_COMP_ENHANCE_KEY));
        return errCode;
    }

    return ERR_OK;
}
#endif

ErrCode AccessTokenManagerProxy::SetPermissionStatusWithPolicy(
    uint32_t tokenID,
    const std::vector<std::string>& permissionList,
    int32_t status,
    uint32_t flag)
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
    if (permissionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permissionList.size());
    for (auto it14 = permissionList.begin(); it14 != permissionList.end(); ++it14) {
        if (!data.WriteString16(Str8ToStr16((*it14)))) {
            HiLog::Error(LABEL, "Write [(*it14)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(status)) {
        HiLog::Error(LABEL, "Write [status] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(flag)) {
        HiLog::Error(LABEL, "Write [flag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERMISSION_STATUS_WITH_POLICY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_SET_PERMISSION_STATUS_WITH_POLICY));
        return errCode;
    }

    return ERR_OK;
}

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
ErrCode AccessTokenManagerProxy::GetSecCompEnhanceKey(
    SecCompEnhanceKeyParcel& enhanceKeyParcel)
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
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SEC_COMP_ENHANCE_KEY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_SEC_COMP_ENHANCE_KEY));
        return errCode;
    }

    std::unique_ptr<SecCompEnhanceKeyParcel> enhanceKeyParcelInfo(reply.ReadParcelable<SecCompEnhanceKeyParcel>());
    if (enhanceKeyParcelInfo != nullptr) {
        enhanceKeyParcel = *enhanceKeyParcelInfo;
    }

    return ERR_OK;
}
#endif

ErrCode AccessTokenManagerProxy::GetHapTokenInfo(
    uint32_t tokenID,
    HapTokenInfoCompatIdl& hapTokenInfoIdl)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_IN_UNSIGNED_INT_OUT_HAPTOKENINFOCOMPATIDL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_HAP_TOKEN_INFO_IN_UNSIGNED_INT_OUT_HAPTOKENINFOCOMPATIDL));
        return errCode;
    }

    if (HapTokenInfoCompatIdlBlockUnmarshalling(reply, hapTokenInfoIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [hapTokenInfoIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionCode(
    const std::string& permission,
    uint32_t& permCode)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(permission))) {
        HiLog::Error(LABEL, "Write [permission] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_CODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_CODE));
        return errCode;
    }

    permCode = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::QueryStatusByPermission(
    const std::vector<uint32_t>& permCodeList,
    std::vector<PermissionStatusIdl>& permissionInfoList,
    bool onlyHap)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (permCodeList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permCodeList.size());
    for (auto it15 = permCodeList.begin(); it15 != permCodeList.end(); ++it15) {
        if (!data.WriteUint32((*it15))) {
            HiLog::Error(LABEL, "Write [(*it15)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(onlyHap ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [onlyHap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_QUERY_STATUS_BY_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_QUERY_STATUS_BY_PERMISSION));
        return errCode;
    }

    int32_t permissionInfoListSize = reply.ReadInt32();
    if (permissionInfoListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i16 = 0; i16 < permissionInfoListSize; ++i16) {
        PermissionStatusIdl value16;
        if (PermissionStatusIdlBlockUnmarshalling(reply, value16) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value16] failed!");
            return ERR_INVALID_DATA;
        }
        permissionInfoList.push_back(value16);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::QueryStatusByTokenID(
    const std::vector<uint32_t>& tokenIDList,
    std::vector<PermissionStatusIdl>& permissionInfoList)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (tokenIDList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(tokenIDList.size());
    for (auto it17 = tokenIDList.begin(); it17 != tokenIDList.end(); ++it17) {
        if (!data.WriteUint32((*it17))) {
            HiLog::Error(LABEL, "Write [(*it17)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_QUERY_STATUS_BY_TOKEN_I_D), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_QUERY_STATUS_BY_TOKEN_I_D));
        return errCode;
    }

    int32_t permissionInfoListSize = reply.ReadInt32();
    if (permissionInfoListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i18 = 0; i18 < permissionInfoListSize; ++i18) {
        PermissionStatusIdl value18;
        if (PermissionStatusIdlBlockUnmarshalling(reply, value18) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value18] failed!");
            return ERR_INVALID_DATA;
        }
        permissionInfoList.push_back(value18);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetCliPermissionRequestInfo(
    const std::string& agentID,
    const std::vector<CliInfoIdl>& cliInfoList,
    PermissionDialogResultIdl& resultIdl)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(agentID))) {
        HiLog::Error(LABEL, "Write [agentID] failed!");
        return ERR_INVALID_DATA;
    }
    if (cliInfoList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(cliInfoList.size());
    for (auto it19 = cliInfoList.begin(); it19 != cliInfoList.end(); ++it19) {
        if (CliInfoIdlBlockMarshalling(data, (*it19)) != ERR_NONE) {
            HiLog::Error(LABEL, "Write [(*it19)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_CLI_PERMISSION_REQUEST_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_CLI_PERMISSION_REQUEST_INFO));
        return errCode;
    }

    if (PermissionDialogResultIdlBlockUnmarshalling(reply, resultIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [resultIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetPermissionStatusDetails(
    uint32_t tokenID,
    const std::vector<std::string>& permissionList,
    std::vector<PermissionStatusDetailIdl>& resultList)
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
    if (permissionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(permissionList.size());
    for (auto it20 = permissionList.begin(); it20 != permissionList.end(); ++it20) {
        if (!data.WriteString16(Str8ToStr16((*it20)))) {
            HiLog::Error(LABEL, "Write [(*it20)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_STATUS_DETAILS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_PERMISSION_STATUS_DETAILS));
        return errCode;
    }

    int32_t resultListSize = reply.ReadInt32();
    if (resultListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i21 = 0; i21 < resultListSize; ++i21) {
        PermissionStatusDetailIdl value21;
        if (PermissionStatusDetailIdlBlockUnmarshalling(reply, value21) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value21] failed!");
            return ERR_INVALID_DATA;
        }
        resultList.push_back(value21);
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GetCliPermissions(
    uint32_t hostTokenID,
    const std::string& agentID,
    const std::vector<CliInfoIdl>& cliInfoList,
    CliPermissionsResultIdl& resultIdl)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(hostTokenID)) {
        HiLog::Error(LABEL, "Write [hostTokenID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(agentID))) {
        HiLog::Error(LABEL, "Write [agentID] failed!");
        return ERR_INVALID_DATA;
    }
    if (cliInfoList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(cliInfoList.size());
    for (auto it22 = cliInfoList.begin(); it22 != cliInfoList.end(); ++it22) {
        if (CliInfoIdlBlockMarshalling(data, (*it22)) != ERR_NONE) {
            HiLog::Error(LABEL, "Write [(*it22)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_CLI_PERMISSIONS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GET_CLI_PERMISSIONS));
        return errCode;
    }

    if (CliPermissionsResultIdlBlockUnmarshalling(reply, resultIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [resultIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::GenerateCliAuthResult(
    uint32_t hostTokenID,
    const std::string& agentID,
    const std::vector<CliAuthInfoIdl>& authInfoList,
    ToolAuthResultIdl& resultIdl)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(hostTokenID)) {
        HiLog::Error(LABEL, "Write [hostTokenID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(agentID))) {
        HiLog::Error(LABEL, "Write [agentID] failed!");
        return ERR_INVALID_DATA;
    }
    if (authInfoList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(authInfoList.size());
    for (auto it23 = authInfoList.begin(); it23 != authInfoList.end(); ++it23) {
        if (CliAuthInfoIdlBlockMarshalling(data, (*it23)) != ERR_NONE) {
            HiLog::Error(LABEL, "Write [(*it23)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GENERATE_CLI_AUTH_RESULT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_GENERATE_CLI_AUTH_RESULT));
        return errCode;
    }

    if (ToolAuthResultIdlBlockUnmarshalling(reply, resultIdl) != ERR_NONE) {
        HiLog::Error(LABEL, "Read [resultIdl] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AccessTokenManagerProxy::IsSupportPermission(
    const std::string& permission,
    bool& isSupported)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(permission))) {
        HiLog::Error(LABEL, "Write [permission] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_IS_SUPPORT_PERMISSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAccessTokenManagerIpcCode::COMMAND_IS_SUPPORT_PERMISSION));
        return errCode;
    }

    isSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
