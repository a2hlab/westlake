#!/usr/bin/env python3
"""Host Java unit + mutation test for L3-BUG-01: JobSchedulerAdapter OH WorkScheduler mirror backoff.

Compiles the real production src/framework/app-bridge/jobscheduler/java/JobSchedulerAdapter.java
in two stages on the host JDK:
  Stage A: compiles the exact unmodified JobSchedulerAdapter.java with javac --release 17 -Xlint:all -Werror.
  Stage B: replaces only the three `private static native` declarations in a temp copy with delegations
           to a package-private FakeOhWorkBackend so the real doSchedule / schedule / enqueue /
           scheduleAsPackage / cancel / cancelAll / getAllPendingJobs / getAllPendingJobsInNamespace /
           getPendingJob code executes end-to-end.

Behavioral coverage:
  T1. First schedule for rejected Android JobService invokes nativeStartWork once, logs one warning,
      caches bundleName/abilityName, and 200 subsequent reschedules invoke nativeStartWork 0 more times
      while still recording every job in the in-process pending registry.
  T2. Successful OH WorkSchedulerExtensionAbility (nativeStartWork returns true) is never cached/suppressed.
  T3. Distinct abilities in the same bundle and identical abilities in distinct bundles are tracked
      independently (key = bundleName + "/" + abilityName).
  T4. Throwable from nativeStartWork fails loud (RESULT_FAILURE), does not mutate mPending, and does
      not poison the negative cache.
  T5. enqueue / scheduleAsPackage / cancel / cancelAll / cancelAllInNamespace / getAllPendingJobs /
      getAllPendingJobsInNamespace / getPendingJob / null JobInfo / OH reconcile behavior preserved.
  T6. Bounded negative cache cap (MAX_REJECTED_OH_WORK_KEYS == 256) prevents unbounded set growth and
      never emits misleading suppression warnings past capacity.
  T7. Multi-threaded contention on first rejection logs once with zero ConcurrentModificationException.
  T8. Null ComponentName handled safely without NPE.

--selftest-mutations applies surgical mutations to a copy of JobSchedulerAdapter.java; all must be killed.

Run: python3 tool/tests/host_jobscheduler_mirror_backoff_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:
    mutanchors = None

NAME = "host_jobscheduler_mirror_backoff_test"
ROOT = Path(__file__).resolve().parents[2]
ADAPTER = "src/framework/app-bridge/jobscheduler/java/JobSchedulerAdapter.java"

STUBS = {
    "android/app/job/IJobScheduler.java": """
package android.app.job;

import android.content.pm.ParceledListSlice;
import android.os.ParcelDuration;
import java.util.List;
import java.util.Map;

public interface IJobScheduler {
    int schedule(String namespace, JobInfo job);
    int enqueue(String namespace, JobInfo job, JobWorkItem work);
    int scheduleAsPackage(String namespace, JobInfo job, String packageName, int userId, String tag);
    void cancel(String namespace, int jobId);
    void cancelAll();
    void cancelAllInNamespace(String namespace);
    ParceledListSlice<JobInfo> getAllPendingJobsInNamespace(String namespace);
    Map<String, ParceledListSlice<JobInfo>> getAllPendingJobs();
    JobInfo getPendingJob(String namespace, int jobId);
    int getPendingJobReason(String namespace, int jobId);
    int[] getPendingJobReasons(String namespace, int jobId);
    List<PendingJobReasonsInfo> getPendingJobReasonsHistory(String namespace, int jobId);
    Map<String, ParcelDuration> getPendingJobReasonStats(String namespace, int jobId);
    List<JobInfo> getStartedJobs();
    @SuppressWarnings("rawtypes")
    ParceledListSlice getAllJobSnapshots();
    boolean canRunUserInitiatedJobs(String packageName);
    boolean hasRunUserInitiatedJobsPermission(String packageName, int userId);
    void registerUserVisibleJobObserver(IUserVisibleJobObserver observer);
    void unregisterUserVisibleJobObserver(IUserVisibleJobObserver observer);
    void notePendingUserRequestedAppStop(String packageName, int userId, String debugReason);

    abstract class Stub implements IJobScheduler {}
}
""",
    "android/app/job/IUserVisibleJobObserver.java": """
package android.app.job;

public interface IUserVisibleJobObserver {}
""",
    "android/app/job/JobWorkItem.java": """
package android.app.job;

