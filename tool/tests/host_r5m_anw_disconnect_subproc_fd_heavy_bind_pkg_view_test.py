#!/usr/bin/env python3
"""Host behavioral + kernel + mutation tests for Westlake Round r5m:

1. ANativeWindow API_DISCONNECT idempotence (`oh_anativewindow_bridge.cpp`,
   `#643 三國志・戰略版`, `#677 All Language Translator Fast`):
   - Maps OH `GSERROR_CONSUMER_DISCONNECTED` (41211000) returned by
     `NativeWindowDisconnect` (when `eglDestroySurface` already disconnected
     immediately before `SurfaceView.notifySurfaceDestroyed ->
     Surface.forceScopedDisconnect`) to `0` (`NO_ERROR`), matching AOSP
     `BufferQueueProducer::disconnect()` idempotence.
   - Strictly preserves propagation of all other non-zero OH/errno failures.

2. Same-app sub-process orphan & D2 listener FD leak elimination
   (`same_app_subprocess_jni.cpp`, `app_scheduler_adapter.cpp`,
   `SameAppSubProcessManager.java`, `AppSchedulerBridge.java`,
   `#586 Hang Seng Personal Banking`):
   - `nativeInitChildProcess()` arms unmaskable `PR_SET_PDEATHSIG(SIGKILL)`
     (verified via real Linux `prctl(PR_GET_PDEATHSIG)`).
   - `SameAppSubProcessManager.terminateAllChildren()` closes all pending
     accept listeners, shuts down live child channels, and sends `SIGKILL` to
     every tracked child PID — including a pre-execve / RASP child that blocks
     or ignores `SIGTERM` — and `AppSchedulerAdapter::stopD2Listener()` invokes
     `terminateAllChildren()` on both `ScheduleTerminateApplication` and
     `ScheduleProcessSecurityExit`.

3. Heavy-bind cold-start FG watchdog budget (`AppSchedulerBridge.java` +
   `AbilitySchedulerBridge.java`, `#646 Survivor.io`, `#637 蛋仔派對`):
   - When the `r5g` LOAD watchdog already spent 2.5s waiting for a slow
     `handleBindApplication()`, `wasFgNotifyWatchdogFlushedRecently()` returns
     `true` while `sHeavyBindActive > 0` AND the heavy-bind FG flush records
     `sFgNotifyWatchdogFlushedAtNs`, so `AbilitySchedulerBridge` uses the
     500ms fast FG watchdog delay instead of stacking another 1800ms past
     SceneBoard's 5.0s `ISession` connect deadline (`wsErr=1005` / `29189`).
   - Normal fast binds and `r4y` waiter-active flushes stay at 1800ms.

4. Package-scoped unresolved implicit Intent (`ActivityTaskManagerAdapter.java`,
   `#636 PER27 Digital Watch Face`):
   - When an implicit Intent specifies a non-OHOS Android package
     (e.g. `ACTION_VIEW https://... pkg=com.instagram.android`) and
     `PackageManager.resolveIntent()` returns `null`, `bridgeStartAbility()`
     returns `ActivityManager.START_INTENT_NOT_RESOLVED`
     (`ActivityNotFoundException`, matching AOSP) instead of dropping `pkg`
     and sending an unconstrained OH Want that fails with `2097177`
     (`SecurityException`).
   - Resolved package-scoped intents (`market:// pkg=com.android.vending`),
     unscoped implicit intents, and OHOS system packages (`com.ohos.*`,
     `ohos.*`) continue routing cleanly.

Run: python3 tool/tests/host_r5m_anw_disconnect_subproc_fd_heavy_bind_pkg_view_test.py --selftest-mutations
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ANW_REL = "src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp"
SP_JNI_REL = "src/framework/app-bridge/activity/jni/same_app_subprocess_jni.cpp"
ASA_CPP_REL = "src/framework/app-bridge/activity/jni/app_scheduler_adapter.cpp"
SPM_JAVA_REL = "src/framework/app-bridge/activity/java/SameAppSubProcessManager.java"
ASB_JAVA_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
ABSB_JAVA_REL = "src/framework/app-bridge/activity/java/AbilitySchedulerBridge.java"
ATM_JAVA_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"
ACT_JNI = ROOT / "src/framework/app-bridge/activity/jni"
ACT_JAVA = ROOT / "src/framework/app-bridge/activity/java"


def extract_slice(src: str, start_anchor: str, end_anchor: str) -> str:
    s = src.find(start_anchor)
    if s < 0:
        raise AssertionError(f"missing start anchor: {start_anchor!r}")
    e = src.find(end_anchor, s)
    if e < 0:
        raise AssertionError(f"missing end anchor: {end_anchor!r}")
    return src[s:e]


def extract_method(src: str, sig: str) -> str:
    s = src.find(sig)
    if s < 0:
        raise AssertionError(f"missing method signature: {sig!r}")
    brace = src.find("{", s)
    if brace < 0:
        raise AssertionError(f"missing '{{' after: {sig!r}")
    depth = 0
    i = brace
    in_str = False
    in_chr = False
    in_line = False
    in_block = False
    while i < len(src):
        ch = src[i]
        nxt = src[i + 1] if i + 1 < len(src) else ""
        if in_line:
            if ch == "\n":
                in_line = False
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 2
                continue
        elif in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
        elif in_chr:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                in_chr = False
        else:
            if ch == "/" and nxt == "/":
                in_line = True
                i += 2
                continue
            if ch == "/" and nxt == "*":
                in_block = True
                i += 2
                continue
            if ch == '"':
                in_str = True
            elif ch == "'":
                in_chr = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[s : i + 1]
        i += 1
    raise AssertionError(f"unterminated method: {sig!r}")


def find_jni_includes(jdk_bin: Path) -> list[str]:
    jdk_home = jdk_bin.parent
    inc = jdk_home / "include"
    if not (inc / "jni.h").exists():
        jdk_home = (jdk_bin / "javac").resolve().parent.parent
        inc = jdk_home / "include"
    if not (inc / "jni.h").exists():
        raise RuntimeError(f"jni.h not found under {jdk_home}")
    flags = [f"-I{inc}"]
    for plat in ("linux", "darwin"):
        if (inc / plat).is_dir():
            flags.append(f"-I{inc / plat}")
    return flags


def run_anw_test(anw_src: str, cxx: str) -> tuple[bool, str]:
    disc_case = extract_slice(
        anw_src,
        "        case NATIVE_WINDOW_API_DISCONNECT:",
        "        case NATIVE_WINDOW_SET_BUFFER_COUNT:",
    )
    harness = f"""
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <mutex>

