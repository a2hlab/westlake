/*
 * SameAppSubProcessMain.java
 *
 * Entry point invoked by /system/android/bin/app_process64 for a same-APK
 * non-isolated Android sub-process (e.g. com.tencent.mm:push).
 *
 * Mirrors OhZygoteConnection's per-child adapter setup (OHEnvironment,
 * HardwareRenderer.setIsolatedProcess, OHServiceManager, InputManagerGlobal,
 * VMRuntime targetSdk + disabledCompatChanges, AdapterFontManager) and enters
 * a genuine AOSP ActivityThread + main Looper without calling OH AppMgr
 * AttachApplication.
 */
package adapter.activity;

import android.app.ActivityThread;
import android.content.pm.ApplicationInfo;
import android.graphics.HardwareRenderer;
import android.os.Looper;
import android.os.Process;
import android.util.Log;

import adapter.core.OHEnvironment;
import adapter.packagemanager.AndroidPackageResolver;

import com.android.internal.os.AdapterFontManager;
import com.android.internal.os.RuntimeInit;

import dalvik.system.VMRuntime;

import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Arrays;

public final class SameAppSubProcessMain {
    private static final String TAG = "OH_SameAppSubMain";

    private SameAppSubProcessMain() {}

    public static void main(String[] args) {
        if (args == null || args.length < 4) {
            Log.e(TAG, "expected 4 args: <bundleName> <processName> <socketAddress> <parentPid>");
            Runtime.getRuntime().halt(2);
            return;
        }
        final String bundleName = args[0];
        final String processName = args[1];
        final String socketAddress = args[2];
        final int parentPid;
        try {
            parentPid = Integer.parseInt(args[3]);
        } catch (NumberFormatException e) {
            Log.e(TAG, "invalid parentPid: " + args[3]);
            Runtime.getRuntime().halt(2);
            return;
        }

        try {
            RuntimeInit.redirectLogStreams();
        } catch (Throwable ignored) {
        }

        try {
            Process.setArgV0(processName);
        } catch (Throwable ignored) {
        }

        // Bring up liboh_adapter_bridge.so + OH IPC services BEFORE calling
        // SameAppSubProcessManager nativeInitChildProcess so RegisterNatives
        // has already bound the JNI table.
        try {
            OHEnvironment.initialize();
        } catch (Throwable t) {
            Log.e(TAG, "OHEnvironment.initialize() failed in " + processName, t);
            Runtime.getRuntime().halt(3);
            return;
        }

        if (!SameAppSubProcessManager.initChildRuntime(bundleName, processName, parentPid)) {
            Log.w(TAG, "parent pid=" + parentPid + " gone during startup of " + processName
                    + "; exiting cleanly");
            Runtime.getRuntime().halt(0);
            return;
        }

        try {
            HardwareRenderer.setIsolatedProcess(true);
        } catch (Throwable t) {
            Log.w(TAG, "HardwareRenderer.setIsolatedProcess failed: " + t);
        }

        installOhServiceManager();
        initializeMainlineFramework();
        installInputManagerGlobal();
        preloadCompatRules();
        configureVmRuntimeForPackage(bundleName);

        try {
            AdapterFontManager.ensureBuilt();
        } catch (Throwable t) {
            Log.w(TAG, "AdapterFontManager.ensureBuilt failed: " + t);
        }

        try {
            Looper.prepareMainLooper();
            Constructor<ActivityThread> ctor = ActivityThread.class.getDeclaredConstructor();
            ctor.setAccessible(true);
            ActivityThread thread = ctor.newInstance();
            Method attach = ActivityThread.class.getDeclaredMethod("attach", boolean.class, long.class);
            attach.setAccessible(true);
            attach.invoke(thread, Boolean.FALSE, Long.valueOf(0L));

            // Queue H.BIND_APPLICATION at head of main Looper BEFORE connecting to parent
            // so Application.onCreate() always runs before any scheduled service creation,
            // while already having sHostControlProxy live during Application.onCreate().
            AppSchedulerBridge.bindSubProcessApplication(thread, bundleName, processName);

            if (!SameAppSubProcessManager.connectChildToParent(
                    socketAddress, parentPid, bundleName, processName)) {
                Log.e(TAG, "failed to connect to parent pid=" + parentPid + "; halting");
                Runtime.getRuntime().halt(4);
                return;
            }

            if (adapter.core.GmsD2Feature.enabled()
                    && D2PeerIdentity.VENDING.equals(bundleName)
                    && (D2PeerIdentity.VENDING + ":background").equals(processName)) {
                new android.os.Handler(Looper.getMainLooper()).post(() -> {
                    try {
                        D2RemoteServiceBindings.start(
                                ActivityThread.currentApplication(), processName);
                    } catch (Throwable t) {
                        Log.w(TAG, "D2 listener start in " + processName + " failed: " + t);
                    }
                });
            }

            Log.i(TAG, "entering Looper.loop() for " + processName + " pid=" + Process.myPid());
            Looper.loop();
            Log.w(TAG, "Looper.loop() exited unexpectedly for " + processName);
        } catch (Throwable t) {
            Log.e(TAG, "fatal error in sub-process " + processName, t);
            Runtime.getRuntime().halt(5);
        }
    }

