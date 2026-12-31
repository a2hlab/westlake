#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r5z:
  A. Fundamental OH 7.0 input:system-back fix in oh_input_bridge.cpp
     (real host g++ execution of planKeyPublish() + ConvertAndPublishKey contract)
  B. 5 new Route B AOSP 17 service adapters (85 -> 90 verified routes):
     - blob_store (BlobStoreLogic + BlobStoreManagerAdapter)
     - consumer_ir (ConsumerIrLogic + ConsumerIrServiceAdapter)
     - wifip2p (WifiP2pLogic + WifiP2pManagerAdapter)
     - wifiaware (WifiAwareLogic + WifiAwareManagerAdapter)
     - wifirtt (WifiRttLogic + WifiRttManagerAdapter)
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
AB = ROOT / "src" / "framework" / "app-bridge"

FILES = {
    "input_cpp": AB / "window" / "jni" / "oh_input_bridge.cpp",
    "blob_logic": AB / "blob" / "java" / "BlobStoreLogic.java",
    "blob_adp": AB / "blob" / "java" / "BlobStoreManagerAdapter.java",
    "ir_logic": AB / "hardware" / "java" / "ConsumerIrLogic.java",
    "ir_adp": AB / "hardware" / "java" / "ConsumerIrServiceAdapter.java",
    "p2p_logic": AB / "wifi" / "java" / "WifiP2pLogic.java",
    "p2p_adp": AB / "wifi" / "java" / "WifiP2pManagerAdapter.java",
    "aware_logic": AB / "wifi" / "java" / "WifiAwareLogic.java",
    "aware_adp": AB / "wifi" / "java" / "WifiAwareManagerAdapter.java",
    "rtt_logic": AB / "wifi" / "java" / "WifiRttLogic.java",
    "rtt_adp": AB / "wifi" / "java" / "WifiRttManagerAdapter.java",
    "osm": AB / "core" / "java" / "OHServiceManager.java",
}

CPP_DRIVER_TAIL = r"""
#include <iostream>
int main() {
    int passed = 0, failed = 0;
    auto check = [&](const char* name, bool cond) {
        if (cond) passed++;
        else { failed++; std::cout << "CPP_FAIL: " << name << "\n"; }
    };

    // 1. Unpaired KEYCODE_BACK ACTION_UP (OHOS uinput -K -d 2 -u 2 / MMI) -> MUST synthesize DOWN
    int64_t kd = 0, bd = 0;
    KeyPublishPlan p1 = planKeyPublish(AKEYCODE_BACK, 1, 1000000LL, kd, bd);
    check("back_unpaired_up_synth", p1.synthesizeDown && p1.downTimeNs == 1000000LL && bd == 0);

    // 2. Second consecutive unpaired KEYCODE_BACK ACTION_UP -> STILL synthesizes DOWN
    KeyPublishPlan p2 = planKeyPublish(AKEYCODE_BACK, 1, 2000000LL, kd, bd);
    check("back_second_unpaired_up_synth", p2.synthesizeDown && p2.downTimeNs == 2000000LL && bd == 0);

    // 3. Real paired KEYCODE_BACK ACTION_DOWN followed by ACTION_UP -> NO duplicate DOWN
    KeyPublishPlan p3d = planKeyPublish(AKEYCODE_BACK, 0, 3000000LL, kd, bd);
    check("back_paired_down", !p3d.synthesizeDown && p3d.downTimeNs == 3000000LL && bd == 3000000LL);
    KeyPublishPlan p3u = planKeyPublish(AKEYCODE_BACK, 1, 3050000LL, kd, bd);
    check("back_paired_up_no_synth", !p3u.synthesizeDown && p3u.downTimeNs == 3000000LL && bd == 0);

    // 4. Subsequent unpaired BACK UP after a paired BACK -> synthesizes DOWN again (bd was cleared!)
    KeyPublishPlan p4 = planKeyPublish(AKEYCODE_BACK, 1, 4000000LL, kd, bd);
    check("back_after_paired_resets_bd", p4.synthesizeDown && p4.downTimeNs == 4000000LL && bd == 0);

    // 5. Unrelated key DOWN does NOT suppress BACK unpaired UP synthesis
    KeyPublishPlan p5k = planKeyPublish(29 /* A */, 0, 5000000LL, kd, bd);
    check("other_key_down", !p5k.synthesizeDown && kd == 5000000LL && bd == 0);
    KeyPublishPlan p5b = planKeyPublish(AKEYCODE_BACK, 1, 5100000LL, kd, bd);
    check("back_isolated_from_other_key", p5b.synthesizeDown && p5b.downTimeNs == 5100000LL && kd == 5000000LL);

    // 6. Non-BACK key UP pairs with kd and clears kd (no synthesis)
    KeyPublishPlan p6 = planKeyPublish(29 /* A */, 1, 5200000LL, kd, bd);
    check("other_key_up_clears_kd", !p6.synthesizeDown && p6.downTimeNs == 5000000LL && kd == 0);

    // 7. Unpaired non-BACK key UP uses own eventTime and never synthesizes DOWN
    KeyPublishPlan p7 = planKeyPublish(66 /* ENTER */, 1, 6000000LL, kd, bd);
    check("other_key_unpaired_no_synth", !p7.synthesizeDown && p7.downTimeNs == 6000000LL && kd == 0);

    std::cout << "CPP_SUMMARY passed=" << passed << " failed=" << failed << "\n";
    return failed == 0 ? 0 : 1;
}
"""

