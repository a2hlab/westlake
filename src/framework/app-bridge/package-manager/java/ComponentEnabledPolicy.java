/*
 * Copyright (c) 2026 OH-Adapter Project
 * Licensed under the Apache License, Version 2.0
 */

package adapter.packagemanager;

import java.util.concurrent.ConcurrentHashMap;

/**
 * Whether a manifest component is enabled for a query, as AOSP decides it, and the per-process store of the
 * component settings an app writes with setComponentEnabledSetting.
 *
 * AOSP 17 sources the rule follows:
 *   - PackageUserStateUtils.isEnabled(state, isPackageEnabled, isComponentEnabled, componentName, flags)
 *     (services/core/java/com/android/server/pm/pkg/PackageUserStateUtils.java):
 *       1. MATCH_DISABLED_COMPONENTS in the flags: enabled;
 *       2. the application's enabled setting: DISABLED / DISABLED_USER -> disabled; DISABLED_UNTIL_USED -> disabled
 *          unless MATCH_DISABLED_UNTIL_USED_COMPONENTS; DEFAULT -> the manifest's &lt;application android:enabled&gt;;
 *       3. the component's explicit setting (enabledComponents / disabledComponents);
 *       4. the manifest's android:enabled of the component.
 *   - PackageManagerService.setEnabledSettingInternalLocked: for a component only ENABLED, DISABLED and DEFAULT
 *     change anything (DEFAULT restores the manifest value); DISABLED_USER and DISABLED_UNTIL_USED are logged as an
 *     invalid component state and change nothing; any other value is an IllegalArgumentException
 *     (PackageManagerService.setEnabledSettings).
 *
 * Adapter scope: the application-level setting is not implemented (setApplicationEnabledSetting is a stub), so step 2
 * always sees DEFAULT; component settings live in this process only (PMS persists them per user), which
 * PackageManagerAdapter's setter documents.  No Android types here, so the rule is host-testable
 * (tool/tests/host_component_enabled_test.py); the constants are AOSP's (PackageManager.java).
 */
public final class ComponentEnabledPolicy {
    public static final int COMPONENT_ENABLED_STATE_DEFAULT = 0;
    public static final int COMPONENT_ENABLED_STATE_ENABLED = 1;
    public static final int COMPONENT_ENABLED_STATE_DISABLED = 2;
    public static final int COMPONENT_ENABLED_STATE_DISABLED_USER = 3;
    public static final int COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED = 4;
    public static final long MATCH_DISABLED_COMPONENTS = 0x00000200L;
    public static final long MATCH_DISABLED_UNTIL_USED_COMPONENTS = 0x00008000L;

    /** Result of a component write, for the caller's log line. */
    public enum Write { STORED, RESTORED, IGNORED_INVALID_FOR_COMPONENT }

    private static final ConcurrentHashMap<String, Integer> sComponentState = new ConcurrentHashMap<>();

    private ComponentEnabledPolicy() {}

    /** Key of a component: ComponentName.flattenToShortString() of (pkg, cls). */
    public static String key(String pkg, String cls) {
        if (pkg == null || cls == null) return null;
        String shortCls = cls.startsWith(pkg) && cls.length() > pkg.length() && cls.charAt(pkg.length()) == '.'
                ? cls.substring(pkg.length()) : cls;
        return pkg + "/" + shortCls;
    }

    /**
     * setComponentEnabledSetting for one component, as PMS applies it.
     * @throws IllegalArgumentException for a value that is not one of the five COMPONENT_ENABLED_STATE_* values
     */
    public static Write set(String key, int newState) {
        switch (newState) {
            case COMPONENT_ENABLED_STATE_ENABLED:
            case COMPONENT_ENABLED_STATE_DISABLED:
                sComponentState.put(key, newState);
                return Write.STORED;
            case COMPONENT_ENABLED_STATE_DEFAULT:
                sComponentState.remove(key);
                return Write.RESTORED;
            case COMPONENT_ENABLED_STATE_DISABLED_USER:
            case COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED:
                return Write.IGNORED_INVALID_FOR_COMPONENT;
            default:
                throw new IllegalArgumentException("Invalid new component state: " + newState);
        }
    }

    /** Result of checkWrite when nothing is thrown. */
    public enum WriteCheck { OK, SKIP_CLASS_MISSING }

    /** Android 4.1 (JELLY_BEAN): from this targetSdk on an unknown component class is an error, not a skip. */
    static final int JELLY_BEAN = 16;

    /**
     * The checks PackageManagerService.setEnabledSettings makes for one component write, in its order:
     *   1. the state is one of the five COMPONENT_ENABLED_STATE_* values, else IllegalArgumentException;
     *   2. a component of another package needs CHANGE_COMPONENT_ENABLED_STATE, which apps do not hold
     *      -> SecurityException("Attempt to change component state; ...");
     *   3. an unknown package -> IllegalArgumentException("Unknown component: ...");
     *   4. a class the package does not declare: targetSdk >= 16 -> IllegalArgumentException("Component class ...
     *      does not exist in ..."); older apps -> the write is skipped (logged).
     * A ComponentName(pkg, ".Foo") names the class ".Foo", which no package declares, so it fails 4 as in AOSP.
     */
    public static WriteCheck checkWrite(String callerPkg, String pkg, String cls, boolean packageKnown,
            boolean classDeclared, int targetSdk, int newState, String describe) {
        if (newState < COMPONENT_ENABLED_STATE_DEFAULT || newState > COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED) {
            throw new IllegalArgumentException("Invalid new component state: " + newState);
        }
        if (callerPkg == null || !callerPkg.equals(pkg)) {
            throw new SecurityException("Attempt to change component state; " + describe);
        }
        if (!packageKnown) {
            throw new IllegalArgumentException("Unknown component: " + pkg + "/" + cls);
        }
        if (!classDeclared) {
            if (targetSdk >= JELLY_BEAN) {
                throw new IllegalArgumentException("Component class " + cls + " does not exist in " + pkg);
            }
            return WriteCheck.SKIP_CLASS_MISSING;
        }
        return WriteCheck.OK;
    }

    /** setComponentEnabledSettings refuses a list naming one component twice (before any write). */
    public static void checkNoDuplicates(java.util.List<String> keys) {
        java.util.Set<String> seen = new java.util.HashSet<>();
        for (String k : keys) {
            if (!seen.add(k)) throw new IllegalArgumentException("The component " + k + " is duplicated");
        }
    }

    /** getComponentEnabledSetting: the explicit setting, or DEFAULT when none was written. */
    public static int get(String key) {
        Integer v = key == null ? null : sComponentState.get(key);
        return v != null ? v : COMPONENT_ENABLED_STATE_DEFAULT;
    }

    /**
     * PackageUserStateUtils.isEnabled with the application-level setting at DEFAULT.
     * @param appEnabled       manifest &lt;application android:enabled&gt; (ApplicationInfo.enabled)
     * @param componentEnabled manifest android:enabled of the component (ComponentInfo.enabled)
     * @param key              key(pkg, className) of the component
     */
    public static boolean isEnabled(boolean appEnabled, boolean componentEnabled, String key, long flags) {
        if ((flags & MATCH_DISABLED_COMPONENTS) != 0) return true;
        if (!appEnabled) return false;
        Integer explicit = key == null ? null : sComponentState.get(key);
        if (explicit != null) return explicit == COMPONENT_ENABLED_STATE_ENABLED;
        return componentEnabled;
    }

    /** Test hook: forget every component setting of this process. */
    static void clearForTest() {
        sComponentState.clear();
    }
}
