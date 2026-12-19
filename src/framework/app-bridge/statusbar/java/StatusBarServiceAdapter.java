package adapter.statusbar;

import android.app.ActivityThread;
import android.app.Notification;
import android.app.StatusBarManager;
import android.app.motioncues.MotionCuesSettings;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.drawable.Icon;
import android.hardware.biometrics.IBiometricContextListener;
import android.hardware.biometrics.IBiometricSysuiReceiver;
import android.hardware.biometrics.PromptInfo;
import android.hardware.fingerprint.IUdfpsRefreshRateRequestCallback;
import android.media.INearbyMediaDevicesProvider;
import android.media.MediaRoute2Info;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;
import android.view.KeyEvent;

import com.android.internal.infra.AndroidFuture;
import com.android.internal.logging.InstanceId;
import com.android.internal.statusbar.IAddTileResultCallback;
import com.android.internal.statusbar.ISessionListener;
import com.android.internal.statusbar.IStatusBar;
import com.android.internal.statusbar.IStatusBarService;
import com.android.internal.statusbar.IUndoMediaTransferCallback;
import com.android.internal.statusbar.NotificationVisibility;
import com.android.internal.statusbar.RegisterStatusBarResult;

import adapter.core.AdapterLog;

import java.util.Map;

/**
 * RC-60: AOSP-conformant IStatusBarService adapter for Context.STATUS_BAR_SERVICE ("statusbar").
 *
 * StatusBarManager.requestTileServiceListeningState() (called by TileService.requestListeningState()
 * in VPN / utility apps such as com.expressvpn.vpn) calls getService() and dereferences
 * IStatusBarService without a null check, throwing NPE whenever "statusbar" is unrouted.
 *
 * Answers strictly per AOSP StatusBarManagerService for an ordinary app on a platform without
 * Android SystemUI / Quick Settings host:
 *  - requestTileServiceListeningState(): enforces caller-package ownership (same as AOSP),
 *    then returns cleanly (tile not pinned to QS).
 *  - requestAddTile(): validates component/package and invokes callback with
 *    TILE_ADD_REQUEST_ERROR_NO_STATUS_BAR_SERVICE.
 *  - expandNotificationsPanel / expandSettingsPanel / collapsePanels: enforces EXPAND_STATUS_BAR.
 *  - Privileged SystemUI/power APIs (registerStatusBar, disable*, setIcon*, reboot, shutdown,
 *    biometric/notification sysui hooks): enforce STATUS_BAR_SERVICE (SecurityException).
 */
public final class StatusBarServiceAdapter extends IStatusBarService.Stub implements IStatusBarService {
    private static final String TAG = "OH_StatusBarAdapter";
    private static final String PERM_STATUS_BAR_SERVICE = "android.permission.STATUS_BAR_SERVICE";
    private static final String PERM_STATUS_BAR = "android.permission.STATUS_BAR";
    private static final String PERM_EXPAND_STATUS_BAR = "android.permission.EXPAND_STATUS_BAR";

    private static final class Instance {
        static final StatusBarServiceAdapter SERVICE = new StatusBarServiceAdapter();
    }

    public static StatusBarServiceAdapter getInstance() {
        return Instance.SERVICE;
    }

    private StatusBarServiceAdapter() {
        AdapterLog.partial(TAG, "created (route \"statusbar\"; no Android SystemUI QS tile host)");
    }

    private static String callingPackageName() {
        String pkg = ActivityThread.currentPackageName();
        if (pkg != null && !pkg.isEmpty()) return pkg;
        Context app = ActivityThread.currentApplication();
        return app != null ? app.getPackageName() : null;
    }

    private static void enforcePermission(String perm, String op) {
        Context ctx = ActivityThread.currentApplication();
        if (ctx != null && ctx.checkCallingOrSelfPermission(perm) == PackageManager.PERMISSION_GRANTED) {
            return;
        }
        throw new SecurityException("Caller lacks " + perm + " for " + op);
    }

    private static void enforceStatusBarService(String op) {
        enforcePermission(PERM_STATUS_BAR_SERVICE, op);
    }

    private static void enforceStatusBar(String op) {
        enforcePermission(PERM_STATUS_BAR, op);
    }

    // ---- Ordinary-app Quick Settings & StatusBarManager APIs ----

    @Override
    public void requestTileServiceListeningState(ComponentName componentName, int userId)
            throws RemoteException {
        if (componentName == null) {
            throw new IllegalArgumentException("componentName must not be null");
        }
        String callerPkg = callingPackageName();
        if (callerPkg != null && !callerPkg.equals(componentName.getPackageName())) {
            throw new SecurityException("Package " + callerPkg
                    + " cannot request listening state for " + componentName);
        }
        // Honest boundary: OH has no Android Quick Settings tile host, so the tile is not pinned.
    }

