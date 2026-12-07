#!/usr/bin/env python3
"""Exercise the real disabled Safety Center Binder adapter with caller seams."""

from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
import mutanchors
from host_task_reuse_finish_test import find_jdk

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/framework/app-bridge/safetycenter/java/SafetyCenterManagerAdapter.java"
ANCHOR = 'enforcePermission("isSafetyCenterEnabled", READ_SAFETY_CENTER_STATUS, SEND_SAFETY_CENTER_UPDATE);'
STUBS = {
    "android.Manifest": """public class Manifest {
        public static class permission {
            public static final String INTERACT_ACROSS_USERS_FULL = "cross";
        }
    }""",
    "android.os.Process": """public class Process {
        public static final int ROOT_UID = 0, SYSTEM_UID = 1000;
        public static int myUid() { return 10123; }
        public static int myPid() { return 1; }
    }""",
    "android.os.Binder": """public class Binder {
        public static int uid = 10123;
        public static int getCallingUid() { return uid; }
        public static int getCallingPid() { return 2; }
    }""",
    "android.os.UserHandle": """public class UserHandle {
        public static int getUserId(int uid) { return uid / 100000; }
        public static int getCallingUserId() { return getUserId(Binder.uid); }
        public static boolean isSameApp(int a, int b) { return a % 100000 == b % 100000; }
    }""",
    "android.content.pm.PackageManager": """public class PackageManager {
        public static final int PERMISSION_GRANTED = 0;
    }""",
    "adapter.packagemanager.PermissionMapper": """public class PermissionMapper {
        public static String[] mapToOHAll(String perm) { return new String[]{perm}; }
        public static boolean isPseudo(String perm) { return perm.equals("cross"); }
    }""",
    "adapter.packagemanager.PackageManagerAdapter": """public class PackageManagerAdapter {
        public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
        public int getPackageUid(String pkg, long flags, int user) {
            return switch (pkg) {
                case "own" -> user * 100000 + 10123;
                case "foreign" -> user * 100000 + 10456;
                default -> -1;
            };
        }
    }""",
    "adapter.appops.AppOpsManagerAdapter": """public class AppOpsManagerAdapter {
        public static String grant;
        public static int verifyOhPermission(int uid, String pkg, String perm) {
            return perm.equals(grant) ? 0 : -1;
        }
    }""",
    "adapter.core.AdapterLog": """public class AdapterLog {
        public static void partial(String tag, String message) {}
        public record RoutedKey() {}
        public enum RoutedField { RESULT }
        public static class Routed {
            public Routed bool(RoutedField field, boolean value) { return this; }
            public void emit() {}
        }
        public static RoutedKey routedKey(String... parts) { return new RoutedKey(); }
        public static Routed routedFirst(RoutedKey key) { return null; }
    }""",
    "android.safetycenter.SafetyCenterStatus": """public class SafetyCenterStatus {
        public static final int OVERALL_SEVERITY_LEVEL_UNKNOWN = 1000;
        public static class Builder {
            public Builder(CharSequence title, CharSequence summary) {
                if (title.length() == 0 || summary.length() == 0) throw new IllegalArgumentException();
            }
            public Builder setSeverityLevel(int level) { return this; }
            public SafetyCenterStatus build() { return new SafetyCenterStatus(); }
        }
    }""",
    "android.safetycenter.SafetyCenterData": """public class SafetyCenterData {
        public static class Builder {
            public Builder(SafetyCenterStatus status) {}
            public SafetyCenterData build() { return new SafetyCenterData(); }
        }
    }""",
    "android.safetycenter.ISafetyCenterManager": """public interface ISafetyCenterManager {
        abstract class Stub implements ISafetyCenterManager {}
        boolean isSafetyCenterEnabled();
        void setSafetySourceData(String id, SafetySourceData data, SafetyEvent event, String pkg, int user);
        SafetySourceData getSafetySourceData(String id, String pkg, int user);
        void reportSafetySourceError(String id, SafetySourceErrorDetails details, String pkg, int user);
        void refreshSafetySources(int reason, int user);
        void refreshSpecificSafetySources(int reason, int user, java.util.List<String> ids);
        config.SafetyCenterConfig getSafetyCenterConfig();
        SafetyCenterData getSafetyCenterData(String pkg, int user);
        void addOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener l, String pkg, int user);
        void removeOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener l, int user);
        void dismissSafetyCenterIssue(String id, int user);
        void executeSafetyCenterIssueAction(String id, String action, int user);
        void executeSafetyCenterIssueActionWithTaskId(String id, String action, int user, int task);
        void setSafetyCenterConfigForTests(config.SafetyCenterConfig config);
        void clearSafetyCenterConfigForTests();
        void clearAllSafetySourceDataForTests();
    }""".replace("config.SafetyCenterConfig", "android.safetycenter.config.SafetyCenterConfig"),
}
for klass in ("SafetyEvent", "SafetySourceData", "SafetySourceErrorDetails",
              "IOnSafetyCenterDataChangedListener", "config.SafetyCenterConfig"):
    STUBS["android.safetycenter." + klass] = f"public class {klass.split('.')[-1]} {{}}"

