/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/IAudioPolicyService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioPolicyService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/content/AttributionSourceState.h>
#include <android/media/AudioDirectMode.h>
#include <android/media/AudioMix.h>
#include <android/media/AudioMixUpdate.h>
#include <android/media/AudioMixerAttributesInternal.h>
#include <android/media/AudioOffloadMode.h>
#include <android/media/AudioPatchFw.h>
#include <android/media/AudioPolicyDeviceState.h>
#include <android/media/AudioPolicyForceUse.h>
#include <android/media/AudioPolicyForcedConfig.h>
#include <android/media/AudioPortConfigFw.h>
#include <android/media/AudioPortFw.h>
#include <android/media/AudioPortRole.h>
#include <android/media/AudioPortType.h>
#include <android/media/AudioProductStrategy.h>
#include <android/media/AudioVolumeGroup.h>
#include <android/media/DeviceRole.h>
#include <android/media/EffectDescriptor.h>
#include <android/media/GetInputForAttrResponse.h>
#include <android/media/GetOutputForAttrResponse.h>
#include <android/media/GetSpatializerResponse.h>
#include <android/media/IAudioPolicyService.h>
#include <android/media/IAudioPolicyServiceClient.h>
#include <android/media/ICaptureStateListener.h>
#include <android/media/INativeSpatializerCallback.h>
#include <android/media/SoundTriggerSession.h>
#include <android/media/StartOutputResponse.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioConfig.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioDevice.h>
#include <android/media/audio/common/AudioDeviceDescription.h>
#include <android/media/audio/common/AudioFormatDescription.h>
#include <android/media/audio/common/AudioMMapPolicyInfo.h>
#include <android/media/audio/common/AudioMMapPolicyType.h>
#include <android/media/audio/common/AudioMode.h>
#include <android/media/audio/common/AudioOffloadInfo.h>
#include <android/media/audio/common/AudioPort.h>
#include <android/media/audio/common/AudioProfile.h>
#include <android/media/audio/common/AudioSource.h>
#include <android/media/audio/common/AudioStreamType.h>
#include <android/media/audio/common/AudioUsage.h>
#include <android/media/audio/common/AudioUuid.h>
#include <android/media/audio/common/FlushFromFrameSupport.h>
#include <android/media/audio/common/Int.h>
#include <array>
#include <binder/Enums.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <com/android/media/permission/INativePermissionController.h>
#include <cstdint>
#include <optional>
#include <string>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::content {
class AttributionSourceState;
}  // namespace android::content
namespace android::media {
class AudioMix;
class AudioMixUpdate;
class AudioMixerAttributesInternal;
class AudioPatchFw;
class AudioPortConfigFw;
class AudioPortFw;
class AudioProductStrategy;
class AudioVolumeGroup;
class EffectDescriptor;
class GetInputForAttrResponse;
class GetOutputForAttrResponse;
class GetSpatializerResponse;
class IAudioPolicyServiceClient;
class ICaptureStateListener;
class INativeSpatializerCallback;
class SoundTriggerSession;
class StartOutputResponse;
}  // namespace android::media
namespace android::media::audio::common {
class AudioAttributes;
class AudioConfig;
class AudioConfigBase;
class AudioDevice;
class AudioDeviceDescription;
class AudioFormatDescription;
class AudioMMapPolicyInfo;
class AudioOffloadInfo;
class AudioPort;
class AudioProfile;
class AudioUuid;
class Int;
}  // namespace android::media::audio::common
namespace com::android::media::permission {
class INativePermissionController;
}  // namespace com::android::media::permission
namespace android {
namespace media {
class LIBBINDER_EXPORTED IAudioPolicyServiceDelegator;

class LIBBINDER_EXPORTED IAudioPolicyService : public ::android::IInterface {
public:
  typedef IAudioPolicyServiceDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AudioPolicyService)
  enum class HardeningOverride : int8_t {
    DEFAULT = 0,
    DISABLE = 1,
    ENABLE = 2,
    THROW = 3,
  };
  virtual ::android::binder::Status onNewAudioModulesAvailable() = 0;
  virtual ::android::binder::Status setDeviceConnectionState(::android::media::AudioPolicyDeviceState state, const ::android::media::audio::common::AudioPort& port, const ::android::media::audio::common::AudioFormatDescription& encodedFormat, bool deviceSwitch) = 0;
  virtual ::android::binder::Status getDeviceConnectionState(const ::android::media::audio::common::AudioDevice& device, ::android::media::AudioPolicyDeviceState* _aidl_return) = 0;
  virtual ::android::binder::Status handleDeviceConfigChange(const ::android::media::audio::common::AudioDevice& device, const ::std::string& deviceName, const ::android::media::audio::common::AudioFormatDescription& encodedFormat) = 0;
  virtual ::android::binder::Status setPhoneState(::android::media::audio::common::AudioMode state, int32_t uid) = 0;
  virtual ::android::binder::Status setForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig config) = 0;
  virtual ::android::binder::Status getForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig* _aidl_return) = 0;
  virtual ::android::binder::Status getOutput(::android::media::audio::common::AudioStreamType stream, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getOutputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfig& config, int32_t flags, const ::std::vector<int32_t>& selectedDeviceIds, ::android::media::GetOutputForAttrResponse* _aidl_return) = 0;
  virtual ::android::binder::Status startOutput(int32_t portId, ::android::media::StartOutputResponse* _aidl_return) = 0;
  virtual ::android::binder::Status stopOutput(int32_t portId) = 0;
  virtual ::android::binder::Status releaseOutput(int32_t portId) = 0;
  virtual ::android::binder::Status forceReleaseDirectOutput(int32_t output) = 0;
  virtual ::android::binder::Status getInputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t input, int32_t riid, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfigBase& config, int32_t flags, int32_t selectedDeviceId, ::android::media::GetInputForAttrResponse* _aidl_return) = 0;
  virtual ::android::binder::Status startInput(int32_t portId) = 0;
  virtual ::android::binder::Status stopInput(int32_t portId) = 0;
  virtual ::android::binder::Status releaseInput(int32_t portId) = 0;
  virtual ::android::binder::Status setDeviceAbsoluteVolumeEnabled(const ::android::media::audio::common::AudioDevice& device, bool enabled, ::android::media::audio::common::AudioStreamType streamToDriveAbs) = 0;
  virtual ::android::binder::Status initStreamVolume(::android::media::audio::common::AudioStreamType stream, int32_t indexMin, int32_t indexMax) = 0;
  virtual ::android::binder::Status setStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) = 0;
  virtual ::android::binder::Status getStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) = 0;
  virtual ::android::binder::Status getVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getMaxVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getMinVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getMaxVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getMinVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setMaxVolumeIndexForGroup(int32_t groupId, int32_t maxIndex) = 0;
  virtual ::android::binder::Status setMinVolumeIndexForGroup(int32_t groupId, int32_t minIndex) = 0;
  virtual ::android::binder::Status setVolumeIndexForGroup(int32_t groupId, int32_t uid, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) = 0;
  virtual ::android::binder::Status getVolumeIndexForGroup(int32_t groupId, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getStrategyForStream(::android::media::audio::common::AudioStreamType stream, int32_t uid, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getDevicesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, bool forVolume, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) = 0;
  virtual ::android::binder::Status getOutputForEffect(const ::android::media::EffectDescriptor& desc, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status registerEffect(const ::android::media::EffectDescriptor& desc, int32_t io, int32_t strategy, int32_t session, int32_t id) = 0;
  virtual ::android::binder::Status unregisterEffect(int32_t id) = 0;
  virtual ::android::binder::Status setEffectEnabled(int32_t id, bool enabled) = 0;
  virtual ::android::binder::Status moveEffectsToIo(const ::std::vector<int32_t>& ids, int32_t io) = 0;
  virtual ::android::binder::Status isStreamActive(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) = 0;
  virtual ::android::binder::Status isStreamActiveRemotely(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) = 0;
  virtual ::android::binder::Status isSourceActive(::android::media::audio::common::AudioSource source, bool* _aidl_return) = 0;
  virtual ::android::binder::Status queryDefaultPreProcessing(int32_t audioSession, ::android::media::audio::common::Int* count, ::std::vector<::android::media::EffectDescriptor>* _aidl_return) = 0;
  virtual ::android::binder::Status addSourceDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioSource source, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status addStreamDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioUsage usage, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status removeSourceDefaultEffect(int32_t id) = 0;
  virtual ::android::binder::Status removeStreamDefaultEffect(int32_t id) = 0;
  virtual ::android::binder::Status setSupportedSystemUsages(const ::std::vector<::android::media::audio::common::AudioUsage>& systemUsages) = 0;
  virtual ::android::binder::Status setAllowedCapturePolicy(int32_t uid, int32_t capturePolicy) = 0;
  virtual ::android::binder::Status getOffloadSupport(const ::android::media::audio::common::AudioOffloadInfo& info, ::android::media::AudioOffloadMode* _aidl_return) = 0;
  virtual ::android::binder::Status isDirectOutputSupported(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, bool* _aidl_return) = 0;
  virtual ::android::binder::Status listAudioPorts(::android::media::AudioPortRole role, ::android::media::AudioPortType type, ::std::vector<::android::media::AudioPortFw>* ports, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status listDeclaredDevicePorts(::android::media::AudioPortRole role, ::std::vector<::android::media::AudioPortFw>* _aidl_return) = 0;
  virtual ::android::binder::Status getAudioPort(int32_t portId, ::android::media::AudioPortFw* _aidl_return) = 0;
  virtual ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t handle, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status releaseAudioPatch(int32_t handle) = 0;
  virtual ::android::binder::Status listAudioPatches(::std::vector<::android::media::AudioPatchFw>* patches, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) = 0;
  virtual ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioPolicyServiceClient>& client) = 0;
  virtual ::android::binder::Status setAudioPortCallbacksEnabled(bool enabled) = 0;
  virtual ::android::binder::Status setAudioVolumeGroupCallbacksEnabled(bool enabled) = 0;
  virtual ::android::binder::Status acquireSoundTriggerSession(::android::media::SoundTriggerSession* _aidl_return) = 0;
  virtual ::android::binder::Status releaseSoundTriggerSession(int32_t session) = 0;
  virtual ::android::binder::Status getPhoneState(::android::media::audio::common::AudioMode* _aidl_return) = 0;
  virtual ::android::binder::Status registerPolicyMixes(const ::std::vector<::android::media::AudioMix>& mixes, bool registration) = 0;
  virtual ::android::binder::Status getRegisteredPolicyMixes(::std::vector<::android::media::AudioMix>* _aidl_return) = 0;
  virtual ::android::binder::Status updatePolicyMixes(const ::std::vector<::android::media::AudioMixUpdate>& updates) = 0;
  virtual ::android::binder::Status setUidDeviceAffinities(int32_t uid, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status removeUidDeviceAffinities(int32_t uid) = 0;
  virtual ::android::binder::Status setUserIdDeviceAffinities(int32_t userId, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status removeUserIdDeviceAffinities(int32_t userId) = 0;
  virtual ::android::binder::Status startAudioSource(const ::android::media::AudioPortConfigFw& source, const ::android::media::audio::common::AudioAttributes& attributes, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status stopAudioSource(int32_t portId) = 0;
  virtual ::android::binder::Status setMasterMono(bool mono) = 0;
  virtual ::android::binder::Status getMasterMono(bool* _aidl_return) = 0;
  virtual ::android::binder::Status getStreamVolumeDB(::android::media::audio::common::AudioStreamType stream, int32_t index, const ::android::media::audio::common::AudioDeviceDescription& device, float* _aidl_return) = 0;
  virtual ::android::binder::Status getSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats, ::std::vector<bool>* formatsEnabled) = 0;
  virtual ::android::binder::Status getReportedSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats) = 0;
  virtual ::android::binder::Status getHwOffloadFormatsSupportedForBluetoothMedia(const ::android::media::audio::common::AudioDeviceDescription& device, ::std::vector<::android::media::audio::common::AudioFormatDescription>* _aidl_return) = 0;
  virtual ::android::binder::Status setSurroundFormatEnabled(const ::android::media::audio::common::AudioFormatDescription& audioFormat, bool enabled) = 0;
  virtual ::android::binder::Status setAssistantServicesUids(const ::std::vector<int32_t>& uids) = 0;
  virtual ::android::binder::Status setActiveAssistantServicesUids(const ::std::vector<int32_t>& activeUids) = 0;
  virtual ::android::binder::Status setA11yServicesUids(const ::std::vector<int32_t>& uids) = 0;
  virtual ::android::binder::Status setCurrentImeUid(int32_t uid) = 0;
  virtual ::android::binder::Status isHapticPlaybackSupported(bool* _aidl_return) = 0;
  virtual ::android::binder::Status isUltrasoundSupported(bool* _aidl_return) = 0;
  virtual ::android::binder::Status isHotwordStreamSupported(bool lookbackAudio, bool* _aidl_return) = 0;
  virtual ::android::binder::Status getAttributesForStreamType(::android::media::audio::common::AudioStreamType stream, ::android::media::audio::common::AudioAttributes* _aidl_return) = 0;
  virtual ::android::binder::Status getStreamTypeForAttributes(const ::android::media::audio::common::AudioAttributes& attributes, ::android::media::audio::common::AudioStreamType* _aidl_return) = 0;
  virtual ::android::binder::Status listAudioProductStrategies(::std::vector<::android::media::AudioProductStrategy>* _aidl_return) = 0;
  virtual ::android::binder::Status setProductStrategiesZoneIdForUserId(int32_t userId, int32_t zoneId) = 0;
  virtual ::android::binder::Status resetProductStrategiesZoneIdForUserId(int32_t userId) = 0;
  virtual ::android::binder::Status getProductStrategyFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status listAudioVolumeGroups(::std::vector<::android::media::AudioVolumeGroup>* _aidl_return) = 0;
  virtual ::android::binder::Status getVolumeGroupFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setRttEnabled(bool enabled) = 0;
  virtual ::android::binder::Status isCallScreenModeSupported(bool* _aidl_return) = 0;
  virtual ::android::binder::Status setDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status removeDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status clearDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role) = 0;
  virtual ::android::binder::Status getDevicesForRoleAndStrategy(int32_t strategy, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) = 0;
  virtual ::android::binder::Status setDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status addDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status removeDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) = 0;
  virtual ::android::binder::Status clearDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role) = 0;
  virtual ::android::binder::Status getDevicesForRoleAndCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) = 0;
  virtual ::android::binder::Status registerSoundTriggerCaptureStateListener(const ::android::sp<::android::media::ICaptureStateListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status getSpatializer(const ::android::sp<::android::media::INativeSpatializerCallback>& callback, ::android::media::GetSpatializerResponse* _aidl_return) = 0;
  virtual ::android::binder::Status canBeSpatialized(const ::std::optional<::android::media::audio::common::AudioAttributes>& attr, const ::std::optional<::android::media::audio::common::AudioConfig>& config, const ::std::vector<::android::media::audio::common::AudioDevice>& devices, bool* _aidl_return) = 0;
  virtual ::android::binder::Status getDirectPlaybackSupport(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, const ::android::media::audio::common::AudioConfig& config, ::android::media::AudioDirectMode* _aidl_return) = 0;
  virtual ::android::binder::Status getDirectProfilesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, ::std::vector<::android::media::audio::common::AudioProfile>* _aidl_return) = 0;
  virtual ::android::binder::Status getSupportedMixerAttributes(int32_t portId, ::std::vector<::android::media::AudioMixerAttributesInternal>* _aidl_return) = 0;
  virtual ::android::binder::Status setPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, const ::android::media::AudioMixerAttributesInternal& mixerAttr) = 0;
  virtual ::android::binder::Status getPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, ::std::optional<::android::media::AudioMixerAttributesInternal>* _aidl_return) = 0;
  virtual ::android::binder::Status clearPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid) = 0;
  virtual ::android::binder::Status getPermissionController(::android::sp<::com::android::media::permission::INativePermissionController>* _aidl_return) = 0;
  virtual ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) = 0;
  virtual ::android::binder::Status getMmapPolicyForDevice(::android::media::audio::common::AudioMMapPolicyType policyType, ::android::media::audio::common::AudioMMapPolicyInfo* policyInfo) = 0;
  virtual ::android::binder::Status setHardeningOverride(::android::media::IAudioPolicyService::HardeningOverride hardeningOverride) = 0;
  virtual ::android::binder::Status getFlushFromFrameSupport(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, int32_t uid, int32_t flags, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) = 0;
  virtual ::android::binder::Status useMmapForPcmOffload(bool* _aidl_return) = 0;
};  // class IAudioPolicyService

