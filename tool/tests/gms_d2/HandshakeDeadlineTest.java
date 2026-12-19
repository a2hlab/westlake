package adapter.activity;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Target;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** A silent peer or stuck platform bind cannot hold the handshake past its deadline. */
final class HandshakeDeadlineTest {
    public static void main(String[] args) throws Exception {
        App owner = new App("toy.service", HostNative.uid());
        boolean busy = args.length > 1;
        boolean late = busy && "late".equals(args[1]);
        boolean replacement = busy && "replacement".equals(args[1]);
        java.util.concurrent.atomic.AtomicBoolean retired = new java.util.concurrent.atomic.AtomicBoolean();
        CountDownLatch entered = new CountDownLatch(1);
        CountDownLatch leave = new CountDownLatch(1);
        CountDownLatch disposed = new CountDownLatch(1);
        CountDownLatch authorityReturned = new CountDownLatch(1);
        CountDownLatch lateBind = new CountDownLatch(1);
        D2SocketTransport.Services backend = (D2SocketTransport.Services) Proxy.newProxyInstance(
                D2SocketTransport.Services.class.getClassLoader(),
                new Class<?>[]{D2SocketTransport.Services.class},
                (proxy, method, arguments) -> {
                    if (!busy) throw new AssertionError("silent peer reached backend: " + method);
                    switch (method.getName()) {
                        case "installedApp":
                            if (late) delayedAuthority(entered, leave, authorityReturned);
                            return new App("toy.client", owner.uid);
                        case "authenticate":
                            if (late) delayedAuthority(entered, leave, authorityReturned);
                            return Proxy.newProxyInstance(method.getReturnType().getClassLoader(),
                                    new Class<?>[]{method.getReturnType()}, (identity, call, values) -> {
                                        if ("validate".equals(call.getName()) && retired.get()) {
                                            throw new SecurityException("test installation replaced");
                                        }
                                        return "app".equals(call.getName())
                                                ? new App("toy.client", owner.uid) : null;
                                    });
                        case "endpoint":
                            return new Target(owner, "toy.service/.Echo", "toy.service", true, null);
                        case "permissions":
                            return null;
                        case "bind":
                            if (late) {
                                lateBind.countDown();
                                throw new AssertionError("late authority started a bind");
                            }
                            entered.countDown();
                            if (replacement) retired.set(true);
                            while (!replacement) {
                                try {
                                    if (!leave.await(10, TimeUnit.SECONDS)) {
                                        throw new IOException("fixture did not release platform bind");
                                    }
                                    break;
                                } catch (InterruptedException expected) {
                                    // Simulate a system IPC that ignores interruption.
                                }
                            }
                            return new D2Channel.Dispatcher() {
                                @Override
                                public void transact(D2Channel channel, D2ServiceRouter.Peer peer,
                                        D2Frame request) {}

                                @Override
                                public void close() { disposed.countDown(); }
                            };
                        default:
                            throw new AssertionError(method);
                    }
                });
        try (D2UnixSocket listener = D2UnixSocket.listen(args[0]);
             D2UnixSocket peer = D2UnixSocket.connect(args[0]);
             D2UnixSocket accepted = listener.accept()) {
            CountDownLatch done = new CountDownLatch(1);
            AtomicReference<Throwable> outcome = new AtomicReference<>();
            Thread handshake = new Thread(() -> {
                try (D2Channel ignored = D2SocketTransport.accept(accepted, owner, "toy.service", backend)) {
                    outcome.set(new AssertionError("accepted unfinished platform bind"));
                } catch (Throwable failure) {
                    outcome.set(failure);
                } finally {
                    done.countDown();
                }
            });
            handshake.setDaemon(true);
            long start = System.nanoTime();
            handshake.start();
            try {
                if (busy) {
                    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                    try (DataOutputStream fields = new DataOutputStream(bytes)) {
                        fields.writeByte(D2HandleTransport.Kind.SERVICE.ordinal());
                        fields.writeUTF("toy.client");
                        fields.writeUTF("toy.service/.Echo");
                        fields.writeUTF("");
                    }
                    peer.send(new D2Frame(D2Frame.HELLO, 0, 0, 0, bytes.toByteArray()));
                    if (!entered.await(2, TimeUnit.SECONDS)) {
                        throw new AssertionError("platform bind did not start");
                    }
                }
                if (!done.await(7, TimeUnit.SECONDS)) {
                    throw new AssertionError((busy ? "platform bind" : "silent peer")
                            + " did not expire within the handshake bound: " + outcome.get());
                }
                if (replacement) {
                    if (!(outcome.get() instanceof SecurityException)
                            || !disposed.await(2, TimeUnit.SECONDS)) {
                        throw new AssertionError("binding accepted a replaced installation", outcome.get());
                    }
                    try (D2Frame denial = peer.receive()) {
                        if (denial == null || denial.type != D2Frame.ERROR) {
                            throw new AssertionError("binding was published after replacement");
                        }
                    }
                    System.out.println("HANDSHAKE installation replacement refused");
                    return;
                }
                if (!(outcome.get() instanceof IOException)) {
                    throw new AssertionError((busy ? "platform bind" : "silent peer")
                            + " did not expire within the handshake bound: " + outcome.get());
                }
            } finally {
                leave.countDown();
            }
            long millis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start);
            if (millis < 4000) throw new AssertionError("handshake expired immediately: " + millis);
            if (late) {
                if (!authorityReturned.await(5, TimeUnit.SECONDS)
                        || lateBind.await(500, TimeUnit.MILLISECONDS)) {
                    throw new AssertionError("late authority started a bind or failed to return");
                }
            } else if (busy && !disposed.await(5, TimeUnit.SECONDS)) {
                throw new AssertionError("late endpoint was not disposed");
            }
            System.out.println("HANDSHAKE-DEADLINE PASS " + (late ? "late-authority" : busy ? "platform" : "silent") + " ms=" + millis);
        }
    }
    private static void delayedAuthority(CountDownLatch entered, CountDownLatch leave,
            CountDownLatch returned) throws IOException {
        entered.countDown();
        for (;;) {
            try {
                if (!leave.await(10, TimeUnit.SECONDS)) throw new IOException("authority not released");
                returned.countDown();
                return;
            } catch (InterruptedException ignored) {
                // The protected continuation must recheck even if the backend ignored cancellation.
            }
        }
    }

}
