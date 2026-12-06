/*
 * apk_installer.cpp
 *
 * APK file deployment implementation.
 * Handles: APK copy, native lib extraction, dex2oat, data directory creation.
 */
#include "apk_installer.h"
#include "apk_manifest_parser.h"  // android:icon resolution
#include "arsc_resolver.h"        // resource ID -> file path
#include "permission_mapper.h"    // android.permission.* -> ohos.permission.*
#include "dexopt_commit.h"        // odex / vdex / art published as one set (R-ADP-075)
#include "shared_library_clc.h"    // the class loader context dexopt compiles for (R-ADP-076 F1)
// Direction 2 (2026-08-07): so_symbol_rewriter.h / bridged_symbols.h removed —
// the install-time libbc DT_NEEDED rewrite and bridged-symbol rename were
// direction-1 (musl + libbc) machinery.  APK .so files are now loaded by the
// Bionic linker as-is (apk_installation_design_v2 §11.4 path (a)).

#include <algorithm>
#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <elf.h>
#include <fstream>
#include <map>
#include <set>
#include <vector>

#include <nlohmann/json.hpp>  // synthesize module.json with requestPermissions
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include "apk_read_view.h"  // minizip
#include <zip.h>    // minizip writer

#include "hilog/log.h"
#include "directory_ex.h"  // OHOS::ForceCreateDirectory
#include "template_entry_hap.h"  // ohos_adapter_template_resources_hap[]

#define LOG_TAG "ApkInstaller"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

namespace {



// Buffer size for file copy and ZIP extraction
constexpr size_t COPY_BUFFER_SIZE = 65536;

bool MkdirRecursive(const std::string& path, mode_t mode) {
    bool ok = OHOS::ForceCreateDirectory(path);
    if (!ok) {
        LOGE("MkdirRecursive FAIL path=%{public}s errno=%{public}d (%{public}s)",
             path.c_str(), errno, strerror(errno));
    }
    return ok;
}

}  // namespace

const std::vector<std::string>& ApkInstaller::GetSupportedAbis() {
    // ABI preference must match the runtime that will load the extracted .so.
    // libapk_installer is compiled with the device's primary bitness, so gate on
    // it: a 32-bit userspace (current DAYU200/RK3568) runs 32-bit app processes
    // that physically CANNOT dlopen an arm64-v8a .so — offering arm64 there would
    // make a multi-ABI APK extract unrunnable 64-bit libs. So 32-bit builds must
    // NOT list arm64-v8a.
    //
    // 2026-11-09: the 64-bit board (DAYU600) is 64-bit only -- the zygote is a
    // 64-bit app_process, there is no zygote32, and zygote-x seeds
    // ro.product.cpu.abilist=arm64-v8a / abilist32="" (oh_zygote_bootstrap.cpp
    // kPropSeeds).  An app process there cannot dlopen an armeabi-v7a .so, so
    // listing the 32-bit ABIs as "fallback" only let a 32-bit-only APK install
    // and then die at System.loadLibrary.  The list now equals abilist, and a
    // 32-bit-only APK is refused at install time (ScanNativeAbis ->
    // NO_MATCHING_ABIS), as AOSP does with INSTALL_FAILED_NO_MATCHING_ABIS.
#if defined(__aarch64__) || defined(__LP64__)
    static const std::vector<std::string> abis = {
        "arm64-v8a"       // The only ABI a 64-bit-only userspace runs
    };
#else
    static const std::vector<std::string> abis = {
        "armeabi-v7a",    // Primary: 32-bit ARM (only ABIs this board can run)
        "armeabi"         // Legacy: ARMv5
    };
#endif
    return abis;
}

ApkInstaller::NativeAbiScan ApkInstaller::ScanNativeAbis(
        const std::string& apkPath, std::string& primaryAbi,
        std::vector<std::string>& apkAbis) {
    primaryAbi.clear();
    apkAbis.clear();
    unzFile zip = oh_adapter::OpenApkInput(apkPath.c_str());
    if (zip == nullptr) {
        LOGE("ScanNativeAbis: failed to open APK: %{public}s", apkPath.c_str());
        return NativeAbiScan::ERROR;
    }

    // AOSP NativeLibraryHelper rule: only lib/<abi>/<name>.so counts -- no
    // deeper path, and the file name must end in ".so".
    std::set<std::string> present;
    if (unzGoToFirstFile(zip) == UNZ_OK) {
        do {
            char filename[512];
            unz_file_info fileInfo;
            if (unzGetCurrentFileInfo(zip, &fileInfo, filename, sizeof(filename),
                                       nullptr, 0, nullptr, 0) != UNZ_OK) {
                continue;
            }
            const std::string name(filename);
            if (name.compare(0, 4, "lib/") != 0) continue;
            const size_t slash = name.find('/', 4);
            if (slash == std::string::npos || slash == 4) continue;
            const std::string leaf = name.substr(slash + 1);
            if (leaf.size() <= 3 || leaf.find('/') != std::string::npos ||
                leaf.compare(leaf.size() - 3, 3, ".so") != 0) {
                continue;
            }
            present.insert(name.substr(4, slash - 4));
        } while (unzGoToNextFile(zip) == UNZ_OK);
    }
    unzClose(zip);

    apkAbis.assign(present.begin(), present.end());
    if (present.empty()) {
        return NativeAbiScan::NO_NATIVE_LIBRARIES;
    }
    for (const auto& abi : GetSupportedAbis()) {
        if (present.count(abi) != 0) {
            primaryAbi = abi;
            return NativeAbiScan::MATCHED;
        }
    }
    return NativeAbiScan::NO_MATCHING_ABIS;
}

std::string ApkInstaller::SelectPrimaryAbi(const std::string& apkPath) {
    std::string selectedAbi;
    std::vector<std::string> apkAbis;
    if (ScanNativeAbis(apkPath, selectedAbi, apkAbis) == NativeAbiScan::MATCHED) {
        LOGI("Selected ABI: %{public}s for %{public}s", selectedAbi.c_str(), apkPath.c_str());
    }
    return selectedAbi;
}

// =============================================================================
// ⚠ UNREACHABLE IN PRACTICE — DO NOT ADD LOGIC HERE (verified 2026-07-23)
// =============================================================================
// DeployApk is only reachable through the C entry oh_adapter_install_apk, which
// libbms dlsym's from three live call sites, all gated on a ".apk" extension:
//     bundle_installer.cpp:101            BundleInstaller::Install(string)
//     bundle_installer.cpp:177            BundleInstaller::Install(vector<string>)
//     bundle_stream_installer_host_impl.cpp:614  InstallApp()  [+isCallByShell]
//
// Measured twice with `bm install -p <file>.apk` (the only install method this
// project uses): none of the three fire. The live chain is
//     BMSInstaller: base_bundle_installer.cpp:ProcessBundleInstall:1526
//                   "adapter .apk path detected"
//     -> oh_adapter_install_apk_with_manifest   (manifest parse -> JSON only)
//     -> oh_adapter_build_resources_hap
//     -> oh_adapter_extract_native_libs
// None of those touch DeployApk, and the live path performs no dexopt at all.
//
// The /data/app/android/<pkg>/ tree on device (oat/arm64/, lib/arm64-v8a/) is a
// fossil from when this path did run; the artifacts that actually matter live
// under /data/app/el1/bundle/public/<pkg>/android/ with lib/armeabi-v7a/ and no
// oat/ directory at all.
//
// Kept rather than deleted by decision 2026-07-23. Anything added here will not
// execute — a defect "fix" was landed in this function on 2026-07-23 and changed
// nothing observable, which is how the gap was found. Fix the live path instead.
// See doc/report/build_patch_log.html#k1-dexopt-dead-path.
// =============================================================================
ApkInstaller::InstallResult ApkInstaller::DeployApk(
        const std::string& srcApkPath,
        const std::string& packageName,
        int32_t uid, int32_t gid) {

    InstallResult result;
    std::string installDir = std::string(ANDROID_INSTALL_DIR) + "/" + packageName;

    LOGI("DeployApk: package=%{public}s, src=%{public}s",
         packageName.c_str(), srcApkPath.c_str());

    // 1. Create installation directories
    if (!CreateInstallDirs(packageName)) {
        result.errorMsg = "Failed to create installation directories";
        LOGE("%{public}s", result.errorMsg.c_str());
        return result;
    }

    // 2. Copy APK to install directory
    std::string destApk = installDir + "/base.apk";
    if (!CopyApk(srcApkPath, destApk)) {
        result.errorMsg = "Failed to copy APK file";
        LOGE("%{public}s", result.errorMsg.c_str());
        return result;
    }
    result.installedApkPath = destApk;

    // 3. Extract native libraries
    std::string primaryAbi = SelectPrimaryAbi(destApk);
    if (!primaryAbi.empty()) {
        std::string libDir = installDir + "/lib/" + primaryAbi;
        if (!ExtractNativeLibs(destApk, libDir, primaryAbi)) {
            result.errorMsg = "Failed to extract native libraries";
            LOGE("%{public}s", result.errorMsg.c_str());
            return result;
        }
        result.nativeLibPath = libDir;
    }

    // 4. DEX optimization (dex2oat)
    //
    // 2026-07-23: the ISA used to be hardcoded "arm64", which on this 32-bit
    // board produced an oat/arm64/ directory ART would never look in (the
    // stale org.fossify.gallery/oat/arm64/ on device is exactly that). It is
    // now derived from the same bitness gate GetSupportedAbis() uses.
    //
    // KNOWN GAP (registered, not worked around): the odex produced here is not
    // consumed at runtime. ART loads the BMS copy of the APK
    // (/data/app/el1/bundle/public/<pkg>/android/base.apk) and only looks for an
    // odex in that file's sibling oat/<isa>/ directory, whereas this installer
    // works on its own copy under ANDROID_INSTALL_DIR. Making AOT actually take
    // effect needs the odex placed next to the BMS copy — tracked with the
    // offline-AOT work, deliberately not faked here.
    const std::string isa = GetRuntimeIsa();
    std::string oatDir = installDir + "/oat/" + isa;
    MkdirRecursive(oatDir, 0755);
    if (!RunDexOpt(destApk, oatDir, uid, isa, "speed")) {
        // Non-fatal: the app still runs, interpreted. RunDexOpt has already
        // logged the specific reason (missing dex2oat, non-zero exit, ...).
        LOGW("DEX optimization skipped/failed for %{public}s — app will run "
             "without AOT", packageName.c_str());
    } else {
        result.oatDir = oatDir;
    }

    // 5. Create Android data directories
    if (!CreateDataDirs(packageName, uid, gid)) {
        result.errorMsg = "Failed to create data directories";
        LOGE("%{public}s", result.errorMsg.c_str());
        return result;
    }

    // 6. Set ownership on install directory
    SetPermissions(installDir, uid, gid, 0755);

    result.success = true;
    LOGI("DeployApk completed: package=%{public}s, apk=%{public}s",
         packageName.c_str(), result.installedApkPath.c_str());
    return result;
}

// ============================================================================
// ExtractAndPackResourceHap — synthesize OH "resources HAP" from APK icon
// (方案 2b: template + ZIP byte-level replacement, see appendix C of
// doc/apk_installation_design.html)
// ============================================================================
//
// Steps:
//   1. Open APK, find the launcher icon (try mipmap-xxxhdpi → xxhdpi → hdpi
//      → mdpi). Read bytes into memory.
//   2. Write embedded template HAP bytes to a temp file (minizip needs file IO).
//   3. Open temp file as ZIP READ, open outHapPath as ZIP WRITE.
//   4. For each entry in template:
//        - If name is resources/base/media/{icon,app_icon}.png →
//          write the APK icon bytes instead of template's placeholder
//        - Else copy bytes verbatim
//   5. Close, remove temp file, chmod outHapPath to 0644.
//
// Why a temp file:
//   minizip's unzOpen takes a file path, not memory. Could use ioapi_mem.c
//   for in-memory read, but it's not always linked into OH minizip. File-based
//   path keeps integration simple (~10 ms overhead for 15KB write+read).
//
// Why we replace BOTH icon.png AND app_icon.png:
//   resources.index has two media entries (one app-level, one ability-level).
//   Both should render the same APK icon for visual consistency. The
//   template's placeholder PNG is ~6KB, the APK icon is ~25KB.

