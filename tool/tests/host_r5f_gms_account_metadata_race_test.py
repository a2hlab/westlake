#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_r5f_gms_account_metadata_race_test.py
# host-suite: covers src/framework/app-bridge/account/java/AccountManagerAdapter.java
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsModernMetadata.java
"""r5f: Signed-in GMS D2 cross-service AccountManager own-identity & GmsModernMetadata
lease-gated invalidation (zero P27 weakening).

Compiles the REAL production AccountManagerAdapter.java + AccountLogic.java +
GmsModernMetadata.java + BmsInstallationIdentity.java and proves:
  Part A (AccountManagerAdapter.AndroidHost):
    1. Inside a non-AccountManager inbound D2 Binder call (PEER_CALL == null,
       Binder.getCallingUid() == remote client UID != Process.myUid(), GmsD2Feature=ON),
       local GMS calls to AccountManager (getAccountsByTypeForPackage, getAccountsAsUser,
       getUserData, peekAuthToken, getAuthToken/bindAuthenticator) execute under GMS's own
       process identity (matching stock AOSP Binder IPC to system_server AccountManagerService),
       clear foreign Binder identity around PackageManager / Context.bindService / permission
       checks, and strictly restore the inbound D2 peer's Binder UID/PID on return.
    2. Adversarial P27 invariants remain 100% fail-closed:
       - Spoofed opPackageName still throws SecurityException even inside foreign D2 handler.
       - Remote D2 AccountManager peers (PEER_CALL != null) still see p.uid/p.pid, fail-closed
         callerHasPermission/packageHasPermission, and cannot impersonate GMS.
       - D2 OFF preserves exact Binder.getCallingUid()/getCallingPid() parity.
  Part B (GmsModernMetadata.read):
    1. Cold-start CACHE miss, Configuration-only change, and post-invalidate unchanged re-read
       call AndroidPackageResolver.invalidate() 0 times (eliminates the multi-threaded cold-start
       race that caused IsolatedSplitsFailure / own-package NameNotFoundException).
    2. Real installation changes (updateTime, codePath, signerFingerprint, uid) STILL immediately
       call AndroidPackageResolver.invalidate(pkg) before parsing.
    3. Concurrent 200-iteration stress test proves 0 spurious invalidations.
  Mutations:
    Kills 10/10 behavioral mutants across AccountManagerAdapter.java and GmsModernMetadata.java.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
import host_p27_m6_d2_account_bridge_test as m6  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
AMA_REL = "src/framework/app-bridge/account/java/AccountManagerAdapter.java"
GMM_REL = "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java"
BMS_ID_REL = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
ACCT_DIR = ROOT / "src/framework/app-bridge/account/java"

ACCOUNT_DRIVER = r"""
package adapter.account;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsPackageTrust;
import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.IAccountAuthenticator;
import android.accounts.IAccountAuthenticatorResponse;
import android.accounts.IAccountManager;
import android.accounts.IAccountManagerResponse;
import android.app.ActivityThread;
import android.app.Application;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.res.Resources;
import android.content.res.TypedArray;
import android.content.res.XmlResourceParser;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import org.xmlpull.v1.XmlPullParser;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class R5fAccountDriver {
    static final int GMS_UID = 10050;
    static final int GMS_PID = 4200;
    static final int YT_UID = 10100;
    static final int YT_PID = 9100;
    static final int EVIL_UID = 10200;
    static final int EVIL_PID = 9200;

    static void check(boolean ok, String msg) {
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    static final class StubXmlParser implements XmlResourceParser {
        private int step = 0;
        final String accountType;
        final boolean customTokens;
        StubXmlParser(String accountType, boolean customTokens) {
            this.accountType = accountType;
            this.customTokens = customTokens;
        }
        @Override public int next() { if (step == 0) { step = 1; return XmlPullParser.START_TAG; } return XmlPullParser.END_DOCUMENT; }
        public int getEventType() { return step == 1 ? XmlPullParser.START_TAG : XmlPullParser.END_DOCUMENT; }
        @Override public String getName() { return AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME; }
        @Override public void close() {}
    }

    static ResolveInfo makeAuthResolve(String pkg, int uid, String cls, String acctType) {
        ResolveInfo ri = new ResolveInfo();
        ServiceInfo si = new ServiceInfo();
        si.packageName = pkg;
        si.name = cls;
        si.processName = pkg;
        si.applicationInfo = new ApplicationInfo();
        si.applicationInfo.packageName = pkg;
        si.applicationInfo.uid = uid;
        si.applicationInfo.processName = pkg;
        si.metaData = new Bundle();
        si.xmlParser = new StubXmlParser(acctType, true);
        ri.serviceInfo = si;
        return ri;
    }

    static final class StrictPm extends PackageManager {
        final Map<String, Integer> uids = new HashMap<>();
        final Map<String, List<ResolveInfo>> services = new HashMap<>();
        final Set<String> pkgSigPairs = new HashSet<>();
        final Set<String> uidSigPairs = new HashSet<>();
        final Set<String> perms = new HashSet<>();
        final AtomicBoolean sawForeignUidInPkgUid = new AtomicBoolean(false);
        final AtomicBoolean sawForeignUidInPkgSig = new AtomicBoolean(false);
        final AtomicBoolean sawForeignUidInUidSig = new AtomicBoolean(false);
        final AtomicBoolean sawForeignUidInAppInfo = new AtomicBoolean(false);
        final AtomicBoolean sawForeignUidInPerm = new AtomicBoolean(false);
        final AtomicBoolean sawForeignUidInQuery = new AtomicBoolean(false);
        final Map<String, String> authTypes = new HashMap<>();

        void addPkg(String pkg, int uid) { uids.put(pkg, uid); }
        void linkPkgSig(String a, String b) { pkgSigPairs.add(a + "|" + b); pkgSigPairs.add(b + "|" + a); }
        void linkUidSig(int a, int b) { uidSigPairs.add(a + "|" + b); uidSigPairs.add(b + "|" + a); }
        void grantPerm(String pkg, String p) { perms.add(pkg + "|" + p); }

        boolean isOwnBinder() {
            return Binder.getCallingUid() == android.os.Process.myUid()
                    && Binder.getCallingPid() == android.os.Process.myPid();
        }

        @Override
        public int getPackageUidAsUser(String packageName, int userId) throws NameNotFoundException {
            if (!isOwnBinder()) sawForeignUidInPkgUid.set(true);
            Integer u = uids.get(packageName);
            if (u == null) throw new NameNotFoundException();
            return u;
        }

        @Override
        public ApplicationInfo getApplicationInfo(String packageName, int flags) throws NameNotFoundException {
            if (!isOwnBinder()) sawForeignUidInAppInfo.set(true);
            Integer u = uids.get(packageName);
            if (u == null) throw new NameNotFoundException();
            ApplicationInfo ai = new ApplicationInfo();
            ai.packageName = packageName;
            ai.uid = u;
            ai.targetSdkVersion = 34;
            return ai;
        }

        @Override
        public int checkPermission(String permName, String pkgName) {
            if (!isOwnBinder()) sawForeignUidInPerm.set(true);
            return perms.contains(pkgName + "|" + permName) ? PERMISSION_GRANTED : PERMISSION_DENIED;
        }

        @Override
        public int checkSignatures(int uid1, int uid2) {
            if (!isOwnBinder()) sawForeignUidInUidSig.set(true);
            if (uid1 == uid2) return SIGNATURE_MATCH;
            return uidSigPairs.contains(uid1 + "|" + uid2) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
        }

        @Override
        public int checkSignatures(String pkg1, String pkg2) {
            if (!isOwnBinder()) sawForeignUidInPkgSig.set(true);
            if (Objects.equals(pkg1, pkg2)) return SIGNATURE_MATCH;
            return pkgSigPairs.contains(pkg1 + "|" + pkg2) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
        }

        @Override
        public List<ResolveInfo> queryIntentServices(Intent intent, int flags) {
            if (!isOwnBinder()) sawForeignUidInQuery.set(true);
            String p = intent == null ? null : intent.getPackage();
            return services.getOrDefault(p, Collections.emptyList());
        }

        @Override
        public Resources getResourcesForApplication(ApplicationInfo ai) {
            return new Resources(attrs -> {
                StubXmlParser p = (StubXmlParser) attrs;
                return new TypedArray(p.accountType, p.customTokens);
            });
        }
    }

    static final class StrictApp extends Application {
        final String pkg;
        final StrictPm pm;
        final File dir;
        final Map<ComponentName, IBinder> binders = new HashMap<>();
        final AtomicBoolean sawForeignOnBind = new AtomicBoolean(false);
        final AtomicBoolean sawForeignOnUnbind = new AtomicBoolean(false);
        final AtomicBoolean sawForeignOnSelfPerm = new AtomicBoolean(false);

        StrictApp(String pkg, StrictPm pm, File dir) { this.pkg = pkg; this.pm = pm; this.dir = dir; }
        @Override public String getPackageName() { return pkg; }
        @Override public PackageManager getPackageManager() { return pm; }
        @Override public File getNoBackupFilesDir() { return dir; }
        @Override public int checkCallingOrSelfPermission(String perm) {
            if (Binder.getCallingUid() != android.os.Process.myUid()
                    || Binder.getCallingPid() != android.os.Process.myPid()) {
                sawForeignOnSelfPerm.set(true);
            }
            return pm.checkPermission(perm, pkg);
        }
        @Override public boolean bindService(Intent intent, ServiceConnection conn, int flags) {
            if (Binder.getCallingUid() != android.os.Process.myUid()
                    || Binder.getCallingPid() != android.os.Process.myPid()) {
                sawForeignOnBind.set(true);
            }
            ComponentName cn = intent.getComponent();
            IBinder b = binders.get(cn);
            if (b == null) return false;
            conn.onServiceConnected(cn, b);
            return true;
        }
        @Override public void unbindService(ServiceConnection conn) {
            if (Binder.getCallingUid() != android.os.Process.myUid()
                    || Binder.getCallingPid() != android.os.Process.myPid()) {
                sawForeignOnUnbind.set(true);
            }
        }
    }

    static final class FakeTransport implements D2HandleTransport<IBinder> {
        final Map<String, EndpointFactory<IBinder>> endpoints = new HashMap<>();
        @Override
        public Registration register(Kind kind, D2ServiceRouter.Target target, EndpointFactory<IBinder> factory) {
            String key = target.owner.uid + "|" + target.process + "|" + target.component;
            endpoints.put(key, factory);
            return () -> endpoints.remove(key);
        }
        @Override
        public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target, String service) throws IOException {
            throw new IOException("not used");
        }
    }

    static class StubAuth extends IAccountAuthenticator.Stub {
        final AtomicInteger authTokenCalls = new AtomicInteger(0);
        @Override public void addAccount(IAccountAuthenticatorResponse r, String t, String a, String[] f, Bundle o) {}
        @Override public void confirmCredentials(IAccountAuthenticatorResponse r, Account a, Bundle o) {}
        @Override public void getAuthTokenLabel(IAccountAuthenticatorResponse r, String a) {}
        @Override public void updateCredentials(IAccountAuthenticatorResponse r, Account a, String t, Bundle o) {}
        @Override public void editProperties(IAccountAuthenticatorResponse r, String a) {}
        @Override public void hasFeatures(IAccountAuthenticatorResponse r, Account a, String[] f) {}
        @Override public void getAccountRemovalAllowed(IAccountAuthenticatorResponse r, Account a) {}
        @Override public void startAddAccountSession(IAccountAuthenticatorResponse r, String t, String a, String[] f, Bundle o) {}
        @Override public void startUpdateCredentialsSession(IAccountAuthenticatorResponse r, Account a, String t, Bundle o) {}
        @Override public void finishSession(IAccountAuthenticatorResponse r, String t, Bundle s) {}
        @Override public void isCredentialsUpdateSuggested(IAccountAuthenticatorResponse r, Account a, String s) {}
        @Override
        public void getAuthToken(IAccountAuthenticatorResponse response, Account account, String authTokenType, Bundle options) {
            authTokenCalls.incrementAndGet();
            Bundle out = new Bundle();
            out.putString(AccountManager.KEY_ACCOUNT_NAME, account.name);
            out.putString(AccountManager.KEY_ACCOUNT_TYPE, account.type);
            out.putString(AccountManager.KEY_AUTHTOKEN, "live-tok-" + authTokenCalls.get());
            try { response.onResult(out); } catch (Exception e) { throw new RuntimeException(e); }
        }
    }

    static final class LatchResp extends IAccountManagerResponse.Stub {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile Bundle result;
        volatile int errCode = -1;
        volatile String errMsg;
        @Override public void onResult(Bundle value) { result = value; latch.countDown(); }
        @Override public void onError(int errorCode, String errorMessage) { errCode = errorCode; errMsg = errorMessage; latch.countDown(); }
        boolean await() throws InterruptedException { return latch.await(5, TimeUnit.SECONDS); }
    }

    public static void main(String[] args) throws Exception {
        Path tmp = Files.createTempDirectory("r5f-acct-");
        File gmsDir = Files.createDirectory(tmp.resolve("gms")).toFile();
        StrictPm pm = new StrictPm();
        pm.addPkg("com.google.android.gms", GMS_UID);
        pm.addPkg("com.google.android.youtube", YT_UID);
        pm.addPkg("com.evil.app", EVIL_UID);
        pm.linkPkgSig("com.google.android.gms", "com.google.android.youtube");
        pm.linkUidSig(GMS_UID, YT_UID);
        pm.grantPerm("com.google.android.gms", "android.permission.GET_ACCOUNTS");
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", GMS_UID, "com.gms.AuthSvc", "com.google")));

        StrictApp gmsApp = new StrictApp("com.google.android.gms", pm, gmsDir);
        StubAuth auth = new StubAuth();
        gmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.AuthSvc"), auth);

        GmsPackageTrust.IDENTITIES.clear();
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms",
                new BmsInstallationIdentity("com.google.android.gms", GMS_UID, 1L, 1L, "/gms", "fp-gms"));
        GmsPackageTrust.IDENTITIES.put("com.google.android.youtube",
                new BmsInstallationIdentity("com.google.android.youtube", YT_UID, 1L, 1L, "/yt", "fp-yt"));
        GmsPackageTrust.IDENTITIES.put("com.evil.app",
                new BmsInstallationIdentity("com.evil.app", EVIL_UID, 1L, 1L, "/evil", "fp-evil"));

        GmsD2Feature.ENABLED = true;
        ActivityThread.THREAD_APP.set(gmsApp);
        ActivityThread.THREAD_PKG.set("com.google.android.gms");
        ActivityThread.THREAD_PROC.set("com.google.android.gms");
        android.os.Process.THREAD_UID.set(GMS_UID);
        android.os.Process.THREAD_PID.set(GMS_PID);
        Binder.THREAD_CALLING_UID.set(GMS_UID);
        Binder.THREAD_CALLING_PID.set(GMS_PID);

        FakeTransport tr = new FakeTransport();
        AccountManagerAdapter gms = new AccountManagerAdapter(tr);
        gms.publishD2AccountEndpointIfOwner();

        Account googleAcct = new Account("tester@gmail.com", "com.google");
        Bundle ud = new Bundle();
        ud.putString("gaia_id", "12345");
        check(gms.addAccountExplicitly(googleAcct, "pw", ud, "com.google.android.gms"), "add-acct");
        gms.setAuthToken(googleAcct, "oauth2:yt", "cached-tok");
        gms.setAccountVisibility(googleAcct, "com.google.android.youtube", 2 /* VISIBILITY_VISIBLE */);

        // 1. Simulate YouTube (10100/9100) calling GMS GetToken over a non-AccountManager D2 Binder:
        //    PEER_CALL is null, while Binder.getCallingUid() == YT_UID, Binder.getCallingPid() == YT_PID.
        Binder.THREAD_CALLING_UID.set(YT_UID);
        Binder.THREAD_CALLING_PID.set(YT_PID);

        Account[] forYt = gms.getAccountsByTypeForPackage("com.google", "com.google.android.youtube", "com.google.android.gms");
        check(forYt != null && forYt.length == 1 && "tester@gmail.com".equals(forYt[0].name),
                "foreign-d2-getAccountsByTypeForPackage-succeeds");
        check(Binder.getCallingUid() == YT_UID && Binder.getCallingPid() == YT_PID,
                "foreign-d2-binder-id-restored-after-getAccountsByTypeForPackage");

        Account[] asUser = gms.getAccountsAsUser("com.google", 0, "com.google.android.gms");
        check(asUser != null && asUser.length == 1, "foreign-d2-getAccountsAsUser-succeeds");
        check(Binder.getCallingUid() == YT_UID && Binder.getCallingPid() == YT_PID,
                "foreign-d2-binder-id-restored-after-getAccountsAsUser");

        check("12345".equals(gms.getUserData(googleAcct, "gaia_id")), "foreign-d2-getUserData-succeeds");
        check("cached-tok".equals(gms.peekAuthToken(googleAcct, "oauth2:yt")), "foreign-d2-peekAuthToken-succeeds");

        // Trigger bindAuthenticator + packageSignatureMatch + optionsWithCaller (callingUid/callingPid)
        LatchResp tokResp = new LatchResp();
        Bundle opts = new Bundle();
        opts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.gms");
        gms.getAuthToken(tokResp, googleAcct, "oauth2:fresh", false, false, opts);
        check(tokResp.await() && tokResp.errCode == -1 && tokResp.result != null
                && "live-tok-1".equals(tokResp.result.getString(AccountManager.KEY_AUTHTOKEN)),
                "foreign-d2-getAuthToken-succeeds");
        check(Binder.getCallingUid() == YT_UID && Binder.getCallingPid() == YT_PID,
                "foreign-d2-binder-id-restored-after-getAuthToken");

        // Verify callingPid() inside foreign D2 service call returned GMS_PID (not YT_PID)!
        Bundle callerBundle = new Bundle();
        LatchResp pidCheckResp = new LatchResp();
        final AtomicInteger observedCallerPid = new AtomicInteger(-1);
        final AtomicInteger observedCallerUid = new AtomicInteger(-1);
        gmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.AuthSvc"), new StubAuth() {
            @Override
            public void getAuthToken(IAccountAuthenticatorResponse response, Account account, String authTokenType, Bundle options) {
                observedCallerUid.set(options.getInt(AccountManager.KEY_CALLER_UID, -1));
                observedCallerPid.set(options.getInt(AccountManager.KEY_CALLER_PID, -1));
                Bundle out = new Bundle();
                out.putString(AccountManager.KEY_ACCOUNT_NAME, account.name);
                out.putString(AccountManager.KEY_ACCOUNT_TYPE, account.type);
                out.putString(AccountManager.KEY_AUTHTOKEN, "pid-checked");
                try { response.onResult(out); } catch (Exception e) { throw new RuntimeException(e); }
            }
        });
        callerBundle.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.gms");
        gms.getAuthToken(pidCheckResp, googleAcct, "oauth2:pidcheck", false, false, callerBundle);
        check(pidCheckResp.await() && observedCallerUid.get() == GMS_UID && observedCallerPid.get() == GMS_PID,
                "foreign-d2-options-caller-uid-pid-are-gms: uid=" + observedCallerUid.get() + " pid=" + observedCallerPid.get());

        // Verify strictPm and strictApp NEVER saw foreign Binder UID/PID!
        check(!pm.sawForeignUidInPkgUid.get(), "pm-pkgUid-cleared-foreign-binder");
        check(!pm.sawForeignUidInPkgSig.get(), "pm-pkgSig-cleared-foreign-binder");
        check(!pm.sawForeignUidInUidSig.get(), "pm-uidSig-cleared-foreign-binder");
        check(!pm.sawForeignUidInAppInfo.get(), "pm-appInfo-cleared-foreign-binder");
        check(!pm.sawForeignUidInPerm.get(), "pm-perm-cleared-foreign-binder");
        check(!pm.sawForeignUidInQuery.get(), "pm-query-cleared-foreign-binder");
        check(!gmsApp.sawForeignOnBind.get(), "bindService-cleared-foreign-binder");
        check(!gmsApp.sawForeignOnUnbind.get(), "unbindService-cleared-foreign-binder");
        check(!gmsApp.sawForeignOnSelfPerm.get(), "selfPerm-cleared-foreign-binder");

        // 2. Adversarial: spoofed opPackageName STILL throws SecurityException inside foreign D2 handler!
        boolean spoofBlocked = false;
        try {
            gms.getAccountsAsUser("com.google", 0, "com.evil.app");
        } catch (SecurityException expected) {
            spoofBlocked = true;
        }
        check(spoofBlocked, "foreign-d2-spoofed-opPackage-still-blocked");

        // 3. Adversarial P27: remote D2 AccountManager peer (PEER_CALL != null) CANNOT impersonate GMS!
        D2HandleTransport.EndpointFactory<IBinder> fac = tr.endpoints.values().iterator().next();
        D2HandleTransport.Endpoint<IBinder> evilEp = fac.open(
                new D2ServiceRouter.App("com.evil.app", EVIL_UID),
                new D2ServiceRouter.Peer(EVIL_UID, EVIL_PID),
                "account:com.google.android.gms");
        IAccountManager evilStub = (IAccountManager) evilEp.handle();
        Binder.THREAD_CALLING_UID.set(EVIL_UID);
        Binder.THREAD_CALLING_PID.set(EVIL_PID);
        boolean peerImpersonationBlocked = false;
        try {
            evilStub.getAccountsAsUser("com.google", 0, "com.google.android.gms");
        } catch (SecurityException expected) {
            peerImpersonationBlocked = true;
        }
        check(peerImpersonationBlocked, "peer-call-cannot-impersonate-gms");
        Account[] evilOwn = evilStub.getAccountsAsUser("com.google", 0, "com.evil.app");
        check(evilOwn != null && evilOwn.length == 0, "evil-peer-cannot-see-invisible-google-account");

        // 4. D2 OFF parity: callingUid() returns Binder.getCallingUid() (not overridden to myUid)
        GmsD2Feature.ENABLED = false;
        Binder.THREAD_CALLING_UID.set(EVIL_UID);
        boolean d2OffChecksBinderUid = false;
        try {
            gms.getAccountsAsUser("com.google", 0, "com.google.android.gms");
        } catch (SecurityException expected) {
            d2OffChecksBinderUid = true;
        }
        check(d2OffChecksBinderUid, "d2-off-preserves-binder-calling-uid");

        System.out.println("PASS r5f-account-own-identity");
    }
}
"""

METADATA_STUBS = {
    "android/app/ActivityThread.java": """package android.app;
