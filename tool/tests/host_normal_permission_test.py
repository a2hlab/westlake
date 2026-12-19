#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of R-ADP-060: requested normal permissions granted as AOSP grants them at install
(adapter.packagemanager.NormalPermissionPolicy and the framework-res facts AndroidPackageResolver gives it).

Part 1, the policy (no Android types), with a fake Host.  AOSP 17 AppIdPermissionPolicy.evaluatePermissionState
(:1073-1088), Permission.isNormal:
- GRANTED only for a framework-defined permission whose BASE protection is normal (appop / instant flags keep it
  normal), with no OH counterpart, requested by a package of the uid / by the package (both paths, OH-mapped too);
- no decision (today's answer) for: not requested, OH-mapped, signature (ACCOUNT_MANAGER stays denied), dangerous,
  internal, undefined, app-defined permissions, an unknown uid or package, null, and an empty framework map;
- duplicate definitions: any non-normal one wins (mergeDefinition);
- framework-res read once per process.
Part 2, behaviour of the real AndroidPackageResolver methods (frameworkPermissionLevels, requestedPermissions,
getParsedPackage, parseApk), cut out of the source and compiled with the android.* stand-ins of
host_resolver_query_flags_test (extended with Package.permissions / requestedPermissions): the manifest's requested
list, framework-res's definitions with duplicates merged, one parse, a separate parse that does not join the parsed
package cache, a missing framework-res giving an empty map and no grant; and the policy end to end over them.
Source audit for what needs the real framework: both checkPermission hooks (guarded: a throw is no decision), the PMA
Host (one line per method), framework-res's device path, and no "android" package resolution in this change.
--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: $JAVA_HOME/bin, else PATH (exit 3 when javac does not run).
Run: python3 tool/tests/host_normal_permission_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
POLICY = 'src/framework/app-bridge/package-manager/java/NormalPermissionPolicy.java'
PMA = 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'
APR = 'src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java'
AMA = 'src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


TEST = r'''
package adapter.packagemanager;

import java.util.*;

public class NormalPermissionHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    // PermissionInfo protection levels
    static final int NORMAL = 0, DANGEROUS = 1, SIGNATURE = 2, INTERNAL = 4, FLAG_APPOP = 0x40, FLAG_INSTANT = 0x1000, FLAG_PRIVILEGED = 0x10;

    static class Fake implements NormalPermissionPolicy.Host {
        Map<String, Integer> fw = new HashMap<>();
        Map<Integer, String[]> uids = new HashMap<>();
        Map<String, List<String>> requested = new HashMap<>();
        Set<String> ohMapped = new HashSet<>();
        int fwReads = 0;
        public Map<String, Integer> frameworkPermissionLevels() { fwReads++; return fw; }
        public String[] packagesForUid(int uid) { return uids.get(uid); }
        public List<String> requestedPermissions(String p) { return requested.get(p); }
        public boolean hasOhCounterpart(String perm) { return ohMapped.contains(perm); }
    }

    public static void main(String[] a) {
        Fake h = new Fake();
        String P = "com.mtr.mtrmobile";
        h.fw.put("android.permission.HIDE_OVERLAY_WINDOWS", NORMAL);
        h.fw.put("android.permission.NORMAL_APPOP", NORMAL | FLAG_APPOP);
        h.fw.put("android.permission.NORMAL_INSTANT", NORMAL | FLAG_INSTANT);
        h.fw.put("android.permission.NOT_REQUESTED", NORMAL);
        h.fw.put("android.permission.INTERNET", NORMAL);
        h.fw.put("android.permission.ACCOUNT_MANAGER", SIGNATURE);
        h.fw.put("android.permission.SIG_PRIV", SIGNATURE | FLAG_PRIVILEGED);
        h.fw.put("android.permission.CAMERA", DANGEROUS);
        h.fw.put("android.permission.INTERNAL_ONE", INTERNAL);
        h.ohMapped.add("android.permission.INTERNET");
        h.uids.put(10123, new String[] {P});
        h.requested.put(P, Arrays.asList("android.permission.HIDE_OVERLAY_WINDOWS", "android.permission.NORMAL_APPOP",
                "android.permission.NORMAL_INSTANT", "android.permission.INTERNET", "android.permission.ACCOUNT_MANAGER",
                "android.permission.SIG_PRIV", "android.permission.CAMERA", "android.permission.INTERNAL_ONE",
                "com.mtr.CUSTOM_NORMAL", "android.permission.UNDEFINED"));
        NormalPermissionPolicy l = new NormalPermissionPolicy(h);
        check(l.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10123), "requested normal, no OH counterpart: GRANTED (MTR)");
        check(l.grants("android.permission.NORMAL_APPOP", 10123), "normal|appop: base normal -> GRANTED");
        check(l.grants("android.permission.NORMAL_INSTANT", 10123), "normal|instant: base normal -> GRANTED");
        check(!l.grants("android.permission.NOT_REQUESTED", 10123), "normal, not requested: no decision");
        check(!l.grants("android.permission.INTERNET", 10123), "OH-mapped normal: no decision (OH answers)");
        check(!l.grants("android.permission.ACCOUNT_MANAGER", 10123), "ACCOUNT_MANAGER (signature): stays denied");
        check(!l.grants("android.permission.SIG_PRIV", 10123), "signature|privileged: no decision");
        check(!l.grants("android.permission.CAMERA", 10123), "dangerous: no decision");
        check(!l.grants("android.permission.INTERNAL_ONE", 10123), "internal: no decision");
        check(!l.grants("com.mtr.CUSTOM_NORMAL", 10123), "app-defined permission (not in framework-res): unchanged");
        check(!l.grants("android.permission.UNDEFINED", 10123), "undefined permission: never granted (AOSP INSTALL_REVOKED)");
        check(!l.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10999), "unknown uid: no decision");
        check(!l.grants(null, 10123), "null permission: no decision");
        check(l.grantsToPackage("android.permission.HIDE_OVERLAY_WINDOWS", P), "by package: requested normal -> GRANTED");
        check(!l.grantsToPackage("android.permission.HIDE_OVERLAY_WINDOWS", "com.other"), "by package: another package that does not request it -> no decision");
        check(!l.grantsToPackage("android.permission.HIDE_OVERLAY_WINDOWS", null), "by package: null package -> no decision");
        check(!l.grantsToPackage("android.permission.CAMERA", P), "by package: dangerous -> no decision");
        h.uids.put(10200, new String[] {"com.shared.a", "com.shared.b"});
        h.requested.put("com.shared.b", Arrays.asList("android.permission.HIDE_OVERLAY_WINDOWS"));
        check(l.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10200), "shared uid: requested by any of its packages");
        eq(h.fwReads, 1, "framework-res permissions read once per process");
        check(!l.grantsToPackage("android.permission.INTERNET", P), "by package: OH-mapped normal -> no decision");
        Fake empty = new Fake();
        empty.uids.put(10123, new String[] {P});
        empty.requested.put(P, Arrays.asList("android.permission.HIDE_OVERLAY_WINDOWS", "android.permission.UNDEFINED"));
        NormalPermissionPolicy le = new NormalPermissionPolicy(empty);
        check(!le.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10123) && !le.grants("android.permission.UNDEFINED", 10123)
              && !le.grantsToPackage("android.permission.HIDE_OVERLAY_WINDOWS", P), "empty framework map (framework-res missing): nothing granted");
        Map<String, Integer> m = new HashMap<>();
        NormalPermissionPolicy.mergeDefinition(m, "X", NORMAL); NormalPermissionPolicy.mergeDefinition(m, "X", INTERNAL | FLAG_PRIVILEGED);
        NormalPermissionPolicy.mergeDefinition(m, "Y", INTERNAL | FLAG_PRIVILEGED); NormalPermissionPolicy.mergeDefinition(m, "Y", NORMAL);
        NormalPermissionPolicy.mergeDefinition(m, "Z", NORMAL); NormalPermissionPolicy.mergeDefinition(m, "Z", NORMAL | FLAG_APPOP);
        eq(m.get("X") + "/" + m.get("Y") + "/" + m.get("Z"), (INTERNAL | FLAG_PRIVILEGED) + "/" + (INTERNAL | FLAG_PRIVILEGED) + "/" + (NORMAL | FLAG_APPOP),
           "duplicate definitions: a non-normal one wins in either order");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


RESOLVER_SLICES = [
    'public static PackageParser.Package parseApk(String apkPath)',
    'static void markSystemPartition(ApplicationInfo ai, String apk)',
    'static boolean isSystemPartition(String apk)',
    'private static PackageParser.Package getParsedPackage(String pkgName)',
    'private static PackageParser.Package getParsedPackage(String pkgName,',
    'public static java.util.Map<String, Integer> frameworkPermissionLevels()',
    'public static java.util.List<String> requestedPermissions(String pkgName)',
]
# framework-res is parsed by AOSP's PackageParser2 (PlatformPackage, host_platform_parse_test: the parse, the merge of
# duplicate definitions, once per process); here a stand-in handing over the merged levels
PLATFORM_STUB = '''package adapter.packagemanager;
final class PlatformPackage {
    static int calls; static java.util.Map<String, Integer> LEVELS = java.util.Collections.emptyMap();
    static java.util.Map<String, Integer> permissionLevels() { calls++; return LEVELS; }
}
'''
PP_PACKAGE_FIELDS = ('        public final ArrayList<Provider> providers = new ArrayList<>();',
                     '        public final ArrayList<Provider> providers = new ArrayList<>();\n'
                     '        public final ArrayList<String> requestedPermissions = new ArrayList<>();\n'
                     '        public final ArrayList<Permission> permissions = new ArrayList<>();')
PP_PERMISSION = ('    public static final class Package {',
                 '    public static final class Permission { public final PermissionInfo info = new PermissionInfo(); }\n'
                 '    public static final class Package {')
DRIVER = r'''
package adapter.packagemanager;

import android.content.pm.PackageParser;
import java.util.*;

public class ResolverPermissionsTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static PackageParser.Permission perm(String name, int level) {
        PackageParser.Permission p = new PackageParser.Permission(); p.info.name = name; p.info.protectionLevel = level; return p;
    }
    public static void main(String[] a) {
        boolean present = a[0].equals("present");
        PackageParser.Package app = new PackageParser.Package();
        app.packageName = "com.mtr.mtrmobile"; app.applicationInfo.packageName = app.packageName;
        app.requestedPermissions.addAll(Arrays.asList("android.permission.HIDE_OVERLAY_WINDOWS", "android.permission.CAMERA",
                "android.permission.DUP_SPLIT"));
        String appApk = "/data/app/com.mtr.mtrmobile/base.apk";
        PackageParser.FIXTURES.put(appApk, app);
        AndroidPackageResolver.APK.put("com.mtr.mtrmobile", appApk);
        if (present) {
            PackageParser.Package fw = new PackageParser.Package();
            fw.packageName = "android"; fw.applicationInfo.packageName = "android";
            fw.permissions.add(perm("android.permission.HIDE_OVERLAY_WINDOWS", 0));
            fw.permissions.add(perm("android.permission.CAMERA", 1));
            fw.permissions.add(perm("android.permission.DUP_SPLIT", 0));
            fw.permissions.add(perm("android.permission.DUP_SPLIT", 4 | 0x10));
            fw.permissions.add(perm("android.permission.DUP_SPLIT_REV", 2));
            fw.permissions.add(perm("android.permission.DUP_SPLIT_REV", 0));
            PackageParser.FIXTURES.put(AndroidPackageResolver.FRAMEWORK_RES, fw);   // must never be parsed (B2)
            Map<String, Integer> lv = new HashMap<>();
            for (PackageParser.Permission p : fw.permissions) NormalPermissionPolicy.mergeDefinition(lv, p.info.name, p.info.protectionLevel);
            PlatformPackage.LEVELS = Collections.unmodifiableMap(lv);
        }
        eq(AndroidPackageResolver.requestedPermissions("com.mtr.mtrmobile"),
           Arrays.asList("android.permission.HIDE_OVERLAY_WINDOWS", "android.permission.CAMERA", "android.permission.DUP_SPLIT"),
           "requestedPermissions: the manifest's <uses-permission> list");
        eq(AndroidPackageResolver.requestedPermissions("com.none"), null, "requestedPermissions: not a parsed package -> null");
        int parsesBefore = PackageParser.parses;
        Map<String, Integer> fwm = AndroidPackageResolver.frameworkPermissionLevels();
        Map<String, Integer> again = AndroidPackageResolver.frameworkPermissionLevels();
        check(fwm == PlatformPackage.LEVELS && again == fwm && PlatformPackage.calls == 2,
              "framework-res definitions: PlatformPackage's (AOSP's parse; read once there)");
        eq(PackageParser.parses - parsesBefore, 0, "framework-res never reaches the legacy PackageParser (B2)");
        check(!AndroidPackageResolver.sParsed.containsKey(AndroidPackageResolver.FRAMEWORK_RES), "framework-res does not join the parsed-package cache");
        NormalPermissionPolicy pol = new NormalPermissionPolicy(new NormalPermissionPolicy.Host() {
            public Map<String, Integer> frameworkPermissionLevels() { return AndroidPackageResolver.frameworkPermissionLevels(); }
            public String[] packagesForUid(int uid) { return uid == 10123 ? new String[] {"com.mtr.mtrmobile"} : null; }
            public List<String> requestedPermissions(String p) { return AndroidPackageResolver.requestedPermissions(p); }
            public boolean hasOhCounterpart(String p) { return false; }
        });
        if (present) {
            eq(fwm.get("android.permission.HIDE_OVERLAY_WINDOWS"), 0, "framework-res: HIDE_OVERLAY_WINDOWS normal");
            eq(fwm.get("android.permission.DUP_SPLIT"), 4 | 0x10, "framework-res duplicate: the non-normal definition wins");
            eq(fwm.get("android.permission.DUP_SPLIT_REV"), 2, "framework-res duplicate, normal one last: the non-normal definition still wins");
            check(pol.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10123), "end to end: MTR's HIDE_OVERLAY_WINDOWS granted");
            check(!pol.grants("android.permission.CAMERA", 10123), "end to end: dangerous CAMERA not decided here");
            check(!pol.grants("android.permission.DUP_SPLIT", 10123), "end to end: a split duplicate with a non-normal variant not granted");
            check(!pol.grants("android.permission.INTERNET", 10123), "end to end: not requested -> no decision");
        } else {
            eq(fwm, Collections.emptyMap(), "framework-res missing: empty map");
            check(!pol.grants("android.permission.HIDE_OVERLAY_WINDOWS", 10123), "framework-res missing: nothing granted");
        }
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''



def resolver_part(root, td, driver):
    import importlib.util
    spec = importlib.util.spec_from_file_location('rqf', str(root / 'tool/tests/host_resolver_query_flags_test.py'))
    rqf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rqf)
    stubs = dict(rqf.STUBS)
    pp = stubs['android/content/pm/PackageParser.java']
    for old, new in (PP_PACKAGE_FIELDS, PP_PERMISSION):
        if pp.count(old) != 1:
            return ['FAIL resolver stand-in: %r not found once' % old[:40]], 0
        pp = pp.replace(old, new)
    stubs['android/content/pm/PackageParser.java'] = pp
    stubs['android/content/pm/PermissionInfo.java'] = ('package android.content.pm;\n'
                                                       'public class PermissionInfo { public String name; public int protectionLevel; }\n')
    src = (root / APR).read_text()
    body = '\n\n'.join(rqf.cut(src, sig) for sig in rqf.PARSE_SUPPORT + RESOLVER_SLICES)
    fw = re.search(r'    public static final String FRAMEWORK_RES = "[^"]+";\n', src).group(0)
    head = rqf.HARNESS_HEAD + fw
    files = []
    for rel, text in stubs.items():
        (td / rel).parent.mkdir(parents=True, exist_ok=True)
        (td / rel).write_text(text)
        files.append(td / rel)
    pk = td / 'adapter/packagemanager'
    pk.mkdir(parents=True, exist_ok=True)
    (pk / 'AndroidPackageResolver.java').write_text(head + '\n' + body + '\n}\n')
    shutil.copy(root / POLICY, pk / 'NormalPermissionPolicy.java')
    (pk / 'ResolverPermissionsTest.java').write_text(driver)
    (pk / 'PlatformPackage.java').write_text(PLATFORM_STUB)
    files += [pk / 'AndroidPackageResolver.java', pk / 'NormalPermissionPolicy.java', pk / 'ResolverPermissionsTest.java',
              pk / 'PlatformPackage.java']
    jb = jdk_bin()
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'rcls')] + [str(f) for f in files], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL resolver javac:\n' + r.stderr[-2000:]], 0
    fails, passed = [], 0
    for mode in ('present', 'missing'):
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'rcls'), 'adapter.packagemanager.ResolverPermissionsTest', mode],
                           capture_output=True, text=True, timeout=120)
        fails += [l + ' [' + mode + ']' for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL resolver java rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-400:]))
        passed += int(m.group(1)) if m else 0
    return fails, passed


