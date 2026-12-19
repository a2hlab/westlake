#!/usr/bin/env python3
"""Host test of T65: a manifest string that is not valid UTF-8 makes the installer refuse the APK with a named error
(MANIFEST_STRING_NOT_UTF8, rc -7) instead of ending the process in nlohmann::json::dump(), and nothing else changes.
No device, no OH build.  The real C entry oh_adapter_install_apk_with_manifest, the AXML and manifest parsers and
apk_manifest_jni.cpp are compiled from src/ with the host C++ compiler (CXX, default c++) against nlohmann/json and
small log / minizip / JNI stand-ins; main's versions (MAIN) are compiled the same way from git for the comparison.

Programs and what they cover:
- utf8 (json_utf8.h under UBSan, -fexceptions): Utf8WellFormed() and JsonFindInvalidUtf8() accept exactly what
  dump() accepts -- every string of 0..3 bytes, 4- and 5-byte strings over the boundary bytes, random strings --
  as a value, nested in arrays and objects, and as an object key; the reported path names the bad string;
- entry (the real C entry, built with exceptions like libapk_installer; main's beside it):
  - a lone UTF-16 surrogate (high, low) or raw invalid UTF-8 pool bytes in a base APK's manifest: rc -7,
    MANIFEST_STRING_NOT_UTF8 logged with the JSON path, the process alive; main's entry dies (SIGABRT) on the same file;
  - the same in a split member (the second dump site);
  - valid surrogate pairs, CJK and 4-byte UTF-8 pool strings: rc 0, the string in the JSON, output identical to main;
  - the corpus (APK_SET_CORPUS: every member manifest of the 130 op6 trial packages, index.tsv + SHA256SUMS):
    every member (each checked against SHA256SUMS) gives JSON, and main's JSON byte for byte;
- jni (apk_manifest_jni.cpp built -fno-exceptions like the bridge, against a fake JNIEnv; main's beside it):
  a lone surrogate in a value or in an activity <meta-data> name (an object key): "" returned (the entry's failure
  answer), logged, the process alive; valid manifests and the corpus give main's JSON byte for byte (the corpus JNI case: up to the three keys
  sharedUserId, largeHeap, classLoaderName, which the manifest attribute-id fixes now fill; jni_same / ALLOWANCE case).
  The archived main parser recognizes all three permission tags directly under the manifest so usesPermissions compares exactly;
- source: libbms turns every non-zero rc of the entry into an install failure before anything is written (the call
  site, from the call to the refusal, line for line).

--selftest-mutations: the unmutated sources must pass every case first, then each MUTATIONS entry (pattern exactly
once) is applied to a copy and is KILLED only when its named case fails while the harness itself worked (every
program compiled and ran each case: see ran()).
Without APK_SET_CORPUS the corpus part, and without a JDK jni.h the jni part, is not run and says so on a SKIP line
(tool/tests/hostreq.py: rc 0 with SKIP lines is a skip, not a pass).
Run: APK_SET_CORPUS=<dir> python3 tool/tests/host_apk_json_utf8_test.py [--selftest-mutations]
"""
import os
import hashlib
import json
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from host_axml_parser_bounds_test import apply_manifest_permission_rule_to_reference

ROOT = Path(__file__).resolve().parents[2]
MAIN = "9fd509a0df2de3e673058b21c2ee426abc86e7cb"   # the base: main before T65
PATCH = "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch"
JNI = "src/framework/app-bridge/package-manager/jni"
JSON_INC = "src/framework/oh-kit/mmi/pristine/third_party/json/single_include"
CXX = os.environ.get("CXX", "c++")
SAN = ["-fsanitize=undefined", "-fno-sanitize-recover=all"]
CORPUS = os.environ.get("APK_SET_CORPUS", "")
# the corpus this test was written against (apkset-corpus/SHA256SUMS of the GMS evidence: 788 member manifests)
CORPUS_SUMS = "d5f8cf9d1b837090f72f668897f5afcd56e7e744a12909a0c6faf02fd5e5b7cc"

LOG_STUB = r'''#pragma once
#include <cstdarg>
#include <cstdio>
#include <string>
#define OH_ADAPTER_DOMAIN_NATIVE 0
inline void host_log(const char *lvl, const char *fmt, ...) {
    std::string f(fmt);
    for (size_t p; (p = f.find("{public}")) != std::string::npos;) f.erase(p, 8);
    for (size_t p; (p = f.find("{private}")) != std::string::npos;) f.erase(p, 9);
    va_list ap; va_start(ap, fmt); std::fprintf(stderr, "[%s] ", lvl); std::vfprintf(stderr, f.c_str(), ap);
    std::fprintf(stderr, "\n"); va_end(ap);
}
#define LOGD(...) host_log("D", __VA_ARGS__)
#define LOGI(...) host_log("I", __VA_ARGS__)
#define LOGW(...) host_log("W", __VA_ARGS__)
#define LOGE(...) host_log("E", __VA_ARGS__)
'''
UNZIP_STUB = r'''#pragma once
typedef void *unzFile;
#define UNZ_OK 0
typedef struct { unsigned long uncompressed_size; } unz_file_info;
inline unzFile unzOpen(const char *) { return nullptr; }
inline int unzLocateFile(unzFile, const char *, int) { return -1; }
inline int unzGetCurrentFileInfo(unzFile, unz_file_info *, char *, unsigned long, void *, unsigned long, char *, unsigned long) { return -1; }
inline int unzOpenCurrentFile(unzFile) { return -1; }
inline int unzReadCurrentFile(unzFile, void *, unsigned) { return -1; }
inline int unzCloseCurrentFile(unzFile) { return 0; }
inline int unzClose(unzFile) { return 0; }
'''
PARAM_STUB = r'''#pragma once
#include <string>
namespace OHOS { namespace system {
inline std::string GetParameter(const std::string &, const std::string &def) { return def; }
} }
'''
# apk_manifest_jni.cpp finds the APK with stat() on device paths; on the host every path "exists" and the parser
# stand-in reads the current fixture instead
STAT_STUB = r'''#pragma once
#include <sys/stat.h>
inline int host_stat(const char *, struct stat *st) { st->st_mode = S_IFREG; return 0; }
#define stat(p, s) host_stat(p, s)
'''

