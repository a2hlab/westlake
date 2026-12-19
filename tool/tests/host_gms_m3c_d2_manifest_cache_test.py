#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_gms_m3c_d2_manifest_cache_test.py
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
"""PR-M3-c: the verified D2 manifest cache, compiled from the production resolver members over real files.

The production d2ReadManifest, D2ManifestCache, d2ManifestStamp, ApkMemberStamp, readCtime and
apkClusterStamp are cut from AndroidPackageResolver.java by signature; only readManifest (the parser)
is a counting fixture.  Each case uses real APK files in a temporary directory.
"""

import argparse
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

TESTS = Path(__file__).resolve().parent
RESOLVER = TESTS.parents[1] / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
MEMBERS = (
    "    private record ApkMemberStamp(",
    "    private static FileTime readCtime(",
    "    private static List<ApkMemberStamp> apkClusterStamp(",
    "    private static PackageParser.Package d2ReadManifest(",
    "    private static final class D2ManifestCache {",
    "    private static List<ApkMemberStamp> d2ManifestStamp(",
)
MUTANTS = (
    ("M3C-dir-stamp", "stamp.add(new ApkMemberStamp(\".\", attrs.fileKey(), attrs.size(), tick.apply(attrs.lastModifiedTime()),\n"
     "                    tick.apply(attrs.creationTime()), tick.apply(readCtime(dirPath))));", "", "transient-split"),
    ("M3C-racy", "                && !D2ManifestCache.racy(before, stampedAt) && !D2ManifestCache.racy(before, D2ManifestCache.clock.get())) {",
     "                ) {",
     "racy-uncached"),
    ("M3C-racy-window", "time.toInstant().plusNanos(RACY_WINDOW_NANOS).isAfter(now)",
     "time.toInstant().isAfter(now)", "racy-uncached"),
    ("M3C-racy-at-write", " && !D2ManifestCache.racy(before, D2ManifestCache.clock.get())) {", ") {",
     "racy-at-write-uncached"),
    # (M3C-racy-on-hit is equivalent once the racy key is evicted first: M3C-racy-evict covers that path.)
    ("M3C-racy-evict", "        if (racyNow) D2ManifestCache.remove(key);", "", "rewound-entry-evicted"),
    ("M3C-racy-floor", "                        if (time == null || time.toInstant().isBefore(RACY_FLOOR)\n",
     "                        if (time == null\n", "absurd-past-uncached"),
    ("M3C-racy-overflow", "                    } catch (java.time.DateTimeException | ArithmeticException absurd) {\n                        return true;",
     "                    } catch (java.time.DateTimeException | ArithmeticException absurd) {\n                        throw absurd;",
     "absurd-time-still-returned"),
    ("M3C-racy-at-stamp", "                && !D2ManifestCache.racy(before, stampedAt) && !D2ManifestCache.racy",
     "                && !D2ManifestCache.racy", "racy-at-stamp-uncached"),
    ("M3C-racy-ctime", "new FileTime[] {member.modified(), member.ctime()}", "new FileTime[] {member.modified()}",
     "racy-ctime-uncached"),
    ("M3C-empty-stamp", "if (members.isEmpty()) return null;", "", "nested-uncached"),
    ("M3C-feature-recheck", "source.test(asked.getKey()) != asked.getValue()", "false", "feature-changed"),
    ("M3C-feature-record", "Boolean previous = recording.answers.putIfAbsent(feature, answer);",
     "Boolean previous = null;", "feature-changed"),
    ("M3C-feature-conflict", "if (previous != null && previous != answer) recording.conflicted = true;", "",
     "feature-conflict-uncached"),
    ("M3C-overlay", "&& parsed.mOverlayTarget == null", "", "overlay-uncached"),
    ("M3C-no-fingerprint", "if (bmsFingerprint == null || bmsFingerprint.replace(\":\", \"\").isEmpty()) {",
     "if (bmsFingerprint == null) {", "no-fingerprint-uncached:"),
    ("M3C-restamp", "                && before.equals(d2ManifestStamp(code))\n                && !D2ManifestCache.racy",
     "                && !D2ManifestCache.racy",
     "concurrent-change-not-cached-under-old-stamp"),
    ("M3C-signing-key", "new D2ManifestCache.Key(bundle, path, version, verifySigning, before)",
     "new D2ManifestCache.Key(bundle, path, version, true, before)", "signing-separate"),
    ("M3C-stamp-key", "new D2ManifestCache.Key(bundle, path, version, verifySigning, before)",
     "new D2ManifestCache.Key(bundle, path, version, verifySigning, List.of())", "split-added"),
    ("M3C-bound", "return size() > MAX;", "return false;", "bounded"),
    ("M3C-stamp-before-parse", "List<ApkMemberStamp> before = d2ManifestStamp(code);",
     "List<ApkMemberStamp> before = List.of();", "reused-unchanged"),
    ("M3C-file-member", "if (dir != code && members.stream().noneMatch(member -> member.name().equals(code.getName()))) {",
     "if (false) {", "unreadable-uncached"),
)

