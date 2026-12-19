package adapter.activity;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** A closed peer makes ACK fail while the endpoint's cleanup remains blocked. */
final class HandshakeCleanupTest {
    public static void main(String[] args) throws Exception {
        App owner = new App("toy.service", HostNative.uid());
        CountDownLatch entered = new CountDownLatch(1);
        CountDownLatch allowDispatcher = new CountDownLatch(1);
        CountDownLatch closing = new CountDownLatch(1);
        CountDownLatch allowClose = new CountDownLatch(1);
        CountDownLatch admissionReleased = new CountDownLatch(1);
        AtomicReference<Throwable> outcome = new AtomicReference<>();
        D2SocketTransport.Services backend = (D2SocketTransport.Services) Proxy.newProxyInstance(
                D2SocketTransport.Services.class.getClassLoader(),
                new Class<?>[]{D2SocketTransport.Services.class}, (proxy, method, arguments) -> {
                    return switch (method.getName()) {
                        case "authenticate" -> new D2SocketTransport.Caller() {
                            @Override
                            public App app() { return new App("toy.client", owner.uid); }
                        };
                        case "endpoint" -> new Target(owner, "toy.service/.Echo", "toy.service", true, null);
                        case "bind" -> {
                            entered.countDown();
                            await(allowDispatcher, "dispatcher was not released");
                            yield new D2Channel.Dispatcher() {
                                @Override
                                public void transact(D2Channel channel, Peer peer, D2Frame frame) {}

                                @Override
                                public void close() {
                                    closing.countDown();
                                    try {
                                        await(allowClose, "cleanup was not released");
                                    } catch (InterruptedException interrupted) {
                                        Thread.currentThread().interrupt();
                                    }
                                }
                            };
                        }
                        default -> throw new AssertionError(method);
                    };
                });

        try (D2UnixSocket listener = D2UnixSocket.listen(args[0]);
             D2UnixSocket peer = D2UnixSocket.connect(args[0]);
             D2UnixSocket accepted = listener.accept()) {
            Thread handshake = new Thread(() -> {
                try {
                    D2SocketTransport.accept(accepted, owner, "toy.service", backend);
                    outcome.set(new AssertionError("ACK to a closed peer succeeded"));
                } catch (Throwable failure) {
                    outcome.set(failure);
                } finally {
                    admissionReleased.countDown();
                }
            });
            handshake.setDaemon(true);
            handshake.start();
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (DataOutputStream out = new DataOutputStream(bytes)) {
                out.writeByte(0);
                out.writeUTF("toy.client");
                out.writeUTF("toy.service/.Echo");
                out.writeUTF("");
            }
            peer.send(new D2Frame(D2Frame.HELLO, 0, 0, 0, bytes.toByteArray()));
            await(entered, "bind did not reach the endpoint");
            peer.close();
            allowDispatcher.countDown();
            await(closing, "abandoned endpoint did not enter cleanup");
            if (!admissionReleased.await(1, TimeUnit.SECONDS)) {
                throw new AssertionError("blocked endpoint cleanup held the admission slot");
            }
            if (!(outcome.get() instanceof IOException)) throw new AssertionError(outcome.get());
            System.out.println("ACK FAILURE RELEASED ADMISSION WHILE ENDPOINT CLEANUP WAS BLOCKED");
        } finally {
            allowDispatcher.countDown();
            allowClose.countDown();
        }
    }

    private static void await(CountDownLatch latch, String problem) throws InterruptedException {
        if (!latch.await(4, TimeUnit.SECONDS)) throw new AssertionError(problem);
    }
}
