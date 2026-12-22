#!/usr/bin/env python3
"""Replay real adapter start/finish methods against a deterministic main Looper."""

from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
    raise
from host_task_reuse_finish_test import find_jdk, method_body
from host_launcherapps_test import ORG_JSON, aosp_root

HERE = Path(__file__).resolve().parent
JAVA = HERE.parents[1] / "src/framework/app-bridge/activity/java"
FIXTURE = HERE / "fixtures/trampoline/TrampolineTest.java"
GATE = "PendingOhLaunchGate"

METHODS = {
    "ATM_START": ("ActivityTaskManagerAdapter", "private int startViaOh(final String"),
    "ATM_BRIDGE": ("ActivityTaskManagerAdapter", "private int bridgeStartAbility(Intent intent, IBinder resultTo, int"),
    "ATM_WANT": ("ActivityTaskManagerAdapter", "static int startFromWant("),
    "AM_BRIDGE": ("ActivityManagerAdapter", "private int bridgeStartAbility(Intent intent, IBinder resultTo)"),
    "ACC_FINISH": ("ActivityClientControllerAdapter", "public boolean finishActivity(IBinder"),
    "ACC_CLOSE": ("ActivityClientControllerAdapter", "private boolean closeOhActivity(IBinder"),
    "ACC_RESUMED": ("ActivityClientControllerAdapter", "public void activityResumed(IBinder"),
    "ON_REMOVED": ("AdapterTaskManager", "private void onOhRecordRemoved(IBinder"),
    "PAUSE_START": ("TaskLifecycleDriver", "boolean pauseSourceThenStart(IBinder resultTo, String what, Runnable start)"),
    "PAUSE_START_FULL": ("TaskLifecycleDriver", "boolean pauseSourceThenStart(IBinder resultTo, String what, Runnable start,"),
    "ANY_RESUMED": ("TaskLifecycleDriver", "void onAnyActivityResumed(IBinder"),
    "LIVE_RESUME": ("TaskLifecycleDriver", "private static boolean isLiveResume("),
    "CONFIRM_RECEIPTS": ("TaskLifecycleDriver", "private static void confirmTrampolineReceipts("),
    "OH_FOREGROUND": ("TaskLifecycleDriver", "private void onOhForeground(TaskRecord task)"),
    "PAUSED": ("TaskLifecycleDriver", "void onActivityPaused("),
    "RESUME_FAILED_START": ("TaskLifecycleDriver", "void resumeSourceAfterFailedStart("),
    "REUSE_GUARD": ("TaskRecord", "boolean isUsable("),
    "FINISH": ("TaskLifecycleDriver", "void finish(final TaskRecord task"),
    "DO_FINISH": ("TaskLifecycleDriver", "private void doFinish(TaskRecord"),
    "TERMINATE": ("TaskLifecycleDriver", "private boolean terminateTask(TaskRecord task"),
    "CLEAR_FINISH": ("TaskLifecycleDriver", "void clearFinishRequested(TaskRecord"),
    "AWAIT_PAUSE": ("TaskLifecycleDriver", "private void awaitPause(final TaskRecord"),
    "FLUSH_PENDING": ("TaskLifecycleDriver", "private void flushPending(TaskRecord"),
    "DESTROYED": ("TaskLifecycleDriver", "void onActivityDestroyed(IBinder"),
    "OH_LIFECYCLE": ("LifecycleAdapter", "int ohState, boolean isNewWant, String wantJson) {"),
    "OH_TRANSACTION": ("AbilitySchedulerBridge", "public void onScheduleAbilityTransaction("),
    "WANT_INTENT": ("AppSchedulerBridge", "private static Intent buildIntentFromWant("),
    "WANT_FLAGS": ("AppSchedulerBridge", "static int restoreAndroidIntentFlags("),
}

