/*
 * SigningLogic.java
 *
 * checkSignatures / checkUidSignatures / hasSigningCertificate / hasUidSigningCertificate as AOSP 17 answers them
 * (R-ADP-071), from the packages' real signing certificates.  Before this, the two checks always said
 * SIGNATURE_MATCH and the two has* always said false, for every package (gms M2-B static pass, GAPS-INDEX
 * 2026-11-18 07:15Z R5 / R6; HOOKPOINTS 1a).  No Android types: tool/tests/host_signing_test.py drives it with the
 * certificates of real APKs signed by test keys (a v3 rotation lineage included).
 *
 * Source: frameworks/base android-17.0.0_r1
 *   services/core/java/com/android/server/pm/ComputerEngine.java
 *     checkSignatures :4225, checkUidSignatures :4247, getSigningDetailsAndFilterAccess :4280,
 *     checkSignaturesInternal :4302, hasSigningCertificate :4333, hasUidSigningCertificate :4357
 *   services/core/java/com/android/server/pm/PackageManagerServiceUtils.java compareSignatureArrays :343
 *   core/java/android/content/pm/SigningDetails.java hasCertificateInternal :933, hasSha256CertificateInternal :1016
 *
 * A package's signing details are the current signers plus, for a single signer that rotated its key (APK Signature
 * Scheme v3), the past signing certificates: oldest first, the current signer last (SigningDetails
 * .getPastSigningCertificates).  The capability flags of past certificates do not matter to these four calls
 * (PAST_CERT_EXISTS).  Not modelled: package visibility filtering (shouldFilterApplication), shared-user signing
 * (sharedUserId is not enforced here: a uid has one package).
 *
 * The platform rule of R-ADP-062 comes first and is unchanged: exactly one side "android" / the system uid ->
 * SIGNATURE_NO_MATCH whatever the certificates (framework-res is signed with AOSP's public test key).
 *
 * Where this differs from a device (both fail closed: never a MATCH that AOSP would not give):
 *  - A uid is resolved in-process only (this app's own uid, packages it has looked up; PackageManagerAdapter
 *    .packageNameForUid): every OH uid -> bundle query refuses a non-system caller.  Any other uid answers as a uid
 *    with no package -- checkUidSignatures UNKNOWN_PACKAGE, hasUidSigningCertificate false -- where the stub said
 *    MATCH.  [PARTIAL], logged once per process.
 *  - An installed package whose certificates cannot be collected (the verifier rejects its APK, or a transient
 *    failure until the next call; AndroidPackageResolver.ensureCertificates) counts as unsigned, so a check against
 *    it is NEITHER_SIGNED / FIRST_NOT_SIGNED / SECOND_NOT_SIGNED, which AOSP never answers for an installed package
 *    (PMS refuses to install an APK whose signature does not verify).
 */
package adapter.packagemanager;

import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import java.util.function.Function;

public final class SigningLogic {

    // PackageManager
    public static final int SIGNATURE_MATCH = 0;
    public static final int SIGNATURE_NEITHER_SIGNED = 1;
    public static final int SIGNATURE_FIRST_NOT_SIGNED = -1;
    public static final int SIGNATURE_SECOND_NOT_SIGNED = -2;
    public static final int SIGNATURE_NO_MATCH = -3;
    public static final int SIGNATURE_UNKNOWN_PACKAGE = -4;
    public static final int CERT_INPUT_RAW_X509 = 0;
    public static final int CERT_INPUT_SHA256 = 1;

    /** A package's signing details: DER certificates.  signers null = not signed (SigningDetails.UNKNOWN). */
    public static final class Signing {
        public static final Signing UNSIGNED = new Signing(null, null);
        final byte[][] signers;
        final byte[][] past;   // oldest first, the current signer last; null without a rotation lineage

        private final BooleanSupplier stillCurrent;

        public Signing(byte[][] signers, byte[][] past) {
            this(signers, past, () -> true);
        }

        Signing(byte[][] signers, byte[][] past, BooleanSupplier stillCurrent) {
            this.stillCurrent = stillCurrent;
            this.signers = signers != null && signers.length > 0 ? signers : null;
            this.past = past != null && past.length > 0 ? past : null;
        }
    }

    public interface Host {
        /** The package's signing details; null when no such (Android) package is installed. */
        Signing signing(String packageName);
        default Function<String, Signing> signingForCall() { return this::signing; }
        /** The packages of the uid (getPackagesForUid); null or empty when no package has it. */
        String[] packagesForUid(int uid);
        /** A [PARTIAL] log line. */
        void partial(String message);
    }

    private final Host host;
    private final AtomicBoolean uidPartialLogged = new AtomicBoolean();

    public SigningLogic(Host host) {
        this.host = host;
    }

    /** IPackageManager.checkSignatures(pkg1, pkg2, userId). */
    public int checkSignatures(String pkg1, String pkg2) {
        Integer platform = PlatformSignatures.checkPackages(pkg1, pkg2);
        if (platform != null) return platform;
        Function<String, Signing> signing = host.signingForCall();
        Signing s1 = pkg1 == null ? null : signing.apply(pkg1);
        Signing s2 = pkg2 == null ? null : signing.apply(pkg2);
        if (s1 == null || s2 == null || !s1.stillCurrent.getAsBoolean()) return SIGNATURE_UNKNOWN_PACKAGE;
        return checkSignaturesInternal(s1, s2);
    }

