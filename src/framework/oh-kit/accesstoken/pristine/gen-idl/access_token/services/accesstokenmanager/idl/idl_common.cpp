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

#include "idl_common.h"

#include "hilog/log.h"
using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace Security {
namespace AccessToken {

[[maybe_unused]] static constexpr int VECTOR_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int LIST_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int SET_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int MAP_MAX_SIZE = 102400;

ErrCode UserPolicyIdlBlockMarshalling(OHOS::MessageParcel& data, const UserPolicyIdl& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(UserPolicyIdl))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode UserPolicyIdlBlockUnmarshalling(OHOS::MessageParcel& data, UserPolicyIdl& dataBlock)
{
    const UserPolicyIdl *dataBlockPtr = reinterpret_cast<const UserPolicyIdl *>(data.ReadUnpadBuffer(sizeof(UserPolicyIdl)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(UserPolicyIdl), dataBlockPtr, sizeof(UserPolicyIdl)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode UserPermissionPolicyIdlBlockMarshalling(OHOS::MessageParcel& data, const UserPermissionPolicyIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.permissionName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    if (dataBlock.userPolicyList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.userPolicyList.size());
    for (auto it1 = dataBlock.userPolicyList.begin(); it1 != dataBlock.userPolicyList.end(); ++it1) {
        if (UserPolicyIdlBlockMarshalling(data, (*it1)) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    if (!data.WriteInt32(dataBlock.isPersist ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.isPersist] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode UserPermissionPolicyIdlBlockUnmarshalling(OHOS::MessageParcel& data, UserPermissionPolicyIdl& dataBlock)
{
    std::string permissionNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.permissionName = permissionNameCp;

    int32_t userPolicyListSize = data.ReadInt32();
    if (userPolicyListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < userPolicyListSize; ++i2) {
        UserPolicyIdl value2;
        if (UserPolicyIdlBlockUnmarshalling(data, value2) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [value2] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.userPolicyList.push_back(value2);
    }

    dataBlock.isPersist = data.ReadInt32() == 1 ? true : false;
    return ERR_NONE;
}

ErrCode PermissionWithValueIdlBlockMarshalling(OHOS::MessageParcel& data, const PermissionWithValueIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.permissionName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.value))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.value] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode PermissionWithValueIdlBlockUnmarshalling(OHOS::MessageParcel& data, PermissionWithValueIdl& dataBlock)
{
    std::string permissionNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.permissionName = permissionNameCp;

    std::string valueCp = Str16ToStr8(data.ReadString16());
    dataBlock.value = valueCp;
    return ERR_NONE;
}

ErrCode CliInfoIdlBlockMarshalling(OHOS::MessageParcel& data, const CliInfoIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.cliName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.cliName] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.subCliName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.subCliName] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CliInfoIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliInfoIdl& dataBlock)
{
    std::string cliNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.cliName = cliNameCp;

    std::string subCliNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.subCliName = subCliNameCp;
    return ERR_NONE;
}

ErrCode CliInitInfoIdlBlockMarshalling(OHOS::MessageParcel& data, const CliInitInfoIdl& dataBlock)
{
    if (!data.WriteUint32(dataBlock.hostTokenId)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.hostTokenId] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.challenge))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.challenge] failed!");
        return ERR_INVALID_DATA;
    }

    if (CliInfoIdlBlockMarshalling(data, dataBlock.cliInfo) != ERR_NONE) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.cliInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CliInitInfoIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliInitInfoIdl& dataBlock)
{
    dataBlock.hostTokenId = data.ReadUint32();

    std::string challengeCp = Str16ToStr8(data.ReadString16());
    dataBlock.challenge = challengeCp;

    if (CliInfoIdlBlockUnmarshalling(data, dataBlock.cliInfo) != ERR_NONE) {
        HiLog::Error(IDLCOMMON_LABEL, "Read [dataBlock.cliInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CliPermissionDetailIdlBlockMarshalling(OHOS::MessageParcel& data, const CliPermissionDetailIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.requiredCliPermission))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.requiredCliPermission] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(static_cast<int32_t>(dataBlock.cliPermissionStatus))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.cliPermissionStatus] failed!");
        return ERR_INVALID_DATA;
    }

    if (dataBlock.usedPermissions.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.usedPermissions.size());
    for (auto it3 = dataBlock.usedPermissions.begin(); it3 != dataBlock.usedPermissions.end(); ++it3) {
        if (!data.WriteString16(Str8ToStr16((*it3)))) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode CliPermissionDetailIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliPermissionDetailIdl& dataBlock)
{
    std::string requiredCliPermissionCp = Str16ToStr8(data.ReadString16());
    dataBlock.requiredCliPermission = requiredCliPermissionCp;

    {
        int32_t enumTmp = 0;
        if (!data.ReadInt32(enumTmp)) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [dataBlock.cliPermissionStatus] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.cliPermissionStatus = static_cast<PermissionDecisionStatusIdl>(enumTmp);
    }

    int32_t usedPermissionsSize = data.ReadInt32();
    if (usedPermissionsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < usedPermissionsSize; ++i4) {
        std::string value4 = Str16ToStr8(data.ReadString16());
        dataBlock.usedPermissions.push_back(value4);
    }
    return ERR_NONE;
}

ErrCode CliCommandPermissionResultIdlBlockMarshalling(OHOS::MessageParcel& data, const CliCommandPermissionResultIdl& dataBlock)
{
    if (dataBlock.requiredCliPermissions.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.requiredCliPermissions.size());
    for (auto it5 = dataBlock.requiredCliPermissions.begin(); it5 != dataBlock.requiredCliPermissions.end(); ++it5) {
        if (CliPermissionDetailIdlBlockMarshalling(data, (*it5)) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it5)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode CliCommandPermissionResultIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliCommandPermissionResultIdl& dataBlock)
{
    int32_t requiredCliPermissionsSize = data.ReadInt32();
    if (requiredCliPermissionsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < requiredCliPermissionsSize; ++i6) {
        CliPermissionDetailIdl value6;
        if (CliPermissionDetailIdlBlockUnmarshalling(data, value6) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [value6] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.requiredCliPermissions.push_back(value6);
    }
    return ERR_NONE;
}

ErrCode CliPermissionsResultIdlBlockMarshalling(OHOS::MessageParcel& data, const CliPermissionsResultIdl& dataBlock)
{
    if (dataBlock.permList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.permList.size());
    for (auto it7 = dataBlock.permList.begin(); it7 != dataBlock.permList.end(); ++it7) {
        if (CliCommandPermissionResultIdlBlockMarshalling(data, (*it7)) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it7)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode CliPermissionsResultIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliPermissionsResultIdl& dataBlock)
{
    int32_t permListSize = data.ReadInt32();
    if (permListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i8 = 0; i8 < permListSize; ++i8) {
        CliCommandPermissionResultIdl value8;
        if (CliCommandPermissionResultIdlBlockUnmarshalling(data, value8) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [value8] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.permList.push_back(value8);
    }
    return ERR_NONE;
}

ErrCode PermissionDialogDetailIdlBlockMarshalling(OHOS::MessageParcel& data, const PermissionDialogDetailIdl& dataBlock)
{
    if (!data.WriteInt32(dataBlock.needPermissionDialog ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.needPermissionDialog] failed!");
        return ERR_INVALID_DATA;
    }

    if (dataBlock.permissionNameList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.permissionNameList.size());
    for (auto it9 = dataBlock.permissionNameList.begin(); it9 != dataBlock.permissionNameList.end(); ++it9) {
        if (!data.WriteString16(Str8ToStr16((*it9)))) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it9)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    if (dataBlock.statusList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.statusList.size());
    for (auto it10 = dataBlock.statusList.begin(); it10 != dataBlock.statusList.end(); ++it10) {
        if (!data.WriteInt32(static_cast<int32_t>((*it10)))) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it10)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.authResult))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.authResult] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode PermissionDialogDetailIdlBlockUnmarshalling(OHOS::MessageParcel& data, PermissionDialogDetailIdl& dataBlock)
{
    dataBlock.needPermissionDialog = data.ReadInt32() == 1 ? true : false;

    int32_t permissionNameListSize = data.ReadInt32();
    if (permissionNameListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i11 = 0; i11 < permissionNameListSize; ++i11) {
        std::string value11 = Str16ToStr8(data.ReadString16());
        dataBlock.permissionNameList.push_back(value11);
    }

    int32_t statusListSize = data.ReadInt32();
    if (statusListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i12 = 0; i12 < statusListSize; ++i12) {
        PermissionDecisionStatusIdl value12;
        {
            int32_t enumTmp = 0;
            if (!data.ReadInt32(enumTmp)) {
                HiLog::Error(IDLCOMMON_LABEL, "Read [value12] failed!");
                return ERR_INVALID_DATA;
            }
            value12 = static_cast<PermissionDecisionStatusIdl>(enumTmp);
        }
        dataBlock.statusList.push_back(value12);
    }

    std::string authResultCp = Str16ToStr8(data.ReadString16());
    dataBlock.authResult = authResultCp;
    return ERR_NONE;
}

ErrCode PermissionDialogResultIdlBlockMarshalling(OHOS::MessageParcel& data, const PermissionDialogResultIdl& dataBlock)
{
    if (dataBlock.detailList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.detailList.size());
    for (auto it13 = dataBlock.detailList.begin(); it13 != dataBlock.detailList.end(); ++it13) {
        if (PermissionDialogDetailIdlBlockMarshalling(data, (*it13)) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it13)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode PermissionDialogResultIdlBlockUnmarshalling(OHOS::MessageParcel& data, PermissionDialogResultIdl& dataBlock)
{
    int32_t detailListSize = data.ReadInt32();
    if (detailListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i14 = 0; i14 < detailListSize; ++i14) {
        PermissionDialogDetailIdl value14;
        if (PermissionDialogDetailIdlBlockUnmarshalling(data, value14) != ERR_NONE) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [value14] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.detailList.push_back(value14);
    }
    return ERR_NONE;
}

ErrCode CliAuthInfoIdlBlockMarshalling(OHOS::MessageParcel& data, const CliAuthInfoIdl& dataBlock)
{
    if (CliInfoIdlBlockMarshalling(data, dataBlock.cliInfo) != ERR_NONE) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.cliInfo] failed!");
        return ERR_INVALID_DATA;
    }

    if (dataBlock.permissionNames.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.permissionNames.size());
    for (auto it15 = dataBlock.permissionNames.begin(); it15 != dataBlock.permissionNames.end(); ++it15) {
        if (!data.WriteString16(Str8ToStr16((*it15)))) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it15)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    if (dataBlock.authorizationResults.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.authorizationResults.size());
    for (auto it16 = dataBlock.authorizationResults.begin(); it16 != dataBlock.authorizationResults.end(); ++it16) {
        if (!data.WriteInt32((*it16) ? 1 : 0)) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it16)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode CliAuthInfoIdlBlockUnmarshalling(OHOS::MessageParcel& data, CliAuthInfoIdl& dataBlock)
{
    if (CliInfoIdlBlockUnmarshalling(data, dataBlock.cliInfo) != ERR_NONE) {
        HiLog::Error(IDLCOMMON_LABEL, "Read [dataBlock.cliInfo] failed!");
        return ERR_INVALID_DATA;
    }

    int32_t permissionNamesSize = data.ReadInt32();
    if (permissionNamesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i17 = 0; i17 < permissionNamesSize; ++i17) {
        std::string value17 = Str16ToStr8(data.ReadString16());
        dataBlock.permissionNames.push_back(value17);
    }

    int32_t authorizationResultsSize = data.ReadInt32();
    if (authorizationResultsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i18 = 0; i18 < authorizationResultsSize; ++i18) {
        bool value18 = data.ReadInt32() == 1 ? true : false;
        dataBlock.authorizationResults.push_back(value18);
    }
    return ERR_NONE;
}

ErrCode ToolAuthResultIdlBlockMarshalling(OHOS::MessageParcel& data, const ToolAuthResultIdl& dataBlock)
{
    if (dataBlock.authResults.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.authResults.size());
    for (auto it19 = dataBlock.authResults.begin(); it19 != dataBlock.authResults.end(); ++it19) {
        if (!data.WriteString16(Str8ToStr16((*it19)))) {
            HiLog::Error(IDLCOMMON_LABEL, "Write [(*it19)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    return ERR_NONE;
}

ErrCode ToolAuthResultIdlBlockUnmarshalling(OHOS::MessageParcel& data, ToolAuthResultIdl& dataBlock)
{
    int32_t authResultsSize = data.ReadInt32();
    if (authResultsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(IDLCOMMON_LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i20 = 0; i20 < authResultsSize; ++i20) {
        std::string value20 = Str16ToStr8(data.ReadString16());
        dataBlock.authResults.push_back(value20);
    }
    return ERR_NONE;
}

ErrCode PermissionStatusDetailIdlBlockMarshalling(OHOS::MessageParcel& data, const PermissionStatusDetailIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.permissionName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.grantStatus)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.grantStatus] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteUint32(dataBlock.grantFlag)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.grantFlag] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(static_cast<int32_t>(dataBlock.resultType))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.resultType] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode PermissionStatusDetailIdlBlockUnmarshalling(OHOS::MessageParcel& data, PermissionStatusDetailIdl& dataBlock)
{
    std::string permissionNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.permissionName = permissionNameCp;

    dataBlock.grantStatus = data.ReadInt32();

    dataBlock.grantFlag = data.ReadUint32();

    {
        int32_t enumTmp = 0;
        if (!data.ReadInt32(enumTmp)) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [dataBlock.resultType] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.resultType = static_cast<PermissionResultTypeIdl>(enumTmp);
    }
    return ERR_NONE;
}

ErrCode UpdateHapInfoParamsIdlBlockMarshalling(OHOS::MessageParcel& data, const UpdateHapInfoParamsIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.appIDDesc))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.appIDDesc] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.apiVersion)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.apiVersion] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.isSystemApp ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.isSystemApp] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.appDistributionType))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.appDistributionType] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.isAtomicService ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.isAtomicService] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.dataRefresh ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.dataRefresh] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.appProvisionType))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.appProvisionType] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.isSkillHap ? 1 : 0)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.isSkillHap] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode UpdateHapInfoParamsIdlBlockUnmarshalling(OHOS::MessageParcel& data, UpdateHapInfoParamsIdl& dataBlock)
{
    std::string appIDDescCp = Str16ToStr8(data.ReadString16());
    dataBlock.appIDDesc = appIDDescCp;

    dataBlock.apiVersion = data.ReadInt32();

    dataBlock.isSystemApp = data.ReadInt32() == 1 ? true : false;

    std::string appDistributionTypeCp = Str16ToStr8(data.ReadString16());
    dataBlock.appDistributionType = appDistributionTypeCp;

    dataBlock.isAtomicService = data.ReadInt32() == 1 ? true : false;

    dataBlock.dataRefresh = data.ReadInt32() == 1 ? true : false;

    std::string appProvisionTypeCp = Str16ToStr8(data.ReadString16());
    dataBlock.appProvisionType = appProvisionTypeCp;

    dataBlock.isSkillHap = data.ReadInt32() == 1 ? true : false;
    return ERR_NONE;
}

