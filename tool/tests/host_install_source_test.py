#!/usr/bin/env python3
"""Host test of the install-source answers (adapter.packagemanager.InstallSourceLogic) and the null-package-name
guards of PackageManagerAdapter, R-ADP-059.

InstallSourceLogic has no Android types; a fake Host gives OH's recorded installSource per package, the installed
packages, the caller and its permissions.  The checks are AOSP 17 ComputerEngine answers:
- getInstallerPackageName and getInstallSourceInfo name the same installer in every case (they share
  getInstallSource);
- an unknown package (including a null or empty name) is IllegalArgumentException "Unknown package: <name>" for the
  first and null (NameNotFoundException at the client) for the second;
- the installer OH recorded is reported as is, normalised (a clone record gives its caller), and only if it is an
  installed package; the "pre-installed" / "ota" / "recovery" / "unknown" / empty records mean no installer (a
  non-null InstallSourceInfo with null fields);
- nothing unrecorded is invented: originating, update owner and signing info are absent, the package source is
  PACKAGE_SOURCE_UNSPECIFIED, and no store such as com.android.vending ever appears;
- enforceCrossUserPermission's order and texts.
Source audit of PackageManagerAdapter (it needs the real framework, so the jar build compiles it): both methods go
through InstallSourceLogic, getInstallSourceInfo builds InstallSourceInfo from the facts with null signing info after
the null check, and getPackageInfo / getApplicationInfo / getPackageUid / checkPermission / ohApplicationInfoJson
answer a null or empty name before any native call.
--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: $JAVA_HOME/bin, else PATH (exit 3 when javac does not run).
Run: python3 tool/tests/host_install_source_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/package-manager/java/InstallSourceLogic.java'
PMA = 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


TEST = r'''
package adapter.packagemanager;

import java.util.*;

public class InstallSourceHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { Object run() throws Exception; }
    static String thrown(Body b) {
        try { return "returned " + b.run(); } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }
    static String facts(InstallSourceLogic.Facts f) {
        return f == null ? "null" : f.initiatingPackageName + "|" + f.originatingPackageName + "|" + f.installingPackageName
                + "|" + f.updateOwnerPackageName + "|" + f.packageSource;
    }

    static class Fake implements InstallSourceLogic.Host {
        Map<String, String> json = new HashMap<>();     // "IS=<installSource>", "{}" (no field) or "BAD" (unparsable)
        Set<String> parsed = new HashSet<>();
        int uid = 10123, user = 0; Set<String> perms = new HashSet<>();
        List<String> looked = new ArrayList<>();
        void rec(String p, String src) { json.put(p, "IS=" + src); }
        public String ohApplicationInfoJson(String p) { looked.add(String.valueOf(p)); return json.get(p); }
        public boolean parsedPackage(String p) { return parsed.contains(p); }
        public String installSourceField(String j) {
            if (j.equals("BAD")) throw new IllegalArgumentException("unparsable");
            return j.startsWith("IS=") ? j.substring(3) : "";
        }
        public int callingUid() { return uid; }
        public int callingUserId() { return user; }
        public boolean hasPermission(String p) { return perms.contains(p); }
    }

    public static void main(String[] a) {
        Fake h = new Fake();
        InstallSourceLogic l = new InstallSourceLogic(h);
        h.parsed.add("com.example.store");
        h.rec("com.app.bystore", "com.example.store");
        h.rec("com.app.gone", "com.uninstalled.store");
        h.rec("com.app.pre", "pre-installed");
        h.rec("com.app.ota", "ota");
        h.rec("com.app.recovery", "recovery");
        h.rec("com.app.unknown", "unknown");
        h.rec("com.app.empty", "");
        h.rec("com.app.clone", "+installSource:com.example.store+com.orig");
        h.rec("com.app.clone2", "+installSource:com.example.store");
        h.rec("com.oh.store", "pre-installed");
        h.rec("com.app.byoh", "com.oh.store");
        h.json.put("com.app.nofield", "{}");
        h.json.put("com.app.bad", "BAD");
        h.parsed.add("com.app.own");
        // agreement between the two answers, case by case
        String[][] cases = {
            {"com.app.bystore", "com.example.store"}, {"com.app.gone", null}, {"com.app.pre", null},
            {"com.app.ota", null}, {"com.app.recovery", null}, {"com.app.unknown", null}, {"com.app.empty", null},
            {"com.app.clone", "com.example.store"}, {"com.app.clone2", "com.example.store"},
            {"com.app.byoh", "com.oh.store"}, {"com.app.nofield", null}, {"com.app.bad", null}, {"com.app.own", null}};
        for (String[] c : cases) {
            eq(l.installerPackageName(c[0]), c[1], "getInstallerPackageName(" + c[0] + ")");
            InstallSourceLogic.Facts f = l.installSourceInfo(c[0], 0);
            check(f != null, "getInstallSourceInfo(" + c[0] + ") is not null for an installed package");
            eq(facts(f), c[1] + "|null|" + c[1] + "|null|0", "getInstallSourceInfo(" + c[0] + "): installer as initiating and installing, nothing invented");
            eq(f.installingPackageName, l.installerPackageName(c[0]), "both answers name the same installer (" + c[0] + ")");
        }
        // unknown packages
        eq(thrown(() -> l.installerPackageName("com.none")), "IllegalArgumentException: Unknown package: com.none", "getInstallerPackageName unknown package");
        eq(facts(l.installSourceInfo("com.none", 0)), "null", "getInstallSourceInfo unknown package: null (NameNotFoundException at the client)");
        eq(thrown(() -> l.installerPackageName(null)), "IllegalArgumentException: Unknown package: null", "null name: unknown package");
        eq(facts(l.installSourceInfo(null, 0)), "null", "getInstallSourceInfo(null): null");
        eq(facts(l.installSourceInfo("", 0)), "null", "getInstallSourceInfo(\"\"): null");
        // normalise
        eq(InstallSourceLogic.normalise("+installSource:+x"), null, "clone record with an empty caller: no installer");
        for (String m : new String[] {"pre-installed", "ota", "recovery", "unknown", "", null})
            eq(InstallSourceLogic.normalise(m), null, "marker " + m + ": no installer");
        h.looked.clear();
        l.installSourceInfo(null, 0); l.installSourceInfo("", 0);
        try { l.installerPackageName(null); } catch (IllegalArgumentException e) { }
        eq(h.looked, List.of(), "a null or empty name is never looked up");
        h.parsed.add("com.android.vending");
        eq(l.installerPackageName("com.app.empty") + "/" + l.installerPackageName("com.app.pre"), "null/null", "nothing recorded: no store reported even when one is installed");
        h.parsed.remove("com.android.vending");
        for (String[] c : cases) check(!"com.android.vending".equals(l.installerPackageName(c[0])), "no invented store for " + c[0]);
        // cross user
        eq(thrown(() -> l.installSourceInfo("com.app.pre", -1)), "IllegalArgumentException: Invalid userId -1", "negative user");
        eq(thrown(() -> l.installSourceInfo("com.none", 10)),
           "SecurityException: getInstallSourceInfo: UID 10123 requires android.permission.INTERACT_ACROSS_USERS_FULL or android.permission.INTERACT_ACROSS_USERS to access user 10.",
           "other user without permission: checked before the package lookup");
        h.perms.add("android.permission.INTERACT_ACROSS_USERS");
        eq(thrown(() -> facts(l.installSourceInfo("com.app.pre", 10))), "returned " + facts(l.installSourceInfo("com.app.pre", 0)), "INTERACT_ACROSS_USERS suffices (requireFullPermission=false)");
        h.perms.clear(); h.uid = 1000;
        eq(thrown(() -> facts(l.installSourceInfo("com.app.pre", 10))), "returned null|null|null|null|0", "system uid passes");
        h.uid = 0;
        eq(thrown(() -> facts(l.installSourceInfo("com.app.pre", 10))), "returned null|null|null|null|0", "root uid passes");
        h.uid = 1001000;
        check(thrown(() -> l.installSourceInfo("com.app.pre", 10)).startsWith("SecurityException: getInstallSourceInfo: UID 1001000 requires"), "the system appId in another user is not exempt (exact uid, as isSystemOrRoot)");
        h.uid = 10123;
        eq(thrown(() -> facts(l.installSourceInfo("com.app.own", 0))), "returned null|null|null|null|0", "own package, own user, no permission: no cross-user check");
        eq(thrown(() -> l.installSourceInfo("com.app.bystore", 0).installingPackageName), "returned com.example.store", "own user: the installer, no exception");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

GUARDS = {
    # R-ADP-106: the user checks (UserQueryPolicy) come first, as ComputerEngine's; then the name guard
    'getPackageInfo': r'public PackageInfo getPackageInfo\(String packageName, long flags, int userId\) \{(?:\s*//[^\n]*)*\s*if \(!sUsers\.admitPackageQuery\(flags, userId, "[^"]+"\)\) \{[^}]*\}\s*if \(noPackageName\(packageName\)\) \{[^}]*return null;\s*\}',
    'getApplicationInfo': r'public ApplicationInfo getApplicationInfo\(String packageName, long flags, int userId\) \{(?:\s*//[^\n]*)*\s*if \(!sUsers\.admitPackageQuery\(flags, userId, "[^"]+"\)\) \{[^}]*\}\s*if \(noPackageName\(packageName\)\) \{[^}]*return null;\s*\}',
    'getPackageUid': r'public int getPackageUid\(String packageName, long flags, int userId\) \{(?:\s*//[^\n]*)*\s*if \(!sUsers\.admitPackageQuery\(flags, userId, "[^"]+"\)\) \{[^}]*\}\s*if \(noPackageName\(packageName\)\) \{[^}]*return android\.os\.Process\.INVALID_UID;\s*\}',
    'checkPermission': r'public int checkPermission\(String permName, String pkgName, int userId\) \{\s*if \(noPackageName\(pkgName\)\) \{[^}]*return android\.content\.pm\.PackageManager\.PERMISSION_DENIED;\s*\}',
    'ohApplicationInfoJson': r'static String ohApplicationInfoJson\(String packageName\) \{\s*if \(noPackageName\(packageName\)\) return null;',
}
AUDITS = [
    ('noPackageName: null or empty', r'static boolean noPackageName\(String packageName\) \{\s*return packageName == null \|\| packageName\.isEmpty\(\);'),
    ('getInstallerPackageName through InstallSourceLogic', r'public java\.lang\.String getInstallerPackageName\(java\.lang\.String arg0\) throws android\.os\.RemoteException \{\s*String installer = sInstallSource\.installerPackageName\(arg0\);'),
    ('getInstallSourceInfo through InstallSourceLogic, null kept, facts copied', r'InstallSourceLogic\.Facts f = sInstallSource\.installSourceInfo\(arg0, sUsers\.canonicalUserId\(arg1\)\);\s*if \(f == null\) \{[^}]*return null;\s*\}.*return new android\.content\.pm\.InstallSourceInfo\(f\.initiatingPackageName, null /\* initiatingPackageSigningInfo \*/,\s*f\.originatingPackageName, f\.installingPackageName, f\.updateOwnerPackageName, f\.packageSource\);'),
    ('no stub left', None),
    ('host: OH JSON as is', r'public String ohApplicationInfoJson\(String packageName\) \{\s*return PackageManagerAdapter\.ohApplicationInfoJson\(packageName\);\s*\}'),
    ('host: parsed package = resolver', r'public boolean parsedPackage\(String packageName\) \{\s*return AndroidPackageResolver\.canResolve\(packageName\);\s*\}'),
    ('host: installSource field, unparsable throws', r'public String installSourceField\(String json\) \{\s*try \{\s*org\.json\.JSONObject app = new org\.json\.JSONObject\(json\)\.optJSONObject\("applicationInfo"\);\s*return app == null \? "" : app\.optString\("installSource", ""\);\s*\} catch \(org\.json\.JSONException e\) \{\s*throw new IllegalArgumentException\(e\);'),
    ('host: calling uid', r'public int callingUid\(\) \{\s*return android\.os\.Binder\.getCallingUid\(\);\s*\}'),
    ('host: own user', r'public int callingUserId\(\) \{\s*return android\.os\.UserHandle\.myUserId\(\);\s*\}'),
    ('host: permission check', r'public boolean hasPermission\(String permission\) \{\s*android\.app\.Application app = android\.app\.ActivityThread\.currentApplication\(\);\s*return app != null && app\.checkCallingOrSelfPermission\(permission\)\s*== android\.content\.pm\.PackageManager\.PERMISSION_GRANTED;\s*\}'),
]


def audit(root):
    out = []
    src = (root / PMA).read_text()
    for name, pat in GUARDS.items():
        if not re.search(pat, src, re.S):
            out.append('FAIL audit guard %s' % name)
    for what, pat in AUDITS:
        if pat is None:
            if re.search(r'logStub\("getInstallSourceInfo"', src) or 'installSourceOf(' in src:
                out.append('FAIL audit %s' % what)
            continue
        if not re.search(pat, src, re.S):
            out.append('FAIL audit %s' % what)
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/packagemanager').mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/packagemanager/InstallSourceLogic.java')
        (td / 'adapter/packagemanager/InstallSourceHostTest.java').write_text(TEST)
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls'), str(td / 'adapter/packagemanager/InstallSourceLogic.java'),
                            str(td / 'adapter/packagemanager/InstallSourceHostTest.java')], capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.packagemanager.InstallSourceHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('clone record kept whole', LOGIC, '        if (src.startsWith(clonePrefix)) {', '        if (false) {'),
    ('pre-installed taken as an installer', LOGIC, ' || "pre-installed".equals(src)', ''),
    ('ota taken as an installer', LOGIC, ' || "ota".equals(src)', ''),
    ('uninstalled installer reported', LOGIC, '        return installer != null && packageKnown(installer) ? installer : null;', '        return installer;'),
    ('unknown package: installer null instead of IAE', LOGIC, '            throw new IllegalArgumentException("Unknown package: " + packageName);', '            return null;'),
    ('unknown package: info not null', LOGIC, '        if (src == null) return null;\n        String installer', '        if (src == null) src = new String[] {null};\n        String installer'),
    ('null name looked up', LOGIC, '        if (packageName == null || packageName.isEmpty()) return null;\n        String raw', '        String raw'),
    ('initiating dropped', LOGIC, '        return new Facts(installer, null, installer, null, PACKAGE_SOURCE_UNSPECIFIED);', '        return new Facts(null, null, installer, null, PACKAGE_SOURCE_UNSPECIFIED);'),
    ('invented store', LOGIC, '        if (src == null || src.isEmpty()) return null;\n        final String clonePrefix', '        if (src == null || src.isEmpty()) return "com.android.vending";\n        final String clonePrefix'),
    ('cross-user check after lookup', LOGIC, '        enforceCrossUserPermission(userId, "getInstallSourceInfo");\n        String[] src = installSource(packageName);\n        if (src == null) return null;', '        String[] src = installSource(packageName);\n        if (src == null) return null;\n        enforceCrossUserPermission(userId, "getInstallSourceInfo");'),
    ('cross-user needs FULL', LOGIC, ' || host.hasPermission(INTERACT_ACROSS_USERS)) return;', ') return;'),
    ('negative user accepted', LOGIC, '        if (userId < 0) {\n            throw new IllegalArgumentException("Invalid userId " + userId);\n        }', ''),
    ('pma: guard dropped (getPackageInfo)', PMA, '''        if (noPackageName(packageName)) {
            logBridged("getPackageInfo", "null/empty name -> null (AOSP: unknown package)");
            return null;
        }
''', ''),
    ('pma: guard dropped (getPackageUid)', PMA, '''        if (noPackageName(packageName)) {
            logBridged("getPackageUid", "null/empty name -> -1 (AOSP: Process.INVALID_UID)");
            return android.os.Process.INVALID_UID;
        }
''', ''),
    ('pma: null only, empty passes', PMA, '        return packageName == null || packageName.isEmpty();', '        return packageName == null;'),
    ('pma: info not from the logic', PMA, '        String installer = sInstallSource.installerPackageName(arg0);', '        String installer = null;'),
    ('recovery marker', LOGIC, ' || "recovery".equals(src)', ''),
    ('unknown marker', LOGIC, '"unknown".equals(src) || ', ''),
    ('info skips visibility', LOGIC, 'String installer = visibleInstaller(src[0]);\n        // the', 'String installer = src[0];\n        // the'),
    ('no same-user shortcut', LOGIC, '        if (userId == host.callingUserId()) return;\n', ''),
    ('IAE text', LOGIC, '"Unknown package: " + packageName', '"Unknown package " + packageName'),
    ('SE text no dot', LOGIC, '+ " to access user " + userId + ".");', '+ " to access user " + userId);'),
    ('clone takes original', LOGIC, 'if (plus >= 0) src = src.substring(0, plus);', 'if (plus >= 0) src = src.substring(plus + 1);'),
    ('system uid not exempt', LOGIC, 'if (callingUid == SYSTEM_UID || callingUid == ROOT_UID) return;', 'if (callingUid == ROOT_UID) return;'),
    ('appId instead of exact uid', LOGIC, 'if (callingUid == SYSTEM_UID || callingUid == ROOT_UID) return;', 'if (callingUid % 100000 == SYSTEM_UID || callingUid == ROOT_UID) return;'),
    ('parsed-only package unknown (own package IAE)', LOGIC, '            return host.parsedPackage(packageName) ? "" : null;', '            return null;'),
    ('packageKnown always true', LOGIC, '        if (packageName == null || packageName.isEmpty()) return false;\n        if (host.parsedPackage(packageName)) return true;', '        if (true) return true;'),
    ('unreadable JSON -> unknown', LOGIC, '        } catch (RuntimeException e) {\n            return "";', '        } catch (RuntimeException e) {\n            return null;'),
    ('OH-only installer not known', LOGIC, '        String json = host.ohApplicationInfoJson(packageName);\n        return json != null && !json.isEmpty();', '        return false;'),
    ('host: hasPermission always true', PMA, '            return app != null && app.checkCallingOrSelfPermission(permission)', '            return true || app != null && app.checkCallingOrSelfPermission(permission)'),
    ('host: calling user from the binder', PMA, '            return android.os.UserHandle.myUserId();', '            return android.os.UserHandle.getCallingUserId();'),
    ('host: parsed package always false', PMA, '            return AndroidPackageResolver.canResolve(packageName);\n        }\n\n        @Override\n        public String installSourceField', '            return false;\n        }\n\n        @Override\n        public String installSourceField'),
    ('pma: signing info invented', PMA, 'f.initiatingPackageName, null /* initiatingPackageSigningInfo */,', 'f.initiatingPackageName, new android.content.pm.SigningInfo() /* initiatingPackageSigningInfo */,'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_install_source_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_n = len(GUARDS) + len(AUDITS)
    audit_fails = sum(1 for f in fails if f.startswith('FAIL audit'))
    print('passed=%d failed=%d' % (passed + audit_n - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, PMA):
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
    print('host_install_source_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