# host stand-ins for what the C entry and the JNI entry call besides the parsers
STUBS = r'''#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#define private public
#include "apk_manifest_parser.h"
#undef private
#include "apk_installer.h"
#include "permission_mapper.h"
#if __has_include("apk_xuser_grant.h")
#include "apk_xuser_grant.h"
oh_adapter::ApkXuserDecision oh_adapter::CheckApkXuserGrant(
    const std::string&, const std::string&, const std::string&, const std::vector<std::string>&) { return {}; }
#endif
const char *g_fixture = nullptr;   // set by the JNI driver; the C entry's "APK" is its path argument
namespace oh_adapter {
// the "APK" is the AndroidManifest.xml itself; the real AXML parser reads it (the zip half is not under test)
bool ApkManifestParser::Parse(const std::string &apkPath, ManifestData &out) {
    std::ifstream f(g_fixture ? std::string(g_fixture) : apkPath, std::ios::binary);
    std::vector<uint8_t> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return !d.empty() && ParseAXML(d.data(), d.size(), out);
}
ApkInstaller::InstallResult ApkInstaller::DeployApk(const std::string &, const std::string &, int32_t, int32_t) { return {}; }
ApkInstaller::NativeAbiScan ApkInstaller::ScanNativeAbis(const std::string &, std::string &p, std::vector<std::string> &a) {
    p.clear(); a.clear(); return NativeAbiScan::NO_NATIVE_LIBRARIES;
}
const std::vector<std::string> &ApkInstaller::GetSupportedAbis() { static const std::vector<std::string> v{"arm64-v8a"}; return v; }
const char *ApkInstaller::GetRuntimeIsa() { return "arm64"; }
bool ApkInstaller::ExtractAndPackResourceHap(const std::string &, const std::string &) { return false; }
void ApkInstaller::BuildSplashPlan(const std::string &, const ApkManifestParser::ManifestData &, SplashPlan &) {}
bool ApkInstaller::ExtractNativeLibs(const std::string &, const std::string &, const std::string &) { return false; }
bool ApkInstaller::DexOptDeployedApk(const std::string &, const std::string &, const std::string &, const std::string &, int32_t) { return false; }
std::vector<MappedPermission> PermissionMapper::MapDeclared(const std::vector<std::string> &, MapDeclaredStats *) { return {}; }
}  // namespace oh_adapter
'''

# entry FILE...: one line per file "RC <rc> <json>" on stdout, flushed (a death leaves the earlier lines)
ENTRY_MAIN = r'''#include <cstdio>
#include <vector>
extern "C" int oh_adapter_install_apk_with_manifest(const char *apkPath, int userId, char *outJsonBuf, int outJsonBufSize);
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        std::fprintf(stderr, "--- %s\n", argv[i]);
        std::vector<char> buf(1 << 16, 0);
        int r = oh_adapter_install_apk_with_manifest(argv[i], 100, buf.data(), static_cast<int>(buf.size()));
        if (r > 0) { buf.assign(r, 0); r = oh_adapter_install_apk_with_manifest(argv[i], 100, buf.data(), static_cast<int>(buf.size())); }
        std::printf("RC %d %s\n", r, r == 0 ? buf.data() : "");
        std::fflush(stdout);
    }
    std::printf("END\n");
    return 0;
}
'''

# jni FILE...: the real JNI entry over each fixture through a fake JNIEnv; "OUT <answer>" per file, flushed
JNI_MAIN = r'''#include <jni.h>
#include <cstdio>
#include <cstring>
#include <string>
extern const char *g_fixture;
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeParseApkManifestJson(JNIEnv *, jclass, jstring);
struct Fake { std::string text; };
static Fake g_pkg{"com.t"}, g_out;
static const char *JNICALL fGet(JNIEnv *, jstring s, jboolean *) { return reinterpret_cast<Fake *>(s)->text.c_str(); }
static void JNICALL fRel(JNIEnv *, jstring, const char *) {}
static jstring JNICALL fNew(JNIEnv *, const char *c) { g_out.text = c ? c : "(null)"; return reinterpret_cast<jstring>(&g_out); }
static jboolean JNICALL fExc(JNIEnv *) { return JNI_FALSE; }
int main(int argc, char **argv) {
    static JNINativeInterface_ tbl;
    std::memset(&tbl, 0, sizeof tbl);
    tbl.GetStringUTFChars = fGet; tbl.ReleaseStringUTFChars = fRel; tbl.NewStringUTF = fNew; tbl.ExceptionCheck = fExc;
    JNIEnv_ envs; envs.functions = &tbl;
    for (int i = 1; i < argc; i++) {
        std::fprintf(stderr, "--- %s\n", argv[i]);
        g_fixture = argv[i];
        g_out.text = "(no answer)";
        jstring r = Java_adapter_packagemanager_PackageManagerAdapter_nativeParseApkManifestJson(
            &envs, nullptr, reinterpret_cast<jstring>(&g_pkg));
        std::printf("OUT %s\n", r ? reinterpret_cast<Fake *>(r)->text.c_str() : "(nullptr)");
        std::fflush(stdout);
    }
    std::printf("END\n");
    return 0;
}
'''

# utf8: json_utf8.h against dump() itself
UTF8_MAIN = r'''#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include "nlohmann/json.hpp"
#include "json_utf8.h"
using nlohmann::json;
static int n = 0, fails = 0;
static void check(bool ok, const char *what) { n++; if (!ok) fails++; std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what); }
// the oracle: does dump() (strict, the installer's call) accept it?
static bool strict(const json &j) {
    try { (void)j.dump(); return true; } catch (const json::type_error &e) { return e.id == 316 ? false : (std::abort(), false); }
}
// the same answer without an exception per string (millions of them): dump() rejects exactly where its decoder
// rejects, and there "ignore" drops the bytes while "replace" writes U+FFFD, so the two differ; checked against
// strict() on every string that also gets the shape checks
static bool fast(const std::string &s) {
    const json j(s);
    return j.dump(-1, ' ', false, json::error_handler_t::ignore) == j.dump(-1, ' ', false, json::error_handler_t::replace);
}
static std::string hex(const std::string &s) {
    std::string h; char b[4];
    for (unsigned char c : s) { std::snprintf(b, sizeof b, "%02x", c); h += b; }
    return h;
}
// the three shapes a string takes in the installer's JSON: a value, nested in an array in an object, an object key
static long mism[4] = {0, 0, 0, 0}, tried = 0;
static void one(const std::string &s, bool shapes) {
    tried++;
    const bool ok = shapes ? strict(json(s)) : fast(s);
    if (oh_adapter::Utf8WellFormed(s) != ok) { if (mism[0]++ < 5) std::printf("MISMATCH value %s dump=%d\n", hex(s).c_str(), ok); }
    if (!shapes) return;
    if (fast(s) != ok) { if (mism[3]++ < 5) std::printf("MISMATCH oracle %s\n", hex(s).c_str()); }
    std::string p;
    json nested = {{"a", 1}, {"b", json::array({"x", s})}};
    if (oh_adapter::JsonFindInvalidUtf8(nested, p) == strict(nested) || (!ok && p != "/b/1")) {
        if (mism[1]++ < 5) std::printf("MISMATCH nested %s path=%s\n", hex(s).c_str(), p.c_str());
    }
    json keyed = json::object();
    keyed["m"] = json::object();
    keyed["m"][s] = "v";
    p.clear();
    if (oh_adapter::JsonFindInvalidUtf8(keyed, p) == strict(keyed) || (!ok && p != "/m/<key>")) {
        if (mism[2]++ < 5) std::printf("MISMATCH key %s path=%s\n", hex(s).c_str(), p.c_str());
    }
}
int main() {
    // every string of 0..3 bytes (all shapes up to 2 bytes and on every 61st 3-byte string)
    one("", true);
    long k3 = 0;
    for (int a = 0; a < 256; a++) {
        one(std::string(1, char(a)), true);
        for (int b = 0; b < 256; b++) {
            one(std::string{char(a), char(b)}, true);
            for (int c = 0; c < 256; c++) one(std::string{char(a), char(b), char(c)}, ++k3 % 61 == 0);
        }
    }
    // 4 bytes: every lead byte over the bytes where the UTF-8 ranges turn; 5 bytes: the same from the leads >= 0xC0
    const unsigned char edge[] = {0x00, 0x41, 0x7f, 0x80, 0x8f, 0x90, 0x9f, 0xa0, 0xbf, 0xc0, 0xc2, 0xe0, 0xed, 0xf0, 0xf4, 0xff};
    long k4 = 0;
    for (int a = 0; a < 256; a++)
        for (unsigned char b : edge) for (unsigned char c : edge) for (unsigned char d : edge) {
            one(std::string{char(a), char(b), char(c), char(d)}, ++k4 % 7 == 0);
            if (a >= 0xC0) for (unsigned char e : edge) one(std::string{char(a), char(b), char(c), char(d), char(e)}, false);
        }
    std::mt19937 rng(65);
    for (int k = 0; k < 200000; k++) {
        std::string s(1 + rng() % 12, '\0');
        for (auto &ch : s) ch = char(rng() % 4 ? 0x80 + rng() % 0x80 : rng() % 0x100);
        one(s, true);
    }
    std::printf("tried %ld strings\n", tried);
    check(mism[3] == 0, "UTF8 the ignore/replace comparison answers as the throwing dump() does");
    check(mism[0] == 0, "UTF8 Utf8WellFormed accepts exactly what dump() accepts");
    check(mism[1] == 0, "UTF8 JsonFindInvalidUtf8 agrees with dump() on a nested value and names its path");
    check(mism[2] == 0, "UTF8 JsonFindInvalidUtf8 agrees with dump() on an object key and names its path");
    {   // keys on the path as JSON Pointer tokens (RFC 6901), a NUL / control byte spelled out
        std::string p1, p2;
        json a = {{"m", {{"a/b~c", "\xff"}}}};
        json b = json::object();
        b["m"][std::string("k\0x", 3)] = "\xff";
        const bool f1 = oh_adapter::JsonFindInvalidUtf8(a, p1), f2 = oh_adapter::JsonFindInvalidUtf8(b, p2);
        if (!(f1 && p1 == "/m/a~1b~0c" && f2 && p2 == "/m/k\\u0000x" && p2.size() == std::strlen(p2.c_str())))
            std::printf("MISMATCH pointer %s | %s\n", p1.c_str(), p2.c_str());
        check(f1 && p1 == "/m/a~1b~0c" && f2 && p2 == "/m/k\\u0000x" && p2.size() == std::strlen(p2.c_str()),
              "UTF8 the path escapes its keys as JSON Pointer tokens, a NUL spelled out (one printable C string)");
    }
    std::printf("RESULT %d/%d PASS\n", n - fails, n);
    return fails ? 1 : 0;
}
'''

