/*
 * JobSchedulerAdapter.java
 *
 * IJobScheduler adapter: routes Android JobScheduler ("jobscheduler" service)
 * calls to OpenHarmony WorkScheduler (SA 1904) when accepted by OH, AND runs
 * a real in-process AOSP JobService execution engine so scheduled Android
 * JobService components (minimum latency, override deadline, required network
 * backed by ConnectivityManager.getActiveNetwork(), and enqueue/dequeueWork
 * JobWorkItem queues) genuinely execute in-process on the app's main thread.
 */
package adapter.jobscheduler;

import android.app.ActivityThread;
import android.app.Application;
import android.app.Service;
import android.app.job.IJobCallback;
import android.app.job.IJobScheduler;
import android.app.job.IJobService;
import android.app.job.IUserVisibleJobObserver;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.app.job.JobWorkItem;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ParceledListSlice;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import adapter.core.AdapterLog;

import java.lang.reflect.Field;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class JobSchedulerAdapter extends IJobScheduler.Stub implements IJobScheduler {

    private static final String TAG = "OH_JobSchedAdapter";

    private static void logBridged(String m)  { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m)  { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m)  { AdapterLog.noEquiv(TAG, m); }
    private static void logDeferred(String m) { AdapterLog.deferred(TAG, m); }

    private static final String DEFAULT_NS = "";
    private static volatile JobSchedulerAdapter sInstance;
    // RC-45: OH WorkSchedulerSrvClient (liboh_kit_workschedclient.so) is not safe under
    // concurrent first-init/StartWork calls from WorkManager thread pools (WM.task-*).
    // Serialize all native WorkScheduler IPC calls on one process-wide lock.
    private static final Object sNativeWorkSchedLock = new Object();
    /**
     * L3-BUG-01: Bounded per-process negative cache of (bundleName + "/" + abilityName)
     * keys rejected by OH WorkScheduler SA 1904 (which only accepts OH
     * WorkSchedulerExtensionAbility classes and rejects Android JobService
     * classes with ret=970000503).
     */
    static final int MAX_REJECTED_OH_WORK_KEYS = 256;
    private static final Set<String> sRejectedOhWorkKeys = new HashSet<>();
    private static volatile boolean sNetPermWarned;

    public static JobSchedulerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (JobSchedulerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new JobSchedulerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static final class JobRecord {
        final String namespaceKey;
        final String rawNamespace;
        final JobInfo job;
        final long scheduledAtElapsedMs;
        final Deque<JobWorkItem> workQueue = new ArrayDeque<>();
        final Map<Integer, JobWorkItem> executingWork = new HashMap<>();
        ScheduledFuture<?> future;
        boolean running;
        boolean cancelled;
        JobService serviceInstance;
        IJobService jobServiceBinder;
        JobParameters activeParams;

        JobRecord(String namespaceKey, String rawNamespace, JobInfo job) {
            this.namespaceKey = namespaceKey;
            this.rawNamespace = rawNamespace;
            this.job = job;
            this.scheduledAtElapsedMs = SystemClock.elapsedRealtime();
        }
    }

    private final Map<String, Map<Integer, JobRecord>> mPending = new HashMap<>();
    private final AtomicInteger mWorkIdSeq = new AtomicInteger(1);
    private final ScheduledExecutorService mScheduler =
            Executors.newSingleThreadScheduledExecutor(r -> {
                Thread t = new Thread(r, "OH-JobScheduler");
                t.setDaemon(true);
                return t;
            });

    private JobSchedulerAdapter() {
        AdapterLog.i(TAG, "instantiated (in-process JobService engine + OH WorkScheduler bridge)");
    }

    private static native boolean nativeStartWork(int jobId, String bundleName, String abilityName,
            int networkType, boolean requireCharging, boolean batteryNotLow, boolean storageNotLow,
            boolean deviceIdle, boolean periodic, long intervalMs, boolean persisted);

    private static native boolean nativeStopWork(int jobId, String bundleName, String abilityName,
            boolean needCancel);

    private static native String[] nativeObtainAllWorks();

    private static String nsKey(String namespace) {
        return namespace == null ? DEFAULT_NS : namespace;
    }

    private synchronized Map<Integer, JobRecord> bucket(String namespace, boolean create) {
        String k = nsKey(namespace);
        Map<Integer, JobRecord> b = mPending.get(k);
        if (b == null && create) {
            b = new LinkedHashMap<>();
            mPending.put(k, b);
        }
        return b;
    }

    private static void assignWorkId(JobWorkItem item, int workId) {
        try {
            Field f = JobWorkItem.class.getDeclaredField("mWorkId");
            f.setAccessible(true);
            f.setInt(item, workId);
        } catch (Throwable t) {
            AdapterLog.d(TAG, "assignWorkId reflection note: " + t);
        }
    }

    static String ohWorkKey(String bundleName, String abilityName) {
        return (bundleName != null ? bundleName : "")
                + "/" + (abilityName != null ? abilityName : "");
    }

    static boolean isOhWorkKeyRejected(String workKey) {
        synchronized (sNativeWorkSchedLock) {
            return sRejectedOhWorkKeys.contains(workKey);
        }
    }

    static boolean recordRejectedOhWorkKey(String workKey) {
        synchronized (sNativeWorkSchedLock) {
            if (sRejectedOhWorkKeys.contains(workKey)
                    || sRejectedOhWorkKeys.size() >= MAX_REJECTED_OH_WORK_KEYS) {
                return false;
            }
            return sRejectedOhWorkKeys.add(workKey);
        }
    }

    private int doSchedule(String namespace, JobInfo job, JobWorkItem enqueuedWork) {
        if (job == null || job.getService() == null) {
            return JobScheduler.RESULT_FAILURE;
        }
        ComponentName cn = job.getService();
        String bundleName = cn.getPackageName() != null ? cn.getPackageName() : "";
        String abilityName = cn.getClassName() != null ? cn.getClassName() : "";
        String workKey = ohWorkKey(bundleName, abilityName);

        // Best-effort mirror to OH WorkScheduler SA 1904 (OH only accepts OH
        // WorkSchedulerExtensionAbility classes; Android JobService classes are
        // executed by our in-process JobService engine below).
        // L3-BUG-01: Suppress repeated synchronous Binder IPCs once SA 1904 rejects a class.
        if (!isOhWorkKeyRejected(workKey)) {
            boolean ohOk = false;
            boolean threw = false;
            try {
                synchronized (sNativeWorkSchedLock) {
                    ohOk = nativeStartWork(job.getId(), bundleName, abilityName,
                            job.getNetworkType(),
                            job.isRequireCharging(),
                            job.isRequireBatteryNotLow(),
                            job.isRequireStorageNotLow(),
                            job.isRequireDeviceIdle(),
                            job.isPeriodic(),
                            job.isPeriodic() ? job.getIntervalMillis() : 0L,
                            job.isPersisted());
                }
            } catch (Throwable ignored) {
                threw = true;
            }
            if (!threw && !ohOk && recordRejectedOhWorkKey(workKey)) {
                AdapterLog.w(TAG, "OH WorkScheduler rejected " + workKey
                        + "; suppressing subsequent nativeStartWork mirror IPCs for this"
                        + " non-OH JobService class in this process");
            }
        }

        final String key = nsKey(namespace);
        final JobRecord rec;
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, true);
            JobRecord existing = b.get(job.getId());
            if (existing != null && enqueuedWork != null) {
                assignWorkId(enqueuedWork, mWorkIdSeq.getAndIncrement());
                existing.workQueue.addLast(enqueuedWork);
                if (existing.running || existing.future != null) {
                    AdapterLog.i(TAG, "enqueue appended work to existing jobId=" + job.getId());
                    return JobScheduler.RESULT_SUCCESS;
                }
                rec = existing;
            } else {
                if (existing != null) {
                    cancelRecordLocked(existing);
                }
                rec = new JobRecord(key, namespace, job);
                if (enqueuedWork != null) {
                    assignWorkId(enqueuedWork, mWorkIdSeq.getAndIncrement());
                    rec.workQueue.addLast(enqueuedWork);
                }
                b.put(job.getId(), rec);
            }
            long delayMs = computeInitialDelayMs(job);
            rec.future = mScheduler.schedule(() -> tryDispatchJob(rec), delayMs, TimeUnit.MILLISECONDS);
        }

        AdapterLog.i(TAG, "schedule ns=" + namespace + " jobId=" + job.getId()
                + " -> " + bundleName + "/" + abilityName
                + " minLatency=" + job.getMinLatencyMillis()
                + " deadline=" + job.getMaxExecutionDelayMillis()
                + " net=" + job.getNetworkType()
                + (enqueuedWork != null ? " +work" : ""));
        return JobScheduler.RESULT_SUCCESS;
    }

    private static long computeInitialDelayMs(JobInfo job) {
        if (job.isPeriodic()) {
            long interval = job.getIntervalMillis();
            return interval > 0 ? Math.min(interval, 60_000L) : 1000L;
        }
        long minLat = Math.max(0L, job.getMinLatencyMillis());
        // Add a small 25ms cushion when minimumLatency > 0 so elapsedRealtime
        // observed inside onStartJob is strictly >= minimumLatency.
        return minLat > 0 ? (minLat + 25L) : 0L;
    }

    private static Network resolveActiveNetwork() {
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
                if (cm != null) {
                    Network net = cm.getActiveNetwork();
                    if (net != null) return net;
                    Network[] all = cm.getAllNetworks();
                    if (all != null && all.length > 0) return all[0];
                }
            }
        } catch (SecurityException se) {
            if (!sNetPermWarned) {
                sNetPermWarned = true;
                AdapterLog.w(TAG, "resolveActiveNetwork permission denied (suppressed hereafter): " + se);
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolveActiveNetwork failed: " + t);
        }
        return null;
    }

    private void tryDispatchJob(final JobRecord rec) {
        final JobInfo job = rec.job;
        final boolean needsNetwork = job.getNetworkType() != JobInfo.NETWORK_TYPE_NONE;
        Network activeNet = needsNetwork ? resolveActiveNetwork() : null;
        final long now = SystemClock.elapsedRealtime();
        final long elapsed = now - rec.scheduledAtElapsedMs;
        final long deadline = job.getMaxExecutionDelayMillis();
        final boolean deadlineExpired = job.hasLateConstraint() && elapsed >= deadline;

        synchronized (this) {
            if (rec.cancelled) return;
            if (needsNetwork && activeNet == null && !deadlineExpired) {
                // Retry network check every 250ms until network is available or deadline hits.
                rec.future = mScheduler.schedule(() -> tryDispatchJob(rec), 250L, TimeUnit.MILLISECONDS);
                return;
            }
            rec.running = true;
            rec.future = null;
        }

        final Network finalNet = activeNet;
        new Handler(Looper.getMainLooper()).post(() -> executeJobOnMainThread(rec, finalNet, deadlineExpired));
    }

    private void executeJobOnMainThread(final JobRecord rec, final Network network,
            final boolean deadlineExpired) {
        synchronized (this) {
            if (rec.cancelled) return;
        }
        final JobInfo job = rec.job;
        final ComponentName cn = job.getService();
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            Application app = ActivityThread.currentApplication();
            if (app == null) {
                AdapterLog.w(TAG, "executeJob: currentApplication is null for " + cn);
                finishJobRecord(rec, false);
                return;
            }
            ClassLoader cl = app.getClassLoader();
            Class<?> cls = cl.loadClass(cn.getClassName());
            if (!JobService.class.isAssignableFrom(cls)) {
                AdapterLog.w(TAG, "executeJob: " + cn.getClassName() + " is not a JobService");
                finishJobRecord(rec, false);
                return;
            }
            JobService svc = (JobService) cls.getDeclaredConstructor().newInstance();
            // Attach real application context so getApplicationContext()/getSystemService() work.
            IBinder serviceToken = new Binder();
            svc.attach(app.getBaseContext(), at, cn.getClassName(), serviceToken, app, null);
            svc.onCreate();
            IBinder binder = svc.onBind(new Intent().setComponent(cn));
            IJobService jobSvc = IJobService.Stub.asInterface(binder);
            if (jobSvc == null) {
                AdapterLog.w(TAG, "executeJob: JobService.onBind returned null for " + cn);
                svc.onDestroy();
                finishJobRecord(rec, false);
                return;
            }

            IJobCallback.Stub callback = new JobCallbackImpl(rec);
            JobParameters params = new JobParameters(
                    callback,
                    rec.rawNamespace,
                    job.getId(),
                    job.getExtras(),
                    job.getTransientExtras(),
                    job.getClipData(),
                    job.getClipGrantFlags(),
                    deadlineExpired,
                    job.isExpedited(),
                    job.isUserInitiated(),
                    null /* triggeredContentUris */,
                    null /* triggeredContentAuthorities */,
                    network);

            synchronized (this) {
                if (rec.cancelled) {
                    svc.onDestroy();
                    return;
                }
                rec.serviceInstance = svc;
                rec.jobServiceBinder = jobSvc;
                rec.activeParams = params;
            }

            jobSvc.startJob(params);
            AdapterLog.i(TAG, "dispatched JobService.startJob jobId=" + job.getId()
                    + " cls=" + cn.getClassName() + " net=" + network);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "executeJob failed for jobId=" + job.getId() + " " + cn + ": " + t, t);
            finishJobRecord(rec, false);
        }
    }

    private final class JobCallbackImpl extends IJobCallback.Stub {
        private final JobRecord mRec;

        JobCallbackImpl(JobRecord rec) {
            mRec = rec;
        }

        @Override
        public void acknowledgeStartMessage(int jobId, boolean ongoing) {
            if (!ongoing) {
                finishJobRecord(mRec, false);
            }
        }

        @Override
        public void acknowledgeStopMessage(int jobId, boolean reschedule) {
            finishJobRecord(mRec, reschedule);
        }

        @Override
        public JobWorkItem dequeueWork(int jobId) {
            synchronized (JobSchedulerAdapter.this) {
                JobWorkItem item = mRec.workQueue.pollFirst();
                if (item != null) {
                    item.bumpDeliveryCount();
                    mRec.executingWork.put(item.getWorkId(), item);
                }
                return item;
            }
        }

        @Override
        public boolean completeWork(int jobId, int workId) {
            synchronized (JobSchedulerAdapter.this) {
                return mRec.executingWork.remove(workId) != null;
            }
        }

        @Override
        public void jobFinished(int jobId, boolean reschedule) {
            finishJobRecord(mRec, reschedule);
        }

        @Override
        public void updateEstimatedNetworkBytes(int jobId, JobWorkItem item,
                long downloadBytes, long uploadBytes) {
        }

        @Override
        public void updateTransferredNetworkBytes(int jobId, JobWorkItem item,
                long downloadBytes, long uploadBytes) {
        }

        @Override
        public void acknowledgeGetTransferredDownloadBytesMessage(int jobId, int workId,
                long transferredBytes) {
        }

        @Override
        public void acknowledgeGetTransferredUploadBytesMessage(int jobId, int workId,
                long transferredBytes) {
        }

        @Override
        public void setNotification(int jobId, int notificationId,
                android.app.Notification notification, int jobEndNotificationPolicy) {
        }

        @Override
        public void handleAbandonedJob(int jobId) {
            finishJobRecord(mRec, false);
        }
    }

    private void finishJobRecord(final JobRecord rec, final boolean reschedule) {
        final JobService svcToDestroy;
        synchronized (this) {
            Map<Integer, JobRecord> b = mPending.get(rec.namespaceKey);
            if (b != null && b.get(rec.job.getId()) == rec) {
                if (!reschedule && !rec.job.isPeriodic()) {
                    b.remove(rec.job.getId());
                }
            }
            rec.running = false;
            svcToDestroy = rec.serviceInstance;
            rec.serviceInstance = null;
            rec.jobServiceBinder = null;
            rec.activeParams = null;
            if ((reschedule || rec.job.isPeriodic()) && !rec.cancelled) {
                long backoff = rec.job.isPeriodic()
                        ? Math.max(15_000L, rec.job.getIntervalMillis())
                        : Math.max(10_000L, rec.job.getInitialBackoffMillis());
                rec.future = mScheduler.schedule(() -> tryDispatchJob(rec), backoff, TimeUnit.MILLISECONDS);
            }
        }
        if (svcToDestroy != null) {
            new Handler(Looper.getMainLooper()).post(() -> {
                try {
                    svcToDestroy.onDestroy();
                } catch (Throwable ignored) {
                }
            });
        }
    }

    private void cancelRecordLocked(JobRecord rec) {
        rec.cancelled = true;
        if (rec.future != null) {
            rec.future.cancel(false);
            rec.future = null;
        }
        final IJobService jobSvc = rec.jobServiceBinder;
        final JobParameters params = rec.activeParams;
        final JobService svc = rec.serviceInstance;
        rec.running = false;
        rec.serviceInstance = null;
        rec.jobServiceBinder = null;
        rec.activeParams = null;
        if (jobSvc != null && params != null) {
            new Handler(Looper.getMainLooper()).post(() -> {
                try {
                    jobSvc.stopJob(params);
                } catch (Throwable ignored) {
                }
                if (svc != null) {
                    try {
                        svc.onDestroy();
                    } catch (Throwable ignored) {
                    }
                }
            });
        }
    }

    private void doCancel(String namespace, int jobId) {
        JobRecord rec;
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, false);
            rec = b != null ? b.remove(jobId) : null;
            if (rec != null) {
                cancelRecordLocked(rec);
            }
        }
        String bundleName = "";
        String abilityName = "";
        if (rec != null && rec.job.getService() != null) {
            bundleName = rec.job.getService().getPackageName();
            abilityName = rec.job.getService().getClassName();
        }
        try {
            synchronized (sNativeWorkSchedLock) {
                nativeStopWork(jobId, bundleName, abilityName, true);
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "nativeStopWork failed: " + t);
        }
    }

    // =====================================================================
    // [BRIDGED] schedule / enqueue / cancel
    // =====================================================================

    @Override
    public int schedule(String namespace, JobInfo job) {
        return doSchedule(namespace, job, null);
    }

    @Override
    public int enqueue(String namespace, JobInfo job, JobWorkItem work) {
        return doSchedule(namespace, job, work);
    }

    @Override
    public int scheduleAsPackage(String namespace, JobInfo job, String packageName, int userId,
            String tag) {
        return doSchedule(namespace, job, null);
    }

    @Override
    public void cancel(String namespace, int jobId) {
        doCancel(namespace, jobId);
    }

    @Override
    public void cancelAll() {
        List<JobRecord> all = new ArrayList<>();
        synchronized (this) {
            for (Map<Integer, JobRecord> b : mPending.values()) {
                for (JobRecord r : b.values()) {
                    cancelRecordLocked(r);
                    all.add(r);
                }
                b.clear();
            }
        }
        for (JobRecord r : all) {
            String bn = r.job.getService() != null ? r.job.getService().getPackageName() : "";
            String an = r.job.getService() != null ? r.job.getService().getClassName() : "";
            try {
                synchronized (sNativeWorkSchedLock) {
                    nativeStopWork(r.job.getId(), bn, an, true);
                }
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public void cancelAllInNamespace(String namespace) {
        List<Integer> ids;
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, false);
            if (b == null) return;
            ids = new ArrayList<>(b.keySet());
        }
        for (Integer id : ids) {
            doCancel(namespace, id);
        }
    }

    // =====================================================================
    // [BRIDGED] pending-jobs queries
    // =====================================================================

    @Override
    public ParceledListSlice<JobInfo> getAllPendingJobsInNamespace(String namespace) {
        List<JobInfo> out = new ArrayList<>();
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, false);
            if (b != null) {
                for (JobRecord r : b.values()) {
                    out.add(r.job);
                }
            }
        }
        if (namespace == null) {
            reconcileWithOh(out);
        }
        return new ParceledListSlice<>(out);
    }

    private void reconcileWithOh(List<JobInfo> out) {
        String[] ohWorks;
        try {
            synchronized (sNativeWorkSchedLock) {
                ohWorks = nativeObtainAllWorks();
            }
        } catch (Throwable t) {
            return;
        }
        if (ohWorks == null) return;
        for (String tok : ohWorks) {
            if (tok == null) continue;
            int sep = tok.indexOf('\u0001');
            if (sep <= 0) continue;
            int id;
            try {
                id = Integer.parseInt(tok.substring(0, sep));
            } catch (NumberFormatException e) {
                continue;
            }
            boolean present = false;
            for (JobInfo j : out) {
                if (j.getId() == id) { present = true; break; }
            }
            if (present) continue;
            String ability = tok.substring(sep + 1);
            try {
                ComponentName cn = new ComponentName(
                        ActivityThread.currentPackageName(), ability);
                out.add(new JobInfo.Builder(id, cn).build());
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public Map<String, ParceledListSlice<JobInfo>> getAllPendingJobs() {
        Map<String, ParceledListSlice<JobInfo>> map = new HashMap<>();
        synchronized (this) {
            for (Map.Entry<String, Map<Integer, JobRecord>> e : mPending.entrySet()) {
                String ns = e.getKey();
                List<JobInfo> list = new ArrayList<>();
                for (JobRecord r : e.getValue().values()) {
                    list.add(r.job);
                }
                map.put(DEFAULT_NS.equals(ns) ? null : ns, new ParceledListSlice<>(list));
            }
        }
        return map;
    }

    @Override
    public JobInfo getPendingJob(String namespace, int jobId) {
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, false);
            JobRecord r = b != null ? b.get(jobId) : null;
            return r != null ? r.job : null;
        }
    }

    @Override
    public int getPendingJobReason(String namespace, int jobId) {
        synchronized (this) {
            Map<Integer, JobRecord> b = bucket(namespace, false);
            JobRecord r = b != null ? b.get(jobId) : null;
            if (r == null) {
                return JobScheduler.PENDING_JOB_REASON_INVALID_JOB_ID;
            }
            if (r.job.getMinLatencyMillis() > 0) {
                return JobScheduler.PENDING_JOB_REASON_CONSTRAINT_MINIMUM_LATENCY;
            }
            if (r.job.getNetworkType() != JobInfo.NETWORK_TYPE_NONE) {
                return JobScheduler.PENDING_JOB_REASON_CONSTRAINT_CONNECTIVITY;
            }
            return JobScheduler.PENDING_JOB_REASON_UNDEFINED;
        }
    }

    @Override
    public int[] getPendingJobReasons(String namespace, int jobId) {
        return new int[] { getPendingJobReason(namespace, jobId) };
    }

    @Override
    public List<android.app.job.PendingJobReasonsInfo> getPendingJobReasonsHistory(
            String namespace, int jobId) {
        return new ArrayList<>();
    }

    @Override
    public Map<String, android.os.ParcelDuration> getPendingJobReasonStats(String namespace,
            int jobId) {
        return new HashMap<>();
    }

    @Override
    public List<JobInfo> getStartedJobs() {
        List<JobInfo> out = new ArrayList<>();
        synchronized (this) {
            for (Map<Integer, JobRecord> b : mPending.values()) {
                for (JobRecord r : b.values()) {
                    if (r.running) out.add(r.job);
                }
            }
        }
        return out;
    }

    @Override
    public ParceledListSlice getAllJobSnapshots() {
        return new ParceledListSlice<>(new ArrayList<>());
    }

    @Override
    public boolean canRunUserInitiatedJobs(String packageName) {
        return false;
    }

    @Override
    public boolean hasRunUserInitiatedJobsPermission(String packageName, int userId) {
        return false;
    }

    @Override
    public void registerUserVisibleJobObserver(IUserVisibleJobObserver observer) {
    }

    @Override
    public void unregisterUserVisibleJobObserver(IUserVisibleJobObserver observer) {
    }

    @Override
    public void notePendingUserRequestedAppStop(String packageName, int userId, String debugReason) {
    }
}
