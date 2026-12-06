#!/usr/bin/env python3
"""Host test of the uimode service logic (adapter.uimode.UiModeLogic, UiModeTypes,
adapter.activity.AppNightOverride).

UiModeLogic has no Android types: the platform side is its Host interface, replaced
here by a table of OH configuration values, OH settings reads (present / absent /
failed, kept apart), framework resources, granted permissions and the application
night override store.  The checks are AOSP 17 UiModeManagerService semantics as the
adapter mirrors them (doc/design/sub-service/uimode_adapter_design_v3.html):
applied state only from ohos.system.colorMode, policy only from OH darkmode
settings, absent -> AOSP default, failed / malformed -> UNKNOWN (-1) for getNightMode and
IllegalStateException for the other policy getters, the ordinary
caller's AOSP no-op / false / SecurityException branches, the privileged OH write
branch -> UnsupportedOperationException, per-user rules, the capability table, and
setApplicationNightMode (persist, then apply).  AppNightOverride.apply is checked
over every uiMode value to show configurations without an override are untouched.

--selftest-mutations applies the MUTATIONS below one at a time to a copy of the
sources; each must make this test fail, or the run fails.  The list contains the
three implementations the #136 R2 reviewer showed passing the old suite (fixed-OFF
force invert, removed failure handling of a write, fixed custom-end default) and one
per method group.

Compiling UiModeManagerAdapter against the real framework is the jar build's job;
the device run covers the route.

JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 under ~/aosp or
~/aosp, else PATH.
Run: python3 tool/tests/host_uimode_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
SRCS = {
    'adapter/uimode/UiModeLogic.java': ROOT / 'src/framework/app-bridge/uimode/java/UiModeLogic.java',
    'adapter/uimode/UiModeTypes.java': ROOT / 'src/framework/app-bridge/uimode/java/UiModeTypes.java',
    'adapter/activity/AppNightOverride.java': ROOT / 'src/framework/app-bridge/activity/java/AppNightOverride.java',
    'adapter/contentprovider/OhSettingRead.java': ROOT / 'src/framework/app-bridge/contentprovider/java/OhSettingRead.java',
}


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    plat = 'darwin-arm64' if sys.platform == 'darwin' else 'linux-x86'
    for base in (Path.home() / 'aosp', Path.home() / 'aosp'):
        for p in (base / 'prebuilts/jdk/jdk21' / plat / 'bin',):
            if (p / 'javac').exists():
                return p
    return Path(shutil.which('javac')).parent


TEST = r'''
package adapter.uimode;

import adapter.activity.AppNightOverride;
import adapter.contentprovider.OhSettingRead;
import java.util.*;

public class UiModeHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) {
        n++;
        if (!ok) fails++;
        System.out.println((ok ? "PASS  " : "FAIL  ") + what);
    }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Call { Object run(); }
    /** The call must throw exactly type t (not a subclass of another expected type). */
    static void throwsT(Class<? extends Throwable> t, Call c, String what) {
        try {
            Object r = c.run();
            check(false, what + "  returned " + r + " instead of " + t.getSimpleName());
        } catch (Throwable e) {
            check(e.getClass() == t, what + (e.getClass() == t ? "" : "  threw " + e));
        }
    }

    static final class FakeHost implements UiModeLogic.Host {
        final Map<String, String> config = new HashMap<>();
        boolean configKnown = true;
        final Map<String, UiModeLogic.SettingRead> settings = new HashMap<>();
        final List<String> settingReads = new ArrayList<>();
        final Map<String, Object> res = new HashMap<>();
        final Set<String> granted = new HashSet<>();
        final Set<String> ownPackages = new HashSet<>(Set.of("com.me"));
        int callingUid = 10123;          // user 0
        int currentUser = 0;
        int override = UiModeLogic.UI_MODE_NIGHT_UNDEFINED;
        boolean storeFails = false;
        final List<Integer> stored = new ArrayList<>();
        final List<Integer> applied = new ArrayList<>();
        final List<String> logs = new ArrayList<>();
        FakeHost() {
            res.put("config_lockUiMode", false);
            res.put("config_lockDayNightMode", true);
            res.put("config_defaultNightMode", 1);
            res.put("config_forceInvertPackageBlocklist", List.of("com.blocked"));
        }
        public String ohConfigValue(String k) { return config.get(k); }
        public boolean ohConfigurationKnown() { return configKnown; }
        public UiModeLogic.SettingRead readOhUserSetting(String k) {
            settingReads.add(k);
            UiModeLogic.SettingRead r = settings.get(k);
            return r != null ? r : UiModeLogic.SettingRead.absent();
        }
        public boolean frameworkBool(String name) { return (Boolean) need(name); }
        public int frameworkInteger(String name) { return (Integer) need(name); }
        @SuppressWarnings("unchecked")
        public List<String> frameworkStringArray(String name) { return (List<String>) need(name); }
        private Object need(String name) {
            Object v = res.get(name);
            if (v == null) throw new RuntimeException("NotFound " + name);
            return v;
        }
        public int callingUid() { return callingUid; }
        public int currentUserId() { return currentUser; }
        public boolean hasCallingOrSelfPermission(String p) { return granted.contains(p); }
        public boolean packageHasCallingUid(String p) { return p != null && ownPackages.contains(p); }
        public int loadAppNightOverride() { return override; }
        public void storeAppNightOverride(int bits) {
            if (storeFails) throw new IllegalStateException("store failed");
            stored.add(bits);
            override = bits;
        }
        public void applyAppNightOverride(int bits) { applied.add(bits); }
        public void log(String m) { logs.add(m); }
    }

    /** AppSchedulerBridge.buildConfiguration's uiMode block as it was before this PR (c9e3f9c3), verbatim logic. */
    static int legacyUiMode(String colorMode, String devType) {
        int uiMode = 0x01;                                   // UI_MODE_TYPE_NORMAL
        if ("dark".equalsIgnoreCase(colorMode)) uiMode |= 0x20; else uiMode |= 0x10;
        if (devType != null && !devType.isEmpty()) {
            int typeMask;
            switch (devType.toLowerCase()) {
                case "watch": typeMask = 0x06; break;
                case "tv":    typeMask = 0x04; break;
                case "car":   typeMask = 0x03; break;
                case "vr":    typeMask = 0x07; break;
                case "desktop": typeMask = 0x02; break;
                default:      typeMask = 0x01; break;
            }
            uiMode = (uiMode & ~0x0f) | typeMask;
        }
        return uiMode;
    }

    static UiModeLogic.SettingRead present(String v) { return UiModeLogic.SettingRead.present(v); }
    static UiModeLogic.SettingRead absent() { return UiModeLogic.SettingRead.absent(); }
    static UiModeLogic.SettingRead failed() { return UiModeLogic.SettingRead.failed("denied"); }

    static final UiModeLogic.Capabilities OH7 = UiModeLogic.Capabilities.OH7;
    static UiModeLogic logic(FakeHost h) { return new UiModeLogic(h, OH7); }

    static final String MODE = UiModeLogic.OH_DARKMODE_MODE;
    static final String START = UiModeLogic.OH_DARKMODE_START;
    static final String END = UiModeLogic.OH_DARKMODE_END;
    static final String M = UiModeLogic.MODIFY_DAY_NIGHT_MODE;

    public static void main(String[] a) throws Exception {
        // ---------------- applied state: colorMode raw value only
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            h.config.put("ohos.system.colorMode", "dark");
            eq(l.appliedNightBits(), 0x20, "applied: colorMode dark -> NIGHT_YES");
            h.config.put("ohos.system.colorMode", "light");
            eq(l.appliedNightBits(), 0x10, "applied: colorMode light -> NIGHT_NO");
            h.config.remove("ohos.system.colorMode");
            eq(l.appliedNightBits(), 0x00, "applied: colorMode missing -> UNDEFINED (never NO)");
            h.config.put("ohos.system.colorMode", "auto");
            eq(l.appliedNightBits(), 0x00, "applied: colorMode auto -> UNDEFINED");
            h.config.put("ohos.system.colorMode", "DARK ");
            eq(l.appliedNightBits(), 0x00, "applied: unrecognised spelling -> UNDEFINED");
            h.config.put("ohos.system.colorMode", "Dark");
            eq(l.appliedNightBits(), 0x20, "applied: case-insensitive like buildConfiguration");
        }
        // ---------------- getCurrentModeType: const.build.characteristics, shared mapping
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            h.config.put("const.build.characteristics", "default");
            eq(l.getCurrentModeType(0), 1, "type: default (device value) -> NORMAL");
            h.config.put("const.build.characteristics", "car");
            eq(l.getCurrentModeType(0), 3, "type: car -> CAR");
            h.config.put("const.build.characteristics", "tv");
            eq(l.getCurrentModeType(7), 4, "type: tv -> TELEVISION (any display)");
            h.config.put("const.build.characteristics", "watch");
            eq(l.getCurrentModeType(0), 6, "type: watch -> WATCH");
            h.config.put("const.build.characteristics", "desktop");
            eq(l.getCurrentModeType(0), 2, "type: desktop -> DESK");
            h.config.put("const.build.characteristics", "vr");
            eq(l.getCurrentModeType(0), 7, "type: vr -> VR_HEADSET");
            h.config.remove("const.build.characteristics");
            eq(l.getCurrentModeType(0), 1, "type: missing -> NORMAL, as the delivered Configuration");
            h.configKnown = false;
            throwsT(IllegalStateException.class, () -> l.getCurrentModeType(0), "type: before launch configuration -> ISE");
            eq(UiModeTypes.forCharacteristics("Car"), 3, "UiModeTypes: case-insensitive like the old converter");
        }
        // ---------------- getNightMode: policy from OH darkmode_mode (D1)
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            h.settings.put(MODE, present("0")); eq(l.getNightMode(0), UiModeLogic.MODE_NIGHT_NO, "policy: OH 0 -> NO");
            h.settings.put(MODE, present("1")); eq(l.getNightMode(0), UiModeLogic.MODE_NIGHT_YES, "policy: OH 1 -> YES");
            h.settings.put(MODE, present("2")); eq(l.getNightMode(0), UiModeLogic.MODE_NIGHT_CUSTOM, "policy: OH 2 -> CUSTOM");
            h.settings.put(MODE, present("3")); eq(l.getNightMode(0), UiModeLogic.MODE_NIGHT_AUTO, "policy: OH 3 -> AUTO");
            h.config.put("ohos.system.colorMode", "dark");
            h.settings.put(MODE, present("0"));
            eq(l.getNightMode(0), UiModeLogic.MODE_NIGHT_NO, "policy: not replaced by contradicting applied state");
            h.settings.put(MODE, absent());
            h.res.put("config_defaultNightMode", 2);
            eq(l.getNightMode(0), 2, "policy: absent -> config_defaultNightMode read at runtime (not hard-coded)");
            h.res.put("config_defaultNightMode", 1);
            eq(l.getNightMode(0), 1, "policy: absent -> config_defaultNightMode (1)");
            h.settings.put(MODE, present("-1"));
            eq(l.getNightMode(0), 1, "policy: OH -1 (its own 'not set') -> default");
            h.settings.put(MODE, failed());
            eq(l.getNightMode(0), -1, "policy: read FAILED -> UNKNOWN (-1), not default, not thrown");
            h.res.put("config_defaultNightMode", 2);
            eq(l.getNightMode(0), -1, "policy: read FAILED -> UNKNOWN whatever the default");
            h.res.put("config_defaultNightMode", 1);
            check(h.logs.stream().anyMatch(m -> m.contains("UNKNOWN")), "policy: failure reason logged");
            h.settings.put(MODE, present("abc"));
            eq(l.getNightMode(0), -1, "policy: malformed -> UNKNOWN");
            h.settings.put(MODE, present(null));
            eq(l.getNightMode(0), -1, "policy: stored NULL (PRESENT, null value) -> UNKNOWN, as '' was");
            h.settings.put(MODE, present("7"));
            eq(l.getNightMode(0), -1, "policy: out of range above -> UNKNOWN");
            h.settings.put(MODE, present("-2"));
            eq(l.getNightMode(0), -1, "policy: out of range below (-2) -> UNKNOWN");
            h.settings.put(MODE, present(""));
            eq(l.getNightMode(0), -1, "policy: empty value (OH NULL cell) -> UNKNOWN, not 'not set'");
            h.settings.put(MODE, absent());
            h.res.remove("config_defaultNightMode");
            throwsT(RuntimeException.class, () -> l.getNightMode(0), "policy: default resource unreadable -> throws");
        }
        // ---------------- getNightModeCustomType: permission, then policy
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            throwsT(SecurityException.class, () -> l.getNightModeCustomType(), "customType: no MODIFY_DAY_NIGHT_MODE -> SE");
            h.granted.add(M);
            h.settings.put(MODE, present("2"));
            eq(l.getNightModeCustomType(), 0, "customType: OH custom auto -> SCHEDULE");
            h.settings.put(MODE, present("1"));
            eq(l.getNightModeCustomType(), -1, "customType: other mode -> UNKNOWN");
            h.settings.put(MODE, failed());
            throwsT(IllegalStateException.class, () -> l.getNightModeCustomType(), "customType: read FAILED -> ISE");
        }
        // ---------------- custom start / end
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            eq(l.getCustomNightModeStart(), 22L * 3600_000_000L, "start: absent -> AOSP 22:00");
            eq(l.getCustomNightModeEnd(), 6L * 3600_000_000L, "end: absent -> AOSP 06:00");
            h.settings.put(START, present("1260"));
            eq(l.getCustomNightModeStart(), 21L * 3600_000_000L, "start: OH 1260 min -> 21:00");
            h.settings.put(END, present("420"));
            eq(l.getCustomNightModeEnd(), 7L * 3600_000_000L, "end: OH 420 min -> 07:00");
            h.settings.put(END, present("1860"));
            eq(l.getCustomNightModeEnd(), 7L * 3600_000_000L, "end: OH 1860 (next day) -> 07:00");
            h.settings.put(END, present("-1"));
            eq(l.getCustomNightModeEnd(), 6L * 3600_000_000L, "end: OH -1 (not set) -> AOSP default");
            h.settings.put(END, failed());
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeEnd(), "end: read FAILED -> ISE");
            h.settings.put(START, failed());
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeStart(), "start: read FAILED -> ISE, not 22:00");
            h.settings.put(END, present("2880"));
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeEnd(), "end: 2880 (past the next day) -> ISE");
            h.settings.put(END, present("2879"));
            eq(l.getCustomNightModeEnd(), 1439L * 60_000_000L, "end: 2879 -> 23:59 next day");
            h.settings.put(START, present("x"));
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeStart(), "start: malformed -> ISE");
            h.settings.put(START, present("-2"));
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeStart(), "start: -2 (negative, not OH's -1) -> ISE");
            h.settings.put(START, present(""));
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeStart(), "start: empty value (NULL cell) -> ISE");
            h.settings.put(START, present("4000"));
            throwsT(IllegalStateException.class, () -> l.getCustomNightModeStart(), "start: out of range -> ISE");
        }
        // ---------------- locks
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            eq(l.isNightModeLocked(), true, "lock: config_lockDayNightMode");
            eq(l.isUiModeLocked(), false, "lock: config_lockUiMode");
            h.res.put("config_lockUiMode", true);
            eq(l.isUiModeLocked(), true, "lock: follows the resource");
        }
        // ---------------- policy writers
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            h.settingReads.clear();
            l.setNightMode(UiModeLogic.MODE_NIGHT_YES);
            check(h.logs.size() == 1 && h.stored.isEmpty() && h.applied.isEmpty(),
                    "setNightMode: ordinary caller, locked -> AOSP no-op, nothing written");
            l.setNightMode(99);
            check(true, "setNightMode: locked ordinary caller returns before validation (AOSP order)");
            l.setCustomNightModeStart(1000L);
            l.setCustomNightModeEnd(1000L);
            check(h.stored.isEmpty(), "setCustomNightMode*: ordinary caller, locked -> AOSP no-op");
            eq(l.setNightModeActivated(true), false, "setNightModeActivated: no permission -> false");
            eq(l.setNightModeActivatedForCustomMode(0, true), false, "setNightModeActivatedForCustomMode: no permission -> false");
            throwsT(SecurityException.class, () -> { l.setNightModeCustomType(0); return null; }, "setNightModeCustomType: no permission -> SE");
            h.granted.add(M);
            throwsT(UnsupportedOperationException.class, () -> { l.setNightMode(UiModeLogic.MODE_NIGHT_YES); return null; },
                    "setNightMode: permission holder -> UOE (OH write impossible), not a silent success");
            throwsT(IllegalArgumentException.class, () -> { l.setNightMode(42); return null; }, "setNightMode: unknown mode -> IAE");
            throwsT(UnsupportedOperationException.class, () -> { l.setNightModeCustomType(1); return null; }, "setNightModeCustomType BEDTIME -> UOE");
            throwsT(IllegalArgumentException.class, () -> { l.setNightModeCustomType(5); return null; }, "setNightModeCustomType bad type -> IAE");
            throwsT(UnsupportedOperationException.class, () -> { l.setCustomNightModeStart(0L); return null; }, "setCustomNightModeStart: holder -> UOE");
            throwsT(UnsupportedOperationException.class, () -> { l.setCustomNightModeEnd(0L); return null; }, "setCustomNightModeEnd: holder -> UOE");
            eq(l.setNightModeActivated(true), false, "setNightModeActivated: holder -> false (cannot activate OH)");
            eq(l.setNightModeActivatedForCustomMode(1, true), false, "setNightModeActivatedForCustomMode: holder -> false (no fake success)");
            FakeHost u = new FakeHost(); UiModeLogic lu = logic(u);
            u.res.put("config_lockDayNightMode", false);
            throwsT(UnsupportedOperationException.class, () -> { lu.setNightMode(UiModeLogic.MODE_NIGHT_NO); return null; },
                    "setNightMode: unlocked device, ordinary caller -> UOE (no lock no-op)");
        }
        // ---------------- attention overlay
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            throwsT(SecurityException.class, () -> l.getAttentionModeThemeOverlay(), "attention get: no permission -> SE");
            throwsT(SecurityException.class, () -> { l.setAttentionModeThemeOverlay(1001); return null; }, "attention set: no permission -> SE");
            h.granted.add(M);
            eq(l.getAttentionModeThemeOverlay(), 1000, "attention get: AOSP initial OFF");
            throwsT(UnsupportedOperationException.class, () -> { l.setAttentionModeThemeOverlay(1001); return null; }, "attention set: holder -> UOE");
        }
        // ---------------- setApplicationNightMode (D2)
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_YES);
            eq(h.stored, List.of(0x20), "appNight: YES persisted as NIGHT_YES");
            eq(h.applied, List.of(0x20), "appNight: then applied");
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_YES);
            eq(h.applied.size(), 1, "appNight: same value -> nothing re-dispatched");
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_NO);
            eq(h.override, 0x10, "appNight: NO -> NIGHT_NO");
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_AUTO);
            eq(h.override, 0x00, "appNight: AUTO -> follow the system (UNDEFINED)");
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_YES);
            l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_CUSTOM);
            eq(h.override, 0x00, "appNight: CUSTOM -> follow the system (UNDEFINED)");
            throwsT(IllegalArgumentException.class, () -> { l.setApplicationNightMode(9); return null; }, "appNight: unknown -> IAE");
            int appliedBefore = h.applied.size();
            h.storeFails = true;
            throwsT(IllegalStateException.class, () -> { l.setApplicationNightMode(UiModeLogic.MODE_NIGHT_YES); return null; },
                    "appNight: store failure -> ISE");
            eq(h.applied.size(), appliedBefore, "appNight: store failure -> nothing applied");
            eq(h.override, 0x00, "appNight: store failure -> override unchanged");
            eq(l.getAppNightOverride(), 0x00, "appNight: getter reads the store");
        }
        // ---------------- AppNightOverride: apply leaves other configurations untouched; persistence
        {
            boolean untouched = true;
            for (int u = 0; u < 256; u++) if (AppNightOverride.apply(u, 0x00) != u) untouched = false;
            check(untouched, "AppNightOverride.apply: no override -> every uiMode unchanged (other apps' configuration)");
            eq(AppNightOverride.apply(0x11, 0x20), 0x21, "AppNightOverride.apply: YES over day keeps type");
            eq(AppNightOverride.apply(0x24, 0x10), 0x14, "AppNightOverride.apply: NO over night keeps type");
            java.nio.file.Path dir = java.nio.file.Files.createTempDirectory("appnight");
            eq(AppNightOverride.loadAtBind(dir.toString()), null, "AppNightOverride: no file -> no note");
            eq(AppNightOverride.current(), 0x00, "AppNightOverride: no file -> UNDEFINED");
            AppNightOverride.store(0x20);
            eq(AppNightOverride.current(), 0x20, "AppNightOverride: store makes it current");
            AppNightOverride.loadAtBind(dir.toString());
            eq(AppNightOverride.current(), 0x20, "AppNightOverride: survives a restart (bind reload)");
            java.nio.file.Files.writeString(dir.resolve(".oh_adapter_app_night_mode"), "garbage");
            check(AppNightOverride.loadAtBind(dir.toString()) != null && AppNightOverride.current() == 0x00,
                    "AppNightOverride: corrupt file -> reported, follow the system");
            boolean threw = false;
            try { AppNightOverride.store(0x33); } catch (IllegalArgumentException | IllegalStateException e) { threw = true; }
            check(threw && AppNightOverride.current() == 0x00, "AppNightOverride: invalid bits rejected, unchanged");
            AppNightOverride.loadAtBind(null);
            threw = false;
            try { AppNightOverride.store(0x10); } catch (IllegalStateException e) { threw = true; }
            check(threw && AppNightOverride.current() == 0x00, "AppNightOverride: no data dir -> store throws, unchanged");
            java.nio.file.Path ro = java.nio.file.Files.createTempDirectory("appnight-ro");
            AppNightOverride.loadAtBind(ro.toString());
            ro.toFile().setWritable(false);
            threw = false;
            try { AppNightOverride.store(0x10); } catch (IllegalStateException e) { threw = true; }
            ro.toFile().setWritable(true);
            check(threw && AppNightOverride.current() == 0x00, "AppNightOverride: unwritable dir -> store throws, unchanged");
        }
        // ---------------- car mode
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            throwsT(UnsupportedOperationException.class, () -> { l.enableCarMode(0, 0, "com.me"); return null; },
                    "enableCarMode: OH has no car mode -> UOE (no fake success)");
            throwsT(SecurityException.class, () -> { l.enableCarMode(0, 5, "com.me"); return null; },
                    "enableCarMode: priority without ENTER_CAR_MODE_PRIORITIZED -> SE");
            throwsT(SecurityException.class, () -> { l.enableCarMode(0, 0, "com.other"); return null; },
                    "enableCarMode: bogus package -> SE");
            h.res.put("config_lockUiMode", true);
            l.enableCarMode(0, 0, "com.me");
            check(true, "enableCarMode: UI mode locked -> AOSP no-op");
            h.res.put("config_lockUiMode", false);
            l.disableCarMode(0, "com.me");
            check(true, "disableCarMode: own package, never entered -> no-op");
            throwsT(SecurityException.class, () -> { l.disableCarMode(0, "com.other"); return null; }, "disableCarMode: bogus package -> SE (AOSP assertLegit)");
            throwsT(SecurityException.class, () -> { l.disableCarMode(0, null); return null; }, "disableCarMode: no package from an app -> SE");
            h.callingUid = 2000;
            l.disableCarMode(0, null);
            check(true, "disableCarMode: shell caller needs no package");
            h.callingUid = 10123;
        }
        // ---------------- projection
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            throwsT(SecurityException.class, () -> l.requestProjection(1, "com.me"), "requestProjection: no TOGGLE_AUTOMOTIVE_PROJECTION -> SE");
            throwsT(IllegalArgumentException.class, () -> l.requestProjection(3, "com.me"), "requestProjection: two types -> IAE");
            throwsT(SecurityException.class, () -> l.requestProjection(1, "com.other"), "requestProjection: bogus package -> SE");
            throwsT(SecurityException.class, () -> l.releaseProjection(1, "com.me"), "releaseProjection: no TOGGLE_AUTOMOTIVE_PROJECTION -> SE");
            throwsT(IllegalArgumentException.class, () -> l.releaseProjection(3, "com.me"), "releaseProjection: two types -> IAE");
            throwsT(SecurityException.class, () -> l.releaseProjection(1, "com.other"), "releaseProjection: bogus package -> SE");
            throwsT(IllegalArgumentException.class, () -> l.requestProjection(0, "com.me"), "requestProjection: type 0 -> IAE");
            h.granted.add(UiModeLogic.TOGGLE_AUTOMOTIVE_PROJECTION);
            eq(l.requestProjection(1, "com.me"), false, "requestProjection: holder -> false (no projection subsystem)");
            eq(l.releaseProjection(1, "com.me"), false, "releaseProjection: nothing held -> false");
            throwsT(SecurityException.class, () -> l.getProjectingPackages(-1), "getProjectingPackages: no READ_PROJECTION_STATE -> SE");
            throwsT(SecurityException.class, () -> l.getActiveProjectionTypes(), "getActiveProjectionTypes: no READ_PROJECTION_STATE -> SE");
            h.granted.add(UiModeLogic.READ_PROJECTION_STATE);
            eq(l.getProjectingPackages(-1), List.of(), "getProjectingPackages: empty");
            eq(l.getActiveProjectionTypes(), 0, "getActiveProjectionTypes: NONE");
        }
        // ---------------- contrast / force invert: derived from the capability table
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            eq(l.getContrast(0), 0f, "contrast: OH7 has no contrast level -> AOSP absent default 0");
            UiModeLogic withContrast = new UiModeLogic(h, new UiModeLogic.Capabilities(true, false, false, false, false, false));
            throwsT(IllegalStateException.class, () -> withContrast.getContrast(0),
                    "contrast: capability present but no source -> ISE (derived, not a constant)");
            h.config.put("ohos.system.colorMode", "dark");
            eq(l.getForceInvertState(0), 0, "forceInvert: OH7 flag off -> OFF");
            UiModeLogic flagOn = new UiModeLogic(h, new UiModeLogic.Capabilities(false, false, true, false, false, false));
            eq(flagOn.getForceInvertState(0), 0, "forceInvert: flag on, night, toggle absent -> OFF (AOSP def 0)");
            h.config.put("ohos.system.colorMode", "light");
            eq(flagOn.getForceInvertState(0), 0, "forceInvert: flag on, day -> OFF");
            h.config.remove("ohos.system.colorMode");
            throwsT(IllegalStateException.class, () -> flagOn.getForceInvertState(0), "forceInvert: flag on, applied night unknown -> ISE");
            h.config.put("ohos.system.colorMode", "dark");
            UiModeLogic toggleOn = new UiModeLogic(h, new UiModeLogic.Capabilities(false, true, true, false, false, false));
            throwsT(IllegalStateException.class, () -> toggleOn.getForceInvertState(0), "forceInvert: toggle capability without source -> ISE");
            eq(l.getForceInvertOverrideState(0, "com.me"), 0, "forceInvertOverride: own package -> ALLOWED");
            h.ownPackages.add("com.blocked");
            eq(l.getForceInvertOverrideState(0, "com.blocked"), 2, "forceInvertOverride: device blocklist -> ALWAYS_DISABLE");
            throwsT(SecurityException.class, () -> l.getForceInvertOverrideState(0, "com.other"), "forceInvertOverride: bogus package -> SE");
            eq(l.getAllForceInvertAlwaysDisableApps(0), null, "allAlwaysDisable: non-system caller -> null (AOSP)");
            h.callingUid = 1000;
            eq(l.getAllForceInvertAlwaysDisableApps(0), List.of("com.blocked"), "allAlwaysDisable: system uid -> blocklist");
            h.callingUid = 10123;
            throwsT(SecurityException.class, () -> l.setForceInvertOverrideState(0, "com.me", 1), "setForceInvertOverride: no WRITE_SETTINGS -> SE");
            h.granted.add(UiModeLogic.WRITE_SETTINGS);
            eq(l.setForceInvertOverrideState(0, "com.me", 1), false, "setForceInvertOverride: non-system caller -> false (AOSP)");
        }
        // ---------------- users: never remapped
        {
            FakeHost h = new FakeHost(); UiModeLogic l = logic(h);
            eq(l.handleIncomingUser(0, "t"), 0, "user: own user");
            throwsT(SecurityException.class, () -> l.getContrast(10), "user: other user without INTERACT_ACROSS_USERS_FULL -> SE");
            throwsT(SecurityException.class, () -> l.getForceInvertState(10), "user: forceInvert other user -> SE");
            eq(l.handleIncomingUser(-3, "t"), 0, "user: CURRENT_OR_SELF -> own user");
            eq(l.handleIncomingUser(-2, "t"), 0, "user: CURRENT (= own user here)");
            h.granted.add(UiModeLogic.INTERACT_ACROSS_USERS_FULL);
            throwsT(IllegalArgumentException.class, () -> l.getContrast(10), "user: other user with permission -> IAE (not answered with ours)");
        }
        // ---------------- native settings read result (OhSettingRead.fromNative)
        {
            OhSettingRead r = OhSettingRead.fromNative(new String[] {"0", "1", null});
            check(r.status == OhSettingRead.PRESENT && "1".equals(r.value), "fromNative: PRESENT with value");
            r = OhSettingRead.fromNative(new String[] {"0", "", "rows=2 cols=VALUE types=NULL,STRING"});
            check(r.status == OhSettingRead.PRESENT && "".equals(r.value)
                    && "rows=2 cols=VALUE types=NULL,STRING".equals(r.detail), "fromNative: PRESENT keeps the native shape");
            r = OhSettingRead.fromNative(new String[] {"3", null, "rows=1 cols=VALUE types=NULL"});
            check(r.status == OhSettingRead.PRESENT && r.value == null && "rows=1 cols=VALUE types=NULL".equals(r.detail),
                    "fromNative: SETTING_PRESENT_NULL -> PRESENT with a null value");
            eq(OhSettingRead.fromNative(new String[] {"1", null, null}).status, OhSettingRead.ABSENT, "fromNative: ABSENT");
            r = OhSettingRead.fromNative(new String[] {"2", null, "business error 401"});
            check(r.status == OhSettingRead.FAILED && r.detail.contains("401"), "fromNative: FAILED keeps the native reason");
            eq(OhSettingRead.fromNative(new String[] {"0", null, null}).status, OhSettingRead.FAILED, "fromNative: PRESENT without value -> FAILED");
            eq(OhSettingRead.fromNative(null).status, OhSettingRead.FAILED, "fromNative: null -> FAILED");
            eq(OhSettingRead.fromNative(new String[] {"7", "x", null}).status, OhSettingRead.FAILED, "fromNative: unknown status -> FAILED");
            eq(OhSettingRead.fromNative(new String[] {"x", "x", null}).status, OhSettingRead.FAILED, "fromNative: malformed status -> FAILED");
            eq(OhSettingRead.fromNative(new String[] {"1", null}).status, OhSettingRead.FAILED, "fromNative: wrong arity -> FAILED");
        }
        // ---------------- buildConfiguration uiMode: unchanged for every app without an override (D2)
        {
            String[] colors = {null, "", "dark", "DARK", "Dark", "light", "LIGHT", "auto", "dark ", "x"};
            String[] types = {null, "", "default", "phone", "car", "CAR", "tv", "watch", "vr", "desktop", "tablet", "2in1"};
            boolean same = true, sameWithNoOverride = true; int cases = 0;
            for (String c : colors) for (String t : types) {
                cases++;
                int legacy = legacyUiMode(c, t);
                int now = UiModeTypes.globalUiMode(c, t);
                if (now != legacy) { same = false; System.out.println("  differs: colorMode=" + c + " type=" + t + " legacy=" + legacy + " now=" + now); }
                if (AppNightOverride.apply(now, 0x00) != legacy) sameWithNoOverride = false;
            }
            check(same, "globalUiMode = the pre-PR buildConfiguration formula on " + cases + " colorMode x characteristics inputs");
            check(sameWithNoOverride, "buildConfiguration uiMode without an override = pre-PR value (" + cases + " inputs)");
        }
        System.out.println("uimode host test: " + (n - fails) + "/" + n + " passed");
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

# (file key, exact old text, new text, what it breaks).  Each must make the test fail.
MUTATIONS = [
    ('R2-1 fixed OFF force invert', 'adapter/uimode/UiModeLogic.java',
     '        handleIncomingUser(userId, "getForceInvertState");\n        if (!mCaps.forceInvertFlag) return FORCE_INVERT_TYPE_OFF;',
     '        handleIncomingUser(userId, "getForceInvertState");\n        if (true) return FORCE_INVERT_TYPE_OFF;'),
    ('R2-2 failed write still applied (no commit point)', 'adapter/uimode/UiModeLogic.java',
     '            mHost.storeAppNightOverride(bits);   // the commit point; throws: nothing changed',
     '            try { mHost.storeAppNightOverride(bits); } catch (RuntimeException ignored) { }'),
    ('R2-3 fixed custom end default', 'adapter/uimode/UiModeLogic.java',
     '        return customTimeMicros(OH_DARKMODE_END, DEFAULT_CUSTOM_END_MICROS);',
     '        return DEFAULT_CUSTOM_END_MICROS;'),
    ('D1 failed getNightMode answered with the default', 'adapter/uimode/UiModeLogic.java',
     '            return NIGHT_MODE_UNKNOWN;\n        }',
     '            return mHost.frameworkInteger("config_defaultNightMode");\n        }'),
    ('R1-M1 failed custom-time read answered with the default', 'adapter/uimode/UiModeLogic.java',
     '        if (r.status == SettingRead.ABSENT) return aospDefault;',
     '        if (r.status != SettingRead.PRESENT) return aospDefault;'),
    ('R1-M2 negative out-of-range mode accepted as not-set', 'adapter/uimode/UiModeLogic.java',
     '        if (v < OH_DARK_MODE_INVALID || v > OH_DARK_MODE_SUNRISE_SUNSET) {',
     '        if (v < -100 || v > OH_DARK_MODE_SUNRISE_SUNSET) {'),
    ('R1-M3 releaseProjection without any check', 'adapter/uimode/UiModeLogic.java',
     '    boolean releaseProjection(int projectionType, String callingPackage) {\n        assertLegit(callingPackage);\n        assertSingleProjectionType(projectionType);\n        enforceProjectionTypePermissions(projectionType);',
     '    boolean releaseProjection(int projectionType, String callingPackage) {'),
    ('R1-M5 activation reports success to a permission holder', 'adapter/uimode/UiModeLogic.java',
     '        mHost.log(method + ": OH dark mode cannot be activated from an Android app, returns false");\n        return false;',
     '        mHost.log(method + ": OH dark mode cannot be activated from an Android app, returns false");\n        return true;'),
    ('R1-M6 projection type 0 accepted', 'adapter/uimode/UiModeLogic.java',
     '        if (p == 0 || !powerOfTwoOrZero) {',
     '        if (!powerOfTwoOrZero) {'),
    ('R2-Q1 empty value taken as not set', 'adapter/uimode/UiModeLogic.java',
     '        int v;\n        try {\n            v = Integer.parseInt(r.value.trim());',
     '        if (r.value.trim().isEmpty()) return OH_DARK_MODE_INVALID;\n        int v;\n        try {\n            v = Integer.parseInt(r.value.trim());'),
    ('R2-Q2 any negative custom time taken as not set', 'adapter/uimode/UiModeLogic.java',
     '        if (minutes == -1) return aospDefault;',
     '        if (minutes < 0) return aospDefault;'),
    ('R1-M8 custom time upper bound off by one', 'adapter/uimode/UiModeLogic.java',
     '        if (minutes < 0 || minutes >= 2 * MINUTES_PER_DAY) {',
     '        if (minutes < 0 || minutes > 2 * MINUTES_PER_DAY) {'),
    ('disableCarMode without assertLegit', 'adapter/uimode/UiModeLogic.java',
     '        if (uid != SYSTEM_UID && uid != SHELL_UID) {\n            assertLegit(callingPackage);',
     '        if (false) {\n            assertLegit(callingPackage);'),
    ('native FAILED read taken as absent', 'adapter/contentprovider/OhSettingRead.java',
     '            case FAILED:\n                return failed(',
     '            case FAILED:\n                if (true) return new OhSettingRead(ABSENT, null, null);\n                return failed('),
    ('native PRESENT without value accepted', 'adapter/contentprovider/OhSettingRead.java',
     '                return r[1] != null ? new OhSettingRead(PRESENT, r[1], r[2])',
     '                return true ? new OhSettingRead(PRESENT, r[1], r[2])'),
    ('fromNative: PRESENT drops the native shape', 'adapter/contentprovider/OhSettingRead.java',
     '                return r[1] != null ? new OhSettingRead(PRESENT, r[1], r[2])',
     '                return r[1] != null ? new OhSettingRead(PRESENT, r[1], null)'),
    ('global uiMode colorMode comparison drifts', 'adapter/uimode/UiModeTypes.java',
     '                | ("dark".equalsIgnoreCase(colorMode) ? UI_MODE_NIGHT_YES : UI_MODE_NIGHT_NO);',
     '                | ("dark".equals(colorMode) ? UI_MODE_NIGHT_YES : UI_MODE_NIGHT_NO);'),
    ('D1 read failure treated as absent', 'adapter/uimode/UiModeLogic.java',
     '        if (r.status == SettingRead.ABSENT) return OH_DARK_MODE_INVALID;',
     '        if (r.status != SettingRead.PRESENT) return OH_DARK_MODE_INVALID;'),
    ('missing colorMode folded to day', 'adapter/uimode/UiModeLogic.java',
     '        if ("light".equalsIgnoreCase(v)) return UI_MODE_NIGHT_NO;\n        return UI_MODE_NIGHT_UNDEFINED;',
     '        return UI_MODE_NIGHT_NO;'),
    ('policy replaced by applied state', 'adapter/uimode/UiModeLogic.java',
     '            oh = ohDarkModeMode();\n        } catch',
     '            oh = appliedNightBits() == UI_MODE_NIGHT_YES ? 1 : ohDarkModeMode();\n        } catch'),
    ('hard-coded default night mode', 'adapter/uimode/UiModeLogic.java',
     '                return mHost.frameworkInteger("config_defaultNightMode");',
     '                return MODE_NIGHT_NO;'),
    ('privileged setter logs and returns', 'adapter/uimode/UiModeLogic.java',
     '                throw new IllegalArgumentException("Unknown mode: " + mode);\n        }\n        throw ohPolicyWrite(method);',
     '                throw new IllegalArgumentException("Unknown mode: " + mode);\n        }\n        mHost.log(method + " not applied");'),
    ('lock resource ignored', 'adapter/uimode/UiModeLogic.java',
     '        return isNightModeLocked() && !mHost.hasCallingOrSelfPermission(MODIFY_DAY_NIGHT_MODE);',
     '        return !mHost.hasCallingOrSelfPermission(MODIFY_DAY_NIGHT_MODE);'),
    ('foreign user remapped to own', 'adapter/uimode/UiModeLogic.java',
     '            if (userId == USER_CURRENT_OR_SELF) {\n                target = callingUserId;',
     '            if (true) {\n                target = callingUserId;'),
    ('contrast constant regardless of capability', 'adapter/uimode/UiModeLogic.java',
     '        if (!mCaps.contrastLevel) {',
     '        if (true) {'),
    ('car mode fake success', 'adapter/uimode/UiModeLogic.java',
     '        if (!mCaps.carMode) {\n            throw new UnsupportedOperationException(',
     '        if (!mCaps.carMode) {\n            if (true) return;\n            throw new UnsupportedOperationException('),
    ('application CUSTOM mapped to day', 'adapter/uimode/UiModeLogic.java',
     '            case MODE_NIGHT_AUTO:\n            case MODE_NIGHT_CUSTOM: bits = UI_MODE_NIGHT_UNDEFINED; break;',
     '            case MODE_NIGHT_AUTO: bits = UI_MODE_NIGHT_UNDEFINED; break;\n            case MODE_NIGHT_CUSTOM: bits = UI_MODE_NIGHT_NO; break;'),
    ('override touches configurations without one', 'adapter/activity/AppNightOverride.java',
     '        if (overrideBits == UI_MODE_NIGHT_UNDEFINED) return uiMode;',
     '        if (overrideBits == UI_MODE_NIGHT_UNDEFINED) return uiMode & ~UI_MODE_NIGHT_MASK | UI_MODE_NIGHT_NO;'),
    ('override not persisted across restart', 'adapter/activity/AppNightOverride.java',
     '            int v = parse(new String(Files.readAllBytes(sFile.toPath()), StandardCharsets.UTF_8));\n            sBits = v;',
     '            int v = parse(new String(Files.readAllBytes(sFile.toPath()), StandardCharsets.UTF_8));\n            sBits = UI_MODE_NIGHT_UNDEFINED;'),
    ('store failure leaves new value current', 'adapter/activity/AppNightOverride.java',
     '        File f = sFile;\n        if (f == null) {',
     '        sBits = bits;\n        File f = sFile;\n        if (f == null) {'),
    ('device type mapping drifts', 'adapter/uimode/UiModeTypes.java',
     '            case "car": return UI_MODE_TYPE_CAR;',
     '            case "car": return UI_MODE_TYPE_NORMAL;'),
    ('non-system caller gets the blocklist', 'adapter/uimode/UiModeLogic.java',
     '        if (!isSameApp(mHost.callingUid(), SYSTEM_UID)) return null;',
     '        if (false) return null;'),
]


def build_and_run(jdk, srcs, work, quiet=False):
    out = work / 'classes'
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for key, text in srcs.items():
        p = work / 'src' / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        files.append(str(p))
    t = work / 'src/adapter/uimode/UiModeHostTest.java'
    t.write_text(TEST)
    files.append(str(t))
    c = subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out)] + files,
                       capture_output=True, text=True)
    if c.returncode != 0:
        return 'compile', c.stdout + c.stderr
    r = subprocess.run([str(jdk / 'java'), '-ea', '-cp', str(out), 'adapter.uimode.UiModeHostTest'],
                       capture_output=True, text=True)
    if not quiet:
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
    return r.returncode, r.stdout


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in base[key], as below
        base = {k: p.read_text() for k, p in SRCS.items()}
        for name, key, old, new in MUTATIONS:
            mutanchors.check(name, base[key], old)
        mutanchors.done(len(MUTATIONS))
    jdk = jdk_bin()
    base = {k: p.read_text() for k, p in SRCS.items()}
    with tempfile.TemporaryDirectory() as td:
        rc, _ = build_and_run(jdk, base, Path(td) / 'base')
    if rc != 0:
        print('BASE SUITE FAILED (rc=%s)' % rc)
        return 1
    if '--selftest-mutations' not in sys.argv:
        return 0
    missed = 0
    for name, key, old, new in MUTATIONS:
        if base[key].count(old) != 1:
            print('MUTATION SETUP ERROR %-48s anchor found %d times' % (name, base[key].count(old)))
            missed += 1
            continue
        srcs = dict(base)
        srcs[key] = base[key].replace(old, new)
        with tempfile.TemporaryDirectory() as td:
            rc, out = build_and_run(jdk, srcs, Path(td) / 'm', quiet=True)
        if rc == 'compile':
            print('MUTATION DOES NOT COMPILE %-44s (not a valid mutant)' % name)
            missed += 1
        elif rc == 0:
            print('MUTATION SURVIVED %-52s' % name)
            missed += 1
        else:
            first = next((l for l in out.splitlines() if l.startswith('FAIL')), '?')
            print('mutation detected %-52s %s' % (name, first[:110]))
    print('mutations: %d/%d detected' % (len(MUTATIONS) - missed, len(MUTATIONS)))
    return 0 if missed == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
