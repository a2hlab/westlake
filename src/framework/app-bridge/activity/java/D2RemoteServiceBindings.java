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
    static final int MAX_SERVER_SESSIONS = 64;
    static final int MAX_SESSIONS_PER_UID = 16;
    static final int MAX_HANDSHAKES_PER_UID = 4;
    static final int HANDSHAKE_QUEUE_CAPACITY = 16;
    static final int PUBLICATION_WORKERS = 16;
    static final long IDLE_RECLAIM_NANOS = TimeUnit.SECONDS.toNanos(30);
    private static int clientBinds;
    private static boolean started;
    private static D2UnixSocket activeListener;
    private static Object activeListenerIdentity;
    private static boolean stopping;
    private static final java.util.concurrent.locks.ReentrantLock START_LOCK =
            new java.util.concurrent.locks.ReentrantLock();
    private static final java.util.Set<D2UnixSocket> PENDING_HANDSHAKES = new java.util.HashSet<>();
    private static boolean reportedUnavailable;

    private D2RemoteServiceBindings() {}

    /** Retire this process's listener admission before its last process-exit callback. */
    public static void stop() {
        D2UnixSocket listener;
        D2UnixSocket[] pending;
        synchronized (D2RemoteServiceBindings.class) {
            stopping = true;
            started = false;
            listener = activeListener;
            pending = PENDING_HANDSHAKES.toArray(new D2UnixSocket[0]);
        }
        for (D2UnixSocket socket : pending) socket.close();
        if (listener != null && !listener.closeListenerAndAwait()) {
            throw new IllegalStateException("D2 listener descriptor shutdown unverified");
        }
        synchronized (D2RemoteServiceBindings.class) {
            if (activeListener == listener) { activeListener = null; activeListenerIdentity = null; }
        }
    }

    private static synchronized void requireActiveListener(D2UnixSocket listener) throws IOException {
        if (stopping || !started || activeListener != listener) {
            throw new IOException("D2 listener retired");
        }
    }

    private static synchronized void trackAccepted(D2UnixSocket listener, D2UnixSocket accepted)
            throws IOException {
        requireActiveListener(listener);
        PENDING_HANDSHAKES.add(accepted);
    }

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
                    private final D2GmsColdstart.Rebind rebind = new D2GmsColdstart.Rebind();

                    @Override
                    public Binding<IBinder> open() throws IOException {
                        try (D2ReconnectingBinding.Pending<IBinder> pending = begin()) {
                            return pending.finish();
                        }
                    }

                    @Override
                    public D2ReconnectingBinding.Pending<IBinder> begin() throws IOException {
                        return begin(D2UnixSocket.handshakeDeadline());
                    }

                    @Override
                    public D2ReconnectingBinding.Pending<IBinder> begin(long deadline) throws IOException {
                        return D2AndroidHandleTransport.runtime().begin(
                                app, Kind.SERVICE, service, action, deadline, rebind);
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
        return D2ServiceRouter.hostProcess(GmsD2Feature.enabled(), info.packageName, declaredProcess(info));
    }

    /**
     * Under D2, an in-process bind refuses what the D2 route would have refused for the same request:
     * -1 for an external-service flag on a service that is not external; 0, for a service whose declared
     * process D2 hosts here (a GMS Chimera label, which took the D2 route before PR-M1-a), for a bind
     * without BIND_AUTO_CREATE, a named instance or a bind for another user (D2 serves none); 1 to proceed.
     */
    static int localBindRefusal(long flags, ServiceInfo info, String instance, int user) {
        if (rejectsExternalFlag(flags, info)) return -1;
        if (info != null && info.applicationInfo != null && !declaredProcess(info).equals(processName(info))
                && ((flags & Context.BIND_AUTO_CREATE) == 0
                        || instance != null
                        || (user != UserHandle.USER_SYSTEM && user != UserHandle.getUserId(Process.myUid())))) {
            return 0;
        }
        return 1;
    }

    /** A bind that asks for an external service of a service that is not one (AOSP refuses it). */
    static boolean rejectsExternalFlag(long flags, ServiceInfo info) {
        return (flags & (Context.BIND_EXTERNAL_SERVICE_LONG
                | Integer.toUnsignedLong(Context.BIND_EXTERNAL_SERVICE))) != 0
                && info != null && (info.flags & ServiceInfo.FLAG_EXTERNAL_SERVICE) == 0;
    }

    private static String declaredProcess(ServiceInfo info) {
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
        if (rejectsExternalFlag(flags, resolved.serviceInfo)) {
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

    /** Called after ActivityThread has installed the application (or early during attachBaseContext). */
    public static void start(Application application, String process) {
        startAndGetListenerIdentity(application, process);
    }

    /** Return the opaque identity of this startup result, without a later state re-read. */
    public static Object startAndGetListenerIdentity(Application application, String process) {
        if (!available() || process == null || process.isEmpty()) return null;
        synchronized (D2RemoteServiceBindings.class) {
            if (started || stopping) return stopping ? null : activeListenerIdentity;
        }
        String pkg = application != null ? application.getPackageName() : ActivityThread.currentPackageName();
        if (pkg == null || pkg.isEmpty()) return null;
        String runningApk = null;
        if (application != null && application.getApplicationInfo() != null) {
            runningApk = application.getApplicationInfo().sourceDir;
        }
        if ((runningApk == null || runningApk.isEmpty()) && !D2PeerIdentity.VENDING.equals(pkg)) {
            D2Installation inst = PackageManagerAdapter.d2Installation(Process.myUid(), pkg);
            if (inst != null && inst.codePath() != null) {
                File code = new File(inst.codePath());
                File base = code.isDirectory() ? new File(code, "base.apk") : code;
                runningApk = base.getAbsolutePath();
            }
        }
        if (runningApk == null || runningApk.isEmpty()) return null;
        try {
            if (!START_LOCK.tryLock(500, TimeUnit.MILLISECONDS)) return null;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return null;
        }
        try {
            return startLocked(pkg, process, runningApk);
        } finally {
            START_LOCK.unlock();
        }
    }

    private static Object startLocked(String pkg, String process, String runningApk) {
        synchronized (D2RemoteServiceBindings.class) {
            if (activeListener != null && activeListener.descriptorClosed()) {
                activeListener = null;
                activeListenerIdentity = null;
                started = false;
            }
            if (started || stopping || activeListener != null) return stopping ? null : activeListenerIdentity;
        }
        App owner = new App(pkg, Process.myUid());
        D2UnixSocket[] acquired = new D2UnixSocket[1];
        Object[] identity = new Object[1];
        boolean handedOff = false;
        try {
            D2Installation vending = null;
            if (D2PeerIdentity.VENDING.equals(owner.packageName)) {
                vending = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
                if (!D2PeerIdentity.isRunningVending(vending, new Peer(owner.uid, Process.myPid()), process)
                        || !ownsRunningApk(vending, runningApk)) return null;
            }
            final D2Installation expected = vending;
            D2UnixSocket listener = D2ListenerRetry.listen(
                    D2SocketTransport.address(owner.uid, process),
                    incumbent -> D2ListenerOwner.require(incumbent, pkg, process,
                            owner.uid, Process.myPid()), () -> {
                        synchronized (D2RemoteServiceBindings.class) {
                            if (stopping) throw new IOException("D2 listener retired before bind");
                            D2UnixSocket bound = D2UnixSocket.listen(D2SocketTransport.address(owner.uid, process));
                            activeListener = bound;
                            activeListenerIdentity = new Object();
                            identity[0] = activeListenerIdentity;
                            acquired[0] = bound;
                            return bound;
                        }
                    });
            final String apkPath = runningApk;
            try {
                Thread acceptor = new Thread(() -> listen(listener, owner, process, apkPath, expected), "D2 accept");
                acceptor.setDaemon(true);
                synchronized (D2RemoteServiceBindings.class) {
                    if (stopping) throw new IOException("D2 listener retired before acceptor launch");
                    started = true;
                }
                acceptor.start();
                handedOff = true;
                return identity[0];
            } catch (RuntimeException | Error failed) {
                listener.close();
                throw failed;
            }
        } catch (IOException | LinkageError denied) {
            AdapterLog.w(TAG, "D2 listener unavailable: " + denied);
            return null;
        } finally {
            if (!handedOff && acquired[0] != null) {
                acquired[0].close();
                synchronized (D2RemoteServiceBindings.class) {
                    if (activeListener == acquired[0]) {
                        activeListener = null;
                        activeListenerIdentity = null;
                        started = false;
                    }
                }
            }
        }
    }

    public static synchronized boolean isListening() {
        return started;
    }

    public static synchronized boolean isCurrentListener(Object identity) {
        return identity != null && !stopping && started && activeListenerIdentity == identity
                && activeListener != null && !activeListener.descriptorClosed();
    }

    /**
     * Bounded server session pool keyed strictly by kernel SO_PEERCRED.uid, with per-UID active
     * session cap, per-UID in-flight handshake cap, atomic idempotent release, and idle/dead
     * channel reclamation. Prevents any single client UID from exhausting the global pool or
     * handshake queue while supporting multiple concurrent Google apps.
     */
    static final class ServerSessionPool {
        static final class Slot {
            final int peerUid;
            volatile D2Channel channel;
            final AtomicBoolean released = new AtomicBoolean();
            final AtomicBoolean handshakeDone = new AtomicBoolean();
            boolean activeRemoved;

            Slot(int peerUid) {
                this.peerUid = peerUid;
            }
        }

        private final int maxTotal;
        private final int maxPerUid;
        private final int maxHandshakesPerUid;
        private final long idleReclaimNanos;
        private final java.util.List<Slot> active = new java.util.ArrayList<>();
        private final Map<Integer, Integer> inFlightHandshakes = new HashMap<>();

        ServerSessionPool() {
            this(MAX_SERVER_SESSIONS, MAX_SESSIONS_PER_UID, MAX_HANDSHAKES_PER_UID, IDLE_RECLAIM_NANOS);
        }

        ServerSessionPool(int maxTotal, int maxPerUid, int maxHandshakesPerUid, long idleReclaimNanos) {
            if (maxTotal <= 0 || maxPerUid <= 0 || maxHandshakesPerUid <= 0 || maxPerUid > maxTotal) {
                throw new IllegalArgumentException("Invalid ServerSessionPool bounds");
            }
            this.maxTotal = maxTotal;
            this.maxPerUid = maxPerUid;
            this.maxHandshakesPerUid = maxHandshakesPerUid;
            this.idleReclaimNanos = idleReclaimNanos;
        }

        Slot tryAcquire(int peerUid) {
            return tryAcquire(peerUid, System.nanoTime());
        }

        Slot tryAcquire(int peerUid, long nowNanos) {
            java.util.List<D2Channel> toClose = null;
            Slot admitted;
            try {
                synchronized (active) {
                    // 1. Reap dead/closed channels first.
                    java.util.Iterator<Slot> it = active.iterator();
                    while (it.hasNext()) {
                        Slot s = it.next();
                        D2Channel ch = s.channel;
                        if (s.released.get() || (ch != null && !ch.isAlive())) {
                            s.released.set(true);
                            s.activeRemoved = true;
                            it.remove();
                        }
                    }
                    // 2. Enforce per-UID concurrent handshake cap (prevents slow-handshake queue starvation).
                    int uidHandshakes = inFlightHandshakes.getOrDefault(peerUid, 0);
                    if (uidHandshakes >= maxHandshakesPerUid) {
                        return null;
                    }
                    int uidCount = 0;
                    for (Slot s : active) {
                        if (s.peerUid == peerUid) uidCount++;
                    }
                    // 3. Enforce per-UID active session quota; reclaim oldest idle channel of same UID first.
                    if (uidCount >= maxPerUid) {
                        Slot victim = claimOldestIdleLocked(peerUid, nowNanos);
                        if (victim == null) return null;
                        victim.released.set(true);
                        victim.activeRemoved = true;
                        active.remove(victim);
                        if (toClose == null) toClose = new java.util.ArrayList<>(2);
                        toClose.add(victim.channel);
                    }
                    // 4. Enforce global hard cap; reclaim oldest idle channel from the heaviest UID.
                    if (active.size() >= maxTotal) {
                        Slot victim = claimOldestIdleHeaviestUidLocked(nowNanos);
                        if (victim == null) return null;
                        victim.released.set(true);
                        victim.activeRemoved = true;
                        active.remove(victim);
                        if (toClose == null) toClose = new java.util.ArrayList<>(2);
                        toClose.add(victim.channel);
                    }
                    admitted = new Slot(peerUid);
                    active.add(admitted);
                    inFlightHandshakes.put(peerUid, uidHandshakes + 1);
                }
            } finally {
                if (toClose != null) {
                    for (D2Channel ch : toClose) {
                        if (ch != null) {
                            try {
                                ch.close();
                            } catch (RuntimeException closeError) {
                                AdapterLog.w(TAG, "D2 evicted channel close failed: " + closeError);
                            }
                        }
                    }
                }
            }
            return admitted;
        }

        private Slot claimOldestIdleLocked(int uid, long nowNanos) {
            for (;;) {
                Slot oldest = null;
                long oldestAge = Long.MIN_VALUE;
                for (Slot s : active) {
                    if (s.peerUid != uid) continue;
                    D2Channel ch = s.channel;
                    if (ch != null && ch.isIdle(nowNanos, idleReclaimNanos)) {
                        long age = nowNanos - ch.lastActiveNanos();
                        if (oldest == null || age > oldestAge) {
                            oldestAge = age;
                            oldest = s;
                        }
                    }
                }
                if (oldest == null) return null;
                if (oldest.channel.claimIdleEviction(nowNanos, idleReclaimNanos)) return oldest;
            }
        }

        private Slot claimOldestIdleHeaviestUidLocked(long nowNanos) {
            Map<Integer, Integer> counts = new HashMap<>();
            for (Slot s : active) {
                counts.put(s.peerUid, counts.getOrDefault(s.peerUid, 0) + 1);
            }
            for (;;) {
                Slot best = null;
                int bestCount = -1;
                long bestAge = Long.MIN_VALUE;
                for (Slot s : active) {
                    D2Channel ch = s.channel;
                    if (ch == null || !ch.isIdle(nowNanos, idleReclaimNanos)) continue;
                    int c = counts.getOrDefault(s.peerUid, 0);
                    long age = nowNanos - ch.lastActiveNanos();
                    if (best == null || c > bestCount || (c == bestCount && age > bestAge)) {
                        bestCount = c;
                        bestAge = age;
                        best = s;
                    }
                }
                if (best == null) return null;
                if (best.channel.claimIdleEviction(nowNanos, idleReclaimNanos)) return best;
            }
        }

        void endHandshake(Slot slot) {
            if (slot == null) return;
            synchronized (active) {
                if (!slot.handshakeDone.compareAndSet(false, true)) return;
                int cur = inFlightHandshakes.getOrDefault(slot.peerUid, 0);
                if (cur <= 1) {
                    inFlightHandshakes.remove(slot.peerUid);
                } else {
                    inFlightHandshakes.put(slot.peerUid, cur - 1);
                }
            }
        }

        void attach(Slot slot, D2Channel channel) {
            boolean alreadyReleased;
            synchronized (active) {
                slot.channel = channel;
                alreadyReleased = slot.released.get();
            }
            if (alreadyReleased && channel != null) {
                try {
                    channel.close();
                } catch (RuntimeException closeError) {
                    AdapterLog.w(TAG, "D2 late-attached channel close failed: " + closeError);
                }
            }
        }

        void release(Slot slot) {
            if (slot == null) return;
            synchronized (active) {
                endHandshake(slot);
                if (!slot.released.compareAndSet(false, true)) return;
                if (!slot.activeRemoved) {
                    slot.activeRemoved = true;
                    active.remove(slot);
                }
            }
        }

        int totalActive() {
            synchronized (active) {
                return active.size();
            }
        }

        int activeForUid(int peerUid) {
            synchronized (active) {
                int n = 0;
                for (Slot s : active) {
                    if (s.peerUid == peerUid) n++;
                }
                return n;
            }
        }

        int attachedForUid(int peerUid) {
            synchronized (active) {
                int n = 0;
                for (Slot s : active) {
                    if (s.peerUid == peerUid && s.channel != null) n++;
                }
                return n;
            }
        }

        int inFlightHandshakesForUid(int peerUid) {
            synchronized (active) {
                return inFlightHandshakes.getOrDefault(peerUid, 0);
            }
        }

        String stats(int peerUid) {
            synchronized (active) {
                int uidCount = 0;
                for (Slot s : active) {
                    if (s.peerUid == peerUid) uidCount++;
                }
                int hs = inFlightHandshakes.getOrDefault(peerUid, 0);
                return "uid=" + peerUid + " uidSessions=" + uidCount + "/" + maxPerUid
                        + " uidHandshakes=" + hs + "/" + maxHandshakesPerUid
                        + " total=" + active.size() + "/" + maxTotal;
            }
        }
    }

    private static void listen(D2UnixSocket listener, App owner, String process, String runningApk,
            D2Installation expected) {
        ServerSessionPool sessions = new ServerSessionPool();
        ThreadPoolExecutor handshakes = new ThreadPoolExecutor(8, 8, 10, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(HANDSHAKE_QUEUE_CAPACITY), task -> {
                    Thread worker = new Thread(task, "D2 authenticate");
                    worker.setDaemon(true);
                    return worker;
                });
        handshakes.allowCoreThreadTimeOut(true);
        // Dedicated publication worker bound with queue capacity equal to MAX_SERVER_SESSIONS
        // (PUBLICATION_WORKERS + queueCapacity >= MAX_SERVER_SESSIONS) so publication work
        // cannot starve handshakes or scale idle/peak worker threads 4x.
        ThreadPoolExecutor publications = new ThreadPoolExecutor(
                PUBLICATION_WORKERS, PUBLICATION_WORKERS, 10, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(MAX_SERVER_SESSIONS), task -> {
                    Thread worker = new Thread(task, "D2 publish service");
                    worker.setDaemon(true);
                    return worker;
                });
        publications.allowCoreThreadTimeOut(true);
        final long quotaLogIntervalNanos = TimeUnit.SECONDS.toNanos(5);
        long lastQuotaLogNanos = System.nanoTime() - quotaLogIntervalNanos;
        try (D2UnixSocket bound = listener) {
            D2Installation installed = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
            if (!ownsRunningApk(installed, runningApk) || (expected != null && !expected.equals(installed))) {
                throw new IOException("D2 listener cannot prove its installed APK generation");
            }
            D2SocketTransport.Services services = new RuntimeServices(owner, process, installed, listener);
            for (;;) {
                D2UnixSocket accepted = bound.accept();
                try {
                    trackAccepted(listener, accepted);
                } catch (IOException retired) {
                    accepted.close();
                    break;
                }
                int peerUid;
                try {
                    peerUid = accepted.peer().uid;
                } catch (IOException | RuntimeException | LinkageError unreadable) {
                    accepted.close();
                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }
                    continue;
                }
                ServerSessionPool.Slot slot = sessions.tryAcquire(peerUid);
                if (slot == null) {
                    long now = System.nanoTime();
                    if (now - lastQuotaLogNanos >= quotaLogIntervalNanos) {
                        lastQuotaLogNanos = now;
                        AdapterLog.w(TAG, "D2 server session quota full (" + owner.packageName + "): "
                                + sessions.stats(peerUid));
                    }
                    accepted.close();
                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }
                    continue;
                }
                long deadline = D2UnixSocket.handshakeDeadline();
                Runnable release = retireAccepted(accepted, () -> sessions.release(slot));
                try {
                    handshakes.execute(() -> dispatchAccepted(listener, accepted, owner, process, services,
                            deadline, release, publications, sessions, slot));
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
                if (activeListener == listener) {
                    if (listener.descriptorClosed()) { activeListener = null; activeListenerIdentity = null; }
                    started = false;
                }
            }
        }
    }

    private static Runnable retireAccepted(D2UnixSocket accepted, Runnable releaseQuota) {
        AtomicBoolean released = new AtomicBoolean();
        return () -> {
            if (released.compareAndSet(false, true)) {
                try {
                    releaseQuota.run();
                } finally {
                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }
                }
            }
        };
    }

    private static void dispatchAccepted(D2UnixSocket listener, D2UnixSocket accepted,
            App owner, String process, D2SocketTransport.Services services, long deadline,
            Runnable release, java.util.concurrent.Executor publications,
            ServerSessionPool sessions, ServerSessionPool.Slot slot) {
        boolean handedOff = false;
        try {
            acceptOnListener(listener, accepted, owner, process, services, deadline, release,
                    publications, sessions == null ? null : channel -> sessions.attach(slot, channel));
            handedOff = true;
        } catch (IOException | RuntimeException failed) {
            AdapterLog.w(TAG, "D2 server handshake failed (" + owner.packageName + "): " + failed);
        } finally {
            if (sessions != null) sessions.endHandshake(slot);
            if (!handedOff) {
                accepted.close();
                release.run();
            }
        }
    }

    private static void acceptOnListener(D2UnixSocket listener, D2UnixSocket accepted,
            App owner, String process, D2SocketTransport.Services services, long deadline,
            Runnable release, java.util.concurrent.Executor publications,
            Consumer<D2Channel> onActivated) throws IOException {
        if (GmsD2Feature.enabled() && StackWalker.getInstance(
                StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass() != D2RemoteServiceBindings.class) {
            throw new SecurityException("D2 accept requires the framework listener");
        }
        requireActiveListener(listener);
        D2SocketTransport.accept(accepted, owner, process, services, deadline, release,
                publications, onActivated);
    }

    private static void requireBeforeLocalBind(D2UnixSocket listener, D2UnixSocket socket, long deadline)
            throws IOException {
        D2UnixSocket.remainingMillis(deadline);
        requireActiveListener(listener);
        if (socket != null) socket.requireOpen();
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
        private final D2UnixSocket listener;
        private final int user = UserHandle.getUserId(Process.myUid());

        RuntimeServices(App owner, String process, D2Installation runningInstall, D2UnixSocket listener) {
            this.owner = owner;
            this.process = process;
            this.runningInstall = runningInstall;
            this.listener = listener;
        }

        private void requireCurrentOwner() throws IOException {
            requireActiveListener(listener);
            D2Installation current = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
            if (current == null) throw new IOException("D2 endpoint installation unverified");
            if (!runningInstall.equals(current)) {
                throw new SecurityException("D2 endpoint installation changed");
            }
            requireActiveListener(listener);
        }

        @Override
        public D2SocketTransport.Caller authenticate(D2UnixSocket socket, Peer peer, String name)
                throws IOException {
            requireCurrentOwner();
            D2PeerIdentity.Proof proof = D2PeerIdentity.authenticate(socket, peer, name, null);
            requireCurrentOwner();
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
                    requireCurrentOwner();
                    if (!D2PeerIdentity.stillCurrent(socket, peer, installed, null)) {
                        throw new IOException("D2 caller identity no longer verified");
                    }
                    requireCurrentOwner();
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
                requireBeforeLocalBind(listener, socket, deadline);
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
                return new D2BinderSession(connection.binder, cleanup, caller, authorized.owner.packageName);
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
