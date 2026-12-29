/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import adapter.core.GmsM403Runtime;
import android.content.pm.PackageManager;
import android.os.Process;
import android.os.UserHandle;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Fresh installed metadata + modern <queries>, shared by PM/provider/receiver consumers. */
final class GmsPackageQueries {
    static final String[] CORE_PACKAGES = {
        "com.google.android.gms", "com.google.android.gsf", "com.android.vending"
    };
    private static boolean core(String name) {
        return name.equals("com.google.android.gms")||name.equals("com.google.android.gsf")||name.equals("com.android.vending");
    }
    static boolean isCorePackage(String name) {
        return name != null && core(name);
    }
    private static boolean isSignedCorePin(String name, GmsBmsCatalogue.Entry entry) {
        String pin = GmsPackageTrust.corePin(name);
        return pin != null && entry != null && pin.equals(entry.fingerprint);
    }
    /** OH Constants::BASE_USER_RANGE, the scale of the users BMS reports (oh_bundle_mgr_client.cpp). */
    private static final int OH_BASE_USER_RANGE = 200000;
    /** Tracks foreign core packages already pre-warmed into FOREIGN_CACHE to skip redundant prewarm-only IPCs. */
    private static final Set<String> PREWARMED_FOREIGN_CORES = java.util.concurrent.ConcurrentHashMap.newKeySet();
    /**
     * Strictly thread-scoped local core catalogue snapshot active ONLY inside
     * {@link PackageManagerAdapter#getInstalledPackages} (and its worker threads) before
     * {@link View#requireSnapshotCurrent()} re-verifies the full catalogue.
     */
    private static final ThreadLocal<View> INSTALLED_CATALOGUE_SCOPE = new ThreadLocal<>();

    static View enterInstalledCatalogueScope(View view) {
        View previous = INSTALLED_CATALOGUE_SCOPE.get();
        if (view != null && view.complete && !view.remote && view.self != null
                && view.self.uid == Process.myUid() && core(view.self.packageName)) {
            INSTALLED_CATALOGUE_SCOPE.set(view);
        }
        return previous;
    }

    static void exitInstalledCatalogueScope(View previous) {
        if (previous == null) {
            INSTALLED_CATALOGUE_SCOPE.remove();
        } else {
            INSTALLED_CATALOGUE_SCOPE.set(previous);
        }
    }

    static boolean installedCatalogueRecordCandidate(PackageManagerAdapter.PackageReadRoute route) {
        return route != null && route.admitted() && !route.hasTargetUser()
                && INSTALLED_CATALOGUE_SCOPE.get() != null
                && android.os.Binder.getCallingUid() == Process.myUid()
                && android.os.Binder.getCallingPid() == Process.myPid()
                && adapter.activity.D2OperationPermission.authenticatedPackage() == null;
    }

    static BmsMinimalPackageRecord installedCatalogueRecord(
            String packageName, PackageManagerAdapter.PackageReadRoute route) {
        if (packageName == null || packageName.isEmpty() || !installedCatalogueRecordCandidate(route)) {
            return null;
        }
        View view = INSTALLED_CATALOGUE_SCOPE.get();
        if (view == null || !view.complete || view.remote || view.m403Enabled != route.m403()
                || view.self == null || view.self.uid != Process.myUid()
                || !core(view.self.packageName) || view.self.packageName.equals(packageName)) {
            return null;
        }
        GmsBmsCatalogue.Entry entry = view.entries.get(packageName);
        if (entry == null || entry.identity == null || !packageName.equals(entry.identity.packageName)) {
            return null;
        }
        int expectedUser = Process.myUid() / OH_BASE_USER_RANGE;
        if (entry.identity.uid < 0 || entry.identity.uid / OH_BASE_USER_RANGE != expectedUser
                || entry.versionCode < 0 || entry.versionCode > 0xffffffffL) {
            return null;
        }
        String path = entry.identity.codePath;
        if (path == null || !path.startsWith("/") || path.indexOf('\0') >= 0
                || !java.nio.file.Path.of(path).normalize().toString().equals(path)) {
            return null;
        }
        return new BmsMinimalPackageRecord(
                BmsMinimalPackageRecord.Status.PRESENT, entry.identity, entry.enabled, entry.versionCode);
    }
    private static final class ForeignCoreAbsentException extends IllegalStateException {
        private static final long serialVersionUID = 1L;
        ForeignCoreAbsentException() { super("Foreign core installation unverified"); }
    }

