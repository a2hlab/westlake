#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers src/framework/app-bridge/activity/java/D2SocketTransport.java src/framework/app-bridge/gms/java/SafetyCenterManagerAdapter.java
"""Regression and mutation tests for r4q real-silicon D2 ART fixes:
1. D2SocketTransport$ClientHandshake and D2SocketTransport$ConnectionProof constructors MUST be
   package-private (not private) so Android D8 does not synthesize NestMates -IA bridge
   constructors that break StackWalker.getCallerClass() on ART, while keeping ConnectionProof
   itself private and keeping both StackWalker guards strictly enforced.
2. adapter.gms.SafetyCenterManagerAdapter.isSafetyCenterEnabled() permits ONLY same-process
   local, non-D2-scoped calls from cryptographically pinned official GMS under opt-in gms_d2=true
   to read the constant disabled status (false), while ordinary apps, spoofed GMS, same-UID GSF,
   remote/scoped D2 callers, default-OFF mode, and all other SafetyCenter APIs fail closed.
"""

from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
TRANSPORT = ROOT / "src/framework/app-bridge/activity/java/D2SocketTransport.java"
SAFETY_CENTER = ROOT / "src/framework/app-bridge/gms/java/SafetyCenterManagerAdapter.java"
STUB_PERMS = ROOT / "src/framework/app-bridge/gms/java/GmsStubPermissions.java"

MUTANTS = (
    (
        "R4Q_M1_no_d2_gate",
        SAFETY_CENTER,
        "if (!adapter.core.GmsD2Feature.enabled()) {",
        "if (false) {",
    ),
    (
        "R4Q_M2_allow_remote_scope",
        SAFETY_CENTER,
        "|| adapter.activity.D2OperationPermission.hasOperationScope()) {",
        ") {",
    ),
    (
        "R4Q_M3_allow_gsf_same_uid",
        SAFETY_CENTER,
        'if (!GMS_PACKAGE.equals(adapter.core.GmsM403Runtime.principal(true).packageName)) {',
        "if (false) {",
    ),
    (
        "R4Q_M4_no_pin_check",
        SAFETY_CENTER,
        "return adapter.packagemanager.GmsPackageTrust.signedCore(GMS_PACKAGE, uid, true);",
        "return true;",
    ),
    (
        "R4Q_M5_allow_get_source_data",
        SAFETY_CENTER,
        'GmsStubPermissions.enforceAnyPermission("getSafetySourceData",\n                SEND_SAFETY_CENTER_UPDATE, MANAGE_SAFETY_CENTER);',
        "if (!isPinnedLocalGmsWithD2()) GmsStubPermissions.enforceAnyPermission(\"getSafetySourceData\", SEND_SAFETY_CENTER_UPDATE, MANAGE_SAFETY_CENTER);",
    ),
    (
        "R4Q_M6_private_client_handshake_ctor",
        TRANSPORT,
        "        ClientHandshake(D2UnixSocket socket, Peer peer, Verification owner, HandshakeReply admission,",
        "        private ClientHandshake(D2UnixSocket socket, Peer peer, Verification owner, HandshakeReply admission,",
    ),
    (
        "R4Q_M7_private_connection_proof_ctor",
        TRANSPORT,
        "        ConnectionProof(D2UnixSocket socket, Peer peer, D2Channel.Dispatcher dispatcher,",
        "        private ConnectionProof(D2UnixSocket socket, Peer peer, D2Channel.Dispatcher dispatcher,",
    ),
)

