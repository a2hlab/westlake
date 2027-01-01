#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r6b SplashScreenHandoff port (upstream aa61dc4):
  - SplashScreenHandoffLogic (pure JVM color/opacity/gating checks)
  - SplashScreenHandoff (once-per-token WeakHashMap, first-frame OnDrawListener ->
    attachHostWindow -> decor.addView -> OnPreDrawListener -> postOnAnimation ->
    SplashScreenManagerGlobal.handOverSplashScreenView, cleanup on destroyed/removed listener)
  - ActivityClientControllerAdapter.activityResumed wiring BEFORE isInProcess/re-resume returns
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ACT = ROOT / "src" / "framework" / "app-bridge" / "activity" / "java"

FILES = {
    "logic": ACT / "SplashScreenHandoffLogic.java",
    "handoff": ACT / "SplashScreenHandoff.java",
    "acc": ACT / "ActivityClientControllerAdapter.java",
}

JAVA_DRIVER = r"""
import adapter.activity.SplashScreenHandoffLogic;

public class R6bSplashDriver {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond) {
        if (cond) passed++;
        else { failed++; System.out.println("FAIL: " + name); }
    }

    public static void main(String[] args) {
        Object tok = new Object();
        Object act = new Object();
        check("gate_true", SplashScreenHandoffLogic.shouldHandoff(tok, act, true));
        check("gate_flag_false", !SplashScreenHandoffLogic.shouldHandoff(tok, act, false));
        check("gate_null_tok", !SplashScreenHandoffLogic.shouldHandoff(null, act, true));
        check("gate_null_act", !SplashScreenHandoffLogic.shouldHandoff(tok, null, true));

        check("alpha_null", SplashScreenHandoffLogic.nonTransparentOrNull(null) == null);
        check("alpha_zero_rejected", SplashScreenHandoffLogic.nonTransparentOrNull(0x00123456) == null);
        check("alpha_nonzero_kept", Integer.valueOf(0x80123456).equals(
                SplashScreenHandoffLogic.nonTransparentOrNull(0x80123456)));
        check("alpha_opaque_kept", Integer.valueOf(0xFFABCDEF).equals(
                SplashScreenHandoffLogic.nonTransparentOrNull(0xFFABCDEF)));

        check("fallback_night_black",
                SplashScreenHandoffLogic.fallbackBackgroundColor(true) == 0xFF000000);
        check("fallback_day_white",
                SplashScreenHandoffLogic.fallbackBackgroundColor(false) == 0xFFFFFFFF);
        check("force_opaque_sets_ff",
                SplashScreenHandoffLogic.forceOpaque(0x00112233) == 0xFF112233);
        check("force_opaque_preserves_rgb",
                SplashScreenHandoffLogic.forceOpaque(0x80ABCDEF) == 0xFFABCDEF);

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
    if not (javac and java):
        raise RuntimeError(f"missing host tool: javac={javac} java={java}")
    return javac, java


def run_suite(texts: dict[str, str], run_java: bool = True) -> tuple[int, int, list[str]]:
    passed = 0
    fails: list[str] = []

    def check(name: str, cond: bool):
        nonlocal passed
        if cond:
            passed += 1
        else:
            fails.append(name)

    h = texts["handoff"]
    acc = texts["acc"]

    # A. SplashScreenHandoff lifecycle & AOSP contract
    check("handoff_once_per_token", "if (sStarted.put(token, Boolean.TRUE) != null) return;" in h)
    check("handoff_checks_exit_listener_before_build",
          "if (!SplashScreen.SplashScreenManagerGlobal.getInstance().containsExitListener(token)) return;" in h)
    check("handoff_attaches_host_window", "view.attachHostWindow(activity.getWindow());" in h)
    check("handoff_adds_to_decor", "decor.addView(view);" in h)
    check("handoff_calls_handover", "global.handOverSplashScreenView(token, view);" in h)
    check("handoff_removes_on_destroyed",
          "if (activity.isDestroyed() || !global.containsExitListener(token)) {\n            view.remove();" in h)
    check("handoff_uses_manifest_theme", "int themeId = info != null ? info.getThemeResource() : 0;" in h)
    check("handoff_uses_adapter_log", "AdapterLog.i(TAG," in h)

    # B. ActivityClientControllerAdapter wiring & ordering BEFORE isInProcess early return
    check("acc_calls_maybe_handoff", "maybeHandoffSplashScreen(token, handleSplashScreenExit);" in acc)
    check("acc_calls_on_resumed", "SplashScreenHandoff.onResumed(token, activity);" in acc)
    m_res = acc.find("public void activityResumed(IBinder token, boolean handleSplashScreenExit)")
    m_call = acc.find("maybeHandoffSplashScreen(token, handleSplashScreenExit);", m_res)
    m_inproc = acc.find("if (AdapterTaskManager.getInstance().isInProcess(token))", m_res)
    check("acc_handoff_before_inprocess_return", m_res >= 0 and m_call > m_res and m_inproc > m_call)

    if run_java:
        javac, java = find_tools()
        with tempfile.TemporaryDirectory(prefix="r6b_splash_") as td:
            td_p = Path(td)
            pkg_dir = td_p / "adapter" / "activity"
            pkg_dir.mkdir(parents=True, exist_ok=True)
            lf = pkg_dir / "SplashScreenHandoffLogic.java"
            lf.write_text(texts["logic"], encoding="utf-8")
            drv = td_p / "R6bSplashDriver.java"
            drv.write_text(JAVA_DRIVER, encoding="utf-8")
            c = subprocess.run([javac, "-d", str(td_p), str(lf), str(drv)], capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("java_compile: " + (c.stderr or c.stdout).strip()[:240])
                return passed, len(fails), fails
            r = subprocess.run([java, "-cp", str(td_p), "R6bSplashDriver"], capture_output=True, text=True)
            m = re.search(r"JAVA_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("java_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"java_failed={m.group(2)}")

    return passed, len(fails), fails


MUTATIONS = [
    ("M01_ignore_exit_flag", "logic",
     "return handleSplashScreenExit && token != null && activity != null;",
     "return token != null && activity != null;"),
    ("M02_allow_null_activity", "logic",
     "return handleSplashScreenExit && token != null && activity != null;",
     "return handleSplashScreenExit && token != null;"),
    ("M03_accept_transparent_color", "logic",
     "return alpha != 0 ? color : null;",
     "return color;"),
    ("M04_swap_day_night_fallback", "logic",
     "return isNightMode ? COLOR_BLACK : COLOR_WHITE;",
     "return isNightMode ? COLOR_WHITE : COLOR_BLACK;"),
    ("M05_drop_force_opaque", "logic",
     "return color | 0xFF000000;",
     "return color;"),
    ("M06_allow_duplicate_handoff", "handoff",
     "if (sStarted.put(token, Boolean.TRUE) != null) return;",
     "// dropped dedup"),
    ("M07_skip_listener_check", "handoff",
     "if (!SplashScreen.SplashScreenManagerGlobal.getInstance().containsExitListener(token)) return;",
     "// dropped listener check"),
    ("M08_skip_attach_host_window", "handoff",
     "view.attachHostWindow(activity.getWindow());",
     "// dropped attachHostWindow"),
    ("M09_skip_handover_call", "handoff",
     "global.handOverSplashScreenView(token, view);",
     "// dropped handOverSplashScreenView"),
    ("M10_leak_view_on_destroyed", "handoff",
     "if (activity.isDestroyed() || !global.containsExitListener(token)) {\n            view.remove();",
     "if (activity.isDestroyed() || !global.containsExitListener(token)) {\n            // leaked"),
    ("M11_drop_acc_wiring", "acc",
     "maybeHandoffSplashScreen(token, handleSplashScreenExit);",
     "// dropped splash handoff"),
    ("M12_drop_on_resumed_call", "acc",
     "SplashScreenHandoff.onResumed(token, activity);",
     "// dropped onResumed"),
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
            _, f, _ = run_suite(mutated, run_java=(key == "logic"))
            return name, "KILLED" if f > 0 else "SURVIVED"

        with ThreadPoolExecutor(max_workers=6) as ex:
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
