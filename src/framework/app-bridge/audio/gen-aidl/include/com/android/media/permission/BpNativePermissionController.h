/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging/com/android/media/permission/INativePermissionController.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/com/android/media/permission/INativePermissionController.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <com/android/media/permission/INativePermissionController.h>

namespace com {
namespace android {
namespace media {
namespace permission {
class LIBBINDER_EXPORTED BpNativePermissionController : public ::android::BpInterface<INativePermissionController> {
public:
  explicit BpNativePermissionController(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpNativePermissionController() = default;
  ::android::binder::Status populatePackagesForUids(const ::std::vector<::com::android::media::permission::UidPackageState>& initialPackageStates) override;
  ::android::binder::Status updatePackagesForUid(const ::com::android::media::permission::UidPackageState& newPackageState) override;
  ::android::binder::Status populatePermissionState(::com::android::media::permission::PermissionEnum perm, const ::std::vector<int32_t>& uids) override;
};  // class BpNativePermissionController
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
