#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of R-ADP-097: IPackageManager.checkUidPermission answers what the permission manager answers.

AOSP 17 IPackageManagerBase.checkUidPermission -> ComputerEngine.checkUidPermission =
mPermissionManager.checkUidPermission(uid, permName, Context.DEVICE_ID_DEFAULT), and
PermissionManagerService.checkUidPermission answers DENIED for a null name.  Compiled from the sources as they are:
the PackageManagerAdapter and PermissionManagerAdapter checkUidPermission bodies, ActivityManagerAdapter.checkPermission
(the OH accesstoken check they end in), and the whole real PermissionMapper.  Only the OH verifier, the normal-permission
policy and the package lookup are recording fixtures.

The legacy method answered GRANTED for everything.  The delegation itself (uid, permission and default device passed
unchanged; null DENIED) is AOSP's.  The answers then come from this product's existing permission policy, which the
fixtures exercise; they are not a claim of AOSP equivalence:
- a mapped permission follows its OH grant (CAMERA -> ohos.permission.CAMERA), so an ungranted one is now DENIED;
- an unmapped non-normal permission (e.g. DUMP, or an app-defined name) is the synthesized ohos.permission.android.<NAME>;
  when OH denies that name the answer is DENIED -- a mapping limitation of this product, not AOSP's grant state;
- a requested normal permission is granted, as at install;
- null is DENIED without reaching the OH check.
The recording verifier answers only 0 / -1, so ActivityManagerAdapter's inherited grant-on-error paths (empty mapping,
unknown verifier result, exception) are not exercised here; this change does not alter them.
Run: python3 tool/tests/host_pm_checkuidpermission_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PMA = ROOT / 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'
PERM = ROOT / 'src/framework/app-bridge/package-manager/java/PermissionManagerAdapter.java'
AMA = ROOT / 'src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'
MAPPER = ROOT / 'src/framework/app-bridge/package-manager/java/PermissionMapper.java'
PINS = [
    ('frameworks/base/services/core/java/com/android/server/pm/ComputerEngine.java',
     '    public final int checkUidPermission(String permName, int uid) {\n'
     '        return mPermissionManager.checkUidPermission(uid, permName, Context.DEVICE_ID_DEFAULT);'),
    ('frameworks/base/services/core/java/com/android/server/pm/permission/PermissionManagerService.java',
     '    public int checkUidPermission(int uid, String permissionName, int deviceId) {\n'
     '        // Not using Objects.requireNonNull() here for compatibility reasons.\n'
     '        if (permissionName == null) {\n'
     '            return PackageManager.PERMISSION_DENIED;'),
]

