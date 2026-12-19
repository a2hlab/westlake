/*
 * ToastRateLimiter.java
 *
 * Port of NotificationManagerService's toast MultiRateLimiter (the class lives
 * in services.jar and is not available in an app process):
 *   at most 3 toasts in 20 s, 5 in 42 s, 6 in 68 s,
 * counted and enforced only while the package is not in the foreground
 * (NotificationManager_Adapter_design_v2 5.5).  One instance per process, i.e.
 * per package (honest boundary 9.2: the Android queue is system-wide).
 */
package adapter.notification;

import android.os.SystemClock;

import java.util.ArrayDeque;

final class ToastRateLimiter {

    // NotificationManagerService TOAST_RATE_LIMITS
    private static final long[] WINDOW_MS = {20_000L, 42_000L, 68_000L};
    private static final int[] LIMIT = {3, 5, 6};

    /** Shown-toast timestamps (uptime ms), oldest first, pruned to the widest window. */
    private final ArrayDeque<Long> mEvents = new ArrayDeque<>();

    synchronized boolean isWithinQuota() {
        long now = SystemClock.uptimeMillis();
        prune(now);
        for (int i = 0; i < WINDOW_MS.length; i++) {
            int count = 0;
            for (Long t : mEvents) {
                if (now - t < WINDOW_MS[i]) count++;
            }
            if (count >= LIMIT[i]) return false;
        }
        return true;
    }

    synchronized void noteEvent() {
        long now = SystemClock.uptimeMillis();
        mEvents.addLast(now);
        prune(now);
    }

    private void prune(long now) {
        long widest = WINDOW_MS[WINDOW_MS.length - 1];
        while (!mEvents.isEmpty() && now - mEvents.peekFirst() >= widest) {
            mEvents.pollFirst();
        }
    }
}
