package adapter.activity;

import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import adapter.packagemanager.PackageManagerAdapter.D2PermissionPackage;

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
import android.content.pm.Signature;
import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Process;

import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

public final class LicensingBindTest {
    private static final String VENDING = "com.android.vending";
    private static final String BACKGROUND = VENDING + ":background";
    private static final String VENDING_PIN =
            "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    private static final String GMS_PIN =
            "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    private static final String CALLER = "org.fixture.caller";
    private static final String OTHER = "com.aaa.other";
    private static final String LICENSE = VENDING + ".CHECK_LICENSE";
    private static final String SETUP = VENDING + ".PLAY_SETUP_SERVICE";
    private static final int OWNER_UID = 20100101, CALLER_UID = 20100102;
    private static final int OWNER_PID = 10, CALLER_PID = 20;
    private static final int NORMAL_INSTANT = 0x1000;

    private final Path apk;
    private final byte[] official;
    private final byte[] callerKey = {1, 2, 3};
    private D2Installation owner, caller;
    private PackageParser.Package ownerManifest, callerManifest;
    private final Map<String, String> actions = Map.of(
            "LicensingService", VENDING + ".licensing.ILicensingService",
            "BackgroundLicensingService", VENDING + ".licensing.IBackgroundLicensingService",
            "InAppBillingService", VENDING + ".billing.InAppBillingService.BIND");

    private LicensingBindTest(Path pem, Path appFile) throws Exception {
        try (var in = Files.newInputStream(pem)) {
            official = CertificateFactory.getInstance("X.509").generateCertificate(in).getEncoded();
        }
        check(VENDING_PIN.equals(sha(official)), "archived Vending certificate");
        apk = Files.createFile(appFile).toAbsolutePath();
        reset();
    }

    private static void check(boolean expected, String marker) {
        if (!expected) throw new AssertionError(marker);
    }

