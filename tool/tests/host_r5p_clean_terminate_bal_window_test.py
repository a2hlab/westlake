#!/usr/bin/env python3
"""Host behavioral + mutation suite for Round r5p (Route B):

1. Clean AOSP 17 Process Termination (`AppSchedulerAdapter::ScheduleTerminateApplication`
   C++ JNI + `AppSchedulerBridge.onScheduleTerminateApplication` Java):
   - Fixes `#443 HKeMobility`, `#259 Holy Quran`, `#588 VICQ`: AOSP 17's main Looper is
     created with `quitAllowed=false`, so invoking `IApplicationThread.scheduleExit()`
     unconditionally crashes with `IllegalStateException("Main thread not allowed to quit.")`.
   - Both `isLastProcess=false` and `isLastProcess=true` must stop D2/subprocesses FIRST
     and then invoke `scheduleSuicide` (never `scheduleExit`).
   - Preserves `host_d2_listener_collision_test.py` (`D2LC6_NO_STOP`) and `host_r5m`
     (`SameAppSubProcessManager.terminateAllChildren()`) anchors.

2. Progressive Main-Looper Deferred Own-Package BAL Retry + Live Caller Fallback
   (`ActivityTaskManagerAdapter` + `PendingOhLaunchGate`):
   - Fixes `#774 MacroDroid` (`InvisibleActivity` detaches ~1.6s after `IntroActivity`
     calls `startActivity(NewHomeScreenActivity)`):
     * Keeps `SAME_PKG_BAL_MAIN_MAX_RETRIES = 8` and retry #1 delay `40ms` (full backward
       compatibility with `host_r5o`), while progressive backoff `{40, 80, 120, 200, 250,
       350, 450, 500}` extends the non-blocking window to `1990ms` (~2.0s).
     * `PendingOhLaunchGate.SAME_APP_TIMEOUT_MS` (2100ms) and `START_WINDOW_MS` (2200ms)
       exceed the 1990ms progressive retry budget so the caller session is not closed early.
     * `resolveLiveRetryCallerToken(resultTo)` falls back to a live non-destroyed
       `LifecycleAdapter.getForegroundToken()` when `resultTo` was already destroyed, while
       keeping live `resultTo` intact and never returning a destroyed foreground token.
     * Cross-app / non-2097177 denials remain strictly `START_PERMISSION_DENIED` (0 retries).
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
CPP_REL = "src/framework/app-bridge/activity/jni/app_scheduler_adapter.cpp"
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"
GATE_REL = "src/framework/app-bridge/activity/java/PendingOhLaunchGate.java"


def extract_method(src: str, signature: str) -> str:
    idx = src.find(signature)
    if idx < 0:
        raise ValueError(f"signature not found: {signature!r}")
    brace = src.find("{", idx)
    if brace < 0:
        raise ValueError(f"opening brace not found for {signature!r}")
    depth = 0
    for pos in range(brace, len(src)):
        ch = src[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[idx : pos + 1]
    raise ValueError(f"unclosed brace for {signature!r}")


def extract_slice(src: str, start_anchor: str, end_anchor: str) -> str:
    s = src.find(start_anchor)
    if s < 0:
        raise ValueError(f"start anchor not found: {start_anchor!r}")
    e = src.find(end_anchor, s)
    if e < 0:
        raise ValueError(f"end anchor not found: {end_anchor!r}")
    return src[s:e]


def find_jdk() -> tuple[str, str, Path]:
    javac = shutil.which("javac")
    java = shutil.which("java")
    if javac and java:
        return javac, java, Path(javac).resolve().parent
    for cand in (
        "/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin",
        "/build/aosp17/prebuilts/jdk/jdk17/linux-x86/bin",
        "/usr/lib/jvm/java-21-openjdk-amd64/bin",
        "/usr/lib/jvm/java-17-openjdk-amd64/bin",
    ):
        jc = Path(cand) / "javac"
        jv = Path(cand) / "java"
        if jc.is_file() and jv.is_file():
            return str(jc), str(jv), Path(cand)
    raise RuntimeError("javac/java not found")


def find_cxx() -> str:
    for cand in ("/usr/bin/g++", "/usr/bin/clang++", "g++", "clang++"):
        p = cand if cand.startswith("/") and Path(cand).is_file() else shutil.which(cand)
        if p:
            return p
    raise RuntimeError("C++ compiler (g++/clang++) not found")


def find_jni_includes(jdk_bin: Path) -> list[str]:
    inc = jdk_bin.parent / "include"
    if not (inc / "jni.h").is_file():
        raise RuntimeError(f"jni.h not found under {inc}")
    flags = [f"-I{inc}"]
    for sub in ("linux", "darwin"):
        if (inc / sub).is_dir():
            flags.append(f"-I{inc / sub}")
    return flags


def run_cpp_terminate_test(cpp_src: str, javac: str, java: str, jdk_bin: Path, cxx: str) -> tuple[bool, str]:
    # Verify D2LC6 anchor is preserved byte-for-byte
    if "ScheduleTerminateApplication(bool isLastProcess)\n{\n    stopD2Listener();" not in cpp_src:
        return False, "C++ ScheduleTerminateApplication missing D2LC6 stopD2Listener() first-line anchor"
    bodies = "\n".join(
        extract_method(cpp_src, "void AppSchedulerAdapter::" + fn + "(")
        for fn in ("stopD2Listener", "ScheduleTerminateApplication", "ScheduleProcessSecurityExit")
    )
    wrapper = f"""
