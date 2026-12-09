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

#ifndef OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVICEPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVICEPROXY_H

#include <iremote_proxy.h>
#include "istandard_audio_service.h"

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

class StandardAudioServiceProxy : public IRemoteProxy<IStandardAudioService> {
public:
    explicit StandardAudioServiceProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardAudioService>(remote)
    {}

    virtual ~StandardAudioServiceProxy()
    {}

    ErrCode GetAudioParameter(
        const std::string& key,
        std::string& value) override;

    ErrCode SetAudioParameter(
        const std::string& key,
        const std::string& value) override;

    ErrCode GetExtraParameters(
        const std::string& mainKey,
        const std::vector<std::string>& subKyes,
        std::vector<StringPair>& parameters) override;

    ErrCode SetExtraParameters(
        const std::string& key,
        const std::vector<StringPair>& kvpairs) override;

    ErrCode SetMicrophoneMute(
        bool isMute) override;

    ErrCode SetAudioScene(
        int32_t audioScene,
        int32_t a2dpOffloadFlag,
        bool scoExcludeFlag,
        int32_t phoneCallSceneType) override;

    ErrCode UpdateActiveDevicesRoute(
        const std::vector<IntPair>& activeDevices,
        int32_t a2dpOffloadFlag,
        uint32_t pipeId,
        const std::string& networkId) override;

    ErrCode UpdateDualToneState(
        bool enable,
        int32_t sessionId,
        const std::string& dupSinkName) override;

