/*
 * UiModeLogic.java
 *
 * The behaviour of the in-process "uimode" service (IUiModeManager), method by
 * method after AOSP 17 UiModeManagerService.mService, over what an Android app
 * process on OH can actually observe.  No Android types: the platform side is
 * Host, so tool/tests/host_uimode_test.py runs this class unchanged.
 *
 * Two states are kept apart and never stand in for each other:
 *  - applied night: what OH applied to this process, the raw
 *    "ohos.system.colorMode" of the OH configuration ("dark" / "light").
 *    Missing or any other value is UNKNOWN, never "day".
 *  - configured policy: OH ui_appearance's own setting
 *    settings.uiappearance.darkmode_mode (0 light, 1 dark, 2 custom schedule,
 *    3 sunrise/sunset) and its custom start/end minutes, which OH
 *    DarkModeManager observes and applies on its own timers.  A missing row
 *    takes the AOSP default (config_defaultNightMode, 22:00, 06:00); a failed
 *    or malformed read is an IllegalStateException, never a default.
 *
 * Capabilities OH7 does not have (contrast level, force invert, car mode,
 * projection, attention theme overlay) are listed in Capabilities with the
 * source that shows they are absent; their answers are derived from that
 * table through the AOSP formulas, not written as constants
 * (design doc uimode_adapter_design_v3.html, capability table).
 *
 * Writes: an ordinary app reaches only AOSP's own no-op / false /
 * SecurityException branches, which change nothing.  The branch that would
 * have to write OH's policy (MODIFY_DAY_NIGHT_MODE holders) throws
 * UnsupportedOperationException: OH settingsdata takes writes only with
 * ohos.permission.MANAGE_SECURE_SETTINGS, which Android apps do not hold.
 * setApplicationNightMode is real: a per-package override of this process's
 * configuration (AOSP PackageConfigurationUpdater.setNightMode), persisted
 * before it is applied.
 */
