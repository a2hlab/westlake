#!/usr/bin/env python3
"""Host regression & mutation test for Westlake r5h fixes:

1. AppSchedulerBridge warm BG->FG notifyForegroundDeferred off-main-thread fallback watchdog
   (FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L, cancelled when main looper runs promptly).
2. AbilitySchedulerBridge + ActivityClientControllerAdapter off-main-thread 1200ms
   BACKGROUND_NEW watchdog (OH_BG_WATCHDOG_DELAY_MS = 1200L) with single-ack deduplication
   across reportBackgroundAckForToken / ohTransitionDoneForTask / ackOhBackgroundFromWatchdog.
3. ActivityTaskManagerAdapter:
   - ACTION_REQUEST_ROLE handled in tryHandleSystemDialogIntent with truthful RESULT_CANCELED
     instead of crashing with ActivityNotFoundException.
   - Implicit ACTION_VIEW http(s):// browser handoff rewritten to ohos.samples.browser1
     maps OH_CHECK_PERMISSION_FAILED (2097177) to START_ABORTED (AOSP BAL semantics),
     while preserving START_PERMISSION_DENIED for explicit / non-web starts.
4. WindowSessionAdapter.terminateUnconnectedSessionWithResult:
   - Reuses an already-connected mainSessionId in OhTokenRegistry when sPreconnectedSessions
     does not hold ohTokenAddr, avoiding duplicate connectMainSession (already connected).

Extracts real production slices from all five Java files, compiles with javac, runs
behavioral checks, and verifies 10/10 mutants are killed.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
ABSB_REL = "src/framework/app-bridge/activity/java/AbilitySchedulerBridge.java"
ACC_REL = "src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java"
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"


def extract_slice(src: str, start_marker: str, end_marker: str) -> str:
    s = src.find(start_marker)
    if s < 0:
        raise AssertionError(f"start marker not found: {start_marker!r}")
    e = src.find(end_marker, s)
    if e < 0:
        raise AssertionError(f"end marker not found: {end_marker!r}")
    return src[s:e]


def extract_method(src: str, sig: str) -> str:
    s = src.find(sig)
    if s < 0:
        raise AssertionError(f"method not found: {sig!r}")
    brace = src.find("{", s)
    if brace < 0:
        raise AssertionError(f"opening brace not found for {sig!r}")
    depth = 0
    i = brace
    in_str = False
    in_chr = False
    in_line_comment = False
    in_block_comment = False
    while i < len(src):
        ch = src[i]
        nxt = src[i + 1] if i + 1 < len(src) else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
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
                in_line_comment = True
                i += 2
                continue
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
                continue
            elif ch == '"':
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


COMMON_STUBS = {
    "adapter/core/AdapterLog.java": """
package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void d(String t, String m) {}
    public static void e(String t, String m) {}
    public static void e(String t, String m, Throwable e) {}
}
""",
    "android/os/Looper.java": """
package android.os;
public final class Looper {
    private static final Looper MAIN = new Looper();
    public static Looper getMainLooper() { return MAIN; }
}
""",
    "android/os/Handler.java": """
package android.os;
import java.util.*;
public class Handler {
    public static final List<Runnable> POSTED = Collections.synchronizedList(new ArrayList<>());
    public Handler(Looper l) {}
    public boolean post(Runnable r) { POSTED.add(r); return true; }
    public boolean postDelayed(Runnable r, long ms) { POSTED.add(r); return true; }
    public void removeCallbacks(Runnable r) { POSTED.remove(r); }
}
""",
    "android/os/IBinder.java": """
package android.os;
public interface IBinder {}
""",
    "android/os/Binder.java": """
package android.os;
public class Binder implements IBinder {}
""",
    "android/os/Bundle.java": """
package android.os;
public class Bundle {}
""",
    "android/os/SystemClock.java": """
package android.os;
public final class SystemClock {
    public static long uptimeMillis() { return 0L; }
}
""",
    "adapter/window/MainSessionForegroundResyncLogic.java": """
package adapter.window;
public final class MainSessionForegroundResyncLogic {
    public static void noteSessionClosed(int sessionId) {}
}
""",
    "android/net/Uri.java": """
package android.net;
public final class Uri {
    private final String raw;
    private Uri(String s) { this.raw = s; }
    public static Uri parse(String s) { return new Uri(s); }
    public String getScheme() {
        int i = raw.indexOf(':');
        return i > 0 ? raw.substring(0, i) : null;
    }
}
""",
    "android/content/ComponentName.java": """
