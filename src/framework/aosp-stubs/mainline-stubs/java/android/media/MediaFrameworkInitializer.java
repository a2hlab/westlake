/*
 * Stub for android.media.MediaFrameworkInitializer. Real impl in
 * com.android.media mainline.
 *
 * Called from ActivityThread.initializeMainlineModules():
 *   MediaFrameworkInitializer.setMediaServiceManager(new MediaServiceManager());
 * MediaServiceManager is in framework.jar (android.media.MediaServiceManager).
 */
package android.media;

public class MediaFrameworkInitializer {
    public static void setMediaServiceManager(MediaServiceManager m) {
        // no-op
    }
    // 2026-07-01: SystemServiceRegistry.<clinit> calls this on every mainline
    // FrameworkInitializer; no-op is correct (device does not use these services).
    public static void registerServiceWrappers() { /* no-op */ }
}
