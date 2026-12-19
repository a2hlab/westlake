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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVICE_H
#define OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVICE_H

#include <cstdint>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_capturer_types.h"
#include "audio_effect.h"
#include "audio_engine_callback_types.h"
#include "audio_info.h"
#include "audio_interrupt_info.h"
#include "audio_service_types.h"
#include "audio_stutter.h"
#include "hdi_adapter_type.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioPlaybackCaptureConfig;
using OHOS::AudioStandard::AudioProcessConfig;
using OHOS::AudioStandard::RestoreInfoIpc;
using OHOS::AudioStandard::SinkInput;
using OHOS::AudioStandard::Library;
using OHOS::AudioStandard::Effect;
using OHOS::AudioStandard::EffectChain;
using OHOS::AudioStandard::EffectChainManagerParam;
using OHOS::AudioStandard::AudioSpatializationState;
using OHOS::AudioStandard::AudioEffectPropertyArray;
using OHOS::AudioStandard::IAudioSinkAttr;
using OHOS::AudioStandard::IAudioSourceAttr;
using OHOS::AudioStandard::DataTransferMonitorParam;
using OHOS::AudioStandard::InterruptEventInternal;
using OHOS::AudioStandard::AudioOutputPipeInfo;
using OHOS::AudioStandard::AudioInputPipeInfo;
using OHOS::AudioStandard::AudioWakeupTrackInfo;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