package android.content;
public final class ComponentName {
    private final String pkg, cls;
    public ComponentName(String p, String c) { this.pkg = p; this.cls = c; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}
""",
    "android/content/Intent.java": """
package android.content;
import android.net.Uri;
public class Intent {
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String ACTION_CHOOSER = "android.intent.action.CHOOSER";
    public static final String EXTRA_INTENT = "android.intent.extra.INTENT";
    public static final String EXTRA_TITLE = "android.intent.extra.TITLE";
    private String action;
    private String pkg;
    private ComponentName component;
    private Uri data;
    public Intent() {}
    public Intent(String action) { this.action = action; }
    public Intent(String action, Uri data) { this.action = action; this.data = data; }
    public Intent(Intent o) { this.action = o.action; this.pkg = o.pkg; this.component = o.component; this.data = o.data; }
    public String getAction() { return action; }
    public String getPackage() { return pkg; }
    public Intent setPackage(String p) { this.pkg = p; return this; }
    public ComponentName getComponent() { return component; }
    public Intent setComponent(ComponentName c) { this.component = c; return this; }
    public Intent setClassName(String p, String c) { this.component = new ComponentName(p, c); return this; }
    public Uri getData() { return data; }
    public String getType() { return null; }
    public <T> T getParcelableExtra(String k) { return null; }
    public CharSequence getCharSequenceExtra(String k) { return null; }
}
""",
    "android/app/Activity.java": """
package android.app;
public class Activity {
    public static final int RESULT_CANCELED = 0;
    public static final int RESULT_OK = -1;
    public boolean isFinishing() { return false; }
    public boolean isDestroyed() { return false; }
}
""",
    "android/app/ActivityManager.java": """
package android.app;
public class ActivityManager {
    public static final int START_SUCCESS = 0;
    public static final int START_ABORTED = 102;
    public static final int START_CANCELED = -96;
    public static final int START_PERMISSION_DENIED = -94;
    public static final int START_INTENT_NOT_RESOLVED = -91;
    public static final int START_CLASS_NOT_FOUND = -92;
}
""",
    "android/app/ActivityThread.java": """
package android.app;
import android.content.Intent;
import android.os.IBinder;
import java.util.*;
public class ActivityThread {
    public static final List<String> SENT_RESULTS = Collections.synchronizedList(new ArrayList<>());
    private static final ActivityThread INST = new ActivityThread();
    public static ActivityThread currentActivityThread() { return INST; }
    public static android.content.pm.IPackageManager getPackageManager() { return null; }
    public Activity getActivity(IBinder tok) { return null; }
    public void sendActivityResult(IBinder tok, String who, int req, int resultCode, Intent data) {
        SENT_RESULTS.add(who + ":" + req + ":" + resultCode);
    }
}
""",
    "android/content/pm/IPackageManager.java": """
package android.content.pm;
import android.content.Intent;
import java.util.*;
public interface IPackageManager {
    ParceledListSlice<ResolveInfo> queryIntentActivities(Intent i, String t, long f, int u);
}
""",
    "android/content/pm/ParceledListSlice.java": """
package android.content.pm;
import java.util.*;
public class ParceledListSlice<T> {
    public List<T> getList() { return Collections.emptyList(); }
}
""",
    "android/content/pm/ResolveInfo.java": """
package android.content.pm;
public class ResolveInfo { public ActivityInfo activityInfo; }
""",
    "android/content/pm/ActivityInfo.java": """
package android.content.pm;
public class ActivityInfo {
    public String packageName;
    public String name;
    public static final int SCREEN_ORIENTATION_UNSPECIFIED = -1;
}
""",
    "android/app/AlertDialog.java": """
package android.app;
public class AlertDialog {
    public static class Builder {
        public Builder(Activity a) {}
        public Builder setTitle(String s) { return this; }
        public Builder setMessage(String s) { return this; }
        public Builder setPositiveButton(int id, Object l) { return this; }
        public void show() {}
    }
}
""",
    "android/view/WindowManager.java": """
package android.view;
public class WindowManager {
    public static class LayoutParams {
        public static final int TYPE_BASE_APPLICATION = 1;
    }
}
""",
    "android/R.java": """
package android;
public final class R {
    public static final class string { public static final int ok = 1; }
}
""",
    "adapter/core/OhTokenRegistry.java": """
package adapter.core;
import android.os.IBinder;
import java.util.*;
import java.util.concurrent.*;
public final class OhTokenRegistry {
    public static final Set<Long> FAILED_LAUNCHES = ConcurrentHashMap.newKeySet();
    public static final Map<Long, IBinder> OH_TO_ACT = new ConcurrentHashMap<>();
    public static final Map<IBinder, Long> ACT_TO_OH = new ConcurrentHashMap<>();
    public static final Map<IBinder, Integer> MAIN_SESSIONS = new ConcurrentHashMap<>();
    public static void reset() {
        FAILED_LAUNCHES.clear(); OH_TO_ACT.clear(); ACT_TO_OH.clear(); MAIN_SESSIONS.clear();
    }
    public static void bind(long oh, IBinder act) { OH_TO_ACT.put(oh, act); ACT_TO_OH.put(act, oh); }
    public static boolean isLaunchFailed(long oh) { return FAILED_LAUNCHES.contains(oh); }
    public static IBinder findByOhToken(long oh) { return OH_TO_ACT.get(oh); }
    public static Long findOhToken(IBinder act) { return ACT_TO_OH.get(act); }
    public static int getMainSessionId(IBinder act) { Integer v = MAIN_SESSIONS.get(act); return v == null ? -1 : v; }
    public static void setMainSessionId(IBinder act, int id) { MAIN_SESSIONS.put(act, id); }
    public static void runAfterLaunchComplete(long oh, Runnable r) {}
}
""",
    "adapter/activity/AdapterTaskManager.java": """
package adapter.activity;
import android.os.IBinder;
public final class AdapterTaskManager {
    private static final AdapterTaskManager INST = new AdapterTaskManager();
    public static AdapterTaskManager getInstance() { return INST; }
    public boolean isInProcess(IBinder tok) { return false; }
}
""",
    "adapter/activity/InProcessActivityStarter.java": """
package adapter.activity;
public final class InProcessActivityStarter {
    public static final int NOT_HANDLED = -999;
}
""",
    "adapter/activity/LifecycleAdapter.java": """
package adapter.activity;
import android.os.IBinder;
public final class LifecycleAdapter {
    public static IBinder getForegroundToken() { return null; }
}
""",
    "adapter/activity/AppSchedulerBridge.java": """
package adapter.activity;
public final class AppSchedulerBridge {
    static boolean wasFgNotifyWatchdogFlushedRecently(long windowMs) { return false; }
}
""",
    "adapter/window/WindowCallbackBridge.java": """
package adapter.window;
import java.util.*;
public final class WindowCallbackBridge {
    public static final List<Integer> CLEARED_REBINDS = Collections.synchronizedList(new ArrayList<>());
    public static void clearRebindForSession(int id) { CLEARED_REBINDS.add(id); }
}
""",
}


def build_asb_r5h(asb_src: str) -> str:
    if "static final long FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L;" not in asb_src:
        raise AssertionError("Production FG_NOTIFY_WATCHDOG_DELAY_MS must be 1750L")
    block = extract_slice(
        asb_src,
        "    private static final java.util.concurrent.atomic.AtomicInteger sPendingForegroundRecordId =",
        "    public static void endSessionInfoWait()",
    )
    block = block.replace("OH_LOAD_WATCHDOG_DELAY_MS = 2500L;", "OH_LOAD_WATCHDOG_DELAY_MS = 100L;")
    block = block.replace("HEAVY_BIND_FG_FLUSH_DELAY_MS = 50L;", "HEAVY_BIND_FG_FLUSH_DELAY_MS = 10L;")
    block = block.replace("FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L;", "FG_NOTIFY_WATCHDOG_DELAY_MS = 120L;")
    return (
        "package adapter.activity;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.os.Handler;\n"
        "import android.os.Looper;\n"
        "import java.util.concurrent.*;\n"
        "public final class AsbR5hProd {\n"
        '    static final String TAG = "AsbR5hProd";\n'
        "    public static final CopyOnWriteArrayList<Integer> fgFlushed = new CopyOnWriteArrayList<>();\n"
        "    static void reset() {\n"
        "        fgFlushed.clear(); cancelFgNotifyWatchdog();\n"
        "        sHeavyBindActive.set(0); sSessionInfoWaiters.set(0);\n"
        "        sPendingForegroundRecordId.set(Integer.MIN_VALUE);\n"
        "    }\n"
        "    private static void nativeAttachAbilityThread(long tok) {}\n"
        "    private static void probeLog(String s) {}\n"
        "    private static void nativeNotifyApplicationForegrounded(int recId) { fgFlushed.add(recId); }\n"
        + block
        + "\n}\n"
    )


def build_acc_r5h(acc_src: str) -> str:
    ack_block = extract_slice(
        acc_src,
        "    static final int OH_STATE_FOREGROUND   = 9;",
        "    // G2.14ah reportOnCreateDone",
    )
    ack_block = ack_block.replace(
        "private static native int nativeAbilityTransitionDone(long ohTokenAddr, int ohState);",
        "static int nativeAbilityTransitionDone(long ohTokenAddr, int ohState) {\n"
        "        TRANSITIONS.add(Long.toHexString(ohTokenAddr) + \":\" + ohState);\n"
        "        return 0;\n"
        "    }",
    )
    bg_method = extract_method(acc_src, "    static void reportBackgroundAckForToken(")
    task_method = extract_method(acc_src, "    static int ohTransitionDoneForTask(")
    return (
        "package adapter.activity;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.content.Intent;\n"
        "import android.os.IBinder;\n"
        "import java.util.*;\n"
        "import java.util.concurrent.*;\n"
        "public final class ActivityClientControllerAdapter {\n"
        '    static final String TAG = "AccR5hProd";\n'
        "    private static final ActivityClientControllerAdapter INST = new ActivityClientControllerAdapter();\n"
        "    public static ActivityClientControllerAdapter getInstance() { return INST; }\n"
        "    public boolean moveActivityTaskToBack(IBinder tok, boolean nonRoot) { return false; }\n"
        "    public static final CopyOnWriteArrayList<String> TRANSITIONS = new CopyOnWriteArrayList<>();\n"
        "    public static void reset() {\n"
        "        TRANSITIONS.clear(); sFgAckedCycle.clear(); sBgAckedCycle.clear(); sLatestOhTargetState.clear();\n"
        "    }\n"
        "    public static int terminateForTaskWithResult(long oh, int code, Intent data) { return 0; }\n"
        + ack_block
        + "\n"
        + bg_method
        + "\n"
        + task_method
        + "\n}\n"
    )


def build_absb_r5h(absb_src: str) -> str:
    if "static final long OH_BG_WATCHDOG_DELAY_MS = 1200L;" not in absb_src:
        raise AssertionError("Production OH_BG_WATCHDOG_DELAY_MS must be 1200L")
    block = extract_slice(
        absb_src,
        "    private static final long OH_FG_WATCHDOG_DELAY_MS = 1800L;",
        "        // 2026-05-25 1D: client-side mission population removed.",
    )
    block = block.replace("OH_FG_WATCHDOG_DELAY_MS = 1800L;", "OH_FG_WATCHDOG_DELAY_MS = 90L;")
    block = block.replace("OH_BG_WATCHDOG_DELAY_MS = 1200L;", "OH_BG_WATCHDOG_DELAY_MS = 80L;")
    return (
        "package adapter.activity;\n"
        "public final class AbsbR5hProd {\n"
        "    private static final int OH_ABILITY_STATE_INITIAL = 0;\n"
        "    private static final int OH_ABILITY_STATE_BACKGROUND_NEW = 6;\n"
        "    private static final int OH_ABILITY_STATE_FOREGROUND_NEW = 5;\n"
        "    private String mapLifecycleStateToItem(int s) { return \"\" + s; }\n"
        "    private void logBridged(String a, String b) {}\n"
        "    public static boolean hasPendingBgWatchdog(long tok) {\n"
        "        java.util.concurrent.ScheduledFuture<?> f = sBgWatchdogs.get(tok);\n"
        "        return f != null && !f.isCancelled() && !f.isDone();\n"
        "    }\n"
        "    public static void reset() {\n"
        "        sFgWatchdogs.values().forEach(f -> f.cancel(false)); sFgWatchdogs.clear();\n"
        "        sBgWatchdogs.values().forEach(f -> f.cancel(false)); sBgWatchdogs.clear();\n"
        "    }\n"
        + block
        + "\n    }\n}\n"
    )


def build_atm_r5h(atm_src: str) -> str:
    sys_dialog = extract_method(atm_src, "    private int tryHandleSystemDialogIntent(")
    sys_dialog = sys_dialog.replace("private int tryHandleSystemDialogIntent(", "public int tryHandleSystemDialogIntent(")
    consts = extract_slice(
        atm_src,
        "    static final int OH_RESOLVE_ABILITY_ERR = 2097152;",
        "    static int mapStartResult(",
    )
    map_m = extract_method(atm_src, "    static int mapStartResult(")
    return (
        "package adapter.activity;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.app.ActivityManager;\n"
        "import android.content.ComponentName;\n"
        "import android.content.Intent;\n"
        "import android.os.Bundle;\n"
        "import android.os.IBinder;\n"
        "import java.util.*;\n"
        "public final class AtmR5hProd {\n"
        '    static final String TAG = "AtmR5hProd";\n'
        "    private void logBridged(String a, String b) {}\n"
        "    private static boolean isImplicitHomeIntent(Intent i) { return false; }\n"
        "    private static int tryStartInProcess(String a, Intent b, String c, IBinder d, String e, int f, Bundle g) { return InProcessActivityStarter.NOT_HANDLED; }\n"
        "    private int startViaOhForResult(String a, Intent b, IBinder c, String d, int e) { return 0; }\n"
        + sys_dialog
        + "\n"
        + consts
        + "\n"
        + map_m
        + "\n}\n"
    )


def build_wsa_r5h(wsa_src: str) -> str:
    term_m = extract_method(wsa_src, "    public static int terminateUnconnectedSessionWithResult(")
    return (
        "package adapter.window;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.os.IBinder;\n"
        "import java.util.*;\n"
        "import java.util.concurrent.*;\n"
        "public final class WsaR5hProd {\n"
        '    static final String TAG = "WsaR5hProd";\n'
        "    static final long HEADLESS_SESSION_WAIT_MS = 100L;\n"
        "    public static final ConcurrentHashMap<Long, Integer> sPreconnectedSessions = new ConcurrentHashMap<>();\n"
        "    static final ConcurrentHashMap<Long, PendingHeadlessTerminate> sPendingHeadlessTerminates = new ConcurrentHashMap<>();\n"
        "    public static final List<String> CALLS = Collections.synchronizedList(new ArrayList<>());\n"
        "    static final class PendingHeadlessTerminate {\n"
        "        Runnable fallbackTask;\n"
        "        PendingHeadlessTerminate(long oh, String b, String a, int c, android.content.Intent d) {}\n"
        "    }\n"
        "    public static void reset() { sPreconnectedSessions.clear(); sPendingHeadlessTerminates.clear(); CALLS.clear(); }\n"
        "    public static int persistentIdForOhToken(long oh) { return 634; }\n"
        "    static int nativeTerminateSession(int sid, int code) { CALLS.add(\"term:\" + sid + \":\" + code); return 0; }\n"
        "    static int terminateSessionWithResult(int sid, int code, android.content.Intent d) { CALLS.add(\"termRes:\" + sid + \":\" + code); return 0; }\n"
        "    static int executeUnconnectedTerminate(long oh, int pid, String b, String a, int code, android.content.Intent d) {\n"
        "        CALLS.add(\"execUnconn:\" + pid);\n"
        "        return -99;\n"
        "    }\n"
        + term_m
        + "\n}\n"
    )


DRIVER = r"""
package adapter.activity;
import adapter.core.OhTokenRegistry;
import adapter.window.WindowCallbackBridge;
import adapter.window.WsaR5hProd;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;

public final class R5hDriver {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        // === 1. AppSchedulerBridge warm BG->FG fg-notify fallback watchdog ===
        // 1a. Fast main looper runs first -> cancels fallback, single flush
        AsbR5hProd.reset();
        Handler.POSTED.clear();
        AsbR5hProd.notifyForegroundDeferred(101);
        check(Handler.POSTED.size() == 1, "warm-fg-posted-to-main");
        check(AsbR5hProd.fgFlushed.isEmpty(), "warm-fg-not-immediate");
        Handler.POSTED.remove(0).run();
        check(AsbR5hProd.fgFlushed.size() == 1 && AsbR5hProd.fgFlushed.get(0) == 101, "warm-fg-main-flushed");
        Thread.sleep(200L);
        check(AsbR5hProd.fgFlushed.size() == 1, "warm-fg-no-dup-after-watchdog-window");

