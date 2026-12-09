/*
 * PermissionRequestBridge.java
 *
 * Runtime permission request bridge (implicit_intent_bridge_design.html 6.4,
 * stage 2-a).
 *
 * Android: Activity.requestPermissions builds Intent(ACTION_REQUEST_PERMISSIONS)
 * and calls startActivityForResult with resultWho "@android:requestPermissions:".
 * On Android that intent always resolves (PermissionController), and the result
 * must always come back: Activity.mHasCurrentPermissionsRequest is cleared only
 * by dispatchRequestPermissionsResult, so a lost result turns every later
 * request into a cancellation.
 *
 * OH: AccessTokenKit::GetSelfPermissionsState decides which permissions need
 * the user-grant dialog; AMS RequestDialogService pops the permission manager's
 * GrantAbility, which reports back through an ITokenCallback remote object.
 * That native half lives in activity/jni/oh_permission_request.cpp.
 *
 * Result delivery mirrors AOSP ActivityRecord.sendResult: a RESUMED caller gets
 * an ActivityResultItem right away; otherwise the result is parked and rides on
 * the next resume transaction (LifecycleAdapter pulls it via
 * takePendingResults).  ActivityResultItem's post-execution state is ON_RESUME
 * for targetSdk > S, so delivering it to a caller OH still keeps in background
 * would resume the Activity client-side behind OH's back.
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.ResultInfo;
import android.app.servertransaction.ActivityLifecycleItem;
import android.app.servertransaction.ActivityResultItem;
import android.app.servertransaction.ClientTransaction;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import adapter.core.AdapterLog;
import adapter.packagemanager.PermissionMapper;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

public final class PermissionRequestBridge {

    private static final String TAG = "OH_PermReq";

    /** OH names that have no OH definition (PermissionMapper passthrough). */
    private static final String OH_PSEUDO_PREFIX = "ohos.permission.android.";

    /** OH grant result for "granted" (ITokenCallback / PermissionState). */
    private static final int OH_GRANTED = 0;

    private static final AtomicInteger sNextId = new AtomicInteger(1);

    /** In-flight requests, keyed by request id (native callback key). */
    private static final ConcurrentHashMap<Integer, Request> sRequests =
            new ConcurrentHashMap<>();

    /** Results waiting for their Activity's next resume.  Main thread only. */
    private static final HashMap<IBinder, List<ResultInfo>> sPendingResults =
            new HashMap<>();

    private static Handler sMainHandler;

    private static final class Request {
        final IBinder token;
        final String resultWho;
        final int requestCode;
        final String[] androidNames;
        /**
         * Per Android name: indices into ohNames of ALL its OH permissions, or
         * null when one of them has no OH definition (never grantable).
         */
        final int[][] ohIndex;
        final String[] ohNames;

        Request(IBinder token, String resultWho, int requestCode,
                String[] androidNames, int[][] ohIndex, String[] ohNames) {
            this.token = token;
            this.resultWho = resultWho;
            this.requestCode = requestCode;
            this.androidNames = androidNames;
            this.ohIndex = ohIndex;
            this.ohNames = ohNames;
        }
    }

    private PermissionRequestBridge() {}

    private static native int nativeRequest(long callerTokenAddr, String[] ohPerms, int id);

    /**
     * Entry from ActivityTaskManagerAdapter.startActivity* for
     * ACTION_REQUEST_PERMISSIONS.  Always answers with a result (possibly all
     * denied); never reports the intent as unresolved.
     */
    public static int request(IBinder resultTo, String resultWho, int requestCode,
            Intent intent) {
        String[] names = intent.getStringArrayExtra(
                PackageManager.EXTRA_REQUEST_PERMISSIONS_NAMES);
        if (names == null) names = new String[0];
        if (resultTo == null) {
            // Activity.requestPermissions always has a caller Activity; without
            // one there is nowhere to send the result.
            AdapterLog.w(TAG, "request: no resultTo, dropping " + names.length + " permissions");
            return ActivityManager.START_CANCELED;
        }

        // One Android permission may need several OH permissions (e.g. legacy
        // READ_EXTERNAL_STORAGE = READ_IMAGEVIDEO + READ_AUDIO): all of them are
        // requested and the Android permission is granted only if all are.
        LinkedHashMap<String, Integer> unique = new LinkedHashMap<>();
        int[][] ohIndex = new int[names.length][];
        for (int i = 0; i < names.length; i++) {
            String[] ohs = names[i] == null ? null : PermissionMapper.mapToOHAll(names[i]);
            boolean requestable = ohs != null && ohs.length > 0;
            if (requestable) {
                for (String oh : ohs) {
                    if (oh == null || oh.startsWith(OH_PSEUDO_PREFIX)) {
                        requestable = false;
                        break;
                    }
                }
            }
            if (!requestable) {
                ohIndex[i] = null;
                continue;
            }
            int[] idxs = new int[ohs.length];
            for (int k = 0; k < ohs.length; k++) {
                Integer idx = unique.get(ohs[k]);
                if (idx == null) {
                    idx = unique.size();
                    unique.put(ohs[k], idx);
                }
                idxs[k] = idx;
            }
            ohIndex[i] = idxs;
        }
        String[] ohNames = unique.keySet().toArray(new String[0]);

        int id = sNextId.getAndIncrement();
        sRequests.put(id, new Request(resultTo, resultWho, requestCode, names, ohIndex, ohNames));
        AdapterLog.i(TAG, "request id=" + id + " who=" + resultWho + " code=" + requestCode
                + " names=" + java.util.Arrays.toString(names)
                + " oh=" + String.join(",", ohNames));

        if (ohNames.length == 0) {
            onResult(id, new int[0]);
            return ActivityManager.START_SUCCESS;
        }

        long callerAddr = resolveCallerTokenAddr(resultTo);
        int rc;
        try {
            rc = nativeRequest(callerAddr, ohNames, id);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeRequest threw", t);
            rc = -1;
        }
        if (rc != 0) {
            // Native promised no callback on failure: answer here, all denied.
            AdapterLog.w(TAG, "request id=" + id + " native rc=" + rc + " -> all denied");
            int[] denied = new int[ohNames.length];
            java.util.Arrays.fill(denied, -1);
            onResult(id, denied);
        }
        return ActivityManager.START_SUCCESS;
    }

    /** Same caller-token resolution as ActivityTaskManagerAdapter.bridgeStartAbility. */
    private static long resolveCallerTokenAddr(IBinder resultTo) {
        try {
            Long addr = adapter.core.OhTokenRegistry.findOhToken(resultTo);
            if (addr != null) return addr.longValue();
            IBinder fg = LifecycleAdapter.getForegroundToken();
            if (fg != null) {
                Long fgAddr = adapter.core.OhTokenRegistry.findOhToken(fg);
                if (fgAddr != null) {
                    AdapterLog.d(TAG, "caller fallback -> foreground token");
                    return fgAddr.longValue();
                }
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "caller token lookup threw: " + t, t);
        }
        return 0L;
    }

    /**
     * Called by native (any thread, possibly synchronously from inside
     * nativeRequest) exactly once per accepted request; ohResults is aligned
     * with the request's OH names.  Also called directly from Java on the
     * failure paths above.
     */
    static void onResult(int id, int[] ohResults) {
        final Request req = sRequests.remove(id);
        if (req == null) {
            AdapterLog.w(TAG, "onResult: unknown id=" + id);
            return;
        }
        int[] results = new int[req.androidNames.length];
        for (int i = 0; i < results.length; i++) {
            int[] idxs = req.ohIndex[i];
            boolean granted = idxs != null && idxs.length > 0 && ohResults != null;
            if (granted) {
                for (int idx : idxs) {
                    if (idx < 0 || idx >= ohResults.length || ohResults[idx] != OH_GRANTED) {
                        granted = false;
                        break;
                    }
                }
            }
            results[i] = granted ? PackageManager.PERMISSION_GRANTED
                                 : PackageManager.PERMISSION_DENIED;
        }
        Intent data = new Intent(PackageManager.ACTION_REQUEST_PERMISSIONS);
        data.putExtra(PackageManager.EXTRA_REQUEST_PERMISSIONS_NAMES, req.androidNames);
        data.putExtra(PackageManager.EXTRA_REQUEST_PERMISSIONS_RESULTS, results);
        final ResultInfo info = new ResultInfo(req.resultWho, req.requestCode,
                android.app.Activity.RESULT_OK, data);
        AdapterLog.i(TAG, "onResult id=" + id + " results=" + java.util.Arrays.toString(results));
        mainHandler().post(() -> deliver(req.token, info));
    }

    private static synchronized Handler mainHandler() {
        if (sMainHandler == null) sMainHandler = new Handler(Looper.getMainLooper());
        return sMainHandler;
    }

    /**
     * Main thread.  ActivityRecord.sendResult: resumed -> now, else park.
     * Package-visible: PendingIntentController delivers ACTIVITY_RESULT
     * senders (Activity.createPendingResult) through the same park table.
     */
    static void deliver(IBinder token, ResultInfo info) {
        ActivityThread at = ActivityThread.currentActivityThread();
        ActivityThread.ActivityClientRecord r = at == null ? null : at.getActivityClient(token);
        if (r == null) {
            AdapterLog.w(TAG, "deliver: activity gone for " + token + ", result dropped");
            return;
        }
        if (r.getLifecycleState() == ActivityLifecycleItem.ON_RESUME) {
            List<ResultInfo> list = new ArrayList<>(1);
            list.add(info);
            schedule(at, token, list);
            return;
        }
        List<ResultInfo> list = sPendingResults.get(token);
        if (list == null) {
            list = new ArrayList<>(1);
            sPendingResults.put(token, list);
        }
        list.add(info);
        AdapterLog.i(TAG, "deliver: caller not resumed (state=" + r.getLifecycleState()
                + "), parked for next resume");
        // A resume transaction built before the result was parked is already
        // queued on this looper; this re-check runs after it (FIFO) and
        // delivers directly if that resume went through without the result.
        mainHandler().post(() -> recheckParked(token));
    }

    private static void recheckParked(IBinder token) {
        ActivityThread at = ActivityThread.currentActivityThread();
        ActivityThread.ActivityClientRecord r = at == null ? null : at.getActivityClient(token);
        if (r == null || r.getLifecycleState() != ActivityLifecycleItem.ON_RESUME) return;
        List<ResultInfo> list = sPendingResults.remove(token);
        if (list != null && !list.isEmpty()) {
            AdapterLog.i(TAG, "recheck: caller resumed without parked result, delivering now");
            schedule(at, token, list);
        }
    }

    private static void schedule(ActivityThread at, IBinder token, List<ResultInfo> list) {
        try {
            IApplicationThread appThread = at.getApplicationThread();
            // AOSP 17: token lives on the item, not on the transaction.
            ClientTransaction t = new ClientTransaction(appThread);
            t.addTransactionItem(new ActivityResultItem(token, list));
            appThread.scheduleTransaction(t);
            AdapterLog.i(TAG, "ActivityResultItem scheduled (" + list.size() + ")");
        } catch (Throwable t) {
            AdapterLog.e(TAG, "schedule ActivityResultItem failed", t);
        }
    }

    /**
     * LifecycleAdapter hook (main thread): results parked for this token, to be
     * attached as an ActivityResultItem callback to the resume transaction.
     */
    static List<ResultInfo> takePendingResults(IBinder token) {
        return sPendingResults.remove(token);
    }
}
