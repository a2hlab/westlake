#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r5x Route B platform adapters (75 -> 80 routes):
  1. VibratorManagerLogic + VibratorManagerAdapter ("vibrator_manager")
  2. AppFunctionLogic + AppFunctionManagerAdapter ("app_function")
  3. GraphicsStatsLogic + GraphicsStatsAdapter ("graphicsstats")
  4. ProfilingLogic + ProfilingServiceAdapter ("profiling_service")
  5. ProtoLogConfigurationLogic + ProtoLogConfigurationAdapter ("protolog_configuration")

Runs both real Java unit assertions (compiling the 5 pure *Logic classes on host JDK)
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
    "vib_logic": AB / "vibrator" / "java" / "VibratorManagerLogic.java",
    "vib_adp": AB / "vibrator" / "java" / "VibratorManagerAdapter.java",
    "af_logic": AB / "appfunctions" / "java" / "AppFunctionLogic.java",
    "af_adp": AB / "appfunctions" / "java" / "AppFunctionManagerAdapter.java",
    "gs_logic": AB / "graphics" / "java" / "GraphicsStatsLogic.java",
    "gs_adp": AB / "graphics" / "java" / "GraphicsStatsAdapter.java",
    "prof_logic": AB / "profiling" / "java" / "ProfilingLogic.java",
    "prof_adp": AB / "profiling" / "java" / "ProfilingServiceAdapter.java",
    "pl_logic": AB / "protolog" / "java" / "ProtoLogConfigurationLogic.java",
    "pl_adp": AB / "protolog" / "java" / "ProtoLogConfigurationAdapter.java",
    "osm": AB / "core" / "java" / "OHServiceManager.java",
}

