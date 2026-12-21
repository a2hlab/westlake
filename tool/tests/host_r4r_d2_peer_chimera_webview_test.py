#!/usr/bin/env python3
# host-suite: darwin-safe
"""Behavioral host test and mutation suite for r4r:
  1. Boundary A: scoped remote D2 peer metadata lookup inside an admitted Triad host
     (GmsPackageQueries.remotePeerRecordCandidate / admittedRemotePeerRecord +
     PackageManagerAdapter.readAdmittedPackageMinimalRecord).
  2. Boundary B1: GMS single-process provider hosting under D2 (D2ServiceRouter.hostProcess
     for GMS .persistent/.ui providers in GmsProviderRuntime.publish & target, without
     collapsing non-GMS process isolation).
  3. Boundary B2: fail-closed public admission for official GMS's manifest-public,
     zero-permission Chimera provider (com.google.android.gms.chimera / com.google.android.chimera)
     while keeping GmsPackageTrust.provider() strictly Triad-only.
  4. WebView / TikTok InstallSourceLogic under M403/D2 (PackageManagerAdapter.ohApplicationInfoJson).

Run: python3 tool/tests/host_r4r_d2_peer_chimera_webview_test.py [--selftest-mutations]
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

P = "src/framework/app-bridge/package-manager/java/"
A = "src/framework/app-bridge/activity/java/"
C = "src/framework/app-bridge/contentprovider/java/"

QUERIES = P + "GmsPackageQueries.java"
TRUST = P + "GmsPackageTrust.java"
IDENTITY = P + "BmsInstallationIdentity.java"
RECORD = P + "BmsMinimalPackageRecord.java"
VISIBILITY = P + "GmsPackageVisibility.java"
PMA = P + "PackageManagerAdapter.java"
LOGIC = P + "InstallSourceLogic.java"
RUNTIME = C + "GmsProviderRuntime.java"
CLIENT = C + "D2ProviderClient.java"
ROUTER = A + "D2ServiceRouter.java"
TRANSPORT = A + "D2HandleTransport.java"
OP = A + "D2OperationPermission.java"
POLICY = C + "GservicesProviderPolicy.java"

REAL_FILES = [
    QUERIES, TRUST, IDENTITY, VISIBILITY, LOGIC,
    RUNTIME, CLIENT, ROUTER, TRANSPORT, OP, POLICY,
]

MUTANTS = [
    (
        "R4R_A1_remote_peer_skips_auth",
        QUERIES,
        "                && adapter.activity.D2OperationPermission.authenticatedPackage() != null;",
        "                && true;",
    ),
    (
        "R4R_A2_remote_peer_skips_visibility",
        QUERIES,
        "            View view = new View(peerId, route.m403(), route.d2(), route.targetUser());\n"
        "            if (!view.visible(name)) {\n"
        "                return absent;\n"
        "            }",
        "            View view = new View(peerId, route.m403(), route.d2(), route.targetUser());",
    ),
    (
        "R4R_A3_remote_peer_skips_snapshot_recheck",
        QUERIES,
        "            GmsBmsCatalogue.Entry target = view.entries.get(name);\n"
        "            view.requireSnapshotCurrent();\n"
        "            return target == null ? absent",
        "            GmsBmsCatalogue.Entry target = view.entries.get(name);\n"
        "            // skipped snapshot recheck\n"
        "            return target == null ? absent",
    ),
    (
        "R4R_A4_remote_peer_route_missing",
        PMA,
        "        if (GmsPackageQueries.remotePeerRecordCandidate(route))\n"
        "            return GmsPackageQueries.admittedRemotePeerRecord(packageName, route);",
        "        // removed remote peer route",
    ),
    (
        "R4R_B1_publish_rejects_gms_persistent",
        RUNTIME,
        "||(!session.process.equals(holder.info.processName)&&!session.process.equals(D2ServiceRouter.hostProcess(true,holder.info.packageName,holder.info.processName))))",
        "||!session.process.equals(holder.info.processName))",
    ),
    (
        "R4R_B2_target_wrong_gms_process",
        RUNTIME,
        "return new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),authority,D2ServiceRouter.hostProcess(true,r.identity.packageName,r.info.processName),r.info.exported,null);",
        "return new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),authority,r.info.processName,r.info.exported,null);",
    ),
    (
        "R4R_B3_chimera_allows_any_authority",
        TRUST,
        "                || !isPublicGmsChimeraAuthority(authority)\n",
        "                || false\n",
    ),
    (
        "R4R_B4_chimera_allows_spoofed_triad",
        TRUST,
        "                || corePin(caller.packageName) != null) {",
        "                || false) {",
    ),
    (
        "R4R_B5_chimera_allows_spoofed_gms",
        TRUST,
        "                    && signedCore(\"com.google.android.gms\", owner.uid, m403);",
        "                    && true;",
    ),
    (
        "R4R_B6_chimera_allows_disabled_caller",
        TRUST,
        "            boolean allowed = callerEntry != null && callerEntry.enabled\n",
        "            boolean allowed = callerEntry != null\n",
    ),
    (
        "R4R_B7_chimera_skips_client_pin",
        TRUST,
        "                && gmsPin != null && gmsPin.equals(owner.signerFingerprint);",
        "                && gmsPin != null;",
    ),
    (
        "R4R_W1_webview_still_hits_bms",
        PMA,
        "        if (route.m403() && (adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) != null\n"
        "                || AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName))) {\n"
        "            return null;\n"
        "        }",
        "        // removed preinstalled short-circuit",
    ),
    (
        "R4R_W2_install_source_throws_on_foreign",
        PMA,
        "            if (route.m403() && !route.admitted()\n"
        "                    && \"UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA\".equals(denied.getMessage())) {\n"
        "                return null;\n"
        "            }",
        "            // removed foreign install-source fallback",
    ),
]


def extract_method(text, signature):
    start = text.index(signature)
    token = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = token.sub(lambda m: " " * len(m.group()), text)
    brace = clean.index("{", start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise ValueError("unclosed method: " + signature)


STUBS = {
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/Binder.java": """package android.os;
public class Binder implements IBinder {
    public static volatile int callingUid = 20010053;
    public static volatile int callingPid = 1001;
    public static int getCallingUid() { return callingUid; }
    public static int getCallingPid() { return callingPid; }
}
""",
    "android/os/Process.java": """package android.os;
