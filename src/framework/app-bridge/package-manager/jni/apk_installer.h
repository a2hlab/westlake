/*
 * apk_installer.h
 *
 * APK file deployment: copy APK, extract native libraries,
 * run dex2oat optimization, create Android data directories.
 *
 * Called by BMS BundleInstaller after APK parsing and signature verification.
 */
#ifndef APK_INSTALLER_H
#define APK_INSTALLER_H

#include <cstdint>
#include <string>
#include <vector>

#include "apk_manifest_parser.h"  // ManifestData (splash plan input)
#include "arsc_resolver.h"        // SplashSpec

namespace oh_adapter {

// Starting-window (splash) plan for one APK: per-Activity theme resolution
// plus the resource ids the synthesized entry.hap will carry for it.  The id
// assignment is a pure function of the APK (manifest Activity order), so the
// BMS-side manifest entry and the installd-side HAP synthesis -- two entries of
// this library in two processes -- compute identical ids independently.
// Design: starting_window_adapter_design.html 6.4.
struct SplashPlan {
    // Ids fixed by the template resources.index (template_entry_hap.h).
    static constexpr uint32_t kAppIconId = 0x01000005u;     // media:icon (real app icon)
    static constexpr uint32_t kFirstDynamicId = 0x01000006u;  // first appended record

    std::vector<SplashSpec> specs;    // one per manifest Activity, same order
    std::vector<uint32_t> bgIds;      // color record id per Activity
    std::vector<uint32_t> iconIds;    // media record id per Activity (kAppIconId when none)
    // Custom splash icons to add to the HAP: (media record id, zip entry path in the APK).
    std::vector<std::pair<uint32_t, std::string>> customIcons;
};

class ApkInstaller {
public:
    struct InstallResult {
        bool success = false;
        std::string errorMsg;
        std::string installedApkPath;    // /data/app/android/{pkg}/base.apk
        std::string nativeLibPath;       // /data/app/android/{pkg}/lib/{abi}/
        std::string oatDir;              // /data/app/android/{pkg}/oat/{isa}/
    };

    /**
     * Deploy an APK file: copy to install directory, extract native libraries,
     * run DEX optimization, and create Android-style data directories.
     *
     * @param srcApkPath   Source APK file path
     * @param packageName  Package name from AndroidManifest.xml
     * @param uid          UID assigned by BMS
     * @param gid          GID assigned by BMS
     * @return InstallResult with success status and paths
     */
    // ⚠ UNREACHABLE IN PRACTICE — see the banner above the definition in
    // apk_installer.cpp. `bm install -p x.apk` never reaches this; the live
    // chain goes through oh_adapter_install_apk_with_manifest instead. Do not
    // add logic here expecting it to run.
    InstallResult DeployApk(const std::string& srcApkPath,
                            const std::string& packageName,
                            int32_t uid, int32_t gid);

    /**
     * Remove an installed APK and its data directories.
     * Called during uninstall.
     *
     * @param packageName  Package name to remove
     * @return true on success
     */
    bool RemoveApk(const std::string& packageName);

    /**
     * Select the best ABI from an APK based on device support.
     *
     * @param apkPath  Path to the APK file
     * @return Best supported ABI string, or empty when the APK has no native
     *         libs or none of them matches (use ScanNativeAbis to tell apart)
     */
    static std::string SelectPrimaryAbi(const std::string& apkPath);

    /**
     * Outcome of ScanNativeAbis, mirroring AOSP NativeLibraryHelper
     * findSupportedAbi: NO_NATIVE_LIBRARIES / a matched index /
     * INSTALL_FAILED_NO_MATCHING_ABIS.
     */
    enum class NativeAbiScan {
        NO_NATIVE_LIBRARIES,  // no lib/<abi>/*.so entry at all (pure-Java APK)
        MATCHED,              // primaryAbi holds the first supported ABI found
        NO_MATCHING_ABIS,     // native libs present, none for a supported ABI
        ERROR                 // the APK could not be opened as a zip
    };

    /**
     * Single pass over the APK's zip directory. Only entries of the form
     * lib/<abi>/<name>.so count (AOSP rule). On MATCHED, primaryAbi is the
     * first ABI of GetSupportedAbis() present; apkAbis always receives every
     * ABI directory that holds a .so, for diagnostics.
     */
    static NativeAbiScan ScanNativeAbis(const std::string& apkPath,
                                        std::string& primaryAbi,
                                        std::vector<std::string>& apkAbis);

