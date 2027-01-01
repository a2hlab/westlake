"""Host platform edges for the exact D2 handshake, Binder dispatch and receiver endpoint."""
from pathlib import Path

from host_p27_delta_pr3_test import method

ACT = "src/framework/app-bridge/activity/java/"

WHOLE = {
    f"adapter.activity.{name}": ACT + name + ".java"
    for name in ("D2SocketTransport", "D2AndroidHandleTransport", "D2Frame", "D2ReconnectingBinding")
}
COLDSTART = {
    f"adapter.activity.{name}": ACT + name + ".java"
    for name in ("D2GmsColdstart", "GmsHeadlessLauncher")
}
REMOTE = ACT + "D2RemoteServiceBindings.java"
PEER = ACT + "D2PeerIdentity.java"
BINDER = ACT + "D2BinderSession.java"
AMS = ACT + "ActivityManagerAdapter.java"
WHOLE.update({
    "adapter.broadcast.ManifestProcessLauncher": "src/framework/app-bridge/broadcast/java/ManifestProcessLauncher.java",
    **{f"adapter.contentprovider.{name}": f"src/framework/app-bridge/contentprovider/java/{name}.java"
       for name in ("OwnSyncThreads", "LiveCallbackTasks")},
})
FILES = (*WHOLE.values(), REMOTE, PEER, BINDER, AMS)

