package adapter.activity;

import android.os.Binder;

import java.lang.reflect.Method;
import java.util.function.ToIntFunction;

/** Permission authority bound to the current authenticated D2 transaction. */
public final class D2OperationPermission {
    public enum Decision { GRANTED, DENIED, UNKNOWN }

    @FunctionalInterface
    interface Caller {
        Decision check(int uid, int pid, String permission);
        default int uid(){return -1;}
        default int pid(){return -1;}
        default String packageName(){return null;}
        default Object installation() { return null; }
    }

    record Scope(Caller caller, String targetPackage, String providerAuthority,
            int uid, int pid, boolean oneway, D2Channel channel, D2Channel.Receipt receipt) {
        Scope(Caller caller, String targetPackage, String providerAuthority,
                int uid, int pid, boolean oneway, D2Channel channel) {
            this(caller, targetPackage, providerAuthority, uid, pid, oneway, channel, null);
        }

        boolean currentReceipt() {
            return receipt == null || receipt.isCurrent(channel);
        }

        boolean matchesTarget() {
            return receipt == null || receipt.matchesTarget();
        }
    }

    private static final ThreadLocal<Scope> current = new ThreadLocal<>();
    private static final ThreadLocal<Boolean> poisoned = new ThreadLocal<>();

    private D2OperationPermission() {}

    /**
     * Evaluate one nonempty permission for the authenticated caller and endpoint package.
     * A caller must proceed only on GRANTED. The scope belongs to the dispatch thread.
     */
    public static Decision check(int uid, int pid, String permission, String targetPackage) {
        if (isFrameworkThreadPoisoned()) return Decision.DENIED;
        if (uid < 0 || pid <= 0 || permission == null || permission.isEmpty()
                || targetPackage == null || targetPackage.isEmpty()) return Decision.DENIED;
        Scope scope = current.get();
        if (scope == null) return Decision.UNKNOWN;
        if (!targetPackage.equals(scope.targetPackage())) return Decision.DENIED;
        return checkInTransaction(uid, pid, permission);
    }

    static boolean inTransaction() {
        return current.get() != null;
    }

    static Decision checkInTransaction(int uid, int pid, String permission) {
        if (isFrameworkThreadPoisoned()) return Decision.DENIED;
        Scope scope = current.get();
        if (scope == null) return Decision.UNKNOWN;
        if (scope.oneway() || !scope.currentReceipt() || !scope.matchesTarget() || uid < 0 || pid <= 0
                || permission == null || permission.isEmpty()
                || uid != scope.uid() || pid != scope.pid()
                || uid != Binder.getCallingUid() || pid != Binder.getCallingPid()) {
            return Decision.DENIED;
        }
        if (adapter.core.GmsM403Flags.content()
                && (android.app.AppOpsManager.permissionToOpCode(permission) != android.app.AppOpsManager.OP_NONE
                    || !java.util.Objects.equals(scope.targetPackage(),
                            android.app.ActivityThread.currentPackageName()))) {
            return Decision.DENIED;
        }
        if (scope.caller() == null) return Decision.UNKNOWN;
        try {
            return scope.channel().checkAuthority(() -> scope.caller().check(uid, pid, permission));
        } catch (java.io.IOException | RuntimeException unavailable) {
            return Decision.UNKNOWN;
        }
    }

    private static final class Framework {
        static final Method SET_SCOPE = findSetter();
        static final ToIntFunction<String> CHECK = D2OperationPermission::checkFrameworkPermission;

        private static Method findSetter() {
            try {
                return Class.forName("android.permission.PermissionManager")
                        .getMethod("setD2ThreadPermissionCheck", ToIntFunction.class);
            } catch (ReflectiveOperationException unavailable) {
                throw new IllegalStateException("D2 framework permission hook unavailable", unavailable);
            }
        }
    }

