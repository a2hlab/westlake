/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/IResourceManagerService.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/IResourceManagerService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include "aidl/android/media/IResourceManagerService.h"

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
class BnResourceManagerService : public ::ndk::BnCInterface<IResourceManagerService> {
public:
  BnResourceManagerService();
  virtual ~BnResourceManagerService();
protected:
  ::ndk::SpAIBinder createBinder() override;
private:
};
class IResourceManagerServiceDelegator : public BnResourceManagerService {
public:
  explicit IResourceManagerServiceDelegator(const std::shared_ptr<IResourceManagerService> &impl) : _impl(impl) {
  }

  ::ndk::ScopedAStatus config(const std::vector<::aidl::android::media::MediaResourcePolicyParcel>& in_policies) override {
    return _impl->config(in_policies);
  }
  ::ndk::ScopedAStatus addResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override {
    return _impl->addResource(in_clientInfo, in_client, in_resources);
  }
  ::ndk::ScopedAStatus updateResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override {
    return _impl->updateResource(in_clientInfo, in_resources);
  }
  ::ndk::ScopedAStatus removeResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override {
    return _impl->removeResource(in_clientInfo, in_resources);
  }
  ::ndk::ScopedAStatus removeClient(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override {
    return _impl->removeClient(in_clientInfo);
  }
  ::ndk::ScopedAStatus reclaimResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources, bool* _aidl_return) override {
    return _impl->reclaimResource(in_clientInfo, in_resources, _aidl_return);
  }
  ::ndk::ScopedAStatus overridePid(int32_t in_originalPid, int32_t in_newPid) override {
    return _impl->overridePid(in_originalPid, in_newPid);
  }
  ::ndk::ScopedAStatus overrideProcessInfo(const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, int32_t in_pid, int32_t in_procState, int32_t in_oomScore) override {
    return _impl->overrideProcessInfo(in_client, in_pid, in_procState, in_oomScore);
  }
  ::ndk::ScopedAStatus markClientForPendingRemoval(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override {
    return _impl->markClientForPendingRemoval(in_clientInfo);
  }
  ::ndk::ScopedAStatus reclaimResourcesFromClientsPendingRemoval(int32_t in_pid) override {
    return _impl->reclaimResourcesFromClientsPendingRemoval(in_pid);
  }
  ::ndk::ScopedAStatus notifyClientCreated(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override {
    return _impl->notifyClientCreated(in_clientInfo);
  }
  ::ndk::ScopedAStatus notifyClientStarted(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override {
    return _impl->notifyClientStarted(in_clientConfig);
  }
  ::ndk::ScopedAStatus notifyClientStopped(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override {
    return _impl->notifyClientStopped(in_clientConfig);
  }
  ::ndk::ScopedAStatus notifyClientConfigChanged(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override {
    return _impl->notifyClientConfigChanged(in_clientConfig);
  }
  ::ndk::ScopedAStatus getMediaResourceUsageReport(std::vector<::aidl::android::media::MediaResourceParcel>* out_resources) override {
    return _impl->getMediaResourceUsageReport(out_resources);
  }
  ::ndk::ScopedAStatus registerSystemResource(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override {
    return _impl->registerSystemResource(in_resources);
  }
  ::ndk::ScopedAStatus checkResourceAvailability(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resourcesNeeded, bool* _aidl_return) override {
    return _impl->checkResourceAvailability(in_resourcesNeeded, _aidl_return);
  }
protected:
private:
  std::shared_ptr<IResourceManagerService> _impl;
};

}  // namespace media
}  // namespace android
}  // namespace aidl
