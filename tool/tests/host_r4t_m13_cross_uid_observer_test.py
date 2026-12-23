#!/usr/bin/env python3
# host-suite: darwin-safe
"""Round r4t host & mutation tests for Triad cross-UID Gservices observer & provider access.

Exercises real production source of:
  1. GmsProviderRuntime (isAdmittedTriadGservicesProvider, isAdmittedCrossUidGservicesObserver,
     isAdmittedCrossUidObserverPeer, publish/handle revocation, acquire)
  2. D2ObserverRuntime (requireUri, remoteFrame, prepare, notifyRemote URI filtering)
  3. D2PeerIdentity (androidPermission for READ_GSERVICES / WRITE_GSERVICES with GMS+GSF
     shared-UID dual declaration and APK v3 signing lineage CertCapabilities.PERMISSION)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index('--source-root') + 1]).resolve()

P = 'src/framework/app-bridge/package-manager/java/'
A = 'src/framework/app-bridge/activity/java/'
C = 'src/framework/app-bridge/contentprovider/java/'

GMS_PROVIDER_RUNTIME = C + 'GmsProviderRuntime.java'
D2_OBSERVER_RUNTIME = C + 'D2ObserverRuntime.java'
GSERVICES_POLICY = C + 'GservicesProviderPolicy.java'
D2_PROVIDER_CLIENT = C + 'D2ProviderClient.java'
D2_HANDLE_TRANSPORT = A + 'D2HandleTransport.java'
D2_SERVICE_ROUTER = A + 'D2ServiceRouter.java'
D2_PEER_IDENTITY = A + 'D2PeerIdentity.java'
GMS_PACKAGE_TRUST = P + 'GmsPackageTrust.java'
BMS_IDENTITY = P + 'BmsInstallationIdentity.java'

FILES = [
    GMS_PROVIDER_RUNTIME,
    D2_OBSERVER_RUNTIME,
    GSERVICES_POLICY,
    D2_PROVIDER_CLIENT,
    D2_HANDLE_TRANSPORT,
    D2_SERVICE_ROUTER,
    D2_PEER_IDENTITY,
    GMS_PACKAGE_TRUST,
    BMS_IDENTITY,
]

MUTANTS = [
    (
        'R4T_M01_any_authority_gservices_provider',
        GMS_PROVIDER_RUNTIME,
        'if (!GSERVICES_AUTHORITY.equals(authority)\n                || !VENDING_PACKAGE.equals(caller.packageName)',
        'if (false\n                || !VENDING_PACKAGE.equals(caller.packageName)',
        'provider',
    ),
    (
        'R4T_M02_any_caller_gservices_provider',
        GMS_PROVIDER_RUNTIME,
        'if (!GSERVICES_AUTHORITY.equals(authority)\n                || !VENDING_PACKAGE.equals(caller.packageName)',
        'if (!GSERVICES_AUTHORITY.equals(authority)\n                || false',
        'provider',
    ),
    (
        'R4T_M03_skip_force_uri_gservices_provider',
        GMS_PROVIDER_RUNTIME,
        'if (!info.exported || info.forceUriPermissions\n                || (info.pathPermissions != null && info.pathPermissions.length != 0)) {\n            return false;\n        }\n        if (info.readPermission != null && !info.readPermission.isEmpty()\n                && !PERM_READ_GSERVICES.equals(info.readPermission)) {',
        'if (!info.exported\n                || (info.pathPermissions != null && info.pathPermissions.length != 0)) {\n            return false;\n        }\n        if (info.readPermission != null && !info.readPermission.isEmpty()\n                && !PERM_READ_GSERVICES.equals(info.readPermission)) {',
        'provider',
    ),
    (
        'R4T_M04_any_read_perm_gservices_provider',
        GMS_PROVIDER_RUNTIME,
        'if (info.readPermission != null && !info.readPermission.isEmpty()\n                && !PERM_READ_GSERVICES.equals(info.readPermission)) {',
        'if (false) {',
        'provider',
    ),
    (
        'R4T_M05_any_write_perm_gservices_provider',
        GMS_PROVIDER_RUNTIME,
        'if (info.writePermission != null && !info.writePermission.isEmpty()\n                && !PERM_WRITE_GSERVICES.equals(info.writePermission)) {',
        'if (false) {',
        'provider',
    ),
    (
        'R4T_M06_skip_handle_recheck_gservices',
        GMS_PROVIDER_RUNTIME,
        'if(gservicesAdmitted&&!isAdmittedTriadGservicesProvider(authority,requester,resolved))throw new SecurityException("Provider caller revoked");',
        '',
        'provider',
    ),
    (
        'R4T_M07_allow_cross_uid_local_write_observer',
        D2_OBSERVER_RUNTIME,
        'if(!write&&GmsProviderRuntime.isAdmittedCrossUidGservicesObserver(uri.getAuthority(),GmsM403Runtime.session().identity,owner)){',
        'if(GmsProviderRuntime.isAdmittedCrossUidGservicesObserver(uri.getAuthority(),GmsM403Runtime.session().identity,owner)){',
        'observer',
    ),
    (
        'R4T_M08_allow_settings_read_perm_observer',
        GMS_PROVIDER_RUNTIME,
        '} else if (GOOGLE_SETTINGS_AUTHORITY.equals(authority)) {\n            if (info.readPermission != null && !info.readPermission.isEmpty()) {\n                return false;\n            }',
        '} else if (GOOGLE_SETTINGS_AUTHORITY.equals(authority)) {\n            if (false) {\n                return false;\n            }',
        'observer',
    ),
    (
        'R4T_M09_allow_symmetric_observer_peer',
        GMS_PROVIDER_RUNTIME,
        'if (!isGservicesOwnerPackage(sender.packageName)\n                || !VENDING_PACKAGE.equals(receiver.packageName)) {',
        'if (false) {',
        'observer',
    ),
    (
        'R4T_M10_skip_remote_owner_uid_check',
        D2_OBSERVER_RUNTIME,
        'if (sender.uid != android.os.Binder.getCallingUid()\n                    || sender.uid != owner.identity.uid',
        'if (sender.uid != android.os.Binder.getCallingUid()\n                    || false',
        'observer',
    ),
    (
        'R4T_M11_allow_remote_register_over_observer',
        D2_OBSERVER_RUNTIME,
        'if (scopedCaller == null && write && !"settings".equals(uri.getAuthority())) {',
        'if (scopedCaller == null && !"settings".equals(uri.getAuthority())) {',
        'observer',
    ),
    (
        'R4T_M12_skip_remote_frame_peer_match',
        D2_OBSERVER_RUNTIME,
        'if(peerPkg==null||!peerPkg.equals(source))throw new SecurityException("Observer source UID changed");',
        'if(false)throw new SecurityException("Observer source UID changed");',
        'observer',
    ),
    (
        'R4T_M13_allow_unpinned_vending_read_gservices',
        D2_PEER_IDENTITY,
        'final boolean triadGservicesRead = licensing == null\n                && "com.google.android.providers.gsf.permission.READ_GSERVICES".equals(permission)\n                && VENDING.equals(caller.bundle())',
        'final boolean triadGservicesRead = licensing == null\n                && "com.google.android.providers.gsf.permission.READ_GSERVICES".equals(permission)\n                && true',
        'peer',
    ),
    (
        'R4T_M14_allow_cross_uid_dup_gservices_definer',
        D2_PEER_IDENTITY,
        '&& entry.info.protectionLevel == protection\n                        && definingPackage.uid() == installed.uid()',
        '&& entry.info.protectionLevel == protection\n                        && true',
        'peer',
    ),
    (
        'R4T_M15_skip_read_gservices_lineage_check',
        D2_PEER_IDENTITY,
        'if (!signatureGrant(AndroidPackageResolver.d2VerifiedSigningDetails(definingApk),\n                    AndroidPackageResolver.d2VerifiedSigningDetails(requestingApk))) {',
        'if (!verifiedTriadGservicesRead && !signatureGrant(AndroidPackageResolver.d2VerifiedSigningDetails(definingApk),\n                    AndroidPackageResolver.d2VerifiedSigningDetails(requestingApk))) {',
        'peer',
    ),
    (
        'R4T_M16_skip_secondary_definer_verify',
        D2_PEER_IDENTITY,
        'if (secondaryGservicesDefiner != null) {',
        'if (false && secondaryGservicesDefiner != null) {',
        'peer',
    ),
]


def extract_method(text: str, signature: str) -> str:
    start = text.index(signature)
    token = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = token.sub(lambda m: ' ' * len(m.group()), text)
    brace = clean.index('{', start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == '{':
            depth += 1
        elif clean[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError('unclosed method ' + signature)


STUBS = {
    'android.os.IBinder': 'public interface IBinder {}',
    'android.os.Binder': '''public class Binder implements IBinder {
        public static int uid = 20010203, pid = 42;
        public static int getCallingUid() { return uid; }
        public static int getCallingPid() { return pid; }
    }''',
    'android.os.Process': '''public class Process {
        public static int myUid = 20010203, myPid = 42;
        public static int myUid() { return myUid; }
        public static int myPid() { return myPid; }
    }''',
    'android.os.UserHandle': '''public class UserHandle {
        public static final int USER_CURRENT = -2, USER_CURRENT_OR_SELF = -3, USER_ALL = -1;
        public static int getUserId(int uid) { return uid / 200000; }
    }''',
    'android.os.SystemClock': 'public class SystemClock { public static long elapsedRealtime() { return 1000L; } }',
    'android.os.RemoteException': 'public class RemoteException extends Exception {}',
    'android.net.Uri': '''public class Uri {
        private final String auth;
        private final String raw;
        public Uri(String auth) { this(auth, "content://" + auth); }
        public Uri(String auth, String raw) { this.auth = auth; this.raw = raw; }
        public String getAuthority() { return auth; }
        @Override public String toString() { return raw; }
    }''',
    'android.content.ContentResolver': 'public class ContentResolver { public static final int NOTIFY_SYNC_TO_NETWORK = 1; }',
    'android.content.IContentProvider': 'public interface IContentProvider { android.os.IBinder asBinder(); }',
    'android.content.ContentProviderNative': 'public class ContentProviderNative { public static IContentProvider asInterface(android.os.IBinder b) { return () -> b; } }',
    'android.content.IContentService': '''public interface IContentService {
        default android.os.IBinder asBinder() { return null; }
        void notifyChange(android.net.Uri[] uris, android.database.IContentObserver observer,
                boolean wantsSelf, int flags, int user, int targetSdk, String callingPackage)
                throws android.os.RemoteException;
        abstract class Stub extends android.os.Binder implements IContentService {
            @Override public android.os.IBinder asBinder() { return this; }
            public static IContentService asInterface(android.os.IBinder b) {
                return b instanceof IContentService ? (IContentService) b : null;
            }
        }
    }''',
    'android.database.IContentObserver': 'public interface IContentObserver { default android.os.IBinder asBinder() { return null; } }',
    'android.content.pm.ApplicationInfo': 'public class ApplicationInfo { public int uid; public String packageName; }',
    'android.content.pm.ProviderInfo': '''public class ProviderInfo {
        public String authority, name, packageName, processName;
        public boolean exported, forceUriPermissions, enabled = true;
        public String readPermission, writePermission;
        public Object[] pathPermissions;
        public ApplicationInfo applicationInfo = new ApplicationInfo();
    }''',
    'android.content.pm.PermissionInfo': '''public class PermissionInfo {
        public static final int PROTECTION_NORMAL = 0, PROTECTION_DANGEROUS = 1, PROTECTION_SIGNATURE = 2,
                PROTECTION_MASK_BASE = 15, PROTECTION_FLAG_INSTANT = 4096, PROTECTION_FLAG_PRIVILEGED = 16;
        public String name;
        public int protectionLevel;
    }''',
    'android.content.pm.Signature': '''public class Signature {
        private final byte[] bytes;
        public Signature(byte[] bytes) { this.bytes = bytes.clone(); }
        public byte[] toByteArray() { return bytes.clone(); }
    }''',
    'android.content.pm.SigningDetails': '''public class SigningDetails {
        public static class CertCapabilities { public static final int PERMISSION = 4; }
        public Signature[] signatures;
        public boolean grantPermission;
        public SigningDetails(Signature s, boolean grantPermission) {
            this.signatures = new Signature[]{ s };
            this.grantPermission = grantPermission;
        }
        public boolean hasCommonSignerWithCapability(SigningDetails requester, int cap) {
            return grantPermission && cap == CertCapabilities.PERMISSION && requester != null;
        }
    }''',
    'android.content.pm.PackageParser': '''public class PackageParser {
        public static class Package {
            public java.util.List<String> requestedPermissions = new java.util.ArrayList<>();
            public java.util.List<Permission> permissions = new java.util.ArrayList<>();
            public SigningDetails mSigningDetails;
        }
        public static class Permission {
            public boolean tree;
            public PermissionInfo info = new PermissionInfo();
        }
    }''',
    'android.app.Application': 'public class Application {}',
    'android.app.ActivityThread': 'public class ActivityThread { public static Application currentApplication() { return new Application(); } }',
    'android.app.ContentProviderHolder': '''public class ContentProviderHolder {
        public android.content.pm.ProviderInfo info;
        public android.content.IContentProvider provider;
        public android.os.IBinder connection;
        public boolean noReleaseNeeded;
        public ContentProviderHolder(android.content.pm.ProviderInfo i) { info = i; }
    }''',
    'adapter.core.AdapterLog': '''public class AdapterLog {
        public static void d(String t, String m) {}
        public static void i(String t, String m) {}
        public static void w(String t, String m) {}
        public static void e(String t, String m) {}
    }''',
    'adapter.core.GmsM403Flags': '''public class GmsM403Flags {
        public static boolean on = true;
        public static boolean content() { return on; }
        public static boolean visibility() { return on; }
        public static boolean anyEnabled() { return on; }
    }''',
    'adapter.activity.D2OperationPermission': '''public class D2OperationPermission {
        public static boolean activeScope;
        public static String authPkg;
        public static String providerScopeAuth;
        public static String providerScopePkg;
        public static boolean hasActiveAuthenticatedScope() { return activeScope; }
        public static boolean hasOperationScope() { return activeScope; }
        public static String authenticatedPackage() { return activeScope ? authPkg : null; }
        public static String authenticatedProviderPackage(String authority) {
            return activeScope && authority != null && authority.equals(providerScopeAuth) ? providerScopePkg : null;
        }
    }''',
    'adapter.activity.D2RemoteServiceBindings': '''public class D2RemoteServiceBindings {
        public static Object listener = new Object();
        public static Object startAndGetListenerIdentity(android.app.Application app, String process) { return listener; }
        public static boolean isCurrentListener(Object id) { return id == listener; }
    }''',
    'adapter.activity.D2AndroidHandleTransport': '''public class D2AndroidHandleTransport {
        public static D2HandleTransport.Registration register(
                D2HandleTransport<android.os.IBinder> transport,
                D2HandleTransport.Kind kind,
                D2ServiceRouter.Target target,
                D2HandleTransport.EndpointFactory<android.os.IBinder> factory,
                Object listenerIdentity) throws java.io.IOException {
            return transport.register(kind, target, factory);
        }
    }''',
    'adapter.core.GmsM403Runtime': '''public class GmsM403Runtime {
        public static adapter.packagemanager.BmsInstallationIdentity own;
        public static adapter.activity.D2HandleTransport.EndpointFactory<android.os.IBinder> lastFactory;
        public static adapter.activity.D2ServiceRouter.Target lastTarget;
        public static adapter.activity.D2HandleTransport.Kind lastKind;
        public static int openCalls;
        public static adapter.activity.D2ServiceRouter.Target lastOpenTarget;
        public static java.util.function.BiFunction<
                adapter.activity.D2ServiceRouter.Target,
                String,
                adapter.activity.D2HandleTransport.Binding<android.os.IBinder>> onOpen;
        public static adapter.packagemanager.BmsInstallationIdentity principal() { return own; }
        public static void markProvidersUsed() {}
        public static Session session() { return new Session(); }
        public static class Session {
            public final adapter.packagemanager.BmsInstallationIdentity identity = own;
            public final int user = android.os.UserHandle.getUserId(own.uid);
            public final String process = own.packageName;
            public void requireCurrent() {}
        }
        public static adapter.activity.D2HandleTransport<android.os.IBinder> transport() {
            return new adapter.activity.D2HandleTransport<android.os.IBinder>() {
                public Binding<android.os.IBinder> open(adapter.activity.D2ServiceRouter.App caller,
                        Kind kind, adapter.activity.D2ServiceRouter.Target target, String action)
                        throws java.io.IOException {
                    openCalls++;
                    lastOpenTarget = target;
                    if (onOpen != null) {
                        Binding<android.os.IBinder> b = onOpen.apply(target, action);
                        if (b != null) return b;
                    }
                    throw new java.io.IOException("endpoint offline");
                }
                public Registration register(Kind kind, adapter.activity.D2ServiceRouter.Target target,
                        EndpointFactory<android.os.IBinder> factory) {
                    lastKind = kind;
                    lastTarget = target;
                    lastFactory = factory;
                    return () -> {};
                }
            };
        }
    }''',
    'adapter.contentprovider.ContentServiceAdapter': '''public class ContentServiceAdapter extends android.content.IContentService.Stub {
        private static final ContentServiceAdapter INSTANCE = new ContentServiceAdapter();
        public static ContentServiceAdapter getInstance() { return INSTANCE; }
        public android.os.IBinder asBinder() { return this; }
        public void notifyChange(android.net.Uri[] uris, android.database.IContentObserver observer,
                boolean wantsSelf, int flags, int user, int targetSdk, String callingPackage) {}
    }''',
    'adapter.contentprovider.OwnSyncThreads': '''public class OwnSyncThreads {
        public interface Cancellation { void check() throws java.io.IOException; }
        public interface Work<T> {
            Outcome<T> run(Cancellation cancellation) throws Exception;
            void cancel(Thread owned);
        }
        public static final class Outcome<T> {
            public final T value;
            public final Throwable error;
            private Outcome(T v, Throwable e) { value = v; error = e; }
            public static <T> Outcome<T> completed(T v) { return new Outcome<>(v, null); }
            public static <T> Outcome<T> failed(T v, Throwable e) { return new Outcome<>(v, e); }
        }
    }''',
    'adapter.contentprovider.LiveCallbackTasks': '''public class LiveCallbackTasks {
        public static final class Event {
            public String state = "COMPLETED";
            public boolean ownedThreadActive = false;
        }
        public LiveCallbackTasks(int a, int b, long c, long d, java.util.function.Consumer<Event> e) {}
        public <T> void submit(adapter.core.GmsM403Runtime.Session session, OwnSyncThreads.Work<T> work) {
            try {
                work.run(() -> {});
            } catch (RuntimeException r) {
                throw r;
            } catch (Exception e) {
                throw new RuntimeException(e);
            }
        }
    }''',
    'adapter.packagemanager.GmsBmsCatalogue': '''class GmsBmsCatalogue {
        static class Entry {
            final BmsInstallationIdentity identity;
            boolean enabled = true;
            long versionCode = 1;
            String fingerprint;
            Entry(BmsInstallationIdentity i, String f) { identity = i; fingerprint = f; }
        }
        static final java.util.Map<String, Entry> rows = new java.util.LinkedHashMap<>();
        static GmsBmsCatalogue current() { return new GmsBmsCatalogue(); }
        static GmsBmsCatalogue current(boolean m403) { return current(); }
        Entry get(String name) { return rows.get(name); }
    }''',
    'adapter.packagemanager.PackageManagerAdapter': '''public class PackageManagerAdapter {
        public static BmsInstallationIdentity d2InstalledIdentity(String name) {
            GmsBmsCatalogue.Entry e = GmsBmsCatalogue.rows.get(name);
            if (e == null) throw new SecurityException("unknown " + name);
            return e.identity;
        }
        public static boolean gmsInstallationEnabled(String name) {
            GmsBmsCatalogue.Entry e = GmsBmsCatalogue.rows.get(name);
            return e != null && e.enabled;
        }
    }''',
    'adapter.packagemanager.AndroidPackageResolver': '''public class AndroidPackageResolver {
        public static android.content.pm.ProviderInfo findCurrentDeclaredProvider(String a) { return null; }
        public static boolean isEnabledNow(android.content.pm.ProviderInfo i) { return i != null && i.enabled; }
    }''',
    'adapter.packagemanager.GmsProviderDirectory': '''public class GmsProviderDirectory {
        public static final class IncompleteProviderCatalogue extends IllegalStateException {}
        public static final java.util.Map<String, Resolved> byAuth = new java.util.HashMap<>();
        public static boolean ordinary;
        public static boolean ordinaryAcquisition() { return ordinary; }
        public static Resolved resolve(String authority) { return byAuth.get(authority); }
        public static Resolved requireResolved(String authority) {
            Resolved r = resolve(authority);
            if (r == null) throw new SecurityException("Missing provider " + authority);
            r.requireEnabledCurrent();
            return r;
        }
        public static class Resolved {
            public android.content.pm.ProviderInfo info;
            public BmsInstallationIdentity identity;
            public boolean enabled = true;
            public void requireEnabledCurrent() {
                if (!enabled) throw new SecurityException("disabled");
                identity.requireSame(GmsPackageTrust.currentIdentity(identity.packageName));
            }
        }
    }''',
    'adapter.packagemanager.GmsSameUidProcesses': '''public class GmsSameUidProcesses {
        public static final class Record {
            public final BmsInstallationIdentity identity;
            public final String process;
            public Record(BmsInstallationIdentity id, String proc) { identity = id; process = proc; }
            public String key(String kind) {
                return kind + ":" + identity.packageName + ":" + process + ":" + identity.installTime + ":" + identity.updateTime;
            }
            public adapter.activity.D2ServiceRouter.Target target(String kind) {
                return new adapter.activity.D2ServiceRouter.Target(
                        new adapter.activity.D2ServiceRouter.App(identity.packageName, identity.uid),
                        key(kind), process, false, null);
            }
            public void requireCurrent() {
                identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
            }
        }
        public static Record own() {
            var s = adapter.core.GmsM403Runtime.session();
            return new Record(s.identity, s.process);
        }
        public static java.util.List<Record> current() { return java.util.List.of(own()); }
    }''',
}

PROBE = r'''package adapter.contentprovider;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2OperationPermission;
import adapter.activity.D2ServiceRouter;
import adapter.activity.PeerGservicesProbe;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsProviderDirectory;
import android.app.ContentProviderHolder;
import android.content.IContentService;
import android.content.pm.ProviderInfo;
import android.net.Uri;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import java.io.IOException;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class R4tProbe {
    static final String GMS = "com.google.android.gms";
    static final String GSF = "com.google.android.gsf";
    static final String VENDING = "com.android.vending";
    static final String ORDINARY = "com.example.ordinary";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String VENDING_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String GSERVICES = "com.google.android.gsf.gservices";
    static final String SETTINGS = "com.google.settings";
    static final String READ_GSERVICES = "com.google.android.providers.gsf.permission.READ_GSERVICES";
    static final String WRITE_GSERVICES = "com.google.android.providers.gsf.permission.WRITE_GSERVICES";
    static final String WRITE_GSETTINGS = "com.google.android.providers.settings.permission.WRITE_GSETTINGS";

    static int checks;

    static void check(boolean ok, String label) {
        checks++;
        if (!ok) throw new AssertionError(label);
    }

    @FunctionalInterface
    interface Checked { void run() throws Exception; }

    static void denied(Checked c, String label) {
        try {
            c.run();
        } catch (SecurityException ok) {
            checks++;
            return;
        } catch (Exception unexpected) {
            throw new AssertionError(label + " threw unexpected " + unexpected, unexpected);
        }
        throw new AssertionError(label + " unexpectedly succeeded");
    }

    static BmsInstallationIdentity putPkg(String name, int uid, String pin) {
        BmsInstallationIdentity id = new BmsInstallationIdentity(name, uid, 10L, 11L, "/data/" + name, pin);
        adapter.packagemanager.GmsBmsCatalogueHelper.put(name, id, pin);
        return id;
    }

    static GmsProviderDirectory.Resolved putProvider(String auth, BmsInstallationIdentity owner,
            boolean exported, String readPerm, String writePerm) {
        GmsProviderDirectory.Resolved r = new GmsProviderDirectory.Resolved();
        r.identity = owner;
        r.info = new ProviderInfo();
        r.info.authority = auth;
        r.info.name = owner.packageName + ".Provider";
        r.info.packageName = owner.packageName;
        r.info.processName = owner.packageName;
        r.info.exported = exported;
        r.info.readPermission = readPerm;
        r.info.writePermission = writePerm;
        r.info.applicationInfo.uid = owner.uid;
        GmsProviderDirectory.byAuth.put(auth, r);
        return r;
    }

    static void resetObserverPub() throws Exception {
        Field f = D2ObserverRuntime.class.getDeclaredField("publication");
        f.setAccessible(true);
        f.set(null, null);
    }

    static void setProcess(BmsInstallationIdentity id) {
        GmsM403Runtime.own = id;
        Process.myUid = id.uid;
        Process.myPid = 42;
        Binder.uid = id.uid;
        Binder.pid = 42;
        D2OperationPermission.activeScope = false;
        D2OperationPermission.authPkg = null;
        D2OperationPermission.providerScopeAuth = null;
        D2OperationPermission.providerScopePkg = null;
    }

    static void testProvider() throws Exception {
        adapter.packagemanager.GmsBmsCatalogueHelper.clear();
        GmsProviderDirectory.byAuth.clear();
        BmsInstallationIdentity gms = putPkg(GMS, 20010202, GMS_PIN);
        BmsInstallationIdentity gsf = putPkg(GSF, 20010202, VENDING_PIN);
        BmsInstallationIdentity vending = putPkg(VENDING, 20010203, VENDING_PIN);
        BmsInstallationIdentity ordinary = putPkg(ORDINARY, 20010204, "1111111111111111111111111111111111111111111111111111111111111111");
        BmsInstallationIdentity otherUserVending = new BmsInstallationIdentity(VENDING, 40010203, 10L, 11L, "/data/" + VENDING, VENDING_PIN);

        // A1: Pinned Vending <-> Pinned GMS GservicesProvider (client acquire + server publish)
        GmsProviderDirectory.Resolved rGservices = putProvider(GSERVICES, gms, true, READ_GSERVICES, WRITE_GSERVICES);
        setProcess(vending);
        GmsM403Runtime.openCalls = 0;
        check(GmsProviderRuntime.acquire(GSERVICES, true) == null && GmsM403Runtime.openCalls == 1,
                "A1_client_vending_gservices_reaches_transport");

        setProcess(gms);
        ContentProviderHolder holder = new ContentProviderHolder(rGservices.info);
        holder.provider = () -> new Binder();
        GmsProviderRuntime.publish(GSERVICES, holder);
        var factory = GmsM403Runtime.lastFactory;
        check(factory != null, "A1_server_factory_published");
        var ep = factory.open(new D2ServiceRouter.App(VENDING, vending.uid), new D2ServiceRouter.Peer(vending.uid, 99), GSERVICES);
        check(ep.handle() != null, "A1_server_vending_gservices_admitted");

        // A14: Post-open revocation (forceUriPermissions flipped OR signer drifted) revokes handle()
        rGservices.info.forceUriPermissions = true;
        denied(ep::handle, "A14_server_handle_revokes_on_force_uri");
        rGservices.info.forceUriPermissions = false;
        check(ep.handle() != null, "A14_server_handle_recovers_when_clean");
        putPkg(VENDING, vending.uid, "deadbeef");
        denied(ep::handle, "A14_server_handle_revokes_on_signer_drift");
        putPkg(VENDING, vending.uid, VENDING_PIN);
        ep.close();

        // A2: Pinned GSF as owner (API < 35)
        GmsProviderDirectory.Resolved rGsf = putProvider(GSERVICES, gsf, true, READ_GSERVICES, WRITE_GSERVICES);
        setProcess(vending);
        GmsM403Runtime.openCalls = 0;
        check(GmsProviderRuntime.acquire(GSERVICES, true) == null && GmsM403Runtime.openCalls == 1,
                "A2_client_vending_gsf_gservices_admitted");

        // Restore GMS owner for negative tests
        rGservices = putProvider(GSERVICES, gms, true, READ_GSERVICES, WRITE_GSERVICES);

        // A3: Unrelated authority with READ_GSERVICES must STILL deny on client and server
        GmsProviderDirectory.Resolved rOther = putProvider("com.google.android.gms.phenotype", gms, true, READ_GSERVICES, WRITE_GSERVICES);
        setProcess(vending);
        denied(() -> GmsProviderRuntime.acquire("com.google.android.gms.phenotype", true),
                "A3_client_unrelated_authority_denied");
        setProcess(gms);
        ContentProviderHolder otherHolder = new ContentProviderHolder(rOther.info);
        otherHolder.provider = () -> new Binder();
        GmsProviderRuntime.publish("com.google.android.gms.phenotype", otherHolder);
        var otherFactory = GmsM403Runtime.lastFactory;
        denied(() -> otherFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), "com.google.android.gms.phenotype"),
                "A3_server_unrelated_authority_denied");

        // A4: com.google.settings (readPermission=null, writePermission=WRITE_GSETTINGS) is admitted for
        // pinned Vending (for unprotected /partner reads; writes remain fail-closed in D2PeerIdentity),
        // while any readPermission, unexpected writePermission, or non-Vending caller stays denied.
        GmsProviderDirectory.Resolved rSettings = putProvider(SETTINGS, gms, true, null, WRITE_GSETTINGS);
        setProcess(gms);
        ContentProviderHolder setHolder = new ContentProviderHolder(rSettings.info);
        setHolder.provider = () -> new Binder();
        GmsProviderRuntime.publish(SETTINGS, setHolder);
        var setFactory = GmsM403Runtime.lastFactory;
        var setEp = setFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), SETTINGS);
        check(setEp != null && setEp.handle() != null, "A4_server_pinned_vending_google_settings_admitted");
        setProcess(vending);
        GmsM403Runtime.openCalls = 0;
        check(GmsProviderRuntime.acquire(SETTINGS, true) == null && GmsM403Runtime.openCalls == 1,
                "A4_client_pinned_vending_google_settings_admitted");
        // Negative cases on com.google.settings: unexpected writePermission, any readPermission, ordinary caller
        rSettings.info.writePermission = "android.permission.WRITE_SECURE_SETTINGS";
        setProcess(vending);
        denied(() -> GmsProviderRuntime.acquire(SETTINGS, true), "A4_client_google_settings_bad_write_perm_denied");
        setProcess(gms);
        denied(() -> setFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), SETTINGS), "A4_server_google_settings_bad_write_perm_denied");
        rSettings.info.writePermission = WRITE_GSETTINGS;
        rSettings.info.readPermission = READ_GSERVICES;
        setProcess(vending);
        denied(() -> GmsProviderRuntime.acquire(SETTINGS, true), "A4_client_google_settings_read_perm_denied");
        rSettings.info.readPermission = null;
        setProcess(ordinary);
        denied(() -> GmsProviderRuntime.acquire(SETTINGS, true), "A4_client_ordinary_google_settings_denied");
        setProcess(gms);
        denied(() -> setFactory.open(new D2ServiceRouter.App(ORDINARY, ordinary.uid),
                new D2ServiceRouter.Peer(ordinary.uid, 77), SETTINGS), "A4_server_ordinary_google_settings_denied");

        // Re-publish gservices on GMS for server negative tests
        setProcess(gms);
        GmsProviderRuntime.publish(GSERVICES, holder);
        var gsFactory = GmsM403Runtime.lastFactory;

        // A5: Ordinary caller denied on both client & server
        setProcess(ordinary);
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A5_client_ordinary_gservices_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(ORDINARY, ordinary.uid),
                new D2ServiceRouter.Peer(ordinary.uid, 77), GSERVICES),
                "A5_server_ordinary_gservices_denied");

        // A5b: Different signed core (GSF on distinct UID) cannot use Vending-only Gservices shortcut
        BmsInstallationIdentity gsfOtherUid = putPkg(GSF, 20010209, VENDING_PIN);
        setProcess(gsfOtherUid);
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A5b_client_gsf_other_uid_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(GSF, gsfOtherUid.uid),
                new D2ServiceRouter.Peer(gsfOtherUid.uid, 78), GSERVICES),
                "A5b_server_gsf_other_uid_denied");
        putPkg(GSF, 20010202, VENDING_PIN);

        // A6: Spoofed Vending signer denied
        putPkg(VENDING, vending.uid, "bad-vending-pin");
        setProcess(new BmsInstallationIdentity(VENDING, vending.uid, 10L, 11L, "/data/" + VENDING, "bad-vending-pin"));
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A6_client_spoofed_vending_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), GSERVICES),
                "A6_server_spoofed_vending_denied");
        putPkg(VENDING, vending.uid, VENDING_PIN);

        // A7: Spoofed GMS owner signer denied
        putPkg(GMS, gms.uid, "bad-gms-pin");
        rGservices.identity = new BmsInstallationIdentity(GMS, gms.uid, 10L, 11L, "/data/" + GMS, "bad-gms-pin");
        setProcess(vending);
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A7_client_spoofed_gms_owner_denied");
        putPkg(GMS, gms.uid, GMS_PIN);
        rGservices.identity = gms;

        // A8-A12: exported=false, forceUriPermissions=true, pathPermissions, unexpected read/write perm
        setProcess(vending);
        rGservices.info.exported = false;
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A8_unexported_gservices_denied");
        rGservices.info.exported = true;

        rGservices.info.forceUriPermissions = true;
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A9_force_uri_gservices_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), GSERVICES), "A9_server_force_uri_gservices_denied");
        rGservices.info.forceUriPermissions = false;

        setProcess(vending);
        rGservices.info.pathPermissions = new Object[]{ new Object() };
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A10_path_perm_gservices_denied");
        rGservices.info.pathPermissions = null;

        rGservices.info.readPermission = "android.permission.DUMP";
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A11_unexpected_read_perm_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), GSERVICES), "A11_server_unexpected_read_perm_denied");
        rGservices.info.readPermission = READ_GSERVICES;

        setProcess(vending);
        rGservices.info.writePermission = "android.permission.WRITE_SECURE_SETTINGS";
        denied(() -> GmsProviderRuntime.acquire(GSERVICES, true), "A12_unexpected_write_perm_denied");
        setProcess(gms);
        denied(() -> gsFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 99), GSERVICES), "A12_server_unexpected_write_perm_denied");
        rGservices.info.writePermission = WRITE_GSERVICES;

        // A13: Cross-user Vending denied
        putPkg(VENDING, otherUserVending.uid, VENDING_PIN);
        check(!GmsProviderRuntime.isAdmittedTriadGservicesProvider(GSERVICES, otherUserVending, rGservices),
                "A13_cross_user_vending_denied");
        putPkg(VENDING, vending.uid, VENDING_PIN);
    }

    static void testObserver() throws Exception {
        adapter.packagemanager.GmsBmsCatalogueHelper.clear();
        GmsProviderDirectory.byAuth.clear();
        BmsInstallationIdentity gms = putPkg(GMS, 20010202, GMS_PIN);
        BmsInstallationIdentity vending = putPkg(VENDING, 20010203, VENDING_PIN);
        BmsInstallationIdentity ordinary = putPkg(ORDINARY, 20010204, "1111111111111111111111111111111111111111111111111111111111111111");

        GmsProviderDirectory.Resolved rGservices = putProvider(GSERVICES, gms, true, READ_GSERVICES, WRITE_GSERVICES);
        GmsProviderDirectory.Resolved rSettings = putProvider(SETTINGS, gms, true, null, WRITE_GSETTINGS);
        putProvider("com.google.android.gms.private", gms, true, null, null);
        putProvider("com.android.vending.own", vending, true, null, null);

        // B1 & B2: Pinned Vending registers read observer on Gservices & Google Settings
        setProcess(vending);
        D2ObserverRuntime.requireUri(new Uri(GSERVICES));
        checks++;
        D2ObserverRuntime.requireUri(new Uri(SETTINGS));
        checks++;

        // B5: Pinned Vending CANNOT emit local notifyChange (write=true) on GMS Gservices
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES), true),
                "B5_vending_local_write_gservices_denied");
        denied(() -> D2ObserverRuntime.requireUri(new Uri(SETTINGS), true),
                "B5_vending_local_write_settings_denied");

        // B6 & B7: Settings with readPerm or Gservices with forceUriPermissions/pathPermissions/bad perm/unexported
        rSettings.info.readPermission = "com.google.android.providers.settings.permission.READ_GSETTINGS";
        denied(() -> D2ObserverRuntime.requireUri(new Uri(SETTINGS)), "B6_settings_read_perm_denied");
        rSettings.info.readPermission = null;

        rGservices.info.forceUriPermissions = true;
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES)), "B7_force_uri_observer_denied");
        rGservices.info.forceUriPermissions = false;

        rGservices.info.readPermission = "android.permission.DUMP";
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES)), "B7_bad_read_perm_observer_denied");
        rGservices.info.readPermission = READ_GSERVICES;

        rGservices.info.exported = false;
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES)), "B7_unexported_observer_denied");
        rGservices.info.exported = true;

        // B8: Ordinary app cannot observe Gservices
        setProcess(ordinary);
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES)), "B8_ordinary_gservices_observer_denied");

        // B3 & B9: prepare() asymmetry & peer admission/revocation
        setProcess(vending);
        resetObserverPub();
        D2ObserverRuntime.prepare();
        check(GmsM403Runtime.lastKind == D2HandleTransport.Kind.OBSERVER && GmsM403Runtime.lastTarget.exported,
                "B3_vending_observer_endpoint_exported");
        var vendingFactory = GmsM403Runtime.lastFactory;
        var gmsEp = vendingFactory.open(new D2ServiceRouter.App(GMS, gms.uid),
                new D2ServiceRouter.Peer(gms.uid, 101), "observe");
        check(gmsEp.handle() != null, "B3_vending_accepts_pinned_gms_peer");
        // Reject ordinary cross-UID peer on Vending observer endpoint
        denied(() -> vendingFactory.open(new D2ServiceRouter.App(ORDINARY, ordinary.uid),
                new D2ServiceRouter.Peer(ordinary.uid, 102), "observe"),
                "B9_vending_rejects_ordinary_peer");
        // Revoke handle if GMS signer drifts after open
        putPkg(GMS, gms.uid, "bad-gms");
        denied(gmsEp::handle, "B9_vending_revokes_drifted_gms_peer");
        putPkg(GMS, gms.uid, GMS_PIN);
        gmsEp.close();

        // GMS prepare() stays unexported and rejects cross-UID Vending peer!
        setProcess(gms);
        resetObserverPub();
        D2ObserverRuntime.prepare();
        check(GmsM403Runtime.lastTarget != null && !GmsM403Runtime.lastTarget.exported,
                "B9_gms_observer_endpoint_not_exported");
        var gmsObsFactory = GmsM403Runtime.lastFactory;
        denied(() -> gmsObsFactory.open(new D2ServiceRouter.App(VENDING, vending.uid),
                new D2ServiceRouter.Peer(vending.uid, 103), "observe"),
                "B9_gms_rejects_vending_peer");

        // B4 & B10: Remote notifyChange on Vending from authenticated GMS peer
        setProcess(vending);
        Binder.uid = gms.uid;
        Binder.pid = 101;
        D2OperationPermission.activeScope = true;
        D2OperationPermission.authPkg = GMS;
        check(D2ObserverRuntime.remoteFrame("@D2_OBSERVER:" + GMS), "B4_remote_frame_from_gms_accepted");
        D2ObserverRuntime.requireUri(new Uri(GSERVICES), true);
        checks++;
        D2ObserverRuntime.requireUri(new Uri(SETTINGS), true);
        checks++;

        // B10a: Remote register (write=false) over OBSERVER channel MUST be rejected!
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES), false),
                "B10_remote_register_over_observer_denied");
        // B10b: Remote notifyChange for an authority GMS does NOT own MUST be rejected!
        denied(() -> D2ObserverRuntime.requireUri(new Uri("com.android.vending.own"), true),
                "B10_remote_notify_non_owned_authority_denied");
        // B10b2: Remote notifyChange from a DIFFERENT pinned core (GSF on another UID) for GMS-owned Gservices MUST be rejected!
        BmsInstallationIdentity gsfOtherUid = putPkg(GSF, 20010209, VENDING_PIN);
        Binder.uid = gsfOtherUid.uid;
        D2OperationPermission.authPkg = GSF;
        denied(() -> D2ObserverRuntime.requireUri(new Uri(GSERVICES), true),
                "B10_remote_notify_non_owner_core_uid_denied");
        putPkg(GSF, gms.uid, VENDING_PIN);
        Binder.uid = gms.uid;
        D2OperationPermission.authPkg = GMS;
        // B10c: Remote notifyChange for an unrelated GMS authority MUST be rejected!
        denied(() -> D2ObserverRuntime.requireUri(new Uri("com.google.android.gms.private"), true),
                "B10_remote_notify_unrelated_gms_authority_denied");
        // B10d: Spoofed callingPackage in remoteFrame MUST be rejected!
        denied(() -> D2ObserverRuntime.remoteFrame("@D2_OBSERVER:" + GSF),
                "B10_remote_frame_spoofed_package_denied");
        // B10e: Ordinary peer claiming remoteFrame MUST be rejected!
        Binder.uid = ordinary.uid;
        D2OperationPermission.authPkg = ORDINARY;
        denied(() -> D2ObserverRuntime.remoteFrame("@D2_OBSERVER:" + ORDINARY),
                "B10_remote_frame_ordinary_peer_denied");

        // B11: GMS notifyRemote forwards ONLY Gservices/Settings URIs to live Vending, never private GMS URIs
        setProcess(gms);
        List<Uri> delivered = new ArrayList<>();
        List<String> deliveredCaller = new ArrayList<>();
        IContentService fakeRemote = new IContentService.Stub() {
            @Override
            public void notifyChange(Uri[] uris, android.database.IContentObserver observer,
                    boolean wantsSelf, int flags, int user, int targetSdk, String callingPackage) {
                delivered.addAll(Arrays.asList(uris));
                deliveredCaller.add(callingPackage);
            }
        };
        GmsM403Runtime.onOpen = (target, action) -> {
            if (VENDING.equals(target.owner.packageName)) {
                return new D2HandleTransport.Binding<IBinder>() {
                    public IBinder handle() { return fakeRemote.asBinder(); }
                    public D2ServiceRouter.Peer peer() { return new D2ServiceRouter.Peer(vending.uid, 200); }
                    public boolean isAlive() { return true; }
                    public void close() {}
                };
            }
            return null;
        };
        try {
            D2ObserverRuntime.notifyRemote(
                    new Uri[]{ new Uri(GSERVICES, "content://" + GSERVICES + "/k"),
                               new Uri("com.google.android.gms.private", "content://com.google.android.gms.private/x") },
                    null, false, 0, 100);
        } finally {
            GmsM403Runtime.onOpen = null;
        }
        check(delivered.size() == 1 && GSERVICES.equals(delivered.get(0).getAuthority()),
                "B11_notify_remote_filters_only_gservices_to_vending");
        check(deliveredCaller.size() == 1 && ("@D2_OBSERVER:" + GMS).equals(deliveredCaller.get(0)),
                "B11_notify_remote_sets_remote_frame_tag");
    }

    static void testPeer() throws Exception {
        checks += PeerGservicesProbe.runAll();
    }

    public static void main(String[] args) throws Exception {
        String selector = args.length == 0 ? "all" : args[0];
        if ("all".equals(selector) || "provider".equals(selector)) testProvider();
        if ("all".equals(selector) || "observer".equals(selector)) testObserver();
        if ("all".equals(selector) || "peer".equals(selector)) testPeer();
        System.out.println("R4T_PASS selector=" + selector + " checks=" + checks);
    }
}
'''

CATALOGUE_HELPER = '''package adapter.packagemanager;
public final class GmsBmsCatalogueHelper {
    public static void clear() { GmsBmsCatalogue.rows.clear(); }
    public static void put(String name, BmsInstallationIdentity id, String pin) {
        GmsBmsCatalogue.rows.put(name, new GmsBmsCatalogue.Entry(id, pin));
    }
}
'''


def build_peer_probe(peer_text: str) -> str:
    methods = ''.join(extract_method(peer_text, sig) for sig in (
        '    private static boolean androidPermission(',
        '    private static PackageParser.Package verifiedRequester(',
        '    private static boolean defines(',
        '    private static boolean signatureGrant(',
        '    private static String fingerprint(',
        '    private static String signer(',
    ))
    return '''package adapter.activity;
import android.content.pm.*;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;
import java.util.function.Consumer;

public final class PeerGservicesProbe {
    static final String VENDING = "com.android.vending";
    static final String GMS = "com.google.android.gms";
    static final String GSF = "com.google.android.gsf";
    static final String READ_GSERVICES = "com.google.android.providers.gsf.permission.READ_GSERVICES";
    static final String WRITE_GSERVICES = "com.google.android.providers.gsf.permission.WRITE_GSERVICES";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String VENDING_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String VENDING_SIGNER = VENDING_PIN;

    record D2Installation(int uid, int token, String bundle, String fingerprint) {}
    record Proof(D2Installation installation, String signerDigest) {}
    record D2PermissionPackage(String bundle, int uid, String fingerprint) {
        boolean matches(D2Installation caller) { return bundle.equals(caller.bundle()) && uid == caller.uid(); }
    }
    static final class Target { final Owner owner = new Owner(); }
    static final class Owner { int uid; }
    static boolean isOfficialVending(D2Installation i) { return false; }

    static List<D2PermissionPackage> catalogue = List.of();
    static List<D2PermissionPackage> secondCatalogue = null;
    static int catalogueReads;
    static final Map<String, PackageParser.Package> manifests = new HashMap<>();
    static final Map<String, String> signerOverride = new HashMap<>();

    static class PackageManagerAdapter {
        static D2Installation d2Installation(int uid, String bundle) { return null; }
        static List<D2PermissionPackage> d2PermissionPackages() {
            catalogueReads++;
            if (catalogueReads >= 2 && secondCatalogue != null) return secondCatalogue;
            return catalogue;
        }
    }

    static class AndroidPackageResolver {
        static PackageParser.Package d2ReadInstalledManifest(D2Installation i) { return manifests.get(i.bundle()); }
        static Map<String, Integer> frameworkPermissionLevels() { return Map.of("android.permission.INTERNET", 0); }
        static PackageParser.Package d2ReadPermissionManifest(D2PermissionPackage p, boolean verify) {
            return manifests.get(p.bundle());
        }
        static SigningDetails d2VerifiedSigningDetails(PackageParser.Package p) { return p.mSigningDetails; }
    }

    static void requireCurrentInstallation(D2Installation caller) {}

''' + methods.replace(
        '            byte[] digest = MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray());\n'
        '            String actual = java.util.HexFormat.of().formatHex(digest);',
        '            String actual = signerOverride.getOrDefault(new String(signatures[0].toByteArray()),'
        ' java.util.HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray())));',
    ) + '''
    static int checks;
    static void check(boolean ok, String label) {
        checks++;
        if (!ok) throw new AssertionError(label);
    }

    static PackageParser.Package pkg(String tag, String pin, boolean grantCap,
            List<String> reqs, Map<String, Integer> defs) {
        signerOverride.put(tag, pin);
        PackageParser.Package p = new PackageParser.Package();
        p.requestedPermissions.addAll(reqs);
        for (var e : defs.entrySet()) {
            PackageParser.Permission perm = new PackageParser.Permission();
            perm.info.name = e.getKey();
            perm.info.protectionLevel = e.getValue();
            p.permissions.add(perm);
        }
        p.mSigningDetails = new SigningDetails(new Signature(tag.getBytes()), grantCap);
        return p;
    }

    static boolean eval(D2Installation caller, String perm) throws IOException {
        catalogueReads = 0;
        return androidPermission(new Proof(caller, caller.fingerprint()), perm, null, null);
    }

    public static int runAll() throws Exception {
        checks = 0;
        D2Installation vending = new D2Installation(20010203, 1, VENDING, VENDING_PIN);
        D2Installation ordinary = new D2Installation(20010204, 2, "com.example.ordinary",
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
        D2Installation spoofVending = new D2Installation(20010203, 3, VENDING,
                "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");

        D2PermissionPackage pGms = new D2PermissionPackage(GMS, 20010202, GMS_PIN);
        D2PermissionPackage pGsf = new D2PermissionPackage(GSF, 20010202, VENDING_PIN);
        D2PermissionPackage pVend = new D2PermissionPackage(VENDING, 20010203, VENDING_PIN);

        manifests.clear();
        manifests.put(GMS, pkg("gms-key", GMS_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE,
                       "com.google.android.gms.OTHER_NORMAL", PermissionInfo.PROTECTION_NORMAL)));
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));
        manifests.put(VENDING, pkg("vending-key", VENDING_PIN, true,
                List.of(READ_GSERVICES, WRITE_GSERVICES, "com.google.android.gms.OTHER_NORMAL"), Map.of()));
        manifests.put("com.example.ordinary", pkg("ord-key", ordinary.fingerprint(), true,
                List.of(READ_GSERVICES), Map.of()));
        secondCatalogue = null;

        // C1: Pinned Vending + GMS & GSF shared-UID dual declaration -> READ_GSERVICES GRANTED
        catalogue = List.of(pVend, pGms, pGsf);
        check(eval(vending, READ_GSERVICES), "C1_vending_read_gservices_gms_plus_gsf_granted");

        // C2: GMS-only -> READ_GSERVICES GRANTED
        catalogue = List.of(pVend, pGms);
        check(eval(vending, READ_GSERVICES), "C2_vending_read_gservices_gms_only_granted");

        // C3: WRITE_GSERVICES (signature) with GMS+GSF shared UID -> GRANTED
        catalogue = List.of(pVend, pGms, pGsf);
        check(eval(vending, WRITE_GSERVICES), "C3_vending_write_gservices_gms_plus_gsf_granted");

        // C4: Third-party evil package also defines READ_GSERVICES -> DENIED
        D2PermissionPackage pEvil = new D2PermissionPackage("com.evil.pkg", 20010299, "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc");
        manifests.put("com.evil.pkg", pkg("evil-key", pEvil.fingerprint(), true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL)));
        catalogue = List.of(pVend, pEvil, pGms, pGsf);
        check(!eval(vending, READ_GSERVICES), "C4_third_party_dup_definer_denied");

        // C5: GMS & GSF on DIFFERENT UIDs -> DENIED
        catalogue = List.of(pVend, pGms, new D2PermissionPackage(GSF, 20010299, VENDING_PIN));
        check(!eval(vending, READ_GSERVICES), "C5_different_uid_gms_gsf_denied");

        // C6: Spoofed GSF fingerprint alongside GMS -> DENIED
        manifests.put(GSF, pkg("gsf-bad", "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd", true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL)));
        catalogue = List.of(pVend, pGms, new D2PermissionPackage(GSF, 20010202,
                "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"));
        check(!eval(vending, READ_GSERVICES), "C6_spoofed_gsf_denied");
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));

        // C7: Ordinary app & spoofed Vending requesting READ_GSERVICES -> DENIED/UNKNOWN
        catalogue = List.of(new D2PermissionPackage(ordinary.bundle(), ordinary.uid(), ordinary.fingerprint()), pGms);
        boolean ordinaryUnknown = false;
        try {
            check(!eval(ordinary, READ_GSERVICES), "C7_ordinary_read_gservices_must_not_grant");
        } catch (IOException expected) {
            ordinaryUnknown = "UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT".equals(expected.getMessage());
        }
        check(ordinaryUnknown, "C7_ordinary_read_gservices_stays_unverified_custom_normal");

        manifests.put(VENDING, pkg("spoof-vend", spoofVending.fingerprint(), true, List.of(READ_GSERVICES), Map.of()));
        catalogue = List.of(new D2PermissionPackage(VENDING, spoofVending.uid(), spoofVending.fingerprint()), pGms);
        boolean spoofUnknown = false;
        try {
            check(!eval(spoofVending, READ_GSERVICES), "C7_spoof_vending_must_not_grant");
        } catch (IOException expected) {
            spoofUnknown = "UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT".equals(expected.getMessage());
        }
        check(spoofUnknown, "C7_spoof_vending_stays_unverified_custom_normal");

        // C7b: Non-Vending package sharing VENDING_PIN (e.g. GSF) cannot use Vending-only READ_GSERVICES shortcut
        D2Installation gsfCaller = new D2Installation(20010202, 4, GSF, VENDING_PIN);
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, true, List.of(READ_GSERVICES), Map.of()));
        catalogue = List.of(new D2PermissionPackage(GSF, gsfCaller.uid(), VENDING_PIN), pGms);
        boolean gsfReadUnknown = false;
        try {
            check(!eval(gsfCaller, READ_GSERVICES), "C7b_gsf_cannot_use_vending_read_gservices_shortcut");
        } catch (IOException expected) {
            gsfReadUnknown = "UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT".equals(expected.getMessage());
        }
        check(gsfReadUnknown, "C7b_gsf_read_gservices_stays_unverified_custom_normal");
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));

        // C8: Pinned Vending NOT requesting READ_GSERVICES -> DENIED
        manifests.put(VENDING, pkg("vending-key", VENDING_PIN, true, List.of(), Map.of()));
        catalogue = List.of(pVend, pGms, pGsf);
        check(!eval(vending, READ_GSERVICES), "C8_missing_uses_permission_denied");
        manifests.put(VENDING, pkg("vending-key", VENDING_PIN, true,
                List.of(READ_GSERVICES, WRITE_GSERVICES, "com.google.android.gms.OTHER_NORMAL"), Map.of()));

        // C9: Pinned Vending requesting ANY OTHER custom normal permission -> UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT
        catalogue = List.of(pVend, pGms);
        boolean otherNormalUnknown = false;
        try {
            eval(vending, "com.google.android.gms.OTHER_NORMAL");
        } catch (IOException expected) {
            otherNormalUnknown = "UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT".equals(expected.getMessage());
        }
        check(otherNormalUnknown, "C9_other_custom_normal_stays_unverified");

        // C10: READ_GSERVICES with non-normal protectionLevel (e.g. DANGEROUS or NORMAL|PRIVILEGED) -> DENIED
        manifests.put(GMS, pkg("gms-key", GMS_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL | PermissionInfo.PROTECTION_FLAG_PRIVILEGED)));
        catalogue = List.of(pVend, pGms);
        check(!eval(vending, READ_GSERVICES), "C10_privileged_flag_read_gservices_denied");
        manifests.put(GMS, pkg("gms-key", GMS_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));

        // C11a: Missing APK v3 lineage PERMISSION capability on primary GMS definer -> DENIED
        manifests.put(GMS, pkg("gms-key", GMS_PIN, false, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));
        catalogue = List.of(pVend, pGms);
        check(!eval(vending, READ_GSERVICES), "C11a_primary_lineage_missing_denied");
        manifests.put(GMS, pkg("gms-key", GMS_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));

        // C11b: Missing APK v3 lineage PERMISSION capability on secondary GSF definer -> DENIED
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, false, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));
        catalogue = List.of(pVend, pGms, pGsf);
        check(!eval(vending, READ_GSERVICES), "C11b_secondary_lineage_missing_denied");
        manifests.put(GSF, pkg("gsf-key", VENDING_PIN, true, List.of(),
                Map.of(READ_GSERVICES, PermissionInfo.PROTECTION_NORMAL,
                       WRITE_GSERVICES, PermissionInfo.PROTECTION_SIGNATURE)));

        // C12: Catalogue drift during check -> throws IOException
        catalogue = List.of(pVend, pGms, pGsf);
        secondCatalogue = List.of(pVend, pGms);
        boolean drifted = false;
        try {
            eval(vending, READ_GSERVICES);
        } catch (IOException expected) {
            drifted = true;
        } finally {
            secondCatalogue = null;
        }
        check(drifted, "C12_catalogue_drift_throws");
        return checks;
    }
}
'''


def build_sources(texts: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in (
        GMS_PROVIDER_RUNTIME,
        D2_OBSERVER_RUNTIME,
        GSERVICES_POLICY,
        D2_PROVIDER_CLIENT,
        D2_HANDLE_TRANSPORT,
        D2_SERVICE_ROUTER,
        GMS_PACKAGE_TRUST,
        BMS_IDENTITY,
    ):
        text = texts[path]
        pkg = re.search(r'package ([\w.]+);', text).group(1)
        out[pkg + '.' + Path(path).stem] = text
    for name, body in STUBS.items():
        out[name] = 'package ' + name.rsplit('.', 1)[0] + ';' + body
    out['adapter.packagemanager.GmsBmsCatalogueHelper'] = CATALOGUE_HELPER
    out['adapter.activity.PeerGservicesProbe'] = build_peer_probe(texts[D2_PEER_IDENTITY])
    out['adapter.contentprovider.R4tProbe'] = PROBE
    return out


def run_cmd(work: Path, argv: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(argv, cwd=work, capture_output=True, timeout=90)


def main() -> int:
    original = {p: (ROOT / p).read_text() for p in FILES}
    if mutanchors is not None and mutanchors.only():
        for name, path, before, _after, _sel in MUTANTS:
            mutanchors.check(name, original[path], before)
        mutanchors.done(len(MUTANTS))

    jdk = hostreq.jdk_bin('host_r4t_m13_cross_uid_observer_test')
    out = Path(tempfile.mkdtemp(prefix='r4t-m13-'))
    (out / 'SOURCE-SHA256.json').write_text(json.dumps(
        {p: hashlib.sha256(s.encode()).hexdigest() for p, s in original.items()}, indent=2
    ) + '\n')

    selftest = '--selftest-mutations' in sys.argv
    jobs = [('baseline', None, None, None, 'all')] + (list(MUTANTS) if selftest else [])
    results = []
    for name, path, before, after, selector in jobs:
        work = out / name
        work.mkdir()
        texts = dict(original)
        if path is not None:
            count = texts[path].count(before)
            if count != 1:
                print(f'{name} BADPAT count={count}', flush=True)
                results.append({'id': name, 'status': 'BADPAT'})
                continue
            texts[path] = texts[path].replace(before, after, 1)
        for cls, body in build_sources(texts).items():
            dst = work / (cls.replace('.', '/') + '.java')
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(body)
        q = run_cmd(work, [str(jdk / 'javac'), '-d', str(work / 'classes'), *[str(f) for f in sorted(work.rglob('*.java'))]])
        if q.returncode != 0:
            status = 'NOCOMPILE'
            print(f'{name} {status}', flush=True)
            if path is None:
                print(q.stderr.decode(errors='replace'), flush=True)
            results.append({'id': name, 'status': status})
            if path is None:
                break
            continue
        r = run_cmd(work, [str(jdk / 'java'), '-cp', str(work / 'classes'), 'adapter.contentprovider.R4tProbe', selector])
        if path is None:
            status = 'PASS' if r.returncode == 0 else 'FAIL'
            print(f'{name} {status} {r.stdout.decode(errors="replace").strip()}', flush=True)
            if r.returncode != 0:
                print(r.stderr.decode(errors='replace'), flush=True)
                results.append({'id': name, 'status': status})
                break
        else:
            if r.returncode != 0 and b'java.lang.AssertionError' in r.stderr:
                status = 'KILLED'
            elif r.returncode == 0:
                status = 'SURVIVED'
            else:
                status = 'ERROR'
                print(r.stderr.decode(errors='replace'), flush=True)
            print(f'{name} {status}', flush=True)
        results.append({'id': name, 'status': status})

    (out / 'RESULTS.json').write_text(json.dumps(results, indent=2) + '\n')
    ok = bool(results) and results[0]['status'] == 'PASS' and all(x['status'] == 'KILLED' for x in results[1:])
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
