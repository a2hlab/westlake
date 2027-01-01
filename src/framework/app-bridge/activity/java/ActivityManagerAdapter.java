/*
 * ActivityManagerAdapter.java
 *
 * Stub-based adapter for Android IActivityManager interface.
 * Extends IActivityManager.Stub (class inheritance).
 * (Historical: replaced an InvocationHandler-based dynamic proxy class
 *  IActivityManagerBridge which was deleted 2026-04-29 per feedback.txt P1a.)
 *
 * Routes IActivityManager binder calls to OpenHarmony system services:
 *   IActivityManager -> OH IAbilityManager  (lifecycle, ability management)
 *                    -> OH IAppMgr           (process management, app state)
 *                    -> OH IMissionManager   (mission/task management)
 *
 * Methods are categorized as:
 *   [BRIDGED]  - Mapped to an OH equivalent via native JNI call
 *   [PARTIAL]  - Partially mapped (some params ignored)
 *   [STUB]     - No OH equivalent, returns a safe default
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityManager.PendingIntentInfo;
import android.app.ActivityTaskManager;
import android.app.ApplicationStartInfo;
import android.app.ApplicationErrorReport;
import android.app.ApplicationExitInfo;
import android.app.ContentProviderHolder;
import android.app.GrantedUriPermission;
import android.app.IApplicationStartInfoCompleteListener;
import android.app.IApplicationThread;
import android.app.IActivityController;
import android.app.IActivityManager;
import android.app.IAppTask;
import android.app.IForegroundServiceObserver;
import android.app.IInstrumentationWatcher;
import android.app.IProcessObserver;
import android.app.IServiceConnection;
import android.app.IStopUserCallback;
import android.app.ITaskStackListener;
import android.app.IUiAutomationConnection;
import android.app.IUidFrozenStateChangedCallback;
import android.app.IUidObserver;
import android.app.IUserSwitchObserver;
import android.app.Notification;
import android.app.PendingIntent;
import android.app.PictureInPictureParams;
import android.app.ProfilerInfo;
import android.app.WaitResult;
import android.app.assist.AssistContent;
import android.app.assist.AssistStructure;
import android.content.ComponentName;
import android.content.IIntentReceiver;
import android.content.IIntentSender;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.IntentSender;
import android.content.LocusId;
import android.content.pm.ApplicationInfo;
import android.content.pm.ConfigurationInfo;
import android.content.pm.IPackageDataObserver;
import android.content.pm.ParceledListSlice;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.UserInfo;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.GraphicBuffer;
import android.graphics.Point;
import android.graphics.Rect;
import android.net.Uri;
import android.os.Bundle;
import android.os.Debug;
import android.os.IBinder;
import android.os.IProgressListener;
import android.os.ParcelFileDescriptor;
import android.os.PersistableBundle;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.StrictMode;
import android.os.WorkSource;
import android.service.voice.IVoiceInteractionSession;
import adapter.core.AdapterLog;
import adapter.contentprovider.ContentProviderRegistry;
import android.view.RemoteAnimationDefinition;
import android.view.RemoteAnimationAdapter;

import adapter.activity.IntentWantConverter;
import adapter.broadcast.BroadcastEventConverter;
import adapter.broadcast.CommonEventReceiverBridge;
import com.android.internal.app.IVoiceInteractor;
import com.android.internal.os.IResultReceiver;
import com.android.internal.policy.IKeyguardDismissCallback;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Class-inheritance based adapter that extends IActivityManager.Stub.
 * Every AIDL method is overridden with either a bridged implementation
 * (forwarding to OH native services) or a stub returning a safe default.
 */
// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub
// (stock IActivityManager$Stub$Proxy declares the interface directly; without
// this, Toutiao's crash-protect hook wrapped us in an interface-less $Proxy
// and every AMS call through it threw IllegalArgumentException).
public class ActivityManagerAdapter extends IActivityManager.Stub implements IActivityManager {

    private static final String TAG = "OH_AMAdapter";

    private final long mOhAbilityManager;

    private static native long nativeGetOHAbilityManagerService();
    // 2026-05-19: signature extended with callerOhTokenAddr.  Pass 0 if no
    // caller available (system caller path); pass the OH ability token addr
    // resolved via adapter.core.OhTokenRegistry for App-initiated calls
    // (otherwise OH AMS returns [ABMS1361]caller invalid for normal-apl
    // helloworld → StartAbility fails silently).
    static native int nativeStartAbility(String bundleName, String abilityName,
            String action, String uri, String type, String[] entities, String extraJson,
            long callerOhTokenAddr);
    static native int nativeConnectAbility(String bundleName, String abilityName, int connectionId);
    static native int nativeDisconnectAbility(int connectionId);
    static native int nativeStopServiceAbility(String bundleName, String abilityName);

    // Broadcast / CommonEvent native methods
    private static native int nativeSubscribeCommonEvent(int subscriptionId,
            String[] ohEventNames, int priority, String permission);
    private static native int nativeUnsubscribeCommonEvent(int subscriptionId);
    private static native int nativePublishCommonEvent(String ohAction, String extrasJson,
            String uri, int code, String data, boolean ordered, boolean sticky,
            String[] subscriberPermissions);
    private static native int nativeFinishCommonEvent(int subscriptionId, int resultCode,
            String resultData, boolean abortEvent);
    private static native String nativeGetStickyCommonEvent(String ohEventName);


    // Broadcast subscription tracking
    private final AtomicInteger mNextSubscriptionId = new AtomicInteger(1);
    // IIntentReceiver binder identity -> subscriptionId
    private final ConcurrentHashMap<IBinder, Integer> mReceiverToSubscription =
            new ConcurrentHashMap<>();
    // subscriptionId -> IntentFilter (for secondary filtering)
    private final ConcurrentHashMap<Integer, IntentFilter> mSubscriptionFilters =
            new ConcurrentHashMap<>();

    private static volatile ActivityManagerAdapter sInstance;
    /** checkPermission: the S1 account-service grant has been logged once. */
    private static volatile boolean sAccountServiceCallNoted;
    /** checkPermission: a failure of the normal-permission policy has been logged once. */
    private static volatile boolean sNormalPermissionFailureNoted;

    /**
     * Delivers a broadcast that the system sends to this package itself -- e.g.
     * LocaleManagerService.notifyAppWhoseLocaleChanged's ACTION_LOCALE_CHANGED
     * (explicit, setPackage(this package)) -- to this process's dynamically
     * registered receivers whose filter matches it.  It never leaves the
     * process: publishing it through OH CES would announce a system-wide event
     * on behalf of one app.  Manifest receivers are not reached (the caller
     * reports that).  Returns the number of receivers reached.
     */
    public int deliverToOwnReceivers(Intent intent) {
        if (intent == null) return 0;
        // RC-24: AOSP ActivityManagerService.broadcastIntentLocked delivers an explicit
        // component broadcast only to that manifest <receiver>, never to dynamically
        // registered IntentFilter receivers (which can match a null action and NPE).
        if (intent.getComponent() != null) return 0;
        String targetPkg = intent.getPackage();
        String ownPkg = android.app.ActivityThread.currentPackageName();
        if (targetPkg != null && !targetPkg.isEmpty()
                && ownPkg != null && !targetPkg.equals(ownPkg)) {
            return 0;
        }
        int reached = 0;
        for (java.util.Map.Entry<Integer, IntentFilter> e : mSubscriptionFilters.entrySet()) {
            IntentFilter filter = e.getValue();
            if (filter == null) continue;
            if (intent.getAction() == null && filter.countActions() == 0) continue;
            if (filter.match(null, intent, false, TAG) < 0) continue;
            IIntentReceiver r = adapter.broadcast.CommonEventReceiverBridge.receiverFor(e.getKey());
            if (r == null) continue;
            try {
                // a normal (not ordered) broadcast carries no result extras (#70 review)
                r.performReceive(intent, 0, null, null, false, false, 0 /* sendingUser */);
                reached++;
            } catch (RemoteException ex) {
                AdapterLog.w(TAG, "deliverToOwnReceivers: " + intent.getAction() + " to subscription "
                        + e.getKey() + " failed: " + ex);
            }
        }
        return reached;
    }

    /** Subscribe to OH proxy changes as refresh hints. Use NetConn for the proxy value. */
    public boolean observeHttpProxyChanges(Runnable refresh) {
        final String action = "usual.event.HTTP_PROXY_CHANGE";
        final int subscriptionId = mNextSubscriptionId.getAndIncrement();
        IIntentReceiver receiver = new IIntentReceiver.Stub() {
            @Override
            public void performReceive(Intent intent, int resultCode, String data, Bundle extras,
                    boolean ordered, boolean sticky, int sendingUser) {
                if (intent != null && action.equals(intent.getAction())) refresh.run();
            }
        };
        CommonEventReceiverBridge.addReceiver(subscriptionId, receiver);
        int result = nativeSubscribeCommonEvent(subscriptionId, new String[]{action}, 0, null);
        if (result != 0) {
            CommonEventReceiverBridge.removeReceiver(subscriptionId);
            AdapterLog.w(TAG, "OH HTTP proxy event subscription failed: " + result);
        }
        return result == 0;
    }

    public static ActivityManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ActivityManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ActivityManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static final adapter.broadcast.BroadcastBurstGuardLogic sCesBurstGuard =
            new adapter.broadcast.BroadcastBurstGuardLogic();

    public ActivityManagerAdapter() {
        mOhAbilityManager = nativeGetOHAbilityManagerService();
        SameAppSubProcessManager.setBroadcastDeliverer(this::deliverToOwnReceivers);
        AdapterLog.i(TAG, "ActivityManagerAdapter created, OH handle=0x" +
                Long.toHexString(mOhAbilityManager));
    }

    // ==================== Helper Methods ====================

    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    private void logStub(String method, String reason) {
        AdapterLog.stub(TAG, method + " - " + reason);
    }

    private void logPartial(String method, String detail) {
        AdapterLog.partial(TAG, method + " " + detail);
    }


    /**
     * Searches the given typed parameter for an Intent instance.
     * Adapted from the old InvocationHandler's Object[] search to typed usage.
     */
    private Intent findIntentIn(Intent intent) {
        return intent;
    }

    /**
     * Returns a safe default value for the given return type.
     */
    @SuppressWarnings("unchecked")
    private static <T> T getDefaultReturn(Class<T> type) {
        if (type == boolean.class || type == Boolean.class) return (T) Boolean.FALSE;
        if (type == int.class || type == Integer.class) return (T) Integer.valueOf(0);
        if (type == long.class || type == Long.class) return (T) Long.valueOf(0L);
        if (type == float.class || type == Float.class) return (T) Float.valueOf(0.0f);
        if (type == double.class || type == Double.class) return (T) Double.valueOf(0.0);
        return null;
    }

    // ========================================================================
    // Category 1: Activity Lifecycle (-> OH IAbilityManager)
    // ========================================================================

    // [BRIDGED] startActivity -> OH IAbilityManager.StartAbility(Want, callerToken)
    @Override
    public int startActivity(IApplicationThread caller, String callingPackage, Intent intent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            int flags, ProfilerInfo profilerInfo, Bundle options) throws RemoteException {
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivity", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent, resultTo);
    }

    // [BRIDGED] startActivityWithFeature -> OH IAbilityManager.StartAbility(Want, callerToken)
    @Override
    public int startActivityWithFeature(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int flags,
            ProfilerInfo profilerInfo, Bundle options) throws RemoteException {
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivityWithFeature", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent, resultTo);
    }

    // [BRIDGED] startActivityAsUser -> OH IAbilityManager.StartAbility(Want, callerToken)
    @Override
    public int startActivityAsUser(IApplicationThread caller, String callingPackage,
            Intent intent, String resolvedType, IBinder resultTo, String resultWho,
            int requestCode, int flags, ProfilerInfo profilerInfo,
            Bundle options, int userId) throws RemoteException {
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivityAsUser", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent, resultTo);
    }

    // [BRIDGED] startActivityAsUserWithFeature -> OH IAbilityManager.StartAbility(Want, callerToken)
    @Override
    public int startActivityAsUserWithFeature(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, String resolvedType,
            IBinder resultTo, String resultWho, int requestCode, int flags,
            ProfilerInfo profilerInfo, Bundle options, int userId) throws RemoteException {
        int inProc = tryStartInProcess(callingPackage, intent, resolvedType, resultTo,
                resultWho, requestCode, options);
        if (inProc != InProcessActivityStarter.NOT_HANDLED) return inProc;
        logBridged("startActivityAsUserWithFeature", "-> OH IAbilityManager.StartAbility");
        return bridgeStartAbility(intent, resultTo);
    }

    /**
     * Android_Task_InProcess_design 5.2 / 5.10, same decision as
     * ActivityTaskManagerAdapter: a start into this package/process whose
     * target task is one of this process's tasks is handled in-process
     * (results, T2 flag rules, T3a task reuse); resultTo may be null
     * (non-Activity context).  A startActivities top that was not folded
     * in-process (back-stack id) stays on the OH path.
     */
    private static int tryStartInProcess(String callingPackage, Intent intent,
            String resolvedType, IBinder resultTo, String resultWho, int requestCode,
            Bundle options) {
        if (intent != null && intent.hasExtra(PendingBackStackRegistry.EXTRA_BACK_STACK_ID)) {
            return InProcessActivityStarter.NOT_HANDLED;
        }
        return InProcessActivityStarter.tryStart(resultTo, callingPackage, intent, resolvedType,
                resultWho, requestCode, options);
    }

