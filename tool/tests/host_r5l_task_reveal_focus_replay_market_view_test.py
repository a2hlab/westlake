#!/usr/bin/env python3
"""Host regression + mutation tests for Westlake r5l (Route B):

1. TaskLifecycleDriver.revealBelow() (`#527 PixAI`, `#553 Hypic`, `#598 MangoTV`):
   - When the top Activity finishes (awaitPause -> revealBelow) and immediately
     starts a new in-process Activity before activityPaused arrives, startInProcess
     pushes the new INITIALIZING record before continueStart() calls flushPending().
   - revealBelow() must NOT call showRecord() (sending a doomed ResumeActivityItem
     for an unlaunched Activity and mutating state out of INITIALIZING, which caused
     launchNow() to skip LaunchActivityItem and leave a phantom windowless top).
   - Instead revealBelow() arms drawWait on the unlaunched record, queues destroy of
     the finishing record after first frame, and defers launch to continueStart() ->
     launchNow(). Regular reveal of already-instantiated (STOPPED/PAUSED) and
     deferred records stays unchanged.

2. WindowSessionAdapter deferred focus replay (`#518 龍脈英雄`, `#589 Mahjong Club`):
   - When foreground requestFocusForOhToken() fails while the session is still
     hidden during warm BG->FG (e.g. OH_SceneSessionClient ret=8), record the
     sessionId in sPendingFocusSessions and replay nativeRequestFocus(sessionId)
     once immediately after nativeShowWindow(sessionId) == 0 succeeds in relayout /
     handleTaskWindowVisibility.
   - When requestFocusForOhToken() succeeds (rc == 0), sPendingFocusSessions is
     cleared and relayout does zero extra focus IPC.
   - Hide / destroy clears sPendingFocusSessions so a stale background request
     never fires later (R1/R5 focus contract preserved).

3. ActivityTaskManagerAdapter package-scoped implicit resolution & external VIEW
   BAL mapping (`#586 Hang Seng Personal Banking`):
   - bridgeStartAbility() resolves package-targeted implicit Intents (e.g.
     ACTION_VIEW market://details?id=... pkg=com.android.vending) via
     pm.resolveIntent() to their explicit (bundleName, abilityName) target instead
     of sending an empty-bundle implicit OH Want.
   - mapStartResult() maps OH_ERR_INVALID_CALLER (2097205) on external
     ACTION_VIEW market:// (pkg=null or com.android.vending) and implicit
     ACTION_VIEW http(s):// (component == null) to ActivityManager.START_ABORTED
     (mirroring AOSP BAL when a finishing/background Activity launches an external
     link), while strictly preserving START_PERMISSION_DENIED on explicit
     components, non-vending packages, content:// URIs, and non-VIEW actions.

Extracts real production slices from TaskLifecycleDriver.java,
WindowSessionAdapter.java, and ActivityTaskManagerAdapter.java, compiles with
javac, runs behavioral tests, and kills 10/10 targeted mutants.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TLD_REL = "src/framework/app-bridge/activity/java/TaskLifecycleDriver.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"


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


def run_case(tld_src: str, wsa_src: str, atm_src: str) -> tuple[bool, str]:
    # 1. TaskLifecycleDriver production methods
    tld_continue = extract_method(
        tld_src, "    private void continueStart(final TaskRecord task, final TaskActivityRecord rec)"
    ).replace("private void continueStart(", "public void continueStart(")
    tld_launch = extract_method(
        tld_src, "    private void launchNow(TaskRecord task, TaskActivityRecord rec, TaskActivityRecord prev)"
    )
    tld_reveal = extract_method(
        tld_src, "    private void revealBelow(TaskRecord task, TaskActivityRecord finishing)"
    ).replace("private void revealBelow(", "public void revealBelow(")
    tld_arm_dw = extract_method(
        tld_src, "    private void armDrawWait(TaskRecord task, TaskActivityRecord top)"
    )
    tld_complete_dw = extract_method(
        tld_src, "    private void completeDrawWait(TaskRecord task, String why)"
    ).replace("private void completeDrawWait(", "public void completeDrawWait(")
    tld_show = extract_method(
        tld_src, "    private boolean showRecord(TaskRecord task, TaskActivityRecord r, boolean isForward)"
    )
    tld_flush = extract_method(
        tld_src, "    private void flushPending(TaskRecord task)"
    )

    # 2. WindowSessionAdapter production methods + relayout show/hide slice
    wsa_req_sess = extract_method(wsa_src, "    public static void requestFocusForSession(int sessionId)")
    wsa_req_tok = extract_method(wsa_src, "    public static void requestFocusForOhToken(long ohTokenAddr)")
    wsa_resolve_sid = extract_method(wsa_src, "    private static int resolveMainSessionIdForOhToken(long ohTokenAddr)")
    wsa_replay = extract_method(wsa_src, "    private static void replayPendingFocusAfterShow(int sessionId)")
    wsa_task_vis = extract_method(
        wsa_src, "    private void handleTaskWindowVisibility(WindowSessionRecord rec, int viewVisibility)"
    ).replace("private void handleTaskWindowVisibility(", "public void handleTaskWindowVisibility(")
    wsa_destroy_task = extract_method(wsa_src, "    public static void destroyTaskSession(int sessionId)")
    wsa_flush_hides = extract_method(wsa_src, "    private void flushDeferredHides()").replace(
        "private void flushDeferredHides(", "public void flushDeferredHides("
    )
    wsa_relayout_vis = extract_slice(
        wsa_src,
        "        } else if (viewVisibility == android.view.View.VISIBLE) {\n"
        "            // A window only relayouts VISIBLE",
        "        // Input truth layer (ch8.7):",
    )
    # Verify remove() also clears sPendingFocusSessions
    wsa_remove_slice = extract_slice(
        wsa_src,
        "        if (rec.taskRootWindow) mTaskRootWindows.remove(windowBinder);",
        "        if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, \"OH session destroyed",
    )

    # 3. ActivityTaskManagerAdapter production methods
    atm_bridge = extract_method(
        atm_src, "    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags)"
    ).replace("private int bridgeStartAbility(", "public int bridgeStartAbility(")
    atm_http = extract_method(atm_src, "    static boolean isImplicitHttpViewIntent(Intent intent)")
    atm_ext = extract_method(atm_src, "    static boolean isExternalMarketOrHttpViewIntent(Intent intent)")
    atm_map = extract_method(atm_src, "    static int mapStartResult(int ohRc, boolean explicit, Intent intent)").replace(
        "static int mapStartResult(", "public static int mapStartResult("
    )

    with tempfile.TemporaryDirectory(prefix="r5l_test_") as td:
        base = Path(td)
        for d in (
            "android/os",
            "android/app",
            "android/net",
            "android/view",
            "android/content",
            "android/content/pm",
            "adapter/core",
            "adapter/activity",
            "adapter/window",
        ):
            (base / d).mkdir(parents=True, exist_ok=True)

        # ---- Android stubs ----
        (base / "android/os/IBinder.java").write_text("package android.os; public interface IBinder {}\n")
        (base / "android/os/Binder.java").write_text("package android.os; public class Binder implements IBinder {}\n")
        (base / "android/os/Bundle.java").write_text("package android.os; public class Bundle {}\n")
        (base / "android/os/Handler.java").write_text(
            "package android.os;\n"
            "public class Handler {\n"
            "    public void removeCallbacks(Runnable r) {}\n"
            "    public void postDelayed(Runnable r, long ms) {}\n"
            "}\n"
        )
        (base / "android/view/View.java").write_text(
            "package android.view;\n"
            "public class View {\n"
            "    public static final int VISIBLE = 0;\n"
            "    public static final int INVISIBLE = 4;\n"
            "    public static final int GONE = 8;\n"
            "}\n"
        )
        (base / "android/net/Uri.java").write_text(
            "package android.net;\n"
            "public class Uri {\n"
            "    private final String raw;\n"
            "    private Uri(String s) { this.raw = s; }\n"
            "    public static Uri parse(String s) { return new Uri(s); }\n"
            "    public String getScheme() {\n"
            "        int idx = raw.indexOf(':');\n"
            "        return idx > 0 ? raw.substring(0, idx) : null;\n"
            "    }\n"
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
            "import android.os.Bundle;\n"
            "public class Intent {\n"
            "    public static final String ACTION_VIEW = \"android.intent.action.VIEW\";\n"
            "    public static final String ACTION_MAIN = \"android.intent.action.MAIN\";\n"
            "    private String action;\n"
            "    private Uri data;\n"
            "    private String pkg;\n"
            "    private String type;\n"
            "    private ComponentName comp;\n"
            "    private Bundle extras;\n"
            "    public Intent(String a) { this.action = a; }\n"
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
            "package android.content.pm;\n"
            "public class ActivityInfo { public String packageName; public String name; }\n"
        )
        (base / "android/content/pm/ResolveInfo.java").write_text(
            "package android.content.pm;\n"
            "public class ResolveInfo { public ActivityInfo activityInfo; }\n"
        )
        (base / "android/content/pm/IPackageManager.java").write_text(
            "package android.content.pm;\n"
            "import android.content.Intent;\n"
            "public interface IPackageManager {\n"
            "    ResolveInfo resolveIntent(Intent intent, String resolvedType, long flags, int userId);\n"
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
            "import android.content.pm.IPackageManager;\n"
            "public class ActivityThread {\n"
            "    public static IPackageManager MOCK_PM;\n"
            "    public static IPackageManager getPackageManager() { return MOCK_PM; }\n"
            "}\n"
        )

        # ---- Adapter core stubs ----
        (base / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core;\n"
            "public class AdapterLog {\n"
            "    public static final int DEBUG = 1, INFO = 2;\n"
            "    public static boolean on(int lvl) { return false; }\n"
            "    public static void d(String t, String m) {}\n"
            "    public static void i(String t, String m) {}\n"
            "    public static void w(String t, String m) {}\n"
            "    public static void w(String t, String m, Throwable e) {}\n"
            "    public static void e(String t, String m) {}\n"
            "    public static void e(String t, String m, Throwable e) {}\n"
            "}\n"
        )
        (base / "adapter/core/OhTokenRegistry.java").write_text(
            "package adapter.core;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public class OhTokenRegistry {\n"
            "    public static final Map<Long, IBinder> OH_TO_ACT = new HashMap<>();\n"
            "    public static final Map<IBinder, Long> ACT_TO_OH = new HashMap<>();\n"
            "    public static final List<IBinder> REMOVED = new ArrayList<>();\n"
            "    public static void reset() { OH_TO_ACT.clear(); ACT_TO_OH.clear(); REMOVED.clear(); }\n"
            "    public static void bind(long oh, IBinder act) { OH_TO_ACT.put(oh, act); ACT_TO_OH.put(act, oh); }\n"
            "    public static IBinder findByOhToken(long oh) { return OH_TO_ACT.get(oh); }\n"
            "    public static Long findTaskOhToken(IBinder act) { return ACT_TO_OH.get(act); }\n"
            "    public static void removeByAndroidToken(IBinder act) { REMOVED.add(act); }\n"
            "}\n"
        )

        # ---- TaskLifecycleDriver harness ----
        (base / "adapter/activity/TaskActivityRecord.java").write_text(
            "package adapter.activity;\n"
            "import android.os.*;\n"
            "public class TaskActivityRecord {\n"
            "    public enum State { INITIALIZING, RESUMING, RESUMED, PAUSING, PAUSED, STOPPING, STOPPED, FINISHING, DESTROYED }\n"
            "    public final String name;\n"
            "    public final IBinder token = new Binder();\n"
            "    public State state = State.INITIALIZING;\n"
            "    public boolean deferred;\n"
            "    public boolean ownsOhToken;\n"
            "    public boolean visible;\n"
            "    public boolean windowDrawn;\n"
            "    public TaskActivityRecord(String name) { this.name = name; }\n"
            "    public String shortName() { return name; }\n"
            "    public boolean isLive() { return state != State.FINISHING && state != State.DESTROYED; }\n"
            "    public String toString() { return name + \"(\" + state + \")\"; }\n"
            "}\n"
        )
        (base / "adapter/activity/TaskRecord.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "public class TaskRecord {\n"
            "    public final List<TaskActivityRecord> stack = new ArrayList<>();\n"
            "    public boolean ohForeground = true;\n"
            "    public Runnable pendingContinuation;\n"
            "    public boolean pendingOhStart;\n"
            "    public Runnable finishAfterPause;\n"
            "    public Runnable pendingTimeout;\n"
            "    public IBinder pendingPauseToken;\n"
            "    public String pendingWhat;\n"
            "    public TaskActivityRecord drawWaitFor;\n"
            "    public final ArrayList<Runnable> drawWaitActions = new ArrayList<>();\n"
            "    public Runnable drawWaitTimeout;\n"
            "    public void push(TaskActivityRecord r) { stack.add(r); }\n"
            "    public boolean contains(TaskActivityRecord r) { return stack.contains(r); }\n"
            "    public void remove(TaskActivityRecord r) { stack.remove(r); }\n"
            "    public TaskActivityRecord effectiveTop() {\n"
            "        for (int i = stack.size() - 1; i >= 0; i--) {\n"
            "            if (stack.get(i).isLive()) return stack.get(i);\n"
            "        }\n"
            "        return null;\n"
            "    }\n"
            "    public TaskActivityRecord instantiatedBelow(TaskActivityRecord r) {\n"
            "        int idx = stack.indexOf(r);\n"
            "        for (int j = idx - 1; j >= 0; j--) {\n"
            "            if (!stack.get(j).deferred) return stack.get(j);\n"
            "        }\n"
            "        return null;\n"
            "    }\n"
            "}\n"
        )
        (base / "adapter/activity/ActivityLaunchHelper.java").write_text(
            "package adapter.activity;\n"
            "import java.util.*;\n"
            "public class ActivityLaunchHelper {\n"
            "    public static final List<String> LAUNCHED = new ArrayList<>();\n"
            "    public static boolean NEXT_OK = true;\n"
            "    public static void reset() { LAUNCHED.clear(); NEXT_OK = true; }\n"
            "    public static boolean scheduleLaunch(TaskActivityRecord rec, boolean isForward, boolean alsoResume) {\n"
            "        if (!NEXT_OK) return false;\n"
            "        LAUNCHED.add(rec.shortName() + \":fwd=\" + isForward + \":res=\" + alsoResume);\n"
            "        return true;\n"
            "    }\n"
            "}\n"
        )
        (base / "adapter/activity/AdapterTaskManager.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "public class AdapterTaskManager {\n"
            "    public static final AdapterTaskManager INST = new AdapterTaskManager();\n"
            "    public static boolean OH_FG = true;\n"
            "    public static AdapterTaskManager getInstance() { return INST; }\n"
            "    public boolean isOhForeground(IBinder tok) { return OH_FG; }\n"
            "    public void dump(String why) {}\n"
            "    public void forgetRecord(TaskRecord t, TaskActivityRecord r) {}\n"
            "}\n"
        )
        (base / "adapter/activity/LifecycleAdapter.java").write_text(
            "package adapter.activity;\n"
            "import android.os.IBinder;\n"
            "public class LifecycleAdapter {\n"
            "    public static IBinder FG_TOKEN;\n"
            "    public static boolean COVERED;\n"
            "    public static IBinder getForegroundToken() { return FG_TOKEN; }\n"
            "    public static boolean isCoveredByNewerForeground(IBinder tok) { return COVERED; }\n"
            "}\n"
        )
        (base / "adapter/activity/TldR5lProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.*;\n"
            "import android.os.*;\n"
            "import java.util.*;\n"
            "public class TldR5lProd {\n"
            "    private static final String TAG = \"TldR5l\";\n"
            "    private final Handler mMain = new Handler();\n"
            "    public final List<String> events = new ArrayList<>();\n"
            "    private static AdapterTaskManager mgr() { return AdapterTaskManager.getInstance(); }\n"
            "    private void diag(String msg) { events.add(\"diag:\" + msg); }\n"
            "    private static boolean isResumedLike(TaskActivityRecord r) {\n"
            "        return r.state == TaskActivityRecord.State.RESUMED || r.state == TaskActivityRecord.State.RESUMING;\n"
            "    }\n"
            "    private boolean schedulePause(TaskActivityRecord r, boolean fin, boolean ul) {\n"
            "        events.add(\"pause:\" + r.shortName());\n"
            "        return true;\n"
            "    }\n"
            "    private void awaitPause(TaskRecord task, TaskActivityRecord prev, String what, Runnable cont) {\n"
            "        task.pendingPauseToken = prev.token;\n"
            "        task.pendingContinuation = cont;\n"
            "        task.pendingWhat = what;\n"
            "    }\n"
            "    public void armPendingFinish(TaskRecord task, TaskActivityRecord finishing) {\n"
            "        finishing.state = TaskActivityRecord.State.FINISHING;\n"
            "        awaitPause(task, finishing, \"finish \" + finishing.shortName(), () -> revealBelow(task, finishing));\n"
            "    }\n"
            "    private void scheduleDestroy(TaskRecord task, TaskActivityRecord r) {\n"
            "        events.add(\"destroy:\" + r.shortName());\n"
            "        r.state = TaskActivityRecord.State.DESTROYED;\n"
            "        task.remove(r);\n"
            "    }\n"
            "    private void occludeBelow(TaskRecord task, TaskActivityRecord top) { events.add(\"occlude:\" + top.shortName()); }\n"
            "    private void applyTaskTop(TaskRecord task) { events.add(\"applyTop:\" + (task.effectiveTop() == null ? \"null\" : task.effectiveTop().shortName())); }\n"
            "    private void armDrawTimer(TaskRecord task) { events.add(\"drawTimer\"); }\n"
            "    private void cancelDrawWait(TaskRecord task) { task.drawWaitFor = null; task.drawWaitActions.clear(); }\n"
            "    private void setVisible(TaskActivityRecord r, boolean v) { r.visible = v; }\n"
            "    private boolean scheduleResume(TaskActivityRecord r, boolean fwd) {\n"
            "        events.add(\"resume:\" + r.shortName() + \":fwd=\" + fwd);\n"
            "        return true;\n"
            "    }\n"
            "    private boolean launchDeferred(TaskRecord task, TaskActivityRecord r) {\n"
            "        r.deferred = false;\n"
            "        r.state = TaskActivityRecord.State.RESUMING;\n"
            "        events.add(\"launchDeferred:\" + r.shortName());\n"
            "        return true;\n"
            "    }\n"
            + tld_flush + "\n"
            + tld_continue + "\n"
            + tld_launch + "\n"
            + tld_reveal + "\n"
            + tld_arm_dw + "\n"
            + tld_complete_dw + "\n"
            + tld_show + "\n"
            "}\n"
        )

        # ---- WindowSessionAdapter harness ----
        (base / "adapter/window/WindowSessionAdapter.java").write_text(
            "package adapter.window;\n"
            "import adapter.core.*;\n"
            "import android.os.IBinder;\n"
            "import java.util.*;\n"
            "import java.util.concurrent.*;\n"
            "public class WindowSessionAdapter {\n"
            "    private static final String TAG = \"WsaR5l\";\n"
            "    public static class WindowSessionRecord {\n"
            "        public int sessionId;\n"
            "        public int taskSessionId;\n"
            "        public int parentSessionId;\n"
            "        public IBinder activityToken;\n"
            "        public IBinder sessionOwner;\n"
            "        public boolean deferredHide;\n"
            "        public boolean taskRootWindow;\n"
            "        public int lastViewVis = android.view.View.GONE;\n"
            "        public WindowSessionRecord(int sid) { this.sessionId = sid; }\n"
            "    }\n"
            "    public static WindowSessionAdapter sInstance = new WindowSessionAdapter();\n"
            "    public final Map<Integer, WindowSessionRecord> mBySession = new ConcurrentHashMap<>();\n"
            "    public final Map<IBinder, Integer> mTaskRootWindows = new ConcurrentHashMap<>();\n"
            "    public final Set<Integer> mNotifiedDrawingSessions = ConcurrentHashMap.newKeySet();\n"
            "    public static final Set<Integer> sPendingFocusSessions = ConcurrentHashMap.newKeySet();\n"
            "    public static final Map<Long, Integer> PERSISTENT_IDS = new HashMap<>();\n"
            "    public static int NEXT_FOCUS_BY_TOKEN_RC = 0;\n"
            "    public static int NEXT_FOCUS_BY_SESSION_RC = 0;\n"
            "    public static int NEXT_SHOW_RC = 0;\n"
            "    public static final List<String> EVENTS = new ArrayList<>();\n"
            "    public static void reset() {\n"
            "        sInstance = new WindowSessionAdapter();\n"
            "        sPendingFocusSessions.clear();\n"
            "        PERSISTENT_IDS.clear();\n"
            "        NEXT_FOCUS_BY_TOKEN_RC = 0;\n"
            "        NEXT_FOCUS_BY_SESSION_RC = 0;\n"
            "        NEXT_SHOW_RC = 0;\n"
            "        EVENTS.clear();\n"
            "    }\n"
            "    static int persistentIdForOhToken(long ohTokenAddr) { return PERSISTENT_IDS.getOrDefault(ohTokenAddr, -1); }\n"
            "    static int nativeRequestFocusByOhToken(long ohTokenAddr) {\n"
            "        EVENTS.add(\"reqFocusTok:\" + Long.toHexString(ohTokenAddr) + \":rc=\" + NEXT_FOCUS_BY_TOKEN_RC);\n"
            "        return NEXT_FOCUS_BY_TOKEN_RC;\n"
            "    }\n"
            "    static int nativeRequestFocus(int sid) {\n"
            "        EVENTS.add(\"reqFocusSess:\" + sid + \":rc=\" + NEXT_FOCUS_BY_SESSION_RC);\n"
            "        return NEXT_FOCUS_BY_SESSION_RC;\n"
            "    }\n"
            "    static int nativeShowWindow(int sid) {\n"
            "        EVENTS.add(\"show:\" + sid + \":rc=\" + NEXT_SHOW_RC);\n"
            "        return NEXT_SHOW_RC;\n"
            "    }\n"
            "    static int nativeHideWindow(int sid) {\n"
            "        EVENTS.add(\"hide:\" + sid);\n"
            "        return 0;\n"
            "    }\n"
            "    private static boolean shouldResyncForegroundBeforeShow(IBinder actToken, int sessionId, boolean wasDeferredHide) {\n"
            "        return false;\n"
            "    }\n"
            "    static final class MainSessionForegroundResyncLogic {\n"
            "        static void noteServerDeactivated(int id) {}\n"
            "        static void noteClientHidden(int id) {}\n"
            "        static void noteClientShown(int id) {}\n"
            "        static void noteSessionClosed(int id) {}\n"
            "        static boolean needsHideBeforeShow(boolean d, int id, boolean fg) { return false; }\n"
            "    }\n"
            "    static void nativeDestroySession(int sid) { EVENTS.add(\"destroy:\" + sid); }\n"
            "    static int nativeSetTaskWindowVisible(int sid, boolean vis) { EVENTS.add(\"taskVis:\" + sid + \":\" + vis); return 0; }\n"
            "    private List<WindowSessionRecord> taskWindowsFor(int sid) {\n"
            "        List<WindowSessionRecord> out = new ArrayList<>();\n"
            "        for (WindowSessionRecord r : mBySession.values()) if (r.taskSessionId == sid) out.add(r);\n"
            "        return out;\n"
            "    }\n"
            "    public void relayoutVis(WindowSessionRecord rec, int viewVisibility) {\n"
            "        int sessionId = rec.sessionId;\n"
            "        if (false) {\n"
            + wsa_relayout_vis
            + "\n    }\n"
            + wsa_flush_hides + "\n"
            + wsa_req_sess + "\n"
            + wsa_req_tok + "\n"
            + wsa_resolve_sid + "\n"
            + wsa_replay + "\n"
            + wsa_task_vis + "\n"
            + wsa_destroy_task + "\n"
            "}\n"
        )

        # ---- ActivityTaskManagerAdapter harness ----
        (base / "adapter/activity/IntentWantConverter.java").write_text(
            "package adapter.activity;\n"
            "import android.content.*;\n"
            "import android.os.Bundle;\n"
            "public class IntentWantConverter {\n"
            "    public static class WantParams {\n"
            "        public String bundleName, abilityName, action, uri, type, extrasJson;\n"
            "        public String[] entities, ohParams;\n"
            "    }\n"
            "    public static WantParams intentToWant(Intent i) {\n"
            "        WantParams w = new WantParams();\n"
            "        if (i.getComponent() != null) {\n"
            "            w.bundleName = i.getComponent().getPackageName();\n"
            "            w.abilityName = i.getComponent().getClassName();\n"
            "        }\n"
            "        if (Intent.ACTION_VIEW.equals(i.getAction())) w.action = \"ohos.want.action.viewData\";\n"
            "        if (i.getData() != null) w.uri = i.getData().toString();\n"
            "        return w;\n"
            "    }\n"
            "    public static String encodeExtrasJsonForTarget(Bundle b, String pkg) { return \"{}\"; }\n"
            "}\n"
        )
        (base / "adapter/activity/AppSchedulerBridge.java").write_text(
            "package adapter.activity;\n"
            "public class AppSchedulerBridge { public static final String WANT_PARAM_ANDROID_ACTION = \"__android_action\"; }\n"
        )
        (base / "adapter/activity/CrossProcessResultBridge.java").write_text(
            "package adapter.activity;\n"
            "import android.content.Intent;\n"
            "import android.os.IBinder;\n"
            "public class CrossProcessResultBridge {\n"
            "    public static final String WANT_PARAM_OH_REQUEST_CODE = \"__oh_req\";\n"
            "    public static class PendingStart { public int requestCode; public IBinder resultTo; public String resultWho; }\n"
            "    public static PendingStart consumeStartRequest(Intent i) { return null; }\n"
            "    public static void registerPendingResult(long oh, int rc, IBinder to, String who) {}\n"
            "    public static void cancelPendingResult(long oh, int rc) {}\n"
            "}\n"
        )
        (base / "adapter/activity/AtmR5lProd.java").write_text(
            "package adapter.activity;\n"
            "import adapter.core.*;\n"
            "import android.app.*;\n"
            "import android.content.*;\n"
            "import android.os.*;\n"
            "public class AtmR5lProd {\n"
            "    private static final String TAG = \"AtmR5l\";\n"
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
            "    public static IntentWantConverter.WantParams LAST_WANT;\n"
            "    public static int NEXT_START_RC = 0;\n"
            "    static int startFromWant(IntentWantConverter.WantParams want, long callerOh, int flags) {\n"
            "        LAST_WANT = want;\n"
            "        return NEXT_START_RC;\n"
            "    }\n"
            + atm_bridge + "\n"
            + atm_http + "\n"
            + atm_ext + "\n"
            + atm_map + "\n"
            "}\n"
        )

        # ---- Driver test ----
        (base / "R5lTest.java").write_text(
            "import adapter.activity.*;\n"
            "import adapter.core.*;\n"
            "import adapter.window.*;\n"
            "import android.app.*;\n"
            "import android.content.*;\n"
            "import android.content.pm.*;\n"
            "import android.net.Uri;\n"
            "import android.os.*;\n"
            "import android.view.View;\n"
            "public class R5lTest {\n"
            "    static void check(boolean cond, String msg) {\n"
            "        if (!cond) throw new AssertionError(\"FAIL: \" + msg);\n"
            "    }\n"
            "    public static void main(String[] args) {\n"
            "        // ===== 1. TaskLifecycleDriver.revealBelow vs finish()+startActivity() (#527/#553/#598) =====\n"
            "        ActivityLaunchHelper.reset();\n"
            "        TldR5lProd tld = new TldR5lProd();\n"
            "        TaskRecord task = new TaskRecord();\n"
            "        TaskActivityRecord mainAct = new TaskActivityRecord(\"MainActivity\");\n"
            "        mainAct.state = TaskActivityRecord.State.PAUSED;\n"
            "        TaskActivityRecord permAct = new TaskActivityRecord(\"PermissionRequestActivity\");\n"
            "        permAct.state = TaskActivityRecord.State.RESUMED;\n"
            "        task.push(mainAct);\n"
            "        task.push(permAct);\n"
            "        // Step A: top Activity calls finish() -> awaitPause(permAct, revealBelow)\n"
            "        tld.armPendingFinish(task, permAct);\n"
            "        // Step B: before activityPaused(permAct), app starts GalleryActivity2 in-process\n"
            "        TaskActivityRecord nextAct = new TaskActivityRecord(\"GalleryActivity2\");\n"
            "        nextAct.state = TaskActivityRecord.State.INITIALIZING;\n"
            "        nextAct.deferred = false;\n"
            "        nextAct.ownsOhToken = false;\n"
            "        task.push(nextAct);\n"
            "        tld.continueStart(task, nextAct);\n"
            "        // Verify: GalleryActivity2 WAS actually launched (LaunchActivityItem), NOT sent a doomed ResumeActivityItem!\n"
            "        check(ActivityLaunchHelper.LAUNCHED.size() == 1\n"
            "                && ActivityLaunchHelper.LAUNCHED.get(0).equals(\"GalleryActivity2:fwd=true:res=true\"),\n"
            "                \"finish-then-start must launch nextAct (got=\" + ActivityLaunchHelper.LAUNCHED + \")\");\n"
            "        check(!tld.events.contains(\"resume:GalleryActivity2:fwd=false\"),\n"
            "                \"must NOT send doomed ResumeActivityItem for unlaunched nextAct (events=\" + tld.events + \")\");\n"
            "        check(nextAct.state == TaskActivityRecord.State.RESUMING, \"nextAct state RESUMING after launch\");\n"
            "        check(task.drawWaitFor == nextAct, \"drawWait armed on nextAct\");\n"
            "        check(!tld.events.contains(\"destroy:PermissionRequestActivity\"),\n"
            "                \"finishing Activity waits for nextAct first frame before destroy\");\n"
            "        // When nextAct draws its first frame, permAct IS destroyed cleanly!\n"
            "        tld.completeDrawWait(task, \"drawn\");\n"
            "        check(tld.events.contains(\"destroy:PermissionRequestActivity\"),\n"
            "                \"finishing Activity destroyed once nextAct draws (events=\" + tld.events + \")\");\n"
            "        check(!task.contains(permAct), \"permAct removed from stack\");\n"
            "\n"
            "        // Regular reveal of an already-instantiated STOPPED Activity must STILL resume it\n"
            "        TldR5lProd tld2 = new TldR5lProd();\n"
            "        TaskRecord task2 = new TaskRecord();\n"
            "        TaskActivityRecord stoppedBelow = new TaskActivityRecord(\"HomeActivity\");\n"
            "        stoppedBelow.state = TaskActivityRecord.State.STOPPED;\n"
            "        TaskActivityRecord detailAct = new TaskActivityRecord(\"DetailActivity\");\n"
            "        detailAct.state = TaskActivityRecord.State.FINISHING;\n"
            "        task2.push(stoppedBelow);\n"
            "        task2.push(detailAct);\n"
            "        tld2.revealBelow(task2, detailAct);\n"
            "        check(tld2.events.contains(\"resume:HomeActivity:fwd=false\"),\n"
            "                \"regular back reveal must resume STOPPED Activity (events=\" + tld2.events + \")\");\n"
            "\n"
            "        // Regular reveal of a deferred Activity must STILL launchDeferred\n"
            "        TldR5lProd tld3 = new TldR5lProd();\n"
            "        TaskRecord task3 = new TaskRecord();\n"
            "        TaskActivityRecord deferredBelow = new TaskActivityRecord(\"DeferredBelow\");\n"
            "        deferredBelow.state = TaskActivityRecord.State.INITIALIZING;\n"
            "        deferredBelow.deferred = true;\n"
            "        TaskActivityRecord topFin = new TaskActivityRecord(\"TopFin\");\n"
            "        topFin.state = TaskActivityRecord.State.FINISHING;\n"
            "        task3.push(deferredBelow);\n"
            "        task3.push(topFin);\n"
            "        tld3.revealBelow(task3, topFin);\n"
            "        check(tld3.events.contains(\"launchDeferred:DeferredBelow\"),\n"
            "                \"deferred below must still instantiate via launchDeferred (events=\" + tld3.events + \")\");\n"
            "\n"
            "        // Regular reveal of an OH-owned root Activity in INITIALIZING must STILL resume\n"
            "        TldR5lProd tld4 = new TldR5lProd();\n"
            "        TaskRecord task4 = new TaskRecord();\n"
            "        TaskActivityRecord ohRoot = new TaskActivityRecord(\"OhRoot\");\n"
            "        ohRoot.state = TaskActivityRecord.State.INITIALIZING;\n"
            "        ohRoot.ownsOhToken = true;\n"
            "        TaskActivityRecord childFin = new TaskActivityRecord(\"ChildFin\");\n"
            "        childFin.state = TaskActivityRecord.State.FINISHING;\n"
            "        task4.push(ohRoot);\n"
            "        task4.push(childFin);\n"
            "        tld4.revealBelow(task4, childFin);\n"
            "        check(tld4.events.contains(\"resume:OhRoot:fwd=false\"),\n"
            "                \"OH-owned root must still resume on reveal (events=\" + tld4.events + \")\");\n"
            "\n"
            "        // ===== 2. WindowSessionAdapter deferred focus replay (#518/#589) =====\n"
            "        WindowSessionAdapter.reset();\n"
            "        OhTokenRegistry.reset();\n"
            "        WindowSessionAdapter.PERSISTENT_IDS.put(0x5180L, 46);\n"
            "        WindowSessionAdapter.NEXT_FOCUS_BY_TOKEN_RC = 8; // WSError hidden session\n"
            "        WindowSessionAdapter.requestFocusForOhToken(0x5180L);\n"
            "        check(WindowSessionAdapter.sPendingFocusSessions.contains(46),\n"
            "                \"failed requestFocusForOhToken(ret=8) must record session 46\");\n"
            "        WindowSessionAdapter.WindowSessionRecord rec46 = new WindowSessionAdapter.WindowSessionRecord(46);\n"
            "        WindowSessionAdapter.sInstance.mBySession.put(46, rec46);\n"
            "        // When nativeShowWindow fails (rc != 0), must NOT replay focus\n"
            "        WindowSessionAdapter.NEXT_SHOW_RC = -1;\n"
            "        WindowSessionAdapter.sInstance.relayoutVis(rec46, View.VISIBLE);\n"
            "        check(!WindowSessionAdapter.EVENTS.contains(\"reqFocusSess:46:rc=0\"),\n"
            "                \"failed nativeShowWindow must NOT replay focus\");\n"
            "        check(WindowSessionAdapter.sPendingFocusSessions.contains(46),\n"
            "                \"pending focus preserved until show succeeds\");\n"
            "        // Now nativeShowWindow succeeds (rc == 0) -> replays focus ONCE!\n"
            "        WindowSessionAdapter.NEXT_SHOW_RC = 0;\n"
            "        WindowSessionAdapter.sInstance.relayoutVis(rec46, View.VISIBLE);\n"
            "        check(WindowSessionAdapter.EVENTS.contains(\"reqFocusSess:46:rc=0\"),\n"
            "                \"successful nativeShowWindow must replay deferred focus (events=\" + WindowSessionAdapter.EVENTS + \")\");\n"
            "        check(!WindowSessionAdapter.sPendingFocusSessions.contains(46),\n"
            "                \"pending focus cleared after single-shot replay\");\n"
            "        // Second relayout VISIBLE must do ZERO extra focus IPC\n"
            "        int focusBefore = WindowSessionAdapter.EVENTS.size();\n"
            "        WindowSessionAdapter.sInstance.relayoutVis(rec46, View.VISIBLE);\n"
            "        check(!WindowSessionAdapter.EVENTS.subList(focusBefore, WindowSessionAdapter.EVENTS.size())\n"
            "                .contains(\"reqFocusSess:46:rc=0\"), \"no duplicate focus replay on subsequent relayout\");\n"
            "\n"
            "        // Successful requestFocusForOhToken (rc == 0) must NOT queue pending focus (and clears any prior)\n"
            "        WindowSessionAdapter.sPendingFocusSessions.add(46);\n"
            "        WindowSessionAdapter.NEXT_FOCUS_BY_TOKEN_RC = 0;\n"
            "        WindowSessionAdapter.requestFocusForOhToken(0x5180L);\n"
            "        check(!WindowSessionAdapter.sPendingFocusSessions.contains(46),\n"
            "                \"rc=0 focus must clear pending focus\");\n"
            "\n"
            "        // Hide clears pending focus so stale BG request never fires later (R1/R5)\n"
            "        WindowSessionAdapter.NEXT_FOCUS_BY_TOKEN_RC = 8;\n"
            "        WindowSessionAdapter.requestFocusForOhToken(0x5180L);\n"
            "        check(WindowSessionAdapter.sPendingFocusSessions.contains(46), \"re-queued 46\");\n"
            "        LifecycleAdapter.COVERED = false;\n"
            "        WindowSessionAdapter.sInstance.relayoutVis(rec46, View.GONE);\n"
            "        check(!WindowSessionAdapter.sPendingFocusSessions.contains(46),\n"
            "                \"nativeHideWindow must clear pending focus\");\n"
            "\n"
            "        // Task window path (handleTaskWindowVisibility) also replays on show and clears on hide\n"
            "        WindowSessionAdapter.reset();\n"
            "        WindowSessionAdapter.PERSISTENT_IDS.put(0x5890L, 33);\n"
            "        WindowSessionAdapter.NEXT_FOCUS_BY_TOKEN_RC = 8;\n"
            "        WindowSessionAdapter.requestFocusForOhToken(0x5890L);\n"
            "        WindowSessionAdapter.WindowSessionRecord taskRec = new WindowSessionAdapter.WindowSessionRecord(1073741824);\n"
            "        taskRec.taskSessionId = 33;\n"
            "        WindowSessionAdapter.sInstance.mBySession.put(taskRec.sessionId, taskRec);\n"
            "        AdapterTaskManager.OH_FG = true;\n"
            "        WindowSessionAdapter.sInstance.handleTaskWindowVisibility(taskRec, View.VISIBLE);\n"
            "        check(WindowSessionAdapter.EVENTS.contains(\"reqFocusSess:33:rc=0\"),\n"
            "                \"task window show must replay pending focus on root session 33\");\n"
            "        WindowSessionAdapter.sPendingFocusSessions.add(33);\n"
            "        AdapterTaskManager.OH_FG = false;\n"
            "        WindowSessionAdapter.sInstance.handleTaskWindowVisibility(taskRec, View.GONE);\n"
            "        check(!WindowSessionAdapter.sPendingFocusSessions.contains(33),\n"
            "                \"task window hide must clear pending focus\");\n"
            "        WindowSessionAdapter.sPendingFocusSessions.add(33);\n"
            "        WindowSessionAdapter.destroyTaskSession(33);\n"
            "        check(!WindowSessionAdapter.sPendingFocusSessions.contains(33),\n"
            "                \"destroyTaskSession must clear pending focus\");\n"
            "\n"
            "        // ===== 3. ActivityTaskManagerAdapter market:// + 2097205 (#586) =====\n"
            "        ActivityThread.MOCK_PM = (intent, type, flags, uid) -> {\n"
            "            if (\"com.android.vending\".equals(intent.getPackage())\n"
            "                    && intent.getData() != null\n"
            "                    && \"market\".equals(intent.getData().getScheme())) {\n"
            "                ResolveInfo ri = new ResolveInfo();\n"
            "                ri.activityInfo = new ActivityInfo();\n"
            "                ri.activityInfo.packageName = \"com.android.vending\";\n"
            "                ri.activityInfo.name = \"com.google.android.finsky.activities.MarketDeepLinkHandlerActivity\";\n"
            "                return ri;\n"
            "            }\n"
            "            return null;\n"
            "        };\n"
            "        AtmR5lProd atm = new AtmR5lProd();\n"
            "        Intent marketVending = new Intent(Intent.ACTION_VIEW,\n"
            "                Uri.parse(\"market://details?id=com.hangseng.rbmobile\")).setPackage(\"com.android.vending\");\n"
            "        AtmR5lProd.NEXT_START_RC = 0;\n"
            "        int mrc = atm.bridgeStartAbility(marketVending, null, 0);\n"
            "        check(mrc == ActivityManager.START_SUCCESS, \"market vending start success\");\n"
            "        check(AtmR5lProd.LAST_WANT != null\n"
            "                && \"com.android.vending\".equals(AtmR5lProd.LAST_WANT.bundleName)\n"
            "                && \"com.google.android.finsky.activities.MarketDeepLinkHandlerActivity\".equals(AtmR5lProd.LAST_WANT.abilityName),\n"
            "                \"package-scoped market:// must resolve to explicit Play Store target\");\n"
            "\n"
            "        // 2097205 (OH_ERR_INVALID_CALLER) on external market:// or implicit http(s):// -> START_ABORTED\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, marketVending)\n"
            "                == ActivityManager.START_ABORTED, \"market vending 2097205 -> START_ABORTED\");\n"
            "        Intent marketNoPkg = new Intent(Intent.ACTION_VIEW, Uri.parse(\"market://details?id=foo\"));\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, false, marketNoPkg)\n"
            "                == ActivityManager.START_ABORTED, \"market no-pkg 2097205 -> START_ABORTED\");\n"
            "        Intent httpImplicit = new Intent(Intent.ACTION_VIEW, Uri.parse(\"https://example.com\"));\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, httpImplicit)\n"
            "                == ActivityManager.START_ABORTED, \"implicit https 2097205 -> START_ABORTED\");\n"
            "\n"
            "        // Security invariants MUST hold (ZERO P27 weakening!):\n"
            "        Intent explicitComp = new Intent(Intent.ACTION_VIEW, Uri.parse(\"market://details?id=foo\"))\n"
            "                .setComponent(new ComponentName(\"com.android.vending\", \"com.android.vending.Secret\"));\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, explicitComp)\n"
            "                == ActivityManager.START_PERMISSION_DENIED, \"explicit component keeps PERMISSION_DENIED\");\n"
            "        Intent otherPkgMarket = new Intent(Intent.ACTION_VIEW, Uri.parse(\"market://details?id=foo\"))\n"
            "                .setPackage(\"com.other.app\");\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, otherPkgMarket)\n"
            "                == ActivityManager.START_PERMISSION_DENIED, \"non-vending pkg keeps PERMISSION_DENIED\");\n"
            "        Intent contentView = new Intent(Intent.ACTION_VIEW, Uri.parse(\"content://secret/1\"))\n"
            "                .setPackage(\"com.android.vending\");\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, contentView)\n"
            "                == ActivityManager.START_PERMISSION_DENIED, \"content:// keeps PERMISSION_DENIED\");\n"
            "        Intent mainMarket = new Intent(Intent.ACTION_MAIN, Uri.parse(\"market://details?id=foo\"))\n"
            "                .setPackage(\"com.android.vending\");\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_ERR_INVALID_CALLER, true, mainMarket)\n"
            "                == ActivityManager.START_PERMISSION_DENIED, \"non-VIEW action keeps PERMISSION_DENIED\");\n"
            "        // Existing r5h 2097177 invariants still hold:\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_CHECK_PERMISSION_FAILED, true, httpImplicit)\n"
            "                == ActivityManager.START_ABORTED, \"r5h implicit https 2097177 still ABORTED\");\n"
            "        check(AtmR5lProd.mapStartResult(AtmR5lProd.OH_CHECK_PERMISSION_FAILED, true, marketVending)\n"
            "                == ActivityManager.START_PERMISSION_DENIED, \"2097177 market vending keeps PERMISSION_DENIED\");\n"
            "        System.out.println(\"R5L_ALL_OK\");\n"
            "    }\n"
            "}\n"
        )

        # Static source check: remove() must clear sPendingFocusSessions
        if "sPendingFocusSessions.remove(rec.sessionId);" not in wsa_remove_slice:
            return False, "WindowSessionAdapter.remove() missing sPendingFocusSessions.remove(rec.sessionId)"

        java_files = sorted(str(p) for p in base.rglob("*.java"))
        comp = subprocess.run(["javac", "-d", str(base)] + java_files, capture_output=True, text=True)
        if comp.returncode != 0:
            return False, f"javac failed:\n{comp.stderr}"
        run = subprocess.run(["java", "-cp", str(base), "R5lTest"], capture_output=True, text=True)
        if run.returncode != 0 or "R5L_ALL_OK" not in run.stdout:
            return False, f"java failed (rc={run.returncode}):\nstdout={run.stdout}\nstderr={run.stderr}"
        return True, run.stdout.strip()


MUTANTS = [
    (
        "M1_tld_drop_initializing_guard",
        TLD_REL,
        "if (!next.deferred && !next.ownsOhToken && next.state == TaskActivityRecord.State.INITIALIZING) {",
        "if (false && !next.deferred && !next.ownsOhToken && next.state == TaskActivityRecord.State.INITIALIZING) {",
    ),
    (
        "M2_tld_drop_destroy_action",
        TLD_REL,
        "task.drawWaitActions.add(() -> scheduleDestroy(task, finishing));\n            diag(\"reveal \" + next.shortName() + \" deferred",
        "// mutated: dropped destroy action\n            diag(\"reveal \" + next.shortName() + \" deferred",
    ),
    (
        "M3_tld_drop_ownsOhToken_check",
        TLD_REL,
        "if (!next.deferred && !next.ownsOhToken && next.state == TaskActivityRecord.State.INITIALIZING) {",
        "if (!next.deferred && next.state == TaskActivityRecord.State.INITIALIZING) {",
    ),
    (
        "M4_wsa_drop_pending_focus_add",
        WSA_REL,
        "sPendingFocusSessions.add(sid);",
        "// mutated: dropped sPendingFocusSessions.add(sid);",
    ),
    (
        "M5_wsa_drop_relayout_focus_replay",
        WSA_REL,
        "                replayPendingFocusAfterShow(sessionId);\n            }",
        "                // mutated: dropped replay\n            }",
    ),
    (
        "M6_wsa_drop_hide_clear",
        WSA_REL,
        "rec.deferredHide = false;\n                sPendingFocusSessions.remove(sessionId);",
        "rec.deferredHide = false;\n                // mutated: dropped clear",
    ),
    (
        "M7_wsa_drop_remove_clear",
        WSA_REL,
        "mNotifiedDrawingSessions.remove(rec.sessionId);\n        sPendingFocusSessions.remove(rec.sessionId);",
        "mNotifiedDrawingSessions.remove(rec.sessionId);\n        // mutated: dropped clear",
    ),
    (
        "M8_atm_drop_pkg_implicit_resolve",
        ATM_REL,
        "if (!explicit && ((want.action == null || want.action.isEmpty()) || hasExplicitPkg)) {",
        "if (!explicit && (want.action == null || want.action.isEmpty())) {",
    ),
    (
        "M9_atm_drop_invalid_caller_market_aborted",
        ATM_REL,
        "} else if (ohRc == OH_ERR_INVALID_CALLER && isExternalMarketOrHttpViewIntent(intent)) {",
        "} else if (false && ohRc == OH_ERR_INVALID_CALLER && isExternalMarketOrHttpViewIntent(intent)) {",
    ),
    (
        "M10_atm_weaken_non_vending_pkg_check",
        ATM_REL,
        'if (pkg != null && !pkg.isEmpty() && !"com.android.vending".equals(pkg)) return false;',
        "if (false && pkg != null) return false;",
    ),
]


def main() -> int:
    tld_src = (ROOT / TLD_REL).read_text()
    wsa_src = (ROOT / WSA_REL).read_text()
    atm_src = (ROOT / ATM_REL).read_text()

    ok, out = run_case(tld_src, wsa_src, atm_src)
    if not ok:
        print(f"BASELINE FAILED:\n{out}", file=sys.stderr)
        return 1
    print(f"BASELINE PASS: {out}")

    if "--selftest-mutations" in sys.argv:
        killed = 0
        for name, rel, old, new in MUTANTS:
            srcs = {TLD_REL: tld_src, WSA_REL: wsa_src, ATM_REL: atm_src}
            if old not in srcs[rel]:
                print(f"MUTANT ANCHOR MISSING: {name} in {rel}", file=sys.stderr)
                return 2
            srcs[rel] = srcs[rel].replace(old, new, 1)
            m_ok, m_out = run_case(srcs[TLD_REL], srcs[WSA_REL], srcs[ATM_REL])
            if m_ok:
                print(f"MUTANT SURVIVED: {name}", file=sys.stderr)
                return 3
            killed += 1
            print(f"  killed {name}")
        print(f"MUTATION SELF-TEST PASS: {killed}/{len(MUTANTS)} killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
