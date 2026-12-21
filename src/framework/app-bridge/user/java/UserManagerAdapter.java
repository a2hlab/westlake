/*
 * UserManagerAdapter.java
 *
 * IUserManager adapter: routes Android user-manager ("user" service) queries to
 * the OpenHarmony single-user device model.  Installed via
 * OHServiceManager.lookupAdapter("user") so that
 * ServiceManager.getService("user") — used by SystemServiceRegistry's
 * USER_SERVICE CachedServiceFetcher (SystemServiceRegistry.java:804-810) —
 * returns a non-null IUserManager binder.  Without an adapter the binder is
 * null, and ContextImpl.getSharedPreferences (ContextImpl.java:599-602) crashes
 * with an NPE at getSystemService(UserManager.class).isUserUnlockingOrUnlocked().
 *
 * Design: doc/design/sub-service/UserManager_Adapter_design.html
 *
 * No-Stub note: the [BRIDGED] methods below return REAL values derived from the
 * OH DAYU200 single-user device invariant (single user, always unlocked after
 * boot, no FBE credential lockscreen, no user restrictions), NOT fabricated
 * defaults to bypass the crash.  isUserUnlockingOrUnlocked/isUserUnlocked = true
 * is exactly what a real UserManagerService returns on an unlocked single-user
 * device.  Methods with no real OH data source stay [DEFAULT] (typed defaults)
 * and are bridged for real only when a real App exercises them (Phase 2+).
 *
 * Mirrors the StorageManagerAdapter ("mount") precedent
 * (framework/storage/java/StorageManagerAdapter.java).
 */
package adapter.user;

