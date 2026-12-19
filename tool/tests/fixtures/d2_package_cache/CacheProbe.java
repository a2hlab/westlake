package adapter.packagemanager;

import adapter.activity.D2BinderSession;
import adapter.core.OHEnvironment;
import android.app.ActivityThread;
import android.app.ApplicationPackageManager;
import android.app.ApplicationPackageManager.ApplicationInfoFlags;
import android.app.ApplicationPackageManager.NameNotFoundException;
import android.app.ApplicationPackageManager.PackageInfoFlags;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Binder;
import android.os.Process;
import android.os.SystemProperties;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;

public final class CacheProbe {
    private static final int USER = 200;
    private static final int UID = 20010123;
    private static final String SELF = "com.example.self";
    private static final String TARGET = "com.example.target";
    private static final String PEER = "com.android.vending";
    private static final ApplicationPackageManager CLIENT = new ApplicationPackageManager();
    private static final AtomicInteger reads = new AtomicInteger();
    private static volatile long version = 11;
    private static volatile Runnable onMetadata;
    static volatile Function<String, String> bmsJsonHook;
    static volatile Function<String, AndroidPackageResolver.DevicePaths> devicePathsHook;
    public static volatile java.util.function.BooleanSupplier d2Hook;
    static int resolverEvictions;

    static PackageInfo metadata(String name) {
        reads.incrementAndGet();
        Runnable hook = onMetadata;
        if (hook != null) hook.run();
        PackageInfo result = new PackageInfo();
        result.packageName = name;
        result.versionCode = version;
        result.signatures = new String[]{"cert-" + version};
        result.signingInfo = result.signatures[0];
        result.applicationInfo = new ApplicationInfo();
        result.applicationInfo.packageName = name;
        result.applicationInfo.uid = UID;
        result.applicationInfo.sourceDir = "/installed/" + name + "-" + version + "/base.apk";
        return result;
    }

    private static PackageInfo pkg(String name) {
        try {
            return CLIENT.getPackageInfoAsUser(name, new PackageInfoFlags(0x08000040), USER);
        } catch (NameNotFoundException missing) {
            check(name.equals(missing.getMessage()), "package miss exposes extra metadata");
            return null;
        }
    }

    private static ApplicationInfo app(String name) {
        try {
            return CLIENT.getApplicationInfoAsUser(name, new ApplicationInfoFlags(0), USER);
        } catch (NameNotFoundException missing) {
            check(name.equals(missing.getMessage()), "application miss exposes extra metadata");
            return null;
        }
    }

    private static void check(boolean condition, String detail) {
        if (!condition) throw new AssertionError("cache contract: " + detail);
    }

    private static void packageFields(PackageInfo info, String name, long ver) {
        check(info != null && name.equals(info.packageName), "missing visible package " + name);
        check(info.versionCode == ver, "version for " + name);
        check(info.signatures != null && ("cert-" + ver).equals(info.signatures[0])
                && info.signatures[0].equals(info.signingInfo), "signing data for " + name);
        applicationFields(info.applicationInfo, name, ver);
    }

    private static void applicationFields(ApplicationInfo info, String name, long ver) {
        check(info != null && name.equals(info.packageName), "missing visible application " + name);
        check(info.uid == UID && ("/installed/" + name + "-" + ver + "/base.apk").equals(info.sourceDir),
                "UID or sourceDir for " + name);
    }

    private static void hidden(String name) {
        check(pkg(name) == null, "PackageInfo leaked for " + name);
        check(app(name) == null, "ApplicationInfo leaked for " + name);
    }

    /** Register SELF, PEER, and TARGET in the BMS catalogue and control PEER's visibility of TARGET under unified D2. */
    private static void setTargetGrant(boolean granted) {
        ActivityThread.pkg = SELF;
        var own = PackageManagerAdapter.d2InstalledIdentity(SELF);
        var peer = new BmsInstallationIdentity(PEER, Process.myUid() + 1, 1, 1,
                "/data/" + PEER, "test-signer");
        var target = new BmsInstallationIdentity(TARGET, UID, 1, 1,
                "/data/" + TARGET, "test-signer");
        GmsBmsCatalogue.rows.put(SELF, new GmsBmsCatalogue.Entry(own, ""));
        GmsBmsCatalogue.rows.put(PEER, new GmsBmsCatalogue.Entry(peer, ""));
        GmsBmsCatalogue.rows.put(TARGET, new GmsBmsCatalogue.Entry(target, ""));
        GmsModernMetadata.foreignSettings = true;
        if (granted) {
            GmsModernMetadata.APK.queries.add(TARGET);
        } else {
            GmsModernMetadata.APK.queries.remove(TARGET);
        }
    }

    private static void asPeer(Runnable action) {
        new D2BinderSession().run("offline.owner", action);
    }

    private static Object asPeerQuery(boolean packageQuery) {
        final Object[] holder = new Object[1];
        asPeer(() -> holder[0] = packageQuery ? pkg(TARGET) : app(TARGET));
        return holder[0];
    }