    private static void installOhServiceManager() {
        try {
            Object ohSm = Class.forName("adapter.core.OHServiceManager")
                    .getConstructor().newInstance();
            Field f = android.os.ServiceManager.class.getDeclaredField("sServiceManager");
            f.setAccessible(true);
            f.set(null, ohSm);
        } catch (Throwable t) {
            Log.e(TAG, "OHServiceManager install failed", t);
        }
    }

    /**
     * Mirror ZygoteInit.preload()'s mainline module and JCA setup in freshly
     * exec'd app_process64 sub-processes (which do not inherit Zygote's heap).
     * Without this, TelephonyFrameworkInitializer.getTelephonyServiceManager()
     * stays null and TelephonyManager.registerTelephonyCallback() NPEs.
     */
    private static void initializeMainlineFramework() {
        try {
            Method initMainline = ActivityThread.class.getDeclaredMethod("initializeMainlineModules");
            initMainline.setAccessible(true);
            initMainline.invoke(null);
            Log.i(TAG, "ActivityThread.initializeMainlineModules() done");
        } catch (Throwable t) {
            Log.w(TAG, "ActivityThread.initializeMainlineModules() failed: " + t);
        }
        try {
            Class<?> tfi = Class.forName("android.telephony.TelephonyFrameworkInitializer");
            Object cur = tfi.getMethod("getTelephonyServiceManager").invoke(null);
            if (cur == null) {
                Class<?> tsmClass = Class.forName("android.os.TelephonyServiceManager");
                Constructor<?> tsmCtor = tsmClass.getDeclaredConstructor();
                tsmCtor.setAccessible(true);
                Object tsm = tsmCtor.newInstance();
                tfi.getMethod("setTelephonyServiceManager", tsmClass).invoke(null, tsm);
                Log.i(TAG, "TelephonyFrameworkInitializer service manager initialized");
            }
        } catch (Throwable t) {
            Log.w(TAG, "TelephonyFrameworkInitializer fallback failed: " + t);
        }
        try {
            Method warmUp = Class.forName("com.android.internal.os.ZygoteInit")
                    .getDeclaredMethod("warmUpJcaProviders");
            warmUp.setAccessible(true);
            warmUp.invoke(null);
        } catch (Throwable t) {
            Log.w(TAG, "ZygoteInit.warmUpJcaProviders() failed: " + t);
        }
    }

    private static void installInputManagerGlobal() {
        try {
            Object adapter = Class.forName("adapter.window.InputManagerAdapter")
                    .getMethod("getInstance").invoke(null);
            Class<?> imgClass = Class.forName("android.hardware.input.InputManagerGlobal");
            Class<?> iimClass = Class.forName("android.hardware.input.IInputManager");
            Constructor<?> ctor = imgClass.getDeclaredConstructor(iimClass);
            ctor.setAccessible(true);
            Object img = ctor.newInstance(adapter);
            Field sInstance = imgClass.getDeclaredField("sInstance");
            sInstance.setAccessible(true);
            sInstance.set(null, img);
        } catch (Throwable t) {
            Log.w(TAG, "InputManagerGlobal install failed: " + t);
        }
    }

