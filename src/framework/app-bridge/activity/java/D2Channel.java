package adapter.activity;

import adapter.activity.D2ServiceRouter.Peer;
import java.util.UUID;
import adapter.core.GmsD2Feature;
import java.io.EOFException;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Callable;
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
    private static final Set<Receipt> activeSyncReceipts = new HashSet<>();

    interface Dispatcher extends AutoCloseable {
        void transact(D2Channel channel, Peer caller, D2Frame request) throws IOException;

        default void attached(D2Channel channel) throws IOException {}

        default void receiving(D2Frame frame) throws IOException {}

        /** The session behind this dispatcher, including a registered endpoint wrapper. */
        default Dispatcher receiptOwner() { return this; }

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
                deliver(frame, System.nanoTime() + TIMEOUT_NANOS);
            } catch (IOException | RuntimeException e) {
                close();
            } catch (Error fatal) {
                close();
                throw fatal;
            } finally {
                synchronized (state) {
                    queuedInbound--;
                }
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
    private record Dispatch(int txn, long deadline, D2Frame request, Receipt receipt) {}
    private final ThreadLocal<Dispatch> dispatch = new ThreadLocal<>();

    final class Receipt {
        private final Thread thread = Thread.currentThread();
        private final D2Frame request;
        private final Object target;
        private final Object localParent;
        private boolean retired;

        private Receipt(D2Frame request, Object target) throws IOException {
            this.request = request;
            this.target = target;
            localParent = D2OperationPermission.localBinderParent();
            if ((request.flags & D2Frame.ONEWAY) == 0) {
                synchronized (activeSyncReceipts) {
                    activeSyncReceipts.add(this);
                }
            }
        }

        Object target() { return target; }
        D2UnixSocket socket() { return socket; }

        boolean matchesTarget() {
            return D2OperationPermission.matchesLocalBinder(target, localParent);
        }

        boolean isCurrent(D2Channel connection) {
            Dispatch current = dispatch.get();
            return D2Channel.this == connection && thread == Thread.currentThread()
                    && !retired && !closed
                    && current != null && current.request() == request && current.receipt() == this;
        }

        void retire() {
            if (retired) return;
            retired = true;
            if ((request.flags & D2Frame.ONEWAY) == 0) {
                synchronized (activeSyncReceipts) {
                    activeSyncReceipts.remove(this);
                }
            }
        }
    }
    private final Map<Integer, Pending> pending = new HashMap<>();
    private final Set<Runnable> death = new LinkedHashSet<>();
    private final ThreadPoolExecutor workers = executor("D2 dispatch", 4);
    private final ThreadPoolExecutor oneway = executor("D2 oneway", 1);
    private final CountDownLatch terminated = new CountDownLatch(1);
    private final Object state = new Object();
    private final Set<D2Frame> receivedForDispatch =
            GmsD2Feature.enabled() ? new HashSet<>() : null;
    private final AtomicInteger receivedBytes = new AtomicInteger();
    private final AtomicInteger receivedFds = new AtomicInteger();
    private final Object requestSend = new Object();
    private final Object proof;
    private final UUID localNonce;
    private final UUID remoteNonce;
    private int lastForwarded;
    private int last;
    // The reader holds a slot until it can no longer call receiving or release.
    private int active = 1;
    private int queuedInbound;
    private boolean drained;
    private volatile boolean evicting;
    private volatile boolean closed;
    private volatile long lastActiveNanos = System.nanoTime();

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher) throws IOException {
        this(socket, peer, dispatcher, null);
    }

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired)
            throws IOException {
        this(socket, peer, dispatcher, retired, null);
    }

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired,
            Runnable deferCleanup) throws IOException {
        this(socket, peer, dispatcher, retired, deferCleanup, null);
    }

    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired,
            Runnable deferCleanup, Object proof) throws IOException {
        this.socket = socket;
        this.peer = peer;
        this.dispatcher = dispatcher;
        this.retired = retired;
        this.deferCleanup = deferCleanup;
        this.proof = proof;
        D2SocketTransport.ConnectionNonces nonces = proof == null ? null
                : D2SocketTransport.claimConnectionProof(proof, this, socket, peer, dispatcher);
        this.localNonce = nonces == null ? null : nonces.local();
        this.remoteNonce = nonces == null ? null : nonces.remote();
        try {
            if (dispatcher != null) dispatcher.attached(this);
            daemon(this::readLoop, "D2 socket reader").start();
        } catch (IOException | RuntimeException | Error failure) {
            D2SocketTransport.retireConnectionProof(socket, proof, this);
            throw failure;
        }
    }

    private static Thread daemon(Runnable action, String name) {
        Thread thread = new Thread(action, name);
        thread.setDaemon(true);
        return thread;
    }

    private static ThreadPoolExecutor executor(String name, int size) {
        ThreadPoolExecutor pool = new ThreadPoolExecutor(size, size, 10, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(64), action -> daemon(action, name));
        pool.allowCoreThreadTimeOut(true);
        return pool;
    }

    boolean isAlive() {
        return !closed;
    }

    long lastActiveNanos() {
        return lastActiveNanos;
    }

    boolean isIdle(long nowNanos, long idleThresholdNanos) {
        synchronized (state) {
            return !closed && !evicting && active == 1 && queuedInbound == 0 && pending.isEmpty()
                    && (nowNanos - lastActiveNanos) >= idleThresholdNanos;
        }
    }

    /**
     * Atomically claims an idle channel for eviction under the leaf channel lock so no new
     * transaction or inbound dispatch can begin between idleness check and close() outside the pool lock.
     */
    boolean claimIdleEviction(long nowNanos, long idleThresholdNanos) {
        synchronized (state) {
            if (closed || evicting || active != 1 || queuedInbound != 0 || !pending.isEmpty()
                    || (nowNanos - lastActiveNanos) < idleThresholdNanos) {
                return false;
            }
            evicting = true;
            return true;
        }
    }

    void linkToDeath(Runnable recipient) throws IOException {
        synchronized (state) {
            if (closed || evicting) throw new EOFException("D2 peer disconnected");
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
        return transact(bytes, async, 0, sent, descriptors);
    }

    D2Frame transact(byte[] bytes, boolean async, int additionalFlags, Runnable sent, int... descriptors)
            throws IOException {
        return transact(bytes, async, additionalFlags, sent, null, 0, null, descriptors);
    }

    D2Frame transact(byte[] bytes, boolean async, int additionalFlags, Runnable sent,
            D2Frame.Origin origin, long target, D2SocketTransport.Verification originCheck,
            int... descriptors) throws IOException {
        if ((origin != null || additionalFlags != 0 || originCheck != null) && StackWalker.getInstance(
                StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass() != D2BinderSession.class) {
            throw new SecurityException("D2 origin send requires the framework forwarder");
        }
        if (!GmsD2Feature.enabled()) return transactLegacy(bytes, async, sent, descriptors);
        int txn = 0;
        Pending answer = async ? null : new Pending();
        Dispatch incoming = dispatch.get();
        int flags = additionalFlags
                | (async ? D2Frame.ONEWAY : 0) | (descriptors.length != 0 ? D2Frame.HAS_FDS : 0);
        long deadline = incoming == null ? System.nanoTime() + TIMEOUT_NANOS : incoming.deadline();
        try {
            synchronized (requestSend) {
                txn = reserveTransaction(answer);
                byte[] payload = origin == null ? bytes
                        : origin.bind(localNonce, remoteNonce, txn, target).attach(bytes);
                lastActiveNanos = System.nanoTime();
                requireCurrentOrigin(originCheck);
                socket.sendHandshake(new D2Frame(D2Frame.TXN, txn,
                        async || incoming == null ? 0 : incoming.txn(),
                        flags, payload, descriptors), deadline);
            }
            if (sent != null) sent.run();
            if (async) return null;
            for (;;) {
                D2Frame frame = answer.await(deadline);
                if (frame.type == D2Frame.REPLY) return frame;
                deliver(frame, deadline);
            }
        } catch (IOException | RuntimeException e) {
            if (txn != 0) close();
            throw e;
        } finally {
            if (answer != null && txn != 0) {
                synchronized (state) {
                    pending.remove(txn);
                }
                answer.cancel();
            }
        }
    }

    private D2Frame transactLegacy(byte[] bytes, boolean async, Runnable sent, int[] descriptors)
            throws IOException {
        Pending answer = async ? null : new Pending();
        int txn = reserveTransaction(answer);
        return exchangeLegacy(bytes, async, sent, descriptors, txn, answer);
    }

    private int reserveTransaction(Pending answer) throws IOException {
        synchronized (state) {
            if (closed || evicting) throw new EOFException("D2 peer disconnected");
            if (pending.size() >= MAX_PENDING || last == Integer.MAX_VALUE) {
                throw new IOException("D2 pending transaction limit");
            }
            int txn = ++last;
            if (answer != null) pending.put(txn, answer);
            return txn;
        }
    }

    private D2Frame exchangeLegacy(byte[] bytes, boolean async, Runnable sent, int[] descriptors,
            int txn, Pending answer) throws IOException {
        Dispatch incoming = dispatch.get();
        int flags = (async ? D2Frame.ONEWAY : 0) | (descriptors.length != 0 ? D2Frame.HAS_FDS : 0);
        long deadline = incoming == null ? System.nanoTime() + TIMEOUT_NANOS : incoming.deadline();
        try {
            lastActiveNanos = System.nanoTime();
            socket.send(new D2Frame(D2Frame.TXN, txn, async || incoming == null ? 0 : incoming.txn(),
                    flags, bytes, descriptors));
            if (sent != null) sent.run();
            if (async) return null;
            for (;;) {
                D2Frame frame = answer.await(deadline);
                if (frame.type == D2Frame.REPLY) return frame;
                deliver(frame, deadline);
            }
        } catch (IOException | RuntimeException failure) {
            close();
            throw failure;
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
        lastActiveNanos = System.nanoTime();
        int flags = descriptors.length == 0 ? 0 : D2Frame.HAS_FDS;
        socket.send(new D2Frame(D2Frame.REPLY, request.txn, 0, flags, bytes, descriptors));
    }

    <T> T checkAuthority(Callable<T> check) throws IOException {
        Dispatch activeDispatch = dispatch.get();
        long deadline = activeDispatch == null
                ? System.nanoTime() + TIMEOUT_NANOS : activeDispatch.deadline();
        T result = D2SocketTransport.checkAuthority(check, deadline);
        if (closed) throw new EOFException("D2 peer disconnected");
        return result;
    }

    void requireCurrentOrigin(D2SocketTransport.Verification originCheck) throws IOException {
        D2OperationPermission.requireCurrentAuthority();
        if (originCheck != null) checkAuthority(() -> {
            originCheck.validate();
            return null;
        });
    }

    Receipt claimInbound(Dispatcher session, Peer caller, D2Frame request, Object target)
            throws IOException {
        Dispatch current = dispatch.get();
        if (receivedForDispatch == null || current == null
                || current.request() != request || current.receipt() != null
                || caller != peer || dispatcher == null || dispatcher.receiptOwner() != session) {
            throw new IOException("D2 dispatch has no unclaimed receipt for this session");
        }
        if (!D2SocketTransport.ownsConnectionProof(socket, proof, this)) {
            throw new IOException("D2 dispatch has no authenticated connection proof");
        }
        Peer verified = socket.peer();
        if (verified.uid != peer.uid || verified.pid != peer.pid || !socket.peerProcessAlive()) {
            throw new IOException("D2 socket identity no longer verified at dispatch");
        }
        Receipt receipt = new Receipt(request, java.util.Objects.requireNonNull(target));
        dispatch.set(new Dispatch(current.txn(), current.deadline(), request, receipt));
        return receipt;
    }

    private void deliver(D2Frame frame, long deadline) throws IOException {
        boolean admitted;
        synchronized (state) {
            admitted = (receivedForDispatch == null || receivedForDispatch.remove(frame))
                    && !closed && !evicting;
            if (admitted) active++;
        }
        try (D2Frame request = frame) {
            if (!admitted) throw new EOFException("D2 peer disconnected");
            Dispatch enclosing = dispatch.get();
            try {
                dispatch.set(new Dispatch((request.flags & D2Frame.ONEWAY) == 0 ? request.txn : 0,
                        deadline, request, null));
                if (dispatcher == null) throw new IOException("D2 reverse transaction not registered");
                dispatcher.transact(this, peer, request);
            } finally {
                Dispatch current = dispatch.get();
                if (current != null && current.request() == request && current.receipt() != null) {
                    current.receipt().retire();
                }
                if (enclosing == null) dispatch.remove();
                else dispatch.set(enclosing);
            }
        } finally {
            if (admitted) endCall();
        }
    }

    void beginCall() throws IOException {
        synchronized (state) {
            if (closed || evicting) throw new EOFException("D2 peer disconnected");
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
        if ((frame.flags & D2Frame.ONEWAY) != 0 && frame.parent != 0) return false;
        if (frame.type == D2Frame.REPLY || frame.parent != 0) {
            int owner = frame.type == D2Frame.REPLY ? frame.txn : frame.parent;
            Pending target;
            synchronized (state) {
                target = pending.get(owner);
            }
            return target != null && target.offer(frame);
        }
        synchronized (state) {
            if (closed || evicting) return false;
            queuedInbound++;
        }
        try {
            ((frame.flags & D2Frame.ONEWAY) == 0 ? workers : oneway).execute(new Incoming(frame));
            return true;
        } catch (RejectedExecutionException full) {
            synchronized (state) {
                queuedInbound--;
            }
            return false;
        }
    }

    private void readLoop() {
        try {
            while (!closed) {
                D2Frame frame = socket.receive(true);
                if (frame == null) break;
                lastActiveNanos = System.nanoTime();
                boolean accepted = false;
                try {
                    if (frame.origin != null) {
                        if (localNonce == null || remoteNonce == null
                                || !remoteNonce.equals(frame.origin.sender())
                                || !localNonce.equals(frame.origin.receiver())
                                || frame.txn != frame.origin.sequence() || frame.txn <= lastForwarded) break;
                        lastForwarded = frame.txn;
                    }
                    int haveBytes = frame.wireSize();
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
                    if (receivedForDispatch != null && frame.type == D2Frame.TXN) {
                        synchronized (state) {
                            receivedForDispatch.add(frame);
                        }
                        frame.onClose(() -> {
                            synchronized (state) {
                                receivedForDispatch.remove(frame);
                            }
                        });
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
        D2SocketTransport.retireConnectionProof(socket, proof, this);
        socket.close();
        for (Pending waiter : waiters) waiter.cancel();
        int discarded = stop(workers) + stop(oneway);
        boolean teardown;
        synchronized (state) {
            if (discarded > 0) queuedInbound = Math.max(0, queuedInbound - discarded);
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

    private static int stop(ThreadPoolExecutor executor) {
        // Running calls own their endpoint until return. Queued calls can be discarded.
        List<Runnable> queued = new ArrayList<>();
        executor.shutdown();
        executor.getQueue().drainTo(queued);
        for (Runnable task : queued) ((Incoming) task).frame.close();
        return queued.size();
    }
}
