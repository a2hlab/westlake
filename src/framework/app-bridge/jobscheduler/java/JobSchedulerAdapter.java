/*
 * JobSchedulerAdapter.java
 *
 * IJobScheduler adapter: routes Android JobScheduler ("jobscheduler" service)
 * calls to the OpenHarmony WorkScheduler service (SA WORK_SCHEDULE_SERVICE_ID
 * = 1904) via the liboh_adapter_bridge.so JNI backend.
 *
 * Installed via OHServiceManager.lookupAdapter("jobscheduler") so that
 * ServiceManager.getServiceOrThrow("jobscheduler") -- called by the real AOSP
 * JobSchedulerFrameworkInitializer.registerServiceWrappers() fetcher
 * (registerContextAwareService -> getServiceOrThrow, SystemServiceRegistry.java
 * :1857-1873) -- returns a non-null IJobScheduler binder.  Without an adapter
 * the binder is null and JobSchedulerImpl.getAllPendingJobs()
 * (JobSchedulerImpl.java:131-137) crashes with an NPE at app startup
 * (org.fossify.gallery).
 *
 * Design: doc/design/sub-service/JobScheduler_Adapter_design.html
 *
 * No-Stub note (Phase 1):
 *  - schedule/cancel/getAllPendingJobs are REAL bridges: schedule registers a
 *    WorkInfo with OH WorkScheduler (nativeStartWork), cancel removes it
 *    (nativeStopWork), getAllPendingJobs reflects the real pending set (the
 *    in-process registry, reconciled with OH ObtainAllWorks for the default
 *    namespace).  An app that scheduled nothing gets a real empty list.
 *  - The deep execution-model gap (OH runs a WorkSchedulerExtensionAbility,
 *    Android runs a JobService component) is documented in the design doc §5
 *    and deferred to Phase 2 -- we do NOT fake job execution here.  Methods
 *    that depend on execution (getStartedJobs / getAllJobSnapshots /
 *    canRunUserInitiatedJobs / observers) return honest Phase-1 values, tagged
 *    [DEFERRED], not fabricated success.
 *
 * Mirrors the UserManagerAdapter ("user") A-class precedent
 * (framework/user/java/UserManagerAdapter.java).
 */
package adapter.jobscheduler;