namespace {

constexpr size_t kZipBufSize = 65536;

// APK launcher icon search order. Higher density first.
// Most modern APKs ship xxxhdpi as primary; older ones may only have hdpi.
const std::vector<std::string>& GetApkIconCandidates() {
    static const std::vector<std::string> paths = {
        "res/mipmap-xxxhdpi-v4/ic_launcher.png",
        "res/mipmap-xxhdpi-v4/ic_launcher.png",
        "res/mipmap-xhdpi-v4/ic_launcher.png",
        "res/mipmap-hdpi-v4/ic_launcher.png",
        "res/mipmap-mdpi-v4/ic_launcher.png",
        "res/mipmap-xxxhdpi-v4/ic_launcher.webp",
        "res/mipmap-xxhdpi-v4/ic_launcher.webp",
        "res/mipmap-xhdpi-v4/ic_launcher.webp",
        "res/mipmap-hdpi-v4/ic_launcher.webp",
        "res/mipmap-mdpi-v4/ic_launcher.webp",
        // Drawable fallback (older APKs without mipmap)
        "res/drawable-xxxhdpi-v4/ic_launcher.png",
        "res/drawable-xxhdpi-v4/ic_launcher.png",
        "res/drawable-xhdpi-v4/ic_launcher.png",
        "res/drawable-hdpi-v4/ic_launcher.png",
        "res/drawable-mdpi-v4/ic_launcher.png",
    };
    return paths;
}

bool ReadApkLauncherIcon(const std::string& apkPath, std::vector<uint8_t>& out) {
    unzFile zf = unzOpen(apkPath.c_str());
    if (zf == nullptr) {
        LOGE("ReadApkLauncherIcon: cannot open APK %{public}s", apkPath.c_str());
        return false;
    }
    bool found = false;
    for (const auto& candidate : GetApkIconCandidates()) {
        if (unzLocateFile(zf, candidate.c_str(), 0) != UNZ_OK) continue;
        unz_file_info info{};
        if (unzGetCurrentFileInfo(zf, &info, nullptr, 0, nullptr, 0, nullptr, 0) != UNZ_OK) continue;
        if (unzOpenCurrentFile(zf) != UNZ_OK) continue;
        out.resize(info.uncompressed_size);
        int n = unzReadCurrentFile(zf, out.data(), info.uncompressed_size);
        unzCloseCurrentFile(zf);
        if (n != static_cast<int>(info.uncompressed_size)) {
            LOGE("ReadApkLauncherIcon: short read for %{public}s (got %{public}d, want %{public}u)",
                 candidate.c_str(), n, info.uncompressed_size);
            continue;
        }
        LOGI("ReadApkLauncherIcon: extracted %{public}s (%{public}zu bytes)",
             candidate.c_str(), out.size());
        found = true;
        break;
    }
    unzClose(zf);
    return found;
}

bool CopyZipEntry(unzFile src, zipFile dst, const std::string& name,
                  const unz_file_info& info,
                  const std::vector<uint8_t>* overrideData = nullptr) {
    zip_fileinfo zfi{};
    // Preserve mtime if available (info.dosDate); leave as 0 otherwise — OH
    // restool-built HAPs use epoch 1981-01-01 placeholders too.
    if (zipOpenNewFileInZip(dst, name.c_str(), &zfi,
                            nullptr, 0, nullptr, 0, nullptr,
                            Z_DEFLATED, Z_DEFAULT_COMPRESSION) != ZIP_OK) {
        LOGE("CopyZipEntry: zipOpenNewFileInZip failed for %{public}s", name.c_str());
        return false;
    }

    bool ok = true;
    if (overrideData) {
        if (zipWriteInFileInZip(dst, overrideData->data(), overrideData->size()) != ZIP_OK) {
            LOGE("CopyZipEntry: zipWriteInFileInZip override failed for %{public}s", name.c_str());
            ok = false;
        }
    } else {
        if (unzOpenCurrentFile(src) != UNZ_OK) {
            LOGE("CopyZipEntry: unzOpenCurrentFile failed for %{public}s", name.c_str());
            ok = false;
        } else {
            std::vector<uint8_t> buf(kZipBufSize);
            int n;
            while ((n = unzReadCurrentFile(src, buf.data(), kZipBufSize)) > 0) {
                if (zipWriteInFileInZip(dst, buf.data(), n) != ZIP_OK) {
                    LOGE("CopyZipEntry: zipWriteInFileInZip failed for %{public}s", name.c_str());
                    ok = false;
                    break;
                }
            }
            if (n < 0) {
                LOGE("CopyZipEntry: unzReadCurrentFile error for %{public}s n=%{public}d",
                     name.c_str(), n);
                ok = false;
            }
            unzCloseCurrentFile(src);
        }
    }
    zipCloseFileInZip(dst);
    (void)info;  // info unused for now; reserved for future mtime preservation
    return ok;
}

// Read a named zip entry from an APK/HAP into memory.
bool ReadZipEntry(const std::string& apkPath, const std::string& entryName,
                  std::vector<uint8_t>& out) {
    unzFile zf = unzOpen(apkPath.c_str());
    if (zf == nullptr) return false;
    bool ok = false;
    if (unzLocateFile(zf, entryName.c_str(), 0) == UNZ_OK) {
        unz_file_info info{};
        if (unzGetCurrentFileInfo(zf, &info, nullptr, 0, nullptr, 0, nullptr, 0) == UNZ_OK &&
            unzOpenCurrentFile(zf) == UNZ_OK) {
            out.resize(info.uncompressed_size);
            int n = out.empty() ? 0
                                : unzReadCurrentFile(zf, out.data(), info.uncompressed_size);
            unzCloseCurrentFile(zf);
            ok = (n == static_cast<int>(info.uncompressed_size));
        }
    }
    unzClose(zf);
    return ok;
}

// Resolve the launcher icon the way Android does: read android:icon from the
// manifest, resolve that resource ID to a real file via resources.arsc — in
// framework-res.apk for framework references (pkg 0x01) or in the app APK for
// app resources (pkg 0x7f) — and read those bytes. Returns false (so the caller
// falls back to the legacy ic_launcher path-grep) when the manifest has no
// android:icon or the id cannot be resolved.
// See doc/helloworld_icon_diff_analysis.html for why this matters.
bool ReadIconByManifest(const std::string& srcApkPath, std::vector<uint8_t>& out) {
    oh_adapter::ApkManifestParser::ManifestData md;
    if (!oh_adapter::ApkManifestParser::Parse(srcApkPath, md)) {
        LOGW("ReadIconByManifest: manifest parse failed for %{public}s, falling back",
             srcApkPath.c_str());
        return false;
    }
    const uint32_t iconId = static_cast<uint32_t>(md.appIcon);
    if (iconId == 0) {
        LOGI("ReadIconByManifest: manifest declares no android:icon, falling back");
        return false;
    }
    const uint32_t pkg = (iconId >> 24) & 0xff;
    // Framework refs (@android:...) live in framework-res.apk on the device.
    const std::string arscApk = (pkg == 0x01)
        ? std::string("/system/android/framework/framework-res.apk")
        : srcApkPath;

    std::string entryPath;
    if (!oh_adapter::ResolveResourceIdToFile(arscApk, iconId, entryPath)) {
        LOGW("ReadIconByManifest: cannot resolve icon 0x%{public}08x via %{public}s, falling back",
             iconId, arscApk.c_str());
        return false;
    }
    if (!ReadZipEntry(arscApk, entryPath, out) || out.empty()) {
        LOGW("ReadIconByManifest: cannot read %{public}s from %{public}s, falling back",
             entryPath.c_str(), arscApk.c_str());
        return false;
    }
    LOGI("ReadIconByManifest: android:icon 0x%{public}08x -> %{public}s!%{public}s "
         "(%{public}zu bytes)", iconId, arscApk.c_str(), entryPath.c_str(), out.size());
    return true;
}

// Build a module.json that declares the APK's permissions.
//
// Android's <uses-permission> list is parsed by ApkManifestParser but was never
// carried anywhere: ApkBundleParser mapped each name and threw the result away,
// and the template HAP's module.json (a byte array baked into this binary) has no
// requestPermissions field. Net effect: every installed APK had zero permissions.
//
// Only permissions with a REAL entry in the mapping table are emitted.
// PermissionMapper::MapToOH() synthesizes an "ohos.permission.android.<X>" name
// for anything unknown, and OH defines no such permission — declaring one is at
// best ignored and at worst grounds for BMS to reject the module.
//
// Returns false (caller keeps the template's module.json) when the manifest
// cannot be parsed, the template entry cannot be read or parsed, or nothing
// mappable was found.
bool BuildModuleJsonWithPermissions(const std::string& templateHapPath,
                                    const std::string& srcApkPath,
                                    std::vector<uint8_t>& out) {
    oh_adapter::ApkManifestParser::ManifestData md;
    if (!oh_adapter::ApkManifestParser::Parse(srcApkPath, md)) {
        LOGW("BuildModuleJson: manifest parse failed for %{public}s", srcApkPath.c_str());
        return false;
    }
    if (md.usesPermissions.empty()) {
        LOGI("BuildModuleJson: APK declares no <uses-permission>");
        return false;
    }

    std::vector<uint8_t> raw;
    if (!ReadZipEntry(templateHapPath, "module.json", raw) || raw.empty()) {
        LOGW("BuildModuleJson: cannot read module.json from template hap");
        return false;
    }
    nlohmann::json j = nlohmann::json::parse(raw.begin(), raw.end(), nullptr, /*allow_exceptions=*/false);
    if (j.is_discarded() || !j.contains("module") || !j["module"].is_object()) {
        LOGW("BuildModuleJson: template module.json is not the expected shape");
        return false;
    }

    // Schema per OH's own module.json5 samples:
    //   "module": { ..., "requestPermissions": [ { "name": "ohos.permission.X" } ] }
    // Shared with the JSON handed to BMS (oh_adapter_install_apk_c_entry.cpp) —
    // the two must declare exactly the same set, so both go through MapDeclared().
    oh_adapter::MapDeclaredStats st;
    const auto mapped = oh_adapter::PermissionMapper::MapDeclared(md.usesPermissions, &st);
    if (mapped.empty()) {
        LOGW("BuildModuleJson: nothing declarable out of %{public}zu permission(s) "
             "(unmapped=%{public}zu, above-normal=%{public}zu)",
             st.declared, st.unmapped, st.aboveNormal);
        return false;
    }
    nlohmann::json perms = nlohmann::json::array();
    for (const auto& m : mapped) {
        perms.push_back(nlohmann::json{{"name", m.name}});
    }
    size_t unmapped = st.unmapped, droppedLevel = st.aboveNormal, disagreed = st.disagreements;
    const bool usedDevice = st.usedDeviceDefs;

    j["module"]["requestPermissions"] = perms;
    const std::string dumped = j.dump();
    out.assign(dumped.begin(), dumped.end());
    LOGI("BuildModuleJson: requestPermissions=%{public}zu (declared=%{public}zu, unmapped=%{public}zu, "
         "above-normal=%{public}zu, levelSource=%{public}s, disagreements=%{public}zu)",
         perms.size(), md.usesPermissions.size(), unmapped, droppedLevel,
         usedDevice ? "device" : "compiled-in-fallback", disagreed);
    return true;
}

// Resolve the launcher label the way Android does: read android:label from the
// manifest. It is usually a @string reference, so resolve that resource ID to
// its string value via resources.arsc (framework-res.apk for pkg 0x01, the app
// APK for pkg 0x7f). Falls back to a literal android:label, then the package
// name. Returns false only when the manifest cannot be parsed at all.
bool ReadLabelByManifest(const std::string& srcApkPath, std::string& outLabel) {
    oh_adapter::ApkManifestParser::ManifestData md;
    if (!oh_adapter::ApkManifestParser::Parse(srcApkPath, md)) {
        LOGW("ReadLabelByManifest: manifest parse failed for %{public}s", srcApkPath.c_str());
        return false;
    }
    // 1. Literal android:label (rare, e.g. android:label="My App").
    if (!md.appLabel.empty()) {
        outLabel = md.appLabel;
        return true;
    }
    // 2. @string reference -> resolve via resources.arsc.
    if (md.appLabelResId != 0) {
        const uint32_t lid = static_cast<uint32_t>(md.appLabelResId);
        const uint32_t pkg = (lid >> 24) & 0xff;
        const std::string arscApk = (pkg == 0x01)
            ? std::string("/system/android/framework/framework-res.apk")
            : srcApkPath;
        std::string val;
        if (oh_adapter::ResolveResourceIdToString(arscApk, lid, val) && !val.empty()) {
            outLabel = val;
            return true;
        }
        LOGW("ReadLabelByManifest: cannot resolve label 0x%{public}08x, falling back to pkg name", lid);
    }
    // 3. Fall back to the package name (better than the template placeholder).
    if (!md.packageName.empty()) {
        outLabel = md.packageName;
        return true;
    }
    return false;
}

// Rebuild a restool resources.index, replacing the app_name (resId 0x01000000)
// and EntryAbility_label (0x01000003) string values with `label`. Recomputes the
// IDSS offset table and the total-length header (offset 128) so a variable-length
// label fits — validated against the committed template (see template_entry_hap.h).
//
// Layout (little-endian): header[0..128), totalLen u32 @128, ... "IDSS" tag @148,
// entryCount u32 @152, IDSS table @156 = entryCount * { u32 resId, u32 offset }.
// Each entry @offset = { u32 contentSize, content }, content =
// { u32 a, u32 resId, u16 valLen, value+'\0', u16 nameLen, name+'\0' }.
//
// Returns false (leaving `out` untouched) when the index does not match this
// layout, so the caller keeps the template's placeholder label.
bool RebuildResourcesIndexLabel(const std::vector<uint8_t>& in,
                                const std::string& label,
                                std::vector<uint8_t>& out) {
    auto rd32 = [&](size_t o) -> uint32_t {
        uint32_t v = 0;
        std::memcpy(&v, in.data() + o, 4);
        return v;
    };
    if (in.size() < 160 || std::memcmp(in.data() + 148, "IDSS", 4) != 0) {
        return false;
    }
    const uint32_t cnt = rd32(152);
    const size_t base = 156;
    const size_t first = base + static_cast<size_t>(cnt) * 8;
    if (cnt == 0 || cnt > 64 || first > in.size()) {
        return false;
    }

    struct Ent { uint32_t resId; uint32_t off; };
    std::vector<Ent> table(cnt);
    for (uint32_t i = 0; i < cnt; ++i) {
        table[i] = { rd32(base + i * 8), rd32(base + i * 8 + 4) };
    }

    out.assign(in.begin(), in.begin() + first);  // fixed prefix (header + IDSS table)

    std::vector<Ent> order = table;
    std::sort(order.begin(), order.end(),
              [](const Ent& a, const Ent& b) { return a.off < b.off; });

    constexpr uint32_t kAppNameId = 0x01000000;
    constexpr uint32_t kAbilityLabelId = 0x01000003;
    std::vector<std::pair<uint32_t, uint32_t>> newOff;  // resId -> new offset
    newOff.reserve(cnt);

    auto put32 = [&](uint32_t v) {
        out.push_back(v & 0xff);
        out.push_back((v >> 8) & 0xff);
        out.push_back((v >> 16) & 0xff);
        out.push_back((v >> 24) & 0xff);
    };

    for (const Ent& e : order) {
        if (e.off + 4 > in.size()) return false;
        const uint32_t size = rd32(e.off);
        if (static_cast<size_t>(e.off) + 4 + size > in.size()) return false;
        const uint8_t* content = in.data() + e.off + 4;

        std::vector<uint8_t> nc;
        if (e.resId == kAppNameId || e.resId == kAbilityLabelId) {
            if (size < 10) return false;
            uint16_t vlen = 0;
            std::memcpy(&vlen, content + 8, 2);
            if (10u + vlen > size) return false;
            nc.insert(nc.end(), content, content + 8);            // a, resId
            const uint16_t newvlen = static_cast<uint16_t>(label.size() + 1);
            nc.push_back(newvlen & 0xff);
            nc.push_back((newvlen >> 8) & 0xff);
            nc.insert(nc.end(), label.begin(), label.end());      // value
            nc.push_back(0);                                      // null terminator
            nc.insert(nc.end(), content + 10 + vlen, content + size);  // nameLen + name
        } else {
            nc.insert(nc.end(), content, content + size);
        }
        newOff.emplace_back(e.resId, static_cast<uint32_t>(out.size()));
        put32(static_cast<uint32_t>(nc.size()));
        out.insert(out.end(), nc.begin(), nc.end());
    }

    const uint32_t total = static_cast<uint32_t>(out.size());
    std::memcpy(out.data() + 128, &total, 4);
    for (uint32_t i = 0; i < cnt; ++i) {
        uint32_t no = table[i].off;  // default: unchanged
        for (const auto& p : newOff) {
            if (p.first == table[i].resId) { no = p.second; break; }
        }
        std::memcpy(out.data() + base + i * 8 + 4, &no, 4);
    }
    return true;
}

// One record to append to a restool resources.index (starting window colours
// and custom splash icons; starting_window_adapter_design.html 6.4).
struct IndexRecord {
    uint32_t resType;    // restool ResType: 14 = color, 19 = media
    uint32_t resId;
    std::string name;    // resource name (no NUL)
    std::string value;   // "#AARRGGBB" or "entry/resources/base/media/x.png" (no NUL)
};

// Append `records` to a resources.index laid out as RebuildResourcesIndexLabel
// describes: the IDSS count grows by N, the (id, offset) table gets N more
// rows, every existing record moves down by 8*N bytes (offsets recomputed) and
// the new records follow the old ones.  Record content mirrors what restool
// 6.1 emits for a colour: { u32 resType, u32 resId, u16 valLen, value+'\0',
// u16 nameLen, name+'\0' } (measured on ECS: a "#FFFFFFFF"/"start_window_bg"
// colour is a 38-byte content).  Returns false (out untouched) on any layout
// mismatch so the caller keeps the unmodified index.
bool AppendResourcesIndexRecords(const std::vector<uint8_t>& in,
                                 const std::vector<IndexRecord>& records,
                                 std::vector<uint8_t>& out) {
    auto rd32 = [&](size_t o) -> uint32_t {
        uint32_t v = 0;
        std::memcpy(&v, in.data() + o, 4);
        return v;
    };
    if (records.empty()) return false;
    if (in.size() < 160 || std::memcmp(in.data() + 148, "IDSS", 4) != 0) return false;
    const uint32_t cnt = rd32(152);
    const size_t base = 156;
    const size_t first = base + static_cast<size_t>(cnt) * 8;
    if (cnt == 0 || cnt > 4096 || first > in.size()) return false;
    const uint32_t newCnt = cnt + static_cast<uint32_t>(records.size());
    if (newCnt > 65535) return false;

    struct Ent { uint32_t resId; uint32_t off; };
    std::vector<Ent> table(cnt);
    for (uint32_t i = 0; i < cnt; ++i) {
        table[i] = { rd32(base + i * 8), rd32(base + i * 8 + 4) };
        if (table[i].off + 4 > in.size()) return false;
    }
    std::vector<Ent> order = table;
    std::sort(order.begin(), order.end(),
              [](const Ent& a, const Ent& b) { return a.off < b.off; });

    std::vector<uint8_t> o;
    o.reserve(in.size() + records.size() * 64);
    o.assign(in.begin(), in.begin() + base);            // header + KEYS block + "IDSS"
    std::memcpy(o.data() + 152, &newCnt, 4);
    o.resize(first + records.size() * 8, 0);            // room for the enlarged table
    auto put32 = [&](uint32_t v) {
        o.push_back(v & 0xff);
        o.push_back((v >> 8) & 0xff);
        o.push_back((v >> 16) & 0xff);
        o.push_back((v >> 24) & 0xff);
    };
    auto put16 = [&](uint16_t v) {
        o.push_back(v & 0xff);
        o.push_back((v >> 8) & 0xff);
    };

    std::vector<Ent> placed;   // resId -> new offset
    placed.reserve(newCnt);
    for (const Ent& e : order) {                         // existing records, verbatim
        const uint32_t size = rd32(e.off);
        if (static_cast<size_t>(e.off) + 4 + size > in.size()) return false;
        placed.push_back({ e.resId, static_cast<uint32_t>(o.size()) });
        o.insert(o.end(), in.begin() + e.off, in.begin() + e.off + 4 + size);
    }
    for (const IndexRecord& r : records) {               // appended records
        if (r.name.empty() || r.value.empty() || r.name.size() > 200 || r.value.size() > 400) return false;
        const uint16_t valLen = static_cast<uint16_t>(r.value.size() + 1);
        const uint16_t nameLen = static_cast<uint16_t>(r.name.size() + 1);
        const uint32_t size = 4 + 4 + 2 + valLen + 2 + nameLen;
        placed.push_back({ r.resId, static_cast<uint32_t>(o.size()) });
        put32(size);
        put32(r.resType);
        put32(r.resId);
        put16(valLen);
        o.insert(o.end(), r.value.begin(), r.value.end());
        o.push_back(0);
        put16(nameLen);
        o.insert(o.end(), r.name.begin(), r.name.end());
        o.push_back(0);
    }
    // Table: original rows keep their order, new rows follow.
    for (uint32_t i = 0; i < cnt; ++i) {
        uint32_t no = table[i].off;
        for (const Ent& p : placed) {
            if (p.resId == table[i].resId) { no = p.off; break; }
        }
        std::memcpy(o.data() + base + i * 8, &table[i].resId, 4);
        std::memcpy(o.data() + base + i * 8 + 4, &no, 4);
    }
    for (size_t k = 0; k < records.size(); ++k) {
        const size_t row = base + (cnt + k) * 8;
        std::memcpy(o.data() + row, &records[k].resId, 4);
        std::memcpy(o.data() + row + 4, &placed[cnt + k].off, 4);
    }
    const uint32_t total = static_cast<uint32_t>(o.size());
    std::memcpy(o.data() + 128, &total, 4);
    out.swap(o);
    return true;
}

// Write one in-memory buffer as a new entry of `dst` (deflated like the copies).
bool WriteZipEntry(zipFile dst, const std::string& name, const std::vector<uint8_t>& data) {
    zip_fileinfo zfi{};
    if (zipOpenNewFileInZip(dst, name.c_str(), &zfi, nullptr, 0, nullptr, 0, nullptr,
                            Z_DEFLATED, Z_DEFAULT_COMPRESSION) != ZIP_OK) {
        LOGE("WriteZipEntry: zipOpenNewFileInZip failed for %{public}s", name.c_str());
        return false;
    }
    const bool ok = data.empty() ||
        zipWriteInFileInZip(dst, data.data(), static_cast<unsigned>(data.size())) == ZIP_OK;
    zipCloseFileInZip(dst);
    if (!ok) LOGE("WriteZipEntry: write failed for %{public}s", name.c_str());
    return ok;
}

}  // anonymous namespace

