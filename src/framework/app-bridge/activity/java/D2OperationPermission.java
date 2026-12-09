package adapter.activity;

import android.os.Binder;

/** Permission authority for a synchronous operation on an authenticated D2 transaction. */
public final class D2OperationPermission {
    public enum Decision { GRANTED, DENIED, UNKNOWN }

    @FunctionalInterface
    interface Caller {
        Decision check(int uid, int pid, String permission);
        default int uid(){return -1;}
        default int pid(){return -1;}
        default String packageName(){return null;}
    }

    record Scope(Caller caller, String targetPackage, String providerAuthority) {
        Scope(Caller caller, String targetPackage) { this(caller, targetPackage, null); }
    }

    private static final ThreadLocal<Scope> current = new ThreadLocal<>();

    private D2OperationPermission() {}

    /**
     * Evaluate one nonempty permission for the authenticated caller and endpoint package.
     * A caller must proceed only on GRANTED. The scope belongs to the dispatch thread.
     */
    public static Decision check(int uid, int pid, String permission, String targetPackage) {
        if (uid < 0 || pid <= 0 || permission == null || permission.isEmpty()
                || targetPackage == null || targetPackage.isEmpty()) {
            return Decision.DENIED;
        }
        Scope scope = current.get();
        if (scope == null) return Decision.UNKNOWN;
        if (!targetPackage.equals(scope.targetPackage())
                || uid != Binder.getCallingUid() || pid != Binder.getCallingPid()) {
            return Decision.DENIED;
        }
        return scope.caller().check(uid, pid, permission);
    }

    public static boolean hasOperationScope(){return current.get()!=null;}

    public static String authenticatedPackage() {
        Scope scope=current.get();
        if(scope==null||scope.caller().uid()!=Binder.getCallingUid()||scope.caller().pid()!=Binder.getCallingPid())return null;
        return scope.caller().packageName();
    }

    public static String authenticatedProviderPackage(String authority) {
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
        Scope previous = current.get();
        if (scope == null) current.remove();
        else current.set(scope);
        return previous;
    }
}
