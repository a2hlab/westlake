package adapter.packagemanager;

import java.io.File;
import java.util.Objects;

/** Resolve Android's CE and DE views underneath an installed bundle's own data directory. */
final class PackageDataDirs {
    final String data;
    final String credential;
    final String device;

    private PackageDataDirs(String data, String credential, String device) {
        this.data = data;
        this.credential = credential;
        this.device = device;
    }

    static PackageDataDirs resolve(String base, boolean split) {
        if (!split) return new PackageDataDirs(base, base, base);
        Objects.requireNonNull(base);
        File root = new File(base);
        if (!root.isAbsolute() || !root.toPath().normalize().equals(root.toPath())) {
            throw new SecurityException("Invalid installed package data directory");
        }
        // The bundle has access to its own base and cannot create sibling OH data directories.
        // This is separate storage within the sandbox. It does not change OH encryption policy.
        return new PackageDataDirs(base, base, new File(base, ".device_protected").getPath());
    }
}