    static final class View {
        final BmsInstallationIdentity self;
        final int user;
        final int targetUser;
        final boolean remote;
        final Map<String,GmsBmsCatalogue.Entry> entries=new LinkedHashMap<>();
        final Map<String,AndroidPackage> metadata=new HashMap<>();
        final boolean complete;
        GmsPackageVisibility policy;
        private Set<String> cachedProtectedBroadcasts;
        final GmsBmsCatalogue catalogue;
        final boolean m403Enabled;
        final boolean d2Enabled;
        boolean foreignCoreUnreadable;
        View(){this(null, adapter.core.GmsM403Flags.anyEnabled(), false, PackageManagerAdapter.PackageReadRoute.CALLER_USER);}
        View(BmsInstallationIdentity peer){this(peer, adapter.core.GmsM403Flags.anyEnabled(), false, PackageManagerAdapter.PackageReadRoute.CALLER_USER);}
        View(BmsInstallationIdentity peer, boolean m403Enabled) {this(peer, m403Enabled, false, PackageManagerAdapter.PackageReadRoute.CALLER_USER);}
        View(BmsInstallationIdentity peer, boolean m403Enabled, boolean d2Enabled) {this(peer, m403Enabled, d2Enabled, PackageManagerAdapter.PackageReadRoute.CALLER_USER);}
        View(BmsInstallationIdentity peer, boolean m403Enabled, boolean d2Enabled, int targetUser) {
            this(peer, m403Enabled, d2Enabled, targetUser, false);
        }
        private View(BmsInstallationIdentity peer, boolean m403Enabled, boolean d2Enabled, int targetUser, boolean preVerifiedLocalSelf) {
            this.m403Enabled=m403Enabled;
            this.d2Enabled=d2Enabled;
            remote=!preVerifiedLocalSelf&&peer!=null;self=(remote||preVerifiedLocalSelf)?peer:GmsM403Runtime.principal(m403Enabled);user=UserHandle.getUserId(self.uid);
            this.targetUser=targetUser==PackageManagerAdapter.PackageReadRoute.CALLER_USER?user:targetUser;
            if(remote){
                if(self.uid!=android.os.Binder.getCallingUid()||!self.packageName.equals(adapter.activity.D2OperationPermission.authenticatedPackage()))throw new SecurityException("Unproven peer view");
                catalogue=GmsBmsCatalogue.current(m403Enabled);complete=true;
                for(GmsBmsCatalogue.Entry entry:catalogue.all())entries.put(entry.identity.packageName,entry);
                GmsBmsCatalogue.Entry own=entries.get(self.packageName);if(own==null)throw new SecurityException("Peer absent");self.requireSame(own.identity);
                return;
            }
            if(self.uid!=Process.myUid())throw new SecurityException("Unproven package caller");
            if(core(self.packageName)) {
                catalogue=GmsBmsCatalogue.current(m403Enabled);complete=true;
                for(GmsBmsCatalogue.Entry e:catalogue.all())entries.put(e.identity.packageName,e);
            } else {
                catalogue=null;complete=false;
                entries.put(self.packageName,known(self.packageName));

            }
        }
        AndroidPackage parsed(String name) {
            AndroidPackage found=metadata.get(name);if(found!=null)return found;
            GmsBmsCatalogue.Entry e=entries.get(name);if(e==null)throw new IllegalStateException("Package not in admitted view");
            boolean foreignCore=!complete&&d2Enabled&&core(name)&&!self.packageName.equals(name);
            found=foreignCore
                    ?GmsModernMetadata.readPinnedForeign(e.identity,e.versionCode,()->requireEntryCurrent(e))
                    :GmsModernMetadata.read(e.identity,()->requireEntryCurrent(e));
            metadata.put(name,found);return found;
        }
        private GmsBmsCatalogue.Entry discoverSignedCore(String name) {
            PackageManagerAdapter.D2Installation installed = PackageManagerAdapter.d2DiscoverInstallation(name);
            // BMS reports OH users (uid / OH_BASE_USER_RANGE); `user` is the AOSP UserHandle user, a different scale.
            int ohUser = self.uid / OH_BASE_USER_RANGE;
            if (installed == null || !name.equals(installed.bundle()) || installed.uid() < 0
                    || installed.user() != ohUser || installed.uid() / OH_BASE_USER_RANGE != ohUser
                    || installed.token() == 0
                    || installed.codePath() == null || installed.codePath().isEmpty()
                    || installed.fingerprint() == null || installed.fingerprint().isEmpty()) {
                return null;
            }
            // OHBundleMgrClient::getD2Installation returns nothing for a disabled bundle (applicationInfo.enabled), and
            // every query and its re-check discover again, so a disabled or removed core package is invisible at once.
            BmsInstallationIdentity id = new BmsInstallationIdentity(
                    installed.bundle(), installed.uid(), installed.installTime(),
                    installed.updateTime(), installed.codePath(), installed.fingerprint());
            GmsBmsCatalogue.Entry entry = new GmsBmsCatalogue.Entry(id, true, installed.version(), installed.fingerprint());
            return isSignedCorePin(name, entry) ? entry : null;
        }
        GmsBmsCatalogue.Entry knownTarget(String name) {
            if (!complete && d2Enabled && core(name) && !self.packageName.equals(name)) {
                GmsBmsCatalogue.Entry entry = discoverSignedCore(name);
                if (entry == null) throw new ForeignCoreAbsentException();
                return entry;
            }
            return known(name);
        }
        void requireEntryCurrent(GmsBmsCatalogue.Entry entry) {
            if(catalogue!=null) {
                // Complete catalogue views already capture a fresh GmsBmsCatalogue.current() snapshot
                // on construction and re-verify the entire snapshot via requireSnapshotCurrent() after
                // scanning; avoid O(N^2) GetBundleInfosV9 IPCs per package inside catalogue scans.
                GmsBmsCatalogue.Entry now=catalogue.get(entry.identity.packageName);
                if(now==null||now.enabled!=entry.enabled)throw new SecurityException("Catalogue owner/enable changed");
                entry.identity.requireSame(now.identity);
            } else if (d2Enabled && !self.packageName.equals(entry.identity.packageName) && core(entry.identity.packageName)) {
                GmsBmsCatalogue.Entry now = discoverSignedCore(entry.identity.packageName);
                if (now == null) throw new SecurityException("Foreign core installation changed");
                entry.identity.requireSame(now.identity);
            } else entry.identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(entry.identity.packageName));
        }
        boolean visible(String name) {
            if(name==null||name.isEmpty())return false;
            if(targetUser!=user)return false;
            if(self.packageName.equals(name))return true;
            GmsBmsCatalogue.Entry target=entries.get(name);
            if(!complete) {
                AndroidPackage own=parsed(self.packageName);
                if(!own.getQueriesPackages().contains(name)) {
                    if(!d2Enabled||!core(name)) {
                        if(own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL))throw new IllegalStateException("CALLER_NOT_ADMITTED_FOR_BULK_CATALOGUE");
                        return false;
                    }
                    if(target==null){target=knownTarget(name);entries.put(name,target);}
                    requireEntryCurrent(target);
                    AndroidPackage targetApk=parsed(name);
                    // Only a pinned, force-queryable core package is visible without <queries><package>. No
                    // component-match admission here: it needs the platform's protected-broadcast set, which this
                    // view does not have (a receiver for a system broadcast would otherwise grant visibility).
                    if(!(targetApk.isForceQueryable()&&isSignedCorePin(name,target))) {
                        entries.remove(name,target);
                        return false;
                    }
                    return true;
                }
                if(target==null){target=knownTarget(name);entries.put(name,target);}
                requireEntryCurrent(target);return true;
            }
            if(target==null)return false;
            GmsBmsCatalogue.Entry calling=entries.get(self.packageName);
            if(calling==null||calling.identity.uid!=self.uid||calling.identity.installTime!=self.installTime){
                throw new SecurityException("Caller identity or installation changed");
            }
            boolean visible;
            if(target.identity.uid==self.uid){
                visible=true;
            }else{
                AndroidPackage own=parsed(self.packageName);
                if(own.getTargetSdkVersion()<30
                        ||own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)
                        ||own.getQueriesPackages().contains(name)){
                    visible=true;
                }else{
                    if(policy!=null){
                        visible=policy.canQuery(new GmsPackageVisibility.Caller(self.uid,user,self.packageName,self.installTime),targetUser,name);
                    }else{
                        visible=false;
                        AndroidPackage targetApk=null;
                        Set<String> protectedBroadcasts=null;
                        Set<String> allBlocked=new java.util.AbstractSet<String>() {
                            @Override public boolean contains(Object o){return o instanceof String;}
                            @Override public boolean isEmpty(){return false;}
                            @Override public int size(){return Integer.MAX_VALUE;}
                            @Override public java.util.Iterator<String> iterator(){return Collections.emptyIterator();}
                        };
                        for(GmsBmsCatalogue.Entry m:entries.values()){
                            if(m.identity.uid!=self.uid)continue;
                            boolean isSelf=self.packageName.equals(m.identity.packageName);
                            AndroidPackage apk=isSelf?own:parsed(m.identity.packageName);
                            if(!isSelf&&(apk.getTargetSdkVersion()<30
                                    ||apk.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)
                                    ||apk.getQueriesPackages().contains(name))){
                                visible=true;
                                break;
                            }
                            if(targetApk==null)targetApk=parsed(name);
                            if(!Collections.disjoint(apk.getUsesLibraries(),targetApk.getLibraryNames())
                                    ||!Collections.disjoint(apk.getUsesOptionalLibraries(),targetApk.getLibraryNames())){
                                visible=true;
                                break;
                            }
                            if(GmsModernMetadata.componentsMatch(apk,targetApk,Collections.emptySet())){
                                if(GmsModernMetadata.componentsMatch(apk,targetApk,allBlocked)){
                                    visible=true;
                                    break;
                                }
                                if(protectedBroadcasts==null){
                                    protectedBroadcasts=new HashSet<>();
                                    for(String pkg:entries.keySet())protectedBroadcasts.addAll(parsed(pkg).getProtectedBroadcasts());
                                }
                                if(GmsModernMetadata.componentsMatch(apk,targetApk,protectedBroadcasts)){
                                    visible=true;
                                    break;
                                }
                            }
                        }
                    }
                }
            }
            if(remote)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName,m403Enabled));else self.requireSame(GmsM403Runtime.principal(m403Enabled));
            return visible;
        }
        /** Snapshot-scoped visibility check for batch callers that verify {@link #requireSnapshotCurrent()} immediately after scanning. */
        boolean visibleInSnapshot(String name) {
            if(name==null||name.isEmpty())return false;
            if(targetUser!=user)return false;
            if(self.packageName.equals(name))return true;
            GmsBmsCatalogue.Entry target=entries.get(name);
            if(!complete)return visible(name);
            if(target==null)return false;
            GmsBmsCatalogue.Entry calling=entries.get(self.packageName);
            if(calling==null||calling.identity.uid!=self.uid||calling.identity.installTime!=self.installTime){
                throw new SecurityException("Caller identity or installation changed");
            }
            if(target.identity.uid==self.uid)return true;
            AndroidPackage own=parsed(self.packageName);
            if(own.getTargetSdkVersion()<30
                    ||own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)
                    ||own.getQueriesPackages().contains(name)){
                return true;
            }
            if(policy!=null){
                return policy.canQuery(new GmsPackageVisibility.Caller(self.uid,user,self.packageName,self.installTime),targetUser,name);
            }
            AndroidPackage targetApk=null;
            Set<String> allBlocked=new java.util.AbstractSet<String>() {
                @Override public boolean contains(Object o){return o instanceof String;}
                @Override public boolean isEmpty(){return false;}
                @Override public int size(){return Integer.MAX_VALUE;}
                @Override public java.util.Iterator<String> iterator(){return Collections.emptyIterator();}
            };
            for(GmsBmsCatalogue.Entry m:entries.values()){
                if(m.identity.uid!=self.uid)continue;
                boolean isSelf=self.packageName.equals(m.identity.packageName);
                AndroidPackage apk=isSelf?own:parsed(m.identity.packageName);
                if(!isSelf&&(apk.getTargetSdkVersion()<30
                        ||apk.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)
                        ||apk.getQueriesPackages().contains(name))){
                    return true;
                }
                if(targetApk==null)targetApk=parsed(name);
                if(!Collections.disjoint(apk.getUsesLibraries(),targetApk.getLibraryNames())
                        ||!Collections.disjoint(apk.getUsesOptionalLibraries(),targetApk.getLibraryNames())){
                    return true;
                }
                if(GmsModernMetadata.componentsMatch(apk,targetApk,Collections.emptySet())){
                    if(GmsModernMetadata.componentsMatch(apk,targetApk,allBlocked))return true;
                    if(cachedProtectedBroadcasts==null){
                        Set<String> pb=new HashSet<>();
                        for(String pkg:entries.keySet())pb.addAll(parsed(pkg).getProtectedBroadcasts());
                        cachedProtectedBroadcasts=pb;
                    }
                    if(GmsModernMetadata.componentsMatch(apk,targetApk,cachedProtectedBroadcasts))return true;
                }
            }
            return false;
        }
        private void buildPolicy() {
            List<GmsPackageVisibility.PackageFacts> facts=new ArrayList<>();
            Set<String> protectedBroadcasts=null;
            Set<String> allBlocked=new java.util.AbstractSet<String>() {
                @Override public boolean contains(Object o){return o instanceof String;}
                @Override public boolean isEmpty(){return false;}
                @Override public int size(){return Integer.MAX_VALUE;}
                @Override public java.util.Iterator<String> iterator(){return Collections.emptyIterator();}
            };
            for(GmsBmsCatalogue.Entry e:entries.values()) {
                final boolean visibilityFiltering;
                final Set<String> permissions;
                final Set<String> queriesPackages;
                final Set<String> componentTargets;
                final Set<String> libraries;
                if(e.identity.uid==self.uid){
                    AndroidPackage apk=parsed(e.identity.packageName);
                    visibilityFiltering=apk.getTargetSdkVersion()>=30;
                    permissions=new HashSet<>(apk.getRequestedPermissions());
                    queriesPackages=new HashSet<>(apk.getQueriesPackages());
                    componentTargets=new HashSet<>();
                    libraries=new HashSet<>();
                    for(GmsBmsCatalogue.Entry t:entries.values()) {
                        AndroidPackage targetApk=parsed(t.identity.packageName);
                        if(GmsModernMetadata.componentsMatch(apk,targetApk,Collections.emptySet())){
                            if(GmsModernMetadata.componentsMatch(apk,targetApk,allBlocked)){
                                componentTargets.add(t.identity.packageName);
                            }else{
                                if(protectedBroadcasts==null){
                                    protectedBroadcasts=new HashSet<>();
                                    for(String pkg:entries.keySet())protectedBroadcasts.addAll(parsed(pkg).getProtectedBroadcasts());
                                }
                                if(GmsModernMetadata.componentsMatch(apk,targetApk,protectedBroadcasts)){
                                    componentTargets.add(t.identity.packageName);
                                }
                            }
                        }
                        if(!Collections.disjoint(apk.getUsesLibraries(),targetApk.getLibraryNames())
                                ||!Collections.disjoint(apk.getUsesOptionalLibraries(),targetApk.getLibraryNames()))libraries.add(t.identity.packageName);
                    }
                }else{
                    visibilityFiltering=true;
                    permissions=Collections.emptySet();
                    queriesPackages=Collections.emptySet();
                    componentTargets=Collections.emptySet();
                    libraries=Collections.emptySet();
                }
                facts.add(new GmsPackageVisibility.PackageFacts(e.identity.uid,user,e.identity.packageName,
                        e.identity.installTime,false, // No authoritative force-queryable policy is available from BMS.
                        visibilityFiltering,permissions,queriesPackages,
                        componentTargets,Collections.emptySet(),libraries,Collections.emptySet()));
            }
            policy=new GmsPackageVisibility(facts);
        }
        void requireSnapshotCurrent() {
            if(remote)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName,m403Enabled));else self.requireSame(GmsM403Runtime.principal(m403Enabled));
            if(catalogue==null) {for(GmsBmsCatalogue.Entry e:entries.values())requireEntryCurrent(e);return;}
            GmsBmsCatalogue now=GmsBmsCatalogue.current(m403Enabled);
            if(now.all().size()!=entries.size())throw new SecurityException("Catalogue membership changed");
            for(GmsBmsCatalogue.Entry e:entries.values()){
                GmsBmsCatalogue.Entry n=now.get(e.identity.packageName);
                if(n==null||e.enabled!=n.enabled)throw new SecurityException("Catalogue membership/enable changed");
                e.identity.requireSame(n.identity);
            }
        }
        List<String> visibleNames() {
            if (!complete) return boundOwnNames();
            if (targetUser != user) { requireSnapshotCurrent(); return Collections.emptyList(); }
            List<String> result=new ArrayList<>();
            for(String name:entries.keySet())if(visibleInSnapshot(name))result.add(name);
            requireSnapshotCurrent();return result;
        }
    }
    private static GmsBmsCatalogue.Entry known(String name) {
        BmsInstallationIdentity identity=PackageManagerAdapter.d2InstalledIdentity(name);
        try {
            org.json.JSONObject record=new org.json.JSONObject(PackageManagerAdapter.gmsCommittedBundleInfo(name));
            org.json.JSONObject app=record.getJSONObject("applicationInfo");
            Object enabled=app.get("enabled");
            if(!(enabled instanceof Boolean))throw new IllegalStateException("Enabled state unknown");
            identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(name));
            return new GmsBmsCatalogue.Entry(identity,(Boolean)enabled,record.getLong("versionCode"),"");
        }catch(org.json.JSONException invalid){throw new IllegalStateException("Known package metadata unknown",invalid);}
    }
    static int peerUid(String name, long flags, int userId, PackageManagerAdapter.PackageReadRoute route) {
        String peer=adapter.activity.D2OperationPermission.authenticatedPackage();
        if(peer==null)throw new SecurityException("Unproven peer UID query");
        View view=new View(GmsPackageTrust.currentIdentity(peer,route.m403()), route.m403(), route.d2(), route.targetUser());
        if(!view.visible(name))return android.os.Process.INVALID_UID;
        GmsBmsCatalogue.Entry target = view.entries.get(name);
        if (target == null || UserHandle.getUserId(target.identity.uid) != userId) return Process.INVALID_UID;
        if ((flags & PackageManager.MATCH_SYSTEM_ONLY) != 0) {
            try {
                String apk = GmsModernMetadata.committedBase(target.identity).getPath();
                if (!AndroidPackageResolver.isSystemPartition(apk)) return Process.INVALID_UID;
            } catch (IllegalStateException | SecurityException unavailable) {
                return Process.INVALID_UID;
            }
        }
        view.requireSnapshotCurrent();
        return target.identity.uid;
    }
    static boolean isBoundOwnPackage(String name) {
        return name != null && !name.isEmpty() && name.equals(android.app.ActivityThread.currentPackageName());
    }

    private static List<String> boundOwnNames() {
        String own = android.app.ActivityThread.currentPackageName();
        return own == null || own.isEmpty() ? Collections.emptyList() : Collections.singletonList(own);
    }

    static boolean ordinaryProcess() {
        String prepared = GmsM403Runtime.preparedPackageName();
        String bound = android.app.ActivityThread.currentPackageName();
        return (prepared == null || !core(prepared)) && (bound == null || !core(bound));
    }

    /**
     * PR-M4b: whether this is a local non-core caller asking, under M403, D2 and visibility (PR-M4's gate), about a
     * core package other than itself:
     * the only case in which PR-M4 can make a foreign package visible, and whose package-manager reads take the
     * authenticated admitted route with {@link #admittedForeignRecord} as the record source. Decided from the caller's
     * package name only (no principal revalidation), so a core caller always keeps main's path.
     */
    static boolean foreignCoreCandidate(String name, PackageManagerAdapter.PackageReadRoute route) {
        if (name == null || name.isEmpty() || !route.m403() || !route.d2() || !route.visibility() || !core(name)
                || android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
            return false;
        }
        if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(Process.myUid())) {
            return false;
        }
        String caller = GmsM403Runtime.preparedPackageName();
        if (caller == null) caller = android.app.ActivityThread.currentPackageName();
        return caller != null && !core(caller) && !caller.equals(name);
    }

    /**
     * PR-M4b: the admitted-route record of a core package that PR-M4 admits to this local non-core caller right now:
     * PRESENT with the BMS-verified installation (pinned signer, caller's OH user; getD2Installation never returns a
     * disabled bundle) from the same View that decides its visibility, else ABSENT. Never throws: a read that races a
     * revocation answers "not found". Each call discovers again, so the admitted route's re-read after its parse is a
     * fresh verification.
     */
    static BmsMinimalPackageRecord admittedForeignRecord(String name, PackageManagerAdapter.PackageReadRoute route) {
        BmsMinimalPackageRecord absent = BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);
        if (!foreignCoreCandidate(name, route)) return absent;
        try {
            View view = new View(null, route.m403(), route.d2(), route.targetUser());
            if (!view.visible(name)) return absent;
            GmsBmsCatalogue.Entry target = view.entries.get(name);
            view.requireSnapshotCurrent();
            // Discovery never returns a disabled bundle (see above); a disabled entry is still never reported enabled.
            return target == null || !target.enabled ? absent
                    : new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, target.identity, true, target.versionCode);
        } catch (IllegalStateException | SecurityException unverified) {
            return absent;
        }
    }

    /** PR-M4b: an admitted-route read of an admitted foreign core package; unverifiable or changed -> not found. */
    static <T> T foreignCoreRead(java.util.function.Supplier<T> read, T notFound) {
        try {
            return read.get();
        } catch (IllegalStateException | SecurityException unverified) {
            return notFound;
        }
    }

    /**
     * Scoped remote D2 peer metadata lookup inside an admitted Triad host process:
     * only applies when an active SO_PEERPIDFD-authenticated D2OperationPermission scope
     * is bound to the calling UID/PID; never lends the host's privileged single-record BMS IPC.
     */
    static boolean remotePeerRecordCandidate(PackageManagerAdapter.PackageReadRoute route) {
        return route.admitted() && route.m403() && route.d2() && route.visibility()
                && android.os.Binder.getCallingUid() != android.os.Process.myUid()
                && adapter.activity.D2OperationPermission.authenticatedPackage() != null;
    }

    private static boolean sameD2Installation(PackageManagerAdapter.D2Installation a,
            PackageManagerAdapter.D2Installation b) {
        return a != null && b != null
                && a.bundle().equals(b.bundle())
                && a.uid() == b.uid()
                && a.user() == b.user()
                && a.token() == b.token()
                && a.installTime() == b.installTime()
                && a.updateTime() == b.updateTime()
                && a.version() == b.version()
                && a.codePath().equals(b.codePath())
                && a.fingerprint().equals(b.fingerprint());
    }

    /**
     * Single-bundle BMS verification for an authenticated remote D2 peer querying ITSELF
     * (never any foreign package). Preserves every P27 invariant (calling UID, same OH user,
     * target user, authenticated scope, host principal, and before/after TOCTOU re-check)
     * without transferring the full multi-hundred-app BMS catalogue across Binder on every
     * remote self-metadata lookup. Returns null when single-bundle discovery is absent
     * (e.g., disabled bundle or host fixture without single-bundle discovery), so callers
     * fail closed through the full {@link View}.
     */
    private static PackageManagerAdapter.D2Installation verifiedRemoteSelfInstallation(
            String peer, PackageManagerAdapter.PackageReadRoute route) {
        if (peer == null || peer.isEmpty() || !route.admitted() || !route.m403()
                || !route.d2() || !route.visibility()) {
            return null;
        }
        int callingUid = android.os.Binder.getCallingUid();
        if (callingUid < 0 || callingUid == Process.myUid()) return null;
        if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(callingUid)) {
            return null;
        }
        if (!peer.equals(adapter.activity.D2OperationPermission.authenticatedPackage())) {
            throw new SecurityException("Unproven peer view");
        }
        BmsInstallationIdentity hostBefore = GmsM403Runtime.principal(route.m403());
        int ohUser = hostBefore.uid / OH_BASE_USER_RANGE;
        if (callingUid / OH_BASE_USER_RANGE != ohUser) return null;
        PackageManagerAdapter.D2Installation first = PackageManagerAdapter.d2DiscoverInstallation(peer);
        if (first == null || first.uid() < 0) return null;
        if (!peer.equals(first.bundle()) || first.uid() != callingUid
                || first.user() != ohUser || first.uid() / OH_BASE_USER_RANGE != ohUser
                || first.token() == 0
                || first.codePath() == null || first.codePath().isEmpty()
                || first.fingerprint() == null || first.fingerprint().isEmpty()) {
            throw new SecurityException("Unproven peer view");
        }
        if (android.os.Binder.getCallingUid() != callingUid
                || !peer.equals(adapter.activity.D2OperationPermission.authenticatedPackage())) {
            throw new SecurityException("Unproven peer view");
        }
        hostBefore.requireSame(GmsM403Runtime.principal(route.m403()));
        PackageManagerAdapter.D2Installation second = PackageManagerAdapter.d2DiscoverInstallation(peer);
        if (!sameD2Installation(first, second)) {
            throw new SecurityException("Peer installation changed");
        }
        return first;
    }

    static boolean verifyRemoteSelfVisible(String peer, PackageManagerAdapter.PackageReadRoute route) {
        return verifiedRemoteSelfInstallation(peer, route) != null;
    }

    /**
     * Resolves a package's BMS minimal record strictly within the remote D2 peer's own
     * {@link View} visibility scope, re-verifying both peer identity and catalogue snapshot.
     */
    static BmsMinimalPackageRecord admittedRemotePeerRecord(String name, PackageManagerAdapter.PackageReadRoute route) {
        BmsMinimalPackageRecord denied = BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DENIED);
        BmsMinimalPackageRecord absent = BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);
        if (name == null || name.isEmpty() || !remotePeerRecordCandidate(route)) return denied;
        String peer = adapter.activity.D2OperationPermission.authenticatedPackage();
        if (peer == null) return denied;
        try {
            if (peer.equals(name)) {
                PackageManagerAdapter.D2Installation installed = verifiedRemoteSelfInstallation(peer, route);
                if (installed != null) {
                    BmsInstallationIdentity id = new BmsInstallationIdentity(
                            installed.bundle(), installed.uid(), installed.installTime(),
                            installed.updateTime(), installed.codePath(), installed.fingerprint());
                    return new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT,
                            id, true, installed.version());
                }
            }
            BmsInstallationIdentity peerId = GmsPackageTrust.currentIdentity(peer, route.m403());
            if (peerId.uid != android.os.Binder.getCallingUid()) return denied;
            View view = new View(peerId, route.m403(), route.d2(), route.targetUser());
            if (!view.visible(name)) {
                return absent;
            }
            GmsBmsCatalogue.Entry target = view.entries.get(name);
            view.requireSnapshotCurrent();
            return target == null ? absent
                    : new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT,
                            target.identity, target.enabled, target.versionCode);
        } catch (SecurityException revoked) {
            return denied;
        } catch (IllegalStateException unavailable) {
            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);
        }
    }

    /** PR-M4c: currently admitted foreign core installations for a local non-core caller under M403+D2+visibility. */
    static List<BmsMinimalPackageRecord> admittedForeignCoreRecords(PackageManagerAdapter.PackageReadRoute route) {
        if (!route.m403() || !route.d2() || !route.visibility()
                || android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
            return Collections.emptyList();
        }
        String caller = GmsM403Runtime.preparedPackageName();
        if (caller == null) caller = android.app.ActivityThread.currentPackageName();
        if (caller == null || core(caller)) return Collections.emptyList();
        List<BmsMinimalPackageRecord> out = new ArrayList<>(CORE_PACKAGES.length);
        for (String pkg : CORE_PACKAGES) {
            BmsMinimalPackageRecord rec = admittedForeignRecord(pkg, route);
            if (rec.status() == BmsMinimalPackageRecord.Status.PRESENT) out.add(rec);
        }
        return out;
    }

    /** PR-M4c: visible packages from a core caller's complete catalogue for implicit intent resolution. */
    static List<String> visibleCoreCataloguePackages(PackageManagerAdapter.PackageReadRoute route) {
        if (!route.m403() || !route.d2() || !route.visibility()
                || android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
            return Collections.emptyList();
        }
        String caller = GmsM403Runtime.preparedPackageName();
        if (caller == null) caller = android.app.ActivityThread.currentPackageName();
        if (caller == null || !core(caller)) return Collections.emptyList();
        try {
            View view = new View(null, route.m403(), route.d2(), route.targetUser());
            if (!view.complete || view.targetUser != view.user) return Collections.emptyList();
            List<String> out = new ArrayList<>();
            for (String pkg : view.entries.keySet()) {
                try {
                    if (view.visibleInSnapshot(pkg)) out.add(pkg);
                } catch (IllegalStateException | SecurityException skip) {
                    // Unreadable sibling catalogue entry must not abort unrelated visible entries.
                }
            }
            view.requireSnapshotCurrent();
            return out;
        } catch (IllegalStateException | SecurityException unverified) {
            return Collections.emptyList();
        }
    }

    /** PR-M4c: currently visible foreign core package names owning {@code uid} for a local non-core caller. */
    static List<String> admittedForeignCorePackagesForUid(int uid, PackageManagerAdapter.PackageReadRoute route) {
        if (uid < 0) return Collections.emptyList();
        List<String> out = new ArrayList<>();
        for (BmsMinimalPackageRecord rec : admittedForeignCoreRecords(route)) {
            if (rec.identity().uid == uid) out.add(rec.identity().packageName);
        }
        out.sort(String::compareTo);
        return out;
    }

    /**
     * PR-M4c: populate an incomplete local non-core View with currently visible, pinned, enabled core entries
     * so GmsProviderDirectory can resolve GMS/GSF/Vending authorities under D2+visibility+content.
     */
    static void populateAdmittedCoreEntries(View view, PackageManagerAdapter.PackageReadRoute route) {
        if (view == null || view.complete || view.remote || view.targetUser != view.user
                || !route.m403() || !route.d2() || !route.visibility()) {
            return;
        }
        // Pre-warm foreign core APK signature verifications in parallel across CPU cores into
        // GmsModernMetadata.FOREIGN_CACHE before running the authoritative serial view.visible() loop.
        List<GmsBmsCatalogue.Entry> prewarmTargets = new ArrayList<>(CORE_PACKAGES.length);
        for (String pkg : CORE_PACKAGES) {
            if (view.self.packageName.equals(pkg) || view.entries.containsKey(pkg)
                    || PREWARMED_FOREIGN_CORES.contains(pkg)) continue;
            try {
                GmsBmsCatalogue.Entry cand = view.knownTarget(pkg);
                if (cand != null && GmsModernMetadata.cachedVerifiedForeignSignerBytes(cand.identity, cand.versionCode) == null) {
                    prewarmTargets.add(cand);
                } else if (cand != null) {
                    PREWARMED_FOREIGN_CORES.add(pkg);
                }
            } catch (IllegalStateException | SecurityException ignored) {
                // Authoritative loop below records foreignCoreUnreadable / absence identically.
            }
        }
        Set<String> failedPrewarm = new HashSet<>();
        if (prewarmTargets.size() > 1) {
            final boolean[] failed = new boolean[prewarmTargets.size()];
            Thread[] workers = new Thread[prewarmTargets.size()];
            for (int i = 0; i < prewarmTargets.size(); i++) {
                final int idx = i;
                final GmsBmsCatalogue.Entry target = prewarmTargets.get(i);
                workers[i] = new Thread(() -> {
                    try {
                        GmsModernMetadata.readPinnedForeign(target.identity, target.versionCode,
                                () -> view.requireEntryCurrent(target));
                    } catch (Throwable unverified) {
                        // Fail closed: never retry after a verification or TOCTOU cluster-mutation failure.
                        failed[idx] = true;
                    }
                }, "gms-d2-core-prewarm-" + i);
                workers[i].setDaemon(true);
                workers[i].start();
            }
            for (Thread w : workers) {
                try {
                    w.join();
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
            for (int i = 0; i < prewarmTargets.size(); i++) {
                if (failed[i]) {
                    failedPrewarm.add(prewarmTargets.get(i).identity.packageName);
                } else {
                    PREWARMED_FOREIGN_CORES.add(prewarmTargets.get(i).identity.packageName);
                }
            }
        }
        for (String pkg : CORE_PACKAGES) {
            if (view.self.packageName.equals(pkg) || view.entries.containsKey(pkg)) continue;
            if (failedPrewarm.contains(pkg)) {
                view.entries.remove(pkg);
                view.foreignCoreUnreadable = true;
                continue;
            }
            try {
                if (!view.visible(pkg)) view.entries.remove(pkg);
            } catch (ForeignCoreAbsentException absent) {
                view.entries.remove(pkg);
            } catch (IllegalStateException | SecurityException unverified) {
                view.entries.remove(pkg);
                view.foreignCoreUnreadable = true;
            }
        }
    }

    /** PR-M4c: re-verify that an admitted foreign core provider owner is still enabled with the same identity. */
    static void requireAdmittedForeignCurrent(BmsInstallationIdentity identity,
            PackageManagerAdapter.PackageReadRoute route) {
        BmsMinimalPackageRecord current = admittedForeignRecord(identity.packageName, route);
        if (current.status() != BmsMinimalPackageRecord.Status.PRESENT || !current.enabled()) {
            throw new SecurityException("Foreign core provider owner disabled/unproven");
        }
        identity.requireSame(current.identity());
    }

    /**
     * Evaluates visibility for a batch of candidate packages for a local core caller against
     * ONE atomic BMS catalogue snapshot ({@link View} + {@link View#requireSnapshotCurrent()}),
     * eliminating O(N^2) GetBundleInfosV9 IPC amplification on multi-package queries while
     * preserving fail-closed semantics on snapshot drift or BMS unavailability.
     *
     * Returns {@code null} when the caller is not a local core package or the batch has
     * {@code <= 1} distinct candidates so callers fall back to per-package checks.
     */
    static Set<String> batchVisibleLocalCore(java.util.Collection<String> candidates,
            PackageManagerAdapter.PackageReadRoute route) {
        return batchVisibleLocalCore(candidates, route,
                adapter.activity.D2OperationPermission.authenticatedPackage() != null);
    }

    static Set<String> batchVisibleLocalCore(java.util.Collection<String> candidates,
            PackageManagerAdapter.PackageReadRoute route, boolean hasRemoteScope) {
        if (hasRemoteScope || candidates == null || candidates.size() <= 1
                || route == null || !route.visibility() || !route.m403()
                || android.os.Binder.getCallingUid() != Process.myUid()) {
            return null;
        }
        java.util.LinkedHashSet<String> unique = new java.util.LinkedHashSet<>(candidates.size());
        for (String name : candidates) {
            if (name != null && !name.isEmpty()) unique.add(name);
        }
        if (unique.size() <= 1) return null;
        String caller = GmsM403Runtime.preparedPackageName();
        if (caller == null) caller = android.app.ActivityThread.currentPackageName();
        if (caller == null || !core(caller)) return null;
        int callerUser = UserHandle.getUserId(Process.myUid());
        if (route.hasTargetUser() && route.targetUser() != callerUser) return Collections.emptySet();
        try {
            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());
            if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(self.uid)) {
                return Collections.emptySet();
            }
            if (!core(self.packageName)) return null;
            View view = new View(self, route.m403(), route.d2(), route.targetUser(), true);
            Set<String> visible = new HashSet<>(unique.size());
            for (String pkg : unique) {
                if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(pkg)) {
                    if (AndroidPackageResolver.canResolve(pkg, route)) visible.add(pkg);
                } else if (adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkg) != null) {
                    if (AndroidPackageResolver.verifiedPreinstalledApk(pkg)) visible.add(pkg);
                } else if (self.packageName.equals(pkg) || view.visible(pkg)) {
                    visible.add(pkg);
                }
            }
            view.requireSnapshotCurrent();
            return visible;
        } catch (IllegalStateException | SecurityException unverified) {
            return Collections.emptySet();
        }
    }

    /**
     * Enumerates all visible packages in a local core caller's complete catalogue for
     * {@code targetUser} using a single atomic {@link View} snapshot + re-verification.
     */
    static List<String> visibleCoreCatalogueForUser(PackageManagerAdapter.PackageReadRoute route,
            int targetUser, boolean hasRemoteScope) {
        if (hasRemoteScope || route == null || !route.visibility() || !route.m403()
                || android.os.Binder.getCallingUid() != Process.myUid()) {
            return Collections.emptyList();
        }
        String caller = GmsM403Runtime.preparedPackageName();
        if (caller == null) caller = android.app.ActivityThread.currentPackageName();
        if (caller == null || !core(caller)) return Collections.emptyList();
        int callerUser = UserHandle.getUserId(Process.myUid());
        if (targetUser != callerUser) return Collections.emptyList();
        try {
            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());
            if (!core(self.packageName) || UserHandle.getUserId(self.uid) != targetUser) {
                return Collections.emptyList();
            }
            View view = new View(self, route.m403(), route.d2(), targetUser, true);
            if (!view.complete || view.targetUser != view.user) return Collections.emptyList();
            List<String> out = new ArrayList<>();
            for (GmsBmsCatalogue.Entry e : view.entries.values()) {
                if (UserHandle.getUserId(e.identity.uid) == targetUser
                        && view.visibleInSnapshot(e.identity.packageName)) {
                    out.add(e.identity.packageName);
                }
            }
            view.requireSnapshotCurrent();
            return out;
        } catch (IllegalStateException | SecurityException unverified) {
            return Collections.emptyList();
        }
    }

    static boolean visible(String name, PackageManagerAdapter.PackageReadRoute route) {
        int callerUser = UserHandle.getUserId(Process.myUid());
        if (route.hasTargetUser() && route.targetUser() != callerUser) return false;
        if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(name)) return AndroidPackageResolver.canResolve(name, route);
        if (adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(name) != null) return AndroidPackageResolver.verifiedPreinstalledApk(name);
        try {
            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());
            if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(self.uid)) return false;
            if (self.packageName.equals(name)) return true;
            // Non-core callers can only query GMS core packages under M403+D2 via BMS-verified <queries> or a pinned force-queryable target.
            if (!core(self.packageName) && !(route.m403() && route.d2() && name != null && core(name))) return false;
            // Fast path for a local admitted core caller whose manifest already grants QUERY_ALL_PACKAGES,
            // explicit <queries><package>, or targetSdk < 30: verify the single target via GetBundleInfoV9
            // before and after instead of pulling two full-device GetBundleInfosV9 catalogues.
            if (route.admitted() && route.m403() && route.d2() && core(self.packageName)
                    && name != null && !name.isEmpty()
                    && (!route.hasTargetUser() || route.targetUser() == UserHandle.getUserId(self.uid))
                    && android.os.Binder.getCallingUid() == Process.myUid()
                    && adapter.activity.D2OperationPermission.authenticatedPackage() == null) {
                AndroidPackage own = GmsModernMetadata.read(self,
                        () -> self.requireSame(GmsM403Runtime.principal(route.m403())));
                if (own.getTargetSdkVersion() < 30
                        || own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)
                        || own.getQueriesPackages().contains(name)) {
                    BmsMinimalPackageRecord before = PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route);
                    if (before.status() == BmsMinimalPackageRecord.Status.PRESENT) {
                        boolean sameUser = UserHandle.getUserId(before.identity().uid) == UserHandle.getUserId(self.uid);
                        self.requireSame(GmsM403Runtime.principal(route.m403()));
                        BmsMinimalPackageRecord after = PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route);
                        if (after.status() != BmsMinimalPackageRecord.Status.PRESENT
                                || after.enabled() != before.enabled()) {
                            throw new SecurityException("Target package installation/enable changed");
                        }
                        before.identity().requireSame(after.identity());
                        return sameUser;
                    }
                    if (before.status() == BmsMinimalPackageRecord.Status.ABSENT) {
                        self.requireSame(GmsM403Runtime.principal(route.m403()));
                        BmsMinimalPackageRecord after = PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route);
                        if (after.status() == BmsMinimalPackageRecord.Status.ABSENT) return false;
                        throw new SecurityException("Target package installation changed");
                    }
                }
            }
            View view = new View(self, route.m403(), route.d2(), route.targetUser(), true);
            boolean visible = view.visible(name);
            view.requireSnapshotCurrent();
            return visible;
        } catch (IllegalStateException unverified) {
            if (!ordinaryProcess()) throw unverified;
            return isBoundOwnPackage(name);
        } catch (SecurityException revoked) {
            // PR-M4b: a foreign core package revoked or replaced during its admission check is not visible.
            if (foreignCoreCandidate(name, route)) return false;
            throw revoked;
        }
    }
}
