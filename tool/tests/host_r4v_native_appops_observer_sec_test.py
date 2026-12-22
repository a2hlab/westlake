#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + mutation tests for r4v:
  1. D2ObserverRuntime.requireUri wraps IllegalStateException from GmsPackageTrust.provider()
     into SecurityException (fail-closed; prevents uncaught ISE crashes in foreign callers like Chrome).
  2. Native Tier-A "appops" gating/mapping (appops_op_map.h) + OhNativeSmCreateService("appops")
     wiring + compile_oh_bridge.sh build/closure contracts (strict AccessTokenKit fail-closed parity).
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

D2_OBSERVER = "src/framework/app-bridge/contentprovider/java/D2ObserverRuntime.java"
OP_MAP = "src/framework/app-bridge/appops/jni/appops_op_map.h"
SM_PROVIDER = "src/framework/app-bridge/core/jni/oh_native_sm_provider.cpp"
APPOPS_ADAPTER = "src/framework/app-bridge/appops/jni/appops_service_adapter.cpp"
COMPILE_BRIDGE = "build/inner/app-bridge/compile_oh_bridge.sh"

JAVA_STUBS = {
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/Process.java": "package android.os; public class Process { public static int myUid() { return 20010999; } public static int myPid() { return 999; } }",
    "android/os/Binder.java": "package android.os; public class Binder implements IBinder { public static int uid = 20010999; public static int pid = 999; public static int getCallingUid() { return uid; } public static int getCallingPid() { return pid; } }",
    "android/os/SystemClock.java": "package android.os; public class SystemClock { public static long elapsedRealtime() { return 1000L; } }",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static final int USER_CURRENT = -2, USER_CURRENT_OR_SELF = -3; public static int getUserId(int u) { return u / 100000; } }",
    "android/net/Uri.java": "package android.net; public class Uri { private final String a; public Uri(String a) { this.a = a; } public String getAuthority() { return a; } }",
    "android/content/ContentResolver.java": "package android.content; public class ContentResolver { public static final int NOTIFY_SYNC_TO_NETWORK = 1; }",
    "android/database/IContentObserver.java": "package android.database; public interface IContentObserver {}",
    "android/content/IContentService.java": "package android.content; public interface IContentService { void notifyChange(android.net.Uri[] u, android.database.IContentObserver o, boolean s, int f, int user, int sdk, String pkg); class Stub { public static IContentService asInterface(android.os.IBinder b) { return null; } } }",
    "android/content/pm/ProviderInfo.java": "package android.content.pm; public class ProviderInfo { public String authority, name, packageName, readPermission, writePermission; public boolean exported = true, forceUriPermissions = false; public Object[] pathPermissions; }",
    "adapter/core/AdapterLog.java": "package adapter.core; public class AdapterLog { public static void i(String t, String m) {} public static void w(String t, String m) {} }",
    "adapter/core/GmsM403Flags.java": "package adapter.core; public class GmsM403Flags { public static boolean content() { return true; } }",
    "adapter/packagemanager/BmsInstallationIdentity.java": "package adapter.packagemanager; public class BmsInstallationIdentity { public final String packageName; public final int uid; public final long installTime, updateTime; public BmsInstallationIdentity(String p, int u) { packageName = p; uid = u; installTime = 1; updateTime = 1; } public void requireSame(BmsInstallationIdentity o) {} }",
    "adapter/packagemanager/PackageManagerAdapter.java": "package adapter.packagemanager; public class PackageManagerAdapter { public static BmsInstallationIdentity d2InstalledIdentity(String p) { return new BmsInstallationIdentity(p, 20010999); } }",
    "adapter/packagemanager/AndroidPackageResolver.java": "package adapter.packagemanager; public class AndroidPackageResolver { public static android.content.pm.ProviderInfo findCurrentDeclaredProvider(String a) { return null; } }",
    "adapter/packagemanager/GmsPackageTrust.java": """package adapter.packagemanager;
public class GmsPackageTrust {
    public static int mode = 0; // 0=throw ISE, 1=return false, 2=return true
    public static BmsInstallationIdentity currentIdentity(String p) { return new BmsInstallationIdentity(p, 20010053); }
    public static boolean signedCore(String p, int u) { return false; }
    public static boolean provider(BmsInstallationIdentity caller, BmsInstallationIdentity owner, boolean exported) {
        if (mode == 0) throw new IllegalStateException("UNKNOWN_BMS_CATALOGUE");
        return mode == 2;
    }
}
""",
    "adapter/packagemanager/GmsProviderDirectory.java": """package adapter.packagemanager;
public class GmsProviderDirectory {
    public static final class IncompleteProviderCatalogue extends IllegalStateException {}
    public static Resolved selected;
    public static boolean ordinaryAcquisition() { return true; }
    public static Resolved resolve(String a) { return selected; }
    public static Resolved requireResolved(String a) {
        if (selected == null) throw new SecurityException("missing");
        return selected;
    }
    public static class Resolved {
        public android.content.pm.ProviderInfo info = new android.content.pm.ProviderInfo();
        public BmsInstallationIdentity identity = new BmsInstallationIdentity("com.google.android.gms", 20010053);
        public void requireEnabledCurrent() {}
    }
}
""",
    "adapter/packagemanager/GmsSameUidProcesses.java": """package adapter.packagemanager;
import adapter.activity.D2ServiceRouter;
import java.util.*;
public class GmsSameUidProcesses {
    public static class Record {
        public BmsInstallationIdentity identity = new BmsInstallationIdentity("com.android.chrome", 20010999);
        public String process = "com.android.chrome";
        public String key(String k) { return k; }
        public D2ServiceRouter.Target target(String k) { return null; }
        public void requireCurrent() {}
    }
    public static Record own() { return new Record(); }
    public static List<Record> current() { return Collections.emptyList(); }
}
""",
    "adapter/activity/D2OperationPermission.java": "package adapter.activity; public class D2OperationPermission { public static boolean hasActiveAuthenticatedScope() { return false; } public static String authenticatedProviderPackage(String a) { return null; } public static String authenticatedPackage() { return null; } }",
    "adapter/activity/D2ServiceRouter.java": """package adapter.activity;
public class D2ServiceRouter {
    public static class App { public String packageName; public int uid; public App(String p, int u) { packageName = p; uid = u; } }
    public static class Peer { public int uid; public Peer(int u) { uid = u; } }
    public static class Target { public Target(App a, String k, String p, boolean e, String perm) {} }
    public static void requireOwner(Peer p, Target t) {}
}
""",
    "adapter/activity/D2HandleTransport.java": """package adapter.activity;
import java.io.IOException;
public interface D2HandleTransport<T> {
    enum Kind { OBSERVER }
    interface Registration {}
    interface Endpoint<T> { T handle(); void close(); }
    interface EndpointFactory<T> { Endpoint<T> open(D2ServiceRouter.App c, D2ServiceRouter.Peer p, String a); }
    interface Binding<T> extends AutoCloseable { boolean isAlive(); D2ServiceRouter.Peer peer(); T handle(); void close() throws IOException; }
    Registration register(Kind k, D2ServiceRouter.Target t, EndpointFactory<T> f) throws IOException;
    Binding<T> open(D2ServiceRouter.App a, Kind k, D2ServiceRouter.Target t, String act) throws IOException;
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.activity.D2HandleTransport;
import adapter.packagemanager.BmsInstallationIdentity;
public class GmsM403Runtime {
    public static class Session {
        public BmsInstallationIdentity identity = new BmsInstallationIdentity("com.android.chrome", 20010999);
        public int user = 20;
        public String process = "com.android.chrome";
        public void requireCurrent() {}
    }
    public static Session session() { return new Session(); }
    public static D2HandleTransport<android.os.IBinder> transport() { return null; }
}
""",
    "adapter/contentprovider/LiveCallbackTasks.java": """package adapter.contentprovider;
import java.util.function.Consumer;
public class LiveCallbackTasks {
    public static class Event { public String state; public boolean ownedThreadActive; }
    public LiveCallbackTasks(int a, int b, long c, long d, Consumer<Event> cb) {}
    public void submit(Object s, OwnSyncThreads.Work<Integer> w) {}
}
""",
    "adapter/contentprovider/OwnSyncThreads.java": """package adapter.contentprovider;
public class OwnSyncThreads {
    public interface Cancellation { void check(); }
    public static class Outcome<T> { public static <T> Outcome<T> completed(T v) { return new Outcome<>(); } public static <T> Outcome<T> failed(T v, Exception e) { return new Outcome<>(); } }
    public interface Work<T> { Outcome<T> run(Cancellation c) throws Exception; void cancel(Thread t); }
}
""",
    "adapter/contentprovider/GservicesProviderPolicy.java": "package adapter.contentprovider; public class GservicesProviderPolicy { public static final String GMS = \"com.google.android.gms\", GSF = \"com.google.android.gsf\", GSERVICES = \"com.google.android.gsf.gservices\", SETTINGS = \"com.google.settings\"; }",
    "adapter/contentprovider/ContentServiceAdapter.java": "package adapter.contentprovider; public class ContentServiceAdapter { public static ContentServiceAdapter getInstance() { return new ContentServiceAdapter(); } public android.os.IBinder asBinder() { return null; } }",
    "adapter/contentprovider/GmsProviderRuntime.java": """package adapter.contentprovider;
import adapter.packagemanager.*;
import android.content.pm.ProviderInfo;
public class GmsProviderRuntime {
    public static void requireObserverAccess(ProviderInfo i, boolean w) {}
    public static boolean isAdmittedCrossUidGservicesObserver(String a, BmsInstallationIdentity c, GmsProviderDirectory.Resolved o) { return false; }
    public static boolean isAdmittedCrossUidObserverPeer(BmsInstallationIdentity a, BmsInstallationIdentity b) { return false; }
}
""",
    "adapter/contentprovider/ObserverSecProbe.java": """package adapter.contentprovider;
import adapter.packagemanager.*;
import android.net.Uri;
public class ObserverSecProbe {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }
    public static void main(String[] args) {
        GmsProviderDirectory.selected = new GmsProviderDirectory.Resolved();
        GmsProviderDirectory.selected.info.authority = "com.google.android.gsf.gservices";
        GmsProviderDirectory.selected.info.exported = true;

        // 1. BMS catalogue unavailable (IllegalStateException) -> MUST convert to SecurityException, NOT ISE and NOT allow.
        GmsPackageTrust.mode = 0;
        boolean gotSec = false;
        try {
            D2ObserverRuntime.requireUri(new Uri("com.google.android.gsf.gservices"));
            throw new AssertionError("MUST NOT allow when GmsPackageTrust.provider throws IllegalStateException");
        } catch (SecurityException ok) {
            gotSec = true;
            check(ok.getCause() instanceof IllegalStateException, "cause preserved");
        } catch (IllegalStateException leaked) {
            throw new AssertionError("Uncaught IllegalStateException leaked (Chrome crash regression): " + leaked);
        }
        check(gotSec, "converted ISE to SecurityException");

        // 2. GmsPackageTrust.provider returns false -> MUST throw SecurityException.
        GmsPackageTrust.mode = 1;
        gotSec = false;
        try {
            D2ObserverRuntime.requireUri(new Uri("com.google.android.gsf.gservices"));
            throw new AssertionError("MUST NOT allow when provider() returns false");
        } catch (SecurityException ok) {
            gotSec = true;
        }
        check(gotSec, "denied when provider() returns false");

        // 3. Even if provider() returns true, non-admitted cross-UID authority STILL fails closed.
        GmsPackageTrust.mode = 2;
        gotSec = false;
        try {
            D2ObserverRuntime.requireUri(new Uri("com.google.android.gms.phenotype"));
            throw new AssertionError("MUST NOT allow non-admitted cross-UID observer delivery");
        } catch (SecurityException ok) {
            gotSec = true;
        }
        check(gotSec, "non-admitted cross-UID observer rejected");

        System.out.println("JAVA_OBSERVER_SEC_PASS");
    }
}
""",
}

