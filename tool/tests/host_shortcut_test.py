#!/usr/bin/env python3
"""Host test of the shortcut service (adapter.shortcut.ShortcutLogic), S4.

ShortcutLogic has no Android types: a shortcut is an Item and the platform side is the Host interface.  Both are
replaced here by fakes (FItem mirrors the ShortcutInfo fields and methods the service uses: flags, rank and implicit
rank bits, enforceMandatoryFields, validateIcon, copyNonNullFieldsFrom with its ensureUpdatableWith checks, clone
flags; Fake answers caller uid, packages, permissions, main activities, the HOME role holder, the clock, the
foreground state, the manifest shortcuts, the bitmap writer and a temporary data dir).  The checks are AOSP 17
ShortcutService / ShortcutPackage / ShortcutRequestPinProcessor semantics for a publisher caller
(frameworks/base android-17.0.0_r1, services/core/java/com/android/server/pm/):

  - the calls the apps make: getShortcuts(FLAG_MATCH_DYNAMIC) on an empty and a non-empty store (play-services-games
    getDynamicShortcuts), isRequestPinItemSupported(REQUEST_TYPE_SHORTCUT) (ShortcutManagerCompat
    .isRequestPinShortcutSupported) -> false with no default launcher;
  - getShortcuts match flags (dynamic / pinned / manifest / cached), CLONE_REMOVE_FOR_CREATOR, FLAG_RETURNED_BY_SERVICE;
  - verifyCaller / verifyShortcutInfoPackage / user locked / ephemeral; fixUpIncomingShortcutInfo (main activity,
    mandatory fields, icon validation, flags reset to LONG_LIVED); fillInDefaultActivity;
  - limits: 15 per activity (set / add / update counting, manifest shortcuts counted), 100 per app
    (ensureShortcutCountBeforePush eviction order, via shortcut_manager_constants), push eviction;
  - throttling: 10 calls per interval, foreground reset, "was foreground since" reset, interval roll-over with the
    AOSP offset rule, UNLIMITED_SHORTCUTS_API_CALLS, locale change reset, getRemainingCallCount /
    getRateLimitResetTime;
  - immutable manifest shortcuts, disable / enable / remove / removeAll / removeLongLived over pinned and cached
    shortcuts, updateShortcuts, pushDynamicShortcut, reportShortcutUsed;
  - icons: bitmap saved through the host (shrink dimension, adaptive inset), resource of another package, URI;
    dangling bitmap cleanup;
  - manifest shortcuts: publish, rescan only on version change, removed ones disabled / dropped;
  - system-only methods: SecurityException texts; share targets: MANAGE_APP_PREDICTIONS;
  - persistence: a second logic over the same data dir sees the same shortcuts and counters; a corrupt store or entry
    is dropped as AOSP drops it; [PARTIAL] lines once;
  - the store lock (PR #88 N-a): a second caller in this process is refused at once and opens no descriptor, so a
    child JVM still cannot take the lock while the first holder is inside (the #94 POSIX lock drop);
    ShortcutLogic.tryLockStoreFile on a real file lock held by a child JVM -- taken by a
    retry when the holder lets go in time, null after about STORE_LOCK_WAIT_MS when it does not (a frozen process), an
    interrupt ends the wait with the flag restored, OverlappingFileLockException is "busy" and does not drop the
    JVM's other lock; through the logic a write is refused within the bound and the store stays byte-identical, a read
    answers from the last saved store;
  - app data cleared (N-c): the call count restarts; a re-created store that reaches the generation another process
    holds is re-read because its store id differs;
  - pin requests from a non-foreground process answer false with a [PARTIAL] (N-b).

Source audit of ShortcutServiceAdapter / OHServiceManager / ActivityClientControllerAdapter / ForegroundProbe (they
need the real framework, so the jar build compiles them): every AOSP 17 IShortcutService method is overridden and
goes through the logic, shortcuts are Parcel-copied both ways, no HOME role holder, oneway onApplicationActive
swallows as the binder does, the "shortcut" route, the foreground-switch hook.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 under ~/aosp or ~/aosp, else PATH.
Run: python3 tool/tests/host_shortcut_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/shortcut/java/ShortcutLogic.java'
ADAPTER = 'src/framework/app-bridge/shortcut/java/ShortcutServiceAdapter.java'
CODEC = 'src/framework/app-bridge/shortcut/java/ShortcutInfoCodec.java'
PARSER = 'src/framework/app-bridge/shortcut/java/ShortcutManifestParser.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
ACC = 'src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java'
PROBE = 'src/framework/app-bridge/notification/java/ForegroundProbe.java'
FILES = (LOGIC, ADAPTER, CODEC, PARSER, SM, ACC, PROBE)


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    plat = 'darwin-arm64' if sys.platform == 'darwin' else 'linux-x86'
    for base in (Path.home() / 'aosp', Path.home() / 'aosp'):
        p = base / 'prebuilts/jdk/jdk21' / plat / 'bin'
        if (p / 'javac').exists():
            return p
    return Path(shutil.which('javac') or 'javac').parent


TEST = r'''
package adapter.shortcut;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Function;
import static adapter.shortcut.ShortcutLogic.*;

public class ShortcutHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    static final String P = "com.example.app";
    static final String MAIN = P + "/.Main", SECOND = P + "/.Second", THIRD = P + "/.Third";

    /** ShortcutInfo as the service sees it (fields and hidden methods it uses). */
    static class FItem implements Item {
        String id, pkg = P; int user = 0;
        String activity; int flags; int rank = RANK_NOT_SET; int implicitRank; long ts;
        int dreason; String dmsg; int dmsgRes; int excluded;
        String title; int titleRes; String titleResName; String text; boolean intent = true;
        int iconType = -1; String iconResPkg = P; boolean tint;
        int iconRes; String iconUri; String iconResName; String bitmapPath; boolean resolved;
        FItem(String id) { this.id = id; this.title = "T-" + id; }
        FItem act(String a) { activity = a; return this; }
        FItem rank(int r) { rank = r; return this; }
        FItem flags(int f) { flags = f; return this; }
        FItem icon(int t) { iconType = t; return this; }
        public String getId() { return id; }
        public String getPackage() { return pkg; }
        public int getUserId() { return user; }
        public String getActivity() { return activity; }
        public void setActivity(String a) { activity = a; }
        public int getFlags() { return flags; }
        public void replaceFlags(int f) { flags = f; }
        public int getRank() { return rank; }
        public void setRank(int r) { rank = r; }
        public void clearImplicitRankAndRankChangedFlag() { implicitRank = 0; }
        public void setImplicitRank(int r) { implicitRank = (implicitRank & 0x80000000) | (r & 0x7fffffff); }
        public int getImplicitRank() { return implicitRank & 0x7fffffff; }
        public void setRankChanged() { implicitRank |= 0x80000000; }
        public boolean isRankChanged() { return (implicitRank & 0x80000000) != 0; }
        public long getLastChangedTimestamp() { return ts; }
        public void setTimestamp(long v) { ts = v; }
        public int getDisabledReason() { return dreason; }
        public void setDisabledReason(int r) { dreason = r; }
        public void setDisabledMessage(String m) { dmsg = m; }
        public void setDisabledMessageResId(int r) { dmsgRes = r; }
        public int getExcludedFromSurfaces() { return excluded; }
        public boolean hasStringResources() { return titleRes != 0 || dmsgRes != 0; }
        public int getIconType() { return iconType; }
        public String getIconResPackage() { return iconResPkg; }
        public void adoptIconResource() { iconRes = 0x7f020001; }
        public void adoptIconUri() { iconUri = "content://" + P + ".icons/" + id; }
        public void clearIcon() { iconType = -1; }
        public void clearIconFields() { iconRes = 0; iconResName = null; bitmapPath = null; iconUri = null; }
        public String getBitmapPath() { return bitmapPath; }
        public void setBitmapPath(String p) { bitmapPath = p; }
        public void enforceMandatoryFields(boolean forPinned) {
            if (id == null || id.isEmpty()) throw new IllegalArgumentException("Shortcut ID must be provided");
            if (!forPinned && activity == null) throw new NullPointerException("Activity must be provided");
            if (title == null && titleRes == 0) throw new IllegalArgumentException("Short label must be provided");
            if (!intent) throw new NullPointerException("Shortcut Intent must be provided");
        }
        public void validateIcon() {
            if (iconType != 1 && iconType != 2 && iconType != 4 && iconType != 5 && iconType != 6)
                throw new IllegalArgumentException("Unsupported icon type: only the bitmap and resource types are supported");
            if (tint) throw new IllegalArgumentException("Icons with tints are not supported");
        }
        public void copyNonNullFieldsFrom(Item s0) {
            FItem s = (FItem) s0;
            if (dreason >= 100) throw new IllegalStateException("[Framework BUG] Invisible shortcuts can't be updated");
            if (user != s.user) throw new IllegalStateException("Owner User ID must match");
            if (!id.equals(s.id)) throw new IllegalStateException("ID must match");
            if (!pkg.equals(s.pkg)) throw new IllegalStateException("Package name must match");
            if ((flags & FLAG_IMMUTABLE) != 0) throw new IllegalStateException("Target ShortcutInfo is immutable");
            if (s.activity != null) activity = s.activity;
            if (s.iconType >= 0) { iconType = s.iconType; iconResPkg = s.iconResPkg; iconRes = 0; iconResName = null; bitmapPath = null; iconUri = null; }
            if (s.title != null) { title = s.title; titleRes = 0; titleResName = null; }
            else if (s.titleRes != 0) { title = null; titleRes = s.titleRes; titleResName = null; }
            if (s.text != null) text = s.text;
            if (s.rank != RANK_NOT_SET) rank = s.rank;
        }
        FItem copy() {
            FItem c = new FItem(id);
            c.pkg = pkg; c.user = user; c.activity = activity; c.flags = flags; c.rank = rank; c.implicitRank = implicitRank;
            c.ts = ts; c.dreason = dreason; c.dmsg = dmsg; c.dmsgRes = dmsgRes; c.excluded = excluded; c.title = title;
            c.titleRes = titleRes; c.titleResName = titleResName; c.text = text; c.intent = intent; c.iconType = iconType;
            c.iconResPkg = iconResPkg; c.tint = tint; c.iconRes = iconRes; c.iconUri = iconUri; c.iconResName = iconResName;
            c.bitmapPath = bitmapPath; c.resolved = resolved;
            return c;
        }
        public Item clone(int f) {
            FItem c = copy();
            if ((f & CLONE_REMOVE_NON_KEY_INFO) == 0) {
                if ((f & CLONE_REMOVE_ICON) != 0) { c.iconType = -1; c.bitmapPath = null; c.iconUri = null; }
                if ((f & CLONE_REMOVE_RES_NAMES) != 0) { c.titleResName = null; c.iconResName = null; }
            } else {
                c.flags |= FLAG_KEY_FIELDS_ONLY; c.title = null; c.text = null;
            }
            return c;
        }
        static String s(Object o) { return o == null ? "\u0000" : o.toString(); }
        static String u(String v) { return "\u0000".equals(v) ? null : v; }
        String encode() {
            return String.join("\u0001", s(id), s(pkg), s(user), s(activity), s(flags), s(rank), s(ts), s(dreason), s(dmsg),
                    s(title), s(titleRes), s(iconRes), s(iconUri), s(bitmapPath), s(text), s(intent), s(dmsgRes));
        }
        static FItem decode(String e) {
            String[] f = e.split("\u0001", -1);
            FItem i = new FItem(u(f[0]));
            i.pkg = u(f[1]); i.user = Integer.parseInt(f[2]); i.activity = u(f[3]); i.flags = Integer.parseInt(f[4]);
            i.rank = Integer.parseInt(f[5]); i.ts = Long.parseLong(f[6]); i.dreason = Integer.parseInt(f[7]); i.dmsg = u(f[8]);
            i.title = u(f[9]); i.titleRes = Integer.parseInt(f[10]); i.iconRes = Integer.parseInt(f[11]); i.iconUri = u(f[12]);
            i.bitmapPath = u(f[13]); i.text = u(f[14]); i.intent = Boolean.parseBoolean(f[15]); i.dmsgRes = Integer.parseInt(f[16]);
            return i;
        }
    }

    static class Fake implements Host {
        int uid = 10123;
        String own = P;
        Map<String, Integer> pkgs = new HashMap<>();
        Set<String> perms = new HashSet<>();
        boolean unlocked = true, instant = false, lowRam = false;
        String home = null, confirm = null, constants = null, locales = "en-US";
        Set<String> main = new HashSet<>(List.of(MAIN, SECOND, THIRD));
        Set<String> enabled = new HashSet<>(List.of(MAIN, SECOND, THIRD));
        String defaultMain = MAIN;
        long[] version = {1, 1000};
        Function<Integer, List<Item>> manifest = max -> null;
        int parses = 0;
        float density = 2f;
        long now = 1_700_000_000_000L, elapsed = 50_000, lastFg = 0;
        boolean fg = false, failCompress = false;
        File dir;
        List<Integer> compressDims = new ArrayList<>();
        Set<String> lastUsed = null;
        int seq = 0;
        List<String> warn = new ArrayList<>(), err = new ArrayList<>(), partial = new ArrayList<>();
        Fake(File dir) { this.dir = dir; pkgs.put(P, 10123); pkgs.put("com.other", 10200); pkgs.put("com.android.intentresolver", 10050); }
        public int callingUid() { return uid; }
        public String ownPackage() { return own; }
        public int packageUid(String p, int u) { Integer x = pkgs.get(p); return x == null ? -1 : u * 100000 + x; }
        public boolean isInstantApp(String p) { return instant; }
        public boolean isUserUnlocked(int u) { return unlocked; }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public void enforceCallingPermission(String p, String m) {
            if (!perms.contains(p)) throw new SecurityException((m == null ? "" : m + ": ") + "uid " + uid + " does not have " + p + ".");
        }
        public String chooserActivityPackage() { return "com.android.intentresolver"; }
        public String homeRoleHolder(int u) { return home; }
        public String pinConfirmationActivity(String l, int t) { return confirm; }
        public boolean areShortcutsSupportedOnHomeScreen(int u) { return true; }
        public boolean isPackageAppLockEnabled(String p) { return false; }
        public String defaultMainActivity(String p) { return defaultMain; }
        public boolean isMainActivity(String c) { return main.contains(c); }
        public boolean isActivityEnabledAndExported(String c) { return enabled.contains(c); }
        public long[] packageVersion(String p) { return version.clone(); }
        public List<Item> parseManifestShortcuts(String p, int u, int max) { parses++; return manifest.apply(max); }
        public boolean isLowRamDevice() { return lowRam; }
        public int dipToPixel(int dip) { return (int) (dip * density); }
        public String managerConstants() { return constants; }
        public String systemLocaleTags() { return locales; }
        public float adaptiveIconExtraInsetFraction() { return 0.25f; }
        public long currentTimeMillis() { return now; }
        public long elapsedRealtime() { return elapsed; }
        int[] states = {};          // Activity records besides the one `fg` stands for
        int launching = 0;
        public int[] activityLifecycleStates() {
            int[] out = Arrays.copyOf(states, states.length + (fg ? 1 : 0));
            if (fg) out[states.length] = 3;   // ON_RESUME
            return out;
        }
        public int launchingActivities() { return launching; }
        public long uidLastForegroundElapsedTime() { return lastFg; }
        public void fixUpShortcutResourceNamesAndValues(Item si) {
            FItem f = (FItem) si; if (f.titleRes != 0) f.titleResName = "label_" + f.titleRes; f.resolved = true;
        }
        public void lookupAndFillInResourceIds(Item si) { }
        public void resolveResourceStrings(Item si) { ((FItem) si).resolved = true; }
        public void validateIconUri(Item si) { partial.add("[PARTIAL] icon uri " + si.getId()); }
        public byte[] compressIcon(Item si, int max, String fmt, int q) {
            if (failCompress) return null;
            compressDims.add(max); return new byte[] {1, 2, 3};
        }
        public String writeIconFile(byte[] b) {
            try {
                File d = new File(dir, "shortcut_service/bitmaps"); d.mkdirs();
                File f = new File(d, (seq++) + ".png"); Files.write(f.toPath(), b); return f.getAbsolutePath();
            } catch (Exception e) { return null; }
        }
        public void cleanupDanglingBitmaps(Set<String> used) {
            lastUsed = new HashSet<>(used);
            File[] fs = new File(dir, "shortcut_service/bitmaps").listFiles();
            if (fs != null) for (File f : fs) if (!used.contains(f.getAbsolutePath())) f.delete();
        }
        public String encode(Item si) { return ((FItem) si).encode(); }
        public Item decode(String e, String p, int u) { return FItem.decode(e); }
        int io = 0, ioCalls = 0, badRestore = 0;
        public Object allowDiskIo() { io++; ioCalls++; if (!locked && !lockFails) ioOutsideLock++; return "policy"; }
        public void restoreDiskIo(Object t) { if ("policy".equals(t)) io--; else badRestore++; }
        public File storeFile() { return dir == null ? null : new File(dir, "shortcut_service/shortcuts.store"); }
        // The app-wide store lock, shared by every Fake ("process") over the same data dir.
        static final Map<String, Fake> HOLDERS = new HashMap<>();
        static int lockConflicts = 0;
        boolean lockFails = false, locked = false;
        int pid = 4000 + (int) (Math.random() * 1000), locks = 0, ioOutsideLock = 0, dirSyncs = 0;
        // realLock: the device's lock (ShortcutLogic.tryLockStoreFile on shortcut_service/shortcuts.lock)
        boolean realLock = false;
        public Object lockStore() {
            if (lockFails || dir == null) return null;
            if (realLock) {
                try {
                    File sd = new File(dir, "shortcut_service");
                    sd.mkdirs();
                    Object[] t = tryLockStoreFile(new File(sd, "shortcuts.lock"), STORE_LOCK_WAIT_MS);
                    if (t != null) { locked = true; locks++; }
                    return t;
                } catch (Exception e) { return null; }
            }
            synchronized (HOLDERS) {
                Fake h = HOLDERS.get(dir.getPath());
                if (h != null && h != this) lockConflicts++;   // would block on a device; never in these tests
                HOLDERS.put(dir.getPath(), this);
            }
            locked = true; locks++;
            return "lock:" + dir.getPath();
        }
        public void unlockStore(Object t) {
            if (t instanceof Object[]) {
                try { releaseStoreFile((Object[]) t); } catch (Exception e) { err.add("unlock " + e); }
                locked = false;
                return;
            }
            synchronized (HOLDERS) { HOLDERS.remove(dir.getPath()); }
            locked = false;
        }
        public int myPid() { return pid; }
        public void syncDirectory(File d) { dirSyncs++; }
        public void logInfo(String m) { }
        public void logWarn(String m) { warn.add(m); }
        public void logError(String m, Throwable t) { err.add(m); }
        public void logPartial(String m) { partial.add(m); }
        int count(List<String> l, String s) { int c = 0; for (String x : l) if (x.contains(s)) c++; return c; }
    }

    static List<Item> list(Item... a) { return new ArrayList<>(Arrays.asList(a)); }
    static List<String> ids(List<Item> l) { List<String> o = new ArrayList<>(); for (Item i : l) o.add(i.getId()); Collections.sort(o); return o; }
    static Item find(List<Item> l, String id) { for (Item i : l) if (i.getId().equals(id)) return i; return null; }
    static File tmp() throws Exception { return Files.createTempDirectory("shortcut").toFile(); }

    /** A store file written as the logic writes it, with the given entries. */
    static void writeStore(File dir, FItem... items) throws Exception {
        File f = new File(dir, "shortcut_service/shortcuts.store");
        f.getParentFile().mkdirs();
        StringBuilder sb = new StringBuilder("shortcut-store v1\npackage " + P + "\nversion 1\nlast_udt 1000\nlocales "
                + Base64.getEncoder().encodeToString("en-US".getBytes(StandardCharsets.UTF_8)) + "\n");
        for (FItem i : items) sb.append("item ").append(Base64.getEncoder().encodeToString(i.encode().getBytes(StandardCharsets.UTF_8))).append("\n");
        Files.write(f.toPath(), sb.toString().getBytes(StandardCharsets.UTF_8));
    }

    static List<Item> dyn(ShortcutLogic l) { return l.getShortcuts(P, FLAG_MATCH_DYNAMIC, 0); }

    /** A section that throws is one failure; the other sections still run. */
    static void section(String name, Body b) {
        try { b.run(); } catch (Throwable t) { n++; fails++; System.out.println("FAIL  section " + name + " threw " + t); }
    }

    public static void main(String[] a) throws Exception {
        if (a.length == 3 && a[0].equals("--hold")) { hold(a[1], Long.parseLong(a[2])); return; }
        if (a.length == 2 && a[0].equals("--probe")) { probe(a[1]); return; }
        section("appCalls", ShortcutHostTest::appCalls);
        section("matchFlags", ShortcutHostTest::matchFlags);
        section("callerChecks", ShortcutHostTest::callerChecks);
        section("fixUp", ShortcutHostTest::fixUp);
        section("limits", ShortcutHostTest::limits);
        section("perAppLimit", ShortcutHostTest::perAppLimit);
        section("throttling", ShortcutHostTest::throttling);
        section("mutations", ShortcutHostTest::mutations);
        section("icons", ShortcutHostTest::icons);
        section("manifest", ShortcutHostTest::manifest);
        section("pinAndSystem", ShortcutHostTest::pinAndSystem);
        section("persistence", ShortcutHostTest::persistence);
        section("foreground", ShortcutHostTest::foreground);
        section("multiProcess", ShortcutHostTest::multiProcess);
        section("evictionAndOrder", ShortcutHostTest::evictionAndOrder);
        section("storeLockBounded", ShortcutHostTest::storeLockBounded);
        section("dataCleared", ShortcutHostTest::dataCleared);
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }

    // ---- the calls the three apps make ----
    static void appCalls() throws Exception {
        Fake h = new Fake(tmp());
        ShortcutLogic l = new ShortcutLogic(h);
        eq(h.count(h.partial, "shortcuts are kept for the app but no launcher shows them"), 1, "launcher [PARTIAL] at creation");
        List<Item> empty = dyn(l);
        check(empty != null, "getShortcuts(DYNAMIC) on an empty store is not null");
        eq(empty.size(), 0, "getShortcuts(DYNAMIC) on an empty store is the empty list");
        eq(l.isRequestPinItemSupported(P, 0, REQUEST_TYPE_SHORTCUT), false, "isRequestPinItemSupported(SHORTCUT): false, no default launcher");
        check(h.count(h.err, "Default launcher not found.") >= 1, "no default launcher: AOSP's error log");
        eq(l.isRequestPinItemSupported(P, 0, REQUEST_TYPE_APPWIDGET), false, "isRequestPinItemSupported(APPWIDGET): false");
        h.home = "com.launcher";
        eq(l.isRequestPinItemSupported(P, 0, REQUEST_TYPE_SHORTCUT), false, "a launcher without a confirmation activity: false (SRPP)");
        h.confirm = "com.launcher/.Confirm";
        eq(l.isRequestPinItemSupported(P, 0, REQUEST_TYPE_SHORTCUT), true, "a launcher with a confirmation activity: true (SRPP)");
        h.home = null; h.confirm = null;
        eq(thrown(() -> l.isRequestPinItemSupported(P, 10, REQUEST_TYPE_SHORTCUT)), "SecurityException: Invalid userId", "isRequestPinItemSupported other user");
        h.fg = true;
        eq(l.setDynamicShortcuts(P, list(new FItem("b"), new FItem("a")), 0), true, "setDynamicShortcuts");
        List<Item> got = dyn(l);
        eq(ids(got), List.of("a", "b"), "getShortcuts(DYNAMIC) on a non-empty store");
        Item b = find(got, "b"), aa = find(got, "a");
        eq(b.getRank() + "/" + aa.getRank(), "0/1", "implicit ranks follow the list order");
        eq(b.getActivity(), MAIN, "default main activity filled in");
        eq(b.getFlags(), FLAG_DYNAMIC | FLAG_RETURNED_BY_SERVICE, "returned flags: DYNAMIC | RETURNED_BY_SERVICE");
        eq(b.getLastChangedTimestamp(), h.now, "timestamp of the rank assignment");
        check(got.get(0) != find(l.getShortcuts(P, FLAG_MATCH_DYNAMIC, 0), got.get(0).getId()), "each call returns new clones");
        eq(l.getShortcuts(P, FLAG_MATCH_PINNED | FLAG_MATCH_MANIFEST | FLAG_MATCH_CACHED, 0).size(), 0, "dynamic ones do not match the other flags");
    }

    // ---- getShortcuts match flags over a store holding each kind ----
    static void matchFlags() throws Exception {
        File d = tmp();
        FItem dy = new FItem("dy").act(MAIN).flags(FLAG_DYNAMIC).rank(0);
        FItem pi = new FItem("pi").act(MAIN).flags(FLAG_PINNED);
        FItem ma = new FItem("ma").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0);
        FItem ca = new FItem("ca").act(MAIN).flags(FLAG_CACHED_BUBBLES | FLAG_LONG_LIVED);
        FItem cn = new FItem("cn").act(MAIN).flags(FLAG_CACHED_NOTIFICATIONS);
        FItem pt = new FItem("pt").act(MAIN).flags(FLAG_CACHED_PEOPLE_TILE);
        FItem hidden = new FItem("hidden").act(MAIN).flags(FLAG_PINNED); hidden.dreason = 103;
        writeStore(d, dy, pi, ma, ca, cn, pt, hidden);
        Fake h = new Fake(d);
        h.manifest = max -> list(new FItem("ma").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0));
        ShortcutLogic l = new ShortcutLogic(h);
        eq(ids(l.getShortcuts(P, FLAG_MATCH_DYNAMIC, 0)), List.of("dy"), "FLAG_MATCH_DYNAMIC");
        eq(ids(l.getShortcuts(P, FLAG_MATCH_PINNED, 0)), List.of("pi"), "FLAG_MATCH_PINNED (restore-blocked one invisible)");
        eq(ids(l.getShortcuts(P, FLAG_MATCH_MANIFEST, 0)), List.of("ma"), "FLAG_MATCH_MANIFEST");
        eq(ids(l.getShortcuts(P, FLAG_MATCH_CACHED, 0)), List.of("ca", "cn", "pt"), "FLAG_MATCH_CACHED = all three cache flags");
        eq(ids(l.getShortcuts(P, 15, 0)), List.of("ca", "cn", "dy", "ma", "pi", "pt"), "all flags, never the invisible one");
        eq(l.getShortcuts(P, 0, 0).size(), 0, "no flag matches nothing");
    }

    // ---- verifyCaller and friends ----
    static void callerChecks() throws Exception {
        Fake h = new Fake(tmp());
        ShortcutLogic l = new ShortcutLogic(h);
        eq(thrown(() -> l.getShortcuts("", FLAG_MATCH_DYNAMIC, 0)), "IllegalArgumentException: packageName", "empty package");
        eq(thrown(() -> l.getShortcuts(null, FLAG_MATCH_DYNAMIC, 0)), "IllegalArgumentException: packageName", "null package");
        eq(thrown(() -> l.getShortcuts(P, FLAG_MATCH_DYNAMIC, 10)), "SecurityException: Invalid userId", "another user");
        eq(thrown(() -> l.getShortcuts("com.other", FLAG_MATCH_DYNAMIC, 0)), "SecurityException: Calling package name mismatch", "another package");
        eq(thrown(() -> l.getShortcuts("not.installed", FLAG_MATCH_DYNAMIC, 0)), "SecurityException: Calling package name mismatch", "uninstalled package");
        h.instant = true;
        eq(thrown(() -> dyn(l)), "IllegalStateException: Ephemeral apps can't use ShortcutManager", "instant app");
        h.instant = false; h.unlocked = false;
        eq(thrown(() -> dyn(l)), "IllegalStateException: User (with userId=0) is locked or not running", "user locked");
        eq(l.getMaxShortcutCountPerActivity(P, 0), 15, "getMaxShortcutCountPerActivity needs no unlocked user");
        h.unlocked = true;
        FItem other = new FItem("x"); other.pkg = "com.other";
        eq(thrown(() -> l.setDynamicShortcuts(P, list(other), 0)), "SecurityException: Shortcut package name mismatch", "shortcut of another package");
        FItem otherUser = new FItem("x"); otherUser.user = 10;
        eq(thrown(() -> l.addDynamicShortcuts(P, list(otherUser), 0)), "SecurityException: UserId in shortcut doesn't match the caller", "shortcut of another user");
        eq(thrown(() -> l.getRemainingCallCount(P, 10)), "SecurityException: Invalid userId", "getRemainingCallCount another user");
        eq(thrown(() -> l.reportShortcutUsed(P, null, 0)), "NullPointerException: null", "reportShortcutUsed null id");
        eq(thrown(() -> l.removeDynamicShortcuts(P, null, 0)), "NullPointerException: shortcutIds must be provided", "remove null ids");
        eq(thrown(() -> l.removeDynamicShortcuts(P, Arrays.asList("a", ""), 0)), "IllegalArgumentException: null", "remove an empty id");
    }

    // ---- fixUpIncomingShortcutInfo / fillInDefaultActivity ----
    static void fixUp() throws Exception {
        Fake h = new Fake(tmp()); h.fg = true;
        ShortcutLogic l = new ShortcutLogic(h);
        FItem noLabel = new FItem("n"); noLabel.title = null;
        eq(thrown(() -> l.setDynamicShortcuts(P, list(noLabel), 0)), "IllegalArgumentException: Short label must be provided", "no short label");
        FItem noIntent = new FItem("n"); noIntent.intent = false;
        eq(thrown(() -> l.setDynamicShortcuts(P, list(noIntent), 0)), "NullPointerException: Shortcut Intent must be provided", "no intent");
        eq(thrown(() -> l.setDynamicShortcuts(P, list(new FItem("n").act(P + "/.NotMain")), 0)),
           "IllegalStateException: Cannot publish shortcut: activity ComponentInfo{" + P + "/" + P + ".NotMain} is not main activity", "not a main activity");
        eq(thrown(() -> l.setDynamicShortcuts(P, list(new FItem("n").act("com.other/.Main")), 0)),
           "IllegalStateException: Cannot publish shortcut: activity ComponentInfo{com.other/com.other.Main} does not belong to package " + P, "activity of another package");
        h.defaultMain = null;
        eq(thrown(() -> l.setDynamicShortcuts(P, list(new FItem("n")), 0)), "IllegalStateException: Launcher activity not found for package " + P, "no launcher activity");
        h.defaultMain = MAIN;
        FItem tinted = new FItem("t").icon(TYPE_BITMAP); tinted.tint = true;
        eq(thrown(() -> l.setDynamicShortcuts(P, list(tinted), 0)), "IllegalArgumentException: Icons with tints are not supported", "tinted icon");
        eq(thrown(() -> l.setDynamicShortcuts(P, list(new FItem("t").icon(3)), 0)),
           "IllegalArgumentException: Unsupported icon type: only the bitmap and resource types are supported", "TYPE_DATA icon");
        eq(dyn(l).size(), 0, "failed calls published nothing");
        FItem flagged = new FItem("f").flags(FLAG_PINNED | FLAG_DISABLED | FLAG_LONG_LIVED | FLAG_MANIFEST);
        l.setDynamicShortcuts(P, list(flagged), 0);
        eq(find(dyn(l), "f").getFlags(), FLAG_DYNAMIC | FLAG_LONG_LIVED | FLAG_RETURNED_BY_SERVICE, "incoming flags reduced to LONG_LIVED");
        FItem dummy = new FItem("d").act(P + "/android.__dummy__");
        l.addDynamicShortcuts(P, list(dummy), 0);
        eq(find(dyn(l), "d").getActivity(), P + "/android.__dummy__", "the dummy main activity counts as main");
        Item back = find(dyn(l), "f");
        l.setDynamicShortcuts(P, list(back), 0);
        eq(h.count(h.warn, "Re-publishing ShortcutInfo returned by server is not supported"), 1, "re-publishing a returned shortcut warns");
    }

    // ---- per-activity limits ----
    static void limits() throws Exception {
        Fake h = new Fake(tmp()); h.fg = true;
        ShortcutLogic l = new ShortcutLogic(h);
        List<Item> s16 = new ArrayList<>();
        for (int i = 0; i < 16; i++) s16.add(new FItem("s" + i));
        eq(thrown(() -> l.setDynamicShortcuts(P, s16, 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded", "set 16 on one activity");
        List<Item> s15 = new ArrayList<>();
        for (int i = 0; i < 15; i++) s15.add(new FItem("s" + i));
        eq(l.setDynamicShortcuts(P, s15, 0), true, "set 15 on one activity");
        List<Item> again = new ArrayList<>();
        for (int i = 0; i < 15; i++) again.add(new FItem("n" + i));
        eq(l.setDynamicShortcuts(P, again, 0), true, "set replaces: existing dynamic ones are not counted");
        eq(thrown(() -> l.addDynamicShortcuts(P, list(new FItem("x")), 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded", "add a 16th");
        eq(l.addDynamicShortcuts(P, list(new FItem("n3")), 0), true, "add with an existing id replaces, no extra count");
        eq(l.addDynamicShortcuts(P, list(new FItem("y").act(SECOND)), 0), true, "another activity has its own 15");
        eq(thrown(() -> l.updateShortcuts(P, list(new FItem("y").act(MAIN)), 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded",
           "update moving a shortcut into a full activity");
        eq(l.updateShortcuts(P, list(new FItem("n0").act(SECOND)), 0), true, "update moving one out of the full activity");
        eq(find(dyn(l), "n0").getActivity(), SECOND, "the activity was updated");
        eq(l.updateShortcuts(P, list(new FItem("y").act(MAIN)), 0), true, "now there is room");
        // manifest shortcuts count against the activity
        Fake h2 = new Fake(tmp()); h2.fg = true;
        h2.manifest = max -> list(new FItem("m1").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0),
                                 new FItem("m2").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(1));
        ShortcutLogic l2 = new ShortcutLogic(h2);
        List<Item> s14 = new ArrayList<>();
        for (int i = 0; i < 14; i++) s14.add(new FItem("s" + i));
        eq(thrown(() -> l2.setDynamicShortcuts(P, s14, 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded", "2 manifest + 14 dynamic");
        s14.remove(13);
        eq(l2.setDynamicShortcuts(P, s14, 0), true, "2 manifest + 13 dynamic");
        // push at the limit drops the dynamic shortcut with the highest rank
        l2.pushDynamicShortcut(P, new FItem("pushed").rank(0), 0);
        List<Item> after = l2.getShortcuts(P, FLAG_MATCH_DYNAMIC, 0);
        eq(after.size(), 13, "push at the limit keeps the count");
        check(find(after, "s12") == null, "push dropped the lowest-ranked (last) dynamic shortcut");
        eq(find(after, "pushed").getRank(), 0, "the pushed shortcut takes rank 0");
        eq(find(after, "s0").getRank(), 1, "the others move down one rank");
    }

    // ---- per-app limit through shortcut_manager_constants ----
    static void perAppLimit() throws Exception {
        Fake h = new Fake(tmp()); h.fg = true;
        h.constants = "max_shortcuts_per_app=3,max_shortcuts=2,reset_interval_sec=60,max_updates_per_interval=4,max_icon_dimension_dp=64";
        ShortcutLogic l = new ShortcutLogic(h);
        eq(l.getMaxShortcutCountPerActivity(P, 0), 2, "constants: max_shortcuts");
        eq(l.getIconMaxDimensions(P, 0), 128, "constants: max_icon_dimension_dp (64dp at density 2)");
        eq(l.setDynamicShortcuts(P, list(new FItem("a").act(MAIN), new FItem("b").act(MAIN), new FItem("c").act(SECOND), new FItem("d").act(SECOND)), 0), true,
           "4 shortcuts with an app limit of 3");
        List<Item> got = dyn(l);
        eq(got.size(), 3, "ensureShortcutCountBeforePush keeps 3");
        Fake bad = new Fake(tmp()); bad.constants = "max_shortcuts=2,broken";
        eq(new ShortcutLogic(bad).getMaxShortcutCountPerActivity(P, 0), 15, "a malformed pair drops all constants");
        Fake bad2 = new Fake(tmp()); bad2.constants = "max_shortcuts=two";
        eq(new ShortcutLogic(bad2).getMaxShortcutCountPerActivity(P, 0), 15, "a malformed number falls back to its default");
        Fake low = new Fake(tmp()); low.lowRam = true;
        eq(new ShortcutLogic(low).getIconMaxDimensions(P, 0), 96, "low-RAM: 48dp at density 2");
        Fake normal = new Fake(tmp()); normal.density = 3f;
        eq(new ShortcutLogic(normal).getIconMaxDimensions(P, 0), 288, "96dp at density 3");
    }

    // ---- throttling ----
    static void throttling() throws Exception {
        Fake h = new Fake(tmp());
        ShortcutLogic l = new ShortcutLogic(h);
        eq(l.getRemainingCallCount(P, 0), 10, "fresh: 10 calls");
        long reset = l.getRateLimitResetTime(P, 0);
        eq(reset, h.now + 86_400_000L, "first launch: reset time = now + 1 day");
        for (int i = 0; i < 10; i++) {
            check(l.setDynamicShortcuts(P, list(new FItem("s")), 0), "background call " + (i + 1) + " accepted");
        }
        eq(l.getRemainingCallCount(P, 0), 0, "after 10: none left");
        eq(l.setDynamicShortcuts(P, list(new FItem("t")), 0), false, "11th set: throttled (false)");
        eq(l.addDynamicShortcuts(P, list(new FItem("t")), 0), false, "11th add: throttled");
        eq(l.updateShortcuts(P, list(new FItem("s")), 0), false, "11th update: throttled");
        eq(ids(dyn(l)), List.of("s"), "a throttled call changes nothing");
        l.pushDynamicShortcut(P, new FItem("p"), 0);
        eq(ids(dyn(l)), List.of("p", "s"), "pushDynamicShortcut is not rate limited");
        l.removeAllDynamicShortcuts(P, 0);
        eq(dyn(l).size(), 0, "remove is not rate limited");
        h.fg = true;
        eq(l.getRemainingCallCount(P, 0), 10, "foreground: counter reset");
        l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l.getRemainingCallCount(P, 0), 10, "foreground: every check resets");
        h.fg = false; h.elapsed += 1000;
        l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l.getRemainingCallCount(P, 0), 8, "background again: counting");
        h.lastFg = h.elapsed + 10; h.elapsed += 100;
        eq(l.getRemainingCallCount(P, 0), 10, "was foreground since the last check: reset");
        l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l.getRemainingCallCount(P, 0), 9, "the foreground switch resets once");
        // interval roll-over with AOSP's offset rule
        long last = reset - 86_400_000L;
        h.now = last + 86_400_000L + 5;
        eq(l.getRemainingCallCount(P, 0), 10, "next interval: reset");
        long expect = ((h.now / 86_400_000L) * 86_400_000L) + (last % 86_400_000L) + 86_400_000L;
        eq(l.getRateLimitResetTime(P, 0), expect, "reset time keeps the first-launch offset (updateTimesLocked)");
        l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        h.now -= 3_600_000L * 48;
        eq(l.getRemainingCallCount(P, 0), 10, "clock rewound: counter reset");
        check(h.count(h.warn, "Clock rewound") >= 1, "clock rewound logged");
        // unlimited
        for (int i = 0; i < 10; i++) l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l.getRemainingCallCount(P, 0), 0, "used up");
        h.perms.add(UNLIMITED_SHORTCUTS_API_CALLS);
        eq(l.setDynamicShortcuts(P, list(new FItem("s")), 0), true, "UNLIMITED_SHORTCUTS_API_CALLS: accepted");
        h.perms.clear();
        for (int i = 0; i < 10; i++) l.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l.getRemainingCallCount(P, 0), 0, "used up again");
        h.locales = "fr-FR";
        eq(l.getRemainingCallCount(P, 0), 10, "a system locale change resets the counter (detectLocaleChange)");
        Fake h2 = new Fake(tmp()); h2.constants = "max_updates_per_interval=2,reset_interval_sec=60";
        ShortcutLogic l2 = new ShortcutLogic(h2);
        l2.setDynamicShortcuts(P, list(new FItem("s")), 0);
        l2.setDynamicShortcuts(P, list(new FItem("s")), 0);
        eq(l2.setDynamicShortcuts(P, list(new FItem("s")), 0), false, "constants: 2 per interval");
        eq(l2.getRateLimitResetTime(P, 0), h2.now + 60_000L, "constants: 60 s interval");
    }

    // ---- update / disable / enable / remove / push / report ----
    static void mutations() throws Exception {
        File d = tmp();
        FItem pinned = new FItem("pin").act(MAIN).flags(FLAG_PINNED | FLAG_DYNAMIC).rank(0);
        FItem cached = new FItem("cache").act(MAIN).flags(FLAG_CACHED_NOTIFICATIONS | FLAG_DYNAMIC | FLAG_LONG_LIVED).rank(1);
        FItem man = new FItem("man").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0);
        writeStore(d, pinned, cached, man);
        Fake h = new Fake(d); h.fg = true;
        h.manifest = max -> list(new FItem("man").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0));
        ShortcutLogic l = new ShortcutLogic(h);
        eq(thrown(() -> l.setDynamicShortcuts(P, list(new FItem("man")), 0)), "IllegalArgumentException: Manifest shortcut ID=man may not be manipulated via APIs", "set over a manifest id");
        eq(thrown(() -> l.disableShortcuts(P, List.of("man"), null, 0, 0)), "IllegalArgumentException: Manifest shortcut ID=man may not be manipulated via APIs", "disable a manifest shortcut");
        eq(thrown(() -> l.removeDynamicShortcuts(P, List.of("man"), 0)), "IllegalArgumentException: Manifest shortcut ID=man may not be manipulated via APIs", "remove a manifest shortcut");
        eq(thrown(() -> l.pushDynamicShortcut(P, new FItem("man"), 0)), "IllegalArgumentException: Manifest shortcut ID=man may not be manipulated via APIs", "push over a manifest id");
        l.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b"), new FItem("pin")), 0);
        eq(ids(dyn(l)), List.of("a", "b", "pin"), "set: cache-only dynamic dropped from dynamic, pinned one re-published");
        eq(ids(l.getShortcuts(P, FLAG_MATCH_CACHED, 0)), List.of("cache"), "the cached one stays (not dynamic any more)");
        eq(find(l.getShortcuts(P, FLAG_MATCH_PINNED, 0), "pin").getFlags() & (FLAG_PINNED | FLAG_DYNAMIC), FLAG_PINNED | FLAG_DYNAMIC, "re-published keeps PINNED");
        // update
        FItem up = new FItem("a"); up.title = "new title"; up.rank = 0;
        l.updateShortcuts(P, list(up, new FItem("ghost")), 0);
        Item ua = find(dyn(l), "a");
        eq(((FItem) ua).title, "new title", "updateShortcuts copies the fields");
        eq(ua.getRank(), 0, "updateShortcuts rank 0 inserts before the old rank 0");
        check(find(dyn(l), "ghost") == null, "updating an unknown id adds nothing");
        FItem hiddenUp = new FItem("b"); hiddenUp.excluded = SURFACE_LAUNCHER;
        eq(thrown(() -> l.updateShortcuts(P, list(hiddenUp), 0)), "IllegalArgumentException: Shortcut ID=b is hidden from launcher and may not be manipulated via APIs", "update a launcher-excluded shortcut");
        FItem excluded = new FItem("ex"); excluded.excluded = SURFACE_LAUNCHER;
        l.addDynamicShortcuts(P, list(excluded), 0);
        check(find(dyn(l), "ex") == null, "a launcher-excluded shortcut is not stored");
        // disable
        l.disableShortcuts(P, List.of("b", "pin", "nope"), "gone", 0, 0);
        check(find(l.getShortcuts(P, 15, 0), "b") == null, "disable a plain dynamic shortcut: removed");
        Item dp = find(l.getShortcuts(P, FLAG_MATCH_PINNED, 0), "pin");
        eq(dp.getFlags() & (FLAG_DISABLED | FLAG_DYNAMIC | FLAG_PINNED), FLAG_DISABLED | FLAG_PINNED, "disable a pinned one: kept, disabled, no longer dynamic");
        eq(dp.getDisabledReason() + "/" + ((FItem) dp).dmsg, DISABLED_REASON_BY_APP + "/gone", "disabled reason and message");
        eq(thrown(() -> l.addDynamicShortcuts(P, list(new FItem("pin")), 0)).startsWith("none"), true, "a disabled pinned id may be re-added");
        l.disableShortcuts(P, List.of("pin"), null, 0x7f010001, 0);
        l.enableShortcuts(P, List.of("pin"), 0);
        Item en = find(l.getShortcuts(P, FLAG_MATCH_PINNED, 0), "pin");
        eq((en.getFlags() & FLAG_DISABLED) + "/" + en.getDisabledReason(), "0/0", "enable clears DISABLED and the reason");
        // remove / removeLongLived
        l.removeDynamicShortcuts(P, List.of("pin"), 0);
        eq(find(l.getShortcuts(P, FLAG_MATCH_PINNED, 0), "pin").getFlags() & FLAG_DYNAMIC, 0, "remove a pinned dynamic: stays pinned");
        l.removeLongLivedShortcuts(P, List.of("cache"), 0);
        check(find(l.getShortcuts(P, 15, 0), "cache") == null, "removeLongLived drops the cache flags and the orphan");
        l.removeAllDynamicShortcuts(P, 0);
        eq(ids(l.getShortcuts(P, 15, 0)), List.of("man", "pin"), "removeAll leaves manifest and pinned");
        // report
        l.reportShortcutUsed(P, "nope", 0);
        eq(h.count(h.warn, "reportShortcutUsed: package " + P + " doesn't have shortcut nope"), 1, "report an unknown id: warning");
        l.reportShortcutUsed(P, "man", 0);
        h.elapsed += 10_000;
        l.reportShortcutUsed(P, "pin", 0);
        eq(h.count(h.partial, "is not reported to UsageStats"), 1, "usage [PARTIAL] once");
        // push replacing an existing dynamic one keeps its pinned flag
        l.pushDynamicShortcut(P, new FItem("pin"), 0);
        eq(find(dyn(l), "pin").getFlags() & (FLAG_PINNED | FLAG_DYNAMIC), FLAG_PINNED | FLAG_DYNAMIC, "push over a pinned one keeps PINNED");
        FItem dis = new FItem("q"); dis.flags = FLAG_DISABLED;
        eq(l.addDynamicShortcuts(P, list(dis), 0), true, "incoming DISABLED is cleared by the fix-up");
    }

    // ---- icons ----
    static void icons() throws Exception {
        Fake h = new Fake(tmp()); h.fg = true;
        ShortcutLogic l = new ShortcutLogic(h);
        l.setDynamicShortcuts(P, list(new FItem("bmp").icon(TYPE_BITMAP), new FItem("ada").icon(TYPE_ADAPTIVE_BITMAP),
                new FItem("res").icon(TYPE_RESOURCE), new FItem("uri").icon(TYPE_URI)), 0);
        eq(h.compressDims, List.of(192, 288), "bitmap shrunk to 96dp; adaptive bitmap to 96dp * 1.5");
        List<Item> got = dyn(l);
        eq(find(got, "bmp").getFlags() & (FLAG_HAS_ICON_FILE | FLAG_ICON_FILE_PENDING_SAVE), FLAG_HAS_ICON_FILE, "bitmap: HAS_ICON_FILE, pending cleared");
        eq(find(got, "ada").getFlags() & (FLAG_HAS_ICON_FILE | FLAG_ADAPTIVE_BITMAP), FLAG_HAS_ICON_FILE | FLAG_ADAPTIVE_BITMAP, "adaptive bitmap flags");
        eq(find(got, "res").getFlags() & FLAG_HAS_ICON_RES, FLAG_HAS_ICON_RES, "resource icon: HAS_ICON_RES");
        eq(find(got, "uri").getFlags() & FLAG_HAS_ICON_URI, FLAG_HAS_ICON_URI, "URI icon: HAS_ICON_URI");
        eq(find(got, "bmp").getBitmapPath(), null, "the publisher's clone carries no bitmap path (CLONE_REMOVE_ICON)");
        eq(find(got, "bmp").getIconType(), -1, "the publisher's clone carries no icon");
        eq(h.lastUsed.size(), 2, "the store references both bitmap files");
        eq(h.count(h.partial, "icon uri uri"), 1, "URI icon validation reported");
        File bmpDir = new File(h.dir, "shortcut_service/bitmaps");
        eq(bmpDir.listFiles().length, 2, "two bitmap files written");
        l.removeDynamicShortcuts(P, List.of("bmp"), 0);
        eq(bmpDir.listFiles().length, 1, "the removed shortcut's bitmap is deleted after the save");
        FItem foreign = new FItem("fr").icon(TYPE_RESOURCE); foreign.iconResPkg = "com.other";
        eq(thrown(() -> l.addDynamicShortcuts(P, list(foreign), 0)), "IllegalArgumentException: Icon resource must reside in shortcut owner package", "resource icon of another package");
        h.failCompress = true;
        l.addDynamicShortcuts(P, list(new FItem("bad").icon(TYPE_BITMAP)), 0);
        eq(find(dyn(l), "bad").getFlags() & FLAG_HAS_ICON_FILE, 0, "a bitmap that cannot be compressed leaves no icon flag");
        FItem upd = new FItem("res").icon(TYPE_BITMAP);
        h.failCompress = false;
        l.updateShortcuts(P, list(upd), 0);
        eq(find(dyn(l), "res").getFlags() & (FLAG_HAS_ICON_RES | FLAG_HAS_ICON_FILE), FLAG_HAS_ICON_FILE, "update replaces a resource icon by a bitmap");
    }

    // ---- manifest shortcuts ----
    static void manifest() throws Exception {
        Fake h = new Fake(tmp()); h.fg = true;
        h.manifest = max -> list(new FItem("m1").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE | FLAG_HAS_ICON_RES).rank(0),
                                 new FItem("m2").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(1));
        ShortcutLogic l = new ShortcutLogic(h);
        eq(ids(l.getShortcuts(P, FLAG_MATCH_MANIFEST, 0)), List.of("m1", "m2"), "manifest shortcuts published at the first call");
        check(((FItem) find(l.getShortcuts(P, FLAG_MATCH_MANIFEST, 0), "m1")).resolved, "resource names/values fixed up");
        eq(dyn(l).size(), 0, "manifest shortcuts are not dynamic");
        int parses = h.parses;
        dyn(l);
        eq(h.parses, parses, "same version: no rescan");
        l.setDynamicShortcuts(P, list(new FItem("d1")), 0);
        h.version = new long[] {2, 2000};
        h.manifest = max -> list(new FItem("m1").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0));
        eq(ids(l.getShortcuts(P, 15, 0)), List.of("d1", "m1"), "version change: m2 no longer in the manifest is dropped");
        eq(h.parses, parses + 1, "version change: one rescan");
        h.version = new long[] {3, 3000};
        h.main.remove(MAIN);
        h.manifest = max -> null;
        eq(ids(l.getShortcuts(P, 15, 0)), List.of(), "main activity gone: dynamic disabled and dropped, manifest ones dropped");
        // manifest shortcut pinned on the store survives removal from the manifest as disabled
        File d = tmp();
        writeStore(d, new FItem("mp").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE | FLAG_PINNED).rank(0));
        Fake h2 = new Fake(d); h2.version = new long[] {5, 5000};
        ShortcutLogic l2 = new ShortcutLogic(h2);
        Item mp = find(l2.getShortcuts(P, FLAG_MATCH_PINNED, 0), "mp");
        eq(mp.getFlags() & (FLAG_DISABLED | FLAG_MANIFEST | FLAG_PINNED | FLAG_IMMUTABLE), FLAG_DISABLED | FLAG_PINNED | FLAG_IMMUTABLE,
           "pinned manifest shortcut removed from the manifest: pinned, disabled, still immutable");
        eq(mp.getDisabledReason(), DISABLED_REASON_APP_CHANGED, "reason APP_CHANGED");
        eq(thrown(() -> l2.enableShortcuts(P, List.of("mp"), 0)), "IllegalArgumentException: Manifest shortcut ID=mp may not be manipulated via APIs", "it stays immutable");
    }

    // ---- pin requests and system-only methods ----
    static void pinAndSystem() throws Exception {
        Fake h = new Fake(tmp());
        ShortcutLogic l = new ShortcutLogic(h);
        eq(thrown(() -> eq(l.requestPinShortcut(P, new FItem("p"), 0), false, "requestPinShortcut from a background process: false")),
           "none", "requestPinShortcut from a background process does not throw (foreground per process, N-b)");
        eq(h.count(h.warn, "Launcher doesn't support requestPinnedShortcut()"), 0, "a background request stops before the launcher lookup");
        eq(h.count(h.partial, "a pin request from a process with no Activity launching or not stopped is answered false"), 1,
           "per-process foreground for pin requests: [PARTIAL]");
        eq(thrown(() -> l.requestPinShortcut(P, new FItem("p"), 0)), "none", "again");
        eq(h.count(h.partial, "a pin request from a process with no Activity"), 1, "the [PARTIAL] is said once");
        h.fg = true;
        eq(l.requestPinShortcut(P, new FItem("p"), 0), false, "requestPinShortcut with no default launcher: false");
        eq(h.count(h.warn, "Launcher doesn't support requestPinnedShortcut(). Shortcut not created."), 1, "AOSP's warning");
        FItem dis = new FItem("p"); dis.flags = FLAG_DISABLED;
        eq(thrown(() -> l.requestPinShortcut(P, dis, 0)), "IllegalArgumentException: Shortcut must be enabled", "requestPinShortcut disabled");
        FItem ex = new FItem("p"); ex.excluded = SURFACE_LAUNCHER;
        eq(thrown(() -> l.requestPinShortcut(P, ex, 0)), "IllegalArgumentException: Shortcut excluded from launcher cannot be pinned", "requestPinShortcut excluded");
        eq(thrown(() -> l.requestPinShortcut(P, null, 0)), "NullPointerException: null", "requestPinShortcut null");
        FItem other = new FItem("p"); other.pkg = "com.other";
        eq(thrown(() -> l.requestPinShortcut(P, other, 0)), "SecurityException: Shortcut package name mismatch", "requestPinShortcut of another package");
        eq(thrown(() -> l.createShortcutResultIntent(P, new FItem("p"), 0)), "none", "createShortcutResultIntent: AOSP's null (no default launcher)");
        eq(thrown(() -> l.createShortcutResultIntent(P, dis, 0)), "IllegalArgumentException: Shortcut must be enabled", "createShortcutResultIntent disabled");
        eq(dyn(l).size(), 0, "pin requests publish nothing");
        eq(thrown(() -> l.resetThrottling()), "SecurityException: Caller must be system or shell", "resetThrottling");
        eq(thrown(() -> l.getBackupPayload(0)), "SecurityException: Caller must be system", "getBackupPayload");
        eq(thrown(() -> l.applyRestore(new byte[0], 0)), "SecurityException: Caller must be system", "applyRestore");
        eq(thrown(() -> l.onApplicationActive(P, 0)),
           "SecurityException: uid 10123 does not have android.permission.RESET_SHORTCUT_MANAGER_THROTTLING.", "onApplicationActive");
        eq(thrown(() -> l.getShareTargets(P, new Object(), 0)),
           "SecurityException: getShareTargets: uid 10123 does not have android.permission.MANAGE_APP_PREDICTIONS.", "getShareTargets");
        eq(thrown(() -> l.getShareTargets("", new Object(), 0)), "IllegalArgumentException: packageName", "getShareTargets empty package");
        eq(thrown(() -> l.getShareTargets(P, null, 0)), "NullPointerException: intentFilter", "getShareTargets null filter");
        eq(thrown(() -> l.hasShareTargets(P, P, 0)),
           "SecurityException: hasShareTargets: uid 10123 does not have android.permission.MANAGE_APP_PREDICTIONS.", "hasShareTargets");
        h.uid = 1000;
        check(thrown(() -> l.resetThrottling()).startsWith("UnsupportedOperationException"), "system caller: resetThrottling passes the check");
        h.uid = 10123;
        h.perms.add(RESET_SHORTCUT_MANAGER_THROTTLING);
        for (int i = 0; i < 3; i++) { h.fg = false; l.setDynamicShortcuts(P, list(new FItem("s")), 0); }
        eq(l.getRemainingCallCount(P, 0), 7, "counting in the background");
        l.onApplicationActive(P, 0);
        eq(l.getRemainingCallCount(P, 0), 10, "onApplicationActive with the permission resets");
        h.home = "com.launcher"; h.confirm = "com.launcher/.Confirm"; h.fg = true;
        check(thrown(() -> l.requestPinShortcut(P, new FItem("p"), 0)).startsWith("UnsupportedOperationException"),
              "a launcher that confirms pins: the request cannot be delivered from here (UOE)");
        eq(h.count(h.partial, "[PARTIAL] shortcut S4 - requestPinShortcut"), 1, "and it says so once");
    }

    // ---- persistence ----
    static void persistence() throws Exception {
        File d = tmp();
        Fake h = new Fake(d);
        ShortcutLogic l = new ShortcutLogic(h);
        l.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b").act(SECOND)), 0);
        l.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b").act(SECOND)), 0);
        long reset = l.getRateLimitResetTime(P, 0);
        Fake h2 = new Fake(d);
        h2.now += 1000;
        ShortcutLogic l2 = new ShortcutLogic(h2);
        List<Item> got = dyn(l2);
        eq(ids(got), List.of("a", "b"), "a new process sees the same shortcuts");
        eq(find(got, "b").getActivity(), SECOND, "with their activities");
        eq(l2.getRemainingCallCount(P, 0), 8, "and the same call count");
        eq(l2.getRateLimitResetTime(P, 0), reset, "and the same reset time");
        eq(h2.count(h2.err, "Failed"), 0, "clean load");
        // a malformed entry is skipped, the rest stays
        File f = new File(d, "shortcut_service/shortcuts.store");
        String s = new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
        Files.write(f.toPath(), (s + "item " + Base64.getEncoder().encodeToString("garbage".getBytes(StandardCharsets.UTF_8)) + "\n").getBytes(StandardCharsets.UTF_8));
        Fake h3 = new Fake(d);
        ShortcutLogic l3 = new ShortcutLogic(h3);
        eq(ids(dyn(l3)), List.of("a", "b"), "a malformed entry is skipped");
        eq(h3.count(h3.err, "Failed parsing shortcut."), 1, "and logged");
        // a corrupt store starts empty
        Files.write(f.toPath(), "not a store".getBytes(StandardCharsets.UTF_8));
        Fake h4 = new Fake(d);
        ShortcutLogic l4 = new ShortcutLogic(h4);
        eq(dyn(l4).size(), 0, "a corrupt store: empty");
        eq(h4.count(h4.err, "Failed to read file"), 1, "and logged");
        // another package's store in this data dir is not taken
        writeStore(d, new FItem("x").act(MAIN).flags(FLAG_DYNAMIC));
        String st = new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8).replace("package " + P, "package com.other");
        Files.write(f.toPath(), st.getBytes(StandardCharsets.UTF_8));
        Fake h5 = new Fake(d);
        eq(dyn(new ShortcutLogic(h5)).size(), 0, "a store of another package is not loaded");
        // no data dir
        Fake h6 = new Fake(null);
        eq(thrown(() -> dyn(new ShortcutLogic(h6))), "IllegalStateException: shortcut: the app has no data directory for its shortcut store", "no data dir");
        // a save that fails keeps the in-memory state (SS.saveDirtyInfo logs)
        File ro = tmp();
        Fake h7 = new Fake(ro);
        ShortcutLogic l7 = new ShortcutLogic(h7);
        dyn(l7);
        new File(ro, "shortcut_service").mkdirs();
        new File(ro, "shortcut_service/shortcuts.store.tmp-" + h7.pid + "/x").mkdirs();   // this process's temp file cannot be created
        l7.setDynamicShortcuts(P, list(new FItem("z")), 0);
        eq(ids(dyn(l7)), List.of("z"), "failed save: the call still took effect");
        eq(h7.count(h7.err, "Exception in saveDirtyInfo"), 1, "failed save logged as AOSP does");
        eq(h.count(h.partial, "shortcuts are kept for the app but no launcher shows them"), 1, "launcher [PARTIAL] once per logic");
        eq(h.io + "/" + h7.io, "0/0", "every store access restores the caller's disk I/O policy");
        check(h.ioCalls >= 2 && h7.ioCalls >= 2, "load and save run under the lifted disk I/O policy");
        eq(h.badRestore + "/" + h7.badRestore, "0/0", "each restore gets the token of its own lift");
    }

    // ---- F1: foreground is an Activity being launched or not stopped (AMS PROCESS_STATE_TOP) ----
    static void foreground() throws Exception {
        Fake h = new Fake(tmp());
        ShortcutLogic l = new ShortcutLogic(h);
        h.states = new int[] {0};   // PRE_ON_CREATE: the record exists, onCreate is running
        eq(thrown(() -> eq(l.requestPinShortcut(P, new FItem("p"), 0), false, "pin request during onCreate: false")), "none",
           "pin request during onCreate does not throw (AOSP: the process is TOP)");
        int[][] fgStates = {{1}, {2}, {3}, {4}, {7}, {5, 2}, {6, 4}};
        final String noLauncher = "Launcher doesn't support requestPinnedShortcut()";
        for (int[] st : fgStates) {
            h.states = st;
            int w0 = h.count(h.warn, noLauncher);
            eq(thrown(() -> l.requestPinShortcut(P, new FItem("p"), 0)), "none", "foreground with states " + Arrays.toString(st));
            eq(h.count(h.warn, noLauncher) - w0, 1, "foreground with states " + Arrays.toString(st) + ": passes the foreground check");
        }
        int[][] bgStates = {{}, {5}, {6}, {5, 6}, {-1}};
        for (int[] st : bgStates) {
            h.states = st;
            int w0 = h.count(h.warn, noLauncher);
            eq(thrown(() -> eq(l.requestPinShortcut(P, new FItem("p"), 0), false, "background: false")), "none",
               "background with states " + Arrays.toString(st) + ": no throw (N-b)");
            eq(h.count(h.warn, noLauncher) - w0, 0, "background with states " + Arrays.toString(st) + ": stops at the foreground check");
        }
        h.states = new int[] {};
        h.launching = 1;
        int wl = h.count(h.warn, noLauncher);
        eq(thrown(() -> l.requestPinShortcut(P, new FItem("p"), 0)), "none", "a launch in flight (before the record exists) is foreground");
        eq(h.count(h.warn, noLauncher) - wl, 1, "a launch in flight passes the foreground check");
        h.launching = 0;
        eq(h.count(h.partial, "a foreground service does not count"), 1, "foreground-service [PARTIAL] once");
        // throttling: calls from onCreate on every cold start do not use up the quota
        for (int i = 0; i < 15; i++) {
            h.states = new int[] {i % 2 == 0 ? 0 : 1};
            check(l.setDynamicShortcuts(P, list(new FItem("s")), 0), "set from onCreate/onStart " + (i + 1) + " accepted");
        }
        h.states = new int[] {5};
        eq(l.getRemainingCallCount(P, 0), 9, "in the background afterwards only the last foreground call counts (AOSP resets before each)");
    }

    // ---- F2: the app's processes share one store ----
    static void multiProcess() throws Exception {
        File d = tmp();
        Fake ha = new Fake(d), hb = new Fake(d);
        ha.fg = true; hb.fg = true; hb.pid = ha.pid + 1;
        ShortcutLogic a = new ShortcutLogic(ha), b = new ShortcutLogic(hb);
        dyn(a); dyn(b);   // both processes have loaded the store
        a.setDynamicShortcuts(P, list(new FItem("fromA").icon(TYPE_BITMAP)), 0);
        b.addDynamicShortcuts(P, list(new FItem("fromB")), 0);
        eq(ids(dyn(a)), List.of("fromA", "fromB"), "process A sees B's add");
        eq(ids(dyn(b)), List.of("fromA", "fromB"), "process B kept A's set");
        eq(ids(dyn(new ShortcutLogic(new Fake(d)))), List.of("fromA", "fromB"), "after a restart the disk holds both");
        File[] bmps = new File(d, "shortcut_service/bitmaps").listFiles();
        eq(bmps == null ? 0 : bmps.length, 1, "B's save did not delete A's icon file");
        b.removeDynamicShortcuts(P, List.of("fromA"), 0);
        bmps = new File(d, "shortcut_service/bitmaps").listFiles();
        eq(bmps == null ? 0 : bmps.length, 0, "removing A's shortcut in B deletes its icon file");
        eq(ids(dyn(a)), List.of("fromB"), "A sees B's removal");
        // the call counter is one for the app
        File d2 = tmp();
        List<ShortcutLogic> ps = new ArrayList<>();
        for (int i = 0; i < 3; i++) { Fake h = new Fake(d2); h.pid = 7000 + i; ShortcutLogic l = new ShortcutLogic(h); l.getRemainingCallCount(P, 0); ps.add(l); }
        int ok = 0;
        for (ShortcutLogic l : ps) for (int i = 0; i < 10; i++) if (l.setDynamicShortcuts(P, list(new FItem("s")), 0)) ok++;
        eq(ok, 10, "3 background processes share the 10 calls of an interval (AOSP: one counter)");
        eq(ps.get(0).getRemainingCallCount(P, 0), 0, "and each sees none left");
        // per-process temporary file; a dead writer's temp is removed under the lock
        File sd = new File(d, "shortcut_service");
        File dead = new File(sd, "shortcuts.store.tmp-99999");
        Files.write(dead.toPath(), "half".getBytes(StandardCharsets.UTF_8));
        a.addDynamicShortcuts(P, list(new FItem("x")), 0);
        check(!dead.exists(), "a dead writer's temporary store is removed");
        for (File f : sd.listFiles()) check(!f.getName().startsWith("shortcuts.store.tmp"), "no temporary store left: " + f.getName());
        check(ha.dirSyncs > 0, "the directory is synced after the rename");
        eq(ha.ioOutsideLock + "/" + hb.ioOutsideLock, "0/0", "every store read and write happens under the app-wide lock");
        eq(Fake.lockConflicts, 0, "the lock is always released at the end of a call");
        check(ha.locks > 0 && !ha.locked && !hb.locked, "locks taken and released");
        // the generation decides: an unchanged store is not re-read
        long before = ShortcutLogic.readGeneration(new File(sd, "shortcuts.store"));
        dyn(a);
        eq(ShortcutLogic.readGeneration(new File(sd, "shortcuts.store")), before, "a read stores nothing");
        // no lock: nothing is written, the process keeps its change, the refusal is logged
        Fake hc = new Fake(d); hc.fg = true;
        ShortcutLogic c = new ShortcutLogic(hc);
        dyn(c);
        hc.lockFails = true;
        c.addDynamicShortcuts(P, list(new FItem("nolock")), 0);
        eq(ShortcutLogic.readGeneration(new File(sd, "shortcuts.store")), before, "without the lock the store is not written");
        eq(hc.count(hc.err, "the shortcut store lock is unavailable, not saved"), 1, "and the refusal is logged");
        check(find(dyn(a), "nolock") == null, "other processes do not see the unsaved change");
    }

    // ---- N-a: the store lock is waited for at most STORE_LOCK_WAIT_MS (a frozen holder must not cause an ANR) ----
    static final Object TIMEOUT = new Object() { public String toString() { return "TIMEOUT"; } };
    static long ms(long t0) { return (System.nanoTime() - t0) / 1_000_000; }
    /** c on a daemon thread; TIMEOUT when it has not returned after ms (it stays blocked). */
    static Object within(long ms, java.util.concurrent.Callable<Object> c) throws Exception {
        FutureTask<Object> f = new FutureTask<>(c);
        Thread t = new Thread(f, "bounded");
        t.setDaemon(true);
        t.start();
        try { return f.get(ms, TimeUnit.MILLISECONDS); } catch (TimeoutException e) { return TIMEOUT; }
    }
    static String javaBin() { return Paths.get(System.getProperty("java.home"), "bin", "java").toString(); }
    /** Another process holding the lock: it lets go after ms, or (ms 0) when its stdin closes. */
    static Process holdInChild(File lockFile, long ms) throws Exception {
        Process p = new ProcessBuilder(javaBin(), "-cp", System.getProperty("java.class.path"), "adapter.shortcut.ShortcutHostTest",
                "--hold", lockFile.getPath(), Long.toString(ms)).redirectErrorStream(true).start();
        String line = new BufferedReader(new InputStreamReader(p.getInputStream())).readLine();
        if (!"HELD".equals(line)) throw new IllegalStateException("holder did not take the lock: " + line);
        return p;
    }
    static void hold(String path, long ms) throws Exception {
        try (RandomAccessFile raf = new RandomAccessFile(path, "rw"); FileLock l = raf.getChannel().lock()) {
            System.out.println("HELD");
            System.out.flush();
            if (ms > 0) Thread.sleep(ms); else while (System.in.read() >= 0) { }
        }
    }
    /** Whether another process could take the lock now: "held" or "free". */
    static String probeInChild(File lockFile) throws Exception {
        Process p = new ProcessBuilder(javaBin(), "-cp", System.getProperty("java.class.path"), "adapter.shortcut.ShortcutHostTest",
                "--probe", lockFile.getPath()).redirectErrorStream(true).start();
        String line = new BufferedReader(new InputStreamReader(p.getInputStream())).readLine();
        p.waitFor();
        return line;
    }
    static void probe(String path) throws Exception {
        try (RandomAccessFile raf = new RandomAccessFile(path, "rw")) {
            FileLock l = raf.getChannel().tryLock();
            System.out.println(l == null ? "held" : "free");
            if (l != null) l.release();
        }
    }

    static void storeLockBounded() throws Exception {
        final long B = STORE_LOCK_WAIT_MS;
        check(B >= 1000 && B <= 2000, "the wait budget is about 1.5 s: " + B);
        File d = tmp();
        final File lf = new File(d, "shortcuts.lock");
        // free: taken at once
        long t0 = System.nanoTime();
        Object[] tok = tryLockStoreFile(lf, B);
        check(tok != null && ms(t0) < 500, "a free lock is taken at once");
        if (tok != null) {
            releaseStoreFile(tok);
            check(!((RandomAccessFile) tok[0]).getChannel().isOpen(), "release closes the lock's channel (no descriptor leak)");
        }
        // in-process overlap (the #94 lock drop): a second caller in this process is refused at once and opens no
        // descriptor of the file -- closing one would drop the first holder's POSIX lock -- so another process cannot
        // take the lock while the first holder is inside
        Object[] first = tryLockStoreFile(lf, B);
        check(first != null, "the first holder in this process takes the lock");
        t0 = System.nanoTime();
        Object[] second = tryLockStoreFile(new File(d, "./shortcuts.lock"), B);   // the same file, spelled differently
        long el0 = ms(t0);
        eq(second, null, "a second caller in the same process is refused");
        check(el0 < 100, "... at once, without waiting: " + el0 + " ms");
        eq(probeInChild(lf), "held", "while the first holder is inside, another process cannot take the lock");
        Object r0 = within(B + 3000, () -> tryLockStoreFile(lf, 300));
        eq(r0, null, "a second caller on another thread of the process is refused too");
        eq(probeInChild(lf), "held", "and the first holder still holds the lock");
        if (first != null) releaseStoreFile(first);
        eq(probeInChild(lf), "free", "after the first holder releases, another process can take it");
        Object[] again = tryLockStoreFile(lf, B);
        check(again != null, "and this process can take it again");
        if (again != null) releaseStoreFile(again);
        // another process lets go within the budget: a retry takes it
        Process p = holdInChild(lf, 400);
        t0 = System.nanoTime();
        Object r = within(B + 3000, () -> tryLockStoreFile(lf, B));
        long el = ms(t0);
        check(r instanceof Object[], "a holder that lets go within the budget: a retry takes the lock (" + el + " ms)");
        check(el < B, "... before the budget runs out: " + el + " ms");
        if (r instanceof Object[]) releaseStoreFile((Object[]) r);
        p.waitFor();
        // another process holds it and does not let go (frozen): null after about the budget, not a blocked caller
        Process frozen = holdInChild(lf, 0);
        try {
            t0 = System.nanoTime();
            r = within(B + 3000, () -> tryLockStoreFile(lf, B));
            el = ms(t0);
            check(r != TIMEOUT, "a lock held by a frozen process does not block the caller (bounded wait)");
            eq(r, null, "a lock held by another process: null");
            check(el >= B - 50 && el <= B + 500, "returned after about the budget: " + el + " ms");
            // an interrupt ends the wait at once; the flag is restored
            final Object[] res = new Object[2];
            Thread w = new Thread(() -> {
                try { res[0] = tryLockStoreFile(lf, B); } catch (Exception e) { res[0] = e; }
                res[1] = Thread.currentThread().isInterrupted();
            });
            w.setDaemon(true);
            w.start();
            Thread.sleep(200);
            t0 = System.nanoTime();
            w.interrupt();
            w.join(B + 3000);
            check(!w.isAlive() && ms(t0) < 500, "an interrupt ends the wait: " + ms(t0) + " ms");
            eq(res[0], null, "interrupted: null");
            eq(res[1], true, "interrupted: the thread's interrupt flag is restored");
        } finally {
            frozen.getOutputStream().close();
            frozen.waitFor();
        }
        // through the logic: a write while another process holds the lock is refused within the bound, nothing is corrupted
        File d2 = tmp();
        Fake hl = new Fake(d2); hl.realLock = true;
        final ShortcutLogic L = new ShortcutLogic(hl);
        L.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b")), 0);
        File store = new File(d2, "shortcut_service/shortcuts.store");
        byte[] before = Files.readAllBytes(store.toPath());
        long g0 = readGeneration(store);
        check(hl.locks > 0 && !hl.locked, "the real lock was taken and released");
        Process fz = holdInChild(new File(d2, "shortcut_service/shortcuts.lock"), 0);
        try {
            t0 = System.nanoTime();
            r = within(B + 3000, () -> L.addDynamicShortcuts(P, list(new FItem("c")), 0));
            el = ms(t0);
            check(r != TIMEOUT && el <= B + 500, "a write while a frozen process holds the lock returns within the bound: " + el + " ms");
            check(Arrays.equals(Files.readAllBytes(store.toPath()), before), "the store is not written (byte for byte)");
            eq(hl.count(hl.err, "the shortcut store lock is unavailable, not saved"), 1, "the refused write is logged");
            for (File f : store.getParentFile().listFiles()) check(!f.getName().startsWith("shortcuts.store.tmp"), "no temporary store left: " + f.getName());
            // a read in another process meanwhile: bounded, answers from the last saved store
            Fake hr = new Fake(d2); hr.realLock = true;
            final ShortcutLogic R = new ShortcutLogic(hr);
            t0 = System.nanoTime();
            r = within(B + 3000, () -> ids(dyn(R)));
            el = ms(t0);
            eq(r, List.of("a", "b"), "a read without the lock answers from the last saved store");
            check(el <= B + 500, "... within the bound: " + el + " ms");
        } finally {
            fz.getOutputStream().close();
            fz.waitFor();
        }
        Fake hn = new Fake(d2);
        eq(ids(dyn(new ShortcutLogic(hn))), List.of("a", "b"), "after the holder lets go the store is intact");
        eq(hn.count(hn.err, "Failed"), 0, "and loads cleanly");
        eq(readGeneration(store), g0, "at the generation of the last locked save");
        L.addDynamicShortcuts(P, list(new FItem("d")), 0);
        eq(readGeneration(store), g0 + 1, "once the lock is free the next write is saved");
        eq(ids(dyn(new ShortcutLogic(new Fake(d2)))), List.of("a", "b", "c", "d"),
           "the process kept its unsaved change and saved it with its next locked write (SS.saveDirtyInfo keeps state)");
        // OverlappingFileLockException (this JVM already holds the lock through another channel) is "busy"
        File d3 = tmp();
        final File lf3 = new File(d3, "shortcuts.lock");
        try (RandomAccessFile other = new RandomAccessFile(lf3, "rw"); FileLock ol = other.getChannel().lock()) {
            t0 = System.nanoTime();
            r = within(B + 3000, () -> tryLockStoreFile(lf3, 300));
            el = ms(t0);
            eq(r, null, "OverlappingFileLockException: busy, null (no exception)");
            check(el >= 250 && el <= 800, "... after its budget: " + el + " ms");
            eq(probeInChild(lf3), "held", "the JVM's other lock survives the failed attempt (its channel is not closed)");
        }
        Object[] t3 = tryLockStoreFile(lf3, B);
        check(t3 != null, "after the other channel lets go the lock is taken");
        if (t3 != null) releaseStoreFile(t3);
        eq(probeInChild(lf3), "free", "and released");
    }

    static void deleteTree(File f) {
        File[] fs = f.listFiles();
        if (fs != null) for (File c : fs) deleteTree(c);
        f.delete();
    }

    // ---- N-c: app data cleared while the app runs ----
    static void dataCleared() throws Exception {
        // one process: the store is gone, the state and the call count restart
        File d = tmp();
        Fake h = new Fake(d);
        ShortcutLogic l = new ShortcutLogic(h);
        for (int i = 0; i < 3; i++) l.setDynamicShortcuts(P, list(new FItem("s" + i)), 0);
        eq(l.getRemainingCallCount(P, 0), 7, "three background calls counted");
        deleteTree(new File(d, "shortcut_service"));
        eq(l.getRemainingCallCount(P, 0), 10, "store gone (app data cleared): the call count restarts");
        eq(dyn(l).size(), 0, "and the shortcuts are gone");
        // two processes, ABA: the re-created store comes back to the generation A holds
        File d2 = tmp();
        Fake ha = new Fake(d2); ha.pid = 5001;
        ShortcutLogic a = new ShortcutLogic(ha);
        for (int i = 0; i < 3; i++) a.setDynamicShortcuts(P, list(new FItem("old" + i)), 0);
        File st = new File(d2, "shortcut_service/shortcuts.store");
        long ga = readGeneration(st);
        Object ida = readStamp(st)[1];
        check(ida instanceof String && !((String) ida).isEmpty(), "a created store carries an id");
        deleteTree(new File(d2, "shortcut_service"));
        Fake hb = new Fake(d2); hb.pid = 5002;
        ShortcutLogic b = new ShortcutLogic(hb);
        b.setDynamicShortcuts(P, list(new FItem("new")), 0);
        Object idb = readStamp(st)[1];
        for (int i = 0; i < 20 && readGeneration(st) < ga; i++) b.removeDynamicShortcuts(P, List.of("none"), 0);
        eq(readGeneration(st), ga, "the re-created store reached the generation A holds");
        eq(readStamp(st)[1], idb, "a store keeps its id across saves");
        check(!Objects.equals(idb, ida), "the re-created store has another id");
        int rb = b.getRemainingCallCount(P, 0);
        eq(ids(dyn(a)), List.of("new"), "A re-reads the re-created store (same generation, other id)");
        eq(a.getRemainingCallCount(P, 0), rb, "and takes its call count");
        check(rb != 7, "(B's count differs from A's old one: " + rb + ")");
        // a store from before store ids gets one at its next save
        File d4 = tmp();
        writeStore(d4, new FItem("x").act(MAIN).flags(FLAG_DYNAMIC));
        Fake h4 = new Fake(d4); h4.fg = true;
        ShortcutLogic l4 = new ShortcutLogic(h4);
        l4.addDynamicShortcuts(P, list(new FItem("y")), 0);
        File st4 = new File(d4, "shortcut_service/shortcuts.store");
        check(readStamp(st4)[1] instanceof String, "an old store gets an id at its next save");
        eq(ids(dyn(new ShortcutLogic(new Fake(d4)))), List.of("x", "y"), "and keeps its shortcuts");
    }

    // ---- reviewer gaps: eviction order, pushOutExcess, push at a manifest-filled limit, roll-over boundary, check order ----
    // E2 floating-vs-dynamic, E3 pinned not counted, E6 people-tile cache priority and E8 invisible shortcuts in
    // deleteAllDynamic need PINNED / CACHED / restore-blocked shortcuts, which only a launcher, the notification
    // system or a restore create; none exists here, so an app on this platform cannot reach them.  E3, E6 and E8
    // are still checked below from a store that holds such shortcuts (the store keeps every AOSP flag).
    static void evictionAndOrder() throws Exception {
        // E1: among shortcuts that are none of manifest / dynamic / cached, the oldest is evicted first
        File d = tmp();
        FItem oldOne = new FItem("old").act(MAIN); oldOne.ts = 1;
        FItem newOne = new FItem("new").act(MAIN); newOne.ts = 2;
        FItem dy = new FItem("d1").act(MAIN).flags(FLAG_DYNAMIC).rank(0);
        writeStore(d, oldOne, newOne, dy);
        Fake h = new Fake(d); h.fg = true; h.constants = "max_shortcuts_per_app=3";
        ShortcutLogic l = new ShortcutLogic(h);
        l.addDynamicShortcuts(P, list(new FItem("n")), 0);
        File sf = new File(d, "shortcut_service/shortcuts.store");
        String st = new String(Files.readAllBytes(sf.toPath()), StandardCharsets.UTF_8);
        List<String> kept = new ArrayList<>();
        for (String line : st.split("\n")) if (line.startsWith("item ")) kept.add(FItem.decode(new String(Base64.getDecoder().decode(line.substring(5)), StandardCharsets.UTF_8)).id);
        Collections.sort(kept);
        eq(kept, List.of("d1", "n", "new"), "per-app limit: the oldest non-dynamic shortcut is evicted (TYPE_RANK_AND_TIME)");
        // E7: among dynamic shortcuts the highest rank is evicted
        Fake h2 = new Fake(tmp()); h2.fg = true; h2.constants = "max_shortcuts_per_app=3";
        ShortcutLogic l2 = new ShortcutLogic(h2);
        l2.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b"), new FItem("c")), 0);
        l2.addDynamicShortcuts(P, list(new FItem("x")), 0);
        eq(ids(dyn(l2)), List.of("a", "b", "x"), "per-app limit: the dynamic shortcut with the highest rank goes");
        // E5: a manifest update pushes out the dynamic shortcuts beyond the per-activity limit
        Fake h3 = new Fake(tmp()); h3.fg = true; h3.constants = "max_shortcuts=3";
        ShortcutLogic l3 = new ShortcutLogic(h3);
        l3.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b"), new FItem("c")), 0);
        h3.version = new long[] {2, 2000};
        h3.manifest = max -> list(new FItem("m1").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0),
                                  new FItem("m2").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(1));
        eq(ids(l3.getShortcuts(P, 15, 0)), List.of("a", "m1", "m2"), "pushOutExcessShortcuts keeps 3: manifest first, then the lowest rank");
        // E9: a push when manifest shortcuts fill the activity is refused
        Fake h4 = new Fake(tmp()); h4.fg = true; h4.constants = "max_shortcuts=2";
        h4.manifest = max -> list(new FItem("m1").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(0),
                                  new FItem("m2").act(MAIN).flags(FLAG_MANIFEST | FLAG_IMMUTABLE).rank(1));
        ShortcutLogic l4 = new ShortcutLogic(h4);
        eq(thrown(() -> l4.pushDynamicShortcut(P, new FItem("p"), 0)), "none", "push at a manifest-filled limit does not throw");
        eq(ids(l4.getShortcuts(P, 15, 0)), List.of("m1", "m2"), "and adds nothing");
        eq(h4.count(h4.err, "Failed to remove manifest shortcut while pushing dynamic shortcut p"), 1, "AOSP's error log");
        // R4: the interval rolls over exactly at last reset + interval
        Fake h5 = new Fake(tmp());
        ShortcutLogic l5 = new ShortcutLogic(h5);
        long reset = l5.getRateLimitResetTime(P, 0);
        for (int i = 0; i < 10; i++) l5.setDynamicShortcuts(P, list(new FItem("s")), 0);
        h5.now = reset - 1;
        eq(l5.getRemainingCallCount(P, 0), 0, "one ms before the reset time: still throttled");
        h5.now = reset;
        eq(l5.getRemainingCallCount(P, 0), 10, "at the reset time exactly: a new interval");
        eq(l5.getRateLimitResetTime(P, 0), reset + 86_400_000L, "the next reset time");
        // R10: the per-activity count is checked before the throttle
        for (int i = 0; i < 10; i++) l5.setDynamicShortcuts(P, list(new FItem("s")), 0);
        List<Item> s16 = new ArrayList<>();
        for (int i = 0; i < 16; i++) s16.add(new FItem("s" + i));
        eq(thrown(() -> l5.setDynamicShortcuts(P, s16, 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded",
           "throttled and over the limit: set throws (count check first)");
        eq(thrown(() -> l5.addDynamicShortcuts(P, s16, 0)), "IllegalArgumentException: Max number of dynamic shortcuts exceeded",
           "throttled and over the limit: add throws (count check first)");
        eq(thrown(() -> l5.updateShortcuts(P, list(new FItem("s").act(SECOND)), 0)).startsWith("none"), true, "update throttled: false, no throw");
        // E3: pinned shortcuts do not count toward the per-app limit
        File d7 = tmp();
        writeStore(d7, new FItem("p1").act(MAIN).flags(FLAG_PINNED), new FItem("p2").act(MAIN).flags(FLAG_PINNED));
        Fake h7 = new Fake(d7); h7.fg = true; h7.constants = "max_shortcuts_per_app=3";
        ShortcutLogic l7 = new ShortcutLogic(h7);
        l7.setDynamicShortcuts(P, list(new FItem("a"), new FItem("b"), new FItem("c")), 0);
        eq(ids(l7.getShortcuts(P, 15, 0)), List.of("a", "b", "c", "p1", "p2"), "per-app limit: pinned shortcuts are not counted");
        // E6: among cached shortcuts, bubbles go before the people tile
        File d8 = tmp();
        writeStore(d8, new FItem("tile").act(MAIN).flags(FLAG_CACHED_PEOPLE_TILE), new FItem("bub").act(MAIN).flags(FLAG_CACHED_BUBBLES));
        Fake h8 = new Fake(d8); h8.fg = true; h8.constants = "max_shortcuts_per_app=3";
        ShortcutLogic l8 = new ShortcutLogic(h8);
        l8.addDynamicShortcuts(P, list(new FItem("a")), 0);
        l8.addDynamicShortcuts(P, list(new FItem("b")), 0);
        eq(ids(l8.getShortcuts(P, 15, 0)), List.of("a", "b", "tile"), "per-app limit: the bubble-cached one goes before the people tile");
        // E8: removeAllDynamicShortcuts leaves restore-blocked (invisible) dynamic shortcuts alone
        File d9 = tmp();
        FItem hid = new FItem("hid").act(MAIN).flags(FLAG_DYNAMIC).rank(0); hid.dreason = 103;
        writeStore(d9, hid, new FItem("vis").act(MAIN).flags(FLAG_DYNAMIC).rank(1));
        Fake h9 = new Fake(d9); h9.fg = true;
        ShortcutLogic l9 = new ShortcutLogic(h9);
        l9.removeAllDynamicShortcuts(P, 0);
        String st9 = new String(Files.readAllBytes(new File(d9, "shortcut_service/shortcuts.store").toPath()), StandardCharsets.UTF_8);
        String hidFlags = "gone";
        for (String line : st9.split("\n")) if (line.startsWith("item ")) {
            FItem fi = FItem.decode(new String(Base64.getDecoder().decode(line.substring(5)), StandardCharsets.UTF_8));
            if (fi.id.equals("hid")) hidFlags = Integer.toString(fi.flags & FLAG_DYNAMIC);
            check(!fi.id.equals("vis"), "the visible dynamic shortcut is removed");
        }
        eq(hidFlags, Integer.toString(FLAG_DYNAMIC), "the invisible dynamic shortcut is kept, still dynamic");
        // C2: a package sharing this uid passes verifyCaller but is served by its own process
        Fake h6 = new Fake(tmp()); h6.pkgs.put("com.shared", 10123);
        ShortcutLogic l6 = new ShortcutLogic(h6);
        check(thrown(() -> l6.getShortcuts("com.shared", FLAG_MATCH_DYNAMIC, 0)).startsWith("UnsupportedOperationException"),
              "sharedUserId sibling: UnsupportedOperationException (documented gap)");
    }
}
'''

# AOSP 17 IShortcutService (core/java/android/content/pm/IShortcutService.aidl) and what each adapter body must do.
AIDL = {
    'setDynamicShortcuts': r'return logic\(\)\.setDynamicShortcuts\(packageName, itemsIn\(shortcutInfoList\), userId\);',
    'addDynamicShortcuts': r'return logic\(\)\.addDynamicShortcuts\(packageName, itemsIn\(shortcutInfoList\), userId\);',
    'removeDynamicShortcuts': r'logic\(\)\.removeDynamicShortcuts\(packageName, copyIds\(shortcutIds\), userId\);',
    'removeAllDynamicShortcuts': r'logic\(\)\.removeAllDynamicShortcuts\(packageName, userId\);',
    'updateShortcuts': r'return logic\(\)\.updateShortcuts\(packageName, itemsIn\(shortcuts\), userId\);',
    'requestPinShortcut': r'return logic\(\)\.requestPinShortcut\(packageName, itemIn\(shortcut\), userId\);',
    'createShortcutResultIntent': r'logic\(\)\.createShortcutResultIntent\(packageName, itemIn\(shortcut\), userId\);\s*return null;',
    'disableShortcuts': r'logic\(\)\.disableShortcuts\(packageName, copyIds\(shortcutIds\), disabledMessage, disabledMessageResId, userId\);',
    'enableShortcuts': r'logic\(\)\.enableShortcuts\(packageName, copyIds\(shortcutIds\), userId\);',
    'getMaxShortcutCountPerActivity': r'return logic\(\)\.getMaxShortcutCountPerActivity\(packageName, userId\);',
    'getRemainingCallCount': r'return logic\(\)\.getRemainingCallCount\(packageName, userId\);',
    'getRateLimitResetTime': r'return logic\(\)\.getRateLimitResetTime\(packageName, userId\);',
    'getIconMaxDimensions': r'return logic\(\)\.getIconMaxDimensions\(packageName, userId\);',
    'reportShortcutUsed': r'logic\(\)\.reportShortcutUsed\(packageName, shortcutId, userId\);',
    'resetThrottling': r'logic\(\)\.resetThrottling\(\);',
    'onApplicationActive': r'try \{\s*logic\(\)\.onApplicationActive\(packageName, userId\);\s*\} catch \(RuntimeException e\) \{',
    'getBackupPayload': r'return logic\(\)\.getBackupPayload\(user\);',
    'applyRestore': r'logic\(\)\.applyRestore\(payload, user\);',
    'isRequestPinItemSupported': r'return logic\(\)\.isRequestPinItemSupported\(packageName, user, requestType\);',
    'getShareTargets': r'logic\(\)\.getShareTargets\(packageName, filter, userId\);[^\n]*\n\s*throw new AssertionError',
    'hasShareTargets': r'return logic\(\)\.hasShareTargets\(packageName, packageToCheck, userId\);',
    'removeLongLivedShortcuts': r'logic\(\)\.removeLongLivedShortcuts\(packageName, copyIds\(shortcutIds\), userId\);',
    'getShortcuts': r'return itemsOut\(logic\(\)\.getShortcuts\(packageName, matchFlags, userId\)\);',
    'pushDynamicShortcut': r'logic\(\)\.pushDynamicShortcut\(packageName, itemIn\(shortcut\), userId\);',
}
AUDIT_EXTRA = 19


def body_of(src, start):
    i = src.index('{', start - 1 if start and src[start - 1] == '{' else start)
    depth = 0
    for j in range(i, len(src)):
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    return src[i:]


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    for name, pat in AIDL.items():
        m = re.search(r'@Override\s+public [\w.<>\[\] ]+ %s\(' % name, src)
        if not m:
            out.append('FAIL adapter: %s not overridden' % name)
            continue
        if not re.search(pat, body_of(src, m.end()), re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
    if 'extends IShortcutService.Stub implements IShortcutService' not in src:
        out.append('FAIL adapter: direct implements IShortcutService missing')
    m = re.search(r'private static ShortcutLogic\.Item itemIn\(ShortcutInfo si\) \{', src)
    if not m or 'new InfoItem(parcelCopy(si))' not in body_of(src, m.end()):
        out.append('FAIL adapter: incoming shortcuts must be Parcel-copied')
    m = re.search(r'private static ParceledListSlice<ShortcutInfo> itemsOut\(', src)
    if not m or 'out.add(parcelCopy(((InfoItem) it).si));' not in body_of(src, m.end()):
        out.append('FAIL adapter: returned shortcuts must be Parcel-copied')
    m = re.search(r'public String homeRoleHolder\(int userId\) \{', src)
    if not m or not re.fullmatch(r'\{\s*//[^\n]*\n\s*return null;\s*\}', body_of(src, m.end())):
        out.append('FAIL adapter: homeRoleHolder must answer no holder')
    m = re.search(r'public int\[\] activityLifecycleStates\(\) \{', src)
    if not m or 'return ForegroundProbe.lifecycleStates();' not in body_of(src, m.end()):
        out.append('FAIL adapter: activity lifecycle states must come from ForegroundProbe')
    m = re.search(r'public int launchingActivities\(\) \{', src)
    if not m or 'return ForegroundProbe.launchingActivities();' not in body_of(src, m.end()):
        out.append('FAIL adapter: launching activities must come from ForegroundProbe')
    m = re.search(r'public Object lockStore\(\) \{', src)
    if not m or not re.search(r'final Object\[\] token = ShortcutLogic\.tryLockStoreFile\(new File\(dir, LOCK_FILE\),\s*'
                              r'ShortcutLogic\.STORE_LOCK_WAIT_MS\);', body_of(src, m.end())) \
            or re.search(r'\.lock\(\)', body_of(src, m.end())):
        out.append('FAIL adapter: the store lock must be ShortcutLogic.tryLockStoreFile with the bounded wait (no blocking lock())')
    m = re.search(r'public void unlockStore\(Object token\) \{', src)
    if not m or 'ShortcutLogic.releaseStoreFile((Object[]) token);' not in body_of(src, m.end()):
        out.append('FAIL adapter: unlockStore must release through ShortcutLogic.releaseStoreFile')
    m = re.search(r'public int myPid\(\) \{', src)
    if not m or 'return android.os.Process.myPid();' not in body_of(src, m.end()):
        out.append('FAIL adapter: the temporary store must be named for this process')
    m = re.search(r'public long uidLastForegroundElapsedTime\(\) \{', src)
    if not m or 'return ActivityClientControllerAdapter.lastForegroundElapsedRealtime();' not in body_of(src, m.end()):
        out.append('FAIL adapter: last foreground time must come from ActivityClientControllerAdapter')
    m = re.search(r'public File storeFile\(\) \{', src)
    if not m or 'new File(new File(dataDir, STORE_DIR), STORE_FILE)' not in body_of(src, m.end()):
        out.append('FAIL adapter: store must be in the app data dir')
    sm = (root / SM).read_text()
    if not re.search(r'case "shortcut":\s*return getAdapterBinder\("adapter\.shortcut\.ShortcutServiceAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "shortcut" not routed to ShortcutServiceAdapter')
    acc = (root / ACC).read_text()
    if not re.search(r'if \(sResumedTokens\.isEmpty\(\)\) \{\s*sLastForegroundElapsed = android\.os\.SystemClock\.elapsedRealtime\(\);', acc):
        out.append('FAIL ActivityClientControllerAdapter: foreground switch time not recorded')
    i = acc.find('public void activityPaused(IBinder token)')
    if i < 0 or 'noteNotResumed(token);' in body_of(acc, i + len('public void activityPaused(IBinder token)'))[:400]:
        out.append('FAIL ActivityClientControllerAdapter: a pause must not end the foreground (AMS keeps a paused, visible process TOP)')
    for meth in ('public void activityResumed(IBinder token, boolean handleSplashScreenExit)',
                 'public void activityStopped(IBinder token, Bundle state', 'public void activityDestroyed(IBinder token)'):
        i = acc.find(meth)
        hook = 'noteResumed(token);' if 'Resumed' in meth else 'noteNotResumed(token);'
        if i < 0 or hook not in body_of(acc, i + len(meth))[:400]:
            out.append('FAIL ActivityClientControllerAdapter: %s does not note the resume state' % meth.split('(')[0])
    m = re.search(r'public void enforceCallingPermission\(String permission, String message\) \{', src)
    if not m or '+ "uid " + Binder.getCallingUid() + " does not have " + permission + ".");' not in body_of(src, m.end()):
        out.append('FAIL adapter: enforceCallingPermission must throw ContextImpl.enforce\'s selfToo=false text')
    pr = (root / PROBE).read_text()
    if 'public final class ForegroundProbe' not in pr or 'public static int[] lifecycleStates()' not in pr \
            or 'public static int launchingActivities()' not in pr:
        out.append('FAIL ForegroundProbe: must be public for the shortcut adapter')
    for meth in ('public static int[] lifecycleStates()', 'public static int launchingActivities()'):
        i = pr.find(meth)
        if i < 0 or 'catch (Throwable t)' not in body_of(pr, i + len(meth)):
            out.append('FAIL ForegroundProbe: %s must not throw' % meth)
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/shortcut').mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/shortcut/ShortcutLogic.java')
        (td / 'adapter/shortcut/ShortcutHostTest.java').write_text(TEST)
        srcs = [str(td / 'adapter/shortcut/ShortcutLogic.java'), str(td / 'adapter/shortcut/ShortcutHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-3000:]], 0
        try:
            r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.shortcut.ShortcutHostTest'],
                               capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            # e.g. a store lock that is never released: every later call waits out its bounded lock wait
            return fails + ['FAIL java did not finish within 120 s'], 0
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-1500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    # the calls the apps make
    ('getShortcuts: null for an empty result', LOGIC, '                return ret;\n            } finally {',
     '                return ret.isEmpty() ? null : ret;\n            } finally {'),
    ('isRequestPinItemSupported: true without a launcher', LOGIC,
     '                        && getRequestPinConfirmationActivity(callingUserId, requestType) != null;',
     '                        && (getRequestPinConfirmationActivity(callingUserId, requestType) != null || true);'),
    ('pin: launcher answer ignores the confirmation activity', LOGIC,
     '        return host.pinConfirmationActivity(defaultLauncher, requestType);', '        return defaultLauncher;'),
    ('getShortcuts: no CLONE_REMOVE_FOR_CREATOR', LOGIC, 'final Item clone = si.clone(CLONE_REMOVE_FOR_CREATOR);', 'final Item clone = si.clone(0);'),
    ('getShortcuts: no setReturnedByServer', LOGIC, '                    addFlags(ret.get(i), FLAG_RETURNED_BY_SERVICE);   // setReturnedByServer\n', ''),
    ('getShortcuts: CACHED matches notifications only', LOGIC, '| (matchCached ? FLAG_CACHED_ALL : 0);', '| (matchCached ? FLAG_CACHED_NOTIFICATIONS : 0);'),
    ('getShortcuts: invisible shortcuts returned', LOGIC, 'if (isVisibleToPublisher(clone) && (clone.getFlags() & shortcutFlags) != 0) {',
     'if ((clone.getFlags() & shortcutFlags) != 0) {'),
    # caller checks
    ('verifyCaller: package mismatch accepted', LOGIC, '        if (!isSameApp(packageName, userId, callingUid)) {', '        if (false) {'),
    ('verifyCaller: other user accepted', LOGIC, '        if (userIdOf(callingUid) != userId) {\n            throw new SecurityException("Invalid userId");\n        }\n        if (!isSameApp',
     '        if (false) {\n            throw new SecurityException("Invalid userId");\n        }\n        if (!isSameApp'),
    ('shortcut of another package accepted', LOGIC, '        if (!Objects.equals(callerPackage, si.getPackage())) {', '        if (false) {'),
    ('user locked ignored', LOGIC, '        if (!host.isUserUnlocked(userId)) {\n            throw new IllegalStateException', '        if (false) {\n            throw new IllegalStateException'),
    ('not-main activity accepted', LOGIC, '            checkState(isMainActivity(activity),', '            checkState(true || isMainActivity(activity),'),
    ('mandatory fields not enforced', LOGIC, '            shortcut.enforceMandatoryFields(forPinRequest);\n', ''),
    ('incoming flags kept', LOGIC, '        shortcut.replaceFlags(shortcut.getFlags() & FLAG_LONG_LIVED);', '        shortcut.replaceFlags(shortcut.getFlags());'),
    # limits
    ('per-activity default 16', LOGIC, 'DEFAULT_MAX_SHORTCUTS_PER_ACTIVITY = 15;', 'DEFAULT_MAX_SHORTCUTS_PER_ACTIVITY = 16;'),
    ('set counts the replaced dynamic shortcuts', LOGIC, '} else if (isDynamic(shortcut) && (operation != OPERATION_SET)) {', '} else if (isDynamic(shortcut)) {'),
    ('manifest shortcuts not counted', LOGIC, '            if (isManifestShortcut(shortcut)) {\n                increment(counts, shortcut.getActivity(), 1);',
     '            if (false) {\n                increment(counts, shortcut.getActivity(), 1);'),
    ('per-app limit off by one', LOGIC, '            while (appShortcuts.size() >= maxShortcutsPerApp) {', '            while (appShortcuts.size() > maxShortcutsPerApp) {'),
    ('push evicts the top-ranked shortcut', LOGIC, 'final Item shortcut = activityShortcuts.get(maxShortcuts - 1);', 'final Item shortcut = activityShortcuts.get(0);'),
    # throttling
    ('throttle one call late', LOGIC, '        if (getApiCallCount(unlimited) >= maxUpdatesPerInterval) {', '        if (getApiCallCount(unlimited) > maxUpdatesPerInterval) {'),
    ('foreground does not reset', LOGIC, '        if (isUidForeground()\n                || (lastKnown', '        if (false\n                || (lastKnown'),
    ('foreground-since rule dropped', LOGIC, '                || (lastKnownForegroundElapsedTime < host.uidLastForegroundElapsedTime())', '                || false'),
    ('interval roll-over drops the offset', LOGIC, '            newLastResetTime = ((now / resetInterval) * resetInterval) + offset;',
     '            newLastResetTime = ((now / resetInterval) * resetInterval);'),
    ('unlimited permission ignored', LOGIC, '                || unlimited) {', '                ) {'),
    ('locale change does not reset', LOGIC, '        knownLocales = currentLocales;\n        resetRateLimiting();', '        knownLocales = currentLocales;'),
    # mutations of the store
    ('immutable manifest shortcuts manipulable', LOGIC, '        if (shortcut != null && isImmutable(shortcut) && (!ignoreInvisible || isVisibleToPublisher(shortcut))) {',
     '        if (false) {'),
    ('disable deletes pinned shortcuts', LOGIC, '        if (isPinned(oldShortcut) || isCached(oldShortcut)) {', '        if (isCached(oldShortcut)) {'),
    ('re-published shortcut loses PINNED', LOGIC, '            addFlags(newShortcut, oldShortcut.getFlags() & (FLAG_PINNED | FLAG_CACHED_ALL));\n        }\n        if ((newShortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) == 0) {\n            forceReplaceShortcutInner(newShortcut);\n        }\n        return oldShortcut != null;',
     '        }\n        if ((newShortcut.getExcludedFromSurfaces() & SURFACE_LAUNCHER) == 0) {\n            forceReplaceShortcutInner(newShortcut);\n        }\n        return oldShortcut != null;'),
    ('ranks not adjusted', LOGIC, '                if (si.getRank() != thisRank) {\n                    si.setTimestamp(now);\n                    si.setRank(thisRank);',
     '                if (false) {\n                    si.setTimestamp(now);\n                    si.setRank(thisRank);'),
    ('adaptive bitmap not enlarged', LOGIC, '                    maxIconDimension *= (1 + 2 * host.adaptiveIconExtraInsetFraction());\n', ''),
    ('icon resource of another package accepted', LOGIC, '                    if (!shortcut.getPackage().equals(shortcut.getIconResPackage())) {', '                    if (false) {'),
    ('low-RAM icon size ignored', LOGIC, '        final int iconDimensionDp = Math.max(1, host.isLowRamDevice()', '        final int iconDimensionDp = Math.max(1, false'),
    ('manifest rescan every call', LOGIC, '            if (versionCode == pi[0] && lastUpdateTime == pi[1] && areAllActivitiesStillEnabled()) {', '            if (false) {'),
    ('stale manifest shortcuts kept', LOGIC, '                disableWithId(toDisableList.get(i), null, 0, true, false, DISABLED_REASON_APP_CHANGED);\n', ''),
    # pin / system
    ('pin request: foreground not required', LOGIC, '                if (!isUidForeground()) {\n                    // AOSP: checkState',
     '                if (false) {\n                    // AOSP: checkState'),
    ('pin request: background process throws (pre N-b)', LOGIC,
     '                    return false;\n                }\n                if (shortcut != null) {\n                    publisher(',
     '                    throw new IllegalStateException("Calling application must have a foreground activity or a foreground service");\n                }\n                if (shortcut != null) {\n                    publisher('),
    ('pin request: per-process [PARTIAL] not said', LOGIC, '                    partialOnce("pin-foreground",', '                    if (false) partialOnce("pin-foreground",'),
    # F1: foreground = an Activity launching or not stopped
    ('foreground: resumed only (pre-F1)', LOGIC, '                if (st != ON_STOP && st != ON_DESTROY && st >= PRE_ON_CREATE && st <= ON_RESTART) {',
     '                if (st == ON_RESUME) {'),
    ('foreground: onCreate (PRE_ON_CREATE) not counted', LOGIC, 'st >= PRE_ON_CREATE && st <= ON_RESTART', 'st > PRE_ON_CREATE && st <= ON_RESTART'),
    ('foreground: stopped counted', LOGIC, 'if (st != ON_STOP && st != ON_DESTROY && st >=', 'if (st != ON_DESTROY && st >='),
    ('foreground: launch in flight ignored', LOGIC, '        if (host.launchingActivities() > 0) {', '        if (false) {'),
    ('foreground-service partial not said', LOGIC, '        partialOnce("foreground",', '        if (false) partialOnce("foreground",'),
    # F2: one store for the app's processes
    ('store not re-read when another process saved', LOGIC,
     '            if (loaded && onDisk == generation && Objects.equals(onDiskId, storeId) && f.equals(storeFile)) return;',
     '            if (loaded) return;'),
    # N-c: a re-created store (app data cleared) is told apart by its id
    ('store id not compared (ABA)', LOGIC, ' && Objects.equals(onDiskId, storeId) && f.equals(storeFile)) return;', ' && f.equals(storeFile)) return;'),
    ('store id not written', LOGIC, '                w.write("store-id " + id + "\\n");\n', ''),
    ('store id renewed on every save', LOGIC, 'final String id = storeId != null ? storeId : UUID.randomUUID().toString();',
     'final String id = UUID.randomUUID().toString();'),
    # (Not a mutant: the reviewer's N14, "reload keeps the old call count", is equivalent.  A reload either reads the
    # count from the store, or finds no store and also zeroes lastResetTime, so getApiCallCount resets the count;
    # dataCleared checks that outcome.)
    # N-a: bounded wait for the store lock
    ('store lock: blocking lock() (unbounded wait)', LOGIC, '                    fl = raf.getChannel().tryLock();', '                    fl = raf.getChannel().lock();'),
    ('store lock: no retry', LOGIC, '                if (leftNs <= 0) return null;', '                if (true) return null;'),
    ('store lock: budget x4', LOGIC, 'TimeUnit.MILLISECONDS.toNanos(Math.max(0, budgetMs));', 'TimeUnit.MILLISECONDS.toNanos(Math.max(0, budgetMs) * 4);'),
    ('store lock: no in-process mutex (#94 lock drop)', LOGIC, '            if (!HELD_LOCK_FILES.add(key)) {', '            if (!HELD_LOCK_FILES.add(key) && false) {'),
    ('store lock: mutex keyed by the path as spelled', LOGIC, 'final String key = lockFile.getCanonicalPath();', 'final String key = lockFile.getPath();'),
    ('store lock: mutex kept after a failed attempt', LOGIC, '            if (!taken) {\n                synchronized (HELD_LOCK_FILES) {', '            if (false) {\n                synchronized (HELD_LOCK_FILES) {'),
    ('store lock: release keeps the mutex', LOGIC, '                    HELD_LOCK_FILES.remove((String) token[2]);', '                    token.hashCode();'),
    ('store lock: overlap escapes', LOGIC, '                } catch (OverlappingFileLockException e) {', '                } catch (IllegalArgumentException e) {'),
    ('store lock: overlapped channel closed', LOGIC, '                if (overlapped) {\n', '                if (false) {\n'),
    ('store lock: interrupt flag lost', LOGIC, '                    Thread.currentThread().interrupt();\n                    return null;', '                    return null;'),
    ('store lock: interrupt ignored', LOGIC, '                } catch (InterruptedException e) {\n                    Thread.currentThread().interrupt();\n                    return null;\n                }',
     '                } catch (InterruptedException e) {\n                    Thread.currentThread().interrupt();\n                    Thread.interrupted();\n                }'),
    ('store lock: release leaves the channel open', LOGIC, '            try {\n                ((RandomAccessFile) token[0]).close();\n            } finally {',
     '            try {\n            } finally {'),
    ('generation not advanced on save', LOGIC, '            generation = next;\n', ''),
    ('call without the store lock', LOGIC, '        final Object token = host.lockStore();\n        holdsStoreLock = token != null;',
     '        final Object token = null;\n        holdsStoreLock = true;'),
    ('save without the lock', LOGIC, '        if (!holdsStoreLock) {\n            // Without', '        if (false) {\n            // Without'),
    ('lock not released', LOGIC, '            if (token != null) host.unlockStore(token);', '            if (token == null) host.unlockStore(token);'),
    ('one temporary name for all processes', LOGIC, 'final File tmp = new File(dir, tmpPrefix + host.myPid());', 'final File tmp = new File(dir, tmpPrefix + "0");'),
    ('stale temporary stores kept', LOGIC, "if (st.getName().startsWith(tmpPrefix) && !st.equals(tmp) && st.isFile() && !st.delete()) {",
     "if (false && !st.delete()) {"),
    ('directory not synced', LOGIC, '            host.syncDirectory(dir);\n', ''),
    ('resetThrottling open to apps', LOGIC, '    public void resetThrottling() {\n        enforceSystemOrShell();', '    public void resetThrottling() {'),
    ('backup open to apps', LOGIC, '    public byte[] getBackupPayload(int userId) {\n        enforceSystem();', '    public byte[] getBackupPayload(int userId) {'),
    ('share targets without MANAGE_APP_PREDICTIONS', LOGIC, '        enforceCallingOrSelfPermission(MANAGE_APP_PREDICTIONS, "getShareTargets");\n', ''),
    # persistence
    ('nothing saved', LOGIC, '        if (!dirty || storeFile == null) return;', '        if (true) return;'),
    ('call count not persisted', LOGIC, '            apiCallCount = (int) parseLong(fields.get("call-count"));\n', ''),
    ('malformed entry drops the store', LOGIC, '                    host.logError("Failed parsing shortcut.", e);', '                    throw e;'),
    ('save does not restore the I/O policy', LOGIC, '            save();\n        } finally {\n            host.restoreDiskIo(io);',
     '            save();\n        } finally {\n            io.hashCode();'),
    ('load outside the I/O policy', LOGIC, '        final Object io = host.allowDiskIo();\n        try {\n            final Object[] stamp = readStamp(f);',
     '        final Object io = null;\n        try {\n            final Object[] stamp = readStamp(f);'),
    ('launcher partial not said', LOGIC, '        partialOnce("launcher",', '        if (false) partialOnce("launcher",'),
    ('partial said every time', LOGIC, '            if (!said.add(key)) return;', '            said.add(key);'),
    # adapter / wiring (source audit)
    ('route dropped', SM, '            case "shortcut":\n', ''),
    ('adapter: incoming shortcut not copied', ADAPTER, 'return si == null ? null : new InfoItem(parcelCopy(si));', 'return si == null ? null : new InfoItem(si);'),
    ('adapter: returned shortcut not copied', ADAPTER, 'for (ShortcutLogic.Item it : items) out.add(parcelCopy(((InfoItem) it).si));',
     'for (ShortcutLogic.Item it : items) out.add(((InfoItem) it).si);'),
    ('adapter: a HOME role holder invented', ADAPTER, '            // No HOME role holder: see the class comment (OH launcher, no role service).\n            return null;',
     '            // No HOME role holder: see the class comment (OH launcher, no role service).\n            return "com.ohos.launcher";'),
    ('adapter: enforceCallingOrSelf text', ADAPTER, '+ "uid " + Binder.getCallingUid() + " does not have " + permission + ".");',
     '+ "Neither user " + Binder.getCallingUid() + " nor current process has " + permission + ".");'),
    ('adapter: oneway exception reaches the caller', ADAPTER,
     '        try {\n            logic().onApplicationActive(packageName, userId);\n        } catch (RuntimeException e) {',
     '        logic().onApplicationActive(packageName, userId);\n        if (false) try { } catch (RuntimeException e) {'),
    ('foreground switch not recorded', ACC, '            if (sResumedTokens.isEmpty()) {\n                sLastForegroundElapsed = android.os.SystemClock.elapsedRealtime();',
     '            if (false) {\n                sLastForegroundElapsed = android.os.SystemClock.elapsedRealtime();'),
    ('stop does not end the foreground', ACC, '            HandoffActivityData handoffActivityData, CharSequence description) {\n        noteNotResumed(token);\n',
     '            HandoffActivityData handoffActivityData, CharSequence description) {\n'),
    ('pause ends the foreground', ACC, '    public void activityPaused(IBinder token) {\n', '    public void activityPaused(IBinder token) {\n        noteNotResumed(token);\n'),
    ('adapter: lifecycle states not from the probe', ADAPTER, '            return ForegroundProbe.lifecycleStates();', '            return new int[] {3};'),
    ('adapter: unbounded store lock wait', ADAPTER, '                        ShortcutLogic.STORE_LOCK_WAIT_MS);', '                        Long.MAX_VALUE);'),
    ('adapter: unlock does not release', ADAPTER, '                ShortcutLogic.releaseStoreFile((Object[]) token);', '                token.hashCode();'),
    ('probe: lifecycleStates may throw', PROBE, '            return java.util.Arrays.copyOf(out, n);\n        } catch (Throwable t) {\n            return new int[0];\n        }',
     '            return java.util.Arrays.copyOf(out, n);\n        } finally {\n        }'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_shortcut_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + AUDIT_EXTRA
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager', 'FAIL ActivityClient', 'FAIL ForegroundProbe')))
    print('passed=%d failed=%d (logic %d, source audit %d/%d)' % (passed + audit_checks - audit_fails, len(fails), passed,
                                                                  audit_checks - audit_fails, audit_checks))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in FILES:
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:110]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_shortcut_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