    ErrCode SetParameterCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode GetAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        std::string& value) override;

    ErrCode SetAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        const std::string& value) override;

    ErrCode NotifyDeviceInfo(
        const std::string& networkId,
        bool connected) override;

    ErrCode NotifyTaskIdProxy(
        const std::string& taskId,
        bool connected) override;

    ErrCode CheckRemoteDeviceState(
        const std::string& networkId,
        int32_t deviceRole,
        bool isStartDevice) override;

    ErrCode SetVoiceVolume(
        float volume) override;

    ErrCode SetAudioMonoState(
        bool audioMono) override;

    ErrCode SetAudioBalanceValue(
        float audioBalance) override;

    ErrCode CreateAudioProcess(
        const AudioProcessConfig& config,
        int32_t& errorCode,
        const AudioPlaybackCaptureConfig& filterConfig,
        sptr<IRemoteObject>& client) override;

    ErrCode LoadAudioEffectLibraries(
        const std::vector<Library>& libraries,
        const std::vector<Effect>& effects,
        std::vector<Effect>& successEffects,
        bool& hasEffectsLoaded) override;

    ErrCode CreateEffectChainManager(
        const std::vector<EffectChain>& effectChains,
        const EffectChainManagerParam& effectParam,
        const EffectChainManagerParam& enhanceParam) override;

    ErrCode SetOutputDeviceSink(
        int32_t device,
        const std::string& sinkName) override;

    ErrCode SetActiveOutputDevice(
        int32_t deviceType) override;

    ErrCode CreatePlaybackCapturerManager(
        bool& isSuccess) override;

    ErrCode RegiestPolicyProvider(
        const sptr<IRemoteObject>& object) override;

    ErrCode RegistCoreServiceProvider(
        const sptr<IRemoteObject>& object) override;

    ErrCode SetWakeupSourceCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode UpdateSpatializationState(
        const AudioSpatializationState& spatializationState) override;

    ErrCode UpdateSpatialDeviceType(
        int32_t spatialDeviceType) override;

    ErrCode OffloadSetVolume(
        float volume,
        uint32_t renderId) override;

    ErrCode NotifyStreamVolumeChanged(
        int32_t streamType,
        float volume) override;

    ErrCode SetSpatializationSceneType(
        int32_t spatializationSceneType) override;

    ErrCode GetMaxAmplitude(
        bool isOutputDevice,
        const std::string& deviceClass,
        int32_t sourceType,
        float& maxAmplitude) override;

    ErrCode GetInputMaxAmplitude(
        const std::string& sourceName,
        float& maxAmplitude) override;

    ErrCode ResetRouteForDisconnect(
        int32_t type) override;

    ErrCode GetEffectLatency(
        const std::string& sessionId,
        uint32_t& latency) override;

    ErrCode UpdateLatencyTimestamp(
        const std::string& timestamp,
        bool isRenderer) override;

    ErrCode SetAsrAecMode(
        int32_t asrAecMode) override;

    ErrCode GetAsrAecMode(
        int32_t& asrAecMode) override;

    ErrCode SetAsrNoiseSuppressionMode(
        int32_t asrNoiseSuppressionMode) override;

    ErrCode SetOffloadMode(
        uint32_t sessionId,
        int32_t state,
        bool isAppBack) override;

    ErrCode UnsetOffloadMode(
        uint32_t sessionId) override;

    ErrCode CheckHibernateState(
        bool onHibernate) override;

    ErrCode GetAsrNoiseSuppressionMode(
        int32_t& asrNoiseSuppressionMode) override;

    ErrCode SetAsrWhisperDetectionMode(
        int32_t asrWhisperDetectionMode) override;

    ErrCode GetAsrWhisperDetectionMode(
        int32_t& asrWhisperDetectionMode) override;

    ErrCode SetAsrVoiceControlMode(
        int32_t asrVoiceControlMode,
        bool on) override;

    ErrCode SetAsrVoiceMuteMode(
        int32_t asrVoiceMuteMode,
        bool on) override;

    ErrCode IsWhispering(
        int32_t& whisperRes) override;

    ErrCode GetEffectOffloadEnabled(
        bool& isEffectOffloadEnabled) override;

    ErrCode GetAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray,
        int32_t deviceType) override;

    ErrCode SetAudioEffectProperty(
        const AudioEffectPropertyArray& propertyArray,
        int32_t deviceType) override;

    ErrCode SuspendRenderSink(
        const std::string& sinkName) override;

    ErrCode RestoreRenderSink(
        const std::string& sinkName) override;

    ErrCode LoadHdiEffectModel() override;

    ErrCode UpdateEffectBtOffloadSupported(
        bool isSupported) override;

    ErrCode SetSinkMuteForSwitchDevice(
        const std::string& deviceClass,
        int32_t durationUs,
        bool mute,
        const std::string& networkId) override;

    ErrCode SetRotationToEffect(
        uint32_t rotate) override;

    ErrCode UpdateSessionConnectionState(
        int32_t sessionID,
        int32_t state) override;

    ErrCode SetNonInterruptMute(
        uint32_t sessionId,
        bool muteFlag) override;

    ErrCode RestoreSession(
        uint32_t sessionID,
        const RestoreInfoIpc& restoreInfoIpc) override;

    ErrCode CreateIpcOfflineStream(
        int32_t& errorCode,
        sptr<IRemoteObject>& client) override;

    ErrCode GetOfflineAudioEffectChains(
        std::vector<std::string>& effectChains) override;

    ErrCode GetStandbyStatus(
        uint32_t sessionId,
        bool& isStandby,
        int64_t& enterStandbyTime) override;

    ErrCode GenerateSessionId(
        uint32_t& sessionId) override;

    ErrCode GetAllSinkInputs(
        std::vector<SinkInput>& sinkInputs) override;

    ErrCode NotifyAccountsChanged() override;

    ErrCode NotifyAudioPolicyReady() override;

    ErrCode SetInnerCapLimit(
        uint32_t innerCapLimit) override;

    ErrCode LoadHdiAdapter(
        uint32_t devMgrType,
        const std::string& adapterName) override;

    ErrCode UnloadHdiAdapter(
        uint32_t devMgrType,
        const std::string& adapterName,
        bool force) override;

    ErrCode CheckCaptureLimit(
        const AudioPlaybackCaptureConfig& config,
        int32_t& innerCapId) override;

    ErrCode ReleaseCaptureLimit(
        int32_t innerCapId) override;

    ErrCode CreateHdiSinkPort(
        const std::string& deviceClass,
        const std::string& idInfo,
        const IAudioSinkAttr& attr,
        uint32_t& renderId) override;

    ErrCode CreateSinkPort(
        uint32_t idBase,
        uint32_t idType,
        const std::string& idInfo,
        const IAudioSinkAttr& attr,
        uint32_t& renderId) override;

    ErrCode CreateHdiSourcePort(
        const std::string& deviceClass,
        const std::string& idInfo,
        const IAudioSourceAttr& attr,
        uint32_t& captureId) override;

    ErrCode CreateSourcePort(
        uint32_t idBase,
        uint32_t idType,
        const std::string& idInfo,
        const IAudioSourceAttr& attr,
        uint32_t& captureId) override;

    ErrCode RegisterVADeviceController(
        const std::string& macAddress,
        const sptr<IRemoteObject>& controller) override;

    ErrCode UnregisterVADeviceController(
        const std::string& macAddress) override;

    ErrCode DestroyHdiPort(
        uint32_t id) override;

    ErrCode SetDeviceConnectedFlag(
        bool flag) override;

    ErrCode SetDmDeviceType(
        uint16_t dmDeviceType,
        int32_t deviceType) override;

    ErrCode RegisterDataTransferMonitorParam(
        int32_t callbackId,
        const DataTransferMonitorParam& param) override;

    ErrCode UnregisterDataTransferMonitorParam(
        int32_t callbackId) override;

    ErrCode RegisterDataTransferCallback(
        const sptr<IRemoteObject>& object) override;

    ErrCode NotifySettingsDataReady() override;

    ErrCode IsAcousticEchoCancelerSupported(
        int32_t sourceType,
        bool& isSupported) override;

    ErrCode SetLatestMuteState(
        uint32_t sessionId,
        bool muteFlag) override;

    ErrCode ForceStopAudioStream(
        int32_t audioType) override;

    ErrCode CreateAudioWorkgroup(
        const sptr<IRemoteObject>& object,
        int32_t& workgroupId) override;

    ErrCode ReleaseAudioWorkgroup(
        int32_t workgroupId) override;

    ErrCode AddThreadToGroup(
        int32_t workgroupId,
        int32_t tokenId) override;

    ErrCode RemoveThreadFromGroup(
        int32_t workgroupId,
        int32_t tokenId) override;

    ErrCode StartGroup(
        int32_t workgroupId,
        uint64_t startTime,
        uint64_t deadlineTime) override;

    ErrCode StopGroup(
        int32_t workgroupId) override;

    ErrCode SetBtHdiInvalidState() override;

    ErrCode SetKaraokeParameters(
        int32_t deviceType,
        int32_t paramType,
        int32_t value,
        bool& ret) override;

    ErrCode IsAudioLoopbackSupported(
        int32_t mode,
        int32_t deviceType,
        bool& ret) override;

    ErrCode ImproveAudioWorkgroupPrio(
        const std::unordered_map<int32_t, bool>& threads) override;

    ErrCode RestoreAudioWorkgroupPrio(
        const std::unordered_map<int32_t, int32_t>& threads) override;

    ErrCode SetRenderWhitelist(
        const std::vector<std::string>& list) override;

    ErrCode GetVolumeBySessionId(
        uint32_t sessionId,
        float& volume) override;

    ErrCode AddCaptureInjector(
        uint32_t sinkPortidx,
        std::string& rate,
        std::string& format,
        std::string& channels,
        std::string& bufferSize) override;

    ErrCode RemoveCaptureInjector(
        uint32_t sinkPortidx) override;

    ErrCode RegisterCallbackHandle(
        const sptr<IRemoteObject>& object) override;

    ErrCode GetCurrentOutputPipeChangeInfos(
        std::vector<std::shared_ptr<AudioOutputPipeInfo>>& pipeChangeInfos) override;

    ErrCode GetCurrentInputPipeChangeInfos(
        std::vector<std::shared_ptr<AudioInputPipeInfo>>& pipeChangeInfos) override;

    ErrCode SetCallbackHandleEnable(
        uint32_t callbackId,
        bool enable) override;

    ErrCode ReleaseActiveDeviceRoute(
        int32_t deviceType,
        int32_t deviceFlag,
        const std::string& networkId) override;

    ErrCode SetAuxiliarySinkEnable(
        bool isEnabled) override;

    ErrCode ReportPlaybackCaptureUserChoice(
        uint32_t sessionId,
        bool choice) override;

    ErrCode ReportWakeupEvent(
        const AudioWakeupTrackInfo& audioWakeupTrackInfo) override;

    ErrCode SetAncoRecordingConfigChanged(
        const std::vector<std::string>& bundleNameList) override;

    ErrCode SetForegroundList(
        const std::vector<std::string>& list) override;

    ErrCode GetVolumeDataCount(
        const std::string& sinkName,
        int64_t& ret) override;

    ErrCode GetPrivacyTypeAudioServer(
        uint32_t sessionId,
        int32_t& privacyType,
        int32_t& ret) override;

    ErrCode RegistAdapterManagerCallback(
        const sptr<IRemoteObject>& object,
        const std::string& networkId) override;

    ErrCode UnRegistAdapterManagerCallback(
        const std::string& networkId) override;

    ErrCode GetRemoteAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        std::string& value) override;

    ErrCode RequestUserPrivacyAuthority(
        uint32_t sessionId) override;

    ErrCode SetAudioSceneForPipe(
        uint32_t pipeId,
        int32_t audioScene,
        bool scoExcludeFlag) override;

    ErrCode CreateCallTransferProxy() override;

    ErrCode NotifySensitiveRecordPermit(
        uint32_t sessionId,
        bool isPermitted) override;

private:
    static inline BrokerDelegator<StandardAudioServiceProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVICEPROXY_H

