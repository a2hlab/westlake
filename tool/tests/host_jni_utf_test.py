#!/usr/bin/env python3
"""Host test of the BMS JNI string guards: package-manager/jni/jni_utf.h compiled with the JDK's jni.h against a fake
JNIEnv (only GetStringUTFChars / ReleaseStringUTFChars / NewStringUTF / ExceptionCheck filled in; the fake aborts on a
null jstring, as CheckJNI does), and a source audit of oh_bundle_mgr_client.cpp's entry points.

Covers: a normal argument (fetched once, released once with the same pointer, the call's answer returned); a null
jstring (never fetched, the call not made, the "unknown" answer returned, logged); a fetch that fails with an
exception pending (the call not made, nullptr returned, nothing created or released); the two-argument form (first
null: second never fetched; second null: first released; both: both released); and per entry point the client's own
unknown answer ("" / -1).  --selftest-mutations: each mutation must make the test fail.
Run: python3 tool/tests/host_jni_utf_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HDR = 'src/framework/app-bridge/package-manager/jni/jni_utf.h'
CPP = 'src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp'
APKJ = 'src/framework/app-bridge/package-manager/jni/apk_manifest_jni.cpp'


def jdk_include():
    import platform
    plat = ('darwin-arm64' if platform.machine() == 'arm64' else 'darwin-x86') if sys.platform == 'darwin' else 'linux-x86'
    for p in (os.environ.get('JAVA_HOME'), str(Path.home() / 'aosp/prebuilts/jdk/jdk21' / plat),
              str(Path.home() / 'aosp/prebuilts/jdk/jdk21' / plat), '~/aosp/prebuilts/jdk/jdk21/' + plat):
        if p and (Path(p) / 'include/jni.h').exists():
            return Path(p) / 'include'
    return None


DRIVER = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
static int g_logw = 0;
#define LOGW(...) (g_logw++)
#include "jni_utf.h"
using namespace oh_adapter;

static int n = 0, fails = 0;
static void check(bool ok, const char* what) { n++; if (!ok) { fails++; std::printf("FAIL  %s\n", what); } }

// the fake VM: strings are pointers into a table; a null jstring into GetStringUTFChars aborts (CheckJNI)
struct Fake { const char* text; } S_A{"com.a"}, S_B{"perm.x"};
static int n_gets = 0, rels = 0, news = 0, oom = 0; static bool pending = false;
static const char* lastRel = nullptr; static std::string lastNew; static bool relMismatch = false; static jstring lastRelStr = nullptr;
static const char* JNICALL fGet(JNIEnv*, jstring s, jboolean*) {
    if (s == nullptr) { std::printf("FAIL  GetStringUTFChars(null jstring): a JNI error (CheckJNI aborts)\n"); std::exit(1); }
    n_gets++;
    if (oom) { oom--; pending = true; return nullptr; }
    return reinterpret_cast<Fake*>(s)->text;
}
static void JNICALL fRel(JNIEnv*, jstring s, const char* c) {
    rels++; lastRel = c; lastRelStr = s;
    if (s == nullptr || reinterpret_cast<Fake*>(s)->text != c) relMismatch = true;   // released against another jstring
}
static jstring JNICALL fNew(JNIEnv*, const char* c) { news++; lastNew = c ? c : "(null)"; return reinterpret_cast<jstring>(&S_A); }
static jboolean JNICALL fExc(JNIEnv*) { return pending ? JNI_TRUE : JNI_FALSE; }
static void reset() { n_gets = rels = news = oom = 0; pending = false; lastRel = nullptr; lastNew.clear(); g_logw = 0; relMismatch = false; lastRelStr = nullptr; }

int main() {
    static JNINativeInterface_ tbl;
    std::memset(&tbl, 0, sizeof tbl);
    tbl.GetStringUTFChars = fGet; tbl.ReleaseStringUTFChars = fRel; tbl.NewStringUTF = fNew; tbl.ExceptionCheck = fExc;
    JNIEnv_ envs; envs.functions = &tbl; JNIEnv* env = &envs;
    jstring A = reinterpret_cast<jstring>(&S_A), B = reinterpret_cast<jstring>(&S_B);
    int calls = 0; std::string seen;

    // normal argument
    reset(); calls = 0;
    jstring r = JniStringCall(env, A, "t", "", [&](const char* s) { calls++; seen = s; return std::string("{json}"); });
    check(calls == 1 && seen == "com.a", "normal: the call made with the argument's chars");
    check(n_gets == 1 && rels == 1 && lastRel == S_A.text && lastRelStr == A && !relMismatch,
          "normal: fetched once, released once with the same pointer against the same jstring");
    check(news == 1 && lastNew == "{json}" && r != nullptr, "normal: the call's answer returned as a Java string");
    // null jstring
    reset(); calls = 0;
    r = JniStringCall(env, nullptr, "t", "", [&](const char*) { calls++; return std::string("x"); });
    check(calls == 0 && n_gets == 0 && rels == 0, "null jstring: never fetched, the call not made, nothing released");
    check(news == 1 && lastNew == "" && r != nullptr && g_logw == 1, "null jstring: the unknown answer \"\" returned, logged");
    reset();
    JniStringCall(env, nullptr, "t", "[]", [&](const char*) { calls++; return std::string("x"); });
    check(lastNew == "[]", "null jstring: the given unknown answer (\"[]\") returned");
    // fetch fails, exception pending
    reset(); calls = 0; oom = 1;
    r = JniStringCall(env, A, "t", "", [&](const char*) { calls++; return std::string("x"); });
    check(calls == 0 && r == nullptr && news == 0 && rels == 0, "fetch fails (exception pending): no call, nullptr returned, nothing created or released");
    // int form
    reset(); calls = 0;
    jint i = JniIntCall(env, A, "t", -1, [&](const char* s) { calls++; seen = s; return 10123; });
    check(i == 10123 && calls == 1 && rels == 1, "int: the call's answer, argument released");
    reset(); calls = 0;
    i = JniIntCall(env, nullptr, "t", -1, [&](const char*) { calls++; return 7; });
    check(i == -1 && calls == 0 && n_gets == 0 && g_logw == 1, "int, null jstring: -1, no call, logged");
    reset(); calls = 0; oom = 1;
    i = JniIntCall(env, A, "t", -1, [&](const char*) { calls++; return 7; });
    check(i == -1 && calls == 0 && g_logw == 0, "int, fetch fails: -1, no call, not logged as a null argument");
    // two arguments
    reset(); calls = 0;
    i = JniIntCall2(env, A, B, "t", -1, [&](const char* a, const char* b) { calls++; seen = std::string(a) + "|" + b; return 0; });
    check(i == 0 && calls == 1 && seen == "com.a|perm.x" && n_gets == 2 && rels == 2 && !relMismatch,
          "two: both fetched, the call made, each released against its own jstring");
    reset(); calls = 0;
    i = JniIntCall2(env, nullptr, B, "t", -1, [&](const char*, const char*) { calls++; return 0; });
    check(i == -1 && calls == 0 && n_gets == 0, "two, first null: -1, the second never fetched, no call");
    reset(); calls = 0;
    i = JniIntCall2(env, A, nullptr, "t", -1, [&](const char*, const char*) { calls++; return 0; });
    check(i == -1 && calls == 0 && n_gets == 1 && rels == 1 && lastRel == S_A.text && lastRelStr == A && !relMismatch,
          "two, second null: -1, no call, the first released against its jstring");
    reset(); calls = 0; oom = 1;
    i = JniIntCall2(env, A, B, "t", -1, [&](const char*, const char*) { calls++; return 0; });
    check(i == -1 && calls == 0 && rels == 0 && n_gets == 1, "two, first fetch fails: -1, nothing more fetched");
    std::printf("passed=%d failed=%d\n", n - fails, fails);
    return fails == 0 ? 0 : 1;
}
"""

