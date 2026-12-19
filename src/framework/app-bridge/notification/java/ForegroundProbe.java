/*
 * ForegroundProbe.java
 *
 * "Does this package have a resumed Activity?" -- the in-process equivalent of
 * the checks NotificationManagerService makes about the toast's caller
 * (NotificationManager_Adapter_design_v2 5.5): mAtm.hasResumedActivity(uid) for
 * rate limiting and the background custom-toast block, and the foreground
 * importance for the "notifications disabled and not foreground" gate.
 *
 * Source of truth is ActivityThread's own client records (the lifecycle state
 * the Activities are actually in), not the adapter's last OH FOREGROUND
 * callback.  For a single-process app this equals the uid-level answer; other
 * processes of a multi-process app are not visible here (honest boundary 9.2).
 */
package adapter.notification;

import android.app.ActivityThread;
import android.app.servertransaction.ActivityLifecycleItem;
import android.util.ArrayMap;

import adapter.core.AdapterLog;

import java.lang.reflect.Field;

public final class ForegroundProbe {

    private static final String TAG = "OH_NotifAdapter";

    private static volatile Field sActivitiesField;
    private static volatile boolean sFieldUnavailable;
    private static volatile Field sLaunchingField;
    private static volatile boolean sLaunchingUnavailable;

    private ForegroundProbe() {}

    /** True when at least one Activity of this process is in ON_RESUME. */
    public static boolean isForeground() {
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return false;
        Object map = activities(at);
        if (!(map instanceof ArrayMap)) return false;
        ArrayMap<?, ?> records = (ArrayMap<?, ?>) map;
        // mActivities is only mutated on the main thread; a concurrent read from
        // a binder thread may observe a resize, so copy defensively.
        Object[] values;
        try {
            values = records.values().toArray();
        } catch (RuntimeException e) {
            return false;
        }
        for (Object v : values) {
            if (v instanceof ActivityThread.ActivityClientRecord
                    && ((ActivityThread.ActivityClientRecord) v).getLifecycleState()
                            == ActivityLifecycleItem.ON_RESUME) {
                return true;
            }
        }
        return false;
    }

    /**
     * getLifecycleState() (ActivityLifecycleItem PRE_ON_CREATE .. ON_RESTART) of every Activity record of this
     * process.  ActivityThread.performLaunchActivity puts the record into mActivities before onCreate runs.
     * Empty when the records cannot be read; never throws (the shortcut service asks from any thread).
     */
    public static int[] lifecycleStates() {
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            if (at == null) return new int[0];
            Object map = activities(at);
            if (!(map instanceof ArrayMap)) return new int[0];
            Object[] values = ((ArrayMap<?, ?>) map).values().toArray();
            int[] out = new int[values.length];
            int n = 0;
            for (Object v : values) {
                if (v instanceof ActivityThread.ActivityClientRecord) {
                    out[n++] = ((ActivityThread.ActivityClientRecord) v).getLifecycleState();
                }
            }
            return java.util.Arrays.copyOf(out, n);
        } catch (Throwable t) {
            return new int[0];
        }
    }

    /**
     * ActivityThread.mNumLaunchingActivities: launch transactions scheduled (LaunchActivityItem.preExecute) and
     * not yet finished (postExecute).  0 when it cannot be read; never throws.
     */
    public static int launchingActivities() {
        if (sLaunchingUnavailable) return 0;
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            if (at == null) return 0;
            Field f = sLaunchingField;
            if (f == null) {
                f = ActivityThread.class.getDeclaredField("mNumLaunchingActivities");
                f.setAccessible(true);
                sLaunchingField = f;
            }
            Object v = f.get(at);
            return v instanceof java.util.concurrent.atomic.AtomicInteger
                    ? ((java.util.concurrent.atomic.AtomicInteger) v).get() : 0;
        } catch (Throwable t) {
            sLaunchingUnavailable = true;
            AdapterLog.e(TAG, "ForegroundProbe: ActivityThread.mNumLaunchingActivities unavailable: " + t);
            return 0;
        }
    }

    private static Object activities(ActivityThread at) {
        if (sFieldUnavailable) return null;
        try {
            Field f = sActivitiesField;
            if (f == null) {
                f = ActivityThread.class.getDeclaredField("mActivities");
                f.setAccessible(true);
                sActivitiesField = f;
            }
            return f.get(at);
        } catch (Throwable t) {
            sFieldUnavailable = true;
            AdapterLog.e(TAG, "ForegroundProbe: ActivityThread.mActivities unavailable: " + t);
            return null;
        }
    }
}
