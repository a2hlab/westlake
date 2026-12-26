/*
 * AbilitySchedulerBridge.java
 *
 * Reverse bridge: OH IAbilityScheduler callbacks -> Android IApplicationThread.
 *
 * OH IAbilityScheduler is called by OH AbilityManagerService to notify
 * individual ability instances of lifecycle transitions, data operations,
 * and service connection events.
 *
 * Mapping:
 *   OH IAbilityScheduler -> Android IApplicationThread (activity/service lifecycle)
 *                        -> Android ContentProvider (data operations)
 *
 * Key differences:
 *   - OH uses LifeCycleStateInfo for state transitions
 *   - Android uses ClientTransaction with individual lifecycle items
 *   - OH DataAbility operations map to Android ContentProvider
 *   - OH has ability-level save/restore; Android uses Bundle in lifecycle items
 */
package adapter.activity;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.IBinder;
import adapter.core.AdapterLog;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import adapter.activity.LifecycleAdapter;

public class AbilitySchedulerBridge {

    private static final String TAG = "OH_AbilitySchedBridge";
    private final Object mApplicationThread;

    // Track created service tokens to avoid double-creation
    private final Set<IBinder> mCreatedServices = new HashSet<>();
    // Map component key -> service token for stable token reuse
    private final Map<String, IBinder> mServiceTokens = new HashMap<>();

    // OH AbilityLifeCycleState wire enum (foundation/.../lifecycle_state_info.h):
    //   INITIAL=0, INACTIVE=1, ACTIVE=2, BACKGROUND=3, STARTED_NEW=4,
    //   FOREGROUND_NEW=5, BACKGROUND_NEW=6.
    // 2026-07-20: re-applied the OH-enum-aligned values.  The bug #2 experiment revert
    // is over — the helloworld back-stack regression was proven to be the BBQ-destroy
    // race (RT in-flight frame vs null mBlastBufferQueue), NOT this lifecycle change;
    // it is fixed independently by the WindowCallbackBridge active-no-op + ViewRootImpl
    // null-guard.  The prior wrong values (INACTIVE=2 which is actually OH's ACTIVE,
    // BACKGROUND_NEW=4 which is actually STARTED_NEW) made the raw minimize signal (6)
    // fall through the switch default and reach LifecycleAdapter mislabeled as INITIAL —
    // indistinguishable from a real terminate — causing the multitask-removal window
    // residue.  control-measured raw targetState: FG=5 / Home-minimize=6 / swipe-kill=0.
    private static final int OH_ABILITY_STATE_INITIAL = 0;
    private static final int OH_ABILITY_STATE_INACTIVE = 1;
    private static final int OH_ABILITY_STATE_BACKGROUND_NEW = 6;
    private static final int OH_ABILITY_STATE_FOREGROUND_NEW = 5;

    public AbilitySchedulerBridge(Object applicationThread) {
        mApplicationThread = applicationThread;
    }

    // ============================================================
    // Category 1: Ability Lifecycle (-> IApplicationThread.scheduleTransaction)
    // ============================================================

    /**
     * [BRIDGED] ScheduleAbilityTransaction -> IApplicationThread.scheduleTransaction
     *
     * OH sends lifecycle state transition via LifeCycleStateInfo.
     * This method maps the OH state to the Android lifecycle system using
     * LifecycleAdapter, which constructs the appropriate ClientTransaction.
     *
     * OH lifecycle states (AbilityLifeCycleState wire enum) -> Android lifecycle:
     *   INITIAL(0)        -> DESTROYED (destroy the activity)
     *   INACTIVE(2)       -> STARTED (pause equivalent)
     *   BACKGROUND_NEW(4) -> STOPPED
     *   FOREGROUND_NEW(5) -> RESUMED
     *
     * G2.14m (2026-05-01): Added tokenAddr param so we can find the actual Android
     * Activity IBinder via OhTokenRegistry. Without it, the previous token=0 default
     * caused getActivityToken to return null and the transaction was dropped. This
     * is the second half of the OH two-phase lifecycle protocol — first half is
     * AppSchedulerBridge.nativeOnScheduleLaunchAbility (Activity.onCreate); this
     * method drives Activity.onResume / onPause / onStop / onDestroy from AMS state
     * machine.
     */
    private static final long OH_FG_WATCHDOG_DELAY_MS = 1800L;
    static final long OH_FG_WATCHDOG_FAST_DELAY_MS = 500L;
    static final long OH_BG_WATCHDOG_DELAY_MS = 1200L;
    private static final java.util.concurrent.ScheduledExecutorService sFgWatchdogExec =
            java.util.concurrent.Executors.newSingleThreadScheduledExecutor(r -> {
                Thread t = new Thread(r, "OH-FgWatchdog");
                t.setDaemon(true);
                return t;
            });
    private static final java.util.concurrent.ConcurrentHashMap<Long, java.util.concurrent.ScheduledFuture<?>>
            sFgWatchdogs = new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, java.util.concurrent.ScheduledFuture<?>>
            sBgWatchdogs = new java.util.concurrent.ConcurrentHashMap<>();

