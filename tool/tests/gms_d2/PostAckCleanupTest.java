package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** A rejected final owner proof closes an ACKed channel while its endpoint close is stalled. */
final class PostAckCleanupTest {
    public static void main(String[] args) throws Exception {
        App owner = new App("toy.service", HostNative.uid());
        App caller = new App("toy.client", owner.uid);
        Target target = new Target(owner, "toy.service/.Echo", "toy.service", true, null);
        CountDownLatch closing = new CountDownLatch(1);
        CountDownLatch unblock = new CountDownLatch(1);
        CountDownLatch released = new CountDownLatch(1);
        AtomicReference<Throwable> serverFailure = new AtomicReference<>();
        D2SocketTransport.Services backend = (D2SocketTransport.Services) Proxy.newProxyInstance(
                D2SocketTransport.Services.class.getClassLoader(),
                new Class<?>[]{D2SocketTransport.Services.class}, (proxy, method, arguments) -> {
                    return switch (method.getName()) {
                        case "authenticate" -> new D2SocketTransport.Caller() {
                            @Override
                            public App app() { return caller; }
                        };
                        case "endpoint" -> target;
                        case "bind" -> new D2Channel.Dispatcher() {
                            @Override
                            public void transact(D2Channel channel, Peer peer, D2Frame frame) {}

                            @Override
                            public void close() {
                                closing.countDown();
                                try {
                                    if (!unblock.await(6, TimeUnit.SECONDS)) {
                                        throw new AssertionError("fixture did not unblock cleanup");
                                    }
                                } catch (InterruptedException interrupted) {
                                    Thread.currentThread().interrupt();
                                }
                            }
                        };
                        default -> throw new AssertionError(method);
                    };
                });
        D2SocketTransport client = new D2SocketTransport(service -> args[0], Kind.SERVICE, "", null,
                (socket, peer, service) -> () -> {
                    throw new IOException("test final owner proof rejected");
                });
        try (D2UnixSocket listener = D2UnixSocket.listen(args[0])) {
            Thread server = new Thread(() -> {
                try {
                    D2SocketTransport.accept(listener.accept(), owner, target.process, backend,
                            D2UnixSocket.handshakeDeadline(), released::countDown);
                } catch (Throwable failed) {
                    serverFailure.set(failed);
                }
            });
            server.setDaemon(true);
            server.start();
            try (D2Channel ignored = client.bind(caller, target)) {
                throw new AssertionError("client accepted an obsolete owner proof");
            } catch (IOException failed) {
                if (!"test final owner proof rejected".equals(failed.getMessage())) throw failed;
            }
            if (!closing.await(4, TimeUnit.SECONDS)) throw new AssertionError("cleanup never started");
            if (!released.await(1, TimeUnit.SECONDS)) {
                throw new AssertionError("post-ACK cleanup retained the admission slot");
            }
            if (serverFailure.get() != null) throw new AssertionError(serverFailure.get());
            System.out.println("POST-ACK OWNER PROOF FAILURE RELEASED ADMISSION WHILE CLOSE BLOCKED");
        } finally {
            unblock.countDown();
        }
    }
}
