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

#ifndef OHOS_APPEXECFWK_VERIFYMANAGERPROXY_H
#define OHOS_APPEXECFWK_VERIFYMANAGERPROXY_H

#include <iremote_proxy.h>
#include "iverify_manager.h"

namespace OHOS {
namespace AppExecFwk {

class VerifyManagerProxy : public IRemoteProxy<IVerifyManager> {
public:
    explicit VerifyManagerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IVerifyManager>(remote)
    {}

    virtual ~VerifyManagerProxy()
    {}

    ErrCode Verify(
        const std::vector<std::string>& abcPaths,
        int32_t& funcResult) override;

    ErrCode DeleteAbc(
        const std::string& path,
        int32_t& funcResult) override;

private:
    static inline BrokerDelegator<VerifyManagerProxy> delegator_;
};
} // namespace AppExecFwk
} // namespace OHOS
#endif // OHOS_APPEXECFWK_VERIFYMANAGERPROXY_H

