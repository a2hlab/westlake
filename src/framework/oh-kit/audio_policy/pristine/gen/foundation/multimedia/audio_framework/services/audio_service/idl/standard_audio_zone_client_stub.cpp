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

#include "standard_audio_zone_client_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardAudioZoneClientStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IStandardAudioZoneClientIpcCode>(code)) {
        case IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_ADD: {
            std::unique_ptr<AudioZoneDescriptor> zoneDescriptor(data.ReadParcelable<AudioZoneDescriptor>());
            if (!zoneDescriptor) {
                HiLog::Error(LABEL, "Read [AudioZoneDescriptor] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioZoneAdd(*zoneDescriptor);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_REMOVE: {
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = OnAudioZoneRemove(zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_CHANGE: {
            int32_t zoneId = data.ReadInt32();
            std::unique_ptr<AudioZoneDescriptor> zoneDescriptor(data.ReadParcelable<AudioZoneDescriptor>());
            if (!zoneDescriptor) {
                HiLog::Error(LABEL, "Read [AudioZoneDescriptor] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t reason = data.ReadInt32();
            ErrCode errCode = OnAudioZoneChange(zoneId, *zoneDescriptor, reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_ON_INTERRUPT_EVENT: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::map<AudioInterrupt, int32_t>> ipcInterrupts;
            int32_t ipcInterruptsSize = data.ReadInt32();
            if (ipcInterruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < ipcInterruptsSize; ++i1) {
                std::map<AudioInterrupt, int32_t> value1;
                int32_t value1Size = data.ReadInt32();
                if (value1Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The map size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }

                for (int32_t i2 = 0; i2 < value1Size; ++i2) {
                    std::unique_ptr<AudioInterrupt> key2(data.ReadParcelable<AudioInterrupt>());
                    if (!key2) {
                        HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                        return ERR_INVALID_DATA;
                    }

                    int32_t value2 = data.ReadInt32();
                    value1[*key2] = value2;
                }
                ipcInterrupts.push_back(value1);
            }
            int32_t reason = data.ReadInt32();
            ErrCode errCode = OnInterruptEvent(zoneId, ipcInterrupts, reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_ON_INTERRUPT_EVENT_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT_IN_INT: {
            int32_t zoneId = data.ReadInt32();
            std::string deviceTag = Str16ToStr8(data.ReadString16());
            std::vector<std::map<AudioInterrupt, int32_t>> ipcInterrupts;
            int32_t ipcInterruptsSize = data.ReadInt32();
            if (ipcInterruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < ipcInterruptsSize; ++i3) {
                std::map<AudioInterrupt, int32_t> value3;
                int32_t value3Size = data.ReadInt32();
                if (value3Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The map size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }

                for (int32_t i4 = 0; i4 < value3Size; ++i4) {
                    std::unique_ptr<AudioInterrupt> key4(data.ReadParcelable<AudioInterrupt>());
                    if (!key4) {
                        HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                        return ERR_INVALID_DATA;
                    }

                    int32_t value4 = data.ReadInt32();
                    value3[*key4] = value4;
                }
                ipcInterrupts.push_back(value3);
            }
            int32_t reason = data.ReadInt32();
            ErrCode errCode = OnInterruptEvent(zoneId, deviceTag, ipcInterrupts, reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_SET_SYSTEM_VOLUME: {
            int32_t zoneId = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            int32_t volumeDegree = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            ErrCode errCode = SetSystemVolume(zoneId, deviceType, volumeType, volumeLevel, volumeDegree, volumeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME: {
            int32_t zoneId = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            int32_t volumeType = data.ReadInt32();
            int32_t outVolume;
            ErrCode errCode = GetSystemVolume(zoneId, deviceType, volumeType, outVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(outVolume)) {
                    HiLog::Error(LABEL, "Write [outVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE: {
            int32_t zoneId = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            int32_t volumeType = data.ReadInt32();
            int32_t outVolume;
            ErrCode errCode = GetSystemVolumeDegree(zoneId, deviceType, volumeType, outVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(outVolume)) {
                    HiLog::Error(LABEL, "Write [outVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace AudioStandard
} // namespace OHOS
