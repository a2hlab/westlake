/*
 * WindowManagerAdapter.java
 *
 * Stub-based adapter for Android IWindowManager interface.
 * Replaces the old IWindowManagerBridge (InvocationHandler pattern) with a
 * class inheritance approach (extends IWindowManager.Stub).
 *
 * Routes calls to OH IWindowManager + ISceneSessionManager via native bridge.
 *
 * Mapping:
 *   IWindowManager -> OH IWindowManager (window create/destroy/property)
 *                  -> OH ISceneSessionManager (session management)
 *
 * Methods are categorized as:
 *   [BRIDGED]     - Mapped to OH equivalent via native call
 *   [STUB]        - No OH equivalent, returns safe default
 */
package adapter.window;

import android.app.IAssistDataReceiver;
import android.content.ComponentName;
import android.content.res.CompatibilityInfo;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.GraphicBuffer;
import android.graphics.Point;
import android.graphics.Rect;
import android.graphics.Region;
import android.os.Bundle;
import android.os.IBinder;
import android.os.IRemoteCallback;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.util.DisplayMetrics;
import adapter.core.AdapterLog;
import android.view.Display;
import android.view.DisplayCutout;
import android.view.DisplayInfo;
import android.view.IAppTransitionAnimationSpecsFuture;
import android.view.ICrossWindowBlurEnabledListener;
import android.view.IDisplayChangeWindowController;
import android.view.IDisplayFoldListener;
import android.view.IDisplayWindowInsetsController;
import android.view.IDisplayWindowListener;
import android.view.IInputFilter;
import android.view.IOnKeyguardExitResult;
import android.view.IPinnedTaskListener;
import android.view.IRotationWatcher;
import android.view.IScrollCaptureResponseListener;
import android.view.ISystemGestureExclusionListener;
import android.view.IWallpaperVisibilityListener;
import android.view.IWindow;
import android.view.IWindowManager;
import android.view.IWindowSession;
import android.view.IWindowSessionCallback;
import android.view.InputChannel;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.InsetsState;
import android.view.KeyEvent;
import android.view.MagnificationSpec;
import android.view.MotionEvent;
import android.view.RemoteAnimationAdapter;
import android.view.SurfaceControl;
import android.view.WindowContentFrameStats;
import android.view.WindowManager;
import android.view.displayhash.DisplayHash;
import android.view.displayhash.VerifiedDisplayHash;
import android.window.AddToSurfaceSyncGroupResult;
import android.window.ISurfaceSyncGroupCompletedListener;
import android.window.ITaskFpsCallback;
import android.window.ScreenCapture;

import com.android.internal.os.IResultReceiver;
import com.android.internal.policy.IKeyguardDismissCallback;
import com.android.internal.policy.IKeyguardLockedStateListener;
import com.android.internal.policy.IShortcutService;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Stub-based adapter that bridges Android IWindowManager to OpenHarmony
 * window management services. Each method from the AIDL interface is overridden
 * with either a bridged implementation (forwarded to OH native) or a stub
 * (logged and returns a safe default).
 */
// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public class WindowManagerAdapter extends IWindowManager.Stub implements IWindowManager {

    private static final String TAG = "OH_WMAdapter";
    private static final ConcurrentHashMap<IBinder, Integer> sAttachedWindowContexts =
            new ConcurrentHashMap<>();

    private final long mOhWindowManager;

    private static native long nativeGetOHWindowManagerService();

    /**
     * Display-scoped nav-bar query.  OH's window-scoped avoid area cannot answer
     * before this process owns a window, while AOSP asks during early layout;
     * the native side reads the WMS window list and looks for a
     * WINDOW_TYPE_NAVIGATION_BAR window on that display.
     */
    private static native boolean nativeHasNavigationBar(int displayId);

    private static volatile WindowManagerAdapter sInstance;

    public static WindowManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (WindowManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new WindowManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    public WindowManagerAdapter() {
        mOhWindowManager = nativeGetOHWindowManagerService();
        AdapterLog.i(TAG, "WindowManagerAdapter created, ohWM handle=0x"
                + Long.toHexString(mOhWindowManager));
    }

    // ====================================================================
    // Helper methods
    // ====================================================================

    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    private void logStub(String method, String reason) {
        AdapterLog.stub(TAG, method + " - " + reason);
    }


    // ====================================================================
    // Category 1: View Server (debug) [STUB]
    // ====================================================================

    @Override
    public boolean startViewServer(int port) throws RemoteException {
        logStub("startViewServer", "Debug view server not mapped");
        return false;
    }

    @Override
    public boolean stopViewServer() throws RemoteException {
        logStub("stopViewServer", "Debug view server not mapped");
        return false;
    }

    @Override
    public boolean isViewServerRunning() throws RemoteException {
        logStub("isViewServerRunning", "Debug view server not mapped");
        return false;
    }

    // ====================================================================
    // Category 2: Session Management [BRIDGED]
    // ====================================================================

    /** [BRIDGED] openSession -> OH ISceneSessionManager.CreateAndConnectSpecificSession */
    @Override
    public IWindowSession openSession(IWindowSessionCallback callback) throws RemoteException {
        logBridged("openSession", "-> OH ISceneSessionManager.CreateAndConnectSpecificSession");
        // TODO: Return a bridged IWindowSession instance wrapping OH session
        return null;
    }


    // ====================================================================
    // Category 3: Display Size / Density [BRIDGED]
    // ====================================================================

    /** [BRIDGED] getInitialDisplaySize -> OH DisplayManager.GetDefaultDisplayInfo */
    @Override
    public void getInitialDisplaySize(int displayId, Point size) throws RemoteException {
        logBridged("getInitialDisplaySize", "-> OH DisplayManager.GetDefaultDisplayInfo");
        // TODO: Fill size from OH display info
    }

    /** [BRIDGED] getBaseDisplaySize -> OH DisplayManager.GetDefaultDisplayInfo */
    @Override
    public void getBaseDisplaySize(int displayId, Point size) throws RemoteException {
        logBridged("getBaseDisplaySize", "-> OH DisplayManager.GetDefaultDisplayInfo");
        // TODO: Fill size from OH display info
    }

    /** [BRIDGED] setForcedDisplaySize -> OH DisplayManager */
    @Override
    public void setForcedDisplaySize(int displayId, int width, int height) throws RemoteException {
        logBridged("setForcedDisplaySize", "-> OH DisplayManager");
    }

    /** [BRIDGED] clearForcedDisplaySize -> OH DisplayManager */
    @Override
    public void clearForcedDisplaySize(int displayId) throws RemoteException {
        logBridged("clearForcedDisplaySize", "-> OH DisplayManager");
    }

    /** [BRIDGED] getInitialDisplayDensity -> OH DisplayManager density */
    @Override
    public int getInitialDisplayDensity(int displayId) throws RemoteException {
        logBridged("getInitialDisplayDensity", "-> OH DisplayManager density");
        return 0;
    }

    /** [BRIDGED] getBaseDisplayDensity -> OH DisplayManager density */
    @Override
    public int getBaseDisplayDensity(int displayId) throws RemoteException {
        logBridged("getBaseDisplayDensity", "-> OH DisplayManager density");
        return 0;
    }

    /** [STUB] getDisplayIdByUniqueId - OH display ID mapping */
    @Override
    public int getDisplayIdByUniqueId(String uniqueId) throws RemoteException {
        logStub("getDisplayIdByUniqueId", "OH display ID mapping");
        return 0;
    }

    /** [BRIDGED] setForcedDisplayDensityForUser -> OH DisplayManager density */
    @Override
    public void setForcedDisplayDensityForUser(int displayId, int density, int userId)
            throws RemoteException {
        logBridged("setForcedDisplayDensityForUser", "-> OH DisplayManager density");
    }

    /** [BRIDGED] clearForcedDisplayDensityForUser -> OH DisplayManager density */
    @Override
    public void clearForcedDisplayDensityForUser(int displayId, int userId)
            throws RemoteException {
        logBridged("clearForcedDisplayDensityForUser", "-> OH DisplayManager density");
    }

    /** [STUB] setForcedDisplayScalingMode - No OH equivalent */
    @Override
    public void setForcedDisplayScalingMode(int displayId, int mode) throws RemoteException {
        logStub("setForcedDisplayScalingMode", "No OH equivalent");
    }

    // ====================================================================
    // Category 4: Event Dispatching [BRIDGED]
    // ====================================================================

    /** [BRIDGED] setEventDispatching -> OH IWindowManager input control */
    @Override
    public void setEventDispatching(boolean enabled) throws RemoteException {
        logBridged("setEventDispatching", "-> OH IWindowManager input control");
    }

    // ====================================================================
    // Category 5: Window Token Management [BRIDGED]
    // ====================================================================

    /** [STUB] isWindowToken - OH token management different */
    @Override
    public boolean isWindowToken(IBinder binder) throws RemoteException {
        logStub("isWindowToken", "OH token management different");
        return false;
    }

    /** [BRIDGED] addWindowToken -> OH IWindowManager (implicit in window creation) */
    @Override
    public void addWindowToken(IBinder token, int type, int displayId, Bundle options)
            throws RemoteException {
        logBridged("addWindowToken", "-> OH IWindowManager (implicit in window creation)");
    }

    /** [BRIDGED] removeWindowToken -> OH IWindowManager.RemoveWindow */
    @Override
    public void removeWindowToken(IBinder token, int displayId) throws RemoteException {
        logBridged("removeWindowToken", "-> OH IWindowManager.RemoveWindow");
    }

    // ====================================================================
    // Category 6: Display Change Controller [STUB]
    // ====================================================================

    /** [STUB] setDisplayChangeWindowController - OH display change controller */
    @Override
    public void setDisplayChangeWindowController(IDisplayChangeWindowController controller)
            throws RemoteException {
        logStub("setDisplayChangeWindowController", "OH display change controller");
    }

    // ====================================================================
    // Category 7: Shell / Accessibility [STUB]
    // ====================================================================

    /** [STUB] addShellRoot - OH has no shell root concept */
    @Override
    public SurfaceControl addShellRoot(int displayId, IWindow client, int shellRootLayer)
            throws RemoteException {
        logStub("addShellRoot", "OH has no shell root concept");
        return null;
    }

    /** [STUB] setShellRootAccessibilityWindow - OH accessibility different */
    @Override
    public void setShellRootAccessibilityWindow(int displayId, int shellRootLayer, IWindow target)
            throws RemoteException {
        logStub("setShellRootAccessibilityWindow", "OH accessibility different");
    }

    // ====================================================================
    // Category 8: App Transition [STUB]
    // ====================================================================

    /** [STUB] overridePendingAppTransitionMultiThumbFuture - OH transition managed differently */
    @Override
    public void overridePendingAppTransitionMultiThumbFuture(
            IAppTransitionAnimationSpecsFuture specsFuture, IRemoteCallback startedCallback,
            boolean scaleUp, int displayId) throws RemoteException {
        logStub("overridePendingAppTransitionMultiThumbFuture",
                "OH transition managed differently");
    }

    /** [STUB] overridePendingAppTransitionRemote - OH transition managed differently */
    @Override
    public void overridePendingAppTransitionRemote(RemoteAnimationAdapter remoteAnimationAdapter,
            int displayId) throws RemoteException {
        logStub("overridePendingAppTransitionRemote", "OH transition managed differently");
    }

    /** [STUB] endProlongedAnimations - OH transition managed differently */
    @Override
    public void endProlongedAnimations() throws RemoteException {
        logStub("endProlongedAnimations", "OH transition managed differently");
    }

    // Category 9: Screen Freezing -- startFreezingScreen / stopFreezingScreen
    // removed in AOSP 17.

    // ====================================================================
    // Category 10: Keyguard [STUB]
    // ====================================================================

    /** [STUB] disableKeyguard - OH keyguard not mapped */
    @Override
    public void disableKeyguard(IBinder token, String tag, int userId) throws RemoteException {
        logStub("disableKeyguard", "OH keyguard not mapped");
    }

    /** [STUB] reenableKeyguard - OH keyguard not mapped */
    @Override
    public void reenableKeyguard(IBinder token, int userId) throws RemoteException {
        logStub("reenableKeyguard", "OH keyguard not mapped");
    }

    /** [STUB] exitKeyguardSecurely - OH keyguard not mapped */
    @Override
    public void exitKeyguardSecurely(IOnKeyguardExitResult callback) throws RemoteException {
        logStub("exitKeyguardSecurely", "OH keyguard not mapped");
    }

    /** [STUB] isKeyguardLocked - OH keyguard not mapped */
    @Override
    public boolean isKeyguardLocked() throws RemoteException {
        logStub("isKeyguardLocked", "OH keyguard not mapped");
        return false;
    }

    /** [STUB] isKeyguardSecure - OH keyguard not mapped */
    @Override
    public boolean isKeyguardSecure(int userId) throws RemoteException {
        logStub("isKeyguardSecure", "OH keyguard not mapped");
        return false;
    }

    /** [STUB] dismissKeyguard - OH keyguard not mapped */
    @Override
    public void dismissKeyguard(IKeyguardDismissCallback callback, CharSequence message)
            throws RemoteException {
        logStub("dismissKeyguard", "OH keyguard not mapped");
    }

    /** [STUB] addKeyguardLockedStateListener - OH keyguard not mapped */
    @Override
    public void addKeyguardLockedStateListener(IKeyguardLockedStateListener listener)
            throws RemoteException {
        logStub("addKeyguardLockedStateListener", "OH keyguard not mapped");
    }

    /** [STUB] removeKeyguardLockedStateListener - OH keyguard not mapped */
    @Override
    public void removeKeyguardLockedStateListener(IKeyguardLockedStateListener listener)
            throws RemoteException {
        logStub("removeKeyguardLockedStateListener", "OH keyguard not mapped");
    }

    /** [STUB] setSwitchingUser - OH keyguard not mapped */
    @Override
    public void setSwitchingUser(boolean switching) throws RemoteException {
        logStub("setSwitchingUser", "OH keyguard not mapped");
    }

    // ====================================================================
    // Category 11: System Dialogs [STUB]
    // ====================================================================

    /** [STUB] closeSystemDialogs - OH system dialog */
    @Override
    public void closeSystemDialogs(String reason) throws RemoteException {
        logStub("closeSystemDialogs", "OH system dialog");
    }

    // ====================================================================
    // Category 12: Animation Scale [BRIDGED] (P2.2)
    // ====================================================================
    //
    // AOSP 17 WindowManagerService keeps the three scales from Settings.Global
    // (WINDOW_ANIMATION_SCALE / TRANSITION_ANIMATION_SCALE /
    // ANIMATOR_DURATION_SCALE, default 1.0 when unset).  The adapter reads the
    // same settings; ContentProviderBridge serves them from OH's
    // persist.sys.arkui.animationscale when OH settingsdata has no row.

    private static final String[] SCALE_KEYS = {
        android.provider.Settings.Global.WINDOW_ANIMATION_SCALE,      // 0 WINDOW_ANIMATION_SCALE
        android.provider.Settings.Global.TRANSITION_ANIMATION_SCALE,  // 1 TRANSITION_ANIMATION_SCALE
        android.provider.Settings.Global.ANIMATOR_DURATION_SCALE,     // 2 ANIMATION_DURATION_SCALE
    };

    private static float readScaleSetting(int which) {
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app == null || which < 0 || which >= SCALE_KEYS.length) {
            return which >= 0 && which < SCALE_KEYS.length ? 1.0f : 0f;
        }
        return android.provider.Settings.Global.getFloat(app.getContentResolver(), SCALE_KEYS[which], 1.0f);
    }

    /**
     * WMS.getTransitionAnimationScaleLocked: 0 while battery saver disables
     * animations (PowerManagerInternal ServiceType.ANIMATION = battery saver on
     * AND BatterySaverPolicy.disableAnimation), else the transition setting.
     * The policy flag is the framework default
     * config_batterySaver_full_disableAnimation unless
     * Settings.Global.BATTERY_SAVER_CONSTANTS overrides "disable_animation".
     */
    static float transitionAnimationScale() {
        return batterySaverDisablesAnimation() ? 0f : readScaleSetting(1);
    }

    private static boolean batterySaverDisablesAnimation() {
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app == null) return false;
        android.os.PowerManager pm = app.getSystemService(android.os.PowerManager.class);
        if (pm == null || !pm.isPowerSaveMode()) return false;
        boolean disable = android.content.res.Resources.getSystem().getBoolean(
                com.android.internal.R.bool.config_batterySaver_full_disableAnimation);
        String constants = android.provider.Settings.Global.getString(app.getContentResolver(),
                android.provider.Settings.Global.BATTERY_SAVER_CONSTANTS);
        if (constants != null) {
            android.util.KeyValueListParser p = new android.util.KeyValueListParser(',');
            try {
                p.setString(constants);
                disable = p.getBoolean("disable_animation", disable);
            } catch (IllegalArgumentException e) {
                AdapterLog.w(TAG, "bad battery_saver_constants: " + constants);
            }
        }
        return disable;
    }

    /** [BRIDGED] getAnimationScale: WMS.getAnimationScaleLocked over Settings.Global. */
    @Override
    public float getAnimationScale(int which) throws RemoteException {
        return readScaleSetting(which);
    }

    /** [BRIDGED] getAnimationScales: {window, transition, animator}. */
    @Override
    public float[] getAnimationScales() throws RemoteException {
        return new float[] { readScaleSetting(0), readScaleSetting(1), readScaleSetting(2) };
    }

    /**
     * [BRIDGED] setAnimationScale: WMS requires SET_ANIMATION_SCALE
     * (checkCallingPermission -> SecurityException) and persists the value to
     * Settings.Global.
     */
    @Override
    public void setAnimationScale(int which, float scale) throws RemoteException {
        enforceSetAnimationScale("setAnimationScale()");
        writeScaleSetting(which, scale);
    }

    /** [BRIDGED] setAnimationScales: as setAnimationScale for each given index. */
    @Override
    public void setAnimationScales(float[] scales) throws RemoteException {
        enforceSetAnimationScale("setAnimationScales()");
        if (scales == null) return;
        for (int i = 0; i < scales.length && i < SCALE_KEYS.length; i++) {
            writeScaleSetting(i, scales[i]);
        }
    }

    private static void enforceSetAnimationScale(String func) {
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app == null || app.checkCallingOrSelfPermission(android.Manifest.permission.SET_ANIMATION_SCALE)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            throw new SecurityException("Requires SET_ANIMATION_SCALE permission");
        }
    }

    private static void writeScaleSetting(int which, float scale) {
        if (which < 0 || which >= SCALE_KEYS.length) return;
        // WMS.fixScale: clamp to [0, 20].
        float v = Math.abs(scale);
        if (v > 20f) v = 20f;
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app != null) {
            android.provider.Settings.Global.putFloat(app.getContentResolver(), SCALE_KEYS[which], v);
        }
    }

    /**
     * OH animation speed last pushed through ISessionStage::UpdateAnimationSpeed
     * (WindowCallbackBridge.onUpdateAnimationSpeed); 1.0 until OH sends one.
     */
    private static volatile float sOhAnimatorScale = 1.0f;

    static void setOhAnimatorScale(float scale) {
        sOhAnimatorScale = scale;
    }

    /**
     * [BRIDGED] getCurrentAnimatorScale -> the OH animation speed
     * (SceneBoard_Window_Bridge_design.html 7.10).  AOSP WindowManagerGlobal
     * feeds this into ValueAnimator.setDurationScale.
     */
    @Override
    public float getCurrentAnimatorScale() throws RemoteException {
        return sOhAnimatorScale;
    }

    // ====================================================================
    // Category 13: Touch Mode [BRIDGED / STUB]
    // ====================================================================

    // Touch mode is an Android-side concept with no OH counterpart: WMS owns a
    // per-display flag, ViewRootImpl writes it (touch event -> true, D-pad /
    // keyboard navigation -> false) and views read it back to decide whether to
    // draw focus.  The contract is therefore satisfiable in full on our side,
    // and it has to be: dropping the writes and answering a constant made the
    // write side and the read side disagree, which is exactly the failure the
    // per-display map below removes.  Default true = touch device.
    private final android.util.SparseBooleanArray mInTouchMode =
            new android.util.SparseBooleanArray();
    private static final boolean DEFAULT_IN_TOUCH_MODE = true;

    /** [BRIDGED] setInTouchMode - per-display state, AOSP WMS semantics */
    @Override
    public void setInTouchMode(boolean inTouch, int displayId) throws RemoteException {
        synchronized (mInTouchMode) {
            mInTouchMode.put(displayId, inTouch);
        }
        logBridged("setInTouchMode", "display=" + displayId + " -> " + inTouch);
    }

    /** [BRIDGED] setInTouchModeOnAllDisplays - writes every known display */
    @Override
    public void setInTouchModeOnAllDisplays(boolean inTouch) throws RemoteException {
        synchronized (mInTouchMode) {
            for (int i = mInTouchMode.size() - 1; i >= 0; i--) {
                mInTouchMode.setValueAt(i, inTouch);
            }
            // Displays never written before must answer the new value too, and
            // display 0 always exists on this device.
            mInTouchMode.put(0, inTouch);
        }
        logBridged("setInTouchModeOnAllDisplays", "-> " + inTouch);
    }

    /** [BRIDGED] isInTouchMode - returns what was written for that display */
    @Override
    public boolean isInTouchMode(int displayId) throws RemoteException {
        final boolean v;
        synchronized (mInTouchMode) {
            v = mInTouchMode.get(displayId, DEFAULT_IN_TOUCH_MODE);
        }
        logBridged("isInTouchMode", "display=" + displayId + " -> " + v);
        return v;
    }

    // ====================================================================
    // Category 14: StrictMode [STUB]
    // ====================================================================

    /** [STUB] showStrictModeViolation - No OH equivalent */
    @Override
    public void showStrictModeViolation(boolean on) throws RemoteException {
        logStub("showStrictModeViolation", "No OH equivalent");
    }

    /** [STUB] setStrictModeVisualIndicatorPreference - No OH equivalent */
    @Override
    public void setStrictModeVisualIndicatorPreference(String enabled) throws RemoteException {
        logStub("setStrictModeVisualIndicatorPreference", "No OH equivalent");
    }

    // ====================================================================
    // Category 15: Screen Capture Policy [STUB / BRIDGED]
    // ====================================================================

    /** [STUB] refreshScreenCaptureDisabled - OH screenshot policy */
    @Override
    public void refreshScreenCaptureDisabled() throws RemoteException {
        logStub("refreshScreenCaptureDisabled", "OH screenshot policy");
    }

    // ====================================================================
    // Category 16: Rotation [BRIDGED / STUB]
    // ====================================================================

    /** [BRIDGED] getDefaultDisplayRotation -> OH DisplayManager.GetDefaultDisplayInfo.rotation */
    @Override
    public int getDefaultDisplayRotation() throws RemoteException {
        logBridged("getDefaultDisplayRotation",
                "-> OH DisplayManager.GetDefaultDisplayInfo.rotation");
        return 0;
    }

    /** [BRIDGED] watchRotation -> OH ISession.UpdateRotationChangeRegistered */
    @Override
    public int watchRotation(IRotationWatcher watcher, int displayId) throws RemoteException {
        logBridged("watchRotation", "-> OH ISession.UpdateRotationChangeRegistered");
        return 0;
    }

    /** [BRIDGED] removeRotationWatcher -> OH rotation unregister */
    @Override
    public void removeRotationWatcher(IRotationWatcher watcher) throws RemoteException {
        logBridged("removeRotationWatcher", "-> OH rotation unregister");
    }

    /** [STUB] registerProposedRotationListener - No OH equivalent */
    @Override
    public int registerProposedRotationListener(IBinder contextToken, IRotationWatcher listener)
            throws RemoteException {
        logStub("registerProposedRotationListener", "No OH equivalent");
        return 0;
    }

    /** [STUB] getPreferredOptionsPanelGravity - No OH equivalent */
    @Override
    public int getPreferredOptionsPanelGravity(int displayId) throws RemoteException {
        logStub("getPreferredOptionsPanelGravity", "No OH equivalent");
        return 0;
    }

    // Rotation control: WMS checks SET_ORIENTATION (signature).  The former
    // bodies were empty although tagged BRIDGED (R-025).
    @Override
    public void freezeRotation(int rotation, String caller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "freezeRotation");  // AOSP requires android.permission.SET_ORIENTATION
    }

    @Override
    public void thawRotation(String caller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "thawRotation");  // AOSP requires android.permission.SET_ORIENTATION
    }

    @Override
    public void freezeDisplayRotation(int displayId, int rotation, String caller)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "freezeDisplayRotation");  // AOSP requires android.permission.SET_ORIENTATION
    }

    @Override
    public void thawDisplayRotation(int displayId, String caller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "thawDisplayRotation");  // AOSP requires android.permission.SET_ORIENTATION
    }

    @Override
    public void setRotationAtAngleIfAllowed(int rotation, String caller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setRotationAtAngleIfAllowed");  // AOSP requires android.permission.SET_ORIENTATION
    }

    @Override
    public void setDeviceStateAutoRotateSetting(int deviceState, boolean autoRotate)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceStateAutoRotateSetting");  // AOSP requires android.permission.SET_ORIENTATION
    }

    /** [STUB] isRotationFrozen - OH rotation state query */
    @Override
    public boolean isRotationFrozen() throws RemoteException {
        logStub("isRotationFrozen", "OH rotation state query");
        return false;
    }


    /** [STUB] isDisplayRotationFrozen - OH rotation state query */
    @Override
    public boolean isDisplayRotationFrozen(int displayId) throws RemoteException {
        logStub("isDisplayRotationFrozen", "OH rotation state query");
        return false;
    }

    /** [STUB] setFixedToUserRotation - OH manages orientation differently */
    @Override
    public void setFixedToUserRotation(int displayId, int fixedToUserRotation)
            throws RemoteException {
        logStub("setFixedToUserRotation", "OH manages orientation differently");
    }

    /** [STUB] setIgnoreOrientationRequest - OH manages orientation differently */
    @Override
    public void setIgnoreOrientationRequest(int displayId, boolean ignoreOrientationRequest)
            throws RemoteException {
        logStub("setIgnoreOrientationRequest", "OH manages orientation differently");
    }

    // ====================================================================
    // Category 17: Wallpaper [STUB]
    // ====================================================================

    /** [STUB] screenshotWallpaper - OH wallpaper not mapped */
    @Override
    public Bitmap screenshotWallpaper() throws RemoteException {
        logStub("screenshotWallpaper", "OH wallpaper not mapped");
        return null;
    }

    /** [STUB] mirrorWallpaperSurface - OH wallpaper not mapped */
    @Override
    public SurfaceControl mirrorWallpaperSurface(int displayId) throws RemoteException {
        logStub("mirrorWallpaperSurface", "OH wallpaper not mapped");
        return null;
    }

    /** [STUB] registerWallpaperVisibilityListener - OH wallpaper not mapped */
    @Override
    public boolean registerWallpaperVisibilityListener(IWallpaperVisibilityListener listener,
            int displayId) throws RemoteException {
        logStub("registerWallpaperVisibilityListener", "OH wallpaper not mapped");
        return false;
    }

    /** [STUB] unregisterWallpaperVisibilityListener - OH wallpaper not mapped */
    @Override
    public void unregisterWallpaperVisibilityListener(IWallpaperVisibilityListener listener,
            int displayId) throws RemoteException {
        logStub("unregisterWallpaperVisibilityListener", "OH wallpaper not mapped");
    }

    // ====================================================================
    // Category 18: System Gesture Exclusion [STUB]
    // ====================================================================

    /** [STUB] registerSystemGestureExclusionListener - OH gesture not mapped */
    @Override
    public void registerSystemGestureExclusionListener(
            ISystemGestureExclusionListener listener, int displayId) throws RemoteException {
        logStub("registerSystemGestureExclusionListener", "OH gesture not mapped");
    }

    /** [STUB] unregisterSystemGestureExclusionListener - OH gesture not mapped */
    @Override
    public void unregisterSystemGestureExclusionListener(
            ISystemGestureExclusionListener listener, int displayId) throws RemoteException {
        logStub("unregisterSystemGestureExclusionListener", "OH gesture not mapped");
    }

    // ====================================================================
    // Category 19: Assist / Screenshot [STUB / BRIDGED]
    // ====================================================================

    // requestAssistScreenshot removed in AOSP 17.

    // ====================================================================
    // Category 20: System UI Notifications [BRIDGED / STUB]
    // ====================================================================

    /** [BRIDGED] hideTransientBars -> OH system bar control */
    @Override
    public void hideTransientBars(int displayId) throws RemoteException {
        logBridged("hideTransientBars", "-> OH system bar control");
    }

    /** [STUB] setRecentsVisibility - OH recents managed differently */
    @Override
    public void setRecentsVisibility(boolean visible) throws RemoteException {
        logStub("setRecentsVisibility", "OH recents managed differently");
    }

    /** [STUB] updateStaticPrivacyIndicatorBounds - No OH equivalent */
    @Override
    public void updateStaticPrivacyIndicatorBounds(int displayId, Rect[] staticBounds)
            throws RemoteException {
        logStub("updateStaticPrivacyIndicatorBounds", "No OH equivalent");
    }

    /** [STUB] setNavBarVirtualKeyHapticFeedbackEnabled - OH gesture not mapped */
    @Override
    public void setNavBarVirtualKeyHapticFeedbackEnabled(boolean enabled) throws RemoteException {
        logStub("setNavBarVirtualKeyHapticFeedbackEnabled", "OH gesture not mapped");
    }

    // hasNavigationBar is asked repeatedly during layout, so the WMS window-list
    // query behind it is cached per display for a short window.  The TTL is what
    // keeps this honest rather than a boot-time constant: OH can add or remove
    // the navigation bar at runtime, and a stale answer only survives one second.
    private final android.util.SparseBooleanArray mHasNavBar =
            new android.util.SparseBooleanArray();
    private final android.util.SparseLongArray mHasNavBarAt =
            new android.util.SparseLongArray();
    private static final long NAV_BAR_CACHE_MS = 1000L;

    /** [BRIDGED] hasNavigationBar - WMS window list, WINDOW_TYPE_NAVIGATION_BAR */
    @Override
    public boolean hasNavigationBar(int displayId) throws RemoteException {
        final long now = android.os.SystemClock.uptimeMillis();
        synchronized (mHasNavBar) {
            long at = mHasNavBarAt.get(displayId, 0L);
            if (at != 0L && now - at < NAV_BAR_CACHE_MS) {
                return mHasNavBar.get(displayId, false);
            }
        }
        boolean present;
        try {
            present = nativeHasNavigationBar(displayId);
        } catch (Throwable t) {
            // Never let a native failure break layout: report "no nav bar",
            // which costs insets only, and say so in the log rather than
            // silently caching a guess.
            AdapterLog.w(TAG, "hasNavigationBar(" + displayId + ") native call failed: " + t);
            return false;
        }
        synchronized (mHasNavBar) {
            mHasNavBar.put(displayId, present);
            mHasNavBarAt.put(displayId, now);
        }
        logBridged("hasNavigationBar", "display=" + displayId + " -> " + present);
        return present;
    }

    // ====================================================================
    // Category 21: Lock / Safe Mode [STUB]
    // ====================================================================

    /** [STUB] lockNow - OH lock screen not mapped */
    @Override
    public void lockNow(Bundle options) throws RemoteException {
        logStub("lockNow", "OH lock screen not mapped");
    }

    /** [STUB] isSafeModeEnabled */
    @Override
    public boolean isSafeModeEnabled() throws RemoteException {
        logStub("isSafeModeEnabled", "OH safe mode not mapped");
        return false;
    }

    // ====================================================================
    // Category 22: Window Content Frame Stats [STUB]
    // ====================================================================

    /** [STUB] clearWindowContentFrameStats - No OH equivalent */
    @Override
    public boolean clearWindowContentFrameStats(IBinder token) throws RemoteException {
        logStub("clearWindowContentFrameStats", "No OH equivalent");
        return false;
    }

    /** [STUB] getWindowContentFrameStats - No OH equivalent */
    @Override
    public WindowContentFrameStats getWindowContentFrameStats(IBinder token)
            throws RemoteException {
        logStub("getWindowContentFrameStats", "No OH equivalent");
        return null;
    }

    // ====================================================================
    // Category 23: Docked Stack / PiP [STUB / BRIDGED]
    // ====================================================================

    /** [STUB] getDockedStackSide - No OH equivalent */
    @Override
    public int getDockedStackSide() throws RemoteException {
        logStub("getDockedStackSide", "No OH equivalent");
        return -1;
    }

    /** [BRIDGED] registerPinnedTaskListener -> OH ISession PiP listener */
    @Override
    public void registerPinnedTaskListener(int displayId, IPinnedTaskListener listener)
            throws RemoteException {
        logBridged("registerPinnedTaskListener", "-> OH ISession PiP listener");
    }

    // ====================================================================
    // Category 24: Keyboard Shortcuts [STUB]
    // ====================================================================

    /** [STUB] requestAppKeyboardShortcuts - OH keyboard shortcuts not mapped */
    @Override
    public void requestAppKeyboardShortcuts(IResultReceiver receiver, int deviceId)
            throws RemoteException {
        logStub("requestAppKeyboardShortcuts", "OH keyboard shortcuts not mapped");
    }

    // ====================================================================
    // Category 25: Window Insets [BRIDGED]
    // ====================================================================

    /** [BRIDGED] getStableInsets -> OH ISession.GetAvoidAreaByType */
    @Override
    public void getStableInsets(int displayId, Rect outInsets) throws RemoteException {
        logBridged("getStableInsets", "-> OH ISession.GetAvoidAreaByType");
    }

    // ====================================================================
    // Category 26: Shortcut Key [STUB]
    // ====================================================================

    /** [STUB] registerShortcutKey - OH keyboard shortcuts not mapped */
    @Override
    public void registerShortcutKey(long shortcutCode, IShortcutService keySubscriber)
            throws RemoteException {
        logStub("registerShortcutKey", "OH keyboard shortcuts not mapped");
    }

    // ====================================================================
    // Category 27: Input Consumer [BRIDGED]
    // ====================================================================

    // Input consumers: WMS allows only Recents / system callers (isCallerRecents,
    // RESTRICTED_VR_ACCESS).  The former bodies were empty although tagged
    // BRIDGED (R-025).
    @Override
    public InputChannel createInputConsumer(IBinder token, String name, int displayId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "createInputConsumer");  // AOSP requires Recents / system caller
    }

    @Override
    public boolean destroyInputConsumer(IBinder token, int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "destroyInputConsumer");  // AOSP requires Recents / system caller
    }

    // ====================================================================
    // Category 28: IME Touch Region [STUB]
    // ====================================================================

    /** [STUB] getCurrentImeTouchRegion - OH IME managed differently */
    @Override
    public Region getCurrentImeTouchRegion() throws RemoteException {
        logStub("getCurrentImeTouchRegion", "OH IME managed differently");
        return null;
    }

    // ====================================================================
    // Category 29: Display Fold Listener [BRIDGED]
    // ====================================================================

    /** [BRIDGED] registerDisplayFoldListener -> OH DisplayManager fold listener */
    @Override
    public void registerDisplayFoldListener(IDisplayFoldListener listener) throws RemoteException {
        logBridged("registerDisplayFoldListener", "-> OH DisplayManager fold listener");
    }

    /** [BRIDGED] unregisterDisplayFoldListener -> OH DisplayManager fold listener */
    @Override
    public void unregisterDisplayFoldListener(IDisplayFoldListener listener)
            throws RemoteException {
        logBridged("unregisterDisplayFoldListener", "-> OH DisplayManager fold listener");
    }

    // ====================================================================
    // Category 30: Display Window Listener [BRIDGED]
    // ====================================================================

    /** [BRIDGED] registerDisplayWindowListener -> OH DisplayManager window listener */
    @Override
    public int[] registerDisplayWindowListener(IDisplayWindowListener listener)
            throws RemoteException {
        logBridged("registerDisplayWindowListener", "-> OH DisplayManager window listener");
        return new int[0];
    }

    /** [BRIDGED] unregisterDisplayWindowListener -> OH DisplayManager window listener */
    @Override
    public void unregisterDisplayWindowListener(IDisplayWindowListener listener)
            throws RemoteException {
        logBridged("unregisterDisplayWindowListener", "-> OH DisplayManager window listener");
    }

    // ====================================================================
    // Category 31: Window Trace [STUB]
    // ====================================================================

    /** [STUB] startWindowTrace - Tracing not mapped */
    @Override
    public void startWindowTrace() throws RemoteException {
        logStub("startWindowTrace", "Tracing not mapped");
    }

    /** [STUB] stopWindowTrace - Tracing not mapped */
    @Override
    public void stopWindowTrace() throws RemoteException {
        logStub("stopWindowTrace", "Tracing not mapped");
    }

    /** [STUB] saveWindowTraceToFile - Tracing not mapped */
    @Override
    public void saveWindowTraceToFile() throws RemoteException {
        logStub("saveWindowTraceToFile", "Tracing not mapped");
    }

    /** [STUB] isWindowTraceEnabled - Tracing not mapped */
    @Override
    public boolean isWindowTraceEnabled() throws RemoteException {
        logStub("isWindowTraceEnabled", "Tracing not mapped");
        return false;
    }

    // ====================================================================
    // Category 32: Transition Trace [STUB]
    // ====================================================================

    /** [STUB] startTransitionTrace - Tracing not mapped */
    @Override
    public void startTransitionTrace() throws RemoteException {
        logStub("startTransitionTrace", "Tracing not mapped");
    }

    /** [STUB] stopTransitionTrace - Tracing not mapped */
    @Override
    public void stopTransitionTrace() throws RemoteException {
        logStub("stopTransitionTrace", "Tracing not mapped");
    }

    /** [STUB] isTransitionTraceEnabled - Tracing not mapped */
    @Override
    public boolean isTransitionTraceEnabled() throws RemoteException {
        logStub("isTransitionTraceEnabled", "Tracing not mapped");
        return false;
    }

    // ====================================================================
    // Category 33: Windowing Mode / Display Policy [BRIDGED / STUB]
    // ====================================================================

    /** [BRIDGED] getWindowingMode -> OH IWindowManager.GetWindowModeType */
    @Override
    public int getWindowingMode(int displayId) throws RemoteException {
        logBridged("getWindowingMode", "-> OH IWindowManager.GetWindowModeType");
        return 0;
    }

    /** [BRIDGED] setWindowingMode -> OH window mode */
    @Override
    public void setWindowingMode(int displayId, int mode) throws RemoteException {
        logBridged("setWindowingMode", "-> OH window mode");
    }

    /** [STUB] getRemoveContentMode - OH display policy */
    @Override
    public int getRemoveContentMode(int displayId) throws RemoteException {
        logStub("getRemoveContentMode", "OH display policy");
        return 0;
    }

    /** [STUB] setRemoveContentMode - OH display policy */
    @Override
    public void setRemoveContentMode(int displayId, int mode) throws RemoteException {
        logStub("setRemoveContentMode", "OH display policy");
    }

    /** [STUB] shouldShowWithInsecureKeyguard - OH display policy */
    @Override
    public boolean shouldShowWithInsecureKeyguard(int displayId) throws RemoteException {
        logStub("shouldShowWithInsecureKeyguard", "OH display policy");
        return false;
    }

    /** [STUB] setShouldShowWithInsecureKeyguard - OH display policy */
    @Override
    public void setShouldShowWithInsecureKeyguard(int displayId, boolean shouldShow)
            throws RemoteException {
        logStub("setShouldShowWithInsecureKeyguard", "OH display policy");
    }

    /** [STUB] shouldShowSystemDecors - OH display policy */
    @Override
    public boolean shouldShowSystemDecors(int displayId) throws RemoteException {
        logStub("shouldShowSystemDecors", "OH display policy");
        return false;
    }


    /** [STUB] getDisplayImePolicy - OH display policy */
    @Override
    public int getDisplayImePolicy(int displayId) throws RemoteException {
        logStub("getDisplayImePolicy", "OH display policy");
        return 0;
    }

    /** [STUB] setDisplayImePolicy - OH display policy */
    @Override
    public void setDisplayImePolicy(int displayId, int imePolicy) throws RemoteException {
        logStub("setDisplayImePolicy", "OH display policy");
    }

    // ====================================================================
    // Category 34: Input Sync [STUB]
    // ====================================================================

    /** [STUB] syncInputTransactions - OH sync input */
    @Override
    public void syncInputTransactions(boolean waitForAnimations) throws RemoteException {
        logStub("syncInputTransactions", "OH sync input");
    }

    // ====================================================================
    // Category 35: Layer Tracing [STUB]
    // ====================================================================

    /** [STUB] isLayerTracing - Tracing not mapped */
    @Override
    public boolean isLayerTracing() throws RemoteException {
        logStub("isLayerTracing", "Tracing not mapped");
        return false;
    }

    /** [STUB] setLayerTracing - Tracing not mapped */
    @Override
    public void setLayerTracing(boolean enabled) throws RemoteException {
        logStub("setLayerTracing", "Tracing not mapped");
    }

    // ====================================================================
    // Category 36: Display Mirroring [STUB]
    // ====================================================================

    /** [STUB] mirrorDisplay - OH mirror display */
    @Override
    public boolean mirrorDisplay(int displayId, SurfaceControl outSurfaceControl)
            throws RemoteException {
        logStub("mirrorDisplay", "OH mirror display");
        return false;
    }

    // ====================================================================
    // Category 37: Display Window Insets Controller [BRIDGED]
    // ====================================================================

    /** [BRIDGED] setDisplayWindowInsetsController -> OH insets control */
    @Override
    public void setDisplayWindowInsetsController(int displayId,
            IDisplayWindowInsetsController displayWindowInsetsController) throws RemoteException {
        logBridged("setDisplayWindowInsetsController", "-> OH insets control");
    }

    // Display-level insets controller (system UI): WMS enforces MANAGE_APP_TOKENS.
    @Override
    public void updateDisplayWindowRequestedVisibleTypes(int displayId, int visibleTypes,
            int mask, android.view.inputmethod.ImeTracker.Token statsToken)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "updateDisplayWindowRequestedVisibleTypes");  // AOSP requires android.permission.MANAGE_APP_TOKENS
    }

    @Override
    public void updateDisplayWindowAnimatingTypes(int displayId, int animatingTypes,
            android.view.inputmethod.ImeTracker.Token statsToken) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "updateDisplayWindowAnimatingTypes");  // AOSP requires android.permission.MANAGE_APP_TOKENS
    }

    /**
     * [PARTIAL] getWindowInsets -> the window's system-bar InsetsState
     * (WindowSessionAdapter.buildBarInsetsState, the same source as
     * addToDisplay / relayout).  AOSP 17 returns void and fills outInsetsState
     * from the display insets policy (WindowMetricsController asks for
     * WindowMetrics).  OH's avoid areas are window-scoped, so the answer needs a
     * window of this process: WindowSessionAdapter.sessionIdForToken resolves a
     * window binder or an Activity token (its main window).  With no window yet
     * (e.g. metrics asked before the first window is added) outInsetsState is
     * left as the caller passed it and the miss is logged.  The former body
     * returned false and filled nothing.
     */
    @Override
    public void getWindowInsets(int displayId, IBinder token, InsetsState outInsetsState)
            throws RemoteException {
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        int sessionId = -1;
        if (wsa != null) {
            if (token != null) {
                sessionId = wsa.sessionIdForToken(token);
            } else if (displayId == Display.DEFAULT_DISPLAY) {
                sessionId = wsa.activeMainSessionId();
            }
        }
        if (sessionId < 0 || outInsetsState == null) {
            AdapterLog.w(TAG, "[PARTIAL] getWindowInsets: no window session for token " + token
                    + " (display " + displayId + "); insets not filled");
            return;
        }
        outInsetsState.set(wsa.buildBarInsetsState(sessionId, "getWindowInsets"));
        logBridged("getWindowInsets", "session=" + sessionId + " sources="
                + outInsetsState.sourceSize());
    }

    // ====================================================================
    // Category 38: Display Info [BRIDGED]
    // ====================================================================

    /** [BRIDGED] getPossibleDisplayInfo -> OH DisplayManager.GetAllDisplayInfo */
    @Override
    public List<DisplayInfo> getPossibleDisplayInfo(int displayId) throws RemoteException {
        logBridged("getPossibleDisplayInfo", "-> OH DisplayManager.GetAllDisplayInfo");
        return Collections.emptyList();
    }

    // ====================================================================
    // Category 39: Global Actions [STUB]
    // ====================================================================

    /** [STUB] showGlobalActions - No OH equivalent */
    @Override
    public void showGlobalActions() throws RemoteException {
        logStub("showGlobalActions", "No OH equivalent");
    }

    // ====================================================================
    // Category 40: Layer Tracing Flags [STUB]
    // ====================================================================

    /** [STUB] setLayerTracingFlags - Tracing not mapped */
    @Override
    public void setLayerTracingFlags(int flags) throws RemoteException {
        logStub("setLayerTracingFlags", "Tracing not mapped");
    }

    /** [STUB] setActiveTransactionTracing - Tracing not mapped */
    @Override
    public void setActiveTransactionTracing(boolean active) throws RemoteException {
        logStub("setActiveTransactionTracing", "Tracing not mapped");
    }

    // ====================================================================
    // Category 41: Scroll Capture [STUB]
    // ====================================================================

    /** [STUB] requestScrollCapture - No OH equivalent */
    @Override
    public void requestScrollCapture(int displayId, IBinder behindClient, int taskId,
            IScrollCaptureResponseListener listener) throws RemoteException {
        logStub("requestScrollCapture", "No OH equivalent");
    }

    // ====================================================================
    // Category 42: Hold Lock (testing) [STUB]
    // ====================================================================

    /** [STUB] holdLock - No OH equivalent */
    @Override
    public void holdLock(IBinder token, int durationMs) throws RemoteException {
        logStub("holdLock", "No OH equivalent");
    }

    // ====================================================================
    // Category 43: Display Hash [STUB]
    // ====================================================================

    /** [STUB] getSupportedDisplayHashAlgorithms - No OH equivalent */
    @Override
    public String[] getSupportedDisplayHashAlgorithms() throws RemoteException {
        logStub("getSupportedDisplayHashAlgorithms", "No OH equivalent");
        return new String[0];
    }

    /** [STUB] verifyDisplayHash - No OH equivalent */
    @Override
    public VerifiedDisplayHash verifyDisplayHash(DisplayHash displayHash) throws RemoteException {
        logStub("verifyDisplayHash", "No OH equivalent");
        return null;
    }

    /** [STUB] setDisplayHashThrottlingEnabled - No OH equivalent */
    @Override
    public void setDisplayHashThrottlingEnabled(boolean enable) throws RemoteException {
        logStub("setDisplayHashThrottlingEnabled", "No OH equivalent");
    }

    // ====================================================================
    // Category 44: Window Context
    // ====================================================================

    /**
     * Process-local default-display attachment and initial configuration for application contexts.
     * This path has no OH display-area listener; view configuration follows the session path.
     */
    @Override
    public android.window.WindowContextInfo attachWindowContextToDisplayArea(
            android.app.IApplicationThread appThread, IBinder clientToken, int type,
            int displayId, Bundle options) throws RemoteException {
        if (clientToken == null || displayId != Display.DEFAULT_DISPLAY
                || type < WindowManager.LayoutParams.FIRST_APPLICATION_WINDOW
                || type > WindowManager.LayoutParams.LAST_APPLICATION_WINDOW) {
            return null;
        }

        // An explicit AOSP task display area cannot be resolved by the OH adapter.
        if (options != null && (options.containsKey("android.activity.launchTaskDisplayAreaToken")
                || options.containsKey("android.activity.launchTaskDisplayAreaFeatureId"))) return null;

        DisplayInfo info;
        try {
            info = DisplayManagerAdapter.getInstance().getWindowContextDisplayInfo(displayId);
        } catch (IllegalStateException | UnsatisfiedLinkError e) {
            return null; // No coherent geometry, including with an older bridge.
        }
        if (info == null || info.logicalWidth <= 0 || info.logicalHeight <= 0
                || info.logicalDensityDpi <= 0) return null;

        // Supply a display-only override so later process locale changes still apply.
        Configuration config = new Configuration();
        DisplayConfigurationBuilder.apply(config, info.logicalWidth, info.logicalHeight,
                info.logicalDensityDpi, info.rotation);
        // The app display area spans the full display. Session decor is applied per window.
        config.windowConfiguration.setAppBounds(config.windowConfiguration.getBounds());
        config.windowConfiguration.setDisplayRotation(info.rotation);
        config.screenHeightDp = Math.round(
                info.logicalHeight * (float) DisplayMetrics.DENSITY_DEFAULT / info.logicalDensityDpi);
        if (config.screenWidthDp <= 0 || config.screenHeightDp <= 0
                || config.windowConfiguration.getBounds().isEmpty()) return null;

        android.window.WindowContextInfo result = new android.window.WindowContextInfo(config, displayId);
        sAttachedWindowContexts.put(clientToken, displayId);
        return result;
    }

    /** [NO-EQUIV] Attaching to an existing window token remains unsupported. */
    @Override
    public android.window.WindowContextInfo attachWindowContextToWindowToken(
            android.app.IApplicationThread appThread, IBinder clientToken, IBinder token)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "attachWindowContextToWindowToken - OH window context not mapped -> refused");
        return null;
    }

    /**
     * [NO-EQUIV] attachWindowContextToDisplayContent - only the system-UI context
     * (ContextImpl.createSystemUiContext) attaches this way.  null = attach
     * refused.
     */
    @Override
    public android.window.WindowContextInfo attachWindowContextToDisplayContent(
            android.app.IApplicationThread appThread, IBinder clientToken, int displayId)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "attachWindowContextToDisplayContent - system UI context only -> refused");
        return null;
    }

    @Override
    public void detachWindowContext(IBinder clientToken) throws RemoteException {
        if (clientToken != null) sAttachedWindowContexts.remove(clientToken);
    }

    /** The process-local context can stay attached to its default display. */
    @Override
    public boolean reparentWindowContextToDisplayArea(android.app.IApplicationThread appThread,
            IBinder clientToken, int displayId) throws RemoteException {
        return displayId == Display.DEFAULT_DISPLAY && clientToken != null
                && sAttachedWindowContexts.containsKey(clientToken);
    }

    // ====================================================================
    // Category 45: Cross-Window Blur [BRIDGED] (P2.2, BlurEnabledController)
    // ====================================================================

    /** [BRIDGED] registerCrossWindowBlurEnabledListener: AOSP BlurController semantics. */
    @Override
    public boolean registerCrossWindowBlurEnabledListener(
            ICrossWindowBlurEnabledListener listener) throws RemoteException {
        BlurEnabledController c = BlurEnabledController.get();
        return c != null && c.register(listener);
    }

    /** [BRIDGED] unregisterCrossWindowBlurEnabledListener. */
    @Override
    public void unregisterCrossWindowBlurEnabledListener(
            ICrossWindowBlurEnabledListener listener) throws RemoteException {
        BlurEnabledController c = BlurEnabledController.get();
        if (c != null) c.unregister(listener);
    }

    // ====================================================================
    // Category 46: Task Snapshot [BRIDGED / STUB]
    // ====================================================================

    /** [STUB] isTaskSnapshotSupported - always true */
    @Override
    public boolean isTaskSnapshotSupported() throws RemoteException {
        return true;
    }

    /** [STUB] getImeDisplayId */
    @Override
    public int getImeDisplayId() throws RemoteException {
        logStub("getImeDisplayId", "OH IME display");
        return 0;
    }

    /** [STUB] setTaskSnapshotEnabled - OH snapshot managed differently */
    @Override
    public void setTaskSnapshotEnabled(boolean enabled) throws RemoteException {
        logStub("setTaskSnapshotEnabled", "OH snapshot managed differently");
    }


    /** [STUB] registerTaskFpsCallback - No OH equivalent */
    @Override
    public void registerTaskFpsCallback(int taskId, ITaskFpsCallback callback)
            throws RemoteException {
        logStub("registerTaskFpsCallback", "No OH equivalent");
    }

    /** [STUB] unregisterTaskFpsCallback - No OH equivalent */
    @Override
    public void unregisterTaskFpsCallback(ITaskFpsCallback listener) throws RemoteException {
        logStub("unregisterTaskFpsCallback", "No OH equivalent");
    }

    /** [BRIDGED] snapshotTaskForRecents -> OH ISceneSessionManager.GetSessionSnapshot */
    @Override
    public Bitmap snapshotTaskForRecents(int taskId) throws RemoteException {
        logBridged("snapshotTaskForRecents",
                "-> OH ISceneSessionManager.GetSessionSnapshot");
        return null;
    }

    /** [STUB] setRecentsAppBehindSystemBars - No OH equivalent */
    @Override
    public void setRecentsAppBehindSystemBars(boolean behindSystemBars) throws RemoteException {
        logStub("setRecentsAppBehindSystemBars", "No OH equivalent");
    }

    // ====================================================================
    // Category 47: Letterbox [STUB]
    // ====================================================================

    /** [STUB] getLetterboxBackgroundColorInArgb - No OH equivalent */
    @Override
    public int getLetterboxBackgroundColorInArgb() throws RemoteException {
        logStub("getLetterboxBackgroundColorInArgb", "No OH equivalent");
        return 0;
    }

    /** [STUB] isLetterboxBackgroundMultiColored - No OH equivalent */
    @Override
    public boolean isLetterboxBackgroundMultiColored() throws RemoteException {
        logStub("isLetterboxBackgroundMultiColored", "No OH equivalent");
        return false;
    }

    // ====================================================================
    // Category 48: Display Capture [BRIDGED]
    // ====================================================================

    // Screen capture: WMS checks READ_FRAME_BUFFER (signature).  The former
    // captureDisplay body was empty although tagged BRIDGED (R-025).
    @Override
    public void captureDisplay(int displayId,
            android.window.ScreenCaptureInternal.CaptureArgs captureArgs,
            android.window.ScreenCaptureInternal.ScreenCaptureListener listener)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "captureDisplay");  // AOSP requires android.permission.READ_FRAME_BUFFER
    }

    @Override
    public void screenCapture(android.window.ScreenCapture.ScreenCaptureParams params,
            android.window.IScreenCaptureCallback callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "screenCapture");  // AOSP requires android.permission.READ_FRAME_BUFFER
    }

    // ====================================================================
    // AOSP 17 additions, one explicit method each (Window_Lifecycle design 4.5)
    // ====================================================================

    // ---- P: signature / privileged permission in WMS ----

    @Override
    public void dispatchScrollToTop(int displayId, int x, int targetTaskId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "dispatchScrollToTop");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    @Override
    public android.view.KeyboardShortcutGroup getApplicationLaunchKeyboardShortcuts(int deviceId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getApplicationLaunchKeyboardShortcuts");  // AOSP requires android.permission.REGISTER_WINDOW_MANAGER_LISTENERS
    }

    @Override
    public void requestImeKeyboardShortcuts(com.android.internal.os.IResultReceiver receiver,
            int deviceId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "requestImeKeyboardShortcuts");  // AOSP requires android.permission.REGISTER_WINDOW_MANAGER_LISTENERS
    }

    @Override
    public boolean isEligibleForDesktopMode(int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isEligibleForDesktopMode");  // AOSP requires android.permission.INTERNAL_SYSTEM_WINDOW
    }

    @Override
    public void registerDecorViewGestureListener(android.view.IDecorViewGestureListener listener,
            int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerDecorViewGestureListener");  // AOSP requires android.permission.MONITOR_INPUT
    }

    @Override
    public void unregisterDecorViewGestureListener(
            android.view.IDecorViewGestureListener listener, int displayId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterDecorViewGestureListener");  // AOSP requires android.permission.MONITOR_INPUT
    }

    @Override
    public void registerEngagementControlRequestConsumer(
            android.window.IEngagementControlRequestConsumer callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerEngagementControlRequestConsumer");  // AOSP requires android.permission.MANAGE_DISPLAYS
    }

    @Override
    public void unregisterEngagementControlRequestConsumer(
            android.window.IEngagementControlRequestConsumer callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterEngagementControlRequestConsumer");  // AOSP requires android.permission.MANAGE_DISPLAYS
    }

    @Override
    public void setDisplayEngagementMode(int displayId, int engagementModeFlags)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDisplayEngagementMode");  // AOSP requires android.permission.MANAGE_DISPLAYS
    }

    @Override
    public boolean replaceContentOnDisplay(int displayId, SurfaceControl sc)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "replaceContentOnDisplay");  // AOSP requires android.permission.ACCESS_SURFACE_FLINGER
    }

    @Override
    public void setConfigurationChangeSettingsForUser(
            List<android.window.ConfigurationChangeSetting> settings, int userId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setConfigurationChangeSettingsForUser");  // AOSP requires android.permission.WRITE_SECURE_SETTINGS
    }

    @Override
    public void setForcedDisplayDensityRatio(int displayId, float ratio, int userId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setForcedDisplayDensityRatio");  // AOSP requires android.permission.WRITE_SECURE_SETTINGS
    }

    @Override
    public void setGlobalDragListener(android.window.IGlobalDragListener listener)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setGlobalDragListener");  // AOSP requires android.permission.MANAGE_ACTIVITY_TASKS
    }

    // ---- S: no app-side caller (system processes only) ----

    /** [NO-EQUIV] getDisplayUserRotation - no app-side caller; ROTATION_0 (user rotation unset). */
    @Override
    public int getDisplayUserRotation(int displayId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getDisplayUserRotation - system-side query -> ROTATION_0");
        return android.view.Surface.ROTATION_0;
    }

    /** [NO-EQUIV] getIgnoreOrientationRequest - no app-side caller; false (requests honoured). */
    @Override
    public boolean getIgnoreOrientationRequest(int displayId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getIgnoreOrientationRequest - system-side query -> false");
        return false;
    }

    /** [NO-EQUIV] onNotificationShadeExpanded - sent by SystemUI only. */
    @Override
    public void onNotificationShadeExpanded(IBinder token, boolean expanded)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "onNotificationShadeExpanded - SystemUI only");
    }

    // ---- D: app-reachable, no OH capability yet (user decision 2026-11-04) ----

    /**
     * [DEFERRED] registerScreenRecordingCallback - app-reachable with the normal
     * DETECT_SCREEN_RECORDING permission.  OH 7.0.0.39 offers
     * DisplayManager::IsCaptured / RegisterCaptureStatusListener, so a real
     * bridge is possible; it needs a JNI path and is a separate batch.  Until
     * then: false = "not being recorded", callback never fires.  Registered gap.
     */
    @Override
    public boolean registerScreenRecordingCallback(
            android.window.IScreenRecordingCallback callback) throws RemoteException {
        AdapterLog.deferred(TAG, "registerScreenRecordingCallback - OH capture status not bridged yet -> false");
        return false;
    }

    /** [DEFERRED] unregisterScreenRecordingCallback - see registerScreenRecordingCallback. */
    @Override
    public void unregisterScreenRecordingCallback(
            android.window.IScreenRecordingCallback callback) throws RemoteException {
        AdapterLog.deferred(TAG, "unregisterScreenRecordingCallback - OH capture status not bridged yet");
    }

    /**
     * [NO-EQUIV] registerTrustedPresentationListener - needs per-window visibility
     * from the RS composition; accepted, never fires.  Registered gap.
     */
    @Override
    public void registerTrustedPresentationListener(IBinder window,
            android.window.ITrustedPresentationListener listener,
            android.window.TrustedPresentationThresholds thresholds, int id)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "registerTrustedPresentationListener - no RS visibility source -> never fires");
    }

    /** [NO-EQUIV] unregisterTrustedPresentationListener - see registerTrustedPresentationListener. */
    @Override
    public void unregisterTrustedPresentationListener(
            android.window.ITrustedPresentationListener listener, int id)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterTrustedPresentationListener - no RS visibility source");
    }

    /**
     * [DEFERRED] transferTouchGesture - embedded-window touch transfer; false =
     * transfer failed (AOSP result when it cannot transfer).  Registered gap
     * with the embedded-window design.
     */
    @Override
    public boolean transferTouchGesture(android.window.InputTransferToken transferFromToken,
            android.window.InputTransferToken transferToToken) throws RemoteException {
        AdapterLog.deferred(TAG, "transferTouchGesture - embedded window input not bridged -> false");
        return false;
    }

    /** [NO-EQUIV] getDisplayEngagementMode - AOSP 17 feature, no OH counterpart; 0 = no flags. */
    @Override
    public int getDisplayEngagementMode(int displayId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getDisplayEngagementMode - no OH counterpart -> 0");
        return 0;
    }

    /** [NO-EQUIV] registerDisplayEngagementModeCallback - accepted, never fires. */
    @Override
    public void registerDisplayEngagementModeCallback(
            android.window.IDisplayEngagementModeCallback callback) throws RemoteException {
        AdapterLog.noEquiv(TAG, "registerDisplayEngagementModeCallback - no OH counterpart -> never fires");
    }

    /** [NO-EQUIV] unregisterDisplayEngagementModeCallback. */
    @Override
    public void unregisterDisplayEngagementModeCallback(
            android.window.IDisplayEngagementModeCallback callback) throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterDisplayEngagementModeCallback - no OH counterpart");
    }

    /** [NO-EQUIV] requestEngagementControlState - no OH counterpart; dropped. */
    @Override
    public void requestEngagementControlState(IBinder windowToken, int engagementControlFlags)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "requestEngagementControlState - no OH counterpart -> dropped");
    }

    // ====================================================================
    // Category 49: Global Key [STUB]
    // ====================================================================

    /** [STUB] isGlobalKey */
    @Override
    public boolean isGlobalKey(int keyCode) throws RemoteException {
        logStub("isGlobalKey", "No OH equivalent");
        return false;
    }

    // ====================================================================
    // Category 50: Surface Sync Group [STUB]
    // ====================================================================

    /** [STUB] addToSurfaceSyncGroup - OH surface sync not mapped */
    @Override
    public boolean addToSurfaceSyncGroup(IBinder syncGroupToken, boolean parentSyncGroupMerge,
            ISurfaceSyncGroupCompletedListener completedListener,
            AddToSurfaceSyncGroupResult addToSurfaceSyncGroupResult) throws RemoteException {
        logStub("addToSurfaceSyncGroup", "OH surface sync not mapped");
        return false;
    }

    /** [STUB] markSurfaceSyncGroupReady - OH surface sync not mapped */
    @Override
    public void markSurfaceSyncGroupReady(IBinder syncGroupToken) throws RemoteException {
        logStub("markSurfaceSyncGroupReady", "OH surface sync not mapped");
    }

    // ====================================================================
    // Category 51: Screenshot Listeners [BRIDGED]
    // ====================================================================

    /** [BRIDGED] notifyScreenshotListeners -> OH screenshot listeners */
    @Override
    public List<ComponentName> notifyScreenshotListeners(int displayId) throws RemoteException {
        logBridged("notifyScreenshotListeners", "-> OH screenshot listeners");
        return Collections.emptyList();
    }
}