#define ALOGI(...) ((void)0)
enum {{
    NATIVE_WINDOW_DISCONNECT = 2,
    NATIVE_WINDOW_API_DISCONNECT = 14,
    NATIVE_WINDOW_API_EGL = 1,
    NATIVE_WINDOW_API_CPU = 2,
}};
struct OHNativeWindow {{ int dummy; }};
struct AdapterAnw {{
    OHNativeWindow* oh;
    std::mutex eglLock;
    bool eglConnected = false;
}};

static int32_t g_next_disc_rc = 0;
static int g_release_egl = 0;
static int g_on_disconnect = 0;

namespace oh_cpu {{
void releaseEgl(OHNativeWindow*) {{ ++g_release_egl; }}
void onDisconnect(OHNativeWindow*) {{ ++g_on_disconnect; }}
}}

extern "C" int32_t NativeWindowDisconnect(OHNativeWindow*) {{
    return g_next_disc_rc;
}}

static int32_t run_perform(AdapterAnw* a, int op, ...) {{
    va_list ap;
    va_start(ap, op);
    int32_t rc = -999;
    switch (op) {{
{disc_case}
        default:
            rc = -22;
            break;
    }}
    va_end(ap);
    return rc;
}}

int main() {{
    OHNativeWindow win{{1}};
    AdapterAnw a;
    a.oh = &win;

    // 1. Normal disconnect rc=0 -> 0 and releases EGL claim
    a.eglConnected = true;
    g_next_disc_rc = 0;
    if (run_perform(&a, NATIVE_WINDOW_API_DISCONNECT, NATIVE_WINDOW_API_EGL) != 0) return 11;
    if (a.eglConnected || g_release_egl != 1 || g_on_disconnect != 0) return 12;

    // 2. Second disconnect (Surface.forceScopedDisconnect after eglDestroySurface):
    //    OH returns 41211000 (GSERROR_CONSUMER_DISCONNECTED) -> remapped to 0!
    g_next_disc_rc = 41211000;
    if (run_perform(&a, NATIVE_WINDOW_API_DISCONNECT, NATIVE_WINDOW_API_CPU) != 0) return 13;
    if (g_on_disconnect != 1) return 14;
    if (run_perform(&a, NATIVE_WINDOW_DISCONNECT, NATIVE_WINDOW_API_CPU) != 0) return 15;
    if (g_on_disconnect != 2) return 16;

    // 3. Real OH / errno errors MUST still propagate non-zero (never swallowed!)
    g_next_disc_rc = 40001000;
    if (run_perform(&a, NATIVE_WINDOW_API_DISCONNECT, NATIVE_WINDOW_API_CPU) != 40001000) return 17;
    g_next_disc_rc = -22;
    if (run_perform(&a, NATIVE_WINDOW_API_DISCONNECT, NATIVE_WINDOW_API_CPU) != -22) return 18;
    g_next_disc_rc = -1;
    if (run_perform(&a, NATIVE_WINDOW_API_DISCONNECT, NATIVE_WINDOW_API_EGL) != -1) return 19;

    std::puts("R5M_ANW_OK");
    return 0;
}}
"""
    with tempfile.TemporaryDirectory(prefix="r5m_anw_") as td:
        cpp = Path(td) / "anw.cpp"
        exe = Path(td) / "anw"
        cpp.write_text(harness)
        c = subprocess.run(
            [cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(exe)],
            capture_output=True,
            text=True,
        )
        if c.returncode != 0:
            return False, f"anw g++ failed:\n{c.stderr}"
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        out = (r.stdout + r.stderr).strip()
        return (r.returncode == 0 and "R5M_ANW_OK" in out), out


def run_subproc_test(
    sp_jni_src: str,
    asa_cpp_src: str,
    spm_java_src: str,
    asb_java_src: str,
    jdk_bin: Path,
    cxx: str,
) -> tuple[bool, str]:
    # Verify AppSchedulerBridge Java termination hooks also call terminateAllChildren()
    asb_term = extract_method(asb_java_src, "    public void onScheduleTerminateApplication(boolean isLastProcess)")
    asb_sec = extract_method(asb_java_src, "    public void onScheduleProcessSecurityExit()")
    if "SameAppSubProcessManager.terminateAllChildren();" not in asb_term:
        return False, "onScheduleTerminateApplication missing SameAppSubProcessManager.terminateAllChildren()"
    if "SameAppSubProcessManager.terminateAllChildren();" not in asb_sec:
        return False, "onScheduleProcessSecurityExit missing SameAppSubProcessManager.terminateAllChildren()"

    asa_bodies = "\n".join(
        extract_method(asa_cpp_src, "void AppSchedulerAdapter::" + fn + "(")
        for fn in ("stopD2Listener", "ScheduleTerminateApplication", "ScheduleProcessSecurityExit")
    )

    asa_wrapper = f"""
