/*
 * ShortcutLogic.java
 *
 * The "shortcut" service (IShortcutService) as AOSP 17 ShortcutService answers
 * an app (publisher) caller, served in the app process (S4).  No Android
 * types: a shortcut is an Item (the adapter wraps android.content.pm
 * .ShortcutInfo, the host test a plain object) and the platform side is Host,
 * so tool/tests/host_shortcut_test.py drives every branch.
 *
 * Source: frameworks/base android-17.0.0_r1,
 *   services/core/java/com/android/server/pm/ShortcutService.java    (SS)
 *   services/core/java/com/android/server/pm/ShortcutPackage.java    (SP)
 *   services/core/java/com/android/server/pm/ShortcutUser.java       (SU)
 *   services/core/java/com/android/server/pm/ShortcutBitmapSaver.java
 *   services/core/java/com/android/server/pm/ShortcutRequestPinProcessor.java (SRPP)
 *   core/java/android/content/pm/ShortcutInfo.java                   (flags, predicates)
 * Method bodies follow the AOSP methods of the same name; each one names its
 * source method.  This process is one package, so AOSP's per-user
 * ShortcutUser / ShortcutPackage state for the caller is this object, and the
 * per-user shortcuts.xml + base state (shortcut_service.xml last_reset_time)
 * is one store file in the app's private data dir (see load / save).
 *
 * The app's processes share that file, as they share the one ShortcutService:
 * every call that reads or writes it holds an app-wide FileChannel lock
 * (Host.lockStore), re-reads the store when another process saved a newer
 * generation, and saves the next generation through a per-process temporary
 * file and an atomic rename -- so shortcuts, the call counter and the icon
 * files are the same for all of them (beginCall / ensureLoaded / save).  A
 * store carries a random id from its creation, so a store re-created after
 * the app's data was cleared is told apart from the one a process still holds
 * even when its generation has come back to the same number.  The lock is
 * waited for at most STORE_LOCK_WAIT_MS (tryLockStoreFile): OH freezes
 * background processes, and a frozen holder must not stall this caller -- often
 * the main thread -- into an ANR; without the lock the call does not write.
 *
 * What exists in system_server only and cannot be reached from here:
 *  - launchers: there is no Android launcher (the home screen is the OH
 *    launcher), so FLAG_PINNED / FLAG_CACHED_* are never set by anyone, no
 *    LauncherApps callback has a listener, and the pin request flow ends at
 *    SRPP's "no default launcher" answer -- [PARTIAL] once at first use;
 *  - UsageStats: reportShortcutUsed is accepted as AOSP accepts it, the
 *    usage event has no receiver -- [PARTIAL] once;
 *  - share targets of other packages / backup / restore / throttling reset:
 *    the AOSP permission checks run first; an app caller fails them exactly
 *    as on a device (SecurityException).  Past a check that an app cannot
 *    pass, other packages' state is in other processes: UnsupportedOperation.
 */
package adapter.shortcut;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.RandomAccessFile;
import java.io.Writer;
import java.nio.channels.ClosedByInterruptException;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

public final class ShortcutLogic {

    /** One shortcut: the ShortcutInfo methods ShortcutService / ShortcutPackage use. */
    public interface Item {
        String getId();
        String getPackage();
        int getUserId();
        /** ComponentName.flattenToString() of the target activity, or null. */
        String getActivity();
        void setActivity(String flattenedOrNull);
        int getFlags();
        void replaceFlags(int flags);
        int getRank();
        void setRank(int rank);
        void clearImplicitRankAndRankChangedFlag();
        void setImplicitRank(int rank);
        int getImplicitRank();
        void setRankChanged();
        boolean isRankChanged();
        long getLastChangedTimestamp();
        void setTimestamp(long value);
        int getDisabledReason();
        void setDisabledReason(int reason);
        void setDisabledMessage(String message);
        void setDisabledMessageResId(int resId);
        int getExcludedFromSurfaces();
        boolean hasStringResources();
        /** android.graphics.drawable.Icon.getType() of the attached Icon, or -1 when there is none. */
        int getIconType();
        /** Icon.getResPackage() of a TYPE_RESOURCE icon. */
        String getIconResPackage();
        /** setIconResourceId(icon.getResId()). */
        void adoptIconResource();
        /** setIconUri(icon.getUriString()). */
        void adoptIconUri();
        /** ShortcutInfo.clearIcon(): drop the Icon object. */
        void clearIcon();
        /** The field part of ShortcutBitmapSaver.removeIcon: res id / res name / bitmap path / uri cleared. */
        void clearIconFields();
        String getBitmapPath();
        void setBitmapPath(String path);
        /** ShortcutInfo.enforceMandatoryFields(forPinned). */
        void enforceMandatoryFields(boolean forPinned);
        /** ShortcutInfo.validateIcon(getIcon()). */
        void validateIcon();
        /** ShortcutInfo.copyNonNullFieldsFrom(source). */
        void copyNonNullFieldsFrom(Item source);
        /** ShortcutInfo.clone(cloneFlags). */
        Item clone(int cloneFlags);
    }

    public interface Host {
        int callingUid();
        String ownPackage();
        /** IPackageManager.getPackageUid(packageName, PACKAGE_MATCH_FLAGS, userId); -1 when not installed. */
        int packageUid(String packageName, int userId);
        /** ApplicationInfo.isInstantApp() of the package. */
        boolean isInstantApp(String packageName);
        /** UserManagerInternal.isUserUnlockingOrUnlocked(userId). */
        boolean isUserUnlocked(int userId);
        /** Context.checkPermission(permission, callingPid, callingUid) == GRANTED. */
        boolean hasPermission(String permission);
        /** Context.enforceCallingPermission(permission, message): SecurityException when not held. */
        void enforceCallingPermission(String permission, String message);
        /** Package of R.string.config_chooserActivity, or null. */
        String chooserActivityPackage();
        /** SS.injectGetHomeRoleHolderAsUser: the HOME role holder, null when there is none. */
        String homeRoleHolder(int userId);
        /** SS.injectGetPinConfirmationActivity (flattened), null when the launcher has none. */
        String pinConfirmationActivity(String launcherPackage, int requestType);
        /** SS.areShortcutsSupportedOnHomeScreen. */
        boolean areShortcutsSupportedOnHomeScreen(int userId);
        /** SS.isPackageAppLockEnabled. */
        boolean isPackageAppLockEnabled(String packageName);
        /** SS.injectGetDefaultMainActivity (flattened), or null. */
        String defaultMainActivity(String packageName);
        /** SS.injectIsMainActivity for a real (non-dummy) component. */
        boolean isMainActivity(String flattenedComponent);
        /** SS.injectIsActivityEnabledAndExported. */
        boolean isActivityEnabledAndExported(String flattenedComponent);
        /** {PackageInfo.getLongVersionCode(), PackageInfo.lastUpdateTime}, or null. */
        long[] packageVersion(String packageName);
        /** ShortcutParser.parseShortcuts: manifest shortcuts of the main activities, null when none. */
        List<Item> parseManifestShortcuts(String packageName, int userId, int maxShortcutsPerActivity);
        boolean isLowRamDevice();
        /** SS.injectDipToPixel. */
        int dipToPixel(int dip);
        /** Settings.Global.SHORTCUT_MANAGER_CONSTANTS, null when unset. */
        String managerConstants();
        /** SS.injectGetLocaleTagsForUser (LocaleList.getDefault() of system_server = the system locales). */
        String systemLocaleTags();
        /** AdaptiveIconDrawable.getExtraInsetFraction(). */
        float adaptiveIconExtraInsetFraction();
        long currentTimeMillis();
        long elapsedRealtime();
        /**
         * ActivityThread.ActivityClientRecord.getLifecycleState() of every Activity record of this process
         * (ActivityLifecycleItem.PRE_ON_CREATE .. ON_RESTART).  The record exists from before onCreate.
         */
        int[] activityLifecycleStates();
        /** ActivityThread.mNumLaunchingActivities: LaunchActivityItem transactions scheduled and not yet executed. */
        int launchingActivities();
        /** SS.getUidLastForegroundElapsedTimeLocked: last switch to foreground (elapsedRealtime), 0 when never. */
        long uidLastForegroundElapsedTime();
        /** SS.fixUpShortcutResourceNamesAndValues. */
        void fixUpShortcutResourceNamesAndValues(Item si);
        /** ShortcutInfo.lookupAndFillInResourceIds(publisher resources). */
        void lookupAndFillInResourceIds(Item si);
        /** ShortcutInfo.resolveResourceStrings(publisher resources). */
        void resolveResourceStrings(Item si);
        /** SS.validateIconURI (UriGrantsManagerInternal.checkGrantUriPermission). */
        void validateIconUri(Item si);
        /** ShortcutBitmapSaver.saveBitmapLocked first half: shrink + compress; null when it failed. */
        byte[] compressIcon(Item si, int maxDimension, String format, int quality);
        /** ShortcutBitmapSaver.processPendingItems: write the file, absolute path or null when it failed. */
        String writeIconFile(byte[] bytes);
        /** SP.cleanupDanglingBitmapFiles: delete bitmap files not in {@code used}. */
        void cleanupDanglingBitmaps(Set<String> used);
        /** Persisted form of one shortcut (the fields ShortcutPackage.saveShortcut writes). */
        String encode(Item si);
        /** ShortcutPackage.parseShortcut; throws on a malformed entry. */
        Item decode(String encoded, String packageName, int userId);
        /** The store file in the app's private data dir, or null when there is no data dir. */
        File storeFile();
        /**
         * Take the lock shared by all processes of this app on the store (a FileChannel lock), blocking until it is
         * free; null when it cannot be taken.
         */
        Object lockStore();
        void unlockStore(Object token);
        /** android.os.Process.myPid(): names this process's temporary store file. */
        int myPid();
        /** fsync the store directory after the rename (best effort). */
        void syncDirectory(File dir);
        /** Lift the caller's disk I/O policy for the store access (AOSP does it in system_server). */
        Object allowDiskIo();
        void restoreDiskIo(Object token);
        void logInfo(String message);
        void logWarn(String message);
        void logError(String message, Throwable t);
        void logPartial(String message);
    }

    // ---- ShortcutInfo constants (core/java/android/content/pm/ShortcutInfo.java) ----
    public static final int FLAG_DYNAMIC = 1 << 0;
    public static final int FLAG_PINNED = 1 << 1;
    public static final int FLAG_HAS_ICON_RES = 1 << 2;
    public static final int FLAG_HAS_ICON_FILE = 1 << 3;
    public static final int FLAG_KEY_FIELDS_ONLY = 1 << 4;
    public static final int FLAG_MANIFEST = 1 << 5;
    public static final int FLAG_DISABLED = 1 << 6;
    public static final int FLAG_STRINGS_RESOLVED = 1 << 7;
    public static final int FLAG_IMMUTABLE = 1 << 8;
    public static final int FLAG_ADAPTIVE_BITMAP = 1 << 9;
    public static final int FLAG_RETURNED_BY_SERVICE = 1 << 10;
    public static final int FLAG_ICON_FILE_PENDING_SAVE = 1 << 11;
    public static final int FLAG_SHADOW = 1 << 12;
    public static final int FLAG_LONG_LIVED = 1 << 13;
    public static final int FLAG_CACHED_NOTIFICATIONS = 1 << 14;
    public static final int FLAG_HAS_ICON_URI = 1 << 15;
    public static final int FLAG_CACHED_PEOPLE_TILE = 1 << 29;
    public static final int FLAG_CACHED_BUBBLES = 1 << 30;
    public static final int FLAG_CACHED_ALL = FLAG_CACHED_NOTIFICATIONS | FLAG_CACHED_BUBBLES | FLAG_CACHED_PEOPLE_TILE;

