/*
 * AlarmManagerAdapter.java
 *
 * IAlarmManager adapter for the "alarm" service (Context.ALARM_SERVICE).
 * AOSP serves it from AlarmManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("alarm").  AOSP 17 creates
 * AlarmManager with ServiceManager.getServiceOrThrow(Context.ALARM_SERVICE)
 * (SystemServiceRegistry ALARM_SERVICE fetcher); while unrouted
 * getSystemService(ALARM_SERVICE) returned null and the apps died on it:
 * zenly (AlarmManager.cancel(PendingIntent) in FirebaseHeartbeatReceiver,
 * ZenlyApplication.onCreate), bptracker (cancel in HealthScheduler, App.onCreate),
 * chattranslator (an AlarmManager cast in ChatApp.onCreate).
 *
 * Design: doc/design/sub-service/alarm_adapter_design_v3.html
 *
 * Behaviour is AlarmLogic's (AOSP 17 AlarmManagerService for an app caller);
 * this class is the binder surface and the Android side of AlarmLogic.Host:
 *  - clocks: SystemClock.elapsedRealtime / System.currentTimeMillis;
 *  - timer and delivery: one HandlerThread ("OH-AlarmManager", AOSP's AlarmThread +
 *    AlarmHandler).  Handler time is uptime, which stops while the device is
 *    suspended, so a wait is cut into slices of at most RECHECK_SLICE_MS and the
 *    logic re-reads the elapsed clock at each one: an alarm that came due during
 *    a suspend is delivered at most one slice after the device wakes;
 *  - PendingIntent alarms: PendingIntent.send with the AOSP fill-in intent
 *    (FLAG_FROM_BACKGROUND, EXTRA_ALARM_COUNT), an OnFinished (AOSP's
 *    DeliveryTracker: broadcasts go out ordered) and the BAL-restricted options;
 *  - listener alarms: IAlarmListener.doAlarm(mCompletion); AlarmManager's
 *    ListenerWrapper runs onAlarm on the app's executor and reports back through
 *    IAlarmCompleteListener.alarmComplete;
 *  - cancelled PendingIntents drop their alarm (PendingIntent cancel listener; AOSP:
 *    PendingIntentController -> AlarmManagerInternal.remove);
 *  - permissions: Context.check/enforceCallingOrSelfPermission (ActivityManagerAdapter),
 *    as uimode / locale; the generated @EnforcePermission helpers for setTime /
 *    setTimeZone / getConfigVersion (an in-process call never runs onTransact);
 *  - power-save allowlist: the "deviceidle" service (DeviceIdleControllerAdapter).
 */
package adapter.alarm;

import android.app.ActivityOptions;
import android.app.ActivityThread;
import android.app.AlarmManager;
import android.app.AppOpsManager;
import android.app.BroadcastOptions;
import android.app.IAlarmCompleteListener;
import android.app.IAlarmListener;
import android.app.IAlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Binder;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.IDeviceIdleController;
import android.os.RemoteException;
import android.os.ServiceManager;
import android.os.SystemClock;
import android.os.UserHandle;
import android.os.WorkSource;

import adapter.activity.ActivityManagerAdapter;
import adapter.core.AdapterLog;

