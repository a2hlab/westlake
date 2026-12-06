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

#ifndef OHOS_INIT_PARAM_IWATCHERMANAGER_H
#define OHOS_INIT_PARAM_IWATCHERMANAGER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "iwatcher.h"

namespace OHOS {
namespace init_param {
using namespace OHOS::init_param;

enum class IWatcherManagerIpcCode {
    COMMAND_ADD_WATCHER = MIN_TRANSACTION_ID,
    COMMAND_DEL_WATCHER,
    COMMAND_ADD_REMOTE_WATCHER,
    COMMAND_DEL_REMOTE_WATCHER,
    COMMAND_REFRESH_WATCHER,
};

class IWatcherManager : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.init_param.IWatcherManager");

    virtual ErrCode AddWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) = 0;

    virtual ErrCode DelWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) = 0;

    virtual ErrCode AddRemoteWatcher(
        uint32_t id,
        uint32_t& watcherId,
        const sptr<IWatcher>& watcher) = 0;

    virtual ErrCode DelRemoteWatcher(
        uint32_t remoteWatcherId) = 0;

    virtual ErrCode RefreshWatcher(
        const std::string& keyPrefix,
        uint32_t remoteWatcherId) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002C03, "PARAM_WATCHER"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace init_param
} // namespace OHOS
#endif // OHOS_INIT_PARAM_IWATCHERMANAGER_H

