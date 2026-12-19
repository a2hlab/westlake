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

#ifndef OHOS_INIT_PARAM_WATCHERMANAGERPROXY_H
#define OHOS_INIT_PARAM_WATCHERMANAGERPROXY_H

#include <iremote_proxy.h>
#include "iwatcher_manager.h"

namespace OHOS {
namespace init_param {
using namespace OHOS::init_param;

class WatcherManagerProxy : public IRemoteProxy<IWatcherManager> {
public:
    explicit WatcherManagerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IWatcherManager>(remote)
    {}

    virtual ~WatcherManagerProxy()
    {}

    ErrCode AddWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) override;

    ErrCode DelWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) override;

    ErrCode AddRemoteWatcher(
        uint32_t id,
        uint32_t& watcherId,
        const sptr<IWatcher>& watcher) override;

    ErrCode DelRemoteWatcher(
        uint32_t remoteWatcherId) override;

    ErrCode RefreshWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) override;

private:
    static inline BrokerDelegator<WatcherManagerProxy> delegator_;
};
} // namespace init_param
} // namespace OHOS
#endif // OHOS_INIT_PARAM_WATCHERMANAGERPROXY_H