void ApkInstaller::BuildSplashPlan(const std::string& apkPath,
                                   const ApkManifestParser::ManifestData& md,
                                   SplashPlan& out) {
    out = SplashPlan();
    const size_t n = md.activities.size();
    out.specs.resize(n);
    out.bgIds.resize(n, 0);
    out.iconIds.resize(n, SplashPlan::kAppIconId);
    for (size_t i = 0; i < n; ++i) {
        const auto& ability = md.activities[i];
        const uint32_t themeId = static_cast<uint32_t>(
            ability.theme != 0 ? ability.theme : md.appTheme);
        try {
            ResolveSplashSpec(apkPath, themeId, md.targetSdkVersion, out.specs[i]);
        } catch (...) {
            out.specs[i] = SplashSpec();
            LOGW("BuildSplashPlan: %{public}s resolver threw; defaults", ability.name.c_str());
        }
        out.bgIds[i] = SplashPlan::kFirstDynamicId + static_cast<uint32_t>(i);
    }
    // Custom raster splash icons take the ids after the colours, in order.
    uint32_t next = SplashPlan::kFirstDynamicId + static_cast<uint32_t>(n);
    for (size_t i = 0; i < n; ++i) {
        if (out.specs[i].iconEntryPath.empty()) continue;
        out.iconIds[i] = next;
        out.customIcons.emplace_back(next, out.specs[i].iconEntryPath);
        ++next;
    }
}

