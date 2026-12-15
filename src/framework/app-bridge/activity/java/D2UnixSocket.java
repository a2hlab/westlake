package adapter.activity;

import java.io.IOException;
import java.util.concurrent.TimeUnit;

/** Unix connection with bounded I/O, kernel peer identity and optional SCM_RIGHTS attachment. */
final class D2UnixSocket implements AutoCloseable {
    static final class EndpointUnavailable extends IOException {
        EndpointUnavailable(String message) { super(message); }
    }

    private static final long HANDSHAKE_NANOS = TimeUnit.SECONDS.toNanos(5);
    private final int fd;
    private final Object writeLock = new Object();
    private final Object readLock = new Object();
    private boolean closed;
    private int users;

    private D2UnixSocket(int fd) {
        this.fd = fd;
    }

    static D2UnixSocket listen(String address) throws IOException {
        return new D2UnixSocket(open(address, true, 0));
    }

    static D2UnixSocket connect(String address) throws IOException {
        return connect(address, handshakeDeadline());
    }

    static D2UnixSocket connect(String address, long deadline) throws IOException {
        return connect(address, deadline, false);
    }

    static D2UnixSocket connect(String address, long deadline, boolean reportUnavailable) throws IOException {
        int timeout = remainingMillis(deadline);
        if (reportUnavailable) {
            try {
                return new D2UnixSocket(openReportingUnavailable(address, timeout));
            } catch (UnsatisfiedLinkError unavailable) {
                // Mixed Java/native releases can only use the standard path.
                // Its ConnectException does not authorize a cold start.
                timeout = remainingMillis(deadline);
            }
        }
        return new D2UnixSocket(open(address, false, timeout));
    }

    static long handshakeDeadline() {
        return System.nanoTime() + HANDSHAKE_NANOS;
    }

    static int remainingMillis(long deadline) throws IOException {
        if (Thread.currentThread().isInterrupted()) throw new IOException("D2 handshake interrupted");
        long remaining = deadline - System.nanoTime();
        if (remaining <= 0) throw new IOException("D2 handshake timed out");
        return (int) Math.max(1, TimeUnit.NANOSECONDS.toMillis(remaining));
    }

    D2UnixSocket accept() throws IOException {
        begin();
        try {
            int accepted = accept(fd);
            synchronized (this) {
                if (closed) {
                    closeDescriptor(accepted);
                    throw new IOException("D2 listener retired during accept");
                }
                try {
                    return new D2UnixSocket(accepted);
                } catch (RuntimeException | Error allocationFailed) {
                    closeDescriptor(accepted);
                    throw allocationFailed;
                }
            }
        } finally {
            end();
        }
    }

    D2ServiceRouter.Peer peer() throws IOException {
        begin();
        try {
            int[] ids = peer(fd);
            return new D2ServiceRouter.Peer(ids[0], ids[1]);
        } finally {
            end();
        }
    }

    boolean peerProcessAlive() throws IOException {
        begin();
        try {
            return peerProcessAlive(fd);
        } finally {
            end();
        }
    }

    int openPeerPidFd() throws IOException {
        begin();
        try {
            return openPeerPidFd(fd);
        } finally {
            end();
        }
    }

    void requireIdlePeer() throws IOException {
        begin();
        try {
            requireIdlePeer(fd);
        } finally {
            end();
        }
    }

    D2Frame receive() throws IOException {
        return receive(false);
    }

    D2Frame receive(boolean allowIdle) throws IOException {
        return receive(allowIdle, 0);
    }

    D2Frame receiveHandshake(long deadline) throws IOException {
        return receive(false, deadline);
    }

    private D2Frame receive(boolean allowIdle, long deadline) throws IOException {
        begin();
        try {
            synchronized (readLock) {
                return receive(fd, allowIdle, deadline == 0 ? 0 : remainingMillis(deadline));
            }
        } finally {
            end();
        }
    }

    void send(D2Frame frame) throws IOException {
        send(frame, 0);
    }

    void sendHandshake(D2Frame frame, long deadline) throws IOException {
        send(frame, deadline);
    }

    private void send(D2Frame frame, long deadline) throws IOException {
        begin();
        try {
            synchronized (writeLock) {
                send(fd, frame.bytes(), frame.descriptors(),
                        deadline == 0 ? 0 : remainingMillis(deadline));
            }
        } finally {
            end();
        }
    }

    private synchronized void begin() throws IOException {
        if (closed) throw new IOException("D2 socket closed");
        users++;
    }

    private synchronized void end() {
        if (--users == 0 && closed) {
            closeDescriptor(fd);
            notifyAll();
        }
    }

    @Override
    public synchronized void close() {
        if (closed) return;
        closed = true;
        shutdown(fd);
        if (users == 0) closeDescriptor(fd);
    }

    synchronized void requireOpen() throws IOException {
        if (closed) throw new IOException("D2 socket closed");
    }

    synchronized boolean descriptorClosed() { return closed && users == 0; }

    /** Shutdown wakes accept; retain descriptor identity until its final user leaves. */
    synchronized boolean closeListenerAndAwait() {
        close();
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(100);
        while (users != 0) {
            long left = deadline - System.nanoTime();
            if (left <= 0) return false;
            try {
                TimeUnit.NANOSECONDS.timedWait(this, left);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return false;
            }
        }
        return true;
    }

    private static native int open(String address, boolean listener, int timeoutMillis) throws IOException;
    private static native int openReportingUnavailable(String address, int timeoutMillis) throws IOException;
    private static native int accept(int listener) throws IOException;
    private static native int[] peer(int socket) throws IOException;
    private static native boolean peerProcessAlive(int socket) throws IOException;
    private static native int openPeerPidFd(int socket) throws IOException;
    static native boolean pidFdMatchesLiveProcess(int descriptor, int expectedPid);
    private static native void requireIdlePeer(int socket) throws IOException;
    private static native D2Frame receive(int socket, boolean allowIdle, int timeoutMillis) throws IOException;
    private static native void send(int socket, byte[] frame, int[] fds, int timeoutMillis) throws IOException;
    private static native void shutdown(int socket);
    static native void closeDescriptor(int descriptor);
}