MUTANTS = (
    ("M1_NO_DEFER_ON_PENDING_START", "P1", "ActivityClientControllerAdapter",
     "if (!task.inProcess && PendingOhLaunchGate.defer(token, () -> closeOhActivity(token, code), () -> {",
     "if (false && PendingOhLaunchGate.defer(token, () -> closeOhActivity(token, code), () -> {"),
    ("M2_SKIP_V12_FLUSH_BEFORE_LAST_FINISH", "P2", "TaskLifecycleDriver",
     """if (task.pendingOhStart) {
                task.finishWasDeferred = true;
                task.finishAfterPause = afterPause;
            } else {
                afterPause.run();
            }""",
     "afterPause.run();"),
    ("M3_NO_TIMEOUT_FALLBACK", "P5", GATE,
     "if (postTimer(caller)) {", "if (caller.close != null) {"),
    ("M4_ARM_GATE_ON_FAILED_START", "N1", GATE, "if (rc != 0) {", "if (false) {"),
    ("M5_DOUBLE_TERMINATE", "N2", GATE, "if (caller.claimed.getAndSet(true)) return;", ""),
    ("M6_SAME_TOKEN_TRIGGERS_CLOSE", "N4", GATE, "launchId.equals(attempt.launchId) && token != other",
     "launchId.equals(attempt.launchId)"),
    ("M7_UNRELATED_TARGET_TRIGGER", "P1", GATE, "launchId.equals(attempt.launchId) && token != other",
     "attempt.sameApp && token != other"),
    ("M8_SKIP_LATE_INITIAL_CHECK", "N3", GATE,
     "if (caller.destroyed) return;\n        if (close.getAsBoolean()) return;",
     "if (close.getAsBoolean()) return;"),
    ("M9_REPORT_NATIVE_CLOSE_SUCCESS", "DIRECT_REFUSAL", "ActivityClientControllerAdapter",
     "return rc == 0;\n            } else {\n                AdapterLog.w(TAG, \"finishActivity:",
     "return true;\n            } else {\n                AdapterLog.w(TAG, \"finishActivity:"),
    ("M10_NATIVE_FLAGS_REQUIRE_NEW_MISSION", "OH_NATIVE_FLAGS", "AppSchedulerBridge",
     "int a = Intent.FLAG_ACTIVITY_NEW_TASK;", "int a = ohFlags & 0x10000000;"),
    ("M11_FORCE_ADAPTER_NEW_TASK", "ADAPTER_FLAGS", "AppSchedulerBridge",
     "return carried;", "return carried | Intent.FLAG_ACTIVITY_NEW_TASK;"),
    ("M12_ALLOW_CLOSING_ROOT_REUSE", "P1", "ActivityClientControllerAdapter",
     "task.requestFinishIfLast(tasks.recordOf(token));", ""),
    ("M13_WAIT_FOR_UNRELATED_PAUSE", "P4", "TaskLifecycleDriver",
     "if (task.pendingOhStart) {", "if (task.pendingContinuation != null) {"),
    ("M14_DROP_REUSED_WANT", "P1", "AbilitySchedulerBridge",
     "lifecycle.dispatchOhLifecycleByActivityToken(t, s, true, fWantJson);",
     "lifecycle.dispatchOhLifecycleByActivityToken(t, s, true, null);"),
    ("M15_REGISTER_AFTER_NATIVE_REPLY", "START_REPLIES", "ActivityTaskManagerAdapter",
     """PendingOhLaunchGate.Attempt attempt = PendingOhLaunchGate.begin(callerOhTokenAddr, sameApp, launchId);
        int rc = -1;
        try {
            rc = nativeStartAbility(want.bundleName, want.abilityName,
                    want.action, want.uri, want.type, want.entities, want.extrasJson,
                    callerOhTokenAddr, launchFlags, params);
            return rc;
        } finally {
            PendingOhLaunchGate.complete(attempt, rc);
        }""",
     """int rc = nativeStartAbility(want.bundleName, want.abilityName,
                want.action, want.uri, want.type, want.entities, want.extrasJson,
                callerOhTokenAddr, launchFlags, params);
        PendingOhLaunchGate.complete(PendingOhLaunchGate.begin(callerOhTokenAddr, sameApp, launchId), rc);
        return rc;"""),
    ("M16_DROP_OLDER_STARTS", "MULTIPLE_STARTS", GATE,
     "caller.attempts.add(attempt);", "caller.attempts.clear();\n        caller.attempts.add(attempt);"),
    ("M17_DROP_ACCEPTED_V12_START_ON_INITIAL", "V12_INITIAL", "TaskLifecycleDriver",
     "task.finishAfterPause = null;", "task.finishAfterPause = null;\n        if (finish != null && "
     "PendingOhLaunchGate.isDestroyed(task.originalRootToken)) return;"),
    ("M18_STALE_FINISH_REOPENS_TASK", "STALE_FINISH", "TaskLifecycleDriver",
     "task.finishRequested && !task.finishWasDeferred && !task.terminateRequested",
     "task.finishRequested && !task.terminateRequested"),
    ("M19_CROSS_CLOSE_BEFORE_TIMEOUT", "P3", GATE, "CROSS_APP_TIMEOUT_MS = 500",
     "CROSS_APP_TIMEOUT_MS = 0"),
    ("M20_REOPEN_AFTER_REFUSED_CLOSE", "EDGES", "TaskLifecycleDriver",
     "if (!task.finishWasDeferred) {", "if (true) {"),
    ("M21_CLOSE_ON_FOREGROUND_REQUEST", "P1", "LifecycleAdapter",
     "if (launchId != null) task.pendingTrampolineLaunchIds.offer(launchId);",
     "if (launchId != null) PendingOhLaunchGate.activated(activityToken, launchId);"),
    ("M22_TRUST_SKIPPED_RESUME", "SKIPPED_RESUME", "TaskLifecycleDriver",
     "&& isLiveResume(token))", ")"),
    ("M23_EXPIRE_UNREPLIED_START", "START_REPLIES", GATE,
     "(a.replied && now - a.started > START_WINDOW_MS)", "(now - a.started > START_WINDOW_MS)"),
    ("M24_NO_REFUSED_CLOSE_RETRY", "DIRECT_REFUSAL", GATE, "if (!retry) {", "if (false) {"),
    ("M25_OVERWRITE_TARGET_WANT", "MULTIPLE_STARTS", "LifecycleAdapter",
     "if (launchId != null) task.pendingTrampolineLaunchIds.offer(launchId);",
     "task.pendingTrampolineLaunchIds.clear();\n                "
     "if (launchId != null) task.pendingTrampolineLaunchIds.offer(launchId);"),
    ("M26_SKIP_LATE_JOINING_ATTEMPT", "LATE_JOIN", GATE,
     "if (caller.claimed.get()) return null;", "if (caller.claimed.get() || caller.close != null) return null;"),
    ("M27_TREAT_IMPLICIT_AS_CROSS_APP", "IMPLICIT_TARGET", GATE,
     "return bundleName == null || bundleName.isEmpty()\n                || bundleName.equals(ActivityThread.currentPackageName());",
     "return bundleName != null && bundleName.equals(ActivityThread.currentPackageName());"),
    ("M28_UNBOUNDED_WARM_RECEIPTS", "WARM_RECEIPT_LIMIT", "TaskRecord",
     "new java.util.concurrent.ArrayBlockingQueue<>(32);", "new java.util.concurrent.ArrayBlockingQueue<>(256);"),
    ("M29_SKIP_V12_REFUSAL_RETRY", "V12_REFUSAL", "TaskLifecycleDriver",
     "PendingOhLaunchGate.finishAfterPause(task.originalRootToken, task.rootOhToken, close);",
     "close.getAsBoolean();"),
    ("M30_DROP_WARM_TARGET_RELEASE", "WARM_TARGET", "TaskLifecycleDriver",
     "if (already) confirmTrampolineReceipts(task, top.token);", ""),
    ("M31_REVIVE_FINISHING_V12_SOURCE", "V12_REFUSAL", "TaskLifecycleDriver",
     "if (task == null || !task.ohForeground || task.finishRequested) return;",
     "if (task == null || !task.ohForeground) return;"),
    ("M32_TRUST_TARGET_WITH_QUEUED_DESTROY", "QUEUED_DESTROY", "TaskLifecycleDriver",
     "if (thread == null || thread.getActivitiesToBeDestroyed().containsKey(token)) return false;",
     "if (thread == null) return false;"),
    ("M33_DROP_CLIENT_RESUME_CALLBACK", "P1", "ActivityClientControllerAdapter",
     "TaskLifecycleDriver.getInstance().onAnyActivityResumed(token);", ""),
    ("M34_ONLY_NOTIFY_AFTER_FIRST_FRAME", "P1", "ActivityClientControllerAdapter",
     "TaskLifecycleDriver.getInstance().onAnyActivityResumed(token);",
     "if (adapter.core.OhTokenRegistry.isFgReported(token)) {\n"
     "            TaskLifecycleDriver.getInstance().onAnyActivityResumed(token);\n        }"),
    ("M35_DROP_EXHAUSTED_CLOSE_CLAIM", "REPEAT_DIRECT", GATE,
     "            caller.timer = null;\n        }\n        AdapterLog.partial",
     "            caller.timer = null;\n            CALLERS.remove(token, caller);\n        }\n"
     "        AdapterLog.partial"),
    ("M36_SKIP_AMS_FALLBACK_REVALIDATION", "INITIAL_DURING_SESSION_DIRECT", GATE,
     "return address != 0L && token != null && !isDestroyed(token)\n"
     "                && OhTokenRegistry.findByOhToken(address) == token;",
     "return true;"),
    ("M37_CLOSE_EMPTY_TASK_BEFORE_DEADLINE", "DESTROY_WHILE_CLOSE_DEFERRED", GATE,
     "return caller == null || (!caller.destroyed && (caller.closeRetriesExhausted\n"
     "                || (caller.close == null && !caller.claimed.get())));",
     "return true;"),
)

