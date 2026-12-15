package adapter.activity;

import java.io.IOException;
import java.util.Objects;

/** Service route and admission policy shared by the transport implementations. */
public final class D2ServiceRouter {
    private D2ServiceRouter() {}

    public enum Route { LOCAL, REMOTE, UNAVAILABLE }

    static final String GMS = "com.google.android.gms";

    /**
     * The process that hosts a service under D2. OH runs one process per GMS installation and registers
     * it under the package name (AppMgr names an APK's process after its bundle), which is the process
     * GMS's D2 listener is bound to and verified against. So every GMS service process label
     * (.persistent, .unstable, .ui, an application android:process, ...) is served by that endpoint,
     * for in-package and cross-package binds alike. Every other package keeps its declared label: the
     * online Vending :background process has its own verified listener (T148).
     */
    public static String hostProcess(boolean enabled, String servicePackage, String declaredProcess) {
        return enabled && GMS.equals(servicePackage) ? GMS : declaredProcess;
    }

    /** Identity from the package resolver, never from an IPC request. */
    public static final class App {
        public final String packageName;
        public final int uid;

        public App(String packageName, int uid) {
            if (packageName == null || packageName.isEmpty() || uid < 0) {
                throw new IllegalArgumentException("Incomplete app identity");
            }
            this.packageName = packageName;
            this.uid = uid;
        }
    }

    /** Identity captured by the transport at the receiving boundary. */
    public static final class Peer {
        public final int uid;
        public final int pid;

        public Peer(int uid, int pid) {
            if (uid < 0 || pid <= 0) {
                throw new IllegalArgumentException("Incomplete transport identity");
            }
            this.uid = uid;
            this.pid = pid;
        }
    }

    public static final class Target {
        public final App owner;
        public final String component;
        public final String process;
        public final boolean exported;
        public final String permission;

        public Target(App owner, String component, String process, boolean exported,
                String permission) {
            this.owner = Objects.requireNonNull(owner);
            this.component = Objects.requireNonNull(component);
            this.process = Objects.requireNonNull(process);
            this.exported = exported;
            this.permission = permission;
        }
    }

    @FunctionalInterface
    public interface PermissionCheck {
        boolean granted(int uid, int pid, String permission);
    }

    /** Each transport authenticates both endpoints and owns the returned binding's lifetime. */
    public interface Transport<B> {
        B bind(App caller, Target target) throws IOException;
    }

    public static Route route(boolean enabled, String callerPackage, String callerProcess,
            String servicePackage, String serviceProcess) {
        if (enabled) {
            if (callerProcess == null || callerProcess.isEmpty()) callerProcess = callerPackage;
            if (serviceProcess == null || serviceProcess.isEmpty()) serviceProcess = servicePackage;
        }
        boolean sameProcess = callerProcess != null && callerProcess.equals(serviceProcess);
        if (sameProcess && (!enabled || servicePackage.equals(callerPackage))) {
            return Route.LOCAL;
        }
        return enabled && callerPackage != null ? Route.REMOTE : Route.UNAVAILABLE;
    }

    /**
     * Called on the service side before dispatch. The caller package in a request is
     * a lookup key. Its installed UID must agree with the transport's peer UID.
     */
    public static Peer authorize(Peer peer, App resolvedCaller, Target target,
            PermissionCheck permissions) {
        if (peer == null || resolvedCaller == null || peer.uid != resolvedCaller.uid) {
            throw new SecurityException("Caller package does not match transport UID");
        }
        if (peer.uid == target.owner.uid) return peer;
        if (!target.exported) {
            throw new SecurityException("Service is not exported");
        }
        if (target.permission != null && !target.permission.isEmpty()) {
            if (permissions == null) throw new SecurityException("Permission check unavailable");
            if (!permissions.granted(peer.uid, peer.pid, target.permission)) {
                throw new SecurityException("Service permission denied");
            }
        }
        return peer;
    }

    /** Authenticate the process serving the resolved component before using its handle. */
    public static void requireOwner(Peer peer, Target target) {
        if (peer == null || peer.uid != target.owner.uid) {
            throw new SecurityException("Service endpoint UID does not match package");
        }
    }
}