    private static final String GMS_PACKAGE = "com.google.android.gms";
    private static final int MAX_GMS_CHIMERA_DELEGATION_DEPTH = 4;
    private static final java.util.function.Predicate<Binder> GMS_DELEGATE_FILTER =
            D2OperationPermission::isAppDelegateBinder;

    private static final class LocalBinder {
        static final Method PARENT = find("getD2LocalCall");
        static final Method MATCHES = find("matchesD2LocalCall", Object.class, Object.class);
        static final Method MATCHES_DELEGATED = find("matchesD2DelegatedLocalCall",
                Object.class, Object.class, int.class, java.util.function.Predicate.class);
        static final Method VERIFIED_GMS_HOST = findLocalGmsHostVerifier();

        private static Method find(String name, Class<?>... parameters) {
            try {
                return Binder.class.getMethod(name, parameters);
            } catch (ReflectiveOperationException unavailable) {
                return null;
            }
        }

        private static Method findLocalGmsHostVerifier() {
            try {
                Method m = Class.forName("adapter.activity.D2PeerIdentity", false,
                                D2OperationPermission.class.getClassLoader())
                        .getDeclaredMethod("isVerifiedLocalGmsHost");
                if (!java.lang.reflect.Modifier.isStatic(m.getModifiers())
                        || m.getReturnType() != boolean.class) {
                    return null;
                }
                m.setAccessible(true);
                return m;
            } catch (ReflectiveOperationException | LinkageError unavailable) {
                return null;
            }
        }
    }

    static boolean isAppDelegateBinder(Binder binder) {
        if (binder == null) return false;
        Class<?> cls = binder.getClass();
        ClassLoader loader = cls.getClassLoader();
        if (loader == null || loader == D2OperationPermission.class.getClassLoader()) {
            return false;
        }
        String name = cls.getName();
        if (name.startsWith("android.") || name.startsWith("com.android.")
                || name.startsWith("adapter.") || name.startsWith("java.")
                || name.startsWith("javax.") || name.startsWith("dalvik.")
                || name.startsWith("sun.") || name.startsWith("libcore.")) {
            return false;
        }
        for (Class<?> cur = cls; cur != null && cur != Object.class; cur = cur.getSuperclass()) {
            for (Class<?> iface : cur.getInterfaces()) {
                if ("android.content.IContentProvider".equals(iface.getName())) {
                    return false;
                }
            }
        }
        return true;
    }

    static Object localBinderParent() throws java.io.IOException {
        if (LocalBinder.PARENT == null || LocalBinder.MATCHES == null) {
            throw new java.io.IOException("D2 Binder target hook unavailable");
        }
        try {
            return LocalBinder.PARENT.invoke(null);
        } catch (ReflectiveOperationException unavailable) {
            throw new java.io.IOException("D2 Binder parent unavailable", unavailable);
        }
    }

    static boolean matchesLocalBinder(Object binder, Object parent) {
        if (LocalBinder.MATCHES == null) return false;
        try {
            if (Boolean.TRUE.equals(LocalBinder.MATCHES.invoke(null, binder, parent))) {
                return true;
            }
            Scope scope = current.get();
            if (scope == null || scope.providerAuthority() != null
                    || !GMS_PACKAGE.equals(scope.targetPackage())
                    || !GMS_PACKAGE.equals(android.app.ActivityThread.currentPackageName())
                    || LocalBinder.MATCHES_DELEGATED == null
                    || LocalBinder.VERIFIED_GMS_HOST == null
                    || !(binder instanceof Binder targetBinder)
                    || !isAppDelegateBinder(targetBinder)
                    || !Boolean.TRUE.equals(LocalBinder.VERIFIED_GMS_HOST.invoke(null))) {
                return false;
            }
            return Boolean.TRUE.equals(LocalBinder.MATCHES_DELEGATED.invoke(
                    null, binder, parent, MAX_GMS_CHIMERA_DELEGATION_DEPTH, GMS_DELEGATE_FILTER));
        } catch (ReflectiveOperationException | IllegalArgumentException unavailable) {
            return false;
        }
    }

