/*
 * NotificationManagerAdapter.java
 *
 * In-process adapter for the Android "notification" system service
 * (android.app.INotificationManager), routed by OHServiceManager.
 * Design: doc/design/sub-service/NotificationManager_Adapter_design_v2.html.
 *
 * Driving defect: Toast.getService() / NotificationManager.getService() have no
 * null check; with no "notification" route every Toast.show and every public
 * NotificationManager call NPE'd (org.fossify.gallery crashed in
 * Toast.show -> enqueueTextToast, 2026-09-23).
 *
 * Phase T (this class today):
 *   - Toast surface: real (ToastQueue ports NotificationManagerService's queue;
 *     text toasts rendered by ToastUi with the framework ToastPresenter into an
 *     OH WINDOW_TYPE_TOAST window -- OH has no system toast service, its own
 *     model is per-process rendering too; custom toasts via the app's TN).
 *   - Notifications (decision D-1a): the consistent state "the user turned this
 *     app's notifications off" until ANS lands in phase N -- what an Android
 *     device reports for such an app, not a fabricated success:
 *       areNotificationsEnabled false, importance NONE, notify dropped silently
 *       (as NMS drops a blocked package's notification, with a WARN log),
 *       nothing active, channels/groups real in-process (ChannelStore).
 *     Do-not-disturb reads answer "off" (ZEN_MODE_OFF, default policy): OH's
 *     real DND state is not read in phase T -- an "unknown" presented as the
 *     default, accepted by the user and marked in the design (5.8).
 *   - Everything NotificationManagerService restricts to system / SystemUI /
 *     shell / notification listeners / policy-access holders throws the
 *     SecurityException an unprivileged app gets on Android.
 *
 * Class shape: extends Binder + implements INotificationManager (not
 * "extends Stub"): setToastRateLimitingEnabled carries @EnforcePermission, so
 * the generated Stub constructor needs a PermissionEnforcer the app process
 * does not have (same trap as PermissionManagerAdapter).  attachInterface lets
 * Stub.asInterface resolve us locally; onTransact is never exercised.
 */
package adapter.notification;

