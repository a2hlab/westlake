#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + mutation tests for r5c: target-scoped O(|sameUid|) visibility evaluation in
GmsPackageQueries.View (visible, visibleInSnapshot, buildPolicy), eliminating the O(N^2)
buildPolicy() stall on GMS D2 peer PackageManager lookups while preserving 100% of
GmsPackageVisibility, shared-UID union, uses-library, protected-broadcasts, cross-user,
and P27 fail-closed security invariants.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

QUERIES_REL = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
TRUST_REL = "src/framework/app-bridge/package-manager/java/GmsPackageTrust.java"
ID_REL = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
VIS_REL = "src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java"

STUBS = {
    "android/os/Process.java": "package android.os; public class Process { public static final int INVALID_UID = -1; public static volatile int uid = 20010054; public static int myUid() { return uid; } public static int myPid() { return 100; } }",
    "android/os/Binder.java": "package android.os; public class Binder { public static volatile int uid = 20010200; public static volatile int pid = 200; public static int getCallingUid() { return uid; } public static int getCallingPid() { return pid; } }",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static int getUserId(int u) { return u / 100000; } }",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public static final int MATCH_SYSTEM_ONLY = 0x100000; }",
    "android/app/ActivityThread.java": "package android.app; public class ActivityThread { public static volatile String pkg = \"com.google.android.gms\"; public static String currentPackageName() { return pkg; } }",
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception {}",
    "org/json/JSONObject.java": "package org.json; public class JSONObject { public JSONObject(String s) throws JSONException {} public JSONObject getJSONObject(String k) throws JSONException { return this; } public Object get(String k) throws JSONException { return true; } public long getLong(String k) throws JSONException { return 1L; } }",
    "adapter/webview/PreinstalledApkInfoBuilder.java": "package adapter.webview; public class PreinstalledApkInfoBuilder { public static String apkPathFor(String n) { return null; } }",
    "adapter/activity/D2OperationPermission.java": "package adapter.activity; public class D2OperationPermission { public static volatile String peerPkg = \"com.app.peer\"; public static String authenticatedPackage() { return peerPkg; } public static boolean hasOperationScope() { return peerPkg != null; } }",
    "adapter/core/GmsM403Flags.java": "package adapter.core; public class GmsM403Flags { public static boolean anyEnabled() { return true; } public static boolean visibility() { return true; } }",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public class GmsM403Runtime {
    public static volatile BmsInstallationIdentity own;
    public static String preparedPackageName() { return own.packageName; }
    public static BmsInstallationIdentity principal() { return own; }
    public static BmsInstallationIdentity principal(boolean m403) { return own; }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import java.util.*;
public class AndroidPackage {
    public final String name;
    public int targetSdk = 35;
    public final Set<String> queries = new HashSet<>();
    public final List<String> reqPerms = new ArrayList<>();
    public final Set<String> protectedBroadcasts = new HashSet<>();
    public final Set<String> usesLibs = new HashSet<>();
    public final Set<String> usesOptLibs = new HashSet<>();
    public final Set<String> libNames = new HashSet<>();
    public final Set<String> serviceActions = new HashSet<>();
    public final Set<String> receiverActions = new HashSet<>();
    public final Set<String> queryActions = new HashSet<>();
    public AndroidPackage(String name) { this.name = name; }
    public Set<String> getProtectedBroadcasts() { return protectedBroadcasts; }
    public Set<String> getQueriesPackages() { return queries; }
    public List<String> getRequestedPermissions() { return reqPerms; }
    public Set<String> getUsesLibraries() { return usesLibs; }
    public Set<String> getUsesOptionalLibraries() { return usesOptLibs; }
    public Set<String> getLibraryNames() { return libNames; }
    public int getTargetSdkVersion() { return targetSdk; }
    public boolean isForceQueryable() { return false; }
}
""",
    "adapter/packagemanager/BmsMinimalPackageRecord.java": """package adapter.packagemanager;
public record BmsMinimalPackageRecord(Status status, BmsInstallationIdentity identity, boolean enabled, long versionCode) {
    public enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    static BmsMinimalPackageRecord failed(Status s) { return new BmsMinimalPackageRecord(s, null, false, 0); }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
class GmsBmsCatalogue {
    static class Entry {
        final BmsInstallationIdentity identity;
        boolean enabled = true;
        long versionCode = 1;
        String fingerprint;
        Entry(BmsInstallationIdentity i, boolean e, long v, String f) { identity = i; enabled = e; versionCode = v; fingerprint = f; }
    }
    static final Map<String, Entry> rows = new LinkedHashMap<>();
    static Runnable onCurrent;
    static int reads;
    private final Map<String, Entry> snap;
    GmsBmsCatalogue(Map<String, Entry> snap) { this.snap = snap; }
    static GmsBmsCatalogue current() { return current(true); }
    static GmsBmsCatalogue current(boolean m403) {
        reads++;
        if (onCurrent != null) onCurrent.run();
        return new GmsBmsCatalogue(new LinkedHashMap<>(rows));
    }
    Entry get(String n) { return snap.get(n); }
    List<Entry> all() { return new ArrayList<>(snap.values()); }
}
""",
    "adapter/packagemanager/GmsModernMetadata.java": """package adapter.packagemanager;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.util.*;
class GmsModernMetadata {
    static final Map<String, AndroidPackage> apks = new HashMap<>();
    static int readCalls;
    static int matchCalls;
    static File committedBase(BmsInstallationIdentity i) { return new File(i.codePath); }
    static AndroidPackage read(BmsInstallationIdentity i, Runnable r) {
        r.run();
        readCalls++;
        AndroidPackage p = apks.get(i.packageName);
        if (p == null) throw new IllegalStateException("unreadable apk: " + i.packageName);
        return p;
    }
    static AndroidPackage readPinnedForeign(BmsInstallationIdentity i, long v, Runnable r) { return read(i, r); }
    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i, long v) { return null; }
    // Models AOSP 17 AppsFilterUtils + IntentFilter.matchAction(action, wildcardSupported=true, ignoreActions):
    // services match regardless of protectedBroadcasts; receivers ignore actions in protectedBroadcasts,
    // including IntentFilter.java:879 wildcard "*" fast-path (mActions.size() > ignoreActions.size() -> true).
    static boolean componentsMatch(AndroidPackage querying, AndroidPackage target, Set<String> protectedBroadcasts) {
        matchCalls++;
        for (String action : querying.queryActions) {
            if ("*".equals(action)) {
                if (!target.serviceActions.isEmpty()) return true;
                if (!target.receiverActions.isEmpty()) {
                    if (protectedBroadcasts == null) return true;
                    if (target.receiverActions.size() > protectedBroadcasts.size()) return true;
                    for (String ra : target.receiverActions) {
                        if (!protectedBroadcasts.contains(ra)) return true;
                    }
                }
                continue;
            }
            if (target.serviceActions.contains(action)) return true;
            if (target.receiverActions.contains(action)) {
                boolean ignored = protectedBroadcasts != null && !protectedBroadcasts.isEmpty()
                        && protectedBroadcasts.contains(action);
                if (!ignored) return true;
            }
        }
        return false;
    }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
public class AndroidPackageResolver {
    static final String PLATFORM_PACKAGE = "android";
    static boolean canResolve(String s, PackageManagerAdapter.PackageReadRoute r) { return PLATFORM_PACKAGE.equals(s); }
    static boolean verifiedPreinstalledApk(String p) { return false; }
    static boolean isSystemPartition(String p) { return p.startsWith("/system/"); }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
public class PackageManagerAdapter {
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {
        static final int CALLER_USER = -10000;
        PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }
        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }
        boolean hasTargetUser() { return targetUser != CALLER_USER; }
    }
    record D2Installation(String bundle, int uid, int user, int token, String codePath, String fingerprint, long installTime, long updateTime, long version) {}
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {
        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);
    }
    static D2Installation d2DiscoverInstallation(String n) { return null; }
    static BmsInstallationIdentity d2InstalledIdentity(String n) { return GmsBmsCatalogue.rows.get(n).identity; }
    static String gmsCommittedBundleInfo(String n) { return "{}"; }
}
""",
    "adapter/packagemanager/R5cVisibilityProbe.java": """package adapter.packagemanager;
