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

#ifndef OHOS_AUDIOSTANDARD_AUDIOPOLICYPROXY_H
#define OHOS_AUDIOSTANDARD_AUDIOPOLICYPROXY_H

#include <iremote_proxy.h>
#include "iaudio_policy.h"

namespace OHOS {
namespace AudioStandard {

class AudioPolicyProxy : public IRemoteProxy<IAudioPolicy> {
public:
    explicit AudioPolicyProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAudioPolicy>(remote)
    {}

    virtual ~AudioPolicyProxy()
    {}

    ErrCode GetMaxVolumeLevel(
        int32_t volumeType,
        int32_t& volumeLevel,
        int32_t deviceType) override;

    ErrCode GetMinVolumeLevel(
        int32_t volumeType,
        int32_t& volumeLevel,
        int32_t deviceType) override;

    ErrCode SetSystemVolumeLevelLegacy(
        int32_t streamTypeIn,
        int32_t volumeLevel) override;

    ErrCode SetSystemVolumeLevel(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t volumeFlag,
        int32_t uid) override;

    ErrCode SetSystemAppVolumePercentageForUid(
        int32_t appUid,
        int32_t volumePercentage) override;

    ErrCode SetAppVolumeMuted(
        int32_t appUid,
        bool muted,
        int32_t volumeFlag) override;

    ErrCode SetAppRingMuted(
        int32_t appUid,
        bool muted) override;

    ErrCode SetAdjustVolumeForZone(
        int32_t zoneId) override;

    ErrCode IsAppVolumeMute(
        int32_t appUid,
        bool muted,
        bool& isMute) override;

    ErrCode SetSelfAppVolumeLevel(
        int32_t volumeLevel,
        int32_t volumeFlag) override;

    ErrCode SetSystemVolumeLevelWithDevice(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t deviceType,
        int32_t volumeFlag) override;

    ErrCode GetSystemVolumeLevel(
        int32_t volumeType,
        int32_t uid,
        int32_t& volumeLevel) override;

    ErrCode GetSystemAppVolumePercentageForUid(
        int32_t appUid,
        int32_t& volumePercentage) override;

    ErrCode GetSelfAppVolumeLevel(
        int32_t& volumeLevel) override;

    ErrCode SetStreamMuteLegacy(
        int32_t volumeType,
        bool mute,
        int32_t deviceType) override;

    ErrCode SetStreamMute(
        int32_t volumeType,
        bool mute,
        int32_t deviceType,
        int32_t volumeFlag) override;

    ErrCode GetStreamMute(
        int32_t volumeType,
        bool& retMute) override;

    ErrCode IsStreamActive(
        int32_t volumeType,
        bool& retActive) override;

    ErrCode IsStreamActiveByStreamUsage(
        int32_t streamUsage,
        bool& active) override;

    ErrCode SetDeviceActive(
        int32_t deviceType,
        bool active,
        int32_t uid) override;

    ErrCode IsDeviceActive(
        int32_t deviceType,
        bool& retActive) override;

    ErrCode GetActiveOutputDevice(
        int32_t& retDeviceType) override;

    ErrCode GetActiveInputDevice(
        int32_t& deviceType) override;

    ErrCode SetRingerModeLegacy(
        int32_t ringMode) override;

    ErrCode SetRingerMode(
        int32_t ringMode) override;

    ErrCode GetRingerMode(
        int32_t& retRingMode) override;

    ErrCode SetAudioScene(
        int32_t scene) override;

    ErrCode GetAudioScene(
        int32_t& retScene) override;

    ErrCode SetMicrophoneMute(
        bool isMute) override;

    ErrCode SetMicrophoneMuteAudioConfig(
        bool isMute) override;

    ErrCode IsMicrophoneMuteLegacy(
        bool& retIsMute) override;

    ErrCode IsMicrophoneMute(
        bool& retIsMute) override;

    ErrCode SetAudioInterruptCallback(
        uint32_t sessionID,
        const sptr<IRemoteObject>& object,
        uint32_t clientUid,
        int32_t zoneId) override;

