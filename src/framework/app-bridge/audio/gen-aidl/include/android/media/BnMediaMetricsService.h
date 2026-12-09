/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --structured --version 1 --hash notfrozen --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging/android/media/IMediaMetricsService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging -Nframeworks/av/media/libmediametrics/aidl frameworks/av/media/libmediametrics/aidl/android/media/IMediaMetricsService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IMediaMetricsService.h>
#include <android/media/BnMediaMetricsService.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnMediaMetricsService : public ::android::BnInterface<IMediaMetricsService> {
public:
  static constexpr uint32_t TRANSACTION_submitStructuredItem = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_getInterfaceVersion = ::android::IBinder::FIRST_CALL_TRANSACTION + 16777214;
  static constexpr uint32_t TRANSACTION_getInterfaceHash = ::android::IBinder::FIRST_CALL_TRANSACTION + 16777213;
  explicit BnMediaMetricsService();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
  int32_t getInterfaceVersion() override;
  std::string getInterfaceHash() override;
};  // class BnMediaMetricsService

class LIBBINDER_EXPORTED IMediaMetricsServiceDelegator : public BnMediaMetricsService {
public:
  explicit IMediaMetricsServiceDelegator(const ::android::sp<IMediaMetricsService> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IMediaMetricsService> getImpl() { return _aidl_delegate; }
  ::android::binder::Status submitStructuredItem(const ::android::media::metrics::StructuredItem& p) override {
    return _aidl_delegate->submitStructuredItem(p);
  }
  int32_t getInterfaceVersion() override {
    int32_t _delegator_ver = BnMediaMetricsService::getInterfaceVersion();
    int32_t _impl_ver = _aidl_delegate->getInterfaceVersion();
    return _delegator_ver < _impl_ver ? _delegator_ver : _impl_ver;
  }
  std::string getInterfaceHash() override {
    return _aidl_delegate->getInterfaceHash();
  }
private:
  ::android::sp<IMediaMetricsService> _aidl_delegate;
};  // class IMediaMetricsServiceDelegator
}  // namespace media
}  // namespace android