ANDROID = "http://schemas.android.com/apk/res/android"
RES = {"name": 0x01010003, "label": 0x01010001, "value": 0x01010024, "versionCode": 0x0101021B,
       "versionName": 0x0101021C}


def axml(path, package, split, children, mattrs_extra=(), utf8=False):
    """Binary AndroidManifest.xml: <manifest package [split] versionCode ...extra> with `children`, a list of
    (element, [(attr, str|int, value)], [grandchildren]) -- a synthetic TEST artifact, not an app (after
    host_apk_set_test.py's generator).  A RES attribute is android-namespaced and resource-mapped; "plain:<name>" has
    no namespace.  The string pool is UTF-16 (a lone surrogate is written as is) or, with utf8, UTF-8 (a str's
    "\\udcXX" escapes become the raw byte XX)."""
    strings, ids = [], {}

    def s(x, key=None):
        k = key or x
        if k not in ids:
            ids[k] = len(strings)
            strings.append(x)
        return ids[k]
    for n in RES:
        s(n)
    for x in ("android", ANDROID, "manifest", package) + ((split,) if split else ()):
        s(x)

    def walk(attrs):
        for a, kind, v in attrs:
            s(a[6:] if a.startswith("plain:") else a, a)
            if kind == "str":
                s(v)

    def walk_children(ch):
        for el, attrs, sub in ch:
            s(el)
            walk(attrs)
            walk_children(sub)
    mattrs = [("versionCode", "int", "7"), ("plain:package", "str", package)] + \
        ([("plain:split", "str", split)] if split else []) + list(mattrs_extra)
    walk(mattrs)
    walk_children(children)
    if utf8:
        enc = [x.encode("utf-8", "surrogateescape") for x in strings]
        assert all(len(e) < 0x80 for e in enc)
        ent = [bytes([len(x.encode("utf-16le", "surrogatepass")) // 2, len(e)]) + e + b"\0" for x, e in zip(strings, enc)]
    else:
        # the length is in UTF-16 units: a character above U+FFFF counts two
        enc = [x.encode("utf-16le", "surrogatepass") for x in strings]
        ent = [struct.pack("<H", len(e) // 2) + e + b"\0\0" for e in enc]
    data = b"".join(ent)
    offs, o = [], 0
    for e in ent:
        offs.append(o)
        o += len(e)
    data += b"\0" * ((4 - len(data) % 4) % 4)
    start = 28 + 4 * len(strings)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, start + len(data), len(strings), 0, 0x100 if utf8 else 0, start, 0) + \
        b"".join(struct.pack("<I", x) for x in offs) + data
    rmap = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(RES)) + b"".join(struct.pack("<I", RES[n]) for n in RES)

    def node(t, body):
        return struct.pack("<HHIII", t, 16, 16 + len(body), 1, 0xFFFFFFFF) + body

    def start_el(name, attrs):
        a = b""
        for an, kind, v in attrs:
            ns, nm = (ids[ANDROID] if an in RES else 0xFFFFFFFF), ids[an]
            if kind == "int":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x10, int(v))
            else:
                a += struct.pack("<IIIHBBI", ns, nm, ids[v], 8, 0, 0x03, ids[v])
        return node(0x0102, struct.pack("<IIHHHHHH", 0xFFFFFFFF, ids[name], 20, 20, len(attrs), 0, 0, 0) + a)

    def end_el(name):
        return node(0x0103, struct.pack("<II", 0xFFFFFFFF, ids[name]))

    def emit(ch):
        b = b""
        for el, attrs, sub in ch:
            b += start_el(el, attrs) + emit(sub) + end_el(el)
        return b
    ns = struct.pack("<II", ids["android"], ids[ANDROID])
    body = pool + rmap + node(0x0100, ns) + start_el("manifest", mattrs) + emit(children) + end_el("manifest") + node(0x0101, ns)
    Path(path).write_bytes(struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body)


def act(name, label=None, meta=()):
    attrs = [("name", "str", name)] + ([("label", "str", label)] if label else [])
    return ("application", [], [("activity", attrs, [("meta-data", [("name", "str", k), ("value", "str", v)], []) for k, v in meta])])


PKG = "com.t"
VN = lambda v: [("versionName", "str", v)]   # noqa: E731
# (case, split, extra manifest attrs, children, utf8 pool, expected: ("REFUSE", path prefix) | ("ACCEPT", text in JSON))
ENTRY_CASES = [
    ("ENTRY base: lone high surrogate in versionName refused", None, VN("1.\ud800x"), [act(".A")], False, ("REFUSE", "/versionName")),
    ("ENTRY base: lone low surrogate in an activity name refused", None, VN("1"), [act(".\udc01B")], False, ("REFUSE", "/abilities/0/")),
    ("ENTRY base: high surrogate at the end of a label refused", None, VN("1"), [act(".A", "L\udbff")], False, ("REFUSE", "/abilities/0/")),
    ("ENTRY base: raw 0xFF in a UTF-8 pool refused", None, VN("1.\udcff"), [act(".A")], True, ("REFUSE", "/versionName")),
    ("ENTRY base: a surrogate's bytes (ED A0 80) in a UTF-8 pool refused", None, VN("1.\udced\udca0\udc80"), [act(".A")], True,
     ("REFUSE", "/versionName")),
    ("ENTRY split member: lone surrogate in versionName refused", "config.xx", VN("1.\udc00"), [act(".A")], False,
     ("REFUSE", "/versionName")),
    ("ENTRY base: surrogate pair and CJK accepted as before", None, VN("1.\U0001F600中"), [act(".A", "中\U0001F600")], False,
     ("ACCEPT", "1.\U0001F600中")),
    ("ENTRY base: 4-byte UTF-8 pool string accepted as before", None, VN("2.\U0001F600"), [act(".A")], True, ("ACCEPT", "2.\U0001F600")),
    ("ENTRY split member: CJK accepted as before", "config.zh", VN("中"), [act(".A")], False, ("ACCEPT", "中")),
]
# (case, extra manifest attrs, children, expected "" or text in the JSON)
JNI_CASES = [
    ("JNI lone surrogate in versionName answers \"\"", VN("1.\ud800"), [act(".A")], ""),
    ("JNI lone surrogate in an activity <meta-data> name (a JSON key) answers \"\"", VN("1"), [act(".A", meta=[("k\udc00", "v")])], ""),
    ("JNI valid manifest with a surrogate pair answered as before", VN("1.\U0001F600"), [act(".A", meta=[("k", "中")])], "1.\U0001F600"),
]


# The production parser retries buffer sizing once, then refuses every nonzero
# result. Audit both the helper and the installer's early-return edge.
LIBBMS_PARSE_MEMBERS = """static bool AdapterParseMembers(const std::vector<std::string> &paths, int32_t user,
AdapterParseApkFn parse, std::vector<AdapterApkMember> &members)
{
std::vector<char> buffer(65536, 0);
for (const auto &path : paths) {
int rc = parse(path.c_str(), user, buffer.data(), static_cast<int>(buffer.size()));
if (rc > 0) {
buffer.assign(static_cast<size_t>(rc), 0);
rc = parse(path.c_str(), user, buffer.data(), static_cast<int>(buffer.size()));
}
if (rc != 0) {
return false;
}
auto manifest = nlohmann::json::parse(buffer.data(), nullptr, false);
if (!manifest.is_object()) {
return false;
}
members.emplace_back(path, std::move(manifest));
}
return true;
}""".splitlines()
LIBBMS_ADMISSION = [
    "if (!AdapterParseMembers(bundlePaths, installParam.userId, fn, adapterMembers)) {",
    "return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;",
    "}",
]


WRITE_RE = re.compile(r"\b(installd|adapterInstalld)->\w+\(|InstalldClient::GetInstance\(\)->\w+\(|"
                      r"\bdataMgr->(Update|Add|Remove|Delete|Save|Set)\w*\(|AccessTokenKit::(AllocHapToken|UpdateHapToken|DeleteToken)\(")


def ran(res, name, p, tag):
    """RAN <case>: the program under test ran the case -- it answered (a tag line, then END, exit 0) or died by
    SIGABRT after starting it -- rather than failing to start (exit 127, a missing library, ...).  A mutant counts
    as killed only when every RAN entry holds."""
    out = p.stdout.decode("utf-8", "replace")
    res["RAN " + name] = (p.returncode == 0 and out.startswith(tag + " ") and "\nEND\n" in out) or \
        (p.returncode == -signal.SIGABRT and "--- " in p.stderr.decode("utf-8", "replace"))


def harness_ok(res):
    """No compile, build or RAN entry failed: a failing case then means the code under test, not the harness."""
    return all(v for k, v in res.items() if k.startswith(("RAN ", "compile ")) or k.endswith(" built"))


def died(p):
    """main's program ended by std::terminate / abort (SIGABRT) before its END line -- not any other failure."""
    return p.returncode == -signal.SIGABRT and b"\nEND\n" not in b"\n" + p.stdout


def collect(res, name, r, expected):
    """utf8's PASS/FAIL lines, fail closed: no RESULT line, a count other than expected, or a non-zero exit its FAIL
    lines do not explain each fail."""
    got = [l for l in r.stdout.splitlines() if l.startswith(("PASS  ", "FAIL  "))]
    for l in got:
        res[l[6:]] = l.startswith("PASS")
    for l in r.stdout.splitlines():
        if l.startswith("MISMATCH "):
            print(l)
    m = re.search(r"^RESULT (\d+)/(\d+) PASS$", r.stdout, re.M)
    # RAN: the program ran to its RESULT line and reported every case -- a FAIL line followed by a crash is a broken
    # run, not a failing case, so a mutant is not killed by it (harness_ok)
    complete = bool(m) and int(m.group(2)) == len(got) == expected
    res["RAN %s program completed with its RESULT line and every case" % name] = complete
    if not complete:
        print(r.stdout[-1500:], r.stderr[-1500:])
    elif r.returncode != 0 and all(l.startswith("PASS") for l in got):
        res["%s exit status (rc %d)" % (name, r.returncode)] = False


# The corpus JNI case compares apk_manifest_jni.cpp's JSON with main's, member by member.  The attribute-id fixes
# (apk_manifest_parser.cpp) make exactly three top-level keys of that JSON carry the manifest's values where main always
# had "" / false: sharedUserId, largeHeap, classLoaderName.  (The <data> scheme/host/path specs the same fixes fill in
# are not part of the JNI JSON; the entry case, whose JSON has no such key, still compares byte for byte.)
ALLOWED_JNI_FIELDS = ("sharedUserId", "largeHeap", "classLoaderName")
ALLOWED_JNI_TYPES = {"sharedUserId": str, "largeHeap": bool, "classLoaderName": str}


class Obj(list):
    """A JSON object parsed as its ordered (key, value) pairs; a distinct type, so `{}` is not `[]` for strict_eq."""


def strict_eq(a, b):
    """== that tells 1 from True from 1.0 and an object from an array (Python's == does not), recursively through the
    parsed objects (Obj) / arrays / pairs."""
    if type(a) is not type(b):
        return False
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b))
    return a == b