JAVA_DRIVER = r"""
import adapter.appfunctions.AppFunctionLogic;
import adapter.graphics.GraphicsStatsLogic;
import adapter.profiling.ProfilingLogic;
import adapter.protolog.ProtoLogConfigurationLogic;
import adapter.vibrator.VibratorManagerLogic;

public class R5xHostDriver {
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
        // --- 1. VibratorManagerLogic ---
        int[] ids1 = VibratorManagerLogic.getVibratorIds();
        int[] ids2 = VibratorManagerLogic.getVibratorIds();
        check("vib_ids_empty", ids1 != null && ids1.length == 0);
        check("vib_ids_fresh", ids1 != ids2);
        check("vib_caps_zero", VibratorManagerLogic.getCapabilities() == 0);
        VibratorManagerLogic.checkOwnCaller(10123, 10123, "com.example.app", "com.example.app");
        passed++;
        VibratorManagerLogic.checkOwnCaller(-1, 10123, null, "com.example.app");
        passed++;
        checkThrows("vib_foreign_uid", SecurityException.class,
                () -> VibratorManagerLogic.checkOwnCaller(10999, 10123, "com.example.app", "com.example.app"));
        checkThrows("vib_foreign_pkg", SecurityException.class,
                () -> VibratorManagerLogic.checkOwnCaller(10123, 10123, "com.evil.pkg", "com.example.app"));

        // --- 2. AppFunctionLogic ---
        AppFunctionLogic.requireOwnUser(0, 0);
        AppFunctionLogic.requireOwnUser(AppFunctionLogic.USER_CURRENT, 0);
        AppFunctionLogic.requireOwnUser(AppFunctionLogic.USER_CURRENT_OR_SELF, 0);
        passed++;
        checkThrows("af_cross_user", SecurityException.class,
                () -> AppFunctionLogic.requireOwnUser(10, 0));
        checkThrows("af_cross_user_neg", SecurityException.class,
                () -> AppFunctionLogic.requireOwnUser(-1, 0));
        AppFunctionLogic.requireOwnPackage("com.example.app", "com.example.app");
        passed++;
        checkThrows("af_null_pkg", SecurityException.class,
                () -> AppFunctionLogic.requireOwnPackage(null, "com.example.app"));
        checkThrows("af_empty_pkg", SecurityException.class,
                () -> AppFunctionLogic.requireOwnPackage("", "com.example.app"));
        checkThrows("af_foreign_pkg", SecurityException.class,
                () -> AppFunctionLogic.requireOwnPackage("com.other.app", "com.example.app"));
        check("af_own_enabled_false",
                !AppFunctionLogic.checkEnabledOwnOrThrow("com.example.app", "com.example.app", "com.example.app"));
        checkThrows("af_foreign_target", SecurityException.class,
                () -> AppFunctionLogic.checkEnabledOwnOrThrow("com.example.app", "com.victim.app", "com.example.app"));
        checkThrows("af_empty_target", IllegalArgumentException.class,
                () -> AppFunctionLogic.checkEnabledOwnOrThrow("com.example.app", "", "com.example.app"));
        checkThrows("af_null_target_req", IllegalArgumentException.class,
                () -> AppFunctionLogic.requireNonEmptyTarget(null));
        AppFunctionLogic.requireNonEmptyTarget("com.target.app");
        passed++;
        check("af_unrequestable_zero", AppFunctionLogic.ACCESS_REQUEST_STATE_UNREQUESTABLE == 0);

        // --- 3. GraphicsStatsLogic ---
        GraphicsStatsLogic.validateRequest("com.example.app", "com.example.app", true);
        passed++;
        checkThrows("gs_null_pkg", SecurityException.class,
                () -> GraphicsStatsLogic.validateRequest(null, "com.example.app", true));
        checkThrows("gs_foreign_pkg", SecurityException.class,
                () -> GraphicsStatsLogic.validateRequest("com.evil.pkg", "com.example.app", true));
        checkThrows("gs_null_cb", IllegalArgumentException.class,
                () -> GraphicsStatsLogic.validateRequest("com.example.app", "com.example.app", false));

        // --- 4. ProfilingLogic ---
        check("prof_error_unknown", ProfilingLogic.ERROR_UNKNOWN == 8);
        ProfilingLogic.requireOwnPackage("com.example.app", "com.example.app");
        passed++;
        checkThrows("prof_null_pkg", SecurityException.class,
                () -> ProfilingLogic.requireOwnPackage(null, "com.example.app"));
        checkThrows("prof_foreign_pkg", SecurityException.class,
                () -> ProfilingLogic.requireOwnPackage("com.evil.pkg", "com.example.app"));
        ProfilingLogic.requireOwnUidAndPackage(10123, 10123, "com.example.app", "com.example.app");
        passed++;
        checkThrows("prof_foreign_uid", SecurityException.class,
                () -> ProfilingLogic.requireOwnUidAndPackage(10999, 10123, "com.example.app", "com.example.app"));
        checkThrows("prof_uid_ok_foreign_pkg", SecurityException.class,
                () -> ProfilingLogic.requireOwnUidAndPackage(10123, 10123, "com.evil.pkg", "com.example.app"));

        // --- 5. ProtoLogConfigurationLogic ---
        ProtoLogConfigurationLogic pl = new ProtoLogConfigurationLogic();
        Object k1 = new Object();
        Object k2 = new Object();
        pl.registerClient(k1, true);
        check("pl_count_1", pl.clientCount() == 1);
        pl.registerGroups(k1, true);
        check("pl_dedup_1", pl.clientCount() == 1);
        pl.registerGroups(k2, true);
        check("pl_count_2", pl.clientCount() == 2);
        check("pl_unreg_true", pl.unregisterClient(k1));
        check("pl_unreg_again_false", !pl.unregisterClient(k1));
        check("pl_unreg_null_false", !pl.unregisterClient(null));
        check("pl_count_after_unreg", pl.clientCount() == 1);
        checkThrows("pl_null_client", IllegalArgumentException.class, () -> pl.registerClient(null, true));
        checkThrows("pl_null_client_args", IllegalArgumentException.class, () -> pl.registerClient(k1, false));
        checkThrows("pl_null_groups_client", IllegalArgumentException.class, () -> pl.registerGroups(null, true));
        checkThrows("pl_null_groups_args", IllegalArgumentException.class, () -> pl.registerGroups(k1, false));
        for (int i = 0; i < 120; i++) {
            pl.registerClient(new Object(), true);
        }
        check("pl_bounded_max", pl.clientCount() == ProtoLogConfigurationLogic.MAX_CLIENTS);

        System.out.println("JAVA_RESULTS passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }
}
"""


