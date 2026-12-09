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

#include "standard_audio_service_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

int32_t StandardAudioServiceStub::OnRemoteRequest(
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
    switch (static_cast<IStandardAudioServiceIpcCode>(code)) {
        case IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string value;
            ErrCode errCode = GetAudioParameter(key, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(value))) {
                    HiLog::Error(LABEL, "Write [value] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string value = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetAudioParameter(key, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_EXTRA_PARAMETERS: {
            std::string mainKey = Str16ToStr8(data.ReadString16());
            std::vector<std::string> subKyes;
            int32_t subKyesSize = data.ReadInt32();
            if (subKyesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < subKyesSize; ++i1) {
                std::string value1 = Str16ToStr8(data.ReadString16());
                subKyes.push_back(value1);
            }
            std::vector<StringPair> parameters;
            ErrCode errCode = GetExtraParameters(mainKey, subKyes, parameters);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (parameters.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(parameters.size());
                for (auto it2 = parameters.begin(); it2 != parameters.end(); ++it2) {
                    if (StringPairBlockMarshalling(reply, (*it2)) != ERR_NONE) {
                        HiLog::Error(LABEL, "Write [(*it2)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_EXTRA_PARAMETERS: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::vector<StringPair> kvpairs;
            int32_t kvpairsSize = data.ReadInt32();
            if (kvpairsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < kvpairsSize; ++i3) {
                StringPair value3;
                if (StringPairBlockUnmarshalling(data, value3) != ERR_NONE) {
                    HiLog::Error(LABEL, "Read [value3] failed!");
                    return ERR_INVALID_DATA;
                }
                kvpairs.push_back(value3);
            }
            ErrCode errCode = SetExtraParameters(key, kvpairs);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_MICROPHONE_MUTE: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMicrophoneMute(isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE: {
            int32_t audioScene = data.ReadInt32();
            int32_t a2dpOffloadFlag = data.ReadInt32();
            bool scoExcludeFlag = data.ReadInt32() == 1 ? true : false;
            int32_t phoneCallSceneType = data.ReadInt32();
            ErrCode errCode = SetAudioScene(audioScene, a2dpOffloadFlag, scoExcludeFlag, phoneCallSceneType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_ACTIVE_DEVICES_ROUTE: {
            std::vector<IntPair> activeDevices;
            int32_t activeDevicesSize = data.ReadInt32();
            if (activeDevicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i4 = 0; i4 < activeDevicesSize; ++i4) {
                IntPair value4;
                if (IntPairBlockUnmarshalling(data, value4) != ERR_NONE) {
                    HiLog::Error(LABEL, "Read [value4] failed!");
                    return ERR_INVALID_DATA;
                }
                activeDevices.push_back(value4);
            }
            int32_t a2dpOffloadFlag = data.ReadInt32();
            uint32_t pipeId = data.ReadUint32();
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = UpdateActiveDevicesRoute(activeDevices, a2dpOffloadFlag, pipeId, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_DUAL_TONE_STATE: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            int32_t sessionId = data.ReadInt32();
            std::string dupSinkName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = UpdateDualToneState(enable, sessionId, dupSinkName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_PARAMETER_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetParameterCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_OUT_STRING: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t key = data.ReadInt32();
            std::string condition = Str16ToStr8(data.ReadString16());
            std::string value;
            ErrCode errCode = GetAudioParameter(networkId, key, condition, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(value))) {
                    HiLog::Error(LABEL, "Write [value] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_IN_STRING: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t key = data.ReadInt32();
            std::string condition = Str16ToStr8(data.ReadString16());
            std::string value = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetAudioParameter(networkId, key, condition, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_DEVICE_INFO: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            bool connected = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifyDeviceInfo(networkId, connected);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_TASK_ID_PROXY: {
            std::string taskId = Str16ToStr8(data.ReadString16());
            bool connected = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifyTaskIdProxy(taskId, connected);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CHECK_REMOTE_DEVICE_STATE: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t deviceRole = data.ReadInt32();
            bool isStartDevice = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = CheckRemoteDeviceState(networkId, deviceRole, isStartDevice);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_VOICE_VOLUME: {
            float volume = data.ReadFloat();
            ErrCode errCode = SetVoiceVolume(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_MONO_STATE: {
            bool audioMono = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAudioMonoState(audioMono);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_BALANCE_VALUE: {
            float audioBalance = data.ReadFloat();
            ErrCode errCode = SetAudioBalanceValue(audioBalance);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_PROCESS: {
            std::unique_ptr<AudioProcessConfig> config(data.ReadParcelable<AudioProcessConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [AudioProcessConfig] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t errorCode;
            std::unique_ptr<AudioPlaybackCaptureConfig> filterConfig(data.ReadParcelable<AudioPlaybackCaptureConfig>());
            if (!filterConfig) {
                HiLog::Error(LABEL, "Read [AudioPlaybackCaptureConfig] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> client;
            ErrCode errCode = CreateAudioProcess(*config, errorCode, *filterConfig, client);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(errorCode)) {
                    HiLog::Error(LABEL, "Write [errorCode] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(client)) {
                    HiLog::Error(LABEL, "Write [client] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_LOAD_AUDIO_EFFECT_LIBRARIES: {
            std::vector<Library> libraries;
            int32_t librariesSize = data.ReadInt32();
            if (librariesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i5 = 0; i5 < librariesSize; ++i5) {
                std::unique_ptr<Library> value5(data.ReadParcelable<Library>());
                if (!value5) {
                    HiLog::Error(LABEL, "Read [Library] failed!");
                    return ERR_INVALID_DATA;
                }

                libraries.push_back(*value5);
            }
            std::vector<Effect> effects;
            int32_t effectsSize = data.ReadInt32();
            if (effectsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i6 = 0; i6 < effectsSize; ++i6) {
                std::unique_ptr<Effect> value6(data.ReadParcelable<Effect>());
                if (!value6) {
                    HiLog::Error(LABEL, "Read [Effect] failed!");
                    return ERR_INVALID_DATA;
                }

                effects.push_back(*value6);
            }
            std::vector<Effect> successEffects;
            bool hasEffectsLoaded;
            ErrCode errCode = LoadAudioEffectLibraries(libraries, effects, successEffects, hasEffectsLoaded);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (successEffects.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(successEffects.size());
                for (auto it7 = successEffects.begin(); it7 != successEffects.end(); ++it7) {
                    if (!reply.WriteParcelable(&(*it7))) {
                        HiLog::Error(LABEL, "Write [(*it7)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(hasEffectsLoaded ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [hasEffectsLoaded] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_EFFECT_CHAIN_MANAGER: {
            std::vector<EffectChain> effectChains;
            int32_t effectChainsSize = data.ReadInt32();
            if (effectChainsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i8 = 0; i8 < effectChainsSize; ++i8) {
                std::unique_ptr<EffectChain> value8(data.ReadParcelable<EffectChain>());
                if (!value8) {
                    HiLog::Error(LABEL, "Read [EffectChain] failed!");
                    return ERR_INVALID_DATA;
                }

                effectChains.push_back(*value8);
            }
            std::unique_ptr<EffectChainManagerParam> effectParam(data.ReadParcelable<EffectChainManagerParam>());
            if (!effectParam) {
                HiLog::Error(LABEL, "Read [EffectChainManagerParam] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<EffectChainManagerParam> enhanceParam(data.ReadParcelable<EffectChainManagerParam>());
            if (!enhanceParam) {
                HiLog::Error(LABEL, "Read [EffectChainManagerParam] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = CreateEffectChainManager(effectChains, *effectParam, *enhanceParam);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_OUTPUT_DEVICE_SINK: {
            int32_t device = data.ReadInt32();
            std::string sinkName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetOutputDeviceSink(device, sinkName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ACTIVE_OUTPUT_DEVICE: {
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetActiveOutputDevice(deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_PLAYBACK_CAPTURER_MANAGER: {
            bool isSuccess;
            ErrCode errCode = CreatePlaybackCapturerManager(isSuccess);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSuccess ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isSuccess] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGIEST_POLICY_PROVIDER: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegiestPolicyProvider(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGIST_CORE_SERVICE_PROVIDER: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegistCoreServiceProvider(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_WAKEUP_SOURCE_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetWakeupSourceCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIALIZATION_STATE: {
            std::unique_ptr<AudioSpatializationState> spatializationState(data.ReadParcelable<AudioSpatializationState>());
            if (!spatializationState) {
                HiLog::Error(LABEL, "Read [AudioSpatializationState] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateSpatializationState(*spatializationState);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_TYPE: {
            int32_t spatialDeviceType = data.ReadInt32();
            ErrCode errCode = UpdateSpatialDeviceType(spatialDeviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_OFFLOAD_SET_VOLUME: {
            float volume = data.ReadFloat();
            uint32_t renderId = data.ReadUint32();
            ErrCode errCode = OffloadSetVolume(volume, renderId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_STREAM_VOLUME_CHANGED: {
            int32_t streamType = data.ReadInt32();
            float volume = data.ReadFloat();
            ErrCode errCode = NotifyStreamVolumeChanged(streamType, volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE: {
            int32_t spatializationSceneType = data.ReadInt32();
            ErrCode errCode = SetSpatializationSceneType(spatializationSceneType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_MAX_AMPLITUDE: {
            bool isOutputDevice = data.ReadInt32() == 1 ? true : false;
            std::string deviceClass = Str16ToStr8(data.ReadString16());
            int32_t sourceType = data.ReadInt32();
            float maxAmplitude;
            ErrCode errCode = GetMaxAmplitude(isOutputDevice, deviceClass, sourceType, maxAmplitude);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(maxAmplitude)) {
                    HiLog::Error(LABEL, "Write [maxAmplitude] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_INPUT_MAX_AMPLITUDE: {
            std::string sourceName = Str16ToStr8(data.ReadString16());
            float maxAmplitude;
            ErrCode errCode = GetInputMaxAmplitude(sourceName, maxAmplitude);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(maxAmplitude)) {
                    HiLog::Error(LABEL, "Write [maxAmplitude] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RESET_ROUTE_FOR_DISCONNECT: {
            int32_t type = data.ReadInt32();
            ErrCode errCode = ResetRouteForDisconnect(type);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_LATENCY: {
            std::string sessionId = Str16ToStr8(data.ReadString16());
            uint32_t latency;
            ErrCode errCode = GetEffectLatency(sessionId, latency);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(latency)) {
                    HiLog::Error(LABEL, "Write [latency] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_LATENCY_TIMESTAMP: {
            std::string timestamp = Str16ToStr8(data.ReadString16());
            bool isRenderer = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = UpdateLatencyTimestamp(timestamp, isRenderer);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ASR_AEC_MODE: {
            int32_t asrAecMode = data.ReadInt32();
            ErrCode errCode = SetAsrAecMode(asrAecMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_ASR_AEC_MODE: {
            int32_t asrAecMode;
            ErrCode errCode = GetAsrAecMode(asrAecMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(asrAecMode)) {
                    HiLog::Error(LABEL, "Write [asrAecMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ASR_NOISE_SUPPRESSION_MODE: {
            int32_t asrNoiseSuppressionMode = data.ReadInt32();
            ErrCode errCode = SetAsrNoiseSuppressionMode(asrNoiseSuppressionMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_OFFLOAD_MODE: {
            uint32_t sessionId = data.ReadUint32();
            int32_t state = data.ReadInt32();
            bool isAppBack = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetOffloadMode(sessionId, state, isAppBack);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UNSET_OFFLOAD_MODE: {
            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = UnsetOffloadMode(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CHECK_HIBERNATE_STATE: {
            bool onHibernate = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = CheckHibernateState(onHibernate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_ASR_NOISE_SUPPRESSION_MODE: {
            int32_t asrNoiseSuppressionMode;
            ErrCode errCode = GetAsrNoiseSuppressionMode(asrNoiseSuppressionMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(asrNoiseSuppressionMode)) {
                    HiLog::Error(LABEL, "Write [asrNoiseSuppressionMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ASR_WHISPER_DETECTION_MODE: {
            int32_t asrWhisperDetectionMode = data.ReadInt32();
            ErrCode errCode = SetAsrWhisperDetectionMode(asrWhisperDetectionMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_ASR_WHISPER_DETECTION_MODE: {
            int32_t asrWhisperDetectionMode;
            ErrCode errCode = GetAsrWhisperDetectionMode(asrWhisperDetectionMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(asrWhisperDetectionMode)) {
                    HiLog::Error(LABEL, "Write [asrWhisperDetectionMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_CONTROL_MODE: {
            int32_t asrVoiceControlMode = data.ReadInt32();
            bool on = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAsrVoiceControlMode(asrVoiceControlMode, on);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_MUTE_MODE: {
            int32_t asrVoiceMuteMode = data.ReadInt32();
            bool on = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAsrVoiceMuteMode(asrVoiceMuteMode, on);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_IS_WHISPERING: {
            int32_t whisperRes;
            ErrCode errCode = IsWhispering(whisperRes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(whisperRes)) {
                    HiLog::Error(LABEL, "Write [whisperRes] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_OFFLOAD_ENABLED: {
            bool isEffectOffloadEnabled;
            ErrCode errCode = GetEffectOffloadEnabled(isEffectOffloadEnabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isEffectOffloadEnabled ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isEffectOffloadEnabled] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY: {
            AudioEffectPropertyArray propertyArray;
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = GetAudioEffectProperty(propertyArray, deviceType);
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
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY: {
            std::unique_ptr<AudioEffectPropertyArray> propertyArray(data.ReadParcelable<AudioEffectPropertyArray>());
            if (!propertyArray) {
                HiLog::Error(LABEL, "Read [AudioEffectPropertyArray] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetAudioEffectProperty(*propertyArray, deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SUSPEND_RENDER_SINK: {
            std::string sinkName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SuspendRenderSink(sinkName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RESTORE_RENDER_SINK: {
            std::string sinkName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = RestoreRenderSink(sinkName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_EFFECT_MODEL: {
            ErrCode errCode = LoadHdiEffectModel();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_EFFECT_BT_OFFLOAD_SUPPORTED: {
            bool isSupported = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = UpdateEffectBtOffloadSupported(isSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_SINK_MUTE_FOR_SWITCH_DEVICE: {
            std::string deviceClass = Str16ToStr8(data.ReadString16());
            int32_t durationUs = data.ReadInt32();
            bool mute = data.ReadInt32() == 1 ? true : false;
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetSinkMuteForSwitchDevice(deviceClass, durationUs, mute, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ROTATION_TO_EFFECT: {
            uint32_t rotate = data.ReadUint32();
            ErrCode errCode = SetRotationToEffect(rotate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UPDATE_SESSION_CONNECTION_STATE: {
            int32_t sessionID = data.ReadInt32();
            int32_t state = data.ReadInt32();
            ErrCode errCode = UpdateSessionConnectionState(sessionID, state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_NON_INTERRUPT_MUTE: {
            uint32_t sessionId = data.ReadUint32();
            bool muteFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetNonInterruptMute(sessionId, muteFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RESTORE_SESSION: {
            uint32_t sessionID = data.ReadUint32();
            std::unique_ptr<RestoreInfoIpc> restoreInfoIpc(data.ReadParcelable<RestoreInfoIpc>());
            if (!restoreInfoIpc) {
                HiLog::Error(LABEL, "Read [RestoreInfoIpc] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RestoreSession(sessionID, *restoreInfoIpc);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_IPC_OFFLINE_STREAM: {
            int32_t errorCode;
            sptr<IRemoteObject> client;
            ErrCode errCode = CreateIpcOfflineStream(errorCode, client);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(errorCode)) {
                    HiLog::Error(LABEL, "Write [errorCode] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(client)) {
                    HiLog::Error(LABEL, "Write [client] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_OFFLINE_AUDIO_EFFECT_CHAINS: {
            std::vector<std::string> effectChains;
            ErrCode errCode = GetOfflineAudioEffectChains(effectChains);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (effectChains.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(effectChains.size());
                for (auto it9 = effectChains.begin(); it9 != effectChains.end(); ++it9) {
                    if (!reply.WriteString16(Str8ToStr16((*it9)))) {
                        HiLog::Error(LABEL, "Write [(*it9)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_STANDBY_STATUS: {
            uint32_t sessionId = data.ReadUint32();
            bool isStandby;
            int64_t enterStandbyTime;
            ErrCode errCode = GetStandbyStatus(sessionId, isStandby, enterStandbyTime);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isStandby ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isStandby] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt64(enterStandbyTime)) {
                    HiLog::Error(LABEL, "Write [enterStandbyTime] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GENERATE_SESSION_ID: {
            uint32_t sessionId;
            ErrCode errCode = GenerateSessionId(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(sessionId)) {
                    HiLog::Error(LABEL, "Write [sessionId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_ALL_SINK_INPUTS: {
            std::vector<SinkInput> sinkInputs;
            ErrCode errCode = GetAllSinkInputs(sinkInputs);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (sinkInputs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(sinkInputs.size());
                for (auto it10 = sinkInputs.begin(); it10 != sinkInputs.end(); ++it10) {
                    if (!reply.WriteParcelable(&(*it10))) {
                        HiLog::Error(LABEL, "Write [(*it10)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_ACCOUNTS_CHANGED: {
            ErrCode errCode = NotifyAccountsChanged();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_AUDIO_POLICY_READY: {
            ErrCode errCode = NotifyAudioPolicyReady();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_INNER_CAP_LIMIT: {
            uint32_t innerCapLimit = data.ReadUint32();
            ErrCode errCode = SetInnerCapLimit(innerCapLimit);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_ADAPTER: {
            uint32_t devMgrType = data.ReadUint32();
            std::string adapterName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = LoadHdiAdapter(devMgrType, adapterName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UNLOAD_HDI_ADAPTER: {
            uint32_t devMgrType = data.ReadUint32();
            std::string adapterName = Str16ToStr8(data.ReadString16());
            bool force = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = UnloadHdiAdapter(devMgrType, adapterName, force);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CHECK_CAPTURE_LIMIT: {
            std::unique_ptr<AudioPlaybackCaptureConfig> config(data.ReadParcelable<AudioPlaybackCaptureConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [AudioPlaybackCaptureConfig] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t innerCapId;
            ErrCode errCode = CheckCaptureLimit(*config, innerCapId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(innerCapId)) {
                    HiLog::Error(LABEL, "Write [innerCapId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RELEASE_CAPTURE_LIMIT: {
            int32_t innerCapId = data.ReadInt32();
            ErrCode errCode = ReleaseCaptureLimit(innerCapId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SINK_PORT: {
            std::string deviceClass = Str16ToStr8(data.ReadString16());
            std::string idInfo = Str16ToStr8(data.ReadString16());
            std::unique_ptr<IAudioSinkAttr> attr(data.ReadParcelable<IAudioSinkAttr>());
            if (!attr) {
                HiLog::Error(LABEL, "Read [IAudioSinkAttr] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t renderId;
            ErrCode errCode = CreateHdiSinkPort(deviceClass, idInfo, *attr, renderId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(renderId)) {
                    HiLog::Error(LABEL, "Write [renderId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_SINK_PORT: {
            uint32_t idBase = data.ReadUint32();
            uint32_t idType = data.ReadUint32();
            std::string idInfo = Str16ToStr8(data.ReadString16());
            std::unique_ptr<IAudioSinkAttr> attr(data.ReadParcelable<IAudioSinkAttr>());
            if (!attr) {
                HiLog::Error(LABEL, "Read [IAudioSinkAttr] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t renderId;
            ErrCode errCode = CreateSinkPort(idBase, idType, idInfo, *attr, renderId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(renderId)) {
                    HiLog::Error(LABEL, "Write [renderId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SOURCE_PORT: {
            std::string deviceClass = Str16ToStr8(data.ReadString16());
            std::string idInfo = Str16ToStr8(data.ReadString16());
            std::unique_ptr<IAudioSourceAttr> attr(data.ReadParcelable<IAudioSourceAttr>());
            if (!attr) {
                HiLog::Error(LABEL, "Read [IAudioSourceAttr] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t captureId;
            ErrCode errCode = CreateHdiSourcePort(deviceClass, idInfo, *attr, captureId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(captureId)) {
                    HiLog::Error(LABEL, "Write [captureId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_SOURCE_PORT: {
            uint32_t idBase = data.ReadUint32();
            uint32_t idType = data.ReadUint32();
            std::string idInfo = Str16ToStr8(data.ReadString16());
            std::unique_ptr<IAudioSourceAttr> attr(data.ReadParcelable<IAudioSourceAttr>());
            if (!attr) {
                HiLog::Error(LABEL, "Read [IAudioSourceAttr] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t captureId;
            ErrCode errCode = CreateSourcePort(idBase, idType, idInfo, *attr, captureId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(captureId)) {
                    HiLog::Error(LABEL, "Write [captureId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGISTER_V_A_DEVICE_CONTROLLER: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            sptr<IRemoteObject> controller = data.ReadRemoteObject();
            if (!controller) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterVADeviceController(macAddress, controller);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_V_A_DEVICE_CONTROLLER: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            ErrCode errCode = UnregisterVADeviceController(macAddress);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_DESTROY_HDI_PORT: {
            uint32_t id = data.ReadUint32();
            ErrCode errCode = DestroyHdiPort(id);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_DEVICE_CONNECTED_FLAG: {
            bool flag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDeviceConnectedFlag(flag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_DM_DEVICE_TYPE: {
            uint16_t dmDeviceType = data.ReadUint16();
            int32_t deviceType = data.ReadInt32();
            ErrCode errCode = SetDmDeviceType(dmDeviceType, deviceType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_MONITOR_PARAM: {
            int32_t callbackId = data.ReadInt32();
            std::unique_ptr<DataTransferMonitorParam> param(data.ReadParcelable<DataTransferMonitorParam>());
            if (!param) {
                HiLog::Error(LABEL, "Read [DataTransferMonitorParam] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterDataTransferMonitorParam(callbackId, *param);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_DATA_TRANSFER_MONITOR_PARAM: {
            int32_t callbackId = data.ReadInt32();
            ErrCode errCode = UnregisterDataTransferMonitorParam(callbackId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterDataTransferCallback(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SETTINGS_DATA_READY: {
            ErrCode errCode = NotifySettingsDataReady();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED: {
            int32_t sourceType = data.ReadInt32();
            bool isSupported;
            ErrCode errCode = IsAcousticEchoCancelerSupported(sourceType, isSupported);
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
        case IStandardAudioServiceIpcCode::COMMAND_SET_LATEST_MUTE_STATE: {
            uint32_t sessionId = data.ReadUint32();
            bool muteFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetLatestMuteState(sessionId, muteFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM: {
            int32_t audioType = data.ReadInt32();
            ErrCode errCode = ForceStopAudioStream(audioType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_WORKGROUP: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t workgroupId;
            ErrCode errCode = CreateAudioWorkgroup(object, workgroupId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(workgroupId)) {
                    HiLog::Error(LABEL, "Write [workgroupId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RELEASE_AUDIO_WORKGROUP: {
            int32_t workgroupId = data.ReadInt32();
            ErrCode errCode = ReleaseAudioWorkgroup(workgroupId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_ADD_THREAD_TO_GROUP: {
            int32_t workgroupId = data.ReadInt32();
            int32_t tokenId = data.ReadInt32();
            ErrCode errCode = AddThreadToGroup(workgroupId, tokenId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REMOVE_THREAD_FROM_GROUP: {
            int32_t workgroupId = data.ReadInt32();
            int32_t tokenId = data.ReadInt32();
            ErrCode errCode = RemoveThreadFromGroup(workgroupId, tokenId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_START_GROUP: {
            int32_t workgroupId = data.ReadInt32();
            uint64_t startTime = data.ReadUint64();
            uint64_t deadlineTime = data.ReadUint64();
            ErrCode errCode = StartGroup(workgroupId, startTime, deadlineTime);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_STOP_GROUP: {
            int32_t workgroupId = data.ReadInt32();
            ErrCode errCode = StopGroup(workgroupId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_BT_HDI_INVALID_STATE: {
            ErrCode errCode = SetBtHdiInvalidState();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_KARAOKE_PARAMETERS: {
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
        case IStandardAudioServiceIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED: {
            int32_t mode = data.ReadInt32();
            int32_t deviceType = data.ReadInt32();
            bool ret;
            ErrCode errCode = IsAudioLoopbackSupported(mode, deviceType, ret);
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
        case IStandardAudioServiceIpcCode::COMMAND_IMPROVE_AUDIO_WORKGROUP_PRIO: {
            std::unordered_map<int32_t, bool> threads;
            int32_t threadsSize = data.ReadInt32();
            if (threadsSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
                HiLog::Error(LABEL, "The map size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i11 = 0; i11 < threadsSize; ++i11) {
                int32_t key11 = data.ReadInt32();
                bool value11 = data.ReadInt32() == 1 ? true : false;
                threads[key11] = value11;
            }
            ErrCode errCode = ImproveAudioWorkgroupPrio(threads);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RESTORE_AUDIO_WORKGROUP_PRIO: {
            std::unordered_map<int32_t, int32_t> threads;
            int32_t threadsSize = data.ReadInt32();
            if (threadsSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
                HiLog::Error(LABEL, "The map size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i12 = 0; i12 < threadsSize; ++i12) {
                int32_t key12 = data.ReadInt32();
                int32_t value12 = data.ReadInt32();
                threads[key12] = value12;
            }
            ErrCode errCode = RestoreAudioWorkgroupPrio(threads);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_RENDER_WHITELIST: {
            std::vector<std::string> list;
            int32_t listSize = data.ReadInt32();
            if (listSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i13 = 0; i13 < listSize; ++i13) {
                std::string value13 = Str16ToStr8(data.ReadString16());
                list.push_back(value13);
            }
            ErrCode errCode = SetRenderWhitelist(list);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_BY_SESSION_ID: {
            uint32_t sessionId = data.ReadUint32();
            float volume;
            ErrCode errCode = GetVolumeBySessionId(sessionId, volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(volume)) {
                    HiLog::Error(LABEL, "Write [volume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_ADD_CAPTURE_INJECTOR: {
            uint32_t sinkPortidx = data.ReadUint32();
            std::string rate;
            std::string format;
            std::string channels;
            std::string bufferSize;
            ErrCode errCode = AddCaptureInjector(sinkPortidx, rate, format, channels, bufferSize);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(rate))) {
                    HiLog::Error(LABEL, "Write [rate] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteString16(Str8ToStr16(format))) {
                    HiLog::Error(LABEL, "Write [format] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteString16(Str8ToStr16(channels))) {
                    HiLog::Error(LABEL, "Write [channels] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteString16(Str8ToStr16(bufferSize))) {
                    HiLog::Error(LABEL, "Write [bufferSize] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REMOVE_CAPTURE_INJECTOR: {
            uint32_t sinkPortidx = data.ReadUint32();
            ErrCode errCode = RemoveCaptureInjector(sinkPortidx);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGISTER_CALLBACK_HANDLE: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterCallbackHandle(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_OUTPUT_PIPE_CHANGE_INFOS: {
            std::vector<std::shared_ptr<AudioOutputPipeInfo>> pipeChangeInfos;
            ErrCode errCode = GetCurrentOutputPipeChangeInfos(pipeChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (pipeChangeInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(pipeChangeInfos.size());
                for (auto it14 = pipeChangeInfos.begin(); it14 != pipeChangeInfos.end(); ++it14) {
                    if (!reply.WriteParcelable((*it14).get())) {
                        HiLog::Error(LABEL, "Write [(*it14)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_INPUT_PIPE_CHANGE_INFOS: {
            std::vector<std::shared_ptr<AudioInputPipeInfo>> pipeChangeInfos;
            ErrCode errCode = GetCurrentInputPipeChangeInfos(pipeChangeInfos);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (pipeChangeInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(pipeChangeInfos.size());
                for (auto it15 = pipeChangeInfos.begin(); it15 != pipeChangeInfos.end(); ++it15) {
                    if (!reply.WriteParcelable((*it15).get())) {
                        HiLog::Error(LABEL, "Write [(*it15)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_CALLBACK_HANDLE_ENABLE: {
            uint32_t callbackId = data.ReadUint32();
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCallbackHandleEnable(callbackId, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_RELEASE_ACTIVE_DEVICE_ROUTE: {
            int32_t deviceType = data.ReadInt32();
            int32_t deviceFlag = data.ReadInt32();
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = ReleaseActiveDeviceRoute(deviceType, deviceFlag, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUXILIARY_SINK_ENABLE: {
            bool isEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAuxiliarySinkEnable(isEnabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REPORT_PLAYBACK_CAPTURE_USER_CHOICE: {
            uint32_t sessionId = data.ReadUint32();
            bool choice = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ReportPlaybackCaptureUserChoice(sessionId, choice);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REPORT_WAKEUP_EVENT: {
            std::unique_ptr<AudioWakeupTrackInfo> audioWakeupTrackInfo(data.ReadParcelable<AudioWakeupTrackInfo>());
            if (!audioWakeupTrackInfo) {
                HiLog::Error(LABEL, "Read [AudioWakeupTrackInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = ReportWakeupEvent(*audioWakeupTrackInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_ANCO_RECORDING_CONFIG_CHANGED: {
            std::vector<std::string> bundleNameList;
            int32_t bundleNameListSize = data.ReadInt32();
            if (bundleNameListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i16 = 0; i16 < bundleNameListSize; ++i16) {
                std::string value16 = Str16ToStr8(data.ReadString16());
                bundleNameList.push_back(value16);
            }
            ErrCode errCode = SetAncoRecordingConfigChanged(bundleNameList);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_FOREGROUND_LIST: {
            std::vector<std::string> list;
            int32_t listSize = data.ReadInt32();
            if (listSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i17 = 0; i17 < listSize; ++i17) {
                std::string value17 = Str16ToStr8(data.ReadString16());
                list.push_back(value17);
            }
            ErrCode errCode = SetForegroundList(list);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_DATA_COUNT: {
            std::string sinkName = Str16ToStr8(data.ReadString16());
            int64_t ret;
            ErrCode errCode = GetVolumeDataCount(sinkName, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt64(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_PRIVACY_TYPE_AUDIO_SERVER: {
            uint32_t sessionId = data.ReadUint32();
            int32_t privacyType;
            int32_t ret;
            ErrCode errCode = GetPrivacyTypeAudioServer(sessionId, privacyType, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(privacyType)) {
                    HiLog::Error(LABEL, "Write [privacyType] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REGIST_ADAPTER_MANAGER_CALLBACK: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = RegistAdapterManagerCallback(object, networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_UN_REGIST_ADAPTER_MANAGER_CALLBACK: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = UnRegistAdapterManagerCallback(networkId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_GET_REMOTE_AUDIO_PARAMETER: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t key = data.ReadInt32();
            std::string condition = Str16ToStr8(data.ReadString16());
            std::string value;
            ErrCode errCode = GetRemoteAudioParameter(networkId, key, condition, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(value))) {
                    HiLog::Error(LABEL, "Write [value] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_REQUEST_USER_PRIVACY_AUTHORITY: {
            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = RequestUserPrivacyAuthority(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE_FOR_PIPE: {
            uint32_t pipeId = data.ReadUint32();
            int32_t audioScene = data.ReadInt32();
            bool scoExcludeFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAudioSceneForPipe(pipeId, audioScene, scoExcludeFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_CREATE_CALL_TRANSFER_PROXY: {
            ErrCode errCode = CreateCallTransferProxy();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SENSITIVE_RECORD_PERMIT: {
            uint32_t sessionId = data.ReadUint32();
            bool isPermitted = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifySensitiveRecordPermit(sessionId, isPermitted);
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