AUDITS = [
    ('AMA hook before the OH check, a throw is no decision', AMA, r'try \{\s*normalGranted = adapter\.packagemanager\.PackageManagerAdapter\.grantsNormalPermission\(permission, uid\);\s*\} catch \(Throwable t\) \{\s*if \(!sNormalPermissionFailureNoted\) \{\s*sNormalPermissionFailureNoted = true;\s*logPartial\("checkPermission", [^;]*\(logged once\)"\);\s*\}\s*\}\s*if \(normalGranted\) \{[^}]*return 0;\s*\}\s*final String ohDesc'),
    ('PMA hook after the null-package guard, a throw is no decision', PMA, r'public int checkPermission\(String permName, String pkgName, int userId\) \{\s*if \(noPackageName\(pkgName\)\) \{[^}]*return android\.content\.pm\.PackageManager\.PERMISSION_DENIED;\s*\}\s*boolean normalGranted = false;\s*try \{\s*normalGranted = sNormalPermissions\.grantsToPackage\(permName, pkgName\);\s*\} catch \(Throwable t\) \{\s*if \(!sNormalPermissionFailureNoted\) \{\s*sNormalPermissionFailureNoted = true;\s*logPartial\("checkPermission", [^;]*\(logged once\)"\);\s*\}\s*\}\s*if \(normalGranted\) \{[^}]*return android\.content\.pm\.PackageManager\.PERMISSION_GRANTED;'),
    ('PMA facade', PMA, r'public static boolean grantsNormalPermission\(String permission, int uid\) \{\s*return sNormalPermissions\.grants\(permission, uid\);'),
    ('host: framework-res levels', PMA, r'public java\.util\.Map<String, Integer> frameworkPermissionLevels\(\) \{\s*return AndroidPackageResolver\.frameworkPermissionLevels\(\);'),
    ('NormalPermissionPolicy.Host: packages of the uid', PMA,
     r'private static final NormalPermissionPolicy sNormalPermissions = new NormalPermissionPolicy\(\s*new NormalPermissionPolicy\.Host\(\) \{'
     r'(?:(?!\n    \}\);).)*?public String\[\] packagesForUid\(int uid\) \{\s*'
     r'return packagesForUidWithGms\(uid\);\s*\}\s*@Override\s*'
     r'public java\.util\.List<String> requestedPermissions\('),
    ('packages for uid: GMS members first, then single-package fallback', PMA,
     r'private static String\[\] packagesForUidWithGms\(int uid\) \{\s*'
     r'String\[\] members = gmsPackagesForUid\(uid\);\s*if \(members != null\) return members;\s*'
     r'String name = packageNameForUid\(uid\);\s*return name == null \? null : new String\[\] \{name\};\s*\}'),
    ('host: requested permissions', PMA, r'public java\.util\.List<String> requestedPermissions\(String packageName\) \{\s*return AndroidPackageResolver\.requestedPermissions\(packageName\);'),
    ('host: OH counterpart = not the synthesized name', PMA, r'public boolean hasOhCounterpart\(String permission\) \{\s*return !PermissionMapper\.isPseudo\(PermissionMapper\.mapToOH\(permission\)\);'),
    ('resolver: framework-res device path', APR, r'FRAMEWORK_RES = "/system/android/framework/framework-res\.apk";'),
]


