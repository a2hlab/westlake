#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host behavioral & single-gate mutation tests for PR-G2 (GMS redacted dataDir placeholder for Conscrypt TLS).

Compiles and runs the real PackageManagerAdapter.redactForeignApplicationDataDirs + real GmsPackageTrust.signedCore
+ real BmsInstallationIdentity against both:
  - real dormant GmsD2Feature.java (proves zero behavior change under D2 dormancy), and
  - D2-enabled GmsD2Feature fixture (proves placeholder applies ONLY to cryptographically verified GMS Core,
    never discloses real dataDir paths, and fails closed to null on spoofing, other packages, or catalogue errors).

Run:
  python3 tool/tests/host_p27_gms_conscrypt_datadir_g2_test.py
  python3 tool/tests/host_p27_gms_conscrypt_datadir_g2_test.py --selftest-mutations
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

PMA = 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'
TRUST = 'src/framework/app-bridge/package-manager/java/GmsPackageTrust.java'
IDENT = 'src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java'
D2FEAT = 'src/framework/app-bridge/core/java/GmsD2Feature.java'

MUTANTS = [
    ('M01_g2_drop_d2_gate', PMA,
     '        if (d2 && "com.google.android.gms".equals(info.packageName)) {',
     '        if ("com.google.android.gms".equals(info.packageName)) {'),
    ('M02_g2_drop_pkg_check', PMA,
     '        if (d2 && "com.google.android.gms".equals(info.packageName)) {\n'
     '            try {\n'
     '                verifiedGmsCore = GmsPackageTrust.signedCore("com.google.android.gms", info.uid, m403);',
     '        if (d2) {\n'
     '            try {\n'
     '                verifiedGmsCore = GmsPackageTrust.signedCore(info.packageName, info.uid, m403);'),
    ('M03_g2_drop_signed_core', PMA,
     '                verifiedGmsCore = GmsPackageTrust.signedCore("com.google.android.gms", info.uid, m403);',
     '                verifiedGmsCore = true;'),
    ('M04_g2_leak_real_datadir', PMA,
     '            view.dataDir = placeholder;',
     '            view.dataDir = info.dataDir;'),
    ('M05_g2_drop_ce_placeholder', PMA,
     '            view.credentialProtectedDataDir = placeholder;',
     '            view.credentialProtectedDataDir = null;'),
    ('M06_g2_drop_de_placeholder', PMA,
     '            view.deviceProtectedDataDir = placeholder;',
     '            view.deviceProtectedDataDir = null;'),
    ('M07_g2_drop_runtime_catch', PMA,
     '            } catch (RuntimeException | LinkageError unavailable) {\n'
     '                verifiedGmsCore = false;\n'
     '            }',
     '            } catch (IllegalArgumentException | LinkageError unavailable) {\n'
     '                verifiedGmsCore = false;\n'
     '            }'),
    ('M08_g2_drop_linkage_catch', PMA,
     '            } catch (RuntimeException | LinkageError unavailable) {',
     '            } catch (RuntimeException unavailable) {'),
    ('M09_g2_signedcore_resamples_m403', PMA,
     '                verifiedGmsCore = GmsPackageTrust.signedCore("com.google.android.gms", info.uid, m403);',
     '                verifiedGmsCore = GmsPackageTrust.signedCore("com.google.android.gms", info.uid);'),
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
    'android/os/Binder.java': 'package android.os; public class Binder { public static int getCallingUid() { return 10100; } public static int getCallingPid() { return 1000; } }',
    'android/os/Process.java': 'package android.os; public class Process { public static int myUid() { return 10100; } public static int myPid() { return 1000; } }',
    'android/content/pm/ApplicationInfo.java': '''package android.content.pm;
public class ApplicationInfo {
    public int uid;
    public String packageName;
    public String dataDir;
    public String credentialProtectedDataDir;
    public String deviceProtectedDataDir;
    public ApplicationInfo() {}
    public ApplicationInfo(ApplicationInfo o) {
        this.uid = o.uid;
        this.packageName = o.packageName;
        this.dataDir = o.dataDir;
        this.credentialProtectedDataDir = o.credentialProtectedDataDir;
        this.deviceProtectedDataDir = o.deviceProtectedDataDir;
    }
}
''',
    'adapter/core/GmsM403Flags.java': 'package adapter.core; public class GmsM403Flags { public static boolean anyOn = true; public static boolean visibility() { return false; } public static boolean anyEnabled() { return anyOn; } }',
    'adapter/core/GmsM403Runtime.java': 'package adapter.core; public class GmsM403Runtime { public static adapter.packagemanager.BmsInstallationIdentity principal() { return null; } }',
    'adapter/activity/D2OperationPermission.java': 'package adapter.activity; public class D2OperationPermission { public static boolean hasOperationScope() { return false; } public static String authenticatedPackage() { return null; } }',
    'adapter/packagemanager/GmsBmsCatalogue.java': '''package adapter.packagemanager;
import java.util.LinkedHashMap;
import java.util.Map;
final class GmsBmsCatalogue {
    static final class Entry {
        final BmsInstallationIdentity identity;
        final boolean enabled;
        final String fingerprint;
        Entry(BmsInstallationIdentity i, boolean e, String f) {
            this.identity = i; this.enabled = e; this.fingerprint = f;
        }
    }
    static final Map<String, Entry> rows = new LinkedHashMap<>();
    static volatile boolean throwOnCurrent = false;
    static volatile boolean throwLinkageOnCurrent = false;
    static GmsBmsCatalogue current() {
        return current(adapter.core.GmsM403Flags.anyEnabled());
    }
    static GmsBmsCatalogue current(boolean m403Enabled) {
        if (throwOnCurrent) throw new IllegalStateException("catalogue offline");
        if (throwLinkageOnCurrent) throw new UnsatisfiedLinkError("jni offline");
        if (!m403Enabled) throw new IllegalStateException("M4-03 disabled");
        return new GmsBmsCatalogue();
    }
    Entry get(String name) { return rows.get(name); }
}
''',
}