import adapter.activity.D2OperationPermission;
import adapter.core.GmsM403Runtime;
import android.os.Binder;
import android.os.Process;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.*;

public class R5cVisibilityProbe {
    static final String GMS = "com.google.android.gms";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String PEER = "com.app.peer";
    static final String SIBLING = "com.app.peer.sibling";
    static final int GMS_UID = 20010054;
    static final int PEER_UID = 20010200;
    static int checks;

    static void check(boolean ok, String msg) {
        checks++;
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    static BmsInstallationIdentity addPkg(String name, int uid, String pin) {
        BmsInstallationIdentity id = new BmsInstallationIdentity(name, uid, 100L, 100L, "/data/" + name, pin);
        GmsBmsCatalogue.rows.put(name, new GmsBmsCatalogue.Entry(id, true, 1L, pin));
        GmsModernMetadata.apks.put(name, new AndroidPackage(name));
        return id;
    }

    public static void main(String[] args) {
        GmsBmsCatalogue.rows.clear();
        GmsModernMetadata.apks.clear();

        BmsInstallationIdentity gmsId = addPkg(GMS, GMS_UID, GMS_PIN);
        BmsInstallationIdentity peerId = addPkg(PEER, PEER_UID, "peersig");
        // 228 unrelated packages, one of which declares QUERY_ALL and another declares a protected broadcast.
        for (int i = 0; i < 228; i++) {
            String p = "com.other.pkg" + i;
            addPkg(p, 20010300 + i, "sig" + i);
        }
        // Unrelated package with QUERY_ALL_PACKAGES and broad <queries>: must NEVER leak to PEER.
        GmsModernMetadata.apks.get("com.other.pkg10").reqPerms.add(GmsPackageVisibility.QUERY_ALL);
        GmsModernMetadata.apks.get("com.other.pkg10").queries.add("com.other.pkg0");
        GmsModernMetadata.apks.get("com.other.pkg10").targetSdk = 28;
        // Unrelated package #150 declares protected broadcasts.
        GmsModernMetadata.apks.get("com.other.pkg150").protectedBroadcasts.add("android.intent.action.BOOT_COMPLETED");
        GmsModernMetadata.apks.get("com.other.pkg150").protectedBroadcasts.add("android.intent.action.LOCKED_BOOT_COMPLETED");

        // Configure PEER query intents and libraries:
        AndroidPackage peerApk = GmsModernMetadata.apks.get(PEER);
        peerApk.queryActions.add("com.google.android.gms.ads.identifier.service.START");
        peerApk.queryActions.add("android.intent.action.BOOT_COMPLETED");
        peerApk.queryActions.add("com.example.UNPROTECTED_ACTION");
        peerApk.usesLibs.add("com.other.shared.lib");
        peerApk.usesOptLibs.add("com.other.opt.lib");

        // GMS matches via exported service (non-receiver -> must NOT scan all 230 APKs!).
        GmsModernMetadata.apks.get(GMS).serviceActions.add("com.google.android.gms.ads.identifier.service.START");
        // pkg1 matches ONLY via protected broadcast receiver -> MUST be denied (false)!
        GmsModernMetadata.apks.get("com.other.pkg1").receiverActions.add("android.intent.action.BOOT_COMPLETED");
        // pkg2 matches via unprotected broadcast receiver -> MUST be allowed (true)!
        GmsModernMetadata.apks.get("com.other.pkg2").receiverActions.add("com.example.UNPROTECTED_ACTION");
        // pkg7 has TWO protected broadcast actions on its receiver (tests AOSP IntentFilter.java:879 wildcard "*" size guard).
        GmsModernMetadata.apks.get("com.other.pkg7").receiverActions.add("android.intent.action.BOOT_COMPLETED");
        GmsModernMetadata.apks.get("com.other.pkg7").receiverActions.add("android.intent.action.LOCKED_BOOT_COMPLETED");
        // pkg3 provides required shared library; pkg4 provides optional shared library.
        GmsModernMetadata.apks.get("com.other.pkg3").libNames.add("com.other.shared.lib");
        GmsModernMetadata.apks.get("com.other.pkg4").libNames.add("com.other.opt.lib");

        Process.uid = GMS_UID;
        GmsM403Runtime.own = gmsId;
        android.app.ActivityThread.pkg = GMS;
        Binder.uid = PEER_UID;
        D2OperationPermission.peerPkg = PEER;
        var route = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true, 200);

        // 1. Negative query on 230-package device: O(1) reads & matches (NOT 52,900!).
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var view1 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(!view1.visible("com.other.pkg0"), "hidden pkg0 denied");
        check(GmsModernMetadata.readCalls <= 2, "hidden query reads <= 2, got " + GmsModernMetadata.readCalls);
        check(GmsModernMetadata.matchCalls <= 1, "hidden query matches <= 1, got " + GmsModernMetadata.matchCalls);

        // 2. Service-intent match on GMS: visible == true in O(1) with ZERO full-catalogue protectedBroadcasts scan!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var view2 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(view2.visible(GMS), "service-intent match on GMS visible");
        check(GmsModernMetadata.readCalls <= 2, "service-intent query reads <= 2 (no 230-APK scan), got " + GmsModernMetadata.readCalls);
        check(GmsModernMetadata.matchCalls == 2, "service-intent uses emptySet + allBlocked (2 calls), got " + GmsModernMetadata.matchCalls);

        // 3. Receiver-only match on protected broadcast MUST be denied (scans protectedBroadcasts)!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var view3 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(!view3.visible("com.other.pkg1"), "protected broadcast receiver MUST NOT grant visibility");
        check(GmsModernMetadata.readCalls >= 200, "protected broadcast scan inspected catalogue, got " + GmsModernMetadata.readCalls);

        // 4. Receiver-only match on unprotected broadcast MUST be allowed!
        var view4 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(view4.visible("com.other.pkg2"), "unprotected broadcast receiver grants visibility");

        // 5. Required and optional uses-library matches in O(1) with 0 componentsMatch calls!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var view5 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(view5.visible("com.other.pkg3"), "uses-library grants visibility");
        check(view5.visible("com.other.pkg4"), "uses-optional-library grants visibility");
        check(GmsModernMetadata.matchCalls == 0, "library matches skip componentsMatch, got " + GmsModernMetadata.matchCalls);

        // 6. admittedRemotePeerRecord on GMS uses O(1) reads and returns PRESENT; on hidden pkg0 returns ABSENT!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        BmsMinimalPackageRecord gmsRec = GmsPackageQueries.admittedRemotePeerRecord(GMS, route);
        check(gmsRec.status() == BmsMinimalPackageRecord.Status.PRESENT, "remote peer sees GMS");
        check(GmsModernMetadata.readCalls <= 2, "admittedRemotePeerRecord reads <= 2, got " + GmsModernMetadata.readCalls);
        BmsMinimalPackageRecord hidRec = GmsPackageQueries.admittedRemotePeerRecord("com.other.pkg0", route);
        check(hidRec.status() == BmsMinimalPackageRecord.Status.ABSENT, "remote peer hidden pkg0 -> ABSENT");

        // 7. Remote peer identity drift during visible() MUST throw SecurityException!
        var origPeerRow = GmsBmsCatalogue.rows.get(PEER);
        var viewDrift = new GmsPackageQueries.View(peerId, true, true, 200);
        BmsInstallationIdentity replacedPeer = new BmsInstallationIdentity(PEER, PEER_UID, 999L, 999L, "/data/peer2", "peersig");
        GmsBmsCatalogue.rows.put(PEER, new GmsBmsCatalogue.Entry(replacedPeer, true, 2L, "peersig"));
        boolean driftCaught = false;
        try {
            viewDrift.visible(GMS);
        } catch (SecurityException expected) {
            driftCaught = true;
        }
        check(driftCaught, "remote peer identity drift throws SecurityException");
        GmsBmsCatalogue.rows.put(PEER, origPeerRow);

        // 8. visibleInSnapshot enforces identical semantics AND caches protectedBroadcasts once across full scan!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var viewSnap = new GmsPackageQueries.View(peerId, true, true, 200);
        check(!viewSnap.visibleInSnapshot("com.other.pkg0"), "snapshot hidden pkg0 denied");
        check(viewSnap.visibleInSnapshot(GMS), "snapshot GMS service match allowed");
        check(!viewSnap.visibleInSnapshot("com.other.pkg1"), "snapshot protected broadcast receiver denied");
        check(viewSnap.visibleInSnapshot("com.other.pkg2"), "snapshot unprotected broadcast receiver allowed");
        check(viewSnap.visibleInSnapshot("com.other.pkg3"), "snapshot uses-library allowed");
        int readsAfterFirstPb = GmsModernMetadata.readCalls;
        check(!viewSnap.visibleInSnapshot("com.other.pkg1"), "second snapshot protected broadcast check denied");
        check(GmsModernMetadata.readCalls == readsAfterFirstPb, "snapshot reuses cachedProtectedBroadcasts without re-reading");
        check(GmsModernMetadata.matchCalls <= 15, "snapshot matchCalls bounded, got " + GmsModernMetadata.matchCalls);

        // 9. Shared-UID sibling union (queriesPackages / QUERY_ALL / targetSdk<30) works for SAME UID only!
        addPkg(SIBLING, PEER_UID, "peersig");
        GmsModernMetadata.apks.get(SIBLING).queries.add("com.other.pkg5");
        var viewSib1 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(viewSib1.visible("com.other.pkg5"), "shared-UID sibling <queries> visible");
        check(!viewSib1.visible("com.other.pkg6"), "shared-UID sibling does not expose unqueried pkg6");
        check(viewSib1.visibleInSnapshot("com.other.pkg5"), "snapshot shared-UID sibling <queries> visible");
        check(!viewSib1.visibleInSnapshot("com.other.pkg6"), "snapshot unqueried pkg6 hidden");
        GmsModernMetadata.apks.get(SIBLING).reqPerms.add(GmsPackageVisibility.QUERY_ALL);
        var viewSib2 = new GmsPackageQueries.View(peerId, true, true, 200);
        check(viewSib2.visible("com.other.pkg6"), "shared-UID sibling QUERY_ALL grants visibility");
        GmsBmsCatalogue.rows.remove(SIBLING);
        GmsModernMetadata.apks.remove(SIBLING);

        // 10. buildPolicy() is O(|sameUid| * N), NEVER O(N^2) = 52,900, and matches target-scoped visible()!
        GmsModernMetadata.readCalls = 0;
        GmsModernMetadata.matchCalls = 0;
        var viewPol = new GmsPackageQueries.View(peerId, true, true, 200);
        // Invoke private buildPolicy() via reflection to test it directly as well as via visible().
        try {
            var m = GmsPackageQueries.View.class.getDeclaredMethod("buildPolicy");
            m.setAccessible(true);
            m.invoke(viewPol);
        } catch (Exception e) {
            throw new AssertionError("buildPolicy reflection failed", e);
        }
        check(GmsModernMetadata.matchCalls <= 500, "buildPolicy matchCalls O(N) <= 500 (not 52900!), got " + GmsModernMetadata.matchCalls);
        check(!viewPol.visible("com.other.pkg0"), "policy: pkg0 hidden");
        check(viewPol.visible(GMS), "policy: GMS visible");
        check(!viewPol.visible("com.other.pkg1"), "policy: protected broadcast receiver hidden");
        check(viewPol.visible("com.other.pkg2"), "policy: unprotected broadcast receiver visible");
        check(viewPol.visible("com.other.pkg3"), "policy: uses-library visible");
        check(viewPol.visible("com.other.pkg4"), "policy: uses-optional-library visible");

        // 11. Cross-user query denied.
        var crossView = new GmsPackageQueries.View(peerId, true, true, 201);
        check(!crossView.visible(GMS), "cross-user target denied");
        check(!crossView.visibleInSnapshot(GMS), "snapshot cross-user target denied");

        // 12. Wildcard "*" query against a receiver with 2 protected broadcasts MUST stay denied
        // (guards IntentFilter.java:879 mActions.size() > ignoreActions.size() -> allBlocked.size() == Integer.MAX_VALUE).
        peerApk.queryActions.add("*");
        var viewWild = new GmsPackageQueries.View(peerId, true, true, 200);
        check(!viewWild.visible("com.other.pkg7"), "wildcard query on 2-action protected broadcast receiver MUST be denied");
        check(!viewWild.visibleInSnapshot("com.other.pkg7"), "snapshot wildcard query on 2-action protected broadcast receiver MUST be denied");
        peerApk.queryActions.remove("*");

        System.out.println("R5C_VISIBILITY_SCALABILITY_PASS checks=" + checks);
    }
}
""",
}

# Targeted mutants; (id, old, new, occurrence_index_1based)
MUTANTS = [
    (
        "R5C_M1_visible_drops_uid_filter",
        "                            if(m.identity.uid!=self.uid)continue;",
        "                            if(false)continue;",
        1,
    ),
    (
        "R5C_M2_visible_skips_protected_broadcasts",
        "                                if(GmsModernMetadata.componentsMatch(apk,targetApk,allBlocked)){\n"
        "                                    visible=true;\n"
        "                                    break;\n"
        "                                }",
        "                                if(true){\n"
        "                                    visible=true;\n"
        "                                    break;\n"
        "                                }",
        1,
    ),
    (
        "R5C_M3_visible_allblocked_false",
        "                            @Override public boolean contains(Object o){return o instanceof String;}",
        "                            @Override public boolean contains(Object o){return false;}",
        1,
    ),
    (
        "R5C_M4_visible_skips_uses_library",
        "                            if(!Collections.disjoint(apk.getUsesLibraries(),targetApk.getLibraryNames())",
        "                            if(false",
        1,
    ),
    (
        "R5C_M5_visible_skips_shared_uid_queries",
        "                            if(!isSelf&&(apk.getTargetSdkVersion()<30",
        "                            if(false&&(apk.getTargetSdkVersion()<30",
        1,
    ),
    (
        "R5C_M6_visible_false_match_admits",
        "                            if(GmsModernMetadata.componentsMatch(apk,targetApk,Collections.emptySet())){",
        "                            if(true){",
        1,
    ),
    (
        "R5C_M7_visible_skips_remote_recheck",
        "            if(remote)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName,m403Enabled));",
        "            if(false)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName,m403Enabled));",
        1,
    ),
    (
        "R5C_M8_snapshot_skips_protected_broadcasts",
        "                    if(GmsModernMetadata.componentsMatch(apk,targetApk,allBlocked))return true;",
        "                    if(true)return true;",
        1,
    ),
    (
        "R5C_M9_snapshot_drops_uid_filter",
        "                if(m.identity.uid!=self.uid)continue;",
        "                if(false)continue;",
        1,
    ),
    (
        "R5C_M10_buildpolicy_reverts_on2",
        "                if(e.identity.uid==self.uid){",
        "                if(true){",
        1,
    ),
    (
        "R5C_M11_allblocked_small_size",
        "                            @Override public int size(){return Integer.MAX_VALUE;}",
        "                            @Override public int size(){return 1;}",
        1,
    ),
]


def verify_bms_provision_patch() -> None:
    patch_rel = "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.android-provision.cpp.patch"
    patch_path = ROOT / "src/ohos_patches" / patch_rel
    assert patch_path.is_file(), f"missing BMS patch: {patch_path}"
    patch_text = patch_path.read_text()
    assert "+        if (bundleInfo.applicationInfo.bundleType == BundleType::APP_ANDROID) {" in patch_text
    assert "+    if (innerBundleInfo.GetApplicationBundleType() == BundleType::APP_ANDROID) {" in patch_text
    apply_sh = (ROOT / "build/inner/apply_ohos_patches.sh").read_text()
    assert f'"{patch_rel}"' in apply_sh, "BMS patch not registered in apply_ohos_patches.sh"


def replace_nth(text: str, old: str, new: str, nth: int) -> str:
    idx = -1
    start = 0
    for _ in range(nth):
        idx = text.find(old, start)
        if idx < 0:
            raise AssertionError(f"anchor occurrence {nth} not found: {old!r}")
        start = idx + len(old)
    return text[:idx] + new + text[idx + len(old):]


def run_case(queries_src: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory(prefix="r5c_vis_") as td:
        d = Path(td)
        src = d / "src"
        out = d / "out"
        out.mkdir()
        for rel, content in STUBS.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        for rel, text in (
            (QUERIES_REL, queries_src),
            (TRUST_REL, (ROOT / TRUST_REL).read_text()),
            (ID_REL, (ROOT / ID_REL).read_text()),
            (VIS_REL, (ROOT / VIS_REL).read_text()),
        ):
            p = src / "adapter/packagemanager" / Path(rel).name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        javas = [str(p) for p in sorted(src.rglob("*.java"))]
        cp = subprocess.run(["javac", "-d", str(out)] + javas, capture_output=True, text=True)
        if cp.returncode != 0:
            raise RuntimeError(f"javac failed:\n{cp.stdout}\n{cp.stderr}")
        return subprocess.run(
            ["java", "-cp", str(out), "adapter.packagemanager.R5cVisibilityProbe"],
            capture_output=True,
            text=True,
            timeout=30,
        )


def main() -> int:
    verify_bms_provision_patch()
    queries_orig = (ROOT / QUERIES_REL).read_text()
    res = run_case(queries_orig)
    if res.returncode != 0 or "R5C_VISIBILITY_SCALABILITY_PASS" not in res.stdout:
        print("BASELINE FAILED:", res.stdout, res.stderr, file=sys.stderr)
        return 1
    print(res.stdout.strip())
    if "--selftest-mutations" not in sys.argv:
        return 0
    killed = 0
    for name, old, new, nth in MUTANTS:
        mutated = replace_nth(queries_orig, old, new, nth)
        mres = run_case(mutated)
        if mres.returncode == 0 and "R5C_VISIBILITY_SCALABILITY_PASS" in mres.stdout:
            print(f"SURVIVED: {name}", file=sys.stderr)
            return 1
        killed += 1
        print(f"[KILLED] {name}")
    print(f"R5C_HOST_TEST_PASS mutants_killed={killed}/{len(MUTANTS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