STUBS = {
    "android.os.Process": """public class Process {
        public static int myUid = 20010202;
        public static int myPid = 1234;
        public static int myUid() { return myUid; }
        public static int myPid() { return myPid; }
    }""",
    "android.os.Binder": """public class Binder {
        public static int callingUid = 20010202;
        public static int callingPid = 1234;
        public static int getCallingUid() { return callingUid; }
        public static int getCallingPid() { return callingPid; }
    }""",
    "android.os.UserHandle": """public class UserHandle {
        public static int getCallingUserId() { return android.os.Binder.getCallingUid() / 100000; }
    }""",
    "android.app.ActivityThread": """public class ActivityThread {
        public static class PM {
            public String[] getPackagesForUid(int uid) { return new String[]{currentPkg}; }
        }
        public static String currentPkg = "com.google.android.gms";
        public static PM getPackageManager() { return new PM(); }
        public static String currentPackageName() { return currentPkg; }
    }""",
    "adapter.core.GmsD2Feature": """public class GmsD2Feature {
        public static boolean enabled = false;
        public static boolean enabled() { return enabled; }
    }""",
    "adapter.activity.D2OperationPermission": """public class D2OperationPermission {
        public static boolean scoped = false;
        public static boolean hasOperationScope() { return scoped; }
    }""",
    "adapter.packagemanager.BmsInstallationIdentity": """public class BmsInstallationIdentity {
        public final String packageName;
        public BmsInstallationIdentity(String pkg) { this.packageName = pkg; }
    }""",
    "adapter.core.GmsM403Runtime": """public class GmsM403Runtime {
        public static String principalPkg = "com.google.android.gms";
        public static adapter.packagemanager.BmsInstallationIdentity principal(boolean m403) {
            if (!m403) throw new IllegalStateException("disabled");
            return new adapter.packagemanager.BmsInstallationIdentity(principalPkg);
        }
    }""",
    "adapter.packagemanager.GmsPackageTrust": """public class GmsPackageTrust {
        public static boolean pinnedGms = false;
        public static int pinnedUid = 20010202;
        public static boolean signedCore(String name, int uid, boolean m403) {
            return m403 && pinnedGms && "com.google.android.gms".equals(name) && uid == pinnedUid;
        }
    }""",
    "adapter.packagemanager.PackageManagerAdapter": """public class PackageManagerAdapter {
        public static String grantedNormal = null;
        public static boolean grantsNormalPermission(String perm, int uid) {
            return perm != null && perm.equals(grantedNormal);
        }
    }""",
    "adapter.packagemanager.PermissionMapper": """public class PermissionMapper {
        public static String[] mapToOHAll(String perm) { return new String[0]; }
        public static boolean isPseudo(String perm) { return true; }
    }""",
    "adapter.appops.AppOpsManagerAdapter": """public class AppOpsManagerAdapter {
        public static int verifyOhPermission(int uid, String pkg, String perm) { return -1; }
    }""",
    "android.safetycenter.SafetyEvent": "public class SafetyEvent {}",
    "android.safetycenter.SafetySourceData": "public class SafetySourceData {}",
    "android.safetycenter.SafetySourceErrorDetails": "public class SafetySourceErrorDetails {}",
    "android.safetycenter.SafetyCenterData": "public class SafetyCenterData {}",
    "android.safetycenter.IOnSafetyCenterDataChangedListener": "public interface IOnSafetyCenterDataChangedListener {}",
    "android.safetycenter.config.SafetyCenterConfig": "public class SafetyCenterConfig {}",
    "android.safetycenter.ISafetyCenterManager": """public interface ISafetyCenterManager {
        abstract class Stub implements ISafetyCenterManager {}
        boolean isSafetyCenterEnabled();
        void setSafetySourceData(String id, SafetySourceData d, SafetyEvent e, String pkg, int user);
        SafetySourceData getSafetySourceData(String id, String pkg, int user);
        void reportSafetySourceError(String id, SafetySourceErrorDetails d, String pkg, int user);
        void refreshSafetySources(int reason, int user);
        void refreshSpecificSafetySources(int reason, int user, java.util.List<String> ids);
        android.safetycenter.config.SafetyCenterConfig getSafetyCenterConfig();
        SafetyCenterData getSafetyCenterData(String pkg, int user);
        void addOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener l, String pkg, int user);
        void removeOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener l, int user);
        void dismissSafetyCenterIssue(String id, int user);
        void executeSafetyCenterIssueAction(String id, String action, int user);
        void executeSafetyCenterIssueActionWithTaskId(String id, String action, int task, int user);
        void clearAllSafetySourceDataForTests();
        void setSafetyCenterConfigForTests(android.safetycenter.config.SafetyCenterConfig c);
        void clearSafetyCenterConfigForTests();
    }""",
}