    @Override
    public void requestAddTile(ComponentName componentName, CharSequence label, Icon icon,
            int userId, IAddTileResultCallback callback) throws RemoteException {
        if (callback == null) return;
        if (componentName == null) {
            callback.onTileRequest(StatusBarManager.TILE_ADD_REQUEST_ERROR_BAD_COMPONENT);
            return;
        }
        String callerPkg = callingPackageName();
        if (callerPkg != null && !callerPkg.equals(componentName.getPackageName())) {
            callback.onTileRequest(StatusBarManager.TILE_ADD_REQUEST_ERROR_MISMATCHED_PACKAGE);
            return;
        }
        callback.onTileRequest(StatusBarManager.TILE_ADD_REQUEST_ERROR_NO_STATUS_BAR_SERVICE);
    }

    @Override
    public void cancelRequestAddTile(String packageName) throws RemoteException {
        // No pending QS tile add requests on this platform.
    }

    @Override
    public void expandNotificationsPanel() throws RemoteException {
        enforcePermission(PERM_EXPAND_STATUS_BAR, "expandNotificationsPanel");
    }

    @Override
    public void expandSettingsPanel(String subPanel) throws RemoteException {
        enforcePermission(PERM_EXPAND_STATUS_BAR, "expandSettingsPanel");
    }

    @Override
    public void collapsePanels() throws RemoteException {
        enforcePermission(PERM_EXPAND_STATUS_BAR, "collapsePanels");
    }

    @Override
    public void togglePanel() throws RemoteException {
        enforcePermission(PERM_EXPAND_STATUS_BAR, "togglePanel");
    }

    @Override
    public int getNavBarMode() throws RemoteException {
        return StatusBarManager.NAV_BAR_MODE_DEFAULT;
    }

    @Override
    public int[] getDisableFlags(IBinder token, int userId) throws RemoteException {
        return new int[]{StatusBarManager.DISABLE_NONE, StatusBarManager.DISABLE2_NONE};
    }

    @Override
    public int getIcon(String slot) throws RemoteException {
        return 0;
    }

    @Override
    public int getLastSystemKey() throws RemoteException {
        return 0;
    }

    @Override
    public boolean isTracing() throws RemoteException {
        return false;
    }

    @Override
    public void showGlobalActionsFromApp(AndroidFuture result) throws RemoteException {
        if (result != null) {
            result.complete(StatusBarManager.SHOW_POWER_MENU_RESULT_DISABLED);
        }
    }

    // ---- Privileged SystemUI / system-only APIs ----

    @Override
    public void disable(int what, IBinder token, String pkg) throws RemoteException {
        enforceStatusBar("disable");
    }

    @Override
    public void disableForUser(int what, IBinder token, String pkg, int userId) throws RemoteException {
        enforceStatusBar("disableForUser");
    }

    @Override
    public void disable2(int what, IBinder token, String pkg) throws RemoteException {
        enforceStatusBar("disable2");
    }

    @Override
    public void disable2ForUser(int what, IBinder token, String pkg, int userId) throws RemoteException {
        enforceStatusBar("disable2ForUser");
    }

    @Override
    public void setIcon(String slot, String iconPackage, int iconId, int iconLevel,
            String contentDescription) throws RemoteException {
        enforceStatusBar("setIcon");
    }

    @Override
    public void setIconVisibility(String slot, boolean visible) throws RemoteException {
        enforceStatusBar("setIconVisibility");
    }

    @Override
    public void removeIcon(String slot) throws RemoteException {
        enforceStatusBar("removeIcon");
    }

    @Override
    public RegisterStatusBarResult registerStatusBar(IStatusBar callbacks) throws RemoteException {
        enforceStatusBarService("registerStatusBar");
        return null;
    }

    @Override
    public Map<String, RegisterStatusBarResult> registerStatusBarForAllDisplays(IStatusBar callbacks)
            throws RemoteException {
        enforceStatusBarService("registerStatusBarForAllDisplays");
        return null;
    }

    @Override
    public void addTile(ComponentName tile) throws RemoteException {
        enforceStatusBarService("addTile");
    }

    @Override
    public void remTile(ComponentName tile) throws RemoteException {
        enforceStatusBarService("remTile");
    }

    @Override
    public void clickTile(ComponentName tile) throws RemoteException {
        enforceStatusBarService("clickTile");
    }

    @Override
    public void handleSystemKey(KeyEvent key) throws RemoteException {
        enforceStatusBar("handleSystemKey");
    }