public class JobWorkItem {}
""",
    "android/app/job/PendingJobReasonsInfo.java": """
package android.app.job;

public class PendingJobReasonsInfo {}
""",
    "android/os/ParcelDuration.java": """
package android.os;

public class ParcelDuration {}
""",
    "android/app/job/JobScheduler.java": """
package android.app.job;

public abstract class JobScheduler {
    public static final int RESULT_FAILURE = 0;
    public static final int RESULT_SUCCESS = 1;
    public static final int PENDING_JOB_REASON_UNDEFINED = 0;
    public static final int PENDING_JOB_REASON_INVALID_JOB_ID = -2;
}
""",
    "android/content/ComponentName.java": """
package android.content;

public final class ComponentName {
    private final String pkg;
    private final String cls;

    public ComponentName(String pkg, String cls) {
        this.pkg = pkg;
        this.cls = cls;
    }

    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}
""",
    "android/app/job/JobInfo.java": """
package android.app.job;

import android.content.ComponentName;

public class JobInfo {
    private final int id;
    private final ComponentName service;
    private final int networkType;
    private final boolean requireCharging;
    private final boolean requireBatteryNotLow;
    private final boolean requireStorageNotLow;
    private final boolean requireDeviceIdle;
    private final boolean periodic;
    private final long intervalMillis;
    private final boolean persisted;

    private JobInfo(Builder b) {
        this.id = b.id;
        this.service = b.service;
        this.networkType = b.networkType;
        this.requireCharging = b.requireCharging;
        this.requireBatteryNotLow = b.requireBatteryNotLow;
        this.requireStorageNotLow = b.requireStorageNotLow;
        this.requireDeviceIdle = b.requireDeviceIdle;
        this.periodic = b.periodic;
        this.intervalMillis = b.intervalMillis;
        this.persisted = b.persisted;
    }

    public int getId() { return id; }
    public ComponentName getService() { return service; }
    public int getNetworkType() { return networkType; }
    public boolean isRequireCharging() { return requireCharging; }
    public boolean isRequireBatteryNotLow() { return requireBatteryNotLow; }
    public boolean isRequireStorageNotLow() { return requireStorageNotLow; }
    public boolean isRequireDeviceIdle() { return requireDeviceIdle; }
    public boolean isPeriodic() { return periodic; }
    public long getIntervalMillis() { return intervalMillis; }
    public boolean isPersisted() { return persisted; }

    public static final class Builder {
        private final int id;
        private final ComponentName service;
        private int networkType;
        private boolean requireCharging;
        private boolean requireBatteryNotLow;
        private boolean requireStorageNotLow;
        private boolean requireDeviceIdle;
        private boolean periodic;
        private long intervalMillis;
        private boolean persisted;

        public Builder(int id, ComponentName service) {
            this.id = id;
            this.service = service;
        }

        public JobInfo build() { return new JobInfo(this); }
    }
}
""",
    "android/content/pm/ParceledListSlice.java": """
package android.content.pm;

import java.util.ArrayList;
import java.util.List;

public class ParceledListSlice<T> {
    private final List<T> list;

    public ParceledListSlice(List<T> list) {
        this.list = new ArrayList<>(list);
    }

    public List<T> getList() { return list; }
}
""",
    "android/app/ActivityThread.java": """
package android.app;

public final class ActivityThread {
    public static String pkg = "com.example.host";
    public static String currentPackageName() { return pkg; }
}
""",
    "adapter/core/AdapterLog.java": """
package adapter.core;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class AdapterLog {
    public static final List<String> warns = Collections.synchronizedList(new ArrayList<>());
    public static final List<String> infos = Collections.synchronizedList(new ArrayList<>());
    public static final List<String> errors = Collections.synchronizedList(new ArrayList<>());

    public static void reset() {
        warns.clear();
        infos.clear();
        errors.clear();
    }

    public static void i(String tag, String msg) { infos.add(tag + ": " + msg); }
    public static void w(String tag, String msg) { warns.add(tag + ": " + msg); }
    public static void e(String tag, String msg) { errors.add(tag + ": " + msg); }
    public static void bridged(String tag, String m) {}
    public static void partial(String tag, String m) {}
    public static void noEquiv(String tag, String m) {}
    public static void deferred(String tag, String m) {}
    public static SecurityException systemOnly(String tag, String m) {
        return new SecurityException(tag + ": " + m);
    }
}
""",
}

FAKE_BACKEND = """
package adapter.jobscheduler;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

