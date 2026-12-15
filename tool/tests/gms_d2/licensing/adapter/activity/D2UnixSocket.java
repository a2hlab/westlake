package adapter.activity;

import android.os.Process;
import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

final class D2UnixSocket implements AutoCloseable {
    static final class EndpointUnavailable extends IOException {
        EndpointUnavailable(String message) { super(message); }
    }

    private static final byte[] EOF = new byte[0];
    private static final Map<String, D2UnixSocket> LISTENERS = new ConcurrentHashMap<>();
    static final AtomicInteger listens = new AtomicInteger(), connects = new AtomicInteger();
    static Runnable onListen = () -> {};
    static int retiredPeerPid;
    private final LinkedBlockingQueue<D2UnixSocket> connections = new LinkedBlockingQueue<>();
    private final LinkedBlockingQueue<byte[]> frames = new LinkedBlockingQueue<>();
    private final D2ServiceRouter.Peer identity = new D2ServiceRouter.Peer(Process.myUid(), Process.myPid());
    private D2UnixSocket other;
    private String address;
    private volatile boolean closed;
    private volatile boolean accepting;

    static D2UnixSocket listen(String address) throws IOException {
        var listener = new D2UnixSocket();
        listener.address = address;
        if (LISTENERS.putIfAbsent(address, listener) != null) throw new IOException("already listening");
        listens.incrementAndGet();
        onListen.run();
        return listener;
    }

    static boolean accepting(String address) {
        var listener = LISTENERS.get(address);
        return listener != null && listener.accepting;
    }

    static D2UnixSocket connect(String address, long deadline) throws IOException {
        remainingMillis(deadline);
        connects.incrementAndGet();
        var listener = LISTENERS.get(address);
        if (listener == null) throw new IOException("fixture destination absent");
        var client = new D2UnixSocket();
        var server = new D2UnixSocket();
        client.other = server;
        server.other = client;
        client.remoteIdentity = listener.identity;
        server.remoteIdentity = client.identity;
        listener.connections.add(server);
        return client;
    }

    static D2UnixSocket connect(String address, long deadline, boolean reportUnavailable) throws IOException {
        return connect(address, deadline);
    }

    private D2ServiceRouter.Peer remoteIdentity;
    D2ServiceRouter.Peer peer() throws IOException { return remoteIdentity; }

    D2UnixSocket accept() throws IOException {
        accepting = true;
        try {
            return connections.take();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }

    static long handshakeDeadline() { return System.nanoTime() + TimeUnit.SECONDS.toNanos(5); }
    static int remainingMillis(long deadline) throws IOException {
        long left = deadline - System.nanoTime();
        if (left <= 0) throw new IOException("fixture deadline");
        return (int) Math.max(1, TimeUnit.NANOSECONDS.toMillis(left));
    }

    boolean peerProcessAlive() {
        return remoteIdentity != null
                && remoteIdentity.pid != retiredPeerPid
                && adapter.packagemanager.PackageManagerAdapter.PROCESSES.containsKey(remoteIdentity.pid);
    }

    int openPeerPidFd() { throw new AssertionError("No relay in the licensing fixture"); }
    static boolean pidFdMatchesLiveProcess(int fd, int expected) { return false; }

    void requireIdlePeer() throws IOException {
        if (closed || other.closed || frames.peek() != null) throw new IOException("fixture peer is not idle");
    }

    void sendHandshake(D2Frame frame, long deadline) throws IOException {
        remainingMillis(deadline);
        send(frame);
    }

    void send(D2Frame frame) throws IOException {
        if (closed || other.closed) throw new IOException("fixture peer closed");
        if (frame.descriptors().length != 0) throw new AssertionError("unexpected FD");
        other.frames.add(frame.bytes());
    }

    D2Frame receiveHandshake(long deadline) throws IOException {
        try {
            byte[] data = frames.poll(remainingMillis(deadline), TimeUnit.MILLISECONDS);
            if (data == null || data == EOF) throw new IOException("fixture handshake closed or timed out");
            return D2Frame.received(data, new int[0]);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }

    D2Frame receive(boolean idle) throws IOException {
        try {
            byte[] data = frames.take();
            return data == EOF ? null : D2Frame.received(data, new int[0]);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }

    synchronized void requireOpen() throws IOException {
        if (closed) throw new IOException("D2 socket closed");
    }

    synchronized boolean descriptorClosed() { return closed; }

    synchronized boolean closeListenerAndAwait() {
        close();
        return true;
    }

    public void close() {
        if (closed) return;
        closed = true;
        if (address != null) LISTENERS.remove(address, this);
        frames.add(EOF);
        if (other != null) other.frames.add(EOF);
    }

    static void closeDescriptor(int descriptor) { throw new AssertionError("unexpected FD"); }
}