SOURCES = {
    "adapter.activity.D2UnixSocket": """
import java.io.*;
import adapter.activity.D2ServiceRouter.Peer;
final class D2UnixSocket {
    static final class EndpointUnavailable extends IOException {
        EndpointUnavailable(String message) { super(message); }
    }
    final Peer credentials;
    final String runningPackage;
    final D2Frame hello;
    volatile boolean alive = true;
    int reply;
    final java.util.List<String> ackPayloads = new java.util.ArrayList<>();
    final java.util.concurrent.CompletableFuture<D2Channel> published = new java.util.concurrent.CompletableFuture<>();
    D2UnixSocket(Peer peer, String runningPackage, D2Frame hello) {
        this.credentials = peer;
        this.runningPackage = runningPackage;
        this.hello = hello;
    }
    Peer peer() { return credentials; }
    boolean peerProcessAlive() throws IOException { return alive; }
    D2Frame receiveHandshake(long deadline) throws IOException {
        remainingMillis(deadline);
        return D2Frame.received(hello.bytes(), new int[0]);
    }
    void sendHandshake(D2Frame frame, long deadline) throws IOException {
        remainingMillis(deadline);
        reply = frame.type;
        if (reply == D2Frame.HELLO_ACK) ackPayloads.add(java.util.HexFormat.of().formatHex(frame.payload));
    }
    void close() { alive = false; }
    void requireIdlePeer() throws IOException { if (!alive) throw new IOException("peer closed"); }
    static long handshakeDeadline() { return System.nanoTime() + 5_000_000_000L; }
    static int remainingMillis(long deadline) throws IOException {
        long remaining = deadline - System.nanoTime();
        if (remaining <= 0) throw new IOException("deadline expired");
        return (int) Math.max(1, remaining / 1_000_000);
    }
    static void closeDescriptor(int fd) { throw new AssertionError("unexpected descriptor"); }
    static D2UnixSocket connect(String address, long deadline) { throw new AssertionError("inbound fixture"); }
    static D2UnixSocket connect(String address, long deadline, boolean reportUnavailable) {
        return connect(address, deadline);
    }
}
""",
    "adapter.activity.D2Channel": """
import java.io.IOException;
import adapter.activity.D2ServiceRouter.Peer;
final class D2Channel implements AutoCloseable {
    interface Dispatcher {
        void transact(D2Channel channel, Peer peer, D2Frame request) throws IOException;
        default void attached(D2Channel channel) throws IOException {}
        default void receiving(D2Frame frame) throws IOException {}
        default Dispatcher receiptOwner() { return this; }
        default void release(byte[] payload) throws IOException {}
        default void close() {}
    }
    final Peer peer;
    final Dispatcher dispatcher;
    final D2UnixSocket socket;
    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher) throws IOException {
        this(socket, peer, dispatcher, null, null);
    }
    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired, Runnable cleanup)
            throws IOException {
        this(socket, peer, dispatcher, retired, cleanup, null);
    }
    D2Channel(D2UnixSocket socket, Peer peer, Dispatcher dispatcher, Runnable retired, Runnable cleanup,
            Object proof) throws IOException {
        this.socket = socket;
        this.peer = peer;
        this.dispatcher = dispatcher;
        dispatcher.attached(this);
        socket.published.complete(this);
    }
    void invoke() throws IOException {
        if (!isAlive()) throw new IOException("closed test channel");
        try (var frame = new D2Frame(D2Frame.TXN, 1, 0, 0, new byte[]{1})) {
            dispatcher.transact(this, peer, frame);
        }
    }
    <T> T checkAuthority(java.util.concurrent.Callable<T> check) throws IOException {
        return D2SocketTransport.checkAuthority(check, D2UnixSocket.handshakeDeadline());
    }
    record Receipt(Object target) {
        boolean isCurrent(D2Channel connection) { return connection.isAlive(); }
        boolean matchesTarget() { return true; }
        void retire() {}
    }
    Receipt claimInbound(Dispatcher session, Peer caller, D2Frame request, Object target) {
        return new Receipt(target);
    }
    boolean isAlive() { return socket.alive; }
    public void close() { socket.close(); dispatcher.close(); }
    void linkToDeath(Runnable expired) {}
}
""",
    "adapter.activity.D2ParcelCodec": """
import android.os.*;
import java.util.function.LongFunction;
final class D2ParcelCodec {
    record Call(long id, int code) {}
    static Call decode(D2Frame frame, Parcel parcel, D2BinderSession session, LongFunction<IBinder> pin) {
        if (frame.payload.length != 1) throw new AssertionError("bad test transaction");
        parcel.intent = DispatchProbe.intent;
        return new Call(1L, frame.payload[0]);
    }
}
""".replace("record Call(long id, int code) {}", """static final class Call {
        final long id; final int code;
        Call(long id, int code) { this.id=id; this.code=code; }
    }"""),
    "android.os.StrictMode": """
public final class StrictMode {
    public static final class ThreadPolicy {}
    public static ThreadPolicy getThreadPolicy() { return new ThreadPolicy(); }
    public static void setThreadPolicy(ThreadPolicy policy) {}
}
""",
    "android.app.Application": "public class Application {}",
    "android.app.IApplicationThread": "public interface IApplicationThread {}",
    "android.os.BatteryManager": "public final class BatteryManager {public static final String EXTRA_LEVEL=\"level\";}",

    "adapter.activity.BroadcastEventConverter": """
final class BroadcastEventConverter {
    static String[] filterActionsToOH(android.content.IntentFilter filter) {return new String[]{"test.dynamic"};}
    static String androidActionToOH(String name) {throw new AssertionError("unexpected CES publish route");}
    static String bundleToJson(android.os.Bundle extras) {throw new AssertionError("unexpected CES serialization");}
}
""",
    "adapter.activity.CommonEventReceiverBridge": """
final class CommonEventReceiverBridge {
    static void addReceiver(int id,android.content.IIntentReceiver receiver) {}
}
""",
    "android.os.Bundle": """
public class Bundle {
    public Bundle() {}
    public Bundle(Bundle other) {}
    public boolean isEmpty(){return true;}
    public Bundle deepCopy(){return new Bundle(this);}
}
""",
    "android.os.SystemClock": "public final class SystemClock {public static long elapsedRealtime(){return System.nanoTime()/1000000;}}",
    "android.app.AppOpsManager": "public final class AppOpsManager {public static final int OP_NONE=-1; public static int permissionToOpCode(String permission) {return OP_NONE;}}",
    "android.permission.PermissionManager": "public final class PermissionManager {public static void setD2ThreadPermissionCheck(java.util.function.ToIntFunction<String> check) {}}",
    "adapter.broadcast.T149AndroidRuntime": """
public final class T149AndroidRuntime {
    public static int scheduled;
    public static void schedule(android.content.Intent intent,int user,String[] excluded,android.os.Bundle options,
            String[] required,String[] denied) {scheduled++;}
}
""",
    "android.content.Intent": """
public class Intent {
    private String action;
    private final String target;
    private ComponentName component;
    public Intent() {this(null,null);}
    public Intent(String action, String target) { this.action=action; this.target=target; }
    public Intent(Intent other) { this(other.action, other.target); }
    public String getAction() { return action; }
    public String getPackage() { return target; }
    public static final String ACTION_BATTERY_CHANGED="android.intent.action.BATTERY_CHANGED";
    public static final int FLAG_RECEIVER_REGISTERED_ONLY=0x40000000;
    public int getFlags() {return 0;}
    public android.os.Bundle getExtras() {return null;}
    public Intent replaceExtras(android.os.Bundle extras) {return this;}
    public Intent setDataAndType(Object data,String type) {return this;}
    public boolean hasExtra(String name) {return false;}
    public String getType() { return null; }
    public String getScheme() { return null; }
    public Object getData() { return null; }
    public ComponentName getComponent() { return component; }
    public Intent setComponent(ComponentName value) {component=value;return this;}
    public Intent setAction(String value) {action=value;return this;}
    public java.util.Set<String> getCategories() { return null; }
}
""",
    "android.content.IntentFilter": """
public class IntentFilter {
    private final java.util.Set<String> actions;
    public IntentFilter() {actions=java.util.Set.of();}
    public IntentFilter(String action) {actions=java.util.Set.of(action);}
    public IntentFilter(IntentFilter filter) {actions=java.util.Set.copyOf(filter.actions);}
    public int countActions() {return actions.size();}
    public int getPriority() {return 0;}
    public int match(String action, String type, String scheme, Object data, java.util.Set<String> cats, String log) {
        return actions.contains(action) ? 1 : -1;
    }
}
""",
    "android.content.pm.PackageParser": """
public final class PackageParser {
    public static class Package {public final java.util.List<Service> services = new java.util.ArrayList<>();}
    public static class Service {
        public final String className;
        public final ServiceInfo info;
        public Service(ServiceInfo info) {this.info=info; className=info.name;}
    }
}
""",
    "android.content.pm.ServiceInfo": """
public class ServiceInfo {
    public static final int FLAG_ISOLATED_PROCESS=1, FLAG_EXTERNAL_SERVICE=2;
    public ApplicationInfo applicationInfo;
    public String name,packageName,processName,permission;
    public int flags;
    public boolean enabled=true,exported=true;
}
""",
    "android.app.IBinderSession": "public interface IBinderSession {}",
    "android.app.IServiceConnection": """
public interface IServiceConnection {
    void connected(android.content.ComponentName component,android.os.IBinder binder,IBinderSession session,boolean dead);
    abstract class Stub implements IServiceConnection {}
}
""",
    "adapter.activity.LocalServiceManager": """
final class LocalServiceManager {
    private static final LocalServiceManager INSTANCE=new LocalServiceManager();
    static LocalServiceManager getInstance(){return INSTANCE;}
    int bindLocalService(android.content.Intent intent,android.app.IServiceConnection connection,
            android.content.ComponentName component,android.content.pm.ServiceInfo info) {
        connection.connected(component,DispatchProbe.serviceBinder,null,false);
        return 1;
    }
    void unbindLocalService(int id) {}
}
""",
    "adapter.activity.ServiceConnectionRegistry": """
final class ServiceConnectionRegistry {
    private static final ServiceConnectionRegistry INSTANCE=new ServiceConnectionRegistry();
    static ServiceConnectionRegistry getInstance(){return INSTANCE;}
    java.util.List<Integer> unregisterConnections(android.app.IServiceConnection connection) {return java.util.List.of(1);}
}
""",
    "adapter.packagemanager.ComponentEnabledPolicy": """
public final class ComponentEnabledPolicy {
    public static String key(String pkg,String component){return pkg+"/"+component;}
    public static boolean isEnabled(boolean app,boolean component,String key,int user){return app && component;}
}
""",
    "android.content.ComponentName": """
public record ComponentName(String packageName,String className) {
    public String getPackageName(){return packageName;}
    public String getClassName(){return className;}
    public String flattenToShortString(){return packageName+"/"+(className.startsWith(packageName+".")
            ?className.substring(packageName.length()):className);}
    public static ComponentName unflattenFromString(String key) {
        int slash=key.indexOf('/');
        if(slash<=0 || slash==key.length()-1) return null;
        String pkg=key.substring(0,slash), name=key.substring(slash+1);
        return new ComponentName(pkg,name.startsWith(".")?pkg+name:name);
    }
}
""",
    "adapter.packagemanager.PermissionMapper": """
public final class PermissionMapper {
    public static String[] mapToOHAll(String name) { return new String[]{name}; }
    public static boolean isPseudo(String name) { return false; }
}
""",
    "adapter.packagemanager.GmsSameUidProcesses": """
import adapter.activity.D2ServiceRouter.*;
import adapter.core.GmsM403Runtime;
public final class GmsSameUidProcesses {
    public static Record own() { return new Record(GmsM403Runtime.session()); }
    public static java.util.List<Record> current() {return java.util.List.of(own());}
    public static final class Record {
        private final GmsM403Runtime.Session session;
        public final BmsInstallationIdentity identity;
        Record(GmsM403Runtime.Session session) {this.session=session;identity=session.identity;}
        public void requireCurrent() { session.requireCurrent(); }
        public Target target(String kind) {
            return new Target(new App(session.identity.packageName,session.identity.uid),kind,session.process,false,null);
        }
    }
}
""",

}

