/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioDeviceAddress.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioDeviceAddress.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/audio/common/AudioDeviceAddress.h>

namespace android {
namespace media {
namespace audio {
namespace common {
::android::status_t AudioDeviceAddress::readFromParcel(const ::android::Parcel* _aidl_parcel) {
  ::android::status_t _aidl_ret_status;
  int32_t _aidl_tag;
  if ((_aidl_ret_status = _aidl_parcel->readInt32(&_aidl_tag)) != ::android::OK) return _aidl_ret_status;
  switch (static_cast<Tag>(_aidl_tag)) {
  case id: {
    ::std::string _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readUtf8FromUtf16(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::std::string>) {
      set<id>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<id>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case mac: {
    ::std::vector<uint8_t> _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByteVector(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::std::vector<uint8_t>>) {
      set<mac>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<mac>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case ipv4: {
    ::std::vector<uint8_t> _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readByteVector(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::std::vector<uint8_t>>) {
      set<ipv4>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<ipv4>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case ipv6: {
    ::std::vector<int32_t> _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readInt32Vector(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::std::vector<int32_t>>) {
      set<ipv6>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<ipv6>(std::move(_aidl_value));
    }
    return ::android::OK; }
  case alsa: {
    ::std::vector<int32_t> _aidl_value;
    if ((_aidl_ret_status = _aidl_parcel->readInt32Vector(&_aidl_value)) != ::android::OK) return _aidl_ret_status;
    if constexpr (std::is_trivially_copyable_v<::std::vector<int32_t>>) {
      set<alsa>(_aidl_value);
    } else {
      // NOLINTNEXTLINE(performance-move-const-arg)
      set<alsa>(std::move(_aidl_value));
    }
    return ::android::OK; }
  }
  return ::android::BAD_VALUE;
}
::android::status_t AudioDeviceAddress::writeToParcel(::android::Parcel* _aidl_parcel) const {
  ::android::status_t _aidl_ret_status = _aidl_parcel->writeInt32(static_cast<int32_t>(getTag()));
  if (_aidl_ret_status != ::android::OK) return _aidl_ret_status;
  switch (getTag()) {
  case id: return _aidl_parcel->writeUtf8AsUtf16(get<id>());
  case mac: return _aidl_parcel->writeByteVector(get<mac>());
  case ipv4: return _aidl_parcel->writeByteVector(get<ipv4>());
  case ipv6: return _aidl_parcel->writeInt32Vector(get<ipv6>());
  case alsa: return _aidl_parcel->writeInt32Vector(get<alsa>());
  }
  __assert2(__FILE__, __LINE__, __PRETTY_FUNCTION__, "can't reach here");
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
