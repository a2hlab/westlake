#!/usr/bin/env python3
"""Host test of the HealthConnectManager mainline stub's permission helpers (R-ADP-072).

AppOpsManager.permissionToOp / permissionToOpCode (framework.jar) call HealthConnectManager.isHealthPermission for
every permission without a fixed app op; the empty stub threw NoSuchMethodError (Alipay, GAPS-INDEX r4b).  The stub
now carries AOSP 17's isHealthPermission / getHealthPermissions / resetHealthPermissionsCache and HealthPermissions'
isValidHealthPermission / isPermissionEnabled (packages/modules/HealthFitness android-17.0.0_r1), PR #16's code without
its HealthFitness Flags binding.

1. Behaviour (the real stub compiled against fixtures of Context / PackageManager / PackageInfo / PermissionInfo /
   PermissionGroupInfo / Log -- no HealthFitness Flags class exists here, as on the device):
   - this device (no Health Connect): getPermissionGroupInfo(HEALTH) throws NameNotFoundException -> the empty set,
     immutable, cached (PackageManager asked once), Log.e with the exception; isHealthPermission false for health
     and other names; a name outside "android.permission.health." never reaches PackageManager; null permission ->
     NullPointerException (AOSP: permission.startsWith); resetHealthPermissionsCache asks again;
   - the group present but its package not found: the empty set;
   - the group present (some package declares it): PackageManager asked for that package with GET_PERMISSIONS;
     only HEALTH-group permissions, enabled ones only; every flag-gated name of AOSP's isPermissionEnabled (read from
     the AOSP source: 126) disabled ([PARTIAL] logged once), every other HealthPermissions constant enabled, an
     unknown health name enabled (default -> true); a null name in the HEALTH group -> NullPointerException and
     nothing cached;
2. Source audits: the javap signatures of the compiled stub against what the framework calls (every
   HealthConnectManager.<method>( in frameworks/base core/java), the prefix / group constants equal to AOSP's, no
   HealthFitness Flags reference.
--selftest-mutations applies MUTATIONS one at a time to a copy of the stub; each must make this test fail (a mutant
that does not compile counts as a survivor).
Needs: a JDK (JAVA_HOME or the AOSP prebuilt) and the AOSP 17 source (AOSP_ROOT, ~/aosp or
~/aosp) for the HealthFitness / framework oracles.
Run: python3 tool/tests/host_health_permission_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STUB = 'src/framework/aosp-stubs/mainline-stubs/java/android/health/connect/HealthConnectManager.java'
HP = 'packages/modules/HealthFitness/framework/java/android/health/connect/HealthPermissions.java'
HCM = 'packages/modules/HealthFitness/framework/java/android/health/connect/HealthConnectManager.java'
FWK = 'frameworks/base/core/java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp'):
        if p and (Path(p) / HP).exists():
            return Path(p)
    return None


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_health_permission_test.py')   # a JDK that runs here, else SKIP (T121)


def oracle(aosp):
    """From the AOSP source: the flag-gated names, every health permission constant, the prefix and the group."""
    t = (aosp / HP).read_text()
    consts = dict(re.findall(r'public static final String\s+(\w+)\s*=\s*"([^"]+)"\s*;', t))
    blk = t[t.index('public static boolean isPermissionEnabled('):]
    blk = blk[:blk.index('default -> true')]
    gated = [consts[n] for n in dict.fromkeys(re.findall(r'\b(?:READ|WRITE)_[A-Z_]+\b', blk))]
    prefix = re.search(r'HEALTH_PERMISSION_PREFIX = "([^"]+)"', (aosp / HCM).read_text()).group(1)
    health = sorted(v for v in consts.values() if v.startswith(prefix))
    return gated, health, prefix, consts['HEALTH_PERMISSION_GROUP']


FIXTURES = {
    'android/content/Context.java': '''package android.content;
public abstract class Context {
    public abstract Context getApplicationContext();
    public abstract android.content.pm.PackageManager getPackageManager();
}
''',
    'android/content/pm/PackageManager.java': '''package android.content.pm;
public abstract class PackageManager {
    public static final int GET_PERMISSIONS = 0x00001000;
    public static class NameNotFoundException extends Exception {
        public NameNotFoundException(String name) { super(name); }
    }
    public static final class PackageInfoFlags {
        private final long v;
        private PackageInfoFlags(long v) { this.v = v; }
        public static PackageInfoFlags of(long v) { return new PackageInfoFlags(v); }
        public long getValue() { return v; }
    }
    public abstract PermissionGroupInfo getPermissionGroupInfo(String name, int flags) throws NameNotFoundException;
    public abstract PackageInfo getPackageInfo(String packageName, PackageInfoFlags flags) throws NameNotFoundException;
}
''',
    'android/content/pm/PackageInfo.java': 'package android.content.pm;\npublic class PackageInfo { public PermissionInfo[] permissions; }\n',
    'android/content/pm/PermissionGroupInfo.java': 'package android.content.pm;\npublic class PermissionGroupInfo { public String packageName; }\n',
    'android/content/pm/PermissionInfo.java': '''package android.content.pm;
public class PermissionInfo {
    public String name, group;
    public PermissionInfo(String name, String group) { this.name = name; this.group = group; }
}
''',
    'android/util/Log.java': '''package android.util;
public final class Log {
    public static final java.util.List<String> LINES = new java.util.ArrayList<>();
    public static int e(String tag, String msg, Throwable tr) { LINES.add("E/" + tag + ": " + msg + " | " + tr); return 0; }
    public static int w(String tag, String msg) { LINES.add("W/" + tag + ": " + msg); return 0; }
}
''',
}

DRIVER = r'''
package android.health.connect;

import android.content.Context;
import android.content.pm.*;
import android.util.Log;
import java.nio.file.*;
import java.util.*;

public class HealthPermissionTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static <T extends Throwable> void throwsT(Class<T> c, Runnable r, String what) {
        try { r.run(); check(false, what + ": no exception"); }
        catch (Throwable t) { check(c.isInstance(t), what + ": " + t); }
    }

    /** PackageManager whose HEALTH group / declaring package can be absent; counts and records the calls. */
    static final class FakePm extends PackageManager {
        String groupPkg;               // null: the group is not declared
        PackageInfo pkgInfo;           // null: the declaring package is not found
        int groupCalls, pkgCalls; String groupAsked; int groupFlags = -1; String pkgAsked; long pkgFlags = -1;
        public PermissionGroupInfo getPermissionGroupInfo(String name, int flags) throws NameNotFoundException {
            groupCalls++; groupAsked = name; groupFlags = flags;
            if (groupPkg == null || !GROUP.equals(name)) throw new NameNotFoundException(name);
            PermissionGroupInfo g = new PermissionGroupInfo(); g.packageName = groupPkg; return g;
        }
        public PackageInfo getPackageInfo(String p, PackageInfoFlags f) throws NameNotFoundException {
            pkgCalls++; pkgAsked = p; pkgFlags = f.getValue();
            if (pkgInfo == null) throw new NameNotFoundException(p);
            return pkgInfo;
        }
    }
    static final class Ctx extends Context {
        final FakePm pm; Ctx(FakePm pm) { this.pm = pm; }
        public Context getApplicationContext() { return this; }
        public PackageManager getPackageManager() { return pm; }
    }
    static String GROUP, PREFIX;
    static PackageInfo pkgWith(PermissionInfo... ps) { PackageInfo p = new PackageInfo(); p.permissions = ps; return p; }

    public static void main(String[] a) throws Exception {
        List<String> gated = Files.readAllLines(Paths.get(a[0]));
        List<String> health = Files.readAllLines(Paths.get(a[1]));
        PREFIX = a[2]; GROUP = a[3];
        String steps = PREFIX + "READ_STEPS", heart = PREFIX + "WRITE_HEART_RATE";

        // 1. this device: no Health Connect, the HEALTH group is not declared
        FakePm pm = new FakePm(); Ctx ctx = new Ctx(pm);
        eq(HealthConnectManager.isHealthPermission(ctx, "android.permission.CAMERA"), false, "no HC: a non-health permission is not one");
        eq(pm.groupCalls, 0, "no HC: a name outside the health prefix never reaches PackageManager");
        eq(HealthConnectManager.isHealthPermission(ctx, steps), false, "no HC: READ_STEPS is not a health permission (no module)");
        eq(pm.groupCalls + "/" + pm.groupAsked + "/" + pm.groupFlags, "1/" + GROUP + "/0", "no HC: the HEALTH group asked for, flags 0");
        eq(pm.pkgCalls, 0, "no HC: no package asked for");
        Set<String> s = HealthConnectManager.getHealthPermissions(ctx);
        eq(s.size(), 0, "no HC: getHealthPermissions is empty");
        throwsT(UnsupportedOperationException.class, () -> s.add(steps), "no HC: the empty set is immutable");
        eq(HealthConnectManager.isHealthPermission(ctx, heart), false, "no HC: WRITE_HEART_RATE neither");
        eq(pm.groupCalls, 1, "no HC: the empty answer is cached (PackageManager asked once)");
        eq(Log.LINES.size(), 1, "no HC: one log line");
        check(Log.LINES.size() == 1 && Log.LINES.get(0).startsWith("E/HealthConnectManager: Health permission group or HC package not found")
              && Log.LINES.get(0).contains("NameNotFoundException"), "no HC: AOSP's Log.e with the exception");
        throwsT(NullPointerException.class, () -> HealthConnectManager.isHealthPermission(ctx, null), "null permission: NPE (AOSP startsWith)");
        eq(HealthConnectManager.isHealthPermission(null, "android.permission.CAMERA"), false,
           "null context, non-health name: false (the context is not touched)");
        HealthConnectManager.resetHealthPermissionsCache();
        throwsT(NullPointerException.class, () -> HealthConnectManager.isHealthPermission(null, steps), "null context, health name: NPE (AOSP)");
        HealthConnectManager.isHealthPermission(ctx, steps);
        eq(pm.groupCalls, 2, "resetHealthPermissionsCache: PackageManager asked again");

        // 2. the group declared, its package not found
        HealthConnectManager.resetHealthPermissionsCache();
        pm = new FakePm(); pm.groupPkg = "com.android.healthconnect.controller"; Ctx c2 = new Ctx(pm);
        eq(HealthConnectManager.getHealthPermissions(c2).size(), 0, "group without its package: empty");
        eq(pm.pkgCalls + "/" + pm.pkgAsked + "/" + pm.pkgFlags, "1/com.android.healthconnect.controller/" + PackageManager.GET_PERMISSIONS,
           "group without its package: the declaring package asked for with GET_PERMISSIONS");
        HealthConnectManager.getHealthPermissions(c2);
        eq(pm.groupCalls, 1, "group without its package: cached");

        // 3. the group declared by a package: membership and the feature gate
        HealthConnectManager.resetHealthPermissionsCache();
        Log.LINES.clear();
        pm = new FakePm(); pm.groupPkg = "com.example.hc"; Ctx c3 = new Ctx(pm);
        List<PermissionInfo> ps = new ArrayList<>();
        for (String h : health) ps.add(new PermissionInfo(h, GROUP));
        ps.add(new PermissionInfo(PREFIX + "READ_SOMETHING_NEW", GROUP));            // unknown health name: default -> true
        ps.add(new PermissionInfo(PREFIX + "READ_OTHER_GROUP", "android.permission-group.SENSORS"));
        ps.add(new PermissionInfo(PREFIX + "READ_NO_GROUP", null));
        pm.pkgInfo = pkgWith(ps.toArray(new PermissionInfo[0]));
        Set<String> got = HealthConnectManager.getHealthPermissions(c3);
        Set<String> gatedSet = new HashSet<>(gated);
        check(gated.size() == 126, "oracle: 126 flag-gated names in AOSP's isPermissionEnabled (" + gated.size() + ")");
        int wrong = 0;
        for (String h : health) {
            boolean want = !gatedSet.contains(h);
            if (got.contains(h) != want) { wrong++; if (wrong <= 5) System.out.println("FAIL  " + h + " enabled=" + got.contains(h) + " want " + want); }
        }
        eq(wrong, 0, "every flag-gated name disabled, every other HealthPermissions constant enabled (" + health.size() + ")");
        for (String g : gated) check(!HealthConnectManager.isPermissionEnabled(g), "gated disabled: " + g);
        check(got.contains(PREFIX + "READ_SOMETHING_NEW"), "an unknown health name in the group: enabled (default -> true)");
        check(!got.contains(PREFIX + "READ_OTHER_GROUP"), "a health-prefixed permission of another group: not one");
        check(!got.contains(PREFIX + "READ_NO_GROUP"), "a permission with no group: not one");
        eq(HealthConnectManager.isHealthPermission(c3, steps), true, "group declared: READ_STEPS is a health permission");
        eq(HealthConnectManager.isHealthPermission(c3, PREFIX + "READ_ALCOHOL_CONSUMPTION"), false, "group declared: a flag-gated one is not");
        eq(HealthConnectManager.isHealthPermission(c3, "android.permission.CAMERA"), false, "group declared: CAMERA is not");
        throwsT(UnsupportedOperationException.class, () -> got.add("x"), "the set is immutable");
        eq(pm.groupCalls, 1, "group declared: cached");
        long partial = Log.LINES.stream().filter(l -> l.startsWith("W/HealthConnectManager: [PARTIAL] R-ADP-072")).count();
        eq(partial, 1L, "the absent HealthFitness flags: one [PARTIAL] line per process");
        check(Log.LINES.stream().anyMatch(l -> l.contains("[PARTIAL]") && l.contains("flag") && l.contains("disabled")),
              "the [PARTIAL] names the flag and that the gated permissions are disabled");

        // a HEALTH-group permission with a null name: NPE (AOSP switch), nothing cached
        HealthConnectManager.resetHealthPermissionsCache();
        pm.pkgInfo = pkgWith(new PermissionInfo(steps, GROUP), new PermissionInfo(null, GROUP));
        final Ctx c4 = c3;
        throwsT(NullPointerException.class, () -> HealthConnectManager.getHealthPermissions(c4), "HEALTH group, null name: NPE");
        pm.pkgInfo = pkgWith(new PermissionInfo(heart, GROUP));
        eq(HealthConnectManager.getHealthPermissions(c3), Set.of(heart), "after the NPE nothing was cached (no partial set): asked again");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


def behaviour(root, td, aosp):
    gated, health, prefix, group = oracle(aosp)
    files = []
    for rel, text in FIXTURES.items():
        (td / rel).parent.mkdir(parents=True, exist_ok=True)
        (td / rel).write_text(text)
        files.append(td / rel)
    pk = td / 'android/health/connect'
    pk.mkdir(parents=True, exist_ok=True)
    shutil.copy(root / STUB, pk / 'HealthConnectManager.java')
    (pk / 'HealthPermissionTest.java').write_text(DRIVER)
    files += [pk / 'HealthConnectManager.java', pk / 'HealthPermissionTest.java']
    (td / 'gated.txt').write_text('\n'.join(gated) + '\n')
    (td / 'health.txt').write_text('\n'.join(health) + '\n')
    jb = jdk_bin()
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-source', '17', '-target', '17', '-d', str(td / 'cls')]
                       + [str(f) for f in files], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile:\n' + r.stderr[-2000:]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'android.health.connect.HealthPermissionTest',
                        str(td / 'gated.txt'), str(td / 'health.txt'), prefix, group],
                       capture_output=True, text=True, timeout=120)
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    if r.returncode and not m:
        fails.append('FAIL driver rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-800:]))
    passed = int(m.group(1)) if m else 0
    # javap: what the framework calls must be there, public static
    r = subprocess.run([str(jb / 'javap'), '-classpath', str(td / 'cls'), 'android.health.connect.HealthConnectManager'],
                       capture_output=True, text=True)
    sigs = r.stdout
    called = set()
    for p in (aosp / FWK).rglob('*.java'):
        t = p.read_text(errors='replace')
        if 'HealthConnectManager.' in t:
            called |= set(re.findall(r'\bHealthConnectManager\.([a-z]\w*)\(', t))
    if not called:
        fails.append('FAIL audit: no framework caller found (oracle broken)')
    for meth in sorted(called):
        if not re.search(r'public static \S+ %s\(' % meth, sigs):
            fails.append('FAIL audit: framework calls HealthConnectManager.%s, the stub has no public static one' % meth)
    for want in ('public static boolean isHealthPermission(android.content.Context, java.lang.String);',
                 'public static java.util.Set<java.lang.String> getHealthPermissions(android.content.Context);',
                 'public static void resetHealthPermissionsCache();', 'public android.health.connect.HealthConnectManager();'):
        if want not in sigs:
            fails.append('FAIL audit: stub signature missing: %s' % want)
    passed += len(called) + 4
    return fails, passed


def audit(root, aosp):
    _, _, prefix, group = oracle(aosp)
    src = (root / STUB).read_text()
    out = []
    checks = [
        ('the prefix is AOSP\'s', 'private static final String HEALTH_PERMISSION_PREFIX = "%s";' % prefix in src),
        ('the group is AOSP\'s', 'private static final String HEALTH_PERMISSION_GROUP = "%s";' % group in src),
        ('no HealthFitness Flags / AconfigFlagHelper reference', 'com.android.healthfitness' not in src),
        ('isPermissionEnabled default -> true', re.search(r'default -> true;\s*\};\s*\}', src) is not None),
    ]
    for what, ok in checks:
        if not ok:
            out.append('FAIL audit: %s' % what)
    return out, len(checks) - len(out)


def run(root):
    aosp = aosp_root()
    if aosp is None:
        return ['FAIL no AOSP 17 source (set AOSP_ROOT): the HealthFitness / framework oracles need it'], 0
    fails, passed = audit(root, aosp)
    with tempfile.TemporaryDirectory() as td:
        f, p = behaviour(root, Path(td), aosp)
    return fails + f, passed + p


MUTATIONS = [
    ('prefix check dropped', STUB, '        if (!permission.startsWith(HEALTH_PERMISSION_PREFIX)) {\n            return false;\n        }\n', ''),
    ('null permission answered false', STUB, '        if (!permission.startsWith(HEALTH_PERMISSION_PREFIX)) {', '        if (permission == null || !permission.startsWith(HEALTH_PERMISSION_PREFIX)) {'),
    ('cache never read', STUB, '        if (sHealthPermissions != null) {\n            return sHealthPermissions;', '        if (false) {\n            return sHealthPermissions;'),
    ('not-found answer not cached', STUB, '            Set<String> result = Collections.emptySet();\n            sHealthPermissions = result;', '            Set<String> result = Collections.emptySet();'),
    ('not-found answer mutable', STUB, '            Set<String> result = Collections.emptySet();', '            Set<String> result = new HashSet<>();'),
    ('not-found not logged', STUB, '            Log.e(TAG, "Health permission group or HC package not found", ex);\n', ''),
    ('result mutable', STUB, '        Set<String> result = Collections.unmodifiableSet(permissions);', '        Set<String> result = permissions;'),
    ('result not cached', STUB, '        Set<String> result = Collections.unmodifiableSet(permissions);\n        sHealthPermissions = result;', '        Set<String> result = Collections.unmodifiableSet(permissions);'),
    ('cache published before the loop', STUB, '        Set<String> permissions = new HashSet<>();\n', '        Set<String> permissions = new HashSet<>();\n        sHealthPermissions = permissions;\n'),
    ('reset does nothing', STUB, '    public static void resetHealthPermissionsCache() {\n        sHealthPermissions = null;', '    public static void resetHealthPermissionsCache() {'),
    ('group not checked', STUB, '        return HEALTH_PERMISSION_GROUP.equals(permissionInfo.group)\n                && isPermissionEnabled(permissionInfo.name);', '        return isPermissionEnabled(permissionInfo.name);'),
    ('feature gate dropped', STUB, '        return HEALTH_PERMISSION_GROUP.equals(permissionInfo.group)\n                && isPermissionEnabled(permissionInfo.name);', '        return HEALTH_PERMISSION_GROUP.equals(permissionInfo.group);'),
    ('flag-gated enabled', STUB, '        return false;\n    }\n}\n', '        return true;\n    }\n}\n'),
    ('gated flags read as on', STUB, '        if (sFlagPartialLogged.compareAndSet(false, true)) {\n            Log.w(TAG, "[PARTIAL]', '        if (sFlagPartialLogged.compareAndSet(false, true)) {\n            if (true) return true;\n            Log.w(TAG, "[PARTIAL]'),
    ('[PARTIAL] every time', STUB, '        if (sFlagPartialLogged.compareAndSet(false, true)) {', '        if (true) {'),
    ('[PARTIAL] never', STUB, '        if (sFlagPartialLogged.compareAndSet(false, true)) {', '        if (false) {'),
    ('default disabled', STUB, '            default -> true;', '            default -> false;'),
    ('one symptom name not gated', STUB, '                    "android.permission.health.WRITE_SYMPTOM_WHEEZING"\n', '                    "android.permission.health.WRITE_SYMPTOM_WHEEZING_X"\n'),
    ('device UDI not gated', STUB, '            case "android.permission.health.WRITE_DEVICE_UDI" -> moduleFlag("device_udi", permission);\n', ''),
    ('package asked without GET_PERMISSIONS', STUB, 'PackageManager.PackageInfoFlags.of(PackageManager.GET_PERMISSIONS)', 'PackageManager.PackageInfoFlags.of(0)'),
    ('group asked with flags', STUB, 'pm.getPermissionGroupInfo(HEALTH_PERMISSION_GROUP, /* flags= */ 0);', 'pm.getPermissionGroupInfo(HEALTH_PERMISSION_GROUP, /* flags= */ 128);'),
    ('wrong group name', STUB, 'HEALTH_PERMISSION_GROUP = "android.permission-group.HEALTH";', 'HEALTH_PERMISSION_GROUP = "android.permission-group.HEALTH_CONNECT";'),
    ('framework method not public', STUB, '    public static boolean isHealthPermission(Context context, final String permission) {', '    static boolean isHealthPermission(Context context, final String permission) {'),
    ('null context tolerated', STUB, '            final PackageManager pm = context.getApplicationContext().getPackageManager();', '            if (context == null) return Collections.emptySet();\n            final PackageManager pm = context.getApplicationContext().getPackageManager();'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_health_permission_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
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
                (td / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / f, td / f)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                if any(x.startswith('FAIL compile') for x in f2):
                    print('MUTATION COMPILE-ERROR %s (counted as a survivor)' % name)
                    survived += 1
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_health_permission_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
