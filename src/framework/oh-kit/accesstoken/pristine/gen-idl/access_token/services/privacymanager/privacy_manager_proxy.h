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

#ifndef OHOS_SECURITY_ACCESSTOKEN_PRIVACYMANAGERPROXY_H
#define OHOS_SECURITY_ACCESSTOKEN_PRIVACYMANAGERPROXY_H

#include <iremote_proxy.h>
#include "iprivacy_manager.h"

namespace OHOS {
namespace Security {
namespace AccessToken {

class PrivacyManagerProxy : public IRemoteProxy<IPrivacyManager> {
public:
    explicit PrivacyManagerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IPrivacyManager>(remote)
    {}

    virtual ~PrivacyManagerProxy()
    {}

    ErrCode AddPermissionUsedRecord(
        const AddPermParamInfoParcel& infoParcel) override;

    ErrCode AddPermissionUsedRecordAsync(
        const AddPermParamInfoParcel& infoParcel) override;

    ErrCode StartUsingPermission(
        const PermissionUsedTypeInfoParcel& infoParcel,
        const sptr<IRemoteObject>& anonyStub) override;

    ErrCode StartUsingPermissionCallback(
        const PermissionUsedTypeInfoParcel& infoParcel,
        const sptr<IRemoteObject>& cb,
        const sptr<IRemoteObject>& anonyStub) override;

    ErrCode StopUsingPermission(
        uint32_t tokenID,
        int32_t pid,
        const std::string& permissionName,
        const std::string& enhancedIdentity) override;

    ErrCode RemovePermissionUsedRecords(
        uint32_t tokenID,
        const std::string& enhancedIdentity) override;

    ErrCode GetPermissionUsedRecords(
        const PermissionUsedRequestParcel& request,
        PermissionUsedResultParcel& resultParcel) override;

    ErrCode GetPermissionUsedRecordsAsync(
        const PermissionUsedRequestParcel& request,
        const sptr<OnPermissionUsedRecordCallback>& cb) override;

    ErrCode RegisterPermActiveStatusCallback(
        const std::vector<std::string>& permList,
        const sptr<IRemoteObject>& cb,
        int32_t type) override;

    ErrCode UnRegisterPermActiveStatusCallback(
        const sptr<IRemoteObject>& cb) override;

    ErrCode IsAllowedUsingPermission(
        uint32_t tokenID,
        const std::string& permissionName,
        int32_t pid,
        bool& funcResult) override;

    ErrCode GetPermissionUsedTypeInfos(
        uint32_t tokenId,
        const std::string& permissionName,
        std::vector<PermissionUsedTypeInfoParcel>& resultsParcel) override;

    ErrCode SetMutePolicy(
        uint32_t policyType,
        uint32_t callerType,
        bool isMute,
        uint32_t tokenID) override;

    ErrCode SetHapWithFGReminder(
        uint32_t tokenId,
        bool isAllowed) override;

    ErrCode SetPermissionUsedRecordToggleStatus(
        int32_t userID,
        bool status) override;

    ErrCode GetPermissionUsedRecordToggleStatus(
        int32_t userID,
        bool& status) override;

    ErrCode SetDisablePolicy(
        const std::string& permissionName,
        bool isDisable) override;

    ErrCode GetDisablePolicy(
        const std::string& permissionName,
        bool& isDisable) override;

    ErrCode RegisterPermDisablePolicyCallback(
        const std::vector<std::string>& permList,
        const sptr<IRemoteObject>& cb) override;

    ErrCode UnRegisterPermDisablePolicyCallback(
        const sptr<IRemoteObject>& cb) override;

    ErrCode GetCurrUsingPermInfo(
        std::vector<ActiveChangeResponseParcel>& resultsParcel) override;

    ErrCode CheckPermissionInUse(
        const std::string& permissionName,
        bool& isUsing) override;

#ifdef REMOTE_PRIVACY_ENABLE
    ErrCode StartRemoteUsingPermission(
        const RemotePermissionUsedInfoParcel& infoParcel,
        const sptr<IRemoteObject>& anonyStub) override;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    ErrCode StopRemoteUsingPermission(
        const std::string& remoteDeviceId,
        const std::string& remoteDeviceName,
        const std::string& permissionName) override;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    ErrCode AddRemotePermissionUsedRecord(
        const RemoteAddPermParamInfoParcel& infoParcel) override;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    ErrCode AddRemotePermissionUsedRecordAsync(
        const RemoteAddPermParamInfoParcel& infoParcel) override;
#endif

#ifdef REMOTE_PRIVACY_ENABLE
    ErrCode GetRemotePermissionUsedRecords(
        const PermissionUsedRequestParcel& request,
        PermissionUsedResultParcel& resultParcel) override;
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
    ErrCode StartUsingPermission(
        const std::string& bundleName,
        const std::string& permissionName,
        const sptr<IRemoteObject>& anonyStub) override;
#endif

#ifdef PRIVACY_BUNDLE_START_STOP_ENABLE
    ErrCode StopUsingPermission(
        const std::string& bundleName,
        const std::string& permissionName) override;
#endif

private:
    static inline BrokerDelegator<PrivacyManagerProxy> delegator_;
};
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // OHOS_SECURITY_ACCESSTOKEN_PRIVACYMANAGERPROXY_H

