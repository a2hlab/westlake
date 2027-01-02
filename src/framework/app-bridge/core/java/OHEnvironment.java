/*
 * OHEnvironment.java
 *
 * Minimal utility class serving as the environment detection and
 * native library loading entry point for the OH adapter layer.
 */

package adapter.core;

import android.os.SystemProperties;

/**
 * Static utility for detecting an OH environment, loading the adapter
 * bridge library, and managing the adapter lifecycle.
 */
public final class OHEnvironment {

    private static final String TAG = "OHEnvironment";
    private static final String PROP_OH_ADAPTER_ENABLED = "persist.oh.adapter.enabled";

    static {
        System.loadLibrary("oh_adapter_bridge");
        try {
            // Load AOSP media_jni and soundpool first so oh_media_bridge's
            // RegisterNatives overrides MediaExtractor, MediaMetadataRetriever,
            // ImageReader, MediaCodecList/MediaCodec (audio), MediaPlayer, and
            // SoundPool cleanly without being clobbered by a later clinit load.
            System.loadLibrary("media_jni");
            try {
                System.loadLibrary("soundpool");
            } catch (Throwable ignored) {
                // SoundPool override still triggers SoundPool.<clinit> before RegisterNatives.
            }
            System.loadLibrary("oh_media_bridge");
        } catch (Throwable t) {
            android.util.Log.w(TAG, "oh_media_bridge unavailable: " + t);
        }
    }

    private OHEnvironment() {
        // Prevent instantiation.
    }

    /**
     * Returns {@code true} when running inside an OH environment.
     * Checks the system property first; falls back to the native probe.
     */
    public static boolean isOHEnvironment() {
        String prop = SystemProperties.get(PROP_OH_ADAPTER_ENABLED);
        if ("true".equals(prop)) {
            return true;
        }
        if ("false".equals(prop)) {
            return false;
        }
        // Property not set or unrecognised value – ask native side.
        return nativeIsOHEnvironment();
    }

    /** Native probe for OH environment detection. */
    public static native boolean nativeIsOHEnvironment();

    /**
     * Adapter log switch (debug_bridge_design_v2.html section 3.6): returns
     * the current hilog threshold (3 DEBUG .. 7 FATAL, 8 = off) for the given
     * switch-item domain, resolved by oh_adapter_log_gate.cpp from the hilog
     * level parameters ("hilog -b <level> -T Adapter_Java" and friends).
     * {@link AdapterLog} polls it at most once per second.
     */
    public static native int nativeAdapterLogThreshold(int domain);

    /**
     * Initializes the OH IPC framework and connects to OH services.
     * Must be called early during process startup.
     */
    public static void initialize() {
        nativeInitialize();
        nativeConnectToOHServices();
    }

    /** Initialize the OH IPC framework. */
    public static native boolean nativeInitialize();

    /** Connect to OH services. */
    public static native boolean nativeConnectToOHServices();

    /**
     * Attaches an application to the OH adapter layer so that
     * subsequent calls can be routed correctly.
     *
     * The {@code thread} object MUST be an {@code IApplicationThread.Stub}
     * (Android-side local Binder stub).  It is wrapped by an
     * {@code AppSchedulerAdapter} on the native side which is then registered
     * with OH AppMgr via IAppMgr.AttachApplication.  All subsequent
     * lifecycle / scheduling callbacks from OH AppMgr are forwarded back to
     * this thread object via JNI, so it must remain alive for the lifetime of
     * the process.
     *
     * Returns true iff the IPC was actually delivered to OH AppMgrService
     * (not merely "no exception").  Callers should propagate the failure so
     * the adapter never falsely reports a successful attach.
     *
     * @param thread      Android IApplicationThread.Stub instance
     * @param pid         process id of the application
     * @param uid         user id of the application
     * @param packageName application package name
     */
    public static boolean attachApplication(Object thread, int pid, int uid,
            String packageName) {
        return nativeAttachApplication(thread, pid, uid, packageName);
    }

    /** Native call to attach an application to the adapter layer. */
    public static native boolean nativeAttachApplication(Object thread, int pid,
            int uid, String packageName);

