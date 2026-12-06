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

#ifndef OHOS_SECURITY_ACCESSTOKEN_ACCESSTOKENMANAGERPROXY_H
#define OHOS_SECURITY_ACCESSTOKEN_ACCESSTOKENMANAGERPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "iaccess_token_manager.h"

namespace OHOS {
namespace Security {
namespace AccessToken {
using namespace OHOS::Security::AccessToken;

class AccessTokenManagerProxy : public IRemoteProxy<IAccessTokenManager> {
public:
    explicit AccessTokenManagerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAccessTokenManager>(remote)
    {}

    virtual ~AccessTokenManagerProxy()
    {}

    ErrCode VerifyAccessToken(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t& state) override;

    ErrCode GetDefPermission(
        const std::string& permissionName,
        PermissionDefParcel& permissionDefResult) override;

    ErrCode GetReqPermissions(
        uint32_t tokenID,
        std::vector<PermissionStatusParcel>& reqPermList,
        bool isSystemGrant) override;

    ErrCode GetPermissionFlag(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t& flag) override;

    ErrCode GrantPermission(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t flag,
        int32_t updateFlag) override;

    ErrCode RevokePermission(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t flag,
        int32_t updateFlag,
        bool killProcess) override;

    ErrCode ClearUserGrantedPermissionState(
        uint32_t tokenID) override;

    ErrCode AllocHapToken(
        const HapInfoParcel& hapInfo,
        const HapPolicyParcel& policyParcel,
        uint64_t& fullTokenId) override;

    ErrCode DeleteToken(
        uint32_t tokenID,
        bool isTokenReserved) override;

    ErrCode InitHapToken(
        const HapInfoParcel& info,
        const HapPolicyParcel& policy,
        uint64_t& fullTokenId,
        HapInfoCheckResultIdl& resultInfoIdl) override;

    ErrCode SetPermissionRequestToggleStatus(
        const std::string& permissionName,
        uint32_t status,
        int32_t userID) override;

    ErrCode GetPermissionRequestToggleStatus(
        const std::string& permissionName,
        uint32_t& status,
        int32_t userID) override;

    ErrCode GrantPermissionForSpecifiedTime(
        uint32_t tokenID,
        const std::string& permissionName,
        uint32_t onceTime) override;

    ErrCode RequestAppPermOnSetting(
        uint32_t tokenID) override;

    ErrCode ClearUserGrantedPermStateByBundle(
        const std::string& bundleName) override;

    ErrCode GetTokenType(
        uint32_t tokenID,
        int32_t& tokenType) override;

    ErrCode GetHapTokenID(
        int32_t userID,
        const std::string& bundleName,
        int32_t instIndex,
        uint64_t& fullTokenId) override;

    ErrCode AllocLocalTokenID(
        const std::string& remoteDeviceID,
        uint32_t remoteTokenID,
        uint64_t& tokenId) override;

    ErrCode GetNativeTokenInfo(
        uint32_t tokenID,
        NativeTokenInfoParcel& nativeTokenInfoRes) override;

    ErrCode GetHapTokenInfo(
        uint32_t tokenID,
        HapTokenInfoParcel& hapTokenInfoRes) override;

    ErrCode UpdateHapToken(
        uint64_t& fullTokenId,
        const UpdateHapInfoParamsIdl& infoIdl,
        const HapPolicyParcel& policyParcel,
        HapInfoCheckResultIdl& resultInfoIdl) override;

    ErrCode GetTokenIDByUserID(
        int32_t userID,
        std::vector<uint32_t>& tokenIdList) override;

#ifdef TOKEN_SYNC_ENABLE
    ErrCode GetHapTokenInfoFromRemote(
        uint32_t tokenID,
        HapTokenInfoForSyncParcel& hapSyncParcel) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode SetRemoteHapTokenInfo(
        const std::string& deviceID,
        const HapTokenInfoForSyncParcel& hapSyncParcel) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode DeleteRemoteToken(
        const std::string& deviceID,
        uint32_t tokenID) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode DeleteRemoteDeviceTokens(
        const std::string& deviceID) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode GetRemoteNativeTokenID(
        const std::string& deviceID,
        uint32_t tokenID,
        uint32_t& tokenId) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode RegisterTokenSyncCallback(
        const sptr<IRemoteObject>& cb) override;
#endif

#ifdef TOKEN_SYNC_ENABLE
    ErrCode UnRegisterTokenSyncCallback() override;
#endif

    ErrCode DumpTokenInfo(
        const AtmToolsParamInfoParcel& infoParcel,
        std::string& tokenInfo) override;

    ErrCode GetSelfPermissionsState(
        std::vector<PermissionListStateParcel>& permListParcel,
        PermissionGrantInfoParcel& infoParcel,
        int32_t& permOper) override;

    ErrCode GetPermissionsStatus(
        uint32_t tokenID,
        std::vector<PermissionListStateParcel>& permListParcel) override;

    ErrCode RegisterPermStateChangeCallback(
        const PermStateChangeScopeParcel& scope,
        const sptr<IRemoteObject>& cb) override;

    ErrCode UnRegisterPermStateChangeCallback(
        const sptr<IRemoteObject>& cb) override;

#ifndef ATM_BUILD_VARIANT_USER_ENABLE
    ErrCode ReloadNativeTokenInfo() override;
#endif

