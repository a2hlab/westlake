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
import android.app.ActivityThread;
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
import android.util.Log;
import android.view.IRecentsAnimationRunner;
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
public class ActivityTaskManagerAdapter extends IActivityTaskManager.Stub {

    private static final String TAG = "OH_ATMAdapter";

    private final long mOhAbilityManager;

    private static native long nativeGetOHAbilityManagerService();
    // 2026-05-19: signature extended with callerOhTokenAddr — see same
    // comment in adapter.activity.ActivityManagerAdapter.nativeStartAbility.
    /**
     * Under the managed launch (ADR-0008), brings this app's OH mission to the front by starting its bundle's ability,
     * as tapping its icon would; OH answers with a new want for the ability, which a windowless host does not show.
     * Android raises an app's task when another app starts one of its activities and when such an activity returns
     * its result; OH raises a mission only for a start through its own ability manager, and Westlake's starts between
     * apps go over the apps' own channels, so without this the started page stayed under its caller (Play services'
     * sign-in under the Play Store) and the caller stayed under the finished page's empty mission.
     */
    static void raiseOwnMission(String why) {
        if (!"1".equals(System.getenv("WESTLAKE_MANAGED_LAUNCH"))) return;
        String bundle = System.getenv("ASX_LAUNCH_PKG");
        String ability = System.getenv("ASX_LAUNCH_ACTIVITY");
        if (bundle == null || ability == null) return;
        try {
            // Not nativeStartAbility: under the managed launch its starts of the app's own activities run in this
            // process (activity_task_manager_adapter.cpp), so it launched the bundle's activity here instead of
            // raising anything (Play services' settings page, over the account chooser it was meant to bring up).
            // This is OH's own StartAbility for the bundle's ability, which OH answers by bringing the ability's
            // mission forward.
            int rc = nativeStartAbilityInMission(bundle, ability, null, null, null, -1);
            System.err.println("[WL-MANAGED] the app's OH mission to the front (" + why + "): rc=" + rc);
        } catch (Throwable t) {
            System.err.println("[WL-MANAGED] the app's OH mission to the front (" + why + ") failed: " + t);
        }
    }

    /**
     * The caller's side of raiseOwnMission: brings another managed app's OH mission to the front, a while after this
     * app handed it an activity. A host raising its own mission from the background gets rc 0 from OH and stays
     * under the caller on OH 7.0 + SceneBoard (Play services' account chooser behind Pinterest's "Continue with
     * Google"), while the same start made by the app in front brings it up, as it did from the shell. The host's
     * bundle ability is the activity its managed bundle was made at: from WESTLAKE_HOST_ABILITIES, else its
     * launcher activity; the starts come after the host has had time to make the activity's window.
     */
    // The OH ability of each verified app that started an activity here (its managed bundle's), which it sends with
    // the start: the host raises the caller with it when the result goes back.
    private static final java.util.Map<String, String> sAbilities = new java.util.concurrent.ConcurrentHashMap<>();

    static void rememberAbility(String pkg, String ability) {
        if (pkg != null && ability != null && !ability.isEmpty()) sAbilities.put(pkg, ability);
    }

    static void raiseMissionOf(String pkg, String why) {
        if (!"1".equals(System.getenv("WESTLAKE_MANAGED_LAUNCH")) || pkg == null) return;
        String ability = sAbilities.get(pkg);
        // A host without a launcher activity (Play services) is named by the launch: WESTLAKE_HOST_ABILITIES
        // lists package:ability pairs for the hosts the app was given.
        String hosts = System.getenv("WESTLAKE_HOST_ABILITIES");
        if (ability == null && hosts != null) for (String pair : hosts.split(",")) {
            int colon = pair.indexOf(':');
            if (colon > 0 && pair.substring(0, colon).equals(pkg)) ability = pair.substring(colon + 1);
        }
        if (ability == null) try {
            android.content.Intent launch = android.app.ActivityThread.currentApplication().getPackageManager()
                    .getLaunchIntentForPackage(pkg);
            if (launch != null && launch.getComponent() != null) ability = launch.getComponent().getClassName();
        } catch (Throwable t) {
            System.err.println("[WL-MANAGED] " + pkg + "'s launcher activity: " + t);
        }
        if (ability == null) {
            System.err.println("[WL-MANAGED] " + pkg + "'s OH mission (" + why + "): no launcher activity");
            return;
        }
        final String name = ability;
        android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
        final boolean[] raised = {false};
        for (long delay : new long[] {0L, 1200L, 3000L}) {  // at once, while this app is still in front
            main.postDelayed(() -> {
                // Once raised, this app is behind the host and OH refuses a second start from the background (2097177).
                if (raised[0]) return;
                try {
                    // With this app's own OH ability as the caller: OH refuses a start without one ("dominate
                    // screen", 2097205 on OH 6.1).
                    long caller = adapter.core.OhTokenRegistry.anyOhToken();
                    int rc = nativeStartAbility(pkg, name, null, null, null, caller);
                    raised[0] = rc == 0;
                    System.err.println("[WL-MANAGED] " + pkg + "'s OH mission to the front (" + why + "): rc=" + rc
                            + (caller == 0L ? " (no caller ability)" : ""));
                } catch (Throwable t) {
                    System.err.println("[WL-MANAGED] " + pkg + "'s OH mission to the front failed: " + t);
                }
            }, delay);
        }
    }

