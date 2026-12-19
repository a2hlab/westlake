#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the account service (adapter.account.AccountLogic, AccountManagerAdapter, AccountServiceCall), S1,
R-ADP-054.

AccountLogic has no Android types: its platform side is Host / Result / Response, replaced here by fakes (caller uid,
granted permissions, package -> uid / permissions / target SDK tables, the app's authenticators, the persisted bytes,
bind / timeout / broadcast logs).  The checks are AOSP 17 AccountManagerService answers for an app caller with no
foreign accounts (per-method table: evidence/fix-system-services-batch/s1-account/ACCOUNT-AOSP17.md): caller identity
(checkPackage), cross-user texts, the managed / visible type rules and every SecurityException text for a type with no
authenticator, the own type's store (add limits, extras, user data, passwords clearing tokens, tokens, invalidate,
rename, remove, last-authenticated time, persistence across restarts, the storage limit), visibility resolution for
the own and other packages and the special keys, listener counters and which packages are notified, every session
(bind failure for a foreign type, result processing: auth token stripped, KEY_INTENT kept open / refused, error codes,
null bundle, timeout, disconnect, remote exception; getAuthToken's stored / cached / saved tokens and its result
checks; hasFeatures, removeAccount, features queries, the chooser, confirm / update credentials, the session-bundle
API), the system-only methods, and each [PARTIAL] logged once.  AccountServiceCall: the one-shot ACCOUNT_MANAGER grant
only inside the marked call, on that thread, for that exact name, restored after nesting.

Source audit of AccountManagerAdapter / SessionBundleCrypto / ActivityManagerAdapter.checkPermission (they need the
real framework, so the jar build compiles them): all 46 AOSP 17 IAccountManager methods overridden and handed to
AccountLogic; discovery by AOSP's route with the getServiceInfo fallback; every authenticator call through
AccountServiceCall.run with RemoteException -> RemoteFailure and anything else dropped; responses on one ordered thread,
authenticator calls on the pool, never inline; CryptoHelper's algorithms; the checkPermission hook first, exact and
same-uid; OHServiceManager routes "account".

