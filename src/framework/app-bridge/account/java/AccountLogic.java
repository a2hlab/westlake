/*
 * AccountLogic.java
 *
 * The "account" service (IAccountManager) as AOSP 17 AccountManagerService answers
 * an app caller (S1, R-ADP-054).  The service runs in the app's own process, so
 * the store is this app's own (persisted in its private data, as AMS keeps its
 * accounts DB) and the only authenticators are the ones the app's manifest
 * declares (LocationManagerAdapter's sibling AccountManagerAdapter finds them by
 * AOSP's route).  No Android types: the platform side is Host, Result and
 * Response, so tool/tests/host_account_test.py drives every branch, sessions
 * included.  Account objects are Acct (name, type, accessId) here.
 *
 * Source: frameworks/base android-17.0.0_r1 (94b4c163)
 *   services/core/java/com/android/server/accounts/AccountManagerService.java (AMS)
 *   services/core/java/com/android/server/accounts/AccountsDb.java (ADB)
 *   core/java/android/accounts/AccountManager.java (AM)
 * Per-method table with cites: evidence/fix-system-services-batch/s1-account/ACCOUNT-AOSP17.md.
 *
 * Scenario facts this device fixes: one user (0), unlocked (isLocalUnlockedUser);
 * no DISALLOW_MODIFY_ACCOUNTS restriction and no device / profile owner (no DPM),
 * so canUserModifyAccounts* are true and isProfileOwner false; restricted
 * profiles do not exist, so the shared-account paths are never taken.
 *
 * One store per app, shared by its processes (AMS is one process): every write
 * takes the cross-process store lock, reloads the store if another process wrote
 * since (a generation counter in the file header), and stores the next
 * generation; reads compare the header and reload too.  Listeners and broadcasts
 * stay per process ([PARTIAL]).  A store that exists but cannot be read is never
 * overwritten: only a missing file is an empty store.
 */
package adapter.account;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

public final class AccountLogic {

    /** An authenticator of this app (AccountAuthenticatorCache entry); info is the adapter's own data. */
    public static final class Authenticator {
        public final String type;
        public final String packageName;
        public final int uid;
        public final boolean customTokens;
        public final Object info;

        public Authenticator(String type, String packageName, int uid, boolean customTokens, Object info) {
            this.type = type;
            this.packageName = packageName;
            this.uid = uid;
            this.customTokens = customTokens;
            this.info = info;
        }
    }

    /** android.accounts.Account: name, type and the per-cache-entry accessId (AMS:6355-6368). */
    public static final class Acct {
        public final String name;
        public final String type;
        public final String accessId;

        public Acct(String name, String type, String accessId) {
            this.name = name;
            this.type = type;
            this.accessId = accessId;
        }

        @Override
        public boolean equals(Object o) {
            // Account.equals: name and type only
            return o instanceof Acct && ((Acct) o).name.equals(name) && ((Acct) o).type.equals(type);
        }

        @Override
        public int hashCode() {
            return 31 * name.hashCode() + type.hashCode();
        }

        @Override
        public String toString() {
            return "Account {name=" + name + ", type=" + type + "}";
        }
    }

    public interface Host {
        int callingUid();
        int callingPid();
        int userId();
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean callerHasPermission(String permission);
        /** The uid of packageName if the caller can see it (canCallerAccessPackage / getPackageUidAsUser), else -1. */
        int packageUid(String packageName);
        /** AMS isPermittedForPackage: the package holds one of the permissions (and its app-op, if any). */
        boolean packageHasPermission(String packageName, String... permissions);
        /** ApplicationInfo.targetSdkVersion of packageName, or -1 when it is not found. */
        int packageTargetSdk(String packageName);
        /** PackageManagerInternal.hasSignatureCapability(uidA, uidB, AUTH) for two different uids. */
        boolean signatureMatch(int uidA, int uidB);
        /** True only when the coordinated D2 account bridge feature is enabled (OFF = main exact behavior). */
        default boolean d2AccountBridgeEnabled() { return false; }
        /** True only when auth is owned by this running process (local UID). */
        default boolean isLocalAuthenticatorOwner(Authenticator auth) { return auth != null; }
        /** Real BMS/PM signature comparison by package name (empty/missing signature = false). */
        default boolean packageSignatureMatch(String pkgA, String pkgB) { return false; }
        /** Immutable caller identity for 6-tuple token cache key; null = unproven (fail-closed, skip cache). */
        default String callerIdentityKey(String pkg) { return pkg == null ? "" : pkg; }
        /** Immutable owner identity for 6-tuple token cache key; null = unproven (fail-closed, skip cache). */
        default String ownerIdentityKey(String accountType) { return accountType == null ? "" : accountType; }
        /** This process's verified package name (used to scope local invalidateAuthToken under D2 ON). */
        default String ownPackageName() { return null; }
        /** Run a session callback with any verified D2 peer context captured when the session was bound. */
        default void runInSessionContext(Session s, Runnable action) { action.run(); }
        /** This app's registered authenticators (AccountAuthenticatorCache.getAllServices). */
        List<Authenticator> authenticators();
        /** Packages with a receiver for ACTION_ACCOUNT_REMOVED (queryBroadcastReceivers; packageName null = all). */
        List<String> accountRemovedReceivers(String packageName);
        /** The persisted store; null only when there is none yet; an empty array when it exists but could not be read. */
        byte[] load();
        /** Persist the store atomically; false when the write failed. */
        boolean save(byte[] data);
        /**
         * The generation in the store file's header as it is now (every write, by any process, stores the next one);
         * -1 when there is no store, STAMP_UNREADABLE when the header cannot be read.
         */
        long storeGeneration();
        /** Take the cross-process store lock (the app's other processes share the file); null when it is unavailable. */
        Object lockStore();
        void unlockStore(Object token);
        void notifyPackage(String packageName);
        void sendAccountsChanged();
        void sendAccountRemoved(String packageName, String name, String type);
        /** AccountManager.invalidateLocalAccountsDataCaches / invalidateLocalAccountUserDataCaches. */
        void invalidateAccountsCache();
        void invalidateUserDataCache();
        long currentTimeMillis();
        String newAccessId();
        /** Start bind of the type's authenticator for s; false when there is none or bindService fails (AMS:5504-5548). */
        boolean bindAuthenticator(Authenticator a, Session s);
        void unbindAuthenticator(Session s);
        void scheduleTimeout(Session s);
        void cancelTimeout(Session s);
        void logPartial(String message);
    }

    /** IAccountManagerResponse (oneway): the adapter delivers off the caller's thread; a dead caller is ignored. */
    public interface Response {
        void onResult(Result result);
        void onError(int errorCode, String errorMessage);
    }

    /** The Bundle a result travels in. */
    public interface Result {
        boolean containsKey(String key);
        String getString(String key);
        boolean getBoolean(String key, boolean def);
        int getInt(String key, int def);
        long getLong(String key, long def);
        void putString(String key, String value);
        void putBoolean(String key, boolean value);
        void putLong(String key, long value);
        void putAccounts(String key, List<Acct> accounts);
        void remove(String key);
        /** Session.checkKeyIntent(authUid, bundle) (AMS:5146-5192): true when KEY_INTENT is absent or allowed. */
        boolean checkKeyIntent(int authUid);
        /**
         * StartAccountSession (AMS:3800-3826): KEY_ACCOUNT_SESSION_BUNDLE, if present, gets accountType forced and
         * is replaced by its CryptoHelper encryption; false when encryption failed (GeneralSecurityException).
         */
        boolean sealSessionBundle(String accountType);
        Result newResult();
    }

    /** An authenticator call failed with RemoteException (AMS turns it into ERROR_CODE_REMOTE_EXCEPTION). */
    public static final class RemoteFailure extends Exception {
        public RemoteFailure(String message) {
            super(message);
        }
    }

    /** One IAccountAuthenticator call; authenticator and authResponse are the adapter's objects. */
    public interface Run {
        void run(Object authenticator, Object authResponse) throws RemoteFailure;
    }

    /** IAccountAuthenticator.hasFeatures for one account. */
    public interface FeatureRun {
        void run(Object authenticator, Object authResponse, Acct account) throws RemoteFailure;
    }

    // AccountManager constants
    public static final String KEY_ACCOUNT_NAME = "authAccount";
    public static final String KEY_ACCOUNT_TYPE = "accountType";
    public static final String KEY_ACCOUNT_ACCESS_ID = "accountAccessId";
    public static final String KEY_ACCOUNTS = "accounts";
    public static final String KEY_AUTHTOKEN = "authtoken";
    public static final String KEY_PASSWORD = "password";
    public static final String KEY_INTENT = "intent";
    public static final String KEY_BOOLEAN_RESULT = "booleanResult";
    public static final String KEY_ERROR_CODE = "errorCode";
    public static final String KEY_ERROR_MESSAGE = "errorMessage";
    public static final String KEY_LAST_AUTHENTICATED_TIME = "lastAuthenticatedTime";
    public static final String KEY_AUTH_TOKEN_LABEL = "authTokenLabelKey";
    public static final String KEY_CUSTOM_TOKEN_EXPIRY = "android.accounts.expiry";
    public static final String KEY_ACCOUNT_SESSION_BUNDLE = "accountSessionBundle";
    public static final int ERROR_CODE_REMOTE_EXCEPTION = 1;
    public static final int ERROR_CODE_CANCELED = 4;
    public static final int ERROR_CODE_INVALID_RESPONSE = 5;
    public static final int ERROR_CODE_BAD_ARGUMENTS = 7;
    public static final int ERROR_CODE_BAD_REQUEST = 8;
    public static final int VISIBILITY_UNDEFINED = 0;
    public static final int VISIBILITY_VISIBLE = 1;
    public static final int VISIBILITY_USER_MANAGED_VISIBLE = 2;
    public static final int VISIBILITY_NOT_VISIBLE = 3;
    public static final int VISIBILITY_USER_MANAGED_NOT_VISIBLE = 4;
    public static final String KEY_LEGACY_VISIBLE = "android:accounts:key_legacy_visible";
    public static final String KEY_LEGACY_NOT_VISIBLE = "android:accounts:key_legacy_not_visible";
    public static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
    public static final String COPY_ACCOUNTS = "android.permission.COPY_ACCOUNTS";
    public static final String GET_ACCOUNTS = "android.permission.GET_ACCOUNTS";
    public static final String GET_ACCOUNTS_PRIVILEGED = "android.permission.GET_ACCOUNTS_PRIVILEGED";
    public static final String READ_CONTACTS = "android.permission.READ_CONTACTS";
    public static final String WRITE_CONTACTS = "android.permission.WRITE_CONTACTS";
    public static final String MANAGE_USERS = "android.permission.MANAGE_USERS";
    public static final String CREATE_USERS = "android.permission.CREATE_USERS";
    static final int SYSTEM_UID = 1000;
    static final int O = 26;                                    // Build.VERSION_CODES.O
    static final int MAXIMUM_PASSWORD_LENGTH = 1000 * 1000;     // AMS:208
    static final int STORAGE_LIMIT_PER_USER = 30 * 1000 * 1000; // AMS:209
    static final int SIGNATURE_CHECK_MISMATCH = 0;
    static final int SIGNATURE_CHECK_MATCH = 1;
    static final int SIGNATURE_CHECK_UID_MATCH = 2;
    static final int STORE_VERSION = 2;          // int version, long generation, accounts
    static final int STORE_VERSION_1 = 1;        // int version, accounts (generation 0)
    /** storeGeneration() for a header that cannot be read. */
    public static final long STAMP_UNREADABLE = Long.MIN_VALUE;

