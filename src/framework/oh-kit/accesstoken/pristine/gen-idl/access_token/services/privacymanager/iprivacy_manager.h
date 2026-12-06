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

#ifndef OHOS_SECURITY_ACCESSTOKEN_IPRIVACYMANAGER_H
#define OHOS_SECURITY_ACCESSTOKEN_IPRIVACYMANAGER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "active_change_response_parcel.h"
#include "add_perm_param_info_parcel.h"
#include "hilog/log.h"
#include "on_permission_used_record_callback.h"
#include "permission_used_request_parcel.h"
#include "permission_used_result_parcel.h"
#include "permission_used_type_info_parcel.h"
#include "remote_add_perm_param_info_parcel.h"
#include "remote_permission_used_info_parcel.h"

using OHOS::Security::AccessToken::AddPermParamInfoParcel;
using OHOS::Security::AccessToken::RemoteAddPermParamInfoParcel;
using OHOS::Security::AccessToken::PermissionUsedTypeInfoParcel;
using OHOS::Security::AccessToken::PermissionUsedRequestParcel;
using OHOS::Security::AccessToken::PermissionUsedResultParcel;
using OHOS::Security::AccessToken::ActiveChangeResponseParcel;
using OHOS::Security::AccessToken::RemotePermissionUsedInfoParcel;
using OHOS::Security::AccessToken::OnPermissionUsedRecordCallback;

namespace OHOS {
namespace Security {
namespace AccessToken {

enum class IPrivacyManagerIpcCode {
    COMMAND_ADD_PERMISSION_USED_RECORD = 1,
    COMMAND_ADD_PERMISSION_USED_RECORD_ASYNC = 2,
    COMMAND_START_USING_PERMISSION = 3,
    COMMAND_START_USING_PERMISSION_CALLBACK = 4,
    COMMAND_STOP_USING_PERMISSION = 5,
    COMMAND_REMOVE_PERMISSION_USED_RECORDS = 6,
    COMMAND_GET_PERMISSION_USED_RECORDS = 7,
    COMMAND_GET_PERMISSION_USED_RECORDS_ASYNC = 8,
    COMMAND_REGISTER_PERM_ACTIVE_STATUS_CALLBACK = 9,
    COMMAND_UN_REGISTER_PERM_ACTIVE_STATUS_CALLBACK = 10,
    COMMAND_IS_ALLOWED_USING_PERMISSION = 11,
    COMMAND_GET_PERMISSION_USED_TYPE_INFOS = 12,
    COMMAND_SET_MUTE_POLICY = 13,
    COMMAND_SET_HAP_WITH_F_G_REMINDER = 14,
    COMMAND_SET_PERMISSION_USED_RECORD_TOGGLE_STATUS = 15,
    COMMAND_GET_PERMISSION_USED_RECORD_TOGGLE_STATUS = 16,
    COMMAND_SET_DISABLE_POLICY = 17,
    COMMAND_GET_DISABLE_POLICY = 18,
    COMMAND_REGISTER_PERM_DISABLE_POLICY_CALLBACK = 19,
    COMMAND_UN_REGISTER_PERM_DISABLE_POLICY_CALLBACK = 20,
    COMMAND_GET_CURR_USING_PERM_INFO = 21,
    COMMAND_CHECK_PERMISSION_IN_USE = 22,
    COMMAND_START_REMOTE_USING_PERMISSION = 23,
    COMMAND_STOP_REMOTE_USING_PERMISSION = 24,
    COMMAND_ADD_REMOTE_PERMISSION_USED_RECORD = 25,
    COMMAND_ADD_REMOTE_PERMISSION_USED_RECORD_ASYNC = 26,
    COMMAND_GET_REMOTE_PERMISSION_USED_RECORDS = 27,
    COMMAND_START_USING_PERMISSION_IN_STRING_IN_STRING_IN_IREMOTEOBJECT = 28,
    COMMAND_STOP_USING_PERMISSION_IN_STRING_IN_STRING = 29,
};

class IPrivacyManager : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.Security.AccessToken.IPrivacyManager");

    virtual ErrCode AddPermissionUsedRecord(
        const AddPermParamInfoParcel& infoParcel) = 0;

    virtual ErrCode AddPermissionUsedRecordAsync(
        const AddPermParamInfoParcel& infoParcel) = 0;

