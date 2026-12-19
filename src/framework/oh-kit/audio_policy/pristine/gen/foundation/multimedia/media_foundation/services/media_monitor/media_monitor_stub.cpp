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

#include "media_monitor_stub.h"

namespace OHOS {
namespace Media {
namespace MediaMonitor {

int32_t MediaMonitorStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IMediaMonitorIpcCode>(code)) {
        case IMediaMonitorIpcCode::COMMAND_WRITE_LOG_MSG: {
            std::unique_ptr<EventBean> bean(data.ReadParcelable<EventBean>());
            if (!bean) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = WriteLogMsg(*bean);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_AUDIO_ROUTE_MSG: {
            std::unordered_map<int32_t, MonitorDeviceInfo> preferredDevices;
            int32_t result;
            ErrCode errCode = GetAudioRouteMsg(preferredDevices, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (preferredDevices.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(preferredDevices.size());
                for (auto it1 = preferredDevices.begin(); it1 != preferredDevices.end(); ++it1) {
                    if (!reply.WriteInt32((it1->first))) {
                        return ERR_INVALID_DATA;
                    }
                    if (!reply.WriteParcelable(&(it1->second))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_WRITE_AUDIO_BUFFER: {
            std::string fileName = Str16ToStr8(data.ReadString16());
            AudioDumpBuffer buffer;
            if (!data.ReadUint32(buffer.size)) {
                return ERR_INVALID_DATA;
            }
            auto readbuffer = data.ReadRawData(buffer.size);
            if (readbuffer == nullptr) {
                return ERR_INVALID_DATA;
            }
            ErrCode bufferoutError = buffer.RawDataCpy(readbuffer);
            if (bufferoutError) {
                return bufferoutError;
            }
            int32_t result;
            ErrCode errCode = WriteAudioBuffer(fileName, buffer, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_SET_MEDIA_PARAMETERS: {
            std::string dumpType = Str16ToStr8(data.ReadString16());
            std::string dumpEnable = Str16ToStr8(data.ReadString16());
            int32_t result;
            ErrCode errCode = SetMediaParameters(dumpType, dumpEnable, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_PCM_DUMP_STATUS: {
            int32_t dumpEnable;
            int32_t result;
            ErrCode errCode = GetPcmDumpStatus(dumpEnable, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(dumpEnable)) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_ERASE_PREFERRED_DEVICE_BY_TYPE: {
            int32_t preferredType = data.ReadInt32();
            int32_t result;
            ErrCode errCode = ErasePreferredDeviceByType(preferredType, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_AUDIO_EXCLUDED_DEVICES_MSG: {
            std::unordered_map<int32_t, std::vector<MonitorDeviceInfo>> excludedDevices;
            int32_t result;
            ErrCode errCode = GetAudioExcludedDevicesMsg(excludedDevices, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (excludedDevices.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(excludedDevices.size());
                for (auto it2 = excludedDevices.begin(); it2 != excludedDevices.end(); ++it2) {
                    if (!reply.WriteInt32((it2->first))) {
                        return ERR_INVALID_DATA;
                    }
                    if ((it2->second).size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                        return ERR_INVALID_DATA;
                    }
                    reply.WriteInt32((it2->second).size());
                    for (auto it3 = (it2->second).begin(); it3 != (it2->second).end(); ++it3) {
                        if (!reply.WriteParcelable(&(*it3))) {
                            return ERR_INVALID_DATA;
                        }
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_COLLABORATIVE_DEVICE_STATE: {
            std::unordered_map<std::string, uint32_t> addressToCollaborativeEnabledMap;
            int32_t result;
            ErrCode errCode = GetCollaborativeDeviceState(addressToCollaborativeEnabledMap, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (addressToCollaborativeEnabledMap.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(addressToCollaborativeEnabledMap.size());
                for (auto it4 = addressToCollaborativeEnabledMap.begin(); it4 != addressToCollaborativeEnabledMap.end(); ++it4) {
                    if (!reply.WriteString16(Str8ToStr16((it4->first)))) {
                        return ERR_INVALID_DATA;
                    }
                    if (!reply.WriteUint32((it4->second))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_AUDIO_APP_SESSION_MSG: {
            std::unordered_map<int32_t, bool> avSessionMap;
            int32_t result;
            ErrCode errCode = GetAudioAppSessionMsg(avSessionMap, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (avSessionMap.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(avSessionMap.size());
                for (auto it5 = avSessionMap.begin(); it5 != avSessionMap.end(); ++it5) {
                    if (!reply.WriteInt32((it5->first))) {
                        return ERR_INVALID_DATA;
                    }
                    if (!reply.WriteInt32((it5->second) ? 1 : 0)) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_AUDIO_APP_BACK_TASK_MSG: {
            std::unordered_map<int32_t, bool> backTaskMap;
            int32_t result;
            ErrCode errCode = GetAudioAppBackTaskMsg(backTaskMap, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (backTaskMap.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }

                reply.WriteInt32(backTaskMap.size());
                for (auto it6 = backTaskMap.begin(); it6 != backTaskMap.end(); ++it6) {
                    if (!reply.WriteInt32((it6->first))) {
                        return ERR_INVALID_DATA;
                    }
                    if (!reply.WriteInt32((it6->second) ? 1 : 0)) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_DISTRIBUTED_DEVICE_INFO: {
            std::vector<std::string> deviceInfos;
            int32_t result;
            ErrCode errCode = GetDistributedDeviceInfo(deviceInfos, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (deviceInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(deviceInfos.size());
                for (auto it7 = deviceInfos.begin(); it7 != deviceInfos.end(); ++it7) {
                    if (!reply.WriteString16(Str8ToStr16((*it7)))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_DISTRIBUTED_SCENE_INFO: {
            std::string sceneInfo;
            int32_t result;
            ErrCode errCode = GetDistributedSceneInfo(sceneInfo, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(sceneInfo))) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_DM_DEVICE_INFO: {
            std::vector<MonitorDmDeviceInfo> dmDeviceInfos;
            int32_t result;
            ErrCode errCode = GetDmDeviceInfo(dmDeviceInfos, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (dmDeviceInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(dmDeviceInfos.size());
                for (auto it8 = dmDeviceInfos.begin(); it8 != dmDeviceInfos.end(); ++it8) {
                    if (!reply.WriteParcelable(&(*it8))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IMediaMonitorIpcCode::COMMAND_GET_UNIFIED_FAULT_CODE_RECORDS: {
            std::vector<std::string> faultRecords;
            int32_t result;
            ErrCode errCode = GetUnifiedFaultCodeRecords(faultRecords, result);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (faultRecords.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(faultRecords.size());
                for (auto it9 = faultRecords.begin(); it9 != faultRecords.end(); ++it9) {
                    if (!reply.WriteString16(Str8ToStr16((*it9)))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result)) {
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
} // namespace MediaMonitor
} // namespace Media
} // namespace OHOS
