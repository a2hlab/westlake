/*
 * oh_bundle_mgr_client.h
 *
 * OpenHarmony BundleManagerService IPC client.
 * Wraps remote calls to OH BMS for package query operations.
 *
 * Used by PackageManagerAdapter (Java) via JNI to query package information.
 */
#ifndef OH_BUNDLE_MGR_CLIENT_H
#define OH_BUNDLE_MGR_CLIENT_H
#include <iremote_broker.h>
#include <refbase.h>

#include <cstddef>
#include <string>
#include <vector>

// OH IPC types (provided by OH SDK at build time)
namespace OHOS {
    class IRemoteObject;
    namespace AppExecFwk {
        class IBundleMgr;
        class BundleInfo;
    }
}

namespace oh_adapter {

class OHBundleMgrClient {
public:
    static OHBundleMgrClient& getInstance();

    /**
     * Connect to OH BundleManagerService.
     * Obtains remote proxy via OH SystemAbilityManager.
     */
    bool connect();

    /**
     * Disconnect from service.
     */
    void disconnect();

    /**
     * Get BundleInfo by bundle name.
     * @param bundleName OH bundle name (= Android package name)
     * @param flags Query flags
     * @return BundleInfo as JSON string, or empty string if not found
     */
    std::string getBundleInfo(const std::string& bundleName, int32_t flags);

    /** Fresh committed BMS identity; never served by the ordinary query cache. */
    std::string getAdmittedPackageMinimalRecord(const std::string& bundleName);
    std::string getCommittedInstallation(const std::string& bundleName = {});
    /** Token-free authoritative Android catalogue, or empty UNKNOWN (never cached). */
    std::string getAndroidCatalogue(const std::string& selfPackage);

    /**
     * Get ApplicationInfo by bundle name.
     * @param bundleName OH bundle name
     * @param flags Query flags
     * @return ApplicationInfo as JSON string, or empty string if not found
     */
    std::string getApplicationInfo(const std::string& bundleName, int32_t flags);

    // D2 security decisions require an uncached, exact installation record.
    std::string getD2Installation(int32_t peerUid, const std::string& bundle);
    // A JSON array is complete, JSON null is denied, and an empty string is unavailable.
    std::string getD2PermissionPackages();

    /**
     * Drop every cached query answer.  Returns the number of entries dropped.
     *
     * The cache (per (kind, bundleName, mapped-OH-flags); negative answers
     * included) exists because a single cold start issued 12 BMS round trips
     * at ~1 s each (hitrace, 2026-07-30) and, once those were cached, 584
     * round trips of "no such bundle" (hitrace, 2026-09-14).  It serves only
     * while the change sources are up (package_cache_invalidator.h); this
     * whole-clear is the fallback when an event names no bundle.
     */
    size_t clearBundleInfoCache();

    /**
     * Drop the cached answers about one bundle — its BundleInfo /
     * ApplicationInfo / uid entries under every flag set, plus every
     * QueryAbilityInfos entry (an implicit want may have matched it).
     * Called by the package-change source on PACKAGE_ADDED / REMOVED /
     * CHANGED, the same events on which PMS invalidates.  Returns the number
     * of entries dropped.
     */
    size_t evictBundle(const std::string& bundleName);

    /**
     * Get all installed bundle infos.
     * @param flags Query flags
     * @return JSON array of BundleInfo strings
     */
    std::string getAllBundleInfos(int32_t flags);

    /**
     * Query ability infos matching a Want.
     * @param wantJson Want as JSON string
     * @param androidFlags Android PackageManager flags (mapped to OH AbilityInfoFlag)
     * @return JSON array of AbilityInfo
     */
    std::string queryAbilityInfos(const std::string& wantJson, int32_t androidFlags);

    /**
     * Get UID by bundle name.
     * @param bundleName OH bundle name
     * @return UID, or -1 if not found
     */
    int32_t getUidByBundleName(const std::string& bundleName);
    std::string getGmsPackagesForUid(int32_t uid);

    /**
     * Check permission for a bundle.
     * @param bundleName OH bundle name
     * @param permission OH permission name
     * @return 0 for granted, -1 for denied
     */
    int32_t checkPermission(const std::string& bundleName, const std::string& permission);

    /**
     * Authoritative server-side check via OH BMS (GetBundleInfosV9 with
     * ADAPTER_FLAG_ATTEST_SETTINGS_ABSENT) verifying that NO installed Android
     * bundle in the calling user's profile declares ContentProvider authority
     * "settings". Returns true ONLY on explicit ERR_OK with empty BundleInfo
     * list; fails closed (false) on any denial, unsupported BMS, or error.
     */
    bool attestAndroidSettingsAbsent();

    /**
     * Stream-install staged APK files into OH BMS via IBundleInstaller::CreateStreamInstaller.
     * Authorized server-side by OH BMS strictly for pinned official Vending under gms_d2=true.
     * Returns 0 on success or OH BMS ErrCode on failure; writes status details into outMsg.
     */
    int32_t commitStagedApks(const std::vector<std::string>& apkPaths,
                             const std::vector<std::string>& streamNames,
                             int32_t userId,
                             std::string& outMsg);

private:
    bool readCommittedSelf(OHOS::AppExecFwk::BundleInfo& info);
    OHBundleMgrClient() = default;
    ~OHBundleMgrClient() = default;

    OHOS::sptr<OHOS::AppExecFwk::IBundleMgr> bundleMgr_ = nullptr;
    bool connected_ = false;
};

}  // namespace oh_adapter

#endif  // OH_BUNDLE_MGR_CLIENT_H
