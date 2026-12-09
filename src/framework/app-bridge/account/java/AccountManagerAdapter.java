/*
 * AccountManagerAdapter.java
 *
 * IAccountManager adapter for the "account" service (Context.ACCOUNT_SERVICE).
 * AOSP serves it from AccountManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("account").  AOSP 17 creates
 * AccountManager from ServiceManager.getService (SystemServiceRegistry.java:406-413)
 * and the client has no null guard; while unrouted getSystemService returned null
 * and GitHub (Application.onCreate), Google Authenticator, YouTube Studio and
 * Truecaller died on it (getClass NPE).  R-ADP-054.
 *
 * Behaviour is AccountLogic's (AOSP 17 AccountManagerService for this app: its own
 * account store, its own authenticators); this class is the binder surface and the
 * Android side:
 *  - authenticators: AOSP's route -- queryIntentServices(ACTION_AUTHENTICATOR_INTENT,
 *    GET_META_DATA) in this package, ServiceInfo.loadXmlMetaData, the
 *    "account-authenticator" root and AccountAuthenticatorCache.parseServiceAttributes
 *    (RegisteredServicesCache.java:489-500, 709-746; AccountAuthenticatorCache.java:58-79);
 *  - sessions: the authenticator service bound in-process (Context.bindService), each
 *    Transport call made as the account service (AccountServiceCall: AOSP's caller is
 *    system_server, holding ACCOUNT_MANAGER), results through AccountLogic.Session;
 *  - threads: IAccountAuthenticator and IAccountManagerResponse are oneway, so a remote
 *    caller gets them on a binder thread after the call returns.  Authenticator calls
 *    run on CALLS (a pool, the binder pool's role: an authenticator may block on the
 *    network), responses to the app on RESPONSES (one ordered thread), never inside
 *    the app's binder call; an exception thrown by the callee is logged and dropped,
 *    as a oneway transaction drops it;
 *  - broadcasts: delivered to this process's registered receivers
 *    (ActivityManagerAdapter.deliverToOwnReceivers).
 * Evidence and scope: system-services bridge specification 2.1,
 * s1-account/ACCOUNT-AOSP17.md (per-method table).
 */
package adapter.account;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.AuthenticatorDescription;
import android.accounts.IAccountAuthenticator;
import android.accounts.IAccountAuthenticatorResponse;
import android.accounts.IAccountManager;
import android.accounts.IAccountManagerResponse;
import android.app.ActivityThread;
import android.content.ClipData;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentSender;
import android.content.ServiceConnection;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.res.Resources;
import android.content.res.TypedArray;
import android.content.res.XmlResourceParser;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Parcelable;
import android.os.RemoteException;
import android.os.UserHandle;
import android.util.AttributeSet;
import android.util.Xml;

import adapter.activity.ActivityManagerAdapter;
import adapter.core.AccountServiceCall;
import adapter.core.AdapterLog;

import org.xmlpull.v1.XmlPullParser;

import java.io.File;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

public final class AccountManagerAdapter extends IAccountManager.Stub {

    private static final String TAG = "OH_AccountAdapter";
    /** AMS TIMEOUT_DELAY_MS (AccountManagerService.java:207): 15 minutes. */
    private static final long TIMEOUT_DELAY_MS = 1000 * 60 * 15;