FIXTURE_HEAD = """package adapter.packagemanager;
import android.content.pm.PackageParser;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
public final class AndroidPackageResolver {
    static int parses;
    static Runnable duringParse;
    static boolean failParse;
    static final java.util.Map<String, Boolean> FEATURES = new java.util.HashMap<>();
    static String askFeature;
    static String fingerprint = "ab:cd";
    static boolean flipFeature;
    static List<String> seenDuringParse;
    static String overlayTarget;
    private static PackageParser.Package readManifest(String bundle, String path, long version,
            boolean verifySigning, boolean fullVersion) {
        parses++;
        Runnable hook = duringParse;
        duringParse = null;
        if (hook != null) hook.run();
        if (askFeature != null) D2ManifestCache.recordFeature(askFeature, FEATURES.getOrDefault(askFeature, false));
        if (askFeature != null && flipFeature) {
            D2ManifestCache.recordFeature(askFeature, !FEATURES.getOrDefault(askFeature, false));
        }
        if (failParse) return null;
        PackageParser.Package parsed = new PackageParser.Package();
        parsed.packageName = bundle;
        parsed.seen = seenDuringParse;   // the APK names the parse saw (set by a during-parse hook), or null
        seenDuringParse = null;
        parsed.mOverlayTarget = overlayTarget;
        return parsed;
    }
    static void featureSource(java.util.function.Predicate<String> source) {
        D2ManifestCache.featureSource = source;
    }
    static void clock(java.util.function.Supplier<java.time.Instant> clock) {
        D2ManifestCache.clock = clock;
    }
    static void stampTime(java.util.function.UnaryOperator<FileTime> tick) {
        D2ManifestCache.stampTime = tick;
    }
    /** What a concurrent reader that stamped before a change would find under its key. */
    static PackageParser.Package cachedUnder(String path, long version, List<ApkMemberStamp> stamp) {
        return D2ManifestCache.get(new D2ManifestCache.Key("org.fixture.app", path, version, true, stamp));
    }
    static Object stampOf(String path) {
        return d2ManifestStamp(new File(path));
    }
    @SuppressWarnings("unchecked")
    static PackageParser.Package cachedUnderStamp(String path, long version, Object stamp) {
        return cachedUnder(path, version, (List<ApkMemberStamp>) stamp);
    }
    static PackageParser.Package read(String path, long version, boolean verifySigning) {
        return d2ReadManifest("org.fixture.app", path, version, verifySigning, fingerprint);
    }
"""

PARSER = """package android.content.pm;
public final class PackageParser {
    public static final class Package { public String packageName; public String mOverlayTarget; public java.util.List<String> seen; }
}
"""

