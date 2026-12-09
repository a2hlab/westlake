/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioFlingerService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioFlingerService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioFlingerService.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioFlingerService : public ::android::BpInterface<IAudioFlingerService> {
public:
  explicit BpAudioFlingerService(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioFlingerService() = default;
  ::android::binder::Status createTrack(const ::android::media::CreateTrackRequest& request, ::android::media::CreateTrackResponse* _aidl_return) override;
  ::android::binder::Status createRecord(const ::android::media::CreateRecordRequest& request, ::android::media::CreateRecordResponse* _aidl_return) override;
  ::android::binder::Status sampleRate(int32_t ioHandle, int32_t* _aidl_return) override;
  ::android::binder::Status format(int32_t output, ::android::media::audio::common::AudioFormatDescription* _aidl_return) override;
  ::android::binder::Status frameCount(int32_t ioHandle, int64_t* _aidl_return) override;
  ::android::binder::Status latency(int32_t output, int32_t* _aidl_return) override;
  ::android::binder::Status setMasterVolume(float value) override;
  ::android::binder::Status setMasterMute(bool muted) override;
  ::android::binder::Status masterVolume(float* _aidl_return) override;
  ::android::binder::Status masterMute(bool* _aidl_return) override;
  ::android::binder::Status setMasterBalance(float balance) override;
  ::android::binder::Status getMasterBalance(float* _aidl_return) override;
  ::android::binder::Status setPortsVolume(const ::std::vector<int32_t>& portIds, float volume, bool muted, int32_t output) override;
  ::android::binder::Status setMode(::android::media::audio::common::AudioMode mode) override;
  ::android::binder::Status setMicMute(bool state) override;
  ::android::binder::Status getMicMute(bool* _aidl_return) override;
  ::android::binder::Status setRecordSilenced(int32_t portId, bool silenced) override;
  ::android::binder::Status setParameters(int32_t ioHandle, const ::std::string& keyValuePairs) override;
  ::android::binder::Status getParameters(int32_t ioHandle, const ::std::string& keys, ::std::string* _aidl_return) override;
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioFlingerClient>& client) override;
  ::android::binder::Status getInputBufferSize(int32_t sampleRate, const ::android::media::audio::common::AudioFormatDescription& format, const ::android::media::audio::common::AudioChannelLayout& channelMask, int64_t* _aidl_return) override;
  ::android::binder::Status openOutput(const ::android::media::OpenOutputRequest& request, ::android::media::OpenOutputResponse* _aidl_return) override;
  ::android::binder::Status openDuplicateOutput(int32_t output1, int32_t output2, int32_t* _aidl_return) override;
  ::android::binder::Status closeOutput(int32_t output) override;
  ::android::binder::Status suspendOutput(int32_t output) override;
  ::android::binder::Status restoreOutput(int32_t output) override;
  ::android::binder::Status openInput(const ::android::media::OpenInputRequest& request, ::android::media::OpenInputResponse* _aidl_return) override;
  ::android::binder::Status closeInput(int32_t input) override;
  ::android::binder::Status openMmapStream(const ::android::media::OpenMmapRequest& request, ::android::media::OpenMmapResponse* _aidl_return) override;
  ::android::binder::Status setVoiceVolume(float volume) override;
  ::android::binder::Status getRenderPosition(int32_t output, ::android::media::RenderPosition* _aidl_return) override;
  ::android::binder::Status getInputFramesLost(int32_t ioHandle, int32_t* _aidl_return) override;
  ::android::binder::Status newAudioUniqueId(::android::media::AudioUniqueIdUse use, int32_t* _aidl_return) override;
  ::android::binder::Status acquireAudioSessionId(int32_t audioSession, int32_t pid, int32_t uid) override;
  ::android::binder::Status releaseAudioSessionId(int32_t audioSession, int32_t pid) override;
  ::android::binder::Status queryNumberEffects(int32_t* _aidl_return) override;
  ::android::binder::Status queryEffect(int32_t index, ::android::media::EffectDescriptor* _aidl_return) override;
  ::android::binder::Status getEffectDescriptor(const ::android::media::audio::common::AudioUuid& effectUUID, const ::android::media::audio::common::AudioUuid& typeUUID, int32_t preferredTypeFlag, ::android::media::EffectDescriptor* _aidl_return) override;
  ::android::binder::Status createEffect(const ::android::media::CreateEffectRequest& request, ::android::media::CreateEffectResponse* _aidl_return) override;
  ::android::binder::Status moveEffects(int32_t session, int32_t srcOutput, int32_t dstOutput) override;
  ::android::binder::Status setEffectSuspended(int32_t effectId, int32_t sessionId, bool suspended) override;
  ::android::binder::Status loadHwModule(const ::std::string& name, int32_t* _aidl_return) override;
  ::android::binder::Status getPrimaryOutputSamplingRate(int32_t* _aidl_return) override;
  ::android::binder::Status getPrimaryOutputFrameCount(int64_t* _aidl_return) override;
  ::android::binder::Status setLowRamDevice(bool isLowRamDevice, int64_t totalMemory) override;
  ::android::binder::Status getAudioPort(const ::android::media::AudioPortFw& port, ::android::media::AudioPortFw* _aidl_return) override;
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t* _aidl_return) override;
  ::android::binder::Status releaseAudioPatch(int32_t handle) override;
  ::android::binder::Status listAudioPatches(int32_t maxCount, ::std::vector<::android::media::AudioPatchFw>* _aidl_return) override;
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) override;
  ::android::binder::Status getAudioHwSyncForSession(int32_t sessionId, int32_t* _aidl_return) override;
  ::android::binder::Status systemReady() override;
  ::android::binder::Status audioPolicyReady() override;
  ::android::binder::Status frameCountHAL(int32_t ioHandle, int64_t* _aidl_return) override;
  ::android::binder::Status getMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* _aidl_return) override;
  ::android::binder::Status setAudioHalPids(const ::std::vector<int32_t>& pids) override;
  ::android::binder::Status setVibratorInfos(const ::std::vector<::android::media::AudioVibratorInfo>& vibratorInfos) override;
  ::android::binder::Status updateSecondaryOutputs(const ::std::vector<::android::media::TrackSecondaryOutputInfo>& trackSecondaryOutputInfos) override;
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) override;
  ::android::binder::Status getAAudioMixerBurstCount(int32_t* _aidl_return) override;
  ::android::binder::Status getAAudioHardwareBurstMinUsec(int32_t* _aidl_return) override;
  ::android::binder::Status setDeviceConnectedState(const ::android::media::AudioPortFw& devicePort, ::android::media::DeviceConnectedState state) override;
  ::android::binder::Status setSimulateDeviceConnections(bool enabled) override;
  ::android::binder::Status setRequestedLatencyMode(int32_t output, ::android::media::audio::common::AudioLatencyMode latencyMode) override;
  ::android::binder::Status getSupportedLatencyModes(int32_t output, ::std::vector<::android::media::audio::common::AudioLatencyMode>* _aidl_return) override;
  ::android::binder::Status supportsBluetoothVariableLatency(bool* _aidl_return) override;
  ::android::binder::Status setBluetoothVariableLatencyEnabled(bool enabled) override;
  ::android::binder::Status isBluetoothVariableLatencyEnabled(bool* _aidl_return) override;
  ::android::binder::Status getSoundDoseInterface(const ::android::sp<::android::media::ISoundDoseCallback>& callback, ::android::sp<::android::media::ISoundDose>* _aidl_return) override;
  ::android::binder::Status invalidateTracks(const ::std::vector<int32_t>& portIds) override;
  ::android::binder::Status getAudioPolicyConfig(::android::media::AudioPolicyConfig* _aidl_return) override;
  ::android::binder::Status getAudioMixPort(const ::android::media::AudioPortFw& devicePort, const ::android::media::AudioPortFw& mixPort, int32_t mixPortHalId, ::android::media::AudioPortFw* _aidl_return) override;
  ::android::binder::Status setTracksInternalMute(const ::std::vector<::android::media::TrackInternalMuteInfo>& tracksInternalMute) override;
  ::android::binder::Status resetReferencesForTest() override;
  ::android::binder::Status getFlushFromFrameSupport(int32_t module, const ::android::media::audio::common::AudioPortConfig& config, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) override;
};  // class BpAudioFlingerService
}  // namespace media
}  // namespace android
