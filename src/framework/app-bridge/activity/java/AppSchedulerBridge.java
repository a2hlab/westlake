/*
 * AppSchedulerBridge.java
 *
 * Reverse bridge: OH IAppScheduler callbacks -> Android IApplicationThread.
 *
 * OH IAppScheduler is called by OH AppMgrService to notify the app process
 * of lifecycle transitions, memory events, and configuration changes.
 * This bridge converts those callbacks to Android IApplicationThread calls.
 *
 * Mapping:
 *   OH IAppScheduler -> Android IApplicationThread (app process lifecycle)
 *
 * Methods are categorized as:
 *   [BRIDGED]     - Mapped to Android equivalent
 *   [PARTIAL]     - Partially mapped (semantic gap)
 *   [STUB]        - No Android equivalent, handled internally
 *   [OH_ONLY]     - OH-specific, no Android counterpart
 */
package adapter.activity;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.servertransaction.ClientTransaction;
import android.app.servertransaction.LaunchActivityItem;
import android.app.servertransaction.ResumeActivityItem;
import android.app.servertransaction.DestroyActivityItem;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import adapter.core.AdapterLog;
import android.util.Log;

import adapter.activity.IntentWantConverter;
import adapter.activity.LifecycleAdapter;

public class AppSchedulerBridge {

    private static final String TAG = "OH_AppSchedulerBridge";
    private final Object mApplicationThread; // Android IApplicationThread proxy

    public AppSchedulerBridge(Object applicationThread) {
        mApplicationThread = applicationThread;
    }

    // G4 java probe (2026-08-06): at the time every managed-side log channel
    // went dark once the child entered ActivityThread (the liblog quiet-window
    // defect, fixed 2026-08-07), so diagnostics were routed through this
    // native, which is plain HiLogPrint.  The channel is kept for the stack
    // dumps (one line per call, see probeLog) but it now sits behind the
    // Adapter_Probe switch (default off): probeLog / probeLogStack return early
    // unless AdapterLog.probeOn(), i.e. "hilog -b D -T Adapter_Probe".
    // probeLog falls back to AdapterLog.i when the native is not registered.
    private static native void nativeLog(String msg);

    /** Public so other adapter packages (e.g. adapter.window) can emit probes on
     *  the HiLogPrint end, which an app cannot replace via __android_log_set_logger. */
    public static void probeLog(String msg) {
        // hilog drops whatever exceeds its per-message length, which silently ate
        // the stack traces handed to us as one multi-line string.  Emit one line
        // per call, capped so a runaway trace cannot flood the buffer.  Never
        // throws, the switch check included: it runs right after a launch is
        // enqueued, where a throw would read as a failed launch (T112).
        try {
            if (!AdapterLog.probeOn()) {
                return;  // Adapter_Probe switch, default off
            }
            if (msg != null && msg.indexOf('\n') >= 0) {
                String[] lines = msg.split("\n");
                int n = Math.min(lines.length, 60);
                for (int i = 0; i < n; i++) {
                    nativeLog(lines[i]);
                }
                if (lines.length > n) {
                    nativeLog("... (" + (lines.length - n) + " more lines)");
                }
            } else {
                nativeLog(msg);
            }
        } catch (Throwable t) {
            try { AdapterLog.i(TAG, msg); } catch (Throwable ignored) { }
        }
    }

    private static volatile boolean sWatchdogStarted = false;

    /**
     * Sample the main thread's stack from a side thread while the activity
     * launch transaction runs.  Diagnostic only: it never touches the launch
     * path, and each sample is one probeLog burst.
     */
    private static void startLaunchWatchdog() {
        if (sWatchdogStarted) return;
        sWatchdogStarted = true;
        final Thread main = android.os.Looper.getMainLooper().getThread();
        Thread t = new Thread(new Runnable() {
            @Override public void run() {
                // AMS fires LIFECYCLE_HALF_TIMEOUT at ~5 s and kills at ~10 s;
                // sample inside that window.
                int[] atMs = { 1500, 3000, 4500 };
                for (int ms : atMs) {
                    try { Thread.sleep(ms == 1500 ? 1500 : 1500); } catch (InterruptedException ie) { return; }
                    try {
                        StackTraceElement[] st = main.getStackTrace();
                        StringBuilder sb = new StringBuilder();
                        sb.append("[WD] main-thread stack @~").append(ms)
                          .append("ms state=").append(main.getState()).append('\n');
                        int n = Math.min(st.length, 25);
                        for (int i = 0; i < n; i++) {
                            sb.append("    at ").append(st[i]).append('\n');
                        }
                        probeLog(sb.toString());
                    } catch (Throwable ignored) { }
                }
            }
        }, "adapter-launch-wd");
        t.setDaemon(true);
        t.start();
    }

    /**
     * Print a throwable (message + full stack) through probeLog.
     * 2026-08-07: replaces printStackTrace(System.err) — fd 2 is /dev/null in
     * the app process, so every diagnostic written there was invisible and hid
     * real failures behind their harmless-looking successors (debug report
     * P5-10 / P5-12).
     */
    static void probeLogStack(Throwable t) {
        if (!AdapterLog.probeOn()) {
            return;
        }
        if (t == null) return;
        try {
            // One frame per record: hilog truncates a message at its first
            // newline, so printStackTrace()'s single multi-line string used to
            // reach the log as its first line only.
            Throwable c = t;
            for (int depth = 0; c != null && depth < 5; depth++) {
                probeLog((depth == 0 ? "  ex: " : "  caused by: ")
                        + c.getClass().getName() + ": " + c.getMessage());
                StackTraceElement[] st = c.getStackTrace();
                int limit = (st == null) ? 0 : Math.min(st.length, 20);
                for (int i = 0; i < limit; i++) {
                    probeLog("    at " + st[i]);
                }
                c = c.getCause();
            }
        } catch (Throwable ignored) {
            try { probeLog("probeLogStack failed for: " + t); } catch (Throwable ignored2) { }
        }
    }

    // Log any uncaught throwable through the working channel before the
    // platform KillApplicationHandler self-SIGKILLs the process.
    static {
        try {
            final Thread.UncaughtExceptionHandler prev =
                    Thread.getDefaultUncaughtExceptionHandler();
            Thread.setDefaultUncaughtExceptionHandler(
                    new Thread.UncaughtExceptionHandler() {
                @Override
                public void uncaughtException(Thread t, Throwable e) {
                    probeLog("[JPROBE] UNCAUGHT on " + t.getName() + ": "
                            + Log.getStackTraceString(e));
                    if (prev != null) {
                        prev.uncaughtException(t, e);
                    }
                }
            });
            probeLog("[JPROBE] uncaught-exception logger installed");
        } catch (Throwable t) {
            // never break <clinit>
        }
    }

    // G2.14i (2026-05-01): mirror OH MainThread::HandleForegroundApplication.
    //
    // C++ AppSchedulerAdapter::ScheduleForegroundApplication 收到 IAppScheduler IPC 后
    // 立刻调本方法。本方法 post 一个 Runnable 到 main Handler — 当前 IPC 同步返回让
    // AppMS 完成 foregroundingAbilityTokens_.insert(token)，下一轮 main looper iter
    // 才执行 Runnable，调 native nativeNotifyApplicationForegrounded(recordId)。
    //
    // 整链路用 main looper 串行同步，不需要任何 sleep / 时间窗口。对应 OH 标准客户端
    // main_thread.cpp:2826 HandleForegroundApplication 的"PostTask 到 main looper 后
    // 才调 appMgr_->ApplicationForegrounded"模式。
    private static native void nativeNotifyApplicationForegrounded(int recordId);

    /**
     * Issues the OH AttachAbilityThread IPC for a token. Registered via
     * RegisterNatives from appspawnx_runtime.cpp (this class lives in a
     * PathClassLoader jar, so JNI name resolution does not reach it).
     *
     * Must be called from the main looper AFTER the bind Runnable has run — OH
     * arms its FOREGROUND timeout while handling AttachAbilityThread, and in
     * OH's own ordering the application bind is already complete at that point.
     */
    private static native void nativeAttachAbilityThread(long ohTokenAddr);

    // T112: a launch that produced no Activity.  AbilityLifeCycleState values as
    // sent on the wire (lifecycle_state_info.h): the answers to OH's FOREGROUND_NEW,
    // and to the close that follows it (BACKGROUND_NEW, then INITIAL).
    static final int WIRE_FOREGROUND_FAILED = 8;
    static final int WIRE_BACKGROUND_NEW = 6;
    static final int WIRE_INITIAL = 0;

    // Registered next to nativeAttachAbilityThread: answered through this class
    // and the token held since ScheduleLaunchAbility, not through
    // ActivityClientControllerAdapter (a launch can fail because that class
    // does not link).
    private static native int nativeFailedLaunchTransitionDone(long ohTokenAddr, int wireState);
    private static native void nativeAbilityCleaned(long ohTokenAddr);

    /**
     * Answers OH's lifecycle request for a failed launch with {@code wireState}
     * (T112): FOREGROUND_FAILED makes UIAbilityLifecycleManager::DispatchForeground
     * remove the foreground timeout and close the ability; the close's
     * BACKGROUND_NEW and INITIAL are acknowledged as done (no Activity runs them).
     * Sent under the session record's lock, so once ScheduleCleanAbility removed
     * the session no stale answer goes out.
     */
    static void answerFailedLaunch(final long ohTokenAddr, final int wireState) {
        boolean sent = adapter.core.OhTokenRegistry.answerFailedLaunch(ohTokenAddr, () -> {
            int rc = nativeFailedLaunchTransitionDone(ohTokenAddr, wireState);
            AdapterLog.e(TAG, "launch failed: AbilityTransitionDone(" + wireState + ") for tokenAddr=0x"
                    + Long.toHexString(ohTokenAddr) + " rc=" + rc);
        });
        if (!sent) {
            AdapterLog.w(TAG, "launch failed: session 0x" + Long.toHexString(ohTokenAddr)
                    + " already cleaned, state " + wireState + " not answered");
        }
    }

    private static final java.util.concurrent.atomic.AtomicInteger sPendingForegroundRecordId =
            new java.util.concurrent.atomic.AtomicInteger(Integer.MIN_VALUE);
    private static final java.util.concurrent.atomic.AtomicInteger sSessionInfoWaiters =
            new java.util.concurrent.atomic.AtomicInteger(0);

    // r5g: Off-main-thread LOAD watchdog for heavy cold-start Android apps whose
    // handleBindApplication() (Application.onCreate + ContentProviders + multidex)
    // exceeds OHOS AMS's 5s LIFECYCLE_HALF_TIMEOUT / 10s LOAD_TIMEOUT.
    // Fast apps (<2.5s bind) cancel the watchdog and call nativeAttachAbilityThread
    // on the main looper unchanged; slow binds attach off-main-thread at 2.5s so
    // AMS cancels LOAD_TIMEOUT and transitions to FOREGROUND_NEW (covered by RC-05
    // OH-FgWatchdog) instead of SIGKILLing the app with APP_FREEZE.
    static final long OH_LOAD_WATCHDOG_DELAY_MS = 2500L;
    private static final long HEAVY_BIND_FG_FLUSH_DELAY_MS = 50L;
    static final long FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L;
    private static final java.util.concurrent.ScheduledExecutorService sLoadWatchdogExec =
            java.util.concurrent.Executors.newSingleThreadScheduledExecutor(r -> {
                Thread t = new Thread(r, "OH-LoadWatchdog");
                t.setDaemon(true);
                return t;
            });
    private static final java.util.concurrent.atomic.AtomicReference<java.util.concurrent.ScheduledFuture<?>>
            sFgNotifyWatchdog = new java.util.concurrent.atomic.AtomicReference<>();
    private static final java.util.concurrent.atomic.AtomicLong sFgNotifyWatchdogFlushedAtNs =
            new java.util.concurrent.atomic.AtomicLong(0L);
    private static final java.util.concurrent.ConcurrentHashMap<Long, java.util.concurrent.ScheduledFuture<?>>
            sLoadWatchdogs = new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, Boolean>
            sAttachedAbilityTokens = new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, Boolean>
            sLoadWatchdogFiredTokens = new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.atomic.AtomicInteger sHeavyBindActive =
            new java.util.concurrent.atomic.AtomicInteger(0);

    private static void cancelFgNotifyWatchdog() {
        java.util.concurrent.ScheduledFuture<?> prev = sFgNotifyWatchdog.getAndSet(null);
        if (prev != null) prev.cancel(false);
    }

    static boolean wasFgNotifyWatchdogFlushedRecently(long windowMs) {
        // r5m: When the r5g LOAD watchdog already spent 2.5s waiting for a heavy
        // cold-start bind, SceneBoard's ~5.0s ISession connect deadline is already
        // half elapsed; signal AbilitySchedulerBridge to use its 500ms fast FG
        // watchdog delay instead of stacking another 1800ms (>5.0s -> wsErr=1005).
        if (sHeavyBindActive.get() > 0) return true;
        long ts = sFgNotifyWatchdogFlushedAtNs.get();
        if (ts <= 0L) return false;
        long elapsedNs = System.nanoTime() - ts;
        return elapsedNs >= 0L && elapsedNs <= windowMs * 1_000_000L;
    }

    static void armLoadWatchdog(final long ohTokenAddr) {
        if (ohTokenAddr == 0L || sAttachedAbilityTokens.containsKey(ohTokenAddr)) return;
        java.util.concurrent.ScheduledFuture<?> prev = sLoadWatchdogs.remove(ohTokenAddr);
        if (prev != null) prev.cancel(false);
        java.util.concurrent.ScheduledFuture<?> fut = sLoadWatchdogExec.schedule(() -> {
            sLoadWatchdogs.remove(ohTokenAddr);
            attachAbilityOnce(ohTokenAddr, true);
        }, OH_LOAD_WATCHDOG_DELAY_MS, java.util.concurrent.TimeUnit.MILLISECONDS);
        sLoadWatchdogs.put(ohTokenAddr, fut);
    }

    static boolean attachAbilityOnce(final long ohTokenAddr, final boolean fromWatchdog) {
        if (ohTokenAddr == 0L) return false;
        java.util.concurrent.ScheduledFuture<?> prev = sLoadWatchdogs.remove(ohTokenAddr);
        if (prev != null) prev.cancel(false);
        if (sAttachedAbilityTokens.putIfAbsent(ohTokenAddr, Boolean.TRUE) != null) {
            return false;
        }
        if (fromWatchdog && sLoadWatchdogFiredTokens.putIfAbsent(ohTokenAddr, Boolean.TRUE) == null) {
            sHeavyBindActive.incrementAndGet();
            AdapterLog.i(TAG, "[r5g] LOAD watchdog fired: nativeAttachAbilityThread(token=0x"
                    + Long.toHexString(ohTokenAddr) + ") while main thread is still binding");
        }
        try {
            nativeAttachAbilityThread(ohTokenAddr);
        } catch (Throwable t) {
            probeLog("[B47-SLA] nativeAttachAbilityThread failed: " + t);
        }
        return true;
    }

    static void onMainReachedLaunchAbility(final long ohTokenAddr) {
        attachAbilityOnce(ohTokenAddr, false);
        if (ohTokenAddr != 0L && sLoadWatchdogFiredTokens.remove(ohTokenAddr) != null) {
            sHeavyBindActive.decrementAndGet();
        }
    }

    static void clearLoadWatchdogState(final long ohTokenAddr) {
        if (ohTokenAddr == 0L) return;
        java.util.concurrent.ScheduledFuture<?> prev = sLoadWatchdogs.remove(ohTokenAddr);
        if (prev != null) prev.cancel(false);
        sAttachedAbilityTokens.remove(ohTokenAddr);
        if (sLoadWatchdogFiredTokens.remove(ohTokenAddr) != null) {
            sHeavyBindActive.decrementAndGet();
        }
    }