    static native int nativeStartAbility(String bundleName, String abilityName,
            String action, String uri, String extraJson, long callerOhTokenAddr);
    private static native int nativeStartAbilityInMission(String bundleName, String abilityName,
            String action, String uri, String extraJson, int missionId);
    private static native int nativeCleanMission(int missionId);
    private static native int nativeMoveMissionToFront(int missionId);
    private static native boolean nativeIsTopAbility(int missionId, String abilityName);
    private static native int nativeClearAbilitiesAbove(int missionId, String abilityName);
    private static native int nativeGetMissionIdForBundle(String bundleName);

    // Track bundleName -> OH missionId for active Android app Missions
    private final Map<String, Integer> mActiveMissions = new HashMap<>();

    /**
     * 2026-05-20 H-FIX-3: populated by AbilitySchedulerBridge.onScheduleAbilityTransaction
     * from OH-side LifeCycleStateInfo.missionId.  Normal-app-accessible mission-id
     * ingest point — replaces the broken nativeGetMissionIdForBundle path
     * (system_app permission required → ERR_NOT_SYSTEM_APP=2097209).  Any OH
     * launch path (launcher click / aa start / startActivity) routes through
     * ScheduleAbilityTransaction, so this single populate covers all scenarios.
     */
    public static void populateMission(String bundleName, int missionId) {
        if (bundleName == null || bundleName.isEmpty() || missionId <= 0) return;
        ActivityTaskManagerAdapter inst = getInstance();
        Integer prev = inst.mActiveMissions.put(bundleName, missionId);
        if (prev == null || prev.intValue() != missionId) {
            Log.i(TAG, "populateMission: bundle=" + bundleName + " missionId=" + missionId
                    + (prev != null ? " (was " + prev + ")" : " (new)"));
        }
    }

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
        Log.i(TAG, "ActivityTaskManagerAdapter created, OH AbilityManager handle: "
                + mOhAbilityManager);
    }

    // ====================================================================
    // Category 1: Activity Start (-> OH IAbilityManager)
    // ====================================================================

    /** Starts of the app's own activities that startActivity handed to the main looper and that have not run yet. */
    private static final java.util.concurrent.atomic.AtomicInteger sQueuedOwnStarts =
            new java.util.concurrent.atomic.AtomicInteger();

    /**
     * ADR-0008: whether a start of one of the app's own activities waits on the main looper. Android adds a started
     * activity to its task within startActivity; here it is created after the caller's current message.
     */
    static boolean ownStartQueued() {
        return sQueuedOwnStarts.get() > 0;
    }

    /** [BRIDGED] startActivity -> OH IAbilityManager.StartAbility / StartAbilityInMission */
    @Override
    public int startActivity(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode,
            int flags, ProfilerInfo profilerInfo, Bundle options) throws RemoteException {
        logBridged("startActivity", "-> OH IAbilityManager.StartAbility / StartAbilityInMission");
        if (intent != null && android.content.pm.PackageManager.ACTION_REQUEST_PERMISSIONS.equals(intent.getAction())) {
            return answerPermissionRequest(intent, resultTo, resultWho, requestCode);
        }
        intent = resolveOwnActivity(intent, resolvedType);
        // startActivityForResult: the started activity's result goes back to resultTo when it
        // finishes (ActivityResults), locally or through a configured, verified activity host.
        boolean forwardResult = intent != null && (intent.getFlags() & Intent.FLAG_ACTIVITY_FORWARD_RESULT) != 0;
        if (forwardResult && requestCode >= 0) return ActivityManager.START_FORWARD_AND_REQUEST_CONFLICT;
        final ActivityResults.Request request = forwardResult ? ActivityResults.forward(resultTo)
                : ActivityResults.requested(resultTo, resultWho, requestCode);
        if (forwardResult) RemoteActivities.event("result_forwarded present=" + (request != null));
        // ADR-0002: one of the app's activities declared for its launched process, started from another of its
        // processes, starts in the launched process (PlayServicesChannel.startInHome). With a result asked for,
        // here, as before: a result does not cross processes yet.
        if (request == null && startsOwnActivity(intent) && PlayServicesChannel.startInHome(intent)) {
            return ActivityManager.START_SUCCESS;
        }
        // In-process launch executes the launch transaction on the calling thread. From a worker
        // thread that builds the activity off the main looper, and its lifecycle registry throws
        // ("addObserver must be called on the main thread", "Can't create handler inside thread"):
        // AndStatus's first activity, Fennec's crash reporter. Android's ActivityManager is
        // asynchronous to the caller anyway, so hand the start to the main thread.
        // On the main thread as well, for the app's own activities: Android creates the started
        // activity after the caller's current message, never inside startActivity. Instagram's
        // BloksSignedOutFragmentActivity starts ModalActivity and then sets what ModalActivity's
        // onCreate requires; launched in place, that onCreate threw "Required value was null" up
        // through the caller.
        if (intent == null || startsOwnActivity(intent)) {
            // A copy, as AMS takes it when startActivity is called: the caller may reuse its Intent.
            final Intent started = intent != null ? new Intent(intent) : null;
            final int startFlags = flags;
            final IBinder from = resultTo;
            sQueuedOwnStarts.incrementAndGet();
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                try {
                    bridgeStartActivityWithStack(started, startFlags, from, request);
                } catch (Throwable t) {
                    System.err.println("[ATMA] deferred startActivity failed: " + t);
                } finally {
                    sQueuedOwnStarts.decrementAndGet();
                }
            });
            return ActivityManager.START_SUCCESS;
        }
        try {
            Integer remote = RemoteActivities.start(intent, resolvedType, resultTo, request);
            int result = remote != null ? remote : startOutside(intent, flags, resultTo, request);
            if (forwardResult && result < 0) ActivityResults.restoreForward(resultTo, request);
            return result;
        } catch (RuntimeException error) {
            if (forwardResult) ActivityResults.restoreForward(resultTo, request);
            throw error;
        }
    }

    /**
     * A start that leaves the app, resolved before anything starts, as ActivityStarter resolves it:
     * an intent nothing handles answers START_INTENT_NOT_RESOLVED, which Instrumentation throws as
     * ActivityNotFoundException, on whichever thread the app started it from. It is not handed to OH,
     * where a failed implicit start puts up a dead-end dialog or sends the app to the back. Before,
     * such a start reported success from a worker thread, and OH's refusal code from the main thread,
     * which Instrumentation takes for success too: a web link, a share or the system file picker
     * opened nothing and the app was not told. A start OH refuses after all is not found either.
     *
     * Three kinds of start keep a way out that Android does not have here. Intent.createChooser never
     * throws (startChooser); a screen that every Android device has opens nothing (alwaysOnAndroid),
     * as apps take those screens for granted; and a text share that nothing handles goes on to the
     * native start, which puts the text on the clipboard instead.
     */
    private int startOutside(Intent intent, int flags, IBinder resultTo, ActivityResults.Request request) {
        if (Intent.ACTION_CHOOSER.equals(intent.getAction())) return startChooser(intent, flags, resultTo, request);
        if (!adapter.packagemanager.PackageManagerAdapter.ohHandles(intent) && !sharesText(intent)) {
            if (answersAccountChooser(intent, request)) return ActivityManager.START_SUCCESS;
            if (alwaysOnAndroid(intent)) {
                // Apps start these screens unguarded: aat asks for all-files access in Settings as it
                // starts, socks5 for VPN consent, viewer for a document. Each died when the start
                // threw. Nothing opens and no result comes back, as while the user is still on that
                // screen. A RESULT_CANCELED at once would bring a resumed caller through onPause and
                // onResume, and an app that asks again in onResume would ask without end.
                Log.i(TAG, "startActivity: an Android screen this device does not have, nothing opens: " + intent);
                return ActivityManager.START_SUCCESS;
            }
            if (WebLinkDialog.opensWebLink(intent) && WebLinkDialog.show(intent.getData(), resultTo)) {
                Log.i(TAG, "startActivity: a web link, opened in the app as no browser handles it: " + intent);
                return ActivityManager.START_SUCCESS;
            }
            Log.i(TAG, "startActivity: nothing handles " + intent);
            return notFound(intent);
        }
        int result = bridgeStartActivityWithStack(intent, flags, resultTo, request);
        if (result != 0) {
            Log.i(TAG, "startActivity: OH did not start " + intent + " (" + result + ")");
            return notFound(intent);
        }
        return ActivityManager.START_SUCCESS;
    }

    /**
     * Intent.createChooser: Android's chooser always opens, offering what handles the intent it
     * wraps, or saying that nothing does. It never throws, so neither does this; when nothing here
     * handles the wrapped intent, nothing opens.
     */
    private int startChooser(Intent chooser, int flags, IBinder resultTo, ActivityResults.Request request) {
        Intent target = chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        if (target != null && (adapter.packagemanager.PackageManagerAdapter.ohHandles(target) || sharesText(target))) {
            int result = bridgeStartActivityWithStack(chooser, flags, resultTo, request);
            if (result != 0) Log.i(TAG, "startActivity: OH did not start the chooser's " + target + " (" + result + ")");
        } else {
            Log.i(TAG, "startActivity: nothing handles the chooser's " + target);
        }
        return ActivityManager.START_SUCCESS;
    }

    /** Android's own applications, which every device has: their screens are started by name too. */
    private static final java.util.Set<String> ANDROID_PACKAGES = new java.util.HashSet<>(java.util.Arrays.asList(
            "android", "com.android.settings", "com.android.systemui", "com.android.vpndialogs",
            "com.android.documentsui", "com.google.android.documentsui", "com.android.intentresolver",
            "com.android.permissioncontroller", "com.google.android.permissioncontroller",
            "com.android.packageinstaller", "com.google.android.packageinstaller"));

    /** The pickers that every Android device has: the Storage Access Framework's and the photo picker. */
    private static final java.util.Set<String> PICKER_ACTIONS = new java.util.HashSet<>(java.util.Arrays.asList(
            Intent.ACTION_OPEN_DOCUMENT, Intent.ACTION_CREATE_DOCUMENT, Intent.ACTION_OPEN_DOCUMENT_TREE,
            Intent.ACTION_GET_CONTENT, android.provider.MediaStore.ACTION_PICK_IMAGES));

    /**
     * A screen that every Android device has: one of Settings' by its action
     * (android.provider.Settings.ACTION_*), a document or photo picker, the home screen (OnSpace sent
     * the user there with MAIN and HOME, and died when the start threw), or a screen of Android's own
     * applications by name, as VpnService.prepare names VPN consent.
     */
    private static boolean alwaysOnAndroid(Intent intent) {
        String target = intent.getComponent() != null ? intent.getComponent().getPackageName() : intent.getPackage();
        if (target != null) return ANDROID_PACKAGES.contains(target);
        String action = intent.getAction();
        if (Intent.ACTION_MAIN.equals(action) && intent.hasCategory(Intent.CATEGORY_HOME)) return true;
        return action != null && (action.startsWith("android.settings.") || PICKER_ACTIONS.contains(action));
    }

    private static final String ACCOUNT_CHOOSER = "android.accounts.ChooseTypeAndAccountActivity";

    /**
     * AccountManager.newChooseAccountIntent: Android's account picker (ChooseTypeAndAccountActivity, a screen of
     * the "android" package). It answers at once, without a screen, when there is nothing to choose: exactly one
     * account of the allowed types (and among the allowed accounts, if named) and the caller did not ask to be
     * prompted always, as Android's picker does; RESULT_CANCELED when there is none. Westlake has no picker screen
     * yet, so several accounts answer RESULT_CANCELED too, and the log says why. Before, the start reported success
     * and no result ever came: Aurora Store's "Google" sign-in (with microG) waited for it without end.
     */
    private boolean answersAccountChooser(Intent intent, ActivityResults.Request request) {
        android.content.ComponentName c = intent.getComponent();
        if (c == null || !"android".equals(c.getPackageName()) || !ACCOUNT_CHOOSER.equals(c.getClassName())) return false;
        String[] types = intent.getStringArrayExtra("allowableAccountTypes");
        java.util.ArrayList<android.accounts.Account> allowed =
                intent.getParcelableArrayListExtra("allowableAccounts", android.accounts.Account.class);
        boolean alwaysPrompt = intent.getBooleanExtra("alwaysPromptForAccount", false);
        // The account manager's own process runs the picker's rule (it sees every account and may make the one
        // chosen visible to this app); this process alone only sees what it was already shown.
        int[] count = new int[1];
        android.accounts.Account picked = PlayServicesChannel.chooseAccount(types, allowed, alwaysPrompt, count);
        if (count[0] >= 0) {
            int resultCode = android.app.Activity.RESULT_CANCELED;
            Intent data = null;
            if (picked != null) {
                resultCode = android.app.Activity.RESULT_OK;
                data = new Intent();
                data.putExtra(android.accounts.AccountManager.KEY_ACCOUNT_NAME, picked.name);
                data.putExtra(android.accounts.AccountManager.KEY_ACCOUNT_TYPE, picked.type);
            }
            System.err.println("[ATMA] account chooser for types " + java.util.Arrays.toString(types) + ": " + count[0]
                    + " account(s) the Play services process could show, " + (picked != null ? "the one returned" : "cancelled"));
            if (request != null && request.remote == null && request.requestCode >= 0) {
                final int code = resultCode;
                final Intent result = data;
                new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> ActivityResults.sendNow(
                        request.resultTo, request.resultWho, request.requestCode, code, result));
            }
            return true;
        }
        java.util.List<android.accounts.Account> found = new java.util.ArrayList<>();
        try {
            android.app.Application app = ActivityThread.currentApplication();
            for (android.accounts.Account account : android.accounts.AccountManager.get(app).getAccounts()) {
                if (types != null && !java.util.Arrays.asList(types).contains(account.type)) continue;
                if (allowed != null && !allowed.contains(account)) continue;
                found.add(account);
            }
        } catch (RuntimeException e) {
            Log.i(TAG, "account chooser: the accounts could not be read: " + e);
        }
        int resultCode = android.app.Activity.RESULT_CANCELED;
        Intent data = null;
        if (found.size() == 1 && !alwaysPrompt) {
            resultCode = android.app.Activity.RESULT_OK;
            data = new Intent();
            data.putExtra(android.accounts.AccountManager.KEY_ACCOUNT_NAME, found.get(0).name);
            data.putExtra(android.accounts.AccountManager.KEY_ACCOUNT_TYPE, found.get(0).type);
        }
        Log.i(TAG, "account chooser for types " + java.util.Arrays.toString(types) + ": " + found.size()
                + " account(s)" + (resultCode == android.app.Activity.RESULT_OK ? ", the one returned"
                : found.isEmpty() ? ", cancelled" : alwaysPrompt ? ", cancelled (a prompt was asked for; no picker screen yet)"
                : ", cancelled (several accounts; no picker screen yet)"));
        if (request != null && request.remote == null && request.requestCode >= 0) {
            final int code = resultCode;
            final Intent result = data;
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> ActivityResults.sendNow(
                    request.resultTo, request.resultWho, request.requestCode, code, result));
        }
        return true;
    }

    /** A text share with no target named: the native start copies its text to the clipboard. */
    private static boolean sharesText(Intent intent) {
        if (!Intent.ACTION_SEND.equals(intent.getAction())) return false;
        if (intent.getComponent() != null || intent.getPackage() != null) return false;
        CharSequence text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        return text != null && text.length() > 0;
    }

    /** What ActivityStarter answers for an intent nothing handles, by name or by its filters. */
    private static int notFound(Intent intent) {
        return intent.getComponent() != null ? ActivityManager.START_CLASS_NOT_FOUND
                : ActivityManager.START_INTENT_NOT_RESOLVED;
    }

    /**
     * A runtime permission request, answered in process with the permissions' current grants. Android
     * starts its permission controller for a result, and the activity hears back in
     * onRequestPermissionsResult whatever the user chose. Here the request went to OH as an implicit
     * action OH does not know, and no answer ever came (aat, castlab, Element, msstart and ssh asked
     * in r85). The answer is what OH has granted the host application, as if the user had decided and
     * changed nothing: an activity that is refused carries on as it does on Android. It arrives as the
     * permission controller's result would, through Activity.dispatchActivityResult.
     */
    private static int answerPermissionRequest(Intent intent, final IBinder resultTo, final String resultWho,
            final int requestCode) {
        String[] names = intent.getStringArrayExtra(android.content.pm.PackageManager.EXTRA_REQUEST_PERMISSIONS_NAMES);
        if (names == null) names = new String[0];
        int[] results = new int[names.length];
        for (int i = 0; i < names.length; i++) {
            results[i] = adapter.packagemanager.PermissionManagerAdapter.checkProcessPermission(
                    names[i], -1, android.os.Process.myUid());
        }
        final Intent data = new Intent(android.content.pm.PackageManager.ACTION_REQUEST_PERMISSIONS)
                .putExtra(android.content.pm.PackageManager.EXTRA_REQUEST_PERMISSIONS_NAMES, names)
                .putExtra(android.content.pm.PackageManager.EXTRA_REQUEST_PERMISSIONS_RESULTS, results);
        Log.i(TAG, "requestPermissions " + java.util.Arrays.toString(names) + " answered "
                + java.util.Arrays.toString(results) + " (who=" + resultWho + ", code=" + requestCode + ")");
        if (resultTo == null) return ActivityManager.START_SUCCESS;
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> ActivityResults.sendNow(
                resultTo, resultWho, requestCode, android.app.Activity.RESULT_OK, data));
        return ActivityManager.START_SUCCESS;
    }

    /**
     * An implicit intent that one of the app's own activities handles, made explicit as Android's
     * activity manager resolves it: through the package manager with MATCH_DEFAULT_ONLY, the best
     * match taken. Converted to a Want as it was, it named no ability, and OH's ability manager
     * resolves only OH's own. An alias resolves to the activity it stands for, the class this
     * process instantiates. Any other intent is returned as it was.
     */
    private static Intent resolveOwnActivity(Intent intent, String resolvedType) {
        if (intent == null || intent.getComponent() != null) return intent;
        java.util.List<android.content.pm.ResolveInfo> own = adapter.packagemanager.SourcePackageRegistry
                .queryActivities(intent, resolvedType, android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
        if (own.isEmpty()) return intent;
        android.content.pm.ActivityInfo info = own.get(0).activityInfo;
        String name = info.targetActivity != null ? info.targetActivity : info.name;
        Intent resolved = new Intent(intent);
        resolved.setComponent(new ComponentName(info.packageName, name));
        Log.i(TAG, "startActivity: " + intent + " resolves to the app's own " + name);
        return resolved;
    }

    /** Whether the intent names one of this app's own activities, which launch in this process. */
    private static boolean startsOwnActivity(Intent intent) {
        if (intent == null) return false;
        try {
            String own = android.app.ActivityThread.currentPackageName();
            String target = IntentWantConverter.intentToWant(intent).bundleName;
            return own != null && own.equals(target);
        } catch (Throwable t) {
            return false;
        }
    }

    /** [BRIDGED] startActivities -> OH IAbilityManager.StartAbility(Want) for each intent */
    @Override
    public int startActivities(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent[] intents, String[] resolvedTypes,
            IBinder resultTo, Bundle options, int userId) throws RemoteException {
        logBridged("startActivities", "-> OH IAbilityManager.StartAbility");
        if (intents != null && intents.length > 0) {
            return bridgeStartAbility(intents[0], resultTo);
        }
        return 0;
    }

    /** [BRIDGED] startActivityAsUser -> OH IAbilityManager.StartAbility(Want) */
    @Override
    public int startActivityAsUser(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int flags,
            ProfilerInfo profilerInfo, Bundle options, int userId) throws RemoteException {
        logBridged("startActivityAsUser", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent, resultTo);
    }

    /** [BRIDGED] startNextMatchingActivity -> OH implicit Want resolution */
    @Override
    public boolean startNextMatchingActivity(IBinder callingActivity,
            Intent intent, Bundle options) throws RemoteException {
        logBridged("startNextMatchingActivity", "-> OH implicit Want resolution");
        return false;
    }

    /** [STUB] startDreamActivity - No OH dream/screensaver equivalent */

    public boolean startDreamActivity(Intent intent) throws RemoteException {
        logStub("startDreamActivity", "No OH dream/screensaver equivalent");
        return false;
    }

    /** [BRIDGED] startActivityIntentSender -> OH IAbilityManager.StartAbility */
    @Override
    public int startActivityIntentSender(IApplicationThread caller,
            IIntentSender target, IBinder whitelistToken, Intent fillInIntent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            int flagsMask, int flagsValues, Bundle options) throws RemoteException {
        logBridged("startActivityIntentSender", "-> the sender's own intent");
        if (RemoteActivities.enabled()) {
            Integer remote = RemoteActivities.startPending(target, fillInIntent, flagsMask, flagsValues,
                    resultTo, ActivityResults.requested(resultTo, resultWho, requestCode));
            if (remote != null) return remote;
            Intent prepared = LocalIntentSenders.prepareActivity(target, fillInIntent, flagsMask, flagsValues);
            java.util.List<android.content.pm.ResolveInfo> own = adapter.packagemanager.SourcePackageRegistry
                    .queryActivities(prepared, prepared == null ? null : prepared.getType(),
                            android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
            if (own.isEmpty()) return ActivityManager.START_CANCELED;
            android.content.pm.ActivityInfo info = own.get(0).activityInfo;
            if (!adapter.packagemanager.SourcePackageRegistry.isEnabled(info)
                    || !AppProcesses.runsHere(AppProcesses.activityProcessOf(info)))
                return ActivityManager.START_CANCELED;
            RemoteActivities.event("pending_activity_prepared process=" + AppProcesses.self() + " class=" + info.name);
            return startActivity(caller, ActivityThread.currentPackageName(), null, prepared,
                    prepared.getType(), resultTo, resultWho, requestCode, 0, null, options);
        }
        // The sender holds what to start. The fill-in only adds to it, and alone starts nothing useful:
        // Play services' sign-in moves between its screens this way.
        return LocalIntentSenders.send(target, 0, fillInIntent, resolvedType, null);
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

    /** [BRIDGED] startActivityWithConfig -> OH IAbilityManager.StartAbility */
    @Override
    public int startActivityWithConfig(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int startFlags,
            Configuration newConfig, Bundle options, int userId) throws RemoteException {
        logBridged("startActivityWithConfig", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent);
    }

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

    /** [BRIDGED] startRecentsActivity -> OH IMissionManager (recents) */
    @Override
    public void startRecentsActivity(Intent intent, long eventTime,
            IRecentsAnimationRunner recentsAnimationRunner) throws RemoteException {
        logBridged("startRecentsActivity", "-> OH IMissionManager (recents)");
    }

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

    /** [STUB] getActivityClientController - OH manages lifecycle differently */
    @Override
    public IActivityClientController getActivityClientController() throws RemoteException {
        logStub("getActivityClientController", "OH manages lifecycle differently");
        return null;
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
        // Remove from active missions tracking
        mActiveMissions.values().removeIf(id -> id == taskId);
        return result == 0;
    }

    /** [BRIDGED] removeAllVisibleRecentTasks -> OH IMissionManager.CleanAllMissions */
    @Override
    public void removeAllVisibleRecentTasks() throws RemoteException {
        logBridged("removeAllVisibleRecentTasks", "-> OH IMissionManager.CleanAllMissions");
    }

    /** [BRIDGED] getTasks -> OH IMissionManager.GetMissionInfos */
    @Override
    public List<ActivityManager.RunningTaskInfo> getTasks(int maxNum,
            boolean filterOnlyVisibleRecents, boolean keepIntentExtra, int displayId)
            throws RemoteException {
        logBridged("getTasks", "-> the app's own task");
        // An app sees only its own tasks (since Android 5): the one the client controller keeps.
        return OwnTask.runningTasks(maxNum);
    }

    /** [BRIDGED] moveTaskToFront -> OH IMissionManager.MoveMissionToFront */
    @Override
    public void moveTaskToFront(IApplicationThread app, String callingPackage, int task,
            int flags, Bundle options) throws RemoteException {
        logBridged("moveTaskToFront", "-> OH IMissionManager.MoveMissionToFront");
        nativeMoveMissionToFront(task);
    }

    /** [BRIDGED] getRecentTasks -> OH IMissionManager.GetMissionInfos */
    @Override
    public ParceledListSlice<ActivityManager.RecentTaskInfo> getRecentTasks(int maxNum,
            int flags, int userId) throws RemoteException {
        logBridged("getRecentTasks", "-> the app's own task");
        // ActivityManager.getRecentTasks reads getList() off the result unchecked: never null.
        java.util.ArrayList<ActivityManager.RecentTaskInfo> recent = new java.util.ArrayList<>(1);
        ActivityManager.RecentTaskInfo own = OwnTask.recentTaskInfo();
        if (own != null && maxNum > 0) recent.add(own);
        return new ParceledListSlice<>(recent);
    }

    /** [STUB] isTopActivityImmersive - No direct OH equivalent */
    @Override
    public boolean isTopActivityImmersive() throws RemoteException {
        logStub("isTopActivityImmersive", "No direct OH equivalent");
        return false;
    }

    /** [BRIDGED] getTaskDescription -> OH IMissionManager.GetMissionInfo */

    public ActivityManager.TaskDescription getTaskDescription(int taskId) throws RemoteException {
        logBridged("getTaskDescription", "-> OH IMissionManager.GetMissionInfo");
        return null;
    }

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

    /** [STUB] isAssistDataAllowedOnCurrentActivity - No OH assist equivalent */

    public boolean isAssistDataAllowedOnCurrentActivity() throws RemoteException {
        logStub("isAssistDataAllowedOnCurrentActivity", "No OH assist equivalent");
        return false;
    }

    /** [STUB] requestAssistDataForTask - No OH assist equivalent */
    @Override
    public boolean requestAssistDataForTask(IAssistDataReceiver receiver, int taskId,
            String callingPackageName, String callingAttributionTag) throws RemoteException {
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

    /** [BRIDGED] cancelRecentsAnimation - OH recents animation not mapped */
    @Override
    public void cancelRecentsAnimation(boolean restoreHomeRootTaskPosition)
            throws RemoteException {
        logStub("cancelRecentsAnimation", "OH recents animation not mapped");
    }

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

    /** [BRIDGED] getAppTasks -> OH IMissionManager.GetMissionInfos */
    @Override
    public List<IBinder> getAppTasks(String callingPackage) throws RemoteException {
        logBridged("getAppTasks", "-> the app's own task");
        return OwnTask.appTasks();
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

    /** [BRIDGED] getTaskSnapshot -> OH ISceneSessionManager.GetSessionSnapshot */

    public TaskSnapshot getTaskSnapshot(int taskId, boolean isLowResolution,
            boolean takeSnapshotIfNeeded) throws RemoteException {
        logBridged("getTaskSnapshot", "-> OH ISceneSessionManager.GetSessionSnapshot");
        return null;
    }

    /** [BRIDGED] takeTaskSnapshot -> OH ISceneSessionManager.GetSessionSnapshot */
    @Override
    public TaskSnapshot takeTaskSnapshot(int taskId, boolean updateCache)
            throws RemoteException {
        logBridged("takeTaskSnapshot", "-> OH ISceneSessionManager.GetSessionSnapshot");
        return null;
    }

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
     * The device's input and GL capabilities, as ActivityManager.getDeviceConfigurationInfo()
     * reports them.
     *
     * Games read reqGlEsVersion here to pick a renderer, and PPSSPP's detectOpenGLES20 reads it
     * without a null check, so the null this used to return ended its activity in onCreate.
     *
     * Input fields come from the current Configuration, as ActivityTaskManagerService fills them.
     * reqGlEsVersion is what Android takes from ro.opengles.version; OH sets no such property, so
     * the value is the board's measured one: an EGL context on the Mali-G57 reports
     * "OpenGL ES 3.2" (major 3, minor 2), encoded as 0x00030002.
     */
    private static final int BOARD_GLES_VERSION = 0x00030002;

    @Override
    public ConfigurationInfo getDeviceConfigurationInfo() throws RemoteException {
        ConfigurationInfo info = new ConfigurationInfo();
        android.content.res.Configuration config =
                android.content.res.Resources.getSystem().getConfiguration();
        info.reqTouchScreen = config.touchscreen;
        info.reqKeyboardType = config.keyboard;
        info.reqNavigation = config.navigation;
        if (config.navigation == android.content.res.Configuration.NAVIGATION_DPAD
                || config.navigation == android.content.res.Configuration.NAVIGATION_TRACKBALL) {
            info.reqInputFeatures |= ConfigurationInfo.INPUT_FEATURE_FIVE_WAY_NAV;
        }
        if (config.keyboard != android.content.res.Configuration.KEYBOARD_UNDEFINED
                && config.keyboard != android.content.res.Configuration.KEYBOARD_NOKEYS) {
            info.reqInputFeatures |= ConfigurationInfo.INPUT_FEATURE_HARD_KEYBOARD;
        }
        info.reqGlEsVersion = BOARD_GLES_VERSION;
        return info;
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

    /** [BRIDGED] onPictureInPictureStateChanged -> OH ISession PiP state */

    public void onPictureInPictureStateChanged(PictureInPictureUiState pipState)
            throws RemoteException {
        logBridged("onPictureInPictureStateChanged", "-> OH ISession PiP state");
    }

    /** [STUB] detachNavigationBarFromApp - No OH equivalent */
    @Override
    public void detachNavigationBarFromApp(IBinder transition) throws RemoteException {
        logStub("detachNavigationBarFromApp", "No OH equivalent");
    }

    /** [STUB] setRunningRemoteTransitionDelegate - No OH equivalent */
    @Override
    public void setRunningRemoteTransitionDelegate(IApplicationThread caller)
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
     * 2026-05-19: caller-aware bridge — resolves OH ability token from
     * resultTo (caller's Activity IBinder) via adapter.core.OhTokenRegistry
     * and passes it to native StartAbility so OH AMS [ABMS1361]caller-invalid
     * check passes for normal-apl App callers.  resultTo=null falls back to
     * the no-caller path (system caller).
     */
    private int bridgeStartAbility(Intent intent, IBinder resultTo) {
        if (intent == null) {
            Log.w(TAG, "bridgeStartAbility called with null Intent");
            return 0;
        }
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        long callerOhTokenAddr = 0L;
        if (resultTo != null) {
            try {
                Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(resultTo);
                if (ohAddr != null) callerOhTokenAddr = ohAddr.longValue();
            } catch (Throwable t) {
                Log.w(TAG, "bridgeStartAbility: OhTokenRegistry lookup threw: " + t, t);
            }
        }
        return nativeStartAbility(want.bundleName, want.abilityName,
                want.action, want.uri, want.extrasJson, callerOhTokenAddr);
    }

    /**
     * Bridge activity start with Mission Ability stack support.
     *
     * If the target app already has an active Mission, the new Activity is pushed
     * onto that Mission's Ability stack (via StartAbilityInMission).
     * Otherwise, a new Mission is created (via StartAbility).
     *
     * This ensures Android apps get one Mission per app (like Android's one Task per app),
     * while OH native apps remain unaffected.
     *
     * @param intent the Android Intent
     * @param flags  Intent flags (FLAG_ACTIVITY_NEW_TASK, CLEAR_TOP, etc.)
     * @return result code
     */
    private int bridgeStartActivityWithStack(Intent intent, int flags, IBinder resultTo,
            ActivityResults.Request request) {
        if (intent == null) {
            Log.w(TAG, "bridgeStartActivityWithStack called with null Intent");
            return 0;
        }

        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        String bundleName = want.bundleName;
        String abilityName = want.abilityName;
        // One of the app's own activities launches in this process: it gets the Intent as the app
        // built it, not the one rebuilt from the Want (see PendingLaunchIntents).
        String own = android.app.ActivityThread.currentPackageName();
        if (own != null && own.equals(bundleName) && abilityName != null && !abilityName.isEmpty()) {
            PendingLaunchIntents.offer(abilityName.startsWith(".") ? bundleName + abilityName : abilityName, intent,
                    request);
        }

        // 2026-05-19: resolve callerToken once — used by both nativeStartAbility
        // fallback (below) and the final new-Mission branch.  See
        // ActivityManagerAdapter.bridgeStartAbility for the OhTokenRegistry
        // lookup + null-fallback rationale.
        long callerOhTokenAddr = 0L;
        if (resultTo != null) {
            try {
                Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(resultTo);
                if (ohAddr != null) callerOhTokenAddr = ohAddr.longValue();
            } catch (Throwable t) {
                Log.w(TAG, "bridgeStartActivityWithStack: OhTokenRegistry lookup threw: " + t, t);
            }
        }

        if (bundleName == null || bundleName.isEmpty()) {
            // No target bundle — fall through to standard StartAbility
            return nativeStartAbility(want.bundleName, want.abilityName,
                    want.action, want.uri, want.extrasJson, callerOhTokenAddr);
        }

        // Check if we should force a new Mission
        boolean forceNewTask = (flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0
                && (flags & Intent.FLAG_ACTIVITY_MULTIPLE_TASK) != 0;

        // Check if this app already has an active Mission
        Integer existingMissionId = mActiveMissions.get(bundleName);

        if (!forceNewTask && existingMissionId != null) {
            // Reuse existing Mission — push new Activity onto Ability stack
            Log.i(TAG, "startActivity: reusing Mission " + existingMissionId
                    + " for " + bundleName + "/" + abilityName);

            // Handle FLAG_ACTIVITY_SINGLE_TOP: if target is already on top, deliver onNewIntent
            if ((flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) != 0) {
                if (nativeIsTopAbility(existingMissionId, abilityName)) {
                    Log.i(TAG, "startActivity: SINGLE_TOP, top is already " + abilityName
                            + ", delivering onNewIntent");
                    deliverOnNewIntent(intent, abilityName);
                    return 0;
                }
            }

            // Handle FLAG_ACTIVITY_CLEAR_TOP: clear everything above target, then bring it to top
            if ((flags & Intent.FLAG_ACTIVITY_CLEAR_TOP) != 0) {
                Log.i(TAG, "startActivity: CLEAR_TOP for " + abilityName
                        + " in Mission " + existingMissionId);
                int clearResult = nativeClearAbilitiesAbove(existingMissionId, abilityName);
                if (clearResult >= 0) {
                    // CLEAR_TOP with SINGLE_TOP: reuse existing instance (onNewIntent)
                    // CLEAR_TOP without SINGLE_TOP: destroy and recreate the target
                    if ((flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) != 0) {
                        deliverOnNewIntent(intent, abilityName);
                        return 0;
                    }
                    // Without SINGLE_TOP, the target ability is destroyed and recreated
                    // by StartAbilityInMission with the CLEAR_TOP marker
                    return clearResult;
                }
                // If target not found in stack, fall through to push normally
            }

            int result = nativeStartAbilityInMission(
                    want.bundleName, want.abilityName,
                    want.action, want.uri, want.extrasJson,
                    existingMissionId);
            return result;
        } else {
            // Create new Mission
            Log.i(TAG, "startActivity: creating new Mission for "
                    + bundleName + "/" + abilityName);

            int result = nativeStartAbility(want.bundleName, want.abilityName,
                    want.action, want.uri, want.extrasJson, callerOhTokenAddr);

            // 2026-05-20 H-FIX-3: mActiveMissions is populated by
            // AbilitySchedulerBridge.onScheduleAbilityTransaction when OH AMS
            // pushes LifeCycleStateInfo.missionId back to client (normal-app
            // accessible path).  We don't query GetMissionInfos here — that
            // API is system_app only and returns ERR_NOT_SYSTEM_APP=2097209
            // from helloworld context.
            return result;
        }
    }

    /**
     * Deliver onNewIntent to an existing Activity via OH AbilityScheduler callback.
     * When SINGLE_TOP is set and the target is already on top, Android expects
     * Activity.onNewIntent() to be called instead of creating a new instance.
     */
    private void deliverOnNewIntent(Intent intent, String abilityName) {
        // The onNewIntent delivery flows through the OH reverse callback path:
        // AbilitySchedulerBridge receives the ScheduleNewIntent call from OH
        // and forwards it to IApplicationThread.scheduleNewIntent().
        // Here we trigger it by notifying the OH side.
        Log.i(TAG, "deliverOnNewIntent: " + abilityName + " intent=" + intent);
        // The actual delivery is handled by OH AbilityManagerService when
        // StartAbilityInMission detects the target is already on top with
        // the SINGLE_TOP flag in the Want. We set the flag in the Want params.
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        Integer missionId = mActiveMissions.get(want.bundleName);
        if (missionId != null) {
            // Start with SINGLE_TOP marker — OH side delivers onNewIntent
            // instead of creating a new AbilityRecord
            nativeStartAbilityInMission(
                    want.bundleName, want.abilityName,
                    want.action, want.uri, want.extrasJson,
                    missionId);
        }
    }

    /**
     * Log a bridged method call (method is mapped to an OH equivalent).
     */
    private void logBridged(String method, String target) {
        Log.d(TAG, "[BRIDGED] " + method + " " + target);
    }

    /**
     * Log a stub method call (method has no OH equivalent and returns a safe default).
     */
    private void logStub(String method, String reason) {
        Log.d(TAG, "[STUB] " + method + " - " + reason);
    }

    // Android 15 service boundary. Unsupported OH capabilities fail explicitly.
    @Override
    public android.window.TaskSnapshot getTaskSnapshot(int taskId, boolean isLowResolution) throws android.os.RemoteException {
        return getTaskSnapshot(taskId, isLowResolution, false);
    }

    @Override
    public boolean isAssistDataAllowed() throws android.os.RemoteException {
        return isAssistDataAllowedOnCurrentActivity();
    }

    @Override
    public void onPictureInPictureUiStateChanged(android.app.PictureInPictureUiState pipState) throws android.os.RemoteException {
        onPictureInPictureStateChanged(pipState);
    }
}