DRIVER_DORMANT = r'''
package adapter.packagemanager;
import android.content.pm.ApplicationInfo;

public final class G2DormantDriver {
    private static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    private static int passed = 0, failed = 0;

    private static void check(boolean cond, String msg) {
        if (cond) passed++; else { failed++; System.out.println("FAIL: " + msg); }
    }

    public static void main(String[] args) {
        try {
            GmsBmsCatalogue.rows.clear();
            GmsBmsCatalogue.throwOnCurrent = false;
            BmsInstallationIdentity gmsId = new BmsInstallationIdentity("com.google.android.gms", 10200, 1000L, 2000L, "/data/app/gms.apk", "test-signer");
            GmsBmsCatalogue.rows.put("com.google.android.gms", new GmsBmsCatalogue.Entry(gmsId, true, GMS_PIN));

            ApplicationInfo gms = new ApplicationInfo();
            gms.packageName = "com.google.android.gms";
            gms.uid = 10200;
            gms.dataDir = "/data/user/0/com.google.android.gms";
            gms.credentialProtectedDataDir = "/data/user/0/com.google.android.gms";
            gms.deviceProtectedDataDir = "/data/user_de/0/com.google.android.gms";

            // Real dormant GmsD2Feature.enabled() == false -> MUST redact all 3 to null (zero behavior change)
            check(!adapter.core.GmsD2Feature.enabled(), "dormant GmsD2Feature is false");
            ApplicationInfo out = PmRedactSlice.redactForeign(gms, 10100);
            check(out != null && out != gms, "dormant returns copy");
            check(out.dataDir == null && out.credentialProtectedDataDir == null && out.deviceProtectedDataDir == null,
                    "dormant redacts even verified GMS Core to null");
        } catch (RuntimeException unexpected) {
            failed++;
            System.out.println("FAIL (unexpected RuntimeException): " + unexpected);
        }
        System.out.println("G2_SUMMARY mode=dormant passed=" + passed + " failed=" + failed);
        if (failed != 0) System.exit(1);
    }
}
'''

