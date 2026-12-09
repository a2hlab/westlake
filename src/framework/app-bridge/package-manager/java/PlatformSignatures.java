/*
 * PlatformSignatures.java
 *
 * checkSignatures / checkUidSignatures where the platform is one side (R-ADP-062).  No Android types
 * (tool/tests/host_platform_package_test.py).
 *
 * framework-res.apk -- the platform package "android", uid SYSTEM_UID 1000 -- is signed at build time with AOSP's
 * public platform TEST key (build/inner/aosp_fwk/sign_fw_res.sh).  Any APK can be signed with that public key, so a
 * certificate comparison must never make an app match the platform here: when exactly one side is the platform the
 * answer is SIGNATURE_NO_MATCH, whatever the certificates; both sides the platform is SIGNATURE_MATCH (one package,
 * one uid).  No platform side: no decision -- the caller keeps its answer (today the MATCH stub,
 * evidence/gap-checksignatures-stub).
 *
 * AOSP: ComputerEngine.checkSignatures / checkUidSignatures compare the signing details of the two packages / uids;
 * on a stock device no app shares the platform's private key, so an app vs the platform is NO_MATCH.
 */
package adapter.packagemanager;

public final class PlatformSignatures {

    public static final int SIGNATURE_MATCH = 0;        // PackageManager.SIGNATURE_MATCH
    public static final int SIGNATURE_NO_MATCH = -3;    // PackageManager.SIGNATURE_NO_MATCH
    static final String PLATFORM_PACKAGE = "android";
    static final int SYSTEM_UID = 1000;                 // Process.SYSTEM_UID (android.uid.system)
    static final int PER_USER_RANGE = 100000;           // UserHandle.PER_USER_RANGE

    private PlatformSignatures() {}

    static boolean isPlatform(String packageName) {
        return PLATFORM_PACKAGE.equals(packageName);
    }

    /**
     * The system uid in any Android user (UserHandle.getAppId(uid) == SYSTEM_UID).  Uids here are Android-shaped
     * (PER_USER_RANGE 100000) as the adapter's other user checks are; an OH-shaped uid (BASE_USER_RANGE 200000, e.g.
     * 20001000) can read as the system uid by this rule -- that only ever answers NO_MATCH (or MATCH against the
     * system uid itself), never MATCH for an app against the platform.
     */
    static boolean isPlatform(int uid) {
        return uid >= 0 && uid % PER_USER_RANGE == SYSTEM_UID;
    }

    /** checkSignatures(pkg1, pkg2): the answer when the platform is a side, else null (no decision). */
    public static Integer checkPackages(String pkg1, String pkg2) {
        return decide(isPlatform(pkg1), isPlatform(pkg2));
    }

    /** checkUidSignatures(uid1, uid2): the answer when the system uid is a side, else null (no decision). */
    public static Integer checkUids(int uid1, int uid2) {
        return decide(isPlatform(uid1), isPlatform(uid2));
    }

    private static Integer decide(boolean first, boolean second) {
        if (!first && !second) return null;
        return first && second ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
    }
}