CPP_HARNESS = r"""
#include <cassert>
#include <iostream>
#include <map>
#include <string>
#include <vector>

#include "appops_op_map.h"

using namespace adapter::appops;

int main() {
    std::vector<std::string> calls;
    std::map<std::string, int> states;

    auto verify = [&](int32_t uid, const std::string& pkg, const std::string& ohPerm) -> int {
        (void)uid; (void)pkg;
        calls.push_back(ohPerm);
        auto it = states.find(ohPerm);
        return it == states.end() ? -1 : it->second;
    };

    // 1. Non-permission audio/media ops -> MODE_ALLOWED without touching AccessTokenKit.
    calls.clear();
    assert(GateAppOp(28 /* OP_PLAY_AUDIO */, 20010100, "com.test", verify) == kModeAllowed);
    assert(GateAppOp(32 /* OP_TAKE_AUDIO_FOCUS */, 20010100, "com.test", verify) == kModeAllowed);
    assert(GateAppOp(36 /* OP_AUDIO_MEDIA_VOLUME */, 20010100, "com.test", verify) == kModeAllowed);
    assert(calls.empty());

    // 2. OP_RECORD_AUDIO (27) -> ohos.permission.MICROPHONE: granted / denied / unknown.
    states["ohos.permission.MICROPHONE"] = 0;
    calls.clear();
    assert(GateAppOp(27, 20010100, "com.test", verify) == kModeAllowed);
    assert(calls.size() == 1 && calls[0] == "ohos.permission.MICROPHONE");

    states["ohos.permission.MICROPHONE"] = -1;
    assert(GateAppOp(27, 20010100, "com.test", verify) == kModeIgnored);

    states["ohos.permission.MICROPHONE"] = -2;
    assert(GateAppOp(27, 20010100, "com.test", verify) == kModeErrored);

    // 3. OP_CAMERA (26) -> ohos.permission.CAMERA: denied & unknown fail closed.
    states["ohos.permission.CAMERA"] = -1;
    assert(GateAppOp(26, 20010100, "com.test", verify) == kModeIgnored);
    states["ohos.permission.CAMERA"] = -2;
    assert(GateAppOp(26, 20010100, "com.test", verify) == kModeErrored);
    states["ohos.permission.CAMERA"] = 0;
    assert(GateAppOp(26, 20010100, "com.test", verify) == kModeAllowed);

    // 4. OP_READ_EXTERNAL_STORAGE (59) requires BOTH READ_IMAGEVIDEO AND READ_AUDIO.
    states["ohos.permission.READ_IMAGEVIDEO"] = 0;
    states["ohos.permission.READ_AUDIO"] = -1;
    assert(GateAppOp(59, 20010100, "com.test", verify) == kModeIgnored);
    states["ohos.permission.READ_AUDIO"] = -2;
    assert(GateAppOp(59, 20010100, "com.test", verify) == kModeErrored);
    states["ohos.permission.READ_AUDIO"] = 0;
    assert(GateAppOp(59, 20010100, "com.test", verify) == kModeAllowed);

    // 5. Unmapped Android permission op (OP_SYSTEM_ALERT_WINDOW=24) -> pseudo perm, denied -> MODE_IGNORED.
    assert(GateAppOp(24, 20010100, "com.test", verify) == kModeIgnored);

    // 6. Negative / invalid op code -> MODE_ERRORED fail-closed.
    assert(GateAppOp(-1, 20010100, "com.test", verify) == kModeErrored);
    assert(GateAppOp(-42, 20010100, "com.test", verify) == kModeErrored);

    // 7. permissionToOpCode parity.
    assert(PermissionToOpCode("android.permission.CAMERA") == 26);
    assert(PermissionToOpCode("android.permission.RECORD_AUDIO") == 27);
    assert(PermissionToOpCode("android.permission.ACCESS_FINE_LOCATION") == 1);
    assert(PermissionToOpCode("android.permission.NONEXISTENT") == kAppOpNone);
    assert(PermissionToOpCode("") == kAppOpNone);

    std::cout << "CPP_APPOPS_MAP_PASS\n";
    return 0;
}
"""


