package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Target;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.IOException;
import java.net.ConnectException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

public final class ColdstartTest {
    private static final String GMS = "com.google.android.gms";
    private static final App APP = new App("test.endpoint", android.os.Process.myUid());
    private static final App OWNER = new App(GMS, 20000102);
    private static final Target TARGET = new Target(OWNER, GMS + "/.Service", "", true, null);
    private static final D2Installation INSTALLED = installation(9);

    private static D2Installation installation(long updated) {
        return new D2Installation(GMS, OWNER.uid, 100, 42, "/apk",
                "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402", 1, updated, 6, List.of(GMS));
    }

    private static long deadline() { return System.nanoTime() + TimeUnit.SECONDS.toNanos(4); }

    private static void check(boolean result, String label) {
        if (!result) throw new AssertionError(label);
    }

    private static void await(CountDownLatch latch) throws IOException {
        try {
            if (!latch.await(4, TimeUnit.SECONDS)) throw new IllegalStateException("fixture synchronization timed out");
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IOException(interrupted);
        }
    }

    private interface Action { void run() throws IOException; }

    private static void refused(Action action, String label) {
        try {
            action.run();
        } catch (IOException expected) {
            return;
        }
        throw new AssertionError(label);
    }

    private static D2GmsColdstart.Proof proof() {
        return new D2GmsColdstart.Proof() {
            public D2Installation requireCurrent() { return INSTALLED; }
            public void close() {}
        };
    }