#include <jni.h>
#include <cstdarg>
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
class AppSchedulerAdapter {{
public:
    JavaVM* jvm_;
    JNIEnv* env_;
    explicit AppSchedulerAdapter(JNIEnv* e) : env_(e) {{ e->GetJavaVM(&jvm_); }}
    bool getJNIEnv(JNIEnv** e) {{ *e = env_; return false; }}
    void stopD2Listener();
    void ScheduleTerminateApplication(bool);
    void ScheduleProcessSecurityExit();
    void callJavaMethod(const char* name, const char*, ...) {{
        jclass c = env_->FindClass("adapter/activity/R5pCppDriver");
        jmethodID m = env_->GetStaticMethodID(c, "recordCall", "(Ljava/lang/String;)V");
        jstring s = env_->NewStringUTF(name);
        env_->CallStaticVoidMethod(c, m, s);
        env_->DeleteLocalRef(s);
        env_->DeleteLocalRef(c);
    }}
}};
static jclass adapter_bridge_load_class(JNIEnv* e, const char* name) {{
    return e->FindClass(name);
}}
{bodies}
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_R5pCppDriver_nativeTerminate(JNIEnv* e, jclass, jboolean last) {{
    AppSchedulerAdapter a(e);
    a.ScheduleTerminateApplication(last != JNI_FALSE);
}}
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_R5pCppDriver_nativeSecurityExit(JNIEnv* e, jclass) {{
    AppSchedulerAdapter a(e);
    a.ScheduleProcessSecurityExit();
}}
"""
    with tempfile.TemporaryDirectory(prefix="r5p_cpp_") as td:
        work = Path(td)
        src = work / "src"
        cls = work / "cls"
        cls.mkdir()
        (src / "adapter/activity").mkdir(parents=True)
        (src / "adapter/activity/D2RemoteServiceBindings.java").write_text(
            "package adapter.activity;\n"
            "public final class D2RemoteServiceBindings {\n"
            "    public static void stop() { R5pCppDriver.EVENTS.add(\"stopD2\"); }\n"
            "}\n"
        )
        (src / "adapter/activity/SameAppSubProcessManager.java").write_text(
            "package adapter.activity;\n"
            "public final class SameAppSubProcessManager {\n"
            "    public static void terminateAllChildren() { R5pCppDriver.EVENTS.add(\"stopSubProc\"); }\n"
            "}\n"
        )
        (src / "adapter/activity/R5pCppDriver.java").write_text(
            "package adapter.activity;\n"
            "import java.util.*;\n"
            "public final class R5pCppDriver {\n"
            "    public static final List<String> EVENTS = new ArrayList<>();\n"
            "    public static void recordCall(String name) { EVENTS.add(\"call:\" + name); }\n"
            "    private static native void nativeTerminate(boolean isLast);\n"
            "    private static native void nativeSecurityExit();\n"
            "    private static void check(boolean cond, String msg) {\n"
            "        if (!cond) throw new AssertionError(msg);\n"
            "    }\n"
            "    public static void main(String[] args) {\n"
            "        System.load(args[0]);\n"
            "        EVENTS.clear();\n"
            "        nativeTerminate(false);\n"
            "        check(EVENTS.equals(List.of(\"stopD2\", \"stopSubProc\", \"call:scheduleSuicide\")),\n"
            "            \"isLastProcess=false must stopD2, stopSubProc, scheduleSuicide; got \" + EVENTS);\n"
            "        EVENTS.clear();\n"
            "        nativeTerminate(true);\n"
            "        check(EVENTS.equals(List.of(\"stopD2\", \"stopSubProc\", \"call:scheduleSuicide\")),\n"
            "            \"isLastProcess=true must stopD2, stopSubProc, scheduleSuicide; got \" + EVENTS);\n"
            "        EVENTS.clear();\n"
            "        nativeSecurityExit();\n"
            "        check(EVENTS.equals(List.of(\"stopD2\", \"stopSubProc\", \"call:scheduleSuicide\")),\n"
            "            \"securityExit must stopD2, stopSubProc, scheduleSuicide; got \" + EVENTS);\n"
            "        System.out.println(\"R5P_CPP_OK\");\n"
            "    }\n"
            "}\n"
        )
        cpp_file = work / "r5p_driver.cpp"
        cpp_file.write_text(wrapper)
        so_file = work / "libr5p_driver.so"
        c_res = subprocess.run(
            [cxx, "-shared", "-fPIC", "-std=c++17", *find_jni_includes(jdk_bin), str(cpp_file), "-o", str(so_file)],
            capture_output=True, text=True,
        )
        if c_res.returncode != 0:
            return False, f"C++ compile failed:\n{c_res.stderr}"
        j_files = sorted(str(p) for p in src.rglob("*.java"))
        jc_res = subprocess.run([javac, "-d", str(cls), *j_files], capture_output=True, text=True)
        if jc_res.returncode != 0:
            return False, f"Java compile failed:\n{jc_res.stderr}"
        r = subprocess.run(
            [java, "-cp", str(cls), "adapter.activity.R5pCppDriver", str(so_file)],
            capture_output=True, text=True,
        )
        if r.returncode != 0 or "R5P_CPP_OK" not in r.stdout:
            return False, f"C++ driver failed rc={r.returncode}:\n{r.stdout}\n{r.stderr}"
    return True, "R5P_CPP_OK"


def run_java_suite(asb_src: str, atm_src: str, gate_src: str, javac: str, java: str) -> tuple[bool, str]:
    asb_term = extract_method(asb_src, "    public void onScheduleTerminateApplication(boolean isLastProcess)")
    asb_sec = extract_method(asb_src, "    public void onScheduleProcessSecurityExit()")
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
    gate_consts = extract_slice(
        gate_src,
        "    private static final long START_WINDOW_MS =",
        "    private static final long CROSS_APP_TIMEOUT_MS =",
    )
    gate_consts_pub = gate_consts.replace("private static final long", "public static final long")

    with tempfile.TemporaryDirectory(prefix="r5p_java_") as td:
        base = Path(td) / "src"
        out = Path(td) / "classes"
        out.mkdir()
        for rel in ("android/app", "android/content", "android/os", "adapter/core", "adapter/activity"):
            (base / rel).mkdir(parents=True)

        (base / "android/os/IBinder.java").write_text("package android.os; public interface IBinder {}\n")
        (base / "android/os/Binder.java").write_text("package android.os; public class Binder implements IBinder {}\n")
        (base / "android/content/ComponentName.java").write_text(
            "package android.content;\n"
            "public final class ComponentName {\n"
            "    private final String pkg, cls;\n"
            "    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }\n"
            "    public String getPackageName() { return pkg; }\n"
            "    public String getClassName() { return cls; }\n"
            "}\n"
        )
        (base / "android/content/Intent.java").write_text(
            "package android.content;\n"
            "public class Intent {\n"
            "    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;\n"
            "    private String pkg; private ComponentName cmp; private int flags;\n"
            "    public Intent() {}\n"
            "    public Intent(Intent o) { this.pkg = o.pkg; this.cmp = o.cmp; this.flags = o.flags; }\n"
            "    public Intent setPackage(String p) { this.pkg = p; return this; }\n"
            "    public String getPackage() { return pkg; }\n"
            "    public Intent setComponent(ComponentName c) { this.cmp = c; return this; }\n"
            "    public ComponentName getComponent() { return cmp; }\n"
            "    public Intent setFlags(int f) { this.flags = f; return this; }\n"
            "    public int getFlags() { return flags; }\n"
            "}\n"
        )
        (base / "android/app/ActivityManager.java").write_text(
            "package android.app;\n"
            "public final class ActivityManager {\n"
            "    public static final int START_SUCCESS = 0;\n"
            "    public static final int START_PERMISSION_DENIED = -94;\n"
            "    public static final int START_ABORTED = 102;\n"
            "}\n"
        )
        (base / "android/app/ActivityThread.java").write_text(
            "package android.app;\n"
            "public final class ActivityThread {\n"
            "    public static String CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "    public static String currentPackageName() { return CURRENT_PKG; }\n"
            "}\n"
        )
        (base / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core;\n"
            "public final class AdapterLog {\n"
            "    public static void i(String t, String m) {}\n"
            "    public static void w(String t, String m) {}\n"
            "    public static void e(String t, String m, Throwable e) {}\n"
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
        (base / "adapter/activity/SameAppSubProcessManager.java").write_text(
            "package adapter.activity;\n"
            "import java.util.*;\n"
            "public final class SameAppSubProcessManager {\n"
            "    public static final List<String> LOG = new ArrayList<>();\n"
            "    public static void terminateAllChildren() { LOG.add(\"terminateAllChildren\"); }\n"
            "}\n"
        )
        (base / "adapter/activity/AsbR5pProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import java.util.*;\n"
            "public final class AsbR5pProd {\n"
            "    private static final String TAG = \"AsbR5pProd\";\n"
            "    public static final List<String> EVENTS = SameAppSubProcessManager.LOG;\n"
            "    private static void logBridged(String a, String b) {}\n"
            "    private void invokeApplicationThread(String method, Class<?>[] types, Object[] args) {\n"
            "        EVENTS.add(\"appThread:\" + method);\n"
            "    }\n"
            + asb_term + "\n"
            + asb_sec + "\n"
            "}\n"
        )
        (base / "adapter/activity/PendingOhLaunchGate.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public final class PendingOhLaunchGate {\n"
            + gate_consts_pub + "\n"
            "    public static final class Attempt {\n"
            "        public final long addr; public final boolean sameApp; public final String id;\n"
            "        public Attempt(long a, boolean s, String i) { addr = a; sameApp = s; id = i; }\n"
            "    }\n"
            "    public static int LAST_RC = 0;\n"
            "    public static int EXTEND_CALLS = 0;\n"
            "    public static final Set<IBinder> DESTROYED = new HashSet<>();\n"
            "    public static final List<Attempt> ACTIVE = new ArrayList<>();\n"
            "    public static void reset() { LAST_RC = 0; EXTEND_CALLS = 0; DESTROYED.clear(); ACTIVE.clear(); }\n"
            "    public static void clearLastStartRc() { LAST_RC = 0; }\n"
            "    public static int lastStartRc() { return LAST_RC; }\n"
            "    public static boolean isDestroyed(IBinder tok) { return tok != null && DESTROYED.contains(tok); }\n"
            "    public static void extendDeferredBalGuard(Attempt a) { if (a != null) EXTEND_CALLS++; }\n"
            "    public static Attempt begin(long addr, boolean sameApp, String id) {\n"
            "        if (addr == 0L) return null;\n"
            "        Attempt a = new Attempt(addr, sameApp, id);\n"
            "        ACTIVE.add(a); return a;\n"
            "    }\n"
            "    public static void complete(Attempt a, int rc) { LAST_RC = rc; if (a != null) ACTIVE.remove(a); }\n"
            "}\n"
        )
        (base / "adapter/activity/InProcessActivityStarter.java").write_text(
            "package adapter.activity;\n"
            "import android.content.Intent;\n"
            "public final class InProcessActivityStarter {\n"
            "    public static int peekOhLaunchFlags(Intent i) { return i != null ? i.getFlags() : 0; }\n"
            "}\n"
        )
        (base / "adapter/activity/LifecycleAdapter.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "public final class LifecycleAdapter {\n"
            "    public static IBinder FG = null;\n"
            "    public static IBinder getForegroundToken() { return FG; }\n"
            "}\n"
        )
        (base / "adapter/activity/AtmR5pProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.app.ActivityManager;\n"
            "import android.app.ActivityThread;\n"
            "import android.content.ComponentName;\n"
            "import android.content.Intent;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public final class AtmR5pProd {\n"
            "    private static final String TAG = \"AtmR5pProd\";\n"
            "    private static final int OH_CHECK_PERMISSION_FAILED = 2097177;\n"
            "    public static boolean ON_MAIN = true;\n"
            "    public static final ArrayDeque<Integer> SCRIPTED_RCS = new ArrayDeque<>();\n"
            "    public static final ArrayDeque<Runnable> POSTED = new ArrayDeque<>();\n"
            "    public static final List<Long> DELAYS = new ArrayList<>();\n"
            "    public static final List<IBinder> CALLERS = new ArrayList<>();\n"
            "    public static void reset() {\n"
            "        ON_MAIN = true; SCRIPTED_RCS.clear(); POSTED.clear(); DELAYS.clear(); CALLERS.clear();\n"
            "        PendingOhLaunchGate.reset();\n"
            "    }\n"
            "    static boolean isOnMainLooper() { return ON_MAIN; }\n"
            "    static boolean postDelayedMain(Runnable r, long d) { POSTED.add(r); DELAYS.add(d); return true; }\n"
            "    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags) {\n"
            "        CALLERS.add(resultTo);\n"
            "        int ohRc = SCRIPTED_RCS.isEmpty() ? 0 : SCRIPTED_RCS.removeFirst();\n"
            "        PendingOhLaunchGate.LAST_RC = ohRc;\n"
            "        return ohRc == 0 ? ActivityManager.START_SUCCESS : ActivityManager.START_PERMISSION_DENIED;\n"
            "    }\n"
            "    private int startViaOh(String what, Intent intent, IBinder resultTo) {\n"
            "        return bridgeStartAbility(intent, resultTo, intent != null ? intent.getFlags() : 0);\n"
            "    }\n"
            "    private int startViaOhForResult(String w, Intent i, IBinder r, String rw, int rc) {\n"
            "        return bridgeStartAbility(i, r, 0);\n"
            "    }\n"
            "    private int retryOwnPackageBalTransition(String w, Intent i, IBinder r, String rw, int rc, int f) {\n"
            "        return ActivityManager.START_ABORTED;\n"
            "    }\n"
            + atm_own + "\n"
            + atm_main_consts + "\n"
            + atm_resolve_tok + "\n"
            + atm_defer_entry + "\n"
            + atm_sched + "\n"
            "}\n"
        )
        (base / "adapter/activity/R5pJavaDriver.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.OhTokenRegistry;\n"
            "import android.app.ActivityManager;\n"
            "import android.app.ActivityThread;\n"
            "import android.content.ComponentName;\n"
            "import android.content.Intent;\n"
            "import android.os.Binder;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public final class R5pJavaDriver {\n"
            "    private static void check(boolean c, String m) { if (!c) throw new AssertionError(m); }\n"
            "    public static void main(String[] args) {\n"
            "        // 1. AppSchedulerBridge Java termination always calls terminateAllChildren -> scheduleSuicide (never scheduleExit)\n"
            "        AsbR5pProd asb = new AsbR5pProd();\n"
            "        AsbR5pProd.EVENTS.clear();\n"
            "        asb.onScheduleTerminateApplication(false);\n"
            "        check(AsbR5pProd.EVENTS.equals(List.of(\"terminateAllChildren\", \"appThread:scheduleSuicide\")),\n"
            "            \"Java isLastProcess=false must call scheduleSuicide, got \" + AsbR5pProd.EVENTS);\n"
            "        AsbR5pProd.EVENTS.clear();\n"
            "        asb.onScheduleTerminateApplication(true);\n"
            "        check(AsbR5pProd.EVENTS.equals(List.of(\"terminateAllChildren\", \"appThread:scheduleSuicide\")),\n"
            "            \"Java isLastProcess=true must call scheduleSuicide, got \" + AsbR5pProd.EVENTS);\n"
            "        AsbR5pProd.EVENTS.clear();\n"
            "        asb.onScheduleProcessSecurityExit();\n"
            "        check(AsbR5pProd.EVENTS.equals(List.of(\"terminateAllChildren\", \"appThread:scheduleSuicide\")),\n"
            "            \"Java securityExit must call scheduleSuicide, got \" + AsbR5pProd.EVENTS);\n"
            "\n"
            "        // 2. Progressive 8-step deferred BAL backoff: retry #1=40ms, total=1990ms (< PendingOhLaunchGate 2100ms)\n"
            "        AtmR5pProd atm = new AtmR5pProd();\n"
            "        IBinder introTok = new Binder();\n"
            "        IBinder fgTok = new Binder();\n"
            "        OhTokenRegistry.TOKENS.put(introTok, 0x2001L);\n"
            "        OhTokenRegistry.TOKENS.put(fgTok, 0x2002L);\n"
            "        LifecycleAdapter.FG = fgTok;\n"
            "        ActivityThread.CURRENT_PKG = \"com.arlosoft.macrodroid\";\n"
            "        Intent ownNewHome = new Intent().setComponent(\n"
            "            new ComponentName(\"com.arlosoft.macrodroid\", \"com.arlosoft.macrodroid.homescreen.NewHomeScreenActivity\"));\n"
            "\n"
            "        AtmR5pProd.reset();\n"
            "        for (int i = 0; i < 12; i++) AtmR5pProd.SCRIPTED_RCS.add(2097177);\n"
            "        int rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"scheduled retry returns START_SUCCESS\");\n"
            "        int steps = 0;\n"
            "        while (!AtmR5pProd.POSTED.isEmpty() && steps < 20) {\n"
            "            AtmR5pProd.POSTED.removeFirst().run();\n"
            "            steps++;\n"
            "        }\n"
            "        check(steps == 8, \"exact 8 progressive retries, got \" + steps);\n"
            "        check(AtmR5pProd.DELAYS.get(0) == 40L, \"retry #1 must stay 40ms for r5o parity\");\n"
            "        long totalMs = 0L;\n"
            "        for (long d : AtmR5pProd.DELAYS) totalMs += d;\n"
            "        check(totalMs >= 1800L && totalMs <= PendingOhLaunchGate.DEFERRED_BAL_TIMEOUT_MS,\n"
            "            \"total progressive delay must cover >=1800ms and fit <= DEFERRED_BAL_TIMEOUT_MS=\"\n"
            "            + PendingOhLaunchGate.DEFERRED_BAL_TIMEOUT_MS + \", got \" + totalMs);\n"
            "        check(PendingOhLaunchGate.SAME_APP_TIMEOUT_MS == 1500L,\n"
            "            \"ordinary SAME_APP_TIMEOUT_MS must stay 1500ms for trampoline contract\");\n"
            "        check(PendingOhLaunchGate.EXTEND_CALLS == 1,\n"
            "            \"deferred BAL retry must call extendDeferredBalGuard once, got \" + PendingOhLaunchGate.EXTEND_CALLS);\n"
            "        check(AtmR5pProd.DELAYS.get(7) > AtmR5pProd.DELAYS.get(0), \"backoff must be strictly progressive\");\n"
            "        check(PendingOhLaunchGate.ACTIVE.isEmpty(), \"guard released on exhaustion\");\n"
            "\n"
            "        // 3. Destroyed resultTo falls back to live foreground token on deferred retry\n"
            "        AtmR5pProd.reset();\n"
            "        LifecycleAdapter.FG = fgTok;\n"
            "        AtmR5pProd.SCRIPTED_RCS.add(2097177);\n"
            "        AtmR5pProd.SCRIPTED_RCS.add(2097177);\n"
            "        AtmR5pProd.SCRIPTED_RCS.add(0);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", ownNewHome, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_SUCCESS, \"scheduled retry\");\n"
            "        // Retry #1 while introTok is still live -> uses introTok\n"
            "        AtmR5pProd.POSTED.removeFirst().run();\n"
            "        check(AtmR5pProd.CALLERS.get(1) == introTok, \"live resultTo kept on retry #1\");\n"
            "        // Now introTok is destroyed; retry #2 must fall back to live fgTok\n"
            "        PendingOhLaunchGate.DESTROYED.add(introTok);\n"
            "        AtmR5pProd.POSTED.removeFirst().run();\n"
            "        check(AtmR5pProd.CALLERS.get(2) == fgTok, \"destroyed resultTo must fall back to live fg token\");\n"
            "        check(PendingOhLaunchGate.ACTIVE.isEmpty(), \"guard released on success\");\n"
            "\n"
            "        // 4. If BOTH resultTo and fgTok are destroyed, do not swap to a destroyed fgTok\n"
            "        PendingOhLaunchGate.DESTROYED.add(fgTok);\n"
            "        check(AtmR5pProd.resolveLiveRetryCallerToken(introTok) == introTok,\n"
            "            \"must not return a destroyed fg token\");\n"
            "\n"
            "        // 5. Cross-app 2097177 remains strictly denied with 0 retries\n"
            "        AtmR5pProd.reset();\n"
            "        Intent foreign = new Intent().setComponent(new ComponentName(\"com.other.app\", \"com.other.app.Main\"));\n"
            "        AtmR5pProd.SCRIPTED_RCS.add(2097177);\n"
            "        rc = atm.startViaOhForResultOrDeferMainBal(\"startActivity\", foreign, introTok, null, -1);\n"
            "        check(rc == ActivityManager.START_PERMISSION_DENIED && AtmR5pProd.POSTED.isEmpty(),\n"
            "            \"cross-app 2097177 must stay strictly denied\");\n"
            "\n"
            "        System.out.println(\"R5P_JAVA_OK\");\n"
            "    }\n"
            "}\n"
        )
        j_files = sorted(str(p) for p in base.rglob("*.java"))
        jc_res = subprocess.run([javac, "-d", str(out), *j_files], capture_output=True, text=True)
        if jc_res.returncode != 0:
            return False, f"Java compile failed:\n{jc_res.stderr}"
        r = subprocess.run([java, "-cp", str(out), "adapter.activity.R5pJavaDriver"], capture_output=True, text=True)
        if r.returncode != 0 or "R5P_JAVA_OK" not in r.stdout:
            return False, f"Java driver failed rc={r.returncode}:\n{r.stdout}\n{r.stderr}"
    return True, "R5P_JAVA_OK"


MUTATIONS = [
    ("M01_CPP_REVERT_SCHEDULE_EXIT", "cpp",
     '    callJavaMethod("scheduleSuicide", "()V");\n}',
     '    if (isLastProcess) callJavaMethod("scheduleSuicide", "()V");\n    else callJavaMethod("scheduleExit", "()V");\n}'),
    ("M02_CPP_DROP_STOP_D2_BEFORE_SUICIDE", "cpp",
     "ScheduleTerminateApplication(bool isLastProcess)\n{\n    stopD2Listener();",
     "ScheduleTerminateApplication(bool isLastProcess)\n{"),
    ("M03_ASB_REVERT_SCHEDULE_EXIT", "asb",
     '            invokeApplicationThread("scheduleSuicide", null, null);\n        } catch (Exception e) {\n            AdapterLog.e(TAG, "Failed to schedule suicide", e);',
     '            invokeApplicationThread(isLastProcess ? "scheduleSuicide" : "scheduleExit", null, null);\n        } catch (Exception e) {\n            AdapterLog.e(TAG, "Failed to schedule suicide", e);'),
    ("M04_ASB_DROP_TERMINATE_CHILDREN", "asb",
     "        try {\n            SameAppSubProcessManager.terminateAllChildren();\n        } catch (Throwable ignored) {\n        }\n        try {\n            invokeApplicationThread(\"scheduleSuicide\", null, null);\n        } catch (Exception e) {\n            AdapterLog.e(TAG, \"Failed to schedule suicide\", e);",
     "        try {\n            invokeApplicationThread(\"scheduleSuicide\", null, null);\n        } catch (Exception e) {\n            AdapterLog.e(TAG, \"Failed to schedule suicide\", e);"),
    ("M05_ATM_FLAT_40MS_BACKOFF", "atm",
     "rescheduled = postDelayedMain(stepRef[0], mainBalRetryDelayMs(attempt));",
     "rescheduled = postDelayedMain(stepRef[0], SAME_PKG_BAL_MAIN_RETRY_MS);"),
    ("M06_ATM_FIRST_DELAY_NOT_40MS", "atm",
     "40L, 80L, 120L, 200L, 250L, 350L, 450L, 500L",
     "100L, 120L, 160L, 200L, 250L, 350L, 450L, 500L"),
    ("M07_ATM_BACKOFF_TOO_SHORT", "atm",
     "40L, 80L, 120L, 200L, 250L, 350L, 450L, 500L",
     "40L, 40L, 40L, 40L, 40L, 40L, 40L, 40L"),
    ("M08_ATM_SKIP_LIVE_CALLER_RESOLVE", "atm",
     "IBinder effectiveCaller = resolveLiveRetryCallerToken(resultTo);",
     "IBinder effectiveCaller = resultTo;"),
    ("M09_ATM_SKIP_DESTROYED_RESULTTO_CHECK", "atm",
     "if (resultTo != null && !PendingOhLaunchGate.isDestroyed(resultTo)) {",
     "if (resultTo != null) {"),
    ("M10_ATM_RETURN_DESTROYED_FG_TOKEN", "atm",
     "if (fg != null && !PendingOhLaunchGate.isDestroyed(fg)) {",
     "if (fg != null) {"),
    ("M11_GATE_SHRINK_DEFERRED_BAL_TIMEOUT", "gate",
     "private static final long DEFERRED_BAL_TIMEOUT_MS = 2200;",
     "private static final long DEFERRED_BAL_TIMEOUT_MS = 1500;"),
    ("M12_ATM_DROP_EXTEND_DEFERRED_GUARD", "atm",
     "PendingOhLaunchGate.extendDeferredBalGuard(guard);",
     "// dropped extendDeferredBalGuard"),
]


def run_all(srcs: dict[str, str], javac: str, java: str, jdk_bin: Path, cxx: str) -> tuple[bool, str]:
    ok1, m1 = run_cpp_terminate_test(srcs["cpp"], javac, java, jdk_bin, cxx)
    if not ok1:
        return False, m1
    ok2, m2 = run_java_suite(srcs["asb"], srcs["atm"], srcs["gate"], javac, java)
    if not ok2:
        return False, m2
    return True, f"{m1} + {m2}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    srcs = {
        "cpp": (ROOT / CPP_REL).read_text(encoding="utf-8"),
        "asb": (ROOT / ASB_REL).read_text(encoding="utf-8"),
        "atm": (ROOT / ATM_REL).read_text(encoding="utf-8"),
        "gate": (ROOT / GATE_REL).read_text(encoding="utf-8"),
    }
    javac, java, jdk_bin = find_jdk()
    cxx = find_cxx()
    ok, msg = run_all(srcs, javac, java, jdk_bin, cxx)
    if not ok:
        print(f"FAIL production r5p suite:\n{msg}", file=sys.stderr)
        return 1
    print(f"PASS production r5p suite: {msg}")

    if args.selftest_mutations:
        killed = 0
        for name, target, old, new in MUTATIONS:
            mut = dict(srcs)
            if old not in mut[target]:
                print(f"FAIL mutant anchor missing in {target}: {name}", file=sys.stderr)
                return 2
            mut[target] = mut[target].replace(old, new, 1)
            mok, mmsg = run_all(mut, javac, java, jdk_bin, cxx)
            if mok:
                print(f"FAIL SURVIVED MUTANT {name}: {mmsg}", file=sys.stderr)
                return 3
            killed += 1
            print(f"  KILLED {name}")
        print(f"PASS mutation selftest: {killed}/{len(MUTATIONS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
