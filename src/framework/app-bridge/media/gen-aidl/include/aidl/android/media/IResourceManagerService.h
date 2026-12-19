/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/IResourceManagerService.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/IResourceManagerService.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>
#include <android/binder_interface_utils.h>
#include <aidl/android/media/ClientConfigParcel.h>
#include <aidl/android/media/ClientInfoParcel.h>
#include <aidl/android/media/IResourceManagerClient.h>
#include <aidl/android/media/MediaResourceParcel.h>
#include <aidl/android/media/MediaResourcePolicyParcel.h>
#ifdef BINDER_STABILITY_SUPPORT
#include <android/binder_stability.h>
#endif  // BINDER_STABILITY_SUPPORT

namespace aidl::android::media {
class ClientConfigParcel;
class ClientInfoParcel;
class IResourceManagerClient;
class MediaResourceParcel;
class MediaResourcePolicyParcel;
}  // namespace aidl::android::media
namespace aidl {
namespace android {
namespace media {
class IResourceManagerServiceDelegator;

class IResourceManagerService : public ::ndk::ICInterface {
public:
  typedef IResourceManagerServiceDelegator DefaultDelegator;
  static const char* descriptor;
  IResourceManagerService();
  virtual ~IResourceManagerService();

  static const char* kPolicySupportsMultipleSecureCodecs;
  static const char* kPolicySupportsSecureWithNonSecureCodec;
  static constexpr uint32_t TRANSACTION_config = FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_addResource = FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_updateResource = FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_removeResource = FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_removeClient = FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_reclaimResource = FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_overridePid = FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_overrideProcessInfo = FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_markClientForPendingRemoval = FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_reclaimResourcesFromClientsPendingRemoval = FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_notifyClientCreated = FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_notifyClientStarted = FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_notifyClientStopped = FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_notifyClientConfigChanged = FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_getMediaResourceUsageReport = FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_registerSystemResource = FIRST_CALL_TRANSACTION + 15;
  static constexpr uint32_t TRANSACTION_checkResourceAvailability = FIRST_CALL_TRANSACTION + 16;

  static std::shared_ptr<IResourceManagerService> fromBinder(const ::ndk::SpAIBinder& binder);
  static binder_status_t writeToParcel(AParcel* parcel, const std::shared_ptr<IResourceManagerService>& instance);
  static binder_status_t readFromParcel(const AParcel* parcel, std::shared_ptr<IResourceManagerService>* instance);
  virtual ::ndk::ScopedAStatus config(const std::vector<::aidl::android::media::MediaResourcePolicyParcel>& in_policies) = 0;
  virtual ::ndk::ScopedAStatus addResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) = 0;
  virtual ::ndk::ScopedAStatus updateResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) = 0;
  virtual ::ndk::ScopedAStatus removeResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) = 0;
  virtual ::ndk::ScopedAStatus removeClient(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) = 0;
  virtual ::ndk::ScopedAStatus reclaimResource(const ::aidl::android::media::ClientInfoParcel& in_clientInfo, const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources, bool* _aidl_return) = 0;
  virtual ::ndk::ScopedAStatus overridePid(int32_t in_originalPid, int32_t in_newPid) = 0;
  virtual ::ndk::ScopedAStatus overrideProcessInfo(const std::shared_ptr<::aidl::android::media::IResourceManagerClient>& in_client, int32_t in_pid, int32_t in_procState, int32_t in_oomScore) = 0;
  virtual ::ndk::ScopedAStatus markClientForPendingRemoval(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) = 0;
  virtual ::ndk::ScopedAStatus reclaimResourcesFromClientsPendingRemoval(int32_t in_pid) = 0;
  virtual ::ndk::ScopedAStatus notifyClientCreated(const ::aidl::android::media::ClientInfoParcel& in_clientInfo) = 0;
  virtual ::ndk::ScopedAStatus notifyClientStarted(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) = 0;
  virtual ::ndk::ScopedAStatus notifyClientStopped(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) = 0;
  virtual ::ndk::ScopedAStatus notifyClientConfigChanged(const ::aidl::android::media::ClientConfigParcel& in_clientConfig) = 0;
  virtual ::ndk::ScopedAStatus getMediaResourceUsageReport(std::vector<::aidl::android::media::MediaResourceParcel>* out_resources) = 0;
  virtual ::ndk::ScopedAStatus registerSystemResource(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resources) = 0;
  virtual ::ndk::ScopedAStatus checkResourceAvailability(const std::vector<::aidl::android::media::MediaResourceParcel>& in_resourcesNeeded, bool* _aidl_return) = 0;
};
class IResourceManagerServiceDefault : public IResourceManagerService {
public:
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
  ::ndk::SpAIBinder asBinder() override;
  bool isRemote() override;
};
}  // namespace media
}  // namespace android
}  // namespace aidl
