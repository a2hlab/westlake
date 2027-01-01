/*
 * MainSessionForegroundResyncLogic.java
 *
 * Pure-JVM state tracker preventing OpenHarmony 7.0 SceneBoard + Westlake C++
 * OhSceneSessionClient::rec->visible cache desynchronization on fast headless/trampoline
 * Activity handoffs (RC-47 headless finish, RC-52 cross-process result, RC-54 trampoline
 * splash, RC-72 singleTop newIntent).
 *
 * Exact root cause verified via millisecond OP6T #1 hilog trace:
 *   1. MainActivity (session S) is foreground/active; C++ OhSceneSessionClient has rec->visible=true.
 *   2. MainActivity starts a fast headless Activity (separate OH session T). SceneBoard runs
 *      requestSceneBackground(S), moving S to state=5 (STATE_BACKGROUND) on the server and
 *      sending UpdateActiveStatus(false, type=1) to S.
 *   3. If MainActivity's relayout(GONE) is deferred (isCoveredByNewerForeground=true) or coalesced
 *      while T finishes without ever creating a window (so flushDeferredHides() never runs),
 *      nativeHideWindow(S) is never called and C++ rec->visible stays stale `true`.
 *   4. When T terminates with shouldBackToCaller=true and MainActivity runs relayout(VISIBLE),
 *      OhSceneSessionClient::show(S) sees `if (rec->visible) return 0;` and silently skips
 *      ISession::Foreground()! SceneBoard therefore leaves S stuck forever in state=5
 *      (STATE_BACKGROUND): UpdateFocus(1) never arrives (RC-47), RequestFocus returns
 *      permission denied, and every subsequent startActivity fails with
 *      DisallowActivationFromPendingBackground (RC-52/RC-54/RC-72).
 *
 * Fix invariant:
 *   - Track main sessions that OH SceneBoard deactivated (UpdateActiveStatus(false, type=1))
 *     or whose relayout(GONE) was deferred, without a matching successful nativeHideWindow(S).
 *   - On relayout(VISIBLE), if wasDeferredHide || (serverDeactivated && ohTaskForeground),
 *     call nativeHideWindow(S) (clearing C++ rec->visible -> false while server is already in
 *     STATE_BACKGROUND) immediately before nativeShowWindow(S) so ISession::Foreground()
 *     ALWAYS fires and transitions S: state=5 -> state=2 -> state=3 (ACTIVE) + UpdateFocus(1).
 *   - Never triggers during normal active relayouts or while another Activity owns foreground
 *     (ohTaskForeground == false && !wasDeferredHide).
 */
package adapter.window;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

public final class MainSessionForegroundResyncLogic {

    private static final int MAX_TRACKED_SESSIONS = 64;
    private static final Set<Integer> sServerDeactivated =
            Collections.synchronizedSet(new HashSet<>());

    private MainSessionForegroundResyncLogic() {}

    /** Record that OH SceneBoard deactivated main session {@code sessionId} (or hide was deferred). */
    public static void noteServerDeactivated(int sessionId) {
        if (sessionId <= 0) return;
        synchronized (sServerDeactivated) {
            if (sServerDeactivated.size() >= MAX_TRACKED_SESSIONS
                    && !sServerDeactivated.contains(sessionId)) {
                sServerDeactivated.clear();
            }
            sServerDeactivated.add(sessionId);
        }
    }

    /** Record that nativeHideWindow succeeded (C++ rec->visible is now false; no resync needed). */
    public static void noteClientHidden(int sessionId) {
        if (sessionId <= 0) return;
        sServerDeactivated.remove(sessionId);
    }

    /** Record that nativeShowWindow succeeded (session is now foreground/active on server). */
    public static void noteClientShown(int sessionId) {
        if (sessionId <= 0) return;
        sServerDeactivated.remove(sessionId);
    }

    /** Clear tracking when a session is terminated or removed. */
    public static void noteSessionClosed(int sessionId) {
        if (sessionId <= 0) return;
        sServerDeactivated.remove(sessionId);
    }

    /** True iff {@code sessionId} was server-deactivated without a matching client hide/show. */
    public static boolean isServerDeactivated(int sessionId) {
        return sessionId > 0 && sServerDeactivated.contains(sessionId);
    }

    /** Reset static tracking state (tests only). */
    public static void resetForTests() {
        sServerDeactivated.clear();
    }

    /**
     * Stateful wrapper checking whether {@code sessionId} needs a nativeHideWindow resync before
     * nativeShowWindow so C++ OhSceneSessionClient::show() actually invokes ISession::Foreground().
     */
    public static boolean needsHideBeforeShow(boolean wasDeferredHide,
            int sessionId, boolean ohTaskForeground) {
        if (sessionId <= 0) return false;
        return needsHideBeforeShow(wasDeferredHide, isServerDeactivated(sessionId), ohTaskForeground);
    }

    /** Pure decision function. */
    public static boolean needsHideBeforeShow(boolean wasDeferredHide,
            boolean serverDeactivated, boolean ohTaskForeground) {
        return wasDeferredHide || (serverDeactivated && ohTaskForeground);
    }
}
