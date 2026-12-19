package adapter.activity;

import adapter.activity.D2OperationPermission.Decision;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.packagemanager.PackageManagerAdapter;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import android.os.StrictMode;
import android.permission.PermissionManager;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Target;

import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

final class D2Hardening {
    private static final String TARGET = "test.endpoint";
    private static final Peer PEER = new Peer(20010001, 3500);
    private static final PackageManagerAdapter.D2Installation INSTALL =
            new PackageManagerAdapter.D2Installation(PEER.uid, "test.caller", 123, "");
    private static final ActivityManagerAdapter AMS = new ActivityManagerAdapter();
    private static final class CheckedSync extends Error {}

    private static native void permission(int value);

    private static void check(boolean valid, String assertion) {
        if (!valid) throw new AssertionError(assertion);
    }

    private static void await(CountDownLatch latch, String assertion) throws IOException {
        try {
            check(latch.await(4, TimeUnit.SECONDS), assertion);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }

    private static byte[] request(int code) {
        return ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN)
                .putLong(D2BinderSession.ROOT).putInt(code).putInt(0).putInt(0).array();
    }

    private static IBinder localBinder(IBinder body) {
        return new Binder() {
            protected boolean onTransact(int code, android.os.Parcel data, android.os.Parcel reply, int flags)
                    throws android.os.RemoteException {
                return body.transact(code, data, reply, flags);
            }
        };
    }

    private static D2Channel scopedChannel(D2UnixSocket socket, Peer peer, D2BinderSession endpoint,
            UUID local, UUID remote) throws IOException {
        return new D2Channel(socket, peer, endpoint, null, null,
                D2SocketTransport.fixtureConnectionProof(socket, peer, endpoint, local, remote));
    }

    private static void dispatch(D2BinderSession endpoint, D2Channel channel, int code, boolean oneway)
            throws IOException {
        try (var frame = new D2Frame(D2Frame.TXN, 1, 0, oneway ? D2Frame.ONEWAY : 0, request(code))) {
            endpoint.receiving(frame);
            endpoint.transact(channel, PEER, frame);
        }
    }

