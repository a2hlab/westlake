// [adapter] See Android.bp in this directory for why libkver is provided here.
#pragma once

#include <cstdint>
#include <optional>
#include <string>

namespace android {
namespace kver {

// A GKI kernel release string: <w>.<x>.<y>-android<z>-<k>[-<suffix>]
// e.g. "5.10.110-android13-5" or "5.10.110-android13-5-something".
//   w = version, x = patch_level, y = sub_level,
//   z = android_release, k = kmi_generation.
class KernelRelease {
  public:
    // Parses |s|.  When |allow_suffix| is false, anything after the KMI
    // generation makes the parse fail; when true, a "-<suffix>" tail is
    // accepted and kept in string().
    static std::optional<KernelRelease> Parse(const std::string& s, bool allow_suffix = false);

    uint64_t version() const { return version_; }
    uint64_t patch_level() const { return patch_level_; }
    uint64_t sub_level() const { return sub_level_; }
    uint64_t android_release() const { return android_release_; }
    uint64_t kmi_generation() const { return kmi_generation_; }

    // The original string this object was parsed from.
    const std::string& string() const { return string_; }

  private:
    KernelRelease() = default;
    uint64_t version_ = 0;
    uint64_t patch_level_ = 0;
    uint64_t sub_level_ = 0;
    uint64_t android_release_ = 0;
    uint64_t kmi_generation_ = 0;
    std::string string_;
};

}  // namespace kver
}  // namespace android