APKJ_AUDITS = [
    ('jni_utf.h included right after oh_adapter_log.h', r'#include "oh_adapter_log\.h"[^\n]*\n#include "jni_utf\.h"'),
    ('manifest: the package name through JniUtf, null -> "" without a parse',
     r'oh_adapter::JniUtf p\(env, jPackageName\);\s*if \(p\.c_str\(\) == nullptr\) return oh_adapter::JniUnknownString\(env, "nativeParseApkManifestJson", ""\);\s*pkg = p\.c_str\(\);'),
    ('sysprop: the key through JniUtf, null -> ""',
     r'oh_adapter::JniUtf k\(env, jKey\);\s*if \(k\.c_str\(\) == nullptr\) return oh_adapter::JniUnknownString\(env, "nativeGetOhSystemProperty", ""\);'),
    ('sysprop: a null default is "", a failed default fetch returns at once',
     r'std::string def;\s*if \(jDefValue != nullptr\) \{\s*oh_adapter::JniUtf d\(env, jDefValue\);\s*if \(d\.c_str\(\) == nullptr\) return nullptr;\s*def = d\.c_str\(\);'),
]

ENTRIES = [
    ('nativeGetBundleInfo', r'JniStringCall\(env, bundleName, "nativeGetBundleInfo", "", \[flags\]\(const char\* name\) \{\s*return OHBundleMgrClient::getInstance\(\)\.getBundleInfo\(name, flags\);'),
    ('nativeGetApplicationInfo', r'JniStringCall\(env, bundleName, "nativeGetApplicationInfo", "", \[flags\]\(const char\* name\) \{\s*return OHBundleMgrClient::getInstance\(\)\.getApplicationInfo\(name, flags\);'),
    ('nativeQueryAbilityInfos', r'JniStringCall\(env, wantJson, "nativeQueryAbilityInfos", "", \[flags\]\(const char\* json\) \{\s*return OHBundleMgrClient::getInstance\(\)\.queryAbilityInfos\(json, flags\);'),
    ('nativeGetUidByBundleName', r'JniIntCall\(env, bundleName, "nativeGetUidByBundleName", -1, \[\]\(const char\* name\) \{\s*return static_cast<jint>\(OHBundleMgrClient::getInstance\(\)\.getUidByBundleName\(name\)\);'),
    ('nativeCheckPermission', r'JniIntCall2\(env, bundleName, permission, "nativeCheckPermission", -1, \[\]\(const char\* name, const char\* perm\) \{\s*return static_cast<jint>\(OHBundleMgrClient::getInstance\(\)\.checkPermission\(name, perm\)\);'),
]


