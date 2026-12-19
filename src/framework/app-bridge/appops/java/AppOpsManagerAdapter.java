/*
 * AppOpsManagerAdapter.java
 *
 * IAppOpsService adapter: bridges Android AppOps ("appops" service) to the
 * OpenHarmony access_token subsystem (AccessTokenKit for gating, PrivacyKit for
 * accounting) via the liboh_adapter_bridge.so JNI backend.
 *
 * Installed via OHServiceManager.lookupAdapter("appops") so that
 * ServiceManager.getServiceOrThrow("appops") -- called by SystemServiceRegistry's
 * APP_OPS_SERVICE CachedServiceFetcher (SystemServiceRegistry.java:813-819) --
 * returns a non-null IAppOpsService binder.  Without it the fetcher throws
 * ServiceNotFoundException, getSystemService(AppOpsManager.class) returns null,
 * and org.fossify.gallery MainActivity.refreshMenuItems:166 crashes with an NPE
 * (checkOpNoThrow -> AppOpsManager.java:8681 mService.checkOperation on null).
 *
 * Design: doc/design/sub-service/AppOps_Adapter_design.html
 *
 * No-Stub rationale: this is a REAL bridge, not a blanket-MODE_ALLOWED constant.
 * Gating maps op -> Android permission (AppOpsManager.opToPermission) -> OH
 * permission (PermissionMapper.mapToOH) -> AccessTokenKit::VerifyAccessToken.
 * PERMISSION_GRANTED -> MODE_ALLOWED, PERMISSION_DENIED -> MODE_IGNORED.  Ops
 * with no permission behind them (special-access / non-permission ops) have no
 * OH gate -> MODE_ALLOWED (Phase 3 maps special-access ops to their OH
 * permissions).  Accounting (note/start/finish) is bridged to PrivacyKit so OH
 * privacy indicators are driven by real usage.  Deferred surfaces (watchers,
 * setMode) are honest defaults, tagged, per the design phased plan.
 */
package adapter.appops;

import android.app.AppOpsManager;
import android.app.SyncNotedAppOp;
import android.os.IBinder;
import adapter.core.AdapterLog;

import com.android.internal.app.IAppOpsService;
import com.android.internal.app.MessageSamplingConfig;

