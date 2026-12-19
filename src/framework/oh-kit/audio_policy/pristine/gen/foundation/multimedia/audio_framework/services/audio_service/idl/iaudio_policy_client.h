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

#ifndef OHOS_AUDIOSTANDARD_IAUDIOPOLICYCLIENT_H
#define OHOS_AUDIOSTANDARD_IAUDIOPOLICYCLIENT_H

#include <cstdint>
#include <map>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_descriptor.h"
#include "audio_device_info.h"
#include "audio_info.h"
#include "audio_interrupt_info.h"
#include "audio_policy_interface.h"
#include "audio_route_select_info.h"
#include "audio_session_device_info.h"
#include "audio_stream_change_info.h"
#include "audio_stream_types.h"
#include "audio_system_manager.h"
#include "hilog/log.h"

using OHOS::AudioStandard::VolumeEvent;
using OHOS::AudioStandard::AudioInterrupt;
using OHOS::AudioStandard::DeviceChangeAction;
using OHOS::AudioStandard::MicrophoneBlockedInfo;
using OHOS::AudioStandard::MicStateChangeEvent;
using OHOS::AudioStandard::AudioRendererInfo;
using OHOS::AudioStandard::AudioCapturerInfo;
using OHOS::AudioStandard::AudioDeviceDescriptor;
using OHOS::AudioStandard::AudioRendererChangeInfo;
using OHOS::AudioStandard::AudioCapturerChangeInfo;
using OHOS::AudioStandard::AudioStreamDeviceChangeReasonExt;
using OHOS::AudioStandard::StreamVolumeEvent;
using OHOS::AudioStandard::CurrentOutputDeviceChangedEvent;
using OHOS::AudioStandard::CurrentInputDeviceChangedEvent;
using OHOS::AudioStandard::AudioCapturerFilter;
using OHOS::AudioStandard::AudioRouteSelectInfo;
using OHOS::AudioStandard::SystemVolumeFilter;
using OHOS::AudioStandard::SystemRecordControllerChangeInfo;

namespace OHOS {
namespace AudioStandard {

enum class IAudioPolicyClientIpcCode {
    COMMAND_ON_VOLUME_KEY_EVENT = 0,
    COMMAND_ON_AUDIO_FOCUS_INFO_CHANGE,
    COMMAND_ON_AUDIO_FOCUS_REQUESTED,
    COMMAND_ON_AUDIO_FOCUS_ABANDONED,
    COMMAND_ON_DEVICE_CHANGE,
    COMMAND_ON_SELF_APP_VOLUME_CHANGED,
    COMMAND_ON_SYSTEM_APP_VOLUME_CHANGED,
    COMMAND_ON_ACTIVE_VOLUME_TYPE_CHANGED,
    COMMAND_ON_RINGER_MODE_UPDATED,
    COMMAND_ON_MIC_STATE_UPDATED,
    COMMAND_ON_PREFERRED_OUTPUT_DEVICE_UPDATED,
    COMMAND_ON_PREFERRED_INPUT_DEVICE_UPDATED,
    COMMAND_ON_RENDERER_STATE_CHANGE,
    COMMAND_ON_CAPTURER_STATE_CHANGE,
    COMMAND_ON_RENDERER_DEVICE_CHANGE,
    COMMAND_ON_RECREATE_RENDERER_STREAM_EVENT,
    COMMAND_ON_RECREATE_CAPTURER_STREAM_EVENT,
    COMMAND_ON_HEAD_TRACKING_DEVICE_CHANGE,
    COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE,
    COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE_FOR_ANY_DEVICE,
    COMMAND_ON_HEAD_TRACKING_ENABLED_CHANGE,
    COMMAND_ON_HEAD_TRACKING_ENABLED_CHANGE_FOR_ANY_DEVICE,
    COMMAND_ON_NN_STATE_CHANGE,
    COMMAND_ON_AUDIO_SESSION_DEACTIVE,
    COMMAND_ON_MICROPHONE_BLOCKED,
    COMMAND_ON_AUDIO_SCENE_CHANGE,
    COMMAND_ON_SPATIALIZATION_ENABLED_CHANGE_FOR_CURRENT_DEVICE,
    COMMAND_ON_FORMAT_UNSUPPORTED_ERROR,
    COMMAND_ON_STREAM_VOLUME_CHANGE,
    COMMAND_ON_SYSTEM_VOLUME_CHANGE,
    COMMAND_ON_AUDIO_SESSION_STATE_CHANGED,
    COMMAND_ON_AUDIO_SESSION_CURRENT_DEVICE_CHANGED,
    COMMAND_ON_AUDIO_SESSION_CURRENT_INPUT_DEVICE_CHANGED,
    COMMAND_ON_VOLUME_DEGREE_EVENT,
    COMMAND_ON_DEVICE_INFO_UPDATE,
    COMMAND_ON_COLLABORATION_ENABLED_CHANGE_FOR_CURRENT_DEVICE,
    COMMAND_ON_PREFERRED_DEVICE_SET,
    COMMAND_ON_ADAPTIVE_SPATIAL_RENDERING_ENABLED_CHANGE_FOR_ANY_DEVICE,
    COMMAND_ON_PERSONALIZED_SPATIALIZATION_ENABLED_CHANGE_FOR_ANY_DEVICE,
    COMMAND_ON_SPATIAL_AUDIO_SOURCE_TYPE_CHANGE,
    COMMAND_ON_AUDIO_SEPARATION_EFFECT_ENABLED_CHANGE,
    COMMAND_ON_AUDIO_ROUTE_SELECT_REFINED,
    COMMAND_ON_SYSTEM_VOLUME_CHANGE_BY_FILTER,
    COMMAND_ON_RECORD_CONTROLLER_ENABLED_CHANGE,
};

class IAudioPolicyClient : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IAudioPolicyClient");

