#!/usr/bin/env python3
"""Host test of the "device_identifiers" service (adapter.telephony.DeviceIdentifiersLogic), R-ADP-079.

Build.getSerial (AOSP 17 Build.java:299-310) calls getSerialForPackage on getService("device_identifiers") unchecked;
unrouted it was an NPE (both Bibles).  AOSP DeviceIdentifiersPolicyService answers an ordinary app:
  - IllegalArgumentException "Invalid callingPackage or callingPackage does not belong to caller's uid:<uid>" unless
    the package is the caller's (PackageManagerService.isSameApp: package uid in the caller's user, same app id);
  - TelephonyPermissions.reportAccessDeniedToReadIdentifiers: Build.UNKNOWN for a package targeting < Q (29) that holds
    READ_PHONE_STATE, else SecurityException "getSerial: The uid <uid> does not meet the requirements to access device
    identifiers."; getSerial() (null package, no application info) always throws.
No serial is ever answered.

1. DeviceIdentifiersLogic with a fake Host: every branch above, the Q boundary, the user the package is looked up in,
   the caller's pid / uid on the permission check, the AOSP log line.
2. Source audits: DeviceIdentifiersPolicyAdapter extends IDeviceIdentifiersPolicyService.Stub, overrides exactly the
   AOSP 17 AIDL methods and hands each to the logic, has the public static getInstance(); neither class reads a system
   property or a serial (comments ignored); the route; AOSP's own strings and constants still say what this test pins.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as killed).
Needs a JDK and the AOSP 17 source (AOSP_ROOT or the usual places).
Run: python3 tool/tests/host_device_identifiers_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/telephony/java/DeviceIdentifiersLogic.java'
ADAPTER = 'src/framework/app-bridge/telephony/java/DeviceIdentifiersPolicyAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
A_AIDL = 'frameworks/base/core/java/android/os/IDeviceIdentifiersPolicyService.aidl'
A_SVC = 'frameworks/base/services/core/java/com/android/server/os/DeviceIdentifiersPolicyService.java'
A_PERM = 'frameworks/base/telephony/common/com/android/internal/telephony/TelephonyPermissions.java'
A_BUILD = 'frameworks/base/core/java/android/os/Build.java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp', str(Path.home() / 'aosp')):
        if p and (Path(p) / A_AIDL).exists():
            return Path(p)
    return None


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    a = aosp_root()
    subs = ('linux-x86',) if sys.platform.startswith('linux') else ('darwin-arm64', 'darwin-x86')
    for sub in subs:
        if a and (a / 'prebuilts/jdk/jdk21' / sub / 'bin/javac').exists():
            return a / 'prebuilts/jdk/jdk21' / sub / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


DRIVER = r'''
package adapter.telephony;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class DeviceIdentifiersTest {
    static int passed = 0;
    static List<String> fails = new ArrayList<>();

    static void check(boolean ok, String what) {
        if (ok) passed++; else fails.add("FAIL " + what);
    }

    static final class Fake implements DeviceIdentifiersLogic.Host {
        int uid = 10123, pid = 4321;
        final Map<String, Integer> uids = new HashMap<>();      // "pkg@user" -> uid
        final Map<String, Integer> targets = new HashMap<>();   // "pkg@user" -> targetSdk
        boolean readPhoneState;
        final List<String> logs = new ArrayList<>();
        final List<String> calls = new ArrayList<>();

        void install(String pkg, int user, int uid, int targetSdk) {
            uids.put(pkg + "@" + user, uid);
            targets.put(pkg + "@" + user, targetSdk);
        }
        public int callingUid() { return uid; }
        public int callingPid() { return pid; }
        public int packageUidAsUser(String p, int user) {
            calls.add("uid " + p + "@" + user);
            Integer u = uids.get(p + "@" + user);
            return u == null ? -1 : u;
        }
        public int targetSdkVersion(String p, int user) {
            calls.add("sdk " + p + "@" + user);
            Integer t = targets.get(p + "@" + user);
            return t == null ? -1 : t;
        }
        public boolean checkPermission(String perm, int pid, int uid) {
            calls.add("perm " + perm + " " + pid + " " + uid);
            return readPhoneState && perm.equals("android.permission.READ_PHONE_STATE") && pid == this.pid && uid == this.uid;
        }
        public void logDenied(String line) { logs.add(line); }
    }

    static String denied(int uid) {
        return "getSerial: The uid " + uid + " does not meet the requirements to access device identifiers.";
    }

    /** "ok:<value>" or "<ExceptionClass>:<message>". */
    static String call(DeviceIdentifiersLogic l, String pkg, boolean noPackageForm) {
        try {
            return "ok:" + (noPackageForm ? l.getSerial() : l.getSerialForPackage(pkg, null));
        } catch (RuntimeException e) {
            return e.getClass().getSimpleName() + ":" + e.getMessage();
        }
    }

    public static void main(String[] a) {
        // 1. a current app (target 35), own package, with READ_PHONE_STATE: SecurityException, never a serial
        Fake f = new Fake();
        f.install("com.app", 0, 10123, 35);
        f.readPhoneState = true;
        DeviceIdentifiersLogic l = new DeviceIdentifiersLogic(f);
        { String r = call(l, "com.app", false); check(r.equals("SecurityException:" + denied(10123)), "target 35 + READ_PHONE_STATE -> SecurityException: " + r); }
        check(f.logs.size() == 1 && f.logs.get(0).equals("reportAccessDeniedToReadIdentifiers:com.app:getSerial:-1"), "AOSP denial log line: " + f.logs);

        // 2. pre-Q with READ_PHONE_STATE: Build.UNKNOWN
        f = new Fake(); f.install("com.old", 0, 10123, 28); f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        { String r = call(l, "com.old", false); check(r.equals("ok:unknown"), "target 28 + READ_PHONE_STATE -> unknown: " + r); }
        check(f.calls.contains("perm android.permission.READ_PHONE_STATE 4321 10123"), "permission checked for the caller's pid / uid: " + f.calls);

        // 3. pre-Q without READ_PHONE_STATE: SecurityException
        f.readPhoneState = false;
        { String r = call(l, "com.old", false); check(r.equals("SecurityException:" + denied(10123)), "target 28 without READ_PHONE_STATE -> SecurityException" + ": " + r); }

        // 4. the Q boundary: 29 throws even with READ_PHONE_STATE
        f = new Fake(); f.install("com.q", 0, 10123, 29); f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        { String r = call(l, "com.q", false); check(r.equals("SecurityException:" + denied(10123)), "target 29 + READ_PHONE_STATE -> SecurityException" + ": " + r); }
        f.targets.put("com.q@0", 1);
        { String r = call(l, "com.q", false); check(r.equals("ok:unknown"), "target 1 + READ_PHONE_STATE -> unknown" + ": " + r); }

        // 5. a package that is not the caller's: IllegalArgumentException with AOSP's message
        f = new Fake(); f.install("com.app", 0, 10123, 28); f.install("com.other", 0, 10456, 28); f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        String iae = "IllegalArgumentException:Invalid callingPackage or callingPackage does not belong to caller's uid:10123";
        { String r = call(l, "com.other", false); check(r.equals(iae), "foreign package -> IllegalArgumentException: " + r); }
        { String r = call(l, null, false); check(r.equals(iae), "null package -> IllegalArgumentException" + ": " + r); }
        { String r = call(l, "com.absent", false); check(r.equals(iae), "package not installed -> IllegalArgumentException" + ": " + r); }
        check(f.logs.isEmpty(), "a rejected package never reaches the identifier check: " + f.logs);

        // 6. a secondary user: the package is looked up in the caller's user, same app id
        f = new Fake(); f.uid = 1010123; f.install("com.app", 10, 1010123, 28); f.install("com.app", 0, 10123, 35);
        f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        { String r = call(l, "com.app", false); check(r.equals("ok:unknown"), "user 10: package and targetSdk from user 10: " + r + " " + f.calls); }
        check(f.calls.contains("uid com.app@10") && f.calls.contains("sdk com.app@10"), "lookups in the caller's user: " + f.calls);

        // 7. the targetSdk lookup fails: no application info -> SecurityException (AOSP: info null)
        f = new Fake(); f.install("com.app", 0, 10123, 28); f.targets.remove("com.app@0"); f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        { String r = call(l, "com.app", false); check(r.equals("SecurityException:" + denied(10123)), "no application info -> SecurityException" + ": " + r); }

        // 8. getSerial(): null package -> always SecurityException, even for a pre-Q app with READ_PHONE_STATE
        f = new Fake(); f.install("com.old", 0, 10123, 28); f.readPhoneState = true;
        l = new DeviceIdentifiersLogic(f);
        { String r = call(l, null, true); check(r.equals("SecurityException:" + denied(10123)), "getSerial() -> SecurityException: " + r); }
        check(f.logs.size() == 1 && f.logs.get(0).equals("reportAccessDeniedToReadIdentifiers:null:getSerial:-1"), "getSerial() log line: " + f.logs);

        System.out.println("passed=" + passed);
        for (String s : fails) System.out.println(s);
        System.exit(fails.isEmpty() ? 0 : 1);
    }
}
'''


def strip(t):
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    return re.sub(r'//[^\n]*', '', t)


def aidl_methods(aosp):
    t = strip((aosp / A_AIDL).read_text())
    return sorted(set(re.findall(r'\b\w+\s+(\w+)\s*\([^)]*\)\s*;', t)))


def audit(root, aosp):
    fails = []
    logic = (root / LOGIC).read_text()
    adapter = (root / ADAPTER).read_text()
    code = strip(logic) + strip(adapter)
    for bad in ('SystemProperties', 'ro.serialno', 'getprop', 'Build.SERIAL', 'Build.getSerial', 'ro.boot.serialno'):
        if bad in code:
            fails.append('FAIL serial source in the code: %s' % bad)
    a = strip(adapter)
    if not re.search(r'class\s+DeviceIdentifiersPolicyAdapter\s+extends\s+IDeviceIdentifiersPolicyService\.Stub\b', a):
        fails.append('FAIL adapter does not extend IDeviceIdentifiersPolicyService.Stub')
    if not re.search(r'public\s+static\s+DeviceIdentifiersPolicyAdapter\s+getInstance\(\)', a):
        fails.append('FAIL adapter has no public static getInstance()')
    overrides = sorted(set(re.findall(r'@Override\s+public\s+String\s+(\w+)\s*\(', a)))
    want = aidl_methods(aosp)
    if overrides != want:
        fails.append('FAIL adapter overrides %s, AOSP 17 AIDL has %s' % (overrides, want))
    if not re.search(r'public String getSerial\(\)\s*\{\s*return mLogic\.getSerial\(\);\s*\}', a):
        fails.append('FAIL adapter getSerial does not hand over to the logic')
    if not re.search(r'public String getSerialForPackage\(String callingPackage, String callingFeatureId\)\s*\{\s*'
                     r'return mLogic\.getSerialForPackage\(callingPackage, callingFeatureId\);\s*\}', a):
        fails.append('FAIL adapter getSerialForPackage does not hand over to the logic')
    if not re.search(r'ctx\.checkPermission\(permission, pid, uid\)\s*==\s*PackageManager\.PERMISSION_GRANTED', a):
        fails.append('FAIL adapter host does not check the permission for the given pid / uid')
    sm = strip((root / SM).read_text())
    if not re.search(r'case "device_identifiers":\s*return getAdapterBinder\("adapter\.telephony\.DeviceIdentifiersPolicyAdapter"\);', sm):
        fails.append('FAIL OHServiceManager: no "device_identifiers" route to DeviceIdentifiersPolicyAdapter')
    # AOSP still says what this test pins
    svc = (aosp / A_SVC).read_text()
    perm = (aosp / A_PERM).read_text()
    build = (aosp / A_BUILD).read_text()
    for what, text, needle in (
            ('service IAE message', svc, '"Invalid callingPackage or callingPackage does not belong to caller\'s uid:"'),
            ('service message "getSerial"', svc, 'callingPackage, callingFeatureId, "getSerial")'),
            ('service UNKNOWN on a false check', svc, 'return Build.UNKNOWN;'),
            ('pre-Q rule', perm, 'callingPackageInfo.targetSdkVersion < Build.VERSION_CODES.Q'),
            ('READ_PHONE_STATE excuse', perm, 'android.Manifest.permission.READ_PHONE_STATE,'),
            ('SecurityException text', perm, '" does not meet the requirements to access device identifiers."'),
            ('invalid subId for device identifiers', perm, 'SubscriptionManager.INVALID_SUBSCRIPTION_ID, callingPackage, callingFeatureId,'),
            ('Build.getSerial unchecked', build, '.asInterface(ServiceManager.getService(Context.DEVICE_IDENTIFIERS_SERVICE));'),
            ('Build.UNKNOWN', build, 'public static final String UNKNOWN = "unknown";')):
        if needle not in text:
            fails.append('FAIL AOSP 17 no longer has the %s (%s)' % (what, needle))
    return fails


def behaviour(root, td):
    jb = jdk_bin()
    pk = td / 'src/adapter/telephony'
    pk.mkdir(parents=True)
    shutil.copy(root / LOGIC, pk / 'DeviceIdentifiersLogic.java')
    (pk / 'DeviceIdentifiersTest.java').write_text(DRIVER)
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls'), str(pk / 'DeviceIdentifiersLogic.java'),
                        str(pk / 'DeviceIdentifiersTest.java')], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile: ' + r.stderr.strip()[:600]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.telephony.DeviceIdentifiersTest'],
                       capture_output=True, text=True)
    out = r.stdout.splitlines()
    passed = int(out[0].split('=')[1]) if out and out[0].startswith('passed=') else 0
    fails = [l for l in out if l.startswith('FAIL')]
    if r.returncode and not fails:
        fails = ['FAIL driver rc=%d %s' % (r.returncode, r.stderr.strip()[:400])]
    return fails, passed


def run(root):
    aosp = aosp_root()
    fails = audit(root, aosp)
    with tempfile.TemporaryDirectory() as td:
        f2, passed = behaviour(root, Path(td))
    return fails + f2, passed


MUTATIONS = [
    ('Q boundary off by one', LOGIC, 'targetSdk < Q && host', 'targetSdk <= Q && host'),
    ('READ_PHONE_STATE not required', LOGIC, 'targetSdk < Q && host.checkPermission(READ_PHONE_STATE, pid, uid)', 'targetSdk < Q'),
    ('pid / uid swapped on the permission check', LOGIC, 'host.checkPermission(READ_PHONE_STATE, pid, uid)', 'host.checkPermission(READ_PHONE_STATE, uid, pid)'),
    ('placeholder for everyone (no exception)', LOGIC, '        throw new SecurityException(MESSAGE + ": The uid " + uid\n                + " does not meet the requirements to access device identifiers.");',
     '        return UNKNOWN;'),
    ('a serial-shaped placeholder', LOGIC, '    static final String UNKNOWN = "unknown";', '    static final String UNKNOWN = "0123456789ABCDEF";'),
    ('package ownership not checked', LOGIC, '        if (!isSameApp(callingPackage, uid)) {', '        if (false) {'),
    ('package looked up in user 0', LOGIC, 'host.packageUidAsUser(packageName, callingUid / PER_USER_RANGE)', 'host.packageUidAsUser(packageName, 0)'),
    ('targetSdk looked up in user 0', LOGIC, 'host.targetSdkVersion(callingPackage, uid / PER_USER_RANGE)', 'host.targetSdkVersion(callingPackage, 0)'),
    ('missing application info treated as pre-Q', LOGIC, 'if (targetSdk >= 0 && targetSdk < Q', 'if (targetSdk < Q'),
    ('getSerial answers like the package form', LOGIC, '        return denyOrPlaceholder(null);', '        return UNKNOWN;'),
    ('AOSP message changed', LOGIC, '    static final String MESSAGE = "getSerial";', '    static final String MESSAGE = "getSerialForPackage";'),
    ('denial not logged', LOGIC, '        host.logDenied("reportAccessDeniedToReadIdentifiers:"', '        if (false) host.logDenied("reportAccessDeniedToReadIdentifiers:"'),
    ('adapter: getSerialForPackage answers itself', ADAPTER,
     '        return mLogic.getSerialForPackage(callingPackage, callingFeatureId);', '        return "unknown";'),
    ('adapter: reads ro.serialno', ADAPTER, '        return mLogic.getSerial();',
     '        return android.os.SystemProperties.get("ro.serialno", "unknown");'),
    ('adapter: checkSelfPermission instead of the caller', ADAPTER, 'ctx.checkPermission(permission, pid, uid)', 'ctx.checkSelfPermission(permission)'),
    ('adapter: no getInstance', ADAPTER, '    public static DeviceIdentifiersPolicyAdapter getInstance() {', '    static DeviceIdentifiersPolicyAdapter getInstance() {'),
    ('route dropped', SM, '            case "device_identifiers":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_device_identifiers_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    if aosp_root() is None:
        print('host_device_identifiers_test: no AOSP 17 source; set AOSP_ROOT')
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM):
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
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_device_identifiers_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
