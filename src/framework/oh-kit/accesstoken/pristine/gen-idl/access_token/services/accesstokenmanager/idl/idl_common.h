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

#ifndef OHOS_SECURITY_ACCESSTOKEN_IDLCOMMON_H
#define OHOS_SECURITY_ACCESSTOKEN_IDLCOMMON_H

#include <cstdbool>
#include <cstdint>
#include <vector>
#include <iremote_proxy.h>
#include <message_parcel.h>
#include <securec.h>
#include <string_ex.h>
#include "hilog/log.h"
static constexpr OHOS::HiviewDFX::HiLogLabel IDLCOMMON_LABEL = {LOG_CORE, 0xD005A01, "ATM"};

namespace OHOS {
namespace Security {
namespace AccessToken {

struct UserPolicyIdl {
    int32_t userId;
    bool isRestricted;
};

struct UserPermissionPolicyIdl {
    std::string permissionName;
    std::vector<UserPolicyIdl> userPolicyList;
    bool isPersist;
};

struct PermissionWithValueIdl {
    std::string permissionName;
    std::string value;
};

struct CliInfoIdl {
    std::string cliName;
    std::string subCliName;
};

struct CliInitInfoIdl {
    uint32_t hostTokenId;
    std::string challenge;
    CliInfoIdl cliInfo;
};

enum class PermissionDecisionStatusIdl : int32_t {
    NEED_PERMISSION_DIALOG = 0,
    NO_DIALOG_DENIED = 1,
    NO_DIALOG_RESTRICTED = 2,
    NO_DIALOG_GRANTED = 3,
    NO_DIALOG_NOT_DECLARED = 4,
    NO_DIALOG_CLI_PERMISSION_RESOLVED = 5,
};

struct CliPermissionDetailIdl {
    std::string requiredCliPermission;
    PermissionDecisionStatusIdl cliPermissionStatus;
    std::vector<std::string> usedPermissions;
};

struct CliCommandPermissionResultIdl {
    std::vector<CliPermissionDetailIdl> requiredCliPermissions;
};

struct CliPermissionsResultIdl {
    std::vector<CliCommandPermissionResultIdl> permList;
};

struct PermissionDialogDetailIdl {
    bool needPermissionDialog;
    std::vector<std::string> permissionNameList;
    std::vector<PermissionDecisionStatusIdl> statusList;
    std::string authResult;
};

struct PermissionDialogResultIdl {
    std::vector<PermissionDialogDetailIdl> detailList;
};

struct CliAuthInfoIdl {
    CliInfoIdl cliInfo;
    std::vector<std::string> permissionNames;
    std::vector<bool> authorizationResults;
};

struct ToolAuthResultIdl {
    std::vector<std::string> authResults;
};

enum class PermissionResultTypeIdl : int32_t {
    PERMISSION_VALID = 0,
    PERMISSION_NOT_EXIST = 1,
    PERMISSION_NOT_DECLARED = 2,
};

struct PermissionStatusDetailIdl {
    std::string permissionName;
    int32_t grantStatus;
    uint32_t grantFlag;
    PermissionResultTypeIdl resultType;
};

struct UpdateHapInfoParamsIdl {
    std::string appIDDesc;
    int32_t apiVersion;
    bool isSystemApp;
    std::string appDistributionType;
    bool isAtomicService;
    bool dataRefresh;
    std::string appProvisionType;
    bool isSkillHap;
};

enum class PermissionRulesEnumIdl : int32_t {
    PERMISSION_EDM_RULE = 0,
    PERMISSION_ACL_RULE,
    PERMISSION_ENTERPRISE_NORMAL_RULE,
};

struct HapInfoCheckResultIdl {
    std::string permissionName;
    PermissionRulesEnumIdl rule;
    int32_t realResult;
};

struct HapTokenInfoCompatIdl {
    std::string bundleName;
    int32_t userID;
    int32_t instIndex;
    int32_t apiVersion;
};

struct PermissionStatusIdl {
    uint32_t tokenID;
    uint32_t permCode;
    int32_t grantStatus;
    uint32_t grantFlag;
    uint64_t timestamp;
};

ErrCode UserPolicyIdlBlockMarshalling(OHOS::MessageParcel &data, const UserPolicyIdl& dataBlock);

ErrCode UserPolicyIdlBlockUnmarshalling(OHOS::MessageParcel &data, UserPolicyIdl& dataBlock);

ErrCode UserPermissionPolicyIdlBlockMarshalling(OHOS::MessageParcel &data, const UserPermissionPolicyIdl& dataBlock);

ErrCode UserPermissionPolicyIdlBlockUnmarshalling(OHOS::MessageParcel &data, UserPermissionPolicyIdl& dataBlock);

ErrCode PermissionWithValueIdlBlockMarshalling(OHOS::MessageParcel &data, const PermissionWithValueIdl& dataBlock);

ErrCode PermissionWithValueIdlBlockUnmarshalling(OHOS::MessageParcel &data, PermissionWithValueIdl& dataBlock);

ErrCode CliInfoIdlBlockMarshalling(OHOS::MessageParcel &data, const CliInfoIdl& dataBlock);

ErrCode CliInfoIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliInfoIdl& dataBlock);

ErrCode CliInitInfoIdlBlockMarshalling(OHOS::MessageParcel &data, const CliInitInfoIdl& dataBlock);

ErrCode CliInitInfoIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliInitInfoIdl& dataBlock);

ErrCode CliPermissionDetailIdlBlockMarshalling(OHOS::MessageParcel &data, const CliPermissionDetailIdl& dataBlock);

ErrCode CliPermissionDetailIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliPermissionDetailIdl& dataBlock);

