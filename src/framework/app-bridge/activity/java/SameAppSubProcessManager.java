/*
 * SameAppSubProcessManager.java
 *
 * Manages true multi-process same-APK execution (e.g. com.tencent.mm <->
 * com.tencent.mm:push) with full cross-process Android Binder IPC over
 * kernel-authenticated 1-shot abstract Unix sockets.
 *
 * Design invariants:
 *   1. Strict fail-closed admission: ONLY same-package, same-UID, non-isolated,
 *      non-external, non-nativeService, enabled components whose declared
 *      process differs from the current process are admitted. When GmsD2Feature
 *      is enabled, GMS/GSF remain single-process on GMS D2, while Vending's own
 *      same-APK sub-processes (:background, :quick_launch, etc.) are admitted
 *      because D2ServiceRouter deliberately keeps them separate from main.
 *   2. Zero orphan / zero zombie processes: child arms PR_SET_PDEATHSIG(SIGTERM)
 *      + getppid() race check + channel EOF -> Runtime.halt(0); parent runs a
 *      waitpid() reaper daemon per child.
 *   3. 1-shot abstract Unix socket + strict SO_PEERCRED (uid == myUid &&
 *      pid == expectedPid) on both sides; listener closes immediately after
 *      accepting the spawned child.
 *   4. Bidirectional support: parent -> child AND child -> parent (and child ->
 *      sibling routed via parent HostControl) for services, ContentProviders,
 *      and ActivityManager.getRunningAppProcesses().
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityThread;
import android.app.Application;
import android.app.ContentProviderHolder;
import android.app.IBinderSession;
import android.app.IServiceConnection;
import android.content.ComponentName;
import android.content.ContentProviderClient;
import android.content.ContentProviderNative;
import android.content.Context;
import android.content.IContentProvider;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ProviderInfo;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.contentprovider.ContentProviderRegistry;
import adapter.core.AdapterLog;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.ComponentEnabledPolicy;

import java.io.IOException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

public final class SameAppSubProcessManager {
    private static final String TAG = "OH_SameAppSubProc";

    static final int MAX_CHILD_PROCESSES = 8;
    private static final long SPAWN_HANDSHAKE_MS = 30_000L;
    private static final long SERVICE_BIND_TIMEOUT_MS = 30_000L;
    private static final int SIGTERM = 15;
    private static final int SIGKILL = 9;
    private static final int MAX_PROCESS_NAME_LEN = 128;

    private static final String CTRL_DESCRIPTOR = "adapter.activity.ISameAppSubProcessControl";
    private static final int CTRL_HELLO = IBinder.FIRST_CALL_TRANSACTION + 0;
    private static final int CTRL_START_SERVICE = IBinder.FIRST_CALL_TRANSACTION + 1;
    private static final int CTRL_STOP_SERVICE = IBinder.FIRST_CALL_TRANSACTION + 2;
    private static final int CTRL_BIND_SERVICE = IBinder.FIRST_CALL_TRANSACTION + 3;
    private static final int CTRL_UNBIND_SERVICE = IBinder.FIRST_CALL_TRANSACTION + 4;
    private static final int CTRL_ACQUIRE_PROVIDER = IBinder.FIRST_CALL_TRANSACTION + 5;
    private static final int CTRL_LIST_PROCESSES = IBinder.FIRST_CALL_TRANSACTION + 6;
    private static final int CTRL_DELIVER_BROADCAST = IBinder.FIRST_CALL_TRANSACTION + 7;
    private static final int CTRL_START_ACTIVITY = IBinder.FIRST_CALL_TRANSACTION + 8;

    private static volatile java.util.function.Consumer<Intent> sBroadcastDeliverer;
    private static volatile java.util.function.Consumer<Intent> sMainActivityStarter;

    public static void setBroadcastDeliverer(java.util.function.Consumer<Intent> deliverer) {
        sBroadcastDeliverer = deliverer;
    }

    public static void setMainActivityStarter(java.util.function.Consumer<Intent> starter) {
        sMainActivityStarter = starter;
    }

    private static final int BIND_STATUS_FAILED = 0;
    private static final int BIND_STATUS_OK = 1;
    private static final int BIND_STATUS_NULL = 2;

    private static final IBinder NULL_BINDER_SENTINEL = new Binder();

    private static final String APP_PROCESS_BINARY = "/system/android/bin/app_process64";
    private static final String BOOT_IMAGE_ARG = "-Ximage:/system/android/framework/boot.art";
    private static final String CMD_DIR_ARG = "/system/android/bin";
    private static final String MAIN_CLASS = "adapter.activity.SameAppSubProcessMain";

    private static final SecureRandom RANDOM = new SecureRandom();

    // ---- Native process primitives (same_app_subprocess_jni.cpp) ----
    static native int nativeSpawnSubProcess(String binary, String[] argv, String[] extraEnv)
            throws IOException;
    static native int nativeWaitPid(int pid, boolean noHang);
    static native int nativeKillProcess(int pid, int sig);
    static native boolean nativeInitChildProcess(String processName, int expectedParentPid);

    // ---- Role & child-side state ----
    private static volatile boolean sIsSubProcess;
    private static volatile String sSubBundleName;
    private static volatile String sSubProcessName;
    private static volatile int sParentPid = -1;
    private static volatile String sParentProcessName;
    private static volatile SameAppBinderChannel sParentChannel;
    private static volatile IBinder sHostControlProxy;
    private static final CountDownLatch sChildHelloLatch = new CountDownLatch(1);
    private static volatile boolean sResolverInstalled;

    // ---- Parent-side state ----
    private static final Object sChildrenLock = new Object();
    private static final Map<String, ChildRecord> sChildren = new HashMap<>();
    private static final java.util.Set<String> sStartingChildren = new java.util.HashSet<>();
    private static final Map<String, Object> sSpawnLocks = new HashMap<>();
    // r5m: Track every spawned child PID (including in-flight handshakes) and
    // pending accept listeners so terminateAllChildren() immediately SIGKILLs
    // even a pre-execve child stuck with SIGTERM masked before it can survive
    // as an orphan holding inherited SOCK_CLOEXEC D2 listener descriptors.
    private static volatile boolean sTerminating;
    private static final java.util.Set<Integer> sTrackedPids = ConcurrentHashMap.newKeySet();
    private static final java.util.Set<D2UnixSocket> sPendingListeners = ConcurrentHashMap.newKeySet();
    private static final ControlBinder sHostControlBinder = new ControlBinder(/*isHost=*/true);

    // ---- Shared client & hosted bind tracking ----
    private static final Object sClientBindsLock = new Object();
    private static final Map<IBinder, List<RemoteBindEntry>> sClientBinds = new HashMap<>();
    private static final AtomicInteger sNextRemoteBindId = new AtomicInteger(1);

    // Hosted local binds created on behalf of a peer process (remoteBindId -> IServiceConnection).
    private static final ConcurrentHashMap<Integer, IServiceConnection> sHostedBinds =
            new ConcurrentHashMap<>();

    // Background executor for non-blocking service start/bind dispatch.
    private static final ExecutorService sAsyncExecutor = Executors.newCachedThreadPool(r -> {
        Thread t = new Thread(r, "WL-SubProc-Op");
        t.setDaemon(true);
        return t;
    });

    // Dedicated non-expiring spawner thread for posix_spawn(): on Linux,
    // PR_SET_PDEATHSIG delivers SIGTERM when the *spawning thread* exits, not
    // when the parent process exits. Spawning from a cached thread pool causes
    // the kernel to SIGTERM every child ~60s later when the idle worker retires.
    private static final ExecutorService sSpawnExecutor = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "WL-SubProc-Spawner");
        t.setDaemon(true);
        return t;
    });

    private static final class ChildRecord {
        final String processName;
        final int pid;
        final SameAppBinderChannel channel;
        final IBinder controlProxy;
        final ExecutorService orderedQueue;
        volatile boolean alive = true;

        ChildRecord(String processName, int pid, SameAppBinderChannel channel, IBinder controlProxy) {
            this.processName = processName;
            this.pid = pid;
            this.channel = channel;
            this.controlProxy = controlProxy;
            this.orderedQueue = Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(r, "WL-SubProc-Q-" + pid);
                t.setDaemon(true);
                return t;
            });
        }
    }

    private static final class RemoteBindEntry {
        final int remoteBindId;
        final String targetProcess;
        final ComponentName component;
        final IServiceConnection caller;
        volatile boolean unbound;
        volatile boolean connectedDispatched;
        volatile SameAppBinderChannel linkedChannel;
        volatile Runnable deathCallback;

        RemoteBindEntry(int remoteBindId, String targetProcess, ComponentName component,
                IServiceConnection caller) {
            this.remoteBindId = remoteBindId;
            this.targetProcess = targetProcess;
            this.component = component;
            this.caller = caller;
        }
    }

    private SameAppSubProcessManager() {}

    // ------------------------------------------------------------------
    // Process role helpers
    // ------------------------------------------------------------------

    public static boolean isSubProcess() {
        return sIsSubProcess;
    }

    static String subProcessName() {
        return sSubProcessName;
    }

    static boolean initChildRuntime(String bundleName, String processName, int parentPid) {
        sIsSubProcess = true;
        sSubBundleName = bundleName;
        sSubProcessName = processName;
        sParentPid = parentPid;
        sParentProcessName = bundleName;
        ensureProviderResolverInstalled();
        try {
            return nativeInitChildProcess(processName, parentPid);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeInitChildProcess failed: " + t);
            return false;
        }
    }

    private static void ensureProviderResolverInstalled() {
        if (sResolverInstalled) return;
        sResolverInstalled = true;
        ContentProviderRegistry.setRemoteSameAppResolver(
                SameAppSubProcessManager::acquireRemoteProvider);
    }

    // ------------------------------------------------------------------
    // Strict fail-closed admission policy
    // ------------------------------------------------------------------

    static boolean isGmsSingleProcessPackage(String pkg) {
        return "com.google.android.gms".equals(pkg)
                || "com.google.android.gsf".equals(pkg);
    }

    static boolean isValidProcessName(String name) {
        if (name == null || name.isEmpty() || name.length() > MAX_PROCESS_NAME_LEN) return false;
        for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            boolean ok = (c >= 'a' && c <= 'z')
                    || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9')
                    || c == '.' || c == '_' || c == ':' || c == '-';
            if (!ok) return false;
        }
        return true;
    }

    static String declaredProcess(ServiceInfo info, String fallbackPkg) {
        if (info != null && info.processName != null && !info.processName.isEmpty()) {
            return info.processName;
        }
        if (info != null && info.applicationInfo != null
                && info.applicationInfo.processName != null
                && !info.applicationInfo.processName.isEmpty()) {
            return info.applicationInfo.processName;
        }
        return fallbackPkg;
    }

    /**
     * Pure fail-closed admission decision (unit-tested directly on host).
     *
     * @param activeChildCount current active child count (ignored if child already exists
     *                         or if this process is itself a sub-process).
     * @param childAlreadyExists true if {@code targetProcess} is already tracked live.
     */
    static boolean admits(
            String ownPackage,
            String currentProcess,
            int myUid,
            boolean gmsD2Enabled,
            ComponentName component,
            ServiceInfo serviceInfo,
            boolean isNativeService,
            long bindFlags,
            String instanceName,
            int userId,
            int activeChildCount,
            boolean childAlreadyExists) {
        if (ownPackage == null || ownPackage.isEmpty()) return false;
        if (currentProcess == null || currentProcess.isEmpty()) return false;
        // Never allow root (UID 0) or invalid UIDs to spawn app_process64 sub-processes.
        if (myUid <= 0) return false;
        if (component == null || serviceInfo == null || serviceInfo.applicationInfo == null) {
            return false;
        }
        // Strictly same-APK, same-UID.
        if (!ownPackage.equals(component.getPackageName())) return false;
        if (!ownPackage.equals(serviceInfo.packageName)) return false;
        if (serviceInfo.applicationInfo.uid != myUid) return false;

        // Refuse isolated, external, nativeService, and named-instance services.
        if ((serviceInfo.flags & (ServiceInfo.FLAG_ISOLATED_PROCESS
                | ServiceInfo.FLAG_EXTERNAL_SERVICE)) != 0) {
            return false;
        }
        if (isNativeService) return false;
        if (instanceName != null) return false;
        long externalBindMask = Context.BIND_EXTERNAL_SERVICE_LONG
                | Integer.toUnsignedLong(Context.BIND_EXTERNAL_SERVICE);
        if ((bindFlags & externalBindMask) != 0) return false;

        // Same user check (matches D2RemoteServiceBindings user semantics).
        if (userId != UserHandle.USER_SYSTEM
                && userId != UserHandle.USER_CURRENT
                && userId != UserHandle.getUserId(myUid)) {
            return false;
        }

        // Keep GMS and GSF single-process on the GMS D2 stack whenever D2 is enabled.
        // Play Store (com.android.vending) intentionally keeps :background / :quick_launch
        // separate from main in D2ServiceRouter (T148), so its own same-APK non-isolated
        // sub-processes are admitted here.
        if (gmsD2Enabled && isGmsSingleProcessPackage(ownPackage)) return false;

        // Service and application must be enabled.
        if (!serviceInfo.enabled || !serviceInfo.applicationInfo.enabled) return false;

        String targetProcess = declaredProcess(serviceInfo, ownPackage);
        if (!isValidProcessName(targetProcess)) return false;
        if (targetProcess.equals(currentProcess)) return false;

        if (!childAlreadyExists && activeChildCount >= MAX_CHILD_PROCESSES) {
            return false;
        }
        return true;
    }

    private static boolean runtimeAdmits(ComponentName component, ServiceInfo serviceInfo,
            long bindFlags, String instanceName, int userId) {
        String ownPkg = ownPackageName();
        String curProc = currentProcessName();
        int myUid = Process.myUid();
        boolean d2 = GmsD2Feature.enabled();
        boolean nativeSvc = serviceInfo != null && AndroidPackageResolver.isNativeService(serviceInfo);
        String targetProc = declaredProcess(serviceInfo, ownPkg);
        int activeCount;
        boolean exists;
        synchronized (sChildrenLock) {
            activeCount = sChildren.size();
            exists = sIsSubProcess || (targetProc != null && sChildren.containsKey(targetProc));
        }
        if (!admits(ownPkg, curProc, myUid, d2, component, serviceInfo, nativeSvc,
                bindFlags, instanceName, userId, activeCount, exists)) {
            return false;
        }
        if (!ComponentEnabledPolicy.isEnabled(serviceInfo.applicationInfo.enabled,
                serviceInfo.enabled,
                ComponentEnabledPolicy.key(serviceInfo.packageName, serviceInfo.name), 0)) {
            return false;
        }
        try {
            return D2ParcelCodec.available();
        } catch (LinkageError missing) {
            AdapterLog.w(TAG, "D2ParcelCodec ABI unavailable; cannot route same-app sub-process");
            return false;
        }
    }

    // ------------------------------------------------------------------
    // Public entry points called from ActivityManagerAdapter
    // ------------------------------------------------------------------

    public static ComponentName tryStartRemoteService(Intent service,
            ServiceTargetClassifier.Target target, int userId) {
        if (service == null || target == null || target.component == null || target.serviceInfo == null) {
            return null;
        }
        if (!runtimeAdmits(target.component, target.serviceInfo, 0L, null, userId)) {
            return null;
        }
        ensureProviderResolverInstalled();
        final String targetProc = declaredProcess(target.serviceInfo, ownPackageName());
        final Intent intentCopy = new Intent(service);
        final ComponentName comp = target.component;
        AdapterLog.i(TAG, "startService -> same-app sub-process " + targetProc
                + " comp=" + comp.flattenToShortString());
        if (!sIsSubProcess) {
            synchronized (sChildrenLock) {
                sStartingChildren.add(targetProc);
            }
        }

        sAsyncExecutor.execute(() -> {
            try {
                if (sIsSubProcess) {
                    IBinder host = sHostControlProxy;
                    if (host == null) {
                        AdapterLog.w(TAG, "child startService: host control unavailable for " + comp);
                        return;
                    }
                    sendStartService(host, targetProc, intentCopy, comp);
                } else {
                    ChildRecord child = ensureChildReady(targetProc);
                    if (child == null) return;
                    child.orderedQueue.execute(() -> {
                        try {
                            sendStartService(child.controlProxy, targetProc, intentCopy, comp);
                        } catch (Throwable t) {
                            AdapterLog.w(TAG, "remote START_SERVICE failed for " + comp + ": " + t);
                        }
                    });
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "async startRemoteService failed for " + comp + ": " + t);
            } finally {
                if (!sIsSubProcess) {
                    synchronized (sChildrenLock) {
                        sStartingChildren.remove(targetProc);
                    }
                }
            }
        });
        return comp;
    }

    public static int tryStopRemoteService(Intent service,
            ServiceTargetClassifier.Target target, int userId) {
        if (service == null || target == null || target.component == null || target.serviceInfo == null) {
            return -1;
        }
        if (!runtimeAdmits(target.component, target.serviceInfo, 0L, null, userId)) {
            return -1;
        }
        final String targetProc = declaredProcess(target.serviceInfo, ownPackageName());
        final ComponentName comp = target.component;
        if (sIsSubProcess) {
            IBinder host = sHostControlProxy;
            if (host == null) return 0;
            try {
                return sendStopService(host, targetProc, comp);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "child stopService failed for " + comp + ": " + t);
                return 0;
            }
        }
        ChildRecord child;
        synchronized (sChildrenLock) {
            child = sChildren.get(targetProc);
        }
        if (child == null || !child.alive) return 0;
        try {
            return sendStopService(child.controlProxy, targetProc, comp);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "stopRemoteService failed for " + comp + ": " + t);
            return 0;
        }
    }

    /**
     * @return 1 if admitted and scheduled for same-app cross-process bind,
     *         0 if not admitted (caller should fall through to D2 or report unsupported).
     */
    public static int tryBindRemoteService(Intent service,
            ServiceTargetClassifier.Target target, IServiceConnection connection,
            long flags, String instanceName, int userId) {
        if (service == null || connection == null || target == null
                || target.component == null || target.serviceInfo == null) {
            return 0;
        }
        if (!runtimeAdmits(target.component, target.serviceInfo, flags, instanceName, userId)) {
            return 0;
        }
        final String targetProc = declaredProcess(target.serviceInfo, ownPackageName());
        boolean autoCreate = (flags & Context.BIND_AUTO_CREATE) != 0;
        if (!autoCreate && !sIsSubProcess) {
            synchronized (sChildrenLock) {
                if (!sChildren.containsKey(targetProc) && !sStartingChildren.contains(targetProc)) {
                    AdapterLog.d(TAG, "bindService without BIND_AUTO_CREATE and " + targetProc
                            + " not running -> 0");
                    return 0;
                }
            }
        }
        ensureProviderResolverInstalled();

        final int remoteBindId = sNextRemoteBindId.getAndIncrement();
        final ComponentName comp = target.component;
        final Intent intentCopy = new Intent(service);
        final RemoteBindEntry entry = new RemoteBindEntry(remoteBindId, targetProc, comp, connection);

        synchronized (sClientBindsLock) {
            sClientBinds.computeIfAbsent(connection.asBinder(), k -> new ArrayList<>()).add(entry);
        }

        AdapterLog.i(TAG, "bindService -> same-app sub-process " + targetProc
                + " comp=" + comp.flattenToShortString() + " bindId=" + remoteBindId);

        sAsyncExecutor.execute(() -> completeRemoteBind(entry, intentCopy));
        return 1;
    }

    public static boolean unbindRemoteService(IServiceConnection connection) {
        if (connection == null) return false;
        List<RemoteBindEntry> removed;
        synchronized (sClientBindsLock) {
            removed = sClientBinds.remove(connection.asBinder());
        }
        if (removed == null || removed.isEmpty()) return false;
        for (RemoteBindEntry entry : removed) {
            entry.unbound = true;
            SameAppBinderChannel ch = entry.linkedChannel;
            Runnable cb = entry.deathCallback;
            if (ch != null && cb != null) {
                ch.unlinkToDeath(cb);
            }
            sAsyncExecutor.execute(() -> sendUnbindBestEffort(entry));
        }
        return true;
    }

    public static void appendPeerRunningAppProcesses(
            List<ActivityManager.RunningAppProcessInfo> out, String ownPkg, int myUid) {
        if (out == null || ownPkg == null || ownPkg.isEmpty()) return;
        if (sIsSubProcess) {
            IBinder host = sHostControlProxy;
            if (host != null) {
                List<ActivityManager.RunningAppProcessInfo> peers = queryHostProcesses(host, ownPkg, myUid);
                if (peers != null) {
                    int myPid = Process.myPid();
                    for (ActivityManager.RunningAppProcessInfo info : peers) {
                        if (info.pid != myPid) out.add(info);
                    }
                    return;
                }
            }
            // Fallback before CTRL_HELLO completes: report known parent process.
            if (sParentPid > 1) {
                ActivityManager.RunningAppProcessInfo parentInfo =
                        new ActivityManager.RunningAppProcessInfo(
                                sParentProcessName != null ? sParentProcessName : ownPkg,
                                sParentPid, new String[] { ownPkg });
                parentInfo.uid = myUid;
                parentInfo.importance = ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
                out.add(parentInfo);
            }
            return;
        }
        synchronized (sChildrenLock) {
            for (ChildRecord child : sChildren.values()) {
                if (!child.alive || child.pid <= 1) continue;
                ActivityManager.RunningAppProcessInfo info =
                        new ActivityManager.RunningAppProcessInfo(
                                child.processName, child.pid, new String[] { ownPkg });
                info.uid = myUid;
                info.importance = ActivityManager.RunningAppProcessInfo.IMPORTANCE_SERVICE;
                out.add(info);
            }
        }
    }

    // ------------------------------------------------------------------
    // Cross-process same-APK ContentProvider resolution
    // ------------------------------------------------------------------

    static ContentProviderHolder acquireRemoteProvider(String authority, ProviderInfo info) {
        if (authority == null || info == null) return null;
        String ownPkg = ownPackageName();
        String curProc = currentProcessName();
        if (ownPkg == null || curProc == null || !ownPkg.equals(info.packageName)) return null;
        String targetProc = (info.processName != null && !info.processName.isEmpty())
                ? info.processName : ownPkg;
        if (curProc.equals(targetProc)) return null;
        if (!isValidProcessName(targetProc)) return null;
        if (GmsD2Feature.enabled() && isGmsSingleProcessPackage(ownPkg)) return null;
        try {
            if (!D2ParcelCodec.available()) return null;
        } catch (LinkageError missing) {
            return null;
        }

        IBinder control;
        if (sIsSubProcess) {
            control = sHostControlProxy;
        } else {
            ChildRecord child = ensureChildReady(targetProc);
            control = child == null ? null : child.controlProxy;
        }
        if (control == null) return null;

        try {
            IBinder remoteProviderBinder = sendAcquireProvider(control, targetProc, authority);
            if (remoteProviderBinder == null) return null;
            IContentProvider provider = ContentProviderNative.asInterface(remoteProviderBinder);
            if (provider == null) return null;
            ContentProviderHolder holder = new ContentProviderHolder(info);
            holder.provider = provider;
            holder.mLocal = false;
            holder.noReleaseNeeded = true;
            AdapterLog.i(TAG, "acquired remote same-app provider authority=" + authority
                    + " from " + targetProc);
            return holder;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "acquireRemoteProvider(" + authority + ", " + targetProc
                    + ") failed: " + t);
            return null;
        }
    }

    // ------------------------------------------------------------------
    // Child connection handshake (runs inside sub-process)
    // ------------------------------------------------------------------

    static boolean connectChildToParent(String socketAddress, int parentPid,
            String bundleName, String processName) {
        int myUid = Process.myUid();
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(SPAWN_HANDSHAKE_MS);
        D2UnixSocket socket = null;
        try {
            socket = D2UnixSocket.connect(socketAddress, deadline);
            D2ServiceRouter.Peer peer = socket.peer();
            if (peer.uid != myUid || peer.pid != parentPid) {
                AdapterLog.e(TAG, "child peer credential mismatch: got uid=" + peer.uid
                        + " pid=" + peer.pid + " expected uid=" + myUid + " pid=" + parentPid);
                socket.close();
                return false;
            }
            ControlBinder childControl = new ControlBinder(/*isHost=*/false);
            SameAppBinderChannel channel = new SameAppBinderChannel(socket, peer, childControl, () -> {
                AdapterLog.i(TAG, "parent channel closed; terminating sub-process " + processName);
                Runtime.getRuntime().halt(0);
            });
            sParentChannel = channel;
            // Wait briefly for parent CTRL_HELLO so sHostControlProxy is populated before
            // Application.onCreate() executes on the main Looper.
            if (!sChildHelloLatch.await(SPAWN_HANDSHAKE_MS, TimeUnit.MILLISECONDS)) {
                AdapterLog.e(TAG, "timed out waiting for parent CTRL_HELLO in " + processName);
                channel.close();
                return false;
            }
            AdapterLog.i(TAG, "sub-process " + processName + " (pid=" + Process.myPid()
                    + ") connected to parent pid=" + parentPid);
            return true;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "connectChildToParent failed: " + t);
            if (socket != null) socket.close();
            return false;
        }
    }

    // ------------------------------------------------------------------
    // Parent spawn + 1-shot authenticated socket accept
    // ------------------------------------------------------------------

    private static Object spawnLockFor(String targetProc) {
        synchronized (sChildrenLock) {
            return sSpawnLocks.computeIfAbsent(targetProc, k -> new Object());
        }
    }

    private static ChildRecord ensureChildReady(String targetProc) {
        synchronized (sChildrenLock) {
            ChildRecord existing = sChildren.get(targetProc);
            if (existing != null && existing.alive && existing.channel.isAlive()) {
                return existing;
            }
        }
        synchronized (spawnLockFor(targetProc)) {
            synchronized (sChildrenLock) {
                ChildRecord existing = sChildren.get(targetProc);
                if (existing != null && existing.alive && existing.channel.isAlive()) {
                    return existing;
                }
                if (sChildren.size() >= MAX_CHILD_PROCESSES) {
                    AdapterLog.w(TAG, "refusing to spawn " + targetProc
                            + ": MAX_CHILD_PROCESSES=" + MAX_CHILD_PROCESSES + " reached");
                    return null;
                }
            }
            return spawnAndHandshakeChild(targetProc);
        }
    }

    private static String randomHex128() {
        byte[] bytes = new byte[16];
        RANDOM.nextBytes(bytes);
        StringBuilder sb = new StringBuilder(32);
        for (byte b : bytes) {
            sb.append(Character.forDigit((b >>> 4) & 0xf, 16));
            sb.append(Character.forDigit(b & 0xf, 16));
        }
        return sb.toString();
    }

    private static int spawnSubProcessOnPermanentThread(
            String binary, String[] argv, String[] extraEnv) throws IOException {
        try {
            return sSpawnExecutor.submit(() -> nativeSpawnSubProcess(binary, argv, extraEnv)).get();
        } catch (java.util.concurrent.ExecutionException e) {
            Throwable cause = e.getCause();
            if (cause instanceof IOException) throw (IOException) cause;
            if (cause instanceof RuntimeException) throw (RuntimeException) cause;
            if (cause instanceof Error) throw (Error) cause;
            throw new IOException("spawnSubProcess failed", cause);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("spawnSubProcess interrupted", e);
        }
    }

    private static ChildRecord spawnAndHandshakeChild(String targetProc) {
        if (sTerminating) return null;
        final String ownPkg = ownPackageName();
        final int myUid = Process.myUid();
        final int myPid = Process.myPid();
        final String socketAddr = "@wl_sp_" + myUid + "_" + myPid + "_" + randomHex128();

        D2UnixSocket listener = null;
        int childPid = -1;
        D2UnixSocket accepted = null;
        final CountDownLatch handshakeDone = new CountDownLatch(1);
        try {
            listener = D2UnixSocket.listen(socketAddr);
            sPendingListeners.add(listener);
            if (sTerminating) {
                throw new IOException("parent terminating before spawn");
            }
            String[] argv = new String[] {
                APP_PROCESS_BINARY,
                BOOT_IMAGE_ARG,
                CMD_DIR_ARG,
                "--nice-name=" + targetProc,
                MAIN_CLASS,
                ownPkg,
                targetProc,
                socketAddr,
                Integer.toString(myPid)
            };
            String[] extraEnv = new String[] {
                "WESTLAKE_SUBPROCESS=1"
            };
            long t0 = System.nanoTime();
            childPid = spawnSubProcessOnPermanentThread(APP_PROCESS_BINARY, argv, extraEnv);
            if (childPid > 1) {
                sTrackedPids.add(childPid);
            }
            AdapterLog.i(TAG, "spawned same-app sub-process " + targetProc + " pid=" + childPid);
            if (sTerminating) {
                throw new IOException("parent terminating after spawn");
            }

            final int spawnedPid = childPid;
            final D2UnixSocket boundListener = listener;
            // Watchdog thread: closes listener if handshake times out or child exits early
            // so listener.accept() never blocks forever.
            Thread watchdog = new Thread(() -> {
                try {
                    long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(SPAWN_HANDSHAKE_MS);
                    while (handshakeDone.getCount() > 0) {
                        long leftMs = TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime());
                        if (leftMs <= 0) {
                            AdapterLog.e(TAG, "handshake timed out for " + targetProc + " pid=" + spawnedPid);
                            boundListener.close();
                            return;
                        }
                        if (nativeWaitPid(spawnedPid, true) != -2) {
                            AdapterLog.e(TAG, "child " + targetProc + " pid=" + spawnedPid
                                    + " exited before connecting");
                            boundListener.close();
                            return;
                        }
                        handshakeDone.await(Math.min(100L, leftMs), TimeUnit.MILLISECONDS);
                    }
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                }
            }, "WL-SubProc-Watch-" + spawnedPid);
            watchdog.setDaemon(true);
            watchdog.start();

            // Accept loop: strictly admit ONLY peer.uid == myUid && peer.pid == childPid.
            while (accepted == null) {
                D2UnixSocket candidate = listener.accept();
                D2ServiceRouter.Peer peer;
                try {
                    peer = candidate.peer();
                } catch (IOException e) {
                    candidate.close();
                    continue;
                }
                if (peer.uid == myUid && peer.pid == childPid) {
                    accepted = candidate;
                } else {
                    AdapterLog.w(TAG, "rejected unexpected peer on " + targetProc
                            + " socket: uid=" + peer.uid + " pid=" + peer.pid
                            + " expected uid=" + myUid + " pid=" + childPid);
                    candidate.close();
                }
            }
            handshakeDone.countDown();
            // Immediately retire the 1-shot listener so the abstract socket disappears.
            sPendingListeners.remove(listener);
            listener.close();
            listener = null;

            D2ServiceRouter.Peer peer = new D2ServiceRouter.Peer(myUid, childPid);
            final int verifiedPid = childPid;
            SameAppBinderChannel channel = new SameAppBinderChannel(
                    accepted, peer, sHostControlBinder,
                    () -> onChildChannelClosed(targetProc, verifiedPid));
            accepted = null;  // Owned by channel now.

            IBinder controlProxy = channel.rootProxy();
            sendHello(controlProxy, sHostControlBinder, ownPkg, currentProcessName(), myPid);

            ChildRecord record = new ChildRecord(targetProc, childPid, channel, controlProxy);
            synchronized (sChildrenLock) {
                sChildren.put(targetProc, record);
            }
            startReaper(targetProc, childPid, channel);

            long bootMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - t0);
            AdapterLog.i(TAG, "same-app sub-process READY: " + targetProc
                    + " pid=" + childPid + " in " + bootMs + "ms");
            return record;
        } catch (Throwable t) {
            handshakeDone.countDown();
            AdapterLog.e(TAG, "spawnAndHandshakeChild(" + targetProc + ") failed: " + t);
            if (listener != null) {
                sPendingListeners.remove(listener);
                listener.close();
            }
            if (accepted != null) accepted.close();
            if (childPid > 1) {
                nativeKillProcess(childPid, sTerminating ? SIGKILL : SIGTERM);
                final int deadPid = childPid;
                Thread cleanup = new Thread(() -> {
                    if (!sTerminating) {
                        for (int i = 0; i < 4; i++) {
                            if (nativeWaitPid(deadPid, true) != -2) {
                                sTrackedPids.remove(deadPid);
                                return;
                            }
                            try { Thread.sleep(50); } catch (InterruptedException ie) { break; }
                        }
                        nativeKillProcess(deadPid, SIGKILL);
                    }
                    nativeWaitPid(deadPid, false);
                    sTrackedPids.remove(deadPid);
                }, "WL-SubProc-Kill-" + deadPid);
                cleanup.setDaemon(true);
                cleanup.start();
            }
            return null;
        }
    }

    /**
     * [r5m] Immediately terminate and best-effort reap all same-app child
     * sub-processes (both ready children and in-flight spawns stuck before
     * execve with SIGTERM masked) during process teardown so no orphan can
     * survive holding inherited D2 listener or abstract socket descriptors.
     */
    public static void terminateAllChildren() {
        if (sIsSubProcess) return;
        sTerminating = true;
        for (D2UnixSocket pending : new ArrayList<>(sPendingListeners)) {
            sPendingListeners.remove(pending);
            try {
                pending.close();
            } catch (Throwable ignored) {
            }
        }
        List<ChildRecord> records;
        synchronized (sChildrenLock) {
            records = new ArrayList<>(sChildren.values());
            sChildren.clear();
            sStartingChildren.clear();
        }
        for (ChildRecord rec : records) {
            rec.alive = false;
            try {
                rec.channel.close();
            } catch (Throwable ignored) {
            }
            try {
                rec.orderedQueue.shutdownNow();
            } catch (Throwable ignored) {
            }
        }
        for (Integer pidObj : new ArrayList<>(sTrackedPids)) {
            int pid = pidObj != null ? pidObj.intValue() : -1;
            if (pid <= 1) {
                sTrackedPids.remove(pidObj);
                continue;
            }
            int krc = nativeKillProcess(pid, SIGKILL);
            AdapterLog.i(TAG, "terminateAllChildren: SIGKILL pid=" + pid + " rc=" + krc);
            if (nativeWaitPid(pid, true) != -2) {
                sTrackedPids.remove(pidObj);
            }
        }
    }

    private static void startReaper(String targetProc, int childPid, SameAppBinderChannel channel) {
        Thread reaper = new Thread(() -> {
            int exitCode = nativeWaitPid(childPid, false);
            sTrackedPids.remove(childPid);
            AdapterLog.i(TAG, "reaped sub-process " + targetProc + " pid=" + childPid
                    + " status=" + exitCode);
            onChildChannelClosed(targetProc, childPid);
            channel.close();
        }, "WL-SubProc-Reaper-" + childPid);
        reaper.setDaemon(true);
        reaper.start();
    }

    private static void onChildChannelClosed(String targetProc, int childPid) {
        ChildRecord removed = null;
        synchronized (sChildrenLock) {
            ChildRecord cur = sChildren.get(targetProc);
            if (cur != null && cur.pid == childPid) {
                cur.alive = false;
                removed = sChildren.remove(targetProc);
            }
        }
        if (removed != null) {
            removed.orderedQueue.shutdownNow();
        }
    }

    // ------------------------------------------------------------------
    // Async bind / unbind completion
    // ------------------------------------------------------------------

    private static void completeRemoteBind(RemoteBindEntry entry, Intent intent) {
        if (entry.unbound) return;
        try {
            IBinder control;
            SameAppBinderChannel channel;
            if (sIsSubProcess) {
                control = sHostControlProxy;
                channel = sParentChannel;
            } else {
                ChildRecord child = ensureChildReady(entry.targetProcess);
                if (child == null) {
                    notifyBindDied(entry);
                    return;
                }
                control = child.controlProxy;
                channel = child.channel;
            }
            if (control == null || channel == null || entry.unbound) {
                if (!entry.unbound) notifyBindDied(entry);
                return;
            }

            BindReply reply = sendBindService(control, entry.targetProcess, entry.remoteBindId,
                    intent, entry.component);
            if (entry.unbound) {
                // Caller unbound while remote bind was in flight: release remote side immediately.
                sendUnbindBestEffort(entry);
                return;
            }
            if (reply.status == BIND_STATUS_FAILED) {
                AdapterLog.w(TAG, "remote BIND_SERVICE failed for " + entry.component.flattenToShortString());
                untrackClientBind(entry);
                notifyBindDied(entry);
                return;
            }

            Runnable onDeath = () -> {
                if (entry.unbound) return;
                AdapterLog.i(TAG, "remote service peer died: " + entry.component.flattenToShortString());
                notifyBindDied(entry);
            };
            entry.linkedChannel = channel;
            entry.deathCallback = onDeath;
            try {
                channel.linkToDeath(onDeath);
            } catch (IOException alreadyDead) {
                notifyBindDied(entry);
                return;
            }

            if (entry.unbound) {
                channel.unlinkToDeath(onDeath);
                sendUnbindBestEffort(entry);
                return;
            }
            entry.connectedDispatched = true;
            IBinder binderToDeliver = (reply.status == BIND_STATUS_OK) ? reply.binder : null;
            entry.caller.connected(entry.component, binderToDeliver, null, false);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "completeRemoteBind failed for " + entry.component + ": " + t);
            if (!entry.unbound) {
                notifyBindDied(entry);
            }
        }
    }

    private static void notifyBindDied(RemoteBindEntry entry) {
        try {
            entry.caller.connected(entry.component, null, null, true);
        } catch (Throwable ignored) {
        }
    }

    private static void untrackClientBind(RemoteBindEntry entry) {
        synchronized (sClientBindsLock) {
            List<RemoteBindEntry> list = sClientBinds.get(entry.caller.asBinder());
            if (list != null) {
                list.remove(entry);
                if (list.isEmpty()) sClientBinds.remove(entry.caller.asBinder());
            }
        }
    }

    private static void sendUnbindBestEffort(RemoteBindEntry entry) {
        try {
            IBinder control;
            if (sIsSubProcess) {
                control = sHostControlProxy;
            } else {
                ChildRecord child;
                synchronized (sChildrenLock) {
                    child = sChildren.get(entry.targetProcess);
                }
                control = (child != null && child.alive) ? child.controlProxy : null;
            }
            if (control != null) {
                sendUnbindService(control, entry.targetProcess, entry.remoteBindId);
            }
        } catch (Throwable ignored) {
        }
    }

    // ------------------------------------------------------------------
    // ControlBinder: wire client helpers
    // ------------------------------------------------------------------

    private record BindReply(int status, IBinder binder) {}

    private static void sendHello(IBinder control, IBinder hostControl,
            String ownPkg, String parentProc, int parentPid) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeStrongBinder(hostControl);
            data.writeString(ownPkg);
            data.writeString(parentProc);
            data.writeInt(parentPid);
            control.transact(CTRL_HELLO, data, reply, 0);
            reply.readException();
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static void sendStartService(IBinder control, String targetProc,
            Intent intent, ComponentName comp) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(targetProc);
            ComponentName.writeToParcel(comp, data);
            intent.writeToParcel(data, 0);
            control.transact(CTRL_START_SERVICE, data, reply, 0);
            reply.readException();
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static int sendStopService(IBinder control, String targetProc,
            ComponentName comp) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(targetProc);
            ComponentName.writeToParcel(comp, data);
            control.transact(CTRL_STOP_SERVICE, data, reply, 0);
            reply.readException();
            return reply.readInt();
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static BindReply sendBindService(IBinder control, String targetProc,
            int remoteBindId, Intent intent, ComponentName comp) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(targetProc);
            data.writeInt(remoteBindId);
            ComponentName.writeToParcel(comp, data);
            intent.writeToParcel(data, 0);
            control.transact(CTRL_BIND_SERVICE, data, reply, 0);
            reply.readException();
            int status = reply.readInt();
            IBinder binder = (status == BIND_STATUS_OK) ? reply.readStrongBinder() : null;
            return new BindReply(status, binder);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static void sendUnbindService(IBinder control, String targetProc, int remoteBindId)
            throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(targetProc);
            data.writeInt(remoteBindId);
            control.transact(CTRL_UNBIND_SERVICE, data, reply, IBinder.FLAG_ONEWAY);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static IBinder sendAcquireProvider(IBinder control, String targetProc,
            String authority) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(targetProc);
            data.writeString(authority);
            control.transact(CTRL_ACQUIRE_PROVIDER, data, reply, 0);
            reply.readException();
            return reply.readStrongBinder();
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static void sendDeliverBroadcast(IBinder control, String originProc, Intent intent)
            throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            data.writeString(originProc);
            intent.writeToParcel(data, 0);
            control.transact(CTRL_DELIVER_BROADCAST, data, reply, IBinder.FLAG_ONEWAY);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static void sendStartActivityToMain(IBinder hostControl, Intent intent)
            throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            intent.writeToParcel(data, 0);
            hostControl.transact(CTRL_START_ACTIVITY, data, reply, IBinder.FLAG_ONEWAY);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    /**
     * Ported from upstream commit 6e48c0d: deliver an unordered broadcast to dynamic receivers
     * registered in this app's other live same-APK processes over the own-UID-authenticated
     * SameAppBinderChannel. Never spawns a new process.
     */
    public static void deliverBroadcastToSiblings(Intent intent) {
        if (intent == null || intent.getComponent() != null) return;
        final String curProc = currentProcessName();
        final Intent copy = new Intent(intent);
        if (sIsSubProcess) {
            final IBinder host = sHostControlProxy;
            if (host == null) return;
            sAsyncExecutor.execute(() -> {
                try {
                    sendDeliverBroadcast(host, curProc, copy);
                } catch (Throwable t) {
                    AdapterLog.d(TAG, "deliverBroadcastToSiblings(child->host) failed: " + t.getMessage());
                }
            });
            return;
        }
        fanOutBroadcastToChildren(curProc, copy);
    }

    private static void fanOutBroadcastToChildren(String originProc, Intent copy) {
        List<ChildRecord> targets;
        synchronized (sChildrenLock) {
            if (sChildren.isEmpty()) return;
            targets = new ArrayList<>(sChildren.size());
            for (ChildRecord c : sChildren.values()) {
                if (c.alive && c.controlProxy != null
                        && (originProc == null || !originProc.equals(c.processName))) {
                    targets.add(c);
                }
            }
        }
        for (ChildRecord child : targets) {
            final Intent childIntent = new Intent(copy);
            child.orderedQueue.execute(() -> {
                if (!child.alive) return;
                try {
                    sendDeliverBroadcast(child.controlProxy, originProc, childIntent);
                } catch (Throwable t) {
                    AdapterLog.d(TAG, "deliverBroadcastToSiblings(host->" + child.processName
                            + ") failed: " + t.getMessage());
                }
            });
        }
    }

    /**
     * Ported from upstream commit 3ab1ac9: forward a non-result startActivity() from a
     * same-app sub-process (e.g. Play Store :background) to the launched main process so
     * the Activity launches in its declared main process with a live OH ability token and
     * the main process's Application/DI graph.
     */
    public static boolean forwardStartActivityToMain(Intent intent) {
        if (!sIsSubProcess || intent == null) return false;
        final IBinder host = sHostControlProxy;
        if (host == null) return false;
        try {
            sendStartActivityToMain(host, new Intent(intent));
            return true;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "forwardStartActivityToMain failed: " + t.getMessage());
            return false;
        }
    }

    private static List<ActivityManager.RunningAppProcessInfo> queryHostProcesses(
            IBinder hostControl, String ownPkg, int myUid) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(CTRL_DESCRIPTOR);
            hostControl.transact(CTRL_LIST_PROCESSES, data, reply, 0);
            reply.readException();
            int count = reply.readInt();
            List<ActivityManager.RunningAppProcessInfo> out = new ArrayList<>(Math.max(0, count));
            for (int i = 0; i < count; i++) {
                String proc = reply.readString();
                int pid = reply.readInt();
                int importance = reply.readInt();
                ActivityManager.RunningAppProcessInfo info =
                        new ActivityManager.RunningAppProcessInfo(proc, pid, new String[] { ownPkg });
                info.uid = myUid;
                info.importance = importance;
                out.add(info);
            }
            return out;
        } catch (Throwable t) {
            AdapterLog.d(TAG, "queryHostProcesses failed: " + t.getMessage());
            return null;
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    // ------------------------------------------------------------------
    // ControlBinder: server-side implementation (host & child)
    // ------------------------------------------------------------------

    private static final class ControlBinder extends Binder {
        private final boolean isHost;

        ControlBinder(boolean isHost) {
            this.isHost = isHost;
            attachInterface(null, CTRL_DESCRIPTOR);
        }

        @Override
        protected boolean onTransact(int code, Parcel data, Parcel reply, int flags)
                throws RemoteException {
            if (code == INTERFACE_TRANSACTION) {
                reply.writeString(CTRL_DESCRIPTOR);
                return true;
            }
            switch (code) {
                case CTRL_HELLO: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    IBinder hostProxy = data.readStrongBinder();
                    String ownPkg = data.readString();
                    String parentProc = data.readString();
                    int parentPid = data.readInt();
                    if (!isHost) {
                        sHostControlProxy = hostProxy;
                        if (parentProc != null && !parentProc.isEmpty()) {
                            sParentProcessName = parentProc;
                        }
                        if (parentPid > 1) sParentPid = parentPid;
                        ensureProviderResolverInstalled();
                        sChildHelloLatch.countDown();
                    }
                    reply.writeNoException();
                    return true;
                }
                case CTRL_START_SERVICE: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String targetProc = data.readString();
                    ComponentName comp = ComponentName.readFromParcel(data);
                    Intent intent = Intent.CREATOR.createFromParcel(data);
                    handleStartService(isHost, targetProc, comp, intent);
                    reply.writeNoException();
                    return true;
                }
                case CTRL_STOP_SERVICE: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String targetProc = data.readString();
                    ComponentName comp = ComponentName.readFromParcel(data);
                    int rc = handleStopService(isHost, targetProc, comp);
                    reply.writeNoException();
                    reply.writeInt(rc);
                    return true;
                }
                case CTRL_BIND_SERVICE: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String targetProc = data.readString();
                    int remoteBindId = data.readInt();
                    ComponentName comp = ComponentName.readFromParcel(data);
                    Intent intent = Intent.CREATOR.createFromParcel(data);
                    BindReply result = handleBindService(isHost, targetProc, remoteBindId, comp, intent);
                    reply.writeNoException();
                    reply.writeInt(result.status);
                    if (result.status == BIND_STATUS_OK) {
                        reply.writeStrongBinder(result.binder);
                    }
                    return true;
                }
                case CTRL_UNBIND_SERVICE: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String targetProc = data.readString();
                    int remoteBindId = data.readInt();
                    handleUnbindService(isHost, targetProc, remoteBindId);
                    return true;
                }
                case CTRL_ACQUIRE_PROVIDER: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String targetProc = data.readString();
                    String authority = data.readString();
                    IBinder providerBinder = handleAcquireProvider(isHost, targetProc, authority);
                    reply.writeNoException();
                    reply.writeStrongBinder(providerBinder);
                    return true;
                }
                case CTRL_LIST_PROCESSES: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    reply.writeNoException();
                    List<String> names = new ArrayList<>();
                    List<Integer> pids = new ArrayList<>();
                    List<Integer> importances = new ArrayList<>();
                    String curProc = currentProcessName();
                    if (curProc != null) {
                        names.add(curProc);
                        pids.add(Process.myPid());
                        importances.add(ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND);
                    }
                    synchronized (sChildrenLock) {
                        for (ChildRecord c : sChildren.values()) {
                            if (!c.alive || c.pid <= 1) continue;
                            names.add(c.processName);
                            pids.add(c.pid);
                            importances.add(ActivityManager.RunningAppProcessInfo.IMPORTANCE_SERVICE);
                        }
                    }
                    reply.writeInt(names.size());
                    for (int i = 0; i < names.size(); i++) {
                        reply.writeString(names.get(i));
                        reply.writeInt(pids.get(i));
                        reply.writeInt(importances.get(i));
                    }
                    return true;
                }
                case CTRL_DELIVER_BROADCAST: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    String originProc = data.readString();
                    Intent intent = Intent.CREATOR.createFromParcel(data);
                    handleDeliverBroadcast(isHost, originProc, intent);
                    return true;
                }
                case CTRL_START_ACTIVITY: {
                    data.enforceInterface(CTRL_DESCRIPTOR);
                    Intent intent = Intent.CREATOR.createFromParcel(data);
                    handleStartActivityOnMain(isHost, intent);
                    return true;
                }
                default:
                    return super.onTransact(code, data, reply, flags);
            }
        }
    }

    private static boolean targetsThisProcess(String targetProc) {
        String cur = currentProcessName();
        return targetProc == null || targetProc.isEmpty() || targetProc.equals(cur);
    }

    private static void restoreAppClassLoader(Intent intent) {
        if (intent == null) return;
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null && app.getClassLoader() != null) {
                intent.setExtrasClassLoader(app.getClassLoader());
            }
        } catch (Throwable ignored) {
        }
    }

    private static ServiceInfo resolveLocalServiceInfo(ComponentName comp) {
        if (comp == null) return null;
        String ownPkg = ownPackageName();
        if (ownPkg == null || !ownPkg.equals(comp.getPackageName())) {
            AdapterLog.w(TAG, "resolveLocalServiceInfo refused foreign package: " + comp);
            return null;
        }
        // ControlBinder runs on SameAppBinderChannel with peer.pid as Binder callingPid.
        // Clear calling identity strictly for this own-APK service lookup so BMS-authenticated
        // PackageManagerAdapter checks see this process's own identity (and restore in finally).
        final long ident = Binder.clearCallingIdentity();
        try {
            return ActivityThread.getPackageManager()
                    .getServiceInfo(comp, PackageManager.GET_META_DATA,
                            UserHandle.getUserId(Process.myUid()));
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolveLocalServiceInfo(" + comp + ") failed: " + t);
            return null;
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    private static void handleStartService(boolean isHost, String targetProc,
            ComponentName comp, Intent intent) throws RemoteException {
        if (isHost && !targetsThisProcess(targetProc)) {
            final Intent intentCopy = new Intent(intent);
            sAsyncExecutor.execute(() -> {
                try {
                    ChildRecord sibling = ensureChildReady(targetProc);
                    if (sibling != null) {
                        sibling.orderedQueue.execute(() -> {
                            try {
                                sendStartService(sibling.controlProxy, targetProc, intentCopy, comp);
                            } catch (Throwable t) {
                                AdapterLog.w(TAG, "sibling START_SERVICE failed for " + comp + ": " + t);
                            }
                        });
                    }
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "async sibling start failed for " + comp + ": " + t);
                }
            });
            return;
        }
        restoreAppClassLoader(intent);
        ServiceInfo si = resolveLocalServiceInfo(comp);
        if (si == null) {
            AdapterLog.w(TAG, "handleStartService: unknown service " + comp);
            return;
        }
        LocalServiceManager.getInstance().startLocalService(intent, comp, si);
    }

    private static void handleDeliverBroadcast(boolean isHost, String originProc, Intent intent) {
        if (intent == null || intent.getComponent() != null) return;
        restoreAppClassLoader(intent);
        java.util.function.Consumer<Intent> deliverer = sBroadcastDeliverer;
        if (deliverer != null) {
            try {
                deliverer.accept(new Intent(intent));
            } catch (Throwable t) {
                AdapterLog.w(TAG, "handleDeliverBroadcast local delivery failed: " + t.getMessage());
            }
        }
        if (isHost) {
            fanOutBroadcastToChildren(originProc, intent);
        }
    }

    private static void handleStartActivityOnMain(boolean isHost, Intent intent) {
        if (!isHost || intent == null) return;
        restoreAppClassLoader(intent);
        java.util.function.Consumer<Intent> starter = sMainActivityStarter;
        if (starter == null) {
            AdapterLog.w(TAG, "handleStartActivityOnMain: no starter registered");
            return;
        }
        try {
            starter.accept(new Intent(intent));
        } catch (Throwable t) {
            AdapterLog.w(TAG, "handleStartActivityOnMain failed: " + t.getMessage());
        }
    }

    private static int handleStopService(boolean isHost, String targetProc, ComponentName comp)
            throws RemoteException {
        if (isHost && !targetsThisProcess(targetProc)) {
            ChildRecord sibling;
            synchronized (sChildrenLock) {
                sibling = sChildren.get(targetProc);
            }
            if (sibling != null && sibling.alive) {
                return sendStopService(sibling.controlProxy, targetProc, comp);
            }
            return 0;
        }
        return LocalServiceManager.getInstance().stopLocalService(comp);
    }

    private static BindReply handleBindService(boolean isHost, String targetProc,
            int remoteBindId, ComponentName comp, Intent intent) throws RemoteException {
        if (isHost && !targetsThisProcess(targetProc)) {
            ChildRecord sibling = ensureChildReady(targetProc);
            if (sibling == null) return new BindReply(BIND_STATUS_FAILED, null);
            return sendBindService(sibling.controlProxy, targetProc, remoteBindId, intent, comp);
        }
        restoreAppClassLoader(intent);
        ServiceInfo si = resolveLocalServiceInfo(comp);
        if (si == null) {
            AdapterLog.w(TAG, "handleBindService: unknown service " + comp);
            return new BindReply(BIND_STATUS_FAILED, null);
        }
        CompletableFuture<IBinder> published = new CompletableFuture<>();
        IServiceConnection internalConn = new IServiceConnection.Stub() {
            @Override
            public void connected(ComponentName name, IBinder service,
                    IBinderSession session, boolean dead) {
                if (!published.isDone()) {
                    if (dead) {
                        published.completeExceptionally(new IOException("local bind died"));
                    } else {
                        published.complete(service != null ? service : NULL_BINDER_SENTINEL);
                    }
                }
            }
        };
        sHostedBinds.put(remoteBindId, internalConn);
        int accepted = LocalServiceManager.getInstance().bindLocalService(intent, internalConn, comp, si);
        if (accepted <= 0) {
            sHostedBinds.remove(remoteBindId);
            return new BindReply(BIND_STATUS_FAILED, null);
        }
        try {
            IBinder binder = published.get(SERVICE_BIND_TIMEOUT_MS, TimeUnit.MILLISECONDS);
            if (binder == NULL_BINDER_SENTINEL) {
                return new BindReply(BIND_STATUS_NULL, null);
            }
            return new BindReply(BIND_STATUS_OK, binder);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "handleBindService timed out/failed for " + comp + ": " + t);
            IServiceConnection removed = sHostedBinds.remove(remoteBindId);
            if (removed != null) {
                try {
                    ActivityManagerAdapter.getInstance().unbindService(removed);
                } catch (Throwable ignored) {
                }
            }
            return new BindReply(BIND_STATUS_FAILED, null);
        }
    }

    private static void handleUnbindService(boolean isHost, String targetProc, int remoteBindId)
            throws RemoteException {
        if (isHost && !targetsThisProcess(targetProc)) {
            ChildRecord sibling;
            synchronized (sChildrenLock) {
                sibling = sChildren.get(targetProc);
            }
            if (sibling != null && sibling.alive) {
                sendUnbindService(sibling.controlProxy, targetProc, remoteBindId);
            }
            return;
        }
        IServiceConnection conn = sHostedBinds.remove(remoteBindId);
        if (conn != null) {
            try {
                ActivityManagerAdapter.getInstance().unbindService(conn);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "handleUnbindService failed bindId=" + remoteBindId + ": " + t);
            }
        }
    }

    private static IBinder handleAcquireProvider(boolean isHost, String targetProc,
            String authority) throws RemoteException {
        if (authority == null || authority.isEmpty()) return null;
        if (isHost && !targetsThisProcess(targetProc)) {
            ChildRecord sibling = ensureChildReady(targetProc);
            if (sibling == null) return null;
            return sendAcquireProvider(sibling.controlProxy, targetProc, authority);
        }
        ContentProviderHolder holder = ContentProviderRegistry.getInstance().acquireProvider(authority);
        if (holder != null && holder.provider != null) {
            return holder.provider.asBinder();
        }
        // Trigger lazy local installation if declared for this process but not yet published.
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                ContentProviderClient client =
                        app.getContentResolver().acquireContentProviderClient(authority);
                if (client != null) {
                    client.close();
                }
                holder = ContentProviderRegistry.getInstance().acquireProvider(authority);
                if (holder != null && holder.provider != null) {
                    return holder.provider.asBinder();
                }
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "handleAcquireProvider(" + authority + ") lazy install failed: " + t);
        }
        return null;
    }

    // ------------------------------------------------------------------
    // Process identity helpers
    // ------------------------------------------------------------------

    private static String ownPackageName() {
        if (sIsSubProcess && sSubBundleName != null) return sSubBundleName;
        try {
            String pkg = ActivityThread.currentPackageName();
            if (pkg != null && !pkg.isEmpty()) return pkg;
        } catch (Throwable ignored) {
        }
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null) return app.getPackageName();
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static String currentProcessName() {
        if (sIsSubProcess && sSubProcessName != null) return sSubProcessName;
        try {
            String proc = ActivityThread.currentProcessName();
            if (proc != null && !proc.isEmpty()) return proc;
        } catch (Throwable ignored) {
        }
        return ownPackageName();
    }
}
