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

#ifndef OHOS_SECURITY_ACCESSTOKEN_IACCESSTOKENMANAGER_H
#define OHOS_SECURITY_ACCESSTOKEN_IACCESSTOKENMANAGER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "atm_tools_param_info_parcel.h"
#include "hap_base_info_parcel.h"
#include "hap_info_parcel.h"
#include "hap_policy_parcel.h"
#include "hap_token_info_for_sync_parcel.h"
#include "hap_token_info_parcel.h"
#include "hilog/log.h"
#include "idl_common.h"
#include "native_token_info_parcel.h"
#include "perm_state_change_scope_parcel.h"
#include "permission_def_parcel.h"
#include "permission_grant_info_parcel.h"
#include "permission_list_state_parcel.h"
#include "permission_status_parcel.h"
#include "sec_comp_enhance_data_parcel.h"
#include "sec_comp_enhance_key_parcel.h"

using OHOS::Security::AccessToken::PermissionDefParcel;
using OHOS::Security::AccessToken::PermissionStatusParcel;
using OHOS::Security::AccessToken::PermissionListStateParcel;
using OHOS::Security::AccessToken::PermissionGrantInfoParcel;
using OHOS::Security::AccessToken::HapInfoParcel;
using OHOS::Security::AccessToken::HapPolicyParcel;
using OHOS::Security::AccessToken::NativeTokenInfoParcel;
using OHOS::Security::AccessToken::HapTokenInfoParcel;
using OHOS::Security::AccessToken::PermStateChangeScopeParcel;
using OHOS::Security::AccessToken::HapTokenInfoForSyncParcel;
using OHOS::Security::AccessToken::HapBaseInfoParcel;
using OHOS::Security::AccessToken::AtmToolsParamInfoParcel;
using OHOS::Security::AccessToken::SecCompEnhanceDataParcel;
using OHOS::Security::AccessToken::SecCompEnhanceKeyParcel;

