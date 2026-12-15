package adapter.packagemanager;

import adapter.activity.ActivityManagerAdapter;
import adapter.activity.AppSchedulerBridge;
import adapter.activity.D2OperationPermission;
import adapter.activity.DispatchProbe;
import adapter.broadcast.D2DynamicBroadcasts;
import adapter.broadcast.ManifestProcessLauncher.LaunchRequest;
import adapter.core.AdapterLog;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.PackageManagerAdapter.ScopedD2Peer;
import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.content.IIntentReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemProperties;
import android.os.UserHandle;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONObject;

public final class ServiceProbe {
    static final String GMS = "com.google.android.gms";
    static final String GMAIL = "com.google.android.gm";
    static final String MAPS = "com.google.android.apps.maps";
    static final String VENDING = "com.android.vending";
    static final String CORE = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String GMS_SIGNER = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final int GMAIL_UID = 20010056;
    static final int GMAIL_PID = 9;
    static final PackageManagerAdapter PM = new PackageManagerAdapter();
    static final ActivityManagerAdapter AMS = new ActivityManagerAdapter();
    static final IntentFilter FILTER = new IntentFilter(LaunchRequest.CHECKIN_COMPLETE);
    static int delivered, protectedDeliveries;

    interface Checked { void run() throws Exception; }

    static final class Receiver extends IIntentReceiver.Stub {
        private final boolean requiresPermission;

        Receiver(boolean requiresPermission) { this.requiresPermission = requiresPermission; }

        @Override
        public void performReceive(Intent intent, int code, String data, Bundle extras,
                boolean ordered, boolean sticky, int user) {
            if (requiresPermission) protectedDeliveries++;
            else delivered++;
        }
    }

    // A Binder-shaped wrapper is not an IIntentReceiver.Stub owned by the process.
    static final class WrappedReceiver extends Binder implements IIntentReceiver {
        public IBinder asBinder() { return this; }
    }

    static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    static void denied(Checked call) throws Exception {
        try { call.run(); }
        catch (SecurityException expected) { return; }
        throw new AssertionError("unauthorized registration succeeded");
    }

    static JSONObject row(String pkg, int uid, String signer) throws Exception {
        return new JSONObject().put("name", pkg).put("uid", uid).put("codePath", "/data/app/" + pkg)
                .put("installTime", 1).put("updateTime", 2).put("versionCode", 20)
                .put("enabled", true).put("fingerprint", signer);
    }

    static void service(Checked call) throws Exception {
        DispatchProbe.service(GMAIL, GMAIL, GMAIL_UID, GMAIL_PID, () -> {
            require(D2OperationPermission.hasOperationScope(), "Gmail Service caller scope missing after ACK");
            require(GMAIL.equals(D2OperationPermission.authenticatedPackage()), "Gmail Service caller identity missing");
            require(D2OperationPermission.authenticatedProviderPackage(null) == null, "Service acquired Provider authority");
            require(Binder.getCallingUid() == GMAIL_UID && Binder.getCallingPid() == GMAIL_PID, "Binder caller differs from Gmail peer");
            try { call.run(); }
            catch (RuntimeException e) { throw e; }
            catch (Exception e) { throw new AssertionError(e); }
        });
        require(!D2OperationPermission.hasOperationScope(), "Service scope not cleared");
        require(Binder.getCallingUid() == Process.myUid() && Binder.getCallingPid() == Process.myPid(),
                "Service Binder identity not restored");
    }

    static void register(String owner, IIntentReceiver receiver, String permission, int user) throws Exception {
        register(owner, receiver, FILTER, permission, user);
    }

    static void register(String owner, IIntentReceiver receiver, IntentFilter filter, String permission, int user)
            throws Exception {
        AMS.registerReceiverWithFeature(null, owner, null, null, receiver, filter, permission, user, 0);
    }

    static void register(String owner, int user) throws Exception {
        register(owner, new Receiver(false), null, user);
    }

    static int publish(String owner, int user) throws Exception {
        return AMS.broadcastIntentWithFeature(null, null, new Intent(LaunchRequest.CHECKIN_COMPLETE, owner),
                null, null, 0, null, null, null, null, null, AppOpsManager.OP_NONE, null, false, false, user);
    }

    static void deniedHandshake(String kernelPackage, int uid, int pid) throws Exception {
        try {
            DispatchProbe.service(GMAIL, kernelPackage, uid, pid, () -> {
                throw new AssertionError("unverified handshake reached Service Binder");
            });
        } catch (IOException | SecurityException expected) { return; }
        throw new AssertionError("unverified Service handshake was ACKed");
    }

