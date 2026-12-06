/*
 * android_dexopt_scheduler.cpp -- adapter project (dexopt design 5.3 / 5.4).
 * See the header for the role; every threshold and ordering rule below names
 * the AOSP source it is copied from.
 */
#include "aot/android_dexopt_scheduler.h"

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cinttypes>
#include <cstring>
#include <sys/statfs.h>
#include <unistd.h>

#include "account_helper.h"
#include "app_log_wrapper.h"
#include "bundle_mgr_service.h"
#include "inner_bundle_info.h"
#include "installd_client.h"
#include "ipc/extract_param.h"
#include "parameters.h"
#ifdef DEVICE_USAGE_STATISTICS_ENABLED
#include "bundle_active_client.h"
#include "bundle_active_package_stats.h"
#endif
#ifdef BUNDLE_FRAMEWORK_POWER_MGR_ENABLE
#include "display_power_mgr_client.h"
#endif

namespace OHOS {
namespace AppExecFwk {
namespace {
/* BackgroundDexoptJob.java: the job is disabled by this system property. */
constexpr const char* DISABLE_BG_DEXOPT_PROP = "pm.dexopt.disable_bg_dexopt";
/* ReasonMapping.java REASON_BG_DEXOPT / REASON_CMDLINE. */
constexpr const char* REASON_BG_DEXOPT = "bg-dexopt";
constexpr const char* REASON_CMDLINE = "cmdline";
/* StorageManager.java getStorageLowBytes defaults:
 * DEFAULT_STORAGE_THRESHOLD_PERCENT_LOW = 5, DEFAULT_THRESHOLD_MAX_BYTES = 500 MiB.
 * Dexopter.java skips a package when getAllocatableBytes() <= 0, i.e. usable
 * space is at or below that threshold. */
constexpr int64_t LOW_STORAGE_PERCENT = 5;
constexpr int64_t LOW_STORAGE_MAX_BYTES = 500LL * 1024 * 1024;
constexpr const char* DATA_MOUNT = "/data";
/* Where base_bundle_installer.cpp put the apk and its native libs. */
constexpr const char* APK_NAME = "/base.apk";
#ifdef DEVICE_USAGE_STATISTICS_ENABLED
constexpr int32_t PERIOD_ANNUALLY = 4;  // bundle_aging_mgr.cpp uses the same interval
#endif
}  // namespace

AndroidDexoptScheduler& AndroidDexoptScheduler::GetInstance()
{
    static AndroidDexoptScheduler instance;
    return instance;
}

void AndroidDexoptScheduler::HandleIdle()
{
    APP_LOGI("android bg-dexopt: idle begin");
    std::unique_lock<std::mutex> lock(mutex_, std::defer_lock);
    if (!lock.try_lock()) {
        APP_LOGI("android bg-dexopt: a round is already running, skip");
        return;
    }
    if (OHOS::system::GetBoolParameter(DISABLE_BG_DEXOPT_PROP, false)) {
        APP_LOGI("android bg-dexopt: disabled by %{public}s", DISABLE_BG_DEXOPT_PROP);
        return;
    }
    if (IsStorageLow()) {
        APP_LOGI("android bg-dexopt: storage low, round skipped");
        return;
    }
    std::vector<Candidate> candidates;
    if (!CollectCandidates("", candidates) || candidates.empty()) {
        APP_LOGI("android bg-dexopt: no APP_ANDROID bundle, nothing to do");
        return;
    }
    SortByLastUse(candidates);
    std::vector<std::string> results;
    RunRound(candidates, REASON_BG_DEXOPT, /*stopWhenScreenOn=*/true, results);
    for (const auto& r : results) {
        APP_LOGI("android bg-dexopt: %{public}s", r.c_str());
    }
    APP_LOGI("android bg-dexopt: idle end");
}

ErrCode AndroidDexoptScheduler::HandleCompile(const std::string& bundleName,
    std::vector<std::string>& compileResults)
{
    APP_LOGI("android dexopt: compile %{public}s begin", bundleName.c_str());
    std::unique_lock<std::mutex> lock(mutex_, std::defer_lock);
    if (!lock.try_lock()) {
        compileResults.emplace_back("info: android dexopt task is running, skip.");
        return ERR_APPEXECFWK_INSTALLD_AOT_EXECUTE_FAILED;
    }
    std::vector<Candidate> candidates;
    if (!CollectCandidates(bundleName, candidates) || candidates.empty()) {
        compileResults.emplace_back(bundleName + ": not an installed APP_ANDROID bundle.");
        return ERR_APPEXECFWK_INSTALLD_AOT_EXECUTE_FAILED;
    }
    return RunRound(candidates, REASON_CMDLINE, /*stopWhenScreenOn=*/false, compileResults);
}

ErrCode AndroidDexoptScheduler::HandleCompileAll(std::vector<std::string>& compileResults)
{
    APP_LOGI("android dexopt: compile all begin");
    std::unique_lock<std::mutex> lock(mutex_, std::defer_lock);
    if (!lock.try_lock()) {
        compileResults.emplace_back("info: android dexopt task is running, skip.");
        return ERR_APPEXECFWK_INSTALLD_AOT_EXECUTE_FAILED;
    }
    std::vector<Candidate> candidates;
    if (!CollectCandidates("", candidates) || candidates.empty()) {
        return ERR_OK;  // no Android bundle installed is not a failure
    }
    SortByLastUse(candidates);
    return RunRound(candidates, REASON_CMDLINE, /*stopWhenScreenOn=*/false, compileResults);
}

bool AndroidDexoptScheduler::CollectCandidates(const std::string& onlyBundle,
    std::vector<Candidate>& out) const
{
    auto dataMgr = DelayedSingleton<BundleMgrService>::GetInstance()->GetDataMgr();
    if (dataMgr == nullptr) {
        APP_LOGE("android dexopt: dataMgr is null");
        return false;
    }
    const int32_t userId = AccountHelper::GetCurrentActiveUserId();
    std::vector<std::string> names;
    if (onlyBundle.empty()) {
        names = dataMgr->GetAllBundleName();
    } else {
        names.push_back(onlyBundle);
    }
    for (const auto& name : names) {
        InnerBundleInfo info;
        if (!dataMgr->QueryInnerBundleInfo(name, info)) {
            if (!onlyBundle.empty()) {
                APP_LOGE("android dexopt: QueryInnerBundleInfo(%{public}s) failed", name.c_str());
            }
            continue;
        }
        if (info.GetApplicationBundleType() != BundleType::APP_ANDROID) {
            continue;
        }
        Candidate c;
        c.bundleName = name;
        c.codePath = info.GetAppCodePath();
        c.uid = info.GetUid(userId);
        if (c.codePath.empty() || c.uid < 0) {
            APP_LOGW("android dexopt: %{public}s has no codePath/uid for user %{public}d "
                "(codePath='%{public}s' uid=%{public}d), skip", name.c_str(), userId, c.codePath.c_str(), c.uid);
            continue;
        }
        out.push_back(std::move(c));
    }
#ifdef DEVICE_USAGE_STATISTICS_ENABLED
    /* Last-use timestamps, the same query bundle_aging_mgr.cpp runs. */
    if (!out.empty()) {
        const int64_t now = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
        std::vector<DeviceUsageStats::BundleActivePackageStats> stats;
        const ErrCode rc = DeviceUsageStats::BundleActiveClient::GetInstance().QueryBundleStatsInfoByInterval(
            stats, PERIOD_ANNUALLY, 0, now, userId);
        if (rc != ERR_OK) {
            APP_LOGW("android dexopt: QueryBundleStatsInfoByInterval failed %{public}d, keeping BMS order", rc);
            return true;
        }
        for (auto& c : out) {
            for (const auto& s : stats) {
                if (s.bundleName_ == c.bundleName) {
                    c.lastTimeUsed = std::max(c.lastTimeUsed, s.lastTimeUsed_);
                }
            }
        }
    }
#endif
    return true;
}

void AndroidDexoptScheduler::SortByLastUse(std::vector<Candidate>& candidates) const
{
    std::stable_sort(candidates.begin(), candidates.end(),
        [](const Candidate& a, const Candidate& b) { return a.lastTimeUsed > b.lastTimeUsed; });
}

ErrCode AndroidDexoptScheduler::RunRound(const std::vector<Candidate>& candidates, const std::string& reason,
    bool stopWhenScreenOn, std::vector<std::string>& compileResults)
{
    ErrCode ret = ERR_OK;
    size_t done = 0;
    for (const auto& c : candidates) {
        /* JobScheduler stops BackgroundDexoptJob when the device leaves idle;
         * the closest we can do without a cancel path into installd is to
         * stop between bundles (design 9.2). */
        if (stopWhenScreenOn && done > 0 && !IsScreenOff()) {
            APP_LOGI("android dexopt: screen on after %{public}zu bundle(s), round stopped", done);
            compileResults.emplace_back("info: device left idle, round stopped.");
            break;
        }
        std::string result;
        const ErrCode rc = DexoptOne(c, reason, result);
        compileResults.emplace_back(c.bundleName + ": " + result);
        if (rc != ERR_OK) {
            ret = ERR_APPEXECFWK_INSTALLD_AOT_EXECUTE_FAILED;
        }
        done++;
    }
    return ret;
}

ErrCode AndroidDexoptScheduler::DexoptOne(const Candidate& c, const std::string& reason, std::string& result) const
{
    const std::string isa = IsaFor(c.codePath);
    ExtractParam ep;
    ep.srcPath = c.codePath + APK_NAME;
    ep.targetPath = c.codePath + "/oat/" + isa;
    ep.cpuAbi = isa;
    ep.extractFileType = ExtractFileType::APK_DEXOPT;
    ep.uid = c.uid;
    ep.bundleName = c.bundleName;
    ep.reason = reason;
    APP_LOGI("android dexopt: %{public}s uid=%{public}d isa=%{public}s reason=%{public}s lastUsed=%{public}" PRId64,
        c.bundleName.c_str(), c.uid, isa.c_str(), reason.c_str(), c.lastTimeUsed);
    const auto t0 = std::chrono::steady_clock::now();
    const ErrCode rc = InstalldClient::GetInstance()->ExtractFiles(ep);
    const int64_t ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count();
    if (rc != ERR_OK) {
        APP_LOGW("android dexopt: %{public}s failed %{public}d after %{public}" PRId64 " ms",
            c.bundleName.c_str(), rc, ms);
        result = "dexopt failed (" + std::to_string(rc) + ").";
        return rc;
    }
    APP_LOGI("android dexopt: %{public}s done in %{public}" PRId64 " ms (see %{public}s/dex2oat.log)",
        c.bundleName.c_str(), ms, ep.targetPath.c_str());
    result = "compile success.";
    return ERR_OK;
}

bool AndroidDexoptScheduler::IsStorageLow()
{
    struct statfs st = { 0 };
    if (statfs(DATA_MOUNT, &st) != 0) {
        APP_LOGE("android dexopt: statfs(%{public}s) failed: %{public}s -- assuming storage not low",
            DATA_MOUNT, strerror(errno));
        return false;
    }
    const int64_t total = static_cast<int64_t>(st.f_blocks) * static_cast<int64_t>(st.f_frsize);
    const int64_t usable = static_cast<int64_t>(st.f_bavail) * static_cast<int64_t>(st.f_frsize);
    const int64_t low = std::min(total * LOW_STORAGE_PERCENT / 100, LOW_STORAGE_MAX_BYTES);
    APP_LOGI("android dexopt: %{public}s usable=%{public}" PRId64 " low=%{public}" PRId64, DATA_MOUNT, usable, low);
    return usable <= low;
}

bool AndroidDexoptScheduler::IsScreenOff()
{
#ifdef BUNDLE_FRAMEWORK_POWER_MGR_ENABLE
    return DisplayPowerMgr::DisplayPowerMgrClient::GetInstance().GetDisplayState() ==
        DisplayPowerMgr::DisplayState::DISPLAY_OFF;
#else
    return true;  // no display state source: never stop a round on it
#endif
}

std::string AndroidDexoptScheduler::IsaFor(const std::string& codePath)
{
    /* Same rule as the install-time call (libapk_installer GetRuntimeIsa,
     * reported to libbms as the manifest's "dexIsa"): the ISA is the device
     * runtime's, not the apk's.  2026-11-09: it used to be inferred from an
     * extracted lib/arm64-v8a dir, so a pure-Java apk got "arm" on the
     * 64-bit-only board -- an oat/arm/ the 64-bit VM never reads.  The board
     * runs no 32-bit app process, so the bitness of this (libbms) build is the
     * runtime's. */
    (void)codePath;
#if defined(__aarch64__) || defined(__LP64__)
    return "arm64";
#else
    return "arm";
#endif
}
}  // namespace AppExecFwk
}  // namespace OHOS
