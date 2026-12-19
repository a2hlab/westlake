/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging/com/android/internal/app/IAppOpsCallback.cpp.d -h out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl-cpp-source/gen/staging -Nframeworks/native/libs/permission/aidl frameworks/native/libs/permission/aidl/com/android/internal/app/IAppOpsCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/String16.h>
#include <utils/StrongPointer.h>

namespace com {
namespace android {
namespace internal {
namespace app {
class LIBBINDER_EXPORTED IAppOpsCallbackDelegator;

class LIBBINDER_EXPORTED IAppOpsCallback : public ::android::IInterface {
public:
  typedef IAppOpsCallbackDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AppOpsCallback)
  virtual ::android::binder::Status opChanged(int32_t op, int32_t uid, const ::android::String16& packageName, const ::android::String16& persistentDeviceId) = 0;
};  // class IAppOpsCallback

class LIBBINDER_EXPORTED IAppOpsCallbackDefault : public IAppOpsCallback {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status opChanged(int32_t /*op*/, int32_t /*uid*/, const ::android::String16& /*packageName*/, const ::android::String16& /*persistentDeviceId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAppOpsCallbackDefault
}  // namespace app
}  // namespace internal
}  // namespace android
}  // namespace com