    private static void permissions(D2UnixSocket socket, D2UnixSocket opposite) throws Exception {
        var current = new D2PeerIdentity.Proof(INSTALL, java.util.HexFormat.of().formatHex(
                java.security.MessageDigest.getInstance("SHA-256").digest(new byte[]{1})));
        PackageManagerAdapter.installed = INSTALL;
        var nested = new D2BinderSession((code, data, reply, flags) -> {
            check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == -1, "oneway-denied");
            check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == -1,
                    "framework-cached-grant-ignored");
            return true;
        }, null, (uid, pid, perm) -> Decision.GRANTED, TARGET, () -> {});
        try (var nestedChannel = new D2Channel(opposite, PEER, nested)) {
            var endpoint = new D2BinderSession((code, data, reply, flags) -> {
                check(Binder.getCallingUid() == PEER.uid && Binder.getCallingPid() == PEER.pid, "remote-identity");
                if ((flags & IBinder.FLAG_ONEWAY) != 0) {
                    check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == -1, "oneway-denied");
                    return true;
                }
                check(AMS.checkPermission("unmapped", PEER.pid, PEER.uid) == -1, "unmapped-denied");
                check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == 0, "sync-authorized");
                check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == 0,
                        "framework-sync-authorized");
                check(AMS.checkPermission("mapped", PEER.pid + 1, PEER.uid) == -1, "forged-pid");
                check(AMS.checkPermission("mapped", PEER.pid, Process.myUid()) == -1, "forged-uid");
                check(D2OperationPermission.check(PEER.uid, PEER.pid, "mapped", "foreign.endpoint")
                        == Decision.DENIED, "foreign-target");
                permission(-2);
                check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == -1, "unknown-denied");
                check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == -1,
                        "framework-cached-grant-ignored");
                permission(-1);
                check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == -1, "authority-denied");
                permission(0);
                try {
                    dispatch(nested, nestedChannel, 1, true);
                } catch (IOException e) {
                    throw new AssertionError("nested dispatch failed", e);
                }
                check(AMS.checkPermission("mapped", PEER.pid, PEER.uid) == 0, "nested-scope-restored");
                check(PermissionManager.checkPermission("mapped", -1, Process.myUid(), 0) == -1,
                        "framework-remote-uid-only-denied");
                long identity = Binder.clearCallingIdentity();
                try {
                    check(AMS.checkPermission("unmapped", Process.myPid(), Process.myUid()) == 0, "cleared-self");
                    check(AMS.checkPermission("mapped", -1, Process.myUid()) == 0, "cleared-self-uid-only");
                    check(PermissionManager.checkPermission("mapped", Process.myPid(), Process.myUid(), 0) == 0,
                            "framework-cleared-self");
                    check(PermissionManager.checkPermission("mapped", -1, Process.myUid(), 0) == 0,
                            "framework-cleared-self-uid-only");
                } finally {
                    Binder.restoreCallingIdentity(identity);
                }
                throw new CheckedSync();
            }, null, System.getProperty("os.name").equals("Linux")
                    ? D2PeerIdentity.operationCaller(socket, PEER, current)
                    : (uid, pid, perm) -> perm.equals("unmapped") ? Decision.DENIED : fixturePermission(),
                    TARGET, () -> {});
            check(AMS.checkPermission("unmapped", PEER.pid, PEER.uid) == 0, "stock-off");
            check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == 0, "prime-grant-cache");
            try (var endpointChannel = new D2Channel(socket, PEER, endpoint)) {
                try {
                    dispatch(endpoint, endpointChannel, 2, false);
                    throw new AssertionError("sync did not reach endpoint");
                } catch (CheckedSync reached) {
                    check(!D2OperationPermission.inTransaction()
                            && Binder.getCallingUid() == Process.myUid(), "identity-restored");
                }
                dispatch(endpoint, endpointChannel, 1, true);
                check(Binder.getCallingUid() == Process.myUid(), "identity-restored");
            }
        }
    }

    private static void scopeSetupFailure(D2UnixSocket socket) throws Exception {
        IBinder binder = (code, data, reply, flags) -> {
            throw new AssertionError("endpoint ran after failed setup");
        };
        var endpoint = new D2BinderSession(binder, null, (uid, pid, permission) -> Decision.GRANTED,
                TARGET, () -> {});
        try (var channel = new D2Channel(socket, PEER, endpoint)) {
            StrictMode.failNextPolicy = true;
            try {
                dispatch(endpoint, channel, 1, true);
                throw new AssertionError("expected fixture policy fault");
            } catch (StrictMode.PolicyFailure expected) {
                check(!D2OperationPermission.inTransaction()
                        && PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == 0,
                        "scope-leaked-on-setup-failure");
            }
        }
    }

    private static native Decision fixturePermission();

    private static void verifyPeer(D2UnixSocket socket, String scenario) throws Exception {
        verifyPeer(socket, scenario, null);
    }

    private static void verifyPeer(D2UnixSocket socket, String scenario, D2UnixSocket proofSocket)
            throws Exception {
        PackageManagerAdapter.installed = INSTALL;
        var visits = new AtomicInteger();
        var validated = new AtomicInteger();
        var endpoint = new D2BinderSession((code, data, reply, flags) -> {
            visits.incrementAndGet();
            if ((flags & IBinder.FLAG_ONEWAY) == 0) throw new CheckedSync();
            return true;
        }, null, null, TARGET, () -> {
            validated.incrementAndGet();
            if (scenario.equals("peer-io")) throw new IOException("fixture identity lookup unavailable");
            if (proofSocket != null
                    ? !D2PeerIdentity.stillCurrent(proofSocket, PEER, INSTALL, null)
                    : scenario.equals("peer-retired") || (scenario.equals("peer-reinstalled")
                        && !D2PeerIdentity.stillCurrent(socket, PEER, INSTALL, null))) {
                throw new IOException("fixture peer verification failed");
            }
        });
        try (var channel = new D2Channel(socket, PEER, endpoint)) {
            if (scenario.equals("peer-reinstalled")) {
                PackageManagerAdapter.installed = new PackageManagerAdapter.D2Installation(
                        PEER.uid, INSTALL.bundle(), 124, "");
            }
            if (scenario.equals("peer-current")) {
                try {
                    dispatch(endpoint, channel, 1, false);
                    throw new AssertionError("current peer did not dispatch synchronously");
                } catch (CheckedSync expected) {
                    dispatch(endpoint, channel, 1, true);
                    check(visits.get() == 2 && validated.get() == 2 && channel.isAlive(), "peer-current-dispatch");
                }
                return;
            }
            boolean oneway = scenario.equals("peer-retired");
            boolean rejected = false;
            try {
                dispatch(endpoint, channel, 1, oneway);
            } catch (IOException refused) {
                rejected = true;
            } catch (CheckedSync ignored) {
                // A reached endpoint is captured by the visits assertion below.
            }
            check(validated.get() == 1 || visits.get() != 0, "peer-check-fixture-or-dispatch");
            check(rejected && visits.get() == 0, "peer-rejected-before-dispatch");
            check(!channel.isAlive(), "unverified-peer-closed");
        }
    }

    private static void checkDeadline(D2UnixSocket socket, boolean permissionCheck) throws Exception {
        var blocked = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var permissionDenied = new AtomicBoolean();
        var endpoint = new D2BinderSession((code, data, reply, flags) -> {
            permissionDenied.set(D2OperationPermission.checkInTransaction(PEER.uid, PEER.pid, "mapped")
                    == Decision.UNKNOWN);
            throw new CheckedSync();
        }, null, (uid, pid, permission) -> {
            blocked.countDown();
            try {
                await(release, "blocked-permission-not-released");
                return Decision.GRANTED;
            } catch (IOException interrupted) {
                return Decision.UNKNOWN;
            }
        }, TARGET, () -> {});
        try (var channel = new D2Channel(socket, PEER, permissionCheck ? endpoint : null)) {
            Class<?> dispatch = Class.forName("adapter.activity.D2Channel$Dispatch");
            var ctor = dispatch.getDeclaredConstructor(int.class, long.class,
                    D2Frame.class, D2Channel.Receipt.class);
            ctor.setAccessible(true);
            var field = D2Channel.class.getDeclaredField("dispatch");
            field.setAccessible(true);
            @SuppressWarnings("unchecked")
            var scope = (ThreadLocal<Object>) field.get(channel);
            var task = new FutureTask<Boolean>(() -> {
                scope.set(ctor.newInstance(1, System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(400),
                        null, null));
                try {
                    if (permissionCheck) {
                        try {
                            dispatch(endpoint, channel, 1, false);
                            throw new AssertionError("permission-deadline-endpoint-not-reached");
                        } catch (CheckedSync reached) {
                            return permissionDenied.get();
                        }
                    }
                    channel.checkAuthority(() -> {
                        blocked.countDown();
                        await(release, "blocked-authority-not-released");
                        return null;
                    });
                    return false;
                } catch (IOException refused) {
                    return true;
                } finally {
                    scope.remove();
                }
            });
            new Thread(task, "fixture nested dispatch").start();
            await(blocked, "authority-check-not-started");
            try {
                check(task.get(2, TimeUnit.SECONDS), "authority-overran-deadline");
            } catch (TimeoutException failure) {
                throw new AssertionError("authority-overran-deadline", failure);
            } finally {
                release.countDown();
            }
        }
    }

    private static void publishedWiring(D2UnixSocket socket, String kind) throws Exception {
        var app = new App(TARGET, Process.myUid());
        var target = new Target(app, TARGET, TARGET, true, null);
        var remote = new App("test.caller", PEER.uid);
        var retired = new AtomicBoolean();
        var visits = new AtomicInteger();
        var caller = new D2SocketTransport.Caller() {
            public App app() { return remote; }
            public void validate() throws IOException {
                if (retired.get()) throw new IOException("fixture peer retired");
            }
        };
        IBinder binder = (code, data, reply, flags) -> {
            visits.incrementAndGet();
            return true;
        };
        var published = new D2HandleTransport.Endpoint<IBinder>() {
            public IBinder handle() { return binder; }
            public void close() {}
        };
        var dispatch = switch (kind) {
            case "manifest-wiring" -> D2RemoteServiceBindings.manifestSession(
                    new D2RemoteServiceBindings.Connection(binder), published::close, caller, target);
            case "handle-wiring" -> publishHandle(target, published, caller);
            default -> {
                var trust = new AtomicReference<>(new D2AndroidHandleTransport.OwnerTrust(
                        caller::validate, (uid, pid, permission) -> Decision.GRANTED));
                var reverse = D2AndroidHandleTransport.clientSession(TARGET, trust);
                check(reverse.export(binder) == D2BinderSession.ROOT, "reverse-export-unexpected");
                yield reverse;
            }
        };
        try (var channel = new D2Channel(socket, PEER, dispatch)) {
            try (var live = new D2Frame(D2Frame.TXN, 1, 0, D2Frame.ONEWAY, request(1))) {
                dispatch.receiving(live);
                dispatch.transact(channel, PEER, live);
            }
            check(visits.get() == 1 && channel.isAlive(), "published-live-peer-did-not-dispatch");
            retired.set(true);
            boolean rejected = false;
            try (var stale = new D2Frame(D2Frame.TXN, 2, 0, D2Frame.ONEWAY, request(2))) {
                dispatch.receiving(stale);
                dispatch.transact(channel, PEER, stale);
            } catch (IOException expected) {
                rejected = true;
            }
            check(rejected && visits.get() == 1 && !channel.isAlive(),
                    "published-peer-dispatched-after-retirement");
        }
    }

    private static D2Channel.Dispatcher publishHandle(Target target, D2HandleTransport.Endpoint<IBinder> endpoint,
            D2SocketTransport.Caller caller) throws IOException {
        var transport = D2AndroidHandleTransport.runtime();
        var kind = D2HandleTransport.Kind.PROVIDER;
        transport.register(kind, target, (owner, peer, action) -> endpoint);
        return transport.lookup(kind, target.component).bind(
                target, caller, PEER, "", D2UnixSocket.handshakeDeadline(), close -> {});
    }

    private static void fifo(D2UnixSocket client, D2UnixSocket server) throws Exception {
        var firstStarted = new CountDownLatch(1);
        var releaseFirst = new CountDownLatch(1);
        var finished = new CountDownLatch(2);
        List<Integer> order = Collections.synchronizedList(new ArrayList<>());
        try (var inbound = new D2Channel(server, PEER, (channel, peer, frame) -> {
            int what = frame.payload[0];
            if (what == 0) {
                await(firstStarted, "first-oneway-ran");
                try (var reply = channel.transact(new byte[]{3}, false)) {
                    channel.reply(frame, reply.payload);
                }
            } else {
                order.add(what);
                if (what == 1) {
                    firstStarted.countDown();
                    await(releaseFirst, "first-oneway-released");
                }
                order.add(-what);
                finished.countDown();
            }
        }); var outbound = new D2Channel(client, PEER, (channel, peer, frame) -> {
            channel.transact(new byte[]{2}, true);
            channel.reply(frame, new byte[]{9});
        })) {
            try {
                var outer = new FutureTask<Integer>(() -> {
                    try (var reply = outbound.transact(new byte[]{0}, false)) {
                        return (int) reply.payload[0];
                    }
                });
                new Thread(outer, "fixture sync caller").start();
                outbound.transact(new byte[]{1}, true);
                try {
                    check(outer.get(4, TimeUnit.SECONDS) == 9, "outer-reply");
                } catch (java.util.concurrent.ExecutionException failure) {
                    throw new AssertionError("outer-reply", failure);
                }
                var field = D2Channel.class.getDeclaredField("oneway");
                field.setAccessible(true);
                var executor = (ThreadPoolExecutor) field.get(inbound);
                check(executor.getQueue().size() == 1 && order.equals(List.of(1)), "oneway-not-queued");
            } finally {
                releaseFirst.countDown();
            }
            await(finished, "oneway-not-drained");
            check(order.equals(List.of(1, -1, 2, -2)), "oneway-not-serial");
        }
    }

    private static void rejectedOnewayClosesChannel(D2UnixSocket client, D2UnixSocket server)
            throws Exception {
        var visits = new AtomicInteger();
        try (var channel = new D2Channel(server, PEER, (connection, peer, frame) -> {
            visits.incrementAndGet();
        })) {
            var closed = new CountDownLatch(1);
            channel.linkToDeath(closed::countDown);
            var pending = new FutureTask<Boolean>(() -> {
                try (var reply = channel.transact(new byte[0], false)) {
                    return false;
                } catch (EOFException disconnected) {
                    return true;
                }
            });
            var waiter = new Thread(pending, "fixture pending sync");
            waiter.setDaemon(true);
            waiter.start();
            // Reading the outbound TXN proves the production waiter is registered.
            try (var request = client.receiveHandshake(D2UnixSocket.handshakeDeadline());
                 var invalid = new D2Frame(D2Frame.TXN, 1, request.txn, D2Frame.ONEWAY, new byte[0])) {
                check(request.type == D2Frame.TXN && request.flags == 0, "expected-sync-request");
                client.send(invalid);
                await(closed, "invalid-oneway-did-not-close-channel");
                check(pending.get(4, TimeUnit.SECONDS) && visits.get() == 0 && !channel.isAlive(),
                        "invalid-oneway-reached-sync-waiter");
                check(client.receiveHandshake(D2UnixSocket.handshakeDeadline()) == null,
                        "invalid-oneway-socket-still-open");
            }
        }
    }

    private static void authorityUnavailableClosesChannel(D2UnixSocket sender, D2UnixSocket receiver,
            boolean oneway) throws Exception {
        var visits = new AtomicInteger();
        var authorityChecks = new AtomicInteger();
        var finished = new CountDownLatch(1);
        var endpoint = new D2BinderSession((code, data, reply, flags) -> {
            visits.incrementAndGet();
            finished.countDown();
            return false;
        }, null, null, TARGET, () -> {
            authorityChecks.incrementAndGet();
            throw new IOException("fixture authority unavailable");
        });
        try (var channel = new D2Channel(receiver, PEER, endpoint);
             var frame = new D2Frame(D2Frame.TXN, 1, 0, oneway ? D2Frame.ONEWAY : 0, request(1))) {
            var closed = new CountDownLatch(1);
            channel.linkToDeath(() -> {
                closed.countDown();
                finished.countDown();
            });
            sender.send(frame);
            await(finished, "unavailable-authority-did-not-finish");
            check(visits.get() == 0, "unavailable-authority-dispatched");
            check(authorityChecks.get() == 1, "unavailable-authority-not-consulted");
            await(closed, "unavailable-authority-did-not-close-channel");
            check(!channel.isAlive() && sender.receiveHandshake(D2UnixSocket.handshakeDeadline()) == null,
                    "unavailable-authority-socket-still-open");
        }
    }

    private static void guardedRoute(D2UnixSocket socket) throws Exception {
        try (var channel = new D2Channel(socket, PEER, null);
             var frame = new D2Frame(D2Frame.TXN, 2, 1, D2Frame.ONEWAY, new byte[0])) {
            Class<?> pendingClass = Class.forName("adapter.activity.D2Channel$Pending");
            var ctor = pendingClass.getDeclaredConstructor();
            ctor.setAccessible(true);
            var pending = D2Channel.class.getDeclaredField("pending");
            pending.setAccessible(true);
            @SuppressWarnings("unchecked")
            var routes = (java.util.Map<Integer, Object>) pending.get(channel);
            routes.put(1, ctor.newInstance());
            var route = D2Channel.class.getDeclaredMethod("route", D2Frame.class);
            route.setAccessible(true);
            check(!(boolean) route.invoke(channel, frame), "oneway-parent-refused");
        }
    }

    private static void inheritedPeerClosesChannel(String address, boolean oneway) throws Exception {
        try (var listener = D2UnixSocket.listen(address)) {
            System.out.println("LISTENING");
            System.out.flush();
            try (var accepted = listener.accept()) {
                var peer = accepted.peer();
                check(accepted.peerProcessAlive(), "inherited-peer-not-live");
                var visits = new AtomicInteger();
                var checked = new AtomicInteger();
                var closed = new CountDownLatch(1);
                var finished = new CountDownLatch(1);
                var endpoint = new D2BinderSession((code, data, reply, flags) -> {
                    visits.incrementAndGet();
                    finished.countDown();
                    return true;
                }, null, null, TARGET, () -> {
                    checked.incrementAndGet();
                    if (!accepted.peerProcessAlive()) {
                        throw new IOException("fixture inherited peer exited");
                    }
                });
                try (var channel = new D2Channel(accepted, peer, endpoint)) {
                    channel.linkToDeath(() -> {
                        closed.countDown();
                        finished.countDown();
                    });
                    System.out.println("READY " + peer.pid);
                    System.out.flush();
                    await(finished, "inherited-peer-did-not-finish");
                    check(visits.get() == 0, "inherited-peer-dispatched");
                    check(checked.get() == 0, "inherited-peer-passed-kernel-sender-gate");
                    await(closed, "inherited-peer-did-not-close-channel");
                    check(!channel.isAlive(), "inherited-peer-channel-still-alive");
                }
            }
        }
    }

    private static void kernelPeer(String address, String scenario) throws Exception {
        try (var listener = D2UnixSocket.listen(address)) {
            var child = new ProcessBuilder(Path.of(System.getProperty("java.home"), "bin", "java")
                    .toString(), "-cp", System.getProperty("java.class.path"),
                    "-Dd2.toy.native=" + System.getProperty("d2.toy.native"),
                    D2Hardening.class.getName(), "connect", address).redirectError(ProcessBuilder.Redirect.INHERIT)
                    .start();
            try (var server = listener.accept()) {
                check(server.peer().pid == child.pid() && server.peerProcessAlive(), "socket-peer-not-live-child");
                if (scenario.startsWith("peer-retired")) {
                    child.getOutputStream().close();
                    check(child.waitFor(5, TimeUnit.SECONDS) && child.exitValue() == 0, "peer-did-not-exit");
                    check(!server.peerProcessAlive(), "retired-peer-still-live");
                }
                // Keep the dispatch channel open independently so EOF on the
                // original peer cannot cause the rejection measured here.
                try (var dispatchListener = D2UnixSocket.listen(address + ".dispatch");
                        var sender = D2UnixSocket.connect(address + ".dispatch");
                        var receiver = dispatchListener.accept()) {
                    verifyPeer(receiver, scenario, server);
                }
            } finally {
                child.getOutputStream().close();
                if (child.isAlive()) child.destroyForcibly().waitFor();
            }
        }
    }

    private static void frameworkPermissions(D2UnixSocket socket, boolean contentAppOp) throws Exception {
        var endpoint = new D2BinderSession((code, data, reply, flags) -> {
            if (contentAppOp) {
                adapter.core.GmsM403Flags.content = true;
                try {
                    check(AMS.checkPermission("app-op", PEER.pid, PEER.uid) == -1, "content-app-op-denied");
                    check(PermissionManager.checkPermission("app-op", PEER.pid, PEER.uid, 0) == -1,
                            "framework-content-app-op-denied");
                } finally {
                    adapter.core.GmsM403Flags.content = false;
                }
            } else {
                check(PermissionManager.checkPermission("mapped", PEER.pid, Process.SYSTEM_UID, 0) == -1,
                        "framework-shortcut-denied");
            }
            throw new CheckedSync();
        }, null, (uid, pid, perm) -> Decision.GRANTED, TARGET, () -> {});
        try (var channel = new D2Channel(socket, PEER, endpoint)) {
            try {
                dispatch(endpoint, channel, 2, false);
                throw new AssertionError("framework permission check did not reach endpoint");
            } catch (CheckedSync reached) {
                // The endpoint ran the selected permission checks.
            }
        }
    }

    private static int activeReceipts() {
        try {
            var field = D2Channel.class.getDeclaredField("activeSyncReceipts");
            field.setAccessible(true);
            var receipts = (java.util.Set<?>) field.get(null);
            synchronized (receipts) {
                return receipts.size();
            }
        } catch (ReflectiveOperationException failed) {
            throw new AssertionError(failed);
        }
    }

    private static void restoreSteps(D2UnixSocket socket, String step) throws Exception {
        var calls = new ArrayList<String>();
        var endpoint = new D2BinderSession((code, data, reply, flags) -> {
            Binder.recordFixtureRestore(new Binder.RestoreTrace(calls, step,
                    () -> check(!D2OperationPermission.inTransaction(), "scope-still-active-while-restoring")));
            return true;
        }, null, (uid, pid, permission) -> Decision.GRANTED, TARGET, () -> {});
        try (var channel = new D2Channel(socket, PEER, endpoint)) {
            try {
                dispatch(endpoint, channel, 1, false);
                throw new AssertionError("restore-failure-did-not-propagate");
            } catch (Binder.RestoreFailure expected) {
                check(calls.equals(List.of("identity", "work-source", "java-policy", "native-policy")),
                        "restore-steps-out-of-order-or-incomplete");
                check(!channel.isAlive(), "failed-restoration-kept-channel");
            } finally {
                Binder.recordFixtureRestore(null);
            }
        }
    }

    private static void poisonedAfterRestore(D2UnixSocket socket, D2UnixSocket opposite) throws Exception {
        Peer peer = socket.peer();
        var endpoint = new D2BinderSession(localBinder((code, data, reply, flags) -> {
            Binder.recordFixtureRestore(new Binder.RestoreTrace(new ArrayList<>(), "identity",
                    () -> check(D2OperationPermission.inTransaction(), "scoped-marker-cleared-before-restore")));
            return true;
        }), null, (uid, pid, permission) -> Decision.GRANTED, TARGET, () -> {});
        try (var channel = scopedChannel(socket, peer, endpoint, UUID.randomUUID(), UUID.randomUUID());
             var outbound = new D2Channel(opposite, peer, (connection, caller, request) ->
                     connection.transact(request(1), false))) {
            try {
                Binder.fixtureSetKernelTransaction(true);
                channel.transact(new byte[]{1}, false);
                throw new AssertionError("restore-failure-did-not-propagate");
            } catch (Binder.RestoreFailure expected) {
                Binder.recordFixtureRestore(null);
                check(AMS.checkPermission("mapped", Process.myPid(), Process.myUid()) == -1,
                        "poisoned-thread-granted-ams");
                check(PermissionManager.checkPermission("mapped", Process.myPid(), Process.myUid(), 0) == -1,
                        "poisoned-thread-granted-framework");
                try {
                    android.content.AttributionSource.fixtureCheck(Binder.getCallingUid(), Binder.getCallingPid());
                    throw new AssertionError("poisoned-native-attribution");
                } catch (SecurityException denied) {
                    check("D2 Binder thread identity could not be restored".equals(denied.getMessage()),
                            "poisoned-native-attribution");
                }
            } finally {
                Binder.recordFixtureRestore(null);
                Binder.fixtureSetKernelTransaction(false);
                Binder.clearCallingIdentity();
            }
        }
    }

    private static void untrustedConstructor(D2UnixSocket socket, D2UnixSocket opposite) throws Exception {
        Peer peer = socket.peer();
        var reached = new AtomicBoolean();
        var endpoint = new D2BinderSession(localBinder((code, data, reply, flags) -> {
            reached.set(true);
            return true;
        }), null, (uid, pid, permission) -> Decision.GRANTED, TARGET, () -> {});
        var proofClass = Class.forName("adapter.activity.D2SocketTransport$ConnectionProof");
        check(java.lang.reflect.Modifier.isPrivate(proofClass.getModifiers()), "connection-proof-class-visible");
        var proof = proofClass.getDeclaredConstructor(
                D2UnixSocket.class, Peer.class, D2Channel.Dispatcher.class, UUID.class, UUID.class);
        proof.setAccessible(true);
        try {
            proof.newInstance(socket, peer, endpoint, UUID.randomUUID(), UUID.randomUUID());
            throw new AssertionError("reflective-handshake-proof-issued");
        } catch (java.lang.reflect.InvocationTargetException denied) {
            check(denied.getCause() instanceof SecurityException, "handshake-proof-error");
        }
        var constructor = D2Channel.class.getDeclaredConstructor(
                D2UnixSocket.class, Peer.class, D2Channel.Dispatcher.class);
        constructor.setAccessible(true);
        try (var channel = constructor.newInstance(socket, peer, endpoint)) {
            for (String name : List.of("localNonce", "remoteNonce")) {
                var field = D2Channel.class.getDeclaredField(name);
                field.setAccessible(true);
                field.set(channel, UUID.randomUUID());
            }
            opposite.send(new D2Frame(D2Frame.TXN, 1, 0, 0, request(1)));
            try (var response = opposite.receive(true)) {
                check(response == null && !reached.get(), "untrusted-receipt-dispatched");
            }
        }
    }

    private static void fullQueueKeepsChannel(D2UnixSocket socket) throws Exception {
        Peer peer = socket.peer();
        try (var channel = new D2Channel(socket, peer, null)) {
            var pendingField = D2Channel.class.getDeclaredField("pending");
            pendingField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var pending = (java.util.Map<Integer, Object>) pendingField.get(channel);
            var reserve = D2Channel.class.getDeclaredMethod("reserveTransaction",
                    Class.forName("adapter.activity.D2Channel$Pending"));
            reserve.setAccessible(true);
            var pendingConstructor = reserve.getParameterTypes()[0].getDeclaredConstructor();
            pendingConstructor.setAccessible(true);
            for (int i = 0; i < 64; i++) reserve.invoke(channel, pendingConstructor.newInstance());
            try {
                channel.transact(new byte[]{1}, false);
                throw new AssertionError("full-queue-accepted");
            } catch (IOException expected) {
                check(expected.getMessage().equals("D2 pending transaction limit"), "full-queue-error");
            }
            check(channel.isAlive() && pending.size() == 64, "full-queue-closed-active-channel");
        }
    }

    private static void socketReceipts(D2UnixSocket socket, D2UnixSocket opposite, boolean enabled)
            throws Exception {
        Peer actual = socket.peer();
        var firstEntered = new CountDownLatch(1);
        var secondEntered = new CountDownLatch(1);
        var firstRelease = new CountDownLatch(1);
        var secondRelease = new CountDownLatch(1);
        var onewayEntered = new CountDownLatch(1);
        var onewayDenied = new AtomicBoolean();
        var grants = new AtomicInteger();
        var endpoint = new D2BinderSession(localBinder((code, data, reply, flags) -> {
            check(code != 99, "fabricated-receipt-dispatched");
            Decision decision = D2OperationPermission.checkInTransaction(actual.uid, actual.pid, "mapped");
            if (code == 3) {
                onewayDenied.set(decision == Decision.DENIED && activeReceipts() == 1
                        && !attributionAccepted(actual.uid, actual.pid));
                onewayEntered.countDown();
                return true;
            }
            if (decision == Decision.GRANTED) grants.incrementAndGet();
            check(attributionAccepted(actual.uid, actual.pid) == enabled, "attribution-scoped-admission");
            check(!attributionAccepted(actual.uid, actual.pid + 1), "attribution-accepted-wrong-pid");
            if (enabled) {
                Binder.fixtureSetKernelTransaction(true);
                try {
                    check(attributionAccepted(actual.uid, actual.pid),
                            "valid-scope-denied-in-native-context");
                } finally {
                    Binder.fixtureSetKernelTransaction(false);
                }
                localBinder((nestedCode, nestedData, nestedReply, nestedFlags) -> {
                    check(D2OperationPermission.checkInTransaction(actual.uid, actual.pid, "mapped")
                            == Decision.DENIED, "nested-binder-borrowed-permission");
                    check(!attributionAccepted(actual.uid, actual.pid), "nested-binder-borrowed-attribution");
                    Binder.fixtureSetKernelTransaction(true);
                    try {
                        check(!attributionAccepted(actual.uid, actual.pid),
                                "nested-native-context-borrowed-attribution");
                    } finally {
                        Binder.fixtureSetKernelTransaction(false);
                    }
                    return true;
                }).transact(code, data, reply, flags);
            }
            CountDownLatch entered = code == 1 ? firstEntered : secondEntered;
            CountDownLatch release = code == 1 ? firstRelease : secondRelease;
            entered.countDown();
            try {
                await(release, "receipt-release");
            } catch (IOException failure) {
                throw new AssertionError(failure);
            }
            if (D2OperationPermission.checkInTransaction(actual.uid, actual.pid, "mapped")
                    == Decision.GRANTED) grants.incrementAndGet();
            return true;
        }), null, new D2OperationPermission.Caller() {
            public Decision check(int uid, int pid, String permission) { return Decision.GRANTED; }
            public String packageName() { return "test.caller"; }
            public int uid() { return actual.uid; }
            public int pid() { return actual.pid; }
        }, TARGET, () -> {});
        try (var channel = enabled ? scopedChannel(socket, actual, endpoint, UUID.randomUUID(), UUID.randomUUID())
                : new D2Channel(socket, actual, endpoint)) {
            if (enabled) {
                try (var fabricated = new D2Frame(D2Frame.TXN, 1, 0, 0, request(99))) {
                    endpoint.receiving(fabricated);
                    try {
                        endpoint.transact(channel, actual, fabricated);
                        throw new AssertionError("fabricated-receipt-dispatched");
                    } catch (IOException refused) {
                        check(refused.getMessage().contains("no unclaimed receipt"), "fabricated-receipt-reason");
                    }
                }
                try (var fabricated = new D2Frame(D2Frame.TXN, 1, 0, 0, request(99))) {
                    endpoint.receiving(fabricated);
                    var deliver = D2Channel.class.getDeclaredMethod("deliver", D2Frame.class, long.class);
                    deliver.setAccessible(true);
                    try {
                        deliver.invoke(channel, fabricated, System.nanoTime() + TimeUnit.SECONDS.toNanos(4));
                        throw new AssertionError("unreceived-frame-dispatched");
                    } catch (java.lang.reflect.InvocationTargetException refused) {
                        if (refused.getCause() instanceof AssertionError dispatched) {
                            throw dispatched;
                        }
                        check(refused.getCause() instanceof EOFException, "unreceived-frame-reason");
                    }
                }
            }
            opposite.send(new D2Frame(D2Frame.TXN, 1, 0, 0, request(1)));
            await(firstEntered, "first-receipt");
            check(activeReceipts() == (enabled ? 1 : 0), "first-receipt-count");
            opposite.send(new D2Frame(D2Frame.TXN, 2, 0, 0, request(2)));
            await(secondEntered, "second-receipt");
            check(activeReceipts() == (enabled ? 2 : 0), "concurrent-receipt-count");
            check(D2OperationPermission.checkInTransaction(actual.uid, actual.pid, "mapped")
                    == Decision.UNKNOWN, "concurrent-permission-leaked");
            check(!attributionAccepted(Binder.getCallingUid(), Binder.getCallingPid()),
                    "attribution-leaked-to-ordinary-thread");
            Binder.fixtureSetKernelTransaction(true);
            try {
                check(attributionAccepted(Binder.getCallingUid(), Binder.getCallingPid()),
                        "attribution-kernel-transaction-regressed");
            } finally {
                Binder.fixtureSetKernelTransaction(false);
            }
            firstRelease.countDown();
            try (var reply = opposite.receive(false)) {
                check(reply != null && reply.txn == 1, "first-receipt-reply");
            }
            check(activeReceipts() == (enabled ? 1 : 0), "remaining-receipt-count");
            if (enabled) {
                opposite.send(new D2Frame(D2Frame.TXN, 3, 0, D2Frame.ONEWAY, request(3)));
                await(onewayEntered, "oneway-receipt");
                check(onewayDenied.get(), "oneway-receipt-granted-or-counted");
            }
            secondRelease.countDown();
            try (var reply = opposite.receive(false)) {
                check(reply != null && reply.txn == 2, "second-receipt-reply");
            }
            check(activeReceipts() == 0 && grants.get() == 4, "receipt-lifetime");
        } finally {
            firstRelease.countDown();
            secondRelease.countDown();
        }
    }

    private static boolean attributionAccepted(int uid, int pid) {
        try {
            android.content.AttributionSource.fixtureCheck(uid, pid);
            return true;
        } catch (SecurityException refused) {
            return false;
        }
    }

    private static void forwardedReceipt(D2UnixSocket socket, D2UnixSocket opposite, String scenario)
            throws Exception {
        Peer real = socket.peer();
        Process.fixtureUid = real.uid;
        Process.fixturePid = real.pid;
        String original = "test.original";
        String gms = "com.google.android.gms";
        var installation = new PackageManagerAdapter.D2Installation(real.uid, original, 3, "");
        var relay = new PackageManagerAdapter.D2Installation(real.uid, gms, 4, "");
        PackageManagerAdapter.relayFixtures = scenario.equals("untrusted")
                ? java.util.Map.of(original, installation)
                : java.util.Map.of(original, installation, gms, relay);
        int pid = scenario.equals("wrong-pidfd") ? real.pid + 1 : real.pid;
        long update = installation.updateTime() + (scenario.equals("stale-origin") ? 1 : 0);
        UUID local = UUID.randomUUID(), remote = UUID.randomUUID();
        var origin = new D2Frame.Origin(original, real.uid, pid, installation.token(),
                installation.installTime(), update, installation.version());
        int sequence = scenario.equals("wrong-request") ? 2 : 1;
        long target = D2BinderSession.ROOT;
        origin = origin.bind(remote, scenario.equals("wrong-connection") ? UUID.randomUUID() : local,
                sequence, target);
        var calls = new AtomicInteger();
        var handlerFailure = new AtomicReference<String>();
        var endpoint = new D2BinderSession(localBinder((code, data, reply, flags) -> {
            calls.incrementAndGet();
            if (scenario.equals("install-changed")) {
                PackageManagerAdapter.relayFixtures = java.util.Map.of(original,
                        new PackageManagerAdapter.D2Installation(real.uid, original, 6, ""), gms, relay);
                if (attributionAccepted(real.uid, real.pid)) {
                    handlerFailure.set("stale-origin-attribution-accepted");
                }
            } else if (!scenario.equals("accepted") && !scenario.equals("replayed")) {
                handlerFailure.set("unverified-origin-dispatched");
            } else if (!original.equals(D2OperationPermission.authenticatedPackage())
                    || D2OperationPermission.checkInTransaction(real.uid, real.pid, "mapped") != Decision.GRANTED) {
                handlerFailure.set("origin-not-visible");
            }
            return true;
        }), null, (uid, peerPid, permission) -> Decision.DENIED, TARGET, () -> {});
        long requestedTarget = scenario.equals("wrong-target") ? endpoint.export(localBinder(
                (code, data, reply, flags) -> {
                    handlerFailure.set("unverified-origin-dispatched");
                    return true;
                })) : target;
        int descriptor = opposite.openPeerPidFd();
        try (var channel = scopedChannel(socket, real, endpoint, local, remote)) {
            check(D2UnixSocket.pidFdMatchesLiveProcess(descriptor, real.pid), "real-pidfd-unverified");
            byte[] request = request(1);
            ByteBuffer.wrap(request).order(ByteOrder.LITTLE_ENDIAN).putLong(requestedTarget);
            var frame = new D2Frame(D2Frame.TXN, 1, 0, D2Frame.FORWARDED | D2Frame.HAS_FDS,
                    origin.attach(request), descriptor);
            opposite.send(frame);
            try (var response = opposite.receive(true)) {
                if (handlerFailure.get() != null) throw new AssertionError(handlerFailure.get());
                boolean expected = scenario.equals("accepted") || scenario.equals("replayed");
                check((response != null) == expected
                                && calls.get() == (expected || scenario.equals("install-changed") ? 1 : 0),
                        "unexpected-forward-result");
            }
            if (scenario.equals("replayed")) {
                opposite.send(frame);
                try (var response = opposite.receive(true)) {
                    check(response == null && calls.get() == 1, "replayed-origin-dispatched");
                }
            }
            check(activeReceipts() == 0, "forward-receipt-not-retired");
        } finally {
            D2UnixSocket.closeDescriptor(descriptor);
        }
    }

    private static void relayEndToEnd(D2UnixSocket inbound, D2UnixSocket callerSocket, String address)
            throws Exception {
        Peer callerPeer = inbound.peer();
        Process.fixtureUid = callerPeer.uid;
        Process.fixturePid = callerPeer.pid;
        String original = "test.original";
        String gms = "com.google.android.gms";
        var installation = new PackageManagerAdapter.D2Installation(callerPeer.uid, original, 3, "");
        PackageManagerAdapter.relayFixtures = java.util.Map.of(
                original, installation,
                gms, new PackageManagerAdapter.D2Installation(callerPeer.uid, gms, 4, ""));
        var caller = new D2OperationPermission.Caller() {
            public int uid() { return callerPeer.uid; }
            public int pid() { return callerPeer.pid; }
            public String packageName() { return original; }
            public Object installation() { return installation; }
            public Decision check(int uid, int pid, String permission) { return Decision.GRANTED; }
        };
        var immediate = new D2OperationPermission.Caller() {
            public int uid() { return callerPeer.uid; }
            public int pid() { return callerPeer.pid; }
            public String packageName() { return gms; }
            public Decision check(int uid, int pid, String permission) { return Decision.DENIED; }
        };
        var seen = new AtomicReference<String>();
        var destination = new D2BinderSession(localBinder((code, data, reply, flags) -> {
            seen.set(D2OperationPermission.authenticatedPackage());
            return true;
        }), null, immediate, TARGET, () -> {});
        var outbound = new D2BinderSession(null, null, caller, TARGET, () -> {});
        UUID leftNonce = UUID.randomUUID(), rightNonce = UUID.randomUUID();
        try (var listener = D2UnixSocket.listen(address + ".relay");
             var left = D2UnixSocket.connect(address + ".relay");
             var right = listener.accept();
             var relayChannel = scopedChannel(left, left.peer(), outbound, leftNonce, rightNonce);
             var destinationChannel = scopedChannel(right, right.peer(), destination, rightNonce, leftNonce)) {
            var relay = new D2BinderSession(outbound.proxy(D2BinderSession.ROOT), null, caller, gms, () -> {});
            try (var incoming = scopedChannel(inbound, callerPeer, relay, UUID.randomUUID(), UUID.randomUUID())) {
                callerSocket.send(new D2Frame(D2Frame.TXN, 1, 0, 0, request(1)));
                try (var response = callerSocket.receive(true)) {
                    check(response != null && original.equals(seen.get()), "pinned-proxy-lost-original");
                }
            }
        }
        check(activeReceipts() == 0, "forward-receipt-not-retired");
    }

    private static void relayAuthorityAfterWait(D2UnixSocket inbound, D2UnixSocket callerSocket,
            String address, boolean exitBeforeSend) throws Exception {
        Peer relayPeer = inbound.peer();
        Process.fixtureUid = relayPeer.uid;
        Process.fixturePid = relayPeer.pid;
        String original = "test.original";
        String gms = "com.google.android.gms";
        var installation = new PackageManagerAdapter.D2Installation(relayPeer.uid, original, 3, "");
        var gmsInstallation = new PackageManagerAdapter.D2Installation(relayPeer.uid, gms, 4, "");
        PackageManagerAdapter.relayFixtures = java.util.Map.of(original, installation, gms, gmsInstallation);
        var sent = new AtomicInteger();
        var waits = new AtomicInteger();
        try (var sourceListener = D2UnixSocket.listen(address + ".source")) {
            var child = new ProcessBuilder(Path.of(System.getProperty("java.home"), "bin", "java")
                    .toString(), "-cp", System.getProperty("java.class.path"),
                    "-Dd2.toy.native=" + System.getProperty("d2.toy.native"),
                    D2Hardening.class.getName(), "connect", address + ".source")
                    .redirectError(ProcessBuilder.Redirect.INHERIT).start();
            try (var originalSocket = sourceListener.accept();
                 var outboundListener = D2UnixSocket.listen(address + ".relay");
                 var left = D2UnixSocket.connect(address + ".relay");
                 var right = outboundListener.accept()) {
                Peer originPeer = originalSocket.peer();
                check(originPeer.pid == child.pid() && originalSocket.peerProcessAlive(), "origin-not-live");
                var outbound = new D2BinderSession(null, null, null, TARGET, () -> {
                    int n = waits.incrementAndGet();
                    if (n == 1 && exitBeforeSend) {
                        child.getOutputStream().close();
                        try {
                            check(child.waitFor(4, TimeUnit.SECONDS) && child.exitValue() == 0,
                                    "origin-did-not-exit");
                        } catch (InterruptedException interrupted) {
                            Thread.currentThread().interrupt();
                            throw new IOException(interrupted);
                        }
                    } else if (n == 2 && !exitBeforeSend) {
                        PackageManagerAdapter.relayFixtures = java.util.Map.of(original,
                                new PackageManagerAdapter.D2Installation(relayPeer.uid, original, 7, ""),
                                gms, gmsInstallation);
                    }
                });
                UUID inboundLocal = UUID.randomUUID(), inboundRemote = UUID.randomUUID();
                UUID leftNonce = UUID.randomUUID(), rightNonce = UUID.randomUUID();
                D2Channel.Dispatcher destination = (connection, caller, request) -> {
                    sent.incrementAndGet();
                    byte[] reply = ByteBuffer.allocate(21).order(ByteOrder.LITTLE_ENDIAN)
                            .putLong(0).putInt(1).putInt(1).putInt(0).put((byte) 7).array();
                    connection.reply(request, reply);
                };
                var relay = new D2BinderSession(outbound.proxy(D2BinderSession.ROOT), null,
                        null, gms, () -> {});
                int descriptor = originalSocket.openPeerPidFd();
                Peer destinationPeer = right.peer();
                try (var outgoing = scopedChannel(left, left.peer(), outbound, leftNonce, rightNonce);
                     var target = new D2Channel(right, destinationPeer, destination, null, null,
                             D2SocketTransport.fixtureConnectionProof(right, destinationPeer, destination,
                                     rightNonce, leftNonce));
                     var incoming = scopedChannel(inbound, relayPeer, relay, inboundLocal, inboundRemote)) {
                    var origin = new D2Frame.Origin(original, originPeer.uid, originPeer.pid,
                            installation.token(), installation.installTime(), installation.updateTime(),
                            installation.version()).bind(inboundRemote, inboundLocal, 1, D2BinderSession.ROOT);
                    callerSocket.send(new D2Frame(D2Frame.TXN, 1, 0, D2Frame.FORWARDED | D2Frame.HAS_FDS,
                            origin.attach(request(1)), descriptor));
                    try (var response = callerSocket.receive(true)) {
                        check(waits.get() >= (exitBeforeSend ? 1 : 2), "peer-check-did-not-run");
                        if (exitBeforeSend) {
                            check(sent.get() == 0, "retired-origin-sent");
                        } else {
                            check(sent.get() == 1, "outbound-request-missing");
                            check(response == null && !android.os.Parcel.fixtureReadReply,
                                    "stale-origin-reply-decoded");
                        }
                    }
                } finally {
                    D2UnixSocket.closeDescriptor(descriptor);
                }
            } finally {
                child.getOutputStream().close();
                if (child.isAlive()) child.destroyForcibly().waitFor();
            }
        }
    }

    public static void main(String[] args) throws Exception {
        if (args[0].equals("framework-feature-method-missing")) {
            try {
                PermissionManager.setD2ThreadPermissionCheck(permission -> 0);
                throw new AssertionError("missing-feature-hook-enabled-legacy-setter");
            } catch (SecurityException expected) {
                check(expected.getMessage().contains("requires the framework dispatcher"),
                        "missing-feature-hook-wrong-rejection");
            }
            System.out.println("PASS " + args[0]);
            return;
        }
        if (args[0].equals("framework-setter-off")) {
            long previous = Binder.clearCallingIdentity();
            try {
                Binder.restoreCallingIdentity(((long) PEER.uid << 32) | (1L << 30) | PEER.pid);
                try {
                    PermissionManager.setD2ThreadPermissionCheck(permission -> -1);
                } catch (SecurityException denied) {
                    throw new AssertionError("off-setter-wrong-rejection");
                }
                check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == -1,
                        "off-setter-did-not-install");
                PermissionManager.setD2ThreadPermissionCheck(null);
                check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == 0,
                        "off-setter-did-not-clear");
            } finally {
                Binder.restoreCallingIdentity(previous);
            }
            System.out.println("PASS " + args[0]);
            return;
        }
        if (args[0].equals("framework-setter-forgery")) {
            java.util.function.ToIntFunction<String> forged = permission -> 0;
            try {
                PermissionManager.setD2ThreadPermissionCheck(forged);
                throw new AssertionError("untrusted-framework-setter");
            } catch (SecurityException expected) {
                check(expected.getMessage().contains("requires the framework dispatcher"),
                        "framework-setter-wrong-rejection");
            }
            var setter = PermissionManager.class.getMethod("setD2ThreadPermissionCheck",
                    java.util.function.ToIntFunction.class);
            try {
                setter.invoke(null, forged);
                throw new AssertionError("untrusted-reflective-framework-setter");
            } catch (java.lang.reflect.InvocationTargetException expected) {
                check(expected.getCause() instanceof SecurityException, "framework-setter-reflective-cause");
            }
            var flag = PermissionManager.class.getDeclaredField("sD2ThreadScope");
            flag.setAccessible(true);
            @SuppressWarnings("unchecked")
            var scopeFlag = (ThreadLocal<Boolean>) flag.get(null);
            long old = Binder.clearCallingIdentity();
            try {
                scopeFlag.set(Boolean.TRUE);
                Binder.restoreCallingIdentity(((long) PEER.uid << 32) | (1L << 30) | PEER.pid);
                check(PermissionManager.checkPermission("mapped", PEER.pid, PEER.uid, 0) == -1,
                        "framework-flag-minted-permission");
            } finally {
                scopeFlag.remove();
                Binder.restoreCallingIdentity(old);
            }
            System.out.println("PASS " + args[0]);
            return;
        }
        if (args[0].equals("scope-setter-forgery")) {
            try {
                D2OperationPermission.install(new D2OperationPermission.Scope(
                        (uid, pid, permission) -> Decision.GRANTED, TARGET, null,
                        PEER.uid, PEER.pid, false, null));
                throw new AssertionError("untrusted-scope-setter");
            } catch (SecurityException expected) {
                check(expected.getMessage().contains("requires the framework dispatcher"),
                        "scope-setter-wrong-rejection");
            }
            System.out.println("PASS " + args[0]);
            return;
        }
        System.load(System.getProperty("d2.toy.native"));
        if (args[0].equals("connect")) {
            try (var socket = D2UnixSocket.connect(args[1])) {
                System.in.read();
            }
            return;
        }
        if (args[0].startsWith("inherited-peer-")) {
            inheritedPeerClosesChannel(args[1], args[0].endsWith("oneway"));
            System.out.println("PASS " + args[0]);
            return;
        }
        if (args[0].startsWith("kernel-")) {
            kernelPeer(args[1], "peer-" + args[0].substring("kernel-".length()));
            System.out.println("PASS " + args[0]);
            return;
        }
        try (var listener = D2UnixSocket.listen(args[1]);
             var client = D2UnixSocket.connect(args[1]);
             var server = listener.accept()) {
            if (args[0].startsWith("relay-")) {
                if (args[0].equals("relay-end-to-end")) {
                    relayEndToEnd(server, client, args[1]);
                } else if (args[0].equals("relay-origin-exit-send")
                        || args[0].equals("relay-origin-change-decode")) {
                    relayAuthorityAfterWait(server, client, args[1], args[0].endsWith("-send"));
                } else {
                    forwardedReceipt(server, client, args[0].substring("relay-".length()));
                }
                System.out.println("PASS " + args[0]);
                return;
            }
            if (args[0].startsWith("restore-failure-")) {
                restoreSteps(server, args[0].substring("restore-failure-".length()));
                System.out.println("PASS " + args[0]);
                return;
            }
            switch (args[0]) {
                case "poisoned-after-restore" -> poisonedAfterRestore(server, client);
                case "untrusted-constructor" -> untrustedConstructor(server, client);
                case "full-queue" -> fullQueueKeepsChannel(server);
                case "permissions" -> permissions(server, client);
                case "framework-shortcut", "content-app-op" ->
                        frameworkPermissions(server, args[0].equals("content-app-op"));
                case "peer-deadline", "permission-deadline" ->
                        checkDeadline(server, args[0].equals("permission-deadline"));
                case "manifest-wiring", "handle-wiring", "reverse-wiring" -> publishedWiring(server, args[0]);
                case "fifo" -> fifo(client, server);
                case "route" -> guardedRoute(server);
                case "invalid-oneway" -> rejectedOnewayClosesChannel(client, server);
                case "authority-unavailable-sync", "authority-unavailable-oneway" ->
                        authorityUnavailableClosesChannel(client, server, args[0].endsWith("oneway"));
                case "scope-setup-failure" -> scopeSetupFailure(server);
                case "receipts-on", "receipts-off" -> socketReceipts(server, client, args[0].equals("receipts-on"));
                default -> verifyPeer(server, args[0]);
            }
        }
        System.out.println("PASS " + args[0]);
    }
}