def audit(root):
    out = []
    src = (root / CPP).read_text()
    for name, pat in ENTRIES:
        if not re.search(pat, src, re.S):
            out.append('FAIL audit %s: not routed through jni_utf.h with the client\'s unknown answer' % name)
    if 'GetStringUTFChars' in re.sub(r'//[^\n]*', '', src):
        out.append('FAIL audit: a raw GetStringUTFChars left in oh_bundle_mgr_client.cpp')
    if not re.search(r'#include "oh_adapter_log\.h"[^\n]*\n#include "jni_utf\.h"', src):
        out.append('FAIL audit: jni_utf.h not included right after oh_adapter_log.h')
    # the unknown answers are the client's own for an unknown bundle
    for pat, what in ((r'if \(!connect\(\)\) return -1;\s*// Constants::INVALID_UID', 'getUidByBundleName -1'),
                      (r'if \(!connect\(\)\) \{\s*LOGW\("queryAbilityInfos: BMS connect failed -- no answer"\);\s*return "";',
                       'queryAbilityInfos ""')):
        if not re.search(pat, src):
            out.append('FAIL audit: client unknown answer changed (%s)' % what)
    # apk_manifest_jni.cpp: the same guards (a failed fetch used to reach ReleaseStringUTFChars(.., nullptr))
    a = (root / APKJ).read_text()
    for what, pat in APKJ_AUDITS:
        if not re.search(pat, a, re.S):
            out.append('FAIL audit apk_manifest_jni: %s' % what)
    if re.search(r'(Get|Release)StringUTFChars', re.sub(r'//[^\n]*', '', a)):
        out.append('FAIL audit: a raw Get/ReleaseStringUTFChars left in apk_manifest_jni.cpp')
    return out


