/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioFlingerService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioFlingerService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioFlingerService.h>
#include <android/media/BnAudioFlingerClient.h>
#include <android/media/BnAudioFlingerService.h>
#include <android/media/BnSoundDose.h>
#include <android/media/BnSoundDoseCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioFlingerService : public ::android::BnInterface<IAudioFlingerService> {
public:
  static constexpr uint32_t TRANSACTION_createTrack = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_createRecord = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_sampleRate = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_format = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_frameCount = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_latency = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_setMasterVolume = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_setMasterMute = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_masterVolume = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_masterMute = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_setMasterBalance = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_getMasterBalance = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_setPortsVolume = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_setMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_setMicMute = ::android::IBinder::FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_getMicMute = ::android::IBinder::FIRST_CALL_TRANSACTION + 15;
  static constexpr uint32_t TRANSACTION_setRecordSilenced = ::android::IBinder::FIRST_CALL_TRANSACTION + 16;
  static constexpr uint32_t TRANSACTION_setParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 17;
  static constexpr uint32_t TRANSACTION_getParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 18;
  static constexpr uint32_t TRANSACTION_registerClient = ::android::IBinder::FIRST_CALL_TRANSACTION + 19;
  static constexpr uint32_t TRANSACTION_getInputBufferSize = ::android::IBinder::FIRST_CALL_TRANSACTION + 20;
  static constexpr uint32_t TRANSACTION_openOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 21;
  static constexpr uint32_t TRANSACTION_openDuplicateOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 22;
  static constexpr uint32_t TRANSACTION_closeOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 23;
  static constexpr uint32_t TRANSACTION_suspendOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 24;
  static constexpr uint32_t TRANSACTION_restoreOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 25;
  static constexpr uint32_t TRANSACTION_openInput = ::android::IBinder::FIRST_CALL_TRANSACTION + 26;
  static constexpr uint32_t TRANSACTION_closeInput = ::android::IBinder::FIRST_CALL_TRANSACTION + 27;
  static constexpr uint32_t TRANSACTION_openMmapStream = ::android::IBinder::FIRST_CALL_TRANSACTION + 28;
  static constexpr uint32_t TRANSACTION_setVoiceVolume = ::android::IBinder::FIRST_CALL_TRANSACTION + 29;
  static constexpr uint32_t TRANSACTION_getRenderPosition = ::android::IBinder::FIRST_CALL_TRANSACTION + 30;
  static constexpr uint32_t TRANSACTION_getInputFramesLost = ::android::IBinder::FIRST_CALL_TRANSACTION + 31;
  static constexpr uint32_t TRANSACTION_newAudioUniqueId = ::android::IBinder::FIRST_CALL_TRANSACTION + 32;
  static constexpr uint32_t TRANSACTION_acquireAudioSessionId = ::android::IBinder::FIRST_CALL_TRANSACTION + 33;
  static constexpr uint32_t TRANSACTION_releaseAudioSessionId = ::android::IBinder::FIRST_CALL_TRANSACTION + 34;
  static constexpr uint32_t TRANSACTION_queryNumberEffects = ::android::IBinder::FIRST_CALL_TRANSACTION + 35;
  static constexpr uint32_t TRANSACTION_queryEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 36;
  static constexpr uint32_t TRANSACTION_getEffectDescriptor = ::android::IBinder::FIRST_CALL_TRANSACTION + 37;
  static constexpr uint32_t TRANSACTION_createEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 38;
  static constexpr uint32_t TRANSACTION_moveEffects = ::android::IBinder::FIRST_CALL_TRANSACTION + 39;
  static constexpr uint32_t TRANSACTION_setEffectSuspended = ::android::IBinder::FIRST_CALL_TRANSACTION + 40;
  static constexpr uint32_t TRANSACTION_loadHwModule = ::android::IBinder::FIRST_CALL_TRANSACTION + 41;
  static constexpr uint32_t TRANSACTION_getPrimaryOutputSamplingRate = ::android::IBinder::FIRST_CALL_TRANSACTION + 42;
  static constexpr uint32_t TRANSACTION_getPrimaryOutputFrameCount = ::android::IBinder::FIRST_CALL_TRANSACTION + 43;
  static constexpr uint32_t TRANSACTION_setLowRamDevice = ::android::IBinder::FIRST_CALL_TRANSACTION + 44;
  static constexpr uint32_t TRANSACTION_getAudioPort = ::android::IBinder::FIRST_CALL_TRANSACTION + 45;
  static constexpr uint32_t TRANSACTION_createAudioPatch = ::android::IBinder::FIRST_CALL_TRANSACTION + 46;
  static constexpr uint32_t TRANSACTION_releaseAudioPatch = ::android::IBinder::FIRST_CALL_TRANSACTION + 47;
  static constexpr uint32_t TRANSACTION_listAudioPatches = ::android::IBinder::FIRST_CALL_TRANSACTION + 48;
  static constexpr uint32_t TRANSACTION_setAudioPortConfig = ::android::IBinder::FIRST_CALL_TRANSACTION + 49;
  static constexpr uint32_t TRANSACTION_getAudioHwSyncForSession = ::android::IBinder::FIRST_CALL_TRANSACTION + 50;
  static constexpr uint32_t TRANSACTION_systemReady = ::android::IBinder::FIRST_CALL_TRANSACTION + 51;
  static constexpr uint32_t TRANSACTION_audioPolicyReady = ::android::IBinder::FIRST_CALL_TRANSACTION + 52;
  static constexpr uint32_t TRANSACTION_frameCountHAL = ::android::IBinder::FIRST_CALL_TRANSACTION + 53;
  static constexpr uint32_t TRANSACTION_getMicrophones = ::android::IBinder::FIRST_CALL_TRANSACTION + 54;
  static constexpr uint32_t TRANSACTION_setAudioHalPids = ::android::IBinder::FIRST_CALL_TRANSACTION + 55;
  static constexpr uint32_t TRANSACTION_setVibratorInfos = ::android::IBinder::FIRST_CALL_TRANSACTION + 56;
  static constexpr uint32_t TRANSACTION_updateSecondaryOutputs = ::android::IBinder::FIRST_CALL_TRANSACTION + 57;
  static constexpr uint32_t TRANSACTION_getMmapPolicyInfos = ::android::IBinder::FIRST_CALL_TRANSACTION + 58;
  static constexpr uint32_t TRANSACTION_getAAudioMixerBurstCount = ::android::IBinder::FIRST_CALL_TRANSACTION + 59;
  static constexpr uint32_t TRANSACTION_getAAudioHardwareBurstMinUsec = ::android::IBinder::FIRST_CALL_TRANSACTION + 60;
  static constexpr uint32_t TRANSACTION_setDeviceConnectedState = ::android::IBinder::FIRST_CALL_TRANSACTION + 61;
  static constexpr uint32_t TRANSACTION_setSimulateDeviceConnections = ::android::IBinder::FIRST_CALL_TRANSACTION + 62;
  static constexpr uint32_t TRANSACTION_setRequestedLatencyMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 63;
  static constexpr uint32_t TRANSACTION_getSupportedLatencyModes = ::android::IBinder::FIRST_CALL_TRANSACTION + 64;
  static constexpr uint32_t TRANSACTION_supportsBluetoothVariableLatency = ::android::IBinder::FIRST_CALL_TRANSACTION + 65;
  static constexpr uint32_t TRANSACTION_setBluetoothVariableLatencyEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 66;
  static constexpr uint32_t TRANSACTION_isBluetoothVariableLatencyEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 67;
  static constexpr uint32_t TRANSACTION_getSoundDoseInterface = ::android::IBinder::FIRST_CALL_TRANSACTION + 68;
  static constexpr uint32_t TRANSACTION_invalidateTracks = ::android::IBinder::FIRST_CALL_TRANSACTION + 69;
  static constexpr uint32_t TRANSACTION_getAudioPolicyConfig = ::android::IBinder::FIRST_CALL_TRANSACTION + 70;
  static constexpr uint32_t TRANSACTION_getAudioMixPort = ::android::IBinder::FIRST_CALL_TRANSACTION + 71;
  static constexpr uint32_t TRANSACTION_setTracksInternalMute = ::android::IBinder::FIRST_CALL_TRANSACTION + 72;
  static constexpr uint32_t TRANSACTION_resetReferencesForTest = ::android::IBinder::FIRST_CALL_TRANSACTION + 73;
  static constexpr uint32_t TRANSACTION_getFlushFromFrameSupport = ::android::IBinder::FIRST_CALL_TRANSACTION + 74;
  explicit BnAudioFlingerService();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioFlingerService

