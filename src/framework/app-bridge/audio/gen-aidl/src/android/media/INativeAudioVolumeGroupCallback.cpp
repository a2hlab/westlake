/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging/android/media/INativeAudioVolumeGroupCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeAudioVolumeGroupCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/INativeAudioVolumeGroupCallback.h>
#include <android/media/BpNativeAudioVolumeGroupCallback.h>
namespace android {
namespace media {
DO_NOT_DIRECTLY_USE_ME_IMPLEMENT_META_INTERFACE(NativeAudioVolumeGroupCallback, "android.media.INativeAudioVolumeGroupCallback")
}  // namespace media
}  // namespace android
#include <android/media/BpNativeAudioVolumeGroupCallback.h>
#include <android/media/BnNativeAudioVolumeGroupCallback.h>
#include <binder/Parcel.h>

namespace android {
namespace media {

BpNativeAudioVolumeGroupCallback::BpNativeAudioVolumeGroupCallback(const ::android::sp<::android::IBinder>& _aidl_impl)
    : BpInterface<INativeAudioVolumeGroupCallback>(_aidl_impl){
}

::android::binder::Status BpNativeAudioVolumeGroupCallback::onAudioVolumeGroupChanged(const ::android::media::audio::common::AudioVolumeGroupChangeEvent& volumeChangeEvent) {
  ::android::Parcel _aidl_data;
  _aidl_data.markForBinder(remoteStrong());
  ::android::status_t _aidl_ret_status = ::android::OK;
  ::android::binder::Status _aidl_status;
  _aidl_ret_status = _aidl_data.writeInterfaceToken(getInterfaceDescriptor());
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeParcelable(volumeChangeEvent);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = remote()->transact(BnNativeAudioVolumeGroupCallback::TRANSACTION_onAudioVolumeGroupChanged, _aidl_data, nullptr, ::android::IBinder::FLAG_ONEWAY);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_error:
  _aidl_status.setFromStatusT(_aidl_ret_status);
  return _aidl_status;
}

}  // namespace media
}  // namespace android
#include <android/media/BnNativeAudioVolumeGroupCallback.h>
#include <binder/Parcel.h>
#include <binder/Stability.h>

static const char* INativeAudioVolumeGroupCallback_names[] = {
  "onAudioVolumeGroupChanged",
};

alignas(16) static const ::android::TransactionCodeData INativeAudioVolumeGroupCallback_data = {
  .totalSize = sizeof(::android::TransactionCodeData),
  .backendType = "cpp",
  .names = INativeAudioVolumeGroupCallback_names,
  .count = 1,
};

namespace android {
namespace media {

BnNativeAudioVolumeGroupCallback::BnNativeAudioVolumeGroupCallback()
{
  ::android::internal::Stability::markCompilationUnit(this);
  ::android::BBinder::setTransactionCodeMap(&INativeAudioVolumeGroupCallback_data);
}

::android::status_t BnNativeAudioVolumeGroupCallback::onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) {
  ::android::status_t _aidl_ret_status = ::android::OK;
  switch (_aidl_code) {
  case BnNativeAudioVolumeGroupCallback::TRANSACTION_onAudioVolumeGroupChanged:
  {
    ::android::media::audio::common::AudioVolumeGroupChangeEvent in_volumeChangeEvent;
    if (!(_aidl_data.checkInterface(this))) {
      _aidl_ret_status = ::android::BAD_TYPE;
      break;
    }
    _aidl_ret_status = _aidl_data.readParcelable(&in_volumeChangeEvent);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    ::android::binder::Status _aidl_status(onAudioVolumeGroupChanged(in_volumeChangeEvent));
  }
  break;
  default:
  {
    _aidl_ret_status = ::android::BBinder::onTransact(_aidl_code, _aidl_data, _aidl_reply, _aidl_flags);
  }
  break;
  }
  if (_aidl_ret_status == ::android::UNEXPECTED_NULL) {
    _aidl_ret_status = ::android::binder::Status::fromExceptionCode(::android::binder::Status::EX_NULL_POINTER).writeOverParcel(_aidl_reply);
  }
  return _aidl_ret_status;
}

}  // namespace media
}  // namespace android