    private static String sha(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private D2Installation installation(String name, int uid, int token, String signer, long update) {
        return new D2Installation(name, uid, uid / 200000, token, apk.toString(),
                signer, 1, update, 42, List.of(name));
    }

    private static D2PermissionPackage row(D2Installation installed) {
        return new D2PermissionPackage(installed.bundle(), installed.uid(), installed.codePath(),
                installed.fingerprint(), installed.installTime(), installed.updateTime(), installed.version());
    }

    private static PackageParser.Package manifest(byte[] signer) {
        var pkg = new PackageParser.Package();
        pkg.mSigningDetails.signatures = new Signature[]{new Signature(signer)};
        return pkg;
    }

    private static void declare(PackageParser.Package manifest, String name, int protection, boolean tree) {
        var permission = new PackageParser.Permission();
        permission.info.name = name;
        permission.info.protectionLevel = protection;
        permission.tree = tree;
        manifest.permissions.add(permission);
    }

    private void reset() throws Exception {
        owner = installation(VENDING, OWNER_UID, 101, VENDING_PIN, 1);
        caller = installation(CALLER, CALLER_UID, 102, sha(callerKey), 1);
        PackageManagerAdapter.INSTALLED.clear();
        PackageManagerAdapter.INSTALLED.put(VENDING, owner);
        PackageManagerAdapter.INSTALLED.put(CALLER, caller);
        PackageManagerAdapter.PROCESSES.put(OWNER_PID, owner);
        PackageManagerAdapter.PROCESSES.put(CALLER_PID, caller);
        PackageManagerAdapter.PROCESS_NAMES.clear();
        snapshot(owner);
        ownerManifest = manifest(official);
        declare(ownerManifest, LICENSE, NORMAL_INSTANT, false);
        callerManifest = manifest(callerKey);
        callerManifest.requestedPermissions.add(LICENSE);
        AndroidPackageResolver.MANIFESTS.clear();
        AndroidPackageResolver.MANIFESTS.put(VENDING, ownerManifest);
        AndroidPackageResolver.MANIFESTS.put(CALLER, callerManifest);
        for (String name : actions.keySet()) {
            addService(name, name.equals("InAppBillingService") ? null : LICENSE, true);
        }
    }

    private void snapshot(D2Installation target) {
        PackageManagerAdapter.catalogue = () -> List.of(row(target), row(caller));
    }

    private static ApplicationInfo appInfo(D2Installation installed) {
        var app = new ApplicationInfo();
        app.uid = installed.uid();
        app.sourceDir = installed.codePath();
        app.processName = installed.bundle();
        return app;
    }

    private void asApp(D2Installation app, int pid) {
        Process.uid = app.uid();
        Process.pid = pid;
        ActivityThread.application = new Application(app.bundle(), appInfo(app));
        ActivityThread.boundProcess.set(app.bundle());
    }

    private ComponentName component(String name) {
        return new ComponentName(VENDING, VENDING + "." + name);
    }

    private ServiceInfo service(String name) {
        return ActivityThread.getPackageManager().services.get(component(name));
    }

    private void addService(String name, String permission, boolean exported) {
        ComponentName component = component(name);
        var info = new ServiceInfo();
        info.packageName = VENDING;
        info.name = component.getClassName();
        info.processName = name.equals("BackgroundLicensingService") ? BACKGROUND : VENDING;
        info.permission = permission;
        info.exported = exported;
        info.applicationInfo = appInfo(owner);
        var declared = new PackageParser.Service();
        declared.className = info.name;
        declared.info = info;
        ownerManifest.services.add(declared);
        ActivityThread.getPackageManager().services.put(component, info);
    }

    private boolean granted(String ownerName, int ownerUid, String permission) {
        return D2PeerIdentity.granted(new D2PeerIdentity.Proof(caller, caller.fingerprint()),
                new Target(new App(ownerName, ownerUid), ownerName + "/Service", ownerName, true, permission),
                permission);
    }

    private static void await(BooleanSupplier condition, String marker) throws InterruptedException {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(7);
        while (!condition.getAsBoolean() && System.nanoTime() < deadline) Thread.sleep(10);
        check(condition.getAsBoolean(), marker);
    }

    private void admission() throws Exception {
        check(D2PeerIdentity.appliesToServiceBind(CALLER, component("LicensingService"),
                service("LicensingService"), CALLER_UID), "route-license");
        check(granted(VENDING, OWNER_UID, LICENSE), "normal-instant-granted");
        callerManifest.requestedPermissions.clear();
        check(!granted(VENDING, OWNER_UID, LICENSE), "missing-request");
        reset();
        var noPin = installation(VENDING, OWNER_UID, 101, "", 1);
        PackageManagerAdapter.INSTALLED.put(VENDING, noPin);
        snapshot(noPin);
        check(!granted(VENDING, OWNER_UID, LICENSE), "missing-bms-signer");
        reset();
        byte[] wrong = {13, 15, 17};
        var wrongSigner = installation(VENDING, OWNER_UID, 101, sha(wrong), 1);
        ownerManifest.mSigningDetails.signatures = new Signature[]{new Signature(wrong)};
        PackageManagerAdapter.INSTALLED.put(VENDING, wrongSigner);
        snapshot(wrongSigner);
        check(!granted(VENDING, OWNER_UID, LICENSE), "wrong-apk-signer");
        reset();
        check(!granted(OTHER, OWNER_UID, LICENSE), "wrong-target");
        check(!granted(VENDING, OWNER_UID + 2, LICENSE), "wrong-target-uid");
        var otherTarget = new ComponentName(OTHER, OTHER + ".Service");
        check(!D2PeerIdentity.appliesToServiceBind(CALLER, otherTarget, service("LicensingService"), CALLER_UID),
                "wrong-route-target");
        declare(ownerManifest, SETUP, NORMAL_INSTANT, false);
        callerManifest.requestedPermissions.add(SETUP);
        check(!granted(VENDING, OWNER_UID, SETUP), "arbitrary-normal");
        ownerManifest.permissions.get(0).info.protectionLevel = NORMAL_INSTANT | 1;
        check(!granted(VENDING, OWNER_UID, LICENSE), "dangerous-instant");
        ownerManifest.permissions.get(0).info.protectionLevel = NORMAL_INSTANT | 0x10;
        check(!granted(VENDING, OWNER_UID, LICENSE), "privileged-flag");
        ownerManifest.permissions.get(0).tree = true;
        ownerManifest.permissions.get(0).info.protectionLevel = NORMAL_INSTANT;
        check(!granted(VENDING, OWNER_UID, LICENSE), "tree-definition");
        reset();
        var other = installation(OTHER, OWNER_UID + 2, 103, sha(callerKey), 1);
        var otherManifest = manifest(callerKey);
        declare(otherManifest, LICENSE, NORMAL_INSTANT, false);
        AndroidPackageResolver.MANIFESTS.put(OTHER, otherManifest);
        PackageManagerAdapter.catalogue = () -> List.of(row(other), row(owner), row(caller));
        check(!granted(VENDING, OWNER_UID, LICENSE), "duplicate-definition");
        reset();
        var reads = new AtomicInteger();
        PackageManagerAdapter.catalogue = () -> reads.incrementAndGet() == 1
                ? List.of(row(owner), row(caller)) : List.of(row(owner), row(caller), row(other));
        try {
            granted(VENDING, OWNER_UID, LICENSE);
            throw new AssertionError("catalogue-drift");
        } catch (D2PeerIdentity.PermissionUnavailable expected) {
            check(reads.get() == 2, "catalogue readback");
        }
        reset();
        PackageManagerAdapter.INSTALLED.put(CALLER, installation(CALLER, CALLER_UID, 102, caller.fingerprint(), 2));
        try {
            granted(VENDING, OWNER_UID, LICENSE);
            throw new AssertionError("caller-drift");
        } catch (D2PeerIdentity.PermissionUnavailable expected) {
            // The returned acknowledgement cannot retain the earlier caller.
        }
    }

    private void startOnline() throws Exception {
        asApp(owner, OWNER_PID);
        GmsD2Feature.on = false;
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "feature-off-listener");
        GmsD2Feature.on = true;
        PackageManagerAdapter.INSTALLED.remove(VENDING);
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "missing-owner-listener");
        var wrong = installation(VENDING, OWNER_UID, 101, GMS_PIN, 1);
        PackageManagerAdapter.INSTALLED.put(VENDING, wrong);
        PackageManagerAdapter.PROCESSES.put(OWNER_PID, wrong);
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "wrong-owner-listener");
        PackageManagerAdapter.INSTALLED.put(VENDING, owner);
        PackageManagerAdapter.PROCESSES.remove(OWNER_PID);
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "wrong-process-listener");
        PackageManagerAdapter.PROCESSES.put(OWNER_PID, owner);
        ActivityThread.application.applicationInfo().sourceDir = apk + ".stale";
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "wrong-path-listener");
        ActivityThread.application.applicationInfo().sourceDir = null;
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        check(D2UnixSocket.listens.get() == 0, "missing-path-listener");
        asApp(owner, OWNER_PID);
        String boundProcess = SchedulerBindProjection.bindProcess(VENDING, VENDING, appInfo(owner));
        check(VENDING.equals(boundProcess), "main-bind-process");
        D2RemoteServiceBindings.start(ActivityThread.application, boundProcess);
        D2RemoteServiceBindings.start(ActivityThread.application, boundProcess);
        await(() -> D2UnixSocket.accepting(D2SocketTransport.address(OWNER_UID, VENDING)), "owner-listener-ready");
        check(D2UnixSocket.listens.get() == 1, "idempotent-listener");
        asApp(caller, CALLER_PID);
    }

    private static final class Connection extends IServiceConnection.Stub {
        final CountDownLatch ready = new CountDownLatch(1);
        IBinder handle;
        public void connected(ComponentName name, IBinder service, IBinderSession session, boolean dead) {
            handle = service;
            ready.countDown();
        }
    }

    private void bindAndClose(String name) throws Exception {
        var manager = LocalServiceManager.getInstance();
        var connection = new Connection();
        var resolved = new ServiceTargetClassifier.Target(component(name), service(name));
        String action = actions.get(name);
        check(D2RemoteServiceBindings.bind(new Intent(action).setPackage(VENDING), resolved, connection,
                Context.BIND_AUTO_CREATE, null, caller.user()) == 1, "bind-start:" + name);
        check(connection.ready.await(7, TimeUnit.SECONDS) && connection.handle != null, "bind-ready:" + name);
        check(action.equals(manager.actions.poll()), "action-forward:" + name);
        var callback = new Binder() {
            @Override
            protected boolean onTransact(int code, Parcel request, Parcel reply, int flags) {
                if (code != 19 || Binder.getCallingUid() != OWNER_UID) return false;
                reply.writeInt(request.readInt() + 7);
                return true;
            }
        };
        var data = Parcel.obtain();
        data.writeStrongBinder(callback);
        data.writeInt(42);
        var reply = Parcel.obtain();
        check(connection.handle.transact(17, data, reply, 0) && reply.readInt() == 49
                && reply.readStrongBinder() == callback, "binder-roundtrip:" + name);
        check(D2RemoteServiceBindings.unbind(connection), "unbind-registration");
        var count = D2RemoteServiceBindings.class.getDeclaredField("clientBinds");
        count.setAccessible(true);
        check(count.getInt(null) == 0 && !D2RemoteServiceBindings.unbind(connection), "client-unbind");
        check(manager.released.poll(5, TimeUnit.SECONDS) != null
                && ServiceConnectionRegistry.getInstance().active() == 0, "server-unbind");
    }

    private void rejectedOnline(String name, String marker) throws Exception {
        var info = service(name);
        var target = new Target(new App(VENDING, OWNER_UID), component(name).flattenToShortString(),
                VENDING, info.exported, info.permission);
        try (var binding = D2AndroidHandleTransport.get().open(new App(CALLER, CALLER_UID),
                Kind.SERVICE, target, actions.get(name))) {
            check(!LocalServiceManager.getInstance().actions.isEmpty(), marker + ":ack-without-dispatch");
            throw new AssertionError(marker);
        } catch (SecurityException expected) {
            check(LocalServiceManager.getInstance().actions.isEmpty(), marker + ":no-dispatch");
        }
    }

    private void online() throws Exception {
        startOnline();
        for (String service : List.of("LicensingService", "InAppBillingService")) {
            bindAndClose(service);
        }
        callerManifest.requestedPermissions.clear();
        rejectedOnline("LicensingService", "missing-request-online");
        callerManifest.requestedPermissions.add(LICENSE);
        service("LicensingService").exported = false;
        rejectedOnline("LicensingService", "not-exported");
    }

    private void mainRejectsBackground() throws Exception {
        startOnline();
        rejectedOnline("BackgroundLicensingService", "main-cannot-dispatch-background");
    }

    private void background() throws Exception {
        asApp(owner, OWNER_PID);
        PackageManagerAdapter.PROCESS_NAMES.put(OWNER_PID, BACKGROUND);
        var info = appInfo(owner);
        GmsD2Feature.on = false;
        check(VENDING.equals(SchedulerBindProjection.bindProcess(VENDING, BACKGROUND, info)),
                "background-feature-off");
        GmsD2Feature.on = true;
        check(CALLER.equals(SchedulerBindProjection.bindProcess(CALLER, BACKGROUND, appInfo(caller))),
                "background-other-package");
        check(VENDING.equals(SchedulerBindProjection.bindProcess(VENDING, VENDING + ":other", info)),
                "background-only");
        var wrong = installation(VENDING, OWNER_UID, 101, GMS_PIN, 1);
        PackageManagerAdapter.INSTALLED.put(VENDING, wrong);
        check(VENDING.equals(SchedulerBindProjection.bindProcess(VENDING, BACKGROUND, info)),
                "background-wrong-signer");
        PackageManagerAdapter.INSTALLED.put(VENDING, owner);
        PackageManagerAdapter.PROCESS_NAMES.put(OWNER_PID, VENDING);
        check(VENDING.equals(SchedulerBindProjection.bindProcess(VENDING, BACKGROUND, info)),
                "background-wrong-process");
        PackageManagerAdapter.PROCESS_NAMES.put(OWNER_PID, BACKGROUND);
        info.sourceDir = apk + ".stale";
        check(VENDING.equals(SchedulerBindProjection.bindProcess(VENDING, BACKGROUND, info)),
                "background-wrong-apk");
        info.sourceDir = apk.toString();
        String boundProcess = SchedulerBindProjection.bindProcess(VENDING, BACKGROUND, info);
        check(BACKGROUND.equals(boundProcess), "background-bind-process");
        ActivityThread.boundProcess.set(boundProcess);
        D2RemoteServiceBindings.start(ActivityThread.application, boundProcess);
        await(() -> D2UnixSocket.accepting(D2SocketTransport.address(OWNER_UID, BACKGROUND)),
                "background-listener-ready");
        check(!D2UnixSocket.accepting(D2SocketTransport.address(OWNER_UID, VENDING)),
                "background-no-main-listener");
        asApp(caller, CALLER_PID);
        bindAndClose("BackgroundLicensingService");
    }

    private void commitCatalogue() throws Exception {
        startOnline();
        bindAndClose("LicensingService");
        var other = installation(OTHER, OWNER_UID + 2, 103, sha(callerKey), 1);
        var otherManifest = manifest(callerKey);
        declare(otherManifest, LICENSE, NORMAL_INSTANT, false);
        AndroidPackageResolver.MANIFESTS.put(OTHER, otherManifest);
        var reads = new AtomicInteger();
        PackageManagerAdapter.catalogue = () -> {
            reads.incrementAndGet();
            return List.of(row(owner), row(caller));
        };
        var target = new Target(new App(VENDING, OWNER_UID),
                component("LicensingService").flattenToShortString(), VENDING, true, LICENSE);
        var manager = LocalServiceManager.getInstance();
        var threads = ManagementFactory.getThreadMXBean();
        long lockOwner = Thread.currentThread().getId();
        FutureTask<Boolean> attempt = new FutureTask<>(() -> {
            try (var binding = D2AndroidHandleTransport.get().open(new App(CALLER, CALLER_UID),
                    Kind.SERVICE, target, actions.get("LicensingService"))) {
                return false;
            } catch (IOException expected) {
                return true;
            }
        });
        var client = new Thread(attempt, "late catalogue client");
        client.setDaemon(true);
        synchronized (manager) {
            client.start();
            await(() -> Arrays.stream(threads.getThreadInfo(threads.getAllThreadIds(), 24))
                    .filter(info -> info != null && info.getLockOwnerId() == lockOwner
                            && info.getThreadState() == Thread.State.BLOCKED)
                    .flatMap(info -> Arrays.stream(info.getStackTrace()))
                    .anyMatch(frame -> frame.getClassName().equals(
                            "adapter.activity.D2RemoteServiceBindings$RuntimeServices")
                            && frame.getMethodName().equals("beginServiceBind")),
                    "commit-waiting-for-service-lock");
            check(reads.get() >= 2 && !attempt.isDone(), "commit-authenticated-before-lock");
            PackageManagerAdapter.catalogue = () -> List.of(row(other), row(owner), row(caller));
        }
        boolean refused = attempt.get(7, TimeUnit.SECONDS);
        check(manager.actions.isEmpty(), "commit-no-dispatch");
        check(refused && ServiceConnectionRegistry.getInstance().active() == 0, "commit-refused");
    }

    private void listenerGeneration() throws Exception {
        asApp(owner, OWNER_PID);
        D2UnixSocket.onListen = () -> PackageManagerAdapter.INSTALLED.put(VENDING,
                installation(VENDING, OWNER_UID, 101, VENDING_PIN, 2));
        D2RemoteServiceBindings.start(ActivityThread.application, VENDING);
        String address = D2SocketTransport.address(OWNER_UID, VENDING);
        await(() -> !D2RemoteServiceBindings.isListening() || D2UnixSocket.accepting(address),
                "listener-generation-terminal");
        check(D2UnixSocket.listens.get() == 1 && !D2RemoteServiceBindings.isListening()
                && !D2UnixSocket.accepting(address), "listener-generation-drift");
    }

    private static String hostProcess(String pkg, String process) throws Exception {
        return hostProcess(pkg, process, null);
    }

    private static String hostProcess(String pkg, String process, String appProcess) throws Exception {
        var info = new ServiceInfo();
        info.packageName = pkg;
        info.name = pkg + ".Svc";
        info.processName = process;
        info.applicationInfo = new ApplicationInfo();
        info.applicationInfo.processName = appProcess;
        var method = D2RemoteServiceBindings.class.getDeclaredMethod("processName", ServiceInfo.class);
        method.setAccessible(true);
        return (String) method.invoke(null, info);
    }

    /** Both D2 ends name a GMS Chimera service's host the same way: GMS's one D2 process (PR-M1-a). */
    private void gmsHost() throws Exception {
        String gms = "com.google.android.gms";
        GmsD2Feature.on = true;
        for (String chimera : List.of(gms + ".persistent", gms + ".unstable", gms + ".ui", gms,
                gms + ":any-declared-label")) {
            check(gms.equals(hostProcess(gms, chimera)), "gms-chimera-host:" + chimera);
        }
        check(gms.equals(hostProcess(gms, gms + ".persistent", gms + ".host")),
                "gms-host-registered-process");
        check(BACKGROUND.equals(hostProcess(VENDING, BACKGROUND)), "gms-host-keeps-vending-background");
        check("com.google.android.gsf.x".equals(hostProcess("com.google.android.gsf", "com.google.android.gsf.x")),
                "gms-host-only-gms");
        GmsD2Feature.on = false;
        check((gms + ".persistent").equals(hostProcess(gms, gms + ".persistent")), "gms-host-feature-off");
        GmsD2Feature.on = true;
    }

    private void gmsSocketOwner(boolean wrongUid) throws Exception {
        String gms = "com.google.android.gms";
        // BMS and the verified APK agree on a signer, but it is Vending's signer.
        var impostor = installation(gms, OWNER_UID, 101, VENDING_PIN, 1);
        PackageManagerAdapter.INSTALLED.put(gms, impostor);
        PackageManagerAdapter.PROCESSES.put(OWNER_PID, impostor);
        AndroidPackageResolver.MANIFESTS.put(gms, manifest(official));
        if (wrongUid) {
            impostor = installation(gms, CALLER_UID + 1, 101, VENDING_PIN, 1);
        }
        asApp(impostor, OWNER_PID);
        String address = D2SocketTransport.address(OWNER_UID, gms);
        try (var listener = D2UnixSocket.listen(address)) {
            asApp(caller, CALLER_PID);
            var target = new Target(new App(gms, OWNER_UID), gms + "/Service", gms, true, null);
            try (var pending = D2AndroidHandleTransport.runtime().begin(
                    new App(CALLER, CALLER_UID), Kind.SERVICE, target, "")) {
                throw new AssertionError("unverified GMS socket accepted");
            } catch (IOException refused) {
                if (wrongUid) {
                    check("D2 service socket owner unverified".equals(refused.getMessage())
                                    && refused.getCause() instanceof SecurityException, "wrong-uid-reason");
                }
            }
            try (var accepted = listener.accept()) {
                check(accepted.receive(false) == null,
                        wrongUid ? "wrong-uid-received-hello" : "wrong-signer-received-hello");
            }
        }
    }

    private void reusedSocketPeer() throws Exception {
        String address = D2SocketTransport.address(OWNER_UID, VENDING);
        var lookups = new AtomicInteger();
        PackageManagerAdapter.afterProcessLookup = pid -> {
            if (lookups.incrementAndGet() == 2) {
                // The replacement still satisfies a fresh UID/PID/token lookup. The original
                // socket peer's lifetime evidence must nevertheless report that it exited.
                D2UnixSocket.retiredPeerPid = pid;
            }
        };
        asApp(owner, OWNER_PID);
        try (var listener = D2UnixSocket.listen(address)) {
            asApp(caller, CALLER_PID);
            var target = new Target(new App(VENDING, OWNER_UID), VENDING + "/Service", VENDING, true, null);
            try (var pending = D2AndroidHandleTransport.runtime().begin(
                    new App(CALLER, CALLER_UID), Kind.SERVICE, target, "")) {
                throw new AssertionError("recycled socket peer accepted");
            } catch (IOException refused) {
                check(lookups.get() == 2, "pid-reuse-window-not-exercised");
            }
            try (var accepted = listener.accept()) {
                check(accepted.receive(false) == null, "recycled-peer-received-hello");
            }
        }
    }

    private static ServiceInfo service(String pkg, String process, String appProcess, int uid, int flags) {
        var info = new ServiceInfo();
        info.packageName = pkg;
        info.name = pkg + ".Svc";
        info.processName = process;
        info.flags = flags;
        info.applicationInfo = new ApplicationInfo();
        info.applicationInfo.uid = uid;
        info.applicationInfo.processName = appProcess;
        return info;
    }

    // Reflection: the --contrast-return-base replay compiles these fixtures against an older tree.
    private static boolean local(boolean d2, String own, String self, ServiceInfo si) throws Exception {
        var decide = ClassifierProjection.class.getDeclaredMethod("resolvedKind", boolean.class, String.class,
                String.class, ComponentName.class, ServiceInfo.class, int.class,
                java.util.function.BooleanSupplier.class);
        decide.setAccessible(true);
        return decide.invoke(null, d2, own, self, new ComponentName(si.packageName, si.name), si, OWNER_UID,
                (java.util.function.BooleanSupplier) () -> false).toString().equals("LOCAL_ANDROID");
    }

    private static boolean rejectsExternalFlag(long flags, ServiceInfo si) throws Exception {
        var method = D2RemoteServiceBindings.class.getDeclaredMethod("rejectsExternalFlag", long.class,
                ServiceInfo.class);
        method.setAccessible(true);
        return (Boolean) method.invoke(null, flags, si);
    }

    private static int localBindRefusal(long flags, ServiceInfo si, String instance, int user) throws Exception {
        var method = D2RemoteServiceBindings.class.getDeclaredMethod("localBindRefusal", long.class,
                ServiceInfo.class, String.class, int.class);
        method.setAccessible(true);
        return (Integer) method.invoke(null, flags, si, instance, user);
    }

    /** PR-M1-a: the production classifier decision (ServiceTargetClassifier.resolvedKind). */
    private void gmsClassifier() throws Exception {
        String gms = "com.google.android.gms";
        check(local(true, gms, gms, service(gms, gms + ".persistent", null, OWNER_UID, 0)),
                "gms-classifier-chimera-local");
        check(local(true, gms, gms, service(gms, gms + ".ui", gms + ".host", OWNER_UID, 0)),
                "gms-classifier-registered-process");
        check(!local(false, gms, gms, service(gms, gms + ".persistent", null, OWNER_UID, 0)),
                "gms-classifier-feature-off");
        check(!local(true, gms, gms, service(gms, gms + ".persistent", null, OWNER_UID,
                ServiceInfo.FLAG_ISOLATED_PROCESS)), "gms-classifier-isolated");
        check(!local(true, gms, gms, service(gms, gms + ".persistent", null, OWNER_UID + 7, 0)),
                "gms-classifier-other-uid");
        check(!local(true, VENDING, VENDING, service(VENDING, BACKGROUND, null, OWNER_UID, 0)),
                "gms-classifier-keeps-vending-background");
        var plain = service(gms, gms + ".persistent", null, OWNER_UID, 0);
        var external = service(gms, gms + ".persistent", null, OWNER_UID, ServiceInfo.FLAG_EXTERNAL_SERVICE);
        check(rejectsExternalFlag(Context.BIND_EXTERNAL_SERVICE_LONG, plain)
                && rejectsExternalFlag(Integer.toUnsignedLong(Context.BIND_EXTERNAL_SERVICE), plain),
                "external-flag-refused");
        check(!rejectsExternalFlag(Context.BIND_EXTERNAL_SERVICE_LONG, external)
                && !rejectsExternalFlag(Context.BIND_AUTO_CREATE, plain), "external-flag-allowed");
        // The in-process route refuses what the D2 route refused for a Chimera service it now hosts.
        asApp(owner, OWNER_PID);
        int ownUser = owner.user();
        check(localBindRefusal(Context.BIND_EXTERNAL_SERVICE_LONG, plain, null, ownUser) == -1,
                "local-external-refused");
        check(localBindRefusal(Context.BIND_AUTO_CREATE, plain, "named", ownUser) == 0, "local-instance-refused");
        check(localBindRefusal(Context.BIND_AUTO_CREATE, plain, null, ownUser + 1) == 0, "local-user-refused");
        check(localBindRefusal(Context.BIND_AUTO_CREATE, plain, null, ownUser) == 1, "local-plain-admitted");
        check(localBindRefusal(0, plain, null, ownUser) == 0, "local-no-auto-create-refused");
        check(localBindRefusal(0, service(gms, gms, null, OWNER_UID, 0), null, ownUser) == 1,
                "local-main-process-no-auto-create-unchanged");
        var main = service(gms, gms, null, OWNER_UID, 0);
        check(localBindRefusal(Context.BIND_AUTO_CREATE, main, "named", ownUser + 1) == 1,
                "local-main-process-unchanged");
        GmsD2Feature.on = false;
        check(localBindRefusal(Context.BIND_AUTO_CREATE, plain, "named", ownUser) == 1, "local-d2-off-unchanged");
        GmsD2Feature.on = true;
    }

    public static void main(String[] args) throws Exception {
        var test = new LicensingBindTest(Path.of(args[0]), Path.of(args[1]));
        switch (args[2]) {
            case "admission" -> test.admission();
            case "online" -> test.online();
            case "background" -> test.background();
            case "main-rejects-background" -> test.mainRejectsBackground();
            case "commit-catalogue" -> test.commitCatalogue();
            case "listener-generation" -> test.listenerGeneration();
            case "gms-host" -> test.gmsHost();
            case "gms-classifier" -> test.gmsClassifier();
            case "gms-socket-uid" -> test.gmsSocketOwner(true);
            case "gms-socket-signer" -> test.gmsSocketOwner(false);
            case "socket-peer-reused" -> test.reusedSocketPeer();
            default -> throw new IllegalArgumentException(args[2]);
        }
        System.out.println("PASS " + args[2]);
    }
}