    public static void notifyForegroundDeferred(final int recordId) {
        sPendingForegroundRecordId.set(recordId);
        cancelFgNotifyWatchdog();
        if (sSessionInfoWaiters.get() > 0 || sHeavyBindActive.get() > 0) {
            final boolean heavyBind = sSessionInfoWaiters.get() <= 0;
            Thread t = new Thread(() -> {
                if (heavyBind) {
                    try {
                        Thread.sleep(HEAVY_BIND_FG_FLUSH_DELAY_MS);
                    } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                    }
                }
                if (sPendingForegroundRecordId.compareAndSet(recordId, Integer.MIN_VALUE)) {
                    if (heavyBind) {
                        sFgNotifyWatchdogFlushedAtNs.getAndSet(System.nanoTime());
                    }
                    AdapterLog.i(TAG, (heavyBind ? "[r5g] heavy-bind" : "[r4y] waiter-active")
                            + " flush ApplicationForegrounded(recordId=" + recordId + ")");
                    nativeNotifyApplicationForegrounded(recordId);
                }
            }, "oh-fg-flush");
            t.setDaemon(true);
            t.start();
            return;
        }
        // r5h: Arm an off-main-thread fallback watchdog (1750ms < OHOS AMS 2500ms
        // LIFECYCLE_HALF_TIMEOUT) so warm BG->FG resumes whose main looper is briefly
        // blocked (e.g. D2 IPC, WebView, Unity) still deliver ApplicationForegrounded()
        // before AMS aborts the foreground transition with LIFECYCLE_TIMEOUT.
        // Normal fast apps (<1750ms) complete on the main looper and cancel this fallback.
        java.util.concurrent.ScheduledFuture<?> fallback = sLoadWatchdogExec.schedule(() -> {
            if (sPendingForegroundRecordId.compareAndSet(recordId, Integer.MIN_VALUE)) {
                sFgNotifyWatchdogFlushedAtNs.set(System.nanoTime());
                AdapterLog.i(TAG, "[r5h] fg-notify watchdog fired: ApplicationForegrounded(recordId="
                        + recordId + ")");
                nativeNotifyApplicationForegrounded(recordId);
            }
        }, FG_NOTIFY_WATCHDOG_DELAY_MS, java.util.concurrent.TimeUnit.MILLISECONDS);
        java.util.concurrent.ScheduledFuture<?> prevFallback = sFgNotifyWatchdog.getAndSet(fallback);
        if (prevFallback != null) prevFallback.cancel(false);

