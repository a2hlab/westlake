/*
 * UiModeManagerAdapter.java
 *
 * IUiModeManager adapter for the "uimode" service (Context.UI_MODE_SERVICE).
 * AOSP serves it from UiModeManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("uimode").  AOSP 17
 * UiModeManager(Context) calls ServiceManager.getServiceOrThrow("uimode");
 * while unrouted the constructor threw, getSystemService(UI_MODE_SERVICE)
 * returned null and every caller died on the null manager: WebView in
 * AwContents.<init> (AccessibilityState -> UiModeManager.getContrast()),
 * giffgaff (RN AppearanceModule), Reader (MyApplication.<init>).
 *
 * Design: doc/design/sub-service/uimode_adapter_design_v3.html
 *
 * Behaviour is UiModeLogic's (AOSP UiModeManagerService.mService method by
 * method over the OH sources); this class is the binder surface, the callback
 * lists and the Android side of UiModeLogic.Host:
 *  - applied night / device type: OhConfigurationState (the raw OH
 *    configuration of this process: ohos.system.colorMode,
 *    const.build.characteristics);
 *  - configured policy: OH settingsdata USER_SETTINGSDATA_<OH user>
 *    settings.uiappearance.darkmode_* via ContentProviderBridge.readOhUserSetting
 *    (absent and failed reads kept apart);
 *  - setApplicationNightMode: AppNightOverride (persist) + the configuration
 *    re-dispatch through ConfigurationChangeDispatcher;
 *  - permissions: Context.checkCallingOrSelfPermission (ActivityManagerAdapter),
 *    as deviceidle.
 * Callbacks: contrast and force invert state are fixed by the capability
 * table on this platform (OH7 has neither), so no event can change them and
 * registered IUiModeManagerCallbacks are never notified; projection listeners
 * likewise (no projection subsystem).  Registration itself is kept as AOSP
 * keeps it (per user / per projection type).
 */
package adapter.uimode;

import android.app.ActivityThread;
import android.app.IOnProjectionStateChangedListener;
import android.app.IUiModeManager;
import android.app.IUiModeManagerCallback;
import android.content.Context;
import android.content.pm.PackageManager;
import android.content.res.Resources;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteCallbackList;
import android.os.UserHandle;
import android.util.SparseArray;

import adapter.activity.AppNightOverride;
import adapter.activity.AppSchedulerBridge;
import adapter.activity.OhConfigurationState;
import adapter.contentprovider.ContentProviderBridge;
import adapter.contentprovider.OhSettingRead;
import adapter.core.AdapterLog;