SOURCES = {
    'android/content/Context.java': 'package android.content; public class Context { public static final int DEVICE_ID_DEFAULT = 0; }',
    'android/content/pm/PackageManager.java': '''package android.content.pm; public class PackageManager {
        public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1; }''',
    'android/os/RemoteException.java': '''package android.os; public class RemoteException extends Exception {
        public RuntimeException rethrowFromSystemServer() { return new RuntimeException("DeadSystemException"); } }''',
    'android/os/Process.java': 'package android.os; public class Process { public static int myUid() { return 20010000; } public static int myPid(){return 31;} }',
    'android/os/Binder.java':'package android.os; public class Binder { public static int getCallingUid(){return 20010000;} public static int getCallingPid(){return 31;} }',
    'android/app/AppOpsManager.java':'package android.app; public class AppOpsManager { public static final int OP_NONE=-1; public static int permissionToOpCode(String p){return -1;} }',
    'adapter/core/GmsM403Flags.java':'package adapter.core; public class GmsM403Flags { public static boolean content(){return false;} }',
    'adapter/activity/D2OperationPermission.java':'''package adapter.activity;
public class D2OperationPermission {
    public enum Decision { GRANTED, DENIED, UNKNOWN }
    public static boolean isFrameworkThreadPoisoned() { return false; }
    public static boolean inTransaction() { return false; }
    public static Decision checkInTransaction(int uid, int pid, String perm) {
        throw new AssertionError("OFF must not enter authenticated scope");
    }
    public static Decision check(int uid, int pid, String perm, String target) {
        throw new AssertionError("OFF must not enter authenticated scope");
    }
}''',
    'adapter/core/GmsM403Runtime.java':'package adapter.core; public class GmsM403Runtime { public static adapter.packagemanager.BmsInstallationIdentity principal(){throw new AssertionError("OFF must not enter local M403 authority");} }',
    'adapter/packagemanager/BmsInstallationIdentity.java':'package adapter.packagemanager; public class BmsInstallationIdentity { public int uid;public String packageName; }',
    'android/app/ActivityThread.java': '''package android.app; public class ActivityThread {
        public static class PM { public String[] getPackagesForUid(int uid) { return new String[] { "com.example" }; } }
        public static String currentPackageName(){return "com.example";} public static PM getPackageManager() { return new PM(); } }''',
    'adapter/core/AccountServiceCall.java': 'package adapter.core; public class AccountServiceCall { public static boolean consume(String p) { return false; } }',
    'adapter/appops/AppOpsManagerAdapter.java': '''package adapter.appops; public class AppOpsManagerAdapter {
        public static java.util.Set<String> granted = new java.util.HashSet<>(); public static java.util.List<String> asked = new java.util.ArrayList<>();
        public static int lastUid = -1; public static int verifyOhPermission(int uid, String pkg, String oh) { lastUid = uid; asked.add(oh); return granted.contains(oh) ? 0 : -1; } }''',
    'adapter/packagemanager/PackageManagerAdapter.java': '''package adapter.packagemanager; public class PackageManagerAdapter {
        public static java.util.Set<String> normal = new java.util.HashSet<>();
        public static boolean grantsNormalPermission(String p, int uid) { return normal.contains(p); } }''',
}

AMA_CLASS = r'''package adapter.activity;

import android.os.RemoteException;

public class ActivityManagerAdapter {
    public static int calls;
    private static boolean sAccountServiceCallNoted, sNormalPermissionFailureNoted;
    private static void logPartial(String m, String t) {}
    private static void logBridged(String m, String t) {}
    public static ActivityManagerAdapter getInstance() { return new ActivityManagerAdapter(); }
    %s
}
'''

