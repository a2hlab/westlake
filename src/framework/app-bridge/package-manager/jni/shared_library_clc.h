/*
 * shared_library_clc.h -- the class loader context dexopt compiles an app for (R-ADP-076 F1).
 *
 * Since R-ADP-076 the app process resolves <uses-library> (adapter.packagemanager.SharedLibraryLogic) and LoadedApk
 * builds the app's class loader with the shared libraries: at run time the app's context is
 * PCL[base.apk]{PCL[<library jar>]{<its dependencies>}#...}.  ART accepts an odex only when the context it was
 * compiled for matches (OatFileAssistant::ClassLoaderContextIsOkay compares the encoded string, paths included), so
 * dex2oat / dexoptanalyzer must get PCL[]{...} with the same libraries, in the same order, with the same paths --
 * with the old fixed PCL[] the odex of every http.legacy app (642 of 1029 library apps) is rejected and the app
 * runs without its compiled code.
 *
 * dexopt runs in installd (oh_adapter_dexopt_apk), before any app process: this is a C++ port of SharedLibraryLogic
 * (readLibraries, Requested, update, resolve, presentDependencies) plus the encoding of
 * art/libartservice/.../PrimaryDexUtils.java (encodeClassLoader / encodeSharedLibraries: the base APK's context is
 * PCL[]{L1#L2#...}, Li = PCL[<jar>]{<dependencies>}).  tool/tests/host_dexopt_clc_test.py runs both on the same
 * inputs and requires the same libraries and the same context string.
 *
 * Fail safe: anything this cannot represent (a dependency cycle, a path ART's context syntax cannot carry) gives
 * kEmptyClc, the context dexopt used before, with the reason in `log`.  A library whose jar does not exist is absent
 * on both sides (SystemConfig: the file must exist), so it is left out, not a failure.
 * No Android or OH types; header-only.
 */
#ifndef OH_ADAPTER_SHARED_LIBRARY_CLC_H
#define OH_ADAPTER_SHARED_LIBRARY_CLC_H

