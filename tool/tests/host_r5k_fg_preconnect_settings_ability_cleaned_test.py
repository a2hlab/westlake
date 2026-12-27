#!/usr/bin/env python3
"""Host regression + mutation tests for Westlake r5k (Route B):

1. ActivityClientControllerAdapter + WindowSessionAdapter heavy cold-start
   watchdog preconnect (`#410 Top Girl`, `#430 Last Z` — wsErr=1005 / code 29189):
   - ActivityClientControllerAdapter constructor wires sFgWatchdogPreconnector to
     WindowSessionAdapter::ensureSessionForegroundForStart.
   - ackOhForegroundFromWatchdog() invokes sFgWatchdogPreconnector BEFORE
     nativeAbilityTransitionDone(FOREGROUND), ensuring SceneBoard transitions
     the main ISession from STATE_DISCONNECT -> STATE_FOREGROUND before the
     ~5s unconnected timeout.
   - WindowSessionAdapter serializes main-window addToDisplay() and
     ensureSessionForegroundForStart() under sMainConnectLock so off-main
     OH-FgWatchdog and main-thread addToDisplay() can never double-connect
     connectMainSession (wsErr=14), while non-main windows stay unlocked.
   - WindowSessionAdapter.applySystemBarRequest(..., "add-reuse") resolves and
     pushes Activity orientation via nativeUpdateSessionOrientation() when
     reusing a preconnected session (so landscape Unity games rotate cleanly).

2. IntentWantConverter.applyExplicitTarget (`#413 The Weather Channel`):
   - Routes LOCATION_SOURCE_SETTINGS and sister Android Settings sub-pages
     explicitly to com.ohos.settings / com.ohos.settings.MainAbility (action=null)
     while preserving SETTINGS, APPLICATION_DETAILS_SETTINGS, and ACTION_MAP
     routes (WIRELESS_SETTINGS / WIFI_SETTINGS).

3. AppSchedulerBridge.nativeOnScheduleCleanAbility (`#394 Garena`):
   - Calls nativeAbilityCleaned(ohTokenAddr) on all completed clean paths:
     (a) already-destroying normal finish() teardown (so OHOS AppMgr releases
         the exiting process and retires its D2 socket immediately instead of
         stalling ~1.4s on TERMINATE_ABILITY_TIMEOUT while the replacement PID
         collides on GmsProviderRuntime.publish),
     (b) missing/already-removed token,
     (c) recents-delete DestroyActivityItem main-looper teardown.

Extracts real production slices from all four Java files, compiles with javac,
runs behavioral + concurrency tests, and kills 10/10 targeted mutants.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC_REL = "src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"
IWC_REL = "src/framework/app-bridge/activity/java/IntentWantConverter.java"
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"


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


def run_case(acc_src: str, wsa_src: str, iwc_src: str, asb_src: str) -> tuple[bool, str]:
    acc_ctor = extract_method(acc_src, "    public ActivityClientControllerAdapter()")
    acc_watchdog = extract_slice(
        acc_src,
        "    static final int OH_STATE_FOREGROUND   = 9;",
        "    // G2.14ah reportOnCreateDone",
    ).replace(
        "private static native int nativeAbilityTransitionDone(long ohTokenAddr, int ohState);",
        "static int nativeAbilityTransitionDone(long ohTokenAddr, int ohState) {\n"
        "        EVENTS.add(\"transition:\" + Long.toHexString(ohTokenAddr) + \":\" + ohState);\n"
        "        return 0;\n"
        "    }",
    )

    wsa_add = extract_method(wsa_src, "    public int addToDisplay(")
    wsa_ensure = extract_method(wsa_src, "    public static int ensureSessionForegroundForStart(")
    wsa_bars = extract_method(wsa_src, "    private void applySystemBarRequest(").replace(
        "private void applySystemBarRequest(", "public void applySystemBarRequest("
    )
    wsa_lock_decl = extract_slice(
        wsa_src,
        "    private static final Object sMainConnectLock =",
        "    private static final java.util.concurrent.ConcurrentHashMap<Long, Object>",
    )

    iwc_explicit = extract_method(iwc_src, "    private static void applyExplicitTarget(").replace(
        "private static void applyExplicitTarget(", "public static void applyExplicitTarget("
    )
    asb_clean = extract_method(asb_src, "    public static void nativeOnScheduleCleanAbility(")

    files = {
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
        "adapter/core/OhTokenRegistry.java": """
