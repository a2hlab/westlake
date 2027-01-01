/*
 * BroadcastBurstGuardLogic.java
 *
 * Pure-JVM per-action sliding-window burst guard protecting OpenHarmony's global
 * CommonEventService (cesfwk_service) from runaway single-process non-M4-03 broadcast
 * loops (observed live in r6b: com.google.android.gms flooding ~500 PublishCommonEvent/s
 * at 103% CPU).
 *
 * Scope & invariants:
 *   - Only ever applied to non-M4-03 OH CES publishes (never touches M4-03 allowlisted
 *     actions, T149 manifest launches, or D2DynamicBroadcasts).
 *   - Generous cap (64 identical actions per 1000ms window) leaves all normal app
 *     broadcast traffic completely untouched while bounding pathological tight loops by >8x.
 *   - Bounded LRU state (max 64 actions) prevents unbounded memory growth.
 */
package adapter.broadcast;

import java.util.LinkedHashMap;
import java.util.Map;

public final class BroadcastBurstGuardLogic {

    public static final long WINDOW_MS = 1_000L;
    public static final int MAX_PUBLISHES_PER_WINDOW = 64;
    public static final int MAX_TRACKED_ACTIONS = 64;

    public static final class Decision {
        public final boolean allowed;
        public final int suppressedInWindow;
        public final boolean shouldLogSuppression;

        Decision(boolean allowed, int suppressedInWindow, boolean shouldLogSuppression) {
            this.allowed = allowed;
            this.suppressedInWindow = suppressedInWindow;
            this.shouldLogSuppression = shouldLogSuppression;
        }
    }

    private static final class Bucket {
        long windowStartMs;
        int allowedCount;
        int suppressedCount;
    }

    private final Map<String, Bucket> mBuckets = new LinkedHashMap<String, Bucket>(16, 0.75f, true) {
        @Override
        protected boolean removeEldestEntry(Map.Entry<String, Bucket> eldest) {
            return size() > MAX_TRACKED_ACTIONS;
        }
    };

    private final long mWindowMs;
    private final int mMaxPerWindow;

    public BroadcastBurstGuardLogic() {
        this(WINDOW_MS, MAX_PUBLISHES_PER_WINDOW);
    }

    public BroadcastBurstGuardLogic(long windowMs, int maxPerWindow) {
        this.mWindowMs = windowMs > 0 ? windowMs : WINDOW_MS;
        this.mMaxPerWindow = maxPerWindow > 0 ? maxPerWindow : MAX_PUBLISHES_PER_WINDOW;
    }

    public synchronized Decision evaluate(String ohAction, long nowMs) {
        if (ohAction == null || ohAction.isEmpty()) {
            return new Decision(true, 0, false);
        }
        Bucket b = mBuckets.get(ohAction);
        if (b == null) {
            b = new Bucket();
            b.windowStartMs = nowMs;
            b.allowedCount = 1;
            b.suppressedCount = 0;
            mBuckets.put(ohAction, b);
            return new Decision(true, 0, false);
        }
        if (nowMs < b.windowStartMs || (nowMs - b.windowStartMs) >= mWindowMs) {
            b.windowStartMs = nowMs;
            b.allowedCount = 1;
            b.suppressedCount = 0;
            return new Decision(true, 0, false);
        }
        if (b.allowedCount < mMaxPerWindow) {
            b.allowedCount++;
            return new Decision(true, b.suppressedCount, false);
        }
        b.suppressedCount++;
        boolean log = (b.suppressedCount == 1 || (b.suppressedCount % 100) == 0);
        return new Decision(false, b.suppressedCount, log);
    }

    public synchronized void clear() {
        mBuckets.clear();
    }
}