    ErrCode GetNativeTokenId(
        const std::string& processName,
        uint32_t& tokenID) override;

    ErrCode SetPermDialogCap(
        const HapBaseInfoParcel& hapBaseInfoParcel,
        bool enable) override;

    ErrCode GetPermissionUsedType(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t& permUsedType) override;

    ErrCode GetVersion(
        uint32_t& version) override;

    ErrCode GetPermissionManagerInfo(
        PermissionGrantInfoParcel& infoParcel) override;

#ifdef SUPPORT_MANAGE_USER_POLICY
    ErrCode SetUserPolicy(
        const std::vector<UserPermissionPolicyIdl>& userPermissionList) override;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    ErrCode ClearUserPolicy(
        const std::vector<std::string>& permissionList) override;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    ErrCode UpdatePolicyWhiteList(
        uint32_t tokenId,
        uint32_t permCode,
        int32_t type) override;
#endif

#ifdef SUPPORT_MANAGE_USER_POLICY
    ErrCode GetPolicyWhiteList(
        uint32_t permCode,
        std::vector<uint32_t>& tokenIdList) override;
#endif

    ErrCode GetHapTokenInfoExtension(
        uint32_t tokenID,
        HapTokenInfoParcel& hapTokenInfoRes,
        std::string& appID) override;

    ErrCode RegisterSelfPermStateChangeCallback(
        const PermStateChangeScopeParcel& scope,
        const sptr<IRemoteObject>& cb) override;

    ErrCode UnRegisterSelfPermStateChangeCallback(
        const sptr<IRemoteObject>& cb) override;

    ErrCode GetKernelPermissions(
        uint32_t tokenId,
        std::vector<PermissionWithValueIdl>& kernelPermIdlList) override;

    ErrCode GetReqPermissionByName(
        uint32_t tokenId,
        const std::string& permissionName,
        std::string& value) override;

    ErrCode InitCliToken(
        const CliInitInfoIdl& initInfoIdl,
        uint64_t& fullTokenId,
        std::vector<PermissionWithValueIdl>& kernelPermIdlList) override;

    ErrCode DeleteToolTokenByPid(
        int32_t pid) override;

    ErrCode GetHostTokenId(
        uint32_t toolTokenId,
        uint32_t& hostTokenId) override;

    ErrCode VerifyAccessToken(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        std::vector<int32_t>& permStateList) override;

    ErrCode GetSelfPermissionStatus(
        const std::string& permissionName,
        int32_t& status) override;

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    ErrCode RegisterSecCompEnhance(
        const SecCompEnhanceDataParcel& enhanceParcel) override;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    ErrCode UpdateSecCompEnhance(
        int32_t pid,
        uint32_t seqNum) override;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    ErrCode GetSecCompEnhance(
        int32_t pid,
        SecCompEnhanceDataParcel& enhanceParcel) override;
#endif

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    ErrCode StoreSecCompEnhanceKey(
        const SecCompEnhanceKeyParcel& enhanceKeyParcel) override;
#endif

    ErrCode SetPermissionStatusWithPolicy(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        int32_t status,
        uint32_t flag) override;

#ifdef SECURITY_COMPONENT_ENHANCE_ENABLE
    ErrCode GetSecCompEnhanceKey(
        SecCompEnhanceKeyParcel& enhanceKeyParcel) override;
#endif

    ErrCode GetHapTokenInfo(
        uint32_t tokenID,
        HapTokenInfoCompatIdl& hapTokenInfoIdl) override;

    ErrCode GetPermissionCode(
        const std::string& permission,
        uint32_t& permCode) override;

    ErrCode QueryStatusByPermission(
        const std::vector<uint32_t>& permCodeList,
        std::vector<PermissionStatusIdl>& permissionInfoList,
        bool onlyHap) override;

    ErrCode QueryStatusByTokenID(
        const std::vector<uint32_t>& tokenIDList,
        std::vector<PermissionStatusIdl>& permissionInfoList) override;

    ErrCode GetCliPermissionRequestInfo(
        const std::string& agentID,
        const std::vector<CliInfoIdl>& cliInfoList,
        PermissionDialogResultIdl& resultIdl) override;

    ErrCode GetPermissionStatusDetails(
        uint32_t tokenID,
        const std::vector<std::string>& permissionList,
        std::vector<PermissionStatusDetailIdl>& resultList) override;

    ErrCode GetCliPermissions(
        uint32_t hostTokenID,
        const std::string& agentID,
        const std::vector<CliInfoIdl>& cliInfoList,
        CliPermissionsResultIdl& resultIdl) override;

    ErrCode GenerateCliAuthResult(
        uint32_t hostTokenID,
        const std::string& agentID,
        const std::vector<CliAuthInfoIdl>& authInfoList,
        ToolAuthResultIdl& resultIdl) override;

    ErrCode IsSupportPermission(
        const std::string& permission,
        bool& isSupported) override;

private:
    static inline BrokerDelegator<AccessTokenManagerProxy> delegator_;
};
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // OHOS_SECURITY_ACCESSTOKEN_ACCESSTOKENMANAGERPROXY_H

