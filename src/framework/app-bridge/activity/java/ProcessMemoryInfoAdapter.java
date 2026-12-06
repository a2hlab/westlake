package adapter.activity;

import android.os.Debug;
import android.os.Process;
import android.os.SystemClock;

import adapter.core.AdapterLog;

/** Supplies process memory information for the app-local activity manager. */
final class ProcessMemoryInfoAdapter {
    private static final String TAG = "OH_AMAdapter";

    // AOSP 17 ActivityManagerConstants.java:232 (default throttle).
    private static final long MEMORY_INFO_THROTTLE_MS = 5 * 60 * 1000;
    private static final Object SELF_MEMORY_INFO_LOCK = new Object();
    private static Debug.MemoryInfo sSelfMemoryInfo;
    private static long sSelfMemoryInfoTime;

    private ProcessMemoryInfoAdapter() {}

    // AOSP 17 ActivityManagerService.java:4654-4656 (one result per input position),
    // ActivityManagerService.java:4672-4682 (UID/user gate), and
    // ActivityManagerService.java:4684-4699 (sample or return cached data).
    // [PARTIAL] This app-local adapter has no trusted process table for non-self PIDs.
    static Debug.MemoryInfo[] getProcessMemoryInfo(int[] pids) {
        Debug.MemoryInfo[] infos = new Debug.MemoryInfo[pids.length];
        int selfPid = Process.myPid();
        Debug.MemoryInfo selfSample = null;
        for (int i = 0; i < pids.length; i++) {
            Debug.MemoryInfo info = new Debug.MemoryInfo();
            // ActivityManager calls this adapter in-process, even on Binder threads.
            if (pids[i] == selfPid) {
                if (selfSample == null) {
                    selfSample = getSelfMemoryInfo(selfPid);
                }
                info.set(selfSample);
            }
            infos[i] = info;
        }
        return infos;
    }

    private static Debug.MemoryInfo getSelfMemoryInfo(int selfPid) {
        synchronized (SELF_MEMORY_INFO_LOCK) {
            if (sSelfMemoryInfo != null
                    && SystemClock.uptimeMillis() - sSelfMemoryInfoTime <= MEMORY_INFO_THROTTLE_MS) {
                return sSelfMemoryInfo;
            }
            Debug.MemoryInfo sample = new Debug.MemoryInfo();
            try {
                if (Debug.getMemoryInfo(selfPid, sample)) {
                    sSelfMemoryInfo = sample;
                } else {
                    AdapterLog.partial(TAG, "getProcessMemoryInfo self sample unavailable");
                    sSelfMemoryInfo = new Debug.MemoryInfo();
                }
            } catch (SecurityException | UnsatisfiedLinkError e) {
                AdapterLog.partial(TAG, "getProcessMemoryInfo self sample unavailable: " + e);
                sSelfMemoryInfo = new Debug.MemoryInfo();
            }
            sSelfMemoryInfoTime = SystemClock.uptimeMillis();
            return sSelfMemoryInfo;
        }
    }
}
