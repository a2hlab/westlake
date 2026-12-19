/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalHeadroomListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalHeadroomListener.aidl ./out ./out/android/os/IThermalHeadroomListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#include <android/os/IThermalHeadroomListener.h>
#include <android/os/BpThermalHeadroomListener.h>
namespace android {
namespace os {
DO_NOT_DIRECTLY_USE_ME_IMPLEMENT_META_INTERFACE(ThermalHeadroomListener, "android.os.IThermalHeadroomListener")
}  // namespace os
}  // namespace android
#include <android/os/BpThermalHeadroomListener.h>
#include <android/os/BnThermalHeadroomListener.h>
#include <binder/Parcel.h>

namespace android {
namespace os {

BpThermalHeadroomListener::BpThermalHeadroomListener(const ::android::sp<::android::IBinder>& _aidl_impl)
    : BpInterface<IThermalHeadroomListener>(_aidl_impl){
}

::android::binder::Status BpThermalHeadroomListener::onHeadroomChange(float headroom, float forecastHeadroom, int32_t forecastSeconds, const ::std::vector<float>& thresholds) {
  ::android::Parcel _aidl_data;
  _aidl_data.markForBinder(remoteStrong());
  ::android::status_t _aidl_ret_status = ::android::OK;
  ::android::binder::Status _aidl_status;
  ::android::binder::ScopedTrace _aidl_trace(ATRACE_TAG_AIDL, "AIDL::cpp::IThermalHeadroomListener::onHeadroomChange::cppClient");
  _aidl_ret_status = _aidl_data.writeInterfaceToken(getInterfaceDescriptor());
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeFloat(headroom);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeFloat(forecastHeadroom);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeInt32(forecastSeconds);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = _aidl_data.writeFloatVector(thresholds);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_ret_status = remote()->transact(BnThermalHeadroomListener::TRANSACTION_onHeadroomChange, _aidl_data, nullptr, ::android::IBinder::FLAG_ONEWAY);
  if (((_aidl_ret_status) != (::android::OK))) {
    goto _aidl_error;
  }
  _aidl_error:
  _aidl_status.setFromStatusT(_aidl_ret_status);
  return _aidl_status;
}

}  // namespace os
}  // namespace android
#include <android/os/BnThermalHeadroomListener.h>
#include <binder/Parcel.h>
#include <binder/Stability.h>

static const char* IThermalHeadroomListener_names[] = {
  "onHeadroomChange",
};

alignas(16) static const ::android::TransactionCodeData IThermalHeadroomListener_data = {
  .totalSize = sizeof(::android::TransactionCodeData),
  .backendType = "cpp",
  .names = IThermalHeadroomListener_names,
  .count = 1,
};

namespace android {
namespace os {

BnThermalHeadroomListener::BnThermalHeadroomListener()
{
  ::android::internal::Stability::markCompilationUnit(this);
  ::android::BBinder::setTransactionCodeMap(&IThermalHeadroomListener_data);
}

::android::status_t BnThermalHeadroomListener::onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) {
  ::android::status_t _aidl_ret_status = ::android::OK;
  switch (_aidl_code) {
  case BnThermalHeadroomListener::TRANSACTION_onHeadroomChange:
  {
    float in_headroom;
    float in_forecastHeadroom;
    int32_t in_forecastSeconds;
    ::std::vector<float> in_thresholds;
    if (!(_aidl_data.checkInterface(this))) {
      _aidl_ret_status = ::android::BAD_TYPE;
      break;
    }
    ::android::binder::ScopedTrace _aidl_trace(ATRACE_TAG_AIDL, "AIDL::cpp::IThermalHeadroomListener::onHeadroomChange::cppServer");
    _aidl_ret_status = _aidl_data.readFloat(&in_headroom);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    _aidl_ret_status = _aidl_data.readFloat(&in_forecastHeadroom);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    _aidl_ret_status = _aidl_data.readInt32(&in_forecastSeconds);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    _aidl_ret_status = _aidl_data.readFloatVector(&in_thresholds);
    if (((_aidl_ret_status) != (::android::OK))) {
      break;
    }
    if (auto st = _aidl_data.enforceNoDataAvail(); !st.isOk()) {
      _aidl_ret_status = st.writeToParcel(_aidl_reply);
      break;
    }
    ::android::binder::Status _aidl_status(onHeadroomChange(in_headroom, in_forecastHeadroom, in_forecastSeconds, in_thresholds));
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

}  // namespace os
}  // namespace android
