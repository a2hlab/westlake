package adapter.activity;

import adapter.core.AdapterLog;
import adapter.core.OhTokenRegistry;

import android.app.ActivityThread;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;

import java.util.ArrayList;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;

/** Keep the caller session alive while SceneBoard consumes its in-flight starts. */
final class PendingOhLaunchGate {
    static final String WANT_LAUNCH_ID = "__android_trampoline_launch_id";
    private static final long START_WINDOW_MS = 2000;
    private static final long SAME_APP_TIMEOUT_MS = 1500;
    private static final long DEFERRED_BAL_TIMEOUT_MS = 2200;
    private static final long CROSS_APP_TIMEOUT_MS = 500;
    private static final long CLOSE_RETRY_MS = 50;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final Map<IBinder, Caller> CALLERS = new WeakHashMap<>();
    private static final ThreadLocal<Integer> sLastStartRc = new ThreadLocal<>();

    static void clearLastStartRc() {
        sLastStartRc.remove();
    }

    static int lastStartRc() {
        Integer rc = sLastStartRc.get();
        return rc != null ? rc.intValue() : 0;
    }

    private static final class Caller {
        final long address;
        final ArrayList<Attempt> attempts = new ArrayList<>();
        final AtomicBoolean claimed = new AtomicBoolean();
        volatile boolean destroyed;
        BooleanSupplier close;
        Runnable timer;
        long finishTime;
        boolean expired;
        boolean closeRetriesExhausted;

        Caller(long address) {
            this.address = address;
        }
    }

    static final class Attempt {
        private final Caller caller;
        private long started = SystemClock.uptimeMillis();
        private final boolean sameApp;
        private final String launchId;
        private long timeoutMs;
        private boolean replied;
        private boolean observed;
        private boolean expired;

        private Attempt(Caller caller, boolean sameApp, String launchId) {
            this.caller = caller;
            this.sameApp = sameApp;
            this.launchId = launchId;
            this.timeoutMs = sameApp ? SAME_APP_TIMEOUT_MS : CROSS_APP_TIMEOUT_MS;
        }

        private boolean waiting() {
            return !expired && !(replied && observed);
        }

        private long deadline() {
            return caller.finishTime + timeoutMs;
        }
    }

    static boolean couldBeSameApp(String bundleName) {
        return bundleName == null || bundleName.isEmpty()
                || bundleName.equals(ActivityThread.currentPackageName());
    }

    static String launchIdFromWant(String wantJson) {
        if (wantJson == null || wantJson.isEmpty()) return null;
        try {
            Object value = new org.json.JSONObject(wantJson).opt("parameters");
            if (value instanceof String) value = new org.json.JSONObject((String) value);
            if (value instanceof org.json.JSONObject) {
                Object launchId = ((org.json.JSONObject) value).opt(WANT_LAUNCH_ID);
                if (launchId instanceof String) return (String) launchId;
            }
        } catch (org.json.JSONException ignored) {
            // A missing receipt leaves the caller on its bounded timeout path.
        }
        return null;
    }

    /** Reserve a provisional slot so finish and foreground can race the native reply. */
    static synchronized Attempt begin(long address, boolean sameApp, String launchId) {
        if (address == 0L) return null;
        IBinder token = OhTokenRegistry.findByOhToken(address);
        if (token == null) return null;
        Caller caller = CALLERS.computeIfAbsent(token, key -> new Caller(address));
        if (caller.claimed.get()) return null;
        long now = SystemClock.uptimeMillis();
        Attempt attempt = new Attempt(caller, sameApp, launchId);
        if (caller.close == null) {
            discardStale(caller, now);
        } else if (attempt.deadline() <= now) {
            return null;
        }
        caller.attempts.add(attempt);
        if (caller.close != null) {
            MAIN.removeCallbacks(caller.timer);
            postTimer(caller);
        }
        return attempt;
    }

    /**
     * r5p: Extend ONLY an active deferred own-package BAL retry guard to cover the
     * progressive 1,990 ms main-Looper retry window without changing the ordinary
     * 1,500 ms same-app trampoline timeout contract.
     */
    static synchronized void extendDeferredBalGuard(Attempt attempt) {
        if (attempt == null || !attempt.sameApp) return;
        attempt.timeoutMs = Math.max(attempt.timeoutMs, DEFERRED_BAL_TIMEOUT_MS);
        Caller caller = attempt.caller;
        if (caller.close != null && !caller.claimed.get() && caller.timer != null) {
            MAIN.removeCallbacks(caller.timer);
            postTimer(caller);
        }
    }

    static synchronized void complete(Attempt attempt, int rc) {
        sLastStartRc.set(rc);
        if (attempt == null) return;
        Caller caller = attempt.caller;
        IBinder token = OhTokenRegistry.findByOhToken(caller.address);
        if (token == null || CALLERS.get(token) != caller || caller.claimed.get()) return;
        if (rc != 0) {
            caller.attempts.remove(attempt);
        } else {
            attempt.replied = true;
            attempt.started = SystemClock.uptimeMillis();
        }
        releaseIfReady(token, caller);
    }

    static synchronized boolean isClosing(IBinder token) {
        Caller caller = CALLERS.get(token);
        return caller != null && (caller.close != null || caller.claimed.get());
    }

    /** Actual stack destruction can settle a task whose deferred close was refused. */
    static synchronized boolean canCloseEmptyTask(IBinder token) {
        Caller caller = CALLERS.get(token);
        return caller == null || (!caller.destroyed && (caller.closeRetriesExhausted
                || (caller.close == null && !caller.claimed.get())));
    }

    static boolean defer(IBinder token, BooleanSupplier close) {
        return defer(token, close, null);
    }

