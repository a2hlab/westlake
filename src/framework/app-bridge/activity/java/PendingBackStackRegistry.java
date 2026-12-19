/*
 * PendingBackStackRegistry.java
 *
 * Lazily materialised back stack for IActivityTaskManager.startActivities
 * (doc/design/core-service/StartActivities_BackStack_design.html, ch4).
 *
 * AOSP ActivityStartController.startActivities puts every intent into the task
 * but only the top one is resumed.  OpenHarmony has no "start without resume"
 * for UIAbilities (StartUIAbilities is side-by-side multi-window), so the
 * adapter starts only the top intent and keeps the lower ones here, attached to
 * the top activity's token.  When that activity finishes or handles back, the
 * next lower intent is started first (caller = the finishing activity's OH
 * token, the rest of the stack handed on), and only then is the top terminated
 * as before.  The end state equals AOSP's and does not depend on what OH /
 * SceneBoard shows after a terminate.
 */
package adapter.activity;

import android.content.Intent;
import android.os.IBinder;
import android.os.SystemClock;
import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;

public final class PendingBackStackRegistry {

    private static final String TAG = "OH_BackStack";

    /** Want parameter / Intent extra carrying the stack id to the started top activity. */
    public static final String EXTRA_BACK_STACK_ID = "adapter.internal.backStackId";

    /** A created-but-never-bound stack (its top failed to launch) is dropped after this. */
    private static final long UNBOUND_TTL_MS = 60_000L;

    private static final PendingBackStackRegistry sInstance = new PendingBackStackRegistry();

    public static PendingBackStackRegistry getInstance() {
        return sInstance;
    }

    /** Lower intents, bottom first (index 0 = bottom of the stack). */
    static final class Stack {
        final String id;
        final Intent[] intents;
        final String[] resolvedTypes;
        final String ownPackage;
        final long createdAt;

        Stack(String id, Intent[] intents, String[] resolvedTypes, String ownPackage) {
            this.id = id;
            this.intents = intents;
            this.resolvedTypes = resolvedTypes;
            this.ownPackage = ownPackage;
            this.createdAt = SystemClock.uptimeMillis();
        }
    }

    private final Object mLock = new Object();
    private final AtomicLong mNextId = new AtomicLong(1);
    private final HashMap<String, Stack> mUnbound = new HashMap<>();
    private final HashMap<IBinder, Stack> mBound = new HashMap<>();

    private PendingBackStackRegistry() {
    }

    /**
     * Keep lower intents (bottom first).  Each intent is copied and its
     * EXTENDED_FLAG_FILTER_MISMATCH cleared, as ActivityStartController does.
     */
    public String create(Intent[] lower, String[] resolvedTypes, String ownPackage) {
        Intent[] copy = new Intent[lower.length];
        String[] types = new String[lower.length];
        for (int i = 0; i < lower.length; i++) {
            copy[i] = new Intent(lower[i]);
            copy[i].removeExtendedFlags(Intent.EXTENDED_FLAG_FILTER_MISMATCH);
            types[i] = resolvedTypes != null ? resolvedTypes[i] : null;
        }
        String id = android.os.Process.myPid() + ":" + mNextId.getAndIncrement();
        synchronized (mLock) {
            reapUnboundLocked();
            mUnbound.put(id, new Stack(id, copy, types, ownPackage));
        }
        AdapterLog.i(TAG, "create " + id + ": " + lower.length + " lower intent(s)");
        return id;
    }

    /** Drop a stack whose top could not be started. */
    public void discard(String id) {
        synchronized (mLock) {
            mUnbound.remove(id);
        }
    }

    /** The top activity carrying {@code id} was launched with {@code token}. */
    public void bind(String id, IBinder token) {
        if (id == null || token == null) return;
        synchronized (mLock) {
            Stack s = mUnbound.remove(id);
            if (s == null) {
                AdapterLog.w(TAG, "bind " + id + ": unknown or expired stack");
                return;
            }
            mBound.put(token, s);
        }
        AdapterLog.i(TAG, "bind " + id + " -> " + token);
    }

    /** Detach and return the stack hosted by {@code token} (null if none). */
    Stack takeFor(IBinder token) {
        if (token == null) return null;
        synchronized (mLock) {
            return mBound.remove(token);
        }
    }

    /** Task-level end or destroy: the lower intents go away with the top. */
    public void clearFor(IBinder token) {
        if (token == null) return;
        Stack s;
        synchronized (mLock) {
            s = mBound.remove(token);
        }
        if (s != null) AdapterLog.i(TAG, "clear " + s.id + " (host " + token + " ended)");
    }

    private void reapUnboundLocked() {
        long now = SystemClock.uptimeMillis();
        for (Iterator<Map.Entry<String, Stack>> it = mUnbound.entrySet().iterator(); it.hasNext(); ) {
            Map.Entry<String, Stack> e = it.next();
            if (now - e.getValue().createdAt > UNBOUND_TTL_MS) {
                AdapterLog.w(TAG, "drop unbound stack " + e.getKey() + " (top never launched)");
                it.remove();
            }
        }
    }

    /**
     * The finishing activity {@code token} hosted {@code s}: start the next
     * lower intent (top of the remaining stack) with {@code token} as caller,
     * handing the rest of the stack on.  Called BEFORE the host is terminated.
     */
    void revealNext(IBinder token, Stack s) {
        int n = s.intents.length;
        Intent next = new Intent(s.intents[n - 1]);
        if (n > 1) {
            Intent[] rest = new Intent[n - 1];
            String[] restTypes = new String[n - 1];
            System.arraycopy(s.intents, 0, rest, 0, n - 1);
            System.arraycopy(s.resolvedTypes, 0, restTypes, 0, n - 1);
            String restId = create(rest, restTypes, s.ownPackage);
            next.putExtra(EXTRA_BACK_STACK_ID, restId);
        }
        // ActivityStartController: an intent above a foreign-app activity starts
        // in a new task.  Here the activity being revealed is the one that starts
        // the rest, so the rule applies to the revealed intent itself.
        String pkg = next.getComponent() != null ? next.getComponent().getPackageName()
                : next.getPackage();
        if (pkg != null && s.ownPackage != null && !pkg.equals(s.ownPackage)) {
            next.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        }
        try {
            int rc = ActivityTaskManagerAdapter.getInstance().startActivity(null, s.ownPackage,
                    null, next, s.resolvedTypes[n - 1], token, null, -1, 0, null, null);
            AdapterLog.i(TAG, "reveal " + s.id + ": start " + next.getComponent() + " rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "reveal " + s.id + " failed", t);
        }
    }

    /** For dumps / logs. */
    int boundCount() {
        synchronized (mLock) {
            return mBound.size();
        }
    }

    ArrayList<String> boundIds() {
        synchronized (mLock) {
            ArrayList<String> ids = new ArrayList<>();
            for (Stack s : mBound.values()) ids.add(s.id);
            return ids;
        }
    }
}