HARNESS = r'''
package adapter.packagemanager;

import adapter.activity.ActivityManagerAdapter;
import adapter.appops.AppOpsManagerAdapter;

public class Main {
    static class PermissionManagerAdapter {
        static final PermissionManagerAdapter INSTANCE = new PermissionManagerAdapter();
        static PermissionManagerAdapter getInstance() { return INSTANCE; }
        static int deviceId = -99;
        %s
    }

    static class LegacyPackageManager {
        %s
    }

    static int passed;

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    static int ask(String permission) {
        AppOpsManagerAdapter.asked.clear();
        ActivityManagerAdapter.calls = 0;
        return new LegacyPackageManager().checkUidPermission(permission, 20010000);
    }

    public static void main(String[] args) {
        // Unmapped non-normal: the synthesized OH name, which OH does not define, so DENIED (was GRANTED).
        check(ask("android.permission.DUMP") == -1, "unmapped signature permission DENIED");
        check(AppOpsManagerAdapter.asked.equals(java.util.List.of("ohos.permission.android.DUMP")),
                "asked OH for the synthesized name: " + AppOpsManagerAdapter.asked);
        check(AppOpsManagerAdapter.lastUid == 20010000, "the queried uid reaches the OH check: " + AppOpsManagerAdapter.lastUid);
        check(PermissionManagerAdapter.deviceId == android.content.Context.DEVICE_ID_DEFAULT, "default device");
        check(ask("com.example.permission.CUSTOM") == -1, "unmapped custom permission DENIED");
        check(AppOpsManagerAdapter.asked.equals(java.util.List.of("ohos.permission.android.com.example.permission.CUSTOM")),
                "custom permission synthesized: " + AppOpsManagerAdapter.asked);
        // Mapped: follows the OH grant.
        check(ask("android.permission.CAMERA") == -1, "mapped permission not granted by OH");
        check(AppOpsManagerAdapter.asked.equals(java.util.List.of("ohos.permission.CAMERA")), "mapped name: " + AppOpsManagerAdapter.asked);
        AppOpsManagerAdapter.granted.add("ohos.permission.CAMERA");
        check(ask("android.permission.CAMERA") == 0, "mapped permission granted by OH");
        // A requested normal permission is granted as at install.
        PackageManagerAdapter.normal.add("android.permission.INTERNET");
        check(ask("android.permission.INTERNET") == 0, "requested normal permission granted");
        // null: DENIED in the permission manager, before the OH check.
        check(ask(null) == -1, "null DENIED");
        check(ActivityManagerAdapter.calls == 0 && AppOpsManagerAdapter.asked.isEmpty(), "null never reaches the OH check");
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTATIONS = [
    ('constant GRANTED', PMA, 'return PermissionManagerAdapter.getInstance().checkUidPermission(uid, permName,',
     'if (true) return 0; return PermissionManagerAdapter.getInstance().checkUidPermission(uid, permName,'),
    ('another uid checked', PMA, 'checkUidPermission(uid, permName,', 'checkUidPermission(1000, permName,'),
    ('another device', PMA, 'android.content.Context.DEVICE_ID_DEFAULT);', '1);'),
    ('permission manager ignores the uid', PERM, '.checkPermission(permissionName, -1, uid);', '.checkPermission(permissionName, -1, 0);'),
    ('null reaches the OH check', PERM, '        if (permissionName == null) {\n            return android.content.pm.PackageManager.PERMISSION_DENIED;\n        }\n', ''),
    ('unmapped treated as no counterpart', MAPPER, '        return OH_ANDROID_PREFIX + androidPermission;\n    }',
     '        return null;\n    }'),
]


def body(text, signature):
    found = re.findall(r'^    public ' + signature + r'[^{]*\{\n.*?^    \}', text, re.M | re.S)
    if len(found) != 1:
        raise ValueError(f'{signature}: {len(found)} matches')
    return found[0].replace('@Override', '')


def run(jdk, texts):
    pm_method = body(texts[PMA], r'int checkUidPermission\(String permName, int uid\)')
    perm_method = body(texts[PERM], r'int checkUidPermission\(int uid, String permissionName, int deviceId\)')
    perm_method = perm_method.replace('            throws android.os.RemoteException {',
                                      '            throws android.os.RemoteException {\n'
                                      '        PermissionManagerAdapter.deviceId = deviceId;', 1)
    ama_method = body(texts[AMA], r'int checkPermission\(String permission, int pid,')
    helpers=re.findall(r'^    private static int m403LocalPermission[^\{]*\{\n.*?^    \}',texts[AMA],re.M|re.S)
    if len(helpers)>1:raise ValueError('duplicate local permission helper')
    ama_method+='\n'+''.join(helpers)
    ama_method = ama_method.replace('throws RemoteException {', 'throws RemoteException {\n        calls++;', 1)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = dict(SOURCES)
        files['adapter/activity/ActivityManagerAdapter.java'] = AMA_CLASS % ama_method
        files['adapter/packagemanager/PermissionMapper.java'] = texts[MAPPER]
        files['adapter/packagemanager/Main.java'] = HARNESS % (perm_method, pm_method)
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        out = root / 'classes'
        compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)] + [str(p) for p in root.rglob('*.java')],
                                  capture_output=True, text=True)
        if compiled.returncode:
            return compiled
        return subprocess.run([str(jdk / 'java'), '-cp', str(out), 'adapter.packagemanager.Main'],
                              capture_output=True, text=True)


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
    bases = (Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp')), Path('~/aosp'))
    aosp = next((p for p in bases if (p / PINS[0][0]).is_file()), None)
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {PINS[0][0]}')
        return 1
    for path, text in PINS:
        if text not in (aosp / path).read_text():
            print(f'FAIL pin {path}')
            return 1
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    texts = {p: p.read_text() for p in (PMA, PERM, AMA, MAPPER)}
    result = run(jdk, texts)
    if result.returncode:
        print(result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, path, old, new in MUTATIONS:
            if texts[path].count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            mutated = dict(texts)
            mutated[path] = texts[path].replace(old, new)
            result = run(jdk, mutated)
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_pm_checkuidpermission_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
