package adapter.activity;

import android.app.ActivityThread;
import android.app.Application;
import android.app.IBinderSession;
import android.app.IServiceConnection;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageParser;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.activity.D2HandleTransport.Binding;
import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.core.AdapterLog;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.ComponentEnabledPolicy;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import adapter.packagemanager.PackageManagerAdapter.D2PermissionPackage;

import java.io.File;
import java.io.IOException;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

/** Opt-in remote Android bind path. The regular local and OH routes do not enter it. */
public final class D2RemoteServiceBindings {
    private static final String TAG = "OH_D2Service";
    private record ClientBind(String action, D2ReconnectingBinding<IBinder> binding) {}

    private static final Map<IBinder, Map<ComponentName, ClientBind>> CLIENTS =
            new HashMap<>();
    private static final int MAX_CLIENT_BINDS = 64;
    private static final int MAX_SERVER_SESSIONS = 16;
    private static int clientBinds;
    private static boolean started;
    private static boolean reportedUnavailable;

    private D2RemoteServiceBindings() {}

    private static final class ClientWorker {
        // Only initialized on an accepted, enabled remote bind.
        static final ScheduledThreadPoolExecutor EXECUTOR = new ScheduledThreadPoolExecutor(4, task -> {
            Thread thread = new Thread(task, "D2 client bind");
            thread.setDaemon(true);
            return thread;
        });

        static final ThreadPoolExecutor PUBLICATIONS = new ThreadPoolExecutor(
                MAX_CLIENT_BINDS, MAX_CLIENT_BINDS, 10, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(MAX_CLIENT_BINDS), task -> {
                    Thread thread = new Thread(task, "D2 await service");
                    thread.setDaemon(true);
                    return thread;
                });

        static {
            EXECUTOR.setRemoveOnCancelPolicy(true);
            PUBLICATIONS.allowCoreThreadTimeOut(true);
        }
    }

    private static D2ReconnectingBinding<IBinder> connection(IServiceConnection caller,
            ComponentName component, App app, Target service, String action) {
        return new D2ReconnectingBinding<>(ClientWorker.EXECUTOR, ClientWorker.PUBLICATIONS,
                new D2ReconnectingBinding.Lifecycle<IBinder>() {
                    @Override
                    public Binding<IBinder> open() throws IOException {
                        return D2AndroidHandleTransport.get().open(app, Kind.SERVICE, service, action);
                    }

                    @Override
                    public D2ReconnectingBinding.Pending<IBinder> begin() throws IOException {
                        return begin(D2UnixSocket.handshakeDeadline());
                    }

                    @Override
                    public D2ReconnectingBinding.Pending<IBinder> begin(long deadline) throws IOException {
                        return D2AndroidHandleTransport.runtime().begin(
                                app, Kind.SERVICE, service, action, deadline);
                    }

                    @Override
                    public void watchNullDeath(Binding<IBinder> binding, Runnable expired)
                            throws IOException {
                        D2AndroidHandleTransport.watchNullDeath(binding, expired);
                    }

                    @Override
                    public void watchDeath(IBinder proxy, Runnable expired) throws IOException {
                        try {
                            proxy.linkToDeath(expired::run, 0);
                        } catch (RemoteException gone) {
                            throw new IOException(gone);
                        }
                    }

                    @Override
                    public void connected(IBinder proxy) throws IOException {
                        dispatch(proxy, false);
                    }

                    @Override
                    public void nullBinding() throws IOException {
                        dispatch(null, false);
                    }

                    private void dispatch(IBinder proxy, boolean dead) throws IOException {
                        // ServiceDispatcher suppresses callbacks after unbind and tracks
                        // Binder deaths by generation.
                        try {
                            caller.connected(component, proxy, null, dead);
                        } catch (RemoteException gone) {
                            throw new IOException(gone);
                        }
                    }

                    @Override
                    public void denied(SecurityException denied) {
                        AdapterLog.w(TAG, "Remote bind denied for " + component + ": " + denied);

                    }

                    @Override
                    public void failed(Throwable failed) {
                        AdapterLog.w(TAG, "Remote bind unavailable for " + component + ": " + failed);
                    }

                    @Override
                    public void retired(D2ReconnectingBinding<IBinder> binding, boolean notifyBindingDied) {
                        if (!untrack(caller.asBinder(), component, binding) || !notifyBindingDied) return;
                        try {
                            dispatch(null, true);
                        } catch (IOException | RuntimeException gone) {
                            // The recipient no longer accepts callbacks.
                        }
                    }
                });
    }

