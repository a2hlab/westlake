#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the signature answers (R-ADP-071): adapter.packagemanager.SigningLogic (checkSignatures /
checkUidSignatures / hasSigningCertificate / hasUidSigningCertificate, AOSP 17 ComputerEngine + SigningDetails), the
resolver's signing() / ensureCertificates(), and the PackageManagerAdapter wiring.

1. Real APKs: test keys made here (openssl, throwaway, never stored), minimal APKs signed by the AOSP prebuilt
   apksigner -- k1, k1 again, k2, k1+k2 and k2+k1 (two signers), a v3 key rotation k1 -> k2 (apksigner rotate +
   --lineage), k3, and an unsigned one.  apksig's ApkVerifier (the library behind the device's ApkSignatureVerifier)
   gives each APK's signers and rotation lineage; SigningLogic must give AOSP's answers for every pair / certificate:
   MATCH / NO_MATCH / NEITHER_SIGNED / FIRST_NOT_SIGNED / SECOND_NOT_SIGNED / UNKNOWN_PACKAGE, the oldest-lineage
   fallback, past certificates in hasCertificate (raw X.509 and SHA-256), multi-signer rules, the uid forms, and the
   R-ADP-062 platform rule (an app with the platform's certificate is still NO_MATCH against "android"), and the uid
   cases (#111 review): self / platform / resolved answer from certificates, an unresolved uid is UNKNOWN_PACKAGE
   (never MATCH, not even against itself) with one [PARTIAL] line per process, and the platform rule wins over an
   unresolved uid.
2. Resolver slices (the real AndroidPackageResolver code against the PackageParser stand-in of
   host_resolver_query_flags_test, extended with signing details and PackageParserException): certificates collected
   once per parsed package, unknown -> null, unsigned -> UNSIGNED, the lineage passed through; a verifier rejection
   (PackageParserException without an I/O cause) not retried until invalidate drops it (one package / all), an I/O
   failure (PackageParserException with an IOException in its cause chain), an OutOfMemoryError or a runtime
   exception retried on the next call; signing("android") is PlatformPackage's (framework-res, AOSP's parser).
3. Source audits of the wiring that needs the framework (the four PackageManagerAdapter methods, the Host lines and
   the self uid, getPackageInfo through ensureCertificates, signing("android") through PlatformPackage).
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as a survivor).
Needs: a JDK (JAVA_HOME or the AOSP prebuilt), openssl, the AOSP apksigner.jar (AOSP_ROOT or ~/aosp).
Run: python3 tool/tests/host_signing_test.py [--selftest-mutations]
"""
import importlib.util
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/package-manager/java/SigningLogic.java'
PLAT = 'src/framework/app-bridge/package-manager/java/PlatformSignatures.java'
APR = 'src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java'
PMA = 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'
RQF = 'tool/tests/host_resolver_query_flags_test.py'
CEP = 'src/framework/app-bridge/package-manager/java/ComponentEnabledPolicy.java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'), str(Path.home() / 'aosp')):
        if p and (Path(p) / 'prebuilts/sdk/tools/linux/lib/apksigner.jar').exists():
            return Path(p)
    return None


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    a = aosp_root()
    plat = ('darwin-arm64' if platform.machine() == 'arm64' else 'darwin-x86') if sys.platform == 'darwin' else 'linux-x86'
    if a and (a / 'prebuilts/jdk/jdk21' / plat / 'bin/javac').exists():
        return a / 'prebuilts/jdk/jdk21' / plat / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


# ---------------------------------------------------------------- 1. real APKs
APK_DRIVER = r'''
package adapter.packagemanager;

import com.android.apksig.ApkVerifier;
import com.android.apksig.SigningCertificateLineage;
import java.io.File;
import java.io.FileInputStream;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.*;

public class SigningApkTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static byte[][] der(List<X509Certificate> cs) throws Exception {
        byte[][] out = new byte[cs.size()][];
        for (int i = 0; i < cs.size(); i++) out[i] = cs.get(i).getEncoded();
        return out;
    }
    /** What the device's collectCertificates gives SigningDetails: signers, and the lineage (oldest first) when rotated. */
    static SigningLogic.Signing load(File apk) {
        try {
            ApkVerifier.Result r = new ApkVerifier.Builder(apk).setMinCheckedPlatformVersion(28).setMaxCheckedPlatformVersion(33).build().verify();
            if (!r.isVerified()) return SigningLogic.Signing.UNSIGNED;
            SigningCertificateLineage lin = r.getSigningCertificateLineage();
            return new SigningLogic.Signing(der(r.getSignerCertificates()), lin != null && lin.size() > 1 ? der(lin.getCertificatesInLineage()) : null);
        } catch (Exception e) {
            return SigningLogic.Signing.UNSIGNED;   // no signature block at all
        }
    }
    static byte[] cert(File pem) throws Exception {
        try (FileInputStream in = new FileInputStream(pem)) {
            return CertificateFactory.getInstance("X.509").generateCertificate(in).getEncoded();
        }
    }
    public static void main(String[] a) throws Exception {
        File d = new File(a[0]);
        Map<String, SigningLogic.Signing> pkgs = new HashMap<>();
        for (String p : new String[] {"A", "B", "C", "M", "M2", "R", "K3", "U"}) pkgs.put("com.t." + p.toLowerCase(), load(new File(d, p + ".apk")));
        pkgs.put("android", pkgs.get("com.t.a"));   // the platform, with the same certificate as com.t.a (cf. the public test key)
        Map<Integer, String> uids = new HashMap<>();
        uids.put(10001, "com.t.a"); uids.put(10002, "com.t.r"); uids.put(10003, "com.t.u"); uids.put(1000, "android");
        uids.put(10050, "com.t.a");   // self: PackageManagerAdapter.packageNameForUid answers myUid with this package
        List<String> partials = new ArrayList<>();
        SigningLogic L = new SigningLogic(new SigningLogic.Host() {
            public SigningLogic.Signing signing(String p) { return pkgs.get(p); }
            public String[] packagesForUid(int u) { String p = uids.get(u); return p == null ? null : new String[] {p}; }
            public void partial(String m) { partials.add(m); }
        });
        byte[] c1 = cert(new File(d, "c1.pem")), c2 = cert(new File(d, "c2.pem")), c3 = cert(new File(d, "c3.pem"));
        // fixtures as the device would see them
        check(pkgs.get("com.t.r").past != null && pkgs.get("com.t.r").past.length == 2
              && Arrays.equals(pkgs.get("com.t.r").past[0], c1) && Arrays.equals(pkgs.get("com.t.r").signers[0], c2),
              "fixture: the rotated APK's signer is k2, its lineage k1 -> k2");
        check(pkgs.get("com.t.m").signers != null && pkgs.get("com.t.m").signers.length == 2, "fixture: the two-signer APK has 2 signers");
        check(pkgs.get("com.t.u").signers == null, "fixture: the unsigned APK has no signers");
        final int M = 0, NEITHER = 1, FIRST = -1, SECOND = -2, NO = -3, UNK = -4;
        eq(L.checkSignatures("com.t.a", "com.t.b"), M, "same key: MATCH");
        eq(L.checkSignatures("com.t.a", "com.t.c"), NO, "other key: NO_MATCH");
        eq(L.checkSignatures("com.t.a", "com.t.m"), NO, "one signer vs two: NO_MATCH (set sizes differ)");
        eq(L.checkSignatures("com.t.m", "com.t.m2"), M, "two signers in the other order: MATCH (sets)");
        eq(L.checkSignatures("com.t.r", "com.t.c"), M, "rotated (current k2) vs k2: MATCH");
        eq(L.checkSignatures("com.t.r", "com.t.a"), M, "rotated vs k1: MATCH by the oldest lineage signer (pre-rotation clients)");
        eq(L.checkSignatures("com.t.a", "com.t.r"), M, "k1 vs rotated: MATCH by the oldest lineage signer");
        eq(L.checkSignatures("com.t.r", "com.t.k3"), NO, "rotated vs k3: NO_MATCH");
        eq(L.checkSignatures("com.t.u", "com.t.a"), FIRST, "unsigned vs signed: FIRST_NOT_SIGNED");
        eq(L.checkSignatures("com.t.a", "com.t.u"), SECOND, "signed vs unsigned: SECOND_NOT_SIGNED");
        eq(L.checkSignatures("com.t.u", "com.t.u"), NEITHER, "unsigned vs unsigned: NEITHER_SIGNED");
        eq(L.checkSignatures("com.t.a", "com.none"), UNK, "unknown second package: UNKNOWN_PACKAGE");
        eq(L.checkSignatures("com.none", "com.t.u"), UNK, "unknown first package: UNKNOWN_PACKAGE (before signed-ness)");
        eq(L.checkSignatures(null, "com.t.a"), UNK, "null package: UNKNOWN_PACKAGE");
        // R-ADP-062: the platform rule first
        eq(L.checkSignatures("com.t.a", "android"), NO, "an app with the platform's certificate vs \"android\": NO_MATCH");
        eq(L.checkSignatures("android", "android"), M, "\"android\" vs itself: MATCH");
        eq(L.checkUidSignatures(10001, 1000), NO, "app uid with the platform's certificate vs the system uid: NO_MATCH");
        // hasSigningCertificate
        byte[] s1 = SigningLogic.sha256(c1), s2 = SigningLogic.sha256(c2);
        eq(L.hasSigningCertificate("com.t.a", c1, 0), true, "k1 app has k1 (raw X.509)");
        eq(L.hasSigningCertificate("com.t.a", s1, 1), true, "k1 app has sha256(k1)");
        eq(L.hasSigningCertificate("com.t.a", c2, 0), false, "k1 app does not have k2");
        eq(L.hasSigningCertificate("com.t.a", s1, 0), false, "a SHA-256 passed as raw X.509: no");
        eq(L.hasSigningCertificate("com.t.a", c1, 1), false, "raw X.509 passed as SHA-256: no");
        eq(L.hasSigningCertificate("com.t.a", c1, 2), false, "unknown input type: false");
        eq(L.hasSigningCertificate("com.t.r", c1, 0), true, "rotated has its past k1 (raw)");
        eq(L.hasSigningCertificate("com.t.r", s1, 1), true, "rotated has its past k1 (sha256)");
        eq(L.hasSigningCertificate("com.t.r", c2, 0), true, "rotated has its current k2");
        eq(L.hasSigningCertificate("com.t.r", s2, 1), true, "rotated has sha256(k2)");
        eq(L.hasSigningCertificate("com.t.r", c3, 0), false, "rotated does not have k3");
        eq(L.hasSigningCertificate("com.t.m", c1, 0), false, "two signers: no single certificate (rotation is single-signer only)");
        eq(L.hasSigningCertificate("com.t.u", c1, 0), false, "unsigned: false");
        eq(L.hasSigningCertificate("com.none", c1, 0), false, "unknown package: false");
        eq(L.hasSigningCertificate("com.t.a", null, 0), false, "null certificate: false");
        eq(L.hasSigningCertificate("android", c1, 0), true, "\"android\" has its own (real) certificate");
        // uid forms: self / platform / resolved
        eq(L.checkUidSignatures(10050, 10050), M, "self uid vs itself: MATCH");
        eq(L.checkUidSignatures(10050, 10001), M, "self uid vs a resolved uid with the same key: MATCH");
        eq(L.checkUidSignatures(10050, 10002), M, "self uid vs the rotated uid: MATCH (lineage)");
        eq(L.hasUidSigningCertificate(10050, c1, 0), true, "self uid has its certificate");
        eq(L.checkUidSignatures(1000, 1000), M, "system uid vs itself: MATCH");
        eq(L.checkUidSignatures(1000, 10099), NO, "system uid vs an unresolved uid: NO_MATCH (the platform rule first)");
        eq(L.checkUidSignatures(10099, 101000), NO, "an unresolved uid vs the system uid of user 1: NO_MATCH");
        eq(partials.size(), 0, "no [PARTIAL] while every uid asked about resolves (or the platform rule decides)");
        eq(L.checkUidSignatures(10001, 10002), M, "uid of k1 vs uid of rotated: MATCH (lineage)");
        eq(L.checkUidSignatures(10002, 10003), SECOND, "uid of rotated vs uid of unsigned: SECOND_NOT_SIGNED");
        eq(L.checkUidSignatures(10001, 10099), UNK, "a uid with no package: UNKNOWN_PACKAGE");
        eq(L.hasUidSigningCertificate(10002, c1, 0), true, "uid of rotated has k1");
        eq(L.hasUidSigningCertificate(10002, s2, 1), true, "uid of rotated has sha256(k2)");
        eq(L.hasUidSigningCertificate(10001, c2, 0), false, "uid of k1 does not have k2");
        eq(L.hasUidSigningCertificate(10099, c1, 0), false, "a uid with no package: false");
        // unresolved uid (#111 review: fail closed, AOSP's answer for a uid with no package)
        eq(L.checkUidSignatures(10099, 10099), UNK, "an unresolved uid vs itself: UNKNOWN_PACKAGE, never MATCH");
        eq(L.checkUidSignatures(10098, 10050), UNK, "an unresolved uid vs self: UNKNOWN_PACKAGE");
        eq(L.checkUidSignatures(10050, 10098), UNK, "self vs an unresolved uid: UNKNOWN_PACKAGE");
        eq(L.hasUidSigningCertificate(10098, c1, 0), false, "an unresolved uid has no certificate");
        eq(partials.size(), 1, "one [PARTIAL] line per process for unresolved uids (several asked)");
        check(!partials.isEmpty() && partials.get(0).contains("uid 10099") && partials.get(0).contains("never MATCH")
              && partials.get(0).contains("UNKNOWN_PACKAGE"), "the [PARTIAL] names the first uid and the answer");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


def make_fixtures(d, aosp, jb):
    """Throwaway keys and minimal APKs signed by the AOSP prebuilt apksigner (nothing is kept)."""
    signer = [str(jb / 'java'), '-jar', str(aosp / 'prebuilts/sdk/tools/linux/lib/apksigner.jar')]

    def run(argv):
        r = subprocess.run(argv, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('%s: %s %s' % (argv[0:4], r.stdout[-400:], r.stderr[-400:]))
    for k in ('1', '2', '3'):
        run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(d / ('k%s.pem' % k))])
        run(['openssl', 'req', '-new', '-x509', '-key', str(d / ('k%s.pem' % k)), '-subj', '/CN=adapter-test-key-%s' % k,
             '-days', '2', '-out', str(d / ('c%s.pem' % k))])
        run(['openssl', 'pkcs8', '-topk8', '-nocrypt', '-outform', 'DER', '-in', str(d / ('k%s.pem' % k)), '-out', str(d / ('k%s.pk8' % k))])
    mini = d / 'mini.apk'
    with zipfile.ZipFile(mini, 'w') as z:
        z.writestr('AndroidManifest.xml', b'not binary xml: --min-sdk-version is given')
        z.writestr('classes.dex', b'dex\n035\x00' + b'\x00' * 64)
    shutil.copy(mini, d / 'U.apk')

    def key(k):
        return ['--key', str(d / ('k%s.pk8' % k)), '--cert', str(d / ('c%s.pem' % k))]
    common = ['--min-sdk-version', '28']
    for name, keys in (('A', ['1']), ('B', ['1']), ('C', ['2']), ('K3', ['3'])):
        run(signer + ['sign'] + key(keys[0]) + common + ['--out', str(d / (name + '.apk')), str(mini)])
    # two signers (v1 / v2: v3 is single-signer)
    for name, (x, y) in (('M', ('1', '2')), ('M2', ('2', '1'))):
        run(signer + ['sign'] + key(x) + ['--next-signer'] + key(y) + common + ['--v3-signing-enabled', 'false', '--out', str(d / (name + '.apk')), str(mini)])
    # v3 rotation k1 -> k2
    run(signer + ['rotate', '--out', str(d / 'lineage'), '--old-signer'] + key('1') + ['--new-signer'] + key('2'))
    run(signer + ['sign'] + key('1') + ['--next-signer'] + key('2') + ['--lineage', str(d / 'lineage')] + common + ['--out', str(d / 'R.apk'), str(mini)])


def apk_part(root, td):
    aosp, jb = aosp_root(), jdk_bin()
    if aosp is None or shutil.which('openssl') is None:
        return ['FAIL apk part: needs the AOSP apksigner.jar (AOSP_ROOT) and openssl'], 0
    fx = td / 'fx'
    fx.mkdir()
    try:
        make_fixtures(fx, aosp, jb)
    except RuntimeError as e:
        return ['FAIL fixtures: %s' % e], 0
    pk = td / 'src/adapter/packagemanager'
    pk.mkdir(parents=True)
    for f in (LOGIC, PLAT):
        shutil.copy(root / f, pk / Path(f).name)
    (pk / 'SigningApkTest.java').write_text(APK_DRIVER)
    cp = str(aosp / 'prebuilts/sdk/tools/linux/lib/apksigner.jar')
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-cp', cp, '-d', str(td / 'acls')] + [str(x) for x in pk.glob('*.java')],
                       capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile (apk part):\n' + r.stderr[-2000:]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'acls') + os.pathsep + cp, 'adapter.packagemanager.SigningApkTest', str(fx)],
                       capture_output=True, text=True, timeout=180)
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    if r.returncode and not m:
        fails.append('FAIL apk driver rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-600:]))
    return fails, int(m.group(1)) if m else 0


# ---------------------------------------------------------------- 2. resolver slices
SLICES = [
    'static void invalidate(String pkgName)',
    'static void ensureCertificates(PackageParser.Package pkg, String pkgName)',
    'static boolean certsRejected(PackageParser.Package pkg)',
    'static boolean ioCause(Throwable t)',
    'public static SigningLogic.Signing signing(String pkgName)',
    'static SigningLogic.Signing signing(String pkgName,',
    'static byte[][] certBytes(android.content.pm.Signature[] sigs)',
]
FIELD = r'    private static final Set<PackageParser\.Package> sCertsFailed =\n[^\n]*\n'
PLATFORM_FIELDS = (r'    public static final String PLATFORM_PACKAGE = "[^"]+";\n',)
# signing("android") is answered by PlatformPackage (host_platform_parse_test); here a stand-in that records the call
PLATFORM_STUB = '''package adapter.packagemanager;
final class PlatformPackage {
    static int calls; static SigningLogic.Signing SIGNING;
    static SigningLogic.Signing signing() { calls++; return SIGNING; }
}
'''
# what invalidate() clears besides the harness's sParsed / sParseFailed
INVALIDATE_FIELDS = (
    '    static final java.util.concurrent.ConcurrentHashMap<String, String> sApkPathByPkg =\n'
    '            new java.util.concurrent.ConcurrentHashMap<>();\n'
    '    private static final java.util.HashMap<String, Long> sParsePackageEpochs =\n'
    '            new java.util.HashMap<>();\n'
    '    private static int sAdmittedReadsInFlight;\n'
)
SIGNATURE_STUB = '''package android.content.pm;
public class Signature {
    private final byte[] b;
    public Signature(byte[] b) { this.b = b.clone(); }
    public byte[] toByteArray() { return b.clone(); }
}
'''
PP_ADD = (
    ('    public static int parses = 0;\n',
     '    public static int parses = 0;\n'
     '    public static final java.util.Map<String, Integer> COLLECTS = new java.util.HashMap<>();\n'
     '    /** APK path -> {signers, past}; absent = unsigned (collectCertificates throws). */\n'
     '    public static final java.util.Map<String, Signature[][]> CERTS = new java.util.HashMap<>();\n'
     '    public static final class SigningDetails {\n'
     '        public final Signature[] signatures; public final Signature[] pastSigningCertificates;\n'
     '        public SigningDetails(Signature[] s, Signature[] p) { signatures = s; pastSigningCertificates = p; }\n'
     '        public boolean hasSignatures() { return signatures != null && signatures.length > 0; }\n'
     '        public boolean hasPastSigningCertificates() { return pastSigningCertificates != null && pastSigningCertificates.length > 0; }\n'
     '        public static final SigningDetails UNKNOWN = new SigningDetails(null, null);\n'
     '    }\n'
     '    public static class PackageParserException extends Exception {\n'
     '        public final int error;\n'
     '        public PackageParserException(int error, String m, Throwable t) { super(m, t); this.error = error; }\n'
     '    }\n'
     '    /** APK path -> what collectCertificates throws instead (a PackageParserException, Error or RuntimeException). */\n'
     '    public static final java.util.Map<String, Throwable> FAULTS = new java.util.HashMap<>();\n'
     '    public static void collectCertificates(Package pkg, boolean skipVerify) throws PackageParserException {\n'
     '        COLLECTS.merge(pkg.baseCodePath, 1, Integer::sum);\n'
     '        pkg.mSigningDetails = SigningDetails.UNKNOWN;   // as AOSP: reset first\n'
     '        Throwable f = FAULTS.get(pkg.baseCodePath);\n'
     '        if (f instanceof PackageParserException) throw (PackageParserException) f;\n'
     '        if (f instanceof RuntimeException) throw (RuntimeException) f;\n'
     '        if (f instanceof Error) throw (Error) f;\n'
     '        Signature[][] c = CERTS.get(pkg.baseCodePath);\n'
     '        // INSTALL_PARSE_FAILED_NO_CERTIFICATES, as ApkSignatureVerifier for an APK with no signature block\n'
     '        if (c == null) throw new PackageParserException(-103, "No APK Signature Scheme v2 signature in package " + pkg.baseCodePath, null);\n'
     '        pkg.mSigningDetails = new SigningDetails(c[0], c[1]);\n'
     '    }\n'),
    ('        parses++;\n        return p;\n', '        parses++;\n        p.baseCodePath = f.getPath();\n        return p;\n'),
    ('        public String staticSharedLibName;\n',
     '        public String staticSharedLibName;\n        public SigningDetails mSigningDetails = SigningDetails.UNKNOWN;\n'),
)
RES_DRIVER = r'''
package adapter.packagemanager;

import android.content.pm.PackageParser;
import android.content.pm.Signature;
import java.util.*;

public class SigningResolverTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static PackageParser.Package pkg(String name, String apk) {
        PackageParser.Package p = new PackageParser.Package();
        p.packageName = name; p.applicationInfo.packageName = name;
        PackageParser.FIXTURES.put(apk, p); AndroidPackageResolver.APK.put(name, apk);
        return p;
    }
    /** A failure that is not a verdict on the APK: UNSIGNED now, retried on the next call, signed once it goes away. */
    static void transientThenOk(String name, Throwable fault, Signature cert, String what) {
        String apk = "/data/app/" + name + ".apk";
        pkg(name, apk); PackageParser.CERTS.put(apk, new Signature[][] {{cert}, null});
        PackageParser.FAULTS.put(apk, fault);
        check(AndroidPackageResolver.signing(name) == SigningLogic.Signing.UNSIGNED, what + ": UNSIGNED meanwhile");
        AndroidPackageResolver.signing(name);
        eq(PackageParser.COLLECTS.get(apk), 2, what + ": retried on the next call");
        PackageParser.FAULTS.remove(apk);
        SigningLogic.Signing s = AndroidPackageResolver.signing(name);
        check(s != null && s.signers != null && s.signers.length == 1, what + ": signed once the failure is gone");
        AndroidPackageResolver.signing(name);
        eq(PackageParser.COLLECTS.get(apk), 3, what + ": then collected no more");
    }

    public static void main(String[] a) {
        Signature x = new Signature(new byte[] {1, 2, 3}), y = new Signature(new byte[] {4, 5, 6});
        pkg("com.s", "/data/app/s.apk"); PackageParser.CERTS.put("/data/app/s.apk", new Signature[][] {{x}, null});
        pkg("com.r", "/data/app/r.apk"); PackageParser.CERTS.put("/data/app/r.apk", new Signature[][] {{y}, {x, y}});
        pkg("com.u", "/data/app/u.apk");   // no certificates
        SigningLogic.Signing s = AndroidPackageResolver.signing("com.s");
        SigningLogic.Signing s2 = AndroidPackageResolver.signing("com.s");
        check(s != null && s.signers.length == 1 && Arrays.equals(s.signers[0], new byte[] {1, 2, 3}) && s.past == null,
              "signed: its signer, no lineage");
        eq(PackageParser.COLLECTS.get("/data/app/s.apk"), 1, "certificates collected once per parsed package (signing twice)");
        AndroidPackageResolver.ensureCertificates(AndroidPackageResolver.getParsedPackage("com.s"), "com.s");
        eq(PackageParser.COLLECTS.get("/data/app/s.apk"), 1, "... and not again through ensureCertificates (getPackageInfo's path)");
        SigningLogic.Signing r = AndroidPackageResolver.signing("com.r");
        check(r != null && r.past != null && r.past.length == 2 && Arrays.equals(r.past[0], new byte[] {1, 2, 3})
              && Arrays.equals(r.signers[0], new byte[] {4, 5, 6}), "rotated: current signer and the lineage (oldest first)");
        SigningLogic.Signing u = AndroidPackageResolver.signing("com.u");
        AndroidPackageResolver.signing("com.u");
        check(u == SigningLogic.Signing.UNSIGNED, "certificates cannot be collected: UNSIGNED (not unknown)");
        eq(PackageParser.COLLECTS.get("/data/app/u.apk"), 1, "a verifier rejection (no signature) is not retried");
        eq(AndroidPackageResolver.signing("com.none"), null, "no such package: null (unknown)");
        s.signers[0][0] = 9;
        check(AndroidPackageResolver.signing("com.s").signers[0][0] == 1, "the certificates handed out are copies");
        // #111 review: only a verdict on the APK is sticky
        transientThenOk("com.io", new PackageParser.PackageParserException(-103, "Failed to collect certificates",
                new java.io.IOException("EIO")), x, "an I/O error (PackageParserException, IOException cause)");
        transientThenOk("com.io2", new PackageParser.PackageParserException(-102, "unexpected",
                new IllegalStateException("wrap", new java.io.FileNotFoundException("gone"))), x,
                "an IOException deeper in the cause chain (UNEXPECTED_EXCEPTION)");
        transientThenOk("com.oom", new OutOfMemoryError("verify"), x, "an OutOfMemoryError");
        transientThenOk("com.rt", new IllegalStateException("zip closed"), x, "a runtime exception");
        PackageParser.PackageParserException bad = new PackageParser.PackageParserException(-103,
                "Failed to collect certificates using APK Signature Scheme v2", new SecurityException("digest mismatch"));
        pkg("com.bad", "/data/app/bad.apk"); PackageParser.CERTS.put("/data/app/bad.apk", new Signature[][] {{x}, null});
        PackageParser.FAULTS.put("/data/app/bad.apk", bad);
        AndroidPackageResolver.signing("com.bad"); AndroidPackageResolver.signing("com.bad");
        eq(PackageParser.COLLECTS.get("/data/app/bad.apk"), 1, "a signature that does not verify (non-I/O cause): not retried");
        RuntimeException loop = new RuntimeException("loop");
        PackageParser.PackageParserException cyc = new PackageParser.PackageParserException(-103, "cyc", loop);
        loop.initCause(cyc);
        pkg("com.cyc", "/data/app/cyc.apk"); PackageParser.FAULTS.put("/data/app/cyc.apk", cyc);
        check(AndroidPackageResolver.signing("com.cyc") == SigningLogic.Signing.UNSIGNED, "a cause chain that loops: no hang, UNSIGNED");
        // the package changes: invalidate drops the rejection (one package, then all)
        PackageParser.Package badPkg = AndroidPackageResolver.getParsedPackage("com.bad");
        check(AndroidPackageResolver.certsRejected(badPkg), "the rejected package is remembered");
        AndroidPackageResolver.sApkPathByPkg.put("com.bad", "/data/app/bad.apk");
        AndroidPackageResolver.invalidate("com.bad");
        check(!AndroidPackageResolver.certsRejected(badPkg), "invalidate(pkg) drops its rejection (the set does not grow)");
        PackageParser.FAULTS.remove("/data/app/bad.apk");
        SigningLogic.Signing b2 = AndroidPackageResolver.signing("com.bad");
        check(b2 != null && b2.signers != null, "after the package changed it is verified again and signed");
        eq(PackageParser.COLLECTS.get("/data/app/bad.apk"), 2, "... with one more collection");
        PackageParser.Package uPkg = AndroidPackageResolver.getParsedPackage("com.u");
        check(AndroidPackageResolver.certsRejected(uPkg), "another rejected package is remembered");
        AndroidPackageResolver.invalidate("com.other");
        check(AndroidPackageResolver.certsRejected(uPkg), "invalidate of another package keeps it");
        AndroidPackageResolver.invalidate("");
        check(!AndroidPackageResolver.certsRejected(uPkg), "invalidate(all) drops every rejection");
        AndroidPackageResolver.signing("com.u");
        eq(PackageParser.COLLECTS.get("/data/app/u.apk"), 2, "... and the APK is verified again");
        // the platform package: PlatformPackage's signing, never the legacy collection
        PlatformPackage.SIGNING = new SigningLogic.Signing(new byte[][] {{7}}, null);
        check(AndroidPackageResolver.signing("android") == PlatformPackage.SIGNING && PlatformPackage.calls == 1,
              "signing(\"android\"): PlatformPackage's (AOSP's parse of framework-res)");
        eq(PackageParser.COLLECTS.get(AndroidPackageResolver.FRAMEWORK_RES), null, "... framework-res never collected by the legacy parser");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


def resolver_part(root, td):
    spec = importlib.util.spec_from_file_location('rqf', str(root / RQF))
    rqf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rqf)
    stubs = dict(rqf.STUBS)
    pp = stubs['android/content/pm/PackageParser.java']
    for old, new in PP_ADD:
        if pp.count(old) != 1:
            return ['FAIL stand-in: %r not found once' % old[:40]], 0
        pp = pp.replace(old, new)
    stubs['android/content/pm/PackageParser.java'] = pp
    stubs['android/content/pm/Signature.java'] = SIGNATURE_STUB
    stubs['android/content/pm/PackageManager.java'] = stubs['android/content/pm/PackageManager.java'].replace(
        'public abstract class PackageManager {',
        'public abstract class PackageManager { public static final int GET_SIGNING_CERTIFICATES = 0x08000000;')
    src = (root / APR).read_text()
    m = re.search(FIELD, src)
    if not m:
        return ['FAIL resolver: sCertsFailed field not found'], 0
    fw = re.search(r'    public static final String FRAMEWORK_RES = "[^"]+";\n', src)
    plat = [re.search(r, src) for r in PLATFORM_FIELDS]
    if not fw or not all(plat):
        return ['FAIL resolver: FRAMEWORK_RES / platform fields not found'], 0
    stubs['adapter/core/AdapterLog.java'] = stubs['adapter/core/AdapterLog.java'].replace(
        '    public static void e(String t, String m) { }', '    public static void e(String t, String m) { } public static void partial(String t, String m) { }')
    try:
        body = '\n\n'.join(rqf.cut(src, x) for x in rqf.SLICES + SLICES)
    except ValueError as e:
        return ['FAIL resolver slice: %s' % e], 0
    body = body.replace('    private static ', '    static ')
    files = []
    for rel, text in stubs.items():
        (td / rel).parent.mkdir(parents=True, exist_ok=True)
        (td / rel).write_text(text)
        files.append(td / rel)
    pk = td / 'adapter/packagemanager'
    pk.mkdir(parents=True, exist_ok=True)
    fields = fw.group(0) + ''.join(x.group(0) for x in plat) + INVALIDATE_FIELDS
    off = '''
    static PackageInfo getAdmittedPackageInfo(String name, int flags, Object record,
            PackageManagerAdapter.PackageReadRoute route) {
        throw new AssertionError("authenticated signing reached in the OFF fixture");
    }
'''
    extra = '''
class PackageInfo { SigningInfo signingInfo; }
class SigningInfo {
    android.content.pm.Signature[] getApkContentsSigners() { throw new AssertionError("OFF fixture"); }
    android.content.pm.Signature[] getSigningCertificateHistory() { throw new AssertionError("OFF fixture"); }
    boolean hasPastSigningCertificates() { throw new AssertionError("OFF fixture"); }
}
'''
    (pk / 'AndroidPackageResolver.java').write_text(rqf.HARNESS_HEAD + '\n' + fields + '\n' + body + off + '\n}\n' + extra)
    for f in (LOGIC, PLAT, CEP):
        shutil.copy(root / f, pk / Path(f).name)
    (pk / 'PlatformPackage.java').write_text(PLATFORM_STUB)
    (pk / 'SigningResolverTest.java').write_text(RES_DRIVER)
    files += list(pk.glob('*.java'))
    jb = jdk_bin()
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'rcls')] + [str(f) for f in files], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile (resolver part):\n' + r.stderr[-2000:]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'rcls'), 'adapter.packagemanager.SigningResolverTest'],
                       capture_output=True, text=True, timeout=120)
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    mm = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    if r.returncode and not mm:
        fails.append('FAIL resolver driver rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-600:]))
    return fails, int(mm.group(1)) if mm else 0


# ---------------------------------------------------------------- 3. audits
AUDITS = [
    ('PMA checkSignatures -> SigningLogic', PMA, r'public int checkSignatures\(String pkg1, String pkg2, int userId\) \{\s*return sSigning\.checkSignatures\(pkg1, pkg2\);'),
    ('PMA checkUidSignatures -> SigningLogic', PMA, r'public int checkUidSignatures\(int arg0, int arg1\) throws android\.os\.RemoteException \{\s*return sSigning\.checkUidSignatures\(arg0, arg1\);'),
    ('PMA hasSigningCertificate -> SigningLogic', PMA, r'public boolean hasSigningCertificate\(String packageName, byte\[\] signingCertificate, int flags\) \{\s*return sSigning\.hasSigningCertificate\(packageName, signingCertificate, flags\);'),
    ('PMA hasUidSigningCertificate -> SigningLogic', PMA, r'public boolean hasUidSigningCertificate\(int uid, byte\[\] signingCertificate, int flags\) \{\s*return sSigning\.hasUidSigningCertificate\(uid, signingCertificate, flags\);'),
    ('Host: signing = the resolver\'s', PMA, r'public SigningLogic\.Signing signing\(String packageName\) \{\s*return AndroidPackageResolver\.signing\(packageName\);'),
    ('SigningLogic.Host: packages of the uid', PMA,
     r'private static final SigningLogic sSigning = new SigningLogic\(\s*new SigningLogic\.Host\(\) \{'
     r'(?:(?!\n    \}\);).)*?public String\[\] packagesForUid\(int uid\) \{\s*'
     r'return packagesForUidWithGms\(uid\);\s*\}\s*@Override\s*'
     r'public void partial\(String message\) \{\s*AdapterLog\.partial\(TAG, message\);\s*\}\s*\}\);'),
    ('packages for uid: GMS members first, then single-package fallback', PMA,
     r'private static String\[\] packagesForUidWithGms\(int uid\) \{\s*'
     r'String\[\] members = gmsPackagesForUid\(uid\);\s*if \(members != null\) return members;\s*'
     r'String name = packageNameForUid\(uid\);\s*return name == null \? null : new String\[\] \{name\};\s*\}'),
    ('self: packageNameForUid answers myUid with this package before the resolver cache', PMA, r'private static String packageNameForUid\(int uid\) \{\s*if \(uid < 0\) return null;\s*if \(uid == android\.os\.Process\.myUid\(\)\) \{\s*String self = selfPackageName\(\);\s*if \(self != null\) return self;\s*\}\s*return AndroidPackageResolver\.packageNameForUid\(uid\);'),
    ('getPackageInfo collects through ensureCertificates', APR, r'GET_SIGNING_CERTIFICATES\)\) != 0\) \{\s*ensureCertificates\(pkg, pkgName\);\s*\}'),
    ('no other direct collectCertificates in getPackageInfo', APR, None),
    ('signing("android") is PlatformPackage\'s', APR, r'static SigningLogic\.Signing signing\(String pkgName, PackageManagerAdapter\.PackageReadRoute route\) \{\s*if \(PLATFORM_PACKAGE\.equals\(pkgName\)\) return PlatformPackage\.signing\(\);'),
]


def audit(root):
    out = []
    for what, f, pat in AUDITS:
        text = (root / f).read_text()
        if pat is None:
            body = text[text.index('public static PackageInfo getPackageInfo('):]
            body = body[:body.index('\n    }\n')]
            if 'collectCertificates(' in body:
                out.append('FAIL audit %s' % what)
            continue
        if not re.search(pat, text, re.S):
            out.append('FAIL audit %s' % what)
    return out


def run(root):
    fails = audit(root)
    passed = len(AUDITS) - len(fails)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for part, sub in ((apk_part, 'a'), (resolver_part, 'r')):
            d = td / sub
            d.mkdir()
            f, p = part(root, d)
            fails += f
            passed += p
    return fails, passed


MUTATIONS = [
    ('SigningLogic.Host returns null for the uid', PMA,
     'return packagesForUidWithGms(uid);\n        }\n\n        @Override\n        public void partial(String message)',
     'return null;\n        }\n\n        @Override\n        public void partial(String message)'),
    ('shared packagesForUidWithGms always returns null', PMA,
     '        String[] members = gmsPackagesForUid(uid);\n'
     '        if (members != null) return members;\n'
     '        String name = packageNameForUid(uid);\n'
     '        return name == null ? null : new String[] {name};',
     '        return null;'),
    ('unknown package not UNKNOWN_PACKAGE', LOGIC, '        if (s1 == null || s2 == null || !s1.stillCurrent.getAsBoolean()) return SIGNATURE_UNKNOWN_PACKAGE;\n        return checkSignaturesInternal(s1, s2);\n    }\n\n    /** IPackageManager.checkUidSignatures',
     '        if (s1 == null) s1 = Signing.UNSIGNED;\n        if (s2 == null) s2 = Signing.UNSIGNED;\n        return checkSignaturesInternal(s1, s2);\n    }\n\n    /** IPackageManager.checkUidSignatures'),
    ('uid: unknown not UNKNOWN_PACKAGE', LOGIC, '        Signing s2 = uidSigning(uid2, signing);\n        if (s1 == null || s2 == null) return SIGNATURE_UNKNOWN_PACKAGE;',
     '        Signing s2 = uidSigning(uid2, signing);\n        if (s1 == null || s2 == null) return SIGNATURE_NO_MATCH;'),
    ('platform rule dropped (packages)', LOGIC, '        Integer platform = PlatformSignatures.checkPackages(pkg1, pkg2);\n        if (platform != null) return platform;\n', ''),
    ('platform rule dropped (uids)', LOGIC, '        Integer platform = PlatformSignatures.checkUids(uid1, uid2);\n        if (platform != null) return platform;\n', ''),
    ('lineage fallback dropped', LOGIC, '        if (s1.past != null || s2.past != null) {', '        if (false) {'),
    ('lineage fallback uses the newest signer', LOGIC, '            byte[][] a = s1.past != null ? new byte[][] {s1.past[0]} : s1.signers;', '            byte[][] a = s1.past != null ? new byte[][] {s1.past[s1.past.length - 1]} : s1.signers;'),
    ('lineage fallback only for the first package', LOGIC, '            byte[][] b = s2.past != null ? new byte[][] {s2.past[0]} : s2.signers;', '            byte[][] b = s2.signers;'),
    ('NEITHER and FIRST swapped', LOGIC, '        if (s1 == null) return s2 == null ? SIGNATURE_NEITHER_SIGNED : SIGNATURE_FIRST_NOT_SIGNED;', '        if (s1 == null) return s2 == null ? SIGNATURE_FIRST_NOT_SIGNED : SIGNATURE_NEITHER_SIGNED;'),
    ('second unsigned not reported', LOGIC, '        if (s2 == null) return SIGNATURE_SECOND_NOT_SIGNED;', '        if (s2 == null) return SIGNATURE_NO_MATCH;'),
    ('set sizes not compared', LOGIC, '        if (s1.length != s2.length) return SIGNATURE_NO_MATCH;\n', ''),
    ('multi-signer compared by the first signer', LOGIC, '        if (s1.length == 1) return Arrays.equals(s1[0], s2[0]) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;', '        if (true) return Arrays.equals(s1[0], s2[0]) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;'),
    ('past certificates ignored', LOGIC, '                if (matches(s.past[i], certificate, type)) return true;', '                if (false) return true;'),
    ('multi-signer current accepted', LOGIC, '        return s.signers.length == 1 && matches(s.signers[0], certificate, type);', '        return matches(s.signers[0], certificate, type);'),
    ('input type ignored', LOGIC, '        return Arrays.equals(type == CERT_INPUT_SHA256 ? sha256(cert) : cert, input);', '        return Arrays.equals(cert, input) || Arrays.equals(sha256(cert), input);'),
    ('unknown input type accepted', LOGIC, '        if (certificate == null || (type != CERT_INPUT_RAW_X509 && type != CERT_INPUT_SHA256)) return false;', '        if (certificate == null) return false;'),
    ('unsigned has a certificate', LOGIC, '        if (s.signers == null) return false;   // SigningDetails.UNKNOWN\n', '        if (s.signers == null) return true;\n'),
    ('uid: no package taken as unsigned', LOGIC, '            return null;\n        }\n        return signing.apply(pkgs[0]);', '            return Signing.UNSIGNED;\n        }\n        return signing.apply(pkgs[0]);'),
    ('resolver: collected on every call', APR, '            if (pkg.mSigningDetails != PackageParser.SigningDetails.UNKNOWN) return;\n', ''),
    ('resolver: rejections retried', APR, '            if (certsRejected(pkg)) return;\n', ''),
    ('resolver: I/O failure sticky', APR, '                if (ioCause(e)) {', '                if (false) {'),
    ('resolver: rejection not remembered', APR, '                synchronized (sCertsFailed) {\n                    sCertsFailed.add(pkg);\n                }\n', ''),
    ('resolver: OOM / runtime failure sticky', APR, '            } catch (Throwable t) {\n                AdapterLog.w(TAG, "collectCertificates(" + pkgName + ") failed, retried', '            } catch (Throwable t) {\n                synchronized (sCertsFailed) { sCertsFailed.add(pkg); }\n                AdapterLog.w(TAG, "collectCertificates(" + pkgName + ") failed, retried'),
    ('resolver: only the first causes looked at', APR, '        for (int i = 0; t != null && i < 16; i++, t = t.getCause()) {', '        for (int i = 0; t != null && i < 2; i++, t = t.getCause()) {'),
    ('resolver: invalidate(pkg) keeps the rejection', APR, '                if (old != null) {\n                    synchronized (sCertsFailed) {\n                        sCertsFailed.remove(old);\n                    }\n                }\n', ''),
    ('resolver: invalidate(all) keeps rejections', APR, '                synchronized (sCertsFailed) {\n                    sCertsFailed.clear();\n                }\n', ''),
    ('resolver: signing("android") from the legacy parse', APR,
     '        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.signing();\n', ''),
    ('logic: unresolved uid [PARTIAL] every time', LOGIC, 'if (uidPartialLogged.compareAndSet(false, true)) {', 'if (true) {'),
    ('logic: unresolved uid [PARTIAL] never', LOGIC, 'if (uidPartialLogged.compareAndSet(false, true)) {', 'if (false) {'),
    ('logic: a uid matches itself unresolved', LOGIC, '        Integer platform = PlatformSignatures.checkUids(uid1, uid2);\n        if (platform != null) return platform;\n', '        Integer platform = PlatformSignatures.checkUids(uid1, uid2);\n        if (platform != null) return platform;\n        if (uid1 == uid2) return SIGNATURE_MATCH;\n'),
    ('pma: Host partial dropped', PMA, '            AdapterLog.partial(TAG, message);\n        }\n    });', '        }\n    });'),
    ('pma: self uid not answered first', PMA, '        if (uid == android.os.Process.myUid()) {\n            String self', '        if (false) {\n            String self'),
    ('resolver: unsigned reported as unknown', APR, '        if (d == null || !d.hasSignatures()) return SigningLogic.Signing.UNSIGNED;', '        if (d == null || !d.hasSignatures()) return null;'),
    ('resolver: lineage dropped', APR, '                d.hasPastSigningCertificates() ? certBytes(d.pastSigningCertificates) : null);', '                null);'),
    ('pma: checkSignatures stub back', PMA, '        return sSigning.checkSignatures(pkg1, pkg2);', '        return 0;'),
    ('pma: hasSigningCertificate stub back', PMA, '        return sSigning.hasSigningCertificate(packageName, signingCertificate, flags);', '        return false;'),
    ('pma: getPackageInfo collects every time', APR, '                ensureCertificates(pkg, pkgName);\n            }\n            // Generate', '                PackageParser.collectCertificates(pkg, false);\n            }\n            // Generate'),

]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_signing_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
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
                for p in (LOGIC, PLAT, APR, PMA, RQF, CEP):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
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
    print('host_signing_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
