#!/usr/bin/env python3
"""Compile the production RestrictionsManager adapter against the pinned AOSP 17 AIDL."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
ADAPTER = BRIDGE / 'restrictions/java/RestrictionsManagerAdapter.java'
AIDL = 'frameworks/base/core/java/android/content/IRestrictionsManager.aidl'

TYPES = {
    'android.app.ActivityThread': 'class ActivityThread { public static String packageName; '
                                 'public static String currentPackageName() { return packageName; } }',
    'android.content.Intent': 'class Intent {}',
    'android.os.Bundle': 'class Bundle extends java.util.HashMap<String, String> {}',
    'android.os.PersistableBundle': 'class PersistableBundle {}',
    'android.os.UserHandle': 'class UserHandle { public static int myUserId() { return 200; } }',
    'adapter.core.AdapterLog': with_routed('class AdapterLog { public static void partial(String tag, String text) {} }'),
}

HARNESS = r'''
import adapter.restrictions.RestrictionsManagerAdapter;
import android.app.ActivityThread;
import android.content.IRestrictionsManager;
import android.os.PersistableBundle;

public class Main {
    private static int passed;

    private static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    private static void rejects(Class<? extends RuntimeException> expected, String message, Runnable call) {
        RuntimeException failure = null;
        try {
            call.run();
        } catch (RuntimeException e) {
            failure = e;
        }
        check(failure != null && failure.getClass() == expected && failure.getMessage().contains(message),
                "expected " + expected.getSimpleName() + ": " + message + ", got " + failure);
    }

    public static void main(String[] args) {
        String self = "com.example.app";
        String other = "com.example.other";
        ActivityThread.packageName = self;
        IRestrictionsManager service = RestrictionsManagerAdapter.getInstance();
        check(service == RestrictionsManagerAdapter.getInstance(), "same Binder instance");
        var restrictions = service.getApplicationRestrictions(self);
        check(restrictions != null && restrictions.isEmpty(), "empty own restrictions");
        restrictions.put("local", "edit");
        check(service.getApplicationRestrictions(self).isEmpty(), "fresh own restrictions");
        var admins = service.getApplicationRestrictionsPerAdminForUser(200, self);
        check(admins != null && admins.isEmpty(), "empty own per-admin list");
        admins.add(restrictions);
        check(service.getApplicationRestrictionsPerAdminForUser(200, self).isEmpty(), "fresh admin list");
        check(adapter.core.AdapterLog.routedLines.equals(java.util.List.of(
                "restrictions.getApplicationRestrictions[DEFAULT] result=bundle(0) owner=BOUND_PACKAGE",
                "restrictions.getApplicationRestrictionsPerAdminForUser[DEFAULT] result=list(0) owner=BOUND_PACKAGE")),
                "gate lines: " + adapter.core.AdapterLog.routedLines);
        adapter.core.AdapterLog.routedReset();

        String readDenied = "get application restrictions for other user/app ";
        rejects(SecurityException.class, readDenied + other,
                () -> service.getApplicationRestrictions(other));
        rejects(SecurityException.class, readDenied + other,
                () -> service.getApplicationRestrictionsPerAdminForUser(200, other));
        rejects(SecurityException.class, readDenied + self,
                () -> service.getApplicationRestrictionsPerAdminForUser(100, self));
        rejects(SecurityException.class, readDenied + "null",
                () -> service.getApplicationRestrictions(null));
        ActivityThread.packageName = null;
        rejects(SecurityException.class, readDenied + self,
                () -> service.getApplicationRestrictions(self));
        ActivityThread.packageName = self;
        check(adapter.core.AdapterLog.routedLines.isEmpty(),
                "rejected callers write no line: " + adapter.core.AdapterLog.routedLines);
        service.getApplicationRestrictions(self);
        check(adapter.core.AdapterLog.routedLines.equals(java.util.List.of(
                "restrictions.getApplicationRestrictions[DEFAULT] result=bundle(0) owner=BOUND_PACKAGE")),
                "a rejected caller does not consume the first sample: " + adapter.core.AdapterLog.routedLines);

        check(!service.hasRestrictionsProvider(), "no restrictions provider");
        String noProvider = "Cannot request permission without a restrictions provider registered";
        rejects(IllegalStateException.class, noProvider,
                () -> service.requestPermission(self, "type", "id", new PersistableBundle()));
        rejects(IllegalStateException.class, noProvider,
                () -> service.requestPermission(other, "type", "id", new PersistableBundle()));
        rejects(SecurityException.class, "No restrictions provider registered for user",
                () -> service.notifyPermissionResponse(self, new PersistableBundle()));
        rejects(IllegalStateException.class, noProvider, service::createLocalApprovalIntent);
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTATIONS = [
    ('null own restrictions', 'return restrictions;', 'return null;'),
    ('null per-admin list', 'return perAdmin;', 'return null;'),
    ('log before the owner check', 'enforceOwnApp(UserHandle.myUserId(), packageName);\n        Bundle restrictions = new Bundle();\n        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_RESTRICTIONS);',
     'AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_RESTRICTIONS);\n        enforceOwnApp(UserHandle.myUserId(), packageName);\n        Bundle restrictions = new Bundle();'),
    ('one case for both reads', 'AdapterLog.routedFirst(ROUTED_RESTRICTIONS_PER_ADMIN)', 'AdapterLog.routedFirst(ROUTED_RESTRICTIONS)'),
    ('log a constant size', '"list", perAdmin.size()', '"list", 1'),
    ('ignore requested user', 'UserHandle.myUserId() != userId', 'false'),
    ('ignore bound package', '!packageName.equals(ActivityThread.currentPackageName())', 'false'),
    ('false provider availability', 'return false;', 'return true;'),
    ('accept request without provider', '        throw new IllegalStateException(NO_PROVIDER);\n    }\n\n'
     '    @Override\n    public void notifyPermissionResponse',
     '    }\n\n    @Override\n    public void notifyPermissionResponse'),
    ('accept response without provider', 'throw new SecurityException("No restrictions provider registered for user");',
     'return;'),
    ('return null approval intent', 'public Intent createLocalApprovalIntent() {\n'
     '        throw new IllegalStateException(NO_PROVIDER);', 'public Intent createLocalApprovalIntent() {\n'
     '        return null;'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + declaration)


def run(jdk, binder, adapter):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in TYPES.items():
            write(root, name, 'public ' + declaration)
        write(root, 'android.content.IRestrictionsManager', binder)
        write(root, 'Main', HARNESS)
        path = root / 'RestrictionsManagerAdapter.java'
        path.write_text(adapter)
        subprocess.run([jdk / 'javac', '-d', root, *root.rglob('*.java')], check=True)
        return subprocess.run([jdk / 'java', '-cp', root, 'Main'], capture_output=True, text=True)


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def main():
    candidates = (Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp')),
                  Path('~/aosp'))
    aosp = next((p for p in candidates if (p / AIDL).is_file()), None)
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    aidl = re.sub(r'/\*.*?\*/|//[^\n]*', '', (aosp / AIDL).read_text(), flags=re.S)
    methods = re.sub(r'\bin\s+', '', aidl[aidl.index('{') + 1:aidl.rindex('}')])
    binder = ('import java.util.List;\n' + '\n'.join(re.findall(r'^import [^;]+;', aidl, re.M))
              + '\npublic interface IRestrictionsManager {\n'
              + '    abstract class Stub implements IRestrictionsManager {}\n' + methods + '}\n')
    route = (BRIDGE / 'core/java/OHServiceManager.java').read_text()
    if not re.search(r'case "restrictions":\s+return getAdapterBinder\('
                     r'"adapter\.restrictions\.RestrictionsManagerAdapter"\);', route):
        print('FAIL restrictions Binder route missing')
        return 1
    adapter = ADAPTER.read_text()
    result = run(jdk, binder, adapter)
    if result.returncode:
        print(result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTATIONS:
            if adapter.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, binder, adapter.replace(old, new))
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_restrictions_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
