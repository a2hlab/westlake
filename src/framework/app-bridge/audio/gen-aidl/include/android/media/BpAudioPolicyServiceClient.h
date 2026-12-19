/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/IAudioPolicyServiceClient.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioPolicyServiceClient.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioPolicyServiceClient.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioPolicyServiceClient : public ::android::BpInterface<IAudioPolicyServiceClient> {
public:
  explicit BpAudioPolicyServiceClient(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioPolicyServiceClient() = default;
  ::android::binder::Status onAudioVolumeGroupChanged(int32_t group, int32_t flags) override;
  ::android::binder::Status onAudioPortListUpdate() override;
  ::android::binder::Status onAudioPatchListUpdate() override;
  ::android::binder::Status onDynamicPolicyMixStateUpdate(const ::std::string& regId, int32_t state) override;
  ::android::binder::Status onRecordingConfigurationUpdate(int32_t event, const ::android::media::RecordClientInfo& clientInfo, const ::android::media::audio::common::AudioConfigBase& clientConfig, const ::std::vector<::android::media::EffectDescriptor>& clientEffects, const ::android::media::audio::common::AudioConfigBase& deviceConfig, const ::std::vector<::android::media::EffectDescriptor>& effects, int32_t patchHandle, ::android::media::audio::common::AudioSource source) override;
  ::android::binder::Status onRoutingUpdated() override;
  ::android::binder::Status onVolumeRangeInitRequest() override;
};  // class BpAudioPolicyServiceClient
}  // namespace media
}  // namespace android
