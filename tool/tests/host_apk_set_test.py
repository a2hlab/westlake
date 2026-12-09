#!/usr/bin/env python3
"""Host test of the APK-set check in libbms (#131 AdapterCheckApkSet; GMS part A: the isolated-split switch,
AdapterCheckIsolatedSet) and of libapk_installer's isolated-split facts reader (apk_isolated_facts.cpp).
No device, no OH build.  The libbms functions are taken verbatim from the + lines of
src/ohos_patches/.../base_bundle_installer.cpp.patch (main's version, vendored, for the old/new comparison); the
facts reader, the real C entry oh_adapter_install_apk_with_manifest, the AXML parser and the manifest parser are
compiled from src/ with the host C++ compiler (CXX, default c++) against nlohmann/json and small log / minizip
stubs.  The facts reader is built with AddressSanitizer + UBSan (APK_SET_SANITIZE=0 turns that off).
Folded in from the #131 round-2 harness (hosttest-131-r2).

Programs and what they cover:
- checkset (the patch's functions, OHOS::system::GetBoolParameter stubbed):
  - the 38 #131 cases with the switch off and no facts entry, unchanged (an isolated base with splits refused);
  - switch off: an isolated set is refused with #131's own message even when facts would accept it;
  - switch on: isolated sets checked from the members' facts (AOSP SplitDependencyLoader and
    PackageInstallerSession rules, real GMS / Play Store shapes from SPLIT-STRUCTURE.tsv 2bf25c4e); an isolated base
    alone that requires splits refused; isolated by the facts' integer-typed android:isolatedSplits when the member
    JSON says false; a libapk_installer without the facts entry (mixed pair) refuses every set with splits;
    unreadable facts refuse an isolated set and leave a non-isolated one unchanged;
- facts (apk_isolated_facts.cpp under ASan/UBSan): namespace URI + name matching (a foreign-namespace isolatedSplits,
  isFeatureSplit or configForSplit is not the attribute; requiredSplitTypes found without a resource-map entry),
  AOSP booleans and coerced values, root <manifest> only, the first <uses-split> directly under it, invalid UTF-16 in
  a needed value -> BAD_TEXT (elsewhere harmless); every prefix of a fixture and corrupted attribute extents / string
  lengths / pool offsets handled without an out-of-bounds read;
- entry (the real C entry + the facts reader + main's and this head's set check, side by side):
  - the corpus: every member manifest of the 130 op6 trial packages (APK_SET_CORPUS, extracted from the original
    containers; index.tsv + SHA256SUMS): main's check and this head's (switch off, and switch on with real facts)
    give the same result, the same staged splits in the same order and the same package ABI;
  - GMS-shaped fixtures end to end with the switch on;
- facts, truncation (#265: on bn1 the baseline TRUNC read a macOS AppleDouble ._x.axml a glob picked): its real
  manifest is index.tsv's first row, pinned by name and sha256 (REAL_TRUNC); AppleDouble files are never read;
- facts, document shape (review r2): a manifest whose root never closes, a second top-level element, an end without
  its start, and every strict prefix of a document (its top size no longer fits) are MALFORMED_AXML;
- extract (review r2): ApkInstaller::ExtractNativeLibs, verbatim from apk_installer.cpp and from main, over a fake
  minizip: with the plain ABI (switch off) this head answers and extracts exactly as main's function for every case;
  with "strict:<abi>" (switch on) every library of the ABI is extracted byte-exact with mode 0755, and an unreadable
  entry header, an unopenable or uncreatable library, a read error, a CRC error or a failed directory walk each fail
  the extraction;
- checkset LIBS: libbms asks for strict extraction only with the switch on and a libapk_installer with the facts
  entry; source: both extractions pass AdapterLibsAbiArg and a strict base failure refuses the install;
- source: the ordinary install path is byte-identical to its reference: the manifest parser to the attribute-id fixes'
  3906495d (main e153c60e's parser with the six wrong android:* resource ids corrected), the C
  entry to T65's 8afc40b3 (#247), the AXML parser to T80's 0c9d35c3 (#256) (ORDINARY_PIN); the set check runs,
  unconditionally, before the install path's first CreateBundleDir.  The reference blobs come from vendored copies
  under tool/tests/data/apk_set_main_e153c60e, apk_set_t65_8afc40b3, apk_set_t80_0c9d35c3 and apk_set_attrids_3906495d (each pinned by sha256;
  in a checkout also equal to `git show <rev>:<path>`), so a git archive tree without .git runs the comparison too
  (T107).

--selftest-mutations: the unmutated sources must pass every case first, then each MUTATIONS entry (pattern exactly
once) is applied to a copy and is KILLED only when its named case fails.
Without APK_SET_CORPUS the corpus cases are a named part skip ("SKIP corpus: ..."; not a pass); with it, the corpus's
SHA256SUMS (pinned) and its listed files are copied into a private dir, verified from the copied bytes, and only the
copy is read afterwards.
Run: APK_SET_CORPUS=<dir> python3 tool/tests/host_apk_set_test.py [--selftest-mutations]
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = "e153c60e4dcd6969e70a14a9edb4ffd403ab3782"   # the base: main before GMS part A (merged in)
# main e153c60e's blobs this test compares against, vendored so that a tree without .git (git archive: the host suites)
# runs the comparison too (T107).  Each is pinned by sha256; where .git exists it must also equal `git show MAIN:path`.
REF_REL = "tool/tests/data/apk_set_main_e153c60e"
# the C entry is pinned to T65's commit (ORDINARY_PIN): its vendored copy is that commit's blob, under its own dir
REF_REL_PIN = {"8afc40b3b80f64d8883b79c0f6d69494d8490e77": "tool/tests/data/apk_set_t65_8afc40b3",
               "0c9d35c3e5f21621ed024513756df54aeb47df74": "tool/tests/data/apk_set_t80_0c9d35c3",   # T80 (#256) axml
               "3906495deed409cc3401eeafd302cf6d659c7970": "tool/tests/data/apk_set_attrids_3906495d"}   # manifest attribute ids
REF_SHA256 = {
    "src/framework/app-bridge/package-manager/jni/apk_manifest_parser.cpp":     # at 3906495d (ORDINARY_PIN, attribute-id fixes)
        "b77a948843f263d23e6457237a6c5e0fadbc0036cdadd400e2e583bf592bfbf1",
    "src/framework/app-bridge/package-manager/jni/apk_manifest_parser.h":
        "6bd2757ae2352a48871277136119482a85c70f7ea2977d6adbc033f618f56dec",
    "src/framework/app-bridge/package-manager/jni/axml_parser.cpp":     # at 0c9d35c3 (ORDINARY_PIN, T80 #256)
        "b1a4ad37d5cad7ea381644d29c5e85a7e13cde64ab69001233a4fae2ae8f9653",
    "src/framework/app-bridge/package-manager/jni/axml_parser.h":       # at 0c9d35c3 (ORDINARY_PIN, T80 #256)
        "3c36c3d51239683c6c5f5971e51c74c89234e90674afa2ccfc8fe14ac1839d00",
    "src/framework/app-bridge/package-manager/jni/oh_adapter_install_apk_c_entry.cpp":     # at 8afc40b3 (ORDINARY_PIN)
        "ae37b482998914665741ded33cec8f06469a1a2ef250d33887add82f08fa722f",
    "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch":
        "fa5620dd33b8fc771fab8083523b0c484f57884df736e48981ce03c7104f4fa2",
    "src/framework/app-bridge/package-manager/jni/apk_installer.cpp":
        "fa33d492679d1e6fc019ed29884c44fb96c6efb7d8b5d5b6ca752c190bb60c21",
}
PATCH = "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch"
JNI = "src/framework/app-bridge/package-manager/jni"
JSON_INC = "src/framework/oh-kit/mmi/pristine/third_party/json/single_include"
CXX = os.environ.get("CXX", "c++")
SAN = [] if os.environ.get("APK_SET_SANITIZE") == "0" else ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g"]
CORPUS = os.environ.get("APK_SET_CORPUS", "")
# the corpus's identity: its SHA256SUMS (which lists index.tsv and every member manifest) is pinned, so a corpus with a
# row, a member or a package set added, dropped or swapped is not this corpus (T107)
CORPUS_SUMS_SHA256 = "d5f8cf9d1b837090f72f668897f5afcd56e7e744a12909a0c6faf02fd5e5b7cc"
# the real manifest the truncation case reads: index.tsv's first row, by name and sha256 -- never the first m/*.axml a
# glob finds (pathlib's glob matches dot files; a macOS AppleDouble ._x.axml sorts first: #265's baseline TRUNC FAIL)
REAL_TRUNC = ("m/ai.storage.cleaner.app__00.axml", "86c10bda1c6fb733b1995b51a1f3d409f9c7dcc4f3695325c97d8fbff3bb8cdf")
ORDINARY = [JNI + "/apk_manifest_parser.cpp", JNI + "/apk_manifest_parser.h", JNI + "/axml_parser.cpp",
            JNI + "/axml_parser.h", JNI + "/oh_adapter_install_apk_c_entry.cpp"]
# The C entry moved after GMS part A: T65 (#247, 8afc40b3) refuses invalid UTF-8 manifest strings there. The pin follows
# that commit; every other ordinary-path source is still main's from before part A.
ORDINARY_PIN = {JNI + "/oh_adapter_install_apk_c_entry.cpp": "8afc40b3b80f64d8883b79c0f6d69494d8490e77",
                JNI + "/apk_manifest_parser.cpp": "3906495deed409cc3401eeafd302cf6d659c7970",   # android:* attribute resource ids fixed (manifest attr-id PR)
                JNI + "/axml_parser.cpp": "0c9d35c3e5f21621ed024513756df54aeb47df74",   # T80 (#256): axml bounds checks; pin follows the change
                JNI + "/axml_parser.h": "0c9d35c3e5f21621ed024513756df54aeb47df74"}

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
#define LOG_E(tag, ...) host_log("E", __VA_ARGS__)
#define LOG_W(tag, ...) host_log("W", __VA_ARGS__)
#define LOG_I(tag, ...) host_log("I", __VA_ARGS__)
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
# libbms reads its switch through OH's parameter API; the host stands in for it
PARAM_STUB = r'''#include <string>
static bool g_isolatedSwitch = false;
namespace OHOS { namespace system {
inline bool GetBoolParameter(const std::string &key, bool def) {
    return key == "persist.nanhaiplus.bms.isolated_splits" ? g_isolatedSwitch : def;
}
} }
'''

OLD131 = open(Path(__file__).with_name("host_apk_set_131_cases.inc")).read() \
    if Path(__file__).with_name("host_apk_set_131_cases.inc").exists() else None

CHECKSET_MAIN = r'''#include <cctype>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "nlohmann/json.hpp"
#include "oh_adapter_log.h"
#include "param_stub.h"
#define BMS_TAG_INSTALLER 0
#include "checkset_extract.inc"
using json = nlohmann::json;
static int fails = 0, n = 0;
static const json ARM64 = json::array({"arm64-v8a"});
static const json ARM32 = json::array({"armeabi-v7a", "armeabi"});
static int g_seq = 0;
static json base(json abis = json::array(), json sup = ARM64, bool iso = false, long vc = 7, long major = 0) {
    return json{{"bundleName", "p.a"}, {"splitName", ""}, {"isolatedSplits", iso}, {"versionCode", vc}, {"versionCodeMajor", major},
                {"nativeAbis", abis}, {"supportedAbis", sup}, {"srcApkPath", "/t/base.apk"}};
}
static json split(const char *name, json abis = json::array(), json sup = ARM64, long vc = 7, long major = 0, const char *cfg = "") {
    return json{{"bundleName", "p.a"}, {"splitName", name}, {"configForSplit", cfg}, {"versionCode", vc}, {"versionCodeMajor", major},
                {"nativeAbis", abis}, {"supportedAbis", sup}, {"srcApkPath", "/t/s.apk"}};
}
// ---- the facts entry stand-in: member path -> facts JSON (or an error code) ----
static std::map<std::string, std::string> g_facts;
static std::map<std::string, int> g_factsError;
static int factsFn(const char *path, char *buf, int size) {
    auto e = g_factsError.find(path);
    if (e != g_factsError.end()) return e->second;
    auto it = g_facts.find(path);
    if (it == g_facts.end()) return -2;
    if (static_cast<int>(it->second.size()) + 1 > size) return static_cast<int>(it->second.size()) + 1;
    std::memcpy(buf, it->second.c_str(), it->second.size() + 1);
    return 0;
}
// one member of a set: its ordinary JSON and (optionally) its facts
struct M { json j; json facts; };
static M B(json facts = json::object(), bool jsonIso = false) { facts["apkSetFacts"] = 1; return {base(json::array(), ARM64, jsonIso), facts}; }
static M IB(json facts = json::object()) { facts["isolatedSplits"] = true; return B(facts, true); }
static M F(const char *name, json facts = json::object()) {
    facts["apkSetFacts"] = 1; facts["split"] = name; facts["isFeatureSplit"] = true;
    auto member = split(name);
    member["isFeatureSplit"] = true;
    member["abilities"] = json::array();
    return {member, facts};
}
static M C(const char *name, json facts = json::object()) {
    facts["apkSetFacts"] = 1; facts["split"] = name; facts["isFeatureSplit"] = false; return {split(name), facts};
}
static void expect(const std::string &what, std::vector<json> ms, bool want, const char *wantAbi = "") {
    std::vector<AdapterApkMember> members; int i = 0;
    for (auto &m : ms) members.emplace_back("/t/m" + std::to_string(i++) + ".apk", m);
    std::vector<const AdapterApkMember *> splits; std::string abi = "unset";
    std::fprintf(stderr, "--- %s\n", what.c_str());
    g_isolatedSwitch = false;
    bool got = AdapterCheckApkSet(members, splits, abi, nullptr);
    bool ok = got == want && (!got || abi == wantAbi);
    n++; if (!ok) fails++;
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what.c_str());
    std::fflush(stdout);
}
// a set through AdapterCheckApkSet with the switch as given and the facts entry present (or not)
static bool runSet(const std::string &what, std::vector<M> ms, bool on, bool withFn, std::string *log = nullptr) {
    g_facts.clear(); g_factsError.clear();
    std::vector<AdapterApkMember> members; int i = 0; g_seq++;
    for (auto &m : ms) {
        const std::string p = "/s" + std::to_string(g_seq) + "/m" + std::to_string(i++) + ".apk";
        if (m.facts.contains("__error")) g_factsError[p] = m.facts["__error"].get<int>();
        else g_facts[p] = m.facts.dump();
        members.emplace_back(p, m.j);
    }
    std::vector<const AdapterApkMember *> splits; std::string abi;
    std::fprintf(stderr, "--- %s\n", what.c_str());
    g_isolatedSwitch = on;
    return AdapterCheckApkSet(members, splits, abi, withFn ? factsFn : nullptr);
}
static void iso(const std::string &what, std::vector<M> ms, bool want, bool on = true, bool withFn = true) {
    bool got = runSet(what, ms, on, withFn);
    n++; if (got != want) fails++;
    std::printf("%s  %s\n", got == want ? "PASS" : "FAIL", what.c_str());
    std::fflush(stdout);
}
static json T(const char *req, const char *prov) {
    json j = json::object();
    if (req) j["requiredSplitTypes"] = req;
    if (prov) j["splitTypes"] = prov;
    return j;
}
static json U(const char *uses) { json j = json::object(); j["usesSplit"] = uses; return j; }
static json CF(const char *cfg) { json j = json::object(); j["configForSplit"] = cfg; return j; }
@@OLD131@@
    // ---- switch off: today's refusal, whatever the facts say ----
    iso("SWITCHOFF isolated base + valid config split refused as #131", {IB(), C("config.xxhdpi")}, false, false);
    iso("SWITCHOFF isolated base alone accepted as #131", {IB(T("base__density", nullptr))}, true, false);
    iso("SWITCHOFF non-isolated set accepted as #131", {B(), C("config.xxhdpi")}, true, false);
    // ---- switch on: isolated sets checked from the facts ----
    {
        std::vector<M> gms = {IB(T("base__density", nullptr)), C("config.xxhdpi", T(nullptr, "base__density")), C("config.en")};
        for (const char *m : {"AdsDynamite_installtime", "CronetDynamite_installtime", "DynamiteLoader_installtime", "DynamiteModulesA_installtime",
                              "DynamiteModulesC_installtime", "GoogleCertificates_installtime", "MapsDynamite_installtime", "MeasurementDynamite_installtime"})
            gms.push_back(F(m, T(nullptr, (std::string(m) + "__module").c_str())));
        iso("REAL GMS base + config.xxhdpi + config.en + 8 installtime -> accepted", gms, true);
        std::vector<M> noDensity;
        for (auto &m : gms) if (m.j.value("splitName", std::string()) != "config.xxhdpi") noDensity.push_back(m);
        iso("REAL GMS without config.xxhdpi (base__density unprovided) -> refused", noDensity, false);
    }
    auto oldInstallerFeature = F("f1");
    oldInstallerFeature.j.erase("abilities");
    iso("ISO feature from old installer without abilities -> refused", {IB(), oldInstallerFeature}, false);
    iso("ISO uses-split target missing -> refused", {IB(), F("f1", U("nosuch"))}, false);
    iso("ISO uses-split chain -> accepted", {IB(), F("f0"), F("f1", U("f0")), C("config.f1", CF("f1"))}, true);
    iso("ISO nameless uses-split on a feature -> refused", {IB(), F("f1", json{{"usesSplit", ""}, {"usesSplitNoName", true}})}, false);
    iso("ISO nameless uses-split on a config split -> refused", {IB(), C("config.en", json{{"usesSplit", ""}, {"usesSplitNoName", true}})}, false);
    iso("ISO nameless uses-split on the base -> refused", {IB(json{{"usesSplit", ""}, {"usesSplitNoName", true}}), C("config.en")}, false);
    iso("ISO configForSplit names a non-feature split -> refused", {IB(), C("config.a"), C("config.b", CF("config.a"))}, false);
    iso("ISO configForSplit=\"\" (present, empty) -> refused", {IB(), C("config.en", CF(""))}, false);
    iso("ISO configForSplit names a missing split -> refused", {IB(), C("config.en", CF("nosuch"))}, false);
    iso("ISO uses-split names a configuration split -> refused", {IB(), C("config.a"), F("f1", U("config.a"))}, false);
    iso("ISO cycle f1 -> f2 -> f1 -> refused", {IB(), F("f1", U("f2")), F("f2", U("f1"))}, false);
    iso("ISO self-cycle f1 -> f1 -> refused", {IB(), F("f1", U("f1"))}, false);
    iso("ISO split named differently by the two readings -> refused", {IB(), [] { M m = C("config.en"); m.facts["split"] = "config.fr"; return m; }()}, false);
    // AOSP 17 full install checks the union of required types against the union of provided ones only when the BASE
    // requires splits: PackageInstallerSession.java:4787-4790, ApkLite.java:219 (isSplitRequired || its own
    // requiredSplitTypes).  The inherit path (:4958, PackageLite.java:170) is not reachable from bm install.
    iso("ISO base requiring nothing: a feature's unprovided type not enforced -> accepted", {IB(), F("f1", T("f1__abi", "f1__module"))}, true);
    iso("ISO base isSplitRequired: a feature's unprovided type -> refused",
        {IB(json{{"isSplitRequired", true}}), F("f1", T("f1__abi", "f1__module"))}, false);
    iso("ISO trailing comma in a type list (Java split drops it) -> accepted", {IB(T("density,", nullptr)), C("config.x", T(nullptr, "density,"))}, true);
    iso("ISO empty entry inside a type list -> refused", {IB(T("a,,b", nullptr)), C("config.x", T(nullptr, "a,b"))}, false);
    iso("ISO comma-only type list (no entries) -> accepted", {IB(T(",", nullptr)), C("config.x")}, true);
    iso("ISO blank type list -> refused", {IB(T(" ", nullptr)), C("config.x")}, false);
    iso("ISO split type '.' -> refused", {IB(T(".", nullptr)), C("config.x", T(nullptr, "."))}, false);
    iso("ISO split type '@null' (null-valued attribute) -> refused", {IB(T("@null", nullptr)), C("config.x", T(nullptr, "@null"))}, false);
    {
        std::string t223(223, 'd'), t224(224, 'd');
        iso("ISO split type of 223 chars -> accepted", {IB(T(t223.c_str(), nullptr)), C("config.x", T(nullptr, t223.c_str()))}, true);
        iso("ISO split type of 224 chars -> refused", {IB(T(t224.c_str(), nullptr)), C("config.x", T(nullptr, t224.c_str()))}, false);
    }
    // ---- isolated base alone (AOSP: a full install of a base that requires splits needs them) ----
    iso("BASEALONE isolated base with isSplitRequired -> refused", {IB(json{{"isSplitRequired", true}})}, false);
    iso("BASEALONE isolated base with requiredSplitTypes -> refused", {IB(T("base__density", nullptr))}, false);
    iso("BASEALONE isolated base requiring nothing -> accepted", {IB()}, true);
    iso("BASEALONE non-isolated base with requiredSplitTypes -> accepted (unchanged)", {B(T("base__density", nullptr))}, true);
    // ---- either reading: the facts' integer-typed isolatedSplits when the member JSON says false ----
    iso("EITHER isolated by the facts only, missing dependency -> refused",
        {B(json{{"isolatedSplits", true}}), F("f1", U("nosuch"))}, false);
    iso("EITHER not isolated by either reading -> #131 path, accepted", {B(), F("f1", U("nosuch"))}, true);
    // ---- mixed pair: a libapk_installer without the facts entry ----
    iso("MIXED declared isolated set refused without facts entry", {IB(), C("config.en")}, false, true, false);
    iso("MIXED non-isolated set with splits refused without facts entry", {B(), C("config.en")}, false, true, false);
    iso("MIXED base alone accepted without facts entry", {B()}, true, true, false);
    // ---- unreadable facts ----
    iso("FACTSERR isolated set with unreadable base facts -> refused", {[] { M m = IB(); m.facts = json{{"__error", -4}}; return m; }(), C("config.en")}, false);
    iso("FACTSERR isolated set with unreadable split facts -> refused", {IB(), [] { M m = C("config.en"); m.facts = json{{"__error", -4}}; return m; }()}, false);
    iso("FACTSERR non-isolated set with unreadable facts -> #131 path, accepted",
        {[] { M m = B(); m.facts = json{{"__error", -3}}; return m; }(), C("config.en")}, true);
    // ---- native libraries (review r2): strict only with the switch on and the facts entry present; off = main ----
    auto libs = [](const char *what, bool sw, bool haveFacts, bool wantStrict) {
        g_isolatedSwitch = sw;
        const bool s = AdapterStrictLibs(haveFacts ? factsFn : nullptr);
        const bool ok = s == wantStrict && AdapterLibsAbiArg("arm64-v8a", s) == (wantStrict ? "strict:arm64-v8a" : "arm64-v8a");
        n++; if (!ok) fails++;
        std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    };
    libs("LIBS switch off: libraries extracted as on main (plain ABI)", false, true, false);
    libs("LIBS switch on: libraries extracted strictly (strict:<abi>)", true, true, true);
    libs("LIBS switch on, no facts entry (older libapk_installer): plain ABI", true, false, false);
    std::printf("RESULT %d/%d PASS\n", n - fails, n);
    return fails ? 1 : 0;
}
'''

FACTS_MAIN = r'''#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#include "nlohmann/json.hpp"
#include "apk_isolated_facts.h"
static std::vector<uint8_t> readFile(const char *p) {
    std::ifstream f(p, std::ios::binary);
    return std::vector<uint8_t>((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}
// argv: (CASE name file expected-json-subset-or-ERROR:<n>)... then TRUNC name file ...
int main(int argc, char **argv) {
    int fails = 0, n = 0;
    for (int i = 1; i < argc;) {
        const std::string mode = argv[i];
        if (mode == "CASE") {
            const std::string name = argv[i + 1]; auto d = readFile(argv[i + 2]); const std::string want = argv[i + 3];
            i += 4;
            std::string out; std::fprintf(stderr, "--- FACTS %s\n", name.c_str());
            auto e = oh_adapter::ApkIsolatedFactsFromAxml(d.data(), d.size(), out);
            bool pass;
            if (want.rfind("ERROR:", 0) == 0) {
                pass = static_cast<int>(e) == std::stoi(want.substr(6));
            } else {
                auto w = nlohmann::json::parse(want), g = e == oh_adapter::ApkFactsError::OK ? nlohmann::json::parse(out) : nlohmann::json();
                pass = e == oh_adapter::ApkFactsError::OK;
                for (auto it = w.begin(); pass && it != w.end(); ++it) {
                    if (it.value().is_null()) pass = !g.contains(it.key());          // null = key must be absent
                    else pass = g.contains(it.key()) && g[it.key()] == it.value();
                }
            }
            n++; if (!pass) fails++;
            std::printf("%s  FACTS %s (got %s)\n", pass ? "PASS" : "FAIL", name.c_str(), out.c_str());
        } else if (mode == "TRUNC") {
            // every prefix, and every single 32-bit field overwritten with three hostile values: no crash, no
            // out-of-bounds read (ASan), and a prefix shorter than the document is never OK
            const std::string name = argv[i + 1]; auto d = readFile(argv[i + 2]); i += 3;
            std::fprintf(stderr, "--- TRUNC %s\n", name.c_str());
            bool pass = !d.empty();
            // the whole document reads OK; every shorter prefix is MALFORMED_AXML (the top size no longer fits)
            {
                std::string out;
                auto e = oh_adapter::ApkIsolatedFactsFromAxml(d.data(), d.size(), out);
                if (e != oh_adapter::ApkFactsError::OK) {   // say why (#265: this FAIL used to print nothing)
                    std::fprintf(stderr, "whole document (%zu bytes): error %d, not OK\n", d.size(), static_cast<int>(e));
                    pass = false;
                }
            }
            bool reported = false;
            for (size_t len = 0; len < d.size(); len++) {
                std::vector<uint8_t> p(d.begin(), d.begin() + len);
                std::string out;
                auto e = oh_adapter::ApkIsolatedFactsFromAxml(p.empty() ? nullptr : p.data(), p.size(), out);
                if (e != oh_adapter::ApkFactsError::MALFORMED_AXML) {
                    if (!reported) std::fprintf(stderr, "prefix %zu of %zu: error %d, not MALFORMED_AXML\n", len, d.size(), static_cast<int>(e));
                    reported = true;
                    pass = false;
                }
            }
            for (size_t off = 0; off + 4 <= d.size() && off < 8192; off += 2) {
                for (uint32_t v : {0xFFFFFFFFu, 0x7FFFFFFFu, 0x00010000u}) {
                    std::vector<uint8_t> p = d;
                    p[off] = v & 0xFF; p[off + 1] = (v >> 8) & 0xFF; p[off + 2] = (v >> 16) & 0xFF; p[off + 3] = v >> 24;
                    std::string out;
                    (void)oh_adapter::ApkIsolatedFactsFromAxml(p.data(), p.size(), out);
                    if (!out.empty() && !nlohmann::json::accept(out)) pass = false;
                }
            }
            n++; if (!pass) fails++;
            std::printf("%s  TRUNC %s\n", pass ? "PASS" : "FAIL", name.c_str());
        } else {
            return 2;
        }
    }
    std::printf("RESULT %d/%d PASS\n", n - fails, n);
    return fails ? 1 : 0;
}
'''

ENTRY_STUBS = r'''// host stand-ins for what oh_adapter_install_apk_with_manifest calls besides the parser
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#define private public
#include "apk_manifest_parser.h"
#undef private
#include "apk_installer.h"
#include "permission_mapper.h"
#if __has_include("apk_xuser_grant.h") && !defined(NH_XUSER_REAL_RULE)
#include "apk_xuser_grant.h"
oh_adapter::ApkXuserDecision oh_adapter::CheckApkXuserGrant(
    const std::string&, const std::string&, const std::string&, const std::vector<std::string>&) { return {}; }
#endif
namespace oh_adapter {
// the "APK" is the AndroidManifest.xml itself; the real AXML parser reads it (the zip half is not under test)
bool ApkManifestParser::Parse(const std::string &apkPath, ManifestData &out) {
    std::ifstream f(apkPath, std::ios::binary);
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

ENTRY_MAIN = r'''// AXML members -> the real C entry -> main's set check and this head's (switch off / on with real facts)
#include <cctype>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "nlohmann/json.hpp"
#include "oh_adapter_log.h"
#include "param_stub.h"
#include "apk_isolated_facts.h"
#define BMS_TAG_INSTALLER 0
namespace oldv {
#include "checkset_main.inc"
}
namespace newv {
#include "checkset_extract.inc"
}
extern "C" int oh_adapter_install_apk_with_manifest(const char *apkPath, int userId, char *outJsonBuf, int outJsonBufSize);
// the facts entry over the same fixture files (the zip half stubbed)
static int hostFacts(const char *path, char *buf, int size) {
    std::ifstream f(path, std::ios::binary);
    std::vector<uint8_t> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    std::string out;
    auto e = oh_adapter::ApkIsolatedFactsFromAxml(d.data(), d.size(), out);
    if (e != oh_adapter::ApkFactsError::OK) return e == oh_adapter::ApkFactsError::BAD_TEXT ? -4 : -3;
    if (static_cast<int>(out.size()) + 1 > size) return static_cast<int>(out.size()) + 1;
    std::memcpy(buf, out.c_str(), out.size() + 1);
    return 0;
}
template <class Member, class Fn>
static std::string decide(const std::vector<std::pair<std::string, nlohmann::json>> &ms, Fn check) {
    std::vector<Member> members(ms.begin(), ms.end());
    std::vector<const Member *> splits; std::string abi;
    const bool ok = check(members, splits, abi);
    std::string r = ok ? "ACCEPT abi=" + abi + " splits=" : "REFUSE";
    if (ok) for (auto *s : splits) r += s->first + ",";
    return r;
}
int main(int argc, char **argv) {
    int fails = 0, n = 0;
    // argv: (--corpus NAME FILE... | --set NAME accept|refuse FILE...)...
    size_t corpusSets = 0, corpusSame = 0;
    for (int i = 1; i < argc;) {
        const std::string mode = argv[i];
        const std::string name = argv[i + 1];
        const bool corpus = mode == "--corpus";
        const bool want = !corpus && std::strcmp(argv[i + 2], "accept") == 0;
        std::vector<std::pair<std::string, nlohmann::json>> ms;
        bool entryOk = true;
        for (i += corpus ? 2 : 3; i < argc && std::strncmp(argv[i], "--", 2) != 0; i++) {
            std::vector<char> buf(1 << 16, 0);
            int r = oh_adapter_install_apk_with_manifest(argv[i], 100, buf.data(), static_cast<int>(buf.size()));
            if (r > 0) { buf.assign(r, 0); r = oh_adapter_install_apk_with_manifest(argv[i], 100, buf.data(), static_cast<int>(buf.size())); }
            auto j = nlohmann::json::parse(std::string(buf.data()), nullptr, false);
            if (r != 0 || j.is_discarded()) { entryOk = false; std::fprintf(stderr, "entry rc %d for %s\n", r, argv[i]); continue; }
            ms.emplace_back(argv[i], j);
        }
        std::fprintf(stderr, "--- %s %s\n", mode.c_str(), name.c_str());
        auto oldCheck = [](auto &m, auto &s, auto &a) { return oldv::AdapterCheckApkSet(m, s, a); };
        auto newOff = [](auto &m, auto &s, auto &a) { g_isolatedSwitch = false; return newv::AdapterCheckApkSet(m, s, a, hostFacts); };
        auto newOn = [](auto &m, auto &s, auto &a) { g_isolatedSwitch = true; return newv::AdapterCheckApkSet(m, s, a, hostFacts); };
        if (corpus) {
            if (!entryOk) { std::printf("FAIL  CORPUS entry failed for %s\n", name.c_str()); fails++; n++; continue; }
            const std::string o = decide<oldv::AdapterApkMember>(ms, oldCheck);
            const std::string f = decide<newv::AdapterApkMember>(ms, newOff);
            const std::string g = decide<newv::AdapterApkMember>(ms, newOn);
            corpusSets++;
            if (o == f && o == g) corpusSame++;
            else std::fprintf(stdout, "MISMATCH %s: main [%s] off [%s] on [%s]\n", name.c_str(), o.c_str(), f.c_str(), g.c_str());
            continue;
        }
        const bool got = entryOk && decide<newv::AdapterApkMember>(ms, newOn).rfind("ACCEPT", 0) == 0;
        const bool pass = entryOk && got == want;
        n++; if (!pass) fails++;
        std::printf("%s  ENTRY %s\n", pass ? "PASS" : "FAIL", name.c_str());
    }
    if (corpusSets > 0) {
        const bool pass = corpusSame == corpusSets;
        n++; if (!pass) fails++;
        std::printf("%s  CORPUS main and this head decide every real set alike (%zu/%zu)\n", pass ? "PASS" : "FAIL", corpusSame, corpusSets);
    }
    std::printf("RESULT %d/%d PASS\n", n - fails, n);
    return fails ? 1 : 0;
}
'''

# extract: ApkInstaller::ExtractNativeLibs, taken verbatim from apk_installer.cpp, over a fake minizip whose "APK" is a
# text file of entries "name<TAB>content<TAB>fault" (fault: info | open | read | crc; a line "!next" makes the
# directory walk fail after the entries before it).  Review r2: any entry that cannot be read, written or verified
# fails the extraction instead of a partial lib/<abi> reported as success.
FAKE_UNZIP = r'''#pragma once
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
typedef void *unzFile;
#define UNZ_OK 0
#define UNZ_END_OF_LIST_OF_FILE (-100)
#define UNZ_ERRNO (-1)
#define UNZ_BADZIPFILE (-103)
#define UNZ_CRCERROR (-105)
typedef struct { unsigned long uncompressed_size; } unz_file_info;
struct FakeEntry { std::string name, data, fault; };
struct FakeZip { std::vector<FakeEntry> e; size_t cur = 0, nextFailAt = (size_t)-1, readPos = 0; bool open = false; };
inline unzFile unzOpen(const char *p) {
    std::ifstream f(p); if (!f) return nullptr;
    FakeZip *z = new FakeZip; std::string line;
    while (std::getline(f, line)) {
        if (line == "!next") { z->nextFailAt = z->e.size(); continue; }
        std::istringstream s(line); FakeEntry x; std::getline(s, x.name, '\t'); std::getline(s, x.data, '\t'); std::getline(s, x.fault, '\t');
        z->e.push_back(x);
    }
    return z;
}
inline int unzGoToFirstFile(unzFile f) { FakeZip *z = (FakeZip *)f; z->cur = 0; return z->e.empty() ? UNZ_END_OF_LIST_OF_FILE : UNZ_OK; }
inline int unzGoToNextFile(unzFile f) {
    FakeZip *z = (FakeZip *)f;
    if (z->cur + 1 == z->nextFailAt) return UNZ_BADZIPFILE;
    if (++z->cur >= z->e.size()) return UNZ_END_OF_LIST_OF_FILE;
    return UNZ_OK;
}
inline int unzGetCurrentFileInfo(unzFile f, unz_file_info *i, char *name, unsigned long n, void *, unsigned long, char *, unsigned long) {
    FakeZip *z = (FakeZip *)f; const FakeEntry &x = z->e[z->cur];
    if (x.fault == "info") return UNZ_BADZIPFILE;
    std::snprintf(name, n, "%s", x.name.c_str()); i->uncompressed_size = x.data.size(); return UNZ_OK;
}
inline int unzOpenCurrentFile(unzFile f) {
    FakeZip *z = (FakeZip *)f; if (z->e[z->cur].fault == "open") return UNZ_BADZIPFILE;
    z->open = true; z->readPos = 0; return UNZ_OK;
}
inline int unzReadCurrentFile(unzFile f, void *buf, unsigned n) {
    FakeZip *z = (FakeZip *)f; const FakeEntry &x = z->e[z->cur];
    if (x.fault == "read" && z->readPos > 0) return UNZ_ERRNO;
    size_t k = std::min<size_t>(n, x.data.size() - z->readPos);
    std::memcpy(buf, x.data.data() + z->readPos, k); z->readPos += k;
    return (int)k;
}
inline int unzCloseCurrentFile(unzFile f) { FakeZip *z = (FakeZip *)f; z->open = false; return z->e[z->cur].fault == "crc" ? UNZ_CRCERROR : UNZ_OK; }
inline int unzClose(unzFile f) { delete (FakeZip *)f; return UNZ_OK; }
'''
EXTRACT_MAIN = r'''#include <algorithm>
#include <iterator>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <dirent.h>
#include <map>
#include <sys/stat.h>
#include "oh_adapter_log.h"
#include "fake_unzip.h"
#define EXTRACT_NS(ns) namespace ns { \
    namespace { constexpr size_t COPY_BUFFER_SIZE = 4; bool MkdirRecursive(const std::string &p, mode_t m) { mkdir(p.c_str(), m); return true; } } \
    class ApkInstaller { public: bool ExtractNativeLibs(const std::string &, const std::string &, const std::string &); };
EXTRACT_NS(oh_adapter)
@@EXTRACTED@@
}
EXTRACT_NS(main_version)
@@EXTRACTED_MAIN@@
}
// a directory's files and their contents and modes, as text
static std::string listing(const std::string &d) {
    std::map<std::string, std::string> m;
    if (DIR *dir = opendir(d.c_str())) {
        while (dirent *e = readdir(dir)) {
            const std::string n = e->d_name; if (n == "." || n == "..") continue;
            struct stat st{}; if (lstat((d + "/" + n).c_str(), &st) != 0) { m[n] = "unstatable"; continue; }
            // lstat: a library written elsewhere and symlinked in is not an extracted library (T107)
            if (S_ISLNK(st.st_mode)) { m[n] = "symlink"; continue; }
            // only a regular file's bytes: reading a directory throws in libstdc++ (Linux), reads nothing in libc++ (T107)
            std::string c;
            if (S_ISREG(st.st_mode)) { std::ifstream f(d + "/" + n, std::ios::binary); c.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()); }
            char mode[16]; std::snprintf(mode, sizeof mode, "%o", st.st_mode & 0777);
            m[n] = std::string(S_ISDIR(st.st_mode) ? "dir " : "") + mode + " " + c;
        }
        closedir(dir);
    }
    std::string s; for (auto &kv : m) s += kv.first + "=" + kv.second + ";";
    return s;
}
// argv: LINK dirRegular dirSymlink (CASE name apk dirHead dirMain dirStrict abi strict-accept|strict-refuse strict-files)...
//   LINK: a library symlinked into the directory never lists as the regular file it points to
//   switch off: this head with the plain ABI answers and extracts exactly as main's function does;
//   switch on: with "strict:<abi>" it answers as expected (every library of the ABI extracted byte-exact, 0755)
int main(int argc, char **argv) {
    int n = 0, fails = 0, i0 = 1;
    if (argc > 3 && std::strcmp(argv[1], "LINK") == 0) {
        const std::string reg = listing(argv[2]), lnk = listing(argv[3]);
        const bool ok = reg == "libx.so=755 X;" && lnk == "libx.so=symlink;";
        n++; if (!ok) fails++;
        std::printf("%s  EXTRACT a symlinked library is not a regular file\n", ok ? "PASS" : "FAIL");
        i0 = 4;
    }
    for (int i = i0; i + 8 < argc + 1 && std::strcmp(argv[i], "CASE") == 0; i += 9) {
        const std::string name = argv[i + 1], apk = argv[i + 2], dh = argv[i + 3], dm = argv[i + 4], ds = argv[i + 5], abi = argv[i + 6];
        const bool wantStrict = std::string(argv[i + 7]) == "strict-accept";
        const std::string files = argv[i + 8];
        std::fprintf(stderr, "--- EXTRACT %s\n", name.c_str());
        const bool h = oh_adapter::ApkInstaller().ExtractNativeLibs(apk, dh, abi);
        const bool m = main_version::ApkInstaller().ExtractNativeLibs(apk, dm, abi);
        const bool off = h == m && listing(dh) == listing(dm);
        n++; if (!off) fails++;
        std::printf("%s  EXTRACT %s [switch off: as main]\n", off ? "PASS" : "FAIL", name.c_str());
        const bool s = oh_adapter::ApkInstaller().ExtractNativeLibs(apk, ds, "strict:" + abi);
        bool on = s == wantStrict;
        if (on && wantStrict) {
            std::string want; std::map<std::string, std::string> w; size_t p = 0;
            while (p < files.size()) {
                size_t e = files.find(',', p); if (e == std::string::npos) e = files.size();
                const std::string item = files.substr(p, e - p); p = e + 1;
                if (!item.empty()) w[item.substr(0, item.find('='))] = "755 " + item.substr(item.find('=') + 1);
            }
            for (auto &kv : w) want += kv.first + "=" + kv.second + ";";
            on = listing(ds) == want;
        }
        n++; if (!on) fails++;
        std::printf("%s  EXTRACT %s [strict]\n", on ? "PASS" : "FAIL", name.c_str());
    }
    std::printf("RESULT %d/%d PASS\n", n - fails, n);
    return fails ? 1 : 0;
}
'''
# (name, entries [(name, content, fault) | "!next"], accept?, expected files {name: content}, pre-made directories)
OK_LIBS = [("lib/arm64-v8a/liba.so", "AAAAAAAAAA", ""), ("classes.dex", "dex", ""), ("lib/arm64-v8a/libb.so", "BBBBBBB", ""),
           ("lib/armeabi-v7a/libc.so", "C", "")]
EXTRACT_CASES = [
    ("every library of the ABI extracted -> success", OK_LIBS, True, {"liba.so": "AAAAAAAAAA", "libb.so": "BBBBBBB"}, []),
    # each fault: switch off as on main (success, the rest extracted); strict: failure
    ("no library for the ABI -> success, nothing extracted", [("classes.dex", "dex", "")], True, {}, []),
    ("an entry header that cannot be read -> failure", OK_LIBS[:1] + [("classes.dex", "dex", "info")] + OK_LIBS[2:], False, {}, []),
    ("a library entry that cannot be opened -> failure", OK_LIBS[:2] + [("lib/arm64-v8a/libb.so", "BBBBBBB", "open")], False, {}, []),
    ("a library that cannot be created -> failure", OK_LIBS, False, {}, ["libb.so"]),
    ("a read error inside a library -> failure", OK_LIBS[:2] + [("lib/arm64-v8a/libb.so", "BBBBBBB", "read")], False, {}, []),
    ("a CRC error at a library's end -> failure", OK_LIBS[:2] + [("lib/arm64-v8a/libb.so", "BBBBBBB", "crc")], False, {}, []),
    ("the archive's directory walk failing midway -> failure", OK_LIBS[:1] + ["!next"] + OK_LIBS[1:], False, {}, []),
]

ANDROID = "http://schemas.android.com/apk/res/android"
RES = {"name": 0x01010003, "versionCode": 0x0101021B, "isolatedSplits": 0x0101054B, "isSplitRequired": 0x01010591,
       "requiredSplitTypes": 0x0101064E, "splitTypes": 0x0101064F, "isFeatureSplit": 0x0101055B}


def axml(path, package, split, children, mattrs_extra=(), resmap=True, shape=None, version_code=7):
    """Binary AndroidManifest.xml: <manifest package [split] versionCode ...extra> with `children`, a list of
    (element, [(attr, kind, value)], [grandchildren]) -- a synthetic TEST artifact, not an app (after hosttest-131
    gen_axml).  Attribute names: a RES name is android-namespaced (resource-mapped when resmap); "vendor:<name>" uses
    another namespace (its own pool string); "plain:<name>" has no namespace and its own pool string.  Kinds: str, int,
    bool, ref (resource reference, value hex), null (TYPE_NULL, value = data), rawstr (a raw string pool index given).
    shape: None (well formed), "no_root_end" (no </manifest>), "second_root" (a <queries/> after </manifest>),
    "stray_end" (a second </manifest> after the first, then an unclosed <queries>)."""
    strings, ids = [], {}

    def s(x, key=None):
        k = key or x
        if k not in ids:
            ids[k] = len(strings)
            strings.append(x)
        return ids[k]
    if resmap:
        for n in RES:
            s(n)
    for x in ("android", ANDROID, "manifest", "package", "split", "http://vendor", "queries", package) + ((split,) if split else ()):
        s(x)

    def walk(attrs):
        for a, kind, v in attrs:
            if a.startswith("vendor:"):
                s(a[7:], a)
            elif a.startswith("plain:"):
                s(a[6:], a)
            else:
                s(a)
            if kind == "str":
                s(v)

    def walk_children(ch):
        for el, attrs, sub in ch:
            s(el)
            walk(attrs)
            walk_children(sub)
    mattrs = [("versionCode", "int", str(version_code)), ("plain:package", "str", package)] + \
        ([("plain:split", "str", split)] if split else []) + list(mattrs_extra)
    walk(mattrs)
    walk_children(children)
    data = b"".join(struct.pack("<H", len(x)) + x.encode("utf-16le", "surrogatepass") + b"\0\0" for x in strings)
    offs, o = [], 0
    for x in strings:
        offs.append(o)
        o += 2 + len(x.encode("utf-16le", "surrogatepass")) + 2
    data += b"\0" * ((4 - len(data) % 4) % 4)
    start = 28 + 4 * len(strings)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, start + len(data), len(strings), 0, 0, start, 0) + \
        b"".join(struct.pack("<I", x) for x in offs) + data
    mapped = list(RES) if resmap else []
    rmap = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(mapped)) + b"".join(struct.pack("<I", RES[n]) for n in mapped)

    def node(t, body):
        return struct.pack("<HHIII", t, 16, 16 + len(body), 1, 0xFFFFFFFF) + body

    def start_el(name, attrs):
        a = b""
        for an, kind, v in attrs:
            if an.startswith("vendor:"):
                ns, nm = ids["http://vendor"], ids[an]
            elif an.startswith("plain:"):
                ns, nm = 0xFFFFFFFF, ids[an]
            else:
                ns, nm = (ids[ANDROID] if an in RES else 0xFFFFFFFF), ids[an]
            if kind == "int":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x10, int(v))
            elif kind == "bool":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x12, 0xFFFFFFFF if v == "true" else 0)
            elif kind == "null":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x00, int(v))
            elif kind == "ref":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x01, int(v, 16))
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
    tail = {None: end_el("manifest"), "no_root_end": b"", "second_root": end_el("manifest") + start_el("queries", []) + end_el("queries"),
            # a stray end, then a start that balances it: only the end-without-start check catches this one
            "stray_end": end_el("manifest") + end_el("manifest") + start_el("queries", [])}[shape]
    body = pool + rmap + node(0x0100, ns) + start_el("manifest", mattrs) + emit(children) + tail + node(0x0101, ns)
    Path(path).write_bytes(struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body)


APP = [("application", [], [])]
FACTS_CASES = [  # (name, split, extra manifest attrs, children, expected subset (None = absent) or "ERROR:<n>", resmap)
    ("android-namespaced booleans read", None, [("isolatedSplits", "bool", "true"), ("isSplitRequired", "bool", "true")], APP,
     {"isolatedSplits": True, "isSplitRequired": True, "isFeatureSplit": False}, True),
    ("integer-typed android:isolatedSplits=1 read true", None, [("isolatedSplits", "int", "1")], APP, {"isolatedSplits": True}, True),
    ("foreign-namespace isolatedSplits ignored", None, [("vendor:isolatedSplits", "bool", "true")], APP, {"isolatedSplits": False}, True),
    ("foreign-namespace isFeatureSplit ignored", "f1", [("vendor:isFeatureSplit", "bool", "true")], APP, {"isFeatureSplit": False}, True),
    ("unqualified isolatedSplits is not android:isolatedSplits", None, [("plain:isolatedSplits", "bool", "true")], APP,
     {"isolatedSplits": False}, True),
    ("requiredSplitTypes found without a resource-map entry", None, [("requiredSplitTypes", "str", "base__density")], APP,
     {"requiredSplitTypes": "base__density"}, False),
    ("reference-valued requiredSplitTypes coerced", None, [("requiredSplitTypes", "ref", "7f0b0001")], APP,
     {"requiredSplitTypes": "@2131427329"}, True),
    ("null-valued requiredSplitTypes kept as @null", None, [("requiredSplitTypes", "null", "1")], APP, {"requiredSplitTypes": "@null"}, True),
    ("empty splitTypes treated as absent", "f1", [("splitTypes", "str", "")], APP, {"splitTypes": None}, True),
    ("unqualified configForSplit=\"\" present", "config.en", [("plain:configForSplit", "str", "")], APP, {"configForSplit": ""}, True),
    ("vendor:configForSplit is not configForSplit", "config.en", [("vendor:configForSplit", "str", "f")], APP, {"configForSplit": None}, True),
    ("unqualified split name read", "config.en", [], APP, {"split": "config.en"}, True),
    ("first <uses-split> under the root", "f1", [], [("uses-split", [("name", "str", "f0")], []), ("uses-split", [("name", "str", "f9")], [])],
     {"usesSplit": "f0"}, True),
    ("<uses-split> without android:name", "f1", [], [("uses-split", [], [])], {"usesSplit": "", "usesSplitNoName": True}, True),
    ("<uses-split android:name=\"\"> keeps an empty name", "f1", [], [("uses-split", [("name", "str", "")], [])],
     {"usesSplit": "", "usesSplitNoName": None}, True),
    ("<uses-split> nested in <queries> ignored", "f1", [], [("queries", [], [("uses-split", [("name", "str", "f0")], [])])],
     {"usesSplit": None}, True),
    ("a <manifest> nested in <queries> is not read", None, [],
     [("queries", [], [("manifest", [("isolatedSplits", "bool", "true")], [])])], {"isolatedSplits": False}, True),
    ("lone surrogate in a needed value is BAD_TEXT", None, [("requiredSplitTypes", "str", "base\udc00")], APP, "ERROR:2", True),
    ("lone surrogate in an unneeded string is harmless", None, [("plain:label", "str", "x\udc00")], APP, {"isolatedSplits": False}, True),
    # the document's shape (review r2): the root must close, and be the only top-level element
    ("no </manifest> end tag is MALFORMED_AXML", None, [("isolatedSplits", "bool", "true")], APP, "ERROR:1", True, "no_root_end"),
    ("a second top-level element is MALFORMED_AXML", None, [("isolatedSplits", "bool", "true")], APP, "ERROR:1", True, "second_root"),
    ("an end tag without its start is MALFORMED_AXML", None, [("isolatedSplits", "bool", "true")], APP, "ERROR:1", True, "stray_end"),
]

ENTRY_SETS = [  # (name, accept?, [(split or None, [extra manifest attrs], children)])
    ("GMS-shaped isolated set through the C entry -> accepted", True,
     [(None, [("isolatedSplits", "bool", "true"), ("requiredSplitTypes", "str", "base__density")], []),
      ("config.xxhdpi", [("splitTypes", "str", "base__density")], []), ("config.en", [], []),
      ("AdsDynamite_installtime", [("isFeatureSplit", "bool", "true"), ("splitTypes", "str", "AdsDynamite_installtime__module")], []),
      ("MapsDynamite_installtime", [("isFeatureSplit", "bool", "true"), ("splitTypes", "str", "MapsDynamite_installtime__module")], [])]),
    ("GMS-shaped set without config.xxhdpi through the C entry -> refused", False,
     [(None, [("isolatedSplits", "bool", "true"), ("requiredSplitTypes", "str", "base__density")], []), ("config.en", [], []),
      ("AdsDynamite_installtime", [("isFeatureSplit", "bool", "true"), ("splitTypes", "str", "AdsDynamite_installtime__module")], [])]),
    ("integer-typed android:isolatedSplits=1 with a missing dependency -> refused", False,
     [(None, [("isolatedSplits", "int", "1")], []), ("f1", [("isFeatureSplit", "bool", "true")], [("uses-split", [("name", "str", "nosuch")], [])])]),
    ("isolated config split with configForSplit=\"\" -> refused", False,
     [(None, [("isolatedSplits", "bool", "true")], []), ("config.en", [("plain:configForSplit", "str", "")], [])]),
    ("isolated base alone with isSplitRequired -> refused", False,
     [(None, [("isolatedSplits", "bool", "true"), ("isSplitRequired", "bool", "true")], [])]),
]

CHECKSET_CASES = 38 + 40 + 3
FACTS_CASES_N = len(FACTS_CASES) + 2


def native_run(argv, *, timeout, env=None):
    return subprocess.run(argv, capture_output=True, timeout=timeout, env=env)


def collect(res, name, r, expected=None):
    """Record a program's PASS/FAIL lines, fail closed: a non-zero exit its own FAIL lines do not explain, a missing
    RESULT line, a case count other than expected, or one name used twice each fail (a crash inside a case fails it)."""
    stdout = r.stdout.decode("utf-8") if isinstance(r.stdout, bytes) else r.stdout
    stderr = r.stderr.decode("utf-8") if isinstance(r.stderr, bytes) else r.stderr
    bad_boundary = r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029]|\r(?!\n)"
    valid_boundaries = not any(re.search(bad_boundary, stream) for stream in (stdout, stderr))
    stdout, stderr = stdout.replace("\r\n", "\n"), stderr.replace("\r\n", "\n")
    got = []
    before = set(res)
    for line in stdout.splitlines():
        if line.startswith(("PASS  ", "FAIL  ")):
            k = line[6:].split(" (got ")[0]
            if k in got or k in before:
                res["%s: case name used twice: %s" % (name, k)] = False
            res[k] = (res.get(k, True) if k in got else True) and line.startswith("PASS")
            got.append(k)
        elif line.startswith("MISMATCH "):
            print(line)
    m = re.search(r"^RESULT (\d+)/(\d+) PASS$", stdout, re.M)
    if not m:
        started = [l[4:] for l in stderr.splitlines() if l.startswith("--- ")]
        res[started[-1] if started else "%s ran to the end (rc %d)" % (name, r.returncode)] = False
        print(stderr[-1500:])
        return
    if int(m.group(2)) != len(got) or (expected is not None and len(got) != expected):
        print("%s: RESULT total %s, %d case lines, %s expected" % (name, m.group(2), len(got), expected))
        res["%s reported every case" % name] = False
    if r.returncode != 0 and all(res[k] for k in got):
        res["%s exit status (rc %d)" % (name, r.returncode)] = False
    passed = sum(res[k] for k in got)
    # The final native RESULT must be both unique and terminal.
    native_lines = stdout.splitlines()
    infra = re.search(r"(?m)^\s*INFRA\b", stdout + "\n" + stderr)
    # The entry probe reports the same negative status for a read error
    # and a parser failure. It cannot prove a reusable ordinary failure.
    ambiguous_entry = name == "entry" and re.search(r"(?m)^entry rc -\d+ for ", stderr)
    terminal = (valid_boundaries and not infra and not ambiguous_entry and native_lines[-1:] == [m.group()]
                and sum(line.startswith("RESULT") for line in native_lines) == 1)
    if (terminal and int(m.group(1)) == passed and int(m.group(2)) == len(got) == len(set(got))
            and (expected is None or len(got) == expected)
            and r.returncode == int(passed != len(got))):
        print(f"APK-CASE-RESULT {name} {r.returncode} RESULT {passed}/{len(got)} PASS {json.dumps(got)}")
    else:
        print(f"INFRA APK incomplete child result: {name} rc={r.returncode}")
        res["%s completed with a consistent exit" % name] = False


def extract(patch_text):
    added = "".join(l[1:] for l in patch_text.splitlines(True) if l.startswith("+") and not l.startswith("+++"))
    m = re.search(r"^enum class AdapterJsonType.*?^static bool AdapterCheckApkSet\(.*?^\}\n", added, re.S | re.M)
    return added, (m.group(0) if m else None)


def git_show(tree, rev, path):
    r = subprocess.run(["git", "-C", str(ROOT), "show", "%s:%s" % (rev, path)], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def ref_rev(path):
    """the commit path's reference blob comes from, and the dir its vendored copy lives under"""
    rev = ORDINARY_PIN.get(path, MAIN)
    return rev, REF_REL_PIN.get(rev, REF_REL)


