package adapter.activity;

import adapter.activity.D2ServiceRouter.Peer;
import java.io.EOFException;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** One authenticated socket session with bounded synchronous, nested and oneway transactions. */
final class D2Channel implements AutoCloseable {
    private static final int MAX_PENDING = 64;
    private static final int MAX_NESTED = 16;
    private static final int MAX_RECEIVED_BYTES = 4 * D2Frame.MAX_PAYLOAD;
    private static final int MAX_RECEIVED_FDS = 128;
    private static final long TIMEOUT_NANOS = TimeUnit.SECONDS.toNanos(30);

    interface Dispatcher extends AutoCloseable {
        void transact(D2Channel channel, Peer caller, D2Frame request) throws IOException;

        default void attached(D2Channel channel) throws IOException {}

        default void receiving(D2Frame frame) throws IOException {}

        default void release(byte[] payload) throws IOException {
            throw new IOException("D2 object release not registered");
        }

        @Override
        default void close() {}
    }

    private final class Incoming implements Runnable {
        final D2Frame frame;

        Incoming(D2Frame frame) {
            this.frame = frame;
        }

        @Override
        public void run() {
            try {
                deliver(frame);
            } catch (IOException | RuntimeException e) {
                close();
            } catch (Error fatal) {
                close();
                throw fatal;
            }
        }
    }

    private static final class Pending {
        final ArrayDeque<D2Frame> ready = new ArrayDeque<>();
        boolean cancelled;
        boolean replied;

        synchronized boolean offer(D2Frame frame) {
            if (cancelled || replied || ready.size() >= MAX_NESTED) return false;
            if (frame.type == D2Frame.REPLY) replied = true;
            ready.addLast(frame);
            notifyAll();
            return true;
        }

        synchronized D2Frame await(long deadline) throws IOException {
            while (ready.isEmpty() && !cancelled) {
                long left = deadline - System.nanoTime();
                if (left <= 0) throw new IOException("D2 transaction timed out");
                try {
                    TimeUnit.NANOSECONDS.timedWait(this, left);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IOException("D2 transaction interrupted", e);
                }
            }
            if (cancelled) throw new EOFException("D2 peer disconnected");
            return ready.removeFirst();
        }

        synchronized void cancel() {
            cancelled = true;
            while (!ready.isEmpty()) ready.removeFirst().close();
            notifyAll();
        }
    }

