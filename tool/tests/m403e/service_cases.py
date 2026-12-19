"""Gmail's authenticated D2 Service scenarios for the M4-03E host suite."""
from pathlib import Path

from host_p27_delta_pr3_test import method
from m403e import service_fixtures


SCENARIOS = (
    "ordinary", "unscoped-lookup", "scoped-lookup", "visibility-revoked", "wrong-handshake",
    "provider-gmail-denied", "empty-filter", "failed-ces-subscribe", "scoped-registration", "delivery", "vending-scope",
    "bad-registration-signer", "unknown-registration-owner", "wrapped-receiver", "split-binder",
    "catalogue-drift", "peer-exit-query", "peer-update-query", "peer-update-add",
)

INSTALLATION = """
        static int gmailUpdate=2;
        static Runnable onGmailInstallationRead, onCatalogueRead;
        static String nativeGetD2Installation(int uid, String pkg) {
            boolean gmail=pkg.equals(ServiceProbe.GMAIL) && uid==ServiceProbe.GMAIL_UID;
            boolean maps=pkg.equals(ServiceProbe.MAPS) && uid==ServiceProbe.GMAIL_UID+1;
            boolean owner=pkg.equals(android.app.ActivityThread.currentPackageName()) && uid==Process.myUid();
            if (!gmail && !maps && !owner) return null;
            if (gmail && onGmailInstallationRead != null) onGmailInstallationRead.run();
            try {
                String signer=owner ? new org.json.JSONObject(self).getString("fingerprint") : ServiceProbe.CORE;
                return new org.json.JSONObject().put("bundle",pkg).put("uid",uid).put("user",uid/200000)
                        .put("token",uid).put("path","/data/app/"+pkg)
                        .put("fingerprint",signer)
                        .put("installTime",1).put("updateTime",gmail ? gmailUpdate : 2).put("version",20)
                        .put("members",new org.json.JSONArray().put(pkg)).toString();
            } catch (org.json.JSONException failure) { throw new AssertionError(failure); }
        }
        public static boolean matchesProcess(int pid,int uid,int token,String bundle) {
            return uid==token && switch(pid) {
                case 9 -> uid==20010056 && bundle.equals("com.google.android.gm");
                case 7 -> uid==20010057 && bundle.equals("com.google.android.apps.maps");
                case 10 -> uid==20010053 && bundle.equals(android.app.ActivityThread.currentPackageName());
                default -> false;
            };
        }
"""

DYNAMIC_HEADER = """
        package adapter.broadcast;
        import adapter.activity.*;
        import adapter.core.*;
        import adapter.contentprovider.OwnSyncThreads;
        import adapter.packagemanager.*;
        import adapter.packagemanager.PackageManagerAdapter.ScopedD2Peer;
        import android.content.*;
        import android.os.Binder;
        import android.os.Bundle;
        import android.os.IBinder;
        import android.os.Process;
        import android.os.SystemClock;
        import java.io.IOException;
        import java.util.*;
        import java.util.concurrent.TimeUnit;
        public final class D2DynamicBroadcasts {
            private static final String KIND="dynamic";
            private static final List<Entry> entries=new ArrayList<>();
            private static volatile D2HandleTransport.Registration publication;
            public static int count() {return entries.size();}
"""

SIGNATURES = (
    "private static final class Entry", "public static boolean handles(",
    "public static synchronized void prepare(", "public static void add(",
    "private static ScopedD2Peer scopedSelfRegistration(", "private static boolean currentRegistrationPeer(",
    "private static SecurityException scopeDenied(", "public static void send(",
)


def configure(files, texts, dynamic):
    pm_name = "adapter.packagemanager.PackageManagerAdapter"
    capture_entry = "public static ScopedD2Peer capture(int user) {"
    pm = files[pm_name]
    if pm.count(capture_entry) != 1:
        raise ValueError("ScopedD2Peer.capture() observer anchor is not unique")
    pm = pm.replace(
        capture_entry,
        "static int testCaptureCalls;\n        " + capture_entry + "\n            testCaptureCalls++;",
        1,
    )
    files[pm_name] = pm.replace(
        'static String nativeGetD2Installation(int uid,String name){throw new AssertionError("unscoped identity query");}',
        INSTALLATION,
    ).replace(
        "static String nativeGetAndroidCatalogue(String name){catalogueReads++;return catalogue;}",
        """static String nativeGetAndroidCatalogue(String name) {
            catalogueReads++;
            if (onCatalogueRead != null) onCatalogueRead.run();
            return catalogue;
        }""",
    )
    files["adapter.core.AdapterLog"] = """
        package adapter.core;
        public final class AdapterLog {
            public static int unknowns, scopedOwnerUnknowns;
            public static void w(String tag,String msg) {
                if (msg.startsWith("UNKNOWN ")) unknowns++;
                if (tag.equals("OH_D2Dynamic") && msg.equals("UNKNOWN scoped receiver owner")) scopedOwnerUnknowns++;
            }
            public static final java.util.concurrent.CountDownLatch dispatchDone=new java.util.concurrent.CountDownLatch(1);
            public static volatile String dispatchReceipt;
            public static void i(String tag,String msg) {
                if (tag.equals("OH_D2Dynamic") && msg.startsWith("queued=")) {
                    dispatchReceipt=msg;
                    dispatchDone.countDown();
                }
            }
            public static void d(String tag,String msg) {}
            public static void e(String tag,String msg) {}
        }
    """
    body = texts[dynamic]
    workers = next(line for line in body.splitlines() if line.strip().startswith(
        "private static final adapter.contentprovider.LiveCallbackTasks workers="))
    files["adapter.broadcast.D2DynamicBroadcasts"] = DYNAMIC_HEADER + workers + "\n".join(
        method(body, signature) for signature in SIGNATURES) + "}"
    files["adapter.packagemanager.ServiceProbe"] = Path(__file__).with_name("ServiceProbe.java").read_text()
    return service_fixtures.configure(files, texts)