    /** ABIs this device runs, preference order (= ro.product.cpu.abilist). */
    static const std::vector<std::string>& GetSupportedAbis();

    // ART instruction-set name ("arm" / "arm64") for this device, gated on the
    // same bitness test GetSupportedAbis() uses. Note these are ISA names, not
    // ABI names: ART writes dalvik-cache / oat paths as <isa>, so "armeabi-v7a"
    // would be wrong here and "arm64" on a 32-bit board doubly so.  Also the
    // single source of the install-time dexopt ISA ("dexIsa" in the manifest
    // JSON handed to libbms).
    static const char* GetRuntimeIsa();

    /**
     * Build an OH "resources HAP" for an APK by combining the embedded template
     * (containing module.json + resources.index referencing media:icon /
     * media:app_icon) with the APK's own launcher icon PNG bytes.
     *
     * The output HAP can be opened by OH ResourceManager's
     * createModuleResourceManager → getMediaBase64(0x01000005) to render the
     * APK's icon on the launcher desktop.
     *
     * Implements the runtime half of "方案 2b" (template + ZIP byte-level
     * replacement). See doc/apk_installation_design.html appendix C.
     *
     * @param srcApkPath  Path to the APK on disk
     * @param outHapPath  Where to write the synthesized resources HAP
     * @return true on success; false if APK has no launcher icon or ZIP fails
     */
    static bool ExtractAndPackResourceHap(const std::string& srcApkPath,
                                          const std::string& outHapPath);

    /**
     * Resolve the starting-window rules of every Activity in `md` (see
     * ResolveSplashSpec) and assign the resource ids the synthesized HAP will
     * carry: colour i -> kFirstDynamicId + i; custom raster splash icons after
     * the colours, in Activity order.  Never fails the caller: Activities whose
     * theme cannot be resolved get the Android defaults.
     */
    static void BuildSplashPlan(const std::string& apkPath,
                                const ApkManifestParser::ManifestData& md,
                                SplashPlan& out);

    /**
     * Extract every lib/<abi>/*.so from the APK into libDir and rewrite each
     * .so's libdl.so DT_NEEDED to libbc.so (bionic-compat install-time scheme).
     * Public so the installd-side C entry (oh_adapter_extract_native_libs) can
     * call it directly — mirrors ExtractAndPackResourceHap's public exposure.
     */
    bool ExtractNativeLibs(const std::string& apkPath, const std::string& libDir,
                           const std::string& primaryAbi);

    // Install-time dexopt on the APK that ART actually loads, i.e. the BMS copy
    // at <bundle>/android/base.apk.  Writes <oatDir>/base.{odex,vdex}, where
    // oatDir must be that APK's sibling oat/<isa>/ -- ART derives the odex path
    // from the dex location's directory (runtime/oat_file_assistant.cc), so any
    // other location produces artifacts nothing will ever load.
    //
    // Filter is "verify", matching what AOSP does for a first install: its
    // pm.dexopt.install is speed-profile, and Dexopter.java downgrades a
    // profile-guided filter to "verify" when no profile exists -- which is the
    // case at install time until the P2 engine (profman merge) lands.
    //
    // Gates read from the deployed APK's manifest (design 6.3.3, AOSP
    // InstallPackageHelper / Dexopter semantics):
    //   android:debuggable     -> no compilation at all (performDexopt=false);
    //                             returns true so the install is unaffected
    //   android:useEmbeddedDex -> compiler filter pinned to "verify"
    // reason is the AOSP dexopt reason ("install" / "bg-dexopt" / "cmdline"),
    // recorded in the oat header; uid locates the app's current profiles
    // (/data/misc/profiles/cur/{0,uid/100000}/<pkg>/primary.prof).
    //
    // Flow (design 6.4, = AOSP Dexopter.dexopt for every reason): collect cur
    // profiles -> profman merge into ref.tmp -> dexoptanalyzer needed-check ->
    // dex2oat speed-profile (+ app image) into oat/<isa>/.dexopt-tmp/ -> rename
    // commit, ref.tmp -> ref, cur truncated.  No profile: verify, as today.
    //
    // Runs in the installs domain (called from installd), non-fatal: a failure
    // keeps the previous artifacts (or none) and the app runs without them.
    bool DexOptDeployedApk(const std::string& deployedApk, const std::string& oatDir,
                           const std::string& isa, const std::string& reason, int32_t uid);

private:
    static constexpr const char* ANDROID_INSTALL_DIR = "/data/app/android";
    static constexpr const char* ANDROID_DATA_DIR = "/data/app/el2/0/android";
    static constexpr const char* ANDROID_EXT_DIR = "/data/app/el2/0/android_ext";
    // AOSP-native layout under the /system/android prefix (R-043): artd runs
    // /apex/com.android.art/bin/dex2oat64, so the binary keeps its own name here.
    static constexpr const char* DEX2OAT_PATH = "/system/android/bin/dex2oat64";
    static constexpr const char* BOOT_IMAGE_PATH = "/system/android/framework/boot.art";
    static constexpr const char* ANDROID_ROOT = "/system/android";

