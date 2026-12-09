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

#include "standard_sle_audio_operation_callback_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardSleAudioOperationCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IStandardSleAudioOperationCallbackIpcCode>(code)) {
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_AUDIO_DEVICE_LIST: {
            std::vector<AudioDeviceDescriptor> devices;
            ErrCode errCode = GetSleAudioDeviceList(devices);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (devices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(devices.size());
                for (auto it1 = devices.begin(); it1 != devices.end(); ++it1) {
                    if (!reply.WriteParcelable(&(*it1))) {
                        HiLog::Error(LABEL, "Write [(*it1)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_VIRTUAL_AUDIO_DEVICE_LIST: {
            std::vector<AudioDeviceDescriptor> devices;
            ErrCode errCode = GetSleVirtualAudioDeviceList(devices);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (devices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(devices.size());
                for (auto it2 = devices.begin(); it2 != devices.end(); ++it2) {
                    if (!reply.WriteParcelable(&(*it2))) {
                        HiLog::Error(LABEL, "Write [(*it2)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_IN_BAND_RING_OPEN: {
            std::string device = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsInBandRingOpen(device, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SUPPORT_STREAM_TYPE: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t retType;
            ErrCode errCode = GetSupportStreamType(device, retType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(retType)) {
                    HiLog::Error(LABEL, "Write [retType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_ACTIVE_SINK_DEVICE: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t streamType = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = SetActiveSinkDevice(device, streamType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_START_PLAYING: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t streamType = data.ReadUint32();
            int32_t timeoutMs = data.ReadInt32();
            int32_t ret;
            ErrCode errCode = StartPlaying(device, streamType, timeoutMs, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_STOP_PLAYING: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t streamType = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = StopPlaying(device, streamType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_CONNECT_ALLOWED_PROFILES: {
            std::string remoteAddr = Str16ToStr8(data.ReadString16());
            int32_t ret;
            ErrCode errCode = ConnectAllowedProfiles(remoteAddr, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME: {
            std::string remoteAddr = Str16ToStr8(data.ReadString16());
            uint32_t volume = data.ReadUint32();
            uint32_t streamType = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = SetDeviceAbsVolume(remoteAddr, volume, streamType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_SEND_USER_SELECTION: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t sleStreamType = data.ReadUint32();
            int32_t eventType = data.ReadInt32();
            int32_t ret;
            ErrCode errCode = SendUserSelection(device, sleStreamType, eventType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_RENDER_POSITION: {
            std::string device = Str16ToStr8(data.ReadString16());
            uint32_t delayValue;
            ErrCode errCode = GetRenderPosition(device, delayValue);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(delayValue)) {
                    HiLog::Error(LABEL, "Write [delayValue] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_DEVICE_PRODUCT_ID: {
            std::string remoteAddr = Str16ToStr8(data.ReadString16());
            std::string productId;
            ErrCode errCode = GetDeviceProductId(remoteAddr, productId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(productId))) {
                    HiLog::Error(LABEL, "Write [productId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED: {
            std::string remoteAddr = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsAudioLoopbackSupported(remoteAddr, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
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