namespace OHOS {
namespace Security {
namespace AccessToken {
using namespace OHOS::Security::AccessToken;

enum class IAccessTokenManagerIpcCode {
    COMMAND_VERIFY_ACCESS_TOKEN = 1,
    COMMAND_GET_DEF_PERMISSION = 2,
    COMMAND_GET_REQ_PERMISSIONS = 3,
    COMMAND_GET_PERMISSION_FLAG = 4,
    COMMAND_GRANT_PERMISSION = 5,
    COMMAND_REVOKE_PERMISSION = 6,
    COMMAND_CLEAR_USER_GRANTED_PERMISSION_STATE = 7,
    COMMAND_ALLOC_HAP_TOKEN = 8,
    COMMAND_DELETE_TOKEN = 9,
    COMMAND_INIT_HAP_TOKEN = 10,
    COMMAND_SET_PERMISSION_REQUEST_TOGGLE_STATUS = 11,
    COMMAND_GET_PERMISSION_REQUEST_TOGGLE_STATUS = 12,
    COMMAND_GRANT_PERMISSION_FOR_SPECIFIED_TIME = 13,
    COMMAND_REQUEST_APP_PERM_ON_SETTING = 14,
    COMMAND_CLEAR_USER_GRANTED_PERM_STATE_BY_BUNDLE = 15,
    COMMAND_GET_TOKEN_TYPE = 16,
    COMMAND_GET_HAP_TOKEN_I_D = 18,
    COMMAND_ALLOC_LOCAL_TOKEN_I_D = 19,
    COMMAND_GET_NATIVE_TOKEN_INFO = 20,
    COMMAND_GET_HAP_TOKEN_INFO = 21,
    COMMAND_UPDATE_HAP_TOKEN = 22,
    COMMAND_GET_TOKEN_I_D_BY_USER_I_D = 23,
    COMMAND_GET_HAP_TOKEN_INFO_FROM_REMOTE = 32,
    COMMAND_SET_REMOTE_HAP_TOKEN_INFO = 34,
    COMMAND_DELETE_REMOTE_TOKEN = 36,
    COMMAND_DELETE_REMOTE_DEVICE_TOKENS = 37,
    COMMAND_GET_REMOTE_NATIVE_TOKEN_I_D = 38,
    COMMAND_REGISTER_TOKEN_SYNC_CALLBACK = 39,
    COMMAND_UN_REGISTER_TOKEN_SYNC_CALLBACK = 40,
    COMMAND_DUMP_TOKEN_INFO = 48,
    COMMAND_GET_SELF_PERMISSIONS_STATE = 49,
    COMMAND_GET_PERMISSIONS_STATUS = 50,
    COMMAND_REGISTER_PERM_STATE_CHANGE_CALLBACK = 51,
    COMMAND_UN_REGISTER_PERM_STATE_CHANGE_CALLBACK = 52,
    COMMAND_RELOAD_NATIVE_TOKEN_INFO = 53,
    COMMAND_GET_NATIVE_TOKEN_ID = 54,
    COMMAND_SET_PERM_DIALOG_CAP = 55,
    COMMAND_GET_PERMISSION_USED_TYPE = 56,
    COMMAND_GET_VERSION = 58,
    COMMAND_GET_PERMISSION_MANAGER_INFO = 59,
    COMMAND_SET_USER_POLICY = 60,
    COMMAND_CLEAR_USER_POLICY = 61,
    COMMAND_UPDATE_POLICY_WHITE_LIST = 62,
    COMMAND_GET_POLICY_WHITE_LIST = 63,
    COMMAND_GET_HAP_TOKEN_INFO_EXTENSION = 64,
    COMMAND_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK = 65,
    COMMAND_UN_REGISTER_SELF_PERM_STATE_CHANGE_CALLBACK = 66,
    COMMAND_GET_KERNEL_PERMISSIONS = 67,
    COMMAND_GET_REQ_PERMISSION_BY_NAME = 68,
    COMMAND_INIT_CLI_TOKEN = 69,
    COMMAND_DELETE_TOOL_TOKEN_BY_PID = 71,
    COMMAND_GET_HOST_TOKEN_ID = 74,
    COMMAND_VERIFY_ACCESS_TOKEN_IN_UNSIGNED_INT_IN_LIST_STRING_OUT_LIST_INT = 80,
    COMMAND_GET_SELF_PERMISSION_STATUS = 81,
    COMMAND_REGISTER_SEC_COMP_ENHANCE = 101,
    COMMAND_UPDATE_SEC_COMP_ENHANCE = 102,
    COMMAND_GET_SEC_COMP_ENHANCE = 103,
    COMMAND_STORE_SEC_COMP_ENHANCE_KEY = 104,
    COMMAND_SET_PERMISSION_STATUS_WITH_POLICY = 105,
    COMMAND_GET_SEC_COMP_ENHANCE_KEY = 107,
    COMMAND_GET_HAP_TOKEN_INFO_IN_UNSIGNED_INT_OUT_HAPTOKENINFOCOMPATIDL = 200,
    COMMAND_GET_PERMISSION_CODE = 201,
    COMMAND_QUERY_STATUS_BY_PERMISSION = 202,
    COMMAND_QUERY_STATUS_BY_TOKEN_I_D = 203,
    COMMAND_GET_CLI_PERMISSION_REQUEST_INFO = 204,
    COMMAND_GET_PERMISSION_STATUS_DETAILS = 205,
    COMMAND_GET_CLI_PERMISSIONS = 206,
    COMMAND_GENERATE_CLI_AUTH_RESULT = 208,
    COMMAND_IS_SUPPORT_PERMISSION = 210,
};

class IAccessTokenManager : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.Security.AccessToken.IAccessTokenManager");

    virtual ErrCode VerifyAccessToken(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t& state) = 0;

    virtual ErrCode GetDefPermission(
        const std::string& permissionName,
        PermissionDefParcel& permissionDefResult) = 0;

    virtual ErrCode GetReqPermissions(
        uint32_t tokenID,
        std::vector<PermissionStatusParcel>& reqPermList,
        bool isSystemGrant) = 0;

    virtual ErrCode GetPermissionFlag(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t& flag) = 0;

    virtual ErrCode GrantPermission(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t flag,
        int32_t updateFlag) = 0;

    virtual ErrCode RevokePermission(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t flag,
        int32_t updateFlag,
        bool killProcess) = 0;

    virtual ErrCode ClearUserGrantedPermissionState(
        uint32_t tokenID) = 0;

    virtual ErrCode AllocHapToken(
        const HapInfoParcel& hapInfo,
        const HapPolicyParcel& policyParcel,
        uint64_t& fullTokenId) = 0;

    virtual ErrCode DeleteToken(
        uint32_t tokenID,
        bool isTokenReserved) = 0;