bool ApkInstaller::ExtractAndPackResourceHap(const std::string& srcApkPath,
                                             const std::string& outHapPath) {
    LOGI("ExtractAndPackResourceHap: apk=%{public}s out=%{public}s",
         srcApkPath.c_str(), outHapPath.c_str());

    std::vector<uint8_t> apkIconBytes;
    // Prefer resolving android:icon (matches what stock Android shows); fall
    // back to the legacy ic_launcher path-grep, then to the template placeholder.
    if (!ReadIconByManifest(srcApkPath, apkIconBytes) &&
        !ReadApkLauncherIcon(srcApkPath, apkIconBytes)) {
        LOGW("ExtractAndPackResourceHap: APK has no recognizable launcher icon, "
             "synthesized HAP will use template's placeholder icon");
        // Continue anyway — at least the resources.index structure is valid.
    }

    // 1. Write embedded template HAP to a temp file so minizip can read it.
    // outHapPath is the bundle's entry.hap (e.g. /data/app/el1/bundle/public/<pkg>/
    // entry.hap), passed by base_bundle_installer via ExtractFiles(APK_RESOURCES_HAP)
    // -> installd -> oh_adapter_build_resources_hap(apk, entryHapPath). It runs in the
    // installd/installs context (which can write the bundle dir), NOT foundation.
    std::string templateTmp = outHapPath + ".template.tmp";
    {
        std::ofstream f(templateTmp, std::ios::binary | std::ios::trunc);
        if (!f) {
            LOGE("ExtractAndPackResourceHap: cannot open template tmp %{public}s errno=%{public}d (%{public}s)",
                 templateTmp.c_str(), errno, strerror(errno));
            return false;
        }
        f.write(reinterpret_cast<const char*>(ohos_adapter_template_resources_hap),
                ohos_adapter_template_resources_hap_len);
    }

    // 1b. Resolve the real app label and rebuild resources.index so the launcher
    // shows the app's own name instead of the template placeholder ("Hello World").
    // Mirrors the icon override below: read android:label -> resources.arsc -> the
    // string value, then patch the two label strings (app_name 0x01000000 +
    // EntryAbility_label 0x01000003) inside resources.index. On any failure we keep
    // the template index, so a label problem can never break the (working) icon path.
    std::vector<uint8_t> rebuiltIndex;
    {
        std::string realLabel;
        std::vector<uint8_t> tmplIndex;
        if (ReadLabelByManifest(srcApkPath, realLabel) && !realLabel.empty() &&
            ReadZipEntry(templateTmp, "resources.index", tmplIndex) &&
            RebuildResourcesIndexLabel(tmplIndex, realLabel, rebuiltIndex)) {
            LOGI("ExtractAndPackResourceHap: label -> \"%{public}s\" (resources.index %{public}zu -> %{public}zu bytes)",
                 realLabel.c_str(), tmplIndex.size(), rebuiltIndex.size());
        } else {
            rebuiltIndex.clear();
            LOGW("ExtractAndPackResourceHap: label rebuild skipped, keeping template label");
        }
    }

    // 1b'. Starting-window records (starting_window_adapter_design.html 6.4):
    // one colour per Activity, plus any custom raster splash icon, appended to
    // resources.index with the ids BuildSplashPlan assigns (the BMS-side
    // manifest entry writes the same ids into the ability records).  Same
    // fail-soft rule as the label: on any problem keep the index as it is,
    // which leaves OH on its own starting-page fallback -- never a broken HAP.
    SplashPlan splashPlan;
    {
        ApkManifestParser::ManifestData md;
        std::vector<uint8_t> baseIndex;
        if (ApkManifestParser::Parse(srcApkPath, md) && !md.activities.empty() &&
            (!rebuiltIndex.empty() ? (baseIndex = rebuiltIndex, true)
                                   : ReadZipEntry(templateTmp, "resources.index", baseIndex))) {
            BuildSplashPlan(srcApkPath, md, splashPlan);
            std::vector<IndexRecord> records;
            records.reserve(splashPlan.bgIds.size() + splashPlan.customIcons.size());
            for (size_t i = 0; i < splashPlan.bgIds.size(); ++i) {
                char hex[16];
                snprintf(hex, sizeof(hex), "#%08X", splashPlan.specs[i].bgColor);
                records.push_back({ 14u, splashPlan.bgIds[i], "sw_bg_" + std::to_string(i), hex });
            }
            for (size_t k = 0; k < splashPlan.customIcons.size(); ++k) {
                const std::string leaf = "sw_icon_" + std::to_string(k) + ".png";
                records.push_back({ 19u, splashPlan.customIcons[k].first,
                                    "sw_icon_" + std::to_string(k),
                                    "entry/resources/base/media/" + leaf });
            }
            std::vector<uint8_t> withSplash;
            if (AppendResourcesIndexRecords(baseIndex, records, withSplash)) {
                rebuiltIndex.swap(withSplash);
                LOGI("ExtractAndPackResourceHap: splash records +%{public}zu colours +%{public}zu icons "
                     "(resources.index -> %{public}zu bytes)", splashPlan.bgIds.size(),
                     splashPlan.customIcons.size(), rebuiltIndex.size());
            } else {
                splashPlan = SplashPlan();
                LOGW("ExtractAndPackResourceHap: splash record append skipped, keeping index");
            }
        } else {
            LOGW("ExtractAndPackResourceHap: splash plan skipped (manifest/index unavailable)");
        }
    }

    // 1c. Carry the APK's <uses-permission> list into the synthesized module.json.
    // The template's module.json declares NO requestPermissions at all, and until
    // 2026-07-27 nothing ever added any: every installed APK ended up with ZERO
    // permissions (verified with `bm dump -n <bundle>`: "permissions": [] against
    // 22 for a system app). The visible symptom was the App failing to reach the
    // network — musl logged `create socket failed for family: 2, errno: 1` (EPERM)
    // — because android.permission.INTERNET never became ohos.permission.INTERNET.
    // Same fail-soft rule as the label rebuild: on any problem keep the template's
    // module.json rather than risk breaking a working install.
    std::vector<uint8_t> rebuiltModuleJson;
    {
        if (!BuildModuleJsonWithPermissions(templateTmp, srcApkPath, rebuiltModuleJson)) {
            rebuiltModuleJson.clear();
            LOGW("ExtractAndPackResourceHap: requestPermissions injection skipped, "
                 "keeping template module.json (app will have NO permissions)");
        }
    }

    // 2. Open template (read) and outHap (write).
    unzFile src = unzOpen(templateTmp.c_str());
    if (src == nullptr) {
        LOGE("ExtractAndPackResourceHap: cannot open template hap as zip");
        ::unlink(templateTmp.c_str());
        return false;
    }
    zipFile dst = zipOpen(outHapPath.c_str(), APPEND_STATUS_CREATE);
    if (dst == nullptr) {
        LOGE("ExtractAndPackResourceHap: cannot create output hap %{public}s",
             outHapPath.c_str());
        unzClose(src);
        ::unlink(templateTmp.c_str());
        return false;
    }

    // 3. Iterate template entries; replace icon entries with APK icon bytes.
    bool ok = true;
    int rc = unzGoToFirstFile(src);
    while (rc == UNZ_OK) {
        char name[512];
        unz_file_info info{};
        if (unzGetCurrentFileInfo(src, &info, name, sizeof(name),
                                  nullptr, 0, nullptr, 0) != UNZ_OK) {
            ok = false;
            break;
        }
        std::string entryName(name);

        const std::vector<uint8_t>* overrideData = nullptr;
        if (!apkIconBytes.empty() &&
            (entryName == "resources/base/media/icon.png" ||
             entryName == "resources/base/media/app_icon.png")) {
            overrideData = &apkIconBytes;
        } else if (!rebuiltIndex.empty() && entryName == "resources.index") {
            overrideData = &rebuiltIndex;
        } else if (!rebuiltModuleJson.empty() && entryName == "module.json") {
            overrideData = &rebuiltModuleJson;
        }

        if (!CopyZipEntry(src, dst, entryName, info, overrideData)) {
            ok = false;
            break;
        }
        rc = unzGoToNextFile(src);
    }

    // 3b. Custom splash icons referenced by the appended media records.
    for (size_t k = 0; ok && k < splashPlan.customIcons.size(); ++k) {
        std::vector<uint8_t> png;
        if (!ReadZipEntry(srcApkPath, splashPlan.customIcons[k].second, png) || png.empty()) {
            // The record then points at a missing file: OH's GetPixelMap fails
            // and the starting page falls back to colour-only, as designed.
            LOGW("ExtractAndPackResourceHap: splash icon %{public}s unreadable, colour-only",
                 splashPlan.customIcons[k].second.c_str());
            continue;
        }
        ok = WriteZipEntry(dst, "resources/base/media/sw_icon_" + std::to_string(k) + ".png", png);
    }

    zipClose(dst, nullptr);
    unzClose(src);
    ::unlink(templateTmp.c_str());

    if (!ok) {
        ::unlink(outHapPath.c_str());
        return false;
    }

    ::chmod(outHapPath.c_str(), 0644);
    struct stat st{};
    if (::stat(outHapPath.c_str(), &st) == 0) {
        LOGI("ExtractAndPackResourceHap: wrote %{public}s (%{public}lld bytes)",
             outHapPath.c_str(), static_cast<long long>(st.st_size));
    }
    return true;
}

bool ApkInstaller::RemoveApk(const std::string& packageName) {
    LOGI("RemoveApk: package=%{public}s", packageName.c_str());

    std::string installDir = std::string(ANDROID_INSTALL_DIR) + "/" + packageName;
    std::string dataDir = std::string(ANDROID_DATA_DIR) + "/" + packageName;
    std::string extDir = std::string(ANDROID_EXT_DIR) + "/" + packageName;

    bool success = true;
    if (!OHOS::ForceRemoveDirectory(installDir)) {
        LOGW("Failed to remove install dir: %{public}s", installDir.c_str());
        success = false;
    }
    if (!OHOS::ForceRemoveDirectory(dataDir)) {
        LOGW("Failed to remove data dir: %{public}s", dataDir.c_str());
        success = false;
    }
    if (!OHOS::ForceRemoveDirectory(extDir)) {
        LOGW("Failed to remove ext dir: %{public}s", extDir.c_str());
        success = false;
    }

    return success;
}

