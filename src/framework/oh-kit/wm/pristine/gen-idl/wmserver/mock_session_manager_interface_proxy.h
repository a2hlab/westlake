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

#ifndef OHOS_ROSEN_MOCKSESSIONMANAGERINTERFACEPROXY_H
#define OHOS_ROSEN_MOCKSESSIONMANAGERINTERFACEPROXY_H

#include <iremote_proxy.h>
#include "imock_session_manager_interface.h"

namespace OHOS {
namespace Rosen {

class MockSessionManagerInterfaceProxy : public IRemoteProxy<IMockSessionManagerInterface> {
public:
    explicit MockSessionManagerInterfaceProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IMockSessionManagerInterface>(remote)
    {}

    virtual ~MockSessionManagerInterfaceProxy()
    {}

    ErrCode GetSessionManagerService(
        sptr<IRemoteObject>& sessionManageService) override;

    ErrCode GetSessionManagerServiceByUserId(
        int32_t userId,
        sptr<IRemoteObject>& sessionManageService) override;

    ErrCode GetScreenSessionManagerLite(
        sptr<IRemoteObject>& screenSessionManagerLite) override;

    ErrCode NotifySceneBoardAvailable() override;

    ErrCode RegisterSMSRecoverListener(
        int32_t userId,
        bool isLite,
        const sptr<IRemoteObject>& listener) override;

    ErrCode UnregisterSMSRecoverListener(
        int32_t userId,
        bool isLite) override;

    ErrCode SetSnapshotSkipByUserIdAndBundleNames(
        int32_t userId,
        const std::vector<std::string>& bundleNameList) override;

    ErrCode SetSnapshotSkipByIdNamesMap(
        const std::unordered_map<int32_t, std::vector<std::string>>& userIdAndBundleNames) override;

    ErrCode GetSceneSessionManagerLiteByClient(
        int32_t userId,
        sptr<IRemoteObject>& sceneSessionManagerLite) override;

    ErrCode GetSceneSessionManagerByClient(
        int32_t userId,
        sptr<IRemoteObject>& sceneSessionManager) override;

    ErrCode NotifySetSpecificWindowZIndex() override;

    ErrCode GetActiveUserIds(
        std::vector<int32_t>& activeUserIds) override;

private:
    static inline BrokerDelegator<MockSessionManagerInterfaceProxy> delegator_;
};
} // namespace Rosen
} // namespace OHOS
#endif // OHOS_ROSEN_MOCKSESSIONMANAGERINTERFACEPROXY_H