package adapter.core;
import android.os.IBinder;
import java.util.*;
import java.util.concurrent.*;
public final class OhTokenRegistry {
    public static final Map<Long, IBinder> OH_TO_ACT = new ConcurrentHashMap<>();
    public static final Map<IBinder, Long> ACT_TO_OH = new ConcurrentHashMap<>();
    public static final Set<IBinder> DESTROYING = ConcurrentHashMap.newKeySet();
    public static final Set<Long> FAILED = ConcurrentHashMap.newKeySet();
    public static final Map<IBinder, Integer> MAIN_SESSIONS = new ConcurrentHashMap<>();
    public static final List<Long> REMOVED = Collections.synchronizedList(new ArrayList<>());
    public static void reset() {
        OH_TO_ACT.clear(); ACT_TO_OH.clear(); DESTROYING.clear();
        FAILED.clear(); MAIN_SESSIONS.clear(); REMOVED.clear();
    }
    public static void bind(long oh, IBinder tok) { OH_TO_ACT.put(oh, tok); ACT_TO_OH.put(tok, oh); }
    public static IBinder findByOhToken(long oh) { return OH_TO_ACT.get(oh); }
    public static Long findOhToken(IBinder tok) { return ACT_TO_OH.get(tok); }
    public static boolean isDestroying(IBinder tok) { return tok != null && DESTROYING.contains(tok); }
    public static void markDestroying(IBinder tok) { if (tok != null) DESTROYING.add(tok); }
    public static boolean isLaunchFailed(long oh) { return FAILED.contains(oh); }
    public static int getMainSessionId(IBinder tok) { Integer v = MAIN_SESSIONS.get(tok); return v == null ? -1 : v; }
    public static void setMainSessionId(IBinder tok, int id) { MAIN_SESSIONS.put(tok, id); }
    public static void removeByOhToken(long oh) {
        REMOVED.add(oh);
        IBinder t = OH_TO_ACT.remove(oh);
        if (t != null) ACT_TO_OH.remove(t);
    }
}
""",
        "android/os/IBinder.java": "package android.os; public interface IBinder {}",
        "android/os/Binder.java": "package android.os; public class Binder implements IBinder {}",
        "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception {}",
        "android/os/SystemClock.java": "package android.os; public final class SystemClock { public static long uptimeMillis() { return System.currentTimeMillis(); } }",
        "android/os/Looper.java": "package android.os; public final class Looper { private static final Looper M = new Looper(); public static Looper getMainLooper() { return M; } }",
        "android/os/Handler.java": """
package android.os;
import java.util.*;
public class Handler {
    public static final List<Runnable> POSTED = Collections.synchronizedList(new ArrayList<>());
    public Handler(Looper l) {}
    public boolean post(Runnable r) { POSTED.add(r); return true; }
    public static void drain() {
        List<Runnable> copy = new ArrayList<>(POSTED);
        POSTED.clear();
        for (Runnable r : copy) r.run();
    }
}
""",
        "android/net/Uri.java": """
package android.net;
public final class Uri {
    private final String raw;
    public Uri(String raw) { this.raw = raw; }
    public String getScheme() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(0, i) : null; }
    public String getSchemeSpecificPart() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(i + 1) : raw; }
    @Override public String toString() { return raw; }
}
""",
        "android/content/ComponentName.java": """
package android.content;
public final class ComponentName {
    private final String pkg, cls;
    public ComponentName(String p, String c) { this.pkg = p; this.cls = c; }
    public String getClassName() { return cls; }
}
""",
        "android/content/Intent.java": """
package android.content;
import android.net.Uri;
public class Intent {
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT";
    public static final String ACTION_CREATE_DOCUMENT = "android.intent.action.CREATE_DOCUMENT";
    private final String action;
    private final Uri data;
    public Intent(String action) { this(action, null); }
    public Intent(String action, Uri data) { this.action = action; this.data = data; }
    public String getAction() { return action; }
    public String getPackage() { return null; }
    public Uri getData() { return data; }
}
""",
        "android/content/pm/ActivityInfo.java": """
package android.content.pm;
public final class ActivityInfo {
    public static final int SCREEN_ORIENTATION_UNSPECIFIED = -1;
    public static final int SCREEN_ORIENTATION_LANDSCAPE = 0;
    public static final int SCREEN_ORIENTATION_SENSOR_LANDSCAPE = 6;
}
""",
        "android/app/Activity.java": """
package android.app;
import android.content.ComponentName;
public class Activity {
    private final ComponentName cn;
    public Activity(String pkg, String cls) { this.cn = new ComponentName(pkg, cls); }
    public ComponentName getComponentName() { return cn; }
}
""",
        "android/app/IApplicationThread.java": """
package android.app;
import android.app.servertransaction.ClientTransaction;
public interface IApplicationThread {
    void scheduleTransaction(ClientTransaction tx);
}
""",
        "android/app/servertransaction/DestroyActivityItem.java": """
package android.app.servertransaction;
import android.os.IBinder;
public final class DestroyActivityItem {
    public final IBinder token;
    public final boolean finished;
    public DestroyActivityItem(IBinder t, boolean f) { this.token = t; this.finished = f; }
}
""",
        "android/app/servertransaction/ClientTransaction.java": """
package android.app.servertransaction;
import android.app.IApplicationThread;
import java.util.*;
public final class ClientTransaction {
    public final List<Object> items = new ArrayList<>();
    public ClientTransaction(IApplicationThread t) {}
    public void addTransactionItem(Object item) { items.add(item); }
}
""",
        "android/app/ActivityThread.java": """
