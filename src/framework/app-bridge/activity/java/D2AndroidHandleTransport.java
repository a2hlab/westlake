package adapter.activity;

import android.app.ActivityThread;
import android.os.IBinder;
import android.os.Process;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;

/** Android runtime binding of the frozen transport contract. */
public final class D2AndroidHandleTransport implements D2HandleTransport<IBinder> {
    private static final D2AndroidHandleTransport INSTANCE = new D2AndroidHandleTransport();

    private final Map<Kind, Map<String, Published>> endpoints = new HashMap<>();

    private D2AndroidHandleTransport() {}

    public static D2HandleTransport<IBinder> get() {
        return INSTANCE;
    }

    static D2AndroidHandleTransport runtime() {
        return INSTANCE;
    }

    @Override
    public Binding<IBinder> open(App caller, Kind kind, Target target, String action)
            throws IOException {
        try (D2ReconnectingBinding.Pending<IBinder> handshake = begin(caller, kind, target, action)) {
            return handshake.finish();
        }
    }

    D2ReconnectingBinding.Pending<IBinder> begin(App caller, Kind kind, Target target, String action)
            throws IOException {
        return begin(caller, kind, target, action, D2UnixSocket.handshakeDeadline());
    }

    D2ReconnectingBinding.Pending<IBinder> begin(App caller, Kind kind, Target target, String action,
            long deadline) throws IOException {
        if (!D2RemoteServiceBindings.available()) throw new IOException("D2 transport unavailable");
        if (caller.uid != Process.myUid() || !caller.packageName.equals(ActivityThread.currentPackageName())) {
            throw new SecurityException("D2 caller is not the running package");
        }
        D2BinderSession session = new D2BinderSession(null, null);
        D2SocketTransport transport = new D2SocketTransport(
                t -> D2SocketTransport.address(t.owner.uid, t.process), kind, action, session,
                (socket, peer, service) -> {
                    try {
                        D2PeerIdentity.Proof proof = D2PeerIdentity.authenticate(socket, peer,
                                service.owner.packageName, service.process);
                        if (proof == null) {
                            throw new IOException("D2 service process or installation unverified");
                        }
                        return () -> verifyOwner(socket, () -> {
                            if (!D2PeerIdentity.stillCurrent(socket, peer, proof.installation(),
                                    service.process)) {
                                throw new IOException("D2 service identity no longer verified");
                            }
                        });
                    } catch (SecurityException denied) {
                        throw verifiedRejection(socket, denied);
                    }
                });
        D2SocketTransport.ClientHandshake handshake = transport.begin(caller, target, deadline);
        return new D2ReconnectingBinding.Pending<IBinder>() {
            @Override
            public Binding<IBinder> finish() throws IOException {
                D2SocketTransport.Opened opened = handshake.finish();
                D2Channel channel = opened.channel();
                try {
                    IBinder handle = opened.nullBinding() ? null : session.proxy(D2BinderSession.ROOT);
                    return new ClientBinding(handle, channel);
                } catch (IOException | RuntimeException | Error e) {
                    channel.close();
                    throw e;
                }
            }

            @Override
            public void close() {
                handshake.close();
            }
        };
    }

    static void watchNullDeath(Binding<IBinder> binding, Runnable expired) throws IOException {
        ((ClientBinding) binding).channel.linkToDeath(expired);
    }

    private static void verifyOwner(D2UnixSocket socket, D2SocketTransport.Verification query)
            throws IOException {
        try {
            query.validate();
        } catch (SecurityException denied) {
            throw verifiedRejection(socket, denied);
        }
    }

    private static SecurityException verifiedRejection(D2UnixSocket socket, SecurityException denied)
            throws IOException {
        if (!socket.peerProcessAlive()) throw new IOException("D2 service process exited", denied);
        return denied;
    }

    private static final class ClientBinding implements Binding<IBinder> {
        private final IBinder handle;
        private final D2Channel channel;

        ClientBinding(IBinder handle, D2Channel channel) {
            this.handle = handle;
            this.channel = channel;
        }

        @Override
        public IBinder handle() { return handle; }

        @Override
        public Peer peer() { return channel.peer; }