import java.util.HashMap;
import java.util.Map;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class AlarmManagerAdapter extends IAlarmManager.Stub implements IAlarmManager {

    private static final String TAG = "OH_AlarmAdapter";

    /** Longest single Handler wait (uptime-based) before the elapsed clock is read again. */
    static final long RECHECK_SLICE_MS = 60_000;

    private static volatile AlarmManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract (the system context exists first: @EnforcePermission). */
    public static AlarmManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AlarmManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AlarmManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final Handler mHandler;
    private final AlarmLogic mLogic;
    private final IAlarmCompleteListener.Stub mCompletion = new IAlarmCompleteListener.Stub() {
        @Override
        public void alarmComplete(IBinder who) {
            mLogic.alarmComplete(who);
        }
    };

    private AlarmManagerAdapter() {
        HandlerThread t = new HandlerThread("OH-AlarmManager");
        t.start();
        mHandler = new Handler(t.getLooper());
        mLogic = new AlarmLogic(new AndroidHost());
        AdapterLog.i(TAG, "created (route \"alarm\"; AOSP AlarmManagerService logic in-process, alarms held "
                + "while this process lives)");
    }

    // ------------------------------------------------------------------ IAlarmManager

    @Override
    public void set(String callingPackage, int type, long triggerAtTime, long windowLength, long interval,
            int flags, PendingIntent operation, IAlarmListener listener, String listenerTag,
            WorkSource workSource, AlarmManager.AlarmClockInfo alarmClock) {
        mLogic.set(callingPackage, type, triggerAtTime, windowLength, interval, flags, operation, listener,
                listenerTag, workSource != null, alarmClock);
    }

    @Override
    public boolean setTime(long millis) {
        super.setTime_enforcePermission();
        return mLogic.setTime(millis);
    }

    @Override
    public void setTimeZone(String zone) {
        super.setTimeZone_enforcePermission();
        mLogic.setTimeZone(zone);
    }

    @Override
    public void remove(PendingIntent operation, IAlarmListener listener) {
        mLogic.remove(operation, listener);
    }

    @Override
    public void removeAll(String packageName) {
        mLogic.removeAll(packageName);
    }

    @Override
    public long getNextWakeFromIdleTime() {
        return mLogic.getNextWakeFromIdleTime();
    }

    @Override
    public AlarmManager.AlarmClockInfo getNextAlarmClock(int userId) {
        return (AlarmManager.AlarmClockInfo) mLogic.getNextAlarmClock(userId);
    }

    @Override
    public boolean canScheduleExactAlarms(String packageName) {
        return mLogic.canScheduleExactAlarms(packageName);
    }

    @Override
    public boolean hasScheduleExactAlarm(String packageName, int userId) {
        return mLogic.hasScheduleExactAlarm(packageName, userId);
    }

    @Override
    public int getConfigVersion() {
        super.getConfigVersion_enforcePermission();
        return mLogic.getConfigVersion();
    }

    @Override
    public long getPrioritizedAlarmDelay() {
        return mLogic.getPrioritizedAlarmDelay();
    }

    // ------------------------------------------------------------------ context

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context.  Before Application.attach returns, ActivityThread.mInitialApplication
     * is not set but the bound package is, so this is a package context for that package,
     * never the system context ("android"), as LocaleManagerAdapter.context().
     */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[alarm] no package context for " + pkg + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private final class AndroidHost implements AlarmLogic.Host {
        private final Runnable mTimerTick = () -> mLogic.onTimer();
        private final Map<PendingIntent, PendingIntent.CancelListener> mCancelWatch = new HashMap<>();
        private volatile Bundle mActivityOptions;
        private volatile Bundle mBroadcastOptions;
        private volatile boolean mNextClockNoted;

        // AMS DeliveryTracker.onSendFinished: the PendingIntent alarm finished delivery.
        private final PendingIntent.OnFinished mOnFinished = (pi, intent, resultCode, resultData, resultExtras) ->
                AdapterLog.d(TAG, "[alarm] delivery finished for " + pi);

        @Override
        public long elapsedRealtime() {
            return SystemClock.elapsedRealtime();
        }

        @Override
        public long currentTimeMillis() {
            return System.currentTimeMillis();
        }

        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int userId() {
            return UserHandle.myUserId();
        }

        @Override
        public int packageUidAsUser(String packageName, int userId) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, userId);
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public int targetSdkVersion() {
            Context ctx = context();
            return ctx == null ? 0 : ctx.getApplicationInfo().targetSdkVersion;
        }

        @Override
        public boolean requestsPermission(String permission) {
            Context ctx = context();
            if (ctx == null) return false;
            try {
                PackageInfo pi = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(),
                        PackageManager.GET_PERMISSIONS);
                if (pi.requestedPermissions == null) return false;
                for (String p : pi.requestedPermissions) {
                    if (permission.equals(p)) return true;
                }
                return false;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[alarm] requested permissions of " + ctx.getPackageName() + " unreadable: " + e);
                return false;
            }
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public int scheduleExactAlarmOpMode() {
            Context ctx = context();
            if (ctx == null) return AppOpsManager.MODE_ERRORED;
            AppOpsManager ops = ctx.getSystemService(AppOpsManager.class);
            if (ops == null) return AppOpsManager.MODE_ERRORED;
            return ops.checkOpNoThrow(AppOpsManager.OP_SCHEDULE_EXACT_ALARM, Binder.getCallingUid(),
                    ctx.getPackageName());
        }

        private IDeviceIdleController deviceIdle() {
            return IDeviceIdleController.Stub.asInterface(ServiceManager.getService(Context.DEVICE_IDLE_CONTROLLER));
        }

        @Override
        public int[] powerSaveAllowlistAppIds() {
            try {
                IDeviceIdleController d = deviceIdle();
                return d == null ? null : d.getAppIdWhitelist();
            } catch (RemoteException e) {
                return null;
            }
        }

        @Override
        public int[] powerSaveUserAllowlistAppIds() {
            try {
                IDeviceIdleController d = deviceIdle();
                return d == null ? null : d.getAppIdUserWhitelist();
            } catch (RemoteException e) {
                return null;
            }
        }

        @Override
        public void setTimer(long whenElapsed) {
            mHandler.removeCallbacks(mTimerTick);
            if (whenElapsed == Long.MAX_VALUE) return;
            long delay = Math.max(0, whenElapsed - SystemClock.elapsedRealtime());
            mHandler.postDelayed(mTimerTick, Math.min(delay, RECHECK_SLICE_MS));
        }

        @Override
        public Object postDelayed(Runnable r, long delayMs) {
            mHandler.postDelayed(r, delayMs);
            return r;
        }

        @Override
        public void cancel(Object token) {
            mHandler.removeCallbacks((Runnable) token);
        }

        @Override
        public Object listenerBinder(Object listener) {
            return ((IAlarmListener) listener).asBinder();
        }

        @Override
        public String creatorPackage(Object operation) {
            return ((PendingIntent) operation).getCreatorPackage();
        }

        @Override
        public int creatorUid(Object operation) {
            return ((PendingIntent) operation).getCreatorUid();
        }

        @Override
        public void watchCancel(Object operation) {
            PendingIntent pi = (PendingIntent) operation;
            PendingIntent.CancelListener l;
            synchronized (mCancelWatch) {
                if (mCancelWatch.containsKey(pi)) return;
                l = cancelled -> mLogic.onOperationCancelled(cancelled);
                mCancelWatch.put(pi, l);
            }
            pi.addCancelListener(mHandler::post, l);
        }

        @Override
        public void unwatchCancel(Object operation) {
            PendingIntent pi = (PendingIntent) operation;
            PendingIntent.CancelListener l;
            synchronized (mCancelWatch) {
                l = mCancelWatch.remove(pi);
            }
            if (l != null) pi.removeCancelListener(l);
        }

        @Override
        public long alarmClockTriggerTime(Object alarmClock) {
            return ((AlarmManager.AlarmClockInfo) alarmClock).getTriggerTime();
        }

        /** AMS.getAlarmOperationBundle without idle options: background activity starts restricted. */
        private Bundle options(PendingIntent pi) {
            if (pi.isActivity()) {
                Bundle b = mActivityOptions;
                if (b == null) {
                    ActivityOptions o = ActivityOptions.makeBasic();
                    o.setPendingIntentBackgroundActivityLaunchAllowed(false);
                    mActivityOptions = b = o.toBundle();
                }
                return new Bundle(b);
            }
            Bundle b = mBroadcastOptions;
            if (b == null) {
                BroadcastOptions o = BroadcastOptions.makeBasic();   // makeBasicAlarmBroadcastOptions
                o.setAlarmBroadcast(true);
                o.setPendingIntentBackgroundActivityLaunchAllowed(false);
                mBroadcastOptions = b = o.toBundle();
            }
            return new Bundle(b);
        }

        @Override
        public boolean sendOperation(Object operation, int count) {
            PendingIntent pi = (PendingIntent) operation;
            Intent fillIn = new Intent().addFlags(Intent.FLAG_FROM_BACKGROUND)
                    .putExtra(Intent.EXTRA_ALARM_COUNT, count);
            try {
                pi.send(context(), 0, fillIn, mOnFinished, mHandler, null, options(pi));
                return true;
            } catch (PendingIntent.CanceledException e) {
                AdapterLog.i(TAG, "[alarm] " + pi + " was cancelled; not delivered");
                return false;
            }
        }

        @Override
        public boolean deliverListener(Object listener) {
            try {
                ((IAlarmListener) listener).doAlarm(mCompletion);
                return true;
            } catch (Exception e) {
                AdapterLog.w(TAG, "[alarm] alarm undeliverable to listener " + listener + ": " + e);
                return false;
            }
        }

        @Override
        public void nextAlarmClockChanged() {
            mHandler.post(() -> {
                Intent intent = new Intent(AlarmManager.ACTION_NEXT_ALARM_CLOCK_CHANGED)
                        .addFlags(Intent.FLAG_RECEIVER_REPLACE_PENDING | Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
                int reached = ActivityManagerAdapter.getInstance().deliverToOwnReceivers(intent);
                AdapterLog.i(TAG, "[alarm] ACTION_NEXT_ALARM_CLOCK_CHANGED delivered to " + reached
                        + " registered receiver(s) of this process");
                if (!mNextClockNoted) {
                    mNextClockNoted = true;
                    AdapterLog.w(TAG, "[PARTIAL] alarm S5 - ACTION_NEXT_ALARM_CLOCK_CHANGED reaches this process's "
                            + "registered receivers only (no manifest receivers, no other apps); "
                            + "Settings.System.NEXT_ALARM_FORMATTED is not written");
                }
            });
        }

        @Override
        public void log(String message) {
            AdapterLog.w(TAG, "[alarm] " + message);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, message);
        }
    }
}