    virtual ErrCode InitHapToken(
        const HapInfoParcel& info,
        const HapPolicyParcel& policy,
        uint64_t& fullTokenId,
        HapInfoCheckResultIdl& resultInfoIdl) = 0;

    virtual ErrCode SetPermissionRequestToggleStatus(
        const std::string& permissionName,
        uint32_t status,
        int32_t userID) = 0;

    virtual ErrCode GetPermissionRequestToggleStatus(
        const std::string& permissionName,
        uint32_t& status,
        int32_t userID) = 0;

    virtual ErrCode GrantPermissionForSpecifiedTime(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t onceTime) = 0;

    virtual ErrCode RequestAppPermOnSetting(
        uint32_t tokenID) = 0;

    virtual ErrCode ClearUserGrantedPermStateByBundle(
        const std::string& bundleName) = 0;

    virtual ErrCode GetTokenType(
        uint32_t tokenID,
        int32_t& tokenType) = 0;

    virtual ErrCode GetHapTokenID(
        int32_t userID,
        const std::string& bundleName,
        int32_t instIndex,
        uint64_t& fullTokenId) = 0;

    virtual ErrCode AllocLocalTokenID(
        const std::string& remoteDeviceID,
        uint32_t remoteTokenID,
        uint64_t& tokenId) = 0;

    virtual ErrCode GetNativeTokenInfo(
        uint32_t tokenID,
        NativeTokenInfoParcel& nativeTokenInfoRes) = 0;

    virtual ErrCode GetHapTokenInfo(
        uint32_t tokenID,
        HapTokenInfoParcel& hapTokenInfoRes) = 0;

    virtual ErrCode UpdateHapToken(
        uint64_t& fullTokenId,
        const UpdateHapInfoParamsIdl& infoIdl,
        const HapPolicyParcel& policyParcel,
        HapInfoCheckResultIdl& resultInfoIdl) = 0;

    virtual ErrCode GetTokenIDByUserID(
        int32_t userID,
        std::vector<uint32_t>& tokenIdList) = 0;

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode GetHapTokenInfoFromRemote(
        uint32_t tokenID,
        HapTokenInfoForSyncParcel& hapSyncParcel) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode SetRemoteHapTokenInfo(
        const std::string& deviceID,
        const HapTokenInfoForSyncParcel& hapSyncParcel) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode DeleteRemoteToken(
        const std::string& deviceID,
        uint32_t tokenID) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode DeleteRemoteDeviceTokens(
        const std::string& deviceID) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode GetRemoteNativeTokenID(
        const std::string& deviceID,
        uint32_t tokenID,
        uint32_t& tokenId) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode RegisterTokenSyncCallback(
        const sptr<IRemoteObject>& cb) = 0;
#endif

#ifdef TOKEN_SYNC_ENABLE
    virtual ErrCode UnRegisterTokenSyncCallback() = 0;
#endif

    virtual ErrCode DumpTokenInfo(
        const AtmToolsParamInfoParcel& infoParcel,
        std::string& tokenInfo) = 0;

    virtual ErrCode GetSelfPermissionsState(
        std::vector<PermissionListStateParcel>& permListParcel,
        PermissionGrantInfoParcel& infoParcel,
        int32_t& permOper) = 0;

    virtual ErrCode GetPermissionsStatus(
        uint32_t tokenID,
        std::vector<PermissionListStateParcel>& permListParcel) = 0;

