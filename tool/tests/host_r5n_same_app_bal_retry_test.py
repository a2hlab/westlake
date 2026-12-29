#!/usr/bin/env python3
"""Host regression + mutation suite for Round r5n:

Same-package Activity start mid-transition OH_CHECK_PERMISSION_FAILED (2097177)
bounded retry & AOSP BAL mapping (ActivityTaskManagerAdapter + PendingOhLaunchGate
+ InProcessActivityStarter; motivated by #774 MacroDroid):

1. When a sibling trampoline Activity terminates and the parent Activity starts
   another Activity in the SAME package 2-60 ms before SceneBoard activates the
   parent session, OH AMS rejects StartAbility with 2097177 (ABMS13204).
2. `startViaOhForResult()` captures computed OH launch flags via non-consuming
   `InProcessActivityStarter.peekOhLaunchFlags(intent)`, clears/reads the per-thread
   raw OH return code via `PendingOhLaunchGate.clearLastStartRc()/lastStartRc()`,
   and for strictly same-package targets (`isOwnPackageTarget(intent)`) retries up
   to `SAME_PKG_BAL_MAX_RETRIES` (4) x `SAME_PKG_BAL_RETRY_MS` (40 ms) while
   re-attaching any `CrossProcessResultBridge` start request.
3. If `2097177` persists after all bounded retries for a strictly same-package
   start, returns `ActivityManager.START_ABORTED` (mirroring AOSP BAL) instead of
   a fatal `SecurityException`.
4. Strictly preserves `START_PERMISSION_DENIED` (zero retries, zero remapping) for:
   - cross-app explicit components (including spoofed `intent.setPackage(selfPkg)`),
   - unscoped implicit intents (`component == null, pkg == null`),
   - non-2097177 OH denials (`2097186`, `2097208`, `2097205`),
   - fail-closed `currentPackageName() == null` or `""`.

Extracts real production methods from PendingOhLaunchGate.java,
InProcessActivityStarter.java, and ActivityTaskManagerAdapter.java and runs them
under javac/java (plus `--selftest-mutations` killing 12 targeted mutants).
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
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"
GATE_REL = "src/framework/app-bridge/activity/java/PendingOhLaunchGate.java"
IPAS_REL = "src/framework/app-bridge/activity/java/InProcessActivityStarter.java"


def extract_method(src: str, signature: str) -> str:
    idx = src.find(signature)
    if idx < 0:
        raise AssertionError(f"missing method signature: {signature!r}")
    brace = src.find("{", idx)
    if brace < 0:
        raise AssertionError(f"missing opening brace for: {signature!r}")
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
    raise AssertionError(f"unbalanced braces for: {signature!r}")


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
    atm_src: str, gate_src: str, ipas_src: str, javac: str, java: str
) -> tuple[bool, str]:
    # Extract production slices
    gate_field_and_helpers = extract_slice(
        gate_src,
        "    private static final ThreadLocal<Integer> sLastStartRc = new ThreadLocal<>();",
        "    private static final class Caller {",
    )
    gate_complete = extract_method(gate_src, "    static synchronized void complete(Attempt attempt, int rc)")

    ipas_peek = extract_method(ipas_src, "    public static int peekOhLaunchFlags(Intent intent)")

    atm_consts = extract_slice(
        atm_src,
        "    static final int SAME_PKG_BAL_MAX_RETRIES =",
        "    static boolean isOwnPackageTarget(",
    )
    atm_own = extract_method(atm_src, "    static boolean isOwnPackageTarget(Intent intent)")
    atm_start_for_res = extract_method(
        atm_src, "    private int startViaOhForResult(final String what, final Intent intent,"
    ).replace("private int startViaOhForResult(", "public int startViaOhForResult(")
    atm_retry = extract_method(
        atm_src, "    private int retryOwnPackageBalTransition(final String what, final Intent intent,"
    )
    # Keep production sleepForBalRetry verified via source check while binding test sleep hook
    if "Thread.sleep(delayMs);" not in extract_method(
        atm_src, "    static void sleepForBalRetry(long delayMs) throws InterruptedException"
    ):
        return False, "sleepForBalRetry missing Thread.sleep(delayMs)"

    with tempfile.TemporaryDirectory(prefix="r5n_test_") as td:
        base = Path(td)
        for d in (
            "android/os",
            "android/app",
            "android/content",
            "adapter/core",
            "adapter/activity",
        ):
            (base / d).mkdir(parents=True, exist_ok=True)

        (base / "android/os/IBinder.java").write_text(
            "package android.os; public interface IBinder {}\n"
        )
        (base / "android/os/Binder.java").write_text(
            "package android.os; public class Binder implements IBinder {}\n"
        )
        (base / "android/os/SystemClock.java").write_text(
            "package android.os; public class SystemClock { public static long uptimeMillis() { return 1000L; } }\n"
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
            "public class Intent {\n"
            "    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;\n"
            "    private ComponentName comp;\n"
            "    private String pkg;\n"
            "    private int flags;\n"
            "    public Intent setComponent(ComponentName c) { comp = c; return this; }\n"
            "    public ComponentName getComponent() { return comp; }\n"
            "    public Intent setPackage(String p) { pkg = p; return this; }\n"
            "    public String getPackage() { return pkg; }\n"
            "    public Intent setFlags(int f) { flags = f; return this; }\n"
            "    public int getFlags() { return flags; }\n"
            "}\n"
        )
        (base / "android/app/ActivityManager.java").write_text(
            "package android.app;\n"
            "public class ActivityManager {\n"
            "    public static final int START_SUCCESS = 0;\n"
            "    public static final int START_INTENT_NOT_RESOLVED = -91;\n"
            "    public static final int START_CLASS_NOT_FOUND = -92;\n"
            "    public static final int START_PERMISSION_DENIED = -94;\n"
            "    public static final int START_CANCELED = -96;\n"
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
        (base / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core;\n"
            "public class AdapterLog {\n"
            "    public static void i(String t, String m) {}\n"
            "    public static void w(String t, String m) {}\n"
            "    public static void e(String t, String m) {}\n"
            "}\n"
        )
        (base / "adapter/core/OhTokenRegistry.java").write_text(
            "package adapter.core;\n"
            "import android.os.IBinder;\n"
            "public class OhTokenRegistry {\n"
            "    public static IBinder findByOhToken(long addr) { return null; }\n"
            "}\n"
        )
        (base / "adapter/activity/CrossProcessResultBridge.java").write_text(
            "package adapter.activity;\n"
            "import android.content.Intent;\n"
            "import android.os.IBinder;\n"
            "public class CrossProcessResultBridge {\n"
            "    public static int ATTACH_COUNT = 0;\n"
            "    public static void attachStartRequest(Intent i, IBinder to, String who, int req) {\n"
            "        ATTACH_COUNT++;\n"
            "    }\n"
            "}\n"
        )
        (base / "adapter/activity/PendingOhLaunchGate.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.OhTokenRegistry;\n"
            "import android.os.IBinder;\n"
            "import android.os.SystemClock;\n"
            "import java.util.*;\n"
            "import java.util.concurrent.atomic.AtomicBoolean;\n"
            "public final class PendingOhLaunchGate {\n"
            "    private static final Map<IBinder, Caller> CALLERS = new WeakHashMap<>();\n"
            + gate_field_and_helpers + "\n"
            "    private static final class Caller {\n"
            "        long address;\n"
            "        final ArrayList<Attempt> attempts = new ArrayList<>();\n"
            "        final AtomicBoolean claimed = new AtomicBoolean();\n"
            "    }\n"
            "    public static final class Attempt {\n"
            "        Caller caller;\n"
            "        boolean replied;\n"
            "        long started;\n"
            "    }\n"
            "    private static void releaseIfReady(IBinder t, Caller c) {}\n"
            + gate_complete + "\n"
            "}\n"
        )
        (base / "adapter/activity/InProcessActivityStarter.java").write_text(
            "package adapter.activity;\n"
            "import android.content.Intent;\n"
            "public final class InProcessActivityStarter {\n"
            "    public static final class OhHandOff {\n"
            "        public final int launchFlags;\n"
            "        public OhHandOff(int f) { this.launchFlags = f; }\n"
            "    }\n"
            "    private static final ThreadLocal<Object[]> sOhHandOff = new ThreadLocal<>();\n"
            "    public static void setHandOffForTest(Intent intent, int flags) {\n"
            "        sOhHandOff.set(new Object[] { intent, new OhHandOff(flags) });\n"
            "    }\n"
            "    public static OhHandOff takeOhHandOff(Intent intent) {\n"
            "        Object[] e = sOhHandOff.get();\n"
            "        sOhHandOff.remove();\n"
            "        if (intent == null || e == null || e[0] != intent) return null;\n"
            "        return (OhHandOff) e[1];\n"
            "    }\n"
            + ipas_peek + "\n"
            "}\n"
        )
        (base / "adapter/activity/AtmR5nProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.app.ActivityManager;\n"
            "import android.content.ComponentName;\n"
            "import android.content.Intent;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public class AtmR5nProd {\n"
            "    private static final String TAG = \"AtmR5n\";\n"
            "    public static final int OH_CHECK_PERMISSION_FAILED = 2097177;\n"
            "    public static final int OH_RESOLVE_CALL_NO_PERMISSIONS = 2097186;\n"
            "    public static final int OH_ERR_INVALID_CALLER = 2097205;\n"
            "    public static final int OH_ERR_STATIC_CFG_PERMISSION = 2097208;\n"
            "    public static final List<Integer> SCRIPTED_OH_RCS = new ArrayList<>();\n"
            "    public static final List<Integer> SCRIPTED_ANDROID_RCS = new ArrayList<>();\n"
            "    public static final List<Integer> SEEN_LAUNCH_FLAGS = new ArrayList<>();\n"
            "    public static final List<Long> SLEEPS = new ArrayList<>();\n"
            "    public static boolean INTERRUPT_ON_SLEEP = false;\n"
            "    public static int CALL_COUNT = 0;\n"
            "    public static boolean SKIP_COMPLETE_RECORD = false;\n"
            "    public static void reset() {\n"
            "        SCRIPTED_OH_RCS.clear();\n"
            "        SCRIPTED_ANDROID_RCS.clear();\n"
            "        SEEN_LAUNCH_FLAGS.clear();\n"
            "        SLEEPS.clear();\n"
            "        INTERRUPT_ON_SLEEP = false;\n"
            "        CALL_COUNT = 0;\n"
            "        SKIP_COMPLETE_RECORD = false;\n"
            "        CrossProcessResultBridge.ATTACH_COUNT = 0;\n"
            "    }\n"
            "    static void sleepForBalRetry(long delayMs) throws InterruptedException {\n"
            "        SLEEPS.add(delayMs);\n"
            "        if (INTERRUPT_ON_SLEEP) throw new InterruptedException(\"test interrupt\");\n"
            "    }\n"
            "    private int startViaOh(String what, Intent intent, IBinder resultTo) {\n"
            "        InProcessActivityStarter.OhHandOff h = InProcessActivityStarter.takeOhHandOff(intent);\n"
            "        int flags = h != null ? h.launchFlags : (intent != null ? intent.getFlags() : 0);\n"
            "        return bridgeStartAbility(intent, resultTo, flags);\n"
            "    }\n"
            "    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags) {\n"
            "        int idx = CALL_COUNT++;\n"
            "        SEEN_LAUNCH_FLAGS.add(launchFlags);\n"
            "        int ohRc = idx < SCRIPTED_OH_RCS.size() ? SCRIPTED_OH_RCS.get(idx) : 0;\n"
            "        if (!SKIP_COMPLETE_RECORD) {\n"
            "            PendingOhLaunchGate.complete(null, ohRc);\n"
            "        }\n"
            "        if (idx < SCRIPTED_ANDROID_RCS.size()) return SCRIPTED_ANDROID_RCS.get(idx);\n"
            "        if (ohRc == 0) return ActivityManager.START_SUCCESS;\n"
            "        return ActivityManager.START_PERMISSION_DENIED;\n"
            "    }\n"
            + atm_consts + "\n"
            + atm_own + "\n"
            + atm_start_for_res + "\n"
            + atm_retry + "\n"
            "}\n"
        )

        (base / "adapter/activity/R5nTest.java").write_text(
            "package adapter.activity;\n"
            "import android.app.*;\n"
            "import android.content.*;\n"
            "import android.os.*;\n"
            "public class R5nTest {\n"
            "    static void check(boolean cond, String msg) {\n"
            "        if (!cond) throw new AssertionError(\"FAIL: \" + msg);\n"
            "    }\n"
            "    public static void main(String[] args) {\n"
            "        AtmR5nProd atm = new AtmR5nProd();\n"
            "        IBinder tok = new Binder();\n"
            "        ActivityThread.CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "\n"
            "        // 1. Own-pkg explicit (#774 MacroDroid): 2097177 x2 then 0 -> START_SUCCESS,\n"
            "        //    preserving handOff launchFlags (NEW_TASK) and re-attaching result request.\n"
            "        AtmR5nProd.reset();\n"
            "        Intent ownExplicit = new Intent().setComponent(\n"
            "            new ComponentName(\"com.arlosoft.macrodroid\", \"com.arlosoft.macrodroid.homescreen.NewHomeScreenActivity\"));\n"
            "        InProcessActivityStarter.setHandOffForTest(ownExplicit, Intent.FLAG_ACTIVITY_NEW_TASK);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(0);\n"
            "        int rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, \"who\", 7);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"retry #2 must succeed, got \" + rc);\n"
            "        check(AtmR5nProd.CALL_COUNT == 3, \"expected 3 calls, got \" + AtmR5nProd.CALL_COUNT);\n"
            "        check(AtmR5nProd.SLEEPS.size() == 2 && AtmR5nProd.SLEEPS.get(0) == 40L && AtmR5nProd.SLEEPS.get(1) == 40L,\n"
            "            \"expected 2 x 40ms sleeps, got \" + AtmR5nProd.SLEEPS);\n"
            "        check(AtmR5nProd.SEEN_LAUNCH_FLAGS.size() == 3\n"
            "            && AtmR5nProd.SEEN_LAUNCH_FLAGS.get(0) == Intent.FLAG_ACTIVITY_NEW_TASK\n"
            "            && AtmR5nProd.SEEN_LAUNCH_FLAGS.get(1) == Intent.FLAG_ACTIVITY_NEW_TASK\n"
            "            && AtmR5nProd.SEEN_LAUNCH_FLAGS.get(2) == Intent.FLAG_ACTIVITY_NEW_TASK,\n"
            "            \"handOff launchFlags must survive retries: \" + AtmR5nProd.SEEN_LAUNCH_FLAGS);\n"
            "        check(CrossProcessResultBridge.ATTACH_COUNT == 3,\n"
            "            \"result request must be re-attached on retries, got \" + CrossProcessResultBridge.ATTACH_COUNT);\n"
            "\n"
            "        // 2. Own-pkg explicit: persistent 2097177 across 1 + 4 retries -> START_ABORTED (AOSP BAL)\n"
            "        AtmR5nProd.reset();\n"
            "        for (int i = 0; i < 6; i++) AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_ABORTED, \"exhausted own-pkg 2097177 -> START_ABORTED, got \" + rc);\n"
            "        check(AtmR5nProd.CALL_COUNT == 1 + AtmR5nProd.SAME_PKG_BAL_MAX_RETRIES,\n"
            "            \"expected 5 calls, got \" + AtmR5nProd.CALL_COUNT);\n"
            "        check(AtmR5nProd.SLEEPS.size() == AtmR5nProd.SAME_PKG_BAL_MAX_RETRIES,\n"
            "            \"expected 4 sleeps, got \" + AtmR5nProd.SLEEPS.size());\n"
            "        check(CrossProcessResultBridge.ATTACH_COUNT == 0, \"no result request when requestCode < 0\");\n"
            "\n"
            "        // 3. Own-pkg package-scoped implicit intent (cn==null, pkg==selfPkg): retries & succeeds\n"
            "        AtmR5nProd.reset();\n"
            "        Intent ownPkgImplicit = new Intent().setPackage(\"com.arlosoft.macrodroid\");\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(0);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownPkgImplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"own-pkg implicit retry must succeed, got \" + rc);\n"
            "        check(AtmR5nProd.CALL_COUNT == 2, \"expected 2 calls for own-pkg implicit\");\n"
            "\n"
            "        // 4. Cross-app explicit component hitting 2097177 -> ZERO retries, strict START_PERMISSION_DENIED\n"
            "        AtmR5nProd.reset();\n"
            "        Intent foreignExplicit = new Intent().setComponent(\n"
            "            new ComponentName(\"com.other.app\", \"com.other.app.SecretActivity\"));\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", foreignExplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED, \"foreign explicit must stay DENIED, got \" + rc);\n"
            "        check(AtmR5nProd.CALL_COUNT == 1 && AtmR5nProd.SLEEPS.isEmpty(), \"zero retries on foreign explicit\");\n"
            "\n"
            "        // 5. Spoofed intent (foreign component + pkg=selfPkg) -> ZERO retries, strict DENIED\n"
            "        AtmR5nProd.reset();\n"
            "        Intent spoofed = new Intent()\n"
            "            .setComponent(new ComponentName(\"com.other.app\", \"com.other.app.SecretActivity\"))\n"
            "            .setPackage(\"com.arlosoft.macrodroid\");\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", spoofed, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED, \"spoofed foreign component must stay DENIED\");\n"
            "        check(AtmR5nProd.CALL_COUNT == 1, \"zero retries on spoofed component\");\n"
            "\n"
            "        // 6. Unscoped implicit intent (cn==null, pkg==null) -> ZERO retries, strict DENIED\n"
            "        AtmR5nProd.reset();\n"
            "        Intent unscoped = new Intent();\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", unscoped, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED, \"unscoped implicit must stay DENIED\");\n"
            "        check(AtmR5nProd.CALL_COUNT == 1, \"zero retries on unscoped implicit\");\n"
            "\n"
            "        // 7. Own-pkg explicit hitting NON-2097177 OH denials -> ZERO retries, strict DENIED\n"
            "        for (int denyRc : new int[] { 2097186, 2097208, 2097205 }) {\n"
            "            AtmR5nProd.reset();\n"
            "            AtmR5nProd.SCRIPTED_OH_RCS.add(denyRc);\n"
            "            rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "            check(rc == ActivityManager.START_PERMISSION_DENIED, \"non-2097177 \" + denyRc + \" must stay DENIED\");\n"
            "            check(AtmR5nProd.CALL_COUNT == 1, \"zero retries on non-2097177 \" + denyRc);\n"
            "        }\n"
            "\n"
            "        // 8. Stale ThreadLocal 2097177 does NOT leak across calls when next call skips OH start\n"
            "        AtmR5nProd.reset();\n"
            "        PendingOhLaunchGate.complete(null, 2097177);\n"
            "        AtmR5nProd.SKIP_COMPLETE_RECORD = true;\n"
            "        AtmR5nProd.SCRIPTED_ANDROID_RCS.add(ActivityManager.START_PERMISSION_DENIED);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED, \"stale 2097177 must be cleared before start\");\n"
            "        check(AtmR5nProd.CALL_COUNT == 1, \"stale 2097177 must not trigger retries\");\n"
            "\n"
            "        // 9. Own-pkg hits 2097177 on attempt 0, then non-2097177 (2097186) on retry #1 -> stops & returns DENIED\n"
            "        AtmR5nProd.reset();\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097186);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED,\n"
            "            \"retry turning into 2097186 must return DENIED, got \" + rc);\n"
            "        check(AtmR5nProd.CALL_COUNT == 2, \"must stop immediately on non-2097177 retry error\");\n"
            "\n"
            "        // 10. Own-pkg hits 2097177 on attempt 0, then START_CLASS_NOT_FOUND on retry #1 -> returns CLASS_NOT_FOUND\n"
            "        AtmR5nProd.reset();\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097152);\n"
            "        AtmR5nProd.SCRIPTED_ANDROID_RCS.add(ActivityManager.START_PERMISSION_DENIED);\n"
            "        AtmR5nProd.SCRIPTED_ANDROID_RCS.add(ActivityManager.START_CLASS_NOT_FOUND);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "        check(rc == ActivityManager.START_CLASS_NOT_FOUND, \"must preserve CLASS_NOT_FOUND\");\n"
            "        check(AtmR5nProd.CALL_COUNT == 2, \"must stop on CLASS_NOT_FOUND\");\n"
            "\n"
            "        // 11. Fail-closed when currentPackageName is null or empty\n"
            "        for (String badPkg : new String[] { null, \"\" }) {\n"
            "            AtmR5nProd.reset();\n"
            "            ActivityThread.CURRENT_PKG = badPkg;\n"
            "            AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "            rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "            check(rc == ActivityManager.START_PERMISSION_DENIED, \"null/empty selfPkg must fail closed\");\n"
            "            check(AtmR5nProd.CALL_COUNT == 1, \"zero retries when selfPkg null/empty\");\n"
            "        }\n"
            "        ActivityThread.CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "\n"
            "        // 12. Interrupted retry thread preserves interrupt status & breaks cleanly\n"
            "        AtmR5nProd.reset();\n"
            "        AtmR5nProd.INTERRUPT_ON_SLEEP = true;\n"
            "        AtmR5nProd.SCRIPTED_OH_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResult(\"startActivity\", ownExplicit, tok, null, -1);\n"
            "        check(Thread.interrupted(), \"interrupt flag must be restored\");\n"
            "        check(rc == ActivityManager.START_ABORTED, \"interrupted own-pkg 2097177 -> START_ABORTED\");\n"
            "        check(AtmR5nProd.CALL_COUNT == 1, \"interrupted retry must not issue extra StartAbility\");\n"
            "\n"
            "        System.out.println(\"R5N_ALL_12_SCENARIOS_PASS\");\n"
            "    }\n"
            "}\n"
        )

        java_files = sorted(str(p) for p in base.rglob("*.java"))
        comp = subprocess.run([javac, *java_files], capture_output=True, text=True)
        if comp.returncode != 0:
            return False, f"javac failed:\n{comp.stderr}"
        run = subprocess.run([java, "-cp", str(base), "adapter.activity.R5nTest"], capture_output=True, text=True)
        if run.returncode != 0 or "R5N_ALL_12_SCENARIOS_PASS" not in run.stdout:
            return False, f"java failed (rc={run.returncode}):\n{run.stdout}\n{run.stderr}"
        return True, run.stdout.strip()


MUTATIONS = [
    (
        "M01_DROP_RECORD_LAST_START_RC",
        "gate",
        "sLastStartRc.set(rc);",
        "// sLastStartRc.set(rc);",
    ),
    (
        "M02_DROP_CLEAR_LAST_START_RC",
        "atm",
        "PendingOhLaunchGate.clearLastStartRc();\n        int rc = startViaOh(",
        "// cleared omitted\n        int rc = startViaOh(",
    ),
    (
        "M03_ALLOW_FOREIGN_COMPONENT",
        "atm",
        "if (cn != null) {\n            return selfPkg.equals(cn.getPackageName());\n        }",
        "if (cn != null && intent.getPackage() == null) {\n            return selfPkg.equals(cn.getPackageName());\n        }",
    ),
    (
        "M04_SKIP_OWN_PKG_CHECK",
        "atm",
        "&& isOwnPackageTarget(intent)) {",
        "&& intent != null) {",
    ),
    (
        "M05_SKIP_2097177_CHECK",
        "atm",
        "&& PendingOhLaunchGate.lastStartRc() == OH_CHECK_PERMISSION_FAILED",
        "&& true",
    ),
    (
        "M06_ZERO_RETRIES",
        "atm",
        "static final int SAME_PKG_BAL_MAX_RETRIES = 4;",
        "static final int SAME_PKG_BAL_MAX_RETRIES = 0;",
    ),
    (
        "M07_DROP_PEEK_HANDOFF_FLAGS",
        "atm",
        "final int retryLaunchFlags = InProcessActivityStarter.peekOhLaunchFlags(intent);",
        "final int retryLaunchFlags = intent != null ? intent.getFlags() : 0;",
    ),
    (
        "M08_DROP_REATTACH_RESULT_ON_RETRY",
        "atm",
        "if (requestCode >= 0 && resultTo != null && intent != null) {\n                CrossProcessResultBridge.attachStartRequest(intent, resultTo, resultWho, requestCode);\n            }\n            PendingOhLaunchGate.clearLastStartRc();",
        "PendingOhLaunchGate.clearLastStartRc();",
    ),
    (
        "M09_RETURN_DENIED_AFTER_EXHAUSTION",
        "atm",
        "return ActivityManager.START_ABORTED;",
        "return ActivityManager.START_PERMISSION_DENIED;",
    ),
    (
        "M10_MASK_NON_2097177_ON_RETRY",
        "atm",
        "|| PendingOhLaunchGate.lastStartRc() != OH_CHECK_PERMISSION_FAILED) {",
        ") {",
    ),
    (
        "M11_DROP_INTERRUPT_RESTORE",
        "atm",
        "Thread.currentThread().interrupt();",
        "// interrupt dropped",
    ),
    (
        "M12_DROP_PEEK_IDENTITY_CHECK",
        "ipas",
        "if (intent != null && e != null && e[0] == intent) {",
        "if (false && intent != null && e != null && e[0] == intent) {",
    ),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    atm_src = (ROOT / ATM_REL).read_text(encoding="utf-8")
    gate_src = (ROOT / GATE_REL).read_text(encoding="utf-8")
    ipas_src = (ROOT / IPAS_REL).read_text(encoding="utf-8")
    javac, java = find_javac_java()

    ok, msg = run_suite(atm_src, gate_src, ipas_src, javac, java)
    if not ok:
        print(f"FAIL production r5n suite:\n{msg}", file=sys.stderr)
        return 1
    print(f"PASS production r5n suite: {msg}")

    if args.selftest_mutations:
        killed = 0
        for name, target, old, new in MUTATIONS:
            a, g, p = atm_src, gate_src, ipas_src
            if target == "atm":
                if old not in a:
                    print(f"FAIL mutant anchor missing in ATM: {name}", file=sys.stderr)
                    return 2
                a = a.replace(old, new, 1)
            elif target == "gate":
                if old not in g:
                    print(f"FAIL mutant anchor missing in GATE: {name}", file=sys.stderr)
                    return 2
                g = g.replace(old, new, 1)
            elif target == "ipas":
                if old not in p:
                    print(f"FAIL mutant anchor missing in IPAS: {name}", file=sys.stderr)
                    return 2
                p = p.replace(old, new, 1)
            mok, mmsg = run_suite(a, g, p, javac, java)
            if mok:
                print(f"FAIL SURVIVED MUTANT {name}: {mmsg}", file=sys.stderr)
                return 3
            killed += 1
            print(f"  KILLED {name}")
        print(f"PASS mutation selftest: {killed}/{len(MUTATIONS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