#include <algorithm>
#include <climits>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace oh_adapter {
namespace shlib {

constexpr const char* kEmptyClc = "PCL[]";
// Build.VERSION.SDK_INT of the adapter framework (src/framework/assets/etc/build.prop ro.build.version.sdk;
// tool/tests/host_dexopt_clc_test.py checks the two agree).
constexpr int kDeviceSdk = 37;
constexpr int kP = 28;
constexpr int kQ = 29;

constexpr const char* ORG_APACHE_HTTP_LEGACY = "org.apache.http.legacy";
constexpr const char* ANDROID_TEST_BASE = "android.test.base";
constexpr const char* ANDROID_TEST_MOCK = "android.test.mock";
constexpr const char* ANDROID_TEST_RUNNER = "android.test.runner";
constexpr const char* ANDROID_HIDL_BASE = "android.hidl.base-V1.0-java";
constexpr const char* ANDROID_HIDL_MANAGER = "android.hidl.manager-V1.0-java";
constexpr const char* COM_GOOGLE_ANDROID_MAPS = "com.google.android.maps";
constexpr const char* WEAR_SDK = "wear-sdk";
constexpr const char* ANDROID_NET_IPSEC_IKE = "android.net.ipsec.ike";

/** Integer.parseInt(v.trim()): optional sign, decimal digits, int range; false otherwise. */
inline bool ParseLevel(const std::string& raw, int* out) {
    size_t b = 0, e = raw.size();
    while (b < e && static_cast<unsigned char>(raw[b]) <= ' ') ++b;
    while (e > b && static_cast<unsigned char>(raw[e - 1]) <= ' ') --e;
    if (b == e) return false;
    bool neg = false;
    if (raw[b] == '+' || raw[b] == '-') {
        neg = raw[b] == '-';
        if (++b == e) return false;
    }
    long long v = 0;
    for (size_t i = b; i < e; ++i) {
        if (raw[i] < '0' || raw[i] > '9') return false;
        v = v * 10 + (raw[i] - '0');
        if (v > static_cast<long long>(INT_MAX) + 1) return false;
    }
    if (neg) v = -v;
    if (v > INT_MAX || v < INT_MIN) return false;
    *out = static_cast<int>(v);
    return true;
}

/** UnboundedSdkLevel.isAtLeast for a numeric level; a codename counts as unreleased (not yet reached). */
inline bool IsAtLeast(const std::string& version, int sdkInt) {
    int v;
    return ParseLevel(version, &v) && sdkInt >= v;
}

inline bool IsAtMost(const std::string& version, int sdkInt) {
    int v;
    return !ParseLevel(version, &v) || sdkInt <= v;
}

/** String.split(":") as Java does it: trailing empty strings removed; no separator -> the string itself. */
inline std::vector<std::string> JavaSplitColon(const std::string& s) {
    if (s.find(':') == std::string::npos) return {s};
    std::vector<std::string> out;
    size_t start = 0;
    for (;;) {
        size_t p = s.find(':', start);
        out.push_back(s.substr(start, p == std::string::npos ? std::string::npos : p - start));
        if (p == std::string::npos) break;
        start = p + 1;
    }
    while (!out.empty() && out.back().empty()) out.pop_back();
    return out;
}

/** SystemConfig.SharedLibraryEntry: a library this device has (its file exists). */
struct Entry {
    std::string name;
    std::string file;
    std::vector<std::string> dependencies;
    std::string onBootclasspathSince;   // "" = absent
    std::string onBootclasspathBefore;  // "" = absent
    bool hasSince = false, hasBefore = false;
    bool canBeSafelyIgnored = false;
};

/** The device's libraries in LinkedHashMap order: a later entry of the same name replaces the earlier in place. */
class Libraries {
public:
    void Put(Entry e) {
        auto it = index_.find(e.name);
        if (it != index_.end()) {
            entries_[it->second] = std::move(e);
        } else {
            index_[e.name] = entries_.size();
            entries_.push_back(std::move(e));
        }
    }
    const Entry* Get(const std::string& name) const {
        auto it = index_.find(name);
        return it == index_.end() ? nullptr : &entries_[it->second];
    }
    const std::vector<Entry>& Values() const { return entries_; }

private:
    std::vector<Entry> entries_;
    std::map<std::string, size_t> index_;
};

namespace detail {

inline bool IsWordChar(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_';
}

inline bool IsAttrNameChar(char c) {
    return IsWordChar(c) || c == ':' || c == '-';
}

inline bool IsJavaSpace(char c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\x0B' || c == '\f' || c == '\r';
}

/** COMMENT.matcher(xml).replaceAll(""): every <!-- ... --> (non-greedy) removed; an unterminated one stays. */
inline std::string StripComments(const std::string& xml) {
    std::string out;
    size_t pos = 0;
    for (;;) {
        size_t b = xml.find("<!--", pos);
        if (b == std::string::npos) break;
        size_t e = xml.find("-->", b + 4);
        if (e == std::string::npos) break;
        out.append(xml, pos, b - pos);
        pos = e + 3;
    }
    out.append(xml, pos, std::string::npos);
    return out;
}

/** ATTR = ([\w:-]+)\s*=\s*"([^"]*)" applied with find() over the tag body. */
inline std::vector<std::pair<std::string, std::string>> Attributes(const std::string& body) {
    std::vector<std::pair<std::string, std::string>> out;
    size_t i = 0;
    while (i < body.size()) {
        if (!IsAttrNameChar(body[i])) {
            ++i;
            continue;
        }
        size_t ns = i;
        while (i < body.size() && IsAttrNameChar(body[i])) ++i;
        size_t ne = i, j = i;
        while (j < body.size() && IsJavaSpace(body[j])) ++j;
        if (j < body.size() && body[j] == '=') {
            ++j;
            while (j < body.size() && IsJavaSpace(body[j])) ++j;
            if (j < body.size() && body[j] == '"') {
                size_t vs = j + 1, ve = body.find('"', vs);
                if (ve != std::string::npos) {
                    out.emplace_back(body.substr(ns, ne - ns), body.substr(vs, ve - vs));
                    i = ve + 1;
                    continue;
                }
            }
        }
        // no match starting inside this name: the regex retries from the next character
        i = ns + 1;
    }
    return out;
}

}  // namespace detail

/**
 * SystemConfig.readLibrary over one permissions file (SharedLibraryLogic.readLibraries): each
 * <library ...> / <apex-library ...> (SystemConfig :968 reads both alike) with name and file, whose sdk bounds admit
 * this device and whose file exists, becomes an entry; the others are logged.
 */
inline void ReadLibraries(const std::string& xml, int sdkInt, const std::function<bool(const std::string&)>& fileExists,
                          Libraries* out, std::vector<std::string>* log) {
    const std::string s = detail::StripComments(xml);
    size_t pos = 0;
    while ((pos = s.find('<', pos)) != std::string::npos) {
        size_t t = pos + 1;
        if (s.compare(t, 5, "apex-") == 0) t += 5;
        if (s.compare(t, 7, "library") != 0 || (t + 7 < s.size() && detail::IsWordChar(s[t + 7])) || t + 7 >= s.size()) {
            ++pos;
            continue;
        }
        size_t gt = s.find('>', t + 7);
        if (gt == std::string::npos) break;
        std::map<std::string, std::string> a;
        for (auto& kv : detail::Attributes(s.substr(t + 7, gt - (t + 7)))) a[kv.first] = kv.second;
        pos = gt + 1;
        auto name = a.find("name"), file = a.find("file");
        if (name == a.end() || file == a.end()) {
            log->push_back(std::string("<library> without ") + (name == a.end() ? "name" : "file") + ": ignored");
            continue;
        }
        auto min = a.find("min-device-sdk"), max = a.find("max-device-sdk");
        bool allowedMin = min == a.end() || IsAtLeast(min->second, sdkInt);
        bool allowedMax = max == a.end() || IsAtMost(max->second, sdkInt);
        bool exists = fileExists(file->second);
        if (allowedMin && allowedMax && exists) {
            Entry e;
            e.name = name->second;
            e.file = file->second;
            auto dep = a.find("dependency");
            if (dep != a.end()) e.dependencies = JavaSplitColon(dep->second);
            auto since = a.find("on-bootclasspath-since"), before = a.find("on-bootclasspath-before");
            if (since != a.end()) { e.hasSince = true; e.onBootclasspathSince = since->second; }
            if (before != a.end()) { e.hasBefore = true; e.onBootclasspathBefore = before->second; }
            e.canBeSafelyIgnored = (e.hasSince && IsAtLeast(e.onBootclasspathSince, sdkInt))
                    || (e.hasBefore && !IsAtLeast(e.onBootclasspathBefore, sdkInt));
            out->Put(std::move(e));
        } else {
            log->push_back("Ignore shared library " + name->second + ":"
                    + (allowedMin ? "" : " min-device-sdk=" + min->second)
                    + (allowedMax ? "" : " max-device-sdk=" + max->second)
                    + (exists ? "" : " " + file->second + " does not exist"));
        }
    }
}

/** The two requested lists of a package (getUsesLibraries / getUsesOptionalLibraries). */
struct Requested {
    std::vector<std::string> required, optional;