#include <jni.h>
#include <sys/prctl.h>
#include <unistd.h>
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
class AppSchedulerAdapter {{
public:
    JavaVM* jvm_; JNIEnv* env_;
    explicit AppSchedulerAdapter(JNIEnv* e) : env_(e) {{ e->GetJavaVM(&jvm_); }}
    bool getJNIEnv(JNIEnv** e) {{ *e = env_; return false; }}
    void stopD2Listener();
    void ScheduleTerminateApplication(bool);
    void ScheduleProcessSecurityExit();
    void callJavaMethod(const char*, const char*, ...) {{}}
}};
static jclass adapter_bridge_load_class(JNIEnv* e, const char* name) {{
    return e->FindClass(name);
}}
{asa_bodies}
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_SubProcR5mDriver_nativeTriggerTerminate(JNIEnv* e, jclass, jboolean sec) {{
    AppSchedulerAdapter a(e);
    if (sec) a.ScheduleProcessSecurityExit();
    else a.ScheduleTerminateApplication(true);
}}
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SubProcR5mDriver_nativeGetPdeathsig(JNIEnv*, jclass) {{
    int sig = 0;
    if (prctl(PR_GET_PDEATHSIG, &sig) != 0) return -1;
    return sig;
}}
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SubProcR5mDriver_nativeGetppid(JNIEnv*, jclass) {{
    return static_cast<jint>(getppid());
}}
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SubProcR5mDriver_nativeGetuid(JNIEnv*, jclass) {{
    return static_cast<jint>(getuid());
}}
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SubProcR5mDriver_nativeGetpid(JNIEnv*, jclass) {{
    return static_cast<jint>(getpid());
}}
"""

    # Import stubs from host_same_app_subprocess_test so we reuse exact SameAppSubProcessManager build
    import host_same_app_subprocess_test as sp_suite

    jni_flags = find_jni_includes(jdk_bin)
    with tempfile.TemporaryDirectory(prefix="r5m_subproc_") as td:
        work = Path(td)
        src_root = work / "src"
        classes = work / "classes"
        classes.mkdir()

        stubs = dict(sp_suite.ANDROID_STUBS)
        stubs["adapter/activity/D2RemoteServiceBindings.java"] = """
package adapter.activity;
public final class D2RemoteServiceBindings {
    public static volatile int stopCalls = 0;
    public static void stop() { stopCalls++; }
}
"""
        stubs["android/os/Process.java"] = """
package android.os;
public final class Process {
    public static int myUid() { return adapter.activity.SubProcR5mDriver.nativeGetuid(); }
    public static int myPid() { return adapter.activity.SubProcR5mDriver.nativeGetpid(); }
}
"""
        java_files = sp_suite.write_tree(src_root, stubs)
        for name in ("D2UnixSocket.java", "D2Frame.java", "SameAppBinderChannel.java"):
            dst = src_root / "adapter/activity" / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text((ACT_JAVA / name).read_text())
            java_files.append(dst)
        spm_dst = src_root / "adapter/activity/SameAppSubProcessManager.java"
        spm_dst.write_text(spm_java_src)
        java_files.append(spm_dst)

        driver = src_root / "adapter/activity/SubProcR5mDriver.java"
        driver.write_text(
            r"""
package adapter.activity;

import java.io.IOException;
import java.lang.reflect.Field;
import java.util.Set;
import java.util.concurrent.*;

public final class SubProcR5mDriver {
    public static native void nativeTriggerTerminate(boolean security);
    public static native int nativeGetPdeathsig();
    public static native int nativeGetppid();
    public static native int nativeGetuid();
    public static native int nativeGetpid();

    static void check(boolean c, String msg) {
        if (!c) throw new AssertionError("FAIL: " + msg);
    }