    ErrCode UnsetAudioInterruptCallback(
        uint32_t sessionID,
        int32_t zoneID) override;

    ErrCode SetAudioRouteCallback(
        uint32_t sessionID,
        const sptr<IRemoteObject>& object,
        uint32_t clientUid) override;

    ErrCode UnsetAudioRouteCallback(
        uint32_t sessionID) override;

    ErrCode SetQueryClientTypeCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode SetAudioClientInfoMgrCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode SetAudioVKBInfoMgrCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode CheckVKBInfo(
        const std::string& bundleName,
        bool& isValid) override;

    ErrCode SetQueryBundleNameListCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode ActivateAudioInterrupt(
        const AudioInterrupt& audioInterrupt,
        int32_t zoneID,
        bool isUpdatedAudioStrategy) override;

    ErrCode DeactivateAudioInterrupt(
        const AudioInterrupt& audioInterrupt,
        int32_t zoneId,
        bool isRemoveFocusHis) override;

    ErrCode SetAudioManagerInterruptCallback(
        int32_t clientId,
        const sptr<IRemoteObject>& object) override;

    ErrCode UnsetAudioManagerInterruptCallback(
        int32_t clientId) override;

    ErrCode RequestAudioFocus(
        int32_t clientId,
        const AudioInterrupt& audioInterrupt) override;

    ErrCode AbandonAudioFocus(
        int32_t clientId,
        const AudioInterrupt& audioInterrupt) override;

    ErrCode GetStreamInFocus(
        int32_t zoneId,
        int32_t& retStreamType) override;

    ErrCode GetSessionInfoInFocus(
        AudioInterrupt& audioInterrupt,
        int32_t zoneId) override;

    ErrCode GetDevices(
        int32_t deviceFlag,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) override;

    ErrCode IsEnhancedRoutingSupported(
        bool& ret) override;

    ErrCode SelectOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors,
        int32_t audioDeviceSelectMode) override;

    ErrCode GetSelectedDeviceInfo(
        int32_t uid,
        int32_t pid,
        int32_t streamType,
        std::string& retStr) override;

    ErrCode SelectInputDevice(
        const sptr<AudioCapturerFilter>& audioCapturerFilter,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) override;

    ErrCode CreateRendererClient(
        std::shared_ptr<AudioStreamDescriptor>& streamDesc,
        uint32_t& flag,
        uint32_t& sessionId,
        std::string& networkId) override;

    ErrCode CreateCapturerClient(
        const std::shared_ptr<AudioStreamDescriptor>& streamDesc,
        uint32_t& flag,
        uint32_t& sessionId) override;

    ErrCode RegisterTracker(
        int32_t mode,
        const AudioStreamChangeInfo& streamChangeInfo,
        const sptr<IRemoteObject>& object) override;

    ErrCode UpdateTracker(
        int32_t mode,
        const AudioStreamChangeInfo& streamChangeInfo) override;

    ErrCode GetCurrentRendererChangeInfos(
        std::vector<std::shared_ptr<AudioRendererChangeInfo>>& audioRendererChangeInfos) override;

    ErrCode GetCurrentCapturerChangeInfos(
        std::vector<std::shared_ptr<AudioCapturerChangeInfo>>& audioCapturerChangeInfos) override;

    ErrCode SetLowPowerVolume(
        int32_t streamId,
        float volume) override;

    ErrCode GetLowPowerVolume(
        int32_t streamId,
        float& retVolume) override;

    ErrCode UpdateStreamState(
        int32_t clientUid,
        int32_t streamSetState,
        int32_t streamUsage) override;

    ErrCode GetSingleStreamVolume(
        int32_t streamId,
        float& retVolume) override;

    ErrCode GetVolumeGroupInfos(
        const std::string& networkId,
        std::vector<sptr<VolumeGroupInfo>>& infos) override;

    ErrCode GetNetworkIdByGroupId(
        int32_t groupId,
        std::string& networkId) override;