import android.Manifest;
import android.app.ActivityThread;
import android.app.AutomaticZenRule;
import android.app.INotificationManager;
import android.app.ITransientNotification;
import android.app.ITransientNotificationCallback;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationChannelGroup;
import android.app.NotificationHistory;
import android.app.NotificationManager;
import android.content.AttributionSource;
import android.content.ComponentName;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.net.Uri;
import android.os.Binder;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.UserHandle;
import android.service.notification.Adjustment;
import android.service.notification.Condition;
import android.service.notification.IConditionProvider;
import android.service.notification.INotificationListener;
import android.service.notification.NotificationListenerFilter;
import android.service.notification.StatusBarNotification;
import android.service.notification.ZenModeConfig;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public final class NotificationManagerAdapter extends Binder implements INotificationManager {

    private static final String TAG = "OH_NotifAdapter";
    private static final String PHASE_N = "OH ANS bridge not landed (NotificationManager design phase N)";

    private static volatile NotificationManagerAdapter sInstance;

    private final ToastQueue mToasts = new ToastQueue();
    private final ChannelStore mChannels = new ChannelStore();
    private final Set<String> mLoggedDeferred = ConcurrentHashMap.newKeySet();
    private volatile String mDelegate;

    public static NotificationManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (NotificationManagerAdapter.class) {
                if (sInstance == null) sInstance = new NotificationManagerAdapter();
            }
        }
        return sInstance;
    }

    private NotificationManagerAdapter() {
        attachInterface(this, INotificationManager.Stub.DESCRIPTOR);
        AdapterLog.i(TAG, "NotificationManagerAdapter created (route \"notification\", phase T)");
    }

    @Override
    public IBinder asBinder() {
        return this;
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    private static String selfPackage() {
        String p = ActivityThread.currentPackageName();
        return p != null ? p : ActivityThread.currentOpPackageName();
    }

    /** NotificationManagerService.checkCallerIsSameApp / checkCallerIsSystemOrSameApp. */
    static void checkCallerIsSameApp(String pkg) {
        String self = selfPackage();
        if (pkg == null || self == null || !pkg.equals(self)) {
            throw new SecurityException("Calling uid " + Binder.getCallingUid()
                    + " gave package " + pkg + " which is owned by uid "
                    + (self == null ? "?" : "of " + self));
        }
    }

    /** Phase T answer for this package's notification enable state (D-1a). */
    static boolean notificationsEnabledForSelf() {
        return false;
    }

    private SecurityException system(String method) {
        return AdapterLog.systemOnly(TAG, "INotificationManager." + method);
    }

    private void deferred(String method, String what) {
        if (mLoggedDeferred.add(method)) {
            AdapterLog.deferred(TAG, method + ": " + what + " -- " + PHASE_N);
        }
    }

    private static <T extends android.os.Parcelable> ParceledListSlice<T> slice(List<T> list) {
        return new ParceledListSlice<>(list);
    }

    // ------------------------------------------------------------------
    // Toast (real)
    // ------------------------------------------------------------------

    // AOSP 17: both return whether the toast was enqueued (Toast.show reads it);
    // ToastQueue answers false on the same rejections NMS.enqueueToast makes.
    @Override
    public boolean enqueueTextToast(String pkg, IBinder token, CharSequence text, int duration,
            boolean isUiContext, int displayId, ITransientNotificationCallback callback) {
        return mToasts.enqueueText(pkg, token, text, duration, displayId, callback);
    }

    @Override
    public boolean enqueueToast(String pkg, IBinder token, ITransientNotification callback,
            int duration, boolean isUiContext, int displayId) {
        return mToasts.enqueueCustom(pkg, token, callback, duration, displayId);
    }

    @Override
    public void cancelToast(String pkg, IBinder token) {
        mToasts.cancel(pkg, token);
    }

    @Override
    public void finishToken(String pkg, IBinder token) {
        mToasts.finishToken(pkg, token);
    }

    @Override
    public void setToastRateLimitingEnabled(boolean enable) {
        // @EnforcePermission("MANAGE_TOAST_RATE_LIMITING"), checked by hand (no Stub).
        android.app.Application app = ActivityThread.currentApplication();
        if (app == null || app.checkCallingOrSelfPermission(
                "android.permission.MANAGE_TOAST_RATE_LIMITING")
                != PackageManager.PERMISSION_GRANTED) {
            throw new SecurityException(
                    "Requires permission android.permission.MANAGE_TOAST_RATE_LIMITING");
        }
        mToasts.setRateLimitingEnabled(enable);
    }

    // ------------------------------------------------------------------
    // Posting / cancelling (D-1a: this app's notifications are off)
    // ------------------------------------------------------------------

    @Override
    public void cancelAllNotifications(String pkg, int userId) {
        checkCallerIsSameApp(pkg);
        deferred("cancelAllNotifications", "nothing posted");
    }

    @Override
    public void enqueueNotificationWithTag(String pkg, String opPkg, String tag, int id,
            Notification notification, int userId) {
        checkCallerIsSameApp(pkg);
        AdapterLog.w(TAG, "notification dropped pkg=" + pkg + " tag=" + tag + " id=" + id
                + ": app notifications are off (D-1a) -- " + PHASE_N);
    }

    @Override
    public void cancelNotificationWithTag(String pkg, String opPkg, String tag, int id,
            int userId) {
        checkCallerIsSameApp(pkg);
        deferred("cancelNotificationWithTag", "nothing posted");
    }

    @Override
    public ParceledListSlice getAppActiveNotifications(String callingPkg, int userId) {
        checkCallerIsSameApp(callingPkg);
        return slice(new ArrayList<StatusBarNotification>());
    }

    // ------------------------------------------------------------------
    // Enable state / importance
    // ------------------------------------------------------------------

    // areNotificationsEnabled was removed in AOSP 17 (NotificationManager
    // .areNotificationsEnabled uses areNotificationsEnabledForPackage).

    @Override
    public boolean areNotificationsEnabledForPackage(String pkg, int uid) {
        checkCallerIsSameApp(pkg);
        return notificationsEnabledForSelf();
    }

    @Override
    public int getPackageImportance(String pkg) {
        checkCallerIsSameApp(pkg);
        // NMS: IMPORTANCE_DEFAULT with the POST_NOTIFICATIONS grant, else NONE.
        return notificationsEnabledForSelf() ? NotificationManager.IMPORTANCE_DEFAULT
                : NotificationManager.IMPORTANCE_NONE;
    }

    @Override
    public boolean isPackagePaused(String pkg) {
        checkCallerIsSameApp(pkg);
        return false;  // no package suspension on this device
    }

    // Bubbles: OH has no bubbles; the app preference default is NONE.
    @Override
    public boolean areBubblesAllowed(String pkg) {
        checkCallerIsSameApp(pkg);
        return false;
    }

    @Override
    public boolean areBubblesEnabled(UserHandle user) {
        return false;
    }

    @Override
    public int getBubblePreferenceForPackage(String pkg, int uid) {
        checkCallerIsSameApp(pkg);
        return NotificationManager.BUBBLE_PREFERENCE_NONE;
    }

    @Override
    public boolean shouldHideSilentStatusIcons(String callingPkg) {
        checkCallerIsSameApp(callingPkg);
        throw new SecurityException("Only available for notification listeners");
    }

    // ------------------------------------------------------------------
    // Channels and groups (in-process ChannelStore)
    // ------------------------------------------------------------------

    @Override
    @SuppressWarnings("unchecked")
    public void createNotificationChannelGroups(String pkg, ParceledListSlice channelGroupList) {
        checkCallerIsSameApp(pkg);
        mChannels.createGroups(channelGroupList == null ? null
                : (List<NotificationChannelGroup>) channelGroupList.getList());
    }

    @Override
    @SuppressWarnings("unchecked")
    public void createNotificationChannels(String pkg, ParceledListSlice channelsList) {
        checkCallerIsSameApp(pkg);
        mChannels.createChannels(channelsList == null ? null
                : (List<NotificationChannel>) channelsList.getList());
    }

    @Override
    public NotificationChannel getNotificationChannel(String callingPkg, int userId,
            String pkg, String channelId) {
        return getConversationNotificationChannel(callingPkg, userId, pkg, channelId, true, null);
    }

    @Override
    public NotificationChannel getConversationNotificationChannel(String callingPkg, int userId,
            String pkg, String channelId, boolean returnParentIfNoConversationChannel,
            String conversationId) {
        if (!canNotifyAsPackage(callingPkg, pkg, userId)) {
            throw new SecurityException("Pkg " + callingPkg
                    + " cannot read channels for " + pkg + " in " + userId);
        }
        // Conversation channels are only created by SystemUI
        // (createConversationNotificationChannelForPackage), so there is none:
        // return the parent when asked to, as PreferencesHelper does.
        if (conversationId != null && !returnParentIfNoConversationChannel) return null;
        return mChannels.getChannel(channelId);
    }

    @Override
    public void deleteNotificationChannel(String pkg, String channelId) {
        checkCallerIsSameApp(pkg);
        mChannels.deleteChannel(channelId);
    }

    @Override
    public ParceledListSlice getNotificationChannels(String callingPkg, String targetPkg,
            int userId) {
        if (!canNotifyAsPackage(callingPkg, targetPkg, userId)) {
            throw new SecurityException("Pkg " + callingPkg
                    + " cannot read channels for " + targetPkg + " in " + userId);
        }
        return slice(mChannels.getChannels());
    }

    @Override
    public void deleteNotificationChannelGroup(String pkg, String channelGroupId) {
        checkCallerIsSameApp(pkg);
        mChannels.deleteGroup(channelGroupId);
    }

    @Override
    public NotificationChannelGroup getNotificationChannelGroup(String pkg, String channelGroupId) {
        checkCallerIsSameApp(pkg);
        return mChannels.getGroup(channelGroupId);
    }

    @Override
    public ParceledListSlice getNotificationChannelGroups(String pkg) {
        checkCallerIsSameApp(pkg);
        return slice(mChannels.getGroups());
    }

    // ------------------------------------------------------------------
    // Delegation
    // ------------------------------------------------------------------

    @Override
    public void setNotificationDelegate(String callingPkg, String delegate) {
        checkCallerIsSameApp(callingPkg);
        mDelegate = delegate;
    }

    @Override
    public String getNotificationDelegate(String callingPkg) {
        checkCallerIsSameApp(callingPkg);
        return mDelegate;
    }

    @Override
    public boolean canNotifyAsPackage(String callingPkg, String targetPkg, int userId) {
        checkCallerIsSameApp(callingPkg);
        if (UserHandle.getCallingUserId() != userId) {
            throw new SecurityException("canNotifyAsPackage for user " + userId
                    + " requires INTERACT_ACROSS_USERS");
        }
        // Another package's delegate list lives in that package's process here;
        // only the self case is answerable in-process.
        return callingPkg.equals(targetPkg);
    }

    @Override
    public boolean canUseFullScreenIntent(AttributionSource attributionSource) {
        String pkg = attributionSource == null ? null : attributionSource.getPackageName();
        checkCallerIsSameApp(pkg);
        android.app.Application app = ActivityThread.currentApplication();
        if (app == null) return false;
        // NMS.checkUseFullScreenIntentPermission: the permission is required;
        // from U it is a runtime-controllable grant.
        return app.checkSelfPermission(Manifest.permission.USE_FULL_SCREEN_INTENT)
                == PackageManager.PERMISSION_GRANTED;
    }

    // ------------------------------------------------------------------
    // Do not disturb (reads: "off" in phase T; writes need policy access)
    // ------------------------------------------------------------------

    @Override
    public int getZenMode() {
        deferred("getZenMode", "answering ZEN_MODE_OFF (OH DND not read in phase T)");
        return android.provider.Settings.Global.ZEN_MODE_OFF;
    }

    @Override
    public NotificationManager.Policy getNotificationPolicy(String pkg) {
        deferred("getNotificationPolicy", "answering the default policy");
        return new ZenModeConfig().toNotificationPolicy();
    }

    @Override
    public NotificationManager.Policy getConsolidatedNotificationPolicy() {
        deferred("getConsolidatedNotificationPolicy", "answering the default policy");
        return new ZenModeConfig().toNotificationPolicy();
    }

    @Override
    public ComponentName getEffectsSuppressor() {
        return null;  // DND off -> no effects suppressor
    }

    @Override
    public boolean isNotificationPolicyAccessGranted(String pkg) {
        checkCallerIsSameApp(pkg);
        return false;  // OH has no DND-access grant for apps
    }

    @Override
    public boolean isNotificationPolicyAccessGrantedForPackage(String pkg) {
        throw system("isNotificationPolicyAccessGrantedForPackage");
    }

    private static SecurityException policyAccessDenied(String method) {
        return new SecurityException("Notification policy access denied calling " + method);
    }

    // AOSP 17 adds fromUser to the zen setters; behaviour unchanged.
    @Override
    public void setInterruptionFilter(String pkg, int interruptionFilter, boolean fromUser) {
        throw policyAccessDenied("setInterruptionFilter");
    }

    @Override
    public void setNotificationPolicy(String pkg, NotificationManager.Policy policy,
            boolean fromUser) {
        throw policyAccessDenied("setNotificationPolicy");
    }

    @Override
    public AutomaticZenRule getAutomaticZenRule(String id) {
        throw policyAccessDenied("getAutomaticZenRule");
    }

    // getZenRules was replaced in AOSP 17 by getAutomaticZenRules (below).

    @Override
    public String addAutomaticZenRule(AutomaticZenRule automaticZenRule, String pkg,
            boolean fromUser) {
        checkCallerIsSameApp(pkg);
        throw policyAccessDenied("addAutomaticZenRule");
    }

    @Override
    public boolean updateAutomaticZenRule(String id, AutomaticZenRule automaticZenRule,
            boolean fromUser) {
        throw policyAccessDenied("updateAutomaticZenRule");
    }

    @Override
    public boolean removeAutomaticZenRule(String id, boolean fromUser) {
        throw policyAccessDenied("removeAutomaticZenRule");
    }

    /** getAutomaticZenRules (public, AOSP 17) - same policy-access gate as
     *  getAutomaticZenRule; no app holds notification policy access here. */
    @Override
    public ParceledListSlice getAutomaticZenRules() {
        throw policyAccessDenied("getAutomaticZenRules");
    }

    /** getAutomaticZenRuleState (public, AOSP 17) - same gate. */
    @Override
    public int getAutomaticZenRuleState(String id) {
        throw policyAccessDenied("getAutomaticZenRuleState");
    }

    @Override
    public void setAutomaticZenRuleState(String id, Condition condition) {
        throw policyAccessDenied("setAutomaticZenRuleState");
    }

    @Override
    public boolean matchesCallFilter(Bundle extras) {
        android.app.Application app = ActivityThread.currentApplication();
        if (app == null || app.checkCallingOrSelfPermission(Manifest.permission.READ_CONTACTS)
                != PackageManager.PERMISSION_GRANTED) {
            throw new SecurityException("matchesCallFilter requires READ_CONTACTS");
        }
        return true;  // DND off: every call passes
    }

    // ------------------------------------------------------------------
    // Listener / assistant / condition provider (none can be bound here)
    // ------------------------------------------------------------------

    private static SecurityException unknownListener() {
        return new SecurityException("Disallowed call from unknown notification listener");
    }

    @Override
    public boolean isNotificationListenerAccessGranted(ComponentName listener) {
        checkCallerIsSameApp(listener == null ? null : listener.getPackageName());
        return false;  // no listener access can be granted on this device
    }

    @Override
    public boolean isNotificationAssistantAccessGranted(ComponentName assistant) {
        checkCallerIsSameApp(assistant == null ? null : assistant.getPackageName());
        return false;
    }

    @Override
    public void requestBindListener(ComponentName component) {
        checkCallerIsSameApp(component == null ? null : component.getPackageName());
        // NMS: a component without listener access is not bound (logged only).
        AdapterLog.w(TAG, "Notification listener component " + component
                + " not allowed to be bound");
    }

    @Override
    public void requestUnbindListener(INotificationListener token) {
        throw unknownListener();
    }

    @Override
    public void requestUnbindListenerComponent(ComponentName component) {
        checkCallerIsSameApp(component == null ? null : component.getPackageName());
        // not bound -> nothing to unbind
    }

    @Override
    public void requestBindProvider(ComponentName component) {
        checkCallerIsSameApp(component == null ? null : component.getPackageName());
        AdapterLog.w(TAG, "Condition provider " + component + " not allowed to be bound");
    }

    @Override
    public void requestUnbindProvider(IConditionProvider token) {
        throw new SecurityException("Disallowed call from unknown condition provider");
    }

    @Override
    public void notifyConditions(String pkg, IConditionProvider provider,
            Condition[] conditions) {
        throw new SecurityException("Disallowed call from unknown condition provider");
    }

    @Override public void registerListener(INotificationListener listener,
            ComponentName component, int userid) { throw system("registerListener"); }
    @Override public void unregisterListener(INotificationListener listener, int userid) {
        throw unknownListener(); }
    @Override public void cancelNotificationFromListener(INotificationListener token,
            String pkg, String tag, int id) { throw unknownListener(); }
    @Override public void cancelNotificationsFromListener(INotificationListener token,
            String[] keys) { throw unknownListener(); }
    @Override public void snoozeNotificationUntilContextFromListener(
            INotificationListener token, String key, String snoozeCriterionId) {
        throw unknownListener(); }
    @Override public void snoozeNotificationUntilFromListener(INotificationListener token,
            String key, long until) { throw unknownListener(); }
    @Override public void setNotificationsShownFromListener(INotificationListener token,
            String[] keys) { throw unknownListener(); }
    @Override public ParceledListSlice getActiveNotificationsFromListener(
            INotificationListener token, String[] keys, int trim) { throw unknownListener(); }
    @Override public ParceledListSlice getSnoozedNotificationsFromListener(
            INotificationListener token, int trim) { throw unknownListener(); }
    @Override public void clearRequestedListenerHints(INotificationListener token) {
        throw unknownListener(); }
    @Override public void requestHintsFromListener(INotificationListener token, int hints) {
        throw unknownListener(); }
    @Override public int getHintsFromListener(INotificationListener token) {
        return 0; }  // NMS returns the global hints without a token check; none are set
    @Override public int getHintsFromListenerNoToken() { return 0; }
    @Override public void requestInterruptionFilterFromListener(INotificationListener token,
            int interruptionFilter) { throw unknownListener(); }
    @Override public int getInterruptionFilterFromListener(INotificationListener token) {
        throw unknownListener(); }
    @Override public void setOnNotificationPostedTrimFromListener(INotificationListener token,
            int trim) { throw unknownListener(); }

    @Override public void updateNotificationChannelFromPrivilegedListener(
            INotificationListener token, String pkg, UserHandle user,
            NotificationChannel channel) { throw unknownListener(); }
    @Override public ParceledListSlice getNotificationChannelsFromPrivilegedListener(
            INotificationListener token, String pkg, UserHandle user) { throw unknownListener(); }
    @Override public ParceledListSlice getNotificationChannelGroupsFromPrivilegedListener(
            INotificationListener token, String pkg, UserHandle user) { throw unknownListener(); }
    @Override public void applyEnqueuedAdjustmentFromAssistant(INotificationListener token,
            Adjustment adjustment) { throw unknownListener(); }
    @Override public void applyAdjustmentFromAssistant(INotificationListener token,
            Adjustment adjustment) { throw unknownListener(); }
    @Override public void applyAdjustmentsFromAssistant(INotificationListener token,
            List<Adjustment> adjustments) { throw unknownListener(); }
    @Override public void unsnoozeNotificationFromAssistant(INotificationListener token,
            String key) { throw unknownListener(); }
    @Override public void unsnoozeNotificationFromSystemListener(INotificationListener token,
            String key) { throw unknownListener(); }
    @Override public void migrateNotificationFilter(INotificationListener token,
            int defaultTypes, List<String> disallowedPkgs) { throw unknownListener(); }

    // ------------------------------------------------------------------
    // Requires ACCESS_NOTIFICATIONS / keyguard / system -- unprivileged app on Android
    // ------------------------------------------------------------------

    @Override public StatusBarNotification[] getActiveNotifications(String callingPkg) {
        throw new SecurityException("NotificationManager.getActiveNotifications requires "
                + "android.permission.ACCESS_NOTIFICATIONS"); }
    @Override public StatusBarNotification[] getActiveNotificationsWithAttribution(
            String callingPkg, String callingAttributionTag) {
        throw new SecurityException("NotificationManager.getActiveNotifications requires "
                + "android.permission.ACCESS_NOTIFICATIONS"); }
    @Override public StatusBarNotification[] getHistoricalNotifications(String callingPkg,
            int count, boolean includeSnoozed) {
        throw new SecurityException("NotificationManager.getHistoricalNotifications requires "
                + "android.permission.ACCESS_NOTIFICATIONS"); }
    @Override public StatusBarNotification[] getHistoricalNotificationsWithAttribution(
            String callingPkg, String callingAttributionTag, int count, boolean includeSnoozed) {
        throw new SecurityException("NotificationManager.getHistoricalNotifications requires "
                + "android.permission.ACCESS_NOTIFICATIONS"); }
    @Override public NotificationHistory getNotificationHistory(String callingPkg,
            String callingAttributionTag) {
        throw new SecurityException("NotificationManager.getNotificationHistory requires "
                + "android.permission.ACCESS_NOTIFICATIONS"); }
    @Override public boolean getPrivateNotificationsAllowed() {
        throw new SecurityException("Requires CONTROL_KEYGUARD_SECURE_NOTIFICATIONS"); }
    @Override public void setPrivateNotificationsAllowed(boolean allow) {
        throw new SecurityException("Requires CONTROL_KEYGUARD_SECURE_NOTIFICATIONS"); }

    @Override public void clearData(String pkg, int uid, boolean fromApp) { throw system("clearData"); }
    @Override public boolean isInCall(String pkg, int uid) { throw system("isInCall"); }
    @Override public void setShowBadge(String pkg, int uid, boolean showBadge) { throw system("setShowBadge"); }
    @Override public boolean canShowBadge(String pkg, int uid) { throw system("canShowBadge"); }
    @Override public boolean hasSentValidMsg(String pkg, int uid) { throw system("hasSentValidMsg"); }
    @Override public boolean isInInvalidMsgState(String pkg, int uid) { throw system("isInInvalidMsgState"); }
    @Override public boolean hasUserDemotedInvalidMsgApp(String pkg, int uid) { throw system("hasUserDemotedInvalidMsgApp"); }
    @Override public void setInvalidMsgAppDemoted(String pkg, int uid, boolean isDemoted) { throw system("setInvalidMsgAppDemoted"); }
    @Override public boolean hasSentValidBubble(String pkg, int uid) { throw system("hasSentValidBubble"); }
    @Override public void setNotificationsEnabledForPackage(String pkg, int uid, boolean enabled) { throw system("setNotificationsEnabledForPackage"); }
    @Override public void setNotificationsEnabledWithImportanceLockForPackage(String pkg, int uid, boolean enabled) { throw system("setNotificationsEnabledWithImportanceLockForPackage"); }
    @Override public boolean isImportanceLocked(String pkg, int uid) { throw system("isImportanceLocked"); }
    @Override public List<String> getAllowedAssistantAdjustments(String pkg) { throw system("getAllowedAssistantAdjustments"); }
    @Override public void setHideSilentStatusIcons(boolean hide) { throw system("setHideSilentStatusIcons"); }
    @Override public void setBubblesAllowed(String pkg, int uid, int bubblePreference) { throw system("setBubblesAllowed"); }
    @Override public void createNotificationChannelsForPackage(String pkg, int uid, ParceledListSlice channelsList) { throw system("createNotificationChannelsForPackage"); }
    @Override public ParceledListSlice getConversations(boolean onlyImportant) { throw system("getConversations"); }
    @Override public ParceledListSlice getConversationsForPackage(String pkg, int uid) { throw system("getConversationsForPackage"); }
    @Override public ParceledListSlice getNotificationChannelGroupsForPackage(String pkg, int uid, boolean includeDeleted) { throw system("getNotificationChannelGroupsForPackage"); }
    @Override public NotificationChannelGroup getNotificationChannelGroupForPackage(String groupId, String pkg, int uid) { throw system("getNotificationChannelGroupForPackage"); }
    @Override public NotificationChannelGroup getPopulatedNotificationChannelGroupForPackage(String pkg, int uid, String groupId, boolean includeDeleted) { throw system("getPopulatedNotificationChannelGroupForPackage"); }
    @Override public void updateNotificationChannelGroupForPackage(String pkg, int uid, NotificationChannelGroup group) { throw system("updateNotificationChannelGroupForPackage"); }
    @Override public void updateNotificationChannelForPackage(String pkg, int uid, NotificationChannel channel) { throw system("updateNotificationChannelForPackage"); }
    @Override public void unlockNotificationChannel(String pkg, int uid, String channelId) { throw system("unlockNotificationChannel"); }
    @Override public void unlockAllNotificationChannels() { throw system("unlockAllNotificationChannels"); }
    @Override public void createConversationNotificationChannelForPackage(String pkg, int uid, NotificationChannel parentChannel, String conversationId) { throw system("createConversationNotificationChannelForPackage"); }
    @Override public NotificationChannel getNotificationChannelForPackage(String pkg, int uid, String channelId, String conversationId, boolean includeDeleted) { throw system("getNotificationChannelForPackage"); }
    @Override public ParceledListSlice getNotificationChannelsForPackage(String pkg, int uid, boolean includeDeleted) { throw system("getNotificationChannelsForPackage"); }
    @Override public int getNumNotificationChannelsForPackage(String pkg, int uid, boolean includeDeleted) { throw system("getNumNotificationChannelsForPackage"); }
    @Override public int getDeletedChannelCount(String pkg, int uid) { throw system("getDeletedChannelCount"); }
    @Override public int getBlockedChannelCount(String pkg, int uid) { throw system("getBlockedChannelCount"); }
    @Override public boolean onlyHasDefaultChannel(String pkg, int uid) { throw system("onlyHasDefaultChannel"); }
    @Override public boolean areChannelsBypassingDnd() { throw system("areChannelsBypassingDnd"); }
    @Override public ParceledListSlice getNotificationChannelsBypassingDnd(String pkg, int uid) { throw system("getNotificationChannelsBypassingDnd"); }
    @Override public void deleteNotificationHistoryItem(String pkg, int uid, long postedTime) { throw system("deleteNotificationHistoryItem"); }
    @Override public boolean isPermissionFixed(String pkg, int userId) { throw system("isPermissionFixed"); }
    @Override public void silenceNotificationSound() { throw system("silenceNotificationSound"); }
    @Override public void cleanUpCallersAfter(long timeThreshold) { throw system("cleanUpCallersAfter"); }
    @Override public boolean isSystemConditionProviderEnabled(String path) { throw system("isSystemConditionProviderEnabled"); }
    @Override public boolean isNotificationListenerAccessGrantedForUser(ComponentName listener, int userId) { throw system("isNotificationListenerAccessGrantedForUser"); }
    @Override public void setNotificationListenerAccessGranted(ComponentName listener, boolean enabled, boolean userSet) { throw system("setNotificationListenerAccessGranted"); }
    @Override public void setNotificationAssistantAccessGranted(ComponentName assistant, boolean enabled) { throw system("setNotificationAssistantAccessGranted"); }
    @Override public void setNotificationListenerAccessGrantedForUser(ComponentName listener, int userId, boolean enabled, boolean userSet) { throw system("setNotificationListenerAccessGrantedForUser"); }
    @Override public void setNotificationAssistantAccessGrantedForUser(ComponentName assistant, int userId, boolean enabled) { throw system("setNotificationAssistantAccessGrantedForUser"); }
    @Override public List<String> getEnabledNotificationListenerPackages() { throw system("getEnabledNotificationListenerPackages"); }
    @Override public List<ComponentName> getEnabledNotificationListeners(int userId) { throw system("getEnabledNotificationListeners"); }
    @Override public ComponentName getAllowedNotificationAssistantForUser(int userId) { throw system("getAllowedNotificationAssistantForUser"); }
    @Override public ComponentName getAllowedNotificationAssistant() { throw system("getAllowedNotificationAssistant"); }
    @Override public ComponentName getDefaultNotificationAssistant() { throw system("getDefaultNotificationAssistant"); }
    @Override public void setNASMigrationDoneAndResetDefault(int userId, boolean loadFromConfig) { throw system("setNASMigrationDoneAndResetDefault"); }
    @Override public boolean hasEnabledNotificationListener(String packageName, int userId) { throw system("hasEnabledNotificationListener"); }
    @Override public ZenModeConfig getZenModeConfig() { throw system("getZenModeConfig"); }
    @Override public void setZenMode(int mode, Uri conditionId, String reason, boolean fromUser) { throw system("setZenMode"); }
    @Override public void setNotificationPolicyAccessGranted(String pkg, boolean granted) { throw system("setNotificationPolicyAccessGranted"); }
    @Override public void setNotificationPolicyAccessGrantedForUser(String pkg, int userId, boolean granted) { throw system("setNotificationPolicyAccessGrantedForUser"); }
    @Override public boolean removeAutomaticZenRules(String packageName, boolean fromUser) { throw system("removeAutomaticZenRules"); }
    @Override public int getRuleInstanceCount(ComponentName owner) { throw system("getRuleInstanceCount"); }
    @Override public byte[] getBackupPayload(int user) { throw system("getBackupPayload"); }
    @Override public void applyRestore(byte[] payload, int user) { throw system("applyRestore"); }
    @Override public long pullStats(long startNs, int report, boolean doAgg, List<ParcelFileDescriptor> stats) { throw system("pullStats"); }
    @Override public NotificationListenerFilter getListenerFilter(ComponentName cn, int userId) { throw system("getListenerFilter"); }
    @Override public void setListenerFilter(ComponentName cn, int userId, NotificationListenerFilter nlf) { throw system("setListenerFilter"); }

    // ------------------------------------------------------------------
    // AOSP 17 additions, one explicit method each (R-032).  AdapterLog
    // vocabulary per R-029.
    // ------------------------------------------------------------------

    /**
     * [BRIDGED] getNotificationChannelGroupsWithoutChannels - the public
     * NotificationManager.getNotificationChannelGroups path in AOSP 17: this
     * app's groups (ChannelStore) with their channel lists left empty.
     */
    @Override
    public ParceledListSlice getNotificationChannelGroupsWithoutChannels(String pkg) {
        checkCallerIsSameApp(pkg);
        List<NotificationChannelGroup> out = new ArrayList<>();
        for (Object o : mChannels.getGroups()) {
            NotificationChannelGroup g = ((NotificationChannelGroup) o).clone();
            g.setChannels(new ArrayList<NotificationChannel>());
            out.add(g);
        }
        return slice(out);
    }

    /** canBePromoted (public canPostPromotedNotifications) - this app's notifications
     *  are off in phase T (D-1a), so none can be promoted. */
    @Override
    public boolean canBePromoted(String pkg) {
        checkCallerIsSameApp(pkg);
        deferred("canBePromoted", "answering false (notifications off)");
        return false;
    }

    // ---- NotificationListenerService / NotificationAssistantService calls:
    //      the caller must be a bound listener / assistant, none is here ----
    @Override public NotificationChannel createConversationNotificationChannelForPackageFromPrivilegedListener(INotificationListener token, String pkg, UserHandle user, String parentChannelId, String conversationId) { throw unknownListener(); }
    @Override public void deleteConversationNotificationChannelFromPrivilegedListener(INotificationListener token, String pkg, UserHandle user, String channelId) { throw unknownListener(); }
    @Override public void createDynamicBundle(INotificationListener token, int dynamicBundleId, String bundleName) { throw unknownListener(); }
    @Override public void deleteDynamicBundle(INotificationListener token, int dynamicBundleId) { throw unknownListener(); }
    @Override public List<android.service.notification.DynamicBundle> getDynamicBundles(INotificationListener token, UserHandle user) { throw unknownListener(); }
    @Override public void setAdjustmentTypeSupportedState(INotificationListener token, String key, boolean supported) { throw unknownListener(); }
    @Override public ParceledListSlice getNotificationRules(INotificationListener token, int userId) { throw unknownListener(); }

    // ---- [SYSTEM]: system / SystemUI / assistant-management entry points ----
    @Override public List<String> getAllowedAssistantAdjustmentsForUser(int userId) { throw system("getAllowedAssistantAdjustmentsForUser"); }
    @Override public void allowAssistantAdjustment(int userId, String adjustmentType) { throw system("allowAssistantAdjustment"); }
    @Override public void disallowAssistantAdjustment(int userId, String adjustmentType) { throw system("disallowAssistantAdjustment"); }
    @Override public ParceledListSlice getRecentBlockedNotificationChannelGroupsForPackage(String pkg, int uid) { throw system("getRecentBlockedNotificationChannelGroupsForPackage"); }
    @Override public ParceledListSlice getPackagesBypassingDnd(int userId) { throw system("getPackagesBypassingDnd"); }
    @Override public List<String> getPackagesWithAnyChannels(int userId) { throw system("getPackagesWithAnyChannels"); }
    @Override public List<String> getEnabledZenPackages() { throw system("getEnabledZenPackages"); }
    @Override public android.service.notification.ZenPolicy getDefaultZenPolicy() { throw system("getDefaultZenPolicy"); }
    @Override public void setManualZenRuleDeviceEffects(android.service.notification.ZenDeviceEffects effects) { throw system("setManualZenRuleDeviceEffects"); }
    @Override public void registerCallNotificationEventListener(String packageName, UserHandle userHandle, android.app.ICallNotificationEventCallback listener) { throw system("registerCallNotificationEventListener"); }
    @Override public void unregisterCallNotificationEventListener(String packageName, UserHandle userHandle, android.app.ICallNotificationEventCallback listener) { throw system("unregisterCallNotificationEventListener"); }
    @Override public void setCanBePromoted(String pkg, int uid, boolean promote, boolean fromUser) { throw system("setCanBePromoted"); }
    @Override public boolean appCanBePromoted(String pkg, int uid) { throw system("appCanBePromoted"); }
    @Override public List<String> getUnsupportedAdjustmentTypes() { throw system("getUnsupportedAdjustmentTypes"); }
    @Override public int[] getAllowedClassificationTypes() { throw system("getAllowedClassificationTypes"); }
    @Override public void setAssistantClassificationTypeState(int type, boolean enabled) { throw system("setAssistantClassificationTypeState"); }
    @Override public void setAssistantClassificationTypeStateForUser(int userId, int type, boolean enabled) { throw system("setAssistantClassificationTypeStateForUser"); }
    @Override public String[] getAdjustmentDeniedPackages(int userId, String key) { throw system("getAdjustmentDeniedPackages"); }
    @Override public boolean isAdjustmentSupportedForPackage(int userId, String key, String pkg) { throw system("isAdjustmentSupportedForPackage"); }
    @Override public void setAdjustmentSupportedForPackage(int userId, String key, String pkg, boolean enabled) { throw system("setAdjustmentSupportedForPackage"); }
    @Override public void requestSystemAdjustments(List<Adjustment> adjustments) { throw system("requestSystemAdjustments"); }
    @Override public android.app.NotificationRule addNotificationRule(int userId, android.app.NotificationRule rule, int position) { throw system("addNotificationRule"); }
    @Override public android.app.NotificationRule updateNotificationRule(int userId, android.app.NotificationRule rule) { throw system("updateNotificationRule"); }
    @Override public boolean removeNotificationRule(int userId, int ruleId) { throw system("removeNotificationRule"); }
    @Override public android.app.NotificationRule getNotificationRule(int userId, int ruleId) { throw system("getNotificationRule"); }
    @Override public void logHsuNotificationPostStatus(StatusBarNotification sbn, int status) { throw system("logHsuNotificationPostStatus"); }
}
