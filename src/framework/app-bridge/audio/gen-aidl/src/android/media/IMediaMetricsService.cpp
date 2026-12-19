/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --structured --version 1 --hash notfrozen --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging/android/media/IMediaMetricsService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging -Nframeworks/av/media/libmediametrics/aidl frameworks/av/media/libmediametrics/aidl/android/media/IMediaMetricsService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/media/IMediaMetricsService.h>
#include <android/media/BpMediaMetricsService.h>
namespace android {
namespace media {
DO_NOT_DIRECTLY_USE_ME_IMPLEMENT_META_INTERFACE(MediaMetricsService, "android.media.IMediaMetricsService")
}  // namespace media
}  // namespace android
#include <android/media/BpMediaMetricsService.h>
#include <android/media/BnMediaMetricsService.h>
#include <binder/Parcel.h>

namespace android {
namespace media {

BpMediaMetricsService::BpMediaMetricsService(const ::android::sp<::android::IBinder>& _aidl_impl)
    : BpInterface<IMediaMetricsService>(_aidl_impl){
}

::android::binder::Status BpMediaMetricsService::submitStructuredItem(const ::android::media::metrics::StructuredItem& p) {
  ::android::Parcel _aidl_data;
  _aidl_data.markForBinder(remoteStrong());
  ::android::status_t _aidl_ret_status = ::android::OK;
  ::android::binder::Status _aidl_status;
  _aidl_ret_status = _aidl_data.writeInterfaceToken(getInterfaceDescriptor());
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeParcelable(p);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = remote()->transact(BnMediaMetricsService::TRANSACTION_submitStructuredItem, _aidl_data, nullptr, ::android::IBinder::FLAG_ONEWAY);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_error:
  _aidl_status.setFromStatusT(_aidl_ret_status);
  return _aidl_status;
}

int32_t BpMediaMetricsService::getInterfaceVersion() {
  if (cached_version_ == -1) {
    ::android::Parcel data;
    ::android::Parcel reply;
    data.writeInterfaceToken(getInterfaceDescriptor());
    ::android::status_t err = remote()->transact(BnMediaMetricsService::TRANSACTION_getInterfaceVersion, data, &reply);
    if (err == ::android::OK) {
      ::android::binder::Status _aidl_status;
      err = _aidl_status.readFromParcel(reply);
      if (err == ::android::OK && _aidl_status.isOk()) {
        cached_version_ = reply.readInt32();
      }
    }
  }
  return cached_version_;
}


std::string BpMediaMetricsService::getInterfaceHash() {
  ::std::string hash;
  ::android::Parcel data;
  ::android::Parcel reply;
  data.writeInterfaceToken(getInterfaceDescriptor());
  ::android::status_t err = remote()->transact(BnMediaMetricsService::TRANSACTION_getInterfaceHash, data, &reply);
  if (err == ::android::OK) {
    ::android::binder::Status _aidl_status;
    err = _aidl_status.readFromParcel(reply);
    if (err == ::android::OK && _aidl_status.isOk()) {
      reply.readUtf8FromUtf16(&hash);
    }
  }
  return hash;
}

}  // namespace media
}  // namespace android
#include <android/media/BnMediaMetricsService.h>
#include <binder/Parcel.h>
#include <binder/Stability.h>

static const char* IMediaMetricsService_names[] = {
  "submitStructuredItem",
};

alignas(16) static const ::android::TransactionCodeData IMediaMetricsService_data = {
  .totalSize = sizeof(::android::TransactionCodeData),
  .backendType = "cpp",
  .names = IMediaMetricsService_names,
  .count = 1,
};

namespace android {
namespace media {

BnMediaMetricsService::BnMediaMetricsService()
{
  ::android::internal::Stability::markCompilationUnit(this);
  ::android::BBinder::setTransactionCodeMap(&IMediaMetricsService_data);
}

::android::status_t BnMediaMetricsService::onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) {
  ::android::status_t _aidl_ret_status = ::android::OK;
  switch (_aidl_code) {
  case BnMediaMetricsService::TRANSACTION_submitStructuredItem:
  {
    ::android::media::metrics::StructuredItem in_p;
    if (!(_aidl_data.checkInterface(this))) {
      _aidl_ret_status = ::android::BAD_TYPE;
      break;
    }
    _aidl_ret_status = _aidl_data.readParcelable(&in_p);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    if (auto st = _aidl_data.enforceNoDataAvail(); !st.isOk()) {
      _aidl_ret_status = st.writeToParcel(_aidl_reply);
      break;
    }
    ::android::binder::Status _aidl_status(submitStructuredItem(in_p));
  }
  break;
  case BnMediaMetricsService::TRANSACTION_getInterfaceVersion:
  {
    _aidl_data.checkInterface(this);
    _aidl_reply->writeNoException();
    _aidl_reply->writeInt32(IMediaMetricsService::VERSION);
  }
  break;
  case BnMediaMetricsService::TRANSACTION_getInterfaceHash:
  {
    _aidl_data.checkInterface(this);
    _aidl_reply->writeNoException();
    _aidl_reply->writeUtf8AsUtf16(IMediaMetricsService::HASH);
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

int32_t BnMediaMetricsService::getInterfaceVersion() {
  return IMediaMetricsService::VERSION;
}
std::string BnMediaMetricsService::getInterfaceHash() {
  return IMediaMetricsService::HASH;
}
}  // namespace media
}  // namespace android
