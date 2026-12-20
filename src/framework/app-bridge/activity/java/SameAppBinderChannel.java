/*
 * SameAppBinderChannel.java
 *
 * Full-duplex Android Binder transport over a peer-authenticated D2UnixSocket
 * between two processes belonging to the SAME Android APK / UID (e.g. main
 * process and ":push").
 *
 * Reuses the existing wire primitives (D2UnixSocket, D2Frame, D2ParcelCodec)
 * without modifying any GMS D2 policy/routing classes and without gating on
 * GmsD2Feature.enabled().
 *
 * Supported Binder semantics:
 *   - Synchronous transactions with bounded timeout and nested re-entrant
 *     callbacks on the waiting thread (prevents A -> B -> A deadlocks).
 *   - Asynchronous FLAG_ONEWAY transactions on a serialized FIFO worker.
 *   - Bidirectional IBinder export/import via SameAppBinderProxy (with
 *     getInterfaceDescriptor, pingBinder, isBinderAlive, linkToDeath,
 *     unlinkToDeath, and Cleaner-backed reference release).
 *   - ParcelFileDescriptor transport via SCM_RIGHTS.
 *   - Kernel SO_PEERCRED calling UID/PID restoration during onTransact.
 */
package adapter.activity;

import android.os.Binder;
import android.os.DeadObjectException;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;
import android.os.StrictMode;

import adapter.core.AdapterLog;

import java.io.EOFException;
import java.io.IOException;
import java.lang.ref.Cleaner;
import java.lang.ref.WeakReference;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

final class SameAppBinderChannel implements D2ParcelCodec.Objects, AutoCloseable {
    private static final String TAG = "OH_SameAppBinder";

    static final long ROOT = 1L;
    private static final int MAX_OBJECTS = 4096;
    private static final int MAX_PENDING = 128;
    private static final int MAX_NESTED = 32;
    private static final long TXN_TIMEOUT_NANOS = TimeUnit.SECONDS.toNanos(30);
    private static final Cleaner CLEANER = Cleaner.create();

    static final class SameAppBinderProxy extends Binder {
        final SameAppBinderChannel channel;
        final long id;
        private final Map<DeathRecipient, Runnable> deaths = new IdentityHashMap<>();

        SameAppBinderProxy(SameAppBinderChannel channel, long id) {
            this.channel = channel;
            this.id = id;
        }

        @Override
        public String getInterfaceDescriptor() {
            if (!isBinderAlive()) return null;
            Parcel request = Parcel.obtain();
            Parcel response = Parcel.obtain();
            try {
                return channel.call(id, INTERFACE_TRANSACTION, request, response, 0)
                        ? response.readString() : null;
            } catch (IOException ignored) {
                return null;
            } finally {
                response.recycle();
                request.recycle();
            }
        }

        @Override
        public boolean pingBinder() {
            return isBinderAlive();
        }

        @Override
        public boolean isBinderAlive() {
            return channel.isAlive();
        }

        @Override
        protected boolean onTransact(int code, Parcel data, Parcel reply, int flags)
                throws RemoteException {
            try {
                return channel.call(id, code, data, reply, flags);
            } catch (IOException e) {
                DeadObjectException dead = new DeadObjectException(e.getMessage());
                dead.initCause(e);
                throw dead;
            } finally {
                java.lang.ref.Reference.reachabilityFence(this);
            }
        }

        @Override
        public synchronized void linkToDeath(DeathRecipient recipient, int flags) {
            Objects.requireNonNull(recipient);
            if (deaths.containsKey(recipient)) return;
            Runnable notify = () -> {
                synchronized (this) {
                    deaths.remove(recipient);
                }
                recipient.binderDied(this);
            };
            try {
                channel.linkToDeath(notify);
                deaths.put(recipient, notify);
            } catch (IOException gone) {
                SameAppBinderProxy.<RuntimeException>throwUnchecked(new DeadObjectException());
            }
        }

        @SuppressWarnings("unchecked")
        private static <T extends Throwable> void throwUnchecked(Throwable error) throws T {
            throw (T) error;
        }

        @Override
        public synchronized boolean unlinkToDeath(DeathRecipient recipient, int flags) {
            Runnable callback = deaths.remove(recipient);
            return callback != null && channel.unlinkToDeath(callback);
        }
    }

    private static final class Exported {
        final IBinder binder;
        final long id;
        long references;

        Exported(IBinder binder, long id) {
            this.binder = binder;
            this.id = id;
        }
    }