enum class IStandardAudioServiceIpcCode {
    COMMAND_GET_AUDIO_PARAMETER = 0,
    COMMAND_SET_AUDIO_PARAMETER,
    COMMAND_GET_EXTRA_PARAMETERS,
    COMMAND_SET_EXTRA_PARAMETERS,
    COMMAND_SET_MICROPHONE_MUTE,
    COMMAND_SET_AUDIO_SCENE,
    COMMAND_UPDATE_ACTIVE_DEVICES_ROUTE,
    COMMAND_UPDATE_DUAL_TONE_STATE,
    COMMAND_SET_PARAMETER_CALLBACK,
    COMMAND_GET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_OUT_STRING,
    COMMAND_SET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_IN_STRING,
    COMMAND_NOTIFY_DEVICE_INFO,
    COMMAND_NOTIFY_TASK_ID_PROXY,
    COMMAND_CHECK_REMOTE_DEVICE_STATE,
    COMMAND_SET_VOICE_VOLUME,
    COMMAND_SET_AUDIO_MONO_STATE,
    COMMAND_SET_AUDIO_BALANCE_VALUE,
    COMMAND_CREATE_AUDIO_PROCESS,
    COMMAND_LOAD_AUDIO_EFFECT_LIBRARIES,
    COMMAND_CREATE_EFFECT_CHAIN_MANAGER,
    COMMAND_SET_OUTPUT_DEVICE_SINK,
    COMMAND_SET_ACTIVE_OUTPUT_DEVICE,
    COMMAND_CREATE_PLAYBACK_CAPTURER_MANAGER,
    COMMAND_REGIEST_POLICY_PROVIDER,
    COMMAND_REGIST_CORE_SERVICE_PROVIDER,
    COMMAND_SET_WAKEUP_SOURCE_CALLBACK,
    COMMAND_UPDATE_SPATIALIZATION_STATE,
    COMMAND_UPDATE_SPATIAL_DEVICE_TYPE,
    COMMAND_OFFLOAD_SET_VOLUME,
    COMMAND_NOTIFY_STREAM_VOLUME_CHANGED,
    COMMAND_SET_SPATIALIZATION_SCENE_TYPE,
    COMMAND_GET_MAX_AMPLITUDE,
    COMMAND_GET_INPUT_MAX_AMPLITUDE,
    COMMAND_RESET_ROUTE_FOR_DISCONNECT,
    COMMAND_GET_EFFECT_LATENCY,
    COMMAND_UPDATE_LATENCY_TIMESTAMP,
    COMMAND_SET_ASR_AEC_MODE,
    COMMAND_GET_ASR_AEC_MODE,
    COMMAND_SET_ASR_NOISE_SUPPRESSION_MODE,
    COMMAND_SET_OFFLOAD_MODE,
    COMMAND_UNSET_OFFLOAD_MODE,
    COMMAND_CHECK_HIBERNATE_STATE,
    COMMAND_GET_ASR_NOISE_SUPPRESSION_MODE,
    COMMAND_SET_ASR_WHISPER_DETECTION_MODE,
    COMMAND_GET_ASR_WHISPER_DETECTION_MODE,
    COMMAND_SET_ASR_VOICE_CONTROL_MODE,
    COMMAND_SET_ASR_VOICE_MUTE_MODE,
    COMMAND_IS_WHISPERING,
    COMMAND_GET_EFFECT_OFFLOAD_ENABLED,
    COMMAND_GET_AUDIO_EFFECT_PROPERTY,
    COMMAND_SET_AUDIO_EFFECT_PROPERTY,
    COMMAND_SUSPEND_RENDER_SINK,
    COMMAND_RESTORE_RENDER_SINK,
    COMMAND_LOAD_HDI_EFFECT_MODEL,
    COMMAND_UPDATE_EFFECT_BT_OFFLOAD_SUPPORTED,
    COMMAND_SET_SINK_MUTE_FOR_SWITCH_DEVICE,
    COMMAND_SET_ROTATION_TO_EFFECT,
    COMMAND_UPDATE_SESSION_CONNECTION_STATE,
    COMMAND_SET_NON_INTERRUPT_MUTE,
    COMMAND_RESTORE_SESSION,
    COMMAND_CREATE_IPC_OFFLINE_STREAM,
    COMMAND_GET_OFFLINE_AUDIO_EFFECT_CHAINS,
    COMMAND_GET_STANDBY_STATUS,
    COMMAND_GENERATE_SESSION_ID,
    COMMAND_GET_ALL_SINK_INPUTS,
    COMMAND_NOTIFY_ACCOUNTS_CHANGED,
    COMMAND_NOTIFY_AUDIO_POLICY_READY,
    COMMAND_SET_INNER_CAP_LIMIT,
    COMMAND_LOAD_HDI_ADAPTER,
    COMMAND_UNLOAD_HDI_ADAPTER,
    COMMAND_CHECK_CAPTURE_LIMIT,
    COMMAND_RELEASE_CAPTURE_LIMIT,
    COMMAND_CREATE_HDI_SINK_PORT,
    COMMAND_CREATE_SINK_PORT,
    COMMAND_CREATE_HDI_SOURCE_PORT,
    COMMAND_CREATE_SOURCE_PORT,
    COMMAND_REGISTER_V_A_DEVICE_CONTROLLER,
    COMMAND_UNREGISTER_V_A_DEVICE_CONTROLLER,
    COMMAND_DESTROY_HDI_PORT,
    COMMAND_SET_DEVICE_CONNECTED_FLAG,
    COMMAND_SET_DM_DEVICE_TYPE,
    COMMAND_REGISTER_DATA_TRANSFER_MONITOR_PARAM,
    COMMAND_UNREGISTER_DATA_TRANSFER_MONITOR_PARAM,
    COMMAND_REGISTER_DATA_TRANSFER_CALLBACK,
    COMMAND_NOTIFY_SETTINGS_DATA_READY,
    COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED,
    COMMAND_SET_LATEST_MUTE_STATE,
    COMMAND_FORCE_STOP_AUDIO_STREAM,
    COMMAND_CREATE_AUDIO_WORKGROUP,
    COMMAND_RELEASE_AUDIO_WORKGROUP,
    COMMAND_ADD_THREAD_TO_GROUP,
    COMMAND_REMOVE_THREAD_FROM_GROUP,
    COMMAND_START_GROUP,
    COMMAND_STOP_GROUP,
    COMMAND_SET_BT_HDI_INVALID_STATE,
    COMMAND_SET_KARAOKE_PARAMETERS,
    COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED,
    COMMAND_IMPROVE_AUDIO_WORKGROUP_PRIO,
    COMMAND_RESTORE_AUDIO_WORKGROUP_PRIO,
    COMMAND_SET_RENDER_WHITELIST,
    COMMAND_GET_VOLUME_BY_SESSION_ID,
    COMMAND_ADD_CAPTURE_INJECTOR,
    COMMAND_REMOVE_CAPTURE_INJECTOR,
    COMMAND_REGISTER_CALLBACK_HANDLE,
    COMMAND_GET_CURRENT_OUTPUT_PIPE_CHANGE_INFOS,
    COMMAND_GET_CURRENT_INPUT_PIPE_CHANGE_INFOS,
    COMMAND_SET_CALLBACK_HANDLE_ENABLE,
    COMMAND_RELEASE_ACTIVE_DEVICE_ROUTE,
    COMMAND_SET_AUXILIARY_SINK_ENABLE,
    COMMAND_REPORT_PLAYBACK_CAPTURE_USER_CHOICE,
    COMMAND_REPORT_WAKEUP_EVENT,
    COMMAND_SET_ANCO_RECORDING_CONFIG_CHANGED,
    COMMAND_SET_FOREGROUND_LIST = 1000,
    COMMAND_GET_VOLUME_DATA_COUNT,
    COMMAND_GET_PRIVACY_TYPE_AUDIO_SERVER,
    COMMAND_REGIST_ADAPTER_MANAGER_CALLBACK,
    COMMAND_UN_REGIST_ADAPTER_MANAGER_CALLBACK,
    COMMAND_GET_REMOTE_AUDIO_PARAMETER,
    COMMAND_REQUEST_USER_PRIVACY_AUTHORITY,
    COMMAND_SET_AUDIO_SCENE_FOR_PIPE,
    COMMAND_CREATE_CALL_TRANSFER_PROXY,
    COMMAND_NOTIFY_SENSITIVE_RECORD_PERMIT,
};