        // 1b. Stalled main looper (Handler.POSTED NOT drained) -> off-main watchdog fires!
        AsbR5hProd.reset();
        Handler.POSTED.clear();
        AsbR5hProd.notifyForegroundDeferred(202);
        long deadline = System.currentTimeMillis() + 1000L;
        while (AsbR5hProd.fgFlushed.isEmpty() && System.currentTimeMillis() < deadline) {
            Thread.sleep(15L);
        }
        check(AsbR5hProd.fgFlushed.size() == 1 && AsbR5hProd.fgFlushed.get(0) == 202,
                "stalled-main-fg-watchdog-flushed");
        // Late main looper drain must NOT duplicate
        Handler.POSTED.remove(0).run();
        check(AsbR5hProd.fgFlushed.size() == 1, "late-main-no-dup-after-watchdog");

        // === 2. AbilitySchedulerBridge + ActivityClientControllerAdapter BG watchdog ===
        // 2a. Stalled main thread on BACKGROUND_NEW -> 80ms watchdog acks BACKGROUND=10 once
        OhTokenRegistry.reset();
        ActivityClientControllerAdapter.reset();
        AbsbR5hProd.reset();
        AbsbR5hProd absb = new AbsbR5hProd();
        IBinder tok1 = new Binder();
        OhTokenRegistry.bind(0x5001L, tok1);
        absb.onScheduleAbilityTransaction(0x5001L, "{}", 6 /* BACKGROUND_NEW */, false, 1, "pkg");
        deadline = System.currentTimeMillis() + 800L;
        while (ActivityClientControllerAdapter.TRANSITIONS.isEmpty() && System.currentTimeMillis() < deadline) {
            Thread.sleep(15L);
        }
        check(ActivityClientControllerAdapter.TRANSITIONS.size() == 1
                && ActivityClientControllerAdapter.TRANSITIONS.get(0).equals("5001:10"),
                "bg-watchdog-acked-once (got=" + ActivityClientControllerAdapter.TRANSITIONS + ")");
        // Subsequent late main-thread reportBackgroundAckForToken & ohTransitionDoneForTask dedup!
        ActivityClientControllerAdapter.reportBackgroundAckForToken(tok1);
        ActivityClientControllerAdapter.ohTransitionDoneForTask(0x5001L, 10);
        check(ActivityClientControllerAdapter.TRANSITIONS.size() == 1, "bg-late-main-deduped");

