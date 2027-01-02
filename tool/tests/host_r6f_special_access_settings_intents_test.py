#!/usr/bin/env python3
"""Host regression + mutation test for Round r6f IntentWantConverter fixes.

Verifies against the real production IntentWantConverter.java source:
1. Per-app special-access settings actions (fixing the two AOSP constant
   spelling mismatches REQUEST_IGNORE_BATTERY_OPTIMIZATIONS and
   action.MANAGE_OVERLAY_PERMISSION, plus MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
   REQUEST_SCHEDULE_EXACT_ALARM, APP_LOCALE_SETTINGS, MANAGE_UNKNOWN_APP_SOURCES,
   action.MANAGE_WRITE_SETTINGS, APP_NOTIFICATION_BUBBLE_SETTINGS):
   - Route explicitly to com.ohos.settings / com.ohos.settings.MainAbility (action=null).
   - When a package:<pkg> data URI is attached, set uri="application_info_entry"
     and ohParams=["pushParams", pkg, "settingsParamBundleName", pkg] so OH Settings
     opens the app's info page without leaking raw "package:" into Want.uri.
   - Empty package: URI ("package:") still avoids leaking raw "package:" and leaves
     ohParams null; null data opens OH Settings MainAbility cleanly.
2. Global/sub-page special-access settings actions (MANAGE_ALL_FILES_ACCESS_PERMISSION,
   POWER_USAGE_SUMMARY, ACTION_NOTIFICATION_LISTENER_SETTINGS,
   REGIONAL_PREFERENCES_SETTINGS, USAGE_ACCESS_SETTINGS, VPN_SETTINGS,
   DEVICE_INFO_SETTINGS, BIOMETRIC_ENROLL, BATTERY_SAVER_SETTINGS, etc.):
   - Route explicitly to com.ohos.settings / com.ohos.settings.MainAbility with the
     verified OH Settings entry URI where OH Settings declares one.
3. Truthful [NO-EQUIV] logging in intentToWant():
   - Implicit actions resolved via applyExplicitTarget() MUST NOT emit a false
     "[NO-EQUIV] ... (implicit start will not resolve)" warning.
   - Truly unmapped implicit actions MUST still leave bundleName/action null and
     emit [NO-EQUIV].
   - Explicit ComponentName targets MUST NOT be hijacked even if their action is a
     settings action.

Run:
  python3 tool/tests/host_r6f_special_access_settings_intents_test.py [--selftest-mutations]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IWC_REL = "src/framework/app-bridge/activity/java/IntentWantConverter.java"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def find_javac_java() -> tuple[str, str]:
    jdk = Path(hostreq.jdk_bin("host_r6f_special_access_settings_intents_test.py"))
    return str(jdk / "javac"), str(jdk / "java")


def extract_method(src: str, signature_prefix: str) -> str:
    idx = src.find(signature_prefix)
    if idx < 0:
        raise ValueError(f"signature not found: {signature_prefix}")
    brace = src.find("{", idx)
    if brace < 0:
        raise ValueError(f"no body for: {signature_prefix}")
    depth = 0
    in_str = False
    in_chr = False
    in_line = False
    in_blk = False
    i = brace
    n = len(src)
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line:
            if c == "\n":
                in_line = False
        elif in_blk:
            if c == "*" and nxt == "/":
                in_blk = False
                i += 1
        elif in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif in_chr:
            if c == "\\":
                i += 1
            elif c == "'":
                in_chr = False
        else:
            if c == "/" and nxt == "/":
                in_line = True
                i += 1
            elif c == "/" and nxt == "*":
                in_blk = True
                i += 1
            elif c == '"':
                in_str = True
            elif c == "'":
                in_chr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return src[idx : i + 1]
        i += 1
    raise ValueError(f"unclosed braces for: {signature_prefix}")


def run_case(iwc_src: str, javac: str, java: str) -> tuple[bool, str]:
    intent_to_want = extract_method(iwc_src, "    private static WantParams intentToWant(Intent intent, boolean includeExtras)")
    intent_to_want = intent_to_want.replace(
        "private static WantParams intentToWant(Intent intent, boolean includeExtras)",
        "public static WantParams intentToWant(Intent intent, boolean includeExtras)",
    )
    apply_explicit = extract_method(iwc_src, "    private static void applyExplicitTarget(Intent intent, WantParams params)")
    apply_explicit = apply_explicit.replace(
        "private static void applyExplicitTarget(Intent intent, WantParams params)",
        "public static void applyExplicitTarget(Intent intent, WantParams params)",
    )
    map_action = extract_method(iwc_src, "    private static String mapAction(String androidAction, String mimeType)")

    files = {
        "adapter/core/AdapterLog.java": """