def main_blob(tree, path, res, pins=REF_SHA256):
    """path's reference bytes (main MAIN's, or its ORDINARY_PIN commit's): the vendored copy under tree/<its ref dir>,
    only when its sha256 is the pinned one (and, where ROOT has .git, when it equals `git show <rev>:path`); else None,
    which fails every comparison with it."""
    rev, rel = ref_rev(path)
    f = tree / rel / path
    data = f.read_bytes() if f.is_file() else None
    ok = data is not None and hashlib.sha256(data).hexdigest() == pins.get(path)
    res["REF %s vendored copy matches its pinned sha256" % path] = ok
    if (ROOT / ".git").exists():                   # a checkout (not a git archive tree): the copy is main's blob
        same = data is not None and git_show(tree, rev, path) == data
        res["REF %s vendored copy equals git show %s" % (path, rev[:8])] = same
        ok = ok and same
    return data if ok else None


def apk_c_entry_matches(reference, current):
    # Check byte parity outside the XUSER changes; the XUSER suite
    # exercises those additions through the real C entry.
    xuser_additions = (
        b'#include "apk_xuser_grant.h"\n',
        b'    const auto xuser = oh_adapter::CheckApkXuserGrant(path, manifest.packageName,\n'
        b'        manifest.splitName, manifest.usesPermissions);\n'
        b'    if (xuser.deniedReason != nullptr) {\n'
        b'        ENTRY_LOGW("XUSER_ACL_WITHHELD bundle=%{public}s split=%{public}s reason=%{public}s",\n'
        b'            manifest.packageName.c_str(), manifest.splitName.c_str(), xuser.deniedReason);\n'
        b'    }\n',
        b'        if (xuser.grant) {\n'
        b'            permsJson.push_back(nlohmann::json{{"name", oh_adapter::kCrossLocalAccounts},\n'
        b'                {"systemGrant", true}, {"acl", true}});\n'
        b'        }\n',
    )
    log_with_xuser = (
        b'                   permsJson.size(), st.declared, st.unmapped, st.aboveNormal, st.acl + xuser.grant, st.duplicates,\n'
    )
    log_without_xuser = (
        b'                   mapped.size(), st.declared, st.unmapped, st.aboveNormal, st.acl, st.duplicates,\n'
    )
    if reference is None or any(current.count(piece) != 1 for piece in (*xuser_additions, log_with_xuser)):
        return False
    current = current.replace(log_with_xuser, log_without_xuser, 1)
    for addition in xuser_additions:
        current = current.replace(addition, b"", 1)

    current = current.replace(b'#include <algorithm>\n', b'', 1)
    # Inline the moved helper for comparison with the pinned base entry.
    # Normalize only the feature-specific additions and guards.
    helper_signature = (
        b"static nlohmann::json BuildAbilities(const std::string &path,\n"
        b"    const oh_adapter::ApkManifestParser::ManifestData &manifest, bool pageEnabled = false)\n"
        b"{\n"
    )
    helper_start = current.find(helper_signature)
    helper_body = helper_start + len(helper_signature)
    helper_end = current.find(b"    return abilitiesJson;\n}\n\n", helper_body)
    call = b'    j["abilities"] = BuildAbilities(readPath, manifest, pageEnabled);\n'
    if not 0 <= helper_start < helper_body < helper_end or current.count(call) != 1:
        return False
    helper = current[helper_body:helper_end]
    current = current[:helper_start] + current[helper_end + len(b"    return abilitiesJson;\n}\n\n"):]
    splash_start = b"""    // entry.hap materializes only the base APK's starting-window resources.
    oh_adapter::SplashPlan splashPlan;
    if (manifest.splitName.empty()) {
        try {
            oh_adapter::ApkInstaller::BuildSplashPlan(path, manifest, splashPlan);
        } catch (...) {
            splashPlan = oh_adapter::SplashPlan();
            ENTRY_LOGW("[Splash] BuildSplashPlan threw; abilities get no splash ids");
        }
    }
"""
    pinned_splash_start = b"""    // Starting-window plan: per-Activity theme resolution + the resource ids
    // the installd-side HAP synthesis assigns for the same APK (pure function
    // of the manifest, so both sides agree without talking to each other).
    oh_adapter::SplashPlan splashPlan;
    try {
        oh_adapter::ApkInstaller::BuildSplashPlan(path, manifest, splashPlan);
    } catch (...) {
        splashPlan = oh_adapter::SplashPlan();
        ENTRY_LOGW("[Splash] BuildSplashPlan threw; abilities get no splash ids");
    }
"""
    additions = (
        b'        if (!ability.targetActivity.empty()) {\n'
        b'            a["targetActivity"] = ability.targetActivity;\n'
        b'        }\n'
        b'        if (ability.callerPermissionRequired) {\n'
        b'            a["callerPermissionRequired"] = *ability.callerPermissionRequired;\n'
        b'        }\n',
        b'        if (!manifest.splitName.empty()) {\n'
        b'            a["enabled"] = ability.enabled;\n'
        b'            if (ability.targetUnresolved) a["targetUnresolved"] = true;\n'
        b'            a["exportedDeclared"] = ability.exportedDeclared;\n'
        b'            a["hasIntentFilters"] = std::any_of(ability.intentFilters.begin(), ability.intentFilters.end(),\n'
        b'                [](const auto &filter) {\n'
        b'                    return std::any_of(filter.actions.begin(), filter.actions.end(),\n'
        b'                        [](const auto &action) { return !action.empty(); });\n'
        b'                });\n'
        b'        }\n',
    )
    for addition in additions:
        helper = helper.replace(addition, b"", 1)
    helper = helper.replace(splash_start, pinned_splash_start, 1)
    helper = helper.replace(
        b"            // Android's home intent has neither an URI scheme nor a MIME type.\n"
        b"            if (hasMain && hasLauncher && (manifest.splitName.empty() || !filter.hasUriOrMimeConstraint)) {\n"
        b"                isMain = true;\n"
        b"            }\n", b"            if (hasMain && hasLauncher) isMain = true;\n", 1)
    helper = helper.replace(
        b"isMain = isMain && ability.enabled && (manifest.splitName.empty() || ability.exported);",
        b"isMain = isMain && ability.enabled;", 1)
    current = current.replace(call, helper + b'    j["abilities"] = abilitiesJson;\n', 1)
    current = current.replace(
        b'        if (manifest.isFeatureSplit && manifest.configForSplit.empty()) {\n'
        b'            s["abilities"] = BuildAbilities(readPath, manifest);\n'
        b'            if (manifest.filteredComponentMissingExported) s["filteredComponentMissingExported"] = true;\n'
        b'        }\n', b'', 1)
    current = current.replace(b'path and ABI fields (see the split branch below), plus abilities for feature splits.',
                              b'path and ABI fields (see the split branch below).', 1)
    current = current.replace(b'    if (!manifest.appEnabled) j["applicationEnabled"] = false;\n', b'', 1)
    current = current.replace(
        b'    if (manifest.appCallerPermissionRequired) j["applicationPermissionRequired"] = true;\n'
        b'    if (manifest.splitRequired) j["splitRequired"] = true;\n'
        b'    if (manifest.filteredComponentMissingExported) j["filteredComponentMissingExported"] = true;\n', b'', 1)
    marker = b"// V2 entry:"
    if marker in reference and marker in current:
        reference = reference[reference.index(marker):]
        current = current[current.index(marker):]
    return reference == current


