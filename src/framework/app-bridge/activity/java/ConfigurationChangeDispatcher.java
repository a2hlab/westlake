/*
 * ConfigurationChangeDispatcher.java
 *
 * The part of system_server that pushes a runtime Configuration change to the
 * app (doc/design/core-service/Runtime_Configuration_Change_design.html 4.5).
 *
 * AOSP 17 (ActivityTaskManagerService.updateGlobalConfigurationLocked ->
 * WindowProcessController.dispatchConfiguration, ActivityRecord
 * .ensureActivityConfiguration / shouldRelaunchLocked) sends, in one
 * ClientTransaction:
 *   1. ConfigurationChangeItem(global, deviceId)         - process level;
 *   2. per visible, not stopped activity, either
 *      ActivityConfigurationChangeItem(token, override, ActivityWindowInfo, displayId)
 *      or ActivityRelaunchItem(...) + ResumeActivityItem / PauseActivityItem;
 * then the window path (IWindow.resized) for size / orientation / density.
 * The relaunch decision is the server's alone: on the configuration-item path
 * the client reports the change without re-checking configChanges.
 * Stopped activities get nothing now and are re-checked when they resume.
 *
 * Per activity the dispatcher keeps the last reported configuration (the
 * adapter's launch convention: override == the full configuration) and the
 * reported size buckets (IActivityClientController.reportSizeConfigurations).
 * All entry points run on the main thread.
 */
