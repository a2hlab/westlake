/*
 * LocalServiceManager.java
 *
 * In-process lifecycle manager for Android <service> components that run in
 * THIS process (ServiceTargetClassifier.Kind.LOCAL_ANDROID).
 *
 * On AOSP a same-process bindService is still a round trip through system_server:
 * AMS calls back the caller's own IApplicationThread with scheduleCreateService /
 * scheduleBindService, the Service returns an IBinder from onBind, ActivityThread
 * hands it back with AMS.publishService, and AMS completes the caller's
 * IServiceConnection.  This adapter IS the AMS for the app, so all four steps
 * happen inside the process and no OH IPC is involved: routing them to OH
 * ConnectAbility can only fail, because an Android <service> has no OH
 * extensionAbility entry to resolve against.
 *
 * Design: doc/design/core-service/service_extension_design_v2.html sections 4.1 / 4.5.3
 */

package adapter.activity;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.IServiceConnection;
import android.app.ServiceStartArgs;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ParceledListSlice;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.IBinder;
import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class LocalServiceManager {

    private static final String TAG = "OH_LocalSvcMgr";

    private static final LocalServiceManager sInstance = new LocalServiceManager();

    public static LocalServiceManager getInstance() {
        return sInstance;
    }

    private LocalServiceManager() {}

    // ------------------------------------------------------------------
    // Per-service state
    // ------------------------------------------------------------------

    private static final class ServiceRecord {
        final ComponentName component;
        final IBinder token = new Binder();
        ServiceInfo info;
        boolean created;
        final Map<Intent.FilterComparison, BindingRecord> bindings = new HashMap<>();
        final ArrayDeque<BindingRecord> pendingUnbinds = new ArrayDeque<>();
        /** connectionIds currently bound to this service. */
        final Set<Integer> connectionIds = new LinkedHashSet<>();
        /** startService count; a started service outlives its last unbind. */
        int startCount;
        int nextStartId = 1;

        ServiceRecord(ComponentName cn, ServiceInfo si) {
            this.component = cn;
            this.info = si;
        }
    }

    /** AOSP 17 identifies one Intent binding independently of its service instance. */
    private static final class BindingRecord {
        final ServiceRecord service;
        final Intent intent;
        final IBinder token = new Binder();
        final Set<Integer> connectionIds = new LinkedHashSet<>();
        IBinder published;
        boolean publishedValid;
        boolean requested;
        boolean hasBound;
        boolean unbinding;
        boolean doRebind;

        BindingRecord(ServiceRecord service, Intent intent) {
            this.service = service;
            this.intent = new Intent(intent);
        }
    }

    private final Map<String, ServiceRecord> mByComponent = new HashMap<>();
    private final Map<IBinder, ServiceRecord> mByToken = new HashMap<>();
    private final Map<Integer, BindingRecord> mByConnectionId = new HashMap<>();
    private final Map<IBinder, BindingRecord> mByBindToken = new HashMap<>();
    private long mNextBindSeq = 1;

    // ------------------------------------------------------------------
    // bindService (class A)
    // ------------------------------------------------------------------

    /**
     * Bind an in-process Android service.
     *
     * @return 1 when the bind was accepted (a connected()/died() callback will
     *         follow), 0 when it could not be dispatched.  Never a negative
     *         value: on AOSP that means "permission denied" and makes
     *         ContextImpl throw SecurityException.
     */
    public synchronized int bindLocalService(Intent service, IServiceConnection connection,
            ComponentName component, ServiceInfo info) {
        IApplicationThread appThread = applicationThread();
        if (appThread == null) {
            AdapterLog.e(TAG, "bindLocalService: no IApplicationThread in this process");
            return 0;
        }

        ServiceRecord record = recordFor(component, info);
        Intent.FilterComparison key = new Intent.FilterComparison(new Intent(service));
        BindingRecord binding = record.bindings.get(key);
        if (binding == null) {
            binding = new BindingRecord(record, service);
            record.bindings.put(key, binding);
            mByBindToken.put(binding.token, binding);
        }
        int connectionId = ServiceConnectionRegistry.getInstance()
                .registerConnection(connection, component, binding.token);
        boolean firstConnection = binding.connectionIds.isEmpty();
        boolean added = binding.connectionIds.add(connectionId);
        record.connectionIds.add(connectionId);
        mByConnectionId.put(connectionId, binding);
        try {
            ensureCreated(appThread, record);
            if (!binding.requested || (firstConnection && binding.doRebind)) {
                requestBinding(appThread, binding, binding.doRebind);
            }
            if (binding.publishedValid) {
                ServiceConnectionRegistry.getInstance().onServiceConnected(connectionId,
                        component.getPackageName(), component.getClassName(), binding.published);
            }
            return 1;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "bindLocalService failed for " + component.flattenToShortString(), t);
            if (added) {
                binding.connectionIds.remove(connectionId);
                record.connectionIds.remove(connectionId);
                mByConnectionId.remove(connectionId);
                ServiceConnectionRegistry.getInstance().unregisterConnection(connectionId);
            }
            maybeStopRecord(record);
            return 0;
        }
    }
    // ------------------------------------------------------------------
    // publishService: ActivityThread hands back the onBind() IBinder
    // ------------------------------------------------------------------

    /** True when this token belongs to a service this manager created. */
    public synchronized boolean ownsToken(IBinder token) {
        return token != null && mByToken.containsKey(token);
    }

    /**
     * Complete every connection waiting on this service.  This is the step that
     * makes the app's ServiceConnection.onServiceConnected() fire; without it a
     * bind that "succeeded" would hang forever.
     */
    public synchronized void publishService(IBinder token, IBinder bindToken, IBinder binder) {
        ServiceRecord record = mByToken.get(token);
        if (record == null) {
            AdapterLog.w(TAG, "publishService: unknown token, ignoring");
            return;
        }
        BindingRecord binding = requireBinding(record, bindToken);
        binding.published = binder;
        binding.publishedValid = true;
        List<Integer> ids = new ArrayList<>(binding.connectionIds);
        AdapterLog.i(TAG, "publishService: " + record.component.flattenToShortString()
                + " binder=" + (binder != null ? "non-null" : "null")
                + " connections=" + ids.size());
        for (Integer id : ids) {
            ServiceConnectionRegistry.getInstance().onServiceConnected(id,
                    record.component.getPackageName(), record.component.getClassName(), binder);
        }
    }

    // ------------------------------------------------------------------
    // unbindService / unbindFinished (B3 local symmetry)
    // ------------------------------------------------------------------

    /**
     * Drop one connection.  Returns true when the connection belonged to an
     * in-process service (so the caller must not also disconnect an OH ability).
     */
    public synchronized boolean unbindLocalService(int connectionId) {
        BindingRecord binding = mByConnectionId.remove(connectionId);
        if (binding == null) return false;
        ServiceRecord record = binding.service;
        binding.connectionIds.remove(connectionId);
        record.connectionIds.remove(connectionId);
        AdapterLog.i(TAG, "unbindLocalService: connId=" + connectionId
                + " remaining=" + record.connectionIds.size()
                + " " + record.component.flattenToShortString());
        if (!binding.connectionIds.isEmpty()) return true;

        IApplicationThread appThread = applicationThread();
        if (appThread != null && record.created && binding.hasBound && !binding.unbinding) {
            try {
                binding.unbinding = true;
                binding.hasBound = false;
                record.pendingUnbinds.addLast(binding);
                appThread.scheduleUnbindService(record.token, binding.token, binding.intent);
                // Destruction waits for unbindFinished or UNBIND completion: AMS
                // only tears the service down after the app reports the unbind
                // is done and the service is not also started.
                return true;
            } catch (Throwable t) {
                binding.unbinding = false;
                binding.hasBound = true;
                record.pendingUnbinds.remove(binding);
                AdapterLog.e(TAG, "scheduleUnbindService failed", t);
            }
        }
        maybeStopRecord(record);
        return true;
    }

    /** ActivityThread reports handleUnbindService is done. */
    public synchronized boolean unbindFinished(IBinder token, IBinder bindToken) {
        ServiceRecord record = mByToken.get(token);
        if (record == null) return false;
        BindingRecord binding = requireBinding(record, bindToken);
        if (!record.pendingUnbinds.remove(binding)) {
            AdapterLog.w(TAG, "unbindFinished: no pending unbind for " + bindToken);
            return true;
        }
        binding.unbinding = false;
        binding.doRebind = true;
        if (!binding.connectionIds.isEmpty()) {
            try {
                IApplicationThread thread = applicationThread();
                if (thread == null) throw new IllegalStateException("application thread unavailable");
                requestBinding(thread, binding, true);
            } catch (Exception error) {
                AdapterLog.e(TAG, "schedule rebind failed", error);
            }
        }
        maybeStopRecord(record);
        return true;
    }

    /** onUnbind(false) reports UNBIND, while onUnbind(true) reports unbindFinished. */
    public synchronized boolean serviceDoneExecuting(IBinder token, int type) {
        ServiceRecord record = mByToken.get(token);
        if (record == null) return false;
        if (type == ActivityThread.SERVICE_DONE_EXECUTING_UNBIND) {
            BindingRecord binding = record.pendingUnbinds.pollFirst();
            if (binding != null) binding.unbinding = false;
            maybeStopRecord(record);
        }
        return true;
    }

    // ------------------------------------------------------------------
    // startService / stopService (class A)
    // ------------------------------------------------------------------

    /** @return the started component, or null when it could not be dispatched. */
    public synchronized ComponentName startLocalService(Intent service,
            ComponentName component, ServiceInfo info) {
        IApplicationThread appThread = applicationThread();
        if (appThread == null) {
            AdapterLog.e(TAG, "startLocalService: no IApplicationThread in this process");
            return null;
        }
        ServiceRecord record = recordFor(component, info);
        try {
            ensureCreated(appThread, record);
            ServiceStartArgs args = new ServiceStartArgs(/*taskRemoved=*/false,
                    record.nextStartId++, /*flags=*/0, service);
            appThread.scheduleServiceArgs(record.token,
                    new ParceledListSlice<>(Collections.singletonList(args)));
            record.startCount++;
            AdapterLog.i(TAG, "startLocalService: " + component.flattenToShortString()
                    + " startId=" + (record.nextStartId - 1));
            return component;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "startLocalService failed for " + component.flattenToShortString(), t);
            maybeStopRecord(record);
            return null;
        }
    }

    /** @return 1 when a local service was stopped, 0 when none was running. */
    public synchronized int stopLocalService(ComponentName component) {
        ServiceRecord record = mByComponent.get(key(component));
        if (record == null) return 0;
        record.startCount = 0;
        if (!record.connectionIds.isEmpty()) {
            // Still bound: AOSP keeps the instance alive until the last unbind.
            AdapterLog.i(TAG, "stopLocalService: still bound, deferring destroy for "
                    + component.flattenToShortString());
            return 1;
        }
        maybeStopRecord(record);
        return 1;
    }

    /** stopServiceToken(): stop by the token ActivityThread already holds. */
    public synchronized boolean stopLocalServiceByToken(IBinder token) {
        ServiceRecord record = mByToken.get(token);
        if (record == null) return false;
        record.startCount = 0;
        maybeStopRecord(record);
        return true;
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    private BindingRecord requireBinding(ServiceRecord record, IBinder token) {
        BindingRecord binding = mByBindToken.get(token);
        if (binding == null || binding.service != record) {
            throw new IllegalArgumentException("binding token does not belong to service");
        }
        return binding;
    }

    private void requestBinding(IApplicationThread appThread, BindingRecord binding,
            boolean rebind) throws Exception {
        appThread.scheduleBindService(binding.service.token, binding.token, binding.intent,
                rebind, /*processState=*/0, mNextBindSeq++);
        binding.requested = true;
        binding.hasBound = true;
        binding.doRebind = false;
    }

    private void ensureCreated(IApplicationThread appThread, ServiceRecord record)
            throws Exception {
        if (record.created) return;
        appThread.scheduleCreateService(record.token, record.info,
                /*compatInfo=*/null, /*processState=*/0);
        record.created = true;
        AdapterLog.i(TAG, "scheduleCreateService: " + record.component.flattenToShortString());
    }

    private ServiceRecord recordFor(ComponentName component, ServiceInfo info) {
        String k = key(component);
        ServiceRecord record = mByComponent.get(k);
        if (record == null) {
            record = new ServiceRecord(component, info);
            mByComponent.put(k, record);
            mByToken.put(record.token, record);
        } else if (info != null) {
            record.info = info;
        }
        return record;
    }

    private void stopRecord(ServiceRecord record) {
        IApplicationThread appThread = applicationThread();
        if (appThread != null && record.created) {
            try {
                appThread.scheduleStopService(record.token);
            } catch (Throwable t) {
                AdapterLog.e(TAG, "scheduleStopService failed", t);
            }
        }
        AdapterLog.i(TAG, "destroy: " + record.component.flattenToShortString());
        forget(record);
    }

    private void maybeStopRecord(ServiceRecord record) {
        if (record.connectionIds.isEmpty() && record.startCount == 0
                && record.pendingUnbinds.isEmpty()) {
            stopRecord(record);
        }
    }

    private void forget(ServiceRecord record) {
        mByComponent.remove(key(record.component));
        mByToken.remove(record.token);
        for (Integer id : record.connectionIds) mByConnectionId.remove(id);
        record.connectionIds.clear();
        record.created = false;
        for (BindingRecord binding : record.bindings.values()) {
            mByBindToken.remove(binding.token);
        }
        record.bindings.clear();
        record.pendingUnbinds.clear();
    }

    private static String key(ComponentName cn) {
        return cn.flattenToShortString();
    }

    private static IApplicationThread applicationThread() {
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            return at != null ? at.getApplicationThread() : null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "currentActivityThread().getApplicationThread() failed", t);
            return null;
        }
    }
}
