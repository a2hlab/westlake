/*
 * TextClassificationLogic.java
 *
 * Pure JVM-testable logic for Context.TEXT_CLASSIFICATION_SERVICE ("textclassification").
 * Tracks bounded LRU active text-classification sessions so ordinary apps can create
 * and destroy sessions cleanly while classification queries fail fast (non-blocking)
 * to AOSP's TextClassifier.NO_OP fallback.
 */
package adapter.textclassifier;

import java.util.LinkedHashMap;
import java.util.Map;

public final class TextClassificationLogic {
    public static final int MAX_SESSIONS = 64;

    private final LinkedHashMap<String, Boolean> mSessions =
            new LinkedHashMap<String, Boolean>(16, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<String, Boolean> eldest) {
                    return size() > MAX_SESSIONS;
                }
            };

    public static boolean isSystemClassifierAvailable() {
        return false;
    }

    public synchronized void onCreateSession(String sessionId) {
        if (sessionId == null || sessionId.isEmpty()) {
            return;
        }
        mSessions.put(sessionId, Boolean.TRUE);
    }

    public synchronized void onDestroySession(String sessionId) {
        if (sessionId == null || sessionId.isEmpty()) {
            return;
        }
        mSessions.remove(sessionId);
    }

    public synchronized boolean hasSession(String sessionId) {
        return sessionId != null && mSessions.containsKey(sessionId);
    }

    public synchronized int sessionCount() {
        return mSessions.size();
    }

    public synchronized void clearAllForTest() {
        mSessions.clear();
    }
}
