/*
 * AdvancedProtectionLogic.java
 *
 * Pure host-testable logic for AdvancedProtectionServiceAdapter ("advanced_protection").
 * Honest disabled baseline with bounded LRU callback tracking.
 */
package adapter.security;

import java.util.Iterator;
import java.util.LinkedHashSet;

public final class AdvancedProtectionLogic {
    public static final int MAX_CALLBACKS = 64;

    private final LinkedHashSet<Object> mCallbacks = new LinkedHashSet<>();

    public static boolean isAdvancedProtectionEnabled() {
        return false;
    }

    public synchronized boolean registerCallback(Object callback) {
        validateNonNull(callback, "callback");
        if (mCallbacks.contains(callback)) {
            mCallbacks.remove(callback);
            mCallbacks.add(callback);
            return false;
        }
        if (mCallbacks.size() >= MAX_CALLBACKS) {
            Iterator<Object> it = mCallbacks.iterator();
            if (it.hasNext()) {
                it.next();
                it.remove();
            }
        }
        mCallbacks.add(callback);
        return true;
    }

    public synchronized boolean unregisterCallback(Object callback) {
        validateNonNull(callback, "callback");
        return mCallbacks.remove(callback);
    }

    public synchronized int callbackCount() {
        return mCallbacks.size();
    }

    public synchronized void clear() {
        mCallbacks.clear();
    }

    public static void validateNonNull(Object value, String name) {
        if (value == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }
}
