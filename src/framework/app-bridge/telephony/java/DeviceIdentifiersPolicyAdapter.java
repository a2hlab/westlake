/*
 * DeviceIdentifiersPolicyAdapter -- the Android "device_identifiers" binder service in the app process
 * (R-ADP-079).
 *
 * Build.getSerial() (Build.java:299-310) does
 *     IDeviceIdentifiersPolicyService.Stub.asInterface(ServiceManager.getService("device_identifiers"))
 *         .getSerialForPackage(callingPackage, null)
 * without a null check; with the service unrouted that was an NPE in the app (both Bibles, Build.getSerial).
 * This class is the binder surface; DeviceIdentifiersLogic answers as AOSP 17 DeviceIdentifiersPolicyService
 * answers an ordinary app: Build.UNKNOWN for a pre-Q package with READ_PHONE_STATE, else SecurityException.
 * It never reads ro.serialno and never answers a serial.
 *
 * Caveat (DeepSeek #137): the service is hosted in the app's own process, so Binder.getCallingUid()
 * is this process's uid only outside an incoming transaction.  An app calling Build.getSerial() from
 * inside one of its own binder callbacks sees the remote caller's uid, its own package then does not
 * belong to that uid, and it gets the IllegalArgumentException.  Availability only: the answer is
 * still a denial, never a serial, and the uid cannot be used to obtain one.
 */
package adapter.telephony;

import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Binder;
import android.os.IDeviceIdentifiersPolicyService;
import android.os.UserHandle;

import adapter.core.AdapterLog;

public final class DeviceIdentifiersPolicyAdapter extends IDeviceIdentifiersPolicyService.Stub {

    private static final String TAG = "OH_DeviceIdentifiers";

    private static volatile DeviceIdentifiersPolicyAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static DeviceIdentifiersPolicyAdapter getInstance() {
        if (sInstance == null) {
            synchronized (DeviceIdentifiersPolicyAdapter.class) {
                if (sInstance == null) {
                    sInstance = new DeviceIdentifiersPolicyAdapter();
                }
            }
        }
        return sInstance;
    }

    private final DeviceIdentifiersLogic mLogic = new DeviceIdentifiersLogic(new AndroidHost());

    private DeviceIdentifiersPolicyAdapter() {
        AdapterLog.i(TAG, "created (route \"device_identifiers\"; AOSP DeviceIdentifiersPolicyService "
                + "answers for an ordinary app, no serial)");
    }

    @Override
    public String getSerial() {
        return mLogic.getSerial();
    }

    @Override
    public String getSerialForPackage(String callingPackage, String callingFeatureId) {
        return mLogic.getSerialForPackage(callingPackage, callingFeatureId);
    }

    /** Any context with this process's PackageManager: the lookups are by name, uid and pid. */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at == null ? null : at.getSystemContext();
    }

    private static final class AndroidHost implements DeviceIdentifiersLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int callingPid() {
            return Binder.getCallingPid();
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
        public int targetSdkVersion(String packageName, int userId) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager()
                        .getApplicationInfoAsUser(packageName, 0, UserHandle.of(userId)).targetSdkVersion;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean checkPermission(String permission, int pid, int uid) {
            Context ctx = context();
            return ctx != null && ctx.checkPermission(permission, pid, uid) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void logDenied(String line) {
            AdapterLog.w(TAG, line);
        }
    }
}
