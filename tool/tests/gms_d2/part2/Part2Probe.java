package adapter.packagemanager;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2OperationPermission;
import adapter.activity.D2ServiceRouter;
import adapter.activity.PeerPermissionProbe;
import adapter.activity.PermissionEntryProbe;
import adapter.activity.ProviderEntryProbe;
import adapter.activity.ScopeFixture;
import adapter.activity.SessionProbe;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Binder;
import android.os.Process;

import java.util.concurrent.atomic.AtomicInteger;

/** Exact adapter entrypoints with controlled host installation, token and provider facts. */
public final class Part2Probe {
    private static final String SETTINGS = "settings";
    private static final String GSERVICES = "com.google.android.gsf.gservices";
    private static final String CAMERA = "android.permission.CAMERA";
    private static final String INTERNET = "android.permission.INTERNET";
    private static final String WAKE = "android.permission.WAKE_LOCK";
    private static final String BOOT = "android.permission.RECEIVE_BOOT_COMPLETED";
    private static final int USER = android.os.UserHandle.getUserId(Process.myUid());
    private static final int PEER_UID = 20010054;
    private static final int PEER_PID = 9;
    private static BmsInstallationIdentity own;
    private static BmsInstallationIdentity peer;

    private static void check(boolean ok, String name) {
        if (!ok) throw new AssertionError(name);
        System.out.println("PASS " + name);
    }

    @FunctionalInterface
    private interface Checked {
        void run() throws Exception;
    }

    private static boolean denied(Checked call) throws Exception {
        try {
            call.run();
            return false;
        } catch (SecurityException expected) {
            return true;
        }
    }

    private static void observer(String authority, boolean core) {
        var service = new adapter.contentprovider.ObserverRegistrationProbe();
        var watcher = new android.database.IContentObserver() {};
        int before = GmsProviderDirectory.reads;
        if (core) {
            DeltaProbe.provider(own);
        } else {
            GmsProviderDirectory.ordinary = true;
            GmsProviderDirectory.ownerReadFailure = new GmsProviderDirectory.IncompleteProviderCatalogue();
            AndroidPackageResolver.ownSettingsAbsent = true;
        }
        if (authority.equals(GSERVICES) && !core) {
            boolean rejected;
            try {
                service.registerContentObserver(Uri.parse("content://" + authority + (authority.equals(SETTINGS) ? "/global/window_animation_scale" : "/data")), false, watcher, USER, Process.myUid());
                rejected = false;
            } catch (IllegalStateException | SecurityException expected) {
                rejected = true;
            }
            check(rejected && service.size() == 0, "N-21a-unverified-gms-rejected");
            return;
        }
        boolean accepted;
        try {
            service.registerContentObserver(Uri.parse("content://" + authority + (authority.equals(SETTINGS) ? "/global/window_animation_scale" : "/data")), false, watcher, USER, Process.myUid());
            accepted = service.size() == 1;
        } catch (IllegalStateException | SecurityException rejected) {
            accepted = false;
        }
        check(accepted && (!core || GmsProviderDirectory.reads > before),
                core ? "P-21b-core-directory-checked" : "P-21a-local-settings-registered");
    }

