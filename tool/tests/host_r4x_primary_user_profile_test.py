#!/usr/bin/env python3
"""Host + mutation test for r4x primary-user profile alignment (UserManagerAdapter + UserManager.java.patch).

Verifies that on OpenHarmony's single-user model (OH user 100 -> Android UID 20010xxx ->
UserHandle.myUserId() == 200):
  1. UserManagerAdapter reports the active single user (myUserId()) consistently across
     isMainUser, getMainUserId, getPrimaryUser, getUsers, getUserInfo, isAdminUser,
     getProfileParentId, getCredentialOwnerProfile, getBootUser, and serial-number
     round-trips (getUserSerialNumber <-> getUserHandle), while rejecting negative or
     foreign user IDs / serial numbers cleanly.
  2. UserManager.java.patch delegates isSystemUser() to mService.isMainUser(...) when
     getContextUserIfAppropriate() != UserHandle.USER_SYSTEM, so Play Store and other apps
     recognize the OH primary profile instead of crashing with
     IllegalStateException("This method must be called in primary profile").
  3. All 6 security/regression mutants are killed.
"""

from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
USER_ADAPTER = ROOT / "src/framework/app-bridge/user/java/UserManagerAdapter.java"
USER_PATCH = ROOT / "src/aosp_patches/frameworks/base/core/java/android/os/UserManager.java.patch"