    /** One account's rows (ADB accounts / extras / authtokens / visibility tables). */
    static final class Data {
        Acct account;
        String password;
        String previousName;
        long lastAuthenticatedTime;
        final Map<String, String> userData = new LinkedHashMap<>();
        final Map<String, String> authTokens = new LinkedHashMap<>();
        final Map<String, Integer> visibility = new LinkedHashMap<>();
    }

    /** TokenCache entry for customTokens authenticators (AMS readCachedTokenInternal / saveCachedToken). */
    static final class CachedToken {
        final String token;
        final long expiry;

        CachedToken(String token, long expiry) {
            this.token = token;
            this.expiry = expiry;
        }
    }

    /** Structured 6-tuple key for customTokens cache (no delimiter/substring collision). */
    static final class TokenKey {
        final int userId;
        final String accountType;
        final String accountName;
        final String ownerIdentity;
        final String callerIdentity;
        final String tokenType;

        TokenKey(int userId, String accountType, String accountName,
                String ownerIdentity, String callerIdentity, String tokenType) {
            this.userId = userId;
            this.accountType = accountType;
            this.accountName = accountName;
            this.ownerIdentity = ownerIdentity;
            this.callerIdentity = callerIdentity;
            this.tokenType = tokenType;
        }

        @Override
        public boolean equals(Object o) {
            if (this == o) return true;
            if (!(o instanceof TokenKey)) return false;
            TokenKey that = (TokenKey) o;
            return userId == that.userId
                    && Objects.equals(accountType, that.accountType)
                    && Objects.equals(accountName, that.accountName)
                    && Objects.equals(ownerIdentity, that.ownerIdentity)
                    && Objects.equals(callerIdentity, that.callerIdentity)
                    && Objects.equals(tokenType, that.tokenType);
        }

        @Override
        public int hashCode() {
            return Objects.hash(userId, accountType, accountName, ownerIdentity, callerIdentity, tokenType);
        }
    }

    private final Host host;
    private final Object lock = new Object();
    /** Insertion order is AMS's account cache order (per type, by insert). */
    private final LinkedHashMap<Acct, Data> store = new LinkedHashMap<>();
    private final Map<Acct, Integer> cacheSize = new HashMap<>();
    private final Map<String, Map<String, Integer>> receiversForType = new HashMap<>();
    private final Map<TokenKey, CachedToken> tokenCache = new HashMap<>();
    /** D2 OFF exact-main token cache keyed by NUL-delimited String to preserve full main parity. */
    private final Map<String, CachedToken> tokenCacheOff = new HashMap<>();
    private final Set<Session> sessions = Collections.synchronizedSet(new HashSet<Session>());
    private final Set<String> said = new HashSet<>();
    private boolean loaded;
    /** The generation this process last read or wrote; -1 for no store. */
    private long generation;
    /**
     * The store exists but could not be read: nothing is listed and nothing is written, so the file is kept.  It is
     * re-read (and this resets) only when the file's generation changes, i.e. when a process writes a valid store.
     */
    private boolean storeBroken;
    /** This process holds the cross-process store lock for the write in progress (beginWrite got a token). */
    private boolean writeLocked;
    /** The generation this process's own unverified write left in the file (persist), or NO_SELF_WRITE. */
    private long unverifiedGeneration = NO_SELF_WRITE;
    private static final long NO_SELF_WRITE = Long.MIN_VALUE;

    public AccountLogic(Host host) {
        this.host = host;
    }

    // ------------------------------------------------------------------
    // caller identity and types (AMS:5936-6060, 1797-1803)

    private int uid() {
        return host.callingUid();
    }

    private static boolean isSameApp(int a, int b) {
        return a % 100000 == b % 100000;
    }

    private boolean isSystemUid(int uid) {
        return isSameApp(uid, SYSTEM_UID);
    }

    /** AppOpsManager.checkPackage(uid, packageName) (AOM:10494-10507). */
    public void checkPackage(String opPackageName) {
        int uid = uid();
        if (opPackageName == null || host.packageUid(opPackageName) != uid) {
            throw new SecurityException("Package " + opPackageName + " does not belong to " + uid);
        }
    }

    boolean isCrossUser(int userId) {
        return userId != host.userId() && uid() != SYSTEM_UID && !host.callerHasPermission(INTERACT_ACROSS_USERS_FULL);
    }

    Authenticator authenticatorFor(String type) {
        if (type == null) return null;
        for (Authenticator a : host.authenticators()) {
            if (type.equals(a.type)) return a;
        }
        return null;
    }

    private boolean hasSignatureCapability(int authUid, int callerUid) {
        return authUid == callerUid || host.signatureMatch(authUid, callerUid);
    }

    /** getTypesForCaller (AMS:6035-6055): every registered type when otherwise permitted, else the managed ones. */
    private List<String> typesForCaller(int callingUid, boolean isOtherwisePermitted) {
        List<String> out = new ArrayList<>();
        for (Authenticator a : host.authenticators()) {
            if (isOtherwisePermitted || hasSignatureCapability(a.uid, callingUid)) out.add(a.type);
        }
        return out;
    }

    private List<String> typesVisibleToCaller(int callingUid) {
        return typesForCaller(callingUid, true);
    }

    private List<String> typesManagedByCaller(int callingUid) {
        return typesForCaller(callingUid, false);
    }

    private boolean isAccountManagedByCaller(String type, int callingUid) {
        return type != null && typesManagedByCaller(callingUid).contains(type);
    }

    private boolean isAccountManagedByPackage(String type, int callingUid, String callingPkg) {
        if (type == null || callingPkg == null) return false;
        Authenticator auth = authenticatorFor(type);
        if (auth == null) return false;
        return (auth.uid == callingUid && auth.packageName.equals(callingPkg))
                || (host.packageUid(callingPkg) == callingUid && host.packageSignatureMatch(auth.packageName, callingPkg));
    }

    private boolean isAccountVisibleToCaller(String type, int callingUid) {
        return type != null && typesVisibleToCaller(callingUid).contains(type);
    }

    /** checkPackageSignature (AMS:6004-6027). */
    private int checkPackageSignature(String type, int callingUid) {
        return checkPackageSignature(type, callingUid, null);
    }

    private int checkPackageSignature(String type, int callingUid, String callingPkg) {
        if (type == null) return SIGNATURE_CHECK_MISMATCH;
        final boolean d2Bridge = host.d2AccountBridgeEnabled();
        for (Authenticator a : host.authenticators()) {
            if (type.equals(a.type)) {
                if (d2Bridge && callingPkg != null) {
                    if (a.uid == callingUid && a.packageName.equals(callingPkg)) {
                        return SIGNATURE_CHECK_UID_MATCH;
                    }
                    if (host.packageUid(callingPkg) == callingUid
                            && host.packageSignatureMatch(a.packageName, callingPkg)) {
                        return SIGNATURE_CHECK_MATCH;
                    }
                    continue;
                }
                if (a.uid == callingUid) return SIGNATURE_CHECK_UID_MATCH;
                if (host.signatureMatch(a.uid, callingUid)) return SIGNATURE_CHECK_MATCH;
            }
        }
        return SIGNATURE_CHECK_MISMATCH;
    }

    private void storeOnly() {
        partialOnce("store", "accounts live in this app's own store (its private data): other apps, each in its own "
                + "process, neither see them nor share theirs");
    }

    // ------------------------------------------------------------------
    // store

    /** Load the store, or reload it when the file changed since this process last read or wrote it. */
    private void ensureLoaded() {
        long now = host.storeGeneration();
        if (loaded && now == generation) return;
        boolean reload = loaded;
        loaded = true;
        generation = now;
        Map<Acct, String> ids = new HashMap<>();   // keep this process's accessIds across a reload
        for (Acct a : store.keySet()) ids.put(a, a.accessId);
        store.clear();
        cacheSize.clear();
        storeBroken = false;
        boolean ownWrite = now == unverifiedGeneration;
        unverifiedGeneration = NO_SELF_WRITE;
        if (reload && !ownWrite) {
            partialOnce("multiprocess", "another process of this app changed the account store: reloaded; "
                    + "listeners and broadcasts are not delivered across processes");
        }
        byte[] b = host.load();
        if (b == null) return;   // no store yet: empty and writable
        try (DataInputStream in = new DataInputStream(new ByteArrayInputStream(b))) {
            int version = in.readInt();
            if (version == STORE_VERSION) {
                generation = in.readLong();   // the content's own generation (the header may have moved on)
            } else if (version == STORE_VERSION_1) {
                generation = 0;
            } else {
                throw new IOException("store version " + version);
            }
            int n = in.readInt();
            for (int i = 0; i < n; i++) {
                Data d = new Data();
                String name = readStr(in), type = readStr(in);
                Acct key = new Acct(name, type, null);
                d.account = new Acct(name, type, ids.containsKey(key) ? ids.get(key) : host.newAccessId());
                d.password = readStr(in);
                d.previousName = readStr(in);
                d.lastAuthenticatedTime = in.readLong();
                readMap(in, d.userData);
                readMap(in, d.authTokens);
                int v = in.readInt();
                for (int j = 0; j < v; j++) d.visibility.put(readStr(in), in.readInt());
                store.put(d.account, d);
                recomputeCacheSize(d);
            }
        } catch (IOException | RuntimeException e) {
            store.clear();
            cacheSize.clear();
            storeBroken = true;
            host.logPartial("[PARTIAL] account S1 - the account store could not be read (" + e + "): no account is "
                    + "listed and no write is made, so the file is kept as it is (only a missing file is an empty store)");
        }
    }

    /**
     * A write: the cross-process store lock, then the store as it is now.  Without the lock (null token) the write
     * fails closed: persist() refuses, the writer rolls back -- two unlocked processes could both store generation
     * G+1 and one write would be lost.
     */
    private Object beginWrite() {
        Object token = host.lockStore();
        try {
            ensureLoaded();
        } catch (RuntimeException | Error e) {
            host.unlockStore(token);   // never leave the other processes blocked
            throw e;
        }
        writeLocked = token != null;
        return token;
    }

    private void endWrite(Object token) {
        writeLocked = false;
        host.unlockStore(token);
    }