package android.app;
import android.app.servertransaction.ClientTransaction;
import android.os.IBinder;
import java.util.*;
import java.util.concurrent.*;
public class ActivityThread {
    public static final List<ClientTransaction> SCHEDULED = Collections.synchronizedList(new ArrayList<>());
    public static final Map<IBinder, Activity> ACTIVITIES = new ConcurrentHashMap<>();
    private static final ActivityThread INST = new ActivityThread();
    private final IApplicationThread appThread = tx -> SCHEDULED.add(tx);
    public static String currentPackageName() { return "com.example.game"; }
    public static ActivityThread currentActivityThread() { return INST; }
    public IApplicationThread getApplicationThread() { return appThread; }
    public Activity getActivity(IBinder tok) { return ACTIVITIES.get(tok); }
}
""",
        "android/view/IWindow.java": "package android.view; import android.os.IBinder; public interface IWindow { IBinder asBinder(); }",
        "android/view/InputChannel.java": "package android.view; public class InputChannel {}",
        "android/view/WindowRelayoutResult.java": "package android.view; public class WindowRelayoutResult {}",
        "android/view/WindowManagerGlobal.java": "package android.view; public final class WindowManagerGlobal { public static final int ADD_OKAY = 0; }",
        "android/view/WindowInsets.java": """
package android.view;
public final class WindowInsets {
    public static final class Type {
        public static int statusBars() { return 1; }
        public static int navigationBars() { return 2; }
    }
}
""",
        "android/view/WindowManager.java": """
package android.view;
import android.os.IBinder;
public final class WindowManager {
    public static final class LayoutParams {
        public static final int TYPE_BASE_APPLICATION = 1;
        public static final int TYPE_APPLICATION = 2;
        public static final int TYPE_APPLICATION_PANEL = 1000;
        public int type;
        public IBinder token;
        public LayoutParams(int type, IBinder token) { this.type = type; this.token = token; }
    }
}
""",
        "adapter/activity/TaskRecord.java": """
package adapter.activity;
public final class TaskRecord {
    public boolean inProcess;
    public int resolveTaskId() { return 1; }
}
""",
        "adapter/activity/AdapterTaskManager.java": """
package adapter.activity;
import android.os.IBinder;
import java.util.concurrent.*;
public final class AdapterTaskManager {
    private static final AdapterTaskManager INST = new AdapterTaskManager();
    public static final ConcurrentHashMap<IBinder, Integer> TASK_SESSIONS = new ConcurrentHashMap<>();
    public static final ConcurrentHashMap<IBinder, TaskRecord> TASKS = new ConcurrentHashMap<>();
    public static AdapterTaskManager getInstance() { return INST; }
    public int sessionIdOf(IBinder tok) { Integer v = TASK_SESSIONS.get(tok); return v == null ? -1 : v; }
    public TaskRecord taskOf(IBinder tok) { return TASKS.get(tok); }
    public static void reset() { TASK_SESSIONS.clear(); TASKS.clear(); }
}
""",
        "adapter/activity/TaskLifecycleDriver.java": """
package adapter.activity;
public final class TaskLifecycleDriver {
    private static final TaskLifecycleDriver INST = new TaskLifecycleDriver();
    public static TaskLifecycleDriver getInstance() { return INST; }
    public void onOhTransactionOnMain(TaskRecord t, int state, boolean isNewWant) {}
}
""",
        "adapter/activity/LifecycleAdapter.java": "package adapter.activity; public final class LifecycleAdapter { public static final int OH_STATE_INITIAL = 0; }",
        "adapter/activity/PendingOhLaunchGate.java": "package adapter.activity; import android.os.IBinder; public final class PendingOhLaunchGate { public static void destroyed(IBinder tok) {} }",
        "adapter/window/WindowCallbackBridge.java": """
