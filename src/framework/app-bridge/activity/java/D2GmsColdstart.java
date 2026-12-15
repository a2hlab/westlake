package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Target;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;

/** Bounded, same-installation retry for a classified offline GMS endpoint. */
final class D2GmsColdstart {
    private static final String GMS = "com.google.android.gms";
    private static final long COOLDOWN = TimeUnit.SECONDS.toNanos(5);
    private static final long MAX_WAIT = TimeUnit.SECONDS.toNanos(8);
    private static final int MAX_FLIGHTS = 32;

    private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
            0, 4, 10, TimeUnit.SECONDS, new SynchronousQueue<>(), job -> {
                Thread worker = new Thread(job, "D2 GMS cold-start authority");
                worker.setDaemon(true);
                return worker;
            });

    interface Installation {
        Proof open(App caller, int ownerUid) throws IOException;
    }

    interface Proof extends AutoCloseable {
        D2Installation requireCurrent() throws IOException;
        @Override void close() throws IOException;
    }

    interface Connection<T> {
        T begin(Target target, long deadline, boolean reportUnavailable, boolean coldWindow,
                D2Installation expected)
                throws IOException;
    }

    private record Generation(Key key, D2Installation installation, long deadline, boolean published) {}
    static final class Rebind {
        private volatile Generation generation;

        synchronized void published() throws IOException {
            Generation current = generation;
            if (current != null && !current.published()) {
                D2UnixSocket.remainingMillis(current.deadline());
                generation = new Generation(current.key(), current.installation(), current.deadline(), true);
            }
        }
    }

    private record Endpoint(int ownerUid, String process) {}
    private record Key(int callerUid, String targetPackage, int ownerUid, String process) {
        Endpoint endpoint() { return new Endpoint(ownerUid, process); }
    }

    private static final class Flight {
        boolean running = true;
        boolean entered;
        boolean unavailable;
        long completed;
        D2Installation result;
    }

    private final Map<Key, Flight> flights = new HashMap<>();
    private final Map<Endpoint, Flight> cooling = new HashMap<>();
    private final Installation installation;
    private final GmsHeadlessLauncher launcher;
    private final LongSupplier clock;

    D2GmsColdstart(Installation installation, GmsHeadlessLauncher launcher, LongSupplier clock) {
        this.installation = installation;
        this.launcher = launcher;
        this.clock = clock;
    }

    <T> T begin(boolean localCaller, App caller, Kind kind, Target target, long deadline,
            Rebind rebind, Connection<T> connection) throws IOException {
        if (!GmsD2Feature.enabled()) return connection.begin(target, deadline, false, false, null);
        Generation generation = rebind.generation;
        if (caller.uid == target.owner.uid
                || caller.uid / 200000 != target.owner.uid / 200000
                || !GMS.equals(target.owner.packageName) || !target.exported
                || (target.permission != null && !target.permission.isEmpty())
                || (kind != Kind.SERVICE && kind != Kind.PROVIDER)) {
            if (generation != null) throw new IOException("D2 cold-start rebind is no longer eligible");
            return connection.begin(target, deadline, false, false, null);
        }
        if (target.process.isEmpty()) {
            target = new Target(target.owner, target.component, GMS, target.exported, target.permission);
        }
        Key key = key(caller, target);
        if (generation != null) {
            if (!generation.key().equals(key)) throw new IOException("D2 rebind target changed");
            // Reconnect workers retain the original window until publication succeeds.
            boolean pending = !generation.published();
            long until = pending ? earlier(deadline, generation.deadline()) : deadline;
            if (pending) D2UnixSocket.remainingMillis(until);
            return connection.begin(target, until, false, pending, generation.installation());
        }
        if (!localCaller) return connection.begin(target, deadline, false, false, null);

        deadline = earlier(deadline, System.nanoTime() + MAX_WAIT);
        final D2Installation expected;
        try {
            return connection.begin(target, deadline, true, false, null);
        } catch (D2UnixSocket.EndpointUnavailable offline) {
            expected = wake(caller, target, deadline);
            rebind.generation = new Generation(key, expected, deadline, false);
        }
        for (int backoff = 100; ; backoff = Math.min(2 * backoff, 800)) {
            if (D2UnixSocket.remainingMillis(deadline) <= backoff) {
                throw new IOException("D2 cold-start deadline reached");
            }
            try {
                Thread.sleep(backoff);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IOException("D2 cold-start retry interrupted", interrupted);
            }
            try {
                return connection.begin(target, deadline, true, true, expected);
            } catch (D2UnixSocket.EndpointUnavailable stillOffline) {
                // Retry the authenticated endpoint under the original deadline and generation.
            }
        }
    }

    private static long earlier(long a, long b) { return a - b <= 0 ? a : b; }

    private static Key key(App caller, Target target) {
        return new Key(caller.uid, target.owner.packageName, target.owner.uid, target.process);
    }

    D2Installation wake(App caller, Target target, long deadline) throws IOException {
        Key key = key(caller, target);
        Flight flight = reserve(key, deadline);
        if (!flight.running) return flight.result;
        try {
            return D2SocketTransport.beforeDeadline(() -> launch(key, flight, caller, deadline),
                    unused -> {}, deadline, WORKERS);
        } finally {
            synchronized (this) {
                if (!flight.entered) {
                    flight.running = false;
                    flights.remove(key, flight);
                    notifyAll();
                }
            }
        }
    }

    private synchronized Flight reserve(Key key, long deadline) throws IOException {
        for (;;) {
            int waitMillis = D2UnixSocket.remainingMillis(deadline);
            long now = clock.getAsLong();
            flights.values().removeIf(flight -> expired(flight, now));
            cooling.values().removeIf(flight -> expired(flight, now));
            Flight current = flights.get(key);
            if (current == null) {
                if (cooling.containsKey(key.endpoint())) throw new IOException("D2 endpoint cooling down");
                if (flights.size() >= MAX_FLIGHTS) throw new IOException("D2 cold-start queue full");
                Flight flight = new Flight();
                flights.put(key, flight);
                return flight;
            }
            if (current.running) {
                do {
                    try {
                        wait(waitMillis);
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                        throw new IOException("D2 cold-start waiter interrupted", interrupted);
                    }
                    waitMillis = D2UnixSocket.remainingMillis(deadline);
                } while (current.running);
                // A retired leader that never called the launcher leaves no result to share.
                if (!current.entered) continue;
            }
            if (current.result == null) {
                throw new IOException(current.unavailable ? "D2 headless launch unavailable"
                        : "D2 headless launch unavailable (cooldown)");
            }
            return current;
        }
    }

    private static boolean expired(Flight flight, long now) {
        return !flight.running && now - flight.completed >= COOLDOWN;
    }

    private D2Installation launch(Key key, Flight flight, App caller, long deadline) throws IOException {
        D2Installation result = null;
        boolean unavailable = false;
        boolean cleaned = false;
        try {
            final D2Installation checked;
            try (Proof proof = installation.open(caller, key.ownerUid())) {
                checked = proof.requireCurrent();
                synchronized (this) {
                    if (!flight.running) throw new IOException("D2 cold-start leader retired");
                    D2UnixSocket.remainingMillis(deadline);
                    Flight prior = cooling.get(key.endpoint());
                    if (prior != null && !expired(prior, clock.getAsLong())) {
                        throw new IOException("D2 endpoint cooling down");
                    }
                    flight.entered = true;
                    cooling.put(key.endpoint(), flight);
                }
                GmsHeadlessLauncher.LaunchResult status = launcher.launch(checked, key.process(), deadline);
                unavailable = status == GmsHeadlessLauncher.LaunchResult.UNAVAILABLE;
                if (!unavailable) {
                    if (status != GmsHeadlessLauncher.LaunchResult.STARTED
                            && status != GmsHeadlessLauncher.LaunchResult.ALREADY_RUNNING) {
                        throw new IOException("D2 headless launch unavailable");
                    }
                    D2UnixSocket.remainingMillis(deadline);
                    proof.requireCurrent();
                }
            }
            cleaned = true;
            if (!unavailable) result = checked;
        } finally {
            synchronized (this) {
                if (flight.entered) {
                    flight.completed = clock.getAsLong();
                    boolean inTime = deadline - System.nanoTime() > 0 && !Thread.currentThread().isInterrupted();
                    flight.unavailable = unavailable && cleaned && inTime;
                    if (inTime) flight.result = result;
                    flight.running = false;
                    notifyAll();
                }
            }
        }
        if (flight.unavailable) throw new IOException("D2 headless launch unavailable");
        if (flight.result == null) throw new IOException("D2 cold-start cleanup exceeded deadline");
        return flight.result;
    }
}
