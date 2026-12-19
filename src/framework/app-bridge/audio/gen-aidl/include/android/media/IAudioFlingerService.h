/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioFlingerService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioFlingerService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/AudioPatchFw.h>
#include <android/media/AudioPolicyConfig.h>
#include <android/media/AudioPortConfigFw.h>
#include <android/media/AudioPortFw.h>
#include <android/media/AudioUniqueIdUse.h>
#include <android/media/AudioVibratorInfo.h>
#include <android/media/CreateEffectRequest.h>
#include <android/media/CreateEffectResponse.h>
#include <android/media/CreateRecordRequest.h>
#include <android/media/CreateRecordResponse.h>
#include <android/media/CreateTrackRequest.h>
#include <android/media/CreateTrackResponse.h>
#include <android/media/DeviceConnectedState.h>
#include <android/media/EffectDescriptor.h>
#include <android/media/IAudioFlingerClient.h>
#include <android/media/ISoundDose.h>
#include <android/media/ISoundDoseCallback.h>
#include <android/media/MicrophoneInfoFw.h>
#include <android/media/OpenInputRequest.h>
#include <android/media/OpenInputResponse.h>
#include <android/media/OpenMmapRequest.h>
#include <android/media/OpenMmapResponse.h>
#include <android/media/OpenOutputRequest.h>
#include <android/media/OpenOutputResponse.h>
#include <android/media/RenderPosition.h>
#include <android/media/TrackInternalMuteInfo.h>
#include <android/media/TrackSecondaryOutputInfo.h>
#include <android/media/audio/common/AudioChannelLayout.h>
#include <android/media/audio/common/AudioFormatDescription.h>
#include <android/media/audio/common/AudioLatencyMode.h>
#include <android/media/audio/common/AudioMMapPolicyInfo.h>
#include <android/media/audio/common/AudioMMapPolicyType.h>
#include <android/media/audio/common/AudioMode.h>
#include <android/media/audio/common/AudioPortConfig.h>
#include <android/media/audio/common/AudioUuid.h>
#include <android/media/audio/common/FlushFromFrameSupport.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <string>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::media {
class AudioPatchFw;
class AudioPolicyConfig;
class AudioPortConfigFw;
class AudioPortFw;
class AudioVibratorInfo;
class CreateEffectRequest;
class CreateEffectResponse;
class CreateRecordRequest;
class CreateRecordResponse;
class CreateTrackRequest;
class CreateTrackResponse;
class EffectDescriptor;
class IAudioFlingerClient;
class ISoundDose;
class ISoundDoseCallback;
class MicrophoneInfoFw;
class OpenInputRequest;
class OpenInputResponse;
class OpenMmapRequest;
class OpenMmapResponse;
class OpenOutputRequest;
class OpenOutputResponse;
class RenderPosition;
class TrackInternalMuteInfo;
class TrackSecondaryOutputInfo;
}  // namespace android::media
namespace android::media::audio::common {
class AudioFormatDescription;
class AudioMMapPolicyInfo;
class AudioPortConfig;
class AudioUuid;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED IAudioFlingerServiceDelegator;

class LIBBINDER_EXPORTED IAudioFlingerService : public ::android::IInterface {
public:
  typedef IAudioFlingerServiceDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AudioFlingerService)
  virtual ::android::binder::Status createTrack(const ::android::media::CreateTrackRequest& request, ::android::media::CreateTrackResponse* _aidl_return) = 0;
  virtual ::android::binder::Status createRecord(const ::android::media::CreateRecordRequest& request, ::android::media::CreateRecordResponse* _aidl_return) = 0;
  virtual ::android::binder::Status sampleRate(int32_t ioHandle, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status format(int32_t output, ::android::media::audio::common::AudioFormatDescription* _aidl_return) = 0;
  virtual ::android::binder::Status frameCount(int32_t ioHandle, int64_t* _aidl_return) = 0;
  virtual ::android::binder::Status latency(int32_t output, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setMasterVolume(float value) = 0;
  virtual ::android::binder::Status setMasterMute(bool muted) = 0;
  virtual ::android::binder::Status masterVolume(float* _aidl_return) = 0;
  virtual ::android::binder::Status masterMute(bool* _aidl_return) = 0;
  virtual ::android::binder::Status setMasterBalance(float balance) = 0;
  virtual ::android::binder::Status getMasterBalance(float* _aidl_return) = 0;
  virtual ::android::binder::Status setPortsVolume(const ::std::vector<int32_t>& portIds, float volume, bool muted, int32_t output) = 0;
  virtual ::android::binder::Status setMode(::android::media::audio::common::AudioMode mode) = 0;
  virtual ::android::binder::Status setMicMute(bool state) = 0;
  virtual ::android::binder::Status getMicMute(bool* _aidl_return) = 0;
  virtual ::android::binder::Status setRecordSilenced(int32_t portId, bool silenced) = 0;
  virtual ::android::binder::Status setParameters(int32_t ioHandle, const ::std::string& keyValuePairs) = 0;
  virtual ::android::binder::Status getParameters(int32_t ioHandle, const ::std::string& keys, ::std::string* _aidl_return) = 0;
  virtual ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioFlingerClient>& client) = 0;
  virtual ::android::binder::Status getInputBufferSize(int32_t sampleRate, const ::android::media::audio::common::AudioFormatDescription& format, const ::android::media::audio::common::AudioChannelLayout& channelMask, int64_t* _aidl_return) = 0;
  virtual ::android::binder::Status openOutput(const ::android::media::OpenOutputRequest& request, ::android::media::OpenOutputResponse* _aidl_return) = 0;
  virtual ::android::binder::Status openDuplicateOutput(int32_t output1, int32_t output2, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status closeOutput(int32_t output) = 0;
  virtual ::android::binder::Status suspendOutput(int32_t output) = 0;
  virtual ::android::binder::Status restoreOutput(int32_t output) = 0;
  virtual ::android::binder::Status openInput(const ::android::media::OpenInputRequest& request, ::android::media::OpenInputResponse* _aidl_return) = 0;
  virtual ::android::binder::Status closeInput(int32_t input) = 0;
  virtual ::android::binder::Status openMmapStream(const ::android::media::OpenMmapRequest& request, ::android::media::OpenMmapResponse* _aidl_return) = 0;
  virtual ::android::binder::Status setVoiceVolume(float volume) = 0;
  virtual ::android::binder::Status getRenderPosition(int32_t output, ::android::media::RenderPosition* _aidl_return) = 0;
  virtual ::android::binder::Status getInputFramesLost(int32_t ioHandle, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status newAudioUniqueId(::android::media::AudioUniqueIdUse use, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status acquireAudioSessionId(int32_t audioSession, int32_t pid, int32_t uid) = 0;
  virtual ::android::binder::Status releaseAudioSessionId(int32_t audioSession, int32_t pid) = 0;
  virtual ::android::binder::Status queryNumberEffects(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status queryEffect(int32_t index, ::android::media::EffectDescriptor* _aidl_return) = 0;
  virtual ::android::binder::Status getEffectDescriptor(const ::android::media::audio::common::AudioUuid& effectUUID, const ::android::media::audio::common::AudioUuid& typeUUID, int32_t preferredTypeFlag, ::android::media::EffectDescriptor* _aidl_return) = 0;
  virtual ::android::binder::Status createEffect(const ::android::media::CreateEffectRequest& request, ::android::media::CreateEffectResponse* _aidl_return) = 0;
  virtual ::android::binder::Status moveEffects(int32_t session, int32_t srcOutput, int32_t dstOutput) = 0;
  virtual ::android::binder::Status setEffectSuspended(int32_t effectId, int32_t sessionId, bool suspended) = 0;
  virtual ::android::binder::Status loadHwModule(const ::std::string& name, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getPrimaryOutputSamplingRate(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getPrimaryOutputFrameCount(int64_t* _aidl_return) = 0;
  virtual ::android::binder::Status setLowRamDevice(bool isLowRamDevice, int64_t totalMemory) = 0;
  virtual ::android::binder::Status getAudioPort(const ::android::media::AudioPortFw& port, ::android::media::AudioPortFw* _aidl_return) = 0;
  virtual ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status releaseAudioPatch(int32_t handle) = 0;
  virtual ::android::binder::Status listAudioPatches(int32_t maxCount, ::std::vector<::android::media::AudioPatchFw>* _aidl_return) = 0;
  virtual ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) = 0;
  virtual ::android::binder::Status getAudioHwSyncForSession(int32_t sessionId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status systemReady() = 0;
  virtual ::android::binder::Status audioPolicyReady() = 0;
  virtual ::android::binder::Status frameCountHAL(int32_t ioHandle, int64_t* _aidl_return) = 0;
  virtual ::android::binder::Status getMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* _aidl_return) = 0;
  virtual ::android::binder::Status setAudioHalPids(const ::std::vector<int32_t>& pids) = 0;
  virtual ::android::binder::Status setVibratorInfos(const ::std::vector<::android::media::AudioVibratorInfo>& vibratorInfos) = 0;
  virtual ::android::binder::Status updateSecondaryOutputs(const ::std::vector<::android::media::TrackSecondaryOutputInfo>& trackSecondaryOutputInfos) = 0;
  virtual ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) = 0;
  virtual ::android::binder::Status getAAudioMixerBurstCount(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getAAudioHardwareBurstMinUsec(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setDeviceConnectedState(const ::android::media::AudioPortFw& devicePort, ::android::media::DeviceConnectedState state) = 0;
  virtual ::android::binder::Status setSimulateDeviceConnections(bool enabled) = 0;
  virtual ::android::binder::Status setRequestedLatencyMode(int32_t output, ::android::media::audio::common::AudioLatencyMode latencyMode) = 0;
  virtual ::android::binder::Status getSupportedLatencyModes(int32_t output, ::std::vector<::android::media::audio::common::AudioLatencyMode>* _aidl_return) = 0;
  virtual ::android::binder::Status supportsBluetoothVariableLatency(bool* _aidl_return) = 0;
  virtual ::android::binder::Status setBluetoothVariableLatencyEnabled(bool enabled) = 0;
  virtual ::android::binder::Status isBluetoothVariableLatencyEnabled(bool* _aidl_return) = 0;
  virtual ::android::binder::Status getSoundDoseInterface(const ::android::sp<::android::media::ISoundDoseCallback>& callback, ::android::sp<::android::media::ISoundDose>* _aidl_return) = 0;
  virtual ::android::binder::Status invalidateTracks(const ::std::vector<int32_t>& portIds) = 0;
  virtual ::android::binder::Status getAudioPolicyConfig(::android::media::AudioPolicyConfig* _aidl_return) = 0;
  virtual ::android::binder::Status getAudioMixPort(const ::android::media::AudioPortFw& devicePort, const ::android::media::AudioPortFw& mixPort, int32_t mixPortHalId, ::android::media::AudioPortFw* _aidl_return) = 0;
  virtual ::android::binder::Status setTracksInternalMute(const ::std::vector<::android::media::TrackInternalMuteInfo>& tracksInternalMute) = 0;
  virtual ::android::binder::Status resetReferencesForTest() = 0;
  virtual ::android::binder::Status getFlushFromFrameSupport(int32_t module, const ::android::media::audio::common::AudioPortConfig& config, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) = 0;
};  // class IAudioFlingerService

class LIBBINDER_EXPORTED IAudioFlingerServiceDefault : public IAudioFlingerService {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status createTrack(const ::android::media::CreateTrackRequest& /*request*/, ::android::media::CreateTrackResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status createRecord(const ::android::media::CreateRecordRequest& /*request*/, ::android::media::CreateRecordResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status sampleRate(int32_t /*ioHandle*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status format(int32_t /*output*/, ::android::media::audio::common::AudioFormatDescription* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status frameCount(int32_t /*ioHandle*/, int64_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status latency(int32_t /*output*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMasterVolume(float /*value*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMasterMute(bool /*muted*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status masterVolume(float* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status masterMute(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMasterBalance(float /*balance*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMasterBalance(float* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPortsVolume(const ::std::vector<int32_t>& /*portIds*/, float /*volume*/, bool /*muted*/, int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMode(::android::media::audio::common::AudioMode /*mode*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMicMute(bool /*state*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMicMute(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setRecordSilenced(int32_t /*portId*/, bool /*silenced*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setParameters(int32_t /*ioHandle*/, const ::std::string& /*keyValuePairs*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getParameters(int32_t /*ioHandle*/, const ::std::string& /*keys*/, ::std::string* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioFlingerClient>& /*client*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getInputBufferSize(int32_t /*sampleRate*/, const ::android::media::audio::common::AudioFormatDescription& /*format*/, const ::android::media::audio::common::AudioChannelLayout& /*channelMask*/, int64_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status openOutput(const ::android::media::OpenOutputRequest& /*request*/, ::android::media::OpenOutputResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status openDuplicateOutput(int32_t /*output1*/, int32_t /*output2*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status closeOutput(int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status suspendOutput(int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status restoreOutput(int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status openInput(const ::android::media::OpenInputRequest& /*request*/, ::android::media::OpenInputResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status closeInput(int32_t /*input*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status openMmapStream(const ::android::media::OpenMmapRequest& /*request*/, ::android::media::OpenMmapResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setVoiceVolume(float /*volume*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getRenderPosition(int32_t /*output*/, ::android::media::RenderPosition* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getInputFramesLost(int32_t /*ioHandle*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status newAudioUniqueId(::android::media::AudioUniqueIdUse /*use*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status acquireAudioSessionId(int32_t /*audioSession*/, int32_t /*pid*/, int32_t /*uid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseAudioSessionId(int32_t /*audioSession*/, int32_t /*pid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status queryNumberEffects(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status queryEffect(int32_t /*index*/, ::android::media::EffectDescriptor* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getEffectDescriptor(const ::android::media::audio::common::AudioUuid& /*effectUUID*/, const ::android::media::audio::common::AudioUuid& /*typeUUID*/, int32_t /*preferredTypeFlag*/, ::android::media::EffectDescriptor* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status createEffect(const ::android::media::CreateEffectRequest& /*request*/, ::android::media::CreateEffectResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status moveEffects(int32_t /*session*/, int32_t /*srcOutput*/, int32_t /*dstOutput*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setEffectSuspended(int32_t /*effectId*/, int32_t /*sessionId*/, bool /*suspended*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status loadHwModule(const ::std::string& /*name*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPrimaryOutputSamplingRate(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPrimaryOutputFrameCount(int64_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setLowRamDevice(bool /*isLowRamDevice*/, int64_t /*totalMemory*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioPort(const ::android::media::AudioPortFw& /*port*/, ::android::media::AudioPortFw* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& /*patch*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseAudioPatch(int32_t /*handle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listAudioPatches(int32_t /*maxCount*/, ::std::vector<::android::media::AudioPatchFw>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& /*config*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioHwSyncForSession(int32_t /*sessionId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status systemReady() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status audioPolicyReady() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status frameCountHAL(int32_t /*ioHandle*/, int64_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioHalPids(const ::std::vector<int32_t>& /*pids*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setVibratorInfos(const ::std::vector<::android::media::AudioVibratorInfo>& /*vibratorInfos*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status updateSecondaryOutputs(const ::std::vector<::android::media::TrackSecondaryOutputInfo>& /*trackSecondaryOutputInfos*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType /*policyType*/, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAAudioMixerBurstCount(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAAudioHardwareBurstMinUsec(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDeviceConnectedState(const ::android::media::AudioPortFw& /*devicePort*/, ::android::media::DeviceConnectedState /*state*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setSimulateDeviceConnections(bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setRequestedLatencyMode(int32_t /*output*/, ::android::media::audio::common::AudioLatencyMode /*latencyMode*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getSupportedLatencyModes(int32_t /*output*/, ::std::vector<::android::media::audio::common::AudioLatencyMode>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status supportsBluetoothVariableLatency(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setBluetoothVariableLatencyEnabled(bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isBluetoothVariableLatencyEnabled(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getSoundDoseInterface(const ::android::sp<::android::media::ISoundDoseCallback>& /*callback*/, ::android::sp<::android::media::ISoundDose>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status invalidateTracks(const ::std::vector<int32_t>& /*portIds*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioPolicyConfig(::android::media::AudioPolicyConfig* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioMixPort(const ::android::media::AudioPortFw& /*devicePort*/, const ::android::media::AudioPortFw& /*mixPort*/, int32_t /*mixPortHalId*/, ::android::media::AudioPortFw* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setTracksInternalMute(const ::std::vector<::android::media::TrackInternalMuteInfo>& /*tracksInternalMute*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status resetReferencesForTest() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getFlushFromFrameSupport(int32_t /*module*/, const ::android::media::audio::common::AudioPortConfig& /*config*/, ::android::media::audio::common::FlushFromFrameSupport* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAudioFlingerServiceDefault
}  // namespace media
}  // namespace android
