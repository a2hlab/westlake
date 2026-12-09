/*
 * ActivityLaunchHelper.java
 *
 * The one place that builds and schedules the LaunchActivityItem transaction
 * (Android_Task_InProcess_design.html 5.3).  Two callers:
 *   - AppSchedulerBridge.doScheduleLaunchAbility: OH ScheduleLaunchAbility
 *     (task root, onCreate only; OH drives the resume separately);
 *   - TaskLifecycleDriver: an Activity started inside an existing Android task
 *     in-process (LaunchActivityItem + ResumeActivityItem in one transaction).
 *
 * The body was moved verbatim from doScheduleLaunchAbility; the OH path keeps
 * exactly its previous arguments, item order and probe logging (log tag
 * unchanged).  Only the in-process path appends a ResumeActivityItem.
 *
 * T2: the in-process path also hands the record's pending results / new
 * intents to LaunchActivityItem (pendingResults / pendingNewIntents), as
 * ActivityTaskSupervisor.realStartActivityLocked does for a record that
 * queued them before it was instantiated (startActivities deferred records,
 * design 5.9).  The OH path keeps passing null for both.
 */
package adapter.activity;

import adapter.core.AdapterLog;
import adapter.core.ActivitySessionRecord;
import adapter.core.OhTokenRegistry;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.ResultInfo;
import android.app.servertransaction.ClientTransaction;
import android.app.servertransaction.LaunchActivityItem;
import android.app.servertransaction.ResumeActivityItem;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;

import com.android.internal.content.ReferrerIntent;

import java.util.List;

final class ActivityLaunchHelper {

    /** Same tag as the OH launch path always logged with. */
    private static final String TAG = "OH_AppSchedulerBridge";

    private ActivityLaunchHelper() {}

    /**
     * ActivityInfo exactly as doScheduleLaunchAbility resolves it: the manifest
     * entry through the package manager (GET_META_DATA), carrying the bound
     * app's own ApplicationInfo.  Returns null when the component is not
     * declared.
     */
    static ActivityInfo resolveActivityInfo(ComponentName component) throws RemoteException {
        if (component == null) return null;
        android.content.pm.ApplicationInfo appInfo = null;
        try {
            android.app.Application currentApp = ActivityThread.currentApplication();
            if (currentApp != null) appInfo = currentApp.getApplicationInfo();
        } catch (Throwable ignored) {}
        if (appInfo == null) {
            // GET_SHARED_LIBRARY_FILES as the bind asks (R-ADP-076): LoadedApk builds the class loader from it
            appInfo = ActivityThread.getPackageManager()
                    .getApplicationInfo(component.getPackageName(),
                            android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES, 0);
        }
        ActivityInfo activityInfo = ActivityThread.getPackageManager().getActivityInfo(
                component, android.content.pm.PackageManager.GET_META_DATA, 0);
        if (activityInfo == null) return null;
        if (appInfo != null) activityInfo.applicationInfo = appInfo;
        return activityInfo;
    }

    /**
     * Build and schedule the launch transaction.
     *
     * @param referrer   LaunchActivityItem referrer (OH path: caller from the Want;
     *                   in-process: the calling package)
     * @param state      saved instance state (OH path: from the Want; in-process: null)
     * @param isForward  LaunchActivityItem isForward (OH path: false)
     * @param alsoResume append ResumeActivityItem(isForward) to the same
     *                   transaction (in-process only; OH path: false)
     */
    static void scheduleLaunch(IApplicationThread applicationThread, IBinder token,
            Intent intent, ActivityInfo activityInfo, String referrer, Bundle state,
            boolean isForward, boolean alsoResume, ActivitySessionRecord session)
            throws RemoteException {
        scheduleLaunch(applicationThread, token, intent, activityInfo, referrer, state,
                isForward, alsoResume, session, null /* pendingResults */,
                null /* pendingNewIntents */);
    }