    /** IPackageManager.checkUidSignatures(uid1, uid2). */
    public int checkUidSignatures(int uid1, int uid2) {
        Integer platform = PlatformSignatures.checkUids(uid1, uid2);
        if (platform != null) return platform;
        Function<String, Signing> signing = host.signingForCall();
        Signing s1 = uidSigning(uid1, signing);
        Signing s2 = uidSigning(uid2, signing);
        if (s1 == null || s2 == null) return SIGNATURE_UNKNOWN_PACKAGE;
        if (!s1.stillCurrent.getAsBoolean()) return SIGNATURE_UNKNOWN_PACKAGE;
        return checkSignaturesInternal(s1, s2);
    }

    /** IPackageManager.hasSigningCertificate(packageName, certificate, type). */
    public boolean hasSigningCertificate(String packageName, byte[] certificate, int type) {
        Signing s = packageName == null ? null : host.signing(packageName);
        return s != null && hasCertificate(s, certificate, type);
    }

    /** IPackageManager.hasUidSigningCertificate(uid, certificate, type). */
    public boolean hasUidSigningCertificate(int uid, byte[] certificate, int type) {
        Signing s = uidSigning(uid);
        return s != null && hasCertificate(s, certificate, type);
    }

    /**
     * getSigningDetailsAndFilterAccess: the uid's package (one per uid here), or null when none -- or when the uid
     * cannot be resolved in-process ([PARTIAL], once).
     */
    private Signing uidSigning(int uid) {
        return uidSigning(uid, host::signing);
    }

    private Signing uidSigning(int uid, Function<String, Signing> signing) {
        String[] pkgs = host.packagesForUid(uid);
        if (pkgs == null || pkgs.length == 0 || pkgs[0] == null) {
            if (uidPartialLogged.compareAndSet(false, true)) {
                host.partial("R-ADP-071 checkUidSignatures / hasUidSigningCertificate: uid " + uid + " is not "
                        + "resolvable in-process (OH uid -> bundle queries refuse a non-system caller): answered as a "
                        + "uid with no package (UNKNOWN_PACKAGE / false), never MATCH; logged once");
            }
            return null;
        }
        return signing.apply(pkgs[0]);
    }

    /** ComputerEngine.checkSignaturesInternal. */
    static int checkSignaturesInternal(Signing s1, Signing s2) {
        int result = compareSignatureArrays(s1.signers, s2.signers);
        if (result == SIGNATURE_MATCH) return result;
        // pre-rotation clients: a package with a lineage is compared by the oldest signer in it
        if (s1.past != null || s2.past != null) {
            byte[][] a = s1.past != null ? new byte[][] {s1.past[0]} : s1.signers;
            byte[][] b = s2.past != null ? new byte[][] {s2.past[0]} : s2.signers;
            result = compareSignatureArrays(a, b);
        }
        return result;
    }

    /** PackageManagerServiceUtils.compareSignatureArrays: the two signer sets, equal as sets. */
    static int compareSignatureArrays(byte[][] s1, byte[][] s2) {
        if (s1 == null) return s2 == null ? SIGNATURE_NEITHER_SIGNED : SIGNATURE_FIRST_NOT_SIGNED;
        if (s2 == null) return SIGNATURE_SECOND_NOT_SIGNED;
        if (s1.length != s2.length) return SIGNATURE_NO_MATCH;
        if (s1.length == 1) return Arrays.equals(s1[0], s2[0]) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
        return asSet(s1).equals(asSet(s2)) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
    }

    private static Set<ByteBuffer> asSet(byte[][] certs) {
        Set<ByteBuffer> out = new HashSet<>();
        for (byte[] c : certs) out.add(ByteBuffer.wrap(c));
        return out;
    }

    /**
     * SigningDetails.hasCertificate (CERT_INPUT_RAW_X509) / hasSha256Certificate (CERT_INPUT_SHA256): a past
     * signing certificate of the lineage (all but the last, which is the current signer), else the current signer
     * when there is exactly one.  Any other input type: false.
     */
    static boolean hasCertificate(Signing s, byte[] certificate, int type) {
        if (certificate == null || (type != CERT_INPUT_RAW_X509 && type != CERT_INPUT_SHA256)) return false;
        if (s.signers == null) return false;   // SigningDetails.UNKNOWN
        if (s.past != null) {
            for (int i = 0; i < s.past.length - 1; i++) {
                if (matches(s.past[i], certificate, type)) return true;
            }
        }
        return s.signers.length == 1 && matches(s.signers[0], certificate, type);
    }

    private static boolean matches(byte[] cert, byte[] input, int type) {
        return Arrays.equals(type == CERT_INPUT_SHA256 ? sha256(cert) : cert, input);
    }

    static byte[] sha256(byte[] data) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(data);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