STUBS = {
    "adapter/core/AdapterLog.java": """package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void bridged(String t, String m) {}
    public static void partial(String t, String m) {}
    public static void noEquiv(String t, String m) {}
    public static void deferred(String t, String m) {}
    public static SecurityException systemOnly(String t, String m) { return new SecurityException(m); }
}
""",
    "android/os/UserHandle.java": """package android.os;
public final class UserHandle {
    public static final int USER_SYSTEM = 0;
    public static final int USER_NULL = -10000;
    public static int sMyUserId = 200;
    public final int id;
    public UserHandle(int id) { this.id = id; }
    public static int myUserId() { return sMyUserId; }
    public static UserHandle of(int id) { return new UserHandle(id); }
    public int getIdentifier() { return id; }
}
""",
    "android/os/Bundle.java": "package android.os; public class Bundle {}\n",
    "android/os/PersistableBundle.java": "package android.os; public class PersistableBundle {}\n",
    "android/os/ParcelFileDescriptor.java": "package android.os; public class ParcelFileDescriptor {}\n",
    "android/os/RemoteException.java": """package android.os;
public class RemoteException extends Exception {
    public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); }
}
""",
    "android/graphics/Bitmap.java": "package android.graphics; public class Bitmap {}\n",
    "android/content/ComponentName.java": "package android.content; public class ComponentName {}\n",
    "android/content/IntentSender.java": "package android.content; public class IntentSender {}\n",
    "android/content/res/Resources.java": "package android.content.res; public class Resources { public static final int ID_NULL = 0; }\n",
    "android/view/Display.java": "package android.view; public class Display { public static final int DEFAULT_DISPLAY = 0; }\n",
    "android/content/pm/UserInfo.java": """package android.content.pm;
public class UserInfo {
    public static final int FLAG_PRIMARY = 0x00000001;
    public static final int FLAG_ADMIN = 0x00000002;
    public static final int FLAG_INITIALIZED = 0x00000010;
    public int id;
    public int serialNumber;
    public String name;
    public String iconPath;
    public int flags;
    public UserInfo(int id, String name, String iconPath, int flags) {
        this.id = id;
        this.serialNumber = id;
        this.name = name;
        this.iconPath = iconPath;
        this.flags = flags;
    }
    public boolean isPrimary() { return (flags & FLAG_PRIMARY) != 0; }
    public boolean isAdmin() { return (flags & FLAG_ADMIN) != 0; }
}
""",
    "android/content/pm/UserProperties.java": "package android.content.pm; public class UserProperties {}\n",
    "android/os/IUserRestrictionsListener.java": "package android.os; public interface IUserRestrictionsListener {}\n",
    "android/os/UserManager.java": """package android.os;
public class UserManager {
    public static final int LOGOUTABILITY_STATUS_CANNOT_LOGOUT_SYSTEM_USER = 1;
    public static final int REMOVE_RESULT_ERROR_SYSTEM_USER = 6;
    public static final class EnforcingUser {}
    private final IUserManager mService;
    private final int mUserId;
    public UserManager(IUserManager service, int userId) {
        this.mService = service;
        this.mUserId = userId;
    }
    private int getContextUserIfAppropriate() { return mUserId; }
    // Mirrors patched AOSP UserManager.isSystemUser()
    public boolean isSystemUser() {
        int userId = getContextUserIfAppropriate();
        if (userId == UserHandle.USER_SYSTEM) {
            return true;
        }
        try {
            return mService != null && mService.isMainUser(userId);
        } catch (RemoteException re) {
            throw re.rethrowFromSystemServer();
        }
    }
}
""",
    "android/os/IUserManager.java": """package android.os;
import java.util.List;
public interface IUserManager {
    abstract class Stub implements IUserManager {}
    boolean isUserUnlockingOrUnlocked(int userId);
    boolean isUserUnlocked(int userId);
    boolean isUserRunning(int userId);
    boolean isUserForeground(int userId);
    boolean isUserVisible(int userId);
    Bundle getUserRestrictions(int userId);
    Bundle getApplicationRestrictions(String p0);
    Bundle getApplicationRestrictionsForUser(String p0, int p1);
    Bundle getDefaultGuestRestrictions();
    int getCredentialOwnerProfile(int p0);
    int getProfileParentId(int p0);
    android.content.pm.UserInfo createUserWithThrow(String p0, String p1, int p2);
    android.content.pm.UserInfo preCreateUserWithThrow(String p0);
    android.content.pm.UserInfo createProfileForUserWithThrow(String p0, String p1, int p2, int p3, String[] p4);
    android.content.pm.UserInfo createRestrictedProfileWithThrow(String p0, int p1);
    String[] getPreInstallableSystemPackages(String p0);
    void setUserEnabled(int p0);
    void setUserAdmin(int p0);
    void revokeUserAdmin(int p0);
    void evictCredentialEncryptionKey(int p0);
    boolean removeUser(int p0);
    boolean removeUserEvenWhenDisallowed(int p0);
    void setUserName(int p0, String p1);
    void setUserIcon(int p0, android.graphics.Bitmap p1);
    ParcelFileDescriptor getUserIcon(int p0);
    android.content.pm.UserInfo getPrimaryUser();
    int getMainUserId();
    List<android.content.pm.UserInfo> getUsers(boolean excludeDying);
    List<android.content.pm.UserInfo> getProfiles(int userId, boolean enabledOnly);
    int[] getProfileIds(int userId, boolean enabledOnly);
    boolean canAddMoreUsersOfType(String p0);
    int getRemainingCreatableUserCount(String p0);
    int getRemainingCreatableProfileCount(String p0, int p1);
    boolean canAddMoreProfilesToUser(String p0, int p1, boolean p2);
    android.content.pm.UserInfo getProfileParent(int p0);
    boolean isSameProfileGroup(int userId, int otherUserId);
    boolean isHeadlessSystemUserMode();
    boolean isUserOfType(int p0, String p1);
    android.content.pm.UserInfo getUserInfo(int p0);
    android.content.pm.UserProperties getUserPropertiesCopy(int p0);
    String getUserAccount(int p0);
    void setUserAccount(int p0, String p1);
    long getUserCreationTime(int p0);
    int getUserSwitchability(int p0);
    boolean isUserSwitcherEnabled(boolean p0, int p1);
    boolean isRestricted(int p0);
    boolean canHaveRestrictedProfile(int p0);
    int getUserSerialNumber(int p0);
    int getUserHandle(int p0);
    int getUserRestrictionSource(String p0, int p1);
    List<UserManager.EnforcingUser> getUserRestrictionSources(String p0, int p1);
    boolean hasBaseUserRestriction(String p0, int p1);
    boolean hasUserRestriction(String p0, int p1);
    boolean hasUserRestrictionOnAnyUser(String p0);
    boolean isSettingRestrictedForUser(String p0, int p1, String p2, int p3);
    void addUserRestrictionsListener(IUserRestrictionsListener p0);
    void setUserRestriction(String p0, boolean p1, int p2);
    void setApplicationRestrictions(String p0, Bundle p1, int p2);
    void setDefaultGuestRestrictions(Bundle p0);
    int removeUserWhenPossible(int p0, boolean p1);
    boolean markGuestForDeletion(int p0);
    List<android.content.pm.UserInfo> getGuestUsers();
    boolean isQuietModeEnabled(int p0);
    UserHandle createUserWithAttributes(String p0, String p1, int p2, android.graphics.Bitmap p3, String p4, String p5, PersistableBundle p6);
    void setSeedAccountData(int p0, String p1, String p2, PersistableBundle p3, boolean p4);
    String getSeedAccountName(int p0);
    String getSeedAccountType(int p0);
    PersistableBundle getSeedAccountOptions(int p0);
    void clearSeedAccountData(int p0);
    boolean someUserHasSeedAccount(String p0, String p1);
    boolean someUserHasAccount(String p0, String p1);
    String getProfileType(int p0);
    boolean isDemoUser(int p0);
    boolean isAdminUser(int p0);
    boolean isPreCreated(int p0);
    android.content.pm.UserInfo createProfileForUserEvenWhenDisallowedWithThrow(String p0, String p1, int p2, int p3, String[] p4);
    int getUserIconBadgeResId(int p0);
    int getUserBadgeResId(int p0);
    int getUserBadgeNoBackgroundResId(int p0);
    int getUserBadgeLabelResId(int p0);
    int getUserBadgeColorResId(int p0);
    int getUserBadgeDarkColorResId(int p0);
    boolean hasBadge(int p0);
    int[] getVisibleUsers();
    int getMainDisplayIdAssignedToUser(int userId);
    boolean isUserNameSet(int p0);
    boolean hasRestrictedProfiles(int p0);
    boolean requestQuietModeEnabled(String p0, boolean p1, int p2, android.content.IntentSender p3, int p4);
    String getUserName();
    long getUserStartRealtime();
    long getUserUnlockRealtime();
    boolean setUserEphemeral(int p0, boolean p1);
    void setBootUser(int p0);
    int getBootUser();
    boolean isMainUser(int userId) throws RemoteException;
    boolean isForegroundUserAdmin();
    int[] getProfileIdsExcludingHidden(int userId, boolean enabledOnly);
    int getCommunalProfileId();
    int getPreviousUserToEnterForeground();
    int getUserLogoutability(int userId);
    int getUserRemovability(int userId);
    int getUserStatusBarIconResId(int userId);
    int getProfileLabelResId(int userId);
    int getProfileAccessibilityLabelResId(int userId);
    boolean isUserTypeSupportedIncludingSystem(String userType);
    int getCurrentAllowedNumberOfUsers(String userType);
    void setTemporaryActivitiesAllowlist(String userType, List<android.content.ComponentName> componentNames);
}
""",
}

