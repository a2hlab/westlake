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
#include <utils/Errors.h>
#include <com/android/internal/app/IAppOpsCallback.h>

namespace com {
namespace android {
namespace internal {
namespace app {
class LIBBINDER_EXPORTED BpAppOpsCallback : public ::android::BpInterface<IAppOpsCallback> {
public:
  explicit BpAppOpsCallback(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAppOpsCallback() = default;
  ::android::binder::Status opChanged(int32_t op, int32_t uid, const ::android::String16& packageName, const ::android::String16& persistentDeviceId) override;
};  // class BpAppOpsCallback
}  // namespace app
}  // namespace internal
}  // namespace android
}  // namespace com
