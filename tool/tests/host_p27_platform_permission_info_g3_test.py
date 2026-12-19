#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host behavioral & single-gate mutation tests for PR-G3 (PlatformPackage.permissionInfo + PermissionManagerAdapter.getPermissionInfo).

Compiles and runs the real PlatformPackage.permissionInfo and PermissionManagerAdapter.getPermissionInfo against both:
  - real dormant GmsD2Feature.java (proves zero behavior change under D2 dormancy), and
  - D2-enabled GmsD2Feature fixture (proves real AOSP platform PermissionInfo lookup, fresh copies,
    unmodifiable knownCerts, GET_META_DATA defensive copy, exact protectionLevel preservation, and null on unknown/null).

Run:
  python3 tool/tests/host_p27_platform_permission_info_g3_test.py
  python3 tool/tests/host_p27_platform_permission_info_g3_test.py --selftest-mutations
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index('--source-root') + 1]).resolve()

PLAT = 'src/framework/app-bridge/package-manager/java/PlatformPackage.java'
PERM = 'src/framework/app-bridge/package-manager/java/PermissionManagerAdapter.java'
D2FEAT = 'src/framework/app-bridge/core/java/GmsD2Feature.java'

MUTANTS = [
    ('M01_g3_drop_d2_gate', PERM,
     '        if (adapter.core.GmsD2Feature.enabled()\n'
     '                && permissionName != null && !permissionName.isEmpty()) {',
     '        if (permissionName != null && !permissionName.isEmpty()) {'),
    ('M02_g3_drop_platform_lookup', PERM,
     '            PermissionInfo platform = PlatformPackage.permissionInfo(permissionName, flags);',
     '            PermissionInfo platform = null;'),
    ('M03_g3_drop_meta_flag_check', PLAT,
     '        if ((flags & PackageManager.GET_META_DATA) != 0) {',
     '        if (true) {'),
    ('M04_g3_alias_meta_bundle', PLAT,
     '            pi.metaData = (meta == null || meta.isEmpty()) ? null : new android.os.Bundle(meta);',
     '            pi.metaData = (meta == null || meta.isEmpty()) ? null : meta;'),
    ('M05_g3_alias_known_certs', PLAT,
     '                : Collections.unmodifiableSet(new java.util.HashSet<>(certs));',
     '                : certs;'),
    ('M06_g3_wrong_package_name', PLAT,
     '        pi.packageName = "android";',
     '        pi.packageName = "";'),
    ('M07_g3_relax_protection_level', PLAT,
     '        pi.protectionLevel = perm.getProtectionLevel();',
     '        pi.protectionLevel = 0;'),
    ('M08_g3_drop_null_perm_check', PLAT,
     '        ParsedPermission perm = map.get(permissionName);\n        if (perm == null) return null;',
     '        ParsedPermission perm = map.get(permissionName);'),
    ('M09_g3_drop_runtime_catch', PERM,
     '            } catch (RuntimeException | LinkageError unavailable) {',
     '            } catch (IllegalArgumentException | LinkageError unavailable) {'),
    ('M10_g3_drop_linkage_catch', PERM,
     '            } catch (RuntimeException | LinkageError unavailable) {\n'
     '                AdapterLog.w(TAG, "getPermissionInfo(" + permissionName',
     '            } catch (RuntimeException unavailable) {\n'
     '                AdapterLog.w(TAG, "getPermissionInfo(" + permissionName'),
]


