/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioPolicyForceUse.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioPolicyForceUse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/audio/common/AudioPolicyForceUse.h>

namespace android {
namespace media {
namespace audio {
namespace common {
::android::status_t AudioPolicyForceUse::readFromParcel(const ::android::Parcel* _aidl_parcel) {
  ::android::status_t _aidl_ret_status;
  int32_t _aidl_tag;
  if ((_aidl_ret_status = _aidl_parcel->readInt32(&_aidl_tag)) != ::android::OK) return _aidl_ret_status;
  switch (static_cast<Tag>(_aidl_tag)) {
  case forMedia: {
    ::android::media::audio::common::AudioPolicyForceUse::MediaDeviceCategory _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::MediaDeviceCategory>) {
      set<forMedia>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<forMedia>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case forCommunication: {
    ::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory>) {
      set<forCommunication>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<forCommunication>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case forRecord: {
    ::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory>) {
      set<forRecord>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<forRecord>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case forVibrateRinging: {
    ::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::CommunicationDeviceCategory>) {
      set<forVibrateRinging>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<forVibrateRinging>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case dock: {
    ::android::media::audio::common::AudioPolicyForceUse::DockType _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::DockType>) {
      set<dock>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<dock>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case systemSounds: {
    bool _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readBool(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<bool>) {
      set<systemSounds>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<systemSounds>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case hdmiSystemAudio: {
    bool _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readBool(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<bool>) {
      set<hdmiSystemAudio>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<hdmiSystemAudio>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case encodedSurround: {
    ::android::media::audio::common::AudioPolicyForceUse::EncodedSurroundConfig _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByte(reinterpret_cast<int8_t *>(&_aidl_value))) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::android::media::audio::common::AudioPolicyForceUse::EncodedSurroundConfig>) {
      set<encodedSurround>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<encodedSurround>(std::move(_aidl_value));
    }
    return ::android::OK; }
  }
  return ::android::BAD_VALUE;
}
::android::status_t AudioPolicyForceUse::writeToParcel(::android::Parcel* _aidl_parcel) const {
  ::android::status_t _aidl_ret_status = _aidl_parcel->writeInt32(static_cast<int32_t>(getTag()));
  if (_aidl_ret_status != ::android::OK) return _aidl_ret_status;
  switch (getTag()) {
  case forMedia: return _aidl_parcel->writeByte(static_cast<int8_t>(get<forMedia>()));
  case forCommunication: return _aidl_parcel->writeByte(static_cast<int8_t>(get<forCommunication>()));
  case forRecord: return _aidl_parcel->writeByte(static_cast<int8_t>(get<forRecord>()));
  case forVibrateRinging: return _aidl_parcel->writeByte(static_cast<int8_t>(get<forVibrateRinging>()));
  case dock: return _aidl_parcel->writeByte(static_cast<int8_t>(get<dock>()));
  case systemSounds: return _aidl_parcel->writeBool(get<systemSounds>());
  case hdmiSystemAudio: return _aidl_parcel->writeBool(get<hdmiSystemAudio>());
  case encodedSurround: return _aidl_parcel->writeByte(static_cast<int8_t>(get<encodedSurround>()));
  }
  __assert2(__FILE__, __LINE__, __PRETTY_FUNCTION__, "can't reach here");
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