    /**
     * Shuts down the OH adapter layer and releases associated resources.
     */
    public static void shutdown() {
        nativeShutdown();
    }

    /** Native call to shut down the adapter layer. */
    public static native void nativeShutdown();

    /**
     * Notifies the native side of an application state change.
     * Used by LifecycleAdapter to forward lifecycle events.
     *
     * @param state the new application state
     */
    public static native void nativeNotifyAppState(int state);

    // ============================================================
    // B.40 (2026-04-29 EOD+2): reflection-based adapter factories.
    //
    // L5 patches in AOSP framework.jar (ActivityManager / ActivityTaskManager
    // / ActivityThread / WindowManagerGlobal) used to import + new-construct
    // adapter classes directly, e.g.
    //   import adapter.activity.ActivityManagerAdapter;
    //   ...
    //   return new ActivityManagerAdapter();
    // This required ALL adapter classes to live in BCP oh-adapter-framework.jar
    // because framework.jar is BCP and Java imports resolve via the loading
    // classloader.  Result: every adapter change forced a boot-image rebuild
    // (multi-day, risky per memory feedback_boot_image_full_rebuild_risk.md).
    //
    // B.40 fix: only OHEnvironment stays in BCP.  L5 patches now call the
    // factories below, which use reflection + system classloader (PathClassLoader)
    // to instantiate adapter classes loaded from oh-adapter-runtime.jar (non-BCP).
    // After this refactor, adapter changes only require recompiling
    // oh-adapter-runtime.jar — no boot-image rebuild.
    //
    // Returns Object so L5 patches can cast to BCP IActivityManager / IPackage-
    // Manager / IWindowManager / IWindowSession (all BCP types; cast works
    // because adapter classes extend BCP IXxx.Stub).  Returns null on failure
    // so L5 patches can fall back to stock AOSP behavior.
    // ============================================================

    // ============================================================
    // System context bootstrap, AOSP order.  system_server builds its system
    // context before any service exists (SystemServer.createSystemContext).  In an
    // app process the adapters ARE the services, and AOSP 17's @Deprecated
    // IXxx.Stub() reads ActivityThread.currentSystemContext() whenever the AIDL
    // carries @EnforcePermission (14 adapter Stubs; IDisplayManager.aidl has 39,
    // AOSP 14 had 0).  Creating that context looks up "display", which would
    // construct DisplayManagerAdapter, whose Stub() needs the very context being
    // created -> unbounded recursion (2026-11-10, StackOverflowError 15MB).
    // Build it once, before the first adapter, while "display" answers null --
    // the window AOSP itself tolerates (ResourcesManager.getDisplayMetrics null
    // branch; DisplayManagerGlobal caches only a non-null instance).
    // ============================================================
    static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();

    /**
     * Ensures ActivityThread's system context exists before an adapter Stub is
     * constructed.  No-op before ActivityThread.attach() (no current thread yet),
     * on re-entry, and once the context exists (getSystemContext is idempotent).
     */
    static void ensureSystemContext() {
        android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
        if (at == null) {
            return;
        }
        if (Boolean.TRUE.equals(sSystemContextBootstrap.get())) {
            return;
        }
        sSystemContextBootstrap.set(Boolean.TRUE);
        try {
            at.getSystemContext();
        } finally {
            sSystemContextBootstrap.remove();
        }
    }

