/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/IAudioPolicyService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioPolicyService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioPolicyService.h>
#include <android/media/BnAudioPolicyService.h>
#include <android/media/BnAudioPolicyServiceClient.h>
#include <android/media/BnCaptureStateListener.h>
#include <android/media/BnNativeSpatializerCallback.h>
#include <binder/Delegate.h>
#include <com/android/media/permission/BnNativePermissionController.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioPolicyService : public ::android::BnInterface<IAudioPolicyService> {
public:
  static constexpr uint32_t TRANSACTION_onNewAudioModulesAvailable = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_setDeviceConnectionState = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_getDeviceConnectionState = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_handleDeviceConfigChange = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_setPhoneState = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_setForceUse = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_getForceUse = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_getOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_getOutputForAttr = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_startOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_stopOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_releaseOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_forceReleaseDirectOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_getInputForAttr = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_startInput = ::android::IBinder::FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_stopInput = ::android::IBinder::FIRST_CALL_TRANSACTION + 15;
  static constexpr uint32_t TRANSACTION_releaseInput = ::android::IBinder::FIRST_CALL_TRANSACTION + 16;
  static constexpr uint32_t TRANSACTION_setDeviceAbsoluteVolumeEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 17;
  static constexpr uint32_t TRANSACTION_initStreamVolume = ::android::IBinder::FIRST_CALL_TRANSACTION + 18;
  static constexpr uint32_t TRANSACTION_setStreamVolumeIndex = ::android::IBinder::FIRST_CALL_TRANSACTION + 19;
  static constexpr uint32_t TRANSACTION_getStreamVolumeIndex = ::android::IBinder::FIRST_CALL_TRANSACTION + 20;
  static constexpr uint32_t TRANSACTION_setVolumeIndexForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 21;
  static constexpr uint32_t TRANSACTION_getVolumeIndexForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 22;
  static constexpr uint32_t TRANSACTION_getMaxVolumeIndexForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 23;
  static constexpr uint32_t TRANSACTION_getMinVolumeIndexForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 24;
  static constexpr uint32_t TRANSACTION_getMaxVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 25;
  static constexpr uint32_t TRANSACTION_getMinVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 26;
  static constexpr uint32_t TRANSACTION_setMaxVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 27;
  static constexpr uint32_t TRANSACTION_setMinVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 28;
  static constexpr uint32_t TRANSACTION_setVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 29;
  static constexpr uint32_t TRANSACTION_getVolumeIndexForGroup = ::android::IBinder::FIRST_CALL_TRANSACTION + 30;
  static constexpr uint32_t TRANSACTION_getStrategyForStream = ::android::IBinder::FIRST_CALL_TRANSACTION + 31;
  static constexpr uint32_t TRANSACTION_getDevicesForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 32;
  static constexpr uint32_t TRANSACTION_getOutputForEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 33;
  static constexpr uint32_t TRANSACTION_registerEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 34;
  static constexpr uint32_t TRANSACTION_unregisterEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 35;
  static constexpr uint32_t TRANSACTION_setEffectEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 36;
  static constexpr uint32_t TRANSACTION_moveEffectsToIo = ::android::IBinder::FIRST_CALL_TRANSACTION + 37;
  static constexpr uint32_t TRANSACTION_isStreamActive = ::android::IBinder::FIRST_CALL_TRANSACTION + 38;
  static constexpr uint32_t TRANSACTION_isStreamActiveRemotely = ::android::IBinder::FIRST_CALL_TRANSACTION + 39;
  static constexpr uint32_t TRANSACTION_isSourceActive = ::android::IBinder::FIRST_CALL_TRANSACTION + 40;
  static constexpr uint32_t TRANSACTION_queryDefaultPreProcessing = ::android::IBinder::FIRST_CALL_TRANSACTION + 41;
  static constexpr uint32_t TRANSACTION_addSourceDefaultEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 42;
  static constexpr uint32_t TRANSACTION_addStreamDefaultEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 43;
  static constexpr uint32_t TRANSACTION_removeSourceDefaultEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 44;
  static constexpr uint32_t TRANSACTION_removeStreamDefaultEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 45;
  static constexpr uint32_t TRANSACTION_setSupportedSystemUsages = ::android::IBinder::FIRST_CALL_TRANSACTION + 46;
  static constexpr uint32_t TRANSACTION_setAllowedCapturePolicy = ::android::IBinder::FIRST_CALL_TRANSACTION + 47;
  static constexpr uint32_t TRANSACTION_getOffloadSupport = ::android::IBinder::FIRST_CALL_TRANSACTION + 48;
  static constexpr uint32_t TRANSACTION_isDirectOutputSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 49;
  static constexpr uint32_t TRANSACTION_listAudioPorts = ::android::IBinder::FIRST_CALL_TRANSACTION + 50;
  static constexpr uint32_t TRANSACTION_listDeclaredDevicePorts = ::android::IBinder::FIRST_CALL_TRANSACTION + 51;
  static constexpr uint32_t TRANSACTION_getAudioPort = ::android::IBinder::FIRST_CALL_TRANSACTION + 52;
  static constexpr uint32_t TRANSACTION_createAudioPatch = ::android::IBinder::FIRST_CALL_TRANSACTION + 53;
  static constexpr uint32_t TRANSACTION_releaseAudioPatch = ::android::IBinder::FIRST_CALL_TRANSACTION + 54;
  static constexpr uint32_t TRANSACTION_listAudioPatches = ::android::IBinder::FIRST_CALL_TRANSACTION + 55;
  static constexpr uint32_t TRANSACTION_setAudioPortConfig = ::android::IBinder::FIRST_CALL_TRANSACTION + 56;
  static constexpr uint32_t TRANSACTION_registerClient = ::android::IBinder::FIRST_CALL_TRANSACTION + 57;
  static constexpr uint32_t TRANSACTION_setAudioPortCallbacksEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 58;
  static constexpr uint32_t TRANSACTION_setAudioVolumeGroupCallbacksEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 59;
  static constexpr uint32_t TRANSACTION_acquireSoundTriggerSession = ::android::IBinder::FIRST_CALL_TRANSACTION + 60;
  static constexpr uint32_t TRANSACTION_releaseSoundTriggerSession = ::android::IBinder::FIRST_CALL_TRANSACTION + 61;
  static constexpr uint32_t TRANSACTION_getPhoneState = ::android::IBinder::FIRST_CALL_TRANSACTION + 62;
  static constexpr uint32_t TRANSACTION_registerPolicyMixes = ::android::IBinder::FIRST_CALL_TRANSACTION + 63;
  static constexpr uint32_t TRANSACTION_getRegisteredPolicyMixes = ::android::IBinder::FIRST_CALL_TRANSACTION + 64;
  static constexpr uint32_t TRANSACTION_updatePolicyMixes = ::android::IBinder::FIRST_CALL_TRANSACTION + 65;
  static constexpr uint32_t TRANSACTION_setUidDeviceAffinities = ::android::IBinder::FIRST_CALL_TRANSACTION + 66;
  static constexpr uint32_t TRANSACTION_removeUidDeviceAffinities = ::android::IBinder::FIRST_CALL_TRANSACTION + 67;
  static constexpr uint32_t TRANSACTION_setUserIdDeviceAffinities = ::android::IBinder::FIRST_CALL_TRANSACTION + 68;
  static constexpr uint32_t TRANSACTION_removeUserIdDeviceAffinities = ::android::IBinder::FIRST_CALL_TRANSACTION + 69;
  static constexpr uint32_t TRANSACTION_startAudioSource = ::android::IBinder::FIRST_CALL_TRANSACTION + 70;
  static constexpr uint32_t TRANSACTION_stopAudioSource = ::android::IBinder::FIRST_CALL_TRANSACTION + 71;
  static constexpr uint32_t TRANSACTION_setMasterMono = ::android::IBinder::FIRST_CALL_TRANSACTION + 72;
  static constexpr uint32_t TRANSACTION_getMasterMono = ::android::IBinder::FIRST_CALL_TRANSACTION + 73;
  static constexpr uint32_t TRANSACTION_getStreamVolumeDB = ::android::IBinder::FIRST_CALL_TRANSACTION + 74;
  static constexpr uint32_t TRANSACTION_getSurroundFormats = ::android::IBinder::FIRST_CALL_TRANSACTION + 75;
  static constexpr uint32_t TRANSACTION_getReportedSurroundFormats = ::android::IBinder::FIRST_CALL_TRANSACTION + 76;
  static constexpr uint32_t TRANSACTION_getHwOffloadFormatsSupportedForBluetoothMedia = ::android::IBinder::FIRST_CALL_TRANSACTION + 77;
  static constexpr uint32_t TRANSACTION_setSurroundFormatEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 78;
  static constexpr uint32_t TRANSACTION_setAssistantServicesUids = ::android::IBinder::FIRST_CALL_TRANSACTION + 79;
  static constexpr uint32_t TRANSACTION_setActiveAssistantServicesUids = ::android::IBinder::FIRST_CALL_TRANSACTION + 80;
  static constexpr uint32_t TRANSACTION_setA11yServicesUids = ::android::IBinder::FIRST_CALL_TRANSACTION + 81;
  static constexpr uint32_t TRANSACTION_setCurrentImeUid = ::android::IBinder::FIRST_CALL_TRANSACTION + 82;
  static constexpr uint32_t TRANSACTION_isHapticPlaybackSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 83;
  static constexpr uint32_t TRANSACTION_isUltrasoundSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 84;
  static constexpr uint32_t TRANSACTION_isHotwordStreamSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 85;
  static constexpr uint32_t TRANSACTION_getAttributesForStreamType = ::android::IBinder::FIRST_CALL_TRANSACTION + 86;
  static constexpr uint32_t TRANSACTION_getStreamTypeForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 87;
  static constexpr uint32_t TRANSACTION_listAudioProductStrategies = ::android::IBinder::FIRST_CALL_TRANSACTION + 88;
  static constexpr uint32_t TRANSACTION_setProductStrategiesZoneIdForUserId = ::android::IBinder::FIRST_CALL_TRANSACTION + 89;
  static constexpr uint32_t TRANSACTION_resetProductStrategiesZoneIdForUserId = ::android::IBinder::FIRST_CALL_TRANSACTION + 90;
  static constexpr uint32_t TRANSACTION_getProductStrategyFromAudioAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 91;
  static constexpr uint32_t TRANSACTION_listAudioVolumeGroups = ::android::IBinder::FIRST_CALL_TRANSACTION + 92;
  static constexpr uint32_t TRANSACTION_getVolumeGroupFromAudioAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 93;
  static constexpr uint32_t TRANSACTION_setRttEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 94;
  static constexpr uint32_t TRANSACTION_isCallScreenModeSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 95;
  static constexpr uint32_t TRANSACTION_setDevicesRoleForStrategy = ::android::IBinder::FIRST_CALL_TRANSACTION + 96;
  static constexpr uint32_t TRANSACTION_removeDevicesRoleForStrategy = ::android::IBinder::FIRST_CALL_TRANSACTION + 97;
  static constexpr uint32_t TRANSACTION_clearDevicesRoleForStrategy = ::android::IBinder::FIRST_CALL_TRANSACTION + 98;
  static constexpr uint32_t TRANSACTION_getDevicesForRoleAndStrategy = ::android::IBinder::FIRST_CALL_TRANSACTION + 99;
  static constexpr uint32_t TRANSACTION_setDevicesRoleForCapturePreset = ::android::IBinder::FIRST_CALL_TRANSACTION + 100;
  static constexpr uint32_t TRANSACTION_addDevicesRoleForCapturePreset = ::android::IBinder::FIRST_CALL_TRANSACTION + 101;
  static constexpr uint32_t TRANSACTION_removeDevicesRoleForCapturePreset = ::android::IBinder::FIRST_CALL_TRANSACTION + 102;
  static constexpr uint32_t TRANSACTION_clearDevicesRoleForCapturePreset = ::android::IBinder::FIRST_CALL_TRANSACTION + 103;
  static constexpr uint32_t TRANSACTION_getDevicesForRoleAndCapturePreset = ::android::IBinder::FIRST_CALL_TRANSACTION + 104;
  static constexpr uint32_t TRANSACTION_registerSoundTriggerCaptureStateListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 105;
  static constexpr uint32_t TRANSACTION_getSpatializer = ::android::IBinder::FIRST_CALL_TRANSACTION + 106;
  static constexpr uint32_t TRANSACTION_canBeSpatialized = ::android::IBinder::FIRST_CALL_TRANSACTION + 107;
  static constexpr uint32_t TRANSACTION_getDirectPlaybackSupport = ::android::IBinder::FIRST_CALL_TRANSACTION + 108;
  static constexpr uint32_t TRANSACTION_getDirectProfilesForAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 109;
  static constexpr uint32_t TRANSACTION_getSupportedMixerAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 110;
  static constexpr uint32_t TRANSACTION_setPreferredMixerAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 111;
  static constexpr uint32_t TRANSACTION_getPreferredMixerAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 112;
  static constexpr uint32_t TRANSACTION_clearPreferredMixerAttributes = ::android::IBinder::FIRST_CALL_TRANSACTION + 113;
  static constexpr uint32_t TRANSACTION_getPermissionController = ::android::IBinder::FIRST_CALL_TRANSACTION + 114;
  static constexpr uint32_t TRANSACTION_getMmapPolicyInfos = ::android::IBinder::FIRST_CALL_TRANSACTION + 115;
  static constexpr uint32_t TRANSACTION_getMmapPolicyForDevice = ::android::IBinder::FIRST_CALL_TRANSACTION + 116;
  static constexpr uint32_t TRANSACTION_setHardeningOverride = ::android::IBinder::FIRST_CALL_TRANSACTION + 117;
  static constexpr uint32_t TRANSACTION_getFlushFromFrameSupport = ::android::IBinder::FIRST_CALL_TRANSACTION + 118;
  static constexpr uint32_t TRANSACTION_useMmapForPcmOffload = ::android::IBinder::FIRST_CALL_TRANSACTION + 119;
  explicit BnAudioPolicyService();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioPolicyService

class LIBBINDER_EXPORTED IAudioPolicyServiceDelegator : public BnAudioPolicyService {
public:
  explicit IAudioPolicyServiceDelegator(const ::android::sp<IAudioPolicyService> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioPolicyService> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onNewAudioModulesAvailable() override {
    return _aidl_delegate->onNewAudioModulesAvailable();
  }
  ::android::binder::Status setDeviceConnectionState(::android::media::AudioPolicyDeviceState state, const ::android::media::audio::common::AudioPort& port, const ::android::media::audio::common::AudioFormatDescription& encodedFormat, bool deviceSwitch) override {
    return _aidl_delegate->setDeviceConnectionState(state, port, encodedFormat, deviceSwitch);
  }
  ::android::binder::Status getDeviceConnectionState(const ::android::media::audio::common::AudioDevice& device, ::android::media::AudioPolicyDeviceState* _aidl_return) override {
    return _aidl_delegate->getDeviceConnectionState(device, _aidl_return);
  }
  ::android::binder::Status handleDeviceConfigChange(const ::android::media::audio::common::AudioDevice& device, const ::std::string& deviceName, const ::android::media::audio::common::AudioFormatDescription& encodedFormat) override {
    return _aidl_delegate->handleDeviceConfigChange(device, deviceName, encodedFormat);
  }
  ::android::binder::Status setPhoneState(::android::media::audio::common::AudioMode state, int32_t uid) override {
    return _aidl_delegate->setPhoneState(state, uid);
  }
  ::android::binder::Status setForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig config) override {
    return _aidl_delegate->setForceUse(usage, config);
  }
  ::android::binder::Status getForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig* _aidl_return) override {
    return _aidl_delegate->getForceUse(usage, _aidl_return);
  }
  ::android::binder::Status getOutput(::android::media::audio::common::AudioStreamType stream, int32_t* _aidl_return) override {
    return _aidl_delegate->getOutput(stream, _aidl_return);
  }
  ::android::binder::Status getOutputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfig& config, int32_t flags, const ::std::vector<int32_t>& selectedDeviceIds, ::android::media::GetOutputForAttrResponse* _aidl_return) override {
    return _aidl_delegate->getOutputForAttr(attr, session, attributionSource, config, flags, selectedDeviceIds, _aidl_return);
  }
  ::android::binder::Status startOutput(int32_t portId, ::android::media::StartOutputResponse* _aidl_return) override {
    return _aidl_delegate->startOutput(portId, _aidl_return);
  }
  ::android::binder::Status stopOutput(int32_t portId) override {
    return _aidl_delegate->stopOutput(portId);
  }
  ::android::binder::Status releaseOutput(int32_t portId) override {
    return _aidl_delegate->releaseOutput(portId);
  }
  ::android::binder::Status forceReleaseDirectOutput(int32_t output) override {
    return _aidl_delegate->forceReleaseDirectOutput(output);
  }
  ::android::binder::Status getInputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t input, int32_t riid, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfigBase& config, int32_t flags, int32_t selectedDeviceId, ::android::media::GetInputForAttrResponse* _aidl_return) override {
    return _aidl_delegate->getInputForAttr(attr, input, riid, session, attributionSource, config, flags, selectedDeviceId, _aidl_return);
  }
  ::android::binder::Status startInput(int32_t portId) override {
    return _aidl_delegate->startInput(portId);
  }
  ::android::binder::Status stopInput(int32_t portId) override {
    return _aidl_delegate->stopInput(portId);
  }
  ::android::binder::Status releaseInput(int32_t portId) override {
    return _aidl_delegate->releaseInput(portId);
  }
  ::android::binder::Status setDeviceAbsoluteVolumeEnabled(const ::android::media::audio::common::AudioDevice& device, bool enabled, ::android::media::audio::common::AudioStreamType streamToDriveAbs) override {
    return _aidl_delegate->setDeviceAbsoluteVolumeEnabled(device, enabled, streamToDriveAbs);
  }
  ::android::binder::Status initStreamVolume(::android::media::audio::common::AudioStreamType stream, int32_t indexMin, int32_t indexMax) override {
    return _aidl_delegate->initStreamVolume(stream, indexMin, indexMax);
  }
  ::android::binder::Status setStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override {
    return _aidl_delegate->setStreamVolumeIndex(stream, device, index, muted);
  }
  ::android::binder::Status getStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override {
    return _aidl_delegate->getStreamVolumeIndex(stream, device, _aidl_return);
  }
  ::android::binder::Status setVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override {
    return _aidl_delegate->setVolumeIndexForAttributes(attr, device, index, muted);
  }
  ::android::binder::Status getVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override {
    return _aidl_delegate->getVolumeIndexForAttributes(attr, device, _aidl_return);
  }
  ::android::binder::Status getMaxVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) override {
    return _aidl_delegate->getMaxVolumeIndexForAttributes(attr, _aidl_return);
  }
  ::android::binder::Status getMinVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) override {
    return _aidl_delegate->getMinVolumeIndexForAttributes(attr, _aidl_return);
  }
  ::android::binder::Status getMaxVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) override {
    return _aidl_delegate->getMaxVolumeIndexForGroup(groupId, _aidl_return);
  }
  ::android::binder::Status getMinVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) override {
    return _aidl_delegate->getMinVolumeIndexForGroup(groupId, _aidl_return);
  }
  ::android::binder::Status setMaxVolumeIndexForGroup(int32_t groupId, int32_t maxIndex) override {
    return _aidl_delegate->setMaxVolumeIndexForGroup(groupId, maxIndex);
  }
  ::android::binder::Status setMinVolumeIndexForGroup(int32_t groupId, int32_t minIndex) override {
    return _aidl_delegate->setMinVolumeIndexForGroup(groupId, minIndex);
  }
  ::android::binder::Status setVolumeIndexForGroup(int32_t groupId, int32_t uid, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) override {
    return _aidl_delegate->setVolumeIndexForGroup(groupId, uid, device, index, muted);
  }
  ::android::binder::Status getVolumeIndexForGroup(int32_t groupId, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) override {
    return _aidl_delegate->getVolumeIndexForGroup(groupId, device, _aidl_return);
  }
  ::android::binder::Status getStrategyForStream(::android::media::audio::common::AudioStreamType stream, int32_t uid, int32_t* _aidl_return) override {
    return _aidl_delegate->getStrategyForStream(stream, uid, _aidl_return);
  }
  ::android::binder::Status getDevicesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, bool forVolume, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override {
    return _aidl_delegate->getDevicesForAttributes(attr, uid, forVolume, _aidl_return);
  }
  ::android::binder::Status getOutputForEffect(const ::android::media::EffectDescriptor& desc, int32_t* _aidl_return) override {
    return _aidl_delegate->getOutputForEffect(desc, _aidl_return);
  }
  ::android::binder::Status registerEffect(const ::android::media::EffectDescriptor& desc, int32_t io, int32_t strategy, int32_t session, int32_t id) override {
    return _aidl_delegate->registerEffect(desc, io, strategy, session, id);
  }
  ::android::binder::Status unregisterEffect(int32_t id) override {
    return _aidl_delegate->unregisterEffect(id);
  }
  ::android::binder::Status setEffectEnabled(int32_t id, bool enabled) override {
    return _aidl_delegate->setEffectEnabled(id, enabled);
  }
  ::android::binder::Status moveEffectsToIo(const ::std::vector<int32_t>& ids, int32_t io) override {
    return _aidl_delegate->moveEffectsToIo(ids, io);
  }
  ::android::binder::Status isStreamActive(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) override {
    return _aidl_delegate->isStreamActive(stream, inPastMs, _aidl_return);
  }
  ::android::binder::Status isStreamActiveRemotely(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) override {
    return _aidl_delegate->isStreamActiveRemotely(stream, inPastMs, _aidl_return);
  }
  ::android::binder::Status isSourceActive(::android::media::audio::common::AudioSource source, bool* _aidl_return) override {
    return _aidl_delegate->isSourceActive(source, _aidl_return);
  }
  ::android::binder::Status queryDefaultPreProcessing(int32_t audioSession, ::android::media::audio::common::Int* count, ::std::vector<::android::media::EffectDescriptor>* _aidl_return) override {
    return _aidl_delegate->queryDefaultPreProcessing(audioSession, count, _aidl_return);
  }
  ::android::binder::Status addSourceDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioSource source, int32_t* _aidl_return) override {
    return _aidl_delegate->addSourceDefaultEffect(type, opPackageName, uuid, priority, source, _aidl_return);
  }
  ::android::binder::Status addStreamDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioUsage usage, int32_t* _aidl_return) override {
    return _aidl_delegate->addStreamDefaultEffect(type, opPackageName, uuid, priority, usage, _aidl_return);
  }
  ::android::binder::Status removeSourceDefaultEffect(int32_t id) override {
    return _aidl_delegate->removeSourceDefaultEffect(id);
  }
  ::android::binder::Status removeStreamDefaultEffect(int32_t id) override {
    return _aidl_delegate->removeStreamDefaultEffect(id);
  }
  ::android::binder::Status setSupportedSystemUsages(const ::std::vector<::android::media::audio::common::AudioUsage>& systemUsages) override {
    return _aidl_delegate->setSupportedSystemUsages(systemUsages);
  }
  ::android::binder::Status setAllowedCapturePolicy(int32_t uid, int32_t capturePolicy) override {
    return _aidl_delegate->setAllowedCapturePolicy(uid, capturePolicy);
  }
  ::android::binder::Status getOffloadSupport(const ::android::media::audio::common::AudioOffloadInfo& info, ::android::media::AudioOffloadMode* _aidl_return) override {
    return _aidl_delegate->getOffloadSupport(info, _aidl_return);
  }
  ::android::binder::Status isDirectOutputSupported(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, bool* _aidl_return) override {
    return _aidl_delegate->isDirectOutputSupported(config, attributes, _aidl_return);
  }
  ::android::binder::Status listAudioPorts(::android::media::AudioPortRole role, ::android::media::AudioPortType type, ::std::vector<::android::media::AudioPortFw>* ports, int32_t* _aidl_return) override {
    return _aidl_delegate->listAudioPorts(role, type, ports, _aidl_return);
  }
  ::android::binder::Status listDeclaredDevicePorts(::android::media::AudioPortRole role, ::std::vector<::android::media::AudioPortFw>* _aidl_return) override {
    return _aidl_delegate->listDeclaredDevicePorts(role, _aidl_return);
  }
  ::android::binder::Status getAudioPort(int32_t portId, ::android::media::AudioPortFw* _aidl_return) override {
    return _aidl_delegate->getAudioPort(portId, _aidl_return);
  }
  ::android::binder::Status createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t handle, int32_t* _aidl_return) override {
    return _aidl_delegate->createAudioPatch(patch, handle, _aidl_return);
  }
  ::android::binder::Status releaseAudioPatch(int32_t handle) override {
    return _aidl_delegate->releaseAudioPatch(handle);
  }
  ::android::binder::Status listAudioPatches(::std::vector<::android::media::AudioPatchFw>* patches, int32_t* _aidl_return) override {
    return _aidl_delegate->listAudioPatches(patches, _aidl_return);
  }
  ::android::binder::Status setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) override {
    return _aidl_delegate->setAudioPortConfig(config);
  }
  ::android::binder::Status registerClient(const ::android::sp<::android::media::IAudioPolicyServiceClient>& client) override {
    ::android::sp<::android::media::IAudioPolicyServiceClientDelegator> _client;
    if (client) {
      _client = ::android::sp<::android::media::IAudioPolicyServiceClientDelegator>::cast(delegate(client));
    }
    return _aidl_delegate->registerClient(_client);
  }
  ::android::binder::Status setAudioPortCallbacksEnabled(bool enabled) override {
    return _aidl_delegate->setAudioPortCallbacksEnabled(enabled);
  }
  ::android::binder::Status setAudioVolumeGroupCallbacksEnabled(bool enabled) override {
    return _aidl_delegate->setAudioVolumeGroupCallbacksEnabled(enabled);
  }
  ::android::binder::Status acquireSoundTriggerSession(::android::media::SoundTriggerSession* _aidl_return) override {
    return _aidl_delegate->acquireSoundTriggerSession(_aidl_return);
  }
  ::android::binder::Status releaseSoundTriggerSession(int32_t session) override {
    return _aidl_delegate->releaseSoundTriggerSession(session);
  }
  ::android::binder::Status getPhoneState(::android::media::audio::common::AudioMode* _aidl_return) override {
    return _aidl_delegate->getPhoneState(_aidl_return);
  }
  ::android::binder::Status registerPolicyMixes(const ::std::vector<::android::media::AudioMix>& mixes, bool registration) override {
    return _aidl_delegate->registerPolicyMixes(mixes, registration);
  }
  ::android::binder::Status getRegisteredPolicyMixes(::std::vector<::android::media::AudioMix>* _aidl_return) override {
    return _aidl_delegate->getRegisteredPolicyMixes(_aidl_return);
  }
  ::android::binder::Status updatePolicyMixes(const ::std::vector<::android::media::AudioMixUpdate>& updates) override {
    return _aidl_delegate->updatePolicyMixes(updates);
  }
  ::android::binder::Status setUidDeviceAffinities(int32_t uid, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->setUidDeviceAffinities(uid, devices);
  }
  ::android::binder::Status removeUidDeviceAffinities(int32_t uid) override {
    return _aidl_delegate->removeUidDeviceAffinities(uid);
  }
  ::android::binder::Status setUserIdDeviceAffinities(int32_t userId, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->setUserIdDeviceAffinities(userId, devices);
  }
  ::android::binder::Status removeUserIdDeviceAffinities(int32_t userId) override {
    return _aidl_delegate->removeUserIdDeviceAffinities(userId);
  }
  ::android::binder::Status startAudioSource(const ::android::media::AudioPortConfigFw& source, const ::android::media::audio::common::AudioAttributes& attributes, int32_t* _aidl_return) override {
    return _aidl_delegate->startAudioSource(source, attributes, _aidl_return);
  }
  ::android::binder::Status stopAudioSource(int32_t portId) override {
    return _aidl_delegate->stopAudioSource(portId);
  }
  ::android::binder::Status setMasterMono(bool mono) override {
    return _aidl_delegate->setMasterMono(mono);
  }
  ::android::binder::Status getMasterMono(bool* _aidl_return) override {
    return _aidl_delegate->getMasterMono(_aidl_return);
  }
  ::android::binder::Status getStreamVolumeDB(::android::media::audio::common::AudioStreamType stream, int32_t index, const ::android::media::audio::common::AudioDeviceDescription& device, float* _aidl_return) override {
    return _aidl_delegate->getStreamVolumeDB(stream, index, device, _aidl_return);
  }
  ::android::binder::Status getSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats, ::std::vector<bool>* formatsEnabled) override {
    return _aidl_delegate->getSurroundFormats(count, formats, formatsEnabled);
  }
  ::android::binder::Status getReportedSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats) override {
    return _aidl_delegate->getReportedSurroundFormats(count, formats);
  }
  ::android::binder::Status getHwOffloadFormatsSupportedForBluetoothMedia(const ::android::media::audio::common::AudioDeviceDescription& device, ::std::vector<::android::media::audio::common::AudioFormatDescription>* _aidl_return) override {
    return _aidl_delegate->getHwOffloadFormatsSupportedForBluetoothMedia(device, _aidl_return);
  }
  ::android::binder::Status setSurroundFormatEnabled(const ::android::media::audio::common::AudioFormatDescription& audioFormat, bool enabled) override {
    return _aidl_delegate->setSurroundFormatEnabled(audioFormat, enabled);
  }
  ::android::binder::Status setAssistantServicesUids(const ::std::vector<int32_t>& uids) override {
    return _aidl_delegate->setAssistantServicesUids(uids);
  }
  ::android::binder::Status setActiveAssistantServicesUids(const ::std::vector<int32_t>& activeUids) override {
    return _aidl_delegate->setActiveAssistantServicesUids(activeUids);
  }
  ::android::binder::Status setA11yServicesUids(const ::std::vector<int32_t>& uids) override {
    return _aidl_delegate->setA11yServicesUids(uids);
  }
  ::android::binder::Status setCurrentImeUid(int32_t uid) override {
    return _aidl_delegate->setCurrentImeUid(uid);
  }
  ::android::binder::Status isHapticPlaybackSupported(bool* _aidl_return) override {
    return _aidl_delegate->isHapticPlaybackSupported(_aidl_return);
  }
  ::android::binder::Status isUltrasoundSupported(bool* _aidl_return) override {
    return _aidl_delegate->isUltrasoundSupported(_aidl_return);
  }
  ::android::binder::Status isHotwordStreamSupported(bool lookbackAudio, bool* _aidl_return) override {
    return _aidl_delegate->isHotwordStreamSupported(lookbackAudio, _aidl_return);
  }
  ::android::binder::Status getAttributesForStreamType(::android::media::audio::common::AudioStreamType stream, ::android::media::audio::common::AudioAttributes* _aidl_return) override {
    return _aidl_delegate->getAttributesForStreamType(stream, _aidl_return);
  }
  ::android::binder::Status getStreamTypeForAttributes(const ::android::media::audio::common::AudioAttributes& attributes, ::android::media::audio::common::AudioStreamType* _aidl_return) override {
    return _aidl_delegate->getStreamTypeForAttributes(attributes, _aidl_return);
  }
  ::android::binder::Status listAudioProductStrategies(::std::vector<::android::media::AudioProductStrategy>* _aidl_return) override {
    return _aidl_delegate->listAudioProductStrategies(_aidl_return);
  }
  ::android::binder::Status setProductStrategiesZoneIdForUserId(int32_t userId, int32_t zoneId) override {
    return _aidl_delegate->setProductStrategiesZoneIdForUserId(userId, zoneId);
  }
  ::android::binder::Status resetProductStrategiesZoneIdForUserId(int32_t userId) override {
    return _aidl_delegate->resetProductStrategiesZoneIdForUserId(userId);
  }
  ::android::binder::Status getProductStrategyFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) override {
    return _aidl_delegate->getProductStrategyFromAudioAttributes(aa, fallbackOnDefault, _aidl_return);
  }
  ::android::binder::Status listAudioVolumeGroups(::std::vector<::android::media::AudioVolumeGroup>* _aidl_return) override {
    return _aidl_delegate->listAudioVolumeGroups(_aidl_return);
  }
  ::android::binder::Status getVolumeGroupFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) override {
    return _aidl_delegate->getVolumeGroupFromAudioAttributes(aa, fallbackOnDefault, _aidl_return);
  }
  ::android::binder::Status setRttEnabled(bool enabled) override {
    return _aidl_delegate->setRttEnabled(enabled);
  }
  ::android::binder::Status isCallScreenModeSupported(bool* _aidl_return) override {
    return _aidl_delegate->isCallScreenModeSupported(_aidl_return);
  }
  ::android::binder::Status setDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->setDevicesRoleForStrategy(strategy, role, devices);
  }
  ::android::binder::Status removeDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->removeDevicesRoleForStrategy(strategy, role, devices);
  }
  ::android::binder::Status clearDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role) override {
    return _aidl_delegate->clearDevicesRoleForStrategy(strategy, role);
  }
  ::android::binder::Status getDevicesForRoleAndStrategy(int32_t strategy, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override {
    return _aidl_delegate->getDevicesForRoleAndStrategy(strategy, role, _aidl_return);
  }
  ::android::binder::Status setDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->setDevicesRoleForCapturePreset(audioSource, role, devices);
  }
  ::android::binder::Status addDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->addDevicesRoleForCapturePreset(audioSource, role, devices);
  }
  ::android::binder::Status removeDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) override {
    return _aidl_delegate->removeDevicesRoleForCapturePreset(audioSource, role, devices);
  }
  ::android::binder::Status clearDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role) override {
    return _aidl_delegate->clearDevicesRoleForCapturePreset(audioSource, role);
  }
  ::android::binder::Status getDevicesForRoleAndCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) override {
    return _aidl_delegate->getDevicesForRoleAndCapturePreset(audioSource, role, _aidl_return);
  }
  ::android::binder::Status registerSoundTriggerCaptureStateListener(const ::android::sp<::android::media::ICaptureStateListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::media::ICaptureStateListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::media::ICaptureStateListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerSoundTriggerCaptureStateListener(_listener, _aidl_return);
  }
  ::android::binder::Status getSpatializer(const ::android::sp<::android::media::INativeSpatializerCallback>& callback, ::android::media::GetSpatializerResponse* _aidl_return) override {
    ::android::sp<::android::media::INativeSpatializerCallbackDelegator> _callback;
    if (callback) {
      _callback = ::android::sp<::android::media::INativeSpatializerCallbackDelegator>::cast(delegate(callback));
    }
    return _aidl_delegate->getSpatializer(_callback, _aidl_return);
  }
  ::android::binder::Status canBeSpatialized(const ::std::optional<::android::media::audio::common::AudioAttributes>& attr, const ::std::optional<::android::media::audio::common::AudioConfig>& config, const ::std::vector<::android::media::audio::common::AudioDevice>& devices, bool* _aidl_return) override {
    return _aidl_delegate->canBeSpatialized(attr, config, devices, _aidl_return);
  }
  ::android::binder::Status getDirectPlaybackSupport(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, const ::android::media::audio::common::AudioConfig& config, ::android::media::AudioDirectMode* _aidl_return) override {
    return _aidl_delegate->getDirectPlaybackSupport(attr, uid, config, _aidl_return);
  }
  ::android::binder::Status getDirectProfilesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, ::std::vector<::android::media::audio::common::AudioProfile>* _aidl_return) override {
    return _aidl_delegate->getDirectProfilesForAttributes(attr, uid, _aidl_return);
  }
  ::android::binder::Status getSupportedMixerAttributes(int32_t portId, ::std::vector<::android::media::AudioMixerAttributesInternal>* _aidl_return) override {
    return _aidl_delegate->getSupportedMixerAttributes(portId, _aidl_return);
  }
  ::android::binder::Status setPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, const ::android::media::AudioMixerAttributesInternal& mixerAttr) override {
    return _aidl_delegate->setPreferredMixerAttributes(attr, portId, uid, mixerAttr);
  }
  ::android::binder::Status getPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, ::std::optional<::android::media::AudioMixerAttributesInternal>* _aidl_return) override {
    return _aidl_delegate->getPreferredMixerAttributes(attr, portId, uid, _aidl_return);
  }
  ::android::binder::Status clearPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid) override {
    return _aidl_delegate->clearPreferredMixerAttributes(attr, portId, uid);
  }
  ::android::binder::Status getPermissionController(::android::sp<::com::android::media::permission::INativePermissionController>* _aidl_return) override {
    auto _status = _aidl_delegate->getPermissionController(_aidl_return);
    if (*_aidl_return) {
      *_aidl_return = ::android::sp<::com::android::media::permission::INativePermissionControllerDelegator>::cast(delegate(*_aidl_return));
    }
    return _status;
  }
  ::android::binder::Status getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) override {
    return _aidl_delegate->getMmapPolicyInfos(policyType, _aidl_return);
  }
  ::android::binder::Status getMmapPolicyForDevice(::android::media::audio::common::AudioMMapPolicyType policyType, ::android::media::audio::common::AudioMMapPolicyInfo* policyInfo) override {
    return _aidl_delegate->getMmapPolicyForDevice(policyType, policyInfo);
  }
  ::android::binder::Status setHardeningOverride(::android::media::IAudioPolicyService::HardeningOverride hardeningOverride) override {
    return _aidl_delegate->setHardeningOverride(hardeningOverride);
  }
  ::android::binder::Status getFlushFromFrameSupport(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, int32_t uid, int32_t flags, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) override {
    return _aidl_delegate->getFlushFromFrameSupport(config, attributes, uid, flags, _aidl_return);
  }
  ::android::binder::Status useMmapForPcmOffload(bool* _aidl_return) override {
    return _aidl_delegate->useMmapForPcmOffload(_aidl_return);
  }
private:
  ::android::sp<IAudioPolicyService> _aidl_delegate;
};  // class IAudioPolicyServiceDelegator
}  // namespace media
}  // namespace android
