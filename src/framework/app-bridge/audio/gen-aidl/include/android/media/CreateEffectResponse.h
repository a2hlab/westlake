/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/CreateEffectResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/CreateEffectResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/EffectDescriptor.h>
#include <android/media/IEffect.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <tuple>
#include <utils/String16.h>

namespace android::media {
class EffectDescriptor;
class IEffect;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED CreateEffectResponse : public ::android::Parcelable {
public:
  int32_t id = 0;
  bool enabled = false;
  ::android::sp<::android::media::IEffect> effect;
  ::android::media::EffectDescriptor desc;
  bool alreadyExists = false;
  inline bool operator==(const CreateEffectResponse& _rhs) const {
    return std::tie(id, enabled, effect, desc, alreadyExists) == std::tie(_rhs.id, _rhs.enabled, _rhs.effect, _rhs.desc, _rhs.alreadyExists);
  }
  inline bool operator<(const CreateEffectResponse& _rhs) const {
    return std::tie(id, enabled, effect, desc, alreadyExists) < std::tie(_rhs.id, _rhs.enabled, _rhs.effect, _rhs.desc, _rhs.alreadyExists);
  }
  inline bool operator!=(const CreateEffectResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const CreateEffectResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const CreateEffectResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const CreateEffectResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.CreateEffectResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "CreateEffectResponse{";
    _aidl_os << "id: " << ::android::internal::ToString(id);
    _aidl_os << ", enabled: " << ::android::internal::ToString(enabled);
    _aidl_os << ", effect: " << ::android::internal::ToString(effect);
    _aidl_os << ", desc: " << ::android::internal::ToString(desc);
    _aidl_os << ", alreadyExists: " << ::android::internal::ToString(alreadyExists);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class CreateEffectResponse
}  // namespace media
}  // namespace android