    private static volatile AccountManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static AccountManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AccountManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AccountManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static final AtomicInteger sThreadId = new AtomicInteger();
    /** The binder pool's role for oneway calls into the authenticator. */
    private static final ExecutorService CALLS = Executors.newCachedThreadPool(r -> {
        Thread t = new Thread(r, "OH_AccountCalls-" + sThreadId.incrementAndGet());
        t.setDaemon(true);
        return t;
    });
    /** AccountStoreFile's platform calls: rename(2) and the directory fsync through android.system.Os. */
    private static final AccountStoreFile.Ops STORE_OPS = new AccountStoreFile.Ops() {
        @Override
        public void rename(String from, String to) throws IOException {
            try {
                android.system.Os.rename(from, to);
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            }
        }

        @Override
        public void fsyncDir(File dir) throws IOException {
            java.io.FileDescriptor fd = null;
            try {
                fd = android.system.Os.open(dir.getPath(), android.system.OsConstants.O_RDONLY, 0);
                android.system.Os.fsync(fd);
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            } finally {
                if (fd != null) {
                    try {
                        android.system.Os.close(fd);
                    } catch (android.system.ErrnoException ignored) {
                        // closing a read-only dir fd
                    }
                }
            }
        }

        @Override
        public void warn(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public void error(String message) {
            AdapterLog.e(TAG, message);
        }
    };

    /** Oneway IAccountManagerResponse deliveries to the app, in order. */
    private static final ExecutorService RESPONSES = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "OH_AccountResponses");
        t.setDaemon(true);
        return t;
    });
    private static final ScheduledExecutorService TIMEOUTS = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "OH_AccountTimeouts");
        t.setDaemon(true);
        return t;
    });

    private final AndroidHost mHost = new AndroidHost();
    private final AccountLogic mLogic = new AccountLogic(mHost);

    private AccountManagerAdapter() {
    }

    // ------------------------------------------------------------------
    // conversions

    private static AccountLogic.Acct acct(Account a) {
        return a == null ? null : new AccountLogic.Acct(a.name, a.type, a.getAccessId());
    }

    static Account account(AccountLogic.Acct a) {
        return new Account(new Account(a.name, a.type), a.accessId);
    }

    private static Account[] accounts(List<AccountLogic.Acct> list) {
        Account[] out = new Account[list.size()];
        for (int i = 0; i < out.length; i++) out[i] = account(list.get(i));
        return out;
    }

    /** addAccountInternal stores extras.getString(key) (AMS:2033-2044): non-String values are dropped. */
    private static Map<String, String> extras(Bundle extras) {
        if (extras == null) return null;
        Bundle.setDefusable(extras, true);
        Map<String, String> out = new HashMap<>();
        for (String key : extras.keySet()) out.put(key, extras.getString(key));
        return out;
    }

    private static AccountLogic.Response response(IAccountManagerResponse r) {
        return r == null ? null : new AmsResponse(r);
    }

    // ------------------------------------------------------------------
    // IAccountManager (order of IAccountManager.aidl)

    @Override
    public String getPassword(Account account) {
        return mLogic.getPassword(acct(account));
    }

    @Override
    public String getUserData(Account account, String key) {
        return mLogic.getUserData(acct(account), key);
    }

    @Override
    public AuthenticatorDescription[] getAuthenticatorTypes(int userId) {
        List<AccountLogic.Authenticator> list = mLogic.getAuthenticatorTypes(userId);
        AuthenticatorDescription[] out = new AuthenticatorDescription[list.size()];
        for (int i = 0; i < out.length; i++) out[i] = ((Info) list.get(i).info).description;
        return out;
    }

    @Override
    public Account[] getAccountsForPackage(String packageName, int uid, String opPackageName) {
        return accounts(mLogic.getAccountsForPackage(packageName, uid, opPackageName));
    }

    @Override
    public Account[] getAccountsByTypeForPackage(String type, String packageName, String opPackageName) {
        return accounts(mLogic.getAccountsByTypeForPackage(type, packageName, opPackageName));
    }

    @Override
    public Account[] getAccountsAsUser(String accountType, int userId, String opPackageName) {
        return accounts(mLogic.getAccountsAsUser(accountType, userId, opPackageName));
    }

    @Override
    public void hasFeatures(IAccountManagerResponse response, Account account, String[] features, int userId,
            String opPackageName) {
        mLogic.hasFeatures(response(response), acct(account), features, userId, opPackageName,
                run((a, r) -> a.hasFeatures(r, account, features)));
    }

    @Override
    public void getAccountByTypeAndFeatures(IAccountManagerResponse response, String accountType, String[] features,
            String opPackageName) {
        mLogic.getAccountByTypeAndFeatures(response(response), accountType, features, opPackageName,
                featureRun(features));
    }

    @Override
    public void getAccountsByFeatures(IAccountManagerResponse response, String accountType, String[] features,
            String opPackageName) {
        mLogic.getAccountsByFeatures(response(response), accountType, features, opPackageName, featureRun(features));
    }

    @Override
    public boolean addAccountExplicitly(Account account, String password, Bundle extras, String opPackageName) {
        return mLogic.addAccountExplicitly(acct(account), password, extras(extras), null, opPackageName);
    }

    @Override
    public void removeAccountAsUser(IAccountManagerResponse response, Account account, boolean expectActivityLaunch,
            int userId) {
        mLogic.removeAccountAsUser(response(response), acct(account), expectActivityLaunch, userId,
                run((a, r) -> a.getAccountRemovalAllowed(r, account)));
    }

    @Override
    public boolean removeAccountExplicitly(Account account) {
        return mLogic.removeAccountExplicitly(acct(account));
    }

    @Override
    public void copyAccountToUser(IAccountManagerResponse response, Account account, int userFrom, int userTo) {
        mLogic.copyAccountToUser();
    }

    @Override
    public void invalidateAuthToken(String accountType, String authToken) {
        mLogic.invalidateAuthToken(accountType, authToken);
    }

    @Override
    public String peekAuthToken(Account account, String authTokenType) {
        return mLogic.peekAuthToken(acct(account), authTokenType);
    }

    @Override
    public void setAuthToken(Account account, String authTokenType, String authToken) {
        mLogic.setAuthToken(acct(account), authTokenType, authToken);
    }

    @Override
    public void setPassword(Account account, String password) {
        mLogic.setPassword(acct(account), password, false);
    }

    @Override
    public void clearPassword(Account account) {
        mLogic.setPassword(acct(account), null, true);
    }

    @Override
    public void setUserData(Account account, String key, String value) {
        mLogic.setUserData(acct(account), key, value);
    }

    @Override
    public void updateAppPermission(Account account, String authTokenType, int uid, boolean value) {
        mLogic.updateAppPermission();
    }

    @Override
    public void getAuthToken(IAccountManagerResponse response, Account account, String authTokenType,
            boolean notifyOnAuthFailure, boolean expectActivityLaunch, Bundle options) {
        Bundle.setDefusable(options, true);
        final int uid = Binder.getCallingUid(), pid = Binder.getCallingPid();
        String callerPkg = options == null ? null : options.getString(AccountManager.KEY_ANDROID_PACKAGE_NAME);
        mLogic.getAuthToken(response(response), acct(account), authTokenType, notifyOnAuthFailure,
                expectActivityLaunch, callerPkg, options == null, run((a, r) -> {
                    // AMS:3176-3180: let the authenticator know the caller
                    options.putInt(AccountManager.KEY_CALLER_UID, uid);
                    options.putInt(AccountManager.KEY_CALLER_PID, pid);
                    if (notifyOnAuthFailure) options.putBoolean(AccountManager.KEY_NOTIFY_ON_FAILURE, true);
                    a.getAuthToken(r, account, authTokenType, options);
                }));
    }

    @Override
    public void addAccount(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) {
        mLogic.addAccount(response(response), accountType, expectActivityLaunch, null,
                addAccountRun(accountType, authTokenType, requiredFeatures, options));
    }

    @Override
    public void addAccountAsUser(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle options, int userId) {
        mLogic.addAccount(response(response), accountType, expectActivityLaunch, userId,
                addAccountRun(accountType, authTokenType, requiredFeatures, options));
    }

    /** addAccountAndLogMetrics (AMS:3574-3600): options + caller uid / pid. */
    private static AccountLogic.Run addAccountRun(String accountType, String authTokenType, String[] requiredFeatures,
            Bundle optionsIn) {
        Bundle.setDefusable(optionsIn, true);
        final Bundle options = optionsIn == null ? new Bundle() : optionsIn;
        options.putInt(AccountManager.KEY_CALLER_UID, Binder.getCallingUid());
        options.putInt(AccountManager.KEY_CALLER_PID, Binder.getCallingPid());
        return run((a, r) -> a.addAccount(r, accountType, authTokenType, requiredFeatures, options));
    }

    @Override
    public void updateCredentials(IAccountManagerResponse response, Account account, String authTokenType,
            boolean expectActivityLaunch, Bundle options) {
        Bundle.setDefusable(options, true);
        mLogic.updateCredentials(response(response), acct(account), expectActivityLaunch,
                run((a, r) -> a.updateCredentials(r, account, authTokenType, options)));
    }

    @Override
    public void editProperties(IAccountManagerResponse response, String accountType, boolean expectActivityLaunch) {
        mLogic.editProperties(response(response), accountType, expectActivityLaunch,
                run((a, r) -> a.editProperties(r, accountType)));
    }

    @Override
    public void confirmCredentialsAsUser(IAccountManagerResponse response, Account account, Bundle options,
            boolean expectActivityLaunch, int userId) {
        Bundle.setDefusable(options, true);
        mLogic.confirmCredentialsAsUser(response(response), acct(account), expectActivityLaunch, userId,
                run((a, r) -> a.confirmCredentials(r, account, options)));
    }

    @Override
    public boolean accountAuthenticated(Account account) {
        return mLogic.accountAuthenticated(acct(account));
    }

    @Override
    public void getAuthTokenLabel(IAccountManagerResponse response, String accountType, String authTokenType) {
        mLogic.getAuthTokenLabel(accountType, authTokenType);
    }

    @Override
    public void addSharedAccountsFromParentUser(int parentUserId, int userId, String opPackageName) {
        mLogic.addSharedAccountsFromParentUser();
    }

    @Override
    public void renameAccount(IAccountManagerResponse response, Account accountToRename, String newName) {
        AccountLogic.Acct result = mLogic.renameAccount(acct(accountToRename), newName);
        Bundle b = new Bundle();
        b.putString(AccountManager.KEY_ACCOUNT_NAME, result.name);
        b.putString(AccountManager.KEY_ACCOUNT_TYPE, result.type);
        b.putString(AccountManager.KEY_ACCOUNT_ACCESS_ID, result.accessId);
        response(response).onResult(new BundleResult(b));
    }

    @Override
    public String getPreviousName(Account account) {
        return mLogic.getPreviousName(acct(account));
    }

    @Override
    public void startAddAccountSession(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle optionsIn) {
        Bundle.setDefusable(optionsIn, true);
        final Bundle options = optionsIn == null ? new Bundle() : optionsIn;
        options.putInt(AccountManager.KEY_CALLER_UID, Binder.getCallingUid());   // AMS:3678-3681
        options.putInt(AccountManager.KEY_CALLER_PID, Binder.getCallingPid());
        mLogic.startAddAccountSession(response(response), accountType, expectActivityLaunch,
                run((a, r) -> a.startAddAccountSession(r, accountType, authTokenType, requiredFeatures, options)));
    }

    @Override
    public void startUpdateCredentialsSession(IAccountManagerResponse response, Account account,
            String authTokenType, boolean expectActivityLaunch, Bundle loginOptions) {
        Bundle.setDefusable(loginOptions, true);
        mLogic.startUpdateCredentialsSession(response(response), acct(account), expectActivityLaunch,
                loginOptions == null, run((a, r) -> a.startUpdateCredentialsSession(r, account, authTokenType,
                        loginOptions)));
    }

    @Override
    public void finishSessionAsUser(IAccountManagerResponse response, Bundle sessionBundle,
            boolean expectActivityLaunch, Bundle appInfo, int userId) {
        Bundle.setDefusable(sessionBundle, true);
        boolean empty = sessionBundle == null || sessionBundle.size() == 0;
        Bundle decrypted = null;
        if (!empty) {
            try {
                decrypted = SessionBundleCrypto.getInstance().decryptBundle(sessionBundle);
            } catch (GeneralSecurityException | RuntimeException e) {
                decrypted = null;
            }
        }
        String type = decrypted == null ? null : decrypted.getString(AccountManager.KEY_ACCOUNT_TYPE);
        final Bundle bundle = decrypted;
        if (bundle != null && !AccountLogic.isEmpty(type)) {
            if (appInfo != null) bundle.putAll(appInfo);
            bundle.putInt(AccountManager.KEY_CALLER_UID, Binder.getCallingUid());
            bundle.putInt(AccountManager.KEY_CALLER_PID, Binder.getCallingPid());
        }
        final String accountType = type;
        mLogic.finishSessionAsUser(response(response), empty, expectActivityLaunch, userId, decrypted != null, type,
                run((a, r) -> a.finishSession(r, accountType, bundle)));
    }

    @Override
    public boolean someUserHasAccount(Account account) {
        mLogic.someUserHasAccount();
        return false;   // not reached: only the system uid passes (the caller here is the app)
    }

    @Override
    public void isCredentialsUpdateSuggested(IAccountManagerResponse response, Account account, String statusToken) {
        mLogic.isCredentialsUpdateSuggested(response(response), acct(account), statusToken,
                run((a, r) -> a.isCredentialsUpdateSuggested(r, account, statusToken)));
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public Map getPackagesAndVisibilityForAccount(Account account) {
        return mLogic.getPackagesAndVisibilityForAccount(acct(account));
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public boolean addAccountExplicitlyWithVisibility(Account account, String password, Bundle extras, Map visibility,
            String opPackageName) {
        return mLogic.addAccountExplicitly(acct(account), password, extras(extras), (Map<String, Integer>) visibility,
                opPackageName);
    }

    @Override
    public boolean setAccountVisibility(Account a, String packageName, int newVisibility) {
        return mLogic.setAccountVisibility(acct(a), packageName, newVisibility);
    }

    @Override
    public int getAccountVisibility(Account a, String packageName) {
        return mLogic.getAccountVisibility(acct(a), packageName);
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public Map getAccountsAndVisibilityForPackage(String packageName, String accountType) {
        Map<Account, Integer> out = new java.util.LinkedHashMap<>();
        for (Map.Entry<AccountLogic.Acct, Integer> e
                : mLogic.getAccountsAndVisibilityForPackage(packageName, accountType).entrySet()) {
            out.put(account(e.getKey()), e.getValue());
        }
        return out;
    }

    @Override
    public void registerAccountListener(String[] accountTypes, String opPackageName) {
        mLogic.registerAccountListener(accountTypes, opPackageName);
    }

    @Override
    public void unregisterAccountListener(String[] accountTypes, String opPackageName) {
        mLogic.unregisterAccountListener(accountTypes, opPackageName);
    }

    @Override
    public boolean hasAccountAccess(Account account, String packageName, UserHandle userHandle) {
        mLogic.systemOnly();
        return false;   // not reached (system uid only)
    }

    @Override
    public IntentSender createRequestAccountAccessIntentSenderAsUser(Account account, String packageName,
            UserHandle userHandle) {
        mLogic.systemOnly();
        return null;    // not reached (system uid only)
    }

    @Override
    public void onAccountAccessed(String token) {
        mLogic.onAccountAccessed(token);
    }

    // ------------------------------------------------------------------
    // authenticator calls

    private interface AuthCall {
        void call(IAccountAuthenticator authenticator, IAccountAuthenticatorResponse response) throws RemoteException;
    }

    private interface FeatureCall {
        void call(IAccountAuthenticator authenticator, IAccountAuthenticatorResponse response, Account account)
                throws RemoteException;
    }

    private static AccountLogic.Run run(AuthCall c) {
        return (auth, resp) -> invoke(() -> c.call((IAccountAuthenticator) auth, (IAccountAuthenticatorResponse) resp));
    }

    private static AccountLogic.FeatureRun featureRun(String[] features) {
        FeatureCall c = (a, r, account) -> a.hasFeatures(r, account, features);
        return (auth, resp, acct) -> invoke(
                () -> c.call((IAccountAuthenticator) auth, (IAccountAuthenticatorResponse) resp, account(acct)));
    }

    /**
     * One oneway call into this app's authenticator, as the account service (AccountServiceCall: the Transport's
     * @EnforcePermission(ACCOUNT_MANAGER) helper sees AOSP's system_server caller).  RemoteException -- and any
     * exception our in-process Transport invocation throws, e.g. that helper's SecurityException if the grant ever
     * failed -- is the Session's immediate onError(ERROR_CODE_REMOTE_EXCEPTION, "remote exception") (AMS:5306-5317)
     * rather than a 15-minute wait.  The app's own authenticator code cannot throw out of the Transport: the
     * Transport turns its exceptions into response.onError (AbstractAccountAuthenticator handleException).
     */
    private static void invoke(AccountServiceCall.Body<RemoteException> body) throws AccountLogic.RemoteFailure {
        try {
            AccountServiceCall.run(body);
        } catch (RemoteException e) {
            throw new AccountLogic.RemoteFailure(String.valueOf(e));
        } catch (RuntimeException e) {
            AdapterLog.e(TAG, "[account] authenticator call threw: " + e + " -> onError(1, remote exception)");
            throw new AccountLogic.RemoteFailure(String.valueOf(e));
        }
    }

    /** IAccountAuthenticatorResponse handed to the authenticator: Session.onResult / onError. */
    private static final class AuthResponse extends IAccountAuthenticatorResponse.Stub {
        private final AccountLogic.Session mSession;

        AuthResponse(AccountLogic.Session session) {
            mSession = session;
        }

        @Override
        public void onResult(Bundle value) {
            Bundle.setDefusable(value, true);
            mSession.onResult(value == null ? null : new BundleResult(value));
        }

        @Override
        public void onRequestContinued() {
            mSession.onRequestContinued();
        }

        @Override
        public void onError(int errorCode, String errorMessage) {
            mSession.onError(errorCode, errorMessage);
        }
    }

    // ------------------------------------------------------------------
    // the app's response and the result bundle

    /** IAccountManagerResponse (oneway): delivered on RESPONSES; RemoteException / anything thrown is dropped. */
    private static final class AmsResponse implements AccountLogic.Response, AccountLogic.ResultFactory {
        private final IAccountManagerResponse mResponse;

        AmsResponse(IAccountManagerResponse response) {
            mResponse = response;
        }

        @Override
        public AccountLogic.Result newResult() {
            return new BundleResult(new Bundle());
        }

        @Override
        public void onResult(AccountLogic.Result result) {
            final Bundle b = ((BundleResult) result).mBundle;
            RESPONSES.execute(() -> {
                try {
                    mResponse.onResult(b);
                } catch (RemoteException | RuntimeException e) {
                    AdapterLog.w(TAG, "[account] response onResult dropped: " + e);
                }
            });
        }

        @Override
        public void onError(int errorCode, String errorMessage) {
            RESPONSES.execute(() -> {
                try {
                    mResponse.onError(errorCode, errorMessage);
                } catch (RemoteException | RuntimeException e) {
                    AdapterLog.w(TAG, "[account] response onError dropped: " + e);
                }
            });
        }
    }

    static final class BundleResult implements AccountLogic.Result {
        final Bundle mBundle;

        BundleResult(Bundle bundle) {
            mBundle = bundle;
        }

        @Override public boolean containsKey(String key) { return mBundle.containsKey(key); }
        @Override public String getString(String key) { return mBundle.getString(key); }
        @Override public boolean getBoolean(String key, boolean def) { return mBundle.getBoolean(key, def); }
        @Override public int getInt(String key, int def) { return mBundle.getInt(key, def); }
        @Override public long getLong(String key, long def) { return mBundle.getLong(key, def); }
        @Override public void putString(String key, String value) { mBundle.putString(key, value); }
        @Override public void putBoolean(String key, boolean value) { mBundle.putBoolean(key, value); }
        @Override public void putLong(String key, long value) { mBundle.putLong(key, value); }
        @Override public void remove(String key) { mBundle.remove(key); }
        @Override public AccountLogic.Result newResult() { return new BundleResult(new Bundle()); }

        @Override
        public void putAccounts(String key, List<AccountLogic.Acct> list) {
            mBundle.putParcelableArray(key, accounts(list));
        }

        /**
         * Session.checkKeyIntent + checkKeyIntentParceledCorrectly (AMS:5146-5233).  The signature step for a target in
         * another uid goes through PackageManager.checkSignatures(uid, uid), whose adapter (checkUidSignatures) compares
         * the two uids' real signing certificates as AOSP does (SigningLogic, R-ADP-071; it answered SIGNATURE_MATCH
         * for every pair before); a target in this app's own uid needs no signature check.
         */
        @Override
        public boolean checkKeyIntent(int authUid) {
            if (!parceledCorrectly(mBundle)) return false;
            Intent intent = mBundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            if (intent == null) return true;
            if (intent.getClipData() == null) intent.setClipData(ClipData.newPlainText(null, null));
            Context ctx = context();
            if (ctx == null) return false;
            final long bid = Binder.clearCallingIdentity();
            try {
                PackageManager pm = ctx.getPackageManager();
                ResolveInfo resolveInfo = pm.resolveActivityAsUser(intent, 0, UserHandle.myUserId());
                if (resolveInfo == null) return false;
                if ("content".equals(intent.getScheme())) return false;
                ActivityInfo target = resolveInfo.activityInfo;
                int targetUid = target.getUid();
                boolean exportedSystem = "android".equals(target.packageName)
                        && "android.accounts.CantAddAccountActivity".equals(target.name);
                if (!exportedSystem && targetUid != authUid
                        && pm.checkSignatures(targetUid, authUid) != PackageManager.SIGNATURE_MATCH) {
                    AdapterLog.w(TAG, String.format("KEY_INTENT resolved to an Activity (%s) in a package (%s) that "
                            + "does not share a signature with the supplying authenticator.", target.name,
                            target.packageName));
                    return false;
                }
                intent.setComponent(target.getComponentName());
                mBundle.putParcelable(AccountManager.KEY_INTENT, intent);
                return true;
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[account] checkKeyIntent failed: " + e);
                return false;
            } finally {
                Binder.restoreCallingIdentity(bid);
            }
        }

        private static boolean parceledCorrectly(Bundle bundle) {
            Parcel p = Parcel.obtain();
            p.writeBundle(bundle);
            p.setDataPosition(0);
            Bundle simulateBundle = p.readBundle();
            p.recycle();
            Intent intent = bundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            Intent simulateIntent = simulateBundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            if (intent == null) return simulateIntent == null;
            if (simulateIntent == null) return false;
            if (intent.getClass() != Intent.class || simulateIntent.getClass() != Intent.class) return false;
            if (!intent.filterEquals(simulateIntent)) return false;
            if (intent.getSelector() != simulateIntent.getSelector()) return false;
            int prohibitedFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION;
            return (simulateIntent.getFlags() & prohibitedFlags) == 0;
        }

        /** StartAccountSession (AMS:3800-3826). */
        @Override
        public boolean sealSessionBundle(String accountType) {
            Bundle sessionBundle = mBundle.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE);
            if (sessionBundle == null) return true;
            sessionBundle.putString(AccountManager.KEY_ACCOUNT_TYPE, accountType);
            try {
                mBundle.putBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE,
                        SessionBundleCrypto.getInstance().encryptBundle(sessionBundle));
                return true;
            } catch (GeneralSecurityException e) {
                return false;
            }
        }
    }

    // ------------------------------------------------------------------

    private static volatile Context sBoundPackageContext;

    /** The app's context; before the Application exists, a package context for the bound package (as locale). */
    static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) return app;
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return sys;
            }
        }
        return c;
    }

    /** What the adapter keeps per authenticator. */
    static final class Info {
        final AuthenticatorDescription description;
        final ComponentName component;

        Info(AuthenticatorDescription description, ComponentName component) {
            this.description = description;
            this.component = component;
        }
    }

    private final class AndroidHost implements AccountLogic.Host {
        private volatile List<AccountLogic.Authenticator> mAuthenticators;
        private final Map<AccountLogic.Session, ServiceConnection> mBindings = new ConcurrentHashMap<>();
        private final Map<AccountLogic.Session, ScheduledFuture<?>> mTimeouts = new ConcurrentHashMap<>();
        private volatile boolean mMetaDataFallbackNoted;

        @Override public int callingUid() { return Binder.getCallingUid(); }
        @Override public int callingPid() { return Binder.getCallingPid(); }
        @Override public int userId() { return UserHandle.myUserId(); }
        @Override public long currentTimeMillis() { return System.currentTimeMillis(); }
        @Override public String newAccessId() { return UUID.randomUUID().toString(); }

        @Override
        public boolean callerHasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public int packageUid(String packageName) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean packageHasPermission(String packageName, String... permissions) {
            Context ctx = context();
            if (ctx == null) return false;
            for (String p : permissions) {
                try {
                    if (ctx.getPackageManager().checkPermission(p, packageName) == PackageManager.PERMISSION_GRANTED) {
                        return true;
                    }
                } catch (RuntimeException e) {
                    // not known: not permitted
                }
            }
            return false;
        }

        @Override
        public int packageTargetSdk(String packageName) {
            Context ctx = context();
            if (ctx == null) return -1;
            try {
                return ctx.getPackageManager().getApplicationInfo(packageName, 0).targetSdkVersion;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        /** checkSignatures(uid, uid): see checkKeyIntent -- the uids' real certificates (SigningLogic, R-ADP-071). */
        @Override
        public boolean signatureMatch(int uidA, int uidB) {
            Context ctx = context();
            if (ctx == null) return false;
            try {
                return ctx.getPackageManager().checkSignatures(uidA, uidB) == PackageManager.SIGNATURE_MATCH;
            } catch (RuntimeException e) {
                return false;
            }
        }

        @Override
        public List<AccountLogic.Authenticator> authenticators() {
            List<AccountLogic.Authenticator> list = mAuthenticators;
            if (list == null) {
                synchronized (this) {
                    list = mAuthenticators;
                    if (list == null) {
                        list = discover();
                        mAuthenticators = list;
                    }
                }
            }
            return list;
        }

        /**
         * AccountAuthenticatorCache over this package (RegisteredServicesCache.java:489-500, 709-746): the services
         * matching ACTION_AUTHENTICATOR_INTENT with meta-data AUTHENTICATOR_META_DATA_NAME whose XML starts with
         * "account-authenticator"; one authenticator per type, the first.  Only this package's services can run
         * in this process; the package does not change while it runs, so this is computed once.
         */
        private List<AccountLogic.Authenticator> discover() {
            Context ctx = context();
            if (ctx == null) return Collections.emptyList();
            PackageManager pm = ctx.getPackageManager();
            int flags = PackageManager.GET_META_DATA | PackageManager.MATCH_DIRECT_BOOT_AWARE
                    | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
            List<ResolveInfo> found;
            try {
                found = pm.queryIntentServices(
                        new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT).setPackage(ctx.getPackageName()), flags);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[account] authenticator query failed: " + e);
                return Collections.emptyList();
            }
            List<AccountLogic.Authenticator> out = new ArrayList<>();
            List<String> types = new ArrayList<>();
            for (ResolveInfo ri : found == null ? Collections.<ResolveInfo>emptyList() : found) {
                ServiceInfo si = ri.serviceInfo;
                ComponentName cn = new ComponentName(si.packageName, si.name);
                if (si.metaData == null) {
                    // Defensive: query results used to lose the caller's flags (AndroidPackageResolver.buildResolveInfo,
                    // fixed by R-ADP-055); getServiceInfo honours GET_META_DATA either way.
                    if (!mMetaDataFallbackNoted) {
                        mMetaDataFallbackNoted = true;
                        AdapterLog.w(TAG, "[account] query result without meta-data: authenticator meta-data read "
                                + "through getServiceInfo(GET_META_DATA)");
                    }
                    try {
                        si = pm.getServiceInfo(cn, flags);
                    } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                        continue;
                    }
                }
                AuthenticatorDescription desc = parse(pm, si);
                if (desc == null || types.contains(desc.type)) continue;
                types.add(desc.type);
                out.add(new AccountLogic.Authenticator(desc.type, si.packageName, si.applicationInfo.uid,
                        desc.customTokens, new Info(desc, cn)));
                AdapterLog.i(TAG, "[account] authenticator " + desc.type + " -> " + cn.flattenToShortString());
            }
            return Collections.unmodifiableList(out);
        }

        /** RegisteredServicesCache.parseServiceInfo + AccountAuthenticatorCache.parseServiceAttributes. */
        private AuthenticatorDescription parse(PackageManager pm, ServiceInfo si) {
            XmlResourceParser parser = null;
            try {
                parser = si.loadXmlMetaData(pm, AccountManager.AUTHENTICATOR_META_DATA_NAME);
                if (parser == null) {
                    AdapterLog.w(TAG, "[account] No " + AccountManager.AUTHENTICATOR_META_DATA_NAME + " meta-data: "
                            + si.name);
                    return null;
                }
                AttributeSet attrs = Xml.asAttributeSet(parser);
                int type;
                while ((type = parser.next()) != XmlPullParser.END_DOCUMENT && type != XmlPullParser.START_TAG) {
                }
                if (!AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME.equals(parser.getName())) {
                    AdapterLog.w(TAG, "[account] Meta-data does not start with "
                            + AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME + " tag: " + si.name);
                    return null;
                }
                Resources res = pm.getResourcesForApplication(si.applicationInfo);
                TypedArray sa = res.obtainAttributes(attrs, com.android.internal.R.styleable.AccountAuthenticator);
                try {
                    String accountType = sa.getString(com.android.internal.R.styleable.AccountAuthenticator_accountType);
                    int labelId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_label, 0);
                    int iconId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_icon, 0);
                    int smallIconId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_smallIcon, 0);
                    int prefId = sa.getResourceId(
                            com.android.internal.R.styleable.AccountAuthenticator_accountPreferences, 0);
                    boolean customTokens = sa.getBoolean(
                            com.android.internal.R.styleable.AccountAuthenticator_customTokens, false);
                    if (accountType == null || accountType.isEmpty()) return null;
                    return new AuthenticatorDescription(accountType, si.packageName, labelId, iconId, smallIconId,
                            prefId, customTokens);
                } finally {
                    sa.recycle();
                }
            } catch (Exception e) {
                AdapterLog.w(TAG, "[account] unable to parse authenticator " + si.name + ": " + e);
                return null;
            } finally {
                if (parser != null) parser.close();
            }
        }

        @Override
        public List<String> accountRemovedReceivers(String packageName) {
            Context ctx = context();
            if (ctx == null) return Collections.emptyList();
            Intent intent = new Intent(AccountManager.ACTION_ACCOUNT_REMOVED);
            intent.setFlags(Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            if (packageName != null) intent.setPackage(packageName);
            List<String> out = new ArrayList<>();
            try {
                for (ResolveInfo ri : ctx.getPackageManager().queryBroadcastReceivers(intent, 0)) {
                    String p = ri.activityInfo.applicationInfo.packageName;
                    if (!out.contains(p)) out.add(p);
                }
            } catch (RuntimeException e) {
                // none known
            }
            return out;
        }

        /** The store's files in the app's no-backup directory; null before the app context exists. */
        private AccountStoreFile storeFile() {
            Context ctx = context();
            return ctx == null ? null : new AccountStoreFile(ctx.getNoBackupFilesDir(), android.os.Process.myPid(), STORE_OPS);
        }

        @Override
        public byte[] load() {
            AccountStoreFile f = storeFile();
            return f == null ? null : f.load();
        }

        @Override
        public boolean save(byte[] data) {
            AccountStoreFile f = storeFile();
            return f != null && f.save(data);
        }

        @Override
        public long storeGeneration() {
            AccountStoreFile f = storeFile();
            return f == null ? -1 : f.storeGeneration();
        }

        @Override
        public Object lockStore() {
            AccountStoreFile f = storeFile();
            return f == null ? null : f.lockStore();
        }

        @Override
        public void unlockStore(Object token) {
            AccountStoreFile.unlockStore(token, STORE_OPS);   // released whether or not the context is there
        }

        private void deliver(Intent intent, String what) {
            int n = ActivityManagerAdapter.getInstance().deliverToOwnReceivers(intent);
            AdapterLog.i(TAG, "[account] " + what + " delivered to " + n + " registered receiver(s) of this process");
        }

        private boolean own(String packageName) {
            Context ctx = context();
            return ctx != null && ctx.getPackageName().equals(packageName);
        }

        /** notifyPackage (AMS:1024-1031). */
        @Override
        public void notifyPackage(String packageName) {
            if (!own(packageName)) return;
            Intent intent = new Intent(AccountManager.ACTION_VISIBLE_ACCOUNTS_CHANGED);
            intent.setPackage(packageName);
            intent.setFlags(Intent.FLAG_RECEIVER_REGISTERED_ONLY);
            deliver(intent, AccountManager.ACTION_VISIBLE_ACCOUNTS_CHANGED);
        }

        /** sendAccountsChangedBroadcast (AMS:217-237, 1106-1114). */
        @Override
        public void sendAccountsChanged() {
            Intent intent = new Intent(AccountManager.LOGIN_ACCOUNTS_CHANGED_ACTION);
            intent.setFlags(Intent.FLAG_RECEIVER_REGISTERED_ONLY_BEFORE_BOOT | Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            deliver(intent, AccountManager.LOGIN_ACCOUNTS_CHANGED_ACTION);
        }

        /** sendAccountRemovedBroadcast (AMS:1116-1134). */
        @Override
        public void sendAccountRemoved(String packageName, String name, String type) {
            if (!own(packageName)) return;
            Intent intent = new Intent(AccountManager.ACTION_ACCOUNT_REMOVED);
            intent.setFlags(Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            intent.setPackage(packageName);
            intent.putExtra(AccountManager.KEY_ACCOUNT_NAME, name);
            intent.putExtra(AccountManager.KEY_ACCOUNT_TYPE, type);
            deliver(intent, AccountManager.ACTION_ACCOUNT_REMOVED);
        }

        /**
         * AccountManager.invalidateLocalAccountsDataCaches / UserDataCaches: the client caches (PropertyInvalidated-
         * Cache on cache_key.system_server.accounts_data / account_user_data) are inactive here -- their nonce is
         * never set without system_server, so every query reaches this service (PropertyInvalidatedCache.java:
         * 1649-1662) -- and invalidating would write that system property from the app.  Nothing to do.
         */
        @Override public void invalidateAccountsCache() { }
        @Override public void invalidateUserDataCache() { }

        /** bindToAuthenticator (AMS:5504-5548): explicit component, BIND_AUTO_CREATE. */
        @Override
        public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) {
            Context ctx = context();
            if (ctx == null) return false;
            ServiceConnection conn = new ServiceConnection() {
                @Override
                public void onServiceConnected(ComponentName name, IBinder service) {
                    IAccountAuthenticator authenticator = IAccountAuthenticator.Stub.asInterface(service);
                    CALLS.execute(() -> s.connected(authenticator, new AuthResponse(s)));
                }

                @Override
                public void onServiceDisconnected(ComponentName name) {
                    s.disconnected();
                }

                @Override
                public void onNullBinding(ComponentName name) {
                    s.disconnected();
                }
            };
            Intent intent = new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT);
            intent.setComponent(((Info) a.info).component);
            mBindings.put(s, conn);
            boolean bound;
            try {
                bound = ctx.bindService(intent, conn, Context.BIND_AUTO_CREATE);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[account] bindService to " + intent.getComponent() + " failed: " + e);
                bound = false;
            }
            if (!bound) {
                mBindings.remove(s);
                try {
                    ctx.unbindService(conn);
                } catch (RuntimeException e) {
                    // never bound
                }
                return false;
            }
            return true;
        }

        @Override
        public void unbindAuthenticator(AccountLogic.Session s) {
            ServiceConnection conn = mBindings.remove(s);
            Context ctx = context();
            if (conn != null && ctx != null) {
                try {
                    ctx.unbindService(conn);
                } catch (RuntimeException e) {
                    AdapterLog.w(TAG, "[account] unbindService: " + e);
                }
            }
        }

        @Override
        public void scheduleTimeout(AccountLogic.Session s) {
            mTimeouts.put(s, TIMEOUTS.schedule(() -> {
                mTimeouts.remove(s);
                s.onTimedOut();
            }, TIMEOUT_DELAY_MS, TimeUnit.MILLISECONDS));
        }

        @Override
        public void cancelTimeout(AccountLogic.Session s) {
            ScheduledFuture<?> f = mTimeouts.remove(s);
            if (f != null) f.cancel(false);
        }

        private final java.util.Set<String> mSaid = java.util.Collections.synchronizedSet(new java.util.HashSet<>());

        @Override
        public void logPartial(String message) {
            if (mSaid.add(message)) AdapterLog.w(TAG, message);
        }
    }
}