    ErrCode GetToneConfig(
        int32_t ltonetype,
        const std::string& countryCode,
        std::shared_ptr<ToneInfo>& config) override;

    ErrCode GetSupportedTones(
        const std::string& countryCode,
        std::vector<int32_t>& tones) override;

    ErrCode GetPreferredOutputDeviceDescriptors(
        const AudioRendererInfo& rendererInfo,
        bool forceNoBTPermission,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) override;

    ErrCode GetPreferredInputDeviceDescriptors(
        const AudioCapturerInfo& captureInfo,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) override;

    ErrCode SetClientCallbacksEnable(
        int32_t callbackchange,
        bool enable) override;

    ErrCode GetAudioFocusInfoList(
        std::vector<std::map<AudioInterrupt, int32_t>>& focusInfoList,
        int32_t zoneId) override;

    ErrCode SetSystemSoundUri(
        const std::string& key,
        const std::string& uri) override;

    ErrCode GetSystemSoundUri(
        const std::string& key,
        std::string& retUri) override;

    ErrCode GetSystemSoundPath(
        int32_t systemSoundType,
        std::string& retUri) override;

    ErrCode GetMinStreamVolume(
        float& retVolume) override;

    ErrCode GetMaxStreamVolume(
        float& retVolume) override;

    ErrCode GetMaxRendererInstances(
        int32_t& ret) override;

    ErrCode IsVolumeUnadjustable(
        bool& retIsUnadjustable) override;

    ErrCode AdjustVolumeByStep(
        int32_t adjustType) override;

    ErrCode AdjustSystemVolumeByStep(
        int32_t volumeType,
        int32_t adjustType) override;

    ErrCode GetSystemVolumeInDb(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t deviceType,
        float& retVolume) override;

    ErrCode QueryEffectSceneMode(
        SupportedEffectConfig& supportedEffectConfig) override;

    ErrCode GetHardwareOutputSamplingRate(
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        int32_t& ret) override;

    ErrCode GetAudioCapturerMicrophoneDescriptors(
        int32_t sessionId,
        std::vector<sptr<MicrophoneDescriptor>>& retMicList) override;

    ErrCode GetAvailableMicrophones(
        std::vector<sptr<MicrophoneDescriptor>>& retMicList) override;

    ErrCode SetDeviceAbsVolumeSupported(
        const std::string& macAddress,
        bool support,
        int32_t volume) override;

    ErrCode IsAbsVolumeScene(
        bool& retVolume) override;

    ErrCode SetA2dpDeviceVolume(
        const std::string& macAddress,
        int32_t volume,
        bool updateUi) override;

    ErrCode SetNearlinkDeviceVolume(
        const std::string& macAddress,
        int32_t volumeType,
        int32_t volume,
        bool updateUi) override;

    ErrCode GetAvailableDevices(
        int32_t usage,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDeviceList) override;

    ErrCode SetAvailableDeviceChangeCallback(
        int32_t clientId,
        int32_t usage,
        const sptr<IRemoteObject>& object) override;

    ErrCode UnsetAvailableDeviceChangeCallback(
        int32_t clientId,
        int32_t usage) override;

    ErrCode IsSpatializationEnabled(
        bool& ret) override;

    ErrCode IsSpatializationEnabled(
        const std::string& address,
        bool& ret) override;

    ErrCode SetSpatializationEnabled(
        bool enable) override;

    ErrCode SetSpatializationEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) override;

    ErrCode IsHeadTrackingEnabled(
        bool& ret) override;

    ErrCode IsHeadTrackingEnabled(
        const std::string& address,
        bool& ret) override;

    ErrCode SetHeadTrackingEnabled(
        bool enable) override;