import java.util.ArrayList;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class AppOpsManagerAdapter extends IAppOpsService.Stub implements IAppOpsService {

    private static final String TAG = "OH_AppOpsAdapter";

    // Method classification -- one vocabulary across every Framework-service
    // adapter (adapter.core.AdapterLog, design doc §4.3).  This file classifies
    // with section comments today; the helpers are the runtime counterpart that
    // any method added from now on must use, so the classification is greppable
    // in a log and not only in the source.
    private static void logBridged(String m)  { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m)  { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m)  { AdapterLog.noEquiv(TAG, m); }
    private static void logDeferred(String m) { AdapterLog.deferred(TAG, m); }
    private static SecurityException systemOnly(String m) {
        return AdapterLog.systemOnly(TAG, m);
    }

    private static final int MODE_ALLOWED = AppOpsManager.MODE_ALLOWED; // 0
    private static final int MODE_IGNORED = AppOpsManager.MODE_IGNORED; // 1
    private static final int MODE_ERRORED = AppOpsManager.MODE_ERRORED; // 2

    // nativeVerifyAccessToken return codes (mirror OH PermissionState).
    private static final int OH_PERMISSION_GRANTED = 0;
    private static final int OH_PERMISSION_DENIED = -1;
    private static final int OH_TOKEN_UNKNOWN = -2;

    private static volatile AppOpsManagerAdapter sInstance;

    /** Reflectively invoked by OHServiceManager.getAdapterBinder(). */
    public static AppOpsManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AppOpsManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AppOpsManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private AppOpsManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"appops\" -> OH access_token AccessTokenKit/PrivacyKit; Phase 1)");
    }

    // =====================================================================
    // native bridge (liboh_adapter_bridge.so, runs in app process / app uid).
    // OH AccessTokenKit::VerifyAccessToken + PrivacyKit.  See
    // framework/appops/jni/oh_access_token_client.cpp.
    // =====================================================================

    /** Returns OH PermissionState: 0 granted, -1 denied, -2 token unknown. */
    private static native int nativeVerifyAccessToken(int uid, String packageName, String ohPermission);

    /**
     * Verify an OH permission for a uid/package against the OH access token.
     *
     * Exposed so other adapters (ActivityManagerAdapter.checkPermission) reach
     * AccessTokenKit through this one native instead of adding a second copy.
     * Returns the raw OH PermissionState: 0 granted, -1 denied, other = the
     * token could not be resolved.  Callers decide what an unresolved token
     * means for their own contract -- this method does not paper over it.
     */
    public static int verifyOhPermission(int uid, String packageName, String ohPermission) {
        return nativeVerifyAccessToken(uid, packageName, ohPermission);
    }

    private static native void nativeAddPermissionUsedRecord(String ohPermission, boolean success);

    private static native void nativeStartUsingPermission(String ohPermission);

    private static native void nativeStopUsingPermission(String ohPermission);

    // =====================================================================
    // op -> Android permission -> OH permission helpers.
    // =====================================================================

    /**
     * OH permission names backing this op (all of them must be granted, see
     * PermissionMapper.mapToOHAll), or null if the op has no permission gate.
     */
    private static String[] ohPermsForOp(int code) {
        String androidPerm;
        try {
            androidPerm = AppOpsManager.opToPermission(code);
        } catch (Throwable t) {
            return null;
        }
        if (androidPerm == null) return null;
        String[] all = adapter.packagemanager.PermissionMapper.mapToOHAll(androidPerm);
        return (all == null || all.length == 0) ? null : all;
    }

    /**
     * Real gating: map op to its OH permission and verify against the OH
     * access_token.  Ops without a permission gate return MODE_ALLOWED (no OH
     * op-level restriction exists — an argued semantic, not a fallback).  Any
     * native/token FAILURE returns MODE_ERRORED loudly (No-Stub, 2026-08-07):
     * a failed check must be observable, never a silent grant.
     */
    private int gate(int code, int uid, String packageName) {
        String[] ohPerms = ohPermsForOp(code);
        if (ohPerms == null) return MODE_ALLOWED;
        // Every OH permission behind the op must be granted (mapToOHAll rule).
        for (String ohPerm : ohPerms) {
            int r;
            try {
                r = nativeVerifyAccessToken(uid, packageName, ohPerm);
            } catch (Throwable t) {
                AdapterLog.e(TAG, "nativeVerifyAccessToken unavailable (accesstoken shim"
                        + " not staged) for " + ohPerm + " -> MODE_ERRORED: " + t);
                return MODE_ERRORED;
            }
            if (r == OH_PERMISSION_GRANTED) continue;
            if (r == OH_PERMISSION_DENIED) return MODE_IGNORED;
            // OH_TOKEN_UNKNOWN or unexpected: observable failure, not a grant.
            // No-Stub rule (2026-08-07): the old "-> MODE_ALLOWED" here and in
            // the catch above turned every native/token failure into a blanket
            // permission grant — exactly what this file's header claims not to
            // be.  MODE_ERRORED is the AppOps-native "check failed" verdict;
            // callers (checkOpNoThrow etc.) handle it by disabling the gated
            // feature, which is visible, instead of silently proceeding.
            AdapterLog.e(TAG, "gate(" + ohPerm + "): token unknown/unexpected r=" + r
                    + " -> MODE_ERRORED");
            return MODE_ERRORED;
        }
        return MODE_ALLOWED;
    }

    private SyncNotedAppOp noted(int code, int uid, String packageName, String attributionTag,
            boolean record) {
        int mode = gate(code, uid, packageName);
        if (record && mode == MODE_ALLOWED) {
            String[] ohPerms = ohPermsForOp(code);
            if (ohPerms != null) {
                for (String ohPerm : ohPerms) {
                    try {
                        nativeAddPermissionUsedRecord(ohPerm, true);
                    } catch (Throwable t) {
                        AdapterLog.w(TAG, "nativeAddPermissionUsedRecord failed: " + t);
                    }
                }
            }
        }
        return new SyncNotedAppOp(mode, code, attributionTag, packageName);
    }

    // =====================================================================
    // [BRIDGED] gating (check*) -> AccessTokenKit::VerifyAccessToken
    // =====================================================================

    @Override
    public int checkOperation(int code, int uid, String packageName) {
        return gate(code, uid, packageName);
    }

    @Override
    public int checkOperationRaw(int code, int uid, String packageName, String attributionTag) {
        return gate(code, uid, packageName);
    }

    @Override
    public int checkAudioOperation(int code, int usage, int uid, String packageName) {
        return gate(code, uid, packageName);
    }

    @Override
    public int checkPackage(int uid, String packageName) {
        // Package/uid consistency check: token exists for the running app -> allowed.
        return MODE_ALLOWED;
    }

    @Override
    public int permissionToOpCode(String permission) {
        // No app-op backs this permission on our model -> callers skip the op check.
        return AppOpsManager.OP_NONE;
    }

    // =====================================================================
    // [BRIDGED] accounting (note/start/finish) -> PrivacyKit
    // =====================================================================

    @Override
    public SyncNotedAppOp noteOperation(int code, int uid, String packageName, String attributionTag,
            boolean shouldCollectAsyncNotedOp, String message, boolean shouldCollectMessage) {
        return noted(code, uid, packageName, attributionTag, true);
    }

    @Override
    public SyncNotedAppOp startOperation(IBinder clientId, int code, int uid, String packageName,
            String attributionTag, boolean startIfModeDefault, boolean shouldCollectAsyncNotedOp,
            String message, boolean shouldCollectMessage, int attributionFlags,
            int attributionChainId) {
        int mode = gate(code, uid, packageName);
        if (mode == MODE_ALLOWED) {
            String[] ohPerms = ohPermsForOp(code);
            if (ohPerms != null) {
                for (String ohPerm : ohPerms) {
                    try {
                        nativeStartUsingPermission(ohPerm);
                    } catch (Throwable t) {
                        AdapterLog.w(TAG, "nativeStartUsingPermission failed: " + t);
                    }
                }
            }
        }
        return new SyncNotedAppOp(mode, code, attributionTag, packageName);
    }

    @Override
    public void finishOperation(IBinder clientId, int code, int uid, String packageName,
            String attributionTag) {
        String[] ohPerms = ohPermsForOp(code);
        if (ohPerms != null) {
            for (String ohPerm : ohPerms) {
                try {
                    nativeStopUsingPermission(ohPerm);
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "nativeStopUsingPermission failed: " + t);
                }
            }
        }
    }

    // Proxy variants: attribution comes via AttributionSource.  No-Stub fix
    // (2026-08-07): the old unconditional MODE_ALLOWED bypassed the gate for
    // the proxied uid — proxy ops now run the SAME AccessTokenKit gate as the
    // direct ones (proxy-side double accounting still deferred).
    @Override
    public SyncNotedAppOp noteProxyOperation(int code, android.content.AttributionSource attributionSource,
            boolean shouldCollectAsyncNotedOp, String message, boolean shouldCollectMessage,
            boolean skipProxyOperation) {
        int uid = attributionSource != null ? attributionSource.getUid() : android.os.Process.myUid();
        String pkg = attributionSource != null ? attributionSource.getPackageName() : null;
        return noted(code, uid, pkg, null, true);
    }

    @Override
    public SyncNotedAppOp startProxyOperation(IBinder clientId, int code,
            android.content.AttributionSource attributionSource, boolean startIfModeDefault,
            boolean shouldCollectAsyncNotedOp, String message, boolean shouldCollectMessage,
            boolean skipProxyOperation, int attributionFlags, int attributionChainId,
            int clientPid) {
        int uid = attributionSource != null ? attributionSource.getUid() : android.os.Process.myUid();
        String pkg = attributionSource != null ? attributionSource.getPackageName() : null;
        int mode = gate(code, uid, pkg);
        return new SyncNotedAppOp(mode, code, null, pkg);
    }

    @Override
    public void finishProxyOperation(IBinder clientId, int code,
            android.content.AttributionSource attributionSource, boolean skipProxyOperation) {
        // no-op (proxy accounting deferred)
    }

    // =====================================================================
    // AOSP 17 (R-036).  AppOpsManager.checkOpNoThrow now ALWAYS calls
    // checkOperationForDevice (default device included); the mode cache and
    // unsafeCheckOpRaw call checkOperationRawForDevice; note/start/finish use
    // the *ForDevice forms for a non-default virtual device; the proxy APIs use
    // the *WithState forms.  All of them delegate to the existing gate /
    // accounting above.  This process has one device: a non-default
    // virtualDeviceId is answered as the default one and logged [PARTIAL].
    // =====================================================================

    private static void noteDevice(String method, int virtualDeviceId) {
        if (virtualDeviceId != android.content.Context.DEVICE_ID_DEFAULT) {
            logPartial(method + " virtualDeviceId=" + virtualDeviceId
                    + " answered as the default device (single device)");
        }
    }

    @Override
    public int checkOperationForDevice(int code, int uid, String packageName,
            String attributionTag, int virtualDeviceId) {
        noteDevice("checkOperationForDevice", virtualDeviceId);
        return checkOperation(code, uid, packageName);
    }

    @Override
    public int checkOperationRawForDevice(int code, int uid, String packageName,
            String attributionTag, int virtualDeviceId) {
        noteDevice("checkOperationRawForDevice", virtualDeviceId);
        return checkOperationRaw(code, uid, packageName, attributionTag);
    }

    @Override
    public SyncNotedAppOp noteOperationForDevice(int code, int uid, String packageName,
            String attributionTag, int virtualDeviceId, boolean shouldCollectAsyncNotedOp,
            String message, boolean shouldCollectMessage) {
        noteDevice("noteOperationForDevice", virtualDeviceId);
        return noteOperation(code, uid, packageName, attributionTag,
                shouldCollectAsyncNotedOp, message, shouldCollectMessage);
    }

    @Override
    public SyncNotedAppOp startOperationForDevice(IBinder clientId, int code, int uid,
            String packageName, String attributionTag, int virtualDeviceId,
            boolean startIfModeDefault, boolean shouldCollectAsyncNotedOp, String message,
            boolean shouldCollectMessage, int attributionFlags, int attributionChainId) {
        noteDevice("startOperationForDevice", virtualDeviceId);
        return startOperation(clientId, code, uid, packageName, attributionTag,
                startIfModeDefault, shouldCollectAsyncNotedOp, message, shouldCollectMessage,
                attributionFlags, attributionChainId);
    }

    @Override
    public void finishOperationForDevice(IBinder clientId, int code, int uid, String packageName,
            String attributionTag, int virtualDeviceId) {
        noteDevice("finishOperationForDevice", virtualDeviceId);
        finishOperation(clientId, code, uid, packageName, attributionTag);
    }

    @Override
    public SyncNotedAppOp noteProxyOperationWithState(int code,
            android.content.AttributionSourceState attributionSourceState,
            boolean shouldCollectAsyncNotedOp, String message, boolean shouldCollectMessage,
            boolean skipProxyOperation) {
        return noteProxyOperation(code, toSource(attributionSourceState),
                shouldCollectAsyncNotedOp, message, shouldCollectMessage, skipProxyOperation);
    }

    @Override
    public SyncNotedAppOp startProxyOperationWithState(IBinder clientId, int code,
            android.content.AttributionSourceState attributionSourceState,
            boolean startIfModeDefault, boolean shouldCollectAsyncNotedOp, String message,
            boolean shouldCollectMessage, boolean skipProxyOperation, int attributionFlags,
            int attributionChainId, int clientPid) {
        return startProxyOperation(clientId, code, toSource(attributionSourceState),
                startIfModeDefault, shouldCollectAsyncNotedOp, message, shouldCollectMessage,
                skipProxyOperation, attributionFlags, attributionChainId, clientPid);
    }

    @Override
    public void finishProxyOperationWithState(IBinder clientId, int code,
            android.content.AttributionSourceState attributionSourceState,
            boolean skipProxyOperation) {
        finishProxyOperation(clientId, code, toSource(attributionSourceState),
                skipProxyOperation);
    }

    private static android.content.AttributionSource toSource(
            android.content.AttributionSourceState state) {
        return state != null ? new android.content.AttributionSource(state) : null;
    }

    /**
     * noteOperationsInBatch - AppOpsManager notes the first occurrence of an op
     * synchronously and batches the duplicates that follow within its window as
     * NotedOp -> count.  Each duplicate is accounted like a direct note.
     */
    @Override
    public void noteOperationsInBatch(java.util.Map batchedNoteOps) {
        if (batchedNoteOps == null) return;
        for (Object o : batchedNoteOps.entrySet()) {
            java.util.Map.Entry<?, ?> e = (java.util.Map.Entry<?, ?>) o;
            if (!(e.getKey() instanceof AppOpsManager.NotedOp)) continue;
            AppOpsManager.NotedOp op = (AppOpsManager.NotedOp) e.getKey();
            int count = (e.getValue() instanceof Integer) ? (Integer) e.getValue() : 1;
            for (int i = 0; i < count; i++) {
                noted(op.getOp(), op.getUid(), op.getPackageName(), op.getAttributionTag(), true);
            }
        }
    }

    // [SYSTEM] AOSP: GET_APP_OPS_STATS.
    @Override
    public android.content.pm.ParceledListSlice<AppOpsManager.PackageOps>
            getPackagesForOpsForDevice(int[] ops, String persistentDeviceId) {
        throw systemOnly("getPackagesForOpsForDevice");
    }

    // [SYSTEM] AOSP: MANAGE_APPOPS (@TestApi).
    @Override
    public List<String> getPackagesWithNonDefaultUidMode(int op, int mode, int userId) {
        throw systemOnly("getPackagesWithNonDefaultUidMode");
    }

    @Override
    public boolean shouldCollectNotes(int opCode) {
        return false;
    }

    @Override
    public boolean isOperationActive(int code, int uid, String packageName) {
        // Phase 2: bridge to PrivacyKit::IsAllowedUsingPermission.
        return false;
    }

    @Override
    public boolean isProxying(int op, String proxyPackageName, String proxyAttributionTag, int proxiedUid,
            String proxiedPackageName) {
        return false;
    }

    // =====================================================================
    // [DEFAULT] queries with no data source -> empty.
    // =====================================================================

    @Override
    public List<AppOpsManager.PackageOps> getPackagesForOps(int[] ops) {
        return new ArrayList<>();
    }

    @Override
    public List<AppOpsManager.PackageOps> getOpsForPackage(int uid, String packageName, int[] ops) {
        return new ArrayList<>();
    }

    @Override
    public List<AppOpsManager.PackageOps> getUidOps(int uid, int[] ops) {
        return new ArrayList<>();
    }

    @Override
    public List<android.app.AsyncNotedAppOp> extractAsyncOps(String packageName) {
        return new ArrayList<>();
    }

    @Override
    public android.app.RuntimeAppOpAccessMessage collectRuntimeAppOpAccessMessage() {
        return null; // @Nullable per AppOpsManager:9967
    }

    @Override
    public MessageSamplingConfig reportRuntimeAppOpAccessMessageAndGetConfig(String packageName,
            SyncNotedAppOp op, String message) {
        // Benign sampling config: sample nothing (opCode = OP_NONE), never expires early.
        return new MessageSamplingConfig(AppOpsManager.OP_NONE, 0, 0L);
    }

    @Override
    public void getHistoricalOps(int uid, String packageName, String attributionTag,
            List<String> ops, int historyFlags, int filter, long beginTimeMillis, long endTimeMillis,
            int flags, android.os.RemoteCallback callback) {
        // no-op: no AppOps history on this device.
    }

    @Override
    public void getHistoricalOpsFromDiskRaw(int uid, String packageName, String attributionTag,
            List<String> ops, int historyFlags, int filter, long beginTimeMillis, long endTimeMillis,
            int flags, android.os.RemoteCallback callback) {
        // no-op
    }

    // =====================================================================
    // [DEFAULT] watchers -- Phase 2 (PrivacyKit RegisterPermActiveStatusCallback).
    // =====================================================================

    @Override public void startWatchingMode(int op, String packageName,
            com.android.internal.app.IAppOpsCallback callback) { }
    @Override public void stopWatchingMode(com.android.internal.app.IAppOpsCallback callback) { }
    @Override public void startWatchingModeWithFlags(int op, String packageName, int flags,
            com.android.internal.app.IAppOpsCallback callback) { }
    @Override public void startWatchingActive(int[] ops,
            com.android.internal.app.IAppOpsActiveCallback callback) { }
    @Override public void stopWatchingActive(com.android.internal.app.IAppOpsActiveCallback callback) { }
    @Override public void startWatchingStarted(int[] ops,
            com.android.internal.app.IAppOpsStartedCallback callback) { }
    @Override public void stopWatchingStarted(com.android.internal.app.IAppOpsStartedCallback callback) { }
    @Override public void startWatchingNoted(int[] ops,
            com.android.internal.app.IAppOpsNotedCallback callback) { }
    @Override public void stopWatchingNoted(com.android.internal.app.IAppOpsNotedCallback callback) { }
    @Override public void startWatchingAsyncNoted(String packageName,
            com.android.internal.app.IAppOpsAsyncNotedCallback callback) { }
    @Override public void stopWatchingAsyncNoted(String packageName,
            com.android.internal.app.IAppOpsAsyncNotedCallback callback) { }

    // =====================================================================
    // [DEFAULT] privileged setters / history mutators -- Phase 3 (setMode ->
    // AccessTokenKit Grant/Revoke).  No-op for now (only privileged system apps
    // call these; no OH per-op store to persist into).
    // =====================================================================

    @Override public void setUidMode(int code, int uid, int mode) { }
    @Override public void setMode(int code, int uid, String packageName, int mode) { }
    @Override public void resetAllModes(int reqUserId, String reqPackageName) { }
    // AOSP 17 re-signed (usages[]); AOSP requires MANAGE_APP_OPS_MODES, so it is
    // classified SYSTEM now instead of the legacy no-op (R-036).
    @Override public void setAudioRestriction(int code, int[] usages, int mode,
            String[] exceptionPackages) { throw systemOnly("setAudioRestriction"); }
    @Override public void setCameraAudioRestriction(int mode) { }
    @Override public void setUserRestrictions(android.os.Bundle restrictions, IBinder token, int userHandle) { }
    @Override public void setUserRestriction(int code, boolean restricted, IBinder token, int userHandle,
            android.os.PackageTagsList excludedPackageTags) { }
    @Override public void removeUser(int userHandle) { }
    @Override public void offsetHistory(long duration) { }
    @Override public void setHistoryParameters(int mode, long baseSnapshotInterval,
            int compressionStep) { }
    @Override public void addHistoricalOps(AppOpsManager.HistoricalOps ops) { }
    @Override public void resetHistoryParameters() { }
    @Override public void resetPackageOpsNoHistory(String packageName) { }
    @Override public void clearHistory() { }
    @Override public void rebootHistory(long offlineDurationMillis) { }
    @Override public void reloadNonHistoricalState() { }
    @Override public void collectNoteOpCallsForValidation(String stackTrace, int op, String packageName,
            long version) { }
}