        // 2b. Fast BACKGROUND ack before watchdog -> watchdog does NOT duplicate
        ActivityClientControllerAdapter.reset();
        AbsbR5hProd.reset();
        absb.onScheduleAbilityTransaction(0x5002L, "{}", 6 /* BACKGROUND_NEW */, false, 1, "pkg");
        ActivityClientControllerAdapter.ohTransitionDoneForTask(0x5002L, 10);
        Thread.sleep(180L);
        check(ActivityClientControllerAdapter.TRANSITIONS.size() == 1
                && ActivityClientControllerAdapter.TRANSITIONS.get(0).equals("5002:10"),
                "bg-fast-ack-not-duplicated");

        // 2c. FOREGROUND_NEW cancels pending BG watchdog & clears BG cycle so next BG can ack again
        ActivityClientControllerAdapter.reset();
        AbsbR5hProd.reset();
        absb.onScheduleAbilityTransaction(0x5003L, "{}", 6 /* BACKGROUND_NEW */, false, 1, "pkg");
        absb.onScheduleAbilityTransaction(0x5003L, "{}", 5 /* FOREGROUND_NEW */, false, 1, "pkg");
        check(!AbsbR5hProd.hasPendingBgWatchdog(0x5003L), "fg-cancels-pending-bg-watchdog-future");
        Thread.sleep(160L);
        check(!ActivityClientControllerAdapter.TRANSITIONS.contains("5003:10"),
                "fg-cancels-pending-bg-watchdog");
        check(ActivityClientControllerAdapter.TRANSITIONS.contains("5003:9"),
                "fg-watchdog-still-works");