public final class Process {
    public static final int INVALID_UID = -1;
    public static volatile int uid = 20010053;
    public static volatile int pid = 1001;
    public static int myUid() { return uid; }
    public static int myPid() { return pid; }
}
""",
    "android/os/UserHandle.java": """package android.os;
public final class UserHandle {
    public static final int USER_CURRENT = -2, USER_CURRENT_OR_SELF = -3;
    public static int getUserId(int uid) { return uid / 100000; }
}
""",
    "android/content/IContentProvider.java": "package android.content; import android.os.IBinder; public interface IContentProvider { IBinder asBinder(); }",
    "android/content/ContentProviderNative.java": "package android.content; import android.os.IBinder; public final class ContentProviderNative { public static IContentProvider asInterface(IBinder b) { return b == null ? null : () -> b; } }",
    "android/content/pm/ApplicationInfo.java": "package android.content.pm; public class ApplicationInfo { public String packageName; public int uid; public boolean enabled = true; }",
    "android/content/pm/ProviderInfo.java": """package android.content.pm;
public class ProviderInfo {
    public String authority, name, packageName, processName;
    public String readPermission, writePermission;
    public boolean exported = true, enabled = true, forceUriPermissions;
    public Object[] pathPermissions;
    public ApplicationInfo applicationInfo = new ApplicationInfo();
}
""",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public static final int MATCH_SYSTEM_ONLY = 0x100000; }",
    "android/app/Application.java": "package android.app; public class Application {}",
    "android/app/AppOpsManager.java": "package android.app; public final class AppOpsManager { public static final int OP_NONE = -1; public static int permissionToOpCode(String p) { return OP_NONE; } }",
    "android/permission/PermissionManager.java": "package android.permission; public final class PermissionManager { public static void setD2ThreadPermissionCheck(java.util.function.ToIntFunction<String> check) {} }",
    "android/app/ContentProviderHolder.java": """package android.app;
import android.content.IContentProvider;
import android.content.pm.ProviderInfo;
import android.os.IBinder;
public class ContentProviderHolder {
    public ProviderInfo info;
    public IContentProvider provider;
    public IBinder connection;
    public boolean noReleaseNeeded;
    public ContentProviderHolder(ProviderInfo info) { this.info = info; }
}
""",
    "android/app/ActivityThread.java": """package android.app;
public final class ActivityThread {
    public static volatile String pkg = "com.google.android.gms";
    public static String currentPackageName() { return pkg; }
    public static Application currentApplication() { return new Application(); }
}
""",
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception { public JSONException(String m) { super(m); } }",
    "org/json/JSONObject.java": """package org.json;
