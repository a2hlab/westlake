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
#include <binder/Status.h>
#include <binder/Trace.h>
#include <com/android/media/permission/PermissionEnum.h>
#include <com/android/media/permission/UidPackageState.h>
#include <cstdint>
#include <utils/StrongPointer.h>
#include <vector>

namespace com::android::media::permission {
class UidPackageState;
}  // namespace com::android::media::permission
namespace com {
namespace android {
namespace media {
namespace permission {
class LIBBINDER_EXPORTED INativePermissionControllerDelegator;

class LIBBINDER_EXPORTED INativePermissionController : public ::android::IInterface {
public:
  typedef INativePermissionControllerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(NativePermissionController)
  virtual ::android::binder::Status populatePackagesForUids(const ::std::vector<::com::android::media::permission::UidPackageState>& initialPackageStates) = 0;
  virtual ::android::binder::Status updatePackagesForUid(const ::com::android::media::permission::UidPackageState& newPackageState) = 0;
  virtual ::android::binder::Status populatePermissionState(::com::android::media::permission::PermissionEnum perm, const ::std::vector<int32_t>& uids) = 0;
};  // class INativePermissionController

class LIBBINDER_EXPORTED INativePermissionControllerDefault : public INativePermissionController {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status populatePackagesForUids(const ::std::vector<::com::android::media::permission::UidPackageState>& /*initialPackageStates*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status updatePackagesForUid(const ::com::android::media::permission::UidPackageState& /*newPackageState*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status populatePermissionState(::com::android::media::permission::PermissionEnum /*perm*/, const ::std::vector<int32_t>& /*uids*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class INativePermissionControllerDefault
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