        // 2d. Failed launch never sends BG watchdog ack
        OhTokenRegistry.reset();
        ActivityClientControllerAdapter.reset();
        AbsbR5hProd.reset();
        OhTokenRegistry.FAILED_LAUNCHES.add(0x5004L);
        absb.onScheduleAbilityTransaction(0x5004L, "{}", 6 /* BACKGROUND_NEW */, false, 1, "pkg");
        Thread.sleep(160L);
        check(ActivityClientControllerAdapter.TRANSITIONS.isEmpty(), "failed-launch-skips-bg-watchdog");

        // === 3. ActivityTaskManagerAdapter: REQUEST_ROLE & implicit http(s) ACTION_VIEW 2097177 ===
        AtmR5hProd atm = new AtmR5hProd();
        Handler.POSTED.clear();
        ActivityThread.SENT_RESULTS.clear();
        IBinder caller = new Binder();
        Intent roleIntent = new Intent("android.app.role.action.REQUEST_ROLE")
                .setPackage("com.ohos.permissionmanager");
        int roleRc = atm.tryHandleSystemDialogIntent("gogolook.callgogolook2", roleIntent, null,
                caller, "whoscall", 42, null);
        check(roleRc == ActivityManager.START_SUCCESS, "request-role-start-success");
        check(Handler.POSTED.size() == 1, "request-role-posted-result");
        Handler.POSTED.remove(0).run();
        check(ActivityThread.SENT_RESULTS.size() == 1
                && ActivityThread.SENT_RESULTS.get(0).equals("whoscall:42:0"),
                "request-role-truthful-canceled");

