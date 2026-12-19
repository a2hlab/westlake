/*
 * Stub for android.scheduling.SchedulingFrameworkInitializer.
 * Real impl in com.android.scheduling mainline. Currently no known ActivityThread
 * call path hits its methods during Hello World cold start, but ART verifier
 * resolves class reference at method-level and NCDFE's if class absent.
 */
package android.scheduling;

public class SchedulingFrameworkInitializer {
    // no methods currently needed
    // 2026-07-01: SystemServiceRegistry.<clinit> calls this on every mainline
    // FrameworkInitializer; no-op is correct (device does not use these services).
    public static void registerServiceWrappers() { /* no-op */ }
}
