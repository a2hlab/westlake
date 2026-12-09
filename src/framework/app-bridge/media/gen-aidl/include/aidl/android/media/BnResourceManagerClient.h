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
#include <cassert>

#ifndef __BIONIC__
#ifndef __assert2
#define __assert2(a,b,c,d) ((void)0)
#endif
#endif

namespace aidl {
namespace android {
namespace media {
class BnResourceManagerClient : public ::ndk::BnCInterface<IResourceManagerClient> {
public:
  BnResourceManagerClient();
  virtual ~BnResourceManagerClient();
protected:
  ::ndk::SpAIBinder createBinder() override;
private:
};
class IResourceManagerClientDelegator : public BnResourceManagerClient {
public:
  explicit IResourceManagerClientDelegator(const std::shared_ptr<IResourceManagerClient> &impl) : _impl(impl) {
  }

  ::ndk::ScopedAStatus reclaimResource(bool* _aidl_return) override {
    return _impl->reclaimResource(_aidl_return);
  }
  ::ndk::ScopedAStatus getName(std::string* _aidl_return) override {
    return _impl->getName(_aidl_return);
  }
protected:
private:
  std::shared_ptr<IResourceManagerClient> _impl;
};

}  // namespace media
}  // namespace android
}  // namespace aidl