DRIVER = """
import adapter.appops.AppOpsManagerAdapter;
import adapter.safetycenter.SafetyCenterManagerAdapter;
import android.os.Binder;

public class Cases {
    static void denied(String label, Runnable run) {
        try {
            run.run();
        } catch (SecurityException expected) {
            return;
        }
        System.err.println("ALLOWED " + label);
        System.exit(10);
    }
    public static void main(String[] args) {
        var service = SafetyCenterManagerAdapter.getInstance();
        denied("enabled", service::isSafetyCenterEnabled);
        denied("send", () -> service.setSafetySourceData("id", null, null, "own", 0));
        denied("source", () -> service.getSafetySourceData("id", "own", 0));
        denied("manage", () -> service.getSafetyCenterData("own", 0));
        denied("test-maintenance", service::clearAllSafetySourceDataForTests);
        AppOpsManagerAdapter.grant = "android.permission.SEND_SAFETY_CENTER_UPDATE";
        if (service.isSafetyCenterEnabled() || service.getSafetySourceData("id", "own", 0) != null)
            throw new AssertionError("disabled source contract");
        denied("UID mismatch", () -> service.getSafetySourceData("id", "foreign", 0));
        denied("cross user", () -> service.getSafetySourceData("id", "own", 1));
        denied("unresolved package", () -> service.getSafetySourceData("id", "missing", 0));
        Binder.uid = 10456;
        denied("foreign caller must not inherit self grant", service::isSafetyCenterEnabled);
        Binder.uid = 10123;
        AppOpsManagerAdapter.grant = "android.permission.MANAGE_SAFETY_CENTER";
        denied("manage is not READ or SEND", service::isSafetyCenterEnabled);
        if (service.getSafetyCenterData("own", 0) == null) throw new AssertionError("empty data");
        service.clearAllSafetySourceDataForTests();
        System.out.println("SAFETY_CENTER_PERMISSION PASS");
    }
}
"""


def run(jdk, source):
    with tempfile.TemporaryDirectory(prefix="safety-center-") as tmp:
        root = Path(tmp)
        for name, stub in STUBS.items():
            package, klass = name.rsplit(".", 1)
            file = root / Path(*package.split(".")) / (klass + ".java")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"package {package};\n{stub}")
        (root / SOURCE.name).write_text(source)
        (root / "Cases.java").write_text(DRIVER)
        subprocess.run([str(jdk / "javac"), "-d", tmp, *sorted(root.rglob("*.java"))],
                       check=True, timeout=60)
        return subprocess.run([str(jdk / "java"), "-cp", tmp, "Cases"],
                              capture_output=True, text=True, timeout=30)


def main():
    source = SOURCE.read_text()
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors.only():
        mutanchors.check("RC71_NO_ENABLED_PERMISSION", source, ANCHOR)
        mutanchors.done(1)
    jdk = find_jdk(fail_on_broken=True)
    if not jdk:
        hostreq.skip(Path(__file__).name, "JDK unavailable")
    baseline = run(jdk, source)
    print(baseline.stdout, end="")
    print(baseline.stderr, end="", file=sys.stderr)
    if baseline.returncode:
        return baseline.returncode
    if mutate:
        if source.count(ANCHOR) != 1:
            raise RuntimeError("expected exactly one safety permission anchor")
        mutant = run(jdk, source.replace(ANCHOR, "", 1))
        if mutant.returncode != 10 or mutant.stderr.strip() != "ALLOWED enabled":
            raise RuntimeError(f"wrong mutant result: {mutant.returncode} {mutant.stderr}")
        print("RC71_NO_ENABLED_PERMISSION KILLED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