public class JSONObject {
    public JSONObject() {}
    public JSONObject(String s) throws JSONException { if (s == null || s.isEmpty()) throw new JSONException("empty"); }
    public JSONObject put(String k, Object v) throws JSONException { return this; }
    public JSONObject getJSONObject(String k) throws JSONException { return this; }
    public Object get(String k) throws JSONException { return Boolean.TRUE; }
    public long getLong(String k) throws JSONException { return 1L; }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import java.util.*;
public class AndroidPackage {
    public final Set<String> queries = new HashSet<>();
    public final Set<String> permissions = new HashSet<>();
    public final Set<String> protectedBroadcasts = new HashSet<>();
    public boolean forceQueryable = false;
    public int targetSdk = 35;
    public Set<String> getQueriesPackages() { return queries; }
    public Set<String> getRequestedPermissions() { return permissions; }
    public Set<String> getProtectedBroadcasts() { return protectedBroadcasts; }
    public Set<String> getUsesLibraries() { return Collections.emptySet(); }
    public Set<String> getUsesOptionalLibraries() { return Collections.emptySet(); }
    public Set<String> getLibraryNames() { return Collections.emptySet(); }
    public int getTargetSdkVersion() { return targetSdk; }
    public boolean isForceQueryable() { return forceQueryable; }
}
""",
    "adapter/webview/PreinstalledApkInfoBuilder.java": """package adapter.webview;
import java.util.*;
public final class PreinstalledApkInfoBuilder {
    public static final Set<String> preinstalled = new HashSet<>();
    public static String apkPathFor(String name) {
        return preinstalled.contains(name) ? "/system/android/priv-app/" + name + ".apk" : null;
    }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
import java.util.*;
public final class AndroidPackageResolver {
    public static final String PLATFORM_PACKAGE = "android";
    public static final Set<String> resolvable = new HashSet<>();
    public static boolean canResolve(String name) { return resolvable.contains(name); }
    public static boolean canResolve(String name, PackageManagerAdapter.PackageReadRoute r) { return resolvable.contains(name); }
    public static boolean verifiedPreinstalledApk(String name) { return resolvable.contains(name); }
    public static boolean isSystemPartition(String p) { return p != null && p.startsWith("/system/"); }
    public static boolean isEnabledNow(android.content.pm.ProviderInfo i) { return i != null && i.enabled; }
}
""",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public final class GmsM403Flags {
    public static volatile boolean on = true;
    public static boolean anyEnabled() { return on; }
    public static boolean visibility() { return on; }
    public static boolean content() { return on; }
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.packagemanager.BmsInstallationIdentity;
import android.os.IBinder;
import java.io.IOException;
public final class GmsM403Runtime {
    public static volatile BmsInstallationIdentity own;
    public static volatile String processOverride;
    public static volatile D2HandleTransport.EndpointFactory<IBinder> registeredFactory;
    public static volatile D2ServiceRouter.Target registeredTarget;
    public static volatile D2ServiceRouter.Target openedTarget;
    public static volatile D2HandleTransport<IBinder> customTransport;
    public static String preparedPackageName() { return own == null ? null : own.packageName; }
    public static BmsInstallationIdentity principal() { return own; }
    public static BmsInstallationIdentity principal(boolean m403) { return own; }
    public static void markProvidersUsed() {}
    public static Session session() { return new Session(); }
    public static final class Session {
        public final BmsInstallationIdentity identity = own;
        public final String process = processOverride != null ? processOverride : own.packageName;
        public final int user = android.os.UserHandle.getUserId(own.uid);
        public void requireCurrent() {}
    }
    public static D2HandleTransport<IBinder> transport() {
        if (customTransport != null) return customTransport;
        return new D2HandleTransport<IBinder>() {
            public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target, String action) throws IOException {
                openedTarget = target;
                throw new IOException("endpoint offline");
            }
            public Registration register(Kind kind, D2ServiceRouter.Target target, EndpointFactory<IBinder> factory) {
                registeredTarget = target;
                registeredFactory = factory;
                return () -> {};
            }
        };
    }
}
""",
    "adapter/activity/D2Channel.java": """package adapter.activity;
final class D2Channel {
    static final class Receipt {
        boolean isCurrent(D2Channel c) { return false; }
        boolean matchesTarget() { return false; }
        Object target() { throw new AssertionError(); }
        void retire() {}
    }
    Receipt claimInbound(Object s, D2ServiceRouter.Peer p, Object r, Object t) { throw new AssertionError(); }
    <T> T checkAuthority(java.util.concurrent.Callable<T> c) throws java.io.IOException {
        try { return c.call(); } catch (Exception e) { throw new java.io.IOException(e); }
    }
    void close() {}
}
""",
    "adapter/activity/D2RemoteServiceBindings.java": """package adapter.activity;
import android.app.Application;
public final class D2RemoteServiceBindings {
    public static Object startAndGetListenerIdentity(Application app, String process) { return new Object(); }
    public static boolean isCurrentListener(Object id) { return id != null; }
}
""",
    "adapter/activity/D2AndroidHandleTransport.java": """package adapter.activity;
import android.os.IBinder;
import java.io.IOException;
public final class D2AndroidHandleTransport {
    public static D2HandleTransport.Registration register(
            D2HandleTransport<IBinder> t, D2HandleTransport.Kind k, D2ServiceRouter.Target target,
            D2HandleTransport.EndpointFactory<IBinder> factory, Object listenerId) throws IOException {
        return t.register(k, target, factory);
    }
}
""",
    "adapter/packagemanager/BmsMinimalPackageRecord.java": """package adapter.packagemanager;
public record BmsMinimalPackageRecord(Status status, BmsInstallationIdentity identity, boolean enabled, long versionCode) {
    public enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    static BmsMinimalPackageRecord failed(Status s) { return new BmsMinimalPackageRecord(s, null, false, 0); }
    String applicationInfoJson() { return status == Status.PRESENT ? "{\\"name\\":\\"" + identity.packageName + "\\"}" : null; }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
class GmsBmsCatalogue {
    static class Entry {
        final BmsInstallationIdentity identity;
        boolean enabled = true;
        long versionCode;
        String fingerprint;
        Entry(BmsInstallationIdentity i, boolean e, long v, String f) { identity = i; enabled = e; versionCode = v; fingerprint = f; }
    }
    static final Map<String, Entry> rows = new LinkedHashMap<>();
    static volatile boolean catalogueDenied = false;
    static volatile Runnable onCurrent = null;
    static int reads = 0;
    static GmsBmsCatalogue current() { return current(true); }
    static GmsBmsCatalogue current(boolean m403) {
        reads++;
        Runnable hook = onCurrent;
        if (hook != null) hook.run();
        if (catalogueDenied) throw new IllegalStateException("BMS catalogue unavailable");
        return new GmsBmsCatalogue();
    }
    Entry get(String name) { return rows.get(name); }
    List<Entry> all() { return new ArrayList<>(rows.values()); }
}
""",
    "adapter/packagemanager/GmsModernMetadata.java": """package adapter.packagemanager;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.util.*;
final class GmsModernMetadata {
    static final Map<String, AndroidPackage> apks = new HashMap<>();
    static File committedBase(BmsInstallationIdentity id) { return new File(id.codePath, "base.apk"); }
    static AndroidPackage read(BmsInstallationIdentity id, Runnable recheck) { recheck.run(); return apks.get(id.packageName); }
    static AndroidPackage readPinnedForeign(BmsInstallationIdentity id, long v, Runnable recheck) { return read(id, recheck); }
    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity id, long v) { return null; }
    static boolean componentsMatch(AndroidPackage a, AndroidPackage b, Set<String> pb) { return false; }
}
""",
    "adapter/packagemanager/GmsProviderDirectory.java": """package adapter.packagemanager;
import android.content.pm.ProviderInfo;
public final class GmsProviderDirectory {
    public static volatile Resolved selected;
    public static volatile boolean ordinary = false;
    public static boolean ordinaryAcquisition() { return ordinary; }
    public static Resolved resolve(String auth) { return selected; }
    public static Resolved requireResolved(String auth) {
        if (selected == null) throw new SecurityException("missing");
        selected.requireEnabledCurrent();
        return selected;
    }
    public static final class Resolved {
        public ProviderInfo info;
        public BmsInstallationIdentity identity;
        public boolean enabled = true;
        public volatile boolean currentOk = true;
        public void requireEnabledCurrent() {
            if (!enabled || !currentOk) throw new SecurityException("owner revoked/disabled");
            if (!GmsBmsCatalogue.catalogueDenied) {
                identity.requireSame(GmsPackageTrust.currentIdentity(identity.packageName));
            }
        }
    }
}
""",
    "adapter/activity/D2BinderSession.java": """package adapter.activity;
public final class D2BinderSession {
    public static void install(int uid, int pid, String pkg) {
        D2OperationPermission.install(new D2OperationPermission.Scope(
                new D2OperationPermission.Caller() {
                    public int uid() { return uid; }
                    public int pid() { return pid; }
                    public String packageName() { return pkg; }
                    public D2OperationPermission.Decision check(int u, int p, String s) {
                        return D2OperationPermission.Decision.DENIED;
                    }
                },
                "com.google.android.gms", null, uid, pid, false, new D2Channel()));
    }
    public static void clear() { D2OperationPermission.install(null); }
}
""",
}

DRIVER = r"""package adapter.packagemanager;

import adapter.activity.D2BinderSession;
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.contentprovider.GmsProviderRuntime;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.webview.PreinstalledApkInfoBuilder;
import android.app.ActivityThread;
import android.app.ContentProviderHolder;
import android.content.pm.ProviderInfo;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.IOException;
import java.util.*;

public final class R4rRegressionDriver {
    static final String GMS = "com.google.android.gms";
    static final String PLAY = "com.android.vending";
    static final String YT = "com.google.android.youtube";
    static final String TT = "com.zhiliaoapp.musically";
    static final String HIDDEN = "com.example.secret";
    static final String WEBVIEW = "com.google.android.webview";
    static final String CHIMERA = "com.google.android.gms.chimera";
    static final String CHIMERA_ALT = "com.google.android.chimera";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String PLAY_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String YT_PIN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    static final String TT_PIN = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

    static int checks;
    static void check(boolean ok, String why) {
        checks++;
        if (!ok) throw new AssertionError("FAIL: " + why);
    }
    static void denied(Runnable r, String why) {
        try {
            r.run();
        } catch (SecurityException ok) {
            checks++;
            return;
        }
        throw new AssertionError("FAIL (expected SecurityException): " + why);
    }

    static BmsInstallationIdentity addPkg(String pkg, int uid, long ver, String fp, boolean enabled) {
        BmsInstallationIdentity id = new BmsInstallationIdentity(pkg, uid, 100L, 200L, "/data/" + pkg, fp);
        GmsBmsCatalogue.rows.put(pkg, new GmsBmsCatalogue.Entry(id, enabled, ver, fp));
        GmsModernMetadata.apks.computeIfAbsent(pkg, k -> new AndroidPackage());
        return id;
    }

    static ProviderInfo providerInfo(String pkg, String proc, String auth, int uid) {
        ProviderInfo pi = new ProviderInfo();
        pi.name = pkg + ".Provider";
        pi.packageName = pkg;
        pi.processName = proc;
        pi.authority = auth;
        pi.exported = true;
        pi.enabled = true;
        pi.applicationInfo.packageName = pkg;
        pi.applicationInfo.uid = uid;
        return pi;
    }

    public static void main(String[] args) throws Exception {
        var gms = addPkg(GMS, 20010202, 264032035L, GMS_PIN, true);
        var play = addPkg(PLAY, 20010203, 84500000L, PLAY_PIN, true);
        var yt = addPkg(YT, 20010168, 1559900000L, YT_PIN, true);
        var tt = addPkg(TT, 20010177, 2024400000L, TT_PIN, true);
        var hidden = addPkg(HIDDEN, 20010199, 1L, "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc", true);

        // GMS has QUERY_ALL_PACKAGES; YouTube only queries GMS (NOT HIDDEN).
        GmsModernMetadata.apks.get(GMS).permissions.add("android.permission.QUERY_ALL_PACKAGES");
        GmsModernMetadata.apks.get(YT).queries.add(GMS);

        // =========================================================================
        // 1. Boundary A: Scoped remote D2 peer metadata lookup inside GMS host
        // =========================================================================
        Process.uid = gms.uid;
        Process.pid = 1001;
        ActivityThread.pkg = GMS;
        GmsM403Runtime.own = gms;
        GmsM403Runtime.processOverride = GMS;
        GmsBmsCatalogue.catalogueDenied = false;

        var admittedRoute = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true);

        // 1a. Authenticated YouTube D2 peer inside GMS reading ITSELF -> PRESENT, zero native core IPC!
        Binder.callingUid = yt.uid;
        Binder.callingPid = 2002;
        D2BinderSession.install(yt.uid, 2002, YT);
        int beforeCore = PackageManagerAdapter.coreRecordReads;
        BmsMinimalPackageRecord selfRec = PackageManagerAdapter.readAdmittedPackageMinimalRecord(YT, admittedRoute);
        check(selfRec.status() == BmsMinimalPackageRecord.Status.PRESENT
                && selfRec.identity().uid == yt.uid
                && selfRec.versionCode() == 1559900000L
                && PackageManagerAdapter.coreRecordReads == beforeCore,
                "A1: authenticated YouTube peer reads own BMS record without lending GMS native IPC");

        // 1b. Authenticated YouTube peer reading GMS (declared in YouTube <queries>) -> PRESENT
        BmsMinimalPackageRecord gmsRec = PackageManagerAdapter.readAdmittedPackageMinimalRecord(GMS, admittedRoute);
        check(gmsRec.status() == BmsMinimalPackageRecord.Status.PRESENT && gmsRec.identity().uid == gms.uid,
                "A2: authenticated peer reads package declared in its own <queries>");

        // 1c. Authenticated YouTube peer reading HIDDEN (visible to GMS, NOT YouTube) -> ABSENT!
        BmsMinimalPackageRecord hiddenRec = PackageManagerAdapter.readAdmittedPackageMinimalRecord(HIDDEN, admittedRoute);
        check(hiddenRec.status() == BmsMinimalPackageRecord.Status.ABSENT,
                "A3: remote peer CANNOT borrow GMS QUERY_ALL_PACKAGES to read hidden package");

        // 1d. Unscoped remote caller (no D2OperationPermission scope) -> candidate=false & DENIED!
        D2BinderSession.clear();
        check(!GmsPackageQueries.remotePeerRecordCandidate(admittedRoute),
                "A4a: unscoped remotePeerRecordCandidate is false");
        BmsMinimalPackageRecord unscoped = PackageManagerAdapter.readAdmittedPackageMinimalRecord(YT, admittedRoute);
        check(unscoped.status() == BmsMinimalPackageRecord.Status.DENIED,
                "A4b: unscoped foreign Binder caller is DENIED");

        // 1e. Mid-read BMS catalogue drift -> requireSnapshotCurrent rejects as DENIED!
        D2BinderSession.install(yt.uid, 2002, YT);
        GmsBmsCatalogue.reads = 0;
        GmsBmsCatalogue.onCurrent = () -> {
            if (GmsBmsCatalogue.reads == 4) {
                GmsBmsCatalogue.rows.put(HIDDEN, new GmsBmsCatalogue.Entry(
                        new BmsInstallationIdentity(HIDDEN, 20010199, 999L, 999L, "/data/" + HIDDEN, "dd"), true, 2L, "dd"));
            }
        };
        BmsMinimalPackageRecord snapDrift = PackageManagerAdapter.readAdmittedPackageMinimalRecord(YT, admittedRoute);
        GmsBmsCatalogue.onCurrent = null;
        GmsBmsCatalogue.rows.put(HIDDEN, new GmsBmsCatalogue.Entry(hidden, true, 1L, "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"));
        check(snapDrift.status() == BmsMinimalPackageRecord.Status.DENIED,
                "A5a: mid-read BMS catalogue drift rejected by requireSnapshotCurrent");

        // 1f. Forged / mismatched peer UID in BMS catalogue -> DENIED!
        D2BinderSession.install(yt.uid, 2002, YT);
        var savedYt = GmsBmsCatalogue.rows.get(YT);
        GmsBmsCatalogue.rows.put(YT, new GmsBmsCatalogue.Entry(
                new BmsInstallationIdentity(YT, 20010999, 100L, 200L, "/data/" + YT, YT_PIN), true, 1L, YT_PIN));
        BmsMinimalPackageRecord uidDrift = PackageManagerAdapter.readAdmittedPackageMinimalRecord(YT, admittedRoute);
        check(uidDrift.status() == BmsMinimalPackageRecord.Status.DENIED,
                "A5: BMS UID mismatch for authenticated peer is DENIED");
        GmsBmsCatalogue.rows.put(YT, savedYt);

        // 1f. Same-UID remote PID (callingUid == myUid, callingPid != myPid) -> DENIED!
        Binder.callingUid = gms.uid;
        Binder.callingPid = 9999;
        D2BinderSession.install(gms.uid, 9999, "com.google.android.gsf");
        BmsMinimalPackageRecord sameUidRemote = PackageManagerAdapter.readAdmittedPackageMinimalRecord(GMS, admittedRoute);
        check(sameUidRemote.status() == BmsMinimalPackageRecord.Status.DENIED,
                "A6: same-UID remote PID cannot use remote peer shortcut and stays DENIED");
        D2BinderSession.clear();
        Binder.callingUid = gms.uid;
        Binder.callingPid = 1001;

        // =========================================================================
        // 2. Boundary B1: GMS single-process provider hosting (.persistent -> gms)
        // =========================================================================
        ProviderInfo chimeraPi = providerInfo(GMS, "com.google.android.gms.persistent", CHIMERA, gms.uid);
        GmsProviderDirectory.Resolved chimeraResolved = new GmsProviderDirectory.Resolved();
        chimeraResolved.info = chimeraPi;
        chimeraResolved.identity = gms;
        chimeraResolved.enabled = true;
        GmsProviderDirectory.selected = chimeraResolved;

        ContentProviderHolder chimeraHolder = new ContentProviderHolder(chimeraPi);
        chimeraHolder.provider = () -> new Binder();
        GmsM403Runtime.registeredFactory = null;
        GmsM403Runtime.registeredTarget = null;
        GmsProviderRuntime.publish(CHIMERA, chimeraHolder);
        check(GmsM403Runtime.registeredFactory != null, "B1a: GMS .persistent Chimera provider published in main GMS process");
        check(GMS.equals(GmsM403Runtime.registeredTarget.process),
                "B1b: GMS .persistent provider target normalized to single host process com.google.android.gms");

        // Non-GMS package (Play Store) with :background process MUST still be rejected on main process!
        Process.uid = play.uid;
        GmsM403Runtime.own = play;
        GmsM403Runtime.processOverride = PLAY;
        ProviderInfo playBgPi = providerInfo(PLAY, PLAY + ":background", "com.android.vending.bg", play.uid);
        ContentProviderHolder playBgHolder = new ContentProviderHolder(playBgPi);
        playBgHolder.provider = () -> new Binder();
        denied(() -> GmsProviderRuntime.publish("com.android.vending.bg", playBgHolder),
                "B1c: non-GMS :background provider MUST stay rejected on main process");

        // Restore GMS server context
        Process.uid = gms.uid;
        GmsM403Runtime.own = gms;
        GmsM403Runtime.processOverride = GMS;
        GmsProviderDirectory.selected = chimeraResolved;

        // =========================================================================
        // 3. Boundary B2: Public unprotected official GMS Chimera admission
        // =========================================================================
        // 3a. GmsPackageTrust.provider() (Triad-only 3-arg) STILL denies YouTube -> GMS!
        check(!GmsPackageTrust.provider(yt, gms, true), "B2a: GmsPackageTrust.provider() stays strictly Triad-only");
        check(GmsPackageTrust.provider(play, gms, true), "B2b: GmsPackageTrust.provider() allows verified Triad");

        // 3b. GMS server EndpointFactory accepts verified YouTube for public unprotected Chimera
        var factory = GmsM403Runtime.registeredFactory;
        var ytApp = new D2ServiceRouter.App(YT, yt.uid);
        var ytPeer = new D2ServiceRouter.Peer(yt.uid, 2002);
        var ep = factory.open(ytApp, ytPeer, CHIMERA);
        check(ep.handle() != null, "B2c: GMS server admits verified YouTube to public unprotected Chimera");

        // 3c. Revoking/disabling YouTube rejects BOTH new open() AND existing endpoint.handle()!
        GmsBmsCatalogue.rows.get(YT).enabled = false;
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } },
                "B2d: disabled non-Triad caller rejected on open()");
        denied(() -> ep.handle(), "B2e: disabled non-Triad caller rejected on handle()");
        GmsBmsCatalogue.rows.get(YT).enabled = true;
        ep.close();

        // 3d. Spoofed Triad caller (Play Store with bad fingerprint) DENIED even on Chimera!
        GmsBmsCatalogue.rows.get(PLAY).fingerprint = "deadbeef";
        var playApp = new D2ServiceRouter.App(PLAY, play.uid);
        var playPeer = new D2ServiceRouter.Peer(play.uid, 3003);
        denied(() -> { try { factory.open(playApp, playPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } },
                "B2f: spoofed Triad caller CANNOT bypass Triad pin via public Chimera lane");
        GmsBmsCatalogue.rows.get(PLAY).fingerprint = PLAY_PIN;

        // 3e. Spoofed GMS owner DENIED on Chimera!
        GmsBmsCatalogue.rows.get(GMS).fingerprint = "bad-gms-signer";
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } },
                "B2g: spoofed GMS owner DENIED on Chimera");
        GmsBmsCatalogue.rows.get(GMS).fingerprint = GMS_PIN;

        // 3f. Permissioned / unexported / pathPermission / forceUriPermissions Chimera DENIED!
        chimeraPi.readPermission = "com.example.READ";
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } }, "B2h: readPermission denied");
        chimeraPi.readPermission = null;
        chimeraPi.writePermission = "com.example.WRITE";
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } }, "B2i: writePermission denied");
        chimeraPi.writePermission = null;
        chimeraPi.exported = false;
        check(!GmsPackageTrust.publicGmsChimeraProvider(CHIMERA, yt, gms, GMS, false, true, true), "B2j: unexported denied");
        chimeraPi.exported = true;
        chimeraPi.forceUriPermissions = true;
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } }, "B2k: forceUriPermissions denied");
        chimeraPi.forceUriPermissions = false;
        chimeraPi.pathPermissions = new Object[]{ new Object() };
        denied(() -> { try { factory.open(ytApp, ytPeer, CHIMERA); } catch (IOException e) { throw new AssertionError(e); } }, "B2l: pathPermissions denied");
        chimeraPi.pathPermissions = null;
        check(!GmsPackageTrust.publicGmsChimeraProvider(CHIMERA, yt, gms, GMS, true, false, true), "B2l2: unprotected=false denied");

        // 3g. Non-Chimera GMS authority (e.g. phenotype / gservices) DENIED for YouTube!
        check(!GmsPackageTrust.publicGmsChimeraProvider("com.google.android.gms.phenotype", yt, gms, GMS, true, true, true),
                "B2m: non-Chimera authority phenotype denied");
        check(!GmsPackageTrust.publicGmsChimeraProvider("com.google.android.gsf.gservices", yt, gms, GMS, true, true, true),
                "B2n: non-Chimera authority gservices denied");
        check(GmsPackageTrust.publicGmsChimeraProvider(CHIMERA_ALT, yt, gms, GMS, true, true, true),
                "B2o: official com.google.android.chimera alias admitted");

        // 3h. Cross-OH-user caller DENIED!
        var crossUserYt = new BmsInstallationIdentity(YT, 40010168, 100L, 200L, "/data/" + YT, YT_PIN);
        check(!GmsPackageTrust.publicGmsChimeraProvider(CHIMERA, crossUserYt, gms, GMS, true, true, false),
                "B2p: cross-user non-Triad caller denied");

        // 3i. Non-core CLIENT (YouTube, completeCatalogue DENIED!) acquires Chimera without touching GmsBmsCatalogue!
        Process.uid = yt.uid;
        ActivityThread.pkg = YT;
        GmsM403Runtime.own = yt;
        GmsM403Runtime.processOverride = YT;
        GmsProviderDirectory.ordinary = true;
        GmsBmsCatalogue.catalogueDenied = true;
        GmsM403Runtime.openedTarget = null;
        int catReadsBefore = GmsBmsCatalogue.reads;
        check(GmsProviderRuntime.acquire(CHIMERA, true) == null,
                "B2q: non-core client passes trust check and dials offline endpoint cleanly");
        check(GmsBmsCatalogue.reads == catReadsBefore,
                "B2r: non-core client Chimera admission never touches complete BMS catalogue");
        check(GmsM403Runtime.openedTarget != null && GMS.equals(GmsM403Runtime.openedTarget.process),
                "B2s: client acquire dialed single GMS host process com.google.android.gms");

        // 3j. Non-core client rejects spoofed GMS fingerprint on client side!
        BmsInstallationIdentity spoofGms = new BmsInstallationIdentity(GMS, gms.uid, 100L, 200L, "/data/" + GMS, "spoofed-pin");
        check(!GmsPackageTrust.publicGmsChimeraProvider(CHIMERA, yt, spoofGms, GMS, true, true, false),
                "B2t: client-side public Chimera rejects unpinned GMS signer");
        GmsBmsCatalogue.catalogueDenied = false;
        GmsProviderDirectory.ordinary = false;

        // =========================================================================
        // 4. WebView / TikTok InstallSourceLogic under M403 + D2 (ordinary app)
        // =========================================================================
        Process.uid = tt.uid;
        Binder.callingUid = tt.uid;
        ActivityThread.pkg = TT;
        GmsM403Runtime.own = tt;
        GmsM403Runtime.processOverride = TT;
        PackageManagerAdapter.currentRoute = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, true);
        PreinstalledApkInfoBuilder.preinstalled.add(WEBVIEW);
        AndroidPackageResolver.resolvable.add(WEBVIEW);
        AndroidPackageResolver.resolvable.add(TT);
        PackageManagerAdapter.ownJsonByPkg.put(TT, "IS=com.ohos.appmarket");

        InstallSourceLogic logic = new InstallSourceLogic(new InstallSourceLogic.Host() {
            public String ohApplicationInfoJson(String pkg) { return PackageManagerAdapter.ohApplicationInfoJson(pkg); }
            public boolean parsedPackage(String pkg) { return AndroidPackageResolver.canResolve(pkg); }
            public String installSourceField(String j) { return j.startsWith("IS=") ? j.substring(3) : ""; }
            public int callingUid() { return tt.uid; }
            public int callingUserId() { return 0; }
            public boolean hasPermission(String p) { return false; }
        });

        // 4a. Preinstalled WebView under M403+D2 -> null installer, NEVER throws UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA!
        check(logic.installerPackageName(WEBVIEW) == null,
                "W1: WebView getInstallerPackageName under M403+D2 returns null without SecurityException");
        check(logic.installSourceInfo(WEBVIEW, 0) != null,
                "W2: WebView getInstallSourceInfo under M403+D2 returns non-null empty facts");
        // Direct 2-arg ohApplicationInfoJson(WEBVIEW, route) also returns null without touching gmsCommittedBundleInfo!
        check(PackageManagerAdapter.ohApplicationInfoJson(WEBVIEW, PackageManagerAdapter.currentRoute) == null,
                "W3: 2-arg ohApplicationInfoJson(WEBVIEW) short-circuits preinstalled APK");

        // 4b. Own package whose OH installSource is an invisible OH bundle -> null installer, NO crash!
        check(logic.installerPackageName(TT) == null,
                "W4: own package with invisible OH store installer returns null without SecurityException");

        // 4c. Invisible foreign package -> AOSP IllegalArgumentException (unknown), NOT SecurityException!
        boolean threwIae = false;
        try {
            logic.installerPackageName(HIDDEN);
        } catch (IllegalArgumentException ok) {
            threwIae = ("Unknown package: " + HIDDEN).equals(ok.getMessage());
        }
        check(threwIae, "W5: invisible foreign package throws AOSP IllegalArgumentException Unknown package");
        check(logic.installSourceInfo(HIDDEN, 0) == null,
                "W6: invisible foreign getInstallSourceInfo returns null");

        // 4d. Direct ordinaryApplicationInfoJson(HIDDEN, route) MUST STILL throw SecurityException!
        denied(() -> PackageManagerAdapter.ordinaryApplicationInfoJson(HIDDEN, PackageManagerAdapter.currentRoute),
                "W7: direct ordinaryApplicationInfoJson stays strictly self-only under M403");

        System.out.println("R4R_REGRESSION_PASS checks=" + checks);
    }
}
"""


def build_pma_fixture(pma_source):
    oh_1arg = extract_method(pma_source, "    static String ohApplicationInfoJson(String packageName) {")
    oh_2arg = extract_method(pma_source, "    static String ohApplicationInfoJson(String packageName, PackageReadRoute route) {")
    ord_fn = extract_method(pma_source, "    static String ordinaryApplicationInfoJson(String packageName, PackageReadRoute route) {")
    rec_fn = extract_method(pma_source, "    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route) {")
    return (
        "package adapter.packagemanager;\n"
        "import java.util.*;\n"
        "public final class PackageManagerAdapter {\n"
        "    public record D2Installation(String bundle, int uid, int user, int token, String codePath,\n"
        "            String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {}\n"
        "    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {\n"
        "        static final int CALLER_USER = -10000;\n"
        "        PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {\n"
        "            this(admitted, visibility, content, m403, d2, CALLER_USER);\n"
        "        }\n"
        "        boolean hasTargetUser() { return targetUser != CALLER_USER; }\n"
        "    }\n"
        "    public static volatile PackageReadRoute currentRoute = new PackageReadRoute(true, true, true, true, true);\n"
        "    public static final Map<String, String> ownJsonByPkg = new HashMap<>();\n"
        "    public static int coreRecordReads = 0;\n"
        "    static PackageReadRoute packageReadRoute() { return currentRoute; }\n"
        "    static boolean noPackageName(String n) { return n == null || n.isEmpty(); }\n"
        "    public static boolean gmsInstallationEnabled(String p) { return true; }\n"
        "    static BmsInstallationIdentity d2InstalledIdentity(String p) { return adapter.core.GmsM403Runtime.own; }\n"
        "    static D2Installation d2DiscoverInstallation(String p) { return null; }\n"
        "    static String gmsCommittedBundleInfo(String packageName) {\n"
        "        String self = adapter.core.GmsM403Runtime.preparedPackageName();\n"
        "        if (self != null && !self.equals(packageName)) throw new SecurityException(\"UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA\");\n"
        "        return ownJsonByPkg.get(packageName);\n"
        "    }\n"
        "    private static String nativeGetApplicationInfo(String p, int f) { return ownJsonByPkg.get(p); }\n"
        "    private static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, boolean enabled) {\n"
        "        coreRecordReads++;\n"
        "        if (!enabled) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);\n"
        "        if (android.os.Binder.getCallingUid() != android.os.Process.myUid()\n"
        "                || android.os.Binder.getCallingPid() != android.os.Process.myPid())\n"
        "            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DENIED);\n"
        "        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);\n"
        "    }\n"
        + oh_1arg + "\n"
        + oh_2arg + "\n"
        + ord_fn + "\n"
        + rec_fn + "\n"
        + "}\n"
    )


def run_once(source_root, mutated=None):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        src_dir = td / "src"
        cls_dir = td / "cls"
        cls_dir.mkdir()
        sources = dict(STUBS)
        for rel in REAL_FILES:
            text = (source_root / rel).read_text()
            if mutated and mutated[0] == rel:
                text = mutated[1]
            pkg = re.search(r"package\s+([\w.]+);", text).group(1)
            out_rel = pkg.replace(".", "/") + "/" + Path(rel).name
            sources[out_rel] = text
        pma_text = (source_root / PMA).read_text()
        if mutated and mutated[0] == PMA:
            pma_text = mutated[1]
        sources["adapter/packagemanager/PackageManagerAdapter.java"] = build_pma_fixture(pma_text)
        sources["adapter/packagemanager/R4rRegressionDriver.java"] = DRIVER