HARNESS = r"""import adapter.user.UserManagerAdapter;
import android.content.pm.UserInfo;
import android.os.UserHandle;
import android.os.UserManager;
import java.util.List;

public class R4xHarness {
    static int checks = 0;
    static void check(boolean cond, String msg) {
        checks++;
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }
    public static void main(String[] args) throws Exception {
        UserManagerAdapter uma = UserManagerAdapter.getInstance();

        // Case 1: OHOS single user (OH user 100 -> UID 20010xxx -> myUserId() == 200)
        UserHandle.sMyUserId = 200;
        check(uma.isMainUser(200), "isMainUser(200) true");
        check(uma.isMainUser(0), "isMainUser(0) true");
        check(!uma.isMainUser(-1), "isMainUser(-1) false");
        check(!uma.isMainUser(UserHandle.USER_NULL), "isMainUser(USER_NULL) false");
        check(!uma.isMainUser(999), "isMainUser(999) false");

        check(uma.getMainUserId() == 200, "getMainUserId == 200");
        check(uma.getBootUser() == 200, "getBootUser == 200");
        check(uma.getProfileParentId(200) == 200, "getProfileParentId(200) == 200");
        check(uma.getCredentialOwnerProfile(200) == 200, "getCredentialOwnerProfile(200) == 200");
        check(uma.getProfileParentId(999) == 0, "getProfileParentId(999) == 0");

        UserInfo primary = uma.getPrimaryUser();
        check(primary != null && primary.id == 200 && primary.isPrimary() && primary.isAdmin(),
                "getPrimaryUser returns primary admin UserInfo(200)");

        List<UserInfo> users = uma.getUsers(true);
        check(users.size() == 1 && users.get(0).id == 200 && users.get(0).serialNumber == 200,
                "getUsers returns [UserInfo(200)]");

        UserInfo info200 = uma.getUserInfo(200);
        check(info200 != null && info200.id == 200 && info200.isPrimary() && info200.isAdmin(),
                "getUserInfo(200) non-null primary admin");
        UserInfo info0 = uma.getUserInfo(0);
        check(info0 != null && info0.id == 0 && info0.isPrimary(),
                "getUserInfo(0) non-null primary");
        check(uma.getUserInfo(-1) == null, "getUserInfo(-1) null");
        check(uma.getUserInfo(999) == null, "getUserInfo(999) null");

        check(uma.isAdminUser(200), "isAdminUser(200) true");
        check(uma.isAdminUser(0), "isAdminUser(0) true");
        check(!uma.isAdminUser(999), "isAdminUser(999) false");

        int serial200 = uma.getUserSerialNumber(200);
        check(serial200 == 200, "getUserSerialNumber(200) == 200");
        check(uma.getUserHandle(serial200) == 200, "getUserHandle(serial200) == 200");
        check(uma.getUserHandle(0) == 200, "getUserHandle(0) == 200");
        check(uma.getUserHandle(999) == UserHandle.USER_NULL, "getUserHandle(999) == USER_NULL");
        check(uma.getUserHandle(-1) == UserHandle.USER_NULL, "getUserHandle(-1) == USER_NULL");
        check(uma.getUserSerialNumber(999) == -1, "getUserSerialNumber(999) == -1");
        check(uma.getUserSerialNumber(-1) == -1, "getUserSerialNumber(-1) == -1");

        // Case 2: UserManager.isSystemUser() delegation via IUserManager.isMainUser
        UserManager um200 = new UserManager(uma, 200);
        check(um200.isSystemUser(), "UserManager(200).isSystemUser() true via isMainUser");
        UserManager um0 = new UserManager(uma, 0);
        check(um0.isSystemUser(), "UserManager(0).isSystemUser() true");
        UserManager umForeign = new UserManager(uma, 999);
        check(!umForeign.isSystemUser(), "UserManager(999).isSystemUser() false");
        UserManager umNoSvc = new UserManager(null, 200);
        check(!umNoSvc.isSystemUser(), "UserManager(null, 200).isSystemUser() false");

        // Case 3: Standard Android user 0
        UserHandle.sMyUserId = 0;
        check(uma.getMainUserId() == 0, "user0 getMainUserId == 0");
        check(uma.getPrimaryUser().id == 0, "user0 getPrimaryUser.id == 0");
        check(uma.getUserSerialNumber(0) == 0, "user0 serial == 0");
        check(uma.getUserHandle(0) == 0, "user0 handle == 0");
        check(!uma.isMainUser(200), "user0 rejects foreign 200");

        System.out.println("R4X_PRIMARY_USER_PASS checks=" + checks);
    }
}
"""


