package adapter.vibrator;

/**
 * Pure Java validation & baseline state for {@link VibratorManagerAdapter}.
 *
 * <p>Honest 0-vibrator baseline: OHOS vibrator bridge is not wired in this layer,
 * so {@code getVibratorIds()} returns a fresh empty array, {@code getCapabilities()}
 * returns 0, and own-process vibration/haptic calls degrade as safe no-ops while
 * foreign UID / package impersonation fails closed with {@link SecurityException}.
 */
public final class VibratorManagerLogic {
    private VibratorManagerLogic() {}

    public static int[] getVibratorIds() {
        return new int[0];
    }

    public static int getCapabilities() {
        return 0;
    }

    public static void checkOwnCaller(int uid, int callingUid, String opPkg, String ownPkg) {
        if (uid >= 0 && uid != callingUid) {
            throw new SecurityException("VibratorManager UID mismatch: uid=" + uid
                    + " callingUid=" + callingUid);
        }
        if (opPkg != null && !opPkg.isEmpty() && ownPkg != null && !ownPkg.isEmpty()
                && !opPkg.equals(ownPkg)) {
            throw new SecurityException("VibratorManager package mismatch: opPkg=" + opPkg
                    + " ownPkg=" + ownPkg);
        }
    }
}
