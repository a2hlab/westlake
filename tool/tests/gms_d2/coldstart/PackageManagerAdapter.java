package adapter.packagemanager;

import java.util.List;

public final class PackageManagerAdapter {
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {}

    public static D2Installation installed;
    public static int reads;
    public static String callerName = "test.endpoint";

    private static D2Installation d2Installation(int targetUid, String target) {
        if (!"com.google.android.gms".equals(target)) throw new AssertionError("V9 query widened");
        reads++;
        return installed;
    }

    // PRODUCTION_V9

    public static void checkCatalogue(D2Installation good) {
        installed = good;
        String core = "com.android.vending";
        callerName = core;
        try {
            long stamp = good.updateTime();
            var id = new BmsInstallationIdentity(good.bundle(), good.uid(), good.installTime(), stamp,
                    good.codePath(), good.fingerprint());
            var enabled = new GmsBmsCatalogue.Entry(id, true, good.version(), good.fingerprint());
            GmsBmsCatalogue.row = enabled;
            int uid = android.os.Process.myUid();
            if (d2ReadGmsColdstartTarget(core, uid, good.uid()) != good) {
                throw new AssertionError("exact enabled catalogue record refused");
            }
            for (var mismatch : List.of(
                    new GmsBmsCatalogue.Entry(id, false, good.version(), good.fingerprint()),
                    new GmsBmsCatalogue.Entry(id, true, good.version() + 1, good.fingerprint()),
                    new GmsBmsCatalogue.Entry(id, true, good.version(), "wrong-signer"),
                    new GmsBmsCatalogue.Entry(new BmsInstallationIdentity(id.packageName, id.uid,
                            id.installTime, stamp + 1, id.codePath, id.signerFingerprint),
                            true, good.version(), good.fingerprint()))) {
                GmsBmsCatalogue.row = mismatch;
                if (d2ReadGmsColdstartTarget(core, uid, good.uid()) != null) {
                    throw new AssertionError("V9 installed identity bypassed differing catalogue");
                }
            }
            GmsBmsCatalogue.row = null;
            if (d2ReadGmsColdstartTarget(core, uid, good.uid()) != null) {
                throw new AssertionError("missing snapshot row admitted");
            }
        } finally {
            GmsBmsCatalogue.row = null;
            callerName = "test.endpoint";
        }
    }
}

final class GmsPackageTrust {
    static String corePin(String name) {
        if (AndroidPackageResolver.testPin != null && "com.google.android.gms".equals(name)) {
            return AndroidPackageResolver.testPin;
        }
        return ("com.google.android.gms".equals(name) || "com.android.vending".equals(name)) ?
                "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402" : null;
    }
}

final class GmsBmsCatalogue {
    static Entry row;
    static GmsBmsCatalogue current() {
        if (!"com.android.vending".equals(PackageManagerAdapter.callerName)) {
            throw new AssertionError("ordinary caller entered the bulk catalogue");
        }
        return new GmsBmsCatalogue();
    }

    // PRODUCTION_CATALOGUE_ENTRY
    Entry get(String name) { return row; }
    // PRODUCTION_CATALOGUE_PROOF
}
