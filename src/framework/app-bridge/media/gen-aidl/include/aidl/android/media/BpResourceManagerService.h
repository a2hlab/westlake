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

namespace aidl {
namespace android {
namespace media {
class BpResourceManagerService : public ::ndk::BpCInterface<IResourceManagerService> {
public:
  explicit BpResourceManagerService(const ::ndk::SpAIBinder& binder);
  virtual ~BpResourceManagerService();

  ::ndk::ScopedAStatus config(const std::vector<::aidl::android::media::MediaResourcePolicyParcel>& in_policies) override;
  ::ndk::ScopedAStatus addResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override;
  ::ndk::ScopedAStatus updateResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override;
  ::ndk::ScopedAStatus removeResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override;
  ::ndk::ScopedAStatus removeClient(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override;
  ::ndk::ScopedAStatus reclaimResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources, bool* _aidl_return) override;
  ::ndk::ScopedAStatus overridePid(int32_t in_originalPid, int32_t in_newPid) override;
  ::ndk::ScopedAStatus overrideProcessInfo(const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, int32_t in_pid, int32_t in_procState, int32_t in_oomScore) override;
  ::ndk::ScopedAStatus markClientForPendingRemoval(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override;
  ::ndk::ScopedAStatus reclaimResourcesFromClientsPendingRemoval(int32_t in_pid) override;
  ::ndk::ScopedAStatus notifyClientCreated(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) override;
  ::ndk::ScopedAStatus notifyClientStarted(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override;
  ::ndk::ScopedAStatus notifyClientStopped(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override;
  ::ndk::ScopedAStatus notifyClientConfigChanged(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) override;
  ::ndk::ScopedAStatus getMediaResourceUsageReport(std::vector<::aidl::android::media::MediaResourceParcel>* out_resources) override;
  ::ndk::ScopedAStatus registerSystemResource(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) override;
  ::ndk::ScopedAStatus checkResourceAvailability(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resourcesNeeded, bool* _aidl_return) override;
};
}  // namespace media
}  // namespace android
}  // namespace aidl
