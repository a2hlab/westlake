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

#ifndef OHOS_AUDIOSTANDARD_AUDIOPOLICYCLIENTPROXY_H
#define OHOS_AUDIOSTANDARD_AUDIOPOLICYCLIENTPROXY_H

#include <iremote_proxy.h>
#include "iaudio_policy_client.h"

namespace OHOS {
namespace AudioStandard {

class AudioPolicyClientProxy : public IRemoteProxy<IAudioPolicyClient> {
public:
    explicit AudioPolicyClientProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAudioPolicyClient>(remote)
    {}

    virtual ~AudioPolicyClientProxy()
    {}

    ErrCode OnVolumeKeyEvent(
        const VolumeEvent& volumeEvent) override;

    ErrCode OnAudioFocusInfoChange(
        const std::vector<std::map<AudioInterrupt, int32_t>>& focusInfoList) override;

    ErrCode OnAudioFocusRequested(
        const AudioInterrupt& requestFocus) override;

    ErrCode OnAudioFocusAbandoned(
        const AudioInterrupt& abandonFocus) override;

    ErrCode OnDeviceChange(
        const DeviceChangeAction& deviceChangeAction) override;

    ErrCode OnSelfAppVolumeChanged(
        int32_t appUid,
        const VolumeEvent& volumeEvent) override;

    ErrCode OnSystemAppVolumeChanged(
        int32_t appUid,
        const VolumeEvent& volumeEvent) override;

    ErrCode OnActiveVolumeTypeChanged(
        int32_t volumeType) override;

    ErrCode OnRingerModeUpdated(
        int32_t ringerMode) override;

    ErrCode OnMicStateUpdated(
        const MicStateChangeEvent& micStateChangeEvent) override;

    ErrCode OnPreferredOutputDeviceUpdated(
        const AudioRendererInfo& rendererInfo,
        int32_t uid,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& desc) override;

    ErrCode OnPreferredInputDeviceUpdated(
        const AudioCapturerInfo& capturerInfo,
        int32_t uid,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& desc) override;

    ErrCode OnRendererStateChange(
        const std::vector<std::shared_ptr<AudioRendererChangeInfo>>& audioRendererChangeInfos) override;

    ErrCode OnCapturerStateChange(
        const std::vector<std::shared_ptr<AudioCapturerChangeInfo>>& audioCapturerChangeInfos) override;

    ErrCode OnRendererDeviceChange(
        uint32_t sessionId,
        const AudioDeviceDescriptor& deviceInfo,
        const AudioStreamDeviceChangeReasonExt& reason,
        const AudioDeviceDescriptor& preDeviceInfo) override;

    ErrCode OnRecreateRendererStreamEvent(
        uint32_t sessionId,
        int32_t streamFlag,
        const AudioStreamDeviceChangeReasonExt& reason) override;

    ErrCode OnRecreateCapturerStreamEvent(
        uint32_t sessionId,
        int32_t streamFlag,
        const AudioStreamDeviceChangeReasonExt& reason) override;

    ErrCode OnHeadTrackingDeviceChange(
        const std::unordered_map<std::string, bool>& changeInfo) override;

    ErrCode OnSpatializationEnabledChange(
        bool enabled) override;

    ErrCode OnSpatializationEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) override;

    ErrCode OnHeadTrackingEnabledChange(
        bool enabled) override;

    ErrCode OnHeadTrackingEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) override;

    ErrCode OnNnStateChange(
        int32_t nnState) override;

    ErrCode OnAudioSessionDeactive(
        int32_t deactiveEvent) override;

    ErrCode OnMicrophoneBlocked(
        const MicrophoneBlockedInfo& microphoneBlockedInfo) override;

    ErrCode OnAudioSceneChange(
        int32_t audioScene) override;

    ErrCode OnSpatializationEnabledChangeForCurrentDevice(
        bool enabled) override;

    ErrCode OnFormatUnsupportedError(
        int32_t errorCode) override;

    ErrCode OnStreamVolumeChange(
        const StreamVolumeEvent& streamVolumeEvent) override;

    ErrCode OnSystemVolumeChange(
        const VolumeEvent& volumeEvent) override;

    ErrCode OnAudioSessionStateChanged(
        int32_t stateChangeHint) override;

    ErrCode OnAudioSessionCurrentDeviceChanged(
        const CurrentOutputDeviceChangedEvent& deviceChangedEvent) override;

    ErrCode OnAudioSessionCurrentInputDeviceChanged(
        const CurrentInputDeviceChangedEvent& deviceChangedEvent) override;

    ErrCode OnVolumeDegreeEvent(
        const VolumeEvent& volumeEvent) override;

    ErrCode OnDeviceInfoUpdate(
        const DeviceChangeAction& deviceChangeAction) override;

    ErrCode OnCollaborationEnabledChangeForCurrentDevice(
        bool enabled) override;

    ErrCode OnPreferredDeviceSet(
        int32_t preferredType,
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDesc,
        int32_t uid,
        const std::string& caller) override;

    ErrCode OnAdaptiveSpatialRenderingEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) override;

    ErrCode OnPersonalizedSpatializationEnabledChangeForAnyDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDescriptor,
        bool enabled) override;

    ErrCode OnSpatialAudioSourceTypeChange(
        int32_t mode) override;

    ErrCode OnAudioSeparationEffectEnabledChange(
        bool enabled) override;

    ErrCode OnAudioRouteSelectRefined(
        const std::shared_ptr<AudioRouteSelectInfo>& routeSelectInfo,
        int32_t& selectResult) override;

    ErrCode OnSystemVolumeChangeByFilter(
        const SystemVolumeFilter& filter,
        const VolumeEvent& volumeEvent) override;

    ErrCode OnRecordControllerEnabledChange(
        const SystemRecordControllerChangeInfo& changeInfo) override;

private:
    static inline BrokerDelegator<AudioPolicyClientProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_AUDIOPOLICYCLIENTPROXY_H