def run_java_check(observer_text: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        out = Path(td) / "out"
        out.mkdir()
        for rel, body in JAVA_STUBS.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        obs = src / "adapter/contentprovider/D2ObserverRuntime.java"
        obs.parent.mkdir(parents=True, exist_ok=True)
        obs.write_text(observer_text)
        files = sorted(str(p) for p in src.rglob("*.java"))
        c = subprocess.run(["javac", "-d", str(out), *files], capture_output=True, text=True)
        if c.returncode != 0:
            return False, "javac failed: " + c.stderr
        r = subprocess.run(["java", "-cp", str(out), "adapter.contentprovider.ObserverSecProbe"],
                           capture_output=True, text=True)
        ok = r.returncode == 0 and "JAVA_OBSERVER_SEC_PASS" in r.stdout
        return ok, (r.stdout + r.stderr).strip()


def run_cpp_check(op_map_text: str) -> tuple[bool, str]:
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        raise RuntimeError("No host C++ compiler (g++/clang++) found")
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        (td_p / "appops_op_map.h").write_text(op_map_text)
        harness = td_p / "test_op_map.cpp"
        harness.write_text(CPP_HARNESS)
        exe = td_p / "test_op_map"
        c = subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-I", str(td_p),
                            str(harness), "-o", str(exe)], capture_output=True, text=True)
        if c.returncode != 0:
            return False, "c++ compile failed: " + c.stderr
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        ok = r.returncode == 0 and "CPP_APPOPS_MAP_PASS" in r.stdout
        return ok, (r.stdout + r.stderr).strip()


