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

#ifndef OHOS_AUDIOSTANDARD_IVADEVICECONTROLLER_H
#define OHOS_AUDIOSTANDARD_IVADEVICECONTROLLER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "iv_a_input_stream.h"
#include "va_device_info.h"

using OHOS::AudioStandard::VAAudioStreamProperty;
using OHOS::AudioStandard::VAInputStreamAttribute;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

enum class IVADeviceControllerIpcCode {
    COMMAND_OPEN_INPUT_STREAM = MIN_TRANSACTION_ID,
    COMMAND_GET_PARAMETERS,
    COMMAND_SET_PARAMETERS,
};

class IVADeviceController : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IVADeviceController");

    virtual ErrCode OpenInputStream(
        const VAAudioStreamProperty& prop,
        const VAInputStreamAttribute& attr,
        sptr<IRemoteObject>& inputStream) = 0;

    virtual ErrCode GetParameters(
        const std::string& key,
        std::string& value) = 0;

    virtual ErrCode SetParameters(
        const std::string& key,
        const std::string& value) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IVADEVICECONTROLLER_H