def compile_(res, label, cmd):
    c = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if c.returncode != 0:
        print(c.stderr[-3000:])
        res["compile %s" % label] = False
        return False
    return True


def corpus_ok(corpus, res, dest, pin=CORPUS_SUMS_SHA256):
    """Copy the corpus's listed files into the private dir `dest`, each read once and verified from the bytes copied
    (T107); returns (dest, listed files) when SHA256SUMS is the pinned one and every listed file matches, (None, [])
    otherwise.  Everything later reads the copy, so the source dir changing after verification changes nothing.
    Unset: a named part skip (tool/tests/hostreq.py's contract: rc 0 with a SKIP line = parts not run), covered by a
    run with it set."""
    if not corpus:
        print("SKIP corpus: APK_SET_CORPUS not set (the 130 op6 trial-package manifests; cover: a run with it set)")
        return None, []
    dest, ok, n, listed = Path(dest), True, 0, []
    try:
        sums = (Path(corpus) / "SHA256SUMS").read_bytes()
    except OSError:
        sums = None
    pinned = sums is not None and hashlib.sha256(sums).hexdigest() == pin
    res["CORPUS SHA256SUMS is the pinned corpus (%s)" % pin[:8]] = pinned
    try:
        for line in (sums or b"").decode().splitlines():
            if not line.strip():
                continue
            want, rel = line.split(None, 1)
            rel = rel.strip().lstrip("*")
            while rel.startswith("./"):              # sha256sum over "." writes ./m/x.axml
                rel = rel[2:]
            n += 1
            if not rel or rel.startswith("/") or ".." in rel.split("/"):
                ok = False
                continue
            if Path(rel).name.startswith("._"):     # macOS AppleDouble metadata, not a member: never copied or read
                continue
            f = Path(corpus) / rel
            data = f.read_bytes() if f.is_file() and not f.is_symlink() else None
            ok = ok and data is not None and hashlib.sha256(data).hexdigest() == want
            if data is not None:
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                (dest / rel).write_bytes(data)
            listed.append(rel)
    except (OSError, ValueError):
        ok = False
    res["CORPUS SHA256SUMS verifies (%d files)" % n] = ok and n > 0
    # index.tsv is listed (so verified) and every row names a listed member: nothing unverified is read
    rows_ok = ok and "index.tsv" in listed
    if rows_ok:
        for line in (dest / "index.tsv").read_text().splitlines()[1:]:
            f = line.split("\t")[-1].strip()
            while f.startswith("./"):
                f = f[2:]
            rows_ok = rows_ok and f in listed
    res["CORPUS index.tsv listed and every row a verified member"] = rows_ok
    if ok and n > 0 and pinned and rows_ok:      # only verified files are used (a stray file, e.g. an AppleDouble
        return dest, sorted(listed)              # ._x.axml from a macOS tar, is never copied)
    return None, []


