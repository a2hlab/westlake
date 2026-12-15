package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import java.io.BufferedReader;
import java.io.EOFException;
import java.io.IOException;
import java.util.function.Consumer;
import java.io.InputStreamReader;
import java.nio.ByteBuffer;
import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Independent client and service JVMs running the same transport as the bridge. */
public final class ToyApp {
    private static final String SERVICE = "toy.service";
    private static final String CLIENT = "toy.client";
    private static final String COMPONENT = SERVICE + "/.Echo";
    private static final String PROCESS = SERVICE + ":remote";

    private static void check(boolean ok, String problem) {
        if (!ok) throw new AssertionError(problem);
    }

    private static Target target(int ownerUid) {
        return target(ownerUid, Kind.SERVICE);
    }

    private static Target target(int ownerUid, Kind kind) {
        String key = kind == Kind.SERVICE ? COMPONENT : "toy." + kind.name();
        return new Target(new App(SERVICE, ownerUid), key, PROCESS, true, "toy.permission.ECHO");
    }

    private static void serve(String address, int allowedUid, int sessions, boolean recovery) throws Exception {
        Target service = target(HostNative.uid());
        D2SocketTransport.Services registry = new D2SocketTransport.Services() {
            @Override
            public D2SocketTransport.Caller authenticate(D2UnixSocket socket, Peer peer,
                    String name) {
                if (!CLIENT.equals(name)) return null;
                return new D2SocketTransport.Caller() {
                    @Override
                    public App app() { return new App(name, allowedUid); }

                    @Override
                    public D2ServiceRouter.PermissionCheck permissions(Target target) {
                        return (uid, pid, permission) -> uid == allowedUid
                                && "toy.permission.ECHO".equals(permission);
                    }
                };
            }

            @Override
            public Target endpoint(Kind kind, String component) {
                Target expected = target(service.owner.uid, kind);
                return expected.component.equals(component) ? expected : null;
            }

            @Override
            public D2Channel.Dispatcher bind(Kind kind, Target target, D2SocketTransport.Caller caller,
                    Peer peer, String action, long deadline, Consumer<Runnable> cleanup) {
                System.out.println("ALLOW uid=" + peer.uid + " pid=" + peer.pid);
                return (channel, actual, data) -> {
                    check(actual == peer, "per-transaction caller was not the authenticated peer");
                    byte op = data.payload[0];
                    if (op == 3) {
                        System.out.println("STALLING");
                        return;
                    }
                    if (op == 2) {
                        try (D2Frame callback = channel.transact(new byte[]{42}, false)) {
                            check(callback.payload[0] == 77, "nested callback reply differs");
                        }
                    }
                    if (op == 4) {
                        check(data.descriptors().length == 1, "received FD missing");
                        int fd = data.descriptors()[0];
                        check(HostNative.closeOnExec(fd), "receiver FD inherited across exec");
                        check(HostNative.readByte(fd) == 43, "receiver FD does not name sent file");
                    }
                    channel.reply(data, ByteBuffer.allocate(8).putInt(actual.uid).putInt(actual.pid).array());
                };
            }
        };

        try (D2UnixSocket listener = D2UnixSocket.listen(address)) {
            try {
                listener.peer();
                throw new AssertionError("Listening socket returned a peer");
            } catch (IOException expected) {
                // No peer exists until an actual connection.
            }
            System.out.println("READY uid=" + service.owner.uid + " pid=" + ProcessHandle.current().pid());
            for (int i = 0; i < sessions; i++) {
                try (D2UnixSocket accepted = listener.accept()) {
                    Peer observed = accepted.peer();
                    try (D2Channel channel = D2SocketTransport.accept(accepted, service.owner, PROCESS, registry)) {
                        channel.awaitClosed();
                        if (recovery) return;
                    } catch (SecurityException expected) {
                        System.out.println("DENY uid=" + observed.uid + " pid=" + observed.pid);
                    } catch (IOException expected) {
                        System.out.println("REFUSE FRAME");
                    }
                }
                // Let the harness finish the two disconnects before the next accept.
                if (recovery && i == 0) check(System.in.read() == '\n', "missing accept recovery signal");
            }
        }
    }

    private static D2SocketTransport.Verification requireFixtureOwner(
            D2UnixSocket socket, Peer peer, Target target) {
        // Toy processes have no AppMgr. Production verifies the PID against AppMgr.
        check(peer.pid > 0 && target.owner.packageName.equals(SERVICE), "unexpected fixture owner");
        return () -> {};
    }

    private static D2SocketTransport transport(String address, AtomicBoolean misplaced) {
        Thread bindingThread = Thread.currentThread();
        return new D2SocketTransport(target -> address, Kind.SERVICE, "toy.ECHO", (channel, peer, request) -> {
            if (Thread.currentThread() != bindingThread) {
                misplaced.set(true);
                throw new IOException("nested IPC did not return to the waiting thread");
            }
            check(request.payload[0] == 42, "unexpected nested callback");
            channel.reply(request, new byte[]{77});
        }, ToyApp::requireFixtureOwner);
    }

    private static void checkCallingIdentity(D2Frame reply) {
        ByteBuffer seen = ByteBuffer.wrap(reply.payload);
        check(seen.getInt() == HostNative.uid(), "service observed another UID");
        check(seen.getInt() == ProcessHandle.current().pid(), "service observed another PID");
    }