def jni_same(h, m):
    """h, m: the head's and main's `OUT {json}` line of one member (None after a death).  True when they are byte-identical,
    or when both are objects whose ordered top-level key/value pairs are equal once the ALLOWED_JNI_FIELDS pairs are left
    out, the allowed keys sit in the same places and keep their type (string / bool / string).  Any other difference
    (another key, value, order, a nested change, an extra key, text around the object) is False."""
    if h is None or m is None:
        return False
    if h == m:
        return True
    if not (h.startswith("OUT {") and m.startswith("OUT {") and h == h.strip() and m == m.strip()):
        return False
    try:
        ph = json.loads(h[4:], object_pairs_hook=Obj)
        pm = json.loads(m[4:], object_pairs_hook=Obj)
    except ValueError:
        return False
    if not (isinstance(ph, Obj) and isinstance(pm, Obj)):
        return False
    if [k for k, _ in ph if k in ALLOWED_JNI_FIELDS] != [k for k, _ in pm if k in ALLOWED_JNI_FIELDS]:
        return False
    for k, v in ph + pm:
        if k in ALLOWED_JNI_TYPES and not isinstance(v, ALLOWED_JNI_TYPES[k]):
            return False
    return strict_eq([kv for kv in ph if kv[0] not in ALLOWED_JNI_FIELDS], [kv for kv in pm if kv[0] not in ALLOWED_JNI_FIELDS])


