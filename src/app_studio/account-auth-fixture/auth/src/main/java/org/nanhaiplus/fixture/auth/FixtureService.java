package org.nanhaiplus.fixture.auth;

import android.accounts.AbstractAccountAuthenticator;
import android.accounts.Account;
import android.accounts.AccountAuthenticatorResponse;
import android.accounts.AccountManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.IBinder;
import android.os.SystemClock;

import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

public final class FixtureService extends Service {
    static final String TYPE = "org.nanhaiplus.fixture.account";
    static final String NAME = "synthetic";
    static final String TOKEN_TYPE = "default";
    static final String CLIENT_A = "org.nanhaiplus.fixture.clienta";
    static final String LOGIN_TICKET = "org.nanhaiplus.fixture.LOGIN";
    private static final long MAX_LOGIN_AGE_MS = 60_000;

    private static final class PendingLogin {
        final String ticket = UUID.randomUUID().toString();
        final long expiresAt = SystemClock.elapsedRealtime() + MAX_LOGIN_AGE_MS;
        final AccountAuthenticatorResponse response;

        PendingLogin(AccountAuthenticatorResponse response) {
            this.response = response;
        }
    }

    private static final AtomicReference<PendingLogin> pending = new AtomicReference<>();
    private Authenticator authenticator;

    static AccountAuthenticatorResponse loginResponse(String ticket, boolean consume) {
        PendingLogin login = pending.get();
        if (login == null || !login.ticket.equals(ticket)
                || SystemClock.elapsedRealtime() >= login.expiresAt
                || (consume && !pending.compareAndSet(login, null))) return null;
        return login.response;
    }

    @Override public void onCreate() {
        super.onCreate();
        authenticator = new Authenticator(this);
    }

    @Override public IBinder onBind(Intent intent) {
        if (!AccountManager.ACTION_AUTHENTICATOR_INTENT.equals(intent.getAction())) return null;
        return authenticator.getIBinder();
    }

    static Bundle accountResult() {
        Bundle result = new Bundle();
        result.putString(AccountManager.KEY_ACCOUNT_NAME, NAME);
        result.putString(AccountManager.KEY_ACCOUNT_TYPE, TYPE);
        return result;
    }

    static Bundle error(int code, String message) {
        Bundle result = new Bundle();
        result.putInt(AccountManager.KEY_ERROR_CODE, code);
        result.putString(AccountManager.KEY_ERROR_MESSAGE, message);
        return result;
    }

    private static final class Authenticator extends AbstractAccountAuthenticator {
        private final Context context;

        Authenticator(Context context) {
            super(context);
            this.context = context;
        }

        private boolean isClientA(Bundle options) {
            if (options == null || !CLIENT_A.equals(options.getString("androidPackageName"))) {
                return false;
            }
            String[] packages = context.getPackageManager().getPackagesForUid(
                    options.getInt("callerUid", -1));
            return packages != null && packages.length == 1 && CLIENT_A.equals(packages[0]);
        }

        @Override public Bundle addAccount(AccountAuthenticatorResponse response, String accountType,
                String tokenType, String[] features, Bundle options) {
            if (!TYPE.equals(accountType) || !TOKEN_TYPE.equals(tokenType) || !isClientA(options)) {
                return error(AccountManager.ERROR_CODE_BAD_ARGUMENTS, "Synthetic login denied");
            }
            PendingLogin login = new PendingLogin(response);
            pending.set(login);
            Intent intent = new Intent(context, LoginActivity.class);
            intent.putExtra(LOGIN_TICKET, login.ticket);
            Bundle result = new Bundle();
            result.putParcelable(AccountManager.KEY_INTENT, intent);
            return result;
        }

        @Override public Bundle getAuthToken(AccountAuthenticatorResponse response, Account account,
                String tokenType, Bundle options) {
            if (!TYPE.equals(account.type) || !NAME.equals(account.name)
                    || !TOKEN_TYPE.equals(tokenType) || !isClientA(options)) {
                return error(AccountManager.ERROR_CODE_BAD_ARGUMENTS, "Synthetic token denied");
            }
            for (Account known : AccountManager.get(context).getAccountsByType(TYPE)) {
                if (known.equals(account)) {
                    Bundle result = accountResult();
                    result.putString(AccountManager.KEY_AUTHTOKEN, "synthetic-" + UUID.randomUUID());
                    result.putLong(KEY_CUSTOM_TOKEN_EXPIRY, System.currentTimeMillis() + 120_000);
                    return result;
                }
            }
            return error(AccountManager.ERROR_CODE_BAD_ARGUMENTS, "Synthetic account absent");
        }

        @Override public String getAuthTokenLabel(String tokenType) { return "Synthetic token"; }
        @Override public Bundle editProperties(AccountAuthenticatorResponse r, String type) {
            throw new UnsupportedOperationException();
        }
        @Override public Bundle confirmCredentials(AccountAuthenticatorResponse r, Account a, Bundle o) {
            throw new UnsupportedOperationException();
        }
        @Override public Bundle updateCredentials(AccountAuthenticatorResponse r, Account a, String t,
                Bundle o) {
            throw new UnsupportedOperationException();
        }
        @Override public Bundle hasFeatures(AccountAuthenticatorResponse r, Account a, String[] f) {
            Bundle result = new Bundle();
            result.putBoolean(AccountManager.KEY_BOOLEAN_RESULT, f == null || f.length == 0);
            return result;
        }
    }
}
