// Host tests substitute only native ABI/resource operations that require OH.
#include "apk_installer.h"
#include "apk_manifest_parser.h"
#include <vector>

namespace oh_adapter {
ApkInstaller::InstallResult ApkInstaller::DeployApk(const std::string&, const std::string&, int32_t, int32_t)
{
    return {};
}
ApkInstaller::NativeAbiScan ApkInstaller::ScanNativeAbis(const std::string&, std::string& abi,
    std::vector<std::string>& abis)
{
    abi.clear();
    abis.clear();
    return NativeAbiScan::NO_NATIVE_LIBRARIES;
}
const std::vector<std::string>& ApkInstaller::GetSupportedAbis()
{
    static const std::vector<std::string> abis{"arm64-v8a"};
    return abis;
}
const char* ApkInstaller::GetRuntimeIsa() { return "arm64"; }
bool ApkInstaller::ExtractAndPackResourceHap(const std::string&, const std::string&) { return false; }
void ApkInstaller::BuildSplashPlan(const std::string&, const ApkManifestParser::ManifestData&, SplashPlan&) {}
bool ApkInstaller::ExtractNativeLibs(const std::string&, const std::string&, const std::string&) { return false; }
bool ApkInstaller::DexOptDeployedApk(const std::string&, const std::string&, const std::string&,
    const std::string&, int32_t) { return false; }
}