package adapter.activity;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.servertransaction.ActivityConfigurationChangeItem;
import android.app.servertransaction.ActivityLifecycleItem;
import android.app.servertransaction.ActivityRelaunchItem;
import android.app.servertransaction.ClientTransaction;
import android.app.servertransaction.ConfigurationChangeItem;
import android.app.servertransaction.PauseActivityItem;
import android.app.servertransaction.ResumeActivityItem;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.graphics.Rect;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.MergedConfiguration;
import android.view.Display;
import android.window.ActivityWindowInfo;
import android.window.SizeConfigurationBuckets;
import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class ConfigurationChangeDispatcher {

    private static final String TAG = "OH_ConfigDispatch";

    /** Changes that keep the window across a relaunch (ActivityRecord.relaunchActivityLocked). */
    private static final int PRESERVE_WINDOW_CHANGES = ActivityInfo.CONFIG_SCREEN_SIZE
            | ActivityInfo.CONFIG_SMALLEST_SCREEN_SIZE | ActivityInfo.CONFIG_ORIENTATION
            | ActivityInfo.CONFIG_SCREEN_LAYOUT;

    /** Changes that also need the window path (frames / insets / rotation). */
    private static final int WINDOW_PATH_CHANGES = PRESERVE_WINDOW_CHANGES
            | ActivityInfo.CONFIG_DENSITY;

    private static final class ActivityState {
        Configuration lastReported;
        SizeConfigurationBuckets buckets;
        boolean pending;
        /** Manifest info (configChanges) of the activity, looked up once. */
        ActivityInfo info;
    }

    /**
     * The activity's ActivityInfo (ActivityClientRecord.activityInfo is not
     * accessible from this package): from its component through the in-process
     * PackageManager, cached per activity.
     */
    private static ActivityInfo infoOf(ActivityThread at, IBinder token, ActivityState s) {
        if (s.info != null) return s.info;
        android.app.Activity a = at.getActivity(token);
        if (a == null) return null;
        try {
            s.info = a.getPackageManager().getActivityInfo(a.getComponentName(), 0);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "ActivityInfo lookup failed for " + a.getComponentName() + ": " + t);
        }
        return s.info;
    }

    private static final Map<IBinder, ActivityState> sActivities = new HashMap<>();
    private static Handler sMain;

    private ConfigurationChangeDispatcher() {
    }

    private static synchronized Handler main() {
        if (sMain == null) sMain = new Handler(Looper.getMainLooper());
        return sMain;
    }

    /** LaunchActivityItem sent with {@code cfg} as both current and override configuration. */
    public static synchronized void register(IBinder token, Configuration cfg) {
        ActivityState s = sActivities.get(token);
        if (s == null) {
            s = new ActivityState();
            sActivities.put(token, s);
        }
        s.lastReported = new Configuration(cfg);
        s.pending = false;
    }

    public static synchronized void remove(IBinder token) {
        sActivities.remove(token);
    }

    /** IActivityClientController.reportSizeConfigurations. */
    public static synchronized void setSizeConfigurations(IBinder token, SizeConfigurationBuckets b) {
        ActivityState s = sActivities.get(token);
        if (s == null) {
            s = new ActivityState();
            sActivities.put(token, s);
        }
        s.buckets = b;
    }

    /**
     * New global configuration (OH configuration diff or display density).
     * Posts to the main thread; no-op when nothing changed (AOSP: updateFrom == 0).
     */
    public static void onGlobalConfiguration(final Configuration newGlobal, final String why) {
        onGlobalConfiguration(newGlobal, why, null);
    }

    /**
     * As above, then {@code after} is posted behind the dispatch: the ClientTransaction that
     * applies the configuration is already queued on the main looper by then (FIFO), so it runs
     * after the configuration change (and any relaunch) -- also when nothing changed.
     */
    public static void onGlobalConfiguration(final Configuration newGlobal, final String why, final Runnable after) {
        main().post(() -> {
            dispatch(newGlobal, why);
            if (after != null) main().post(after);
        });
    }

    /**
     * Display density changed (SceneBoard UpdateDensity / SetUniqueVirtualPixelRatio,
     * which carry no data): rebuild the global configuration from the current
     * OH configuration and the re-read display, then dispatch it (design 4.4).
     */
    public static void onDisplayConfigurationChanged(String why) {
        Configuration cfg;
        try {
            cfg = AppSchedulerBridge.buildConfigurationFromOhState();
        } catch (RuntimeException e) {
            AdapterLog.e(TAG, why + ": cannot build configuration", e);
            return;
        }
        onGlobalConfiguration(cfg, why);
    }

    private static void dispatch(Configuration newGlobalIn, String why) {
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return;
        IApplicationThread appThread = at.getApplicationThread();
        Configuration current = AppSchedulerBridge.currentConfiguration();
        int globalDiff = current.diff(newGlobalIn);
        if (globalDiff == 0) {
            AdapterLog.d(TAG, why + ": configuration unchanged");
            return;
        }
        Configuration global = new Configuration(newGlobalIn);
        global.seq = AppSchedulerBridge.nextConfigSeq();
        AppSchedulerBridge.setCurrentConfiguration(global);

        ClientTransaction t = new ClientTransaction(appThread);
        t.addTransactionItem(new ConfigurationChangeItem(new Configuration(global),
                0 /* default device */));
        int relaunched = 0, reported = 0, deferredCount = 0;
        synchronized (ConfigurationChangeDispatcher.class) {
            for (Map.Entry<IBinder, ActivityState> e : sActivities.entrySet()) {
                IBinder token = e.getKey();
                ActivityState s = e.getValue();
                ActivityThread.ActivityClientRecord r = at.getActivityClient(token);
                if (r == null || s.lastReported == null) continue;
                // RC-68: Match AOSP ActivityRecord.ensureActivityConfiguration() — never schedule
                // ActivityRelaunchItem or ActivityConfigurationChangeItem for a finishing/destroyed
                // activity, whose DestroyActivityItem may already be queued ahead of this transaction
                // (fixes ESET StartupSetupActivity crash: "Activity client record must not be null").
                android.app.Activity act = at.getActivity(token);
                if (act != null && (act.isFinishing() || act.isDestroyed())) {
                    continue;
                }
                int state = r.getLifecycleState();
                if (state != ActivityLifecycleItem.ON_START && state != ActivityLifecycleItem.ON_RESUME
                        && state != ActivityLifecycleItem.ON_PAUSE) {
                    s.pending = true;          // stopped / not yet visible: re-check on resume
                    deferredCount++;
                    continue;
                }
                if (addActivityItemLocked(t, token, s, r, global, state == ActivityLifecycleItem.ON_RESUME)) {
                    relaunched++;
                } else {
                    reported++;
                }
            }
        }
        try {
            appThread.scheduleTransaction(t);
        } catch (Throwable th) {
            AdapterLog.e(TAG, why + ": scheduleTransaction failed", th);
            return;
        }
        AdapterLog.bridged(TAG, why + ": diff=0x" + Integer.toHexString(globalDiff) + " seq="
                + global.seq + " -> " + reported + " reported, " + relaunched + " relaunched, "
                + deferredCount + " deferred until resume");
        if ((globalDiff & WINDOW_PATH_CHANGES) != 0) {
            // After the transaction (same main-looper FIFO), so the window
            // configuration built from Resources.getSystem() is already the new one.
            main().post(() -> {
                adapter.window.WindowSessionAdapter wsa = adapter.window.WindowSessionAdapter.getInstance();
                if (wsa != null) wsa.pushConfigurationToAllWindows();
            });
        }
    }

    /**
     * LifecycleAdapter, before ResumeActivityItem: a change that arrived while
     * this activity was stopped is decided now and rides on the resume
     * transaction.  The caller adds the ResumeActivityItem itself.
     */
    public static void replayIfPending(IBinder token, ClientTransaction t) {
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return;
        synchronized (ConfigurationChangeDispatcher.class) {
            ActivityState s = sActivities.get(token);
            if (s == null || !s.pending) return;
            s.pending = false;
            ActivityThread.ActivityClientRecord r = at.getActivityClient(token);
            if (r == null || s.lastReported == null) return;
            android.app.Activity act = at.getActivity(token);
            if (act != null && (act.isFinishing() || act.isDestroyed())) {
                return;
            }
            Configuration global = AppSchedulerBridge.currentConfiguration();
            if (s.lastReported.diff(global) == 0) return;
            addActivityItemLocked(t, token, s, r, global, false /* lifecycle item added by caller */);
        }
    }

    /**
     * ActivityRecord.updateReportedConfigurationAndSend for one activity.
     * Returns true when the activity is relaunched.
     *
     * @param withLifecycle add ResumeActivityItem / PauseActivityItem after a
     *        relaunch (false when the caller's transaction already carries it)
     */
    private static boolean addActivityItemLocked(ClientTransaction t, IBinder token,
            ActivityState s, ActivityThread.ActivityClientRecord r, Configuration global,
            boolean resumed) {
        int changes = s.lastReported.diff(global);
        if (s.buckets != null) {
            changes = SizeConfigurationBuckets.filterDiff(changes, s.lastReported, global, s.buckets);
        }
        changes &= ~ActivityInfo.CONFIG_WINDOW_CONFIGURATION;

        Configuration override = new Configuration(global);
        override.seq = AppSchedulerBridge.nextConfigSeq();
        ActivityWindowInfo windowInfo = activityWindowInfo(global);
        ActivityInfo info = infoOf(ActivityThread.currentActivityThread(), token, s);
        boolean relaunch = shouldRelaunch(changes, info);
        Configuration last = s.lastReported;
        s.lastReported = new Configuration(override);
        if (!relaunch) {
            t.addTransactionItem(new ActivityConfigurationChangeItem(token, override, windowInfo,
                    Display.DEFAULT_DISPLAY));
            return false;
        }
        boolean preserveWindow = (changes & ~PRESERVE_WINDOW_CHANGES) == 0
                && last.windowConfiguration.getRotation() == global.windowConfiguration.getRotation()
                && last.windowConfiguration.getMaxBounds().equals(global.windowConfiguration.getMaxBounds());
        t.addTransactionItem(new ActivityRelaunchItem(token, null /* pendingResults */,
                null /* pendingNewIntents */, changes,
                new MergedConfiguration(new Configuration(global), override), preserveWindow,
                windowInfo, Display.DEFAULT_DISPLAY));
        if (resumed) {
            t.addTransactionItem(new ResumeActivityItem(token, true /* isForward */,
                    false /* shouldSendCompatFakeFocus */));
        } else if (r.getLifecycleState() != ActivityLifecycleItem.ON_STOP) {
            t.addTransactionItem(new PauseActivityItem(token));
        }
        AdapterLog.i(TAG, "relaunch " + (info != null ? info.name : token) + " changes=0x"
                + Integer.toHexString(changes) + " preserveWindow=" + preserveWindow);
        return true;
    }

    /**
     * ActivityRecord.shouldRelaunchLocked, minus the cases this environment
     * does not have (VR / desk-dock uiMode, PINNED density, overlay
     * ASSETS_PATHS, app-compat recreate mask) -- design ch6.
     */
    private static boolean shouldRelaunch(int changes, ActivityInfo info) {
        if (changes == 0 || info == null) return false;
        int mask = info.getRealConfigChanged();
        if ((mask & ActivityInfo.CONFIG_RESOURCES_UNUSED) != 0) return false;
        return (changes & ~mask) != 0;
    }

    /** Same shape as the launch path (AppSchedulerBridge): fullscreen, not embedded. */
    private static ActivityWindowInfo activityWindowInfo(Configuration cfg) {
        Rect taskBounds = cfg.windowConfiguration.getBounds();
        ActivityWindowInfo info = new ActivityWindowInfo();
        info.set(false /* isEmbedded */, taskBounds, taskBounds);
        return info;
    }

    /** For logs / dumps. */
    static synchronized List<String> describe() {
        List<String> out = new ArrayList<>();
        for (Map.Entry<IBinder, ActivityState> e : sActivities.entrySet()) {
            out.add(e.getKey() + (e.getValue().pending ? " pending" : ""));
        }
        return out;
    }
}
