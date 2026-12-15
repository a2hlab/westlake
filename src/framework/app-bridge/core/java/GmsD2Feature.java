package adapter.core;

/** Single runtime master switch for GMS D2 capabilities (default OFF, fail-closed).
 * Reads Bionic system property dynamically (no static-final latch) so per-call snapshots
 * remain deterministic and testable. On device, persist.oh.adapter.gms_d2 is exported from
 * OH init at boot (zygote.cfg -> oh_zygote_bootstrap.cpp); mid-boot OH param mutation does
 * not propagate to Android Java / ContextImpl and requires a device reboot to take effect.
 */
public final class GmsD2Feature {
    private GmsD2Feature() {}

    public static boolean enabled() {
        return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);
    }
}
