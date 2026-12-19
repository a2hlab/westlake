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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDAUDIOROUTINGMANAGERLISTENER_H
#define OHOS_AUDIOSTANDARD_ISTANDARDAUDIOROUTINGMANAGERLISTENER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_descriptor.h"
#include "audio_device_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioDeviceDescriptor;
using OHOS::AudioStandard::FetchDeviceInfo;

namespace OHOS {
namespace AudioStandard {

enum class IStandardAudioRoutingManagerListenerIpcCode {
    COMMAND_ON_DISTRIBUTED_ROUTING_ROLE_CHANGE = 1,
    COMMAND_ON_AUDIO_OUTPUT_DEVICE_REFINED,
    COMMAND_ON_AUDIO_INPUT_DEVICE_REFINED,
    COMMAND_GET_SPLIT_INFO_REFINED,
    COMMAND_ON_DISTRIBUTED_OUTPUT_CHANGE,
    COMMAND_ON_AUDIO_DUP_DEVICE_REFINED,
    COMMAND_ON_DISTRIBUTED_SERVICE_ONLINE,
    COMMAND_SET_SPLIT_MODE_READY_REFINED,
};

class IStandardAudioRoutingManagerListener : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardAudioRoutingManagerListener");

    virtual ErrCode OnDistributedRoutingRoleChange(
        const std::shared_ptr<AudioDeviceDescriptor>& descriptor,
        int32_t type) = 0;

    virtual ErrCode OnAudioOutputDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        const FetchDeviceInfo& fetchDeviceInfo) = 0;

    virtual ErrCode OnAudioInputDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        int32_t routerType,
        int32_t sourceType,
        int32_t clientUid,
        int32_t audioPipeType) = 0;

    virtual ErrCode GetSplitInfoRefined(
        std::string& splitInfo) = 0;

    virtual ErrCode OnDistributedOutputChange(
        bool isRemote) = 0;

    virtual ErrCode OnAudioDupDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        const FetchDeviceInfo& fetchDeviceInfo) = 0;

    virtual ErrCode OnDistributedServiceOnline() = 0;

    virtual ErrCode SetSplitModeReadyRefined() = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDAUDIOROUTINGMANAGERLISTENER_H

