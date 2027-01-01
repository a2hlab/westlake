#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r6b:
  5 new Route B AOSP 17 service adapters (95 -> 100 verified routes milestone!):
    - textclassification (TextClassificationLogic + TextClassificationServiceAdapter)
    - selection_toolbar (SelectionToolbarLogic + SelectionToolbarManagerAdapter)
    - font (FontLogic + FontManagerAdapter)
    - midi (MidiLogic + MidiManagerAdapter)
    - translation (TranslationLogic + TranslationManagerAdapter)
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
    "tc_logic": AB / "textclassifier" / "java" / "TextClassificationLogic.java",
    "tc_adp": AB / "textclassifier" / "java" / "TextClassificationServiceAdapter.java",
    "st_logic": AB / "selectiontoolbar" / "java" / "SelectionToolbarLogic.java",
    "st_adp": AB / "selectiontoolbar" / "java" / "SelectionToolbarManagerAdapter.java",
    "font_logic": AB / "fonts" / "java" / "FontLogic.java",
    "font_adp": AB / "fonts" / "java" / "FontManagerAdapter.java",
    "midi_logic": AB / "midi" / "java" / "MidiLogic.java",
    "midi_adp": AB / "midi" / "java" / "MidiManagerAdapter.java",
    "tr_logic": AB / "translation" / "java" / "TranslationLogic.java",
    "tr_adp": AB / "translation" / "java" / "TranslationManagerAdapter.java",
    "osm": AB / "core" / "java" / "OHServiceManager.java",
}

