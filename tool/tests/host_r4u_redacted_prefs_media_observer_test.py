#!/usr/bin/env python3
# host-suite: darwin-safe
"""Round r4u host & mutation tests for:
  1. D2ObserverRuntime local read-only 'media' observer admission for ordinary apps
     when provider catalogue is incomplete and the caller's own APK does not declare 'media'
     (writes, cross-UID callers, non-ordinary core callers, self-declared 'media',
     Android-owned 'media', non-catalogue IllegalStateException, and other authorities
     remain strictly fail-closed).
  2. ContextImpl.getSharedPreferences(String, int) returning immutable in-memory
     EMPTY_REDACTED_GMS_PREFS on synthetic /nonexistent/redacted/com.google.android.gms
     CE placeholder contexts (zero disk I/O, zero GMS data exposure, commit()==false,
     checkMode enforced, device-protected storage and real foreign UIDs remain fail-closed).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

ROOT = Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index('--source-root') + 1]).resolve()

D2_OBSERVER_RUNTIME = 'src/framework/app-bridge/contentprovider/java/D2ObserverRuntime.java'
GSERVICES_POLICY = 'src/framework/app-bridge/contentprovider/java/GservicesProviderPolicy.java'
D2_HANDLE_TRANSPORT = 'src/framework/app-bridge/activity/java/D2HandleTransport.java'
D2_SERVICE_ROUTER = 'src/framework/app-bridge/activity/java/D2ServiceRouter.java'
BMS_IDENTITY = 'src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java'
CONTEXT_PATCH = 'src/aosp_patches/frameworks/base/core/java/android/app/ContextImpl.java.patch'
CONTEXT_PREFS_PATCH = (
    'src/aosp_patches/frameworks/base/core/java/android/app/ContextImpl.gms-d2-preferences.java.patch'
)

OBSERVER_MUTANTS = [
    (
        'R4U_M01_allow_media_write',
        '        } else if (!write && scopedCaller == null && remoteObserverSender == null\n'
        '                && "media".equals(uri.getAuthority())) {',
        '        } else if (scopedCaller == null && remoteObserverSender == null\n'
        '                && "media".equals(uri.getAuthority())) {',
    ),
    (
        'R4U_M02_allow_media_cross_uid',
        '        } else if (!write && scopedCaller == null && remoteObserverSender == null\n'
        '                && "media".equals(uri.getAuthority())) {',
        '        } else if (!write\n'
        '                && "media".equals(uri.getAuthority())) {',
    ),
    (
        'R4U_M03_allow_any_authority_media',
        '        } else if (!write && scopedCaller == null && remoteObserverSender == null\n'
        '                && "media".equals(uri.getAuthority())) {',
        '        } else if (!write && scopedCaller == null && remoteObserverSender == null\n'
        '                && true) {',
    ),
    (
        'R4U_M04_skip_ordinary_acq_media',
        '            } catch (GmsProviderDirectory.IncompleteProviderCatalogue incomplete) {\n'
        '                if (!GmsProviderDirectory.ordinaryAcquisition())\n'
        '                    throw new SecurityException("Media observer owner evidence unavailable", incomplete);',
        '            } catch (GmsProviderDirectory.IncompleteProviderCatalogue incomplete) {\n'
        '                if (false)\n'
        '                    throw new SecurityException("Media observer owner evidence unavailable", incomplete);',
    ),
    (
        'R4U_M05_skip_self_declared_media',
        '                    if (adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider(uri.getAuthority()) != null)\n'
        '                        throw new SecurityException("Android media observer owner unavailable");',
        '                    if (false)\n'
        '                        throw new SecurityException("Android media observer owner unavailable");',
    ),
    (
        'R4U_M06_swallow_non_catalogue_ise_media',
        '            } catch (IllegalStateException unavailable) {\n'
        '                throw new SecurityException("Media observer owner evidence unavailable", unavailable);\n'
        '            }',
        '            } catch (IllegalStateException unavailable) {\n'
        '                owner = null;\n'
        '            }',
    ),
]

PREFS_MUTANTS = [
    (
        'R4U_M07_skip_de_guard_redacted_prefs',
        '+            if (deviceProtected) checkD2StorageOwner();\n'
        '+            if (d2StorageEnabled() && !deviceProtected && isRedactedGmsPlaceholder()) {',
        '+            if (d2StorageEnabled() && isRedactedGmsPlaceholder()) {\n'
        '+                checkMode(mode);\n'
        '+                return EMPTY_REDACTED_GMS_PREFS;\n'
        '+            }\n'
        '+            if (deviceProtected) checkD2StorageOwner();\n'
        '+            if (false) {',
    ),
    (
        'R4U_M08_skip_placeholder_check_prefs',
        '+            if (d2StorageEnabled() && !deviceProtected && isRedactedGmsPlaceholder()) {',
        '+            if (d2StorageEnabled() && !deviceProtected && true) {',
    ),
    (
        'R4U_M09_commit_true_redacted_editor',
        '+                @Override public boolean commit() { return false; }',
        '+                @Override public boolean commit() { return true; }',
    ),
]


OBSERVER_STUBS = {
    'android.os.IBinder': 'public interface IBinder {}',
    'android.os.Binder': '''public class Binder implements IBinder {
        public static int uid = 20010500, pid = 42;
        public static int getCallingUid() { return uid; }
        public static int getCallingPid() { return pid; }
    }''',
    'android.os.Process': '''public class Process {
        public static int myUid = 20010500, myPid = 42;
        public static int myUid() { return myUid; }
        public static int myPid() { return myPid; }
    }''',
    'android.os.UserHandle': '''public class UserHandle {
        public static final int USER_CURRENT = -2, USER_CURRENT_OR_SELF = -3, USER_ALL = -1;
        public static int getUserId(int uid) { return uid / 200000; }
    }''',
    'android.os.SystemClock': 'public class SystemClock { public static long elapsedRealtime() { return 1000L; } }',
    'android.net.Uri': '''public class Uri {
        private final String auth;
        private final String raw;
        public Uri(String auth) { this(auth, "content://" + auth); }
        public Uri(String auth, String raw) { this.auth = auth; this.raw = raw; }
        public String getAuthority() { return auth; }
        @Override public String toString() { return raw; }
    }''',
    'android.content.ContentResolver': 'public class ContentResolver { public static final int NOTIFY_SYNC_TO_NETWORK = 1; }',
    'android.content.IContentService': '''public interface IContentService {
        default android.os.IBinder asBinder() { return null; }
        void notifyChange(android.net.Uri[] uris, android.database.IContentObserver observer,
                boolean wantsSelf, int flags, int user, int targetSdk, String callingPackage);
        abstract class Stub extends android.os.Binder implements IContentService {
            @Override public android.os.IBinder asBinder() { return this; }
            public static IContentService asInterface(android.os.IBinder b) {
                return b instanceof IContentService ? (IContentService) b : null;
            }
        }
    }''',
    'android.database.IContentObserver': 'public interface IContentObserver { default android.os.IBinder asBinder() { return null; } }',
    'android.content.pm.ProviderInfo': '''public class ProviderInfo {
        public String authority, packageName;
        public boolean exported = true, forceUriPermissions = false;
    }''',
    'adapter.core.AdapterLog': '''public class AdapterLog {
        public static void d(String t, String m) {}
        public static void i(String t, String m) {}
        public static void w(String t, String m) {}
        public static void e(String t, String m) {}
    }''',
    'adapter.core.GmsM403Flags': 'public class GmsM403Flags { public static boolean content() { return true; } }',
    'adapter.core.GmsM403Runtime': '''public class GmsM403Runtime {
        public static adapter.packagemanager.BmsInstallationIdentity own =
                new adapter.packagemanager.BmsInstallationIdentity("com.example.ordinary", 20010500, 1L, 1L, "fp", "/app/ordinary.apk");
        public static Session session() { return new Session(); }
        public static class Session {
            public final adapter.packagemanager.BmsInstallationIdentity identity = own;
            public final int user = android.os.UserHandle.getUserId(own.uid);
            public final String process = own.packageName;
            public void requireCurrent() {}
        }
        public static adapter.activity.D2HandleTransport<android.os.IBinder> transport() {
            throw new UnsupportedOperationException();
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
        public <T> void submit(adapter.core.GmsM403Runtime.Session session, OwnSyncThreads.Work<T> work) {}
    }''',
    'adapter.activity.D2OperationPermission': '''public class D2OperationPermission {
        public static boolean activeScope;
        public static String authPkg;
        public static String providerScopeAuth;
        public static String providerScopePkg;
        public static boolean hasActiveAuthenticatedScope() { return activeScope; }
        public static String authenticatedPackage() { return activeScope ? authPkg : null; }
        public static String authenticatedProviderPackage(String authority) {
            return activeScope && authority != null && authority.equals(providerScopeAuth) ? providerScopePkg : null;
        }
    }''',
    'adapter.packagemanager.GmsSameUidProcesses': '''public class GmsSameUidProcesses {
        public static final class Record {
            public final BmsInstallationIdentity identity;
            public final String process;
            public Record(BmsInstallationIdentity id, String proc) { identity = id; process = proc; }
            public String key(String kind) { return kind + ":" + identity.packageName; }
            public adapter.activity.D2ServiceRouter.Target target(String kind) {
                return new adapter.activity.D2ServiceRouter.Target(
                        new adapter.activity.D2ServiceRouter.App(identity.packageName, identity.uid),
                        key(kind), process, false, null);
            }
            public void requireCurrent() {}
        }
        public static Record own() {
            var s = adapter.core.GmsM403Runtime.session();
            return new Record(s.identity, s.process);
        }
        public static java.util.List<Record> current() { return java.util.List.of(own()); }
    }''',
    'adapter.packagemanager.PackageManagerAdapter': '''public class PackageManagerAdapter {
        public static BmsInstallationIdentity d2InstalledIdentity(String pkg) {
            return new BmsInstallationIdentity(pkg, android.os.Process.myUid(), 1L, 1L, "fp", "/app/" + pkg + ".apk");
        }
    }''',
    'adapter.packagemanager.GmsPackageTrust': '''public class GmsPackageTrust {
        public static boolean allowProvider = false;
        public static BmsInstallationIdentity peerIdentity =
                new BmsInstallationIdentity("com.example.peer", 20010999, 1L, 1L, "fp", "/app/peer.apk");
        public static BmsInstallationIdentity currentIdentity(String pkg) { return peerIdentity; }
        public static boolean signedCore(String pkg, int uid) { return false; }
        public static boolean provider(BmsInstallationIdentity caller, BmsInstallationIdentity owner, boolean exported) {
            return allowProvider;
        }
    }''',
    'adapter.packagemanager.AndroidPackageResolver': '''public class AndroidPackageResolver {
        public static android.content.pm.ProviderInfo selfDeclared = null;
        public static boolean throwUnavailable = false;
        public static android.content.pm.ProviderInfo findCurrentDeclaredProvider(String auth) {
            if (throwUnavailable) throw new IllegalStateException("self declaration unavailable");
            return selfDeclared;
        }
    }''',
    'adapter.packagemanager.GmsProviderDirectory': '''public class GmsProviderDirectory {
        public static class IncompleteProviderCatalogue extends IllegalStateException {
            public IncompleteProviderCatalogue(String msg) { super(msg); }
        }
        public static class Resolved {
            public final BmsInstallationIdentity identity;
            public final android.content.pm.ProviderInfo info;
            public boolean enabledCurrent = true;
            public Resolved(BmsInstallationIdentity id, android.content.pm.ProviderInfo pi) {
                identity = id; info = pi;
            }
            public void requireEnabledCurrent() {
                if (!enabledCurrent) throw new IllegalStateException("disabled");
            }
        }
        public static int mode = 0; // 0=incomplete, 1=null, 2=non-catalogue ISE, 3=resolved
        public static boolean ordinary = true;
        public static Resolved resolvedOwner = null;
        public static boolean ordinaryAcquisition() { return ordinary; }
        public static Resolved resolve(String authority) {
            if (mode == 0) throw new IncompleteProviderCatalogue("Provider ownership catalogue unknown");
            if (mode == 1) return null;
            if (mode == 2) throw new IllegalStateException("BMS transport failed");
            return resolvedOwner;
        }
        public static Resolved requireResolved(String authority) {
            try {
                Resolved r = resolve(authority);
                if (r == null) throw new SecurityException("Provider owner evidence unavailable");
                return r;
            } catch (IllegalStateException e) {
                throw new SecurityException("Provider owner evidence unavailable", e);
            }
        }
    }''',
    'adapter.contentprovider.GmsProviderRuntime': '''public class GmsProviderRuntime {
        public static boolean allowCrossUidGservices = false;
        public static void requireObserverAccess(android.content.pm.ProviderInfo info, boolean write) {}
        public static boolean isAdmittedCrossUidGservicesObserver(
                String auth, adapter.packagemanager.BmsInstallationIdentity caller,
                adapter.packagemanager.GmsProviderDirectory.Resolved owner) {
            return allowCrossUidGservices;
        }
        public static boolean isAdmittedCrossUidObserverPeer(
                adapter.packagemanager.BmsInstallationIdentity sender,
                adapter.packagemanager.BmsInstallationIdentity receiver) {
            return false;
        }
    }''',
}

OBSERVER_DRIVER = '''
import adapter.activity.D2OperationPermission;
import adapter.contentprovider.D2ObserverRuntime;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsPackageTrust;
import adapter.packagemanager.GmsProviderDirectory;
import android.content.pm.ProviderInfo;
import android.net.Uri;
import android.os.Binder;
import android.os.Process;

public class ObserverDriver {
    static void reset() {
        Process.myUid = 20010500;
        Binder.uid = 20010500;
        D2OperationPermission.activeScope = false;
        D2OperationPermission.authPkg = null;
        D2OperationPermission.providerScopeAuth = null;
        D2OperationPermission.providerScopePkg = null;
        GmsProviderDirectory.mode = 0; // IncompleteProviderCatalogue
        GmsProviderDirectory.ordinary = true;
        GmsProviderDirectory.resolvedOwner = null;
        AndroidPackageResolver.selfDeclared = null;
        AndroidPackageResolver.throwUnavailable = false;
        GmsPackageTrust.allowProvider = false;
    }

    static void expectThrows(String label, Runnable r) {
        try {
            r.run();
        } catch (SecurityException expected) {
            return;
        }
        throw new AssertionError("Expected SecurityException for: " + label);
    }

    public static void main(String[] args) {
        Uri mediaUri = new Uri("media", "content://media/external/images/media");

        // 1. Positive: ordinary local read-only media observer with IncompleteProviderCatalogue
        reset();
        D2ObserverRuntime.requireUri(mediaUri, false);

        // 2. Positive: ordinary local read-only media observer when resolve("media") == null
        reset();
        GmsProviderDirectory.mode = 1;
        D2ObserverRuntime.requireUri(mediaUri, false);

        // 3. Negative: write=true (notifyChange) on media MUST fail-closed
        reset();
        expectThrows("media write", () -> D2ObserverRuntime.requireUri(mediaUri, true));

        // 4. Negative: cross-UID caller on media (even with authenticated provider scope) MUST fail-closed
        reset();
        Binder.uid = 20010999;
        D2OperationPermission.activeScope = true;
        D2OperationPermission.providerScopeAuth = "media";
        D2OperationPermission.providerScopePkg = "com.example.peer";
        GmsPackageTrust.allowProvider = true;
        expectThrows("media cross-uid", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 5. Negative: non-ordinary core caller (ordinaryAcquisition()==false) with IncompleteProviderCatalogue
        reset();
        GmsProviderDirectory.ordinary = false;
        expectThrows("media non-ordinary incomplete", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 6. Negative: non-catalogue IllegalStateException on media MUST fail-closed
        reset();
        GmsProviderDirectory.mode = 2;
        expectThrows("media non-catalogue ISE", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 7. Negative: caller's own APK declares "media" -> MUST fail-closed
        reset();
        ProviderInfo ownMedia = new ProviderInfo();
        ownMedia.authority = "media";
        AndroidPackageResolver.selfDeclared = ownMedia;
        expectThrows("media self-declared", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 8. Negative: findCurrentDeclaredProvider throws IllegalStateException -> MUST fail-closed
        reset();
        AndroidPackageResolver.throwUnavailable = true;
        expectThrows("media declaration unavailable", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 9. Negative: Android-owned "media" resolved in another UID -> MUST fail-closed
        reset();
        GmsProviderDirectory.mode = 3;
        ProviderInfo foreignPi = new ProviderInfo();
        foreignPi.authority = "media";
        foreignPi.exported = true;
        GmsProviderDirectory.resolvedOwner = new GmsProviderDirectory.Resolved(
                new BmsInstallationIdentity("com.android.providers.media", 20010888, 1L, 1L, "fp", "/app/media.apk"), foreignPi);
        expectThrows("media foreign android owner", () -> D2ObserverRuntime.requireUri(mediaUri, false));

        // 10. Negative: other authorities (contacts, sms, unknown) with IncompleteProviderCatalogue MUST fail-closed
        reset();
        expectThrows("contacts incomplete", () -> D2ObserverRuntime.requireUri(new Uri("com.android.contacts"), false));
        expectThrows("sms incomplete", () -> D2ObserverRuntime.requireUri(new Uri("sms"), false));
        expectThrows("unknown incomplete", () -> D2ObserverRuntime.requireUri(new Uri("com.example.other"), false));

        System.out.println("OBSERVER_DRIVER_PASS");
    }
}
'''


def write_java(root: Path, fqcn: str, body: str) -> Path:
    parts = fqcn.split('.')
    pkg = '.'.join(parts[:-1])
    path = root / '/'.join(parts[:-1]) / (parts[-1] + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f'package {pkg};\n' if pkg else ''
    path.write_text(header + body + '\n')
    return path


def run_observer_suite(javac: str, java: str, observer_src: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix='r4u_obs_') as td:
        work = Path(td)
        src = work / 'src'
        cls = work / 'cls'
        cls.mkdir()
        for fqcn, body in OBSERVER_STUBS.items():
            write_java(src, fqcn, body)
        for rel, subpkg, override in (
            (D2_OBSERVER_RUNTIME, 'adapter/contentprovider', observer_src),
            (GSERVICES_POLICY, 'adapter/contentprovider', None),
            (D2_HANDLE_TRANSPORT, 'adapter/activity', None),
            (D2_SERVICE_ROUTER, 'adapter/activity', None),
            (BMS_IDENTITY, 'adapter/packagemanager', None),
        ):
            dst = src / subpkg / Path(rel).name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(override if override is not None else (ROOT / rel).read_text())
        (src / 'ObserverDriver.java').write_text(OBSERVER_DRIVER)
        sources = sorted(str(p) for p in src.rglob('*.java'))
        c = subprocess.run([javac, '--release', '17', '-d', str(cls), *sources],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, f'javac failed:\n{c.stderr}'
        r = subprocess.run([java, '-cp', str(cls), 'ObserverDriver'],
                           capture_output=True, text=True)
        ok = (r.returncode == 0 and 'OBSERVER_DRIVER_PASS' in r.stdout)
        return ok, r.stdout + r.stderr


def strip_patch_added(patch_text: str, start_marker: str, end_marker: str) -> str:
    lines = patch_text.splitlines()
    out = []
    in_block = False
    for ln in lines:
        if not in_block:
            if start_marker in ln:
                in_block = True
            else:
                continue
        if in_block:
            if ln.startswith('-'):
                continue
            body = ln[1:] if (ln.startswith('+') or ln.startswith(' ')) else ln
            out.append(body)
            if end_marker in ln:
                break
    assert out, f'Could not extract block {start_marker!r}..{end_marker!r}'
    return '\n'.join(out)


def run_prefs_suite(javac: str, java: str, ctx_patch_text: str, prefs_patch_text: str) -> tuple[bool, str]:
    # Extract real patched isRedactedGmsPlaceholder() from ContextImpl.java.patch
    placeholder_fn = strip_patch_added(
        ctx_patch_text,
        '+    private boolean isRedactedGmsPlaceholder() {',
        '+                && !new File("/nonexistent").exists();',
    ) + '\n    }'
    check_owner_fn = strip_patch_added(
        ctx_patch_text,
        '+    private void checkD2StorageOwner() {',
        '+            throw new SecurityException("Data directory belongs to another UID");',
    ) + '\n        }\n    }'
    # Extract real patched getSharedPreferences(String, int) + EMPTY_REDACTED_GMS_EDITOR/PREFS
    # from ContextImpl.gms-d2-preferences.java.patch
    prefs_block = strip_patch_added(
        prefs_patch_text,
        '                 mSharedPrefsPaths = new ArrayMap<>();',
        '+                @Override public void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener listener) {}',
    )
    # Close EMPTY_REDACTED_GMS_PREFS anonymous class
    prefs_block += '\n            };'

    harness_java = f'''package android.app;

import java.io.File;
import java.util.*;

public class PrefsHarness {{
    public static class Process {{
        public static int myUid = 20010500;
        public static int myUid() {{ return myUid; }}
    }}
    public static class ApplicationInfo {{
        public int uid;
        public String packageName;
        public String dataDir;
        public String credentialProtectedDataDir;
        public String deviceProtectedDataDir;
    }}
    public static class LoadedApk {{
        public ApplicationInfo ai;
        public ApplicationInfo getApplicationInfo() {{ return ai; }}
    }}
    public static class ArrayMap<K, V> extends HashMap<K, V> {{}}
    public interface SharedPreferences {{
        interface OnSharedPreferenceChangeListener {{ void onSharedPreferenceChanged(SharedPreferences sp, String k); }}
        interface Editor {{
            Editor putString(String k, String v);
            Editor putStringSet(String k, Set<String> v);
            Editor putInt(String k, int v);
            Editor putLong(String k, long v);
            Editor putFloat(String k, float v);
            Editor putBoolean(String k, boolean v);
            Editor remove(String k);
            Editor clear();
            boolean commit();
            void apply();
        }}
        Map<String, ?> getAll();
        String getString(String k, String d);
        Set<String> getStringSet(String k, Set<String> d);
        int getInt(String k, int d);
        long getLong(String k, long d);
        float getFloat(String k, float d);
        boolean getBoolean(String k, boolean d);
        boolean contains(String k);
        Editor edit();
        void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l);
        void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l);
    }}

    public static class ContextImpl {{
        public LoadedApk mPackageInfo;
        public boolean d2 = true;
        public boolean de = false;
        public int pathCalls = 0;
        public int fileGetCalls = 0;
        public ArrayMap<String, File> mSharedPrefsPaths;

        boolean d2StorageEnabled() {{ return d2; }}
        boolean isDeviceProtectedStorage() {{ return de; }}
        void checkMode(int mode) {{
            if ((mode & 1) != 0 || (mode & 2) != 0) throw new SecurityException("MODE_WORLD_* denied");
        }}
        void registerD2NamedPreference(String name) {{}}
        void guardUnresolvedD2Preference(String name) {{}}
        File getSharedPreferencesPath(String name) {{
            pathCalls++;
            if (d2StorageEnabled()) checkD2StorageOwner();
            return new File("/tmp/own_" + name + ".xml");
        }}
        SharedPreferences getSharedPreferences(File file, int mode) {{
            fileGetCalls++;
            if (d2StorageEnabled()) checkD2StorageOwner();
            return null;
        }}
{check_owner_fn}
{placeholder_fn}

        public SharedPreferences getSharedPreferences(String name, int mode) {{
            File file;
            synchronized (ContextImpl.class) {{
                if (mSharedPrefsPaths == null) {{
{prefs_block}
    }}

    static ContextImpl makeCtx(String pkg, int uid, String dir, boolean de) {{
        ContextImpl c = new ContextImpl();
        c.de = de;
        c.mPackageInfo = new LoadedApk();
        c.mPackageInfo.ai = new ApplicationInfo();
        c.mPackageInfo.ai.packageName = pkg;
        c.mPackageInfo.ai.uid = uid;
        c.mPackageInfo.ai.dataDir = dir;
        c.mPackageInfo.ai.credentialProtectedDataDir = dir;
        c.mPackageInfo.ai.deviceProtectedDataDir = dir;
        return c;
    }}

    static void expectSec(String label, Runnable r) {{
        try {{
            r.run();
        }} catch (SecurityException expected) {{
            return;
        }}
        throw new AssertionError("Expected SecurityException for: " + label);
    }}

    public static void main(String[] args) {{
        String red = "/nonexistent/redacted/com.google.android.gms";

        // 1. Positive: redacted foreign GMS CE context returns EMPTY_REDACTED_GMS_PREFS without disk I/O
        ContextImpl gmsRedacted = makeCtx("com.google.android.gms", 20010200, red, false);
        SharedPreferences sp = gmsRedacted.getSharedPreferences("google_ads_flags", 0);
        if (sp == null) throw new AssertionError("null prefs");
        if (gmsRedacted.pathCalls != 0 || gmsRedacted.fileGetCalls != 0)
            throw new AssertionError("unexpected disk/file path call");
        if (!sp.getAll().isEmpty()) throw new AssertionError("non-empty getAll");
        if (!"def".equals(sp.getString("k", "def"))) throw new AssertionError("getString");
        Set<String> defSet = Collections.singleton("x");
        if (sp.getStringSet("s", defSet) != defSet) throw new AssertionError("getStringSet");
        if (sp.getInt("i", 7) != 7) throw new AssertionError("getInt");
        if (sp.getLong("l", 9L) != 9L) throw new AssertionError("getLong");
        if (sp.getFloat("f", 1.5f) != 1.5f) throw new AssertionError("getFloat");
        if (!sp.getBoolean("b", true)) throw new AssertionError("getBoolean");
        if (sp.contains("k")) throw new AssertionError("contains");
        SharedPreferences.Editor ed = sp.edit();
        boolean committed = ed.putString("k", "v").putStringSet("s", defSet)
                .putInt("i", 1).putLong("l", 2L).putFloat("f", 3f)
                .putBoolean("b", false).remove("k").clear().commit();
        if (committed) throw new AssertionError("commit() MUST return false on redacted prefs");
        ed.putBoolean("b", true).apply();
        if (sp.contains("b") || sp.getBoolean("b", false))
            throw new AssertionError("apply() must not store state");
        sp.registerOnSharedPreferenceChangeListener((p, k) -> {{}});
        sp.unregisterOnSharedPreferenceChangeListener((p, k) -> {{}});
        // Subsequent call must still not cache a File path or hit disk
        SharedPreferences sp2 = gmsRedacted.getSharedPreferences("google_ads_flags", 0);
        if (sp2 != sp || gmsRedacted.pathCalls != 0)
            throw new AssertionError("second call changed state or touched path");

        // 2. Negative: device-protected redacted GMS context MUST fail-closed via checkD2StorageOwner()
        ContextImpl gmsRedactedDe = makeCtx("com.google.android.gms", 20010200, red, true);
        expectSec("redacted GMS DE", () -> gmsRedactedDe.getSharedPreferences("google_ads_flags", 0));

        // 3. Negative: real foreign GMS dataDir MUST fail-closed
        ContextImpl gmsRealForeign = makeCtx("com.google.android.gms", 20010200, "/data/data/com.google.android.gms", false);
        expectSec("real foreign GMS", () -> gmsRealForeign.getSharedPreferences("google_ads_flags", 0));

        // 4. Negative: foreign non-GMS app even with redacted path MUST fail-closed
        ContextImpl nonGmsForeign = makeCtx("com.example.victim", 20010201, red, false);
        expectSec("non-GMS foreign", () -> nonGmsForeign.getSharedPreferences("google_ads_flags", 0));

        // 5. Negative: invalid mode (MODE_WORLD_READABLE=1) on redacted GMS context MUST fail-closed
        expectSec("invalid mode on redacted GMS", () -> gmsRedacted.getSharedPreferences("google_ads_flags", 1));

        // 6. Positive: own UID GMS takes normal path (does NOT return EMPTY_REDACTED_GMS_PREFS)
        ContextImpl gmsOwn = makeCtx("com.google.android.gms", Process.myUid, "/data/data/com.google.android.gms", false);
        SharedPreferences ownSp = gmsOwn.getSharedPreferences("google_ads_flags", 0);
        if (ownSp != null || gmsOwn.pathCalls != 1 || gmsOwn.fileGetCalls != 1)
            throw new AssertionError("own UID should take normal path");

        System.out.println("PREFS_HARNESS_PASS");
    }}
}}
'''
    with tempfile.TemporaryDirectory(prefix='r4u_prefs_') as td:
        work = Path(td)
        src = work / 'android/app/PrefsHarness.java'
        src.parent.mkdir(parents=True)
        src.write_text(harness_java)
        cls = work / 'cls'
        cls.mkdir()
        c = subprocess.run([javac, '--release', '17', '-d', str(cls), str(src)],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, f'javac failed:\n{c.stderr}\n---SOURCE---\n{harness_java}'
        r = subprocess.run([java, '-cp', str(cls), 'android.app.PrefsHarness'],
                           capture_output=True, text=True)
        ok = (r.returncode == 0 and 'PREFS_HARNESS_PASS' in r.stdout)
        return ok, r.stdout + r.stderr


def main() -> None:
    javac = shutil.which('javac')
    java = shutil.which('java')
    if not javac or not java:
        hostreq.skip('host_r4u_redacted_prefs_media_observer_test', 'JDK required')

    # 1. Production D2ObserverRuntime tests + 6 behavioral mutants
    obs_src = (ROOT / D2_OBSERVER_RUNTIME).read_text()
    ok, out = run_observer_suite(javac, java, obs_src)
    assert ok, f'Production D2ObserverRuntime suite failed:\n{out}'
    print('PASS r4u-d2-observer-media-production', flush=True)

    for name, needle, repl in OBSERVER_MUTANTS:
        assert obs_src.count(needle) == 1, f'Mutant anchor {name} count={obs_src.count(needle)}'
        mutated = obs_src.replace(needle, repl, 1)
        m_ok, m_out = run_observer_suite(javac, java, mutated)
        assert not m_ok, f'Mutant SURVIVED: {name}\n{m_out}'
        print(f'KILLED {name}', flush=True)

    # 2. Production ContextImpl redacted GMS prefs patch tests + 3 behavioral mutants
    ctx_patch = (ROOT / CONTEXT_PATCH).read_text()
    prefs_patch = (ROOT / CONTEXT_PREFS_PATCH).read_text()

    # Anchor checks: EMPTY_REDACTED_GMS_PREFS must appear BEFORE sD2PreferenceChecks
    # so host_p27_d2_hardening_test.py slicing remains intact.
    idx_empty = prefs_patch.index('private static final SharedPreferences EMPTY_REDACTED_GMS_PREFS')
    idx_checks = prefs_patch.index('private static final ArrayMap<File, Runnable> sD2PreferenceChecks')
    assert idx_empty < idx_checks, 'EMPTY_REDACTED_GMS_PREFS must precede sD2PreferenceChecks'

    ok, out = run_prefs_suite(javac, java, ctx_patch, prefs_patch)
    assert ok, f'Production ContextImpl redacted prefs suite failed:\n{out}'
    print('PASS r4u-contextimpl-redacted-gms-prefs-production', flush=True)

    for name, needle, repl in PREFS_MUTANTS:
        assert prefs_patch.count(needle) == 1, f'Mutant anchor {name} count={prefs_patch.count(needle)}'
        mutated = prefs_patch.replace(needle, repl, 1)
        m_ok, m_out = run_prefs_suite(javac, java, ctx_patch, mutated)
        assert not m_ok, f'Mutant SURVIVED: {name}\n{m_out}'
        print(f'KILLED {name}', flush=True)

    print(
        f'ALL PASS: r4u production tests + {len(OBSERVER_MUTANTS) + len(PREFS_MUTANTS)}/'
        f'{len(OBSERVER_MUTANTS) + len(PREFS_MUTANTS)} mutants KILLED',
        flush=True,
    )


if __name__ == '__main__':
    main()
