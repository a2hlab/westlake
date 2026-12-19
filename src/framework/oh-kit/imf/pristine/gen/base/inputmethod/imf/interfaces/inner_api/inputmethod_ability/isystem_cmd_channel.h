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

#ifndef OHOS_MISCSERVICES_ISYSTEMCMDCHANNEL_H
#define OHOS_MISCSERVICES_ISYSTEMCMDCHANNEL_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "input_method_utils.h"
#include "sys_panel_status.h"

using OHOS::MiscServices::Value;
using OHOS::MiscServices::SysPanelStatus;
using OHOS::MiscServices::Shadow;

namespace OHOS {
namespace MiscServices {

enum class ISystemCmdChannelIpcCode {
    COMMAND_SEND_PRIVATE_COMMAND = 0,
    COMMAND_NOTIFY_PANEL_STATUS,
};

class ISystemCmdChannel : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.ISystemCmdChannel");

    virtual ErrCode SendPrivateCommand(
        const Value& value) = 0;

    virtual ErrCode NotifyPanelStatus(
        const SysPanelStatus& sysPanelStatus) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_ISYSTEMCMDCHANNEL_H