package adapter.uimode;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class UiModeLogic {

    // ---- android.app.UiModeManager constants (AOSP 17) ----
    static final int MODE_NIGHT_AUTO = 0;
    static final int MODE_NIGHT_NO = 1;
    static final int MODE_NIGHT_YES = 2;
    static final int MODE_NIGHT_CUSTOM = 3;
    static final int MODE_NIGHT_CUSTOM_TYPE_UNKNOWN = -1;
    static final int MODE_NIGHT_CUSTOM_TYPE_SCHEDULE = 0;
    static final int MODE_NIGHT_CUSTOM_TYPE_BEDTIME = 1;
    static final int MODE_ATTENTION_THEME_OVERLAY_OFF = 1000;
    static final int FORCE_INVERT_TYPE_OFF = 0;
    static final int FORCE_INVERT_TYPE_DARK = 1;
    static final int FORCE_INVERT_PACKAGE_ALLOWED = 0;
    static final int FORCE_INVERT_PACKAGE_ALWAYS_ENABLE = 1;
    static final int FORCE_INVERT_PACKAGE_ALWAYS_DISABLE = 2;
    static final int PROJECTION_TYPE_NONE = 0;
    static final int PROJECTION_TYPE_AUTOMOTIVE = 0x0001;
    static final int DEFAULT_PRIORITY = 0;
    static final float CONTRAST_DEFAULT_VALUE = 0f;

    // ---- android.content.res.Configuration constants ----
    static final int UI_MODE_TYPE_MASK = 0x0f;
    static final int UI_MODE_NIGHT_MASK = 0x30;
    static final int UI_MODE_NIGHT_UNDEFINED = 0x00;
    static final int UI_MODE_NIGHT_NO = 0x10;
    static final int UI_MODE_NIGHT_YES = 0x20;

    // ---- permissions ----
    static final String MODIFY_DAY_NIGHT_MODE = "android.permission.MODIFY_DAY_NIGHT_MODE";
    static final String ENTER_CAR_MODE_PRIORITIZED = "android.permission.ENTER_CAR_MODE_PRIORITIZED";
    static final String TOGGLE_AUTOMOTIVE_PROJECTION = "android.permission.TOGGLE_AUTOMOTIVE_PROJECTION";
    static final String READ_PROJECTION_STATE = "android.permission.READ_PROJECTION_STATE";
    static final String WRITE_SETTINGS = "android.permission.WRITE_SETTINGS";
    static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";

    static final int PER_USER_RANGE = 100000;
    static final int USER_CURRENT = -2;
    static final int USER_CURRENT_OR_SELF = -3;
    static final int ROOT_UID = 0;
    static final int SYSTEM_UID = 1000;
    static final int SHELL_UID = 2000;

    // ---- OH sources ----
    static final String OH_COLOR_MODE = "ohos.system.colorMode";
    static final String OH_DEVICE_TYPE = "const.build.characteristics";
    static final String OH_DARKMODE_MODE = "settings.uiappearance.darkmode_mode";
    static final String OH_DARKMODE_START = "settings.uiappearance.darkmode_starttime";
    static final String OH_DARKMODE_END = "settings.uiappearance.darkmode_endtime";
    // dark_mode_manager.h DarkModeMode
    static final int OH_DARK_MODE_INVALID = -1;
    static final int OH_DARK_MODE_ALWAYS_LIGHT = 0;
    static final int OH_DARK_MODE_ALWAYS_DARK = 1;
    static final int OH_DARK_MODE_CUSTOM_AUTO = 2;
    static final int OH_DARK_MODE_SUNRISE_SUNSET = 3;
    static final int MINUTES_PER_DAY = 24 * 60;
    static final long DEFAULT_CUSTOM_START_MICROS = 22L * 3600 * 1_000_000L;  // AOSP 22:00
    static final long DEFAULT_CUSTOM_END_MICROS = 6L * 3600 * 1_000_000L;     // AOSP 06:00

    /** Result of one OH settings read: the three outcomes are never merged. */
    static final class SettingRead {
        static final int PRESENT = 0, ABSENT = 1, FAILED = 2;
        final int status;
        final String value;
        final String detail;

        private SettingRead(int status, String value, String detail) {
            this.status = status;
            this.value = value;
            this.detail = detail;
        }

        static SettingRead present(String v) { return new SettingRead(PRESENT, v, null); }
        static SettingRead absent() { return new SettingRead(ABSENT, null, null); }
        static SettingRead failed(String why) { return new SettingRead(FAILED, null, why); }
    }

    /** Platform side; AndroidHost in UiModeManagerAdapter, a table in the host test. */
    interface Host {
        /** Raw value of an OH configuration key of this process; null when the key is absent. */
        String ohConfigValue(String key);
        /** Has this process received its launch configuration? */
        boolean ohConfigurationKnown();
        /** One key of OH settingsdata USER_SETTINGSDATA_<OH user of this process>. */
        SettingRead readOhUserSetting(String key);
        /** Framework bool / integer / string-array resource; throws if it cannot be read. */
        boolean frameworkBool(String name);
        int frameworkInteger(String name);
        List<String> frameworkStringArray(String name);
        int callingUid();
        int currentUserId();
        boolean hasCallingOrSelfPermission(String permission);
        /** Does packageName belong to the calling uid (AOSP doesPackageHaveCallingUid)? */
        boolean packageHasCallingUid(String packageName);
        /** This package's current application night override (Configuration night bits). */
        int loadAppNightOverride();
        /** Persist it and make it current; throws (changing nothing) if it could not be written. */
        void storeAppNightOverride(int nightBits);
        /** Re-dispatch this process's configuration with the override applied. */
        void applyAppNightOverride(int nightBits);
        void log(String message);
    }

    /**
     * What OH7 offers for the AOSP features without an OH counterpart.  Each entry
     * names the evidence; the answers below are computed from these flags.
     */
    static final class Capabilities {
        /** A contrast level the user can set (AOSP Secure.CONTRAST_LEVEL). */
        final boolean contrastLevel;
        /** A per-user "force invert colours" toggle (AOSP Secure.ACCESSIBILITY_FORCE_INVERT_COLOR_ENABLED). */
        final boolean forceInvertToggle;
        /** android.view.accessibility.Flags.forceInvertColor (the AOSP feature flag). */
        final boolean forceInvertFlag;
        /** Per-package force invert override rows (Settings.System ..._OVERRIDE_PACKAGES_TO_*). */
        final boolean forceInvertOverrideRows;
        /** A car UI mode the system can enter. */
        final boolean carMode;
        /** An automotive projection subsystem. */
        final boolean projection;

        Capabilities(boolean contrastLevel, boolean forceInvertToggle, boolean forceInvertFlag,
                boolean forceInvertOverrideRows, boolean carMode, boolean projection) {
            this.contrastLevel = contrastLevel;
            this.forceInvertToggle = forceInvertToggle;
            this.forceInvertFlag = forceInvertFlag;
            this.forceInvertOverrideRows = forceInvertOverrideRows;
            this.carMode = carMode;
            this.projection = projection;
        }

        /**
         * OH 7.0.0.39:
         *  - contrast: ui_appearance IUiAppearanceAbility.idl has only dark mode and
         *    font (weight) scale; settings_data defines no contrast key.
         *  - force invert: no OH counterpart to forced dark rendering of apps
         *    (same IDL; accessibility_config has invertColor for the whole screen,
         *    which is a display filter, not AOSP's per-app force invert).
         *  - car mode: OH ui type comes from const.build.characteristics and has no
         *    runtime switch; no car-mode service.
         *  - projection: no automotive projection service.
         */
        static final Capabilities OH7 = new Capabilities(false, false, false, false, false, false);
    }

    private final Host mHost;
    private final Capabilities mCaps;
    private final Object mLock = new Object();

    UiModeLogic(Host host, Capabilities caps) {
        mHost = host;
        mCaps = caps;
    }

    // ================================================================ applied state

    /** Applied night of this process: UI_MODE_NIGHT_YES / _NO, or UNDEFINED when unknown. */
    int appliedNightBits() {
        String v = mHost.ohConfigValue(OH_COLOR_MODE);
        // Same comparison as AppSchedulerBridge.buildConfiguration (case-insensitive).
        if ("dark".equalsIgnoreCase(v)) return UI_MODE_NIGHT_YES;
        if ("light".equalsIgnoreCase(v)) return UI_MODE_NIGHT_NO;
        return UI_MODE_NIGHT_UNDEFINED;
    }

    int getCurrentModeType(int displayId) {
        // AOSP: mCurUiMode & TYPE_MASK (display overrides come only from the
        // shell / system).  Here the type is what this process's configuration
        // carries; before the launch configuration there is nothing to report.
        if (!mHost.ohConfigurationKnown()) {
            throw new IllegalStateException("uimode: OH configuration not received yet");
        }
        return UiModeTypes.forCharacteristics(mHost.ohConfigValue(OH_DEVICE_TYPE)) & UI_MODE_TYPE_MASK;
    }

    // ================================================================ configured policy

    /** OH darkmode_mode, or OH_DARK_MODE_INVALID when the row is absent; throws on a failed read. */
    private int ohDarkModeMode() {
        SettingRead r = mHost.readOhUserSetting(OH_DARKMODE_MODE);
        if (r.status == SettingRead.ABSENT) return OH_DARK_MODE_INVALID;
        if (r.status != SettingRead.PRESENT) {
            throw new IllegalStateException("uimode: OH " + OH_DARKMODE_MODE + " unreadable: " + r.detail);
        }
        int v;
        try {
            v = Integer.parseInt(r.value.trim());
        } catch (RuntimeException e) {
            throw new IllegalStateException("uimode: OH " + OH_DARKMODE_MODE + " malformed: '" + r.value + "'");
        }
        if (v < OH_DARK_MODE_INVALID || v > OH_DARK_MODE_SUNRISE_SUNSET) {
            throw new IllegalStateException("uimode: OH " + OH_DARKMODE_MODE + " out of range: " + v);
        }
        return v;
    }

    /**
     * The value UiModeManager itself uses for "night mode not known": its
     * getNightModeFromServer returns -1 when the service is unavailable.
     */
    static final int NIGHT_MODE_UNKNOWN = -1;

    int getNightMode(int displayId) {
        final int oh;
        try {
            oh = ohDarkModeMode();
        } catch (IllegalStateException e) {
            // D1: a failed, malformed or out-of-range read is never folded into a
            // default (NO).  It is reported as UNKNOWN, the AOSP client's own value
            // for an unavailable answer, rather than thrown: an exception from an
            // in-process call would kill the caller (103 of the 106 accepted apps
            // call getNightMode) on what may be a transient OH failure (#37 R1 F2).
            mHost.log("getNightMode: " + e.getMessage() + " -> UNKNOWN (" + NIGHT_MODE_UNKNOWN + ")");
            return NIGHT_MODE_UNKNOWN;
        }
        switch (oh) {
            case OH_DARK_MODE_ALWAYS_LIGHT: return MODE_NIGHT_NO;
            case OH_DARK_MODE_ALWAYS_DARK: return MODE_NIGHT_YES;
            case OH_DARK_MODE_CUSTOM_AUTO: return MODE_NIGHT_CUSTOM;
            case OH_DARK_MODE_SUNRISE_SUNSET: return MODE_NIGHT_AUTO;
            default:
                // No policy row (OH's own "not set", -1, is the same): AOSP
                // initialises mNightMode from Secure.UI_NIGHT_MODE with the
                // default config_defaultNightMode.  Source: default.
                return mHost.frameworkInteger("config_defaultNightMode");
        }
    }

    int getNightModeCustomType() {
        enforce(MODIFY_DAY_NIGHT_MODE, "getNightModeCustomType");
        return ohDarkModeMode() == OH_DARK_MODE_CUSTOM_AUTO
                ? MODE_NIGHT_CUSTOM_TYPE_SCHEDULE : MODE_NIGHT_CUSTOM_TYPE_UNKNOWN;
    }

    /** OH minute-of-day setting as AOSP's LocalTime.toNanoOfDay() / 1000. */
    private long customTimeMicros(String key, long aospDefault) {
        SettingRead r = mHost.readOhUserSetting(key);
        if (r.status == SettingRead.ABSENT) return aospDefault;
        if (r.status != SettingRead.PRESENT) {
            throw new IllegalStateException("uimode: OH " + key + " unreadable: " + r.detail);
        }
        int minutes;
        try {
            minutes = Integer.parseInt(r.value.trim());
        } catch (RuntimeException e) {
            throw new IllegalStateException("uimode: OH " + key + " malformed: '" + r.value + "'");
        }
        if (minutes == -1) return aospDefault;   // DarkModeState default: not set
        if (minutes < 0 || minutes >= 2 * MINUTES_PER_DAY) {
            throw new IllegalStateException("uimode: OH " + key + " out of range: " + minutes);
        }
        // CheckCurrentTimeInDarkInterval: an end past 1440 is the next day.
        return (long) (minutes % MINUTES_PER_DAY) * 60L * 1_000_000L;
    }

    long getCustomNightModeStart() {
        return customTimeMicros(OH_DARKMODE_START, DEFAULT_CUSTOM_START_MICROS);
    }

    long getCustomNightModeEnd() {
        return customTimeMicros(OH_DARKMODE_END, DEFAULT_CUSTOM_END_MICROS);
    }

    boolean isUiModeLocked() {
        return mHost.frameworkBool("config_lockUiMode");
    }

    boolean isNightModeLocked() {
        return mHost.frameworkBool("config_lockDayNightMode");
    }

    // ================================================================ policy writers

    private boolean lockedWithoutPermission() {
        return isNightModeLocked() && !mHost.hasCallingOrSelfPermission(MODIFY_DAY_NIGHT_MODE);
    }

    private static UnsupportedOperationException ohPolicyWrite(String method) {
        return new UnsupportedOperationException("uimode: " + method + " would have to write OH "
                + "settings.uiappearance.darkmode_*; OH settingsdata accepts writes only with "
                + "ohos.permission.MANAGE_SECURE_SETTINGS, which Android apps do not hold");
    }

    void setNightMode(int mode) {
        int customType = mode == MODE_NIGHT_CUSTOM
                ? MODE_NIGHT_CUSTOM_TYPE_SCHEDULE : MODE_NIGHT_CUSTOM_TYPE_UNKNOWN;
        setNightModeInternal(mode, customType, "setNightMode");
    }

    void setNightModeCustomType(int customType) {
        enforce(MODIFY_DAY_NIGHT_MODE, "setNightModeCustomType");
        setNightModeInternal(MODE_NIGHT_CUSTOM, customType, "setNightModeCustomType");
    }

    private void setNightModeInternal(int mode, int customType, String method) {
        if (lockedWithoutPermission()) {
            mHost.log(method + ": night mode locked, requires MODIFY_DAY_NIGHT_MODE (AOSP no-op)");
            return;
        }
        switch (mode) {
            case MODE_NIGHT_NO:
            case MODE_NIGHT_YES:
            case MODE_NIGHT_AUTO:
                break;
            case MODE_NIGHT_CUSTOM:
                if (customType == MODE_NIGHT_CUSTOM_TYPE_SCHEDULE
                        || customType == MODE_NIGHT_CUSTOM_TYPE_BEDTIME) {
                    break;
                }
                throw new IllegalArgumentException("Can't set the custom type to " + customType);
            default:
                throw new IllegalArgumentException("Unknown mode: " + mode);
        }
        throw ohPolicyWrite(method);
    }

    void setCustomNightModeStart(long time) {
        setCustomTime(time, "setCustomNightModeStart");
    }

    void setCustomNightModeEnd(long time) {
        setCustomTime(time, "setCustomNightModeEnd");
    }

    private void setCustomTime(long time, String method) {
        if (lockedWithoutPermission()) {
            mHost.log(method + ": night mode locked, requires MODIFY_DAY_NIGHT_MODE (AOSP no-op)");
            return;
        }
        throw ohPolicyWrite(method);
    }

    boolean setNightModeActivated(boolean active) {
        return setNightModeActivatedInternal("setNightModeActivated");
    }

    boolean setNightModeActivatedForCustomMode(int customType, boolean active) {
        return setNightModeActivatedInternal("setNightModeActivatedForCustomMode");
    }

    private boolean setNightModeActivatedInternal(String method) {
        if (!mHost.hasCallingOrSelfPermission(MODIFY_DAY_NIGHT_MODE)) {
            mHost.log(method + ": requires MODIFY_DAY_NIGHT_MODE, returns false (AOSP)");
            return false;
        }
        // Holder of the permission: activation is an OH policy write that cannot
        // be made (see ohPolicyWrite); false is this API's "not activated".
        mHost.log(method + ": OH dark mode cannot be activated from an Android app, returns false");
        return false;
    }

    void setAttentionModeThemeOverlay(int type) {
        enforce(MODIFY_DAY_NIGHT_MODE, "setAttentionModeThemeOverlay");
        throw new UnsupportedOperationException(
                "uimode: OH7 has no attention-mode theme overlay (ui_appearance has dark mode only)");
    }

    int getAttentionModeThemeOverlay() {
        enforce(MODIFY_DAY_NIGHT_MODE, "getAttentionModeThemeOverlay");
        // Never set (setter is unsupported): AOSP's initial value.
        return MODE_ATTENTION_THEME_OVERLAY_OFF;
    }

    // ================================================================ application night mode

    /**
     * AOSP: validate, map to Configuration night bits (AUTO / CUSTOM = follow
     * the system, i.e. UNDEFINED), then PackageConfigurationUpdater.setNightMode
     * for the calling package, which ATMS persists and applies.  Here the
     * package is this process: persist first (the commit point), then apply.
     */
    void setApplicationNightMode(int mode) {
        final int bits;
        switch (mode) {
            case MODE_NIGHT_YES: bits = UI_MODE_NIGHT_YES; break;
            case MODE_NIGHT_NO: bits = UI_MODE_NIGHT_NO; break;
            case MODE_NIGHT_AUTO:
            case MODE_NIGHT_CUSTOM: bits = UI_MODE_NIGHT_UNDEFINED; break;
            default: throw new IllegalArgumentException("Unknown mode: " + mode);
        }
        synchronized (mLock) {
            if (mHost.loadAppNightOverride() == bits) return;
            mHost.storeAppNightOverride(bits);   // the commit point; throws: nothing changed
        }
        mHost.applyAppNightOverride(bits);
    }

    /** Current application override (night bits; UNDEFINED = follow the system). */
    int getAppNightOverride() {
        return mHost.loadAppNightOverride();
    }

    // ================================================================ car mode

    void enableCarMode(int flags, int priority, String callingPackage) {
        if (isUiModeLocked()) {
            mHost.log("enableCarMode while UI mode is locked (AOSP no-op)");
            return;
        }
        if (priority != DEFAULT_PRIORITY && !mHost.hasCallingOrSelfPermission(ENTER_CAR_MODE_PRIORITIZED)) {
            throw new SecurityException("Enabling car mode with a priority requires "
                    + "permission ENTER_CAR_MODE_PRIORITIZED");
        }
        assertLegit(callingPackage);
        if (!mCaps.carMode) {
            throw new UnsupportedOperationException(
                    "uimode: OH has no car UI mode to enter (type comes from const.build.characteristics)");
        }
        throw new IllegalStateException("uimode: car mode capability without an implementation");
    }

    void disableCarMode(int flags, String callingPackage) {
        if (isUiModeLocked()) {
            mHost.log("disableCarMode while UI mode is locked (AOSP no-op)");
            return;
        }
        // AOSP: callers other than the system and the shell must name their own package.
        int uid = mHost.callingUid();
        if (uid != SYSTEM_UID && uid != SHELL_UID) {
            assertLegit(callingPackage);
        }
        // Car mode can never have been entered (enableCarMode is unsupported),
        // so AOSP's "leave car mode" has nothing to leave.
        if (mCaps.carMode) {
            throw new IllegalStateException("uimode: car mode capability without an implementation");
        }
    }

    // ================================================================ projection

    private static void assertSingleProjectionType(int p) {
        boolean powerOfTwoOrZero = (p & p - 1) == 0;
        if (p == 0 || !powerOfTwoOrZero) {
            throw new IllegalArgumentException("Must specify exactly one projection type.");
        }
    }

    private void enforceProjectionTypePermissions(int p) {
        if ((p & PROJECTION_TYPE_AUTOMOTIVE) != 0
                && !mHost.hasCallingOrSelfPermission(TOGGLE_AUTOMOTIVE_PROJECTION)) {
            throw new SecurityException("Permission Denial: requires " + TOGGLE_AUTOMOTIVE_PROJECTION);
        }
    }

    boolean requestProjection(int projectionType, String callingPackage) {
        assertLegit(callingPackage);
        assertSingleProjectionType(projectionType);
        enforceProjectionTypePermissions(projectionType);
        if (mCaps.projection) {
            throw new IllegalStateException("uimode: projection capability without an implementation");
        }
        mHost.log("requestProjection: OH has no projection subsystem, returns false");
        return false;
    }

    boolean releaseProjection(int projectionType, String callingPackage) {
        assertLegit(callingPackage);
        assertSingleProjectionType(projectionType);
        enforceProjectionTypePermissions(projectionType);
        return false;   // nothing can be held (requestProjection never grants)
    }

    List<String> getProjectingPackages(int projectionType) {
        enforce(READ_PROJECTION_STATE, "getProjectingPackages");
        return new ArrayList<>();
    }

    int getActiveProjectionTypes() {
        enforce(READ_PROJECTION_STATE, "getActiveProjectionTypes");
        return PROJECTION_TYPE_NONE;
    }

    void enforceReadProjectionState(String method) {
        enforce(READ_PROJECTION_STATE, method);
    }

    // ================================================================ contrast / force invert

    float getContrast(int userId) {
        handleIncomingUser(userId, "getContrast");
        if (!mCaps.contrastLevel) {
            // AOSP: Secure.getFloatForUser(CONTRAST_LEVEL, CONTRAST_DEFAULT_VALUE);
            // OH has no such setting, so the row is absent for every user.
            return CONTRAST_DEFAULT_VALUE;
        }
        throw new IllegalStateException("uimode: contrast capability without a source");
    }

    /**
     * AOSP getForceInvertStateInternal: OFF unless the feature flag is on, the
     * computed night mode is on and the user's force-invert toggle is on; then DARK.
     */
    int getForceInvertState(int userId) {
        handleIncomingUser(userId, "getForceInvertState");
        if (!mCaps.forceInvertFlag) return FORCE_INVERT_TYPE_OFF;
        int night = appliedNightBits();
        if (night == UI_MODE_NIGHT_UNDEFINED) {
            throw new IllegalStateException("uimode: force invert needs the applied night mode, which is unknown");
        }
        if (night != UI_MODE_NIGHT_YES) return FORCE_INVERT_TYPE_OFF;
        if (!mCaps.forceInvertToggle) return FORCE_INVERT_TYPE_OFF;   // toggle absent = AOSP def 0
        throw new IllegalStateException("uimode: force invert toggle capability without a source");
    }

    /**
     * AOSP ForceInvertOverrideState.loadFrom: with no override rows the disable set
     * is the device blocklist (config_forceInvertPackageBlocklist), the enable set
     * empty.  OH has no such rows; AOSP would also seed the rows here, which is a
     * write this platform has no store for, so it is not done.
     */
    int getForceInvertOverrideState(int userId, String packageName) {
        assertLegit(packageName);
        handleIncomingUser(userId, "getForceInvertOverrideState");
        if (mCaps.forceInvertOverrideRows) {
            throw new IllegalStateException("uimode: force invert override rows without a source");
        }
        if (packageName == null || packageName.isEmpty()) return FORCE_INVERT_PACKAGE_ALLOWED;
        return mHost.frameworkStringArray("config_forceInvertPackageBlocklist").contains(packageName)
                ? FORCE_INVERT_PACKAGE_ALWAYS_DISABLE : FORCE_INVERT_PACKAGE_ALLOWED;
    }

    /** AOSP: null for any caller that is not the system uid. */
    List<String> getAllForceInvertAlwaysDisableApps(int userId) {
        if (!isSameApp(mHost.callingUid(), SYSTEM_UID)) return null;
        return Collections.unmodifiableList(new ArrayList<>(
                mHost.frameworkStringArray("config_forceInvertPackageBlocklist")));
    }

    /** AOSP: @EnforcePermission(WRITE_SETTINGS), then false for any caller but the system uid. */
    boolean setForceInvertOverrideState(int userId, String packageName, int newState) {
        enforce(WRITE_SETTINGS, "setForceInvertOverrideState");
        if (!isSameApp(mHost.callingUid(), SYSTEM_UID)) return false;
        throw new UnsupportedOperationException(
                "uimode: OH7 has no force invert override store");
    }

    // ================================================================ users / callers

    private static boolean isSameApp(int uid1, int uid2) {
        return uid1 % PER_USER_RANGE == uid2 % PER_USER_RANGE;
    }

    /**
     * ActivityManager.handleIncomingUser(pid, uid, userId, allowAll = false,
     * requireFull = true, name, null) as every userId-taking uimode method calls
     * it: another user needs INTERACT_ACROSS_USERS_FULL.  The request is never
     * remapped to the caller's own user.
     */
    int handleIncomingUser(int userId, String name) {
        int callingUid = mHost.callingUid();
        int callingUserId = callingUid / PER_USER_RANGE;
        if (callingUserId == userId) return userId;
        int target = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF)
                ? mHost.currentUserId() : userId;
        if (callingUid != ROOT_UID && callingUid != SYSTEM_UID && target != callingUserId
                && !mHost.hasCallingOrSelfPermission(INTERACT_ACROSS_USERS_FULL)) {
            if (userId == USER_CURRENT_OR_SELF) {
                target = callingUserId;
            } else {
                throw new SecurityException("Permission Denial: " + name + " asks to run as user "
                        + userId + " but is calling from uid " + callingUid + "; this requires "
                        + INTERACT_ACROSS_USERS_FULL);
            }
        }
        if (target < 0) {
            throw new IllegalArgumentException("Call does not support special user #" + target);
        }
        if (target != mHost.currentUserId()) {
            // Only this process's user exists on this platform; another user's
            // state is not observable, so it is not answered with ours.
            throw new IllegalArgumentException("uimode: user " + target + " does not exist here");
        }
        return target;
    }

    void assertLegit(String packageName) {
        if (!mHost.packageHasCallingUid(packageName)) {
            throw new SecurityException("Caller claimed bogus packageName: " + packageName + ".");
        }
    }

    private void enforce(String permission, String method) {
        if (!mHost.hasCallingOrSelfPermission(permission)) {
            throw new SecurityException(method + ": requires " + permission);
        }
    }
}