    /**
     * Unconditionally preload AOSP platform compat config rules into
     * {@code com.android.internal.compat.CompatibilityRules} in freshly exec'd
     * app_process64 sub-processes (which do not inherit Zygote's preloaded heap).
     * Without this, disabled-by-default AOSP 17 changes such as
     * {@code OVERRIDE_ENABLE_VIRTUAL_GAMEPAD (447093535)} default to enabled and
     * crash {@code ActivityThread.handleBindApplication} in
     * {@code WindowExtensionsHelper.initEmbedding}.
     */
    private static void preloadCompatRules() {
        try {
            Class<?> crClass = Class.forName("com.android.internal.compat.CompatibilityRules");
            Method getRules = crClass.getDeclaredMethod("getRules");
            getRules.setAccessible(true);
            android.util.LongSparseArray<?> rules =
                    (android.util.LongSparseArray<?>) getRules.invoke(null);
            if (rules == null || rules.size() == 0) {
                try {
                    Method loadSys = crClass.getDeclaredMethod("loadSystemRules");
                    loadSys.setAccessible(true);
                    loadSys.invoke(null);
                } catch (Throwable t1) {
                    Log.w(TAG, "CompatibilityRules.loadSystemRules() failed, trying ZygoteInit: " + t1);
                    Method preload = Class.forName("com.android.internal.os.ZygoteInit")
                            .getDeclaredMethod("preloadCompatConfig");
                    preload.setAccessible(true);
                    preload.invoke(null);
                }
                rules = (android.util.LongSparseArray<?>) getRules.invoke(null);
            }
            Log.i(TAG, "CompatibilityRules preloaded: count=" + (rules == null ? 0 : rules.size()));
        } catch (Throwable t) {
            Log.w(TAG, "preloadCompatRules failed", t);
        }
    }

    private static void configureVmRuntimeForPackage(String bundleName) {
        int targetSdk = 0;
        try {
            ApplicationInfo ai = AndroidPackageResolver.getApplicationInfo(bundleName, 0);
            if (ai != null && ai.targetSdkVersion > 0) {
                targetSdk = ai.targetSdkVersion;
            }
        } catch (Throwable t) {
            Log.w(TAG, "resolve targetSdk failed for " + bundleName + ": " + t);
        }
        try {
            if (targetSdk > 0) {
                VMRuntime.getRuntime().setTargetSdkVersion(targetSdk);
                long[] disabled = disabledCompatChangesFor(targetSdk);
                if (disabled.length > 0) {
                    VMRuntime.getRuntime().setDisabledCompatChanges(disabled);
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "VMRuntime targetSdk setup failed: " + t);
        }
    }

    private static long[] disabledCompatChangesFor(int targetSdk) {
        try {
            Class<?> crClass = Class.forName("com.android.internal.compat.CompatibilityRules");
            Method getRules = crClass.getDeclaredMethod("getRules");
            getRules.setAccessible(true);
            android.util.LongSparseArray<?> rules =
                    (android.util.LongSparseArray<?>) getRules.invoke(null);
            if (rules == null || rules.size() == 0) return new long[0];
            Method isEnabled = crClass.getDeclaredMethod("isChangeEnabled", long.class, int.class);
            isEnabled.setAccessible(true);
            long[] out = new long[rules.size()];
            int n = 0;
            for (int i = 0; i < rules.size(); i++) {
                long id = rules.keyAt(i);
                if (!Boolean.TRUE.equals(isEnabled.invoke(null, Long.valueOf(id), Integer.valueOf(targetSdk)))) {
                    out[n++] = id;
                }
            }
            long[] disabled = Arrays.copyOf(out, n);
            Arrays.sort(disabled);
            return disabled;
        } catch (Throwable t) {
            Log.w(TAG, "disabledCompatChangesFor failed", t);
            return new long[0];
        }
    }
}
