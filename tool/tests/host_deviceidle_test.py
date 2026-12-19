#!/usr/bin/env python3
"""Host test of the deviceidle logic (adapter.deviceidle.DeviceIdleAllowlist, SysconfigPowerSaveReader).

DeviceIdleAllowlist has no Android types: the platform side is its Host interface,
replaced here by a table of installed packages, a visibility set and a permission
set.  This covers the AOSP DeviceIdleController semantics the adapter mirrors
(system lists from sysconfig, caller visibility, permission-gated writers, the
temporary list); compiling DeviceIdleControllerAdapter against the real framework
is the jar build's job, and the device run covers the service route.

JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_deviceidle_test.py
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / 'src/framework/app-bridge/deviceidle/java'
SRCS = [SRC_DIR / 'DeviceIdleAllowlist.java', SRC_DIR / 'SysconfigPowerSaveReader.java']


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_deviceidle_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.deviceidle;

import java.util.*;

public class DeviceIdleHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) {
        n++;
        if (!ok) fails++;
        System.out.println((ok ? "PASS  " : "FAIL  ") + what);
    }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.deepEquals(got, want);
        check(ok, what + (ok ? "" : "  got=" + str(got) + " want=" + str(want)));
    }
    static String str(Object o) {
        if (o instanceof int[]) return Arrays.toString((int[]) o);
        if (o instanceof String[]) return Arrays.toString((String[]) o);
        return String.valueOf(o);
    }
    static boolean throwsSecurity(Runnable r) {
        try { r.run(); return false; } catch (SecurityException e) { return true; }
    }

    /** Installed packages: name -> {appId, system?}; visible: what the caller can see. */
    static final class FakeHost implements DeviceIdleAllowlist.Host {
        final Map<String, int[]> installed = new HashMap<>();
        final Set<String> invisible = new HashSet<>();
        final Set<String> granted = new HashSet<>();
        final Map<Integer, Map<String, Integer>> otherUsers = new HashMap<>();
        int callingUid = 10133;
        int currentUser = 0;
        long now = 1000;
        FakeHost pkg(String name, int appId, boolean system) {
            installed.put(name, new int[] {appId, system ? 1 : 0});
            return this;
        }
        public int systemAppId(String p) {
            int[] e = installed.get(p);
            return e != null && e[1] == 1 ? e[0] : -1;
        }
        public int installedAppId(String p) {
            int[] e = installed.get(p);
            return e != null ? e[0] : -1;
        }
        public boolean visibleToCaller(String p) {
            return installed.containsKey(p) && !invisible.contains(p);
        }
        public void enforceCallingOrSelfPermission(String perm, String msg) {
            if (!granted.contains(perm)) throw new SecurityException("denied " + perm);
        }
        public long uptimeMillis() { return now; }
        public int installedAppIdAsUser(String p, int userId) {
            if (userId == callingUid / 100000) return installedAppId(p);
            Integer id = otherUsers.getOrDefault(userId, Map.of()).get(p);
            return id != null ? id : -1;
        }
        public int callingUid() { return callingUid; }
        public int currentUserId() { return currentUser; }
        public boolean hasCallingOrSelfPermission(String perm) { return granted.contains(perm); }
    }
    static boolean throwsType(Class<? extends Throwable> t, Runnable r) {
        try { r.run(); return false; } catch (Throwable e) { return t.isInstance(e); }
    }

    static final String DP = DeviceIdleAllowlist.DEVICE_POWER;
    static final String TW = DeviceIdleAllowlist.CHANGE_DEVICE_IDLE_TEMP_WHITELIST;

    static DeviceIdleAllowlist build(FakeHost h) {
        // sysconfig: two allow-in-power-save, two except-idle; one of each is not an installed
        // system package (one absent, one installed but third-party).
        return new DeviceIdleAllowlist(h,
                Arrays.asList("com.android.providers.contacts", "com.thirdparty.fake"),
                Arrays.asList("com.android.shell", "com.android.providers.downloads", "com.absent"),
                5 * 60 * 1000L, 60 * 1000L, 20 * 1000L);
    }

    static FakeHost host() {
        return new FakeHost()
                .pkg("com.android.shell", 2000, true)
                .pkg("com.android.providers.downloads", 10010, true)
                .pkg("com.android.providers.contacts", 10002, true)
                .pkg("com.thirdparty.fake", 10100, false)
                .pkg("com.loudtalks", 10133, false)
                .pkg("com.patreon.android", 10140, false);
    }

    // ---- review-2 F5: the cases the first version did not cover
    static void moreAllowlistCases() {
        FakeHost h = host(); DeviceIdleAllowlist l = build(h);
        eq(l.getFullPowerWhitelistExceptIdle(),
                new String[] {"com.android.providers.contacts", "com.android.shell", "com.android.providers.downloads"},
                "full except-idle list = system except-idle + user");
        boolean unsupported = false;
        h.granted.add(DP);
        try { l.removePowerSaveWhitelistApp("com.android.providers.contacts"); } catch (UnsupportedOperationException e) { unsupported = true; }
        check(unsupported, "removePowerSaveWhitelistApp(except-idle-only system app) -> UnsupportedOperationException");
        l.addPowerSaveWhitelistApps(Arrays.asList("com.loudtalks"));
        l.removeSystemPowerWhitelistApp("com.android.shell");
        h.invisible.addAll(Arrays.asList("com.loudtalks", "com.android.shell", "com.android.providers.downloads"));
        eq(l.getUserPowerWhitelist(), new String[0], "user list is visibility-filtered");
        eq(l.getRemovedSystemPowerWhitelistApps(), new String[0], "removed list is visibility-filtered");
        eq(l.getFullPowerWhitelist(), new String[0], "full list is visibility-filtered");
        h.invisible.clear();
        h.granted.add(TW);
        l.addPowerSaveTempWhitelistApp("com.loudtalks", 60_000, 0, 0, "t");
        h.now += 50_000;
        l.addPowerSaveTempWhitelistApp("com.loudtalks", 60_000, 0, 0, "t");
        h.now += 50_000;
        eq(l.getAppIdTempWhitelist(), new int[] {10133}, "re-adding a temp entry refreshes its end time");
    }

    // UserController.handleIncomingUser(allowAll = false, ALLOW_NON_FULL)
    static void userCases() {
        FakeHost h = host(); DeviceIdleAllowlist l = build(h);
        h.granted.add(TW);
        // com.only.u10 is installed in user 10 only, with a real appId (same in
        // every user, as UserHandle.getAppId gives); a lookup that ignores the
        // resolved user cannot find it (PR #28 R2 N2 mutation M5; PR #35 R7: the
        // earlier 1010133 was a uid, not an appId).
        h.otherUsers.put(10, Map.of("com.loudtalks", 10133, "com.only.u10", 10200));
        eq(l.handleIncomingUser(0, "t"), 0, "same user -> that user");
        check(throwsType(SecurityException.class, () -> l.handleIncomingUser(-2, "t")),
                "USER_CURRENT without INTERACT_ACROSS_USERS -> SecurityException (AOSP has no same-user shortcut for it)");
        eq(l.handleIncomingUser(-3, "t"), 0, "USER_CURRENT_OR_SELF without permission -> the calling user");
        check(throwsType(SecurityException.class, () -> l.handleIncomingUser(10, "t")),
                "another user without permission -> SecurityException");
        h.granted.add(DeviceIdleAllowlist.INTERACT_ACROSS_USERS);
        eq(l.handleIncomingUser(-2, "t"), 0, "USER_CURRENT with INTERACT_ACROSS_USERS -> the current user");
        eq(l.handleIncomingUser(10, "t"), 10, "another user with INTERACT_ACROSS_USERS -> that user");
        check(throwsType(IllegalArgumentException.class, () -> l.handleIncomingUser(-1, "t")),
                "USER_ALL with permission -> IllegalArgumentException (ensureNotSpecialUser)");
        h.granted.remove(DeviceIdleAllowlist.INTERACT_ACROSS_USERS);
        h.granted.add(DeviceIdleAllowlist.INTERACT_ACROSS_USERS_FULL);
        eq(l.handleIncomingUser(10, "t"), 10, "another user with INTERACT_ACROSS_USERS_FULL -> that user");
        l.addPowerSaveTempWhitelistApp("com.only.u10", 1000, 10, 0, "t");
        eq(l.getAppIdTempWhitelist(), new int[] {10200}, "temp add looks the package up in the resolved user (a package only user 10 has)");
        h.granted.remove(DeviceIdleAllowlist.INTERACT_ACROSS_USERS_FULL);
        h.callingUid = 1000;
        eq(l.handleIncomingUser(10, "t"), 10, "SYSTEM_UID skips the cross-user permission check");
        h.callingUid = 10133;
        // USER_CURRENT (-2) with permission resolves to the current user (10 here);
        // the lookup must use that, not the raw -2 (PR #35 R7, mutation M5b).
        FakeHost h3 = host(); DeviceIdleAllowlist l3 = build(h3);
        h3.granted.add(TW); h3.granted.add(DeviceIdleAllowlist.INTERACT_ACROSS_USERS_FULL);
        h3.currentUser = 10; h3.otherUsers.put(10, Map.of("com.only.u10", 10200));
        l3.addPowerSaveTempWhitelistApp("com.only.u10", 1000, -2, 0, "t");
        eq(l3.getAppIdTempWhitelist(), new int[] {10200}, "temp add with USER_CURRENT looks the package up in the resolved current user");
        FakeHost h2 = host(); DeviceIdleAllowlist l2 = build(h2);
        check(throwsSecurity(() -> l2.addPowerSaveTempWhitelistApp("com.loudtalks", 1000, -2, 0, "t")),
                "temp add: the temp-whitelist permission is checked before the user (SecurityException)");
    }

    static void durationCases() {
        FakeHost h = host(); DeviceIdleAllowlist l = build(h);
        h.granted.add(TW);
        eq(l.whitelistAppTemporarily("com.loudtalks", 0, 0), 150_000L, "whitelistAppTemporarily = max(10 s, max/2)");
        eq(l.addPowerSaveTempWhitelistAppForMms("com.loudtalks", 0, 0), 60_000L, "ForMms returns the MMS duration");
        eq(l.addPowerSaveTempWhitelistAppForSms("com.loudtalks", 0, 0), 20_000L, "ForSms returns the SMS duration");
        FakeHost hs = host();
        DeviceIdleAllowlist small = new DeviceIdleAllowlist(hs, List.of(), List.of(), 8_000L, 60_000L, 20_000L);
        hs.granted.add(TW);
        eq(small.whitelistAppTemporarily("com.loudtalks", 0, 0), 10_000L, "whitelistAppTemporarily never below 10 s");
        hs.now += 8_000;
        eq(small.getAppIdTempWhitelist(), new int[0], "... but the entry is still capped at the maximum (8 s)");
    }

    static void readerCases() {
        try {
            java.nio.file.Path root = java.nio.file.Files.createTempDirectory("sysconfig");
            java.nio.file.Path sc = java.nio.file.Files.createDirectories(root.resolve("etc/sysconfig"));
            java.nio.file.Path pe = java.nio.file.Files.createDirectories(root.resolve("etc/permissions"));
            java.nio.file.Files.writeString(sc.resolve("b.xml"), "<config><allow-in-power-save package=\"s.b\"/>"
                    + "<feature name=\"x\"><allow-in-power-save package=\"nested\"/></feature>"
                    + "<allow-in-power-save-except-idle package=\"s.ei\"/><allow-in-power-save/></config>");
            java.nio.file.Files.writeString(sc.resolve("a.xml"), "<permissions><allow-in-power-save package=\"s.a\"/></permissions>");
            java.nio.file.Files.writeString(sc.resolve("notes.txt"), "<permissions><allow-in-power-save package=\"txt\"/></permissions>");
            java.nio.file.Files.writeString(sc.resolve("wrongroot.xml"), "<foo><allow-in-power-save package=\"wrong\"/></foo>");
            java.nio.file.Files.writeString(sc.resolve("broken.xml"), "<permissions><allow-in-power-save package=\"broken\"/>");
            java.nio.file.Files.writeString(pe.resolve("platform.xml"), "<permissions><allow-in-power-save package=\"p.platform\"/></permissions>");
            java.nio.file.Files.writeString(pe.resolve("z.xml"), "<permissions><allow-in-power-save-except-idle package=\"p.z\"/></permissions>");
            // q.xml sorts after platform.xml by name; the entry order shows whether
            // platform.xml is really read last (PR #28 R2 review N2, mutation M1).
            java.nio.file.Files.writeString(pe.resolve("q.xml"), "<permissions><allow-in-power-save package=\"p.q\"/></permissions>");
            List<String> warnings = new ArrayList<>();
            SysconfigPowerSaveReader r = new SysconfigPowerSaveReader(warnings::add)
                    .readDirs(List.of(sc.toString(), pe.toString(), root.resolve("etc/absent").toString()));
            eq(new ArrayList<>(r.allowInPowerSave), List.of("s.a", "s.b", "p.q", "p.platform"),
                    "reader: allow-in-power-save in dir order, name order, platform.xml last");
            eq(new ArrayList<>(r.allowInPowerSaveExceptIdle), List.of("s.ei", "p.z"),
                    "reader: except-idle entries (z.xml read before platform.xml)");
            check(!r.allowInPowerSave.contains("nested"), "reader: a nested tag is not an entry (AOSP skips subtrees)");
            check(!r.allowInPowerSave.contains("txt"), "reader: non-.xml files are skipped");
            check(!r.allowInPowerSave.contains("wrong"), "reader: a file whose root is not permissions/config is rejected");
            check(!r.allowInPowerSave.contains("broken"), "reader: a malformed file contributes nothing (documented difference)");
            check(warnings.stream().anyMatch(w -> w.contains("without package")), "reader: entry without package is reported");
            check(warnings.stream().anyMatch(w -> w.contains("Unexpected start tag")), "reader: wrong root is reported");
        } catch (java.io.IOException e) {
            check(false, "reader: temp files " + e);
        }
    }

    public static void main(String[] a) {
        // ---- readers: system lists from sysconfig, installed system packages only
        FakeHost h = host();
        DeviceIdleAllowlist l = build(h);
        eq(l.getSystemPowerWhitelist(), new String[] {"com.android.shell", "com.android.providers.downloads"},
                "system list = allow-in-power-save entries that are installed system packages");
        eq(l.getSystemPowerWhitelistExceptIdle(),
                new String[] {"com.android.providers.contacts", "com.android.shell", "com.android.providers.downloads"},
                "except-idle list = except-idle entries + allow-in-power-save entries");
        check(!l.isPowerSaveWhitelistApp("com.thirdparty.fake"),
                "third-party package named in sysconfig is not allowlisted (MATCH_SYSTEM_ONLY)");
        check(!l.isPowerSaveWhitelistApp("com.absent"), "sysconfig package that is not installed is not allowlisted");
        check(l.isPowerSaveWhitelistApp("com.android.shell"), "installed system package from allow-in-power-save is allowlisted");
        check(!l.isPowerSaveWhitelistApp("com.android.providers.contacts"),
                "except-idle-only package is not on the full list");
        check(l.isPowerSaveWhitelistExceptIdleApp("com.android.providers.contacts"),
                "except-idle-only package is on the except-idle list");
        check(!l.isPowerSaveWhitelistApp("com.loudtalks"), "Zello (third-party, not in sysconfig): isPowerSaveWhitelistApp false");
        check(!l.isPowerSaveWhitelistExceptIdleApp("com.loudtalks"), "Zello: isPowerSaveWhitelistExceptIdleApp false");
        eq(l.getUserPowerWhitelist(), new String[0], "user list empty");
        eq(l.getRemovedSystemPowerWhitelistApps(), new String[0], "removed list empty");
        eq(l.getFullPowerWhitelist(), new String[] {"com.android.shell", "com.android.providers.downloads"}, "full list = system + user");
        eq(l.getAppIdWhitelist(), new int[] {2000, 10010}, "appId list sorted");
        eq(l.getAppIdWhitelistExceptIdle(), new int[] {2000, 10002, 10010}, "except-idle appId list sorted");
        eq(l.getAppIdUserWhitelist(), new int[0], "user appId list empty");
        eq(l.getAppIdTempWhitelist(), new int[0], "temp appId list empty");

        // ---- visibility: package-name results drop what the caller cannot see; appIds do not
        h.invisible.add("com.android.shell");
        eq(l.getSystemPowerWhitelist(), new String[] {"com.android.providers.downloads"},
                "invisible package dropped from the system list (filterAppAccess)");
        check(!l.isPowerSaveWhitelistApp("com.android.shell"), "invisible package: isPowerSaveWhitelistApp false");
        eq(l.getAppIdWhitelist(), new int[] {2000, 10010}, "appId list is not visibility-filtered (as in AOSP)");
        h.invisible.clear();

        // ---- writers without permission: SecurityException, nothing changes
        check(throwsSecurity(() -> l.addPowerSaveWhitelistApps(Arrays.asList("com.loudtalks"))),
                "addPowerSaveWhitelistApps without DEVICE_POWER -> SecurityException");
        check(throwsSecurity(() -> l.removePowerSaveWhitelistApp("com.android.shell")),
                "removePowerSaveWhitelistApp without DEVICE_POWER -> SecurityException");
        check(throwsSecurity(() -> l.removeSystemPowerWhitelistApp("com.android.shell")),
                "removeSystemPowerWhitelistApp without DEVICE_POWER -> SecurityException");
        check(throwsSecurity(() -> l.restoreSystemPowerWhitelistApp("com.android.shell")),
                "restoreSystemPowerWhitelistApp without DEVICE_POWER -> SecurityException");
        check(throwsSecurity(() -> l.addPowerSaveTempWhitelistApp("com.loudtalks", 1000, 0, 0, "t")),
                "addPowerSaveTempWhitelistApp without CHANGE_DEVICE_IDLE_TEMP_WHITELIST -> SecurityException");
        eq(l.getUserPowerWhitelist(), new String[0], "denied writers left the user list empty");
        eq(l.getAppIdTempWhitelist(), new int[0], "denied writers left the temp list empty");
        check(l.isPowerSaveWhitelistApp("com.android.shell"), "denied writers left the system list intact");

        // ---- writers with permission (AOSP semantics when the check passes)
        h.granted.add(DP);
        eq(l.addPowerSaveWhitelistApps(Arrays.asList("com.loudtalks", "com.absent", null)), 1,
                "addPowerSaveWhitelistApps returns size - errors (unknown and null are errors)");
        check(l.isPowerSaveWhitelistApp("com.loudtalks"), "user-added package is allowlisted");
        eq(l.getUserPowerWhitelist(), new String[] {"com.loudtalks"}, "user list holds the added package");
        eq(l.getAppIdUserWhitelist(), new int[] {10133}, "user appId list");
        eq(l.getAppIdWhitelist(), new int[] {2000, 10010, 10133}, "appId list = system + user, sorted");
        boolean unsupported = false;
        try { l.removePowerSaveWhitelistApp("com.android.shell"); } catch (UnsupportedOperationException e) { unsupported = true; }
        check(unsupported, "removePowerSaveWhitelistApp(system app) -> UnsupportedOperationException");
        l.removePowerSaveWhitelistApp("com.loudtalks");
        check(!l.isPowerSaveWhitelistApp("com.loudtalks"), "removePowerSaveWhitelistApp removes a user entry");
        l.removeSystemPowerWhitelistApp("com.android.shell");
        check(!l.isPowerSaveWhitelistApp("com.android.shell"), "removeSystemPowerWhitelistApp drops it from the full list");
        eq(l.getRemovedSystemPowerWhitelistApps(), new String[] {"com.android.shell"}, "... and lists it as removed");
        check(l.isPowerSaveWhitelistExceptIdleApp("com.android.shell"),
                "removeSystemPowerWhitelistApp leaves the except-idle list alone (as in AOSP)");
        l.restoreSystemPowerWhitelistApp("com.android.shell");
        check(l.isPowerSaveWhitelistApp("com.android.shell"), "restoreSystemPowerWhitelistApp puts it back");
        eq(l.getRemovedSystemPowerWhitelistApps(), new String[0], "removed list empty again");

        // ---- temporary list
        h.granted.add(TW);
        l.addPowerSaveTempWhitelistApp("com.loudtalks", 10 * 60 * 1000L, 0, 0, "t");
        eq(l.getAppIdTempWhitelist(), new int[] {10133}, "temp entry added");
        h.now += 5 * 60 * 1000L - 1;
        eq(l.getAppIdTempWhitelist(), new int[] {10133}, "temp entry alive just before the 5 min cap");
        h.now += 1;
        eq(l.getAppIdTempWhitelist(), new int[0], "temp duration capped at MAX_TEMP_APP_ALLOWLIST_DURATION_MS");
        l.addPowerSaveTempWhitelistApp("com.loudtalks", 1000, 0, DeviceIdleAllowlist.REASON_DENIED, "t");
        eq(l.getAppIdTempWhitelist(), new int[0], "REASON_DENIED adds nothing (TEMPORARY_ALLOW_LIST_TYPE_NONE)");
        l.addPowerSaveTempWhitelistApp("com.absent", 1000, 0, 0, "t");
        eq(l.getAppIdTempWhitelist(), new int[0], "unknown package adds nothing");

        moreAllowlistCases();
        userCases();
        durationCases();
        readerCases();
        System.out.println("RESULT " + (n - fails) + "/" + n + " PASS");
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


def main():
    jdk = jdk_bin()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        pkg = d / 'src/adapter/deviceidle'
        pkg.mkdir(parents=True)
        for src in SRCS:
            shutil.copy(src, pkg / src.name)
        (pkg / 'DeviceIdleHostTest.java').write_text(TEST)
        out = d / 'classes'
        subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out)]
                       + [str(pkg / src.name) for src in SRCS] + [str(pkg / 'DeviceIdleHostTest.java')], check=True)
        r = subprocess.run([str(jdk / 'java'), '-ea', '-cp', str(out), 'adapter.deviceidle.DeviceIdleHostTest'])
        raise SystemExit(r.returncode)


if __name__ == '__main__':
    main()