    private static void permissions(String name) throws Exception {
        var ams = new PermissionEntryProbe();
        switch (name) {
            case "P-22a" -> check(ams.checkPermission(CAMERA, Process.myPid(), Process.myUid()) == 0,
                    "P-22a-granted-self-camera");
            case "P-22b" -> check(new adapter.packagemanager.UidPermissionProbe().checkUidPermission(
                    Process.myUid(), INTERNET, 0) == 0, "P-22b-granted-self-uid-only");
            case "N-22a" -> {
                for (int state : new int[]{-1, -2}) {
                    adapter.appops.AppOpsManagerAdapter.state = state;
                    check(ams.checkPermission(CAMERA, Process.myPid(), Process.myUid()) == -1,
                            "N-22a-camera-oh-" + state);
                    check(new adapter.packagemanager.UidPermissionProbe().checkUidPermission(
                            Process.myUid(), INTERNET, 0) == -1, "N-22a-internet-oh-" + state);
                }
            }
            case "N-22b" -> {
                Binder.uid = PEER_UID;
                Binder.pid = PEER_PID;
                ScopeFixture.install(PEER_UID, PEER_PID, peer.packageName);
                check(ams.checkPermission(INTERNET, -1, Process.myUid()) == -1,
                        "N-22b-remote-self-sentinel-rejected");
                check(ams.checkPermission(CAMERA, PEER_PID, PEER_UID) == -1,
                        "N-22b-foreign-app-op-rejected");
                long identity = Binder.clearCallingIdentity();
                try {
                    check(ams.checkPermission(CAMERA, Process.myPid(), Process.myUid()) == 0,
                            "P-22-cleared-identity-self-check");
                } finally {
                    Binder.restoreCallingIdentity(identity);
                }
            }
            default -> throw new AssertionError("incorrect permission test selection");
        }
    }

    private static void manifest(String name) {
        boolean available = !name.equals("N-23c");
        String permission = name.equals("N-23a") ? BOOT : WAKE;
        var actual = PeerPermissionProbe.mapped(permission, name.equals("N-23b"), available);
        D2OperationPermission.Decision expected = switch (name) {
            case "P-23a" -> D2OperationPermission.Decision.GRANTED;
            case "N-23c" -> D2OperationPermission.Decision.UNKNOWN;
            default -> D2OperationPermission.Decision.DENIED;
        };
        check(actual == expected, name + "-exact-manifest-decision");
    }

    private static void leases(String name) throws Exception {
        var ams = new ProviderEntryProbe();
        var target = DeltaProbe.provider(peer);
        var token = new Binder();
        AtomicInteger opened = new AtomicInteger(), closed = new AtomicInteger();
        GmsM403Runtime.openBinding = () -> {
            opened.incrementAndGet();
            return new D2HandleTransport.Binding<android.os.IBinder>() {
                private final Binder binder = new Binder();
                private boolean alive = true;
                public android.os.IBinder handle() { return binder; }
                public D2ServiceRouter.Peer peer() { return new D2ServiceRouter.Peer(PEER_UID, PEER_PID); }
                public boolean isAlive() { return alive; }
                public void close() {
                    if (alive) {
                        alive = false;
                        closed.incrementAndGet();
                    }
                }
            };
        };
        switch (name) {
            case "N-24a" -> {
                adapter.appops.AppOpsManagerAdapter.state = -1;
                check(denied(() -> ams.getContentProviderExternal("a", USER, token, null))
                        && opened.get() == 0, "N-24a-unauthorized-no-lease");
            }
            case "N-24b" -> check(denied(() -> ams.getContentProviderExternal("a", USER, null, null))
                    && opened.get() == 0, "N-24b-null-token-no-lease");
            case "P-24a" -> {
                boolean success = true;
                for (int i = 0; i < 150; i++) {
                    try {
                        if (ams.getContentProviderExternal("a", USER, token, null) == null) {
                            success = false;
                            break;
                        }
                    } catch (IllegalStateException limit) {
                        if (!"Provider connection limit".equals(limit.getMessage())) throw limit;
                        success = false;
                        break;
                    }
                    if (i == 0) {
                        ams.removeContentProviderExternal("wrong", token);
                        ams.removeContentProviderExternal("a", new Binder());
                        ams.removeContentProviderExternalAsUser("a", token, USER + 1);
                        Binder.uid = PEER_UID;
                        try {
                            ams.removeContentProviderExternal("a", token);
                        } finally {
                            Binder.uid = own.uid;
                        }
                        check(closed.get() == 0, "N-24-other-key-does-not-close");
                    }
                    if ((i & 1) == 0) ams.removeContentProviderExternal("a", token);
                    else ams.removeContentProviderExternalAsUser("a", token, USER);
                }
                check(success && opened.get() == 150 && closed.get() == 150,
                        "P-24a-all-150-bindings-closed");
                ams.removeContentProviderExternal("a", token);
                check(closed.get() == 150, "P-24-idempotent-after-release");
            }
            case "P-24b" -> {
                GmsM403Runtime.providersUsed = false;
                GmsProviderDirectory.selected = target;
                GmsProviderDirectory.ownerReadFailure = new IllegalStateException("fixture-resolution-failure");
                boolean sawResolverFailure = false;
                try {
                    ams.getContentProviderExternal("a", USER, token, null);
                } catch (IllegalStateException failure) {
                    sawResolverFailure = "fixture-resolution-failure".equals(failure.getMessage());
                }
                check(sawResolverFailure && GmsM403Runtime.providersUsed, "P-24b-mark-precedes-resolution");
            }
            default -> throw new AssertionError("incorrect lease test selection");
        }
    }