    private final D2UnixSocket socket;
    final Peer peer;
    private final Dispatcher dispatcher;
    private final Runnable retired;
    private final Runnable deferCleanup;
    private final ThreadLocal<Integer> parent = new ThreadLocal<>();
    private final Map<Integer, Pending> pending = new HashMap<>();
    private final Set<Runnable> death = new LinkedHashSet<>();
    private final ThreadPoolExecutor workers = executor("D2 dispatch", 4);
    private final ThreadPoolExecutor oneway = executor("D2 oneway", 1);
    private final CountDownLatch terminated = new CountDownLatch(1);
    private final Object state = new Object();
    private final AtomicInteger receivedBytes = new AtomicInteger();
    private final AtomicInteger receivedFds = new AtomicInteger();
    private int last;
    // The reader holds a slot until it can no longer call receiving or release.
    private int active = 1;
    private boolean drained;
    private volatile boolean closed;

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher) throws IOException {
        this(socket, peer, dispatcher, null);
    }

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired)
            throws IOException {
        this(socket, peer, dispatcher, retired, null);
    }

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired,
            Runnable deferCleanup) throws IOException {
        this.socket = socket;
        this.peer = peer;
        this.dispatcher = dispatcher;
        this.retired = retired;
        this.deferCleanup = deferCleanup;
        if (dispatcher != null) dispatcher.attached(this);
        daemon(this::readLoop, "D2 socket reader").start();
    }

    private static Thread daemon(Runnable action, String name) {
        Thread thread = new Thread(action, name);
        thread.setDaemon(true);
        return thread;
    }

    private static ThreadPoolExecutor executor(String name, int size) {
        return new ThreadPoolExecutor(size, size, 0, TimeUnit.SECONDS, new ArrayBlockingQueue<>(64),
                action -> daemon(action, name));
    }

    boolean isAlive() {
        return !closed;
    }

    void linkToDeath(Runnable recipient) throws IOException {
        synchronized (state) {
            if (closed) throw new EOFException("D2 peer disconnected");
            if (death.size() >= MAX_PENDING) throw new IOException("Too many D2 death recipients");
            death.add(recipient);
        }
    }

    boolean unlinkToDeath(Runnable recipient) {
        synchronized (state) {
            return death.remove(recipient);
        }
    }

    void awaitClosed() throws InterruptedException {
        terminated.await();
    }

    D2Frame transact(byte[] bytes, boolean async, int... descriptors) throws IOException {
        return transact(bytes, async, null, descriptors);
    }

    D2Frame transact(byte[] bytes, boolean async, Runnable sent, int... descriptors)
            throws IOException {
        final int txn;
        Pending answer = async ? null : new Pending();
        synchronized (state) {
            if (closed) throw new EOFException("D2 peer disconnected");
            if (pending.size() >= MAX_PENDING || last == Integer.MAX_VALUE) {
                throw new IOException("D2 pending transaction limit");
            }
            txn = ++last;
            if (answer != null) pending.put(txn, answer);
        }
        Integer incoming = parent.get();
        int flags = (async ? D2Frame.ONEWAY : 0) | (descriptors.length != 0 ? D2Frame.HAS_FDS : 0);
        long deadline = System.nanoTime() + TIMEOUT_NANOS;
        try {
            socket.send(new D2Frame(D2Frame.TXN, txn, incoming == null ? 0 : incoming,
                    flags, bytes, descriptors));
            if (sent != null) sent.run();
            if (async) return null;
            for (;;) {
                D2Frame frame = answer.await(deadline);
                if (frame.type == D2Frame.REPLY) return frame;
                deliver(frame);
            }
        } catch (IOException | RuntimeException e) {
            close();
            throw e;
        } finally {
            if (answer != null) {
                synchronized (state) {
                    pending.remove(txn);
                }
                answer.cancel();
            }
        }
    }

    void reply(D2Frame request, byte[] bytes, int... descriptors) throws IOException {
        if ((request.flags & D2Frame.ONEWAY) != 0) return;
        int flags = descriptors.length == 0 ? 0 : D2Frame.HAS_FDS;
        socket.send(new D2Frame(D2Frame.REPLY, request.txn, 0, flags, bytes, descriptors));
    }

    private void deliver(D2Frame frame) throws IOException {
        boolean admitted;
        synchronized (state) {
            admitted = !closed;
            if (admitted) active++;
        }
        try (D2Frame request = frame) {
            if (!admitted) throw new EOFException("D2 peer disconnected");
            Integer enclosing = parent.get();
            try {
                if ((request.flags & D2Frame.ONEWAY) == 0) parent.set(request.txn);
                else parent.remove();
                if (dispatcher == null) throw new IOException("D2 reverse transaction not registered");
                dispatcher.transact(this, peer, request);
            } finally {
                if (enclosing == null) parent.remove();
                else parent.set(enclosing);
            }
        } finally {
            if (admitted) endCall();
        }
    }

    void beginCall() throws IOException {
        synchronized (state) {
            if (closed) throw new EOFException("D2 peer disconnected");
            active++;
        }
    }

    void endCall() {
        boolean teardown;
        synchronized (state) {
            teardown = --active == 0 && drained;
        }
        if (teardown) closeDispatcher();
    }

    private void closeDispatcher() {
        if (dispatcher == null && retired == null) return;
        if (deferCleanup != null) {
            try {
                deferCleanup.run();
            } finally {
                if (retired != null) retired.run();
            }
            return;
        }
        daemon(() -> {
            try {
                if (dispatcher != null) dispatcher.close();
            } finally {
                if (retired != null) retired.run();
            }
        }, "D2 endpoint cleanup").start();
    }

    void release(byte[] payload) throws IOException {
        socket.send(new D2Frame(D2Frame.RELEASE, 0, 0, 0, payload));
    }

    private boolean route(D2Frame frame) throws IOException {
        if (frame.type == D2Frame.RELEASE && dispatcher != null) {
            try (D2Frame release = frame) {
                dispatcher.release(release.payload);
                return true;
            }
        }
        if (frame.type != D2Frame.TXN && frame.type != D2Frame.REPLY) return false;
        if (frame.type == D2Frame.REPLY || frame.parent != 0) {
            int owner = frame.type == D2Frame.REPLY ? frame.txn : frame.parent;
            Pending target;
            synchronized (state) {
                target = pending.get(owner);
            }
            return target != null && target.offer(frame);
        }
        try {
            ((frame.flags & D2Frame.ONEWAY) == 0 ? workers : oneway).execute(new Incoming(frame));
            return true;
        } catch (RejectedExecutionException full) {
            return false;
        }
    }

    private void readLoop() {
        try {
            while (!closed) {
                D2Frame frame = socket.receive(true);
                if (frame == null) break;
                boolean accepted = false;
                try {
                    int haveBytes = D2Frame.HEADER_SIZE + frame.payload.length;
                    int haveFds = frame.descriptors().length;
                    int bytes = receivedBytes.addAndGet(haveBytes);
                    int fds = receivedFds.addAndGet(haveFds);
                    frame.onClose(() -> {
                        receivedBytes.addAndGet(-haveBytes);
                        receivedFds.addAndGet(-haveFds);
                    });
                    if (bytes > MAX_RECEIVED_BYTES || fds > MAX_RECEIVED_FDS) break;
                    if (dispatcher != null && (frame.type == D2Frame.TXN || frame.type == D2Frame.REPLY)) {
                        dispatcher.receiving(frame);
                    }
                    accepted = route(frame);
                    if (!accepted) break;
                } finally {
                    if (!accepted) frame.close();
                }
            }
        } catch (IOException | RuntimeException ignored) {
            // A failed frame or disconnected peer terminates this channel.
        } finally {
            try {
                close();
            } finally {
                endCall();
            }
        }
    }

    @Override
    public void close() {
        List<Runnable> notifications;
        List<Pending> waiters;
        synchronized (state) {
            if (closed) return;
            closed = true;
            notifications = new ArrayList<>(death);
            death.clear();
            waiters = new ArrayList<>(pending.values());
            pending.clear();
        }
        socket.close();
        for (Pending waiter : waiters) waiter.cancel();
        stop(workers);
        stop(oneway);
        boolean teardown;
        synchronized (state) {
            drained = true;
            teardown = active == 0;
        }
        terminated.countDown();
        if (!notifications.isEmpty()) {
            daemon(() -> {
                for (Runnable notify : notifications) {
                    try {
                        notify.run();
                    } catch (RuntimeException ignored) {
                        // Other death recipients still need notification.
                    }
                }
            }, "D2 disconnect").start();
        }
        if (teardown) closeDispatcher();
    }

    private static void stop(ThreadPoolExecutor executor) {
        // Running calls own their endpoint until return. Queued calls can be discarded.
        List<Runnable> queued = new ArrayList<>();
        executor.shutdown();
        executor.getQueue().drainTo(queued);
        for (Runnable task : queued) ((Incoming) task).frame.close();
    }
}
