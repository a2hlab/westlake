/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging/android/media/AudioMixUpdate.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioMixUpdate.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioMix.h>
#include <android/media/AudioMixMatchCriterion.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media {
class AudioMix;
class AudioMixMatchCriterion;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED AudioMixUpdate : public ::android::Parcelable {
public:
  ::android::media::AudioMix audioMix;
  ::std::vector<::android::media::AudioMixMatchCriterion> newCriteria;
  inline bool operator==(const AudioMixUpdate& _rhs) const {
    return std::tie(audioMix, newCriteria) == std::tie(_rhs.audioMix, _rhs.newCriteria);
  }
  inline bool operator<(const AudioMixUpdate& _rhs) const {
    return std::tie(audioMix, newCriteria) < std::tie(_rhs.audioMix, _rhs.newCriteria);
  }
  inline bool operator!=(const AudioMixUpdate& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioMixUpdate& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioMixUpdate& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioMixUpdate& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.AudioMixUpdate");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioMixUpdate{";
    _aidl_os << "audioMix: " << ::android::internal::ToString(audioMix);
    _aidl_os << ", newCriteria: " << ::android::internal::ToString(newCriteria);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioMixUpdate
}  // namespace media
}  // namespace android