def trunc_member(corpus, files, pin=REAL_TRUNC):
    """The truncation case's real manifest in the verified copy: index.tsv's first row, when it is the pinned name and
    its bytes have the pinned sha256; else None (a drifted corpus is a named FAIL, not a puzzling TRUNC FAIL)."""
    rel, want = pin
    rows = [l.split("\t")[-1].strip() for l in (Path(corpus) / "index.tsv").read_text().splitlines()[1:2]]
    f = Path(corpus) / rel
    ok = rows == [rel] and rel in files and f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == want
    return f if ok else None


def corpus_appledouble_negative(res):
    """An AppleDouble ._a.axml beside the manifest -- even listed in SHA256SUMS, as sha256sum over "." on macOS lists
    it -- is never copied or read; the truncation member is still the manifest (#265)."""
    with tempfile.TemporaryDirectory() as td:
        src, dest = Path(td) / "src", Path(td) / "copy"
        (src / "m").mkdir(parents=True)
        dest.mkdir()
        (src / "m/a.axml").write_bytes(b"member a")
        (src / "m/._a.axml").write_bytes(b"\x00\x05\x16\x07" + bytes(159))
        (src / "index.tsv").write_text("pkg\tmember\tfile\np.a\tbase\tm/a.axml\n")
        sums = "".join("%s  ./%s\n" % (hashlib.sha256((src / r).read_bytes()).hexdigest(), r)
                       for r in ("index.tsv", "m/._a.axml", "m/a.axml"))
        (src / "SHA256SUMS").write_text(sums)
        root, files = corpus_ok(str(src), {}, dest, hashlib.sha256(sums.encode()).hexdigest())
        member = trunc_member(root, files, ("m/a.axml", hashlib.sha256(b"member a").hexdigest())) if root else None
        res["CORPUS an AppleDouble ._x.axml is never read; the truncation member is the manifest"] = (
            files == ["index.tsv", "m/a.axml"] and not (dest / "m/._a.axml").exists() and member == dest / "m/a.axml"
            and root is not None and trunc_member(root, files, ("m/a.axml", "0" * 64)) is None)