    private boolean persist() {
        if (storeBroken) return false;
        if (!writeLocked) {
            partialOnce("lock", "the account store lock is unavailable (another process holds it longer than the "
                    + "wait, or it cannot be taken): the write is refused (fail closed) and rolled back");
            return false;
        }
        try {
            long next = Math.max(generation, -1) + 1;
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            DataOutputStream out = new DataOutputStream(bos);
            out.writeInt(STORE_VERSION);
            out.writeLong(next);
            out.writeInt(store.size());
            for (Data d : store.values()) {
                writeStr(out, d.account.name);
                writeStr(out, d.account.type);
                writeStr(out, d.password);
                writeStr(out, d.previousName);
                out.writeLong(d.lastAuthenticatedTime);
                writeMap(out, d.userData);
                writeMap(out, d.authTokens);
                out.writeInt(d.visibility.size());
                for (Map.Entry<String, Integer> e : d.visibility.entrySet()) {
                    writeStr(out, e.getKey());
                    out.writeInt(e.getValue());
                }
            }
            out.flush();
            if (!host.save(bos.toByteArray())) {
                // The caller rolls its change back and the generation stays: if the file is unchanged, memory
                // matches it again; if it did change (renamed but not verified), its header carries `next`, which
                // differs, so the next access reloads what is on disk.
                noteUnverifiedWrite(next);
                return false;
            }
            generation = next;
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    /**
     * After a failed save, still under the lock (no other process can write): a header that now carries `next` is
     * this process's own rename whose read-back did not verify.  The call has reported failure, yet the next access
     * reloads the file and the change is in effect -- said as such, not as another process's write.
     */
    private void noteUnverifiedWrite(long next) {
        long now;
        try {
            now = host.storeGeneration();
        } catch (RuntimeException e) {
            return;
        }
        if (now != next) return;
        unverifiedGeneration = next;
        partialOnce("unverified", "an account-store write was renamed into place but its read-back did not verify: "
                + "the call reported failure (no broadcast), yet the file holds the change and the next access "
                + "reloads it");
    }

    private static void writeStr(DataOutputStream out, String s) throws IOException {
        if (s == null) {
            out.writeInt(-1);
            return;
        }
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        out.writeInt(b.length);
        out.write(b);
    }

    private static String readStr(DataInputStream in) throws IOException {
        int n = in.readInt();
        if (n < 0) return null;
        byte[] b = new byte[n];
        in.readFully(b);
        return new String(b, StandardCharsets.UTF_8);
    }

    private static void writeMap(DataOutputStream out, Map<String, String> m) throws IOException {
        out.writeInt(m.size());
        for (Map.Entry<String, String> e : m.entrySet()) {
            writeStr(out, e.getKey());
            writeStr(out, e.getValue());
        }
    }

    private static void readMap(DataInputStream in, Map<String, String> m) throws IOException {
        int n = in.readInt();
        for (int i = 0; i < n; i++) m.put(readStr(in), readStr(in));
    }

    private Data find(Acct a) {
        return a == null ? null : store.get(a);
    }

    private List<Acct> accountsOfType(String type) {
        List<Acct> out = new ArrayList<>();
        for (Acct a : store.keySet()) {
            if (a.type.equals(type)) out.add(a);
        }
        return out;
    }

    private static int entrySize(String key, String value) {   // computeEntrySize (AMS:1169-1173)
        return (key != null ? key.length() : 1) + (value != null ? value.length() : 1) + 20;
    }

    private void recomputeCacheSize(Data d) {                    // AMS:1211-1226
        int used = 0;
        for (Map.Entry<String, String> e : d.userData.entrySet()) used += entrySize(e.getKey(), e.getValue());
        for (Map.Entry<String, String> e : d.authTokens.entrySet()) used += entrySize(e.getKey(), e.getValue());
        cacheSize.put(d.account, used);
    }

    /** shouldBlockDatabaseWrite (AMS:1179-1208). */
    private boolean shouldBlockWrite(Data d, String key, String value) {
        int used = cacheSize.containsKey(d.account) ? cacheSize.get(d.account) : 0;
        used += entrySize(key, value);
        cacheSize.put(d.account, used);
        if (used < STORAGE_LIMIT_PER_USER / 100) return false;
        long n = store.size();
        n = n != 0 ? n : 1;
        if (used < STORAGE_LIMIT_PER_USER / n) return false;
        recomputeCacheSize(d);
        used = cacheSize.get(d.account) + entrySize(key, value);
        cacheSize.put(d.account, used);
        return used >= STORAGE_LIMIT_PER_USER / n;
    }

    // ------------------------------------------------------------------
    // visibility (AMS:632-940)

    private static boolean isVisible(int v) {
        return v == VISIBILITY_VISIBLE || v == VISIBILITY_USER_MANAGED_VISIBLE;
    }

    private static boolean isSpecialPackageKey(String pkg) {
        return KEY_LEGACY_VISIBLE.equals(pkg) || KEY_LEGACY_NOT_VISIBLE.equals(pkg);
    }

    private int visibilityFromCache(Acct a, String pkg) {
        Data d = find(a);
        Integer v = d == null ? null : d.visibility.get(pkg);
        return v != null ? v : VISIBILITY_UNDEFINED;
    }

    /** resolveAccountVisibility (AMS:704-768). */
    int resolveAccountVisibility(Acct a, String pkg) {
        Objects.requireNonNull(pkg, "packageName cannot be null");
        int uid = host.packageUid(pkg);
        if (uid < 0) return VISIBILITY_NOT_VISIBLE;
        if (isSystemUid(uid)) return VISIBILITY_VISIBLE;
        int sig = checkPackageSignature(a.type, uid, pkg);
        if (sig == SIGNATURE_CHECK_UID_MATCH) return VISIBILITY_VISIBLE;   // AMS:728-731
        int v = visibilityFromCache(a, pkg);
        if (v != VISIBILITY_UNDEFINED) return v;
        boolean privileged = host.packageHasPermission(pkg, GET_ACCOUNTS_PRIVILEGED);
        int target = host.packageTargetSdk(pkg);
        boolean preO = target < 0 || target < O;
        Authenticator auth = authenticatorFor(a.type);
        boolean managesContacts = auth != null && host.packageHasPermission(auth.packageName, WRITE_CONTACTS);
        if (sig != SIGNATURE_CHECK_MISMATCH
                || (preO && host.packageHasPermission(pkg, GET_ACCOUNTS, GET_ACCOUNTS_PRIVILEGED))
                || (host.packageHasPermission(pkg, READ_CONTACTS) && managesContacts)
                || privileged) {
            v = visibilityFromCache(a, KEY_LEGACY_VISIBLE);
            return v == VISIBILITY_UNDEFINED ? VISIBILITY_USER_MANAGED_VISIBLE : v;
        }
        v = visibilityFromCache(a, KEY_LEGACY_NOT_VISIBLE);
        return v == VISIBILITY_UNDEFINED ? VISIBILITY_USER_MANAGED_NOT_VISIBLE : v;
    }

    /** filterAccounts (AMS:6371-6394); filterSharedAccounts returns them all (no restricted user). */
    private List<Acct> filterAccounts(List<Acct> in, String pkg, boolean includeManagedNotVisible) {
        List<Acct> out = new ArrayList<>();
        for (Acct a : in) {
            int v = resolveAccountVisibility(a, pkg);
            if (isVisible(v) || (includeManagedNotVisible && v == VISIBILITY_USER_MANAGED_NOT_VISIBLE)) out.add(a);
        }
        return out;
    }

    private List<Acct> accountsFromCache(String type, String pkg, boolean includeManagedNotVisible) {
        return filterAccounts(accountsOfType(type), pkg, includeManagedNotVisible);
    }

    // ------------------------------------------------------------------
    // notifications (AMS:1012-1134)

    private Map<String, Integer> requestingPackages(Acct a) {
        Set<String> pkgs = new HashSet<>();
        for (String t : new String[] {a.type, null}) {
            Map<String, Integer> r = receiversForType.get(t);
            if (r != null) pkgs.addAll(r.keySet());
        }
        Map<String, Integer> out = new HashMap<>();
        for (String p : pkgs) out.put(p, resolveAccountVisibility(a, p));
        return out;
    }

    private List<String> accountRemovedReceivers(Acct a) {
        List<String> out = new ArrayList<>();
        for (String p : host.accountRemovedReceivers(null)) {
            if (isVisible(resolveAccountVisibility(a, p))) out.add(p);
        }
        return out;
    }

    /** sendNotificationAccountUpdated (AMS:1012-1022): the packages to notify, sent once the store lock is released. */
    private List<String> accountUpdatedPackages(Acct a) {
        List<String> out = new ArrayList<>();
        for (Map.Entry<String, Integer> e : requestingPackages(a).entrySet()) {
            if (e.getValue() != VISIBILITY_NOT_VISIBLE && e.getValue() != VISIBILITY_USER_MANAGED_NOT_VISIBLE) {
                out.add(e.getKey());
            }
        }
        return out;
    }

    private void notifyPackages(List<String> pkgs) {
        for (String p : pkgs) host.notifyPackage(p);
    }

    // ------------------------------------------------------------------
    // reads

    /** #1 getPassword (AMS:1638-1679). */
    public String getPassword(Acct account) {
        if (account == null) throw new IllegalArgumentException("account is null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot get secrets for accounts of type: %s", uid(), account.type));
        }
        synchronized (lock) {
            ensureLoaded();
            Data d = find(account);
            return d == null ? null : d.password;
        }
    }