    private static void call(String address, int serverUid, boolean allow, int times, String file)
            throws IOException {
        App app = new App(CLIENT, HostNative.uid());
        Target service = target(serverUid);
        check(D2ServiceRouter.route(true, app.packageName, CLIENT, service.owner.packageName,
                service.process) == D2ServiceRouter.Route.REMOTE, "cross-app bind route");
        AtomicBoolean misplaced = new AtomicBoolean();
        D2SocketTransport transport = transport(address, misplaced);
        for (int i = 0; i < times; i++) {
            try (D2Channel channel = transport.bind(app, service)) {
                check(allow, "incorrect admission decision for actual socket peer");
                try (D2Frame reply = channel.transact(new byte[]{2}, false)) {
                    checkCallingIdentity(reply);
                }
                int fd = HostNative.openFile(file);
                check(fd >= 0, "fixture file could not be opened");
                try (D2Frame reply = channel.transact(new byte[]{4}, false, fd)) {
                    checkCallingIdentity(reply);
                } finally {
                    D2UnixSocket.closeDescriptor(fd);
                }
                System.out.println("CLIENT ALLOWED");
            } catch (SecurityException denied) {
                check(!allow, "legitimate peer was refused: " + denied);
                System.out.println("CLIENT REFUSED");
            } catch (IOException disconnected) {
                check(!misplaced.get(), "nested IPC did not return to the waiting thread");
                if (!allow && serverUid != HostNative.uid()
                        && "D2 service socket owner unverified".equals(disconnected.getMessage())
                        && disconnected.getCause() instanceof SecurityException) {
                    System.out.println("CLIENT OWNER UNKNOWN");
                    continue;
                }
                throw disconnected;
            }
        }
    }

    private static void handles(String address, int ownerUid) throws IOException {
        App caller = new App(CLIENT, HostNative.uid());
        for (Kind kind : new Kind[]{Kind.PROVIDER, Kind.OBSERVER, Kind.RECEIVER}) {
            D2SocketTransport transport = new D2SocketTransport(resolved -> address, kind, null, null, ToyApp::requireFixtureOwner);
            try (D2Channel channel = transport.bind(caller, target(ownerUid, kind));
                 D2Frame reply = channel.transact(new byte[]{1}, false)) {
                checkCallingIdentity(reply);
                System.out.println("HANDLE " + kind + " PASS");
            } catch (SecurityException denied) {
                throw new AssertionError("authorized " + kind + " routed to the wrong handle kind", denied);
            }
        }
    }

    private static void deathClient(String address, int ownerUid) throws Exception {
        App caller = new App(CLIENT, HostNative.uid());
        try (BufferedReader control = new BufferedReader(new InputStreamReader(System.in))) {
            for (String op; (op = control.readLine()) != null;) {
                if ("exit".equals(op)) return;
                try (D2Channel channel = transport(address, new AtomicBoolean()).bind(caller, target(ownerUid))) {
                    CountDownLatch notified = new CountDownLatch(1);
                    channel.linkToDeath(notified::countDown);
                    System.out.println("BOUND peer=" + channel.peer.pid);
                    if ("stall".equals(op)) {
                        try {
                            channel.transact(new byte[]{3}, false).close();
                            throw new AssertionError("dead peer returned a successful reply");
                        } catch (EOFException dead) {
                            check(notified.await(500, TimeUnit.MILLISECONDS), "death recipient did not run");
                            // Report after closing the surrounding binding.
                        }
                    } else {
                        try (D2Frame reply = channel.transact(new byte[]{1}, false)) {
                            checkCallingIdentity(reply);
                        }
                    }
                }
                System.out.println("stall".equals(op) ? "DEAD" : "RECONNECTED");
            }
        }
    }


    public static void main(String[] args) throws Exception {
        check(HostNative.rejectsNonUnixPeer(), "non-Unix or pipe descriptor supplied credentials");
        switch (args[0]) {
            case "serve":
            case "serve-recovery":
                serve(args[1], Integer.parseInt(args[2]), Integer.parseInt(args[3]),
                        "serve-recovery".equals(args[0]));
                break;
            case "call":
                call(args[1], Integer.parseInt(args[2]), Boolean.parseBoolean(args[3]),
                        Integer.parseInt(args[4]), Path.of(args[5]).toString());
                break;
            case "death":
                deathClient(args[1], Integer.parseInt(args[2]));
                break;
            case "handles":
                handles(args[1], Integer.parseInt(args[2]));
                break;
            case "fd-errors":
                check(HostNative.malformedFrameFdDelta() == 0,
                        "malformed frame was accepted or leaked its SCM_RIGHTS fds");
                System.out.println("D2 MALFORMED FD CLEANUP PASS");
                break;
            case "early":
                try (D2UnixSocket s = D2UnixSocket.connect(args[1])) {
                    s.send(new D2Frame(D2Frame.TXN, 1, 0, 0, new byte[]{1}));
                    check(s.receive() == null, "unauthenticated transaction got a reply");
                }
                break;
            case "instant-close":
                try (D2UnixSocket s = D2UnixSocket.connect(args[1])) {
                    check(s.peer().uid == Integer.parseInt(args[2]), "instant-close peer identity");
                }
                break;
            default:
                throw new IllegalArgumentException("Unknown toy app role");
        }
    }
}