bool ApkInstaller::CreateInstallDirs(const std::string& packageName) {
    std::string installDir = std::string(ANDROID_INSTALL_DIR) + "/" + packageName;
    std::string libDir = installDir + "/lib";
    std::string oatDir = installDir + "/oat";

    return MkdirRecursive(installDir, 0755) &&
           MkdirRecursive(libDir, 0755) &&
           MkdirRecursive(oatDir, 0755);
}

bool ApkInstaller::CopyApk(const std::string& src, const std::string& dst) {
    std::ifstream in(src, std::ios::binary);
    if (!in) {
        LOGE("CopyApk: failed to open source: %{public}s", src.c_str());
        return false;
    }

    std::ofstream out(dst, std::ios::binary | std::ios::trunc);
    if (!out) {
        LOGE("CopyApk: failed to create destination: %{public}s", dst.c_str());
        return false;
    }

    char buffer[COPY_BUFFER_SIZE];
    while (in.read(buffer, sizeof(buffer)) || in.gcount() > 0) {
        out.write(buffer, in.gcount());
        if (!out) {
            LOGE("CopyApk: write failed");
            return false;
        }
    }

    // Set read-only for APK file
    chmod(dst.c_str(), 0644);
    return true;
}

// Direction 2 (2026-08-07): RewriteDtNeededForCompat (M-rewrite-1, the
// libdl.so->libbc.so DT_NEEDED repurpose) is RETIRED.  In the single-Bionic
// app process there is no libbc.so; leaving the rewrite in would point the
// APK's DT_NEEDED at a library that does not exist and make every dlopen
// fail.  Extracted .so files are now left byte-identical to the APK content.

bool ApkInstaller::ExtractNativeLibs(const std::string& apkPath,
                                      const std::string& libDir,
                                      const std::string& primaryAbiArg) {
    // GMS part A review r2: "strict:<abi>" (libbms passes it only with persist.nanhaiplus.bms.isolated_splits on)
    // makes any library that cannot be read, written or verified fail the extraction.  A plain <abi> extracts and
    // answers exactly as before (a failed entry is skipped, success reported); T81 decides whether strict becomes
    // the default.
    const bool strict = primaryAbiArg.rfind("strict:", 0) == 0;
    const std::string primaryAbi = strict ? primaryAbiArg.substr(7) : primaryAbiArg;
    bool complete = true;
    MkdirRecursive(libDir, 0755);

    unzFile zip = unzOpen(apkPath.c_str());
    if (zip == nullptr) {
        LOGE("ExtractNativeLibs: failed to open APK");
        return false;
    }

    std::string prefix = "lib/" + primaryAbi + "/";
    int extractedCount = 0;
    int nextRc = UNZ_END_OF_LIST_OF_FILE;

    if (unzGoToFirstFile(zip) == UNZ_OK) {
        do {
            char filename[512];
            unz_file_info fileInfo;
            if (unzGetCurrentFileInfo(zip, &fileInfo, filename, sizeof(filename),
                                       nullptr, 0, nullptr, 0) != UNZ_OK) {
                complete = false;
                continue;
            }

            std::string entryName(filename);
            if (entryName.compare(0, prefix.size(), prefix) != 0) continue;
            if (entryName.size() <= prefix.size()) continue;  // Skip directory entry

            // Extract .so filename
            std::string soName = entryName.substr(prefix.size());
            if (soName.find('/') != std::string::npos) continue;  // Skip subdirectories

            // Extract file
            if (unzOpenCurrentFile(zip) != UNZ_OK) {
                LOGW("ExtractNativeLibs: failed to open entry: %{public}s", entryName.c_str());
                complete = false;
                continue;
            }

            std::string outPath = libDir + "/" + soName;
            std::ofstream out(outPath, std::ios::binary | std::ios::trunc);
            if (!out) {
                LOGW("ExtractNativeLibs: failed to create: %{public}s", outPath.c_str());
                unzCloseCurrentFile(zip);
                complete = false;
                continue;
            }

            char buffer[COPY_BUFFER_SIZE];
            int bytesRead;
            while ((bytesRead = unzReadCurrentFile(zip, buffer, sizeof(buffer))) > 0) {
                out.write(buffer, bytesRead);
            }

            out.close();
            // UNZ_CRCERROR when the data does not match its CRC
            if (unzCloseCurrentFile(zip) != UNZ_OK || bytesRead < 0 || !out) {
                LOGW("ExtractNativeLibs: %{public}s extracted incompletely (read %{public}d)", entryName.c_str(), bytesRead);
                complete = false;
            }

            // Set executable permission for .so files
            if (chmod(outPath.c_str(), 0755) != 0) complete = false;
            extractedCount++;

            // Direction 2: no DT_NEEDED rewrite, no symbol rename — the .so is
            // handed to the Bionic linker byte-identical to the APK content.

            LOGI("Extracted: %{public}s", soName.c_str());
        } while ((nextRc = unzGoToNextFile(zip)) == UNZ_OK);
    }

    unzClose(zip);
    if (nextRc != UNZ_END_OF_LIST_OF_FILE) complete = false;   // the directory walk stopped on an error
    LOGI("ExtractNativeLibs: extracted %{public}d files from %{public}s",
         extractedCount, primaryAbi.c_str());
    if (strict && !complete) {
        LOGE("ExtractNativeLibs: %{public}s: lib/%{public}s extracted incompletely; refused (strict)",
             apkPath.c_str(), primaryAbi.c_str());
        return false;
    }
    return true;
}

const char* ApkInstaller::GetRuntimeIsa() {
#if defined(__aarch64__) || defined(__LP64__)
    return "arm64";
#else
    return "arm";
#endif
}

bool ApkInstaller::RunDexOpt(const std::string& apkPath, const std::string& oatDir,
                              int32_t uid, const std::string& isa,
                              const std::string& compilerFilter) {
    // Pre-flight the compiler. dex2oat is a host-only artifact in this project
    // (out/host-tools/, used offline to bake the boot image) and is deliberately
    // not deployed, so DEX2OAT_PATH normally does not exist on device. Checking
    // up front turns what used to be a fork/exec that died with status 127 and a
    // reasonless "DEX optimization failed" warning into one actionable line.
    if (access(DEX2OAT_PATH, X_OK) != 0) {
        LOGE("RunDexOpt: %{public}s is not executable (%{public}s) — no on-device "
             "AOT compiler, skipping dexopt for %{public}s",
             DEX2OAT_PATH, strerror(errno), apkPath.c_str());
        return false;
    }

    std::string oatFile = oatDir + "/base.odex";

    std::vector<std::string> args = {
        DEX2OAT_PATH,
        "--dex-file=" + apkPath,
        "--oat-file=" + oatFile,
        "--instruction-set=" + isa,
        "--compiler-filter=" + compilerFilter,
        "--boot-image=" + std::string(BOOT_IMAGE_PATH),
        "--android-root=" + std::string(ANDROID_ROOT),
    };

    LOGI("RunDexOpt: %{public}s -> %{public}s (filter=%{public}s)",
         apkPath.c_str(), oatFile.c_str(), compilerFilter.c_str());

    pid_t pid = fork();
    if (pid < 0) {
        LOGE("RunDexOpt: fork failed: %{public}s", strerror(errno));
        return false;
    }

    if (pid == 0) {
        // Child process
        setuid(uid);

        std::vector<const char*> argv;
        for (const auto& arg : args) {
            argv.push_back(arg.c_str());
        }
        argv.push_back(nullptr);

        execv(argv[0], const_cast<char**>(argv.data()));
        // execv failed
        _exit(127);
    }

    // Parent: wait for dex2oat to finish
    int status;
    waitpid(pid, &status, 0);

    if (WIFEXITED(status) && WEXITSTATUS(status) == 0) {
        LOGI("RunDexOpt: success");
        return true;
    }

    LOGE("RunDexOpt: dex2oat exited with status %{public}d", WEXITSTATUS(status));
    return false;
}

// =============================================================================
// Install-time / background dexopt on the deployed APK (the live path).
//
// Unlike RunDexOpt above -- which belongs to the dead DeployApk path and is
// never reached under `bm install` -- this one is called from installd via
// oh_adapter_dexopt_apk, after BMS has copied base.apk into the bundle.
//
// The dex2oat argv shape is not a guess: running dex2oat by hand on device
// with only --boot-image and --instruction-set fails with "Boot classpath is
// empty -> Failed to create runtime" (exit 2, empty outputs).  Adding the two
// -Xbootclasspath runtime args makes it succeed.  --class-loader-context is
// required for the artifacts to be accepted later:
// OatFileAssistant::ClassLoaderContextIsOkay verifies it whenever the filter
// has verification enabled, which every filter used here has.
//
// dexopt design 6.4 (P2): the engine mirrors AOSP's Dexopter.dexopt() --
// whatever the reason, a profile-guided target filter first merges the app's
// current profiles into the reference profile (profman), then asks whether
// the existing artifacts still satisfy the target (dexoptanalyzer), and only
// then compiles.  Without any profile the target degrades to "verify", the
// state every fresh install is in.  All three tools run as children in the
// dex2oat SELinux domain (dex2oat_exec label on each binary).
// =============================================================================
namespace {

constexpr const char* PROFMAN_PATH = "/system/android/bin/profman";
constexpr const char* DEXOPTANALYZER_PATH = "/system/android/bin/dexoptanalyzer";
constexpr const char* PROFILES_ROOT = "/data/misc/profiles";
constexpr const char* PRIMARY_PROF = "primary.prof";
constexpr int ANDROID_PER_USER_RANGE = 100000;      // UserHandle.PER_USER_RANGE
constexpr const char* DEXOPT_TMP_SUBDIR = ".dexopt-tmp";

// profman exit codes (art/profman/include/profman/profman_result.h).
constexpr int PROFMAN_COMPILE = 1;
constexpr int PROFMAN_SKIP_SMALL_DELTA = 2;
constexpr int PROFMAN_SKIP_EMPTY_PROFILES = 7;
// dexoptanalyzer exit codes (art/dexoptanalyzer/dexoptanalyzer.cc).
constexpr int DEXOPTANALYZER_NO_DEXOPT_NEEDED = 0;
constexpr int DEXOPTANALYZER_MAX_NEEDED_CODE = 5;

// Decision trail, appended to the oat dir's dex2oat.log next to the tools'
// own output.  Independent of hilog on purpose: installd is an on-demand OH
// service and the adapter hilog gate has been observed to emit nothing from
// it (2026-09-18), while this file is what forensics reads anyway (AOSP artd
// logs its "Running dex2oat: ..." lines the same way, to logcat).
void Trace(const std::string& logPath, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
// No O_APPEND anywhere in this file: SELinux grants the installs domain
// `write` on data_app_el1_androidoat but not `append`, and O_APPEND needs the
// latter (2026-09-18: avc denied { append } ... dex2oat.log, which silently
// dropped this trail AND every tool's stderr).  open + lseek(SEEK_END) is the
// same semantics under `write` alone; the file has one writer at a time.
int OpenLogForAppend(const std::string& logPath) {
    int fd = open(logPath.c_str(), O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0) {
        lseek(fd, 0, SEEK_END);
    }
    return fd;
}

void Trace(const std::string& logPath, const char* fmt, ...) {
    int fd = OpenLogForAppend(logPath);
    if (fd < 0) {
        return;
    }
    char buf[2048];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf) - 1, fmt, ap);
    va_end(ap);
    if (n < 0) {
        close(fd);
        return;
    }
    size_t len = static_cast<size_t>(n) < sizeof(buf) - 1 ? static_cast<size_t>(n) : sizeof(buf) - 1;
    buf[len] = '\n';
    (void)write(fd, buf, len + 1);
    close(fd);
}

