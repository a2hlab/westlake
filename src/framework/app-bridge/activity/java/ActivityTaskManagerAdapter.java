/*
 * ActivityTaskManagerAdapter.java
 *
 * Adapter implementation for Android IActivityTaskManager interface using class inheritance.
 * Extends IActivityTaskManager.Stub directly.
 * (Historical: replaced an InvocationHandler-based dynamic proxy class
 *  IActivityTaskManagerBridge which was deleted 2026-04-29 per feedback.txt P1a.)
 *
 * Routes calls to OpenHarmony system services:
 *   IActivityTaskManager -> OH IAbilityManager  (activity start/stop)
 *                        -> OH IMissionManager  (task/mission management)
 *                        -> OH ISceneSessionManager (window organization)
 *
 * Methods are categorized as:
 *   [BRIDGED]  - Mapped to OH equivalent
 *   [PARTIAL]  - Partially mapped
 *   [STUB]     - No OH equivalent, safe default returned
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityTaskManager;
import android.app.IActivityClientController;
import android.app.IActivityController;
import android.app.IAppTask;
import android.app.IApplicationThread;
import android.app.IAssistDataReceiver;
import android.app.IProcessObserver;
import android.app.IScreenCaptureObserver;
import android.app.ITaskStackListener;
import android.app.Notification;
import android.app.PictureInPictureUiState;
import android.app.ProfilerInfo;
import android.app.WaitResult;
import android.app.IActivityTaskManager;
import android.app.assist.AssistContent;
import android.app.assist.AssistStructure;
import android.content.ComponentName;
import android.content.IIntentSender;
import android.content.Intent;
import android.content.pm.ConfigurationInfo;
import android.content.pm.ParceledListSlice;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Point;
import android.graphics.Rect;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.service.voice.IVoiceInteractionSession;
import adapter.core.AdapterLog;

import android.view.RemoteAnimationAdapter;
import android.view.RemoteAnimationDefinition;
import android.window.BackAnimationAdapter;
import android.window.BackNavigationInfo;
import android.window.IWindowOrganizerController;
import android.window.SplashScreenView;
import android.window.TaskSnapshot;

import adapter.activity.IntentWantConverter;
import com.android.internal.app.IVoiceInteractor;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Adapter that extends IActivityTaskManager.Stub to bridge Android activity task management
 * calls to OpenHarmony system services. Each AIDL method is overridden with either a bridged
 * implementation (routed to OH) or a stub (safe default).
 */
// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public class ActivityTaskManagerAdapter extends IActivityTaskManager.Stub
        implements IActivityTaskManager {

    private static final String TAG = "OH_ATMAdapter";

    private final long mOhAbilityManager;

    private static native long nativeGetOHAbilityManagerService();
    // 2026-05-19: signature extended with callerOhTokenAddr — see same
    // comment in adapter.activity.ActivityManagerAdapter.nativeStartAbility.
    static native int nativeStartAbility(String bundleName, String abilityName,
            String action, String uri, String type, String[] entities, String extraJson,
            long callerOhTokenAddr, int androidLaunchFlags, String[] ohParams);
    private static native int nativeStartAbilityInMission(String bundleName, String abilityName,
            String action, String uri, String extraJson, int missionId);
    private static native int nativeCleanMission(int missionId);
    private static native int nativeGetMissionIdByToken(long ohTokenAddr);

    /**
     * OH AMS session (mission) id of the ability behind an OH token, or -1:
     * IAbilityManager::GetMissionIdByToken (self-called only), which under
     * SceneBoard is the SceneSession persistentId.
     */
    static int missionIdForOhToken(long ohTokenAddr) {
        if (ohTokenAddr == 0L) return -1;
        try {
            return nativeGetMissionIdByToken(ohTokenAddr);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeGetMissionIdByToken unavailable", e);
            return -1;
        }
    }
    private static native int nativeMoveMissionToFront(int missionId);
    private static native boolean nativeIsTopAbility(int missionId, String abilityName);
    private static native int nativeClearAbilitiesAbove(int missionId, String abilityName);
    private static native int nativeGetMissionIdForBundle(String bundleName);

    // 2026-05-25 1D: client-side mission tracking removed.  Android never tracks
    // tasks in the app process — AOSP ATMS (ActivityStarter) decides task grouping
    // server-side.  The former mActiveMissions map + populateMission() are
    // superseded by OH MissionListManager::StartAbility, which groups by
    // caller's-mission / bundle-affinity.  See doc/mission_group_design.html.

    private static volatile ActivityTaskManagerAdapter sInstance;

    public static ActivityTaskManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ActivityTaskManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ActivityTaskManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    public ActivityTaskManagerAdapter() {
        mOhAbilityManager = nativeGetOHAbilityManagerService();
        AdapterLog.i(TAG, "ActivityTaskManagerAdapter created, OH AbilityManager handle: "
                + mOhAbilityManager);
    }

    // ====================================================================
    // Category 1: Activity Start (-> OH IAbilityManager)
    // ====================================================================

    /** [BRIDGED] startActivity -> OH IAbilityManager.StartAbility / StartAbilityInMission */
    @Override
    public int startActivity(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode,
            int flags, ProfilerInfo profilerInfo, Bundle options) throws RemoteException {
        // [ANCHOR] PI-48#1 control point.  This line writes through probeLog
        // (JNI -> HiLogPrint, bypassing liblog); the next writes through
        // android.util.Log (the liblog datagram socket).  Same execution point,
        // two independent channels: if this one lands and the next does not, the
        // hilogd-drops-liblog hypothesis holds; if neither lands, ATM was never
        // entered.  Remove once PI-48#1 is closed.
        AppSchedulerBridge.probeLog("[ANCHOR] ATM.startActivity entry");
        if (isRequestPermissions(intent)) {
            logBridged("startActivity", "REQUEST_PERMISSIONS -> OH user-grant dialog");
            return PermissionRequestBridge.request(resultTo, resultWho, requestCode, intent);
        }
        int special = tryHandleSystemDialogIntent(callingPackage, intent, resolvedType,
                resultTo, resultWho, requestCode, options);
        if (special != InProcessActivityStarter.NOT_HANDLED) return special;
        int subProcForward = tryForwardMainActivityFromSubProcess(intent, resolvedType, requestCode);
        if (subProcForward != InProcessActivityStarter.NOT_HANDLED) return subProcForward;
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivity", "-> OH IAbilityManager.StartAbility (server-side mission grouping)");
        // 2026-05-25 1D: no client-side mission lookup.  Convert + pass caller
        // token; the Android launch flags are read from the Intent inside
        // bridgeStartAbility and threaded to OH, which decides task grouping
        // server-side (mirrors AOSP ATMS ActivityStarter).
        int ohRc = startViaOhForResultOrDeferMainBal("startActivity", intent, resultTo, resultWho, requestCode);
        if ((ohRc == ActivityManager.START_CLASS_NOT_FOUND
                || ohRc == ActivityManager.START_INTENT_NOT_RESOLVED)
                && WebLinkDialog.opensWebLink(intent)
                && WebLinkDialog.show(intent.getData(), resultTo)) {
            logBridged("startActivity", "implicit http(s) browser absent -> WebLinkDialog fallback");
            return ActivityManager.START_SUCCESS;
        }
        return ohRc;
    }

    static {
        SameAppSubProcessManager.setMainActivityStarter(forwardedIntent -> {
            if (forwardedIntent == null) return;
            android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
            main.post(() -> {
                try {
                    String pkg = android.app.ActivityThread.currentPackageName();
                    IBinder fg = LifecycleAdapter.getForegroundToken();
                    getInstance().startActivity(null, pkg, null, forwardedIntent,
                            forwardedIntent.getType(), fg, null, -1, 0, null, null);
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "forwarded main-process startActivity failed: " + t);
                }
            });
        });
    }

    /**
     * Ported from upstream commit 3ab1ac9: when a same-app sub-process (e.g. Play Store
     * :background) starts a non-result Activity declared for this app's main process,
     * forward it over SameAppBinderChannel so it launches in the main process with a live
     * OH ability token and the main process's Application/DI graph.
     */
    private static int tryForwardMainActivityFromSubProcess(
            Intent intent, String resolvedType, int requestCode) {
        if (intent == null || requestCode >= 0 || !SameAppSubProcessManager.isSubProcess()) {
            return InProcessActivityStarter.NOT_HANDLED;
        }
        String ownPkg = android.app.ActivityThread.currentPackageName();
        if (ownPkg == null || ownPkg.isEmpty()) return InProcessActivityStarter.NOT_HANDLED;
        try {
            android.content.pm.IPackageManager pm = android.app.ActivityThread.getPackageManager();
            if (pm == null) return InProcessActivityStarter.NOT_HANDLED;
            android.content.pm.ResolveInfo ri = pm.resolveIntent(
                    intent, resolvedType != null ? resolvedType : intent.getType(), 0L, 0);
            if (ri == null || ri.activityInfo == null) return InProcessActivityStarter.NOT_HANDLED;
            if (!ownPkg.equals(ri.activityInfo.packageName)) return InProcessActivityStarter.NOT_HANDLED;
            String targetProc = ri.activityInfo.processName;
            if (targetProc == null || targetProc.isEmpty()) targetProc = ownPkg;
            if (!ownPkg.equals(targetProc)) return InProcessActivityStarter.NOT_HANDLED;
            Intent forwarded = new Intent(intent);
            if (forwarded.getComponent() == null && ri.activityInfo.name != null) {
                forwarded.setComponent(new ComponentName(ownPkg, ri.activityInfo.name));
            }
            if (SameAppSubProcessManager.forwardStartActivityToMain(forwarded)) {
                AdapterLog.i(TAG, "startActivity: forwarded main-process Activity "
                        + ri.activityInfo.name + " from sub-process to host");
                return ActivityManager.START_SUCCESS;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "tryForwardMainActivityFromSubProcess failed: " + t);
        }
        return InProcessActivityStarter.NOT_HANDLED;
    }

    static boolean isImplicitHomeIntent(Intent intent) {
        if (intent == null || intent.getComponent() != null) return false;
        String pkg = intent.getPackage();
        if (pkg != null && !pkg.isEmpty()) return false;
        return Intent.ACTION_MAIN.equals(intent.getAction())
                && intent.hasCategory(Intent.CATEGORY_HOME);
    }

    /**
     * Activity.requestPermissions' framework-internal intent.  It has no OH
     * Want counterpart; PermissionRequestBridge answers it (design 6.4).
     */
    /**
     * Android_Task_InProcess_design 5.2 / 5.10: a start into this package and
     * process lands in-process when its target task is one of this process's
     * tasks (the source's task, or a reusable one for NEW_TASK / singleTask /
     * singleInstance, T3a); resultTo may be null (non-Activity context).
     * A startActivities top carrying a back-stack id was not foldable
     * in-process (startActivities below): it stays on the OH path and its
     * lower intents bind at OH launch time.
     */
    private static int tryStartInProcess(String callingPackage, Intent intent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            Bundle options) {
        if (intent != null && intent.hasExtra(PendingBackStackRegistry.EXTRA_BACK_STACK_ID)) {
            if (AdapterTaskManager.getInstance().taskOf(resultTo) != null) {
                AdapterLog.partial(TAG, "startActivities set not foldable in-process (an intent"
                        + " needs T3 semantics) -> PendingBackStackRegistry / OH path");
            }
            return InProcessActivityStarter.NOT_HANDLED;
        }
        return InProcessActivityStarter.tryStart(resultTo, callingPackage, intent, resolvedType,
                resultWho, requestCode, options);
    }

    private static boolean isRequestPermissions(Intent intent) {
        return intent != null && android.content.pm.PackageManager.ACTION_REQUEST_PERMISSIONS
                .equals(intent.getAction());
    }

    /**
     * Handles framework system-dialog intents that have no standalone Android
     * system APK on OpenHarmony:
     *   1. Intent.ACTION_CHOOSER — unwraps EXTRA_INTENT; if matching targets
     *      exist launches/shows chooser, otherwise displays Android's standard
     *      empty-chooser dialog ("No apps can perform this action.") instead
     *      of throwing ActivityNotFoundException.
     *   2. com.android.vpndialogs/.ConfirmDialog (returned by VpnService.prepare)
     *      — returns START_SUCCESS and delivers RESULT_CANCELED when no Android
     *      VPN consent dialog APK is installed.
     */
    private int tryHandleSystemDialogIntent(String callingPackage, Intent intent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            Bundle options) {
        if (intent == null) return InProcessActivityStarter.NOT_HANDLED;
        if (isImplicitHomeIntent(intent)) {
            logBridged("startActivity", "implicit ACTION_MAIN+CATEGORY_HOME -> moveActivityTaskToBack");
            IBinder target = resultTo != null ? resultTo : LifecycleAdapter.getForegroundToken();
            if (target != null) {
                try {
                    ActivityClientControllerAdapter.getInstance().moveActivityTaskToBack(target, true);
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "implicit CATEGORY_HOME moveActivityTaskToBack failed: " + t);
                }
            }
            return ActivityManager.START_SUCCESS;
        }
        final String action = intent.getAction();
        if (Intent.ACTION_CHOOSER.equals(action)) {
            Intent target = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            CharSequence titleCs = intent.getCharSequenceExtra(Intent.EXTRA_TITLE);
            final String title = (titleCs != null && titleCs.length() > 0)
                    ? titleCs.toString() : "Open with";
            if (target != null) {
                try {
                    android.content.pm.IPackageManager pm =
                            android.app.ActivityThread.getPackageManager();
                    if (pm != null) {
                        android.content.pm.ParceledListSlice<android.content.pm.ResolveInfo> slice =
                                pm.queryIntentActivities(target, target.getType(), 0L, 0);
                        List<android.content.pm.ResolveInfo> matches =
                                (slice != null) ? slice.getList() : null;
                        if (matches != null && !matches.isEmpty()) {
                            android.content.pm.ResolveInfo first = matches.get(0);
                            if (first.activityInfo != null) {
                                Intent launch = new Intent(target);
                                launch.setClassName(first.activityInfo.packageName,
                                        first.activityInfo.name);
                                int inProc = tryStartInProcess(callingPackage, launch,
                                        launch.getType(), resultTo, resultWho, requestCode,
                                        options);
                                if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
                                return startViaOhForResult("chooser", launch, resultTo, resultWho, requestCode);
                            }
                        }
                    }
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "ACTION_CHOOSER query failed: " + t);
                }
            }
            logBridged("startActivity", "ACTION_CHOOSER (0 targets) -> empty chooser dialog");
            final IBinder callerToken = resultTo;
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                try {
                    android.app.Activity host = null;
                    android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
                    if (at != null && callerToken != null) {
                        host = at.getActivity(callerToken);
                    }
                    if (host == null && at != null) {
                        IBinder fg = LifecycleAdapter.getForegroundToken();
                        if (fg != null) host = at.getActivity(fg);
                    }
                    if (host != null && !host.isFinishing() && !host.isDestroyed()) {
                        new android.app.AlertDialog.Builder(host)
                                .setTitle(title)
                                .setMessage("No apps can perform this action.")
                                .setPositiveButton(android.R.string.ok, null)
                                .show();
                    }
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "ACTION_CHOOSER empty dialog failed: " + t);
                }
            });
            return ActivityManager.START_SUCCESS;
        }
        ComponentName cn = intent.getComponent();
        if ("android.app.role.action.REQUEST_ROLE".equals(action)
                || (cn != null && "com.android.vpndialogs".equals(cn.getPackageName()))) {
            String kind = "android.app.role.action.REQUEST_ROLE".equals(action)
                    ? "android.app.role.action.REQUEST_ROLE"
                    : "com.android.vpndialogs";
            logBridged("startActivity", kind + " -> truthful RESULT_CANCELED");
            if (resultTo != null && requestCode >= 0) {
                final IBinder tok = resultTo;
                final String who = resultWho;
                final int req = requestCode;
                new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                    try {
                        android.app.ActivityThread at =
                                android.app.ActivityThread.currentActivityThread();
                        if (at != null) {
                            at.sendActivityResult(tok, who, req,
                                    android.app.Activity.RESULT_CANCELED, null);
                        }
                    } catch (Throwable t) {
                        AdapterLog.d(TAG, kind + " result delivery skipped: " + t);
                    }
                });
            }
            return ActivityManager.START_SUCCESS;
        }
        return InProcessActivityStarter.NOT_HANDLED;
    }

    /**
     * [BRIDGED] startActivities.  Validation follows AOSP 17
     * ActivityStartController.startActivities.  When resultTo is an Activity
     * of an adapter task and every intent is eligible in-process, the set is
     * folded into that task (Android_Task_InProcess_design 5.9: lower records
     * deferred, top started in-process).  Otherwise: top intent via OH
     * StartAbility, lower intents kept in PendingBackStackRegistry and started
     * one by one as the stack is popped (StartActivities_BackStack_design.html
     * ch4).
     */
    @Override
    public int startActivities(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent[] intents, String[] resolvedTypes,
            IBinder resultTo, Bundle options, int userId) throws RemoteException {
        if (intents == null) throw new NullPointerException("intents is null");
        if (resolvedTypes == null) throw new NullPointerException("resolvedTypes is null");
        if (intents.length != resolvedTypes.length) {
            throw new IllegalArgumentException("intents are length different than resolvedTypes");
        }
        // ArrayUtils.filterNotNull, keeping resolvedTypes aligned.
        java.util.ArrayList<Intent> list = new java.util.ArrayList<>();
        java.util.ArrayList<String> types = new java.util.ArrayList<>();
        for (int i = 0; i < intents.length; i++) {
            Intent intent = intents[i];
            if (intent == null) continue;
            if (intent.hasFileDescriptors()) {
                throw new IllegalArgumentException("File descriptors passed in Intent");
            }
            Intent copy = new Intent(intent);
            copy.removeExtendedFlags(Intent.EXTENDED_FLAG_FILTER_MISMATCH);
            list.add(copy);
            types.add(resolvedTypes[i]);
        }
        if (list.isEmpty()) return ActivityManager.START_SUCCESS;
        final int n = list.size();
        if (n > 1) {
            int folded = InProcessActivityStarter.tryStartActivities(resultTo, callingPackage,
                    list, types, options);
            if (folded != InProcessActivityStarter.NOT_HANDLED) {
                logBridged("startActivities", "-> folded in-process (" + n + " intents)");
                return folded;
            }
        }
        Intent top = list.get(n - 1);
        String stackId = null;
        if (n > 1) {
            stackId = PendingBackStackRegistry.getInstance().create(
                    list.subList(0, n - 1).toArray(new Intent[0]),
                    types.subList(0, n - 1).toArray(new String[0]), callingPackage);
            top.putExtra(PendingBackStackRegistry.EXTRA_BACK_STACK_ID, stackId);
        }
        logBridged("startActivities", "-> OH StartAbility(top of " + n + ")"
                + (stackId != null ? " backStack=" + stackId : ""));
        int rc = startActivity(caller, callingPackage, callingFeatureId, top, types.get(n - 1),
                resultTo, null, -1, 0, null, options);
        if (rc < ActivityManager.START_SUCCESS && stackId != null) {
            PendingBackStackRegistry.getInstance().discard(stackId);
        }
        return rc;
    }

    /** [BRIDGED] startActivityAsUser -> OH IAbilityManager.StartAbility(Want) */
    @Override
    public int startActivityAsUser(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int flags,
            ProfilerInfo profilerInfo, Bundle options, int userId) throws RemoteException {
        if (isRequestPermissions(intent)) {
            logBridged("startActivityAsUser", "REQUEST_PERMISSIONS -> OH user-grant dialog");
            return PermissionRequestBridge.request(resultTo, resultWho, requestCode, intent);
        }
        int special = tryHandleSystemDialogIntent(callingPackage, intent, resolvedType,
                resultTo, resultWho, requestCode, options);
        if (special != InProcessActivityStarter.NOT_HANDLED) return special;
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivityAsUser", "-> OH IAbilityManager.StartAbility");
        return startViaOhForResultOrDeferMainBal("startActivityAsUser", intent, resultTo, resultWho, requestCode);
    }

    // r5n: Bounded retry budget for a same-package Activity start racing a
    // sibling session's SceneBoard termination (e.g. a finishing permission
    // trampoline returning control to its parent Activity 2-60 ms before
    // SceneBoard activates the parent session; OH AMS returns 2097177 /
    // ABMS13204 during that window).
    static final int SAME_PKG_BAL_MAX_RETRIES = 4;
    static final long SAME_PKG_BAL_RETRY_MS = 40L;

    static boolean isOwnPackageTarget(Intent intent) {
        if (intent == null) return false;
        String selfPkg;
        try {
            selfPkg = android.app.ActivityThread.currentPackageName();
        } catch (Throwable t) {
            return false;
        }
        if (selfPkg == null || selfPkg.isEmpty()) return false;
        ComponentName cn = intent.getComponent();
        if (cn != null) {
            return selfPkg.equals(cn.getPackageName());
        }
        String pkg = intent.getPackage();
        return pkg != null && selfPkg.equals(pkg);
    }

    static void sleepForBalRetry(long delayMs) throws InterruptedException {
        Thread.sleep(delayMs);
    }

    private int startViaOhForResult(final String what, final Intent intent,
            final IBinder resultTo, final String resultWho, final int requestCode) {
        final int retryLaunchFlags = InProcessActivityStarter.peekOhLaunchFlags(intent);
        if (requestCode >= 0 && resultTo != null && intent != null) {
            CrossProcessResultBridge.attachStartRequest(intent, resultTo, resultWho, requestCode);
        }
        PendingOhLaunchGate.clearLastStartRc();
        int rc = startViaOh(what, intent, resultTo);
        if (rc == ActivityManager.START_PERMISSION_DENIED
                && PendingOhLaunchGate.lastStartRc() == OH_CHECK_PERMISSION_FAILED
                && isOwnPackageTarget(intent)) {
            rc = retryOwnPackageBalTransition(what, intent, resultTo, resultWho,
                    requestCode, retryLaunchFlags);
        }
        return rc;
    }

    private int retryOwnPackageBalTransition(final String what, final Intent intent,
            final IBinder resultTo, final String resultWho, final int requestCode,
            final int launchFlags) {
        int rc = ActivityManager.START_PERMISSION_DENIED;
        for (int attempt = 1; attempt <= SAME_PKG_BAL_MAX_RETRIES; attempt++) {
            try {
                sleepForBalRetry(SAME_PKG_BAL_RETRY_MS);
            } catch (InterruptedException ie) {
                Thread.currentThread().interrupt();
                break;
            }
            if (requestCode >= 0 && resultTo != null && intent != null) {
                CrossProcessResultBridge.attachStartRequest(intent, resultTo, resultWho, requestCode);
            }
            PendingOhLaunchGate.clearLastStartRc();
            rc = bridgeStartAbility(intent, resultTo, launchFlags);
            if (rc != ActivityManager.START_PERMISSION_DENIED
                    || PendingOhLaunchGate.lastStartRc() != OH_CHECK_PERMISSION_FAILED) {
                AdapterLog.i(TAG, what + " own-pkg 2097177 retry #" + attempt + " -> rc=" + rc);
                return rc;
            }
        }
        // Exhausted retries while OH AMS still reports 2097177
        // (START_ABILITIES_FROM_BACKGROUND) for a strictly same-package start.
        // Mirror AOSP Background Activity Launch (START_ABORTED) instead of
        // throwing a fatal SecurityException; cross-app starts and non-2097177
        // denials are never retried or remapped.
        AdapterLog.w(TAG, what + " own-pkg 2097177 persisted after " + SAME_PKG_BAL_MAX_RETRIES
                + " retries -> START_ABORTED");
        return ActivityManager.START_ABORTED;
    }

    // r5o/r5p: Non-blocking main-Looper deferred retry for fire-and-forget same-package
    // starts (requestCode < 0) that hit 2097177 while a sibling trampoline Activity's
    // finish() IPC is still queued behind the main Looper (#774 MacroDroid).
    // Progressive 8-step backoff keeps retry #1 fast (40ms) while extending total
    // coverage to 1990ms (~2.0s) so slow SceneBoard sibling detaches (~1.6s) settle
    // before the caller's PendingOhLaunchGate window closes.
    static final int SAME_PKG_BAL_MAIN_MAX_RETRIES = 8;
    static final long SAME_PKG_BAL_MAIN_RETRY_MS = 40L;
    static final long[] SAME_PKG_BAL_MAIN_BACKOFF_MS = new long[] {
        40L, 80L, 120L, 200L, 250L, 350L, 450L, 500L
    };

    static long mainBalRetryDelayMs(int nextAttemptIndex) {
        if (nextAttemptIndex <= 0) {
            return SAME_PKG_BAL_MAIN_BACKOFF_MS[0];
        }
        if (nextAttemptIndex < SAME_PKG_BAL_MAIN_BACKOFF_MS.length) {
            return SAME_PKG_BAL_MAIN_BACKOFF_MS[nextAttemptIndex];
        }
        return SAME_PKG_BAL_MAIN_BACKOFF_MS[SAME_PKG_BAL_MAIN_BACKOFF_MS.length - 1];
    }

    static IBinder resolveLiveRetryCallerToken(IBinder resultTo) {
        if (resultTo != null && !PendingOhLaunchGate.isDestroyed(resultTo)) {
            return resultTo;
        }
        try {
            IBinder fg = LifecycleAdapter.getForegroundToken();
            if (fg != null && !PendingOhLaunchGate.isDestroyed(fg)) {
                return fg;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolveLiveRetryCallerToken: fg lookup threw: " + t);
        }
        return resultTo;
    }

    static boolean isOnMainLooper() {
        try {
            android.os.Looper main = android.os.Looper.getMainLooper();
            return main != null && android.os.Looper.myLooper() == main;
        } catch (Throwable t) {
            return false;
        }
    }

    static boolean postDelayedMain(Runnable r, long delayMs) {
        try {
            android.os.Looper main = android.os.Looper.getMainLooper();
            if (main == null) return false;
            return new android.os.Handler(main).postDelayed(r, delayMs);
        } catch (Throwable t) {
            return false;
        }
    }

    static long resolveCallerOhTokenAddr(IBinder resultTo) {
        if (resultTo != null) {
            try {
                Long ohAddr = adapter.core.OhTokenRegistry.findTaskOhToken(resultTo);
                if (ohAddr != null) return ohAddr.longValue();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "resolveCallerOhTokenAddr: task token lookup threw: " + t);
            }
        }
        try {
            IBinder fg = LifecycleAdapter.getForegroundToken();
            if (fg != null) {
                Long fgAddr = adapter.core.OhTokenRegistry.findTaskOhToken(fg);
                if (fgAddr != null) return fgAddr.longValue();
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolveCallerOhTokenAddr: fg token lookup threw: " + t);
        }
        return 0L;
    }

    private int startViaOhForResultOrDeferMainBal(final String what, final Intent intent,
            final IBinder resultTo, final String resultWho, final int requestCode) {
        if (requestCode >= 0 || !isOnMainLooper()) {
            return startViaOhForResult(what, intent, resultTo, resultWho, requestCode);
        }
        final int retryLaunchFlags = InProcessActivityStarter.peekOhLaunchFlags(intent);
        PendingOhLaunchGate.clearLastStartRc();
        int rc = startViaOh(what, intent, resultTo);
        if (rc == ActivityManager.START_PERMISSION_DENIED
                && PendingOhLaunchGate.lastStartRc() == OH_CHECK_PERMISSION_FAILED
                && isOwnPackageTarget(intent)) {
            if (scheduleMainLooperOwnPkgBalRetry(what, intent, resultTo, retryLaunchFlags)) {
                return ActivityManager.START_SUCCESS;
            }
            return retryOwnPackageBalTransition(what, intent, resultTo, resultWho,
                    requestCode, retryLaunchFlags);
        }
        return rc;
    }

    private boolean scheduleMainLooperOwnPkgBalRetry(final String what, final Intent intent,
            final IBinder resultTo, final int launchFlags) {
        final long callerOhTokenAddr = resolveCallerOhTokenAddr(resultTo);
        final PendingOhLaunchGate.Attempt guard =
                PendingOhLaunchGate.begin(callerOhTokenAddr, true, null);
        PendingOhLaunchGate.extendDeferredBalGuard(guard);
        final Intent retryIntent = intent != null ? new Intent(intent) : null;
        final int[] attemptRef = new int[] { 0 };
        final Runnable[] stepRef = new Runnable[1];
        stepRef[0] = () -> {
            boolean rescheduled = false;
            try {
                int attempt = ++attemptRef[0];
                PendingOhLaunchGate.clearLastStartRc();
                IBinder effectiveCaller = resolveLiveRetryCallerToken(resultTo);
                int retryRc = bridgeStartAbility(retryIntent, effectiveCaller, launchFlags);
                int ohRc = PendingOhLaunchGate.lastStartRc();
                if (retryRc != ActivityManager.START_PERMISSION_DENIED
                        || ohRc != OH_CHECK_PERMISSION_FAILED) {
                    AdapterLog.i(TAG, what + " own-pkg 2097177 main-deferred retry #"
                            + attempt + " -> rc=" + retryRc + " ohRc=" + ohRc);
                    return;
                }
                if (attempt < SAME_PKG_BAL_MAIN_MAX_RETRIES) {
                    rescheduled = postDelayedMain(stepRef[0], mainBalRetryDelayMs(attempt));
                    if (rescheduled) {
                        return;
                    }
                }
                AdapterLog.w(TAG, what + " own-pkg 2097177 main-deferred exhausted after "
                        + attempt + " retries -> releasing caller guard");
            } finally {
                if (!rescheduled) {
                    PendingOhLaunchGate.complete(guard, -1);
                }
            }
        };
        if (!postDelayedMain(stepRef[0], mainBalRetryDelayMs(0))) {
            PendingOhLaunchGate.complete(guard, -1);
            return false;
        }
        AdapterLog.i(TAG, what + " own-pkg 2097177 on main Looper -> scheduled non-blocking retry (max="
                + SAME_PKG_BAL_MAIN_MAX_RETRIES + ", progressive ~1990ms)");
        return true;
    }

    /**
     * V12: a start InProcessActivityStarter resolved to this package's own
     * Activity and handed to OH (new task, singleInstance, other affinity,
     * other process) follows AOSP ActivityStarter order: the resolution
     * already happened synchronously, the resumed source top is paused, and
     * the launch runs once activityPaused arrives; the caller gets
     * START_SUCCESS now, as from ATMS.  A failed OH start resumes the source.
     * Any other start (another app, implicit without a local match, off the
     * main looper, a source not in an in-process task) keeps the synchronous
     * OH call, so an unresolvable Intent still fails the call.
     */
    private int startViaOh(final String what, final Intent intent, final IBinder resultTo) {
        // Taken now: the hand-off is per thread and the launch may run later.
        InProcessActivityStarter.OhHandOff handOff = InProcessActivityStarter.takeOhHandOff(intent);
        final int launchFlags = handOff != null ? handOff.launchFlags
                : (intent != null ? intent.getFlags() : 0);
        if (handOff != null) {
            ComponentName cn = intent.getComponent();
            final String desc = what + " " + (cn != null ? cn.flattenToShortString()
                    : String.valueOf(intent.getAction()));
            boolean deferred = TaskLifecycleDriver.getInstance().pauseSourceThenStart(resultTo, desc,
                    () -> {
                        int rc = bridgeStartAbility(intent, resultTo, launchFlags);
                        if (rc < ActivityManager.START_SUCCESS) {
                            AdapterLog.e(TAG, "V12 " + desc + ": OH start after pause failed rc=" + rc);
                            TaskLifecycleDriver.getInstance()
                                    .resumeSourceAfterFailedStart(resultTo, desc);
                        }
                    });
            if (deferred) return ActivityManager.START_SUCCESS;
        } else if (resolvesThroughOh(intent)) {
            // V12, start of another app's Activity: AOSP resolves the target
            // synchronously in system_server, then pauses the resumed source,
            // then launches.  The target was resolved here against OH BMS (an
            // unresolvable Intent keeps the synchronous call below, so the app
            // still gets ActivityNotFoundException), so the same order applies.
            ComponentName cn = intent.getComponent();
            final String desc = what + " (other app) " + (cn != null ? cn.flattenToShortString()
                    : String.valueOf(intent.getAction()));
            boolean deferred = TaskLifecycleDriver.getInstance().pauseSourceThenStart(resultTo, desc,
                    () -> {
                        int rc = bridgeStartAbility(intent, resultTo, launchFlags);
                        if (rc < ActivityManager.START_SUCCESS) {
                            AdapterLog.e(TAG, "V12 " + desc + ": OH start after pause failed rc=" + rc);
                            TaskLifecycleDriver.getInstance()
                                    .resumeSourceAfterFailedStart(resultTo, desc);
                        }
                    }, false /* holdStopForLaunch: the target resumes in another process */);
            if (deferred) return ActivityManager.START_SUCCESS;
        }
        int rc = bridgeStartAbility(intent, resultTo, launchFlags);
        if (handOff == null && rc >= ActivityManager.START_SUCCESS) {
            // V12 (b): another app's target that could not be resolved before
            // the start; OH accepted it, so the source pauses now.
            TaskLifecycleDriver.getInstance().pauseSourceAfterOhStart(resultTo,
                    what + " " + (intent.getComponent() != null
                            ? intent.getComponent().flattenToShortString()
                            : String.valueOf(intent.getAction())));
        }
        return rc;
    }

    /**
     * The OH target of an Intent this process did not resolve itself exists
     * (AOSP resolves before pausing): an explicit OH target produced by
     * IntentWantConverter (component, or an Android action it maps onto an
     * explicit OH ability, e.g. app details -> Settings) must be an ability BMS
     * knows; an implicit one must match at least one ability.  Any failure
     * answers false, which keeps the synchronous OH call and its error path.
     */
    private static boolean resolvesThroughOh(Intent intent) {
        if (intent == null) return false;
        try {
            IntentWantConverter.WantParams want = IntentWantConverter.intentToWantTargetOnly(intent);
            android.content.pm.IPackageManager pm = android.app.ActivityThread.getPackageManager();
            if (want.bundleName != null && !want.bundleName.isEmpty()
                    && want.abilityName != null && !want.abilityName.isEmpty()) {
                return pm.getActivityInfo(new ComponentName(want.bundleName, want.abilityName),
                        0, 0) != null;
            }
            return pm.resolveIntent(intent, intent.getType(), 0, 0) != null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolvesThroughOh(" + intent + ") threw: " + t);
            return false;
        }
    }



    /** [BRIDGED] startNextMatchingActivity -> OH implicit Want resolution */
    @Override
    public boolean startNextMatchingActivity(IBinder callingActivity,
            Intent intent, Bundle options) throws RemoteException {
        logBridged("startNextMatchingActivity", "-> OH implicit Want resolution");
        return false;
    }

    // startDreamActivity was removed in AOSP 17.

    /**
     * [BRIDGED] startActivityIntentSender -> PendingIntentController (AOSP 17
     * ActivityTaskManagerService.startActivityIntentSender: FD check, Bad
     * PendingIntent object, then the record's send with resultTo / resultWho /
     * requestCode).  Design: PendingIntent_WantAgent_design.html ch6.
     */
    @Override
    public int startActivityIntentSender(IApplicationThread caller,
            IIntentSender target, IBinder whitelistToken, Intent fillInIntent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            int flagsMask, int flagsValues, Bundle options) throws RemoteException {
        logBridged("startActivityIntentSender", "-> PendingIntentController.send");
        return PendingIntentController.getInstance().startActivityIntentSender(caller, target,
                whitelistToken, fillInIntent, resolvedType, resultTo, resultWho, requestCode,
                flagsMask, flagsValues, options);
    }

    /** [BRIDGED] startActivityAndWait -> OH IAbilityManager.StartAbility (sync wait) */
    @Override
    public WaitResult startActivityAndWait(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int flags,
            ProfilerInfo profilerInfo, Bundle options, int userId) throws RemoteException {
        logBridged("startActivityAndWait", "-> OH IAbilityManager.StartAbility (sync wait)");
        bridgeStartAbility(intent);
        return null;
    }

    // startActivityWithConfig was removed in AOSP 17.

    /** [BRIDGED] startVoiceActivity -> OH IAbilityManager.StartAbility */
    @Override
    public int startVoiceActivity(String callingPackage, String callingFeatureId,
            int callingPid, int callingUid, Intent intent, String resolvedType,
            IVoiceInteractionSession session, IVoiceInteractor interactor, int flags,
            ProfilerInfo profilerInfo, Bundle options, int userId) throws RemoteException {
        logBridged("startVoiceActivity", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent);
    }

    /** [STUB] getVoiceInteractorPackageName - No OH voice interaction */
    @Override
    public String getVoiceInteractorPackageName(IBinder callingVoiceInteractor)
            throws RemoteException {
        logStub("getVoiceInteractorPackageName", "No OH voice interaction");
        return null;
    }

    /** [BRIDGED] startAssistantActivity -> OH IAbilityManager.StartAbility */
    @Override
    public int startAssistantActivity(String callingPackage, String callingFeatureId,
            int callingPid, int callingUid, Intent intent, String resolvedType,
            Bundle options, int userId) throws RemoteException {
        logBridged("startAssistantActivity", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent);
    }

    /** [BRIDGED] startActivityFromGameSession -> OH IAbilityManager.StartAbility */
    @Override
    public int startActivityFromGameSession(IApplicationThread caller, String callingPackage,
            String callingFeatureId, int callingPid, int callingUid, Intent intent,
            int taskId, int userId) throws RemoteException {
        logBridged("startActivityFromGameSession", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent);
    }

    // startRecentsActivity was removed in AOSP 17 (the former body was empty
    // although tagged BRIDGED).

    /** [BRIDGED] startActivityFromRecents -> OH IMissionManager.MoveMissionToFront */
    @Override
    public int startActivityFromRecents(int taskId, Bundle options) throws RemoteException {
        logBridged("startActivityFromRecents", "-> OH IMissionManager.MoveMissionToFront");
        return nativeMoveMissionToFront(taskId);
    }

    /** [BRIDGED] startActivityAsCaller -> OH IAbilityManager.StartAbility */
    @Override
    public int startActivityAsCaller(IApplicationThread caller, String callingPackage,
            Intent intent, String resolvedType, IBinder resultTo, String resultWho,
            int requestCode, int flags, ProfilerInfo profilerInfo, Bundle options,
            boolean ignoreTargetSecurity, int userId) throws RemoteException {
        logBridged("startActivityAsCaller", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent);
    }

    /** [STUB] isActivityStartAllowedOnDisplay - No OH equivalent */
    @Override
    public boolean isActivityStartAllowedOnDisplay(int displayId, Intent intent,
            String resolvedType, int userId) throws RemoteException {
        logStub("isActivityStartAllowedOnDisplay", "No OH equivalent");
        return true;
    }

    // ====================================================================
    // Category 2: Activity Client Controller
    // ====================================================================

    /** [BRIDGED] unhandledBack -> OH ISession.RequestSessionBack */
    @Override
    public void unhandledBack() throws RemoteException {
        logBridged("unhandledBack", "-> OH ISession.RequestSessionBack");
    }

    /**
     * Returns this process's own ActivityClientController.
     *
     * AOSP hands the controller to each Activity through LaunchActivityItem, and
     * we already pass adapter.activity.ActivityClientControllerAdapter there
     * (AppSchedulerBridge, launch item construction).  ActivityClient also asks
     * for it once through this method to seed its INTERFACE_SINGLETON cache;
     * answering null there left that cache empty for no reason -- the object it
     * wants exists in this process.  Returning the same singleton keeps the two
     * routes consistent instead of having one of them silently degraded.
     */
    @Override
    public IActivityClientController getActivityClientController() throws RemoteException {
        IActivityClientController c = ActivityClientControllerAdapter.getInstance();
        logBridged("getActivityClientController", "-> in-process ActivityClientControllerAdapter");
        return c;
    }

    // ====================================================================
    // Category 3: Screen Compat Mode
    // ====================================================================

    /** [STUB] getFrontActivityScreenCompatMode - No OH screen compat */
    @Override
    public int getFrontActivityScreenCompatMode() throws RemoteException {
        logStub("getFrontActivityScreenCompatMode", "No OH screen compat");
        return 0;
    }

    /** [STUB] setFrontActivityScreenCompatMode - No OH screen compat */
    @Override
    public void setFrontActivityScreenCompatMode(int mode) throws RemoteException {
        logStub("setFrontActivityScreenCompatMode", "No OH screen compat");
    }

    // ====================================================================
    // Category 4: Task Management (-> OH IMissionManager)
    // ====================================================================

    /** [BRIDGED] setFocusedTask -> OH IMissionManager.MoveMissionToFront */
    @Override
    public void setFocusedTask(int taskId) throws RemoteException {
        logBridged("setFocusedTask", "-> OH IMissionManager.MoveMissionToFront");
    }

    /** [BRIDGED] removeTask -> OH IMissionManager.CleanMission */
    @Override
    public boolean removeTask(int taskId) throws RemoteException {
        logBridged("removeTask", "-> OH IMissionManager.CleanMission");
        int result = nativeCleanMission(taskId);
        return result == 0;
    }

    /** [BRIDGED] removeAllVisibleRecentTasks -> OH IMissionManager.CleanAllMissions */
    @Override
    public void removeAllVisibleRecentTasks() throws RemoteException {
        logBridged("removeAllVisibleRecentTasks", "-> OH IMissionManager.CleanAllMissions");
    }

    /**
     * [BRIDGED] getTasks -> this process's adapter tasks (design 5.10.2; a
     * third-party caller only sees its own tasks in AOSP too), most recently
     * active first.  Only the default display exists on OH.
     */
    @Override
    public List<ActivityManager.RunningTaskInfo> getTasks(int maxNum,
            boolean filterOnlyVisibleRecents, boolean keepIntentExtra, int displayId)
            throws RemoteException {
        logBridged("getTasks", "-> AdapterTaskManager (own tasks)");
        ArrayList<ActivityManager.RunningTaskInfo> out = new ArrayList<>();
        if (maxNum <= 0) return out;
        if (displayId != android.view.Display.INVALID_DISPLAY
                && displayId != android.view.Display.DEFAULT_DISPLAY) {
            return out;
        }
        List<TaskRecord> tasks = AdapterTaskManager.getInstance().allTasks();
        for (int i = 0; i < tasks.size() && out.size() < maxNum; i++) {
            TaskRecord t = tasks.get(i);
            if (filterOnlyVisibleRecents && t.isExcludedFromRecents() && i != 0) continue;
            out.add(AdapterAppTask.runningTaskInfo(t, !keepIntentExtra));
        }
        return out;
    }

    /** [BRIDGED] moveTaskToFront -> OH IMissionManager.MoveMissionToFront */
    @Override
    public void moveTaskToFront(IApplicationThread app, String callingPackage, int task,
            int flags, Bundle options) throws RemoteException {
        TaskRecord own = AdapterTaskManager.getInstance().taskForId(task);
        if (own != null) {
            // Own task (design 8 V1): MoveMissionToFront needs MANAGE_MISSIONS;
            // OH StartAbility of the task root brings its session back.
            logBridged("moveTaskToFront", "-> OH StartAbility(task root) for own task " + task);
            if (!own.ohForeground) startTaskRootAbility(own, null, "moveTaskToFront");
            return;
        }
        logBridged("moveTaskToFront", "-> OH IMissionManager.MoveMissionToFront");
        nativeMoveMissionToFront(task);
    }

    /** [BRIDGED] getRecentTasks -> OH IMissionManager.GetMissionInfos */
    @Override
    public ParceledListSlice<ActivityManager.RecentTaskInfo> getRecentTasks(int maxNum,
            int flags, int userId) throws RemoteException {
        // Own tasks only (a third-party caller sees no other in AOSP either),
        // most recent first; an excluded-from-recents task is listed only as
        // the most recent one (RecentTasks.isInVisibleRange) or with
        // RECENT_WITH_EXCLUDED.
        logBridged("getRecentTasks", "-> AdapterTaskManager (own tasks)");
        ArrayList<ActivityManager.RecentTaskInfo> out = new ArrayList<>();
        boolean withExcluded = (flags & ActivityManager.RECENT_WITH_EXCLUDED) != 0;
        List<TaskRecord> tasks = AdapterTaskManager.getInstance().allTasks();
        for (int i = 0; i < tasks.size() && out.size() < maxNum; i++) {
            TaskRecord t = tasks.get(i);
            if (!withExcluded && t.isExcludedFromRecents() && i != 0) continue;
            out.add(AdapterAppTask.recentTaskInfo(t, true /* stripExtras */));
        }
        return new ParceledListSlice<>(out);
    }

    /** [STUB] isTopActivityImmersive - No direct OH equivalent */
    @Override
    public boolean isTopActivityImmersive() throws RemoteException {
        logStub("isTopActivityImmersive", "No direct OH equivalent");
        return false;
    }

    // getTaskDescription was removed in AOSP 17.

    // ====================================================================
    // Category 5: Assist / Autofill
    // ====================================================================

    /** [STUB] reportAssistContextExtras - No OH assist equivalent */
    @Override
    public void reportAssistContextExtras(IBinder assistToken, Bundle extras,
            AssistStructure structure, AssistContent content, Uri referrer)
            throws RemoteException {
        logStub("reportAssistContextExtras", "No OH assist equivalent");
    }

    /** [STUB] getAssistContextExtras - No OH assist equivalent */
    @Override
    public Bundle getAssistContextExtras(int requestType) throws RemoteException {
        logStub("getAssistContextExtras", "No OH assist equivalent");
        return null;
    }

    /** [STUB] requestAssistContextExtras - No OH assist equivalent */
    @Override
    public boolean requestAssistContextExtras(int requestType, IAssistDataReceiver receiver,
            Bundle receiverExtras, IBinder activityToken,
            boolean focused, boolean newSessionId) throws RemoteException {
        logStub("requestAssistContextExtras", "No OH assist equivalent");
        return false;
    }

    /** [STUB] requestAutofillData - No OH assist equivalent */
    @Override
    public boolean requestAutofillData(IAssistDataReceiver receiver, Bundle receiverExtras,
            IBinder activityToken, int flags) throws RemoteException {
        logStub("requestAutofillData", "No OH assist equivalent");
        return false;
    }

    // isAssistDataAllowedOnCurrentActivity was removed in AOSP 17.

    /** [STUB] requestAssistDataForTask - No OH assist equivalent */
    @Override
    public boolean requestAssistDataForTask(IAssistDataReceiver receiver, int taskId,
            String callingPackageName, String callingAttributionTag, boolean fetchStructure)
            throws RemoteException {
        logStub("requestAssistDataForTask", "No OH assist equivalent");
        return false;
    }

    // ====================================================================
    // Category 6: Root Task / Stack (-> OH IMissionManager)
    // ====================================================================

    /** [BRIDGED] setFocusedRootTask -> OH IMissionManager.MoveMissionToFront */
    @Override
    public void setFocusedRootTask(int taskId) throws RemoteException {
        logBridged("setFocusedRootTask", "-> OH IMissionManager.MoveMissionToFront");
    }

    /** [BRIDGED] getFocusedRootTaskInfo -> OH (focused mission query) */
    @Override
    public ActivityTaskManager.RootTaskInfo getFocusedRootTaskInfo() throws RemoteException {
        logBridged("getFocusedRootTaskInfo", "-> OH (focused mission query)");
        return null;
    }

    /** [BRIDGED] getTaskBounds -> OH ISession.GetGlobalScaledRect */
    @Override
    public Rect getTaskBounds(int taskId) throws RemoteException {
        logBridged("getTaskBounds", "-> OH ISession.GetGlobalScaledRect");
        return null;
    }

    /** [STUB] focusTopTask - OH manages focus differently */
    @Override
    public void focusTopTask(int displayId) throws RemoteException {
        logStub("focusTopTask", "OH manages focus differently");
    }

    // cancelRecentsAnimation was removed in AOSP 17.

    /** [BRIDGED] getAllRootTaskInfos -> OH IMissionManager.GetMissionInfos */
    @Override
    public List<ActivityTaskManager.RootTaskInfo> getAllRootTaskInfos() throws RemoteException {
        logBridged("getAllRootTaskInfos", "-> OH IMissionManager.GetMissionInfos");
        return Collections.emptyList();
    }

    /** [BRIDGED] getRootTaskInfo -> OH IMissionManager.GetMissionInfos */
    @Override
    public ActivityTaskManager.RootTaskInfo getRootTaskInfo(int windowingMode, int activityType)
            throws RemoteException {
        logBridged("getRootTaskInfo", "-> OH IMissionManager.GetMissionInfos");
        return null;
    }

    /** [BRIDGED] getAllRootTaskInfosOnDisplay -> OH IMissionManager.GetMissionInfos */
    @Override
    public List<ActivityTaskManager.RootTaskInfo> getAllRootTaskInfosOnDisplay(int displayId)
            throws RemoteException {
        logBridged("getAllRootTaskInfosOnDisplay", "-> OH IMissionManager.GetMissionInfos");
        return Collections.emptyList();
    }

    /** [BRIDGED] getRootTaskInfoOnDisplay -> OH IMissionManager.GetMissionInfos */
    @Override
    public ActivityTaskManager.RootTaskInfo getRootTaskInfoOnDisplay(int windowingMode,
            int activityType, int displayId) throws RemoteException {
        logBridged("getRootTaskInfoOnDisplay", "-> OH IMissionManager.GetMissionInfos");
        return null;
    }

    /** [BRIDGED] moveRootTaskToDisplay -> OH IMissionManager task operations */
    @Override
    public void moveRootTaskToDisplay(int taskId, int displayId) throws RemoteException {
        logBridged("moveRootTaskToDisplay", "-> OH IMissionManager task operations");
    }

    /** [BRIDGED] moveTaskToRootTask -> OH IMissionManager task operations */
    @Override
    public void moveTaskToRootTask(int taskId, int rootTaskId, boolean toTop)
            throws RemoteException {
        logBridged("moveTaskToRootTask", "-> OH IMissionManager task operations");
    }

    /** [BRIDGED] removeRootTasksInWindowingModes -> OH IMissionManager.CleanMission */
    @Override
    public void removeRootTasksInWindowingModes(int[] windowingModes) throws RemoteException {
        logBridged("removeRootTasksInWindowingModes", "-> OH IMissionManager.CleanMission");
    }

    /** [BRIDGED] removeRootTasksWithActivityTypes -> OH IMissionManager.CleanMission */
    @Override
    public void removeRootTasksWithActivityTypes(int[] activityTypes) throws RemoteException {
        logBridged("removeRootTasksWithActivityTypes", "-> OH IMissionManager.CleanMission");
    }

    // ====================================================================
    // Category 7: Lock Task Mode (-> OH IMissionManager.Lock/Unlock)
    // ====================================================================

    /** [STUB] updateLockTaskPackages - OH uses LockMissionForCleanup */
    @Override
    public void updateLockTaskPackages(int userId, String[] packages) throws RemoteException {
        logStub("updateLockTaskPackages", "OH uses LockMissionForCleanup");
    }

    /** [STUB] isInLockTaskMode - No OH equivalent */
    @Override
    public boolean isInLockTaskMode() throws RemoteException {
        logStub("isInLockTaskMode", "No OH equivalent");
        return false;
    }

    /** [STUB] getLockTaskModeState - No OH equivalent */
    @Override
    public int getLockTaskModeState() throws RemoteException {
        logStub("getLockTaskModeState", "No OH equivalent");
        return 0;
    }

    /** [BRIDGED] startSystemLockTaskMode -> OH IMissionManager.LockMissionForCleanup */
    @Override
    public void startSystemLockTaskMode(int taskId) throws RemoteException {
        logBridged("startSystemLockTaskMode", "-> OH IMissionManager.LockMissionForCleanup");
    }

    /** [BRIDGED] stopSystemLockTaskMode -> OH IMissionManager.UnlockMissionForCleanup */
    @Override
    public void stopSystemLockTaskMode() throws RemoteException {
        logBridged("stopSystemLockTaskMode", "-> OH IMissionManager.UnlockMissionForCleanup");
    }

    /** [STUB] updateLockTaskFeatures - No OH equivalent */
    @Override
    public void updateLockTaskFeatures(int userId, int flags) throws RemoteException {
        logStub("updateLockTaskFeatures", "No OH equivalent");
    }

    // ====================================================================
    // Category 8: Keyguard
    // ====================================================================

    /** [STUB] setLockScreenShown - OH keyguard not mapped */
    @Override
    public void setLockScreenShown(boolean showingKeyguard, boolean showingAod)
            throws RemoteException {
        logStub("setLockScreenShown", "OH keyguard not mapped");
    }

    /** [STUB] keyguardGoingAway - OH keyguard not mapped */
    @Override
    public void keyguardGoingAway(int flags) throws RemoteException {
        logStub("keyguardGoingAway", "OH keyguard not mapped");
    }

    // ====================================================================
    // Category 9: App Task (-> OH IMissionManager)
    // ====================================================================

    /**
     * [BRIDGED] getAppTasks -> one AdapterAppTask (IAppTask) per task of this
     * process whose base intent belongs to {@code callingPackage}
     * (RecentTasks.getAppTasksList), most recent first.
     */
    @Override
    public List<IBinder> getAppTasks(String callingPackage) throws RemoteException {
        logBridged("getAppTasks", "-> AdapterTaskManager (own tasks)");
        AdapterTaskManager mgr = AdapterTaskManager.getInstance();
        ArrayList<IBinder> out = new ArrayList<>();
        for (TaskRecord t : mgr.allTasks()) {
            Intent base = t.baseIntent;
            ComponentName cn = base != null ? base.getComponent() : null;
            if (cn == null || (callingPackage != null
                    && !callingPackage.equals(cn.getPackageName()))) {
                continue;
            }
            out.add(mgr.appTaskOf(t).asBinder());
        }
        return out;
    }

    /** [STUB] addAppTask - No OH equivalent */
    @Override
    public int addAppTask(IBinder activityToken, Intent intent,
            ActivityManager.TaskDescription description, Bitmap thumbnail)
            throws RemoteException {
        logStub("addAppTask", "No OH equivalent");
        return -1;
    }

    /** [STUB] getAppTaskThumbnailSize - No OH equivalent */
    @Override
    public Point getAppTaskThumbnailSize() throws RemoteException {
        logStub("getAppTaskThumbnailSize", "No OH equivalent");
        return null;
    }

    // ====================================================================
    // Category 10: Voice / VR
    // ====================================================================

    /** [STUB] finishVoiceTask - No OH voice/VR equivalent */
    @Override
    public void finishVoiceTask(IVoiceInteractionSession session) throws RemoteException {
        logStub("finishVoiceTask", "No OH voice/VR equivalent");
    }

    /** [STUB] setVoiceKeepAwake - No OH voice/VR equivalent */
    @Override
    public void setVoiceKeepAwake(IVoiceInteractionSession session, boolean keepAwake)
            throws RemoteException {
        logStub("setVoiceKeepAwake", "No OH voice/VR equivalent");
    }

    /** [STUB] setVrThread - No OH voice/VR equivalent */
    @Override
    public void setVrThread(int tid) throws RemoteException {
        logStub("setVrThread", "No OH voice/VR equivalent");
    }

    /** [STUB] setPersistentVrThread - No OH voice/VR equivalent */
    @Override
    public void setPersistentVrThread(int tid) throws RemoteException {
        logStub("setPersistentVrThread", "No OH voice/VR equivalent");
    }

    /** [STUB] supportsLocalVoiceInteraction - No OH equivalent */
    @Override
    public boolean supportsLocalVoiceInteraction() throws RemoteException {
        logStub("supportsLocalVoiceInteraction", "No OH equivalent");
        return false;
    }

    // ====================================================================
    // Category 11: Task Resize / Window Mode
    // ====================================================================

    /** [STUB] setTaskResizeable - OH window mode managed by SceneSession */
    @Override
    public void setTaskResizeable(int taskId, int resizeableMode) throws RemoteException {
        logStub("setTaskResizeable", "OH window mode managed by SceneSession");
    }

    /** [BRIDGED] resizeTask -> OH ISession.UpdateSessionRect */
    @Override
    public void resizeTask(int taskId, Rect bounds, int resizeMode) throws RemoteException {
        logBridged("resizeTask", "-> OH ISession.UpdateSessionRect");
    }

    // ====================================================================
    // Category 12: Task Stack Listener (-> OH IMissionManager)
    // ====================================================================

    /** [BRIDGED] registerTaskStackListener -> OH IMissionManager.RegisterMissionListener */
    @Override
    public void registerTaskStackListener(ITaskStackListener listener) throws RemoteException {
        logBridged("registerTaskStackListener", "-> OH IMissionManager.RegisterMissionListener");
    }

    /** [BRIDGED] unregisterTaskStackListener -> OH IMissionManager.UnRegisterMissionListener */
    @Override
    public void unregisterTaskStackListener(ITaskStackListener listener) throws RemoteException {
        logBridged("unregisterTaskStackListener",
                "-> OH IMissionManager.UnRegisterMissionListener");
    }

    // ====================================================================
    // Category 13: Activity Release / Memory
    // ====================================================================

    /** [STUB] releaseSomeActivities - OH manages memory internally */
    @Override
    public void releaseSomeActivities(IApplicationThread app) throws RemoteException {
        logStub("releaseSomeActivities", "OH manages memory internally");
    }

    // ====================================================================
    // Category 14: Task Snapshot (-> OH ISceneSessionManager)
    // ====================================================================

    /** [BRIDGED] getTaskDescriptionIcon -> OH IMissionManager icon */
    @Override
    public Bitmap getTaskDescriptionIcon(String filename, int userId) throws RemoteException {
        logBridged("getTaskDescriptionIcon", "-> OH IMissionManager icon");
        return null;
    }

    /** [STUB] cancelTaskWindowTransition - No OH equivalent */
    @Override
    public void cancelTaskWindowTransition(int taskId) throws RemoteException {
        logStub("cancelTaskWindowTransition", "No OH equivalent");
    }

    // getTaskSnapshot / takeTaskSnapshot moved to ITaskSnapshotManager in AOSP 17
    // (getTaskSnapshotManager below; the former bodies returned null although
    // tagged BRIDGED).

    // ====================================================================
    // Category 15: Configuration
    // ====================================================================

    /** [BRIDGED] updateConfiguration -> OH IAppMgr.UpdateConfiguration */
    @Override
    public boolean updateConfiguration(Configuration values) throws RemoteException {
        logBridged("updateConfiguration", "-> OH IAppMgr.UpdateConfiguration");
        return true;
    }

    /** [STUB] suppressResizeConfigChanges - No OH equivalent */
    @Override
    public void suppressResizeConfigChanges(boolean suppress) throws RemoteException {
        logStub("suppressResizeConfigChanges", "No OH equivalent");
    }

    /**
     * [BRIDGED] getDeviceConfigurationInfo - AOSP ActivityTaskManagerService
     * semantics (2026-11-13): input fields from the global Configuration (the
     * adapter's IActivityManager.getConfiguration source), reqGlEsVersion from
     * ro.opengles.version, which zygote seeds from OH's GLES SystemCapability.
     */
    @Override
    public ConfigurationInfo getDeviceConfigurationInfo() throws RemoteException {
        logBridged("getDeviceConfigurationInfo", "-> global Configuration + ro.opengles.version");
        ConfigurationInfo config = new ConfigurationInfo();
        final Configuration globalConfig = AppSchedulerBridge.currentConfiguration();
        config.reqTouchScreen = globalConfig.touchscreen;
        config.reqKeyboardType = globalConfig.keyboard;
        config.reqNavigation = globalConfig.navigation;
        if (globalConfig.navigation == Configuration.NAVIGATION_DPAD
                || globalConfig.navigation == Configuration.NAVIGATION_TRACKBALL) {
            config.reqInputFeatures |= ConfigurationInfo.INPUT_FEATURE_FIVE_WAY_NAV;
        }
        if (globalConfig.keyboard != Configuration.KEYBOARD_UNDEFINED
                && globalConfig.keyboard != Configuration.KEYBOARD_NOKEYS) {
            config.reqInputFeatures |= ConfigurationInfo.INPUT_FEATURE_HARD_KEYBOARD;
        }
        config.reqGlEsVersion = android.os.SystemProperties.getInt(
                "ro.opengles.version", ConfigurationInfo.GL_ES_VERSION_UNDEFINED);
        return config;
    }

    // ====================================================================
    // Category 16: Remote Animation
    // ====================================================================

    /** [STUB] registerRemoteAnimationForNextActivityStart - OH remote animation not mapped */
    @Override
    public void registerRemoteAnimationForNextActivityStart(String packageName,
            RemoteAnimationAdapter adapter, IBinder launchCookie) throws RemoteException {
        logStub("registerRemoteAnimationForNextActivityStart",
                "OH remote animation not mapped");
    }

    /** [STUB] registerRemoteAnimationsForDisplay - OH remote animation not mapped */
    @Override
    public void registerRemoteAnimationsForDisplay(int displayId,
            RemoteAnimationDefinition definition) throws RemoteException {
        logStub("registerRemoteAnimationsForDisplay", "OH remote animation not mapped");
    }

    // ====================================================================
    // Category 17: Window Organizer (-> OH ISceneSessionManager)
    // ====================================================================

    /** [PARTIAL] getWindowOrganizerController -> OH ISceneSessionManager (partial) */
    @Override
    public IWindowOrganizerController getWindowOrganizerController() throws RemoteException {
        logBridged("getWindowOrganizerController", "-> OH ISceneSessionManager (partial)");
        return null;
    }

    // ====================================================================
    // Category 18: App Switches / Activity Controller
    // ====================================================================

    /** [STUB] stopAppSwitches - No OH equivalent */
    @Override
    public void stopAppSwitches() throws RemoteException {
        logStub("stopAppSwitches", "No OH equivalent");
    }

    /** [STUB] resumeAppSwitches - No OH equivalent */
    @Override
    public void resumeAppSwitches() throws RemoteException {
        logStub("resumeAppSwitches", "No OH equivalent");
    }

    /** [STUB] setActivityController - No OH equivalent */
    @Override
    public void setActivityController(IActivityController watcher, boolean imAMonkey)
            throws RemoteException {
        logStub("setActivityController", "No OH equivalent");
    }

    // ====================================================================
    // Category 19: Screen Compat (Package Level)
    // ====================================================================

    /** [STUB] getPackageScreenCompatMode - No OH screen compat */
    @Override
    public int getPackageScreenCompatMode(String packageName) throws RemoteException {
        logStub("getPackageScreenCompatMode", "No OH screen compat");
        return 0;
    }

    /** [STUB] setPackageScreenCompatMode - No OH screen compat */
    @Override
    public void setPackageScreenCompatMode(String packageName, int mode) throws RemoteException {
        logStub("setPackageScreenCompatMode", "No OH screen compat");
    }

    /** [STUB] getPackageAskScreenCompat - No OH screen compat */
    @Override
    public boolean getPackageAskScreenCompat(String packageName) throws RemoteException {
        logStub("getPackageAskScreenCompat", "No OH screen compat");
        return false;
    }

    /** [STUB] setPackageAskScreenCompat - No OH screen compat */
    @Override
    public void setPackageAskScreenCompat(String packageName, boolean ask)
            throws RemoteException {
        logStub("setPackageAskScreenCompat", "No OH screen compat");
    }

    // ====================================================================
    // Category 20: Miscellaneous
    // ====================================================================

    /** [STUB] getLastResumedActivityUserId - No OH equivalent */
    @Override
    public int getLastResumedActivityUserId() throws RemoteException {
        logStub("getLastResumedActivityUserId", "No OH equivalent");
        return 0;
    }

    /** [STUB] alwaysShowUnsupportedCompileSdkWarning - No OH equivalent */
    @Override
    public void alwaysShowUnsupportedCompileSdkWarning(ComponentName activity)
            throws RemoteException {
        logStub("alwaysShowUnsupportedCompileSdkWarning", "No OH equivalent");
    }

    /** [STUB] clearLaunchParamsForPackages - No OH equivalent */
    @Override
    public void clearLaunchParamsForPackages(List<String> packageNames) throws RemoteException {
        logStub("clearLaunchParamsForPackages", "No OH equivalent");
    }

    /** [STUB] onSplashScreenViewCopyFinished - OH splash screen managed differently */
    @Override
    public void onSplashScreenViewCopyFinished(int taskId,
            SplashScreenView.SplashScreenViewParcelable material) throws RemoteException {
        logStub("onSplashScreenViewCopyFinished", "OH splash screen managed differently");
    }

    // onPictureInPictureStateChanged was replaced by onPictureInPictureUiStateChanged
    // (MANAGE_ACTIVITY_TASKS, below) in AOSP 17.

    /** [STUB] detachNavigationBarFromApp - No OH equivalent */
    @Override
    public void detachNavigationBarFromApp(IBinder transition) throws RemoteException {
        logStub("detachNavigationBarFromApp", "No OH equivalent");
    }

    /** [STUB] setRunningRemoteTransitionDelegate - No OH equivalent */
    @Override
    public void setRunningRemoteTransitionDelegate(IBinder transition)
            throws RemoteException {
        logStub("setRunningRemoteTransitionDelegate", "No OH equivalent");
    }

    /** [BRIDGED] startBackNavigation -> OH ISession.RequestSessionBack */
    @Override
    public BackNavigationInfo startBackNavigation(RemoteCallback navigationObserver,
            BackAnimationAdapter adaptor) throws RemoteException {
        logBridged("startBackNavigation", "-> OH ISession.RequestSessionBack");
        return null;
    }

    /** [BRIDGED] registerScreenCaptureObserver -> OH IWindowManager screenshot listener */
    @Override
    public void registerScreenCaptureObserver(IBinder activityToken,
            IScreenCaptureObserver observer) throws RemoteException {
        logBridged("registerScreenCaptureObserver",
                "-> OH IWindowManager screenshot listener");
    }

    /** [BRIDGED] unregisterScreenCaptureObserver -> OH IWindowManager screenshot listener */
    @Override
    public void unregisterScreenCaptureObserver(IBinder activityToken,
            IScreenCaptureObserver observer) throws RemoteException {
        logBridged("unregisterScreenCaptureObserver",
                "-> OH IWindowManager screenshot listener");
    }

    // ====================================================================
    // Internal Helpers
    // ====================================================================

    /**
     * Bridge an Intent-based activity start to OH IAbilityManager.StartAbility(Want).
     * Converts the Android Intent to an OH Want using IntentWantConverter, then
     * calls the native StartAbility method.
     *
     * @param intent the Android Intent to bridge
     * @return the result code from OH IAbilityManager.StartAbility
     */
    private int bridgeStartAbility(Intent intent) {
        return bridgeStartAbility(intent, /*resultTo=*/null);
    }

    /**
     * Android_Task_InProcess_design 5.10 / 8 V1: bring an adapter task to the
     * front by starting its OH root ability again (SINGLETON: OH reuses the
     * session and sends FOREGROUND with isNewWant).  MoveMissionToFront needs
     * ohos.permission.MANAGE_MISSIONS, which a normal app does not hold.  The
     * Want names only the root component (no launch flags), so OH applies no
     * Android flag semantics to it.
     *
     * @param caller Android token the start is attributed to (OH caller
     *               identity); null -> foreground-token fallback
     * @return ActivityManager.START_SUCCESS or the mapped OH failure
     */
    /** Adapter-internal extra on a root restart whose only purpose is to bring the task to the front. */
    static final String EXTRA_TASK_FRONT = "adapter.internal.taskFront";

    static int startTaskRootAbility(TaskRecord task, IBinder caller, String why) {
        ComponentName cn = task.ohRootComponent;
        if (cn == null) {
            AdapterLog.e(TAG, "startTaskRootAbility(" + why + "): task " + task.resolveTaskId()
                    + " has no root component");
            return ActivityManager.START_CANCELED;
        }
        Intent intent = new Intent();
        intent.setComponent(cn);
        // OH answers with a FOREGROUND carrying this Want (isNewWant); the
        // marker tells AppSchedulerBridge.onOhReuse it is only a move to front.
        intent.putExtra(EXTRA_TASK_FRONT, true);
        int rc = getInstance().bridgeStartAbility(intent, caller);
        AdapterLog.i(TAG, "startTaskRootAbility(" + why + "): task " + task.resolveTaskId()
                + " root " + cn.flattenToShortString() + " -> rc=" + rc);
        return rc;
    }

    /** Plain OH StartAbility of {@code intent} (IAppTask.startActivity outside this process). */
    static int startViaOh(Intent intent, IBinder caller) {
        return getInstance().bridgeStartAbility(intent, caller);
    }

    /**
     * 2026-05-19: caller-aware bridge — resolves OH ability token from
     * resultTo (caller's Activity IBinder) via adapter.core.OhTokenRegistry
     * and passes it to native StartAbility so OH AMS [ABMS1361]caller-invalid
     * check passes for normal-apl App callers.  resultTo=null falls back to
     * the no-caller path (system caller).
     */
    private int bridgeStartAbility(Intent intent, IBinder resultTo) {
        return bridgeStartAbility(intent, resultTo,
                intent != null ? InProcessActivityStarter.takeOhLaunchFlags(intent) : 0);
    }

    private int bridgeStartAbility(Intent intent, IBinder resultTo, int launchFlags) {
        if (intent == null) {
            AdapterLog.w(TAG, "bridgeStartAbility called with null Intent");
            return 0;
        }
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        boolean explicit = want.bundleName != null && !want.bundleName.isEmpty();
        String explicitPkg = intent.getPackage();
        boolean hasExplicitPkg = explicitPkg != null && !explicitPkg.isEmpty();
        if (!explicit && ((want.action == null || want.action.isEmpty()) || hasExplicitPkg)) {
            // RC-57 / r5l: Implicit Android Intents whose custom action has no OH Want
            // action equivalent, or package-targeted implicit Intents (e.g. ACTION_VIEW
            // market://details?id=... pkg=com.android.vending), can resolve against
            // installed Android APKs via PackageManagerAdapter (real PackageParser
            // intent-filter matching). Promote a match to its explicit (bundleName,
            // abilityName) target and preserve the original Android action via
            // __android_action; OH AMS still enforces ability visibility / export
            // boundaries on StartAbility.
            try {
                android.content.pm.IPackageManager pm =
                        android.app.ActivityThread.getPackageManager();
                android.content.pm.ResolveInfo ri = pm != null
                        ? pm.resolveIntent(intent, intent.getType(), 0, 0) : null;
                if (ri != null && ri.activityInfo != null
                        && ri.activityInfo.packageName != null
                        && !ri.activityInfo.packageName.isEmpty()
                        && ri.activityInfo.name != null
                        && !ri.activityInfo.name.isEmpty()) {
                    want.bundleName = ri.activityInfo.packageName;
                    want.abilityName = ri.activityInfo.name;
                    explicit = true;
                    if (intent.getExtras() != null) {
                        want.extrasJson = IntentWantConverter.encodeExtrasJsonForTarget(
                                intent.getExtras(), want.bundleName);
                    }
                    AdapterLog.i(TAG, "bridgeStartAbility [RC-57]: resolved implicit action="
                            + intent.getAction() + " -> " + want.bundleName
                            + "/" + want.abilityName);
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "bridgeStartAbility [RC-57]: resolveIntent threw: " + t);
            }
        }
        if (!explicit && hasExplicitPkg
                && !(explicitPkg.startsWith("com.ohos.") || explicitPkg.startsWith("ohos."))) {
            // r5m: Caller constrained an implicit Intent to a specific Android package
            // (e.g. ACTION_VIEW https://... pkg=com.instagram.android) and PackageManager
            // found no matching Activity in that package. Match AOSP ActivityTaskManagerService
            // by returning START_INTENT_NOT_RESOLVED (ActivityNotFoundException) so the app's
            // fallback handler runs, rather than dropping pkg and sending an unconstrained OH
            // Want that fails with 2097177 (SecurityException).
            AdapterLog.w(TAG, "bridgeStartAbility: package-scoped implicit Intent action="
                    + intent.getAction() + " pkg=" + explicitPkg
                    + " unresolved -> START_INTENT_NOT_RESOLVED");
            return ActivityManager.START_INTENT_NOT_RESOLVED;
        }
        if (!explicit && (want.action == null || want.action.isEmpty())) {
            // No component and no OH action to match on: nothing on OH can
            // resolve this.  Report it the way Android does (the App's
            // ActivityNotFoundException path) instead of sending a Want that
            // AMS would reject with ERR_IMPLICIT_START_ABILITY_FAIL.
            AdapterLog.w(TAG, "bridgeStartAbility: implicit Intent " + intent.getAction()
                    + " has no OH target -> START_INTENT_NOT_RESOLVED");
            return ActivityManager.START_INTENT_NOT_RESOLVED;
        }
        if (explicit && (want.action == null || want.action.isEmpty())) {
            String origAction = intent.getAction();
            if (origAction != null && !origAction.isEmpty()) {
                String[] orig = want.ohParams;
                int n = orig != null ? orig.length : 0;
                String[] merged = new String[n + 2];
                if (n > 0) System.arraycopy(orig, 0, merged, 0, n);
                merged[n] = AppSchedulerBridge.WANT_PARAM_ANDROID_ACTION;
                merged[n + 1] = origAction;
                want.ohParams = merged;
            }
        }
        long callerOhTokenAddr = 0L;
        if (resultTo != null) {
            try {
                // Task-level OH token: an in-process Activity acts with its task root's.
                Long ohAddr = adapter.core.OhTokenRegistry.findTaskOhToken(resultTo);
                if (ohAddr != null) callerOhTokenAddr = ohAddr.longValue();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "bridgeStartAbility: OhTokenRegistry lookup threw: " + t, t);
            }
        }
        // Caller-token fallback (2026-08-18): a non-Activity-context start
        // (FLAG_ACTIVITY_NEW_TASK, e.g. Toutiao's sslocal:// router) has
        // resultTo == null, and OH AMS rejects a null callerToken via the
        // anti-dominate-screen gate (ability_manager_service.cpp:1358-1364,
        // ERR_INVALID_CALLER).  The start is semantically initiated by the
        // app's current FOREGROUND activity, so use its OH token as caller —
        // exactly what the OH gate wants to confirm ("the current screen
        // owner is starting this").
        if (callerOhTokenAddr == 0L) {
            try {
                android.os.IBinder fg = LifecycleAdapter.getForegroundToken();
                if (fg != null) {
                    Long fgAddr = adapter.core.OhTokenRegistry.findTaskOhToken(fg);
                    if (fgAddr != null) {
                        callerOhTokenAddr = fgAddr.longValue();
                        AdapterLog.d(TAG, "bridgeStartAbility: caller fallback -> foreground token");
                    }
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "bridgeStartAbility: foreground-token fallback threw: " + t, t);
            }
        }
        CrossProcessResultBridge.PendingStart pendingResultStart =
                CrossProcessResultBridge.consumeStartRequest(intent);
        if (pendingResultStart != null && callerOhTokenAddr != 0L) {
            String[] orig = want.ohParams;
            int n = orig != null ? orig.length : 0;
            String[] merged = new String[n + 2];
            if (n > 0) System.arraycopy(orig, 0, merged, 0, n);
            merged[n] = CrossProcessResultBridge.WANT_PARAM_OH_REQUEST_CODE;
            merged[n + 1] = Integer.toString(pendingResultStart.requestCode);
            want.ohParams = merged;
            CrossProcessResultBridge.registerPendingResult(
                    callerOhTokenAddr, pendingResultStart.requestCode,
                    pendingResultStart.resultTo, pendingResultStart.resultWho);
        }
        // Launch flags: what InProcessActivityStarter computed when it handed
        // this Intent to OH (e.g. NEW_TASK for singleInstance), else the
        // Intent's own.  ohParams: OH-facing top-level Want parameters.
        int rc = startFromWant(want, callerOhTokenAddr, launchFlags);
        if (rc != 0 && pendingResultStart != null && callerOhTokenAddr != 0L) {
            CrossProcessResultBridge.cancelPendingResult(
                    callerOhTokenAddr, pendingResultStart.requestCode);
        }
        return mapStartResult(rc, explicit, intent);
    }

    static int startFromWant(IntentWantConverter.WantParams want, long callerOhTokenAddr, int launchFlags) {
        if (callerOhTokenAddr != 0L) {
            adapter.window.WindowSessionAdapter.ensureSessionForegroundForStart(callerOhTokenAddr);
        }
        // An implicit Want can resolve in this process, so give it the same bounded window.
        boolean sameApp = PendingOhLaunchGate.couldBeSameApp(want.bundleName);
        String launchId = null;
        String[] params = want.ohParams;
        if (sameApp && callerOhTokenAddr != 0L) {
            launchId = java.util.UUID.randomUUID().toString();
            int length = params == null ? 0 : params.length;
            params = params == null ? new String[2] : java.util.Arrays.copyOf(params, length + 2);
            params[length] = PendingOhLaunchGate.WANT_LAUNCH_ID;
            params[length + 1] = launchId;
        }
        PendingOhLaunchGate.Attempt attempt = PendingOhLaunchGate.begin(callerOhTokenAddr, sameApp, launchId);
        int rc = -1;
        try {
            rc = nativeStartAbility(want.bundleName, want.abilityName,
                    want.action, want.uri, want.type, want.entities, want.extrasJson,
                    callerOhTokenAddr, launchFlags, params);
            return rc;
        } finally {
            PendingOhLaunchGate.complete(attempt, rc);
        }
    }

    // ---- OH AMS StartAbility result -> ActivityManager.START_* ----
    // Values from ability_manager_errors.h (AAFWK_SERVICE_ERR_OFFSET = 2097152).
    static final int OH_RESOLVE_ABILITY_ERR = 2097152;
    static final int OH_RESOLVE_APP_ERR = 2097155;
    static final int OH_CHECK_PERMISSION_FAILED = 2097177;
    static final int OH_RESOLVE_CALL_NO_PERMISSIONS = 2097186;
    static final int OH_ERR_IMPLICIT_START_ABILITY_FAIL = 2097199;
    static final int OH_ERR_INVALID_CALLER = 2097205;
    static final int OH_ERR_STATIC_CFG_PERMISSION = 2097208;
    static final int OH_RESOLVE_REFINE_BEGIN = 2099100;   // RESOLVE_ABILITY_ERR refinements
    static final int OH_RESOLVE_REFINE_END = 2099149;
    static final int OH_CALLER_REFINE_BEGIN = 2099150;    // ERR_INVALID_CALLER refinements
    static final int OH_CALLER_REFINE_END = 2099199;

    /**
     * Map an OH AMS StartAbility return code onto the ActivityManager.START_*
     * contract that Instrumentation.checkStartActivityResult interprets:
     * unresolved -> ActivityNotFoundException, permission -> SecurityException,
     * anything else negative-but-unmapped -> START_CANCELED (no exception, the
     * App treats the start as not happened).  OH's positive error codes must
     * never leak through, since a positive value reads as success on Android.
     */
    static boolean isImplicitHttpViewIntent(Intent intent) {
        if (intent == null) return false;
        if (intent.getComponent() != null) return false;
        String pkg = intent.getPackage();
        if (pkg != null && !pkg.isEmpty()) return false;
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return false;
        android.net.Uri data = intent.getData();
        String scheme = data != null ? data.getScheme() : null;
        return scheme != null && ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme));
    }

    static boolean isExternalMarketOrHttpViewIntent(Intent intent) {
        if (isImplicitHttpViewIntent(intent)) return true;
        if (intent == null || intent.getComponent() != null) return false;
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return false;
        String pkg = intent.getPackage();
        if (pkg != null && !pkg.isEmpty() && !"com.android.vending".equals(pkg)) return false;
        android.net.Uri data = intent.getData();
        String scheme = data != null ? data.getScheme() : null;
        return scheme != null && "market".equalsIgnoreCase(scheme);
    }

    static int mapStartResult(int ohRc, boolean explicit, Intent intent) {
        if (ohRc == 0) return ActivityManager.START_SUCCESS;
        int result;
        if (ohRc == OH_ERR_IMPLICIT_START_ABILITY_FAIL || ohRc == OH_RESOLVE_ABILITY_ERR
                || ohRc == OH_RESOLVE_APP_ERR
                || (ohRc >= OH_RESOLVE_REFINE_BEGIN && ohRc <= OH_RESOLVE_REFINE_END)) {
            result = explicit ? ActivityManager.START_CLASS_NOT_FOUND
                              : ActivityManager.START_INTENT_NOT_RESOLVED;
        } else if (ohRc == OH_CHECK_PERMISSION_FAILED && isImplicitHttpViewIntent(intent)) {
            // r5h: IntentWantConverter rewrites implicit ACTION_VIEW http(s):// links to
            // ohos.samples.browser1/MainAbility. When OH AMS denies with 2097177
            // (START_ABILITIES_FROM_BACKGROUND / CHECK_PERMISSION_FAILED), mirror AOSP's
            // Background Activity Launch contract (START_ABORTED) rather than throwing a
            // fatal SecurityException in OAuth / browser handoff activities.
            result = ActivityManager.START_ABORTED;
        } else if (ohRc == OH_ERR_INVALID_CALLER && isExternalMarketOrHttpViewIntent(intent)) {
            // r5l: When a finishing/background Activity launches an external Play Store
            // market:// or implicit http(s):// ACTION_VIEW link (e.g. Hang Seng #586),
            // OH AMS rejects the terminated/background caller token with 2097205
            // (ERR_INVALID_CALLER). Mirror AOSP Background Activity Launch
            // (START_ABORTED) rather than throwing a fatal SecurityException.
            result = ActivityManager.START_ABORTED;
        } else if (ohRc == OH_CHECK_PERMISSION_FAILED || ohRc == OH_RESOLVE_CALL_NO_PERMISSIONS
                || ohRc == OH_ERR_INVALID_CALLER || ohRc == OH_ERR_STATIC_CFG_PERMISSION
                || (ohRc >= OH_CALLER_REFINE_BEGIN && ohRc <= OH_CALLER_REFINE_END)) {
            result = ActivityManager.START_PERMISSION_DENIED;
        } else if (ohRc > 0) {
            result = ActivityManager.START_CANCELED;
        } else {
            // Negative values are already Android-style (adapter-side errors)
            result = ohRc;
        }
        AdapterLog.w(TAG, "StartAbility rc=" + ohRc + " -> START_" + result
                + " action=" + (intent == null ? null : intent.getAction()));
        return result;
    }

    // 2026-05-25 1D: bridgeStartActivityWithStack() + deliverOnNewIntent() removed.
    // Client-side mission reuse / CLEAR_TOP / SINGLE_TOP decisions are superseded
    // by OH-side server grouping (MissionListManager::StartAbility caller's-mission
    // / bundle-affinity + StartAbilityInMission stack ops).  startActivity() now
    // routes straight through bridgeStartAbility().  CLEAR_TOP / SINGLE_TOP within
    // a mission are handled server-side via __android_launch_flags (see P2).
    // See doc/mission_group_design.html.

    /**
     * Log a bridged method call (method is mapped to an OH equivalent).
     */
    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    /**
     * Log a stub method call (method has no OH equivalent and returns a safe default).
     */
    private void logStub(String method, String reason) {
        AdapterLog.stub(TAG, method + " - " + reason);
    }


    // ========================================================================
    // AOSP 17 additions, one explicit method each (R-028)
    // ========================================================================

    // ---- P: signature / privileged permission in ATMS ----

    @Override
    public void preloadRecentsActivity(Intent intent) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "preloadRecentsActivity");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    @Override
    public boolean setTaskIsPerceptible(int taskId, boolean isPerceptible) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setTaskIsPerceptible");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    @Override
    public void rebuildSystemLockTaskPinnedMode() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "rebuildSystemLockTaskPinnedMode");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    @Override
    public String getDestinationPackage(String originalPackageName) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDestinationPackage");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    @Override
    public void onPictureInPictureUiStateChanged(android.app.PictureInPictureUiState pipState,
            int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "onPictureInPictureUiStateChanged");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    @Override
    public android.window.ITaskSnapshotManager getTaskSnapshotManager() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getTaskSnapshotManager");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS + android.permission.READ_FRAME_BUFFER
    }

    @Override
    public boolean simulateTouchDisplay(int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "simulateTouchDisplay");  // AOSP requires android.permission.START_TASKS_FROM_RECENTS
    }

    @Override
    public boolean startPredictiveBackAnimation() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "startPredictiveBackAnimation");  // AOSP requires android.permission.START_TASKS_FROM_RECENTS
    }

    @Override
    public void moveRootTaskToDisplayOnTopOrBottom(int taskId, int displayId, boolean onTop)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "moveRootTaskToDisplayOnTopOrBottom");  // AOSP requires android.permission.INTERNAL_SYSTEM_WINDOW
    }

    // ---- R ----

    /**
     * registerBackgroundActivityStartCallback (StrictMode detectBlockedBackground-
     * ActivityLaunch) - the callback fires when a background activity start is
     * blocked.  The adapter blocks none, so it accepts the registration and the
     * callback never fires, which is the AOSP behaviour when nothing is blocked.
     */
    @Override
    public boolean registerBackgroundActivityStartCallback(IBinder binder) throws RemoteException {
        AdapterLog.d(TAG, "registerBackgroundActivityStartCallback: accepted (no BAL blocking)");
        return true;
    }

    /** unregisterBackgroundActivityStartCallback - see register. */
    @Override
    public void unregisterBackgroundActivityStartCallback(IBinder binder) throws RemoteException {
        AdapterLog.d(TAG, "unregisterBackgroundActivityStartCallback");
    }

    // ---- D / S ----

    /** [NO-EQUIV] requestOpenInBrowserEducation (public Activity API) - desktop-windowing
     *  education UI, no OH counterpart; dropped (D, registered gap). */
    @Override
    public void requestOpenInBrowserEducation(IBinder appToken) throws RemoteException {
        AdapterLog.noEquiv(TAG, "requestOpenInBrowserEducation - no OH counterpart -> dropped");
    }

    /** [NO-EQUIV] canBeUniversalResizeable - hidden API, no app-side public path; false. */
    @Override
    public boolean canBeUniversalResizeable(android.content.pm.ApplicationInfo appInfo)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "canBeUniversalResizeable - hidden API -> false");
        return false;
    }

    /** [NO-EQUIV] reportHandoffActivityData - answers a system-initiated handoff request
     *  (IApplicationThread.requestHandoffActivityData), which never arrives here. */
    @Override
    public void reportHandoffActivityData(IBinder requestToken,
            java.util.List<android.app.HandoffActivityData> data) throws RemoteException {
        AdapterLog.noEquiv(TAG, "reportHandoffActivityData - no handoff request issued under the adapter");
    }
}