        @Override
        public boolean isAlive() { return channel.isAlive(); }

        @Override
        public void close() { channel.close(); }
    }

    @Override
    public Registration register(Kind kind, Target target, EndpointFactory<IBinder> factory)
            throws IOException {
        if (!D2RemoteServiceBindings.available()) throw new IOException("D2 transport unavailable");
        if (kind == Kind.SERVICE) throw new IOException("Android services use manifest registration");
        if (kind == null || factory == null || target.component.isEmpty()
                || target.owner.uid != Process.myUid()
                || !target.owner.packageName.equals(ActivityThread.currentPackageName())
                || !target.process.equals(ActivityThread.currentProcessName())) {
            throw new SecurityException("D2 endpoint is not owned by the running process");
        }
        D2RemoteServiceBindings.start(ActivityThread.currentApplication(), target.process);
        if (!D2RemoteServiceBindings.isListening()) throw new IOException("D2 listener unavailable");
        synchronized (endpoints) {
            Published published = new Published(kind, target, factory);
            if (endpoints.computeIfAbsent(kind, ignored -> new HashMap<>())
                    .putIfAbsent(target.component, published) != null) {
                throw new IOException("D2 endpoint already registered");
            }
            return published;
        }
    }

    Published lookup(Kind kind, String component) {
        synchronized (endpoints) {
            Map<String, Published> registrations = endpoints.get(kind);
            return registrations == null ? null : registrations.get(component);
        }
    }

    final class Published implements Registration {
        final Kind kind;
        final Target target;
        final EndpointFactory<IBinder> factory;
        final Set<D2Channel> accepting = new HashSet<>();
        private boolean closed;

        Published(Kind kind, Target target, EndpointFactory<IBinder> factory) {
            this.kind = kind;
            this.target = target;
            this.factory = factory;
        }

        D2Channel.Dispatcher bind(Target authorized, D2SocketTransport.Caller caller,
                Peer peer, String action, long deadline, Consumer<Runnable> cleanup)
                throws IOException {
            synchronized (endpoints) {
                if (closed || authorized != target) throw new IOException("D2 registration changed");
            }
            caller.validate();
            D2UnixSocket.remainingMillis(deadline);
            Endpoint<IBinder> endpoint = factory.open(caller.app(), peer, action);
            if (endpoint == null) throw new IOException("D2 endpoint returned no binding");
            cleanup.accept(endpoint::close);
            IBinder handle = endpoint.handle();
            if (handle == null) throw new IOException("D2 endpoint returned no Binder");
            return new PublishedSession(handle, endpoint, caller.operationCaller(),
                    authorized.owner.packageName);
        }

        private final class PublishedSession implements D2Channel.Dispatcher {
            final D2BinderSession binder;
            D2Channel channel;

            PublishedSession(IBinder handle, Endpoint<IBinder> endpoint,
                    D2OperationPermission.Caller caller, String targetPackage) {
                binder = new D2BinderSession(handle, endpoint::close, caller, targetPackage,
                        kind == Kind.PROVIDER ? target.component : null);
            }

            @Override
            public void attached(D2Channel connection) throws IOException {
                synchronized (endpoints) {
                    if (closed) throw new IOException("D2 registration retired");
                    binder.attached(connection);
                    channel = connection;
                    accepting.add(channel);
                }
            }

            @Override
            public void transact(D2Channel connection, Peer peer, D2Frame request) throws IOException {
                binder.transact(connection, peer, request);
            }

            @Override
            public void receiving(D2Frame frame) throws IOException {
                binder.receiving(frame);
            }

            @Override
            public void release(byte[] payload) throws IOException {
                binder.release(payload);
            }

            @Override
            public void close() {
                synchronized (endpoints) {
                    accepting.remove(channel);
                }
                binder.close();
            }
        }

        @Override
        public void close() {
            List<D2Channel> channels;
            synchronized (endpoints) {
                if (closed) return;
                closed = true;
                endpoints.get(kind).remove(target.component, this);
                channels = new ArrayList<>(accepting);
                accepting.clear();
            }
            for (D2Channel connection : channels) connection.close();
        }
    }
}