    static void run(String name) throws Exception {
        String owner = switch (name) {
            case "ordinary" -> MAPS;
            case "vending-scope" -> VENDING;
            default -> GMS;
        };
        String signer = owner.equals(GMS) ? GMS_SIGNER : CORE;
        if (name.equals("bad-registration-signer")) signer = "wrong-signer";
        JSONObject self = row(owner, Process.myUid(), signer);
        JSONObject gmail = row(GMAIL, GMAIL_UID, CORE);
        if (name.equals("catalogue-drift")) gmail.put("updateTime", 21);
        JSONArray rows = new JSONArray().put(self).put(gmail);
        if (name.equals("scoped-lookup")) rows.put(row(MAPS, GMAIL_UID + 1, CORE));
        PackageManagerAdapter.self = self.toString();
        String state = name.equals("unknown-registration-owner") ? "INCOMPLETE" : "COMPLETE_CATALOGUE";
        PackageManagerAdapter.catalogue = new JSONObject().put("status", state).put("packages", rows).toString();
        ActivityThread.name = ActivityThread.process = owner;
        AppSchedulerBridge.bind(owner, true);
        int user = UserHandle.getUserId(Process.myUid());

        switch (name) {
            case "ordinary" -> {
                require(PM.getPackagesForUid(GMAIL_UID) == null, "ordinary app received foreign package names");
                require(PackageManagerAdapter.catalogueReads == 0, "ordinary app reached BMS catalogue");
            }
            case "unscoped-lookup" -> {
                Binder.uid = GMAIL_UID;
                Binder.pid = GMAIL_PID;
                require(!D2OperationPermission.hasOperationScope(), "unscoped lookup already has a scope");
                int initialCaptures = ScopedD2Peer.testCaptureCalls;
                int ownerReads = PackageManagerAdapter.ownerReads;
                require(PM.getPackagesForUid(GMAIL_UID) == null, "unscoped peer resolved a foreign UID");
                int captures = ScopedD2Peer.testCaptureCalls - initialCaptures;
                require(captures == 0, "unscoped lookup entered ScopedD2Peer.capture(): calls=" + captures);
                require(PackageManagerAdapter.ownerReads == ownerReads && PackageManagerAdapter.catalogueReads == 0,
                        "unscoped peer reached BMS");
            }
            case "scoped-lookup" -> service(() -> {
                int initialCaptures = ScopedD2Peer.testCaptureCalls;
                require(Arrays.equals(PM.getPackagesForUid(GMAIL_UID), new String[]{GMAIL}), "proved Gmail peer not resolved");
                require(ScopedD2Peer.testCaptureCalls - initialCaptures == 1,
                        "scoped Gmail lookup did not observe exactly one ScopedD2Peer.capture() entry");
                require(PM.getPackagesForUid(GMAIL_UID + 1) == null, "Gmail peer resolved another app UID");
            });
            case "visibility-revoked" -> service(() -> {
                int initialCatalogue = PackageManagerAdapter.catalogueReads;
                boolean[] revoked = {false};
                PackageManagerAdapter.onGmailInstallationRead = () -> {
                    boolean recheckingPeer = StackWalker.getInstance().walk(frames -> frames.anyMatch(frame ->
                            frame.getClassName().equals(PackageManagerAdapter.ScopedD2Peer.class.getName())
                                    && frame.getMethodName().equals("isCurrent")));
                    if (recheckingPeer && !revoked[0]) {
                        require(PackageManagerAdapter.catalogueReads > initialCatalogue && SystemProperties.visibility,
                                "visibility did not reach an enabled post-catalogue peer recheck");
                        SystemProperties.visibility = false;
                        revoked[0] = true;
                    }
                };
                String[] packages = PM.getPackagesForUid(GMAIL_UID);
                require(revoked[0] && !SystemProperties.visibility, "visibility did not change in final peer check");
                require(packages == null, "packages returned after visibility revocation: " + Arrays.toString(packages));
            });
            case "wrong-handshake" -> {
                deniedHandshake(MAPS, GMAIL_UID + 1, 7);
                deniedHandshake(GMAIL, GMAIL_UID, 19);
                require(!D2OperationPermission.hasOperationScope(), "rejected handshake installed a scope");
            }
            case "provider-gmail-denied" -> require(!GmsPackageTrust.provider(
                    GmsPackageTrust.currentIdentity(GMAIL), GmsM403Runtime.session().identity, true),
                    "Gmail became eligible for a Provider scope");
            case "empty-filter" -> service(() -> {
                register(owner, new Receiver(false), new IntentFilter(), null, user);
                require(ActivityManagerAdapter.subscribeCalls == 0 && D2DynamicBroadcasts.count() == 0,
                        "empty filter reached CES or registered a receiver");
            });
            case "failed-ces-subscribe" -> service(() -> {
                ActivityManagerAdapter.subscribeRc = -1;
                register(owner, user);
                require(ActivityManagerAdapter.subscribeCalls == 1, "CES failure input not observed");
                require(D2DynamicBroadcasts.count() == 0, "receiver committed after CES subscribe failure");
            });
            case "scoped-registration", "delivery" -> {
                if (name.equals("delivery")) GmsM403Runtime.installTransport(DispatchProbe.receiverLoopback());
                service(() -> {
                    try {
                        register(owner, user);
                        if (name.equals("delivery")) {
                            register(owner, new Receiver(true), "test.permission.UNPROVEN", user);
                            register(owner, new Receiver(false), new IntentFilter(LaunchRequest.GSERVICES_CHANGED), null, user);
                        }
                    } catch (SecurityException rejected) {
                        throw new AssertionError("Gmail Service registration rejected through AMS", rejected);
                    }
                    denied(() -> register(owner, user + 1));
                });
                Binder.uid = GMAIL_UID;
                Binder.pid = GMAIL_PID;
                denied(() -> register(owner, user));
                Binder.uid = Process.myUid();
                Binder.pid = Process.myPid();
                int expectedCount = name.equals("delivery") ? 3 : 1;
                require(D2DynamicBroadcasts.count() == expectedCount, "registration count changed after scope or user rejection");
                if (name.equals("delivery")) {
                    denied(() -> DispatchProbe.deliver(GMAIL, GMAIL_UID, GMAIL_PID));
                    require(delivered == 0 && protectedDeliveries == 0, "foreign sender delivered a receiver callback");
                    require(publish(owner, user) == 0, "AMS dynamic broadcast was not accepted");
                    require(AdapterLog.dispatchDone.await(4, TimeUnit.SECONDS), "AMS did not dispatch live dynamic broadcast");
                    require("queued=1 some_endpoints_unknown=false".equals(AdapterLog.dispatchReceipt),
                            "live queue result differs: " + AdapterLog.dispatchReceipt);
                    require(delivered == 1 && protectedDeliveries == 0, "endpoint did not enforce receiver permissions");
                }
            }
            case "vending-scope", "bad-registration-signer", "unknown-registration-owner" -> {
                service(() -> denied(() -> register(owner, user)));
                require(D2DynamicBroadcasts.count() == 0, "unverified owner registered a receiver");
                if (name.equals("unknown-registration-owner")) {
                    require(AdapterLog.scopedOwnerUnknowns == 1, "missing scoped receiver owner UNKNOWN");
                }
            }
            case "wrapped-receiver", "split-binder" -> service(() -> {
                IIntentReceiver receiver = name.equals("wrapped-receiver") ? new WrappedReceiver() : new IIntentReceiver.Stub() {
                    @Override public IBinder asBinder() { return new Binder(); }
                };
                denied(() -> register(owner, receiver, null, user));
                require(D2DynamicBroadcasts.count() == 0, "nonlocal receiver registered");
            });
            case "catalogue-drift" -> service(() ->
                    require(PM.getPackagesForUid(GMAIL_UID) == null, "lookup accepted a changed catalogue installation"));
            case "peer-exit-query", "peer-update-query" -> service(() -> {
                int first = PackageManagerAdapter.catalogueReads;
                PackageManagerAdapter.onCatalogueRead = () -> {
                    if (PackageManagerAdapter.catalogueReads == first + 4) {
                        if (name.equals("peer-exit-query")) DispatchProbe.expirePeer();
                        else PackageManagerAdapter.gmailUpdate++;
                    }
                };
                require(PM.getPackagesForUid(GMAIL_UID) == null && PackageManagerAdapter.catalogueReads >= first + 4,
                        "lookup accepted a changed or dead peer");
            });
            case "peer-update-add" -> service(() -> {
                PackageManagerAdapter.onCatalogueRead = () -> PackageManagerAdapter.gmailUpdate++;
                denied(() -> register(owner, user));
                require(D2DynamicBroadcasts.count() == 0, "changed peer added a receiver");
            });
            default -> throw new IllegalArgumentException(name);
        }
    }

    public static void main(String[] args) throws Exception {
        try {
            run(args[0]);
            System.out.println("PASS " + args[0]);
        } catch (AssertionError failure) {
            System.err.println("BEHAVIOR_FAIL " + args[0] + ": " + failure.getMessage());
            System.exit(10);
        }
    }
}
