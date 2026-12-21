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
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.UUID;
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

    private static ThreadPoolExecutor authorityWorkers(String name) {
        return new ThreadPoolExecutor(4, 4, 0, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(8), action -> {
                    Thread thread = new Thread(action, name);
                    thread.setDaemon(true);
                    return thread;
                });
    }

    private static final class Authority {
        // Platform IPC may continue after cancellation. Keep the residual work bounded.
        static final ThreadPoolExecutor WORKERS = authorityWorkers("D2 handshake authority");
    }

    private static final class DispatchAuthority {
        static final ThreadPoolExecutor WORKERS = authorityWorkers("D2 dispatch authority");
    }

    static <T> T checkAuthority(Callable<T> check, long deadline) throws IOException {
        return beforeDeadline(check, unused -> {}, deadline, DispatchAuthority.WORKERS);
    }

    /** A failed handshake hands cleanup off without retaining its socket or admission slot. */
    private static final class Cleanup implements AutoCloseable {
        static final int CAPACITY = 128; // 2 * D2RemoteServiceBindings.MAX_SERVER_SESSIONS (verified by host test)
        private static final Semaphore SLOTS = new Semaphore(CAPACITY);
        private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
                4, 4, 10, TimeUnit.SECONDS, new ArrayBlockingQueue<>(CAPACITY), action -> {
                    Thread thread = new Thread(action, "D2 abandoned binding cleanup");
                    thread.setDaemon(true);
                    return thread;
                });

        static {
            WORKERS.allowCoreThreadTimeOut(true);
        }

        private Runnable action;
        private final java.util.concurrent.atomic.AtomicBoolean closed =
                new java.util.concurrent.atomic.AtomicBoolean();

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
            closeWith(WORKERS);
        }

        void closeWith(java.util.concurrent.Executor executor) {
            if (!closed.compareAndSet(false, true)) return;
            if (action == null) {
                release();
                return;
            }
            try {
                executor.execute(() -> {
                    try {
                        action.run();
                    } finally {
                        release();
                    }
                });
            } catch (RuntimeException busy) {
                try {
                    action.run();
                } catch (RuntimeException ignored) {
                    // Inline fallback must never mask the caller's exception or leak SLOTS.
                } finally {
                    release();
                }
            }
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

    static <T> T beforeDeadline(Callable<T> operation, Consumer<T> dispose, long deadline)
            throws IOException {
        return beforeDeadline(operation, dispose, deadline, Authority.WORKERS);
    }

    static <T> T beforeDeadline(Callable<T> operation, Consumer<T> dispose, long deadline,
            ThreadPoolExecutor workers) throws IOException {
        D2UnixSocket.remainingMillis(deadline);
        CompletableFuture<T> result = new CompletableFuture<>();
        Future<?> job;
        try {
            job = workers.submit(() -> {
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
                workers.purge();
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
    private record HandshakeReply(int outcome, UUID nonce) {}
    private static final Map<D2UnixSocket, ConnectionProof> connectionProofs =
            new IdentityHashMap<>();

    private static boolean trustedClass(Class<?> candidate, String name) {
        return candidate.getClassLoader() == D2SocketTransport.class.getClassLoader()
                && candidate.getName().equals(name);
    }

    private static final class ConnectionProof {
        private final D2UnixSocket socket;
        private final Peer peer;
        private final D2Channel.Dispatcher dispatcher;
        private final UUID localNonce;
        private final UUID remoteNonce;
        private D2Channel owner;

        // Package-private (not private) so Android D8 does not emit a NestMates -IA synthetic
        // bridge constructor, which would make StackWalker.getCallerClass() report ConnectionProof
        // itself on ART instead of D2SocketTransport/ClientHandshake.
        ConnectionProof(D2UnixSocket socket, Peer peer, D2Channel.Dispatcher dispatcher,
                UUID localNonce, UUID remoteNonce) {
            Class<?> issuer = StackWalker.getInstance(
                    StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass();
            if (issuer != D2SocketTransport.class && issuer != ClientHandshake.class) {
                throw new SecurityException("D2 connection proof requires the framework handshake");
            }
            this.socket = socket;
            this.peer = peer;
            this.dispatcher = dispatcher;
            this.localNonce = java.util.Objects.requireNonNull(localNonce);
            this.remoteNonce = java.util.Objects.requireNonNull(remoteNonce);
            synchronized (connectionProofs) {
                if (connectionProofs.putIfAbsent(socket, this) != null) {
                    throw new SecurityException("D2 socket already has a connection proof");
                }
            }
        }

    }

    record ConnectionNonces(UUID local, UUID remote) {}

    static ConnectionNonces claimConnectionProof(Object credential, D2Channel channel,
            D2UnixSocket socket, Peer peer, D2Channel.Dispatcher dispatcher) throws IOException {
        synchronized (connectionProofs) {
            ConnectionProof proof = connectionProofs.get(socket);
            if (proof == null || proof != credential || proof.owner != null
                    || proof.socket != socket || proof.peer != peer || proof.dispatcher != dispatcher
                    || StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE)
                            .getCallerClass() != D2Channel.class) {
                throw new IOException("D2 connection proof does not belong to this channel");
            }
            proof.owner = channel;
            return new ConnectionNonces(proof.localNonce, proof.remoteNonce);
        }
    }

    static boolean ownsConnectionProof(D2UnixSocket socket, Object credential, D2Channel channel) {
        synchronized (connectionProofs) {
            ConnectionProof proof = connectionProofs.get(socket);
            return proof != null && proof == credential && proof.owner == channel;
        }
    }

    static void retireConnectionProof(D2UnixSocket socket, Object credential, D2Channel channel) {
        synchronized (connectionProofs) {
            if (ownsConnectionProof(socket, credential, channel)) connectionProofs.remove(socket);
        }
    }

    private static HandshakeReply readReply(D2UnixSocket socket, Kind kind, Verification owner,
            long deadline, boolean first) throws IOException {
        int outcome;
        UUID nonce = null;
        boolean scoped = adapter.core.GmsD2Feature.enabled();
        try (D2Frame reply = socket.receiveHandshake(deadline)) {
            if (reply == null) throw new IOException("D2 service closed during authentication");
            if (reply.type == D2Frame.ERROR && reply.payload.length == 0) {
                outcome = -1;
            } else if (scoped && reply.type == D2Frame.HELLO_ACK && reply.payload.length == 17
                    && (reply.payload[0] == CONNECTED
                            || (kind == Kind.SERVICE && reply.payload[0] == NULL))) {
                outcome = reply.payload[0];
                nonce = D2Frame.readNonce(new DataInputStream(
                        new ByteArrayInputStream(reply.payload, 1, 16)));
            } else if (!scoped && reply.type == D2Frame.HELLO_ACK && reply.payload.length == 0) {
                outcome = CONNECTED;
            } else if (kind == Kind.SERVICE && reply.type == D2Frame.HELLO_ACK
                    && reply.payload.length == 1
                    && ((!scoped && reply.payload[0] == NULL) || reply.payload[0] == ACCEPTED)) {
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
        return new HandshakeReply(outcome, nonce);
    }

    private static long publicationDeadline() {
        return System.nanoTime() + PUBLICATION_NANOS;
    }

    final class ClientHandshake implements AutoCloseable {
        private final D2UnixSocket socket;
        private final Peer peer;
        private final Verification owner;
        private final HandshakeReply admission;
        private final UUID localNonce;
        private final long deadline;
        private boolean consumed;

        // Package-private (not private) so Android D8 does not emit a NestMates -IA synthetic
        // bridge constructor that breaks StackWalker.getCallerClass() on ART.
        ClientHandshake(D2UnixSocket socket, Peer peer, Verification owner, HandshakeReply admission,
                UUID localNonce, long deadline) {
            if (localNonce != null && StackWalker.getInstance(
                    StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass() != D2SocketTransport.class) {
                throw new SecurityException("D2 client proof requires the framework handshake");
            }
            this.socket = socket;
            this.peer = peer;
            this.owner = owner;
            this.admission = admission;
            this.localNonce = localNonce;
            this.deadline = deadline;
        }

        Opened finish() throws IOException {
            HandshakeReply reply = admission.outcome() == ACCEPTED
                    ? readReply(socket, kind, owner, deadline, false) : admission;
            if (reply.outcome() == ACCEPTED) throw new IOException("Duplicate D2 admission reply");
            synchronized (this) {
                if (consumed) throw new IOException("D2 handshake already closed");
                D2UnixSocket.remainingMillis(deadline);
                ConnectionProof proof = localNonce == null ? null
                        : new ConnectionProof(socket, peer, dispatch, localNonce, reply.nonce());
                D2Channel channel = new D2Channel(socket, peer, dispatch, null, null, proof);
                consumed = true;
                return new Opened(channel, reply.outcome() == NULL);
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
        return begin(caller, target, deadline, false, false);
    }

    ClientHandshake begin(App caller, Target target, long deadline, boolean reportUnavailable,
            boolean boundPublication) throws IOException {
        if (adapter.core.GmsD2Feature.enabled() && !trustedClass(StackWalker.getInstance(
                StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass(),
                "adapter.activity.D2AndroidHandleTransport")) {
            throw new IOException("D2 client handshake has no framework authority");
        }
        D2UnixSocket socket = D2UnixSocket.connect(address.apply(target), deadline, reportUnavailable);
        try {
            Peer peer = socket.peer();
            try {
                D2ServiceRouter.requireOwner(peer, target);
            } catch (SecurityException mismatch) {
                throw new IOException("D2 service socket owner unverified", mismatch);
            }
            Verification owner = beforeDeadline(() -> ownerCheck.verify(socket, peer, target),
                    unused -> {}, deadline);
            UUID localNonce = adapter.core.GmsD2Feature.enabled() ? UUID.randomUUID() : null;
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (DataOutputStream out = new DataOutputStream(bytes)) {
                out.writeByte(kind.ordinal());
                out.writeUTF(caller.packageName);
                out.writeUTF(target.component);
                out.writeUTF(action);
                if (localNonce != null) D2Frame.writeNonce(out, localNonce);
            }
            socket.sendHandshake(new D2Frame(D2Frame.HELLO, 0, 0, 0, bytes.toByteArray()), deadline);
            HandshakeReply reply = readReply(socket, kind, owner, deadline, true);
            return new ClientHandshake(socket, peer, owner, reply, localNonce,
                    reply.outcome() == ACCEPTED && !boundPublication ? publicationDeadline() : deadline);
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
        return accept(socket, owner, process, services, deadline, retired, publications, null);
    }

    static D2Channel accept(D2UnixSocket socket, App owner, String process, Services services,
            long deadline, Runnable retired, Executor publications, Consumer<D2Channel> onActivated)
            throws IOException {
        Admission admission = null;
        try {
            if (adapter.core.GmsD2Feature.enabled()) {
                Class<?> callerClass = StackWalker.getInstance(
                        StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass();
                if (!trustedClass(callerClass, "adapter.activity.D2RemoteServiceBindings")
                        || !trustedClass(services.getClass(),
                                "adapter.activity.D2RemoteServiceBindings$RuntimeServices")) {
                    throw new IOException("D2 server handshake has no framework authority");
                }
            }
            Peer peer = socket.peer();
            Kind kind;
            String callerPackage;
            String component;
            String action;
            UUID remoteNonce;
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
                remoteNonce = adapter.core.GmsD2Feature.enabled() ? D2Frame.readNonce(in) : null;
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
                publications.execute(() -> finishPublication(
                        socket, accepted, acknowledged, retired, onActivated, remoteNonce));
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
                    admission.nullBinding, deadline, retired, admission.cleanup, remoteNonce);
            if (onActivated != null) onActivated.accept(channel);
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
            CompletableFuture<Long> acknowledged, Runnable retired, Consumer<D2Channel> onActivated,
            UUID remoteNonce) {
        if (remoteNonce != null && StackWalker.getInstance(
                StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass() != D2SocketTransport.class) {
            throw new SecurityException("D2 publication requires the framework handshake");
        }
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
            D2Channel channel = activate(socket, peer, result.dispatcher, result.nullBinding, deadline, retired,
                    accepted.cleanup, remoteNonce);
            if (onActivated != null) onActivated.accept(channel);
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
            boolean nullBinding, long deadline, Runnable retired, Cleanup cleanup, UUID remoteNonce)
            throws IOException {
        UUID localNonce = null;
        byte[] reply = nullBinding ? NULL_BINDING : EMPTY;
        if (remoteNonce != null) {
            if (StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass()
                    != D2SocketTransport.class) {
                throw new SecurityException("D2 server proof requires the framework handshake");
            }
            localNonce = UUID.randomUUID();
            var payload = new ByteArrayOutputStream(17);
            try (var out = new DataOutputStream(payload)) {
                out.writeByte(nullBinding ? NULL : CONNECTED);
                D2Frame.writeNonce(out, localNonce);
            }
            reply = payload.toByteArray();
        }
        socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, reply), deadline);
        ConnectionProof proof = localNonce == null ? null
                : new ConnectionProof(socket, peer, dispatcher, localNonce, remoteNonce);
        return new D2Channel(socket, peer, dispatcher, retired, cleanup::close, proof);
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