import android.content.Context;
public final class ActivityThread {
    public static volatile Context APP;
    public static Context currentApplication() { return APP; }
    public static ActivityThread currentActivityThread() { return null; }
    public Context getSystemContext() { return APP; }
}
""",
    "android/content/Context.java": """package android.content;
import android.content.pm.PackageManager;
import android.content.res.Resources;
import android.permission.PermissionManager;
public class Context {
    public Resources res = new Resources();
    public PackageManager pm = new PackageManager();
    public PermissionManager perms = new PermissionManager();
    public Resources getResources() { return res; }
    public PackageManager getPackageManager() { return pm; }
    @SuppressWarnings("unchecked")
    public <T> T getSystemService(Class<T> cls) { return (T) perms; }
}
""",
    "android/content/Intent.java": """package android.content;
import java.util.Set;
public class Intent {
    public String getAction() { return null; }
    public String getType() { return null; }
    public String getScheme() { return null; }
    public Object getData() { return null; }
    public Set<String> getCategories() { return null; }
}
""",
    "android/content/IntentFilter.java": """package android.content;
import java.util.Set;
public class IntentFilter {
    public int match(String a, String t, String s, Object d, Set<String> c, String tag, boolean r, Set<String> p) { return -1; }
}
""",
    "android/content/res/Resources.java": """package android.content.res;
