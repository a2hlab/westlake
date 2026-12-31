#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r5y Route B platform adapters (80 -> 85 routes):
  1. FingerprintLogic + FingerprintServiceAdapter ("fingerprint")
  2. BackupLogic + BackupManagerAdapter ("backup")
  3. PerformanceHintLogic + HintManagerAdapter ("performance_hint")
  4. PowerStatsLogic + PowerStatsServiceAdapter ("powerstats")
  5. AdvancedProtectionLogic + AdvancedProtectionServiceAdapter ("advanced_protection")

Runs both real Java unit assertions (compiling all 5 pure *Logic classes on host JDK)
and source/fail-closed contract + mutation checks across all 10 Java files + OHServiceManager.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
AB = ROOT / "src" / "framework" / "app-bridge"

FILES = {
    "fp_logic": AB / "biometrics" / "java" / "FingerprintLogic.java",
    "fp_adp": AB / "biometrics" / "java" / "FingerprintServiceAdapter.java",
    "bk_logic": AB / "backup" / "java" / "BackupLogic.java",
    "bk_adp": AB / "backup" / "java" / "BackupManagerAdapter.java",
    "ph_logic": AB / "perfhint" / "java" / "PerformanceHintLogic.java",
    "ph_adp": AB / "perfhint" / "java" / "HintManagerAdapter.java",
    "ps_logic": AB / "powerstats" / "java" / "PowerStatsLogic.java",
    "ps_adp": AB / "powerstats" / "java" / "PowerStatsServiceAdapter.java",
    "ap_logic": AB / "security" / "java" / "AdvancedProtectionLogic.java",
    "ap_adp": AB / "security" / "java" / "AdvancedProtectionServiceAdapter.java",
    "osm": AB / "core" / "java" / "OHServiceManager.java",
}

