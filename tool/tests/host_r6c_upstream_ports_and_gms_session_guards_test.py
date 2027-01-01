#!/usr/bin/env python3
"""Host + mutation test suite for Round r6c platform fixes & upstream parity ports:

1. MainSessionHideGuardLogic + WindowSessionAdapter stale main-window hide guard
   (fixes RC-47/RC-52/RC-54/RC-72 PENDING_BACKGROUND / DisallowActivationFromPendingBackground race)
2. ScreenLayoutLogic + AppSchedulerBridge/DisplayConfigurationBuilder (upstream 3a1d930:
   AOSP Configuration.reduceScreenLayout so <480dp phones report SIZE_NORMAL instead of SIZE_SMALL)
3. ActivityAffinityLogic + ActivityClientControllerAdapter.finishActivityAffinity (upstream 8f32498)
   + AppSchedulerBridge OAuth URI log redaction (upstream b6361f3)
4. SplashScreenHandoffLogic + SplashScreenHandoff 8/8 lifecycle boundary guards (upstream 5ac6c0e/668a647)
5. WindowCallbackBridge focus-gain avoid-area refresh (4836007) + WindowIdImpl focus observers (83ac0c1)
6. ActivityTaskManagerAdapter implicit CATEGORY_HOME + WebLinkDialog fallback (c970427) +
   SameAppSubProcessManager CTRL_DELIVER_BROADCAST (6e48c0d) & CTRL_START_ACTIVITY (3ab1ac9)
7. BroadcastBurstGuardLogic + ActivityManagerAdapter non-M4-03 CES storm guard
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

LOGIC_FILES = {
    "adapter/window/MainSessionForegroundResyncLogic.java": (
        REPO_ROOT / "src/framework/app-bridge/window/java/MainSessionForegroundResyncLogic.java"
    ),
    "adapter/window/ScreenLayoutLogic.java": (
        REPO_ROOT / "src/framework/app-bridge/window/java/ScreenLayoutLogic.java"
    ),
    "adapter/activity/ActivityAffinityLogic.java": (
        REPO_ROOT / "src/framework/app-bridge/activity/java/ActivityAffinityLogic.java"
    ),
    "adapter/activity/SplashScreenHandoffLogic.java": (
        REPO_ROOT / "src/framework/app-bridge/activity/java/SplashScreenHandoffLogic.java"
    ),
    "adapter/broadcast/BroadcastBurstGuardLogic.java": (
        REPO_ROOT / "src/framework/app-bridge/broadcast/java/BroadcastBurstGuardLogic.java"
    ),
}

HARNESS_JAVA = r"""
import adapter.activity.ActivityAffinityLogic;
import adapter.activity.SplashScreenHandoffLogic;
import adapter.broadcast.BroadcastBurstGuardLogic;
import adapter.window.MainSessionForegroundResyncLogic;
import adapter.window.ScreenLayoutLogic;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public final class R6cHostHarness {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond) {
        if (cond) {
            passed++;
        } else {
            failed++;
            System.err.println("FAIL: " + name);
        }
    }

    public static void main(String[] args) {
        testMainSessionForegroundResync();
        testScreenLayout();
        testActivityAffinityAndRedact();
        testSplashBoundaryGuards();
        testBroadcastBurstGuard();
        System.out.println("R6C_HOST_HARNESS passed=" + passed + " failed=" + failed);
        if (failed != 0) System.exit(1);
    }

    private static void testMainSessionForegroundResync() {
        MainSessionForegroundResyncLogic.resetForTests();
        // Normal active relayout: not deferred, not server-deactivated -> no resync IPC
        check("resync_normal_active_false",
                !MainSessionForegroundResyncLogic.needsHideBeforeShow(false, 1134, true));
        // Deferred hide (covered by headless Activity that finished without showing a window) -> MUST resync!
        check("resync_deferred_hide_true",
                MainSessionForegroundResyncLogic.needsHideBeforeShow(true, 1134, false));
        // Server deactivated via UpdateActiveStatus(false, type=1) while OH task not yet foreground -> wait (do not steal focus!)
        MainSessionForegroundResyncLogic.noteServerDeactivated(1134);
        check("resync_server_deactivated_still_bg_false",
                !MainSessionForegroundResyncLogic.needsHideBeforeShow(false, 1134, false));
        // Once OH AMS re-foregrounds MainActivity (ohTaskForeground=true) -> MUST resync C++ visible cache!
        check("resync_server_deactivated_now_fg_true",
                MainSessionForegroundResyncLogic.needsHideBeforeShow(false, 1134, true));
        // After nativeHideWindow succeeds, C++ rec->visible is false -> no redundant resync!
        MainSessionForegroundResyncLogic.noteClientHidden(1134);
        check("resync_cleared_after_client_hide",
                !MainSessionForegroundResyncLogic.needsHideBeforeShow(false, 1134, true));
        // After nativeShowWindow succeeds, server is ACTIVE -> cleared!
        MainSessionForegroundResyncLogic.noteServerDeactivated(1135);
        MainSessionForegroundResyncLogic.noteClientShown(1135);
        check("resync_cleared_after_client_show",
                !MainSessionForegroundResyncLogic.needsHideBeforeShow(false, 1135, true));
        // Invalid sessionId fails safe false
        check("resync_invalid_sid_false",
                !MainSessionForegroundResyncLogic.needsHideBeforeShow(true, 0, true));
    }

    private static void testScreenLayout() {
        // OP6T / OP8T portrait phone (411x795dp, 384x810dp, 360x640dp) MUST be SIZE_NORMAL | LONG_YES
        int op6t = ScreenLayoutLogic.computeScreenLayout(411, 795);
        check("screen_op6t_normal",
                (op6t & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_NORMAL);
        check("screen_op6t_long_yes",
                (op6t & ScreenLayoutLogic.SCREENLAYOUT_LONG_MASK) == ScreenLayoutLogic.SCREENLAYOUT_LONG_YES);
        check("screen_op6t_ltr",
                (op6t & ScreenLayoutLogic.SCREENLAYOUT_LAYOUTDIR_MASK) == ScreenLayoutLogic.SCREENLAYOUT_LAYOUTDIR_LTR);

        int phone384 = ScreenLayoutLogic.computeScreenLayout(384, 810);
        check("screen_384x810_normal",
                (phone384 & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_NORMAL);
        check("screen_384x810_long",
                (phone384 & ScreenLayoutLogic.SCREENLAYOUT_LONG_MASK) == ScreenLayoutLogic.SCREENLAYOUT_LONG_YES);

        // Landscape phone (795x411dp) gets identical size class
        int op6tLand = ScreenLayoutLogic.computeScreenLayout(795, 411);
        check("screen_op6t_land_normal",
                (op6tLand & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_NORMAL);

        // Small screen: longDp < 470 -> SIZE_SMALL, LONG_NO
        int small = ScreenLayoutLogic.computeScreenLayout(320, 460);
        check("screen_small_size",
                (small & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_SMALL);
        check("screen_small_long_no",
                (small & ScreenLayoutLogic.SCREENLAYOUT_LONG_MASK) == ScreenLayoutLogic.SCREENLAYOUT_LONG_NO);

        // Large tablet: longDp >= 640 && shortDp >= 480 (non-long 4:3)
        int large = ScreenLayoutLogic.computeScreenLayout(480, 640);
        check("screen_large_size",
                (large & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_LARGE);
        check("screen_large_4x3_long_no",
                (large & ScreenLayoutLogic.SCREENLAYOUT_LONG_MASK) == ScreenLayoutLogic.SCREENLAYOUT_LONG_NO);

        // XLarge tablet: longDp >= 960 && shortDp >= 720
        int xlarge = ScreenLayoutLogic.computeScreenLayout(720, 960);
        check("screen_xlarge_size",
                (xlarge & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_XLARGE);

        // applySizeAndLong preserves existing RTL layoutdir bit (0x80)
        int rtl = ScreenLayoutLogic.applySizeAndLong(0x80 | ScreenLayoutLogic.SCREENLAYOUT_SIZE_SMALL, 411, 795);
        check("screen_preserve_rtl", (rtl & ScreenLayoutLogic.SCREENLAYOUT_LAYOUTDIR_MASK) == 0x80);
        check("screen_replace_small_with_normal",
                (rtl & ScreenLayoutLogic.SCREENLAYOUT_SIZE_MASK) == ScreenLayoutLogic.SCREENLAYOUT_SIZE_NORMAL);
    }

    private static void testActivityAffinityAndRedact() {
        List<String> stack = Arrays.asList("A_other", "B_same1", "C_same2", "D_top");
        Map<String, String> aff = new HashMap<>();
        aff.put("A_other", "pkg.other");
        aff.put("B_same1", "pkg.main");
        aff.put("C_same2", "pkg.main");
        aff.put("D_top", "pkg.main");
        List<String> targets = ActivityAffinityLogic.selectAffinityTargets(stack, "D_top", aff::get);
        check("affinity_contiguous_order", targets.equals(Arrays.asList("C_same2", "B_same1", "D_top")));

        // Stops at first different affinity even if an even lower activity shared affinity
        List<String> stack2 = Arrays.asList("A_same0", "B_other", "C_top");
        Map<String, String> aff2 = new HashMap<>();
        aff2.put("A_same0", "pkg.main");
        aff2.put("B_other", "pkg.diff");
        aff2.put("C_top", "pkg.main");
        check("affinity_stops_at_barrier",
                ActivityAffinityLogic.selectAffinityTargets(stack2, "C_top", aff2::get)
                        .equals(List.of("C_top")));

        // Null affinity finishes only caller itself
        Map<String, String> affNull = new HashMap<>();
        check("affinity_null_only_self",
                ActivityAffinityLogic.selectAffinityTargets(stack, "D_top", affNull::get)
                        .equals(List.of("D_top")));
        check("affinity_null_token_empty",
                ActivityAffinityLogic.selectAffinityTargets(stack, null, aff::get).isEmpty());

        // URI redaction (b6361f3)
        check("redact_null", "null".equals(ActivityAffinityLogic.redactUriForLog(null)));
        check("redact_oauth_query",
                "https://accounts.google.com/o/oauth2/auth?<redacted>".equals(
                        ActivityAffinityLogic.redactUriForLog(
                                "https://accounts.google.com/o/oauth2/auth?code=SECRET123&state=xyz#tok=999")));
        check("redact_userinfo",
                "https://<redacted>@example.com/path?<redacted>".equals(
                        ActivityAffinityLogic.redactUriForLog("https://alice:pw@example.com/path?a=1")));
        check("redact_clean_https",
                "https://example.com/docs".equals(
                        ActivityAffinityLogic.redactUriForLog("https://example.com/docs")));
        check("redact_opaque_mailto",
                "mailto:<redacted>".equals(
                        ActivityAffinityLogic.redactUriForLog("mailto:user@example.com")));
    }

    private static void testSplashBoundaryGuards() {
        check("splash_canAttach_ok", SplashScreenHandoffLogic.canAttach(false, false, true, true));
        check("splash_canAttach_detached_rejected", !SplashScreenHandoffLogic.canAttach(false, false, false, true));
        check("splash_canAttach_finishing_rejected", !SplashScreenHandoffLogic.canAttach(true, false, true, true));
        check("splash_canAttach_destroyed_rejected", !SplashScreenHandoffLogic.canAttach(false, true, true, true));
        check("splash_canAttach_nolistener_rejected", !SplashScreenHandoffLogic.canAttach(false, false, true, false));

        check("splash_canHandOver_ok", SplashScreenHandoffLogic.canHandOver(false, false, true));
        check("splash_canHandOver_finishing_rejected", !SplashScreenHandoffLogic.canHandOver(true, false, true));
        check("splash_canHandOver_destroyed_rejected", !SplashScreenHandoffLogic.canHandOver(false, true, true));
        check("splash_canHandOver_nolistener_rejected", !SplashScreenHandoffLogic.canHandOver(false, false, false));
    }

    private static void testBroadcastBurstGuard() {
        BroadcastBurstGuardLogic guard = new BroadcastBurstGuardLogic(1000L, 4);
        for (int i = 0; i < 4; i++) {
            BroadcastBurstGuardLogic.Decision d = guard.evaluate("adapter.custom.foo", 1000L + i * 10L);
            check("burst_allow_" + i, d.allowed && d.suppressedInWindow == 0);
        }
        BroadcastBurstGuardLogic.Decision d5 = guard.evaluate("adapter.custom.foo", 1050L);
        check("burst_suppress_first", !d5.allowed && d5.suppressedInWindow == 1 && d5.shouldLogSuppression);
        BroadcastBurstGuardLogic.Decision d6 = guard.evaluate("adapter.custom.foo", 1060L);
        check("burst_suppress_second_no_spam_log", !d6.allowed && d6.suppressedInWindow == 2 && !d6.shouldLogSuppression);
        // Different action is unaffected
        check("burst_other_action_allowed", guard.evaluate("adapter.custom.bar", 1070L).allowed);
        // Window rolls over after 1000ms
        check("burst_reset_after_window", guard.evaluate("adapter.custom.foo", 2000L).allowed);
    }
}
"""


def check_source_wiring(overrides: dict[Path, str] | None = None) -> list[str]:
    ov = overrides or {}

    def read(rel: str) -> str:
        p = REPO_ROOT / rel
        return ov[p] if p in ov else p.read_text(encoding="utf-8")

    errs: list[str] = []

    def req(label: str, cond: bool) -> None:
        if not cond:
            errs.append(label)

    wsa = read("src/framework/app-bridge/window/java/WindowSessionAdapter.java")
    wcb = read("src/framework/app-bridge/window/java/WindowCallbackBridge.java")
    asb = read("src/framework/app-bridge/activity/java/AppSchedulerBridge.java")
    dcb = read("src/framework/app-bridge/window/java/DisplayConfigurationBuilder.java")
    acc = read("src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java")
    ssh = read("src/framework/app-bridge/activity/java/SplashScreenHandoff.java")
    atm = read("src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java")
    wld = read("src/framework/app-bridge/activity/java/WebLinkDialog.java")
    spm = read("src/framework/app-bridge/activity/java/SameAppSubProcessManager.java")
    ama = read("src/framework/app-bridge/activity/java/ActivityManagerAdapter.java")

    # 1. MainSessionForegroundResync wiring (fixes stale C++ rec->visible skipping ISession::Foreground
    #    on both single-activity main sessions AND multi-activity in-process task sessions)
    req("wsa_resyncs_before_show", "shouldResyncForegroundBeforeShow(rec.sessionOwner, sessionId, wasDeferredHide)" in wsa)
    req("wsa_task_resyncs_before_show", "MainSessionForegroundResyncLogic.needsHideBeforeShow(false, session, true)" in wsa)
    req("wsa_apply_task_top_resyncs", "MainSessionForegroundResyncLogic.needsHideBeforeShow(false, sessionId, true)" in wsa)
    req("wcb_notes_main_deactivated", "wsa.onOhMainWindowDeactivated(activeWindowBinder());" in wcb)
    req("wcb_notes_main_activated", "wsa.onOhMainWindowActivated(activeWindowBinder());" in wcb)
    req("wsa_deactivated_covers_task_session", "int ohSessionId = rec.taskSessionId > 0 ? rec.taskSessionId : rec.sessionId;" in wsa)
    req("wsa_notes_client_hidden", "MainSessionForegroundResyncLogic.noteClientHidden(" in wsa)
    req("wsa_keeps_r5l_clear_anchor", "rec.deferredHide = false;\n                sPendingFocusSessions.remove(sessionId);" in wsa)

    # 2. ScreenLayoutLogic wiring (3a1d930)
    req("asb_uses_screen_layout_logic", "ScreenLayoutLogic.computeScreenLayout(" in asb)
    req("asb_no_old_480_small_bug", "else if (sw >= 480) screenLayout |=" not in asb)
    req("dcb_applies_screen_layout", "ScreenLayoutLogic.applySizeAndLong(" in dcb)

    # 3. finishActivityAffinity (8f32498) & OAuth URI redaction (b6361f3)
    req("acc_affinity_uses_logic", "ActivityAffinityLogic.selectAffinityTargets(" in acc)
    m_find = acc.find("findActivityForToken(IBinder token)")
    m_find_end = acc.find("\n    }", m_find) if m_find >= 0 else -1
    find_body = acc[m_find:m_find_end] if m_find >= 0 and m_find_end > m_find else ""
    req("acc_direct_getActivity", "at.getActivity(token)" in find_body and "mActivities" not in find_body)
    req("asb_redacts_uri", "ActivityAffinityLogic.redactUriForLog(" in asb)

    # 4. SplashScreenHandoff 8/8 guards (5ac6c0e/668a647)
    idx_decor = ssh.find("if (!(decor instanceof ViewGroup))")
    idx_put = ssh.find("if (sStarted.put(token, Boolean.TRUE) != null)")
    req("ssh_sStarted_after_decor_check", idx_decor > 0 and idx_put > idx_decor)
    req("ssh_canAttach_with_attachedToWindow",
        "SplashScreenHandoffLogic.canAttach(" in ssh and "decor.isAttachedToWindow()" in ssh)
    req("ssh_canHandOver_with_isFinishing",
        "SplashScreenHandoffLogic.canHandOver(" in ssh and "activity.isFinishing()" in ssh)

    # 5. Focus-gain avoid-area refresh (4836007) & WindowIdImpl focus observers (83ac0c1)
    req("wcb_focus_refreshes_insets", "wsa.onOhAvoidAreaChanged(iw);" in wcb and "if (focused && wsa != null)" in wcb)
    req("wcb_notifies_window_id_focus", "wsa.notifyWindowIdFocusChanged(wb, focused);" in wcb)
    req("wsa_getWindowId_requires_added", "!mByWindow.containsKey(window)" in wsa)
    req("wsa_window_id_observer_callbacks", "observer.focusGained(windowToken);" in wsa and "observer.focusLost(windowToken);" in wsa)

    # 6. CATEGORY_HOME + WebLinkDialog (c970427) + SubProcess broadcast/activity (6e48c0d / 3ab1ac9)
    req("atm_implicit_home_to_back", "isImplicitHomeIntent(intent)" in atm and "moveActivityTaskToBack" in atm)
    req("atm_weblink_dialog_fallback", "WebLinkDialog.opensWebLink(intent)" in atm and "WebLinkDialog.show(" in atm)
    req("wld_redacts_url_log", "ActivityAffinityLogic.redactUriForLog(" in wld)
    req("spm_ctrl_deliver_broadcast", "CTRL_DELIVER_BROADCAST" in spm and "deliverBroadcastToSiblings(" in spm)
    req("spm_ctrl_start_activity", "CTRL_START_ACTIVITY" in spm and "forwardStartActivityToMain(" in spm)
    req("atm_forwards_subproc_main_activity", "tryForwardMainActivityFromSubProcess(" in atm)
    req("ama_fans_out_subproc_broadcasts", "SameAppSubProcessManager.deliverBroadcastToSiblings(intent);" in ama)

    # 7. CES burst guard
    req("ama_uses_ces_burst_guard", "BroadcastBurstGuardLogic" in ama and "allowNonM403CesPublish(ohAction)" in ama)

    return errs


def run_suite(overrides: dict[Path, str] | None = None) -> tuple[bool, str]:
    ov = overrides or {}
    errs = check_source_wiring(ov)
    if errs:
        return False, "wiring failed: " + ", ".join(errs)

    with tempfile.TemporaryDirectory(prefix="r6c_host_") as td:
        base = Path(td)
        src_files: list[str] = []
        for rel_dst, real_path in LOGIC_FILES.items():
            dst = base / rel_dst
            dst.parent.mkdir(parents=True, exist_ok=True)
            text = ov[real_path] if real_path in ov else real_path.read_text(encoding="utf-8")
            dst.write_text(text, encoding="utf-8")
            src_files.append(str(dst))
        harness = base / "R6cHostHarness.java"
        harness.write_text(HARNESS_JAVA, encoding="utf-8")
        src_files.append(str(harness))

        classes = base / "classes"
        classes.mkdir()
        cp = subprocess.run(
            ["javac", "-d", str(classes), *src_files],
            capture_output=True, text=True, check=False,
        )
        if cp.returncode != 0:
            return False, "javac failed:\n" + cp.stderr
        run = subprocess.run(
            ["java", "-cp", str(classes), "R6cHostHarness"],
            capture_output=True, text=True, check=False,
        )
        if run.returncode != 0:
            return False, f"java failed (rc={run.returncode}):\n{run.stdout}\n{run.stderr}"
        return True, run.stdout.strip()


def run_mutations() -> int:
    mutants = [
        (
            "drop_deferred_hide_resync",
            REPO_ROOT / "src/framework/app-bridge/window/java/MainSessionForegroundResyncLogic.java",
            "return wasDeferredHide || (serverDeactivated && ohTaskForeground);",
            "return (serverDeactivated && ohTaskForeground);",
        ),
        (
            "drop_server_deactivated_resync",
            REPO_ROOT / "src/framework/app-bridge/window/java/MainSessionForegroundResyncLogic.java",
            "return wasDeferredHide || (serverDeactivated && ohTaskForeground);",
            "return wasDeferredHide;",
        ),
        (
            "regress_screen_layout_small_cutoff",
            REPO_ROOT / "src/framework/app-bridge/window/java/ScreenLayoutLogic.java",
            "if (longDp < 470)",
            "if (shortDp < 480)",
        ),
        (
            "break_affinity_barrier",
            REPO_ROOT / "src/framework/app-bridge/activity/java/ActivityAffinityLogic.java",
            "if (!targetAffinity.equals(belowAffinity)) {\n                    break;\n                }",
            "if (!targetAffinity.equals(belowAffinity)) {\n                    continue;\n                }",
        ),
        (
            "leak_oauth_query",
            REPO_ROOT / "src/framework/app-bridge/activity/java/ActivityAffinityLogic.java",
            "if (q >= 0 && q < cut) cut = q;",
            "if (false && q >= 0 && q < cut) cut = q;",
        ),
        (
            "drop_splash_attached_guard",
            REPO_ROOT / "src/framework/app-bridge/activity/java/SplashScreenHandoffLogic.java",
            "return !finishing && !destroyed && attachedToWindow && hasExitListener;",
            "return !finishing && !destroyed && hasExitListener;",
        ),
        (
            "drop_splash_handover_finishing_guard",
            REPO_ROOT / "src/framework/app-bridge/activity/java/SplashScreenHandoffLogic.java",
            "return !finishing && !destroyed && hasExitListener;",
            "return !destroyed && hasExitListener;",
        ),
        (
            "disable_ces_burst_guard",
            REPO_ROOT / "src/framework/app-bridge/broadcast/java/BroadcastBurstGuardLogic.java",
            "if (b.allowedCount < mMaxPerWindow)",
            "if (true || b.allowedCount < mMaxPerWindow)",
        ),
        (
            "drop_focus_gain_insets_refresh",
            REPO_ROOT / "src/framework/app-bridge/window/java/WindowCallbackBridge.java",
            "if (focused && wsa != null)",
            "if (false && wsa != null)",
        ),
    ]
    killed = 0
    for name, path, old, new in mutants:
        orig = path.read_text(encoding="utf-8")
        if old not in orig:
            print(f"MUTANT SETUP ERROR: {name} target not found in {path}", file=sys.stderr)
            return 2
        ok, msg = run_suite({path: orig.replace(old, new, 1)})
        if ok:
            print(f"MUTANT SURVIVED: {name} ({msg})", file=sys.stderr)
            return 1
        killed += 1
        print(f"  [KILLED] {name}: {msg.splitlines()[0]}")
    print(f"MUTATION SELFTEST PASS: {killed}/{len(mutants)} mutants killed")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()
    ok, msg = run_suite()
    print(msg)
    if not ok:
        return 1
    if args.selftest_mutations:
        return run_mutations()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