def corpus_copy_negative(res):
    """The source corpus edited after its verified copy was made (an index row swapped to an unlisted manifest, a
    member rewritten) changes nothing that is read later (T107, Codex light review of #265)."""
    with tempfile.TemporaryDirectory() as td:
        src, dest = Path(td) / "src", Path(td) / "copy"
        (src / "m").mkdir(parents=True)
        dest.mkdir()
        (src / "m/a.axml").write_bytes(b"member a")
        (src / "index.tsv").write_text("pkg\tmember\tfile\np.a\tbase\tm/a.axml\n")
        sums = "".join("%s  ./%s\n" % (hashlib.sha256((src / r).read_bytes()).hexdigest(), r) for r in ("index.tsv", "m/a.axml"))
        (src / "SHA256SUMS").write_text(sums)
        before = {r: (src / r).read_bytes() for r in ("index.tsv", "m/a.axml")}
        scratch = {}
        root, files = corpus_ok(str(src), scratch, dest, hashlib.sha256(sums.encode()).hexdigest())
        (src / "m/evil.axml").write_bytes(b"unlisted")
        (src / "index.tsv").write_text("pkg\tmember\tfile\np.a\tbase\tm/evil.axml\n")
        (src / "m/a.axml").write_bytes(b"rewritten")
        res["CORPUS a source edited after the verified copy changes nothing read later"] = (
            root == dest and files == ["index.tsv", "m/a.axml"] and all(v for v in scratch.values())
            and {r: (root / r).read_bytes() for r in files} == before and not (root / "m/evil.axml").exists())