def find_jdk():
    for env_key in ("JAVA_HOME",):
        v = Path(str(Path(shutil.which("javac") or "").resolve().parent.parent)) if not Path(str(Path.home())).exists() else None
    javac = shutil.which("javac")
    java = shutil.which("java")
    if javac and java:
        return javac, java
    for p in (Path("/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin"), Path("/usr/lib/jvm/java-21-openjdk-amd64/bin")):
        if (p / "javac").is_file() and (p / "java").is_file():
            return str(p / "javac"), str(p / "java")
    raise RuntimeError("javac/java not found")


def run_source_checks(sources: dict[str, str]) -> list[str]:
    fails: list[str] = []

    def req(key: str, needle: str, label: str):
        if needle not in sources[key]:
            fails.append(f"FAIL {label}: missing {needle!r} in {key}")

    # VibratorManagerAdapter fail-closed invariants
    for m in (
        "isVibrating",
        "registerVibratorStateListener",
        "unregisterVibratorStateListener",
        "setAlwaysOnEffect",
        "startVendorVibrationSession",
        "startHapticGeneratorSession",
    ):
        req("vib_adp", f'AdapterLog.systemOnly(TAG, "{m}")', f"vib_sysonly_{m}")
    req("vib_adp", "VibratorManagerLogic.checkOwnCaller(uid, Binder.getCallingUid(), opPkg, ownPackage())", "vib_check_caller")
    req("vib_adp", "VibratorManagerLogic.getVibratorIds()", "vib_get_ids")
    req("vib_adp", "public static VibratorManagerAdapter getInstance()", "vib_singleton")

    # AppFunctionManagerAdapter fail-closed invariants
    for m in (
        "executeAppFunction",
        "observeAppFunctions",
        "unregisterAppFunctionObserver",
        "updateAccessFlags",
        "addOnAccessChangedListener",
        "removeOnAccessChangedListener",
        "getAppFunctionStates",
        "getAppFunctionActivityStates",
    ):
        req("af_adp", f'AdapterLog.systemOnly(TAG, "{m}")', f"af_sysonly_{m}")
    req("af_adp", "AppFunctionLogic.checkEnabledOwnOrThrow(", "af_check_enabled")
    req("af_adp", "AppFunctionLogic.requireOwnUser(", "af_require_user")
    req("af_adp", "AppFunctionLogic.requireOwnPackage(", "af_require_pkg")
    req("af_adp", "\n            callback.onError(new ParcelableException(", "af_set_honest_error")
    req("af_adp", "public static AppFunctionManagerAdapter getInstance()", "af_singleton")

    # GraphicsStatsAdapter fail-closed invariants
    req("gs_adp", "\n        GraphicsStatsLogic.validateRequest(packageName, ActivityThread.currentPackageName(),", "gs_validate")
    req("gs_adp", "public static GraphicsStatsAdapter getInstance()", "gs_singleton")

    # ProfilingServiceAdapter fail-closed invariants
    for m in (
        "processTrigger",
        "stopActiveProfiling",
        "registerAnomalyCallback",
        "sendAnomalyProfile",
        "collectAnomalyProfile",
    ):
        req("prof_adp", f'AdapterLog.systemOnly(TAG, "{m}")', f"prof_sysonly_{m}")
    req("prof_adp", "ProfilingLogic.requireOwnPackage(packageName, ownPackage())", "prof_own_pkg")
    req("prof_adp", "ProfilingLogic.requireOwnUidAndPackage(uid, Binder.getCallingUid(),", "prof_own_uid_pkg")
    req("prof_adp", "\n                cb.sendResult(null, keyMostSigBits, keyLeastSigBits,", "prof_immediate_reply")
    req("prof_adp", "fileDescriptor.close();", "prof_fd_close")
    req("prof_adp", "public static ProfilingServiceAdapter getInstance()", "prof_singleton")

    # ProtoLogConfigurationAdapter invariants
    req("pl_adp", "mLogic.registerClient(clientKey(client), args != null);", "pl_reg_client")
    req("pl_adp", "mLogic.registerGroups(clientKey(client), args != null);", "pl_reg_groups")
    req("pl_adp", "mLogic.unregisterClient(clientKey(client));", "pl_unreg_client")
    req("pl_adp", "public static ProtoLogConfigurationAdapter getInstance()", "pl_singleton")

    # OHServiceManager routes + preserved STUB_NULL
    for svc, fqcn in (
        ("vibrator_manager", "adapter.vibrator.VibratorManagerAdapter"),
        ("app_function", "adapter.appfunctions.AppFunctionManagerAdapter"),
        ("graphicsstats", "adapter.graphics.GraphicsStatsAdapter"),
        ("profiling_service", "adapter.profiling.ProfilingServiceAdapter"),
        ("protolog_configuration", "adapter.protolog.ProtoLogConfigurationAdapter"),
    ):
        pat = f'case "{svc}":\n                return getAdapterBinder("{fqcn}");'
        req("osm", pat, f"osm_route_{svc}")
    for stub in ('case "network_management":', 'case "content_capture":', 'case "game":'):
        req("osm", stub, f"osm_preserve_stub_{stub}")

    return fails