class IStandardAudioService : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardAudioService");

    virtual ErrCode GetAudioParameter(
        const std::string& key,
        std::string& value) = 0;

    virtual ErrCode SetAudioParameter(
        const std::string& key,
        const std::string& value) = 0;

    virtual ErrCode GetExtraParameters(
        const std::string& mainKey,
        const std::vector<std::string>& subKyes,
        std::vector<StringPair>& parameters) = 0;

    virtual ErrCode SetExtraParameters(
        const std::string& key,
        const std::vector<StringPair>& kvpairs) = 0;

    virtual ErrCode SetMicrophoneMute(
        bool isMute) = 0;

    virtual ErrCode SetAudioScene(
        int32_t audioScene,
        int32_t a2dpOffloadFlag,
        bool scoExcludeFlag,
        int32_t phoneCallSceneType) = 0;

    virtual ErrCode UpdateActiveDevicesRoute(
        const std::vector<IntPair>& activeDevices,
        int32_t a2dpOffloadFlag,
        uint32_t pipeId,
        const std::string& networkId) = 0;

    virtual ErrCode UpdateDualToneState(
        bool enable,
        int32_t sessionId,
        const std::string& dupSinkName) = 0;

    virtual ErrCode SetParameterCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode GetAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        std::string& value) = 0;

    virtual ErrCode SetAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        const std::string& value) = 0;

    virtual ErrCode NotifyDeviceInfo(
        const std::string& networkId,
        bool connected) = 0;

    virtual ErrCode NotifyTaskIdProxy(
        const std::string& taskId,
        bool connected) = 0;

    virtual ErrCode CheckRemoteDeviceState(
        const std::string& networkId,
        int32_t deviceRole,
        bool isStartDevice) = 0;

    virtual ErrCode SetVoiceVolume(
        float volume) = 0;

    virtual ErrCode SetAudioMonoState(
        bool audioMono) = 0;

    virtual ErrCode SetAudioBalanceValue(
        float audioBalance) = 0;

    virtual ErrCode CreateAudioProcess(
        const AudioProcessConfig& config,
        int32_t& errorCode,
        const AudioPlaybackCaptureConfig& filterConfig,
        sptr<IRemoteObject>& client) = 0;

    virtual ErrCode LoadAudioEffectLibraries(
        const std::vector<Library>& libraries,
        const std::vector<Effect>& effects,
        std::vector<Effect>& successEffects,
        bool& hasEffectsLoaded) = 0;

    virtual ErrCode CreateEffectChainManager(
        const std::vector<EffectChain>& effectChains,
        const EffectChainManagerParam& effectParam,
        const EffectChainManagerParam& enhanceParam) = 0;

    virtual ErrCode SetOutputDeviceSink(
        int32_t device,
        const std::string& sinkName) = 0;

    virtual ErrCode SetActiveOutputDevice(
        int32_t deviceType) = 0;

    virtual ErrCode CreatePlaybackCapturerManager(
        bool& isSuccess) = 0;

    virtual ErrCode RegiestPolicyProvider(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode RegistCoreServiceProvider(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode SetWakeupSourceCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UpdateSpatializationState(
        const AudioSpatializationState& spatializationState) = 0;

    virtual ErrCode UpdateSpatialDeviceType(
        int32_t spatialDeviceType) = 0;

    virtual ErrCode OffloadSetVolume(
        float volume,
        uint32_t renderId) = 0;

    virtual ErrCode NotifyStreamVolumeChanged(
        int32_t streamType,
        float volume) = 0;

    virtual ErrCode SetSpatializationSceneType(
        int32_t spatializationSceneType) = 0;

    virtual ErrCode GetMaxAmplitude(
        bool isOutputDevice,
        const std::string& deviceClass,
        int32_t sourceType,
        float& maxAmplitude) = 0;

    virtual ErrCode GetInputMaxAmplitude(
        const std::string& sourceName,
        float& maxAmplitude) = 0;

    virtual ErrCode ResetRouteForDisconnect(
        int32_t type) = 0;

    virtual ErrCode GetEffectLatency(
        const std::string& sessionId,
        uint32_t& latency) = 0;

    virtual ErrCode UpdateLatencyTimestamp(
        const std::string& timestamp,
        bool isRenderer) = 0;

    virtual ErrCode SetAsrAecMode(
        int32_t asrAecMode) = 0;

    virtual ErrCode GetAsrAecMode(
        int32_t& asrAecMode) = 0;

    virtual ErrCode SetAsrNoiseSuppressionMode(
        int32_t asrNoiseSuppressionMode) = 0;

    virtual ErrCode SetOffloadMode(
        uint32_t sessionId,
        int32_t state,
        bool isAppBack) = 0;

    virtual ErrCode UnsetOffloadMode(
        uint32_t sessionId) = 0;

    virtual ErrCode CheckHibernateState(
        bool onHibernate) = 0;

    virtual ErrCode GetAsrNoiseSuppressionMode(
        int32_t& asrNoiseSuppressionMode) = 0;

    virtual ErrCode SetAsrWhisperDetectionMode(
        int32_t asrWhisperDetectionMode) = 0;

    virtual ErrCode GetAsrWhisperDetectionMode(
        int32_t& asrWhisperDetectionMode) = 0;

    virtual ErrCode SetAsrVoiceControlMode(
        int32_t asrVoiceControlMode,
        bool on) = 0;

    virtual ErrCode SetAsrVoiceMuteMode(
        int32_t asrVoiceMuteMode,
        bool on) = 0;

    virtual ErrCode IsWhispering(
        int32_t& whisperRes) = 0;

    virtual ErrCode GetEffectOffloadEnabled(
        bool& isEffectOffloadEnabled) = 0;

    virtual ErrCode GetAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray,
        int32_t deviceType) = 0;

    virtual ErrCode SetAudioEffectProperty(
        const AudioEffectPropertyArray& propertyArray,
        int32_t deviceType) = 0;

    virtual ErrCode SuspendRenderSink(
        const std::string& sinkName) = 0;

    virtual ErrCode RestoreRenderSink(
        const std::string& sinkName) = 0;

    virtual ErrCode LoadHdiEffectModel() = 0;

    virtual ErrCode UpdateEffectBtOffloadSupported(
        bool isSupported) = 0;

    virtual ErrCode SetSinkMuteForSwitchDevice(
        const std::string& deviceClass,
        int32_t durationUs,
        bool mute,
        const std::string& networkId) = 0;

    virtual ErrCode SetRotationToEffect(
        uint32_t rotate) = 0;

    virtual ErrCode UpdateSessionConnectionState(
        int32_t sessionID,
        int32_t state) = 0;

    virtual ErrCode SetNonInterruptMute(
        uint32_t sessionId,
        bool muteFlag) = 0;

    virtual ErrCode RestoreSession(
        uint32_t sessionID,
        const RestoreInfoIpc& restoreInfoIpc) = 0;

    virtual ErrCode CreateIpcOfflineStream(
        int32_t& errorCode,
        sptr<IRemoteObject>& client) = 0;

    virtual ErrCode GetOfflineAudioEffectChains(
        std::vector<std::string>& effectChains) = 0;

    virtual ErrCode GetStandbyStatus(
        uint32_t sessionId,
        bool& isStandby,
        int64_t& enterStandbyTime) = 0;

    virtual ErrCode GenerateSessionId(
        uint32_t& sessionId) = 0;

    virtual ErrCode GetAllSinkInputs(
        std::vector<SinkInput>& sinkInputs) = 0;

    virtual ErrCode NotifyAccountsChanged() = 0;

    virtual ErrCode NotifyAudioPolicyReady() = 0;

    virtual ErrCode SetInnerCapLimit(
        uint32_t innerCapLimit) = 0;

    virtual ErrCode LoadHdiAdapter(
        uint32_t devMgrType,
        const std::string& adapterName) = 0;

    virtual ErrCode UnloadHdiAdapter(
        uint32_t devMgrType,
        const std::string& adapterName,
        bool force) = 0;

    virtual ErrCode CheckCaptureLimit(
        const AudioPlaybackCaptureConfig& config,
        int32_t& innerCapId) = 0;

    virtual ErrCode ReleaseCaptureLimit(
        int32_t innerCapId) = 0;

    virtual ErrCode CreateHdiSinkPort(
        const std::string& deviceClass,
        const std::string& idInfo,
        const IAudioSinkAttr& attr,
        uint32_t& renderId) = 0;

    virtual ErrCode CreateSinkPort(
        uint32_t idBase,
        uint32_t idType,
        const std::string& idInfo,
        const IAudioSinkAttr& attr,
        uint32_t& renderId) = 0;

    virtual ErrCode CreateHdiSourcePort(
        const std::string& deviceClass,
        const std::string& idInfo,
        const IAudioSourceAttr& attr,
        uint32_t& captureId) = 0;

    virtual ErrCode CreateSourcePort(
        uint32_t idBase,
        uint32_t idType,
        const std::string& idInfo,
        const IAudioSourceAttr& attr,
        uint32_t& captureId) = 0;

    virtual ErrCode RegisterVADeviceController(
        const std::string& macAddress,
        const sptr<IRemoteObject>& controller) = 0;

    virtual ErrCode UnregisterVADeviceController(
        const std::string& macAddress) = 0;

    virtual ErrCode DestroyHdiPort(
        uint32_t id) = 0;

    virtual ErrCode SetDeviceConnectedFlag(
        bool flag) = 0;

    virtual ErrCode SetDmDeviceType(
        uint16_t dmDeviceType,
        int32_t deviceType) = 0;

    virtual ErrCode RegisterDataTransferMonitorParam(
        int32_t callbackId,
        const DataTransferMonitorParam& param) = 0;

    virtual ErrCode UnregisterDataTransferMonitorParam(
        int32_t callbackId) = 0;

    virtual ErrCode RegisterDataTransferCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode NotifySettingsDataReady() = 0;

    virtual ErrCode IsAcousticEchoCancelerSupported(
        int32_t sourceType,
        bool& isSupported) = 0;

    virtual ErrCode SetLatestMuteState(
        uint32_t sessionId,
        bool muteFlag) = 0;

    virtual ErrCode ForceStopAudioStream(
        int32_t audioType) = 0;

    virtual ErrCode CreateAudioWorkgroup(
        const sptr<IRemoteObject>& object,
        int32_t& workgroupId) = 0;

    virtual ErrCode ReleaseAudioWorkgroup(
        int32_t workgroupId) = 0;

    virtual ErrCode AddThreadToGroup(
        int32_t workgroupId,
        int32_t tokenId) = 0;

    virtual ErrCode RemoveThreadFromGroup(
        int32_t workgroupId,
        int32_t tokenId) = 0;

    virtual ErrCode StartGroup(
        int32_t workgroupId,
        uint64_t startTime,
        uint64_t deadlineTime) = 0;

    virtual ErrCode StopGroup(
        int32_t workgroupId) = 0;

    virtual ErrCode SetBtHdiInvalidState() = 0;

    virtual ErrCode SetKaraokeParameters(
        int32_t deviceType,
        int32_t paramType,
        int32_t value,
        bool& ret) = 0;

    virtual ErrCode IsAudioLoopbackSupported(
        int32_t mode,
        int32_t deviceType,
        bool& ret) = 0;

    virtual ErrCode ImproveAudioWorkgroupPrio(
        const std::unordered_map<int32_t, bool>& threads) = 0;

    virtual ErrCode RestoreAudioWorkgroupPrio(
        const std::unordered_map<int32_t, int32_t>& threads) = 0;

    virtual ErrCode SetRenderWhitelist(
        const std::vector<std::string>& list) = 0;

    virtual ErrCode GetVolumeBySessionId(
        uint32_t sessionId,
        float& volume) = 0;

    virtual ErrCode AddCaptureInjector(
        uint32_t sinkPortidx,
        std::string& rate,
        std::string& format,
        std::string& channels,
        std::string& bufferSize) = 0;

    virtual ErrCode RemoveCaptureInjector(
        uint32_t sinkPortidx) = 0;

    virtual ErrCode RegisterCallbackHandle(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode GetCurrentOutputPipeChangeInfos(
        std::vector<std::shared_ptr<AudioOutputPipeInfo>>& pipeChangeInfos) = 0;

    virtual ErrCode GetCurrentInputPipeChangeInfos(
        std::vector<std::shared_ptr<AudioInputPipeInfo>>& pipeChangeInfos) = 0;

    virtual ErrCode SetCallbackHandleEnable(
        uint32_t callbackId,
        bool enable) = 0;

    virtual ErrCode ReleaseActiveDeviceRoute(
        int32_t deviceType,
        int32_t deviceFlag,
        const std::string& networkId) = 0;

    virtual ErrCode SetAuxiliarySinkEnable(
        bool isEnabled) = 0;

    virtual ErrCode ReportPlaybackCaptureUserChoice(
        uint32_t sessionId,
        bool choice) = 0;

    virtual ErrCode ReportWakeupEvent(
        const AudioWakeupTrackInfo& audioWakeupTrackInfo) = 0;

    virtual ErrCode SetAncoRecordingConfigChanged(
        const std::vector<std::string>& bundleNameList) = 0;

    virtual ErrCode SetForegroundList(
        const std::vector<std::string>& list) = 0;

    virtual ErrCode GetVolumeDataCount(
        const std::string& sinkName,
        int64_t& ret) = 0;

    virtual ErrCode GetPrivacyTypeAudioServer(
        uint32_t sessionId,
        int32_t& privacyType,
        int32_t& ret) = 0;

    virtual ErrCode RegistAdapterManagerCallback(
        const sptr<IRemoteObject>& object,
        const std::string& networkId) = 0;

    virtual ErrCode UnRegistAdapterManagerCallback(
        const std::string& networkId) = 0;

    virtual ErrCode GetRemoteAudioParameter(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        std::string& value) = 0;

    virtual ErrCode RequestUserPrivacyAuthority(
        uint32_t sessionId) = 0;

    virtual ErrCode SetAudioSceneForPipe(
        uint32_t pipeId,
        int32_t audioScene,
        bool scoExcludeFlag) = 0;

    virtual ErrCode CreateCallTransferProxy() = 0;

    virtual ErrCode NotifySensitiveRecordPermit(
        uint32_t sessionId,
        bool isPermitted) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVICE_H