    virtual ErrCode OnVolumeKeyEvent(
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnAudioFocusInfoChange(
        const std::vector<std::map<AudioInterrupt, int32_t>>& focusInfoList) = 0;

    virtual ErrCode OnAudioFocusRequested(
        const AudioInterrupt& requestFocus) = 0;

    virtual ErrCode OnAudioFocusAbandoned(
        const AudioInterrupt& abandonFocus) = 0;

    virtual ErrCode OnDeviceChange(
        const DeviceChangeAction& deviceChangeAction) = 0;

    virtual ErrCode OnSelfAppVolumeChanged(
        int32_t appUid,
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnSystemAppVolumeChanged(
        int32_t appUid,
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnActiveVolumeTypeChanged(
        int32_t volumeType) = 0;

    virtual ErrCode OnRingerModeUpdated(
        int32_t ringerMode) = 0;

    virtual ErrCode OnMicStateUpdated(
        const MicStateChangeEvent& micStateChangeEvent) = 0;

    virtual ErrCode OnPreferredOutputDeviceUpdated(
        const AudioRendererInfo& rendererInfo,
        int32_t uid,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& desc) = 0;

    virtual ErrCode OnPreferredInputDeviceUpdated(
        const AudioCapturerInfo& capturerInfo,
        int32_t uid,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& desc) = 0;

    virtual ErrCode OnRendererStateChange(
        const std::vector<std::shared_ptr<AudioRendererChangeInfo>>& audioRendererChangeInfos) = 0;

    virtual ErrCode OnCapturerStateChange(
        const std::vector<std::shared_ptr<AudioCapturerChangeInfo>>& audioCapturerChangeInfos) = 0;

    virtual ErrCode OnRendererDeviceChange(
        uint32_t sessionId,
        const AudioDeviceDescriptor& deviceInfo,
        const AudioStreamDeviceChangeReasonExt& reason,
        const AudioDeviceDescriptor& preDeviceInfo) = 0;

    virtual ErrCode OnRecreateRendererStreamEvent(
        uint32_t sessionId,
        int32_t streamFlag,
        const AudioStreamDeviceChangeReasonExt& reason) = 0;

    virtual ErrCode OnRecreateCapturerStreamEvent(
        uint32_t sessionId,
        int32_t streamFlag,
        const AudioStreamDeviceChangeReasonExt& reason) = 0;

    virtual ErrCode OnHeadTrackingDeviceChange(
        const std::unordered_map<std::string, bool>& changeInfo) = 0;

    virtual ErrCode OnSpatializationEnabledChange(
        bool enabled) = 0;

    virtual ErrCode OnSpatializationEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) = 0;

    virtual ErrCode OnHeadTrackingEnabledChange(
        bool enabled) = 0;

    virtual ErrCode OnHeadTrackingEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) = 0;

    virtual ErrCode OnNnStateChange(
        int32_t nnState) = 0;

    virtual ErrCode OnAudioSessionDeactive(
        int32_t deactiveEvent) = 0;

    virtual ErrCode OnMicrophoneBlocked(
        const MicrophoneBlockedInfo& microphoneBlockedInfo) = 0;

    virtual ErrCode OnAudioSceneChange(
        int32_t audioScene) = 0;

    virtual ErrCode OnSpatializationEnabledChangeForCurrentDevice(
        bool enabled) = 0;

    virtual ErrCode OnFormatUnsupportedError(
        int32_t errorCode) = 0;

    virtual ErrCode OnStreamVolumeChange(
        const StreamVolumeEvent& streamVolumeEvent) = 0;

    virtual ErrCode OnSystemVolumeChange(
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnAudioSessionStateChanged(
        int32_t stateChangeHint) = 0;

    virtual ErrCode OnAudioSessionCurrentDeviceChanged(
        const CurrentOutputDeviceChangedEvent& deviceChangedEvent) = 0;

    virtual ErrCode OnAudioSessionCurrentInputDeviceChanged(
        const CurrentInputDeviceChangedEvent& deviceChangedEvent) = 0;

    virtual ErrCode OnVolumeDegreeEvent(
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnDeviceInfoUpdate(
        const DeviceChangeAction& deviceChangeAction) = 0;

    virtual ErrCode OnCollaborationEnabledChangeForCurrentDevice(
        bool enabled) = 0;

    virtual ErrCode OnPreferredDeviceSet(
        int32_t preferredType,
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDesc,
        int32_t uid,
        const std::string& caller) = 0;

    virtual ErrCode OnAdaptiveSpatialRenderingEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) = 0;

    virtual ErrCode OnPersonalizedSpatializationEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) = 0;

    virtual ErrCode OnSpatialAudioSourceTypeChange(
        int32_t mode) = 0;

    virtual ErrCode OnAudioSeparationEffectEnabledChange(
        bool enabled) = 0;

    virtual ErrCode OnAudioRouteSelectRefined(
        const std::shared_ptr<AudioRouteSelectInfo>& routeSelectInfo,
        int32_t& selectResult) = 0;

    virtual ErrCode OnSystemVolumeChangeByFilter(
        const SystemVolumeFilter& filter,
        const VolumeEvent& volumeEvent) = 0;

    virtual ErrCode OnRecordControllerEnabledChange(
        const SystemRecordControllerChangeInfo& changeInfo) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IAUDIOPOLICYCLIENT_H