import android.app.job.IJobScheduler;
import android.app.job.IUserVisibleJobObserver;
import android.app.job.JobInfo;
import android.app.job.JobWorkItem;
import android.content.ComponentName;
import android.content.pm.ParceledListSlice;
import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class JobSchedulerAdapter extends IJobScheduler.Stub implements IJobScheduler {

    private static final String TAG = "OH_JobSchedAdapter";

    // Method classification -- one vocabulary across every Framework-service
    // adapter (adapter.core.AdapterLog, design doc §4.3).  The tags already used
    // as section comments in this file now have a runtime counterpart, so an
    // inventory pass can answer "what is actually bridged" from a log as well as
    // from the source.
    private static void logBridged(String m)  { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m)  { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m)  { AdapterLog.noEquiv(TAG, m); }
    private static void logDeferred(String m) { AdapterLog.deferred(TAG, m); }
    private static SecurityException systemOnly(String m) {
        return AdapterLog.systemOnly(TAG, m);
    }

    /** Internal key for the default (null) namespace. */
    private static final String DEFAULT_NS = "";

    /**
     * L3-BUG-01: Bounded per-process negative cache of (bundleName + "/" + abilityName)
     * keys rejected by OH WorkScheduler SA 1904 (which only accepts OH
     * WorkSchedulerExtensionAbility classes and rejects Android JobService
     * classes with ret=970000503).
     */
    static final int MAX_REJECTED_OH_WORK_KEYS = 256;
    private static final Object sNativeWorkSchedLock = new Object();
    private static final Set<String> sRejectedOhWorkKeys = new HashSet<>();

    private static volatile JobSchedulerAdapter sInstance;

    /** Reflectively invoked by OHServiceManager.getAdapterBinder(). */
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

    /**
     * In-process pending-jobs registry: namespace -> (jobId -> JobInfo).
     * This is REAL bookkeeping of what the app scheduled through us in this
     * process run and is the authoritative, full-fidelity source for
     * getAllPendingJobs / getPendingJob.  OH WorkScheduler holds the
     * cross-process/persisted mirror (reconciled in getAllPendingJobsInNamespace).
     */
    private final Map<String, Map<Integer, JobInfo>> mPending = new HashMap<>();

    private JobSchedulerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"jobscheduler\" -> OH WorkScheduler SA 1904; Phase 1)");
    }

    // =====================================================================
    // native bridge (liboh_adapter_bridge.so, runs in app process / app uid)
    // OH WorkScheduler client: WorkSchedulerSrvClient::{StartWork,StopWork,
    // ObtainAllWorks}.  See framework/jobscheduler/jni/oh_work_scheduler_client.cpp.
    // networkType is the ANDROID JobInfo.NETWORK_TYPE_* value; the C++ side maps
    // it to OH WorkCondition::Network.
    // =====================================================================
    private static native boolean nativeStartWork(int jobId, String bundleName, String abilityName,
            int networkType, boolean requireCharging, boolean batteryNotLow, boolean storageNotLow,
            boolean deviceIdle, boolean periodic, long intervalMs, boolean persisted);

    private static native boolean nativeStopWork(int jobId, String bundleName, String abilityName,
            boolean needCancel);

    /** Returns "jobId\u0001abilityName" tokens for works pending in OH for this app. */
    private static native String[] nativeObtainAllWorks();

    // =====================================================================
    // helpers
    // =====================================================================

    private static String nsKey(String namespace) {
        return namespace == null ? DEFAULT_NS : namespace;
    }

    private synchronized Map<Integer, JobInfo> bucket(String namespace, boolean create) {
        String k = nsKey(namespace);
        Map<Integer, JobInfo> b = mPending.get(k);
        if (b == null && create) {
            b = new LinkedHashMap<>();
            mPending.put(k, b);
        }
        return b;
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

    /**
     * Record an OH WorkScheduler rejection for {@code workKey} if not already
     * cached and within {@link #MAX_REJECTED_OH_WORK_KEYS}.
     *
     * @return {@code true} if {@code workKey} was newly inserted (caller logs once).
     */
    static boolean recordRejectedOhWorkKey(String workKey) {
        synchronized (sNativeWorkSchedLock) {
            if (sRejectedOhWorkKeys.contains(workKey)
                    || sRejectedOhWorkKeys.size() >= MAX_REJECTED_OH_WORK_KEYS) {
                return false;
            }
            return sRejectedOhWorkKeys.add(workKey);
        }
    }

    /**
     * Register a job with OH WorkScheduler + record it in the pending registry.
     * Returns RESULT_SUCCESS/RESULT_FAILURE (JobScheduler constants).
     */
    private int doSchedule(String namespace, JobInfo job) {
        if (job == null) return android.app.job.JobScheduler.RESULT_FAILURE;
        ComponentName cn = job.getService();
        String bundleName = (cn != null && cn.getPackageName() != null) ? cn.getPackageName() : "";
        String abilityName = (cn != null && cn.getClassName() != null) ? cn.getClassName() : "";
        String workKey = ohWorkKey(bundleName, abilityName);
        boolean ok;
        if (isOhWorkKeyRejected(workKey)) {
            ok = false;
        } else {
            try {
                ok = nativeStartWork(job.getId(), bundleName, abilityName,
                        job.getNetworkType(),
                        job.isRequireCharging(),
                        job.isRequireBatteryNotLow(),
                        job.isRequireStorageNotLow(),
                        job.isRequireDeviceIdle(),
                        job.isPeriodic(),
                        job.isPeriodic() ? job.getIntervalMillis() : 0L,
                        job.isPersisted());
            } catch (Throwable t) {
                // No-Stub rule (2026-08-07): a schedule that never reached OH
                // WorkScheduler must NOT report success — the old
                // "registry-only fallback + RESULT_SUCCESS" told the app its job
                // was scheduled while nothing would ever run it.  Fail loud.
                AdapterLog.e(TAG, "nativeStartWork unavailable (workschedclient shim not"
                        + " staged) — schedule FAILS loudly: " + t);
                return android.app.job.JobScheduler.RESULT_FAILURE;
            }
            if (!ok && recordRejectedOhWorkKey(workKey)) {
                AdapterLog.w(TAG, "OH WorkScheduler rejected " + workKey
                        + "; suppressing subsequent nativeStartWork mirror IPCs for this"
                        + " non-OH JobService class in this process");
            }
        }
        bucket(namespace, true).put(job.getId(), job);
        AdapterLog.i(TAG, "schedule ns=" + namespace + " jobId=" + job.getId()
                + " -> " + workKey + " ok=" + ok);
        return ok ? android.app.job.JobScheduler.RESULT_SUCCESS
                  : android.app.job.JobScheduler.RESULT_FAILURE;
    }

    private void doCancel(String namespace, int jobId) {
        Map<Integer, JobInfo> b = bucket(namespace, false);
        JobInfo job = b != null ? b.remove(jobId) : null;
        String bundleName = "";
        String abilityName = "";
        if (job != null && job.getService() != null) {
            bundleName = job.getService().getPackageName();
            abilityName = job.getService().getClassName();
        }
        try {
            nativeStopWork(jobId, bundleName, abilityName, true);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "nativeStopWork failed: " + t);
        }
    }

    // =====================================================================
    // [BRIDGED] Phase 1 -- schedule / cancel (real OH WorkScheduler registration)
    // =====================================================================

    @Override
    public int schedule(String namespace, JobInfo job) {
        return doSchedule(namespace, job);
    }

    @Override
    public int enqueue(String namespace, JobInfo job, JobWorkItem work) {
        // Phase 1: the JobWorkItem work-queue is not yet modeled on the OH side
        // (Phase 3); we register the job itself so query/cancel stay correct.
        return doSchedule(namespace, job);
    }

    @Override
    public int scheduleAsPackage(String namespace, JobInfo job, String packageName, int userId,
            String tag) {
        // Phase 1: single-user device; on-behalf-of scheduling collapses to a
        // normal schedule (packageName/userId nuance deferred to Phase 3).
        return doSchedule(namespace, job);
    }

    @Override
    public void cancel(String namespace, int jobId) {
        doCancel(namespace, jobId);
    }

    @Override
    public void cancelAll() {
        synchronized (this) {
            for (Map<Integer, JobInfo> b : mPending.values()) {
                for (Integer id : new ArrayList<>(b.keySet())) {
                    JobInfo job = b.get(id);
                    String bn = "", an = "";
                    if (job != null && job.getService() != null) {
                        bn = job.getService().getPackageName();
                        an = job.getService().getClassName();
                    }
                    try {
                        nativeStopWork(id, bn, an, true);
                    } catch (Throwable t) {
                        AdapterLog.w(TAG, "nativeStopWork failed: " + t);
                    }
                }
                b.clear();
            }
        }
    }

    @Override
    public void cancelAllInNamespace(String namespace) {
        Map<Integer, JobInfo> b = bucket(namespace, false);
        if (b == null) return;
        for (Integer id : new ArrayList<>(b.keySet())) {
            doCancel(namespace, id);
        }
    }

    // =====================================================================
    // [BRIDGED] Phase 1 -- pending-jobs queries (real registry + OH reconcile)
    // =====================================================================

    @Override
    public ParceledListSlice<JobInfo> getAllPendingJobsInNamespace(String namespace) {
        List<JobInfo> out = new ArrayList<>();
        synchronized (this) {
            Map<Integer, JobInfo> b = bucket(namespace, false);
            if (b != null) out.addAll(b.values());
        }
        // Reconcile the default namespace with OH's persisted/cross-process set
        // so pending works from a previous run surface too.  Named namespaces
        // are an Android-only concept (OH has none) and stay registry-only to
        // avoid mis-attribution.
        if (namespace == null) {
            reconcileWithOh(out);
        }
        return new ParceledListSlice<>(out);
    }

    /** Add OH-side pending works (by workId) not already present in {@code out}. */
    private void reconcileWithOh(List<JobInfo> out) {
        String[] ohWorks;
        try {
            ohWorks = nativeObtainAllWorks();
        } catch (Throwable t) {
            return; // native unavailable -> registry-only, still honest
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
                // Reconstruct a minimal JobInfo from the real OH WorkInfo.  The
                // component package is the app's own; the ability name is the OH
                // WorkInfo.abilityName (= the original JobService class name).
                ComponentName cn = new ComponentName(
                        android.app.ActivityThread.currentPackageName(), ability);
                out.add(new JobInfo.Builder(id, cn).build());
            } catch (Throwable t) {
                AdapterLog.w(TAG, "reconcile: cannot rebuild JobInfo id=" + id + ": " + t);
            }
        }
    }

    @Override
    public Map<String, ParceledListSlice<JobInfo>> getAllPendingJobs() {
        Map<String, ParceledListSlice<JobInfo>> map = new HashMap<>();
        synchronized (this) {
            for (Map.Entry<String, Map<Integer, JobInfo>> e : mPending.entrySet()) {
                String ns = e.getKey();
                List<JobInfo> list = new ArrayList<>(e.getValue().values());
                map.put(DEFAULT_NS.equals(ns) ? null : ns, new ParceledListSlice<>(list));
            }
        }
        return map;
    }

    @Override
    public JobInfo getPendingJob(String namespace, int jobId) {
        synchronized (this) {
            Map<Integer, JobInfo> b = bucket(namespace, false);
            return b != null ? b.get(jobId) : null;
        }
    }

    @Override
    public int getPendingJobReason(String namespace, int jobId) {
        synchronized (this) {
            Map<Integer, JobInfo> b = bucket(namespace, false);
            boolean known = b != null && b.containsKey(jobId);
            // Known -> pending for an undefined reason (no execution engine in
            // Phase 1); unknown -> invalid job id.  Both are honest constants.
            return known
                    ? android.app.job.JobScheduler.PENDING_JOB_REASON_UNDEFINED
                    : android.app.job.JobScheduler.PENDING_JOB_REASON_INVALID_JOB_ID;
        }
    }

    /**
     * AOSP 17 public JobScheduler.getPendingJobReasons.  JobSchedulerService
     * itself answers getPendingJobReason as getPendingJobReasons(...)[0]; this
     * is the same judgement as above, as a one-element array.
     */
    @Override
    public int[] getPendingJobReasons(String namespace, int jobId) {
        return new int[] { getPendingJobReason(namespace, jobId) };
    }

    /** [DEFERRED] No execution engine yet, so no pending-reason history. */
    @Override
    public List<android.app.job.PendingJobReasonsInfo> getPendingJobReasonsHistory(
            String namespace, int jobId) {
        logDeferred("getPendingJobReasonsHistory -- no JobService execution engine yet");
        return new ArrayList<>();
    }

    /** [DEFERRED] No execution engine yet, so no pending-reason durations. */
    @Override
    public Map<String, android.os.ParcelDuration> getPendingJobReasonStats(String namespace,
            int jobId) {
        logDeferred("getPendingJobReasonStats -- no JobService execution engine yet");
        return new HashMap<>();
    }

    // =====================================================================
    // [DEFERRED] Phase 2+ -- depend on the JobService execution engine, which
    // is not bridged yet (design §5).  Honest Phase-1 values, not fake success.
    // =====================================================================

    @Override
    public List<JobInfo> getStartedJobs() {
        // No execution engine yet -> nothing is running.  Real Phase-1 value.
        logDeferred("getStartedJobs -- no JobService execution engine yet");
        return new ArrayList<>();
    }

    @Override
    public ParceledListSlice getAllJobSnapshots() {
        logDeferred("getAllJobSnapshots -- no JobService execution engine yet");
        return new ParceledListSlice<>(new ArrayList<>());
    }

    @Override
    public boolean canRunUserInitiatedJobs(String packageName) {
        // User-initiated job execution is not supported in Phase 1.
        logDeferred("canRunUserInitiatedJobs(" + packageName + ")");
        return false;
    }

    @Override
    public boolean hasRunUserInitiatedJobsPermission(String packageName, int userId) {
        return false;
    }

    @Override
    public void registerUserVisibleJobObserver(IUserVisibleJobObserver observer) {
        // No user-visible (foreground) job execution in Phase 1 -> no events.
        logDeferred("registerUserVisibleJobObserver -- no execution engine, no events");
    }

    @Override
    public void unregisterUserVisibleJobObserver(IUserVisibleJobObserver observer) {
        // no-op (paired with registerUserVisibleJobObserver)
    }

    @Override
    public void notePendingUserRequestedAppStop(String packageName, int userId, String debugReason) {
        // no-op: app-stop bookkeeping is a JobScheduler-internal signal.
    }
}
