/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/IResourceManagerClient.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/IResourceManagerClient.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include "aidl/android/media/IResourceManagerClient.h"

#include <android/binder_ibinder.h>

namespace aidl {
namespace android {
namespace media {
class BpResourceManagerClient : public ::ndk::BpCInterface<IResourceManagerClient> {
public:
  explicit BpResourceManagerClient(const ::ndk::SpAIBinder& binder);
  virtual ~BpResourceManagerClient();

  ::ndk::ScopedAStatus reclaimResource(bool* _aidl_return) override;
  ::ndk::ScopedAStatus getName(std::string* _aidl_return) override;
};
}  // namespace media
}  // namespace android
}  // namespace aidl
