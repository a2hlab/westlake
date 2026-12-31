/*
 * PowerStatsLogic.java
 *
 * Pure host-testable logic for PowerStatsServiceAdapter ("powerstats").
 * Honest 0-monitor baseline matching AOSP IPowerStatsService result codes.
 */
package adapter.powerstats;

public final class PowerStatsLogic {
    /** Matches IPowerStatsService.RESULT_SUCCESS. */
    public static final int RESULT_SUCCESS = 0;
    /** Matches IPowerStatsService.RESULT_UNSUPPORTED_POWER_MONITOR. */
    public static final int RESULT_UNSUPPORTED_POWER_MONITOR = 1;

    private PowerStatsLogic() {}

    public static void validateReceiver(Object receiver) {
        if (receiver == null) {
            throw new IllegalArgumentException("ResultReceiver must not be null");
        }
    }

    public static int resultCodeForReadings(int[] powerMonitorIndices) {
        return RESULT_UNSUPPORTED_POWER_MONITOR;
    }
}
