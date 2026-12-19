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

#ifndef OHOS_INIT_PARAM_IWATCHER_H
#define OHOS_INIT_PARAM_IWATCHER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"

namespace OHOS {
namespace init_param {

enum class IWatcherIpcCode {
    COMMAND_ON_PARAMETER_CHANGE = MIN_TRANSACTION_ID,
};

class IWatcher : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.init_param.IWatcher");

    virtual ErrCode OnParameterChange(
        const std::string& prefix,
        const std::string& name,
        const std::string& value) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002C03, "PARAM_WATCHER"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace init_param
} // namespace OHOS
#endif // OHOS_INIT_PARAM_IWATCHER_H