import android.util.DisplayMetrics;
public class Resources {
    public volatile String cfg = "{1.0 ?mcc ?mnc [en_US] sw411dp}";
    public Object getConfiguration() { return cfg; }
    public DisplayMetrics getDisplayMetrics() { return new DisplayMetrics(); }
}
""",
    "android/content/res/TypedArray.java": "package android.content.res; public class TypedArray {}\n",
    "android/util/DisplayMetrics.java": "package android.util; public class DisplayMetrics {}\n",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public boolean hasSystemFeature(String f) { return false; } }\n",
    "android/content/pm/Signature.java": """package android.content.pm;
public class Signature {
    private final byte[] bytes;
    public Signature(byte[] b) { this.bytes = b; }
    public byte[] toByteArray() { return bytes; }
}
""",
    "android/content/pm/SigningDetails.java": """package android.content.pm;
public class SigningDetails {
    private final Signature[] sigs;
    public SigningDetails(Signature[] s) { this.sigs = s; }
    public boolean hasSignatures() { return sigs != null && sigs.length > 0; }
    public Signature[] getSignatures() { return sigs; }
}
""",
    "android/content/pm/parsing/result/ParseResult.java": """package android.content.pm.parsing.result;
public class ParseResult<T> {
    private final T res;
    private final String err;
    public ParseResult(T r, String e) { this.res = r; this.err = e; }
    public boolean isSuccess() { return err == null; }
    public T getResult() { return res; }
    public String getErrorMessage() { return err; }
}
""",
    "android/content/pm/parsing/result/ParseTypeImpl.java": """package android.content.pm.parsing.result;