        // Implicit ACTION_VIEW https:// + 2097177 -> START_ABORTED (no fatal SecurityException)
        Intent webIntent = new Intent(Intent.ACTION_VIEW, Uri.parse("https://id.nikkei.com/auth"));
        int webRc = AtmR5hProd.mapStartResult(AtmR5hProd.OH_CHECK_PERMISSION_FAILED, true, webIntent);
        check(webRc == ActivityManager.START_ABORTED, "implicit-https-view-2097177-aborted");
        Intent httpIntent = new Intent(Intent.ACTION_VIEW, Uri.parse("http://example.com"));
        check(AtmR5hProd.mapStartResult(AtmR5hProd.OH_CHECK_PERMISSION_FAILED, true, httpIntent)
                == ActivityManager.START_ABORTED, "implicit-http-view-2097177-aborted");

        // Explicit component OR explicit package OR non-http VIEW must KEEP START_PERMISSION_DENIED!
        Intent explicitWeb = new Intent(Intent.ACTION_VIEW, Uri.parse("https://id.nikkei.com/"))
                .setComponent(new ComponentName("com.other", "com.other.Act"));
        check(AtmR5hProd.mapStartResult(AtmR5hProd.OH_CHECK_PERMISSION_FAILED, true, explicitWeb)
                == ActivityManager.START_PERMISSION_DENIED, "explicit-component-keeps-perm-denied");
        Intent pkgWeb = new Intent(Intent.ACTION_VIEW, Uri.parse("https://id.nikkei.com/"))
                .setPackage("com.android.chrome");
        check(AtmR5hProd.mapStartResult(AtmR5hProd.OH_CHECK_PERMISSION_FAILED, true, pkgWeb)
                == ActivityManager.START_PERMISSION_DENIED, "explicit-pkg-keeps-perm-denied");
        Intent contentView = new Intent(Intent.ACTION_VIEW, Uri.parse("content://secret/1"));
        check(AtmR5hProd.mapStartResult(AtmR5hProd.OH_CHECK_PERMISSION_FAILED, true, contentView)
                == ActivityManager.START_PERMISSION_DENIED, "non-http-view-keeps-perm-denied");

