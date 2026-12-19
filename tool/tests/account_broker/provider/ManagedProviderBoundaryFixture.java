package adapter.account;

import android.app.ActivityThread;
import android.os.Binder;
import android.os.Process;

import adapter.account.host.AccountBroker;
import adapter.account.host.AccountBroker.Account;
import adapter.account.host.AccountBroker.Endpoint;
import java.util.List;
import java.util.function.Supplier;

public final class ManagedProviderBoundaryFixture {
    public static <T> T dispatch(AccountBroker broker, Endpoint provider, Endpoint caller, String type,
                                 Supplier<T> handler) {
        Process.processUid = provider.uid();
        ActivityThread.packageName = provider.packageProof().packageName();
        Binder.callerUid = caller.uid();
        return ManagedAccountProvider.dispatch(broker, provider, caller, type, handler);
    }

    public static List<Account> query(Endpoint provider, String type, String target) {
        return ManagedAccountProvider.visibleAccounts(type, target, provider.packageProof().packageName());
    }

    public static void verify(AccountBroker broker, Endpoint provider, Endpoint caller, Account account) {
        String providerPackage = provider.packageProof().packageName();
        String callerPackage = "fixture.a";
        Process.processUid = provider.uid();
        ActivityThread.packageName = providerPackage;
        Binder.callerUid = caller.uid() + 1;
        try {
            ManagedAccountProvider.dispatch(broker, provider, caller, account.type(), () -> {
                throw new AssertionError("provider dispatch must verify the original Binder UID");
            });
            throw new AssertionError("provider dispatch accepted a wrong Binder UID");
        } catch (SecurityException expected) {
            Binder.callerUid = caller.uid();
        }
        List<Account> found = ManagedAccountProvider.dispatch(broker, provider, caller, account.type(), () -> {
            if (!ManagedAccountProvider.visibleAccounts(account.type(), callerPackage, callerPackage).isEmpty()) {
                throw new AssertionError("provider dispatch accepted the wrong opPackageName");
            }
            // The platform may clear Binder identity after capturing the caller at this ingress.
            Binder.callerUid = Process.processUid;
            return ManagedAccountProvider.visibleAccounts(account.type(), callerPackage, providerPackage);
        });
        if (!found.equals(List.of(account))) throw new AssertionError("provider dispatch lost its verified origin");
        if (ManagedAccountProvider.visibleAccounts(account.type(), callerPackage, providerPackage) != null) {
            throw new AssertionError("provider dispatch context outlived the inbound call");
        }
    }
}
