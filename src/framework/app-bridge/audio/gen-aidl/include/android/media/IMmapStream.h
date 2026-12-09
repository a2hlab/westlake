/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStream.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStream.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioClient.h>
#include <android/media/IMmapStream.h>
#include <android/media/MmapBufferInfo.h>
#include <android/media/TimerQueueHandle.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioPlaybackRate.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::media {
class AudioClient;
class MmapBufferInfo;
class TimerQueueHandle;
}  // namespace android::media
namespace android::media::audio::common {
class AudioAttributes;
class AudioPlaybackRate;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED IMmapStreamDelegator;

class LIBBINDER_EXPORTED IMmapStream : public ::android::IInterface {
public:
  typedef IMmapStreamDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(MmapStream)
  class LIBBINDER_EXPORTED MmapStreamPosition : public ::android::Parcelable {
  public:
    int64_t timeNanos = 0L;
    int32_t positionFrames = 0;
    inline bool operator==(const MmapStreamPosition& _rhs) const {
      return std::tie(timeNanos, positionFrames) == std::tie(_rhs.timeNanos, _rhs.positionFrames);
    }
    inline bool operator<(const MmapStreamPosition& _rhs) const {
      return std::tie(timeNanos, positionFrames) < std::tie(_rhs.timeNanos, _rhs.positionFrames);
    }
    inline bool operator!=(const MmapStreamPosition& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const MmapStreamPosition& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const MmapStreamPosition& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const MmapStreamPosition& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.IMmapStream.MmapStreamPosition");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "MmapStreamPosition{";
      _aidl_os << "timeNanos: " << ::android::internal::ToString(timeNanos);
      _aidl_os << ", positionFrames: " << ::android::internal::ToString(positionFrames);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class MmapStreamPosition
  class LIBBINDER_EXPORTED MmapObservablePosition : public ::android::Parcelable {
  public:
    int64_t timeNanos = 0L;
    int64_t positionFrames = 0L;
    inline bool operator==(const MmapObservablePosition& _rhs) const {
      return std::tie(timeNanos, positionFrames) == std::tie(_rhs.timeNanos, _rhs.positionFrames);
    }
    inline bool operator<(const MmapObservablePosition& _rhs) const {
      return std::tie(timeNanos, positionFrames) < std::tie(_rhs.timeNanos, _rhs.positionFrames);
    }
    inline bool operator!=(const MmapObservablePosition& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const MmapObservablePosition& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const MmapObservablePosition& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const MmapObservablePosition& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.IMmapStream.MmapObservablePosition");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "MmapObservablePosition{";
      _aidl_os << "timeNanos: " << ::android::internal::ToString(timeNanos);
      _aidl_os << ", positionFrames: " << ::android::internal::ToString(positionFrames);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class MmapObservablePosition
  class LIBBINDER_EXPORTED MmapCreateTrackResponse : public ::android::Parcelable {
  public:
    int32_t portId = 0;
    int32_t ioHandle = 0;
    inline bool operator==(const MmapCreateTrackResponse& _rhs) const {
      return std::tie(portId, ioHandle) == std::tie(_rhs.portId, _rhs.ioHandle);
    }
    inline bool operator<(const MmapCreateTrackResponse& _rhs) const {
      return std::tie(portId, ioHandle) < std::tie(_rhs.portId, _rhs.ioHandle);
    }
    inline bool operator!=(const MmapCreateTrackResponse& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const MmapCreateTrackResponse& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const MmapCreateTrackResponse& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const MmapCreateTrackResponse& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.IMmapStream.MmapCreateTrackResponse");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "MmapCreateTrackResponse{";
      _aidl_os << "portId: " << ::android::internal::ToString(portId);
      _aidl_os << ", ioHandle: " << ::android::internal::ToString(ioHandle);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class MmapCreateTrackResponse
  virtual ::android::binder::Status createMmapBuffer(int32_t minSizeFrames, ::android::media::MmapBufferInfo* _aidl_return) = 0;
  virtual ::android::binder::Status getMmapPosition(::android::media::IMmapStream::MmapStreamPosition* _aidl_return) = 0;
  virtual ::android::binder::Status getObservablePosition(::android::media::IMmapStream::MmapObservablePosition* _aidl_return) = 0;
  virtual ::android::binder::Status createTrack(const ::android::media::AudioClient& client, const ::android::media::audio::common::AudioAttributes& attr, ::android::media::IMmapStream::MmapCreateTrackResponse* _aidl_return) = 0;
  virtual ::android::binder::Status startTrack(int32_t portId) = 0;
  virtual ::android::binder::Status stopTrack(int32_t portHandle) = 0;
  virtual ::android::binder::Status releaseTrack(int32_t portId) = 0;
  virtual ::android::binder::Status standby() = 0;
  virtual ::android::binder::Status reportData(const ::std::vector<uint8_t>& buffer) = 0;
  virtual ::android::binder::Status drain(int64_t wakeUpNanos, bool allowSoftWakeUp, ::android::media::TimerQueueHandle* handle) = 0;
  virtual ::android::binder::Status activate(const ::android::media::TimerQueueHandle& handle) = 0;
  virtual ::android::binder::Status setPlaybackParameters(const ::android::media::audio::common::AudioPlaybackRate& rate) = 0;
  virtual ::android::binder::Status getPlaybackParameters(::android::media::audio::common::AudioPlaybackRate* rate) = 0;
};  // class IMmapStream

class LIBBINDER_EXPORTED IMmapStreamDefault : public IMmapStream {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status createMmapBuffer(int32_t /*minSizeFrames*/, ::android::media::MmapBufferInfo* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getMmapPosition(::android::media::IMmapStream::MmapStreamPosition* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getObservablePosition(::android::media::IMmapStream::MmapObservablePosition* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status createTrack(const ::android::media::AudioClient& /*client*/, const ::android::media::audio::common::AudioAttributes& /*attr*/, ::android::media::IMmapStream::MmapCreateTrackResponse* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status startTrack(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stopTrack(int32_t /*portHandle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status releaseTrack(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status standby() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status reportData(const ::std::vector<uint8_t>& /*buffer*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status drain(int64_t /*wakeUpNanos*/, bool /*allowSoftWakeUp*/, ::android::media::TimerQueueHandle* /*handle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status activate(const ::android::media::TimerQueueHandle& /*handle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPlaybackParameters(const ::android::media::audio::common::AudioPlaybackRate& /*rate*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPlaybackParameters(::android::media::audio::common::AudioPlaybackRate* /*rate*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IMmapStreamDefault
}  // namespace media
}  // namespace android
