/*
 * Stub for android.os.StatsFrameworkInitializer. Real impl in
 * com.android.os.statsd mainline module.
 *
 * Called from ActivityThread.initializeMainlineModules():
 *   StatsFrameworkInitializer.setStatsServiceManager(new StatsServiceManager());
 * StatsServiceManager is in framework.jar (probe confirmed).
 */
package android.os;

public class StatsFrameworkInitializer {
    public static void setStatsServiceManager(StatsServiceManager m) {
        // no-op
    }
    // 2026-07-01: SystemServiceRegistry.<clinit> calls this on every mainline
    // FrameworkInitializer; no-op is correct (device does not use these services).
    public static void registerServiceWrappers() { /* no-op */ }
}