DRIVER = """
import adapter.activity.D2OperationPermission;
import adapter.core.GmsD2Feature;
import adapter.core.GmsM403Runtime;
import adapter.gms.SafetyCenterManagerAdapter;
import adapter.packagemanager.GmsPackageTrust;
import adapter.packagemanager.PackageManagerAdapter;
import android.os.Binder;
import android.os.Process;

public class R4QProbe {
    static int checks;
    static void check(boolean cond, String label) {
        checks++;
        if (!cond) {
            System.err.println("FAIL " + label);
            System.exit(10);
        }
    }
    static void denied(String label, Runnable r) {
        checks++;
        try {
            r.run();
        } catch (SecurityException expected) {
            return;
        }
        System.err.println("ALLOWED " + label);
        System.exit(10);
    }
    public static void main(String[] args) {
        var sc = SafetyCenterManagerAdapter.getInstance();

        // 1. Default-OFF (gms_d2=false): even pinned local GMS is denied.
        GmsD2Feature.enabled = false;
        GmsPackageTrust.pinnedGms = true;
        GmsM403Runtime.principalPkg = "com.google.android.gms";
        Binder.callingUid = Process.myUid = 20010202;
        Binder.callingPid = Process.myPid = 1234;
        D2OperationPermission.scoped = false;
        denied("default-off-denies-gms", sc::isSafetyCenterEnabled);

        // 2. gms_d2=true, pinned local GMS -> returns false (honest disabled status).
        GmsD2Feature.enabled = true;
        check(!sc.isSafetyCenterEnabled(), "pinned-local-gms-disabled");

        // 3. Even for pinned local GMS, all other SafetyCenter APIs remain denied!
        denied("pinned-gms-getSafetySourceData", () -> sc.getSafetySourceData("s", "com.google.android.gms", 200));
        denied("pinned-gms-setSafetySourceData", () -> sc.setSafetySourceData("s", null, null, "com.google.android.gms", 200));
        denied("pinned-gms-getSafetyCenterConfig", sc::getSafetyCenterConfig);
        denied("pinned-gms-getSafetyCenterData", () -> sc.getSafetyCenterData("com.google.android.gms", 200));
        denied("pinned-gms-reportError", () -> sc.reportSafetySourceError("s", null, "com.google.android.gms", 200));
        denied("pinned-gms-refresh", () -> sc.refreshSafetySources(0, 200));
        denied("pinned-gms-clearForTests", sc::clearAllSafetySourceDataForTests);

        // 4. Spoofed GMS (unpinned SHA-256 fingerprint) -> denied.
        GmsPackageTrust.pinnedGms = false;
        denied("spoofed-gms-denied", sc::isSafetyCenterEnabled);
        GmsPackageTrust.pinnedGms = true;

        // 5. Same-UID GSF (shared UID with GMS, different principal package) -> denied.
        GmsM403Runtime.principalPkg = "com.google.android.gsf";
        denied("same-uid-gsf-denied", sc::isSafetyCenterEnabled);
        GmsM403Runtime.principalPkg = "com.google.android.gms";

        // 6. Active remote D2 operation scope -> denied.
        D2OperationPermission.scoped = true;
        denied("remote-d2-scope-denied", sc::isSafetyCenterEnabled);
        D2OperationPermission.scoped = false;

        // 7. Foreign calling UID / PID -> denied.
        Binder.callingUid = 20010168;
        denied("foreign-uid-denied", sc::isSafetyCenterEnabled);
        Binder.callingUid = 20010202;
        Binder.callingPid = 9999;
        denied("foreign-pid-denied", sc::isSafetyCenterEnabled);
        Binder.callingPid = 1234;

        // 8. Ordinary app -> denied.
        GmsM403Runtime.principalPkg = "com.google.android.youtube";
        Binder.callingUid = Process.myUid = 20010168;
        denied("ordinary-app-denied", sc::isSafetyCenterEnabled);

        // 9. Explicit permission grant still works under default-OFF.
        GmsD2Feature.enabled = false;
        PackageManagerAdapter.grantedNormal = "android.permission.READ_SAFETY_CENTER_STATUS";
        check(!sc.isSafetyCenterEnabled(), "explicit-perm-grant");
        PackageManagerAdapter.grantedNormal = null;

        System.out.println("R4Q_SAFETY_CENTER_PASS controls=" + checks);
    }
}
"""