def run(tree, corpus):
    """Compile and run every program from `tree`; returns {case: passed}."""
    res = {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "corpus").mkdir()
        corpus, corpus_files = corpus_ok(corpus, res, td / "corpus")   # from here on, the verified private copy only
        use_corpus = bool(corpus_files)
        (td / "stubs/hilog").mkdir(parents=True)
        (td / "stubs/oh_adapter_log.h").write_text(LOG_STUB)
        (td / "stubs/hilog/log.h").write_text("#pragma once\n")
        (td / "stubs/unzip.h").write_text(UNZIP_STUB)
        (td / "param_stub.h").write_text(PARAM_STUB)
        jni = tree / JNI
        inc = ["-I", str(td), "-I", str(td / "stubs"), "-I", str(jni), "-I", str(tree / JSON_INC)]
        base = ["-std=c++17", "-O0", "-w"]

        for p in ORDINARY:
            pin = ORDINARY_PIN.get(p, MAIN)
            reference, current = main_blob(tree, p, res), (tree / p).read_bytes()
            if p.endswith("/apk_manifest_parser.cpp") and reference:
                # This hook selects the authenticated view only inside shared-UID admission.
                # Compare the rest of the parser byte for byte with the pinned baseline.
                current = current.replace(b'#include "apk_read_view.h"', b'#include <unzip.h>')
                current = current.replace(b'oh_adapter::OpenApkInput(', b'unzOpen(')
            if p == JNI + "/axml_parser.cpp":
                current = re.sub(rb'^const char\* AxmlParser::getAttributeNamespace\(.*?^}\n\n',
                                 b'', current, count=1, flags=re.S | re.M)
            if p == JNI + "/axml_parser.h":
                current = current.replace(b'    const char* getAttributeNamespace(size_t i, size_t* outLen = nullptr) const;\n',
                                          b'', 1)
            if p.endswith("/oh_adapter_install_apk_c_entry.cpp"):
                # PAGE process admission is tested through the new C ABI; keep
                # this comparison of the legacy installer body against its pin.
                start = current.find(b"static std::string PageProcess(")
                end = current.find(b"static nlohmann::json BuildAbilities(", start)
                if 0 <= start < end:
                    current = current[:start] + current[end:]
                current = current.replace(b'#include "apk_page_process.h"\n', b"", 1)
                current = current.replace(
                    b"int oh_adapter::BuildApkManifestJson(const char* apkPath, const char* readPath, int userId,\n"
                    b"    char* outJsonBuf, int outJsonBufSize, bool pageEnabled, const char* pageGeneration)",
                    b'extern "C" int oh_adapter_install_apk_with_manifest(\n'
                    b"    const char* apkPath, int userId,\n"
                    b"    char* outJsonBuf, int outJsonBufSize)", 1)
                for call in (b"ApkManifestParser::Parse(", b"ApkInstaller::ScanNativeAbis(",
                             b"ApkInstaller::BuildSplashPlan("):
                    current = current.replace(call + b"readPath,", call + b"path,", 1)
                current = current.replace(b'        if (pageEnabled) a["process"] = PageProcess(manifest, ability);\n', b"", 1)
                current = current.replace(b'    if (pageGeneration) j["pageGeneration"] = pageGeneration;\n', b"", 1)
                current = current.replace(
                    b'extern "C" int oh_adapter_install_apk_with_manifest(\n'
                    b"    const char* apkPath, int userId, char* outJsonBuf, int outJsonBufSize)\n"
                    b"{\n    return oh_adapter::BuildApkManifestJson(apkPath, apkPath, userId, outJsonBuf, outJsonBufSize, false);\n"
                    b"}\n\n", b"", 1)
            if p == JNI + "/apk_manifest_parser.cpp":
                # Preserve the pinned parser comparison apart from the AOSP permission tag rule.
                # The split-entry test compiles these launcher-specific reads.
                current = re.sub(rb'// The binary XML attribute reader accepts integer.*?^}\n\n',
                                 b'', current, count=1, flags=re.S | re.M)
                current = current.replace(b'GetManifestBool(', b'GetBoolAttr(').replace(
                    b'ResValue declared;\n'
                    b'                    const bool nullValue = tree.getAttributeValue(idx, &declared) >= 0 && !HasManifestValue(declared);\n'
                    b'                    currentActivity.enabled = nullValue || GetBoolAttr(tree, idx, !outData.isFeatureSplit);',
                    b'currentActivity.enabled = GetBoolAttr(tree, idx, true);', 1)
                current = current.replace(b'    bool activityExportedDeclared = false;\n', b'', 1)
                current = current.replace(b'    bool otherExportedDeclared = false;\n', b'', 1)
                current = current.replace(
                    b'                outData.filteredComponentMissingExported |= !activityExportedDeclared && hasActions;\n',
                    b'', 1)
                current = current.replace(b'                otherExportedDeclared = false;\n', b'', 2)
                current = current.replace(
                    b'                    ResValue declared;\n'
                    b'                    otherExportedDeclared = tree.getAttributeValue(idx, &declared) >= 0 && HasManifestValue(declared);\n',
                    b'', 2)
                current = re.sub(rb'^                outData\.filteredComponentMissingExported \|=\n'
                                 rb'                    !otherExportedDeclared && [^;]+;\n',
                                 b'', current, count=2, flags=re.M)
                current = current.replace(
                    b'                outData.filteredComponentMissingExported |=\n'
                    b'                    !otherExportedDeclared && std::any_of(currentReceiver.intentFilters.begin(),\n'
                    b'                        currentReceiver.intentFilters.end(), [](const auto &filter) { return !filter.actions.empty(); });\n',
                    b'', 1)
                current = current.replace(b'constexpr uint32_t ATTR_SPLIT_REQUIRED    = 0x01010591;\n', b'', 1)
                current = current.replace(b'constexpr uint32_t ATTR_REQUIRED_SPLIT_TYPES = 0x0101064e;\n', b'', 1)
                current = re.sub(
                    rb'^                if \(\(idx = FindAttrByResId\(tree, ATTR_SPLIT_REQUIRED\)\) >= 0\) \{\n'
                    rb'.*?^                if \(\(idx = FindAttrByResId\(tree, ATTR_VERSION_CODE\)\) >= 0\) \{',
                    b'                if ((idx = FindAttrByResId(tree, ATTR_VERSION_CODE)) >= 0) {',
                    current, count=1, flags=re.S | re.M)
                current = re.sub(
                    rb'^                    ResValue target;\n.*?^                    }\n',
                    b'                    currentActivity.targetActivity = ResolveClassName(\n'
                    b'                        GetStringAttr(tree, idx), outData.packageName);\n',
                    current, count=1, flags=re.S | re.M)
                current = current.replace(
                    b'                if ((!outData.isFeatureSplit || elemName == "activity-alias") &&\n'
                    b'                    (idx = FindAttrByResId(tree, ATTR_TARGET_ACTIVITY)) >= 0) {',
                    b'                if ((idx = FindAttrByResId(tree, ATTR_TARGET_ACTIVITY)) >= 0) {', 1)
                for component in (b"Service", b"Receiver", b"Provider"):
                    current = current.replace(
                        b'                if (outData.isFeatureSplit && outData.configForSplit.empty() && current'
                        + component + b'.name.empty()) {\n                    return false;\n                }\n',
                        b'', 1)
                current = current.replace(
                    b'                if (outData.isFeatureSplit && outData.configForSplit.empty()) {\n'
                    b'                    ResValue value;\n'
                    b'                    if (idx < 0 || tree.getAttributeValue(idx, &value) < 0 || !HasManifestValue(value) ||\n'
                    b'                        (value.dataType == ResValue::TYPE_STRING && currentProvider.authorities.empty())) {\n'
                    b'                        return false;\n                    }\n                }\n', b'', 1)
                current = current.replace(b'#include <string_view>\n', b'', 1)
                current = current.replace(b'#include <algorithm>\n', b'', 1)
                current = re.sub(rb'^bool HasManifestValue\(.*?^}\n\n.*?^}\n\n',
                                 b'', current, count=1, flags=re.S | re.M)
                current = current.replace(
                    b'                if (stateStack.size() == 2 && (idx = FindAttrByResId(tree, ATTR_PERMISSION)) >= 0) {\n'
                    b'                    outData.appCallerPermissionRequired = RequiresCallerPermission(tree, idx).value_or(false);\n'
                    b'                }\n', b'', 1)
                current = current.replace(
                    b'                    currentActivity.callerPermissionRequired = RequiresCallerPermission(tree, idx);\n',
                    b'', 1)
                current = current.replace(
                    b'                    const std::string action = GetStringAttr(tree, idx);\n'
                    b'                    if (!outData.isFeatureSplit || !action.empty()) currentFilter.actions.push_back(action);',
                    b'                    currentFilter.actions.push_back(GetStringAttr(tree, idx));', 1)
                current = re.sub(
                    rb'^                        size_t nsLength = 0;\n.*?^                        }\n',
                    b'                        outData.isFeatureSplit = GetBoolAttr(tree, i, false);\n',
                    current, count=1, flags=re.S | re.M)
                current = current.replace(
                    b'                if (outData.isFeatureSplit && outData.configForSplit.empty() && currentActivity.name.empty()) {\n'
                    b'                    return false;\n'
                    b'                }\n', b'', 1)
                current = current.replace(b'    size_t ignoredFeatureElementDepth = 0;\n', b'', 1)
                current = current.replace(b'    bool applicationSeen = false;\n', b'', 1)
                current = current.replace(b'constexpr uint32_t ATTR_FEATURE_FLAG      = 0x0101068c;\n', b'', 1)
                current = re.sub(
                    rb'^            if \(outData\.isFeatureSplit && outData\.configForSplit\.empty\(\)\) \{\n'
                    rb'.*?^            }\n', b'', current, count=1, flags=re.S | re.M)
                current = current.replace(b'                if (stateStack.size() == 2) applicationSeen = true;\n', b'', 1)
                current = re.sub(rb'^            if \(ignoredFeatureElementDepth != 0\) continue;\n'
                                 rb'            if \(outData\.isFeatureSplit &&\n.*?^            }\n',
                                 b'', current, count=1, flags=re.S | re.M)
                current = re.sub(rb'^            if \(ignoredFeatureElementDepth != 0\) \{\n'
                                 rb'.*?^            }\n', b'', current, count=1, flags=re.S | re.M)
                current = current.replace(
                    b'                    ResValue value;\n'
                    b'                    currentFilter.hasUriOrMimeConstraint |=\n'
                    b'                        tree.getAttributeValue(idx, &value) >= 0 && HasManifestValue(value);\n',
                    b'', 2)
                current = current.replace(
                    b'                currentActivity.exportedDeclared = activityExportedDeclared;\n', b'', 1)
                current = current.replace(b'                activityExportedDeclared = false;\n', b'', 1)
                current = current.replace(
                    b'                    ResValue declared;\n'
                    b'                    activityExportedDeclared = tree.getAttributeValue(idx, &declared) >= 0 && HasManifestValue(declared);\n'
                    b'                    currentActivity.exported = outData.isFeatureSplit ? GetBoolAttr(tree, idx, false)\n'
                    b'                                                                      : GetBoolAttr(tree, idx, false);',
                    b'                    currentActivity.exported = GetBoolAttr(tree, idx, false);', 1)
                current = current.replace(
                    b'                const bool hasActions = std::any_of(currentActivity.intentFilters.begin(),\n'
                    b'                    currentActivity.intentFilters.end(), [](const auto &filter) {\n'
                    b'                        return !filter.actions.empty();\n'
                    b'                    });\n'
                    b'                if (!currentActivity.exported &&\n'
                    b'                    (outData.isFeatureSplit ? (!activityExportedDeclared && hasActions)\n'
                    b'                                            : !currentActivity.intentFilters.empty())) {',
                    b'                if (!currentActivity.intentFilters.empty() && !currentActivity.exported) {', 1)
                current = current.replace(
                    b'                if (stateStack.size() == 2 && (idx = FindAttrByResId(tree, ATTR_ENABLED)) >= 0) {\n'
                    b'                    ResValue value;\n'
                    b'                    outData.appEnabled = (tree.getAttributeValue(idx, &value) >= 0 && !HasManifestValue(value)) ||\n'
                    b'                        GetBoolAttr(tree, idx, false);\n'
                    b'                }\n', b'', 1)
                current = current.replace(
                    b'                if (outData.isFeatureSplit && outData.configForSplit.empty() && elemName == "activity-alias"\n'
                    b'                    && currentActivity.targetActivity.empty() && !currentActivity.targetUnresolved) {\n'
                    b'                    return false;\n'
                    b'                }\n', b'', 1)
                current = current.replace(
                    b'} else if (stateStack.size() == 2 && state == State::IN_MANIFEST &&\n'
                    b'                       (elemName == "uses-permission" || elemName == "uses-permission-sdk-23" ||\n'
                    b'                        elemName == "uses-permission-sdk-m")) {',
                    b'} else if (elemName == "uses-permission") {',
                    1,
                )
                current = current.replace(b'                currentActivity.isAlias = elemName == "activity-alias";\n', b"", 1)
                current = current.replace(
                    b"                if ((idx = FindAttrByResId(tree, ATTR_PROCESS)) >= 0) {\n"
                    b"                    currentActivity.hasProcessName = true;\n"
                    b"                    currentActivity.processName = GetStringAttr(tree, idx);\n"
                    b"                }\n", b"", 1)
            if p == JNI + "/apk_manifest_parser.h":
                current = current.replace(b'#include <optional>\n', b'', 1)
                current = current.replace(b'        bool targetUnresolved = false;\n', b'', 1)
                current = current.replace(b'        std::optional<bool> callerPermissionRequired;\n', b'', 1)
                current = current.replace(b'        bool appCallerPermissionRequired = false;\n', b'', 1)
                current = current.replace(b'        bool splitRequired = false;\n', b'', 1)
                current = current.replace(b'        bool filteredComponentMissingExported = false;\n', b'', 1)
                current = current.replace(b'        bool hasUriOrMimeConstraint = false;\n', b'', 1)
                current = current.replace(
                    b'        bool exportedDeclared = false; // explicit android:exported on activity or alias\n', b'', 1)
                current = current.replace(
                    b'        bool appEnabled = true;               // android:enabled on the base <application>\n', b'', 1)
                current = current.replace(
                    b"        bool isAlias = false;\n"
                    b"        std::string processName;       // Raw android:process, before inheritance or expansion.\n"
                    b"        bool hasProcessName = false;\n", b"", 1)
            matches = (apk_c_entry_matches(reference, current)
                       if p.endswith("/oh_adapter_install_apk_c_entry.cpp") else reference == current)
            res["SOURCE %s unchanged from %s" % (p, "main" if pin == MAIN else pin[:8])] = matches
        added, ext = extract((tree / PATCH).read_text())
        lines = [l.strip() for l in added.splitlines()]
        block = ['AdapterFactsFn adapterFactsFn = reinterpret_cast<AdapterFactsFn>(dlsym(handle, "oh_adapter_apk_isolated_facts"));',
                 "std::vector<const AdapterApkMember *> adapterSplits;", "std::string adapterPackageAbi;",
                 "if (!AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn)) {",
                 "return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;", "}"]
        at = [k for k in range(len(lines)) if lines[k:k + len(block)] == block]
        writes = [k for k, l in enumerate(lines) if "installd->CreateBundleDir(" in l]
        start = next((k for k, l in enumerate(lines) if l == "if (anyApk) {"), -1)
        ok = len(at) == 1 and bool(writes) and 0 <= start < at[0] < writes[0]
        if ok:
            between = lines[start + 1:writes[0]]
            first_check = lines[start + 1:at[0]]
            binding = "bind(view.path, view.bytes, view.size, -1);"
            rechecks = [i for i, line in enumerate(between)
                        if line.startswith("if (!AdapterParseMembers(bundlePaths")]
            written_before_check = any(
                any(call in line for call in ("AdapterPrivateApk(", "ChangeFileStatByParsedPaths(", "memfd_create("))
                for line in first_check
            )
            ok = not written_before_check and not any(l.startswith("#") for l in between) and \
                not any(l.startswith("return") and l != "return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;"
                        for l in first_check) and \
                sum("AdapterCheckApkSet(adapterMembers" in l for l in lines) == 3 and \
                len(rechecks) == 2 and binding in between and rechecks[0] < between.index(binding) < rechecks[1]
        res["ORDER the set check runs before the first CreateBundleDir"] = ok
        # native libraries (review r2): both extractions pass the strict-or-plain ABI; a strict base failure refuses
        want = ["const bool adapterStrictLibs = AdapterStrictLibs(adapterFactsFn);",
                "epLibs.cpuAbi = AdapterLibsAbiArg(primaryAbi, adapterStrictLibs);",
                "epSplitLibs.cpuAbi = AdapterLibsAbiArg(splitAbi, adapterStrictLibs);"]
        k = next((i for i, l in enumerate(lines) if l == "if (ec != ERR_OK && adapterStrictLibs) {"), -1)
        res["SOURCE strict native libraries: both extractions pass AdapterLibsAbiArg, a strict base failure refuses"] = \
            all(lines.count(w) == 1 for w in want) and k >= 0 and lines[k + 2] == "return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;"
        if not ext:
            res["extract AdapterCheckApkSet from the patch"] = False
            return res
        (td / "checkset_extract.inc").write_text(ext)
        main_patch = main_blob(tree, PATCH, res)
        _, main_ext = extract(main_patch.decode()) if main_patch else (None, None)
        if not main_ext:
            res["extract main's AdapterCheckApkSet"] = False
            return res
        (td / "checkset_main.inc").write_text(main_ext)

        # -- checkset --
        old131 = (Path(__file__).parent / "host_apk_set_131_cases.inc").read_text()
        (td / "checkset.cpp").write_text(CHECKSET_MAIN.replace("@@OLD131@@", old131))
        if compile_(res, "checkset", [CXX] + base + inc + [str(td / "checkset.cpp"), "-o", str(td / "checkset")]):
            collect(res, "checkset", native_run([str(td / "checkset")], timeout=120),
                    expected=CHECKSET_CASES)

        # -- facts (sanitized) --
        (td / "facts.cpp").write_text(FACTS_MAIN)
        if compile_(res, "facts", [CXX] + base + SAN + inc + [str(td / "facts.cpp"), str(jni / "apk_isolated_facts.cpp"), "-o", str(td / "facts")]):
            args = []
            for k, case in enumerate(FACTS_CASES):
                name, split, attrs, children, want, rmap = case[:6]
                f = td / ("f%d.axml" % k)
                axml(f, "p.a", split, children, attrs, resmap=rmap, shape=case[6] if len(case) > 6 else None)
                args += ["CASE", name, str(f), want if isinstance(want, str) else __import__("json").dumps(want)]
            full = td / "trunc.axml"
            axml(full, "p.a", "f1", [("uses-split", [("name", "str", "f0")], []), ("application", [], [])],
                 [("isolatedSplits", "bool", "true"), ("requiredSplitTypes", "str", "a,b"), ("plain:configForSplit", "str", "")])
            args += ["TRUNC", "every prefix and corrupted field of an isolated split's manifest", str(full)]
            if use_corpus:
                real = trunc_member(corpus, corpus_files)
                res["CORPUS the truncation case's manifest is index.tsv's first row %s, sha256 %s"
                    % (REAL_TRUNC[0], REAL_TRUNC[1][:8])] = real is not None
                if real:
                    args += ["TRUNC", "every prefix and corrupted field of a real manifest", str(real)]
            env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0")
            collect(res, "facts", native_run([str(td / "facts")] + args, timeout=1800, env=env),
                    expected=FACTS_CASES_N - (0 if use_corpus else 1))   # the real-manifest case runs with the corpus

        # -- entry: corpus identity and end-to-end fixtures --
        (td / "entry_main.cpp").write_text(ENTRY_MAIN)
        (td / "entry_stubs.cpp").write_text(ENTRY_STUBS)
        objs, ok = [], True
        for src, extra in [(td / "entry_main.cpp", []), (td / "entry_stubs.cpp", []), (jni / "oh_adapter_install_apk_c_entry.cpp", []),
                           (jni / "apk_manifest_parser.cpp", ["-DParse=ParseFromZip"]), (jni / "axml_parser.cpp", []),
                           (jni / "apk_isolated_facts.cpp", [])]:
            o = td / ("e_" + src.stem + ".o")
            ok = compile_(res, "entry " + src.name, [CXX] + base + ["-c"] + inc + extra + [str(src), "-o", str(o)]) and ok
            objs.append(str(o))
        if ok and compile_(res, "entry link", [CXX] + objs + ["-o", str(td / "entry")]):
            eargs = []
            for k, (name, want, members) in enumerate(ENTRY_SETS):
                eargs += ["--set", name, "accept" if want else "refuse"]
                for m, (split, attrs, children) in enumerate(members):
                    f = td / ("e%d_%d.axml" % (k, m))
                    axml(f, "com.google.android.gms", split, children or APP, attrs)
                    eargs.append(str(f))
            nsets = 0
            if use_corpus and (Path(corpus) / "index.tsv").exists():
                byPkg = {}
                for line in (Path(corpus) / "index.tsv").read_text().splitlines()[1:]:
                    pkg, member, f = line.split("\t")
                    byPkg.setdefault(pkg, []).append(str(Path(corpus) / f))
                for pkg, files in sorted(byPkg.items()):
                    eargs += ["--corpus", pkg] + files
                nsets = len(byPkg)
            if use_corpus:
                res["CORPUS present (APK_SET_CORPUS)"] = nsets >= 100
            collect(res, "entry", native_run([str(td / "entry")] + eargs, timeout=1800),
                    expected=len(ENTRY_SETS) + (1 if nsets else 0))
        # -- extract: ApkInstaller::ExtractNativeLibs verbatim over the fake minizip (sanitized) --
        src = (tree / JNI / "apk_installer.cpp").read_text()
        m = re.search(r"^bool ApkInstaller::ExtractNativeLibs\(.*?^\}\n", src, re.S | re.M)
        msrc = (main_blob(tree, JNI + "/apk_installer.cpp", res) or b"").decode()
        mm = re.search(r"^bool ApkInstaller::ExtractNativeLibs\(.*?^\}\n", msrc, re.S | re.M)
        if not m or not mm:
            res["extract ExtractNativeLibs from apk_installer.cpp (this head's and main's)"] = False
        else:
            (td / "stubs/fake_unzip.h").write_text(FAKE_UNZIP)
            (td / "extract.cpp").write_text(EXTRACT_MAIN.replace("@@EXTRACTED@@", m.group(0)).replace("@@EXTRACTED_MAIN@@", mm.group(0)))
            if compile_(res, "extract", [CXX] + base + SAN + ["-include", "cstring", "-I", str(td / "stubs"), str(td / "extract.cpp"), "-o", str(td / "extract")]):
                for d in ("lk_reg", "lk_link", "lk_target"):
                    (td / d).mkdir()
                for f in (td / "lk_reg/libx.so", td / "lk_target/libx.so"):
                    f.write_text("X")
                    f.chmod(0o755)
                (td / "lk_link/libx.so").symlink_to(td / "lk_target/libx.so")
                xargs = ["LINK", str(td / "lk_reg"), str(td / "lk_link")]
                for k, (name, entries, want, files, premade) in enumerate(EXTRACT_CASES):
                    apk = td / ("x%d.apk" % k)
                    apk.write_text("".join((e + "\n") if isinstance(e, str) else "%s\t%s\t%s\n" % e for e in entries))
                    dirs = [td / ("x%d_%s" % (k, w)) for w in ("head", "main", "strict")]
                    for lib in dirs:
                        lib.mkdir()
                        for d in premade:
                            (lib / d).mkdir()
                    xargs += ["CASE", name, str(apk)] + [str(d) for d in dirs] + ["arm64-v8a", "strict-accept" if want else "strict-refuse",
                              ",".join("%s=%s" % kv for kv in files.items())]
                env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0")
                collect(res, "extract", native_run([str(td / "extract")] + xargs, timeout=120, env=env),
                        expected=2 * len(EXTRACT_CASES) + 1)
        for prog in ("checkset", "facts", "entry", "extract"):
            if not (td / prog).exists():
                res["%s built" % prog] = False
    return res