def run_wiring_check(sm_provider_text: str, appops_adapter_text: str, compile_bridge_text: str) -> tuple[bool, str]:
    checks = [
        ("sm_provider guards appops with OH_BRIDGE_MOD_APPOPS",
         "#ifdef OH_BRIDGE_MOD_APPOPS" in sm_provider_text and 'strcmp(name, "appops") == 0' in sm_provider_text),
        ("sm_provider takes ownership strong ref for appops",
         "AppOpsServiceAdapter::platformBinder()" in sm_provider_text),
        ("appops_service_adapter delegates to GateAppOp and VerifyOhAccessToken",
         "GateAppOp(" in appops_adapter_text and "VerifyOhAccessToken(" in appops_adapter_text),
        ("appops_service_adapter drives PrivacyKit accounting",
         "AddOhPermissionUsedRecord(" in appops_adapter_text
         and "StartOhUsingPermission(" in appops_adapter_text
         and "StopOhUsingPermission(" in appops_adapter_text),
        ("compile_oh_bridge compiles appops_service_adapter.cpp and links -lpermission",
         "appops_service_adapter.cpp" in compile_bridge_text and "-lpermission" in compile_bridge_text),
        ("compile_oh_bridge admits libpermission.so in DT_NEEDED closure",
         "|libpermission.so)" in compile_bridge_text),
        ("compile_oh_bridge includes APPOPS in oh_native_sm_provider.cpp gate",
         '*" APPOPS "*' in compile_bridge_text),
    ]
    for label, cond in checks:
        if not cond:
            return False, f"wiring check failed: {label}"
    return True, f"wiring OK ({len(checks)} checks)"