    virtual ErrCode RegisterPermStateChangeCallback(
        const PermStateChangeScopeParcel& scope,
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode UnRegisterPermStateChangeCallback(
        const sptr<IRemoteObject>& cb) = 0;

#ifndef ATM_BUILD_VARIANT_USER_ENABLE
    virtual ErrCode ReloadNativeTokenInfo() = 0;
#endif

    virtual ErrCode GetNativeTokenId(
        const std::string& processName,
        uint32_t& tokenID) = 0;

    virtual ErrCode SetPermDialogCap(
        const HapBaseInfoParcel& hapBaseInfoParcel,
        bool enable) = 0;

    virtual ErrCode GetPermissionUsedType(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t& permUsedType) = 0;

    virtual ErrCode GetVersion(
        uint32_t& version) = 0;

    virtual ErrCode GetPermissionManagerInfo(
        PermissionGrantInfoParcel& infoParcel) = 0;

#ifdef SUPPORT_MANAGE_USER_POLICY
    virtual ErrCode SetUserPolicy(
        const std::vector<UserPermissionPolicyIdl>& userPermissionList) = 0;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    virtual ErrCode ClearUserPolicy(
        const std::vector<std::string>& permissionList) = 0;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    virtual ErrCode UpdatePolicyWhiteList(
        uint32_t tokenId,
        uint32_t permCode,
        int32_t type) = 0;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    virtual ErrCode GetPolicyWhiteList(
        uint32_t permCode,
        std::vector<uint32_t>& tokenIdList) = 0;
#endif

    virtual ErrCode GetHapTokenInfoExtension(
        uint32_t tokenID,
        HapTokenInfoParcel& hapTokenInfoRes,
        std::string& appID) = 0;

    virtual ErrCode RegisterSelfPermStateChangeCallback(
        const PermStateChangeScopeParcel& scope,
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode UnRegisterSelfPermStateChangeCallback(
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode GetKernelPermissions(
        uint32_t tokenId,
        std::vector<PermissionWithValueIdl>& kernelPermIdlList) = 0;

    virtual ErrCode GetReqPermissionByName(
        uint32_t tokenId,
        const std::string& permissionName,
        std::string& value) = 0;

    virtual ErrCode InitCliToken(
        const CliInitInfoIdl& initInfoIdl,
        uint64_t& fullTokenId,
        std::vector<PermissionWithValueIdl>& kernelPermIdlList) = 0;

    virtual ErrCode DeleteToolTokenByPid(
        int32_t pid) = 0;

    virtual ErrCode GetHostTokenId(
        uint32_t toolTokenId,
        uint32_t& hostTokenId) = 0;

    virtual ErrCode VerifyAccessToken(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        std::vector<int32_t>& permStateList) = 0;

    virtual ErrCode GetSelfPermissionStatus(
        const std::string& permissionName,
        int32_t& status) = 0;

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    virtual ErrCode RegisterSecCompEnhance(
        const SecCompEnhanceDataParcel& enhanceParcel) = 0;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    virtual ErrCode UpdateSecCompEnhance(
        int32_t pid,
        uint32_t seqNum) = 0;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    virtual ErrCode GetSecCompEnhance(
        int32_t pid,
        SecCompEnhanceDataParcel& enhanceParcel) = 0;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    virtual ErrCode StoreSecCompEnhanceKey(
        const SecCompEnhanceKeyParcel& enhanceKeyParcel) = 0;
#endif

    virtual ErrCode SetPermissionStatusWithPolicy(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        int32_t status,
        uint32_t flag) = 0;

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    virtual ErrCode GetSecCompEnhanceKey(
        SecCompEnhanceKeyParcel& enhanceKeyParcel) = 0;
#endif

    virtual ErrCode GetHapTokenInfo(
        uint32_t tokenID,
        HapTokenInfoCompatIdl& hapTokenInfoIdl) = 0;

    virtual ErrCode GetPermissionCode(
        const std::string& permission,
        uint32_t& permCode) = 0;

    virtual ErrCode QueryStatusByPermission(
        const std::vector<uint32_t>& permCodeList,
        std::vector<PermissionStatusIdl>& permissionInfoList,
        bool onlyHap) = 0;

    virtual ErrCode QueryStatusByTokenID(
        const std::vector<uint32_t>& tokenIDList,
        std::vector<PermissionStatusIdl>& permissionInfoList) = 0;

    virtual ErrCode GetCliPermissionRequestInfo(
        const std::string& agentID,
        const std::vector<CliInfoIdl>& cliInfoList,
        PermissionDialogResultIdl& resultIdl) = 0;

    virtual ErrCode GetPermissionStatusDetails(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        std::vector<PermissionStatusDetailIdl>& resultList) = 0;

    virtual ErrCode GetCliPermissions(
        uint32_t hostTokenID,
        const std::string& agentID,
        const std::vector<CliInfoIdl>& cliInfoList,
        CliPermissionsResultIdl& resultIdl) = 0;

    virtual ErrCode GenerateCliAuthResult(
        uint32_t hostTokenID,
        const std::string& agentID,
        const std::vector<CliAuthInfoIdl>& authInfoList,
        ToolAuthResultIdl& resultIdl) = 0;

    virtual ErrCode IsSupportPermission(
        const std::string& permission,
        bool& isSupported) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD005A01, "ATM"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // OHOS_SECURITY_ACCESSTOKEN_IACCESSTOKENMANAGER_H

