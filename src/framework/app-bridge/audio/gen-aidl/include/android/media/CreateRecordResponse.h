/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/CreateRecordResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/CreateRecordResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/IAudioRecord.h>
#include <android/media/SharedFileRegion.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <tuple>
#include <utils/String16.h>

namespace android::media {
class IAudioRecord;
class SharedFileRegion;
}  // namespace android::media
namespace android::media::audio::common {
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED CreateRecordResponse : public ::android::Parcelable {
public:
  int32_t flags = 0;
  int64_t frameCount = 0L;
  int64_t notificationFrameCount = 0L;
  int32_t selectedDeviceId = 0;
  int32_t sessionId = 0;
  int32_t sampleRate = 0;
  int32_t inputId = 0;
  ::std::optional<::android::media::SharedFileRegion> cblk;
  ::std::optional<::android::media::SharedFileRegion> buffers;
  int32_t portId = 0;
  ::android::sp<::android::media::IAudioRecord> audioRecord;
  ::android::media::audio::common::AudioConfigBase serverConfig;
  ::android::media::audio::common::AudioConfigBase halConfig;
  inline bool operator==(const CreateRecordResponse& _rhs) const {
    return std::tie(flags, frameCount, notificationFrameCount, selectedDeviceId, sessionId, sampleRate, inputId, cblk, buffers, portId, audioRecord, serverConfig, halConfig) == std::tie(_rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceId, _rhs.sessionId, _rhs.sampleRate, _rhs.inputId, _rhs.cblk, _rhs.buffers, _rhs.portId, _rhs.audioRecord, _rhs.serverConfig, _rhs.halConfig);
  }
  inline bool operator<(const CreateRecordResponse& _rhs) const {
    return std::tie(flags, frameCount, notificationFrameCount, selectedDeviceId, sessionId, sampleRate, inputId, cblk, buffers, portId, audioRecord, serverConfig, halConfig) < std::tie(_rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceId, _rhs.sessionId, _rhs.sampleRate, _rhs.inputId, _rhs.cblk, _rhs.buffers, _rhs.portId, _rhs.audioRecord, _rhs.serverConfig, _rhs.halConfig);
  }
  inline bool operator!=(const CreateRecordResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const CreateRecordResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const CreateRecordResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const CreateRecordResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.CreateRecordResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "CreateRecordResponse{";
    _aidl_os << "flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", frameCount: " << ::android::internal::ToString(frameCount);
    _aidl_os << ", notificationFrameCount: " << ::android::internal::ToString(notificationFrameCount);
    _aidl_os << ", selectedDeviceId: " << ::android::internal::ToString(selectedDeviceId);
    _aidl_os << ", sessionId: " << ::android::internal::ToString(sessionId);
    _aidl_os << ", sampleRate: " << ::android::internal::ToString(sampleRate);
    _aidl_os << ", inputId: " << ::android::internal::ToString(inputId);
    _aidl_os << ", cblk: " << ::android::internal::ToString(cblk);
    _aidl_os << ", buffers: " << ::android::internal::ToString(buffers);
    _aidl_os << ", portId: " << ::android::internal::ToString(portId);
    _aidl_os << ", audioRecord: " << ::android::internal::ToString(audioRecord);
    _aidl_os << ", serverConfig: " << ::android::internal::ToString(serverConfig);
    _aidl_os << ", halConfig: " << ::android::internal::ToString(halConfig);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class CreateRecordResponse
}  // namespace media
}  // namespace android