JAVA_DRIVER = r"""
import adapter.backup.BackupLogic;
import adapter.biometrics.FingerprintLogic;
import adapter.perfhint.PerformanceHintLogic;
import adapter.powerstats.PowerStatsLogic;
import adapter.security.AdvancedProtectionLogic;

public class R5yHostDriver {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond) {
        if (cond) {
            passed++;
        } else {
            failed++;
            System.out.println("FAIL: " + name);
        }
    }

    private static void checkThrows(String name, Class<? extends Throwable> cls, Runnable r) {
        try {
            r.run();
            failed++;
            System.out.println("FAIL (no throw): " + name);
        } catch (Throwable t) {
            if (cls.isInstance(t)) {
                passed++;
            } else {
                failed++;
                System.out.println("FAIL (wrong throw " + t + "): " + name);
            }
        }
    }

    public static void main(String[] args) {
        // --- 1. FingerprintLogic ---
        check("fp_no_hw", !FingerprintLogic.isHardwareDetected());
        check("fp_no_enrolled", !FingerprintLogic.hasEnrolledFingerprints());
        check("fp_lockout_none", FingerprintLogic.getLockoutMode() == 0);
        check("fp_auth_id_zero", FingerprintLogic.getAuthenticatorId() == 0L);
        check("fp_err_hw_unavail", FingerprintLogic.ERROR_HW_UNAVAILABLE == 1);
        FingerprintLogic.checkOwnUser(0, 0);
        FingerprintLogic.checkOwnUser(-2, 0);
        passed += 2;
        checkThrows("fp_cross_user", SecurityException.class,
                () -> FingerprintLogic.checkOwnUser(10, 0));
        FingerprintLogic.checkOwnPackage("com.example.app", "com.example.app");
        FingerprintLogic.checkOwnPackage(null, "com.example.app");
        passed += 2;
        checkThrows("fp_foreign_pkg", SecurityException.class,
                () -> FingerprintLogic.checkOwnPackage("com.evil.pkg", "com.example.app"));
        FingerprintLogic.checkNonNullReceiver(new Object());
        passed++;
        checkThrows("fp_null_receiver", IllegalArgumentException.class,
                () -> FingerprintLogic.checkNonNullReceiver(null));

        // --- 2. BackupLogic ---
        check("bk_disabled", !BackupLogic.isBackupEnabled());
        check("bk_restore_token_zero", BackupLogic.getAvailableRestoreToken() == 0L);
        BackupLogic.checkOwnUser(0, 0);
        BackupLogic.checkOwnUser(-2, 0);
        passed += 2;
        checkThrows("bk_cross_user", SecurityException.class,
                () -> BackupLogic.checkOwnUser(11, 0));
        BackupLogic.checkOwnPackage("com.example.app", "com.example.app");
        passed++;
        checkThrows("bk_null_pkg", IllegalArgumentException.class,
                () -> BackupLogic.checkOwnPackage(null, "com.example.app"));
        checkThrows("bk_empty_pkg", IllegalArgumentException.class,
                () -> BackupLogic.checkOwnPackage("", "com.example.app"));
        checkThrows("bk_foreign_pkg", SecurityException.class,
                () -> BackupLogic.checkOwnPackage("com.other.app", "com.example.app"));
        checkThrows("bk_null_my_pkg", SecurityException.class,
                () -> BackupLogic.checkOwnPackage("com.example.app", null));

        // --- 3. PerformanceHintLogic ---
        check("ph_rate_unsupported", PerformanceHintLogic.PREFERRED_RATE_UNSUPPORTED == -1L);
        check("ph_headroom_unsupported", PerformanceHintLogic.HEADROOM_MIN_INTERVAL_UNSUPPORTED == -1L);
        PerformanceHintLogic ph = new PerformanceHintLogic();
        check("ph_empty_init", ph.clientCount() == 0);
        Object c1 = new Object();
        check("ph_reg_new", ph.registerClient(c1));
        check("ph_reg_dup", !ph.registerClient(c1));
        check("ph_count_1", ph.clientCount() == 1);
        for (int i = 0; i < PerformanceHintLogic.MAX_CLIENTS + 12; i++) {
            ph.registerClient(new Object());
        }
        check("ph_bounded_lru", ph.clientCount() == PerformanceHintLogic.MAX_CLIENTS);
        checkThrows("ph_null_client", IllegalArgumentException.class, () -> ph.registerClient(null));
        PerformanceHintLogic.validateTids(new int[]{100, 200});
        passed++;
        checkThrows("ph_null_tids", IllegalArgumentException.class,
                () -> PerformanceHintLogic.validateTids(null));
        checkThrows("ph_empty_tids", IllegalArgumentException.class,
                () -> PerformanceHintLogic.validateTids(new int[0]));
        checkThrows("ph_nonpos_tid", IllegalArgumentException.class,
                () -> PerformanceHintLogic.validateTids(new int[]{100, 0}));

        // --- 4. PowerStatsLogic ---
        check("ps_result_success", PowerStatsLogic.RESULT_SUCCESS == 0);
        check("ps_result_unsupported", PowerStatsLogic.RESULT_UNSUPPORTED_POWER_MONITOR == 1);
        check("ps_readings_unsupported",
                PowerStatsLogic.resultCodeForReadings(new int[]{0}) == PowerStatsLogic.RESULT_UNSUPPORTED_POWER_MONITOR);
        PowerStatsLogic.validateReceiver(new Object());
        passed++;
        checkThrows("ps_null_receiver", IllegalArgumentException.class,
                () -> PowerStatsLogic.validateReceiver(null));

        // --- 5. AdvancedProtectionLogic ---
        check("ap_disabled", !AdvancedProtectionLogic.isAdvancedProtectionEnabled());
        AdvancedProtectionLogic ap = new AdvancedProtectionLogic();
        check("ap_empty_init", ap.callbackCount() == 0);
        Object cb1 = new Object();
        check("ap_reg_new", ap.registerCallback(cb1));
        check("ap_reg_dup", !ap.registerCallback(cb1));
        check("ap_count_1", ap.callbackCount() == 1);
        check("ap_unreg_ok", ap.unregisterCallback(cb1));
        check("ap_unreg_miss", !ap.unregisterCallback(cb1));
        check("ap_count_0", ap.callbackCount() == 0);
        for (int i = 0; i < AdvancedProtectionLogic.MAX_CALLBACKS + 10; i++) {
            ap.registerCallback(new Object());
        }
        check("ap_bounded_lru", ap.callbackCount() == AdvancedProtectionLogic.MAX_CALLBACKS);
        checkThrows("ap_null_reg", IllegalArgumentException.class, () -> ap.registerCallback(null));
        checkThrows("ap_null_unreg", IllegalArgumentException.class, () -> ap.unregisterCallback(null));

        System.out.println("JAVA_SUMMARY passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }
}
"""