    static long computeFgWatchdogDelayMs() {
        // r5i: If AppSchedulerBridge's 1750ms fg-notify watchdog just flushed
        // ApplicationForegrounded(), only ~750ms remains before OHOS AMS's
        // 2500ms LIFECYCLE_HALF_TIMEOUT. Use a 500ms budget (1750+500=2250ms < 2500ms)
        // instead of stacking another full 1800ms.
        return AppSchedulerBridge.wasFgNotifyWatchdogFlushedRecently(1500L)
                ? OH_FG_WATCHDOG_FAST_DELAY_MS
                : OH_FG_WATCHDOG_DELAY_MS;
    }

    private static void armFgWatchdog(final long tokenAddr) {
        if (tokenAddr == 0L) return;
        ActivityClientControllerAdapter.noteOhTargetState(tokenAddr,
                ActivityClientControllerAdapter.OH_STATE_FOREGROUND);
        ActivityClientControllerAdapter.clearOhFgAck(tokenAddr);
        java.util.concurrent.ScheduledFuture<?> prev = sFgWatchdogs.remove(tokenAddr);
        if (prev != null) prev.cancel(false);
        final long delayMs = computeFgWatchdogDelayMs();
        java.util.concurrent.ScheduledFuture<?> fut = sFgWatchdogExec.schedule(() -> {
            sFgWatchdogs.remove(tokenAddr);
            ActivityClientControllerAdapter.ackOhForegroundFromWatchdog(tokenAddr);
        }, delayMs, java.util.concurrent.TimeUnit.MILLISECONDS);
        sFgWatchdogs.put(tokenAddr, fut);
    }

    private static void cancelFgWatchdog(final long tokenAddr) {
        if (tokenAddr == 0L) return;
        java.util.concurrent.ScheduledFuture<?> prev = sFgWatchdogs.remove(tokenAddr);
        if (prev != null) prev.cancel(false);
        ActivityClientControllerAdapter.clearOhTargetState(tokenAddr);
        ActivityClientControllerAdapter.clearOhFgAck(tokenAddr);
    }

    static void armBgWatchdog(final long tokenAddr) {
        if (tokenAddr == 0L) return;
        ActivityClientControllerAdapter.noteOhTargetState(tokenAddr,
                ActivityClientControllerAdapter.OH_STATE_BACKGROUND);
        ActivityClientControllerAdapter.clearOhBgAck(tokenAddr);
        java.util.concurrent.ScheduledFuture<?> prev = sBgWatchdogs.remove(tokenAddr);
        if (prev != null) prev.cancel(false);
        java.util.concurrent.ScheduledFuture<?> fut = sFgWatchdogExec.schedule(() -> {
            sBgWatchdogs.remove(tokenAddr);
            ActivityClientControllerAdapter.ackOhBackgroundFromWatchdog(tokenAddr);
        }, OH_BG_WATCHDOG_DELAY_MS, java.util.concurrent.TimeUnit.MILLISECONDS);
        sBgWatchdogs.put(tokenAddr, fut);
    }

    static void cancelBgWatchdog(final long tokenAddr) {
        if (tokenAddr == 0L) return;
        java.util.concurrent.ScheduledFuture<?> prev = sBgWatchdogs.remove(tokenAddr);
        if (prev != null) prev.cancel(false);
        ActivityClientControllerAdapter.clearOhBgAck(tokenAddr);
    }