    private static final int NON_HOST_SERVICE_FLAGS = ServiceInfo.FLAG_ISOLATED_PROCESS
            | ServiceInfo.FLAG_EXTERNAL_SERVICE;

    private static boolean runsInHost(ServiceInfo info) {
        return (info.flags & NON_HOST_SERVICE_FLAGS) == 0;
    }

    private static String processName(ServiceInfo info) {
        if (info.processName != null && !info.processName.isEmpty()) return info.processName;
        if (info.applicationInfo.processName != null && !info.applicationInfo.processName.isEmpty()) {
            return info.applicationInfo.processName;
        }
        return info.packageName;
    }

    private static boolean isEnabled(ServiceInfo info) {
        return info.applicationInfo != null && ComponentEnabledPolicy.isEnabled(
                info.applicationInfo.enabled, info.enabled,
                ComponentEnabledPolicy.key(info.packageName, info.name), 0);
    }

    private static Target target(ComponentName component, ServiceInfo info) {
        if (info == null || info.applicationInfo == null || info.applicationInfo.uid < 0
                || !component.getPackageName().equals(info.packageName)
                || !component.getClassName().equals(info.name)) {
            return null;
        }
        return new Target(new App(info.packageName, info.applicationInfo.uid),
                component.flattenToShortString(), processName(info), info.exported, info.permission);
    }

    static boolean available() {
        if (!GmsD2Feature.enabled()) return false;
        try {
            if (D2ParcelCodec.available()) return true;
        } catch (LinkageError missing) {
            // The optional D2 JNI or read-only Parcel ABI was not loaded.
        }
        synchronized (D2RemoteServiceBindings.class) {
            if (!reportedUnavailable) {
                AdapterLog.w(TAG, "D2 enabled but the native Parcel ABI is unavailable");
                reportedUnavailable = true;
            }
        }
        return false;
    }

    static int bind(Intent intent, ServiceTargetClassifier.Target resolved, IServiceConnection caller,
            long flags, String instance, int user) {
        if ((flags & (Context.BIND_EXTERNAL_SERVICE_LONG
                | Integer.toUnsignedLong(Context.BIND_EXTERNAL_SERVICE))) != 0
                && resolved.serviceInfo != null
                && (resolved.serviceInfo.flags & ServiceInfo.FLAG_EXTERNAL_SERVICE) == 0) {
            return GmsD2Feature.enabled() ? -1 : 0;
        }
        if (!available() || instance != null || (flags & Context.BIND_AUTO_CREATE) == 0
                || (user != UserHandle.USER_SYSTEM && user != UserHandle.getUserId(Process.myUid()))
                || intent.getData() != null || intent.getType() != null
                || intent.getSelector() != null || intent.getClipData() != null
                || (intent.getCategories() != null && !intent.getCategories().isEmpty())
                || (intent.getExtras() != null && !intent.getExtras().isEmpty())) {
            return 0;
        }
        String ownPackage = ActivityThread.currentPackageName();
        if (ownPackage == null || ownPackage.isEmpty()) return 0;
        ComponentName component = resolved.component;
        Target service = target(component, resolved.serviceInfo);
        if (service == null) return 0;
        if (!runsInHost(resolved.serviceInfo)) return -1;
        if (service.owner.uid == Process.myUid()
                && service.process.equals(ActivityThread.currentProcessName())) {
            // The remote route may not block the same process's main thread during onBind.
            return 0;
        }

        IBinder key = caller.asBinder();
        String action = intent.getAction();
        ClientBind entry;
        boolean reserved;
        synchronized (CLIENTS) {
            Map<ComponentName, ClientBind> tracked = CLIENTS.get(key);
            entry = tracked == null ? null : tracked.get(component);
            reserved = entry == null;
            if (reserved) {
                if (clientBinds == MAX_CLIENT_BINDS) return 0;
                entry = new ClientBind(action, connection(caller, component,
                        new App(ownPackage, Process.myUid()), service, action));
                CLIENTS.computeIfAbsent(key, ignored -> new HashMap<>()).put(component, entry);
                clientBinds++;
            } else if (!Objects.equals(entry.action(), action)) {
                // Android distinguishes actions in Intent.FilterComparison.
                // This transport tracks one registration per connection and component.
                return 0;
            }
        }
        return reserved ? entry.binding().start() : entry.binding().repeat();
    }

    private static boolean untrack(IBinder key, ComponentName component,
            D2ReconnectingBinding<IBinder> binding) {
        synchronized (CLIENTS) {
            Map<ComponentName, ClientBind> tracked = CLIENTS.get(key);
            ClientBind entry = tracked == null ? null : tracked.get(component);
            if (entry == null || entry.binding() != binding) return false;
            tracked.remove(component);
            if (tracked.isEmpty()) CLIENTS.remove(key);
            clientBinds--;
            return true;
        }
    }