    private static void packageUid(String name) {
        String ordinary = "ordinary";
        String system = "system";
        DeltaProbe.row(ordinary, 20010101, "");
        DeltaProbe.row(system, 20010102, "");
        GmsBmsCatalogue.rows.put(system, new GmsBmsCatalogue.Entry(
                new BmsInstallationIdentity(system, 20010102, 10, 11, "/system/app/system/base.apk", "test-signer"), ""));
        GmsModernMetadata.apks.get(peer.packageName).queries.addAll(java.util.List.of(ordinary, system));
        Binder.uid = PEER_UID;
        Binder.pid = PEER_PID;
        ScopeFixture.install(PEER_UID, PEER_PID, peer.packageName);
        var pm = new PackageManagerAdapter();
        switch (name) {
            case "N-26a" -> check(pm.getPackageUid(ordinary, PackageManager.MATCH_SYSTEM_ONLY, USER)
                    == Process.INVALID_UID, "N-26a-ordinary-matches-no-system");
            case "P-26a" -> check(pm.getPackageUid(ordinary, 0, USER) == 20010101,
                    "P-26a-visible-ordinary-uid");
            case "P-26b" -> check(pm.getPackageUid(system, PackageManager.MATCH_SYSTEM_ONLY, USER) == 20010102,
                    "P-26b-visible-system-uid");
            case "P-26-user0" -> check(pm.getPackageUid(ordinary, 0, 0) == 20010101,
                    "P-26-user0-system-alias-admitted");
            case "N-26-user" -> {
                DeltaProbe.row("other-user", 20110101, "");
                GmsModernMetadata.apks.get(peer.packageName).queries.add("other-user");
                check(pm.getPackageUid("other-user", 0, USER) == Process.INVALID_UID,
                        "N-26-other-android-user-uid");
            }
            default -> throw new AssertionError("incorrect package UID test selection");
        }
    }

    public static void main(String[] args) throws Exception {
        own = DeltaProbe.row(DeltaProbe.GMS, Process.myUid(),
                "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402");
        peer = DeltaProbe.row(DeltaProbe.PLAY, PEER_UID, DeltaProbe.PIN);
        GmsM403Runtime.own = own;
        GmsM403Flags.on = true;
        Binder.uid = own.uid;
        Binder.pid = Process.myPid();
        String name = args[0];
        switch (name) {
            case "P-21a" -> observer(SETTINGS, false);
            case "P-21b" -> observer(GSERVICES, true);
            case "N-21a" -> observer(GSERVICES, false);
            case "P-22a", "P-22b", "N-22a", "N-22b" -> permissions(name);
            case "P-23a", "N-23a", "N-23b", "N-23c" -> manifest(name);
            case "N-24a", "N-24b", "P-24a", "P-24b" -> leases(name);
            case "N-26a", "P-26a", "P-26b", "N-26-user", "P-26-user0" -> packageUid(name);
            case "P-25a", "N-25a" -> SessionProbe.run(DeltaProbe.provider(own),
                    new D2ServiceRouter.App(peer.packageName, peer.uid), name.equals("N-25a"));
            default -> throw new AssertionError("incorrect control selection: " + name);
        }
    }
}
