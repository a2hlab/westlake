/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging/android/permission/IPermissionChecker.cpp.d -h out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging -Nframeworks/native/libs/permission/aidl frameworks/native/libs/permission/aidl/android/permission/IPermissionChecker.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/content/AttributionSourceState.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <optional>
#include <utils/String16.h>
#include <utils/StrongPointer.h>

namespace android::content {
class AttributionSourceState;
}  // namespace android::content
namespace android {
namespace permission {
class LIBBINDER_EXPORTED IPermissionCheckerDelegator;

class LIBBINDER_EXPORTED IPermissionChecker : public ::android::IInterface {
public:
  typedef IPermissionCheckerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(PermissionChecker)
  enum : int32_t { PERMISSION_GRANTED = 0 };
  enum : int32_t { PERMISSION_SOFT_DENIED = 1 };
  enum : int32_t { PERMISSION_HARD_DENIED = 2 };
  virtual ::android::binder::Status checkPermission(const ::android::String16& permission, const ::android::content::AttributionSourceState& attributionSource, const ::std::optional<::android::String16>& message, bool forDataDelivery, bool startDataDelivery, bool fromDatasource, int32_t attributedOp, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status finishDataDelivery(int32_t op, const ::android::content::AttributionSourceState& attributionSource, bool fromDatasource) = 0;
  virtual ::android::binder::Status checkOp(int32_t op, const ::android::content::AttributionSourceState& attributionSource, const ::android::String16& message, bool forDataDelivery, bool startDataDelivery, int32_t* _aidl_return) = 0;
};  // class IPermissionChecker

class LIBBINDER_EXPORTED IPermissionCheckerDefault : public IPermissionChecker {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status checkPermission(const ::android::String16& /*permission*/, const ::android::content::AttributionSourceState& /*attributionSource*/, const ::std::optional<::android::String16>& /*message*/, bool /*forDataDelivery*/, bool /*startDataDelivery*/, bool /*fromDatasource*/, int32_t /*attributedOp*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status finishDataDelivery(int32_t /*op*/, const ::android::content::AttributionSourceState& /*attributionSource*/, bool /*fromDatasource*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status checkOp(int32_t /*op*/, const ::android::content::AttributionSourceState& /*attributionSource*/, const ::android::String16& /*message*/, bool /*forDataDelivery*/, bool /*startDataDelivery*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IPermissionCheckerDefault
}  // namespace permission
}  // namespace android