def entry_same(head, base):
    """Compare existing values while allowing feature and caller-restriction metadata."""
    if head is None or base is None:
        return False
    if head == base:
        return True
    if not (head.startswith("RC 0 {") and base.startswith("RC 0 {")):
        return False
    try:
        actual = json.loads(head[5:], object_pairs_hook=Obj)
        reference = json.loads(base[5:], object_pairs_hook=Obj)
    except ValueError:
        return False
    facts = dict(reference)
    if facts.get("splitName"):
        allow = (
            facts.get("isFeatureSplit") is True and not facts.get("configForSplit", "")
            and "abilities" not in facts and type(dict(actual).get("abilities")) is list
        )
        return bool(allow) and strict_eq(Obj(pair for pair in actual if pair[0] != "abilities"), reference)

    def without_alias_target(ability):
        if type(ability) is not Obj:
            return ability
        targets = [value for key, value in ability if key == "targetActivity"]
        if len(targets) == 1 and type(targets[0]) is str and targets[0]:
            ability = Obj(pair for pair in ability if pair[0] != "targetActivity")
        permissions = [value for key, value in ability if key == "callerPermissionRequired"]
        if len(permissions) == 1 and type(permissions[0]) is bool:
            ability = Obj(pair for pair in ability if pair[0] != "callerPermissionRequired")
        return ability

    return strict_eq(Obj(
        (key, [without_alias_target(ability) for ability in value])
        if key == "abilities" and type(value) is list else (key, value)
        for key, value in actual if not (key in ("applicationPermissionRequired", "splitRequired", "filteredComponentMissingExported")
                                       and value is True)
    ), reference)


def allowance_ok():
    """The allowance names exactly the three fields and is not blanket (no corpus needed)."""
    def line(**kw):
        d = [("bundleName", "a"), ("classLoaderName", ""), ("largeHeap", False), ("sharedUserId", ""),
             ("versionName", "1"), ("abilities", [[("name", ".M")]])]
        out = [(k, kw.get(k, v)) for k, v in d]
        return "OUT " + "{" + ",".join("%s:%s" % (json.dumps(k), json.dumps(v if not isinstance(v, list) else [dict(x) for x in v]))
                                       for k, v in out) + "}"
    main_ = line()
    return (set(ALLOWED_JNI_FIELDS) == {"sharedUserId", "largeHeap", "classLoaderName"}
            and jni_same(line(), main_)
            and jni_same(line(sharedUserId="com.x", largeHeap=True, classLoaderName="dalvik.system.PathClassLoader"), main_)
            and not jni_same(line(versionName="2"), main_)                                   # another field
            and not jni_same(line(bundleName="b", sharedUserId="com.x"), main_)              # allowed + another
            and not jni_same(line(abilities=[[("name", ".N")]]), main_)                      # a nested change
            and not jni_same(line(largeHeap="yes"), main_)                                   # an allowed key, wrong type
            and not jni_same(line(versionName=1), line(versionName=True))                    # 1 vs true is not "equal"
            and not jni_same(line(versionName=1), line(versionName=1.0))                     # nor 1 vs 1.0
            and not jni_same(line(abilities=[[("name", 1)]]), line(abilities=[[("name", True)]]))   # nor nested
            and not jni_same(line(versionName={}), line(versionName=[]))                     # {} vs []
            and not jni_same(line(abilities=[[("name", {})]]), line(abilities=[[("name", [])]]))    # nor nested
            and not jni_same(line(versionName={"a": 1}), line(versionName={"a": 1}).replace('{"a": 1}', '[["a", 1]]'))   # {"a":1} vs [["a",1]]
            and jni_same(line(versionName=1, largeHeap=True), line(versionName=1))           # same type, allowed key differs
            and not jni_same(line()[:-1] + ',"extra":1}', main_)                             # an extra key
            and not jni_same(line() + " ", main_) and not jni_same(None, main_)
            and entry_same("RC 0 " + line(abilities=[[("name", ".M"), ("targetActivity", ".T")]])[4:],
                           "RC 0 " + main_[4:])
            and not entry_same("RC 0 " + line(abilities=[[("name", ".N"), ("targetActivity", ".T")]])[4:],
                               "RC 0 " + main_[4:])
            and not entry_same("RC 0 " + line(abilities=[[("name", ".M"), ("targetActivity", True)]])[4:],
                               "RC 0 " + main_[4:]))


def lines(r, tag, n):
    """The per-file answers of an entry / jni run: None for each file after a death (the run stops there)."""
    out = [l for l in r.stdout.split("\n") if l.startswith(tag + " ")]
    ended = "END" in r.stdout.split("\n")
    return out + [None] * (n - len(out)), ended and len(out) == n and r.returncode == 0