CASES = r"""package adapter.packagemanager;
import android.content.pm.PackageParser;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;
public final class CacheTest {
    private static void check(boolean ok, String marker) { if (!ok) throw new AssertionError(marker); }
    private static void write(Path file, String body) throws Exception { Files.writeString(file, body); }
    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toAbsolutePath().normalize();
        AndroidPackageResolver.featureSource(f -> AndroidPackageResolver.FEATURES.getOrDefault(f, false));
        // Every file below is written well inside this run; with the clock a minute ahead no stamp is racy, so the
        // general cases see exactly the stamp rules. The racy cases set their own simulated clock and tick.
        java.time.Instant later = java.time.Instant.now().plusSeconds(60);
        AndroidPackageResolver.clock(() -> later);
        Path dir = Files.createDirectory(root.resolve("app-dir"));
        write(dir.resolve("base.apk"), "base-1");
        String code = dir.toString();
        var first = AndroidPackageResolver.read(code, 7, true);
        var again = AndroidPackageResolver.read(code, 7, true);
        check(first != null && again == first && AndroidPackageResolver.parses == 1, "reused-unchanged");
        check(AndroidPackageResolver.read(code, 8, true) != first && AndroidPackageResolver.parses == 2,
                "version-separate");
        check(AndroidPackageResolver.read(code, 7, false) != first && AndroidPackageResolver.parses == 3,
                "signing-separate");

        write(dir.resolve("split_a.apk"), "split");
        check(AndroidPackageResolver.read(code, 7, true) != first && AndroidPackageResolver.parses == 4,
                "split-added");

        // A replaced APK with the same size and mtime (a new inode and ctime) is parsed again.
        Path base = dir.resolve("base.apk");
        FileTime mtime = Files.getLastModifiedTime(base);
        var before = AndroidPackageResolver.read(code, 7, true);
        int parsed = AndroidPackageResolver.parses;
        Path staged = root.resolve("staged.apk");
        write(staged, "base-2");
        Files.setLastModifiedTime(staged, mtime);
        Files.move(staged, base, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        check(Files.size(base) == 6 && Files.getLastModifiedTime(base).equals(mtime), "fixture-same-size-mtime");
        check(AndroidPackageResolver.read(code, 7, true) != before
                && AndroidPackageResolver.parses == parsed + 1, "replaced-same-size-mtime");

        // An APK change during a parse leaves that parse under a stamp no later read matches.
        Path file = Files.createDirectory(root.resolve("app-file")).resolve("base.apk");
        write(file, "one");
        // Same-size rewrite of the same inode: set the first version 10 s back so the rewrite moves mtime on any
        // kernel (a pre-multigrain kernel would otherwise keep it within one tick; that case is racy-* below).
        Files.setLastModifiedTime(file, FileTime.from(java.time.Instant.now().minusSeconds(10)));
        AndroidPackageResolver.duringParse = () -> {
            try { write(file, "two"); } catch (Exception e) { throw new RuntimeException(e); }
        };
        var raced = AndroidPackageResolver.read(file.toString(), 1, true);
        parsed = AndroidPackageResolver.parses;
        check(AndroidPackageResolver.read(file.toString(), 1, true) != raced
                && AndroidPackageResolver.parses == parsed + 1, "changed-during-parse");
        check(AndroidPackageResolver.read(file.toString(), 1, true) != null
                && AndroidPackageResolver.parses == parsed + 1, "single-file-reused");

        // A parse that saw a change is not stored under the stamp taken before the change, where a
        // concurrent reader holding that stamp would find it.
        Path concurrent = Files.createDirectory(root.resolve("app-concurrent"));
        write(concurrent.resolve("base.apk"), "gen-A");
        Files.setLastModifiedTime(concurrent.resolve("base.apk"), FileTime.from(java.time.Instant.now().minusSeconds(10)));
        Object[] stampA = new Object[1];
        AndroidPackageResolver.duringParse = () -> {
            try {
                stampA[0] = AndroidPackageResolver.stampOf(concurrent.toString());
                write(concurrent.resolve("base.apk"), "gen-B");
            } catch (Exception e) { throw new RuntimeException(e); }
        };
        AndroidPackageResolver.read(concurrent.toString(), 1, true);
        check(stampA[0] != null, "fixture-stamp-a");
        check(AndroidPackageResolver.cachedUnderStamp(concurrent.toString(), 1, stampA[0]) == null,
                "concurrent-change-not-cached-under-old-stamp");

        // A split that appears and is gone again during a parse (its base.apk untouched) is not reused.
        // Fine-grained case: the directory last changed well before the parse (mtime set 10 s back), so on any
        // kernel the transient add/remove moves the directory stamp and the entry is not kept.
        Path cluster = Files.createDirectory(root.resolve("app-transient"));
        write(cluster.resolve("base.apk"), "base");
        Files.setLastModifiedTime(cluster, FileTime.from(java.time.Instant.now().minusSeconds(10)));
        AndroidPackageResolver.duringParse = () -> {
            try {
                Path split = cluster.resolve("split_tmp.apk");
                write(split, "split");
                Files.delete(split);
            } catch (Exception e) { throw new RuntimeException(e); }
        };
        AndroidPackageResolver.read(cluster.toString(), 1, true);
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(cluster.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 1, "transient-split");

        // Racy-timestamp rule (UR1-M3C-RACY), on a simulated coarse tick: every timestamp the stamp reads is the
        // tick start T0, as on a pre-multigrain kernel within one tick. No sleeping: the clock is injected.
        java.time.Instant t0 = java.time.Instant.parse("2026-12-09T00:00:00Z");
        AndroidPackageResolver.stampTime(time -> FileTime.from(t0));
        Path racy = Files.createDirectory(root.resolve("app-racy"));
        write(racy.resolve("base.apk"), "racy");
        AndroidPackageResolver.clock(() -> t0.plusMillis(10));
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(racy.toString(), 1, true);
        // read again once the window has passed: an entry kept under the racy stamp would be served now
        AndroidPackageResolver.clock(() -> t0.plusMillis(500));
        AndroidPackageResolver.read(racy.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "racy-uncached");
        AndroidPackageResolver.clock(() -> t0.plusMillis(10));
        // ... and the same split appearing and vanishing inside that tick is never kept (the stamps cannot see it).
        Path coarse = Files.createDirectory(root.resolve("app-transient-coarse"));
        write(coarse.resolve("base.apk"), "base");
        AndroidPackageResolver.duringParse = () -> {
            try {
                Path split = coarse.resolve("split_tmp.apk");
                write(split, "split");
                try (var names = Files.list(coarse)) {
                    AndroidPackageResolver.seenDuringParse = names.map(n -> n.getFileName().toString()).sorted().toList();
                }
                Files.delete(split);
            } catch (Exception e) { throw new RuntimeException(e); }
        };
        Object coarseBefore = AndroidPackageResolver.stampOf(coarse.toString());
        var phantom = AndroidPackageResolver.read(coarse.toString(), 1, true);
        Object coarseAfter = AndroidPackageResolver.stampOf(coarse.toString());
        check(coarseBefore != null && coarseBefore.equals(coarseAfter), "fixture-coarse-stamps-blind");
        check(phantom != null && phantom.seen != null && phantom.seen.contains("split_tmp.apk"), "fixture-split-seen");
        parsed = AndroidPackageResolver.parses;
        var reparsed = AndroidPackageResolver.read(coarse.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 1 && reparsed != phantom
                && (reparsed.seen == null || !reparsed.seen.contains("split_tmp.apk")), "transient-split-coarse");
        // Once the window has passed (>= 100 ms after the tick) the stamp is trusted and the entry kept.
        AndroidPackageResolver.clock(() -> t0.plusMillis(100));
        Path elapsed = Files.createDirectory(root.resolve("app-racy-elapsed"));
        write(elapsed.resolve("base.apk"), "elapsed");
        parsed = AndroidPackageResolver.parses;
        var kept = AndroidPackageResolver.read(elapsed.toString(), 1, true);
        var reused = AndroidPackageResolver.read(elapsed.toString(), 1, true);
        check(kept != null && reused == kept && AndroidPackageResolver.parses == parsed + 1, "racy-window-elapsed-cached");
        // A stamp that was racy when it was taken stays racy even if the parse outlasts the window (GLM B1):
        // the clock reads t0+10 ms at the stamp and t0+500 ms at the write.
        AndroidPackageResolver.stampTime(time -> FileTime.from(t0));
        Path slow = Files.createDirectory(root.resolve("app-racy-slow"));
        write(slow.resolve("base.apk"), "slow");
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.clock(() -> t0.plusMillis(10));                     // when the stamp is taken
        AndroidPackageResolver.duringParse = () -> AndroidPackageResolver.clock(() -> t0.plusMillis(500));
        AndroidPackageResolver.read(slow.toString(), 1, true);                     // ... and after a slow parse
        AndroidPackageResolver.read(slow.toString(), 1, true);                     // later, clock still T0+500 ms
        check(AndroidPackageResolver.parses == parsed + 2, "racy-at-stamp-uncached");
        // ... and the reverse: not racy when stamped (T0+200 ms), racy by the write (clock stepped back to T0+10 ms).
        Path back = Files.createDirectory(root.resolve("app-racy-back"));
        write(back.resolve("base.apk"), "back");
        parsed = AndroidPackageResolver.parses;
        for (int i = 0; i < 2; i++) {
            AndroidPackageResolver.clock(() -> t0.plusMillis(200));
            AndroidPackageResolver.duringParse = () -> AndroidPackageResolver.clock(() -> t0.plusMillis(10));
            AndroidPackageResolver.read(back.toString(), 1, true);
        }
        check(AndroidPackageResolver.parses == parsed + 2, "racy-at-write-uncached");
        // Codex A1: an entry kept at T0+150 ms is not served once the clock steps back before the stamp (T0-1 s).
        Path rewind = Files.createDirectory(root.resolve("app-rewind"));
        write(rewind.resolve("base.apk"), "rewind");
        AndroidPackageResolver.clock(() -> t0.plusMillis(150));
        var kept150 = AndroidPackageResolver.read(rewind.toString(), 1, true);
        check(kept150 != null && AndroidPackageResolver.read(rewind.toString(), 1, true) == kept150, "fixture-rewind-kept");
        AndroidPackageResolver.clock(() -> t0.minusSeconds(1));
        check(AndroidPackageResolver.read(rewind.toString(), 1, true) != kept150, "rewound-clock-not-served");
        // ... and the entry is gone: once the clock is back past the window the old object is not served either
        AndroidPackageResolver.clock(() -> t0.plusMillis(150));
        parsed = AndroidPackageResolver.parses;
        check(AndroidPackageResolver.read(rewind.toString(), 1, true) != kept150 && AndroidPackageResolver.parses == parsed + 1,
                "rewound-entry-evicted");
        // Codex A2: an absurd timestamp (Instant.MAX) is racy: the parse is returned, nothing is kept, nothing throws.
        AndroidPackageResolver.stampTime(time -> FileTime.from(java.time.Instant.MAX));
        AndroidPackageResolver.clock(() -> t0.plusMillis(150));
        Path absurd = Files.createDirectory(root.resolve("app-absurd"));
        write(absurd.resolve("base.apk"), "absurd");
        parsed = AndroidPackageResolver.parses;
        PackageParser.Package got = null;
        try { got = AndroidPackageResolver.read(absurd.toString(), 1, true); } catch (RuntimeException e) { got = null; }
        check(got != null && AndroidPackageResolver.parses == parsed + 1, "absurd-time-still-returned");
        // Codex R2 A2: an absurd past (before 1980, e.g. Instant.MIN) is racy too: never kept
        AndroidPackageResolver.stampTime(time -> FileTime.from(java.time.Instant.MIN));
        Path past = Files.createDirectory(root.resolve("app-absurd-past"));
        write(past.resolve("base.apk"), "past");
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(past.toString(), 1, true);
        AndroidPackageResolver.read(past.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "absurd-past-uncached");
        AndroidPackageResolver.stampTime(time -> FileTime.from(t0));
        // ctime counts too: every mtime set 10 s back (outside the window), while the ctimes that this records
        // stay recent; the clock is pinned 50 ms after the newest real ctime, so the result does not depend on timing.
        AndroidPackageResolver.stampTime(time -> time);
        Path ct = Files.createDirectory(root.resolve("app-racy-ctime"));
        write(ct.resolve("base.apk"), "ctime");
        FileTime old = FileTime.from(java.time.Instant.now().minusSeconds(10));
        Files.setLastModifiedTime(ct.resolve("base.apk"), old);
        Files.setLastModifiedTime(ct, old);
        java.time.Instant newestCtime = java.util.stream.Stream.of(ct, ct.resolve("base.apk")).map(path -> {
            try { return ((FileTime) Files.getAttribute(path, "unix:ctime")).toInstant(); }
            catch (Exception e) { throw new RuntimeException(e); }
        }).max(java.time.Instant::compareTo).get();
        AndroidPackageResolver.clock(() -> newestCtime.plusMillis(50));
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(ct.toString(), 1, true);
        AndroidPackageResolver.read(ct.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "racy-ctime-uncached");
        AndroidPackageResolver.stampTime(time -> time);
        AndroidPackageResolver.clock(() -> later);

        // A directory with no APK of its own (the parser may descend into a sole child) is never cached.
        Path nested = Files.createDirectory(root.resolve("app-nested"));
        write(Files.createDirectory(nested.resolve("payload")).resolve("base.apk"), "nested");
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(nested.toString(), 1, true);
        AndroidPackageResolver.read(nested.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "nested-uncached");

        // A parse that asked about a device feature is reused only while the answer is the same.
        Path featured = Files.createDirectory(root.resolve("app-feature"));
        write(featured.resolve("base.apk"), "feature");
        AndroidPackageResolver.askFeature = "android.hardware.bluetooth";
        AndroidPackageResolver.FEATURES.put("android.hardware.bluetooth", true);
        var withFeature = AndroidPackageResolver.read(featured.toString(), 1, true);
        check(AndroidPackageResolver.read(featured.toString(), 1, true) == withFeature, "feature-same-reused");
        AndroidPackageResolver.FEATURES.put("android.hardware.bluetooth", false);
        check(AndroidPackageResolver.read(featured.toString(), 1, true) != withFeature, "feature-changed");
        // A parse that saw one feature answered both ways is not kept.
        Path flipped = Files.createDirectory(root.resolve("app-flip"));
        write(flipped.resolve("base.apk"), "flip");
        AndroidPackageResolver.flipFeature = true;
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(flipped.toString(), 1, true);
        AndroidPackageResolver.flipFeature = false;
        AndroidPackageResolver.read(flipped.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "feature-conflict-uncached");
        AndroidPackageResolver.askFeature = null;

        // An overlay (eligibility read from a system property) is not kept.
        Path overlay = Files.createDirectory(root.resolve("app-overlay"));
        write(overlay.resolve("base.apk"), "overlay");
        AndroidPackageResolver.overlayTarget = "android";
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(overlay.toString(), 1, true);
        AndroidPackageResolver.read(overlay.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "overlay-uncached");
        AndroidPackageResolver.overlayTarget = null;
        check(AndroidPackageResolver.read(null, 1, true) == null, "null-path");

        // An installation without a BMS signer fingerprint is never served from the cache.
        Path legacy = Files.createDirectory(root.resolve("app-legacy"));
        write(legacy.resolve("base.apk"), "legacy");
        for (String none : new String[] {null, "", ":"}) {
            AndroidPackageResolver.fingerprint = none;
            parsed = AndroidPackageResolver.parses;
            AndroidPackageResolver.read(legacy.toString(), 1, true);
            AndroidPackageResolver.read(legacy.toString(), 1, true);
            check(AndroidPackageResolver.parses == parsed + 2, "no-fingerprint-uncached:" + none);
        }
        AndroidPackageResolver.fingerprint = "ab:cd";
        parsed = AndroidPackageResolver.parses;
        AndroidPackageResolver.read(legacy.toString(), 1, true);
        AndroidPackageResolver.read(legacy.toString(), 1, true);
        check(AndroidPackageResolver.parses == parsed + 1, "fingerprint-cached");

        // A malformed path is read uncached and never throws.
        check(AndroidPackageResolver.read(root + "/bad\u0000name.apk", 1, true) != null, "nul-path");

        // A failed parse is not remembered; an unreadable path is read uncached.
        AndroidPackageResolver.failParse = true;
        Path broken = Files.createDirectory(root.resolve("broken"));
        write(broken.resolve("base.apk"), "x");
        check(AndroidPackageResolver.read(broken.toString(), 1, true) == null, "failed-parse-null");
        AndroidPackageResolver.failParse = false;
        check(AndroidPackageResolver.read(broken.toString(), 1, true) != null, "failed-parse-not-cached");
        parsed = AndroidPackageResolver.parses;
        String missing = dir.resolve("missing.apk").toString();   // its siblings are stamped; it is not
        AndroidPackageResolver.read(missing, 1, true);
        AndroidPackageResolver.read(missing, 1, true);
        check(AndroidPackageResolver.parses == parsed + 2, "unreadable-uncached");
        check(AndroidPackageResolver.read("relative/base.apk", 1, true) != null
                && AndroidPackageResolver.read(root + "/../x", 1, true) != null, "non-normal-paths-uncached");

        // The cache is bounded: 64 newer keys evict the oldest.
        var oldest = AndroidPackageResolver.read(code, 100, true);
        for (int v = 101; v <= 164; v++) AndroidPackageResolver.read(code, v, true);
        parsed = AndroidPackageResolver.parses;
        check(AndroidPackageResolver.read(code, 100, true) != oldest
                && AndroidPackageResolver.parses == parsed + 1, "bounded");
        System.out.println("PASS d2-manifest-cache");
    }
}
"""


