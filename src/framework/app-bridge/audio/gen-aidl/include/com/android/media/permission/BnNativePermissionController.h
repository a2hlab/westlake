/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging/com/android/media/permission/INativePermissionController.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/com/android/media/permission/INativePermissionController.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <com/android/media/permission/INativePermissionController.h>
#include <binder/Delegate.h>
#include <com/android/media/permission/BnNativePermissionController.h>


namespace com {
namespace android {
namespace media {
namespace permission {
class LIBBINDER_EXPORTED BnNativePermissionController : public ::android::BnInterface<INativePermissionController> {
public:
  static constexpr uint32_t TRANSACTION_populatePackagesForUids = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_updatePackagesForUid = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_populatePermissionState = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  explicit BnNativePermissionController();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnNativePermissionController

class LIBBINDER_EXPORTED INativePermissionControllerDelegator : public BnNativePermissionController {
public:
  explicit INativePermissionControllerDelegator(const ::android::sp<INativePermissionController> &impl) : _aidl_delegate(impl) {}

  ::android::sp<INativePermissionController> getImpl() { return _aidl_delegate; }
  ::android::binder::Status populatePackagesForUids(const ::std::vector<::com::android::media::permission::UidPackageState>& initialPackageStates) override {
    return _aidl_delegate->populatePackagesForUids(initialPackageStates);
  }
  ::android::binder::Status updatePackagesForUid(const ::com::android::media::permission::UidPackageState& newPackageState) override {
    return _aidl_delegate->updatePackagesForUid(newPackageState);
  }
  ::android::binder::Status populatePermissionState(::com::android::media::permission::PermissionEnum perm, const ::std::vector<int32_t>& uids) override {
    return _aidl_delegate->populatePermissionState(perm, uids);
  }
private:
  ::android::sp<INativePermissionController> _aidl_delegate;
};  // class INativePermissionControllerDelegator
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
