/*
 * AccountServiceCall.java
 *
 * The account service's identity for its own calls into this app's authenticator
 * (S1 account, R-ADP-054; decision of the S1 review, 2026-11-17).
 *
 * Every IAccountAuthenticator method is @EnforcePermission(ACCOUNT_MANAGER), a
 * signature permission: the Transport's generated helper checks the binder caller
 * first (AbstractAccountAuthenticator.java:149-270).  In AOSP that caller is
 * system_server -- AccountManagerService binds the authenticator and calls it as
 * itself -- so the check passes.  Here the account service runs in the app's
 * process (adapter.account.AccountManagerAdapter) and the caller the helper sees is
 * the app's own uid, for which ACCOUNT_MANAGER is denied.
 *
 * AccountManagerAdapter wraps exactly its own Transport invocation in run(): for
 * that call, the first check of exactly "android.permission.ACCOUNT_MANAGER" on
 * the same thread -- the generated helper, the Transport method's first statement
 * -- is answered GRANTED (ActivityManagerAdapter.checkPermission consults
 * consume()).  The grant is one-shot, so every later check keeps today's answer,
 * checkSelfPermission inside the authenticator included; another thread, another
 * permission, or any check after run() returns are not affected.  A plain
 * ThreadLocal (not inherited by child threads or executors); nested run() calls
 * save and restore the outer state.
 *
 * No Android types (host-tested by tool/tests/host_account_test.py).
 */
package adapter.core;

public final class AccountServiceCall {

    public static final String ACCOUNT_MANAGER = "android.permission.ACCOUNT_MANAGER";

    /** The unconsumed grant of the current marked call, if any. */
    private static final ThreadLocal<boolean[]> MARK = new ThreadLocal<>();

    public interface Body<E extends Exception> {
        void run() throws E;
    }

    private AccountServiceCall() {
    }

    /** Runs body as the account service's call into the authenticator. */
    public static <E extends Exception> void run(Body<E> body) throws E {
        boolean[] outer = MARK.get();
        MARK.set(new boolean[] {true});
        try {
            body.run();
        } finally {
            if (outer == null) {
                MARK.remove();
            } else {
                MARK.set(outer);
            }
        }
    }

    /** True once, for exactly ACCOUNT_MANAGER, inside a marked call on this thread. */
    public static boolean consume(String permission) {
        if (!ACCOUNT_MANAGER.equals(permission)) return false;
        boolean[] m = MARK.get();
        if (m == null || !m[0]) return false;
        m[0] = false;
        return true;
    }
}