# (name, file, pattern, replacement, the case that must fail)
INST = JNI + "/apk_installer.cpp"
FACTS = JNI + "/apk_isolated_facts.cpp"
SELF = "tool/tests/host_apk_set_test.py"    # a mutation of this file's own Python: run in a copy (self_mutant)
MUTATIONS = [
    ("base ability builder returns empty before splash plan", JNI + "/oh_adapter_install_apk_c_entry.cpp",
     "    // entry.hap materializes only the base APK's starting-window resources.",
     "    if (manifest.splitName.empty()) return nlohmann::json::array();\n"
     "    // entry.hap materializes only the base APK's starting-window resources.",
     "SOURCE %s/oh_adapter_install_apk_c_entry.cpp unchanged from 8afc40b3" % JNI),
    ("base ability builder uses empty local APK path", JNI + "/oh_adapter_install_apk_c_entry.cpp",
     "static nlohmann::json BuildAbilities(const std::string &path,\n"
     "    const oh_adapter::ApkManifestParser::ManifestData &manifest, bool pageEnabled = false)\n{\n",
     "static nlohmann::json BuildAbilities(const std::string &apkPath,\n"
     "    const oh_adapter::ApkManifestParser::ManifestData &manifest, bool pageEnabled = false)\n{\n"
     "    const std::string path;\n",
     "SOURCE %s/oh_adapter_install_apk_c_entry.cpp unchanged from 8afc40b3" % JNI),
    ("base ability splash background id cleared", JNI + "/oh_adapter_install_apk_c_entry.cpp",
     'a["splashBgColorId"]     = bgId;', 'a["splashBgColorId"]     = 0u;',
     "SOURCE %s/oh_adapter_install_apk_c_entry.cpp unchanged from 8afc40b3" % JNI),
    ("corpus: AppleDouble files read", SELF, "if Path(rel).name.startswith(\"._\"):", "if False:",
     "CORPUS an AppleDouble ._x.axml is never read; the truncation member is the manifest"),
    ("corpus: truncation member not pinned", SELF, "    return f if ok else No" "ne", "    return f",
     "CORPUS an AppleDouble ._x.axml is never read; the truncation member is the manifest"),
    ("vendored main copy edited (T107)", REF_REL + "/" + JNI + "/apk_manifest_parser.h",
     " * Parser for AndroidManifest.xml in AXML binary format inside APK files.",
     " * Parser for AndroidManifest.xml inside APK files.", "REF %s/apk_manifest_parser.h vendored copy matches its pinned sha256" % JNI),
    ("vendored T65 C-entry copy edited", REF_REL_PIN["8afc40b3b80f64d8883b79c0f6d69494d8490e77"] + "/" + JNI
     + "/oh_adapter_install_apk_c_entry.cpp", " * Stable C ABI entry point that libbms", " * C ABI entry point that libbms",
     "REF %s/oh_adapter_install_apk_c_entry.cpp vendored copy matches its pinned sha256" % JNI),
    ("extract: an unreadable header not counted", INST, "                complete = false;\n                continue;\n            }\n\n            std::string entryName",
     "                continue;\n            }\n\n            std::string entryName", "EXTRACT an entry header that cannot be read -> failure [strict]"),
    ("extract: an unopenable library not counted", INST, 'LOGW("ExtractNativeLibs: failed to open entry: %{public}s", entryName.c_str());\n                complete = false;',
     'LOGW("ExtractNativeLibs: failed to open entry: %{public}s", entryName.c_str());', "EXTRACT a library entry that cannot be opened -> failure [strict]"),
    ("extract: an uncreatable library not counted", INST, "                unzCloseCurrentFile(zip);\n                complete = false;",
     "                unzCloseCurrentFile(zip);", "EXTRACT a library that cannot be created -> failure [strict]"),
    ("extract: a read error not counted", INST, "            if (unzCloseCurrentFile(zip) != UNZ_OK || bytesRead < 0 || !out) {",
     "            if (unzCloseCurrentFile(zip) != UNZ_OK || !out) {", "EXTRACT a read error inside a library -> failure [strict]"),
    ("extract: a CRC error not counted", INST, "            if (unzCloseCurrentFile(zip) != UNZ_OK || bytesRead < 0 || !out) {",
     "            (void)unzCloseCurrentFile(zip);\n            if (bytesRead < 0 || !out) {", "EXTRACT a CRC error at a library's end -> failure [strict]"),
    ("extract: a failed directory walk not counted", INST, "    if (nextRc != UNZ_END_OF_LIST_OF_FILE) complete = false;", "",
     "EXTRACT the archive's directory walk failing midway -> failure [strict]"),
    ("extract: strict ignored", INST, "    if (strict && !complete) {", "    if (false) {", "EXTRACT a read error inside a library -> failure [strict]"),
    ("extract: strict always (switch off not as main)", INST, 'const bool strict = primaryAbiArg.rfind("strict:", 0) == 0;',
     "const bool strict = !primaryAbiArg.empty();", "EXTRACT a read error inside a library -> failure [switch off: as main]"),
    ("libbms: strict ignored when the switch is on", PATCH, "+    return AdapterIsolatedSplitsEnabled() && factsFn != nullptr;", "+    return false;",
     "LIBS switch on: libraries extracted strictly (strict:<abi>)"),
    ("libbms: strict applied when the switch is off", PATCH, "+    return AdapterIsolatedSplitsEnabled() && factsFn != nullptr;", "+    return factsFn != nullptr;",
     "LIBS switch off: libraries extracted as on main (plain ABI)"),
    ("libbms: a strict base failure only warns", PATCH, "+                        if (ec != ERR_OK && adapterStrictLibs) {", "+                        if (false) {",
     "SOURCE strict native libraries: both extractions pass AdapterLibsAbiArg, a strict base failure refuses"),
    ("libbms: the split extraction ignores strict", PATCH, "+                            epSplitLibs.cpuAbi = AdapterLibsAbiArg(splitAbi, adapterStrictLibs);",
     "+                            epSplitLibs.cpuAbi = splitAbi;", "SOURCE strict native libraries: both extractions pass AdapterLibsAbiArg, a strict base failure refuses"),
    ("facts: a second top-level element accepted", FACTS, "                if (depth == 1 && rootDone) return ApkFactsError::MALFORMED_AXML;   // a second top-level element\n",
     "", "FACTS a second top-level element is MALFORMED_AXML"),
    ("facts: an end without its start accepted", FACTS, "                if (depth == 0) return ApkFactsError::MALFORMED_AXML;   // an end without its start\n",
     "", "FACTS an end tag without its start is MALFORMED_AXML"),
    ("facts: an unclosed root accepted", FACTS, "        if (!rootDone || depth != 0) return ApkFactsError::MALFORMED_AXML;",
     "        if (!rootDone) return ApkFactsError::MALFORMED_AXML;", "FACTS no </manifest> end tag is MALFORMED_AXML"),
    ("facts: a truncated document read up to its end", FACTS, "        if (Rd32(data_ + 4) < 8 || Rd32(data_ + 4) > size_) return ApkFactsError::MALFORMED_AXML;\n        const size_t end = Rd32(data_ + 4);",
     "        const size_t end = std::min<size_t>(Rd32(data_ + 4), size_);", "TRUNC every prefix and corrupted field of an isolated split's manifest"),
    ("switch on by default", PATCH, "+    return OHOS::system::GetBoolParameter(ADAPTER_ISOLATED_SPLITS_PARAM, false);",
     "+    return true;", "SWITCHOFF isolated base + valid config split refused as #131"),
    ("switch-off refusal dropped", PATCH, "+    if (!isolatedOn && !splits.empty() && base->value(\"isolatedSplits\", false)) {",
     "+    if (false) {", "SWITCHOFF isolated base + valid config split refused as #131"),
    ("missing facts entry tolerated", PATCH, "+            if (declared || !splits.empty()) {\n+                LOG_E(BMS_TAG_INSTALLER, \"apk set: %{public}s: isolated-split support is on",
     "+            if (false) {\n+                LOG_E(BMS_TAG_INSTALLER, \"apk set: %{public}s: isolated-split support is on",
     "MIXED declared isolated set refused without facts entry"),
    ("only the member JSON decides isolation", PATCH, '+            isolated = declared || baseFacts.value("isolatedSplits", false);',
     "+            isolated = declared;", "EITHER isolated by the facts only, missing dependency -> refused"),
    ("every set treated as isolated", PATCH, '+            isolated = declared || baseFacts.value("isolatedSplits", false);',
     "+            isolated = true;", "EITHER not isolated by either reading -> #131 path, accepted"),
    ("base alone requirement not checked", PATCH, "+            if (AdapterBaseRequiresSplits(baseFacts)) {\n+                LOG_E(BMS_TAG_INSTALLER, \"apk set: INSTALL_FAILED_MISSING_SPLIT: Missing split for %{public}s: the \"",
     "+            if (false) {\n+                LOG_E(BMS_TAG_INSTALLER, \"apk set: INSTALL_FAILED_MISSING_SPLIT: Missing split for %{public}s: the \"",
     "BASEALONE isolated base with isSplitRequired -> refused"),
    ("unreadable isolated base tolerated", PATCH, "+        } else if (declared || hasFeatureSplits || splitRequired) {\n+            return false;", "+        } else if (false) {\n+            return false;",
     "FACTSERR isolated set with unreadable base facts -> refused"),
    ("required split types unchecked", PATCH, "+            if (provided.count(t) == 0) {", "+            if (false) {",
     "REAL GMS without config.xxhdpi (base__density unprovided) -> refused"),
    ("coverage without the isSplitRequired gate", PATCH, "+    if (AdapterBaseRequiresSplits(baseFacts)) {\n+        for (const auto &t : required) {",
     "+    if (true) {\n+        for (const auto &t : required) {", "ISO base requiring nothing: a feature's unprovided type not enforced -> accepted"),
    ("nameless uses-split ignored", PATCH, '+        if (j.value("usesSplitNoName", false)) {', "+        if (false) {",
     "ISO nameless uses-split on a config split -> refused"),
    ("missing dependency accepted", PATCH, "+        if (it == byName.end()) {", "+        if (it == byName.end()) { continue; }\n+        if (false) {",
     "ISO uses-split target missing -> refused"),
    ("dependency on a configuration split accepted", PATCH, "+        if (!isFeature(*it->second)) {", "+        if (false) {",
     "ISO configForSplit names a non-feature split -> refused"),
    ("no cycle check", PATCH, "+    for (const auto &e : byName) {  // the <uses-split> chain of every feature split ends at the base",
     "+    for (const auto &e : std::map<std::string, const nlohmann::json *>()) {", "ISO self-cycle f1 -> f1 -> refused"),
    ("readings may name a split differently", PATCH, '+        if (j.value("split", std::string("\\x01")) != sf.first) {',
     "+        if (false) {", "ISO split named differently by the two readings -> refused"),
    ("'.' is a valid split type", PATCH, '+    if (name.empty() || name == "." || name == ".." || name.size() > kMaxFileNameSize) {',
     "+    if (name.empty() || name.size() > kMaxFileNameSize) {", "ISO split type '.' -> refused"),
    ("trailing empty entries kept", PATCH, "+    while (!value.empty() && !entries.empty() && entries.back().empty()) {", "+    while (false) {",
     "ISO trailing comma in a type list (Java split drops it) -> accepted"),
    ("set check wrapped in a dead branch", PATCH,
     "+            if (!AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn)) {\n+                return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;\n+            }",
     "+            if (false) {\n+            if (!AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn)) {\n+                return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;\n+            }\n+            }",
     "ORDER the set check runs before the first CreateBundleDir"),
    ("early success before the set check", PATCH, "+            std::vector<const AdapterApkMember *> adapterSplits;",
     "+            return ERR_OK;\n+            std::vector<const AdapterApkMember *> adapterSplits;", "ORDER the set check runs before the first CreateBundleDir"),
    ("ordinary path edited", JNI + "/apk_manifest_parser.cpp", "#include \"apk_manifest_parser.h\"", "#include \"apk_manifest_parser.h\"\n// edited",
     "SOURCE %s/apk_manifest_parser.cpp unchanged from 3906495d" % JNI),
    ("facts: an unqualified lookup takes namespaced attributes", JNI + "/apk_isolated_facts.cpp",
     "            if (ns == nullptr ? a.ns != kNone : a.ns == kNone) continue;", "            if (ns != nullptr && a.ns == kNone) continue;",
     "FACTS vendor:configForSplit is not configForSplit"),
    ("facts: namespace URI not compared", JNI + "/apk_isolated_facts.cpp", "                if (!u.ok || u.s != ns) continue;",
     "                (void)u;", "FACTS foreign-namespace isFeatureSplit ignored"),
    ("facts: strict boolean type", JNI + "/apk_isolated_facts.cpp", "        return a != nullptr && a->type >= T_FIRST_INT && a->type <= T_LAST_INT && a->data != 0;",
     "        return a != nullptr && a->type == T_INT_BOOLEAN && a->data != 0;", "FACTS integer-typed android:isolatedSplits=1 read true"),
    ("facts: TYPE_NULL coerced to nothing", JNI + "/apk_isolated_facts.cpp", '    if (type == T_NULL) return "@null";', '    if (type == T_NULL) return "";',
     "FACTS null-valued requiredSplitTypes kept as @null"),
    ("facts: uses-split at any depth", JNI + "/apk_isolated_facts.cpp", '} else if (depth == 2 && name.ok && name.s == "uses-split" && !haveUsesSplit_) {',
     '} else if (name.ok && name.s == "uses-split" && !haveUsesSplit_) {', "FACTS <uses-split> nested in <queries> ignored"),
    ("facts: later <manifest> read", JNI + "/apk_isolated_facts.cpp", "                if (depth == 1 && !rootDone) {",
     '                if (name.ok && name.s == "manifest") {', "FACTS a <manifest> nested in <queries> is not read"),
    ("facts: lone surrogate accepted", JNI + "/apk_isolated_facts.cpp", "            } else if (c >= 0xDC00 && c <= 0xDFFF) {\n                return t;                     // lone low surrogate",
     "            } else if (false) {\n                return t;                     // lone low surrogate", "FACTS lone surrogate in a needed value is BAD_TEXT"),
    ("facts: attribute extent unchecked", JNI + "/apk_isolated_facts.cpp", "                if (attrSize < 20 || static_cast<size_t>(headerSize) + attrStart + static_cast<size_t>(attrCount) * attrSize >\n                    chunkSize) {",
     "                if (false) {", "TRUNC every prefix and corrupted field of an isolated split's manifest"),
    ("facts: string length unchecked", JNI + "/apk_isolated_facts.cpp", "        if (len > Left(p) / 2) return t;", "        (void)0;",
     "TRUNC every prefix and corrupted field of an isolated split's manifest"),
    ("facts: string offset unchecked", JNI + "/apk_isolated_facts.cpp", "        if (off >= static_cast<size_t>(dataEnd_ - data_)) return t;", "        (void)0;",
     "TRUNC every prefix and corrupted field of an isolated split's manifest"),
]


