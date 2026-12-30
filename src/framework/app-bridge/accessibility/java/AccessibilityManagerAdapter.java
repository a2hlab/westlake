/*
 * AccessibilityManagerAdapter.java
 *
 * Routes Context.ACCESSIBILITY_SERVICE ("accessibility") -> IAccessibilityManager.
 *
 * Eliminates repeated `getService("accessibility") -> null` lookups across
 * AccessibilityManager.getInstance() (ViewRootImpl, Jetpack Compose, Material 3,
 * AndroidX AccessibilityManagerCompat, YouTube, Translate, Trip.com, VLC, etc.).
 *
 * Answers AOSP 17's honest 0-installed / 0-enabled AccessibilityServices baseline
 * via AccessibilityLogic, and fails closed via AdapterLog.systemOnly on every
 * privileged / _enforcePermission system mutator.
 */
package adapter.accessibility;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.IAccessibilityServiceClient;
import android.app.RemoteAction;
import android.content.ComponentName;
import android.content.pm.ParceledListSlice;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;
import android.view.IWindow;
import android.view.InputEvent;
import android.view.SurfaceControl;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityWindowAttributes;
import android.view.accessibility.IAccessibilityInteractionConnection;
import android.view.accessibility.IAccessibilityManager;
import android.view.accessibility.IAccessibilityManagerClient;
import android.view.accessibility.IMagnificationConnection;
import android.view.accessibility.IUserInitializationCompleteCallback;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class AccessibilityManagerAdapter
        extends IAccessibilityManager.Stub
        implements IAccessibilityManager {

    private static final String TAG = "OH_Accessibility";

    private static volatile AccessibilityManagerAdapter sInstance;

    public static AccessibilityManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AccessibilityManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AccessibilityManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final AccessibilityLogic mLogic = new AccessibilityLogic(new AccessibilityLogic.Host() {
        @Override
        public int callingUserId() {
            return UserHandle.myUserId();
        }

        @Override
        public SecurityException systemOnly(String method) {
            return AdapterLog.systemOnly(TAG, method);
        }
    });

    private AccessibilityManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"accessibility\"; honest 0-service AOSP 17 baseline)");
    }

    // ------------------------------------------------------------------ Client & query surface

    @Override
    public long addClient(IAccessibilityManagerClient client, int userId) throws RemoteException {
        return mLogic.addClient(client == null ? null : client.asBinder(), userId);
    }

    @Override
    public boolean removeClient(IAccessibilityManagerClient client, int userId) throws RemoteException {
        return mLogic.removeClient(client == null ? null : client.asBinder(), userId);
    }

    @Override
    public void sendAccessibilityEvent(AccessibilityEvent uiEvent, int userId) throws RemoteException {
        mLogic.resolveUserId("sendAccessibilityEvent", userId);
        // No enabled accessibility services; event dropped as AOSP does when !mIsEnabled.
    }

    @Override
    public void interrupt(int userId) throws RemoteException {
        mLogic.resolveUserId("interrupt", userId);
    }

    @Override
    public List<AccessibilityServiceInfo> getEnabledAccessibilityServiceList(int feedbackType,
            int userId) throws RemoteException {
        mLogic.resolveUserId("getEnabledAccessibilityServiceList", userId);
        return Collections.emptyList();
    }

    @Override
    public ParceledListSlice<AccessibilityServiceInfo> getInstalledAccessibilityServiceList(
            int userId) throws RemoteException {
        mLogic.resolveUserId("getInstalledAccessibilityServiceList", userId);
        return ParceledListSlice.emptyList();
    }

    @Override
    public int addAccessibilityInteractionConnection(IWindow windowToken, IBinder leashToken,
            IAccessibilityInteractionConnection connection, String packageName, int userId)
            throws RemoteException {
        return mLogic.addAccessibilityInteractionConnection(userId);
    }

    @Override
    public void removeAccessibilityInteractionConnection(IWindow windowToken) throws RemoteException {
        // No registered interaction connections.
    }

    @Override
    public void setAccessibilityWindowAttributes(int displayId, int windowId, int userId,
            AccessibilityWindowAttributes attributes) throws RemoteException {
        mLogic.resolveUserId("setAccessibilityWindowAttributes", userId);
    }

    @Override
    public int getAccessibilityWindowId(IBinder windowToken) throws RemoteException {
        return mLogic.getAccessibilityWindowId();
    }

    @Override
    public IAccessibilityManager.WindowTransformationSpec getWindowTransformationSpec(
            int windowId) throws RemoteException {
        return null;
    }

    @Override
    public long getRecommendedTimeoutMillis() throws RemoteException {
        return mLogic.getRecommendedTimeoutMillis();
    }

    @Override
    public int getFocusColor() throws RemoteException {
        return mLogic.getFocusColor();
    }

    @Override
    public int getFocusStrokeWidth() throws RemoteException {
        return mLogic.getFocusStrokeWidth();
    }

    @Override
    public boolean isAudioDescriptionByDefaultEnabled() throws RemoteException {
        return mLogic.isAudioDescriptionByDefaultEnabled();
    }

    @Override
    public boolean isSystemAudioCaptioningUiEnabled(int userId) throws RemoteException {
        return mLogic.isSystemAudioCaptioningUiEnabled(userId);
    }

    @Override
    public void associateEmbeddedHierarchy(IBinder host, IBinder embedded) throws RemoteException {
        // No-op when accessibility is disabled.
    }

    @Override
    public void disassociateEmbeddedHierarchy(IBinder token) throws RemoteException {
        // No-op when accessibility is disabled.
    }

    @Override
    public void registerUserInitializationCompleteCallback(
            IUserInitializationCompleteCallback callback) throws RemoteException {
        // No-op.
    }

    @Override
    public void unregisterUserInitializationCompleteCallback(
            IUserInitializationCompleteCallback callback) throws RemoteException {
        // No-op.
    }

    // ------------------------------------------------------------------ Privileged / system-only (fail-closed)

    @Override
    public List<String> getAccessibilityShortcutTargets(int shortcutType, int userId)
            throws RemoteException {
        throw mLogic.systemOnly("getAccessibilityShortcutTargets");
    }

    @Override
    public Bundle getA11yFeatureToTileMap(int userId) throws RemoteException {
        throw mLogic.systemOnly("getA11yFeatureToTileMap");
    }

    @Override
    public IBinder getWindowToken(int windowId, int userId) throws RemoteException {
        throw mLogic.systemOnly("getWindowToken");
    }

    @Override
    public void attachAccessibilityOverlayToDisplay(int displayId, SurfaceControl sc)
            throws RemoteException {
        throw mLogic.systemOnly("attachAccessibilityOverlayToDisplay");
    }

    @Override
    public void enableMagnificationAndZoomIn(int displayId) throws RemoteException {
        throw mLogic.systemOnly("enableMagnificationAndZoomIn");
    }

    @Override
    public void enableShortcutsForTargets(boolean enable, int shortcutType, List<String> targets,
            int userId) throws RemoteException {
        throw mLogic.systemOnly("enableShortcutsForTargets");
    }

    @Override
    public boolean enableTrustedAccessibilityService(ComponentName service, int userId)
            throws RemoteException {
        throw mLogic.systemOnly("enableTrustedAccessibilityService");
    }

    @Override
    public void injectInputEventToInputFilter(InputEvent event) throws RemoteException {
        throw mLogic.systemOnly("injectInputEventToInputFilter");
    }

    @Override
    public boolean isAccessibilityServiceTargetAllowed(AccessibilityServiceInfo serviceInfo,
            int userId) throws RemoteException {
        throw mLogic.systemOnly("isAccessibilityServiceTargetAllowed");
    }

    @Override
    public boolean isAccessibilityServiceWarningRequired(AccessibilityServiceInfo serviceInfo)
            throws RemoteException {
        throw mLogic.systemOnly("isAccessibilityServiceWarningRequired");
    }

    @Override
    public void notifyAccessibilityButtonClicked(int displayId, String targetName)
            throws RemoteException {
        throw mLogic.systemOnly("notifyAccessibilityButtonClicked");
    }

    @Override
    public void notifyAccessibilityButtonLongClicked(int displayId) throws RemoteException {
        throw mLogic.systemOnly("notifyAccessibilityButtonLongClicked");
    }

    @Override
    public void notifyAccessibilityButtonVisibilityChanged(boolean shown) throws RemoteException {
        throw mLogic.systemOnly("notifyAccessibilityButtonVisibilityChanged");
    }

    @Override
    public void notifyQuickSettingsTilesChanged(int userId, List<ComponentName> tileComponentNames)
            throws RemoteException {
        throw mLogic.systemOnly("notifyQuickSettingsTilesChanged");
    }

    @Override
    public void performAccessibilityShortcut(int displayId, int shortcutType, String targetName)
            throws RemoteException {
        throw mLogic.systemOnly("performAccessibilityShortcut");
    }

    @Override
    public boolean registerProxyForDisplay(IAccessibilityServiceClient client, int displayId)
            throws RemoteException {
        throw mLogic.systemOnly("registerProxyForDisplay");
    }

    @Override
    public boolean unregisterProxyForDisplay(int displayId) throws RemoteException {
        throw mLogic.systemOnly("unregisterProxyForDisplay");
    }

    @Override
    public void registerSystemAction(RemoteAction action, int actionId) throws RemoteException {
        throw mLogic.systemOnly("registerSystemAction");
    }

    @Override
    public void unregisterSystemAction(int actionId) throws RemoteException {
        throw mLogic.systemOnly("unregisterSystemAction");
    }

    @Override
    public void registerUiTestAutomationService(IBinder owner,
            IAccessibilityServiceClient client, AccessibilityServiceInfo info, int userId, int flags)
            throws RemoteException {
        throw mLogic.systemOnly("registerUiTestAutomationService");
    }

    @Override
    public void unregisterUiTestAutomationService(IAccessibilityServiceClient client)
            throws RemoteException {
        throw mLogic.systemOnly("unregisterUiTestAutomationService");
    }

    @Override
    public boolean sendFingerprintGesture(int gestureKeyCode) throws RemoteException {
        throw mLogic.systemOnly("sendFingerprintGesture");
    }

    @Override
    public boolean sendRestrictedDialogIntent(AccessibilityServiceInfo serviceInfo, int userId)
            throws RemoteException {
        throw mLogic.systemOnly("sendRestrictedDialogIntent");
    }

    @Override
    public void setMagnificationConnection(IMagnificationConnection connection)
            throws RemoteException {
        throw mLogic.systemOnly("setMagnificationConnection");
    }

    @Override
    public void setPictureInPictureActionReplacingConnection(
            IAccessibilityInteractionConnection connection) throws RemoteException {
        throw mLogic.systemOnly("setPictureInPictureActionReplacingConnection");
    }

    @Override
    public void setSystemAudioCaptioningEnabled(boolean isEnabled, int userId)
            throws RemoteException {
        throw mLogic.systemOnly("setSystemAudioCaptioningEnabled");
    }

    @Override
    public void setSystemAudioCaptioningUiEnabled(boolean isEnabled, int userId)
            throws RemoteException {
        throw mLogic.systemOnly("setSystemAudioCaptioningUiEnabled");
    }

    @Override
    public void setTrustedAccessibilityServiceForTesting(ComponentName service)
            throws RemoteException {
        throw mLogic.systemOnly("setTrustedAccessibilityServiceForTesting");
    }

    @Override
    public boolean startFlashNotificationEvent(String packageName, int reason,
            String reasonPkg) throws RemoteException {
        throw mLogic.systemOnly("startFlashNotificationEvent");
    }

    @Override
    public boolean startFlashNotificationSequence(String packageName, int reason, IBinder token)
            throws RemoteException {
        throw mLogic.systemOnly("startFlashNotificationSequence");
    }

    @Override
    public boolean stopFlashNotificationSequence(String packageName) throws RemoteException {
        throw mLogic.systemOnly("stopFlashNotificationSequence");
    }
}
