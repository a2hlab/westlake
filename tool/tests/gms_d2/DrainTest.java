package adapter.activity;

import adapter.activity.D2ServiceRouter.Peer;
import java.io.IOException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Drives the real channel and sockets, including dispatch on the synchronous waiter. */
final class DrainTest {
    private static final class BlockingEndpoint implements D2Channel.Dispatcher {
        final CountDownLatch entered = new CountDownLatch(1);
        final CountDownLatch leave = new CountDownLatch(1);
        final CountDownLatch cleaned = new CountDownLatch(1);
        final AtomicInteger closes = new AtomicInteger();

        @Override
        public void transact(D2Channel channel, Peer peer, D2Frame request) throws IOException {
            entered.countDown();
            for (;;) {
                try {
                    if (!leave.await(10, TimeUnit.SECONDS)) throw new IOException("fixture timed out");
                    return;
                } catch (InterruptedException expected) {
                    // Java dispatch is allowed to finish even when interrupted.
                }
            }
        }

        @Override
        public void close() {
            closes.incrementAndGet();
            cleaned.countDown();
        }
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) throws Exception {
        String address = args[0];
        boolean nested = Boolean.parseBoolean(args[1]);
        HostNative.uid();
        BlockingEndpoint endpoint = new BlockingEndpoint();
        D2Channel.Dispatcher reverse = (channel, peer, request) -> {
            try (D2Frame result = channel.transact(new byte[]{2}, false)) {
                channel.reply(request, result.payload);
            }
        };
        try (D2UnixSocket listener = D2UnixSocket.listen(address);
             D2UnixSocket initiator = D2UnixSocket.connect(address);
             D2UnixSocket recipient = listener.accept();
             D2Channel client = new D2Channel(initiator, initiator.peer(), nested ? endpoint : null);
             D2Channel server = new D2Channel(recipient, recipient.peer(), nested ? reverse : endpoint)) {
            AtomicReference<Throwable> outcome = new AtomicReference<>();
            Thread caller = new Thread(() -> {
                try (D2Frame ignored = client.transact(new byte[]{1}, false)) {
                    outcome.set(new AssertionError("disconnected call replied"));
                } catch (Throwable failure) {
                    outcome.set(failure);
                }
            });
            caller.setDaemon(true);
            caller.start();
            try {
                check(endpoint.entered.await(5, TimeUnit.SECONDS), "blocking dispatcher did not enter");
                (nested ? client : server).close();
                check(!endpoint.cleaned.await(400, TimeUnit.MILLISECONDS),
                        "endpoint closed before " + (nested ? "nested" : "worker") + " dispatch returned");
            } finally {
                endpoint.leave.countDown();
            }
            caller.join(5000);
            check(!caller.isAlive() && outcome.get() instanceof IOException,
                    "disconnected call did not return an I/O failure: " + outcome.get());
            check(endpoint.cleaned.await(5, TimeUnit.SECONDS) && endpoint.closes.get() == 1,
                    "endpoint did not close exactly once");
        }
        System.out.println("DRAIN " + (nested ? "nested" : "worker") + " PASS");
    }
}
