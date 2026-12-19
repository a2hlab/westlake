#!/usr/bin/env python3
"""Compile the real URI grants Binder adapter and test its ordinary-app phase."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
AIDL = 'frameworks/base/core/java/android/app/IUriGrantsManager.aidl'

FIXTURES = {
    'android.app.ActivityThread': '''class ActivityThread {
        public static String bound = "own";
        public static String currentPackageName() { return bound; }
    }''',
    'android.content.Intent': '''class Intent {
        public static final int FLAG_GRANT_READ_URI_PERMISSION = 1, FLAG_GRANT_WRITE_URI_PERMISSION = 2;
    }''',
    'android.content.pm.ParceledListSlice': '''class ParceledListSlice<T> {
        private final java.util.List<T> list;
        public ParceledListSlice(java.util.List<T> list) { this.list = list; }
        public static <T> ParceledListSlice<T> emptyList() {
            return new ParceledListSlice<T>(java.util.Collections.<T>emptyList());
        }
        public java.util.List<T> getList() { return list; }
    }''',
    'android.net.Uri': '''class Uri {
        public String toSafeString() { return "content://picker/..."; }
    }''',
    'android.os.IBinder': 'interface IBinder {}',
    'android.os.Binder': '''class Binder {
        public static int uid = 20010000;
        public static int getCallingUid() { return uid; }
    }''',
    'android.os.Process': '''class Process {
        public static final int ROOT_UID = 0, SYSTEM_UID = 1000, INVALID_UID = -1;
        public static int myUid() { return 20010000; }
    }''',
    'android.os.UserHandle': '''class UserHandle {
        public static int getUserId(int uid) { return uid / 100000; }
        public static boolean isIsolated(int uid) {
            int appId = uid % 100000;
            return appId >= 90000 && appId <= 99999;
        }
    }''',
    # The checkFlagsArgument contract from frameworks/libs/modules-utils Preconditions.
    'com.android.internal.util.Preconditions': '''class Preconditions {
        public static int checkFlagsArgument(int requested, int allowed) {
            if ((requested & allowed) != requested) {
                throw new IllegalArgumentException("Requested flags " + requested + ", but only " + allowed + " are allowed");
            }
            return requested;
        }
    }''',
    'adapter.core.AdapterLog': with_routed('''class AdapterLog {
        public static String last;
        public static void deferred(String tag, String msg) { last = "DEFERRED " + msg; }
    }'''),
    'adapter.packagemanager.PackageManagerAdapter': '''class PackageManagerAdapter {
        public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
        public int getPackageUid(String name, long flags, int user) {
            if (user == 200 && (name.equals("own") || name.equals("shared"))) return 20010000;
            if (user == 100 && name.equals("foreign")) return 10010000;
            return -1;
        }
    }''',
}

PROBE = '''import android.app.ActivityThread;
import android.app.IUriGrantsManager;
import android.net.Uri;
import android.os.Binder;
import adapter.core.AdapterLog;
import java.lang.reflect.InvocationTargetException;
import java.util.Set;

class Probe {
    static final UriGrantsManagerAdapter SERVICE = UriGrantsManagerAdapter.getInstance();
    static final Uri URI = new Uri();
    static int passed;

    static void check(boolean result, String name) {
        if (!result) throw new AssertionError(name);
        passed++;
    }

    static void reject(Class<? extends RuntimeException> exception, String message, Runnable call) {
        try {
            call.run();
        } catch (RuntimeException e) {
            check(exception.isInstance(e), "expected " + exception + " but got " + e);
            check(message == null || message.equals(e.getMessage()),
                    "AOSP message: expected <" + message + "> got <" + e.getMessage() + ">");
            return;
        }
        throw new AssertionError("expected " + exception);
    }

    static void persistedReadsAreEmpty(String pkg) {
        for (boolean incoming : new boolean[]{true, false}) {
            for (boolean persisted : new boolean[]{true, false}) {
                var slice = SERVICE.getUriPermissions(pkg, incoming, persisted);
                check(slice != null, "AOSP returns a list, not null: " + pkg);
                check(slice.getList().isEmpty(),
                        "no Android grants: " + pkg + " " + incoming + " " + persisted);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        check(SERVICE == UriGrantsManagerAdapter.getInstance(), "Binder singleton");
        AdapterLog.last = null;
        persistedReadsAreEmpty("own");
        check(AdapterLog.routedLines.equals(java.util.List.of("uri_grants.getUriPermissions[INCOMING_PERSISTED] result=list(0) owner=BOUND_PACKAGE", "uri_grants.getUriPermissions[INCOMING_ALL] result=list(0) owner=BOUND_PACKAGE", "uri_grants.getUriPermissions[OUTGOING_PERSISTED] result=list(0) owner=BOUND_PACKAGE", "uri_grants.getUriPermissions[OUTGOING_ALL] result=list(0) owner=BOUND_PACKAGE")), "one line per query variant: " + AdapterLog.routedLines);
        persistedReadsAreEmpty("shared");
        check(AdapterLog.last == null, "own grant reads are not deferred");
        reject(SecurityException.class, "Package other does not belong to calling UID 20010000",
                () -> SERVICE.getUriPermissions("other", true, true));
        reject(NullPointerException.class, "packageName", () -> SERVICE.getUriPermissions(null, true, true));
        ActivityThread.bound = null;
        AdapterLog.routedReset();
        reject(SecurityException.class, null, () -> SERVICE.getUriPermissions("other", true, true));
        check(AdapterLog.routedLines.isEmpty(), "no gate line for a rejected caller");
        persistedReadsAreEmpty("own");
        check(AdapterLog.routedLines.equals(java.util.List.of("uri_grants.getUriPermissions[INCOMING_PERSISTED] result=list(0) owner=PM_LOOKUP", "uri_grants.getUriPermissions[INCOMING_ALL] result=list(0) owner=PM_LOOKUP", "uri_grants.getUriPermissions[OUTGOING_PERSISTED] result=list(0) owner=PM_LOOKUP", "uri_grants.getUriPermissions[OUTGOING_ALL] result=list(0) owner=PM_LOOKUP")), "PM lookup owner: " + AdapterLog.routedLines);
        reject(SecurityException.class, null, () -> SERVICE.getUriPermissions("other", true, true));
        ActivityThread.bound = "own";
        Binder.uid = 10010000;
        reject(SecurityException.class, "Package own does not belong to calling UID 10010000",
                () -> SERVICE.getUriPermissions("own", true, true));
        persistedReadsAreEmpty("foreign");
        Binder.uid = 20099000;
        reject(SecurityException.class, "Isolated process not allowed to call getUriPermissions",
                () -> SERVICE.getUriPermissions("own", true, true));
        reject(SecurityException.class, "Isolated process not allowed to call takePersistableUriPermission",
                () -> SERVICE.takePersistableUriPermission(URI, 1, null, 200));
        reject(SecurityException.class, "Isolated process not allowed to call releasePersistableUriPermission",
                () -> SERVICE.releasePersistableUriPermission(URI, 1, null, 200));
        // AOSP checks the caller before the mode flags.
        reject(SecurityException.class, "Isolated process not allowed to call takePersistableUriPermission",
                () -> SERVICE.takePersistableUriPermission(URI, 4, null, 200));
        reject(SecurityException.class, "Isolated process not allowed to call releasePersistableUriPermission",
                () -> SERVICE.releasePersistableUriPermission(URI, 4, null, 200));
        Binder.uid = 20010000;

        for (int mode : new int[]{1, 2, 3}) {
            AdapterLog.last = null;
            reject(SecurityException.class,
                    "No persistable permission grants found for UID 20010000 and Uri content://picker/...",
                    () -> SERVICE.takePersistableUriPermission(URI, mode, null, 200));
            reject(SecurityException.class,
                    "No permission grants found for UID 20010000 and Uri content://picker/...",
                    () -> SERVICE.releasePersistableUriPermission(URI, mode, null, 200));
            check(AdapterLog.last == null, "AOSP no-grant answer is not deferred");
        }
        reject(IllegalArgumentException.class, null, () -> SERVICE.takePersistableUriPermission(URI, 4, null, 200));
        reject(IllegalArgumentException.class, null, () -> SERVICE.releasePersistableUriPermission(URI, 0x40, null, 200));
        // The toPackage permission gate also precedes the mode flags.
        reject(SecurityException.class, null, () -> SERVICE.takePersistableUriPermission(URI, 4, "own", 200));
        reject(SecurityException.class, null, () -> SERVICE.releasePersistableUriPermission(URI, 4, "own", 200));
        AdapterLog.last = null;
        reject(SecurityException.class, null, () -> SERVICE.takePersistableUriPermission(URI, 1, "own", 200));
        check(AdapterLog.last != null && AdapterLog.last.startsWith("DEFERRED takePersistableUriPermission"),
                "forced take is WARN-deferred");
        AdapterLog.last = null;
        reject(SecurityException.class, null, () -> SERVICE.releasePersistableUriPermission(URI, 1, "own", 200));
        check(AdapterLog.last != null && AdapterLog.last.startsWith("DEFERRED releasePersistableUriPermission"),
                "forced release is WARN-deferred");

        check(SERVICE.checkGrantUriPermission_ignoreNonSystem(20010000, "own", URI, 1, 200) == -1,
                "non-system caller gets INVALID_UID");
        Binder.uid = 1000;
        AdapterLog.last = null;
        reject(SecurityException.class, null,
                () -> SERVICE.checkGrantUriPermission_ignoreNonSystem(20010000, "own", URI, 1, 200));
        check(AdapterLog.last != null, "system grant check is WARN-deferred");
        Binder.uid = 20010000;

        var modeled = Set.of("getUriPermissions", "takePersistableUriPermission",
                "releasePersistableUriPermission", "checkGrantUriPermission_ignoreNonSystem");
        int denied = 0;
        for (var method : IUriGrantsManager.class.getDeclaredMethods()) {
            if (modeled.contains(method.getName())) continue;
            var types = method.getParameterTypes();
            Object[] values = new Object[types.length];
            for (int i = 0; i < types.length; i++) {
                if (types[i] == int.class) values[i] = 200;
                if (types[i] == boolean.class) values[i] = false;
                if (types[i] == String.class) values[i] = "own";
            }
            AdapterLog.last = null;
            try {
                method.invoke(SERVICE, values);
                throw new AssertionError("unexpected success: " + method.getName());
            } catch (InvocationTargetException e) {
                check(e.getCause() instanceof SecurityException, "denial for " + method.getName());
                check(AdapterLog.last != null && AdapterLog.last.startsWith("DEFERRED " + method.getName()),
                        "WARN diagnostic for " + method.getName());
                denied++;
            }
        }
        check(denied == 3, "all privileged methods exercised");
        System.out.println("passed=" + passed + " failed=0; denied=" + denied);
    }
}'''

MUTANTS = [
    ('collapse the query variants', 'persistedOnly ? ROUTED_URI_INCOMING_PERSISTED : ROUTED_URI_INCOMING_ALL',
     'ROUTED_URI_INCOMING_PERSISTED'),
    ('skip package ownership check', 'if (owner == null) {', 'if (false) {'),
    ('label a PM lookup as bound', 'packageName, 0, UserHandle.getUserId(uid)) == uid ? "PM_LOOKUP" : null;',
     'packageName, 0, UserHandle.getUserId(uid)) == uid ? "BOUND_PACKAGE" : null;'),
    ('trust bound package on foreign Binder call', 'uid == Process.myUid() && packageName.equals',
     'packageName.equals'),
    ('skip isolated caller check', 'if (UserHandle.isIsolated(Binder.getCallingUid())) {', 'if (false) {'),
    ('report a persisted grant', 'ParceledListSlice<?> grants = new ParceledListSlice<>(new ArrayList<>());',
     'ParceledListSlice<?> grants = new ParceledListSlice(java.util.List.of(new Object()));'),
    ('return a null grant list', 'return grants;', 'return null;'),
    ('flags check before isolated check',
     'enforceNotIsolatedCaller("takePersistableUriPermission");\n        int uid = Binder.getCallingUid();\n        checkModeFlags(modeFlags);',
     'checkModeFlags(modeFlags);\n        enforceNotIsolatedCaller("takePersistableUriPermission");\n        int uid = Binder.getCallingUid();'),
    ('release flags check before isolated check',
     'enforceNotIsolatedCaller("releasePersistableUriPermission");\n        int uid = Binder.getCallingUid();\n        checkModeFlags(modeFlags);',
     'checkModeFlags(modeFlags);\n        enforceNotIsolatedCaller("releasePersistableUriPermission");\n        int uid = Binder.getCallingUid();'),
    ('flags check before toPackage gate',
     '// AOSP UriGrantsManagerService.java:410-441.\n        if (toPackage != null) {',
     '// AOSP UriGrantsManagerService.java:410-441.\n        checkModeFlags(modeFlags);\n        if (toPackage != null) {'),
    ('accept persistable take', 'throw new SecurityException("No persistable permission grants found for UID "',
     'if (true) return;\n        throw new SecurityException("No persistable permission grants found for UID "'),
    ('accept persistable release', 'throw new SecurityException("No permission grants found for UID "',
     'if (true) return;\n        throw new SecurityException("No permission grants found for UID "'),
    ('skip mode flag check',
     'Preconditions.checkFlagsArgument(modeFlags,\n'
     '                Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);', ''),
    ('answer non-system grant check', 'return Process.INVALID_UID;', 'return sourceUid;'),
    ('grant from owner', 'throw unsupported("grantUriPermissionFromOwner");', 'return;'),
    ('hide deferred diagnostic',
     'AdapterLog.deferred(TAG, operation + " requires an Android URI grant backend");', ''),
]


def find_jdk(aosp):
    arch = 'darwin-arm64' if sys.platform == 'darwin' else 'linux-x86'
    candidates = [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin']
    if os.environ.get('JAVA_HOME'):
        candidates.insert(0, Path(os.environ['JAVA_HOME']) / 'bin')
    if javac := shutil.which('javac'):
        candidates.append(Path(javac).parent)
    for jdk in candidates:
        try:
            if all(subprocess.run([jdk / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('java', 'javac')):
                return jdk
        except OSError:
            continue
    raise SystemExit('FAIL no working JDK; set JAVA_HOME')


def binder_fixture(aidl):
    source = re.sub(r'/\*.*?\*/|//[^\n]*', '', aidl, flags=re.S)
    methods = re.sub(r'\bin\s+', '', source[source.index('{') + 1:source.rindex('}')])
    imports = re.findall(r'^import ([^;]+);', source, re.M)
    return (''.join(f'import {name};\n' for name in imports)
            + 'public interface IUriGrantsManager {\n'
            + 'abstract class Stub implements IUriGrantsManager {}\n' + methods + '}')


def run(jdk, aidl, adapter):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixtures = {**FIXTURES, 'adapter.urigrants.Probe': PROBE,
                    'android.app.IUriGrantsManager': binder_fixture(aidl)}
        for name, text in fixtures.items():
            path = root / (name.replace('.', '/') + '.java')
            path.parent.mkdir(parents=True, exist_ok=True)
            public = '' if name.endswith(('.Probe', '.IUriGrantsManager')) else 'public '
            path.write_text(f'package {name.rsplit(".", 1)[0]};\n{public}{text}\n')
        (root / 'UriGrantsManagerAdapter.java').write_text(adapter)
        compiled = subprocess.run([jdk / 'javac', '-nowarn', '-d', root, *root.rglob('*.java')],
                                  capture_output=True, text=True)
        if compiled.returncode:
            return compiled
        return subprocess.run([jdk / 'java', '-cp', root, 'adapter.urigrants.Probe'],
                              capture_output=True, text=True)


def main():
    aosp = Path(os.environ.get('AOSP_ROOT', '~/aosp'))
    if not (aosp / AIDL).is_file():
        raise SystemExit(f'FAIL set AOSP_ROOT to an AOSP tree containing {AIDL}')
    jdk = find_jdk(aosp)
    route = (BRIDGE / 'core/java/OHServiceManager.java').read_text()
    if not re.search(r'case "uri_grants":\s+return getAdapterBinder\('
                     r'"adapter\.urigrants\.UriGrantsManagerAdapter"\);', route):
        raise SystemExit('FAIL missing uri_grants Binder route')
    aidl = (aosp / AIDL).read_text()
    adapter = (BRIDGE / 'uri-grants/java/UriGrantsManagerAdapter.java').read_text()
    result = run(jdk, aidl, adapter)
    if result.returncode:
        print(result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTANTS:
            if adapter.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, aidl, adapter.replace(old, new))
            # Any failure counts: an assertion, an unexpected exception, or a mutant that no longer compiles.
            failed = result.returncode != 0
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTANTS)} killed')
        if killed != len(MUTANTS):
            return 1
    print('host_uri_grants_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
