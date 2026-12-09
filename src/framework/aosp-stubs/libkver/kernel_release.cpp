// [adapter] See Android.bp in this directory for why libkver is provided here.
#include <kver/kernel_release.h>

#include <cerrno>
#include <cstdlib>
#include <string>

namespace android {
namespace kver {
namespace {

// Reads decimal digits starting at |pos|; returns false when there is not at
// least one digit.  Advances |pos| past the number.  Rejects leading '+'/'-'
// and overflow (strtoull would silently saturate).
bool ReadUint(const std::string& s, size_t* pos, uint64_t* out) {
    size_t start = *pos;
    while (*pos < s.size() && s[*pos] >= '0' && s[*pos] <= '9') ++(*pos);
    if (*pos == start) return false;
    errno = 0;
    char* end = nullptr;
    unsigned long long v = strtoull(s.substr(start, *pos - start).c_str(), &end, 10);
    if (errno != 0) return false;
    *out = static_cast<uint64_t>(v);
    return true;
}

bool Expect(const std::string& s, size_t* pos, char c) {
    if (*pos >= s.size() || s[*pos] != c) return false;
    ++(*pos);
    return true;
}

bool ExpectLiteral(const std::string& s, size_t* pos, const char* lit) {
    size_t n = std::string(lit).size();
    if (s.compare(*pos, n, lit) != 0) return false;
    *pos += n;
    return true;
}

}  // namespace

std::optional<KernelRelease> KernelRelease::Parse(const std::string& s, bool allow_suffix) {
    KernelRelease kr;
    size_t pos = 0;

    // <w>.<x>.<y>
    if (!ReadUint(s, &pos, &kr.version_)) return std::nullopt;
    if (!Expect(s, &pos, '.')) return std::nullopt;
    if (!ReadUint(s, &pos, &kr.patch_level_)) return std::nullopt;
    if (!Expect(s, &pos, '.')) return std::nullopt;
    if (!ReadUint(s, &pos, &kr.sub_level_)) return std::nullopt;

    // -android<z>
    if (!Expect(s, &pos, '-')) return std::nullopt;
    if (!ExpectLiteral(s, &pos, "android")) return std::nullopt;
    if (!ReadUint(s, &pos, &kr.android_release_)) return std::nullopt;

    // -<k>
    if (!Expect(s, &pos, '-')) return std::nullopt;
    if (!ReadUint(s, &pos, &kr.kmi_generation_)) return std::nullopt;

    // Optional trailing "-<suffix>".
    if (pos != s.size()) {
        if (!allow_suffix) return std::nullopt;
        if (s[pos] != '-') return std::nullopt;
    }

    kr.string_ = s;
    return kr;
}

}  // namespace kver
}  // namespace android