def run(root):
    fails = audit(root)
    passed = len(ENTRIES) + 4 + len(APKJ_AUDITS) + 1 - len(fails)
    inc = jdk_include()
    cxx = shutil.which('g++') or shutil.which('clang++')
    if inc is None or cxx is None:
        return fails + ['FAIL harness: no JDK include/jni.h (JAVA_HOME) or no C++ compiler'], passed
    plat = 'darwin' if sys.platform == 'darwin' else 'linux'
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'driver.cpp').write_text(DRIVER)
        r = subprocess.run([cxx, '-std=c++17', '-Wall', '-I', str((root / HDR).parent), '-I', str(inc), '-I', str(inc / plat),
                            str(td / 'driver.cpp'), '-o', str(td / 't')], capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL compile:\n' + r.stderr[-2000:]], passed
        r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL driver rc=%d %s' % (r.returncode, r.stdout[-300:]))
        return fails, passed + (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('null jstring fetched', HDR, 'chars_(s != nullptr ? env->GetStringUTFChars(s, nullptr) : nullptr) {}', 'chars_(env->GetStringUTFChars(s, nullptr)) {}'),
    ('release with the wrong jstring', HDR, '        if (chars_ != nullptr) env_->ReleaseStringUTFChars(s_, chars_);', '        if (chars_ != nullptr) env_->ReleaseStringUTFChars(nullptr, chars_);'),
    ('chars never released', HDR, '        if (chars_ != nullptr) env_->ReleaseStringUTFChars(s_, chars_);\n', ''),
    ('null argument still calls BMS', HDR, '    if (a.c_str() == nullptr) return JniUnknownString(env, what, unknown);\n', ''),
    ('pending exception answered', HDR, '    if (env->ExceptionCheck()) return nullptr;\n', ''),
    ('unknown answer ignored', HDR, '    return env->NewStringUTF(unknown);', '    return env->NewStringUTF("");'),
    ('null not logged', HDR, '    LOGW("%{public}s: null argument -> unknown answer", what);\n    return env->NewStringUTF(unknown);', '    return env->NewStringUTF(unknown);'),
    ('int null calls BMS', HDR, '        if (!env->ExceptionCheck()) LOGW("%{public}s: null argument -> unknown answer", what);\n        return unknown;\n    }\n    return f(a.c_str());',
     '        if (!env->ExceptionCheck()) LOGW("%{public}s: null argument -> unknown answer", what);\n    }\n    return f(a.c_str());'),
    ('second argument not checked', HDR, '    JniUtf b(env, arg2);\n    if (b.c_str() == nullptr) {', '    JniUtf b(env, arg2);\n    if (false) {'),
    ('second fetched before the first is checked', HDR, '    JniUtf a(env, arg1);\n    if (a.c_str() == nullptr) {', '    JniUtf a(env, arg1);\n    JniUtf b0(env, arg2);\n    if (a.c_str() == nullptr) {'),
    ('manifest: null name reaches std::string', APKJ, '        if (p.c_str() == nullptr) return oh_adapter::JniUnknownString(env, "nativeParseApkManifestJson", "");\n', ''),
    ('sysprop: failed default fetch continues', APKJ, '        if (d.c_str() == nullptr) return nullptr;\n', ''),
    ('sysprop: raw fetch and release back', APKJ, '    oh_adapter::JniUtf k(env, jKey);', '    const char* kc = env->GetStringUTFChars(jKey, nullptr); env->ReleaseStringUTFChars(jKey, kc);\n    oh_adapter::JniUtf k(env, jKey);'),
    ('bundle info unknown "[]"', CPP, '"nativeGetBundleInfo", "",', '"nativeGetBundleInfo", "[]",'),
    ('ability query unknown "[]"', CPP, '"nativeQueryAbilityInfos", "",', '"nativeQueryAbilityInfos", "[]",'),
    ('uid unknown 0', CPP, '"nativeGetUidByBundleName", -1,', '"nativeGetUidByBundleName", 0,'),
    ('permission unknown granted', CPP, '"nativeCheckPermission", -1,', '"nativeCheckPermission", 0,'),
]


def main():
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (HDR, CPP, APKJ):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                if any(x.startswith('FAIL compile') for x in f2):   # a broken driver proves nothing about the mutant
                    print('MUTATION COMPILE-ERROR %s (counted as a survivor)' % name)
                    survived += 1
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_jni_utf_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
