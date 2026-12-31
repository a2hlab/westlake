/*
 * PerformanceHintLogic.java
 *
 * Pure host-testable logic for HintManagerAdapter ("performance_hint").
 * Honest Power-HAL-hint-unavailable baseline with bounded LRU client tracking.
 */
package adapter.perfhint;

import java.util.Iterator;
import java.util.LinkedHashSet;

public final class PerformanceHintLogic {
    public static final long PREFERRED_RATE_UNSUPPORTED = -1L;
    public static final long HEADROOM_MIN_INTERVAL_UNSUPPORTED = -1L;
    public static final int MAX_CLIENTS = 64;

    private final LinkedHashSet<Object> mClients = new LinkedHashSet<>();

    public synchronized boolean registerClient(Object client) {
        validateNonNull(client, "client");
        if (mClients.contains(client)) {
            mClients.remove(client);
            mClients.add(client);
            return false;
        }
        if (mClients.size() >= MAX_CLIENTS) {
            Iterator<Object> it = mClients.iterator();
            if (it.hasNext()) {
                it.next();
                it.remove();
            }
        }
        mClients.add(client);
        return true;
    }

    public synchronized int clientCount() {
        return mClients.size();
    }

    public synchronized void clear() {
        mClients.clear();
    }

    public static void validateNonNull(Object value, String name) {
        if (value == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }

    public static void validateTids(int[] tids) {
        if (tids == null || tids.length == 0) {
            throw new IllegalArgumentException("tids must be non-empty");
        }
        for (int tid : tids) {
            if (tid <= 0) {
                throw new IllegalArgumentException("Invalid tid: " + tid);
            }
        }
    }
}