    /**
     * As above, plus the LaunchActivityItem pendingResults / pendingNewIntents
     * (null = none; the client delivers them in performResumeActivity before
     * onResume).
     */
    static void scheduleLaunch(IApplicationThread applicationThread, IBinder token,
            Intent intent, ActivityInfo activityInfo, String referrer, Bundle state,
            boolean isForward, boolean alsoResume, ActivitySessionRecord session,
            List<ResultInfo> pendingResults, List<ReferrerIntent> pendingNewIntents)
            throws RemoteException {
        ActivityThread activityThread = ActivityThread.currentActivityThread();

        // Construct the ClientTransaction with LaunchActivityItem
        ClientTransaction transaction = new ClientTransaction(applicationThread);

        android.content.res.Configuration cfg = activityThread.getConfiguration();
        // ActivityWindowInfo: ATMS sends (isEmbedded, task bounds, task
        // fragment bounds).  The adapter has fullscreen, non-embedded
        // activities only (multi-window belongs to the SceneBoard design),
        // so both bounds are the configuration's window bounds, which
        // DisplayConfigurationBuilder sets to the display.
        android.graphics.Rect taskBounds = cfg.windowConfiguration.getBounds();
        if (taskBounds.isEmpty()) {
            AdapterLog.w(TAG, "launch: configuration window bounds empty; ActivityWindowInfo "
                    + "carries empty task bounds");
        }
        android.window.ActivityWindowInfo activityWindowInfo =
                new android.window.ActivityWindowInfo();
        activityWindowInfo.set(false /* isEmbedded */, taskBounds, taskBounds);

        // LaunchActivityItem carries all data needed for activity creation.
        // §1.2.4.4: most A_ONLY_* fields stay null (Phase 1/2 default).
        LaunchActivityItem launchItem = new LaunchActivityItem(
                token,                                // activityToken (17: on the item)
                intent,
                System.identityHashCode(token),       // ident (P1 A_ONLY_SYNTH)
                activityInfo,
                cfg,                                  // curConfig
                cfg,                                  // overrideConfig (P3 split-screen 才需差异化)
                0,                                    // deviceId (default virtual device)
                referrer,                             // referrer
                null,                                 // voiceInteractor (P3 A_ONLY_NULL)
                2,                                    // procState = PROCESS_STATE_TOP
                state,                                // state
                null,                                 // persistentState (P2)
                pendingResults,                       // pendingResults (T2: deferred record's queued results)
                pendingNewIntents,                    // pendingNewIntents (T2: deferred record's queued intents)
                null,                                 // sceneTransitionInfo (17; was activityOptions, null)
                isForward,                            // isForward
                null,                                 // profilerInfo (P3 A_ONLY_NULL)
                session.assistToken,                  // assistToken (17: @NonNull)
                ActivityClientControllerAdapter.getInstance(),
                                                      // activityClientController (P1 §1.2.4.4)
                session.shareableActivityToken,       // shareableActivityToken (17: @NonNull)
                false,                                // launchedFromBubble (default)
                null,                                 // taskFragmentToken (not embedded)
                session.initialCallerInfoAccessToken, // initialCallerInfoAccessToken (17)
                activityWindowInfo,                   // activityWindowInfo (17: @NonNull)
                android.view.Display.DEFAULT_DISPLAY  // displayId (17)
        );
        transaction.addTransactionItem(launchItem);
        // Last configuration reported to this activity, for runtime changes
        // (Runtime_Configuration_Change_design.html 4.5).
        ConfigurationChangeDispatcher.register(token, cfg);

        // In-process launch only: an Activity started inside an existing task
        // is created AND resumed in one transaction, as
        // ActivityTaskSupervisor.realStartActivityLocked does (the executor
        // runs onCreate -> onStart -> onResume).  The OH path never takes this
        // branch: there OH drives the resume through ScheduleAbilityTransaction
        // (see the G2.14m note in AppSchedulerBridge.doScheduleLaunchAbility).
        if (alsoResume) {
            transaction.addTransactionItem(new ResumeActivityItem(token, isForward,
                    false /* shouldSendCompatFakeFocus */));
        } else {
            // OH path (V13): onCreate and onStart must share one transaction.
            // ActivityThread.handleLaunchActivity only marks the pending actions
            // (setCallOnPostCreate / setRestoreInstanceState) and
            // TransactionExecutor clears them when the transaction ends, so a
            // start arriving in OH's later FOREGROUND transaction skipped
            // onRestoreInstanceState and onPostCreate (which pushes the title
            // to the window and ActionBar).  Starting here mirrors ATMS
            // realStartActivityLocked always sending a lifecycle item with the
            // launch; onResume still waits for OH FOREGROUND (G2.14m), and
            // onStart adds no window (that happens on resume).
            transaction.addTransactionItem(
                    new android.app.servertransaction.StartActivityItem(token,
                            null /* sceneTransitionInfo */));
        }

        // G2.5 trace + force-zero defensively (catch-all for the
        // 0x1000005 icon source that survived PackageInfoBuilder zeros).
        // Log ActivityInfo + ApplicationInfo icon fields right before
        // dispatch — whatever value is here is what mActivityInfo will
        // see in performLaunchActivity → initWindowDecorActionBar.
        android.content.pm.ApplicationInfo aiApp = activityInfo.applicationInfo;
        int aiIconBefore = activityInfo.icon;
        int aiIconResBefore = activityInfo.getIconResource();  // method, not field
        int appIconBefore = aiApp != null ? aiApp.icon : -1;
        int appIconResBefore = aiApp != null ? aiApp.iconRes : -1;
        int appLogoBefore = aiApp != null ? aiApp.logo : -1;
        int appBannerBefore = aiApp != null ? aiApp.banner : -1;
        int aiThemeBefore = activityInfo.theme;
        int appThemeBefore = aiApp != null ? aiApp.theme : -1;
        AppSchedulerBridge.probeLog("[G2.5-SLA-PRE] activityInfo "
                + " icon=0x" + Integer.toHexString(aiIconBefore)
                + " iconResource=0x" + Integer.toHexString(aiIconResBefore)
                + " labelRes=0x" + Integer.toHexString(activityInfo.labelRes)
                + " theme=0x" + Integer.toHexString(aiThemeBefore)
                + " | appInfo"
                + " icon=0x" + Integer.toHexString(appIconBefore)
                + " iconRes=0x" + Integer.toHexString(appIconResBefore)
                + " logo=0x" + Integer.toHexString(appLogoBefore)
                + " banner=0x" + Integer.toHexString(appBannerBefore)
                + " theme=0x" + Integer.toHexString(appThemeBefore));
        // G2.5 rework (2026-08-18): validity-based sanitization instead of
        // blanket force-zero (see AppSchedulerBridge.sanitizeResId).  A legal
        // Android res id has package byte 0x7f (app) or 0x01 (framework) AND a
        // non-zero type byte; OH-format ids fail the type-byte test and still
        // get zeroed.
        // NOTE: LaunchActivityItem copies the ActivityInfo in its constructor
        // (new ActivityInfo(info)), so the ActivityInfo-level fields below are
        // sanitized on the caller's object only; ApplicationInfo is shared by
        // reference and its sanitization does reach the item.  Order kept as
        // it always was on the OH path (zero-regression extraction).
        activityInfo.icon = AppSchedulerBridge.sanitizeResId(activityInfo.icon);
        activityInfo.labelRes = AppSchedulerBridge.sanitizeResId(activityInfo.labelRes);
        activityInfo.theme = AppSchedulerBridge.sanitizeResId(activityInfo.theme);
        activityInfo.logo = AppSchedulerBridge.sanitizeResId(activityInfo.logo);
        activityInfo.banner = AppSchedulerBridge.sanitizeResId(activityInfo.banner);
        if (aiApp != null) {
            aiApp.icon = AppSchedulerBridge.sanitizeResId(aiApp.icon);
            aiApp.iconRes = AppSchedulerBridge.sanitizeResId(aiApp.iconRes);
            aiApp.labelRes = AppSchedulerBridge.sanitizeResId(aiApp.labelRes);
            aiApp.descriptionRes = AppSchedulerBridge.sanitizeResId(aiApp.descriptionRes);
            aiApp.theme = AppSchedulerBridge.sanitizeResId(aiApp.theme);
            aiApp.logo = AppSchedulerBridge.sanitizeResId(aiApp.logo);
            aiApp.banner = AppSchedulerBridge.sanitizeResId(aiApp.banner);
            aiApp.roundIconRes = AppSchedulerBridge.sanitizeResId(aiApp.roundIconRes);
        }
        AppSchedulerBridge.probeLog("[G2.5-SLA-POST] sanitized theme=0x"
                + Integer.toHexString(activityInfo.theme)
                + " appTheme=0x"
                + Integer.toHexString(aiApp != null ? aiApp.theme : 0));
        // Schedule the transaction — triggers the full activity launch sequence
        AppSchedulerBridge.probeLog("[B47-SLA] BEFORE scheduleTransaction className="
                + activityInfo.name);
        applicationThread.scheduleTransaction(transaction);
        AppSchedulerBridge.probeLog("[B47-SLA] AFTER scheduleTransaction OK");
    }

