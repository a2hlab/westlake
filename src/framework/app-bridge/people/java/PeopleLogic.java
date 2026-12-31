/*
 * PeopleLogic.java
 *
 * Pure JVM-testable logic for Context.PEOPLE_SERVICE ("people").
 * Provides a bounded LRU in-process conversation-status store (own-user & own-pkg
 * scoped) so ordinary apps can round-trip addOrUpdateStatus / getStatuses /
 * clearStatus / clearStatuses without leaks, while privileged queries fail closed.
 */
package adapter.people;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class PeopleLogic<T> {
    public static final int MAX_CONVERSATIONS = 64;
    public static final int MAX_STATUSES_PER_CONV = 16;

    private final LinkedHashMap<String, LinkedHashMap<String, T>> mConversations =
            new LinkedHashMap<String, LinkedHashMap<String, T>>(16, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(
                        Map.Entry<String, LinkedHashMap<String, T>> eldest) {
                    return size() > MAX_CONVERSATIONS;
                }
            };

    public static void checkOwnUser(int requestedUserId, int callingUserId) {
        if (requestedUserId != callingUserId) {
            throw new SecurityException(
                    "Cross-user people access denied: requested=" + requestedUserId
                            + " calling=" + callingUserId);
        }
    }

    public static void checkOwnPackage(String requestedPkg, String callingPkg) {
        if (requestedPkg == null || requestedPkg.isEmpty()) {
            return;
        }
        if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {
            throw new SecurityException(
                    "Cross-package people access denied: requested=" + requestedPkg
                            + " calling=" + callingPkg);
        }
    }

    private static String convKey(String pkg, int userId, String conversationId) {
        return userId + ":" + (pkg == null ? "" : pkg) + ":"
                + (conversationId == null ? "" : conversationId);
    }

    public synchronized void addOrUpdateStatus(
            String pkg, int userId, String conversationId, String statusId, T status) {
        if (conversationId == null || conversationId.isEmpty()
                || statusId == null || statusId.isEmpty() || status == null) {
            return;
        }
        String key = convKey(pkg, userId, conversationId);
        LinkedHashMap<String, T> statuses = mConversations.get(key);
        if (statuses == null) {
            statuses = new LinkedHashMap<String, T>(8, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<String, T> eldest) {
                    return size() > MAX_STATUSES_PER_CONV;
                }
            };
            mConversations.put(key, statuses);
        }
        statuses.put(statusId, status);
    }

    public synchronized void clearStatus(
            String pkg, int userId, String conversationId, String statusId) {
        if (conversationId == null || statusId == null) {
            return;
        }
        String key = convKey(pkg, userId, conversationId);
        LinkedHashMap<String, T> statuses = mConversations.get(key);
        if (statuses != null) {
            statuses.remove(statusId);
            if (statuses.isEmpty()) {
                mConversations.remove(key);
            }
        }
    }

    public synchronized void clearStatuses(String pkg, int userId, String conversationId) {
        if (conversationId == null) {
            return;
        }
        mConversations.remove(convKey(pkg, userId, conversationId));
    }

    public synchronized List<T> getStatuses(String pkg, int userId, String conversationId) {
        if (conversationId == null) {
            return new ArrayList<>();
        }
        LinkedHashMap<String, T> statuses = mConversations.get(convKey(pkg, userId, conversationId));
        if (statuses == null) {
            return new ArrayList<>();
        }
        return new ArrayList<>(statuses.values());
    }

    public synchronized int conversationCount() {
        return mConversations.size();
    }

    public synchronized void clearAllForTest() {
        mConversations.clear();
    }
}