def run_once(sources: dict[str, str], javac: str, java: str) -> tuple[int, int, list[str]]:
    src_fails = run_source_checks(sources)
    src_passed = 39 - len(src_fails)
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        logic_files = []
        for k in ("vib_logic", "af_logic", "gs_logic", "prof_logic", "pl_logic"):
            rel = FILES[k].relative_to(ROOT)
            dst = tdp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(sources[k], encoding="utf-8")
            logic_files.append(str(dst))
        drv = tdp / "R5xHostDriver.java"
        drv.write_text(JAVA_DRIVER, encoding="utf-8")
        out_dir = tdp / "classes"
        out_dir.mkdir()
        cp = subprocess.run([javac, "-d", str(out_dir), *logic_files, str(drv)],
                            capture_output=True, text=True)
        if cp.returncode != 0:
            return src_passed, len(src_fails) + 1, src_fails + [f"COMPILE_FAIL: {cp.stderr.strip()[:240]}"]
        rp = subprocess.run([java, "-cp", str(out_dir), "R5xHostDriver"],
                            capture_output=True, text=True)
        m = re.search(r"JAVA_RESULTS passed=(\d+) failed=(\d+)", rp.stdout)
        if not m:
            return src_passed, len(src_fails) + 1, src_fails + [f"RUN_FAIL: {rp.stdout} {rp.stderr}"]
        jp, jf = int(m.group(1)), int(m.group(2))
        java_fails = [ln for ln in rp.stdout.splitlines() if ln.startswith("FAIL")]
        return src_passed + jp, len(src_fails) + jf, src_fails + java_fails