def check_transport_constructors(transport_text: str):
    # Ensure ConnectionProof class itself stays private (D2Hardening requirement).
    if not re.search(r"^\s*private\s+static\s+final\s+class\s+ConnectionProof\b", transport_text, re.M):
        raise RuntimeError("ConnectionProof class must remain private static final")
    # Ensure neither StackWalker-guarded inner constructor is declared private (D8 -IA bridge bug).
    if re.search(r"^\s*private\s+ConnectionProof\s*\(", transport_text, re.M):
        raise RuntimeError("ConnectionProof constructor must be package-private to avoid D8 -IA synthetic bridge")
    if re.search(r"^\s*private\s+ClientHandshake\s*\(", transport_text, re.M):
        raise RuntimeError("ClientHandshake constructor must be package-private to avoid D8 -IA synthetic bridge")
    # Ensure both StackWalker guards remain intact.
    if "issuer != D2SocketTransport.class && issuer != ClientHandshake.class" not in transport_text:
        raise RuntimeError("ConnectionProof StackWalker guard missing")
    if 'throw new SecurityException("D2 client proof requires the framework handshake")' not in transport_text:
        raise RuntimeError("ClientHandshake StackWalker guard missing")


def run_safety_center(jdk: Path, sc_source: str):
    with tempfile.TemporaryDirectory(prefix="r4q-sc-") as tmp:
        root = Path(tmp)
        for name, stub in STUBS.items():
            pkg, cls = name.rsplit(".", 1)
            p = root / Path(*pkg.split(".")) / (cls + ".java")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"package {pkg};\n{stub}\n")
        gms_dir = root / "adapter/gms"
        gms_dir.mkdir(parents=True, exist_ok=True)
        (gms_dir / "SafetyCenterManagerAdapter.java").write_text(sc_source)
        (gms_dir / "GmsStubPermissions.java").write_text(STUB_PERMS.read_text())
        (root / "R4QProbe.java").write_text(DRIVER)
        subprocess.run(
            [str(jdk / "javac"), "-d", tmp, *sorted(str(p) for p in root.rglob("*.java"))],
            check=True,
            timeout=60,
        )
        return subprocess.run(
            [str(jdk / "java"), "-cp", tmp, "R4QProbe"],
            capture_output=True,
            text=True,
            timeout=30,
        )


def run_all(jdk: Path, sc_source: str, transport_source: str) -> tuple[int, str]:
    try:
        check_transport_constructors(transport_source)
    except RuntimeError as err:
        return 11, str(err)
    res = run_safety_center(jdk, sc_source)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    sc_orig = SAFETY_CENTER.read_text()
    tr_orig = TRANSPORT.read_text()
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors is not None and mutanchors.only():
        for name, path, before, _ in MUTANTS:
            text = sc_orig if path == SAFETY_CENTER else tr_orig
            mutanchors.check(name, text, before)
        mutanchors.done(len(MUTANTS))

    jdk = hostreq.jdk_bin(__file__)
    rc, out = run_all(jdk, sc_orig, tr_orig)
    print(out)
    if rc != 0:
        return rc
    print("R4Q_TRANSPORT_CTORS_PASS (ConnectionProof class private; ConnectionProof/ClientHandshake ctors package-private)")

    if mutate:
        for name, path, before, after in MUTANTS:
            text = sc_orig if path == SAFETY_CENTER else tr_orig
            if text.count(before) != 1:
                raise RuntimeError(f"mutant {name}: expected exactly 1 anchor in {path.name}, got {text.count(before)}")
            mutated = text.replace(before, after, 1)
            sc_src = mutated if path == SAFETY_CENTER else sc_orig
            tr_src = mutated if path == TRANSPORT else tr_orig
            mrc, mout = run_all(jdk, sc_src, tr_src)
            if mrc == 0:
                raise RuntimeError(f"MUTANT SURVIVED: {name}")
            print(f"{name} KILLED (rc={mrc}: {mout})")
        print(f"R4Q_MUTATIONS_PASS {len(MUTANTS)}/{len(MUTANTS)} KILLED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