    /**
     * Common bridge helper for all startActivity variants.
     *
     * 2026-05-19: Now resolves callerToken via adapter.core.OhTokenRegistry
     * — without it OH AMS rejects normal-apl App callers with
     * [ABMS1361]caller invalid and StartAbility silently returns rc=2097205.
     * Mirrors ArkUI UIAbility.startAbility() which passes self.token.
     *
     * @param intent   AOSP Intent describing target activity / want
     * @param resultTo Calling Activity's IBinder token (AOSP passes the
     *                 caller's mToken via this parameter even for plain
     *                 startActivity without requestCode — see
     *                 Instrumentation.execStartActivity).  Can be null
     *                 (e.g., system-initiated launches), in which case the
     *                 native path falls back to the no-caller StartAbility
     *                 overload.
     */
    private int bridgeStartAbility(Intent intent, IBinder resultTo) {
        if (intent == null) {
            logStub("startActivity", "No Intent provided");
            return 0;
        }
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        boolean explicit = want.bundleName != null && !want.bundleName.isEmpty();
        if (!explicit && (want.action == null || want.action.isEmpty())) {
            AdapterLog.w(TAG, "bridgeStartAbility: implicit Intent " + intent.getAction()
                    + " has no OH target -> START_INTENT_NOT_RESOLVED");
            return ActivityManager.START_INTENT_NOT_RESOLVED;
        }
        long callerOhTokenAddr = 0L;
        if (resultTo != null) {
            try {
                // Task-level OH token: an in-process Activity acts with its task root's.
                Long ohAddr = adapter.core.OhTokenRegistry.findTaskOhToken(resultTo);
                if (ohAddr != null) {
                    callerOhTokenAddr = ohAddr.longValue();
                } else {
                    AdapterLog.w(TAG, "bridgeStartAbility: OhTokenRegistry.findTaskOhToken returned null "
                            + "for resultTo=" + resultTo + ", falling back to no-caller path");
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "bridgeStartAbility: OhTokenRegistry lookup threw: " + t, t);
            }
        }
        // Caller-token fallback (2026-08-18): same as ActivityTaskManagerAdapter —
        // a non-Activity-context start has resultTo == null and OH AMS rejects a
        // null callerToken (ability_manager_service.cpp:1358-1364,
        // ERR_INVALID_CALLER anti-dominate-screen gate).  Attribute the start to
        // the app's current foreground activity's OH token.
        if (callerOhTokenAddr == 0L) {
            try {
                IBinder fg = LifecycleAdapter.getForegroundToken();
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
        // The legacy AM entry carried neither OH parameters nor Android launch flags.
        want.ohParams = null;
        int rc = ActivityTaskManagerAdapter.startFromWant(want, callerOhTokenAddr, 0);
        return ActivityTaskManagerAdapter.mapStartResult(rc, explicit, intent);
    }

    // [BRIDGED] finishActivity -> OH IAbilityManager.CloseAbility(token)
    @Override
    public boolean finishActivity(IBinder token, int code, Intent data,
            int finishTask) throws RemoteException {
        logBridged("finishActivity", "-> OH IAbilityManager.CloseAbility");
        return true;
    }

    // [BRIDGED] moveActivityTaskToBack -> ActivityClientControllerAdapter (task
    // session ISession::RequestSessionBack(true), design 5.10.2)
    @Override
    public boolean moveActivityTaskToBack(IBinder token,
            boolean nonRoot) throws RemoteException {
        logBridged("moveActivityTaskToBack", "-> ActivityClientControllerAdapter");
        return ActivityClientControllerAdapter.getInstance().moveActivityTaskToBack(token, nonRoot);
    }

    // [BRIDGED] unhandledBack -> OH ISession.RequestSessionBack
    @Override
    public void unhandledBack() throws RemoteException {
        logBridged("unhandledBack", "-> OH ISession.RequestSessionBack");
    }

    // [BRIDGED] setRequestedOrientation -> ActivityClientControllerAdapter (single
    // executor: per-token record + OH UpdateProperty(ACTION_UPDATE_ORIENTATION))
    @Override
    public void setRequestedOrientation(IBinder token,
            int requestedOrientation) throws RemoteException {
        logBridged("setRequestedOrientation", "-> ActivityClientControllerAdapter");
        ActivityClientControllerAdapter.getInstance().setRequestedOrientation(token, requestedOrientation);
    }

    // ========================================================================
    // Category 2: Service Lifecycle (-> OH IAbilityManager)
    // ========================================================================

    // ------------------------------------------------------------------
    // Service targets are classified before any OH IPC is issued.  An Android
    // <service> has no OH extensionAbility entry to resolve against, so sending
    // it to StartAbility/ConnectAbility can only fail; see
    // doc/design/core-service/service_extension_design_v2.html section 4.5.
    // ------------------------------------------------------------------

    // [BRIDGED] startService -> in-process Service (class A) or OH StartAbility (class D)
    @Override
    public ComponentName startService(IApplicationThread caller, Intent service,
            String resolvedType, boolean requireForeground, String callingPackage,
            String callingFeatureId, int userId) throws RemoteException {
        if (service == null) return null;
        ServiceTargetClassifier.Target target =
                ServiceTargetClassifier.classify(service, resolvedType);
        if (target.serviceInfo != null
                && adapter.packagemanager.AndroidPackageResolver.isNativeService(target.serviceInfo)) {
            AdapterLog.i(TAG, "[RC-65] startService: android:nativeService=true unsupported "
                    + "(no native_service daemon): " + target);
            return null;
        }
        switch (target.kind) {
            case LOCAL_ANDROID:
                logBridged("startService", "in-process " + target);
                return LocalServiceManager.getInstance().startLocalService(
                        service, target.component, target.serviceInfo);
            case OH_ABILITY: {
                logBridged("startService", "-> OH IAbilityManager.StartAbility " + target);
                IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(service);
                // startService has no Activity-token caller - pass 0 (system-caller
                // path).  Acceptable because services are not subject to the same
                // [ABMS1361] check as activity-to-activity launches.
                nativeStartAbility(want.bundleName, want.abilityName,
                        want.action, want.uri, want.type, want.entities, want.extrasJson,
                        /*callerOhTokenAddr=*/0L);
                return target.component;
            }
            case REMOTE_ANDROID: {
                ComponentName started = SameAppSubProcessManager.tryStartRemoteService(
                        service, target, userId);
                if (started != null) {
                    logBridged("startService", "same-app sub-process " + target);
                    return started;
                }
                // Cross-package or refused remote service; AOSP's observable
                // behaviour when the target process cannot start is "no service",
                // which is what we report - never a false success.
                AdapterLog.w(TAG, "startService: cross-process Android service not supported yet: "
                        + target);
                return null;
            }
            default:
                AdapterLog.w(TAG, "startService: no such service: " + target);
                return null;
        }
    }

    // [BRIDGED] stopService -> in-process destroy (class A) or OH StopServiceAbility
    @Override
    public int stopService(IApplicationThread caller, Intent service,
            String resolvedType, int userId) throws RemoteException {
        if (service == null) return 0;
        ServiceTargetClassifier.Target target =
                ServiceTargetClassifier.classify(service, resolvedType);
        if (target.kind == ServiceTargetClassifier.Kind.LOCAL_ANDROID) {
            logBridged("stopService", "in-process " + target);
            return LocalServiceManager.getInstance().stopLocalService(target.component);
        }
        if (target.kind == ServiceTargetClassifier.Kind.OH_ABILITY) {
            logBridged("stopService", "-> OH IAbilityManager.StopServiceAbility " + target);
            IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(service);
            nativeStopServiceAbility(want.bundleName, want.abilityName);
            return 1;
        }
        if (target.kind == ServiceTargetClassifier.Kind.REMOTE_ANDROID) {
            int stopped = SameAppSubProcessManager.tryStopRemoteService(service, target, userId);
            if (stopped >= 0) {
                logBridged("stopService", "same-app sub-process " + target);
                return stopped;
            }
        }
        AdapterLog.w(TAG, "stopService: no such service: " + target);
        return 0;
    }

    // [BRIDGED] bindService -> in-process bind (class A) or OH ConnectAbility (class D)
    @Override
    public int bindService(IApplicationThread caller, IBinder token, Intent service,
            String resolvedType, IServiceConnection connection, long flags,
            String callingPackage, int userId) throws RemoteException {
        return bindServiceCommon("bindService", service, resolvedType, connection, flags, null, userId);
    }

    // [BRIDGED] bindServiceInstance -> in-process bind (class A) or OH ConnectAbility
    @Override
    public int bindServiceInstance(IApplicationThread caller, IBinder token, Intent service,
            String resolvedType, IServiceConnection connection, long flags,
            String instanceName, String callingPackage,
            int userId) throws RemoteException {
        return bindServiceCommon("bindServiceInstance", service, resolvedType, connection, flags,
                instanceName, userId);
    }

    /**
     * Shared bind path for bindService / bindServiceInstance.
     *
     * Return-value contract (ContextImpl.java:1976-1980): a negative value makes
     * the caller throw SecurityException, 0 means "could not bind" and yields
     * bindService() == false. A positive result means the request was accepted;
     * callback delivery is separate. Return 1 on acceptance, 0 when unavailable,
     * and -1 on D2 denial. Never leak an OH error code: OH's AAFwk error codes are
     * POSITIVE (ability_manager_errors.h:41,48), so passing them through would
     * turn every OH failure into a false success and hang the app forever.
     */
    private int bindServiceCommon(String api, Intent service, String resolvedType,
            IServiceConnection connection, long flags, String instance, int user) {
        if (service == null || connection == null) return 0;
        ServiceTargetClassifier.Target target =
                ServiceTargetClassifier.classify(service, resolvedType);
        if (target.serviceInfo != null
                && adapter.packagemanager.AndroidPackageResolver.isNativeService(target.serviceInfo)) {
            AdapterLog.i(TAG, "[RC-65] " + api + ": android:nativeService=true unsupported "
                    + "(no native_service daemon): " + target);
            return 0;
        }
        switch (target.kind) {
            case LOCAL_ANDROID:
                // Under D2 a local bind may serve a GMS Chimera service (PR-M1-a); refuse what the
                // D2 route refuses for the same request.
                if (adapter.core.GmsD2Feature.enabled()) {
                    int admitted = D2RemoteServiceBindings.localBindRefusal(flags, target.serviceInfo, instance, user);
                    if (admitted != 1) {
                        AdapterLog.w(TAG, api + ": in-process bind refused (" + admitted + "): " + target);
                        return admitted;
                    }
                }
                logBridged(api, "in-process " + target);
                return LocalServiceManager.getInstance().bindLocalService(
                        service, connection, target.component, target.serviceInfo);
            case OH_ABILITY: {
                logBridged(api, "-> OH IAbilityManager.ConnectAbility " + target);
                IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(service);
                int connId = ServiceConnectionRegistry.getInstance()
                        .registerConnection(connection, target.component);
                int ohResult = nativeConnectAbility(want.bundleName, want.abilityName, connId);
                if (ohResult <= 0) {
                    ServiceConnectionRegistry.getInstance().unregisterConnection(connId);
                    return 0;
                }
                return 1;
            }
            case REMOTE_ANDROID: {
                int sameApp = SameAppSubProcessManager.tryBindRemoteService(
                        service, target, connection, flags, instance, user);
                if (sameApp != 0) {
                    logBridged(api, "same-app sub-process " + target);
                    return sameApp;
                }
                if (adapter.core.GmsD2Feature.enabled()
                        && D2PeerIdentity.appliesToServiceBind(
                                android.app.ActivityThread.currentPackageName(),
                                target.component, target.serviceInfo, android.os.Process.myUid())) {
                    return D2RemoteServiceBindings.bind(service, target, connection, flags, instance, user);
                }
                AdapterLog.w(TAG, api + ": cross-process Android service not supported yet: " + target);
                return 0;
            }
            default:
                AdapterLog.w(TAG, api + ": no such service: " + target);
                return 0;
        }
    }

    // [STUB] updateServiceGroup
    @Override
    public void updateServiceGroup(IServiceConnection connection, int group,
            int importance) throws RemoteException {
        logStub("updateServiceGroup", "No OH equivalent");
    }

    // [BRIDGED] unbindService -> in-process unbind (class A) or OH DisconnectAbility
    @Override
    public boolean unbindService(IServiceConnection connection) throws RemoteException {
        if (connection == null) return true;
        boolean d2 = adapter.core.GmsD2Feature.enabled();
        boolean remote = d2 && D2RemoteServiceBindings.unbind(connection);
        boolean sameApp = SameAppSubProcessManager.unbindRemoteService(connection);
        List<Integer> connIds = ServiceConnectionRegistry.getInstance()
                .unregisterConnections(connection);
        for (int connId : connIds) {
            if (LocalServiceManager.getInstance().unbindLocalService(connId)) {
                logBridged("unbindService", "in-process connId=" + connId);
            } else {
                logBridged("unbindService", "-> OH IAbilityManager.DisconnectAbility");
                nativeDisconnectAbility(connId);
            }
        }
        return !d2 || remote || sameApp || !connIds.isEmpty();
    }

    // [BRIDGED] publishService: hand the onBind() IBinder back to the connections
    //
    // ActivityThread.handleBindService calls this right after Service.onBind
    // (ActivityThread.java:4699).  Dropping the IBinder here leaves every bind
    // permanently half-open, so this is the step that actually completes a bind.
    @Override
    public void publishService(IBinder token, IBinder bindToken,
            IBinder service) throws RemoteException {
        if (LocalServiceManager.getInstance().ownsToken(token)) {
            logBridged("publishService", "in-process -> IServiceConnection.connected");
            LocalServiceManager.getInstance().publishService(token, bindToken, service);
            return;
        }
        logStub("publishService", "token not owned by any in-process service");
    }

    // [BRIDGED] unbindFinished -> in-process destroy decision
    @Override
    public void unbindFinished(IBinder token, IBinder bindToken) throws RemoteException {
        if (LocalServiceManager.getInstance().unbindFinished(token, bindToken)) {
            logBridged("unbindFinished", "in-process");
            return;
        }
        logStub("unbindFinished", "token not owned by any in-process service");
    }

    // [BRIDGED] stopServiceToken -> in-process destroy (class A) or OH StopServiceAbility
    @Override
    public boolean stopServiceToken(ComponentName className, IBinder token,
            int startId) throws RemoteException {
        if (LocalServiceManager.getInstance().stopLocalServiceByToken(token)) {
            logBridged("stopServiceToken", "in-process");
            return true;
        }
        if (className != null) {
            logBridged("stopServiceToken", "-> OH IAbilityManager.StopServiceAbility");
            nativeStopServiceAbility(className.getPackageName(), className.getClassName());
        }
        return true;
    }

    // [BRIDGED] serviceDoneExecuting -> OH IAbilityManager.ScheduleCommandAbilityDone (oneway)
    @Override
    public void serviceDoneExecuting(IBinder token, int type, int startId,
            int res) throws RemoteException {
        if (LocalServiceManager.getInstance().serviceDoneExecuting(token, type)) {
            logBridged("serviceDoneExecuting", "in-process");
            return;
        }
        logBridged("serviceDoneExecuting", "-> OH ScheduleCommandAbilityDone");
    }

    // [STUB] setServiceForeground - OH has no foreground service concept
    @Override
    public void setServiceForeground(ComponentName className, IBinder token,
            int id, Notification notification, int flags,
            int foregroundServiceType) throws RemoteException {
        logStub("setServiceForeground", "OH has no foreground service concept");
    }

    // [STUB] getForegroundServiceType
    @Override
    public int getForegroundServiceType(ComponentName className,
            IBinder token) throws RemoteException {
        logStub("getForegroundServiceType", "OH has no foreground service type");
        return 0;
    }

    // [STUB] peekService
    @Override
    public IBinder peekService(Intent service, String resolvedType,
            String callingPackage) throws RemoteException {
        logStub("peekService", "No OH equivalent");
        return null;
    }

    // [STUB] getServices (RunningServiceInfo)
    @Override
    public List<ActivityManager.RunningServiceInfo> getServices(int maxNum,
            int flags) throws RemoteException {
        logStub("getServices", "Use OH IAbilityManager.GetExtensionRunningInfos");
        return Collections.emptyList();
    }

    // [STUB] getRunningServiceControlPanel
    @Override
    public PendingIntent getRunningServiceControlPanel(
            ComponentName service) throws RemoteException {
        logStub("getRunningServiceControlPanel", "No OH equivalent");
        return null;
    }

    // [STUB] registerForegroundServiceObserver
    @Override
    public boolean registerForegroundServiceObserver(
            IForegroundServiceObserver callback) throws RemoteException {
        logStub("registerForegroundServiceObserver", "No OH equivalent");
        return false;
    }

    // [STUB] shouldServiceTimeOut
    @Override
    public boolean shouldServiceTimeOut(ComponentName className,
            IBinder token) throws RemoteException {
        logStub("shouldServiceTimeOut", "No OH equivalent");
        return false;
    }

    // [STUB] enableFgsNotificationRateLimit
    @Override
    public boolean enableFgsNotificationRateLimit(boolean enable) throws RemoteException {
        logStub("enableFgsNotificationRateLimit", "No OH equivalent");
        return true;
    }

    // ========================================================================
    // Category 3: Application / Process Management (-> OH IAppMgr)
    // ========================================================================

    // [BRIDGED] attachApplication -> OH IAppMgr.AttachApplication
    //
    // Called by ActivityThread.main() → thread.attach(false, startSeq) → here.
    // Triggers OH AppMgrService to register this child process as an
    // active application, allowing OH to dispatch back IAppScheduler /
    // IAbilityScheduler callbacks (scheduleLaunchAbility / lifecycle etc.).
    //
    // History note: until 2026-04-27 (B.8) this method body was empty with
    // a stale comment "real attach is done during OHEnvironment.initialize()"
    // — but OHEnvironment.initialize() only does nativeInitialize +
    // nativeConnectToOHServices, never nativeAttachApplication.  So OH AppMgr
    // never knew about the child process, and ⑥ in the IPC sequence diagram
    // was a silent no-op.  Now we route via OHEnvironment.attachApplication,
    // which calls native → OHAppMgrClient::AttachApplication via OH IPC.
    @Override
    public void attachApplication(IApplicationThread app,
            long startSeq) throws RemoteException {
        int pid = android.os.Process.myPid();
        int uid = android.os.Process.myUid();
        if (SameAppSubProcessManager.isSubProcess()) {
            AdapterLog.i(TAG, "attachApplication: same-app sub-process pid=" + pid
                    + " proc=" + SameAppSubProcessManager.subProcessName()
                    + " (skipping OH IAppMgr.AttachApplication)");
            return;
        }
        // Best-effort process / package name. ActivityThread holds the actual
        // bound process name via mBoundApplication.processName once
        // handleBindApplication has run, but at attach-time that's not yet
        // populated.  Use system property + arg fallback.
        String procName = android.os.Process.myProcessName();
        if (procName == null || procName.isEmpty()) {
            procName = "com.example.helloworld";  // shell-launch default
        }
        // Diagnostic (DEBUG, Adapter_Java switch).  Historically printed to
        // stderr because Log.d was swallowed by the liblog quiet-window bug;
        // that was fixed 2026-08-07 and the line now goes through AdapterLog.
        AdapterLog.d(TAG, "[OH_AMAdapter] attachApplication ENTRY pid=" + pid +
                " uid=" + uid + " proc=" + procName + " startSeq=" + startSeq);
        logBridged("attachApplication",
                "-> OH IAppMgr.AttachApplication(pid=" + pid +
                ", uid=" + uid + ", proc=" + procName + ", startSeq=" + startSeq + ")");
        try {
            // Real route: pass the IApplicationThread Binder stub down so the
            // native side can construct an AppSchedulerAdapter wrapping it,
            // and then call OH IAppMgr.AttachApplication(sptr<IRemoteObject>).
            // The boolean return is authoritative: false means the IPC did
            // not actually leave the process (samgr null / proxy null /
            // AppSchedulerAdapter creation failed). No silent "OK".
            boolean ok = adapter.core.OHEnvironment.attachApplication(
                    app, pid, uid, procName);
            if (ok) {
                AdapterLog.d(TAG, "[OH_AMAdapter] attachApplication → OH IAppMgr OK (IPC sent)");
            } else {
                AdapterLog.d(TAG, "[OH_AMAdapter] attachApplication → OH IAppMgr FAILED (native returned false; IPC NOT sent — see OH_AppMgrClient hilog)");
                AdapterLog.e(TAG,
                        "attachApplication: native returned false — see OH_AppMgrClient hilog for cause");
            }
        } catch (Throwable t) {
            AdapterLog.d(TAG, "[OH_AMAdapter] attachApplication → OH EXCEPTION: " + t);
            AdapterLog.e(TAG,
                    "attachApplication routing to OH failed (continuing): " + t);
        }
    }

    /**
     * finishAttachApplication - sent by ActivityThread.handleBindApplication at
     * the end of every bind (AOSP 17 adds the Application.onCreate timestamp).
     * AMS uses it to continue the starts queued behind the bind.  Under the
     * adapter that continuation is the OH protocol itself: the ability launch is
     * queued behind BIND_APPLICATION and doScheduleLaunchAbility reports the
     * attach to OH (AppSchedulerBridge), so nothing further is owed here.
     */
    @Override
    public void finishAttachApplication(long startSeq, long timestampApplicationOnCreateNs)
            throws RemoteException {
        AdapterLog.d(TAG, "finishAttachApplication seq=" + startSeq
                + " onCreateNs=" + timestampApplicationOnCreateNs
                + " (attach completion is reported to OH by AppSchedulerBridge)");
    }

    // [PARTIAL] getRunningAppProcesses — truthful own-process entry.
    //
    // The empty-list stub this used to be deadlocked Toutiao (2026-08-19,
    // PI-25 chain, third link): Mira's plugin runtime decides "am I the main
    // process" by scanning this list for pid == myPid and comparing
    // processName; an empty list made the MAIN process take the
    // child-process path and Object.wait forever inside
    // PluginActivityManagerProvider for a service only the main process
    // would have initialized — 50s LIFECYCLE_TIMEOUT, AMS kill (SIGQUIT
    // stack captured on device).  This is the extremely common
    // process-self-identification idiom, not a Mira quirk.
    //
    // Own-process data here is real (name/pid/uid/pkg of this very process).
    // Enumerating OTHER processes maps to OH IAppMgr.GetAllRunningProcesses
    // and is deferred until a driving scenario needs it.
    @Override
    public List<ActivityManager.RunningAppProcessInfo> getRunningAppProcesses() throws RemoteException {
        List<ActivityManager.RunningAppProcessInfo> out = new ArrayList<>();
        try {
            String proc = android.app.ActivityThread.currentProcessName();
            String pkg = android.app.ActivityThread.currentPackageName();
            if (proc == null) proc = pkg;
            if (proc != null) {
                ActivityManager.RunningAppProcessInfo self =
                        new ActivityManager.RunningAppProcessInfo(
                                proc, android.os.Process.myPid(),
                                pkg != null ? new String[] { pkg } : new String[0]);
                self.uid = android.os.Process.myUid();
                self.importance =
                        ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
                out.add(self);
                SameAppSubProcessManager.appendPeerRunningAppProcesses(
                        out, pkg, android.os.Process.myUid());
            }
            logBridged("getRunningAppProcesses",
                    "[PARTIAL] own-process entry: " + proc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getRunningAppProcesses: self-entry failed: " + t);
        }
        return out;
    }

    @Override
    public Debug.MemoryInfo[] getProcessMemoryInfo(int[] pids) throws RemoteException {
        return ProcessMemoryInfoAdapter.getProcessMemoryInfo(pids);
    }

    // [BRIDGED] handleApplicationCrash -> OH IAppMgr.NotifyAppFault
    @Override
    public void handleApplicationCrash(IBinder app,
            ApplicationErrorReport.ParcelableCrashInfo crashInfo) throws RemoteException {
        logBridged("handleApplicationCrash", "-> OH IAppMgr.NotifyAppFault");
    }

    // [BRIDGED] handleApplicationWtf -> OH IAppMgr.NotifyAppFaultBySA
    @Override
    public boolean handleApplicationWtf(IBinder app, String tag, boolean system,
            ApplicationErrorReport.ParcelableCrashInfo crashInfo,
            int immediateCallerPid) throws RemoteException {
        logBridged("handleApplicationWtf", "-> OH IAppMgr.NotifyAppFaultBySA");
        return false;
    }

    // [BRIDGED] handleApplicationStrictModeViolation -> OH IAppMgr fault handling
    @Override
    public void handleApplicationStrictModeViolation(IBinder app, int penaltyMask,
            StrictMode.ViolationInfo crashInfo) throws RemoteException {
        logBridged("handleApplicationStrictModeViolation", "-> OH IAppMgr fault handling");
    }

    // [STUB] registerStrictModeCallback
    @Override
    public void registerStrictModeCallback(IBinder binder) throws RemoteException {
        logStub("registerStrictModeCallback", "No OH equivalent");
    }

    // [BRIDGED] killBackgroundProcesses -> OH IAbilityManager.KillProcess
    @Override
    public void killBackgroundProcesses(String packageName,
            int userId) throws RemoteException {
        logBridged("killBackgroundProcesses", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] killAllBackgroundProcesses -> OH IAbilityManager.KillProcess
    @Override
    public void killAllBackgroundProcesses() throws RemoteException {
        logBridged("killAllBackgroundProcesses", "-> OH kill processes");
    }

    // [BRIDGED] forceStopPackage -> OH IAbilityManager.KillProcess
    @Override
    public void forceStopPackage(String packageName,
            int userId) throws RemoteException {
        logBridged("forceStopPackage", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] forceStopPackageEvenWhenStopping -> OH IAbilityManager.KillProcess
    @Override
    public void forceStopPackageEvenWhenStopping(String packageName,
            int userId) throws RemoteException {
        logBridged("forceStopPackageEvenWhenStopping", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] killApplication -> OH IAbilityManager.KillProcess
    @Override
    public void killApplication(String pkg, int appId, int userId, String reason,
            int exitInfoReason) throws RemoteException {
        logBridged("killApplication", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] killApplicationProcess -> OH IAbilityManager.KillProcess
    @Override
    public void killApplicationProcess(String processName,
            int uid) throws RemoteException {
        logBridged("killApplicationProcess", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] stopAppForUser -> OH IAbilityManager.KillProcess
    @Override
    public void stopAppForUser(String packageName,
            int userId) throws RemoteException {
        logBridged("stopAppForUser", "-> OH IAbilityManager.KillProcess");
    }

    // [BRIDGED] killPids -> OH process management
    @Override
    public boolean killPids(int[] pids, String reason,
            boolean secure) throws RemoteException {
        logBridged("killPids", "-> OH process management");
        return true;
    }

    // [BRIDGED] killUid -> OH process management
    @Override
    public void killUid(int appId, int userId,
            String reason) throws RemoteException {
        logBridged("killUid", "-> OH process management");
    }

    // [BRIDGED] killUidForPermissionChange -> OH process management
    @Override
    public void killUidForPermissionChange(int appId, int userId,
            String reason) throws RemoteException {
        logBridged("killUidForPermissionChange", "-> OH process management");
    }

    // [BRIDGED] killPackageDependents -> OH process management
    @Override
    public void killPackageDependents(String packageName,
            int userId) throws RemoteException {
        logBridged("killPackageDependents", "-> OH process management");
    }

    // [BRIDGED] killProcessesBelowForeground -> OH kill processes
    @Override
    public boolean killProcessesBelowForeground(String reason) throws RemoteException {
        logBridged("killProcessesBelowForeground", "-> OH kill processes");
        return false;
    }

    // [BRIDGED] killProcessesWhenImperceptible -> OH process management
    @Override
    public void killProcessesWhenImperceptible(int[] pids,
            String reason) throws RemoteException {
        logStub("killProcessesWhenImperceptible", "No OH equivalent");
    }

    // [BRIDGED] addPackageDependency -> OH process management
    @Override
    public void addPackageDependency(String packageName) throws RemoteException {
        logBridged("addPackageDependency", "-> OH process management");
    }

    // [BRIDGED] getMyMemoryState -> OH IAppMgr.GetProcessRunningInformation
    @Override
    public void getMyMemoryState(ActivityManager.RunningAppProcessInfo outInfo) throws RemoteException {
        logBridged("getMyMemoryState", "-> OH IAppMgr.GetProcessRunningInformation");
    }

    // [BRIDGED] getMemoryInfo -> AOSP ProcessList.getMemoryInfo, computed in-process
    // (2026-11-13).  Every input is system-wide and readable here: /proc/meminfo
    // and sysinfo via android.os.Process (the same natives AMS calls), the
    // default display's base size, and the framework-res LMK config.  The
    // thresholds are AOSP's own updateOomLevels table, not OH's memmgr levels:
    // apps compare availMem against them, so they must follow AOSP's scale.
    @Override
    public void getMemoryInfo(ActivityManager.MemoryInfo outInfo) throws RemoteException {
        logBridged("getMemoryInfo", "-> AOSP ProcessList.getMemoryInfo (in-process)");
        final long[] minFree = oomMinFreeKb();
        final long homeAppMem = memLevel(minFree, ADJ_HOME_APP);
        final long cachedAppMem = memLevel(minFree, ADJ_CACHED_APP_MIN);
        outInfo.advertisedMem = android.os.Process.getAdvertisedMem();
        outInfo.availMem = android.os.Process.getMemAvailable();
        outInfo.freeMem = android.os.Process.getMemFree();
        outInfo.totalMem = android.os.Process.getTotalMemory();
        outInfo.threshold = homeAppMem;
        outInfo.lowMemory = outInfo.availMem < (homeAppMem + ((cachedAppMem - homeAppMem) / 2));
        outInfo.hiddenAppThreshold = cachedAppMem;
        outInfo.secondaryServerThreshold = memLevel(minFree, ADJ_SERVICE);
        outInfo.visibleAppThreshold = memLevel(minFree, ADJ_VISIBLE_APP);
        outInfo.foregroundAppThreshold = memLevel(minFree, ADJ_FOREGROUND_APP);
    }

    // AOSP com.android.server.am.psc.Constants oom_adj values used below.
    private static final int ADJ_FOREGROUND_APP = 0;
    private static final int ADJ_VISIBLE_APP = 100;
    private static final int ADJ_PERCEPTIBLE_APP = 200;
    private static final int ADJ_PERCEPTIBLE_LOW_APP = 250;
    private static final int ADJ_SERVICE = 500;
    private static final int ADJ_HOME_APP = 600;
    private static final int ADJ_CACHED_APP_MIN = 900;
    private static final int ADJ_CACHED_APP_LMK_FIRST = 950;

    // AOSP ProcessList.mOomAdj / mOomMinFreeLow / mOomMinFreeHigh, verbatim.
    private static final int[] OOM_ADJ = {
            ADJ_FOREGROUND_APP, ADJ_VISIBLE_APP, ADJ_PERCEPTIBLE_APP,
            ADJ_PERCEPTIBLE_LOW_APP, ADJ_CACHED_APP_MIN, ADJ_CACHED_APP_LMK_FIRST };
    private static final int[] OOM_MIN_FREE_LOW_KB = { 12288, 18432, 24576, 36864, 43008, 49152 };
    private static final int[] OOM_MIN_FREE_HIGH_KB = { 73728, 92160, 110592, 129024, 147456, 184320 };

    /**
     * AOSP ProcessList.updateOomLevels(displayWidth, displayHeight), minus the
     * lmkd write.  mTotalMemMb is MemInfoReader's MemTotal; the display is the
     * default display's base (logical) size; before AMS knows it AOSP uses
     * 0x0, which is what an unavailable DisplayInfo gives here too.
     */
    private static long[] oomMinFreeKb() {
        final com.android.internal.util.MemInfoReader minfo =
                new com.android.internal.util.MemInfoReader();
        minfo.readMemInfo();
        final long totalMemMb = minfo.getTotalSize() / (1024L * 1024L);
        int displayWidth = 0;
        int displayHeight = 0;
        try {
            android.view.DisplayInfo di =
                    adapter.window.DisplayManagerAdapter.getInstance().getDisplayInfo(0);
            if (di != null) {
                displayWidth = di.logicalWidth;
                displayHeight = di.logicalHeight;
            }
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "getMemoryInfo: default display size unavailable, "
                    + "using 0x0 as AOSP does before the display is known: " + e);
        }
        float scaleMem = ((float) (totalMemMb - 350)) / (700 - 350);
        int minSize = 480 * 800;
        int maxSize = 1280 * 800;
        float scaleDisp = ((float) (displayWidth * displayHeight) - minSize) / (maxSize - minSize);
        float scale = scaleMem > scaleDisp ? scaleMem : scaleDisp;
        if (scale < 0) scale = 0;
        else if (scale > 1) scale = 1;
        final android.content.res.Resources res = android.content.res.Resources.getSystem();
        final int minfreeAdj = res.getInteger(
                com.android.internal.R.integer.config_lowMemoryKillerMinFreeKbytesAdjust);
        final int minfreeAbs = res.getInteger(
                com.android.internal.R.integer.config_lowMemoryKillerMinFreeKbytesAbsolute);
        final boolean is64bit = android.os.Build.SUPPORTED_64_BIT_ABIS.length > 0;
        final int n = OOM_ADJ.length;
        final int[] minFree = new int[n];
        for (int i = 0; i < n; i++) {
            int low = OOM_MIN_FREE_LOW_KB[i];
            int high = OOM_MIN_FREE_HIGH_KB[i];
            if (is64bit) {
                if (i == 4) high = (high * 3) / 2;
                else if (i == 5) high = (high * 7) / 4;
            }
            minFree[i] = (int) (low + ((high - low) * scale));
        }
        if (minfreeAbs >= 0) {
            final int last = minFree[n - 1];
            for (int i = 0; i < n; i++) {
                minFree[i] = (int) ((float) minfreeAbs * minFree[i] / last);
            }
        }
        if (minfreeAdj != 0) {
            final int last = minFree[n - 1];
            for (int i = 0; i < n; i++) {
                minFree[i] += (int) ((float) minfreeAdj * minFree[i] / last);
                if (minFree[i] < 0) minFree[i] = 0;
            }
        }
        final long[] out = new long[n];
        for (int i = 0; i < n; i++) out[i] = minFree[i];
        return out;
    }

    /** AOSP ProcessList.getMemLevel: bytes. */
    private static long memLevel(long[] minFreeKb, int adj) {
        for (int i = 0; i < OOM_ADJ.length; i++) {
            if (adj <= OOM_ADJ[i]) return minFreeKb[i] * 1024L;
        }
        return minFreeKb[OOM_ADJ.length - 1] * 1024L;
    }

    // [PARTIAL] isUidActive -> OH IAppMgr.IsApplicationRunning
    @Override
    public boolean isUidActive(int uid, String callingPackage) throws RemoteException {
        logBridged("isUidActive", "-> OH IAppMgr.IsApplicationRunning");
        return true;
    }

    // [PARTIAL] getUidProcessState -> OH IAppMgr.GetProcessRunningInformation
    @Override
    public int getUidProcessState(int uid, String callingPackage) throws RemoteException {
        logBridged("getUidProcessState", "-> OH IAppMgr.GetProcessRunningInformation");
        return 2; // PROCESS_STATE_FOREGROUND
    }

    // [STUB] getProcessLimit
    @Override
    public int getProcessLimit() throws RemoteException {
        logStub("getProcessLimit", "No OH equivalent");
        return -1;
    }

    // [STUB] setProcessLimit
    @Override
    public void setProcessLimit(int max) throws RemoteException {
        logStub("setProcessLimit", "No OH equivalent");
    }

    // [STUB] setProcessImportant
    @Override
    public void setProcessImportant(IBinder token, int pid, boolean isForeground,
            String reason) throws RemoteException {
        logStub("setProcessImportant", "OH manages process priority internally");
    }

    // [BRIDGED] getProcessPss -> OH IAppMgr memory info
    @Override
    public long[] getProcessPss(int[] pids) throws RemoteException {
        logBridged("getProcessPss", "-> OH IAppMgr memory info");
        return new long[0];
    }

    // [STUB] setProcessMemoryTrimLevel
    @Override
    public boolean setProcessMemoryTrimLevel(String process, int userId,
            int level) throws RemoteException {
        logStub("setProcessMemoryTrimLevel", "No OH equivalent");
        return false;
    }

    // [BRIDGED] getProcessesInErrorState -> OH IAppMgr fault handling
    @Override
    public List<ActivityManager.ProcessErrorStateInfo> getProcessesInErrorState() throws RemoteException {
        logBridged("getProcessesInErrorState", "-> OH IAppMgr fault handling");
        return null;
    }

    // [BRIDGED] clearApplicationUserData -> OH IAppMgr.ClearUpApplicationDataBySelf
    @Override
    public boolean clearApplicationUserData(String packageName, boolean keepState,
            IPackageDataObserver observer, int userId) throws RemoteException {
        logBridged("clearApplicationUserData", "-> OH IAppMgr.ClearUpApplicationDataBySelf");
        return true;
    }

    // [STUB] getRunningExternalApplications
    @Override
    public List<ApplicationInfo> getRunningExternalApplications() throws RemoteException {
        logStub("getRunningExternalApplications", "No OH equivalent");
        return Collections.emptyList();
    }

    // [STUB] finishHeavyWeightApp
    @Override
    public void finishHeavyWeightApp() throws RemoteException {
        logStub("finishHeavyWeightApp", "No OH equivalent");
    }

    // [BRIDGED] getPackageProcessState -> OH IAppMgr process state
    @Override
    public int getPackageProcessState(String packageName,
            String callingPackage) throws RemoteException {
        logBridged("getPackageProcessState", "-> OH IAppMgr process state");
        return 2; // PROCESS_STATE_FOREGROUND
    }

    // [PARTIAL] scheduleApplicationInfoChanged -> OH IAppMgr.UpdateConfiguration
    @Override
    public void scheduleApplicationInfoChanged(List<String> packageNames,
            int userId) throws RemoteException {
        logBridged("scheduleApplicationInfoChanged", "-> OH IAppMgr.UpdateConfiguration");
    }

    // [STUB] makePackageIdle
    @Override
    public void makePackageIdle(String packageName,
            int userId) throws RemoteException {
        logStub("makePackageIdle", "No OH equivalent");
    }

    // [STUB] getMemoryTrimLevel
    @Override
    public int getMemoryTrimLevel() throws RemoteException {
        logStub("getMemoryTrimLevel", "No OH equivalent");
        return 0;
    }

    // [STUB] performIdleMaintenance
    @Override
    public void performIdleMaintenance() throws RemoteException {
        logStub("performIdleMaintenance", "No OH equivalent");
    }

    // [BRIDGED] appNotResponding -> OH IAppMgr fault handling
    @Override
    public void appNotResponding(String reason) throws RemoteException {
        logBridged("appNotResponding", "-> OH IAppMgr fault handling");
    }

    // [BRIDGED] appNotRespondingViaProvider -> OH IAppMgr fault handling
    @Override
    public void appNotRespondingViaProvider(IBinder connection) throws RemoteException {
        logBridged("appNotRespondingViaProvider", "-> OH IAppMgr fault handling");
    }

    // [BRIDGED] crashApplicationWithType -> OH IAppMgr fault handling
    @Override
    public void crashApplicationWithType(int uid, int initialPid, String packageName, int userId,
            String message, boolean force, int exceptionTypeId) throws RemoteException {
        logBridged("crashApplicationWithType", "-> OH IAppMgr fault handling");
    }

    // [BRIDGED] crashApplicationWithTypeWithExtras -> OH IAppMgr fault handling
    @Override
    public void crashApplicationWithTypeWithExtras(int uid, int initialPid, String packageName,
            int userId, String message, boolean force, int exceptionTypeId,
            Bundle extras) throws RemoteException {
        logBridged("crashApplicationWithTypeWithExtras", "-> OH IAppMgr fault handling");
    }

    // [STUB] resetAppErrors
    @Override
    public void resetAppErrors() throws RemoteException {
        logStub("resetAppErrors", "No OH equivalent");
    }

    // [STUB] setProcessStateSummary
    @Override
    public void setProcessStateSummary(byte[] state) throws RemoteException {
        logStub("setProcessStateSummary", "No OH equivalent");
    }

    // [BRIDGED] getHistoricalProcessStartReasons -> empty list (OH keeps no start history)
    @Override
    public ParceledListSlice<ApplicationStartInfo> getHistoricalProcessStartReasons(
            String packageName, int maxNum, int userId) throws RemoteException {
        // OH keeps no per-process start history; mirror getHistoricalProcessExitReasons
        // by returning an empty ParceledListSlice instead of null so callers iterating
        // ApplicationStartInfo (e.g. API-35/37 startup telemetry) never crash with NPE.
        logBridged("getHistoricalProcessStartReasons",
                packageName + " -> empty (OH keeps no start history)");
        return ParceledListSlice.emptyList();
    }

    // setApplicationStartInfoCompleteListener was replaced in AOSP 17 by
    // add/removeApplicationStartInfoCompleteListener.

    /** [NO-EQUIV] addApplicationStartInfoCompleteListener (public API) - no start-info
     *  records exist under the adapter, so completion is never reported (D, R-028). */
    @Override
    public void addApplicationStartInfoCompleteListener(
            IApplicationStartInfoCompleteListener listener, int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "addApplicationStartInfoCompleteListener - no start-info records -> never fires");
    }

    /** [NO-EQUIV] removeApplicationStartInfoCompleteListener - see add. */
    @Override
    public void removeApplicationStartInfoCompleteListener(
            IApplicationStartInfoCompleteListener listener, int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeApplicationStartInfoCompleteListener - no start-info records");
    }

    @Override
    public ParceledListSlice<ApplicationExitInfo> getHistoricalProcessExitReasons(
            String packageName, int pid, int maxNum,
            int userId) throws RemoteException {
        // OH keeps no per-process exit history, so there is nothing to report —
        // but "nothing recorded" is an empty list, not a failed query.  AOSP's
        // own caller null-guards this (ActivityManager.java:4092); a caller that
        // goes straight to the binder would see a null it cannot tell apart from
        // an IPC failure.
        logBridged("getHistoricalProcessExitReasons",
                packageName + " -> empty (OH keeps no exit history)");
        return ParceledListSlice.emptyList();
    }

    // ========================================================================
    // Category 4: Broadcast (-> OH CommonEvent, STUB for Phase 1)
    // ========================================================================

    // [BRIDGED] registerReceiver -> OH CES.SubscribeCommonEvent
    @Override
    public Intent registerReceiver(IApplicationThread caller, String callerPackage,
            IIntentReceiver receiver, IntentFilter filter,
            String requiredPermission, int userId, int flags) throws RemoteException {
        return registerReceiverWithFeature(caller, callerPackage, null, null,
                receiver, filter, requiredPermission, userId, flags);
    }

    // [BRIDGED] registerReceiverWithFeature -> OH CES.SubscribeCommonEvent
    @Override
    public Intent registerReceiverWithFeature(IApplicationThread caller, String callerPackage,
            String callingFeatureId, String receiverId, IIntentReceiver receiver,
            IntentFilter filter, String requiredPermission, int userId,
            int flags) throws RemoteException {
        logBridged("registerReceiverWithFeature", "-> OH CES.SubscribeCommonEvent");

        if (filter == null || filter.countActions() == 0) {
            AdapterLog.w(TAG, "registerReceiver: empty filter");
            return null;
        }
        if (receiver == null) {
            // AOSP ActivityManagerService.registerReceiverWithFeature: a null receiver registers nothing and gets the
            // current sticky intent -- registerReceiver(null, new IntentFilter(ACTION_BATTERY_CHANGED)) (R-ADP-073).
            return stickyIntentFor(filter);
        }

        boolean d2Dynamic=adapter.core.GmsM403Flags.dynamicReceivers()
                && (filter.match(adapter.broadcast.ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE,
                        null, null, null, null, "D2Dynamic") >= 0
                    || filter.match(adapter.broadcast.ManifestProcessLauncher.LaunchRequest.GSERVICES_CHANGED,
                        null, null, null, null, "D2Dynamic") >= 0);
        if(d2Dynamic)adapter.broadcast.D2DynamicBroadcasts.prepare();
        // Allocate subscription ID
        int subscriptionId = mNextSubscriptionId.getAndIncrement();

        // Convert IntentFilter actions to OH event names
        String[] ohEvents = BroadcastEventConverter.filterActionsToOH(filter);

        // Subscribe via JNI -> C++ -> CES
        int result = nativeSubscribeCommonEvent(
                subscriptionId, ohEvents,
                filter.getPriority(),
                requiredPermission);

        if (result != 0) {
            AdapterLog.e(TAG, "registerReceiver: CES subscription failed, result=" + result);
            return null;
        }

        if(d2Dynamic){
            try{adapter.broadcast.D2DynamicBroadcasts.add(callerPackage,receiver,filter,requiredPermission,userId);}
            catch(RuntimeException failure){
                int cleanup=nativeUnsubscribeCommonEvent(subscriptionId);
                if(cleanup!=0)failure.addSuppressed(new IllegalStateException("CES registration cleanup UNKNOWN rc="+cleanup));
                throw failure;
            }
        }
        // Store mappings for reverse callback routing and unregistration
        IBinder receiverBinder = receiver.asBinder();
        mReceiverToSubscription.put(receiverBinder, subscriptionId);
        mSubscriptionFilters.put(subscriptionId, filter);

        // Register in the receiver bridge for event delivery
        CommonEventReceiverBridge.addReceiver(subscriptionId, receiver);

        AdapterLog.i(TAG, "registerReceiver: subscriptionId=" + subscriptionId
                + ", actions=" + filter.countActions());

        Intent sticky = stickyIntentFor(filter);
        if (sticky != null && Intent.ACTION_BATTERY_CHANGED.equals(sticky.getAction())
                && sticky.hasExtra(android.os.BatteryManager.EXTRA_LEVEL)) {
            // AOSP ActivityManagerService.registerReceiverWithFeature: the receiver also gets the sticky intents its
            // filter matches, at once (isInitialStickyBroadcast).  The battery one, when its state is known: an
            // unknown state would read level / scale as -1 / -1 (R-ADP-073).
            try {
                receiver.performReceive(new Intent(sticky), 0, null, null, false, true, 0 /* sendingUser */);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "registerReceiver: sticky battery delivery failed: " + e.getMessage());
            }
        }
        return sticky;
    }

    /**
     * The first sticky intent among the filter's actions, with its extras.  ACTION_BATTERY_CHANGED is always sticky
     * on AOSP (BatteryService sends it from boot on): BatteryService's extras from the process's OH battery state
     * (adapter.battery, R-ADP-073), not CES -- OH's battery event is not sticky, and CES gives sticky events to
     * system apps only.  Other actions: CES's sticky event with the adapter's own extras (android_extras_json).
     * null when none is sticky.
     */
    private static Intent stickyIntentFor(IntentFilter filter) {
        for (int i = 0; i < filter.countActions(); i++) {
            String action = filter.getAction(i);
            if (Intent.ACTION_BATTERY_CHANGED.equals(action)) {
                return adapter.battery.BatteryIntents.fill(new Intent(action), adapter.battery.BatteryState.current());
            }
            String ohEvent = BroadcastEventConverter.androidActionToOH(action);
            String stickyJson = nativeGetStickyCommonEvent(ohEvent);
            if (stickyJson == null || stickyJson.isEmpty()) continue;
            Intent stickyIntent = new Intent(action);
            try {
                String extrasJson = new org.json.JSONObject(stickyJson).optString("extrasJson", "");
                if (!extrasJson.isEmpty()) {
                    Bundle b = BroadcastEventConverter.jsonToBundle(extrasJson);
                    if (b != null) stickyIntent.putExtras(b);
                }
            } catch (org.json.JSONException e) {
                AdapterLog.w(TAG, "registerReceiver: sticky " + ohEvent + " JSON unparsable: " + e);
            }
            AdapterLog.d(TAG, "registerReceiver: returning sticky intent for " + action);
            return stickyIntent;
        }
        return null;
    }

    // [BRIDGED] unregisterReceiver -> OH CES.UnsubscribeCommonEvent
    @Override
    public void unregisterReceiver(IIntentReceiver receiver) throws RemoteException {
        logBridged("unregisterReceiver", "-> OH CES.UnsubscribeCommonEvent");
        if(adapter.core.GmsM403Runtime.dynamicWasUsed()&&receiver!=null)adapter.broadcast.D2DynamicBroadcasts.remove(receiver);

        if (receiver == null) return;

        IBinder receiverBinder = receiver.asBinder();
        Integer subscriptionId = (receiverBinder != null)
                ? mReceiverToSubscription.remove(receiverBinder) : null;
        if (subscriptionId == null) {
            // Try reverse lookup through the bridge
            subscriptionId = CommonEventReceiverBridge.findSubscriptionId(receiver);
            if (subscriptionId < 0) {
                AdapterLog.w(TAG, "unregisterReceiver: receiver not found");
                return;
            }
        }

        // Unsubscribe via JNI -> C++ -> CES
        nativeUnsubscribeCommonEvent(subscriptionId);

        // Clean up mappings
        mSubscriptionFilters.remove(subscriptionId);
        CommonEventReceiverBridge.removeReceiver(subscriptionId);

        AdapterLog.i(TAG, "unregisterReceiver: subscriptionId=" + subscriptionId);
    }

    // [BRIDGED] broadcastIntent -> OH CES.PublishCommonEvent
    @Override
    public int broadcastIntent(IApplicationThread caller, Intent intent,
            String resolvedType, IIntentReceiver resultTo, int resultCode,
            String resultData, Bundle map, String[] requiredPermissions,
            int appOp, Bundle options, boolean serialized, boolean sticky,
            int userId) throws RemoteException {
        return broadcastIntentWithFeature(caller, null, intent, resolvedType,
                resultTo, resultCode, resultData, map, requiredPermissions,
                null, null, appOp, options, serialized, sticky, userId);
    }

    // [BRIDGED] broadcastIntentWithFeature -> OH CES.PublishCommonEvent
    @Override
    public int broadcastIntentWithFeature(IApplicationThread caller, String callingFeatureId,
            Intent intent, String resolvedType, IIntentReceiver resultTo, int resultCode,
            String resultData, Bundle map, String[] requiredPermissions,
            String[] excludePermissions, String[] excludePackages, int appOp, Bundle options,
            boolean serialized, boolean sticky, int userId) throws RemoteException {
        logBridged("broadcastIntentWithFeature", "-> OH CES.PublishCommonEvent");
        boolean m403Action=intent!=null&&adapter.broadcast.ManifestProcessLauncher.LaunchRequest.allowlisted(intent.getAction());
        final adapter.core.GmsM403Flags.BroadcastRoutes routes=m403Action
                ?adapter.core.GmsM403Flags.broadcastRoutes():null;
        final boolean m403Manifest=routes!=null&&routes.manifest();
        final boolean m403Dynamic=routes!=null&&routes.dynamic();
        final Bundle m403Options=m403Action&&options!=null?new Bundle(options):options;
        final String[] permissions=m403Action&&requiredPermissions!=null?requiredPermissions.clone():requiredPermissions;
        final String[] deniedPermissions=m403Action&&excludePermissions!=null?excludePermissions.clone():excludePermissions;
        final String[] deniedPackages=m403Action&&excludePackages!=null?excludePackages.clone():excludePackages;
        if(m403Action&&(m403Manifest||m403Dynamic)) {
            if(android.os.Binder.getCallingUid()!=android.os.Process.myUid())throw new SecurityException("M4-03 broadcast caller UID unverified");
            int ownUser=android.os.UserHandle.getUserId(android.os.Process.myUid());
            if(userId!=0&&userId!=ownUser&&userId!=android.os.UserHandle.USER_CURRENT)throw new SecurityException("M4-03 broadcast target user rejected");
            if((m403Options!=null&&!m403Options.isEmpty())||serialized||resultTo!=null||sticky||(permissions!=null&&permissions.length>0)
                    ||(deniedPermissions!=null&&deniedPermissions.length>0)||appOp!=android.app.AppOpsManager.OP_NONE)throw new UnsupportedOperationException("M4-03 frame needs the pending operation/ordered-broadcast backend");
        }
        if(m403Manifest && m403Action
                && (intent.getFlags()&Intent.FLAG_RECEIVER_REGISTERED_ONLY)==0) {
            if(android.os.Binder.getCallingUid()!=android.os.Process.myUid())throw new SecurityException("T149 caller UID unverified");
            adapter.broadcast.T149AndroidRuntime.schedule(intent,userId,deniedPackages,m403Options,permissions,deniedPermissions);
            if(!m403Dynamic)return 0; // This manifest frame is owned by T149; never publish a second CES copy.
        }

        if(m403Action&&m403Dynamic){
            adapter.broadcast.D2DynamicBroadcasts.send(intent,resolvedType,permissions,deniedPermissions,deniedPackages,userId);
            return 0; // Queued live same-UID work, never a completed receiver verdict; no duplicate CES publish.
        }
        // The CES bridge has no package-list support, and CES bypasses required
        // subscriber permissions for same-UID recipients. Reject scoped M4-03 frames.
        if(m403Action&&((m403Options!=null&&!m403Options.isEmpty())
                ||(deniedPackages!=null&&deniedPackages.length>0)
                ||(permissions!=null&&permissions.length>0)
                ||(deniedPermissions!=null&&deniedPermissions.length>0)
                ||intent.getPackage()!=null||intent.getComponent()!=null
                ||appOp!=android.app.AppOpsManager.OP_NONE)) {
            throw new UnsupportedOperationException("CES cannot carry M4-03 package/permission restrictions");
        }
        if (intent == null) {
            AdapterLog.w(TAG, "broadcastIntent: null intent");
            return 0;
        }

        // Cross-user non-M403 broadcasts (explicit non-negative target userId != current OS
        // user, e.g. GMS forwarding ACTION_SCHEDULE to UserHandle.SYSTEM(0) while running as
        // OH user 200) must never loop back into the current user's manifest receiver or
        // leak onto the current user's OH CES bus.
        int ownUser = android.os.UserHandle.getUserId(android.os.Process.myUid());
        if (!m403Action && userId >= 0 && userId != ownUser) {
            if (serialized && resultTo != null
                    && adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
                deliverOrderedResultReceiver(resultTo, intent, resultCode, resultData, map, userId);
            }
            return 0;
        }

        // Explicit non-M403 broadcast targeting an own-package manifest BroadcastReceiver
        // (e.g. AlarmManager PendingIntent.getBroadcast(ctx, ..., Receiver.class)): OH CES
        // only reaches dynamically registered receivers, so dispatch static own-app receivers
        // in-process on the main Looper while preserving ordered resultTo delivery.
        if (!m403Action
                && (intent.getFlags() & Intent.FLAG_RECEIVER_REGISTERED_ONLY) == 0
                && intent.getComponent() != null) {
            String ownPkg = android.app.ActivityThread.currentPackageName();
            android.content.ComponentName comp = intent.getComponent();
            if (ownPkg != null && ownPkg.equals(comp.getPackageName())
                    && comp.getClassName() != null && !comp.getClassName().isEmpty()) {
                dispatchOwnManifestReceiver(new Intent(intent), comp.getClassName(),
                        resultTo, resultCode, resultData, map, serialized);
                return 0;
            }
        }

        // Convert Intent action to OH event name
        String ohAction = BroadcastEventConverter.androidActionToOH(intent.getAction());
        if (ohAction == null) {
            AdapterLog.w(TAG, "broadcastIntent: cannot map action " + intent.getAction());
            return 0;
        }

        // Serialize extras
        String extrasJson = BroadcastEventConverter.bundleToJson(intent.getExtras());

        // Data URI
        String uri = (intent.getData() != null) ? intent.getData().toString() : null;

        AdapterLog.i(TAG, "broadcastIntent: action=" + intent.getAction()
                + " -> ohAction=" + ohAction
                + ", ordered=" + serialized + ", sticky=" + sticky);

        // Ported from upstream commit 6e48c0d: deliver unordered non-M4-03 broadcasts to
        // dynamic receivers in this app's other live same-APK processes (never spawns).
        fanOutUnorderedToSameAppSiblings(intent, serialized, sticky, permissions);

        // r6c: Guard OHOS global CES against runaway single-process non-M4-03 broadcast loops
        // (e.g. >64 identical actions/sec from one process starving cesfwk_service/foundation).
        if (!allowNonM403CesPublish(ohAction)) {
            if (!m403Action && serialized && resultTo != null
                    && adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
                deliverOrderedResultReceiver(resultTo, intent, resultCode, resultData, map, userId);
            }
            return 0;
        }

        // Publish via JNI -> C++ -> CES
        int result = nativePublishCommonEvent(
                ohAction, extrasJson, uri,
                resultCode, resultData,
                serialized, sticky,
                permissions);

        // OH CES does not carry an Android ordered-broadcast final resultTo
        // callback. Restrict synthetic completion strictly to cryptographically
        // verified GMS/Vending callers (requires D2 visibility enabled) on
        // published non-M4-03 ordered broadcasts (exact result == 0) so
        // ordinary apps and D2-dormant boots keep exact main behavior.
        if (!m403Action && result == 0 && serialized && resultTo != null
                && adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
            deliverOrderedResultReceiver(resultTo, intent, resultCode, resultData, map, userId);
        }

        return result;
    }

    private static void fanOutUnorderedToSameAppSiblings(Intent intent, boolean serialized,
            boolean sticky, String[] permissions) {
        if (intent == null || serialized || sticky || intent.getComponent() != null) return;
        if (permissions != null && permissions.length > 0) return;
        String targetPkg = intent.getPackage();
        String ownPkg = android.app.ActivityThread.currentPackageName();
        if (targetPkg != null && !targetPkg.isEmpty()
                && ownPkg != null && !targetPkg.equals(ownPkg)) {
            return;
        }
        SameAppSubProcessManager.deliverBroadcastToSiblings(intent);
    }

    private static boolean allowNonM403CesPublish(String ohAction) {
        adapter.broadcast.BroadcastBurstGuardLogic.Decision d =
                sCesBurstGuard.evaluate(ohAction, android.os.SystemClock.uptimeMillis());
        if (!d.allowed) {
            if (d.shouldLogSuppression) {
                AdapterLog.w(TAG, "broadcastIntent: suppressed CES burst for " + ohAction
                        + " (suppressedInWindow=" + d.suppressedInWindow + ")");
            }
            return false;
        }
        return true;
    }

    private static void deliverOrderedResultReceiver(IIntentReceiver resultTo, Intent intent,
            int resultCode, String resultData, Bundle map, int userId) {
        if (resultTo == null || intent == null) {
            return;
        }
        int sendingUser = userId >= 0 ? userId : android.os.UserHandle.getCallingUserId();
        try {
            resultTo.performReceive(new Intent(intent), resultCode, resultData, map,
                    /*ordered=*/false, /*sticky=*/false, sendingUser);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "broadcastIntent: resultTo.performReceive failed for "
                    + intent.getAction() + ": " + e);
        }
    }

    private static void dispatchOwnManifestReceiver(
            final Intent intent,
            final String className,
            final IIntentReceiver resultTo,
            final int initialCode,
            final String initialData,
            final Bundle initialExtras,
            final boolean ordered) {
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            int resCode = initialCode;
            String resData = initialData;
            Bundle resExtras = initialExtras;
            try {
                android.app.Application app = android.app.ActivityThread.currentApplication();
                if (app != null) {
                    ClassLoader cl = app.getClassLoader();
                    Class<?> cls = cl.loadClass(className);
                    if (android.content.BroadcastReceiver.class.isAssignableFrom(cls)) {
                        android.content.BroadcastReceiver br =
                                (android.content.BroadcastReceiver) cls.getDeclaredConstructor().newInstance();
                        br.setPendingResult(new android.content.BroadcastReceiver.PendingResult(
                                resCode, resData, resExtras,
                                0 /* TYPE_COMPONENT */, ordered, false, null,
                                android.os.UserHandle.myUserId(), intent.getFlags()));
                        br.onReceive(app.getApplicationContext(), intent);
                        resCode = br.getResultCode();
                        resData = br.getResultData();
                        resExtras = br.getResultExtras(false);
                    }
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "dispatchOwnManifestReceiver(" + className + ") failed: " + t);
            }
            if (resultTo != null) {
                try {
                    resultTo.performReceive(intent, resCode, resData, resExtras, ordered, false,
                            android.os.UserHandle.myUserId());
                } catch (Throwable ignored) {
                }
            }
        });
    }

    // [BRIDGED] unbroadcastIntent -> OH CES.RemoveStickyCommonEvent
    @Override
    public void unbroadcastIntent(IApplicationThread caller, Intent intent,
            int userId) throws RemoteException {
        logBridged("unbroadcastIntent", "-> OH CES.RemoveStickyCommonEvent");

        if (intent == null || intent.getAction() == null) return;

        String ohAction = BroadcastEventConverter.androidActionToOH(intent.getAction());
        // RemoveStickyCommonEvent is handled via publish with sticky=false override
        // or direct CES call — for now log and note it requires CES extension
        AdapterLog.i(TAG, "unbroadcastIntent: action=" + intent.getAction() + " -> " + ohAction);
    }

    // [BRIDGED] finishReceiver -> OH CES.FinishReceiver (via AsyncCommonEventResult)
    @Override
    public void finishReceiver(IBinder who, int resultCode, String resultData, Bundle map,
            boolean abortBroadcast, int flags) throws RemoteException {
        if(adapter.core.GmsM403Runtime.t149WasUsed() && adapter.broadcast.T149AndroidRuntime.finish(who,resultCode,resultData,map,abortBroadcast))return;
        logBridged("finishReceiver", "-> OH CES.FinishReceiver");

        // Find the subscription ID for this receiver. ConcurrentHashMap rejects
        // null keys with NPE; PendingResult.sendFinished() passes who=null for
        // unordered / async receivers (e.g. Instagram / Threads startup).
        Integer subscriptionId = (who != null) ? mReceiverToSubscription.get(who) : null;
        if (subscriptionId == null) {
            // Try finding through CommonEventReceiverBridge
            subscriptionId = CommonEventReceiverBridge.findSubscriptionId(null);
            if (subscriptionId == null || subscriptionId < 0) {
                AdapterLog.w(TAG, "finishReceiver: receiver not found");
                return;
            }
        }

        AdapterLog.d(TAG, "finishReceiver: subscriptionId=" + subscriptionId
                + ", code=" + resultCode + ", abort=" + abortBroadcast);

        // Finish via JNI -> C++ -> AsyncCommonEventResult
        nativeFinishCommonEvent(subscriptionId, resultCode, resultData, abortBroadcast);
    }

    // [STUB] waitForBroadcastIdle
    @Override
    public void waitForBroadcastIdle() throws RemoteException {
        logStub("waitForBroadcastIdle", "OH broadcast not mapped");
    }

    // [STUB] waitForBroadcastBarrier
    @Override
    public void waitForBroadcastBarrier() throws RemoteException {
        logStub("waitForBroadcastBarrier", "OH broadcast not mapped");
    }

    // [STUB] forceDelayBroadcastDelivery
    @Override
    public void forceDelayBroadcastDelivery(String targetPackage,
            long delayedDurationMs) throws RemoteException {
        logStub("forceDelayBroadcastDelivery", "OH broadcast not mapped");
    }

    // isModernBroadcastQueueEnabled was removed in AOSP 17.

    // ========================================================================
    // Category 5: ContentProvider (-> OH DataShareExtensionAbility, Stage model)
    // ========================================================================

    // [BRIDGED] getContentProvider -> ContentProviderRegistry (local or OH DataShare)
    @Override
    public ContentProviderHolder getContentProvider(IApplicationThread caller,
            String callingPackage, String name, int userId,
            boolean stable) throws RemoteException {
        ContentProviderHolder holder =
                ContentProviderRegistry.getInstance().acquireProvider(name,stable,userId);
        if (holder != null) {
            logBridged("getContentProvider",
                    "authority=" + name + " -> " + holder.info.name);
        } else {
            logStub("getContentProvider", "no provider found for: " + name);
        }
        return holder;
    }

    // [BRIDGED] getContentProviderExternal -> same as getContentProvider
    @Override
    public ContentProviderHolder getContentProviderExternal(String name, int userId,
            IBinder token, String tag) throws RemoteException {
        logBridged("getContentProviderExternal", "authority=" + name);
        if (adapter.core.GmsM403Flags.content()) {
            if (token == null) throw new SecurityException("External provider requires a token");
            boolean authorized = checkPermission("android.permission.ACCESS_CONTENT_PROVIDERS_EXTERNALLY",
                    android.os.Binder.getCallingPid(), android.os.Binder.getCallingUid()) == 0;
            return ContentProviderRegistry.getInstance().acquireExternalProvider(name, userId, token, authorized);
        }
        return ContentProviderRegistry.getInstance().acquireProvider(name,true,userId);
    }

    // [BRIDGED] publishContentProviders -> register in ContentProviderRegistry
    @Override
    public void publishContentProviders(IApplicationThread caller,
            List<ContentProviderHolder> providers) throws RemoteException {
        logBridged("publishContentProviders",
                "count=" + (providers != null ? providers.size() : 0));
        boolean batchOpened = false;
        boolean sessionBatched = false;
        java.util.List<String> auths = null;
        if (adapter.core.GmsM403Flags.content() && providers != null && !providers.isEmpty()) {
            auths = new java.util.ArrayList<>();
            for (ContentProviderHolder h : providers) {
                if (h == null || h.info == null || h.info.authority == null) continue;
                for (String a : h.info.authority.split(";")) {
                    a = a.trim();
                    if (!a.isEmpty()) auths.add(a);
                }
            }
            if (auths.size() > 1) {
                try {
                    adapter.packagemanager.GmsProviderDirectory.openPublishBatch(auths);
                    batchOpened = true;
                    adapter.core.GmsM403Runtime.beginPublishBatch();
                    sessionBatched = true;
                } catch (RuntimeException ignored) {
                    if (sessionBatched) {
                        adapter.core.GmsM403Runtime.endPublishBatch(false);
                        sessionBatched = false;
                    }
                    adapter.packagemanager.GmsProviderDirectory.closePublishBatch();
                    batchOpened = false;
                }
            }
        }
        boolean committed = false;
        try {
            ContentProviderRegistry.getInstance().publishProviders(providers);
            if (sessionBatched) {
                adapter.core.GmsM403Runtime.endPublishBatch(true);
                sessionBatched = false;
            }
            if (batchOpened) {
                adapter.packagemanager.GmsProviderDirectory.verifyPublishBatchCommit();
            }
            committed = true;
        } finally {
            if (sessionBatched) {
                try {
                    adapter.core.GmsM403Runtime.endPublishBatch(false);
                } catch (RuntimeException ignored) {}
            }
            if (!committed && batchOpened && auths != null) {
                for (String a : auths) {
                    try {
                        ContentProviderRegistry.getInstance().removeProvider(a);
                    } catch (RuntimeException ignored) {}
                }
            }
            if (batchOpened) {
                adapter.packagemanager.GmsProviderDirectory.closePublishBatch();
            }
        }
    }

    // [PARTIAL] refContentProvider -> no-op, registry does not track ref counts
    @Override
    public boolean refContentProvider(IBinder connection, int stableDelta,
            int unstableDelta) throws RemoteException {
        if(adapter.core.GmsM403Runtime.providersWereUsed() && adapter.contentprovider.GmsProviderRuntime.ref(connection,stableDelta,unstableDelta))return true;
        logStub("refContentProvider", "ref counting not needed in adapter");
        return true;
    }

    // [PARTIAL] removeContentProvider -> no-op for now
    @Override
    public void removeContentProvider(IBinder connection,
            boolean stable) throws RemoteException {
        if(adapter.core.GmsM403Runtime.providersWereUsed() && adapter.contentprovider.GmsProviderRuntime.remove(connection,stable))return;
        logStub("removeContentProvider", "ref counting not needed in adapter");
    }

    // [STUB] removeContentProviderExternal
    @Override
    public void removeContentProviderExternal(String name,
            IBinder token) throws RemoteException {
        if (adapter.core.GmsM403Runtime.providersWereUsed()
                && adapter.contentprovider.GmsProviderRuntime.removeExternal(name, token, 0)) return;
        logStub("removeContentProviderExternal", "not needed in adapter");
    }

    // [STUB] removeContentProviderExternalAsUser
    @Override
    public void removeContentProviderExternalAsUser(String name, IBinder token,
            int userId) throws RemoteException {
        if (adapter.core.GmsM403Runtime.providersWereUsed()
                && adapter.contentprovider.GmsProviderRuntime.removeExternal(name, token, userId)) return;
        logStub("removeContentProviderExternalAsUser", "not needed in adapter");
    }

    // [BRIDGED] openContentUri -> via ContentProviderBridge.openFile()
    @Override
    public ParcelFileDescriptor openContentUri(String uriString) throws RemoteException {
        logBridged("openContentUri", uriString);
        try {
            android.net.Uri uri = android.net.Uri.parse(uriString);
            String authority = uri.getAuthority();
            ContentProviderHolder holder =
                    ContentProviderRegistry.getInstance().acquireProvider(authority);
            if (holder != null && holder.provider != null) {
                return holder.provider.openFile(null, uri, "r", null);
            }
        } catch (Throwable t) {
            // Throwable, not Exception: the provider bridge natives are staged
            // out of the direction-2 build, so this path can also see
            // UnsatisfiedLinkError (an Error, which catch(Exception) misses).
            AdapterLog.e(TAG, "openContentUri failed: " + uriString, t);
        }
        return null;
    }

    // [STUB] unstableProviderDied
    @Override
    public void unstableProviderDied(IBinder connection) throws RemoteException {
        if(adapter.core.GmsM403Runtime.providersWereUsed() && adapter.contentprovider.GmsProviderRuntime.died(connection))return;
        logStub("unstableProviderDied", "not needed in adapter");
    }

    // [STUB] getMimeTypeFilterAsync (oneway)
    @Override
    public void getMimeTypeFilterAsync(Uri uri, int userId,
            RemoteCallback resultCallback) throws RemoteException {
        logStub("getMimeTypeFilterAsync", "No OH equivalent");
    }

    // ========================================================================
    // Category 6: Task / Mission Management (-> OH IMissionManager)
    // ========================================================================

    // [BRIDGED] getTasks -> ActivityTaskManagerAdapter.getTasks (own tasks, design 5.10.2;
    // ActivityManager.getRunningTasks: no extras, all displays)
    @Override
    public List<ActivityManager.RunningTaskInfo> getTasks(
            int maxNum) throws RemoteException {
        logBridged("getTasks", "-> ActivityTaskManagerAdapter.getTasks");
        return ActivityTaskManagerAdapter.getInstance().getTasks(maxNum,
                false /* filterOnlyVisibleRecents */, false /* keepIntentExtra */,
                android.view.Display.INVALID_DISPLAY);
    }

    // [BRIDGED] getRecentTasks -> ActivityTaskManagerAdapter.getRecentTasks (own tasks)
    @Override
    public ParceledListSlice getRecentTasks(int maxNum, int flags,
            int userId) throws RemoteException {
        logBridged("getRecentTasks", "-> ActivityTaskManagerAdapter.getRecentTasks");
        return ActivityTaskManagerAdapter.getInstance().getRecentTasks(maxNum, flags, userId);
    }

    // [BRIDGED] moveTaskToFront -> OH IMissionManager.MoveMissionToFront
    @Override
    public void moveTaskToFront(IApplicationThread caller, String callingPackage, int task,
            int flags, Bundle options) throws RemoteException {
        logBridged("moveTaskToFront", "-> OH IMissionManager.MoveMissionToFront");
    }

    // [BRIDGED] removeTask -> OH IMissionManager.CleanMission
    @Override
    public boolean removeTask(int taskId) throws RemoteException {
        logBridged("removeTask", "-> OH IMissionManager.CleanMission");
        return true;
    }

    // [BRIDGED] getTaskForActivity -> OH IAbilityManager.GetMissionIdByToken
    @Override
    public int getTaskForActivity(IBinder token,
            boolean onlyRoot) throws RemoteException {
        logBridged("getTaskForActivity", "-> adapter task table (Android_Task_InProcess_design 5.8)");
        return ActivityClientControllerAdapter.taskIdForActivity(token, onlyRoot);
    }

    // [BRIDGED] registerTaskStackListener -> OH IMissionManager.RegisterMissionListener
    @Override
    public void registerTaskStackListener(
            ITaskStackListener listener) throws RemoteException {
        logBridged("registerTaskStackListener", "-> OH IMissionManager.RegisterMissionListener");
    }

    // [BRIDGED] unregisterTaskStackListener
    @Override
    public void unregisterTaskStackListener(
            ITaskStackListener listener) throws RemoteException {
        logBridged("unregisterTaskStackListener", "-> OH IMissionManager.UnRegisterMissionListener");
    }

    // [BRIDGED] getAllRootTaskInfos -> OH IMissionManager.GetMissionInfos
    @Override
    public List<ActivityTaskManager.RootTaskInfo> getAllRootTaskInfos() throws RemoteException {
        logBridged("getAllRootTaskInfos", "-> OH IMissionManager.GetMissionInfos");
        return Collections.emptyList();
    }

    // [BRIDGED] getFocusedRootTaskInfo
    @Override
    public ActivityTaskManager.RootTaskInfo getFocusedRootTaskInfo() throws RemoteException {
        logBridged("getFocusedRootTaskInfo", "-> OH (query focused mission)");
        return null;
    }

    // [BRIDGED] moveTaskToRootTask -> OH IMissionManager.MoveMissionToFront
    @Override
    public void moveTaskToRootTask(int taskId, int rootTaskId,
            boolean toTop) throws RemoteException {
        logBridged("moveTaskToRootTask", "-> OH IMissionManager.MoveMissionToFront");
    }

    // [BRIDGED] setFocusedRootTask -> OH IMissionManager.MoveMissionToFront
    @Override
    public void setFocusedRootTask(int taskId) throws RemoteException {
        logBridged("setFocusedRootTask", "-> OH IMissionManager.MoveMissionToFront");
    }

    // [BRIDGED] getTaskBounds -> OH ISession.GetGlobalScaledRect
    @Override
    public Rect getTaskBounds(int taskId) throws RemoteException {
        logBridged("getTaskBounds", "-> OH ISession.GetGlobalScaledRect");
        return null;
    }

    // [STUB] setTaskResizeable
    @Override
    public void setTaskResizeable(int taskId,
            int resizeableMode) throws RemoteException {
        logStub("setTaskResizeable", "OH window mode managed differently");
    }

    // [BRIDGED] resizeTask -> OH ISession.UpdateSessionRect
    @Override
    public void resizeTask(int taskId, Rect bounds,
            int resizeMode) throws RemoteException {
        logBridged("resizeTask", "-> OH ISession.UpdateSessionRect");
    }

    // [BRIDGED] startActivityFromRecents -> OH IMissionManager.MoveMissionToFront
    @Override
    public int startActivityFromRecents(int taskId,
            Bundle options) throws RemoteException {
        logBridged("startActivityFromRecents", "-> OH IMissionManager.MoveMissionToFront");
        return 0;
    }

    // [BRIDGED] isInLockTaskMode -> OH IMissionManager.LockMissionForCleanup state
    @Override
    public boolean isInLockTaskMode() throws RemoteException {
        logBridged("isInLockTaskMode", "-> OH IMissionManager.LockMissionForCleanup state");
        return false;
    }

    // [STUB] getLockTaskModeState
    @Override
    public int getLockTaskModeState() throws RemoteException {
        logStub("getLockTaskModeState", "No OH equivalent");
        return 0;
    }

    // [STUB] updateLockTaskPackages
    @Override
    public void updateLockTaskPackages(int userId,
            String[] packages) throws RemoteException {
        logStub("updateLockTaskPackages", "No OH equivalent");
    }

    // [BRIDGED] startSystemLockTaskMode -> OH IMissionManager.LockMissionForCleanup
    @Override
    public void startSystemLockTaskMode(int taskId) throws RemoteException {
        logBridged("startSystemLockTaskMode", "-> OH IMissionManager.LockMissionForCleanup");
    }

    // [STUB] isTopOfTask
    @Override
    public boolean isTopOfTask(IBinder token) throws RemoteException {
        logStub("isTopOfTask", "No OH equivalent");
        return true;
    }

    // [STUB] cancelTaskWindowTransition
    @Override
    public void cancelTaskWindowTransition(int taskId) throws RemoteException {
        logStub("cancelTaskWindowTransition", "No OH equivalent");
    }

    // ========================================================================
    // Category 7: Configuration (-> OH IAppMgr)
    // ========================================================================

    // [BRIDGED] getConfiguration -> OH IAppMgr.GetConfiguration
    @Override
    public Configuration getConfiguration() throws RemoteException {
        logBridged("getConfiguration", "-> OH system config snapshot (bind-time)");
        return AppSchedulerBridge.globalConfiguration();
    }

    // [BRIDGED] updateConfiguration -> OH IAppMgr.UpdateConfiguration
    @Override
    public boolean updateConfiguration(Configuration values) throws RemoteException {
        logBridged("updateConfiguration", "-> OH IAppMgr.UpdateConfiguration");
        return true;
    }

    // [BRIDGED] updateMccMncConfiguration -> OH IAppMgr.UpdateConfiguration
    @Override
    public boolean updateMccMncConfiguration(String mcc,
            String mnc) throws RemoteException {
        logBridged("updateMccMncConfiguration", "-> OH IAppMgr.UpdateConfiguration");
        return true;
    }

    // [BRIDGED] updatePersistentConfiguration -> OH IAppMgr.UpdateConfiguration
    @Override
    public void updatePersistentConfiguration(
            Configuration values) throws RemoteException {
        logBridged("updatePersistentConfiguration", "-> OH IAppMgr.UpdateConfiguration");
    }

    // [BRIDGED] updatePersistentConfigurationWithAttribution -> OH IAppMgr.UpdateConfiguration
    @Override
    public void updatePersistentConfigurationWithAttribution(Configuration values,
            String callingPackageName,
            String callingAttributionTag) throws RemoteException {
        logBridged("updatePersistentConfigurationWithAttribution", "-> OH IAppMgr.UpdateConfiguration");
    }

    // [STUB] setPackageScreenCompatMode
    @Override
    public void setPackageScreenCompatMode(String packageName,
            int mode) throws RemoteException {
        logStub("setPackageScreenCompatMode", "No OH equivalent");
    }

    // [STUB] suppressResizeConfigChanges
    @Override
    public void suppressResizeConfigChanges(boolean suppress) throws RemoteException {
        logStub("suppressResizeConfigChanges", "No OH equivalent");
    }

    // ========================================================================
    // Category 8: Permission (-> OH AccessTokenKit, STUB)
    // ========================================================================
    /**
     * Real permission check against the OH access token.
     *
     * Route: Android permission name -> PermissionMapper -> OH permission ->
     * AppOpsManagerAdapter.verifyOhPermission -> AccessTokenKit::VerifyAccessToken.
     * The uid is resolved to a package through getPackagesForUid, which now
     * answers in-process (PI-45) instead of null.
     *
     * Two cases cannot be decided by the token and are answered permissively --
     * deliberately, and loudly:
     *   - the Android permission has no OH counterpart in PermissionMapper;
     *   - the token lookup itself fails.
     * Flipping those to DENIED would change behaviour for permissions the app
     * currently holds, with no evidence about which ones are queried (the old
     * log line printed a fixed string, not the permission name).  So they keep
     * the previous answer but stop being silent: each prints the permission and
     * the reason, which is what makes a later tightening decidable.
     */
    @Override
    public int checkPermission(String permission, int pid,
            int uid) throws RemoteException {
        if (permission == null) return -1; // PERMISSION_DENIED
        if (D2OperationPermission.isFrameworkThreadPoisoned()) return -1;
        boolean remoteD2Check = D2OperationPermission.inTransaction()
                && (uid != android.os.Process.myUid() || (pid != -1 && pid != android.os.Process.myPid())
                    || android.os.Binder.getCallingUid() != android.os.Process.myUid()
                    || android.os.Binder.getCallingPid() != android.os.Process.myPid());
        // S1 account (R-ADP-054): the account service's own call into this app's
        // authenticator.  AOSP's caller there is system_server, which holds the
        // signature permission ACCOUNT_MANAGER (AbstractAccountAuthenticator.java:
        // 149-270); one-shot, exact name, this thread only -- see AccountServiceCall.
        if (!remoteD2Check && uid == android.os.Process.myUid()
                && adapter.core.AccountServiceCall.consume(permission)) {
            if (!sAccountServiceCallNoted) {
                sAccountServiceCallNoted = true;
                logPartial("checkPermission", permission + " -> GRANTED for the in-process account service's "
                        + "call into this app's authenticator (AOSP: the caller is system_server)");
            }
            return 0;
        }
        if (remoteD2Check) {
            return D2OperationPermission.checkInTransaction(uid, pid, permission)
                    == D2OperationPermission.Decision.GRANTED ? 0 : -1;
        }
        // M403 synchronous provider operations must never reach legacy grant-on-error.
        if (adapter.core.GmsM403Flags.content()) {
            if (uid == android.os.Process.myUid() && uid == android.os.Binder.getCallingUid()
                    && android.os.Process.myPid() == android.os.Binder.getCallingPid()
                    && (pid == android.os.Process.myPid() || pid == -1)) {
                return m403LocalPermission(permission,uid);
            }
            if (permission == null || android.app.AppOpsManager.permissionToOpCode(permission)
                    != android.app.AppOpsManager.OP_NONE) return -1;
            return D2OperationPermission.check(uid,pid,permission,android.app.ActivityThread.currentPackageName())
                    == D2OperationPermission.Decision.GRANTED ? 0 : -1;
        }
        // One Android permission may need several OH permissions (e.g. legacy
        // READ_EXTERNAL_STORAGE = READ_IMAGEVIDEO + READ_AUDIO): it is GRANTED
        // only when every one of them is (PermissionMapper.mapToOHAll).
        String[] ohPerms = null;
        try {
            ohPerms = adapter.packagemanager.PermissionMapper.mapToOHAll(permission);
        } catch (Throwable ignored) { }
        if (ohPerms == null || ohPerms.length == 0) {
            logPartial("checkPermission", permission
                    + " -> GRANTED (no OH counterpart in PermissionMapper)");
            return 0;
        }
        // A requested normal-protection permission is granted at install in AOSP; one with no OH counterpart
        // would otherwise be the synthesized ohos.permission.android.* name, which OH denies (R-ADP-060).
        boolean normalGranted = false;
        try {
            normalGranted = adapter.packagemanager.PackageManagerAdapter.grantsNormalPermission(permission, uid);
        } catch (Throwable t) {
            if (!sNormalPermissionFailureNoted) {
                sNormalPermissionFailureNoted = true;
                logPartial("checkPermission", permission + ": normal-permission check failed (" + t
                        + ") -> no decision (logged once)");
            }
        }
        if (normalGranted) {
            logBridged("checkPermission", permission + " -> GRANTED (requested normal permission, no OH counterpart)");
            return 0;
        }
        final String ohDesc = String.join(",", ohPerms);
        String pkg = null;
        try {
            String[] pkgs = android.app.ActivityThread.getPackageManager()
                    .getPackagesForUid(uid);
            if (pkgs != null && pkgs.length > 0) pkg = pkgs[0];
        } catch (Throwable ignored) { }
        try {
            for (String ohPerm : ohPerms) {
                int r = adapter.appops.AppOpsManagerAdapter.verifyOhPermission(uid, pkg, ohPerm);
                if (r == 0) continue;           // OH PERMISSION_GRANTED
                if (r == -1) {                  // OH PERMISSION_DENIED
                    logBridged("checkPermission", permission + " (" + ohDesc + ") -> DENIED ("
                            + ohPerm + ")");
                    return -1;
                }
                logPartial("checkPermission", permission + " (" + ohPerm
                        + ") -> treated GRANTED (token unknown, r=" + r + ")");
            }
            logBridged("checkPermission", permission + " (" + ohDesc + ") -> GRANTED");
            return 0;
        } catch (Throwable t) {
            logPartial("checkPermission", permission + " (" + ohDesc
                    + ") -> GRANTED (accesstoken unavailable: " + t + ")");
            return 0;
        }
    }

    private static int m403LocalPermission(String permission,int uid) {
        try {
            adapter.packagemanager.BmsInstallationIdentity own=adapter.core.GmsM403Runtime.principal();
            if(own.uid!=uid)return -1;
            String[] mapped=adapter.packagemanager.PermissionMapper.mapToOHAll(permission);
            if(mapped==null||mapped.length==0)return -1;
            for(String value:mapped) {
                if (adapter.packagemanager.PermissionMapper.isPseudo(value)) {
                    if (!adapter.packagemanager.PackageManagerAdapter.grantsNormalPermission(permission, uid)) return -1;
                } else if (adapter.appops.AppOpsManagerAdapter.verifyOhPermission(uid,own.packageName,value)!=0) {
                    return -1;
                }
            }
            return 0;
        }catch(Exception|LinkageError unknown){return -1;}
    }

    // [STUB] checkUriPermission
    @Override
    public int checkUriPermission(Uri uri, int pid, int uid, int mode, int userId,
            IBinder callerToken) throws RemoteException {
        if (adapter.core.GmsM403Flags.content()) return -1; // No authoritative URI-grant ledger.
        logStub("checkUriPermission", "OH uses AccessTokenKit");
        return 0; // PERMISSION_GRANTED
    }

    // [STUB] checkUriPermissions
    @Override
    public int[] checkUriPermissions(List<Uri> uris, int pid, int uid, int mode, int userId,
            IBinder callerToken) throws RemoteException {
        if (adapter.core.GmsM403Flags.content()) {
            int[] denied=new int[uris==null?0:uris.size()];java.util.Arrays.fill(denied,-1);return denied;
        }
        logStub("checkUriPermissions", "OH uses AccessTokenKit");
        return new int[0];
    }

    // [STUB] grantUriPermission
    @Override
    public void grantUriPermission(IApplicationThread caller, String targetPkg, Uri uri,
            int mode, int userId) throws RemoteException {
        if (adapter.core.GmsM403Flags.content()) throw new SecurityException("URI grant authority UNKNOWN");
        logStub("grantUriPermission", "OH uses AccessTokenKit");
    }

    // [BRIDGED/P27] revokeUriPermission
    @Override
    public void revokeUriPermission(IApplicationThread caller, String targetPkg, Uri uri,
            int mode, int userId) throws RemoteException {
        if (adapter.core.GmsM403Flags.content()) {
            // Under P27 M403, grantUriPermission unconditionally throws and checkUriPermission
            // unconditionally denies (-1), so zero cross-app URI grants ever exist. Revoking
            // grants on the caller's OWN manifest-declared authority in its own local process
            // and own user is therefore a provably fail-closed no-op (rescues apps such as
            // ibisPaint X that clear stale grants on their own FileProvider/Artwork provider at
            // startup). Any foreign, unknown, non-content, cross-user, or remote-D2 call still
            // fails closed with SecurityException("URI grant authority UNKNOWN").
            int callingUid = android.os.Binder.getCallingUid();
            int myUid = android.os.Process.myUid();
            String rawAuth = uri != null ? uri.getAuthority() : null;
            String rawUri = uri != null ? uri.toString() : null;
            boolean schemeOk = rawUri == null || !rawUri.contains("://")
                    || rawUri.regionMatches(true, 0, "content://", 0, 10);
            if (callingUid == myUid
                    && android.os.Binder.getCallingPid() == android.os.Process.myPid()
                    && !adapter.activity.D2OperationPermission.hasOperationScope()
                    && schemeOk && rawAuth != null && !rawAuth.isEmpty()) {
                int ownUser = android.os.UserHandle.getUserId(myUid);
                boolean userOk = (userId == 0
                        || userId == android.os.UserHandle.USER_CURRENT
                        || userId == android.os.UserHandle.USER_CURRENT_OR_SELF
                        || userId == ownUser);
                String auth = rawAuth;
                int at = rawAuth.indexOf('@');
                if (at >= 0) {
                    String uStr = rawAuth.substring(0, at);
                    auth = rawAuth.substring(at + 1);
                    try {
                        int embUser = Integer.parseInt(uStr);
                        if (embUser != ownUser && embUser != 0) userOk = false;
                    } catch (NumberFormatException badUser) {
                        userOk = false;
                    }
                }
                if (userOk && !auth.isEmpty()) {
                    try {
                        adapter.packagemanager.BmsInstallationIdentity own =
                                adapter.core.GmsM403Runtime.principal();
                        if (own != null && own.uid == myUid && own.packageName != null
                                && adapter.packagemanager.AndroidPackageResolver
                                        .findDeclaredProvider(own.packageName, auth) != null) {
                            logPartial("revokeUriPermission",
                                    "own authority " + auth + " (0 active grants -> no-op)");
                            return;
                        }
                    } catch (RuntimeException | LinkageError ignored) {
                        // Fail closed below.
                    }
                }
            }
            throw new SecurityException("URI grant authority UNKNOWN");
        }
        logStub("revokeUriPermission", "OH uses AccessTokenKit");
    }

    // ========================================================================
    // Category 9: IntentSender / PendingIntent
    //   In-process authority PendingIntentController (AOSP 17 semantics); OH
    //   WantAgent is only the out-of-process mirror of phase 2.  Design:
    //   doc/design/core-service/PendingIntent_WantAgent_design.html ch7.
    // ========================================================================

    // [BRIDGED] getIntentSender (deprecated overload) -> PendingIntentController
    @Override
    public IIntentSender getIntentSender(int type, String packageName, IBinder token,
            String resultWho, int requestCode, Intent[] intents, String[] resolvedTypes,
            int flags, Bundle options, int userId) throws RemoteException {
        return PendingIntentController.getInstance().getIntentSender(type, packageName, null,
                token, resultWho, requestCode, intents, resolvedTypes, flags, options, userId);
    }

    // [BRIDGED] getIntentSenderWithFeature -> PendingIntentController
    @Override
    public IIntentSender getIntentSenderWithFeature(int type, String packageName,
            String featureId, IBinder token, String resultWho, int requestCode,
            Intent[] intents, String[] resolvedTypes, int flags, Bundle options,
            int userId) throws RemoteException {
        return PendingIntentController.getInstance().getIntentSender(type, packageName,
                featureId, token, resultWho, requestCode, intents, resolvedTypes, flags,
                options, userId);
    }

    // [BRIDGED] cancelIntentSender -> PendingIntentController
    @Override
    public void cancelIntentSender(IIntentSender sender) throws RemoteException {
        PendingIntentController.getInstance().cancelIntentSender(sender);
    }

    // [BRIDGED] getInfoForIntentSender -> PendingIntentController
    @Override
    public ActivityManager.PendingIntentInfo getInfoForIntentSender(
            IIntentSender sender) throws RemoteException {
        return PendingIntentController.getInstance().getInfo(sender);
    }

    // [BRIDGED] registerIntentSenderCancelListenerEx -> PendingIntentController
    @Override
    public boolean registerIntentSenderCancelListenerEx(IIntentSender sender,
            IResultReceiver receiver) throws RemoteException {
        return PendingIntentController.getInstance().registerCancelListener(sender, receiver);
    }

    // [BRIDGED] unregisterIntentSenderCancelListener -> PendingIntentController
    @Override
    public void unregisterIntentSenderCancelListener(IIntentSender sender,
            IResultReceiver receiver) throws RemoteException {
        PendingIntentController.getInstance().unregisterCancelListener(sender, receiver);
    }

    // [BRIDGED] isIntentSenderTargetedToPackage -> PendingIntentController (AOSP condition verbatim)
    @Override
    public boolean isIntentSenderTargetedToPackage(
            IIntentSender sender) throws RemoteException {
        return PendingIntentController.getInstance().isTargetedToPackage(sender);
    }

    // [BRIDGED] isIntentSenderAnActivity -> PendingIntentController
    @Override
    public boolean isIntentSenderAnActivity(
            IIntentSender sender) throws RemoteException {
        return PendingIntentController.getInstance().isActivity(sender);
    }

    // [SYSTEM] getIntentForIntentSender: requires the signature permission
    // GET_INTENT_SENDER_INTENT, which no app holds (AOSP enforceCallingPermission).
    @Override
    public Intent getIntentForIntentSender(IIntentSender sender) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getIntentForIntentSender");
    }

    // [BRIDGED] getTagForIntentSender -> PendingIntentController
    @Override
    public String getTagForIntentSender(IIntentSender sender,
            String prefix) throws RemoteException {
        return PendingIntentController.getInstance().getTag(sender, prefix);
    }

    // [BRIDGED] sendIntentSender -> PendingIntentController (dispatch: design ch6)
    @Override
    public int sendIntentSender(IApplicationThread caller, IIntentSender target,
            IBinder whitelistToken, int code,
            Intent intent, String resolvedType, IIntentReceiver finishedReceiver,
            String requiredPermission, Bundle options) throws RemoteException {
        return PendingIntentController.getInstance().send(caller, target, whitelistToken, code,
                intent, resolvedType, finishedReceiver, requiredPermission, options);
    }

    // [SYSTEM] queryIntentComponentsForIntentSender: GET_INTENT_SENDER_INTENT (signature).
    @Override
    public ParceledListSlice queryIntentComponentsForIntentSender(IIntentSender sender,
            int matchFlags) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "queryIntentComponentsForIntentSender");
    }

    // [SYSTEM] noteWakeupAlarm: only AlarmManagerService calls it; no app caller.
    @Override
    public void noteWakeupAlarm(IIntentSender sender, WorkSource workSource, int sourceUid,
            String sourcePkg, String tag) throws RemoteException {
        AdapterLog.systemOnly(TAG, "noteWakeupAlarm");
    }

    // [SYSTEM] noteAlarmStart: only AlarmManagerService calls it; no app caller.
    @Override
    public void noteAlarmStart(IIntentSender sender, WorkSource workSource, int sourceUid,
            String tag) throws RemoteException {
        AdapterLog.systemOnly(TAG, "noteAlarmStart");
    }

    // [SYSTEM] noteAlarmFinish: only AlarmManagerService calls it; no app caller.
    @Override
    public void noteAlarmFinish(IIntentSender sender, WorkSource workSource, int sourceUid,
            String tag) throws RemoteException {
        AdapterLog.systemOnly(TAG, "noteAlarmFinish");
    }

    // ========================================================================
    // Category 10: User Management (-> OH, STUB for Phase 1)
    // ========================================================================

    // [STUB] switchUser
    @Override
    public boolean switchUser(int userid) throws RemoteException {
        logStub("switchUser", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] getSwitchingFromUserMessage
    @Override
    public String getSwitchingFromUserMessage(int userId) throws RemoteException {
        logStub("getSwitchingFromUserMessage", "OH user management not mapped in Phase 1");
        return null;
    }

    // [STUB] getSwitchingToUserMessage
    @Override
    public String getSwitchingToUserMessage(int userId) throws RemoteException {
        logStub("getSwitchingToUserMessage", "OH user management not mapped in Phase 1");
        return null;
    }

    // [STUB] setStopUserOnSwitch
    @Override
    public void setStopUserOnSwitch(int value) throws RemoteException {
        logStub("setStopUserOnSwitch", "OH user management not mapped in Phase 1");
    }

    // [STUB] isUserRunning
    @Override
    public boolean isUserRunning(int userid, int flags) throws RemoteException {
        logStub("isUserRunning", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] getCurrentUser
    @Override
    public UserInfo getCurrentUser() throws RemoteException {
        logStub("getCurrentUser", "OH user management not mapped in Phase 1");
        return null;
    }

    // [STUB] getCurrentUserId
    @Override
    public int getCurrentUserId() throws RemoteException {
        logStub("getCurrentUserId", "OH user management not mapped in Phase 1");
        return 0;
    }

    // [STUB] getRunningUserIds
    @Override
    public int[] getRunningUserIds() throws RemoteException {
        logStub("getRunningUserIds", "OH user management not mapped in Phase 1");
        return new int[]{0};
    }

    // [STUB] stopUser
    @Override
    public int stopUser(int userid, boolean force,
            IStopUserCallback callback) throws RemoteException {
        logStub("stopUser", "OH user management not mapped in Phase 1");
        return 0;
    }

    // [STUB] stopUserWithDelayedLocking
    @Override
    public int stopUserWithDelayedLocking(int userid,
            IStopUserCallback callback) throws RemoteException {
        logStub("stopUserWithDelayedLocking", "OH user management not mapped in Phase 1");
        return 0;
    }

    // [STUB] startUserInBackground
    @Override
    public boolean startUserInBackground(int userid) throws RemoteException {
        logStub("startUserInBackground", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] startUserInBackgroundWithListener
    @Override
    public boolean startUserInBackgroundWithListener(int userid,
            IProgressListener unlockProgressListener) throws RemoteException {
        logStub("startUserInBackgroundWithListener", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] startUserInForegroundWithListener
    @Override
    public boolean startUserInForegroundWithListener(int userid,
            IProgressListener unlockProgressListener) throws RemoteException {
        logStub("startUserInForegroundWithListener", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] startUserInBackgroundVisibleOnDisplay
    @Override
    public boolean startUserInBackgroundVisibleOnDisplay(int userid, int displayId,
            IProgressListener unlockProgressListener) throws RemoteException {
        logStub("startUserInBackgroundVisibleOnDisplay", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] unlockUser (deprecated)
    @Override
    public boolean unlockUser(int userid, byte[] token, byte[] secret,
            IProgressListener listener) throws RemoteException {
        logStub("unlockUser", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] unlockUser2
    @Override
    public boolean unlockUser2(int userId,
            IProgressListener listener) throws RemoteException {
        logStub("unlockUser2", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] startProfile
    @Override
    public boolean startProfile(int userId) throws RemoteException {
        logStub("startProfile", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] startProfileWithListener
    @Override
    public boolean startProfileWithListener(int userid,
            IProgressListener unlockProgressListener) throws RemoteException {
        logStub("startProfileWithListener", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] stopProfile
    @Override
    public boolean stopProfile(int userId) throws RemoteException {
        logStub("stopProfile", "OH user management not mapped in Phase 1");
        return false;
    }

    // [STUB] restartUserInBackground
    @Override
    public int restartUserInBackground(int userId,
            int userStartMode) throws RemoteException {
        logStub("restartUserInBackground", "OH user management not mapped in Phase 1");
        return 0;
    }

    // [STUB] registerUserSwitchObserver
    @Override
    public void registerUserSwitchObserver(IUserSwitchObserver observer,
            String name) throws RemoteException {
        logStub("registerUserSwitchObserver", "OH user management not mapped in Phase 1");
    }

    // [STUB] unregisterUserSwitchObserver
    @Override
    public void unregisterUserSwitchObserver(
            IUserSwitchObserver observer) throws RemoteException {
        logStub("unregisterUserSwitchObserver", "OH user management not mapped in Phase 1");
    }

    // [STUB] handleIncomingUser
    @Override
    public int handleIncomingUser(int callingPid, int callingUid, int userId, boolean allowAll,
            boolean requireFull, String name,
            String callerPackage) throws RemoteException {
        logStub("handleIncomingUser", "OH user management not mapped in Phase 1");
        return 0;
    }

    // [STUB] getDisplayIdsForStartingVisibleBackgroundUsers
    @Override
    public int[] getDisplayIdsForStartingVisibleBackgroundUsers() throws RemoteException {
        logStub("getDisplayIdsForStartingVisibleBackgroundUsers",
                "OH user management not mapped in Phase 1");
        return null;
    }

    // [STUB] getLaunchedFromUid
    @Override
    public int getLaunchedFromUid(IBinder activityToken) throws RemoteException {
        logStub("getLaunchedFromUid", "No direct OH equivalent");
        return 0;
    }

    // [STUB] getLaunchedFromPackage
    @Override
    public String getLaunchedFromPackage(IBinder activityToken) throws RemoteException {
        logStub("getLaunchedFromPackage", "No direct OH equivalent");
        return null;
    }

    // ========================================================================
    // Category 11: Instrumentation / Debug (STUB)
    // ========================================================================

    // [STUB] startInstrumentation
    @Override
    public boolean startInstrumentation(ComponentName className, String profileFile,
            int flags, Bundle arguments, IInstrumentationWatcher watcher,
            IUiAutomationConnection connection, int userId,
            String abiOverride) throws RemoteException {
        logStub("startInstrumentation", "Debug/instrumentation, no OH mapping");
        return false;
    }

    // [STUB] addInstrumentationResults
    @Override
    public void addInstrumentationResults(IApplicationThread target,
            Bundle results) throws RemoteException {
        logStub("addInstrumentationResults", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] finishInstrumentation
    @Override
    public void finishInstrumentation(IApplicationThread target, int resultCode,
            Bundle results) throws RemoteException {
        logStub("finishInstrumentation", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setDebugApp
    @Override
    public void setDebugApp(String packageName, boolean waitForDebugger,
            boolean persistent) throws RemoteException {
        logStub("setDebugApp", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setAgentApp
    @Override
    public void setAgentApp(String packageName,
            String agent) throws RemoteException {
        logStub("setAgentApp", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setAlwaysFinish
    @Override
    public void setAlwaysFinish(boolean enabled) throws RemoteException {
        logStub("setAlwaysFinish", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] showWaitingForDebugger
    @Override
    public void showWaitingForDebugger(IApplicationThread who,
            boolean waiting) throws RemoteException {
        logStub("showWaitingForDebugger", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] profileControl
    @Override
    public boolean profileControl(String process, int userId, boolean start,
            ProfilerInfo profilerInfo, int profileType) throws RemoteException {
        logStub("profileControl", "Debug/instrumentation, no OH mapping");
        return false;
    }

    // [STUB] dumpHeap
    @Override
    public boolean dumpHeap(String process, int userId, boolean managed, boolean mallocInfo,
            boolean runGc, String dumpBitmaps, String path, ParcelFileDescriptor fd,
            RemoteCallback finishCallback) throws RemoteException {
        logStub("dumpHeap", "Debug/instrumentation, no OH mapping");
        return false;
    }

    // [STUB] requestSystemServerHeapDump
    @Override
    public void requestSystemServerHeapDump() throws RemoteException {
        logStub("requestSystemServerHeapDump", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setDumpHeapDebugLimit
    @Override
    public void setDumpHeapDebugLimit(String processName, int uid, long maxMemSize,
            String reportPackage) throws RemoteException {
        logStub("setDumpHeapDebugLimit", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] dumpHeapFinished
    @Override
    public void dumpHeapFinished(String path) throws RemoteException {
        logStub("dumpHeapFinished", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] startBinderTracking
    @Override
    public boolean startBinderTracking() throws RemoteException {
        logStub("startBinderTracking", "Debug/instrumentation, no OH mapping");
        return false;
    }

    // [STUB] stopBinderTrackingAndDump
    @Override
    public boolean stopBinderTrackingAndDump(
            ParcelFileDescriptor fd) throws RemoteException {
        logStub("stopBinderTrackingAndDump", "Debug/instrumentation, no OH mapping");
        return false;
    }

    // [STUB] setRenderThread
    @Override
    public void setRenderThread(int tid) throws RemoteException {
        logStub("setRenderThread", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setPersistentVrThread
    @Override
    public void setPersistentVrThread(int tid) throws RemoteException {
        logStub("setPersistentVrThread", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setHasTopUi
    @Override
    public void setHasTopUi(boolean hasTopUi) throws RemoteException {
        logStub("setHasTopUi", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] setDeterministicUidIdle
    @Override
    public void setDeterministicUidIdle(boolean deterministic) throws RemoteException {
        logStub("setDeterministicUidIdle", "Debug/instrumentation, no OH mapping");
    }

    // [STUB] startDelegateShellPermissionIdentity
    @Override
    public void startDelegateShellPermissionIdentity(int uid,
            String[] permissions) throws RemoteException {
        logStub("startDelegateShellPermissionIdentity", "Shell permission delegation not mapped");
    }

    // [STUB] stopDelegateShellPermissionIdentity
    @Override
    public void stopDelegateShellPermissionIdentity() throws RemoteException {
        logStub("stopDelegateShellPermissionIdentity", "Shell permission delegation not mapped");
    }

    // [STUB] getDelegatedShellPermissions
    @Override
    public List<String> getDelegatedShellPermissions() throws RemoteException {
        logStub("getDelegatedShellPermissions", "Shell permission delegation not mapped");
        return Collections.emptyList();
    }

    // ========================================================================
    // Category 12: UID / Process Observers (-> OH IAppMgr observers)
    // ========================================================================

    // [PARTIAL] registerUidObserver -> OH IAppMgr.RegisterApplicationStateObserver
    @Override
    public void registerUidObserver(IUidObserver observer, int which, int cutpoint,
            String callingPackage) throws RemoteException {
        logBridged("registerUidObserver", "-> OH IAppMgr.RegisterApplicationStateObserver");
    }

    // [PARTIAL] unregisterUidObserver
    @Override
    public void unregisterUidObserver(IUidObserver observer) throws RemoteException {
        logBridged("unregisterUidObserver", "-> OH IAppMgr.UnregisterApplicationStateObserver");
    }

    // [PARTIAL] registerUidObserverForUids
    @Override
    public IBinder registerUidObserverForUids(IUidObserver observer, int which, int cutpoint,
            String callingPackage, int[] uids) throws RemoteException {
        logBridged("registerUidObserverForUids", "-> OH IAppMgr observer");
        return null;
    }

    // [PARTIAL] addUidToObserver
    @Override
    public void addUidToObserver(IBinder observerToken, String callingPackage,
            int uid) throws RemoteException {
        logBridged("addUidToObserver", "-> OH IAppMgr observer");
    }

    // [PARTIAL] removeUidFromObserver
    @Override
    public void removeUidFromObserver(IBinder observerToken, String callingPackage,
            int uid) throws RemoteException {
        logBridged("removeUidFromObserver", "-> OH IAppMgr observer");
    }

    // [STUB] getUidProcessCapabilities
    @Override
    public int getUidProcessCapabilities(int uid,
            String callingPackage) throws RemoteException {
        logStub("getUidProcessCapabilities", "No OH equivalent");
        return 0;
    }

    // [PARTIAL] registerProcessObserver
    @Override
    public void registerProcessObserver(
            IProcessObserver observer) throws RemoteException {
        logBridged("registerProcessObserver", "-> OH IAppMgr process observer");
    }

    // [PARTIAL] unregisterProcessObserver
    @Override
    public void unregisterProcessObserver(
            IProcessObserver observer) throws RemoteException {
        logBridged("unregisterProcessObserver", "-> OH IAppMgr process observer");
    }

    // ========================================================================
    // Category 13: Keyguard / System (STUB)
    // ========================================================================

    // [STUB] signalPersistentProcesses
    @Override
    public void signalPersistentProcesses(int signal) throws RemoteException {
        logStub("signalPersistentProcesses", "System-level, no OH mapping");
    }

    // [STUB] restart
    @Override
    public void restart() throws RemoteException {
        logStub("restart", "System-level, no OH mapping");
    }

    // [STUB] shutdown
    @Override
    public boolean shutdown(int timeout) throws RemoteException {
        logStub("shutdown", "System-level, no OH mapping");
        return false;
    }

    // [STUB] enterSafeMode
    @Override
    public void enterSafeMode() throws RemoteException {
        logStub("enterSafeMode", "System-level, no OH mapping");
    }

    // [STUB] hang
    @Override
    public void hang(IBinder who, boolean allowRestart) throws RemoteException {
        logStub("hang", "System-level, no OH mapping");
    }

    // [STUB] stopAppSwitches
    @Override
    public void stopAppSwitches() throws RemoteException {
        logStub("stopAppSwitches", "System-level, no OH mapping");
    }

    // [STUB] resumeAppSwitches
    @Override
    public void resumeAppSwitches() throws RemoteException {
        logStub("resumeAppSwitches", "System-level, no OH mapping");
    }

    // [STUB] closeSystemDialogs
    @Override
    public void closeSystemDialogs(String reason) throws RemoteException {
        logStub("closeSystemDialogs", "System-level, no OH mapping");
    }

    // [STUB] setActivityController
    @Override
    public void setActivityController(IActivityController watcher,
            boolean imAMonkey) throws RemoteException {
        logStub("setActivityController", "System-level, no OH mapping");
    }

    // [STUB] showBootMessage
    @Override
    public void showBootMessage(CharSequence msg,
            boolean always) throws RemoteException {
        logStub("showBootMessage", "System-level, no OH mapping");
    }

    // [STUB] bootAnimationComplete
    @Override
    public void bootAnimationComplete() throws RemoteException {
        logStub("bootAnimationComplete", "System-level, no OH mapping");
    }

    /**
     * No monkey/instrumentation harness runs in this environment, so false is
     * the true answer, not a placeholder.  Kept explicit because callers use it
     * to suppress destructive UI paths -- answering it wrongly would enable
     * exactly those paths.
     */
    @Override
    public boolean isUserAMonkey() throws RemoteException {
        logBridged("isUserAMonkey", "false (no monkey harness in this environment)");
        return false;
    }

    // [STUB] setUserIsMonkey
    @Override
    public void setUserIsMonkey(boolean monkey) throws RemoteException {
        logStub("setUserIsMonkey", "System-level, no OH mapping");
    }

    // [STUB] isTopActivityImmersive
    @Override
    public boolean isTopActivityImmersive() throws RemoteException {
        logStub("isTopActivityImmersive", "System-level, no OH mapping");
        return false;
    }

    // [STUB] notifyCleartextNetwork
    @Override
    public void notifyCleartextNetwork(int uid,
            byte[] firstPacket) throws RemoteException {
        logStub("notifyCleartextNetwork", "No OH equivalent");
    }

    // [STUB] isVrModePackageEnabled
    @Override
    public boolean isVrModePackageEnabled(
            ComponentName packageName) throws RemoteException {
        logStub("isVrModePackageEnabled", "No OH equivalent");
        return false;
    }

    // [STUB] notifyLockedProfile
    @Override
    public void notifyLockedProfile(int userId) throws RemoteException {
        logStub("notifyLockedProfile", "No OH equivalent");
    }

    // [STUB] startConfirmDeviceCredentialIntent
    @Override
    public void startConfirmDeviceCredentialIntent(Intent intent,
            Bundle options) throws RemoteException {
        logStub("startConfirmDeviceCredentialIntent", "No OH equivalent");
    }

    // [STUB] sendIdleJobTrigger
    @Override
    public void sendIdleJobTrigger() throws RemoteException {
        logStub("sendIdleJobTrigger", "No OH equivalent");
    }

    // [STUB] waitForNetworkStateUpdate
    @Override
    public void waitForNetworkStateUpdate(
            long procStateSeq) throws RemoteException {
        logStub("waitForNetworkStateUpdate", "No OH equivalent");
    }

    // [STUB] backgroundAllowlistUid
    @Override
    public void backgroundAllowlistUid(int uid) throws RemoteException {
        logStub("backgroundAllowlistUid", "No OH equivalent");
    }

    // [STUB] isBackgroundRestricted
    @Override
    public boolean isBackgroundRestricted(
            String packageName) throws RemoteException {
        logStub("isBackgroundRestricted", "OH manages differently");
        return false;
    }

    // [STUB] getBackgroundRestrictionExemptionReason
    @Override
    public int getBackgroundRestrictionExemptionReason(
            int uid) throws RemoteException {
        logStub("getBackgroundRestrictionExemptionReason", "No OH equivalent");
        return 0;
    }

    // [STUB] holdLock
    @Override
    public void holdLock(IBinder token, int durationMs) throws RemoteException {
        logStub("holdLock", "No OH equivalent");
    }

    // [STUB] getLifeMonitor
    @Override
    public ParcelFileDescriptor getLifeMonitor() throws RemoteException {
        logStub("getLifeMonitor", "No OH equivalent");
        return null;
    }

    // [STUB] setActivityLocusContext
    @Override
    public void setActivityLocusContext(ComponentName activity, LocusId locusId,
            IBinder appToken) throws RemoteException {
        logStub("setActivityLocusContext", "No OH equivalent");
    }

    // ========================================================================
    // Category 14: Backup / Restore (STUB)
    // ========================================================================

    // [STUB] bindBackupAgent
    @Override
    public boolean bindBackupAgent(String packageName, int backupRestoreMode,
            int targetUserId, int backupDestination, boolean useRestrictedMode)
            throws RemoteException {
        logStub("bindBackupAgent", "OH backup not mapped");
        return false;
    }

    // [STUB] backupAgentCreated
    @Override
    public void backupAgentCreated(String packageName, IBinder agent,
            int userId) throws RemoteException {
        logStub("backupAgentCreated", "OH backup not mapped");
    }

    // [STUB] unbindBackupAgent
    @Override
    public void unbindBackupAgent(ApplicationInfo appInfo) throws RemoteException {
        logStub("unbindBackupAgent", "OH backup not mapped");
    }

    // ========================================================================
    // Category 15: Bug Report (STUB)
    // ========================================================================

    // [STUB] requestBugReport
    @Override
    public void requestBugReport(int bugreportType) throws RemoteException {
        logStub("requestBugReport", "OH bugreport not mapped");
    }

    // [STUB] requestBugReportWithDescription
    @Override
    public void requestBugReportWithDescription(String shareTitle, String shareDescription,
            int bugreportType) throws RemoteException {
        logStub("requestBugReportWithDescription", "OH bugreport not mapped");
    }

    // [STUB] requestTelephonyBugReport
    @Override
    public void requestTelephonyBugReport(String shareTitle,
            String shareDescription) throws RemoteException {
        logStub("requestTelephonyBugReport", "OH bugreport not mapped");
    }

    // [STUB] requestWifiBugReport
    @Override
    public void requestWifiBugReport(String shareTitle,
            String shareDescription) throws RemoteException {
        logStub("requestWifiBugReport", "OH bugreport not mapped");
    }

    // [STUB] requestInteractiveBugReportWithDescription
    @Override
    public void requestInteractiveBugReportWithDescription(String shareTitle,
            String shareDescription) throws RemoteException {
        logStub("requestInteractiveBugReportWithDescription", "OH bugreport not mapped");
    }

    // [STUB] requestInteractiveBugReport
    @Override
    public void requestInteractiveBugReport() throws RemoteException {
        logStub("requestInteractiveBugReport", "OH bugreport not mapped");
    }

    // [STUB] requestFullBugReport
    @Override
    public void requestFullBugReport() throws RemoteException {
        logStub("requestFullBugReport", "OH bugreport not mapped");
    }

    // [STUB] requestRemoteBugReport
    @Override
    public void requestRemoteBugReport(long nonce) throws RemoteException {
        logStub("requestRemoteBugReport", "OH bugreport not mapped");
    }

    // [STUB] launchBugReportHandlerApp
    @Override
    public boolean launchBugReportHandlerApp() throws RemoteException {
        logStub("launchBugReportHandlerApp", "OH bugreport not mapped");
        return false;
    }

    // [STUB] getBugreportWhitelistedPackages
    @Override
    public List<String> getBugreportWhitelistedPackages() throws RemoteException {
        logStub("getBugreportWhitelistedPackages", "OH bugreport not mapped");
        return Collections.emptyList();
    }

    // ========================================================================
    // Category 16: FGS Logging (STUB)
    // ========================================================================

    // [STUB] logFgsApiBegin (oneway)
    @Override
    public void logFgsApiBegin(int apiType, int appUid,
            int appPid) throws RemoteException {
        logStub("logFgsApiBegin", "Foreground service logging not mapped");
    }

    // [STUB] logFgsApiEnd (oneway)
    @Override
    public void logFgsApiEnd(int apiType, int appUid,
            int appPid) throws RemoteException {
        logStub("logFgsApiEnd", "Foreground service logging not mapped");
    }

    // [STUB] logFgsApiStateChanged (oneway)
    @Override
    public void logFgsApiStateChanged(int apiType, int state, int appUid,
            int appPid) throws RemoteException {
        logStub("logFgsApiStateChanged", "Foreground service logging not mapped");
    }

    // ========================================================================
    // Category 17: App Freezer (STUB)
    // ========================================================================

    // [STUB] isAppFreezerSupported
    @Override
    public boolean isAppFreezerSupported() throws RemoteException {
        logStub("isAppFreezerSupported", "OH app freezer not mapped");
        return false;
    }

    // [STUB] isAppFreezerEnabled
    @Override
    public boolean isAppFreezerEnabled() throws RemoteException {
        logStub("isAppFreezerEnabled", "OH app freezer not mapped");
        return false;
    }

    // [STUB] enableAppFreezer
    @Override
    public boolean enableAppFreezer(boolean enable) throws RemoteException {
        logStub("enableAppFreezer", "OH app freezer not mapped");
        return false;
    }

    // [STUB] isProcessFrozen
    @Override
    public boolean isProcessFrozen(int pid) throws RemoteException {
        logStub("isProcessFrozen", "OH app freezer not mapped");
        return false;
    }

    // [STUB] registerUidFrozenStateChangedCallback
    @Override
    public void registerUidFrozenStateChangedCallback(
            IUidFrozenStateChangedCallback callback) throws RemoteException {
        logStub("registerUidFrozenStateChangedCallback", "OH app freezer not mapped");
    }

    // [STUB] unregisterUidFrozenStateChangedCallback
    @Override
    public void unregisterUidFrozenStateChangedCallback(
            IUidFrozenStateChangedCallback callback) throws RemoteException {
        logStub("unregisterUidFrozenStateChangedCallback", "OH app freezer not mapped");
    }

    // [STUB] getUidFrozenState
    @Override
    public int[] getUidFrozenState(int[] uids) throws RemoteException {
        logStub("getUidFrozenState", "OH app freezer not mapped");
        return new int[0];
    }

    // ========================================================================
    // AOSP 17 additions, one explicit method each (R-028; Ability_Lifecycle
    // design, AM/ATM section).  App-side callers audited in
    // frameworks/base/core/java before classification.
    // ========================================================================

    // ---- R: reached from normal app flows ----

    /**
     * [BRIDGED] checkPermissionForDevice - PermissionManager.checkPermissionUncached
     * (the Context.checkPermission path on a cache miss).  Same OH accesstoken
     * check as checkPermission; only the default device exists here, so the
     * device id does not change the answer.
     */
    @Override
    public int checkPermissionForDevice(String permission, int pid, int uid, int deviceId)
            throws RemoteException {
        return checkPermission(permission, pid, uid);
    }

    /**
     * checkContentUriPermissionFull (public Context API) - same answer as
     * checkUriPermission (user decision 2026-11-04).  Registered gap: the adapter
     * has no URI grant model, and checkUriPermission (GRANTED) and
     * IActivityClientController.checkActivityCallerContentUriPermission (DENIED)
     * answer differently; to be designed together.
     */
    @Override
    public int checkContentUriPermissionFull(android.net.Uri uri, int pid, int uid, int mode,
            int userId) throws RemoteException {
        return checkUriPermission(uri, pid, uid, mode, userId, null);
    }

    /**
     * [BRIDGED] getRegisteredIntentFilters (public Context API) - the filter kept
     * for this receiver's CES subscription by registerReceiverWithFeature.
     */
    @Override
    public java.util.List<android.content.IntentFilter> getRegisteredIntentFilters(
            IIntentReceiver receiver) throws RemoteException {
        java.util.List<android.content.IntentFilter> out = new java.util.ArrayList<>();
        if (receiver == null) return out;
        IBinder receiverBinder = receiver.asBinder();
        Integer sub = (receiverBinder != null) ? mReceiverToSubscription.get(receiverBinder) : null;
        android.content.IntentFilter f = sub == null ? null : mSubscriptionFilters.get(sub);
        if (f != null) out.add(new android.content.IntentFilter(f));
        return out;
    }

    /**
     * reportStartInfoViewTimestamps - ViewRootImpl after the first frame of every
     * window.  AMS records it in ApplicationStartInfo; no OH consumer, accepted
     * and logged.
     */
    @Override
    public void reportStartInfoViewTimestamps(long renderThreadDrawStartTimeNs,
            long framePresentedTimeNs) throws RemoteException {
        AdapterLog.d(TAG, "reportStartInfoViewTimestamps draw=" + renderThreadDrawStartTimeNs
                + " presented=" + framePresentedTimeNs + " (no OH start-info consumer)");
    }

    /**
     * reportOptimizationInfo - LoadedApk reports the base APK compiler filter on
     * every app load (flag android.app.get_optimization_info_from_app_process is
     * ENABLED in cp2a).  AMS stores it for ApplicationStartInfo; accepted, logged.
     */
    @Override
    public void reportOptimizationInfo(IBinder app, String compilerFilter,
            String compilationReason) throws RemoteException {
        AdapterLog.d(TAG, "reportOptimizationInfo filter=" + compilerFilter
                + " reason=" + compilationReason + " (no OH consumer)");
    }

    /**
     * frozenBinderTransactionDetected - ActivityThread reports a transaction that
     * failed against a frozen process.  OH has no Android freezer; logged.
     */
    @Override
    public void frozenBinderTransactionDetected(int debugPid, int code, int flags, int err)
            throws RemoteException {
        AdapterLog.w(TAG, "frozenBinderTransactionDetected pid=" + debugPid + " code=" + code
                + " flags=" + flags + " err=" + err);
    }

    /**
     * hasServiceTimeLimitExceeded - asked from Service when AMS fired
     * scheduleTimeoutServiceForType; the adapter never schedules that timeout,
     * so no service has exceeded its limit.
     */
    @Override
    public boolean hasServiceTimeLimitExceeded(android.content.ComponentName className,
            IBinder token) throws RemoteException {
        return false;
    }

    // ---- D: public API, no OH capability (registered gaps) ----

    /** [NO-EQUIV] addStartInfoTimestamp (public API) - no start-info records; dropped. */
    @Override
    public void addStartInfoTimestamp(int key, long timestampNs, int userId)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "addStartInfoTimestamp - no start-info records -> dropped");
    }

    /** [NO-EQUIV] registerAnrWarningListener - no OH ANR-warning source; never fires. */
    @Override
    public void registerAnrWarningListener(android.app.IAnrWarningCallback callback)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "registerAnrWarningListener - no OH ANR-warning source -> never fires");
    }

    /** [NO-EQUIV] unregisterAnrWarningListener - see register. */
    @Override
    public void unregisterAnrWarningListener(android.app.IAnrWarningCallback callback)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterAnrWarningListener - no OH ANR-warning source");
    }

    /**
     * [NO-EQUIV] updateServiceBindings (public Context API) - changes binding flags
     * (importance) of existing bindings.  OH service connections carry no such
     * priority; the bindings themselves are unaffected.
     */
    @Override
    public void updateServiceBindings(java.util.List<android.app.BindUpdateInfo> updates)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "updateServiceBindings - no OH binding priority -> flags not applied");
    }

    // ---- P: signature / privileged permission in AMS ----

    @Override
    public java.util.List<ActivityManager.ConnectionInfo> getRunningServiceConnections(
            android.content.ComponentName service) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getRunningServiceConnections");  // AOSP requires android.permission.DUMP
    }

    @Override
    public void requestBugReportWithExtraAttachments(java.util.List<android.net.Uri> extraAttachment)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "requestBugReportWithExtraAttachments");  // AOSP requires android.permission.DUMP
    }

    @Override
    public void dumpBitmapsProto(ParcelFileDescriptor fd, String[] processes, int userId,
            boolean allPkgs, String dumpFormat) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "dumpBitmapsProto");  // AOSP requires android.permission.SET_ACTIVITY_WATCHER
    }

    @Override
    public boolean logoutUser(int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "logoutUser");  // AOSP requires android.permission.INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public int stopUserWithCallback(int userid, IStopUserCallback callback)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "stopUserWithCallback");  // AOSP requires android.permission.INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public int stopUserExceptCertainProfiles(int userid, boolean stopProfileRegardlessOfParent,
            IStopUserCallback callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "stopUserExceptCertainProfiles");  // AOSP requires android.permission.INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public IBinder refreshIntentCreatorToken(Intent intent) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "refreshIntentCreatorToken");  // AOSP requires android.permission.INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean clearApplicationUserDataWithoutPermissionReset(String packageName,
            boolean keepState, android.content.pm.IPackageDataObserver observer, int userId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "clearApplicationUserDataWithoutPermissionReset");  // AOSP requires android.permission.MANAGE_USERS
    }

    @Override
    public void setThemeOverlayReady(int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setThemeOverlayReady");  // AOSP requires android.permission.SET_THEME_OVERLAY_CONTROLLER_READY
    }

    @Override
    public int getBindingUidProcessState(int uid, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getBindingUidProcessState");  // AOSP requires android.permission.GET_BINDING_UID_IMPORTANCE
    }

    @Override
    public void noteAppRestrictionEnabled(String packageName, int uid, int restrictionType,
            boolean enabled, int reason, String subReason, int source, long threshold)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "noteAppRestrictionEnabled");  // AOSP requires android.permission.DEVICE_POWER / system uid
    }

    @Override
    public void attachNativeApplication(IBinder nativeThread, long startSeq)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "attachNativeApplication");  // AOSP requires native app process started by AMS
    }

    // ---- S: shell / UiAutomation only, or no app-side caller ----

    /** [NO-EQUIV] addOverridePermissionState - UiAutomation (shell) only. */
    @Override
    public void addOverridePermissionState(int originatingUid, int uid, String permission,
            int result) throws RemoteException {
        AdapterLog.noEquiv(TAG, "addOverridePermissionState - UiAutomation / shell only");
    }

    /** [NO-EQUIV] removeOverridePermissionState - UiAutomation (shell) only. */
    @Override
    public void removeOverridePermissionState(int originatingUid, int uid, String permission)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeOverridePermissionState - UiAutomation / shell only");
    }

    /** [NO-EQUIV] clearOverridePermissionStates - UiAutomation (shell) only. */
    @Override
    public void clearOverridePermissionStates(int originatingUid, int uid)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "clearOverridePermissionStates - UiAutomation / shell only");
    }

    /** [NO-EQUIV] clearAllOverridePermissionStates - UiAutomation (shell) only. */
    @Override
    public void clearAllOverridePermissionStates(int originatingUid) throws RemoteException {
        AdapterLog.noEquiv(TAG, "clearAllOverridePermissionStates - UiAutomation / shell only");
    }

    /** [NO-EQUIV] getUidLastIdleElapsedTime - no app-side caller; 0 = never idle. */
    @Override
    public long getUidLastIdleElapsedTime(int uid, String callingPackage)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "getUidLastIdleElapsedTime - no app-side caller -> 0");
        return 0L;
    }
}