    static boolean unbind(IServiceConnection caller) {
        Map<ComponentName, ClientBind> removed;
        synchronized (CLIENTS) {
            removed = CLIENTS.remove(caller.asBinder());
            if (removed == null) return false;
            clientBinds -= removed.size();
        }
        for (ClientBind entry : removed.values()) entry.binding().close();
        return true;
    }

    /** Use the OH process name only for the verified online Vending background process. */
    static String processNameForBind(String bundle, String process, ApplicationInfo info) {
        String defaultProcess = info.processName != null ? info.processName : bundle;
        if (!D2PeerIdentity.VENDING.equals(bundle)
                || !(D2PeerIdentity.VENDING + ":background").equals(process) || !available()) {
            return defaultProcess;
        }
        Peer self = new Peer(Process.myUid(), Process.myPid());
        if (info.uid != self.uid) return defaultProcess;
        try {
            D2Installation installed = PackageManagerAdapter.d2Installation(self.uid, bundle);
            if (D2PeerIdentity.isRunningVending(installed, self, process)
                    && ownsRunningApk(installed, info.sourceDir)
                    && installed.equals(PackageManagerAdapter.d2Installation(self.uid, bundle))) {
                return process;
            }
        } catch (IOException | SecurityException | LinkageError unavailable) {
            AdapterLog.w(TAG, "D2 background bind identity unavailable: " + unavailable);
        }
        return defaultProcess;
    }

    /** Called after ActivityThread has installed the application; no app is cold-started here. */
    public static synchronized void start(Application application, String process) {
        if (!available() || started || application == null || process == null || process.isEmpty()) return;
        App owner = new App(application.getPackageName(), Process.myUid());
        try {
            String runningApk = application.getApplicationInfo().sourceDir;
            D2Installation vending = null;
            if (D2PeerIdentity.VENDING.equals(owner.packageName)) {
                vending = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
                if (!D2PeerIdentity.isRunningVending(vending, new Peer(owner.uid, Process.myPid()), process)
                        || !ownsRunningApk(vending, runningApk)) return;
            }
            D2Installation expected = vending;
            D2UnixSocket listener = D2UnixSocket.listen(D2SocketTransport.address(owner.uid, process));
            Thread acceptor = new Thread(() -> listen(listener, owner, process, runningApk, expected), "D2 accept");
            acceptor.setDaemon(true);
            acceptor.start();
            started = true;
        } catch (IOException | LinkageError denied) {
            AdapterLog.w(TAG, "D2 listener unavailable: " + denied);
        }
    }

    static synchronized boolean isListening() {
        return started;
    }

    private static void listen(D2UnixSocket listener, App owner, String process, String runningApk,
            D2Installation expected) {
        Semaphore sessions = new Semaphore(MAX_SERVER_SESSIONS);
        ThreadPoolExecutor handshakes = new ThreadPoolExecutor(4, 4, 0, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(8), task -> {
                    Thread worker = new Thread(task, "D2 authenticate");
                    worker.setDaemon(true);
                    return worker;
                });
        // Each admitted session has a publication worker if needed. Waiting
        // for application callbacks cannot block a ready handshake or its checks.
        ThreadPoolExecutor publications = new ThreadPoolExecutor(
                MAX_SERVER_SESSIONS, MAX_SERVER_SESSIONS, 10, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(MAX_SERVER_SESSIONS), task -> {
                    Thread worker = new Thread(task, "D2 publish service");
                    worker.setDaemon(true);
                    return worker;
                });
        publications.allowCoreThreadTimeOut(true);
        try (D2UnixSocket bound = listener) {
            D2Installation installed = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
            if (!ownsRunningApk(installed, runningApk) || (expected != null && !expected.equals(installed))) {
                throw new IOException("D2 listener cannot prove its installed APK generation");
            }
            D2SocketTransport.Services services = new RuntimeServices(owner, process, installed);
            for (;;) {
                D2UnixSocket accepted = bound.accept();
                if (!sessions.tryAcquire()) {
                    accepted.close();
                    continue;
                }
                long deadline = D2UnixSocket.handshakeDeadline();
                AtomicBoolean released = new AtomicBoolean();
                Runnable release = () -> {
                    if (released.compareAndSet(false, true)) sessions.release();
                };
                try {
                    handshakes.execute(() -> {
                        boolean active = false;
                        try {
                            D2SocketTransport.accept(accepted, owner, process, services,
                                    deadline, release, publications);
                            active = true;
                        } catch (IOException | RuntimeException failed) {
                            // The handshake did not transfer the admission slot.
                        } finally {
                            if (!active) {
                                accepted.close();
                                release.run();
                            }
                        }
                    });
                } catch (RejectedExecutionException busy) {
                    accepted.close();
                    release.run();
                }
            }
        } catch (IOException failed) {
            AdapterLog.w(TAG, "D2 listener ended: " + failed);
        } finally {
            handshakes.shutdown();
            publications.shutdown();
            synchronized (D2RemoteServiceBindings.class) {
                started = false;
            }
        }
    }

