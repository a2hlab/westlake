/*
 * android_dexopt_scheduler.h -- adapter project (dexopt design 5.3 / 5.4).
 *
 * BMS-side trigger for the Android APK dexopt engine (libapk_installer,
 * DexOptDeployedApk).  Plays the role of AOSP's BackgroundDexoptJob +
 * ArtShellCommand "pm compile" for bundles of type APP_ANDROID:
 *   - HandleIdle():       DEVICE_IDLE signal -> every APP_ANDROID bundle,
 *                         most recently used first, reason "bg-dexopt".
 *   - HandleCompile():    bm compile -b <bundle> -> that bundle, reason "cmdline".
 *   - HandleCompileAll(): bm compile -a (behind OH's bm.aot.test gate).
 * The compile itself runs in installd (ExtractFiles APK_DEXOPT), exactly the
 * install-time call in base_bundle_installer.cpp; the engine picks the filter,
 * merges profiles and decides whether anything needs compiling.
 *
 * Canonical copy lives in framework/app-bridge/package-manager/bms/; build
 * step B10 (build/inner/apply_ohos_patches.sh) copies it next to
 * aot_handler.h in services/bundlemgr/include/aot/.
 */
#ifndef FOUNDATION_BUNDLE_FRAMEWORK_AOT_ANDROID_DEXOPT_SCHEDULER_H
#define FOUNDATION_BUNDLE_FRAMEWORK_AOT_ANDROID_DEXOPT_SCHEDULER_H

#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

#include "appexecfwk_errors.h"
#include "nocopyable.h"

namespace OHOS {
namespace AppExecFwk {
class AndroidDexoptScheduler final {
public:
    static AndroidDexoptScheduler& GetInstance();

    /* Idle round.  Returns immediately when a round is already running,
     * when pm.dexopt.disable_bg_dexopt is set, or when storage is low. */
    void HandleIdle();
    /* One bundle on demand (bm compile -b).  Result strings follow
     * AOTHandler::HandleCompile's "<bundle>: <text>" convention. */
    ErrCode HandleCompile(const std::string& bundleName, std::vector<std::string>& compileResults);
    /* Every APP_ANDROID bundle on demand (bm compile -a). */
    ErrCode HandleCompileAll(std::vector<std::string>& compileResults);

private:
    AndroidDexoptScheduler() = default;
    ~AndroidDexoptScheduler() = default;
    DISALLOW_COPY_AND_MOVE(AndroidDexoptScheduler);

    struct Candidate {
        std::string bundleName;
        std::string codePath;      // deployedDir: <bundleRoot>/android
        int32_t uid = -1;
        int64_t lastTimeUsed = 0;  // ms since epoch; 0 = no usage record
    };

    /* APP_ANDROID bundles of the active user; onlyBundle narrows to one. */
    bool CollectCandidates(const std::string& onlyBundle, std::vector<Candidate>& out) const;
    /* AOSP filterAndSortByLastActiveTime(keepRecent, descending): most recent
     * first; bundles without a usage record keep BMS order at the tail. */
    void SortByLastUse(std::vector<Candidate>& candidates) const;
    /* Shared body of the three entry points.  stopWhenScreenOn re-checks the
     * display between bundles (the idle job's constraint), never inside one. */
    ErrCode RunRound(const std::vector<Candidate>& candidates, const std::string& reason,
        bool stopWhenScreenOn, std::vector<std::string>& compileResults);
    ErrCode DexoptOne(const Candidate& c, const std::string& reason, std::string& result) const;

    static bool IsStorageLow();
    static bool IsScreenOff();
    static std::string IsaFor(const std::string& codePath);

    std::mutex mutex_;
};
}  // namespace AppExecFwk
}  // namespace OHOS
#endif  // FOUNDATION_BUNDLE_FRAMEWORK_AOT_ANDROID_DEXOPT_SCHEDULER_H