def member(source, signature):
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for end in range(brace, len(source)):
        depth += {"{": 1, "}": -1}.get(source[end], 0)
        if depth == 0:
            return source[start:end + 1] + "\n"
    raise ValueError("unterminated member " + signature)


def replay(jdk, source, expected=None):
    with tempfile.TemporaryDirectory(prefix="m3c-") as tmp:
        root = Path(tmp)
        pkg = root / "src/adapter/packagemanager"
        pkg.mkdir(parents=True)
        (root / "src/android/content/pm").mkdir(parents=True)
        (root / "src/android/content/pm/PackageParser.java").write_text(PARSER)
        body = "".join(member(source, signature) for signature in MEMBERS)
        (pkg / "AndroidPackageResolver.java").write_text(FIXTURE_HEAD + body + "}\n")
        (pkg / "CacheTest.java").write_text(CASES)
        files = [str(p) for p in sorted((root / "src").rglob("*.java"))]
        built = subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(root / "classes"), *files],
                               capture_output=True, text=True)
        if built.returncode:
            raise RuntimeError(built.stderr)
        work = root / "work"
        work.mkdir()
        run = subprocess.run([str(jdk / "java"), "-cp", str(root / "classes"), "adapter.packagemanager.CacheTest",
                              str(work)], capture_output=True, text=True, timeout=120)
        if expected is None:
            if run.returncode:
                raise AssertionError(run.stdout + run.stderr)
            print(run.stdout, end="", flush=True)
            return True
        seen = [line for line in run.stderr.splitlines() if "java.lang.AssertionError:" in line]
        print(f"  mutant rc={run.returncode} {seen[0].strip() if seen else run.stderr.strip()[-200:]}", flush=True)
        return run.returncode != 0 and f"java.lang.AssertionError: {expected}" in run.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    options = parser.parse_args()
    source = RESOLVER.read_text()
    for signature in MEMBERS:
        if source.count(signature) != 1:
            raise AssertionError("production member missing or duplicated: " + signature.strip())
    if ("\n    public static PackageParser.Package d2ReadInstalledManifest(" not in source
            or ("return d2ReadManifest(installed.bundle(), installed.codePath(), installed.version(), true,\n"
                "                installed.fingerprint());") not in source
            or ("return d2ReadManifest(installed.bundle(), installed.path(), installed.version(), verifySigning,\n"
                "                installed.fingerprint());") not in source):
        raise AssertionError("D2 authentication no longer reads through d2ReadManifest")
    if options.selftest_mutations and mutanchors is not None:
        anchors = [mutanchors.check(label, source, before) for label, before, _after, _marker in MUTANTS]
        mutanchors.done(len(MUTANTS))   # anchors-only mode ends here
        if not all(anchors):
            return 1
    jdk = hostreq.jdk_bin(__file__)
    print(f"HOST {platform.node()} {platform.system()} {platform.machine()} {jdk}", flush=True)
    replay(jdk, source)
    if not options.selftest_mutations:
        return 0
    killed = 0
    for label, before, after, marker in MUTANTS:
        if source.count(before) != 1:
            raise AssertionError(f"{label}: anchor not unique")
        dead = replay(jdk, source.replace(before, after, 1), marker)
        killed += dead
        print(f"{label} {'KILLED' if dead else 'SURVIVED'} {marker}", flush=True)
    print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED", flush=True)
    return int(killed != len(MUTANTS))


if __name__ == "__main__":
    raise SystemExit(main())