package adapter.window;
import android.os.Binder;
import android.os.IBinder;
import java.util.*;
public final class WindowCallbackBridge {
    public static final class PreconnectPlaceholder extends Binder {}
    public static final Map<Integer, IBinder> REBIND_ORIGINS = new java.util.concurrent.ConcurrentHashMap<>();
    public static void rememberRebindOrigin(int sid, IBinder ph) { REBIND_ORIGINS.put(sid, ph); }
    public static void reset() { REBIND_ORIGINS.clear(); }
}
""",
        "adapter/activity/ActivityClientControllerAdapter.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import java.util.*;\n"
            "import java.util.concurrent.*;\n"
            "public final class ActivityClientControllerAdapter {\n"
            '    private static final String TAG = "AccR5k";\n'
            "    public static final CopyOnWriteArrayList<String> EVENTS = new CopyOnWriteArrayList<>();\n"
            "    public static void reset() {\n"
            "        EVENTS.clear(); sFgAckedCycle.clear(); sBgAckedCycle.clear();\n"
            "        sLatestOhTargetState.clear(); sFgWatchdogPreconnector = null;\n"
            "    }\n"
            + acc_ctor
            + "\n"
            + acc_watchdog
            + "\n}\n"
        ),
        "adapter/window/WindowSessionAdapter.java": (
            "package adapter.window;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.IBinder;\n"
            "import android.os.RemoteException;\n"
            "import android.view.*;\n"
            "import java.util.*;\n"
            "import java.util.concurrent.*;\n"
            "import java.util.concurrent.atomic.*;\n"
            "public final class WindowSessionAdapter {\n"
            '    private static final String TAG = "WsaR5k";\n'
            "    private static final long PRECONNECT_SESSION_WAIT_MS = 100L;\n"
            "    public static volatile WindowSessionAdapter sInstance = new WindowSessionAdapter();\n"
            "    public static final ConcurrentHashMap<Long, Integer> OH_TO_PID = new ConcurrentHashMap<>();\n"
            "    public static final ConcurrentHashMap<IBinder, Integer> ORIENTATIONS = new ConcurrentHashMap<>();\n"
            "    public static final ConcurrentHashMap<Long, Object> sSessionInfoSignals = new ConcurrentHashMap<>();\n"
            "    public static final CopyOnWriteArrayList<String> EVENTS = new CopyOnWriteArrayList<>();\n"
            "    public static final AtomicInteger NATIVE_CREATE_CALLS = new AtomicInteger(0);\n"
            "    public static final AtomicInteger CONCURRENT_CREATE_DETECTED = new AtomicInteger(0);\n"
            "    public static final AtomicBoolean IN_NATIVE_CREATE = new AtomicBoolean(false);\n"
            "    public static volatile long CREATE_DELAY_MS = 0L;\n"
            "    public static volatile boolean ADD_INNER_SEES_LOCK_HELD = false;\n"
            "    public static volatile CountDownLatch MAIN_IN_CREATE = null;\n"
            "    public static volatile CountDownLatch RELEASE_MAIN_CREATE = null;\n"
            "    public final ConcurrentHashMap<Integer, WindowSessionRecord> mBySession = new ConcurrentHashMap<>();\n"
            "    public final ConcurrentHashMap<IBinder, WindowSessionRecord> mByMainToken = new ConcurrentHashMap<>();\n"
            "    public static final class WindowSessionRecord {\n"
            "        public final int sessionId;\n"
            "        public IBinder activityToken;\n"
            "        public WindowSessionRecord(int sid, IBinder tok) { this.sessionId = sid; this.activityToken = tok; }\n"
            "    }\n"
            + wsa_lock_decl
            + "\n"
            "    public static void reset() {\n"
            "        sInstance = new WindowSessionAdapter();\n"
            "        OH_TO_PID.clear(); ORIENTATIONS.clear(); sPreconnectedSessions.clear();\n"
            "        sSessionInfoSignals.clear(); EVENTS.clear();\n"
            "        NATIVE_CREATE_CALLS.set(0); CONCURRENT_CREATE_DETECTED.set(0);\n"
            "        IN_NATIVE_CREATE.set(false); CREATE_DELAY_MS = 0L; ADD_INNER_SEES_LOCK_HELD = false;\n"
            "        MAIN_IN_CREATE = null; RELEASE_MAIN_CREATE = null;\n"
            "    }\n"
            "    static boolean isMainAppWindow(int t) {\n"
            "        return t == WindowManager.LayoutParams.TYPE_BASE_APPLICATION || t == WindowManager.LayoutParams.TYPE_APPLICATION;\n"
            "    }\n"
            "    WindowSessionRecord mainWindowRecordOf(IBinder tok) { return tok == null ? null : mByMainToken.get(tok); }\n"
            "    int[] getDefaultDisplaySize() { return new int[] { 1080, 2400 }; }\n"
            "    static int persistentIdForOhToken(long oh) { Integer p = OH_TO_PID.get(oh); return p == null ? 0 : p; }\n"
            "    static boolean isTaskWindowNotTop(WindowSessionRecord r) { return false; }\n"
            "    void attachPendingWindows(IBinder tok) {}\n"
            "    public static int resolveActivityOrientation(IBinder tok) {\n"
            "        Integer o = tok == null ? null : ORIENTATIONS.get(tok);\n"
            "        return o == null ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED : o;\n"
            "    }\n"
            "    static int nativeSetSystemBarEnable(int sid, boolean s, boolean n) {\n"
            "        EVENTS.add(\"bars:\" + sid + \":\" + s + \":\" + n); return 0;\n"
            "    }\n"
            "    static int nativeUpdateSessionOrientation(int sid, int orient) {\n"
            "        EVENTS.add(\"orient:\" + sid + \":\" + orient); return 0;\n"
            "    }\n"
            "    static int nativeShowWindow(int sid) {\n"
            "        EVENTS.add(\"show:\" + sid);\n"
            "        adapter.activity.ActivityClientControllerAdapter.EVENTS.add(\"show:\" + sid);\n"
            "        return 0;\n"
            "    }\n"
            "    static int[] nativeCreateSession(IBinder w, String b, String a, String m, String wn,\n"
            "            int wt, int ls, int width, int height, int orient, int flags, long oh, int parent) {\n"
            "        if (!IN_NATIVE_CREATE.compareAndSet(false, true)) CONCURRENT_CREATE_DETECTED.incrementAndGet();\n"
            "        try {\n"
            "            CountDownLatch inCreate = MAIN_IN_CREATE;\n"
            "            CountDownLatch release = RELEASE_MAIN_CREATE;\n"
            "            if (inCreate != null && release != null) {\n"
            "                inCreate.countDown();\n"
            "                try { release.await(2, TimeUnit.SECONDS); } catch (InterruptedException ignored) {}\n"
            "            }\n"
            "            if (CREATE_DELAY_MS > 0) { try { Thread.sleep(CREATE_DELAY_MS); } catch (InterruptedException ignored) {} }\n"
            "            int n = NATIVE_CREATE_CALLS.incrementAndGet();\n"
            "            int pid = persistentIdForOhToken(oh);\n"
            "            EVENTS.add(\"create:\" + pid + \":orient=\" + orient + \":call=\" + n);\n"
            "            adapter.activity.ActivityClientControllerAdapter.EVENTS.add(\"preconnect:\" + Long.toHexString(oh) + \":pid=\" + pid);\n"
            "            return new int[] { pid, 1, 0, width, height, 0 };\n"
            "        } finally { IN_NATIVE_CREATE.set(false); }\n"
            "    }\n"
            "    private int addToDisplayInner(IWindow window, WindowManager.LayoutParams attrs,\n"
            "            int viewVisibility, int layerStackId, int requestedVisibleTypes,\n"
            "            InputChannel outInputChannel, WindowRelayoutResult outResult) {\n"
            "        ADD_INNER_SEES_LOCK_HELD = Thread.holdsLock(sMainConnectLock);\n"
            "        if (attrs != null && isMainAppWindow(attrs.type) && attrs.token != null) {\n"
            "            Long oh = adapter.core.OhTokenRegistry.findOhToken(attrs.token);\n"
            "            Integer pre = oh != null ? sPreconnectedSessions.get(oh) : null;\n"
            "            if (pre != null && pre > 0) {\n"
            "                sPreconnectedSessions.remove(oh);\n"
            "                WindowSessionRecord r = new WindowSessionRecord(pre, attrs.token);\n"
            "                mBySession.put(pre, r);\n"
            "                mByMainToken.put(attrs.token, r);\n"
            "                applySystemBarRequest(pre, attrs.type, requestedVisibleTypes, \"add-reuse\");\n"
            "                EVENTS.add(\"reused:\" + pre);\n"
            "                return WindowManagerGlobal.ADD_OKAY;\n"
            "            }\n"
            "            int[] info = nativeCreateSession(window.asBinder(), \"pkg\", \"Act\", \"entry\", \"W\",\n"
            "                    attrs.type, layerStackId, 1080, 2400, resolveActivityOrientation(attrs.token),\n"
            "                    0, oh == null ? 0L : oh, -1);\n"
            "            WindowSessionRecord r = new WindowSessionRecord(info[0], attrs.token);\n"
            "            mBySession.put(info[0], r);\n"
            "            mByMainToken.put(attrs.token, r);\n"
            "            return WindowManagerGlobal.ADD_OKAY;\n"
            "        }\n"
            "        return WindowManagerGlobal.ADD_OKAY;\n"
            "    }\n"
            + wsa_add
            + "\n"
            + wsa_ensure
            + "\n"
            + wsa_bars
            + "\n}\n"
        ),
        "adapter/activity/IwcR5kProd.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.content.Intent;\n"
            "import android.net.Uri;\n"
            "public final class IwcR5kProd {\n"
            '    private static final String TAG = "IwcR5k";\n'
            '    private static final String OH_SETTINGS_BUNDLE = "com.ohos.settings";\n'
            '    private static final String OH_SETTINGS_APP_INFO_URI = "application_info_entry";\n'
            "    private static String mapPackageToBundleName(String p) { return p; }\n"
            "    public static final class WantParams {\n"
            "        public String bundleName, abilityName, action, uri;\n"
            "        public String[] ohParams;\n"
            "    }\n"
            + iwc_explicit
            + "\n}\n"
        ),
        "adapter/activity/AppSchedulerBridge.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.app.ActivityThread;\n"
            "import android.app.IApplicationThread;\n"
            "import android.app.servertransaction.ClientTransaction;\n"
            "import android.app.servertransaction.DestroyActivityItem;\n"
            "import android.os.Handler;\n"
            "import android.os.IBinder;\n"
            "import android.os.Looper;\n"
            "import java.util.*;\n"
            "public final class AppSchedulerBridge {\n"
            '    private static final String TAG = "AsbR5k";\n'
            "    public static final List<Long> CLEANED = Collections.synchronizedList(new ArrayList<>());\n"
            "    public static void reset() { CLEANED.clear(); }\n"
            "    public static void beginSessionInfoWait() {}\n"
            "    public static void endSessionInfoWait() {}\n"
            "    private static void clearLoadWatchdogState(long oh) {}\n"
            "    private static void nativeAbilityCleaned(long oh) { CLEANED.add(oh); }\n"
            + asb_clean
            + "\n}\n"
        ),
        "adapter/activity/DriverR5k.java": """