JAVA_DRIVER = r"""
import adapter.blob.BlobStoreLogic;
import adapter.hardware.ConsumerIrLogic;
import adapter.wifi.WifiAwareLogic;
import adapter.wifi.WifiP2pLogic;
import adapter.wifi.WifiRttLogic;

public class R5zHostDriver {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond) {
        if (cond) passed++;
        else { failed++; System.out.println("FAIL: " + name); }
    }

    private static void checkThrows(String name, Class<? extends Throwable> cls, Runnable r) {
        try {
            r.run();
            failed++;
            System.out.println("FAIL (no throw): " + name);
        } catch (Throwable t) {
            if (cls.isInstance(t)) passed++;
            else { failed++; System.out.println("FAIL (wrong throw " + t + "): " + name); }
        }
    }

    public static void main(String[] args) {
        // 1. BlobStoreLogic
        check("blob_quota_zero", BlobStoreLogic.getRemainingLeaseQuotaBytes() == 0L);
        BlobStoreLogic.checkOwnPackage("com.app", "com.app");
        passed++;
        checkThrows("blob_empty_pkg", IllegalArgumentException.class,
                () -> BlobStoreLogic.checkOwnPackage("", "com.app"));
        checkThrows("blob_foreign_pkg", SecurityException.class,
                () -> BlobStoreLogic.checkOwnPackage("com.evil", "com.app"));
        checkThrows("blob_null_arg", IllegalArgumentException.class,
                () -> BlobStoreLogic.checkNonNull(null, "blobHandle"));

        // 2. ConsumerIrLogic
        check("ir_no_emitter", !ConsumerIrLogic.hasIrEmitter());
        int[] f1 = ConsumerIrLogic.getCarrierFrequencies();
        int[] f2 = ConsumerIrLogic.getCarrierFrequencies();
        check("ir_empty_fresh", f1.length == 0 && f1 != f2);
        ConsumerIrLogic.checkOwnPackage("com.app", "com.app");
        ConsumerIrLogic.checkOwnPackage(null, "com.app");
        ConsumerIrLogic.validateTransmitArgs(38000, new int[]{500, 500});
        passed += 3;
        checkThrows("ir_foreign_pkg", SecurityException.class,
                () -> ConsumerIrLogic.checkOwnPackage("com.evil", "com.app"));
        checkThrows("ir_bad_freq", IllegalArgumentException.class,
                () -> ConsumerIrLogic.validateTransmitArgs(0, new int[]{500}));
        checkThrows("ir_empty_pattern", IllegalArgumentException.class,
                () -> ConsumerIrLogic.validateTransmitArgs(38000, new int[0]));

        // 3. WifiP2pLogic
        check("p2p_features_zero", WifiP2pLogic.getSupportedFeatures() == 0L);
        WifiP2pLogic p2p = new WifiP2pLogic();
        Object l1 = new Object();
        check("p2p_reg_new", p2p.registerListener(l1));
        check("p2p_reg_dup", !p2p.registerListener(l1));
        check("p2p_unreg_ok", p2p.unregisterListener(l1));
        check("p2p_unreg_miss", !p2p.unregisterListener(l1));
        for (int i = 0; i < WifiP2pLogic.MAX_LISTENERS + 10; i++) {
            p2p.registerListener(new Object());
        }
        check("p2p_bounded_lru", p2p.listenerCount() == WifiP2pLogic.MAX_LISTENERS);
        checkThrows("p2p_foreign_pkg", SecurityException.class,
                () -> WifiP2pLogic.checkOwnPackage("com.evil", "com.app"));
        checkThrows("p2p_null_listener", IllegalArgumentException.class,
                () -> p2p.registerListener(null));

        // 4. WifiAwareLogic
        check("aware_disabled", !WifiAwareLogic.isUsageEnabled());
        check("aware_not_attached", !WifiAwareLogic.isDeviceAttached());
        check("aware_no_instant", !WifiAwareLogic.isInstantCommunicationModeEnabled());
        check("aware_no_dp_ch", !WifiAwareLogic.isSetChannelOnDataPathSupported());
        checkThrows("aware_foreign_pkg", SecurityException.class,
                () -> WifiAwareLogic.checkOwnPackage("com.evil", "com.app"));
        checkThrows("aware_null_cb", IllegalArgumentException.class,
                () -> WifiAwareLogic.checkNonNull(null, "callback"));

        // 5. WifiRttLogic
        check("rtt_unavail", !WifiRttLogic.isAvailable());
        check("rtt_fail_code", WifiRttLogic.failureCode() == 2);
        checkThrows("rtt_foreign_pkg", SecurityException.class,
                () -> WifiRttLogic.checkOwnPackage("com.evil", "com.app"));
        checkThrows("rtt_null_cb", IllegalArgumentException.class,
                () -> WifiRttLogic.checkNonNull(null, "callback"));

        System.out.println("JAVA_SUMMARY passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }
}
"""