JAVA_DRIVER = r"""
import adapter.fonts.FontLogic;
import adapter.midi.MidiLogic;
import adapter.selectiontoolbar.SelectionToolbarLogic;
import adapter.textclassifier.TextClassificationLogic;
import adapter.translation.TranslationLogic;

public class R6bHostDriver {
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
        // 1. TextClassificationLogic
        check("tc_unavailable", !TextClassificationLogic.isSystemClassifierAvailable());
        TextClassificationLogic tc = new TextClassificationLogic();
        check("tc_initial_zero", tc.sessionCount() == 0);
        tc.onCreateSession("s1");
        check("tc_has_s1", tc.hasSession("s1") && tc.sessionCount() == 1);
        tc.onCreateSession(null);
        tc.onCreateSession("");
        check("tc_ignore_blank", tc.sessionCount() == 1);
        tc.onDestroySession("s1");
        check("tc_destroyed_s1", !tc.hasSession("s1") && tc.sessionCount() == 0);
        for (int i = 0; i < TextClassificationLogic.MAX_SESSIONS + 20; i++) {
            tc.onCreateSession("sess_" + i);
        }
        check("tc_bounded_lru", tc.sessionCount() == TextClassificationLogic.MAX_SESSIONS);

        // 2. SelectionToolbarLogic
        check("st_remote_unsupported", !SelectionToolbarLogic.isRemoteToolbarSupported());
        SelectionToolbarLogic st = new SelectionToolbarLogic();
        check("st_initial_hidden", !st.isVisible() && st.showRequestCount() == 0L);
        st.onShowRequested();
        check("st_remains_invisible", !st.isVisible() && st.showRequestCount() == 1L);
        st.onHide();
        check("st_after_hide", !st.isVisible());
        st.onDismiss();
        check("st_after_dismiss", !st.isVisible());

        // 3. FontLogic
        check("font_no_update", !FontLogic.canUpdateSystemFonts());
        check("font_disabled_code", FontLogic.updaterDisabledErrorCode() == -7);
        check("font_const_match", FontLogic.RESULT_ERROR_FONT_UPDATER_DISABLED == -7);

        // 4. MidiLogic
        check("midi_no_hw", !MidiLogic.hasMidiHardware());
        check("midi_no_server_pub", !MidiLogic.canPublishDeviceServer());
        MidiLogic<String> midi = new MidiLogic<>();
        midi.registerListener("k1", "L1");
        check("midi_reg_one", midi.listenerCount() == 1);
        midi.registerListener(null, "L2");
        midi.registerListener("k2", null);
        check("midi_ignore_null", midi.listenerCount() == 1);
        midi.unregisterListener("k1");
        check("midi_unreg_one", midi.listenerCount() == 0);
        for (int i = 0; i < MidiLogic.MAX_LISTENERS + 15; i++) {
            midi.registerListener("k_" + i, "L_" + i);
        }
        check("midi_bounded_lru", midi.listenerCount() == MidiLogic.MAX_LISTENERS);

        // 5. TranslationLogic
        check("tr_unavailable", !TranslationLogic.isOnDeviceTranslationAvailable());
        check("tr_fail_status", TranslationLogic.STATUS_SYNC_CALL_FAIL == 2);
        TranslationLogic.checkOwnUser(0, 0);
        passed++;
        checkThrows("tr_cross_user", SecurityException.class,
                () -> TranslationLogic.checkOwnUser(10, 0));
        TranslationLogic<String> tr = new TranslationLogic<>();
        tr.registerCapabilityCallback("c1", "CB1");
        check("tr_cap_reg", tr.capabilityCallbackCount() == 1);
        tr.unregisterCapabilityCallback("c1");
        check("tr_cap_unreg", tr.capabilityCallbackCount() == 0);
        for (int i = 0; i < TranslationLogic.MAX_CALLBACKS + 15; i++) {
            tr.registerCapabilityCallback("c_" + i, "CB_" + i);
        }
        check("tr_cap_bounded", tr.capabilityCallbackCount() == TranslationLogic.MAX_CALLBACKS);
        tr.registerUiStateCallback("u1", "UI1");
        check("tr_ui_reg", tr.uiStateCallbackCount() == 1);
        tr.unregisterUiStateCallback("u1");
        check("tr_ui_unreg", tr.uiStateCallbackCount() == 0);
        for (int i = 0; i < TranslationLogic.MAX_CALLBACKS + 15; i++) {
            tr.registerUiStateCallback("u_" + i, "UI_" + i);
        }
        check("tr_ui_bounded", tr.uiStateCallbackCount() == TranslationLogic.MAX_CALLBACKS);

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

    osm = texts["osm"]
    tca = texts["tc_adp"]
    sta = texts["st_adp"]
    fa = texts["font_adp"]
    ma = texts["midi_adp"]
    ta = texts["tr_adp"]

    # A. OHServiceManager 95 -> 100 routes + STUB_NULL preserved
    check("osm_textclassification",
          '\n            case "textclassification":' in osm
          and 'getAdapterBinder("adapter.textclassifier.TextClassificationServiceAdapter")' in osm)
    check("osm_selection_toolbar",
          '\n            case "selection_toolbar":' in osm
          and 'getAdapterBinder("adapter.selectiontoolbar.SelectionToolbarManagerAdapter")' in osm)
    check("osm_font",
          '\n            case "font":' in osm
          and 'getAdapterBinder("adapter.fonts.FontManagerAdapter")' in osm)
    check("osm_midi",
          '\n            case "midi":' in osm
          and 'getAdapterBinder("adapter.midi.MidiManagerAdapter")' in osm)
    check("osm_translation",
          '\n            case "translation":' in osm
          and 'getAdapterBinder("adapter.translation.TranslationManagerAdapter")' in osm)
    check("osm_stub_null_preserved",
          '\n            case "network_management":' in osm
          and '\n            case "content_capture":' in osm
          and '\n            case "game":' in osm)

    # B. Adapter contracts (non-blocking fast-fail callbacks, real preinstalled fonts, fail-closed privileged APIs)
    check("tc_fail_callback_invoked", "callback.onFailure();" in tca)
    check("tc_all_5_queries_fail_fast", tca.count("failCallback(callback);") == 5)
    check("st_replies_invisible", "callback.onInvisible();" in sta)
    check("st_requires_non_null", "Objects.requireNonNull(showInfo);" in sta and "Objects.requireNonNull(callback);" in sta)
    check("font_uses_preinstalled", "return SystemFonts.getSystemPreinstalledFontConfig();" in fa)
    check("font_update_family_denied", 'throw denySystemOnly("updateFontFamily");' in fa)
    check("font_update_fallbacks_denied", 'throw denySystemOnly("updateFontFallbacks");' in fa)
    check("midi_open_replies_null", ma.count("callback.onDeviceOpened(null, null);") == 2)
    check("midi_register_server_denied", 'throw denySystemOnly("registerDeviceServer");' in ma)
    check("midi_unregister_server_denied", 'throw denySystemOnly("unregisterDeviceServer");' in ma)
    check("midi_set_status_denied", 'throw denySystemOnly("setDeviceStatus");' in ma)
    check("midi_update_bytes_denied", 'throw denySystemOnly("updateTotalBytes");' in ma)
    check("tr_caps_replies_fail",
          "receiver.send(TranslationLogic.STATUS_SYNC_CALL_FAIL, null);" in ta)
    check("tr_session_replies_fail",
          ta.count("receiver.send(TranslationLogic.STATUS_SYNC_CALL_FAIL, null);") == 2)
    check("tr_settings_replies_zero", "result.send(0, null);" in ta)
    check("tr_update_ui_denied", 'throw denySystemOnly("updateUiTranslationState");' in ta)
    check("tr_own_user_checks", ta.count("TranslationLogic.checkOwnUser(userId, myUserId());") == 9)

    if run_java:
        javac, java = find_tools()
        with tempfile.TemporaryDirectory(prefix="r6b_java_") as td:
            td_p = Path(td)
            src_files = []
            for key in ("tc_logic", "st_logic", "font_logic", "midi_logic", "tr_logic"):
                txt = texts[key]
                m = re.search(r"^\s*package\s+([\w.]+)\s*;", txt, re.M)
                pkg_dir = td_p / Path(*m.group(1).split("."))
                pkg_dir.mkdir(parents=True, exist_ok=True)
                jf = pkg_dir / FILES[key].name
                jf.write_text(txt, encoding="utf-8")
                src_files.append(str(jf))
            drv = td_p / "R6bHostDriver.java"
            drv.write_text(JAVA_DRIVER, encoding="utf-8")
            src_files.append(str(drv))
            c = subprocess.run([javac, "-d", str(td_p)] + src_files, capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("java_compile: " + (c.stderr or c.stdout).strip()[:240])
                return passed, len(fails), fails
            r = subprocess.run([java, "-cp", str(td_p), "R6bHostDriver"], capture_output=True, text=True)
            m = re.search(r"JAVA_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("java_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"java_failed={m.group(2)}")

    return passed, len(fails), fails


MUTATIONS = [
    # TextClassificationLogic (JVM killed)
    ("M01_tc_avail_true", "tc_logic",
     "public static boolean isSystemClassifierAvailable() {\n        return false;",
     "public static boolean isSystemClassifierAvailable() {\n        return true;"),
    ("M02_tc_unbounded_sessions", "tc_logic",
     "return size() > MAX_SESSIONS;",
     "return false;"),
    ("M03_tc_destroy_noop", "tc_logic",
     "mSessions.remove(sessionId);",
     "// dropped remove"),
    ("M04_tc_accept_blank_id", "tc_logic",
     "if (sessionId == null || sessionId.isEmpty()) {",
     "if (sessionId == null) {"),
    # SelectionToolbarLogic (JVM killed)
    ("M05_st_remote_true", "st_logic",
     "public static boolean isRemoteToolbarSupported() {\n        return false;",
     "public static boolean isRemoteToolbarSupported() {\n        return true;"),
    ("M06_st_show_sets_visible", "st_logic",
     "mVisible = false;\n    }\n\n    public synchronized void onHide()",
     "mVisible = true;\n    }\n\n    public synchronized void onHide()"),
    ("M07_st_drop_show_count", "st_logic",
     "mShowCount++;",
     "// dropped show count"),
    # FontLogic (JVM killed)
    ("M08_font_can_update_true", "font_logic",
     "public static boolean canUpdateSystemFonts() {\n        return false;",
     "public static boolean canUpdateSystemFonts() {\n        return true;"),
    ("M09_font_wrong_err_code", "font_logic",
     "public static final int RESULT_ERROR_FONT_UPDATER_DISABLED = -7;",
     "public static final int RESULT_ERROR_FONT_UPDATER_DISABLED = 0;"),
    # MidiLogic (JVM killed)
    ("M10_midi_hw_true", "midi_logic",
     "public static boolean hasMidiHardware() {\n        return false;",
     "public static boolean hasMidiHardware() {\n        return true;"),
    ("M11_midi_publish_true", "midi_logic",
     "public static boolean canPublishDeviceServer() {\n        return false;",
     "public static boolean canPublishDeviceServer() {\n        return true;"),
    ("M12_midi_unbounded_listeners", "midi_logic",
     "return size() > MAX_LISTENERS;",
     "return false;"),
    ("M13_midi_unreg_noop", "midi_logic",
     "mListeners.remove(key);",
     "// dropped remove"),
    # TranslationLogic (JVM killed)
    ("M14_tr_avail_true", "tr_logic",
     "public static boolean isOnDeviceTranslationAvailable() {\n        return false;",
     "public static boolean isOnDeviceTranslationAvailable() {\n        return true;"),
    ("M15_tr_cross_user_allow", "tr_logic",
     "if (requestedUserId != callingUserId) {",
     "if (false && requestedUserId != callingUserId) {"),
    ("M16_tr_unbounded_cap_cbs", "tr_logic",
     "private final LinkedHashMap<Object, T> mCapabilityCallbacks =\n            new LinkedHashMap<Object, T>(8, 0.75f, true) {\n                @Override\n                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {\n                    return size() > MAX_CALLBACKS;",
     "private final LinkedHashMap<Object, T> mCapabilityCallbacks =\n            new LinkedHashMap<Object, T>(8, 0.75f, true) {\n                @Override\n                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {\n                    return false;"),
    ("M17_tr_unbounded_ui_cbs", "tr_logic",
     "private final LinkedHashMap<Object, T> mUiStateCallbacks =\n            new LinkedHashMap<Object, T>(8, 0.75f, true) {\n                @Override\n                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {\n                    return size() > MAX_CALLBACKS;",
     "private final LinkedHashMap<Object, T> mUiStateCallbacks =\n            new LinkedHashMap<Object, T>(8, 0.75f, true) {\n                @Override\n                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {\n                    return false;"),
    ("M18_tr_wrong_fail_status", "tr_logic",
     "public static final int STATUS_SYNC_CALL_FAIL = 2;",
     "public static final int STATUS_SYNC_CALL_FAIL = 1;"),
    # Adapter & OHServiceManager contract mutations
    ("M19_tc_drops_failure_reply", "tc_adp",
     "callback.onFailure();",
     "// dropped onFailure"),
    ("M20_tc_suggest_hangs", "tc_adp",
     "failCallback(callback);",
     "// dropped failCallback"),
    ("M21_st_drops_invisible", "st_adp",
     "callback.onInvisible();",
     "// dropped onInvisible"),
    ("M22_font_null_config", "font_adp",
     "return SystemFonts.getSystemPreinstalledFontConfig();",
     "return null;"),
    ("M23_font_update_family_open", "font_adp",
     'throw denySystemOnly("updateFontFamily");',
     "return 0;"),
    ("M24_midi_open_hangs", "midi_adp",
     "callback.onDeviceOpened(null, null);",
     "// dropped open callback"),
    ("M25_midi_register_server_open", "midi_adp",
     'throw denySystemOnly("registerDeviceServer");',
     "return null;"),
    ("M26_tr_caps_hangs", "tr_adp",
     "receiver.send(TranslationLogic.STATUS_SYNC_CALL_FAIL, null);",
     "// dropped caps reply"),
    ("M27_tr_settings_hangs", "tr_adp",
     "result.send(0, null);",
     "// dropped settings reply"),
    ("M28_tr_update_ui_open", "tr_adp",
     'throw denySystemOnly("updateUiTranslationState");',
     "return;"),
    ("M29_osm_drop_textclassification", "osm",
     '\n            case "textclassification":',
     '\n            // case "textclassification":'),
    ("M30_osm_drop_selection_toolbar", "osm",
     '\n            case "selection_toolbar":',
     '\n            // case "selection_toolbar":'),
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
            _, f, _ = run_suite(mutated, run_java=key.endswith("_logic"))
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