package adapter.activity;
import adapter.core.OhTokenRegistry;
import adapter.window.WindowCallbackBridge;
import adapter.window.WindowSessionAdapter;
import android.app.ActivityThread;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.net.Uri;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.view.IWindow;
import android.view.WindowManager;
import android.view.WindowRelayoutResult;
import java.util.concurrent.*;

public final class DriverR5k {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL_R5K: " + msg);
    }

    public static void main(String[] args) throws Exception {
        // === 1. Watchdog preconnect fires BEFORE AbilityTransitionDone(FOREGROUND) ===
        OhTokenRegistry.reset();
        AdapterTaskManager.reset();
        WindowCallbackBridge.reset();
        WindowSessionAdapter.reset();
        ActivityClientControllerAdapter.reset();

        // Constructor wires WindowSessionAdapter::ensureSessionForegroundForStart automatically
        new ActivityClientControllerAdapter();
        IBinder tok1 = new Binder();
        long oh1 = 0x1010L;
        OhTokenRegistry.bind(oh1, tok1);
        WindowSessionAdapter.OH_TO_PID.put(oh1, 208);

        ActivityClientControllerAdapter.ackOhForegroundFromWatchdog(oh1);
        int idxPre = -1, idxShow = -1, idxTrans = -1;
        for (int i = 0; i < ActivityClientControllerAdapter.EVENTS.size(); i++) {
            String ev = ActivityClientControllerAdapter.EVENTS.get(i);
            if (ev.equals("preconnect:1010:pid=208")) idxPre = i;
            if (ev.equals("show:208")) idxShow = i;
            if (ev.equals("transition:1010:9")) idxTrans = i;
        }
        check(idxPre >= 0 && idxShow > idxPre && idxTrans > idxShow,
                "watchdog must preconnect & show before FOREGROUND ack; got=" + ActivityClientControllerAdapter.EVENTS);
        check(WindowSessionAdapter.NATIVE_CREATE_CALLS.get() == 1, "preconnect created once");

        // Late main-thread addToDisplay reuses preconnected session & applies landscape orientation!
        WindowSessionAdapter.ORIENTATIONS.put(tok1, ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        IWindow win1 = () -> new Binder();
        WindowManager.LayoutParams lp1 = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.TYPE_BASE_APPLICATION, tok1);
        WindowSessionAdapter.sInstance.addToDisplay(win1, lp1, 0, 0, 3, null, new WindowRelayoutResult());
        check(WindowSessionAdapter.ADD_INNER_SEES_LOCK_HELD, "main addToDisplay must hold sMainConnectLock");
        check(WindowSessionAdapter.NATIVE_CREATE_CALLS.get() == 1, "reuse must NOT double-connect");
        check(WindowSessionAdapter.EVENTS.contains("reused:208"), "must reuse session 208");
        check(WindowSessionAdapter.EVENTS.contains("orient:208:6"),
                "reuse must push resolved landscape orientation; got=" + WindowSessionAdapter.EVENTS);

        // Non-main sub-window addToDisplay must NOT acquire sMainConnectLock
        WindowSessionAdapter.ADD_INNER_SEES_LOCK_HELD = true;
        WindowManager.LayoutParams lpSub = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.TYPE_APPLICATION_PANEL, tok1);
        WindowSessionAdapter.sInstance.addToDisplay(win1, lpSub, 0, 0, 0, null, new WindowRelayoutResult());
        check(!WindowSessionAdapter.ADD_INNER_SEES_LOCK_HELD, "sub-window must not hold sMainConnectLock");

        // === 2. Concurrency race: off-main watchdog vs main-thread addToDisplay ===
        OhTokenRegistry.reset();
        AdapterTaskManager.reset();
        WindowCallbackBridge.reset();
        WindowSessionAdapter.reset();
        ActivityClientControllerAdapter.reset();
        new ActivityClientControllerAdapter();

        IBinder tok2 = new Binder();
        long oh2 = 0x2020L;
        OhTokenRegistry.bind(oh2, tok2);
        WindowSessionAdapter.OH_TO_PID.put(oh2, 309);
        WindowSessionAdapter.ORIENTATIONS.put(tok2, ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        WindowSessionAdapter.CREATE_DELAY_MS = 40L;

        CountDownLatch startGate = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(2);
        Future<?> fWatchdog = pool.submit(() -> {
            try { startGate.await(); } catch (InterruptedException ignored) {}
            WindowSessionAdapter.ensureSessionForegroundForStart(oh2);
        });
        Future<?> fMain = pool.submit(() -> {
            try { startGate.await(); } catch (InterruptedException ignored) {}
            try {
                IWindow win2 = () -> new Binder();
                WindowManager.LayoutParams lp2 = new WindowManager.LayoutParams(
                        WindowManager.LayoutParams.TYPE_BASE_APPLICATION, tok2);
                WindowSessionAdapter.sInstance.addToDisplay(win2, lp2, 0, 0, 0, null, new WindowRelayoutResult());
            } catch (Exception e) { throw new RuntimeException(e); }
        });
        startGate.countDown();
        fWatchdog.get(5, TimeUnit.SECONDS);
        fMain.get(5, TimeUnit.SECONDS);
        pool.shutdown();
        check(WindowSessionAdapter.CONCURRENT_CREATE_DETECTED.get() == 0,
                "concurrent nativeCreateSession overlap detected!");
        check(WindowSessionAdapter.NATIVE_CREATE_CALLS.get() == 1,
                "must connect main session EXACTLY once under race; got=" + WindowSessionAdapter.NATIVE_CREATE_CALLS.get());

        // === 2b. Deterministic Order B: Main connects under lock while Watchdog passed unlocked check ===
        OhTokenRegistry.reset();
        AdapterTaskManager.reset();
        WindowCallbackBridge.reset();
        WindowSessionAdapter.reset();
        IBinder tok2b = new Binder();
        long oh2b = 0x202bL;
        OhTokenRegistry.bind(oh2b, tok2b);
        WindowSessionAdapter.OH_TO_PID.put(oh2b, 310);
        CountDownLatch mainInCreate = new CountDownLatch(1);
        CountDownLatch releaseMain = new CountDownLatch(1);
        WindowSessionAdapter.MAIN_IN_CREATE = mainInCreate;
        WindowSessionAdapter.RELEASE_MAIN_CREATE = releaseMain;
        ExecutorService pool2 = Executors.newFixedThreadPool(2);
        Future<?> fMain2 = pool2.submit(() -> {
            try {
                IWindow win2b = () -> new Binder();
                WindowManager.LayoutParams lp2b = new WindowManager.LayoutParams(
                        WindowManager.LayoutParams.TYPE_BASE_APPLICATION, tok2b);
                WindowSessionAdapter.sInstance.addToDisplay(win2b, lp2b, 0, 0, 0, null, new WindowRelayoutResult());
            } catch (Exception e) { throw new RuntimeException(e); }
        });
        check(mainInCreate.await(2, TimeUnit.SECONDS), "main entered nativeCreateSession under lock");
        Future<?> fWatchdog2 = pool2.submit(() -> WindowSessionAdapter.ensureSessionForegroundForStart(oh2b));
        Thread.sleep(40L);
        releaseMain.countDown();
        fMain2.get(5, TimeUnit.SECONDS);
        fWatchdog2.get(5, TimeUnit.SECONDS);
        pool2.shutdown();
        check(WindowSessionAdapter.CONCURRENT_CREATE_DETECTED.get() == 0,
                "order-B concurrent nativeCreateSession overlap detected!");
        check(WindowSessionAdapter.NATIVE_CREATE_CALLS.get() == 1,
                "order-B watchdog must recheck mainWindowRecordOf under lock and skip duplicate connect; got="
                        + WindowSessionAdapter.NATIVE_CREATE_CALLS.get());

        // === 3. IntentWantConverter LOCATION_SOURCE_SETTINGS & sister Settings routes ===
        for (String act : new String[] {
                "android.settings.LOCATION_SOURCE_SETTINGS",
                "android.settings.BLUETOOTH_SETTINGS",
                "android.settings.PRIVACY_SETTINGS",
                "android.settings.SECURITY_SETTINGS",
                "android.settings.APPLICATION_SETTINGS",
                "android.settings.DISPLAY_SETTINGS",
                "android.settings.DATE_SETTINGS",
                "android.settings.SOUND_SETTINGS",
                "android.settings.CHANNEL_NOTIFICATION_SETTINGS",
                "android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS",
                "android.settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
                "android.settings.ACCESSIBILITY_SETTINGS",
                "android.settings.MANAGE_DEFAULT_APPS_SETTINGS" }) {
            IwcR5kProd.WantParams wp = new IwcR5kProd.WantParams();
            wp.action = "stale.action";
            IwcR5kProd.applyExplicitTarget(new Intent(act), wp);
            check("com.ohos.settings".equals(wp.bundleName)
                    && "com.ohos.settings.MainAbility".equals(wp.abilityName)
                    && wp.action == null, "explicit-settings-" + act);
        }
        // Unmapped non-settings custom action must NOT be hijacked to OH Settings
        IwcR5kProd.WantParams wpOther = new IwcR5kProd.WantParams();
        IwcR5kProd.applyExplicitTarget(new Intent("com.example.CUSTOM_UNMAPPED"), wpOther);
        check(wpOther.bundleName == null, "unmapped action must stay null");

        // === 4. AppSchedulerBridge.nativeOnScheduleCleanAbility answers AbilityCleaned ===
        OhTokenRegistry.reset();
        AdapterTaskManager.reset();
        AppSchedulerBridge.reset();
        ActivityThread.SCHEDULED.clear();
        Handler.POSTED.clear();

        // 4a. Normal finish() teardown (isDestroying == true -> skip dup destroy, MUST answer AbilityCleaned!)
        IBinder tokFin = new Binder();
        long ohFin = 0x3030L;
        OhTokenRegistry.bind(ohFin, tokFin);
        OhTokenRegistry.markDestroying(tokFin);
        AppSchedulerBridge.nativeOnScheduleCleanAbility(null, ohFin, false);
        check(AppSchedulerBridge.CLEANED.contains(ohFin), "isDestroying clean MUST call nativeAbilityCleaned");
        check(OhTokenRegistry.REMOVED.contains(ohFin), "isDestroying clean must unlink OhTokenRegistry");
        check(Handler.POSTED.isEmpty(), "isDestroying clean must NOT dispatch duplicate DestroyActivityItem");

        // 4b. Unknown/already-removed token -> MUST still answer AbilityCleaned!
        long ohGone = 0x4040L;
        AppSchedulerBridge.nativeOnScheduleCleanAbility(null, ohGone, false);
        check(AppSchedulerBridge.CLEANED.contains(ohGone), "null-token clean MUST call nativeAbilityCleaned");

        // 4c. Recents-delete teardown -> dispatches DestroyActivityItem on main AND calls nativeAbilityCleaned!
        IBinder tokRec = new Binder();
        long ohRec = 0x5050L;
        OhTokenRegistry.bind(ohRec, tokRec);
        AppSchedulerBridge.nativeOnScheduleCleanAbility(null, ohRec, false);
        check(!AppSchedulerBridge.CLEANED.contains(ohRec), "recents clean waits for main DestroyActivityItem");
        Handler.drain();
        check(ActivityThread.SCHEDULED.size() == 1, "recents clean scheduled DestroyActivityItem");
        check(AppSchedulerBridge.CLEANED.contains(ohRec), "recents clean MUST call nativeAbilityCleaned after destroy");
        check(OhTokenRegistry.REMOVED.contains(ohRec), "recents clean must unlink OhTokenRegistry");

        System.out.println("PASS_R5K_ALL");
    }
}
""",
    }
    with tempfile.TemporaryDirectory(prefix="r5k-host-") as td:
        tdir = Path(td)
        paths = []
        for rel, content in files.items():
            p = tdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            paths.append(str(p))
        c = subprocess.run(["javac", "--release", "17", "-d", str(tdir), *paths], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}"
        r = subprocess.run(["java", "-cp", str(tdir), "adapter.activity.DriverR5k"], capture_output=True, text=True, timeout=20)
        out = (r.stdout + r.stderr).strip()
        return (r.returncode == 0 and "PASS_R5K_ALL" in out), out


MUTANTS = [
    ("R5K-M1_acc_ctor_skips_preconnect_wire", ACC_REL,
     "        sFgWatchdogPreconnector = adapter.window.WindowSessionAdapter::ensureSessionForegroundForStart;",
     "        // mutant: skipped preconnector wiring"),
    ("R5K-M2_acc_watchdog_skips_preconnect", ACC_REL,
     "                preconnect.accept(ohTokenAddr);",
     "                // mutant: skipped preconnect call"),
    ("R5K-M3_wsa_add_drops_main_connect_lock", WSA_REL,
     "            synchronized (sMainConnectLock) {\n                res = addToDisplayInner(",
     "            {\n                res = addToDisplayInner("),
    ("R5K-M4_wsa_ensure_drops_main_connect_lock", WSA_REL,
     "        synchronized (sMainConnectLock) {\n            // Re-check under sMainConnectLock",
     "        {\n            // Re-check under sMainConnectLock"),
    ("R5K-M5_wsa_ensure_skips_locked_recheck", WSA_REL,
     "            if (liveSelf != null && liveSelf.mainWindowRecordOf(activityToken) != null) {\n                return 0;\n            }",
     "            // mutant: skipped recheck under lock"),
    ("R5K-M6_wsa_reuse_skips_orientation_update", WSA_REL,
     '        if ("add-reuse".equals(when) && rec != null && rec.activityToken != null) {',
     '        if (false && "add-reuse".equals(when) && rec != null && rec.activityToken != null) {'),
    ("R5K-M7_iwc_drops_location_source_settings", IWC_REL,
     '                || "android.settings.LOCATION_SOURCE_SETTINGS".equals(a)',
     '                || "android.settings.NO_SUCH_LOCATION".equals(a)'),
    ("R5K-M8_asb_destroying_clean_drops_ability_cleaned", ASB_REL,
     '                AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: token already destroying -- skip dup, AbilityCleaned");\n'
     '                adapter.core.OhTokenRegistry.removeByOhToken(ohTokenAddr);\n'
     '                nativeAbilityCleaned(ohTokenAddr);',
     '                AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: token already destroying -- skip dup, AbilityCleaned");\n'
     '                adapter.core.OhTokenRegistry.removeByOhToken(ohTokenAddr);'),
    ("R5K-M9_asb_null_token_clean_drops_ability_cleaned", ASB_REL,
     '                AdapterLog.w(TAG, "nativeOnScheduleCleanAbility: no Android token for OH 0x"\n'
     '                        + Long.toHexString(ohTokenAddr) + " -- AbilityCleaned");\n'
     '                nativeAbilityCleaned(ohTokenAddr);',
     '                AdapterLog.w(TAG, "nativeOnScheduleCleanAbility: no Android token for OH 0x"\n'
     '                        + Long.toHexString(ohTokenAddr) + " -- AbilityCleaned");'),
    ("R5K-M10_asb_recents_clean_drops_ability_cleaned", ASB_REL,
     "                        adapter.core.OhTokenRegistry.removeByOhToken(fOhTokenAddr);\n"
     "                        nativeAbilityCleaned(fOhTokenAddr);",
     "                        adapter.core.OhTokenRegistry.removeByOhToken(fOhTokenAddr);"),
]


def main() -> int:
    srcs = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in (ACC_REL, WSA_REL, IWC_REL, ASB_REL)}
    ok, out = run_case(srcs[ACC_REL], srcs[WSA_REL], srcs[IWC_REL], srcs[ASB_REL])
    if not ok:
        print(f"[BASELINE FAIL]\n{out}", file=sys.stderr)
        return 1
    print(f"[BASELINE] PASS ({out})")

    killed = 0
    for name, rel, old, new in MUTANTS:
        cnt = srcs[rel].count(old)
        assert cnt == 1, f"{name}: anchor count={cnt} in {rel}"
        mut = dict(srcs)
        mut[rel] = mut[rel].replace(old, new, 1)
        m_ok, m_out = run_case(mut[ACC_REL], mut[WSA_REL], mut[IWC_REL], mut[ASB_REL])
        if m_ok:
            print(f"[MUTANT SURVIVED] {name}", file=sys.stderr)
            return 1
        killed += 1
        first_line = m_out.splitlines()[0] if m_out else "failed"
        print(f"[MUTANT KILLED] {name}: {first_line}")

    print(f"ALL PASS: baseline + {killed}/{len(MUTANTS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