DRIVER_ENABLED = r'''
package adapter.packagemanager;
import android.content.pm.ApplicationInfo;

public final class G2EnabledDriver {
    private static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    private static final String VENDING_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    private static final String PLACEHOLDER = "/nonexistent/redacted/com.google.android.gms";
    private static int passed = 0, failed = 0;

    private static void check(boolean cond, String msg) {
        if (cond) passed++; else { failed++; System.out.println("FAIL: " + msg); }
    }

    private static ApplicationInfo mk(String pkg, int uid) {
        ApplicationInfo a = new ApplicationInfo();
        a.packageName = pkg;
        a.uid = uid;
        a.dataDir = "/data/user/0/" + pkg;
        a.credentialProtectedDataDir = "/data/user/0/" + pkg;
        a.deviceProtectedDataDir = "/data/user_de/0/" + pkg;
        return a;
    }

    public static void main(String[] args) {
        try {
            GmsBmsCatalogue.rows.clear();
            GmsBmsCatalogue.throwOnCurrent = false;
            BmsInstallationIdentity gmsId = new BmsInstallationIdentity("com.google.android.gms", 10200, 1000L, 2000L, "/data/app/gms.apk", "test-signer");
            BmsInstallationIdentity vendId = new BmsInstallationIdentity("com.android.vending", 10201, 1000L, 2000L, "/data/app/vending.apk", "test-signer");
            BmsInstallationIdentity otherId = new BmsInstallationIdentity("com.example.other", 10202, 1000L, 2000L, "/data/app/other.apk", "test-signer");
            GmsBmsCatalogue.rows.put("com.google.android.gms", new GmsBmsCatalogue.Entry(gmsId, true, GMS_PIN));
            GmsBmsCatalogue.rows.put("com.android.vending", new GmsBmsCatalogue.Entry(vendId, true, VENDING_PIN));
            GmsBmsCatalogue.rows.put("com.example.other", new GmsBmsCatalogue.Entry(otherId, true, "deadbeef"));

            // 1. Verified GMS Core -> non-existent placeholder, never real path
            ApplicationInfo gms = mk("com.google.android.gms", 10200);
            ApplicationInfo gmsOut = PmRedactSlice.redactForeign(gms, 10100);
            check(gmsOut != null && gmsOut != gms, "verified GMS returns copy");
            check(PLACEHOLDER.equals(gmsOut.dataDir), "verified GMS dataDir placeholder");
            check(PLACEHOLDER.equals(gmsOut.credentialProtectedDataDir), "verified GMS CE placeholder");
            check(PLACEHOLDER.equals(gmsOut.deviceProtectedDataDir), "verified GMS DE placeholder");
            check(!gmsOut.dataDir.contains("/data/user/"), "verified GMS never exposes real path");

            // 2. Same UID -> unchanged
            ApplicationInfo own = mk("com.example.caller", 10100);
            check(PmRedactSlice.redactForeign(own, 10100) == own, "own uid untouched");
            check(PmRedactSlice.redactForeign(null, 10100) == null, "null info returns null");

            // 3. Other foreign packages (even cryptographically signed Vending!) -> all null
            ApplicationInfo vendOut = PmRedactSlice.redactForeign(mk("com.android.vending", 10201), 10100);
            check(vendOut.dataDir == null && vendOut.credentialProtectedDataDir == null && vendOut.deviceProtectedDataDir == null,
                    "signed vending stays redacted to null");
            ApplicationInfo otherOut = PmRedactSlice.redactForeign(mk("com.example.other", 10202), 10100);
            check(otherOut.dataDir == null && otherOut.credentialProtectedDataDir == null && otherOut.deviceProtectedDataDir == null,
                    "ordinary foreign app stays redacted to null");

            // 4. Spoofed GMS Core (wrong UID) -> all null
            ApplicationInfo spoofUid = PmRedactSlice.redactForeign(mk("com.google.android.gms", 10999), 10100);
            check(spoofUid.dataDir == null && spoofUid.credentialProtectedDataDir == null && spoofUid.deviceProtectedDataDir == null,
                    "spoofed GMS wrong UID stays null");

            // 5. Spoofed GMS Core (wrong signer fingerprint) -> all null
            GmsBmsCatalogue.rows.put("com.google.android.gms", new GmsBmsCatalogue.Entry(gmsId, true, "0000bad0000"));
            ApplicationInfo spoofSig = PmRedactSlice.redactForeign(mk("com.google.android.gms", 10200), 10100);
            check(spoofSig.dataDir == null && spoofSig.credentialProtectedDataDir == null && spoofSig.deviceProtectedDataDir == null,
                    "spoofed GMS wrong signer stays null");

            // 6. Disabled GMS Core -> all null
            GmsBmsCatalogue.rows.put("com.google.android.gms", new GmsBmsCatalogue.Entry(gmsId, false, GMS_PIN));
            ApplicationInfo disGms = PmRedactSlice.redactForeign(mk("com.google.android.gms", 10200), 10100);
            check(disGms.dataDir == null && disGms.credentialProtectedDataDir == null && disGms.deviceProtectedDataDir == null,
                    "disabled GMS stays null");

            // 7. Catalogue unavailable (RuntimeException & LinkageError) -> fail-closed to null (never throws)
            GmsBmsCatalogue.rows.put("com.google.android.gms", new GmsBmsCatalogue.Entry(gmsId, true, GMS_PIN));
            GmsBmsCatalogue.throwOnCurrent = true;
            ApplicationInfo errGms = PmRedactSlice.redactForeign(mk("com.google.android.gms", 10200), 10100);
            check(errGms.dataDir == null && errGms.credentialProtectedDataDir == null && errGms.deviceProtectedDataDir == null,
                    "catalogue RuntimeException fails closed to null");
            GmsBmsCatalogue.throwOnCurrent = false;
            GmsBmsCatalogue.throwLinkageOnCurrent = true;
            ApplicationInfo linkGms = PmRedactSlice.redactForeign(mk("com.google.android.gms", 10200), 10100);
            check(linkGms.dataDir == null && linkGms.credentialProtectedDataDir == null && linkGms.deviceProtectedDataDir == null,
                    "catalogue LinkageError fails closed to null");
            GmsBmsCatalogue.throwLinkageOnCurrent = false;
            // 8. Mid-call M4-03 flag flip after entry snapshot must not downgrade verified GMS placeholder to null
            adapter.core.GmsM403Flags.anyOn = false;
            try {
                ApplicationInfo midGms = PmRedactSlice.redactForeignWithM403(mk("com.google.android.gms", 10200), 10100, true, true);
                check(PLACEHOLDER.equals(midGms.dataDir), "R3 mid-call M4-03 revoke preserves snapshot placeholder");
            } finally {
                adapter.core.GmsM403Flags.anyOn = true;
            }
        } catch (RuntimeException | LinkageError unexpected) {
            failed++;
            System.out.println("FAIL (unexpected Throwable): " + unexpected);
        }
        System.out.println("G2_SUMMARY mode=enabled passed=" + passed + " failed=" + failed);
        if (failed != 0) System.exit(1);
    }
}
'''


