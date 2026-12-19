/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/IAudioPolicyService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioPolicyService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioPolicyService.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioPolicyService : public ::android::BpInterface<IAudioPolicyService> {
public:
  explicit BpAudioPolicyService(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioPolicyService() = default;
  ::android::binder::Status onNewAudioModulesAvailable() override;
  ::android::binder::Status setDeviceConnectionState(::android::media::AudioPolicyDeviceState state, const ::android::media::audio::common::AudioPort& port, const ::android::media::audio::common::AudioFormatDescription& encodedFormat, bool deviceSwitch) override;
  ::android::binder::Status getDeviceConnectionState(const ::android::media::audio::common::AudioDevice& device, ::android::media::AudioPolicyDeviceState* _aidl_return) override;
  ::android::binder::Status handleDeviceConfigChange(const ::android::media::audio::common::AudioDevice& device, const ::std::string& deviceName, const ::android::media::audio::common::AudioFormatDescription& encodedFormat) override;
  ::android::binder::Status setPhoneState(::android::media::audio::common::AudioMode state, int32_t uid) override;
  ::android::binder::Status setForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig config) override;
  ::android::binder::Status getForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig* _aidl_return) override;
  ::android::binder::Status getOutput(::android::media::audio::common::AudioStreamType stream, int32_t* _aidl_return) override;
  ::android::binder::Status getOutputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfig& config, int32_t flags, const ::std::vector<int32_t>& selectedDeviceIds, ::android::media::GetOutputForAttrResponse* _aidl_return) override;
  ::android::binder::Status startOutput(int32_t portId, ::android::media::StartOutputResponse* _aidl_return) override;
  ::android::binder::Status stopOutput(int32_t portId) override;
  ::android::binder::Status releaseOutput(int32_t portId) override;
  ::android::binder::Status forceReleaseDirectOutput(int32_t output) override;
  ::android::binder::Status getInputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t input, int32_t riid, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfigBase& config, int32_t flags, int32_t selectedDeviceId, ::android::media::GetInputForAttrResponse* _aidl_return) override;
  ::android::binder::Status startInput(int32_t portId) override;
  ::android::binder::Status stopInput(int32_t portId) override;
  ::android::binder::Status releaseInput(int32_t portId) override;
  ::android::binder::Status setDeviceAbsoluteVolumeEnabled(const ::android::media::audio::common::AudioDevice& device, bool enabled, ::android::media::audio::common::AudioStreamType streamToDriveAbs) override;
  ::android::binder::Status initStreamVolume(::android::media::audio::common::AudioStreamType stream, int32_t indexMin, int32_t indexMax) override;
  ::android::binder::Status setStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override;
  ::android::binder::Status getStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override;
  ::android::binder::Status setVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override;
  ::android::binder::Status getVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override;
  ::android::binder::Status getMaxVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) override;
  ::android::binder::Status getMinVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) override;
  ::android::binder::Status getMaxVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) override;
  ::android::binder::Status getMinVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) override;
  ::android::binder::Status setMaxVolumeIndexForGroup(int32_t groupId, int32_t maxIndex) override;
  ::android::binder::Status setMinVolumeIndexForGroup(int32_t groupId, int32_t minIndex) override;
  ::android::binder::Status setVolumeIndexForGroup(int32_t groupId, int32_t uid, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override;
  ::android::binder::Status getVolumeIndexForGroup(int32_t groupId, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override;
  ::android::binder::Status getStrategyForStream(::android::media::audio::common::AudioStreamType stream, int32_t uid, int32_t* _aidl_return) override;
  ::android::binder::Status getDevicesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, bool forVolume, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override;
  ::android::binder::Status getOutputForEffect(const ::android::media::EffectDescriptor& desc, int32_t* _aidl_return) override;
  ::android::binder::Status registerEffect(const ::android::media::EffectDescriptor& desc, int32_t io, int32_t strategy, int32_t session, int32_t id) override;
  ::android::binder::Status unregisterEffect(int32_t id) override;
  ::android::binder::Status setEffectEnabled(int32_t id, bool enabled) override;
  ::android::binder::Status moveEffectsToIo(const ::std::vector<int32_t>& ids, int32_t io) override;
  ::android::binder::Status isStreamActive(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) override;
  ::android::binder::Status isStreamActiveRemotely(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) override;
  ::android::binder::Status isSourceActive(::android::media::audio::common::AudioSource source, bool* _aidl_return) override;
  ::android::binder::Status queryDefaultPreProcessing(int32_t audioSession, ::android::media::audio::common::Int* count, ::std::vector<::android::media::EffectDescriptor>* _aidl_return) override;
  ::android::binder::Status addSourceDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioSource source, int32_t* _aidl_return) override;
  ::android::binder::Status addStreamDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioUsage usage, int32_t* _aidl_return) override;
  ::android::binder::Status removeSourceDefaultEffect(int32_t id) override;
  ::android::binder::Status removeStreamDefaultEffect(int32_t id) override;
  ::android::binder::Status setSupportedSystemUsages(const ::std::vector<::android::media::audio::common::AudioUsage>& systemUsages) override;
  ::android::binder::Status setAllowedCapturePolicy(int32_t uid, int32_t capturePolicy) override;
  ::android::binder::Status getOffloadSupport(const ::android::media::audio::common::AudioOffloadInfo& info, ::android::media::AudioOffloadMode* _aidl_return) override;
  ::android::binder::Status isDirectOutputSupported(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, bool* _aidl_return) override;
  ::android::binder::Status listAudioPorts(::android::media::AudioPortRole role, ::android::media::AudioPortType type, ::std::vector<::android::media::AudioPortFw>* ports, int32_t* _aidl_return) override;
  ::android::binder::Status listDeclaredDevicePorts(::android::media::AudioPortRole role, ::std::vector<::android::media::AudioPortFw>* _aidl_return) override;
  ::android::binder::Status getAudioPort(int32_t portId, ::android::media::AudioPortFw* _aidl_return) override;
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t handle, int32_t* _aidl_return) override;
  ::android::binder::Status releaseAudioPatch(int32_t handle) override;
  ::android::binder::Status listAudioPatches(::std::vector<::android::media::AudioPatchFw>* patches, int32_t* _aidl_return) override;
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) override;
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioPolicyServiceClient>& client) override;
  ::android::binder::Status setAudioPortCallbacksEnabled(bool enabled) override;
  ::android::binder::Status setAudioVolumeGroupCallbacksEnabled(bool enabled) override;
  ::android::binder::Status acquireSoundTriggerSession(::android::media::SoundTriggerSession* _aidl_return) override;
  ::android::binder::Status releaseSoundTriggerSession(int32_t session) override;
  ::android::binder::Status getPhoneState(::android::media::audio::common::AudioMode* _aidl_return) override;
  ::android::binder::Status registerPolicyMixes(const ::std::vector<::android::media::AudioMix>& mixes, bool registration) override;
  ::android::binder::Status getRegisteredPolicyMixes(::std::vector<::android::media::AudioMix>* _aidl_return) override;
  ::android::binder::Status updatePolicyMixes(const ::std::vector<::android::media::AudioMixUpdate>& updates) override;
  ::android::binder::Status setUidDeviceAffinities(int32_t uid, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status removeUidDeviceAffinities(int32_t uid) override;
  ::android::binder::Status setUserIdDeviceAffinities(int32_t userId, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status removeUserIdDeviceAffinities(int32_t userId) override;
  ::android::binder::Status startAudioSource(const ::android::media::AudioPortConfigFw& source, const ::android::media::audio::common::AudioAttributes& attributes, int32_t* _aidl_return) override;
  ::android::binder::Status stopAudioSource(int32_t portId) override;
  ::android::binder::Status setMasterMono(bool mono) override;
  ::android::binder::Status getMasterMono(bool* _aidl_return) override;
  ::android::binder::Status getStreamVolumeDB(::android::media::audio::common::AudioStreamType stream, int32_t index, const ::android::media::audio::common::AudioDeviceDescription& device, float* _aidl_return) override;
  ::android::binder::Status getSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats, ::std::vector<bool>* formatsEnabled) override;
  ::android::binder::Status getReportedSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats) override;
  ::android::binder::Status getHwOffloadFormatsSupportedForBluetoothMedia(const ::android::media::audio::common::AudioDeviceDescription& device, ::std::vector<::android::media::audio::common::AudioFormatDescription>* _aidl_return) override;
  ::android::binder::Status setSurroundFormatEnabled(const ::android::media::audio::common::AudioFormatDescription& audioFormat, bool enabled) override;
  ::android::binder::Status setAssistantServicesUids(const ::std::vector<int32_t>& uids) override;
  ::android::binder::Status setActiveAssistantServicesUids(const ::std::vector<int32_t>& activeUids) override;
  ::android::binder::Status setA11yServicesUids(const ::std::vector<int32_t>& uids) override;
  ::android::binder::Status setCurrentImeUid(int32_t uid) override;
  ::android::binder::Status isHapticPlaybackSupported(bool* _aidl_return) override;
  ::android::binder::Status isUltrasoundSupported(bool* _aidl_return) override;
  ::android::binder::Status isHotwordStreamSupported(bool lookbackAudio, bool* _aidl_return) override;
  ::android::binder::Status getAttributesForStreamType(::android::media::audio::common::AudioStreamType stream, ::android::media::audio::common::AudioAttributes* _aidl_return) override;
  ::android::binder::Status getStreamTypeForAttributes(const ::android::media::audio::common::AudioAttributes& attributes, ::android::media::audio::common::AudioStreamType* _aidl_return) override;
  ::android::binder::Status listAudioProductStrategies(::std::vector<::android::media::AudioProductStrategy>* _aidl_return) override;
  ::android::binder::Status setProductStrategiesZoneIdForUserId(int32_t userId, int32_t zoneId) override;
  ::android::binder::Status resetProductStrategiesZoneIdForUserId(int32_t userId) override;
  ::android::binder::Status getProductStrategyFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) override;
  ::android::binder::Status listAudioVolumeGroups(::std::vector<::android::media::AudioVolumeGroup>* _aidl_return) override;
  ::android::binder::Status getVolumeGroupFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) override;
  ::android::binder::Status setRttEnabled(bool enabled) override;
  ::android::binder::Status isCallScreenModeSupported(bool* _aidl_return) override;
  ::android::binder::Status setDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status removeDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status clearDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role) override;
  ::android::binder::Status getDevicesForRoleAndStrategy(int32_t strategy, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override;
  ::android::binder::Status setDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status addDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status removeDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override;
  ::android::binder::Status clearDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role) override;
  ::android::binder::Status getDevicesForRoleAndCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override;
  ::android::binder::Status registerSoundTriggerCaptureStateListener(const ::android::sp<::android::media::ICaptureStateListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status getSpatializer(const ::android::sp<::android::media::INativeSpatializerCallback>& callback, ::android::media::GetSpatializerResponse* _aidl_return) override;
  ::android::binder::Status canBeSpatialized(const ::std::optional<::android::media::audio::common::AudioAttributes>& attr, const ::std::optional<::android::media::audio::common::AudioConfig>& config, const ::std::vector<::android::media::audio::common::AudioDevice>& devices, bool* _aidl_return) override;
  ::android::binder::Status getDirectPlaybackSupport(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, const ::android::media::audio::common::AudioConfig& config, ::android::media::AudioDirectMode* _aidl_return) override;
  ::android::binder::Status getDirectProfilesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, ::std::vector<::android::media::audio::common::AudioProfile>* _aidl_return) override;
  ::android::binder::Status getSupportedMixerAttributes(int32_t portId, ::std::vector<::android::media::AudioMixerAttributesInternal>* _aidl_return) override;
  ::android::binder::Status setPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, const ::android::media::AudioMixerAttributesInternal& mixerAttr) override;
  ::android::binder::Status getPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, ::std::optional<::android::media::AudioMixerAttributesInternal>* _aidl_return) override;
  ::android::binder::Status clearPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid) override;
  ::android::binder::Status getPermissionController(::android::sp<::com::android::media::permission::INativePermissionController>* _aidl_return) override;
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) override;
  ::android::binder::Status getMmapPolicyForDevice(::android::media::audio::common::AudioMMapPolicyType policyType, ::android::media::audio::common::AudioMMapPolicyInfo* policyInfo) override;
  ::android::binder::Status setHardeningOverride(::android::media::IAudioPolicyService::HardeningOverride hardeningOverride) override;
  ::android::binder::Status getFlushFromFrameSupport(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, int32_t uid, int32_t flags, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) override;
  ::android::binder::Status useMmapForPcmOffload(bool* _aidl_return) override;
};  // class BpAudioPolicyService
}  // namespace media
}  // namespace android