    public static final int CLONE_REMOVE_ICON = 1 << 0;
    public static final int CLONE_REMOVE_INTENT = 1 << 1;
    public static final int CLONE_REMOVE_NON_KEY_INFO = 1 << 2;
    public static final int CLONE_REMOVE_RES_NAMES = 1 << 3;
    public static final int CLONE_REMOVE_FOR_CREATOR = CLONE_REMOVE_ICON | CLONE_REMOVE_RES_NAMES;

    public static final int RANK_NOT_SET = Integer.MAX_VALUE;
    public static final int DISABLED_REASON_NOT_DISABLED = 0;
    public static final int DISABLED_REASON_BY_APP = 1;
    public static final int DISABLED_REASON_APP_CHANGED = 2;
    public static final int DISABLED_REASON_RESTORE_ISSUE_START = 100;
    public static final int SURFACE_LAUNCHER = 1 << 0;

    // ShortcutManager.FLAG_MATCH_*
    public static final int FLAG_MATCH_MANIFEST = 1 << 0;
    public static final int FLAG_MATCH_DYNAMIC = 1 << 1;
    public static final int FLAG_MATCH_PINNED = 1 << 2;
    public static final int FLAG_MATCH_CACHED = 1 << 3;

    // LauncherApps.PinItemRequest
    public static final int REQUEST_TYPE_SHORTCUT = 1;
    public static final int REQUEST_TYPE_APPWIDGET = 2;

    // android.graphics.drawable.Icon
    public static final int TYPE_BITMAP = 1;
    public static final int TYPE_RESOURCE = 2;
    public static final int TYPE_URI = 4;
    public static final int TYPE_ADAPTIVE_BITMAP = 5;
    public static final int TYPE_URI_ADAPTIVE_BITMAP = 6;

    // ShortcutService defaults and keys
    public static final long DEFAULT_RESET_INTERVAL_SEC = 24 * 60 * 60;
    public static final int DEFAULT_MAX_UPDATES_PER_INTERVAL = 10;
    public static final int DEFAULT_MAX_SHORTCUTS_PER_ACTIVITY = 15;
    public static final int DEFAULT_MAX_SHORTCUTS_PER_APP = 100;
    public static final int DEFAULT_MAX_ICON_DIMENSION_DP = 96;
    public static final int DEFAULT_MAX_ICON_DIMENSION_LOWRAM_DP = 48;
    public static final String DEFAULT_ICON_PERSIST_FORMAT = "PNG";
    public static final int DEFAULT_ICON_PERSIST_QUALITY = 100;
    public static final int DEFAULT_SAVE_DELAY_MS = 3000;
    static final String DUMMY_MAIN_ACTIVITY = "android.__dummy__";

    static final int OPERATION_SET = 0;
    static final int OPERATION_ADD = 1;
    static final int OPERATION_UPDATE = 2;

    public static final String UNLIMITED_SHORTCUTS_API_CALLS = "android.permission.UNLIMITED_SHORTCUTS_API_CALLS";
    public static final String ACCESS_SHORTCUTS = "android.permission.ACCESS_SHORTCUTS";
    public static final String MANAGE_APP_PREDICTIONS = "android.permission.MANAGE_APP_PREDICTIONS";
    public static final String RESET_SHORTCUT_MANAGER_THROTTLING = "android.permission.RESET_SHORTCUT_MANAGER_THROTTLING";

    private static final int PER_USER_RANGE = 100000;   // UserHandle.PER_USER_RANGE
    private static final int SYSTEM_UID = 1000;
    private static final int SHELL_UID = 2000;
    private static final int ROOT_UID = 0;

    static final String STORE_HEADER = "shortcut-store v1";
    static final String STORE_TMP_PREFIX = ".tmp-";
    static final long GENERATION_UNREADABLE = Long.MIN_VALUE;
    /** Longest wait for the app-wide store lock (tryLockStoreFile), well under the 5 s input-dispatch ANR. */
    static final long STORE_LOCK_WAIT_MS = 1500;
    /** Sleep between two tryLock attempts. */
    static final long STORE_LOCK_RETRY_MS = 20;
    /** Canonical paths of the store lock files this process holds or is taking (in-process mutex, tryLockStoreFile). */
    private static final Set<String> HELD_LOCK_FILES = new HashSet<>();
    /** Channels whose tryLock met OverlappingFileLockException, kept open: see tryLockStoreFile. */
    private static final Map<String, RandomAccessFile> PARKED_LOCK_CHANNELS = new HashMap<>();

    // android.app.servertransaction.ActivityLifecycleItem
    static final int PRE_ON_CREATE = 0;
    static final int ON_CREATE = 1;
    static final int ON_START = 2;
    static final int ON_RESUME = 3;
    static final int ON_PAUSE = 4;
    static final int ON_STOP = 5;
    static final int ON_DESTROY = 6;
    static final int ON_RESTART = 7;

    private final Host host;
    private final Object lock = new Object();
    private final Set<String> said = new HashSet<>();

    // ---- configuration (SS.updateConfigurationLocked) ----
    final int saveDelayMillis;
    final long resetInterval;
    final int maxUpdatesPerInterval;
    final int maxShortcuts;
    final int maxShortcutsPerApp;
    final int maxIconDimension;
    final String iconPersistFormat;
    final int iconPersistQuality;

    // ---- persisted state ----
    /** SP.mShortcuts (an ArrayMap keyed on ID; see ordered()). */
    private final LinkedHashMap<String, Item> shortcuts = new LinkedHashMap<>();
    private int apiCallCount;               // SP.mApiCallCount
    private long lastResetTime;             // SP.mLastResetTime
    private long rawLastResetTime;          // SS.mRawLastResetTime (base state)
    private String knownLocales;            // SU.mKnownLocales
    private long versionCode = -1;          // ShortcutPackageInfo.mVersionCode (VERSION_CODE_UNKNOWN)
    private long lastUpdateTime;            // ShortcutPackageInfo.mLastUpdateTime
    // ---- in memory only, as in AOSP ----
    private long lastKnownForegroundElapsedTime;   // SP.mLastKnownForegroundElapsedTime
    private long lastReportedTime;                 // SP.mLastReportedTime

    private boolean loaded;
    private boolean dirty;
    private File storeFile;
    /** Generation of the store content this process holds; every save stores the next one. -1: no store. */
    private long generation = -1;
    /** Random id of the store this process holds, written when a store is created; null: no store or none yet. */
    private String storeId;
    /** The current call holds the cross-process store lock. */
    private boolean holdsStoreLock;

    public ShortcutLogic(Host host) {
        this.host = host;
        // SS.updateConfigurationLocked over KeyValueListParser semantics: a malformed pair drops all
        // values (setString clears), a malformed number falls back to the default of that key.
        Map<String, String> kv = parseConstants(host.managerConstants());
        saveDelayMillis = Math.max(0, (int) getLong(kv, "save_delay_ms", DEFAULT_SAVE_DELAY_MS));
        resetInterval = Math.max(1, getLong(kv, "reset_interval_sec", DEFAULT_RESET_INTERVAL_SEC) * 1000L);
        maxUpdatesPerInterval = Math.max(0, (int) getLong(kv, "max_updates_per_interval", DEFAULT_MAX_UPDATES_PER_INTERVAL));
        maxShortcuts = Math.max(0, (int) getLong(kv, "max_shortcuts", DEFAULT_MAX_SHORTCUTS_PER_ACTIVITY));
        maxShortcutsPerApp = Math.max(0, (int) getLong(kv, "max_shortcuts_per_app", DEFAULT_MAX_SHORTCUTS_PER_APP));
        final int iconDimensionDp = Math.max(1, host.isLowRamDevice()
                ? (int) getLong(kv, "max_icon_dimension_dp_lowram", DEFAULT_MAX_ICON_DIMENSION_LOWRAM_DP)
                : (int) getLong(kv, "max_icon_dimension_dp", DEFAULT_MAX_ICON_DIMENSION_DP));
        maxIconDimension = host.dipToPixel(iconDimensionDp);
        String fmt = kv.get("icon_format");
        iconPersistFormat = fmt != null ? fmt : DEFAULT_ICON_PERSIST_FORMAT;
        iconPersistQuality = (int) getLong(kv, "icon_quality", DEFAULT_ICON_PERSIST_QUALITY);
        partialOnce("launcher", "shortcuts are kept for the app but no launcher shows them:"
                + " the home screen is the OH launcher, not an Android one");
    }

    // =====================================================================
    // APIs (SS, "=== APIs ===")
    // =====================================================================