    private static void disabled() {
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> {
            throw new AssertionError("OFF read installation");
        }, (i, p, d) -> {
            throw new AssertionError("OFF launcher entry");
        }, System::nanoTime);
        for (Kind kind : Kind.values()) {
            long until = deadline();
            IOException legacy = new ConnectException("legacy offline");
            try {
                cold.begin(true, APP, kind, TARGET, until, new D2GmsColdstart.Rebind(),
                        (target, passed, detect, coldWindow, expected) -> {
                            check(target == TARGET && until == passed && !detect && !coldWindow && expected == null,
                                    "OFF changed normal connect");
                            throw legacy;
                        });
                throw new AssertionError("OFF returned success");
            } catch (IOException actual) {
                check(actual == legacy, "OFF changed legacy failure");
            }
        }
        PackageManagerAdapter.installed = INSTALLED;
        int before = PackageManagerAdapter.reads;
        check(PackageManagerAdapter.d2ReadGmsColdstartTarget(APP.packageName, APP.uid, OWNER.uid) == null
                && PackageManagerAdapter.reads == before, "OFF touched BMS");
    }

    private static void routing() throws IOException {
        AtomicInteger launches = new AtomicInteger();
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> proof(), (i, p, d) -> {
            check(GMS.equals(p), "empty process did not resolve for launcher");
            launches.incrementAndGet();
            return GmsHeadlessLauncher.LaunchResult.STARTED;
        }, System::nanoTime);
        for (Target refused : List.of(
                new Target(OWNER, "private", GMS, false, null),
                new Target(OWNER, "permission", GMS, true, "permission"),
                new Target(new App(GMS, 20200102), "other-user", GMS, true, null),
                new Target(new App("other.app", OWNER.uid), "other-target", GMS, true, null),
                new Target(new App(GMS, APP.uid), "same-uid", GMS, true, null))) {
            cold.begin(true, APP, Kind.SERVICE, refused, deadline(), new D2GmsColdstart.Rebind(),
                    (target, d, detect, coldWindow, expected) -> {
                        check(!detect && expected == null && target == refused, "ineligible target entered cold retry");
                        return null;
                    });
        }
        cold.begin(false, APP, Kind.SERVICE, TARGET, deadline(), new D2GmsColdstart.Rebind(),
                (target, d, detect, coldWindow, expected) -> {
                    check(!detect, "foreign Binder caller triggered cold-start");
                    return null;
                });
        for (Kind kind : List.of(Kind.OBSERVER, Kind.RECEIVER)) {
            cold.begin(true, APP, kind, TARGET, deadline(), new D2GmsColdstart.Rebind(),
                    (target, d, detect, coldWindow, expected) -> {
                        check(!detect, "callback kind entered cold start");
                        return null;
                    });
        }
        AtomicInteger attempts = new AtomicInteger();
        AtomicLong firstLimit = new AtomicLong();
        long callerLimit = System.nanoTime() + TimeUnit.SECONDS.toNanos(30);
        D2GmsColdstart.Rebind rebind = new D2GmsColdstart.Rebind();
        D2GmsColdstart.Connection<Boolean> connect = (target, until, detect, coldWindow, expected) -> {
            check(GMS.equals(target.process), "empty process did not resolve for address");
            switch (attempts.getAndIncrement()) {
                case 0:
                    check(detect && !coldWindow && expected == null && until < callerLimit
                            && until - System.nanoTime() <= TimeUnit.SECONDS.toNanos(8), "offline detection window");
                    firstLimit.set(until);
                    throw new D2UnixSocket.EndpointUnavailable("fixture offline");
                case 1:
                    check(detect && coldWindow && INSTALLED.equals(expected) && until == firstLimit.get(), "retry changed generation");
                    return true;
                case 2:
                    check(!detect && coldWindow && INSTALLED.equals(expected) && until == firstLimit.get(),
                            "pending rebind lost generation/deadline");
                    return true;
                default:
                    check(!detect && !coldWindow && INSTALLED.equals(expected) && until == callerLimit,
                            "ordinary rebind still bounded by the finished cold launch");
                    return true;
            }
        };
        check(cold.begin(true, APP, Kind.SERVICE, TARGET, callerLimit, rebind, connect), "cold retry");
        check(cold.begin(true, APP, Kind.SERVICE, TARGET, callerLimit, rebind, connect), "pending rebind");
        rebind.published();
        check(cold.begin(true, APP, Kind.SERVICE, TARGET, callerLimit, rebind, connect), "established rebind");
        check(launches.get() == 1, "rebind repeated launch");
        Target provider = new Target(OWNER, GMS + ".provider", "provider", true, null);
        AtomicInteger providerAttempts = new AtomicInteger();
        D2GmsColdstart providerCold = new D2GmsColdstart((a, u) -> proof(),
                (i, p, d) -> GmsHeadlessLauncher.LaunchResult.STARTED, System::nanoTime);
        check(providerCold.begin(true, APP, Kind.PROVIDER, provider, deadline(), new D2GmsColdstart.Rebind(),
                (t, d, detect, coldWindow, expected) -> {
                    check(detect, "eligible provider did not enter cold start");
                    if (providerAttempts.getAndIncrement() == 0) throw new D2UnixSocket.EndpointUnavailable("provider");
                    return coldWindow && INSTALLED.equals(expected);
                }), "provider lost authenticated retry");
        refused(() -> cold.begin(true, APP, Kind.PROVIDER, TARGET, deadline(), new D2GmsColdstart.Rebind(),
                (t, d, detect, coldWindow, expected) -> { throw new IOException("not offline"); }), "unknown admitted");
        check(launches.get() == 1, "nonoffline error launched");
    }

    private static void expiredRebind(String address) throws Exception {
        AtomicInteger launches = new AtomicInteger();
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> proof(), (i, p, d) -> {
            launches.incrementAndGet();
            return GmsHeadlessLauncher.LaunchResult.STARTED;
        }, System::nanoTime);
        long coldUntil = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        D2GmsColdstart.Rebind rebind = new D2GmsColdstart.Rebind();
        App socketOwner = new App(GMS, HostNative.uid());
        Target socketTarget = new Target(socketOwner, TARGET.component, GMS, true, null);
        D2SocketTransport transport = new D2SocketTransport(t -> address, Kind.SERVICE, "", null,
                (socket, peer, target) -> () -> {});
        CountDownLatch finishRead = new CountDownLatch(1);
        try (D2UnixSocket listener = D2UnixSocket.listen(address)) {
            FutureTask<Void> server = new FutureTask<>(() -> {
                try (D2UnixSocket socket = listener.accept(); D2Frame hello = socket.receiveHandshake(coldUntil)) {
                    check(hello != null && hello.type == D2Frame.HELLO, "missing cold-start HELLO");
                    socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, new byte[] {2}), coldUntil);
                    long delay = coldUntil + TimeUnit.MILLISECONDS.toNanos(20) - System.nanoTime();
                    if (delay > 0) TimeUnit.NANOSECONDS.sleep(delay);
                    try {
                        socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, new byte[17]), deadline());
                    } catch (IOException closedAtDeadline) {
                        // The caller may already have closed its expired handshake.
                    }
                    await(finishRead);
                }
                return null;
            });
            Thread peer = new Thread(server, "cold-start peer");
            peer.setDaemon(true);
            peer.start();
            try (var accepted = cold.begin(true, APP, Kind.SERVICE, TARGET, coldUntil, rebind,
                    (t, d, detect, window, expected) -> {
                        if (expected == null) throw new D2UnixSocket.EndpointUnavailable("offline fixture");
                        return transport.begin(APP, socketTarget, d, detect, window);
                    })) {
                check(cold.begin(false, APP, Kind.SERVICE, TARGET, deadline(), rebind,
                        (target, until, detect, coldWindow, expected) -> {
                            check(!detect && coldWindow && until == coldUntil && INSTALLED.equals(expected),
                                    "pending reconnect lost generation or deadline after caller scope changed");
                            return true;
                        }), "pending reconnect refused within original window");
                refused(() -> {
                    try (D2Channel ignored = accepted.finish().channel()) {}
                }, "ACCEPTED granted a fresh publication window");
            } finally {
                finishRead.countDown();
            }
            server.get(4, TimeUnit.SECONDS);
        }
        refused(rebind::published, "late finish published the expired generation");
        for (boolean local : new boolean[] {true, false}) {
            refused(() -> cold.begin(local, APP, Kind.SERVICE, TARGET, deadline(), rebind,
                    (target, until, detect, coldWindow, expected) -> {
                        throw new AssertionError("expired pending reconnect reached transport");
                    }), "expired pending reconnect");
        }
        check(launches.get() == 1, "expired pending reconnect repeated launch");
    }

    private static void installation() throws IOException {
        for (String scenario : List.of("valid", "missing-v9", "replacement", "changed-files", "late-v9", "late-apk")) {
            PackageManagerAdapter.installed = scenario.equals("missing-v9") ? null : INSTALLED;
            PackageManagerAdapter.reads = AndroidPackageResolver.opened = AndroidPackageResolver.closed = 0;
            AndroidPackageResolver.changed = scenario.equals("changed-files");
            AndroidPackageResolver.hook = () -> {
                if (scenario.equals("replacement")) PackageManagerAdapter.installed = installation(10);
            };
            D2GmsColdstart cold = new D2GmsColdstart(new D2GmsInstallation(), (i, p, d) -> {
                check(scenario.equals("valid") || scenario.startsWith("late-"), "unverified installation launched: " + scenario);
                check(AndroidPackageResolver.opened == 1 && AndroidPackageResolver.closed == 0
                        && PackageManagerAdapter.reads == 2, "wrong V9/FD order");
                if (scenario.equals("late-v9")) PackageManagerAdapter.installed = installation(10);
                if (scenario.equals("late-apk")) AndroidPackageResolver.changed = true;
                return GmsHeadlessLauncher.LaunchResult.STARTED;
            }, System::nanoTime);
            if (scenario.equals("valid")) {
                check(INSTALLED.equals(cold.wake(APP, TARGET, deadline())), "valid install refused");
            } else {
                refused(() -> cold.wake(APP, TARGET, deadline()), scenario);
            }
            check(AndroidPackageResolver.opened == AndroidPackageResolver.closed, "leaked APK set");
        }
    }

    private static void requiredSplits() throws IOException {
        record Case(String name, boolean typed, boolean requiresSplit, String split, boolean allowed) {}
        for (var row : List.of(new Case("complete", true, true, "abi", true),
                new Case("missing-required-type", true, true, "other", false),
                new Case("missing-untyped-split", false, true, null, false),
                new Case("base-only", false, false, null, true))) {
            Path dir = Files.createTempDirectory("required-splits-").toRealPath();
            Files.writeString(dir.resolve("base.apk"), "fixture base");
            if (row.split() != null) Files.writeString(dir.resolve("split_" + row.split() + ".apk"), "fixture split");
            AndroidPackageResolver.setSplitManifests(row.typed(), row.requiresSplit());
            PackageManagerAdapter.installed = new D2Installation(GMS, OWNER.uid, 100, 42, dir.toString(),
                    AndroidPackageResolver.splitTestPin(), 1, 9, 6, List.of(GMS));
            AtomicInteger launches = new AtomicInteger();
            D2GmsColdstart cold = new D2GmsColdstart(new D2GmsInstallation(), (i, p, d) -> {
                launches.incrementAndGet();
                return GmsHeadlessLauncher.LaunchResult.STARTED;
            }, System::nanoTime);
            if (row.allowed()) {
                check(PackageManagerAdapter.installed.equals(cold.wake(APP, TARGET, deadline())),
                        "complete APK set rejected: " + row.name());
            } else {
                refused(() -> cold.wake(APP, TARGET, deadline()), "incomplete APK set accepted: " + row.name());
            }
            check(launches.get() == (row.allowed() ? 1 : 0), "launcher used the wrong APK set: " + row.name());
            check(AndroidPackageResolver.openDescriptors() == 0, "split verification leaked descriptors");
        }
    }

    private static void v9() {
        var i = INSTALLED;
        PackageManagerAdapter.installed = i;
        int reads = PackageManagerAdapter.reads;
        for (int uid : new int[] {-1, APP.uid, OWNER.uid + 200000}) {
            check(PackageManagerAdapter.d2ReadGmsColdstartTarget(APP.packageName, APP.uid, uid) == null,
                    "invalid target UID entered V9: " + uid);
        }
        check(PackageManagerAdapter.d2ReadGmsColdstartTarget("not.caller", APP.uid, OWNER.uid) == null
                && PackageManagerAdapter.d2ReadGmsColdstartTarget(APP.packageName, APP.uid + 1, OWNER.uid) == null
                && PackageManagerAdapter.reads == reads, "impostor reached V9");
        for (var wrong : List.of(
                new D2Installation("other.app", i.uid(), 100, 42, "/apk", i.fingerprint(), 1, 9, 6, List.of(GMS)),
                new D2Installation(GMS, i.uid() + 1, 100, 42, "/apk", i.fingerprint(), 1, 9, 6, List.of(GMS)),
                new D2Installation(GMS, i.uid(), 101, 42, "/apk", i.fingerprint(), 1, 9, 6, List.of(GMS)),
                new D2Installation(GMS, i.uid(), 100, 0, "/apk", i.fingerprint(), 1, 9, 6, List.of(GMS)),
                new D2Installation(GMS, i.uid(), 100, 42, "/apk", i.fingerprint(), 1, 9, 1L << 32, List.of(GMS)),
                new D2Installation(GMS, i.uid(), 100, 42, "/apk", "other", 1, 9, 6, List.of(GMS)))) {
            PackageManagerAdapter.installed = wrong;
            check(PackageManagerAdapter.d2ReadGmsColdstartTarget(APP.packageName, APP.uid, OWNER.uid) == null,
                    "V9 accepted wrong identity: " + wrong);
        }
        PackageManagerAdapter.installed = i;
        check(PackageManagerAdapter.d2ReadGmsColdstartTarget(APP.packageName, APP.uid, OWNER.uid) == i,
                "V9 rejected exact identity");
        PackageManagerAdapter.checkCatalogue(i);
    }

    private static void apk() throws IOException {
        byte[] official = "official fixture signer".getBytes(StandardCharsets.UTF_8);
        byte[] other = "untrusted fixture signer".getBytes(StandardCharsets.UTF_8);
        String digest = "f42bd46fe6457b96062db4ea4083cf1a0e88c002be16eec55ae488884b2c0d2d";
        var base = new AndroidPackageResolver.Apk(GMS, 6, null);
        var split = new AndroidPackageResolver.Apk(GMS, 6, "x86");
        var splits = new HashSet<String>();
        AndroidPackageResolver.checkMember(INSTALLED, "base.apk", base, splits, digest, official);
        AndroidPackageResolver.checkMember(INSTALLED, "split_x86.apk", split, splits, digest, official);
        AndroidPackageResolver.requireBase(splits);
        refused(() -> AndroidPackageResolver.requireBase(new HashSet<>(List.of("x86"))), "missing base admitted");
        refused(() -> AndroidPackageResolver.checkMember(INSTALLED, "second.apk", split, splits, digest, official),
                "duplicate split admitted");
        record Case(String name, String file, AndroidPackageResolver.Apk apk, byte[][] signers) {}
        for (var row : List.of(
                new Case("another package", "base.apk", new AndroidPackageResolver.Apk("other", 6, null),
                        new byte[][] {official}),
                new Case("high version bits", "base.apk", new AndroidPackageResolver.Apk(GMS, (1L << 32) + 6, null),
                        new byte[][] {official}),
                new Case("split as base", "base.apk", split, new byte[][] {official}),
                new Case("wrong signer", "base.apk", base, new byte[][] {other}),
                new Case("multiple signers", "base.apk", base, new byte[][] {official, other}))) {
            refused(() -> AndroidPackageResolver.checkMember(
                    INSTALLED, row.file(), row.apk(), new HashSet<>(), digest, row.signers()), row.name());
        }
    }

    private static void cooldown() throws IOException {
        AtomicLong fake = new AtomicLong();
        AtomicInteger calls = new AtomicInteger();
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> proof(), (i, p, d) -> {
            calls.incrementAndGet();
            return GmsHeadlessLauncher.LaunchResult.REJECTED;
        }, fake::get);
        refused(() -> cold.wake(APP, TARGET, System.nanoTime() - 1), "expired request admitted");
        check(calls.get() == 0, "expired request launched");
        refused(() -> cold.wake(APP, TARGET, deadline()), "unavailable launcher admitted");
        refused(() -> cold.wake(APP, TARGET, deadline()), "cooldown admitted");
        check(calls.get() == 1, "cooldown entry repeated");
        refused(() -> cold.wake(new App("another.app", APP.uid + 1), TARGET, deadline()), "other caller result");
        check(calls.get() == 1, "other caller bypassed endpoint cooldown");
        refused(() -> cold.wake(APP, new Target(OWNER, TARGET.component, GMS + ".unstable", true, null),
                deadline()), "other process result");
        check(calls.get() == 2, "cooldown reused across processes");
        fake.set(TimeUnit.SECONDS.toNanos(5));
        refused(() -> cold.wake(APP, TARGET, deadline()), "unavailable launcher after cooldown");
        check(calls.get() == 3, "expired cooldown persisted");
        D2GmsColdstart unavailable = new D2GmsColdstart((a, u) -> {
            calls.incrementAndGet();
            return proof();
        }, GmsHeadlessLauncher.UNAVAILABLE, fake::get);
        refused(() -> unavailable.wake(APP, TARGET, deadline()), "missing launcher acquired binding");
        refused(() -> unavailable.wake(APP, TARGET, deadline()), "second missing launcher acquired binding");
        check(calls.get() == 4, "missing launcher bypassed endpoint cooldown");
    }

    private static void transportPolicy() throws IOException {
        PackageManagerAdapter.installed = INSTALLED;
        AndroidPackageResolver.changed = false;
        AndroidPackageResolver.hook = () -> {};
        int self = APP.uid;
        int pid = android.os.Process.myPid();
        record Caller(int uid, int pid, boolean scope, boolean eligible) {}
        for (var caller : List.of(new Caller(self, pid, false, true), new Caller(self, pid + 1, false, false),
                new Caller(self + 1, pid, false, false), new Caller(self, pid, true, false))) {
            long saved = android.os.Binder.clearCallingIdentity();
            int reads = PackageManagerAdapter.reads;
            try {
                android.os.Binder.restoreCallingIdentity((long) caller.uid() << 32 | caller.pid());
                TransportPolicy.D2OperationPermission.scoped = caller.scope();
                try {
                    TransportPolicy.begin(APP, TARGET);
                    throw new AssertionError("production unavailable launcher opened the endpoint");
                } catch (IOException refusal) {
                    check(caller.eligible() ? refusal.getMessage().equals("D2 headless launch unavailable")
                            : refusal.getMessage().equals("offline fixture"), "wrong transport refusal");
                }
                check(PackageManagerAdapter.reads - reads == (caller.eligible() ? 2 : 0),
                        "unauthenticated caller entered cold start, or legitimate one skipped");
            } finally {
                android.os.Binder.restoreCallingIdentity(saved);
                TransportPolicy.D2OperationPermission.scoped = false;
            }
        }
    }

    private static void callerKey() throws Exception {
        App other = new App("other.app", APP.uid + 1);
        CountDownLatch firstRead = new CountDownLatch(1);
        CountDownLatch secondRead = new CountDownLatch(1);
        CountDownLatch completeFirst = new CountDownLatch(1);
        CountDownLatch completeSecond = new CountDownLatch(1);
        AtomicInteger launches = new AtomicInteger();
        D2GmsColdstart cold = new D2GmsColdstart((caller, uid) -> {
            if (caller == APP) {
                firstRead.countDown();
                await(completeFirst);
            } else {
                secondRead.countDown();
                await(completeSecond);
            }
            return proof();
        }, (i, p, d) -> {
            launches.incrementAndGet();
            return GmsHeadlessLauncher.LaunchResult.STARTED;
        }, () -> 0);
        FutureTask<D2Installation> one = new FutureTask<>(() -> cold.wake(APP, TARGET, deadline()));
        FutureTask<D2Installation> two = new FutureTask<>(() -> cold.wake(other, TARGET, deadline()));
        Thread first = new Thread(one, "first");
        Thread second = new Thread(two, "second");
        first.start();
        try {
            await(firstRead);
            second.start();
            // A wrong key parks inside the shared-flight reservation. The right
            // key reaches its own authority worker while the first worker is held.
            long stop = deadline();
            while (!secondRead.await(1, TimeUnit.MILLISECONDS)) {
                boolean inWait = false;
                for (StackTraceElement frame : second.getStackTrace()) {
                    inWait |= frame.getClassName().equals("java.lang.Object") && frame.getMethodName().startsWith("wait");
                    check(!inWait || !frame.getClassName().equals(D2GmsColdstart.class.getName())
                            || !frame.getMethodName().equals("reserve"), "different caller UID joined the first flight");
                }
                if (stop - System.nanoTime() <= 0) throw new IllegalStateException("second authority stalled");
            }
            completeFirst.countDown();
            check(INSTALLED.equals(one.get(4, TimeUnit.SECONDS)), "first generation absent");
            completeSecond.countDown();
            try {
                two.get(4, TimeUnit.SECONDS);
                throw new AssertionError("second caller entered same owner's cooling endpoint");
            } catch (ExecutionException refused) {
                check(refused.getCause() instanceof IOException && launches.get() == 1,
                        "concurrent endpoint cooldown lost");
            }
        } finally {
            completeFirst.countDown();
            completeSecond.countDown();
            first.interrupt();
            second.interrupt();
        }
    }

    private static void concurrent(boolean cancelLeader) throws Exception {
        AtomicInteger verify = new AtomicInteger();
        AtomicInteger launches = new AtomicInteger();
        CountDownLatch leaderEntered = new CountDownLatch(1);
        CountDownLatch waiting = new CountDownLatch(1);
        CountDownLatch continueLeader = new CountDownLatch(1);
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> {
            if (verify.incrementAndGet() == 1) {
                leaderEntered.countDown();
                await(continueLeader);
            }
            return proof();
        }, (i, p, d) -> {
            launches.incrementAndGet();
            return GmsHeadlessLauncher.LaunchResult.STARTED;
        }, () -> {
            if (Thread.currentThread().getName().equals("waiter")) waiting.countDown();
            return 0;
        });
        FutureTask<D2Installation> leader = new FutureTask<>(() -> {
            try {
                return cold.wake(APP, TARGET, deadline());
            } catch (IOException interrupted) {
                if (!cancelLeader) throw interrupted;
                return null;
            }
        });
        FutureTask<D2Installation> waiter = new FutureTask<>(() -> cold.wake(APP, TARGET, deadline()));
        Thread lead = new Thread(leader, "leader");
        Thread joined = new Thread(waiter, "waiter");
        lead.start();
        try {
            await(leaderEntered);
            joined.start();
            await(waiting);
            refused(() -> cold.wake(APP, TARGET, System.nanoTime() - 1), "expired waiter joined");
            if (cancelLeader) lead.interrupt(); else continueLeader.countDown();
            try {
                check(INSTALLED.equals(waiter.get(4, TimeUnit.SECONDS)), "waiting caller failed");
            } catch (ExecutionException failure) {
                if (failure.getCause() instanceof IOException) {
                    throw new AssertionError("waiting caller did not inherit the attempt", failure);
                }
                throw failure;
            }
            check(cancelLeader ? leader.get(4, TimeUnit.SECONDS) == null
                    : INSTALLED.equals(leader.get(4, TimeUnit.SECONDS)), "leader result");
            check(launches.get() == 1 && verify.get() == (cancelLeader ? 2 : 1), "dedup/takeover");
        } finally {
            continueLeader.countDown();
            lead.interrupt();
            joined.interrupt();
        }
    }

    private static IOException flightFailure(FutureTask<D2Installation> task, String label) throws Exception {
        try {
            task.get(4, TimeUnit.SECONDS);
        } catch (ExecutionException failure) {
            if (failure.getCause() instanceof IOException io) return io;
            throw failure;
        }
        throw new AssertionError(label + " read a successful generation");
    }

    private enum Cleanup { OK, ERROR, EXPIRED }

    private static void cleanupOutcome(boolean unavailable, Cleanup cleanup, boolean expireWhileJoined) throws Exception {
        boolean expired = cleanup == Cleanup.EXPIRED;
        long cooldown = TimeUnit.SECONDS.toNanos(5);
        AtomicInteger launches = new AtomicInteger();
        AtomicLong cooldownClock = new AtomicLong();
        AtomicReference<Thread> launcherThread = new AtomicReference<>();
        CountDownLatch closing = new CountDownLatch(1);
        CountDownLatch waiting = new CountDownLatch(1);
        CompletableFuture<Void> allowClose = new CompletableFuture<>();
        D2GmsColdstart cold = new D2GmsColdstart((a, u) -> new D2GmsColdstart.Proof() {
            private final boolean first = launches.get() == 0;

            public D2Installation requireCurrent() { return INSTALLED; }

            public void close() throws IOException {
                if (!first) return;
                closing.countDown();
                allowClose.join();
                // A slow close can finish even after the worker's cancellation interrupt.
                if (expired) Thread.interrupted();
                if (cleanup == Cleanup.ERROR) throw new IOException("fixture proof close failed");
            }
        }, (i, p, d) -> {
            launcherThread.set(Thread.currentThread());
            if (launches.incrementAndGet() == 1 && unavailable) return GmsHeadlessLauncher.LaunchResult.UNAVAILABLE;
            return GmsHeadlessLauncher.LaunchResult.STARTED;
        }, () -> {
            if (Thread.currentThread().getName().equals("cleanup waiter")) waiting.countDown();
            // Stamp completion at zero and move the clock forward before the joined caller can wake.
            if (expireWhileJoined && Thread.currentThread() == launcherThread.get()
                    && cooldownClock.compareAndSet(0, cooldown)) return 0;
            return cooldownClock.get();
        });
        long leaderDeadline = expired ? System.nanoTime() + TimeUnit.SECONDS.toNanos(2) : deadline();
        FutureTask<D2Installation> leader = new FutureTask<>(() -> cold.wake(APP, TARGET, leaderDeadline));
        FutureTask<D2Installation> waiter = new FutureTask<>(() -> cold.wake(APP, TARGET, deadline()));
        Thread lead = new Thread(leader, "cleanup leader");
        Thread joined = new Thread(waiter, "cleanup waiter");
        lead.start();
        try {
            await(closing);
            joined.start();
            await(waiting);
            if (!expired) allowClose.complete(null);
            IOException failed = flightFailure(leader, "leader");
            if (expired) {
                // The timed wait rounds down to milliseconds. Hold close until the absolute cutoff.
                long remaining;
                while ((remaining = leaderDeadline - System.nanoTime()) > 0) {
                    TimeUnit.NANOSECONDS.sleep(remaining);
                }
            }
            allowClose.complete(null);
            IOException joinedFailure = flightFailure(waiter, "joined waiter");
            check(launches.get() == 1, "joined waiter triggered a second launch");
            String expected = switch (cleanup) {
                case OK -> "D2 headless launch unavailable";
                case ERROR -> "fixture proof close failed";
                case EXPIRED -> "D2 handshake timed out";
            };
            check(expected.equals(failed.getMessage()), "wrong leader failure: " + failed);
            if (!expireWhileJoined) {
                cooldownClock.set(cooldown - 1);
                refused(() -> cold.wake(APP, TARGET, deadline()), "completed flight lost same-key cooldown");
                App other = new App("other.caller", APP.uid + 1);
                refused(() -> cold.wake(other, TARGET, deadline()), "completed flight lost shared endpoint cooldown");
                check(launches.get() == 1, "second launch before cooldown expired");
                cooldownClock.set(cooldown);
            }
            String shared = cleanup == Cleanup.OK ? "D2 headless launch unavailable"
                    : "D2 headless launch unavailable (cooldown)";
            check(shared.equals(joinedFailure.getMessage()), "joined waiter lost its flight outcome");
            check(INSTALLED.equals(cold.wake(APP, TARGET, deadline())) && launches.get() == 2,
                    "fresh request did not start one new flight");
        } finally {
            allowClose.complete(null);
            lead.interrupt();
            joined.interrupt();
        }
    }

    private static void errno() throws IOException {
        HostNative.uid();
        for (String name : List.of("ENOENT", "ECONNREFUSED", "EACCES", "EPERM", "ETIMEDOUT",
                "EINVAL", "EAGAIN", "ENETUNREACH", "ECONNRESET")) {
            for (boolean report : new boolean[] {false, true}) {
                try (D2UnixSocket ignored = D2UnixSocket.connect("/" + name, deadline(), report)) {
                    throw new AssertionError("fault connected: " + name);
                } catch (IOException error) {
                    boolean offline = name.equals("ENOENT") || name.equals("ECONNREFUSED");
                    check((error instanceof D2UnixSocket.EndpointUnavailable) == (offline && report),
                            "wrong offline classification " + name + " " + report);
                    check((error instanceof ConnectException) == (offline && !report), "legacy errno " + name);
                }
            }
        }
    }

    private static void legacyJni() throws IOException {
        HostNative.uid();
        try (D2UnixSocket ignored = D2UnixSocket.connect("/ENOENT", deadline(), true)) {
            throw new AssertionError("missing endpoint connected");
        } catch (ConnectException expected) {
            // Old bridge still refuses; its error never grants cold start.
        } catch (UnsatisfiedLinkError missing) {
            throw new AssertionError("missing optional JNI symbol escaped", missing);
        }
    }

    public static void main(String[] args) throws Exception {
        switch (args[0]) {
            case "off": disabled(); break;
            case "route": routing(); break;
            case "expired-rebind": expiredRebind(args[1]); break;
            case "install": installation(); break;
            case "v9": v9(); break;
            case "apk": apk(); break;
            case "required-splits": requiredSplits(); break;
            case "fds": AndroidPackageResolver.checkApkFiles(Files.createTempDirectory("fds-").toRealPath()); break;
            case "transport": transportPolicy(); break;
            case "cooldown": cooldown(); break;
            case "caller-key": callerKey(); break;
            case "join": concurrent(false); break;
            case "takeover": concurrent(true); break;
            case "close-error": cleanupOutcome(false, Cleanup.ERROR, false); break;
            case "close-expired": cleanupOutcome(false, Cleanup.EXPIRED, false); break;
            case "unavailable-clean": cleanupOutcome(true, Cleanup.OK, false); break;
            case "unavailable-close-error": cleanupOutcome(true, Cleanup.ERROR, false); break;
            case "unavailable-close-expired": cleanupOutcome(true, Cleanup.EXPIRED, false); break;
            case "unavailable-cooled-join": cleanupOutcome(true, Cleanup.OK, true); break;
            case "errno": errno(); break;
            case "legacy-jni": legacyJni(); break;
            default: throw new IllegalArgumentException(args[0]);
        }
        System.out.println("UR1-636-A PASS " + args[0]);
    }
}