def check_patch_text(patch_text: str):
    if "--- a/frameworks/base/core/java/android/os/UserManager.java" not in patch_text:
        raise AssertionError("UserManager.java.patch missing a/ header")
    if "+++ b/frameworks/base/core/java/android/os/UserManager.java" not in patch_text:
        raise AssertionError("UserManager.java.patch missing b/ header")
    if "public boolean isSystemUser()" not in patch_text:
        raise AssertionError("UserManager.java.patch missing isSystemUser context")
    if "mService.isMainUser(" not in patch_text:
        raise AssertionError("UserManager.java.patch must delegate to mService.isMainUser")
    if "UserHandle.USER_SYSTEM" not in patch_text:
        raise AssertionError("UserManager.java.patch must preserve USER_SYSTEM fast path")
    if "rethrowFromSystemServer()" not in patch_text:
        raise AssertionError("UserManager.java.patch must rethrow RemoteException")


def run_case(adapter_src: str, patch_text: str, check_patch: bool = True):
    if check_patch:
        check_patch_text(patch_text)
    with tempfile.TemporaryDirectory(prefix="r4x_test_") as td:
        root = Path(td)
        for rel, content in STUBS.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        uma_path = root / "adapter/user/UserManagerAdapter.java"
        uma_path.parent.mkdir(parents=True, exist_ok=True)
        uma_path.write_text(adapter_src)
        (root / "R4xHarness.java").write_text(HARNESS)

        sources = [str(p) for p in sorted(root.rglob("*.java"))]
        out_dir = root / "out"
        out_dir.mkdir()
        cp = subprocess.run(["javac", "-d", str(out_dir)] + sources,
                            capture_output=True, text=True)
        if cp.returncode != 0:
            raise RuntimeError(f"javac failed:\n{cp.stdout}\n{cp.stderr}")
        rp = subprocess.run(["java", "-cp", str(out_dir), "R4xHarness"],
                            capture_output=True, text=True)
        if rp.returncode != 0:
            raise AssertionError(f"harness failed:\n{rp.stdout}\n{rp.stderr}")
        return rp.stdout.strip()