    Requested(const std::vector<std::string>& req, const std::vector<std::string>& opt) {
        for (const auto& s : req) if (!Has(required, s)) required.push_back(s);
        for (const auto& s : opt) if (!Has(required, s) && !Has(optional, s)) optional.push_back(s);
    }
    static bool Has(const std::vector<std::string>& v, const std::string& s) {
        return std::find(v.begin(), v.end(), s) != v.end();
    }
    bool Present(const std::string& lib) const { return Has(required, lib) || Has(optional, lib); }
    void Remove(const std::string& lib) {
        auto r = std::find(required.begin(), required.end(), lib);
        if (r != required.end()) required.erase(r);
        auto o = std::find(optional.begin(), optional.end(), lib);
        if (o != optional.end()) optional.erase(o);
    }
    void PrefixRequired(const std::string& lib) {
        if (!Present(lib)) required.insert(required.begin(), lib);
    }
    void PrefixImplicitDependency(const std::string& existing, const std::string& implicit) {
        if (Present(implicit)) return;
        if (Has(required, existing)) {
            required.insert(required.begin(), implicit);
        } else if (Has(optional, existing)) {
            optional.insert(optional.begin(), implicit);
        }
    }
};

inline bool IsTargetSdkAtMost(int targetSdk, const std::string& onBcpBefore) {
    int v;
    return ParseLevel(onBcpBefore, &v) ? targetSdk < v : targetSdk < 10000;
}

/** PackageBackwardCompatibility.updatePackage: the updaters, in AOSP's order. */
inline void Update(Requested* r, int targetSdk, bool isSystemApp, int sdkInt, const Libraries& libraries) {
    if (r->Present(WEAR_SDK)) r->Remove(WEAR_SDK);
    r->Remove(ANDROID_NET_IPSEC_IKE);
    r->Remove(COM_GOOGLE_ANDROID_MAPS);
    if (targetSdk < kP) r->PrefixRequired(ORG_APACHE_HTTP_LEGACY);
    if (targetSdk <= kP && isSystemApp) {
        r->PrefixRequired(ANDROID_HIDL_BASE);
        r->PrefixRequired(ANDROID_HIDL_MANAGER);
    } else {
        r->Remove(ANDROID_HIDL_BASE);
        r->Remove(ANDROID_HIDL_MANAGER);
    }
    r->PrefixImplicitDependency(ANDROID_TEST_RUNNER, ANDROID_TEST_MOCK);
    if (targetSdk <= kQ) {
        r->PrefixRequired(ANDROID_TEST_BASE);
    } else {
        r->PrefixImplicitDependency(ANDROID_TEST_RUNNER, ANDROID_TEST_BASE);
    }
    for (const Entry& e : libraries.Values()) {
        if (e.hasBefore && IsTargetSdkAtMost(targetSdk, e.onBootclasspathBefore)
                && IsAtLeast(e.onBootclasspathBefore, sdkInt)) {
            r->PrefixRequired(e.name);
        }
        if (e.canBeSafelyIgnored) r->Remove(e.name);
    }
}

/** collectSharedLibraryInfos: the package's libraries, required then optional, and the required ones it lacks. */
struct Resolution {
    std::vector<const Entry*> libraries;
    std::vector<std::string> missingRequired;
};

inline Resolution Resolve(const Requested& r, const Libraries& libraries) {
    Resolution out;
    for (int pass = 0; pass < 2; ++pass) {
        for (const auto& name : pass == 0 ? r.required : r.optional) {
            const Entry* e = libraries.Get(name);
            if (e == nullptr) {
                if (pass == 0) out.missingRequired.push_back(name);
                continue;
            }
            out.libraries.push_back(e);
        }
    }
    return out;
}

/** A builtin library's dependencies that exist (PackageManagerService: attached only when present). */
inline std::vector<const Entry*> PresentDependencies(const Entry& e, const Libraries& libraries) {
    std::vector<const Entry*> out;
    for (const auto& d : e.dependencies) {
        const Entry* de = libraries.Get(d);
        if (de != nullptr) out.push_back(de);
    }
    return out;
}

namespace detail {

/** PrimaryDexUtils.encodeSharedLibraries over the builtin dependency graph; false on a cycle or a bad path. */
inline bool EncodeLibraries(const std::vector<const Entry*>& libs, const Libraries& all, int depth, std::string* out,
                            std::string* why) {
    if (libs.empty()) return true;
    if (depth > 8) {
        *why = "shared library dependencies nest deeper than 8 (a cycle?)";
        return false;
    }
    *out += "{";
    for (size_t i = 0; i < libs.size(); ++i) {
        const std::string& f = libs[i]->file;
        if (f.empty() || f.find_first_of("[]{}#;:~*") != std::string::npos) {
            *why = "library " + libs[i]->name + " path \"" + f + "\" cannot be carried by a class loader context";
            return false;
        }
        if (i > 0) *out += "#";
        *out += "PCL[" + f + "]";
        if (!EncodeLibraries(PresentDependencies(*libs[i], all), all, depth + 1, out, why)) return false;
    }
    *out += "}";
    return true;
}

}  // namespace detail

/** The base APK's class loader context: PCL[] plus the shared libraries (kEmptyClc and `why` when not encodable). */
inline std::string EncodeBaseClc(const Resolution& res, const Libraries& all, std::string* why) {
    std::string out = kEmptyClc;
    if (!detail::EncodeLibraries(res.libraries, all, 0, &out, why)) return kEmptyClc;
    return out;
}

/** One <uses-library> of the manifest, in document order. */
struct UsesLibrary {
    std::string name;
    bool required = true;
};

/**
 * Everything for one package: `xmls` are the permissions files' contents in SystemConfig's order (*.xml by name,
 * platform.xml last); the result is the context to compile with, `log` says what was decided.
 */
inline std::string ClassLoaderContext(const std::vector<std::string>& xmls,
                                      const std::function<bool(const std::string&)>& fileExists,
                                      const std::vector<UsesLibrary>& uses, int targetSdk, bool isSystemApp,
                                      std::vector<std::string>* log) {
    Libraries libs;
    for (const auto& x : xmls) ReadLibraries(x, kDeviceSdk, fileExists, &libs, log);
    std::vector<std::string> req, opt;
    for (const auto& u : uses) (u.required ? req : opt).push_back(u.name);
    Requested r(req, opt);
    Update(&r, targetSdk, isSystemApp, kDeviceSdk, libs);
    Resolution res = Resolve(r, libs);
    for (const auto& m : res.missingRequired) log->push_back("required shared library " + m + " absent: left out");
    std::string why;
    std::string clc = EncodeBaseClc(res, libs, &why);
    if (!why.empty()) log->push_back("class loader context falls back to PCL[]: " + why);
    return clc;
}

// ---- the PCL[] fallback (#121 review) ---------------------------------------
// A dex2oat that EXITS non-zero with the shared-library context is retried once with PCL[]; one killed by a
// signal (-1: lmk on a 2 GB board), a failed fork (-2) or a failed exec (127) is not -- a second compile would
// not help and costs memory.  When only the PCL[] compile succeeded, the context that failed is written to a
// marker in the oat dir; later dexopts of the package then use PCL[] for dexoptanalyzer and dex2oat while the
// computed context is unchanged, so background dexopt does not compile twice on every idle round.  A
// successful compile with the computed context removes the marker.
constexpr const char* kClcFallbackMarker = "clc-fallback";
constexpr int kExecFailed = 127;

inline bool ShouldRetryWithEmptyClc(int dex2oatCode, const std::string& usedClc) {
    return dex2oatCode > 0 && dex2oatCode != kExecFailed && usedClc != kEmptyClc;
}

/** The context to use: PCL[] when the marker records that this very context failed before. */
inline std::string EffectiveClc(const std::string& computed, const std::string& marker) {
    return (computed != kEmptyClc && !marker.empty() && marker == computed) ? std::string(kEmptyClc) : computed;
}

enum class MarkerAction { KEEP, WRITE, REMOVE };

/** After a committed compile: what to do with the marker (`used`: the context the artifacts were compiled for). */
inline MarkerAction AfterCommit(const std::string& computed, const std::string& used) {
    if (used == computed) return MarkerAction::REMOVE;   // the computed context compiled: no fallback (any more)
    return MarkerAction::WRITE;                          // only PCL[] compiled: remember the failing context
}

}  // namespace shlib
}  // namespace oh_adapter

#endif  // OH_ADAPTER_SHARED_LIBRARY_CLC_H