    public static boolean hasOperationScope(){return current.get()!=null;}

    /** The fixed boot-classpath permission reader. */
    public static int checkFrameworkPermission(String permission) {
        if (isFrameworkThreadPoisoned()) return -1;
        return checkInTransaction(Binder.getCallingUid(), Binder.getCallingPid(), permission)
                == Decision.GRANTED ? 0 : -1;
    }

    /** Read by the framework Binder API. Ordinary Binder transactions stay on the native path. */
    public static boolean isFrameworkHandlingTransaction() {
        if (isFrameworkThreadPoisoned()) return false;
        Scope scope = current.get();
        return scope != null && scope.receipt() != null
                && !scope.oneway() && scope.currentReceipt() && scope.matchesTarget()
                && scope.uid() == Binder.getCallingUid() && scope.pid() == Binder.getCallingPid()
                && verifiedPackage(scope) != null;
    }

    public static boolean isFrameworkThreadPoisoned() {
        return poisoned.get() != null;
    }

    static void poisonThread() {
        if (StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass()
                != D2BinderSession.class) {
            throw new SecurityException("D2 identity failure requires the framework dispatcher");
        }
        // A failed native restore leaves no safe identity to resume on this thread.
        poisoned.set(Boolean.TRUE);
    }

    private static String verifiedPackage(Scope scope) {
        if (scope.caller() == null) return null;
        try {
            return scope.channel().checkAuthority(scope.caller()::packageName);
        } catch (java.io.IOException | RuntimeException unavailable) {
            return null;
        }
    }

    static void requireCurrentAuthority() throws java.io.IOException {
        Scope scope = current.get();
        if (isFrameworkThreadPoisoned() || (scope != null && scope.receipt() != null
                && (!scope.currentReceipt() || verifiedPackage(scope) == null))) {
            throw new java.io.IOException("D2 caller authority no longer verified");
        }
    }

    public static String authenticatedPackage() {
        if (isFrameworkThreadPoisoned()) return null;
        Scope scope=current.get();
        if (scope == null || scope.oneway()
                || !scope.currentReceipt() || !scope.matchesTarget() || scope.caller() == null
                || scope.uid() != Binder.getCallingUid() || scope.pid() != Binder.getCallingPid()
                || scope.caller().uid() != scope.uid() || scope.caller().pid() != scope.pid()) return null;
        return verifiedPackage(scope);
    }

    public static String authenticatedProviderPackage(String authority) {
        if (isFrameworkThreadPoisoned()) return null;
        Scope scope = current.get();
        if (scope == null || scope.providerAuthority() == null
                || (authority != null && !authority.equals(scope.providerAuthority()))) return null;
        String caller = authenticatedPackage();
        return caller == null || caller.isEmpty() ? null : caller;
    }

    public static boolean hasActiveAuthenticatedScope() {
        return authenticatedProviderPackage(null) != null;
    }

    public static void withoutScope(Runnable callback) {
        Scope previous = install(null);
        try {
            callback.run();
        } finally {
            install(previous);
        }
    }

    static Scope install(Scope scope) {
        Class<?> caller = StackWalker.getInstance(
                StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass();
        if (caller != D2BinderSession.class && caller != D2OperationPermission.class) {
            throw new SecurityException("D2 permission scope requires the framework dispatcher");
        }
        Scope previous = current.get();
        try {
            if ((scope == null) != (previous == null)) {
                Framework.SET_SCOPE.invoke(null, scope == null ? null : Framework.CHECK);
            }
            if (scope != null) current.set(scope);
        } catch (ReflectiveOperationException unavailable) {
            throw new IllegalStateException("Cannot install D2 framework permission scope", unavailable);
        } finally {
            if (scope == null) current.remove();
        }
        return previous;
    }
}
