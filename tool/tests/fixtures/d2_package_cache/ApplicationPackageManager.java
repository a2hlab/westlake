package android.app;

import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;

import static android.content.pm.PackageManager.getApplicationInfoAsUserCached;
import static android.content.pm.PackageManager.getPackageInfoAsUserCached;

public final class ApplicationPackageManager {
    public record PackageInfoFlags(long value) { long getValue() { return value; } }
    public record ApplicationInfoFlags(long value) { long getValue() { return value; } }

    public static final class NameNotFoundException extends Exception {
        NameNotFoundException(String name) { super(name); }
    }

    private long updateFlagsForPackage(long flags, int userId) { return flags; }
    private long updateFlagsForApplication(long flags, int userId) { return flags; }
    private static ApplicationInfo maybeAdjustApplicationInfo(ApplicationInfo info) { return info; }

    // AOSP public getters
}
