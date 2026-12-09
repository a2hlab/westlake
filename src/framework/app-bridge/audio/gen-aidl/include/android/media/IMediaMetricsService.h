/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --structured --version 1 --hash notfrozen --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging/android/media/IMediaMetricsService.cpp.d -h out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging -Nframeworks/av/media/libmediametrics/aidl frameworks/av/media/libmediametrics/aidl/android/media/IMediaMetricsService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/metrics/StructuredItem.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/String16.h>
#include <utils/StrongPointer.h>

namespace android::media::metrics {
class StructuredItem;
}  // namespace android::media::metrics
namespace android {
namespace media {
class LIBBINDER_EXPORTED IMediaMetricsServiceDelegator;

class LIBBINDER_EXPORTED IMediaMetricsService : public ::android::IInterface {
public:
  typedef IMediaMetricsServiceDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(MediaMetricsService)
  static inline const int32_t VERSION = 1;
  static inline const std::string HASH = "notfrozen";
  virtual ::android::binder::Status submitStructuredItem(const ::android::media::metrics::StructuredItem& p) = 0;
  virtual int32_t getInterfaceVersion() = 0;
  virtual std::string getInterfaceHash() = 0;
};  // class IMediaMetricsService

class LIBBINDER_EXPORTED IMediaMetricsServiceDefault : public IMediaMetricsService {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status submitStructuredItem(const ::android::media::metrics::StructuredItem& /*p*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  int32_t getInterfaceVersion() override {
    return 0;
  }
  std::string getInterfaceHash() override {
    return "";
  }
};  // class IMediaMetricsServiceDefault
}  // namespace media
}  // namespace android
