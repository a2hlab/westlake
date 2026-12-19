/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioFlingerClient.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioFlingerClient.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/IAudioFlingerClient.h>
#include <android/media/BpAudioFlingerClient.h>
namespace android {
namespace media {
DO_NOT_DIRECTLY_USE_ME_IMPLEMENT_META_INTERFACE(AudioFlingerClient, "android.media.IAudioFlingerClient")
}  // namespace media
}  // namespace android
#include <android/media/BpAudioFlingerClient.h>
#include <android/media/BnAudioFlingerClient.h>
#include <binder/Parcel.h>

namespace android {
namespace media {

BpAudioFlingerClient::BpAudioFlingerClient(const ::android::sp<::android::IBinder>& _aidl_impl)
    : BpInterface<IAudioFlingerClient>(_aidl_impl){
}

::android::binder::Status BpAudioFlingerClient::ioConfigChanged(::android::media::AudioIoConfigEvent event, const ::android::media::AudioIoDescriptor& ioDesc) {
  ::android::Parcel _aidl_data;
  _aidl_data.markForBinder(remoteStrong());
  ::android::status_t _aidl_ret_status = ::android::OK;
  ::android::binder::Status _aidl_status;
  _aidl_ret_status = _aidl_data.writeInterfaceToken(getInterfaceDescriptor());
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeInt32(static_cast<int32_t>(event));
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeParcelable(ioDesc);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = remote()->transact(BnAudioFlingerClient::TRANSACTION_ioConfigChanged, _aidl_data, nullptr, ::android::IBinder::FLAG_ONEWAY);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_error:
  _aidl_status.setFromStatusT(_aidl_ret_status);
  return _aidl_status;
}

::android::binder::Status BpAudioFlingerClient::onSupportedLatencyModesChanged(int32_t output, const ::std::vector<::android::media::audio::common::AudioLatencyMode>& latencyModes) {
  ::android::Parcel _aidl_data;
  _aidl_data.markForBinder(remoteStrong());
  ::android::status_t _aidl_ret_status = ::android::OK;
  ::android::binder::Status _aidl_status;
  _aidl_ret_status = _aidl_data.writeInterfaceToken(getInterfaceDescriptor());
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeInt32(output);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeEnumVector(latencyModes);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = remote()->transact(BnAudioFlingerClient::TRANSACTION_onSupportedLatencyModesChanged, _aidl_data, nullptr, ::android::IBinder::FLAG_ONEWAY);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_error:
  _aidl_status.setFromStatusT(_aidl_ret_status);
  return _aidl_status;
}

}  // namespace media
}  // namespace android
#include <android/media/BnAudioFlingerClient.h>
#include <binder/Parcel.h>
#include <binder/Stability.h>

static const char* IAudioFlingerClient_names[] = {
  "ioConfigChanged",
  "onSupportedLatencyModesChanged",
};

alignas(16) static const ::android::TransactionCodeData IAudioFlingerClient_data = {
  .totalSize = sizeof(::android::TransactionCodeData),
  .backendType = "cpp",
  .names = IAudioFlingerClient_names,
  .count = 2,
};

namespace android {
namespace media {

BnAudioFlingerClient::BnAudioFlingerClient()
{
  ::android::internal::Stability::markCompilationUnit(this);
  ::android::BBinder::setTransactionCodeMap(&IAudioFlingerClient_data);
}

::android::status_t BnAudioFlingerClient::onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) {
  ::android::status_t _aidl_ret_status = ::android::OK;
  switch (_aidl_code) {
  case BnAudioFlingerClient::TRANSACTION_ioConfigChanged:
  {
    ::android::media::AudioIoConfigEvent in_event;
    ::android::media::AudioIoDescriptor in_ioDesc;
    if (!(_aidl_data.checkInterface(this))) {
      _aidl_ret_status = ::android::BAD_TYPE;
      break;
    }
    _aidl_ret_status = _aidl_data.readInt32(reinterpret_cast<int32_t *>(&in_event));
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    _aidl_ret_status = _aidl_data.readParcelable(&in_ioDesc);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    ::android::binder::Status _aidl_status(ioConfigChanged(in_event, in_ioDesc));
  }
  break;
  case BnAudioFlingerClient::TRANSACTION_onSupportedLatencyModesChanged:
  {
    int32_t in_output;
    ::std::vector<::android::media::audio::common::AudioLatencyMode> in_latencyModes;
    if (!(_aidl_data.checkInterface(this))) {
      _aidl_ret_status = ::android::BAD_TYPE;
      break;
    }
    _aidl_ret_status = _aidl_data.readInt32(&in_output);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    _aidl_ret_status = _aidl_data.readEnumVector(&in_latencyModes);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    ::android::binder::Status _aidl_status(onSupportedLatencyModesChanged(in_output, in_latencyModes));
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
