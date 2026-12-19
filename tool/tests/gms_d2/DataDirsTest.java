package adapter.packagemanager;

import java.nio.file.Files;
import java.nio.file.Path;

public final class DataDirsTest {
    public static void main(String[] args) throws Exception {
        Path base = Files.createDirectory(Path.of(args[0], "pkg"));
        PackageDataDirs absent;
        try {
            absent = PackageDataDirs.resolve(null, false);
        } catch (NullPointerException failure) {
            throw new AssertionError("disabled resolver rejected a null legacy directory", failure);
        }
        if (absent.data != null || absent.credential != null || absent.device != null) {
            throw new AssertionError("disabled resolver changed a null legacy directory");
        }
        PackageDataDirs old = PackageDataDirs.resolve(base.toString(), false);
        if (!old.data.equals(base.toString()) || !old.credential.equals(old.data)
                || !old.device.equals(old.data)) throw new AssertionError("legacy paths changed");
        Files.writeString(Path.of(old.device, "existing"), "legacy");
        PackageDataDirs dirs = PackageDataDirs.resolve(base.toString(), true);
        Path device = Path.of(dirs.device);
        if (!dirs.credential.equals(dirs.data) || !dirs.data.equals(base.toString())
                || !device.equals(base.resolve(".device_protected"))) {
            throw new AssertionError("default/credential and device paths");
        }
        if (Files.exists(device)) throw new AssertionError("resolver created another app's directory");
        Files.createDirectory(device);
        if (!Files.readString(Path.of(dirs.credential, "existing")).equals("legacy")) {
            throw new AssertionError("enabling split storage hid data in the existing base");
        }
        Files.writeString(base.resolve("current_config.fb"), "CE");
        Files.writeString(device.resolve("current_config.fb"), "DE");
        Files.delete(device.resolve("current_config.fb"));
        if (!Files.readString(base.resolve("current_config.fb")).equals("CE")) {
            throw new AssertionError("DE cleanup removed credential config");
        }
        try {
            PackageDataDirs.resolve(base.resolve("../foreign").toString(), true);
            throw new AssertionError("traversing installed data directory");
        } catch (SecurityException expected) {
            System.out.println("D2 DATA DIRS PASS");
        }
    }
}
