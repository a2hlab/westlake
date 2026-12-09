package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executor;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Consumer;
import java.util.function.Function;

/** Authenticated service handshake shared by the Android route and the two-app host fixture. */
final class D2SocketTransport implements D2ServiceRouter.Transport<D2Channel> {
    interface Services {
        Caller authenticate(D2UnixSocket socket, Peer peer, String packageName) throws IOException;
        Target endpoint(Kind kind, String component) throws IOException;
        D2Channel.Dispatcher bind(Kind kind, Target target, Caller installed, Peer caller,
                String action, long deadline, Consumer<Runnable> cleanup) throws IOException;
    }

    interface EarlyServices extends Services {
        Publication beginServiceBind(Target target, Caller caller, String action,
                long deadline, Consumer<Runnable> cleanup, D2UnixSocket socket) throws IOException;
        void validatePublication() throws IOException;
    }

    @FunctionalInterface
    interface Publication {
        D2Channel.Dispatcher await(long deadline) throws IOException;
    }

    interface Caller {
        App app();
        default D2OperationPermission.Caller operationCaller() { return null; }
        default D2ServiceRouter.PermissionCheck permissions(Target target) { return null; }
        default void validate() throws IOException {}
        default void validateBindPermission(Target target) throws IOException {}
    }

    @FunctionalInterface
    interface OwnerCheck {
        Verification verify(D2UnixSocket socket, Peer peer, Target target) throws IOException;
    }

    @FunctionalInterface
    interface Verification {
        void validate() throws IOException;
    }

    static final class NullBinding extends IOException {}

    private static final byte[] EMPTY = new byte[0];
    private static final byte[] NULL_BINDING = {1};
    private static final byte[] BIND_ACCEPTED = {2};
    private static final long PUBLICATION_NANOS = TimeUnit.SECONDS.toNanos(30);
    private final Function<Target, String> address;
    private final Kind kind;
    private final String action;
    private final D2Channel.Dispatcher dispatch;
    private final OwnerCheck ownerCheck;

    D2SocketTransport(Function<Target, String> address, Kind kind, String action,
            D2Channel.Dispatcher dispatch, OwnerCheck ownerCheck) {
        this.address = address;
        this.kind = kind;
        this.action = action == null ? "" : action;
        this.dispatch = dispatch;
        this.ownerCheck = ownerCheck;
    }

    private static final class Authority {
        // Binder calls into the platform may ignore thread interruption. Bound
        // the number that can still be running after the handshake times out.
        static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(4, 4, 0, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(8), action -> {
                    Thread thread = new Thread(action, "D2 handshake authority");
                    thread.setDaemon(true);
                    return thread;
                });
    }

    /** A failed handshake hands cleanup off without retaining its socket or admission slot. */
    private static final class Cleanup implements AutoCloseable {
        private static final int CAPACITY = 32;
        private static final Semaphore SLOTS = new Semaphore(CAPACITY);
        private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
                4, 4, 0, TimeUnit.SECONDS, new ArrayBlockingQueue<>(CAPACITY), action -> {
                    Thread thread = new Thread(action, "D2 abandoned binding cleanup");
                    thread.setDaemon(true);
                    return thread;
                });

        private Runnable action;

        Cleanup() throws IOException {
            if (!SLOTS.tryAcquire()) throw new IOException("D2 binding cleanup is busy");
        }

        void set(Runnable action) {
            this.action = action;
        }

        private void release() {
            SLOTS.release();
        }

