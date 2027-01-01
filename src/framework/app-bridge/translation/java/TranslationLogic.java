/*
 * TranslationLogic.java
 *
 * Pure JVM-testable logic for Context.TRANSLATION_MANAGER_SERVICE ("translation").
 * Honest on-device translation unavailable baseline with own-user isolation,
 * bounded LRU capability/UI-state callback tracking, and immediate non-blocking
 * STATUS_SYNC_CALL_FAIL replies.
 */
package adapter.translation;

import java.util.LinkedHashMap;
import java.util.Map;

public final class TranslationLogic<T> {
    /** TranslationManager.STATUS_SYNC_CALL_FAIL = 2. */
    public static final int STATUS_SYNC_CALL_FAIL = 2;
    public static final int MAX_CALLBACKS = 32;

    private final LinkedHashMap<Object, T> mCapabilityCallbacks =
            new LinkedHashMap<Object, T>(8, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {
                    return size() > MAX_CALLBACKS;
                }
            };

    private final LinkedHashMap<Object, T> mUiStateCallbacks =
            new LinkedHashMap<Object, T>(8, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {
                    return size() > MAX_CALLBACKS;
                }
            };

    public static boolean isOnDeviceTranslationAvailable() {
        return false;
    }

    public static void checkOwnUser(int requestedUserId, int callingUserId) {
        if (requestedUserId != callingUserId) {
            throw new SecurityException(
                    "Cross-user translation access denied: requested=" + requestedUserId
                            + " calling=" + callingUserId);
        }
    }

    public synchronized void registerCapabilityCallback(Object key, T cb) {
        if (key == null || cb == null) {
            return;
        }
        mCapabilityCallbacks.put(key, cb);
    }

    public synchronized void unregisterCapabilityCallback(Object key) {
        if (key == null) {
            return;
        }
        mCapabilityCallbacks.remove(key);
    }

    public synchronized int capabilityCallbackCount() {
        return mCapabilityCallbacks.size();
    }

    public synchronized void registerUiStateCallback(Object key, T cb) {
        if (key == null || cb == null) {
            return;
        }
        mUiStateCallbacks.put(key, cb);
    }

    public synchronized void unregisterUiStateCallback(Object key) {
        if (key == null) {
            return;
        }
        mUiStateCallbacks.remove(key);
    }

    public synchronized int uiStateCallbackCount() {
        return mUiStateCallbacks.size();
    }

    public synchronized void clearAllForTest() {
        mCapabilityCallbacks.clear();
        mUiStateCallbacks.clear();
    }
}