def configure(files, texts):
    files.update({name:texts[path] for name, path in WHOLE.items()})
    # This projection tests service publication and permissions with an in-memory
    # socket. The licensing and hardening fixtures exercise scoped handshakes.
    transport = "adapter.activity.D2SocketTransport"
    files[transport] = files[transport].replace("adapter.core.GmsD2Feature.enabled()", "false")
    if COLDSTART["adapter.activity.D2GmsColdstart"] in texts:
        files.update({name: texts[path] for name, path in COLDSTART.items()})
        stub = Path(__file__).resolve().parents[1] / "gms_d2/platform_stubs/D2GmsInstallation.java"
        files["adapter.activity.D2GmsInstallation"] = stub.read_text()
    files.update({name:"package "+name.rsplit(".",1)[0]+";"+body for name,body in SOURCES.items()})
    files["android.app.ActivityThread"] = files["android.app.ActivityThread"].replace(
        "public static String name, process;", "public static String name, process;\n"
        """public static Application currentApplication(){return new Application();}
        public static PM getPackageManager(){return new PM();}
        public static final class PM {
            public android.content.pm.ServiceInfo getServiceInfo(android.content.ComponentName component,int flags,int user)
                    throws android.os.RemoteException {
                return adapter.activity.DispatchProbe.serviceInfo(component);
            }
        }
        """)
    files["android.content.pm.ApplicationInfo"] = files["android.content.pm.ApplicationInfo"].replace(
        "packageName,sourceDir", "packageName,sourceDir,processName")
    files["adapter.activity.DispatchProbe"] = Path(__file__).with_name("DispatchProbe.java").read_text()
    files["android.os.IBinder"] = """package android.os; public interface IBinder {
        int FLAG_ONEWAY=1;
        default boolean transact(int code, Parcel in, Parcel out, int flags) throws RemoteException {return false;}
    }"""
    files["android.os.UserHandle"] = files["android.os.UserHandle"].replace(
        "getUserId(int uid){return uid/100000;}",
        "getUserId(int uid){return uid/100000;} public static int getCallingUserId(){return getUserId(android.os.Binder.getCallingUid());}", 1)
    files["android.os.Binder"] = files["android.os.Binder"].replace(
        "public static int getCallingUid()", """
        public static long clearCallingIdentity() {
            long identity=((long)uid<<32)|pid;
            uid=Process.myUid(); pid=Process.myPid();
            return identity;
        }
        public static void restoreCallingIdentity(long id) {uid=(int)(id>>32);pid=(int)id&0x3fffffff;}
        public static int getThreadStrictModePolicy() {return 0;}
        public static void setThreadStrictModePolicy(int policy) {}
        public static long clearCallingWorkSource() {return 0;}
        public static void restoreCallingWorkSource(long source) {}
        public static int getCallingUid()""")
    files["android.os.Parcel"] = """package android.os; public class Parcel {
        public static Parcel obtain(){return new Parcel();}
        public android.content.Intent intent;
        public void setDataSize(int size) {}
        public void setDataPosition(int pos) {}
        public void writeException(RuntimeException failure) { throw failure; }
        public void recycle(){}
    }"""
    files["android.content.IIntentReceiver"] = files["android.content.IIntentReceiver"].replace(
        "abstract class Stub", "default void performReceive(Intent intent,int code,String data,android.os.Bundle extras,"
        "boolean ordered,boolean sticky,int user) throws android.os.RemoteException {}\n        abstract class Stub", 1
    ).replace("public android.os.IBinder asBinder(){return this;}", """
        public android.os.IBinder asBinder(){return this;}
        public static IIntentReceiver asInterface(android.os.IBinder binder) {
            return binder instanceof IIntentReceiver ? (IIntentReceiver) binder : null;
        }
        public boolean transact(int code,android.os.Parcel in,android.os.Parcel out,int flags)
                throws android.os.RemoteException {
            performReceive(in.intent,0,null,null,false,false,android.os.UserHandle.getUserId(android.os.Process.myUid()));
            return true;
        }""", 1)
    files["adapter.packagemanager.AndroidPackageResolver"] = files["adapter.packagemanager.AndroidPackageResolver"].replace(
        "public static String packageNameForUid", """
        public static android.content.pm.PackageParser.Package d2ReadInstalledManifest(
                PackageManagerAdapter.D2Installation installed) {
            return adapter.activity.DispatchProbe.manifest(installed);
        }
        public static String packageNameForUid""", 1)
    peer = texts[PEER]
    signatures = [sig for sig in (
        "static Proof authenticate(", "static boolean matchesProcess(", "static boolean stillCurrent(",
        "static boolean isLicensingTarget(",
        "static boolean granted(Proof proof, Target target, String permission) {",
        "static boolean granted(Proof proof, Target target, String permission,\n",
        "static D2OperationPermission.Caller operationCaller(",
        "private interface Authority",
        "private static D2OperationPermission.Caller operationCaller(",
        "private static Decision decide(", "private static String fingerprint(",
    ) if sig in peer]
    peer_constants = '\n'.join(
        line for line in peer.splitlines() if line.strip().startswith((
            'private static final String GMS =', 'private static final String GMS_SIGNER =',
            '"5f239127', 'private static final int OH_UID_USER_RANGE =')))
    files["adapter.activity.D2PeerIdentity"] = """
        package adapter.activity;
        import java.io.IOException;
        import java.util.List;
        import java.util.function.Consumer;
        import android.content.pm.PackageParser;
        import adapter.activity.D2OperationPermission.Decision;
        import adapter.activity.D2ServiceRouter.*;
        import adapter.packagemanager.*;
        import adapter.packagemanager.PackageManagerAdapter.D2Installation;
        import adapter.packagemanager.PackageManagerAdapter.D2PermissionPackage;
        final class D2PeerIdentity {
    """ + peer_constants + """
            static final String VENDING = "com.android.vending";
            private static final String CHECK_LICENSE = "com.android.vending.CHECK_LICENSE";
            record Proof(D2Installation installation, String signerDigest) {}
            static class PermissionUnavailable extends RuntimeException {
                PermissionUnavailable(IOException cause) {super(cause);}
            }
            static boolean nativeMatchesProcess(int pid,int uid,int token,String bundle,String process) {
                return D2RemoteServiceBindings.matchesCredential(pid,uid,token,bundle);
            }
            static int nativePermissionState(int token,String permission) {
                return "test.permission.BIND".equals(permission) && token!=0 ? 0 : -1;
            }
            static String signer(String digest, PackageParser.Package apk) {throw new AssertionError("no APK fallback");}
            static boolean androidPermission(Proof proof, String permission) throws IOException {
                throw new IOException("no unmapped permissions in fixture");
            }
            static boolean androidPermission(Proof proof, String permission, Target licensing,
                    Consumer<List<D2PermissionPackage>> captureCatalogue) throws IOException {
                throw new IOException("no unmapped permissions in fixture");
            }
    """ + "\n".join(method(peer,sig) for sig in signatures) + "}"
    remote = texts[REMOTE]
    remote_members = (
        "private static boolean runsInHost(", "private static String processName(",
        "private static String declaredProcess(",
        "private static boolean isEnabled(", "private static Target target(",
        "private static final class RuntimeServices", "private static final class ServerConnection",
    )
    files["adapter.activity.D2RemoteServiceBindings"] = """
        package adapter.activity;
        import android.app.*;
        import android.content.*;
        import android.content.pm.*;
        import android.os.*;
        import android.os.Process;
        import java.io.IOException;
        import java.util.List;
        import java.util.Objects;
        import java.util.concurrent.CountDownLatch;
        import java.util.concurrent.TimeUnit;
        import java.util.function.Consumer;
        import adapter.activity.D2HandleTransport.Kind;
        import adapter.activity.D2ServiceRouter.*;
        import adapter.packagemanager.*;
        import adapter.packagemanager.PackageManagerAdapter.D2Installation;
        import adapter.packagemanager.PackageManagerAdapter.D2PermissionPackage;
        final class D2RemoteServiceBindings {
            private static final int NON_HOST_SERVICE_FLAGS = ServiceInfo.FLAG_ISOLATED_PROCESS
                    | ServiceInfo.FLAG_EXTERNAL_SERVICE;
            static boolean available() {return true;}
            // processName() maps GMS labels through D2ServiceRouter.hostProcess under D2 (#492 PR-M1-a); the
            // fixture runs with D2 on, as available() above says.
            static final class GmsD2Feature {static boolean enabled() {return true;}}
            static boolean listening;
            static final Object LISTENER_TOKEN = new Object();
            static void start(Application app,String process) {listening=true;}
            static Object startAndGetListenerIdentity(Application app,String process) {start(app, process); return LISTENER_TOKEN;}
            static boolean isCurrentListener(Object identity) {return listening && identity == LISTENER_TOKEN;}
            static boolean isListening() {return listening;}
            private static void requireActiveListener(D2UnixSocket listener) throws IOException {
                if (!listener.alive) throw new IOException("listener retired");
            }
            private static void requireBeforeLocalBind(D2UnixSocket listener, D2UnixSocket socket, long deadline) throws IOException {
                requireActiveListener(listener);
                socket.requireIdlePeer();
                D2UnixSocket.remainingMillis(deadline);
            }
            static boolean matchesCredential(int pid,int uid,int token,String bundle) {
                return PackageManagerAdapter.matchesProcess(pid,uid,token,bundle);
            }
            static D2SocketTransport.EarlyServices fixtureServices(App owner,String process) {
                D2Installation installed = PackageManagerAdapter.d2Installation(owner.uid, owner.packageName);
                if (installed == null) throw new AssertionError("no owner installation");
                return new RuntimeServices(owner, process, installed, new D2UnixSocket(null, null, null));
            }
    """ + "\n".join(method(remote, signature) for signature in remote_members) + "}"

    binder = texts[BINDER]
    binder_members = (
        "private static final class Exported",
        "D2BinderSession(IBinder root, Runnable unbind, D2SocketTransport.Caller caller,\n"
        "            String targetPackage) {",
        "D2BinderSession(IBinder root, Runnable unbind, D2OperationPermission.Caller caller,\n"
        "            String targetPackage, D2SocketTransport.Verification peerCheck) {",
        "D2BinderSession(IBinder root, Runnable unbind, D2SocketTransport.Caller caller,\n"
        "            String targetPackage, String providerAuthority) {",
        "private D2BinderSession(IBinder root, Runnable unbind, D2OperationPermission.Caller caller,\n"
        "            String targetPackage, String providerAuthority, D2SocketTransport.Verification peerCheck) {",
        "public synchronized void attached(D2Channel connection)",
        "public void transact(D2Channel",
    )
    files["adapter.activity.D2BinderSession"] = """
        package adapter.activity;
        import android.os.*;
        import java.io.IOException;
        import java.util.HashMap;
        import java.util.IdentityHashMap;
        import java.util.Map;
        final class D2BinderSession implements D2Channel.Dispatcher {
            static final long ROOT=1;
            private final D2OperationPermission.Caller permissionCaller;
            private final String targetPackage, providerAuthority;
            private final D2SocketTransport.Verification peerCheck;
            record DispatchIdentity(D2ServiceRouter.Peer peer,D2OperationPermission.Caller caller,D2Channel.Receipt receipt) {}
            DispatchIdentity identify(D2Channel channel,D2ServiceRouter.Peer peer,D2Frame frame,IBinder target) {
                return new DispatchIdentity(peer, permissionCaller, null);
            }
            boolean dispatchTarget(IBinder target,DispatchIdentity identity,D2Frame frame,boolean oneway,
                    int code,Parcel data,Parcel reply) throws RemoteException {
                return target.transact(code, data, reply, oneway ? IBinder.FLAG_ONEWAY : 0);
            }
            private final Runnable unbind;
            private final Map<Long, Exported> exports=new HashMap<>();
            private final Map<IBinder, Exported> ids=new IdentityHashMap<>();
            private long lastId;
            private D2Channel channel;
            private boolean closed;
            IBinder proxy(long id) throws IOException {return pinnedLocal(null, id);}
            boolean isAlive(){return !closed;}
            boolean call(long i,int c,Parcel p,Parcel r,int f) throws IOException {throw new AssertionError("unexpected proxy call");}
            void link(Runnable r) throws IOException {}
            boolean unlink(Runnable r) {return true;}
            IBinder pinnedLocal(D2Frame frame,long id) {
                Exported entry=exports.get(id);
                if(entry==null) throw new AssertionError("unexpected binder");
                return entry.binder;
            }
            void sendReply(D2Channel c,D2Frame f,Parcel p,boolean handled,DispatchIdentity id) {
                if(!handled) throw new AssertionError("Binder did not consume transaction");
            }
            public void close() {closed=true; if(unbind!=null) unbind.run();}
    """ + "\n".join(method(binder, signature) for signature in binder_members) + "}"
    ams = texts[AMS]
    files["adapter.activity.ActivityManagerAdapter"] = """
        package adapter.activity;
        import adapter.core.AdapterLog;
        import android.app.IApplicationThread;
        import android.content.*;
        import android.os.IBinder;
        import android.os.Bundle;
        import android.os.RemoteException;
        import java.util.HashMap;
        import java.util.Map;
        import java.util.concurrent.atomic.AtomicInteger;
        public final class ActivityManagerAdapter {
            private static final String TAG="ActivityManagerAdapter";
            public static int subscribeRc, subscribeCalls;
            private final AtomicInteger mNextSubscriptionId=new AtomicInteger();
            private final Map<IBinder,Integer> mReceiverToSubscription=new HashMap<>();
            private final Map<Integer,IntentFilter> mSubscriptionFilters=new HashMap<>();
            private void logBridged(String entry,String detail) {}
            private Intent stickyIntentFor(IntentFilter filter) {return null;}
            private int nativeSubscribeCommonEvent(int subscription,String[] events,int priority,String permission) {
                subscribeCalls++;
                return subscribeRc;
            }
            private int nativeUnsubscribeCommonEvent(int subscription) {return 0;}
            private int nativePublishCommonEvent(String action,String extras,String uri,int code,String data,
                    boolean ordered,boolean sticky,String[] permissions) {
                throw new AssertionError("unexpected CES publish");
            }
    """ + method(ams, "public Intent registerReceiverWithFeature(") + "\n" + method(
        ams, "public int broadcastIntentWithFeature(") + "\n" + method(
        ams, "private static void deliverOrderedResultReceiver(") + "\n" + (
        "    private static void fanOutUnorderedToSameAppSiblings(Intent intent, boolean serialized,"
        " boolean sticky, String[] permissions) {}\n"
        "    private static boolean allowNonM403CesPublish(String ohAction) { return true; }\n"
        "    private static void dispatchOwnManifestReceiver(Intent intent, String className,"
        " IIntentReceiver resultTo, int initialCode, String initialData, Bundle initialExtras,"
        " boolean ordered) {}\n}")
    return files