    ErrCode SetHeadTrackingEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) override;

    ErrCode GetSpatializationState(
        int32_t streamUsage,
        AudioSpatializationState& retState) override;

    ErrCode IsSpatializationSupported(
        bool& ret) override;

    ErrCode IsSpatializationSupportedForDevice(
        const std::string& address,
        bool& ret) override;

    ErrCode IsHeadTrackingSupported(
        bool& ret) override;

    ErrCode IsHeadTrackingSupportedForDevice(
        const std::string& address,
        bool& ret) override;

    ErrCode UpdateSpatialDeviceState(
        const AudioSpatialDeviceState& audioSpatialDeviceState) override;

    ErrCode RegisterSpatializationStateEventListener(
        uint32_t sessionID,
        int32_t streamUsage,
        const sptr<IRemoteObject>& object) override;

    ErrCode ConfigDistributedRoutingRole(
        const std::shared_ptr<AudioDeviceDescriptor>& descriptor,
        int32_t type) override;

    ErrCode SetDistributedRoutingRoleCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode UnsetDistributedRoutingRoleCallback() override;

    ErrCode UnregisterSpatializationStateEventListener(
        uint32_t sessionID) override;

    ErrCode RegisterPolicyCallbackClient(
        const sptr<IRemoteObject>& object,
        int32_t zoneID) override;

    ErrCode RegisterAudioZoneClient(
        const sptr<IRemoteObject>& object) override;

    ErrCode CreateAudioZone(
        const std::string& name,
        const AudioZoneContext& context,
        int32_t& zoneId,
        int32_t clientPid) override;

    ErrCode ReleaseAudioZone(
        int32_t zoneId) override;

    ErrCode GetAllAudioZone(
        std::vector<std::shared_ptr<AudioZoneDescriptor>>& retZoneDesc) override;

    ErrCode GetAudioZone(
        int32_t zoneId,
        std::shared_ptr<AudioZoneDescriptor>& desc) override;

    ErrCode BindDeviceToAudioZone(
        int32_t zoneId,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices) override;

    ErrCode UnBindDeviceToAudioZone(
        int32_t zoneId,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices) override;

    ErrCode EnableAudioZoneReport(
        bool enable) override;

    ErrCode EnableAudioZoneChangeReport(
        int32_t zoneId,
        bool enable) override;

    ErrCode AddUidToAudioZone(
        int32_t zoneId,
        int32_t uid) override;

    ErrCode RemoveUidFromAudioZone(
        int32_t zoneId,
        int32_t uid) override;

    ErrCode AddStreamToAudioZone(
        int32_t zoneId,
        const AudioZoneStream& stream) override;

    ErrCode RemoveStreamFromAudioZone(
        int32_t zoneId,
        const AudioZoneStream& stream) override;

    ErrCode SetZoneDeviceVisible(
        bool visible) override;

    ErrCode EnableSystemVolumeProxy(
        int32_t zoneId,
        int32_t deviceType,
        bool enable) override;

    ErrCode GetAudioInterruptForZone(
        int32_t zoneId,
        std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) override;

    ErrCode GetAudioInterruptForZone(
        int32_t zoneId,
        const std::string& deviceTag,
        std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) override;

    ErrCode EnableAudioZoneInterruptReport(
        int32_t zoneId,
        const std::string& deviceTag,
        bool enable) override;

    ErrCode InjectInterruptToAudioZone(
        int32_t zoneId,
        const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) override;

    ErrCode InjectInterruptToAudioZone(
        int32_t zoneId,
        const std::string& deviceTag,
        const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) override;

    ErrCode SetCallDeviceActive(
        int32_t deviceType,
        bool active,
        const std::string& address,
        int32_t uid) override;

    ErrCode GetConverterConfig(
        ConverterConfig& retCnf) override;

    ErrCode GetActiveBluetoothDevice(
        std::shared_ptr<AudioDeviceDescriptor>& descs) override;

    ErrCode IsHighResolutionExist(
        bool& ret) override;

    ErrCode SetHighResolutionExist(
        bool highResExist) override;

    ErrCode GetSpatializationSceneType(
        int32_t& type) override;

    ErrCode SetSpatializationSceneType(
        int32_t spatializationSceneType) override;

    ErrCode GetMaxAmplitude(
        int32_t deviceId,
        float& retMaxAmplitude) override;

    ErrCode IsHeadTrackingDataRequested(
        const std::string& macAddress,
        bool& ret) override;

    ErrCode SetAudioDeviceRefinerCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode UnsetAudioDeviceRefinerCallback() override;

    ErrCode TriggerFetchDevice(
        const AudioStreamDeviceChangeReasonExt& reason) override;

    ErrCode DisableSafeMediaVolume() override;

    ErrCode GetDevicesInner(
        int32_t deviceFlag,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) override;

    ErrCode SetMicrophoneMutePersistent(
        bool isMute,
        int32_t type) override;

    ErrCode GetPersistentMicMuteState(
        bool& retMuteState) override;

    ErrCode GetSupportedAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray) override;

    ErrCode GetAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray) override;

    ErrCode SetAudioEffectProperty(
        const AudioEffectPropertyArray& propertyArray) override;

    ErrCode InjectInterruption(
        const std::string& networkId,
        const InterruptEvent& event) override;

    ErrCode ActivateAudioSession(
        int32_t strategy,
        bool stateChangeCallbackFlag) override;

    ErrCode DeactivateAudioSession() override;

    ErrCode IsAudioSessionActivated(
        bool& retIsActivated) override;

    ErrCode SetInputDevice(
        int32_t deviceType,
        uint32_t session_ID,
        int32_t sourceType,
        bool isRunning) override;

    ErrCode SetSplitModeReady() override;

    ErrCode LoadSplitModule(
        const std::string& splitArgs,
        const std::string& networkId) override;

    ErrCode GetSystemActiveVolumeType(
        int32_t clientUid,
        int32_t& audioStreamType) override;

    ErrCode GetOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) override;

    ErrCode GetInputDevice(
        const sptr<AudioCapturerFilter>& audioCapturerFilter,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) override;

    ErrCode SetAudioDeviceAnahsCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode UnsetAudioDeviceAnahsCallback() override;

    ErrCode IsAllowedPlayback(
        int32_t uid,
        int32_t pid,
        uint32_t sessionId,
        int32_t streamUsage,
        bool& isAllowed,
        bool& silentControl) override;

    ErrCode SetVoiceRingtoneMute(
        bool isMute) override;

    ErrCode SetCallbackRendererInfo(
        const AudioRendererInfo& rendererInfo,
        int32_t uid) override;

    ErrCode SetCallbackCapturerInfo(
        const AudioCapturerInfo& capturerInfo,
        int32_t uid) override;

    ErrCode GetStreamInFocusByUid(
        int32_t uid,
        int32_t zoneId,
        int32_t& retStreamType) override;

    ErrCode SetPreferredDevice(
        int32_t preferredType,
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        int32_t uid) override;

    ErrCode SetDeviceVolumeBehavior(
        const std::string& networkId,
        int32_t deviceType,
        const VolumeBehavior& volumeBehavior) override;

    ErrCode SetVirtualCall(
        bool isVirtual) override;

    ErrCode SetDeviceConnectionStatus(
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        bool isConnected) override;

    ErrCode ExcludeOutputDevices(
        int32_t audioDevUsage,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) override;

    ErrCode UnexcludeOutputDevices(
        int32_t audioDevUsage,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) override;

    ErrCode GetExcludedDevices(
        int32_t audioDevUsage,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) override;

    ErrCode IsSpatializationEnabledForCurrentDevice(
        bool& ret) override;

    ErrCode SetQueryAllowedPlaybackCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode ActivatePreemptMode() override;

    ErrCode DeactivatePreemptMode() override;

    ErrCode IsFastPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t usage,
        bool& retSupported) override;

    ErrCode IsFastRecordingSupported(
        const AudioStreamInfo& streamInfo,
        int32_t source,
        bool& retSupported) override;

    ErrCode IsMultichannelPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) override;

    ErrCode IsDirectPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) override;

    ErrCode IsOffloadPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) override;

    ErrCode GetDmDeviceType(
        uint16_t& retDeviceType) override;

    ErrCode GetDirectPlaybackSupport(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        int32_t& retMode) override;

    ErrCode NotifySessionStateChange(
        int32_t uid,
        int32_t pid,
        bool hasSession) override;

    ErrCode NotifyFreezeStateChange(
        const std::set<int32_t>& pidList,
        bool isFreeze) override;

    ErrCode ResetAllProxy() override;

    ErrCode NotifyProcessBackgroundState(
        int32_t uid,
        int32_t pid) override;

    ErrCode SetBackgroundMuteCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode IsAcousticEchoCancelerSupported(
        int32_t sourceType,
        bool& ret) override;

    ErrCode ForceStopAudioStream(
        int32_t audioType) override;

    ErrCode IsCapturerFocusAvailable(
        const AudioCapturerInfo& capturerInfo,
        bool& ret) override;

    ErrCode GetMaxVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retMaxVolumeLevel) override;

    ErrCode GetMinVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retMinVolumeLevel) override;

    ErrCode GetVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retVolumeLevel) override;

    ErrCode GetStreamMuteByUsage(
        int32_t streamUsage,
        bool& isMute) override;

    ErrCode GetVolumeInDbByStream(
        int32_t streamUsage,
        int32_t volumeLevel,
        int32_t deviceType,
        float& ret) override;

    ErrCode GetSupportedAudioVolumeTypes(
        std::vector<int32_t>& ret) override;

    ErrCode GetAudioVolumeTypeByStreamUsage(
        int32_t streamUsage,
        int32_t& volumeType) override;

    ErrCode GetStreamUsagesByVolumeType(
        int32_t audioVolumeType,
        std::vector<int32_t>& ret) override;

    ErrCode SetCallbackStreamUsageInfo(
        const std::set<int32_t>& streamUsages) override;

    ErrCode UpdateDeviceInfo(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDesc,
        int32_t command) override;

    ErrCode SetSleAudioOperationCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode SetKaraokeParameters(
        int32_t deviceType,
        int32_t paramType,
        int32_t value,
        bool& ret) override;

    ErrCode SetLoopbackVolume(
        float volume,
        bool& ret) override;

    ErrCode GetLoopbackVolume(
        float& volume,
        bool& ret) override;

    ErrCode IsAudioLoopbackSupported(
        int32_t mode,
        int32_t deviceType,
        bool& isSupported) override;

    ErrCode GetLoopbackSupportedDevicePairs(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& inputDevices,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& outputDevices,
        int32_t& ret) override;

    ErrCode GetLoopbackPreferredDevicePair(
        std::shared_ptr<AudioDeviceDescriptor>& inputDevice,
        std::shared_ptr<AudioDeviceDescriptor>& outputDevice,
        int32_t& ret) override;

    ErrCode SetCollaborativePlaybackEnabledForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enabled) override;

    ErrCode IsCollaborativePlaybackSupported(
        bool& ret) override;

    ErrCode IsCollaborativePlaybackSupportedForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool& isSupported) override;

    ErrCode IsCollaborativePlaybackEnabledForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool& enabled) override;

    ErrCode SetAudioSessionScene(
        int32_t audioSessionScene) override;

    ErrCode GetDefaultOutputDevice(
        int32_t& deviceType) override;

    ErrCode SetDefaultOutputDevice(
        int32_t deviceType) override;

    ErrCode ForceVolumeKeyControlType(
        int32_t volumeType,
        int32_t duration,
        int32_t& ret) override;

    ErrCode SetQueryDeviceVolumeBehaviorCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode GetVADeviceBroker(
        sptr<IRemoteObject>& client) override;

    ErrCode GetVADeviceController(
        const std::string& macAddress,
        sptr<IRemoteObject>& controller) override;

    ErrCode SetAppConcurrencyMode(
        int32_t appUid,
        int32_t mode) override;

    ErrCode SetAppSilentOnDisplay(
        int32_t displayId) override;

    ErrCode IsIntelligentNoiseReductionEnabledForCurrentDevice(
        int32_t sourceType,
        bool& ret) override;

    ErrCode SetSystemVolumeDegree(
        int32_t volumeType,
        int32_t volumeDegree,
        int32_t volumeFlag,
        int32_t uid) override;

    ErrCode GetSystemVolumeDegree(
        int32_t volumeType,
        int32_t uid,
        int32_t& volumeDegree) override;

    ErrCode GetMinVolumeDegree(
        int32_t volumeType,
        int32_t deviceType,
        int32_t& volumeDegree) override;

    ErrCode SetAncoSourceOutputStreamMute(
        int32_t uid,
        bool setMute) override;

    ErrCode UpdateSafeVolumeByStrMode() override;

    ErrCode SetOffloadAllowedForUid(
        uint32_t uid,
        bool allowed) override;

    ErrCode RecordBootAnimationClientStateTime(
        const std::vector<int64_t>& info) override;

    ErrCode GetAudioDebugInfo(
        uint32_t sessionId,
        std::shared_ptr<AudioDebugInfo>& audioDebugInfo) override;

    ErrCode GetAudioZoneByName(
        const std::string& name,
        int32_t& zoneId) override;

    ErrCode AddStreamsToAudioZone(
        int32_t zoneId,
        const std::vector<AudioZoneStream>& streams) override;

    ErrCode RemoveStreamsFromAudioZone(
        int32_t zoneId,
        const std::vector<AudioZoneStream>& streams) override;

    ErrCode SelectInputDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor) override;

    ErrCode GetSelectedInputDevice(
        std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor) override;

    ErrCode ClearSelectedInputDevice() override;

    ErrCode PreferBluetoothAndNearlinkRecord(
        uint32_t category) override;

    ErrCode GetPreferBluetoothAndNearlinkRecord(
        uint32_t& category) override;

    ErrCode RestoreOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter) override;

    ErrCode ReloadLoudVolumeMode(
        int32_t streamInFocus,
        int32_t setVolMode,
        bool& ret) override;

    ErrCode IsSupportInnerCaptureOffload(
        bool& ret) override;

    ErrCode SelectPrivateDevice(
        int32_t devType,
        const std::string& macAddress) override;

    ErrCode ForceSelectDevice(
        int32_t devType,
        const std::string& macAddress,
        const sptr<AudioRendererFilter>& filter) override;

    ErrCode SetActiveHfpDevice(
        const std::string& macAddress) override;

    ErrCode RestoreDistributedDeviceInfo() override;

    ErrCode SetSleVoiceStatusFlag(
        bool isSleVoiceStatus) override;

    ErrCode GetVirtualCall(
        bool& isVirtualCall) override;

    ErrCode AddUidUsagesToAudioZone(
        int32_t zoneId,
        int32_t uid,
        const std::set<int32_t>& usages) override;

    ErrCode RemoveUidUsagesFromAudioZone(
        int32_t zoneId,
        int32_t uid,
        const std::set<int32_t>& usages) override;

    ErrCode EnableMuteSuggestionWhenMixWithOthers(
        bool enable) override;

    ErrCode SetAudioSessionCapturerMuteHint(
        bool mute) override;

    ErrCode IsOtherMediaPlaying(
        bool& retIsExistence) override;

    ErrCode GetAudioSceneFromAllZones(
        int32_t& audioScene) override;

    ErrCode UpdateContextForAudioZone(
        int32_t zoneId,
        const AudioZoneContext& context) override;

    ErrCode SetCustomAudioMix(
        const std::string& zoneName,
        const std::vector<AudioZoneMix>& audioMixes) override;

    ErrCode NotifyStreamSilentChange(
        int32_t clientPid,
        uint32_t streamId) override;

    ErrCode IsAdaptiveSpatialRenderingEnabled(
        const std::string& address,
        bool& ret) override;

    ErrCode SetAdaptiveSpatialRenderingEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) override;

    ErrCode GetCurrentSpatialAudioSourceType(
        int32_t& ret) override;

    ErrCode SetAudioSessionBehavior(
        uint32_t behavior) override;

    ErrCode SetDeclaredDeviceTypes(
        const std::set<int32_t>& deviceTypes) override;

    ErrCode GetActiveStreamsVolumeInfo(
        std::vector<ActiveStreamVolumeInfo>& ActiveStreamsVolumeInfo) override;

    ErrCode SetAudioZoneVolumeConfig(
        const std::string& zoneName,
        const std::vector<AudioZoneVolumeConfig>& configs) override;

    ErrCode TriggerAudioZoneVolumeSync() override;

    ErrCode SetMediaOutputDevice(
        int32_t deviceType) override;

    ErrCode SetRegisterInterruptCallbackFlag(
        uint32_t streamId,
        bool interruptCallbackFlag) override;

    ErrCode SetRegisterStateChangeCallbackFlag(
        bool stateChangeCallbackFlag) override;

    ErrCode GetSessionDebugInfo(
        std::shared_ptr<AudioSessionDebugInfo>& sessionDebugInfo) override;

    ErrCode GetCurrentRendererChangeInfosForZone(
        int32_t zoneId,
        std::vector<std::shared_ptr<AudioRendererChangeInfo>>& infos) override;

    ErrCode CreateLoopback(
        int32_t mode,
        int32_t type,
        const sptr<IRemoteObject>& cbObject,
        sptr<IRemoteObject>& loopback,
        int32_t& ret) override;

    ErrCode DestroyLoopback(
        int32_t type,
        int32_t& ret) override;

    ErrCode GetAudioZoneForApp(
        const std::vector<int32_t>& userIds,
        std::vector<int32_t>& retUserIds) override;

    ErrCode AddStreamIdToAudioZone(
        int32_t zoneId,
        uint32_t streamId) override;

    ErrCode RemoveStreamIdFromAudioZone(
        int32_t zoneId,
        uint32_t streamId) override;

    ErrCode IsPersonalizedSpatializationSupported(
        bool& ret) override;

    ErrCode IsPersonalizedSpatializationEnabled(
        const std::string& address,
        bool& ret) override;

    ErrCode SetPersonalizedSpatializationEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) override;

    ErrCode DownloadPersonalizedHRTF(
        int fd,
        int64_t length) override;

    ErrCode IsAudioSeparationEffectSupported(
        bool& ret) override;

    ErrCode SetAudioSeparationEffectEnabled(
        bool enabled,
        int32_t uid,
        int64_t streamId) override;

    ErrCode SetAudioSeparationEffectVolume(
        int32_t type,
        double volume) override;

    ErrCode SetSystemVolumeChangeCallbackInfo(
        const SystemVolumeFilter& filter) override;

    ErrCode RemoveSystemVolumeChangeCallbackInfo(
        const SystemVolumeFilter& filter) override;

    ErrCode RemoveAllSystemVolumeChangeCallbackInfo() override;

    ErrCode PauseAudioFocusForExtAudioZone() override;

    ErrCode ResumeAudioFocusForExtAudioZone() override;

    ErrCode EnableSystemRecordController(
        bool show,
        const SystemRecordControllerConfig& config) override;

    ErrCode GetSystemVolumeDegreeWithDevice(
        int32_t volumeType,
        int32_t deviceType,
        const std::string& networkId,
        int32_t& volumeDegree) override;

    ErrCode SkipDeviceTypes(
        bool skipped,
        const std::vector<int32_t>& deviceTypes) override;

    ErrCode SetVoipRendererMute(
        int32_t appUid,
        int64_t streamId,
        bool muted,
        const sptr<IRemoteObject>& callerObj) override;

    ErrCode SetVoipCapturerMute(
        int32_t appUid,
        int64_t streamId,
        bool muted,
        const sptr<IRemoteObject>& callerObj) override;

private:
    static inline BrokerDelegator<AudioPolicyProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_AUDIOPOLICYPROXY_H