    private static void defaultOff() {
        // D2 OFF still wins when a legacy visibility subgate is set.
        SystemProperties.d2 = false;
        SystemProperties.visibility = true;
        OHEnvironment.initialize();
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        version = 12;
        int before = reads.get();
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        check(reads.get() == before, "default OFF did not keep both warm entries");
        // Model the existing native relay: Java resolver eviction, then shared package nonce bump.
        PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", TARGET);
        PackageManager.invalidatePackageInfoCache();
        check(resolverEvictions == 1, "lost package change upcall");
        packageFields(pkg(TARGET), TARGET, 12);
        applicationFields(app(TARGET), TARGET, 12);
    }

    private static void warmThenRevoke() {
        // Seed both genuine client cache keys while D2 is OFF, modeling preexisting warm state.
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        int warmReads = reads.get();
        pkg(TARGET);
        app(TARGET);
        check(reads.get() == warmReads, "fixture did not warm both client caches");
        setTargetGrant(true);
        SystemProperties.d2 = true;
        OHEnvironment.initialize();
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 11);
            applicationFields(app(TARGET), TARGET, 11);
        });
        int beforeRevocation = reads.get();
        setTargetGrant(false);
        asPeer(() -> {
            hidden(TARGET);
            hidden("com.example.absent");
        });
        check(beforeRevocation > warmReads, "D2 bypass did not invalidate the warm keys");
        check(reads.get() == beforeRevocation && resolverEvictions == 0,
                "revoked key reached metadata or depended on an eviction event");
        setTargetGrant(true);
        version = 12;
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 12);
            applicationFields(app(TARGET), TARGET, 12);
        });
        setTargetGrant(false);
        asPeer(() -> hidden(TARGET));
    }

    private static void flipOffOnOff() {
        // A1: Start process OFF, warm both caches, then flip D2 OFF -> ON in the same process.
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        setTargetGrant(false);
        OHEnvironment.initialize();
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        int warmed = reads.get();
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        check(reads.get() == warmed, "OFF startup did not warm both caches");

        // Flip OFF -> ON with no visibility grant: warm entries must NEVER be served.
        SystemProperties.d2 = true;
        hidden(TARGET);

        // With D2 ON and visibility grant present, every read bypasses cache and reflects live version.
        setTargetGrant(true);
        version = 12;
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 12);
            applicationFields(app(TARGET), TARGET, 12);
        });
        version = 13;
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 13);
            applicationFields(app(TARGET), TARGET, 13);
        });

        // A2: Flip ON -> OFF in the same process:
        // 1) Pre-ON warm entry (v11) must have been cleared (never resurfaces after ON -> OFF);
        // 2) First OFF read populates cache with fresh v13; second same-key OFF read hits cache.
        SystemProperties.d2 = false;
        int beforeOffRead = reads.get();
        packageFields(pkg(TARGET), TARGET, 13);
        applicationFields(app(TARGET), TARGET, 13);
        int afterOffFill = reads.get();
        check(afterOffFill > beforeOffRead, "pre-ON warm entry resurfaced after ON->OFF");
        version = 14;
        packageFields(pkg(TARGET), TARGET, 13);
        applicationFields(app(TARGET), TARGET, 13);
        check(reads.get() == afterOffFill, "ON->OFF did not restore normal main caching");

        // Codex Edge Case 2 (sibling cache clear): warm BOTH at v15 while OFF, flip ON,
        // bump to v16, query ONLY getApplicationInfo, flip OFF -> getPackageInfo MUST see v16 (not v15)!
        PackageManager.invalidatePackageInfoCache();
        version = 15;
        packageFields(pkg(TARGET), TARGET, 15);
        applicationFields(app(TARGET), TARGET, 15);
        setTargetGrant(true);
        SystemProperties.d2 = true;
        version = 16;
        asPeer(() -> applicationFields(app(TARGET), TARGET, 16));
        SystemProperties.d2 = false;
        packageFields(pkg(TARGET), TARGET, 16);
    }

    private static void startOnThenOff() {
        // A2 (ON-start -> OFF): start process with D2 ON, run live reads, then flip OFF.
        setTargetGrant(true);
        SystemProperties.d2 = true;
        OHEnvironment.initialize();
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 11);
            applicationFields(app(TARGET), TARGET, 11);
        });
        version = 12;
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 12);
            applicationFields(app(TARGET), TARGET, 12);
        });

        SystemProperties.d2 = false;
        packageFields(pkg(TARGET), TARGET, 12);
        applicationFields(app(TARGET), TARGET, 12);
        int afterFill = reads.get();
        version = 13;
        packageFields(pkg(TARGET), TARGET, 12);
        applicationFields(app(TARGET), TARGET, 12);
        check(reads.get() == afterFill, "ON-start->OFF did not restore normal main caching");
    }

    private static void uninitializedD2On() {
        // GLM entry-point coverage: NEVER call OHEnvironment.initialize()!
        // Both caches still obey live D2 bypass and bidirectional toggling.
        SystemProperties.d2 = false;
        setTargetGrant(false);
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        int warmed = reads.get();
        packageFields(pkg(TARGET), TARGET, 11);
        applicationFields(app(TARGET), TARGET, 11);
        check(reads.get() == warmed, "uninitialized OFF did not warm caches");

        SystemProperties.d2 = true;
        hidden(TARGET);

        setTargetGrant(true);
        version = 12;
        asPeer(() -> {
            packageFields(pkg(TARGET), TARGET, 12);
            applicationFields(app(TARGET), TARGET, 12);
        });

        SystemProperties.d2 = false;
        packageFields(pkg(TARGET), TARGET, 12);
        applicationFields(app(TARGET), TARGET, 12);
        int afterOff = reads.get();
        version = 13;
        packageFields(pkg(TARGET), TARGET, 12);
        applicationFields(app(TARGET), TARGET, 12);
        check(reads.get() == afterOff, "uninitialized ON->OFF did not restore normal caching");
    }

    private static void identities() {
        SystemProperties.d2 = true;
        OHEnvironment.initialize();
        SystemProperties.visibility = true;
        var own = PackageManagerAdapter.d2InstalledIdentity(SELF);
        var peer = new BmsInstallationIdentity(PEER, Process.myUid() + 1, 1, 1,
                "/data/" + PEER, "test-signer");
        var target = new BmsInstallationIdentity(TARGET, UID, 1, 1,
                "/data/" + TARGET, "test-signer");
        GmsBmsCatalogue.rows.put(SELF, new GmsBmsCatalogue.Entry(own, ""));
        GmsBmsCatalogue.rows.put(PEER, new GmsBmsCatalogue.Entry(peer, ""));
        GmsBmsCatalogue.rows.put(TARGET, new GmsBmsCatalogue.Entry(target, ""));

        packageFields(pkg(SELF), SELF, 11);
        applicationFields(app(SELF), SELF, 11);
        var dispatch = new D2BinderSession();
        dispatch.run("offline.owner", () -> {
            check(Binder.getCallingUid() == peer.uid, "fixture did not change Binder identity");
            hidden(SELF);
            packageFields(pkg(PEER), PEER, 11);
            applicationFields(app(PEER), PEER, 11);
        });
        hidden(PEER);
        packageFields(pkg(SELF), SELF, 11);
        applicationFields(app(SELF), SELF, 11);
        // The same authenticated peer loses an existing manifest visibility grant.
        GmsModernMetadata.foreignSettings = true;
        GmsModernMetadata.APK.queries.add(TARGET);
        dispatch.run("offline.owner", () -> {
            packageFields(pkg(TARGET), TARGET, 11);
            applicationFields(app(TARGET), TARGET, 11);
        });
        GmsModernMetadata.APK.queries.remove(TARGET);
        dispatch.run("offline.owner", () -> hidden(TARGET));
    }

    private static void await(CountDownLatch latch) {
        try {
            check(latch.await(10, TimeUnit.SECONDS), "race barrier timed out");
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new AssertionError(interrupted);
        }
    }

    private static void race(boolean packageQuery) throws Exception {
        // A3: Visibility revoked while an authorized read is in flight inside metadata lookup.
        // The in-flight read MUST NOT deliver the stale pre-revocation object after revocation.
        setTargetGrant(true);
        SystemProperties.d2 = true;
        OHEnvironment.initialize();
        var entered = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var read = new FutureTask<>(() -> asPeerQuery(packageQuery));
        var worker = new Thread(read, "pre-revocation-query");
        onMetadata = () -> {
            // Only the authorized read in flight should reach the metadata source.
            check(Thread.currentThread() == worker, "post-revocation reached metadata");
            entered.countDown();
            await(release);
        };
        worker.start();
        try {
            await(entered);
            setTargetGrant(false);
            asPeer(() -> hidden(TARGET));
        } finally {
            release.countDown();
        }
        Object inflightResult = read.get(10, TimeUnit.SECONDS);
        check(inflightResult == null,
                (packageQuery ? "in-flight PackageInfo" : "in-flight ApplicationInfo")
                        + " delivered after visibility revocation");
        onMetadata = null;
        asPeer(() -> hidden(TARGET));

        // A3 (manifest-grant revocation under unified D2 for authenticated peer):
        ActivityThread.pkg = SELF;
        var own = PackageManagerAdapter.d2InstalledIdentity(SELF);
        var peer = new BmsInstallationIdentity(PEER, Process.myUid() + 1, 1, 1,
                "/data/" + PEER, "test-signer");
        var target = new BmsInstallationIdentity(TARGET, UID, 1, 1,
                "/data/" + TARGET, "test-signer");
        GmsBmsCatalogue.rows.put(SELF, new GmsBmsCatalogue.Entry(own, ""));
        GmsBmsCatalogue.rows.put(PEER, new GmsBmsCatalogue.Entry(peer, ""));
        GmsBmsCatalogue.rows.put(TARGET, new GmsBmsCatalogue.Entry(target, ""));
        GmsModernMetadata.foreignSettings = true;
        GmsModernMetadata.APK.queries.add(TARGET);

        var entered2 = new CountDownLatch(1);
        var release2 = new CountDownLatch(1);
        var dispatch = new D2BinderSession();
        var peerRead = new FutureTask<>(() -> {
            final Object[] holder = new Object[1];
            dispatch.run("offline.owner", () -> holder[0] = packageQuery ? pkg(TARGET) : app(TARGET));
            return holder[0];
        });
        var peerWorker = new Thread(peerRead, "peer-pre-revocation-query");
        onMetadata = () -> {
            check(Thread.currentThread() == peerWorker, "post-grant-revocation reached metadata");
            entered2.countDown();
            await(release2);
        };
        peerWorker.start();
        try {
            await(entered2);
            GmsModernMetadata.APK.queries.remove(TARGET);
            dispatch.run("offline.owner", () -> hidden(TARGET));
        } finally {
            release2.countDown();
        }
        Object peerInflight = peerRead.get(10, TimeUnit.SECONDS);
        check(peerInflight == null,
                (packageQuery ? "in-flight peer PackageInfo" : "in-flight peer ApplicationInfo")
                        + " delivered after grant revocation");
        onMetadata = null;

        // A3 (R3): route.d2()==true at entry (with grant), then D2 drops OFF + grant revoked in metadata
        // (so first post = packageReadRoute() sees d2==false, visibility==false), then D2 flips back ON
        // DURING the post-read bumpD2CacheBypassEpoch() (3rd mCache.clear() inside get*Routed).
        // Only the post-clear re-read of post = packageReadRoute() observes d2==true and rejects!
        setTargetGrant(true);
        SystemProperties.d2 = true;
        String targetMethod = packageQuery ? "getPackageInfoRouted" : "getApplicationInfoRouted";
        var routedClears = new AtomicInteger();
        onMetadata = () -> {
            SystemProperties.d2 = false;
            setTargetGrant(false);
        };
        android.app.PropertyInvalidatedCache.onClear = () -> {
            boolean inRouted = java.util.Arrays.stream(Thread.currentThread().getStackTrace())
                    .anyMatch(f -> targetMethod.equals(f.getMethodName()));
            if (inRouted && routedClears.incrementAndGet() == 3 && !SystemProperties.d2) {
                SystemProperties.d2 = true;
            }
        };
        try {
            Object postClearFlipped = asPeerQuery(packageQuery);
            check(postClearFlipped == null,
                    (packageQuery ? "PackageInfo" : "ApplicationInfo")
                            + " escaped post-clear route re-read");
        } finally {
            onMetadata = null;
            android.app.PropertyInvalidatedCache.onClear = null;
        }
    }

    private static void resolverBackfill() throws Exception {
        // A4 (Java half): real AndroidPackageResolver.locateApk + real invalidate(pkg) via
        // PackageManagerAdapter.onPackageChanged must refuse stale backfill after update/uninstall/clear.
        Path tmp = Files.createTempDirectory("d2-locate-apk-");
        Path v1Dir = Files.createDirectories(tmp.resolve("v1"));
        Path v2Dir = Files.createDirectories(tmp.resolve("v2"));
        Path v1Apk = Files.writeString(v1Dir.resolve("base.apk"), "apk-v1");
        Path v2Apk = Files.writeString(v2Dir.resolve("base.apk"), "apk-v2");
        String v1Json = "{\"applicationInfo\":{\"codePath\":\"" + v1Apk + "\"}}";
        String v2Json = "{\"applicationInfo\":{\"codePath\":\"" + v2Apk + "\"}}";

        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        var route = PackageManagerAdapter.packageReadRoute();

        // Sub-race 1: PACKAGE_CHANGED (v1 -> v2) while v1 locateApk is in flight.
        // locateApk must NOT cache stale v1 AND must retry to return fresh v2 (never false null).
        var entered1 = new CountDownLatch(1);
        var release1 = new CountDownLatch(1);
        var worker1Calls = new AtomicInteger();
        final String[] liveJson = {v1Json};
        bmsJsonHook = pkgName -> {
            if (TARGET.equals(pkgName) && Thread.currentThread().getName().equals("stale-locate-v1")
                    && worker1Calls.getAndIncrement() == 0) {
                entered1.countDown();
                await(release1);
                return v1Json;
            }
            return liveJson[0];
        };
        var read1 = new FutureTask<>(() -> AndroidPackageResolver.locateApk(TARGET, route));
        var worker1 = new Thread(read1, "stale-locate-v1");
        worker1.start();
        try {
            await(entered1);
            // Codex Edge Case 4: delete v1/base.apk before worker1 reaches new File(path).isFile()!
            Files.delete(v1Apk);
            liveJson[0] = v2Json;
            PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", TARGET);
        } finally {
            release1.countDown();
        }
        String r1 = read1.get(10, TimeUnit.SECONDS);
        check(v2Apk.toString().equals(r1),
                "stale locateApk returned pre-update path after PACKAGE_CHANGED");
        String afterUpdate = AndroidPackageResolver.locateApk(TARGET, route);
        check(v2Apk.toString().equals(afterUpdate),
                "stale locateApk backfilled sApkPathByPkg after PACKAGE_CHANGED: got " + afterUpdate);

        // Sub-race 2: PACKAGE_REMOVED while v2 locateApk is in flight (start from clean cache).
        PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_REMOVED", TARGET);
        var entered2 = new CountDownLatch(1);
        var release2 = new CountDownLatch(1);
        var worker2Calls = new AtomicInteger();
        bmsJsonHook = pkgName -> {
            if (TARGET.equals(pkgName) && Thread.currentThread().getName().equals("stale-locate-removed")
                    && worker2Calls.getAndIncrement() == 0) {
                entered2.countDown();
                await(release2);
                return v2Json;
            }
            return liveJson[0];
        };
        var read2 = new FutureTask<>(() -> AndroidPackageResolver.locateApk(TARGET, route));
        var worker2 = new Thread(read2, "stale-locate-removed");
        worker2.start();
        try {
            await(entered2);
            liveJson[0] = "";
            PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_REMOVED", TARGET);
        } finally {
            release2.countDown();
        }
        String r2 = read2.get(10, TimeUnit.SECONDS);
        check(r2 == null, "stale locateApk returned uninstalled path after PACKAGE_REMOVED");
        String afterUninstall = AndroidPackageResolver.locateApk(TARGET, route);
        check(afterUninstall == null,
                "stale locateApk backfilled sApkPathByPkg after PACKAGE_REMOVED: got " + afterUninstall);

        // Sub-race 3: global clear (empty bundleName) while locateApk is in flight.
        liveJson[0] = v1Json;
        var entered3 = new CountDownLatch(1);
        var release3 = new CountDownLatch(1);
        var worker3Calls = new AtomicInteger();
        bmsJsonHook = pkgName -> {
            if (TARGET.equals(pkgName) && Thread.currentThread().getName().equals("stale-locate-global")
                    && worker3Calls.getAndIncrement() == 0) {
                entered3.countDown();
                await(release3);
                return v1Json;
            }
            return liveJson[0];
        };
        var read3 = new FutureTask<>(() -> AndroidPackageResolver.locateApk(TARGET, route));
        var worker3 = new Thread(read3, "stale-locate-global");
        worker3.start();
        try {
            await(entered3);
            liveJson[0] = v2Json;
            PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", "");
        } finally {
            release3.countDown();
        }
        String r3 = read3.get(10, TimeUnit.SECONDS);
        check(v2Apk.toString().equals(r3),
                "stale locateApk returned pre-clear path after global invalidate: got " + r3);
        String afterClear = AndroidPackageResolver.locateApk(TARGET, route);
        check(v2Apk.toString().equals(afterClear),
                "stale locateApk backfilled sApkPathByPkg after global invalidate: got " + afterClear);
        bmsJsonHook = null;
    }

    private static void devicePathsBackfill() throws Exception {
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        var route = PackageManagerAdapter.packageReadRoute();
        String apkPath = "/installed/" + TARGET + "/base.apk";
        var fakePkg = new android.content.pm.PackageParser.Package(TARGET);
        AndroidPackageResolver.sApkPathByPkg.put(TARGET, apkPath);
        AndroidPackageResolver.sParsed.put(apkPath, fakePkg);

        // 1. Seed sDevicePaths and verify global invalidate("") clears it without aborting on sKnownClusters.
        devicePathsHook = pkgName -> new AndroidPackageResolver.DevicePaths("v1");
        var seeded = AndroidPackageResolver.devicePathsFor(TARGET, apkPath, fakePkg, route);
        check("v1".equals(seeded.tag), "devicePathsFor did not return v1");
        check(AndroidPackageResolver.sDevicePaths.containsKey(TARGET), "sDevicePaths not populated");
        PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", "");
        check(AndroidPackageResolver.sDevicePaths.isEmpty(),
                "global invalidate aborted before clearing sDevicePaths");

        // 2. Same-path update while devicePathsFor is in flight (sApkPathByPkg was empty at event
        // time so pathEpoch stays 0, then re-populated with same path & fakePkg -> ONLY packageEpoch differs).
        AndroidPackageResolver.sApkPathByPkg.remove(TARGET);
        AndroidPackageResolver.sParsed.put(apkPath, fakePkg);
        var entered = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        devicePathsHook = pkgName -> {
            if (TARGET.equals(pkgName) && Thread.currentThread().getName().equals("stale-devpaths")) {
                entered.countDown();
                await(release);
                return new AndroidPackageResolver.DevicePaths("stale-v1");
            }
            return new AndroidPackageResolver.DevicePaths("fresh-v2");
        };
        var task = new FutureTask<>(() -> {
            try {
                AndroidPackageResolver.devicePathsFor(TARGET, apkPath, fakePkg, route);
                return "RETURNED";
            } catch (AndroidPackageResolver.IsolatedSplitsFailure expected) {
                return "REJECTED";
            }
        });
        var worker = new Thread(task, "stale-devpaths");
        worker.start();
        try {
            await(entered);
            PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", TARGET);
            // Re-seed same apkPath + fakePkg to prove packageEpoch alone blocks stale backfill.
            AndroidPackageResolver.sApkPathByPkg.put(TARGET, apkPath);
            AndroidPackageResolver.sParsed.put(apkPath, fakePkg);
        } finally {
            release.countDown();
        }
        String outcome = task.get(10, TimeUnit.SECONDS);
        check("REJECTED".equals(outcome),
                "stale devicePathsFor must reject after PACKAGE_CHANGED packageEpoch bump");
        check(!AndroidPackageResolver.sDevicePaths.containsKey(TARGET),
                "stale devicePathsFor backfilled sDevicePaths after PACKAGE_CHANGED");

        // 3. Codex Finding 3: locateApk returned /v1/base.apk, then /v2/base.apk installed and
        // PACKAGE_CHANGED ran BEFORE devicePathsFor took its snapshot (with pkg == null).
        // Must reject because currentApk in sApkPathByPkg does not match /v1/base.apk!
        PackageManagerAdapter.onPackageChanged("adapter.event.PACKAGE_CHANGED", "");
        String v1Apk = "/installed/" + TARGET + "/v1/base.apk";
        String v2Apk = "/installed/" + TARGET + "/v2/base.apk";
        AndroidPackageResolver.sApkPathByPkg.put(TARGET, v2Apk);
        devicePathsHook = pkgName -> new AndroidPackageResolver.DevicePaths("stale-v1-nullpkg");
        boolean rejectedObsolete = false;
        try {
            AndroidPackageResolver.devicePathsFor(TARGET, v1Apk, null, route);
        } catch (AndroidPackageResolver.IsolatedSplitsFailure expected) {
            rejectedObsolete = true;
        }
        check(rejectedObsolete,
                "obsolete /v1 devicePathsFor must reject when current APK is /v2");
        check(!AndroidPackageResolver.sDevicePaths.containsKey(TARGET),
                "obsolete /v1 devicePathsFor backfilled sDevicePaths");
        devicePathsHook = null;
    }

    private static void inflightClientCacheRepop(boolean packageQuery) throws Exception {
        // Codex Finding 3: cold OFF query paused in recompute; D2+vis turn ON, second query clears
        // cache; first query resumes and returns null; D2 turns OFF; next query MUST NOT see a
        // poisoned null in mCache (NameNotFoundException for installed target).
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        PackageManager.invalidatePackageInfoCache();

        var entered = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var task = new FutureTask<>(() -> packageQuery ? pkg(TARGET) : app(TARGET));
        var worker = new Thread(task, "cold-off-inflight");
        onMetadata = () -> {
            if (Thread.currentThread() == worker) {
                entered.countDown();
                await(release);
            }
        };
        worker.start();
        try {
            await(entered);
            SystemProperties.d2 = true;
            SystemProperties.visibility = true;
            hidden(TARGET);
        } finally {
            release.countDown();
        }
        Object r1 = task.get(10, TimeUnit.SECONDS);
        check(r1 == null, "in-flight OFF->ON query must return null when visibility is revoked");
        onMetadata = null;

        // Flip back OFF: installed target MUST still be returned (NOT poisoned cached null).
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        Object afterOff = packageQuery ? pkg(TARGET) : app(TARGET);
        check(afterOff != null,
                (packageQuery ? "in-flight PackageInfo" : "in-flight ApplicationInfo")
                        + " repopulated cleared client cache with null");

        // Sub-case B: zero second-thread calls (OFF -> ON -> worker resumes & rejected -> OFF).
        PackageManager.invalidatePackageInfoCache();
        var entered2 = new CountDownLatch(1);
        var release2 = new CountDownLatch(1);
        var task2 = new FutureTask<>(() -> packageQuery ? pkg(TARGET) : app(TARGET));
        var worker2 = new Thread(task2, "cold-off-no-t2");
        onMetadata = () -> {
            if (Thread.currentThread() == worker2) {
                entered2.countDown();
                await(release2);
            }
        };
        worker2.start();
        try {
            await(entered2);
            SystemProperties.d2 = true;
            SystemProperties.visibility = true;
        } finally {
            release2.countDown();
        }
        Object r2 = task2.get(10, TimeUnit.SECONDS);
        check(r2 == null, "in-flight OFF->ON (no T2) query must return null");
        onMetadata = null;

        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        Object afterOff2 = packageQuery ? pkg(TARGET) : app(TARGET);
        check(afterOff2 != null,
                (packageQuery ? "in-flight PackageInfo" : "in-flight ApplicationInfo")
                        + " (no T2) repopulated cleared client cache with null");

        // Sub-case C (Codex Edge Case 3): D2 flips ON (with grant) during metadata so post.d2()==true
        // while query() saw D2=OFF -> D2-era result MUST NOT enter OFF cache!
        PackageManager.invalidatePackageInfoCache();
        version = 21;
        setTargetGrant(true);
        SystemProperties.d2 = false;
        var entered3 = new CountDownLatch(1);
        var release3 = new CountDownLatch(1);
        var task3 = new FutureTask<>(() -> asPeerQuery(packageQuery));
        var worker3 = new Thread(task3, "d2-vis-off-then-off");
        onMetadata = () -> {
            if (Thread.currentThread() == worker3) {
                entered3.countDown();
                await(release3);
            }
        };
        worker3.start();
        try {
            await(entered3);
            SystemProperties.d2 = true;
        } finally {
            release3.countDown();
        }
        Object r3 = task3.get(10, TimeUnit.SECONDS);
        check(r3 != null, "granted D2-era query should still return non-null");
        onMetadata = null;
        setTargetGrant(false);
        SystemProperties.d2 = false;
        version = 22;
        if (packageQuery) {
            packageFields(pkg(TARGET), TARGET, 22);
        } else {
            applicationFields(app(TARGET), TARGET, 22);
        }

        // Sub-case D: OFF -> ON (hidden bumps epoch) -> OFF while worker is paused in recompute,
        // so d2==false at both recompute exit and post-query -> ONLY sD2BypassEpoch guard stops stale v31!
        PackageManager.invalidatePackageInfoCache();
        version = 31;
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        var entered4 = new CountDownLatch(1);
        var release4 = new CountDownLatch(1);
        var task4 = new FutureTask<>(() -> packageQuery ? pkg(TARGET) : app(TARGET));
        var worker4 = new Thread(task4, "cold-off-on-off-inflight");
        onMetadata = () -> {
            if (Thread.currentThread() == worker4) {
                entered4.countDown();
                await(release4);
            }
        };
        worker4.start();
        try {
            await(entered4);
            SystemProperties.d2 = true;
            SystemProperties.visibility = true;
            hidden(TARGET);
            SystemProperties.d2 = false;
            SystemProperties.visibility = false;
        } finally {
            release4.countDown();
        }
        task4.get(10, TimeUnit.SECONDS);
        onMetadata = null;
        version = 32;
        if (packageQuery) {
            PackageInfo afterD = pkg(TARGET);
            check(afterD != null && afterD.versionCode == 32,
                    "in-flight PackageInfo repopulated cleared client cache with stale v31");
        } else {
            ApplicationInfo afterD = app(TARGET);
            check(afterD != null && ("/installed/" + TARGET + "-32/base.apk").equals(afterD.sourceDir),
                    "in-flight ApplicationInfo repopulated cleared client cache with stale v31");
        }

        // Sub-case E: bypass() sees D2=true (must clear & bypass warm v51), then D2 flips OFF before
        // post-query recheck -> ONLY bypass() itself prevents returning stale v51!
        PackageManager.invalidatePackageInfoCache();
        version = 51;
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        if (packageQuery) {
            packageFields(pkg(TARGET), TARGET, 51);
        } else {
            applicationFields(app(TARGET), TARGET, 51);
        }
        version = 52;
        d2Hook = () -> {
            boolean inBypass = java.util.Arrays.stream(Thread.currentThread().getStackTrace())
                    .anyMatch(f -> "bypass".equals(f.getMethodName()));
            if (inBypass) {
                SystemProperties.d2 = false;
                return true;
            }
            return SystemProperties.d2;
        };
        try {
            if (packageQuery) {
                PackageInfo afterPreRace = pkg(TARGET);
                check(afterPreRace != null && afterPreRace.versionCode == 52,
                        "warm PackageInfo escaped bypass() when D2 started ON");
            } else {
                ApplicationInfo afterPreRace = app(TARGET);
                check(afterPreRace != null && ("/installed/" + TARGET + "-52/base.apk").equals(afterPreRace.sourceDir),
                        "warm ApplicationInfo escaped bypass() when D2 started ON");
            }
        } finally {
            d2Hook = null;
        }

        // Sub-case F (Codex Finding 2): warm OFF hit paused between bypass() (sees false) and
        // super.query() return (D2+vis flip ON in between) -> post-query check MUST reject warm hit!
        PackageManager.invalidatePackageInfoCache();
        version = 41;
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        if (packageQuery) {
            packageFields(pkg(TARGET), TARGET, 41);
        } else {
            applicationFields(app(TARGET), TARGET, 41);
        }
        d2Hook = () -> {
            boolean inBypass = java.util.Arrays.stream(Thread.currentThread().getStackTrace())
                    .anyMatch(f -> "bypass".equals(f.getMethodName()));
            if (inBypass) {
                // bypass() sees false, then D2+vis flip ON before post-query recheck!
                SystemProperties.d2 = true;
                SystemProperties.visibility = true;
                return false;
            }
            return SystemProperties.d2;
        };
        try {
            Object afterPostRace = packageQuery ? pkg(TARGET) : app(TARGET);
            check(afterPostRace == null,
                    (packageQuery ? "warm PackageInfo" : "warm ApplicationInfo")
                            + " escaped post-query D2 recheck");
        } finally {
            d2Hook = null;
        }

        // Sub-case G (R3 A1): warm OFF hit paused across OFF -> ON(bump/clear) -> OFF before
        // query() returns, so d2PackageCacheBypassEnabled() is false again at post-query ->
        // ONLY the post-query sD2BypassEpoch recheck catches it and fetches fresh v62!
        PackageManager.invalidatePackageInfoCache();
        version = 61;
        SystemProperties.d2 = false;
        SystemProperties.visibility = false;
        if (packageQuery) {
            packageFields(pkg(TARGET), TARGET, 61);
        } else {
            applicationFields(app(TARGET), TARGET, 61);
        }
        version = 62;
        var flippedOnce = new java.util.concurrent.atomic.AtomicBoolean();
        d2Hook = () -> {
            boolean inBypass = java.util.Arrays.stream(Thread.currentThread().getStackTrace())
                    .anyMatch(f -> "bypass".equals(f.getMethodName()));
            if (inBypass) {
                return false;
            }
            if (flippedOnce.compareAndSet(false, true)) {
                // Simulate concurrent OFF -> ON (clears & bumps epoch) -> OFF before post-query check.
                PackageManager.bumpD2CacheBypassEpoch();
            }
            return false;
        };
        try {
            if (packageQuery) {
                PackageInfo afterEpochRace = pkg(TARGET);
                check(afterEpochRace != null && afterEpochRace.versionCode == 62,
                        "warm PackageInfo escaped post-query epoch recheck");
            } else {
                ApplicationInfo afterEpochRace = app(TARGET);
                check(afterEpochRace != null
                                && ("/installed/" + TARGET + "-62/base.apk").equals(afterEpochRace.sourceDir),
                        "warm ApplicationInfo escaped post-query epoch recheck");
            }
        } finally {
            d2Hook = null;
        }

        // Sub-case H (R3 Codex Finding 1): D2 ON at recompute() entry (d2Before=true), flips OFF
        // through PackageManagerAdapter's lookup and final policy check (no D2 enforcement ran!),
        // then flips back ON with visibility=true before recompute()'s post-IPC d2After check ->
        // MUST retry under D2+vis and return null (not leak ordinary metadata)!
        PackageManager.invalidatePackageInfoCache();
        version = 71;
        SystemProperties.d2 = true;
        SystemProperties.visibility = false;
        var recomputeD2Calls = new AtomicInteger();
        d2Hook = () -> {
            StackTraceElement[] st = Thread.currentThread().getStackTrace();
            boolean inRecompute = java.util.Arrays.stream(st)
                    .anyMatch(f -> "recompute".equals(f.getMethodName()));
            boolean inAdapter = java.util.Arrays.stream(st)
                    .anyMatch(f -> f.getClassName().endsWith(".PackageManagerAdapter"));
            if (inRecompute && !inAdapter) {
                int call = recomputeD2Calls.incrementAndGet();
                if (call == 1) {
                    // d2Before=true, then drop D2 OFF before adapter lookup runs.
                    SystemProperties.d2 = false;
                    return true;
                }
                if (call == 2) {
                    // Adapter finished under D2 OFF; re-enable D2 + visibility before d2After!
                    SystemProperties.d2 = true;
                    SystemProperties.visibility = true;
                    return true;
                }
            }
            return SystemProperties.d2;
        };
        try {
            Object leaked = packageQuery ? pkg(TARGET) : app(TARGET);
            check(leaked == null,
                    (packageQuery ? "PackageInfo" : "ApplicationInfo")
                            + " leaked after D2 ON->OFF(adapter)->ON+vis flip");
        } finally {
            d2Hook = null;
        }
    }

    public static void main(String[] args) throws Exception {
        Binder.uid = Process.myUid();
        Binder.pid = Process.myPid();
        ActivityThread.pkg = SELF;
        PackageManagerAdapter.unverified = false;
        switch (args[0]) {
            case "default-off" -> defaultOff();
            case "warm" -> warmThenRevoke();
            case "flip-off-on-off" -> flipOffOnOff();
            case "start-on-then-off" -> startOnThenOff();
            case "uninitialized-d2-on" -> uninitializedD2On();
            case "identities" -> identities();
            case "race-package" -> race(true);
            case "race-application" -> race(false);
            case "inflight-client-repop-package" -> inflightClientCacheRepop(true);
            case "inflight-client-repop-application" -> inflightClientCacheRepop(false);
            case "resolver-backfill" -> resolverBackfill();
            case "device-paths-backfill" -> devicePathsBackfill();
            default -> throw new IllegalArgumentException(args[0]);
        }
    }
}
