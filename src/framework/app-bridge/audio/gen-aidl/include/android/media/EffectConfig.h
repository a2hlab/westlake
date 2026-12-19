/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/EffectConfig.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/EffectConfig.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED EffectConfig : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioConfigBase inputCfg;
  ::android::media::audio::common::AudioConfigBase outputCfg;
  bool isOnInputStream = false;
  inline bool operator==(const EffectConfig& _rhs) const {
    return std::tie(inputCfg, outputCfg, isOnInputStream) == std::tie(_rhs.inputCfg, _rhs.outputCfg, _rhs.isOnInputStream);
  }
  inline bool operator<(const EffectConfig& _rhs) const {
    return std::tie(inputCfg, outputCfg, isOnInputStream) < std::tie(_rhs.inputCfg, _rhs.outputCfg, _rhs.isOnInputStream);
  }
  inline bool operator!=(const EffectConfig& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const EffectConfig& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const EffectConfig& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const EffectConfig& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.EffectConfig");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "EffectConfig{";
    _aidl_os << "inputCfg: " << ::android::internal::ToString(inputCfg);
    _aidl_os << ", outputCfg: " << ::android::internal::ToString(outputCfg);
    _aidl_os << ", isOnInputStream: " << ::android::internal::ToString(isOnInputStream);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class EffectConfig
}  // namespace media
}  // namespace android