ErrCode CliCommandPermissionResultIdlBlockMarshalling(OHOS::MessageParcel &data, const CliCommandPermissionResultIdl& dataBlock);

ErrCode CliCommandPermissionResultIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliCommandPermissionResultIdl& dataBlock);

ErrCode CliPermissionsResultIdlBlockMarshalling(OHOS::MessageParcel &data, const CliPermissionsResultIdl& dataBlock);

ErrCode CliPermissionsResultIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliPermissionsResultIdl& dataBlock);

ErrCode PermissionDialogDetailIdlBlockMarshalling(OHOS::MessageParcel &data, const PermissionDialogDetailIdl& dataBlock);

ErrCode PermissionDialogDetailIdlBlockUnmarshalling(OHOS::MessageParcel &data, PermissionDialogDetailIdl& dataBlock);

ErrCode PermissionDialogResultIdlBlockMarshalling(OHOS::MessageParcel &data, const PermissionDialogResultIdl& dataBlock);

ErrCode PermissionDialogResultIdlBlockUnmarshalling(OHOS::MessageParcel &data, PermissionDialogResultIdl& dataBlock);

ErrCode CliAuthInfoIdlBlockMarshalling(OHOS::MessageParcel &data, const CliAuthInfoIdl& dataBlock);

ErrCode CliAuthInfoIdlBlockUnmarshalling(OHOS::MessageParcel &data, CliAuthInfoIdl& dataBlock);

ErrCode ToolAuthResultIdlBlockMarshalling(OHOS::MessageParcel &data, const ToolAuthResultIdl& dataBlock);

ErrCode ToolAuthResultIdlBlockUnmarshalling(OHOS::MessageParcel &data, ToolAuthResultIdl& dataBlock);

ErrCode PermissionStatusDetailIdlBlockMarshalling(OHOS::MessageParcel &data, const PermissionStatusDetailIdl& dataBlock);

ErrCode PermissionStatusDetailIdlBlockUnmarshalling(OHOS::MessageParcel &data, PermissionStatusDetailIdl& dataBlock);

ErrCode UpdateHapInfoParamsIdlBlockMarshalling(OHOS::MessageParcel &data, const UpdateHapInfoParamsIdl& dataBlock);

ErrCode UpdateHapInfoParamsIdlBlockUnmarshalling(OHOS::MessageParcel &data, UpdateHapInfoParamsIdl& dataBlock);

ErrCode HapInfoCheckResultIdlBlockMarshalling(OHOS::MessageParcel &data, const HapInfoCheckResultIdl& dataBlock);

ErrCode HapInfoCheckResultIdlBlockUnmarshalling(OHOS::MessageParcel &data, HapInfoCheckResultIdl& dataBlock);

ErrCode HapTokenInfoCompatIdlBlockMarshalling(OHOS::MessageParcel &data, const HapTokenInfoCompatIdl& dataBlock);

ErrCode HapTokenInfoCompatIdlBlockUnmarshalling(OHOS::MessageParcel &data, HapTokenInfoCompatIdl& dataBlock);

ErrCode PermissionStatusIdlBlockMarshalling(OHOS::MessageParcel &data, const PermissionStatusIdl& dataBlock);

ErrCode PermissionStatusIdlBlockUnmarshalling(OHOS::MessageParcel &data, PermissionStatusIdl& dataBlock);

} // namespace AccessToken
} // namespace Security
} // namespace OHOS

#endif // OHOS_SECURITY_ACCESSTOKEN_IDLCOMMON_H