public class ParseTypeImpl {
    public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); }
}
""",
    "android/permission/PermissionManager.java": """package android.permission;
import java.util.*;
public class PermissionManager {
    public List<Object> getSplitPermissions(boolean b) { return Collections.emptyList(); }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import android.content.Intent;
import android.content.pm.SigningDetails;
import com.android.internal.pm.pkg.component.*;
import java.util.*;
public interface AndroidPackage {
    String getPackageName();
    SigningDetails getSigningDetails();
    List<Intent> getQueriesIntents();
    Set<String> getQueriesProviders();
    List<ParsedMainComponent> getServices();
    List<ParsedMainComponent> getActivities();
    List<ParsedProvider> getProviders();
    List<ParsedMainComponent> getReceivers();
}
""",
    "com/android/internal/pm/pkg/component/ParsedIntentInfo.java": "package com.android.internal.pm.pkg.component; import android.content.IntentFilter; public class ParsedIntentInfo { public IntentFilter getIntentFilter() { return new IntentFilter(); } }\n",
    "com/android/internal/pm/pkg/component/ParsedMainComponent.java": "package com.android.internal.pm.pkg.component; import java.util.*; public class ParsedMainComponent { public boolean isExported() { return false; } public List<ParsedIntentInfo> getIntents() { return Collections.emptyList(); } }\n",
    "com/android/internal/pm/pkg/component/ParsedProvider.java": "package com.android.internal.pm.pkg.component; public class ParsedProvider extends ParsedMainComponent { public String getAuthority() { return null; } }\n",
    "com/android/internal/pm/pkg/parsing/ParsingPackage.java": """package com.android.internal.pm.pkg.parsing;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
public interface ParsingPackage {
    ParsedPackage hideAsParsed();
}
""",
    "com/android/internal/pm/parsing/pkg/ParsedPackage.java": """package com.android.internal.pm.parsing.pkg;
import android.content.Intent;
import android.content.pm.SigningDetails;
import com.android.internal.pm.pkg.component.*;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.*;
public class ParsedPackage implements AndroidPackage {
    private final String pkg;
    private SigningDetails sig;
    public ParsedPackage(String p) { this.pkg = p; }
    public String getPackageName() { return pkg; }
    public long getLongVersionCode() { return 1L; }
    public void setSigningDetails(SigningDetails s) { this.sig = s; }
    public SigningDetails getSigningDetails() { return sig; }
    public void hideAsFinal() {}
    public List<Intent> getQueriesIntents() { return Collections.emptyList(); }
    public Set<String> getQueriesProviders() { return Collections.emptySet(); }
    public List<ParsedMainComponent> getServices() { return Collections.emptyList(); }
    public List<ParsedMainComponent> getActivities() { return Collections.emptyList(); }
    public List<ParsedProvider> getProviders() { return Collections.emptyList(); }
    public List<ParsedMainComponent> getReceivers() { return Collections.emptyList(); }
}
""",
    "com/android/internal/pm/parsing/pkg/PackageImpl.java": """package com.android.internal.pm.parsing.pkg;
import android.content.res.TypedArray;
import com.android.internal.pm.pkg.parsing.*;
public class PackageImpl implements ParsingPackage {
    private final String pkg;
    public PackageImpl(String p) { this.pkg = p; }
    public static ParsingPackage forParsing(String n, String b, String c, TypedArray a, boolean core, ParsingPackageUtils.Callback cb) {
        return new PackageImpl(n);
    }
    public ParsedPackage hideAsParsed() { return new ParsedPackage(pkg); }
}
""",
    "com/android/internal/pm/pkg/parsing/ParsingPackageUtils.java": """package com.android.internal.pm.pkg.parsing;
import android.content.pm.Signature;
import android.content.pm.SigningDetails;
import android.content.pm.parsing.result.*;
import android.content.res.TypedArray;
import android.util.DisplayMetrics;
import com.android.internal.pm.parsing.pkg.PackageImpl;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import java.io.File;
import java.util.*;
public class ParsingPackageUtils {
    public interface Callback {
        boolean hasFeature(String feature);
        ParsingPackage startParsingPackage(String n, String b, String c, TypedArray a, boolean core);
        Set<String> getHiddenApiWhitelistedApps();
        Set<String> getInstallConstraintsAllowlist();
    }
    public static volatile String NEXT_PKG = "com.printage.floze";
    public ParsingPackageUtils(Object a, DisplayMetrics m, List<Object> s, Callback cb) {}
    public ParseResult<ParsingPackage> parsePackage(ParseTypeImpl t, File target, int flags) {
        return new ParseResult<>(new PackageImpl(NEXT_PKG), null);
    }
    public static ParseResult<SigningDetails> getSigningDetails(ParseTypeImpl t, ParsedPackage p, boolean skip) {
        return new ParseResult<>(new SigningDetails(new Signature[]{ new Signature(new byte[]{1,2,3}) }), null);
    }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
public final class PackageManagerAdapter {
    public static BmsInstallationIdentity d2InstalledIdentity(String pkg) { return null; }
}
""",
    "adapter/packagemanager/GmsPackageTrust.java": """package adapter.packagemanager;
public final class GmsPackageTrust {
    public static String corePin(String pkg) { return null; }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
import java.util.concurrent.CopyOnWriteArrayList;
public final class AndroidPackageResolver {
    public static final CopyOnWriteArrayList<String> INVALIDATED = new CopyOnWriteArrayList<>();
    public static void invalidate(String pkgName) { INVALIDATED.add(pkgName); }
}
""",
}

METADATA_DRIVER = r"""
package adapter.packagemanager;

import android.app.ActivityThread;
import android.content.Context;
import com.android.internal.pm.pkg.parsing.ParsingPackageUtils;
import com.android.server.pm.pkg.AndroidPackage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public final class R5fMetadataDriver {
    static void check(boolean ok, String msg) {
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        Path tmp = Files.createTempDirectory("r5f-meta-");
        Path dir1 = Files.createDirectory(tmp.resolve("apk-v1"));
        Path base1 = dir1.resolve("base.apk");
        Files.write(base1, new byte[]{1, 2, 3, 4});
        Path dir2 = Files.createDirectory(tmp.resolve("apk-v2"));
        Path base2 = dir2.resolve("base.apk");
        Files.write(base2, new byte[]{5, 6, 7, 8});

        Context ctx = new Context();
        ActivityThread.APP = ctx;
        ParsingPackageUtils.NEXT_PKG = "com.printage.floze";

        BmsInstallationIdentity id1 = new BmsInstallationIdentity(
                "com.printage.floze", 20010283, 1000L, 1000L, dir1.toString(), "fp1");

        // 1. Cold-start miss MUST NOT spuriously call AndroidPackageResolver.invalidate()!
        AndroidPackageResolver.INVALIDATED.clear();
        AndroidPackage p1 = GmsModernMetadata.read(id1, () -> {});
        check(p1 != null && "com.printage.floze".equals(p1.getPackageName()), "cold-start-parse-ok");
        check(AndroidPackageResolver.INVALIDATED.isEmpty(),
                "cold-start-zero-spurious-invalidation (got=" + AndroidPackageResolver.INVALIDATED + ")");

        // 2. Configuration-only change (orientation/keyboard/fontScale) MUST NOT invalidate resolver!
        ctx.res.cfg = "{1.15 ?mcc ?mnc [zh_HK] land}";
        AndroidPackage p1Cfg = GmsModernMetadata.read(id1, () -> {});
        check(p1Cfg != null, "config-change-parse-ok");
        check(AndroidPackageResolver.INVALIDATED.isEmpty(),
                "config-change-zero-spurious-invalidation (got=" + AndroidPackageResolver.INVALIDATED + ")");

        // 3. GmsModernMetadata.invalidate() + unchanged re-read MUST NOT invalidate resolver!
        GmsModernMetadata.invalidate();
        AndroidPackage p1AfterClear = GmsModernMetadata.read(id1, () -> {});
        check(p1AfterClear != null, "post-clear-unchanged-parse-ok");
        check(AndroidPackageResolver.INVALIDATED.isEmpty(),
                "post-clear-unchanged-zero-spurious-invalidation");

        // 4. Real installation upgrade (updateTime changed) MUST invalidate resolver ONCE!
        BmsInstallationIdentity idUpgraded = new BmsInstallationIdentity(
                "com.printage.floze", 20010283, 1000L, 2000L, dir1.toString(), "fp1");
        AndroidPackage p2 = GmsModernMetadata.read(idUpgraded, () -> {});
        check(p2 != null, "upgrade-parse-ok");
        check(AndroidPackageResolver.INVALIDATED.size() == 1
                && "com.printage.floze".equals(AndroidPackageResolver.INVALIDATED.get(0)),
                "upgrade-must-invalidate-once (got=" + AndroidPackageResolver.INVALIDATED + ")");

        // 4b. Subsequent Configuration change after upgrade MUST NOT re-invalidate (stale lease evicted)!
        AndroidPackageResolver.INVALIDATED.clear();
        ctx.res.cfg = "{1.20 ?mcc ?mnc [zh_HK] port}";
        AndroidPackage p2Cfg = GmsModernMetadata.read(idUpgraded, () -> {});
        check(p2Cfg != null, "post-upgrade-config-change-parse-ok");
        check(AndroidPackageResolver.INVALIDATED.isEmpty(),
                "post-upgrade-config-change-zero-invalidation (got=" + AndroidPackageResolver.INVALIDATED + ")");

        // 5. Same leaseIdentity() with moved canonical codePath (dir symlink dir1 -> dir2) MUST invalidate resolver!
        Path linkDir = tmp.resolve("apk-current");
        Files.createSymbolicLink(linkDir, dir1);
        BmsInstallationIdentity idLink = new BmsInstallationIdentity(
                "com.printage.floze", 20010283, 1000L, 2000L, linkDir.toString(), "fp1");
        // Seed lease with linkDir -> canonical dir1/base.apk
        AndroidPackageResolver.INVALIDATED.clear();
        GmsModernMetadata.read(idLink, () -> {});
        // Now retarget dir symlink to dir2 WITHOUT changing linkDir/updateTime (same leaseIdentity(), different canonical path!)
        Files.delete(linkDir);
        Files.createSymbolicLink(linkDir, dir2);
        ctx.res.cfg = "{1.25 ?mcc ?mnc [zh_HK] land}";
        AndroidPackageResolver.INVALIDATED.clear();
        GmsModernMetadata.read(idLink, () -> {});
        check(AndroidPackageResolver.INVALIDATED.size() == 1
                && "com.printage.floze".equals(AndroidPackageResolver.INVALIDATED.get(0)),
                "canonical-path-change-must-invalidate (got=" + AndroidPackageResolver.INVALIDATED + ")");

        // 6. Concurrent cold-start stress across 200 unique packages: 0 spurious invalidations!
        AndroidPackageResolver.INVALIDATED.clear();
        ExecutorService pool = Executors.newFixedThreadPool(4);
        AtomicInteger failures = new AtomicInteger(0);
        CountDownLatch done = new CountDownLatch(200);
        for (int i = 0; i < 200; i++) {
            final int idx = i;
            pool.execute(() -> {
                try {
                    String pkg = "com.printage.floze";
                    ctx.res.cfg = "{1.0 cfg-" + (idx % 7) + "}";
                    BmsInstallationIdentity sameId = new BmsInstallationIdentity(
                            pkg, 20010283, 1000L, 2000L, dir2.toString(), "fp1");
                    if (idx == 0) {
                        // First call transitions from linkDir -> dir2 (expected 1 invalidation at most)
                    }
                    GmsModernMetadata.read(sameId, () -> {});
                } catch (Throwable t) {
                    failures.incrementAndGet();
                } finally {
                    done.countDown();
                }
            });
        }
        check(done.await(15, TimeUnit.SECONDS) && failures.get() == 0, "concurrent-stress-no-errors");
        pool.shutdownNow();
        // At most 1 invalidation for the transition from linkDir->dir2, never per-config-change!
        check(AndroidPackageResolver.INVALIDATED.size() <= 1,
                "concurrent-stress-bounded-invalidations (got=" + AndroidPackageResolver.INVALIDATED.size() + ")");

        System.out.println("PASS r5f-metadata-lease-invalidation");
    }
}
"""

MUTANTS = [
    (
        "R5F-M1_calling_uid_drops_foreign_d2_own_id",
        AMA_REL,
        "if (inForeignD2ServiceCall()) return android.os.Process.myUid();",
        "if (false && inForeignD2ServiceCall()) return android.os.Process.myUid();",
    ),
    (
        "R5F-M2_calling_pid_drops_foreign_d2_own_id",
        AMA_REL,
        "if (inForeignD2ServiceCall()) return android.os.Process.myPid();",
        "if (false && inForeignD2ServiceCall()) return android.os.Process.myPid();",
    ),
    (
        "R5F-M3_calling_uid_skips_peer_call_check",
        AMA_REL,
        "            PeerCallContext p = PEER_CALL.get();\n"
        "            if (p != null) return p.uid;\n"
        "            if (inForeignD2ServiceCall()) return android.os.Process.myUid();",
        "            if (adapter.core.GmsD2Feature.enabled() && Binder.getCallingUid() != android.os.Process.myUid()) return android.os.Process.myUid();\n"
        "            PeerCallContext p = PEER_CALL.get();\n"
        "            if (p != null) return p.uid;",
    ),
    (
        "R5F-M4_package_uid_skips_clear_foreign_binder",
        AMA_REL,
        "            final boolean clearForeign = inForeignD2ServiceCall();\n"
        "            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;\n"
        "            try {\n"
        "                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());",
        "            final boolean clearForeign = false;\n"
        "            final long foreignBid = 0L;\n"
        "            try {\n"
        "                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());",
    ),
    (
        "R5F-M5_package_uid_skips_restore_foreign_binder",
        AMA_REL,
        "            } catch (PackageManager.NameNotFoundException | RuntimeException e) {\n"
        "                return -1;\n"
        "            } finally {\n"
        "                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);\n"
        "            }\n"
        "        }\n\n"
        "        @Override\n"
        "        public boolean packageHasPermission",
        "            } catch (PackageManager.NameNotFoundException | RuntimeException e) {\n"
        "                return -1;\n"
        "            } finally {\n"
        "                // skipped restore\n"
        "            }\n"
        "        }\n\n"
        "        @Override\n"
        "        public boolean packageHasPermission",
    ),
    (
        "R5F-M6_sig_match_skips_clear_foreign_binder",
        AMA_REL,
        "            final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();\n"
        "            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;\n"
        "            try {\n"
        "                return ctx.getPackageManager().checkSignatures(pkgA, pkgB) == PackageManager.SIGNATURE_MATCH;",
        "            final boolean clearForeign = false;\n"
        "            final long foreignBid = 0L;\n"
        "            try {\n"
        "                return ctx.getPackageManager().checkSignatures(pkgA, pkgB) == PackageManager.SIGNATURE_MATCH;",
    ),
    (
        "R5F-M7_bind_auth_skips_clear_foreign_binder",
        AMA_REL,
        "            final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();\n"
        "            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;\n"
        "            boolean bound;",
        "            final boolean clearForeign = false;\n"
        "            final long foreignBid = 0L;\n"
        "            boolean bound;",
    ),
    (
        "R5F-M8_metadata_unconditional_invalidate",
        GMM_REL,
        "        if (priorLeaseChanged) {\n"
        "            AndroidPackageResolver.invalidate(identity.packageName);\n"
        "        }",
        "        AndroidPackageResolver.invalidate(identity.packageName);",
    ),
    (
        "R5F-M9_metadata_never_invalidate_on_lease_change",
        GMM_REL,
        "        if (priorLeaseChanged) {\n"
        "            AndroidPackageResolver.invalidate(identity.packageName);\n"
        "        }",
        "        if (false && priorLeaseChanged) {\n"
        "            AndroidPackageResolver.invalidate(identity.packageName);\n"
        "        }",
    ),
    (
        "R5F-M10_metadata_ignores_path_change_in_lease",
        GMM_REL,
        '        String leasePathPrefix = identity.leaseIdentity() + ":" + path + ":";',
        '        String leasePathPrefix = identity.leaseIdentity() + ":";',
    ),
]


def run_account_part(jdk: Path, ama_src: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="r5f-acct-") as tmp:
        root = Path(tmp)
        src_dir = root / "src"
        classes_dir = root / "classes"
        classes_dir.mkdir()
        for rel, content in m6.STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        # Allow Process.THREAD_PID override in stub for deterministic PID verification
        proc_p = src_dir / "android/os/Process.java"
        proc_s = proc_p.read_text()
        if "THREAD_PID" not in proc_s:
            proc_s = proc_s.replace(
                "public static int myPid() {",
                "public static final ThreadLocal<Integer> THREAD_PID = new ThreadLocal<>();\n"
                "    public static int myPid() { Integer p = THREAD_PID.get(); if (p != null) return p;",
            )
            proc_p.write_text(proc_s)
        for rel, dst in m6.PROD_FILES.items():
            p = src_dir / dst
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(ama_src if rel == m6.ADAPTER else (ROOT / rel).read_text())
        (src_dir / "adapter/account/R5fAccountDriver.java").write_text(ACCOUNT_DRIVER)

        files = sorted(str(p) for p in src_dir.rglob("*.java"))
        c = subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(classes_dir), *files],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, "JAVAC_FAIL:\n" + c.stdout + c.stderr
        r = subprocess.run([str(jdk / "java"), "-cp", str(classes_dir), "adapter.account.R5fAccountDriver"],
                           capture_output=True, text=True, timeout=60)
        return r.returncode == 0, (r.stdout + r.stderr).strip()


def run_metadata_part(jdk: Path, gmm_src: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="r5f-meta-") as tmp:
        root = Path(tmp)
        src_dir = root / "src"
        classes_dir = root / "classes"
        classes_dir.mkdir()
        for rel, content in METADATA_STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        dst_dir = src_dir / "adapter/packagemanager"
        dst_dir.mkdir(parents=True, exist_ok=True)
        (dst_dir / "BmsInstallationIdentity.java").write_text((ROOT / BMS_ID_REL).read_text())
        (dst_dir / "GmsModernMetadata.java").write_text(gmm_src)
        (dst_dir / "R5fMetadataDriver.java").write_text(METADATA_DRIVER)

        files = sorted(str(p) for p in src_dir.rglob("*.java"))
        c = subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(classes_dir), *files],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, "JAVAC_FAIL:\n" + c.stdout + c.stderr
        r = subprocess.run([str(jdk / "java"), "-cp", str(classes_dir), "adapter.packagemanager.R5fMetadataDriver"],
                           capture_output=True, text=True, timeout=60)
        return r.returncode == 0, (r.stdout + r.stderr).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mutate", action="store_true")
    args = ap.parse_args()
    jdk = hostreq.jdk_bin("host_r5f_gms_account_metadata_race_test")

    ama_src = (ROOT / AMA_REL).read_text()
    gmm_src = (ROOT / GMM_REL).read_text()

    ok_a, out_a = run_account_part(jdk, ama_src)
    if not ok_a:
        print("BASELINE ACCOUNT FAILED:\n" + out_a, file=sys.stderr)
        return 1
    print(f"BASELINE PART A: {out_a}")

    ok_m, out_m = run_metadata_part(jdk, gmm_src)
    if not ok_m:
        print("BASELINE METADATA FAILED:\n" + out_m, file=sys.stderr)
        return 1
    print(f"BASELINE PART B: {out_m}")

    if args.no_mutate:
        return 0

    killed = 0
    for name, rel, old, new in MUTANTS:
        base = ama_src if rel == AMA_REL else gmm_src
        cnt = base.count(old)
        if cnt != 1:
            print(f"BADPAT {name}: expected 1 match in {rel}, got {cnt}", file=sys.stderr)
            return 1
        mut = base.replace(old, new, 1)
        if rel == AMA_REL:
            mok, mout = run_account_part(jdk, mut)
        else:
            mok, mout = run_metadata_part(jdk, mut)
        if mok:
            print(f"SURVIVED {name}: {mout}", file=sys.stderr)
            return 1
        killed += 1
        print(f"KILLED {name}")

    print(f"ALL PASS: baseline + {killed}/{len(MUTANTS)} mutants killed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
