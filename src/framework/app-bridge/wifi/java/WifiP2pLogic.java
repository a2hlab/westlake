/*
 * WifiP2pLogic.java
 *
 * Pure, host-testable logic for Context.WIFI_P2P_SERVICE ("wifip2p").
 */
package adapter.wifi;

import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.Set;

public final class WifiP2pLogic {
    public static final int MAX_LISTENERS = 64;

    private final Set<Object> mListeners = new LinkedHashSet<>();

    public static long getSupportedFeatures() {
        return 0L;
    }

    public static void checkOwnPackage(String requestedPkg, String myPkg) {
        if (requestedPkg != null && !requestedPkg.isEmpty()
                && (myPkg == null || !myPkg.equals(requestedPkg))) {
            throw new SecurityException("Foreign package wifip2p access denied: " + requestedPkg);
        }
    }

    public static void checkNonNull(Object obj, String name) {
        if (obj == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }

    public synchronized boolean registerListener(Object listener) {
        checkNonNull(listener, "listener");
        if (mListeners.contains(listener)) {
            return false;
        }
        if (mListeners.size() >= MAX_LISTENERS) {
            Iterator<Object> it = mListeners.iterator();
            if (it.hasNext()) {
                it.next();
                it.remove();
            }
        }
        return mListeners.add(listener);
    }

    public synchronized boolean unregisterListener(Object listener) {
        checkNonNull(listener, "listener");
        return mListeners.remove(listener);
    }

    public synchronized int listenerCount() {
        return mListeners.size();
    }
}
