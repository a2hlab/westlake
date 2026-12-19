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

#include "audio_policy_client_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t AudioPolicyClientStub::OnRemoteRequest(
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
    switch (static_cast<IAudioPolicyClientIpcCode>(code)) {
        case IAudioPolicyClientIpcCode::COMMAND_ON_VOLUME_KEY_EVENT: {
            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnVolumeKeyEvent(*volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_FOCUS_INFO_CHANGE: {
            std::vector<std::map<AudioInterrupt, int32_t>> focusInfoList;
            int32_t focusInfoListSize = data.ReadInt32();
            if (focusInfoListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < focusInfoListSize; ++i1) {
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
                focusInfoList.push_back(value1);
            }
            ErrCode errCode = OnAudioFocusInfoChange(focusInfoList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_FOCUS_REQUESTED: {
            std::unique_ptr<AudioInterrupt> requestFocus(data.ReadParcelable<AudioInterrupt>());
            if (!requestFocus) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioFocusRequested(*requestFocus);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_FOCUS_ABANDONED: {
            std::unique_ptr<AudioInterrupt> abandonFocus(data.ReadParcelable<AudioInterrupt>());
            if (!abandonFocus) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioFocusAbandoned(*abandonFocus);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_DEVICE_CHANGE: {
            std::unique_ptr<DeviceChangeAction> deviceChangeAction(data.ReadParcelable<DeviceChangeAction>());
            if (!deviceChangeAction) {
                HiLog::Error(LABEL, "Read [DeviceChangeAction] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnDeviceChange(*deviceChangeAction);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SELF_APP_VOLUME_CHANGED: {
            int32_t appUid = data.ReadInt32();
            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnSelfAppVolumeChanged(appUid, *volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SYSTEM_APP_VOLUME_CHANGED: {
            int32_t appUid = data.ReadInt32();
            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnSystemAppVolumeChanged(appUid, *volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_ACTIVE_VOLUME_TYPE_CHANGED: {
            int32_t volumeType = data.ReadInt32();
            ErrCode errCode = OnActiveVolumeTypeChanged(volumeType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RINGER_MODE_UPDATED: {
            int32_t ringerMode = data.ReadInt32();
            ErrCode errCode = OnRingerModeUpdated(ringerMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_MIC_STATE_UPDATED: {
            std::unique_ptr<MicStateChangeEvent> micStateChangeEvent(data.ReadParcelable<MicStateChangeEvent>());
            if (!micStateChangeEvent) {
                HiLog::Error(LABEL, "Read [MicStateChangeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnMicStateUpdated(*micStateChangeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_PREFERRED_OUTPUT_DEVICE_UPDATED: {
            std::unique_ptr<AudioRendererInfo> rendererInfo(data.ReadParcelable<AudioRendererInfo>());
            if (!rendererInfo) {
                HiLog::Error(LABEL, "Read [AudioRendererInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t uid = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> desc;
            int32_t descSize = data.ReadInt32();
            if (descSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < descSize; ++i3) {
                std::shared_ptr<AudioDeviceDescriptor> value3 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value3) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                desc.push_back(value3);
            }
            ErrCode errCode = OnPreferredOutputDeviceUpdated(*rendererInfo, uid, desc);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_PREFERRED_INPUT_DEVICE_UPDATED: {
            std::unique_ptr<AudioCapturerInfo> capturerInfo(data.ReadParcelable<AudioCapturerInfo>());
            if (!capturerInfo) {
                HiLog::Error(LABEL, "Read [AudioCapturerInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t uid = data.ReadInt32();
            std::vector<std::shared_ptr<AudioDeviceDescriptor>> desc;
            int32_t descSize = data.ReadInt32();
            if (descSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i4 = 0; i4 < descSize; ++i4) {
                std::shared_ptr<AudioDeviceDescriptor> value4 = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
                if (!value4) {
                    HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                    return ERR_INVALID_DATA;
                }
                desc.push_back(value4);
            }
            ErrCode errCode = OnPreferredInputDeviceUpdated(*capturerInfo, uid, desc);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RENDERER_STATE_CHANGE: {
            std::vector<std::shared_ptr<AudioRendererChangeInfo>> audioRendererChangeInfos;
            int32_t audioRendererChangeInfosSize = data.ReadInt32();
            if (audioRendererChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i5 = 0; i5 < audioRendererChangeInfosSize; ++i5) {
                std::shared_ptr<AudioRendererChangeInfo> value5 = std::shared_ptr<AudioRendererChangeInfo>(data.ReadParcelable<AudioRendererChangeInfo>());
                if (!value5) {
                    HiLog::Error(LABEL, "Read [AudioRendererChangeInfo] failed!");
                    return ERR_INVALID_DATA;
                }
                audioRendererChangeInfos.push_back(value5);
            }
            ErrCode errCode = OnRendererStateChange(audioRendererChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_CAPTURER_STATE_CHANGE: {
            std::vector<std::shared_ptr<AudioCapturerChangeInfo>> audioCapturerChangeInfos;
            int32_t audioCapturerChangeInfosSize = data.ReadInt32();
            if (audioCapturerChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i6 = 0; i6 < audioCapturerChangeInfosSize; ++i6) {
                std::shared_ptr<AudioCapturerChangeInfo> value6 = std::shared_ptr<AudioCapturerChangeInfo>(data.ReadParcelable<AudioCapturerChangeInfo>());
                if (!value6) {
                    HiLog::Error(LABEL, "Read [AudioCapturerChangeInfo] failed!");
                    return ERR_INVALID_DATA;
                }
                audioCapturerChangeInfos.push_back(value6);
            }
            ErrCode errCode = OnCapturerStateChange(audioCapturerChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RENDERER_DEVICE_CHANGE: {
            uint32_t sessionId = data.ReadUint32();
            std::unique_ptr<AudioDeviceDescriptor> deviceInfo(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceInfo) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<AudioStreamDeviceChangeReasonExt> reason(data.ReadParcelable<AudioStreamDeviceChangeReasonExt>());
            if (!reason) {
                HiLog::Error(LABEL, "Read [AudioStreamDeviceChangeReasonExt] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<AudioDeviceDescriptor> preDeviceInfo(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!preDeviceInfo) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnRendererDeviceChange(sessionId, *deviceInfo, *reason, *preDeviceInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RECREATE_RENDERER_STREAM_EVENT: {
            uint32_t sessionId = data.ReadUint32();
            int32_t streamFlag = data.ReadInt32();
            std::unique_ptr<AudioStreamDeviceChangeReasonExt> reason(data.ReadParcelable<AudioStreamDeviceChangeReasonExt>());
            if (!reason) {
                HiLog::Error(LABEL, "Read [AudioStreamDeviceChangeReasonExt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnRecreateRendererStreamEvent(sessionId, streamFlag, *reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RECREATE_CAPTURER_STREAM_EVENT: {
            uint32_t sessionId = data.ReadUint32();
            int32_t streamFlag = data.ReadInt32();
            std::unique_ptr<AudioStreamDeviceChangeReasonExt> reason(data.ReadParcelable<AudioStreamDeviceChangeReasonExt>());
            if (!reason) {
                HiLog::Error(LABEL, "Read [AudioStreamDeviceChangeReasonExt] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnRecreateCapturerStreamEvent(sessionId, streamFlag, *reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_HEAD_TRACKING_DEVICE_CHANGE: {
            std::unordered_map<std::string, bool> changeInfo;
            int32_t changeInfoSize = data.ReadInt32();
            if (changeInfoSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
                HiLog::Error(LABEL, "The map size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i7 = 0; i7 < changeInfoSize; ++i7) {
                std::string key7 = Str16ToStr8(data.ReadString16());
                bool value7 = data.ReadInt32() == 1 ? true : false;
                changeInfo[key7] = value7;
            }
            ErrCode errCode = OnHeadTrackingDeviceChange(changeInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnSpatializationEnabledChange(enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE_FOR_ANY_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> deviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDescriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnSpatializationEnabledChangeForAnyDevice(deviceDescriptor, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_HEAD_TRACKING_ENABLED_CHANGE: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnHeadTrackingEnabledChange(enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_HEAD_TRACKING_ENABLED_CHANGE_FOR_ANY_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> deviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDescriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnHeadTrackingEnabledChangeForAnyDevice(deviceDescriptor, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_NN_STATE_CHANGE: {
            int32_t nnState = data.ReadInt32();
            ErrCode errCode = OnNnStateChange(nnState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SESSION_DEACTIVE: {
            int32_t deactiveEvent = data.ReadInt32();
            ErrCode errCode = OnAudioSessionDeactive(deactiveEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_MICROPHONE_BLOCKED: {
            std::unique_ptr<MicrophoneBlockedInfo> microphoneBlockedInfo(data.ReadParcelable<MicrophoneBlockedInfo>());
            if (!microphoneBlockedInfo) {
                HiLog::Error(LABEL, "Read [MicrophoneBlockedInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnMicrophoneBlocked(*microphoneBlockedInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SCENE_CHANGE: {
            int32_t audioScene = data.ReadInt32();
            ErrCode errCode = OnAudioSceneChange(audioScene);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE_FOR_CURRENT_DEVICE: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnSpatializationEnabledChangeForCurrentDevice(enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_FORMAT_UNSUPPORTED_ERROR: {
            int32_t errorCode = data.ReadInt32();
            ErrCode errCode = OnFormatUnsupportedError(errorCode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_STREAM_VOLUME_CHANGE: {
            std::unique_ptr<StreamVolumeEvent> streamVolumeEvent(data.ReadParcelable<StreamVolumeEvent>());
            if (!streamVolumeEvent) {
                HiLog::Error(LABEL, "Read [StreamVolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnStreamVolumeChange(*streamVolumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SYSTEM_VOLUME_CHANGE: {
            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnSystemVolumeChange(*volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SESSION_STATE_CHANGED: {
            int32_t stateChangeHint = data.ReadInt32();
            ErrCode errCode = OnAudioSessionStateChanged(stateChangeHint);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SESSION_CURRENT_DEVICE_CHANGED: {
            std::unique_ptr<CurrentOutputDeviceChangedEvent> deviceChangedEvent(data.ReadParcelable<CurrentOutputDeviceChangedEvent>());
            if (!deviceChangedEvent) {
                HiLog::Error(LABEL, "Read [CurrentOutputDeviceChangedEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioSessionCurrentDeviceChanged(*deviceChangedEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SESSION_CURRENT_INPUT_DEVICE_CHANGED: {
            std::unique_ptr<CurrentInputDeviceChangedEvent> deviceChangedEvent(data.ReadParcelable<CurrentInputDeviceChangedEvent>());
            if (!deviceChangedEvent) {
                HiLog::Error(LABEL, "Read [CurrentInputDeviceChangedEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnAudioSessionCurrentInputDeviceChanged(*deviceChangedEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_VOLUME_DEGREE_EVENT: {
            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnVolumeDegreeEvent(*volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_DEVICE_INFO_UPDATE: {
            std::unique_ptr<DeviceChangeAction> deviceChangeAction(data.ReadParcelable<DeviceChangeAction>());
            if (!deviceChangeAction) {
                HiLog::Error(LABEL, "Read [DeviceChangeAction] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnDeviceInfoUpdate(*deviceChangeAction);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_COLLABORATION_ENABLED_CHANGE_FOR_CURRENT_DEVICE: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnCollaborationEnabledChangeForCurrentDevice(enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_PREFERRED_DEVICE_SET: {
            int32_t preferredType = data.ReadInt32();
            std::shared_ptr<AudioDeviceDescriptor> deviceDesc = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDesc) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t uid = data.ReadInt32();
            std::string caller = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnPreferredDeviceSet(preferredType, deviceDesc, uid, caller);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_ADAPTIVE_SPATIAL_RENDERING_ENABLED_CHANGE_FOR_ANY_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> deviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDescriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnAdaptiveSpatialRenderingEnabledChangeForAnyDevice(deviceDescriptor, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_PERSONALIZED_SPATIALIZATION_ENABLED_CHANGE_FOR_ANY_DEVICE: {
            std::shared_ptr<AudioDeviceDescriptor> deviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(data.ReadParcelable<AudioDeviceDescriptor>());
            if (!deviceDescriptor) {
                HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
                return ERR_INVALID_DATA;
            }
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnPersonalizedSpatializationEnabledChangeForAnyDevice(deviceDescriptor, enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SPATIAL_AUDIO_SOURCE_TYPE_CHANGE: {
            int32_t mode = data.ReadInt32();
            ErrCode errCode = OnSpatialAudioSourceTypeChange(mode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_SEPARATION_EFFECT_ENABLED_CHANGE: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnAudioSeparationEffectEnabledChange(enabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_AUDIO_ROUTE_SELECT_REFINED: {
            std::shared_ptr<AudioRouteSelectInfo> routeSelectInfo = std::shared_ptr<AudioRouteSelectInfo>(data.ReadParcelable<AudioRouteSelectInfo>());
            if (!routeSelectInfo) {
                HiLog::Error(LABEL, "Read [AudioRouteSelectInfo] failed!");
                return ERR_INVALID_DATA;
            }
            int32_t selectResult;
            ErrCode errCode = OnAudioRouteSelectRefined(routeSelectInfo, selectResult);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(selectResult)) {
                    HiLog::Error(LABEL, "Write [selectResult] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_SYSTEM_VOLUME_CHANGE_BY_FILTER: {
            std::unique_ptr<SystemVolumeFilter> filter(data.ReadParcelable<SystemVolumeFilter>());
            if (!filter) {
                HiLog::Error(LABEL, "Read [SystemVolumeFilter] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<VolumeEvent> volumeEvent(data.ReadParcelable<VolumeEvent>());
            if (!volumeEvent) {
                HiLog::Error(LABEL, "Read [VolumeEvent] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnSystemVolumeChangeByFilter(*filter, *volumeEvent);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioPolicyClientIpcCode::COMMAND_ON_RECORD_CONTROLLER_ENABLED_CHANGE: {
            std::unique_ptr<SystemRecordControllerChangeInfo> changeInfo(data.ReadParcelable<SystemRecordControllerChangeInfo>());
            if (!changeInfo) {
                HiLog::Error(LABEL, "Read [SystemRecordControllerChangeInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnRecordControllerEnabledChange(*changeInfo);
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