class LIBBINDER_EXPORTED IAudioPolicyServiceDefault : public IAudioPolicyService {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onNewAudioModulesAvailable() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDeviceConnectionState(::android::media::AudioPolicyDeviceState /*state*/, const ::android::media::audio::common::AudioPort& /*port*/, const ::android::media::audio::common::AudioFormatDescription& /*encodedFormat*/, bool /*deviceSwitch*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDeviceConnectionState(const ::android::media::audio::common::AudioDevice& /*device*/, ::android::media::AudioPolicyDeviceState* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status handleDeviceConfigChange(const ::android::media::audio::common::AudioDevice& /*device*/, const ::std::string& /*deviceName*/, const ::android::media::audio::common::AudioFormatDescription& /*encodedFormat*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPhoneState(::android::media::audio::common::AudioMode /*state*/, int32_t /*uid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setForceUse(::android::media::AudioPolicyForceUse /*usage*/, ::android::media::AudioPolicyForcedConfig /*config*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getForceUse(::android::media::AudioPolicyForceUse /*usage*/, ::android::media::AudioPolicyForcedConfig* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getOutput(::android::media::audio::common::AudioStreamType /*stream*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getOutputForAttr(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*session*/, const ::android::content::AttributionSourceState& /*attributionSource*/, const ::android::media::audio::common::AudioConfig& /*config*/, int32_t /*flags*/, const ::std::vector<int32_t>& /*selectedDeviceIds*/, ::android::media::GetOutputForAttrResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status startOutput(int32_t /*portId*/, ::android::media::StartOutputResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stopOutput(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseOutput(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status forceReleaseDirectOutput(int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getInputForAttr(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*input*/, int32_t /*riid*/, int32_t /*session*/, const ::android::content::AttributionSourceState& /*attributionSource*/, const ::android::media::audio::common::AudioConfigBase& /*config*/, int32_t /*flags*/, int32_t /*selectedDeviceId*/, ::android::media::GetInputForAttrResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status startInput(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stopInput(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseInput(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDeviceAbsoluteVolumeEnabled(const ::android::media::audio::common::AudioDevice& /*device*/, bool /*enabled*/, ::android::media::audio::common::AudioStreamType /*streamToDriveAbs*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status initStreamVolume(::android::media::audio::common::AudioStreamType /*stream*/, int32_t /*indexMin*/, int32_t /*indexMax*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setStreamVolumeIndex(::android::media::audio::common::AudioStreamType /*stream*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t /*index*/, bool /*muted*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getStreamVolumeIndex(::android::media::audio::common::AudioStreamType /*stream*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t /*index*/, bool /*muted*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMaxVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMinVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMaxVolumeIndexForGroup(int32_t /*groupId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMinVolumeIndexForGroup(int32_t /*groupId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMaxVolumeIndexForGroup(int32_t /*groupId*/, int32_t /*maxIndex*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMinVolumeIndexForGroup(int32_t /*groupId*/, int32_t /*minIndex*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setVolumeIndexForGroup(int32_t /*groupId*/, int32_t /*uid*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t /*index*/, bool /*muted*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getVolumeIndexForGroup(int32_t /*groupId*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getStrategyForStream(::android::media::audio::common::AudioStreamType /*stream*/, int32_t /*uid*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDevicesForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*uid*/, bool /*forVolume*/, ::std::vector<::android::media::audio::common::AudioDevice>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getOutputForEffect(const ::android::media::EffectDescriptor& /*desc*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerEffect(const ::android::media::EffectDescriptor& /*desc*/, int32_t /*io*/, int32_t /*strategy*/, int32_t /*session*/, int32_t /*id*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status unregisterEffect(int32_t /*id*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setEffectEnabled(int32_t /*id*/, bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status moveEffectsToIo(const ::std::vector<int32_t>& /*ids*/, int32_t /*io*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isStreamActive(::android::media::audio::common::AudioStreamType /*stream*/, int32_t /*inPastMs*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isStreamActiveRemotely(::android::media::audio::common::AudioStreamType /*stream*/, int32_t /*inPastMs*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isSourceActive(::android::media::audio::common::AudioSource /*source*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status queryDefaultPreProcessing(int32_t /*audioSession*/, ::android::media::audio::common::Int* /*count*/, ::std::vector<::android::media::EffectDescriptor>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status addSourceDefaultEffect(const ::android::media::audio::common::AudioUuid& /*type*/, const ::std::string& /*opPackageName*/, const ::android::media::audio::common::AudioUuid& /*uuid*/, int32_t /*priority*/, ::android::media::audio::common::AudioSource /*source*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status addStreamDefaultEffect(const ::android::media::audio::common::AudioUuid& /*type*/, const ::std::string& /*opPackageName*/, const ::android::media::audio::common::AudioUuid& /*uuid*/, int32_t /*priority*/, ::android::media::audio::common::AudioUsage /*usage*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeSourceDefaultEffect(int32_t /*id*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeStreamDefaultEffect(int32_t /*id*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setSupportedSystemUsages(const ::std::vector<::android::media::audio::common::AudioUsage>& /*systemUsages*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAllowedCapturePolicy(int32_t /*uid*/, int32_t /*capturePolicy*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getOffloadSupport(const ::android::media::audio::common::AudioOffloadInfo& /*info*/, ::android::media::AudioOffloadMode* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isDirectOutputSupported(const ::android::media::audio::common::AudioConfigBase& /*config*/, const ::android::media::audio::common::AudioAttributes& /*attributes*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listAudioPorts(::android::media::AudioPortRole /*role*/, ::android::media::AudioPortType /*type*/, ::std::vector<::android::media::AudioPortFw>* /*ports*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listDeclaredDevicePorts(::android::media::AudioPortRole /*role*/, ::std::vector<::android::media::AudioPortFw>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioPort(int32_t /*portId*/, ::android::media::AudioPortFw* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& /*patch*/, int32_t /*handle*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseAudioPatch(int32_t /*handle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listAudioPatches(::std::vector<::android::media::AudioPatchFw>* /*patches*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& /*config*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioPolicyServiceClient>& /*client*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioPortCallbacksEnabled(bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioVolumeGroupCallbacksEnabled(bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status acquireSoundTriggerSession(::android::media::SoundTriggerSession* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseSoundTriggerSession(int32_t /*session*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPhoneState(::android::media::audio::common::AudioMode* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerPolicyMixes(const ::std::vector<::android::media::AudioMix>& /*mixes*/, bool /*registration*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getRegisteredPolicyMixes(::std::vector<::android::media::AudioMix>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status updatePolicyMixes(const ::std::vector<::android::media::AudioMixUpdate>& /*updates*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setUidDeviceAffinities(int32_t /*uid*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeUidDeviceAffinities(int32_t /*uid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setUserIdDeviceAffinities(int32_t /*userId*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeUserIdDeviceAffinities(int32_t /*userId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status startAudioSource(const ::android::media::AudioPortConfigFw& /*source*/, const ::android::media::audio::common::AudioAttributes& /*attributes*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stopAudioSource(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setMasterMono(bool /*mono*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMasterMono(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getStreamVolumeDB(::android::media::audio::common::AudioStreamType /*stream*/, int32_t /*index*/, const ::android::media::audio::common::AudioDeviceDescription& /*device*/, float* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getSurroundFormats(::android::media::audio::common::Int* /*count*/, ::std::vector<::android::media::audio::common::AudioFormatDescription>* /*formats*/, ::std::vector<bool>* /*formatsEnabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getReportedSurroundFormats(::android::media::audio::common::Int* /*count*/, ::std::vector<::android::media::audio::common::AudioFormatDescription>* /*formats*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getHwOffloadFormatsSupportedForBluetoothMedia(const ::android::media::audio::common::AudioDeviceDescription& /*device*/, ::std::vector<::android::media::audio::common::AudioFormatDescription>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setSurroundFormatEnabled(const ::android::media::audio::common::AudioFormatDescription& /*audioFormat*/, bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAssistantServicesUids(const ::std::vector<int32_t>& /*uids*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setActiveAssistantServicesUids(const ::std::vector<int32_t>& /*activeUids*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setA11yServicesUids(const ::std::vector<int32_t>& /*uids*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setCurrentImeUid(int32_t /*uid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isHapticPlaybackSupported(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isUltrasoundSupported(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isHotwordStreamSupported(bool /*lookbackAudio*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAttributesForStreamType(::android::media::audio::common::AudioStreamType /*stream*/, ::android::media::audio::common::AudioAttributes* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getStreamTypeForAttributes(const ::android::media::audio::common::AudioAttributes& /*attributes*/, ::android::media::audio::common::AudioStreamType* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listAudioProductStrategies(::std::vector<::android::media::AudioProductStrategy>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setProductStrategiesZoneIdForUserId(int32_t /*userId*/, int32_t /*zoneId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status resetProductStrategiesZoneIdForUserId(int32_t /*userId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getProductStrategyFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& /*aa*/, bool /*fallbackOnDefault*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status listAudioVolumeGroups(::std::vector<::android::media::AudioVolumeGroup>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getVolumeGroupFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& /*aa*/, bool /*fallbackOnDefault*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setRttEnabled(bool /*enabled*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status isCallScreenModeSupported(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDevicesRoleForStrategy(int32_t /*strategy*/, ::android::media::DeviceRole /*role*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeDevicesRoleForStrategy(int32_t /*strategy*/, ::android::media::DeviceRole /*role*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status clearDevicesRoleForStrategy(int32_t /*strategy*/, ::android::media::DeviceRole /*role*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDevicesForRoleAndStrategy(int32_t /*strategy*/, ::android::media::DeviceRole /*role*/, ::std::vector<::android::media::audio::common::AudioDevice>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource /*audioSource*/, ::android::media::DeviceRole /*role*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status addDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource /*audioSource*/, ::android::media::DeviceRole /*role*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status removeDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource /*audioSource*/, ::android::media::DeviceRole /*role*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status clearDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource /*audioSource*/, ::android::media::DeviceRole /*role*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDevicesForRoleAndCapturePreset(::android::media::audio::common::AudioSource /*audioSource*/, ::android::media::DeviceRole /*role*/, ::std::vector<::android::media::audio::common::AudioDevice>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerSoundTriggerCaptureStateListener(const ::android::sp<::android::media::ICaptureStateListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getSpatializer(const ::android::sp<::android::media::INativeSpatializerCallback>& /*callback*/, ::android::media::GetSpatializerResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status canBeSpatialized(const ::std::optional<::android::media::audio::common::AudioAttributes>& /*attr*/, const ::std::optional<::android::media::audio::common::AudioConfig>& /*config*/, const ::std::vector<::android::media::audio::common::AudioDevice>& /*devices*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDirectPlaybackSupport(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*uid*/, const ::android::media::audio::common::AudioConfig& /*config*/, ::android::media::AudioDirectMode* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDirectProfilesForAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*uid*/, ::std::vector<::android::media::audio::common::AudioProfile>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getSupportedMixerAttributes(int32_t /*portId*/, ::std::vector<::android::media::AudioMixerAttributesInternal>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*portId*/, int32_t /*uid*/, const ::android::media::AudioMixerAttributesInternal& /*mixerAttr*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*portId*/, int32_t /*uid*/, ::std::optional<::android::media::AudioMixerAttributesInternal>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status clearPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*portId*/, int32_t /*uid*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPermissionController(::android::sp<::com::android::media::permission::INativePermissionController>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType /*policyType*/, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMmapPolicyForDevice(::android::media::audio::common::AudioMMapPolicyType /*policyType*/, ::android::media::audio::common::AudioMMapPolicyInfo* /*policyInfo*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setHardeningOverride(::android::media::IAudioPolicyService::HardeningOverride /*hardeningOverride*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getFlushFromFrameSupport(const ::android::media::audio::common::AudioConfigBase& /*config*/, const ::android::media::audio::common::AudioAttributes& /*attributes*/, int32_t /*uid*/, int32_t /*flags*/, ::android::media::audio::common::FlushFromFrameSupport* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status useMmapForPcmOffload(bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAudioPolicyServiceDefault
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(IAudioPolicyService::HardeningOverride val) {
  switch(val) {
  case IAudioPolicyService::HardeningOverride::DEFAULT:
    return "DEFAULT";
  case IAudioPolicyService::HardeningOverride::DISABLE:
    return "DISABLE";
  case IAudioPolicyService::HardeningOverride::ENABLE:
    return "ENABLE";
  case IAudioPolicyService::HardeningOverride::THROW:
    return "THROW";
  default:
    return std::to_string(static_cast<int8_t>(val));
  }
}
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::IAudioPolicyService::HardeningOverride, 4> enum_values<::android::media::IAudioPolicyService::HardeningOverride> = {
  ::android::media::IAudioPolicyService::HardeningOverride::DEFAULT,
  ::android::media::IAudioPolicyService::HardeningOverride::DISABLE,
  ::android::media::IAudioPolicyService::HardeningOverride::ENABLE,
  ::android::media::IAudioPolicyService::HardeningOverride::THROW,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