    /**
     * In-process launch of a task record (TaskLifecycleDriver): referrer = the
     * calling package, no saved state, LaunchActivityItem + ResumeActivityItem.
     * The record's pending results / new intents ride on the LaunchActivityItem.
     * Returns false (logged) when the transaction could not be scheduled; the
     * drained pending items are then put back on the record.
     */
    static boolean scheduleLaunch(TaskActivityRecord rec, boolean isForward, boolean alsoResume) {
        try {
            ActivityThread activityThread = ActivityThread.currentActivityThread();
            if (activityThread == null) {
                AdapterLog.e(AdapterTaskManager.TAG, "in-process launch: ActivityThread null");
                return false;
            }
            IApplicationThread applicationThread = activityThread.getApplicationThread();
            if (applicationThread == null) {
                AdapterLog.e(AdapterTaskManager.TAG, "in-process launch: ApplicationThread null");
                return false;
            }
            ActivitySessionRecord session = OhTokenRegistry.findRecord(rec.token);
            if (session == null) {
                AdapterLog.e(AdapterTaskManager.TAG, "in-process launch: no session record for "
                        + rec.token);
                return false;
            }
            List<ResultInfo> results = rec.takeResults();
            List<ReferrerIntent> newIntents = rec.takeNewIntents();
            try {
                scheduleLaunch(applicationThread, rec.token, rec.intent, rec.info,
                        rec.callingPackage, null /* state */, isForward, alsoResume, session,
                        results, newIntents);
            } catch (Throwable t) {
                if (results != null) for (ResultInfo r : results) rec.addResult(r);
                if (newIntents != null) for (ReferrerIntent i : newIntents) rec.addNewIntent(i);
                throw t;
            }
            AdapterLog.i(AdapterTaskManager.TAG, "in-process LaunchActivity"
                    + (alsoResume ? "+Resume" : "") + " transaction scheduled: " + rec.info.name
                    + " token=" + rec.token
                    + (results != null ? " pendingResults=" + results.size() : "")
                    + (newIntents != null ? " pendingNewIntents=" + newIntents.size() : ""));
            return true;
        } catch (Throwable t) {
            AdapterLog.e(AdapterTaskManager.TAG, "in-process launch failed for "
                    + (rec.info != null ? rec.info.name : "?"), t);
            return false;
        }
    }
}