    private static Object newAdapterReflective(String className) {
        ensureSystemContext();
        // Dual-classloader strategy (B.40 new + OLD fallback).  Old scheme
        // = adapter classes in BCP oh-adapter-framework.jar (loaded via
        // OHEnvironment's classloader = BCP).  New scheme (B.40) = adapter
        // classes in oh-adapter-runtime.jar (loaded via system classloader
        // = PathClassLoader).  Try new first; if that fails, fall back to
        // old.  Net effect: this factory works regardless of which scheme
        // the build script materialized — no code change needed to roll
        // back from B.40 to OLD scheme (just rebuild jars accordingly).
        Throwable firstErr = null;
        // Path A — B.40 new scheme: system classloader (PathClassLoader)
        try {
            ClassLoader cl = ClassLoader.getSystemClassLoader();
            if (cl != null && cl != OHEnvironment.class.getClassLoader()) {
                Class<?> cls = Class.forName(className, true, cl);
                return cls.getDeclaredConstructor().newInstance();
            }
        } catch (Throwable t) {
            firstErr = t;
        }
        // Path B — OLD scheme: BCP classloader (OHEnvironment's own)
        try {
            Class<?> cls = Class.forName(className);
            return cls.getDeclaredConstructor().newInstance();
        } catch (Throwable t2) {
            // Both schemes failed.  WARN through AdapterLog (Adapter_Java
            // switch); the failure must stay visible in the default W state.
            AdapterLog.w(TAG, "[OHEnvironment] newAdapterReflective(" + className + ") both schemes failed");
            if (firstErr != null) {
                AdapterLog.w(TAG, "  Path A (system CL): " + firstErr);
                logCauseChain(TAG, "Path A " + className, firstErr);
            }
            AdapterLog.w(TAG, "  Path B (BCP CL): " + t2);
            logCauseChain(TAG, "Path B " + className, t2);
            return null;
        }
    }

    // Diagnostic switch: log the full cause chain (and the innermost stack trace)
    // when a reflective adapter construction fails.  A constructor that dies inside
    // a static initializer arrives as InvocationTargetException ->
    // ExceptionInInitializerError / NoClassDefFoundError, and the one-line summary
    // above shows only the outer wrapper (2026-11-10: SystemServiceRegistry
    // <clinit> failure under ActivityManagerAdapter).  Diagnostics stay in the
    // source after use; set false to silence, never delete (CLAUDE.md 工程规则 2).
    static final boolean DIAG_REFLECTIVE_CAUSE = true;

    private static final int DIAG_MAX_CAUSE_DEPTH = 8;

    /**
     * Logs every link of {@code t}'s cause chain (class + message) and the full
     * stack trace of the innermost one, under {@link #DIAG_REFLECTIVE_CAUSE}.
     * Package-private: OHServiceManager.getAdapterBinder uses it too.
     */
    static void logCauseChain(String tag, String what, Throwable t) {
        if (!DIAG_REFLECTIVE_CAUSE || t == null) {
            return;
        }
        Throwable cur = t;
        Throwable innermost = t;
        for (int depth = 0; cur != null && depth < DIAG_MAX_CAUSE_DEPTH; depth++) {
            AdapterLog.w(tag, "  [cause " + depth + "] " + what + ": "
                    + cur.getClass().getName() + ": " + cur.getMessage());
            innermost = cur;
            Throwable next = (cur instanceof java.lang.reflect.InvocationTargetException)
                    ? ((java.lang.reflect.InvocationTargetException) cur).getTargetException()
                    : cur.getCause();
            if (next == cur) {
                break;
            }
            cur = next;
        }
        AdapterLog.w(tag, "  [innermost stack] " + what + ":\n"
                + android.util.Log.getStackTraceString(innermost));
    }

    /** L5 ActivityManager patch entry — replaces {@code new ActivityManagerAdapter()}. */
    public static Object getActivityManagerAdapter() {
        return newAdapterReflective("adapter.activity.ActivityManagerAdapter");
    }

    /** L5 ActivityTaskManager patch entry. */
    public static Object getActivityTaskManagerAdapter() {
        return newAdapterReflective("adapter.activity.ActivityTaskManagerAdapter");
    }

    /** L5 ActivityThread patch entry — replaces {@code new PackageManagerAdapter()}. */
    public static Object getPackageManagerAdapter() {
        return newAdapterReflective("adapter.packagemanager.PackageManagerAdapter");
    }

    /** L5 WindowManagerGlobal patch entry — replaces {@code new WindowManagerAdapter()}. */
    public static Object getWindowManagerAdapter() {
        return newAdapterReflective("adapter.window.WindowManagerAdapter");
    }

    /** L5 WindowManagerGlobal patch entry — replaces {@code new WindowSessionAdapter()}. */
    public static Object getWindowSessionAdapter() {
        return newAdapterReflective("adapter.window.WindowSessionAdapter");
    }
}