    private static boolean ownsRunningApk(D2Installation installed, String sourceDir)
            throws IOException {
        if (installed == null || sourceDir == null) return false;
        File source = new File(sourceDir).getCanonicalFile();
        if (!source.isFile()) return false;
        File code = new File(installed.codePath()).getCanonicalFile();
        return code.equals(source) || (code.isDirectory() && code.equals(source.getParentFile()));
    }

    private static final class RuntimeServices implements D2SocketTransport.EarlyServices {
        private final App owner;
        private final String process;
        private final D2Installation runningInstall;
        private final int user = UserHandle.getUserId(Process.myUid());

        RuntimeServices(App owner, String process, D2Installation runningInstall) {
            this.owner = owner;
            this.process = process;
            this.runningInstall = runningInstall;
        }

        private void requireCurrentOwner() throws IOException {
            D2Installation current = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
            if (current == null) throw new IOException("D2 endpoint installation unverified");
            if (!runningInstall.equals(current)) {
                throw new SecurityException("D2 endpoint installation changed");
            }
        }

        @Override
        public D2SocketTransport.Caller authenticate(D2UnixSocket socket, Peer peer, String name)
                throws IOException {
            D2PeerIdentity.Proof proof = D2PeerIdentity.authenticate(socket, peer, name, null);
            if (proof == null) throw new IOException("D2 caller process or installation unverified");
            D2Installation installed = proof.installation();
            return new D2SocketTransport.Caller() {
                private List<D2PermissionPackage> licensingCatalogue;

                @Override
                public App app() { return new App(installed.bundle(), installed.uid()); }

                @Override
                public D2OperationPermission.Caller operationCaller() {
                    return D2PeerIdentity.operationCaller(socket, peer, proof);
                }

                @Override
                public D2ServiceRouter.PermissionCheck permissions(Target target) {
                    return (uid, pid, permission) -> uid == peer.uid && pid == peer.pid
                            && D2PeerIdentity.granted(proof, target, permission,
                                    catalogue -> licensingCatalogue = catalogue);
                }

                @Override
                public void validateBindPermission(Target target) throws IOException {
                    if (peer.uid == target.owner.uid || !D2PeerIdentity.isLicensingTarget(target)) return;
                    if (licensingCatalogue == null
                            || !licensingCatalogue.equals(PackageManagerAdapter.d2PermissionPackages())) {
                        throw new IOException("D2 licensing catalogue changed before service dispatch");
                    }
                }

                @Override
                public void validate() throws IOException {
                    if (!D2PeerIdentity.stillCurrent(socket, peer, installed, null)) {
                        throw new IOException("D2 caller identity no longer verified");
                    }
                }
            };
        }

        private ServiceInfo serviceInfo(ComponentName component) {
            if (component == null || !owner.packageName.equals(component.getPackageName())) return null;
            try {
                return ActivityThread.getPackageManager().getServiceInfo(component, 0, user);
            } catch (RemoteException e) {
                return null;
            }
        }

        @Override
        public Target endpoint(Kind kind, String name) throws IOException {
            requireCurrentOwner();
            if (kind != Kind.SERVICE) {
                D2AndroidHandleTransport.Published endpoint = D2AndroidHandleTransport.runtime().lookup(kind, name);
                return endpoint == null ? null : endpoint.target;
            }
            ComponentName component = ComponentName.unflattenFromString(name);
            if (component == null || !owner.packageName.equals(component.getPackageName())) return null;
            PackageParser.Package manifest = AndroidPackageResolver.d2ReadInstalledManifest(runningInstall);
            if (manifest == null) throw new IOException("D2 service manifest unverified");
            for (PackageParser.Service service : manifest.services) {
                if (!component.getClassName().equals(service.className)) continue;
                ServiceInfo declared = service.info;
                if (!runsInHost(declared)) {
                    throw new SecurityException("D2 cannot host isolated or external services");
                }
                if (!isEnabled(declared)) throw new IOException("D2 service is disabled");
                // The parsed manifest determines admission. The runtime ServiceInfo carries
                // installed application paths and must agree with that manifest.
                ServiceInfo runtime = serviceInfo(component);
                if (runtime == null) throw new IOException("D2 runtime service metadata unavailable");
                Target current = target(component, runtime);
                if (current == null || !runsInHost(runtime) || current.owner.uid != owner.uid
                        || !process.equals(current.process) || !process.equals(processName(declared))
                        || current.exported != declared.exported
                        || !Objects.equals(current.permission, declared.permission)) {
                    throw new SecurityException("D2 runtime service differs from installed manifest");
                }
                return current;
            }
            throw new IOException("D2 service is not declared");
        }