    private static final class Lease implements Runnable {
        final WeakReference<SameAppBinderChannel> owner;
        final long id;
        long references;

        Lease(SameAppBinderChannel owner, long id) {
            this.owner = new WeakReference<>(owner);
            this.id = id;
        }

        @Override
        public void run() {
            SameAppBinderChannel ch = owner.get();
            if (ch != null) ch.releaseProxy(this);
        }
    }

    private static final class Imported {
        final WeakReference<SameAppBinderProxy> proxy;
        final Lease lease;

        Imported(SameAppBinderProxy proxy, Lease lease) {
            this.proxy = new WeakReference<>(proxy);
            this.lease = lease;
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
                if (left <= 0) throw new IOException("SameAppBinder transaction timed out");
                try {
                    TimeUnit.NANOSECONDS.timedWait(this, left);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IOException("SameAppBinder transaction interrupted", e);
                }
            }
            if (cancelled) throw new EOFException("SameAppBinder peer disconnected");
            return ready.removeFirst();
        }

        synchronized void cancel() {
            cancelled = true;
            while (!ready.isEmpty()) ready.removeFirst().close();
            notifyAll();
        }
    }

    private record Dispatch(int txn, long deadline) {}

    private final D2UnixSocket socket;
    final D2ServiceRouter.Peer peer;
    private final Runnable onClosed;

    private final Object objLock = new Object();
    private final Map<Long, Exported> exports = new HashMap<>();
    private final Map<IBinder, Exported> ids = new IdentityHashMap<>();
    private final Map<D2Frame, Map<Long, IBinder>> frameBinders = new IdentityHashMap<>();
    private final Map<Long, Imported> imports = new HashMap<>();
    private long lastObjectId;
    private long lastReleaseSeq;
    private long peerReleaseSeq;
    private final Object releaseSendLock = new Object();

    private final Object stateLock = new Object();
    private final Map<Integer, Pending> pending = new HashMap<>();
    private final Set<Runnable> deathRecipients = new LinkedHashSet<>();
    private final ThreadLocal<Dispatch> activeDispatch = new ThreadLocal<>();
    private int lastTxnId;
    private volatile boolean closed;
    private final CountDownLatch terminated = new CountDownLatch(1);

    private final ThreadPoolExecutor workers = createExecutor("WL-SubProc-Dispatch", 8, 256);
    private final ThreadPoolExecutor onewayExecutor = createExecutor("WL-SubProc-Oneway", 1, 256);

    SameAppBinderChannel(D2UnixSocket socket, D2ServiceRouter.Peer peer, IBinder root) {
        this(socket, peer, root, null);
    }

    SameAppBinderChannel(D2UnixSocket socket, D2ServiceRouter.Peer peer, IBinder root,
            Runnable onClosed) {
        this.socket = Objects.requireNonNull(socket);
        this.peer = Objects.requireNonNull(peer);
        this.onClosed = onClosed;
        if (root != null) {
            Exported first = new Exported(root, ROOT);
            first.references = 1;
            exports.put(ROOT, first);
            ids.put(root, first);
            lastObjectId = ROOT;
        }
        Thread reader = new Thread(this::readLoop, "WL-SubProc-Reader-" + peer.pid);
        reader.setDaemon(true);
        reader.start();
    }

    private static ThreadPoolExecutor createExecutor(String name, int threads, int capacity) {
        ThreadPoolExecutor pool = new ThreadPoolExecutor(
                threads, threads, 30, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(capacity),
                r -> {
                    Thread t = new Thread(r, name);
                    t.setDaemon(true);
                    return t;
                });
        pool.allowCoreThreadTimeOut(true);
        return pool;
    }

    boolean isAlive() {
        return !closed;
    }

    IBinder rootProxy() throws IOException {
        return proxy(ROOT);
    }

    void awaitClosed() throws InterruptedException {
        terminated.await();
    }

    void linkToDeath(Runnable callback) throws IOException {
        Objects.requireNonNull(callback);
        synchronized (stateLock) {
            if (closed) throw new EOFException("SameAppBinder peer disconnected");
            deathRecipients.add(callback);
        }
    }

    boolean unlinkToDeath(Runnable callback) {
        synchronized (stateLock) {
            return deathRecipients.remove(callback);
        }
    }

    // ------------------------------------------------------------------
    // D2ParcelCodec.Objects
    // ------------------------------------------------------------------

    @Override
    public long export(IBinder binder) throws IOException {
        synchronized (objLock) {
            if (closed) throw new IOException("SameAppBinder channel closed");
            Exported value = ids.get(binder);
            if (value == null) {
                if (exports.size() >= MAX_OBJECTS || lastObjectId == Long.MAX_VALUE) {
                    throw new IOException("SameAppBinder export table full");
                }
                value = new Exported(binder, ++lastObjectId);
                exports.put(value.id, value);
                ids.put(binder, value);
            }
            if (value.references == Long.MAX_VALUE) {
                throw new IOException("SameAppBinder reference limit");
            }
            value.references++;
            return value.id;
        }
    }

    @Override
    public void rollback(long id) {
        synchronized (objLock) {
            Exported value = exports.get(id);
            if (value != null && value.references > 0) dropReferencesLocked(value, 1);
        }
    }

    private void dropReferencesLocked(Exported value, long count) {
        value.references -= count;
        if (value.references == 0) {
            exports.remove(value.id);
            ids.remove(value.binder);
        }
    }

    @Override
    public long returned(IBinder binder) {
        return (binder instanceof SameAppBinderProxy p && p.channel == this) ? p.id : 0;
    }

    @Override
    public IBinder local(long id) throws IOException {
        synchronized (objLock) {
            Exported value = exports.get(id);
            if (value == null) throw new IOException("SameAppBinder object not exported: " + id);
            return value.binder;
        }
    }

    @Override
    public IBinder proxy(long id) throws IOException {
        synchronized (objLock) {
            if (closed) throw new IOException("SameAppBinder channel closed");
            Imported value = imports.get(id);
            SameAppBinderProxy binder = value == null ? null : value.proxy.get();
            if (binder == null) {
                if (imports.size() >= MAX_OBJECTS && value == null) {
                    throw new IOException("SameAppBinder proxy table full");
                }
                Lease lease = new Lease(this, id);
                binder = new SameAppBinderProxy(this, id);
                value = new Imported(binder, lease);
                imports.put(id, value);
                CLEANER.register(binder, lease);
            }
            if (value.lease.references == Long.MAX_VALUE) {
                throw new IOException("SameAppBinder proxy reference limit");
            }
            value.lease.references++;
            return binder;
        }
    }

    private void releaseProxy(Lease lease) {
        long references;
        synchronized (objLock) {
            Imported current = imports.get(lease.id);
            if (current != null && current.lease == lease) {
                imports.remove(lease.id);
            }
            references = lease.references;
        }
        if (closed) return;
        synchronized (releaseSendLock) {
            byte[] payload = ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN)
                    .putLong(++lastReleaseSeq).putLong(lease.id).putLong(references).array();
            try {
                socket.send(new D2Frame(D2Frame.RELEASE, 0, 0, 0, payload));
            } catch (IOException ignored) {
                // Peer gone; channel close will tear down cleanly.
            }
        }
    }

    private void handleRelease(byte[] bytes) {
        if (bytes.length != 24) return;
        ByteBuffer buf = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        long seq = buf.getLong();
        long id = buf.getLong();
        long count = buf.getLong();
        synchronized (objLock) {
            if (seq <= peerReleaseSeq) return;
            Exported value = exports.get(id);
            if (count <= 0 || value == null || count > value.references) return;
            peerReleaseSeq = seq;
            dropReferencesLocked(value, count);
        }
    }

    private void pinFrameBinders(D2Frame frame) throws IOException {
        synchronized (objLock) {
            if (closed) throw new IOException("SameAppBinder channel closed");
            Map<Long, IBinder> pinned = D2ParcelCodec.pinLocalBinders(frame, this);
            frameBinders.put(frame, pinned);
            frame.onClose(() -> {
                synchronized (objLock) {
                    frameBinders.remove(frame);
                }
            });
        }
    }

    private IBinder pinnedLocal(D2Frame frame, long id) throws IOException {
        synchronized (objLock) {
            Map<Long, IBinder> pinned = frameBinders.get(frame);
            IBinder binder = pinned == null ? null : pinned.get(id);
            if (binder == null) throw new IOException("SameAppBinder object not pinned: " + id);
            return binder;
        }
    }

    // ------------------------------------------------------------------
    // Outbound calls
    // ------------------------------------------------------------------

    boolean call(long id, int code, Parcel data, Parcel reply, int flags) throws IOException {
        boolean oneway = (flags & IBinder.FLAG_ONEWAY) != 0;
        try (D2ParcelCodec.Encoded packet = D2ParcelCodec.encode(data, this, id, code);
             D2Frame result = transact(packet.data, oneway, packet::sent, packet.files)) {
            if (oneway) return true;
            Parcel decoded = reply == null ? Parcel.obtain() : reply;
            try {
                D2ParcelCodec.Call status = D2ParcelCodec.decode(
                        result, decoded, this, value -> pinnedLocal(result, value));
                if (status.id != 0 || (status.code != 0 && status.code != 1)) {
                    throw new IOException("Bad SameAppBinder reply status");
                }
                return status.code != 0;
            } catch (IOException | RuntimeException | Error invalid) {
                if (reply != null) reply.setDataSize(0);
                throw invalid;
            } finally {
                if (reply == null) decoded.recycle();
            }
        }
    }

    private D2Frame transact(byte[] payload, boolean oneway, Runnable onSent, int[] fds)
            throws IOException {
        Pending waiter = oneway ? null : new Pending();
        int txn;
        synchronized (stateLock) {
            if (closed) throw new EOFException("SameAppBinder peer disconnected");
            if (pending.size() >= MAX_PENDING || lastTxnId == Integer.MAX_VALUE) {
                throw new IOException("SameAppBinder pending transaction limit");
            }
            txn = ++lastTxnId;
            if (waiter != null) pending.put(txn, waiter);
        }
        Dispatch incoming = activeDispatch.get();
        int parentTxn = (oneway || incoming == null) ? 0 : incoming.txn();
        long deadline = incoming == null ? System.nanoTime() + TXN_TIMEOUT_NANOS : incoming.deadline();
        int frameFlags = (oneway ? D2Frame.ONEWAY : 0) | (fds.length != 0 ? D2Frame.HAS_FDS : 0);
        try {
            socket.send(new D2Frame(D2Frame.TXN, txn, parentTxn, frameFlags, payload, fds));
            if (onSent != null) onSent.run();
            if (oneway) return null;
            for (;;) {
                D2Frame frame = waiter.await(deadline);
                if (frame.type == D2Frame.REPLY) {
                    return frame;
                }
                // Re-entrant nested inbound call targeting our waiting transaction.
                deliver(frame, deadline);
            }
        } catch (IOException | RuntimeException failure) {
            if (failure instanceof EOFException) {
                close();
            }
            throw failure;
        } finally {
            if (waiter != null) {
                synchronized (stateLock) {
                    pending.remove(txn);
                }
                waiter.cancel();
            }
        }
    }

    // ------------------------------------------------------------------
    // Inbound reader & dispatch
    // ------------------------------------------------------------------

    private void readLoop() {
        try {
            while (!closed) {
                D2Frame frame = socket.receive();
                if (frame == null) break;
                boolean handedOff = false;
                try {
                    switch (frame.type) {
                        case D2Frame.PING:
                            break;
                        case D2Frame.RELEASE:
                            handleRelease(frame.payload);
                            break;
                        case D2Frame.REPLY: {
                            pinFrameBinders(frame);
                            Pending waiter;
                            synchronized (stateLock) {
                                waiter = pending.get(frame.txn);
                            }
                            if (waiter != null && waiter.offer(frame)) {
                                handedOff = true;
                            }
                            break;
                        }
                        case D2Frame.TXN: {
                            pinFrameBinders(frame);
                            if (frame.parent != 0 && (frame.flags & D2Frame.ONEWAY) == 0) {
                                Pending waiter;
                                synchronized (stateLock) {
                                    waiter = pending.get(frame.parent);
                                }
                                if (waiter != null && waiter.offer(frame)) {
                                    handedOff = true;
                                    break;
                                }
                            }
                            ThreadPoolExecutor pool = (frame.flags & D2Frame.ONEWAY) != 0
                                    ? onewayExecutor : workers;
                            try {
                                pool.execute(() -> {
                                    try {
                                        deliver(frame, System.nanoTime() + TXN_TIMEOUT_NANOS);
                                    } catch (Throwable t) {
                                        AdapterLog.w(TAG, "inbound dispatch failed: " + t);
                                    }
                                });
                                handedOff = true;
                            } catch (RejectedExecutionException rejected) {
                                AdapterLog.w(TAG, "inbound dispatch queue full; closing channel");
                                close();
                            }
                            break;
                        }
                        default:
                            AdapterLog.w(TAG, "unexpected frame type=" + frame.type);
                            break;
                    }
                } finally {
                    if (!handedOff) frame.close();
                }
            }
        } catch (IOException e) {
            if (!closed) {
                AdapterLog.d(TAG, "channel closed/EOF for peer pid=" + peer.pid + ": " + e.getMessage());
            }
        } catch (Throwable t) {
            if (!closed) {
                AdapterLog.w(TAG, "reader loop error for peer pid=" + peer.pid + ": " + t);
            }
        } finally {
            close();
            terminated.countDown();
        }
    }

    private void deliver(D2Frame request, long deadline) throws IOException {
        boolean oneway = (request.flags & D2Frame.ONEWAY) != 0;
        Dispatch prevDispatch = activeDispatch.get();
        if (!oneway) {
            activeDispatch.set(new Dispatch(request.txn, deadline));
        }
        Parcel data = Parcel.obtain();
        Parcel reply = oneway ? null : Parcel.obtain();
        try (D2Frame owned = request) {
            D2ParcelCodec.Call call = D2ParcelCodec.decode(
                    owned, data, this, value -> pinnedLocal(owned, value));
            IBinder target = pinnedLocal(owned, call.id);

            boolean handled;
            StrictMode.ThreadPolicy origPolicy = StrictMode.getThreadPolicy();
            int origNativePolicy = Binder.getThreadStrictModePolicy();
            long origWorkSource = Binder.clearCallingWorkSource();
            long origIdentity = Binder.clearCallingIdentity();
            try {
                // Expose exact kernel-authenticated peer UID & PID to the target service.
                Binder.restoreCallingIdentity(
                        ((long) peer.uid << 32) | (1L << 30) | (peer.pid & 0x3fffffffL));
                handled = target.transact(
                        call.code, data, reply, oneway ? IBinder.FLAG_ONEWAY : 0);
            } catch (RuntimeException e) {
                if (reply == null) return;
                reply.setDataSize(0);
                reply.setDataPosition(0);
                reply.writeException(e);
                handled = true;
            } catch (RemoteException e) {
                if (reply == null) return;
                reply.setDataSize(0);
                reply.setDataPosition(0);
                reply.writeException(new IllegalStateException("RemoteException in local transact", e));
                handled = true;
            } finally {
                try {
                    Binder.restoreCallingIdentity(origIdentity);
                } finally {
                    try {
                        Binder.restoreCallingWorkSource(origWorkSource);
                    } finally {
                        try {
                            StrictMode.setThreadPolicy(origPolicy);
                        } finally {
                            Binder.setThreadStrictModePolicy(origNativePolicy);
                        }
                    }
                }
            }
            if (!oneway) {
                sendReply(owned, reply, handled);
            }
        } finally {
            if (!oneway) {
                if (prevDispatch == null) activeDispatch.remove();
                else activeDispatch.set(prevDispatch);
            }
            data.recycle();
            if (reply != null) reply.recycle();
        }
    }

    private void sendReply(D2Frame request, Parcel reply, boolean handled) throws IOException {
        D2ParcelCodec.Encoded encoded;
        try {
            encoded = D2ParcelCodec.encode(reply, this, 0, handled ? 1 : 0);
        } catch (IOException | RuntimeException encodeErr) {
            reply.setDataSize(0);
            reply.setDataPosition(0);
            reply.writeException(new IllegalArgumentException("Unencodable SameAppBinder reply"));
            encoded = D2ParcelCodec.encode(reply, this, 0, 1);
        }
        try (D2ParcelCodec.Encoded packet = encoded) {
            int flags = packet.files.length == 0 ? 0 : D2Frame.HAS_FDS;
            socket.send(new D2Frame(D2Frame.REPLY, request.txn, 0, flags, packet.data, packet.files));
            packet.sent();
        }
    }

    @Override
    public void close() {
        List<Pending> toCancel;
        List<Runnable> toNotify;
        synchronized (stateLock) {
            if (closed) return;
            closed = true;
            toCancel = new ArrayList<>(pending.values());
            pending.clear();
            toNotify = new ArrayList<>(deathRecipients);
            deathRecipients.clear();
        }
        socket.close();
        for (Pending p : toCancel) p.cancel();
        synchronized (objLock) {
            exports.clear();
            ids.clear();
            imports.clear();
            frameBinders.clear();
        }
        workers.shutdownNow();
        onewayExecutor.shutdownNow();
        for (Runnable r : toNotify) {
            try {
                r.run();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "death recipient threw: " + t);
            }
        }
        if (onClosed != null) {
            try {
                onClosed.run();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "onClosed callback threw: " + t);
            }
        }
    }
}