        // === 4. WindowSessionAdapter.terminateUnconnectedSessionWithResult ===
        // Already-connected mainSessionId in OhTokenRegistry (not in sPreconnectedSessions)
        // must terminate directly without calling executeUnconnectedTerminate (nativeCreateSession).
        OhTokenRegistry.reset();
        WsaR5hProd.reset();
        WindowCallbackBridge.CLEARED_REBINDS.clear();
        IBinder pinAct = new Binder();
        OhTokenRegistry.bind(0x6001L, pinAct);
        OhTokenRegistry.setMainSessionId(pinAct, 634);
        int termRc = WsaR5hProd.terminateUnconnectedSessionWithResult(
                0x6001L, "com.pinterest", "HiddenActivity", Activity.RESULT_CANCELED, null);
        check(termRc == 0, "wsa-existing-main-terminated-ok");
        check(WsaR5hProd.CALLS.size() == 1 && WsaR5hProd.CALLS.get(0).equals("term:634:0"),
                "wsa-terminated-634-without-reconnect (got=" + WsaR5hProd.CALLS + ")");
        check(OhTokenRegistry.getMainSessionId(pinAct) == -1, "wsa-cleared-main-session-id");
        check(WindowCallbackBridge.CLEARED_REBINDS.contains(634), "wsa-cleared-rebind-634");

        // With resultData: uses terminateSessionWithResult
        OhTokenRegistry.reset();
        WsaR5hProd.reset();
        IBinder pinAct2 = new Binder();
        OhTokenRegistry.bind(0x6002L, pinAct2);
        OhTokenRegistry.setMainSessionId(pinAct2, 635);
        int termRc2 = WsaR5hProd.terminateUnconnectedSessionWithResult(
                0x6002L, "com.pinterest", "HiddenActivity", Activity.RESULT_OK, new Intent("res"));
        check(termRc2 == 0 && WsaR5hProd.CALLS.size() == 1
                && WsaR5hProd.CALLS.get(0).equals("termRes:635:-1"),
                "wsa-terminated-with-result");

