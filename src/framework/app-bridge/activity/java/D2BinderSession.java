package adapter.activity;

import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;
import android.os.StrictMode;

import java.io.IOException;
import java.lang.ref.Cleaner;
import java.lang.ref.WeakReference;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Map;

/** Object IDs are scoped to one authenticated channel and never recycled. */
final class D2BinderSession implements D2Channel.Dispatcher, D2ParcelCodec.Objects {
    private static final int MAX_OBJECTS = 1024;
    private static final Cleaner CLEANER = Cleaner.create();
    static final long ROOT = 1;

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
        final WeakReference<D2BinderSession> owner;
        final long id;
        long references;

        Lease(D2BinderSession owner, long id) {
            this.owner = new WeakReference<>(owner);
            this.id = id;
        }

        @Override
        public void run() {
            D2BinderSession session = owner.get();
            if (session != null) session.releaseProxy(this);
        }
    }

    private static final class Imported {
        final WeakReference<D2BinderProxy> proxy;
        final Lease lease;

        Imported(D2BinderProxy proxy, Lease lease) {
            this.proxy = new WeakReference<>(proxy);
            this.lease = lease;
        }
    }

    private final Map<Long, Exported> exports = new HashMap<>();
    private final Map<IBinder, Exported> ids = new IdentityHashMap<>();
    private final Map<D2Frame, Map<Long, IBinder>> frameBinders = new IdentityHashMap<>();
    private final Map<Long, Imported> imports = new HashMap<>();
    private final Runnable unbind;
    private final D2OperationPermission.Scope operationScope;
    private volatile D2Channel channel;
    private boolean closed;
    private long lastId;
    private long lastRelease;
    private long peerRelease;
    private final Object releaseSend = new Object();

    D2BinderSession(IBinder root, Runnable unbind) {
        this(root, unbind, null, null);
    }

    D2BinderSession(IBinder root, Runnable unbind, D2OperationPermission.Caller caller,
            String targetPackage) {
        this(root, unbind, caller, targetPackage, null);
    }

    D2BinderSession(IBinder root, Runnable unbind, D2OperationPermission.Caller caller,
            String targetPackage, String providerAuthority) {
        this.unbind = unbind;
        operationScope = caller == null ? null : new D2OperationPermission.Scope(caller, targetPackage, providerAuthority);
        if (root != null) {
            Exported first = new Exported(root, ROOT);
            first.references = 1;
            exports.put(ROOT, first);
            ids.put(root, first);
            lastId = ROOT;
        }
    }

    @Override
    public synchronized void attached(D2Channel connection) throws IOException {
        if (closed || (channel != null && channel != connection)) {
            throw new IOException("D2 binder session unavailable");
        }
        channel = connection;
    }

    @Override
    public synchronized long export(IBinder binder) throws IOException {
        if (closed) throw new IOException("D2 binder session closed");
        Exported value = ids.get(binder);
        if (value == null) {
            if (exports.size() >= MAX_OBJECTS || lastId == Long.MAX_VALUE) {
                throw new IOException("D2 Binder export table full");
            }
            value = new Exported(binder, ++lastId);
            exports.put(value.id, value);
            ids.put(binder, value);
        }
        if (value.references == Long.MAX_VALUE) throw new IOException("D2 Binder reference limit");
        value.references++;
        return value.id;
    }

    @Override
    public synchronized void rollback(long id) {
        Exported value = exports.get(id);
        if (value != null && value.references > 0) dropReferences(value, 1);
    }

    private void dropReferences(Exported value, long count) {
        value.references -= count;
        if (value.references == 0) {
            exports.remove(value.id);
            ids.remove(value.binder);
        }
    }

    @Override
    public long returned(IBinder binder) {
        return binder instanceof D2BinderProxy && ((D2BinderProxy) binder).session == this
                ? ((D2BinderProxy) binder).id : 0;
    }

    @Override
    public synchronized IBinder local(long id) throws IOException {
        Exported value = exports.get(id);
        if (value == null) throw new IOException("D2 Binder object not exported");
        return value.binder;
    }

    @Override
    public synchronized IBinder proxy(long id) throws IOException {
        if (closed) throw new IOException("D2 binder session closed");
        Imported value = imports.get(id);
        D2BinderProxy binder = value == null ? null : value.proxy.get();
        if (binder == null) {
            if (imports.size() >= MAX_OBJECTS && value == null) {
                throw new IOException("D2 Binder proxy table full");
            }
            Lease lease = new Lease(this, id);
            binder = new D2BinderProxy(this, id);
            value = new Imported(binder, lease);
            imports.put(id, value);
            CLEANER.register(binder, lease);
        }
        if (value.lease.references == Long.MAX_VALUE) throw new IOException("D2 Binder reference limit");
        value.lease.references++;
        return binder;
    }

    private void releaseProxy(Lease lease) {
        D2Channel connection;
        long references;
        synchronized (this) {
            Imported current = imports.get(lease.id);
            if (current != null && current.lease == lease) imports.remove(lease.id);
            connection = channel;
            references = lease.references;
        }
        if (connection != null && connection.isAlive()) {
            synchronized (releaseSend) {
                byte[] released = ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN)
                        .putLong(++lastRelease).putLong(lease.id).putLong(references).array();
                try {
                    connection.release(released);
                } catch (IOException e) {
                    connection.close();
                }
            }
        }
    }

    @Override
    public synchronized void receiving(D2Frame frame) throws IOException {
        if (closed) throw new IOException("D2 binder session closed");
        // The reader admits frames in wire order. Pin only the objects this
        // frame names, so a later RELEASE can free their export slots at once.
        Map<Long, IBinder> pinned = D2ParcelCodec.pinLocalBinders(frame, this);
        frameBinders.put(frame, pinned);
        frame.onClose(() -> finishedFrame(frame));
    }

    private synchronized void finishedFrame(D2Frame frame) {
        frameBinders.remove(frame);
    }

    private synchronized IBinder pinnedLocal(D2Frame frame, long id) throws IOException {
        Map<Long, IBinder> pinned = frameBinders.get(frame);
        IBinder binder = pinned == null ? null : pinned.get(id);
        if (binder == null) throw new IOException("D2 Binder object not pinned for frame");
        return binder;
    }

    @Override
    public synchronized void release(byte[] bytes) throws IOException {
        if (bytes.length != 24) return;
        ByteBuffer release = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        long sequence = release.getLong();
        long id = release.getLong();
        long count = release.getLong();
        if (sequence <= peerRelease) return;
        Exported value = exports.get(id);
        if (count <= 0 || value == null || count > value.references) return;
        peerRelease = sequence;
        dropReferences(value, count);
    }

    boolean isAlive() {
        D2Channel connection = channel;
        return connection != null && connection.isAlive();
    }

    void link(Runnable callback) throws IOException {
        D2Channel connection = channel;
        if (connection == null) throw new IOException("D2 binder session not active");
        connection.linkToDeath(callback);
    }

    boolean unlink(Runnable callback) {
        D2Channel connection = channel;
        return connection != null && connection.unlinkToDeath(callback);
    }

    boolean call(long id, int code, Parcel data, Parcel reply, int flags) throws IOException {
        D2Channel connection = channel;
        if (connection == null) throw new IOException("D2 binder session not active");
        boolean oneway = (flags & IBinder.FLAG_ONEWAY) != 0;
        connection.beginCall();
        try (D2ParcelCodec.Encoded packet = D2ParcelCodec.encode(data, this, id, code);
             D2Frame result = connection.transact(packet.data, oneway, packet::sent, packet.files)) {
            if (oneway) return true;
            Parcel decoded = reply == null ? Parcel.obtain() : reply;
            try {
                D2ParcelCodec.Call status = D2ParcelCodec.decode(result, decoded, this, value -> pinnedLocal(result, value));
                if (status.id != 0 || (status.code != 0 && status.code != 1)) {
                    throw new IOException("Bad D2 Binder reply");
                }
                return status.code != 0;
            } catch (IOException | RuntimeException | Error invalid) {
                if (reply != null) reply.setDataSize(0);
                connection.close();
                throw invalid;
            } finally {
                if (reply == null) decoded.recycle();
            }
        } finally {
            connection.endCall();
        }
    }

    @Override
    public void transact(D2Channel connection, D2ServiceRouter.Peer peer, D2Frame request)
            throws IOException {
        attached(connection);
        Parcel data = Parcel.obtain();
        boolean oneway = (request.flags & D2Frame.ONEWAY) != 0;
        Parcel reply = oneway ? null : Parcel.obtain();
        try {
            D2ParcelCodec.Call call = D2ParcelCodec.decode(request, data, this, value -> pinnedLocal(request, value));
            IBinder binder = pinnedLocal(request, call.id);
            boolean handled;
            StrictMode.ThreadPolicy originalPolicy = StrictMode.getThreadPolicy();
            int originalNativePolicy = Binder.getThreadStrictModePolicy();
            long originalWorkSource = Binder.clearCallingWorkSource();
            long original = Binder.clearCallingIdentity();
            // A nested oneway must also mask any enclosing synchronous authority.
            D2OperationPermission.Scope previous = D2OperationPermission.install(
                    oneway ? null : operationScope);
            try {
                // AOSP IPCThreadState identity token: UID (32 bits), PID (30), explicit bit.
                Binder.restoreCallingIdentity(((long) peer.uid << 32) | (1L << 30) | peer.pid);
                handled = binder.transact(call.code, data, reply, oneway ? IBinder.FLAG_ONEWAY : 0);
            } catch (RuntimeException e) {
                if (reply == null) return;
                reply.setDataSize(0);
                reply.setDataPosition(0);
                reply.writeException(e);
                handled = true;
            } catch (RemoteException e) {
                throw new IOException("D2 bound Binder failed", e);
            } finally {
                D2OperationPermission.install(previous);
                Binder.restoreCallingIdentity(original);
                Binder.restoreCallingWorkSource(originalWorkSource);
                // StrictMode sets both Java and native masks. Restore any native
                // mask that was distinct on entry as well.
                StrictMode.setThreadPolicy(originalPolicy);
                Binder.setThreadStrictModePolicy(originalNativePolicy);
            }
            if (!oneway) {
                sendReply(connection, request, reply, handled);
            }
        } finally {
            data.recycle();
            if (reply != null) reply.recycle();
        }
    }

    private void sendReply(D2Channel connection, D2Frame request, Parcel reply, boolean handled)
            throws IOException {
        D2ParcelCodec.Encoded encoded;
        try {
            encoded = D2ParcelCodec.encode(reply, this, 0, handled ? 1 : 0);
        } catch (IOException | RuntimeException invalid) {
            reply.setDataSize(0);
            reply.setDataPosition(0);
            reply.writeException(new IllegalArgumentException("Unsupported D2 Binder reply"));
            encoded = D2ParcelCodec.encode(reply, this, 0, 1);
        }
        try (D2ParcelCodec.Encoded packet = encoded) {
            connection.reply(request, packet.data, packet.files);
            packet.sent();
        }
    }

    @Override
    public void close() {
        synchronized (this) {
            if (closed) return;
            closed = true;
            exports.clear();
            ids.clear();
            imports.clear();
            frameBinders.clear();
        }
        if (unbind != null) unbind.run();
    }
}