def find_tools():
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not (javac and java):
        for cand in (
            Path("/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin"),
            Path("/usr/lib/jvm/java-21-openjdk-amd64/bin"),
            Path("/usr/lib/jvm/java-17-openjdk-amd64/bin"),
        ):
            if (cand / "javac").is_file() and (cand / "java").is_file():
                javac, java = str(cand / "javac"), str(cand / "java")
                break
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not (javac and java and cxx):
        raise RuntimeError(f"missing host tool: javac={javac} java={java} cxx={cxx}")
    return javac, java, cxx


def extract_cpp_plan(cpp_src: str) -> str:
    m = re.search(
        r"(struct KeyPublishPlan\s*\{.*?\};\s*\n\s*inline KeyPublishPlan planKeyPublish\b.*?\n\})",
        cpp_src,
        re.S,
    )
    if not m:
        raise ValueError("planKeyPublish not found in oh_input_bridge.cpp")
    return "#include <cstdint>\nconstexpr int32_t AKEYCODE_BACK = 4;\n" + m.group(1) + "\n"


def run_suite(texts: dict[str, str], run_cpp: bool = True, run_java: bool = True) -> tuple[int, int, list[str]]:
    passed = 0
    fails: list[str] = []

    def check(name: str, cond: bool):
        nonlocal passed
        if cond:
            passed += 1
        else:
            fails.append(name)

    ic = texts["input_cpp"]
    osm = texts["osm"]
    ba = texts["blob_adp"]
    ia = texts["ir_adp"]
    pa = texts["p2p_adp"]
    aa = texts["aware_adp"]
    ra = texts["rtt_adp"]

    # A. System-Back C++ wiring checks
    check("cpp_gesture_back_down", "int64_t backDownNs = 0;" in ic)
    check("cpp_calls_plan", "plan = planKeyPublish(androidKeyCode, androidAction, eventTimeNs, g.keyDownNs, g.backDownNs);" in ic)
    check("cpp_synthesizes_down",
          "if (plan.synthesizeDown) {" in ic
          and "injectKeyEvent(\n            sessionId, /*action=*/0, androidKeyCode, androidMetaState," in ic)
    check("cpp_fails_fast_on_down_err", "if (downRc != 0) {" in ic and "return downRc;" in ic)
    check("cpp_erases_gesture_on_unreg", "\n    eraseSessionGestureState(sessionId);" in ic)

    # B. OHServiceManager 85 -> 90 routes + STUB_NULL preserved
    check("osm_blob_store", '\n            case "blob_store":' in osm and 'getAdapterBinder("adapter.blob.BlobStoreManagerAdapter")' in osm)
    check("osm_consumer_ir", '\n            case "consumer_ir":' in osm and 'getAdapterBinder("adapter.hardware.ConsumerIrServiceAdapter")' in osm)
    check("osm_wifip2p", '\n            case "wifip2p":' in osm and 'getAdapterBinder("adapter.wifi.WifiP2pManagerAdapter")' in osm)
    check("osm_wifiaware", '\n            case "wifiaware":' in osm and 'getAdapterBinder("adapter.wifi.WifiAwareManagerAdapter")' in osm)
    check("osm_wifirtt", '\n            case "wifirtt":' in osm and 'getAdapterBinder("adapter.wifi.WifiRttManagerAdapter")' in osm)
    check("osm_stub_null_preserved",
          '\n            case "network_management":' in osm
          and '\n            case "content_capture":' in osm
          and '\n            case "game":' in osm)

    # C. Adapter contracts (non-blocking callbacks + fail-closed privileged APIs)
    check("blob_wait_for_idle_nonblock", "\n        remoteCallback.sendResult(null);" in ba)
    check("blob_query_user_denied", 'throw denySystemOnly("queryBlobsForUser");' in ba)
    check("blob_delete_denied", 'throw denySystemOnly("deleteBlob");' in ba)
    check("ir_has_emitter_false", "return ConsumerIrLogic.hasIrEmitter();" in ia)
    check("p2p_miracast_denied", 'throw denySystemOnly("setMiracastMode");' in pa)
    check("p2p_wfd_perm_denied", 'throw denySystemOnly("checkConfigureWifiDisplayPermission");' in pa)
    check("aware_connect_replies_fail",
          "\n        callback.onConnectFail(WifiAwareLogic.CONNECT_FAIL_REASON_UNAVAILABLE);" in aa)
    check("aware_paired_replies_empty", "\n        resultsCallback.onResult(new ArrayList<>());" in aa)
    check("aware_params_denied", 'throw denySystemOnly("setAwareParams");' in aa)
    check("aware_mac_denied", 'throw denySystemOnly("requestMacAddresses");' in aa)
    check("rtt_start_replies_fail",
          aa != "" and ra.count("\n        callback.onRangingFailure(WifiRttLogic.failureCode());") == 2)
    check("rtt_prox_name_denied", 'throw denySystemOnly("setProximityDetectionDeviceName");' in ra)

    javac, java, cxx = find_tools()

    if run_cpp:
        try:
            snippet = extract_cpp_plan(ic)
        except Exception as e:
            fails.append(f"cpp_extract: {e}")
            return passed, len(fails), fails
        with tempfile.TemporaryDirectory(prefix="r5z_cpp_") as td:
            src = Path(td) / "test_back.cpp"
            exe = Path(td) / "test_back"
            src.write_text(snippet + CPP_DRIVER_TAIL, encoding="utf-8")
            c = subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-o", str(exe), str(src)],
                               capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("cpp_compile: " + (c.stderr or c.stdout).strip()[:200])
                return passed, len(fails), fails
            r = subprocess.run([str(exe)], capture_output=True, text=True)
            m = re.search(r"CPP_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("cpp_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"cpp_failed={m.group(2)}")

    if run_java:
        with tempfile.TemporaryDirectory(prefix="r5z_java_") as td:
            td_p = Path(td)
            src_files = []
            for key in ("blob_logic", "ir_logic", "p2p_logic", "aware_logic", "rtt_logic"):
                txt = texts[key]
                m = re.search(r"^\s*package\s+([\w.]+)\s*;", txt, re.M)
                pkg_dir = td_p / Path(*m.group(1).split("."))
                pkg_dir.mkdir(parents=True, exist_ok=True)
                jf = pkg_dir / FILES[key].name
                jf.write_text(txt, encoding="utf-8")
                src_files.append(str(jf))
            drv = td_p / "R5zHostDriver.java"
            drv.write_text(JAVA_DRIVER, encoding="utf-8")
            src_files.append(str(drv))
            c = subprocess.run([javac, "-d", str(td_p)] + src_files, capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("java_compile: " + (c.stderr or c.stdout).strip()[:200])
                return passed, len(fails), fails
            r = subprocess.run([java, "-cp", str(td_p), "R5zHostDriver"], capture_output=True, text=True)
            m = re.search(r"JAVA_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("java_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"java_failed={m.group(2)}")

    return passed, len(fails), fails


MUTATIONS = [
    # C++ input:system-back mutations (killed by real host g++ execution!)
    ("M01_back_no_synth_on_unpaired_up", "input_cpp",
     "        return {true, eventTimeNs};", "        return {false, eventTimeNs};"),
    ("M02_back_double_down_when_paired", "input_cpp",
     "            return {false, dt};", "            return {true, dt};"),
    ("M03_back_leak_backDownNs", "input_cpp",
     "            backDownNs = 0;\n            return {false, dt};",
     "            // leaked backDownNs\n            return {false, dt};"),
    ("M04_back_wrong_down_time_on_paired_up", "input_cpp",
     "            return {false, dt};", "            return {false, eventTimeNs};"),
    ("M05_other_key_synthesizes_down", "input_cpp",
     "    keyDownNs = 0;\n    return {false, dt};",
     "    keyDownNs = 0;\n    return {true, dt};"),
    ("M06_other_key_leaks_keyDownNs", "input_cpp",
     "    keyDownNs = 0;\n    return {false, dt};",
     "    // leaked keyDownNs\n    return {false, dt};"),
    ("M07_cpp_drop_synth_inject", "input_cpp",
     "if (plan.synthesizeDown) {", "if (false && plan.synthesizeDown) {"),
    ("M08_cpp_drop_unreg_cleanup", "input_cpp",
     "\n    eraseSessionGestureState(sessionId);", "\n    // skipped gesture cleanup"),
    # Java logic mutations (killed by real JVM execution!)
    ("M09_blob_quota_nonzero", "blob_logic", "return 0L;", "return 1024L;"),
    ("M10_blob_foreign_pkg_allow", "blob_logic",
     'throw new SecurityException("Foreign package blob_store access denied: " + requestedPkg);',
     'if (false) throw new SecurityException("Foreign package blob_store access denied: " + requestedPkg);'),
    ("M11_ir_emitter_true", "ir_logic",
     "public static boolean hasIrEmitter() {\n        return false;",
     "public static boolean hasIrEmitter() {\n        return true;"),
    ("M12_ir_bad_freq_ok", "ir_logic",
     'throw new IllegalArgumentException("carrierFrequency must be positive: " + carrierFrequency);',
     'if (false) throw new IllegalArgumentException("carrierFrequency must be positive: " + carrierFrequency);'),
    ("M13_ir_foreign_pkg_allow", "ir_logic",
     'throw new SecurityException("Foreign package consumer_ir access denied: " + requestedPkg);',
     'if (false) throw new SecurityException("Foreign package consumer_ir access denied: " + requestedPkg);'),
    ("M14_p2p_features_nonzero", "p2p_logic", "return 0L;", "return 1L;"),
    ("M15_p2p_unbounded_lru", "p2p_logic",
     "if (mListeners.size() >= MAX_LISTENERS)", "if (false && mListeners.size() >= MAX_LISTENERS)"),
    ("M16_p2p_foreign_pkg_allow", "p2p_logic",
     'throw new SecurityException("Foreign package wifip2p access denied: " + requestedPkg);',
     'if (false) throw new SecurityException("Foreign package wifip2p access denied: " + requestedPkg);'),
    ("M17_aware_enabled_true", "aware_logic",
     "public static boolean isUsageEnabled() {\n        return false;",
     "public static boolean isUsageEnabled() {\n        return true;"),
    ("M18_aware_foreign_pkg_allow", "aware_logic",
     'throw new SecurityException("Foreign package wifiaware access denied: " + requestedPkg);',
     'if (false) throw new SecurityException("Foreign package wifiaware access denied: " + requestedPkg);'),
    ("M19_rtt_avail_true", "rtt_logic",
     "public static boolean isAvailable() {\n        return false;",
     "public static boolean isAvailable() {\n        return true;"),
    ("M20_rtt_wrong_fail_code", "rtt_logic",
     "STATUS_CODE_FAIL_RTT_NOT_AVAILABLE = 2;", "STATUS_CODE_FAIL_RTT_NOT_AVAILABLE = 0;"),
    # Adapter & OHServiceManager mutations
    ("M21_blob_wait_hangs", "blob_adp",
     "\n        remoteCallback.sendResult(null);", "\n        // dropped callback"),
    ("M22_blob_delete_open", "blob_adp", 'throw denySystemOnly("deleteBlob");', "return;"),
    ("M23_p2p_miracast_open", "p2p_adp", 'throw denySystemOnly("setMiracastMode");', "return;"),
    ("M24_aware_connect_hangs", "aware_adp",
     "\n        callback.onConnectFail(WifiAwareLogic.CONNECT_FAIL_REASON_UNAVAILABLE);",
     "\n        // dropped connect fail"),
    ("M25_aware_params_open", "aware_adp", 'throw denySystemOnly("setAwareParams");', "return;"),
    ("M26_rtt_start_hangs", "rtt_adp",
     "\n        callback.onRangingFailure(WifiRttLogic.failureCode());",
     "\n        // dropped failure"),
    ("M27_rtt_prox_open", "rtt_adp", 'throw denySystemOnly("setProximityDetectionDeviceName");', "return;"),
    ("M28_osm_drop_blob_store", "osm", '\n            case "blob_store":', '\n            // case "blob_store":'),
    ("M29_osm_drop_wifip2p", "osm", '\n            case "wifip2p":', '\n            // case "wifip2p":'),
    ("M30_osm_drop_wifirtt", "osm", '\n            case "wifirtt":', '\n            // case "wifirtt":'),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    texts = {k: p.read_text(encoding="utf-8") for k, p in FILES.items()}
    passed, failed, fails = run_suite(texts, run_cpp=True, run_java=True)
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
            _, f, _ = run_suite(mutated, run_cpp=(key == "input_cpp"), run_java=key.endswith("_logic"))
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