        System.out.println("PASS r5h-all");
    }
}
"""

MUTANTS = [
    (
        "R5H-M1_asb_drops_fg_notify_watchdog",
        ASB_REL,
        "        java.util.concurrent.ScheduledFuture<?> fallback = sLoadWatchdogExec.schedule(() -> {\n"
        "            if (sPendingForegroundRecordId.compareAndSet(recordId, Integer.MIN_VALUE)) {\n"
        "                sFgNotifyWatchdogFlushedAtNs.set(System.nanoTime());\n"
        "                AdapterLog.i(TAG, \"[r5h] fg-notify watchdog fired: ApplicationForegrounded(recordId=\"\n"
        "                        + recordId + \")\");\n"
        "                nativeNotifyApplicationForegrounded(recordId);\n"
        "            }\n"
        "        }, FG_NOTIFY_WATCHDOG_DELAY_MS, java.util.concurrent.TimeUnit.MILLISECONDS);",
        "        java.util.concurrent.ScheduledFuture<?> fallback = null;",
    ),
    (
        "R5H-M2_asb_fg_notify_watchdog_dups_without_cas",
        ASB_REL,
        "            if (sPendingForegroundRecordId.compareAndSet(recordId, Integer.MIN_VALUE)) {\n"
        "                sFgNotifyWatchdogFlushedAtNs.set(System.nanoTime());\n"
        "                AdapterLog.i(TAG, \"[r5h] fg-notify watchdog fired: ApplicationForegrounded(recordId=\"\n"
        "                        + recordId + \")\");\n"
        "                nativeNotifyApplicationForegrounded(recordId);\n"
        "            }",
        "            if (true) {\n"
        "                nativeNotifyApplicationForegrounded(recordId);\n"
        "            }",
    ),
    (
        "R5H-M3_absb_skips_arm_bg_watchdog",
        ABSB_REL,
        "        } else if (targetState == OH_ABILITY_STATE_BACKGROUND_NEW) {\n"
        "            cancelFgWatchdog(tokenAddr);\n"
        "            armBgWatchdog(tokenAddr);",
        "        } else if (targetState == OH_ABILITY_STATE_BACKGROUND_NEW) {\n"
        "            cancelFgWatchdog(tokenAddr);",
    ),
    (
        "R5H-M4_absb_fg_does_not_cancel_bg_watchdog",
        ABSB_REL,
        "        if (targetState == OH_ABILITY_STATE_FOREGROUND_NEW) {\n"
        "            cancelBgWatchdog(tokenAddr);\n"
        "            armFgWatchdog(tokenAddr);",
        "        if (targetState == OH_ABILITY_STATE_FOREGROUND_NEW) {\n"
        "            armFgWatchdog(tokenAddr);",
    ),
    (
        "R5H-M5_acc_bg_watchdog_ignores_failed_launch",
        ACC_REL,
        "    static void ackOhBackgroundFromWatchdog(long ohTokenAddr) {\n"
        "        if (ohTokenAddr == 0L) return;\n"
        "        if (adapter.core.OhTokenRegistry.isLaunchFailed(ohTokenAddr)) return;",
        "    static void ackOhBackgroundFromWatchdog(long ohTokenAddr) {\n"
        "        if (ohTokenAddr == 0L) return;",
    ),
    (
        "R5H-M6_acc_report_bg_skips_dedup",
        ACC_REL,
        "            if (!tryClaimOhBgAck(ohAddr)) {\n"
        "                AdapterLog.i(TAG, \"reportBackgroundAckForToken: BACKGROUND already acked for token=0x\"\n"
        "                        + Long.toHexString(ohAddr));\n"
        "                return;\n"
        "            }",
        "            if (false) { return; }",
    ),
    (
        "R5H-M7_atm_drops_request_role_handling",
        ATM_REL,
        "        if (\"android.app.role.action.REQUEST_ROLE\".equals(action)\n"
        "                || (cn != null && \"com.android.vpndialogs\".equals(cn.getPackageName()))) {",
        "        if (cn != null && \"com.android.vpndialogs\".equals(cn.getPackageName())) {",
    ),
    (
        "R5H-M8_atm_drops_implicit_http_2097177_abort",
        ATM_REL,
        "        } else if (ohRc == OH_CHECK_PERMISSION_FAILED && isImplicitHttpViewIntent(intent)) {",
        "        } else if (false && ohRc == OH_CHECK_PERMISSION_FAILED && isImplicitHttpViewIntent(intent)) {",
    ),
    (
        "R5H-M9_atm_overbroad_http_ignores_explicit_component",
        ATM_REL,
        "        if (intent.getComponent() != null) return false;",
        "        if (false && intent.getComponent() != null) return false;",
    ),
    (
        "R5H-M10_wsa_skips_existing_main_session_terminate",
        WSA_REL,
        "        if (existingMainId > 0) {",
        "        if (false && existingMainId > 0) {",
    ),
]


def run_once(srcs: dict[str, str]) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="r5h_test_") as td:
        root = pathlib.Path(td)
        src_dir = root / "src"
        out_dir = root / "out"
        out_dir.mkdir()
        files = []
        for rel, content in COMMON_STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            files.append(str(p))

        generated = {
            "adapter/activity/AsbR5hProd.java": build_asb_r5h(srcs[ASB_REL]),
            "adapter/activity/ActivityClientControllerAdapter.java": build_acc_r5h(srcs[ACC_REL]),
            "adapter/activity/AbsbR5hProd.java": build_absb_r5h(srcs[ABSB_REL]),
            "adapter/activity/AtmR5hProd.java": build_atm_r5h(srcs[ATM_REL]),
            "adapter/window/WsaR5hProd.java": build_wsa_r5h(srcs[WSA_REL]),
            "adapter/activity/R5hDriver.java": DRIVER,
        }
        for rel, content in generated.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            files.append(str(p))

        c = subprocess.run(
            ["javac", "-d", str(out_dir)] + files,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}\n{c.stdout}"

        r = subprocess.run(
            ["java", "-cp", str(out_dir), "adapter.activity.R5hDriver"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        ok = r.returncode == 0 and "PASS r5h-all" in r.stdout
        return ok, (r.stdout + r.stderr).strip()


def main() -> int:
    base = {
        rel: (REPO / rel).read_text(encoding="utf-8")
        for rel in (ASB_REL, ABSB_REL, ACC_REL, ATM_REL, WSA_REL)
    }
    ok, out = run_once(base)
    if not ok:
        print(f"BASELINE FAILED:\n{out}", file=sys.stderr)
        return 1
    print(f"[BASELINE] PASS ({out})")

    survived = []
    for name, rel, target, repl in MUTANTS:
        if target not in base[rel]:
            print(f"[MUTANT ERROR] {name}: target not found in {rel}", file=sys.stderr)
            return 2
        mutated = dict(base)
        mutated[rel] = base[rel].replace(target, repl, 1)
        m_ok, m_out = run_once(mutated)
        if m_ok:
            print(f"[MUTANT SURVIVED] {name}")
            survived.append(name)
        else:
            first_line = m_out.splitlines()[0] if m_out else "failed"
            print(f"[MUTANT KILLED] {name}: {first_line[:110]}")

    if survived:
        print(f"FAILED: {len(survived)} mutant(s) survived: {survived}", file=sys.stderr)
        return 1
    print(f"ALL PASS: baseline + {len(MUTANTS)}/{len(MUTANTS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
