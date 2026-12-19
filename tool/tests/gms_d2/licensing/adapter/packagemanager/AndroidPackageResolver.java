package adapter.packagemanager;
import android.content.pm.PackageParser;
import android.content.pm.SigningDetails;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
public final class AndroidPackageResolver {
    public static final Map<String, PackageParser.Package> MANIFESTS = new ConcurrentHashMap<>();
    public static Map<String, Integer> frameworkPermissionLevels() { return Map.of("android.permission.INTERNET", 0); }
    public static PackageParser.Package d2ReadInstalledManifest(PackageManagerAdapter.D2Installation installed) {
        return MANIFESTS.get(installed.bundle());
    }
    public static PackageParser.Package d2ReadPermissionManifest(PackageManagerAdapter.D2PermissionPackage installed,
            boolean verifySigning) {
        return MANIFESTS.get(installed.bundle());
    }
    public static SigningDetails d2VerifiedSigningDetails(PackageParser.Package apk) { return apk.mSigningDetails; }
}