package adapter.core;
import java.util.*;
public final class AdapterLog {
    public static final List<String> NO_EQUIV = new ArrayList<>();
    public static final List<String> WARNS = new ArrayList<>();
    public static void reset() { NO_EQUIV.clear(); WARNS.clear(); }
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
    public static void w(String t, String m) { WARNS.add(t + ":" + m); }
    public static void e(String t, String m) {}
    public static void noEquiv(String t, String m) { NO_EQUIV.add(t + ":" + m); }
}
""",
        "android/content/ComponentName.java": """
package android.content;
public class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}
""",
        "android/net/Uri.java": """
package android.net;
public class Uri {
    private final String raw;
    private Uri(String raw) { this.raw = raw; }
    public static Uri parse(String s) { return new Uri(s); }
    public String getScheme() {
        int idx = raw.indexOf(':');
        return idx > 0 ? raw.substring(0, idx) : null;
    }
    public String getSchemeSpecificPart() {
        int idx = raw.indexOf(':');
        return idx >= 0 ? raw.substring(idx + 1) : raw;
    }
    @Override public String toString() { return raw; }
}
""",
        "android/os/Bundle.java": """
package android.os;
public class Bundle {}
""",
        "android/content/Intent.java": """
package android.content;
import android.net.Uri;
import android.os.Bundle;
import java.util.Set;
public class Intent {
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT";
    public static final String ACTION_CREATE_DOCUMENT = "android.intent.action.CREATE_DOCUMENT";
    public static final String ACTION_PICK = "android.intent.action.PICK";
    public static final String ACTION_GET_CONTENT = "android.intent.action.GET_CONTENT";
    private final String action;
    private final Uri data;
    private ComponentName comp;
    private String pkg;
    private String type;
    public Intent(String action) { this(action, null); }
    public Intent(String action, Uri data) { this.action = action; this.data = data; }
    public Intent setComponent(ComponentName c) { this.comp = c; return this; }
    public Intent setPackage(String p) { this.pkg = p; return this; }
    public String getAction() { return action; }
    public Uri getData() { return data; }
    public ComponentName getComponent() { return comp; }
    public String getPackage() { return pkg; }
    public String getType() { return type; }
    public Set<String> getCategories() { return null; }
    public Bundle getExtras() { return null; }
}
""",
        "adapter/activity/IwcR6fProd.java": f"""
package adapter.activity;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import adapter.core.AdapterLog;
import java.util.*;

public final class IwcR6fProd {{
    private static final String TAG = "OH_IntentWantConverter";
    private static final String OH_PHOTO_PICKER = "ohos.want.action.photoPicker";
    private static final String OH_OPEN_FILE = "ohos.want.action.OPEN_FILE";
    private static final String OH_SETTINGS_BUNDLE = "com.ohos.settings";
    private static final String OH_SETTINGS_APP_INFO_URI = "application_info_entry";
    private static final Map<String, String> ACTION_MAP = new HashMap<>();
    static {{
        ACTION_MAP.put("android.intent.action.VIEW", "ohos.want.action.viewData");
        ACTION_MAP.put("android.settings.APPLICATION_DETAILS_SETTINGS", "action.settings.app.info");
        ACTION_MAP.put("android.settings.WIRELESS_SETTINGS", "ohos.settings.wireless");
        ACTION_MAP.put("android.settings.WIFI_SETTINGS", "ohos.settings.wireless");
        ACTION_MAP.put("android.settings.MANAGE_APPLICATIONS_SETTINGS", "ohos.settings.manage.applications");
    }}
    public static class WantParams {{
        public String bundleName;
        public String abilityName;
        public String action;
        public String uri;
        public String type;
        public String[] entities;
        public String extrasJson;
        public String[] ohParams;
    }}
    private static String mapPackageToBundleName(String p) {{ return p; }}
    private static String mapClassToAbilityName(String c) {{ return c; }}
    private static String[] mapCategories(Set<String> c) {{ return null; }}
    private static String bundleToJson(Bundle b, String pkg) {{ return null; }}
{map_action}
{intent_to_want}
{apply_explicit}
}}
""",
        "adapter/activity/R6fTestRunner.java": """
package adapter.activity;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import adapter.core.AdapterLog;
import java.util.Arrays;