        @Override
        public D2Channel.Dispatcher bind(Kind kind, Target authorized,
                D2SocketTransport.Caller caller, Peer peer,
                String action, long deadline, Consumer<Runnable> onFailure) throws IOException {
            if (kind == Kind.SERVICE) {
                return beginServiceBind(authorized, caller, action, deadline, onFailure, null).await(deadline);
            }
            D2AndroidHandleTransport.Published endpoint = D2AndroidHandleTransport.runtime()
                    .lookup(kind, authorized.component);
            if (endpoint == null) throw new IOException("D2 endpoint retired");
            requireCurrentOwner();
            return endpoint.bind(authorized, caller, peer, action, deadline, onFailure);
        }

        @Override
        public D2SocketTransport.Publication beginServiceBind(Target authorized,
                D2SocketTransport.Caller caller, String action, long deadline,
                Consumer<Runnable> onFailure, D2UnixSocket socket) throws IOException {
            ComponentName name = ComponentName.unflattenFromString(authorized.component);
            ServiceInfo info = serviceInfo(name);
            if (info == null || !isEnabled(info)) {
                throw new IOException("D2 runtime service unavailable");
            }
            Target current = target(name, info);
            if (current == null || !runsInHost(info)
                    || current.owner.uid != owner.uid || !process.equals(current.process)
                    || current.exported != authorized.exported
                    || !Objects.equals(current.permission, authorized.permission)) {
                throw new SecurityException("Service changed during D2 admission");
            }
            Intent targetIntent = new Intent().setComponent(name);
            if (!action.isEmpty()) targetIntent.setAction(action);
            ServerConnection connection = new ServerConnection();
            Runnable cleanup = () -> {
                for (int id : ServiceConnectionRegistry.getInstance().unregisterConnections(connection)) {
                    LocalServiceManager.getInstance().unbindLocalService(id);
                }
            };
            onFailure.accept(cleanup);
            LocalServiceManager manager = LocalServiceManager.getInstance();
            requireCurrentOwner();
            caller.validate();
            synchronized (manager) {
                D2UnixSocket.remainingMillis(deadline);
                if (!isEnabled(info)) throw new IOException("D2 service was disabled");
                caller.validateBindPermission(authorized);
                D2UnixSocket.remainingMillis(deadline);
                if (manager.bindLocalService(targetIntent, connection, name, info) <= 0) {
                    throw new IOException("D2 service bind was not accepted");
                }
            }
            return publicationDeadline -> {
                try {
                    connection.awaitPublication(socket, publicationDeadline);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IOException("D2 service bind interrupted", e);
                }
                if (connection.binder == null) throw new D2SocketTransport.NullBinding();
                return new D2BinderSession(connection.binder, cleanup, caller.operationCaller(),
                        authorized.owner.packageName);
            };
        }

        @Override
        public void validatePublication() throws IOException {
            requireCurrentOwner();
        }
    }

    private static final class ServerConnection extends IServiceConnection.Stub {
        final CountDownLatch ready = new CountDownLatch(1);
        IBinder binder;
        boolean dead;

        void awaitPublication(D2UnixSocket socket, long deadline)
                throws IOException, InterruptedException {
            // Do not read from the socket here. The client waits for the final ACK
            // before sending any frame, so input readiness means EOF or invalid input.
            do {
                if (socket != null) socket.requireIdlePeer();
            } while (!ready.await(Math.min(100, D2UnixSocket.remainingMillis(deadline)),
                    TimeUnit.MILLISECONDS));
            if (socket != null) socket.requireIdlePeer();
            if (dead) throw new IOException("D2 service binding did not complete");
        }

        @Override
        public void connected(ComponentName component, IBinder service, IBinderSession session, boolean dead) {
            this.dead = dead;
            binder = service;
            ready.countDown();
        }
    }
}
