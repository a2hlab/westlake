/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging/android/permission/IPermissionChecker.cpp.d -h out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging -Nframeworks/native/libs/permission/aidl frameworks/native/libs/permission/aidl/android/permission/IPermissionChecker.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/permission/IPermissionChecker.h>

namespace android {
namespace permission {
class LIBBINDER_EXPORTED BpPermissionChecker : public ::android::BpInterface<IPermissionChecker> {
public:
  explicit BpPermissionChecker(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpPermissionChecker() = default;
  ::android::binder::Status checkPermission(const ::android::String16& permission, const ::android::content::AttributionSourceState& attributionSource, const ::std::optional<::android::String16>& message, bool forDataDelivery, bool startDataDelivery, bool fromDatasource, int32_t attributedOp, int32_t* _aidl_return) override;
  ::android::binder::Status finishDataDelivery(int32_t op, const ::android::content::AttributionSourceState& attributionSource, bool fromDatasource) override;
  ::android::binder::Status checkOp(int32_t op, const ::android::content::AttributionSourceState& attributionSource, const ::android::String16& message, bool forDataDelivery, bool startDataDelivery, int32_t* _aidl_return) override;
};  // class BpPermissionChecker
}  // namespace permission
}  // namespace android