STUBS = {
    "android.net.Uri": """package android.net;
        public class Uri {
            public static Uri parse(String uri) { throw new AssertionError(uri); }
        }""",
    "android.content.Intent": """package android.content;
        public class Intent {
            public Intent() {}
            public Intent(Intent other) {}
        }""",
    "android.os.Bundle": """package android.os;
        public class Bundle {
            public int size() { return 0; }
        }""",
    "android.annotation.SystemApi": """package android.annotation;
        public @interface SystemApi {
            enum Client { MODULE_LIBRARIES }
            Client client();
        }""",
    "android.compat.annotation.UnsupportedAppUsage":
        "package android.compat.annotation; public @interface UnsupportedAppUsage {}",
    "libcore.util.NonNull": """package libcore.util;
        @java.lang.annotation.Target(java.lang.annotation.ElementType.TYPE_USE)
        public @interface NonNull {}""",
    "libcore.util.Nullable": """package libcore.util;
        @java.lang.annotation.Target(java.lang.annotation.ElementType.TYPE_USE)
        public @interface Nullable {}""",
    "android.os.IBinder": "package android.os; public class IBinder {}",
    "android.os.Looper": """package android.os;
        public class Looper {
            private static final Looper MAIN = new Looper();
            public static Looper getMainLooper() { return MAIN; }
        }""",
    "android.os.SystemClock": """package android.os;
        public class SystemClock {
            public static long uptimeMillis() { return Handler.now; }
        }""",
    "android.os.Handler": """package android.os;
        import java.util.ArrayList;
        import java.util.Comparator;
        public class Handler {
            static long now;
            record Work(long due, Runnable action) {}
            static final ArrayList<Work> queue = new ArrayList<>();
            public Handler(Looper ignored) {}
            public boolean post(Runnable action) { return postDelayed(action, 0); }
            public boolean postDelayed(Runnable action, long delay) {
                queue.add(new Work(now + delay, action));
                return true;
            }
            public void removeCallbacks(Runnable action) { queue.removeIf(w -> w.action == action); }
            public static int pending() { return queue.size(); }
            public static void advance(long elapsed) {
                long limit = now + elapsed;
                while (!queue.isEmpty()) {
                    queue.sort(Comparator.comparingLong(Work::due));
                    Work work = queue.get(0);
                    if (work.due > limit) break;
                    queue.remove(0);
                    now = work.due;
                    work.action.run();
                }
                now = limit;
            }
        }""",
    "android.app.Activity": """package android.app;
        public class Activity {
            public boolean finishing;
            public static final int FINISH_TASK_WITH_ROOT_ACTIVITY = 1;
            public static final int FINISH_TASK_WITH_ACTIVITY = 2;
            public static final int DONT_FINISH_TASK_WITH_ACTIVITY = 0;
            public boolean isFinishing() { return finishing; }
            public boolean isDestroyed() { return false; }
            public android.content.ComponentName getComponentName() { return null; }
            public android.view.Window getWindow() { return null; }
        }""",
    "android.view.Window": """package android.view;
        public class Window { public View getDecorView() { return null; } }""",
    "android.view.View": """package android.view;
        public class View {
            public boolean post(Runnable action) { throw new AssertionError("unexpected window"); }
            public ViewTreeObserver getViewTreeObserver() { throw new AssertionError("unexpected window"); }
        }""",
    "android.view.ViewTreeObserver": """package android.view;
        public class ViewTreeObserver {
            public interface OnDrawListener { void onDraw(); }
            public void addOnDrawListener(OnDrawListener listener) {}
            public void removeOnDrawListener(OnDrawListener listener) {}
        }""",
    "android.app.ActivityThread": """package android.app;
        import android.os.IBinder;
        import java.util.HashMap;
        import java.util.HashSet;
        import java.util.Map;
        import java.util.Set;
        public class ActivityThread {
            private static final ActivityThread MAIN = new ActivityThread();
            public static final Set<IBinder> finished = new HashSet<>();
            public static final Map<IBinder, Object> destroying = new HashMap<>();
            public static final Map<IBinder, Integer> lifecycle = new HashMap<>();
            public static String currentPackageName() { return "test.app"; }
            public static android.content.pm.IPackageManager getPackageManager() { return null; }
            public static ActivityThread currentActivityThread() { return MAIN; }
            public Activity getActivity(IBinder token) {
                Activity activity = new Activity();
                activity.finishing = finished.contains(token);
                return activity;
            }
            public ActivityClientRecord getActivityClient(IBinder token) {
                return new ActivityClientRecord(lifecycle.getOrDefault(token,
                        android.app.servertransaction.ActivityLifecycleItem.ON_RESUME));
            }
            public Map<IBinder, Object> getActivitiesToBeDestroyed() { return destroying; }
            public static class ActivityClientRecord {
                private final int state;
                ActivityClientRecord(int state) { this.state = state; }
                public int getLifecycleState() { return state; }
            }
        }""",
    "android.app.servertransaction.ActivityLifecycleItem": """package android.app.servertransaction;
        public class ActivityLifecycleItem { public static final int ON_START = 2, ON_RESUME = 3; }""",
    "android.content.ComponentName": """package android.content;
        public record ComponentName(String pkg, String name) {
            public String flattenToShortString() { return pkg + "/" + name; }
            public String getClassName() { return name; }
        }""",
    "adapter.packagemanager.AndroidPackageResolver": """package adapter.packagemanager;
        public class AndroidPackageResolver {
            public static final int LAUNCHER_FLAG_MAIN_LAUNCHER = 1;
            public static final int LAUNCHER_FLAG_HOME = 2;
            public static int queryActivityLauncherFlags(String pkg, String cls) { return 0; }
        }""",
    "adapter.core.OhTokenRegistry": """package adapter.core;
        import android.os.IBinder;
        import java.util.HashMap;
        import java.util.HashSet;
        import java.util.Map;
        import java.util.Set;
        public class OhTokenRegistry {
            public static Runnable onLookup;
            static final Map<Long, IBinder> byAddress = new HashMap<>();
            static final Map<IBinder, Long> nativeTokens = new HashMap<>();
            static final Map<IBinder, Long> taskTokens = new HashMap<>();
            static final Set<IBinder> destroying = new HashSet<>();
            public static final Set<IBinder> awaitingFirstFrame = new HashSet<>();
            public static IBinder put(long address) {
                IBinder binder = new IBinder();
                byAddress.put(address, binder);
                nativeTokens.put(binder, address);
                return binder;
            }
            public static void bindTask(IBinder token, long address) { taskTokens.put(token, address); }
            public static void remove(long address) { nativeTokens.remove(byAddress.remove(address)); }
            public static void removeByAndroidToken(IBinder token) { taskTokens.remove(token); }
            public static IBinder findByOhToken(long address) {
                IBinder token = byAddress.get(address);
                if (onLookup != null) {
                    Runnable hook = onLookup;
                    onLookup = null;
                    hook.run();
                }
                return token;
            }
            public static Long findTaskOhToken(IBinder token) {
                return nativeTokens.getOrDefault(token, taskTokens.get(token));
            }
            public static Long findOhToken(IBinder token) { return nativeTokens.get(token); }
            public static void markDestroying(IBinder token) { destroying.add(token); }
            public static boolean isDestroying(IBinder token) { return destroying.contains(token); }
            public static void ensureLaunchSeq(IBinder token) {}
            public static void setForeground(IBinder token) {}
            public static boolean isFgReported(IBinder token) { return !awaitingFirstFrame.contains(token); }
            public static void setFgReported(IBinder token) { awaitingFirstFrame.remove(token); }
            public static void runAfterLaunchComplete(long address, Runnable work) { work.run(); }
            public static boolean isLaunchFailed(long address) { return false; }
        }""",
    "adapter.core.AdapterLog": """package adapter.core;
        public class AdapterLog {
            public static int partials;
            public static void partial(String t, String m) { ++partials; }
            public static void i(String t, String m) {}
            public static void d(String t, String m) {}
            public static void w(String t, String m, Object... error) {}
            public static void e(String t, String m, Object... error) {}
        }""",
    "android.content.pm.ActivityInfo": """package android.content.pm;
        public class ActivityInfo {
            public String packageName;
            public String name;
        }""",
    "android.content.pm.ResolveInfo": """package android.content.pm;
        public class ResolveInfo {
            public ActivityInfo activityInfo;
        }""",
    "android.content.pm.IPackageManager": """package android.content.pm;
        public interface IPackageManager {
            ResolveInfo resolveIntent(Object intent, String resolvedType, long flags, int userId);
        }""",
    "adapter.activity.CrossProcessResultBridge": """package adapter.activity;
        import android.os.IBinder;
        public final class CrossProcessResultBridge {
            public static final String WANT_PARAM_OH_REQUEST_CODE = "__android_oh_request_code";
            public static final class PendingStart {
                public final IBinder resultTo = null;
                public final String resultWho = null;
                public final int requestCode = -1;
            }
            public static void attachStartRequest(Object i, IBinder t, String w, int r) {}
            public static PendingStart consumeStartRequest(Object i) { return null; }
            public static void registerPendingResult(long a, int r, IBinder t, String w) {}
            public static void cancelPendingResult(long a, int r) {}
            public static void stashFinishResult(IBinder t, Object d) {}
            public static TrampolineTest.Intent takeFinishResult(IBinder t) { return null; }
            public static void onSendResult(long a, int r, int c, String j) {}
        }""",
    "adapter.window.WindowSessionAdapter": """package adapter.window;
        public final class WindowSessionAdapter {
            public static int terminateSession(int sessionId, int result) {
                return adapter.activity.TrampolineTest.terminateSession(sessionId, result);
            }
            public static int terminateSessionWithResult(int sessionId, int result, Object data) {
                return adapter.activity.TrampolineTest.terminateSession(sessionId, result);
            }
            public static int terminateUnconnectedSession(long ohAddr, String pkg, String ab, int code) {
                return Integer.MIN_VALUE;
            }
            public static int terminateUnconnectedSessionWithResult(long ohAddr, String pkg, String ab,
                    int code, Object data) {
                return Integer.MIN_VALUE;
            }
            public static void flushPendingHeadlessTerminate(long ohAddr, boolean isInitial) {}
            public static int ensureSessionForegroundForStart(long ohAddr) { return 0; }
        }""",
}
CASES = ("P1", "P2", "P3", "P4", "P5", "N1", "N2", "N3", "N4", "EDGES", "DIRECT_REFUSAL",
         "OH_NATIVE_FLAGS", "ADAPTER_FLAGS", "START_REPLIES", "MULTIPLE_STARTS", "V12_INITIAL", "STALE_FINISH",
         "SKIPPED_RESUME", "LATE_JOIN", "IMPLICIT_TARGET", "WARM_RECEIPT_LIMIT", "V12_REFUSAL",
         "WARM_TARGET", "QUEUED_DESTROY", "REPEAT_DIRECT", "REPEAT_IN_PROCESS",
         "INITIAL_DURING_SESSION_DIRECT", "INITIAL_DURING_SESSION_IN_PROCESS",
         "REBOUND_DURING_SESSION_DIRECT", "REBOUND_DURING_SESSION_IN_PROCESS", "LIVE_SESSION_FALLBACK",
         "DESTROY_AFTER_REFUSAL", "DESTROY_WHILE_CLOSE_DEFERRED")


