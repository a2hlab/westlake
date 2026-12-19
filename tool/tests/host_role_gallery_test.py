#!/usr/bin/env python3
"""Compile the real role Binder adapter and test its ordinary-app read phase."""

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
AIDL = 'packages/modules/Permission/framework-s/java/android/app/role/IRoleManager.aidl'

FIXTURES = {
    'android.Manifest': '''class Manifest {
        public static class permission {
            public static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
        }
    }''',
    'android.content.pm.PackageManager': 'class PackageManager { public static final int PERMISSION_GRANTED = 0; }',
    'android.app.ActivityThread': '''class ActivityThread {
        public static String bound = "own";
        public static String currentPackageName() { return bound; }
    }''',
    'android.app.role.IOnRoleHoldersChangedListener': 'interface IOnRoleHoldersChangedListener {}',
    'android.os.Binder': '''class Binder {
        public static int uid = 20010000;
        public static int getCallingUid() { return uid; }
    }''',
    'android.os.Process': '''class Process {
        public static final int ROOT_UID = 0, SYSTEM_UID = 1000;
        public static int myUid() { return 20010000; }
    }''',
    'android.os.RemoteCallback': 'class RemoteCallback {}',
    'android.os.UserHandle': '''class UserHandle {
        public static int getUserId(int uid) { return uid / 100000; }
        public static int getCallingUserId() { return getUserId(Binder.getCallingUid()); }
        public static int myUserId() { return getUserId(Process.myUid()); }
    }''',
    'adapter.appops.AppOpsManagerAdapter': '''class AppOpsManagerAdapter {
        public static int result = -2;
        public static int verifyOhPermission(int uid, String pkg, String permission) { return result; }
    }''',
    'adapter.packagemanager.PermissionMapper': '''class PermissionMapper {
        public static String mapping = "ohos.permission.MAPPED";
        public static boolean isPseudo(String permission) { return permission.startsWith("pseudo."); }
        public static String[] mapToOHAll(String permission) {
            if (!permission.equals(android.Manifest.permission.INTERACT_ACROSS_USERS_FULL)) {
                throw new AssertionError("wrong cross-user permission");
            }
            return mapping == null ? new String[0] : new String[] { mapping };
        }
    }''',
    'adapter.core.AdapterLog': with_routed('''class AdapterLog {
        public static String last;
        public static void partial(String tag, String msg) { last = "PARTIAL " + msg; }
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
import android.app.role.IRoleManager;
import android.os.Binder;
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.PermissionMapper;
import java.lang.reflect.InvocationTargetException;
import java.util.Set;

class Probe {
    static final RoleManagerAdapter SERVICE = RoleManagerAdapter.getInstance();
    static final String GALLERY = "android.app.role.SYSTEM_GALLERY";
    static int passed;

    static void check(boolean result, String name) {
        if (!result) throw new AssertionError(name);
        passed++;
    }

    static void reject(Class<? extends RuntimeException> exception, Runnable call) {
        try {
            call.run();
        } catch (RuntimeException e) {
            check(exception.isInstance(e), "expected " + exception + " but got " + e);
            return;
        }
        throw new AssertionError("expected " + exception);
    }

    static void crossUserDenied(String operation, Runnable call) {
        AdapterLog.last = null;
        reject(SecurityException.class, call);
        check(AdapterLog.last != null && AdapterLog.last.startsWith("DEFERRED " + operation),
                "cross-user WARN for " + operation);
    }

    public static void main(String[] args) throws Exception {
        check(SERVICE == RoleManagerAdapter.getInstance(), "Binder singleton");
        check(SERVICE.isRoleAvailableAsUser(GALLERY, 200), "gallery role is available");
        check(!SERVICE.isRoleHeldAsUser(GALLERY, "own", 200), "ordinary app has no gallery role");
        check(AdapterLog.last == null, "gallery read needs no partial fallback");
        check(AdapterLog.routedLines.equals(java.util.List.of("role.isRoleAvailableAsUser[SYSTEM_GALLERY] result=true branch=PRODUCT_USER", "role.isRoleHeldAsUser[SYSTEM_GALLERY] result=false branch=PRODUCT_USER owner=BOUND_PACKAGE")),
                "gallery gate lines: " + AdapterLog.routedLines);
        // An unrelated role first does not consume the SYSTEM_GALLERY sample.
        AdapterLog.routedReset();
        check(!SERVICE.isRoleHeldAsUser("other-role", "own", 200), "unrelated role first");
        check(!SERVICE.isRoleHeldAsUser(GALLERY, "own", 200), "then the gallery role");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "role.isRoleHeldAsUser[OTHER] result=false branch=PRODUCT_USER owner=BOUND_PACKAGE", "role.isRoleHeldAsUser[SYSTEM_GALLERY] result=false branch=PRODUCT_USER owner=BOUND_PACKAGE")),
                "case-specific samples: " + AdapterLog.routedLines);
        check(!SERVICE.isRoleHeldAsUser(GALLERY, "shared", 200), "verified shared UID package");
        AdapterLog.routedReset();
        reject(SecurityException.class, () -> SERVICE.isRoleHeldAsUser(GALLERY, "other", 200));
        reject(SecurityException.class, () -> SERVICE.isRoleHeldAsUser(GALLERY, "other", -1));
        reject(NullPointerException.class, () -> SERVICE.isRoleHeldAsUser(GALLERY, null, 200));
        reject(IllegalArgumentException.class, () -> SERVICE.isRoleHeldAsUser("", "own", 200));
        reject(IllegalArgumentException.class, () -> SERVICE.isRoleAvailableAsUser(null, 200));
        reject(IllegalArgumentException.class, () -> SERVICE.isRoleAvailableAsUser(GALLERY, -1));
        crossUserDenied("isRoleAvailableAsUser", () -> SERVICE.isRoleAvailableAsUser(GALLERY, 100));
        crossUserDenied("isRoleHeldAsUser", () -> SERVICE.isRoleHeldAsUser(GALLERY, "own", 100));
        check(AdapterLog.routedLines.isEmpty(), "rejected callers write no line: " + AdapterLog.routedLines);
        check(!SERVICE.isRoleHeldAsUser("other-role", "own", 200) && SERVICE.isRoleAvailableAsUser(GALLERY, 200),
                "accepted reads after the rejections");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "role.isRoleHeldAsUser[OTHER] result=false branch=PRODUCT_USER owner=BOUND_PACKAGE",
                "role.isRoleAvailableAsUser[SYSTEM_GALLERY] result=true branch=PRODUCT_USER")),
                "a rejected caller does not consume the first sample: " + AdapterLog.routedLines);
        ActivityThread.bound = null;
        AdapterLog.routedReset();
        check(!SERVICE.isRoleHeldAsUser(GALLERY, "own", 200), "early lookup uses package UID");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "role.isRoleHeldAsUser[SYSTEM_GALLERY] result=false branch=PRODUCT_USER owner=PM_LOOKUP")),
                "owner is the branch that passed: " + AdapterLog.routedLines);
        reject(SecurityException.class, () -> SERVICE.isRoleHeldAsUser(GALLERY, "other", 200));
        ActivityThread.bound = "own";
        Binder.uid = 10010000;
        reject(SecurityException.class, () -> SERVICE.isRoleHeldAsUser(GALLERY, "own", 100));
        check(!SERVICE.isRoleHeldAsUser(GALLERY, "foreign", 100), "foreign Binder identity is checked");
        Binder.uid = 20010000;
        check(!SERVICE.isRoleAvailableAsUser("other-role", 200), "unmodeled role availability");
        check(AdapterLog.last.startsWith("PARTIAL "), "unmodeled availability diagnostic");
        AdapterLog.last = null;
        check(!SERVICE.isRoleHeldAsUser("other-role", "own", 200), "unmodeled role holder");
        check(AdapterLog.last.startsWith("PARTIAL "), "unmodeled holder diagnostic");
        check(SERVICE.getBrowserRoleHolder(200) == null, "no bridged default browser");
        check(SERVICE.getSmsRoleHolder(200) == null, "no bridged default SMS app");
        crossUserDenied("getBrowserRoleHolder", () -> SERVICE.getBrowserRoleHolder(100));
        crossUserDenied("getSmsRoleHolder", () -> SERVICE.getSmsRoleHolder(100));
        AppOpsManagerAdapter.result = 0;
        AdapterLog.last = null;
        AdapterLog.routedReset();
        try {
            check(!SERVICE.isRoleAvailableAsUser(GALLERY, 100), "gallery role unavailable on absent user");
            check(!SERVICE.isRoleHeldAsUser(GALLERY, "own", 100), "authorized cross-user holder read");
            check(SERVICE.getBrowserRoleHolder(100) == null, "authorized cross-user browser read");
            check(SERVICE.getSmsRoleHolder(100) == null, "authorized cross-user SMS read");
        } catch (SecurityException e) {
            throw new AssertionError("verified cross-user permission denied", e);
        }
        check(AdapterLog.last == null, "authorized cross-user reads need no WARN");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "role.isRoleAvailableAsUser[SYSTEM_GALLERY] result=false branch=ABSENT_USER",
                "role.isRoleHeldAsUser[SYSTEM_GALLERY] result=false branch=ABSENT_USER owner=BOUND_PACKAGE")),
                "absent-user lines: " + AdapterLog.routedLines);
        PermissionMapper.mapping = "pseudo.cross-user";
        crossUserDenied("getSmsRoleHolder", () -> SERVICE.getSmsRoleHolder(100));
        PermissionMapper.mapping = null;
        crossUserDenied("getSmsRoleHolder", () -> SERVICE.getSmsRoleHolder(100));
        PermissionMapper.mapping = "ohos.permission.MAPPED";
        Binder.uid = 10010000;
        crossUserDenied("getSmsRoleHolder", () -> SERVICE.getSmsRoleHolder(200));
        Binder.uid = 1000;
        check(SERVICE.isRoleAvailableAsUser(GALLERY, 200), "system caller can query the product user");
        Binder.uid = 20010000;
        AppOpsManagerAdapter.result = -2;

        var reads = Set.of("isRoleAvailableAsUser", "isRoleHeldAsUser",
                "getBrowserRoleHolder", "getSmsRoleHolder");
        int denied = 0;
        for (var method : IRoleManager.class.getDeclaredMethods()) {
            if (reads.contains(method.getName())) continue;
            var types = method.getParameterTypes();
            Object[] values = new Object[types.length];
            for (int i = 0; i < types.length; i++) {
                if (types[i] == int.class) values[i] = 200;
                if (types[i] == boolean.class) values[i] = false;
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
        check(denied == 26, "all out-of-scope methods exercised");
        System.out.println("passed=" + passed + " failed=0; denied=" + denied);
    }
}'''

MUTANTS = [
    ('claim gallery role held', 'roleName, false, "PRODUCT_USER", owner);\n        return false;',
     'roleName, false, "PRODUCT_USER", owner);\n        return true;'),
    ('hide gallery availability', '"PRODUCT_USER", null);\n            return true;', '"PRODUCT_USER", null);\n            return false;'),
    ('trust unverified package', 'String owner = enforceCallingPackage(packageName);', 'String owner = "BOUND_PACKAGE";'),
    ('collapse the gallery case', 'SYSTEM_GALLERY.equals(roleName) ? gallery : other', 'other'),
    ('label a PM lookup as bound', 'return "PM_LOOKUP";', 'return "BOUND_PACKAGE";'),
    ('trust bound package on foreign Binder call', 'uid == Process.myUid() && packageName.equals', 'packageName.equals'),
    ('accept cross-user without a grant', '&& !hasFullCrossUserPermission()', '&& false'),
    ('deny even with a verified grant', '&& !hasFullCrossUserPermission()', ''),
    ('hide cross-user diagnostic', 'AdapterLog.deferred(TAG, message);', ''),
    ('grant role mutation', 'throw unsupported("addRoleHolderAsUser");', 'return;'),
    ('log a held answer before checkRoleName', '        checkRoleName(roleName);\n        if (!SYSTEM_GALLERY.equals(roleName)) {',
     '        routedRole(ROUTED_HELD_GALLERY, ROUTED_HELD_OTHER, roleName, false, "PRODUCT_USER", owner);\n        checkRoleName(roleName);\n        if (!SYSTEM_GALLERY.equals(roleName)) {'),
    ('log availability before checkRoleName', '        checkRoleName(roleName);\n        if (SYSTEM_GALLERY.equals(roleName)) {',
     '        routedRole(ROUTED_AVAILABLE_GALLERY, ROUTED_AVAILABLE_OTHER, roleName, true, "PRODUCT_USER", null);\n        checkRoleName(roleName);\n        if (SYSTEM_GALLERY.equals(roleName)) {'),
    ('held absent user labelled PRODUCT_USER', '"ABSENT_USER", owner);', '"PRODUCT_USER", owner);'),
    ('available absent user labelled PRODUCT_USER', '"ABSENT_USER", null);', '"PRODUCT_USER", null);'),
    ('hide out-of-scope diagnostic', 'AdapterLog.deferred(TAG, operation + " requires an Android role backend");', ''),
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
    imports = [name for name in re.findall(r'^import ([^;]+);', source, re.M)
               if re.search(r'\b' + re.escape(name.rsplit('.', 1)[1]) + r'\b', methods)]
    imports += ['java.util.List']
    return (''.join(f'import {name};\n' for name in imports)
            + 'public interface IRoleManager {\n'
            + 'abstract class Stub implements IRoleManager {}\n' + methods + '}')


def run(jdk, aidl, adapter):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixtures = {**FIXTURES, 'adapter.role.Probe': PROBE,
                    'android.app.role.IRoleManager': binder_fixture(aidl)}
        for name, text in fixtures.items():
            path = root / (name.replace('.', '/') + '.java')
            path.parent.mkdir(parents=True, exist_ok=True)
            public = '' if name.endswith(('.Probe', '.IRoleManager')) else 'public '
            path.write_text(f'package {name.rsplit(".", 1)[0]};\n{public}{text}\n')
        (root / 'RoleManagerAdapter.java').write_text(adapter)
        subprocess.run([jdk / 'javac', '-d', root, *root.rglob('*.java')], check=True)
        return subprocess.run([jdk / 'java', '-cp', root, 'adapter.role.Probe'],
                              capture_output=True, text=True)


def main():
    aosp = Path(os.environ.get('AOSP_ROOT', '~/aosp'))
    if not (aosp / AIDL).is_file():
        raise SystemExit(f'FAIL set AOSP_ROOT to an AOSP tree containing {AIDL}')
    jdk = find_jdk(aosp)
    route = (BRIDGE / 'core/java/OHServiceManager.java').read_text()
    if not re.search(r'case "role":\s+return getAdapterBinder\('
                     r'"adapter\.role\.RoleManagerAdapter"\);', route):
        raise SystemExit('FAIL missing role Binder route')
    aidl = (aosp / AIDL).read_text()
    adapter = (BRIDGE / 'role/java/RoleManagerAdapter.java').read_text()
    result = run(jdk, aidl, adapter)
    if result.returncode:
        print(result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTANTS:
            if adapter.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, aidl, adapter.replace(old, new))
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTANTS)} killed')
        if killed != len(MUTANTS):
            return 1
    print('host_role_gallery_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