// The device's <library> declarations: the same directory the app process reads (AndroidPackageResolver
// .PERMISSIONS_DIR), so both sides see the same libraries at the same paths.
constexpr const char* PERMISSIONS_DIR = "/system/android/etc/permissions";

// The class loader context of the deployed APK (shared_library_clc.h): PCL[]{<its shared libraries>}, which is what
// LoadedApk builds at run time.  Fail safe: no manifest, no readable permissions directory -> PCL[] (the context
// used before), with the reason in dex2oat.log; an unreadable file is skipped, as the app process skips it.
std::string DexoptClassLoaderContext(const ApkManifestParser::ManifestData* md, const std::string& logPath) {
    if (md == nullptr) {
        Trace(logPath, "[clc] manifest unreadable -> %s", oh_adapter::shlib::kEmptyClc);
        return oh_adapter::shlib::kEmptyClc;
    }
    std::vector<oh_adapter::shlib::UsesLibrary> uses;
    for (size_t i = 0; i < md->sharedLibraryFiles.size(); ++i) {
        bool required = i < md->sharedLibraryRequired.size() ? md->sharedLibraryRequired[i] : true;
        uses.push_back({md->sharedLibraryFiles[i], required});
    }
    DIR* dir = opendir(PERMISSIONS_DIR);
    if (dir == nullptr) {
        Trace(logPath, "[clc] %s unreadable (%s) -> %s", PERMISSIONS_DIR, strerror(errno), oh_adapter::shlib::kEmptyClc);
        return oh_adapter::shlib::kEmptyClc;
    }
    std::vector<std::string> names;
    while (struct dirent* de = readdir(dir)) {
        std::string n = de->d_name;
        if (n.size() > 4 && n.compare(n.size() - 4, 4, ".xml") == 0) names.push_back(n);
    }
    closedir(dir);
    // SystemConfig.readPermissions defers platform.xml; the others by name (AndroidPackageResolver.libraries)
    std::sort(names.begin(), names.end(), [](const std::string& a, const std::string& b) {
        if (a == "platform.xml" || b == "platform.xml") return b == "platform.xml" && a != "platform.xml";
        return a < b;
    });
    std::vector<std::string> xmls;
    for (const auto& n : names) {
        std::ifstream in(std::string(PERMISSIONS_DIR) + "/" + n, std::ios::binary);
        if (!in) {
            Trace(logPath, "[clc] %s/%s unreadable: skipped", PERMISSIONS_DIR, n.c_str());
            continue;
        }
        xmls.emplace_back((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    }
    std::vector<std::string> log;
    auto exists = [](const std::string& path) {
        struct stat st;
        return stat(path.c_str(), &st) == 0;   // File.exists
    };
    // isSystemApp false: installd dexopts BMS-installed bundles; the preinstalled system APKs (FLAG_SYSTEM on the
    // app side) are not dexopted here.
    // PackageParser.parseUsesSdk: no targetSdkVersion -> minSdkVersion (default 1)
    const int target = md->targetSdkVersion > 0 ? md->targetSdkVersion : (md->minSdkVersion > 0 ? md->minSdkVersion : 1);
    std::string clc = oh_adapter::shlib::ClassLoaderContext(xmls, exists, uses, target, false, &log);
    for (const auto& l : log) Trace(logPath, "[clc] %s", l.c_str());
    return clc;
}

// Files the tools must reach are opened HERE, in installd, and handed over as
// inherited fds -- exactly artd's shape (--profile-file-fd / --apk-fd).  The
// app's current profile is 0600 uid:uid; the dex2oat domain the tools run in
// has no dac_override on purpose, so a path there is EACCES (profman exit 5,
// kErrorCannotLock, measured 2026-09-18), while installd carries
// dac_override and only needs `fd use` + read/write/lock on the file type,
// which the P1 policy already grants the dex2oat domain.  No O_CLOEXEC: the
// fd must survive exec.  The parent closes it after the wait.
int OpenForChild(const std::string& path, int flags) {
    return open(path.c_str(), flags);
}

void CloseAll(std::vector<int>& fds) {
    for (int fd : fds) {
        if (fd >= 0) {
            close(fd);
        }
    }
    fds.clear();
}

// Fork + exec one tool, stdout/stderr appended to logPath.  Returns the exit
// status, or -1 for a signalled child (logged with the signal number) and
// -2 when fork itself failed.  127 = execv failed (missing binary, or the
// dex2oat_exec label denies the transition) -- reported like any other exit.
int RunTool(const std::vector<std::string>& args, const std::string& logPath,
            const char* tag) {
    {
        std::string line = std::string("[engine] exec ");
        for (const auto& a : args) {
            line += a;
            line += ' ';
        }
        Trace(logPath, "%s", line.c_str());
    }
    pid_t pid = fork();
    if (pid < 0) {
        LOGE("%{public}s: fork failed: %{public}s", tag, strerror(errno));
        return -2;
    }
    if (pid == 0) {
        // The children create an ART runtime (dexoptanalyzer, dex2oat) or read
        // ART files (profman); installd's own environment carries none of the
        // Android world roots, so seed the two ART reads for defaults.
        setenv("ANDROID_ROOT", "/system/android", 1);
        setenv("ANDROID_DATA", "/data", 1);
        // installd's stdout/stderr go nowhere, and the Bionic linker reports a
        // failed exec ("CANNOT LINK EXECUTABLE ...") on stderr before any of
        // the tool's own logging exists -- without this redirect such a failure
        // is invisible and looks like a plain non-zero exit.
        int logFd = OpenLogForAppend(logPath);
        if (logFd >= 0) {
            dup2(logFd, STDOUT_FILENO);
            dup2(logFd, STDERR_FILENO);
            close(logFd);
        }
        std::vector<const char*> argv;
        argv.reserve(args.size() + 1);
        for (const auto& a : args) {
            argv.push_back(a.c_str());
        }
        argv.push_back(nullptr);
        execv(argv[0], const_cast<char**>(argv.data()));
        _exit(127);
    }
    int status = 0;
    waitpid(pid, &status, 0);
    if (WIFSIGNALED(status)) {
        LOGE("%{public}s: killed by signal %{public}d -- see %{public}s", tag, WTERMSIG(status),
             logPath.c_str());
        Trace(logPath, "[engine] %s killed by signal %d", tag, WTERMSIG(status));
        return -1;
    }
    Trace(logPath, "[engine] %s exit %d", tag, WEXITSTATUS(status));
    return WEXITSTATUS(status);
}

bool FileSize(const std::string& path, off_t* size) {
    struct stat st;
    if (stat(path.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) {
        return false;
    }
    *size = st.st_size;
    return true;
}

bool CopyFileContents(const std::string& from, const std::string& to, mode_t mode) {
    int in = open(from.c_str(), O_RDONLY | O_CLOEXEC);
    if (in < 0) {
        return false;
    }
    int out = open(to.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, mode);
    if (out < 0) {
        close(in);
        return false;
    }
    char buf[65536];
    ssize_t n;
    bool ok = true;
    while ((n = read(in, buf, sizeof(buf))) > 0) {
        const char* p = buf;
        while (n > 0) {
            ssize_t w = write(out, p, n);
            if (w < 0) {
                ok = false;
                break;
            }
            p += w;
            n -= w;
        }
        if (!ok) {
            break;
        }
    }
    if (n < 0) {
        ok = false;
    }
    close(in);
    close(out);
    return ok;
}

void RemoveTreeShallow(const std::string& dir) {
    DIR* d = opendir(dir.c_str());
    if (d != nullptr) {
        struct dirent* e;
        while ((e = readdir(d)) != nullptr) {
            if (strcmp(e->d_name, ".") == 0 || strcmp(e->d_name, "..") == 0) {
                continue;
            }
            unlink((dir + "/" + e->d_name).c_str());
        }
        closedir(d);
    }
    rmdir(dir.c_str());
}

// /data/app/el1/bundle/public/<pkg>/android/oat/<isa> -> <pkg>.  This is the
// layout this library itself lays down at install time (deployedDir + "/oat/"),
// so the derivation is exact, not heuristic; anything else is refused.
bool PackageFromOatDir(const std::string& oatDir, std::string* pkg) {
    static const std::string kPrefix = "/data/app/el1/bundle/public/";
    if (oatDir.compare(0, kPrefix.size(), kPrefix) != 0) {
        return false;
    }
    size_t start = kPrefix.size();
    size_t slash = oatDir.find('/', start);
    if (slash == std::string::npos || slash == start) {
        return false;
    }
    size_t android = slash;
    if (oatDir.compare(slash, 5, "/apk-") == 0) {
        android = oatDir.find_first_not_of("0123456789", slash + 5);
        if (android == std::string::npos || android == slash + 5) return false;
    }
    if (oatDir.compare(android, std::string::npos, "/android/oat/" + oatDir.substr(oatDir.rfind('/') + 1)) != 0) {
        return false;
    }
    *pkg = oatDir.substr(start, slash - start);
    return pkg->find("..") == std::string::npos;
}

}  // namespace

bool ApkInstaller::DexOptDeployedApk(const std::string& deployedApk,
                                      const std::string& oatDir,
                                      const std::string& isa,
                                      const std::string& reason,
                                      int32_t uid) {
    const std::string logPath = oatDir + "/dex2oat.log";
    // Fresh log per run, opened before any gate so that every exit below
    // leaves its reason in the file (adapter LOGI is below the Adapter_Native
    // default threshold and invisible in installd).  On a first install the
    // oat dir does not exist yet: the truncate fails harmlessly and Trace()
    // creates the file once MkdirRecursive below has run.
    {
        int fd = open(logPath.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (fd >= 0) {
            close(fd);
        }
    }
    // Manifest gates first (design 6.3.3).  The parser reads AndroidManifest.xml
    // straight out of the deployed APK; a parse failure is treated as
    // "not debuggable, no embedded dex", i.e. the compile still happens -- the
    // same choice AOSP makes when the flags are absent.
    bool debuggable = false;
    bool useEmbeddedDex = false;
    int32_t targetSdk = 0;
    ApkManifestParser::ManifestData md;
    const bool haveManifest = ApkManifestParser::Parse(deployedApk, md);
    {
        if (haveManifest) {
            debuggable = md.debuggable;
            useEmbeddedDex = md.useEmbeddedDex;
            targetSdk = md.targetSdkVersion;
        } else {
            LOGW("DexOptDeployedApk: manifest of %{public}s unreadable -- gates default to off",
                 deployedApk.c_str());
        }
    }
    if (debuggable) {
        // AOSP InstallPackageHelper: performDexopt = false for a debuggable
        // package; nothing is compiled and nothing is an error.  The profile
        // directories were prepared by installd before this call, so the app
        // still collects a profile (ProfileSaver does not look at debuggable).
        LOGI("DexOptDeployedApk: %{public}s is debuggable -- no dexopt (reason=%{public}s)",
             deployedApk.c_str(), reason.c_str());
        Trace(logPath, "[engine] skipped: %s is debuggable -- no dexopt (reason=%s)",
              deployedApk.c_str(), reason.c_str());
        return true;
    }
    if (access(DEX2OAT_PATH, X_OK) != 0) {
        LOGE("DexOptDeployedApk: %{public}s not executable (%{public}s) -- skipping",
             DEX2OAT_PATH, strerror(errno));
        Trace(logPath, "[engine] failed: %s not executable (%s)", DEX2OAT_PATH, strerror(errno));
        return false;
    }
    if (!MkdirRecursive(oatDir, 0755)) {
        LOGE("DexOptDeployedApk: cannot create %{public}s", oatDir.c_str());
        Trace(logPath, "[engine] failed: cannot create %s (%s)", oatDir.c_str(), strerror(errno));
        return false;
    }
    // NOTE: the oat dir must carry data_app_el1_androidoat before the compiler
    // writes into it (a fresh dir inherits data_app_el1_file, which the dex2oat
    // domain may not write -- OH reserves that type for the installer).  The
    // relabel is done by the CALLER, in installd's DexOptApk: installd already
    // links libselinux, while this library does not and must not -- the device
    // has no /system/lib/libselinux.z.so, so a DT_NEEDED on it resolves lazily
    // and kills the process on the first selinux call.
    Trace(logPath, "[engine] start apk=%s oat=%s isa=%s reason=%s uid=%d euid=%d debuggable=%d useEmbeddedDex=%d targetSdk=%d",
          deployedApk.c_str(), oatDir.c_str(), isa.c_str(), reason.c_str(), uid, static_cast<int>(geteuid()),
          debuggable ? 1 : 0, useEmbeddedDex ? 1 : 0, targetSdk);

    // ---- 1. Target filter and profile collection (design 6.4.1 / 6.4.2) ----
    // AOSP pm.dexopt.install and pm.dexopt.bg-dexopt are both speed-profile;
    // useEmbeddedDex pins verify (Dexopter.adjustCompilerFilter).
    std::string compilerFilter = useEmbeddedDex ? "verify" : "speed-profile";
    if (useEmbeddedDex) {
        LOGI("DexOptDeployedApk: %{public}s declares useEmbeddedDex -- filter pinned to verify",
             deployedApk.c_str());
    }
    std::string pkg;
    if (!PackageFromOatDir(oatDir, &pkg)) {
        LOGW("DexOptDeployedApk: %{public}s is not a bundle oat dir -- no profile lookup", oatDir.c_str());
    }
    Trace(logPath, "[engine] pkg=%s filter=%s", pkg.empty() ? "<none>" : pkg.c_str(), compilerFilter.c_str());
    // Current profiles: the two writers' locations (ART ProfileSaver at
    // uid/PER_USER_RANGE, androidx.profileinstaller at 0), non-empty only.
    std::vector<std::string> curProfiles;
    if (!pkg.empty() && uid >= 0 && compilerFilter == "speed-profile") {
        std::vector<int> users = { 0 };
        if (uid / ANDROID_PER_USER_RANGE != 0) {
            users.push_back(uid / ANDROID_PER_USER_RANGE);
        }
        for (int n : users) {
            std::string p = std::string(PROFILES_ROOT) + "/cur/" + std::to_string(n) + "/" + pkg + "/" + PRIMARY_PROF;
            off_t sz = 0;
            bool ok = FileSize(p, &sz);
            Trace(logPath, "[engine] cur profile %s: %s size=%lld errno=%d", p.c_str(), ok ? "ok" : "stat-failed",
                  static_cast<long long>(sz), ok ? 0 : errno);
            if (ok && sz > 0) {
                curProfiles.push_back(p);
                LOGI("DexOptDeployedApk: profile %{public}s (%{public}lld bytes)", p.c_str(),
                     static_cast<long long>(sz));
            }
        }
    }
    const std::string refDir = std::string(PROFILES_ROOT) + "/ref/" + pkg;
    const std::string refProfile = refDir + "/" + PRIMARY_PROF;
    const std::string refTmp = refProfile + ".tmp";
    bool haveRef = false;
    {
        off_t sz = 0;
        haveRef = !pkg.empty() && FileSize(refProfile, &sz) && sz > 0;
        Trace(logPath, "[engine] ref profile %s: %s size=%lld; %zu cur profile(s)", refProfile.c_str(),
              haveRef ? "present" : "absent", static_cast<long long>(sz), curProfiles.size());
    }

    // ---- 2. profman: merge cur into a copy of ref (Dexopter.mergeProfiles) ----
    // profman exit codes: 1 = merged, worth compiling; 2 / 7 = nothing new
    // (small delta / all empty); 3..6 = errors, which AOSP treats as "no
    // profile this round" and we do the same, keeping the cur files (a bad
    // profile must not block the compile of a good one next time).
    int profmanCode = -1;
    std::string profileForCompile;
    if (!curProfiles.empty()) {
        if (access(PROFMAN_PATH, X_OK) != 0) {
            LOGE("DexOptDeployedApk: %{public}s not executable -- profile-guided compile unavailable",
                 PROFMAN_PATH);
        } else {
            unlink(refTmp.c_str());
            bool seeded = haveRef ? CopyFileContents(refProfile, refTmp, 0640)
                                  : (close(open(refTmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0640)) == 0);
            if (!seeded) {
                LOGE("DexOptDeployedApk: cannot seed %{public}s: %{public}s", refTmp.c_str(), strerror(errno));
                Trace(logPath, "[engine] cannot seed %s: %s", refTmp.c_str(), strerror(errno));
            } else {
                std::vector<std::string> args = { PROFMAN_PATH };
                std::vector<int> fds;
                bool fdOk = true;
                for (const auto& c : curProfiles) {
                    int fd = OpenForChild(c, O_RDONLY);
                    fdOk = fdOk && fd >= 0;
                    fds.push_back(fd);
                    args.push_back("--profile-file-fd=" + std::to_string(fd));
                }
                int refFd = OpenForChild(refTmp, O_RDWR);
                int apkFd = OpenForChild(deployedApk, O_RDONLY);
                fdOk = fdOk && refFd >= 0 && apkFd >= 0;
                fds.push_back(refFd);
                fds.push_back(apkFd);
                args.push_back("--reference-profile-file-fd=" + std::to_string(refFd));
                args.push_back("--apk-fd=" + std::to_string(apkFd));
                args.push_back("--dex-location=" + deployedApk);
                if (!fdOk) {
                    Trace(logPath, "[engine] cannot open profman inputs: %s", strerror(errno));
                    LOGE("DexOptDeployedApk: cannot open profman inputs: %{public}s", strerror(errno));
                    profmanCode = -3;
                } else {
                    profmanCode = RunTool(args, logPath, "DexOptDeployedApk/profman");
                }
                CloseAll(fds);
                LOGI("DexOptDeployedApk: profman returned %{public}d (%{public}zu cur profile(s), ref %{public}s)",
                     profmanCode, curProfiles.size(), haveRef ? "existing" : "new");
                if (profmanCode == PROFMAN_COMPILE) {
                    profileForCompile = refTmp;
                } else {
                    unlink(refTmp.c_str());
                    if (profmanCode == PROFMAN_SKIP_SMALL_DELTA || profmanCode == PROFMAN_SKIP_EMPTY_PROFILES) {
                        // Nothing new in cur; compile (if needed at all) with the
                        // reference profile as it stands.
                        if (haveRef) {
                            profileForCompile = refProfile;
                        }
                    }
                }
            }
        }
    } else if (haveRef && compilerFilter == "speed-profile") {
        // No fresh cur data but a merged reference exists (e.g. reinstall
        // right after a background dexopt): compile with it if needed.
        profileForCompile = refProfile;
        profmanCode = PROFMAN_SKIP_EMPTY_PROFILES;
    }
    Trace(logPath, "[engine] profman=%d profileForCompile=%s", profmanCode,
          profileForCompile.empty() ? "<none>" : profileForCompile.c_str());
    if (compilerFilter == "speed-profile" && profileForCompile.empty()) {
        // Dexopter: "A profile guided dexopt with no profile is essentially
        // 'verify'" -- made explicit so the needed-check below uses the real
        // target and the artifacts are not mistaken for profile-guided ones.
        compilerFilter = "verify";
    }

    // The class loader context, the same for dexoptanalyzer and dex2oat (R-ADP-076 F1): the odex must be compiled for
    // the context LoadedApk builds, or ART rejects it (ClassLoaderContextIsOkay).  Logged for the board check.
    const std::string computedClc = DexoptClassLoaderContext(haveManifest ? &md : nullptr, logPath);
    // A context that made dex2oat fail before (marker, shared_library_clc.h) is not tried again: PCL[] for both
    // tools, so dexoptanalyzer accepts the PCL[] odex instead of asking for a recompile on every round.
    const std::string markerPath = oatDir + "/" + oh_adapter::shlib::kClcFallbackMarker;
    std::string marker;
    {
        std::ifstream in(markerPath, std::ios::binary);
        if (in) marker.assign((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    }
    const std::string clc = oh_adapter::shlib::EffectiveClc(computedClc, marker);
    if (clc != computedClc) {
        Trace(logPath, "[clc] %s failed dex2oat before (marker %s) -> %s", computedClc.c_str(), markerPath.c_str(),
              clc.c_str());
    }
    Trace(logPath, "[engine] class-loader-context=%s", clc.c_str());

    // ---- 3. dexoptanalyzer: are the existing artifacts good enough? ----
    // Only meaningful when artifacts exist; a fresh install compiles outright.
    // Exit 0 = nothing to do; 1..5 = compile (2/4 = boot image changed, the
    // recovery path of design 2.4); >5 = error, treated as "compile".
    const std::string oatFile = oatDir + "/base.odex";
    {
        off_t sz = 0;
        if (FileSize(oatFile, &sz) && access(DEXOPTANALYZER_PATH, X_OK) == 0) {
            std::vector<std::string> args = {
                DEXOPTANALYZER_PATH,
                "--dex-file=" + deployedApk,
                "--isa=" + isa,
                "--compiler-filter=" + compilerFilter,
                "--class-loader-context=" + clc,
                "--image=" + std::string(BOOT_IMAGE_PATH),
                "--android-data=/data",
                "--runtime-arg", "-Xbootclasspath:" + std::string(DEX2OAT_BOOTCLASSPATH),
                "--runtime-arg", "-Xbootclasspath-locations:" + std::string(DEX2OAT_BOOTCLASSPATH),
            };
            if (profmanCode >= 0) {
                args.push_back("--profile-analysis-result=" + std::to_string(profmanCode));
            }
            Trace(logPath, "[engine] dexoptanalyzer --class-loader-context=%s", clc.c_str());
            int code = RunTool(args, logPath, "DexOptDeployedApk/dexoptanalyzer");
            LOGI("DexOptDeployedApk: dexoptanalyzer returned %{public}d (filter=%{public}s)", code,
                 compilerFilter.c_str());
            if (code == DEXOPTANALYZER_NO_DEXOPT_NEEDED) {
                if (profileForCompile == refTmp) {
                    // The merged profile is still the newer truth: keep it.
                    if (rename(refTmp.c_str(), refProfile.c_str()) != 0) {
                        LOGW("DexOptDeployedApk: rename %{public}s failed: %{public}s", refTmp.c_str(), strerror(errno));
                    }
                }
                LOGI("DexOptDeployedApk: artifacts up to date -- skipped (reason=%{public}s)", reason.c_str());
                Trace(logPath, "[engine] skipped: artifacts up to date (dexoptanalyzer 0, profman %d) reason=%s",
                      profmanCode, reason.c_str());
                return true;
            }
            if (code > DEXOPTANALYZER_MAX_NEEDED_CODE) {
                LOGW("DexOptDeployedApk: dexoptanalyzer error %{public}d -- compiling anyway", code);
            }
        }
    }

    // ---- 4. dex2oat into a temp dir inside the oat dir (same fs, same label) ----
    const std::string tmpDir = oatDir + "/" + DEXOPT_TMP_SUBDIR;
    RemoveTreeShallow(tmpDir);
    if (mkdir(tmpDir.c_str(), 0755) != 0) {
        LOGE("DexOptDeployedApk: cannot create %{public}s: %{public}s", tmpDir.c_str(), strerror(errno));
        unlink(refTmp.c_str());
        return false;
    }
    const std::string tmpOat = tmpDir + "/base.odex";
    const std::string tmpVdex = tmpDir + "/base.vdex";
    const std::string tmpArt = tmpDir + "/base.art";
    const std::string swapFile = tmpDir + "/base.odex.swap";
    const bool profileGuided = (compilerFilter == "speed-profile");
    // Fail safe (R-ADP-076 F1): a dex2oat that fails with the shared-library context is run once more with PCL[] --
    // a context problem must never cost the app its compile; the PCL[] result is what every compile was before.
    std::string dex2oatClc = clc;
    int code = -1;
    for (;;) {
        std::vector<std::string> args = {
            DEX2OAT_PATH,
            "--dex-file=" + deployedApk,
            "--oat-file=" + tmpOat,
            "--instruction-set=" + isa,
            "--compiler-filter=" + compilerFilter,
            "--compilation-reason=" + reason,
            "--boot-image=" + std::string(BOOT_IMAGE_PATH),
            "--android-root=" + std::string(ANDROID_ROOT),
            "--runtime-arg", "-Xbootclasspath:" + std::string(DEX2OAT_BOOTCLASSPATH),
            "--runtime-arg", "-Xbootclasspath-locations:" + std::string(DEX2OAT_BOOTCLASSPATH),
            "--class-loader-context=" + dex2oatClc,
            // default_art_config.mk dalvik.vm.dex2oat-Xms/Xmx; runtime_libart.mk
            // dalvik.vm.dex2oat-resolve-startup-strings; dalvik.vm.dex2oat-swap.
            "--runtime-arg", "-Xms64m",
            "--runtime-arg", "-Xmx512m",
            "--resolve-startup-const-strings=true",
            "--swap-file=" + swapFile,
        };
        if (targetSdk > 0) {
            args.push_back("--runtime-arg");
            args.push_back("-Xtarget-sdk-version:" + std::to_string(targetSdk));
        }
        std::vector<int> dex2oatFds;
        if (profileGuided) {
            // artd: --profile-file-fd + --app-image-fd + --image-format
            // (dalvik.vm.appimageformat=lz4) for every profile-guided compile.
            // The profile is an inherited fd for the same DAC reason as profman's.
            int profFd = OpenForChild(profileForCompile, O_RDONLY);
            if (profFd < 0) {
                Trace(logPath, "[engine] cannot open %s: %s", profileForCompile.c_str(), strerror(errno));
                LOGE("DexOptDeployedApk: cannot open %{public}s: %{public}s", profileForCompile.c_str(), strerror(errno));
                RemoveTreeShallow(tmpDir);
                unlink(refTmp.c_str());
                return false;
            }
            dex2oatFds.push_back(profFd);
            args.push_back("--profile-file-fd=" + std::to_string(profFd));
            args.push_back("--app-image-file=" + tmpArt);
            args.push_back("--image-format=lz4");
        }
        // Compact dex is kept for every reason, including install.  artd passes
        // --compact-dex-level=none for interactive-priority (install) runs to save
        // compile time (artd.cc, PriorityClass::INTERACTIVE); on this 2 GB / eMMC
        // device the trade is the other way round: the flag grew base.vdex from
        // 262 to 291 MB and the vdex page faults are the main thread's largest
        // D-state source (dexopt design 9.3, compact-dex A/B 2026-09-20).
        LOGI("DexOptDeployedApk: %{public}s -> %{public}s (filter=%{public}s isa=%{public}s reason=%{public}s profile=%{public}s)",
             deployedApk.c_str(), oatFile.c_str(), compilerFilter.c_str(), isa.c_str(), reason.c_str(),
             profileGuided ? profileForCompile.c_str() : "-");
        Trace(logPath, "[engine] dex2oat --class-loader-context=%s", dex2oatClc.c_str());
        code = RunTool(args, logPath, "DexOptDeployedApk/dex2oat");
        CloseAll(dex2oatFds);
        unlink(swapFile.c_str());
        if (!oh_adapter::shlib::ShouldRetryWithEmptyClc(code, dex2oatClc)) break;   // signal / fork / exec: no retry
        Trace(logPath, "[engine] dex2oat=%d with class-loader-context=%s -- retrying with %s", code, dex2oatClc.c_str(),
              oh_adapter::shlib::kEmptyClc);
        LOGW("DexOptDeployedApk: dex2oat failed (%{public}d) with context %{public}s -- retrying with PCL[]", code,
             dex2oatClc.c_str());
        unlink(tmpOat.c_str());
        unlink(tmpVdex.c_str());
        unlink(tmpArt.c_str());
        dex2oatClc = oh_adapter::shlib::kEmptyClc;
    }
    off_t oatSz = 0, vdexSz = 0, artSz = 0;
    // odex + vdex are the compile; the app image is a bonus dex2oat may
    // legitimately skip (very large app, no boot image in its runtime) while
    // still exiting 0 -- it is committed when present, never required.
    const bool produced = (code == 0) && FileSize(tmpOat, &oatSz) && FileSize(tmpVdex, &vdexSz);
    const bool haveArt = profileGuided && FileSize(tmpArt, &artSz);
    if (produced && profileGuided && !haveArt) {
        Trace(logPath, "[engine] WARNING: speed-profile compile produced no app image (see dex2oat's own log)");
        LOGW("DexOptDeployedApk: no app image for %{public}s -- committing odex/vdex only", deployedApk.c_str());
    }
    Trace(logPath, "[engine] dex2oat=%d odex=%lld vdex=%lld art=%lld produced=%d", code, static_cast<long long>(oatSz),
          static_cast<long long>(vdexSz), static_cast<long long>(artSz), produced ? 1 : 0);
    if (!produced) {
        LOGE("DexOptDeployedApk: dex2oat exited with status %{public}d (outputs %{public}s) -- old artifacts kept, see %{public}s",
             code, (code == 0) ? "incomplete" : "n/a", logPath.c_str());
        RemoveTreeShallow(tmpDir);
        unlink(refTmp.c_str());
        return false;
    }

    // ---- 5. Commit (Dexopter.commit + cleanupCurProfiles) ----
    // rename() within the same directory: a running app keeps the old inodes, the next start sees the new files.
    // The old odex is retired first and the new one published last (dexopt_commit.h): an odex is only ever beside
    // the vdex it was written with -- ART does not check that pairing, and a stale odex beside a new vdex resolves
    // classes through a garbage type lookup table.  A failure past the first step removes the set (no odex: ART runs
    // from the vdex alone or the APK); a failure to retire the old odex leaves the old set untouched.
    oh_adapter::PosixDexoptFsOps fs;
    const oh_adapter::DexoptCommitResult committed = oh_adapter::CommitDexoptArtifacts(fs, oatDir, tmpDir, haveArt);
    if (!committed.ok) {
        LOGE("DexOptDeployedApk: commit failed at %{public}s: %{public}s -- %{public}s, see %{public}s",
             committed.failed_step, strerror(committed.error),
             std::string(committed.failed_step) == "unlink old odex" ? "the previous artifacts kept"
                                                                     : "no artifacts left (runs from the APK)",
             oatDir.c_str());
        Trace(logPath, "[engine] commit failed at %s: %s", committed.failed_step, strerror(committed.error));
        RemoveTreeShallow(tmpDir);
        unlink(refTmp.c_str());
        return false;
    }
    switch (oh_adapter::shlib::AfterCommit(computedClc, dex2oatClc)) {
        case oh_adapter::shlib::MarkerAction::WRITE: {
            // No O_APPEND anywhere here (OpenLogForAppend): a fresh file under `write` alone.
            int fd = open(markerPath.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
            if (fd >= 0) {
                (void)write(fd, computedClc.data(), computedClc.size());
                close(fd);
            }
            Trace(logPath, "[clc] committed with %s; marker %s records %s (fd %d)", dex2oatClc.c_str(),
                  markerPath.c_str(), computedClc.c_str(), fd);
            break;
        }
        case oh_adapter::shlib::MarkerAction::REMOVE:
            if (unlink(markerPath.c_str()) == 0) {
                Trace(logPath, "[clc] committed with %s; old fallback marker removed", dex2oatClc.c_str());
            }
            break;
        case oh_adapter::shlib::MarkerAction::KEEP:
            break;
    }
    RemoveTreeShallow(tmpDir);
    if (profileForCompile == refTmp) {
        if (rename(refTmp.c_str(), refProfile.c_str()) != 0) {
            LOGW("DexOptDeployedApk: rename %{public}s -> ref failed: %{public}s", refTmp.c_str(), strerror(errno));
        }
        // AOSP deletes the cur profiles here (cleanupCurProfiles).  ART's
        // ProfileSaver never re-creates the file (Load tolerates ENOENT, Save
        // opens O_RDWR without O_CREAT), so a deleted cur profile stops
        // collection until the next install.  Truncating is the same "consumed"
        // semantics with collection intact (design 9.2).
        for (const auto& c : curProfiles) {
            if (truncate(c.c_str(), 0) != 0) {
                LOGW("DexOptDeployedApk: truncate %{public}s failed: %{public}s", c.c_str(), strerror(errno));
            }
        }
    }
    Trace(logPath, "[engine] committed filter=%s", compilerFilter.c_str());
    LOGI("DexOptDeployedApk: success -> %{public}s (odex %{public}lld B, vdex %{public}lld B, art %{public}lld B, filter=%{public}s)",
         oatFile.c_str(), static_cast<long long>(oatSz), static_cast<long long>(vdexSz),
         static_cast<long long>(artSz), compilerFilter.c_str());
    return true;
}

bool ApkInstaller::CreateDataDirs(const std::string& packageName,
                                   int32_t uid, int32_t gid) {
    std::string baseDir = std::string(ANDROID_DATA_DIR) + "/" + packageName;

    // Android-style subdirectories
    const std::vector<std::pair<std::string, mode_t>> dirs = {
        {"",              0771},
        {"/cache",        0771},
        {"/code_cache",   0771},
        {"/databases",    0771},
        {"/files",        0771},
        {"/shared_prefs", 0771},
        {"/lib",          0755},
    };

    for (const auto& [sub, mode] : dirs) {
        std::string path = baseDir + sub;
        if (!MkdirRecursive(path, mode)) {
            LOGE("CreateDataDirs: failed to create: %{public}s", path.c_str());
            return false;
        }
        chmod(path.c_str(), mode);
        chown(path.c_str(), uid, gid);
    }

    // External storage directory
    std::string extDir = std::string(ANDROID_EXT_DIR) + "/" + packageName;
    MkdirRecursive(extDir, 0771);
    chown(extDir.c_str(), uid, 1015);  // sdcard_rw GID

    LOGI("CreateDataDirs: created for %{public}s", packageName.c_str());
    return true;
}

bool ApkInstaller::SetPermissions(const std::string& path,
                                   int32_t uid, int32_t gid, mode_t mode) {
    if (chmod(path.c_str(), mode) != 0) {
        LOGW("SetPermissions: chmod failed for %{public}s: %{public}s",
             path.c_str(), strerror(errno));
        return false;
    }
    if (chown(path.c_str(), uid, gid) != 0) {
        LOGW("SetPermissions: chown failed for %{public}s: %{public}s",
             path.c_str(), strerror(errno));
        return false;
    }
    return true;
}

}  // namespace oh_adapter
