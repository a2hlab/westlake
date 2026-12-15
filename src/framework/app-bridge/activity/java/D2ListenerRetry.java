package adapter.activity;

import java.io.IOException;
import java.net.BindException;
import java.net.ConnectException;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;

/** Collision-only admission; a successful exclusive bind never replaces another listener. */
final class D2ListenerRetry {
    private static final int[] DELAYS_MS = {10, 20, 40, 80, 150, 150};
    interface Binder { D2UnixSocket bind() throws IOException; }
    interface Owner { void verify(D2UnixSocket incumbent) throws IOException; }
    interface Operations {
        D2UnixSocket bind() throws IOException;
        void verify(long deadline) throws IOException;
    }
    interface Sleeper { void sleep(long millis) throws InterruptedException; }

    static D2UnixSocket listen(String address, Owner owner) throws IOException {
        return listen(address, owner, () -> D2UnixSocket.listen(address));
    }

    static D2UnixSocket listen(String address, Owner owner, Binder binder) throws IOException {
        return listen(new Operations() {
            public D2UnixSocket bind() throws IOException { return binder.bind(); }
            public void verify(long deadline) throws IOException {
                try (D2UnixSocket incumbent = D2UnixSocket.connect(address,
                        Math.min(deadline, System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(25)))) {
                    D2ServiceRouter.Peer peer = incumbent.peer();
                    if (peer.uid != android.os.Process.myUid() || peer.pid <= 0
                            || peer.pid == android.os.Process.myPid()) {
                        throw new IOException("D2 listener collision has an untrusted kernel peer");
                    }
                    D2SocketTransport.beforeDeadline(() -> {
                        owner.verify(incumbent);
                        return null;
                    }, unused -> {}, deadline);
                }
            }
        }, System::nanoTime, Thread::sleep);
    }

    static D2UnixSocket listen(Operations ops, LongSupplier clock, Sleeper sleeper) throws IOException {
        long deadline = clock.getAsLong() + TimeUnit.MILLISECONDS.toNanos(500);
        int waits = 0;
        BindException collision = null;
        // Refused probes can race the final descriptor close; the same deadline bounds rebinds.
        for (;;) {
            if (Thread.currentThread().isInterrupted()) throw new IOException("D2 listener interrupted");
            if (collision != null && clock.getAsLong() >= deadline) throw collision;
            try {
                D2UnixSocket bound = ops.bind();
                if (clock.getAsLong() >= deadline || Thread.currentThread().isInterrupted()) {
                    bound.close();
                    throw new IOException("D2 listener bind exceeded deadline");
                }
                return bound;
            } catch (BindException busy) {
                collision = busy;
            }
            if (waits == DELAYS_MS.length || clock.getAsLong() >= deadline) throw collision;
            try {
                ops.verify(deadline);
            } catch (ConnectException released) {
                // JNI emits this type only for ECONNREFUSED/ENOENT. Rebind still requires exclusivity.
                Thread.yield();
                continue;
            }
            long left = TimeUnit.NANOSECONDS.toMillis(deadline - clock.getAsLong());
            if (left <= 0) throw collision;
            try {
                sleeper.sleep(Math.min(DELAYS_MS[waits++], left));
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IOException("D2 listener interrupted", interrupted);
            }
        }
    }

    private D2ListenerRetry() {}
}