    @Override
    public void setImeWindowStatus(int displayId, int vis, int backDisposition,
            boolean showImeSwitcher) throws RemoteException {
        enforceStatusBarService("setImeWindowStatus");
    }

    @Override
    public void setNavBarMode(int navBarMode) throws RemoteException {
        enforceStatusBarService("setNavBarMode");
    }

    @Override
    public void onPanelRevealed(boolean clearNotificationEffects, int numItems) throws RemoteException {
        enforceStatusBarService("onPanelRevealed");
    }

    @Override
    public void onPanelHidden() throws RemoteException {
        enforceStatusBarService("onPanelHidden");
    }

    @Override
    public void clearNotificationEffects() throws RemoteException {
        enforceStatusBarService("clearNotificationEffects");
    }

    @Override
    public void onNotificationClick(String key, NotificationVisibility nv) throws RemoteException {
        enforceStatusBarService("onNotificationClick");
    }

    @Override
    public void onNotificationActionClick(String key, int actionIndex, Notification.Action action,
            NotificationVisibility nv, boolean generatedByAssistant) throws RemoteException {
        enforceStatusBarService("onNotificationActionClick");
    }

    @Override
    public void onNotificationError(String pkg, String tag, int id, int uid, int initialPid,
            String message, int userId) throws RemoteException {
        enforceStatusBarService("onNotificationError");
    }

    @Override
    public void onClearAllNotifications(int userId) throws RemoteException {
        enforceStatusBarService("onClearAllNotifications");
    }

    @Override
    public void onNotificationClear(String pkg, int userId, String key, int dismissalSurface,
            int dismissalSentiment, NotificationVisibility nv, boolean isGroupSummary)
            throws RemoteException {
        enforceStatusBarService("onNotificationClear");
    }

    @Override
    public void onNotificationVisibilityChanged(NotificationVisibility[] newlyVisibleKeys,
            NotificationVisibility[] noLongerVisibleKeys) throws RemoteException {
        enforceStatusBarService("onNotificationVisibilityChanged");
    }

    @Override
    public void onNotificationExpansionChanged(String key, boolean userAction, boolean expanded,
            int notificationLocation) throws RemoteException {
        enforceStatusBarService("onNotificationExpansionChanged");
    }

    @Override
    public void onNotificationDirectReplied(String key) throws RemoteException {
        enforceStatusBarService("onNotificationDirectReplied");
    }

    @Override
    public void onNotificationSmartSuggestionsAdded(String key, int smartReplyCount,
            int smartActionCount, boolean generatedByAssistant, boolean editBeforeSending)
            throws RemoteException {
        enforceStatusBarService("onNotificationSmartSuggestionsAdded");
    }

    @Override
    public void onNotificationSmartReplySent(String key, int replyIndex, CharSequence reply,
            int notificationLocation, boolean modifiedBeforeSending) throws RemoteException {
        enforceStatusBarService("onNotificationSmartReplySent");
    }

    @Override
    public void onNotificationSettingsViewed(String key) throws RemoteException {
        enforceStatusBarService("onNotificationSettingsViewed");
    }

    @Override
    public void onNotificationBubbleChanged(String key, boolean isBubble, int flags)
            throws RemoteException {
        enforceStatusBarService("onNotificationBubbleChanged");
    }

    @Override
    public void onBubbleMetadataFlagChanged(String key, int flags) throws RemoteException {
        enforceStatusBarService("onBubbleMetadataFlagChanged");
    }

    @Override
    public void hideCurrentInputMethodForBubbles(int displayId) throws RemoteException {
        enforceStatusBarService("hideCurrentInputMethodForBubbles");
    }

    @Override
    public void grantInlineReplyUriPermission(String key, Uri uri, UserHandle user,
            String packageName) throws RemoteException {
        enforceStatusBarService("grantInlineReplyUriPermission");
    }

    @Override
    public void clearInlineReplyUriPermissions(String key) throws RemoteException {
        enforceStatusBarService("clearInlineReplyUriPermissions");
    }

    @Override
    public void onNotificationFeedbackReceived(String key, Bundle feedback) throws RemoteException {
        enforceStatusBarService("onNotificationFeedbackReceived");
    }

    @Override
    public void onGlobalActionsShown() throws RemoteException {
        enforceStatusBarService("onGlobalActionsShown");
    }

    @Override
    public void onGlobalActionsHidden() throws RemoteException {
        enforceStatusBarService("onGlobalActionsHidden");
    }

    @Override
    public void shutdown() throws RemoteException {
        enforceStatusBarService("shutdown");
    }