    @SuppressWarnings("unchecked")
    public static void main(String[] args) throws Exception {
        System.load(args[0]);

        // 1. nativeInitChildProcess MUST arm unmaskable PR_SET_PDEATHSIG(SIGKILL=9)
        int ppid = nativeGetppid();
        check(SameAppSubProcessManager.nativeInitChildProcess("com.hangseng.rbmobile:aurora", ppid),
                "nativeInitChildProcess matching parent");
        int pdeath = nativeGetPdeathsig();
        check(pdeath == 9, "PR_SET_PDEATHSIG must be SIGKILL(9), got " + pdeath);

        // 2. Spawn a child that IGNORES SIGTERM (simulating pre-execve SigBlk / RASP child 17604)
        //    and also register a pending accept listener.
        int trappedPid = -1;
        int trappedPid2 = -1;
        D2UnixSocket pendingListener = null;
        try {
            trappedPid = SameAppSubProcessManager.nativeSpawnSubProcess(
                    "/bin/sh",
                    new String[] { "/bin/sh", "-c", "exec >/dev/null 2>&1; trap '' TERM; while true; do sleep 1; done" },
                    null);
            check(trappedPid > 1, "spawned SIGTERM-ignoring child pid=" + trappedPid);
            // Let shell install trap '' TERM
            Thread.sleep(150);
            check(SameAppSubProcessManager.nativeWaitPid(trappedPid, true) == -2, "child running");

            String pendingAddr = "@wl_r5m_pending_" + nativeGetpid() + "_" + System.nanoTime();
            pendingListener = D2UnixSocket.listen(pendingAddr);

            Field trackedField = SameAppSubProcessManager.class.getDeclaredField("sTrackedPids");
            trackedField.setAccessible(true);
            Set<Integer> tracked = (Set<Integer>) trackedField.get(null);
            tracked.add(trappedPid);

            Field listenersField = SameAppSubProcessManager.class.getDeclaredField("sPendingListeners");
            listenersField.setAccessible(true);
            Set<D2UnixSocket> pendingListeners = (Set<D2UnixSocket>) listenersField.get(null);
            pendingListeners.add(pendingListener);

            // Trigger real C++ AppSchedulerAdapter::ScheduleTerminateApplication(true)
            D2RemoteServiceBindings.stopCalls = 0;
            nativeTriggerTerminate(false);

            check(D2RemoteServiceBindings.stopCalls == 1, "stopD2Listener called D2RemoteServiceBindings.stop()");
            check(pendingListener.descriptorClosed(), "terminateAllChildren must close pending listener");

            // Verify the SIGTERM-ignoring child WAS killed by SIGKILL (status == 128+9 == 137 or already reaped == -1)
            int st = -2;
            long deadline = System.currentTimeMillis() + 1500L;
            while (System.currentTimeMillis() < deadline) {
                st = SameAppSubProcessManager.nativeWaitPid(trappedPid, true);
                if (st != -2) break;
                Thread.sleep(20);
            }
            check(st == -1 || st == 137, "expected already-reaped(-1) or SIGKILL(137), got " + st);

            // 3. ScheduleProcessSecurityExit ALSO triggers terminateAllChildren()
            trappedPid2 = SameAppSubProcessManager.nativeSpawnSubProcess(
                    "/bin/sh",
                    new String[] { "/bin/sh", "-c", "exec >/dev/null 2>&1; trap '' TERM; while true; do sleep 1; done" },
                    null);
            Thread.sleep(150);
            tracked.add(trappedPid2);
            nativeTriggerTerminate(true);
            int st2 = -2;
            deadline = System.currentTimeMillis() + 1500L;
            while (System.currentTimeMillis() < deadline) {
                st2 = SameAppSubProcessManager.nativeWaitPid(trappedPid2, true);
                if (st2 != -2) break;
                Thread.sleep(20);
            }
            check(st2 == -1 || st2 == 137, "security exit expected -1 or 137, got " + st2);
        } finally {
            if (pendingListener != null) {
                try { pendingListener.close(); } catch (Throwable ignored) {}
            }
            if (trappedPid > 1) {
                SameAppSubProcessManager.nativeKillProcess(trappedPid, 9);
                SameAppSubProcessManager.nativeWaitPid(trappedPid, true);
            }
            if (trappedPid2 > 1) {
                SameAppSubProcessManager.nativeKillProcess(trappedPid2, 9);
                SameAppSubProcessManager.nativeWaitPid(trappedPid2, true);
            }
        }

        System.out.println("R5M_SUBPROC_OK");
    }
}
"""
        )
        java_files.append(driver)

        jc = subprocess.run(
            [str(jdk_bin / "javac"), "--release", "17", "-d", str(classes), *[str(p) for p in java_files]],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if jc.returncode != 0:
            return False, f"subproc javac failed:\n{jc.stderr}"

        sp_jni = work / "same_app_subprocess_jni.cpp"
        sp_jni.write_text(sp_jni_src)
        asa_cpp = work / "asa_wrapper.cpp"
        asa_cpp.write_text(asa_wrapper)
        fd_jni = work / "host_fd_jni.cpp"
        fd_jni.write_text(sp_suite.HOST_FD_JNI_CPP)
        so_path = work / "libtest_r5m_subproc.so"

        cc = subprocess.run(
            [
                cxx,
                "-std=c++17",
                "-shared",
                "-fPIC",
                "-fno-exceptions",
                "-Wall",
                "-Wextra",
                "-Wno-unused-parameter",
                f"-I{ACT_JNI}",
                *jni_flags,
                str(sp_jni),
                str(asa_cpp),
                str(ACT_JNI / "d2_socket_jni.cpp"),
                str(ACT_JNI / "d2_peer_credentials.cpp"),
                str(fd_jni),
                "-o",
                str(so_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if cc.returncode != 0:
            return False, f"subproc g++ failed:\n{cc.stderr}"

        run = subprocess.run(
            [
                str(jdk_bin / "java"),
                "--add-opens",
                "java.base/java.io=ALL-UNNAMED",
                "-cp",
                str(classes),
                "adapter.activity.SubProcR5mDriver",
                str(so_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (run.stdout + run.stderr).strip()
        return (run.returncode == 0 and "R5M_SUBPROC_OK" in out), out


def run_java_watchdog_and_atm_test(
    asb_src: str, absb_src: str, atm_src: str, jdk_bin: Path
) -> tuple[bool, str]:
    asb_block = extract_slice(
        asb_src,
        "    private static final java.util.concurrent.atomic.AtomicInteger sPendingForegroundRecordId =",
        "    public static void endSessionInfoWait()",
    )
    asb_block = asb_block.replace("OH_LOAD_WATCHDOG_DELAY_MS = 2500L;", "OH_LOAD_WATCHDOG_DELAY_MS = 50L;")
    asb_block = asb_block.replace("HEAVY_BIND_FG_FLUSH_DELAY_MS = 50L;", "HEAVY_BIND_FG_FLUSH_DELAY_MS = 10L;")
    asb_block = asb_block.replace("FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L;", "FG_NOTIFY_WATCHDOG_DELAY_MS = 60L;")

    absb_block = extract_slice(
        absb_src,
        "    private static final long OH_FG_WATCHDOG_DELAY_MS = 1800L;",
        "    private static void armFgWatchdog(",
    )

    atm_bridge = extract_method(
        atm_src, "    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags)"
    ).replace("private int bridgeStartAbility(", "public int bridgeStartAbility(")
    atm_http = extract_method(atm_src, "    static boolean isImplicitHttpViewIntent(Intent intent)")
    atm_ext = extract_method(atm_src, "    static boolean isExternalMarketOrHttpViewIntent(Intent intent)")
    atm_map = extract_method(atm_src, "    static int mapStartResult(int ohRc, boolean explicit, Intent intent)").replace(
        "static int mapStartResult(", "public static int mapStartResult("
    )

    with tempfile.TemporaryDirectory(prefix="r5m_java_") as td:
        base = Path(td)
        for d in (
            "android/os",
            "android/app",
            "android/net",
            "android/content",
            "android/content/pm",
            "adapter/core",
            "adapter/activity",
        ):
            (base / d).mkdir(parents=True, exist_ok=True)

        (base / "android/os/IBinder.java").write_text("package android.os; public interface IBinder {}\n")
        (base / "android/os/Bundle.java").write_text("package android.os; public class Bundle {}\n")
        (base / "android/os/Looper.java").write_text(
            "package android.os; public final class Looper { private static final Looper M = new Looper(); public static Looper getMainLooper() { return M; } }\n"
        )
        (base / "android/os/Handler.java").write_text(
            "package android.os;\n"
            "import java.util.*;\n"
            "public class Handler {\n"
            "    public static volatile boolean stallMain = false;\n"
            "    public static final List<Runnable> queued = Collections.synchronizedList(new ArrayList<>());\n"
            "    public Handler(Looper l) {}\n"
            "    public boolean post(Runnable r) { if (stallMain) { queued.add(r); return true; } r.run(); return true; }\n"
            "}\n"
        )
        (base / "android/net/Uri.java").write_text(
            "package android.net;\n"
            "public class Uri {\n"
            "    private final String raw;\n"
            "    private Uri(String s) { this.raw = s; }\n"
            "    public static Uri parse(String s) { return new Uri(s); }\n"
            "    public String getScheme() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(0, i) : null; }\n"
            "    public String toString() { return raw; }\n"
            "}\n"
        )
        (base / "android/content/ComponentName.java").write_text(
            "package android.content;\n"
            "public class ComponentName {\n"
            "    private final String p, c;\n"
            "    public ComponentName(String p, String c) { this.p = p; this.c = c; }\n"
            "    public String getPackageName() { return p; }\n"
            "    public String getClassName() { return c; }\n"
            "}\n"
        )
        (base / "android/content/Intent.java").write_text(
            "package android.content;\n"
            "import android.net.Uri;\n"
            "import android.os.Bundle;\n"
            "public class Intent {\n"
            "    public static final String ACTION_VIEW = \"android.intent.action.VIEW\";\n"
            "    private String action, pkg, type;\n"
            "    private Uri data;\n"
            "    private ComponentName comp;\n"
            "    private Bundle extras;\n"
            "    public Intent(String a, Uri u) { this.action = a; this.data = u; }\n"
            "    public Intent setPackage(String p) { this.pkg = p; return this; }\n"
            "    public Intent setComponent(ComponentName c) { this.comp = c; return this; }\n"
            "    public String getAction() { return action; }\n"
            "    public Uri getData() { return data; }\n"
            "    public String getPackage() { return pkg; }\n"
            "    public String getType() { return type; }\n"
            "    public ComponentName getComponent() { return comp; }\n"
            "    public Bundle getExtras() { return extras; }\n"
            "}\n"
        )
        (base / "android/content/pm/ActivityInfo.java").write_text(
            "package android.content.pm; public class ActivityInfo { public String packageName, name; }\n"
        )
        (base / "android/content/pm/ResolveInfo.java").write_text(
            "package android.content.pm; public class ResolveInfo { public ActivityInfo activityInfo; }\n"
        )
        (base / "android/content/pm/IPackageManager.java").write_text(
            "package android.content.pm; import android.content.Intent;\n"
            "public interface IPackageManager { ResolveInfo resolveIntent(Intent i, String t, long f, int u); }\n"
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
            "package android.app; import android.content.pm.IPackageManager;\n"
            "public class ActivityThread { public static IPackageManager MOCK_PM; public static IPackageManager getPackageManager() { return MOCK_PM; } }\n"
        )
        (base / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core;\n"
            "public class AdapterLog {\n"
            "    public static void d(String t, String m) {}\n"
            "    public static void i(String t, String m) {}\n"
            "    public static void w(String t, String m) {}\n"
            "    public static void w(String t, String m, Throwable e) {}\n"
            "    public static void e(String t, String m) {}\n"
            "}\n"
        )
        (base / "adapter/core/OhTokenRegistry.java").write_text(
            "package adapter.core; import android.os.IBinder;\n"
            "public class OhTokenRegistry { public static Long findTaskOhToken(IBinder b) { return null; } }\n"
        )
        (base / "adapter/activity/LifecycleAdapter.java").write_text(
            "package adapter.activity; import android.os.IBinder;\n"
            "public class LifecycleAdapter { public static IBinder getForegroundToken() { return null; } }\n"
        )
        (base / "adapter/activity/IntentWantConverter.java").write_text(
            "package adapter.activity; import android.content.*; import android.os.Bundle;\n"
            "public class IntentWantConverter {\n"
            "    public static class WantParams { public String bundleName, abilityName, action, uri, type, extrasJson; public String[] entities, ohParams; }\n"
            "    public static WantParams intentToWant(Intent i) {\n"
            "        WantParams w = new WantParams();\n"
            "        if (i.getComponent() != null) { w.bundleName = i.getComponent().getPackageName(); w.abilityName = i.getComponent().getClassName(); }\n"
            "        if (Intent.ACTION_VIEW.equals(i.getAction())) w.action = \"ohos.want.action.viewData\";\n"
            "        if (i.getData() != null) w.uri = i.getData().toString();\n"
            "        return w;\n"
            "    }\n"
            "    public static String encodeExtrasJsonForTarget(Bundle b, String p) { return \"{}\"; }\n"
            "}\n"
        )
        (base / "adapter/activity/CrossProcessResultBridge.java").write_text(
            "package adapter.activity; import android.content.Intent; import android.os.IBinder;\n"
            "public class CrossProcessResultBridge {\n"
            "    public static final String WANT_PARAM_OH_REQUEST_CODE = \"__oh_req\";\n"
            "    public static class PendingStart { public int requestCode; public IBinder resultTo; public String resultWho; }\n"
            "    public static PendingStart consumeStartRequest(Intent i) { return null; }\n"
            "    public static void registerPendingResult(long o, int r, IBinder t, String w) {}\n"
            "    public static void cancelPendingResult(long o, int r) {}\n"
            "}\n"
        )
        (base / "adapter/activity/AppSchedulerBridge.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.Handler;\n"
            "import android.os.Looper;\n"
            "import java.util.concurrent.*;\n"
            "public final class AppSchedulerBridge {\n"
            "    public static final String WANT_PARAM_ANDROID_ACTION = \"__android_action\";\n"
            "    static final String TAG = \"AsbR5m\";\n"
            "    public static final CopyOnWriteArrayList<Integer> fgFlushed = new CopyOnWriteArrayList<>();\n"
            "    static void reset() {\n"
            "        fgFlushed.clear(); cancelFgNotifyWatchdog(); sFgNotifyWatchdogFlushedAtNs.set(0L);\n"
            "        sHeavyBindActive.set(0); sSessionInfoWaiters.set(0);\n"
            "        sAttachedAbilityTokens.clear(); sLoadWatchdogFiredTokens.clear();\n"
            "        sLoadWatchdogs.values().forEach(f -> f.cancel(false)); sLoadWatchdogs.clear();\n"
            "        sPendingForegroundRecordId.set(Integer.MIN_VALUE);\n"
            "    }\n"
            "    private static void nativeAttachAbilityThread(long tok) {}\n"
            "    private static void probeLog(String s) {}\n"
            "    private static void nativeNotifyApplicationForegrounded(int recId) { fgFlushed.add(recId); }\n"
            + asb_block
            + "\n    public static void endSessionInfoWait() { sSessionInfoWaiters.decrementAndGet(); }\n}\n"
        )
        (base / "adapter/activity/AbilitySchedulerBridge.java").write_text(
            "package adapter.activity;\n"
            "public final class AbilitySchedulerBridge {\n"
            + absb_block
            + "\n}\n"
        )
        (base / "adapter/activity/AtmR5mProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.*; import android.app.*; import android.content.*; import android.os.*;\n"
            "public class AtmR5mProd {\n"
            "    private static final String TAG = \"AtmR5m\";\n"
            "    public static final int OH_RESOLVE_ABILITY_ERR = 2097152;\n"
            "    public static final int OH_RESOLVE_APP_ERR = 2097155;\n"
            "    public static final int OH_CHECK_PERMISSION_FAILED = 2097177;\n"
            "    public static final int OH_RESOLVE_CALL_NO_PERMISSIONS = 2097186;\n"
            "    public static final int OH_ERR_IMPLICIT_START_ABILITY_FAIL = 2097199;\n"
            "    public static final int OH_ERR_INVALID_CALLER = 2097205;\n"
            "    public static final int OH_ERR_STATIC_CFG_PERMISSION = 2097208;\n"
            "    public static final int OH_RESOLVE_REFINE_BEGIN = 2099100;\n"
            "    public static final int OH_RESOLVE_REFINE_END = 2099149;\n"
            "    public static final int OH_CALLER_REFINE_BEGIN = 2099150;\n"
            "    public static final int OH_CALLER_REFINE_END = 2099199;\n"
            "    public static int START_CALLS = 0;\n"
            "    public static IntentWantConverter.WantParams LAST_WANT;\n"
            "    static int startFromWant(IntentWantConverter.WantParams want, long callerOh, int flags) {\n"
            "        START_CALLS++; LAST_WANT = want; return 0;\n"
            "    }\n"
            + atm_bridge + "\n"
            + atm_http + "\n"
            + atm_ext + "\n"
            + atm_map + "\n"
            "}\n"
        )
        (base / "adapter/activity/R5mJavaDriver.java").write_text(
            """