        Handler h = new Handler(Looper.getMainLooper());
        h.post(new Runnable() {
            @Override public void run() {
                if (sPendingForegroundRecordId.compareAndSet(recordId, Integer.MIN_VALUE)) {
                    cancelFgNotifyWatchdog();
                    sFgNotifyWatchdogFlushedAtNs.set(0L);
                    AdapterLog.i(TAG, "[G2.14i] main-looper iter: ApplicationForegrounded(recordId=" + recordId + ")");
                    nativeNotifyApplicationForegrounded(recordId);
                }
            }
        });
    }

    /**
     * r4y: Flush any queued ScheduleForegroundApplication ack before a trampoline
     * Activity waits for OH AMS's ScheduleAbilityTransaction(SessionInfo).
     */
    public static void flushPendingApplicationForegrounded() {
        cancelFgNotifyWatchdog();
        int recordId = sPendingForegroundRecordId.getAndSet(Integer.MIN_VALUE);
        if (recordId != Integer.MIN_VALUE) {
            AdapterLog.i(TAG, "[r4y] early flush ApplicationForegrounded(recordId=" + recordId + ")");
            nativeNotifyApplicationForegrounded(recordId);
        }
    }

    public static void beginSessionInfoWait() {
        sSessionInfoWaiters.incrementAndGet();
        flushPendingApplicationForegrounded();
    }

    public static void endSessionInfoWait() {
        sSessionInfoWaiters.decrementAndGet();
    }

    public static void enterSessionInfoWait() {
        beginSessionInfoWait();
    }

    public static void exitSessionInfoWait() {
        endSessionInfoWait();
    }

    // ============================================================
    // 方向 3 (B.39 真适配): OH IPC ScheduleLaunchApplication 路由
    //
    // OH AppMgr 在 AttachApplication 后会调 IAppScheduler.ScheduleLaunchApplication
    // (反向 callback)，这是 OH 端的 "app bind" 时机。AOSP 端等价路径是
    // IApplicationThread.bindApplication → H.BIND_APPLICATION → handleBindApplication。
    //
    // 因此真适配 = 把 OH ScheduleLaunchApplication 直接路由到 AOSP handleBindApplication。
    // 入口在 IPC 接口适配点 (C++ AppSchedulerAdapter::ScheduleLaunchApplication →
    // Java nativeOnScheduleLaunchApplication)。
    //
    // 此前在 nativeOnScheduleLaunchAbility 入口补 ensureBindApplication 是投机做法
    // (在错误的 IPC 接口点做 bind 等价工作); 已修正到本入口。
    // ============================================================

    /**
     * Static native entry called from C++ AppSchedulerAdapter::ScheduleLaunchApplication.
     *
     * Phase 1 (B.43, 2026-04-30): C++ side now passes 8-key OH Configuration as
     * flat String[] {k0,v0,...}. Java side uses OhApplicationInfoConverter +
     * OhConfigurationConverter + OhDisplayProvider + AppBindDataDefaults to
     * construct a fully-populated AppBindData per
     * doc/ability_manager_ipc_adapter_design.html §1.1.4 / §1.1.5.
     *
     * Reflection retained for AppBindData ctor + handleBindApplication invocation
     * (P2 work item: replace via aosp_patches public hook).
     */
    public static void nativeOnScheduleLaunchApplication(Object appThread,
                                                          String bundleName,
                                                          String processName,
                                                          int pid,
                                                          String[] ohConfigKv) {
        AdapterLog.i(TAG, "nativeOnScheduleLaunchApplication: bundle=" + bundleName
                + ", process=" + processName + ", pid=" + pid);

        // 2026-07-23: hand the bind to the main looper and return immediately.
        //
        // This entry is invoked on an OH IPC (binder) thread. Running the whole
        // of handleBindApplication inline here blocks that thread, and OH
        // delivers ScheduleLaunchAbility on the SAME thread right afterwards —
        // measured on gallery: ScheduleLaunchApplication 50.331 -> returns
        // 52.808 -> ScheduleLaunchAbility 52.809, all on tid 3363. So the
        // ability launch, and with it the AttachAbilityThread ACK that AMS waits
        // for, was gated on however long the app's bind took. gallery binds in
        // 2.5 s and survives; 今日头条 binds in ~16 s and AMS killed it at the
        // fixed 10 s LOAD_TIMEOUT before the ability IPC was ever dispatched.
        //
        // AOSP does exactly what we now do: IApplicationThread.bindApplication is
        // oneway and only does sendMessage(H.BIND_APPLICATION); the real work
        // happens on the main looper.
        //
        // AOSP 17 (2026-11-04): the bind now goes through the real
        // ApplicationThread.bindApplication, called HERE on the IPC thread just
        // as system_server's call lands on a binder thread in AOSP.  It does only
        // light preparation plus the cheap pre-message steps (service cache,
        // ApplicationSharedMemory / SystemFeaturesCache, core settings) and then
        // queues H.BIND_APPLICATION, so the IPC thread is still released quickly
        // (handleBindApplication itself runs on the main looper, as above).  It
        // must NOT be posted: a posted Runnable would queue BIND_APPLICATION only
        // when it runs, i.e. AFTER the doScheduleLaunchAbility Runnable that
        // nativeOnScheduleLaunchAbility posts right after this call returns, and
        // the Activity would launch into an unbound process.  Called
        // synchronously, BIND_APPLICATION is queued first and ordering against
        // the ability launch holds.
        try {
            ActivityThread activityThread = ActivityThread.currentActivityThread();
            if (activityThread == null) {
                probeLog("[B43-LA] ActivityThread.currentActivityThread() == null");
                return;
            }
            ensureBindApplication(activityThread, bundleName, processName, ohConfigKv);
        } catch (Throwable t) {
            probeLog("[B43-LA] FAILED: " + t);
            probeLogStack(t);
        }
    }

    /**
     * Prepare the bind arguments and call IApplicationThread.bindApplication.
     * Idempotent — only runs once per process.
     */
    private static volatile boolean sBindAppDone = false;

    /**
     * Guards the check-and-bind on the OH IPC thread (AOSP 17, 2026-11-04).
     * A dedicated lock, deliberately NOT the class lock: the 2026-08-19
     * deadlock came from `static synchronized` holding the AppSchedulerBridge
     * class lock across handleBindApplication -> Application.onCreate (Toutiao
     * Object.wait() there; same family as PI-20).  This lock never spans app
     * code: bindApplication only prepares and queues H.BIND_APPLICATION, and
     * handleBindApplication then runs on the main looper without it.
     */
    private static final Object sBindLock = new Object();

    /** Explicit process name override used by same-APK sub-processes (set before bindApplication). */
    private static volatile String sSubProcessNameOverride = null;

    /**
     * Bind a same-APK sub-process (e.g. {@code com.tencent.mm:push}) using the
     * standard {@link #ensureBindApplication} path with its explicit Android
     * process name. Keeps zero compile-time coupling to sub-process classes.
     */
    public static void bindSubProcessApplication(
            ActivityThread activityThread, String bundleName, String processName) {
        sSubProcessNameOverride = processName;
        ensureBindApplication(activityThread, bundleName, processName, null);
    }

    private static void ensureBindApplication(
            ActivityThread activityThread, String bundleName, String processName, String[] ohConfigKv) {
        synchronized (sBindLock) {
            ensureBindApplicationLocked(activityThread, bundleName, processName, ohConfigKv);
        }
    }

    private static void ensureBindApplicationLocked(
            ActivityThread activityThread, String bundleName, String processName, String[] ohConfigKv) {
        if (sBindAppDone) return;
        try {

            adapter.packagemanager.BmsInstallationIdentity m403BindIdentity =
                    adapter.core.GmsM403Runtime.beforeLookup(bundleName);

            // 1. Resolve ApplicationInfo via PackageManagerAdapter — already
            //    routes through OhApplicationInfoConverter (PackageInfoBuilder
            //    delegates to it), so flags/sourceDir/nativeLibraryDir/uid/
            //    targetSdk are populated correctly.
            android.content.pm.IPackageManager pm =
                    android.app.ActivityThread.getPackageManager();
            if (pm == null) {
                probeLog("[B43-BIND] FATAL: ActivityThread.getPackageManager() is null");
                return;
            }
            // AMS STOCK_PM_FLAGS = GET_SHARED_LIBRARY_FILES (ActivityManagerService :642): the app's shared libraries
            // (sharedLibraryFiles / sharedLibraryInfos) reach LoadedApk's class loader (R-ADP-076).
            android.content.pm.ApplicationInfo appInfo =
                    pm.getApplicationInfo(bundleName, android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES, 0);
            if (appInfo == null) {
                probeLog("[B43-BIND] FATAL: getApplicationInfo(" + bundleName + ") returned null");
                return;
            }


            // 2a. Application night override persisted by an earlier run of this
            //     package (UiModeManager.setApplicationNightMode), needed before the
            //     first Configuration is built.
            String nightNote = AppNightOverride.loadAtBind(appInfo.dataDir);
            if (nightNote != null) {
                AdapterLog.w(TAG, "[uimode] application night override: " + nightNote);
            }
            // 2b. Application locales persisted by an earlier run
            //     (LocaleManager.setApplicationLocales, R-ADP-052), same reason.
            String localeNote = AppLocaleOverride.loadAtBind(appInfo.dataDir);
            if (localeNote != null) {
                AdapterLog.w(TAG, "[locale] application locales: " + localeNote);
            }
            // 2c. The "AndroidKeyStore" JCA provider (R-ADP-068).  The zygote installed AOSP's keystore2
            //     provider pair (ZygoteInit.warmUpJcaProviders); there is no keystore2 on OH, so every use
            //     threw "Could not connect to Keystore service".  Replaced here, before any app code, by the
            //     software keystore keyed to this package's data dir (westlake installs its provider at the
            //     same point).  Its own failure must not stop the bind.
            try {
                AdapterLog.w(TAG, "[keystore] " + adapter.keystore.AndroidKeyStoreInstaller.installAtBind(
                        appInfo.dataDir));
            } catch (Throwable t) {
                AdapterLog.e(TAG, "[keystore] software AndroidKeyStore not installed", t);
            }
            // 2d. Point Mesa's disk shader cache at this app's own writable cache directory
            //     before any HWUI/EGL/OpenGL/Flutter/Unity thread initializes (OH libEGL_mesa.so
            //     otherwise defaults to /data/storage/el2/base/cache/ and disables disk caching
            //     with EACCES in Android app processes).
            try {
                AdapterLog.d(TAG, "[mesa-cache] " + MesaShaderCacheEnv.configureAtBind(appInfo.dataDir));
            } catch (Throwable t) {
                AdapterLog.w(TAG, "[mesa-cache] shader cache env setup skipped", t);
            }

            // 2. Build Android Configuration from OH key/value + display snapshot.
            // Inlined to avoid PathClassLoader cross-class resolution issue
            // (separate Oh* classes were ClassNotFoundException despite being
            // in same dex — root cause TBD; inlining unblocks Phase 1).
            DisplaySnapshot disp = getDisplaySnapshot();
            android.content.res.Configuration cfg = buildConfiguration(ohConfigKv, disp);
            sCurrentConfiguration = new android.content.res.Configuration(cfg);
            // Full OH configuration of this process; runtime pushes are diffs
            // merged into it (Runtime_Configuration_Change_design.html 4.3).
            OhConfigurationState.init(ohConfigKv);

            // 3. AOSP 17: bind through the real IApplicationThread.bindApplication
            //    instead of building AppBindData by reflection and invoking the
            //    private handleBindApplication.  The real entry also runs the
            //    steps that precede BIND_APPLICATION (ServiceManager cache,
            //    ApplicationSharedMemory + SystemFeaturesCache, setCoreSettings,
            //    compat override scale / camera compat), which the reflective
            //    path skipped; ApplicationSharedMemory.getInstance() throws when
            //    it was never initialized.  Arguments follow the §1.1.4 strategy
            //    table, in bindApplication's parameter order.
            String processNameForBind = D2RemoteServiceBindings.processNameForBind(
                    bundleName, processName, appInfo);
            String subOverride = sSubProcessNameOverride;
            if (subOverride != null && !subOverride.isEmpty()) {
                processNameForBind = subOverride;
            } else {
                processNameForBind = resolveInitialBindProcessName(bundleName, processNameForBind);
            }
            // Native conformance (2026-08-24): ProviderInfo[] straight from the
            // real AOSP PackageParser (AndroidPackageResolver via the BCP
            // PackageManagerAdapter); appInfo already carries manifest
            // semantics + device paths, nothing is "enriched" by hand here.
            // Enabled providers only, highest initOrder first, as AOSP
            // generateApplicationProvidersLocked (a provider declared
            // android:enabled="false" is never instantiated).  All of them run
            // in this one process: see getProvidersForBind for the difference.
            java.util.List<android.content.pm.ProviderInfo> realProviders =
                    deduplicateBindProviders(
                            adapter.packagemanager.PackageManagerAdapter.getProvidersForBind(
                                    bundleName, processNameForBind));
            // RC-11: Match AOSP ContentProviderHelper.generateApplicationProvidersLocked():
            // only instantiate ContentProviders whose declared android:process belongs to this
            // process so foreign/remote process providers (e.g. ":remote", ":foreign") are not
            // instantiated in the main process.
            if (processNameForBind != null && !processNameForBind.isEmpty() && !realProviders.isEmpty()) {
                java.util.List<android.content.pm.ProviderInfo> sameProcess =
                        new java.util.ArrayList<>(realProviders.size());
                for (android.content.pm.ProviderInfo p : realProviders) {
                    if (p == null) continue;
                    String pProc = (p.processName != null && !p.processName.isEmpty())
                            ? p.processName : bundleName;
                    pProc = adapter.activity.D2ServiceRouter.hostProcess(
                            adapter.core.GmsD2Feature.enabled(), bundleName, pProc);
                    if (processNameForBind.equals(pProc)) {
                        sameProcess.add(p);
                    }
                }
                realProviders = sameProcess;
            }
            // CP-race fix (2026-08-18): register own-app authorities BEFORE any
            // component code can acquire them.  An acquire that races ahead of
            // ActivityThread.installContentProviders now gets a canRunHere
            // info-only holder (registry branch 2) instead of a dead OH bridge.
            adapter.contentprovider.ContentProviderRegistry.getInstance()
                    .registerOwnAppProviders(realProviders);

            // Debug derived from appInfo.flags FLAG_DEBUGGABLE (set by converter).
            int debugMode = (appInfo.flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0
                    ? 1 /* DEBUG_ON */ : 0 /* DEBUG_OFF */;
            // P2 §1.1.4.5: persistent — derive from FLAG_PERSISTENT (set by
            // applyManifestFieldsToAppInfoLocal when manifest application
            // android:persistent=true), since OH applicationInfo.keepAlive
            // semantics align. Almost always false for 3rd-party Apps.
            boolean persistent = (appInfo.flags & android.content.pm.ApplicationInfo.FLAG_PERSISTENT) != 0;
            // P2 (2026-04-30, B.45): coreSettings, consumed by setCoreSettings
            // before BIND_APPLICATION and then by handleBindApplication
            // (Settings.System.TIME_12_24 -> DateFormat 12/24h pref) and
            // updateDebugViewAttributeState (Settings.Global keys).  Spec:
            // ability_manager_ipc_adapter_design §1.1.4.6.  Real values come from
            // OH ohos.system.hour in ohConfigKv; other keys stay absent, which
            // AOSP handles (locale-default 12/24, debug view attrs disabled).
            android.os.Bundle coreSettings = buildCoreSettings(ohConfigKv);
            // The adapter plays the AMS role for ApplicationSharedMemory.
            java.io.FileDescriptor sharedMemoryFd = createApplicationSharedMemory(pm);

            android.app.IApplicationThread appThread = activityThread.getApplicationThread();
            adapter.core.GmsM403Runtime.beforeBind(m403BindIdentity, appInfo, processNameForBind);
            appThread.bindApplication(
                    processNameForBind,
                    appInfo,
                    null,     // sdkSandboxClientAppVolumeUuid: SdkSandbox A_ONLY_NULL
                    null,     // sdkSandboxClientAppPackage
                    false,    // isSdkInSandbox
                    android.content.pm.ProviderInfoList.fromList(realProviders),
                    null,     // instrumentationName: Instrumentation A_ONLY_NULL
                    null,     // profilerInfo
                    null,     // instrumentationArgs
                    null,     // instrumentationWatcher
                    null,     // instrumentationUiConnection
                    debugMode,
                    false,    // enableBinderTracking
                    false,    // trackAllocation
                    false,    // isRestrictedBackupMode
                    persistent,
                    cfg,
                    // compatInfo: real-derived from appInfo + cfg (inlined defaults).
                    buildCompatInfo(appInfo, cfg),
                    // services: null = no ServiceManager cache seeded; adapter
                    // services resolve through OHServiceManager, as before.
                    null,
                    coreSettings,
                    buildSerialDefault(appInfo),
                    // Autofill / ContentCapture: A_ONLY_SYNTH — disabled but non-null.
                    buildDisabledAutofillOptions(),
                    buildDisabledContentCaptureOptions(),
                    // disabledCompatChanges: empty is AOSP-equivalent here.  Defaults
                    // (@Disabled, enableSinceTargetSdk) come from the rules Zygote
                    // preloads from $ANDROID_ROOT/etc/compatconfig (CompatibilityRules);
                    // AMS only sends per-app overrides on top (CompatConfig.
                    // getDisabledChanges diffs out what the preloaded rules disable).
                    // OH has no per-app compat override store -- gap in the design doc.
                    new long[0],
                    new long[0],  // enabledCompatChanges (17)
                    new long[0],  // loggableCompatChanges (17): no statsd logging
                    false,        // logChangeChecksToStatsD (17)
                    // The serialized system font map, produced once in the zygote
                    // before the first fork and inherited here (AdapterFontManager;
                    // on AOSP it comes from FontManagerService through
                    // bindApplication).  It makes handleBindApplication take
                    // Typeface.setSystemFontMap(sharedMemory), the only path that
                    // reaches nativeAddFontCollections and populates minikin's
                    // global font table; with null it falls through to
                    // loadPreinstalledSystemFontMap, leaving
                    // SystemFonts.getAvailableFonts() and the NDK font APIs empty.
                    // AdapterFontManager returns null when its build failed, and
                    // the AOSP fallback then applies unchanged.
                    com.android.internal.os.AdapterFontManager.getSharedMemory(),
                    sharedMemoryFd,  // applicationSharedMemoryFd (17), read-only
                    android.os.SystemClock.elapsedRealtime(),
                    android.os.SystemClock.uptimeMillis());

            sBindAppDone = true;
            if (sSubProcessNameOverride != null) return;
            if(adapter.core.GmsM403Flags.manifestReceivers()) {
                new android.os.Handler(android.os.Looper.getMainLooper()).post(()->adapter.broadcast.T149AndroidRuntime.publishOwnReceivers());
            }
            if (adapter.core.GmsD2Feature.enabled()) {
                new android.os.Handler(android.os.Looper.getMainLooper()).post(
                        () -> adapter.account.AccountManagerAdapter.getInstance().publishD2AccountEndpointIfOwner());
            }

            // W9 (2026-05-18, DISABLED 2026-05-18):
            //
            // Originally registered OH INACTIVE heartbeat callback (onActivityStarted
            // → AbilityTransitionDone(token, INACTIVE=1)) here. Disabled after hilog
            //实证:
            //   1. rc=22 redundant — by the time onStart-done fires, OH AMS state
            //      machine is already past INACTIVE (driven by AttachAbilityThread
            //      §4.1.4 msg 9 + ApplicationForegrounded msg 7 → ACTIVE state).
            //      AMS rejects regression with ERR_INVALID_VALUE. §4.1.8 W7 covers
            //      this tolerance.
            //   2. UI regression — callback registration introduced a starting-window
            //      timing issue: white block briefly covers Activity UI shortly after
            //      first frame draw.
            //
            // Code paths preserved (LifecycleAdapter.registerInactiveHeartbeatCallback /
            // OhInactiveHeartbeatCallbacks / ActivityClientControllerAdapter.reportInactive
            // HeartbeatForToken) for documentation + future re-enable if OH state machine
            // timing changes. To re-enable: uncomment the block below.
            //
            // try {
            //     android.app.Application app = activityThread.getApplication();
            //     if (app != null) {
            //         LifecycleAdapter.getInstance().registerInactiveHeartbeatCallback(app);
            //     }
            // } catch (Throwable t) {
            //     probeLog("[B43-BIND] W9 register INACTIVE heartbeat failed: " + t);
            // }
        } catch (Throwable t) {
            probeLog("[B43-BIND] ensureBindApplication FAILED: " + t);
            probeLogStack(t);
            // Don't mark done — let next ScheduleLaunchAbility retry.
        }
    }

    /**
     * [r5d] On OH, ScheduleLaunchApplication always sends the bundle name as the
     * initial process name even when every enabled ACTION_MAIN + CATEGORY_LAUNCHER
     * activity of a multi-process Android app declares a same-package sub-process
     * (e.g. Google Search's SearchActivity -> GoogleAppActivity in ":googleapp").
     * When binding the default process of a non-GMS-triad package, adopt that
     * uniform launcher sub-process so multiprocess Application/Hilt graphs and
     * same-process ContentProviders bind for the actual UI process.
     */
    static String resolveInitialBindProcessName(String bundleName, String defaultProcess) {
        if (bundleName == null || bundleName.isEmpty() || !bundleName.equals(defaultProcess)) {
            return defaultProcess;
        }
        if ("com.google.android.gms".equals(bundleName)
                || "com.google.android.gsf".equals(bundleName)
                || "com.android.vending".equals(bundleName)) {
            return defaultProcess;
        }
        try {
            String launcherSubProc =
                    adapter.packagemanager.AndroidPackageResolver.queryUniformLauncherSubProcess(
                            bundleName);
            if (launcherSubProc != null
                    && launcherSubProc.startsWith(bundleName + ":")
                    && launcherSubProc.length() > bundleName.length() + 1) {
                AdapterLog.i(TAG, "bindApplication: adopting uniform launcher sub-process "
                        + launcherSubProc + " for " + bundleName);
                return launcherSubProc;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "bindApplication: launcher sub-process lookup failed for "
                    + bundleName, t);
        }
        return defaultProcess;
    }

    /**
     * RC-44: Match AOSP {@code ContentProviderHelper.generateApplicationProvidersLocked()}
     * and {@code ComponentResolverBase.addProvidersLocked()}: each semicolon-separated
     * authority segment may only be claimed by the first enabled provider in
     * {@code initOrder}/manifest order. Any subsequent provider whose authorities are all
     * already claimed (e.g. a library-merged {@code FileProvider} duplicate stripped by R8)
     * is skipped so {@code ActivityThread.installContentProviders()} never instantiates it
     * and {@code ContentProviderRegistry.registerOwnAppProviders()} never overwrites the
     * winning provider. Partially overlapping providers are cloned via
     * {@link android.content.pm.ProviderInfo#ProviderInfo(android.content.pm.ProviderInfo)}
     * so cached {@code ProviderInfo} instances are never mutated in place.
     */
    static java.util.List<android.content.pm.ProviderInfo> deduplicateBindProviders(
            java.util.List<android.content.pm.ProviderInfo> rawProviders) {
        java.util.List<android.content.pm.ProviderInfo> out = new java.util.ArrayList<>();
        if (rawProviders == null || rawProviders.isEmpty()) {
            return out;
        }
        java.util.HashSet<String> claimedAuthorities = new java.util.HashSet<>();
        for (android.content.pm.ProviderInfo p : rawProviders) {
            if (p == null) continue;
            android.content.pm.ProviderInfo effective = p;
            if (p.authority != null && !p.authority.isEmpty()) {
                String[] segs = p.authority.split(";");
                StringBuilder kept = new StringBuilder();
                boolean hadNonEmpty = false;
                for (String rawSeg : segs) {
                    String seg = rawSeg.trim();
                    if (seg.isEmpty()) continue;
                    hadNonEmpty = true;
                    if (claimedAuthorities.add(seg)) {
                        if (kept.length() > 0) kept.append(';');
                        kept.append(seg);
                    }
                }
                if (hadNonEmpty && kept.length() == 0) {
                    AdapterLog.w(TAG, "RC-44 Skipping duplicate-authority provider at bind: "
                            + p.name + " (already claimed: " + p.authority + ")");
                    continue;
                }
                if (hadNonEmpty) {
                    String normalized = kept.toString();
                    if (!normalized.equals(p.authority)) {
                        effective = new android.content.pm.ProviderInfo(p);
                        effective.authority = normalized;
                    }
                }
            }
            out.add(effective);
        }
        return out;
    }

    /**
     * Writer side of ApplicationSharedMemory.  On AOSP, system_server creates
     * one mutable region, fills it and hands every app a read-only fd through
     * bindApplication (ActivityManagerService ctor + bindApplication).  The
     * adapter has no system_server, so it plays that role in-process: the
     * mutable writer is kept here for the process lifetime, the app side maps
     * the read-only fd inside bindApplication.
     *
     * Contents:
     *   system features cache  SDK features (PackageManager FEATURE_* constants)
     *                          answered by the same IPackageManager.hasSystemFeature
     *                          the app would otherwise reach over IPC, so the cache
     *                          and the adapter never disagree.  Version 0 = an
     *                          unversioned FeatureInfo; the adapter knows no
     *                          per-feature versions (registered simplification).
     *   animator scale         1.0, the AOSP default of ANIMATOR_DURATION_SCALE
     *                          (no OH setting is mapped yet).
     *   device upgrading       false.
     *   network time           left unset: AOSP then throws DateTimeException
     *                          ("No network time available"), the honest answer.
     * Unverified: the system nonce block is per process here, not shared across
     * processes as on AOSP (PropertyInvalidatedCache impact to check in U6).
     */
    private static com.android.internal.os.ApplicationSharedMemory sSharedMemoryWriter;

    private static java.io.FileDescriptor createApplicationSharedMemory(
            android.content.pm.IPackageManager pm) throws Exception {
        com.android.internal.os.ApplicationSharedMemory writer =
                com.android.internal.os.ApplicationSharedMemory.create();
        java.util.ArrayList<android.content.pm.FeatureInfo> available = new java.util.ArrayList<>();
        int sdkFeatures = 0;
        for (java.lang.reflect.Field f : android.content.pm.PackageManager.class.getFields()) {
            if (f.getType() != String.class
                    || !java.lang.reflect.Modifier.isStatic(f.getModifiers())
                    || !f.getName().startsWith("FEATURE_")) {
                continue;
            }
            String name = (String) f.get(null);
            if (name == null
                    || android.content.pm.PackageManager.maybeGetSdkFeatureIndex(name) < 0) {
                continue;
            }
            sdkFeatures++;
            if (pm.hasSystemFeature(name, 0)) {
                android.content.pm.FeatureInfo fi = new android.content.pm.FeatureInfo();
                fi.name = name;
                available.add(fi);
            }
        }
        writer.writeSystemFeaturesCache(
                new android.content.pm.SystemFeaturesCache(available).getSdkFeatureVersions());
        writer.setCurrentAnimatorScale(1.0f);
        writer.setIsDeviceUpgrading(false);
        java.io.FileDescriptor readOnly = writer.getReadOnlyFileDescriptor();
        sSharedMemoryWriter = writer;
        probeLog("[B43-BIND] ApplicationSharedMemory ready: sdkFeatures=" + sdkFeatures
                + " available=" + available.size());
        return readOnly;
    }

    // ============================================================
    // Inlined helpers (formerly Oh*Converter / *Provider / *Defaults).
    // Inlined into this class because separate classes in same dex/jar
    // hit ClassNotFoundException on PathClassLoader resolution — root
    // cause TBD. Authoritative field-mapping spec:
    // doc/ability_manager_ipc_adapter_design.html §1.1.4 / §1.1.5
    // ============================================================

    static final class DisplaySnapshot {
        int widthPx, heightPx, densityDpi, rotation;
        float density;
        boolean valid;
    }

    /**
     * The real default display.  No invented fallback (the former 1280x720 /
     * 320 dpi): DisplayManagerAdapter already waits for OH's display within a
     * bound (V7) and throws IllegalStateException when there is none, which
     * propagates (Runtime_Configuration_Change_design.html 4.4).
     */
    private static DisplaySnapshot getDisplaySnapshot() {
        DisplaySnapshot s = new DisplaySnapshot();
        android.view.DisplayInfo info;
        try {
            info = adapter.window.DisplayManagerAdapter.getInstance().getDisplayInfo(0);
        } catch (android.os.RemoteException e) {
            throw new IllegalStateException("default display query failed", e);
        }
        if (info == null) throw new IllegalStateException("no default display");
        s.widthPx  = info.appWidth > 0 ? info.appWidth : info.logicalWidth;
        s.heightPx = info.appHeight > 0 ? info.appHeight : info.logicalHeight;
        s.densityDpi = info.logicalDensityDpi;
        s.density = s.densityDpi / 160f;
        s.rotation = info.rotation;
        s.valid = (s.widthPx > 0 && s.heightPx > 0 && s.densityDpi > 0);
        if (!s.valid) {
            throw new IllegalStateException("default display incomplete: " + s.widthPx + "x"
                    + s.heightPx + " dpi=" + s.densityDpi);
        }
        return s;
    }

    /**
     * Android global configuration from the current full OH configuration and
     * the current display -- the same converter as the launch path, used for
     * runtime changes (OH configuration diff, display density).
     */
    static android.content.res.Configuration buildConfigurationFromOhState() {
        return buildConfiguration(OhConfigurationState.snapshot(), getDisplaySnapshot());
    }

    /**
     * Rebuild this process's configuration from the current OH state and push it
     * (the runtime-change path), for a change made in this process rather than
     * by OH: UiModeManager.setApplicationNightMode.  The configuration is built on
     * the main thread when the post runs, not on the caller's thread, so a
     * snapshot taken before a concurrent OH configuration merge cannot be
     * dispatched after it (#37 R1 F7).
     */
    public static void redispatchConfiguration(final String why) {
        redispatchConfiguration(why, null);
    }

    /**
     * As above, then runs {@code after} on the main thread once the new configuration has been
     * dispatched (the ClientTransaction is queued before it), or once it turned out unchanged
     * or could not be built -- LocaleManager.setApplicationLocales notifies after the commit.
     */
    public static void redispatchConfiguration(final String why, final Runnable after) {
        new Handler(Looper.getMainLooper()).post(() -> {
            android.content.res.Configuration cfg;
            try {
                cfg = buildConfigurationFromOhState();
            } catch (RuntimeException e) {
                AdapterLog.e(TAG, why + ": cannot build configuration", e);
                if (after != null) after.run();
                return;
            }
            ConfigurationChangeDispatcher.onGlobalConfiguration(cfg, why, after);
        });
    }

    /**
     * The global configuration without this package's application night override and application locales
     * (IActivityManager.getConfiguration returns the global configuration in AOSP;
     * the package override applies to the package's own resources only).
     */
    public static android.content.res.Configuration globalConfiguration() {
        android.content.res.Configuration c = currentConfiguration();
        if (AppNightOverride.current() != AppNightOverride.UI_MODE_NIGHT_UNDEFINED) {
            int global = adapter.uimode.UiModeTypes.globalUiMode(
                    OhConfigurationState.get("ohos.system.colorMode"),
                    OhConfigurationState.get("const.build.characteristics"));
            c.uiMode = (c.uiMode & ~AppNightOverride.UI_MODE_NIGHT_MASK)
                    | (global & AppNightOverride.UI_MODE_NIGHT_MASK);
        }
        if (!AppLocaleOverride.currentLocales().isEmpty()) {
            // the OH system locale, as buildConfiguration derives it without the override
            java.util.Locale loc = parseLocale(OhConfigurationState.get("ohos.system.locale"),
                    OhConfigurationState.get("ohos.system.language"));
            setLocalesReflectively(c, new android.os.LocaleList(loc), loc);
        }
        return c;
    }

    private static volatile boolean sRtlNoted;


    /** cfg's mLocaleList + locale without Configuration.setLocales (its ICU layout-direction lookup fails on OH, B42). */
    private static void setLocalesReflectively(android.content.res.Configuration cfg,
            android.os.LocaleList ll, java.util.Locale loc) {
        try {
            java.lang.reflect.Field fLocaleList =
                    android.content.res.Configuration.class.getDeclaredField("mLocaleList");
            fLocaleList.setAccessible(true);
            fLocaleList.set(cfg, ll);
            java.lang.reflect.Field fLocale =
                    android.content.res.Configuration.class.getDeclaredField("locale");
            fLocale.setAccessible(true);
            fLocale.set(cfg, loc);
        } catch (Throwable t) {
            probeLog("[B43] reflect-set mLocaleList failed: " + t);
        }
    }

    /** ConfigurationChangeDispatcher: the global configuration it just pushed. */
    static void setCurrentConfiguration(android.content.res.Configuration cfg) {
        sCurrentConfiguration = new android.content.res.Configuration(cfg);
    }

    /** Configuration.seq monotonic counter (§1.1.4.4 P1 A_ONLY_SYNTH). */
    /** The Configuration built from OH system config + display at bind (IActivityManager.getConfiguration). */
    private static volatile android.content.res.Configuration sCurrentConfiguration;

    public static android.content.res.Configuration currentConfiguration() {
        android.content.res.Configuration c = sCurrentConfiguration;
        if (c != null) return new android.content.res.Configuration(c);
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            if (at != null && at.getConfiguration() != null) {
                return new android.content.res.Configuration(at.getConfiguration());
            }
        } catch (Throwable ignored) { }
        return new android.content.res.Configuration(
                android.content.res.Resources.getSystem().getConfiguration());
    }

    private static final java.util.concurrent.atomic.AtomicInteger sConfigSeq =
            new java.util.concurrent.atomic.AtomicInteger(1);

    /**
     * Next Configuration.seq for a configuration handed to this process's
     * client code (bind / launch here, IWindow.resized and relayout in
     * WindowSessionAdapter).  One monotonic counter per process, the role
     * ActivityTaskManagerService.increaseConfigurationSeqLocked plays in AOSP:
     * ResourcesManager.applyConfigurationToResourcesLocked and
     * ActivityThread.handleActivityConfigurationChanged drop any configuration
     * whose seq is not newer than the one they hold, so a pushed configuration
     * that copies the current seq is silently ignored.
     */
    public static int nextConfigSeq() {
        return sConfigSeq.getAndIncrement();
    }

    private static android.content.res.Configuration buildConfiguration(
            String[] kv, DisplaySnapshot disp) {
        android.content.res.Configuration cfg = new android.content.res.Configuration();
        cfg.setToDefaults();
        cfg.seq = sConfigSeq.getAndIncrement();

        // Locale (must non-empty — handleBindApplication 6782 LocaleList.setDefault rejects empty)
        // 不走 cfg.setLocales —— 它内部 setLayoutDirection → TextUtils.ICU 在 OH 上
        // ICU data 未注入会抛 MissingResourceException (project_b42 已知 blocker).
        // 反射设 mLocaleList + locale + screenLayout 的 LAYOUTDIR_LTR bit (本地化为
        // 主流 LTR 语言，不依赖 ICU 检测).
        String localeTag = kvGet(kv, "ohos.system.locale");
        String langOnly  = kvGet(kv, "ohos.system.language");
        java.util.Locale loc = parseLocale(localeTag, langOnly);
        android.os.LocaleList ll = new android.os.LocaleList(loc);
        // This package's LocaleManager.setApplicationLocales override (R-ADP-052):
        // AOSP's package configuration replaces the global locales with it; an
        // empty list is no override, which leaves the OH locale as it was.
        String appLocales = AppLocaleOverride.currentLocales();
        if (!appLocales.isEmpty()) {
            android.os.LocaleList over = android.os.LocaleList.forLanguageTags(appLocales);
            if (!over.isEmpty()) {
                ll = over;
                loc = over.get(0);
                if (!sRtlNoted && AppLocaleOverride.hasRtlTag(appLocales)) {
                    sRtlNoted = true;
                    AdapterLog.w(TAG, "[PARTIAL] locale S3 - the layout direction is not derived from the application "
                            + "locales (" + appLocales + "): Configuration.setLayoutDirection needs ICU, which is not "
                            + "available on OH (B42), so an RTL application locale lays out LTR");
                }
            }
        }
        setLocalesReflectively(cfg, ll, loc);

        // Font scale
        cfg.fontScale = parseFloat(kvGet(kv, "ohos.system.fontSizeScale"), 1.0f);

        // Density / screen geometry / WindowConfiguration from the display
        // snapshot, through the single builder shared with the relayout and
        // resized configurations (WindowSessionAdapter) so all three agree.
        // Leaving windowConfiguration empty made ViewRootImpl.setView compute
        // an empty frame and WindowMetrics report 0x0 (report PI-68).
        adapter.window.DisplayConfigurationBuilder.apply(
                cfg, disp.widthPx, disp.heightPx, disp.densityDpi, disp.rotation);

        // screenLayout
        int screenLayout = android.content.res.Configuration.SCREENLAYOUT_LAYOUTDIR_LTR;
        int sw = cfg.smallestScreenWidthDp;
        if (sw >= 720) screenLayout |= android.content.res.Configuration.SCREENLAYOUT_SIZE_XLARGE;
        else if (sw >= 600) screenLayout |= android.content.res.Configuration.SCREENLAYOUT_SIZE_LARGE;
        else if (sw >= 480) screenLayout |= android.content.res.Configuration.SCREENLAYOUT_SIZE_NORMAL;
        else screenLayout |= android.content.res.Configuration.SCREENLAYOUT_SIZE_SMALL;
        float lr = (float) Math.max(disp.widthPx, disp.heightPx)
                  / Math.min(disp.widthPx, disp.heightPx);
        screenLayout |= lr >= 1.6f
                ? android.content.res.Configuration.SCREENLAYOUT_LONG_YES
                : android.content.res.Configuration.SCREENLAYOUT_LONG_NO;
        cfg.screenLayout = screenLayout;

        // uiMode: night from colorMode, type from const.build.characteristics
        // (UiModeTypes, shared with the uimode service), then this package's
        // UiModeManager.setApplicationNightMode override (AOSP applies it as a
        // package configuration override on top of the global night bits).
        // Without an override uiMode is exactly the global value.
        int uiMode = AppNightOverride.apply(
                adapter.uimode.UiModeTypes.globalUiMode(kvGet(kv, "ohos.system.colorMode"),
                        kvGet(kv, "const.build.characteristics")),
                AppNightOverride.current());
        cfg.uiMode = uiMode;

        // mcc/mnc
        cfg.mcc = parseInt(kvGet(kv, "ohos.system.mcc"), 0);
        cfg.mnc = parseInt(kvGet(kv, "ohos.system.mnc"), 0);

        // P2 §1.1.4.4: touchscreen / keyboard / navigation true derivation
        // OH input.pointer.device == "true" => touch-capable phone-like; otherwise
        // desktop/TV-style with no touch but external input.
        String pointerDev = kvGet(kv, "input.pointer.device");
        boolean hasPointer = pointerDev == null || Boolean.parseBoolean(pointerDev);
        if (hasPointer) {
            cfg.touchscreen = android.content.res.Configuration.TOUCHSCREEN_FINGER;
            cfg.keyboard = android.content.res.Configuration.KEYBOARD_NOKEYS;
            cfg.keyboardHidden = android.content.res.Configuration.KEYBOARDHIDDEN_NO;
            cfg.navigation = android.content.res.Configuration.NAVIGATION_NONAV;
            cfg.navigationHidden = android.content.res.Configuration.NAVIGATIONHIDDEN_YES;
        } else {
            cfg.touchscreen = android.content.res.Configuration.TOUCHSCREEN_NOTOUCH;
            cfg.keyboard = android.content.res.Configuration.KEYBOARD_QWERTY;
            cfg.keyboardHidden = android.content.res.Configuration.KEYBOARDHIDDEN_NO;
            cfg.navigation = android.content.res.Configuration.NAVIGATION_DPAD;
            cfg.navigationHidden = android.content.res.Configuration.NAVIGATIONHIDDEN_NO;
        }

        probeLog("[B43] Configuration: locale=" + loc + " fontScale=" + cfg.fontScale
                + " densityDpi=" + cfg.densityDpi + " orient=" + cfg.orientation
                + " uiMode=0x" + Integer.toHexString(cfg.uiMode)
                + " " + adapter.window.DisplayConfigurationBuilder.describe(cfg));
        return cfg;
    }

    private static java.util.Locale parseLocale(String tag, String langOnly) {
        String s = (tag != null && !tag.isEmpty()) ? tag : langOnly;
        if (s != null && !s.isEmpty()) {
            try {
                java.util.Locale l = java.util.Locale.forLanguageTag(s);
                if (l != null && !l.getLanguage().isEmpty()) return l;
            } catch (Throwable ignored) {}
        }
        java.util.Locale def = java.util.Locale.getDefault();
        if (def == null || def.getLanguage().isEmpty()) def = java.util.Locale.US;
        return def;
    }

    private static String kvGet(String[] kv, String k) {
        if (kv == null) return null;
        for (int i = 0; i + 1 < kv.length; i += 2) {
            if (k.equals(kv[i])) return kv[i + 1];
        }
        return null;
    }

    private static float parseFloat(String s, float fb) {
        if (s == null || s.isEmpty()) return fb;
        try { return Float.parseFloat(s); } catch (NumberFormatException e) { return fb; }
    }

    private static int parseInt(String s, int fb) {
        if (s == null || s.isEmpty()) return fb;
        try { return Integer.parseInt(s); } catch (NumberFormatException e) { return fb; }
    }

    private static android.content.res.CompatibilityInfo buildCompatInfo(
            android.content.pm.ApplicationInfo appInfo, android.content.res.Configuration cfg) {
        if (appInfo == null) return android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO;
        try {
            int sl = cfg != null ? cfg.screenLayout : 0;
            int sw = cfg != null ? cfg.smallestScreenWidthDp : 0;
            return new android.content.res.CompatibilityInfo(appInfo, sl, sw, false);
        } catch (Throwable t) {
            return android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO;
        }
    }

    // P2-B v2 (2026-04-30): native methods provided by liboh_adapter_bridge.so
    // (alias symbols added in apk_manifest_jni.cpp). Enables PathClassLoader-
    // loaded AppSchedulerBridge to parse APK manifest + read OH SystemProperties
    // without depending on BCP PackageManagerAdapter (which would require boot
    // image rebuild). See memory feedback_boot_image_full_rebuild_risk.md.
    private static native String nativeParseManifestJson(String packageName);
    private static native String nativeGetSysProp(String key, String defValue);

    /**
     * P2 (B.45 2026-04-30): build minimal coreSettings Bundle for AppBindData.
     * Maps OH ohos.system.hour → Android Settings.System.TIME_12_24 ("24"/"12").
     * Other Settings.System / Settings.Global keys are left absent — AOSP
     * handleBindApplication path (line 6831) and updateDebugViewAttributeState
     * tolerate missing keys (treat as locale-default / disabled).
     */
    private static android.os.Bundle buildCoreSettings(String[] ohConfigKv) {
        android.os.Bundle b = new android.os.Bundle();
        String hour = kvGet(ohConfigKv, "ohos.system.hour");
        if (hour != null && !hour.isEmpty()) {
            // OH hour values: "24" / "12" — matches Android TIME_12_24 directly.
            // Some OH builds store "true"/"false" — fall back reasonably.
            String mapped;
            if ("24".equals(hour) || "true".equalsIgnoreCase(hour)) mapped = "24";
            else if ("12".equals(hour) || "false".equalsIgnoreCase(hour)) mapped = "12";
            else mapped = hour;  // pass through unexpected values
            b.putString(android.provider.Settings.System.TIME_12_24, mapped);
        }
        return b;
    }

    /**
     * bindApplication's buildSerial, AOSP ActivityManagerService
     * attachApplicationLocked semantics (2026-11-13): the real serial only for
     * non-instant apps targeting below P, Build.UNKNOWN otherwise (later
     * targets go through the READ_PRIVILEGED_PHONE_STATE-gated Build.getSerial).
     * The real serial is DeviceIdentifiersPolicyService.getSerial =
     * ro.serialno, which zygote seeds from OH ohos.boot.sn (zygote.cfg ->
     * seedDerivedProperties); an unseeded property yields Build.UNKNOWN as in AOSP.
     */
    private static String buildSerialDefault(android.content.pm.ApplicationInfo appInfo) {
        if (appInfo.isInstantApp()
                || appInfo.targetSdkVersion >= android.os.Build.VERSION_CODES.P) {
            return android.os.Build.UNKNOWN;
        }
        return android.os.SystemProperties.get("ro.serialno", android.os.Build.UNKNOWN);
    }

    // WV-P3 probe retired 2026-08-18: served its purpose (surfaced the
    // swallowed LoadedApk.canAccessDataDir NPE, report PI-24).  The technique
    // — a one-shot adapter-side catch(Throwable) replica of a silently
    // failing framework path — is documented in PI-24 and
    // webview_adapter_design_v2.html for reuse.

    /**
     * G2.5 rework (2026-08-18): keep a resource id only if it is a LEGAL
     * Android res id — package byte 0x7f (app) or 0x01 (framework) and a
     * non-zero type byte (0xPPTTNNNN).  OH-format ids (e.g. 0x01000005) have
     * type byte 0x00 and are zeroed, preserving the original G2.5 defense.
     */
    // Package-visible: also used by ActivityLaunchHelper (shared launch build).
    static int sanitizeResId(int id) {
        if (id == 0) return 0;
        int pkg = (id >>> 24);
        int type = (id >>> 16) & 0xff;
        return ((pkg == 0x7f || pkg == 0x01) && type != 0) ? id : 0;
    }

    // ============================================================
    // B.47 (P2 §1.2 ScheduleLaunchAbility) — adapter helpers.
    // Spec: doc/ability_manager_ipc_adapter_design.html §1.2.4 / §1.2.5
    // ============================================================

    /**
     * Fully-qualified Android class of an OH ability record: the OH AbilityInfo
     * carries the class name when the adapter installer wrote it; else the
     * ability name is the class name verbatim.
     */
    private static String abilityClassName(String packageName, String abilityName,
            String abilityJson) {
        if (abilityJson != null && !abilityJson.isEmpty()) {
            try {
                String cn = new org.json.JSONObject(abilityJson).optString("className", "");
                if (!cn.isEmpty()) return cn;
            } catch (Throwable ignored) { }
        }
        return adapter.activity.IntentWantConverter.abilityNameToClassName(
                packageName, abilityName);
    }

    /**
     * §1.2.4.1 — build Intent from OH Want JSON (full extraction):
     * action / categories / data / type / flags / extras + component fallback.
     */
    private static Intent buildIntentFromWant(String packageName, String defaultClassName,
            String wantJson) {
        Intent intent = new Intent();
        try {
            org.json.JSONObject w = (wantJson == null || wantJson.isEmpty())
                    ? new org.json.JSONObject() : new org.json.JSONObject(wantJson);

            // Want.ToJson schema: top-level keys include "deviceId", "bundleName",
            // "abilityName", "uri", "type", "flags", "action", "parameters" (string-encoded
            // WantParams JSON), "entities" (array). Parse defensively — schema may
            // vary slightly across OH versions.
            String bundle = w.optString("bundleName", packageName);
            String ability = w.optString("abilityName", defaultClassName);
            String fqn = (ability != null && ability.contains("."))
                    ? ability
                    : adapter.activity.IntentWantConverter.abilityNameToClassName(bundle, ability);
            if (bundle == null || bundle.isEmpty()) bundle = packageName;
            if (fqn == null || fqn.isEmpty()) fqn = defaultClassName;
            intent.setComponent(new ComponentName(bundle, fqn));

            // action — apply OH→Android string map
            String action = w.optString("action", "");
            if (!action.isEmpty()) {
                intent.setAction(mapOhActionToAndroid(action));
            }

            // categories
            org.json.JSONArray entities = w.optJSONArray("entities");
            if (entities != null) {
                for (int i = 0; i < entities.length(); i++) {
                    String e = entities.optString(i, "");
                    if (!e.isEmpty()) intent.addCategory(mapOhEntityToAndroid(e));
                }
            }

            // data uri + mime type: in AOSP Intent.setType() clears mData and setData()
            // clears mType, so when an OH Want carries both we must call setDataAndType().
            String uri = w.optString("uri", "");
            android.net.Uri parsedUri = null;
            if (!uri.isEmpty()) {
                try { parsedUri = android.net.Uri.parse(uri); }
                catch (Throwable ignored) {}
            }
            String type = w.optString("type", "");
            boolean hasType = !type.isEmpty();
            if (parsedUri != null && hasType) {
                intent.setDataAndType(parsedUri, type);
            } else if (parsedUri != null) {
                intent.setData(parsedUri);
            } else if (hasType) {
                intent.setType(type);
            }

            // parameters → Bundle extras. Want.ToJson serializes parameters as a
            // string field whose value is itself a JSON object (per OH WantParams.ToJson).
            org.json.JSONObject paramsObj = null;
            // Try several layout variants observed across OH versions:
            Object p1 = w.opt("parameters");
            if (p1 instanceof org.json.JSONObject) {
                paramsObj = (org.json.JSONObject) p1;
            } else if (p1 instanceof String && !((String) p1).isEmpty()) {
                try { paramsObj = new org.json.JSONObject((String) p1); }
                catch (Throwable ignored) {}
            }

            // flags: restore the Android launch flags. An adapter caller carries the
            // full Intent flags in Want param __android_launch_flags (written by
            // OHAbilityManagerClient::startAbilityWithCaller); an OH-native caller
            // maps OH Want flags and starts an Android task.
            int aFlags = restoreAndroidIntentFlags(w.optInt("flags", 0), paramsObj);
            if (aFlags != 0) intent.setFlags(aFlags);

            // RC-57: restore custom Android Intent action (one with no OH Want
            // action equivalent, e.g. GMS ASSISTED_SIGNIN or third-party app actions)
            // carried via __android_action when resolved to an explicit Android ability.
            if (paramsObj != null && (intent.getAction() == null || intent.getAction().isEmpty())) {
                String carriedAction = paramsObj.optString(WANT_PARAM_ANDROID_ACTION, null);
                if (carriedAction != null && !carriedAction.isEmpty()) {
                    intent.setAction(carriedAction);
                }
            }

            // RC-62: OH launcher & `aa start` launch Android MAIN+LAUNCHER entries
            // either with empty action/entities or with action.system.home +
            // entity.system.home (written by apk_bundle_parser for CATEGORY_LAUNCHER,
            // which mapOhEntityToAndroid maps to CATEGORY_HOME). On AOSP, launching a
            // MAIN+LAUNCHER activity from the launcher always delivers ACTION_MAIN +
            // CATEGORY_LAUNCHER (and not CATEGORY_HOME unless declared). Chromium
            // browsers (e.g. Microsoft Edge ChromeTabbedActivity via com.microsoft.ruby.Main)
            // check getIntent() for ACTION_MAIN + CATEGORY_LAUNCHER and finish() if absent.
            boolean isAdapterCallerForMain = paramsObj != null
                    && paramsObj.optBoolean(WANT_PARAM_ANDROID_ADAPTER_APP, false);
            String actAfterMap = intent.getAction();
            if (!isAdapterCallerForMain
                    && (uri == null || uri.isEmpty())
                    && (type == null || type.isEmpty())
                    && (actAfterMap == null || actAfterMap.isEmpty()
                        || Intent.ACTION_MAIN.equals(actAfterMap))) {
                int lf = adapter.packagemanager.AndroidPackageResolver.queryActivityLauncherFlags(bundle, fqn);
                if (lf == 0 && defaultClassName != null && !defaultClassName.equals(fqn)) {
                    lf = adapter.packagemanager.AndroidPackageResolver.queryActivityLauncherFlags(
                            bundle, defaultClassName);
                }
                boolean isMainLauncher =
                        (lf & adapter.packagemanager.AndroidPackageResolver.LAUNCHER_FLAG_MAIN_LAUNCHER) != 0;
                boolean isHome =
                        (lf & adapter.packagemanager.AndroidPackageResolver.LAUNCHER_FLAG_HOME) != 0;
                if (isMainLauncher) {
                    if (actAfterMap == null || actAfterMap.isEmpty()) {
                        intent.setAction(Intent.ACTION_MAIN);
                    }
                    if (!intent.hasCategory(Intent.CATEGORY_LAUNCHER)) {
                        intent.addCategory(Intent.CATEGORY_LAUNCHER);
                    }
                    if (!isHome && intent.hasCategory(Intent.CATEGORY_HOME)) {
                        intent.removeCategory(Intent.CATEGORY_HOME);
                    }
                    // r5e: restoreAndroidIntentFlags() already sets FLAG_ACTIVITY_NEW_TASK on
                    // OH-native launches, so guarding on (flags & NEW_TASK) == 0 skipped
                    // FLAG_ACTIVITY_RESET_TASK_IF_NEEDED unconditionally. AOSP Launcher3 always
                    // delivers NEW_TASK | RESET_TASK_IF_NEEDED (0x10200000) for MAIN+LAUNCHER
                    // starts; apps such as Zoom (LauncherActivity.isLaunchedFromHome) check both
                    // bits and self-relaunch via finish()+startActivity() if RESET_TASK_IF_NEEDED
                    // is absent.
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                            | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                }
            }

            if (paramsObj != null) {
                // Extras as the app would see them on AOSP: only what the caller
                // put in.  An adapter caller (Android startActivity) packs its
                // whole Bundle into android_extras_json; every other Want
                // parameter is OH plumbing added by AMS / SceneBoard / ERMS and
                // never reaches the app.  An OH-native caller (desktop,
                // aa start --ps, an OH app) has no Android extras: its own Want
                // parameters become extras, minus the OH system parameters.
                boolean adapterCaller = paramsObj.optBoolean(WANT_PARAM_ANDROID_ADAPTER_APP, false);
                String androidExtras = paramsObj.optString(WANT_PARAM_ANDROID_EXTRAS_JSON, null);
                if (!adapterCaller) {
                    org.json.JSONObject callerParams = new org.json.JSONObject();
                    int dropped = 0;
                    java.util.Iterator<String> keys = paramsObj.keys();
                    while (keys.hasNext()) {
                        String k = keys.next();
                        if (isOhSystemWantParam(k)) {
                            dropped++;
                        } else {
                            callerParams.put(k, paramsObj.get(k));
                        }
                    }
                    android.os.Bundle extras = wantParamsToBundle(callerParams);
                    if (extras.size() > 0) intent.putExtras(extras);
                    probeLog("[EXTRA-FILTER] OH-native caller: " + extras.size()
                            + " caller params -> extras, " + dropped + " OH system params dropped");
                } else {
                    probeLog("[EXTRA-FILTER] adapter caller: Want params dropped, extras from "
                            + WANT_PARAM_ANDROID_EXTRAS_JSON + " only");
                }
                if (androidExtras != null && !androidExtras.isEmpty()) {
                    try {
                        android.os.Bundle appExtras =
                                adapter.activity.IntentWantConverter
                                        .decodeExtrasJson(androidExtras);
                        if (appExtras != null && appExtras.size() > 0) {
                            intent.putExtras(appExtras);
                            probeLog("[EXTRA-UNPACK] android_extras_json -> "
                                    + appExtras.size() + " app extras restored");
                        } else {
                            probeLog("[EXTRA-UNPACK] android_extras_json decoded empty");
                        }
                    } catch (Throwable t) {
                        probeLog("[EXTRA-UNPACK] failed, keeping Want params only: " + t);
                    }
                }
            }
        } catch (Throwable t) {
            probeLog("[B47-SLA] buildIntentFromWant parse failed: " + t);
            // Always at least set component for safety
            if (intent.getComponent() == null) {
                intent.setComponent(new ComponentName(packageName,
                        adapter.activity.IntentWantConverter.abilityNameToClassName(
                                packageName, defaultClassName)));
            }
        }
        return intent;
    }

    /**
     * §1.2.5.2 — OH action string → Android Intent action constant.
     * Phase 1 minimum + Phase 2 full common.
     */
    private static String mapOhActionToAndroid(String ohAction) {
        if (ohAction == null) return null;
        switch (ohAction) {
            case "ohos.want.action.home":
            case "action.system.home":
                return Intent.ACTION_MAIN;
            case "ohos.want.action.viewData":  return Intent.ACTION_VIEW;
            case "ohos.want.action.editData":  return Intent.ACTION_EDIT;
            case "ohos.want.action.search":    return Intent.ACTION_SEARCH;
            case "ohos.want.action.send":      return Intent.ACTION_SEND;
            case "ohos.want.action.sendto":    return Intent.ACTION_SENDTO;
            case "ohos.want.action.dial":      return Intent.ACTION_DIAL;
            case "ohos.want.action.call":      return Intent.ACTION_CALL;
            case "ohos.want.action.pickItem":  return Intent.ACTION_PICK;
            case "ohos.want.action.imageCapture":
                return "android.media.action.IMAGE_CAPTURE";   // MediaStore constant
            case "ohos.want.action.videoCapture":
                return "android.media.action.VIDEO_CAPTURE";   // MediaStore constant
            default:
                return ohAction;  // pass-through (App-defined custom actions)
        }
    }

    /** OH entity string → Android Intent category constant */
    private static String mapOhEntityToAndroid(String ohEntity) {
        if (ohEntity == null) return null;
        switch (ohEntity) {
            case "entity.system.home":     return Intent.CATEGORY_HOME;
            case "entity.system.default":  return Intent.CATEGORY_DEFAULT;
            case "entity.system.browsable":return Intent.CATEGORY_BROWSABLE;
            case "entity.system.launcher": return Intent.CATEGORY_LAUNCHER;
            default: return ohEntity;
        }
    }

    /**
     * §1.2.4.1 — convert OH WantParams JSON object to Android Bundle.
     * WantParams.ToJson serializes each key/value as { "key": value-or-typed-object }.
     * Heuristic: detect type by JSON literal (string / number / boolean / array / object).
     */
    /** Want param carrying the caller's Android Intent flags (adapter callers only). */
    static final String WANT_PARAM_ANDROID_LAUNCH_FLAGS = "__android_launch_flags";
    /** Want param carrying a custom Android Intent action with no OH equivalent (RC-57). */
    static final String WANT_PARAM_ANDROID_ACTION = "__android_action";
    /** Want param marking an adapter-originated start (adapter callers only). */
    static final String WANT_PARAM_ANDROID_ADAPTER_APP = "__android_adapter_app";
    /** Want param holding an adapter caller's packed Intent extras. */
    static final String WANT_PARAM_ANDROID_EXTRAS_JSON = "android_extras_json";

    /**
     * Want parameters OH itself adds on the start path (AMS / SceneBoard /
     * ERMS / selector, OpenHarmony 7.0.0.39 ability_runtime + window_manager
     * sources) and the adapter's own plumbing.  None of them is caller
     * payload, so none becomes an Android Intent extra.
     */
    private static final String[] OH_SYSTEM_PARAM_PREFIXES = {
            "ohos.", "send_to_erms_", "appselector.", "__android_",
    };
    private static final java.util.Set<String> OH_SYSTEM_PARAMS = new java.util.HashSet<>(
            java.util.Arrays.asList(
                    WANT_PARAM_ANDROID_EXTRAS_JSON,
                    "AbilityMS_Owner_UserId", "isCallBySCB", "isShellCall", "moduleName",
                    "component.startup.newRules", "debugApp", "queryWantFromErms",
                    "show_default_appselect", "showCaller", "isSelector",
                    "isCreateAppGallerySelector", "ecological.replaceWant"));

    /** True for a Want parameter added by OH or the adapter, not by the caller. */
    static boolean isOhSystemWantParam(String key) {
        if (key == null) return true;
        if (OH_SYSTEM_PARAMS.contains(key)) return true;
        for (String p : OH_SYSTEM_PARAM_PREFIXES) {
            if (key.startsWith(p)) return true;
        }
        return false;
    }

    // OH Want flag bits (ability_base want.h, 7.0.0.39) that have an Android
    // Intent counterpart. Every other OH bit has a different meaning on the
    // Android side (e.g. OH 0x4 FORWARD_RESULT vs Android 0x4 FROM_BACKGROUND)
    // and is dropped.
    private static final int OH_FLAG_AUTH_READ_URI_PERMISSION = 0x00000001;
    private static final int OH_FLAG_AUTH_WRITE_URI_PERMISSION = 0x00000002;
    private static final int OH_FLAG_AUTH_PERSISTABLE_URI_PERMISSION = 0x00000040;
    private static final int OH_FLAG_AUTH_PREFIX_URI_PERMISSION = 0x00000080;
    private static final int OH_FLAG_ABILITY_CLEAR_MISSION = 0x00008000;

    /**
     * Android Intent flags for an Activity launched through OH. Prefers the
     * adapter caller's original flags; otherwise starts a task and maps the OH Want flags.
     */
    static int restoreAndroidIntentFlags(int ohFlags, org.json.JSONObject params) {
        if (params != null && params.has(WANT_PARAM_ANDROID_LAUNCH_FLAGS)) {
            int carried = params.optInt(WANT_PARAM_ANDROID_LAUNCH_FLAGS, 0);
            probeLog("[V11-FLAGS] adapter caller flags=0x" + Integer.toHexString(carried)
                    + " ohFlags=0x" + Integer.toHexString(ohFlags));
            return carried;
        }
        // OH-native launches have no Android source Activity (AOSP ActivityStarter).
        int a = Intent.FLAG_ACTIVITY_NEW_TASK;
        if ((ohFlags & OH_FLAG_AUTH_READ_URI_PERMISSION) != 0)
            a |= Intent.FLAG_GRANT_READ_URI_PERMISSION;
        if ((ohFlags & OH_FLAG_AUTH_WRITE_URI_PERMISSION) != 0)
            a |= Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
        if ((ohFlags & OH_FLAG_AUTH_PERSISTABLE_URI_PERMISSION) != 0)
            a |= Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION;
        if ((ohFlags & OH_FLAG_AUTH_PREFIX_URI_PERMISSION) != 0)
            a |= Intent.FLAG_GRANT_PREFIX_URI_PERMISSION;
        if ((ohFlags & OH_FLAG_ABILITY_CLEAR_MISSION) != 0)
            a |= Intent.FLAG_ACTIVITY_CLEAR_TASK;
        probeLog("[V11-FLAGS] OH-native caller ohFlags=0x" + Integer.toHexString(ohFlags)
                + " -> android=0x" + Integer.toHexString(a));
        return a;
    }

    private static android.os.Bundle wantParamsToBundle(org.json.JSONObject params) {
        android.os.Bundle b = new android.os.Bundle();
        if (params == null) return b;
        java.util.Iterator<String> it = params.keys();
        while (it.hasNext()) {
            String key = it.next();
            Object v = params.opt(key);
            if (v == null || v == org.json.JSONObject.NULL) continue;
            if (v instanceof Boolean) {
                b.putBoolean(key, (Boolean) v);
            } else if (v instanceof Integer) {
                b.putInt(key, (Integer) v);
            } else if (v instanceof Long) {
                b.putLong(key, (Long) v);
            } else if (v instanceof Double) {
                b.putDouble(key, (Double) v);
            } else if (v instanceof Float) {
                b.putFloat(key, (Float) v);
            } else if (v instanceof String) {
                b.putString(key, (String) v);
            } else if (v instanceof org.json.JSONArray) {
                org.json.JSONArray arr = (org.json.JSONArray) v;
                // Type-homogeneous array detect: pick element 0's type.
                if (arr.length() == 0) {
                    b.putStringArray(key, new String[0]);
                } else {
                    Object first = arr.opt(0);
                    if (first instanceof String) {
                        String[] sa = new String[arr.length()];
                        for (int i = 0; i < arr.length(); i++) sa[i] = arr.optString(i, "");
                        b.putStringArray(key, sa);
                    } else if (first instanceof Integer) {
                        int[] ia = new int[arr.length()];
                        for (int i = 0; i < arr.length(); i++) ia[i] = arr.optInt(i, 0);
                        b.putIntArray(key, ia);
                    } else if (first instanceof Long) {
                        long[] la = new long[arr.length()];
                        for (int i = 0; i < arr.length(); i++) la[i] = arr.optLong(i, 0L);
                        b.putLongArray(key, la);
                    } else if (first instanceof Double || first instanceof Float) {
                        double[] da = new double[arr.length()];
                        for (int i = 0; i < arr.length(); i++) da[i] = arr.optDouble(i, 0);
                        b.putDoubleArray(key, da);
                    } else if (first instanceof Boolean) {
                        boolean[] ba = new boolean[arr.length()];
                        for (int i = 0; i < arr.length(); i++) ba[i] = arr.optBoolean(i, false);
                        b.putBooleanArray(key, ba);
                    } else {
                        // Fallback: stringify
                        b.putString(key, arr.toString());
                    }
                }
            } else if (v instanceof org.json.JSONObject) {
                // Nested object — flatten as JSON string (App can re-parse if needed)
                b.putString(key, v.toString());
            } else {
                b.putString(key, String.valueOf(v));
            }
        }
        return b;
    }

    /**
     * OH started the root ability of an existing task again (FOREGROUND with
     * isNewWant): the new Want, converted like a launch Want, goes to the AOSP
     * recycle logic (InProcessActivityStarter.recycleFromOh).  Main looper only.
     */
    static void onOhReuse(IBinder token, String wantJson) {
        try {
            org.json.JSONObject w = new org.json.JSONObject(wantJson);
            String pkg = w.optString("bundleName", "");
            String cls = abilityClassName(pkg, w.optString("abilityName", ""), null);
            Intent intent = buildIntentFromWant(pkg, cls, wantJson);
            if (intent.getBooleanExtra(ActivityTaskManagerAdapter.EXTRA_TASK_FRONT, false)) {
                // The adapter itself restarted the root ability only to bring
                // this task to the front for a start into it (AOSP moves the
                // task, the root gets no new intent): not a re-launch.
                AdapterLog.i(TAG, "OH reuse is the adapter's own bring-to-front -> FOREGROUND only");
                return;
            }
            InProcessActivityStarter.recycleFromOh(token, intent, extractReferrer(wantJson));
        } catch (Throwable t) {
            AdapterLog.e(TAG, "onOhReuse: Want not usable -> FOREGROUND only", t);
        }
    }

    /** §1.2.4.4 referrer extraction (P2). */
    private static String extractReferrer(String wantJson) {
        if (wantJson == null || wantJson.isEmpty()) return null;
        try {
            org.json.JSONObject w = new org.json.JSONObject(wantJson);
            Object p = w.opt("parameters");
            org.json.JSONObject params = null;
            if (p instanceof org.json.JSONObject) params = (org.json.JSONObject) p;
            else if (p instanceof String) params = new org.json.JSONObject((String) p);
            if (params != null) {
                String r = params.optString("ohos.aafwk.param.callerBundleName", "");
                if (!r.isEmpty()) return r;
            }
        } catch (Throwable ignored) {}
        return null;
    }

    /** §1.2.4.4 savedInstanceState extraction (P2). */
    private static android.os.Bundle extractSavedInstanceState(String wantJson) {
        if (wantJson == null || wantJson.isEmpty()) return null;
        try {
            org.json.JSONObject w = new org.json.JSONObject(wantJson);
            Object p = w.opt("parameters");
            org.json.JSONObject params = null;
            if (p instanceof org.json.JSONObject) params = (org.json.JSONObject) p;
            else if (p instanceof String) params = new org.json.JSONObject((String) p);
            if (params != null) {
                String stateJson = params.optString("ohos.aafwk.param.savedInstanceState", "");
                if (!stateJson.isEmpty()) {
                    return wantParamsToBundle(new org.json.JSONObject(stateJson));
                }
            }
        } catch (Throwable ignored) {}
        return null;
    }

    /**
     * RESDUMP probe (PI-25 follow-up, log-only, remove after evidence).
     * Enumerates every ResourcesImpl cached in android.app.ResourcesManager
     * (mResourceImpls, ResourcesManager.java:111) and logs, per entry, the
     * ResourcesKey plus the actual APK paths its AssetManager holds
     * (AssetManager.getApkAssets():390 / ApkAssets.getAssetPath():333).
     * Entries with no /data/app path cannot resolve 0x7f app resources and
     * are flagged NO-APP-PKG — the candidate source of the "No package ID 7f
     * found" bursts.  Reflection is fine here: this class lives on the BCP,
     * which is exempt from hidden-API filtering.
     */
    private static void dumpResourcesState(String tag) {
        try {
            Class<?> rmClass = Class.forName("android.app.ResourcesManager");
            Object rm = rmClass.getMethod("getInstance").invoke(null);
            java.lang.reflect.Field implsF = rmClass.getDeclaredField("mResourceImpls");
            implsF.setAccessible(true);
            android.util.ArrayMap<?, ?> impls;
            synchronized (rm) {
                impls = new android.util.ArrayMap<>(
                        (android.util.ArrayMap<?, ?>) implsF.get(rm));
            }
            probeLog("[RESDUMP " + tag + "] managed ResourcesImpl count=" + impls.size());
            for (int i = 0; i < impls.size(); i++) {
                Object key = impls.keyAt(i);
                Object ref = impls.valueAt(i);
                Object impl = (ref instanceof java.lang.ref.Reference)
                        ? ((java.lang.ref.Reference<?>) ref).get() : ref;
                if (impl == null) {
                    probeLog("[RESDUMP " + tag + "] #" + i + " impl=GCed key=" + key);
                    continue;
                }
                String apks;
                boolean hasAppPkg = false;
                try {
                    Object am = impl.getClass().getMethod("getAssets").invoke(impl);
                    Object arr = am.getClass().getMethod("getApkAssets").invoke(am);
                    StringBuilder sb = new StringBuilder();
                    int len = java.lang.reflect.Array.getLength(arr);
                    for (int j = 0; j < len; j++) {
                        Object apk = java.lang.reflect.Array.get(arr, j);
                        String path = String.valueOf(
                                apk.getClass().getMethod("getAssetPath").invoke(apk));
                        if (path.startsWith("/data/app")) hasAppPkg = true;
                        sb.append(path).append(';');
                    }
                    apks = sb.toString();
                } catch (Throwable t) {
                    apks = "apkDumpFailed:" + t;
                }
                probeLog("[RESDUMP " + tag + "] #" + i
                        + (hasAppPkg ? " ok" : " NO-APP-PKG")
                        + " key=" + key + " apks=" + apks);
            }
        } catch (Throwable t) {
            probeLog("[RESDUMP " + tag + "] failed: " + t);
        }
    }

    private static android.content.AutofillOptions buildDisabledAutofillOptions() {
        try {
            return new android.content.AutofillOptions(
                    android.view.autofill.AutofillManager.NO_LOGGING, false);
        } catch (Throwable t) {
            try { return android.content.AutofillOptions.forWhitelistingItself(); }
            catch (Throwable t2) { return null; }
        }
    }

    private static android.content.ContentCaptureOptions buildDisabledContentCaptureOptions() {
        try {
            return new android.content.ContentCaptureOptions((android.util.ArraySet<android.content.ComponentName>) null);
        } catch (Throwable t) {
            try { return android.content.ContentCaptureOptions.forWhitelistingItself(); }
            catch (Throwable t2) { return null; }
        }
    }

    // ============================================================
    // Static entry points called from C++ JNI (app_scheduler_adapter.cpp)
    // ============================================================

    /**
     * Called by native AppSchedulerAdapter.ScheduleLaunchAbility().
     * Constructs a ClientTransaction with LaunchActivityItem and schedules
     * it on the current ActivityThread, which triggers:
     *   ActivityThread.handleLaunchActivity()
     *     -> Activity.attach()
     *     -> Activity.onCreate()
     *
     * This is the critical path for Hello World: the OH system calls
     * ScheduleLaunchAbility, and we must translate it into an Android
     * activity launch.
     */
    /**
     * B.47 (2026-04-30, P2 §1.2 ScheduleLaunchAbility): full adapter from
     * OH AbilityInfo + Want + IRemoteObject token to Android LaunchActivityItem.
     * Spec: doc/ability_manager_ipc_adapter_design.html §1.2.4
     *
     * @param appThread          IApplicationThread (unused; kept for compat)
     * @param bundleName         OH AbilityInfo.bundleName
     * @param abilityName        OH AbilityInfo.name (FQN)
     * @param abilityRecordId    OH AppRunningRecord ability id (Lifecycle key)
     * @param abilityJson        Full AbilityInfo serialized to JSON (B.47 new)
     * @param wantJson           Want.ToJson() serialized to JSON (B.47 new)
     * @param ohTokenAddr        OH IRemoteObject pointer (B.47 — for reverse callback map)
     */
    /**
     * Native entry, called on an OH IPC (binder) thread.
     *
     * 2026-07-23: the whole body moved to the main looper (see doScheduleLaunchAbility).
     * Two reasons, both required:
     *   1. This entry must return promptly so the OH IPC thread is not held. It is
     *      the same thread that delivered ScheduleLaunchApplication, and blocking it
     *      is what pushed 今日头条 past the fixed 10 s AMS LOAD_TIMEOUT.
     *   2. The body constructs ApplicationInfo / ActivityInfo and resolves the
     *      activity class, all of which need the Application to be bound. Now that
     *      the bind is itself posted (nativeOnScheduleLaunchApplication), running
     *      this inline on the IPC thread would race ahead of it. Posting puts both
     *      on one FIFO queue, so bind runs first and this second — the same order
     *      AOSP gets from H.BIND_APPLICATION followed by H.EXECUTE_TRANSACTION.
     *
     * Note the AMS ACK is NOT affected by this deferral: the native side calls
     * AttachAbilityThread before it ever hops into Java
     * (app_scheduler_adapter.cpp, AttachAbilityThread in ScheduleLaunchAbility),
     * so AMS sees the ability attached within milliseconds of the IPC arriving,
     * independently of how slow the app's own startup is.
     */
    public static void nativeOnScheduleLaunchAbility(final Object appThread,
                                                      final String bundleName,
                                                      final String abilityName,
                                                      final int abilityRecordId,
                                                      final String abilityJson,
                                                      final String wantJson,
                                                      final long ohTokenAddr) {
        probeLog("[B47-SLA] IPC-thread entry, posting to main looper: bundle="
                + bundleName + " ability=" + abilityName + " recordId=" + abilityRecordId);
        armLoadWatchdog(ohTokenAddr);
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                doScheduleLaunchAbility(appThread, bundleName, abilityName,
                        abilityRecordId, abilityJson, wantJson, ohTokenAddr);
            }
        });
    }

    private static void doScheduleLaunchAbility(Object appThread,
                                                      String bundleName,
                                                      String abilityName,
                                                      int abilityRecordId,
                                                      String abilityJson,
                                                      String wantJson,
                                                      long ohTokenAddr) {
        // Report attach first, now that the bind Runnable ahead of us in this
        // same looper queue has completed (or reconcile if the r5g LOAD watchdog
        // already issued AttachAbilityThread off-main-thread for a slow bind).
        onMainReachedLaunchAbility(ohTokenAddr);

        probeLog("[B47-SLA] ENTRY bundle=" + bundleName
                + " ability=" + abilityName + " recordId=" + abilityRecordId
                + " abilityJson.len=" + (abilityJson == null ? -1 : abilityJson.length())
                + " wantJson.len=" + (wantJson == null ? -1 : wantJson.length())
                + " ohTokenAddr=0x" + Long.toHexString(ohTokenAddr));

        // RESDUMP probe (PI-25 follow-up, log-only, remove after evidence):
        // an AssetManager WITHOUT the app package (0x7f) is feeding style
        // lookups on the detail page ("No package ID 7f found" bursts) while
        // every known path-derived source is now correct.  Enumerate all
        // ResourcesManager-managed Resources at inner-feed entry and again 8s
        // later (the burst window) to identify — or rule out — a managed
        // Resources missing base.apk.
        if (abilityName != null && abilityName.contains("Inflow")) {
            dumpResourcesState("SLA-" + abilityRecordId);
            try {
                new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(
                        new Runnable() {
                            @Override public void run() {
                                dumpResourcesState("SLA-" + abilityRecordId + "+8s");
                            }
                        }, 8000);
            } catch (Throwable t) {
                probeLog("[RESDUMP] delayed dump schedule failed: " + t);
            }
        }
        AdapterLog.i(TAG, "nativeOnScheduleLaunchAbility v2: bundle=" + bundleName
                + ", ability=" + abilityName + ", recordId=" + abilityRecordId);

        boolean launchScheduled = false;
        try {
            ActivityThread activityThread = ActivityThread.currentActivityThread();
            if (activityThread == null) {
                probeLog("[B47-SLA] ActivityThread.currentActivityThread() == null");
                adapter.core.OhTokenRegistry.markLaunchFailed(ohTokenAddr);   // T112
                return;
            }
            IApplicationThread applicationThread = activityThread.getApplicationThread();
            if (applicationThread == null) {
                probeLog("[B47-SLA] applicationThread == null");
                adapter.core.OhTokenRegistry.markLaunchFailed(ohTokenAddr);   // T112
                return;
            }

            // Resolve packageName (fallback chain).
            String packageName = bundleName;
            if (packageName == null || packageName.isEmpty()) {
                packageName = activityThread.currentPackageName();
                if (packageName == null && activityThread.getApplication() != null) {
                    packageName = activityThread.getApplication().getApplicationInfo().packageName;
                }
            }

            // Native conformance (2026-08-24): ApplicationInfo is the bound
            // app's own (produced by the real PackageParser at bind); the
            // ActivityInfo comes from the manifest through the package
            // manager.  Nothing is assembled from OH AbilityInfo any more.
            android.content.pm.ApplicationInfo appInfo = null;
            try {
                android.app.Application currentApp = android.app.ActivityThread.currentApplication();
                if (currentApp != null) appInfo = currentApp.getApplicationInfo();
            } catch (Throwable ignored) {}
            if (appInfo == null) {
                // GET_SHARED_LIBRARY_FILES as the bind asks (R-ADP-076): LoadedApk builds the class loader from it
                appInfo = android.app.ActivityThread.getPackageManager()
                        .getApplicationInfo(packageName, android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES, 0);
            }
            if (appInfo == null) {
                throw new IllegalStateException("no ApplicationInfo for " + packageName);
            }
            String className = abilityClassName(packageName, abilityName, abilityJson);
            android.content.pm.ActivityInfo activityInfo =
                    android.app.ActivityThread.getPackageManager().getActivityInfo(
                            new ComponentName(packageName, className),
                            android.content.pm.PackageManager.GET_META_DATA, 0);
            if (activityInfo == null) {
                // T112: disabled or not declared -- fail the launch now; the
                // FOREGROUND that follows is answered FOREGROUND_FAILED
                AdapterLog.e(TAG, "launch failed: " + className + " is not an enabled activity declared in "
                        + packageName + " (recordId=" + abilityRecordId + ")");
                adapter.core.OhTokenRegistry.markLaunchFailed(ohTokenAddr);
                return;
            }
            activityInfo.applicationInfo = appInfo;
            probeLog("[B47-SLA] activityInfo " + activityInfo.name
                    + " theme=0x" + Integer.toHexString(activityInfo.theme)
                    + " target=" + activityInfo.targetActivity
                    + " sourceDir=" + appInfo.sourceDir
                    + " dataDir=" + appInfo.dataDir
                    + " nativeLibDir=" + appInfo.nativeLibraryDir);

            Intent intent = buildIntentFromWant(packageName, activityInfo.name, wantJson);

            // §1.2.4.3: token map. Create/get Android IBinder for this OH token,
            // store mapping for reverse callback (finishActivity / pause / stop).
            IBinder token = adapter.core.OhTokenRegistry.acquireAndroidToken(abilityRecordId, ohTokenAddr);
            // Android_Task_InProcess_design 5.1: every OH-launched ability roots
            // one Android task.  Pure bookkeeping until an Activity is started
            // in-process into it (InProcessActivityStarter).
            AdapterTaskManager.getInstance().createTaskForRoot(token, ohTokenAddr, activityInfo, intent);

            // startActivities back stack (StartActivities_BackStack_design.html 4.3):
            // the top activity carries the stack id; bind it to this token and
            // strip the internal extra before the app can see its Intent.
            // Adapter-internal bring-to-front marker (startTaskRootAbility): never app payload.
            intent.removeExtra(ActivityTaskManagerAdapter.EXTRA_TASK_FRONT);
            String backStackId = intent.getStringExtra(PendingBackStackRegistry.EXTRA_BACK_STACK_ID);
            if (backStackId != null) {
                intent.removeExtra(PendingBackStackRegistry.EXTRA_BACK_STACK_ID);
                PendingBackStackRegistry.getInstance().bind(backStackId, token);
            }

            probeLog("[B47-SLA] intent.component=" + intent.getComponent()
                    + " action=" + intent.getAction()
                    + " categories=" + intent.getCategories()
                    + " data=" + intent.getData()
                    + " extrasKeys=" + (intent.getExtras() == null ? 0 : intent.getExtras().size())
                    + " activityInfo.theme=0x" + Integer.toHexString(activityInfo.theme)
                    + " launchMode=" + activityInfo.launchMode
                    + " orientation=" + activityInfo.screenOrientation
                    + " flags=0x" + Integer.toHexString(activityInfo.flags)
                    + " (HW_ACCEL=" + ((activityInfo.flags
                            & android.content.pm.ActivityInfo.FLAG_HARDWARE_ACCELERATED) != 0)
                    + ")");

            // AOSP 17: identity tokens are per-Activity Binders minted with the
            // session record (as ActivityRecord mints them); the initial caller
            // comes from the OH launch Want and backs getActivityCaller*().
            adapter.core.ActivitySessionRecord session =
                    adapter.core.OhTokenRegistry.findRecord(token);
            if (session == null) {
                throw new IllegalStateException("no session record for launch token " + token);
            }
            String callerPackage = extractReferrer(wantJson);
            int callerUid = -1;
            try {
                org.json.JSONObject w = new org.json.JSONObject(wantJson);
                Object p = w.opt("parameters");
                org.json.JSONObject params = p instanceof org.json.JSONObject
                        ? (org.json.JSONObject) p
                        : (p instanceof String ? new org.json.JSONObject((String) p) : null);
                if (params != null) {
                    // Want::PARAM_RESV_CALLER_UID, set by OH AMS on every start.
                    callerUid = params.optInt("ohos.aafwk.param.callerUid", -1);
                }
            } catch (Throwable ignored) {
                // no / malformed Want: caller stays unknown (-1), which
                // getActivityCaller*() reports as INVALID_UID / null.
            }
            adapter.core.OhTokenRegistry.setLaunchCaller(token, callerUid, callerPackage);

            // G2.14m (2026-05-01): NO ResumeActivityItem at launch time on this
            // path.  OH protocol is two-phase:
            //   1. ScheduleLaunchAbility (this path)        = Activity.onCreate
            //   2. ScheduleAbilityTransaction(FOREGROUND_NEW) = Activity.onResume
            // Resuming here raced the AMS state machine (rc=22); RETRIED AND
            // REVERTED AGAIN 2026-08-24 (the screen flips between activities when
            // the activity resumes before OH transitioned it).  Do not re-attempt
            // without first solving the OH-side ordering.  Hence alsoResume=false.
            //
            // The ActivityWindowInfo + LaunchActivityItem construction, the
            // configuration registration, the G2.5 res-id sanitization and the
            // scheduleTransaction itself live in ActivityLaunchHelper, shared
            // with the in-process launch path (Android_Task_InProcess_design 5.3);
            // the arguments below are exactly the ones this path always passed.
            ActivityLaunchHelper.scheduleLaunch(applicationThread, token, intent, activityInfo,
                    callerPackage,                        // referrer (from Want.parameters caller)
                    extractSavedInstanceState(wantJson),  // state (P2: from Want.parameters)
                    false,                                // isForward (P2: from Want.flags)
                    false,                                // alsoResume: OH drives onResume
                    session);
            launchScheduled = true;

            // 2026-08-07 LIFECYCLE_TIMEOUT probe: the transaction is only POSTED
            // here; LaunchActivityItem then executes on the main looper.  The
            // device shows the main thread going silent right after this point
            // and AMS killing the process 5.4 s later (APP_FREEZE /
            // LIFECYCLE_TIMEOUT) with no stack anywhere — the OH freeze log
            // carries zygote stacks, not ours.  Sample the main thread from a
            // side thread so the blocking frame names itself.
            startLaunchWatchdog();

            // 2026-05-25 Bug 2 Fix 1: onCreate (LaunchActivityItem) is now scheduled and
            // the token was registered (acquireAndroidToken above).  Mark launch complete
            // and flush any FOREGROUND transaction that raced ahead and was deferred by
            // AbilitySchedulerBridge.onScheduleAbilityTransaction — it dispatches now,
            // AFTER onCreate, preserving onCreate→onResume order.
            adapter.core.OhTokenRegistry.markLaunchComplete(ohTokenAddr);

            AdapterLog.i(TAG, "LaunchActivity transaction scheduled: " + activityInfo.name);

            // 2026-05-09 G2.14ah REMOVED (R-fix root cause):
            //   The previous patch posted a manual ON_CREATE_DONE reverse-notify
            //   (nativeAbilityTransitionDone(token, INACTIVE)) to the main Looper
            //   right after scheduleTransaction. This crashed the main thread with
            //   SIGSEGV at fault addr 0x86c (NULL deref in liboh_adapter_bridge.so
            //   sptr<IRemoteObject> ctor), killing helloworld 1ms after the post.
            //
            //   The premise was wrong: G2.14m already established the working
            //   reverse-notify chain via ActivityClientControllerAdapter.activity*
            //   hooks (activityResumed → reportOhLifecycle(FOREGROUND), etc.),
            //   and OH AMS internally drives the INACTIVE state advance itself
            //   (verified G2.14h hilog: AMS::ProcessForegroundAbility →
            //   AbilityTransitionDone state:1 within 3ms, no app-side notify
            //   needed). LIFECYCLE_HALF_TIMEOUT in pre-G2.14ah runs was caused by
            //   onResume never firing for unrelated reasons, not by missing
            //   ON_CREATE_DONE.

        } catch (Throwable e) {
            // Catch Throwable not just Exception — covers UnsatisfiedLinkError,
            // NoClassDefFoundError, etc. that often hit during boot-image-mismatch
            // class loading.
            probeLog("[B47-SLA] FAILED to schedule launch: " + e);
            probeLogStack(e);
            AdapterLog.e(TAG, "Failed to schedule launch activity", e);
            // T112: no Activity comes of a launch that failed before its
            // LaunchActivityItem was scheduled: the FOREGROUND is answered
            // FOREGROUND_FAILED instead of waiting for AMS's lifecycle timeout
            // A failure after it was scheduled (the launch watchdog) still
            // releases the deferred FOREGROUND: the Activity is coming.
            try {
                if (!launchScheduled) {
                    adapter.core.OhTokenRegistry.markLaunchFailed(ohTokenAddr);
                } else {
                    adapter.core.OhTokenRegistry.markLaunchComplete(ohTokenAddr);
                }
            } catch (Throwable t) {   // the drained deferred work runs here
                AdapterLog.e(TAG, "Failed to release the deferred lifecycle work", t);
            }
        }
    }

    /**
     * Called by native AppSchedulerAdapter.ScheduleCleanAbility().
     * Constructs a ClientTransaction with DestroyActivityItem.
     */
    public static void nativeOnScheduleCleanAbility(Object appThread,
                                                     long ohTokenAddr,
                                                     boolean isCacheProcess) {
        // 2026-05-26 Layer 2 (mission_group_design.html §15): OH cleans a specific
        // ability (e.g. recents swipe-delete terminating the whole stack).  Resolve
        // the OH AbilityRecord token addr to the exact AOSP Activity IBinder and
        // schedule its DestroyActivityItem so the Activity actually runs onDestroy
        // (which in turn drives WindowSessionAdapter.remove -> OH DestroyWindow,
        // clearing the leashWindow).  Previously this was a token-less no-op, so a
        // background Activity (stack bottom) in a multi-activity task was never
        // destroyed on recents-delete -- the "MainActivity residual" bug.
        AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: ohTokenAddr=0x"
                + Long.toHexString(ohTokenAddr) + " cache=" + isCacheProcess);
        clearLoadWatchdogState(ohTokenAddr);
        try {
            final IBinder activityToken =
                    adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
            PendingOhLaunchGate.destroyed(activityToken);
            if (activityToken == null) {
                AdapterLog.w(TAG, "nativeOnScheduleCleanAbility: no Android token for OH 0x"
                        + Long.toHexString(ohTokenAddr) + " -- AbilityCleaned");
                nativeAbilityCleaned(ohTokenAddr);
                return;
            }
            if (adapter.core.OhTokenRegistry.isLaunchFailed(ohTokenAddr)) {
                // T112: a failed launch has no Activity to destroy: its record
                // goes, and the clean is answered at once, as OH
                // MainThread::HandleCleanAbility answers it (AppMgr clears the
                // terminating record and cancels its terminate timer)
                AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: failed launch 0x"
                        + Long.toHexString(ohTokenAddr) + " -- record removed, AbilityCleaned");
                adapter.core.OhTokenRegistry.removeByOhToken(ohTokenAddr);
                nativeAbilityCleaned(ohTokenAddr);
                return;
            }

            // Android_Task_InProcess_design 5.5: cleaning the root ability of an
            // in-process task ends the whole task -> same fan-out as INITIAL
            // (every record destroyed top-down, INITIAL acknowledged once the
            // stack is empty).  Tasks that never went in-process keep the path below.
            TaskRecord task = AdapterTaskManager.getInstance().taskOf(activityToken);
            if (task != null && task.inProcess) {
                AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: in-process task "
                        + task.resolveTaskId() + " -> INITIAL fan-out");
                TaskLifecycleDriver.getInstance().onOhTransactionOnMain(task,
                        LifecycleAdapter.OH_STATE_INITIAL, false);
                return;
            }

            // Idempotency (hazard B): an App-initiated finish() already drove
            // onDestroy via the forward TerminateAbility path and marked the token;
            // the reverse ScheduleCleanAbility that OH sends back must NOT redispatch
            // a second DestroyActivityItem onto an already-gone Activity.
            if (adapter.core.OhTokenRegistry.isDestroying(activityToken)) {
                AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: token already destroying -- skip dup, AbilityCleaned");
                adapter.core.OhTokenRegistry.removeByOhToken(ohTokenAddr);
                nativeAbilityCleaned(ohTokenAddr);
                return;
            }
            adapter.core.OhTokenRegistry.markDestroying(activityToken);

            // ScheduleCleanAbility arrives on an OH binder thread; the destroy
            // ClientTransaction MUST be posted to the main Looper (same invariant
            // as LifecycleAdapter.dispatchByActivityToken).
            final long fOhTokenAddr = ohTokenAddr;
            new Handler(Looper.getMainLooper()).post(new Runnable() {
                @Override public void run() {
                    try {
                        ActivityThread at = ActivityThread.currentActivityThread();
                        if (at == null) {
                            AdapterLog.e(TAG, "nativeOnScheduleCleanAbility: ActivityThread null");
                            return;
                        }
                        IApplicationThread appThread = at.getApplicationThread();
                        if (appThread == null) {
                            AdapterLog.e(TAG, "nativeOnScheduleCleanAbility: ApplicationThread null");
                            return;
                        }
                        ClientTransaction transaction = new ClientTransaction(appThread);
                        // finished=true: recents-delete is a real teardown, so the
                        // ActivityClientRecord should be removed (not kept for relaunch).
                        // AOSP 17 dropped the configChanges argument.
                        transaction.addTransactionItem(
                                new DestroyActivityItem(activityToken, true /* finished */));
                        appThread.scheduleTransaction(transaction);
                        AdapterLog.i(TAG, "nativeOnScheduleCleanAbility: DestroyActivityItem scheduled for "
                                + activityToken);
                    } catch (Throwable t) {
                        AdapterLog.e(TAG, "nativeOnScheduleCleanAbility: destroy dispatch failed", t);
                    } finally {
                        // Drop registry maps for the dead token (hazard F/G: covers
                        // non-proxy tokens that have no DeathRecipient) and answer
                        // OH AppMgr::AbilityCleaned so it tears down cleanly without
                        // waiting on TERMINATE_ABILITY_TIMEOUT (r5k).
                        adapter.core.OhTokenRegistry.removeByOhToken(fOhTokenAddr);
                        nativeAbilityCleaned(fOhTokenAddr);
                    }
                }
            });
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeOnScheduleCleanAbility failed", t);
        }
    }

    /**
     * Called by native AppSchedulerAdapter.ScheduleConfigurationUpdated().
     * Forwards configuration changes to the Android runtime.
     */
    /**
     * [BRIDGED] OH IAppScheduler::ScheduleConfigurationUpdated (OH IPC thread).
     * {@code kv} is a DIFF in the launch format (empty value = key not in the
     * diff); merged into OhConfigurationState, converted with the launch
     * converter and handed to ConfigurationChangeDispatcher, which pushes it the
     * way ActivityTaskManagerService does (Runtime_Configuration_Change_design.html).
     */
    public static void nativeOnScheduleConfigurationUpdated(Object appThread, String[] kv,
                                                             int reason) {
        java.util.List<String> changed = OhConfigurationState.merge(kv);
        AdapterLog.i(TAG, "ScheduleConfigurationUpdated(reason=" + reason + ") changed=" + changed);
        if (changed.isEmpty()) return;
        android.content.res.Configuration cfg;
        try {
            cfg = buildConfigurationFromOhState();
        } catch (RuntimeException e) {
            AdapterLog.e(TAG, "ScheduleConfigurationUpdated: cannot build configuration", e);
            return;
        }
        ConfigurationChangeDispatcher.onGlobalConfiguration(cfg, "OH configuration " + changed);
    }

    // ============================================================
    // Category 1: App Lifecycle (-> IApplicationThread)
    // ============================================================

    /**
     * [BRIDGED] ScheduleLaunchApplication -> IApplicationThread.bindApplication
     *
     * OH launches app with AppLaunchData + Configuration.
     * Android binds app with packageName, ApplicationInfo, providers, config, etc.
     *
     * Semantic gap: OH AppLaunchData contains bundleName, appInfo, processInfo.
     * Android bindApplication requires more parameters (providers, testName, etc.).
     * Bridge extracts available info and fills defaults for missing params.
     */
    public void onScheduleLaunchApplication(String bundleName, String processName, int pid) {
        logBridged("ScheduleLaunchApplication", "-> IApplicationThread.bindApplication");
        // In Phase 1, app binding is handled by Android framework itself.
        // This callback is used to synchronize OH app state with Android process.
        try {
            invokeApplicationThread("setProcessState", new Class[]{int.class},
                    new Object[]{2}); // PROCESS_STATE_TOP
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to set process state on launch", e);
        }
    }

    /**
     * [BRIDGED] ScheduleForegroundApplication -> IApplicationThread.setProcessState
     *
     * OH notifies app to switch to foreground state.
     * Android uses setProcessState with PROCESS_STATE_TOP (2).
     */
    public void onScheduleForegroundApplication() {
        logBridged("ScheduleForegroundApplication", "-> IApplicationThread.setProcessState(TOP)");
        try {
            invokeApplicationThread("setProcessState", new Class[]{int.class},
                    new Object[]{2}); // PROCESS_STATE_TOP
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to set foreground state", e);
        }
    }

    /**
     * [BRIDGED] ScheduleBackgroundApplication -> IApplicationThread.setProcessState
     *
     * OH notifies app to switch to background state.
     * Android uses setProcessState with PROCESS_STATE_CACHED_ACTIVITY (16).
     */
    public void onScheduleBackgroundApplication() {
        logBridged("ScheduleBackgroundApplication", "-> IApplicationThread.setProcessState(CACHED)");
        try {
            invokeApplicationThread("setProcessState", new Class[]{int.class},
                    new Object[]{16}); // PROCESS_STATE_CACHED_ACTIVITY
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to set background state", e);
        }
    }

    /**
     * [BRIDGED] ScheduleTerminateApplication -> IApplicationThread.scheduleSuicide
     *
     * OH requests app process termination. Always uses scheduleSuicide() because
     * AOSP 17's main Looper is non-quittable (scheduleExit throws
     * IllegalStateException: "Main thread not allowed to quit.").
     */
    public void onScheduleTerminateApplication(boolean isLastProcess) {
        logBridged("ScheduleTerminateApplication", "-> IApplicationThread.scheduleSuicide");
        try {
            SameAppSubProcessManager.terminateAllChildren();
        } catch (Throwable ignored) {
        }
        try {
            invokeApplicationThread("scheduleSuicide", null, null);
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule suicide", e);
        }
    }

    /**
     * [BRIDGED] ScheduleProcessSecurityExit -> IApplicationThread.scheduleSuicide
     */
    public void onScheduleProcessSecurityExit() {
        logBridged("ScheduleProcessSecurityExit", "-> IApplicationThread.scheduleSuicide");
        try {
            SameAppSubProcessManager.terminateAllChildren();
        } catch (Throwable ignored) {
        }
        try {
            invokeApplicationThread("scheduleSuicide", null, null);
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule suicide", e);
        }
    }

    // ============================================================
    // Category 2: Memory Management (-> IApplicationThread)
    // ============================================================

    /**
     * [BRIDGED] ScheduleLowMemory -> IApplicationThread.scheduleLowMemory
     */
    public void onScheduleLowMemory() {
        logBridged("ScheduleLowMemory", "-> IApplicationThread.scheduleLowMemory");
        try {
            invokeApplicationThread("scheduleLowMemory", null, null);
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule low memory", e);
        }
    }

    /**
     * [BRIDGED] ScheduleShrinkMemory -> IApplicationThread.scheduleTrimMemory
     *
     * OH memory shrink level maps to Android TRIM_MEMORY levels:
     *   OH level mapping -> Android ComponentCallbacks2.TRIM_MEMORY_*
     */
    public void onScheduleShrinkMemory(int level) {
        int androidLevel = mapMemoryLevel(level);
        logBridged("ScheduleShrinkMemory", "-> IApplicationThread.scheduleTrimMemory(" + androidLevel + ")");
        try {
            invokeApplicationThread("scheduleTrimMemory", new Class[]{int.class},
                    new Object[]{androidLevel});
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule trim memory", e);
        }
    }

    /**
     * [BRIDGED] ScheduleMemoryLevel -> IApplicationThread.scheduleTrimMemory
     *
     * OH provides specific memory level notifications.
     * Android uses TRIM_MEMORY levels.
     */
    public void onScheduleMemoryLevel(int level) {
        int androidLevel = mapMemoryLevel(level);
        logBridged("ScheduleMemoryLevel", "-> IApplicationThread.scheduleTrimMemory(" + androidLevel + ")");
        try {
            invokeApplicationThread("scheduleTrimMemory", new Class[]{int.class},
                    new Object[]{androidLevel});
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule memory level", e);
        }
    }

    /**
     * [PARTIAL] ScheduleHeapMemory -> IApplicationThread.dumpHeap
     *
     * OH requests heap memory info via MallocInfo struct.
     * Android dumpHeap writes to a file descriptor.
     * Semantic gap: different output formats and mechanisms.
     */
    public void onScheduleHeapMemory(int pid) {
        logPartial("ScheduleHeapMemory", "-> IApplicationThread.dumpHeap (format differs)");
        // Cannot directly map - OH expects MallocInfo struct, Android writes to fd
    }

    /**
     * [OH_ONLY] ScheduleJsHeapMemory - OH ArkTS/JS specific
     * No Android equivalent. OH-specific JS engine memory management.
     * Impact: None - Android apps don't use ArkTS JS engine.
     */
    public void onScheduleJsHeapMemory() {
        logOhOnly("ScheduleJsHeapMemory", "ArkTS JS engine specific, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleCjHeapMemory - OH CJ language specific
     * No Android equivalent.
     * Impact: None - Android apps don't use CJ language.
     */
    public void onScheduleCjHeapMemory() {
        logOhOnly("ScheduleCjHeapMemory", "CJ language specific, no Android equivalent");
    }

    // ============================================================
    // Category 3: Configuration (-> IApplicationThread)
    // ============================================================

    // ScheduleConfigurationUpdated: static nativeOnScheduleConfigurationUpdated
    // above (Runtime_Configuration_Change_design.html).

    /**
     * [PARTIAL] ScheduleProfileChanged -> (no direct Android equivalent)
     *
     * OH Profile contains user preferences.
     * Android handles this via Configuration changes or SharedPreferences.
     * Impact: LOW - Profile changes are rare and non-critical for most apps.
     * Strategy: Convert applicable profile fields to Configuration changes.
     */
    public void onScheduleProfileChanged() {
        logPartial("ScheduleProfileChanged",
                "-> partial Configuration change (profile fields differ)");
    }

    // ============================================================
    // Category 4: Ability Stage (-> IApplicationThread)
    // ============================================================

    /**
     * [PARTIAL] ScheduleAbilityStage -> IApplicationThread.scheduleTransaction
     *
     * OH notifies app to create an AbilityStage (module-level lifecycle).
     * Android has no direct module-level lifecycle concept.
     * Impact: LOW - AbilityStage is typically used for module initialization.
     * Strategy: Map to Application.onCreate or ignore if already initialized.
     */
    public void onScheduleAbilityStage(String moduleName) {
        logPartial("ScheduleAbilityStage",
                "-> Application init (no direct Android AbilityStage concept)");
    }

    /**
     * [BRIDGED] ScheduleLaunchAbility -> IApplicationThread.scheduleTransaction
     *
     * OH launches an ability instance.
     * Android launches via scheduleTransaction with LaunchActivityItem.
     */
    public void onScheduleLaunchAbility(String abilityName, int abilityRecordId) {
        logBridged("ScheduleLaunchAbility",
                "-> IApplicationThread.scheduleTransaction(LaunchActivityItem)");
    }

    /**
     * [BRIDGED] ScheduleCleanAbility -> IApplicationThread.scheduleTransaction
     *
     * OH cleans up an ability instance.
     * Android destroys via scheduleTransaction with DestroyActivityItem.
     */
    public void onScheduleCleanAbility(boolean isCacheProcess) {
        logBridged("ScheduleCleanAbility",
                "-> IApplicationThread.scheduleTransaction(DestroyActivityItem)");
    }

    // ============================================================
    // Category 5: Service Lifecycle (-> IApplicationThread)
    // ============================================================

    private static final java.util.concurrent.atomic.AtomicLong sUniqueTaskKey =
            new java.util.concurrent.atomic.AtomicLong();

    /**
     * IAppScheduler::ScheduleAcceptWant (OH SPECIFIED launch): the Android task
     * key for the launch, which the native side returns to OH in
     * ScheduleAcceptWantDone.  OH reuses the session of the same ability whose
     * flag equals it, else creates a session -- so the key encodes AOSP
     * ActivityStarter.resolveReusableTask for a start arriving through OH
     * (setInitialState + adjustLaunchFlagsToDocumentMode +
     * computeLaunchingTaskFlags with no source record):
     *   singleInstance                     si:&lt;component&gt;
     *   singleTask                         st:&lt;component&gt;
     *   singleInstancePerTask              sipt:&lt;component&gt; (unique with MULTIPLE_TASK)
     *   document (NEW_DOCUMENT)            doc:&lt;component&gt;|&lt;data&gt; (unique with MULTIPLE_TASK)
     *   NEW_TASK + MULTIPLE_TASK           unique
     *   otherwise (NEW_TASK)               nt:&lt;component&gt;
     * OH matches flags only within one ability, so an AOSP affinity match onto
     * a task rooted at another component is not expressible (registered gap).
     * Runs on the OH IPC thread; never throws (a unique key on any failure).
     */
    public static String computeAcceptWantFlag(String wantJson) {
        String component = "?";
        try {
            org.json.JSONObject w = new org.json.JSONObject(wantJson);
            String pkg = w.optString("bundleName", "");
            String cls = abilityClassName(pkg, w.optString("abilityName", ""), null);
            ComponentName cn = new ComponentName(pkg, cls);
            component = cn.flattenToShortString();
            android.content.pm.ActivityInfo ai = android.app.ActivityThread.getPackageManager()
                    .getActivityInfo(cn, 0, 0);
            if (ai == null) {
                AdapterLog.w(TAG, "computeAcceptWantFlag: " + component + " not in manifest");
                return uniqueTaskKey(component);
            }
            Intent intent = buildIntentFromWant(pkg, cls, wantJson);
            int flags = intent.getFlags();
            int mode = ai.launchMode;
            boolean si = mode == android.content.pm.ActivityInfo.LAUNCH_SINGLE_INSTANCE;
            boolean st = mode == android.content.pm.ActivityInfo.LAUNCH_SINGLE_TASK;
            // adjustLaunchFlagsToDocumentMode
            if (si || st) {
                flags &= ~(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
            } else if (ai.documentLaunchMode == android.content.pm.ActivityInfo.DOCUMENT_LAUNCH_INTO_EXISTING
                    || ai.documentLaunchMode == android.content.pm.ActivityInfo.DOCUMENT_LAUNCH_ALWAYS) {
                flags |= Intent.FLAG_ACTIVITY_NEW_DOCUMENT;
            } else if (ai.documentLaunchMode == android.content.pm.ActivityInfo.DOCUMENT_LAUNCH_NEVER) {
                flags &= ~(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
            }
            // setInitialState + computeLaunchingTaskFlags (a start through OH has
            // no source record in this task model: NEW_TASK always applies)
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
            if ((flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0
                    && ai.documentLaunchMode == android.content.pm.ActivityInfo.DOCUMENT_LAUNCH_ALWAYS) {
                flags |= Intent.FLAG_ACTIVITY_MULTIPLE_TASK;
            }
            boolean multiple = (flags & Intent.FLAG_ACTIVITY_MULTIPLE_TASK) != 0;
            String key;
            if (si) {
                key = "si:" + component;
            } else if (st) {
                key = "st:" + component;
            } else if (mode == android.content.pm.ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK) {
                key = multiple ? uniqueTaskKey(component) : "sipt:" + component;
            } else if ((flags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0) {
                key = multiple ? uniqueTaskKey(component)
                        : "doc:" + component + "|" + intent.getDataString();
            } else if (multiple) {
                key = uniqueTaskKey(component);
            } else {
                key = "nt:" + component;
            }
            AdapterLog.i(TAG, "ScheduleAcceptWant " + component + " launchMode=" + mode
                    + " flags=0x" + Integer.toHexString(flags) + " -> task key " + key);
            return key;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "computeAcceptWantFlag(" + component + ") failed -> unique key", t);
            return uniqueTaskKey(component);
        }
    }

    private static String uniqueTaskKey(String component) {
        return "u:" + component + ":" + android.os.SystemClock.uptimeMillis()
                + ":" + sUniqueTaskKey.incrementAndGet();
    }

    /**
     * [BRIDGED] ScheduleNewProcessRequest -> IApplicationThread.bindApplication
     *
     * OH requests new process for ability.
     * Android handles via new process bindApplication.
     */
    public void onScheduleNewProcessRequest(String moduleName) {
        logBridged("ScheduleNewProcessRequest",
                "-> IApplicationThread.bindApplication (new process)");
    }

    // ============================================================
    // Category 6: Application Info Update (-> IApplicationThread)
    // ============================================================

    /**
     * [BRIDGED] ScheduleUpdateApplicationInfoInstalled
     *     -> IApplicationThread.scheduleApplicationInfoChanged
     */
    public void onScheduleUpdateApplicationInfoInstalled(String bundleName) {
        logBridged("ScheduleUpdateApplicationInfoInstalled",
                "-> IApplicationThread.scheduleApplicationInfoChanged");
        try {
            // Phase 1: notify Android side of app info change
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to schedule app info changed", e);
        }
    }

    // ============================================================
    // Category 7: Hot Reload / Quick Fix (OH_ONLY)
    // ============================================================

    /**
     * [OH_ONLY] ScheduleNotifyLoadRepairPatch
     * OH hot-fix mechanism. No Android equivalent.
     * Impact: None for Android apps - they use their own update mechanism.
     * Strategy: Ignore. Android apps don't use OH repair patches.
     */
    public void onScheduleNotifyLoadRepairPatch(String bundleName) {
        logOhOnly("ScheduleNotifyLoadRepairPatch", "OH hot-fix, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleNotifyHotReloadPage
     * OH hot reload for development. No Android equivalent (Android uses InstantRun/Apply Changes).
     * Impact: None for Android apps.
     */
    public void onScheduleNotifyHotReloadPage() {
        logOhOnly("ScheduleNotifyHotReloadPage", "OH hot reload, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleNotifyUnLoadRepairPatch
     */
    public void onScheduleNotifyUnLoadRepairPatch(String bundleName) {
        logOhOnly("ScheduleNotifyUnLoadRepairPatch", "OH hot-fix, no Android equivalent");
    }

    // ============================================================
    // Category 8: Fault / Debug (-> IApplicationThread)
    // ============================================================

    /**
     * [BRIDGED] ScheduleNotifyAppFault -> IApplicationThread.scheduleCrash
     *
     * OH fault notification. Android uses scheduleCrash for controlled crash.
     */
    public void onScheduleNotifyAppFault(String faultType, String reason) {
        logBridged("ScheduleNotifyAppFault", "-> IApplicationThread.scheduleCrash");
    }

    /**
     * [PARTIAL] AttachAppDebug -> IApplicationThread.attachAgent
     *
     * OH debug attachment. Android uses attachAgent for JVMTI.
     * Semantic gap: Different debug mechanisms.
     */
    public void onAttachAppDebug(boolean isDebugFromLocal) {
        logPartial("AttachAppDebug", "-> IApplicationThread.attachAgent (mechanism differs)");
    }

    /**
     * [PARTIAL] DetachAppDebug -> (no direct Android equivalent)
     * Android doesn't have explicit debug detach.
     * Impact: None - debug detach is cleanup only.
     */
    public void onDetachAppDebug() {
        logPartial("DetachAppDebug", "No Android detach equivalent, ignored");
    }

    // ============================================================
    // Category 9: GC / Cache (OH_ONLY)
    // ============================================================

    /**
     * [OH_ONLY] ScheduleChangeAppGcState
     * OH-specific GC state change for NativeEngine.
     * Impact: None - Android has its own GC management.
     */
    public void onScheduleChangeAppGcState(int state) {
        logOhOnly("ScheduleChangeAppGcState", "OH NativeEngine GC, Android uses ART GC");
    }

    /**
     * [OH_ONLY] ScheduleCacheProcess
     * OH process caching mechanism.
     * Impact: LOW - Android has its own process caching via oom_adj.
     */
    public void onScheduleCacheProcess() {
        logOhOnly("ScheduleCacheProcess", "OH process cache, Android uses oom_adj");
    }

    /**
     * [OH_ONLY] ScheduleClearPageStack
     * OH recovery page stack clearing.
     * Impact: None for Android apps.
     */
    public void onScheduleClearPageStack() {
        logOhOnly("ScheduleClearPageStack", "OH recovery specific");
    }

    // ============================================================
    // Category 10: IPC Dump / FFRT (OH_ONLY)
    // ============================================================

    /**
     * [OH_ONLY] ScheduleDumpIpcStart/Stop/Stat
     * OH IPC payload diagnostics. No Android equivalent.
     * Impact: None - diagnostic only.
     */
    public void onScheduleDumpIpc(String operation) {
        logOhOnly("ScheduleDumpIpc" + operation, "OH IPC diagnostics, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleDumpFfrt
     * OH FFRT (Function Flow Runtime) diagnostics.
     * Impact: None - diagnostic only.
     */
    public void onScheduleDumpFfrt() {
        logOhOnly("ScheduleDumpFfrt", "OH FFRT diagnostics, no Android equivalent");
    }

    /**
     * [OH_ONLY] ScheduleDumpArkWeb
     * OH ArkWeb diagnostics.
     * Impact: None - diagnostic only.
     */
    public void onScheduleDumpArkWeb() {
        logOhOnly("ScheduleDumpArkWeb", "OH ArkWeb diagnostics, no Android equivalent");
    }

    /**
     * [OH_ONLY] SchedulePrepareTerminate
     * OH prepare terminate for module-level cleanup.
     * Impact: LOW - Android handles via onDestroy.
     */
    public void onSchedulePrepareTerminate(String moduleName) {
        logOhOnly("SchedulePrepareTerminate",
                "OH module terminate, Android uses Activity.onDestroy");
    }

    /**
     * [OH_ONLY] SetWatchdogBackgroundStatus
     * OH watchdog background status.
     * Impact: None - Android has its own ANR watchdog.
     */
    public void onSetWatchdogBackgroundStatus(boolean status) {
        logOhOnly("SetWatchdogBackgroundStatus", "OH watchdog, Android uses ANR mechanism");
    }

    /**
     * [OH_ONLY] OnLoadAbilityFinished
     * OH callback for ability load completion.
     * Impact: None - Android handles via activity launch completion.
     */
    public void onLoadAbilityFinished(int pid) {
        logOhOnly("OnLoadAbilityFinished", "OH ability load completion callback");
    }

    // ==================== Utility ====================

    private int mapMemoryLevel(int ohLevel) {
        // OH memory levels -> Android TRIM_MEMORY_* constants
        // OH: 0=normal, 1=low, 2=critical
        switch (ohLevel) {
            case 0: return 5;  // TRIM_MEMORY_RUNNING_MODERATE
            case 1: return 10; // TRIM_MEMORY_RUNNING_LOW
            case 2: return 15; // TRIM_MEMORY_RUNNING_CRITICAL
            default: return 5;
        }
    }

    private void invokeApplicationThread(String methodName, Class<?>[] paramTypes,
                                          Object[] args) throws Exception {
        if (mApplicationThread == null) return;
        java.lang.reflect.Method method;
        if (paramTypes != null) {
            method = mApplicationThread.getClass().getMethod(methodName, paramTypes);
        } else {
            method = mApplicationThread.getClass().getMethod(methodName);
        }
        method.invoke(mApplicationThread, args);
    }

    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    private void logPartial(String method, String reason) {
        AdapterLog.partial(TAG, method + " - " + reason);
    }

    private void logOhOnly(String method, String reason) {
        AdapterLog.ohOnly(TAG, method + " - " + reason);
    }

}