def mutant_tree(td, f, a, b):
    """A tree holding what run() reads -- the patch, the jni sources (copies), the json headers (linked), this test's
    case include, the vendored main blobs -- with one file mutated; git (the cross-check of main's blobs) still reads
    the real repository."""
    t = td / "mt"
    (t / PATCH).parent.mkdir(parents=True)
    shutil.copy(ROOT / PATCH, t / PATCH)
    shutil.copytree(ROOT / JNI, t / JNI)
    (t / JSON_INC).parent.mkdir(parents=True)
    (t / JSON_INC).symlink_to(ROOT / JSON_INC)
    for rel in [REF_REL] + list(REF_REL_PIN.values()):
        shutil.copytree(ROOT / rel, t / rel)
    p = t / f
    p.write_text(p.read_text().replace(a, b, 1))
    return t


def ref_cross_check_negative(res):
    """A vendored copy that matches its pin but not `git show` (copy and pin edited together) is refused (T107).  Needs
    .git: without it a named part skip, covered by a run in a checkout."""
    if not (ROOT / ".git").exists():
        print("SKIP git cross-check: no .git (a git archive tree); cover: the test run in a checkout")
        return
    path = JNI + "/apk_manifest_parser.h"      # a main-pinned (e153c60e) copy under REF_REL
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / REF_REL / path).parent.mkdir(parents=True)
        data = (ROOT / REF_REL / path).read_bytes() + b"// edited\n"
        (t / REF_REL / path).write_bytes(data)
        pins = dict(REF_SHA256, **{path: hashlib.sha256(data).hexdigest()})
        scratch = {}
        got = main_blob(t, path, scratch, pins)
    res["REF a copy matching its pin but not git show %s is refused" % MAIN[:8]] = (
        got is None and scratch.get("REF %s vendored copy matches its pinned sha256" % path) is True
        and scratch.get("REF %s vendored copy equals git show %s" % (path, MAIN[:8])) is False)


def selfchecks(res):
    ref_cross_check_negative(res)
    corpus_copy_negative(res)
    corpus_appledouble_negative(res)
    reference = b'// V2 entry: pinned implementation\n'
    include_only = b'#include "apk_xuser_grant.h"\n' + reference
    res["SOURCE C entry rejects xuser include without the xuser implementation"] = (
        not apk_c_entry_matches(reference, include_only)
    )


def self_mutant(n, a, b):
    """A mutation of this file: its copy with the edit runs --selfchecks; {case: passed} from its output."""
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "host_apk_set_test.py"
        f.write_text(Path(__file__).read_text().replace(a, b, 1))
        out = subprocess.run([sys.executable, "-B", str(f), "--selfchecks"], capture_output=True, text=True, timeout=300).stdout
    return {l[6:]: l.startswith("PASS") for l in out.splitlines() if l.startswith(("PASS  ", "FAIL  "))}


def main():
    if "--selfchecks" in sys.argv:
        res = {}
        selfchecks(res)
        for k, v in res.items():
            print("%s  %s" % ("PASS" if v else "FAIL", k))
        return 0 if res and all(res.values()) else 1
    res = run(ROOT, CORPUS)
    selfchecks(res)
    fails = [k for k, v in res.items() if not v]
    for k, v in res.items():
        print("%s  %s" % ("PASS" if v else "FAIL", k))
    print("passed=%d failed=%d" % (len(res) - len(fails), len(fails)))
    rc = 1 if fails or not res else 0
    if "--selftest-mutations" in sys.argv and rc == 0:
        bad = [(n, (ROOT / f).read_text().count(a)) for n, f, a, b, c in MUTATIONS if (ROOT / f).read_text().count(a) != 1]
        for n, c in bad:
            print("MUTATION BADPAT %s (matches %d, must be exactly 1)" % (n, c))
        survived = 0
        for n, f, a, b, c in MUTATIONS:
            if f == SELF:
                r = self_mutant(n, a, b)
            else:
                with tempfile.TemporaryDirectory() as td:
                    r = run(mutant_tree(Path(td), f, a, b), CORPUS)
            killed = r.get(c) is False
            print("MUTATION %s %s (case: %s)" % ("KILLED  " if killed else "SURVIVED", n, c))
            survived += 0 if killed else 1
        print("MUTATIONS total=%d survived=%d" % (len(MUTATIONS), survived))
        rc = 1 if bad or survived else 0
    print("host_apk_set_test: %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