MUTANTS = [
    (
        "R4X_M1_isMainUser_always_false",
        "adapter",
        "public boolean isMainUser(int userId) { return isSingleUser(userId); }",
        "public boolean isMainUser(int userId) { return false; }",
    ),
    (
        "R4X_M2_isMainUser_allows_foreign_user",
        "adapter",
        "public boolean isMainUser(int userId) { return isSingleUser(userId); }",
        "public boolean isMainUser(int userId) { return true; }",
    ),
    (
        "R4X_M3_getUserInfo_returns_null",
        "adapter",
        "return isSingleUser(userId) ? makePrimaryUserInfo(userId) : null;",
        "return null;",
    ),
    (
        "R4X_M4_getMainUserId_hardcoded_zero",
        "adapter",
        "public int getMainUserId() { return currentUserId(); }",
        "public int getMainUserId() { return 0; }",
    ),
    (
        "R4X_M5_getUserHandle_hardcoded_zero",
        "adapter",
        "return (serialNumber == 0 || serialNumber == currentUserId())\n                ? currentUserId() : android.os.UserHandle.USER_NULL;",
        "return 0;",
    ),
    (
        "R4X_M6_usermgr_patch_drops_isMainUser_delegation",
        "patch",
        "mService.isMainUser(",
        "false && (",
    ),
]


def main():
    adapter_src = USER_ADAPTER.read_text()
    patch_exists = USER_PATCH.is_file()
    patch_text = USER_PATCH.read_text() if patch_exists else ""
    if not patch_exists:
        print(f"ERROR: missing {USER_PATCH}", file=sys.stderr)
        return 1

    # Also verify live AOSP checkout if AOSP_ROOT is configured
    aosp_root = os.environ.get("AOSP_ROOT")
    if aosp_root:
        live_um = Path(aosp_root) / "frameworks/base/core/java/android/os/UserManager.java"
        if live_um.is_file():
            txt = live_um.read_text()
            if "mService.isMainUser(" not in txt:
                raise AssertionError(f"AOSP_ROOT {live_um} missing isMainUser delegation in isSystemUser()")

    out = run_case(adapter_src, patch_text, check_patch=True)
    print(f"[PASS] baseline: {out}")

    killed = 0
    for name, target, old, new in MUTANTS:
        if target == "adapter":
            if old not in adapter_src:
                raise RuntimeError(f"Mutant anchor missing in adapter for {name}: {old!r}")
            m_adapter = adapter_src.replace(old, new, 1)
            m_patch = patch_text
        else:
            if old not in patch_text:
                raise RuntimeError(f"Mutant anchor missing in patch for {name}: {old!r}")
            m_adapter = adapter_src
            m_patch = patch_text.replace(old, new, 1)
        try:
            run_case(m_adapter, m_patch, check_patch=True)
        except (AssertionError, RuntimeError):
            print(f"[KILLED] {name}")
            killed += 1
        else:
            print(f"[SURVIVED] {name}", file=sys.stderr)
            return 1

    print(f"R4X_HOST_TEST_PASS mutants_killed={killed}/{len(MUTANTS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
