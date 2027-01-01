package adapter.activity;

import adapter.core.AdapterLog;
import adapter.core.OhTokenRegistry;
import android.app.Activity;
import android.app.ActivityThread;
import android.app.servertransaction.ActivityLifecycleItem;
import android.content.ComponentName;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class TrampolineTest {
    static final String TAG = "test";
    static final int RESULT = 42;
    static final String OWN = "test.app";
    static final String FOREIGN = "other.app";
    static final List<String> calls = new ArrayList<>();
    static final Map<Long, String> launchIds = new HashMap<>();
    static final ActivityClientControllerAdapter CLIENT = new ActivityClientControllerAdapter();
    static final LifecycleAdapter LIFECYCLE = new LifecycleAdapter();
    static final AbilitySchedulerBridge SCHEDULER = new AbilitySchedulerBridge();

    static int startRc;
    static int sessionRc;
    static int nativeRc;
    static boolean onMain = true;
    static Runnable duringStart;

    static class ActivityManager {
        static final int START_SUCCESS = 0, START_INTENT_NOT_RESOLVED = -91;
    }

    static class Intent {
        static final String ACTION_MAIN = "android.intent.action.MAIN";
        static final String CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER";
        static final String CATEGORY_HOME = "android.intent.category.HOME";
        static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000, FLAG_ACTIVITY_CLEAR_TASK = 0x00008000;
        static final int FLAG_ACTIVITY_SINGLE_TOP = 0x20000000;
        static final int FLAG_ACTIVITY_RESET_TASK_IF_NEEDED = 0x00200000;
        static final int FLAG_GRANT_READ_URI_PERMISSION = 1, FLAG_GRANT_WRITE_URI_PERMISSION = 2;
        static final int FLAG_GRANT_PERSISTABLE_URI_PERMISSION = 64, FLAG_GRANT_PREFIX_URI_PERMISSION = 128;
        ComponentName component;
        int flags;

        Intent() {}
        Intent(String bundle) { if (bundle != null) component = new ComponentName(bundle, "Target"); }
        int getFlags() { return flags; }
        void setFlags(int value) { flags = value; }
        android.os.Bundle getExtras() { return null; }
        void addFlags(int value) { flags |= value; }
        ComponentName getComponent() { return component; }
        void setComponent(ComponentName value) { component = value; }
        String bundle() { return component == null ? null : component.pkg(); }
        String getAction() { return "view"; }
        String getType() { return null; }
        String getPackage() { return null; }
        boolean hasCategory(String value) { return false; }
        void removeCategory(String value) {}
        void setAction(String value) { throw new AssertionError(value); }
        void addCategory(String value) { throw new AssertionError(value); }
        void setData(android.net.Uri value) { throw new AssertionError(value); }
        void setType(String value) { throw new AssertionError(value); }
        void setDataAndType(android.net.Uri u, String t) { throw new AssertionError(u + ":" + t); }
        void putExtras(android.os.Bundle value) { throw new AssertionError(value); }
    }

    static class AppSchedulerBridge {
        /* WANT_CONSTANTS */
        /* WANT_INTENT */
        /* WANT_FLAGS */

        static String mapOhActionToAndroid(String action) { throw new AssertionError(action); }
        static String mapOhEntityToAndroid(String entity) { throw new AssertionError(entity); }
        static boolean isOhSystemWantParam(String key) { return key.equals("isShellCall"); }
        static android.os.Bundle wantParamsToBundle(org.json.JSONObject params) {
            require(params.length() == 0, "unexpected caller extras");
            return new android.os.Bundle();
        }
        static void probeLog(String message) {
            require(!message.startsWith("[B47-SLA]"), message);
        }
        static final int WIRE_FOREGROUND_FAILED = 8, WIRE_BACKGROUND_NEW = 6, WIRE_INITIAL = 0;
        static void answerFailedLaunch(long address, int state) { throw new AssertionError(state); }
        static void onOhReuse(IBinder token, String json) {}
    }

    static void ohNativeFlags() {
        int newTask = Intent.FLAG_ACTIVITY_NEW_TASK;
        require(AppSchedulerBridge.restoreAndroidIntentFlags(0, null) == newTask,
                "native cold start must have NEW_TASK");
        require(AppSchedulerBridge.buildIntentFromWant(OWN, OWN + ".Target", null).getFlags() == newTask,
                "launch intent without parameters must have NEW_TASK");
        int mapped = AppSchedulerBridge.buildIntentFromWant(OWN, OWN + ".Target",
                "{\"flags\":32769,\"parameters\":{\"isShellCall\":true}}").getFlags();
        require(mapped == (newTask | Intent.FLAG_ACTIVITY_CLEAR_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION),
                "native shell intent maps grants and CLEAR_TASK alongside NEW_TASK");
    }

    static void adapterFlags() throws org.json.JSONException {
        for (int flags : new int[] {0, Intent.FLAG_ACTIVITY_SINGLE_TOP}) {
            org.json.JSONObject params = new org.json.JSONObject()
                    .put("__android_launch_flags", flags).put("__android_adapter_app", true);
            org.json.JSONObject want = new org.json.JSONObject()
                    .put("flags", 0x10008001).put("parameters", params.toString());
            require(AppSchedulerBridge.buildIntentFromWant(OWN, OWN + ".Target", want.toString())
                    .getFlags() == flags, "adapter flags must override all OH flags, including explicit zero");
        }
    }

    static class IntentWantConverter {
        static String abilityNameToClassName(String pkg, String name) { return pkg + "." + name; }
        static android.os.Bundle decodeExtrasJson(String json) { throw new AssertionError(json); }
        static String encodeExtrasJsonForTarget(android.os.Bundle b, String dest) { return null; }

        static class WantParams {
            String bundleName, abilityName, action, uri, type, extrasJson;
            String[] entities, ohParams;
        }

        static WantParams intentToWantTargetOnly(Intent intent) {
            return intentToWant(intent);
        }

        static WantParams intentToWant(Intent intent) {
            WantParams want = new WantParams();
            want.bundleName = intent.bundle();
            if (want.bundleName != null) want.abilityName = "Target";
            else want.action = intent.getAction();
            return want;
        }
    }

    static class InProcessActivityStarter {
        static boolean handOff;
        static class OhHandOff { int launchFlags; }
        static OhHandOff takeOhHandOff(Intent ignored) {
            return handOff ? new OhHandOff() : null;
        }
    }

    static int startNative(String bundle, long caller) {
        calls.add("start:" + caller + ":" + bundle);
        if (duringStart != null) {
            Runnable callback = duringStart;
            duringStart = null;
            callback.run();
        }
        return startRc;
    }

    static class ActivityTaskManagerAdapter {
        /* ATM_START */
        /* ATM_BRIDGE */
        /* ATM_WANT */

        static int nativeStartAbility(String pkg, String name, String action, String uri,
                String type, String[] entities, String extras, long token, int flags, String[] params) {
            if (params != null) {
                for (int i = 0; i + 1 < params.length; i += 2) {
                    if (params[i].equals(PendingOhLaunchGate.WANT_LAUNCH_ID)) {
                        launchIds.put(token, params[i + 1]);
                    }
                }
            }
            return startNative(pkg, token);
        }
        static int mapStartResult(int rc, boolean explicit, Intent intent) {
            return rc == 0 ? 0 : ActivityManager.START_INTENT_NOT_RESOLVED;
        }
        boolean resolvesThroughOh(Intent intent) { return false; }
    }

    static class ActivityManagerAdapter {
        /* AM_BRIDGE */

        void logStub(String what, String why) {}
        static int nativeStartAbility(String pkg, String name, String action, String uri,
                String type, String[] entities, String extras, long token) {
            return startNative(pkg, token);
        }
    }

    static class ActivityClientControllerAdapter {
        static final int OH_STATE_FOREGROUND = 9;
        static final Object sFgReportLock = new Object();
        /* ACC_FINISH */
        /* ACC_CLOSE */
        /* ACC_RESUMED */

        void revealBackStack(IBinder token) {}
        static void noteResumed(IBinder token) {}
        static void maybeHandoffSplashScreen(IBinder token, boolean handleSplashScreenExit) {}
        void reportOhLifecycle(IBinder token, int state, String reason) {}
        static void reclaimOhFocus(IBinder token, String reason) {}
        static int nativeTerminateAbilityByTokenAddr(long address, int result) {
            calls.add("ability:" + address + ":" + result);
            require(!Thread.holdsLock(PendingOhLaunchGate.class), "OH under gate lock");
            return nativeRc;
        }
        static int terminateAbilityWithResult(long address, int result, Intent data) {
            return nativeTerminateAbilityByTokenAddr(address, result);
        }
        static int terminateForTask(long address, int result) {
            return nativeTerminateAbilityByTokenAddr(address, result);
        }
        static int terminateForTaskWithResult(long address, int result, Intent data) {
            return nativeTerminateAbilityByTokenAddr(address, result);
        }
    }

    static class PendingBackStackRegistry {
        static PendingBackStackRegistry getInstance() { return new PendingBackStackRegistry(); }
        void clearFor(IBinder token) {}
    }

    static class TaskActivityRecord {
        enum State { RESUMED, RESUMING, PAUSING, PAUSED, FINISHING, DESTROYED }
        final IBinder token;
        State state = State.RESUMED;
        boolean ownsOhToken, deferred, windowDrawn;
        boolean occludesParent = true;
        TaskActivityRecord(IBinder token) { this.token = token; }
        boolean isLive() { return state != State.FINISHING && state != State.DESTROYED; }
        String shortName() { return "caller"; }
    }

    static class TaskRecord {
        final long rootOhToken;
        final IBinder originalRootToken;
        ComponentName ohRootComponent = new ComponentName(OWN, "Target");
        final int sessionId;
        final TaskActivityRecord rec;
        final boolean inProcess;
        boolean ohForeground = true, terminateRequested, finishRequested, ohDead, ohTerminating, dropped;
        boolean pendingOhStart, finishWasDeferred;
        /* LAUNCH_RECEIPTS */
        Runnable pendingContinuation, pendingTimeout, finishAfterPause;
        IBinder pendingPauseToken;
        String pendingWhat;
        TaskActivityRecord drawWaitFor, pendingFrontStart;
        final ColdStartAck coldStartAck = new ColdStartAck();
        List<Runnable> drawWaitActions = new ArrayList<>();
        TaskActivityRecord stale;
        TaskRecord(long addr, int sessionId, boolean inProcess, IBinder activity) {
            this.rootOhToken = addr;
            this.originalRootToken = OhTokenRegistry.put(addr);
            this.sessionId = sessionId;
            this.inProcess = inProcess;
            rec = new TaskActivityRecord(activity == null ? originalRootToken : activity);
            OhTokenRegistry.bindTask(rec.token, addr);
        }
        boolean contains(TaskActivityRecord record) { return rec == record || stale == record; }
        void touchActiveTime() {}
        void remove(TaskActivityRecord record) {}
        int size() { return rec.state == TaskActivityRecord.State.DESTROYED ? 0 : 1; }
        boolean isEmpty() { return size() == 0; }
        TaskActivityRecord bottom() { return rec; }
        TaskActivityRecord effectiveTop() { return rec; }
        String resolveTaskId() { return "" + sessionId; }
        boolean requestFinishIfLast(TaskActivityRecord record) {
            if (record != rec || !record.isLive()) return false;
            finishRequested = true;
            return true;
        }
        /* REUSE_GUARD */
    }

    static class ColdStartAck {
        void onForegroundTransaction() {}
    }

    static class AdapterTaskManager {
        static final AdapterTaskManager INSTANCE = new AdapterTaskManager();
        static AdapterTaskManager getInstance() { return INSTANCE; }
        final Map<IBinder, TaskRecord> tasks = new HashMap<>();
        TaskRecord taskOf(IBinder token) { return tasks.get(token); }
        TaskRecord inProcessTaskOf(IBinder token) {
            TaskRecord task = taskOf(token);
            return task != null && task.inProcess ? task : null;
        }
        boolean isInProcess(IBinder token) { return inProcessTaskOf(token) != null; }
        TaskActivityRecord recordOf(IBinder token) {
            TaskRecord task = tasks.get(token);
            return task.rec.token == token ? task.rec : task.stale;
        }
        void noteOhState(IBinder token, int state) {}
        void dropTask(TaskRecord task) { tasks.remove(task.originalRootToken); }
        void forgetRecord(TaskRecord task, TaskActivityRecord record) { tasks.remove(record.token); }
        void dump(String why) {}

        /* ON_REMOVED */
    }

    static class TaskLifecycleDriver {
        static final TaskLifecycleDriver INSTANCE = new TaskLifecycleDriver();
        static TaskLifecycleDriver getInstance() { return INSTANCE; }
        final Handler mMain = new Handler(Looper.getMainLooper());
        final Map<TaskRecord, Long> mStopAfterOhStart = new HashMap<>();
        final Map<TaskRecord, Runnable> mHeldBackground = new HashMap<>();
        static final long PAUSE_TIMEOUT_MS = 500;

        /* PAUSE_START */
        /* PAUSE_START_FULL */
        /* ANY_RESUMED */
        /* LIVE_RESUME */
        /* CONFIRM_RECEIPTS */
        /* OH_FOREGROUND */
        /* PAUSED */
        /* RESUME_FAILED_START */
        /* FINISH */
        /* DO_FINISH */
        /* TERMINATE */
        /* CLEAR_FINISH */
        /* AWAIT_PAUSE */
        /* FLUSH_PENDING */
        /* DESTROYED */

        AdapterTaskManager mgr() { return AdapterTaskManager.INSTANCE; }
        static boolean onMain() { return onMain; }
        void runOnMain(Runnable work) {
            if (onMain()) work.run();
            else mMain.post(work);
        }
        void diag(String message) {}
        void ackInitial(TaskRecord task, String reason) {}
        void cancelDrawWait(TaskRecord task) {}
        void completeDrawWait(TaskRecord task, String reason) {}
        void dropTaskOnce(TaskRecord task) {}
        void revealBelow(TaskRecord task, TaskActivityRecord rec) {}
        void scheduleDestroy(TaskRecord task, TaskActivityRecord rec) {}
        void pauseSourceAfterOhStart(IBinder token, String what) {}
        void onActivityResumed(IBinder token) {}
        static boolean firstFrameMaySend(IBinder token) { return true; }
        void sendFinishResult(TaskRecord task, TaskActivityRecord rec, int result, Intent data) {
            calls.add("result:" + result);
        }
        boolean isResumedLike(TaskActivityRecord rec) { return rec.state == TaskActivityRecord.State.RESUMED; }
        boolean schedulePause(TaskActivityRecord rec, boolean finished, boolean userLeaving) {
            calls.add("pause");
            return true;
        }
        void onOhTransactionOnMain(TaskRecord task, int state, boolean newWant) {
            if (state == LifecycleAdapter.OH_STATE_FOREGROUND_NEW) runOnMain(() -> onOhForeground(task));
        }
        void sendForegroundAck(TaskRecord task, String reason) {}
        boolean startPendingIfForeground(TaskRecord task, String reason) { return false; }
        void showRecord(TaskRecord task, TaskActivityRecord rec, boolean resume) { calls.add("resume"); }
        void drainPendingOnResume(TaskRecord task, TaskActivityRecord rec) {}
        void occludeBelow(TaskRecord task, TaskActivityRecord rec) {}
        void requestForegroundAck(TaskRecord task, boolean already) {}
    }

    static class LifecycleAdapter {
        static void cleanupDestroyed(IBinder token) {}
        static final int OH_STATE_INITIAL = 0, OH_STATE_INACTIVE = 1,
                OH_STATE_FOREGROUND_NEW = 2, OH_STATE_BACKGROUND_NEW = 4;
        static LifecycleAdapter getInstance() { return LIFECYCLE; }
        static IBinder getForegroundToken() { return null; }
        static int mapOHToAndroid(int state) { return state; }
        static String ohStateName(int state) { return "" + state; }
        static String androidStateName(int state) { return "" + state; }
        void dispatchByActivityToken(IBinder token, int state) {}

        /* OH_LIFECYCLE */
    }

    static class AbilitySchedulerBridge {
        static final int OH_ABILITY_STATE_INITIAL = 0, OH_ABILITY_STATE_INACTIVE = 1,
                OH_ABILITY_STATE_FOREGROUND_NEW = 5, OH_ABILITY_STATE_BACKGROUND_NEW = 6;
        static String mapLifecycleStateToItem(int wireState) { return "" + wireState; }
        static void armFgWatchdog(long tokenAddr) {}
        static void cancelFgWatchdog(long tokenAddr) {}
        static void armBgWatchdog(long tokenAddr) {}
        static void cancelBgWatchdog(long tokenAddr) {}
        void logBridged(String source, String destination) {}

        /* OH_TRANSACTION */
    }

    static class Session {
        static Runnable beforeReply;

        public static int terminate(int sessionId, int result) {
            if (sessionId <= 0) return -1;
            require(!Thread.holdsLock(PendingOhLaunchGate.class), "OH under gate lock");
            calls.add("session:" + sessionId + ":" + result);
            Runnable hook = beforeReply;
            beforeReply = null;
            if (hook != null) hook.run();
            return sessionRc;
        }
    }

    static void require(boolean value, String message) {
        if (!value) throw new AssertionError(message + " calls=" + calls);
    }

    static TaskRecord task(long address, int sessionId, boolean inProcess, IBinder activity) {
        TaskRecord task = new TaskRecord(address, sessionId, inProcess, activity);
        AdapterTaskManager.INSTANCE.tasks.put(task.originalRootToken, task);
        AdapterTaskManager.INSTANCE.tasks.put(task.rec.token, task);
        return task;
    }

    static void finish(TaskRecord task) {
        require(CLIENT.finishActivity(task.rec.token, RESULT, null, 0), "finish return");
    }

    static int start(TaskRecord task, String bundle) {
        return new ActivityTaskManagerAdapter().startViaOh("startActivity", new Intent(bundle), task.rec.token);
    }

    static void ohState(IBinder token, int state) {
        LIFECYCLE.dispatchOhLifecycleByActivityToken(token, state, false, null);
    }

    static void activated(TaskRecord target, String launchId) {
        foreground(target, launchId, false);
        CLIENT.activityResumed(target.rec.token, false);
    }

    static void foreground(TaskRecord target, String launchId, boolean isNewWant) {
        require(launchId != null, "missing Want launch ID");
        String wantJson = "{\"parameters\":{\"" + PendingOhLaunchGate.WANT_LAUNCH_ID + "\":\""
                + launchId + "\"}}";
        SCHEDULER.onScheduleAbilityTransaction(target.rootOhToken, wantJson,
                AbilitySchedulerBridge.OH_ABILITY_STATE_FOREGROUND_NEW, isNewWant, target.sessionId, OWN);
    }

    static void p1() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        TaskRecord unrelated = task(3, 13, false, null);
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        require(calls.equals(List.of("start:1:" + OWN)), "Path B must wait");
        require(!caller.isUsable(), "a root awaiting close must be excluded from task reuse");
        require(!OhTokenRegistry.isDestroying(caller.rec.token), "wait leaves OH clean eligible");
        CLIENT.activityResumed(unrelated.rec.token, false);
        activated(unrelated, "earlier-start-for-the-same-component");
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN)), "another launch of the same component is insufficient");
        foreground(target, launchIds.get(caller.rootOhToken), true);
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN)), "foreground request must wait for target resume");
        OhTokenRegistry.awaitingFirstFrame.add(target.rec.token);
        CLIENT.activityResumed(target.rec.token, false);
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "matching foreground releases before timeout");
        require(!OhTokenRegistry.isFgReported(target.rec.token), "matching resume releases before first-frame fallback");
        Handler.advance(1500);
        require(OhTokenRegistry.isFgReported(target.rec.token), "first-frame fallback reported the target");
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "resume plus foreground and timeout close once");
    }

    static void p2() {
        TaskRecord caller = task(1, 11, true, new IBinder());
        TaskRecord target = task(2, 12, false, null);
        InProcessActivityStarter.handOff = true;
        require(start(caller, OWN) == 0 && calls.equals(List.of("pause")), "V12 native start waits for pause");
        finish(caller);
        require(calls.equals(List.of("pause", "result:42")), "last finish still waits for activityPaused");
        finish(caller);
        TaskLifecycleDriver.getInstance().onActivityPaused(caller.rec.token);
        require(calls.equals(List.of("pause", "result:42", "start:1:" + OWN)), "V12 last finish flushes before close");
        require(caller.pendingContinuation == null, "continuation cleared");
        finish(caller);
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(caller.terminateRequested, "matching cold foreground and resume release before timeout");
        Handler.advance(1500);
        require(calls.equals(List.of("pause", "result:42", "start:1:" + OWN, "session:11:42")),
                "Path A sends the result and close once");
        require(caller.terminateRequested, "accepted Path A close marked");
    }

    static void p3() {
        TaskRecord caller = task(1, 0, false, null);
        TaskRecord unrelated = task(2, 12, false, null);
        require(new ActivityManagerAdapter().bridgeStartAbility(new Intent(FOREIGN), caller.rec.token) == 0,
                "AM cross-app start accepted");
        finish(caller);
        ohState(unrelated.originalRootToken, LifecycleAdapter.OH_STATE_BACKGROUND_NEW);
        CLIENT.activityResumed(unrelated.rec.token, false);
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + FOREIGN)), "unrelated lifecycle does not release cross-app");
        ohState(caller.originalRootToken, LifecycleAdapter.OH_STATE_BACKGROUND_NEW);
        Handler.advance(499);
        require(calls.equals(List.of("start:1:" + FOREIGN)), "caller BACKGROUND has no target identity");
        Handler.advance(1);
        require(calls.equals(List.of("start:1:" + FOREIGN, "ability:1:42")), "cross-app finish uses the 500 ms bound");
    }

    static void p4() {
        TaskRecord direct = task(1, 11, false, null);
        TaskRecord inProcess = task(2, 12, true, null);
        inProcess.pendingContinuation = () -> calls.add("unrelated continuation");
        finish(direct);
        finish(inProcess);
        require(calls.equals(List.of("session:11:42", "result:42", "session:12:42")), "ordinary finish is synchronous");
        require(Handler.pending() == 0, "ordinary finish schedules nothing");
    }

    static void p5() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord cross = task(2, 12, true, null);
        require(start(caller, OWN) == 0 && start(cross, FOREIGN) == 0, "both timeout controls armed");
        finish(caller);
        finish(cross);
        Handler.advance(499);
        require(calls.size() == 3, "no close before 500ms");
        Handler.advance(1);
        require(calls.size() == 4 && calls.get(3).equals("session:12:42"), "cross-app timeout exactly 500ms");
        Handler.advance(999);
        require(calls.size() == 4, "same-app still waiting at 1499ms");
        Handler.advance(1);
        require(calls.size() == 5 && calls.get(4).equals("session:11:42"), "same-app timeout exactly 1500ms");
        require(Handler.pending() == 0 && AdapterLog.partials == 2, "timeouts each logged and queue cleared");
    }

    static void n1() {
        TaskRecord caller = task(1, 11, false, null);
        startRc = 2097177;
        require(start(caller, OWN) < 0, "failed native start mapped");
        finish(caller);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "native error cannot arm");
    }

    static void n2() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        start(caller, OWN);
        finish(caller);
        finish(caller);
        activated(target, launchIds.get(caller.rootOhToken));
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        finish(caller);
        Handler.advance(2000);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "repeated finish and resume close at most once");
    }

    static void n3() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord died = task(2, 12, true, null);
        TaskRecord target = task(3, 13, false, null);
        TaskRecord late = task(4, 14, false, null);
        start(caller, OWN);
        start(died, OWN);
        start(late, OWN);
        finish(caller);
        finish(died);
        finish(late);
        activated(target, launchIds.get(caller.rootOhToken)); // release already posted
        activated(target, launchIds.get(late.rootOhToken));
        ohState(caller.originalRootToken, LifecycleAdapter.OH_STATE_INITIAL);
        OhTokenRegistry.remove(died.rootOhToken);
        AdapterTaskManager.INSTANCE.onOhRecordRemoved(died.originalRootToken);
        // INITIAL arrives during the last registry lookup, after the release was claimed.
        OhTokenRegistry.onLookup = () -> ohState(late.originalRootToken, LifecycleAdapter.OH_STATE_INITIAL);
        Handler.advance(2000);
        require(calls.equals(List.of("start:1:" + OWN, "start:2:" + OWN, "start:4:" + OWN, "result:42")),
                "INITIAL/death cancel posted release, timers and the late denial");
    }

    static void n4() {
        TaskRecord caller = task(1, 11, true, new IBinder());
        start(caller, OWN);
        finish(caller);
        CLIENT.activityResumed(caller.rec.token, false);
        activated(caller, launchIds.get(caller.rootOhToken));
        Handler.advance(1499);
        require(calls.equals(List.of("start:1:" + OWN, "result:42")), "same OH root cannot release");
        Handler.advance(1);
        require(calls.get(2).equals("session:11:42"), "same-token case still falls back");
    }

    static void edges() {
        TaskRecord first = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        start(first, OWN);
        activated(target, launchIds.get(first.rootOhToken));
        finish(first);
        require(calls.contains("session:11:42") && Handler.pending() == 0, "activation before finish needs no delay");

        TaskRecord older = task(3, 13, false, null);
        start(older, OWN);
        Handler.advance(2001);
        finish(older);
        require(calls.contains("session:13:42") && Handler.pending() == 0, "stale receipt cannot defer");

        TaskRecord task = task(4, 14, true, null);
        start(task, OWN);
        sessionRc = -1;
        nativeRc = -1;
        finish(task);
        Handler.advance(1500);
        require(!task.terminateRequested && !task.isUsable(), "refused deferred close must keep task out of reuse");
        nativeRc = 0;
        Handler.advance(50);
        require(task.terminateRequested && calls.get(calls.size() - 1).equals("ability:4:42"),
                "automatic retry after refusal uses native fallback");

        TaskRecord tokenless = task(5, 15, false, null);
        sessionRc = 0;
        new ActivityManagerAdapter().bridgeStartAbility(new Intent(OWN), null);
        finish(tokenless);
        require(calls.get(calls.size() - 1).equals("session:15:42") && Handler.pending() == 0,
                "tokenless success cannot defer another caller");
    }

    static void directRefusal() {
        TaskRecord caller = task(1, 0, false, null);
        start(caller, OWN);
        nativeRc = -1;
        finish(caller);
        Handler.advance(1500);
        require(calls.equals(List.of("start:1:" + OWN, "ability:1:42")), "first close was refused");
        finish(caller);
        require(calls.size() == 2, "repeated finish does not race the scheduled retry");
        nativeRc = 0;
        Handler.advance(50);
        require(calls.equals(List.of("start:1:" + OWN, "ability:1:42", "ability:1:42")),
                "direct native refusal gets one automatic retry");
    }

    static void repeatFinishAfterRefusal(boolean inProcess) {
        TaskRecord caller = task(1, 0, inProcess, inProcess ? new IBinder() : null);
        nativeRc = -1;
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        Handler.advance(1500);
        Handler.advance(50);
        List<String> expected = new ArrayList<>(List.of("start:1:" + OWN));
        if (inProcess) expected.add("result:42");
        expected.addAll(List.of("ability:1:42", "ability:1:42"));
        require(calls.equals(expected) && !caller.isUsable(), "two refused closes leave the task ending");
        finish(caller);
        Handler.advance(2000);
        require(calls.equals(expected) && Handler.pending() == 0,
                "repeated finish after both refusals sends no close or result");
    }

    static void interruptedFallback(boolean inProcess, boolean initial) {
        TaskRecord caller = task(1, 11, inProcess, inProcess ? new IBinder() : null);
        sessionRc = -1;
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        Session.beforeReply = () -> {
            if (initial) {
                ohState(caller.originalRootToken, LifecycleAdapter.OH_STATE_INITIAL);
                require(PendingOhLaunchGate.isDestroyed(caller.originalRootToken), "INITIAL recorded");
                require(OhTokenRegistry.findByOhToken(caller.rootOhToken) == caller.originalRootToken,
                        "INITIAL witness keeps the original token mapping");
            } else {
                IBinder replacement = OhTokenRegistry.put(caller.rootOhToken);
                require(OhTokenRegistry.findByOhToken(caller.rootOhToken) == replacement
                        && !PendingOhLaunchGate.isDestroyed(caller.originalRootToken),
                        "mapping was replaced without INITIAL");
            }
        };
        Handler.advance(1500);
        Handler.advance(2000);
        List<String> expected = new ArrayList<>(List.of("start:1:" + OWN));
        if (inProcess) expected.add("result:42");
        expected.add("session:11:42");
        require(Session.beforeReply == null, "session IPC reached the injected event");
        require(calls.equals(expected) && Handler.pending() == 0,
                "session failure after invalidation must not dispatch AMS fallback or retry");
    }

    static void liveSessionFallback() {
        TaskRecord direct = task(1, 11, false, null);
        TaskRecord inProcess = task(2, 12, true, new IBinder());
        sessionRc = -1;
        finish(direct);
        finish(inProcess);
        require(calls.equals(List.of("session:11:42", "ability:1:42", "result:42",
                        "session:12:42", "ability:2:42")) && Handler.pending() == 0,
                "ordinary finishes with live tokens fall back to AMS immediately");
    }

    static void destroyAfterRefusal() {
        repeatFinishAfterRefusal(true);
        IBinder root = OhTokenRegistry.findByOhToken(1L);
        TaskRecord task = AdapterTaskManager.INSTANCE.taskOf(root);
        nativeRc = 0;
        TaskLifecycleDriver.getInstance().onActivityDestroyed(task.rec.token);
        require(calls.equals(List.of("start:1:" + OWN, "result:42", "ability:1:42",
                        "ability:1:42", "ability:1:0")) && Handler.pending() == 0,
                "actual last-activity destruction retains its empty-stack close");
    }

    static void destroyWhileCloseDeferred() {
        TaskRecord caller = task(1, 11, true, new IBinder());
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        TaskLifecycleDriver.getInstance().onActivityDestroyed(caller.rec.token);
        Handler.advance(1499);
        require(calls.equals(List.of("start:1:" + OWN, "result:42")),
                "empty-stack cleanup must respect the deferred close");
        Handler.advance(1);
        require(calls.equals(List.of("start:1:" + OWN, "result:42", "session:11:42"))
                && Handler.pending() == 0, "the existing timeout still closes once");
    }

    static void startReplies() {
        TaskRecord first = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        duringStart = () -> {
            Handler.advance(2001);
            finish(first);
            require(!calls.contains("session:11:42"), "finish must hold an outstanding native start");
            activated(target, launchIds.get(first.rootOhToken));
            Handler.advance(0);
            require(!calls.contains("session:11:42"), "foreground alone cannot replace native success");
        };
        require(start(first, OWN) == 0, "native start accepted");
        Handler.advance(0);
        require(calls.contains("session:11:42"), "early foreground and successful reply release finish");

        TaskRecord second = task(3, 13, false, null);
        duringStart = () -> activated(target, launchIds.get(second.rootOhToken));
        require(start(second, OWN) == 0, "second native start accepted");
        finish(second);
        require(calls.contains("session:13:42") && Handler.pending() == 0,
                "foreground before the reply and before finish needs no delay");
    }

    static void multipleStarts() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord first = task(2, 12, false, null);
        TaskRecord second = task(3, 13, false, null);
        require(start(caller, OWN) == 0, "first native start accepted");
        String earlier = launchIds.get(caller.rootOhToken);
        require(start(caller, OWN) == 0, "second native start accepted");
        finish(caller);
        activated(second, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(calls.size() == 2, "second foreground cannot retire the outstanding first start");
        activated(first, earlier);
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN, "start:1:" + OWN, "session:11:42")),
                "both receipts release the caller once");

        TaskRecord reusedCaller = task(4, 14, false, null);
        start(reusedCaller, OWN);
        String firstWant = launchIds.get(reusedCaller.rootOhToken);
        start(reusedCaller, OWN);
        finish(reusedCaller);
        foreground(first, firstWant, false);
        foreground(first, launchIds.get(reusedCaller.rootOhToken), false);
        Handler.advance(0);
        require(!calls.contains("session:14:42"), "two foreground Wants do not substitute for a resume");
        CLIENT.activityResumed(first.rec.token, false);
        Handler.advance(0);
        require(calls.contains("session:14:42"), "reused task retains both Wants until its resume");
    }

    static void skippedResume() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        start(caller, OWN);
        finish(caller);
        ActivityThread.lifecycle.put(target.rec.token, ActivityLifecycleItem.ON_START);
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN)), "ON_START callback cannot release the caller");
        ActivityThread.lifecycle.remove(target.rec.token);
        ActivityThread.finished.add(target.rec.token);
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(1499);
        require(calls.equals(List.of("start:1:" + OWN)), "finished target can report a skipped resume");
        Handler.advance(1);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "skipped resume falls back to the timeout");
    }

    static void queuedDestroy() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        start(caller, OWN);
        finish(caller);
        ActivityThread.destroying.put(target.rec.token, new Object());
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(1499);
        require(calls.equals(List.of("start:1:" + OWN)), "a target queued for destroy cannot release the caller");
        Handler.advance(1);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")), "queued destroy falls back to the timeout");
    }

    static void lateJoin() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord first = task(2, 12, false, null);
        TaskRecord late = task(3, 13, false, null);
        require(start(caller, OWN) == 0, "first native start accepted");
        finish(caller);
        activated(first, launchIds.get(caller.rootOhToken)); // close posted but not claimed
        require(start(caller, OWN) == 0, "concurrent native start accepted before close");
        Handler.advance(0);
        require(calls.size() == 2, "the queued close must recheck the new attempt");
        activated(late, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN, "start:1:" + OWN, "session:11:42")),
                "both starts now complete");
    }

    static void implicitTarget() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, false, null);
        require(start(caller, null) == 0, "implicit start accepted");
        finish(caller);
        Handler.advance(500);
        require(calls.equals(List.of("start:1:null")), "unresolved destination may be same-app");
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(calls.equals(List.of("start:1:null", "session:11:42")), "implicit same-app target can confirm");
    }

    static void warmReceiptLimit() {
        TaskRecord target = task(1, 11, false, null);
        for (int i = 0; i < 100; i++) foreground(target, "warm-" + i, true);
        Handler.advance(0);
        require(target.pendingTrampolineLaunchIds.size() <= 32, "warm reuse receipts have a capacity bound");
    }

    static void warmTarget() {
        TaskRecord caller = task(1, 11, false, null);
        TaskRecord target = task(2, 12, true, null);
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        foreground(target, launchIds.get(caller.rootOhToken), true);
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN, "session:11:42")),
                "a reused target already resumed releases without a second resume report");
    }

    static void v12Refusal() {
        TaskRecord caller = task(1, 11, true, new IBinder());
        InProcessActivityStarter.handOff = true;
        require(start(caller, OWN) == 0 && calls.equals(List.of("pause")), "V12 start awaits pause");
        finish(caller);
        startRc = 2097177;
        sessionRc = -1;
        nativeRc = -1;
        TaskLifecycleDriver.getInstance().onActivityPaused(caller.rec.token);
        require(calls.equals(List.of("pause", "result:42", "start:1:" + OWN, "session:11:42", "ability:1:42"))
                && !caller.isUsable(), "failed V12 start attempts the already-accepted close immediately");
        nativeRc = 0;
        Handler.advance(50);
        require(caller.terminateRequested && calls.get(calls.size() - 1).equals("ability:1:42"),
                "a refused V12 close retries without another Android finish");
    }

    static void v12Initial() {
        TaskRecord caller = task(1, 11, true, new IBinder());
        InProcessActivityStarter.handOff = true;
        require(start(caller, OWN) == 0 && calls.equals(List.of("pause")), "V12 start already accepted by the API");
        finish(caller);
        ohState(caller.originalRootToken, LifecycleAdapter.OH_STATE_INITIAL);
        TaskLifecycleDriver.getInstance().onActivityPaused(caller.rec.token);
        Handler.advance(2000);
        require(calls.equals(List.of("pause", "result:42", "start:1:" + OWN)),
                "INITIAL suppresses close and preserves the already-accepted start");
    }

    static void staleFinish() {
        TaskRecord caller = task(1, 11, true, null);
        TaskRecord target = task(2, 12, false, null);
        caller.stale = new TaskActivityRecord(new IBinder());
        caller.stale.state = TaskActivityRecord.State.FINISHING;
        AdapterTaskManager.INSTANCE.tasks.put(caller.stale.token, caller);
        require(start(caller, OWN) == 0, "native start accepted");
        finish(caller);
        require(!caller.isUsable(), "last finish excludes the task from reuse");
        require(CLIENT.finishActivity(caller.stale.token, RESULT, null, 0), "stale finish return");
        require(!caller.isUsable(), "finishing a stale record cannot reopen the task");
        activated(target, launchIds.get(caller.rootOhToken));
        Handler.advance(0);
        require(calls.equals(List.of("start:1:" + OWN, "result:42", "session:11:42")),
                "only the deferred finish closes the task");
    }

    public static int terminateSession(int sessionId, int result) {
        return Session.terminate(sessionId, result);
    }

    public static int terminateSessionWithResult(int sessionId, int result, Intent data) {
        return Session.terminate(sessionId, result);
    }

    public static void main(String[] args) throws org.json.JSONException {
        String name = args[0];
        try {
            switch (name) {
                case "P1" -> p1();
                case "P2" -> p2();
                case "P3" -> p3();
                case "P4" -> p4();
                case "P5" -> p5();
                case "N1" -> n1();
                case "N2" -> n2();
                case "N3" -> n3();
                case "N4" -> n4();
                case "EDGES" -> edges();
                case "DIRECT_REFUSAL" -> directRefusal();
                case "REPEAT_DIRECT" -> repeatFinishAfterRefusal(false);
                case "REPEAT_IN_PROCESS" -> repeatFinishAfterRefusal(true);
                case "INITIAL_DURING_SESSION_DIRECT" -> interruptedFallback(false, true);
                case "INITIAL_DURING_SESSION_IN_PROCESS" -> interruptedFallback(true, true);
                case "REBOUND_DURING_SESSION_DIRECT" -> interruptedFallback(false, false);
                case "REBOUND_DURING_SESSION_IN_PROCESS" -> interruptedFallback(true, false);
                case "LIVE_SESSION_FALLBACK" -> liveSessionFallback();
                case "DESTROY_AFTER_REFUSAL" -> destroyAfterRefusal();
                case "DESTROY_WHILE_CLOSE_DEFERRED" -> destroyWhileCloseDeferred();
                case "OH_NATIVE_FLAGS" -> ohNativeFlags();
                case "ADAPTER_FLAGS" -> adapterFlags();
                case "START_REPLIES" -> startReplies();
                case "MULTIPLE_STARTS" -> multipleStarts();
                case "V12_INITIAL" -> v12Initial();
                case "STALE_FINISH" -> staleFinish();
                case "SKIPPED_RESUME" -> skippedResume();
                case "QUEUED_DESTROY" -> queuedDestroy();
                case "LATE_JOIN" -> lateJoin();
                case "IMPLICIT_TARGET" -> implicitTarget();
                case "WARM_RECEIPT_LIMIT" -> warmReceiptLimit();
                case "WARM_TARGET" -> warmTarget();
                case "V12_REFUSAL" -> v12Refusal();
                default -> throw new IllegalArgumentException(name);
            }
        } catch (AssertionError e) {
            System.err.println("BEHAVIOR_FAIL " + name + ": " + e.getMessage());
            System.exit(10);
        }
        System.out.println("PASS " + name + " " + calls);
    }
}
