/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioDeviceDescription.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioDeviceDescription.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/audio/common/AudioDeviceDescription.h>

namespace android {
namespace media {
namespace audio {
namespace common {
const ::std::string& AudioDeviceDescription::CONNECTION_ANALOG() {
  static const ::std::string value("analog");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_BT_A2DP() {
  static const ::std::string value("bt-a2dp");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_BT_LE() {
  static const ::std::string value("bt-le");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_BT_SCO() {
  static const ::std::string value("bt-sco");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_BUS() {
  static const ::std::string value("bus");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_HDMI() {
  static const ::std::string value("hdmi");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_HDMI_ARC() {
  static const ::std::string value("hdmi-arc");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_HDMI_EARC() {
  static const ::std::string value("hdmi-earc");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_IP_V4() {
  static const ::std::string value("ip-v4");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_SPDIF() {
  static const ::std::string value("spdif");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_WIRELESS() {
  static const ::std::string value("wireless");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_USB() {
  static const ::std::string value("usb");
  return value;
}
const ::std::string& AudioDeviceDescription::CONNECTION_VIRTUAL() {
  static const ::std::string value("virtual");
  return value;
}
::android::status_t AudioDeviceDescription::readFromParcel(const ::android::Parcel* _aidl_parcel) {
  ::android::status_t _aidl_ret_status = ::android::OK;
  size_t _aidl_start_pos = _aidl_parcel->dataPosition();
  int32_t _aidl_parcelable_raw_size = 0;
  _aidl_ret_status = _aidl_parcel->readInt32(&_aidl_parcelable_raw_size);
  if (((_aidl_ret_status) != (::android::OK))) {
    return _aidl_ret_status;
  }
  if (_aidl_parcelable_raw_size < 4) return ::android::BAD_VALUE;
  size_t _aidl_parcelable_size = static_cast<size_t>(_aidl_parcelable_raw_size);
  if (_aidl_start_pos > INT32_MAX - _aidl_parcelable_size) return ::android::BAD_VALUE;
  if (_aidl_parcel->dataPosition() - _aidl_start_pos >= _aidl_parcelable_size) {
    _aidl_parcel->setDataPosition(_aidl_start_pos + _aidl_parcelable_size);
    return _aidl_ret_status;
  }
  _aidl_ret_status = _aidl_parcel->readInt32(reinterpret_cast<int32_t *>(&type));
  if (((_aidl_ret_status) != (::android::OK))) {
    return _aidl_ret_status;
  }
  if (_aidl_parcel->dataPosition() - _aidl_start_pos >= _aidl_parcelable_size) {
    _aidl_parcel->setDataPosition(_aidl_start_pos + _aidl_parcelable_size);
    return _aidl_ret_status;
  }
  _aidl_ret_status = _aidl_parcel->readUtf8FromUtf16(&connection);
  if (((_aidl_ret_status) != (::android::OK))) {
    return _aidl_ret_status;
  }
  _aidl_parcel->setDataPosition(_aidl_start_pos + _aidl_parcelable_size);
  return _aidl_ret_status;
}
::android::status_t AudioDeviceDescription::writeToParcel(::android::Parcel* _aidl_parcel) const {
  ::android::status_t _aidl_ret_status = ::android::OK;
  size_t _aidl_start_pos = _aidl_parcel->dataPosition();
  _aidl_parcel->writeInt32(0);
  _aidl_ret_status = _aidl_parcel->writeInt32(static_cast<int32_t>(type));
  if (((_aidl_ret_status) != (::android::OK))) {
    return _aidl_ret_status;
  }
  _aidl_ret_status = _aidl_parcel->writeUtf8AsUtf16(connection);
  if (((_aidl_ret_status) != (::android::OK))) {
    return _aidl_ret_status;
  }
  size_t _aidl_end_pos = _aidl_parcel->dataPosition();
  _aidl_parcel->setDataPosition(_aidl_start_pos);
  _aidl_parcel->writeInt32(static_cast<int32_t>(_aidl_end_pos - _aidl_start_pos));
  _aidl_parcel->setDataPosition(_aidl_end_pos);
  return _aidl_ret_status;
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
