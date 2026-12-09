/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging/com/android/internal/app/IAppOpsCallback.cpp.d -h out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging -Nframeworks/native/libs/permission/aidl frameworks/native/libs/permission/aidl/com/android/internal/app/IAppOpsCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <com/android/internal/app/IAppOpsCallback.h>
#include <binder/Delegate.h>
#include <com/android/internal/app/BnAppOpsCallback.h>


namespace com {
namespace android {
namespace internal {
namespace app {
class LIBBINDER_EXPORTED BnAppOpsCallback : public ::android::BnInterface<IAppOpsCallback> {
public:
  static constexpr uint32_t TRANSACTION_opChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnAppOpsCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAppOpsCallback

class LIBBINDER_EXPORTED IAppOpsCallbackDelegator : public BnAppOpsCallback {
public:
  explicit IAppOpsCallbackDelegator(const ::android::sp<IAppOpsCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAppOpsCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status opChanged(int32_t op, int32_t uid, const ::android::String16& packageName, const ::android::String16& persistentDeviceId) override {
    return _aidl_delegate->opChanged(op, uid, packageName, persistentDeviceId);
  }
private:
  ::android::sp<IAppOpsCallback> _aidl_delegate;
};  // class IAppOpsCallbackDelegator
}  // namespace app
}  // namespace internal
}  // namespace android
}  // namespace com