def run_mode(sources, javac, java, mode):
    redact = extract_block(sources[PMA], '    private static ApplicationInfo redactForeignApplicationDataDirs(ApplicationInfo info, int callerUid, boolean d2, boolean m403)')
    slice_src = f'''package adapter.packagemanager;
import android.content.pm.ApplicationInfo;
public final class PmRedactSlice {{
    public static ApplicationInfo redactForeign(ApplicationInfo info, int callerUid) {{
        boolean d2 = adapter.core.GmsD2Feature.enabled();
        return redactForeignApplicationDataDirs(info, callerUid, d2, true);
    }}
    public static ApplicationInfo redactForeignWithM403(ApplicationInfo info, int callerUid, boolean d2, boolean m403) {{
        return redactForeignApplicationDataDirs(info, callerUid, d2, m403);
    }}
{redact}
}}
'''
    d2_src = sources[D2FEAT] if mode == 'dormant' else (
        'package adapter.core; public final class GmsD2Feature { public static boolean enabled() { return true; } }'
    )
    driver_cls = 'adapter.packagemanager.G2DormantDriver' if mode == 'dormant' else 'adapter.packagemanager.G2EnabledDriver'
    driver_rel = 'adapter/packagemanager/G2DormantDriver.java' if mode == 'dormant' else 'adapter/packagemanager/G2EnabledDriver.java'
    driver_src = DRIVER_DORMANT if mode == 'dormant' else DRIVER_ENABLED
    with tempfile.TemporaryDirectory(prefix=f'g2_{mode}_') as td:
        src_dir = Path(td) / 'src'
        cls_dir = Path(td) / 'cls'
        cls_dir.mkdir()
        all_files = dict(STUBS)
        all_files['adapter/core/GmsD2Feature.java'] = d2_src
        all_files['android/os/SystemProperties.java'] = (
            'package android.os; public final class SystemProperties {'
            ' public static boolean getBoolean(String k, boolean d) { String v = System.getProperty(k); return v == null ? d : Boolean.parseBoolean(v); } }\n')
        all_files['adapter/packagemanager/BmsInstallationIdentity.java'] = sources[IDENT]
        all_files['adapter/packagemanager/GmsPackageTrust.java'] = sources[TRUST]
        all_files['adapter/packagemanager/PmRedactSlice.java'] = slice_src
        all_files[driver_rel] = driver_src
        paths = []
        for rel, content in all_files.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
            paths.append(str(p))
        c = subprocess.run([javac, '-d', str(cls_dir)] + paths, capture_output=True, text=True)
        if c.returncode != 0:
            return 'NOCOMPILE', c.stderr[-800:]
        r = subprocess.run([java, '-cp', str(cls_dir), driver_cls], capture_output=True, text=True, timeout=30)
        out = (r.stdout + '\n' + r.stderr).strip()
        if r.returncode == 0 and 'failed=0' in out and 'G2_SUMMARY' in out:
            return 'PASS', out
        if r.returncode == 1 and 'G2_SUMMARY' in out:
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
    sources = {rel: (ROOT / rel).read_text(encoding='utf-8') for rel in (PMA, TRUST, IDENT, D2FEAT)}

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

    # Check all anchors sequentially on the main thread before parallel execution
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