def extract_block(text, anchor):
    start = text.index(anchor)
    tok = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = tok.sub(lambda m: ' ' * len(m.group()), text)
    brace = clean.index('{', start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == '{':
            depth += 1
        elif clean[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError('unclosed block: ' + anchor)


def find_jdk():
    candidates = []
    if os.environ.get('JAVA_HOME'):
        candidates.append(Path(os.environ['JAVA_HOME']) / 'bin')
    for aosp in [
        os.environ.get('AOSP_ROOT', ''),
        '~/aosp',
        str(Path.home() / 'aosp'),
        str(Path.home() / 'aosp'),
    ]:
        if not aosp:
            continue
        p = Path(aosp) / 'prebuilts/jdk/jdk21'
        for host in ('darwin-arm64', 'linux-x86'):
            if (p / host / 'bin/javac').is_file():
                candidates.append(p / host / 'bin')
    for b in candidates:
        if (b / 'javac').is_file() and (b / 'java').is_file():
            return str(b / 'javac'), str(b / 'java')
    jc, jv = shutil.which('javac'), shutil.which('java')
    if jc and jv:
        return jc, jv
    hostreq.skip('no JDK (javac/java) found')


STUBS = {
    'android/os/Bundle.java': '''package android.os;
import java.util.HashMap;
import java.util.Map;
public class Bundle {
    public final Map<String, String> kv = new HashMap<>();
    public Bundle() {}
    public Bundle(Bundle o) { this.kv.putAll(o.kv); }
    public boolean isEmpty() { return kv.isEmpty(); }
    public void putString(String k, String v) { kv.put(k, v); }
    public String getString(String k) { return kv.get(k); }
}
''',
    'android/os/UserHandle.java': 'package android.os; public final class UserHandle { public static int myUserId() { return 0; } }',
    'android/util/DisplayMetrics.java': 'package android.util; public class DisplayMetrics {}',
    'android/content/pm/ApplicationInfo.java': 'package android.content.pm; public class ApplicationInfo {}',
    'android/content/pm/PackageInfo.java': 'package android.content.pm; public class PackageInfo { public ApplicationInfo applicationInfo; }',
    'android/content/pm/PackageManager.java': '''package android.content.pm;
public abstract class PackageManager {
    public static final int GET_ACTIVITIES = 1, GET_RECEIVERS = 2, GET_SERVICES = 4, GET_PROVIDERS = 8,
        GET_INSTRUMENTATION = 0x10, GET_SIGNATURES = 0x40, GET_META_DATA = 0x80, GET_PERMISSIONS = 0x1000,
        MATCH_DIRECT_BOOT_UNAWARE = 0x00040000, MATCH_DIRECT_BOOT_AWARE = 0x00080000,
        GET_SIGNING_CERTIFICATES = 0x08000000;
}
''',
    'android/content/pm/PermissionInfo.java': '''package android.content.pm;
import java.util.Collections;
import java.util.Set;
public class PermissionInfo {
    public String name, packageName, group, backgroundPermission;
    public int labelRes, icon, banner, logo, requestRes, protectionLevel, descriptionRes, flags;
    public CharSequence nonLocalizedLabel;
    public Set<String> knownCerts = Collections.emptySet();
    public android.os.Bundle metaData;
    public PermissionInfo(String bg) { this.backgroundPermission = bg; }
}
''',
    'android/content/pm/Signature.java': 'package android.content.pm; public class Signature {}',
    'android/content/pm/SigningDetails.java': '''package android.content.pm;
public class SigningDetails {
    public Signature[] getSignatures() { return null; }
    public Signature[] getPastSigningCertificates() { return null; }
    public boolean hasSignatures() { return false; }
    public boolean hasPastSigningCertificates() { return false; }
}
''',
    'android/content/pm/parsing/result/ParseInput.java': 'package android.content.pm.parsing.result; public interface ParseInput {}',
    'android/content/pm/parsing/result/ParseResult.java': 'package android.content.pm.parsing.result; public interface ParseResult<T> { boolean isSuccess(); T getResult(); String getErrorMessage(); }',
    'android/content/pm/parsing/result/ParseTypeImpl.java': 'package android.content.pm.parsing.result; public class ParseTypeImpl implements ParseInput { public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); } }',
    'adapter/core/AdapterLog.java': 'package adapter.core; public final class AdapterLog { public static void i(String t, String m){} public static void w(String t, String m){} public static void partial(String t, String m){} }',
    'adapter/packagemanager/AndroidPackageResolver.java': '''package adapter.packagemanager;
public final class AndroidPackageResolver {
    static final String FRAMEWORK_RES = "/system/framework/framework-res.apk";
    static boolean ioCause(Throwable t) { return true; }
    static void applyPlatformPaths(android.content.pm.ApplicationInfo a, String p) {}
    static byte[][] certBytes(android.content.pm.Signature[] s) { return null; }
}
''',
    'adapter/packagemanager/SigningLogic.java': 'package adapter.packagemanager; public final class SigningLogic { public static class Signing { public Signing(byte[][] a, byte[][] b){} } }',
    'adapter/packagemanager/NormalPermissionPolicy.java': 'package adapter.packagemanager; public final class NormalPermissionPolicy { static void mergeDefinition(java.util.Map<String,Integer> m, String n, int l) { m.put(n, l); } }',
    'com/android/internal/pm/parsing/IPackageCacher.java': 'package com.android.internal.pm.parsing; public interface IPackageCacher {}',
    'com/android/internal/pm/parsing/PackageParserException.java': 'package com.android.internal.pm.parsing; public class PackageParserException extends Exception {}',
    'com/android/internal/pm/parsing/PackageInfoCommonUtils.java': 'package com.android.internal.pm.parsing; public class PackageInfoCommonUtils { public static android.content.pm.PackageInfo generate(com.android.server.pm.pkg.AndroidPackage p, long f, int u) { return null; } }',
    'com/android/internal/pm/pkg/component/ParsedPermission.java': '''package com.android.internal.pm.pkg.component;
public interface ParsedPermission {
    String getName();
    int getProtectionLevel();
    String getBackgroundPermission();
    int getLabelRes();
    CharSequence getNonLocalizedLabel();
    int getIcon();
    int getBanner();
    int getLogo();
    String getGroup();
    int getRequestRes();
    int getDescriptionRes();
    int getFlags();
    java.util.Set<String> getKnownCerts();
    android.os.Bundle getMetaData();
}
''',
    'com/android/server/pm/pkg/AndroidPackage.java': '''package com.android.server.pm.pkg;
public interface AndroidPackage {
    android.content.pm.SigningDetails getSigningDetails();
    java.util.List<com.android.internal.pm.pkg.component.ParsedPermission> getPermissions();
    java.util.List<Object> getActivities();
}
''',
    'com/android/internal/pm/parsing/pkg/ParsedPackage.java': '''package com.android.internal.pm.parsing.pkg;
public interface ParsedPackage extends com.android.server.pm.pkg.AndroidPackage {
    ParsedPackage setSigningDetails(android.content.pm.SigningDetails d);
    Object hideAsFinal();
}
''',
    'com/android/internal/pm/pkg/parsing/ParsingPackageUtils.java': '''package com.android.internal.pm.pkg.parsing;
import android.content.pm.SigningDetails;
import android.content.pm.parsing.result.*;
public class ParsingPackageUtils {
    public static ParseResult<SigningDetails> getSigningDetails(ParseInput in, com.android.internal.pm.parsing.pkg.ParsedPackage pkg, boolean skip) {
        return new ParseResult<SigningDetails>() {
            public boolean isSuccess() { return false; }
            public SigningDetails getResult() { return null; }
            public String getErrorMessage() { return "unsigned"; }
        };
    }
}
''',
    'com/android/internal/pm/parsing/PackageParser2.java': '''package com.android.internal.pm.parsing;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import com.android.internal.pm.pkg.component.ParsedPermission;
import java.io.File;
import java.util.*;
public class PackageParser2 {
    public static boolean failParse = false;
    public static List<ParsedPermission> fixturePerms = new ArrayList<>();
    public PackageParser2(String[] s, android.util.DisplayMetrics d, IPackageCacher c, Callback cb) {}
    public ParsedPackage parsePackage(File f, int flags, boolean useCaches) throws PackageParserException {
        if (failParse) throw new PackageParserException();
        return new ParsedPackage() {
            public ParsedPackage setSigningDetails(android.content.pm.SigningDetails d) { return this; }
            public Object hideAsFinal() { return this; }
            public android.content.pm.SigningDetails getSigningDetails() { return new android.content.pm.SigningDetails(); }
            public List<ParsedPermission> getPermissions() { return fixturePerms; }
            public List<Object> getActivities() { return Collections.emptyList(); }
        };
    }
    public void close() {}
    public abstract static class Callback {
        public abstract boolean hasFeature(String feature);
        public abstract Set<String> getHiddenApiWhitelistedApps();
        public abstract Set<String> getInstallConstraintsAllowlist();
        public abstract boolean isChangeEnabled(long changeId, android.content.pm.ApplicationInfo appInfo);
    }
}
''',
}

DRIVER = r'''
package adapter.packagemanager;
import android.content.pm.PackageManager;
import android.content.pm.PermissionInfo;
import android.os.Bundle;
import com.android.internal.pm.parsing.PackageParser2;
import com.android.internal.pm.pkg.component.ParsedPermission;
import java.util.*;

public final class G3Driver {
    private static int passed = 0, failed = 0;

    private static void check(boolean cond, String msg) {
        if (cond) passed++; else { failed++; System.out.println("FAIL: " + msg); }
    }

    private static ParsedPermission mkPerm(String name, int level, String group, String bg, Set<String> certs, Bundle meta) {
        return new ParsedPermission() {
            public String getName() { return name; }
            public int getProtectionLevel() { return level; }
            public String getBackgroundPermission() { return bg; }
            public int getLabelRes() { return 101; }
            public CharSequence getNonLocalizedLabel() { return "lbl-" + name; }
            public int getIcon() { return 102; }
            public int getBanner() { return 103; }
            public int getLogo() { return 104; }
            public String getGroup() { return group; }
            public int getRequestRes() { return 105; }
            public int getDescriptionRes() { return 106; }
            public int getFlags() { return 7; }
            public Set<String> getKnownCerts() { return certs; }
            public Bundle getMetaData() { return meta; }
        };
    }

    public static void main(String[] args) {
        String mode = args[0];
        try {
            Bundle origMeta = new Bundle();
            origMeta.putString("k", "v1");
            Set<String> origCerts = new HashSet<>(Arrays.asList("certA"));
            PackageParser2.fixturePerms = Arrays.asList(
                mkPerm("android.permission.INTERNET", 0, "android.permission-group.NETWORK", null, origCerts, origMeta),
                mkPerm("android.permission.MANAGE_USERS", 2, null, "android.permission.BG", Collections.emptySet(), null)
            );
            PermMgrSlice pm = new PermMgrSlice();

            if ("dormant".equals(mode)) {
                check(!adapter.core.GmsD2Feature.enabled(), "dormant GmsD2Feature is false");
                check(pm.getPermissionInfo("android.permission.INTERNET", "com.android.vending", 0) == null,
                        "dormant getPermissionInfo returns null (zero behavior change)");
                check(pm.getPermissionInfo("android.permission.MANAGE_USERS", "com.android.vending", PackageManager.GET_META_DATA) == null,
                        "dormant signature getPermissionInfo returns null");
            } else {
                // First prove failParse returns null cleanly and does NOT cache empty map
                PackageParser2.failParse = true;
                check(pm.getPermissionInfo("android.permission.INTERNET", "p", 0) == null, "transient parse failure returns null");
                PackageParser2.failParse = false;

                // Normal platform permission without GET_META_DATA
                PermissionInfo pi = pm.getPermissionInfo("android.permission.INTERNET", "com.android.vending", 0);
                check(pi != null, "enabled returns INTERNET PermissionInfo");
                if (pi != null) {
                    check("android.permission.INTERNET".equals(pi.name), "name preserved");
                    check("android".equals(pi.packageName), "packageName is android");
                    check(pi.protectionLevel == 0, "normal protectionLevel preserved");
                    check("android.permission-group.NETWORK".equals(pi.group), "group preserved");
                    check(pi.metaData == null, "metaData omitted without GET_META_DATA");
                    check(pi.knownCerts.contains("certA"), "knownCerts preserved");
                    boolean certsImmutable = false;
                    try { pi.knownCerts.add("evil"); } catch (UnsupportedOperationException ok) { certsImmutable = true; }
                    check(certsImmutable && !origCerts.contains("evil"), "knownCerts is unmodifiable copy");
                }

                // With GET_META_DATA -> defensive copy
                PermissionInfo piMeta = pm.getPermissionInfo("android.permission.INTERNET", "com.android.vending", PackageManager.GET_META_DATA);
                check(piMeta != null && piMeta != pi, "fresh PermissionInfo copy on each call");
                check(piMeta != null && piMeta.metaData != null && piMeta.metaData != origMeta
                        && "v1".equals(piMeta.metaData.getString("k")), "metaData defensive copy populated");
                if (piMeta != null && piMeta.metaData != null) {
                    piMeta.metaData.putString("k", "mutated");
                    check("v1".equals(origMeta.getString("k")), "mutating returned metaData does not corrupt cached Bundle");
                }

                // Signature permission -> exact protectionLevel & backgroundPermission preserved
                PermissionInfo sig = pm.getPermissionInfo("android.permission.MANAGE_USERS", "com.android.vending", 0);
                check(sig != null && sig.protectionLevel == 2 && "android.permission.BG".equals(sig.backgroundPermission)
                        && "android".equals(sig.packageName), "signature permission protectionLevel & bg preserved");

                // Unknown / empty / null -> null (both via adapter and direct PlatformPackage)
                check(PlatformPackage.permissionInfo("com.example.UNKNOWN", 0) == null, "PlatformPackage direct unknown returns null");
                check(pm.getPermissionInfo("com.example.UNKNOWN", "p", 0) == null, "unknown permission returns null");
                check(pm.getPermissionInfo("", "p", 0) == null, "empty permission returns null");
                check(pm.getPermissionInfo(null, "p", 0) == null, "null permission returns null");

                // PlatformPackage throws RuntimeException / LinkageError -> caught & returns null (never crashes)
                PackageParser2.fixturePerms = Arrays.asList(
                    new ParsedPermission() {
                        public String getName() { return "android.permission.THROW_RT"; }
                        public int getProtectionLevel() { throw new IllegalStateException("boom rt"); }
                        public String getBackgroundPermission() { return null; }
                        public int getLabelRes() { return 0; }
                        public CharSequence getNonLocalizedLabel() { return null; }
                        public int getIcon() { return 0; }
                        public int getBanner() { return 0; }
                        public int getLogo() { return 0; }
                        public String getGroup() { return null; }
                        public int getRequestRes() { return 0; }
                        public int getDescriptionRes() { return 0; }
                        public int getFlags() { return 0; }
                        public Set<String> getKnownCerts() { return Collections.emptySet(); }
                        public Bundle getMetaData() { return null; }
                    },
                    new ParsedPermission() {
                        public String getName() { return "android.permission.THROW_LINK"; }
                        public int getProtectionLevel() { throw new NoSuchMethodError("boom link"); }
                        public String getBackgroundPermission() { return null; }
                        public int getLabelRes() { return 0; }
                        public CharSequence getNonLocalizedLabel() { return null; }
                        public int getIcon() { return 0; }
                        public int getBanner() { return 0; }
                        public int getLogo() { return 0; }
                        public String getGroup() { return null; }
                        public int getRequestRes() { return 0; }
                        public int getDescriptionRes() { return 0; }
                        public int getFlags() { return 0; }
                        public Set<String> getKnownCerts() { return Collections.emptySet(); }
                        public Bundle getMetaData() { return null; }
                    }
                );
                // Reset PlatformPackage cache via reflection for fault-injection check
                java.lang.reflect.Field fPerms = PlatformPackage.class.getDeclaredField("sPermissions");
                fPerms.setAccessible(true);
                fPerms.set(null, null);
                java.lang.reflect.Field fPkg = PlatformPackage.class.getDeclaredField("sPkg");
                fPkg.setAccessible(true);
                fPkg.set(null, null);
                check(pm.getPermissionInfo("android.permission.THROW_RT", "p", 0) == null,
                        "RuntimeException from platform lookup fails closed to null");
                check(pm.getPermissionInfo("android.permission.THROW_LINK", "p", 0) == null,
                        "LinkageError from platform lookup fails closed to null");
            }
        } catch (RuntimeException | LinkageError | ReflectiveOperationException unexpected) {
            failed++;
            System.out.println("FAIL (unexpected Throwable): " + unexpected);
        }
        System.out.println("G3_SUMMARY mode=" + mode + " passed=" + passed + " failed=" + failed);
        if (failed != 0) System.exit(1);
    }
}
'''


def run_mode(sources, javac, java, mode):
    get_perm = extract_block(sources[PERM], '    public PermissionInfo getPermissionInfo(')
    perm_slice = f'''package adapter.packagemanager;
import adapter.core.AdapterLog;
import android.content.pm.PermissionInfo;
public final class PermMgrSlice {{
    private static final String TAG = "PermMgrSlice";
    private void logHonest(String m) {{}}
{get_perm}
}}
'''
    d2_src = sources[D2FEAT] if mode == 'dormant' else (
        'package adapter.core; public final class GmsD2Feature { public static boolean enabled() { return true; } }'
    )
    with tempfile.TemporaryDirectory(prefix=f'g3_{mode}_') as td:
        src_dir = Path(td) / 'src'
        cls_dir = Path(td) / 'cls'
        cls_dir.mkdir()
        all_files = dict(STUBS)
        all_files['adapter/core/GmsD2Feature.java'] = d2_src
        all_files['android/os/SystemProperties.java'] = (
            'package android.os; public final class SystemProperties {'
            ' public static boolean getBoolean(String k, boolean d) { String v = System.getProperty(k); return v == null ? d : Boolean.parseBoolean(v); } }\n')
        all_files['adapter/packagemanager/PlatformPackage.java'] = sources[PLAT]
        all_files['adapter/packagemanager/PermMgrSlice.java'] = perm_slice
        all_files['adapter/packagemanager/G3Driver.java'] = DRIVER
        paths = []
        for rel, content in all_files.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
            paths.append(str(p))
        c = subprocess.run([javac, '-d', str(cls_dir)] + paths, capture_output=True, text=True)
        if c.returncode != 0:
            return 'NOCOMPILE', c.stderr[-800:]
        r = subprocess.run([java, '-cp', str(cls_dir), 'adapter.packagemanager.G3Driver', mode], capture_output=True, text=True, timeout=30)
        out = (r.stdout + '\n' + r.stderr).strip()
        if r.returncode == 0 and 'failed=0' in out and 'G3_SUMMARY' in out:
            return 'PASS', out
        if r.returncode == 1 and 'G3_SUMMARY' in out:
            return 'FAIL', out
        return 'ERROR', f'rc={r.returncode} {out[-600:]}'


def run_both(sources, javac, java):
    summaries = []
    for mode in ('dormant', 'enabled'):
        st, det = run_mode(sources, javac, java, mode)
        if st != 'PASS':
            return st, f'[{mode}] {det}'
        summaries.append(det.splitlines()[-1])
    return 'PASS', ' | '.join(summaries)


def main():
    selftest = '--selftest-mutations' in sys.argv
    sources = {rel: (ROOT / rel).read_text(encoding='utf-8') for rel in (PLAT, PERM, D2FEAT)}

    if mutanchors and mutanchors.only():
        for name, rel, old, _ in MUTANTS:
            mutanchors.check(name, sources[rel], old)
        mutanchors.done(len(MUTANTS))

    javac, java = find_jdk()
    status, detail = run_both(sources, javac, java)
    print(f'BASELINE: {status} ({detail})', flush=True)
    if status != 'PASS':
        print(detail, file=sys.stderr)
        sys.exit(1)

    if not selftest:
        sys.exit(0)

    checked_mutants = []
    for entry in MUTANTS:
        name, rel, old, new = entry
        ok = mutanchors.check(name, sources[rel], old) if mutanchors else (sources[rel].count(old) == 1)
        checked_mutants.append((entry, ok))

    def run_mutant(item):
        (name, rel, old, new), ok = item
        if not ok:
            return name, 'BADPAT', f'anchor count={sources[rel].count(old)}'
        mut = dict(sources)
        mut[rel] = sources[rel].replace(old, new, 1)
        st, det = run_both(mut, javac, java)
        if st == 'FAIL':
            first_fail = next((l for l in det.splitlines() if l.strip().startswith('FAIL') or '] FAIL' in l), det.splitlines()[-1])
            return name, 'KILLED', first_fail
        return name, st if st != 'PASS' else 'SURVIVED', det[-200:]

    killed = 0
    bad = 0
    for item in checked_mutants:
        name, verdict, info = run_mutant(item)
        print(f'  {verdict:<9} {name:<32} {info}', flush=True)
        if verdict == 'KILLED':
            killed += 1
        else:
            bad += 1
    print(f'MUTANTS: {killed}/{len(MUTANTS)} KILLED, bad={bad}', flush=True)
    sys.exit(0 if bad == 0 else 1)


if __name__ == '__main__':
    main()
