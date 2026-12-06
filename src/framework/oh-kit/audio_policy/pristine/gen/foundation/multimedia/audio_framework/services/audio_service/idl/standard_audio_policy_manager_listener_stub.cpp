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

#include "standard_audio_policy_manager_listener_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardAudioPolicyManagerListenerStub::OnRemoteRequest(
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
    switch (static_cast<IStandardAudioPolicyManagerListenerIpcCode>(code)) {
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_INTERRUPT: {
            std::unique_ptr<InterruptEventInternal> interruptEvent(data.ReadParcelable<InterruptEventInternal>());
            if (!interruptEvent) {
                HiLog::Error(LABEL, "Read [InterruptEventInternal] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnInterrupt(*interruptEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_ROUTE_UPDATE: {
            uint32_t routeFlag = data.ReadUint32();
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnRouteUpdate(routeFlag, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_AVAILABLE_DEVICE_CHANGE: {
            uint32_t usage = data.ReadUint32();
            std::unique_ptr<DeviceChangeAction> deviceChangeAction(data.ReadParcelable<DeviceChangeAction>());
            if (!deviceChangeAction) {
                HiLog::Error(LABEL, "Read [DeviceChangeAction] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAvailableDeviceChange(usage, *deviceChangeAction);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_CLIENT_TYPE: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            uint32_t uid = data.ReadUint32();
            bool ret;
            ErrCode errCode = OnQueryClientType(bundleName, uid, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_CHECK_CLIENT_INFO: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            int32_t uid;
            int32_t pid = data.ReadInt32();
            bool ret;
            ErrCode errCode = OnCheckClientInfo(bundleName, uid, pid, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(uid)) {
                    HiLog::Error(LABEL, "Write [uid] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(ret ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_CHECK_MEDIA_CONTROLLER_BUNDLE: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = OnCheckMediaControllerBundle(bundleName, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_IS_FORCE_GET_ZONE_DEVICE: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = OnQueryIsForceGetZoneDevice(bundleName, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_CHECK_V_K_B_INFO: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool isValid;
            ErrCode errCode = OnCheckVKBInfo(bundleName, isValid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isValid ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isValid] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_ALLOWED_PLAYBACK: {
            int32_t uid = data.ReadInt32();
            int32_t pid = data.ReadInt32();
            bool ret;
            ErrCode errCode = OnQueryAllowedPlayback(uid, pid, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_BACKGROUND_MUTE: {
            int32_t uid = data.ReadInt32();
            ErrCode errCode = OnBackgroundMute(uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_BUNDLE_NAME_IS_IN_LIST: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            std::string listType = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = OnQueryBundleNameIsInList(bundleName, listType, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_DEVICE_VOLUME_BEHAVIOR: {
            VolumeBehavior volumeBehavior;
            ErrCode errCode = OnQueryDeviceVolumeBehavior(volumeBehavior);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&volumeBehavior)) {
                    HiLog::Error(LABEL, "Write [volumeBehavior] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_IS_FORCE_GET_DEV_BY_VOLUME_TYPE: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = OnQueryIsForceGetDevByVolumeType(bundleName, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_ON_QUERY_USE_SYSTEM_PREFERRED_DEVICE_FOR_VOLUME: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = OnQueryUseSystemPreferredDeviceForVolume(bundleName, ret);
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
        case IStandardAudioPolicyManagerListenerIpcCode::COMMAND_START_VOICE_BROADCAST: {
            uint32_t sessionId = data.ReadUint32();
            std::string cellularRecordPhoneNum = Str16ToStr8(data.ReadString16());
            ErrCode errCode = StartVoiceBroadcast(sessionId, cellularRecordPhoneNum);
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