        @Override
        public void close() {
            if (action == null) {
                release();
                return;
            }
            WORKERS.execute(() -> {
                try {
                    action.run();
                } finally {
                    release();
                }
            });
        }
    }

    private record Admission(D2Channel.Dispatcher dispatcher, boolean nullBinding,
            Publication publication, Caller identity, EarlyServices services, Cleanup cleanup) implements AutoCloseable {
        @Override
        public void close() {
            cleanup.close();
        }
    }

    private record Published(D2Channel.Dispatcher dispatcher, boolean nullBinding) {}

    private static <T> T beforeDeadline(Callable<T> operation, Consumer<T> dispose, long deadline)
            throws IOException {
        D2UnixSocket.remainingMillis(deadline);
        CompletableFuture<T> result = new CompletableFuture<>();
        Future<?> job;
        try {
            job = Authority.WORKERS.submit(() -> {
                try {
                    D2UnixSocket.remainingMillis(deadline);
                    T value = operation.call();
                    if (!result.complete(value)) dispose.accept(value);
                } catch (Throwable failure) {
                    result.completeExceptionally(failure);
                }
            });
        } catch (RejectedExecutionException busy) {
            throw new IOException("D2 handshake authority is busy", busy);
        }
        boolean claimed = false;
        try {
            T value = result.get(D2UnixSocket.remainingMillis(deadline), TimeUnit.MILLISECONDS);
            D2UnixSocket.remainingMillis(deadline);
            claimed = true;
            return value;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IOException("D2 handshake interrupted", interrupted);
        } catch (TimeoutException timeout) {
            throw new IOException("D2 handshake timed out", timeout);
        } catch (ExecutionException execution) {
            Throwable failure = execution.getCause();
            if (failure instanceof IOException) throw (IOException) failure;
            if (failure instanceof RuntimeException) throw (RuntimeException) failure;
            if (failure instanceof Error) throw (Error) failure;
            throw new IOException("D2 handshake failed", failure);
        } finally {
            if (!claimed) {
                if (!result.cancel(false) && !result.isCompletedExceptionally()) {
                    dispose.accept(result.getNow(null));
                }
                job.cancel(true);
                Authority.WORKERS.purge();
            }
        }
    }

    static String address(int uid, String process) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(process.getBytes(StandardCharsets.UTF_8));
            StringBuilder name = new StringBuilder("@nhp.d2.v" + D2Frame.VERSION + ".").append(uid).append('.');
            for (int i = 0; i < 8; i++) {
                int value = digest[i] & 0xff;
                name.append(Character.forDigit(value >>> 4, 16))
                        .append(Character.forDigit(value & 15, 16));
            }
            return name.toString();
        } catch (NoSuchAlgorithmException e) {
            throw new AssertionError(e);
        }
    }

    record Opened(D2Channel channel, boolean nullBinding) {}

    private static final int CONNECTED = 0, NULL = 1, ACCEPTED = 2;

    private static int readReply(D2UnixSocket socket, Kind kind, Verification owner,
            long deadline, boolean first) throws IOException {
        int outcome;
        try (D2Frame reply = socket.receiveHandshake(deadline)) {
            if (reply == null) throw new IOException("D2 service closed during authentication");
            if (reply.type == D2Frame.ERROR && reply.payload.length == 0) {
                outcome = -1;
            } else if (reply.type == D2Frame.HELLO_ACK && reply.payload.length == 0) {
                outcome = CONNECTED;
            } else if (kind == Kind.SERVICE && reply.type == D2Frame.HELLO_ACK
                    && reply.payload.length == 1 && (reply.payload[0] == NULL || reply.payload[0] == ACCEPTED)) {
                outcome = reply.payload[0];
            } else {
                throw new IOException("Invalid D2 bind reply");
            }
        }
        try {
            beforeDeadline(() -> {
                owner.validate();
                return null;
            }, unused -> {}, deadline);
        } catch (IOException unavailable) {
            if (first && outcome == ACCEPTED && !Thread.currentThread().isInterrupted()) {
                throw new D2ReconnectingBinding.AdmissionInterrupted(unavailable);
            }
            throw unavailable;
        }
        if (outcome < 0) throw new SecurityException("D2 service denied binding");
        return outcome;
    }

    private static long publicationDeadline() {
        return System.nanoTime() + PUBLICATION_NANOS;
    }

    final class ClientHandshake implements AutoCloseable {
        private final D2UnixSocket socket;
        private final Peer peer;
        private final Verification owner;
        private final int admission;
        private final long deadline;
        private boolean consumed;

        ClientHandshake(D2UnixSocket socket, Peer peer, Verification owner, int admission, long deadline) {
            this.socket = socket;
            this.peer = peer;
            this.owner = owner;
            this.admission = admission;
            this.deadline = deadline;
        }

        Opened finish() throws IOException {
            int outcome = admission == ACCEPTED ? readReply(socket, kind, owner, deadline, false) : admission;
            if (outcome == ACCEPTED) throw new IOException("Duplicate D2 admission reply");
            synchronized (this) {
                if (consumed) throw new IOException("D2 handshake already closed");
                D2UnixSocket.remainingMillis(deadline);
                D2Channel channel = new D2Channel(socket, peer, dispatch);
                consumed = true;
                return new Opened(channel, outcome == NULL);
            }
        }

        @Override
        public synchronized void close() {
            if (consumed) return;
            consumed = true;
            socket.close();
        }
    }

    @Override
    public D2Channel bind(App caller, Target target) throws IOException {
        Opened opened = open(caller, target);
        if (opened.nullBinding) {
            opened.channel.close();
            throw new NullBinding();
        }
        return opened.channel;
    }

    Opened open(App caller, Target target) throws IOException {
        try (ClientHandshake handshake = begin(caller, target)) {
            return handshake.finish();
        }
    }

    ClientHandshake begin(App caller, Target target) throws IOException {
        return begin(caller, target, D2UnixSocket.handshakeDeadline());
    }

    ClientHandshake begin(App caller, Target target, long deadline) throws IOException {
        D2UnixSocket socket = D2UnixSocket.connect(address.apply(target), deadline);
        try {
            Peer peer = socket.peer();
            D2ServiceRouter.requireOwner(peer, target);
            Verification owner = beforeDeadline(() -> ownerCheck.verify(socket, peer, target),
                    unused -> {}, deadline);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (DataOutputStream out = new DataOutputStream(bytes)) {
                out.writeByte(kind.ordinal());
                out.writeUTF(caller.packageName);
                out.writeUTF(target.component);
                out.writeUTF(action);
            }
            socket.sendHandshake(new D2Frame(D2Frame.HELLO, 0, 0, 0, bytes.toByteArray()), deadline);
            int reply = readReply(socket, kind, owner, deadline, true);
            return new ClientHandshake(socket, peer, owner, reply,
                    reply == ACCEPTED ? publicationDeadline() : deadline);
        } catch (IOException | RuntimeException | Error e) {
            socket.close();
            throw e;
        }
    }

    /** Takes ownership of the accepted socket, returning a channel only after the peer was authorized. */
    static D2Channel accept(D2UnixSocket socket, App owner, String process, Services services)
            throws IOException {
        return accept(socket, owner, process, services, D2UnixSocket.handshakeDeadline(), null);
    }

    static D2Channel accept(D2UnixSocket socket, App owner, String process, Services services,
            long deadline, Runnable retired) throws IOException {
        return accept(socket, owner, process, services, deadline, retired, null);
    }

    static D2Channel accept(D2UnixSocket socket, App owner, String process, Services services,
            long deadline, Runnable retired, Executor publications) throws IOException {
        Admission admission = null;
        try {
            Peer peer = socket.peer();
            Kind kind;
            String callerPackage;
            String component;
            String action;
            try (D2Frame hello = socket.receiveHandshake(deadline)) {
                if (hello == null) throw new IOException("D2 client closed during authentication");
                if (hello.type != D2Frame.HELLO) throw new IOException("Expected D2 HELLO");
                DataInputStream in = new DataInputStream(new ByteArrayInputStream(hello.payload));
                int handle = in.readUnsignedByte();
                Kind[] known = Kind.values();
                if (handle >= known.length) throw new IOException("Unknown D2 handle kind");
                kind = known[handle];
                callerPackage = in.readUTF();
                component = in.readUTF();
                action = in.readUTF();
                if (in.read() != -1) throw new IOException("Extra D2 HELLO data");
            }
            admission = beforeDeadline(() -> {
                Caller identity = services.authenticate(socket, peer, callerPackage);
                App caller = identity == null ? null : identity.app();
                Target target = services.endpoint(kind, component);
                if (target == null || target.owner.uid != owner.uid
                        || !owner.packageName.equals(target.owner.packageName)
                        || !component.equals(target.component) || !process.equals(target.process)
                        || (caller != null && !callerPackage.equals(caller.packageName))) {
                    throw new SecurityException("D2 component or caller not verified");
                }
                Peer authorized = D2ServiceRouter.authorize(peer, caller, target,
                        caller == null ? null : identity.permissions(target));
                identity.validate();
                D2UnixSocket.remainingMillis(deadline);
                Cleanup cleanup = new Cleanup();
                try {
                    if (kind == Kind.SERVICE && publications != null && services instanceof EarlyServices early) {
                        Publication publication = early.beginServiceBind(target, identity, action,
                                deadline, cleanup::set, socket);
                        identity.validate();
                        D2UnixSocket.remainingMillis(deadline);
                        return new Admission(null, false, publication, identity, early, cleanup);
                    }
                    Published published = publish(kind, nextDeadline -> {
                        D2Channel.Dispatcher bound = services.bind(kind, target, identity,
                                authorized, action, nextDeadline, cleanup::set);
                        if (bound != null) cleanup.set(bound::close);
                        return bound;
                    }, deadline);
                    identity.validate();
                    D2UnixSocket.remainingMillis(deadline);
                    return new Admission(published.dispatcher, published.nullBinding, null,
                            identity, null, cleanup);
                } catch (IOException | RuntimeException | Error refused) {
                    cleanup.close();
                    throw refused;
                }
            }, Admission::close, deadline);
            if (admission.publication != null) {
                Admission accepted = admission;
                // Queue before acknowledging acceptance. The worker cannot publish until
                // this thread has sent the intermediate reply.
                CompletableFuture<Long> acknowledged = new CompletableFuture<>();
                publications.execute(() -> finishPublication(socket, accepted, acknowledged, retired));
                admission = null;
                try {
                    socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, BIND_ACCEPTED), deadline);
                    acknowledged.complete(publicationDeadline());
                } catch (IOException | RuntimeException failed) {
                    // The publication worker owns cleanup even when this ACK fails.
                } finally {
                    acknowledged.complete(0L);
                }
                return null;
            }
            D2Channel channel = activate(socket, peer, admission.dispatcher,
                    admission.nullBinding, deadline, retired, admission.cleanup);
            admission = null;
            return channel;
        } catch (SecurityException failure) {
            reject(socket, deadline);
            throw failure;
        } catch (IOException | RuntimeException | Error e) {
            socket.close();
            throw e;
        } finally {
            if (admission != null) admission.close();
        }
    }

    private static Published publish(Kind kind, Publication pending, long deadline) throws IOException {
        D2Channel.Dispatcher dispatcher;
        boolean nullBinding = false;
        try {
            dispatcher = pending.await(deadline);
            if (dispatcher == null) throw new IOException("D2 service returned no binding");
        } catch (NullBinding empty) {
            if (kind != Kind.SERVICE) throw empty;
            nullBinding = true;
            dispatcher = (channel, peer, frame) -> {
                throw new IOException("D2 service published no Binder");
            };
        }
        D2UnixSocket.remainingMillis(deadline);
        return new Published(dispatcher, nullBinding);
    }

    private static void finishPublication(D2UnixSocket socket, Admission accepted,
            CompletableFuture<Long> acknowledged, Runnable retired) {
        boolean active = false;
        long deadline = acknowledged.join();
        try {
            if (deadline == 0) return;
            Peer peer = socket.peer();
            Published result = publish(Kind.SERVICE, accepted.publication, deadline);
            if (!result.nullBinding) accepted.cleanup.set(result.dispatcher::close);
            beforeDeadline(() -> {
                accepted.services.validatePublication();
                accepted.identity.validate();
                return null;
            }, unused -> {}, deadline);
            activate(socket, peer, result.dispatcher, result.nullBinding, deadline, retired,
                    accepted.cleanup);
            active = true;
        } catch (SecurityException denied) {
            reject(socket, deadline);
        } catch (IOException | RuntimeException failed) {
            // The accepted binding's publication failed or timed out.
        } finally {
            if (!active) {
                socket.close();
                try {
                    accepted.close();
                } finally {
                    if (retired != null) retired.run();
                }
            }
        }
    }

    private static D2Channel activate(D2UnixSocket socket, Peer peer, D2Channel.Dispatcher dispatcher,
            boolean nullBinding, long deadline, Runnable retired, Cleanup cleanup) throws IOException {
        socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0,
                nullBinding ? NULL_BINDING : EMPTY), deadline);
        return new D2Channel(socket, peer, dispatcher, retired, cleanup::close);
    }

    private static void reject(D2UnixSocket socket, long deadline) {
        try {
            socket.sendHandshake(new D2Frame(D2Frame.ERROR, 0, 0, 0, EMPTY), deadline);
        } catch (IOException ignored) {
            // The denied client may already have disconnected.
        } finally {
            socket.close();
        }
    }

}