def audit(root):
    out = []
    for what, f, pat in AUDITS:
        text = (root / f).read_text()
        if pat is None:
            if re.search(r'PLATFORM_PACKAGE|applyPlatformPackage|"android"\.equals', text):
                out.append('FAIL audit %s' % what)
            continue
        if not re.search(pat, text, re.S):
            out.append('FAIL audit %s' % what)
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/packagemanager').mkdir(parents=True)
        shutil.copy(root / POLICY, td / 'adapter/packagemanager/NormalPermissionPolicy.java')
        (td / 'adapter/packagemanager/NormalPermissionHostTest.java').write_text(TEST)
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls'), str(td / 'adapter/packagemanager/NormalPermissionPolicy.java'),
                            str(td / 'adapter/packagemanager/NormalPermissionHostTest.java')], capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.packagemanager.NormalPermissionHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        rd = td / 'resolver'
        rd.mkdir()
        try:
            rf, rp = resolver_part(root, rd, DRIVER)
        except ValueError as e:
            rf, rp = ['FAIL resolver slice: %s' % e], 0
        return fails + rf, (int(m.group(1)) if m else 0) + rp


MUTATIONS = [
    ('NormalPermissionPolicy.Host returns null for the uid', PMA,
     'return packagesForUidWithGms(uid);\n        }\n\n        @Override\n        public java.util.List<String> requestedPermissions(',
     'return null;\n        }\n\n        @Override\n        public java.util.List<String> requestedPermissions('),
    ('shared packagesForUidWithGms always returns null', PMA,
     '        String[] members = gmsPackagesForUid(uid);\n'
     '        if (members != null) return members;\n'
     '        String name = packageNameForUid(uid);\n'
     '        return name == null ? null : new String[] {name};',
     '        return null;'),
    ('any protection level', POLICY, '        return level != null && (level & PROTECTION_MASK_BASE) == PROTECTION_NORMAL;', '        return level != null;'),
    ('flags not masked', POLICY, '(level & PROTECTION_MASK_BASE) == PROTECTION_NORMAL;', 'level == PROTECTION_NORMAL;'),
    ('OH-mapped decided here', POLICY, '        if (permission == null || host.hasOhCounterpart(permission)) return false;', '        if (permission == null) return false;'),
    ('not requested granted', POLICY, '        return requested != null && requested.contains(permission);', '        return requested != null;'),
    ('only the first package of a shared uid', POLICY, '        for (String p : pkgs) {\n            if (requests(p, permission)) return true;\n        }', '        if (pkgs.length > 0 && requests(pkgs[0], permission)) return true;'),
    ('framework re-read every call', POLICY, '            framework = m;\n', ''),
    ('by package: request not checked', POLICY, '        return isFrameworkNormal(permission) && requests(packageName, permission);', '        return isFrameworkNormal(permission);'),
    ('M1 empty framework map grants undefined', POLICY, '        return level != null && (level & PROTECTION_MASK_BASE) == PROTECTION_NORMAL;', '        if (level == null) return framework().isEmpty();\n        return (level & PROTECTION_MASK_BASE) == PROTECTION_NORMAL;'),
    ('M2 requestedPermissions ignores the manifest', APR, '        return pkg == null ? null : java.util.Collections.unmodifiableList(pkg.requestedPermissions);', '        return pkg == null ? null : new ArrayList<>(frameworkPermissionLevels().keySet());'),
    ('M13 by package: OH counterpart not checked', POLICY, '        return isFrameworkNormal(permission) && requests(packageName, permission);', '        Integer l = framework().get(permission);\n        return permission != null && l != null && (l & PROTECTION_MASK_BASE) == 0 && requests(packageName, permission);'),
    ('duplicate: last definition wins', POLICY, '        if (prev == null || (prev & PROTECTION_MASK_BASE) == PROTECTION_NORMAL) out.put(name, protectionLevel);', '        out.put(name, protectionLevel);'),
    ('resolver: framework levels not PlatformPackage\'s', APR, '        return PlatformPackage.permissionLevels();', '        return java.util.Collections.emptyMap();'),
    # the parse, the duplicate merge and the once-per-process read of framework-res moved to PlatformPackage
    # (B2: AOSP's PackageParser2); mutated in host_platform_parse_test.
    ('ama hook dropped', AMA, '            normalGranted = adapter.packagemanager.PackageManagerAdapter.grantsNormalPermission(permission, uid);', '            normalGranted = false;'),
    ('ama hook throws through', AMA, '        } catch (Throwable t) {\n            if (!sNormalPermissionFailureNoted) {\n                sNormalPermissionFailureNoted = true;\n                logPartial("checkPermission", permission',
     '        } catch (IllegalStateException t) {\n            if (!sNormalPermissionFailureNoted) {\n                sNormalPermissionFailureNoted = true;\n                logPartial("checkPermission", permission'),
    ('ama failure logged every call', AMA, '                sNormalPermissionFailureNoted = true;\n                logPartial("checkPermission", permission', '                logPartial("checkPermission", permission'),
    ('pma failure logged every call', PMA, '                sNormalPermissionFailureNoted = true;\n                logPartial("checkPermission", permName', '                logPartial("checkPermission", permName'),
    ('pma hook dropped', PMA, '            normalGranted = sNormalPermissions.grantsToPackage(permName, pkgName);', '            normalGranted = false;'),
    ('host: OH counterpart inverted', PMA, '            return !PermissionMapper.isPseudo(PermissionMapper.mapToOH(permission));', '            return PermissionMapper.isPseudo(PermissionMapper.mapToOH(permission));'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_normal_permission_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_fails = sum(1 for f in fails if f.startswith('FAIL audit'))
    print('passed=%d failed=%d' % (passed + len(AUDITS) - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (POLICY, PMA, APR, AMA, 'tool/tests/host_resolver_query_flags_test.py'):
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
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_normal_permission_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