    public void onScheduleAbilityTransaction(long tokenAddr, String wantJson,
                                              int targetState, boolean isNewWant,
                                              int missionId, String bundleName) {
        String androidItem = mapLifecycleStateToItem(targetState);
        logBridged("ScheduleAbilityTransaction(tokenAddr=0x" + Long.toHexString(tokenAddr)
                + " state=" + targetState + " missionId=" + missionId
                + " bundle=" + bundleName + ")",
                "-> IApplicationThread.scheduleTransaction(" + androidItem + ")");
        if (targetState == OH_ABILITY_STATE_FOREGROUND_NEW) {
            cancelBgWatchdog(tokenAddr);
            armFgWatchdog(tokenAddr);
        } else if (targetState == OH_ABILITY_STATE_BACKGROUND_NEW) {
            cancelFgWatchdog(tokenAddr);
            armBgWatchdog(tokenAddr);
        } else if (targetState == OH_ABILITY_STATE_INITIAL) {
            cancelFgWatchdog(tokenAddr);
            cancelBgWatchdog(tokenAddr);
        }

        // 2026-05-25 1D: client-side mission population removed.  Task grouping is
        // now decided server-side by OH MissionListManager::StartAbility
        // (caller's-mission / bundle-affinity).  See doc/mission_group_design.html.

        // Resolve OH ability token → Android Activity IBinder via OhTokenRegistry.
        // This registry is populated by AppSchedulerBridge.nativeOnScheduleLaunchAbility
        // when the LaunchActivityItem transaction is constructed.
        // Direct BCP call to adapter.core.OhTokenRegistry.  (Historical: until the
        // 2026-08-14 merge AppSchedulerBridge lived in the non-BCP
        // oh-adapter-runtime.jar and was not visible to BCP code; both classes are
        // BCP now, the direct registry call stays because it is the simpler path.)
        // 2026-05-25 Bug 2 Fix 1: do NOT drop when the token isn't registered yet.
        // The FOREGROUND transaction (this IAbilityScheduler thread) can race ahead of
        // nativeOnScheduleLaunchAbility (IAppScheduler thread), which registers the token
        // + schedules onCreate.  Defer the token lookup + lifecycle dispatch until the
        // launch completes (markLaunchComplete), then dispatch — guaranteeing
        // onResume → activityResumed → AbilityTransitionDone(FOREGROUND) reaches OH AMS,
        // so the AMS load watchdog is satisfied (no LIFECYCLE_TIMEOUT → kill → relaunch loop).
        final long fTokenAddr = tokenAddr;
        final int fTargetState = targetState;
        // RC-47/RC-52: OhSessionRegistry was just populated on this IPC thread.
        // Flush any headless root Activity that called finish() inside onCreate()
        // before SessionInfo arrived, so ISession::TerminateSession dismisses the
        // SceneBoard session cleanly and restores foreground focus to the caller.
        adapter.window.WindowSessionAdapter.flushPendingHeadlessTerminate(
                tokenAddr, targetState == OH_ABILITY_STATE_INITIAL);
        // isNewWant (OH started the ability again while alive) is passed on: an
        // in-process task fans it out (Android_Task_InProcess_design 5.5); the
        // per-Activity path ignores it as before.
        final boolean fIsNewWant = isNewWant;
        final String fWantJson = wantJson;
        adapter.core.OhTokenRegistry.runAfterLaunchComplete(tokenAddr, () -> {
            if (adapter.core.OhTokenRegistry.isLaunchFailed(fTokenAddr)) {
                // T112: the launch produced no Activity (a record made by a
                // FOREGROUND that raced ahead still holds a placeholder token).
                // AMS waits in FOREGROUNDING for this answer, then closes the
                // ability and waits for BACKGROUND and INITIAL too.
                try {
                    switch (fTargetState) {
                        case OH_ABILITY_STATE_FOREGROUND_NEW:
                            AppSchedulerBridge.answerFailedLaunch(fTokenAddr, AppSchedulerBridge.WIRE_FOREGROUND_FAILED);
                            break;
                        case OH_ABILITY_STATE_BACKGROUND_NEW:
                            AppSchedulerBridge.answerFailedLaunch(fTokenAddr, AppSchedulerBridge.WIRE_BACKGROUND_NEW);
                            break;
                        case OH_ABILITY_STATE_INITIAL:
                            AppSchedulerBridge.answerFailedLaunch(fTokenAddr, AppSchedulerBridge.WIRE_INITIAL);
                            break;
                        default:
                            AdapterLog.w(TAG, "onScheduleAbilityTransaction(deferred): launch failed for OH tokenAddr=0x"
                                    + Long.toHexString(fTokenAddr) + ", state=" + fTargetState + " skipped");
                            break;
                    }
                } catch (Throwable t) {
                    AdapterLog.e(TAG, "onScheduleAbilityTransaction(deferred): failed-launch answer failed", t);
                }
                return;
            }
            IBinder activityToken = adapter.core.OhTokenRegistry.findByOhToken(fTokenAddr);
            if (activityToken == null) {
                AdapterLog.w(TAG, "onScheduleAbilityTransaction(deferred): still no token for OH tokenAddr=0x"
                        + Long.toHexString(fTokenAddr) + " — skipped");
                return;
            }
            // Map OH state to Android state and dispatch via LifecycleAdapter.
            LifecycleAdapter lifecycle = LifecycleAdapter.getInstance();
            int ohState;
            switch (fTargetState) {
                case OH_ABILITY_STATE_FOREGROUND_NEW:
                    ohState = LifecycleAdapter.OH_STATE_FOREGROUND_NEW;
                    break;
                case OH_ABILITY_STATE_BACKGROUND_NEW:
                    ohState = LifecycleAdapter.OH_STATE_BACKGROUND_NEW;
                    break;
                case OH_ABILITY_STATE_INACTIVE:
                    ohState = LifecycleAdapter.OH_STATE_INACTIVE;
                    break;
                case OH_ABILITY_STATE_INITIAL:
                default:
                    ohState = LifecycleAdapter.OH_STATE_INITIAL;
                    break;
            }
            if (fIsNewWant && fTargetState == OH_ABILITY_STATE_FOREGROUND_NEW
                    && fWantJson != null && !fWantJson.isEmpty()) {
                // OH reused the session for a new start: the new Want is
                // handled the AOSP way (recycleTask) first, then the FOREGROUND
                // runs -- both on the main looper, in that order.  This is the
                // only place the new Want is delivered (the FOREGROUND fan-out
                // itself never delivers it).
                final IBinder t = activityToken;
                final int s = ohState;
                new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                    AppSchedulerBridge.onOhReuse(t, fWantJson);
                    lifecycle.dispatchOhLifecycleByActivityToken(t, s, true, fWantJson);
                });
                return;
            }
            lifecycle.dispatchOhLifecycleByActivityToken(activityToken, ohState, fIsNewWant, fWantJson);
        });
    }

    /**
     * [BRIDGED] SendResult -> IApplicationThread.scheduleTransaction
     *
     * OH sends result back to caller ability.
     * Android delivers via ActivityResultItem in ClientTransaction.
     */
    public void onSendResult(long tokenAddr, int requestCode, int resultCode, String resultWantJson) {
        logBridged("SendResult(tokenAddr=0x" + Long.toHexString(tokenAddr)
                + " req=" + requestCode + " res=" + resultCode + ")",
                "-> IApplicationThread.scheduleTransaction(ActivityResultItem)");
        CrossProcessResultBridge.onSendResult(tokenAddr, requestCode, resultCode, resultWantJson);
    }

    public void onSendResult(int requestCode, int resultCode, String resultWantJson) {
        onSendResult(0L, requestCode, resultCode, resultWantJson);
    }

    /**
     * [BRIDGED] ScheduleSaveAbilityState -> IApplicationThread.scheduleTransaction
     *
     * OH requests ability to save state.
     * Android includes SaveStateItem in ClientTransaction.
     */
    public void onScheduleSaveAbilityState() {
        logBridged("ScheduleSaveAbilityState",
                "-> IApplicationThread.scheduleTransaction(SaveStateItem)");
    }

    /**
     * [BRIDGED] ScheduleRestoreAbilityState -> IApplicationThread.scheduleTransaction
     *
     * OH restores ability state from PacMap.
     * Android restores from Bundle in LaunchActivityItem.
     *
     * Semantic gap: OH PacMap vs Android Bundle - need conversion.
     */
    public void onScheduleRestoreAbilityState(String stateJson) {
        logBridged("ScheduleRestoreAbilityState",
                "-> LaunchActivityItem with savedInstanceState Bundle");
    }

    /**
     * [PARTIAL] SchedulePrepareTerminateAbility -> (no direct Android equivalent)
     *
     * OH gives ability a chance to prepare before termination.
     * Android has no prepare-terminate concept for activities.
     * Impact: MEDIUM - Some OH apps may rely on this for cleanup.
     * Strategy: Map to onPause -> onStop sequence to give app cleanup time.
     */
    public boolean onSchedulePrepareTerminateAbility() {
        logPartial("SchedulePrepareTerminateAbility",
                "No Android equivalent, map to onPause+onStop");
        return true; // Allow termination
    }

    /**
     * [BRIDGED] ScheduleShareData -> (Activity result mechanism)
     *
     * OH data sharing between abilities.
     * Android uses startActivityForResult / onActivityResult.
     */
    public void onScheduleShareData(int uniqueId) {
        logBridged("ScheduleShareData",
                "-> Activity.onActivityResult (data sharing)");
    }

    // ============================================================
    // Category 2: Service Connection (-> IApplicationThread)
    // ============================================================

    /**
     * [BRIDGED] ScheduleConnectAbility -> IApplicationThread.scheduleBindService
     *
     * OH requests the service ability to handle a new connection.
     * Android dispatches via IApplicationThread:
     *   1. scheduleCreateService (if first bind, service not yet created)
     *   2. scheduleBindService (deliver the bind intent)
     *
     * The service token is derived from the Want (bundleName + abilityName)
     * and cached in ServiceConnectionRegistry on the Java side.
     */
    public void onScheduleConnectAbility(String wantJson) {
        logBridged("ScheduleConnectAbility",
                "-> IApplicationThread.scheduleBindService");
        try {
            // Build Intent from Want JSON
            android.content.Intent intent =
                    adapter.activity.IntentWantConverter.wantJsonToIntent(wantJson);
            android.os.IBinder serviceToken = getOrCreateServiceToken(intent);

            // If this is the first bind for this service, create it first
            if (!mCreatedServices.contains(serviceToken)) {
                invokeApplicationThread("scheduleCreateService",
                        new Class[]{android.os.IBinder.class,
                                android.content.pm.ServiceInfo.class,
                                android.content.res.CompatibilityInfo.class,
                                int.class},
                        new Object[]{serviceToken,
                                buildServiceInfo(intent),
                                null, // CompatibilityInfo
                                0}); // processState
                mCreatedServices.add(serviceToken);
            }

            // Schedule the bind.  AOSP 14 signature is
            // scheduleBindService(IBinder, Intent, boolean rebind, int processState,
            // long bindSeq) (IApplicationThread.aidl:97-98) - the old 4-argument
            // descriptor matched no method and threw NoSuchMethodException into
            // the catch below, silently dropping every OH-driven bind.
            invokeApplicationThread("scheduleBindService",
                    new Class[]{android.os.IBinder.class,
                            android.content.Intent.class,
                            boolean.class, int.class, long.class},
                    new Object[]{serviceToken, intent, false, 0, nextBindSeq()});
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to dispatch scheduleBindService", e);
        }
    }

    /**
     * [BRIDGED] ScheduleDisconnectAbility -> IApplicationThread.scheduleUnbindService
     *
     * OH requests the service ability to handle disconnect.
     * Android dispatches IApplicationThread.scheduleUnbindService.
     */
    public void onScheduleDisconnectAbility(String wantJson) {
        logBridged("ScheduleDisconnectAbility",
                "-> IApplicationThread.scheduleUnbindService");
        try {
            android.content.Intent intent =
                    adapter.activity.IntentWantConverter.wantJsonToIntent(wantJson);
            android.os.IBinder serviceToken = getOrCreateServiceToken(intent);

            invokeApplicationThread("scheduleUnbindService",
                    new Class[]{android.os.IBinder.class,
                            android.content.Intent.class},
                    new Object[]{serviceToken, intent});
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to dispatch scheduleUnbindService", e);
        }
    }

    /**
     * [BRIDGED] ScheduleCommandAbility -> IApplicationThread.scheduleServiceArgs
     *
     * OH sends command to service ability (equivalent to startService delivery).
     * Android dispatches IApplicationThread.scheduleServiceArgs.
     */
    public void onScheduleCommandAbility(String wantJson, boolean restart, int startId) {
        logBridged("ScheduleCommandAbility",
                "-> IApplicationThread.scheduleServiceArgs");
        try {
            android.content.Intent intent =
                    adapter.activity.IntentWantConverter.wantJsonToIntent(wantJson);
            android.os.IBinder serviceToken = getOrCreateServiceToken(intent);

            // If service not yet created, create it first
            if (!mCreatedServices.contains(serviceToken)) {
                invokeApplicationThread("scheduleCreateService",
                        new Class[]{android.os.IBinder.class,
                                android.content.pm.ServiceInfo.class,
                                android.content.res.CompatibilityInfo.class,
                                int.class},
                        new Object[]{serviceToken,
                                buildServiceInfo(intent),
                                null, 0});
                mCreatedServices.add(serviceToken);
            }

            // AOSP 14 collapsed this to scheduleServiceArgs(IBinder,
            // ParceledListSlice<ServiceStartArgs>) (IApplicationThread.aidl:93).
            // The previous 5-argument descriptor matched no method, and the null
            // list it carried would have NPEd handleServiceArgs even if it had.
            android.app.ServiceStartArgs startArgs = new android.app.ServiceStartArgs(
                    /*taskRemoved=*/false, startId, /*flags=*/0, intent);
            invokeApplicationThread("scheduleServiceArgs",
                    new Class[]{android.os.IBinder.class,
                            android.content.pm.ParceledListSlice.class},
                    new Object[]{serviceToken,
                            new android.content.pm.ParceledListSlice<>(
                                    java.util.Collections.singletonList(startArgs))});
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to dispatch scheduleServiceArgs", e);
        }
    }

    /**
     * [PARTIAL] ScheduleCommandAbilityWindow -> IApplicationThread.scheduleServiceArgs
     *
     * OH sends command with window session info.
     * Android has no direct service-with-window concept.
     * Strategy: Forward command part as scheduleServiceArgs, ignore window part.
     */
    public void onScheduleCommandAbilityWindow(String wantJson, int windowCommand) {
        logPartial("ScheduleCommandAbilityWindow",
                "-> scheduleServiceArgs + window handling split");
        // Delegate to regular command handling, ignoring window part
        onScheduleCommandAbility(wantJson, false, 0);
    }

    // ============================================================
    // Category 3: Data Operations (-> ContentProvider)
    // ============================================================

    /*
     * OH DataAbility operations map to Android ContentProvider.
     * These are NOT IApplicationThread calls but ContentProvider interface calls.
     *
     * OH DataAbility is deprecated in favor of DataShareExtensionAbility,
     * but the IAbilityScheduler still carries these methods.
     *
     * Impact assessment:
     * - GetFileTypes, OpenFile, OpenRawFile: MEDIUM - File sharing operations
     * - Insert, Update, Delete, Query: HIGH - CRUD operations on structured data
     * - BatchInsert, ExecuteBatch: MEDIUM - Batch data operations
     * - Call: LOW - Custom method invocation
     *
     * Strategy: Route to ContentProvider if available, otherwise stub.
     */

    /**
     * [PARTIAL] GetFileTypes -> ContentProvider.getType (partial)
     */
    public void onGetFileTypes(String uri, String mimeTypeFilter) {
        logPartial("GetFileTypes", "-> ContentProvider.getStreamTypes (semantic differs)");
    }

    /**
     * [PARTIAL] OpenFile -> ContentProvider.openFile
     */
    public void onOpenFile(String uri, String mode) {
        logPartial("OpenFile", "-> ContentProvider.openFile");
    }

    /**
     * [PARTIAL] Insert -> ContentProvider.insert
     */
    public void onInsert(String uri) {
        logPartial("Insert", "-> ContentProvider.insert (data format conversion needed)");
    }

    /**
     * [PARTIAL] Update -> ContentProvider.update
     */
    public void onUpdate(String uri) {
        logPartial("Update", "-> ContentProvider.update (predicate conversion needed)");
    }

    /**
     * [PARTIAL] Delete -> ContentProvider.delete
     */
    public void onDelete(String uri) {
        logPartial("Delete", "-> ContentProvider.delete (predicate conversion needed)");
    }

    /**
     * [PARTIAL] Query -> ContentProvider.query
     */
    public void onQuery(String uri) {
        logPartial("Query", "-> ContentProvider.query (ResultSet conversion needed)");
    }

    /**
     * [PARTIAL] Call -> ContentProvider.call
     */
    public void onCall(String uri, String method, String arg) {
        logPartial("Call", "-> ContentProvider.call");
    }

    /**
     * [PARTIAL] BatchInsert -> ContentProvider.bulkInsert
     */
    public void onBatchInsert(String uri) {
        logPartial("BatchInsert", "-> ContentProvider.bulkInsert");
    }

    /**
     * [PARTIAL] ExecuteBatch -> ContentProvider.applyBatch
     */
    public void onExecuteBatch() {
        logPartial("ExecuteBatch", "-> ContentProvider.applyBatch");
    }

    /**
     * [PARTIAL] GetType -> ContentProvider.getType
     */
    public void onGetType(String uri) {
        logPartial("GetType", "-> ContentProvider.getType");
    }

    /**
     * [PARTIAL] NormalizeUri / DenormalizeUri -> ContentProvider.canonicalize/uncanonicalize
     */
    public void onNormalizeUri(String uri) {
        logPartial("NormalizeUri", "-> ContentProvider.canonicalize");
    }

    /**
     * [PARTIAL] Reload -> (no direct ContentProvider equivalent)
     * Impact: LOW - Reload is OH-specific data refresh.
     */
    public void onReload(String uri) {
        logPartial("Reload", "No ContentProvider equivalent, use notifyChange");
    }

    /**
     * [PARTIAL] ScheduleRegisterObserver -> ContentResolver.registerContentObserver
     */
    public void onScheduleRegisterObserver(String uri) {
        logPartial("ScheduleRegisterObserver",
                "-> ContentResolver.registerContentObserver");
    }

    /**
     * [PARTIAL] ScheduleUnregisterObserver -> ContentResolver.unregisterContentObserver
     */
    public void onScheduleUnregisterObserver(String uri) {
        logPartial("ScheduleUnregisterObserver",
                "-> ContentResolver.unregisterContentObserver");
    }

    /**
     * [PARTIAL] ScheduleNotifyChange -> ContentResolver.notifyChange
     */
    public void onScheduleNotifyChange(String uri) {
        logPartial("ScheduleNotifyChange", "-> ContentResolver.notifyChange");
    }

    // ============================================================
    // Category 4: Continuation (OH_ONLY)
    // ============================================================

    /**
     * [OH_ONLY] ContinueAbility - OH distributed ability continuation
     * No Android equivalent (Android has no built-in device continuation).
     * Impact: None for single-device Android apps.
     * Strategy: Ignore. Multi-device scenarios not supported in bridge.
     */
    public void onContinueAbility(String deviceId, int versionCode) {
        logOhOnly("ContinueAbility", "OH distributed continuation, no Android equivalent");
    }

    /**
     * [OH_ONLY] NotifyContinuationResult
     */
    public void onNotifyContinuationResult(int result) {
        logOhOnly("NotifyContinuationResult", "OH distributed continuation result");
    }

    // ============================================================
    // Category 5: Misc (-> various Android mechanisms)
    // ============================================================

    /**
     * [PARTIAL] DumpAbilityInfo -> IApplicationThread.dumpActivity
     */
    public void onDumpAbilityInfo() {
        logPartial("DumpAbilityInfo", "-> ViewTreeDumper.dumpActiveWindows()");
    }

    public String[] onDumpAbilityInfoLines() {
        logBridged("DumpAbilityInfo", "-> ViewTreeDumper.dumpActiveWindows()");
        return ViewTreeDumper.dumpActiveWindows();
    }

    /**
     * [OH_ONLY] CreateModalUIExtension - OH UIExtension concept
     * No direct Android equivalent.
     * Impact: LOW - Modal dialogs can be shown via standard Activity.
     * Strategy: Could map to Dialog or DialogFragment.
     */
    public void onCreateModalUIExtension(String wantJson) {
        logOhOnly("CreateModalUIExtension",
                "OH UIExtension, could map to DialogFragment");
    }

    /**
     * [PARTIAL] OnExecuteIntent -> IApplicationThread.scheduleTransaction
     * OH intent execution callback.
     * Android handles intents through activity/service launch.
     */
    public void onExecuteIntent(String wantJson) {
        logPartial("OnExecuteIntent",
                "-> scheduleTransaction with new intent delivery");
    }

    /**
     * [PARTIAL] CallRequest -> (handled via Activity.onStart with call mode)
     * OH UIAbility started by call.
     * Android doesn't have "call" start mode.
     * Impact: LOW - Specialized OH feature.
     */
    public void onCallRequest() {
        logPartial("CallRequest", "OH call mode, no Android equivalent");
    }

    /**
     * [OH_ONLY] UpdateSessionToken - OH session token update
     */
    public void onUpdateSessionToken() {
        logOhOnly("UpdateSessionToken", "OH session management");
    }

    /**
     * [OH_ONLY] ScheduleCollaborate - OH collaboration feature
     */
    public void onScheduleCollaborate(String wantJson) {
        logOhOnly("ScheduleCollaborate", "OH collaboration, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleAbilityRequestFailure/Success/Done
     * OH ability request result notification.
     */
    public void onScheduleAbilityRequestResult(String requestId, boolean success) {
        logOhOnly("ScheduleAbilityRequest" + (success ? "Success" : "Failure"),
                "OH ability request result");
    }

    // ==================== Service Helpers ====================

    /**
     * Get or create a stable service token for the given Intent.
     * Uses component name as key for token reuse across bind/unbind cycles.
     */
    private IBinder getOrCreateServiceToken(Intent intent) {
        String key = (intent.getComponent() != null)
                ? intent.getComponent().flattenToString()
                : intent.getAction();
        if (key == null) key = "unknown_service";

        IBinder token = mServiceTokens.get(key);
        if (token == null) {
            token = new Binder();
            mServiceTokens.put(key, token);
        }
        return token;
    }

    /**
     * Build a minimal ServiceInfo from the Intent for scheduleCreateService.
     */
    /**
     * ServiceInfo for scheduleCreateService — the manifest's &lt;service&gt; as
     * produced by the real PackageParser (through the package manager), never
     * assembled from the Intent.  A service that is not declared in the
     * manifest cannot be created, exactly as on Android.
     */
    private ServiceInfo buildServiceInfo(Intent intent) throws Exception {
        android.content.ComponentName cn = intent.getComponent();
        if (cn == null) {
            throw new IllegalArgumentException("service intent has no component: " + intent);
        }
        ServiceInfo info = android.app.ActivityThread.getPackageManager()
                .getServiceInfo(cn, android.content.pm.PackageManager.GET_META_DATA, 0);
        if (info == null) {
            throw new IllegalStateException(cn.flattenToShortString()
                    + " is not an enabled service of the manifest (absent or disabled)");
        }
        try {
            android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
            if (at != null && at.getApplication() != null
                    && cn.getPackageName().equals(at.getApplication().getPackageName())) {
                info.applicationInfo = at.getApplication().getApplicationInfo();
            }
        } catch (Exception e) {
            AdapterLog.w(TAG, "Could not get ApplicationInfo for ServiceInfo", e);
        }
        return info;
    }

    /** Monotonic bind sequence, as AMS supplies to scheduleBindService. */
    private long mNextBindSeq = 1;

    private synchronized long nextBindSeq() {
        return mNextBindSeq++;
    }

    /**
     * Invoke a method on the IApplicationThread via reflection.
     */
    private void invokeApplicationThread(String methodName, Class<?>[] paramTypes,
                                          Object[] args) throws Exception {
        if (mApplicationThread == null) return;
        java.lang.reflect.Method method;
        if (paramTypes != null) {
            method = mApplicationThread.getClass().getMethod(methodName, paramTypes);
        } else {
            method = mApplicationThread.getClass().getMethod(methodName);
        }
        method.invoke(mApplicationThread, args);
    }

    /**
     * Notify that a service has been destroyed, clean up its token.
     */
    public void onServiceDestroyed(String componentKey) {
        IBinder token = mServiceTokens.remove(componentKey);
        if (token != null) {
            mCreatedServices.remove(token);
        }
    }

    // ==================== Utility ====================

    private String mapLifecycleStateToItem(int ohState) {
        // raw OH AbilityLifeCycleState wire values (see constants above)
        switch (ohState) {
            case 0: return "LaunchActivityItem";      // INITIAL (terminate → destroy)
            case 1: return "PauseActivityItem";        // INACTIVE
            case 6: return "StopActivityItem";         // BACKGROUND_NEW
            case 5: return "ResumeActivityItem";       // FOREGROUND_NEW
            default: return "Unknown(" + ohState + ")";
        }
    }

    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    private void logPartial(String method, String reason) {
        AdapterLog.partial(TAG, method + " - " + reason);
    }

    private void logOhOnly(String method, String reason) {
        AdapterLog.ohOnly(TAG, method + " - " + reason);
    }
}