import java.util.Arrays;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class UiModeManagerAdapter extends IUiModeManager.Stub implements IUiModeManager {

    private static final String TAG = "OH_UiModeAdapter";

    /** OH BASE_USER_RANGE: an OH uid is userId * 200000 + appId. */
    private static final int OH_BASE_USER_RANGE = 200000;

    private static volatile UiModeManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static UiModeManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (UiModeManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new UiModeManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final UiModeLogic mLogic = new UiModeLogic(new AndroidHost(), UiModeLogic.Capabilities.OH7);
    private final SparseArray<RemoteCallbackList<IUiModeManagerCallback>> mCallbacks = new SparseArray<>();
    private final SparseArray<RemoteCallbackList<IOnProjectionStateChangedListener>> mProjectionListeners =
            new SparseArray<>();

    // Stub() takes its PermissionEnforcer from the system context
    // (@EnforcePermission methods); OHServiceManager.getAdapterBinder calls
    // OHEnvironment.ensureSystemContext() before getInstance().
    private UiModeManagerAdapter() {
        AdapterLog.i(TAG, "created (route \"uimode\"; AOSP UiModeManagerService logic in-process over "
                + "OH colorMode / const.build.characteristics / settings.uiappearance.darkmode_*)");
    }

    // ------------------------------------------------------------------ mode type / night

    @Override
    public int getCurrentModeType(int displayId) {
        return mLogic.getCurrentModeType(displayId);
    }

    @Override
    public int getNightMode(int displayId) {
        return mLogic.getNightMode(displayId);
    }

    @Override
    public void setNightMode(int mode) {
        mLogic.setNightMode(mode);
    }

    @Override
    public void setNightModeCustomType(int nightModeCustomType) {
        mLogic.setNightModeCustomType(nightModeCustomType);
    }

    @Override
    public int getNightModeCustomType() {
        return mLogic.getNightModeCustomType();
    }

    @Override
    public void setAttentionModeThemeOverlay(int attentionModeThemeOverlayType) {
        mLogic.setAttentionModeThemeOverlay(attentionModeThemeOverlayType);
    }

    @Override
    public int getAttentionModeThemeOverlay() {
        return mLogic.getAttentionModeThemeOverlay();
    }

    @Override
    public void setApplicationNightMode(int mode) {
        mLogic.setApplicationNightMode(mode);
    }

    @Override
    public boolean isUiModeLocked() {
        return mLogic.isUiModeLocked();
    }

    @Override
    public boolean isNightModeLocked() {
        return mLogic.isNightModeLocked();
    }

    @Override
    public boolean setNightModeActivatedForCustomMode(int nightModeCustom, boolean active) {
        return mLogic.setNightModeActivatedForCustomMode(nightModeCustom, active);
    }

    @Override
    public boolean setNightModeActivated(boolean active) {
        return mLogic.setNightModeActivated(active);
    }

    @Override
    public long getCustomNightModeStart() {
        return mLogic.getCustomNightModeStart();
    }

    @Override
    public void setCustomNightModeStart(long time) {
        mLogic.setCustomNightModeStart(time);
    }

    @Override
    public long getCustomNightModeEnd() {
        return mLogic.getCustomNightModeEnd();
    }

    @Override
    public void setCustomNightModeEnd(long time) {
        mLogic.setCustomNightModeEnd(time);
    }

    // ------------------------------------------------------------------ car mode

    @Override
    public void enableCarMode(int flags, int priority, String callingPackage) {
        mLogic.enableCarMode(flags, priority, callingPackage);
    }

    @Override
    public void disableCarMode(int flags) {
        mLogic.disableCarMode(flags, null);
    }

    @Override
    public void disableCarModeByCallingPackage(int flags, String callingPackage) {
        mLogic.disableCarMode(flags, callingPackage);
    }

    // ------------------------------------------------------------------ projection

    @Override
    public boolean requestProjection(IBinder binder, int projectionType, String callingPackage) {
        return mLogic.requestProjection(projectionType, callingPackage);
    }

    @Override
    public boolean releaseProjection(int projectionType, String callingPackage) {
        return mLogic.releaseProjection(projectionType, callingPackage);
    }

    @Override
    public void addOnProjectionStateChangedListener(IOnProjectionStateChangedListener listener,
            int projectionType) {
        mLogic.enforceReadProjectionState("addOnProjectionStateChangedListener");
        if (projectionType == UiModeLogic.PROJECTION_TYPE_NONE) {
            return;
        }
        synchronized (mProjectionListeners) {
            RemoteCallbackList<IOnProjectionStateChangedListener> l = mProjectionListeners.get(projectionType);
            if (l == null) {
                l = new RemoteCallbackList<>();
                mProjectionListeners.put(projectionType, l);
            }
            // AOSP sends an immediate callback when a matching type is active;
            // no projection type can be active here.
            l.register(listener);
        }
    }

    @Override
    public void removeOnProjectionStateChangedListener(IOnProjectionStateChangedListener listener) {
        mLogic.enforceReadProjectionState("removeOnProjectionStateChangedListener");
        synchronized (mProjectionListeners) {
            for (int i = 0; i < mProjectionListeners.size(); ++i) {
                mProjectionListeners.valueAt(i).unregister(listener);
            }
        }
    }

    @Override
    public List<String> getProjectingPackages(int projectionType) {
        return mLogic.getProjectingPackages(projectionType);
    }

    @Override
    public int getActiveProjectionTypes() {
        return mLogic.getActiveProjectionTypes();
    }

    // ------------------------------------------------------------------ contrast / force invert

    @Override
    public void addCallback(IUiModeManagerCallback callback, int userId) {
        int user = mLogic.handleIncomingUser(userId, "addCallback");
        synchronized (mCallbacks) {
            RemoteCallbackList<IUiModeManagerCallback> l = mCallbacks.get(user);
            if (l == null) {
                l = new RemoteCallbackList<>();
                mCallbacks.put(user, l);
            }
            l.register(callback);
        }
    }

    @Override
    public void removeCallback(IUiModeManagerCallback callback, int userId) {
        int user = mLogic.handleIncomingUser(userId, "removeCallback");
        synchronized (mCallbacks) {
            RemoteCallbackList<IUiModeManagerCallback> l = mCallbacks.get(user);
            if (l != null) {
                l.unregister(callback);
                if (l.getRegisteredCallbackCount() == 0) {
                    mCallbacks.remove(user);
                }
            }
        }
    }

    @Override
    public float getContrast(int userId) {
        return mLogic.getContrast(userId);
    }

    @Override
    public int getForceInvertState(int userId) {
        return mLogic.getForceInvertState(userId);
    }

    @Override
    public int getForceInvertOverrideState(int userId, String packageName) {
        return mLogic.getForceInvertOverrideState(userId, packageName);
    }

    @Override
    public List<String> getAllForceInvertAlwaysDisableApps(int userId) {
        return mLogic.getAllForceInvertAlwaysDisableApps(userId);
    }

    @Override
    public boolean setForceInvertOverrideState(int userId, String packageName, int newState) {
        return mLogic.setForceInvertOverrideState(userId, packageName, newState);
    }

    // ------------------------------------------------------------------ platform side

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    private static final class AndroidHost implements UiModeLogic.Host {
        private final java.util.concurrent.ConcurrentHashMap<String, String> mLastRead =
                new java.util.concurrent.ConcurrentHashMap<>();

        @Override
        public String ohConfigValue(String key) {
            return OhConfigurationState.get(key);
        }

        @Override
        public boolean ohConfigurationKnown() {
            return OhConfigurationState.initialized();
        }

        @Override
        public UiModeLogic.SettingRead readOhUserSetting(String key) {
            int ohUser = Process.myUid() / OH_BASE_USER_RANGE;
            OhSettingRead r = ContentProviderBridge.readOhUserSetting(ohUser, key);
            final UiModeLogic.SettingRead out;
            String shape = null;
            switch (r.status) {
                case OhSettingRead.PRESENT:
                    out = UiModeLogic.SettingRead.present(r.value);
                    shape = r.detail;
                    break;
                case OhSettingRead.ABSENT:
                    out = UiModeLogic.SettingRead.absent();
                    break;
                default:
                    out = UiModeLogic.SettingRead.failed(r.detail);
                    break;
            }
            // Provenance of the policy reads (the device run decides whether an
            // Android app can read USER_SETTINGSDATA at all; SCOPE-uimode 9).
            // Logged when the outcome for a key changes, not on every call.
            String what = out.status == UiModeLogic.SettingRead.PRESENT
                    ? "present '" + out.value + "'" + (shape != null ? " (" + shape + ")" : "")
                    : out.status == UiModeLogic.SettingRead.ABSENT ? "absent" : "FAILED " + out.detail;
            if (!what.equals(mLastRead.put(key, what))) {
                AdapterLog.w(TAG, "[uimode] OH USER_SETTINGSDATA_" + ohUser + " " + key + " -> " + what);
            }
            return out;
        }

        @Override
        public boolean frameworkBool(String name) {
            return Resources.getSystem().getBoolean(resId(name));
        }

        @Override
        public int frameworkInteger(String name) {
            return Resources.getSystem().getInteger(resId(name));
        }

        @Override
        public List<String> frameworkStringArray(String name) {
            return Arrays.asList(Resources.getSystem().getStringArray(resId(name)));
        }

        private static int resId(String name) {
            switch (name) {
                case "config_lockUiMode": return com.android.internal.R.bool.config_lockUiMode;
                case "config_lockDayNightMode": return com.android.internal.R.bool.config_lockDayNightMode;
                case "config_defaultNightMode": return com.android.internal.R.integer.config_defaultNightMode;
                case "config_forceInvertPackageBlocklist":
                    return com.android.internal.R.array.config_forceInvertPackageBlocklist;
                default: throw new IllegalArgumentException("uimode: unknown framework resource " + name);
            }
        }

        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int currentUserId() {
            // Single-user device: the foreground user is this process's user.
            return UserHandle.myUserId();
        }

        @Override
        public boolean hasCallingOrSelfPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission)
                    == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public boolean packageHasCallingUid(String packageName) {
            Context ctx = context();
            if (packageName == null || ctx == null) {
                return false;
            }
            int callingUid = Binder.getCallingUid();
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName,
                        UserHandle.getUserId(callingUid)) == callingUid;
            } catch (PackageManager.NameNotFoundException e) {
                return false;
            }
        }

        @Override
        public int loadAppNightOverride() {
            return AppNightOverride.current();
        }

        @Override
        public void storeAppNightOverride(int nightBits) {
            AppNightOverride.store(nightBits);
        }

        @Override
        public void applyAppNightOverride(int nightBits) {
            AdapterLog.i(TAG, "[uimode] setApplicationNightMode -> night bits 0x"
                    + Integer.toHexString(nightBits) + ", re-dispatching this process's configuration");
            AppSchedulerBridge.redispatchConfiguration("UiModeManager.setApplicationNightMode");
        }

        private volatile String mLastLog;

        @Override
        public void log(String message) {
            // A caller polling the same failing getter logs the reason once.
            if (!message.equals(mLastLog)) {
                mLastLog = message;
                AdapterLog.w(TAG, message);
            }
        }
    }
}