MUTANTS = [
    ("M01_vib_allow_foreign_uid", "vib_logic", "if (uid >= 0 && uid != callingUid)", "if (false && uid != callingUid)"),
    ("M02_vib_allow_foreign_pkg", "vib_logic", "!opPkg.equals(ownPkg)", "false"),
    ("M03_vib_nonzero_caps", "vib_logic", "return 0;", "return 1;"),
    ("M04_vib_drop_is_vibrating_sysonly", "vib_adp", 'throw AdapterLog.systemOnly(TAG, "isVibrating");', "return false;"),
    ("M05_vib_drop_vendor_session_sysonly", "vib_adp", 'throw AdapterLog.systemOnly(TAG, "startVendorVibrationSession");', "return null;"),
    ("M06_vib_drop_haptic_gen_sysonly", "vib_adp", 'throw AdapterLog.systemOnly(TAG, "startHapticGeneratorSession");', "return;"),
    ("M07_af_allow_cross_user", "af_logic", "userId != ownUserId && userId != USER_CURRENT && userId != USER_CURRENT_OR_SELF", "false"),
    ("M08_af_allow_foreign_pkg", "af_logic", "!pkg.equals(ownPkg)", "false"),
    ("M09_af_allow_foreign_target", "af_logic", "!targetPkg.equals(ownPkg)", "false"),
    ("M10_af_enabled_returns_true", "af_logic", "return false;", "return true;"),
    ("M11_af_drop_execute_sysonly", "af_adp", 'throw AdapterLog.systemOnly(TAG, "executeAppFunction");', "return null;"),
    ("M12_af_drop_observe_sysonly", "af_adp", 'throw AdapterLog.systemOnly(TAG, "observeAppFunctions");', "return;"),
    ("M13_af_drop_update_flags_sysonly", "af_adp", 'throw AdapterLog.systemOnly(TAG, "updateAccessFlags");', "return true;"),
    ("M14_af_set_fakes_success", "af_adp", 'callback.onError(new ParcelableException(', 'callback.onSuccess(); if (false) callback.onError(new ParcelableException('),
    ("M15_gs_allow_foreign_pkg", "gs_logic", "!packageName.equals(ownPkg)", "false"),
    ("M16_gs_allow_null_callback", "gs_logic", "if (!hasCallback)", "if (false)"),
    ("M17_gs_drop_validate_call", "gs_adp", "GraphicsStatsLogic.validateRequest(packageName, ActivityThread.currentPackageName(),", "if (false) GraphicsStatsLogic.validateRequest(packageName, ActivityThread.currentPackageName(),"),
    ("M18_prof_allow_foreign_pkg", "prof_logic", "!pkg.equals(ownPkg)", "false"),
    ("M19_prof_allow_foreign_uid", "prof_logic", "if (uid != callingUid)", "if (false)"),
    ("M20_prof_drop_process_trigger_sysonly", "prof_adp", 'throw AdapterLog.systemOnly(TAG, "processTrigger");', "return;"),
    ("M21_prof_drop_anomaly_sysonly", "prof_adp", 'throw AdapterLog.systemOnly(TAG, "collectAnomalyProfile");', "return;"),
    ("M22_prof_leak_fd", "prof_adp", "fileDescriptor.close();", "// leaked fd"),
    ("M23_prof_drop_immediate_reply", "prof_adp", "cb.sendResult(null, keyMostSigBits, keyLeastSigBits,", "if (false) cb.sendResult(null, keyMostSigBits, keyLeastSigBits,"),
    ("M24_pl_allow_null_client", "pl_logic", "if (clientKey == null) {\n            throw new IllegalArgumentException", "if (false) {\n            throw new IllegalArgumentException"),
    ("M25_pl_unbounded_clients", "pl_logic", "return size() > MAX_CLIENTS;", "return false;"),
    ("M26_osm_drop_vibrator_route", "osm", 'case "vibrator_manager":\n                return getAdapterBinder("adapter.vibrator.VibratorManagerAdapter");', 'case "vibrator_manager":\n                return null;'),
    ("M27_osm_drop_protolog_route", "osm", 'case "protolog_configuration":\n                return getAdapterBinder("adapter.protolog.ProtoLogConfigurationAdapter");', 'case "protolog_configuration":\n                return null;'),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    javac, java = find_jdk()
    base = {k: p.read_text(encoding="utf-8") for k, p in FILES.items()}
    passed, failed, details = run_once(base, javac, java)
    for d in details:
        print(d)
    print(f"passed={passed} failed={failed}")
    if failed > 0:
        return 1

    if args.selftest_mutations:
        def test_mutant(m):
            name, key, target, repl = m
            if target not in base[key]:
                return name, "NO_MATCH"
            mutated = dict(base)
            mutated[key] = base[key].replace(target, repl, 1)
            _, mf, _ = run_once(mutated, javac, java)
            return name, ("KILLED" if mf > 0 else "SURVIVED")

        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(test_mutant, MUTANTS))
        killed = sum(1 for _, st in results if st == "KILLED")
        for name, st in results:
            if st != "KILLED":
                print(f"MUTANT {name}: {st}")
        print(f"mutants_killed={killed}/{len(MUTANTS)}")
        if killed != len(MUTANTS):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