def main() -> int:
    obs_orig = (ROOT / D2_OBSERVER).read_text()
    op_map_orig = (ROOT / OP_MAP).read_text()
    sm_orig = (ROOT / SM_PROVIDER).read_text()
    adapter_orig = (ROOT / APPOPS_ADAPTER).read_text()
    compile_orig = (ROOT / COMPILE_BRIDGE).read_text()

    ok, msg = run_java_check(obs_orig)
    assert ok, f"Baseline Java check failed: {msg}"
    print(f"[PASS] baseline Java observer SecurityException wrap: {msg}")

    ok, msg = run_cpp_check(op_map_orig)
    assert ok, f"Baseline C++ appops map check failed: {msg}"
    print(f"[PASS] baseline C++ appops gating/mapping: {msg}")

    ok, msg = run_wiring_check(sm_orig, adapter_orig, compile_orig)
    assert ok, f"Baseline wiring check failed: {msg}"
    print(f"[PASS] baseline wiring/build contracts: {msg}")

    # Mutants — every single one MUST fail (KILLED).
    java_mutants = [
        ("M1_unwrap_provider_ise",
         '            } catch (IllegalStateException unavailable) {\n                throw new SecurityException("Observer provider permission UNKNOWN", unavailable);\n            }',
         '            } catch (IllegalStateException unavailable) {\n                throw unavailable;\n            }'),
        ("M2_allow_on_provider_ise",
         '            } catch (IllegalStateException unavailable) {\n                throw new SecurityException("Observer provider permission UNKNOWN", unavailable);\n            }',
         '            } catch (IllegalStateException unavailable) {\n                trustedProvider = true;\n            }'),
    ]
    for name, before, after in java_mutants:
        assert before in obs_orig, f"Anchor missing for {name}"
        m_ok, _ = run_java_check(obs_orig.replace(before, after, 1))
        assert not m_ok, f"Mutant {name} SURVIVED!"
        print(f"[KILLED] {name}")

    cpp_mutants = [
        ("M3_blanket_allow_gate",
         "if (r == -1) return kModeIgnored;",
         "if (r == -1) return kModeAllowed;"),
        ("M4_unknown_token_allow",
         "        if (r == -1) return kModeIgnored;\n        return kModeErrored;",
         "        if (r == -1) return kModeIgnored;\n        return kModeAllowed;"),
        ("M5_drop_read_storage_audio",
         'return {"ohos.permission.READ_IMAGEVIDEO", "ohos.permission.READ_AUDIO"};',
         'return {"ohos.permission.READ_IMAGEVIDEO"};'),
        ("M6_negative_op_allow",
         "if (code < 0) return kModeErrored;",
         "if (code < 0) return kModeAllowed;"),
    ]
    for name, before, after in cpp_mutants:
        assert before in op_map_orig, f"Anchor missing for {name}"
        m_ok, _ = run_cpp_check(op_map_orig.replace(before, after, 1))
        assert not m_ok, f"Mutant {name} SURVIVED!"
        print(f"[KILLED] {name}")

    # Wiring mutant
    anchor = 'strcmp(name, "appops") == 0'
    assert anchor in sm_orig, "Anchor missing for M7_drop_native_sm_appops"
    m_ok, _ = run_wiring_check(sm_orig.replace(anchor, "false", 1), adapter_orig, compile_orig)
    assert not m_ok, "Mutant M7_drop_native_sm_appops SURVIVED!"
    print("[KILLED] M7_drop_native_sm_appops")

    print("R4V_HOST_TEST_PASS mutants_killed=7/7")
    return 0


if __name__ == "__main__":
    sys.exit(main())
