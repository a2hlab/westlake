/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioDeviceDescription.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioDeviceDescription.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioDeviceType.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <string>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioDeviceDescription : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioDeviceType type = ::android::media::audio::common::AudioDeviceType::NONE;
  ::std::string connection;
  inline bool operator==(const AudioDeviceDescription& _rhs) const {
    return std::tie(type, connection) == std::tie(_rhs.type, _rhs.connection);
  }
  inline bool operator<(const AudioDeviceDescription& _rhs) const {
    return std::tie(type, connection) < std::tie(_rhs.type, _rhs.connection);
  }
  inline bool operator!=(const AudioDeviceDescription& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioDeviceDescription& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioDeviceDescription& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioDeviceDescription& _rhs) const {
    return !(_rhs < *this);
  }

  static const ::std::string& CONNECTION_ANALOG();
  static const ::std::string& CONNECTION_BT_A2DP();
  static const ::std::string& CONNECTION_BT_LE();
  static const ::std::string& CONNECTION_BT_SCO();
  static const ::std::string& CONNECTION_BUS() __attribute__((deprecated("Bus devices are attached, and must be represented using `{IN|OUT}_BUS` type + empty connection. Bus connection. Mostly used in automotive scenarios.")));
  static const ::std::string& CONNECTION_HDMI();
  static const ::std::string& CONNECTION_HDMI_ARC();
  static const ::std::string& CONNECTION_HDMI_EARC();
  static const ::std::string& CONNECTION_IP_V4();
  static const ::std::string& CONNECTION_SPDIF();
  static const ::std::string& CONNECTION_WIRELESS();
  static const ::std::string& CONNECTION_USB();
  static const ::std::string& CONNECTION_VIRTUAL();
  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioDeviceDescription");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioDeviceDescription{";
    _aidl_os << "type: " << ::android::internal::ToString(type);
    _aidl_os << ", connection: " << ::android::internal::ToString(connection);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioDeviceDescription
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