    /** #2 getUserData (AMS:1718-1750). */
    public String getUserData(Acct account, String key) {
        Objects.requireNonNull(account, "account cannot be null");
        Objects.requireNonNull(key, "key cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot get user data for accounts of type: %s", uid(), account.type));
        }
        synchronized (lock) {
            ensureLoaded();
            Data d = find(account);
            return d == null ? null : d.userData.get(key);
        }
    }

    /** #3 getAuthenticatorTypes (AMS:1752-1795): the caller's own authenticators, never null. */
    public List<Authenticator> getAuthenticatorTypes(int userId) {
        if (isCrossUser(userId)) {
            throw new SecurityException(String.format("User %s tying to get authenticator types for %s", host.userId(), userId));
        }
        List<Authenticator> out = new ArrayList<>();
        for (Authenticator a : host.authenticators()) {
            if (host.packageUid(a.packageName) >= 0) out.add(a);
        }
        return out;
    }

    /** #4 getAccountsForPackage (AMS:4827-4838): system only. */
    public List<Acct> getAccountsForPackage(String packageName, int uidArg, String opPackageName) {
        if (!isSystemUid(uid())) {
            throw new SecurityException("getAccountsForPackage() called from unauthorized uid " + uid() + " with uid=" + uidArg);
        }
        return accountsAsUserForPackage(null, host.userId(), packageName, uidArg, opPackageName, true, false);
    }

    /** #5 getAccountsByTypeForPackage (AMS:4840-4864). */
    public List<Acct> getAccountsByTypeForPackage(String type, String packageName, String opPackageName) {
        checkPackage(opPackageName);
        int packageUid = host.packageUid(packageName);
        if (packageUid < 0) return Collections.emptyList();
        boolean managed = host.d2AccountBridgeEnabled()
                ? isAccountManagedByPackage(type, uid(), opPackageName)
                : isAccountManagedByCaller(type, uid());
        if (!isSystemUid(uid()) && type != null && !managed) return Collections.emptyList();
        if (!isSystemUid(uid()) && type == null) {
            return accountsAsUserForPackage(null, host.userId(), packageName, packageUid, opPackageName, false, false);
        }
        return accountsAsUserForPackage(type, host.userId(), packageName, packageUid, opPackageName, true, managed);
    }

    /** #6 getAccountsAsUser (AMS:4645-4657). */
    public List<Acct> getAccountsAsUser(String type, int userId, String opPackageName) {
        checkPackage(opPackageName);
        return accountsAsUserForPackage(type, userId, opPackageName, -1, opPackageName, false, false);
    }

    /** getAccountsAsUserForPackage (AMS:4669-4732). */
    private List<Acct> accountsAsUserForPackage(String type, int userId, String callingPackage, int packageUid,
            String opPackageName, boolean includeUserManagedNotVisible, boolean callerAlreadyVerifiedManaged) {
        int callingUid = uid();
        if (userId != host.userId() && callingUid != SYSTEM_UID && !host.callerHasPermission(INTERACT_ACROSS_USERS_FULL)) {
            throw new SecurityException("User " + host.userId() + " trying to get account for " + userId);
        }
        boolean callerManagesType = callerAlreadyVerifiedManaged || (type != null && (host.d2AccountBridgeEnabled()
                ? isAccountManagedByPackage(type, callingUid, opPackageName)
                : typesManagedByCaller(callingUid).contains(type)));
        if (packageUid != -1 && (isSystemUid(callingUid) || callerManagesType)) {
            callingUid = packageUid;
            opPackageName = callingPackage;
        }
        List<String> visible = typesVisibleToCaller(callingUid);
        if (visible.isEmpty() || (type != null && !visible.contains(type))) return Collections.emptyList();
        if (type != null) visible = Collections.singletonList(type);
        storeOnly();
        synchronized (lock) {
            ensureLoaded();
            List<Acct> out = new ArrayList<>();
            for (String t : visible) out.addAll(accountsFromCache(t, opPackageName, includeUserManagedNotVisible));
            return out;
        }
    }

    // ------------------------------------------------------------------
    // writes

    /** #10 / #38 addAccountExplicitly[WithVisibility] (AMS:497-527, 1972-2076). */
    public boolean addAccountExplicitly(Acct account, String password, Map<String, String> extras,
            Map<String, Integer> packageToVisibility, String opPackageName) {
        Objects.requireNonNull(account, "account cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid=%s, package=%s cannot explicitly add accounts of type: %s",
                    uid(), opPackageName, account.type));
        }
        if (account.name != null && account.name.length() > 200) return false;
        if (account.type != null && account.type.length() > 200) return false;
        if (password != null && password.length() > MAXIMUM_PASSWORD_LENGTH) return false;
        List<String> notify;
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                if (store.containsKey(account)) return false;
                if (store.size() > 100) return false;
                Data d = new Data();
                d.account = new Acct(account.name, account.type,
                        account.accessId != null ? account.accessId : host.newAccessId());
                d.password = password;
                d.lastAuthenticatedTime = host.currentTimeMillis();   // ADB insertDeAccount
                if (extras != null) {
                    for (Map.Entry<String, String> e : extras.entrySet()) {
                        if (e.getValue() != null) d.userData.put(e.getKey(), e.getValue());
                    }
                }
                store.put(d.account, d);
                if (packageToVisibility != null) {
                    for (Map.Entry<String, Integer> e : packageToVisibility.entrySet()) {
                        if (isSpecialPackageKey(e.getKey()) || host.packageUid(e.getKey()) >= 0) {
                            d.visibility.put(e.getKey(), e.getValue());
                        }
                    }
                }
                if (!persist()) {
                    store.remove(d.account);
                    return false;
                }
                recomputeCacheSize(d);
                host.invalidateAccountsCache();
                host.invalidateUserDataCache();
                notify = accountUpdatedPackages(d.account);
            } finally {
                endWrite(fl);
            }
        }
        notifyPackages(notify);
        host.sendAccountsChanged();
        broadcastsOwnOnly();
        return true;
    }

    /** #12 removeAccountExplicitly (AMS:2510-2551). */
    public boolean removeAccountExplicitly(Acct account) {
        if (account == null) return false;
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot explicitly remove accounts of type: %s", uid(), account.type));
        }
        return removeAccountInternal(account);
    }

    /** removeAccountInternal (AMS:2605-2698). */
    boolean removeAccountInternal(Acct account) {
        Map<String, Integer> packagesToVisibility;
        List<String> removedReceivers;
        List<String> notify = new ArrayList<>();
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                packagesToVisibility = requestingPackages(account);
                removedReceivers = accountRemovedReceivers(account);
                Data d = store.remove(account);
                if (d == null) {
                    host.invalidateUserDataCache();
                    return false;
                }
                if (!persist()) {
                    store.put(d.account, d);
                    return false;
                }
                cacheSize.remove(account);
                removeCachedTokens(account.type, null);
                host.invalidateAccountsCache();
                for (Map.Entry<String, Integer> e : packagesToVisibility.entrySet()) {
                    if (isVisible(e.getValue())) notify.add(e.getKey());
                }
            } finally {
                endWrite(fl);
            }
        }
        notifyPackages(notify);
        host.sendAccountsChanged();
        for (String p : removedReceivers) host.sendAccountRemoved(p, account.name, account.type);
        host.invalidateUserDataCache();
        broadcastsOwnOnly();
        return true;
    }

    /**
     * #13 copyAccountToUser (AMS:1812-1830): isCrossUser(uid, USER_ALL) holds for an app, so it needs COPY_ACCOUNTS
     * (signature|role).  A caller holding it would go on to copy between users; this device has one user.
     */
    public void copyAccountToUser() {
        if (isCrossUser(-1 /* USER_ALL */) && !host.callerHasPermission(COPY_ACCOUNTS)) {
            throw new SecurityException("Calling copyAccountToUser requires " + INTERACT_ACROSS_USERS_FULL + " or " + COPY_ACCOUNTS);
        }
        partialOnce("copy", "copyAccountToUser by a COPY_ACCOUNTS holder: there is no other user to copy to here "
                + "- UnsupportedOperationException");
        throw new UnsupportedOperationException("account: copyAccountToUser is not available here (one user)");
    }

    /** #14 invalidateAuthToken (AMS:2700-2736; ADB:329-354): no permission or type check. */
    public void invalidateAuthToken(String accountType, String authToken) {
        Objects.requireNonNull(accountType, "accountType cannot be null");
        Objects.requireNonNull(authToken, "authToken cannot be null");
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                Map<Data, Map<String, String>> removed = new HashMap<>();
                for (Data d : store.values()) {
                    if (!d.account.type.equals(accountType)) continue;
                    for (java.util.Iterator<Map.Entry<String, String>> it = d.authTokens.entrySet().iterator(); it.hasNext(); ) {
                        Map.Entry<String, String> e = it.next();
                        if (authToken.equals(e.getValue())) {
                            if (!removed.containsKey(d)) removed.put(d, new LinkedHashMap<String, String>());
                            removed.get(d).put(e.getKey(), e.getValue());
                            it.remove();
                        }
                    }
                }
                if (!removed.isEmpty() && !persist()) {
                    for (Map.Entry<Data, Map<String, String>> e : removed.entrySet()) e.getKey().authTokens.putAll(e.getValue());
                }
                if (host.d2AccountBridgeEnabled()) {
                    String ownPkg = host.ownPackageName();
                    if (ownPkg != null) {
                        invalidateAuthTokenForCaller(accountType, authToken, ownPkg);
                    }
                } else {
                    removeCachedTokens(accountType, authToken);
                }
            } finally {
                endWrite(fl);
            }
        }
    }

    /** #15 peekAuthToken (AMS:2793-2824). */
    public String peekAuthToken(Acct account, String authTokenType) {
        Objects.requireNonNull(account, "account cannot be null");
        Objects.requireNonNull(authTokenType, "authTokenType cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format(
                    "uid %s cannot peek the authtokens associated with accounts of type: %s", uid(), account.type));
        }
        synchronized (lock) {
            ensureLoaded();
            Data d = find(account);
            return d == null ? null : d.authTokens.get(authTokenType);
        }
    }

    /** #16 setAuthToken (AMS:2826-2852). */
    public void setAuthToken(Acct account, String authTokenType, String authToken) {
        Objects.requireNonNull(account, "account cannot be null");
        Objects.requireNonNull(authTokenType, "authTokenType cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format(
                    "uid %s cannot set auth tokens associated with accounts of type: %s", uid(), account.type));
        }
        saveAuthToken(account, authTokenType, authToken);
    }

    /** saveAuthTokenToDatabase (AMS:2757-2791). */
    boolean saveAuthToken(Acct account, String type, String authToken) {
        if (account == null || type == null) return false;
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                Data d = find(account);
                if (d == null) {
                    return false;
                }
                if (authToken != null && shouldBlockWrite(d, type, authToken)) return false;   // fail silently
                String old = d.authTokens.get(type);
                if (authToken == null) d.authTokens.remove(type);
                else d.authTokens.put(type, authToken);
                if (!persist()) {
                    if (old == null) d.authTokens.remove(type);
                    else d.authTokens.put(type, old);
                    return false;
                }
                return true;
            } finally {
                endWrite(fl);
            }
        }
    }

    /** #17 setPassword / #18 clearPassword (AMS:2854-2954). */
    public void setPassword(Acct account, String password, boolean clear) {
        Objects.requireNonNull(account, "account cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format(clear
                    ? "uid %s cannot clear passwords for accounts of type: %s"
                    : "uid %s cannot set secrets for accounts of type: %s", uid(), account.type));
        }
        if (clear) password = null;
        if (password != null && password.length() > MAXIMUM_PASSWORD_LENGTH) return;
        List<String> notify;
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                Data d = find(account);
                if (d == null) return;
                String oldPassword = d.password;
                Map<String, String> oldTokens = new LinkedHashMap<>(d.authTokens);
                d.password = password;
                d.authTokens.clear();                     // deleteAuthTokensByAccountId
                if (!persist()) {
                    d.password = oldPassword;             // the write failed: nothing changed
                    d.authTokens.putAll(oldTokens);
                    return;
                }
                recomputeCacheSize(d);
                removeCachedTokens(account.type, null);   // accountTokenCaches.remove(account)
                notify = accountUpdatedPackages(account);
            } finally {
                endWrite(fl);
            }
        }
        notifyPackages(notify);
        host.sendAccountsChanged();
        broadcastsOwnOnly();
    }

    /** #19 setUserData (AMS:2956-3035): key before account. */
    public void setUserData(Acct account, String key, String value) {
        if (key == null) throw new IllegalArgumentException("key is null");
        if (account == null) throw new IllegalArgumentException("account is null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot set user data for accounts of type: %s", uid(), account.type));
        }
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                Data d = find(account);
                if (d == null) return;
                if (value != null && shouldBlockWrite(d, key, value)) return;   // fail silently
                String old = d.userData.get(key);
                if (value == null) d.userData.remove(key);
                else d.userData.put(key, value);
                if (!persist()) {
                    if (old == null) d.userData.remove(key);
                    else d.userData.put(key, old);
                    return;
                }
                host.invalidateUserDataCache();
            } finally {
                endWrite(fl);
            }
        }
    }

    /** #20 updateAppPermission (AMS:6231-6245): system only, null message. */
    public void updateAppPermission() {
        throw new SecurityException();
    }

    /** #27 accountAuthenticated (AMS:1878-1919; ADB:794-803). */
    public boolean accountAuthenticated(Acct account) {
        Objects.requireNonNull(account, "account cannot be null");
        if (!isAccountManagedByCaller(account.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot notify authentication for accounts of type: %s", uid(), account.type));
        }
        return updateLastAuthenticatedTime(account);
    }

    private boolean updateLastAuthenticatedTime(Acct account) {
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                Data d = find(account);
                if (d == null) return false;
                long old = d.lastAuthenticatedTime;
                d.lastAuthenticatedTime = host.currentTimeMillis();
                if (!persist()) {
                    d.lastAuthenticatedTime = old;
                    return false;
                }
                return true;
            } finally {
                endWrite(fl);
            }
        }
    }

    /** #28 getAuthTokenLabel (AMS:3056-3070). */
    public void getAuthTokenLabel(String accountType, String authTokenType) {
        if (accountType == null) throw new IllegalArgumentException("accountType cannot be null");
        if (authTokenType == null) throw new IllegalArgumentException("authTokenType cannot be null");
        if (!isSystemUid(uid())) throw new SecurityException("can only call from system");
    }

    /** #29 addSharedAccountsFromParentUser (AMS:4757-4765, 6076-6084). */
    public void addSharedAccountsFromParentUser() {
        if (!host.callerHasPermission(MANAGE_USERS) && !host.callerHasPermission(CREATE_USERS)) {
            throw new SecurityException("You need MANAGE_USERS or CREATE_USERS permission to: addSharedAccountsFromParentUser");
        }
    }

    /**
     * #30 renameAccount (AMS:2247-2404): the result carries the renamed account, or the original one when the
     * rename did not happen (new name taken, account missing).  newName null is the Account constructor's IAE.
     */
    public Acct renameAccount(Acct accountToRename, String newName) {
        if (accountToRename == null) throw new IllegalArgumentException("account is null");
        if (newName != null && newName.length() > 200) throw new IllegalArgumentException("account name longer than 200");
        if (!isAccountManagedByCaller(accountToRename.type, uid())) {
            throw new SecurityException(String.format("uid %s cannot rename accounts of type: %s", uid(), accountToRename.type));
        }
        if (newName == null || newName.isEmpty()) {
            throw new IllegalArgumentException("the name must not be empty: " + newName);   // Account(String, String)
        }
        List<String> removedReceivers;
        List<String> notify;
        Acct renamed;
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                removedReceivers = accountRemovedReceivers(accountToRename);
                Data d = find(accountToRename);
                Acct probe = new Acct(newName, accountToRename.type, null);
                if (d == null || store.containsKey(probe)) return accountToRename;
                LinkedHashMap<Acct, Data> copy = new LinkedHashMap<>(store);
                store.remove(accountToRename);
                renamed = new Acct(newName, accountToRename.type, host.newAccessId());
                String oldPrevious = d.previousName;
                Acct oldAccount = d.account;
                d.account = renamed;
                d.previousName = accountToRename.name;
                store.put(renamed, d);
                if (!persist()) {
                    d.account = oldAccount;
                    d.previousName = oldPrevious;
                    store.clear();
                    store.putAll(copy);
                    return accountToRename;
                }
                cacheSize.remove(accountToRename);
                recomputeCacheSize(d);
                notify = accountUpdatedPackages(renamed);
            } finally {
                endWrite(fl);
            }
        }
        notifyPackages(notify);
        host.sendAccountsChanged();
        for (String p : removedReceivers) host.sendAccountRemoved(p, accountToRename.name, accountToRename.type);
        host.invalidateAccountsCache();
        host.invalidateUserDataCache();
        broadcastsOwnOnly();
        return renamed;
    }

    /** #31 getPreviousName (AMS:1681-1716): no permission or type check. */
    public String getPreviousName(Acct account) {
        Objects.requireNonNull(account, "account cannot be null");
        synchronized (lock) {
            ensureLoaded();
            Data d = find(account);
            return d == null ? null : d.previousName;
        }
    }

    /** #35 someUserHasAccount (AMS:4422-4439). */
    public void someUserHasAccount() {
        if (!isSystemUid(uid())) throw new SecurityException("Only system can check for accounts across users");
    }

    /** #37 getPackagesAndVisibilityForAccount (AMS:585-630). */
    public Map<String, Integer> getPackagesAndVisibilityForAccount(Acct account) {
        Objects.requireNonNull(account, "account cannot be null");
        if (!isAccountManagedByCaller(account.type, uid()) && !isSystemUid(uid())) {
            throw new SecurityException(String.format("uid %s cannot get secrets for account %s", uid(), account));
        }
        synchronized (lock) {
            ensureLoaded();
            Data d = find(account);
            return d == null ? new HashMap<String, Integer>() : new HashMap<>(d.visibility);
        }
    }

    /** #39 setAccountVisibility (AMS:800-940). */
    public boolean setAccountVisibility(Acct account, String packageName, int newVisibility) {
        Objects.requireNonNull(account, "account cannot be null");
        Objects.requireNonNull(packageName, "packageName cannot be null");
        if (!isAccountManagedByCaller(account.type, uid()) && !isSystemUid(uid())) {
            throw new SecurityException(String.format("uid %s cannot get secrets for accounts of type: %s", uid(), account.type));
        }
        Map<String, Integer> packagesToVisibility;
        List<String> removedReceivers;
        List<String> flipped = new ArrayList<>();
        boolean notify = true;
        synchronized (lock) {
            Object fl = beginWrite();
            try {
                if (isSpecialPackageKey(packageName)) {
                    packagesToVisibility = requestingPackages(account);
                    removedReceivers = accountRemovedReceivers(account);
                } else {
                    if (host.packageUid(packageName) < 0) return false;   // not installed or not visible
                    packagesToVisibility = new HashMap<>();
                    packagesToVisibility.put(packageName, resolveAccountVisibility(account, packageName));
                    removedReceivers = new ArrayList<>();
                    if (isVisible(resolveAccountVisibility(account, packageName))
                            && !host.accountRemovedReceivers(packageName).isEmpty()) {
                        removedReceivers.add(packageName);
                    }
                }
                Data d = find(account);
                if (d == null) return false;
                Integer old = d.visibility.get(packageName);
                if (old != null && old == newVisibility) notify = false;
                d.visibility.put(packageName, newVisibility);
                if (!persist()) {
                    if (old == null) d.visibility.remove(packageName);
                    else d.visibility.put(packageName, old);
                    return false;
                }
                host.invalidateAccountsCache();
                if (notify) {
                    for (Map.Entry<String, Integer> e : packagesToVisibility.entrySet()) {
                        // AMS resolves the new visibility for packageName, not for each entry (AMS:883-889)
                        if (isVisible(e.getValue()) != isVisible(resolveAccountVisibility(account, packageName))) {
                            flipped.add(e.getKey());
                        }
                    }
                }
            } finally {
                endWrite(fl);
            }
        }
        if (notify) {
            notifyPackages(flipped);
            for (String p : removedReceivers) {
                if (!isVisible(resolveAccountVisibility(account, p))) host.sendAccountRemoved(p, account.name, account.type);
            }
            host.sendAccountsChanged();
            broadcastsOwnOnly();
        }
        return true;
    }

    /** #40 getAccountVisibility (AMS:632-702). */
    public int getAccountVisibility(Acct account, String packageName) {
        Objects.requireNonNull(account, "account cannot be null");
        Objects.requireNonNull(packageName, "packageName cannot be null");
        if (!isAccountManagedByCaller(account.type, uid()) && !isSystemUid(uid())) {
            throw new SecurityException(String.format("uid %s cannot get secrets for accounts of type: %s", uid(), account.type));
        }
        synchronized (lock) {
            ensureLoaded();
            if (KEY_LEGACY_VISIBLE.equals(packageName)) {
                int v = visibilityFromCache(account, packageName);
                return v != VISIBILITY_UNDEFINED ? v : VISIBILITY_USER_MANAGED_VISIBLE;
            }
            if (KEY_LEGACY_NOT_VISIBLE.equals(packageName)) {
                int v = visibilityFromCache(account, packageName);
                return v != VISIBILITY_UNDEFINED ? v : VISIBILITY_USER_MANAGED_NOT_VISIBLE;
            }
            if (host.packageUid(packageName) < 0) return VISIBILITY_NOT_VISIBLE;
            return resolveAccountVisibility(account, packageName);
        }
    }

    /** #41 getAccountsAndVisibilityForPackage (AMS:529-583). */
    public Map<Acct, Integer> getAccountsAndVisibilityForPackage(String packageName, String accountType) {
        boolean system = isSystemUid(uid());
        List<String> managed = typesForCaller(uid(), system);
        if ((accountType != null && !managed.contains(accountType)) || (accountType == null && !system)) {
            throw new SecurityException("getAccountsAndVisibilityForPackage() called from unauthorized uid " + uid()
                    + " with packageName=" + packageName);
        }
        if (accountType != null) managed = Collections.singletonList(accountType);
        Map<Acct, Integer> out = new LinkedHashMap<>();
        if (host.packageUid(packageName) < 0) return out;
        synchronized (lock) {
            ensureLoaded();
            for (String t : managed) {
                for (Acct a : accountsOfType(t)) out.put(a, resolveAccountVisibility(a, packageName));
            }
        }
        return out;
    }

    /** #42 registerAccountListener (AMS:942-974). */
    public void registerAccountListener(String[] accountTypes, String opPackageName) {
        checkPackage(opPackageName);
        synchronized (receiversForType) {
            for (String t : accountTypes == null ? new String[] {null} : accountTypes) {
                Map<String, Integer> r = receiversForType.get(t);
                if (r == null) {
                    r = new HashMap<>();
                    receiversForType.put(t, r);
                }
                Integer c = r.get(opPackageName);
                r.put(opPackageName, c != null ? c + 1 : 1);
            }
        }
    }

    /** #43 unregisterAccountListener (AMS:976-1010): earlier types stay decremented on a later failure. */
    public void unregisterAccountListener(String[] accountTypes, String opPackageName) {
        checkPackage(opPackageName);
        synchronized (receiversForType) {
            for (String t : accountTypes == null ? new String[] {null} : accountTypes) {
                Map<String, Integer> r = receiversForType.get(t);
                if (r == null || r.get(opPackageName) == null) {
                    throw new IllegalArgumentException("attempt to unregister wrong receiver");
                }
                int c = r.get(opPackageName);
                if (c == 1) r.remove(opPackageName);
                else r.put(opPackageName, c - 1);
            }
        }
    }

    /** #44 hasAccountAccess / #45 createRequestAccountAccessIntentSenderAsUser (AMS:4279-4388). */
    public void systemOnly() {
        if (!isSystemUid(uid())) throw new SecurityException("Can be called only by system UID");
    }

    /** #46 onAccountAccessed (AMS:5030-5053): the caller's own accounts are always accessible here, so a no-op. */
    public void onAccountAccessed(String token) {
    }

    private void broadcastsOwnOnly() {
        partialOnce("broadcasts", "VISIBLE_ACCOUNTS_CHANGED / LOGIN_ACCOUNTS_CHANGED / ACCOUNT_REMOVED reach this "
                + "process's registered receivers only; manifest receivers and other apps are not reached");
    }

    // ------------------------------------------------------------------
    // custom tokens (AMS TokenCache; structured 6-tuple keyed by userId, type, name, ownerId, callerId, tokenType)

    private static String legacyTokenKey(Acct a, String tokenType, String pkg) {
        return a.type + "\u0000" + a.name + "\u0000" + tokenType + "\u0000" + pkg;
    }

    private TokenKey buildTokenKey(Acct a, String tokenType, String ownerId, String callerId) {
        if (ownerId == null || callerId == null) return null;
        return new TokenKey(host.userId(), a.type, a.name, ownerId, callerId, tokenType);
    }

    private void removeCachedTokens(String accountType, String token) {
        int currentUser = host.userId();
        synchronized (tokenCache) {
            for (java.util.Iterator<Map.Entry<TokenKey, CachedToken>> it = tokenCache.entrySet().iterator(); it.hasNext(); ) {
                Map.Entry<TokenKey, CachedToken> e = it.next();
                TokenKey k = e.getKey();
                if (k.userId == currentUser && Objects.equals(accountType, k.accountType)
                        && (token == null || token.equals(e.getValue().token))) {
                    it.remove();
                }
            }
            String prefix = accountType + "\u0000";
            for (java.util.Iterator<Map.Entry<String, CachedToken>> it = tokenCacheOff.entrySet().iterator(); it.hasNext(); ) {
                Map.Entry<String, CachedToken> e = it.next();
                if (e.getKey().startsWith(prefix) && (token == null || token.equals(e.getValue().token))) {
                    it.remove();
                }
            }
        }
    }

    /** Invalidate cached custom tokens belonging strictly to callerPkg for a locally owned accountType. */
    public void invalidateAuthTokenForCaller(String accountType, String authToken, String callerPkg) {
        if (accountType == null || authToken == null || callerPkg == null) return;
        Authenticator auth = authenticatorFor(accountType);
        if (auth == null || !host.isLocalAuthenticatorOwner(auth)) return;
        String ownerId = host.ownerIdentityKey(accountType);
        String callerId = host.callerIdentityKey(callerPkg);
        if (ownerId == null || callerId == null) return;
        int currentUser = host.userId();
        synchronized (tokenCache) {
            for (java.util.Iterator<Map.Entry<TokenKey, CachedToken>> it = tokenCache.entrySet().iterator(); it.hasNext(); ) {
                Map.Entry<TokenKey, CachedToken> e = it.next();
                TokenKey k = e.getKey();
                if (k.userId == currentUser
                        && accountType.equals(k.accountType)
                        && ownerId.equals(k.ownerIdentity)
                        && callerId.equals(k.callerIdentity)
                        && authToken.equals(e.getValue().token)) {
                    it.remove();
                }
            }
        }
    }

    // ------------------------------------------------------------------
    // sessions (AMS:5063-5550)

    /** Base Session: one authenticator conversation for one response. */
    public class Session {
        final String accountType;
        final boolean expectActivityLaunch;
        final boolean stripAuthTokenFromResult;
        final String accountName;
        final boolean authDetailsRequired;
        final boolean updateLastAuthenticatedTime;
        private Response response;
        private boolean open;
        Run run;
        Authenticator authenticator;
        Object connection;   // the adapter's ServiceConnection etc.

        Session(Response response, String accountType, boolean expectActivityLaunch, boolean stripAuthTokenFromResult,
                String accountName, boolean authDetailsRequired, boolean updateLastAuthenticatedTime) {
            if (accountType == null) throw new IllegalArgumentException("accountType is null");
            this.accountType = accountType;
            this.expectActivityLaunch = expectActivityLaunch;
            this.stripAuthTokenFromResult = stripAuthTokenFromResult;
            this.accountName = accountName;
            this.authDetailsRequired = authDetailsRequired;
            this.updateLastAuthenticatedTime = updateLastAuthenticatedTime;
            sessions.add(this);
            open = true;
            host.scheduleTimeout(this);
            this.response = response;
        }

        public String accountType() {
            return accountType;
        }

        public Authenticator authenticator() {
            return authenticator;
        }

        public void setConnection(Object c) {
            connection = c;
        }

        public Object connection() {
            return connection;
        }

        /** bind (AMS:5280-5288, 5504-5548). */
        void bind() {
            bind(authenticatorFor(accountType));
        }

        void bind(Authenticator a) {
            authenticator = a;
            if (a == null || !host.bindAuthenticator(a, this)) {
                onError(ERROR_CODE_REMOTE_EXCEPTION, "bind failure");
            }
        }

        synchronized Response getResponseAndClose() {
            Response r = response;
            close();
            return r;
        }

        private synchronized void close() {
            if (!open) return;
            open = false;
            sessions.remove(this);
            response = null;
            host.cancelTimeout(this);
            host.unbindAuthenticator(this);
        }

        synchronized Response responseKeepOpen() {
            return response;
        }

        public synchronized boolean isOpen() {
            return open;
        }

        /** onServiceConnected (AMS:5306-5317): run the call; RemoteException -> "remote exception". */
        public void connected(Object authenticatorBinder, Object authResponse) {
            host.runInSessionContext(this, () -> connectedBody(authenticatorBinder, authResponse));
        }

        private void connectedBody(Object authenticatorBinder, Object authResponse) {
            try {
                run(authenticatorBinder, authResponse);
            } catch (RemoteFailure e) {
                onError(ERROR_CODE_REMOTE_EXCEPTION, "remote exception");
            }
        }

        void run(Object authenticatorBinder, Object authResponse) throws RemoteFailure {
            run.run(authenticatorBinder, authResponse);
        }

        /** onServiceDisconnected / onNullBinding (AMS:5319-5346). */
        public void disconnected() {
            Response r = getResponseAndClose();
            if (r != null) r.onError(ERROR_CODE_REMOTE_EXCEPTION, "disconnected");
        }

        /** onTimedOut (AMS:5355-5371). */
        public void onTimedOut() {
            Response r = getResponseAndClose();
            if (r != null) r.onError(ERROR_CODE_REMOTE_EXCEPTION, "timeout");
        }

        public void onRequestContinued() {
        }

        /** Session.onError (AMS:5477-5498). */
        public void onError(int errorCode, String errorMessage) {
            Response r = getResponseAndClose();
            if (r != null) r.onError(errorCode, errorMessage);
        }

        int sessionAuthUid() {
            Authenticator a = authenticator;
            return (host.d2AccountBridgeEnabled() && a != null) ? a.uid : uid();
        }

        /** Session.onResult (AMS:5373-5475). */
        public void onResult(Result result) {
            if (result != null) {
                boolean confirmed = result.getBoolean(KEY_BOOLEAN_RESULT, false);
                boolean addedOrUpdated = result.containsKey(KEY_ACCOUNT_NAME) && result.containsKey(KEY_ACCOUNT_TYPE);
                boolean needUpdate = updateLastAuthenticatedTime && (confirmed || addedOrUpdated);
                if (needUpdate || authDetailsRequired) {
                    Acct a = accountName == null ? null : new Acct(accountName, accountType, null);
                    boolean present;
                    synchronized (lock) {
                        ensureLoaded();
                        present = a != null && store.containsKey(a);
                    }
                    if (needUpdate && present) updateLastAuthenticatedTime(a);
                    if (authDetailsRequired) {
                        long t = -1;
                        if (present) {
                            synchronized (lock) {
                                Data d = find(a);
                                t = d == null ? -1 : d.lastAuthenticatedTime;
                            }
                        }
                        result.putLong(KEY_LAST_AUTHENTICATED_TIME, t);
                    }
                }
                if (!result.checkKeyIntent(sessionAuthUid())) {
                    onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");
                    return;
                }
            }
            Response r;
            if (expectActivityLaunch && result != null && result.containsKey(KEY_INTENT)) {
                r = responseKeepOpen();
            } else {
                r = getResponseAndClose();
            }
            if (r == null) return;
            if (result == null) {
                r.onError(ERROR_CODE_INVALID_RESPONSE, "null bundle returned");
                return;
            }
            if (stripAuthTokenFromResult) {
                result.remove(KEY_AUTHTOKEN);
                if (!result.checkKeyIntent(sessionAuthUid())) {
                    onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");
                    return;
                }
            }
            if (result.getInt(KEY_ERROR_CODE, -1) > 0) {
                r.onError(result.getInt(KEY_ERROR_CODE, -1), result.getString(KEY_ERROR_MESSAGE));
            } else {
                r.onResult(result);
            }
        }
    }

    private Session session(Response response, String type, boolean expectActivityLaunch, boolean strip,
            String accountName, boolean authDetails, boolean updateLastAuth, Run run) {
        Session s = new Session(response, type, expectActivityLaunch, strip, accountName, authDetails, updateLastAuth);
        s.run = run;
        return s;
    }

    /** Sessions still open (test hook and dump). */
    int openSessions() {
        return sessions.size();
    }

    /** #7 hasFeatures (AMS:2152-2245): TestFeaturesSession reduces the answer to {booleanResult}. */
    public void hasFeatures(Response response, Acct account, String[] features, int userId, String opPackageName,
            Run run) {
        checkPackage(opPackageName);
        if (account == null) throw new IllegalArgumentException("account cannot be null");
        if (response == null) throw new IllegalArgumentException("response cannot be null");
        if (features == null) throw new IllegalArgumentException("features cannot be null");
        if (userId != host.userId() && uid() != SYSTEM_UID && !host.callerHasPermission(INTERACT_ACROSS_USERS_FULL)) {
            throw new SecurityException("User " + host.userId() + " trying to check account features for " + userId);
        }
        if (!isAccountVisibleToCaller(account.type, uid())) {
            throw new SecurityException(String.format("caller uid %s cannot access %s accounts", uid(), account.type));
        }
        Session s = new Session(response, account.type, false, true, account.name, false, false) {
            @Override
            public void onResult(Result result) {
                Response r = getResponseAndClose();
                if (r == null) return;
                if (result == null) {
                    r.onError(ERROR_CODE_INVALID_RESPONSE, "null bundle");
                    return;
                }
                Result out = result.newResult();
                out.putBoolean(KEY_BOOLEAN_RESULT, result.getBoolean(KEY_BOOLEAN_RESULT, false));
                r.onResult(out);
            }
        };
        s.run = run;
        s.bind();
    }

    /** #11 removeAccountAsUser (AMS:2411-2508, 2553-2598). */
    public void removeAccountAsUser(Response response, Acct account, boolean expectActivityLaunch, int userId, Run run) {
        if (account == null) throw new IllegalArgumentException("account cannot be null");
        if (response == null) throw new IllegalArgumentException("response cannot be null");
        if (isCrossUser(userId)) {
            throw new SecurityException(String.format("User %s tying remove account for %s", host.userId(), userId));
        }
        if (!isAccountManagedByCaller(account.type, uid()) && !isSystemUid(uid())) {
            throw new SecurityException(String.format("uid %s cannot remove accounts of type: %s", uid(), account.type));
        }
        final Acct target = account;
        Session s = new Session(response, account.type, expectActivityLaunch, true, account.name, false, false) {
            @Override
            public void onResult(Result result) {
                if (result != null && result.containsKey(KEY_BOOLEAN_RESULT) && !result.containsKey(KEY_INTENT)) {
                    if (result.getBoolean(KEY_BOOLEAN_RESULT, false)) removeAccountInternal(target);
                    Response r = getResponseAndClose();
                    if (r != null) r.onResult(result);
                }
                super.onResult(result);
            }
        };
        s.run = run;
        s.bind();
    }

    /**
     * #21 getAuthToken (AMS:3106-3348).  The caller's own type is granted (managed); any other type has no
     * authenticator, so the Session's bind fails.  Returns false when the call threw no error but answered at once.
     */
    public void getAuthToken(Response response, final Acct account, final String authTokenType,
            boolean notifyOnAuthFailure, boolean expectActivityLaunch, String callerPkg, boolean optionsNull, Run run) {
        if (response == null) throw new IllegalArgumentException("response cannot be null");
        if (account == null) {
            response.onError(ERROR_CODE_BAD_ARGUMENTS, "account is null");
            return;
        }
        if (authTokenType == null) {
            response.onError(ERROR_CODE_BAD_ARGUMENTS, "authTokenType is null");
            return;
        }
        final boolean d2Bridge = host.d2AccountBridgeEnabled();
        Authenticator auth = authenticatorFor(account.type);
        final boolean customTokens = auth != null && auth.customTokens;
        final int callerUid = uid();
        if (optionsNull) throw new NullPointerException();   // loginOptions.getString on null options
        if (callerPkg == null || host.packageUid(callerPkg) != callerUid) {
            throw new SecurityException(String.format("Uid %s is attempting to illegally masquerade as package %s!",
                    callerUid, callerPkg));
        }
        final String pkg = callerPkg;
        final boolean isOwnAuthPkg = auth != null && auth.uid == callerUid && auth.packageName.equals(pkg);
        final boolean managedByCaller = d2Bridge
                ? (auth != null && (isOwnAuthPkg || host.packageSignatureMatch(auth.packageName, pkg)))
                : isAccountManagedByCaller(account.type, callerUid);
        final boolean permissionGranted = customTokens || isSystemUid(callerUid)
                || managedByCaller;
        if (d2Bridge && auth == null) {
            response.onError(ERROR_CODE_REMOTE_EXCEPTION, "bind failure");
            return;
        }
        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;
        final boolean needPersistedToken = !customTokens && permissionGranted;
        if (needVisibilityGate || needPersistedToken) {
            boolean visible = true;
            String token = null;
            synchronized (lock) {
                ensureLoaded();
                if (needVisibilityGate) {
                    visible = isVisible(resolveAccountVisibility(account, pkg));
                }
                if (visible && needPersistedToken) {
                    Data d = find(account);
                    token = d == null ? null : d.authTokens.get(authTokenType);
                }
            }
            if (!visible) {
                response.onError(ERROR_CODE_CANCELED, "account not visible to caller");
                return;
            }
            if (token != null) {
                response.onResult(tokenResult(account, token, null, response));
                return;
            }
        }
        final String legacyKey = (!d2Bridge && customTokens) ? legacyTokenKey(account, authTokenType, pkg) : null;
        final String expectedOwnerId = (d2Bridge && customTokens) ? host.ownerIdentityKey(account.type) : null;
        final String expectedCallerId = (d2Bridge && customTokens) ? host.callerIdentityKey(pkg) : null;
        final TokenKey expectedKey = (d2Bridge && customTokens)
                ? buildTokenKey(account, authTokenType, expectedOwnerId, expectedCallerId) : null;
        if (customTokens && (d2Bridge ? expectedKey != null : legacyKey != null)) {
            CachedToken c;
            synchronized (tokenCache) {
                c = d2Bridge ? tokenCache.get(expectedKey) : tokenCacheOff.get(legacyKey);
                if (c != null && c.expiry <= host.currentTimeMillis()) {
                    if (d2Bridge) tokenCache.remove(expectedKey);
                    else tokenCacheOff.remove(legacyKey);
                    c = null;
                }
            }
            if (c != null) {
                response.onResult(tokenResult(account, c.token, c.expiry, response));
                return;
            }
        }
        if (!permissionGranted) {
            if (auth == null) {
                // no authenticator for the type: the Session cannot bind (the label call never happens)
                Session s = new Session(response, account.type, expectActivityLaunch, false, account.name, false, false);
                s.run = run;
                s.bind();
                return;
            }
            // AMS asks the label, then hands the caller GrantCredentialsPermissionActivity (system UI).  Every
            // authenticator here has the app's own uid (always granted), so this is not reached in-process.
            partialOnce("grant", "GrantCredentialsPermissionActivity is not available: a caller without the grant "
                    + "answers as the dismissed screen does (ERROR_CODE_CANCELED \"canceled\")");
            response.onError(ERROR_CODE_CANCELED, "canceled");   // GrantCredentialsPermissionActivity.finish (:216-227)
            return;
        }
        Session s = new Session(response, account.type, expectActivityLaunch, false, account.name, false, false) {
            @Override
            public void onResult(Result result) {
                if (result != null) {
                    String token = result.getString(KEY_AUTHTOKEN);
                    if (token != null) {
                        String name = result.getString(KEY_ACCOUNT_NAME);
                        String type = result.getString(KEY_ACCOUNT_TYPE);
                        if (isEmpty(type) || isEmpty(name)) {
                            onError(ERROR_CODE_INVALID_RESPONSE, "the type and name should not be empty");
                            return;
                        }
                        if (!type.equals(accountType)) {
                            onError(ERROR_CODE_INVALID_RESPONSE, "incorrect account type");
                            return;
                        }
                        if (!customTokens) saveAuthToken(new Acct(name, type, null), authTokenType, token);
                        long expiry = result.getLong(KEY_CUSTOM_TOKEN_EXPIRY, 0L);
                        if (customTokens && expiry > host.currentTimeMillis()) {
                            if (d2Bridge) {
                                if (expectedKey != null) {
                                    // Re-verify owner and caller installation identities outside tokenCache lock
                                    // before caching, so an upgrade/reinstall mid-flight cannot poison the cache.
                                    String curOwnerId = host.ownerIdentityKey(account.type);
                                    String curCallerId = host.callerIdentityKey(pkg);
                                    if (expectedOwnerId.equals(curOwnerId) && expectedCallerId.equals(curCallerId)) {
                                        synchronized (tokenCache) {
                                            tokenCache.put(expectedKey, new CachedToken(token, expiry));
                                        }
                                    }
                                }
                            } else if (legacyKey != null) {
                                synchronized (tokenCache) {
                                    tokenCacheOff.put(legacyKey, new CachedToken(token, expiry));
                                }
                            }
                        }
                    }
                    if (result.containsKey(KEY_INTENT) && notifyOnAuthFailure && !customTokens) {
                        if (!result.checkKeyIntent(sessionAuthUid())) {
                            onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");
                            return;
                        }
                        partialOnce("notify", "notifyOnAuthFailure: the \"sign-in required\" notification is not "
                                + "posted (no system notification for authenticator intents here)");
                    }
                }
                super.onResult(result);
            }
        };
        s.run = run;
        if (d2Bridge) {
            s.bind(auth);
        } else {
            s.bind();
        }
    }

    private Result tokenResult(Acct account, String token, Long expiry, Response response) {
        Result r = newResultFor(response);
        r.putString(KEY_AUTHTOKEN, token);
        if (expiry != null) r.putLong(KEY_CUSTOM_TOKEN_EXPIRY, expiry);
        r.putString(KEY_ACCOUNT_NAME, account.name);
        r.putString(KEY_ACCOUNT_TYPE, account.type);
        return r;
    }

    /** A fresh Result: the adapter's Response knows how to make one. */
    public interface ResultFactory {
        Result newResult();
    }

    private static Result newResultFor(Response response) {
        if (response instanceof ResultFactory) return ((ResultFactory) response).newResult();
        throw new IllegalStateException("response cannot make a result");
    }

    /** #22 addAccount / #23 addAccountAsUser (AMS:3480-3616): any app may ask to add any type. */
    public void addAccount(Response response, String accountType, boolean expectActivityLaunch, Integer userId,
            Run run) {
        if (userId == null) {
            if (response == null) throw new IllegalArgumentException("response is null");
            if (accountType == null) throw new IllegalArgumentException("accountType is null");
        } else {
            if (response == null) throw new IllegalArgumentException("response cannot be null");
            if (accountType == null) throw new IllegalArgumentException("accountType cannot be null");
            if (isCrossUser(userId)) {
                throw new SecurityException(String.format("User %s trying to add account for %s", host.userId(), userId));
            }
        }
        session(response, accountType, expectActivityLaunch, true, null, false, true, run).bind();
    }

    /** #24 updateCredentials (AMS:4047-4085). */
    public void updateCredentials(Response response, Acct account, boolean expectActivityLaunch, Run run) {
        if (response == null) throw new IllegalArgumentException("response is null");
        if (account == null) throw new IllegalArgumentException("account is null");
        session(response, account.type, expectActivityLaunch, true, account.name, false, true, run).bind();
    }

    /** #25 editProperties (AMS:4236-4277). */
    public void editProperties(Response response, String accountType, boolean expectActivityLaunch, Run run) {
        if (response == null) throw new IllegalArgumentException("response is null");
        if (accountType == null) throw new IllegalArgumentException("accountType is null");
        if (!isAccountManagedByCaller(accountType, uid()) && !isSystemUid(uid())) {
            throw new SecurityException(String.format(
                    "uid %s cannot edit authenticator properites for account type: %s", uid(), accountType));
        }
        session(response, accountType, expectActivityLaunch, true, null, false, false, run).bind();
    }

    /** #26 confirmCredentialsAsUser (AMS:4000-4045): cross-user first. */
    public void confirmCredentialsAsUser(Response response, Acct account, boolean expectActivityLaunch, int userId,
            Run run) {
        if (isCrossUser(userId)) {
            throw new SecurityException(String.format("User %s trying to confirm account credentials for %s", host.userId(), userId));
        }
        if (response == null) throw new IllegalArgumentException("response is null");
        if (account == null) throw new IllegalArgumentException("account is null");
        session(response, account.type, expectActivityLaunch, true, account.name, true, true, run).bind();
    }

    /** #36 isCredentialsUpdateSuggested (AMS:4151-4234). */
    public void isCredentialsUpdateSuggested(Response response, Acct account, String statusToken, Run run) {
        if (response == null) throw new IllegalArgumentException("response is null");
        if (account == null) throw new IllegalArgumentException("account is null");
        if (isEmpty(statusToken)) throw new IllegalArgumentException("status token is empty");
        Session s = new Session(response, account.type, false, false, account.name, false, false) {
            @Override
            public void onResult(Result result) {
                Response r = getResponseAndClose();
                if (r == null) return;
                if (result == null) {
                    r.onError(ERROR_CODE_INVALID_RESPONSE, "null bundle");
                    return;
                }
                if (result.getInt(KEY_ERROR_CODE, -1) > 0) {
                    r.onError(result.getInt(KEY_ERROR_CODE, -1), result.getString(KEY_ERROR_MESSAGE));
                    return;
                }
                if (!result.containsKey(KEY_BOOLEAN_RESULT)) {
                    r.onError(ERROR_CODE_INVALID_RESPONSE, "no result in response");
                    return;
                }
                Result out = result.newResult();
                out.putBoolean(KEY_BOOLEAN_RESULT, result.getBoolean(KEY_BOOLEAN_RESULT, false));
                r.onResult(out);
            }
        };
        s.run = run;
        s.bind();
    }

    /** GetAccountsByTypeAndFeatureSession (AMS:4441-4547): hasFeatures per account, in order. */
    class FeaturesSession extends Session {
        final String packageName;
        final boolean includeManagedNotVisible;
        final FeatureRun featureRun;
        List<Acct> ofType;
        final List<Acct> withFeatures = new ArrayList<>();
        int current;
        Object authBinder;
        Object authResponse;

        FeaturesSession(Response response, String type, String packageName, boolean includeManagedNotVisible,
                FeatureRun featureRun) {
            super(response, type, false, true, null, false, false);
            this.packageName = packageName;
            this.includeManagedNotVisible = includeManagedNotVisible;
            this.featureRun = featureRun;
        }

        @Override
        void run(Object authenticatorBinder, Object authResponse) throws RemoteFailure {
            this.authBinder = authenticatorBinder;
            this.authResponse = authResponse;
            synchronized (lock) {
                ensureLoaded();
                ofType = accountsFromCache(accountType, packageName, includeManagedNotVisible);
            }
            current = 0;
            checkAccount();
        }

        void checkAccount() {
            if (!isOpen()) return;   // AMS:4475-4481: unbound (mAuthenticator null) -> nothing more
            if (current >= ofType.size()) {
                sendResult();
                return;
            }
            try {
                featureRun.run(authBinder, authResponse, ofType.get(current));
            } catch (RemoteFailure e) {
                onError(ERROR_CODE_REMOTE_EXCEPTION, "remote exception");
            }
        }

        @Override
        public void onResult(Result result) {
            if (result == null) {
                onError(ERROR_CODE_INVALID_RESPONSE, "null bundle");
                return;
            }
            if (result.getBoolean(KEY_BOOLEAN_RESULT, false)) withFeatures.add(ofType.get(current));
            current++;
            checkAccount();
        }

        void sendResult() {
            Response r = getResponseAndClose();
            if (r == null) return;
            Result out = newResultFor(r);
            out.putAccounts(KEY_ACCOUNTS, withFeatures);
            r.onResult(out);
        }
    }

    /** #9 getAccountsByFeatures (AMS:4973-5028). */
    public void getAccountsByFeatures(Response response, String type, String[] features, String opPackageName,
            FeatureRun featureRun) {
        checkPackage(opPackageName);
        if (response == null) throw new IllegalArgumentException("response is null");
        if (type == null) throw new IllegalArgumentException("accountType is null");
        if (!typesVisibleToCaller(uid()).contains(type)) {
            Result r = newResultFor(response);
            r.putAccounts(KEY_ACCOUNTS, Collections.<Acct>emptyList());
            response.onResult(r);
            return;
        }
        if (features == null || features.length == 0) {
            List<Acct> list;
            synchronized (lock) {
                ensureLoaded();
                list = accountsFromCache(type, opPackageName, false);
            }
            Result r = newResultFor(response);
            r.putAccounts(KEY_ACCOUNTS, list);
            response.onResult(r);
            return;
        }
        new FeaturesSession(response, type, opPackageName, false, featureRun).bind();
    }

    /** #8 getAccountByTypeAndFeatures (AMS:4866-4971); the client's getAuthTokenByFeatures. */
    public void getAccountByTypeAndFeatures(final Response response, String accountType, String[] features,
            final String opPackageName, FeatureRun featureRun) {
        checkPackage(opPackageName);
        if (response == null) throw new IllegalArgumentException("response is null");
        if (accountType == null) throw new IllegalArgumentException("accountType is null");
        if (features == null || features.length == 0) {
            List<Acct> list;
            synchronized (lock) {
                ensureLoaded();
                list = accountsFromCache(accountType, opPackageName, true);
            }
            handleGetAccountsResult(response, list, opPackageName);
            return;
        }
        Response retrieve = new InternalResponse(response) {
            @Override
            public void onResult(Result value) {
                List<Acct> list = new ArrayList<>(((InternalResult) value).accounts);
                handleGetAccountsResult(response, list, opPackageName);
            }

            @Override
            public void onError(int errorCode, String errorMessage) {
                // AMS:4954-4958: "Will not be called in this case." -- the caller gets no callback
                if (host.d2AccountBridgeEnabled()) {
                    outer.onError(errorCode, errorMessage);
                }
            }
        };
        new FeaturesSession(retrieve, accountType, opPackageName, true, featureRun).bind();
    }

    /** handleGetAccountsResult (AMS:4866-4908): two or more accounts start the system chooser. */
    private void handleGetAccountsResult(Response response, List<Acct> accounts, String callingPackage) {
        boolean chooser = accounts.size() > 1
                || (accounts.size() == 1
                    && resolveAccountVisibility(accounts.get(0), callingPackage) == VISIBILITY_USER_MANAGED_NOT_VISIBLE);
        if (chooser) {
            partialOnce("chooser", "the system ChooseAccountActivity is not available: a choice among several "
                    + "accounts answers as the dismissed chooser does (ERROR_CODE_CANCELED \"canceled\")");
            response.onError(ERROR_CODE_CANCELED, "canceled");   // ChooseAccountActivity.finish (:159-167)
            return;
        }
        Result r = newResultFor(response);
        if (accounts.size() == 1) {
            r.putString(KEY_ACCOUNT_NAME, accounts.get(0).name);
            r.putString(KEY_ACCOUNT_TYPE, accounts.get(0).type);
        }
        response.onResult(r);
    }

    /** AMS's internal IAccountManagerResponse for getAccountByTypeAndFeatures: results stay in-process. */
    abstract static class InternalResponse implements Response, ResultFactory {
        final Response outer;

        InternalResponse(Response outer) {
            this.outer = outer;
        }

        @Override
        public Result newResult() {
            return new InternalResult();
        }
    }

    /** The accounts array the features session hands its internal response. */
    static final class InternalResult implements Result {
        final List<Acct> accounts = new ArrayList<>();

        public boolean containsKey(String key) { return KEY_ACCOUNTS.equals(key); }
        public String getString(String key) { return null; }
        public boolean getBoolean(String key, boolean def) { return def; }
        public int getInt(String key, int def) { return def; }
        public long getLong(String key, long def) { return def; }
        public void putString(String key, String value) { }
        public void putBoolean(String key, boolean value) { }
        public void putLong(String key, long value) { }
        public void putAccounts(String key, List<Acct> a) { accounts.clear(); accounts.addAll(a); }
        public void remove(String key) { }
        public boolean checkKeyIntent(int authUid) { return true; }
        public boolean sealSessionBundle(String accountType) { return true; }
        public Result newResult() { return new InternalResult(); }
    }

    /** #32 startAddAccountSession (AMS:3634-3720). */
    public void startAddAccountSession(Response response, String accountType, boolean expectActivityLaunch, Run run) {
        if (response == null) throw new IllegalArgumentException("response cannot be null");
        if (accountType == null) throw new IllegalArgumentException("accountType cannot be null");
        new StartAccountSession(response, accountType, expectActivityLaunch, null, run).bind();
    }

    /** #33 startUpdateCredentialsSession (AMS:4087-4149): options null is loginOptions.getString's NPE. */
    public void startUpdateCredentialsSession(Response response, Acct account, boolean expectActivityLaunch,
            boolean optionsNull, Run run) {
        if (response == null) throw new IllegalArgumentException("response is null");
        if (account == null) throw new IllegalArgumentException("account is null");
        if (optionsNull) throw new NullPointerException();
        new StartAccountSession(response, account.type, expectActivityLaunch, account.name, run).bind();
    }

    /**
     * StartAccountSession (AMS:3722-3833): password dropped (GET_PASSWORD is signature, so password forwarding is
     * never allowed here), auth token dropped, the session bundle sealed (CryptoHelper, in the adapter's Result).
     */
    class StartAccountSession extends Session {
        StartAccountSession(Response response, String type, boolean expectActivityLaunch, String accountName, Run run) {
            super(response, type, expectActivityLaunch, true, accountName, false, true);
            this.run = run;
        }

        @Override
        public void onResult(Result result) {
            if (result != null && !result.checkKeyIntent(sessionAuthUid())) {
                onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");
                return;
            }
            Response r = (expectActivityLaunch && result != null && result.containsKey(KEY_INTENT))
                    ? responseKeepOpen() : getResponseAndClose();
            if (r == null) return;
            if (result == null) {
                r.onError(ERROR_CODE_INVALID_RESPONSE, "null bundle returned");
                return;
            }
            if (result.getInt(KEY_ERROR_CODE, -1) > 0) {
                r.onError(result.getInt(KEY_ERROR_CODE, -1), result.getString(KEY_ERROR_MESSAGE));
                return;
            }
            result.remove(KEY_PASSWORD);
            result.remove(KEY_AUTHTOKEN);
            if (!result.checkKeyIntent(sessionAuthUid())) {
                onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");
                return;
            }
            if (!result.sealSessionBundle(accountType)) {
                r.onError(ERROR_CODE_INVALID_RESPONSE, "failed to encrypt session bundle");
                return;
            }
            r.onResult(result);
        }
    }

    /**
     * #34 finishSessionAsUser (AMS:3835-3965) after the adapter decrypted the bundle: sessionType is its account
     * type, null when the bundle did not decrypt.
     */
    public void finishSessionAsUser(Response response, boolean sessionBundleEmpty, boolean expectActivityLaunch,
            int userId, boolean decrypted, String sessionType, Run run) {
        if (response == null) throw new IllegalArgumentException("response cannot be null");
        if (sessionBundleEmpty) throw new IllegalArgumentException("sessionBundle is empty");
        if (isCrossUser(userId)) {
            throw new SecurityException(String.format(
                    "User %s trying to finish session for %s without cross user permission", host.userId(), userId));
        }
        if (!decrypted) {
            response.onError(ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle");
            return;
        }
        if (isEmpty(sessionType)) {
            response.onError(ERROR_CODE_BAD_ARGUMENTS, "accountType is empty");
            return;
        }
        session(response, sessionType, expectActivityLaunch, true, null, false, true, run).bind();
    }

    // ------------------------------------------------------------------

    static boolean isEmpty(String s) {
        return s == null || s.isEmpty();
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] account S1 - " + message);
    }

    /** Test hook: the stored accounts in order. */
    List<Acct> storedAccounts() {
        synchronized (lock) {
            ensureLoaded();
            return new ArrayList<>(store.keySet());
        }
    }
}
