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

#include "standard_audio_routing_manager_listener_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardAudioRoutingManagerListenerStub::OnRemoteRequest(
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
    switch (static_cast<IStandardAudioRoutingManagerListenerIpcCode>(code)) {
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_ROUTING_ROLE_CHANGE: {
            std::shared_ptr<AudioDeviceDescriptor> descriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!descriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t type = data.ReadInt32();
            ErrCode errCode = OnDistributedRoutingRoleChange(descriptor, type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_OUTPUT_DEVICE_REFINED: {
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> descs;
            int32_t descsSize = data.ReadInt32();
            if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < descsSize; ++i1) {
                std::shared_ptr<AudioDeviceDescriptor> value1 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value1) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                descs.push_back(value1);
            }
            std::unique_ptr<FetchDeviceInfo> fetchDeviceInfo(data.ReadParcelable<FetchDeviceInfo>());
            if (!fetchDeviceInfo) {
                HiLog::Error(LABEL, "Read [FetchDeviceInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioOutputDeviceRefined(descs, *fetchDeviceInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(descs.size());
                for (auto it2 = descs.begin(); it2 != descs.end(); ++it2) {
                    if (!reply.WriteParcelable((*it2).get())) {
                        HiLog::Error(LABEL, "Write [(*it2)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_INPUT_DEVICE_REFINED: {
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> descs;
            int32_t descsSize = data.ReadInt32();
            if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < descsSize; ++i3) {
                std::shared_ptr<AudioDeviceDescriptor> value3 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value3) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                descs.push_back(value3);
            }
            int32_t routerType = data.ReadInt32();
            int32_t sourceType = data.ReadInt32();
            int32_t clientUid = data.ReadInt32();
            int32_t audioPipeType = data.ReadInt32();
            ErrCode errCode = OnAudioInputDeviceRefined(descs, routerType, sourceType, clientUid, audioPipeType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(descs.size());
                for (auto it4 = descs.begin(); it4 != descs.end(); ++it4) {
                    if (!reply.WriteParcelable((*it4).get())) {
                        HiLog::Error(LABEL, "Write [(*it4)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_GET_SPLIT_INFO_REFINED: {
            std::string splitInfo;
            ErrCode errCode = GetSplitInfoRefined(splitInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(splitInfo))) {
                    HiLog::Error(LABEL, "Write [splitInfo] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_OUTPUT_CHANGE: {
            bool isRemote = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnDistributedOutputChange(isRemote);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_DUP_DEVICE_REFINED: {
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> descs;
            int32_t descsSize = data.ReadInt32();
            if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i5 = 0; i5 < descsSize; ++i5) {
                std::shared_ptr<AudioDeviceDescriptor> value5 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value5) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                descs.push_back(value5);
            }
            std::unique_ptr<FetchDeviceInfo> fetchDeviceInfo(data.ReadParcelable<FetchDeviceInfo>());
            if (!fetchDeviceInfo) {
                HiLog::Error(LABEL, "Read [FetchDeviceInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioDupDeviceRefined(descs, *fetchDeviceInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(descs.size());
                for (auto it6 = descs.begin(); it6 != descs.end(); ++it6) {
                    if (!reply.WriteParcelable((*it6).get())) {
                        HiLog::Error(LABEL, "Write [(*it6)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_SERVICE_ONLINE: {
            ErrCode errCode = OnDistributedServiceOnline();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioRoutingManagerListenerIpcCode::COMMAND_SET_SPLIT_MODE_READY_REFINED: {
            ErrCode errCode = SetSplitModeReadyRefined();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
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