    @Override
    public void reboot(boolean safeMode) throws RemoteException {
        enforceStatusBarService("reboot");
    }

    @Override
    public void restart() throws RemoteException {
        enforceStatusBarService("restart");
    }

    @Override
    public void showPinningEnterExitToast(boolean entering) throws RemoteException {
        enforceStatusBarService("showPinningEnterExitToast");
    }

    @Override
    public void showPinningEscapeToast() throws RemoteException {
        enforceStatusBarService("showPinningEscapeToast");
    }

    @Override
    public void showAuthenticationDialog(PromptInfo promptInfo, IBiometricSysuiReceiver sysuiReceiver,
            int[] sensorIds, boolean credentialAllowed, boolean requireConfirmation, int userId,
            long operationId, String opPackageName, long requestId) throws RemoteException {
        enforceStatusBarService("showAuthenticationDialog");
    }

    @Override
    public void onBiometricAuthenticated(int modality) throws RemoteException {
        enforceStatusBarService("onBiometricAuthenticated");
    }

    @Override
    public void onBiometricHelp(int modality, String message) throws RemoteException {
        enforceStatusBarService("onBiometricHelp");
    }

    @Override
    public void onBiometricError(int modality, int error, int vendorCode) throws RemoteException {
        enforceStatusBarService("onBiometricError");
    }

    @Override
    public void hideAuthenticationDialog(long requestId) throws RemoteException {
        enforceStatusBarService("hideAuthenticationDialog");
    }

    @Override
    public void setBiometicContextListener(IBiometricContextListener listener) throws RemoteException {
        enforceStatusBarService("setBiometicContextListener");
    }

    @Override
    public void setUdfpsRefreshRateCallback(IUdfpsRefreshRateRequestCallback callback)
            throws RemoteException {
        enforceStatusBarService("setUdfpsRefreshRateCallback");
    }

    @Override
    public void startTracing() throws RemoteException {
        enforceStatusBarService("startTracing");
    }

    @Override
    public void stopTracing() throws RemoteException {
        enforceStatusBarService("stopTracing");
    }

    @Override
    public void showInattentiveSleepWarning() throws RemoteException {
        enforceStatusBarService("showInattentiveSleepWarning");
    }

    @Override
    public void dismissInattentiveSleepWarning(boolean animated) throws RemoteException {
        enforceStatusBarService("dismissInattentiveSleepWarning");
    }

    @Override
    public void suppressAmbientDisplay(boolean suppress) throws RemoteException {
        enforceStatusBarService("suppressAmbientDisplay");
    }

    @Override
    public void updateMediaTapToTransferSenderDisplay(int displayState, MediaRoute2Info routeInfo,
            IUndoMediaTransferCallback undoCallback) throws RemoteException {
        enforceStatusBarService("updateMediaTapToTransferSenderDisplay");
    }

    @Override
    public void updateMediaTapToTransferReceiverDisplay(int displayState, MediaRoute2Info routeInfo,
            Icon appIcon, CharSequence appName) throws RemoteException {
        enforceStatusBarService("updateMediaTapToTransferReceiverDisplay");
    }

    @Override
    public void registerNearbyMediaDevicesProvider(INearbyMediaDevicesProvider provider)
            throws RemoteException {
        enforceStatusBarService("registerNearbyMediaDevicesProvider");
    }

    @Override
    public void unregisterNearbyMediaDevicesProvider(INearbyMediaDevicesProvider provider)
            throws RemoteException {
        enforceStatusBarService("unregisterNearbyMediaDevicesProvider");
    }

    @Override
    public void onSessionStarted(int sessionType, InstanceId instance) throws RemoteException {
        enforceStatusBarService("onSessionStarted");
    }

    @Override
    public void onSessionEnded(int sessionType, InstanceId instance) throws RemoteException {
        enforceStatusBarService("onSessionEnded");
    }

    @Override
    public void registerSessionListener(int sessionFlags, ISessionListener listener)
            throws RemoteException {
        enforceStatusBarService("registerSessionListener");
    }

    @Override
    public void unregisterSessionListener(int sessionFlags, ISessionListener listener)
            throws RemoteException {
        enforceStatusBarService("unregisterSessionListener");
    }

    @Override
    public void showRearDisplayDialog(int currentBaseState) throws RemoteException {
        enforceStatusBarService("showRearDisplayDialog");
    }

    @Override
    public void startMotionCuesSession(ComponentName component, MotionCuesSettings settings)
            throws RemoteException {
        enforceStatusBarService("startMotionCuesSession");
    }

    @Override
    public void endMotionCuesSession() throws RemoteException {
        enforceStatusBarService("endMotionCuesSession");
    }
}