    virtual ErrCode StartUsingPermission(
        const PermissionUsedTypeInfoParcel& infoParcel,
        const sptr<IRemoteObject>& anonyStub) = 0;

    virtual ErrCode StartUsingPermissionCallback(
        const PermissionUsedTypeInfoParcel& infoParcel,
        const sptr<IRemoteObject>& cb,
        const sptr<IRemoteObject>& anonyStub) = 0;

    virtual ErrCode StopUsingPermission(
        uint32_t tokenID,
        int32_t pid,
        const std::string& permissionName,
        const std::string& enhancedIdentity) = 0;

    virtual ErrCode RemovePermissionUsedRecords(
        uint32_t tokenID,
        const std::string& enhancedIdentity) = 0;

    virtual ErrCode GetPermissionUsedRecords(
        const PermissionUsedRequestParcel& request,
        PermissionUsedResultParcel& resultParcel) = 0;

    virtual ErrCode GetPermissionUsedRecordsAsync(
        const PermissionUsedRequestParcel& request,
        const sptr<OnPermissionUsedRecordCallback>& cb) = 0;

    virtual ErrCode RegisterPermActiveStatusCallback(
        const std::vector<std::string>& permList,
        const sptr<IRemoteObject>& cb,
        int32_t type) = 0;

    virtual ErrCode UnRegisterPermActiveStatusCallback(
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode IsAllowedUsingPermission(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t pid,
        bool& funcResult) = 0;

    virtual ErrCode GetPermissionUsedTypeInfos(
        uint32_t tokenId,
        const std::string& permissionName,
        std::vector<PermissionUsedTypeInfoParcel>& resultsParcel) = 0;

    virtual ErrCode SetMutePolicy(
        uint32_t policyType,
        uint32_t callerType,
        bool isMute,
        uint32_t tokenID) = 0;

    virtual ErrCode SetHapWithFGReminder(
        uint32_t tokenId,
        bool isAllowed) = 0;

    virtual ErrCode SetPermissionUsedRecordToggleStatus(
        int32_t userID,
        bool status) = 0;

    virtual ErrCode GetPermissionUsedRecordToggleStatus(
        int32_t userID,
        bool& status) = 0;

    virtual ErrCode SetDisablePolicy(
        const std::string& permissionName,
        bool isDisable) = 0;

    virtual ErrCode GetDisablePolicy(
        const std::string& permissionName,
        bool& isDisable) = 0;

    virtual ErrCode RegisterPermDisablePolicyCallback(
        const std::vector<std::string>& permList,
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode UnRegisterPermDisablePolicyCallback(
        const sptr<IRemoteObject>& cb) = 0;

    virtual ErrCode GetCurrUsingPermInfo(
        std::vector<ActiveChangeResponseParcel>& resultsParcel) = 0;

    virtual ErrCode CheckPermissionInUse(
        const std::string& permissionName,
        bool& isUsing) = 0;

#ifdef REMOTE_PRIVACY_ENABLE
    virtual ErrCode StartRemoteUsingPermission(
        const RemotePermissionUsedInfoParcel& infoParcel,
        const sptr<IRemoteObject>& anonyStub) = 0;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    virtual ErrCode StopRemoteUsingPermission(
        const std::string& remoteDeviceId,
        const std::string& remoteDeviceName,
        const std::string& permissionName) = 0;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    virtual ErrCode AddRemotePermissionUsedRecord(
        const RemoteAddPermParamInfoParcel& infoParcel) = 0;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    virtual ErrCode AddRemotePermissionUsedRecordAsync(
        const RemoteAddPermParamInfoParcel& infoParcel) = 0;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    virtual ErrCode GetRemotePermissionUsedRecords(
        const PermissionUsedRequestParcel& request,
        PermissionUsedResultParcel& resultParcel) = 0;
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
    virtual ErrCode StartUsingPermission(
        const std::string& bundleName,
        const std::string& permissionName,
        const sptr<IRemoteObject>& anonyStub) = 0;
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
    virtual ErrCode StopUsingPermission(
        const std::string& bundleName,
        const std::string& permissionName) = 0;
#endif
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD005A02, "PRIVACY"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // OHOS_SECURITY_ACCESSTOKEN_IPRIVACYMANAGER_H