def git_show(rev, path):
    r = subprocess.run(["git", "-C", str(ROOT), "show", "%s:%s" % (rev, path)], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def compile_(res, label, cmd):
    c = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if c.returncode != 0:
        print(c.stderr[-3000:])
        res["compile %s" % label] = False
        return False
    return True


def jdk_include():
    plat = ('darwin-arm64' if platform.machine() == 'arm64' else 'darwin-x86') if sys.platform == 'darwin' else 'linux-x86'
    for p in (os.environ.get('JAVA_HOME'), str(Path.home() / 'aosp/prebuilts/jdk/jdk21' / plat),
              str(Path.home() / 'aosp/prebuilts/jdk/jdk21' / plat), '~/aosp/prebuilts/jdk/jdk21/' + plat):
        if p and (Path(p) / 'include/jni.h').exists():
            return Path(p) / 'include'
    return None


def corpus_files(corpus):
    """The corpus member manifests, only when SHA256SUMS is the pinned one (CORPUS_SUMS), index.tsv lists every
    manifest it covers exactly once, and every file matches it (index.tsv included); otherwise []."""
    if not corpus:
        return []
    c = Path(corpus)
    try:
        raw = (c / "SHA256SUMS").read_bytes()
        if hashlib.sha256(raw).hexdigest() != CORPUS_SUMS:
            print("CORPUS SHA256SUMS is not the pinned %s" % CORPUS_SUMS[:12])
            return []
        sums = {l[66:].lstrip("./"): l[:64] for l in raw.decode().splitlines() if len(l) > 66}
        rows = [l.split("\t") for l in (c / "index.tsv").read_text().splitlines()[1:]]
        files = [r[2] for r in rows]
        if len(set(files)) != len(files) or any(len(r) != 3 for r in rows) or \
                set(files) != {f for f in sums if f.endswith(".axml")}:
            print("CORPUS index.tsv does not list each manifest of SHA256SUMS exactly once")
            return []
        for f in ["index.tsv"] + files:
            if sums.get(f) != hashlib.sha256((c / f).read_bytes()).hexdigest():
                print("CORPUS %s does not match SHA256SUMS" % f)
                return []
    except (OSError, IndexError):
        return []
    return [str(c / f) for f in files]


BMS_CLIENT_STUB = r'''#pragma once
#include <cstdint>
#include <cstdlib>
#include <string>

namespace oh_adapter {
class OHBundleMgrClient {
public:
    static OHBundleMgrClient& getInstance() {
        static OHBundleMgrClient client;
        return client;
    }
    std::string getApplicationInfo(const std::string& packageName, int32_t flags) {
        if (packageName != "com.t" || flags != 0x80) {
            std::abort();
        }
        return R"({"applicationInfo":{"bundleName":"com.t","bundleType":10,"codePath":"/data/app/el1/bundle/public/com.t/apk-1/android"}})";
    }
    int32_t getUidByBundleName(const std::string&) { std::abort(); }
    std::string getGmsPackagesForUid(int32_t) { std::abort(); }
};
}
'''


def write_stubs(td):
    stubs = td / "stubs"
    (stubs / "hilog").mkdir(parents=True)
    (stubs / "oh_adapter_log.h").write_text(LOG_STUB)
    (stubs / "hilog/log.h").write_text("#pragma once\n")
    (stubs / "unzip.h").write_text(UNZIP_STUB)
    (stubs / "parameters.h").write_text(PARAM_STUB)
    (stubs / "oh_bundle_mgr_client.h").write_text(BMS_CLIENT_STUB)
    (stubs / "stat_stub.h").write_text(STAT_STUB)
    (td / "entry_main.cpp").write_text(ENTRY_MAIN)
    (td / "jni_main.cpp").write_text(JNI_MAIN)
    (td / "stubs.cpp").write_text(STUBS)
    (td / "utf8.cpp").write_text(UTF8_MAIN)


def build(res, td, label, jni_dir, jsoninc, extra_jobs=()):
    """Compile entry_<label> and jni_<label> from jni_dir (and any extra (label, cmd) jobs) in parallel; returns the
    two program paths (None when a build failed)."""
    stubs = td / "stubs"
    inc = ["-I", str(stubs), "-I", str(jni_dir), "-I", str(jsoninc)]
    base = [CXX, "-std=c++17", "-O1", "-w"]
    # Copy the real JNI translation unit byte-for-byte outside its source
    # directory so the quoted IPC header can resolve to the host boundary stub.
    staged_jni = td / f"apk_manifest_jni_{label}.cpp"
    shutil.copyfile(jni_dir / "apk_manifest_jni.cpp", staged_jni)
    jdk = jdk_include()
    jinc = inc + (["-I", str(jdk), "-I", str(jdk / ("darwin" if sys.platform == "darwin" else "linux"))] if jdk else [])
    progs = {"entry": ([], inc, [(td / "entry_main.cpp", []), (td / "stubs.cpp", []),
                                 (jni_dir / "oh_adapter_install_apk_c_entry.cpp", [])]),
             # the bridge builds these -fno-exceptions: dump() on a bad string aborts there
             "jni": (["-fno-exceptions"], jinc, [(td / "jni_main.cpp", []), (td / "stubs.cpp", []),
                                                 (staged_jni, ["-include", str(stubs / "stat_stub.h")])])}
    jobs, objs = list(extra_jobs), {}
    for prog, (flags, pinc, srcs) in progs.items():
        if prog == "jni" and jdk is None:
            continue
        srcs = srcs + [(jni_dir / "apk_manifest_parser.cpp", ["-DParse=ParseFromZip"]), (jni_dir / "axml_parser.cpp", [])]
        for src, extra in srcs:
            o = td / ("%s_%s_%s.o" % (label, prog, src.stem))
            jobs.append(("%s %s %s" % (label, prog, src.name), base + flags + ["-c"] + pinc + extra + [str(src), "-o", str(o)]))
            objs.setdefault(prog, []).append(str(o))
    with ThreadPoolExecutor(max_workers=8) as ex:
        ok = all(list(ex.map(lambda j: compile_(res, j[0], j[1]), jobs)))
    out = []
    for prog in ("entry", "jni"):
        b = td / ("%s_%s" % (prog, label))
        out.append(b if ok and prog in objs and compile_(res, "%s %s link" % (label, prog), [CXX] + objs[prog] + ["-o", str(b)]) else None)
    return out


def build_main(td):
    """main's entry and jni programs, from git at MAIN: built once, shared by every run."""
    res = {}
    write_stubs(td)
    (td / "main").mkdir()
    tar = td / "main.tar"
    a = subprocess.run(["git", "-C", str(ROOT), "archive", "-o", str(tar), MAIN, JNI], capture_output=True, timeout=120)
    x = subprocess.run(["tar", "-x", "-f", str(tar), "-C", str(td / "main")], capture_output=True, timeout=120) \
        if a.returncode == 0 else a
    mdir = td / "main" / JNI
    if x.returncode != 0 or not (mdir / "oh_adapter_install_apk_c_entry.cpp").exists():
        res["main's jni sources from git"] = False
        return res, None, None
    if not apply_manifest_permission_rule_to_reference(mdir):
        res["SOURCE main archive has one uses-permission branch"] = False
        return res, None, None
    print("REFERENCE: archived main plus the AOSP direct-child permission tag rule")
    # main is there and has no json_utf8.h (cat-file -e: 0 present, 128 absent; anything else is not an answer)
    have = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", MAIN + "^{commit}"], capture_output=True, timeout=60)
    hdr = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", "%s:%s/json_utf8.h" % (MAIN, JNI)], capture_output=True, timeout=60)
    res["SOURCE main %s is before T65 (no json_utf8.h)" % MAIN[:8]] = have.returncode == 0 and hdr.returncode == 128
    entry_m, jni_m = build(res, td, "main", mdir, ROOT / JSON_INC)
    return res, entry_m, jni_m


def run(tree, corpus, mains):
    """Compile and run every program from `tree` against main's (mains: build_main()); returns {case: passed}."""
    mres, entry_m, jni_m = mains
    res = dict(mres)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        write_stubs(td)
        jsoninc = tree / JSON_INC

        res["ALLOWANCE corpus jni: only sharedUserId, largeHeap, classLoaderName may differ from main; any other difference fails"] = allowance_ok()

        # -- source: libbms fails the install on any non-zero rc, before its first write --
        patch = (tree / PATCH).read_text()
        added = "".join(l[1:] for l in patch.splitlines(True) if l.startswith("+") and not l.startswith("+++"))
        # what the compiler sees: block comments removed (a call site inside one is not there), no conditional
        # compilation around it (checked below)
        added = [l.strip() for l in re.sub(r"/\*.*?\*/", "", added, flags=re.S).splitlines()]
        helpers = [k for k, line in enumerate(added) if line.startswith("static bool AdapterParseMembers(")]
        start = next((k for k, line in enumerate(added) if line == "if (anyApk) {"), -1)
        call = next((k for k, line in enumerate(added) if k > start and "AdapterParseMembers(" in line), -1)
        first_write = next((k for k, line in enumerate(added) if k > start and WRITE_RE.search(line)), -1)
        ok = (len(helpers) == 1
              and added[helpers[0]:helpers[0] + len(LIBBMS_PARSE_MEMBERS)] == LIBBMS_PARSE_MEMBERS
              and 0 <= start < call < first_write
              and added[call:call + len(LIBBMS_ADMISSION)] == LIBBMS_ADMISSION
              and not any(line.startswith("#") for line in added[start:first_write]))
        res["SOURCE libbms refuses every non-zero entry rc before its first write"] = ok

        # -- build (utf8 beside the programs) --
        utf8 = ("utf8", [CXX, "-std=c++17", "-O2", "-w"] + SAN + ["-I", str(tree / JNI), "-I", str(jsoninc),
                                                                str(td / "utf8.cpp"), "-o", str(td / "utf8")])
        entry_h, jni_h = build(res, td, "head", tree / JNI, jsoninc, [utf8])
        t1 = time.time()

        # -- utf8 --
        if (td / "utf8").exists():
            collect(res, "utf8", subprocess.run([str(td / "utf8")], capture_output=True, text=True, timeout=1800), 5)
        else:
            res["utf8 built"] = False
        t2 = time.time()

        # -- entry: one process per fixture, so a death fails only its case --
        if entry_h and entry_m:
            for k, (name, split, mattrs, children, utf8, (want, text)) in enumerate(ENTRY_CASES):
                f = td / ("e%d.axml" % k)
                axml(f, PKG, split, children, mattrs, utf8)
                h = subprocess.run([str(entry_h), str(f)], capture_output=True, timeout=120)
                m = subprocess.run([str(entry_m), str(f)], capture_output=True, timeout=120)
                ran(res, name, h, "RC")
                hout = h.stdout.decode("utf-8", "replace")
                herr = h.stderr.decode("utf-8", "replace")
                alive = h.returncode == 0 and "\nEND\n" in "\n" + hout
                if want == "REFUSE":
                    ok = alive and hout.startswith("RC -7 \n") and \
                        re.search(r"MANIFEST_STRING_NOT_UTF8: .*%s\S* is not valid UTF-8" % re.escape(text), herr) is not None
                    if not ok:
                        print(name, "->", h.returncode, hout[:200], herr[-400:])
                    res[name] = ok
                    res[name + " (main's entry dies on it)"] = died(m)
                else:
                    ok = alive and hout.startswith("RC 0 {") and text in hout and h.stdout == m.stdout and m.returncode == 0
                    if not ok:
                        print(name, "->", h.returncode, hout[:300], herr[-400:])
                    res[name] = ok
        else:
            res["entry programs built"] = False

        # -- jni --
        if jni_h and jni_m:
            for k, (name, mattrs, children, want) in enumerate(JNI_CASES):
                f = td / ("j%d.axml" % k)
                axml(f, PKG, None, children, mattrs)
                h = subprocess.run([str(jni_h), str(f)], capture_output=True, timeout=120)
                m = subprocess.run([str(jni_m), str(f)], capture_output=True, timeout=120)
                ran(res, name, h, "OUT")
                hout = h.stdout.decode("utf-8", "replace")
                alive = h.returncode == 0 and "\nEND\n" in "\n" + hout
                if want == "":
                    ok = alive and hout.startswith("OUT \n") and "MANIFEST_STRING_NOT_UTF8" in h.stderr.decode("utf-8", "replace")
                    res[name + " (main's dies on it)"] = died(m)
                else:
                    ok = alive and hout.startswith("OUT {") and want in hout and h.stdout == m.stdout and m.returncode == 0
                if not ok:
                    print(name, "->", h.returncode, hout[:300], h.stderr[-400:])
                res[name] = ok
        elif jdk_include() is not None:
            res["jni programs built"] = False

        # -- corpus: every real member manifest answered exactly as main answers it --
        files = corpus_files(corpus)
        if corpus:   # given, it must be the pinned corpus; not given, the part is skipped (main() says so)
            res["CORPUS present (APK_SET_CORPUS, >= 700 member manifests, SHA256SUMS verified)"] = len(files) >= 700
        for label, h_bin, m_bin, tag in (("entry", entry_h, entry_m, "RC"), ("jni", jni_h, jni_m, "OUT")):
            if not (files and h_bin and m_bin):
                continue
            h = subprocess.run([str(h_bin)] + files, capture_output=True, timeout=1800)
            m = subprocess.run([str(m_bin)] + files, capture_output=True, timeout=1800)
            hl, hok = lines(subprocess.CompletedProcess(h.args, h.returncode, h.stdout.decode("utf-8", "surrogateescape")), tag, len(files))
            ml, mok = lines(subprocess.CompletedProcess(m.args, m.returncode, m.stdout.decode("utf-8", "surrogateescape")), tag, len(files))
            same = sum(1 for a, b in zip(hl, ml) if (jni_same(a, b) if label == "jni" else entry_same(a, b)))
            changed = sum(1 for a, b in zip(hl, ml) if a is not None and a != b and label == "jni" and jni_same(a, b))
            if label == "jni":
                print("CORPUS jni: %d members differ from main only in %s" % (changed, "/".join(ALLOWED_JNI_FIELDS)))
            accepted = sum(1 for a in hl if a is not None and a.startswith(tag + (" 0 {" if tag == "RC" else " {")))
            print("CORPUS %s: %d/%d members identical to main%s, %d answered with JSON" % (
                label, same, len(files), " (jni: up to the allowed fields)" if label == "jni" else "", accepted))
            res["CORPUS %s: every member answered as main answers it, with JSON" % label] = \
                hok and mok and same == len(files) and accepted == len(files)
    print("TIMING build %.0fs utf8 %.0fs cases+corpus %.0fs" % (t1 - t0, t2 - t1, time.time() - t2))
    return res


# (name, file, pattern, replacement, the case that must fail)
CE = JNI + "/oh_adapter_install_apk_c_entry.cpp"
MJ = JNI + "/apk_manifest_jni.cpp"
JU = JNI + "/json_utf8.h"
MUTATIONS = [
    ("entry base: the abort restored (no check)", CE, "    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {", "    if (false) {",
     "ENTRY base: lone high surrogate in versionName refused"),
    ("entry base: silent replacement instead of refusal", CE,
     "    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {\n"
     '        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());\n'
     "        return -7;\n    }\n    std::string jsonStr = j.dump();",
     "    std::string jsonStr = j.dump(-1, ' ', false, nlohmann::json::error_handler_t::replace);",
     "ENTRY base: lone low surrogate in an activity name refused"),
    ("entry base: refusal reported as success", CE,
     '        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());\n        return -7;',
     '        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());\n        return 0;',
     "ENTRY base: raw 0xFF in a UTF-8 pool refused"),
    ("entry base: the check after dump()", CE,
     "    std::string bad;\n    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {\n"
     '        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());\n'
     "        return -7;\n    }\n    std::string jsonStr = j.dump();",
     "    std::string jsonStr = j.dump();\n    std::string bad;\n    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {\n"
     '        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());\n'
     "        return -7;\n    }",
     "ENTRY base: lone high surrogate in versionName refused"),
    ("libbms: -7 taken as success", PATCH,
     "+        if (rc != 0) {\n+            return false;\n+        }\n+        auto manifest",
     "+        if (rc == -7) return true;\n+        if (rc != 0) {\n+            return false;\n+        }\n+        auto manifest",
     "SOURCE libbms refuses every non-zero entry rc before its first write"),
    ("libbms: a write before the entry call", PATCH,
     "+            if (!AdapterParseMembers(bundlePaths, installParam.userId, fn, adapterMembers)) {\n",
     "+            (void)installd->CopyFile(p, p, BundleDirScene::ADAPTER_COPY_APK_TO_INSTALL_PATH);\n"
     "+            if (!AdapterParseMembers(bundlePaths, installParam.userId, fn, adapterMembers)) {\n",
     "SOURCE libbms refuses every non-zero entry rc before its first write"),
    ("utf8: keys not escaped in the path", JU, 'path.insert(0, "/" + JsonPointerToken(it.key()));', 'path.insert(0, "/" + it.key());',
     "UTF8 the path escapes its keys as JSON Pointer tokens, a NUL spelled out (one printable C string)"),
    ("entry split: the abort restored (no check)", CE, "        if (oh_adapter::JsonFindInvalidUtf8(s, bad)) {", "        if (false) {",
     "ENTRY split member: lone surrogate in versionName refused"),
    ("jni: the abort restored (no check)", MJ, "    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {", "    if (false) {",
     "JNI lone surrogate in versionName answers \"\""),
    ("utf8: surrogates accepted", JU, "            n = 2; hi = 0x9F;", "            n = 2;",
     "ENTRY base: a surrogate's bytes (ED A0 80) in a UTF-8 pool refused"),
    ("utf8: object keys not checked", JU, "            if (!Utf8WellFormed(it.key())) {", "            if (false) {",
     "JNI lone surrogate in an activity <meta-data> name (a JSON key) answers \"\""),
    ("utf8: a stray continuation byte accepted", JU, "        if (c < 0x80) continue;", "        if (c < 0xC0) continue;",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: overlong 3-byte form accepted", JU, "            n = 2; lo = 0xA0;", "            n = 2;",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: overlong 4-byte form accepted", JU, "            n = 3; lo = 0x90;", "            n = 3;",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: above U+10FFFF accepted", JU, "            n = 3; hi = 0x8F;", "            n = 3;",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: overlong 2-byte form accepted", JU, "        if (c >= 0xC2 && c <= 0xDF) {", "        if (c >= 0xC0 && c <= 0xDF) {",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: later continuation bytes unchecked", JU, "            if ((p[k] & 0xC0) != 0x80) return false;", "            (void)0;",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("utf8: a valid 4-byte sequence refused", JU, "        } else if (c >= 0xF1 && c <= 0xF3) {", "        } else if (c >= 0xF1 && c <= 0xF2) {",
     "UTF8 Utf8WellFormed accepts exactly what dump() accepts"),
    ("jni: another field differs from main (versionName) -- the allowance is not blanket", JNI + "/apk_manifest_parser.cpp",
     "outData.versionName = GetStringAttr(tree, idx);", 'outData.versionName = GetStringAttr(tree, idx) + "x";',
     "CORPUS jni: every member answered as main answers it, with JSON"),
    ("utf8: path loses its object keys", JU, '                path.insert(0, "/" + JsonPointerToken(it.key()));', "                (void)0;",
     "ENTRY base: lone high surrogate in versionName refused"),
    ("utf8: arrays not walked", JU, "            if (JsonFindInvalidUtf8(j[i], path)) {", "            if (false) {",
     "UTF8 JsonFindInvalidUtf8 agrees with dump() on a nested value and names its path"),
]


def mutant_tree(td, f, a, b):
    """A tree holding what run() reads -- the patch, the jni sources (copies), the json headers (linked) -- with one
    file mutated; main's sources still come from the real repository's git."""
    t = td / "mt"
    (t / PATCH).parent.mkdir(parents=True)
    shutil.copy(ROOT / PATCH, t / PATCH)
    shutil.copytree(ROOT / JNI, t / JNI)
    (t / JSON_INC).parent.mkdir(parents=True)
    (t / JSON_INC).symlink_to(ROOT / JSON_INC)
    p = t / f
    p.write_text(p.read_text().replace(a, b, 1))
    return t


def skipped_parts():
    """What this host cannot run (tool/tests/hostreq.py contract: reported as SKIP lines, rc 0 -- a skip, not a pass)."""
    s = []
    if not CORPUS:
        s.append("SKIP corpus part: APK_SET_CORPUS not set (the GMS evidence apkset-corpus, SHA256SUMS %s)" % CORPUS_SUMS[:12])
    if jdk_include() is None:
        s.append("SKIP jni part: no JDK jni.h (JAVA_HOME)")
    return s


def main():
    mt = tempfile.TemporaryDirectory()
    mains = build_main(Path(mt.name))
    res = run(ROOT, CORPUS, mains)
    fails = [k for k, v in res.items() if not v]
    for k, v in res.items():
        print("%s  %s" % ("PASS" if v else "FAIL", k))
    print("passed=%d failed=%d" % (len(res) - len(fails), len(fails)))
    rc = 1 if fails or not res else 0
    if "--selftest-mutations" in sys.argv and rc == 0:
        bad = [(n, (ROOT / f).read_text().count(a)) for n, f, a, b, c in MUTATIONS if (ROOT / f).read_text().count(a) != 1]
        for n, c in bad:
            print("MUTATION BADPAT %s (matches %d, must be exactly 1)" % (n, c))
        needs_corpus = [n for n, f, a, b, c in MUTATIONS if c.startswith("CORPUS ") and not CORPUS]
        for n in needs_corpus:
            print("MUTATION NOT-RUN %s (needs APK_SET_CORPUS; run it with the corpus)" % n)
        unknown = [c for n, f, a, b, c in MUTATIONS if c not in res and not (c.startswith("CORPUS ") and not CORPUS)]
        for c in unknown:
            print("MUTATION UNKNOWN CASE %s" % c)
        survived = 0
        for n, f, a, b, c in MUTATIONS:
            if c.startswith("CORPUS ") and not CORPUS:
                continue
            with tempfile.TemporaryDirectory() as td:
                r = run(mutant_tree(Path(td), f, a, b), CORPUS, mains)
            killed = r.get(c) is False and harness_ok(r)
            print("MUTATION %s %s (case: %s)" % ("KILLED  " if killed else "SURVIVED", n, c))
            survived += 0 if killed else 1
        print("MUTATIONS total=%d survived=%d" % (len(MUTATIONS), survived))
        rc = 1 if bad or unknown or survived else 0
    mt.cleanup()
    for s in skipped_parts():
        print(s)
    print("host_apk_json_utf8_test: %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