    /** SS.setDynamicShortcuts */
    public boolean setDynamicShortcuts(String packageName, List<Item> newShortcuts, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                if (host.isPackageAppLockEnabled(packageName)) {
                    return false;
                }
                final boolean unlimited = host.hasPermission(UNLIMITED_SHORTCUTS_API_CALLS);
                verifyShortcutInfoPackages(packageName, newShortcuts);
                final int size = newShortcuts.size();
                throwIfUserLocked(userId);
                publisher(packageName, userId);

                ensureImmutableShortcutsNotIncluded(newShortcuts, true);
                ensureNoBitmapIconIfShortcutIsLongLived(newShortcuts);
                fillInDefaultActivity(newShortcuts);
                enforceShortcutCountsBeforeOperation(newShortcuts, OPERATION_SET);

                if (!tryApiCall(unlimited)) {
                    return false;
                }
                clearAllImplicitRanks();
                assignImplicitRanks(newShortcuts);
                for (int i = 0; i < size; i++) {
                    fixUpIncomingShortcutInfo(newShortcuts.get(i), false, false);
                }
                deleteAllDynamicShortcuts();
                for (int i = 0; i < size; i++) {
                    addOrReplaceDynamicShortcut(newShortcuts.get(i));
                }
                adjustRanks();
                dirty = true;
                return true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.updateShortcuts */
    public boolean updateShortcuts(String packageName, List<Item> newShortcuts, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                final boolean unlimited = host.hasPermission(UNLIMITED_SHORTCUTS_API_CALLS);
                verifyShortcutInfoPackages(packageName, newShortcuts);
                final int size = newShortcuts.size();
                throwIfUserLocked(userId);
                publisher(packageName, userId);

                ensureImmutableShortcutsNotIncluded(newShortcuts, true);
                ensureNoBitmapIconIfShortcutIsLongLived(newShortcuts);
                ensureAllShortcutsVisibleToLauncher(newShortcuts);
                // For update, the default activity is not filled in: null means "don't update".
                enforceShortcutCountsBeforeOperation(newShortcuts, OPERATION_UPDATE);

                if (!tryApiCall(unlimited)) {
                    return false;
                }
                clearAllImplicitRanks();
                assignImplicitRanks(newShortcuts);
                for (int i = 0; i < size; i++) {
                    final Item source = newShortcuts.get(i);
                    fixUpIncomingShortcutInfo(source, true, false);
                    final Item target = shortcuts.get(source.getId());
                    // Invisible shortcuts can't be updated.
                    if (target == null || !isVisibleToPublisher(target)) {
                        continue;
                    }
                    if (isEnabled(target) != isEnabled(source)) {
                        host.logWarn("ShortcutInfo.enabled cannot be changed with updateShortcuts()");
                    }
                    if (isLongLived(target) != isLongLived(source)) {
                        host.logWarn("ShortcutInfo.longLived cannot be changed with updateShortcuts()");
                    }
                    if (source.getRank() != RANK_NOT_SET) {
                        target.setRankChanged();
                        target.setImplicitRank(source.getImplicitRank());
                    }
                    final boolean replacingIcon = source.getIconType() >= 0;
                    if (replacingIcon) {
                        removeIcon(target);
                    }
                    // copyNonNullFieldsFrom() does the "updatable with?" check too.
                    target.copyNonNullFieldsFrom(source);
                    target.setTimestamp(host.currentTimeMillis());
                    if (replacingIcon) {
                        saveIconAndFixUpShortcut(target);
                    }
                    if (replacingIcon || source.hasStringResources()) {
                        host.fixUpShortcutResourceNamesAndValues(target);
                    }
                }
                adjustRanks();
                dirty = true;
                return true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.addDynamicShortcuts */
    public boolean addDynamicShortcuts(String packageName, List<Item> newShortcuts, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                if (host.isPackageAppLockEnabled(packageName)) {
                    return false;
                }
                final boolean unlimited = host.hasPermission(UNLIMITED_SHORTCUTS_API_CALLS);
                verifyShortcutInfoPackages(packageName, newShortcuts);
                final int size = newShortcuts.size();
                throwIfUserLocked(userId);
                publisher(packageName, userId);

                ensureImmutableShortcutsNotIncluded(newShortcuts, true);
                ensureNoBitmapIconIfShortcutIsLongLived(newShortcuts);
                fillInDefaultActivity(newShortcuts);
                enforceShortcutCountsBeforeOperation(newShortcuts, OPERATION_ADD);
                clearAllImplicitRanks();
                assignImplicitRanks(newShortcuts);

                if (!tryApiCall(unlimited)) {
                    return false;
                }
                for (int i = 0; i < size; i++) {
                    final Item newShortcut = newShortcuts.get(i);
                    fixUpIncomingShortcutInfo(newShortcut, false, false);
                    newShortcut.setRankChanged();
                    addOrReplaceDynamicShortcut(newShortcut);
                }
                adjustRanks();
                dirty = true;
                return true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.pushDynamicShortcut */
    public void pushDynamicShortcut(String packageName, Item shortcut, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                verifyShortcutInfoPackage(packageName, shortcut);
                if (host.isPackageAppLockEnabled(packageName)) {
                    return;
                }
                final List<Item> changedShortcuts = new ArrayList<>();
                throwIfUserLocked(userId);
                publisher(packageName, userId);

                ensureNotImmutable(shortcut.getId(), true);
                fillInDefaultActivity(Collections.singletonList(shortcut));
                if (shortcut.getRank() == RANK_NOT_SET) {
                    shortcut.setRank(0);
                }
                clearAllImplicitRanks();
                shortcut.setImplicitRank(0);
                fixUpIncomingShortcutInfo(shortcut, false, false);
                shortcut.setRankChanged();

                final boolean deleted = pushDynamicShortcutInner(shortcut, changedShortcuts);
                if (deleted && changedShortcuts.isEmpty()) {
                    return;  // Failed to push.
                }
                adjustRanks();
                dirty = true;
                reportShortcutUsedInner(shortcut.getId());
            } finally {
                endCall(storeLock);
            }
        }
    }

    /**
     * SS.requestPinShortcut.  With no default launcher (see getRequestPinConfirmationActivity) this
     * answers false, as AOSP does, after AOSP's argument / caller checks.  From a process that is not
     * foreground it answers false as well, where AOSP throws for a background uid ([PARTIAL], requestPinItem).
     */
    public boolean requestPinShortcut(String packageName, Item shortcut, int userId) {
        Objects.requireNonNull(shortcut);
        checkArgument(isEnabled(shortcut), "Shortcut must be enabled");
        checkArgument((shortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) == 0,
                "Shortcut excluded from launcher cannot be pinned");
        return requestPinItem(packageName, userId, shortcut);
    }

    /**
     * SS.createShortcutResultIntent.  Returns normally where AOSP returns a null Intent: the
     * default launcher is not found (SRPP.createShortcutResultIntent).
     */
    public void createShortcutResultIntent(String packageName, Item shortcut, int userId) {
        Objects.requireNonNull(shortcut);
        checkArgument(isEnabled(shortcut), "Shortcut must be enabled");
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                verifyShortcutInfoPackage(packageName, shortcut);
                throwIfUserLocked(userId);
                // SRPP.createShortcutResultIntent
                final int launcherUserId = userId;   // getParentOrSelfUserId: no profiles here
                final String defaultLauncher = getDefaultLauncher(launcherUserId);
                if (defaultLauncher == null) {
                    host.logError("Default launcher not found.", null);
                    return;
                }
                throwIfUserLocked(launcherUserId);
                throw unsupported("createShortcutResultIntent",
                        "a PinItemRequest for launcher " + defaultLauncher + " cannot be created in the app process");
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.disableShortcuts */
    public void disableShortcuts(String packageName, List<String> shortcutIds, CharSequence disabledMessage,
            int disabledMessageResId, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                Objects.requireNonNull(shortcutIds, "shortcutIds must be provided");
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                ensureImmutableShortcutsNotIncludedWithIds(shortcutIds, true);
                final String disabledMessageString = (disabledMessage == null) ? null : disabledMessage.toString();
                for (int i = shortcutIds.size() - 1; i >= 0; i--) {
                    final String id = checkStringNotEmpty(shortcutIds.get(i));
                    if (!isShortcutExistsAndVisibleToPublisher(id)) {
                        continue;
                    }
                    disableWithId(id, disabledMessageString, disabledMessageResId, false, true,
                            DISABLED_REASON_BY_APP);
                }
                adjustRanks();
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.enableShortcuts */
    public void enableShortcuts(String packageName, List<String> shortcutIds, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                Objects.requireNonNull(shortcutIds, "shortcutIds must be provided");
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                ensureImmutableShortcutsNotIncludedWithIds(shortcutIds, true);
                for (int i = shortcutIds.size() - 1; i >= 0; i--) {
                    final String id = checkStringNotEmpty(shortcutIds.get(i));
                    if (!isShortcutExistsAndVisibleToPublisher(id)) {
                        continue;
                    }
                    enableWithId(id);
                }
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.removeDynamicShortcuts */
    public void removeDynamicShortcuts(String packageName, List<String> shortcutIds, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                Objects.requireNonNull(shortcutIds, "shortcutIds must be provided");
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                ensureImmutableShortcutsNotIncludedWithIds(shortcutIds, true);
                for (int i = shortcutIds.size() - 1; i >= 0; i--) {
                    final String id = checkStringNotEmpty(shortcutIds.get(i));
                    if (!isShortcutExistsAndVisibleToPublisher(id)) {
                        continue;
                    }
                    deleteDynamicWithId(id, true);
                }
                adjustRanks();
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.removeAllDynamicShortcuts */
    public void removeAllDynamicShortcuts(String packageName, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                deleteAllDynamicShortcuts();
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.removeLongLivedShortcuts */
    public void removeLongLivedShortcuts(String packageName, List<String> shortcutIds, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                Objects.requireNonNull(shortcutIds, "shortcutIds must be provided");
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                ensureImmutableShortcutsNotIncludedWithIds(shortcutIds, true);
                for (int i = shortcutIds.size() - 1; i >= 0; i--) {
                    final String id = checkStringNotEmpty(shortcutIds.get(i));
                    if (!isShortcutExistsAndVisibleToPublisher(id)) {
                        continue;
                    }
                    deleteLongLivedWithId(id, true);
                }
                adjustRanks();
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.getShortcuts: visible shortcuts whose flags match, cloned with CLONE_REMOVE_FOR_CREATOR. */
    public List<Item> getShortcuts(String packageName, int matchFlags, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                throwIfUserLocked(userId);
                final boolean matchDynamic = (matchFlags & FLAG_MATCH_DYNAMIC) != 0;
                final boolean matchPinned = (matchFlags & FLAG_MATCH_PINNED) != 0;
                final boolean matchManifest = (matchFlags & FLAG_MATCH_MANIFEST) != 0;
                final boolean matchCached = (matchFlags & FLAG_MATCH_CACHED) != 0;
                final int shortcutFlags = (matchDynamic ? FLAG_DYNAMIC : 0)
                        | (matchPinned ? FLAG_PINNED : 0)
                        | (matchManifest ? FLAG_MANIFEST : 0)
                        | (matchCached ? FLAG_CACHED_ALL : 0);
                // getShortcutsWithQueryLocked
                publisher(packageName, userId);
                final List<Item> ret = new ArrayList<>();
                for (Item si : ordered()) {
                    // SP.filter for the publisher (callingLauncher == null: pinned by caller)
                    final Item clone = si.clone(CLONE_REMOVE_FOR_CREATOR);
                    if (host.isPackageAppLockEnabled(si.getPackage())) {
                        continue;
                    }
                    if (isVisibleToPublisher(clone) && (clone.getFlags() & shortcutFlags) != 0) {
                        ret.add(clone);
                    }
                }
                for (int i = ret.size() - 1; i >= 0; i--) {
                    addFlags(ret.get(i), FLAG_RETURNED_BY_SERVICE);   // setReturnedByServer
                }
                return ret;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.getShareTargets (always throws here: SecurityException for an app, see the class comment). */
    public void getShareTargets(String packageName, Object filter, int userId) {
        checkStringNotEmpty(packageName, "packageName");
        Objects.requireNonNull(filter, "intentFilter");
        if (!isCallerChooserActivity()) {
            verifyCaller(packageName, userId);
        }
        enforceCallingOrSelfPermission(MANAGE_APP_PREDICTIONS, "getShareTargets");
        throw unsupported("getShareTargets",
                "share targets of every package of the user live in their own processes");
    }

    /** SS.hasShareTargets (always throws here). */
    public boolean hasShareTargets(String packageName, String packageToCheck, int userId) {
        verifyCaller(packageName, userId);
        enforceCallingOrSelfPermission(MANAGE_APP_PREDICTIONS, "hasShareTargets");
        throw unsupported("hasShareTargets", "<share-target> entries of the manifest are not kept here");
    }

    /** SS.getMaxShortcutCountPerActivity */
    public int getMaxShortcutCountPerActivity(String packageName, int userId) {
        verifyCaller(packageName, userId);
        return maxShortcuts;
    }

    /** SS.getRemainingCallCount */
    public int getRemainingCallCount(String packageName, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                if (host.isPackageAppLockEnabled(packageName)) {
                    return 0;
                }
                final boolean unlimited = host.hasPermission(UNLIMITED_SHORTCUTS_API_CALLS);
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                return maxUpdatesPerInterval - getApiCallCount(unlimited);
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.getRateLimitResetTime */
    public long getRateLimitResetTime(String packageName, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                throwIfUserLocked(userId);
                ensureLoaded();
                return getNextResetTime();
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.getIconMaxDimensions */
    public int getIconMaxDimensions(String packageName, int userId) {
        verifyCaller(packageName, userId);
        return maxIconDimension;
    }

    /** SS.reportShortcutUsed */
    public void reportShortcutUsed(String packageName, String shortcutId, int userId) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(packageName, userId);
                Objects.requireNonNull(shortcutId);
                throwIfUserLocked(userId);
                publisher(packageName, userId);
                if (shortcuts.get(shortcutId) == null) {
                    host.logWarn(String.format("reportShortcutUsed: package %s doesn't have shortcut %s",
                            packageName, shortcutId));
                    return;
                }
                reportShortcutUsedInner(shortcutId);
            } finally {
                endCall(storeLock);
            }
        }
    }

    /**
     * SS.isRequestPinItemSupported -> SRPP.isRequestPinItemSupported: the default launcher's
     * confirmation activity for the request type, or false.
     */
    public boolean isRequestPinItemSupported(String callingPackageName, int callingUserId, int requestType) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCallerUserId(callingUserId);
                verifyCaller(callingPackageName, callingUserId);
                return !host.isPackageAppLockEnabled(callingPackageName)
                        && getRequestPinConfirmationActivity(callingUserId, requestType) != null;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.resetThrottling: system or shell only. */
    public void resetThrottling() {
        enforceSystemOrShell();
        throw unsupported("resetThrottling", "throttling of every package of the user lives in their own processes");
    }

    /** SS.onApplicationActive (oneway: the adapter swallows the exception as the binder would). */
    public void onApplicationActive(String packageName, int userId) {
        enforceResetThrottlingPermission();
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                if (!host.isUserUnlocked(userId)) {
                    return;   // "This is called by system UI, so no need to throw.  Just ignore."
                }
                ownPackageOnly(packageName, "onApplicationActive");
                ensureLoaded();
                // SP.resetRateLimitingForCommandLineNoSaving, then injectSaveUser
                apiCallCount = 0;
                lastResetTime = 0;
                dirty = true;
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SS.getBackupPayload: system only. */
    public byte[] getBackupPayload(int userId) {
        enforceSystem();
        throw unsupported("getBackupPayload", "the backup of every package of the user is not held here");
    }

    /** SS.applyRestore: system only. */
    public void applyRestore(byte[] payload, int userId) {
        enforceSystem();
        throw unsupported("applyRestore", "the restore of every package of the user is not held here");
    }

    // =====================================================================
    // Caller validation (SS "=== Caller validation ===")
    // =====================================================================

    static int userIdOf(int uid) {
        return uid / PER_USER_RANGE;
    }

    static int appIdOf(int uid) {
        return uid % PER_USER_RANGE;
    }

    private boolean isCallerSystem() {
        return appIdOf(host.callingUid()) == SYSTEM_UID;   // UserHandle.isSameApp(uid, SYSTEM_UID)
    }

    private boolean isCallerShell() {
        final int uid = host.callingUid();
        return uid == SHELL_UID || uid == ROOT_UID;
    }

    private boolean isCallerChooserActivity() {
        final String chooser = host.chooserActivityPackage();
        if (chooser == null) {
            return false;
        }
        return isSameApp(chooser, 0 /* USER_SYSTEM */, host.callingUid());
    }

    private void enforceSystemOrShell() {
        if (!(isCallerSystem() || isCallerShell())) {
            throw new SecurityException("Caller must be system or shell");
        }
    }

    private void enforceSystem() {
        if (!isCallerSystem()) {
            throw new SecurityException("Caller must be system");
        }
    }

    private void enforceResetThrottlingPermission() {
        if (isCallerSystem()) {
            return;
        }
        enforceCallingOrSelfPermission(RESET_SHORTCUT_MANAGER_THROTTLING, null);
    }

    private void enforceCallingOrSelfPermission(String permission, String message) {
        if (isCallerSystem()) {
            return;
        }
        host.enforceCallingPermission(permission, message);
    }

    private void verifyCallerUserId(int userId) {
        if (isCallerSystem()) {
            return;
        }
        if (userIdOf(host.callingUid()) != userId) {
            throw new SecurityException("Invalid userId");
        }
    }

    /** SS.verifyCaller */
    private void verifyCaller(String packageName, int userId) {
        checkStringNotEmpty(packageName, "packageName");
        if (isCallerSystem()) {
            return;
        }
        final int callingUid = host.callingUid();
        if (userIdOf(callingUid) != userId) {
            throw new SecurityException("Invalid userId");
        }
        if (!isSameApp(packageName, userId, callingUid)) {
            throw new SecurityException("Calling package name mismatch");
        }
        checkState(!host.isInstantApp(packageName), "Ephemeral apps can't use ShortcutManager");
    }

    /** PackageManagerInternal.isSameApp(packageName, flags, callingUid, userId). */
    private boolean isSameApp(String packageName, int userId, int callingUid) {
        final int uid = host.packageUid(packageName, userId);
        return uid >= 0 && appIdOf(uid) == appIdOf(callingUid);
    }

    /** SS.verifyShortcutInfoPackage */
    private void verifyShortcutInfoPackage(String callerPackage, Item si) {
        if (si == null) {
            return;
        }
        if (!Objects.equals(callerPackage, si.getPackage())) {
            throw new SecurityException("Shortcut package name mismatch");
        }
        if (userIdOf(host.callingUid()) != si.getUserId()) {
            throw new SecurityException("UserId in shortcut doesn't match the caller");
        }
    }

    private void verifyShortcutInfoPackages(String callerPackage, List<Item> list) {
        final int size = list.size();
        for (int i = 0; i < size; i++) {
            verifyShortcutInfoPackage(callerPackage, list.get(i));
        }
    }

    /** SS.throwIfUserLockedL */
    private void throwIfUserLocked(int userId) {
        if (!host.isUserUnlocked(userId)) {
            throw new IllegalStateException("User (with userId=" + userId + ") is locked or not running");
        }
    }

    // =====================================================================
    // Publisher package (SS.getPackageShortcutsForPublisherLocked, SU.onCalledByPublisher)
    // =====================================================================

    private void publisher(String packageName, int userId) {
        ownPackageOnly(packageName, "shortcuts of " + packageName);
        ensureLoaded();
        detectLocaleChange();
        // The package entry exists by now (getPackageShortcuts created it), so isNewApp is false.
        rescanPackageIfNeeded(packageName, userId, false);
    }

    /** SU.detectLocaleChange */
    private void detectLocaleChange() {
        final String currentLocales = host.systemLocaleTags();
        if (!isEmpty(knownLocales) && knownLocales.equals(currentLocales)) {
            return;
        }
        knownLocales = currentLocales;
        resetRateLimiting();
        // SP.resolveResourceStrings
        final long now = host.currentTimeMillis();
        for (Item si : ordered()) {
            if (!si.hasStringResources()) continue;
            host.resolveResourceStrings(si);
            si.setTimestamp(now);
        }
        dirty = true;
    }

    /** SP.rescanPackageIfNeeded (isNewApp = false on the publisher path). */
    private boolean rescanPackageIfNeeded(String packageName, int userId, boolean forceRescan) {
        final long[] pi = host.packageVersion(packageName);
        if (pi == null) {
            return false;
        }
        if (!forceRescan) {
            if (versionCode == pi[0] && lastUpdateTime == pi[1] && areAllActivitiesStillEnabled()) {
                return false;
            }
        }
        final List<Item> newManifestShortcutList = host.parseManifestShortcuts(packageName, userId, maxShortcuts);
        versionCode = pi[0];
        lastUpdateTime = pi[1];
        // (AOSP re-enables DISABLED_REASON_VERSION_LOWER shortcuts here; that reason only comes from a
        // restore, and nothing is restored into this store -- applyRestore is system only.)

        // For existing shortcuts, update timestamps if they have any resources, and disable the
        // dynamic ones whose target activity is no longer a main activity.
        final long now = host.currentTimeMillis();
        final List<Item> snapshot = ordered();
        for (int i = snapshot.size() - 1; i >= 0; i--) {
            final Item si = snapshot.get(i);
            if (shortcuts.get(si.getId()) != si) continue;
            if (isDynamic(si)) {
                if (si.getActivity() == null) {
                    wtf("null activity detected.");
                } else if (!isMainActivity(si.getActivity())) {
                    host.logWarn(String.format("%s is no longer main activity. Disabling shorcut %s.",
                            packageName, si.getId()));
                    if (disableDynamicWithId(si.getId(), false, DISABLED_REASON_APP_CHANGED) != null) {
                        continue;
                    }
                    // Still pinned, so fall-through and possibly update the resources.
                }
            }
            if (!(hasFlags(si, FLAG_HAS_ICON_RES) || si.hasStringResources())) {
                continue;
            }
            if (!isOriginallyFromManifest(si)) {
                host.lookupAndFillInResourceIds(si);
            }
            si.setTimestamp(now);
        }
        publishManifestShortcuts(newManifestShortcutList);
        if (newManifestShortcutList != null) {
            pushOutExcessShortcuts();
        }
        dirty = true;
        return true;
    }

    /** SP.areAllActivitiesStillEnabled */
    private boolean areAllActivitiesStillEnabled() {
        final List<String> checked = new ArrayList<>(4);
        for (Item si : ordered()) {
            final String activity = si.getActivity();
            if (checked.contains(activity)) {
                continue;
            }
            checked.add(activity);
            if (activity != null && !host.isActivityEnabledAndExported(activity)) {
                return false;
            }
        }
        return true;
    }

    /** SP.publishManifestShortcuts */
    private void publishManifestShortcuts(List<Item> newManifestShortcutList) {
        final List<String> toDisableList = new ArrayList<>(1);
        for (Item si : ordered()) {
            if (isManifestShortcut(si)) {
                toDisableList.add(si.getId());
            }
        }
        if (newManifestShortcutList != null) {
            final int newListSize = newManifestShortcutList.size();
            for (int i = 0; i < newListSize; i++) {
                final Item newShortcut = newManifestShortcutList.get(i);
                final boolean newDisabled = !isEnabled(newShortcut);
                final String id = newShortcut.getId();
                final Item oldShortcut = shortcuts.get(id);
                boolean wasPinned = false;
                if (oldShortcut != null) {
                    if (!isOriginallyFromManifest(oldShortcut)) {
                        host.logError("Shortcut with ID=" + newShortcut.getId()
                                + " exists but is not from AndroidManifest.xml, not updating.", null);
                        continue;
                    }
                    if (isPinned(oldShortcut)) {
                        wasPinned = true;
                        addFlags(newShortcut, FLAG_PINNED);
                    }
                }
                if (newDisabled && !wasPinned) {
                    continue;
                }
                forceReplaceShortcutInner(newShortcut);
                if (!newDisabled && !toDisableList.isEmpty()) {
                    toDisableList.remove(id);
                }
            }
        }
        if (!toDisableList.isEmpty()) {
            for (int i = toDisableList.size() - 1; i >= 0; i--) {
                disableWithId(toDisableList.get(i), null, 0, true, false, DISABLED_REASON_APP_CHANGED);
            }
            removeOrphans();
        }
        adjustRanks();
    }

    /** SP.pushOutExcessShortcuts */
    private void pushOutExcessShortcuts() {
        final Map<String, List<Item>> all = sortShortcutsToActivities();
        for (List<Item> list : all.values()) {
            if (list.size() <= maxShortcuts) {
                continue;
            }
            Collections.sort(list, TYPE_AND_RANK);
            for (int inner = list.size() - 1; inner >= maxShortcuts; inner--) {
                final Item shortcut = list.get(inner);
                if (isManifestShortcut(shortcut)) {
                    wtf("Found manifest shortcuts in excess list.");
                    continue;
                }
                deleteDynamicWithId(shortcut.getId(), true);
            }
        }
    }

    // =====================================================================
    // Throttling (SP.getApiCallCount / tryApiCall, SS.updateTimesLocked)
    // =====================================================================

    /**
     * SS.isUidForegroundLocked: process state <= PROCESS_STATE_BOUND_FOREGROUND_SERVICE.  A process that hosts an
     * Activity being launched or not stopped is PROCESS_STATE_TOP in AMS -- from the launch transaction, through
     * onCreate / onStart (the record is in ActivityThread.mActivities before onCreate runs, state PRE_ON_CREATE),
     * resumed, and paused but visible -- until the Activity stops.  Foreground services are not tracked here:
     * ActivityManagerAdapter.setServiceForeground is a stub (no OH foreground-service state), so a process kept
     * in the foreground only by a service counts as background ([PARTIAL] once).
     */
    private boolean isUidForeground() {
        if (host.launchingActivities() > 0) {
            return true;
        }
        final int[] states = host.activityLifecycleStates();
        if (states != null) {
            for (int st : states) {
                if (st != ON_STOP && st != ON_DESTROY && st >= PRE_ON_CREATE && st <= ON_RESTART) {
                    return true;
                }
            }
        }
        partialOnce("foreground", "foreground for shortcut throttling and pin requests is an Activity of this process"
                + " being launched or not stopped; a foreground service does not count (ActivityManagerAdapter"
                + ".setServiceForeground is a stub: there is no foreground-service state here)");
        return false;
    }

    /**
     * SP.getApiCallCount: the counter is reset when the app is in the foreground now, or has been
     * in the foreground since the last check, or holds UNLIMITED_SHORTCUTS_API_CALLS; and when the
     * base reset time moved past the package's last reset.
     */
    private int getApiCallCount(boolean unlimited) {
        if (isUidForeground()
                || (lastKnownForegroundElapsedTime < host.uidLastForegroundElapsedTime())
                || unlimited) {
            lastKnownForegroundElapsedTime = host.elapsedRealtime();
            resetRateLimiting();
        }
        final long last = getLastResetTime();
        final long now = host.currentTimeMillis();
        if (isClockValid(now) && lastResetTime > now) {
            host.logWarn("Clock rewound");
            lastResetTime = now;
            apiCallCount = 0;
            dirty = true;
            return apiCallCount;
        }
        if (lastResetTime < last) {
            apiCallCount = 0;
            lastResetTime = last;
            dirty = true;
        }
        return apiCallCount;
    }

    /** SP.tryApiCall */
    private boolean tryApiCall(boolean unlimited) {
        if (getApiCallCount(unlimited) >= maxUpdatesPerInterval) {
            return false;
        }
        apiCallCount++;
        dirty = true;
        return true;
    }

    /** SP.resetRateLimiting */
    private void resetRateLimiting() {
        if (apiCallCount > 0) {
            apiCallCount = 0;
            dirty = true;
        }
    }

    /** SS.getLastResetTimeLocked */
    private long getLastResetTime() {
        updateTimes();
        return rawLastResetTime;
    }

    /** SS.getNextResetTimeLocked */
    private long getNextResetTime() {
        updateTimes();
        return rawLastResetTime + resetInterval;
    }

    /** SS.isClockValid (millis compared with a seconds constant, as AOSP does). */
    static boolean isClockValid(long time) {
        return time >= 1420070400;
    }

    /** SS.updateTimesLocked */
    private void updateTimes() {
        final long now = host.currentTimeMillis();
        final long prevLastResetTime = rawLastResetTime;
        long newLastResetTime = prevLastResetTime;
        if (newLastResetTime == 0) { // first launch.
            newLastResetTime = now;
        } else if (now < newLastResetTime) {
            if (isClockValid(now)) {
                host.logWarn("Clock rewound");
                newLastResetTime = now;
            }
        } else if ((newLastResetTime + resetInterval) <= now) {
            final long offset = newLastResetTime % resetInterval;
            newLastResetTime = ((now / resetInterval) * resetInterval) + offset;
        }
        rawLastResetTime = newLastResetTime;
        if (prevLastResetTime != newLastResetTime) {
            dirty = true;
        }
    }

    // =====================================================================
    // Pin requests (SS.requestPinItem, SRPP)
    // =====================================================================

    /** SS.requestPinItem (shortcut flavour) */
    private boolean requestPinItem(String callingPackage, int userId, Item shortcut) {
        synchronized (lock) {
            final Object storeLock = beginCall();
            try {
                verifyCaller(callingPackage, userId);
                if (shortcut == null || !host.hasPermission(ACCESS_SHORTCUTS)) {
                    verifyShortcutInfoPackage(callingPackage, shortcut);
                }
                throwIfUserLocked(userId);
                if (!isUidForeground()) {
                    // AOSP: checkState(isUidForegroundLocked(callingUid), ...) -> IllegalStateException.  The uid is
                    // foreground when any process of the app is; this process sees only its own Activities, so a
                    // background process of a foreground app (":push") would throw where AOSP goes on and, with no
                    // launcher, answers false.  It answers false here (no throw) without touching the store.
                    partialOnce("pin-foreground", "a pin request from a process with no Activity launching or"
                            + " not stopped is answered false: foreground is known per process here, not per uid (AOSP"
                            + " throws IllegalStateException only when no process of the app is foreground)");
                    return false;
                }
                if (shortcut != null) {
                    publisher(shortcut.getPackage(), userId);
                    final Item existing = shortcuts.get(shortcut.getId());
                    if (existing != null && !isVisibleToPublisher(existing)) {
                        // SP.updateInvisibleShortcutForPinRequestWith
                        fixUpIncomingShortcutInfo(shortcut, false, true);
                        addFlags(shortcut, FLAG_PINNED);
                        forceReplaceShortcutInner(shortcut);
                        adjustRanks();
                        dirty = true;
                    }
                }
                return requestPinItemLocked(shortcut, userId);
            } finally {
                endCall(storeLock);
            }
        }
    }

    /** SRPP.requestPinItemLocked */
    private boolean requestPinItemLocked(Item inShortcut, int userId) {
        final String confirmActivity = getRequestPinConfirmationActivity(userId, REQUEST_TYPE_SHORTCUT);
        if (confirmActivity == null) {
            host.logWarn("Launcher doesn't support requestPinnedShortcut(). Shortcut not created.");
            return false;
        }
        if (host.isPackageAppLockEnabled(inShortcut.getPackage())) {
            return false;
        }
        throw unsupported("requestPinShortcut",
                "the confirmation activity " + confirmActivity + " cannot be given a PinItemRequest from the app process");
    }

    /** SRPP.getRequestPinConfirmationActivity */
    private String getRequestPinConfirmationActivity(int callingUserId, int requestType) {
        if (!host.areShortcutsSupportedOnHomeScreen(callingUserId)) {
            return null;
        }
        final int launcherUserId = callingUserId;   // getParentOrSelfUserId
        final String defaultLauncher = getDefaultLauncher(launcherUserId);
        if (defaultLauncher == null) {
            host.logError("Default launcher not found.", null);
            return null;
        }
        return host.pinConfirmationActivity(defaultLauncher, requestType);
    }

    /** SS.getDefaultLauncher: the HOME role holder. */
    private String getDefaultLauncher(int userId) {
        throwIfUserLocked(userId);
        final String defaultLauncher = host.homeRoleHolder(userId);
        if (defaultLauncher == null) {
            host.logError("Default launcher not found. userId=" + userId, null);
        }
        return defaultLauncher;
    }

    // =====================================================================
    // Incoming shortcut fix-up (SS)
    // =====================================================================

    /** SS.fixUpIncomingShortcutInfo */
    private void fixUpIncomingShortcutInfo(Item shortcut, boolean forUpdate, boolean forPinRequest) {
        if (hasFlags(shortcut, FLAG_RETURNED_BY_SERVICE)) {
            host.logWarn("Re-publishing ShortcutInfo returned by server is not supported."
                    + " Some information such as icon may lost from shortcut.");
        }
        Objects.requireNonNull(shortcut, "Null shortcut detected");
        final String activity = shortcut.getActivity();
        if (activity != null) {
            checkState(shortcut.getPackage().equals(packageOf(activity)),
                    "Cannot publish shortcut: activity " + describe(activity) + " does not"
                    + " belong to package " + shortcut.getPackage());
            checkState(isMainActivity(activity),
                    "Cannot publish shortcut: activity " + describe(activity) + " is not main activity");
        }
        if (!forUpdate) {
            shortcut.enforceMandatoryFields(forPinRequest);
            if (!forPinRequest) {
                checkState(shortcut.getActivity() != null, "Cannot publish shortcut: target activity is not set");
            }
        }
        final int iconType = shortcut.getIconType();
        if (iconType >= 0) {
            shortcut.validateIcon();
            if (iconType == TYPE_URI || iconType == TYPE_URI_ADAPTIVE_BITMAP) {
                host.validateIconUri(shortcut);
            }
        }
        shortcut.replaceFlags(shortcut.getFlags() & FLAG_LONG_LIVED);
    }

    /** SS.fillInDefaultActivity */
    private void fillInDefaultActivity(List<Item> list) {
        String defaultActivity = null;
        for (int i = list.size() - 1; i >= 0; i--) {
            final Item si = list.get(i);
            if (si.getActivity() == null) {
                if (defaultActivity == null) {
                    defaultActivity = host.defaultMainActivity(si.getPackage());
                    checkState(defaultActivity != null, "Launcher activity not found for package " + si.getPackage());
                }
                si.setActivity(defaultActivity);
            }
        }
    }

    private static void assignImplicitRanks(List<Item> list) {
        for (int i = list.size() - 1; i >= 0; i--) {
            list.get(i).setImplicitRank(i);
        }
    }

    /** SS.injectIsMainActivity */
    private boolean isMainActivity(String activity) {
        if (activity == null) {
            wtf("null activity detected");
            return false;
        }
        if (DUMMY_MAIN_ACTIVITY.equals(classOf(activity))) {
            return true;
        }
        return host.isMainActivity(activity);
    }

    /** SS.saveIconAndFixUpShortcutLocked */
    private void saveIconAndFixUpShortcut(Item shortcut) {
        if (hasFlags(shortcut, FLAG_HAS_ICON_FILE) || hasFlags(shortcut, FLAG_HAS_ICON_RES)
                || hasFlags(shortcut, FLAG_HAS_ICON_URI)) {
            return;
        }
        removeIcon(shortcut);
        final int type = shortcut.getIconType();
        if (type < 0) {
            return; // has no icon
        }
        int maxIconDimension = this.maxIconDimension;
        try {
            switch (type) {
                case TYPE_RESOURCE: {
                    // injectValidateIconResPackage
                    if (!shortcut.getPackage().equals(shortcut.getIconResPackage())) {
                        throw new IllegalArgumentException("Icon resource must reside in shortcut owner package");
                    }
                    shortcut.adoptIconResource();
                    addFlags(shortcut, FLAG_HAS_ICON_RES);
                    return;
                }
                case TYPE_URI:
                    shortcut.adoptIconUri();
                    addFlags(shortcut, FLAG_HAS_ICON_URI);
                    return;
                case TYPE_URI_ADAPTIVE_BITMAP:
                    shortcut.adoptIconUri();
                    addFlags(shortcut, FLAG_HAS_ICON_URI | FLAG_ADAPTIVE_BITMAP);
                    return;
                case TYPE_BITMAP:
                    break;
                case TYPE_ADAPTIVE_BITMAP:
                    maxIconDimension *= (1 + 2 * host.adaptiveIconExtraInsetFraction());
                    break;
                default:
                    throw new IllegalArgumentException("Unsupported icon type:"
                            + " only the bitmap and resource types are supported");
            }
            saveBitmap(shortcut, maxIconDimension, type);
        } finally {
            shortcut.clearIcon();
        }
    }

    /**
     * ShortcutBitmapSaver.saveBitmapLocked + processPendingItems.  AOSP writes the file on a
     * background executor; here it is written before the call returns, so the transient
     * FLAG_ICON_FILE_PENDING_SAVE is set and cleared within the call.
     */
    private void saveBitmap(Item shortcut, int maxDimension, int iconType) {
        final byte[] bytes = host.compressIcon(shortcut, maxDimension, iconPersistFormat, iconPersistQuality);
        if (bytes == null) {
            return;   // "Unable to write bitmap to file" (logged by the host)
        }
        addFlags(shortcut, FLAG_HAS_ICON_FILE | FLAG_ICON_FILE_PENDING_SAVE);
        if (iconType == TYPE_ADAPTIVE_BITMAP) {
            addFlags(shortcut, FLAG_ADAPTIVE_BITMAP);
        }
        final String path = host.writeIconFile(bytes);
        if (path != null) {
            shortcut.setBitmapPath(path);
        }
        if (shortcut.getBitmapPath() == null) {
            removeIcon(shortcut);
        }
        clearFlags(shortcut, FLAG_ICON_FILE_PENDING_SAVE);
    }

    /** ShortcutBitmapSaver.removeIcon (the file goes with the next cleanup after a save). */
    private void removeIcon(Item shortcut) {
        shortcut.clearIconFields();
        clearFlags(shortcut, FLAG_HAS_ICON_FILE | FLAG_ADAPTIVE_BITMAP | FLAG_HAS_ICON_RES
                | FLAG_ICON_FILE_PENDING_SAVE | FLAG_HAS_ICON_URI);
    }

    // =====================================================================
    // ShortcutPackage operations
    // =====================================================================

    private boolean isShortcutExistsAndVisibleToPublisher(String id) {
        final Item si = shortcuts.get(id);
        return si != null && isVisibleToPublisher(si);
    }

    /** SP.ensureNotImmutable */
    private void ensureNotImmutable(Item shortcut, boolean ignoreInvisible) {
        if (shortcut != null && isImmutable(shortcut) && (!ignoreInvisible || isVisibleToPublisher(shortcut))) {
            throw new IllegalArgumentException("Manifest shortcut ID=" + shortcut.getId()
                    + " may not be manipulated via APIs");
        }
    }

    private void ensureNotImmutable(String id, boolean ignoreInvisible) {
        ensureNotImmutable(id == null ? null : shortcuts.get(id), ignoreInvisible);
    }

    private void ensureImmutableShortcutsNotIncludedWithIds(List<String> shortcutIds, boolean ignoreInvisible) {
        for (int i = shortcutIds.size() - 1; i >= 0; i--) {
            ensureNotImmutable(shortcutIds.get(i), ignoreInvisible);
        }
    }

    private void ensureImmutableShortcutsNotIncluded(List<Item> list, boolean ignoreInvisible) {
        for (int i = list.size() - 1; i >= 0; i--) {
            ensureNotImmutable(list.get(i).getId(), ignoreInvisible);
        }
    }

    /** SP.ensureNoBitmapIconIfShortcutIsLongLived: logs only ("TODO: Throw IllegalArgumentException"). */
    private void ensureNoBitmapIconIfShortcutIsLongLived(List<Item> list) {
        for (int i = list.size() - 1; i >= 0; i--) {
            final Item si = list.get(i);
            if (!isLongLived(si)) {
                continue;
            }
            final int type = si.getIconType();
            if (type >= 0 && type != TYPE_BITMAP && type != TYPE_ADAPTIVE_BITMAP) {
                continue;
            }
            if (type < 0 && !hasFlags(si, FLAG_HAS_ICON_FILE)) {
                continue;
            }
            host.logError("Invalid icon type in shortcut " + si.getId() + ". Bitmaps are not allowed"
                    + " in long-lived shortcuts. Use Resource icons, or Uri-based icons instead.", null);
            return;
        }
    }

    /** SP.ensureAllShortcutsVisibleToLauncher */
    private void ensureAllShortcutsVisibleToLauncher(List<Item> list) {
        for (Item shortcut : list) {
            if ((shortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) != 0) {
                throw new IllegalArgumentException("Shortcut ID=" + shortcut.getId()
                        + " is hidden from launcher and may not be manipulated via APIs");
            }
        }
    }

    /** SP.forceDeleteShortcutInner */
    private Item forceDeleteShortcutInner(String id) {
        final Item shortcut = shortcuts.remove(id);
        if (shortcut != null) {
            removeIcon(shortcut);
            clearFlags(shortcut, FLAG_DYNAMIC | FLAG_PINNED | FLAG_MANIFEST | FLAG_CACHED_ALL);
        }
        return shortcut;
    }

    /** SP.forceReplaceShortcutInner */
    private void forceReplaceShortcutInner(Item newShortcut) {
        forceDeleteShortcutInner(newShortcut.getId());
        saveIconAndFixUpShortcut(newShortcut);
        host.fixUpShortcutResourceNamesAndValues(newShortcut);
        ensureShortcutCountBeforePush();
        shortcuts.put(newShortcut.getId(), newShortcut);
    }

    /** SP.addOrReplaceDynamicShortcut */
    private boolean addOrReplaceDynamicShortcut(Item newShortcut) {
        checkArgument(isEnabled(newShortcut), "add/setDynamicShortcuts() cannot publish disabled shortcuts");
        addFlags(newShortcut, FLAG_DYNAMIC);
        final Item oldShortcut = shortcuts.get(newShortcut.getId());
        if (oldShortcut != null) {
            ensureUpdatableWith(oldShortcut, newShortcut, false);
            addFlags(newShortcut, oldShortcut.getFlags() & (FLAG_PINNED | FLAG_CACHED_ALL));
        }
        if ((newShortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) == 0) {
            forceReplaceShortcutInner(newShortcut);
        }
        return oldShortcut != null;
    }

    /** SP.pushDynamicShortcut */
    private boolean pushDynamicShortcutInner(Item newShortcut, List<Item> changedShortcuts) {
        checkArgument(isEnabled(newShortcut), "pushDynamicShortcuts() cannot publish disabled shortcuts");
        addFlags(newShortcut, FLAG_DYNAMIC);
        changedShortcuts.clear();
        final Item oldShortcut = shortcuts.get(newShortcut.getId());
        boolean deleted = false;
        if (oldShortcut == null || !isDynamic(oldShortcut)) {
            final Map<String, List<Item>> all = sortShortcutsToActivities();
            final List<Item> activityShortcuts = all.get(newShortcut.getActivity());
            if (activityShortcuts != null && activityShortcuts.size() > maxShortcuts) {
                wtf("Error pushing shortcut. There are already " + activityShortcuts.size() + " shortcuts.");
            }
            if (activityShortcuts != null && activityShortcuts.size() == maxShortcuts) {
                Collections.sort(activityShortcuts, TYPE_AND_RANK);
                final Item shortcut = activityShortcuts.get(maxShortcuts - 1);
                if (isManifestShortcut(shortcut)) {
                    host.logError("Failed to remove manifest shortcut while pushing dynamic shortcut "
                            + newShortcut.getId(), null);
                    return true;  // changedShortcuts is empty which indicates a failure.
                }
                changedShortcuts.add(shortcut);
                deleted = deleteDynamicWithId(shortcut.getId(), true) != null;
            }
        }
        if (oldShortcut != null) {
            ensureUpdatableWith(oldShortcut, newShortcut, false);
            addFlags(newShortcut, oldShortcut.getFlags() & (FLAG_PINNED | FLAG_CACHED_ALL));
        }
        if ((newShortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) == 0) {
            forceReplaceShortcutInner(newShortcut);
        }
        return deleted;
    }

    /** SP.ensureShortcutCountBeforePush: at most maxShortcutsPerApp non-pinned shortcuts. */
    private void ensureShortcutCountBeforePush() {
        final List<Item> appShortcuts = new ArrayList<>();
        for (Item si : ordered()) {
            if (!isPinned(si)) appShortcuts.add(si);
        }
        if (appShortcuts.size() >= maxShortcutsPerApp) {
            Collections.sort(appShortcuts, TYPE_RANK_AND_TIME);
            while (appShortcuts.size() >= maxShortcutsPerApp) {
                final Item shortcut = appShortcuts.remove(appShortcuts.size() - 1);
                if (isDeclaredInManifest(shortcut)) {
                    throw new IllegalArgumentException(host.ownPackage() + " has published "
                            + appShortcuts.size() + " manifest shortcuts across different activities.");
                }
                forceDeleteShortcutInner(shortcut.getId());
            }
        }
    }

    /** SP.removeOrphans */
    private List<Item> removeOrphans() {
        final List<Item> removeList = new ArrayList<>(1);
        for (Item si : ordered()) {
            if (isAlive(si)) continue;
            removeList.add(si);
        }
        for (int i = removeList.size() - 1; i >= 0; i--) {
            forceDeleteShortcutInner(removeList.get(i).getId());
        }
        return removeList;
    }

    /** SP.deleteAllDynamicShortcuts */
    private List<Item> deleteAllDynamicShortcuts() {
        final long now = host.currentTimeMillis();
        boolean changed = false;
        for (Item si : ordered()) {
            if (isDynamic(si) && isVisibleToPublisher(si)) {
                changed = true;
                si.setTimestamp(now);
                clearFlags(si, FLAG_DYNAMIC);
                si.setRank(0); // It may still be pinned, so clear the rank.
            }
        }
        if (changed) {
            return removeOrphans();
        }
        return null;
    }

    private Item deleteDynamicWithId(String shortcutId, boolean ignoreInvisible) {
        return deleteOrDisableWithId(shortcutId, false, false, ignoreInvisible, DISABLED_REASON_NOT_DISABLED);
    }

    private Item disableDynamicWithId(String shortcutId, boolean ignoreInvisible, int disabledReason) {
        return deleteOrDisableWithId(shortcutId, true, false, ignoreInvisible, disabledReason);
    }

    /** SP.deleteLongLivedWithId */
    private Item deleteLongLivedWithId(String shortcutId, boolean ignoreInvisible) {
        final Item shortcut = shortcuts.get(shortcutId);
        if (shortcut != null) {
            clearFlags(shortcut, FLAG_CACHED_ALL);
        }
        return deleteOrDisableWithId(shortcutId, false, false, ignoreInvisible, DISABLED_REASON_NOT_DISABLED);
    }

    /** SP.disableWithId */
    private Item disableWithId(String shortcutId, String disabledMessage, int disabledMessageResId,
            boolean overrideImmutable, boolean ignoreInvisible, int disabledReason) {
        final Item deleted = deleteOrDisableWithId(shortcutId, true, overrideImmutable, ignoreInvisible, disabledReason);
        // If the disabled id still exists, it is pinned and the disabled message is updated.
        final Item disabled = shortcuts.get(shortcutId);
        if (disabled != null) {
            if (disabledMessage != null) {
                disabled.setDisabledMessage(disabledMessage);
            } else if (disabledMessageResId != 0) {
                disabled.setDisabledMessageResId(disabledMessageResId);
                host.fixUpShortcutResourceNamesAndValues(disabled);
            }
        }
        return deleted;
    }

    /** SP.deleteOrDisableWithId */
    private Item deleteOrDisableWithId(String shortcutId, boolean disable, boolean overrideImmutable,
            boolean ignoreInvisible, int disabledReason) {
        checkState(disable == (disabledReason != DISABLED_REASON_NOT_DISABLED),
                "disable and disabledReason disagree: " + disable + " vs " + disabledReason);
        final Item oldShortcut = shortcuts.get(shortcutId);
        if (oldShortcut == null || !isEnabled(oldShortcut)
                && (ignoreInvisible && !isVisibleToPublisher(oldShortcut))) {
            return null; // Doesn't exist or already disabled.
        }
        if (!overrideImmutable) {
            ensureNotImmutable(oldShortcut, true);
        }
        if (isPinned(oldShortcut) || isCached(oldShortcut)) {
            oldShortcut.setRank(0);
            clearFlags(oldShortcut, FLAG_DYNAMIC | FLAG_MANIFEST);
            if (disable) {
                addFlags(oldShortcut, FLAG_DISABLED);
                if (oldShortcut.getDisabledReason() == DISABLED_REASON_NOT_DISABLED) {
                    oldShortcut.setDisabledReason(disabledReason);
                }
            }
            oldShortcut.setTimestamp(host.currentTimeMillis());
            if (isDummyMainActivity(oldShortcut.getActivity())) {
                oldShortcut.setActivity(null);
            }
            return null;
        } else {
            forceDeleteShortcutInner(shortcutId);
            return oldShortcut;
        }
    }

    /** SP.enableWithId */
    private void enableWithId(String shortcutId) {
        final Item si = shortcuts.get(shortcutId);
        if (si == null) return;
        ensureNotImmutable(si, true);
        clearFlags(si, FLAG_DISABLED);
        si.setDisabledReason(DISABLED_REASON_NOT_DISABLED);
    }

    /** ShortcutInfo.ensureUpdatableWith */
    private static void ensureUpdatableWith(Item target, Item source, boolean isUpdating) {
        if (isUpdating) {
            checkState(isVisibleToPublisher(target), "[Framework BUG] Invisible shortcuts can't be updated");
        }
        checkState(target.getUserId() == source.getUserId(), "Owner User ID must match");
        checkState(target.getId().equals(source.getId()), "ID must match");
        checkState(target.getPackage().equals(source.getPackage()), "Package name must match");
        if (isVisibleToPublisher(target)) {
            checkState(!isImmutable(target), "Target ShortcutInfo is immutable");
        }
    }

    /** SP.enforceShortcutCountsBeforeOperation */
    private void enforceShortcutCountsBeforeOperation(List<Item> newList, int operation) {
        final Map<String, Integer> counts = new LinkedHashMap<>(4);
        for (Item shortcut : ordered()) {
            if (isManifestShortcut(shortcut)) {
                increment(counts, shortcut.getActivity(), 1);
            } else if (isDynamic(shortcut) && (operation != OPERATION_SET)) {
                increment(counts, shortcut.getActivity(), 1);
            }
        }
        for (int i = newList.size() - 1; i >= 0; i--) {
            final Item newShortcut = newList.get(i);
            final String newActivity = newShortcut.getActivity();
            if (newActivity == null) {
                if (operation != OPERATION_UPDATE) {
                    wtf("Activity must not be null at this point");
                    continue;
                }
                continue; // Activity can be null for update.
            }
            final Item original = shortcuts.get(newShortcut.getId());
            if (original == null) {
                if (operation == OPERATION_UPDATE) {
                    continue; // When updating, ignore if there's no target.
                }
                increment(counts, newActivity, 1);
                continue;
            }
            if (isFloating(original) && (operation == OPERATION_UPDATE)) {
                continue;
            }
            if (operation != OPERATION_SET) {
                if (!isFloating(original)) {
                    increment(counts, original.getActivity(), -1);
                }
            }
            increment(counts, newActivity, 1);
        }
        for (Integer c : counts.values()) {
            // SS.enforceMaxActivityShortcuts
            if (c > maxShortcuts) {
                throw new IllegalArgumentException("Max number of dynamic shortcuts exceeded");
            }
        }
    }

    private static void increment(Map<String, Integer> counts, String cn, int increment) {
        Integer old = counts.get(cn);
        counts.put(cn, (old == null ? 0 : old) + increment);
    }

    /** SP.clearAllImplicitRanks */
    private void clearAllImplicitRanks() {
        for (Item si : ordered()) {
            si.clearImplicitRankAndRankChangedFlag();
        }
    }

    /** SP.sortShortcutsToActivities: floating shortcuts belong to no activity. */
    private Map<String, List<Item>> sortShortcutsToActivities() {
        final Map<String, List<Item>> activitiesToShortcuts = new LinkedHashMap<>();
        for (Item si : ordered()) {
            if (isFloating(si)) {
                continue;
            }
            final String activity = si.getActivity();
            if (activity == null) {
                wtf("null activity detected.");
                continue;
            }
            activitiesToShortcuts.computeIfAbsent(activity, k -> new ArrayList<>()).add(si);
        }
        return activitiesToShortcuts;
    }

    /** SP.adjustRanks */
    private void adjustRanks() {
        final long now = host.currentTimeMillis();
        for (Item si : ordered()) {
            if (isFloating(si) && si.getRank() != 0) {
                si.setTimestamp(now);
                si.setRank(0);
            }
        }
        final Map<String, List<Item>> all = sortShortcutsToActivities();
        for (List<Item> list : all.values()) {
            Collections.sort(list, RANK);
            int rank = 0;
            for (Item si : list) {
                if (isManifestShortcut(si)) {
                    continue;   // Don't adjust ranks for manifest shortcuts.
                }
                if (!isDynamic(si)) {
                    wtf("Non-dynamic shortcut found. " + si.getId());
                    continue;
                }
                final int thisRank = rank++;
                if (si.getRank() != thisRank) {
                    si.setTimestamp(now);
                    si.setRank(thisRank);
                }
            }
        }
    }

    /** SP.reportShortcutUsed: debounced by the save delay, then UsageStatsManagerInternal. */
    private void reportShortcutUsedInner(String shortcutId) {
        final long currentTS = host.elapsedRealtime();
        if (currentTS - lastReportedTime > saveDelayMillis) {
            lastReportedTime = currentTS;
        } else {
            return;
        }
        partialOnce("usage", "shortcut usage (" + shortcutId + ") is not reported to UsageStats:"
                + " there is no usage stats service for it here");
    }

    /** SP.mShortcutTypeAndRankComparator */
    static final Comparator<Item> TYPE_AND_RANK = (a, b) -> {
        if (isManifestShortcut(a) && !isManifestShortcut(b)) return -1;
        if (!isManifestShortcut(a) && isManifestShortcut(b)) return 1;
        return Integer.compare(a.getRank(), b.getRank());
    };

    /** SP.mShortcutTypeRankAndTimeComparator */
    static final Comparator<Item> TYPE_RANK_AND_TIME = (a, b) -> {
        if (isDeclaredInManifest(a) && !isDeclaredInManifest(b)) return -1;
        if (!isDeclaredInManifest(a) && isDeclaredInManifest(b)) return 1;
        if (isDynamic(a) && isDynamic(b)) return Integer.compare(a.getRank(), b.getRank());
        if (isDynamic(a)) return -1;
        if (isDynamic(b)) return 1;
        if (isCached(a) && isCached(b)) {
            if (hasFlags(a, FLAG_CACHED_PEOPLE_TILE) && !hasFlags(b, FLAG_CACHED_PEOPLE_TILE)) return -1;
            else if (!hasFlags(a, FLAG_CACHED_PEOPLE_TILE) && hasFlags(b, FLAG_CACHED_PEOPLE_TILE)) return 1;
            if (hasFlags(a, FLAG_CACHED_BUBBLES) && !hasFlags(b, FLAG_CACHED_BUBBLES)) return -1;
            else if (!hasFlags(a, FLAG_CACHED_BUBBLES) && hasFlags(b, FLAG_CACHED_BUBBLES)) return 1;
        }
        if (isCached(a)) return -1;
        if (isCached(b)) return 1;
        return Long.compare(b.getLastChangedTimestamp(), a.getLastChangedTimestamp());
    };

    /** SP.mShortcutRankComparator */
    static final Comparator<Item> RANK = (a, b) -> {
        int ret = Integer.compare(a.getRank(), b.getRank());
        if (ret != 0) return ret;
        if (a.isRankChanged() != b.isRankChanged()) return a.isRankChanged() ? -1 : 1;
        ret = Integer.compare(a.getImplicitRank(), b.getImplicitRank());
        if (ret != 0) return ret;
        return a.getId().compareTo(b.getId());
    };

    /**
     * Iteration order of SP.mShortcuts, an ArrayMap: keys ordered by hashCode, equal hashes in
     * insertion order (a re-put after a remove goes to the end of its hash run).
     */
    private List<Item> ordered() {
        final List<Item> out = new ArrayList<>(shortcuts.values());
        out.sort(Comparator.comparingInt(si -> si.getId().hashCode()));
        return out;
    }

    // ---- ShortcutInfo predicates ----

    static boolean hasFlags(Item si, int flags) {
        return (si.getFlags() & flags) == flags;
    }

    static void addFlags(Item si, int flags) {
        si.replaceFlags(si.getFlags() | flags);
    }

    static void clearFlags(Item si, int flags) {
        si.replaceFlags(si.getFlags() & ~flags);
    }

    static boolean isDynamic(Item si) { return hasFlags(si, FLAG_DYNAMIC); }
    static boolean isPinned(Item si) { return hasFlags(si, FLAG_PINNED); }
    static boolean isCached(Item si) { return (si.getFlags() & FLAG_CACHED_ALL) != 0; }
    static boolean isDeclaredInManifest(Item si) { return hasFlags(si, FLAG_MANIFEST); }
    static boolean isManifestShortcut(Item si) { return isDeclaredInManifest(si); }
    static boolean isImmutable(Item si) { return hasFlags(si, FLAG_IMMUTABLE); }
    static boolean isOriginallyFromManifest(Item si) { return hasFlags(si, FLAG_IMMUTABLE); }
    static boolean isEnabled(Item si) { return !hasFlags(si, FLAG_DISABLED); }
    static boolean isLongLived(Item si) { return hasFlags(si, FLAG_LONG_LIVED); }

    static boolean isFloating(Item si) {
        return (isPinned(si) || isCached(si)) && !(isDynamic(si) || isManifestShortcut(si));
    }

    static boolean isAlive(Item si) {
        return hasFlags(si, FLAG_PINNED) || hasFlags(si, FLAG_DYNAMIC) || hasFlags(si, FLAG_MANIFEST) || isCached(si);
    }

    /** ShortcutInfo.isVisibleToPublisher: not disabled for a restore issue. */
    static boolean isVisibleToPublisher(Item si) {
        return si.getDisabledReason() < DISABLED_REASON_RESTORE_ISSUE_START;
    }

    private static boolean isDummyMainActivity(String activity) {
        return activity != null && DUMMY_MAIN_ACTIVITY.equals(classOf(activity));
    }

    private static String packageOf(String flattened) {
        int i = flattened.indexOf('/');
        return i < 0 ? flattened : flattened.substring(0, i);
    }

    /** The class part of a flattened ComponentName (".Foo" is relative to the package). */
    private static String classOf(String flattened) {
        int i = flattened.indexOf('/');
        if (i < 0) return "";
        String cls = flattened.substring(i + 1);
        return cls.startsWith(".") ? flattened.substring(0, i) + cls : cls;
    }

    /** ComponentName.toString() */
    private static String describe(String flattened) {
        return "ComponentInfo{" + packageOf(flattened) + "/" + classOf(flattened) + "}";
    }

    // =====================================================================
    // Store (per-user shortcuts.xml + base state, here one file per app)
    // =====================================================================

    /**
     * Start of a call that may read or write the store.  All processes of the app share the store file (AOSP
     * keeps one copy in system_server), so the call holds the app-wide store lock from here to endCall: the
     * store is re-read when another process saved since (ensureLoaded), and this process's save, stale temp
     * cleanup and bitmap cleanup happen against that state, before another process can write.
     */
    private Object beginCall() {
        final Object token = host.lockStore();
        holdsStoreLock = token != null;
        return token;
    }

    private void endCall(Object token) {
        try {
            saveIfDirty();
        } finally {
            holdsStoreLock = false;
            if (token != null) host.unlockStore(token);
        }
    }

    /** Load the store, or re-load it when another process saved a newer generation since this one read or wrote. */
    private void ensureLoaded() {
        final File f = host.storeFile();
        if (f == null) {
            throw new IllegalStateException("shortcut: the app has no data directory for its shortcut store");
        }
        final Object io = host.allowDiskIo();
        try {
            final Object[] stamp = readStamp(f);
            final long onDisk = (Long) stamp[0];
            final String onDiskId = (String) stamp[1];
            if (loaded && onDisk == generation && Objects.equals(onDiskId, storeId) && f.equals(storeFile)) return;
            storeFile = f;
            loaded = true;
            shortcuts.clear();
            apiCallCount = 0;
            lastResetTime = 0;
            rawLastResetTime = 0;
            versionCode = -1;
            lastUpdateTime = 0;
            knownLocales = null;
            generation = onDisk;
            storeId = onDiskId;
            load(f);
        } finally {
            host.restoreDiskIo(io);
        }
    }

    /** The generation line of the store: -1 without a store, GENERATION_UNREADABLE when the header is not ours. */
    static long readGeneration(File f) {
        return (Long) readStamp(f)[0];
    }

    /**
     * {generation, store id} from the head of the store.  Generation: -1 without a store, GENERATION_UNREADABLE when
     * the header is not ours, 0 when it has no generation line.  Store id: the "store-id" line after the generation
     * (see save), null when there is none.
     */
    static Object[] readStamp(File f) {
        if (!f.exists()) return new Object[] {-1L, null};
        try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), StandardCharsets.UTF_8))) {
            if (!STORE_HEADER.equals(r.readLine())) return new Object[] {GENERATION_UNREADABLE, null};
            final String line = r.readLine();
            if (line == null || !line.startsWith("generation ")) return new Object[] {0L, null};
            final long gen = Long.parseLong(line.substring("generation ".length()));
            final String idLine = r.readLine();
            final String id = idLine != null && idLine.startsWith("store-id ") ? idLine.substring("store-id ".length()) : null;
            return new Object[] {gen, id};
        } catch (IOException | RuntimeException e) {
            return new Object[] {f.exists() ? GENERATION_UNREADABLE : -1L, null};
        }
    }

    /**
     * The app-wide store lock for Host.lockStore: the exclusive FileChannel lock on lockFile, taken by retrying
     * tryLock with STORE_LOCK_RETRY_MS sleeps for at most budgetMs.  Returns {RandomAccessFile, FileLock, canonical
     * path} (release with releaseStoreFile), or null when the lock was not taken in time -- another process of the
     * app holds it, on OH possibly a frozen background process, which a blocking lock() would wait for on this
     * thread (often the main thread) until an ANR -- or when the thread was interrupted (the interrupt flag is
     * restored).  The caller then runs the call without the lock: beginCall / saveIfDirty refuse to write.
     *
     * In-process mutex first (HELD_LOCK_FILES, keyed by the canonical path, taken before the file is opened): while
     * this process holds the lock, a second attempt is refused at once and never opens a descriptor of the file.
     * Closing any descriptor of a file drops all of this process's POSIX record locks on it, so a second caller that
     * opened its own descriptor, failed tryLock and closed it would silently release the first caller's lock (its
     * FileLock still reports valid) and let another process write mid-call (checked with JDK 21 on macOS).
     *
     * OverlappingFileLockException (a lock on the file held in this JVM outside this method) is "busy" as well; then
     * the channel of the failed attempt is not closed but kept for the next attempt (PARKED_LOCK_CHANNELS), for the
     * same reason.
     */
    static Object[] tryLockStoreFile(File lockFile, long budgetMs) throws IOException {
        final long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.max(0, budgetMs));
        final String key = lockFile.getCanonicalPath();
        synchronized (HELD_LOCK_FILES) {
            if (!HELD_LOCK_FILES.add(key)) {
                return null;   // this process holds it: refuse at once, open nothing
            }
        }
        RandomAccessFile raf = null;
        boolean overlapped = false;
        boolean taken = false;
        try {
            synchronized (PARKED_LOCK_CHANNELS) {
                raf = PARKED_LOCK_CHANNELS.remove(key);
            }
            if (raf == null) raf = new RandomAccessFile(lockFile, "rw");
            while (true) {
                FileLock fl;
                try {
                    fl = raf.getChannel().tryLock();
                    overlapped = false;
                } catch (OverlappingFileLockException e) {
                    fl = null;
                    overlapped = true;
                } catch (ClosedByInterruptException e) {
                    return null;   // interrupted inside tryLock: the JDK closed the channel and kept the interrupt flag
                }
                if (fl != null) {
                    final Object[] token = {raf, fl, key};
                    raf = null;
                    taken = true;
                    return token;
                }
                final long leftNs = deadline - System.nanoTime();
                if (leftNs <= 0) return null;
                try {
                    Thread.sleep(Math.max(1, Math.min(STORE_LOCK_RETRY_MS, TimeUnit.NANOSECONDS.toMillis(leftNs))));
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    return null;
                }
            }
        } finally {
            if (raf != null) {
                // not taken (or failed): this attempt's channel goes, then the in-process mutex
                if (overlapped) {
                    synchronized (PARKED_LOCK_CHANNELS) {
                        PARKED_LOCK_CHANNELS.put(key, raf);
                    }
                } else {
                    try {
                        raf.close();
                    } catch (IOException ignored) {
                        // this channel holds no lock
                    }
                }
            }
            if (!taken) {
                synchronized (HELD_LOCK_FILES) {
                    HELD_LOCK_FILES.remove(key);
                }
            }
        }
    }

    /** Release a token of tryLockStoreFile: the lock, its channel, then the in-process mutex. */
    static void releaseStoreFile(Object[] token) throws IOException {
        try {
            ((FileLock) token[1]).release();
        } finally {
            try {
                ((RandomAccessFile) token[0]).close();
            } finally {
                synchronized (HELD_LOCK_FILES) {
                    HELD_LOCK_FILES.remove((String) token[2]);
                }
            }
        }
    }

    private void load(File f) {
        if (!f.exists()) {
            return;
        }
        try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), StandardCharsets.UTF_8))) {
            if (!STORE_HEADER.equals(r.readLine())) {
                throw new IOException("not a shortcut store: " + f);
            }
            final Map<String, String> fields = new HashMap<>();
            final List<String> items = new ArrayList<>();
            String line;
            while ((line = r.readLine()) != null) {
                final int sp = line.indexOf(' ');
                if (sp < 0) continue;
                final String key = line.substring(0, sp);
                final String value = line.substring(sp + 1);
                if ("item".equals(key)) items.add(value); else fields.put(key, value);
            }
            final String pkg = fields.get("package");
            if (pkg != null && !pkg.equals(host.ownPackage())) {
                throw new IOException("store of " + pkg + ", not " + host.ownPackage());
            }
            rawLastResetTime = parseLong(fields.get("last_reset_time"));
            apiCallCount = (int) parseLong(fields.get("call-count"));
            lastResetTime = parseLong(fields.get("last-reset"));
            versionCode = fields.containsKey("version") ? parseLong(fields.get("version")) : -1;
            lastUpdateTime = parseLong(fields.get("last_udt"));
            knownLocales = fields.containsKey("locales") ? decodeText(fields.get("locales")) : null;
            for (String enc : items) {
                try {
                    final Item si = host.decode(decodeText(enc), host.ownPackage(), userIdOf(host.callingUid()));
                    shortcuts.put(si.getId(), si);
                } catch (RuntimeException e) {
                    // b/246540168 malformed shortcuts should be ignored
                    host.logError("Failed parsing shortcut.", e);
                }
            }
        } catch (IOException | RuntimeException e) {
            host.logError("Failed to read file " + f, e);
            shortcuts.clear();
            apiCallCount = 0;
            lastResetTime = 0;
            rawLastResetTime = 0;
            versionCode = -1;
            lastUpdateTime = 0;
            knownLocales = null;
        }
    }

    private void saveIfDirty() {
        if (!dirty || storeFile == null) return;
        dirty = false;
        if (!holdsStoreLock) {
            // Without the app-wide lock another process may be writing: no write (it could lose that one's
            // change); this process keeps its state, as SS.saveDirtyInfo keeps it when a save fails.
            host.logError("Exception in saveDirtyInfo: the shortcut store lock is unavailable, not saved", null);
            return;
        }
        final Object io = host.allowDiskIo();
        try {
            save();
        } finally {
            host.restoreDiskIo(io);
        }
    }

    /**
     * Write a temporary file named for this process, fsync it, rename it over the store (atomic), fsync the
     * directory.  Runs under the store lock only, so any other temporary file was left by a writer that died.
     */
    private void save() {
        final File dir = storeFile.getParentFile();
        final String tmpPrefix = storeFile.getName() + STORE_TMP_PREFIX;
        final File tmp = new File(dir, tmpPrefix + host.myPid());
        final long next = Math.max(generation, 0) + 1;
        // A store created now (none, an unreadable one, or one from before store ids) gets a new id.
        final String id = storeId != null ? storeId : UUID.randomUUID().toString();
        try {
            if (dir != null && !dir.isDirectory() && !dir.mkdirs()) {
                throw new IOException("cannot create " + dir);
            }
            final File[] stale = dir == null ? null : dir.listFiles();
            if (stale != null) {
                for (File st : stale) {
                    if (st.getName().startsWith(tmpPrefix) && !st.equals(tmp) && st.isFile() && !st.delete()) {
                        host.logWarn("shortcut: stale temporary store " + st + " not removed");
                    }
                }
            }
            final Set<String> used = new HashSet<>();
            try (FileOutputStream fos = new FileOutputStream(tmp);
                 Writer w = new OutputStreamWriter(fos, StandardCharsets.UTF_8)) {
                w.write(STORE_HEADER + "\n");
                w.write("generation " + next + "\n");
                w.write("store-id " + id + "\n");
                w.write("package " + host.ownPackage() + "\n");
                w.write("last_reset_time " + rawLastResetTime + "\n");
                w.write("call-count " + apiCallCount + "\n");
                w.write("last-reset " + lastResetTime + "\n");
                w.write("version " + versionCode + "\n");
                w.write("last_udt " + lastUpdateTime + "\n");
                if (knownLocales != null) w.write("locales " + encodeText(knownLocales) + "\n");
                for (Item si : ordered()) {
                    w.write("item " + encodeText(host.encode(si)) + "\n");
                    if (si.getBitmapPath() != null) used.add(si.getBitmapPath());
                }
                w.flush();
                fos.getFD().sync();
            }
            if (!tmp.renameTo(storeFile)) {
                throw new IOException("rename " + tmp + " -> " + storeFile + " failed");
            }
            generation = next;
            storeId = id;
            host.syncDirectory(dir);
            // The state just written is the whole store (re-read at the start of this locked call), so the
            // bitmaps it does not reference belong to no process.
            host.cleanupDanglingBitmaps(used);
        } catch (IOException | RuntimeException e) {
            // SS.saveDirtyInfo: wtf("Exception in saveDirtyInfo", e); the in-memory state stands.
            if (tmp.isFile()) tmp.delete();
            host.logError("Exception in saveDirtyInfo", e);
        }
    }

    private static String encodeText(String s) {
        return Base64.getEncoder().encodeToString(s.getBytes(StandardCharsets.UTF_8));
    }

    private static String decodeText(String s) {
        return new String(Base64.getDecoder().decode(s), StandardCharsets.UTF_8);
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) return 0;
        return Long.parseLong(s);
    }

    // =====================================================================
    // Helpers
    // =====================================================================

    /**
     * This process holds one package's shortcuts.  verifyCaller also admits a package that shares this uid
     * (sharedUserId); AOSP serves it from system_server, here its store is that package's own data dir and
     * is not served from this process.
     */
    private void ownPackageOnly(String packageName, String what) {
        if (packageName != null && packageName.equals(host.ownPackage())) return;
        throw unsupported(what, "another package's shortcuts (also a sharedUserId sibling's) are kept in that"
                + " package's own data dir and served by its own process");
    }

    private UnsupportedOperationException unsupported(String what, String why) {
        partialOnce("unsupported:" + what.split(" ")[0], what + ": " + why + " - UnsupportedOperationException");
        return new UnsupportedOperationException("shortcut: " + what + " is not available here (" + why + ")");
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] shortcut S4 - " + message);
    }

    private void wtf(String message) {
        host.logError("wtf: " + message, null);
    }

    static Map<String, String> parseConstants(String str) {
        final Map<String, String> values = new HashMap<>();
        if (str == null) return values;
        for (String pair : str.split(",")) {
            if (pair.isEmpty()) continue;   // TextUtils.SimpleStringSplitter skips empty items
            final int sep = pair.indexOf('=');
            if (sep < 0) {
                values.clear();
                return values;   // "Bad shortcut manager settings": defaults
            }
            values.put(pair.substring(0, sep).trim(), pair.substring(sep + 1).trim());
        }
        return values;
    }

    private static long getLong(Map<String, String> kv, String key, long def) {
        final String v = kv.get(key);
        if (v != null) {
            try {
                return Long.parseLong(v);
            } catch (NumberFormatException e) {
                // fallthrough
            }
        }
        return def;
    }

    private static boolean isEmpty(String s) {
        return s == null || s.isEmpty();
    }

    private static void checkState(boolean expression, String message) {
        if (!expression) throw new IllegalStateException(message);
    }

    private static void checkArgument(boolean expression, String message) {
        if (!expression) throw new IllegalArgumentException(message);
    }

    private static String checkStringNotEmpty(String s) {
        if (s == null || s.isEmpty()) throw new IllegalArgumentException();
        return s;
    }

    private static String checkStringNotEmpty(String s, Object message) {
        if (s == null || s.isEmpty()) throw new IllegalArgumentException(String.valueOf(message));
        return s;
    }
}
