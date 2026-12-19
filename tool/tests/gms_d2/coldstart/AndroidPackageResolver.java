package adapter.packagemanager;

import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

public final class AndroidPackageResolver {
    public record Apk(String getPackageName, long getLongVersionCode, String getSplitName) {}
    private record Signature(byte[] toByteArray) {}
    private record SigningDetails(Signature[] getSignatures) {
        private static class SignatureSchemeVersion {
            static final int SIGNING_BLOCK_V2 = 2;
        }
    }

    private static class ApkSignatureVerifier {
        static int getMinimumSignatureSchemeVersionForTargetSdk(int sdk) { return 2; }
    }
    private record ApkLite(String getPackageName, long getLongVersionCode, String getSplitName,
            boolean isSplitRequired, Set<String> getRequiredSplitTypes, Set<String> getSplitTypes) {
        int getTargetSdkVersion() { return 35; }
    }

    private record PackageLite(ApkLite base, Map<String, ApkLite> splits) {
        String[] getSplitNames() { return splits.keySet().toArray(String[]::new); }
        Set<String> getBaseRequiredSplitTypes() { return base.getRequiredSplitTypes(); }
        Set<String>[] getRequiredSplitTypes() { return splitTypes(true); }
        Set<String>[] getSplitTypes() { return splitTypes(false); }

        @SuppressWarnings("unchecked")
        private Set<String>[] splitTypes(boolean required) {
            return splits.values().stream().map(apk -> required ? apk.getRequiredSplitTypes()
                    : apk.getSplitTypes()).toArray(Set[]::new);
        }
    }

    private record ParseResult<T>(T getResult) {
        boolean isSuccess() { return getResult != null; }
    }

    private static class ArrayMap<K, V> extends LinkedHashMap<K, V> {}

    private static class ParseTypeImpl {
        static ParseTypeImpl forDefaultParsing() { return new ParseTypeImpl(); }
    }

    private static class ApkLiteParseUtils {
        static ParseResult<ApkLite> parseApkLite(ParseTypeImpl input, FileDescriptor fd, String file, int flags) {
            if (!fd.valid() || flags != 0) throw new AssertionError("APK parse did not use the open FD");
            return new ParseResult<>(manifests.get(file));
        }

        static ParseResult<PackageLite> composePackageLiteFromApks(ParseTypeImpl input, File code,
                ApkLite base, ArrayMap<String, ApkLite> splits) {
            return new ParseResult<>(base == null ? null : new PackageLite(base, splits));
        }
    }

    public static int opened;
    public static int closed;
    public static boolean changed;
    public static Runnable hook = () -> {};
    private static Map<String, ApkLite> manifests;
    static String testPin;

    public static void setSplitManifests(boolean typed, boolean splitRequired) {
        manifests = Map.of("base.apk", new ApkLite("com.google.android.gms", 6, null, splitRequired,
                        typed ? Set.of("abi") : Set.of(), Set.of()),
                "split_abi.apk", new ApkLite("com.google.android.gms", 6, "abi", false, Set.of(), Set.of("abi")),
                "split_other.apk", new ApkLite("com.google.android.gms", 6, "other", false, Set.of(), Set.of()));
        testPin = uniqueSignerDigest(verifiedSigningDetails("/proc/self/fd/42", 2).getSignatures());
    }

    public static String splitTestPin() { return testPin; }
    public static int openDescriptors() { return Os.count(); }

    public static FixtureApks d2OpenColdstartApks(PackageManagerAdapter.D2Installation installed) throws IOException {
        if (manifests != null) return new FixtureApks(openColdstartApks(installed));
        opened++;
        hook.run();
        return new FixtureApks(null);
    }

    public static final class FixtureApks implements AutoCloseable {
        private final D2ApkSet set;

        FixtureApks(D2ApkSet set) { this.set = set; }

        public void requireCurrent() throws IOException {
            if (changed) throw new IOException("replaced APK");
            if (set != null) set.requireCurrent();
        }

        public void close() throws IOException {
            if (set != null) set.close();
            else closed++;
        }
    }

    public static void checkMember(PackageManagerAdapter.D2Installation installed, String file, Apk apk,
            Set<String> splits, String pin, byte[]... signers) throws IOException {
        var entry = java.util.Map.entry(new File(file), false);
        Signature[] certificates = new Signature[signers.length];
        for (int i = 0; i < signers.length; i++) certificates[i] = new Signature(signers[i]);
        var details = new SigningDetails(certificates);
        // PRODUCTION_APK_CHECKS
    }

    // PRODUCTION_SIGNER_DIGEST

    private static SigningDetails verifiedSigningDetails(String path, int minimum) {
        if (!path.equals("/proc/self/fd/42") || minimum != 2) throw new AssertionError("APK signing FD or scheme");
        return new SigningDetails(new Signature[] {new Signature(new byte[] {42})});
    }

    // PRODUCTION_COLD_APKS

    // PRODUCTION_FD_SET

    public static void requireBase(Set<String> splits) throws IOException {
        // PRODUCTION_BASE_CHECK
    }

    public static void checkApkFiles(Path dir) throws Exception {
        record Permission(int uid, int gid, int mode, boolean allowed) {}
        for (var p : java.util.List.of(new Permission(0, 0, 0755, true),
                new Permission(3060, 3060, 0770, true), new Permission(1000, 0, 0755, false),
                new Permission(20000102, 0, 0755, false), new Permission(3060, 1000, 0770, false),
                new Permission(0, 0, 0777, false))) {
            if (D2ApkSet.installerControlled(new StructStat(p.uid(), p.gid(), p.mode())) != p.allowed()) {
                throw new AssertionError("wrong APK install owner policy " + p);
            }
        }
        Path base = Files.writeString(dir.resolve("base.apk"), "original base");
        Path split = Files.writeString(dir.resolve("split_a.apk"), "original split");
        Path other = Files.writeString(dir.resolve("other"), "replacement");
        try (var proof = new D2ApkSet(base.toFile())) {
            if (Os.count() != 2) throw new AssertionError("full FD set not held");
            proof.requireCurrent();
            Os.badFstat = true;
            try {
                rejects(proof::requireCurrent, "FD substitution");
            } finally {
                Os.badFstat = false;
            }
            Files.move(other, split, StandardCopyOption.REPLACE_EXISTING);
            rejects(proof::requireCurrent, "directory replaced member");
        }
        if (Os.count() != 0) throw new AssertionError("descriptors leaked");
        Os.untrusted = dir;
        try {
            rejects(() -> { try (var proof = new D2ApkSet(base.toFile())) {} }, "writable parent");
        } finally {
            Os.untrusted = null;
        }
        Os.untrusted = split;
        try {
            rejects(() -> { try (var proof = new D2ApkSet(base.toFile())) {} }, "writable member");
        } finally {
            Os.untrusted = null;
        }
        Files.writeString(other, "different record");
        Os.badFstat = true;
        try {
            rejects(() -> { try (var proof = new D2ApkSet(base.toFile())) {} }, "substituted open FD");
        } finally {
            Os.badFstat = false;
        }
        if (Os.count() != 0) throw new AssertionError("failed open leaked FD");
    }

    private interface Verify { void run() throws IOException; }

    private static void rejects(Verify verify, String label) throws IOException {
        try {
            verify.run();
        } catch (IOException acceptable) {
            return;
        }
        throw new AssertionError(label + " accepted");
    }
}