class LIBBINDER_EXPORTED IAudioFlingerServiceDelegator : public BnAudioFlingerService {
public:
  explicit IAudioFlingerServiceDelegator(const ::android::sp<IAudioFlingerService> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioFlingerService> getImpl() { return _aidl_delegate; }
  ::android::binder::Status createTrack(const ::android::media::CreateTrackRequest& request, ::android::media::CreateTrackResponse* _aidl_return) override {
    return _aidl_delegate->createTrack(request, _aidl_return);
  }
  ::android::binder::Status createRecord(const ::android::media::CreateRecordRequest& request, ::android::media::CreateRecordResponse* _aidl_return) override {
    return _aidl_delegate->createRecord(request, _aidl_return);
  }
  ::android::binder::Status sampleRate(int32_t ioHandle, int32_t* _aidl_return) override {
    return _aidl_delegate->sampleRate(ioHandle, _aidl_return);
  }
  ::android::binder::Status format(int32_t output, ::android::media::audio::common::AudioFormatDescription* _aidl_return) override {
    return _aidl_delegate->format(output, _aidl_return);
  }
  ::android::binder::Status frameCount(int32_t ioHandle, int64_t* _aidl_return) override {
    return _aidl_delegate->frameCount(ioHandle, _aidl_return);
  }
  ::android::binder::Status latency(int32_t output, int32_t* _aidl_return) override {
    return _aidl_delegate->latency(output, _aidl_return);
  }
  ::android::binder::Status setMasterVolume(float value) override {
    return _aidl_delegate->setMasterVolume(value);
  }
  ::android::binder::Status setMasterMute(bool muted) override {
    return _aidl_delegate->setMasterMute(muted);
  }
  ::android::binder::Status masterVolume(float* _aidl_return) override {
    return _aidl_delegate->masterVolume(_aidl_return);
  }
  ::android::binder::Status masterMute(bool* _aidl_return) override {
    return _aidl_delegate->masterMute(_aidl_return);
  }
  ::android::binder::Status setMasterBalance(float balance) override {
    return _aidl_delegate->setMasterBalance(balance);
  }
  ::android::binder::Status getMasterBalance(float* _aidl_return) override {
    return _aidl_delegate->getMasterBalance(_aidl_return);
  }
  ::android::binder::Status setPortsVolume(const ::std::vector<int32_t>& portIds, float volume, bool muted, int32_t output) override {
    return _aidl_delegate->setPortsVolume(portIds, volume, muted, output);
  }
  ::android::binder::Status setMode(::android::media::audio::common::AudioMode mode) override {
    return _aidl_delegate->setMode(mode);
  }
  ::android::binder::Status setMicMute(bool state) override {
    return _aidl_delegate->setMicMute(state);
  }
  ::android::binder::Status getMicMute(bool* _aidl_return) override {
    return _aidl_delegate->getMicMute(_aidl_return);
  }
  ::android::binder::Status setRecordSilenced(int32_t portId, bool silenced) override {
    return _aidl_delegate->setRecordSilenced(portId, silenced);
  }
  ::android::binder::Status setParameters(int32_t ioHandle, const ::std::string& keyValuePairs) override {
    return _aidl_delegate->setParameters(ioHandle, keyValuePairs);
  }
  ::android::binder::Status getParameters(int32_t ioHandle, const ::std::string& keys, ::std::string* _aidl_return) override {
    return _aidl_delegate->getParameters(ioHandle, keys, _aidl_return);
  }
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioFlingerClient>& client) override {
    ::android::sp<::android::media::IAudioFlingerClientDelegator> _client;
    if (client) {
      _client = ::android::sp<::android::media::IAudioFlingerClientDelegator>::cast(delegate(client));
    }
    return _aidl_delegate->registerClient(_client);
  }
  ::android::binder::Status getInputBufferSize(int32_t sampleRate, const ::android::media::audio::common::AudioFormatDescription& format, const ::android::media::audio::common::AudioChannelLayout& channelMask, int64_t* _aidl_return) override {
    return _aidl_delegate->getInputBufferSize(sampleRate, format, channelMask, _aidl_return);
  }
  ::android::binder::Status openOutput(const ::android::media::OpenOutputRequest& request, ::android::media::OpenOutputResponse* _aidl_return) override {
    return _aidl_delegate->openOutput(request, _aidl_return);
  }
  ::android::binder::Status openDuplicateOutput(int32_t output1, int32_t output2, int32_t* _aidl_return) override {
    return _aidl_delegate->openDuplicateOutput(output1, output2, _aidl_return);
  }
  ::android::binder::Status closeOutput(int32_t output) override {
    return _aidl_delegate->closeOutput(output);
  }
  ::android::binder::Status suspendOutput(int32_t output) override {
    return _aidl_delegate->suspendOutput(output);
  }
  ::android::binder::Status restoreOutput(int32_t output) override {
    return _aidl_delegate->restoreOutput(output);
  }
  ::android::binder::Status openInput(const ::android::media::OpenInputRequest& request, ::android::media::OpenInputResponse* _aidl_return) override {
    return _aidl_delegate->openInput(request, _aidl_return);
  }
  ::android::binder::Status closeInput(int32_t input) override {
    return _aidl_delegate->closeInput(input);
  }
  ::android::binder::Status openMmapStream(const ::android::media::OpenMmapRequest& request, ::android::media::OpenMmapResponse* _aidl_return) override {
    return _aidl_delegate->openMmapStream(request, _aidl_return);
  }
  ::android::binder::Status setVoiceVolume(float volume) override {
    return _aidl_delegate->setVoiceVolume(volume);
  }
  ::android::binder::Status getRenderPosition(int32_t output, ::android::media::RenderPosition* _aidl_return) override {
    return _aidl_delegate->getRenderPosition(output, _aidl_return);
  }
  ::android::binder::Status getInputFramesLost(int32_t ioHandle, int32_t* _aidl_return) override {
    return _aidl_delegate->getInputFramesLost(ioHandle, _aidl_return);
  }
  ::android::binder::Status newAudioUniqueId(::android::media::AudioUniqueIdUse use, int32_t* _aidl_return) override {
    return _aidl_delegate->newAudioUniqueId(use, _aidl_return);
  }
  ::android::binder::Status acquireAudioSessionId(int32_t audioSession, int32_t pid, int32_t uid) override {
    return _aidl_delegate->acquireAudioSessionId(audioSession, pid, uid);
  }
  ::android::binder::Status releaseAudioSessionId(int32_t audioSession, int32_t pid) override {
    return _aidl_delegate->releaseAudioSessionId(audioSession, pid);
  }
  ::android::binder::Status queryNumberEffects(int32_t* _aidl_return) override {
    return _aidl_delegate->queryNumberEffects(_aidl_return);
  }
  ::android::binder::Status queryEffect(int32_t index, ::android::media::EffectDescriptor* _aidl_return) override {
    return _aidl_delegate->queryEffect(index, _aidl_return);
  }
  ::android::binder::Status getEffectDescriptor(const ::android::media::audio::common::AudioUuid& effectUUID, const ::android::media::audio::common::AudioUuid& typeUUID, int32_t preferredTypeFlag, ::android::media::EffectDescriptor* _aidl_return) override {
    return _aidl_delegate->getEffectDescriptor(effectUUID, typeUUID, preferredTypeFlag, _aidl_return);
  }
  ::android::binder::Status createEffect(const ::android::media::CreateEffectRequest& request, ::android::media::CreateEffectResponse* _aidl_return) override {
    return _aidl_delegate->createEffect(request, _aidl_return);
  }
  ::android::binder::Status moveEffects(int32_t session, int32_t srcOutput, int32_t dstOutput) override {
    return _aidl_delegate->moveEffects(session, srcOutput, dstOutput);
  }
  ::android::binder::Status setEffectSuspended(int32_t effectId, int32_t sessionId, bool suspended) override {
    return _aidl_delegate->setEffectSuspended(effectId, sessionId, suspended);
  }
  ::android::binder::Status loadHwModule(const ::std::string& name, int32_t* _aidl_return) override {
    return _aidl_delegate->loadHwModule(name, _aidl_return);
  }
  ::android::binder::Status getPrimaryOutputSamplingRate(int32_t* _aidl_return) override {
    return _aidl_delegate->getPrimaryOutputSamplingRate(_aidl_return);
  }
  ::android::binder::Status getPrimaryOutputFrameCount(int64_t* _aidl_return) override {
    return _aidl_delegate->getPrimaryOutputFrameCount(_aidl_return);
  }
  ::android::binder::Status setLowRamDevice(bool isLowRamDevice, int64_t totalMemory) override {
    return _aidl_delegate->setLowRamDevice(isLowRamDevice, totalMemory);
  }
  ::android::binder::Status getAudioPort(const ::android::media::AudioPortFw& port, ::android::media::AudioPortFw* _aidl_return) override {
    return _aidl_delegate->getAudioPort(port, _aidl_return);
  }
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t* _aidl_return) override {
    return _aidl_delegate->createAudioPatch(patch, _aidl_return);
  }
  ::android::binder::Status releaseAudioPatch(int32_t handle) override {
    return _aidl_delegate->releaseAudioPatch(handle);
  }
  ::android::binder::Status listAudioPatches(int32_t maxCount, ::std::vector<::android::media::AudioPatchFw>* _aidl_return) override {
    return _aidl_delegate->listAudioPatches(maxCount, _aidl_return);
  }
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) override {
    return _aidl_delegate->setAudioPortConfig(config);
  }
  ::android::binder::Status getAudioHwSyncForSession(int32_t sessionId, int32_t* _aidl_return) override {
    return _aidl_delegate->getAudioHwSyncForSession(sessionId, _aidl_return);
  }
  ::android::binder::Status systemReady() override {
    return _aidl_delegate->systemReady();
  }
  ::android::binder::Status audioPolicyReady() override {
    return _aidl_delegate->audioPolicyReady();
  }
  ::android::binder::Status frameCountHAL(int32_t ioHandle, int64_t* _aidl_return) override {
    return _aidl_delegate->frameCountHAL(ioHandle, _aidl_return);
  }
  ::android::binder::Status getMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* _aidl_return) override {
    return _aidl_delegate->getMicrophones(_aidl_return);
  }
  ::android::binder::Status setAudioHalPids(const ::std::vector<int32_t>& pids) override {
    return _aidl_delegate->setAudioHalPids(pids);
  }
  ::android::binder::Status setVibratorInfos(const ::std::vector<::android::media::AudioVibratorInfo>& vibratorInfos) override {
    return _aidl_delegate->setVibratorInfos(vibratorInfos);
  }
  ::android::binder::Status updateSecondaryOutputs(const ::std::vector<::android::media::TrackSecondaryOutputInfo>& trackSecondaryOutputInfos) override {
    return _aidl_delegate->updateSecondaryOutputs(trackSecondaryOutputInfos);
  }
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) override {
    return _aidl_delegate->getMmapPolicyInfos(policyType, _aidl_return);
  }
  ::android::binder::Status getAAudioMixerBurstCount(int32_t* _aidl_return) override {
    return _aidl_delegate->getAAudioMixerBurstCount(_aidl_return);
  }
  ::android::binder::Status getAAudioHardwareBurstMinUsec(int32_t* _aidl_return) override {
    return _aidl_delegate->getAAudioHardwareBurstMinUsec(_aidl_return);
  }
  ::android::binder::Status setDeviceConnectedState(const ::android::media::AudioPortFw& devicePort, ::android::media::DeviceConnectedState state) override {
    return _aidl_delegate->setDeviceConnectedState(devicePort, state);
  }
  ::android::binder::Status setSimulateDeviceConnections(bool enabled) override {
    return _aidl_delegate->setSimulateDeviceConnections(enabled);
  }
  ::android::binder::Status setRequestedLatencyMode(int32_t output, ::android::media::audio::common::AudioLatencyMode latencyMode) override {
    return _aidl_delegate->setRequestedLatencyMode(output, latencyMode);
  }
  ::android::binder::Status getSupportedLatencyModes(int32_t output, ::std::vector<::android::media::audio::common::AudioLatencyMode>* _aidl_return) override {
    return _aidl_delegate->getSupportedLatencyModes(output, _aidl_return);
  }
  ::android::binder::Status supportsBluetoothVariableLatency(bool* _aidl_return) override {
    return _aidl_delegate->supportsBluetoothVariableLatency(_aidl_return);
  }
  ::android::binder::Status setBluetoothVariableLatencyEnabled(bool enabled) override {
    return _aidl_delegate->setBluetoothVariableLatencyEnabled(enabled);
  }
  ::android::binder::Status isBluetoothVariableLatencyEnabled(bool* _aidl_return) override {
    return _aidl_delegate->isBluetoothVariableLatencyEnabled(_aidl_return);
  }
  ::android::binder::Status getSoundDoseInterface(const ::android::sp<::android::media::ISoundDoseCallback>& callback, ::android::sp<::android::media::ISoundDose>* _aidl_return) override {
    ::android::sp<::android::media::ISoundDoseCallbackDelegator> _callback;
    if (callback) {
      _callback = ::android::sp<::android::media::ISoundDoseCallbackDelegator>::cast(delegate(callback));
    }
    auto _status = _aidl_delegate->getSoundDoseInterface(_callback, _aidl_return);
    if (*_aidl_return) {
      *_aidl_return = ::android::sp<::android::media::ISoundDoseDelegator>::cast(delegate(*_aidl_return));
    }
    return _status;
  }
  ::android::binder::Status invalidateTracks(const ::std::vector<int32_t>& portIds) override {
    return _aidl_delegate->invalidateTracks(portIds);
  }
  ::android::binder::Status getAudioPolicyConfig(::android::media::AudioPolicyConfig* _aidl_return) override {
    return _aidl_delegate->getAudioPolicyConfig(_aidl_return);
  }
  ::android::binder::Status getAudioMixPort(const ::android::media::AudioPortFw& devicePort, const ::android::media::AudioPortFw& mixPort, int32_t mixPortHalId, ::android::media::AudioPortFw* _aidl_return) override {
    return _aidl_delegate->getAudioMixPort(devicePort, mixPort, mixPortHalId, _aidl_return);
  }
  ::android::binder::Status setTracksInternalMute(const ::std::vector<::android::media::TrackInternalMuteInfo>& tracksInternalMute) override {
    return _aidl_delegate->setTracksInternalMute(tracksInternalMute);
  }
  ::android::binder::Status resetReferencesForTest() override {
    return _aidl_delegate->resetReferencesForTest();
  }
  ::android::binder::Status getFlushFromFrameSupport(int32_t module, const ::android::media::audio::common::AudioPortConfig& config, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) override {
    return _aidl_delegate->getFlushFromFrameSupport(module, config, _aidl_return);
  }
private:
  ::android::sp<IAudioFlingerService> _aidl_delegate;
};  // class IAudioFlingerServiceDelegator
}  // namespace media
}  // namespace android