    static void finishAfterPause(IBinder token, long address, BooleanSupplier close) {
        Caller caller;
        synchronized (PendingOhLaunchGate.class) {
            if (defer(token, close)) return;
            // Android already accepted this finish while the V12 start was waiting for pause.
            caller = CALLERS.computeIfAbsent(token, key -> new Caller(address));
            caller.claimed.set(true);
        }
        closeIfLive(token, caller, close, false);
    }

    /** True if a close is deferred or has already been handled for this caller. */
    static synchronized boolean defer(IBinder token, BooleanSupplier close, Runnable onDeferred) {
        Caller caller = CALLERS.get(token);
        if (caller == null) return false;
        if (isClosing(token)) return true;
        caller.finishTime = SystemClock.uptimeMillis();
        discardStale(caller, caller.finishTime);
        if (caller.attempts.isEmpty()) {
            CALLERS.remove(token);
            return false;
        }
        caller.close = close;
        caller.timer = () -> timeout(token, caller);
        if (postTimer(caller)) {
            if (onDeferred != null) onDeferred.run();
            return true;
        }
        CALLERS.remove(token);  // looper exiting: let the original caller close synchronously
        return false;
    }

    private static void discardStale(Caller caller, long now) {
        caller.attempts.removeIf(a -> !a.waiting() || (a.replied && now - a.started > START_WINDOW_MS));
    }

    static synchronized void activated(IBinder other, String launchId) {
        if (other == null || launchId == null) return;
        for (IBinder token : new ArrayList<>(CALLERS.keySet())) {
            Caller caller = CALLERS.get(token);
            if (caller == null || caller.claimed.get()) continue;
            for (Attempt attempt : caller.attempts) {
                if (launchId.equals(attempt.launchId) && token != other) {
                    attempt.observed = true;
                    releaseIfReady(token, caller);
                    break;
                }
            }
        }
    }

    private static void releaseIfReady(IBinder token, Caller caller) {
        if (caller.close == null) {
            discardStale(caller, SystemClock.uptimeMillis());
            if (caller.attempts.isEmpty()) CALLERS.remove(token, caller);
        } else if (caller.attempts.stream().noneMatch(Attempt::waiting)) {
            BooleanSupplier close = caller.close;
            MAIN.post(() -> dispatch(token, caller, close));
        }
    }

    private static boolean postTimer(Caller caller) {
        long deadline = caller.attempts.stream().filter(Attempt::waiting)
                .mapToLong(Attempt::deadline).min().orElse(caller.finishTime);
        return MAIN.postDelayed(caller.timer, Math.max(0, deadline - SystemClock.uptimeMillis()));
    }

    private static void timeout(IBinder token, Caller caller) {
        BooleanSupplier close;
        synchronized (PendingOhLaunchGate.class) {
            if (caller.claimed.get()) return;
            long now = SystemClock.uptimeMillis();
            for (Attempt attempt : caller.attempts) {
                if (attempt.waiting() && attempt.deadline() <= now) {
                    attempt.expired = true;
                    caller.expired = true;
                }
            }
            if (caller.attempts.stream().anyMatch(Attempt::waiting) && postTimer(caller)) return;
            close = caller.close;
        }
        if (close != null) dispatch(token, caller, close);
    }

    static synchronized void destroyed(IBinder token) {
        if (token == null) return;
        // INITIAL can beat the registration or the synchronous StartAbility reply.
        Caller caller = CALLERS.computeIfAbsent(token, key -> new Caller(0L));
        caller.destroyed = true;
        caller.claimed.set(true);
        if (caller.timer != null) MAIN.removeCallbacks(caller.timer);
        caller.timer = null;
        caller.close = null;
        caller.attempts.clear();
    }

    static synchronized boolean isDestroyed(IBinder token) {
        Caller caller = CALLERS.get(token);
        return caller != null && caller.destroyed;
    }

    /** The session IPC can deliver INITIAL or lose the token before it reports failure. */
    static synchronized boolean canSendAmsFallback(IBinder token, long address) {
        return address != 0L && token != null && !isDestroyed(token)
                && OhTokenRegistry.findByOhToken(address) == token;
    }

    private static void dispatch(IBinder token, Caller caller, BooleanSupplier close) {
        boolean expired;
        synchronized (PendingOhLaunchGate.class) {
            if (caller.attempts.stream().anyMatch(Attempt::waiting)) return;
            if (caller.claimed.getAndSet(true)) return;
            if (caller.timer != null) MAIN.removeCallbacks(caller.timer);
            caller.timer = null;
            caller.close = null;
            caller.attempts.clear();
            expired = caller.expired;
        }
        if (expired) AdapterLog.partial("OH_Task", "OH launch activation timeout; closing caller");
        closeIfLive(token, caller, close, false);
    }

    private static void closeIfLive(IBinder token, Caller caller, BooleanSupplier close, boolean retry) {
        if (retry) {
            synchronized (PendingOhLaunchGate.class) {
                caller.timer = null;
            }
        }
        // Never call OH under the gate monitor; the token may have died in the meantime.
        if (OhTokenRegistry.findByOhToken(caller.address) != token) return;
        if (caller.destroyed) return;
        if (close.getAsBoolean()) return;
        synchronized (PendingOhLaunchGate.class) {
            if (caller.destroyed) return;
            if (!retry) {
                caller.timer = () -> closeIfLive(token, caller, close, true);
                if (MAIN.postDelayed(caller.timer, CLOSE_RETRY_MS)) return;
            }
            // Keep the claim for this weakly keyed token after the retry budget is exhausted.
            caller.closeRetriesExhausted = true;
            caller.timer = null;
        }
        AdapterLog.partial("OH_Task", "OH refused deferred close; finished task remains excluded from reuse");
    }

    private PendingOhLaunchGate() {}
}