final class FakeOhWorkBackend {
    static final AtomicInteger startCalls = new AtomicInteger();
    static final AtomicInteger stopCalls = new AtomicInteger();
    static final Set<String> acceptedKeys = ConcurrentHashMap.newKeySet();
    static volatile Throwable startThrow = null;
    static volatile String[] obtainWorks = new String[0];

    static void reset() {
        startCalls.set(0);
        stopCalls.set(0);
        acceptedKeys.clear();
        startThrow = null;
        obtainWorks = new String[0];
    }

    static boolean startWork(int jobId, String bundleName, String abilityName,
            int networkType, boolean requireCharging, boolean batteryNotLow,
            boolean storageNotLow, boolean deviceIdle, boolean periodic,
            long intervalMs, boolean persisted) {
        startCalls.incrementAndGet();
        Throwable t = startThrow;
        if (t != null) {
            if (t instanceof Error) throw (Error) t;
            if (t instanceof RuntimeException) throw (RuntimeException) t;
            throw new RuntimeException(t);
        }
        String key = (bundleName != null ? bundleName : "") + "/"
                + (abilityName != null ? abilityName : "");
        return acceptedKeys.contains(key);
    }

    static boolean stopWork(int jobId, String bundleName, String abilityName, boolean needCancel) {
        stopCalls.incrementAndGet();
        return true;
    }

    static String[] obtainAllWorks() {
        return obtainWorks;
    }
}
"""

TEST_DRIVER = """
package adapter.jobscheduler;

import adapter.core.AdapterLog;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.app.job.JobWorkItem;
import android.content.ComponentName;
import android.content.pm.ParceledListSlice;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicReference;

public final class JobSchedulerBackoffHostTest {
    private static int checks = 0;
    private static int fails = 0;

    private static void check(boolean ok, String msg) {
        checks++;
        if (!ok) {
            fails++;
            System.out.println("FAIL: " + msg);
        }
    }

    @SuppressWarnings("unchecked")
    private static Set<String> rejectedSet() throws Exception {
        Field f = JobSchedulerAdapter.class.getDeclaredField("sRejectedOhWorkKeys");
        f.setAccessible(true);
        return (Set<String>) f.get(null);
    }

    private static void clearRejectedSet() throws Exception {
        Field lockField = JobSchedulerAdapter.class.getDeclaredField("sNativeWorkSchedLock");
        lockField.setAccessible(true);
        Object lock = lockField.get(null);
        synchronized (lock) {
            rejectedSet().clear();
        }
    }

    private static JobInfo job(int id, String pkg, String cls) {
        return new JobInfo.Builder(id, new ComponentName(pkg, cls)).build();
    }