def method(source, anchor):
    body = method_body(source, anchor)
    start = source.rfind("\n", 0, source.index(anchor)) + 1
    if anchor.startswith("int ohState"):
        start = source.rfind("\n", 0, start - 1) + 1
    end = source.index("{", source.index(anchor))
    return source[start:end + 1] + body + "}"


def materialize(directory, sources):
    fixture = FIXTURE.read_text()
    scheduler = sources["AppSchedulerBridge"]
    constants = [line for line in scheduler.splitlines()
                 if line.strip().startswith(("static final String WANT_PARAM_ANDROID_",
                                             "private static final int OH_FLAG_"))]
    fixture = fixture.replace("/* WANT_CONSTANTS */", "\n".join(constants))
    queue = re.search(r"(?m)^    final .* pendingTrampolineLaunchIds =\n +new [^;]+;",
                      sources["TaskRecord"])
    if queue is None:
        raise RuntimeError("TaskRecord foreground receipt queue not found")
    fixture = fixture.replace("/* LAUNCH_RECEIPTS */", queue.group())
    for label, (name, anchor) in METHODS.items():
        code = method(sources[name], anchor)
        code = code.replace("adapter.window.WindowSessionAdapter.terminateSessionWithResult",
                            "terminateSessionWithResult")
        code = code.replace("adapter.window.WindowSessionAdapter.terminateSession", "terminateSession")
        code = code.replace("adapter.activity.IntentWantConverter", "IntentWantConverter")
        fixture = fixture.replace(f"/* {label} */", code)
    java = directory / "TrampolineTest.java"
    java.write_text(fixture)
    gate = directory / (GATE + ".java")
    gate.write_text(sources[GATE])
    files = [java, gate]
    for class_name, code in STUBS.items():
        stub = directory / (class_name.replace(".", "/") + ".java")
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text(code)
        files.append(stub)
    return files