ErrCode HapInfoCheckResultIdlBlockMarshalling(OHOS::MessageParcel& data, const HapInfoCheckResultIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.permissionName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.permissionName] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(static_cast<int32_t>(dataBlock.rule))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.rule] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.realResult)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.realResult] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode HapInfoCheckResultIdlBlockUnmarshalling(OHOS::MessageParcel& data, HapInfoCheckResultIdl& dataBlock)
{
    std::string permissionNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.permissionName = permissionNameCp;

    {
        int32_t enumTmp = 0;
        if (!data.ReadInt32(enumTmp)) {
            HiLog::Error(IDLCOMMON_LABEL, "Read [dataBlock.rule] failed!");
            return ERR_INVALID_DATA;
        }
        dataBlock.rule = static_cast<PermissionRulesEnumIdl>(enumTmp);
    }

    dataBlock.realResult = data.ReadInt32();
    return ERR_NONE;
}

ErrCode HapTokenInfoCompatIdlBlockMarshalling(OHOS::MessageParcel& data, const HapTokenInfoCompatIdl& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.bundleName))) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.bundleName] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.userID)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.userID] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.instIndex)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.instIndex] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.apiVersion)) {
        HiLog::Error(IDLCOMMON_LABEL, "Write [dataBlock.apiVersion] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode HapTokenInfoCompatIdlBlockUnmarshalling(OHOS::MessageParcel& data, HapTokenInfoCompatIdl& dataBlock)
{
    std::string bundleNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.bundleName = bundleNameCp;

    dataBlock.userID = data.ReadInt32();

    dataBlock.instIndex = data.ReadInt32();

    dataBlock.apiVersion = data.ReadInt32();
    return ERR_NONE;
}

ErrCode PermissionStatusIdlBlockMarshalling(OHOS::MessageParcel& data, const PermissionStatusIdl& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(PermissionStatusIdl))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode PermissionStatusIdlBlockUnmarshalling(OHOS::MessageParcel& data, PermissionStatusIdl& dataBlock)
{
    const PermissionStatusIdl *dataBlockPtr = reinterpret_cast<const PermissionStatusIdl *>(data.ReadUnpadBuffer(sizeof(PermissionStatusIdl)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(PermissionStatusIdl), dataBlockPtr, sizeof(PermissionStatusIdl)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