    public static void main(String[] args) throws Exception {
        JobSchedulerAdapter adapter = JobSchedulerAdapter.getInstance();

        // T1: Rejected Android JobService invokes nativeStartWork once; 200 reschedules invoke 0 more times.
        clearRejectedSet();
        FakeOhWorkBackend.reset();
        AdapterLog.reset();
        adapter.cancelAll();

        String mapsPkg = "com.example.maps";
        String wmSvc = "androidx.work.impl.background.systemjob.SystemJobService";
        int r0 = adapter.schedule(null, job(1, mapsPkg, wmSvc));
        check(r0 == JobScheduler.RESULT_FAILURE, "T1: first rejected schedule returns RESULT_FAILURE");
        check(FakeOhWorkBackend.startCalls.get() == 1,
                "T1: first call invokes nativeStartWork once (got " + FakeOhWorkBackend.startCalls.get() + ")");
        check(AdapterLog.warns.size() == 1,
                "T1: first rejection logs one warning (got " + AdapterLog.warns.size() + ")");
        check(JobSchedulerAdapter.isOhWorkKeyRejected(mapsPkg + "/" + wmSvc),
                "T1: rejected key recorded in negative cache");

        for (int i = 2; i <= 201; i++) {
            int ri = (i % 3 == 0)
                    ? adapter.enqueue(null, job(i, mapsPkg, wmSvc), new JobWorkItem())
                    : (i % 3 == 1)
                        ? adapter.scheduleAsPackage(null, job(i, mapsPkg, wmSvc), mapsPkg, 0, null)
                        : adapter.schedule(null, job(i, mapsPkg, wmSvc));
            if (ri != JobScheduler.RESULT_FAILURE) {
                check(false, "T1: suppressed call #" + i + " returned " + ri);
                break;
            }
        }
        check(FakeOhWorkBackend.startCalls.get() == 1,
                "T1: 200 subsequent reschedules invoke nativeStartWork 0 additional times (total="
                        + FakeOhWorkBackend.startCalls.get() + ")");
        check(AdapterLog.warns.size() == 1,
                "T1: no repeat warnings on suppressed calls (got " + AdapterLog.warns.size() + ")");
        ParceledListSlice<JobInfo> pendingT1 = adapter.getAllPendingJobsInNamespace(null);
        check(pendingT1.getList().size() == 201,
                "T1: all 201 jobs still tracked in in-process pending registry (got "
                        + pendingT1.getList().size() + ")");
        check(adapter.getPendingJob(null, 201) != null,
                "T1: latest suppressed job retrievable via getPendingJob");

        // T2: Successful OH WorkSchedulerExtensionAbility is NOT cached or suppressed.
        String ohPkg = "com.example.ohapp";
        String ohExt = "com.example.ohapp.SyncWorkExtension";
        FakeOhWorkBackend.acceptedKeys.add(ohPkg + "/" + ohExt);
        int beforeT2 = FakeOhWorkBackend.startCalls.get();
        int warnsBeforeT2 = AdapterLog.warns.size();
        for (int i = 0; i < 5; i++) {
            int rs = adapter.schedule("ohns", job(300 + i, ohPkg, ohExt));
            check(rs == JobScheduler.RESULT_SUCCESS, "T2: OH ability schedule #" + i + " returns RESULT_SUCCESS");
        }
        check(FakeOhWorkBackend.startCalls.get() - beforeT2 == 5,
                "T2: successful OH ability invokes nativeStartWork every time (got "
                        + (FakeOhWorkBackend.startCalls.get() - beforeT2) + ")");
        check(AdapterLog.warns.size() == warnsBeforeT2, "T2: no warning logged for OH ability");
        check(!JobSchedulerAdapter.isOhWorkKeyRejected(ohPkg + "/" + ohExt),
                "T2: successful OH ability is not in rejected cache");

        // T3: Distinct abilities & distinct bundles are tracked independently.
        int beforeT3 = FakeOhWorkBackend.startCalls.get();
        adapter.schedule(null, job(401, mapsPkg, "com.example.maps.OtherJobService"));
        check(FakeOhWorkBackend.startCalls.get() - beforeT3 == 1,
                "T3: same bundle + different ability invokes nativeStartWork once");
        adapter.schedule(null, job(402, mapsPkg, "com.example.maps.OtherJobService"));
        check(FakeOhWorkBackend.startCalls.get() - beforeT3 == 1,
                "T3: same bundle + different ability suppressed on 2nd call");

        adapter.schedule(null, job(403, "com.other.game", wmSvc));
        check(FakeOhWorkBackend.startCalls.get() - beforeT3 == 2,
                "T3: different bundle + same ability invokes nativeStartWork once");
        adapter.schedule(null, job(404, "com.other.game", wmSvc));
        check(FakeOhWorkBackend.startCalls.get() - beforeT3 == 2,
                "T3: different bundle + same ability suppressed on 2nd call");

        // T4: Linkage/Throwable from nativeStartWork fails loud and is NOT cached as OH rejection.
        String linkPkg = "com.example.linktest";
        String linkCls = "com.example.linktest.Svc";
        FakeOhWorkBackend.startThrow = new UnsatisfiedLinkError("shim missing");
        int beforeT4 = FakeOhWorkBackend.startCalls.get();
        int rThrow = adapter.schedule("linkns", job(501, linkPkg, linkCls));
        check(rThrow == JobScheduler.RESULT_FAILURE, "T4: Throwable returns RESULT_FAILURE");
        check(adapter.getPendingJob("linkns", 501) == null,
                "T4: Throwable does not add job to mPending");
        check(!JobSchedulerAdapter.isOhWorkKeyRejected(linkPkg + "/" + linkCls),
                "T4: Throwable does not poison rejected cache");
        FakeOhWorkBackend.startThrow = null;
        FakeOhWorkBackend.acceptedKeys.add(linkPkg + "/" + linkCls);
        int rRecover = adapter.schedule("linkns", job(501, linkPkg, linkCls));
        check(rRecover == JobScheduler.RESULT_SUCCESS,
                "T4: once native backend available, uncached key succeeds");
        check(FakeOhWorkBackend.startCalls.get() - beforeT4 == 2,
                "T4: nativeStartWork called on both throw and retry");

        // T5: Preserves enqueue, cancel, cancelAllInNamespace, cancelAll, getAllPendingJobs, reconcile, null job.
        check(adapter.schedule(null, null) == JobScheduler.RESULT_FAILURE, "T5: null JobInfo returns RESULT_FAILURE");
        adapter.cancelAll();
        FakeOhWorkBackend.stopCalls.set(0);
        adapter.enqueue("nsA", job(601, mapsPkg, wmSvc), new JobWorkItem());
        adapter.schedule("nsB", job(602, ohPkg, ohExt));
        Map<String, ParceledListSlice<JobInfo>> allMap = adapter.getAllPendingJobs();
        check(allMap.containsKey("nsA") && allMap.get("nsA").getList().size() == 1,
                "T5: getAllPendingJobs contains nsA job");
        check(allMap.containsKey("nsB") && allMap.get("nsB").getList().size() == 1,
                "T5: getAllPendingJobs contains nsB job");
        adapter.cancel("nsA", 601);
        check(adapter.getPendingJob("nsA", 601) == null && FakeOhWorkBackend.stopCalls.get() == 1,
                "T5: cancel removes job and forwards nativeStopWork");
        adapter.cancelAllInNamespace("nsB");
        check(adapter.getPendingJob("nsB", 602) == null && FakeOhWorkBackend.stopCalls.get() == 2,
                "T5: cancelAllInNamespace clears nsB");
        FakeOhWorkBackend.obtainWorks = new String[] { "777\u0001com.example.ohapp.PersistedWork" };
        ParceledListSlice<JobInfo> reconciled = adapter.getAllPendingJobsInNamespace(null);
        check(reconciled.getList().size() == 1 && reconciled.getList().get(0).getId() == 777,
                "T5: default namespace still reconciles OH works");
        FakeOhWorkBackend.obtainWorks = new String[0];

        // T6: Bounded cache cap (MAX_REJECTED_OH_WORK_KEYS == 256) prevents unbounded growth.
        clearRejectedSet();
        FakeOhWorkBackend.reset();
        AdapterLog.reset();
        adapter.cancelAll();
        check(JobSchedulerAdapter.MAX_REJECTED_OH_WORK_KEYS == 256,
                "T6: MAX_REJECTED_OH_WORK_KEYS == 256");
        for (int i = 0; i < 300; i++) {
            adapter.schedule(null, job(1000 + i, "com.cap.pkg" + i, "com.cap.Svc" + i));
        }
        check(FakeOhWorkBackend.startCalls.get() == 300,
                "T6: 300 distinct rejected services invoked nativeStartWork 300 times");
        int setSize = rejectedSet().size();
        check(setSize == 256,
                "T6: negative cache size capped at 256 (got " + setSize + ")");
        check(AdapterLog.warns.size() == 256,
                "T6: suppression warning logged only for the 256 cached keys (got " + AdapterLog.warns.size() + ")");

        // Cached entry #0 stays suppressed; uncached entry #280 is not suppressed and never grows set.
        adapter.schedule(null, job(2000, "com.cap.pkg0", "com.cap.Svc0"));
        check(FakeOhWorkBackend.startCalls.get() == 300,
                "T6: entry #0 inside cap stays suppressed");
        adapter.schedule(null, job(2280, "com.cap.pkg280", "com.cap.Svc280"));
        check(FakeOhWorkBackend.startCalls.get() == 301,
                "T6: entry #280 beyond cap is not falsely cached");
        check(rejectedSet().size() == 256,
                "T6: negative cache size remains 256 after overflow attempt");

        // T7: Multi-threaded race on first rejection logs exactly once without exceptions.
        clearRejectedSet();
        FakeOhWorkBackend.reset();
        AdapterLog.reset();
        adapter.cancelAll();
        final int nThreads = 8;
        final CountDownLatch ready = new CountDownLatch(nThreads);
        final CountDownLatch go = new CountDownLatch(1);
        final AtomicReference<Throwable> threadErr = new AtomicReference<>();
        List<Thread> threads = new ArrayList<>();
        for (int t = 0; t < nThreads; t++) {
            final int tid = t;
            Thread th = new Thread(() -> {
                ready.countDown();
                try {
                    go.await();
                    for (int k = 0; k < 50; k++) {
                        adapter.schedule(null, job(5000 + tid * 100 + k, "com.race.pkg", "com.race.Svc"));
                    }
                } catch (Throwable err) {
                    threadErr.compareAndSet(null, err);
                }
            });
            threads.add(th);
            th.start();
        }
        ready.await();
        go.countDown();
        for (Thread th : threads) th.join();
        check(threadErr.get() == null, "T7: concurrent schedule produced zero exceptions: " + threadErr.get());
        check(AdapterLog.warns.size() == 1,
                "T7: concurrent first rejection logs warning exactly once (got " + AdapterLog.warns.size() + ")");
        int callsAfterRace = FakeOhWorkBackend.startCalls.get();
        adapter.schedule(null, job(5999, "com.race.pkg", "com.race.Svc"));
        check(FakeOhWorkBackend.startCalls.get() == callsAfterRace,
                "T7: post-race schedule invokes 0 additional nativeStartWork calls");

        // T8: Null ComponentName handled defensively without NPE.
        clearRejectedSet();
        FakeOhWorkBackend.reset();
        AdapterLog.reset();
        JobInfo nullCnJob1 = new JobInfo.Builder(8001, null).build();
        JobInfo nullCnJob2 = new JobInfo.Builder(8002, null).build();
        adapter.schedule(null, nullCnJob1);
        adapter.schedule(null, nullCnJob2);
        check(FakeOhWorkBackend.startCalls.get() == 1,
                "T8: null ComponentName handled cleanly and suppressed on 2nd call");

        System.out.println("checks=" + checks + " fails=" + fails);
        if (fails != 0) {
            System.exit(1);
        }
    }
}
"""

NATIVE_DECL_START = re.compile(
    r"private\s+static\s+native\s+boolean\s+nativeStartWork\s*\([^)]*\)\s*;",
    re.S,
)
NATIVE_DECL_STOP = re.compile(
    r"private\s+static\s+native\s+boolean\s+nativeStopWork\s*\([^)]*\)\s*;",
    re.S,
)
NATIVE_DECL_OBTAIN = re.compile(
    r"private\s+static\s+native\s+String\[\]\s+nativeObtainAllWorks\s*\(\s*\)\s*;",
    re.S,
)

MUTATIONS = (
    (
        "skip-rejected-check",
        "        if (isOhWorkKeyRejected(workKey)) {",
        "        if (false && isOhWorkKeyRejected(workKey)) {",
    ),
    (
        "dont-record-rejection",
        "            if (!ok && recordRejectedOhWorkKey(workKey)) {",
        "            if (!ok && false && recordRejectedOhWorkKey(workKey)) {",
    ),
    (
        "cache-successful-work",
        "            if (!ok && recordRejectedOhWorkKey(workKey)) {",
        "            if (recordRejectedOhWorkKey(workKey)) {",
    ),
    (
        "key-drops-bundle",
        '        return (bundleName != null ? bundleName : "")\n'
        '                + "/" + (abilityName != null ? abilityName : "");',
        '        return (abilityName != null ? abilityName : "");',
    ),
    (
        "key-drops-ability",
        '        return (bundleName != null ? bundleName : "")\n'
        '                + "/" + (abilityName != null ? abilityName : "");',
        '        return (bundleName != null ? bundleName : "");',
    ),
    (
        "unbounded-rejected-set",
        "                    || sRejectedOhWorkKeys.size() >= MAX_REJECTED_OH_WORK_KEYS) {",
        "                    || false) {",
    ),
    (
        "skip-pending-registry-on-suppress",
        "        bucket(namespace, true).put(job.getId(), job);",
        "        if (ok) bucket(namespace, true).put(job.getId(), job);",
    ),
)


def wire_native_delegates(adapter_src):
    out, n1 = NATIVE_DECL_START.subn(
        "private static boolean nativeStartWork(int jobId, String bundleName, String abilityName,\n"
        "            int networkType, boolean requireCharging, boolean batteryNotLow, boolean storageNotLow,\n"
        "            boolean deviceIdle, boolean periodic, long intervalMs, boolean persisted) {\n"
        "        return FakeOhWorkBackend.startWork(jobId, bundleName, abilityName, networkType,\n"
        "                requireCharging, batteryNotLow, storageNotLow, deviceIdle, periodic, intervalMs, persisted);\n"
        "    }",
        adapter_src,
        count=1,
    )
    out, n2 = NATIVE_DECL_STOP.subn(
        "private static boolean nativeStopWork(int jobId, String bundleName, String abilityName,\n"
        "            boolean needCancel) {\n"
        "        return FakeOhWorkBackend.stopWork(jobId, bundleName, abilityName, needCancel);\n"
        "    }",
        out,
        count=1,
    )
    out, n3 = NATIVE_DECL_OBTAIN.subn(
        "private static String[] nativeObtainAllWorks() {\n"
        "        return FakeOhWorkBackend.obtainAllWorks();\n"
        "    }",
        out,
        count=1,
    )
    if (n1, n2, n3) != (1, 1, 1):
        raise RuntimeError("failed to wire native delegates: counts=%r" % ((n1, n2, n3),))
    return out


def write_stubs(src_dir):
    files = []
    for rel, content in STUBS.items():
        p = src_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        files.append(str(p))
    return files


def run_once(jdk, adapter_src, check_unmodified_compile=True):
    javac = str(jdk / "javac")
    java = str(jdk / "java")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        if check_unmodified_compile:
            src_a = td / "stage_a_src"
            cls_a = td / "stage_a_cls"
            cls_a.mkdir()
            files_a = write_stubs(src_a)
            p_real = src_a / "adapter/jobscheduler/JobSchedulerAdapter.java"
            p_real.parent.mkdir(parents=True, exist_ok=True)
            p_real.write_text(adapter_src)
            files_a.append(str(p_real))
            ra = subprocess.run(
                [javac, "--release", "17", "-Xlint:all", "-Xlint:-rawtypes", "-Xlint:-unchecked", "-Werror",
                 "-d", str(cls_a)] + files_a,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if ra.returncode != 0:
                return None, "stage A compile failed:\n" + (ra.stderr or ra.stdout)[-2000:]

        src_b = td / "stage_b_src"
        cls_b = td / "stage_b_cls"
        cls_b.mkdir()
        files_b = write_stubs(src_b)
        pkg_dir = src_b / "adapter/jobscheduler"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        p_wired = pkg_dir / "JobSchedulerAdapter.java"
        p_wired.write_text(wire_native_delegates(adapter_src))
        p_fake = pkg_dir / "FakeOhWorkBackend.java"
        p_fake.write_text(FAKE_BACKEND)
        p_test = pkg_dir / "JobSchedulerBackoffHostTest.java"
        p_test.write_text(TEST_DRIVER)
        files_b.extend([str(p_wired), str(p_fake), str(p_test)])

        rb = subprocess.run(
            [javac, "--release", "17", "-d", str(cls_b)] + files_b,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if rb.returncode != 0:
            return None, "stage B compile failed:\n" + (rb.stderr or rb.stdout)[-2000:]

        rr = subprocess.run(
            [java, "-cp", str(cls_b), "adapter.jobscheduler.JobSchedulerBackoffHostTest"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return rr.returncode, rr.stdout + rr.stderr


def main():
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors.only():
        adapter_text = (ROOT / ADAPTER).read_text()
        for name, old, _ in MUTATIONS:
            mutanchors.check(name, adapter_text, old)
        mutanchors.done(len(MUTATIONS))

    jdk = hostreq.jdk_bin(NAME)
    adapter_text = (ROOT / ADAPTER).read_text()
    rc, out = run_once(jdk, adapter_text, check_unmodified_compile=True)
    print(out.strip())
    if rc != 0:
        print("%s: FAIL" % NAME)
        return 1

    if mutate:
        killed = 0
        for name, old, new in MUTATIONS:
            if adapter_text.count(old) != 1:
                print("MUTATION BADPAT %s (%d matches)" % (name, adapter_text.count(old)))
                continue
            mrc, mout = run_once(jdk, adapter_text.replace(old, new, 1), check_unmodified_compile=False)
            if mrc not in (0, None):
                killed += 1
                first = next((l for l in mout.splitlines() if "FAIL" in l), "")
                print("MUTATION KILLED   %s%s" % (name, ("  <- " + first[:110]) if first else ""))
            else:
                reason = "did not compile" if mrc is None else "passed all checks"
                print("MUTATION SURVIVED %s (%s)" % (name, reason))
        print("mutations: %d/%d killed" % (killed, len(MUTATIONS)))
        if killed != len(MUTATIONS):
            return 1

    print("%s: PASS" % NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
