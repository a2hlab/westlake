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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDAUDIOZONECLIENT_H
#define OHOS_AUDIOSTANDARD_ISTANDARDAUDIOZONECLIENT_H

#include <cstdint>
#include <map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_interrupt_info.h"
#include "audio_zone_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioZoneDescriptor;
using OHOS::AudioStandard::AudioInterrupt;

namespace OHOS {
namespace AudioStandard {

enum class IStandardAudioZoneClientIpcCode {
    COMMAND_ON_AUDIO_ZONE_ADD = 0,
    COMMAND_ON_AUDIO_ZONE_REMOVE,
    COMMAND_ON_AUDIO_ZONE_CHANGE,
    COMMAND_ON_INTERRUPT_EVENT,
    COMMAND_ON_INTERRUPT_EVENT_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT_IN_INT,
    COMMAND_SET_SYSTEM_VOLUME,
    COMMAND_GET_SYSTEM_VOLUME,
    COMMAND_GET_SYSTEM_VOLUME_DEGREE,
};

class IStandardAudioZoneClient : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardAudioZoneClient");

    virtual ErrCode OnAudioZoneAdd(
        const AudioZoneDescriptor& zoneDescriptor) = 0;

    virtual ErrCode OnAudioZoneRemove(
        int32_t zoneId) = 0;

    virtual ErrCode OnAudioZoneChange(
        int32_t zoneId,
        const AudioZoneDescriptor& zoneDescriptor,
        int32_t reason) = 0;

    virtual ErrCode OnInterruptEvent(
        int32_t zoneId,
        const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
        int32_t reason) = 0;

    virtual ErrCode OnInterruptEvent(
        int32_t zoneId,
        const std::string& deviceTag,
        const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
        int32_t reason) = 0;

    virtual ErrCode SetSystemVolume(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t volumeDegree,
        int32_t volumeFlag) = 0;

    virtual ErrCode GetSystemVolume(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t& outVolume) = 0;

    virtual ErrCode GetSystemVolumeDegree(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t& outVolume) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDAUDIOZONECLIENT_H

