package adapter.activity;

import adapter.activity.D2ServiceRouter.App;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.IOException;

/** Keep the verified APK descriptors alive until the final live V9 comparison and launcher exit. */
final class D2GmsInstallation implements D2GmsColdstart.Installation {
    @Override
    public D2GmsColdstart.Proof open(App caller, int ownerUid) throws IOException {
        D2Installation before = read(caller, ownerUid);
        if (before == null) throw new IOException("D2 GMS installation unavailable");
        final AndroidPackageResolver.D2ApkSet apks;
        try {
            apks = AndroidPackageResolver.d2OpenColdstartApks(before);
        } catch (RuntimeException | LinkageError unavailable) {
            throw new IOException("D2 GMS APK authority unavailable", unavailable);
        }
        return new D2GmsColdstart.Proof() {
            @Override
            public D2Installation requireCurrent() throws IOException {
                if (!before.equals(read(caller, ownerUid))) {
                    throw new IOException("D2 GMS installation changed");
                }
                try {
                    apks.requireCurrent();
                } catch (RuntimeException | LinkageError unavailable) {
                    throw new IOException("D2 GMS APK generation unavailable", unavailable);
                }
                return before;
            }

            @Override
            public void close() throws IOException { apks.close(); }
        };
    }

    private static D2Installation read(App caller, int ownerUid) throws IOException {
        try {
            return PackageManagerAdapter.d2ReadGmsColdstartTarget(caller.packageName, caller.uid, ownerUid);
        } catch (RuntimeException | LinkageError unavailable) {
            throw new IOException("D2 GMS V9 authority unavailable", unavailable);
        }
    }
}
