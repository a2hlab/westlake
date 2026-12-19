package adapter.account;

import android.app.ActivityThread;
import android.os.Binder;

import adapter.account.host.AccountBroker;
import adapter.account.host.AccountBroker.Account;
import adapter.account.host.AccountBroker.DelegatedAccountCall;
import adapter.account.host.AccountBroker.Endpoint;

import java.util.List;
import java.util.function.Supplier;

/** Runs the account lookup inside an authenticated, synchronous D2 provider dispatch. */
public final class ManagedAccountProvider {
    private record Context(Endpoint provider, String type, DelegatedAccountCall call) {}

    private static final ThreadLocal<Context> INBOUND = new ThreadLocal<>();

    private ManagedAccountProvider() {}

    /**
     * Called by the trusted D2 provider dispatcher before clearing Binder identity.
     * Resolves the original caller by UID while the ingress has only Binder identity.
     */
    public static <T> T dispatch(AccountBroker broker, Endpoint provider, Endpoint originalCaller,
                                 String accountType, Supplier<T> handler) {
        if (provider == null || provider.packageProof() == null || originalCaller == null
                || provider.uid() != android.os.Process.myUid()
                || originalCaller.uid() != Binder.getCallingUid()
                || !provider.packageProof().packageName().equals(ActivityThread.currentPackageName())) {
            throw new SecurityException("account provider endpoints do not match the active IPC call");
        }
        // Binder authenticates the UID. Treat an origin package on this interface as unverified.
        Endpoint uidOnlyCaller = new Endpoint(originalCaller.user(), originalCaller.uid(), null);
        return broker.dispatchDelegatedAccountCall(provider, uidOnlyCaller, accountType, call -> {
            Context prior = INBOUND.get();
            INBOUND.set(new Context(provider, accountType, call));
            try {
                return handler.get();
            } finally {
                if (prior == null) INBOUND.remove();
                else INBOUND.set(prior);
            }
        });
    }

    /** Null denotes no managed dispatch. Empty denotes denial within a managed dispatch. */
    static List<Account> visibleAccounts(String type, String targetPackage, String opPackageName) {
        Context context = INBOUND.get();
        if (context == null) return null;
        if (!context.type.equals(type)
                || !context.provider.packageProof().packageName().equals(opPackageName)) {
            return List.of();
        }
        return context.call.visibleAccountsForPackage(context.provider, targetPackage);
    }
}