def compile_fixture(jdk, directory, sources, json_sources):
    command = [str(jdk / "javac"), "--release", "17", "-d", str(directory),
               *map(str, materialize(directory, sources)), *map(str, json_sources)]
    subprocess.run(command, check=True, timeout=60)


def run_case(jdk, directory, name, expected):
    command = [str(jdk / "java"), "-cp", str(directory), "adapter.activity.TrampolineTest", name]
    result = subprocess.run(command, text=True, capture_output=True, timeout=30)
    print(result.stdout, end="", flush=True)
    print(result.stderr, end="", file=sys.stderr, flush=True)
    if expected == 0:
        marker = any(line.startswith(f"PASS {name} ") for line in result.stdout.splitlines())
    else:
        marker = any(line.startswith(f"BEHAVIOR_FAIL {name}:") for line in result.stderr.splitlines())
    if result.returncode != expected or not marker:
        raise RuntimeError(f"{name}: expected behavior rc={expected} and case marker, got {result.returncode}")


def main():
    names = {name for name, _ in METHODS.values()} | {GATE}
    sources = {name: (JAVA / (name + ".java")).read_text() for name in names}
    mutations = "--selftest-mutations" in sys.argv
    if mutations and mutanchors.only():
        for name, _, file, old, _ in MUTANTS:
            mutanchors.check(name, sources[file], old)
        mutanchors.done(len(MUTANTS))
    configured_aosp = os.environ.get("AOSP_ROOT")
    aosp = aosp_root() if configured_aosp is None else Path(configured_aosp)
    json_sources = sorted((aosp / ORG_JSON).glob("*.java")) if aosp else []
    if configured_aosp is not None:
        required = {"JSON", "JSONArray", "JSONException", "JSONObject", "JSONStringer", "JSONTokener"}
        if not configured_aosp or not required.issubset(path.stem for path in json_sources):
            raise RuntimeError("configured AOSP_ROOT is missing required org.json sources")
    jdk = find_jdk(fail_on_broken=True)
    if not jdk:
        if os.environ.get("JAVA_HOME") or shutil.which("javac"):
            raise RuntimeError("configured JDK and fallbacks failed the compiler probe")
        hostreq.skip(Path(__file__).name, "JDK not available")
    if not json_sources:
        hostreq.skip(Path(__file__).name, "AOSP org.json sources not available")
    with tempfile.TemporaryDirectory(prefix="trampoline-finish-") as private:
        directory = Path(private)
        compile_fixture(jdk, directory, sources, json_sources)
        for case in CASES:
            run_case(jdk, directory, case, 0)
        if mutations:
            for name, case, file, old, new in MUTANTS:
                if sources[file].count(old) != 1:
                    raise RuntimeError(f"{name}: expected one source anchor")
                variant = directory / name
                variant.mkdir()
                compile_fixture(jdk, variant, {**sources, file: sources[file].replace(old, new, 1)},
                                json_sources)
                run_case(jdk, variant, case, 10)
                print(f"{name} KILLED {case}", flush=True)
            print(f"MUTANTS {len(MUTANTS)}/{len(MUTANTS)} KILLED", flush=True)


if __name__ == "__main__":
    main()