package adapter.activity;

import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Handler;

public final class R5mJavaDriver {
    static void check(boolean ok, String msg) {
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        // ===== Part 3: Heavy-bind cold-start FG watchdog budget (#646/#637) =====
        // 3a. Normal fast bind -> 1800ms
        AppSchedulerBridge.reset();
        Handler.stallMain = false;
        AppSchedulerBridge.armLoadWatchdog(0x6460L);
        AppSchedulerBridge.onMainReachedLaunchAbility(0x6460L);
        AppSchedulerBridge.notifyForegroundDeferred(10);
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 1800L, "fast-bind-1800ms");

        // 3b. Heavy bind: LOAD watchdog fires while main thread is still binding
        AppSchedulerBridge.reset();
        Handler.stallMain = true;
        AppSchedulerBridge.armLoadWatchdog(0x6461L);
        Thread.sleep(120);
        // Active heavy bind -> immediately uses 500ms fast FG watchdog delay!
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 500L, "heavy-bind-active-500ms");

        // Heavy-bind FG flush runs and records timestamp
        AppSchedulerBridge.notifyForegroundDeferred(20);
        long dl = System.currentTimeMillis() + 1000L;
        while (AppSchedulerBridge.fgFlushed.isEmpty() && System.currentTimeMillis() < dl) Thread.sleep(10);
        check(AppSchedulerBridge.fgFlushed.equals(java.util.List.of(20)), "heavy-bind-fg-flushed");

        // Main thread finishes bind right BEFORE ScheduleAbilityTransaction(FOREGROUND_NEW) arrives:
        // sHeavyBindActive drops to 0, yet the 1500ms recency timestamp STILL yields 500ms!
        AppSchedulerBridge.onMainReachedLaunchAbility(0x6461L);
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 500L,
                "post-heavy-bind-recent-flush-500ms");

        // Subsequent normal warm BG->FG on main looper resets back to 1800ms
        Handler.stallMain = false;
        AppSchedulerBridge.notifyForegroundDeferred(21);
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 1800L,
                "subsequent-normal-fg-back-to-1800ms");

        // 3c. r4y waiter-active flush (not heavy bind) does NOT falsely force 500ms
        AppSchedulerBridge.reset();
        AppSchedulerBridge.beginSessionInfoWait();
        AppSchedulerBridge.notifyForegroundDeferred(30);
        Thread.sleep(60);
        AppSchedulerBridge.endSessionInfoWait();
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 1800L,
                "waiter-active-stays-1800ms");

        // ===== Part 4: Package-scoped unresolved implicit Intent (#636 PER27) =====
        ActivityThread.MOCK_PM = (intent, type, flags, uid) -> {
            if ("com.android.vending".equals(intent.getPackage())
                    && intent.getData() != null
                    && "market".equals(intent.getData().getScheme())) {
                ResolveInfo ri = new ResolveInfo();
                ri.activityInfo = new ActivityInfo();
                ri.activityInfo.packageName = "com.android.vending";
                ri.activityInfo.name = "com.google.android.finsky.activities.MarketDeepLinkHandlerActivity";
                return ri;
            }
            return null;
        };
        AtmR5mProd atm = new AtmR5mProd();

        // 4a. #636 PER27: ACTION_VIEW https://play.google.com/... pkg=com.instagram.android (unresolved)
        AtmR5mProd.START_CALLS = 0;
        Intent instaPlay = new Intent(Intent.ACTION_VIEW,
                Uri.parse("https://play.google.com/store/apps/dev?id=123"))
                .setPackage("com.instagram.android");
        int rc1 = atm.bridgeStartAbility(instaPlay, null, 0);
        check(rc1 == ActivityManager.START_INTENT_NOT_RESOLVED,
                "unresolved pkg-scoped ACTION_VIEW must return START_INTENT_NOT_RESOLVED, got " + rc1);
        check(AtmR5mProd.START_CALLS == 0, "must NOT send unconstrained OH Want for unresolved pkg");

        // 4b. Resolved pkg-scoped market:// vending still succeeds (r5l #586)
        AtmR5mProd.START_CALLS = 0;
        Intent vendingMarket = new Intent(Intent.ACTION_VIEW,
                Uri.parse("market://details?id=com.hangseng.rbmobile"))
                .setPackage("com.android.vending");
        int rc2 = atm.bridgeStartAbility(vendingMarket, null, 0);
        check(rc2 == ActivityManager.START_SUCCESS && AtmR5mProd.START_CALLS == 1,
                "resolved vending market:// still starts");
        check("com.android.vending".equals(AtmR5mProd.LAST_WANT.bundleName), "vending explicit bundle");

        // 4c. Unscoped implicit ACTION_VIEW (no setPackage) still reaches OH startFromWant
        AtmR5mProd.START_CALLS = 0;
        Intent plainView = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com"));
        int rc3 = atm.bridgeStartAbility(plainView, null, 0);
        check(rc3 == ActivityManager.START_SUCCESS && AtmR5mProd.START_CALLS == 1,
                "unscoped implicit ACTION_VIEW still starts");

        // 4d. OHOS system packages (com.ohos.*, ohos.*) are NOT rejected by Android-pkg guard
        AtmR5mProd.START_CALLS = 0;
        Intent ohPkg = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com"))
                .setPackage("com.ohos.settings");
        int rc4 = atm.bridgeStartAbility(ohPkg, null, 0);
        check(rc4 == ActivityManager.START_SUCCESS && AtmR5mProd.START_CALLS == 1,
                "com.ohos.* package still reaches OH AMS");

        AtmR5mProd.START_CALLS = 0;
        Intent ohBrowser = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com"))
                .setPackage("ohos.samples.browser1");
        int rc5 = atm.bridgeStartAbility(ohBrowser, null, 0);
        check(rc5 == ActivityManager.START_SUCCESS && AtmR5mProd.START_CALLS == 1,
                "ohos.* package still reaches OH AMS");

        System.out.println("R5M_JAVA_OK");
    }
}
"""
        )

        java_files = sorted(str(p) for p in base.rglob("*.java"))
        jc = subprocess.run(
            [str(jdk_bin / "javac"), "--release", "17", "-d", str(base)] + java_files,
            capture_output=True,
            text=True,
        )
        if jc.returncode != 0:
            return False, f"java javac failed:\n{jc.stderr}"
        run = subprocess.run(
            [str(jdk_bin / "java"), "-cp", str(base), "adapter.activity.R5mJavaDriver"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        out = (run.stdout + run.stderr).strip()
        return (run.returncode == 0 and "R5M_JAVA_OK" in out), out


def run_all(srcs: dict[str, str], jdk_bin: Path, cxx: str, group: str | None = None) -> tuple[bool, str]:
    if group in (None, "anw"):
        ok, out = run_anw_test(srcs[ANW_REL], cxx)
        if not ok:
            return False, f"[anw] {out}"
    if group in (None, "subproc"):
        ok, out = run_subproc_test(
            srcs[SP_JNI_REL], srcs[ASA_CPP_REL], srcs[SPM_JAVA_REL], srcs[ASB_JAVA_REL], jdk_bin, cxx
        )
        if not ok:
            return False, f"[subproc] {out}"
    if group in (None, "java"):
        ok, out = run_java_watchdog_and_atm_test(
            srcs[ASB_JAVA_REL], srcs[ABSB_JAVA_REL], srcs[ATM_JAVA_REL], jdk_bin
        )
        if not ok:
            return False, f"[java] {out}"
    return True, "R5M_ALL_OK"


MUTANTS = [
    ("M1_anw_drop_41211000_remap", "anw", ANW_REL,
     "if (rc == kOhGsErrorConsumerDisconnected) {",
     "if (false && rc == kOhGsErrorConsumerDisconnected) {"),
    ("M2_anw_swallow_all_errors", "anw", ANW_REL,
     "if (rc == kOhGsErrorConsumerDisconnected) {",
     "if (rc != 0) {"),
    ("M3_anw_wrong_error_code", "anw", ANW_REL,
     "constexpr int32_t kOhGsErrorConsumerDisconnected = 41211000;",
     "constexpr int32_t kOhGsErrorConsumerDisconnected = 41211001;"),
    ("M4_subproc_pdeathsig_sigterm", "subproc", SP_JNI_REL,
     "(void)prctl(PR_SET_PDEATHSIG, SIGKILL);",
     "(void)prctl(PR_SET_PDEATHSIG, SIGTERM);"),
    ("M5_app_sched_drop_terminate_children", "subproc", ASA_CPP_REL,
     'if (stopChildren != nullptr) env->CallStaticVoidMethod(subProcType, stopChildren);',
     '// mutated: dropped terminateAllChildren'),
    ("M6_mgr_terminate_uses_sigterm", "subproc", SPM_JAVA_REL,
     "int krc = nativeKillProcess(pid, SIGKILL);",
     "int krc = nativeKillProcess(pid, SIGTERM);"),
    ("M7_mgr_drop_pending_listener_close", "subproc", SPM_JAVA_REL,
     "pending.close();",
     "// mutated: dropped pending.close();"),
    ("M8_asb_drop_heavy_bind_active_check", "java", ASB_JAVA_REL,
     "if (sHeavyBindActive.get() > 0) return true;",
     "if (false && sHeavyBindActive.get() > 0) return true;"),
    ("M9_asb_drop_heavy_bind_flush_timestamp", "java", ASB_JAVA_REL,
     "if (heavyBind) {\n                        sFgNotifyWatchdogFlushedAtNs.getAndSet(System.nanoTime());\n                    }",
     "if (false && heavyBind) {\n                        sFgNotifyWatchdogFlushedAtNs.getAndSet(System.nanoTime());\n                    }"),
    ("M10_atm_drop_pkg_unresolved_guard", "java", ATM_JAVA_REL,
     'if (!explicit && hasExplicitPkg\n                && !(explicitPkg.startsWith("com.ohos.") || explicitPkg.startsWith("ohos."))) {',
     'if (false && !explicit && hasExplicitPkg) {'),
    ("M11_atm_block_com_ohos_pkg", "java", ATM_JAVA_REL,
     '!(explicitPkg.startsWith("com.ohos.") || explicitPkg.startsWith("ohos."))',
     "true"),
    ("M12_atm_return_aborted_instead_of_not_resolved", "java", ATM_JAVA_REL,
     "                    + \" unresolved -> START_INTENT_NOT_RESOLVED\");\n            return ActivityManager.START_INTENT_NOT_RESOLVED;",
     "                    + \" unresolved -> START_INTENT_NOT_RESOLVED\");\n            return ActivityManager.START_ABORTED;"),
]


def main() -> int:
    jdk_bin = hostreq.jdk_bin(__file__)
    cxx = shutil.which("g++") or shutil.which("c++")
    if not cxx:
        hostreq.skip("host_r5m_test", "C++ compiler required")

    all_rels = (ANW_REL, SP_JNI_REL, ASA_CPP_REL, SPM_JAVA_REL, ASB_JAVA_REL, ABSB_JAVA_REL, ATM_JAVA_REL)
    base_srcs = {rel: (ROOT / rel).read_text() for rel in all_rels}

    ok, out = run_all(base_srcs, jdk_bin, cxx)
    if not ok:
        print(f"BASELINE FAILED:\n{out}", file=sys.stderr)
        return 1
    print(f"BASELINE PASS: {out}")

    if "--selftest-mutations" in sys.argv:
        killed = 0
        for name, group, rel, old, new in MUTANTS:
            srcs = dict(base_srcs)
            if old not in srcs[rel]:
                print(f"MUTANT ANCHOR MISSING: {name} in {rel}", file=sys.stderr)
                return 2
            srcs[rel] = srcs[rel].replace(old, new, 1)
            m_ok, _ = run_all(srcs, jdk_bin, cxx, group=group)
            if m_ok:
                print(f"MUTANT SURVIVED: {name}", file=sys.stderr)
                return 3
            killed += 1
            print(f"  killed {name}")
        print(f"MUTATION SELF-TEST PASS: {killed}/{len(MUTANTS)} killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
