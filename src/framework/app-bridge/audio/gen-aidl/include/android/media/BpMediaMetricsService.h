/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --structured --version 1 --hash notfrozen --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging/android/media/IMediaMetricsService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging -Nframeworks/av/media/libmediametrics/aidl frameworks/av/media/libmediametrics/aidl/android/media/IMediaMetricsService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/RpcThreads.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IMediaMetricsService.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpMediaMetricsService : public ::android::BpInterface<IMediaMetricsService> {
public:
  explicit BpMediaMetricsService(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpMediaMetricsService() = default;
  ::android::binder::Status submitStructuredItem(const ::android::media::metrics::StructuredItem& p) override;
  int32_t getInterfaceVersion() override;
  std::string getInterfaceHash() override;
private:
  int32_t cached_version_ = -1;
};  // class BpMediaMetricsService
}  // namespace media
}  // namespace android
