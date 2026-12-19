#!/usr/bin/env python3
"""Host test of T174: the bridge re-registers ServiceManagerProxy.getNativeServiceManager to OHServiceManager.

AOSP 17's ServiceManagerProxy constructor (ServiceManagerNative.asInterface, reflected by packers / hooking SDKs) calls the
private native getNativeServiceManager(), which libandroid_runtime binds to libbinder's getBackendUnifiedServiceManager():
outside setDefaultServiceManager, and on Bionic an endless WaitForProperty("servicemanager.ready") (C855: BabyBus x2).
core/jni/service_manager_proxy_bridge.cpp re-registers that native in the bridge's JNI_OnLoad table so it returns the
installed OHServiceManager, an IServiceManager.Stub: the proxy then resolves to the one Java router in-process.

(1) Behaviour, the real TU compiled against AOSP's own jni.h with a fake JNIEnv (ASan + UBSan when the toolchain links
    them): registration binds exactly android/os/ServiceManagerProxy.getNativeServiceManager ()Landroid/os/IBinder; once;
    the bound native returns the installed OHServiceManager object itself, and a new OHServiceManager (never null, never
    another IServiceManager, never anything from libbinder) when sServiceManager is null or not the router; a missing
    class / field / constructor / a failing RegisterNatives returns JNI_ERR, says so, and registers nothing.
(2) Static: the table entry is in kRegJNI, ungated, right after register_OHEnvironment; the TU is in compile_oh_bridge.sh's
    core sources; OhZygoteConnection initialises OHEnvironment (whose static initialiser loads oh_adapter_bridge, i.e. this
    JNI_OnLoad) and installs OHServiceManager before it launches ActivityThread; OHServiceManager extends
    IServiceManager.Stub and answers isDeclared false and getDeclaredInstances empty; AOSP's ServiceManagerProxy
    constructor does call getNativeServiceManager with that signature and sServiceManager has that type (AOSP tree).
--selftest-mutations: source mutations of the TU and the table; each must fail.  Needs a C++ compiler and an AOSP tree
(AOSP_ROOT or ~/aosp), else SKIP (77).
Run: python3 tool/tests/host_sm_proxy_bridge_test.py [--selftest-mutations]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
TU = ROOT / 'src/framework/app-bridge/core/jni/service_manager_proxy_bridge.cpp'
BRIDGE = ROOT / 'src/framework/app-bridge/core/jni/adapter_bridge.cpp'
COMPILE = ROOT / 'build/inner/app-bridge/compile_oh_bridge.sh'
ZYGOTE = ROOT / 'src/framework/zygote-x/java/OhZygoteConnection.java'
ENVJ = ROOT / 'src/framework/app-bridge/core/java/OHEnvironment.java'
ROUTER = ROOT / 'src/framework/app-bridge/core/java/OHServiceManager.java'
NAME = 'host_sm_proxy_bridge_test'


def aosp_root():
    for c in (os.environ.get('AOSP_ROOT'), os.path.expanduser('~/aosp'), os.path.expanduser('~/aosp')):
        if c and (Path(c) / 'libnativehelper/include_jni/jni.h').is_file():
            return Path(c)
    return None


LOG_H = r'''
#pragma once
extern int g_errors, g_warns;
void fake_log(char level, const char* fmt, ...);   // records the line, hilog's %{public} read as %
#define LOGE(fmt, ...) (g_errors++, fake_log('E', fmt, ##__VA_ARGS__))
#define LOGW(fmt, ...) (g_warns++, fake_log('W', fmt, ##__VA_ARGS__))
#define LOGI(fmt, ...) ((void)0)
'''

DRIVER = r'''
#include <jni.h>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
int g_errors = 0, g_warns = 0;
static std::string g_lastErr;
void fake_log(char level, const char* fmt, ...) {
    std::string f(fmt);
    for (size_t i; (i = f.find("%{public}")) != std::string::npos;) f.erase(i + 1, 8);
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    std::vsnprintf(buf, sizeof buf, f.c_str(), ap);
    va_end(ap);
    if (level == 'E') g_lastErr = buf;
    std::fprintf(stderr, "LOG%c %s\n", level, buf);
}
int register_ServiceManagerProxyBridge(JNIEnv* env);
extern int oh_sm_proxy_hook_failures;
static int g_pass = 0, g_fail = 0;
#define CHECK(c, m) do { if (c) g_pass++; else { g_fail++; std::printf("FAIL %s\n", m); } } while (0)

// Fake JVM: classes, objects and IDs are distinct addresses; what is missing is configurable.
struct Obj { std::string cls; Obj* binder = nullptr; };
static std::map<std::string, Obj*> g_classes;
// AOSP's ServiceManagerProxy.asBinder() answers its mRemote, a BinderProxy into libbinder: never to be handed out
static Obj g_stockRemote{"android/os/BinderProxy"};
static Obj g_router{"adapter/core/OHServiceManager"}, g_stock{"android/os/ServiceManagerProxy", &g_stockRemote};
static Obj g_customBinder{"android/os/Binder"}, g_custom{"some/CustomServiceManager", &g_customBinder};
static Obj g_customNoBinder{"some/CustomServiceManager"};
static char g_asBinderId;
static Obj* g_static = nullptr;              // ServiceManager.sServiceManager
static int g_newObjects = 0, g_pending = 0, g_registerCalls = 0, g_registerRc = 0;
static std::string g_regClass, g_regName, g_regSig;
static void* g_regFn = nullptr;
static bool g_noField = false, g_noCtor = false;
static char g_field, g_ctor;
static std::map<std::string, bool> g_missing;

static jclass JNICALL FindClass(JNIEnv*, const char* n) {
    if (g_missing[n]) { g_pending = 1; return nullptr; }
    auto& c = g_classes[n];
    if (!c) c = new Obj{std::string("class:") + n};
    return reinterpret_cast<jclass>(c);
}
static int g_failGlobalRef = 0;   // fail the Nth NewGlobalRef (1-based) with an OOM pending
static int g_globalRefs = 0;
static jobject JNICALL NewGlobalRef(JNIEnv*, jobject o) {
    if (++g_globalRefs == g_failGlobalRef) { g_pending = 1; return nullptr; }
    return o;
}
static void JNICALL DeleteRef(JNIEnv*, jobject) {}
static jboolean JNICALL ExceptionCheck(JNIEnv*) { return g_pending ? JNI_TRUE : JNI_FALSE; }
static void JNICALL ExceptionClear(JNIEnv*) { g_pending = 0; }
// A null class is a JNI usage error the real VM does not survive (CheckJNI aborts): so does the fake.
static void needClass(jclass c) { if (c == nullptr) { std::printf("FAIL JNI call with a null jclass\n"); std::fflush(stdout); std::abort(); } }
static jfieldID JNICALL GetStaticFieldID(JNIEnv*, jclass c, const char* n, const char* s) {
    needClass(c);
    bool ok = !g_noField && c == reinterpret_cast<jclass>(g_classes["android/os/ServiceManager"])
              && !strcmp(n, "sServiceManager") && !strcmp(s, "Landroid/os/IServiceManager;");
    if (!ok) { g_pending = 1; return nullptr; }
    return reinterpret_cast<jfieldID>(&g_field);
}
static jmethodID JNICALL GetMethodID(JNIEnv*, jclass c, const char* n, const char* s) {
    needClass(c);
    if (c == reinterpret_cast<jclass>(g_classes["android/os/IInterface"]) && !strcmp(n, "asBinder")
        && !strcmp(s, "()Landroid/os/IBinder;")) return reinterpret_cast<jmethodID>(&g_asBinderId);
    bool ok = !g_noCtor && c == reinterpret_cast<jclass>(g_classes["adapter/core/OHServiceManager"])
              && !strcmp(n, "<init>") && !strcmp(s, "()V");
    if (!ok) { g_pending = 1; return nullptr; }
    return reinterpret_cast<jmethodID>(&g_ctor);
}
static jobject JNICALL GetStaticObjectField(JNIEnv*, jclass, jfieldID f) {
    return f == reinterpret_cast<jfieldID>(&g_field) ? reinterpret_cast<jobject>(g_static) : nullptr;
}
static jboolean JNICALL IsInstanceOf(JNIEnv*, jobject o, jclass c) {
    const std::string& k = reinterpret_cast<Obj*>(o)->cls;
    return ((k == "adapter/core/OHServiceManager" || k == "android/os/ServiceManagerProxy")
            && c == reinterpret_cast<jclass>(g_classes[k])) ? JNI_TRUE : JNI_FALSE;
}
static jobject JNICALL CallObjectMethodV(JNIEnv*, jobject o, jmethodID m, va_list) {
    if (m != reinterpret_cast<jmethodID>(&g_asBinderId)) { std::printf("FAIL unexpected method call\n"); std::abort(); }
    return reinterpret_cast<jobject>(reinterpret_cast<Obj*>(o)->binder);
}
static jobject JNICALL NewObjectV(JNIEnv*, jclass c, jmethodID m, va_list) {
    if (c != reinterpret_cast<jclass>(g_classes["adapter/core/OHServiceManager"]) || m != reinterpret_cast<jmethodID>(&g_ctor))
        return nullptr;
    g_newObjects++;
    return reinterpret_cast<jobject>(new Obj{"adapter/core/OHServiceManager"});
}
static jint JNICALL RegisterNatives(JNIEnv*, jclass c, const JNINativeMethod* m, jint n) {
    needClass(c);
    g_registerCalls++;
    for (auto& kv : g_classes) if (reinterpret_cast<jclass>(kv.second) == c) g_regClass = kv.first;
    if (n == 1) { g_regName = m[0].name; g_regSig = m[0].signature; g_regFn = m[0].fnPtr; }
    else g_regName = "count " + std::to_string(n);
    if (g_registerRc) g_pending = 1;
    return g_registerRc;
}

static JNINativeInterface g_fns;
static JNIEnv* makeEnv() {
    static JNIEnv env;
    std::memset(&g_fns, 0, sizeof g_fns);   // anything not faked is null: a call to it crashes the test
    g_fns.FindClass = FindClass;
    g_fns.NewGlobalRef = NewGlobalRef;
    g_fns.DeleteLocalRef = DeleteRef;
    g_fns.DeleteGlobalRef = DeleteRef;
    g_fns.ExceptionCheck = ExceptionCheck;
    g_fns.ExceptionClear = ExceptionClear;
    g_fns.GetStaticFieldID = GetStaticFieldID;
    g_fns.GetMethodID = GetMethodID;
    g_fns.GetStaticObjectField = GetStaticObjectField;
    g_fns.IsInstanceOf = IsInstanceOf;
    g_fns.NewObjectV = NewObjectV;
    g_fns.CallObjectMethodV = CallObjectMethodV;
    g_fns.RegisterNatives = RegisterNatives;
    env.functions = &g_fns;
    return &env;
}
static void reset() {
    g_missing.clear(); g_noField = g_noCtor = false; g_registerRc = 0; g_registerCalls = 0; g_pending = 0;
    g_regClass = g_regName = g_regSig = ""; g_regFn = nullptr; g_errors = 0; g_warns = 0; g_newObjects = 0; g_lastErr = "";
    g_failGlobalRef = 0; g_globalRefs = 0;
}

int main() {
    JNIEnv* env = makeEnv();
    reset();
    CHECK(register_ServiceManagerProxyBridge(env) == JNI_OK, "registration: JNI_OK");
    CHECK(g_registerCalls == 1, "registration: one RegisterNatives call");
    CHECK(g_regClass == "android/os/ServiceManagerProxy", "registration: on android/os/ServiceManagerProxy");
    CHECK(g_regName == "getNativeServiceManager" && g_regSig == "()Landroid/os/IBinder;",
          "registration: getNativeServiceManager ()Landroid/os/IBinder;");
    CHECK(g_errors == 0 && g_pending == 0, "registration: no error, no pending exception");
    auto fn = reinterpret_cast<jobject (*)(JNIEnv*, jobject)>(g_regFn);
    CHECK(fn != nullptr, "registration: a native function");
    if (fn) {
        g_static = &g_router;
        jobject r = fn(env, nullptr);
        CHECK(r == reinterpret_cast<jobject>(&g_router) && g_newObjects == 0, "native: the installed OHServiceManager itself");
        g_static = nullptr;
        r = fn(env, nullptr);
        CHECK(r != nullptr && reinterpret_cast<Obj*>(r)->cls == "adapter/core/OHServiceManager" && g_newObjects == 1
              && g_errors == 1, "native: not installed -> a new OHServiceManager, said");
        g_static = &g_stock;
        r = fn(env, nullptr);
        CHECK(r != nullptr && r != reinterpret_cast<jobject>(&g_stockRemote)
              && reinterpret_cast<Obj*>(r)->cls == "adapter/core/OHServiceManager" && g_newObjects == 2
              && g_errors == 2, "native: AOSP's own ServiceManagerProxy installed -> the router (never its libbinder remote), said");
        g_static = &g_custom;
        r = fn(env, nullptr);
        CHECK(r == reinterpret_cast<jobject>(&g_customBinder) && g_newObjects == 2 && g_warns == 1,
              "native: another IServiceManager installed -> kept (its own binder), noted");
        g_static = &g_customNoBinder;
        r = fn(env, nullptr);
        CHECK(r != nullptr && reinterpret_cast<Obj*>(r)->cls == "adapter/core/OHServiceManager" && g_newObjects == 3
              && g_errors == 3, "native: another IServiceManager without a binder -> the router, said");
    }
    // every refusal: JNI_ERR, the one "hook NOT installed" line last, the counter up by one, nothing pending
    auto refused = [&](const char* what, bool registered_ok) {
        const int before = oh_sm_proxy_hook_failures;
        const bool ok = register_ServiceManagerProxyBridge(env) == JNI_ERR && g_pending == 0
                        && g_lastErr.find("ServiceManagerProxy hook NOT installed") != std::string::npos
                        && oh_sm_proxy_hook_failures == before + 1 && (registered_ok || g_registerCalls == 0);
        char m[200]; std::snprintf(m, sizeof m, "%s: JNI_ERR, 'hook NOT installed', counter +1, nothing pending", what);
        CHECK(ok, m);
    };
    const char* missing[] = {"android/os/ServiceManagerProxy", "android/os/ServiceManager", "adapter/core/OHServiceManager",
                             "android/os/IInterface"};
    for (const char* m : missing) {
        reset(); g_missing[m] = true;
        refused(m, false);
    }
    for (int n = 1; n <= 4; n++) {   // each of the four global-ref sites (ServiceManager, router, proxy, IInterface)
        reset(); g_failGlobalRef = n;
        char what[80]; std::snprintf(what, sizeof what, "NewGlobalRef #%d fails (OOM pending)", n);
        refused(what, false);
    }
    reset(); g_noField = true;
    refused("missing field", false);
    reset(); g_noCtor = true;
    refused("missing ctor", false);
    reset(); g_registerRc = JNI_ERR;
    refused("RegisterNatives fails", true);
    reset();
    const int before = oh_sm_proxy_hook_failures;
    CHECK(register_ServiceManagerProxyBridge(env) == JNI_OK && oh_sm_proxy_hook_failures == before && g_lastErr.empty(),
          "a successful registration: no 'NOT installed' line, counter unchanged");
    std::printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
'''


def static_checks(tu, bridge, aosp):
    fails = []

    def ok(c, what):
        if not c:
            fails.append(what)
    table = bridge[bridge.find('static const RegJNIRec kRegJNI[] = {'):]
    table = table[:table.find('};')]
    first_gate = table.find('#if')
    entry = table.find('{ "register_ServiceManagerProxyBridge",  register_ServiceManagerProxyBridge }')
    ok(0 <= table.find('register_OHEnvironment') < entry < first_gate,
       'kRegJNI: register_ServiceManagerProxyBridge right after register_OHEnvironment, before any #if (ungated)')
    ok('extern int register_ServiceManagerProxyBridge(JNIEnv*);' in bridge, 'adapter_bridge.cpp declares register_ServiceManagerProxyBridge')
    comp = COMPILE.read_text()
    srcs = comp[comp.find('SRCS=('):]
    srcs = srcs[:srcs.find('\n)\n')]
    ok('"$CORE/service_manager_proxy_bridge.cpp"' in srcs, 'compile_oh_bridge.sh: the TU is in the core SRCS (every build)')
    z = ZYGOTE.read_text()
    e, i, a = z.find('Class.forName("adapter.core.OHEnvironment")'), z.find('installed as sServiceManager'), z.find('"android.app.ActivityThread"')
    ok(0 <= e < i < a, 'OhZygoteConnection: OHEnvironment (loads the bridge) and OHServiceManager install before ActivityThread')
    ok('System.loadLibrary("oh_adapter_bridge");' in ENVJ.read_text(), 'OHEnvironment loads oh_adapter_bridge (this JNI_OnLoad)')
    r = ROUTER.read_text()
    ok('public final class OHServiceManager extends IServiceManager.Stub {' in r, 'OHServiceManager is an IServiceManager.Stub (a Binder)')
    ok(re.search(r'public boolean isDeclared\(String name\) throws RemoteException \{\s*return false;', r) is not None
       and re.search(r'public String\[\] getDeclaredInstances\(String iface\) throws RemoteException \{\s*return new String\[0\];', r) is not None,
       'OHServiceManager: isDeclared false, getDeclaredInstances empty')
    smn = (aosp / 'frameworks/base/core/java/android/os/ServiceManagerNative.java').read_text()
    ctor = smn[smn.find('public ServiceManagerProxy(IBinder remote) {'):][:400]
    ok('getNativeServiceManager()' in ctor and 'private native IBinder getNativeServiceManager();' in smn,
       'AOSP ServiceManagerProxy: its constructor calls private native IBinder getNativeServiceManager()')
    jni = (aosp / 'frameworks/base/core/jni/android_os_ServiceManagerNative.cpp').read_text()
    ok('{"getNativeServiceManager", "()Landroid/os/IBinder;",' in jni and '"android/os/ServiceManagerProxy"' in jni,
       'AOSP binds the same name / signature / class (the override replaces exactly it)')
    sm = (aosp / 'frameworks/base/core/java/android/os/ServiceManager.java').read_text()
    ok('private static IServiceManager sServiceManager;' in sm, 'AOSP ServiceManager.sServiceManager is an IServiceManager')
    return 11, fails


_SAN = {}


def sanitize_flags(cxx):
    if cxx in _SAN:
        return _SAN[cxx]
    flags = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all']
    ok = False
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'a.cpp'
        p.write_text('int main() { return 0; }\n')
        if subprocess.run([cxx] + flags + [str(p), '-o', str(Path(td) / 'a')], capture_output=True).returncode == 0:
            ok = subprocess.run([str(Path(td) / 'a')], capture_output=True).returncode == 0
    _SAN[cxx] = flags if ok else []
    print('sanitizers: %s' % (' '.join(flags) if ok else 'not available (plain build)'))
    return _SAN[cxx]


def run(tu, bridge, aosp, cxx):
    n, sf = static_checks(tu, bridge, aosp)
    lines = ['FAIL static: ' + f for f in sf]
    p, f = n - len(sf), len(sf)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'oh_adapter_log.h').write_text(LOG_H)
        (td / 'tu.cpp').write_text(tu)
        (td / 'driver.cpp').write_text(DRIVER)
        r = subprocess.run([cxx, '-std=c++17', '-g', '-I', str(td), '-I', str(aosp / 'libnativehelper/include_jni')]
                           + sanitize_flags(cxx) + [str(td / 'tu.cpp'), str(td / 'driver.cpp'), '-o', str(td / 't')],
                           capture_output=True, text=True)
        if r.returncode:
            return p, f + 1, lines + ['FAIL build: ' + r.stderr[-1200:]]
        r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, ASAN_OPTIONS='detect_leaks=0:exitcode=23'))
    lines += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    bp, bf = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1) or not m:
        bf += 1
        lines.append('FAIL behaviour rc=%d %s' % (r.returncode, (r.stderr.strip().splitlines() or [''])[-1][:200]))
    return p + bp, f + bf, lines


MUTATIONS = [
    ('TU', 'wrong method name', 'const char kProxyMethod[] = "getNativeServiceManager";', 'const char kProxyMethod[] = "getServiceManager";'),
    ('TU', 'wrong signature', 'const char kProxySig[] = "()Landroid/os/IBinder;";', 'const char kProxySig[] = "()Landroid/os/IServiceManager;";'),
    ('TU', 'wrong class', 'const char kProxyClass[] = "android/os/ServiceManagerProxy";', 'const char kProxyClass[] = "android/os/ServiceManagerNative";'),
    ('TU', 'returns whatever is installed', '    if (installed != nullptr && env->IsInstanceOf(installed, g_router)) {',
     '    if (installed != nullptr) {'),
    ('TU', 'keeps AOSP\'s own proxy', '    if (installed != nullptr && !env->IsInstanceOf(installed, g_stockProxy)) {',
     '    if (installed != nullptr) {'),
    ('TU', 'replaces a custom manager', '''        if (!threw && binder != nullptr) {''', '''        if (false) {'''),
    ('TU', 'refusal not counted', '    ++oh_sm_proxy_hook_failures;\n', ''),
    ('TU', 'refusal not said', '''    LOGE("ServiceManagerProxy hook NOT installed (%{public}s): a reflected ServiceManagerProxy would block in "''',
     '''    LOGE("ServiceManagerProxy registration refused (%{public}s): a reflected ServiceManagerProxy would block in "'''),
    ('TU', 'not installed -> null', '    if (installed != nullptr) env->DeleteLocalRef(installed);\n    return env->NewObject(g_router, g_routerCtor);',
     '    if (installed != nullptr) env->DeleteLocalRef(installed);\n    return nullptr;'),
    ('TU', 'binderless custom -> null', '''             "answering with a new OHServiceManager");
        return env->NewObject(g_router, g_routerCtor);''', '''             "answering with a new OHServiceManager");
        return nullptr;'''),
    ('TU', 'lookup failure leaves the exception pending', '    const bool pending = clearPending(env);\n    return result == nullptr || pending;',
     '    return result == nullptr || clearPending(env);'),
    ('TU', 'NewGlobalRef failure not checked', '''    if (lookupFailed(env, global)) {   // out of global references (OOM pending): cleared, then refused''',
     '''    if (false) {'''),
    ('TU', 'missing class not checked', '    if (g_serviceManager == nullptr || g_router == nullptr || proxy == nullptr || iface == nullptr) {',
     '    if (proxy == nullptr) {'),
    ('TU', 'pending exception left after a failed RegisterNatives',
     '    if (clearPending(env) || rc != JNI_OK) {',
     '    if (rc != JNI_OK) {'),
    ('TU', 'RegisterNatives failure ignored', '''        return hookNotInstalled("RegisterNatives failed");''', '''        clearPending(env);'''),
    ('BRIDGE', 'registration missing from the table', '''    { "register_ServiceManagerProxyBridge",  register_ServiceManagerProxyBridge },
''', ''),
    ('BRIDGE', 'registration gated', '''    { "register_ServiceManagerProxyBridge",  register_ServiceManagerProxyBridge },
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)''', '''#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    { "register_ServiceManagerProxyBridge",  register_ServiceManagerProxyBridge },'''),
]


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in TU or BRIDGE, as below
        tu, bridge = TU.read_text(), BRIDGE.read_text()
        for where, name, old, new in MUTATIONS:
            mutanchors.check(name, tu if where == 'TU' else bridge, old)
        mutanchors.done(len(MUTATIONS))
    aosp = aosp_root()
    cxx = shutil.which('clang++') or shutil.which('g++') or shutil.which('c++')
    if aosp is None or cxx is None:
        print('SKIP %s: %s' % (NAME, 'no AOSP tree (set AOSP_ROOT)' if aosp is None else 'no C++ compiler'))
        sys.exit(77)
    tu, bridge = TU.read_text(), BRIDGE.read_text()
    p, f, lines = run(tu, bridge, aosp, cxx)
    for l in lines:
        print(l)
    print('passed=%d failed=%d' % (p, f))
    rc = 0 if f == 0 else 1
    if '--selftest-mutations' in sys.argv and rc == 0:
        survived = 0
        for where, name, old, new in MUTATIONS:
            src = tu if where == 'TU' else bridge
            if src.count(old) != 1:
                print('MUTATION BROKEN   %s (text not unique: %d)' % (name, src.count(old)))
                survived += 1
                continue
            m = src.replace(old, new)
            mp, mf, ml = run(m if where == 'TU' else tu, m if where == 'BRIDGE' else bridge, aosp, cxx)
            if mf:
                print('MUTATION KILLED   %s  <- %s' % (name, next(l for l in ml if l.startswith('FAIL'))[:180]))
            else:
                survived += 1
                print('MUTATION SURVIVED %s' % name)
        print('mutations: %d of %d survived' % (survived, len(MUTATIONS)))
        rc = 1 if survived else rc
    print('%s: %s' % (NAME, 'PASS' if rc == 0 else 'FAIL'))
    sys.exit(rc)


if __name__ == '__main__':
    main()
