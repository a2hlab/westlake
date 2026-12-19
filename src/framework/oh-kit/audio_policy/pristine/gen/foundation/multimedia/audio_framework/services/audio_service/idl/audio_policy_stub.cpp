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

#include "audio_policy_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t AudioPolicyStub::OnRemoteRequest(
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
    switch (static_cast<IAudioPolicyIpcCode>(code)) {
        case IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel;
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = GetMaxVolumeLevel(volumeType, volumeLevel, deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeLevel)) {
                    HiLog::Error(LABEL, "Write [volumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel;
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = GetMinVolumeLevel(volumeType, volumeLevel, deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeLevel)) {
                    HiLog::Error(LABEL, "Write [volumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_LEGACY: {
            int32_t streamTypeIn = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            ErrCode errCode = SetSystemVolumeLevelLegacy(streamTypeIn, volumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetSystemVolumeLevel(volumeType, volumeLevel, volumeFlag, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID: {
            int32_t appUid = data.ReadInt32();
            int32_t volumePercentage = data.ReadInt32();
            ErrCode errCode = SetSystemAppVolumePercentageForUid(appUid, volumePercentage);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_APP_VOLUME_MUTED: {
            int32_t appUid = data.ReadInt32();
            bool muted = data.ReadInt32() == 1 ? true : false;
            int32_t volumeFlag = data.ReadInt32();
            ErrCode errCode = SetAppVolumeMuted(appUid, muted, volumeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_APP_RING_MUTED: {
            int32_t appUid = data.ReadInt32();
            bool muted = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAppRingMuted(appUid, muted);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_ADJUST_VOLUME_FOR_ZONE: {
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = SetAdjustVolumeForZone(zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_APP_VOLUME_MUTE: {
            int32_t appUid = data.ReadInt32();
            bool muted = data.ReadInt32() == 1 ? true : false;
            bool isMute;
            ErrCode errCode = IsAppVolumeMute(appUid, muted, isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isMute ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isMute] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SELF_APP_VOLUME_LEVEL: {
            int32_t volumeLevel = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            ErrCode errCode = SetSelfAppVolumeLevel(volumeLevel, volumeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_WITH_DEVICE: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            ErrCode errCode = SetSystemVolumeLevelWithDevice(volumeType, volumeLevel, deviceType, volumeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_LEVEL: {
            int32_t volumeType = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            int32_t volumeLevel;
            ErrCode errCode = GetSystemVolumeLevel(volumeType, uid, volumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeLevel)) {
                    HiLog::Error(LABEL, "Write [volumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID: {
            int32_t appUid = data.ReadInt32();
            int32_t volumePercentage;
            ErrCode errCode = GetSystemAppVolumePercentageForUid(appUid, volumePercentage);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumePercentage)) {
                    HiLog::Error(LABEL, "Write [volumePercentage] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SELF_APP_VOLUME_LEVEL: {
            int32_t volumeLevel;
            ErrCode errCode = GetSelfAppVolumeLevel(volumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeLevel)) {
                    HiLog::Error(LABEL, "Write [volumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE_LEGACY: {
            int32_t volumeType = data.ReadInt32();
            bool mute = data.ReadInt32() == 1 ? true : false;
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetStreamMuteLegacy(volumeType, mute, deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE: {
            int32_t volumeType = data.ReadInt32();
            bool mute = data.ReadInt32() == 1 ? true : false;
            int32_t deviceType = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            ErrCode errCode = SetStreamMute(volumeType, mute, deviceType, volumeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE: {
            int32_t volumeType = data.ReadInt32();
            bool retMute;
            ErrCode errCode = GetStreamMute(volumeType, retMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retMute ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retMute] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE: {
            int32_t volumeType = data.ReadInt32();
            bool retActive;
            ErrCode errCode = IsStreamActive(volumeType, retActive);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retActive ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retActive] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE_BY_STREAM_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            bool active;
            ErrCode errCode = IsStreamActiveByStreamUsage(streamUsage, active);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(active ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [active] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ACTIVE: {
            int32_t deviceType = data.ReadInt32();
            bool active = data.ReadInt32() == 1 ? true : false;
            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetDeviceActive(deviceType, active, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_DEVICE_ACTIVE: {
            int32_t deviceType = data.ReadInt32();
            bool retActive;
            ErrCode errCode = IsDeviceActive(deviceType, retActive);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retActive ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retActive] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_OUTPUT_DEVICE: {
            int32_t retDeviceType;
            ErrCode errCode = GetActiveOutputDevice(retDeviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retDeviceType)) {
                    HiLog::Error(LABEL, "Write [retDeviceType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_INPUT_DEVICE: {
            int32_t deviceType;
            ErrCode errCode = GetActiveInputDevice(deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(deviceType)) {
                    HiLog::Error(LABEL, "Write [deviceType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE_LEGACY: {
            int32_t ringMode = data.ReadInt32();
            ErrCode errCode = SetRingerModeLegacy(ringMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE: {
            int32_t ringMode = data.ReadInt32();
            ErrCode errCode = SetRingerMode(ringMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_RINGER_MODE: {
            int32_t retRingMode;
            ErrCode errCode = GetRingerMode(retRingMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retRingMode)) {
                    HiLog::Error(LABEL, "Write [retRingMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SCENE: {
            int32_t scene = data.ReadInt32();
            ErrCode errCode = SetAudioScene(scene);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE: {
            int32_t retScene;
            ErrCode errCode = GetAudioScene(retScene);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retScene)) {
                    HiLog::Error(LABEL, "Write [retScene] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMicrophoneMute(isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_AUDIO_CONFIG: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMicrophoneMuteAudioConfig(isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE_LEGACY: {
            bool retIsMute;
            ErrCode errCode = IsMicrophoneMuteLegacy(retIsMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retIsMute ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retIsMute] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE: {
            bool retIsMute;
            ErrCode errCode = IsMicrophoneMute(retIsMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retIsMute ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retIsMute] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_INTERRUPT_CALLBACK: {
            uint32_t sessionID = data.ReadUint32();
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t clientUid = data.ReadUint32();
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = SetAudioInterruptCallback(sessionID, object, clientUid, zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_INTERRUPT_CALLBACK: {
            uint32_t sessionID = data.ReadUint32();
            int32_t zoneID = data.ReadInt32();
            ErrCode errCode = UnsetAudioInterruptCallback(sessionID, zoneID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ROUTE_CALLBACK: {
            uint32_t sessionID = data.ReadUint32();
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t clientUid = data.ReadUint32();
            ErrCode errCode = SetAudioRouteCallback(sessionID, object, clientUid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_ROUTE_CALLBACK: {
            uint32_t sessionID = data.ReadUint32();
            ErrCode errCode = UnsetAudioRouteCallback(sessionID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_QUERY_CLIENT_TYPE_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetQueryClientTypeCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_CLIENT_INFO_MGR_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioClientInfoMgrCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_V_K_B_INFO_MGR_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioVKBInfoMgrCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CHECK_V_K_B_INFO: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            bool isValid;
            ErrCode errCode = CheckVKBInfo(bundleName, isValid);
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
        case IAudioPolicyIpcCode::COMMAND_SET_QUERY_BUNDLE_NAME_LIST_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetQueryBundleNameListCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_INTERRUPT: {
            std::unique_ptr<AudioInterrupt> audioInterrupt(data.ReadParcelable<AudioInterrupt>());
            if (!audioInterrupt) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t zoneID = data.ReadInt32();
            bool isUpdatedAudioStrategy = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ActivateAudioInterrupt(*audioInterrupt, zoneID, isUpdatedAudioStrategy);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_INTERRUPT: {
            std::unique_ptr<AudioInterrupt> audioInterrupt(data.ReadParcelable<AudioInterrupt>());
            if (!audioInterrupt) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t zoneId = data.ReadInt32();
            bool isRemoveFocusHis = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = DeactivateAudioInterrupt(*audioInterrupt, zoneId, isRemoveFocusHis);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_MANAGER_INTERRUPT_CALLBACK: {
            int32_t clientId = data.ReadInt32();
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioManagerInterruptCallback(clientId, object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_MANAGER_INTERRUPT_CALLBACK: {
            int32_t clientId = data.ReadInt32();
            ErrCode errCode = UnsetAudioManagerInterruptCallback(clientId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REQUEST_AUDIO_FOCUS: {
            int32_t clientId = data.ReadInt32();
            std::unique_ptr<AudioInterrupt> audioInterrupt(data.ReadParcelable<AudioInterrupt>());
            if (!audioInterrupt) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RequestAudioFocus(clientId, *audioInterrupt);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ABANDON_AUDIO_FOCUS: {
            int32_t clientId = data.ReadInt32();
            std::unique_ptr<AudioInterrupt> audioInterrupt(data.ReadParcelable<AudioInterrupt>());
            if (!audioInterrupt) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AbandonAudioFocus(clientId, *audioInterrupt);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS: {
            int32_t zoneId = data.ReadInt32();
            int32_t retStreamType;
            ErrCode errCode = GetStreamInFocus(zoneId, retStreamType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retStreamType)) {
                    HiLog::Error(LABEL, "Write [retStreamType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SESSION_INFO_IN_FOCUS: {
            AudioInterrupt audioInterrupt;
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = GetSessionInfoInFocus(audioInterrupt, zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&audioInterrupt)) {
                    HiLog::Error(LABEL, "Write [audioInterrupt] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_DEVICES: {
            int32_t deviceFlag = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevicesList;
            ErrCode errCode = GetDevices(deviceFlag, retDevicesList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevicesList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevicesList.size());
                for (auto it1 = retDevicesList.begin(); it1 != retDevicesList.end(); ++it1) {
                    if (!reply.WriteParcelable((*it1).get())) {
                        HiLog::Error(LABEL, "Write [(*it1)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_ENHANCED_ROUTING_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsEnhancedRoutingSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SELECT_OUTPUT_DEVICE: {
            sptr<AudioRendererFilter> audioRendererFilter = sptr<AudioRendererFilter>(data.ReadParcelable<AudioRendererFilter>());
            if (!audioRendererFilter) {
                HiLog::Error(LABEL, "Read [AudioRendererFilter] failed!");
                return ERR_INVALID_DATA;
            }
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> audioDeviceDescriptors;
            int32_t audioDeviceDescriptorsSize = data.ReadInt32();
            if (audioDeviceDescriptorsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < audioDeviceDescriptorsSize; ++i2) {
                std::shared_ptr<AudioDeviceDescriptor> value2 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value2) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                audioDeviceDescriptors.push_back(value2);
            }
            int32_t audioDeviceSelectMode = data.ReadInt32();
            ErrCode errCode = SelectOutputDevice(audioRendererFilter, audioDeviceDescriptors, audioDeviceSelectMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SELECTED_DEVICE_INFO: {
            int32_t uid = data.ReadInt32();
            int32_t pid = data.ReadInt32();
            int32_t streamType = data.ReadInt32();
            std::string retStr;
            ErrCode errCode = GetSelectedDeviceInfo(uid, pid, streamType, retStr);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(retStr))) {
                    HiLog::Error(LABEL, "Write [retStr] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE: {
            sptr<AudioCapturerFilter> audioCapturerFilter = sptr<AudioCapturerFilter>(data.ReadParcelable<AudioCapturerFilter>());
            if (!audioCapturerFilter) {
                HiLog::Error(LABEL, "Read [AudioCapturerFilter] failed!");
                return ERR_INVALID_DATA;
            }
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> audioDeviceDescriptors;
            int32_t audioDeviceDescriptorsSize = data.ReadInt32();
            if (audioDeviceDescriptorsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < audioDeviceDescriptorsSize; ++i3) {
                std::shared_ptr<AudioDeviceDescriptor> value3 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value3) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                audioDeviceDescriptors.push_back(value3);
            }
            ErrCode errCode = SelectInputDevice(audioCapturerFilter, audioDeviceDescriptors);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CREATE_RENDERER_CLIENT: {
            std::shared_ptr<AudioStreamDescriptor> streamDesc = std::shared_ptr<AudioStreamDescriptor>(data.ReadParcelable<AudioStreamDescriptor>());
            if (!streamDesc) {
                HiLog::Error(LABEL, "Read [AudioStreamDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            uint32_t flag;
            uint32_t sessionId = data.ReadUint32();
            std::string networkId;
            ErrCode errCode = CreateRendererClient(streamDesc, flag, sessionId, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(streamDesc.get())) {
                    HiLog::Error(LABEL, "Write [streamDesc] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(flag)) {
                    HiLog::Error(LABEL, "Write [flag] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(sessionId)) {
                    HiLog::Error(LABEL, "Write [sessionId] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteString16(Str8ToStr16(networkId))) {
                    HiLog::Error(LABEL, "Write [networkId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CREATE_CAPTURER_CLIENT: {
            std::shared_ptr<AudioStreamDescriptor> streamDesc = std::shared_ptr<AudioStreamDescriptor>(data.ReadParcelable<AudioStreamDescriptor>());
            if (!streamDesc) {
                HiLog::Error(LABEL, "Read [AudioStreamDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            uint32_t flag;
            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = CreateCapturerClient(streamDesc, flag, sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(flag)) {
                    HiLog::Error(LABEL, "Write [flag] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(sessionId)) {
                    HiLog::Error(LABEL, "Write [sessionId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REGISTER_TRACKER: {
            int32_t mode = data.ReadInt32();
            std::unique_ptr<AudioStreamChangeInfo> streamChangeInfo(data.ReadParcelable<AudioStreamChangeInfo>());
            if (!streamChangeInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamChangeInfo] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterTracker(mode, *streamChangeInfo, object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UPDATE_TRACKER: {
            int32_t mode = data.ReadInt32();
            std::unique_ptr<AudioStreamChangeInfo> streamChangeInfo(data.ReadParcelable<AudioStreamChangeInfo>());
            if (!streamChangeInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamChangeInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateTracker(mode, *streamChangeInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS: {
            std::vector<std::shared_ptr<AudioRendererChangeInfo>> audioRendererChangeInfos;
            ErrCode errCode = GetCurrentRendererChangeInfos(audioRendererChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (audioRendererChangeInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(audioRendererChangeInfos.size());
                for (auto it4 = audioRendererChangeInfos.begin(); it4 != audioRendererChangeInfos.end(); ++it4) {
                    if (!reply.WriteParcelable((*it4).get())) {
                        HiLog::Error(LABEL, "Write [(*it4)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_CURRENT_CAPTURER_CHANGE_INFOS: {
            std::vector<std::shared_ptr<AudioCapturerChangeInfo>> audioCapturerChangeInfos;
            ErrCode errCode = GetCurrentCapturerChangeInfos(audioCapturerChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (audioCapturerChangeInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(audioCapturerChangeInfos.size());
                for (auto it5 = audioCapturerChangeInfos.begin(); it5 != audioCapturerChangeInfos.end(); ++it5) {
                    if (!reply.WriteParcelable((*it5).get())) {
                        HiLog::Error(LABEL, "Write [(*it5)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_LOW_POWER_VOLUME: {
            int32_t streamId = data.ReadInt32();
            float volume = data.ReadFloat();
            ErrCode errCode = SetLowPowerVolume(streamId, volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_LOW_POWER_VOLUME: {
            int32_t streamId = data.ReadInt32();
            float retVolume;
            ErrCode errCode = GetLowPowerVolume(streamId, retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retVolume)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UPDATE_STREAM_STATE: {
            int32_t clientUid = data.ReadInt32();
            int32_t streamSetState = data.ReadInt32();
            int32_t streamUsage = data.ReadInt32();
            ErrCode errCode = UpdateStreamState(clientUid, streamSetState, streamUsage);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME: {
            int32_t streamId = data.ReadInt32();
            float retVolume;
            ErrCode errCode = GetSingleStreamVolume(streamId, retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retVolume)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_VOLUME_GROUP_INFOS: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            std::vector<sptr<VolumeGroupInfo>> infos;
            ErrCode errCode = GetVolumeGroupInfos(networkId, infos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (infos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(infos.size());
                for (auto it6 = infos.begin(); it6 != infos.end(); ++it6) {
                    if (!reply.WriteParcelable((*it6))) {
                        HiLog::Error(LABEL, "Write [(*it6)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_NETWORK_ID_BY_GROUP_ID: {
            int32_t groupId = data.ReadInt32();
            std::string networkId;
            ErrCode errCode = GetNetworkIdByGroupId(groupId, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(networkId))) {
                    HiLog::Error(LABEL, "Write [networkId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_TONE_CONFIG: {
            int32_t ltonetype = data.ReadInt32();
            std::string countryCode = Str16ToStr8(data.ReadString16());
            std::shared_ptr<ToneInfo> config;
            ErrCode errCode = GetToneConfig(ltonetype, countryCode, config);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(config.get())) {
                    HiLog::Error(LABEL, "Write [config] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_TONES: {
            std::string countryCode = Str16ToStr8(data.ReadString16());
            std::vector<int32_t> tones;
            ErrCode errCode = GetSupportedTones(countryCode, tones);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (tones.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(tones.size());
                for (auto it7 = tones.begin(); it7 != tones.end(); ++it7) {
                    if (!reply.WriteInt32((*it7))) {
                        HiLog::Error(LABEL, "Write [(*it7)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_OUTPUT_DEVICE_DESCRIPTORS: {
            std::unique_ptr<AudioRendererInfo> rendererInfo(data.ReadParcelable<AudioRendererInfo>());
            if (!rendererInfo) {
                HiLog::Error(LABEL, "Read [AudioRendererInfo] failed!");
                return ERR_INVALID_DATA;
            }

            bool forceNoBTPermission = data.ReadInt32() == 1 ? true : false;
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevList;
            ErrCode errCode = GetPreferredOutputDeviceDescriptors(*rendererInfo, forceNoBTPermission, retDevList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevList.size());
                for (auto it8 = retDevList.begin(); it8 != retDevList.end(); ++it8) {
                    if (!reply.WriteParcelable((*it8).get())) {
                        HiLog::Error(LABEL, "Write [(*it8)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_INPUT_DEVICE_DESCRIPTORS: {
            std::unique_ptr<AudioCapturerInfo> captureInfo(data.ReadParcelable<AudioCapturerInfo>());
            if (!captureInfo) {
                HiLog::Error(LABEL, "Read [AudioCapturerInfo] failed!");
                return ERR_INVALID_DATA;
            }

            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevList;
            ErrCode errCode = GetPreferredInputDeviceDescriptors(*captureInfo, retDevList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevList.size());
                for (auto it9 = retDevList.begin(); it9 != retDevList.end(); ++it9) {
                    if (!reply.WriteParcelable((*it9).get())) {
                        HiLog::Error(LABEL, "Write [(*it9)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CLIENT_CALLBACKS_ENABLE: {
            int32_t callbackchange = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetClientCallbacksEnable(callbackchange, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_FOCUS_INFO_LIST: {
            std::vector<std::map<AudioInterrupt, int32_t>> focusInfoList;
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = GetAudioFocusInfoList(focusInfoList, zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (focusInfoList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(focusInfoList.size());
                for (auto it10 = focusInfoList.begin(); it10 != focusInfoList.end(); ++it10) {
                    if ((*it10).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                        HiLog::Error(LABEL, "The map size exceeds the security limit!");
                        return ERR_INVALID_DATA;
                    }

                    reply.WriteInt32((*it10).size());
                    for (auto it11 = (*it10).begin(); it11 != (*it10).end(); ++it11) {
                        if (!reply.WriteParcelable(&(it11->first))) {
                            HiLog::Error(LABEL, "Write [(it11->first)] failed!");
                            return ERR_INVALID_DATA;
                        }
                        if (!reply.WriteInt32((it11->second))) {
                            HiLog::Error(LABEL, "Write [(it11->second)] failed!");
                            return ERR_INVALID_DATA;
                        }
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_SOUND_URI: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string uri = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetSystemSoundUri(key, uri);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_URI: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string retUri;
            ErrCode errCode = GetSystemSoundUri(key, retUri);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(retUri))) {
                    HiLog::Error(LABEL, "Write [retUri] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_PATH: {
            int32_t systemSoundType = data.ReadInt32();
            std::string retUri;
            ErrCode errCode = GetSystemSoundPath(systemSoundType, retUri);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(retUri))) {
                    HiLog::Error(LABEL, "Write [retUri] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MIN_STREAM_VOLUME: {
            float retVolume;
            ErrCode errCode = GetMinStreamVolume(retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retVolume)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MAX_STREAM_VOLUME: {
            float retVolume;
            ErrCode errCode = GetMaxStreamVolume(retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retVolume)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MAX_RENDERER_INSTANCES: {
            int32_t ret;
            ErrCode errCode = GetMaxRendererInstances(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_VOLUME_UNADJUSTABLE: {
            bool retIsUnadjustable;
            ErrCode errCode = IsVolumeUnadjustable(retIsUnadjustable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retIsUnadjustable ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retIsUnadjustable] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADJUST_VOLUME_BY_STEP: {
            int32_t adjustType = data.ReadInt32();
            ErrCode errCode = AdjustVolumeByStep(adjustType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADJUST_SYSTEM_VOLUME_BY_STEP: {
            int32_t volumeType = data.ReadInt32();
            int32_t adjustType = data.ReadInt32();
            ErrCode errCode = AdjustSystemVolumeByStep(volumeType, adjustType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_IN_DB: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            float retVolume;
            ErrCode errCode = GetSystemVolumeInDb(volumeType, volumeLevel, deviceType, retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retVolume)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_QUERY_EFFECT_SCENE_MODE: {
            SupportedEffectConfig supportedEffectConfig;
            ErrCode errCode = QueryEffectSceneMode(supportedEffectConfig);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&supportedEffectConfig)) {
                    HiLog::Error(LABEL, "Write [supportedEffectConfig] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_HARDWARE_OUTPUT_SAMPLING_RATE: {
            std::shared_ptr<AudioDeviceDescriptor> desc = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!desc) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t ret;
            ErrCode errCode = GetHardwareOutputSamplingRate(desc, ret);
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
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_CAPTURER_MICROPHONE_DESCRIPTORS: {
            int32_t sessionId = data.ReadInt32();
            std::vector<sptr<MicrophoneDescriptor>> retMicList;
            ErrCode errCode = GetAudioCapturerMicrophoneDescriptors(sessionId, retMicList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retMicList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retMicList.size());
                for (auto it12 = retMicList.begin(); it12 != retMicList.end(); ++it12) {
                    if (!reply.WriteParcelable((*it12))) {
                        HiLog::Error(LABEL, "Write [(*it12)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_MICROPHONES: {
            std::vector<sptr<MicrophoneDescriptor>> retMicList;
            ErrCode errCode = GetAvailableMicrophones(retMicList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retMicList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retMicList.size());
                for (auto it13 = retMicList.begin(); it13 != retMicList.end(); ++it13) {
                    if (!reply.WriteParcelable((*it13))) {
                        HiLog::Error(LABEL, "Write [(*it13)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME_SUPPORTED: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            bool support = data.ReadInt32() == 1 ? true : false;
            int32_t volume = data.ReadInt32();
            ErrCode errCode = SetDeviceAbsVolumeSupported(macAddress, support, volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_ABS_VOLUME_SCENE: {
            bool retVolume;
            ErrCode errCode = IsAbsVolumeScene(retVolume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retVolume ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retVolume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_A2DP_DEVICE_VOLUME: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            int32_t volume = data.ReadInt32();
            bool updateUi = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetA2dpDeviceVolume(macAddress, volume, updateUi);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_NEARLINK_DEVICE_VOLUME: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            int32_t volumeType = data.ReadInt32();
            int32_t volume = data.ReadInt32();
            bool updateUi = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetNearlinkDeviceVolume(macAddress, volumeType, volume, updateUi);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_DEVICES: {
            int32_t usage = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDeviceList;
            ErrCode errCode = GetAvailableDevices(usage, retDeviceList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDeviceList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDeviceList.size());
                for (auto it14 = retDeviceList.begin(); it14 != retDeviceList.end(); ++it14) {
                    if (!reply.WriteParcelable((*it14).get())) {
                        HiLog::Error(LABEL, "Write [(*it14)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AVAILABLE_DEVICE_CHANGE_CALLBACK: {
            int32_t clientId = data.ReadInt32();
            int32_t usage = data.ReadInt32();
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAvailableDeviceChangeCallback(clientId, usage, object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AVAILABLE_DEVICE_CHANGE_CALLBACK: {
            int32_t clientId = data.ReadInt32();
            int32_t usage = data.ReadInt32();
            ErrCode errCode = UnsetAvailableDeviceChangeCallback(clientId, usage);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED: {
            bool ret;
            ErrCode errCode = IsSpatializationEnabled(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_IN_STRING_OUT_BOOLEAN: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsSpatializationEnabled(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetSpatializationEnabled(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetSpatializationEnabled(selectedAudioDevice, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED: {
            bool ret;
            ErrCode errCode = IsHeadTrackingEnabled(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED_IN_STRING_OUT_BOOLEAN: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsHeadTrackingEnabled(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetHeadTrackingEnabled(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetHeadTrackingEnabled(selectedAudioDevice, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_STATE: {
            int32_t streamUsage = data.ReadInt32();
            AudioSpatializationState retState;
            ErrCode errCode = GetSpatializationState(streamUsage, retState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&retState)) {
                    HiLog::Error(LABEL, "Write [retState] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsSpatializationSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED_FOR_DEVICE: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsSpatializationSupportedForDevice(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsHeadTrackingSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED_FOR_DEVICE: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsHeadTrackingSupportedForDevice(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_STATE: {
            std::unique_ptr<AudioSpatialDeviceState> audioSpatialDeviceState(data.ReadParcelable<AudioSpatialDeviceState>());
            if (!audioSpatialDeviceState) {
                HiLog::Error(LABEL, "Read [AudioSpatialDeviceState] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateSpatialDeviceState(*audioSpatialDeviceState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REGISTER_SPATIALIZATION_STATE_EVENT_LISTENER: {
            uint32_t sessionID = data.ReadUint32();
            int32_t streamUsage = data.ReadInt32();
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterSpatializationStateEventListener(sessionID, streamUsage, object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CONFIG_DISTRIBUTED_ROUTING_ROLE: {
            std::shared_ptr<AudioDeviceDescriptor> descriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!descriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t type = data.ReadInt32();
            ErrCode errCode = ConfigDistributedRoutingRole(descriptor, type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DISTRIBUTED_ROUTING_ROLE_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetDistributedRoutingRoleCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_DISTRIBUTED_ROUTING_ROLE_CALLBACK: {
            ErrCode errCode = UnsetDistributedRoutingRoleCallback();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNREGISTER_SPATIALIZATION_STATE_EVENT_LISTENER: {
            uint32_t sessionID = data.ReadUint32();
            ErrCode errCode = UnregisterSpatializationStateEventListener(sessionID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REGISTER_POLICY_CALLBACK_CLIENT: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t zoneID = data.ReadInt32();
            ErrCode errCode = RegisterPolicyCallbackClient(object, zoneID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REGISTER_AUDIO_ZONE_CLIENT: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterAudioZoneClient(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CREATE_AUDIO_ZONE: {
            std::string name = Str16ToStr8(data.ReadString16());
            std::unique_ptr<AudioZoneContext> context(data.ReadParcelable<AudioZoneContext>());
            if (!context) {
                HiLog::Error(LABEL, "Read [AudioZoneContext] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t zoneId;
            int32_t clientPid = data.ReadInt32();
            ErrCode errCode = CreateAudioZone(name, *context, zoneId, clientPid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(zoneId)) {
                    HiLog::Error(LABEL, "Write [zoneId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RELEASE_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            ErrCode errCode = ReleaseAudioZone(zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_ALL_AUDIO_ZONE: {
            std::vector<std::shared_ptr<AudioZoneDescriptor>> retZoneDesc;
            ErrCode errCode = GetAllAudioZone(retZoneDesc);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retZoneDesc.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retZoneDesc.size());
                for (auto it15 = retZoneDesc.begin(); it15 != retZoneDesc.end(); ++it15) {
                    if (!reply.WriteParcelable((*it15).get())) {
                        HiLog::Error(LABEL, "Write [(*it15)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::shared_ptr<AudioZoneDescriptor> desc;
            ErrCode errCode = GetAudioZone(zoneId, desc);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(desc.get())) {
                    HiLog::Error(LABEL, "Write [desc] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_BIND_DEVICE_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> devices;
            int32_t devicesSize = data.ReadInt32();
            if (devicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i16 = 0; i16 < devicesSize; ++i16) {
                std::shared_ptr<AudioDeviceDescriptor> value16 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value16) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                devices.push_back(value16);
            }
            ErrCode errCode = BindDeviceToAudioZone(zoneId, devices);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UN_BIND_DEVICE_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> devices;
            int32_t devicesSize = data.ReadInt32();
            if (devicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i17 = 0; i17 < devicesSize; ++i17) {
                std::shared_ptr<AudioDeviceDescriptor> value17 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value17) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                devices.push_back(value17);
            }
            ErrCode errCode = UnBindDeviceToAudioZone(zoneId, devices);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_REPORT: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableAudioZoneReport(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_CHANGE_REPORT: {
            int32_t zoneId = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableAudioZoneChangeReport(zoneId, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADD_UID_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            ErrCode errCode = AddUidToAudioZone(zoneId, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_UID_FROM_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            ErrCode errCode = RemoveUidFromAudioZone(zoneId, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADD_STREAM_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::unique_ptr<AudioZoneStream> stream(data.ReadParcelable<AudioZoneStream>());
            if (!stream) {
                HiLog::Error(LABEL, "Read [AudioZoneStream] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AddStreamToAudioZone(zoneId, *stream);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_FROM_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::unique_ptr<AudioZoneStream> stream(data.ReadParcelable<AudioZoneStream>());
            if (!stream) {
                HiLog::Error(LABEL, "Read [AudioZoneStream] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RemoveStreamFromAudioZone(zoneId, *stream);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_ZONE_DEVICE_VISIBLE: {
            bool visible = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetZoneDeviceVisible(visible);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_VOLUME_PROXY: {
            int32_t zoneId = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableSystemVolumeProxy(zoneId, deviceType, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::map<AudioInterrupt, int32_t>> interrupts;
            ErrCode errCode = GetAudioInterruptForZone(zoneId, interrupts);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (interrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(interrupts.size());
                for (auto it18 = interrupts.begin(); it18 != interrupts.end(); ++it18) {
                    if ((*it18).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                        HiLog::Error(LABEL, "The map size exceeds the security limit!");
                        return ERR_INVALID_DATA;
                    }

                    reply.WriteInt32((*it18).size());
                    for (auto it19 = (*it18).begin(); it19 != (*it18).end(); ++it19) {
                        if (!reply.WriteParcelable(&(it19->first))) {
                            HiLog::Error(LABEL, "Write [(it19->first)] failed!");
                            return ERR_INVALID_DATA;
                        }
                        if (!reply.WriteInt32((it19->second))) {
                            HiLog::Error(LABEL, "Write [(it19->second)] failed!");
                            return ERR_INVALID_DATA;
                        }
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE_IN_INT_IN_STRING_OUT_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT: {
            int32_t zoneId = data.ReadInt32();
            std::string deviceTag = Str16ToStr8(data.ReadString16());
            std::vector<std::map<AudioInterrupt, int32_t>> interrupts;
            ErrCode errCode = GetAudioInterruptForZone(zoneId, deviceTag, interrupts);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (interrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(interrupts.size());
                for (auto it20 = interrupts.begin(); it20 != interrupts.end(); ++it20) {
                    if ((*it20).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
                        HiLog::Error(LABEL, "The map size exceeds the security limit!");
                        return ERR_INVALID_DATA;
                    }

                    reply.WriteInt32((*it20).size());
                    for (auto it21 = (*it20).begin(); it21 != (*it20).end(); ++it21) {
                        if (!reply.WriteParcelable(&(it21->first))) {
                            HiLog::Error(LABEL, "Write [(it21->first)] failed!");
                            return ERR_INVALID_DATA;
                        }
                        if (!reply.WriteInt32((it21->second))) {
                            HiLog::Error(LABEL, "Write [(it21->second)] failed!");
                            return ERR_INVALID_DATA;
                        }
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_INTERRUPT_REPORT: {
            int32_t zoneId = data.ReadInt32();
            std::string deviceTag = Str16ToStr8(data.ReadString16());
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableAudioZoneInterruptReport(zoneId, deviceTag, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::map<AudioInterrupt, int32_t>> interrupts;
            int32_t interruptsSize = data.ReadInt32();
            if (interruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i22 = 0; i22 < interruptsSize; ++i22) {
                std::map<AudioInterrupt, int32_t> value22;
                int32_t value22Size = data.ReadInt32();
                if (value22Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The map size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }

                for (int32_t i23 = 0; i23 < value22Size; ++i23) {
                    std::unique_ptr<AudioInterrupt> key23(data.ReadParcelable<AudioInterrupt>());
                    if (!key23) {
                        HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                        return ERR_INVALID_DATA;
                    }

                    int32_t value23 = data.ReadInt32();
                    value22[*key23] = value23;
                }
                interrupts.push_back(value22);
            }
            ErrCode errCode = InjectInterruptToAudioZone(zoneId, interrupts);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT: {
            int32_t zoneId = data.ReadInt32();
            std::string deviceTag = Str16ToStr8(data.ReadString16());
            std::vector<std::map<AudioInterrupt, int32_t>> interrupts;
            int32_t interruptsSize = data.ReadInt32();
            if (interruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i24 = 0; i24 < interruptsSize; ++i24) {
                std::map<AudioInterrupt, int32_t> value24;
                int32_t value24Size = data.ReadInt32();
                if (value24Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The map size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }

                for (int32_t i25 = 0; i25 < value24Size; ++i25) {
                    std::unique_ptr<AudioInterrupt> key25(data.ReadParcelable<AudioInterrupt>());
                    if (!key25) {
                        HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                        return ERR_INVALID_DATA;
                    }

                    int32_t value25 = data.ReadInt32();
                    value24[*key25] = value25;
                }
                interrupts.push_back(value24);
            }
            ErrCode errCode = InjectInterruptToAudioZone(zoneId, deviceTag, interrupts);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CALL_DEVICE_ACTIVE: {
            int32_t deviceType = data.ReadInt32();
            bool active = data.ReadInt32() == 1 ? true : false;
            std::string address = Str16ToStr8(data.ReadString16());
            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetCallDeviceActive(deviceType, active, address, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_CONVERTER_CONFIG: {
            ConverterConfig retCnf;
            ErrCode errCode = GetConverterConfig(retCnf);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&retCnf)) {
                    HiLog::Error(LABEL, "Write [retCnf] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_BLUETOOTH_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> descs;
            ErrCode errCode = GetActiveBluetoothDevice(descs);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(descs.get())) {
                    HiLog::Error(LABEL, "Write [descs] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_HIGH_RESOLUTION_EXIST: {
            bool ret;
            ErrCode errCode = IsHighResolutionExist(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_HIGH_RESOLUTION_EXIST: {
            bool highResExist = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetHighResolutionExist(highResExist);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_SCENE_TYPE: {
            int32_t type;
            ErrCode errCode = GetSpatializationSceneType(type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(type)) {
                    HiLog::Error(LABEL, "Write [type] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE: {
            int32_t spatializationSceneType = data.ReadInt32();
            ErrCode errCode = SetSpatializationSceneType(spatializationSceneType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MAX_AMPLITUDE: {
            int32_t deviceId = data.ReadInt32();
            float retMaxAmplitude;
            ErrCode errCode = GetMaxAmplitude(deviceId, retMaxAmplitude);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(retMaxAmplitude)) {
                    HiLog::Error(LABEL, "Write [retMaxAmplitude] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_DATA_REQUESTED: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsHeadTrackingDataRequested(macAddress, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_REFINER_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioDeviceRefinerCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_REFINER_CALLBACK: {
            ErrCode errCode = UnsetAudioDeviceRefinerCallback();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_TRIGGER_FETCH_DEVICE: {
            std::unique_ptr<AudioStreamDeviceChangeReasonExt> reason(data.ReadParcelable<AudioStreamDeviceChangeReasonExt>());
            if (!reason) {
                HiLog::Error(LABEL, "Read [AudioStreamDeviceChangeReasonExt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = TriggerFetchDevice(*reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DISABLE_SAFE_MEDIA_VOLUME: {
            ErrCode errCode = DisableSafeMediaVolume();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_DEVICES_INNER: {
            int32_t deviceFlag = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevicesList;
            ErrCode errCode = GetDevicesInner(deviceFlag, retDevicesList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevicesList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevicesList.size());
                for (auto it26 = retDevicesList.begin(); it26 != retDevicesList.end(); ++it26) {
                    if (!reply.WriteParcelable((*it26).get())) {
                        HiLog::Error(LABEL, "Write [(*it26)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_PERSISTENT: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            int32_t type = data.ReadInt32();
            ErrCode errCode = SetMicrophoneMutePersistent(isMute, type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_PERSISTENT_MIC_MUTE_STATE: {
            bool retMuteState;
            ErrCode errCode = GetPersistentMicMuteState(retMuteState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retMuteState ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retMuteState] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_EFFECT_PROPERTY: {
            AudioEffectPropertyArray propertyArray;
            ErrCode errCode = GetSupportedAudioEffectProperty(propertyArray);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&propertyArray)) {
                    HiLog::Error(LABEL, "Write [propertyArray] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY: {
            AudioEffectPropertyArray propertyArray;
            ErrCode errCode = GetAudioEffectProperty(propertyArray);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&propertyArray)) {
                    HiLog::Error(LABEL, "Write [propertyArray] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY: {
            std::unique_ptr<AudioEffectPropertyArray> propertyArray(data.ReadParcelable<AudioEffectPropertyArray>());
            if (!propertyArray) {
                HiLog::Error(LABEL, "Read [AudioEffectPropertyArray] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioEffectProperty(*propertyArray);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPTION: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            std::unique_ptr<InterruptEvent> event(data.ReadParcelable<InterruptEvent>());
            if (!event) {
                HiLog::Error(LABEL, "Read [InterruptEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = InjectInterruption(networkId, *event);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_SESSION: {
            int32_t strategy = data.ReadInt32();
            bool stateChangeCallbackFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ActivateAudioSession(strategy, stateChangeCallbackFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_SESSION: {
            ErrCode errCode = DeactivateAudioSession();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SESSION_ACTIVATED: {
            bool retIsActivated;
            ErrCode errCode = IsAudioSessionActivated(retIsActivated);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retIsActivated ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retIsActivated] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_INPUT_DEVICE: {
            int32_t deviceType = data.ReadInt32();
            uint32_t session_ID = data.ReadUint32();
            int32_t sourceType = data.ReadInt32();
            bool isRunning = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetInputDevice(deviceType, session_ID, sourceType, isRunning);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SPLIT_MODE_READY: {
            ErrCode errCode = SetSplitModeReady();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_LOAD_SPLIT_MODULE: {
            std::string splitArgs = Str16ToStr8(data.ReadString16());
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = LoadSplitModule(splitArgs, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_ACTIVE_VOLUME_TYPE: {
            int32_t clientUid = data.ReadInt32();
            int32_t audioStreamType;
            ErrCode errCode = GetSystemActiveVolumeType(clientUid, audioStreamType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(audioStreamType)) {
                    HiLog::Error(LABEL, "Write [audioStreamType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_OUTPUT_DEVICE: {
            sptr<AudioRendererFilter> audioRendererFilter = sptr<AudioRendererFilter>(data.ReadParcelable<AudioRendererFilter>());
            if (!audioRendererFilter) {
                HiLog::Error(LABEL, "Read [AudioRendererFilter] failed!");
                return ERR_INVALID_DATA;
            }
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevicesList;
            ErrCode errCode = GetOutputDevice(audioRendererFilter, retDevicesList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevicesList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevicesList.size());
                for (auto it27 = retDevicesList.begin(); it27 != retDevicesList.end(); ++it27) {
                    if (!reply.WriteParcelable((*it27).get())) {
                        HiLog::Error(LABEL, "Write [(*it27)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_INPUT_DEVICE: {
            sptr<AudioCapturerFilter> audioCapturerFilter = sptr<AudioCapturerFilter>(data.ReadParcelable<AudioCapturerFilter>());
            if (!audioCapturerFilter) {
                HiLog::Error(LABEL, "Read [AudioCapturerFilter] failed!");
                return ERR_INVALID_DATA;
            }
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevicesList;
            ErrCode errCode = GetInputDevice(audioCapturerFilter, retDevicesList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevicesList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevicesList.size());
                for (auto it28 = retDevicesList.begin(); it28 != retDevicesList.end(); ++it28) {
                    if (!reply.WriteParcelable((*it28).get())) {
                        HiLog::Error(LABEL, "Write [(*it28)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_ANAHS_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetAudioDeviceAnahsCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_ANAHS_CALLBACK: {
            ErrCode errCode = UnsetAudioDeviceAnahsCallback();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_ALLOWED_PLAYBACK: {
            int32_t uid = data.ReadInt32();
            int32_t pid = data.ReadInt32();
            uint32_t sessionId = data.ReadUint32();
            int32_t streamUsage = data.ReadInt32();
            bool isAllowed;
            bool silentControl;
            ErrCode errCode = IsAllowedPlayback(uid, pid, sessionId, streamUsage, isAllowed, silentControl);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isAllowed ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isAllowed] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(silentControl ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [silentControl] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_VOICE_RINGTONE_MUTE: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetVoiceRingtoneMute(isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_RENDERER_INFO: {
            std::unique_ptr<AudioRendererInfo> rendererInfo(data.ReadParcelable<AudioRendererInfo>());
            if (!rendererInfo) {
                HiLog::Error(LABEL, "Read [AudioRendererInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetCallbackRendererInfo(*rendererInfo, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_CAPTURER_INFO: {
            std::unique_ptr<AudioCapturerInfo> capturerInfo(data.ReadParcelable<AudioCapturerInfo>());
            if (!capturerInfo) {
                HiLog::Error(LABEL, "Read [AudioCapturerInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetCallbackCapturerInfo(*capturerInfo, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS_BY_UID: {
            int32_t uid = data.ReadInt32();
            int32_t zoneId = data.ReadInt32();
            int32_t retStreamType;
            ErrCode errCode = GetStreamInFocusByUid(uid, zoneId, retStreamType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retStreamType)) {
                    HiLog::Error(LABEL, "Write [retStreamType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_PREFERRED_DEVICE: {
            int32_t preferredType = data.ReadInt32();
            std::shared_ptr<AudioDeviceDescriptor> desc = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!desc) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetPreferredDevice(preferredType, desc, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DEVICE_VOLUME_BEHAVIOR: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t deviceType = data.ReadInt32();
            std::unique_ptr<VolumeBehavior> volumeBehavior(data.ReadParcelable<VolumeBehavior>());
            if (!volumeBehavior) {
                HiLog::Error(LABEL, "Read [VolumeBehavior] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetDeviceVolumeBehavior(networkId, deviceType, *volumeBehavior);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_VIRTUAL_CALL: {
            bool isVirtual = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetVirtualCall(isVirtual);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DEVICE_CONNECTION_STATUS: {
            std::shared_ptr<AudioDeviceDescriptor> desc = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!desc) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool isConnected = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDeviceConnectionStatus(desc, isConnected);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_EXCLUDE_OUTPUT_DEVICES: {
            int32_t audioDevUsage = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> audioDeviceDescriptors;
            int32_t audioDeviceDescriptorsSize = data.ReadInt32();
            if (audioDeviceDescriptorsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i29 = 0; i29 < audioDeviceDescriptorsSize; ++i29) {
                std::shared_ptr<AudioDeviceDescriptor> value29 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value29) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                audioDeviceDescriptors.push_back(value29);
            }
            ErrCode errCode = ExcludeOutputDevices(audioDevUsage, audioDeviceDescriptors);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UNEXCLUDE_OUTPUT_DEVICES: {
            int32_t audioDevUsage = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> audioDeviceDescriptors;
            int32_t audioDeviceDescriptorsSize = data.ReadInt32();
            if (audioDeviceDescriptorsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i30 = 0; i30 < audioDeviceDescriptorsSize; ++i30) {
                std::shared_ptr<AudioDeviceDescriptor> value30 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value30) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                audioDeviceDescriptors.push_back(value30);
            }
            ErrCode errCode = UnexcludeOutputDevices(audioDevUsage, audioDeviceDescriptors);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_EXCLUDED_DEVICES: {
            int32_t audioDevUsage = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> retDevList;
            ErrCode errCode = GetExcludedDevices(audioDevUsage, retDevList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retDevList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retDevList.size());
                for (auto it31 = retDevList.begin(); it31 != retDevList.end(); ++it31) {
                    if (!reply.WriteParcelable((*it31).get())) {
                        HiLog::Error(LABEL, "Write [(*it31)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_FOR_CURRENT_DEVICE: {
            bool ret;
            ErrCode errCode = IsSpatializationEnabledForCurrentDevice(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_QUERY_ALLOWED_PLAYBACK_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetQueryAllowedPlaybackCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ACTIVATE_PREEMPT_MODE: {
            ErrCode errCode = ActivatePreemptMode();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DEACTIVATE_PREEMPT_MODE: {
            ErrCode errCode = DeactivatePreemptMode();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_FAST_PLAYBACK_SUPPORTED: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t usage = data.ReadInt32();
            bool retSupported;
            ErrCode errCode = IsFastPlaybackSupported(*streamInfo, usage, retSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_FAST_RECORDING_SUPPORTED: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t source = data.ReadInt32();
            bool retSupported;
            ErrCode errCode = IsFastRecordingSupported(*streamInfo, source, retSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_MULTICHANNEL_PLAYBACK_SUPPORTED: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t streamUsage = data.ReadInt32();
            bool retSupported;
            ErrCode errCode = IsMultichannelPlaybackSupported(*streamInfo, streamUsage, retSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_DIRECT_PLAYBACK_SUPPORTED: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t streamUsage = data.ReadInt32();
            bool retSupported;
            ErrCode errCode = IsDirectPlaybackSupported(*streamInfo, streamUsage, retSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_OFFLOAD_PLAYBACK_SUPPORTED: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t streamUsage = data.ReadInt32();
            bool retSupported;
            ErrCode errCode = IsOffloadPlaybackSupported(*streamInfo, streamUsage, retSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_DM_DEVICE_TYPE: {
            uint16_t retDeviceType;
            ErrCode errCode = GetDmDeviceType(retDeviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint16(retDeviceType)) {
                    HiLog::Error(LABEL, "Write [retDeviceType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_DIRECT_PLAYBACK_SUPPORT: {
            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t streamUsage = data.ReadInt32();
            int32_t retMode;
            ErrCode errCode = GetDirectPlaybackSupport(*streamInfo, streamUsage, retMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retMode)) {
                    HiLog::Error(LABEL, "Write [retMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_NOTIFY_SESSION_STATE_CHANGE: {
            int32_t uid = data.ReadInt32();
            int32_t pid = data.ReadInt32();
            bool hasSession = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifySessionStateChange(uid, pid, hasSession);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_NOTIFY_FREEZE_STATE_CHANGE: {
            std::set<int32_t> pidList;
            int32_t pidListSize = data.ReadInt32();
            if (pidListSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i32 = 0; i32 < pidListSize; ++i32) {
                int32_t value32 = data.ReadInt32();
                pidList.insert(value32);
            }
            bool isFreeze = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifyFreezeStateChange(pidList, isFreeze);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RESET_ALL_PROXY: {
            ErrCode errCode = ResetAllProxy();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_NOTIFY_PROCESS_BACKGROUND_STATE: {
            int32_t uid = data.ReadInt32();
            int32_t pid = data.ReadInt32();
            ErrCode errCode = NotifyProcessBackgroundState(uid, pid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_BACKGROUND_MUTE_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetBackgroundMuteCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED: {
            int32_t sourceType = data.ReadInt32();
            bool ret;
            ErrCode errCode = IsAcousticEchoCancelerSupported(sourceType, ret);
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
        case IAudioPolicyIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM: {
            int32_t audioType = data.ReadInt32();
            ErrCode errCode = ForceStopAudioStream(audioType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_CAPTURER_FOCUS_AVAILABLE: {
            std::unique_ptr<AudioCapturerInfo> capturerInfo(data.ReadParcelable<AudioCapturerInfo>());
            if (!capturerInfo) {
                HiLog::Error(LABEL, "Read [AudioCapturerInfo] failed!");
                return ERR_INVALID_DATA;
            }

            bool ret;
            ErrCode errCode = IsCapturerFocusAvailable(*capturerInfo, ret);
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
        case IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL_BY_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            int32_t retMaxVolumeLevel;
            ErrCode errCode = GetMaxVolumeLevelByUsage(streamUsage, retMaxVolumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retMaxVolumeLevel)) {
                    HiLog::Error(LABEL, "Write [retMaxVolumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL_BY_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            int32_t retMinVolumeLevel;
            ErrCode errCode = GetMinVolumeLevelByUsage(streamUsage, retMinVolumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retMinVolumeLevel)) {
                    HiLog::Error(LABEL, "Write [retMinVolumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_VOLUME_LEVEL_BY_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            int32_t retVolumeLevel;
            ErrCode errCode = GetVolumeLevelByUsage(streamUsage, retVolumeLevel);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retVolumeLevel)) {
                    HiLog::Error(LABEL, "Write [retVolumeLevel] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE_BY_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            bool isMute;
            ErrCode errCode = GetStreamMuteByUsage(streamUsage, isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isMute ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isMute] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_VOLUME_IN_DB_BY_STREAM: {
            int32_t streamUsage = data.ReadInt32();
            int32_t volumeLevel = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            float ret;
            ErrCode errCode = GetVolumeInDbByStream(streamUsage, volumeLevel, deviceType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_VOLUME_TYPES: {
            std::vector<int32_t> ret;
            ErrCode errCode = GetSupportedAudioVolumeTypes(ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (ret.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(ret.size());
                for (auto it33 = ret.begin(); it33 != ret.end(); ++it33) {
                    if (!reply.WriteInt32((*it33))) {
                        HiLog::Error(LABEL, "Write [(*it33)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_VOLUME_TYPE_BY_STREAM_USAGE: {
            int32_t streamUsage = data.ReadInt32();
            int32_t volumeType;
            ErrCode errCode = GetAudioVolumeTypeByStreamUsage(streamUsage, volumeType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeType)) {
                    HiLog::Error(LABEL, "Write [volumeType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_STREAM_USAGES_BY_VOLUME_TYPE: {
            int32_t audioVolumeType = data.ReadInt32();
            std::vector<int32_t> ret;
            ErrCode errCode = GetStreamUsagesByVolumeType(audioVolumeType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (ret.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(ret.size());
                for (auto it34 = ret.begin(); it34 != ret.end(); ++it34) {
                    if (!reply.WriteInt32((*it34))) {
                        HiLog::Error(LABEL, "Write [(*it34)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_STREAM_USAGE_INFO: {
            std::set<int32_t> streamUsages;
            int32_t streamUsagesSize = data.ReadInt32();
            if (streamUsagesSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i35 = 0; i35 < streamUsagesSize; ++i35) {
                int32_t value35 = data.ReadInt32();
                streamUsages.insert(value35);
            }
            ErrCode errCode = SetCallbackStreamUsageInfo(streamUsages);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UPDATE_DEVICE_INFO: {
            std::shared_ptr<AudioDeviceDescriptor> deviceDesc = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDesc) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t command = data.ReadInt32();
            ErrCode errCode = UpdateDeviceInfo(deviceDesc, command);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SLE_AUDIO_OPERATION_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetSleAudioOperationCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_KARAOKE_PARAMETERS: {
            int32_t deviceType = data.ReadInt32();
            int32_t paramType = data.ReadInt32();
            int32_t value = data.ReadInt32();
            bool ret;
            ErrCode errCode = SetKaraokeParameters(deviceType, paramType, value, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_LOOPBACK_VOLUME: {
            float volume = data.ReadFloat();
            bool ret;
            ErrCode errCode = SetLoopbackVolume(volume, ret);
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
        case IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_VOLUME: {
            float volume;
            bool ret;
            ErrCode errCode = GetLoopbackVolume(volume, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(volume)) {
                    HiLog::Error(LABEL, "Write [volume] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(ret ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED: {
            int32_t mode = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            bool isSupported;
            ErrCode errCode = IsAudioLoopbackSupported(mode, deviceType, isSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_SUPPORTED_DEVICE_PAIRS: {
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> inputDevices;
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> outputDevices;
            int32_t ret;
            ErrCode errCode = GetLoopbackSupportedDevicePairs(inputDevices, outputDevices, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (inputDevices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(inputDevices.size());
                for (auto it36 = inputDevices.begin(); it36 != inputDevices.end(); ++it36) {
                    if (!reply.WriteParcelable((*it36).get())) {
                        HiLog::Error(LABEL, "Write [(*it36)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
                if (outputDevices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(outputDevices.size());
                for (auto it37 = outputDevices.begin(); it37 != outputDevices.end(); ++it37) {
                    if (!reply.WriteParcelable((*it37).get())) {
                        HiLog::Error(LABEL, "Write [(*it37)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_PREFERRED_DEVICE_PAIR: {
            std::shared_ptr<AudioDeviceDescriptor> inputDevice;
            std::shared_ptr<AudioDeviceDescriptor> outputDevice;
            int32_t ret;
            ErrCode errCode = GetLoopbackPreferredDevicePair(inputDevice, outputDevice, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(inputDevice.get())) {
                    HiLog::Error(LABEL, "Write [inputDevice] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteParcelable(outputDevice.get())) {
                    HiLog::Error(LABEL, "Write [outputDevice] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCollaborativePlaybackEnabledForDevice(selectedAudioDevice, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsCollaborativePlaybackSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED_FOR_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool isSupported;
            ErrCode errCode = IsCollaborativePlaybackSupportedForDevice(selectedAudioDevice, isSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled;
            ErrCode errCode = IsCollaborativePlaybackEnabledForDevice(selectedAudioDevice, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(enabled ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [enabled] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_SCENE: {
            int32_t audioSessionScene = data.ReadInt32();
            ErrCode errCode = SetAudioSessionScene(audioSessionScene);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_DEFAULT_OUTPUT_DEVICE: {
            int32_t deviceType;
            ErrCode errCode = GetDefaultOutputDevice(deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(deviceType)) {
                    HiLog::Error(LABEL, "Write [deviceType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE: {
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetDefaultOutputDevice(deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_FORCE_VOLUME_KEY_CONTROL_TYPE: {
            int32_t volumeType = data.ReadInt32();
            int32_t duration = data.ReadInt32();
            int32_t ret;
            ErrCode errCode = ForceVolumeKeyControlType(volumeType, duration, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_QUERY_DEVICE_VOLUME_BEHAVIOR_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetQueryDeviceVolumeBehaviorCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_BROKER: {
            sptr<IRemoteObject> client;
            ErrCode errCode = GetVADeviceBroker(client);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(client)) {
                    HiLog::Error(LABEL, "Write [client] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_CONTROLLER: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            sptr<IRemoteObject> controller;
            ErrCode errCode = GetVADeviceController(macAddress, controller);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(controller)) {
                    HiLog::Error(LABEL, "Write [controller] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_APP_CONCURRENCY_MODE: {
            int32_t appUid = data.ReadInt32();
            int32_t mode = data.ReadInt32();
            ErrCode errCode = SetAppConcurrencyMode(appUid, mode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_APP_SILENT_ON_DISPLAY: {
            int32_t displayId = data.ReadInt32();
            ErrCode errCode = SetAppSilentOnDisplay(displayId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_INTELLIGENT_NOISE_REDUCTION_ENABLED_FOR_CURRENT_DEVICE: {
            int32_t sourceType = data.ReadInt32();
            bool ret;
            ErrCode errCode = IsIntelligentNoiseReductionEnabledForCurrentDevice(sourceType, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_DEGREE: {
            int32_t volumeType = data.ReadInt32();
            int32_t volumeDegree = data.ReadInt32();
            int32_t volumeFlag = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            ErrCode errCode = SetSystemVolumeDegree(volumeType, volumeDegree, volumeFlag, uid);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE: {
            int32_t volumeType = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            int32_t volumeDegree;
            ErrCode errCode = GetSystemVolumeDegree(volumeType, uid, volumeDegree);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeDegree)) {
                    HiLog::Error(LABEL, "Write [volumeDegree] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_DEGREE: {
            int32_t volumeType = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            int32_t volumeDegree;
            ErrCode errCode = GetMinVolumeDegree(volumeType, deviceType, volumeDegree);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeDegree)) {
                    HiLog::Error(LABEL, "Write [volumeDegree] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_ANCO_SOURCE_OUTPUT_STREAM_MUTE: {
            int32_t uid = data.ReadInt32();
            bool setMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAncoSourceOutputStreamMute(uid, setMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UPDATE_SAFE_VOLUME_BY_STR_MODE: {
            ErrCode errCode = UpdateSafeVolumeByStrMode();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_OFFLOAD_ALLOWED_FOR_UID: {
            uint32_t uid = data.ReadUint32();
            bool allowed = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetOffloadAllowedForUid(uid, allowed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RECORD_BOOT_ANIMATION_CLIENT_STATE_TIME: {
            std::vector<int64_t> info;
            int32_t infoSize = data.ReadInt32();
            if (infoSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i38 = 0; i38 < infoSize; ++i38) {
                int64_t value38 = data.ReadInt64();
                info.push_back(value38);
            }
            ErrCode errCode = RecordBootAnimationClientStateTime(info);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_DEBUG_INFO: {
            uint32_t sessionId = data.ReadUint32();
            std::shared_ptr<AudioDebugInfo> audioDebugInfo;
            ErrCode errCode = GetAudioDebugInfo(sessionId, audioDebugInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(audioDebugInfo.get())) {
                    HiLog::Error(LABEL, "Write [audioDebugInfo] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_BY_NAME: {
            std::string name = Str16ToStr8(data.ReadString16());
            int32_t zoneId;
            ErrCode errCode = GetAudioZoneByName(name, zoneId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(zoneId)) {
                    HiLog::Error(LABEL, "Write [zoneId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADD_STREAMS_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<AudioZoneStream> streams;
            int32_t streamsSize = data.ReadInt32();
            if (streamsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i39 = 0; i39 < streamsSize; ++i39) {
                std::unique_ptr<AudioZoneStream> value39(data.ReadParcelable<AudioZoneStream>());
                if (!value39) {
                    HiLog::Error(LABEL, "Read [AudioZoneStream] failed!");
                    return ERR_INVALID_DATA;
                }

                streams.push_back(*value39);
            }
            ErrCode errCode = AddStreamsToAudioZone(zoneId, streams);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_STREAMS_FROM_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<AudioZoneStream> streams;
            int32_t streamsSize = data.ReadInt32();
            if (streamsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i40 = 0; i40 < streamsSize; ++i40) {
                std::unique_ptr<AudioZoneStream> value40(data.ReadParcelable<AudioZoneStream>());
                if (!value40) {
                    HiLog::Error(LABEL, "Read [AudioZoneStream] failed!");
                    return ERR_INVALID_DATA;
                }

                streams.push_back(*value40);
            }
            ErrCode errCode = RemoveStreamsFromAudioZone(zoneId, streams);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR: {
            std::shared_ptr<AudioDeviceDescriptor> audioDeviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!audioDeviceDescriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = SelectInputDevice(audioDeviceDescriptor);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SELECTED_INPUT_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> audioDeviceDescriptor;
            ErrCode errCode = GetSelectedInputDevice(audioDeviceDescriptor);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(audioDeviceDescriptor.get())) {
                    HiLog::Error(LABEL, "Write [audioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CLEAR_SELECTED_INPUT_DEVICE: {
            ErrCode errCode = ClearSelectedInputDevice();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_PREFER_BLUETOOTH_AND_NEARLINK_RECORD: {
            uint32_t category = data.ReadUint32();
            ErrCode errCode = PreferBluetoothAndNearlinkRecord(category);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_PREFER_BLUETOOTH_AND_NEARLINK_RECORD: {
            uint32_t category;
            ErrCode errCode = GetPreferBluetoothAndNearlinkRecord(category);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(category)) {
                    HiLog::Error(LABEL, "Write [category] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RESTORE_OUTPUT_DEVICE: {
            sptr<AudioRendererFilter> audioRendererFilter = sptr<AudioRendererFilter>(data.ReadParcelable<AudioRendererFilter>());
            if (!audioRendererFilter) {
                HiLog::Error(LABEL, "Read [AudioRendererFilter] failed!");
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = RestoreOutputDevice(audioRendererFilter);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RELOAD_LOUD_VOLUME_MODE: {
            int32_t streamInFocus = data.ReadInt32();
            int32_t setVolMode = data.ReadInt32();
            bool ret;
            ErrCode errCode = ReloadLoudVolumeMode(streamInFocus, setVolMode, ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD: {
            bool ret;
            ErrCode errCode = IsSupportInnerCaptureOffload(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SELECT_PRIVATE_DEVICE: {
            int32_t devType = data.ReadInt32();
            std::string macAddress = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SelectPrivateDevice(devType, macAddress);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_FORCE_SELECT_DEVICE: {
            int32_t devType = data.ReadInt32();
            std::string macAddress = Str16ToStr8(data.ReadString16());
            sptr<AudioRendererFilter> filter = sptr<AudioRendererFilter>(data.ReadParcelable<AudioRendererFilter>());
            if (!filter) {
                HiLog::Error(LABEL, "Read [AudioRendererFilter] failed!");
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = ForceSelectDevice(devType, macAddress, filter);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_ACTIVE_HFP_DEVICE: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetActiveHfpDevice(macAddress);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RESTORE_DISTRIBUTED_DEVICE_INFO: {
            ErrCode errCode = RestoreDistributedDeviceInfo();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SLE_VOICE_STATUS_FLAG: {
            bool isSleVoiceStatus = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetSleVoiceStatusFlag(isSleVoiceStatus);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_VIRTUAL_CALL: {
            bool isVirtualCall;
            ErrCode errCode = GetVirtualCall(isVirtualCall);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isVirtualCall ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isVirtualCall] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADD_UID_USAGES_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            std::set<int32_t> usages;
            int32_t usagesSize = data.ReadInt32();
            if (usagesSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i41 = 0; i41 < usagesSize; ++i41) {
                int32_t value41 = data.ReadInt32();
                usages.insert(value41);
            }
            ErrCode errCode = AddUidUsagesToAudioZone(zoneId, uid, usages);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_UID_USAGES_FROM_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            std::set<int32_t> usages;
            int32_t usagesSize = data.ReadInt32();
            if (usagesSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i42 = 0; i42 < usagesSize; ++i42) {
                int32_t value42 = data.ReadInt32();
                usages.insert(value42);
            }
            ErrCode errCode = RemoveUidUsagesFromAudioZone(zoneId, uid, usages);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_MUTE_SUGGESTION_WHEN_MIX_WITH_OTHERS: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMuteSuggestionWhenMixWithOthers(enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_CAPTURER_MUTE_HINT: {
            bool mute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAudioSessionCapturerMuteHint(mute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_OTHER_MEDIA_PLAYING: {
            bool retIsExistence;
            ErrCode errCode = IsOtherMediaPlaying(retIsExistence);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(retIsExistence ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [retIsExistence] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE_FROM_ALL_ZONES: {
            int32_t audioScene;
            ErrCode errCode = GetAudioSceneFromAllZones(audioScene);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(audioScene)) {
                    HiLog::Error(LABEL, "Write [audioScene] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_UPDATE_CONTEXT_FOR_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::unique_ptr<AudioZoneContext> context(data.ReadParcelable<AudioZoneContext>());
            if (!context) {
                HiLog::Error(LABEL, "Read [AudioZoneContext] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateContextForAudioZone(zoneId, *context);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_CUSTOM_AUDIO_MIX: {
            std::string zoneName = Str16ToStr8(data.ReadString16());
            std::vector<AudioZoneMix> audioMixes;
            int32_t audioMixesSize = data.ReadInt32();
            if (audioMixesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i43 = 0; i43 < audioMixesSize; ++i43) {
                std::unique_ptr<AudioZoneMix> value43(data.ReadParcelable<AudioZoneMix>());
                if (!value43) {
                    HiLog::Error(LABEL, "Read [AudioZoneMix] failed!");
                    return ERR_INVALID_DATA;
                }

                audioMixes.push_back(*value43);
            }
            ErrCode errCode = SetCustomAudioMix(zoneName, audioMixes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_NOTIFY_STREAM_SILENT_CHANGE: {
            int32_t clientPid = data.ReadInt32();
            uint32_t streamId = data.ReadUint32();
            ErrCode errCode = NotifyStreamSilentChange(clientPid, streamId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_ADAPTIVE_SPATIAL_RENDERING_ENABLED: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsAdaptiveSpatialRenderingEnabled(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_ADAPTIVE_SPATIAL_RENDERING_ENABLED: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAdaptiveSpatialRenderingEnabled(selectedAudioDevice, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_CURRENT_SPATIAL_AUDIO_SOURCE_TYPE: {
            int32_t ret;
            ErrCode errCode = GetCurrentSpatialAudioSourceType(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_BEHAVIOR: {
            uint32_t behavior = data.ReadUint32();
            ErrCode errCode = SetAudioSessionBehavior(behavior);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_DECLARED_DEVICE_TYPES: {
            std::set<int32_t> deviceTypes;
            int32_t deviceTypesSize = data.ReadInt32();
            if (deviceTypesSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i44 = 0; i44 < deviceTypesSize; ++i44) {
                int32_t value44 = data.ReadInt32();
                deviceTypes.insert(value44);
            }
            ErrCode errCode = SetDeclaredDeviceTypes(deviceTypes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_STREAMS_VOLUME_INFO: {
            std::vector<ActiveStreamVolumeInfo> ActiveStreamsVolumeInfo;
            ErrCode errCode = GetActiveStreamsVolumeInfo(ActiveStreamsVolumeInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (ActiveStreamsVolumeInfo.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(ActiveStreamsVolumeInfo.size());
                for (auto it45 = ActiveStreamsVolumeInfo.begin(); it45 != ActiveStreamsVolumeInfo.end(); ++it45) {
                    if (!reply.WriteParcelable(&(*it45))) {
                        HiLog::Error(LABEL, "Write [(*it45)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ZONE_VOLUME_CONFIG: {
            std::string zoneName = Str16ToStr8(data.ReadString16());
            std::vector<AudioZoneVolumeConfig> configs;
            int32_t configsSize = data.ReadInt32();
            if (configsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i46 = 0; i46 < configsSize; ++i46) {
                std::unique_ptr<AudioZoneVolumeConfig> value46(data.ReadParcelable<AudioZoneVolumeConfig>());
                if (!value46) {
                    HiLog::Error(LABEL, "Read [AudioZoneVolumeConfig] failed!");
                    return ERR_INVALID_DATA;
                }

                configs.push_back(*value46);
            }
            ErrCode errCode = SetAudioZoneVolumeConfig(zoneName, configs);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_TRIGGER_AUDIO_ZONE_VOLUME_SYNC: {
            ErrCode errCode = TriggerAudioZoneVolumeSync();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_MEDIA_OUTPUT_DEVICE: {
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetMediaOutputDevice(deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_REGISTER_INTERRUPT_CALLBACK_FLAG: {
            uint32_t streamId = data.ReadUint32();
            bool interruptCallbackFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetRegisterInterruptCallbackFlag(streamId, interruptCallbackFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_REGISTER_STATE_CHANGE_CALLBACK_FLAG: {
            bool stateChangeCallbackFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetRegisterStateChangeCallbackFlag(stateChangeCallbackFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SESSION_DEBUG_INFO: {
            std::shared_ptr<AudioSessionDebugInfo> sessionDebugInfo;
            ErrCode errCode = GetSessionDebugInfo(sessionDebugInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(sessionDebugInfo.get())) {
                    HiLog::Error(LABEL, "Write [sessionDebugInfo] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS_FOR_ZONE: {
            int32_t zoneId = data.ReadInt32();
            std::vector<std::shared_ptr<AudioRendererChangeInfo>> infos;
            ErrCode errCode = GetCurrentRendererChangeInfosForZone(zoneId, infos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (infos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(infos.size());
                for (auto it47 = infos.begin(); it47 != infos.end(); ++it47) {
                    if (!reply.WriteParcelable((*it47).get())) {
                        HiLog::Error(LABEL, "Write [(*it47)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_CREATE_LOOPBACK: {
            int32_t mode = data.ReadInt32();
            int32_t type = data.ReadInt32();
            sptr<IRemoteObject> cbObject = data.ReadRemoteObject();
            if (!cbObject) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> loopback;
            int32_t ret;
            ErrCode errCode = CreateLoopback(mode, type, cbObject, loopback, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(loopback)) {
                    HiLog::Error(LABEL, "Write [loopback] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DESTROY_LOOPBACK: {
            int32_t type = data.ReadInt32();
            int32_t ret;
            ErrCode errCode = DestroyLoopback(type, ret);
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
        case IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_FOR_APP: {
            std::vector<int32_t> userIds;
            int32_t userIdsSize = data.ReadInt32();
            if (userIdsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i48 = 0; i48 < userIdsSize; ++i48) {
                int32_t value48 = data.ReadInt32();
                userIds.push_back(value48);
            }
            std::vector<int32_t> retUserIds;
            ErrCode errCode = GetAudioZoneForApp(userIds, retUserIds);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (retUserIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(retUserIds.size());
                for (auto it49 = retUserIds.begin(); it49 != retUserIds.end(); ++it49) {
                    if (!reply.WriteInt32((*it49))) {
                        HiLog::Error(LABEL, "Write [(*it49)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ADD_STREAM_ID_TO_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            uint32_t streamId = data.ReadUint32();
            ErrCode errCode = AddStreamIdToAudioZone(zoneId, streamId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_ID_FROM_AUDIO_ZONE: {
            int32_t zoneId = data.ReadInt32();
            uint32_t streamId = data.ReadUint32();
            ErrCode errCode = RemoveStreamIdFromAudioZone(zoneId, streamId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsPersonalizedSpatializationSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_ENABLED: {
            std::string address = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsPersonalizedSpatializationEnabled(address, ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_PERSONALIZED_SPATIALIZATION_ENABLED: {
            std::shared_ptr<AudioDeviceDescriptor> selectedAudioDevice = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!selectedAudioDevice) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetPersonalizedSpatializationEnabled(selectedAudioDevice, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_DOWNLOAD_PERSONALIZED_H_R_T_F: {
            int fd = data.ReadFileDescriptor();
            int64_t length = data.ReadInt64();
            ErrCode errCode = DownloadPersonalizedHRTF(fd, length);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SEPARATION_EFFECT_SUPPORTED: {
            bool ret;
            ErrCode errCode = IsAudioSeparationEffectSupported(ret);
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
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_ENABLED: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            int32_t uid = data.ReadInt32();
            int64_t streamId = data.ReadInt64();
            ErrCode errCode = SetAudioSeparationEffectEnabled(enabled, uid, streamId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_VOLUME: {
            int32_t type = data.ReadInt32();
            double volume = data.ReadDouble();
            ErrCode errCode = SetAudioSeparationEffectVolume(type, volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO: {
            std::unique_ptr<SystemVolumeFilter> filter(data.ReadParcelable<SystemVolumeFilter>());
            if (!filter) {
                HiLog::Error(LABEL, "Read [SystemVolumeFilter] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetSystemVolumeChangeCallbackInfo(*filter);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO: {
            std::unique_ptr<SystemVolumeFilter> filter(data.ReadParcelable<SystemVolumeFilter>());
            if (!filter) {
                HiLog::Error(LABEL, "Read [SystemVolumeFilter] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RemoveSystemVolumeChangeCallbackInfo(*filter);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_REMOVE_ALL_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO: {
            ErrCode errCode = RemoveAllSystemVolumeChangeCallbackInfo();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_PAUSE_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE: {
            ErrCode errCode = PauseAudioFocusForExtAudioZone();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_RESUME_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE: {
            ErrCode errCode = ResumeAudioFocusForExtAudioZone();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_RECORD_CONTROLLER: {
            bool show = data.ReadInt32() == 1 ? true : false;
            std::unique_ptr<SystemRecordControllerConfig> config(data.ReadParcelable<SystemRecordControllerConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [SystemRecordControllerConfig] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = EnableSystemRecordController(show, *config);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE_WITH_DEVICE: {
            int32_t volumeType = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t volumeDegree;
            ErrCode errCode = GetSystemVolumeDegreeWithDevice(volumeType, deviceType, networkId, volumeDegree);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(volumeDegree)) {
                    HiLog::Error(LABEL, "Write [volumeDegree] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SKIP_DEVICE_TYPES: {
            bool skipped = data.ReadInt32() == 1 ? true : false;
            std::vector<int32_t> deviceTypes;
            int32_t deviceTypesSize = data.ReadInt32();
            if (deviceTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i50 = 0; i50 < deviceTypesSize; ++i50) {
                int32_t value50 = data.ReadInt32();
                deviceTypes.push_back(value50);
            }
            ErrCode errCode = SkipDeviceTypes(skipped, deviceTypes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_VOIP_RENDERER_MUTE: {
            int32_t appUid = data.ReadInt32();
            int64_t streamId = data.ReadInt64();
            bool muted = data.ReadInt32() == 1 ? true : false;
            sptr<IRemoteObject> callerObj = data.ReadRemoteObject();
            if (!callerObj) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetVoipRendererMute(appUid, streamId, muted, callerObj);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyIpcCode::COMMAND_SET_VOIP_CAPTURER_MUTE: {
            int32_t appUid = data.ReadInt32();
            int64_t streamId = data.ReadInt64();
            bool muted = data.ReadInt32() == 1 ? true : false;
            sptr<IRemoteObject> callerObj = data.ReadRemoteObject();
            if (!callerObj) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetVoipCapturerMute(appUid, streamId, muted, callerObj);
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