AccountStoreFile (the adapter's store on disk, no Android types) runs on a real temp directory: load / generation, the
temp-rename-fsync-verify save, the stale-temp sweep (never the store itself), rename / fsync / read-back failures,
a lock that cannot be taken -> null token, and a second JVM holding the lock: lockStore waits and sweeps nothing.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_account_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/account/java/AccountLogic.java'
ADAPTER = 'src/framework/app-bridge/account/java/AccountManagerAdapter.java'
CRYPTO = 'src/framework/app-bridge/account/java/SessionBundleCrypto.java'
ASC = 'src/framework/app-bridge/core/java/AccountServiceCall.java'
STORE = 'src/framework/app-bridge/account/java/AccountStoreFile.java'
AMA = 'src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_account_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.account;

import adapter.core.AccountServiceCall;
import java.util.*;

public class AccountHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    static final String P = "com.example.app", OWN = "com.example.account", G = "com.google";

    static class FakeResult implements AccountLogic.Result {
        final Map<String, Object> m = new LinkedHashMap<>();
        boolean keyIntentOk = true, sealOk = true; int sealed = 0;
        FakeResult put(String k, Object v) { m.put(k, v); return this; }
        public boolean containsKey(String k) { return m.containsKey(k); }
        public String getString(String k) { Object v = m.get(k); return v instanceof String ? (String) v : null; }
        public boolean getBoolean(String k, boolean d) { Object v = m.get(k); return v instanceof Boolean ? (Boolean) v : d; }
        public int getInt(String k, int d) { Object v = m.get(k); return v instanceof Integer ? (Integer) v : d; }
        public long getLong(String k, long d) { Object v = m.get(k); return v instanceof Long ? (Long) v : d; }
        public void putString(String k, String v) { m.put(k, v); }
        public void putBoolean(String k, boolean v) { m.put(k, v); }
        public void putLong(String k, long v) { m.put(k, v); }
        public void putAccounts(String k, List<AccountLogic.Acct> a) { List<String> l = new ArrayList<>(); for (AccountLogic.Acct x : a) l.add(x.name); m.put(k, l); }
        public void remove(String k) { m.remove(k); }
        public boolean checkKeyIntent(int uid) { return !m.containsKey("intent") || keyIntentOk; }
        public boolean sealSessionBundle(String t) { sealed++; if (m.containsKey("accountSessionBundle")) m.put("accountSessionBundle", "sealed:" + t); return sealOk; }
        public AccountLogic.Result newResult() { return new FakeResult(); }
        public String toString() { return m.toString(); }
    }

    static class Resp implements AccountLogic.Response, AccountLogic.ResultFactory {
        final List<String> events = new ArrayList<>();
        public AccountLogic.Result newResult() { return new FakeResult(); }
        public void onResult(AccountLogic.Result r) { events.add("result " + r); }
        public void onError(int c, String m) { events.add("error " + c + " " + m); }
        String last() { return events.isEmpty() ? "nothing" : events.get(events.size() - 1); }
    }

    static class Fake implements AccountLogic.Host {
        int uid = 10123;
        Set<String> perms = new HashSet<>();
        Map<String, Integer> pkgs = new HashMap<>();
        Map<String, Set<String>> pkgPerms = new HashMap<>();
        Map<String, Integer> targets = new HashMap<>();
        List<AccountLogic.Authenticator> auths = new ArrayList<>();
        List<String> removedReceivers = new ArrayList<>();
        byte[] stored; boolean saveOk = true; int saves = 0;
        List<String> log = new ArrayList<>(), events = new ArrayList<>();
        List<AccountLogic.Session> bound = new ArrayList<>();
        boolean bindOk = true; long now = 1000; int ids = 0; int timeouts = 0, cancels = 0, unbinds = 0;
        Fake() { pkgs.put(P, 10123); pkgs.put("com.other", 10200); targets.put(P, 34); targets.put("com.other", 34); }
        public int callingUid() { return uid; }
        public int callingPid() { return 4321; }
        public int userId() { return 0; }
        public boolean callerHasPermission(String p) { return perms.contains(p); }
        public int packageUid(String p) { Integer u = p == null ? null : pkgs.get(p); return u == null ? -1 : u; }
        public boolean packageHasPermission(String p, String... ps) { Set<String> s = pkgPerms.get(p); if (s == null) return false; for (String x : ps) if (s.contains(x)) return true; return false; }
        public int packageTargetSdk(String p) { Integer t = targets.get(p); return t == null ? -1 : t; }
        public boolean signatureMatch(int a, int b) { return false; }
        public List<AccountLogic.Authenticator> authenticators() { return auths; }
        public List<String> accountRemovedReceivers(String p) { List<String> o = new ArrayList<>(); for (String r : removedReceivers) if (p == null || p.equals(r)) o.add(r); return o; }
        public byte[] load() { loads++; return stored; }
        Runnable duringSave;
        boolean storedButUnverified;   // the rename happened, the read-back did not verify
        public boolean save(byte[] d) {
            saves++; seq.add("save"); if (!lockHeld) events.add("save-without-lock");
            if (duringSave != null) { Runnable r = duringSave; duringSave = null; r.run(); }
            if (storedButUnverified) { stored = d; return false; }
            if (!saveOk) return false; stored = d; return true;
        }
        boolean lockHeld; int locks = 0, loads = 0; List<String> seq = new ArrayList<>();
        boolean genThrows;
        public long storeGeneration() {
            seq.add(lockHeld ? "genL" : "gen");
            if (genThrows) throw new IllegalStateException("stat failed");
            if (stored == null) return -1;
            if (stored.length < 4) return AccountLogic.STAMP_UNREADABLE;
            java.nio.ByteBuffer bb = java.nio.ByteBuffer.wrap(stored);
            int v = bb.getInt();
            if (v == 1) return 0;
            if (v != 2 || stored.length < 12) return AccountLogic.STAMP_UNREADABLE;
            return bb.getLong();
        }
        boolean lockUnavailable, tryLock;   // tryLock: a lock another process holds is not granted (null)
        public Object lockStore() {
            locks++;
            if (lockUnavailable || (tryLock && lockHeld)) { seq.add("lock-null"); return null; }
            lockHeld = true; seq.add("lock"); return "L";
        }
        public void unlockStore(Object t) { if (t == null) return; lockHeld = false; seq.add("unlock"); }
        public void notifyPackage(String p) { events.add("visible:" + p); }
        public void sendAccountsChanged() { events.add("login"); }
        public void sendAccountRemoved(String p, String name, String type) { events.add("removed:" + p + ":" + name); }
        public void invalidateAccountsCache() { }
        public void invalidateUserDataCache() { }
        public long currentTimeMillis() { return now; }
        public String newAccessId() { return "id" + (++ids); }
        public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { if (!bindOk) return false; bound.add(s); return true; }
        public void unbindAuthenticator(AccountLogic.Session s) { unbinds++; }
        public void scheduleTimeout(AccountLogic.Session s) { timeouts++; }
        public void cancelTimeout(AccountLogic.Session s) { cancels++; }
        public void logPartial(String m) { log.add(m); }
        int count(String s) { int c = 0; for (String l : log) if (l.contains(s)) c++; return c; }
        AccountLogic.Session lastBound() { return bound.get(bound.size() - 1); }
        void own(boolean customTokens) { auths.clear(); auths.add(new AccountLogic.Authenticator(OWN, P, 10123, customTokens, null)); }
    }

    static AccountLogic.Acct a(String name, String type) { return new AccountLogic.Acct(name, type, null); }
    static List<String> names(List<AccountLogic.Acct> l) { List<String> o = new ArrayList<>(); for (AccountLogic.Acct x : l) o.add(x.name); return o; }
    static final List<String> calls = new ArrayList<>();
    static AccountLogic.Run run(String what) { return (auth, resp) -> calls.add(what); }
    static AccountLogic.Run failing() { return (auth, resp) -> { throw new AccountLogic.RemoteFailure("x"); }; }

    public static void main(String[] args) throws Exception {
        Fake h = new Fake();
        AccountLogic l = new AccountLogic(h);
        // ---- identity, no authenticator ----
        eq(thrown(() -> l.checkPackage("com.other")), "SecurityException: Package com.other does not belong to 10123", "checkPackage: foreign package");
        eq(thrown(() -> l.getAccountsAsUser(null, 0, "com.other")), "SecurityException: Package com.other does not belong to 10123", "getAccountsAsUser: package checked first");
        eq(l.getAccountsAsUser(G, 0, P), List.of(), "no authenticator: getAccounts(com.google) empty, not null");
        eq(l.getAccountsAsUser(null, 0, P), List.of(), "no authenticator: getAccounts() empty");
        eq(thrown(() -> l.getAccountsAsUser(null, 10, P)), "SecurityException: User 0 trying to get account for 10", "getAccountsAsUser: other user");
        eq(l.getAuthenticatorTypes(0).size(), 0, "getAuthenticatorTypes: empty array without an authenticator");
        eq(thrown(() -> l.getAuthenticatorTypes(10)), "SecurityException: User 0 tying to get authenticator types for 10", "getAuthenticatorTypes: other user (AOSP typo)");
        h.perms.add(AccountLogic.INTERACT_ACROSS_USERS_FULL);
        eq(thrown(() -> l.getAuthenticatorTypes(10)), "none", "INTERACT_ACROSS_USERS_FULL: other user allowed");
        h.perms.clear();
        eq(thrown(() -> l.getAccountsForPackage(P, 10123, P)), "SecurityException: getAccountsForPackage() called from unauthorized uid 10123 with uid=10123", "getAccountsForPackage: system only");
        eq(thrown(() -> l.getPassword(null)), "IllegalArgumentException: account is null", "getPassword(null)");
        eq(thrown(() -> l.getPassword(a("x", G))), "SecurityException: uid 10123 cannot get secrets for accounts of type: com.google", "getPassword foreign");
        eq(thrown(() -> l.getUserData(null, null)), "NullPointerException: account cannot be null", "getUserData: account first");
        eq(thrown(() -> l.getUserData(a("x", G), null)), "NullPointerException: key cannot be null", "getUserData: then key");
        eq(thrown(() -> l.getUserData(a("x", G), "k")), "SecurityException: uid 10123 cannot get user data for accounts of type: com.google", "getUserData foreign");
        eq(thrown(() -> l.addAccountExplicitly(a("x", G), null, null, null, P)), "SecurityException: uid=10123, package=com.example.app cannot explicitly add accounts of type: com.google", "addAccountExplicitly foreign");
        eq(thrown(() -> l.addAccountExplicitly(null, null, null, null, P)), "NullPointerException: account cannot be null", "addAccountExplicitly(null)");
        eq(thrown(() -> l.peekAuthToken(a("x", G), "t")), "SecurityException: uid 10123 cannot peek the authtokens associated with accounts of type: com.google", "peekAuthToken foreign");
        eq(thrown(() -> l.setAuthToken(a("x", G), "t", "v")), "SecurityException: uid 10123 cannot set auth tokens associated with accounts of type: com.google", "setAuthToken foreign");
        eq(thrown(() -> l.setPassword(a("x", G), "p", false)), "SecurityException: uid 10123 cannot set secrets for accounts of type: com.google", "setPassword foreign");
        eq(thrown(() -> l.setPassword(a("x", G), null, true)), "SecurityException: uid 10123 cannot clear passwords for accounts of type: com.google", "clearPassword foreign");
        eq(thrown(() -> l.setUserData(null, null, "v")), "IllegalArgumentException: key is null", "setUserData: key before account");
        eq(thrown(() -> l.setUserData(null, "k", "v")), "IllegalArgumentException: account is null", "setUserData: then account");
        eq(thrown(() -> l.setUserData(a("x", G), "k", "v")), "SecurityException: uid 10123 cannot set user data for accounts of type: com.google", "setUserData foreign");
        eq(thrown(() -> l.removeAccountExplicitly(a("x", G))), "SecurityException: uid 10123 cannot explicitly remove accounts of type: com.google", "removeAccountExplicitly foreign");
        eq(l.removeAccountExplicitly(null), false, "removeAccountExplicitly(null): false");
        eq(thrown(() -> l.accountAuthenticated(a("x", G))), "SecurityException: uid 10123 cannot notify authentication for accounts of type: com.google", "accountAuthenticated foreign");
        eq(thrown(() -> l.renameAccount(a("x", G), "y")), "SecurityException: uid 10123 cannot rename accounts of type: com.google", "renameAccount foreign");
        eq(thrown(() -> l.getAccountVisibility(a("x", G), P)), "SecurityException: uid 10123 cannot get secrets for accounts of type: com.google", "getAccountVisibility foreign");
        eq(thrown(() -> l.setAccountVisibility(a("x", G), P, 1)), "SecurityException: uid 10123 cannot get secrets for accounts of type: com.google", "setAccountVisibility foreign");
        eq(thrown(() -> l.getPackagesAndVisibilityForAccount(a("x", G))), "SecurityException: uid 10123 cannot get secrets for account Account {name=x, type=com.google}", "getPackagesAndVisibilityForAccount foreign");
        eq(thrown(() -> l.getAccountsAndVisibilityForPackage(P, null)), "SecurityException: getAccountsAndVisibilityForPackage() called from unauthorized uid 10123 with packageName=com.example.app", "getAccountsAndVisibilityForPackage(null type)");
        eq(thrown(() -> l.getAccountsByTypeForPackage(G, P, P)), "none", "getAccountsByTypeForPackage foreign: no exception");
        eq(l.getAccountsByTypeForPackage(G, P, P), List.of(), "... empty");
        eq(l.getAccountsByTypeForPackage(null, "com.none", P), List.of(), "getAccountsByTypeForPackage: unknown package empty");
        eq(thrown(() -> l.invalidateAuthToken(G, "tok")), "none", "invalidateAuthToken: no type check");
        eq(thrown(() -> l.invalidateAuthToken(null, "tok")), "NullPointerException: accountType cannot be null", "invalidateAuthToken(null type)");
        eq(l.getPreviousName(a("x", G)), null, "getPreviousName: no check, null");
        eq(thrown(l::updateAppPermission), "SecurityException: null", "updateAppPermission: SecurityException without message");
        eq(thrown(l::copyAccountToUser), "SecurityException: Calling copyAccountToUser requires android.permission.INTERACT_ACROSS_USERS_FULL or android.permission.COPY_ACCOUNTS", "copyAccountToUser");
        eq(thrown(l::someUserHasAccount), "SecurityException: Only system can check for accounts across users", "someUserHasAccount");
        eq(thrown(l::systemOnly), "SecurityException: Can be called only by system UID", "hasAccountAccess / createRequestAccountAccessIntentSender");
        eq(thrown(() -> l.getAuthTokenLabel(null, "t")), "IllegalArgumentException: accountType cannot be null", "getAuthTokenLabel null type");
        eq(thrown(() -> l.getAuthTokenLabel(G, "t")), "SecurityException: can only call from system", "getAuthTokenLabel: system only");
        eq(thrown(l::addSharedAccountsFromParentUser), "SecurityException: You need MANAGE_USERS or CREATE_USERS permission to: addSharedAccountsFromParentUser", "addSharedAccountsFromParentUser");
        // listeners
        eq(thrown(() -> l.unregisterAccountListener(new String[] {OWN}, P)), "IllegalArgumentException: attempt to unregister wrong receiver", "unregister without register");
        l.registerAccountListener(null, P);
        l.registerAccountListener(new String[] {OWN}, P);
        l.registerAccountListener(new String[] {OWN}, P);
        eq(thrown(() -> l.registerAccountListener(null, "com.other")), "SecurityException: Package com.other does not belong to 10123", "registerAccountListener: package check");
        // ---- sessions without an authenticator ----
        Resp r = new Resp();
        l.addAccount(r, G, false, null, run("addAccount"));
        eq(r.last(), "error 1 bind failure", "addAccount(com.google): sync onError(1, bind failure)");
        eq(l.openSessions(), 0, "bind failure closes the session");
        eq(h.timeouts + "/" + h.cancels, "1/1", "the session's timeout is cancelled on close");
        eq(thrown(() -> l.addAccount(null, G, false, null, run("x"))), "IllegalArgumentException: response is null", "addAccount(null response)");
        eq(thrown(() -> l.addAccount(new Resp(), null, false, 0, run("x"))), "IllegalArgumentException: accountType cannot be null", "addAccountAsUser text");
        eq(thrown(() -> l.addAccount(new Resp(), G, false, 10, run("x"))), "SecurityException: User 0 trying to add account for 10", "addAccountAsUser other user");
        r = new Resp();
        l.getAuthToken(r, a("x", G), "t", false, false, P, false, run("getAuthToken"));
        eq(r.last(), "error 1 bind failure", "getAuthToken(com.google): bind failure");
        eq(thrown(() -> l.hasFeatures(new Resp(), a("x", G), new String[0], 0, P, run("x"))), "SecurityException: caller uid 10123 cannot access com.google accounts", "hasFeatures foreign: thrown, no callback");
        eq(thrown(() -> l.removeAccountAsUser(new Resp(), a("x", G), false, 0, run("x"))), "SecurityException: uid 10123 cannot remove accounts of type: com.google", "removeAccount foreign");
        eq(thrown(() -> l.removeAccountAsUser(new Resp(), a("x", G), false, 10, run("x"))), "SecurityException: User 0 tying remove account for 10", "removeAccount other user (AOSP typo)");
        eq(thrown(() -> l.editProperties(new Resp(), G, false, run("x"))), "SecurityException: uid 10123 cannot edit authenticator properites for account type: com.google", "editProperties foreign (AOSP typo)");
        r = new Resp();
        l.getAccountsByFeatures(r, G, new String[] {"f"}, P, (x, y, z) -> {});
        eq(r.last(), "result {accounts=[]}", "getAccountsByFeatures foreign: accounts []");
        r = new Resp();
        l.getAccountByTypeAndFeatures(r, G, new String[] {"f"}, P, (x, y, z) -> {});
        eq(r.events, List.of(), "getAccountByTypeAndFeatures with features, no authenticator: no callback ever");
        r = new Resp();
        l.getAccountByTypeAndFeatures(r, G, null, P, (x, y, z) -> {});
        eq(r.last(), "result {}", "getAccountByTypeAndFeatures no features, no accounts: empty bundle");
        r = new Resp();
        l.confirmCredentialsAsUser(r, a("x", G), false, 0, run("x"));
        eq(r.last(), "error 1 bind failure", "confirmCredentials foreign: bind failure");
        eq(thrown(() -> l.confirmCredentialsAsUser(null, null, false, 10, run("x"))), "SecurityException: User 0 trying to confirm account credentials for 10", "confirmCredentials: cross-user first");
        eq(thrown(() -> l.isCredentialsUpdateSuggested(new Resp(), a("x", G), "", run("x"))), "IllegalArgumentException: status token is empty", "isCredentialsUpdateSuggested empty token");
        eq(thrown(() -> l.startUpdateCredentialsSession(new Resp(), null, false, false, run("x"))), "IllegalArgumentException: account is null", "startUpdateCredentialsSession(null account)");
        eq(thrown(() -> l.startUpdateCredentialsSession(new Resp(), a("x", G), false, true, run("x"))), "NullPointerException: null", "startUpdateCredentialsSession(null options)");
        eq(thrown(() -> l.startAddAccountSession(new Resp(), null, false, run("x"))), "IllegalArgumentException: accountType cannot be null", "startAddAccountSession(null type)");
        eq(thrown(() -> l.finishSessionAsUser(new Resp(), true, false, 0, false, null, run("x"))), "IllegalArgumentException: sessionBundle is empty", "finishSession empty bundle");
        r = new Resp();
        l.finishSessionAsUser(r, false, false, 0, false, null, run("x"));
        eq(r.last(), "error 8 failed to decrypt session bundle", "finishSession forged bundle");
        r = new Resp();
        l.finishSessionAsUser(r, false, false, 0, true, "", run("x"));
        eq(r.last(), "error 7 accountType is empty", "finishSession empty type");
        eq(thrown(() -> l.finishSessionAsUser(new Resp(), false, false, 10, true, OWN, run("x"))), "SecurityException: User 0 trying to finish session for 10 without cross user permission", "finishSession other user");
        r = new Resp();
        l.getAuthToken(r, null, "t", false, false, P, false, run("x"));
        eq(r.last(), "error 7 account is null", "getAuthToken(null account): onError(7)");
        r = new Resp();
        l.getAuthToken(r, a("x", G), null, false, false, P, false, run("x"));
        eq(r.last(), "error 7 authTokenType is null", "getAuthToken(null type): onError(7)");
        eq(thrown(() -> l.getAuthToken(new Resp(), a("x", G), "t", false, false, null, true, run("x"))), "NullPointerException: null", "getAuthToken(null options): NPE");
        eq(thrown(() -> l.getAuthToken(new Resp(), a("x", G), "t", false, false, "com.other", false, run("x"))), "SecurityException: Uid 10123 is attempting to illegally masquerade as package com.other!", "getAuthToken masquerade");
        // ---- own authenticator ----
        h.own(false);
        eq(l.getAuthenticatorTypes(0).size(), 1, "own authenticator listed");
        AccountLogic.Acct u1 = a("alice", OWN);
        Map<String, String> ex = new HashMap<>(); ex.put("k1", "v1"); ex.put("drop", null);
        h.events.clear();
        eq(l.addAccountExplicitly(u1, "pw", ex, null, P), true, "add own account");
        eq(h.events, List.of("visible:com.example.app", "login"), "add: VISIBLE_ACCOUNTS_CHANGED to the registered package, then LOGIN_ACCOUNTS_CHANGED");
        eq(l.addAccountExplicitly(u1, "pw", null, null, P), false, "add again: false");
        eq(l.addAccountExplicitly(a("x".repeat(201), OWN), null, null, null, P), false, "name over 200: false");
        eq(l.addAccountExplicitly(a("b", OWN), "p".repeat(1000001), null, null, P), false, "password over 1,000,000: false");
        eq(l.addAccountExplicitly(a("bob", OWN), null, null, null, P), true, "second account");
        eq(names(l.getAccountsAsUser(OWN, 0, P)), List.of("alice", "bob"), "own accounts in insert order");
        eq(names(l.getAccountsAsUser(null, 0, P)), List.of("alice", "bob"), "getAccounts(): own types");
        eq(l.getAccountsAsUser(G, 0, P), List.of(), "com.google still empty");
        check(l.getAccountsAsUser(OWN, 0, P).get(0).accessId != null, "accounts carry an accessId");
        eq(l.getPassword(u1), "pw", "getPassword own");
        eq(l.getPassword(a("nobody", OWN)), null, "getPassword missing account: null");
        eq(l.getUserData(u1, "k1"), "v1", "extras stored as user data");
        eq(l.getUserData(u1, "drop"), null, "non-String extra dropped");
        l.setUserData(u1, "k2", "v2");
        eq(l.getUserData(u1, "k2"), "v2", "setUserData");
        l.setUserData(u1, "k2", null);
        eq(l.getUserData(u1, "k2"), null, "setUserData null removes");
        l.setUserData(a("nobody", OWN), "k", "v");
        eq(l.getUserData(a("nobody", OWN), "k"), null, "setUserData on a missing account: no-op");
        l.setAuthToken(u1, "t1", "tok1");
        l.setAuthToken(a("bob", OWN), "t1", "tok1");
        eq(l.peekAuthToken(u1, "t1"), "tok1", "setAuthToken / peekAuthToken");
        l.invalidateAuthToken(OWN, "tok1");
        eq(l.peekAuthToken(u1, "t1") + "/" + l.peekAuthToken(a("bob", OWN), "t1"), "null/null", "invalidateAuthToken: every account of the type");
        l.setAuthToken(u1, "t1", "tok2");
        h.events.clear();
        l.setPassword(u1, "pw2", false);
        eq(l.getPassword(u1) + "/" + l.peekAuthToken(u1, "t1"), "pw2/null", "setPassword stores and deletes the auth tokens");
        eq(h.events, List.of("visible:com.example.app", "login"), "setPassword: notifications");
        l.setPassword(u1, "ignored", true);
        eq(l.getPassword(u1), null, "clearPassword");
        h.events.clear();
        l.setUserData(u1, "k3", "v3");
        l.setAuthToken(u1, "t", "x");
        eq(h.events, List.of(), "setUserData / setAuthToken: no broadcast");
        h.now = 5000;
        eq(l.accountAuthenticated(u1), true, "accountAuthenticated: present");
        eq(l.accountAuthenticated(a("nobody", OWN)), false, "accountAuthenticated: missing");
        // visibility
        eq(l.getAccountVisibility(u1, P), 1, "own package: VISIBLE (authenticator uid match)");
        eq(l.getAccountVisibility(u1, "com.other"), 4, "other package, no permission: USER_MANAGED_NOT_VISIBLE");
        eq(l.getAccountVisibility(u1, "com.none"), 3, "uninstalled package: NOT_VISIBLE");
        eq(l.getAccountVisibility(u1, AccountLogic.KEY_LEGACY_VISIBLE), 2, "legacy-visible key default 2");
        eq(l.getAccountVisibility(u1, AccountLogic.KEY_LEGACY_NOT_VISIBLE), 4, "legacy-not-visible key default 4");
        h.targets.put("com.other", 25); h.pkgPerms.put("com.other", new HashSet<>(List.of(AccountLogic.GET_ACCOUNTS)));
        eq(l.getAccountVisibility(u1, "com.other"), 2, "pre-O package with GET_ACCOUNTS: USER_MANAGED_VISIBLE");
        h.targets.put("com.other", 34);
        eq(l.getAccountVisibility(u1, "com.other"), 4, "O+ with GET_ACCOUNTS only: not visible");
        h.pkgPerms.put("com.other", new HashSet<>(List.of(AccountLogic.READ_CONTACTS)));
        h.pkgPerms.put(P, new HashSet<>(List.of(AccountLogic.WRITE_CONTACTS)));
        eq(l.getAccountVisibility(u1, "com.other"), 2, "READ_CONTACTS + contacts authenticator: visible");
        h.pkgPerms.clear();
        eq(l.setAccountVisibility(u1, "com.none", 1), false, "setAccountVisibility uninstalled: false");
        eq(l.setAccountVisibility(a("nobody", OWN), "com.other", 1), false, "setAccountVisibility missing account: false");
        h.events.clear();
        eq(l.setAccountVisibility(u1, "com.other", 2), true, "setAccountVisibility other package");
        eq(l.getAccountVisibility(u1, "com.other"), 2, "stored visibility wins");
        eq(h.events.contains("login"), true, "visibility change: LOGIN_ACCOUNTS_CHANGED");
        h.events.clear();
        l.setAccountVisibility(u1, "com.other", 2);
        eq(h.events, List.of(), "same visibility again: no notification");
        eq(l.getPackagesAndVisibilityForAccount(u1), Map.of("com.other", 2), "getPackagesAndVisibilityForAccount");
        eq(l.getPackagesAndVisibilityForAccount(a("nobody", OWN)), Map.of(), "... missing account: empty");
        l.setAccountVisibility(u1, P, 3);
        eq(l.getAccountVisibility(u1, P), 1, "the authenticator cannot hide its accounts from itself");
        eq(names(l.getAccountsAsUser(OWN, 0, P)), List.of("alice", "bob"), "own accounts still listed");
        eq(l.getAccountsAndVisibilityForPackage("com.other", OWN).size(), 2, "getAccountsAndVisibilityForPackage own type");
        eq(l.getAccountsAndVisibilityForPackage("com.none", OWN).size(), 0, "... invisible package: empty");
        eq(names(l.getAccountsByTypeForPackage(OWN, "com.other", P)), List.of("alice", "bob"), "getAccountsByTypeForPackage includes managed-not-visible");
        eq(names(l.getAccountsByTypeForPackage(null, "com.other", P)), List.of("alice", "bob"), "getAccountsByTypeForPackage(null type): filtered for the caller itself (AMS:4697-4704)");
        // rename
        eq(thrown(() -> l.renameAccount(u1, null)), "IllegalArgumentException: the name must not be empty: null", "rename to null: Account constructor IAE");
        eq(thrown(() -> l.renameAccount(u1, "n".repeat(201))), "IllegalArgumentException: account name longer than 200", "rename over 200");
        eq(l.renameAccount(u1, "bob").name, "alice", "rename to a taken name: the original account");
        eq(l.renameAccount(a("nobody", OWN), "zz").name, "nobody", "rename a missing account: the original");
        h.removedReceivers.add(P);
        h.events.clear();
        AccountLogic.Acct u2 = l.renameAccount(u1, "alice2");
        eq(u2.name, "alice2", "rename");
        eq(l.getPreviousName(u2), "alice", "previous name kept");
        eq(l.getUserData(u2, "k1"), "v1", "user data moved with the rename");
        eq(names(l.getAccountsAsUser(OWN, 0, P)), List.of("bob", "alice2"), "renamed account re-inserted last (AMS cache)");
        check(h.events.contains("removed:com.example.app:alice"), "rename: ACCOUNT_REMOVED for the old name to visible receivers");
        // persistence
        AccountLogic l2 = new AccountLogic(h);
        eq(names(l2.getAccountsAsUser(OWN, 0, P)), List.of("bob", "alice2"), "persisted: accounts after restart");
        eq(l2.getUserData(u2, "k1") + "/" + l2.getPreviousName(u2) + "/" + l2.getAccountVisibility(u2, "com.other"), "v1/alice/2", "persisted: user data, previous name, visibility");
        h.saveOk = false;
        eq(l.addAccountExplicitly(a("carol", OWN), null, null, null, P), false, "a failed write: add returns false");
        eq(names(l.getAccountsAsUser(OWN, 0, P)), List.of("bob", "alice2"), "... and nothing was added");
        h.saveOk = true;
        h.stored = new byte[] {1, 2, 3};
        AccountLogic l3 = new AccountLogic(h);
        eq(l3.getAccountsAsUser(OWN, 0, P), List.of(), "unreadable store: starts empty");
        check(h.count("could not be read") == 1, "unreadable store logged");
        h.stored = null;
        // remove
        AccountLogic lr = new AccountLogic(h);
        h.own(false);
        lr.addAccountExplicitly(a("dave", OWN), null, null, null, P);
        h.events.clear();
        eq(lr.removeAccountExplicitly(a("dave", OWN)), true, "removeAccountExplicitly");
        eq(lr.removeAccountExplicitly(a("dave", OWN)), false, "remove again: false");
        check(h.events.contains("login") && h.events.contains("removed:com.example.app:dave"), "remove: LOGIN_ACCOUNTS_CHANGED and ACCOUNT_REMOVED");
        // limits
        for (int i = 0; i < 101; i++) check(lr.addAccountExplicitly(a("n" + i, OWN), null, null, null, P), "add #" + i);
        eq(lr.addAccountExplicitly(a("n101", OWN), null, null, null, P), false, "more than 100 accounts exist: false");
        lr.setUserData(a("n1", OWN), "small", "s".repeat(1000));
        eq(lr.getUserData(a("n1", OWN), "small") != null, true, "storage: small value stored");
        lr.setUserData(a("n1", OWN), "big", "b".repeat(300000));
        eq(lr.getUserData(a("n1", OWN), "big"), null, "storage: over the per-account share is blocked silently");
        // ---- own sessions ----
        h.stored = null;
        AccountLogic s = new AccountLogic(h);
        h.own(false);
        s.addAccountExplicitly(a("eve", OWN), null, null, null, P);
        calls.clear();
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        eq(s.openSessions(), 1, "own type: session open while binding");
        h.lastBound().connected("AUTH", "RESP");
        eq(calls, List.of("addAccount"), "connected: authenticator called");
        h.lastBound().onResult(new FakeResult().put("authAccount", "new").put("accountType", OWN).put("authtoken", "T"));
        eq(r.last(), "result {authAccount=new, accountType=" + OWN + "}", "addAccount result: auth token stripped");
        eq(s.openSessions(), 0, "session closed after the result");
        r = new Resp();
        s.addAccount(r, OWN, true, null, run("addAccount"));
        AccountLogic.Session ss = h.lastBound();
        ss.onResult(new FakeResult().put("intent", "I"));
        eq(r.last(), "result {intent=I}", "expectActivityLaunch + KEY_INTENT: delivered");
        eq(ss.isOpen(), true, "... and the session stays open");
        ss.onResult(new FakeResult().put("authAccount", "z").put("accountType", OWN));
        eq(ss.isOpen(), false, "final result closes it");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        ss = h.lastBound();
        FakeResult bad = new FakeResult().put("intent", "evil"); bad.keyIntentOk = false;
        ss.onResult(bad);
        eq(r.last(), "error 5 invalid intent in bundle returned", "KEY_INTENT refused: onError(5)");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        h.lastBound().onResult(new FakeResult().put("errorCode", 9).put("errorMessage", "bad auth"));
        eq(r.last(), "error 9 bad auth", "errorCode > 0: onError");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        h.lastBound().onResult(null);
        eq(r.last(), "error 5 null bundle returned", "null bundle: onError(5)");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        h.lastBound().onTimedOut();
        eq(r.last(), "error 1 timeout", "timeout: onError(1, timeout)");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        h.lastBound().disconnected();
        eq(r.last(), "error 1 disconnected", "disconnected: onError(1, disconnected)");
        r = new Resp();
        s.addAccount(r, OWN, false, null, failing());
        h.lastBound().connected("AUTH", "RESP");
        eq(r.last(), "error 1 remote exception", "RemoteException from the call: onError(1, remote exception)");
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        ss = h.lastBound();
        ss.onError(3, "net");
        ss.onResult(new FakeResult().put("x", "y"));
        eq(r.events, List.of("error 3 net"), "after onError nothing more is delivered");
        h.bindOk = false;
        r = new Resp();
        s.addAccount(r, OWN, false, null, run("addAccount"));
        eq(r.last(), "error 1 bind failure", "bindService failure: bind failure");
        h.bindOk = true;
        // getAuthToken
        AccountLogic.Acct eve = a("eve", OWN);
        s.setAuthToken(eve, "scope", "stored");
        r = new Resp();
        int nb = h.bound.size();
        s.getAuthToken(r, eve, "scope", false, false, P, false, run("getAuthToken"));
        eq(r.last(), "result {authtoken=stored, authAccount=eve, accountType=" + OWN + "}", "getAuthToken: stored token answered at once");
        eq(h.bound.size(), nb, "... without binding");
        r = new Resp();
        calls.clear();
        s.getAuthToken(r, eve, "fresh", false, false, P, false, run("getAuthToken"));
        h.lastBound().connected("A", "R");
        eq(calls, List.of("getAuthToken"), "no stored token: authenticator asked");
        h.lastBound().onResult(new FakeResult().put("authtoken", "NEW").put("authAccount", "eve").put("accountType", OWN));
        eq(r.last(), "result {authtoken=NEW, authAccount=eve, accountType=" + OWN + "}", "token delivered (not stripped)");
        eq(s.peekAuthToken(eve, "fresh"), "NEW", "token saved");
        r = new Resp();
        s.getAuthToken(r, eve, "other", false, false, P, false, run("getAuthToken"));
        h.lastBound().onResult(new FakeResult().put("authtoken", "X").put("authAccount", "eve").put("accountType", "wrong"));
        eq(r.last(), "error 5 incorrect account type", "token for another type refused");
        r = new Resp();
        s.getAuthToken(r, eve, "other", false, false, P, false, run("getAuthToken"));
        h.lastBound().onResult(new FakeResult().put("authtoken", "X").put("accountType", OWN));
        eq(r.last(), "error 5 the type and name should not be empty", "token without name refused");
        h.log.clear();
        r = new Resp();
        s.getAuthToken(r, eve, "other", true, false, P, false, run("getAuthToken"));
        h.lastBound().onResult(new FakeResult().put("intent", "I"));
        eq(h.count("sign-in required"), 1, "notifyOnAuthFailure intent: [PARTIAL] no notification");
        // custom tokens
        Fake hc = new Fake(); hc.own(true); hc.now = h.now;
        AccountLogic c = new AccountLogic(hc);
        c.addAccountExplicitly(a("cat", OWN), null, null, null, P);
        r = new Resp();
        c.getAuthToken(r, a("cat", OWN), "s", false, false, P, false, run("getAuthToken"));
        hc.lastBound().onResult(new FakeResult().put("authtoken", "CT").put("authAccount", "cat").put("accountType", OWN).put("android.accounts.expiry", 9000L));
        eq(c.peekAuthToken(a("cat", OWN), "s"), null, "customTokens: not saved to the store");
        r = new Resp();
        nb = hc.bound.size();
        c.getAuthToken(r, a("cat", OWN), "s", false, false, P, false, run("getAuthToken"));
        eq(r.last(), "result {authtoken=CT, android.accounts.expiry=9000, authAccount=cat, accountType=" + OWN + "}", "customTokens: cached token with expiry");
        eq(hc.bound.size(), nb, "... without binding");
        hc.now = 9000;
        r = new Resp();
        c.getAuthToken(r, a("cat", OWN), "s", false, false, P, false, run("getAuthToken"));
        eq(hc.bound.size(), nb + 1, "expired cached token: authenticator asked again");
        h.own(false);
        // hasFeatures
        r = new Resp();
        s.hasFeatures(r, eve, new String[] {"f"}, 0, P, run("hasFeatures"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", true).put("extra", "x"));
        eq(r.last(), "result {booleanResult=true}", "hasFeatures: only booleanResult");
        r = new Resp();
        s.hasFeatures(r, eve, new String[] {"f"}, 0, P, run("hasFeatures"));
        h.lastBound().onResult(null);
        eq(r.last(), "error 5 null bundle", "hasFeatures null bundle");
        eq(thrown(() -> s.hasFeatures(new Resp(), eve, null, 0, P, run("x"))), "IllegalArgumentException: features cannot be null", "hasFeatures(null features)");
        // removeAccountAsUser
        s.addAccountExplicitly(a("rm", OWN), null, null, null, P);
        r = new Resp();
        s.removeAccountAsUser(r, a("rm", OWN), false, 0, run("getAccountRemovalAllowed"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", true));
        eq(r.events, List.of("result {booleanResult=true}"), "removeAccount allowed: one result");
        check(!names(s.getAccountsAsUser(OWN, 0, P)).contains("rm"), "... account removed");
        s.addAccountExplicitly(a("keep", OWN), null, null, null, P);
        r = new Resp();
        s.removeAccountAsUser(r, a("keep", OWN), false, 0, run("x"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", false));
        check(names(s.getAccountsAsUser(OWN, 0, P)).contains("keep"), "removal not allowed: kept");
        // features queries
        r = new Resp();
        s.getAccountsByFeatures(r, OWN, null, P, (x, y, z) -> {});
        eq(r.last(), "result {accounts=[eve, keep]}", "getAccountsByFeatures no features: own accounts");
        r = new Resp();
        List<String> asked = new ArrayList<>();
        s.getAccountsByFeatures(r, OWN, new String[] {"f"}, P, (x, y, acct) -> asked.add(acct.name));
        AccountLogic.Session fs = h.lastBound();
        fs.connected("A", "R");
        fs.onResult(new FakeResult().put("booleanResult", false));
        fs.onResult(new FakeResult().put("booleanResult", true));
        eq(asked, List.of("eve", "keep"), "features: hasFeatures per account in order");
        eq(r.last(), "result {accounts=[keep]}", "features: accounts that have them");
        r = new Resp();
        s.getAccountByTypeAndFeatures(r, OWN, null, P, (x, y, z) -> {});
        eq(r.last(), "error 4 canceled", "two accounts: the chooser is dismissed (canceled)");
        eq(h.count("ChooseAccountActivity"), 1, "chooser [PARTIAL]");
        AccountLogic single = new AccountLogic(new Fake() {{ own(false); }});
        single.addAccountExplicitly(a("solo", OWN), null, null, null, P);
        r = new Resp();
        single.getAccountByTypeAndFeatures(r, OWN, null, P, (x, y, z) -> {});
        eq(r.last(), "result {authAccount=solo, accountType=" + OWN + "}", "one account: name and type");
        // confirm / update / suggested / edit
        h.now = 7000;
        r = new Resp();
        s.confirmCredentialsAsUser(r, eve, false, 0, run("confirmCredentials"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", true));
        eq(r.last(), "result {booleanResult=true, lastAuthenticatedTime=7000}", "confirmCredentials: time updated and returned");
        r = new Resp();
        s.confirmCredentialsAsUser(r, a("ghost", OWN), false, 0, run("confirmCredentials"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", true));
        eq(r.last(), "result {booleanResult=true, lastAuthenticatedTime=-1}", "confirmCredentials missing account: -1");
        r = new Resp();
        s.updateCredentials(r, eve, false, run("updateCredentials"));
        h.lastBound().onResult(new FakeResult().put("authAccount", "eve").put("accountType", OWN).put("authtoken", "S"));
        eq(r.last(), "result {authAccount=eve, accountType=" + OWN + "}", "updateCredentials: token stripped");
        r = new Resp();
        s.isCredentialsUpdateSuggested(r, eve, "tok", run("x"));
        h.lastBound().onResult(new FakeResult().put("x", 1));
        eq(r.last(), "error 5 no result in response", "isCredentialsUpdateSuggested without booleanResult");
        r = new Resp();
        s.isCredentialsUpdateSuggested(r, eve, "tok", run("x"));
        h.lastBound().onResult(new FakeResult().put("booleanResult", true).put("y", 2));
        eq(r.last(), "result {booleanResult=true}", "isCredentialsUpdateSuggested: booleanResult only");
        r = new Resp();
        s.editProperties(r, OWN, false, run("editProperties"));
        eq(h.lastBound().accountType(), OWN, "editProperties own type binds");
        // session bundles
        r = new Resp();
        s.startAddAccountSession(r, OWN, false, run("startAddAccountSession"));
        FakeResult sr = new FakeResult().put("accountSessionBundle", "plain").put("password", "pw").put("authtoken", "t").put("ok", 1);
        h.lastBound().onResult(sr);
        eq(r.last(), "result {accountSessionBundle=sealed:" + OWN + ", ok=1}", "startAddAccountSession: password and token dropped, bundle sealed");
        r = new Resp();
        s.startAddAccountSession(r, OWN, false, run("x"));
        FakeResult sf = new FakeResult().put("accountSessionBundle", "plain"); sf.sealOk = false;
        h.lastBound().onResult(sf);
        eq(r.last(), "error 5 failed to encrypt session bundle", "seal failure");
        r = new Resp();
        s.finishSessionAsUser(r, false, false, 0, true, OWN, run("finishSession"));
        eq(h.lastBound().accountType(), OWN, "finishSession with a sealed bundle binds");
        // partials
        Fake h2 = new Fake(); h2.own(false); AccountLogic l4 = new AccountLogic(h2);
        l4.getAccountsAsUser(null, 0, P); l4.getAccountsAsUser(null, 0, P);
        l4.addAccountExplicitly(a("p1", OWN), null, null, null, P); l4.addAccountExplicitly(a("p2", OWN), null, null, null, P);
        eq(h2.count("own store"), 1, "store [PARTIAL] once");
        eq(h2.count("registered receivers only"), 1, "broadcast [PARTIAL] once");
        // ---- type rules with an authenticator of another uid; accounts of a type that lost its authenticator ----
        Fake h3 = new Fake(); h3.own(false);
        h3.auths.add(new AccountLogic.Authenticator("com.shared", "com.other", 10200, false, null));
        AccountLogic l5 = new AccountLogic(h3);
        eq(thrown(() -> l5.getPassword(a("x", "com.shared"))), "SecurityException: uid 10123 cannot get secrets for accounts of type: com.shared", "another uid's type: visible but not managed");
        eq(thrown(() -> l5.getAccountsAsUser("com.shared", 0, P)), "none", "... its accounts may be listed (visible type)");
        eq(thrown(() -> l5.hasFeatures(new Resp(), a("x", "com.shared"), new String[0], 0, P, run("x"))), "none", "... hasFeatures allowed on a visible type");
        l5.addAccountExplicitly(a("kept", OWN), null, null, null, P);
        h3.auths.clear();
        AccountLogic l6 = new AccountLogic(h3);
        eq(l6.getAccountsAsUser(OWN, 0, P), List.of(), "authenticator gone: its accounts are not listed");
        eq(l6.getAccountsAsUser(null, 0, P), List.of(), "... nor by getAccounts()");
        h3.own(false);
        eq(names(new AccountLogic(h3).getAccountsAsUser(OWN, 0, P)), List.of("kept"), "... and kept: AMS purges only when the uid is gone (AMS:1258-1296)");
        Fake h5 = new Fake(); h5.own(false);
        h5.auths.add(new AccountLogic.Authenticator("com.second", P, 10123, false, null));
        AccountLogic l8 = new AccountLogic(h5);
        l8.addAccountExplicitly(a("sec", "com.second"), null, null, null, P);
        l8.setAccountVisibility(a("sec", "com.second"), P, 1);   // stored VISIBLE: only the type check hides it below
        h5.own(false);
        eq(new AccountLogic(h5).getAccountsAsUser("com.second", 0, P), List.of(), "one of two types loses its authenticator: that type lists nothing");
        // a listener package of another uid that cannot see the account is not notified
        Fake h4 = new Fake(); h4.own(false);
        AccountLogic l7 = new AccountLogic(h4);
        h4.uid = 10200; l7.registerAccountListener(null, "com.other"); h4.uid = 10123;
        l7.registerAccountListener(null, P);
        h4.events.clear();
        l7.addAccountExplicitly(a("q", OWN), null, null, null, P);
        eq(h4.events, List.of("visible:com.example.app", "login"), "VISIBLE_ACCOUNTS_CHANGED only to packages that can see the account");
        // ---- #79 review: data safety, processes sharing the store, reviewer mutants ----
        Fake ds = new Fake(); ds.own(false);
        AccountLogic d1 = new AccountLogic(ds);
        d1.addAccountExplicitly(a("u", OWN), "pw", null, null, P);
        d1.setAuthToken(a("u", OWN), "t", "T");
        check(!ds.events.contains("save-without-lock"), "every write holds the store lock");
        byte[] good = ds.stored;
        ds.saveOk = false;
        d1.setPassword(a("u", OWN), "new", false);
        eq(d1.getPassword(a("u", OWN)) + "/" + d1.peekAuthToken(a("u", OWN), "t"), "pw/T", "setPassword with a failed write: password and tokens unchanged");
        d1.invalidateAuthToken(OWN, "T");
        eq(d1.peekAuthToken(a("u", OWN), "t"), "T", "invalidateAuthToken with a failed write: token kept");
        ds.saveOk = true;
        ds.stored = new byte[0];
        AccountLogic d2 = new AccountLogic(ds);
        eq(d2.getAccountsAsUser(OWN, 0, P), List.of(), "unreadable store: nothing listed");
        int savesBefore = ds.saves;
        eq(d2.addAccountExplicitly(a("v", OWN), null, null, null, P), false, "unreadable store: writes refused");
        eq(ds.saves + "/" + ds.stored.length, savesBefore + "/0", "... and the file is kept as it is");
        byte[] trunc = java.util.Arrays.copyOf(good, good.length - 3);
        ds.stored = trunc;
        AccountLogic d3 = new AccountLogic(ds);
        eq(d3.getAccountsAsUser(OWN, 0, P), List.of(), "truncated store: no partial accounts kept");
        check(ds.stored == trunc, "truncated store not overwritten");
        ds.stored = null;
        AccountLogic d4 = new AccountLogic(ds);
        eq(d4.addAccountExplicitly(a("w", OWN), null, null, null, P), true, "a missing store is empty and writable");
        // two processes of the app on one store
        AccountLogic pa = new AccountLogic(ds), pb = new AccountLogic(ds);
        eq(names(pb.getAccountsAsUser(OWN, 0, P)), List.of("w"), "process B reads the store");
        pa.addAccountExplicitly(a("x", OWN), null, null, null, P);
        eq(names(pb.getAccountsAsUser(OWN, 0, P)), List.of("w", "x"), "process B sees process A's write (reload)");
        pb.addAccountExplicitly(a("y", OWN), null, null, null, P);
        eq(names(pa.getAccountsAsUser(OWN, 0, P)), List.of("w", "x", "y"), "process A sees B's write; nothing lost");
        pa.setUserData(a("y", OWN), "k", "v");
        pb.setUserData(a("x", OWN), "k", "v2");
        eq(pa.getUserData(a("x", OWN), "k") + "/" + pb.getUserData(a("y", OWN), "k"), "v2/v", "interleaved writes both kept");
        check(ds.count("another process of this app changed the account store") >= 1, "cross-process reload [PARTIAL]");
        byte[] three = ds.stored;
        ds.stored = java.util.Arrays.copyOf(three, three.length - 3);
        eq(new AccountLogic(ds).getAccountsAsUser(OWN, 0, P), List.of(), "store truncated inside its last account: the accounts read before it are not kept either");
        ds.stored = three;
        // #79 RETURN: the lock spans reload..save and is always released; accessIds survive a reload; own writes
        // do not look like another process's; a broken store resets when the file changes; rollbacks
        Fake g = new Fake(); g.own(false);
        AccountLogic ga = new AccountLogic(g), gb = new AccountLogic(g);
        ga.addAccountExplicitly(a("p", OWN), null, null, null, P);
        g.seq.clear();
        ga.setUserData(a("p", OWN), "k", "v");
        int lk = g.seq.lastIndexOf("lock"), sv = g.seq.lastIndexOf("save");
        check(lk >= 0 && sv > lk && g.seq.subList(lk, sv).contains("genL"), "a write re-reads the store under the lock, before it saves: " + g.seq);
        eq(g.lockHeld + "/" + g.seq.get(g.seq.size() - 1), "false/unlock", "the lock is released after the write");
        g.saveOk = false;
        ga.setUserData(a("p", OWN), "k", "w");
        eq(g.lockHeld, false, "the lock is released after a failed write too");
        g.saveOk = true;
        String idB = gb.getAccountsAsUser(OWN, 0, P).get(0).accessId;
        ga.setUserData(a("p", OWN), "k2", "v2");
        eq(gb.getAccountsAsUser(OWN, 0, P).get(0).accessId, idB, "accessId kept across a reload");
        Fake g1 = new Fake(); g1.own(false);
        AccountLogic solo = new AccountLogic(g1);
        solo.addAccountExplicitly(a("s1", OWN), null, null, null, P);
        int loadsAfterWrite = g1.loads;
        solo.getAccountsAsUser(OWN, 0, P);
        solo.setUserData(a("s1", OWN), "k", "v");
        solo.getUserData(a("s1", OWN), "k");
        eq(g1.loads, loadsAfterWrite, "a process's own writes do not make it reload");
        eq(g1.count("another process of this app"), 0, "... nor report another process");
        Fake g2 = new Fake(); g2.own(false);
        new AccountLogic(g2).addAccountExplicitly(a("valid", OWN), null, null, null, P);
        byte[] valid = g2.stored;
        g2.stored = new byte[0];
        AccountLogic broken = new AccountLogic(g2);
        eq(broken.addAccountExplicitly(a("no", OWN), null, null, null, P), false, "broken store: writes refused");
        g2.stored = valid;   // another process (or the user) put a valid store back: a new generation
        eq(names(broken.getAccountsAsUser(OWN, 0, P)), List.of("valid"), "broken state resets when the file changes");
        eq(broken.addAccountExplicitly(a("yes", OWN), null, null, null, P), true, "... and writes work again");
        Fake g3 = new Fake(); g3.own(false);
        AccountLogic inv = new AccountLogic(g3);
        inv.addAccountExplicitly(a("i1", OWN), null, null, null, P);
        inv.addAccountExplicitly(a("i2", OWN), null, null, null, P);
        inv.setAuthToken(a("i1", OWN), "t", "SAME");
        inv.setAuthToken(a("i2", OWN), "t", "SAME");
        g3.saveOk = false;
        inv.invalidateAuthToken(OWN, "SAME");
        eq(inv.peekAuthToken(a("i1", OWN), "t") + "/" + inv.peekAuthToken(a("i2", OWN), "t"), "SAME/SAME", "invalidate with a failed write: every account's token restored");
        AccountLogic.Acct ren = inv.renameAccount(a("i1", OWN), "i1new");
        eq(ren.name + "/" + names(inv.getAccountsAsUser(OWN, 0, P)) + "/" + inv.getPreviousName(a("i1", OWN)), "i1/[i1, i2]/null", "rename with a failed write: nothing renamed");
        g3.saveOk = true;
        g3.genThrows = true;
        eq(thrown(() -> inv.setUserData(a("i2", OWN), "k", "v")), "IllegalStateException: stat failed", "a reload that throws propagates");
        eq(g3.lockHeld, false, "... and the store lock is released");
        g3.genThrows = false;
        // #79 follow-up: fail closed without the lock; one writer at a time; R3 / R5 / R9
        Fake fc = new Fake(); fc.own(false);
        AccountLogic fa = new AccountLogic(fc);
        fa.addAccountExplicitly(a("f1", OWN), null, null, null, P);
        byte[] before = fc.stored;
        fc.lockUnavailable = true;
        eq(fa.addAccountExplicitly(a("f2", OWN), null, null, null, P), false, "no store lock (null token): write refused");
        fa.setUserData(a("f1", OWN), "k", "v");
        eq(fa.getUserData(a("f1", OWN), "k") + "/" + names(fa.getAccountsAsUser(OWN, 0, P)), "null/[f1]", "... rolled back in memory");
        check(fc.stored == before, "... and the file is untouched");
        eq(fc.count("store lock is unavailable"), 1, "... and logged once (two refused writes)");
        fc.lockUnavailable = false;
        fc.tryLock = true;
        AccountLogic fb = new AccountLogic(fc);
        final boolean[] bResult = {true};
        fc.duringSave = () -> bResult[0] = fb.addAccountExplicitly(a("fromB", OWN), null, null, null, P);
        eq(fa.addAccountExplicitly(a("fromA", OWN), null, null, null, P), true, "writer A holds the lock and saves");
        eq(bResult[0], false, "writer B, during A's save, does not get the lock: refused");
        eq(names(new AccountLogic(fc).getAccountsAsUser(OWN, 0, P)), List.of("f1", "fromA"), "only A's write is stored; nothing diverges");
        eq(names(fb.getAccountsAsUser(OWN, 0, P)), List.of("f1", "fromA"), "B reloads A's store; its refused write left nothing");
        eq(fb.addAccountExplicitly(a("fromB", OWN), null, null, null, P), true, "B succeeds once the lock is free");
        fc.tryLock = false;
        // R3: a format-1 store (no generation) still loads
        java.io.ByteArrayOutputStream v1 = new java.io.ByteArrayOutputStream();
        java.io.DataOutputStream o = new java.io.DataOutputStream(v1);
        o.writeInt(1); o.writeInt(1);
        for (String str : new String[] {"old", OWN}) { byte[] bb = str.getBytes("UTF-8"); o.writeInt(bb.length); o.write(bb); }
        o.writeInt(-1); o.writeInt(-1); o.writeLong(5L); o.writeInt(0); o.writeInt(0); o.writeInt(0); o.flush();
        Fake f1 = new Fake(); f1.own(false); f1.stored = v1.toByteArray();
        AccountLogic l1 = new AccountLogic(f1);
        eq(names(l1.getAccountsAsUser(OWN, 0, P)), List.of("old"), "format-1 store loads");
        eq(l1.addAccountExplicitly(a("new", OWN), null, null, null, P), true, "... and is rewritten as format 2");
        eq(java.nio.ByteBuffer.wrap(f1.stored).getInt() + "/" + java.nio.ByteBuffer.wrap(f1.stored).getLong(4), "2/1", "format 2, generation 0 + 1");
        // R5: a failed save does not advance the generation: another process's next write is seen
        Fake f5 = new Fake(); f5.own(false);
        AccountLogic p5a = new AccountLogic(f5), p5b = new AccountLogic(f5);
        p5a.addAccountExplicitly(a("base", OWN), null, null, null, P);
        p5b.getAccountsAsUser(OWN, 0, P);
        f5.saveOk = false;
        p5a.addAccountExplicitly(a("lost", OWN), null, null, null, P);
        f5.saveOk = true;
        p5b.addAccountExplicitly(a("fromB", OWN), null, null, null, P);
        eq(names(p5a.getAccountsAsUser(OWN, 0, P)), List.of("base", "fromB"), "after a failed save, the other process's write is reloaded");
        // a save that reports failure although the file changed (renamed, not verified): memory follows the disk
        Fake fu = new Fake(); fu.own(false);
        AccountLogic pu = new AccountLogic(fu);
        pu.addAccountExplicitly(a("u0", OWN), null, null, null, P);
        fu.storedButUnverified = true;
        eq(pu.addAccountExplicitly(a("u1", OWN), null, null, null, P), false, "unverified save: the write reports failure");
        fu.storedButUnverified = false;
        eq(names(pu.getAccountsAsUser(OWN, 0, P)), List.of("u0", "u1"), "... and the next read shows what the file holds (new generation -> reload)");
        eq(fu.count("renamed into place but its read-back did not verify"), 1, "... said as this process's unverified write [PARTIAL]");
        eq(fu.count("another process of this app"), 0, "... not as another process's write");
        pu.addAccountExplicitly(a("u2", OWN), null, null, null, P);
        fu.storedButUnverified = true;
        pu.addAccountExplicitly(a("u3", OWN), null, null, null, P);
        fu.storedButUnverified = false;
        pu.getAccountsAsUser(OWN, 0, P);
        eq(fu.count("renamed into place but its read-back did not verify"), 1, "... logged once");
        eq(fu.count("another process of this app"), 0, "... and a second one is not another process's either");
        Fake fv = new Fake(); fv.own(false);
        AccountLogic pv = new AccountLogic(fv);
        pv.addAccountExplicitly(a("v0", OWN), null, null, null, P);
        fv.saveOk = false;
        eq(pv.addAccountExplicitly(a("v1", OWN), null, null, null, P), false, "save fails before the rename: failure");
        fv.saveOk = true;
        eq(names(pv.getAccountsAsUser(OWN, 0, P)), List.of("v0"), "... the file and memory unchanged");
        eq(fv.count("renamed into place"), 0, "... not reported as an unverified rename");
        AccountLogic pw = new AccountLogic(fv);
        pw.addAccountExplicitly(a("w0", OWN), null, null, null, P);
        eq(names(pv.getAccountsAsUser(OWN, 0, P)), List.of("v0", "w0"), "another process's write after a failed one: read");
        eq(fv.count("another process of this app"), 1, "... and reported as another process's");
        // R9: a process that started with no store reloads when another creates it
        Fake f9 = new Fake(); f9.own(false);
        AccountLogic p9a = new AccountLogic(f9), p9b = new AccountLogic(f9);
        eq(p9b.getAccountsAsUser(OWN, 0, P), List.of(), "no store yet");
        p9a.addAccountExplicitly(a("first", OWN), null, null, null, P);
        eq(names(p9b.getAccountsAsUser(OWN, 0, P)), List.of("first"), "the store another process created is read");
        // R4: a caller without the grant on a type that has an authenticator
        h3.auths.add(new AccountLogic.Authenticator("com.shared", "com.other", 10200, false, null));
        Resp gr = new Resp();
        l5.getAuthToken(gr, a("x", "com.shared"), "t", false, false, P, false, run("x"));
        eq(gr.last(), "error 4 canceled", "no grant, authenticator present: answered as the dismissed grant screen");
        eq(h3.count("GrantCredentialsPermissionActivity"), 1, "grant screen [PARTIAL]");
        // R8: a registered listener package that is no longer installed is not notified
        Fake h6 = new Fake(); h6.own(false); h6.pkgs.put("com.gone", 10123);
        AccountLogic l9 = new AccountLogic(h6);
        l9.registerAccountListener(null, "com.gone");
        h6.pkgs.remove("com.gone");
        h6.events.clear();
        l9.addAccountExplicitly(a("g", OWN), null, null, null, P);
        check(!h6.events.contains("visible:com.gone"), "an uninstalled package resolves NOT_VISIBLE, not notified");
        // R9: removal answered with a KEY_INTENT does not remove
        Fake h7 = new Fake(); h7.own(false);
        AccountLogic l10 = new AccountLogic(h7);
        l10.addAccountExplicitly(a("stay", OWN), null, null, null, P);
        Resp rr = new Resp();
        l10.removeAccountAsUser(rr, a("stay", OWN), false, 0, run("x"));
        h7.lastBound().onResult(new FakeResult().put("booleanResult", true).put("intent", "I"));
        eq(names(l10.getAccountsAsUser(OWN, 0, P)), List.of("stay"), "remove with KEY_INTENT: not removed");
        eq(rr.last(), "result {booleanResult=true, intent=I}", "... the result goes through Session.onResult");
        // R13: a refused KEY_INTENT wins over an error code in a start-session result
        Resp sr2 = new Resp();
        l10.startAddAccountSession(sr2, OWN, true, run("x"));
        FakeResult bi = new FakeResult().put("intent", "evil").put("errorCode", 9).put("errorMessage", "m"); bi.keyIntentOk = false;
        h7.lastBound().onResult(bi);
        eq(sr2.last(), "error 5 invalid intent in bundle returned", "start session: KEY_INTENT checked first");
        // ---- AccountServiceCall ----
        final String AM = "android.permission.ACCOUNT_MANAGER";
        eq(AccountServiceCall.consume(AM), false, "outside a marked call (checkSelfPermission): denied");
        final boolean[] got = new boolean[6];
        AccountServiceCall.run(() -> {
            got[0] = AccountServiceCall.consume("android.permission.ACCOUNT_MANAGER_X");
            got[1] = AccountServiceCall.consume(AM);
            got[2] = AccountServiceCall.consume(AM);
            Thread t = new Thread(() -> got[3] = AccountServiceCall.consume(AM));
            t.start(); t.join();
        });
        eq(got[0], false, "marked call: another permission denied");
        eq(got[1], true, "marked call: the helper's ACCOUNT_MANAGER check granted");
        eq(got[2], false, "one-shot: a later check (checkSelfPermission in the authenticator) denied");
        eq(got[3], false, "another thread: denied");
        eq(AccountServiceCall.consume(AM), false, "after the call (finally): denied");
        AccountServiceCall.run(() -> {
            AccountServiceCall.run(() -> got[4] = AccountServiceCall.consume(AM));
            got[5] = AccountServiceCall.consume(AM);
        });
        eq(got[4] + "/" + got[5], "true/true", "nested call: the outer grant restored");
        eq(thrown(() -> AccountServiceCall.run(() -> { throw new IllegalStateException("boom"); })), "IllegalStateException: boom", "exception propagates");
        eq(AccountServiceCall.consume(AM), false, "... and the mark is cleared");
        AccountServiceCall.run(() -> {
            AccountServiceCall.run(() -> { });
            got[5] = AccountServiceCall.consume(AM);
        });
        eq(got[5], true, "inner call without a check leaves the outer grant");
        AccountServiceCall.run(() -> {
            got[4] = AccountServiceCall.consume(AM);
            AccountServiceCall.run(() -> { });
            got[5] = AccountServiceCall.consume(AM);
        });
        eq(got[4] + "/" + got[5], "true/false", "one-shot survives a nested call: a consumed outer grant stays consumed");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

STORE_TEST = r'''
package adapter.account;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

/** AccountStoreFile on a real temp directory; a second JVM holds the lock for the cross-process cases. */
public class AccountStoreFileTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  store file: " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }

    static class Ops implements AccountStoreFile.Ops {
        List<String> seq = new ArrayList<>(), log = new ArrayList<>();
        boolean renameFails, fsyncFails; Runnable afterRename;
        public void rename(String from, String to) throws IOException {
            seq.add("rename " + new File(from).getName() + " -> " + new File(to).getName());
            if (renameFails) throw new IOException("rename failed: EIO");
            Files.move(Paths.get(from), Paths.get(to), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            if (afterRename != null) afterRename.run();
        }
        public void fsyncDir(File dir) throws IOException {
            seq.add("fsync " + dir.getName());
            if (fsyncFails) throw new IOException("fsync failed: EIO");
        }
        public void warn(String m) { log.add("W " + m); }
        public void error(String m) { log.add("E " + m); }
        int count(String s) { int c = 0; for (String l : log) if (l.contains(s)) c++; return c; }
    }

    static byte[] header(int version, long gen) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        DataOutputStream o = new DataOutputStream(b); o.writeInt(version); o.writeLong(gen); o.writeInt(0); o.flush();
        return b.toByteArray();
    }

    static File fresh(String name) throws IOException {
        File d = Files.createTempDirectory("acct-" + name).toFile(); d.deleteOnExit(); return d;
    }

    static Set<String> names(File d) { return new TreeSet<>(Arrays.asList(d.list())); }

    /** lockStore on a daemon thread, given up after LOCK_WAIT_MS + 5 s (a lock that never returns fails, never hangs). */
    static Object bounded(AccountStoreFile s) throws Exception {
        FutureTask<Object> f = new FutureTask<>(s::lockStore);
        Thread t = new Thread(f); t.setDaemon(true); t.start();
        try { return f.get(AccountStoreFile.LOCK_WAIT_MS + 5000, TimeUnit.MILLISECONDS); }
        catch (TimeoutException e) { check(false, "lockStore never returned"); return "hung"; }
    }

    public static void main(String[] a) throws Exception {
        if (a.length > 0 && a[0].equals("hold")) { hold(new File(a[1])); return; }
        if (a.length > 0 && a[0].equals("probe")) { probeChild(new File(a[1])); return; }
        File d = fresh("load");
        Ops ops = new Ops();
        AccountStoreFile s = new AccountStoreFile(d, 4242, ops);
        File store = new File(d, "oh_accounts.db");

        // load / storeGeneration
        File other = new File(d, "oh_accounts.db.new-777");
        Files.write(other.toPath(), new byte[] {1});   // another process's write in progress
        eq(s.load(), null, "load: no store -> null (an empty, writable store)");
        check(other.exists(), "load (no lock held): another writer's temp is not swept");
        other.delete();
        eq(s.storeGeneration(), -1L, "generation: no store -> -1");
        Files.write(store.toPath(), header(AccountLogic.STORE_VERSION, 7));
        eq(Arrays.toString(s.load()), Arrays.toString(header(AccountLogic.STORE_VERSION, 7)), "load: the file's bytes");
        eq(s.storeGeneration(), 7L, "generation: from the header");
        Files.write(store.toPath(), header(AccountLogic.STORE_VERSION_1, 99));
        eq(s.storeGeneration(), 0L, "generation: a format-1 store is generation 0");
        Files.write(store.toPath(), new byte[] {0, 0, 0, 9, 1, 2, 3, 4, 5, 6, 7, 8});
        eq(s.storeGeneration(), AccountLogic.STAMP_UNREADABLE, "generation: unknown version -> unreadable");
        Files.write(store.toPath(), new byte[] {0, 0});
        eq(s.storeGeneration(), AccountLogic.STAMP_UNREADABLE, "generation: truncated header -> unreadable");
        store.delete();
        store.mkdir();
        byte[] dirLoad = s.load();
        check(dirLoad != null && dirLoad.length == 0, "load: a store that exists but cannot be read -> empty array, not null");
        eq(ops.count("store unreadable"), 1, "load: unreadable store reported");
        store.delete();

        // save: the happy path, the sweep
        File d2 = fresh("save");
        Ops o2 = new Ops();
        AccountStoreFile s2 = new AccountStoreFile(d2, 4242, o2);
        File st2 = new File(d2, "oh_accounts.db");
        byte[] old = header(AccountLogic.STORE_VERSION, 3), neu = header(AccountLogic.STORE_VERSION, 4);
        Files.write(st2.toPath(), old);
        Files.write(new File(d2, "oh_accounts.db.new-999").toPath(), new byte[] {1});   // a dead writer's temp
        Files.write(new File(d2, "oh_accounts.lock").toPath(), new byte[0]);
        Files.write(new File(d2, "oh_accounts.db.bak").toPath(), new byte[] {2});
        eq(s2.save(neu), true, "save: true when the file then holds the bytes");
        eq(Arrays.toString(Files.readAllBytes(st2.toPath())), Arrays.toString(neu), "save: the store holds the new bytes");
        eq(o2.seq, List.of("rename oh_accounts.db.new-4242 -> oh_accounts.db", "fsync " + d2.getName()),
           "save: per-process temp renamed over the store, then the directory fsynced");
        eq(names(d2), new TreeSet<>(List.of("oh_accounts.db", "oh_accounts.db.bak", "oh_accounts.lock")),
           "save: the dead writer's temp swept; the lock file and other names kept; no temp left");

        // save: rename fails -> the old store is intact (the sweep never touches the store itself)
        Files.write(new File(d2, "oh_accounts.db.new-1001").toPath(), new byte[] {1});
        o2.seq.clear(); o2.renameFails = true;
        eq(s2.save(old), false, "save, rename fails: false");
        check(st2.isFile(), "save, rename fails: the store still exists");
        eq(st2.isFile() ? Arrays.toString(Files.readAllBytes(st2.toPath())) : "gone", Arrays.toString(neu),
           "save, rename fails: the store keeps its previous bytes");
        eq(names(d2), new TreeSet<>(List.of("oh_accounts.db", "oh_accounts.db.bak", "oh_accounts.lock")),
           "save, rename fails: own temp removed, stale temp swept");
        eq(o2.count("store write failed"), 1, "save, rename fails: logged");
        o2.renameFails = false;

        // save: directory fsync fails -> logged, the write stands
        o2.fsyncFails = true;
        eq(s2.save(old), true, "save, dir fsync fails: the rename stands (true)");
        eq(o2.count("store dir fsync"), 1, "save, dir fsync fails: logged");
        o2.fsyncFails = false;

        // save: renamed but the read-back differs -> false
        o2.afterRename = () -> { try { Files.write(st2.toPath(), new byte[] {9}, StandardOpenOption.APPEND); } catch (IOException e) { throw new UncheckedIOException(e); } };
        eq(s2.save(neu), false, "save, read-back differs: false");
        eq(o2.count("store write not verified"), 1, "save, read-back differs: logged");
        o2.afterRename = null;

        // lock: cannot be created -> null (fail closed)
        File d3 = fresh("lockdir");
        Ops o3 = new Ops();
        new File(d3, "oh_accounts.lock").mkdir();
        eq(new AccountStoreFile(d3, 1, o3).lockStore(), null, "lock file cannot be opened: null token");
        eq(new AccountStoreFile(new File(d3, "missing"), 1, o3).lockStore(), null, "store directory missing: null token");
        eq(o3.count("store lock unavailable"), 2, "lock unavailable: logged");

        // lock in this process: a second caller is refused at once and never opens the lock file -- closing a second
        // descriptor would drop the lock the first caller holds (POSIX record locks are per process)
        File d4 = fresh("lock");
        Ops o4 = new Ops();
        AccountStoreFile s4 = new AccountStoreFile(d4, 1, o4), s4b = new AccountStoreFile(d4, 2, o4);
        AccountStoreFile s4c = new AccountStoreFile(new File(new File(d4, "sub"), ".."), 3, o4);   // same file, other spelling
        new File(d4, "sub").mkdir();
        Object t4 = s4.lockStore();
        check(t4 != null, "lock: a token when the lock is free");
        File live = new File(d4, "oh_accounts.db.new-1");
        Files.write(live.toPath(), new byte[] {1});   // the holder's write in progress
        long w4 = System.nanoTime();
        eq(bounded(s4b), null, "lock already held in this process: null token");
        long w4ms = (System.nanoTime() - w4) / 1_000_000;
        // 宽松上限：只抓阻塞退化，不抓负载抖动（用户 12-07 计时假失败决定）
        check(w4ms < AccountStoreFile.LOCK_WAIT_MS / 2, "... refused at once, no wait (" + w4ms + " ms)");
        eq(bounded(s4c), null, "... also through another spelling of the same directory (canonical path)");
        eq(o4.count("store lock already held in this process"), 2, "... logged");
        check(live.exists(), "lock not granted: the holder's temp is not swept");
        eq(probe(d4), "HELD", "after the refused in-process callers, another process still finds the lock held");
        AccountStoreFile.unlockStore(t4, o4);
        eq(probe(d4), "GOT", "unlocked: another process can take it");
        Object t4b = bounded(s4b);
        check(t4b != null, "unlock releases: the lock can be taken again in this process");
        AccountStoreFile.unlockStore(t4b, o4);
        AccountStoreFile.unlockStore(t4b, o4);   // twice: nothing more
        AccountStoreFile.unlockStore(null, o4);  // no token: nothing
        Object t4c = bounded(s4c);
        check(t4c != null, "a second unlock of a token does not free a later holder's entry: lock taken again");
        AccountStoreFile.unlockStore(t4b, o4);   // stale token
        long w4s = System.nanoTime();
        eq(bounded(s4), null, "... and a stale token's unlock leaves the new holder in place");
        // 宽松上限：只抓阻塞退化，不抓负载抖动（用户 12-07 计时假失败决定）
        check((System.nanoTime() - w4s) / 1_000_000 < AccountStoreFile.LOCK_WAIT_MS / 2, "... the next in-process caller is still refused at once");
        eq(probe(d4), "HELD", "... and the holder's lock is intact for other processes");
        AccountStoreFile.unlockStore(t4c, o4);

        // the wait on a virtual clock: bound, retry interval, I/O errors, interrupt, the handle closed
        virtualClock();

        // lock across processes: lockStore blocks while another process holds it, and sweeps nothing meanwhile
        File d5 = fresh("xproc");
        String java = System.getProperty("java.home") + File.separator + "bin" + File.separator + "java";
        Process child = new ProcessBuilder(java, "-cp", System.getProperty("java.class.path"),
                "adapter.account.AccountStoreFileTest", "hold", d5.getPath()).redirectErrorStream(true).start();
        BufferedReader cout = new BufferedReader(new InputStreamReader(child.getInputStream()));
        String line = cout.readLine();
        eq(line, "LOCKED", "second process holds the lock");
        File childTemp = new File(d5, "oh_accounts.db.new-777");
        Files.write(childTemp.toPath(), new byte[] {1});   // its write in progress
        Ops o5 = new Ops();
        AccountStoreFile s5 = new AccountStoreFile(d5, 4242, o5);
        ExecutorService ex = Executors.newCachedThreadPool(r -> { Thread t = new Thread(r); t.setDaemon(true); return t; });
        check(AccountStoreFile.LOCK_WAIT_MS >= 1000 && AccountStoreFile.LOCK_WAIT_MS <= 2000, "lock wait bounded to 1-2 s");
        long w5 = System.nanoTime();
        Future<Object> held = ex.submit(s5::lockStore);
        Object th = null;
        try { th = held.get(AccountStoreFile.LOCK_WAIT_MS + 5000, TimeUnit.MILLISECONDS); }
        catch (TimeoutException e) { check(false, "held by a process that never releases (frozen): lockStore never returned"); }
        long w5ms = (System.nanoTime() - w5) / 1_000_000;
        eq(th, null, "held by a process that never releases (frozen): null token, the write is refused");
        check(held.isDone() && w5ms >= AccountStoreFile.LOCK_WAIT_MS - 100, "... after the bounded wait (" + w5ms + " ms)");
        check(childTemp.exists(), "... its temp is not swept");
        if (held.isDone() && th != null) AccountStoreFile.unlockStore(th, o5);
        Future<Object> f5 = ex.submit(s5::lockStore);
        Thread.sleep(400);
        check(!f5.isDone(), "held by another process: lockStore waits (no token yet)");
        check(childTemp.exists(), "held by another process: its temp is not swept");
        child.getOutputStream().write('\n'); child.getOutputStream().flush();
        Object t5 = null;
        try { t5 = f5.get(20, TimeUnit.SECONDS); } catch (TimeoutException e) { check(false, "lockStore never returned after release"); }
        check(t5 != null, "released by the other process: the token");
        child.waitFor(10, TimeUnit.SECONDS);
        eq(s5.save(header(AccountLogic.STORE_VERSION, 1)), true, "under the lock: save");
        check(!childTemp.exists(), "under the lock: the dead writer's temp swept by save");
        AccountStoreFile.unlockStore(t5, o5);
        ex.shutdownNow();
        child.destroy();

        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }

    /** Another process tries the lock once (raw FileChannel.tryLock): GOT or HELD. */
    static String probe(File dir) throws Exception {
        String java = System.getProperty("java.home") + File.separator + "bin" + File.separator + "java";
        Process p = new ProcessBuilder(java, "-cp", System.getProperty("java.class.path"),
                "adapter.account.AccountStoreFileTest", "probe", dir.getPath()).redirectErrorStream(true).start();
        String line = new BufferedReader(new InputStreamReader(p.getInputStream())).readLine();
        p.waitFor(20, TimeUnit.SECONDS);
        return line;
    }

    static void probeChild(File dir) throws Exception {
        try (RandomAccessFile raf = new RandomAccessFile(new File(dir, "oh_accounts.lock"), "rw")) {
            java.nio.channels.FileLock l = raf.getChannel().tryLock();
            System.out.println(l == null ? "HELD" : "GOT");
            if (l != null) l.release();
        }
    }

    /** A LockIo on a virtual monotonic clock: tryLock answers from a script, sleep advances the clock. */
    static final class VIo implements AccountStoreFile.LockIo {
        long now = 5_000_000_000L, openCostMs, tryCostMs;
        boolean openFails, interruptAtSleep;
        int tries, closes, opens;
        List<Long> sleeps = new ArrayList<>();
        java.util.function.IntFunction<Object> script = k -> Boolean.FALSE;   // attempt -> TRUE / FALSE / IOException
        public AccountStoreFile.LockHandle open(File f) throws IOException {
            opens++;
            now += openCostMs * 1_000_000L;
            if (openFails) throw new IOException("open failed: EACCES");
            return new AccountStoreFile.LockHandle() {
                public boolean tryLock() throws IOException {
                    now += tryCostMs * 1_000_000L;
                    Object r = script.apply(tries++);
                    if (r instanceof IOException) throw (IOException) r;
                    return (Boolean) r;
                }
                public void release() { }
                public void close() { closes++; }
            };
        }
        public long nanoTime() { return now; }
        public void sleep(long ms) throws InterruptedException {
            sleeps.add(ms);
            if (interruptAtSleep) throw new InterruptedException();
            now += ms * 1_000_000L;
        }
        long elapsedMs(long from) { return (now - from) / 1_000_000L; }
    }

    static void virtualClock() throws Exception {
        File d = fresh("vclock");
        long W = AccountStoreFile.LOCK_WAIT_MS, R = AccountStoreFile.LOCK_RETRY_MS;
        eq(W + "/" + R, "1500/50", "wait 1.5 s, retry every 50 ms");
        // held elsewhere the whole time
        VIo v = new VIo(); Ops o = new Ops();
        long t0 = v.now;
        eq(new AccountStoreFile(d, 1, o, v).lockStore(), null, "held for the whole wait: null");
        check(v.elapsedMs(t0) >= W && v.elapsedMs(t0) < W + R, "... given up after LOCK_WAIT_MS on the monotonic clock (" + v.elapsedMs(t0) + " ms)");
        eq(v.tries, (int) (W / R) + 1, "... tryLock every LOCK_RETRY_MS (" + v.tries + " tries)");
        check(v.sleeps.stream().allMatch(ms -> ms <= R && ms > 0), "... each sleep at most LOCK_RETRY_MS");
        eq(v.closes, 1, "... the lock file handle closed");
        eq(o.count("store lock not taken in 1500 ms: held elsewhere"), 1, "... logged");
        // granted on the 4th try
        v = new VIo(); o = new Ops();
        v.script = k -> k >= 3;
        Object tok = new AccountStoreFile(d, 1, o, v).lockStore();
        check(tok != null && v.tries == 4 && v.closes == 0, "granted on a later try: the token, handle kept open");
        AccountStoreFile.unlockStore(tok, o);
        eq(v.closes, 1, "unlock closes the handle");
        // an I/O error on every tryLock: refused, never a token
        v = new VIo(); o = new Ops();
        v.script = k -> new IOException("tryLock: ENOLCK");
        eq(new AccountStoreFile(d, 1, o, v).lockStore(), null, "tryLock I/O error throughout: null, never a token");
        check(v.tries > 1, "... retried within the wait");
        eq(o.count("store lock not taken in 1500 ms: java.io.IOException: tryLock: ENOLCK"), 1, "... the error logged");
        eq(v.closes, 1, "... handle closed");
        // an I/O error, then granted
        v = new VIo(); o = new Ops();
        v.script = k -> k == 0 ? new IOException("transient") : Boolean.TRUE;
        tok = new AccountStoreFile(d, 1, o, v).lockStore();
        check(tok != null, "a transient tryLock error, then granted: the token");
        AccountStoreFile.unlockStore(tok, o);
        // the bound includes opening the file and each tryLock
        v = new VIo(); o = new Ops();
        v.openCostMs = 1_000; v.tryCostMs = 600;
        t0 = v.now;
        eq(new AccountStoreFile(d, 1, o, v).lockStore(), null, "slow open (1 s) and slow tryLock (600 ms): null");
        check(v.elapsedMs(t0) <= W + 600 && v.tries == 1, "... the open and the tryLock count against the 1.5 s (" + v.elapsedMs(t0) + " ms, " + v.tries + " tries)");
        // the open fails
        v = new VIo(); o = new Ops();
        v.openFails = true;
        eq(new AccountStoreFile(d, 1, o, v).lockStore(), null, "lock file cannot be opened: null");
        eq(v.tries + "/" + v.closes, "0/0", "... nothing tried, nothing to close");
        v = new VIo();
        tok = new AccountStoreFile(d, 1, new Ops(), v).lockStore();
        check(tok == null && v.opens == 1, "a failed open leaves no in-process entry: the next caller opens the file");
        // interrupted while waiting
        v = new VIo(); o = new Ops();
        v.interruptAtSleep = true;
        eq(new AccountStoreFile(d, 1, o, v).lockStore(), null, "interrupted while waiting: null");
        check(Thread.interrupted(), "... the thread's interrupt status restored");
        eq(v.tries + "/" + v.sleeps.size(), "1/1", "... no further tries after the interrupt");
        eq(v.closes, 1, "... handle closed");
        eq(o.count("store lock wait interrupted"), 1, "... logged");
        v = new VIo();
        v.script = k -> Boolean.TRUE;
        tok = new AccountStoreFile(d, 1, new Ops(), v).lockStore();
        check(tok != null, "after a refused wait the in-process entry is gone: the lock can be taken");
        AccountStoreFile.unlockStore(tok, new Ops());
    }

    /** Child: take the lock, say so, hold it until a line arrives on stdin. */
    static void hold(File dir) throws Exception {
        AccountStoreFile s = new AccountStoreFile(dir, 777, new Ops());
        Object t = s.lockStore();
        System.out.println(t == null ? "NOLOCK" : "LOCKED");
        System.out.flush();
        new BufferedReader(new InputStreamReader(System.in)).readLine();
        AccountStoreFile.unlockStore(t, new Ops());
    }
}
'''

# AOSP 17 IAccountManager.aidl (46 methods) and what each body must contain.
AIDL = {
    'getPassword': r'return mLogic\.getPassword\(acct\(account\)\);',
    'getUserData': r'return mLogic\.getUserData\(acct\(account\), key\);',
    'getAuthenticatorTypes': r'mLogic\.getAuthenticatorTypes\(userId\);.*\.description;',
    'getAccountsForPackage': r'return accounts\(mLogic\.getAccountsForPackage\(packageName, uid, opPackageName\)\);',
    'getAccountsByTypeForPackage': r'return accounts\(mLogic\.getAccountsByTypeForPackage\(type, packageName, opPackageName\)\);',
    'getAccountsAsUser': r'return accounts\(mLogic\.getAccountsAsUser\(accountType, userId, opPackageName\)\);',
    'hasFeatures': r'mLogic\.hasFeatures\(response\(response\), acct\(account\), features, userId, opPackageName,\s*run\(\(a, r\) -> a\.hasFeatures\(r, account, features\)\)\);',
    'getAccountByTypeAndFeatures': r'mLogic\.getAccountByTypeAndFeatures\(response\(response\), accountType, features, opPackageName,\s*featureRun\(features\)\);',
    'getAccountsByFeatures': r'mLogic\.getAccountsByFeatures\(response\(response\), accountType, features, opPackageName, featureRun\(features\)\);',
    'addAccountExplicitly': r'return mLogic\.addAccountExplicitly\(acct\(account\), password, extras\(extras\), null, opPackageName\);',
    'removeAccountAsUser': r'mLogic\.removeAccountAsUser\(response\(response\), acct\(account\), expectActivityLaunch, userId,\s*run\(\(a, r\) -> a\.getAccountRemovalAllowed\(r, account\)\)\);',
    'removeAccountExplicitly': r'return mLogic\.removeAccountExplicitly\(acct\(account\)\);',
    'copyAccountToUser': r'mLogic\.copyAccountToUser\(\);',
    'invalidateAuthToken': r'mLogic\.invalidateAuthToken\(accountType, authToken\);',
    'peekAuthToken': r'return mLogic\.peekAuthToken\(acct\(account\), authTokenType\);',
    'setAuthToken': r'mLogic\.setAuthToken\(acct\(account\), authTokenType, authToken\);',
    'setPassword': r'mLogic\.setPassword\(acct\(account\), password, false\);',
    'clearPassword': r'mLogic\.setPassword\(acct\(account\), null, true\);',
    'setUserData': r'mLogic\.setUserData\(acct\(account\), key, value\);',
    'updateAppPermission': r'mLogic\.updateAppPermission\(\);',
    'getAuthToken': r'callerPkg = effectiveOptions == null \? null : effectiveOptions\.getString\(AccountManager\.KEY_ANDROID_PACKAGE_NAME\);.*mLogic\.getAuthToken\(response\(response\), acct\(account\), authTokenType, notifyOnAuthFailure,\s*expectActivityLaunch, callerPkg, effectiveOptions == null, run\(\(a, r\) -> \{.*KEY_CALLER_UID, uid\);.*KEY_CALLER_PID, pid\);.*a\.getAuthToken\(r, account, authTokenType, effectiveOptions\);',
    'addAccount': r'mLogic\.addAccount\(response\(response\), accountType, expectActivityLaunch, null,\s*addAccountRun\(accountType, authTokenType, requiredFeatures, options\)\);',
    'addAccountAsUser': r'mLogic\.addAccount\(response\(response\), accountType, expectActivityLaunch, userId,\s*addAccountRun\(accountType, authTokenType, requiredFeatures, options\)\);',
    'updateCredentials': r'mLogic\.updateCredentials\(response\(response\), acct\(account\), expectActivityLaunch,\s*run\(\(a, r\) -> a\.updateCredentials\(r, account, authTokenType, effectiveOptions\)\)\);',
    'editProperties': r'mLogic\.editProperties\(response\(response\), accountType, expectActivityLaunch,\s*run\(\(a, r\) -> a\.editProperties\(r, accountType\)\)\);',
    'confirmCredentialsAsUser': r'mLogic\.confirmCredentialsAsUser\(response\(response\), acct\(account\), expectActivityLaunch, userId,\s*run\(\(a, r\) -> a\.confirmCredentials\(r, account, effectiveOptions\)\)\);',
    'accountAuthenticated': r'return mLogic\.accountAuthenticated\(acct\(account\)\);',
    'getAuthTokenLabel': r'mLogic\.getAuthTokenLabel\(accountType, authTokenType\);',
    'addSharedAccountsFromParentUser': r'mLogic\.addSharedAccountsFromParentUser\(\);',
    'renameAccount': r'mLogic\.renameAccount\(acct\(accountToRename\), newName\);.*KEY_ACCOUNT_NAME, result\.name\);.*KEY_ACCOUNT_TYPE, result\.type\);.*KEY_ACCOUNT_ACCESS_ID, result\.accessId\);\s*response\(response\)\.onResult\(new BundleResult\(b\)\);',
    'getPreviousName': r'return mLogic\.getPreviousName\(acct\(account\)\);',
    'startAddAccountSession': r'final Bundle options = optionsWithCaller\(optionsIn\);.*mLogic\.startAddAccountSession\(response\(response\), accountType, expectActivityLaunch,\s*run\(\(a, r\) -> a\.startAddAccountSession\(r, accountType, authTokenType, requiredFeatures, options\)\)\);',
    'startUpdateCredentialsSession': r'mLogic\.startUpdateCredentialsSession\(response\(response\), acct\(account\), expectActivityLaunch,\s*loginOptions == null, run\(\(a, r\) -> a\.startUpdateCredentialsSession\(r, account, authTokenType,\s*effectiveOptions\)\)\);',
    'finishSessionAsUser': r'SessionBundleCrypto\.getInstance\(\)\.decryptBundle\(sessionBundle\);.*KEY_CALLER_UID.*mLogic\.finishSessionAsUser\(response\(response\), empty, expectActivityLaunch, userId, decrypted != null, type,\s*run\(\(a, r\) -> a\.finishSession\(r, accountType, bundle\)\)\);',
    'someUserHasAccount': r'mLogic\.someUserHasAccount\(\);',
    'isCredentialsUpdateSuggested': r'mLogic\.isCredentialsUpdateSuggested\(response\(response\), acct\(account\), statusToken,\s*run\(\(a, r\) -> a\.isCredentialsUpdateSuggested\(r, account, statusToken\)\)\);',
    'getPackagesAndVisibilityForAccount': r'return mLogic\.getPackagesAndVisibilityForAccount\(acct\(account\)\);',
    'addAccountExplicitlyWithVisibility': r'return mLogic\.addAccountExplicitly\(acct\(account\), password, extras\(extras\), \(Map<String, Integer>\) visibility,\s*opPackageName\);',
    'setAccountVisibility': r'return mLogic\.setAccountVisibility\(acct\(a\), packageName, newVisibility\);',
    'getAccountVisibility': r'return mLogic\.getAccountVisibility\(acct\(a\), packageName\);',
    'getAccountsAndVisibilityForPackage': r'mLogic\.getAccountsAndVisibilityForPackage\(packageName, accountType\)',
    'registerAccountListener': r'mLogic\.registerAccountListener\(accountTypes, opPackageName\);',
    'unregisterAccountListener': r'mLogic\.unregisterAccountListener\(accountTypes, opPackageName\);',
    'hasAccountAccess': r'mLogic\.systemOnly\(\);',
    'createRequestAccountAccessIntentSenderAsUser': r'mLogic\.systemOnly\(\);',
    'onAccountAccessed': r'mLogic\.onAccountAccessed\(token\);',
}

# Adapter-wide audits: (what, file, regex).
AUDITS = [
    ('discovery: AOSP query with GET_META_DATA in this package', ADAPTER,
     r'int flags = PackageManager\.GET_META_DATA \| PackageManager\.MATCH_DIRECT_BOOT_AWARE\s*\| PackageManager\.MATCH_DIRECT_BOOT_UNAWARE;.*pm\.queryIntentServices\(\s*new Intent\(AccountManager\.ACTION_AUTHENTICATOR_INTENT\)\.setPackage\(ctx\.getPackageName\(\)\), flags\);'),
    ('discovery: getServiceInfo(GET_META_DATA) fallback when the query lost the meta-data', ADAPTER,
     r'if \(si\.metaData == null\) \{.*si = pm\.getServiceInfo\(cn, flags\);'),
    ('discovery: loadXmlMetaData + account-authenticator root + AccountAuthenticator attributes', ADAPTER,
     r'si\.loadXmlMetaData\(pm, AccountManager\.AUTHENTICATOR_META_DATA_NAME\);.*AccountManager\.AUTHENTICATOR_ATTRIBUTES_NAME\.equals\(parser\.getName\(\)\).*res\.obtainAttributes\(attrs, com\.android\.internal\.R\.styleable\.AccountAuthenticator\);'),
    ('discovery: one authenticator per type, the first', ADAPTER, r'if \(desc == null \|\| types\.contains\(desc\.type\)\) continue;'),
    ('calls: every Transport call inside AccountServiceCall.run; RemoteException and RuntimeException -> RemoteFailure (immediate onError)', ADAPTER,
     r'private static void invoke\(AccountServiceCall\.Body<RemoteException> body\) throws AccountLogic\.RemoteFailure \{\s*try \{\s*AccountServiceCall\.run\(body\);\s*\} catch \(RemoteException e\) \{\s*throw new AccountLogic\.RemoteFailure\(String\.valueOf\(e\)\);\s*\} catch \(RuntimeException e\) \{\s*AdapterLog\.e\([^;]*;\s*throw new AccountLogic\.RemoteFailure\(String\.valueOf\(e\)\);'),
    ('store: the adapter hands every store call to AccountStoreFile in the no-backup dir', ADAPTER,
     r'return ctx == null \? null : new AccountStoreFile\(ctx\.getNoBackupFilesDir\(\), android\.os\.Process\.myPid\(\), STORE_OPS\);.*public byte\[\] load\(\) \{\s*AccountStoreFile f = storeFile\(\);\s*return f == null \? null : f\.load\(\);\s*\}.*public boolean save\(byte\[\] data\) \{\s*AccountStoreFile f = storeFile\(\);\s*return f != null && f\.save\(data\);\s*\}.*public long storeGeneration\(\) \{\s*AccountStoreFile f = storeFile\(\);\s*return f == null \? -1 : f\.storeGeneration\(\);\s*\}.*public Object lockStore\(\) \{\s*AccountStoreFile f = storeFile\(\);\s*return f == null \? null : f\.lockStore\(\);\s*\}.*public void unlockStore\(Object token\) \{\s*AccountStoreFile\.unlockStore\(token, STORE_OPS\);'),
    ('store: rename(2) through Os, its failure an IOException', ADAPTER,
     r'public void rename\(String from, String to\) throws IOException \{\s*try \{\s*android\.system\.Os\.rename\(from, to\);\s*\} catch \(android\.system\.ErrnoException e\) \{\s*throw e\.rethrowAsIOException\(\);'),
    ('store: dir fsync opens the directory read-only and fsyncs it, its failure an IOException', ADAPTER,
     r'public void fsyncDir\(File dir\) throws IOException \{\s*java\.io\.FileDescriptor fd = null;\s*try \{\s*fd = android\.system\.Os\.open\(dir\.getPath\(\), android\.system\.OsConstants\.O_RDONLY, 0\);\s*android\.system\.Os\.fsync\(fd\);\s*\} catch \(android\.system\.ErrnoException e\) \{\s*throw e\.rethrowAsIOException\(\);'),
    ('store: no AtomicFile use', ADAPTER, None),
    ('store: no AtomicFile use in AccountStoreFile', STORE, None),
    ('checkKeyIntent: signature check guards a foreign target', ADAPTER, r'if \(!exportedSystem && targetUid != authUid\s*&& pm\.checkSignatures\(targetUid, authUid\) != PackageManager\.SIGNATURE_MATCH\) \{\s*AdapterLog\.w\(TAG, String\.format\("KEY_INTENT resolved[^;]*;\s*return false;'),
    ('signatureMatch: exactly SIGNATURE_MATCH (uid checkSignatures), a failure is no match', ADAPTER,
     r'public boolean signatureMatch\(int uidA, int uidB\) \{\s*Context ctx = context\(\);\s*if \(ctx == null\) return false;.*try \{\s*return ctx\.getPackageManager\(\)\.checkSignatures\(uidA, uidB\) == PackageManager\.SIGNATURE_MATCH;\s*\} catch \(RuntimeException e\) \{\s*return false;'),
    ('checkKeyIntent: grant-URI flags refused', ADAPTER, r'int prohibitedFlags = Intent\.FLAG_GRANT_READ_URI_PERMISSION \| Intent\.FLAG_GRANT_WRITE_URI_PERMISSION\s*\| Intent\.FLAG_GRANT_PERSISTABLE_URI_PERMISSION \| Intent\.FLAG_GRANT_PREFIX_URI_PERMISSION;\s*return \(simulateIntent\.getFlags\(\) & prohibitedFlags\) == 0;'),
    ('finishSession: a bundle that does not decrypt is not used', ADAPTER, r'\} catch \(GeneralSecurityException \| RuntimeException e\) \{\s*decrypted = null;\s*\}'),
    ('calls: run() / featureRun() go through invoke', ADAPTER,
     r'private static AccountLogic\.Run run\(AuthCall c\) \{\s*return \(auth, resp\) -> invoke\(.*private static AccountLogic\.FeatureRun featureRun\(String\[\] features\) \{.*return \(auth, resp, acct\) -> invoke\('),
    ('threads: onServiceConnected hands the call to CALLS', ADAPTER,
     r'public void onServiceConnected\(ComponentName name, IBinder service\) \{\s*IAccountAuthenticator authenticator = IAccountAuthenticator\.Stub\.asInterface\(service\);\s*CALLS\.execute\(\(\) -> s\.connected\(authenticator, new AuthResponse\(s\)\)\);'),
    ('threads: RESPONSES is one dedicated ordered thread', ADAPTER,
     r'private static final ExecutorService RESPONSES = Executors\.newSingleThreadExecutor\('),
    ('threads: responses delivered on RESPONSES, exceptions dropped', ADAPTER,
     r'public void onResult\(AccountLogic\.Result result\) \{\s*final Bundle b = \(\(BundleResult\) result\)\.mBundle;\s*RESPONSES\.execute\(\(\) -> \{\s*try \{\s*mResponse\.onResult\(b\);\s*\} catch \(RemoteException \| RuntimeException e\).*public void onError\(int errorCode, String errorMessage\) \{\s*RESPONSES\.execute\(\(\) -> \{\s*try \{\s*mResponse\.onError\(errorCode, errorMessage\);\s*\} catch \(RemoteException \| RuntimeException e\)'),
    ('threads: no IAccountManagerResponse call outside AmsResponse', ADAPTER, None),
    ('bind: explicit component, BIND_AUTO_CREATE, unbind on failure', ADAPTER,
     r'new Intent\(AccountManager\.ACTION_AUTHENTICATOR_INTENT\);\s*intent\.setComponent\(\(\(Info\) a\.info\)\.component\);.*ctx\.bindService\(intent, conn, Context\.BIND_AUTO_CREATE\);.*if \(!bound\) \{.*ctx\.unbindService\(conn\);.*return false;'),
    ('timeout: AMS TIMEOUT_DELAY_MS 15 minutes', ADAPTER, r'TIMEOUT_DELAY_MS = 1000 \* 60 \* 15;'),
    ('checkKeyIntent: AOSP checks', ADAPTER,
     r'if \(!parceledCorrectly\(mBundle\)\) return false;.*resolveActivityAsUser\(intent, 0, UserHandle\.myUserId\(\)\);\s*if \(resolveInfo == null\) return false;\s*if \("content"\.equals\(intent\.getScheme\(\)\)\) return false;.*targetUid != authUid\s*&& pm\.checkSignatures\(targetUid, authUid\) != PackageManager\.SIGNATURE_MATCH.*intent\.setComponent\(target\.getComponentName\(\)\);'),
    ('crypto: CryptoHelper algorithms', CRYPTO,
     r'CIPHER_ALGORITHM = "AES/CBC/PKCS5Padding";\s*private static final String MAC_ALGORITHM = "HMACSHA256";'),
    ('crypto: MAC verified before decrypting', CRYPTO, r'if \(!verifyMac\(encryptedBytes, iv, mac\)\) \{\s*return null;\s*\}'),
    ('checkPermission hook: first grant after null and identity checks, local uid, consume()', AMA,
     r'public int checkPermission\(String permission, int pid,\s*int uid\) throws RemoteException \{'
     r'\s*if \(permission == null\) return -1; // PERMISSION_DENIED'
     r'\s*if \(D2OperationPermission\.isFrameworkThreadPoisoned\(\)\) return -1;'
     r'\s*boolean remoteD2Check = D2OperationPermission\.inTransaction\(\)'
     r'\s*&& \(uid != android\.os\.Process\.myUid\(\) \|\| \(pid != -1 && pid != android\.os\.Process\.myPid\(\)\)'
     r'\s*\|\| android\.os\.Binder\.getCallingUid\(\) != android\.os\.Process\.myUid\(\)'
     r'\s*\|\| android\.os\.Binder\.getCallingPid\(\) != android\.os\.Process\.myPid\(\)\);'
     r'\s*(?://[^\n]*\s*)*if \(!remoteD2Check && uid == android\.os\.Process\.myUid\(\)'
     r'\s*&& adapter\.core\.AccountServiceCall\.consume\(permission\)\) \{'),
    ('checkPermission hook: only in checkPermission', AMA, None),
    ('AccountServiceCall: plain ThreadLocal, exact name', ASC,
     r'ACCOUNT_MANAGER = "android\.permission\.ACCOUNT_MANAGER";.*private static final ThreadLocal<boolean\[\]> MARK = new ThreadLocal<>\(\);.*if \(!ACCOUNT_MANAGER\.equals\(permission\)\) return false;'),
    ('route', SM, r'case "account":\s*return getAdapterBinder\("adapter\.account\.AccountManagerAdapter"\);'),
]


def body_of(src, name):
    m = re.search(r'@Override\s+(@SuppressWarnings\([^)]*\)\s+)?public [\w.<>\[\] ]+ %s\(' % name, src)
    if not m:
        return None
    body = src[m.end():]
    depth, i = 0, body.index('{')
    for j in range(i, len(body)):
        depth += {'{': 1, '}': -1}.get(body[j], 0)
        if depth == 0:
            return body[i:j + 1]


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    if len(AIDL) != 46:
        out.append('FAIL test: the AIDL table must list 46 methods (has %d)' % len(AIDL))
    for name, pat in AIDL.items():
        b = body_of(src, name)
        if b is None:
            out.append('FAIL adapter: %s not overridden' % name)
            continue
        if not re.search(pat, b, re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat[:80]))
    for what, f, pat in AUDITS:
        text = (root / f).read_text()
        if what == 'threads: no IAccountManagerResponse call outside AmsResponse':
            outside = text[:text.index('private static final class AmsResponse')] + text[text.index('static final class BundleResult'):]
            if re.search(r'mResponse\.on(Result|Error)\(|\bresponse\.on(Result|Error)\(', outside):
                out.append('FAIL adapter audit: %s' % what)
            continue
        if what.startswith('store: no AtomicFile use'):
            if re.search(r'new AtomicFile\(|import android\.util\.AtomicFile', text):
                out.append('FAIL adapter audit: %s' % what)
            continue
        if what == 'checkPermission hook: only in checkPermission':
            if text.count('AccountServiceCall.consume(') != 1:
                out.append('FAIL adapter audit: %s (%d uses)' % (what, text.count('AccountServiceCall.consume(')))
            continue
        if not re.search(pat, text, re.S):
            out.append('FAIL adapter audit: %s' % what)
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for pkg in ('account', 'core'):
            (td / 'adapter' / pkg).mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/account/AccountLogic.java')
        shutil.copy(root / ASC, td / 'adapter/core/AccountServiceCall.java')
        shutil.copy(root / STORE, td / 'adapter/account/AccountStoreFile.java')
        (td / 'adapter/account/AccountHostTest.java').write_text(TEST)
        (td / 'adapter/account/AccountStoreFileTest.java').write_text(STORE_TEST)
        srcs = [str(td / x) for x in ('adapter/account/AccountLogic.java', 'adapter/core/AccountServiceCall.java',
                                       'adapter/account/AccountStoreFile.java', 'adapter/account/AccountHostTest.java',
                                       'adapter/account/AccountStoreFileTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-3000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.account.AccountHostTest'],
                           capture_output=True, text=True, timeout=300)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s %s' % (r.returncode, r.stdout[-800:], r.stderr[-800:]))
        try:
            rs = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.account.AccountStoreFileTest'],
                                capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return fails + ['FAIL store java: no result in 120 s'], (int(m.group(1)) if m else 0)
        fails += [l for l in rs.stdout.splitlines() if l.startswith('FAIL')]
        ms = re.search(r'passed=(\d+) failed=(\d+)', rs.stdout)
        if rs.returncode and not ms:
            fails.append('FAIL store java rc=%d %s %s' % (rs.returncode, rs.stdout[-800:], rs.stderr[-800:]))
        return fails, (int(m.group(1)) if m else 0) + (int(ms.group(1)) if ms else 0)


MUTATIONS = [
    ('checkPackage dropped', LOGIC, '        if (opPackageName == null || host.packageUid(opPackageName) != uid) {', '        if (false) {'),
    ('foreign type managed', LOGIC, '            if (isOtherwisePermitted || hasSignatureCapability(a.uid, callingUid)) out.add(a.type);', '            out.add(a.type);'),
    ('cross-user check dropped', LOGIC, '        return userId != host.userId() && uid() != SYSTEM_UID && !host.callerHasPermission(INTERACT_ACROSS_USERS_FULL);', '        return false;'),
    ('getAccounts: foreign type returns all', LOGIC, '        if (visible.isEmpty() || (type != null && !visible.contains(type))) return Collections.emptyList();', '        if (visible.isEmpty()) return Collections.emptyList();'),
    ('getUserData: key not checked', LOGIC, '        Objects.requireNonNull(key, "key cannot be null");\n        if (!isAccountManagedByCaller(account.type, uid())) {\n            throw new SecurityException(String.format("uid %s cannot get user data', '        if (!isAccountManagedByCaller(account.type, uid())) {\n            throw new SecurityException(String.format("uid %s cannot get user data'),
    ('add: duplicate allowed', LOGIC, '            if (store.containsKey(account)) return false;', '            ;'),
    ('add: 100-account limit off by one', LOGIC, '            if (store.size() > 100) return false;', '            if (store.size() >= 100) return false;'),
    ('add: name limit dropped', LOGIC, '        if (account.name != null && account.name.length() > 200) return false;', ''),
    ('add: password limit dropped', LOGIC, '        if (password != null && password.length() > MAXIMUM_PASSWORD_LENGTH) return false;\n        List<String> notify;', '        List<String> notify;'),
    ('add: failed write keeps the account', LOGIC, '                if (!persist()) {\n                    store.remove(d.account);\n                    return false;\n                }', '                persist();'),
    ('add: no LOGIN_ACCOUNTS_CHANGED', LOGIC, '        notifyPackages(notify);\n        host.sendAccountsChanged();\n        broadcastsOwnOnly();\n        return true;\n    }\n\n    /** #12', '        notifyPackages(notify);\n        broadcastsOwnOnly();\n        return true;\n    }\n\n    /** #12'),
    ('setPassword keeps tokens', LOGIC, '            d.authTokens.clear();                     // deleteAuthTokensByAccountId\n', ''),
    ('setUserData null stored as empty', LOGIC, '                if (value == null) d.userData.remove(key);\n                else d.userData.put(key, value);', '                d.userData.put(key, value == null ? "" : value);'),
    ('setUserData: key / account order swapped', LOGIC, '        if (key == null) throw new IllegalArgumentException("key is null");\n        if (account == null) throw new IllegalArgumentException("account is null");', '        if (account == null) throw new IllegalArgumentException("account is null");\n        if (key == null) throw new IllegalArgumentException("key is null");'),
    ('invalidate: only one account', LOGIC, '                            it.remove();\n                        }\n                    }\n                }\n                if (!removed.isEmpty()', '                            it.remove();\n                        }\n                    }\n                    break;\n                }\n                if (!removed.isEmpty()'),
    ('storage limit never blocks', LOGIC, '        return used >= STORAGE_LIMIT_PER_USER / n;', '        return false;'),
    ('rename: previous name lost', LOGIC, '            d.previousName = accountToRename.name;', '            d.previousName = null;'),
    ('rename: taken name overwritten', LOGIC, '            if (d == null || store.containsKey(probe)) return accountToRename;', '            if (d == null) return accountToRename;'),
    ('visibility: uid match not forced visible', LOGIC, '        if (sig == SIGNATURE_CHECK_UID_MATCH) return VISIBILITY_VISIBLE;   // AMS:728-731', ''),
    ('visibility: pre-O rule dropped', LOGIC, '                || (preO && host.packageHasPermission(pkg, GET_ACCOUNTS, GET_ACCOUNTS_PRIVILEGED))\n', ''),
    ('visibility: default visible', LOGIC, '        return v == VISIBILITY_UNDEFINED ? VISIBILITY_USER_MANAGED_NOT_VISIBLE : v;', '        return v == VISIBILITY_UNDEFINED ? VISIBILITY_USER_MANAGED_VISIBLE : v;'),
    ('setAccountVisibility: same value notifies', LOGIC, '            if (old != null && old == newVisibility) notify = false;', ''),
    ('listener: unregister without check', LOGIC, '                if (r == null || r.get(opPackageName) == null) {\n                    throw new IllegalArgumentException("attempt to unregister wrong receiver");\n                }', '                if (r == null || r.get(opPackageName) == null) continue;'),
    ('notify: unregistered packages notified', LOGIC, '            if (e.getValue() != VISIBILITY_NOT_VISIBLE && e.getValue() != VISIBILITY_USER_MANAGED_NOT_VISIBLE) {\n                out.add(e.getKey());', '            if (true) {\n                out.add(e.getKey());'),
    ('persist: user data not written', LOGIC, '                writeMap(out, d.userData);\n                writeMap(out, d.authTokens);', '                writeMap(out, new HashMap<String, String>());\n                writeMap(out, d.authTokens);'),
    ('session: bind failure silent', LOGIC, '            if (a == null || !host.bindAuthenticator(a, this)) {\n                onError(ERROR_CODE_REMOTE_EXCEPTION, "bind failure");', '            if (a == null || !host.bindAuthenticator(a, this)) {\n                close();'),
    ('session: auth token not stripped', LOGIC, '            if (stripAuthTokenFromResult) {\n                result.remove(KEY_AUTHTOKEN);', '            if (false) {\n                result.remove(KEY_AUTHTOKEN);'),
    ('session: KEY_INTENT not checked', LOGIC, '                if (!result.checkKeyIntent(sessionAuthUid())) {\n                    onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");\n                    return;\n                }\n            }\n            Response r;', '            }\n            Response r;'),
    ('session: KEY_INTENT closes the session', LOGIC, '            if (expectActivityLaunch && result != null && result.containsKey(KEY_INTENT)) {\n                r = responseKeepOpen();', '            if (false) {\n                r = responseKeepOpen();'),
    ('session: errorCode delivered as result', LOGIC, '            if (result.getInt(KEY_ERROR_CODE, -1) > 0) {\n                r.onError(result.getInt(KEY_ERROR_CODE, -1), result.getString(KEY_ERROR_MESSAGE));\n            } else {', '            if (false) {\n            } else {'),
    ('session: remote failure swallowed', LOGIC, '            } catch (RemoteFailure e) {\n                onError(ERROR_CODE_REMOTE_EXCEPTION, "remote exception");\n            }\n        }\n\n        void run(', '            } catch (RemoteFailure e) {\n            }\n        }\n\n        void run('),
    ('session: close keeps response', LOGIC, '            sessions.remove(this);\n            response = null;', '            sessions.remove(this);'),
    ('getAuthToken: stored token ignored', LOGIC, '            if (token != null) {\n                response.onResult(tokenResult(account, token, null, response));\n                return;\n            }', '            ;'),
    ('getAuthToken: token not saved', LOGIC, '                        if (!customTokens) saveAuthToken(new Acct(name, type, null), authTokenType, token);', ''),
    ('getAuthToken: type not checked', LOGIC, '                        if (!type.equals(accountType)) {', '                        if (false) {'),
    ('getAuthToken: masquerade allowed', LOGIC, '        if (callerPkg == null || host.packageUid(callerPkg) != callerUid) {', '        if (callerPkg == null) {'),
    ('custom tokens: expiry ignored', LOGIC, '                if (c != null && c.expiry <= host.currentTimeMillis()) {', '                if (false) {'),
    ('hasFeatures: full bundle passed', LOGIC, '                Result out = result.newResult();\n                out.putBoolean(KEY_BOOLEAN_RESULT, result.getBoolean(KEY_BOOLEAN_RESULT, false));\n                r.onResult(out);\n            }\n        };\n        s.run = run;\n        s.bind();\n    }\n\n    /** #11', '                r.onResult(result);\n            }\n        };\n        s.run = run;\n        s.bind();\n    }\n\n    /** #11'),
    ('remove: allowed but kept', LOGIC, '                    if (result.getBoolean(KEY_BOOLEAN_RESULT, false)) removeAccountInternal(target);', ''),
    ('features: no per-account check', LOGIC, '            if (result.getBoolean(KEY_BOOLEAN_RESULT, false)) withFeatures.add(ofType.get(current));', '            withFeatures.add(ofType.get(current));'),
    ('getAccountByTypeAndFeatures: bind failure reaches the caller', LOGIC, '                // AMS:4954-4958: "Will not be called in this case." -- the caller gets no callback', '                outer.onError(errorCode, errorMessage);'),
    ('chooser: two accounts answered with the first', LOGIC, '        boolean chooser = accounts.size() > 1', '        boolean chooser = false'),
    ('confirm: no last-authenticated time', LOGIC, '                        result.putLong(KEY_LAST_AUTHENTICATED_TIME, t);', ''),
    ('start session: password kept', LOGIC, '            result.remove(KEY_PASSWORD);\n            result.remove(KEY_AUTHTOKEN);\n            if (!result.checkKeyIntent(sessionAuthUid())) {\n                onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");\n                return;\n            }\n            if (!result.sealSessionBundle', '            result.remove(KEY_AUTHTOKEN);\n            if (!result.checkKeyIntent(sessionAuthUid())) {\n                onError(ERROR_CODE_INVALID_RESPONSE, "invalid intent in bundle returned");\n                return;\n            }\n            if (!result.sealSessionBundle'),
    ('start session: seal failure ignored', LOGIC, '            if (!result.sealSessionBundle(accountType)) {', '            if (!result.sealSessionBundle(accountType) && false) {'),
    ('finish session: forged bundle accepted', LOGIC, '        if (!decrypted) {\n            response.onError(ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle");\n            return;\n        }', ''),
    ('partial said every time', LOGIC, '            if (!said.add(key)) return;', '            said.add(key);'),
    ('asc: any permission', ASC, '        if (!ACCOUNT_MANAGER.equals(permission)) return false;', ''),
    ('asc: not one-shot', ASC, '        m[0] = false;\n        return true;', '        return true;'),
    ('asc: inheritable', ASC, 'private static final ThreadLocal<boolean[]> MARK = new ThreadLocal<>();', 'private static final ThreadLocal<boolean[]> MARK = new InheritableThreadLocal<>();'),
    ('asc: outer not restored', ASC, '            if (outer == null) {\n                MARK.remove();\n            } else {\n                MARK.set(outer);\n            }', '            MARK.remove();'),
    ('asc: not cleared on exception', ASC, '        try {\n            body.run();\n        } finally {', '        {\n            body.run();\n        } {'),
    ('adapter: response delivered inline', ADAPTER, '            final Bundle b = ((BundleResult) result).mBundle;\n            RESPONSES.execute(() -> {', '            final Bundle b = ((BundleResult) result).mBundle;\n            ((java.util.concurrent.Executor) Runnable::run).execute(() -> {'),
    ('signatureMatch (#111 review R11): any non-negative answer matches', ADAPTER, '.checkSignatures(uidA, uidB) == PackageManager.SIGNATURE_MATCH;', '.checkSignatures(uidA, uidB) >= PackageManager.SIGNATURE_MATCH;'),
    ('signatureMatch: a failure matches', ADAPTER, '            } catch (RuntimeException e) {\n                return false;\n            } finally {\n                if (clearIdentity) Binder.restoreCallingIdentity(bid);\n            }\n        }\n\n        @Override\n        public boolean d2AccountBridgeEnabled(', '            } catch (RuntimeException e) {\n                return true;\n            } finally {\n                if (clearIdentity) Binder.restoreCallingIdentity(bid);\n            }\n        }\n\n        @Override\n        public boolean d2AccountBridgeEnabled('),
    ('adapter: call not marked', ADAPTER, '            AccountServiceCall.run(body);', '            body.run();'),
    ('adapter: callee exception dropped (15-minute hang)', ADAPTER, '            AdapterLog.e(TAG, "[account] authenticator call threw: " + e + " -> onError(1, remote exception)");\n            throw new AccountLogic.RemoteFailure(String.valueOf(e));', '            AdapterLog.e(TAG, "[account] authenticator call threw: " + e + " -> onError(1, remote exception)");'),
    ('R1 keyIntent sig check off', ADAPTER, "                if (!exportedSystem && targetUid != authUid", "                if (false && !exportedSystem && targetUid != authUid"),
    ('R2 grant flags allowed', ADAPTER, "            return (simulateIntent.getFlags() & prohibitedFlags) == 0;", "            return true;"),
    ('R10 finish: decrypt failure uses raw bundle', ADAPTER, "            } catch (GeneralSecurityException | RuntimeException e) {\n                decrypted = null;", "            } catch (GeneralSecurityException | RuntimeException e) {\n                decrypted = sessionBundle;"),
    ('R11 MAC not verified', CRYPTO, "        if (!verifyMac(encryptedBytes, iv, mac)) {", "        if (false && !verifyMac(encryptedBytes, iv, mac)) {"),
    ('R3 nested run reuses outer mark', ASC, "        MARK.set(new boolean[] {true});", "        if (outer == null) MARK.set(new boolean[] {true});"),
    ('R15 nested restore re-grants', ASC, "                MARK.set(outer);", "                MARK.set(new boolean[] {true});"),
    ('R4 getAuthToken always granted', LOGIC, "        final boolean permissionGranted = customTokens || isSystemUid(callerUid)", "        final boolean permissionGranted = true || customTokens || isSystemUid(callerUid)"),
    ('R5 getPassword visible not managed', LOGIC, "        if (!isAccountManagedByCaller(account.type, uid())) {\n            throw new SecurityException(String.format(\"uid %s cannot get secrets", "        if (!isAccountVisibleToCaller(account.type, uid())) {\n            throw new SecurityException(String.format(\"uid %s cannot get secrets"),
    ('R6 corrupt store kept partially', LOGIC, "        } catch (IOException | RuntimeException e) {\n            store.clear();", "        } catch (IOException | RuntimeException e) {\n            ;"),
    ('R7 timeout not cancelled on close', LOGIC, "            response = null;\n            host.cancelTimeout(this);", "            response = null;"),
    ('R8 unknown package visible', LOGIC, "        if (uid < 0) return VISIBILITY_NOT_VISIBLE;", "        if (uid < 0) return VISIBILITY_VISIBLE;"),
    ('R9 remove with KEY_INTENT removes', LOGIC, "if (result != null && result.containsKey(KEY_BOOLEAN_RESULT) && !result.containsKey(KEY_INTENT)) {", "if (result != null && result.containsKey(KEY_BOOLEAN_RESULT)) {"),
    ('R12 masquerade pkg uid unchecked', LOGIC, "        if (callerPkg == null || host.packageUid(callerPkg) != callerUid) {", "        if (callerPkg == null || host.packageUid(callerPkg) < -5) {"),
    ('R13 start session: KEY_INTENT pre-check dropped', LOGIC, "            if (result != null && !result.checkKeyIntent(sessionAuthUid())) {\n                onError(ERROR_CODE_INVALID_RESPONSE, \"invalid intent in bundle returned\");\n                return;\n            }\n            Response r = (expectActivityLaunch", "            Response r = (expectActivityLaunch"),
    ('store: broken store still written', LOGIC, "        if (storeBroken) return false;\n", ""),
    ('store: no reload when another process wrote', LOGIC, "        if (loaded && now == generation) return;", "        if (loaded) return;"),
    ('M1 lock taken after reload', LOGIC, "        Object token = host.lockStore();\n        try {\n            ensureLoaded();", "        ensureLoaded();\n        Object token = host.lockStore();\n        try {"),
    ('M2 accessIds not kept on reload', LOGIC, "ids.containsKey(key) ? ids.get(key) : host.newAccessId()", "host.newAccessId()"),
    ('M3 generation not updated after own write', LOGIC, "            generation = next;\n            return true;", "            return true;"),
    ('M4 broken state sticky', LOGIC, "        cacheSize.clear();\n        storeBroken = false;\n", "        cacheSize.clear();\n"),
    ('M5 unlock never called', LOGIC, "        writeLocked = false;\n        host.unlockStore(token);", "        writeLocked = false;\n"),
    ('M6 no-grant with authenticator binds', LOGIC, "            if (auth == null) {\n                // no authenticator", "            if (true) {\n                // no authenticator"),
    ('M7 invalidate rolls back only the first account', LOGIC, "for (Map.Entry<Data, Map<String, String>> e : removed.entrySet()) e.getKey().authTokens.putAll(e.getValue());", "for (Map.Entry<Data, Map<String, String>> e : removed.entrySet()) { e.getKey().authTokens.putAll(e.getValue()); break; }"),
    ('M8 broken store keeps partial accounts', LOGIC, "        } catch (IOException | RuntimeException e) {\n            store.clear();\n            cacheSize.clear();\n            storeBroken = true;", "        } catch (IOException | RuntimeException e) {\n            storeBroken = true;"),
    ('M10 rename rollback dropped', LOGIC, "                    store.clear();\n                    store.putAll(copy);\n                    return accountToRename;", "                    return accountToRename;"),
    ('generation not stored in the file', LOGIC, "            out.writeLong(next);\n", ""),
    ('lock leaks when the reload throws', LOGIC, "            host.unlockStore(token);   // never leave the other processes blocked\n", ""),
    ('R3 format-1 rejected', LOGIC, "            } else if (version == STORE_VERSION_1) {\n                generation = 0;", "            } else if (version == -999) {\n                generation = 0;"),
    ('R5 generation advanced even on failed save', LOGIC, "            if (!host.save(bos.toByteArray())) {", "            generation = next;\n            if (!host.save(bos.toByteArray())) {"),
    ('R9 no reload when the store appears', LOGIC, "        if (loaded && now == generation) return;", "        if (loaded && (now == generation || generation == -1)) return;"),
    ('lock flag never set', LOGIC, "        writeLocked = token != null;\n", "        writeLocked = true;\n"),
    ('store: v1 -> unreadable', STORE, "if (version == AccountLogic.STORE_VERSION_1) return 0;", "if (version == AccountLogic.STORE_VERSION_1) return AccountLogic.STAMP_UNREADABLE;"),
    ('store: unreadable file reads as missing', STORE, "            return new byte[0];", "            return null;"),
    ('store: no temp cleanup in finally', STORE, "if (tmp.exists() && !tmp.delete()) ops.warn", "if (false && !tmp.delete()) ops.warn"),
    ('store: no dir fsync (M6)', STORE, "                ops.fsyncDir(dir);   // make the rename itself durable\n", "                if (dir == null) ops.fsyncDir(dir);\n"),
    ('store: dir fsync failure fails the write', STORE, '                ops.warn("[account] store dir fsync: " + e);', '                return false;'),
    ('store: stale temps kept', STORE, "        removeStaleTemps();\n", ""),
    ('store: save not verified', STORE, "            if (tmp.exists() || !out.verifyCommitted0600(f, data)) {", "            if (false) {"),
    ('store: shared temp name', STORE, "File tmp = new File(dir, STORE + TEMP_INFIX + pid);", "File tmp = new File(dir, STORE + \".new\");"),
    ('store: sweep prefix matches the store itself (M9)', STORE, "        String prefix = STORE + TEMP_INFIX;", "        String prefix = STORE;"),
    ('store: sweep before the lock is taken (M5b)', STORE, '        final File lockFile = new File(dir, LOCK);\n', '        removeStaleTemps();\n        final File lockFile = new File(dir, LOCK);\n'),
    ('unlocked write allowed', LOGIC, "        if (!writeLocked) {\n            partialOnce", "        if (false) {\n            partialOnce"),
    ('lock refusal logged every time', LOGIC, '            partialOnce("lock", "the account store lock', '            host.logPartial("[PARTIAL] account S1 - " + "the account store lock'),
    ('N1 in-process overlap opens a second handle and waits', STORE, '            if (!HELD_IN_PROCESS.add(key)) {\n                ops.warn("[account] store lock already held in this process: not taken (no second handle)");\n                return null;\n            }', '            HELD_IN_PROCESS.add(key);'),
    ('in-process key not canonical', STORE, '            return lockFile.getCanonicalPath();', '            return lockFile.getCanonicalFile() == null ? "" : lockFile.getPath();'),
    ('in-process entry kept after a refusal', STORE, '                synchronized (HELD_IN_PROCESS) {\n                    HELD_IN_PROCESS.remove(key);\n                }\n            }\n        }\n        return granted;', '            }\n        }\n        return granted;'),
    ('in-process entry kept after unlock', STORE, '        synchronized (HELD_IN_PROCESS) {\n            HELD_IN_PROCESS.remove(t.key);\n        }\n    }\n}', '    }\n}'),
    ('unlock twice frees a later holder', STORE, '            if (t.released) return;\n', ''),
    ('M5 sweep also in load (unlocked)', STORE, "        if (!f.exists()) return null;\n        final byte[] data;\n        try {\n            data = Files.readAllBytes", "        removeStaleTemps();\n        if (!f.exists()) return null;\n        final byte[] data;\n        try {\n            data = Files.readAllBytes"),
    ('M10 tryLock I/O error -> token', STORE, "                    lastError = e;   // e.g. no lock support here: retried, then refused", "                    granted = new Token(key, handle);\n                    break;"),
    ('tryLock I/O error not retried', STORE, "                    lastError = e;   // e.g. no lock support here: retried, then refused", "                    lastError = e;\n                    break;"),
    ('lock file open failure -> token', STORE, '            ops.warn("[account] store lock unavailable: " + e);', '            ops.warn("[account] store lock unavailable: " + e);\n            granted = new Token(key, handle);'),
    ('expiry -> token', STORE, '                if (left <= 0) {\n                    ops.warn(', '                if (left <= 0) {\n                    granted = new Token(key, handle);\n                    ops.warn('),
    ('W1 interrupt flag not restored', STORE, "            Thread.currentThread().interrupt();\n", ""),
    ('W6 interrupt -> keep waiting', STORE, "            Thread.currentThread().interrupt();\n            ops.warn(\"[account] store lock wait interrupted\");", "            return lockStore();"),
    ('W3 wait doubled (3 s)', STORE, "        final long deadline = io.nanoTime() + LOCK_WAIT_MS * 1_000_000L;", "        final long deadline = io.nanoTime() + 2 * LOCK_WAIT_MS * 1_000_000L;"),
    ('wait not bounded (no deadline)', STORE, "                if (left <= 0) {", "                if (left <= -Long.MAX_VALUE) {"),
    ('W4 handle not closed on refusal', STORE, '                if (handle != null) {\n                    try {\n                        handle.close();', '                if (handle != null) {\n                    try {\n                        if (handle.hashCode() == 0x7fffffff) handle.close();'),
    ('W5 retry every 1.4 s', STORE, "    static final long LOCK_RETRY_MS = 50;", "    static final long LOCK_RETRY_MS = 1400;"),
    ('sleep ignores the remaining time', STORE, "                io.sleep(Math.min(LOCK_RETRY_MS, (left + 999_999) / 1_000_000));", "                io.sleep(LOCK_RETRY_MS * 40);"),
    ('one tryLock, no retry', STORE, "                final long left = deadline - io.nanoTime();", "                final long left = 0;"),
    ('blocking lock() (ANR on a frozen holder)', STORE, "                    lock = raf.getChannel().tryLock();", "                    lock = raf.getChannel().lock();"),
    ('token without a granted lock', STORE, "                    if (handle.tryLock()) {", "                    if (handle.tryLock() || true) {"),
    ('adapter: unlock skipped without a context', ADAPTER, "            AccountStoreFile.unlockStore(token, STORE_OPS);   // released whether or not the context is there", "            AccountStoreFile f = storeFile();\n            if (f != null) AccountStoreFile.unlockStore(token, STORE_OPS);"),
    ('adapter: store calls not handed over', ADAPTER, "            return f != null && f.save(data);", "            return f != null;"),
    ('adapter: rename failure swallowed', ADAPTER, "                android.system.Os.rename(from, to);\n            } catch (android.system.ErrnoException e) {\n                throw e.rethrowAsIOException();", "                android.system.Os.rename(from, to);\n            } catch (android.system.ErrnoException e) {\n                warn(String.valueOf(e));"),
    ('adapter: dir fsync body skipped (review M6)', ADAPTER, "                android.system.Os.fsync(fd);\n", ""),
    ('unverified write reported as another process', LOGIC, "        boolean ownWrite = now == unverifiedGeneration;", "        boolean ownWrite = false;"),
    ('unverified write never noted', LOGIC, "                noteUnverifiedWrite(next);\n", ""),
    ('failed write before the rename noted as unverified', LOGIC, "        if (now != next) return;\n        unverifiedGeneration = next;", "        unverifiedGeneration = next;"),
    ('M7 verify-fail adopts the disk generation', LOGIC, "        unverifiedGeneration = next;\n        partialOnce(\"unverified\"", "        unverifiedGeneration = next;\n        generation = now;\n        partialOnce(\"unverified\""),
    ('setPassword: no rollback', LOGIC, "                    d.password = oldPassword;             // the write failed: nothing changed\n                    d.authTokens.putAll(oldTokens);\n", ""),
    ('invalidate: no rollback', LOGIC, "                    for (Map.Entry<Data, Map<String, String>> e : removed.entrySet()) e.getKey().authTokens.putAll(e.getValue());\n", ""),
    ('adapter: no meta-data fallback', ADAPTER, '                        si = pm.getServiceInfo(cn, flags);', '                        continue;'),
    ('adapter: connect inline', ADAPTER, '                    CALLS.execute(() -> s.connected(authenticator, new AuthResponse(s)));', '                    s.connected(authenticator, new AuthResponse(s));'),
    ('adapter: content intent allowed', ADAPTER, '                if ("content".equals(intent.getScheme())) return false;\n', ''),
    ('adapter: hook for every uid', AMA, '        if (!remoteD2Check && uid == android.os.Process.myUid()\n'
     '                && adapter.core.AccountServiceCall.consume(permission)) {',
     '        if (adapter.core.AccountServiceCall.consume(permission)) {'),
    ('adapter: method dropped', ADAPTER, '        mLogic.registerAccountListener(accountTypes, opPackageName);', '        mLogic.registerAccountListener(accountTypes, opPackageName == null ? "" : opPackageName);'),
    ('route dropped', SM, '            case "account":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_account_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(AUDITS) + 1
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL test')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, CRYPTO, ASC, AMA, SM, STORE):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_account_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
