/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging/android/permission/IPermissionChecker.cpp.d -h out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging -Nframeworks/native/libs/permission/aidl frameworks/native/libs/permission/aidl/android/permission/IPermissionChecker.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/permission/IPermissionChecker.h>
#include <android/permission/BnPermissionChecker.h>
#include <binder/Delegate.h>


namespace android {
namespace permission {
class LIBBINDER_EXPORTED BnPermissionChecker : public ::android::BnInterface<IPermissionChecker> {
public:
  static constexpr uint32_t TRANSACTION_checkPermission = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_finishDataDelivery = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_checkOp = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  explicit BnPermissionChecker();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnPermissionChecker

class LIBBINDER_EXPORTED IPermissionCheckerDelegator : public BnPermissionChecker {
public:
  explicit IPermissionCheckerDelegator(const ::android::sp<IPermissionChecker> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IPermissionChecker> getImpl() { return _aidl_delegate; }
  ::android::binder::Status checkPermission(const ::android::String16& permission, const ::android::content::AttributionSourceState& attributionSource, const ::std::optional<::android::String16>& message, bool forDataDelivery, bool startDataDelivery, bool fromDatasource, int32_t attributedOp, int32_t* _aidl_return) override {
    return _aidl_delegate->checkPermission(permission, attributionSource, message, forDataDelivery, startDataDelivery, fromDatasource, attributedOp, _aidl_return);
  }
  ::android::binder::Status finishDataDelivery(int32_t op, const ::android::content::AttributionSourceState& attributionSource, bool fromDatasource) override {
    return _aidl_delegate->finishDataDelivery(op, attributionSource, fromDatasource);
  }
  ::android::binder::Status checkOp(int32_t op, const ::android::content::AttributionSourceState& attributionSource, const ::android::String16& message, bool forDataDelivery, bool startDataDelivery, int32_t* _aidl_return) override {
    return _aidl_delegate->checkOp(op, attributionSource, message, forDataDelivery, startDataDelivery, _aidl_return);
  }
private:
  ::android::sp<IPermissionChecker> _aidl_delegate;
};  // class IPermissionCheckerDelegator
}  // namespace permission
}  // namespace android