import android.os.IUserManager;
import adapter.core.AdapterLog;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class UserManagerAdapter extends IUserManager.Stub implements IUserManager {

    private static final String TAG = "OH_UserMgrAdapter";

    // Method classification -- one vocabulary across every Framework-service
    // adapter (adapter.core.AdapterLog, design doc §4.3).  This file classifies
    // with section comments today; the helpers are the runtime counterpart that
    // any method added from now on must use, so the classification is greppable
    // in a log and not only in the source.
    private static void logBridged(String m)  { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m)  { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m)  { AdapterLog.noEquiv(TAG, m); }
    private static void logDeferred(String m) { AdapterLog.deferred(TAG, m); }
    private static SecurityException systemOnly(String m) {
        return AdapterLog.systemOnly(TAG, m);
    }

    private static volatile UserManagerAdapter sInstance;

    /** Reflectively invoked by OHServiceManager.getAdapterBinder(). */
    public static UserManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (UserManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new UserManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private UserManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"user\" -> OH single-user model; Phase 1)");
    }

    // =====================================================================
    // [BRIDGED] Phase 1 — user unlock / running / visibility state.
    // OH single-user (userId 0/100) is always unlocked, running, foreground and
    // visible after boot.  These are REAL values, not stub defaults.
    // =====================================================================

    @Override public boolean isUserUnlockingOrUnlocked(int userId) { return true; }
    @Override public boolean isUserUnlocked(int userId) { return true; }
    @Override public boolean isUserRunning(int userId) { return true; }
    @Override public boolean isUserForeground(int userId) { return true; }
    @Override public boolean isUserVisible(int userId) { return true; }

    // [BRIDGED] No user restrictions configured on this open single-user device.
    // Empty Bundle is the real value (and avoids NPE on caller dereference).
    @Override public android.os.Bundle getUserRestrictions(int userId) { return new android.os.Bundle(); }
    @Override public android.os.Bundle getApplicationRestrictions(java.lang.String p0) { return new android.os.Bundle(); }
    @Override public android.os.Bundle getApplicationRestrictionsForUser(java.lang.String p0, int p1) { return new android.os.Bundle(); }
    @Override public android.os.Bundle getDefaultGuestRestrictions() { return new android.os.Bundle(); }

    // =====================================================================
    // [DEFAULT] typed defaults — no real OH data source yet.  Bridged for real
    // on demand when a real App exercises them (No-Stub discipline, Phase 2+).
    // =====================================================================

    private static int currentUserId() {
        return android.os.UserHandle.myUserId();
    }

    private static boolean isSingleUser(int userId) {
        return userId >= 0 && (userId == 0 || userId == currentUserId());
    }

    @Override public int getCredentialOwnerProfile(int userId) { return isSingleUser(userId) ? userId : 0; }
    @Override public int getProfileParentId(int userId) { return isSingleUser(userId) ? userId : 0; }
    @Override public android.content.pm.UserInfo createUserWithThrow(java.lang.String p0, java.lang.String p1, int p2) { return null; }
    @Override public android.content.pm.UserInfo preCreateUserWithThrow(java.lang.String p0) { return null; }
    @Override public android.content.pm.UserInfo createProfileForUserWithThrow(java.lang.String p0, java.lang.String p1, int p2, int p3, java.lang.String[] p4) { return null; }
    @Override public android.content.pm.UserInfo createRestrictedProfileWithThrow(java.lang.String p0, int p1) { return null; }
    @Override public java.lang.String[] getPreInstallableSystemPackages(java.lang.String p0) { return new java.lang.String[0]; }
    @Override public void setUserEnabled(int p0) { }
    @Override public void setUserAdmin(int p0) { }
    @Override public void revokeUserAdmin(int p0) { }
    @Override public void evictCredentialEncryptionKey(int p0) { }
    @Override public boolean removeUser(int p0) { return false; }
    @Override public boolean removeUserEvenWhenDisallowed(int p0) { return false; }
    @Override public void setUserName(int p0, java.lang.String p1) { }
    @Override public void setUserIcon(int p0, android.graphics.Bitmap p1) { }
    @Override public android.os.ParcelFileDescriptor getUserIcon(int p0) { return null; }
    private static android.content.pm.UserInfo makePrimaryUserInfo(int userId) {
        return new android.content.pm.UserInfo(
                userId, "Owner", null,
                android.content.pm.UserInfo.FLAG_PRIMARY
                        | android.content.pm.UserInfo.FLAG_ADMIN
                        | android.content.pm.UserInfo.FLAG_INITIALIZED);
    }

    @Override public android.content.pm.UserInfo getPrimaryUser() { return makePrimaryUserInfo(currentUserId()); }
    @Override public int getMainUserId() { return currentUserId(); }
    // getPreviousFullUserToEnterForeground was removed in AOSP 17 (see
    // getPreviousUserToEnterForeground below).
    @Override public java.util.List<android.content.pm.UserInfo> getUsers(boolean excludeDying) {
        return java.util.Collections.singletonList(makePrimaryUserInfo(currentUserId()));
    }
    @Override public java.util.List<android.content.pm.UserInfo> getProfiles(int userId, boolean enabledOnly) {
        return java.util.Collections.singletonList(makePrimaryUserInfo(userId));
    }
    @Override public int[] getProfileIds(int userId, boolean enabledOnly) { return new int[] { userId }; }

    @Override public boolean canAddMoreUsersOfType(java.lang.String p0) { return false; }
    @Override public int getRemainingCreatableUserCount(java.lang.String p0) { return 0; }
    @Override public int getRemainingCreatableProfileCount(java.lang.String p0, int p1) { return 0; }
    @Override public boolean canAddMoreProfilesToUser(java.lang.String p0, int p1, boolean p2) { return false; }

    @Override public android.content.pm.UserInfo getProfileParent(int p0) { return null; }
    @Override public boolean isSameProfileGroup(int userId, int otherUserId) { return userId == otherUserId; }
    @Override public boolean isHeadlessSystemUserMode() { return false; }
    @Override public boolean isUserOfType(int p0, java.lang.String p1) { return false; }
    @Override public android.content.pm.UserInfo getUserInfo(int userId) {
        return isSingleUser(userId) ? makePrimaryUserInfo(userId) : null;
    }
    @Override public android.content.pm.UserProperties getUserPropertiesCopy(int p0) { return null; }
    @Override public java.lang.String getUserAccount(int p0) { return null; }
    @Override public void setUserAccount(int p0, java.lang.String p1) { }
    @Override public long getUserCreationTime(int p0) { return 0L; }
    @Override public int getUserSwitchability(int p0) { return 0; }
    @Override public boolean isUserSwitcherEnabled(boolean p0, int p1) { return false; }
    @Override public boolean isRestricted(int p0) { return false; }
    @Override public boolean canHaveRestrictedProfile(int p0) { return false; }
    @Override public int getUserSerialNumber(int userId) { return isSingleUser(userId) ? currentUserId() : -1; }
    @Override public int getUserHandle(int serialNumber) {
        return (serialNumber == 0 || serialNumber == currentUserId())
                ? currentUserId() : android.os.UserHandle.USER_NULL;
    }
    @Override public int getUserRestrictionSource(java.lang.String p0, int p1) { return 0; }
    @Override public java.util.List<android.os.UserManager.EnforcingUser> getUserRestrictionSources(java.lang.String p0, int p1) { return java.util.Collections.emptyList(); }
    @Override public boolean hasBaseUserRestriction(java.lang.String p0, int p1) { return false; }
    @Override public boolean hasUserRestriction(java.lang.String p0, int p1) { return false; }
    @Override public boolean hasUserRestrictionOnAnyUser(java.lang.String p0) { return false; }
    @Override public boolean isSettingRestrictedForUser(java.lang.String p0, int p1, java.lang.String p2, int p3) { return false; }
    @Override public void addUserRestrictionsListener(android.os.IUserRestrictionsListener p0) { }
    @Override public void setUserRestriction(java.lang.String p0, boolean p1, int p2) { }
    @Override public void setApplicationRestrictions(java.lang.String p0, android.os.Bundle p1, int p2) { }
    @Override public void setDefaultGuestRestrictions(android.os.Bundle p0) { }
    @Override public int removeUserWhenPossible(int p0, boolean p1) { return 0; }
    @Override public boolean markGuestForDeletion(int p0) { return false; }
    @Override public java.util.List<android.content.pm.UserInfo> getGuestUsers() { return java.util.Collections.emptyList(); }
    @Override public boolean isQuietModeEnabled(int p0) { return false; }
    @Override public android.os.UserHandle createUserWithAttributes(java.lang.String p0, java.lang.String p1, int p2, android.graphics.Bitmap p3, java.lang.String p4, java.lang.String p5, android.os.PersistableBundle p6) { return null; }
    @Override public void setSeedAccountData(int p0, java.lang.String p1, java.lang.String p2, android.os.PersistableBundle p3, boolean p4) { }
    @Override public java.lang.String getSeedAccountName(int p0) { return null; }
    @Override public java.lang.String getSeedAccountType(int p0) { return null; }
    @Override public android.os.PersistableBundle getSeedAccountOptions(int p0) { return null; }
    @Override public void clearSeedAccountData(int p0) { }
    @Override public boolean someUserHasSeedAccount(java.lang.String p0, java.lang.String p1) { return false; }
    @Override public boolean someUserHasAccount(java.lang.String p0, java.lang.String p1) { return false; }
    @Override public java.lang.String getProfileType(int p0) { return null; }
    @Override public boolean isDemoUser(int p0) { return false; }
    @Override public boolean isAdminUser(int userId) { return isSingleUser(userId); }
    @Override public boolean isPreCreated(int p0) { return false; }
    @Override public android.content.pm.UserInfo createProfileForUserEvenWhenDisallowedWithThrow(java.lang.String p0, java.lang.String p1, int p2, int p3, java.lang.String[] p4) { return null; }
    @Override public int getUserIconBadgeResId(int p0) { return 0; }
    @Override public int getUserBadgeResId(int p0) { return 0; }
    @Override public int getUserBadgeNoBackgroundResId(int p0) { return 0; }
    @Override public int getUserBadgeLabelResId(int p0) { return 0; }
    @Override public int getUserBadgeColorResId(int p0) { return 0; }
    @Override public int getUserBadgeDarkColorResId(int p0) { return 0; }
    @Override public boolean hasBadge(int p0) { return false; }
    @Override public int[] getVisibleUsers() { return new int[0]; }
    // AOSP 17 takes the user id; the single user is assigned the default display.
    @Override public int getMainDisplayIdAssignedToUser(int userId) { return android.view.Display.DEFAULT_DISPLAY; }
    @Override public boolean isUserNameSet(int p0) { return false; }
    @Override public boolean hasRestrictedProfiles(int p0) { return false; }
    @Override public boolean requestQuietModeEnabled(java.lang.String p0, boolean p1, int p2, android.content.IntentSender p3, int p4) { return false; }
    @Override public java.lang.String getUserName() { return null; }
    @Override public long getUserStartRealtime() { return 0L; }
    @Override public long getUserUnlockRealtime() { return 0L; }
    @Override public boolean setUserEphemeral(int p0, boolean p1) { return false; }
    @Override public void setBootUser(int p0) { }
    @Override public int getBootUser() { return currentUserId(); }

    // =====================================================================
    // AOSP 17 additions (R-030).  Answers follow the OH single-user model of
    // this file: one user, the system/main user, always the admin and in the
    // foreground, no profiles.
    // =====================================================================

    /** [BRIDGED] isMainUser - the single user (0 or OH userId myUserId()) is the main user. */
    @Override public boolean isMainUser(int userId) { return isSingleUser(userId); }

    /** [BRIDGED] isForegroundUserAdmin - the single foreground user is the admin. */
    @Override public boolean isForegroundUserAdmin() { return true; }

    /** [BRIDGED] getProfileIdsExcludingHidden - no profiles: the user itself only
     *  (AOSP includes the queried user in its profile group). */
    @Override public int[] getProfileIdsExcludingHidden(int userId, boolean enabledOnly) { return new int[] { userId }; }

    /** [BRIDGED] getCommunalProfileId - no communal profile exists: USER_NULL. */
    @Override public int getCommunalProfileId() { return android.os.UserHandle.USER_NULL; }

    /** [BRIDGED] getPreviousUserToEnterForeground - no user switch ever happened: USER_NULL. */
    @Override public int getPreviousUserToEnterForeground() { return android.os.UserHandle.USER_NULL; }

    /** [BRIDGED] getUserLogoutability - the only user is the system user. */
    @Override public int getUserLogoutability(int userId) { return android.os.UserManager.LOGOUTABILITY_STATUS_CANNOT_LOGOUT_SYSTEM_USER; }

    /** [BRIDGED] getUserRemovability - the only user is the system user. */
    @Override public int getUserRemovability(int userId) { return android.os.UserManager.REMOVE_RESULT_ERROR_SYSTEM_USER; }

    /** [BRIDGED] status-bar icon / profile labels exist only for profiles: none. */
    @Override public int getUserStatusBarIconResId(int userId) { return android.content.res.Resources.ID_NULL; }
    @Override public int getProfileLabelResId(int userId) { return android.content.res.Resources.ID_NULL; }
    @Override public int getProfileAccessibilityLabelResId(int userId) { return android.content.res.Resources.ID_NULL; }

    // ---- [SYSTEM]: CREATE_USERS / MANAGE_USERS in UserManagerService ----
    @Override public boolean isUserTypeSupportedIncludingSystem(java.lang.String userType) { throw systemOnly("isUserTypeSupportedIncludingSystem"); }
    @Override public int getCurrentAllowedNumberOfUsers(java.lang.String userType) { throw systemOnly("getCurrentAllowedNumberOfUsers"); }
    @Override public void setTemporaryActivitiesAllowlist(java.lang.String userType, java.util.List<android.content.ComponentName> componentNames) { throw systemOnly("setTemporaryActivitiesAllowlist"); }
}