def find_jdk():
    for env in ("JAVA_HOME",):
        v = Path(str(Path(shutil.which("javac") or "").resolve().parent.parent)) if not env else None
        _ = v
    javac = shutil.which("javac")
    java = shutil.which("java")
    if javac and java:
        return javac, java
    for cand in (
        Path("/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin"),
        Path("/usr/lib/jvm/java-21-openjdk-amd64/bin"),
        Path("/usr/lib/jvm/java-17-openjdk-amd64/bin"),
    ):
        if (cand / "javac").is_file() and (cand / "java").is_file():
            return str(cand / "javac"), str(cand / "java")
    raise RuntimeError("javac/java not found")


def run_suite(texts: dict[str, str], run_java: bool = True) -> tuple[int, int, list[str]]:
    passed = 0
    fails: list[str] = []

    def check(name: str, cond: bool):
        nonlocal passed
        if cond:
            passed += 1
        else:
            fails.append(name)

    fp_a = texts["fp_adp"]
    bk_a = texts["bk_adp"]
    ph_a = texts["ph_adp"]
    ps_a = texts["ps_adp"]
    ap_a = texts["ap_adp"]
    osm = texts["osm"]

    # --- Source & fail-closed contract checks across all 5 adapters + OHServiceManager ---
    check("osm_fingerprint_route",
          '\n            case "fingerprint":' in osm and 'getAdapterBinder("adapter.biometrics.FingerprintServiceAdapter")' in osm)
    check("osm_backup_route",
          '\n            case "backup":' in osm and 'getAdapterBinder("adapter.backup.BackupManagerAdapter")' in osm)
    check("osm_perfhint_route",
          '\n            case "performance_hint":' in osm and 'getAdapterBinder("adapter.perfhint.HintManagerAdapter")' in osm)
    check("osm_powerstats_route",
          '\n            case "powerstats":' in osm and 'getAdapterBinder("adapter.powerstats.PowerStatsServiceAdapter")' in osm)
    check("osm_advprot_route",
          '\n            case "advanced_protection":' in osm and 'getAdapterBinder("adapter.security.AdvancedProtectionServiceAdapter")' in osm)
    check("osm_stub_null_preserved",
          '\n            case "network_management":' in osm and '\n            case "content_capture":' in osm and '\n            case "game":' in osm)

    # 1. FingerprintServiceAdapter fail-closed & honest baseline
    check("fp_extends_stub", "extends IFingerprintService.Stub" in fp_a)
    check("fp_get_instance", "public static FingerprintServiceAdapter getInstance()" in fp_a)
    check("fp_auth_replies_error",
          fp_a.count("\n        receiver.onError(FingerprintLogic.ERROR_HW_UNAVAILABLE, 0);") == 2)
    check("fp_own_user_pkg_enforced",
          "FingerprintLogic.checkOwnUser(" in fp_a and "FingerprintLogic.checkOwnPackage(" in fp_a)
    check("fp_enroll_denied", 'throw denySystemOnly("enroll");' in fp_a)
    check("fp_remove_denied", 'throw denySystemOnly("remove");' in fp_a)
    check("fp_reset_lockout_denied", 'throw denySystemOnly("resetLockout");' in fp_a)
    check("fp_register_auth_denied", 'throw denySystemOnly("registerAuthenticators");' in fp_a)
    check("fp_system_only_logged", "AdapterLog.systemOnly(TAG, method);" in fp_a)

    # 2. BackupManagerAdapter fail-closed & FD-safe
    check("bk_extends_stub", "extends IBackupManager.Stub" in bk_a)
    check("bk_get_instance", "public static BackupManagerAdapter getInstance()" in bk_a)
    check("bk_own_user_pkg_enforced",
          "BackupLogic.checkOwnUser(" in bk_a and "BackupLogic.checkOwnPackage(" in bk_a)
    check("bk_adb_backup_closes_fd",
          'throw denySystemOnly("adbBackup");' in bk_a
          and bk_a.count("\n            closeQuietly(fd);") == 2)
    check("bk_adb_restore_denied", 'throw denySystemOnly("adbRestore");' in bk_a)
    check("bk_set_enabled_denied", 'throw denySystemOnly("setBackupEnabled");' in bk_a)
    check("bk_request_backup_denied", 'throw denySystemOnly("requestBackupForUser");' in bk_a)
    check("bk_begin_restore_denied", 'throw denySystemOnly("beginRestoreSessionForUser");' in bk_a)
    check("bk_system_only_logged", "AdapterLog.systemOnly(TAG, method);" in bk_a)

    # 3. HintManagerAdapter honest unsupported baseline
    check("ph_extends_stub", "extends IHintManager.Stub" in ph_a)
    check("ph_get_instance", "public static HintManagerAdapter getInstance()" in ph_a)
    check("ph_client_data_preferred_neg1",
          "data.preferredRateNanos = PerformanceHintLogic.PREFERRED_RATE_UNSUPPORTED;" in ph_a)
    check("ph_client_data_support_false",
          "support.usesSessions = false;" in ph_a
          and "support.headroom.isCpuSupported = false;" in ph_a
          and "support.headroom.isGpuSupported = false;" in ph_a)
    check("ph_create_session_null", "\n        return null;" in ph_a)
    check("ph_headroom_throws_uoe",
          'throw new UnsupportedOperationException("CPU headroom unsupported on this device");' in ph_a
          and 'throw new UnsupportedOperationException("GPU headroom unsupported on this device");' in ph_a)
    check("ph_pass_binder_denied",
          'AdapterLog.systemOnly(TAG, "passSessionManagerBinder");' in ph_a
          and 'throw new SecurityException("HintManager.passSessionManagerBinder requires system privilege");' in ph_a)

    # 4. PowerStatsServiceAdapter non-blocking callback resolution
    check("ps_extends_stub", "extends IPowerStatsService.Stub" in ps_a)
    check("ps_get_instance", "public static PowerStatsServiceAdapter getInstance()" in ps_a)
    check("ps_monitors_sends_empty",
          "data.putParcelableArray(IPowerStatsService.KEY_MONITORS, new PowerMonitor[0]);" in ps_a
          and "\n        resultReceiver.send(PowerStatsLogic.RESULT_SUCCESS, data);" in ps_a)
    check("ps_readings_sends_unsupported",
          "\n        resultReceiver.send(PowerStatsLogic.resultCodeForReadings(powerMonitorIndices), null);" in ps_a)
    check("ps_validates_receiver", "PowerStatsLogic.validateReceiver(resultReceiver);" in ps_a)

    # 5. AdvancedProtectionServiceAdapter fail-closed & bounded callbacks
    check("ap_extends_stub", "extends IAdvancedProtectionService.Stub" in ap_a)
    check("ap_get_instance", "public static AdvancedProtectionServiceAdapter getInstance()" in ap_a)
    check("ap_enabled_false", "return AdvancedProtectionLogic.isAdvancedProtectionEnabled();" in ap_a)
    check("ap_set_enabled_denied", 'throw denySystemOnly("setAdvancedProtectionEnabled");' in ap_a)
    check("ap_features_denied", 'throw denySystemOnly("getAdvancedProtectionFeatures");' in ap_a)
    check("ap_log_dialog_denied", 'throw denySystemOnly("logDialogShown");' in ap_a)
    check("ap_system_only_logged", "AdapterLog.systemOnly(TAG, method);" in ap_a)

    if run_java:
        javac, java = find_jdk()
        with tempfile.TemporaryDirectory(prefix="r5y_host_") as td:
            td_p = Path(td)
            src_files = []
            for key in ("fp_logic", "bk_logic", "ph_logic", "ps_logic", "ap_logic"):
                txt = texts[key]
                m = re.search(r"^\s*package\s+([\w.]+)\s*;", txt, re.M)
                pkg_dir = td_p / Path(*m.group(1).split("."))
                pkg_dir.mkdir(parents=True, exist_ok=True)
                jf = pkg_dir / FILES[key].name
                jf.write_text(txt, encoding="utf-8")
                src_files.append(str(jf))
            drv = td_p / "R5yHostDriver.java"
            drv.write_text(JAVA_DRIVER, encoding="utf-8")
            src_files.append(str(drv))
            c = subprocess.run([javac, "-d", str(td_p)] + src_files, capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("java_compile: " + (c.stderr or c.stdout).strip()[:200])
                return passed, len(fails), fails
            r = subprocess.run([java, "-cp", str(td_p), "R5yHostDriver"], capture_output=True, text=True)
            m = re.search(r"JAVA_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("java_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"java_failed={m.group(2)}")

    return passed, len(fails), fails


MUTATIONS = [
    # Logic mutations (killed by real JVM execution)
    ("M01_fp_hw_true", "fp_logic", "public static boolean isHardwareDetected() {\n        return false;",
     "public static boolean isHardwareDetected() {\n        return true;"),
    ("M02_fp_enrolled_true", "fp_logic", "public static boolean hasEnrolledFingerprints() {\n        return false;",
     "public static boolean hasEnrolledFingerprints() {\n        return true;"),
    ("M03_fp_cross_user_allow", "fp_logic",
     'throw new SecurityException(\n                "Cross-user fingerprint access denied',
     'if (false) throw new SecurityException(\n                "Cross-user fingerprint access denied'),
    ("M04_fp_foreign_pkg_allow", "fp_logic",
     'throw new SecurityException(\n                    "Foreign package fingerprint access denied',
     'if (false) throw new SecurityException(\n                    "Foreign package fingerprint access denied'),
    ("M05_fp_null_receiver_allow", "fp_logic",
     'throw new IllegalArgumentException("IFingerprintServiceReceiver must not be null");',
     'if (false) throw new IllegalArgumentException("IFingerprintServiceReceiver must not be null");'),
    ("M06_bk_enabled_true", "bk_logic", "public static boolean isBackupEnabled() {\n        return false;",
     "public static boolean isBackupEnabled() {\n        return true;"),
    ("M07_bk_cross_user_allow", "bk_logic",
     'throw new SecurityException(\n                "Cross-user backup access denied',
     'if (false) throw new SecurityException(\n                "Cross-user backup access denied'),
    ("M08_bk_foreign_pkg_allow", "bk_logic",
     'throw new SecurityException("Foreign package backup access denied: " + pkg);',
     'if (false) throw new SecurityException("Foreign package backup access denied: " + pkg);'),
    ("M09_ph_rate_zero", "ph_logic", "PREFERRED_RATE_UNSUPPORTED = -1L;", "PREFERRED_RATE_UNSUPPORTED = 0L;"),
    ("M10_ph_unbounded_lru", "ph_logic", "if (mClients.size() >= MAX_CLIENTS)", "if (false && mClients.size() >= MAX_CLIENTS)"),
    ("M11_ph_empty_tids_ok", "ph_logic",
     'throw new IllegalArgumentException("tids must be non-empty");',
     'if (false) throw new IllegalArgumentException("tids must be non-empty");'),
    ("M12_ph_nonpos_tid_ok", "ph_logic",
     'throw new IllegalArgumentException("Invalid tid: " + tid);',
     'if (false) throw new IllegalArgumentException("Invalid tid: " + tid);'),
    ("M13_ps_readings_success", "ps_logic",
     "return RESULT_UNSUPPORTED_POWER_MONITOR;",
     "return RESULT_SUCCESS;"),
    ("M14_ps_null_recv_ok", "ps_logic",
     'throw new IllegalArgumentException("ResultReceiver must not be null");',
     'if (false) throw new IllegalArgumentException("ResultReceiver must not be null");'),
    ("M15_ap_enabled_true", "ap_logic",
     "public static boolean isAdvancedProtectionEnabled() {\n        return false;",
     "public static boolean isAdvancedProtectionEnabled() {\n        return true;"),
    ("M16_ap_unbounded_lru", "ap_logic", "if (mCallbacks.size() >= MAX_CALLBACKS)", "if (false && mCallbacks.size() >= MAX_CALLBACKS)"),
    # Adapter & OHServiceManager fail-closed mutations
    ("M17_fp_auth_hangs", "fp_adp",
     "\n        receiver.onError(FingerprintLogic.ERROR_HW_UNAVAILABLE, 0);",
     "\n        // dropped onError callback"),
    ("M18_fp_enroll_open", "fp_adp", 'throw denySystemOnly("enroll");', "return 1L;"),
    ("M19_fp_reset_lockout_open", "fp_adp", 'throw denySystemOnly("resetLockout");', "return;"),
    ("M20_bk_adb_fd_leak", "bk_adp", "\n            closeQuietly(fd);", "\n            // leaked fd"),
    ("M21_bk_set_enabled_open", "bk_adp", 'throw denySystemOnly("setBackupEnabled");', "return;"),
    ("M22_bk_begin_restore_open", "bk_adp", 'throw denySystemOnly("beginRestoreSessionForUser");', "return null;"),
    ("M23_ph_headroom_no_throw", "ph_adp",
     'throw new UnsupportedOperationException("CPU headroom unsupported on this device");',
     "return null;"),
    ("M24_ph_pass_binder_open", "ph_adp",
     'throw new SecurityException("HintManager.passSessionManagerBinder requires system privilege");',
     "return;"),
    ("M25_ps_monitors_hangs", "ps_adp",
     "\n        resultReceiver.send(PowerStatsLogic.RESULT_SUCCESS, data);",
     "\n        // dropped send"),
    ("M26_ps_readings_hangs", "ps_adp",
     "\n        resultReceiver.send(PowerStatsLogic.resultCodeForReadings(powerMonitorIndices), null);",
     "\n        // dropped send"),
    ("M27_ap_set_enabled_open", "ap_adp", 'throw denySystemOnly("setAdvancedProtectionEnabled");', "return;"),
    ("M28_osm_drop_fingerprint", "osm", 'case "fingerprint":', '// case "fingerprint":'),
    ("M29_osm_drop_powerstats", "osm", 'case "powerstats":', '// case "powerstats":'),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    texts = {k: p.read_text(encoding="utf-8") for k, p in FILES.items()}
    passed, failed, fails = run_suite(texts, run_java=True)
    if failed:
        print(f"passed={passed} failed={failed} FAIL: {fails[:5]}")
        return 1
    print(f"passed={passed} failed=0")

    if args.selftest_mutations:
        def test_one(entry):
            name, key, old, new = entry
            if old not in texts[key]:
                return name, "BAD_TARGET"
            mutated = dict(texts)
            mutated[key] = texts[key].replace(old, new, 1)
            run_j = key.endswith("_logic")
            _, f, _ = run_suite(mutated, run_java=run_j)
            return name, "KILLED" if f > 0 else "SURVIVED"

        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(test_one, MUTATIONS))
        killed = sum(1 for _, st in results if st == "KILLED")
        bad = [(n, st) for n, st in results if st != "KILLED"]
        print(f"mutants_killed={killed}/{len(MUTATIONS)}")
        if bad:
            print("MUTANT_FAILURES:", bad)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