public final class R6fTestRunner {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL_R6F: " + msg);
    }

    public static void main(String[] args) {
        // 1. Per-app special-access settings actions WITH package:<pkg> URI
        String[] perAppActions = new String[] {
            "android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
            "android.settings.action.MANAGE_OVERLAY_PERMISSION",
            "android.settings.action.MANAGE_WRITE_SETTINGS",
            "android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION",
            "android.settings.REQUEST_SCHEDULE_EXACT_ALARM",
            "android.settings.APP_LOCALE_SETTINGS",
            "android.settings.MANAGE_UNKNOWN_APP_SOURCES",
            "android.settings.APP_NOTIFICATION_BUBBLE_SETTINGS",
        };
        for (String act : perAppActions) {
            AdapterLog.reset();
            IwcR6fProd.WantParams wp = IwcR6fProd.intentToWant(
                    new Intent(act, Uri.parse("package:org.fossify.filemanager")), false);
            check("com.ohos.settings".equals(wp.bundleName), act + " bundle=" + wp.bundleName);
            check("com.ohos.settings.MainAbility".equals(wp.abilityName), act + " ability=" + wp.abilityName);
            check(wp.action == null, act + " action must be null");
            check("application_info_entry".equals(wp.uri), act + " uri=" + wp.uri);
            check(wp.ohParams != null && wp.ohParams.length == 4
                    && "pushParams".equals(wp.ohParams[0])
                    && "org.fossify.filemanager".equals(wp.ohParams[1])
                    && "settingsParamBundleName".equals(wp.ohParams[2])
                    && "org.fossify.filemanager".equals(wp.ohParams[3]),
                    act + " ohParams=" + Arrays.toString(wp.ohParams));
            check(AdapterLog.NO_EQUIV.isEmpty(), act + " must NOT log false NO-EQUIV: " + AdapterLog.NO_EQUIV);

            // Empty package: URI must still set application_info_entry and omit ohParams
            AdapterLog.reset();
            IwcR6fProd.WantParams wpEmpty = IwcR6fProd.intentToWant(
                    new Intent(act, Uri.parse("package:")), false);
            check("com.ohos.settings".equals(wpEmpty.bundleName), act + " empty-pkg bundle");
            check("application_info_entry".equals(wpEmpty.uri), act + " empty-pkg uri=" + wpEmpty.uri);
            check(wpEmpty.ohParams == null, act + " empty-pkg ohParams must be null");
            check(AdapterLog.NO_EQUIV.isEmpty(), act + " empty-pkg must NOT log NO-EQUIV");

            // No data URI -> OH Settings MainAbility cleanly, uri=null, ohParams=null
            AdapterLog.reset();
            IwcR6fProd.WantParams wpNoData = IwcR6fProd.intentToWant(new Intent(act), false);
            check("com.ohos.settings".equals(wpNoData.bundleName)
                    && "com.ohos.settings.MainAbility".equals(wpNoData.abilityName)
                    && wpNoData.action == null
                    && wpNoData.uri == null
                    && wpNoData.ohParams == null, act + " no-data target mismatch");
            check(AdapterLog.NO_EQUIV.isEmpty(), act + " no-data must NOT log NO-EQUIV");
        }

        // 2. Sub-page special-access settings actions -> verified OH Settings entry URIs
        String[][] subPageCases = new String[][] {
            {"android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS", "systemui_notification_settings"},
            {"android.settings.NOTIFICATION_POLICY_ACCESS_SETTINGS", "systemui_notification_settings"},
            {"android.settings.ALL_APPS_NOTIFICATION_SETTINGS", "systemui_notification_settings"},
            {"android.settings.REGIONAL_PREFERENCES_SETTINGS", "system_and_updates"},
            {"android.settings.LOCALE_SETTINGS", "system_and_updates"},
            {"android.settings.INPUT_METHOD_SETTINGS", "system_and_updates"},
            {"android.settings.APPLICATION_DEVELOPMENT_SETTINGS", "system_and_updates"},
            {"android.settings.USAGE_ACCESS_SETTINGS", "privacy_settings"},
            {"android.settings.VPN_SETTINGS", "network_settings"},
            {"android.settings.AIRPLANE_MODE_SETTINGS", "network_settings"},
            {"android.settings.DATA_ROAMING_SETTINGS", "network_settings"},
            {"android.settings.NETWORK_OPERATOR_SETTINGS", "network_settings"},
            {"android.settings.DEVICE_INFO_SETTINGS", "about_device"},
            {"android.settings.BIOMETRIC_ENROLL", "biometrics_and_password_settings"},
        };
        for (String[] tc : subPageCases) {
            AdapterLog.reset();
            IwcR6fProd.WantParams wp = IwcR6fProd.intentToWant(new Intent(tc[0]), false);
            check("com.ohos.settings".equals(wp.bundleName)
                    && "com.ohos.settings.MainAbility".equals(wp.abilityName)
                    && wp.action == null
                    && tc[1].equals(wp.uri),
                    tc[0] + " expected uri=" + tc[1] + " got bundle=" + wp.bundleName + " uri=" + wp.uri);
            check(AdapterLog.NO_EQUIV.isEmpty(), tc[0] + " must NOT log false NO-EQUIV");
        }

        // 3. Global special-access settings actions -> OH Settings MainAbility (home)
        String[] globalActions = new String[] {
            "android.settings.MANAGE_ALL_FILES_ACCESS_PERMISSION",
            "android.intent.action.POWER_USAGE_SUMMARY",
            "android.settings.BATTERY_SAVER_SETTINGS",
            "android.settings.INTERNAL_STORAGE_SETTINGS",
            "android.settings.NFC_SETTINGS",
            "android.settings.HOME_SETTINGS",
            "android.settings.ZEN_MODE_PRIORITY_SETTINGS",
        };
        for (String act : globalActions) {
            AdapterLog.reset();
            IwcR6fProd.WantParams wp = IwcR6fProd.intentToWant(new Intent(act), false);
            check("com.ohos.settings".equals(wp.bundleName)
                    && "com.ohos.settings.MainAbility".equals(wp.abilityName)
                    && wp.action == null
                    && wp.uri == null, act + " global target mismatch");
            check(AdapterLog.NO_EQUIV.isEmpty(), act + " must NOT log false NO-EQUIV");
        }

        // 4. Existing r5i/r5k/r5o settings actions also stop emitting false NO-EQUIV
        AdapterLog.reset();
        IwcR6fProd.WantParams wpExisting = IwcR6fProd.intentToWant(
                new Intent("android.settings.LOCATION_SOURCE_SETTINGS"), false);
        check("com.ohos.settings".equals(wpExisting.bundleName), "existing LOCATION_SOURCE_SETTINGS routed");
        check(AdapterLog.NO_EQUIV.isEmpty(), "existing settings action must NOT log false NO-EQUIV");

        // 5. Truly unmapped implicit action MUST stay unresolved AND log [NO-EQUIV]
        AdapterLog.reset();
        IwcR6fProd.WantParams wpUnmapped = IwcR6fProd.intentToWant(
                new Intent("com.example.COMPLETELY_UNMAPPED_ACTION"), false);
        check(wpUnmapped.bundleName == null && wpUnmapped.abilityName == null && wpUnmapped.action == null,
                "unmapped implicit action must remain unresolved");
        check(AdapterLog.NO_EQUIV.size() == 1
                && AdapterLog.NO_EQUIV.get(0).contains("COMPLETELY_UNMAPPED_ACTION"),
                "unmapped implicit action must log NO-EQUIV once; got=" + AdapterLog.NO_EQUIV);

        // 6. Explicit ComponentName MUST NOT be hijacked even when carrying a settings action
        AdapterLog.reset();
        Intent explicit = new Intent("android.settings.MANAGE_ALL_FILES_ACCESS_PERMISSION")
                .setComponent(new ComponentName("com.example.app", "com.example.app.CustomSettings"));
        IwcR6fProd.WantParams wpExplicit = IwcR6fProd.intentToWant(explicit, false);
        check("com.example.app".equals(wpExplicit.bundleName)
                && "com.example.app.CustomSettings".equals(wpExplicit.abilityName),
                "explicit component must not be hijacked to OH Settings");
        check(AdapterLog.NO_EQUIV.isEmpty(), "explicit component must not log NO-EQUIV");

        // 7. Existing APPLICATION_DETAILS_SETTINGS contract preserved
        AdapterLog.reset();
        IwcR6fProd.WantParams wpAppDet = IwcR6fProd.intentToWant(
                new Intent("android.settings.APPLICATION_DETAILS_SETTINGS",
                        Uri.parse("package:com.example.app")), false);
        check("com.ohos.settings".equals(wpAppDet.bundleName)
                && "application_info_entry".equals(wpAppDet.uri)
                && wpAppDet.ohParams != null && wpAppDet.ohParams.length == 4
                && "com.example.app".equals(wpAppDet.ohParams[1]),
                "APPLICATION_DETAILS_SETTINGS contract preserved");

        System.out.println("PASS_R6F_ALL");
    }
}
""",
    }

    with tempfile.TemporaryDirectory(prefix="r6f-host-") as td:
        tdir = Path(td)
        paths = []
        for rel, content in files.items():
            p = tdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            paths.append(str(p))
        c = subprocess.run([javac, "-d", str(tdir / "out"), *paths], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}"
        r = subprocess.run([java, "-cp", str(tdir / "out"), "adapter.activity.R6fTestRunner"],
                           capture_output=True, text=True)
        if r.returncode != 0 or "PASS_R6F_ALL" not in r.stdout:
            return False, f"java failed rc={r.returncode}:\n{r.stdout}\n{r.stderr}"
        return True, r.stdout.strip()


MUTATIONS = [
    ("R6F-M01_no_equiv_logged_before_explicit_target",
     '        if (params.action == null && params.bundleName == null\n'
     '                && intent.getAction() != null && component == null) {',
     '        if (params.action == null\n'
     '                && intent.getAction() != null && component == null) {'),
    ("R6F-M02_no_equiv_never_logged",
     '        if (params.action == null && params.bundleName == null\n'
     '                && intent.getAction() != null && component == null) {',
     '        if (false && params.action == null && params.bundleName == null\n'
     '                && intent.getAction() != null && component == null) {'),
    ("R6F-M03_drop_request_ignore_battery_aosp_spelling",
     '        } else if ("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS".equals(a)',
     '        } else if ("android.settings.NO_SUCH_BATTERY".equals(a)'),
    ("R6F-M04_drop_manage_overlay_aosp_spelling",
     '                || "android.settings.action.MANAGE_OVERLAY_PERMISSION".equals(a)',
     '                || "android.settings.action.NO_SUCH_OVERLAY".equals(a)'),
    ("R6F-M05_drop_manage_app_all_files",
     '                || "android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION".equals(a)',
     '                || "android.settings.NO_SUCH_APP_ALL_FILES".equals(a)'),
    ("R6F-M06_drop_request_schedule_exact_alarm",
     '                || "android.settings.REQUEST_SCHEDULE_EXACT_ALARM".equals(a)',
     '                || "android.settings.NO_SUCH_EXACT_ALARM".equals(a)'),
    ("R6F-M07_drop_per_app_package_uri_routing",
     '            if (data != null && "package".equals(data.getScheme())) {\n'
     '                params.uri = OH_SETTINGS_APP_INFO_URI;\n'
     '                String pkg = data.getSchemeSpecificPart();',
     '            if (false && data != null && "package".equals(data.getScheme())) {\n'
     '                params.uri = OH_SETTINGS_APP_INFO_URI;\n'
     '                String pkg = data.getSchemeSpecificPart();'),
    ("R6F-M08_drop_notification_listener_settings",
     '        } else if ("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS".equals(a)',
     '        } else if ("android.settings.NO_SUCH_NOTIF_LISTENER".equals(a)'),
    ("R6F-M09_drop_regional_preferences_settings",
     '        } else if ("android.settings.REGIONAL_PREFERENCES_SETTINGS".equals(a)',
     '        } else if ("android.settings.NO_SUCH_REGIONAL".equals(a)'),
    ("R6F-M10_drop_manage_all_files_access",
     '        } else if ("android.settings.MANAGE_ALL_FILES_ACCESS_PERMISSION".equals(a)',
     '        } else if ("android.settings.NO_SUCH_ALL_FILES".equals(a)'),
    ("R6F-M11_drop_power_usage_summary",
     '                || "android.intent.action.POWER_USAGE_SUMMARY".equals(a)',
     '                || "android.intent.action.NO_SUCH_POWER_USAGE".equals(a)'),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    javac, java = find_javac_java()
    iwc_src = (ROOT / IWC_REL).read_text(encoding="utf-8")
    ok, msg = run_case(iwc_src, javac, java)
    if not ok:
        print(f"[BASELINE FAIL] {msg}")
        return 1
    print(f"[BASELINE PASS] {msg}")

    if not args.selftest_mutations:
        return 0

    killed = 0
    for name, old, new in MUTATIONS:
        if old not in iwc_src:
            print(f"[ANCHOR MISSING] {name}")
            return 1
        mut = iwc_src.replace(old, new, 1)
        m_ok, m_msg = run_case(mut, javac, java)
        if m_ok:
            print(f"[MUTANT SURVIVED] {name}")
            return 1
        killed += 1
        first_line = m_msg.splitlines()[-1] if m_msg else ""
        print(f"[MUTANT KILLED] {name}: {first_line}")
    print(f"ALL PASS: baseline + {killed}/{len(MUTATIONS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
