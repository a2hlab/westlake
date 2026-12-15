package adapter.activity;

import android.app.ActivityThread;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;

/** Android runtime binding of the frozen transport contract. */
public final class D2AndroidHandleTransport implements D2HandleTransport<IBinder> {
    private static final D2AndroidHandleTransport INSTANCE = new D2AndroidHandleTransport();

    private static final class Coldstart {
        static final D2GmsColdstart INSTANCE = new D2GmsColdstart(
                new D2GmsInstallation(), GmsHeadlessLauncher.UNAVAILABLE, System::nanoTime);
    }

    private final Map<Kind, Map<String, Published>> endpoints = new HashMap<>();

    record OwnerTrust(D2SocketTransport.Verification verify,
            D2OperationPermission.Caller permission) {}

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
        return begin(caller, kind, target, action, deadline, new D2GmsColdstart.Rebind());
    }

    D2ReconnectingBinding.Pending<IBinder> begin(App caller, Kind kind, Target target, String action,
            long deadline, D2GmsColdstart.Rebind rebind) throws IOException {
        if (!D2RemoteServiceBindings.available()) throw new IOException("D2 transport unavailable");
        if (caller.uid != Process.myUid() || !caller.packageName.equals(ActivityThread.currentPackageName())) {
            throw new SecurityException("D2 caller is not the running package");
        }
        boolean localCaller = localColdstartCaller();
        return Coldstart.INSTANCE.begin(localCaller, caller, kind, target, deadline, rebind,
                (endpoint, until, detect, coldWindow, expected) ->
                        beginSocket(caller, kind, endpoint, action, until, detect, coldWindow, expected, rebind));
    }

    private static boolean localColdstartCaller() {
        return Binder.getCallingUid() == Process.myUid()
                && Binder.getCallingPid() == Process.myPid() && !D2OperationPermission.hasOperationScope();
    }

    private D2ReconnectingBinding.Pending<IBinder> beginSocket(App caller, Kind kind, Target target,
            String action, long deadline, boolean reportUnavailable, boolean coldWindow,
            D2Installation expected, D2GmsColdstart.Rebind rebind)
            throws IOException {
        var ownerTrust = new AtomicReference<OwnerTrust>();
        D2BinderSession session = clientSession(caller.packageName, ownerTrust);
        D2SocketTransport transport = new D2SocketTransport(
                t -> D2SocketTransport.address(t.owner.uid, t.process), kind, action, session,
                (socket, peer, service) -> {
                    try {
                        D2PeerIdentity.Proof proof = D2PeerIdentity.authenticate(socket, peer,
                                service.owner.packageName, service.process);
                        if (proof == null) {
                            throw new IOException("D2 service process or installation unverified");
                        }
                        if (expected != null && !expected.equals(proof.installation())) {
                            throw new SecurityException("D2 cold-start installation changed before binding");
                        }
                        D2SocketTransport.Verification current = () -> {
                            if (!D2PeerIdentity.stillCurrent(socket, peer, proof.installation(),
                                    service.process)) {
                                throw new IOException("D2 service identity no longer verified");
                            }
                        };
                        ownerTrust.set(new OwnerTrust(current,
                                D2PeerIdentity.operationCaller(socket, peer, proof)));
                        return () -> verifyOwner(socket, current);
                    } catch (SecurityException denied) {
                        throw verifiedRejection(socket, denied);
                    }
                });
        D2SocketTransport.ClientHandshake handshake = transport.begin(
                caller, target, deadline, reportUnavailable, coldWindow);
        return new D2ReconnectingBinding.Pending<IBinder>() {
            @Override
            public Binding<IBinder> finish() throws IOException {
                D2SocketTransport.Opened opened = handshake.finish();
                D2Channel channel = opened.channel();
                try {
                    IBinder handle = opened.nullBinding() ? null : session.proxy(D2BinderSession.ROOT);
                    Binding<IBinder> binding = new ClientBinding(handle, channel);
                    rebind.published();
                    return binding;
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

    static D2BinderSession clientSession(String packageName, AtomicReference<OwnerTrust> ownerTrust) {
        var caller = new D2OperationPermission.Caller() {
            @Override
            public D2OperationPermission.Decision check(int uid, int pid, String permission) {
                OwnerTrust verified = ownerTrust.get();
                return verified == null ? D2OperationPermission.Decision.UNKNOWN
                        : verified.permission().check(uid, pid, permission);
            }

            @Override
            public int uid() { return ownerTrust.get().permission().uid(); }

            @Override
            public int pid() { return ownerTrust.get().permission().pid(); }

            @Override
            public String packageName() { return ownerTrust.get().permission().packageName(); }

            @Override
            public Object installation() {
                OwnerTrust verified = ownerTrust.get();
                return verified == null ? null : verified.permission().installation();
            }
        };
        return new D2BinderSession(null, null, caller, packageName, () -> {
                    OwnerTrust verified = ownerTrust.get();
                    if (verified == null) throw new IOException("D2 service identity unverified");
                    verified.verify().validate();
                });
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
        final Object listenerIdentity = D2RemoteServiceBindings.startAndGetListenerIdentity(ActivityThread.currentApplication(), target.process);
        return register(kind, target, factory, listenerIdentity);
    }

    /** Pass the publication's original listener identity through the frozen transport boundary. */
    public static Registration register(D2HandleTransport<IBinder> transport, Kind kind,
            Target target, EndpointFactory<IBinder> factory, Object listenerIdentity) throws IOException {
        if (!(transport instanceof D2AndroidHandleTransport)) {
            throw new IOException("D2 transport cannot retain listener identity");
        }
        return ((D2AndroidHandleTransport) transport).register(kind, target, factory, listenerIdentity);
    }

    public Registration register(Kind kind, Target target, EndpointFactory<IBinder> factory,
            Object listenerIdentity) throws IOException {
        if (!D2RemoteServiceBindings.available()) throw new IOException("D2 transport unavailable");
        if (kind == Kind.SERVICE) throw new IOException("Android services use manifest registration");
        if (kind == null || factory == null || target.component.isEmpty()
                || target.owner.uid != Process.myUid()
                || !target.owner.packageName.equals(ActivityThread.currentPackageName())
                || !target.process.equals(ActivityThread.currentProcessName())) {
            throw new SecurityException("D2 endpoint is not owned by the running process");
        }
        synchronized (endpoints) {
            // Take the map first: retirement never waits for this monitor.
            synchronized (D2RemoteServiceBindings.class) {
                if (!D2RemoteServiceBindings.isCurrentListener(listenerIdentity)) throw new IOException("D2 listener unavailable");
                Published published = new Published(kind, target, factory);
                if (endpoints.computeIfAbsent(kind, ignored -> new HashMap<>())
                        .putIfAbsent(target.component, published) != null) {
                    throw new IOException("D2 endpoint already registered");
                }
                return published;
            }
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
            D2SocketTransport.Caller sessionCaller = caller;
            if (kind == Kind.PROVIDER) {
                sessionCaller = new D2SocketTransport.Caller() {
                    public App app() { return caller.app(); }
                    public D2OperationPermission.Caller operationCaller() { return caller.operationCaller(); }
                    public void validate() throws IOException {
                        caller.validate();
                        endpoint.validate();
                    }
                };
            }
            return new PublishedSession(handle, endpoint, sessionCaller, authorized.owner.packageName);
        }

        private final class PublishedSession implements D2Channel.Dispatcher {
            final D2BinderSession binder;
            D2Channel channel;

            PublishedSession(IBinder handle, Endpoint<IBinder> endpoint,
                    D2SocketTransport.Caller caller, String targetPackage) {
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
            public D2Channel.Dispatcher receiptOwner() {
                return binder;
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
