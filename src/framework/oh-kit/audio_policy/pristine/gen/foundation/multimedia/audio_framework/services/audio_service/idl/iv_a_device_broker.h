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

#ifndef OHOS_AUDIOSTANDARD_IVADEVICEBROKER_H
#define OHOS_AUDIOSTANDARD_IVADEVICEBROKER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "va_device.h"

using OHOS::AudioStandard::VADevice;

namespace OHOS {
namespace AudioStandard {

enum class IVADeviceBrokerIpcCode {
    COMMAND_ON_DEVICES_CONNECTED = MIN_TRANSACTION_ID,
    COMMAND_ON_DEVICES_DISCONNECTED,
    COMMAND_SET_ASSOCIATED_MAC_ADDRESSES,
    COMMAND_SET_NOISE_REDUCTION_MODE,
};

class IVADeviceBroker : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IVADeviceBroker");

    virtual ErrCode OnDevicesConnected(
        const VADevice& device,
        const sptr<IRemoteObject>& controller) = 0;

    virtual ErrCode OnDevicesDisconnected(
        const VADevice& device) = 0;

    virtual ErrCode SetAssociatedMacAddresses(
        const std::string& macAddress,
        bool isEnable) = 0;

    virtual ErrCode SetNoiseReductionMode(
        const VADevice& device,
        int32_t noiseReductionMode) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IVADEVICEBROKER_H