        java_files = []
        for rel, content in sources.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
            java_files.append(str(p))

        jb = hostreq.jdk_bin("host_r4r_d2_peer_chimera_webview_test")
        javac = [str(jb / "javac")]
        java = [str(jb / "java")]
        r = subprocess.run(javac + ["-d", str(cls_dir)] + java_files, capture_output=True, text=True)
        if r.returncode != 0:
            return False, "javac failed:\n" + r.stderr[-2000:]
        r = subprocess.run(java + ["-cp", str(cls_dir), "adapter.packagemanager.R4rRegressionDriver"],
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0 or "R4R_REGRESSION_PASS" not in r.stdout:
            return False, (r.stdout + "\n" + r.stderr).strip()[-1500:]
        return True, r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    ap.add_argument("--source-root", default=str(ROOT))
    args = ap.parse_args()
    root = Path(args.source_root).resolve()

    ok, out = run_once(root)
    print(out)
    if not ok:
        print("host_r4r_d2_peer_chimera_webview_test: FAIL")
        return 1

    if args.selftest_mutations:
        survived = 0
        badpat = 0
        for name, rel, before, after in MUTANTS:
            text = (root / rel).read_text()
            cnt = text.count(before)
            if cnt != 1:
                print(f"MUTATION BADPAT  {name} (count={cnt} in {rel})")
                badpat += 1
                continue
            mok, mout = run_once(root, (rel, text.replace(before, after, 1)))
            if mok:
                print(f"MUTATION SURVIVED {name}")
                survived += 1
            else:
                first_line = mout.splitlines()[0][:120] if mout else ""
                print(f"MUTATION KILLED   {name}  <- {first_line}")
        print(f"mutations: total={len(MUTANTS)} badpat={badpat} survived={survived}")
        if badpat or survived:
            print("host_r4r_d2_peer_chimera_webview_test: FAIL")
            return 1

    print("host_r4r_d2_peer_chimera_webview_test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