    // Boot classpath handed to on-device dex2oat / dexoptanalyzer.  dex2oat
    // creates no runtime without it ("Boot classpath is empty" -> "Failed to
    // create runtime", measured on device).  It MUST be the app runtime's own
    // BOOTCLASSPATH -- byte-identical to oh_zygote_bootstrap.cpp kBootClasspath
    // (what artd hands dex2oat on AOSP):
    //   * ART loads the boot image only when the runtime BCP has the image's
    //     BCP (boot.oat key "bootclasspath", 14 jars from gen_boot_image.sh)
    //     as a prefix.  The 10-jar musl-era list that used to sit here failed
    //     that test: dex2oat then ran WITHOUT a boot image -- no app image
    //     ("Cannot create app image without a primary boot image", dex2oat.cc),
    //     and the oat's recorded BCP checksums could never match the app's
    //     16-jar runtime, so the artifacts were "boot image out of date" at
    //     load time (2026-09-18, dexopt P2 trace).
    //   * The non-image jars at the tail (framework-bluetooth, the AOSP 17
    //     module jars -- R-039's eleven plus permission-s and sdksandbox,
    //     both 2026-11-10 --, framework-wifi (2026-11-18, R-ADP-074 A-1),
    //     the AOSP platform boot jar ext.jar (2026-11-17,
    //     R-ADP-043) and oh-adapter-framework; Route B) are part of
    //     the runtime BCP and are therefore part of the checksum list the oat
    //     header must carry.  (permission-s had been added to zygote only;
    //     re-aligned here 2026-11-10.)
    // Changing zygote's list means changing this one in the same commit.
    static constexpr const char* DEX2OAT_BOOTCLASSPATH =
        "/system/android/framework/core-oj.jar:"
        "/system/android/framework/core-libart.jar:"
        "/system/android/framework/core-icu4j.jar:"
        "/system/android/framework/okhttp.jar:"
        "/system/android/framework/bouncycastle.jar:"
        "/system/android/framework/apache-xml.jar:"
        "/system/android/framework/conscrypt.jar:"
        "/system/android/framework/adapter-mainline-stubs.jar:"
        "/system/android/framework/framework-connectivity.jar:"
        "/system/android/framework/framework-connectivity-t.jar:"
        "/system/android/framework/framework-mediaprovider.jar:"
        "/system/android/framework/framework-graphics.jar:"
        "/system/android/framework/framework-sdkextensions.jar:"
        "/system/android/framework/framework.jar:"
        "/system/android/framework/framework-bluetooth.jar:"
        "/system/android/framework/framework-location.jar:"
        "/system/android/framework/framework-ondeviceintelligence-platform.jar:"
        "/system/android/framework/framework-configinfrastructure.jar:"
        "/system/android/framework/framework-conscrypt-nsc.jar:"
        "/system/android/framework/framework-nfc.jar:"
        "/system/android/framework/framework-profiling.jar:"
        "/system/android/framework/framework-telecom.jar:"
        "/system/android/framework/framework-telephony.jar:"
        "/system/android/framework/framework-connectivity-b.jar:"
        "/system/android/framework/framework-tethering.jar:"
        "/system/android/framework/framework-webapp.jar:"
        "/system/android/framework/framework-permission-s.jar:"
        "/system/android/framework/framework-sdksandbox.jar:"
        "/system/android/framework/framework-wifi.jar:"
        "/system/android/framework/ext.jar:"
        "/system/android/framework/oh-adapter-framework.jar";

    bool CreateInstallDirs(const std::string& packageName);
    bool CopyApk(const std::string& src, const std::string& dst);
    bool RunDexOpt(const std::string& apkPath, const std::string& oatDir,
                   int32_t uid, const std::string& isa,
                   const std::string& compilerFilter);
    bool CreateDataDirs(const std::string& packageName, int32_t uid, int32_t gid);
    bool SetPermissions(const std::string& path, int32_t uid, int32_t gid, mode_t mode);
};

}  // namespace oh_adapter

#endif  // APK_INSTALLER_H
