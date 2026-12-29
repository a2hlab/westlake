#!/usr/bin/env python3
"""Host behavioral + mutation suite for Round r5o (Route B):

1. PlatformPermissionGroups + PermissionManagerAdapter + PackageManagerAdapter
   (`#875 VN: Photo & Video Editor` — NameNotFoundException: android.permission-group.NOTIFICATIONS):
   - Reads real AOSP 17 platform permission groups from PlatformPackage.parsed().getPermissionGroups()
     (framework-res.apk) without modifying PlatformPackage.java.
   - Returns fresh PermissionGroupInfo copies with packageName="android", real resource IDs,
     priority, flags, and defensive metaData Bundle copy ONLY when GET_META_DATA is requested.
   - Strictly fail-closed: android.permission-group.HEALTH (absent from framework-res.apk on
     devices without Health Connect) and any unknown/null/empty group strictly return null.
   - PackageManagerAdapter.getPermissionGroupInfo delegates cleanly to PermissionManagerAdapter.
   - Transient parse failure returns null without caching an empty map; RuntimeException and
     LinkageError in lookup are caught and return null.

2. IntentWantConverter.applyExplicitTarget (`#832 Google Home`):
   - Routes android.settings.ADD_ACCOUNT_SETTINGS and android.settings.SYNC_SETTINGS explicitly
     to com.ohos.settings / com.ohos.settings.MainAbility (action=null) while preserving all
     existing r5i/r5k settings routes and leaving unrelated actions untouched.

3. ActivityTaskManagerAdapter non-blocking main-Looper deferred same-app 2097177 retry
   (`#774 MacroDroid` — IntroActivity -> NewHomeScreenActivity while InvisibleActivity finishes):
   - On main Looper with requestCode < 0, a strictly same-package 2097177 denial schedules a
     non-blocking Handler.postDelayed retry (up to 8 x 40ms), holds a PendingOhLaunchGate caller
     guard so an immediate IntroActivity.finish() stays deferred until retry finishes, returns
     START_SUCCESS immediately without Thread.sleep, and releases the guard cleanly on success,
     non-2097177 error, exhaustion, or postDelayed failure.
   - Strictly keeps requestCode >= 0 or off-main-Looper on synchronous startViaOhForResult, and
     strictly returns START_PERMISSION_DENIED (0 retries, 0 guards) for cross-app targets,
     spoofed setPackage(selfPkg) foreign components, unscoped implicit intents, and non-2097177
     OH denials.

Run:
  python3 tool/tests/host_r5o_perm_groups_settings_deferred_bal_test.py [--selftest-mutations]
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PPG_REL = "src/framework/app-bridge/package-manager/java/PlatformPermissionGroups.java"
PERM_REL = "src/framework/app-bridge/package-manager/java/PermissionManagerAdapter.java"
PM_REL = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
IWC_REL = "src/framework/app-bridge/activity/java/IntentWantConverter.java"
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"


def extract_method(src: str, sig: str) -> str:
    idx = src.find(sig)
    if idx < 0:
        raise AssertionError(f"missing method signature: {sig!r}")
    brace = src.find("{", idx)
    if brace < 0:
        raise AssertionError(f"missing '{{' for: {sig!r}")
    depth = 0
    in_str = in_chr = in_line = in_blk = False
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
    raise AssertionError(f"unbalanced braces for: {sig!r}")


def extract_slice(src: str, start_anchor: str, end_anchor: str) -> str:
    s = src.find(start_anchor)
    if s < 0:
        raise AssertionError(f"missing start anchor: {start_anchor!r}")
    e = src.find(end_anchor, s)
    if e < 0:
        raise AssertionError(f"missing end anchor: {end_anchor!r}")
    return src[s:e]


def find_javac_java() -> tuple[str, str]:
    javac = shutil.which("javac")
    java = shutil.which("java")
    if javac and java:
        return javac, java
    for cand in (
        "/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin",
        "/build/aosp17/prebuilts/jdk/jdk17/linux-x86/bin",
        "/usr/lib/jvm/java-21-openjdk-amd64/bin",
        "/usr/lib/jvm/java-17-openjdk-amd64/bin",
    ):
        jc = os.path.join(cand, "javac")
        jv = os.path.join(cand, "java")
        if os.path.isfile(jc) and os.path.isfile(jv):
            return jc, jv
    raise RuntimeError("javac/java not found")


def run_suite(
    ppg_src: str,
    perm_src: str,
    pm_src: str,
    iwc_src: str,
    atm_src: str,
    javac: str,
    java: str,
) -> tuple[bool, str]:
    # Source checks: startActivity & startActivityAsUser must call startViaOhForResultOrDeferMainBal
    sa_body = extract_method(atm_src, "    public int startActivity(")
    sau_body = extract_method(atm_src, "    public int startActivityAsUser(")
    if 'startViaOhForResultOrDeferMainBal("startActivity"' not in sa_body:
        return False, "startActivity does not dispatch via startViaOhForResultOrDeferMainBal"
    if 'startViaOhForResultOrDeferMainBal("startActivityAsUser"' not in sau_body:
        return False, "startActivityAsUser does not dispatch via startViaOhForResultOrDeferMainBal"

    perm_get_grp = extract_method(
        perm_src, "    public PermissionGroupInfo getPermissionGroupInfo(String groupName, int flags)"
    )
    pm_get_grp = extract_method(
        pm_src, "    public PermissionGroupInfo getPermissionGroupInfo(String name, int flags)"
    )
    iwc_explicit = extract_method(
        iwc_src, "    private static void applyExplicitTarget("
    ).replace("private static void applyExplicitTarget(", "public static void applyExplicitTarget(")

    atm_own = extract_method(atm_src, "    static boolean isOwnPackageTarget(Intent intent)")
    atm_main_consts = extract_slice(
        atm_src,
        "    static final int SAME_PKG_BAL_MAIN_MAX_RETRIES =",
        "    static boolean isOnMainLooper(",
    )
    atm_resolve_tok = extract_method(atm_src, "    static long resolveCallerOhTokenAddr(IBinder resultTo)")
    atm_defer_entry = extract_method(
        atm_src, "    private int startViaOhForResultOrDeferMainBal(final String what, final Intent intent,"
    ).replace("private int startViaOhForResultOrDeferMainBal(", "public int startViaOhForResultOrDeferMainBal(")
    atm_sched = extract_method(
        atm_src, "    private boolean scheduleMainLooperOwnPkgBalRetry(final String what, final Intent intent,"
    )
    # Check real production Looper/Handler hooks exist
    if "Looper.myLooper() == main" not in extract_method(atm_src, "    static boolean isOnMainLooper()"):
        return False, "isOnMainLooper missing Looper.myLooper() == main check"
    if "postDelayed(r, delayMs)" not in extract_method(atm_src, "    static boolean postDelayedMain(Runnable r, long delayMs)"):
        return False, "postDelayedMain missing Handler.postDelayed"

    with tempfile.TemporaryDirectory(prefix="r5o_test_") as td:
        base = Path(td)
        for d in (
            "android/os",
            "android/app",
            "android/net",
            "android/content",
            "android/content/pm",
            "com/android/internal/pm/pkg/component",
            "com/android/server/pm/pkg",
            "adapter/core",
            "adapter/packagemanager",
            "adapter/activity",
        ):
            (base / d).mkdir(parents=True, exist_ok=True)

        # ---- Android / AOSP stubs ----
        (base / "android/os/IBinder.java").write_text("package android.os; public interface IBinder {}\n")
        (base / "android/os/Binder.java").write_text("package android.os; public class Binder implements IBinder {}\n")
        (base / "android/os/Bundle.java").write_text(
            "package android.os;\n"
            "import java.util.*;\n"
            "public class Bundle {\n"
            "    public final Map<String, String> kv = new HashMap<>();\n"
            "    public Bundle() {}\n"
            "    public Bundle(Bundle o) { this.kv.putAll(o.kv); }\n"
            "    public boolean isEmpty() { return kv.isEmpty(); }\n"
            "    public void putString(String k, String v) { kv.put(k, v); }\n"
            "    public String getString(String k) { return kv.get(k); }\n"
            "}\n"
        )
        (base / "android/net/Uri.java").write_text(
            "package android.net;\n"
            "public class Uri {\n"
            "    private final String raw, scheme, ssp;\n"
            "    public Uri(String raw, String scheme, String ssp) { this.raw = raw; this.scheme = scheme; this.ssp = ssp; }\n"
            "    public String getScheme() { return scheme; }\n"
            "    public String getSchemeSpecificPart() { return ssp; }\n"
            "    public String toString() { return raw; }\n"
            "}\n"
        )
        (base / "android/content/ComponentName.java").write_text(
            "package android.content;\n"
            "public class ComponentName {\n"
            "    private final String pkg, cls;\n"
            "    public ComponentName(String p, String c) { this.pkg = p; this.cls = c; }\n"
            "    public String getPackageName() { return pkg; }\n"
            "    public String getClassName() { return cls; }\n"
            "}\n"
        )
        (base / "android/content/Intent.java").write_text(
            "package android.content;\n"
            "import android.net.Uri;\n"
            "public class Intent {\n"
            "    public static final String ACTION_VIEW = \"android.intent.action.VIEW\";\n"
            "    public static final String ACTION_OPEN_DOCUMENT = \"android.intent.action.OPEN_DOCUMENT\";\n"
            "    public static final String ACTION_CREATE_DOCUMENT = \"android.intent.action.CREATE_DOCUMENT\";\n"
            "    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;\n"
            "    private String action, pkg;\n"
            "    private ComponentName comp;\n"
            "    private Uri data;\n"
            "    private int flags;\n"
            "    public Intent() {}\n"
            "    public Intent(String action) { this.action = action; }\n"
            "    public Intent(Intent o) {\n"
            "        this.action = o.action; this.pkg = o.pkg; this.comp = o.comp; this.data = o.data; this.flags = o.flags;\n"
            "    }\n"
            "    public String getAction() { return action; }\n"
            "    public Intent setAction(String a) { action = a; return this; }\n"
            "    public ComponentName getComponent() { return comp; }\n"
            "    public Intent setComponent(ComponentName c) { comp = c; return this; }\n"
            "    public String getPackage() { return pkg; }\n"
            "    public Intent setPackage(String p) { pkg = p; return this; }\n"
            "    public Uri getData() { return data; }\n"
            "    public Intent setData(Uri d) { data = d; return this; }\n"
            "    public int getFlags() { return flags; }\n"
            "    public Intent setFlags(int f) { flags = f; return this; }\n"
            "}\n"
        )
        (base / "android/content/pm/PackageManager.java").write_text(
            "package android.content.pm; public abstract class PackageManager { public static final int GET_META_DATA = 0x80; }\n"
        )
        (base / "android/content/pm/PermissionGroupInfo.java").write_text(
            "package android.content.pm;\n"
            "public class PermissionGroupInfo {\n"
            "    public String name, packageName;\n"
            "    public int labelRes, icon, banner, logo, descriptionRes, requestRes, priority, flags;\n"
            "    public final int requestDetailResourceId, backgroundRequestResourceId, backgroundRequestDetailResourceId;\n"
            "    public CharSequence nonLocalizedLabel;\n"
            "    public android.os.Bundle metaData;\n"
            "    public PermissionGroupInfo(int reqDetail, int bgReq, int bgReqDetail) {\n"
            "        this.requestDetailResourceId = reqDetail;\n"
            "        this.backgroundRequestResourceId = bgReq;\n"
            "        this.backgroundRequestDetailResourceId = bgReqDetail;\n"
            "    }\n"
            "}\n"
        )
        (base / "android/app/ActivityManager.java").write_text(
            "package android.app;\n"
            "public class ActivityManager {\n"
            "    public static final int START_SUCCESS = 0;\n"
            "    public static final int START_CLASS_NOT_FOUND = -92;\n"
            "    public static final int START_PERMISSION_DENIED = -94;\n"
            "    public static final int START_ABORTED = 102;\n"
            "}\n"
        )
        (base / "android/app/ActivityThread.java").write_text(
            "package android.app;\n"
            "public class ActivityThread {\n"
            "    public static String CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "    public static String currentPackageName() { return CURRENT_PKG; }\n"
            "}\n"
        )
        (base / "com/android/internal/pm/pkg/component/ParsedPermissionGroup.java").write_text(
            "package com.android.internal.pm.pkg.component;\n"
            "public interface ParsedPermissionGroup {\n"
            "    String getName();\n"
            "    int getLabelRes();\n"
            "    CharSequence getNonLocalizedLabel();\n"
            "    int getIcon();\n"
            "    int getBanner();\n"
            "    int getLogo();\n"
            "    int getDescriptionRes();\n"
            "    int getRequestRes();\n"
            "    int getRequestDetailRes();\n"
            "    int getBackgroundRequestRes();\n"
            "    int getBackgroundRequestDetailRes();\n"
            "    int getPriority();\n"
            "    int getFlags();\n"
            "    android.os.Bundle getMetaData();\n"
            "}\n"
        )
        (base / "com/android/server/pm/pkg/AndroidPackage.java").write_text(
            "package com.android.server.pm.pkg;\n"
            "import com.android.internal.pm.pkg.component.ParsedPermissionGroup;\n"
            "import java.util.List;\n"
            "public interface AndroidPackage {\n"
            "    List<ParsedPermissionGroup> getPermissionGroups();\n"
            "}\n"
        )
        (base / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core;\n"
            "public final class AdapterLog {\n"
            "    public static void i(String t, String m) {}\n"
            "    public static void w(String t, String m) {}\n"
            "    public static void d(String t, String m) {}\n"
            "    public static void e(String t, String m) {}\n"
            "}\n"
        )
        (base / "adapter/core/OhTokenRegistry.java").write_text(
            "package adapter.core;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public final class OhTokenRegistry {\n"
            "    public static final Map<IBinder, Long> TOKENS = new HashMap<>();\n"
            "    public static Long findTaskOhToken(IBinder tok) { return TOKENS.get(tok); }\n"
            "}\n"
        )

        # ---- Part 1: PlatformPermissionGroups + PermissionManagerAdapter + PackageManagerAdapter ----
        (base / "adapter/packagemanager/PlatformPackage.java").write_text(
            "package adapter.packagemanager;\n"
            "import com.android.internal.pm.pkg.component.ParsedPermissionGroup;\n"
            "import com.android.server.pm.pkg.AndroidPackage;\n"
            "import java.util.*;\n"
            "final class PlatformPackage {\n"
            "    public static boolean FAIL_PARSE = false;\n"
            "    public static RuntimeException THROW_RT = null;\n"
            "    public static LinkageError THROW_LINK = null;\n"
            "    public static List<ParsedPermissionGroup> GROUPS = new ArrayList<>();\n"
            "    static AndroidPackage parsed() {\n"
            "        if (THROW_RT != null) throw THROW_RT;\n"
            "        if (THROW_LINK != null) throw THROW_LINK;\n"
            "        if (FAIL_PARSE) return null;\n"
            "        return () -> GROUPS;\n"
            "    }\n"
            "}\n"
        )
        (base / "adapter/packagemanager/PlatformPermissionGroups.java").write_text(ppg_src)
        (base / "adapter/packagemanager/PermissionManagerAdapter.java").write_text(
            "package adapter.packagemanager;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.content.pm.PermissionGroupInfo;\n"
            "public final class PermissionManagerAdapter {\n"
            "    private static final String TAG = \"OH_PermMgr\";\n"
            "    private static final PermissionManagerAdapter INST = new PermissionManagerAdapter();\n"
            "    public static PermissionManagerAdapter getInstance() { return INST; }\n"
            "    private static void logHonest(String m) {}\n"
            + perm_get_grp + "\n"
            "}\n"
        )
        (base / "adapter/packagemanager/PackageManagerAdapter.java").write_text(
            "package adapter.packagemanager;\n"
            "import android.content.pm.PermissionGroupInfo;\n"
            "public final class PackageManagerAdapter {\n"
            + pm_get_grp + "\n"
            "}\n"
        )

        # ---- Part 2: IntentWantConverter ----
        (base / "adapter/activity/IntentWantConverter.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.content.Intent;\n"
            "import android.net.Uri;\n"
            "public final class IntentWantConverter {\n"
            "    private static final String TAG = \"OH_Want\";\n"
            "    private static final String OH_SETTINGS_BUNDLE = \"com.ohos.settings\";\n"
            "    private static final String OH_SETTINGS_APP_INFO_URI = \"application_info_entry\";\n"
            "    private static String mapPackageToBundleName(String pkg) { return pkg; }\n"
            "    public static final class WantParams {\n"
            "        public String bundleName, abilityName, action, uri;\n"
            "        public String[] ohParams;\n"
            "    }\n"
            + iwc_explicit + "\n"
            "}\n"
        )

        # ---- Part 3: ActivityTaskManagerAdapter main-Looper deferred retry ----
        (base / "adapter/activity/LifecycleAdapter.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "public final class LifecycleAdapter {\n"
            "    public static IBinder FG = null;\n"
            "    public static IBinder getForegroundToken() { return FG; }\n"
            "}\n"
        )
        (base / "adapter/activity/InProcessActivityStarter.java").write_text(
            "package adapter.activity;\n"
            "import android.content.Intent;\n"
            "public final class InProcessActivityStarter {\n"
            "    public static int PEEK_FLAGS = 0;\n"
            "    public static int peekOhLaunchFlags(Intent i) { return PEEK_FLAGS != 0 ? PEEK_FLAGS : (i != null ? i.getFlags() : 0); }\n"
            "}\n"
        )
        (base / "adapter/activity/PendingOhLaunchGate.java").write_text(
            "package adapter.activity;\n"
            "import java.util.*;\n"
            "public final class PendingOhLaunchGate {\n"
            "    public static final class Attempt {\n"
            "        public final long addr; public final boolean sameApp; public final String launchId;\n"
            "        public Attempt(long a, boolean s, String id) { addr = a; sameApp = s; launchId = id; }\n"
            "    }\n"
            "    public static final List<Attempt> ACTIVE_GUARDS = new ArrayList<>();\n"
            "    public static int BEGIN_COUNT = 0;\n"
            "    public static int COMPLETE_COUNT = 0;\n"
            "    public static int LAST_START_RC = 0;\n"
            "    public static void reset() { ACTIVE_GUARDS.clear(); BEGIN_COUNT = 0; COMPLETE_COUNT = 0; LAST_START_RC = 0; }\n"
            "    static void clearLastStartRc() { LAST_START_RC = 0; }\n"
            "    static int lastStartRc() { return LAST_START_RC; }\n"
            "    static Attempt begin(long addr, boolean sameApp, String launchId) {\n"
            "        if (addr == 0L) return null;\n"
            "        BEGIN_COUNT++;\n"
            "        Attempt a = new Attempt(addr, sameApp, launchId);\n"
            "        ACTIVE_GUARDS.add(a);\n"
            "        return a;\n"
            "    }\n"
            "    static void complete(Attempt attempt, int rc) {\n"
            "        LAST_START_RC = rc;\n"
            "        if (attempt != null) { COMPLETE_COUNT++; ACTIVE_GUARDS.remove(attempt); }\n"
            "    }\n"
            "    static boolean isDestroyed(android.os.IBinder tok) { return false; }\n"
            "    static void extendDeferredBalGuard(Attempt attempt) {}\n"
            "}\n"
        )
        (base / "adapter/activity/AtmR5oProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.app.ActivityManager;\n"
            "import android.content.ComponentName;\n"
            "import android.content.Intent;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public class AtmR5oProd {\n"
            "    private static final String TAG = \"AtmR5o\";\n"
            "    public static final int OH_CHECK_PERMISSION_FAILED = 2097177;\n"
            "    public static boolean ON_MAIN_LOOPER = true;\n"
            "    public static boolean ALLOW_POST = true;\n"
            "    public static int SYNC_FALLBACK_CALLS = 0;\n"
            "    public static int SYNC_RETRY_FALLBACK_CALLS = 0;\n"
            "    public static final List<Integer> SCRIPTED_OH_RCS = new ArrayList<>();\n"
            "    public static final List<Integer> SCRIPTED_ANDROID_RCS = new ArrayList<>();\n"
            "    public static final List<Integer> SEEN_LAUNCH_FLAGS = new ArrayList<>();\n"
            "    public static final Deque<Runnable> POSTED = new ArrayDeque<>();\n"
            "    public static final List<Long> POST_DELAYS = new ArrayList<>();\n"
            "    public static int BRIDGE_CALLS = 0;\n"
            "    public static void reset() {\n"
            "        ON_MAIN_LOOPER = true; ALLOW_POST = true;\n"
            "        SYNC_FALLBACK_CALLS = 0; SYNC_RETRY_FALLBACK_CALLS = 0;\n"
            "        SCRIPTED_OH_RCS.clear(); SCRIPTED_ANDROID_RCS.clear();\n"
            "        SEEN_LAUNCH_FLAGS.clear(); POSTED.clear(); POST_DELAYS.clear();\n"
            "        BRIDGE_CALLS = 0; InProcessActivityStarter.PEEK_FLAGS = 0;\n"
            "        PendingOhLaunchGate.reset();\n"
            "    }\n"
            "    static boolean isOnMainLooper() { return ON_MAIN_LOOPER; }\n"
            "    static boolean postDelayedMain(Runnable r, long delayMs) {\n"
            "        if (!ALLOW_POST) return false;\n"
            "        POST_DELAYS.add(delayMs);\n"
            "        POSTED.addLast(r);\n"
            "        return true;\n"
            "    }\n"
            "    private int startViaOhForResult(String what, Intent intent, IBinder resultTo, String resultWho, int req) {\n"
            "        SYNC_FALLBACK_CALLS++;\n"
            "        return ActivityManager.START_SUCCESS;\n"
            "    }\n"
            "    private int retryOwnPackageBalTransition(String what, Intent intent, IBinder resultTo, String resultWho, int req, int flags) {\n"
            "        SYNC_RETRY_FALLBACK_CALLS++;\n"
            "        return ActivityManager.START_ABORTED;\n"
            "    }\n"
            "    private int startViaOh(String what, Intent intent, IBinder resultTo) {\n"
            "        return bridgeStartAbility(intent, resultTo, InProcessActivityStarter.peekOhLaunchFlags(intent));\n"
            "    }\n"
            "    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags) {\n"
            "        int idx = BRIDGE_CALLS++;\n"
            "        SEEN_LAUNCH_FLAGS.add(launchFlags);\n"
            "        int ohRc = idx < SCRIPTED_OH_RCS.size() ? SCRIPTED_OH_RCS.get(idx) : 0;\n"
            "        PendingOhLaunchGate.complete(null, ohRc);\n"
            "        if (idx < SCRIPTED_ANDROID_RCS.size()) return SCRIPTED_ANDROID_RCS.get(idx);\n"
            "        return ohRc == 0 ? ActivityManager.START_SUCCESS : ActivityManager.START_PERMISSION_DENIED;\n"
            "    }\n"
            + atm_own + "\n"
            + atm_main_consts + "\n"
            + atm_resolve_tok + "\n"
            + atm_defer_entry + "\n"
            + atm_sched + "\n"
            "}\n"
        )

        # ---- Driver exercising ALL 3 fixes ----
        (base / "adapter/packagemanager/R5oTest.java").write_text(
            "package adapter.packagemanager;\n"
            "import adapter.activity.*;\n"
            "import adapter.core.OhTokenRegistry;\n"
            "import android.app.*;\n"
            "import android.content.*;\n"
            "import android.content.pm.*;\n"
            "import android.os.*;\n"
            "import com.android.internal.pm.pkg.component.ParsedPermissionGroup;\n"
            "import java.util.*;\n"
            "public class R5oTest {\n"
            "    static void check(boolean cond, String msg) {\n"
            "        if (!cond) throw new AssertionError(\"FAIL: \" + msg);\n"
            "    }\n"
            "    static ParsedPermissionGroup mkGroup(String name, int prio, Bundle meta) {\n"
            "        return new ParsedPermissionGroup() {\n"
            "            public String getName() { return name; }\n"
            "            public int getLabelRes() { return 201; }\n"
            "            public CharSequence getNonLocalizedLabel() { return \"Notifications\"; }\n"
            "            public int getIcon() { return 202; }\n"
            "            public int getBanner() { return 203; }\n"
            "            public int getLogo() { return 204; }\n"
            "            public int getDescriptionRes() { return 205; }\n"
            "            public int getRequestRes() { return 206; }\n"
            "            public int getRequestDetailRes() { return 207; }\n"
            "            public int getBackgroundRequestRes() { return 208; }\n"
            "            public int getBackgroundRequestDetailRes() { return 209; }\n"
            "            public int getPriority() { return prio; }\n"
            "            public int getFlags() { return 3; }\n"
            "            public Bundle getMetaData() { return meta; }\n"
            "        };\n"
            "    }\n"
            "    public static void main(String[] args) {\n"
            "        // === PART 1: PlatformPermissionGroups + PermissionManagerAdapter + PackageManagerAdapter ===\n"
            "        PermissionManagerAdapter pma = PermissionManagerAdapter.getInstance();\n"
            "        PackageManagerAdapter pm = new PackageManagerAdapter();\n"
            "        Bundle origMeta = new Bundle();\n"
            "        origMeta.putString(\"k\", \"v1\");\n"
            "        PlatformPackage.GROUPS = Arrays.asList(\n"
            "            mkGroup(\"android.permission-group.NOTIFICATIONS\", 10, origMeta),\n"
            "            mkGroup(\"android.permission-group.CAMERA\", 20, null)\n"
            "        );\n"
            "        // 1a. Transient parse failure returns null and does NOT cache empty map\n"
            "        PlatformPackage.FAIL_PARSE = true;\n"
            "        check(pma.getPermissionGroupInfo(\"android.permission-group.NOTIFICATIONS\", 0) == null, \"transient fail -> null\");\n"
            "        PlatformPackage.FAIL_PARSE = false;\n"
            "        // 1b. Real platform NOTIFICATIONS group populated accurately without GET_META_DATA\n"
            "        PermissionGroupInfo g1 = pma.getPermissionGroupInfo(\"android.permission-group.NOTIFICATIONS\", 0);\n"
            "        check(g1 != null, \"NOTIFICATIONS group must resolve\");\n"
            "        check(\"android.permission-group.NOTIFICATIONS\".equals(g1.name), \"name\");\n"
            "        check(\"android\".equals(g1.packageName), \"packageName must be android\");\n"
            "        check(g1.labelRes == 201 && g1.descriptionRes == 205 && g1.requestRes == 206\n"
            "            && g1.requestDetailResourceId == 207 && g1.backgroundRequestResourceId == 208\n"
            "            && g1.backgroundRequestDetailResourceId == 209 && g1.priority == 10 && g1.flags == 3,\n"
            "            \"group resource/priority/flags fields\");\n"
            "        check(g1.metaData == null, \"metaData omitted without GET_META_DATA\");\n"
            "        // 1c. With GET_META_DATA -> fresh defensive copy\n"
            "        PermissionGroupInfo g2 = pm.getPermissionGroupInfo(\"android.permission-group.NOTIFICATIONS\", PackageManager.GET_META_DATA);\n"
            "        check(g2 != null && g2 != g1, \"PackageManagerAdapter delegates & returns fresh copy\");\n"
            "        check(g2.metaData != null && g2.metaData != origMeta && \"v1\".equals(g2.metaData.getString(\"k\")), \"defensive metaData copy\");\n"
            "        g2.metaData.putString(\"k\", \"mutated\");\n"
            "        check(\"v1\".equals(origMeta.getString(\"k\")), \"caller mutation must not corrupt cached Bundle\");\n"
            "        // 1d. Strictly fail-closed: HEALTH (no Health Connect!) & unknown/null/empty -> null\n"
            "        check(pma.getPermissionGroupInfo(\"android.permission-group.HEALTH\", 0) == null, \"HEALTH must remain null\");\n"
            "        check(pm.getPermissionGroupInfo(\"android.permission-group.HEALTH\", 0) == null, \"PM HEALTH must remain null\");\n"
            "        check(pma.getPermissionGroupInfo(\"com.example.UNKNOWN\", 0) == null, \"unknown must return null\");\n"
            "        check(pma.getPermissionGroupInfo(\"\", 0) == null, \"empty must return null\");\n"
            "        check(pma.getPermissionGroupInfo(null, 0) == null, \"null must return null\");\n"
            "\n"
            "        // === PART 2: IntentWantConverter ADD_ACCOUNT_SETTINGS & SYNC_SETTINGS ===\n"
            "        for (String act : new String[] { \"android.settings.ADD_ACCOUNT_SETTINGS\", \"android.settings.SYNC_SETTINGS\" }) {\n"
            "            IntentWantConverter.WantParams wp = new IntentWantConverter.WantParams();\n"
            "            wp.action = act;\n"
            "            IntentWantConverter.applyExplicitTarget(new Intent(act), wp);\n"
            "            check(\"com.ohos.settings\".equals(wp.bundleName) && \"com.ohos.settings.MainAbility\".equals(wp.abilityName)\n"
            "                && wp.action == null, \"settings route failed for \" + act);\n"
            "        }\n"
            "        IntentWantConverter.WantParams unrelated = new IntentWantConverter.WantParams();\n"
            "        unrelated.action = \"com.example.CUSTOM\";\n"
            "        IntentWantConverter.applyExplicitTarget(new Intent(\"com.example.CUSTOM\"), unrelated);\n"
            "        check(unrelated.bundleName == null && \"com.example.CUSTOM\".equals(unrelated.action), \"unrelated action untouched\");\n"
            "\n"
            "        // === PART 3: ActivityTaskManagerAdapter non-blocking main-Looper deferred 2097177 retry ===\n"
            "        AtmR5oProd atm = new AtmR5oProd();\n"
            "        IBinder introTok = new Binder();\n"
            "        OhTokenRegistry.TOKENS.put(introTok, 0x1001L);\n"
            "        ActivityThread.CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "        Intent ownNewHome = new Intent().setComponent(\n"
            "            new ComponentName(\"com.arlosoft.macrodroid\", \"com.arlosoft.macrodroid.homescreen.NewHomeScreenActivity\"));\n"
            "\n"
            "        // 3a. Main Looper + requestCode < 0 + own-pkg 2097177: returns START_SUCCESS immediately,\n"
            "        //     holds PendingOhLaunchGate guard while retrying, succeeds on retry #3, releases guard!\n"
            "        AtmR5oProd.reset();\n"
            "        InProcessActivityStarter.PEEK_FLAGS = Intent.FLAG_ACTIVITY_NEW_TASK;\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(0);\n"
            "        int rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"must return START_SUCCESS immediately, got \" + rc);\n"
            "        check(AtmR5oProd.BRIDGE_CALLS == 1, \"only initial call synchronous\");\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.size() == 1 && PendingOhLaunchGate.ACTIVE_GUARDS.get(0).addr == 0x1001L,\n"
            "            \"caller PendingOhLaunchGate guard must stay active while deferred retry pending\");\n"
            "        check(AtmR5oProd.POSTED.size() == 1 && AtmR5oProd.POST_DELAYS.get(0) == 40L, \"retry #1 posted at 40ms\");\n"
            "        // Drain posted retries one by one\n"
            "        AtmR5oProd.POSTED.removeFirst().run(); // retry #1 -> 2097177\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.size() == 1 && AtmR5oProd.POSTED.size() == 1, \"guard kept across retry #1\");\n"
            "        AtmR5oProd.POSTED.removeFirst().run(); // retry #2 -> 2097177\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.size() == 1 && AtmR5oProd.POSTED.size() == 1, \"guard kept across retry #2\");\n"
            "        AtmR5oProd.POSTED.removeFirst().run(); // retry #3 -> 0 (SUCCESS!)\n"
            "        check(AtmR5oProd.BRIDGE_CALLS == 4, \"initial + 3 deferred retries\");\n"
            "        check(AtmR5oProd.POSTED.isEmpty(), \"no further retries after success\");\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.isEmpty(), \"placeholder guard released on success\");\n"
            "        check(AtmR5oProd.SEEN_LAUNCH_FLAGS.get(3) == Intent.FLAG_ACTIVITY_NEW_TASK, \"launchFlags preserved on deferred retry\");\n"
            "\n"
            "        // 3b. Exhaustion after 8 deferred retries cleanly releases guard (zero leak)\n"
            "        AtmR5oProd.reset();\n"
            "        for (int i = 0; i < 12; i++) AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"scheduled deferred retry returns START_SUCCESS\");\n"
            "        int steps = 0;\n"
            "        while (!AtmR5oProd.POSTED.isEmpty() && steps < 20) { AtmR5oProd.POSTED.removeFirst().run(); steps++; }\n"
            "        check(steps == 8, \"expected 8 deferred retries, got \" + steps);\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.isEmpty(), \"guard released on exhaustion\");\n"
            "\n"
            "        // 3c. PostDelayed failure (looper quitting) releases guard and falls back cleanly\n"
            "        AtmR5oProd.reset();\n"
            "        AtmR5oProd.ALLOW_POST = false;\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_ABORTED && AtmR5oProd.SYNC_RETRY_FALLBACK_CALLS == 1, \"fallback on post failure\");\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.isEmpty(), \"guard released when postDelayed returns false\");\n"
            "\n"
            "        // 3d. requestCode >= 0 OR off-main-Looper delegates straight to synchronous startViaOhForResult\n"
            "        AtmR5oProd.reset();\n"
            "        atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, \"w\", 5);\n"
            "        check(AtmR5oProd.SYNC_FALLBACK_CALLS == 1 && AtmR5oProd.BRIDGE_CALLS == 0, \"requestCode>=0 stays sync\");\n"
            "        AtmR5oProd.reset();\n"
            "        AtmR5oProd.ON_MAIN_LOOPER = false;\n"
            "        atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(AtmR5oProd.SYNC_FALLBACK_CALLS == 1 && AtmR5oProd.BRIDGE_CALLS == 0, \"off-main-looper stays sync\");\n"
            "\n"
            "        // 3e. Cross-app explicit / spoofed package / unscoped implicit / non-2097177 -> STRICT DENIED (0 retries, 0 guards)\n"
            "        Intent foreign = new Intent().setComponent(new ComponentName(\"com.other.app\", \"com.other.app.X\")).setPackage(\"com.arlosoft.macrodroid\");\n"
            "        AtmR5oProd.reset();\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", foreign, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED && AtmR5oProd.POSTED.isEmpty() && PendingOhLaunchGate.BEGIN_COUNT == 0,\n"
            "            \"foreign component must stay DENIED with 0 retries\");\n"
            "        AtmR5oProd.reset();\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097186);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED && AtmR5oProd.POSTED.isEmpty() && PendingOhLaunchGate.BEGIN_COUNT == 0,\n"
            "            \"non-2097177 must stay DENIED with 0 retries\");\n"
            "\n"
            "        // 3f. Foreground-token fallback resolves caller guard when resultTo is null\n"
            "        AtmR5oProd.reset();\n"
            "        LifecycleAdapter.FG = introTok;\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5oProd.SCRIPTED_OH_RCS.add(0);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, null, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS && PendingOhLaunchGate.ACTIVE_GUARDS.size() == 1\n"
            "            && PendingOhLaunchGate.ACTIVE_GUARDS.get(0).addr == 0x1001L, \"fg token fallback guards caller\");\n"
            "        AtmR5oProd.POSTED.removeFirst().run();\n"
            "        check(PendingOhLaunchGate.ACTIVE_GUARDS.isEmpty(), \"fg-token guard released on success\");\n"
            "\n"
            "        System.out.println(\"R5O_ALL_TESTS_PASS\");\n"
            "    }\n"
            "}\n"
        )

        # Also test RuntimeException and LinkageError catches in PermissionManagerAdapter in a fresh JVM
        (base / "adapter/packagemanager/R5oCatchTest.java").write_text(
            "package adapter.packagemanager;\n"
            "public class R5oCatchTest {\n"
            "    public static void main(String[] args) {\n"
            "        PermissionManagerAdapter pma = PermissionManagerAdapter.getInstance();\n"
            "        PlatformPackage.THROW_RT = new IllegalStateException(\"rt\");\n"
            "        if (pma.getPermissionGroupInfo(\"android.permission-group.NOTIFICATIONS\", 0) != null) throw new AssertionError(\"rt\");\n"
            "        PlatformPackage.THROW_RT = null;\n"
            "        PlatformPackage.THROW_LINK = new NoSuchMethodError(\"link\");\n"
            "        if (pma.getPermissionGroupInfo(\"android.permission-group.NOTIFICATIONS\", 0) != null) throw new AssertionError(\"link\");\n"
            "        System.out.println(\"R5O_CATCH_PASS\");\n"
            "    }\n"
            "}\n"
        )

        java_files = sorted(str(p) for p in base.rglob("*.java"))
        comp = subprocess.run([javac, *java_files], capture_output=True, text=True)
        if comp.returncode != 0:
            return False, f"javac failed:\n{comp.stderr}"
        for cls, ok_tok in (
            ("adapter.packagemanager.R5oTest", "R5O_ALL_TESTS_PASS"),
            ("adapter.packagemanager.R5oCatchTest", "R5O_CATCH_PASS"),
        ):
            run = subprocess.run([java, "-cp", str(base), cls], capture_output=True, text=True)
            if run.returncode != 0 or ok_tok not in run.stdout:
                return False, f"{cls} failed (rc={run.returncode}):\n{run.stdout}\n{run.stderr}"
        return True, "R5O_ALL_TESTS_PASS + R5O_CATCH_PASS"


MUTATIONS = [
    ("M01_PPG_DROP_META_FLAG", "ppg",
     "if ((flags & PackageManager.GET_META_DATA) != 0) {",
     "if (true) {"),
    ("M02_PPG_ALIAS_META_BUNDLE", "ppg",
     "pgi.metaData = (meta == null || meta.isEmpty()) ? null : new android.os.Bundle(meta);",
     "pgi.metaData = (meta == null || meta.isEmpty()) ? null : meta;"),
    ("M03_PPG_WRONG_PACKAGE_NAME", "ppg",
     'pgi.packageName = "android";',
     'pgi.packageName = "";'),
    ("M04_PPG_FABRICATE_UNKNOWN_GROUP", "ppg",
     "ParsedPermissionGroup group = map.get(groupName);\n        if (group == null) return null;",
     "ParsedPermissionGroup group = map.get(groupName);\n        if (group == null) return new PermissionGroupInfo(0, 0, 0);"),
    ("M05_PERM_DROP_GROUP_LOOKUP", "perm",
     "PlatformPermissionGroups.permissionGroupInfo(groupName, flags);",
     "null;"),
    ("M06_PERM_DROP_LINKAGE_CATCH", "perm",
     "} catch (RuntimeException | LinkageError groupUnavailable) {\n                AdapterLog.w(TAG, \"getPermissionGroupInfo(\" + groupName",
     "} catch (RuntimeException groupUnavailable) {\n                AdapterLog.w(TAG, \"getPermissionGroupInfo(\" + groupName"),
    ("M07_PM_DROP_DELEGATION", "pm",
     "return PermissionManagerAdapter.getInstance().getPermissionGroupInfo(name, flags);",
     "return null;"),
    ("M08_IWC_DROP_ADD_ACCOUNT_SETTINGS", "iwc",
     '|| "android.settings.ADD_ACCOUNT_SETTINGS".equals(a)',
     '|| "android.settings.ADD_ACCOUNT_SETTINGS_DISABLED".equals(a)'),
    ("M09_IWC_DROP_SYNC_SETTINGS", "iwc",
     '|| "android.settings.SYNC_SETTINGS".equals(a)) {',
     '|| "android.settings.SYNC_SETTINGS_DISABLED".equals(a)) {'),
    ("M10_ATM_SKIP_MAIN_DEFER_DISPATCH", "atm",
     'return startViaOhForResultOrDeferMainBal("startActivity", intent, resultTo, resultWho, requestCode);',
     'return startViaOhForResult("startActivity", intent, resultTo, resultWho, requestCode);'),
    ("M11_ATM_DROP_OWN_PKG_CHECK_IN_DEFER", "atm",
     "&& isOwnPackageTarget(intent)) {\n            if (scheduleMainLooperOwnPkgBalRetry(",
     "&& intent != null) {\n            if (scheduleMainLooperOwnPkgBalRetry("),
    ("M12_ATM_DROP_2097177_CHECK_IN_DEFER", "atm",
     "&& PendingOhLaunchGate.lastStartRc() == OH_CHECK_PERMISSION_FAILED\n                && isOwnPackageTarget(intent)) {\n            if (scheduleMainLooperOwnPkgBalRetry(",
     "&& true\n                && isOwnPackageTarget(intent)) {\n            if (scheduleMainLooperOwnPkgBalRetry("),
    ("M13_ATM_DROP_GUARD_BEGIN", "atm",
     "PendingOhLaunchGate.begin(callerOhTokenAddr, true, null);",
     "null;"),
    ("M14_ATM_LEAK_GUARD_ON_EXHAUSTION", "atm",
     "if (!rescheduled) {\n                    PendingOhLaunchGate.complete(guard, -1);\n                }",
     "if (false) {\n                    PendingOhLaunchGate.complete(guard, -1);\n                }"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    srcs = {
        "ppg": (ROOT / PPG_REL).read_text(encoding="utf-8"),
        "perm": (ROOT / PERM_REL).read_text(encoding="utf-8"),
        "pm": (ROOT / PM_REL).read_text(encoding="utf-8"),
        "iwc": (ROOT / IWC_REL).read_text(encoding="utf-8"),
        "atm": (ROOT / ATM_REL).read_text(encoding="utf-8"),
    }
    javac, java = find_javac_java()
    ok, msg = run_suite(srcs["ppg"], srcs["perm"], srcs["pm"], srcs["iwc"], srcs["atm"], javac, java)
    if not ok:
        print(f"FAIL production r5o suite:\n{msg}", file=sys.stderr)
        return 1
    print(f"PASS production r5o suite: {msg}")

    if args.selftest_mutations:
        killed = 0
        for name, target, old, new in MUTATIONS:
            mut = dict(srcs)
            if old not in mut[target]:
                print(f"FAIL mutant anchor missing in {target}: {name}", file=sys.stderr)
                return 2
            mut[target] = mut[target].replace(old, new, 1)
            mok, mmsg = run_suite(mut["ppg"], mut["perm"], mut["pm"], mut["iwc"], mut["atm"], javac, java)
            if mok:
                print(f"FAIL SURVIVED MUTANT {name}: {mmsg}", file=sys.stderr)
                return 3
            killed += 1
            print(f"  KILLED {name}")
        print(f"PASS mutation selftest: {killed}/{len(MUTATIONS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
