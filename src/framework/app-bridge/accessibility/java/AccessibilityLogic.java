/*
 * AccessibilityLogic.java
 *
 * Pure testable logic for AOSP 17 IAccessibilityManager ("accessibility") on a
 * product with 0 installed and 0 enabled Android AccessibilityServices.
 *
 * Honest AOSP 17 0-services baseline:
 *   - User check: accepts callingUserId, USER_CURRENT (-2), and
 *     USER_CURRENT_OR_SELF (-3); rejects any other explicit userId with
 *     fail-closed SecurityException (INTERACT_ACROSS_USERS).
 *   - addClient -> 0L (IntPair.of(0, 0): 0 state flags [accessibility disabled,
 *     touch exploration disabled, high-text-contrast disabled], 0 relevant event
 *     types), tracks bounded client tokens cleanly.
 *   - removeClient -> removes tracked client, returns whether it was present.
 *   - Focus defaults -> color 0xBF39B500, stroke width 4 (AOSP defaults).
 *   - Recommended timeout -> 0L (IntPair.of(0, 0), no accessibility extension).
 *   - Window ID -> UNDEFINED_WINDOW_ID (-1).
 *   - All privileged / system-only mutations fail closed via Host.systemOnly().
 */
package adapter.accessibility;

import java.util.LinkedHashSet;
import java.util.Set;

final class AccessibilityLogic {

    /** UserHandle.USER_CURRENT (-2) and USER_CURRENT_OR_SELF (-3). */
    static final int USER_CURRENT = -2;
    static final int USER_CURRENT_OR_SELF = -3;

    /** AccessibilityWindowInfo.UNDEFINED_WINDOW_ID. */
    static final int UNDEFINED_WINDOW_ID = -1;

    /** AOSP AccessibilityManagerService default focus highlight color & stroke. */
    static final int DEFAULT_FOCUS_COLOR = 0xBF39B500;
    static final int DEFAULT_FOCUS_STROKE_WIDTH = 4;

    static final int MAX_CLIENTS = 64;

    interface Host {
        int callingUserId();
        SecurityException systemOnly(String method);
    }

    private final Host mHost;
    private final Object mLock = new Object();
    private final Set<Object> mClients = new LinkedHashSet<>();

    AccessibilityLogic(Host host) {
        mHost = host;
    }

    int resolveUserId(String method, int userId) {
        int myUser = mHost.callingUserId();
        if (userId == myUser || userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF) {
            return myUser;
        }
        throw mHost.systemOnly(method + "(userId=" + userId + ")");
    }

    long addClient(Object clientToken, int userId) {
        resolveUserId("addClient", userId);
        if (clientToken != null) {
            synchronized (mLock) {
                if (mClients.size() >= MAX_CLIENTS && !mClients.contains(clientToken)) {
                    Object oldest = mClients.iterator().next();
                    mClients.remove(oldest);
                }
                mClients.add(clientToken);
            }
        }
        // IntPair.of(relevantEventTypes=0, stateFlags=0): accessibility disabled.
        return 0L;
    }

    boolean removeClient(Object clientToken, int userId) {
        resolveUserId("removeClient", userId);
        if (clientToken == null) return false;
        synchronized (mLock) {
            return mClients.remove(clientToken);
        }
    }

    int clientCount() {
        synchronized (mLock) {
            return mClients.size();
        }
    }

    int addAccessibilityInteractionConnection(int userId) {
        resolveUserId("addAccessibilityInteractionConnection", userId);
        return UNDEFINED_WINDOW_ID;
    }

    int getAccessibilityWindowId() {
        return UNDEFINED_WINDOW_ID;
    }

    int getFocusColor() {
        return DEFAULT_FOCUS_COLOR;
    }

    int getFocusStrokeWidth() {
        return DEFAULT_FOCUS_STROKE_WIDTH;
    }

    long getRecommendedTimeoutMillis() {
        return 0L;
    }

    boolean isAudioDescriptionByDefaultEnabled() {
        return false;
    }

    boolean isSystemAudioCaptioningUiEnabled(int userId) {
        resolveUserId("isSystemAudioCaptioningUiEnabled", userId);
        return false;
    }

    SecurityException systemOnly(String method) {
        return mHost.systemOnly(method);
    }
}
