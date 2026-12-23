/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import adapter.contentprovider.GservicesProviderPolicy;
import adapter.core.GmsM403Runtime;
import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.ProviderInfo;
import com.android.internal.pm.pkg.component.ParsedProvider;
import java.util.ArrayList;
import java.util.List;

/** BMS-installed identities and real APK provider declarations, including user-disabled owners. */
public final class GmsProviderDirectory {
    private GmsProviderDirectory(){}
    public static final class Resolved {
        public final ProviderInfo info;
        public final BmsInstallationIdentity identity;
        public final boolean enabled;
        private boolean catalogueBacked;
        private boolean foreignCore;
        private long versionCode;
        private String matchedAuthority;
        private PackageManagerAdapter.PackageReadRoute route;
        private final boolean m403Enabled;
        private Resolved(ProviderInfo info,BmsInstallationIdentity identity,boolean enabled,boolean m403Enabled){this.info=info;this.identity=identity;this.enabled=enabled;this.m403Enabled=m403Enabled;}
        public void requireOwnerCurrent(){
            verifyOwnerCurrent(false);
        }
        public void requireEnabledCurrent(){
            if(!enabled)throw new SecurityException("Provider owner disabled/unproven");
            verifyOwnerCurrent(true);
            if(!AndroidPackageResolver.isEnabledNow(info))throw new SecurityException("Provider component disabled");
        }
        private void verifyOwnerCurrent(boolean requireEnabled){
            if(foreignCore){
                if(route==null)throw new SecurityException("Foreign core provider owner unproven");
                GmsPackageQueries.requireAdmittedForeignCurrent(identity,route);
                com.android.server.pm.pkg.AndroidPackage fresh=GmsModernMetadata.readPinnedForeign(
                        identity,versionCode,()->GmsPackageQueries.requireAdmittedForeignCurrent(identity,route));
                boolean declared=false;
                for(ParsedProvider d:fresh.getProviders()){
                    if(info.name.equals(d.getName())&&d.getAuthority()!=null
                            &&java.util.Arrays.asList(d.getAuthority().split(";")).contains(matchedAuthority)
                            &&d.isEnabled()==info.enabled){
                        declared=true;
                        break;
                    }
                }
                if(!declared)throw new SecurityException("Foreign core provider declaration changed");
            }else if(catalogueBacked){
                GmsBmsCatalogue.Entry current=GmsBmsCatalogue.current(m403Enabled).get(identity.packageName);
                if(current==null||(requireEnabled&&!current.enabled))throw new SecurityException("Provider owner disabled/unproven");
                identity.requireSame(current.identity);
            }else{
                identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
                if(requireEnabled){
                    if(!PackageManagerAdapter.gmsInstallationEnabled(identity.packageName))throw new SecurityException("Provider owner disabled");
                    identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
                }
            }
        }
    }
    private static final java.util.Set<String> PREWARMED_LEASES =
            java.util.concurrent.ConcurrentHashMap.newKeySet();

    private static void prewarmCompleteView(GmsPackageQueries.View view) {
        if (!view.complete || view.entries.size() < 8) return;
        List<GmsBmsCatalogue.Entry> targets = new ArrayList<>();
        for (GmsBmsCatalogue.Entry e : view.entries.values()) {
            if (view.targetUser != view.user
                    && android.os.UserHandle.getUserId(e.identity.uid) != view.targetUser) {
                continue;
            }
            if (!view.metadata.containsKey(e.identity.packageName)
                    && !PREWARMED_LEASES.contains(e.identity.leaseIdentity())) {
                targets.add(e);
            }
        }
        if (targets.size() < 4) return;
        if (PREWARMED_LEASES.size() > 1024) PREWARMED_LEASES.clear();
        int workers = Math.min(Math.max(4, Runtime.getRuntime().availableProcessors()), targets.size());
        java.util.concurrent.atomic.AtomicInteger next = new java.util.concurrent.atomic.AtomicInteger(0);
        Thread[] threads = new Thread[workers];
        for (int i = 0; i < workers; i++) {
            threads[i] = new Thread(() -> {
                for (;;) {
                    int idx = next.getAndIncrement();
                    if (idx >= targets.size()) return;
                    GmsBmsCatalogue.Entry entry = targets.get(idx);
                    try {
                        com.android.server.pm.pkg.AndroidPackage parsed =
                                GmsModernMetadata.read(entry.identity, () -> view.requireEntryCurrent(entry));
                        if (parsed != null) {
                            PREWARMED_LEASES.add(entry.identity.leaseIdentity());
                            synchronized (view.metadata) {
                                view.metadata.putIfAbsent(entry.identity.packageName, parsed);
                            }
                        }
                    } catch (RuntimeException ignored) {
                        // Serial caller view.parsed() re-runs and surfaces any real error deterministically.
                    }
                }
            }, "GmsMetaWarm-" + i);
            threads[i].setDaemon(true);
            threads[i].start();
        }
        for (Thread t : threads) {
            try {
                t.join();
            } catch (InterruptedException ie) {
                Thread.currentThread().interrupt();
                break;
            }
        }
    }

    private static boolean authorityMatches(String rawAuthority, String target) {
        if (rawAuthority == null || target == null) return false;
        for (String part : rawAuthority.split(";")) {
            if (target.equals(part.trim())) return true;
        }
        return false;
    }

    private static List<Resolved> records(GmsPackageQueries.View view,String authority,PackageManagerAdapter.PackageReadRoute route){
        prewarmCompleteView(view);
        List<Resolved> result=new ArrayList<>();
        for(GmsBmsCatalogue.Entry e:view.entries.values()){
            if(view.targetUser!=view.user&&android.os.UserHandle.getUserId(e.identity.uid)!=view.targetUser)continue;
            boolean foreignCore=!view.complete&&GmsPackageQueries.foreignCoreCandidate(e.identity.packageName,route);
            com.android.server.pm.pkg.AndroidPackage parsedPkg;
            if(foreignCore){
                try{parsedPkg=view.parsed(e.identity.packageName);}catch(IllegalStateException|SecurityException unreadable){view.foreignCoreUnreadable=true;continue;}
            }else{
                parsedPkg=view.parsed(e.identity.packageName);
            }
            for(ParsedProvider declaration:parsedPkg.getProviders()){
                if(!authorityMatches(declaration.getAuthority(),authority))continue;
                ProviderInfo info=new ProviderInfo();
                info.name=declaration.getName();info.packageName=e.identity.packageName;info.authority=declaration.getAuthority();
                info.splitName=declaration.getSplitName();
                info.processName=declaration.getProcessName();if(info.processName==null||info.processName.isEmpty())info.processName=info.packageName;
                info.exported=declaration.isExported();info.enabled=declaration.isEnabled();info.directBootAware=declaration.isDirectBootAware();
                info.readPermission=declaration.getReadPermission();info.writePermission=declaration.getWritePermission();info.grantUriPermissions=declaration.isGrantUriPermissions();
                info.forceUriPermissions=declaration.isForceUriPermissions();info.initOrder=declaration.getInitOrder();info.multiprocess=declaration.isMultiProcess();
                info.pathPermissions=declaration.getPathPermissions().toArray(new android.content.pm.PathPermission[0]);
                info.uriPermissionPatterns=declaration.getUriPermissionPatterns().toArray(new android.os.PatternMatcher[0]);info.metaData=new android.os.Bundle(declaration.getMetaData());
                ApplicationInfo app;
                if(view.complete){app=new ApplicationInfo(((com.android.internal.pm.parsing.pkg.AndroidPackageHidden)parsedPkg).toAppInfoWithoutState());}
                else if(foreignCore&&e.enabled){app=new ApplicationInfo(((com.android.internal.pm.parsing.pkg.AndroidPackageHidden)parsedPkg).toAppInfoWithoutState());app.sourceDir=GmsModernMetadata.committedBase(e.identity).getAbsolutePath();}
                else if(e.enabled){app=AndroidPackageResolver.getApplicationInfo(info.packageName,android.content.pm.PackageManager.GET_META_DATA,route);if(app==null)throw new IllegalStateException("Provider application metadata unavailable");}
                else{app=new ApplicationInfo();app.packageName=info.packageName;app.sourceDir=GmsModernMetadata.committedBase(e.identity).getAbsolutePath();}
                app.uid=e.identity.uid;app.enabled=e.enabled&&app.enabled;
                if(foreignCore){app=PackageManagerAdapter.redactApplicationInfoForRoute(app,route);}
                info.applicationInfo=app;
                // On Android 15+ (SDK >= 35), GservicesProvider and GoogleSettingsProvider migrated
                // from com.google.android.gsf into com.google.android.gms (AOSP 15+ / GrapheneOS
                // GsfParsingHooks). Treat those migrated authorities on a verified legacy pre-SDK-35
                // Google-signed GSF APK (versionCode < 35, targetSdkVersion < 35) as disabled so
                // GservicesProviderPolicy resolves cleanly to GMS while preserving fail-closed
                // COLLISION for any non-legacy, unverified, or spoofed peer.
                String gsfPin = GmsPackageTrust.corePin(GservicesProviderPolicy.GSF);
                boolean legacyGsfMigratedProvider = android.os.Build.VERSION.SDK_INT >= 35
                        && GservicesProviderPolicy.GSF.equals(e.identity.packageName)
                        && (GservicesProviderPolicy.GSERVICES.equals(authority)
                            || GservicesProviderPolicy.SETTINGS.equals(authority))
                        && e.versionCode > 0 && e.versionCode < 35
                        && parsedPkg.getTargetSdkVersion() > 0 && parsedPkg.getTargetSdkVersion() < 35
                        && gsfPin != null && gsfPin.equals(e.identity.signerFingerprint);
                boolean enabled = !legacyGsfMigratedProvider && e.enabled && AndroidPackageResolver.isEnabledNow(info);
                Resolved record=new Resolved(info,e.identity,enabled,view.m403Enabled);record.catalogueBacked=view.complete;record.foreignCore=foreignCore;record.versionCode=e.versionCode;record.matchedAuthority=authority;record.route=route;result.add(record);
            }
        }
        return result;
    }
    /** The ordinary acquisition facade may fold unavailable evidence for non-catalogue callers. */
    public static boolean ordinaryAcquisition() {
        return GmsPackageQueries.ordinaryProcess();
    }
    private static final class PublishBatch {
        final java.util.Map<String, Resolved> resolved;
        final BmsInstallationIdentity ownIdentity;
        PublishBatch(java.util.Map<String, Resolved> resolved, BmsInstallationIdentity ownIdentity) {
            this.resolved = resolved;
            this.ownIdentity = ownIdentity;
        }
    }
    private static final ThreadLocal<PublishBatch> PUBLISH_BATCH = new ThreadLocal<>();

    private static boolean isLegacyGsfMigratedProvider(
            GmsBmsCatalogue.Entry e, com.android.server.pm.pkg.AndroidPackage parsedPkg, String authority) {
        String gsfPin = GmsPackageTrust.corePin(GservicesProviderPolicy.GSF);
        return android.os.Build.VERSION.SDK_INT >= 35
                && GservicesProviderPolicy.GSF.equals(e.identity.packageName)
                && (GservicesProviderPolicy.GSERVICES.equals(authority)
                    || GservicesProviderPolicy.SETTINGS.equals(authority))
                && e.versionCode > 0 && e.versionCode < 35
                && parsedPkg.getTargetSdkVersion() > 0 && parsedPkg.getTargetSdkVersion() < 35
                && gsfPin != null && gsfPin.equals(e.identity.signerFingerprint);
    }

    /**
     * Pre-resolves a batch of authorities published together in a single
     * {@code publishContentProviders()} call against one atomic BMS catalogue
     * snapshot ({@code View} + single catalogue scan + {@code requireSnapshotCurrent()}
     * + live {@code requireOwnCommittedEnabled()}). Callers MUST invoke
     * {@link #verifyPublishBatchCommit()} after publishing and roll back on failure.
     */
    public static void openPublishBatch(java.util.Collection<String> authorities) {
        PUBLISH_BATCH.remove();
        if (authorities == null || authorities.size() <= 1) return;
        PackageManagerAdapter.PackageReadRoute route = PackageManagerAdapter.packageReadRoute();
        GmsPackageQueries.View view = new GmsPackageQueries.View(null, route.m403(), route.d2(), route.targetUser());
        if (view.targetUser != view.user) return;
        java.util.Set<String> wanted = new java.util.LinkedHashSet<>();
        for (String a : authorities) {
            if (a == null || a.isEmpty()) continue;
            if (android.os.Build.VERSION.SDK_INT < 35
                    && (GservicesProviderPolicy.GSERVICES.equals(a)
                        || GservicesProviderPolicy.SETTINGS.equals(a))) {
                continue;
            }
            wanted.add(a);
        }
        if (wanted.size() <= 1) return;
        if (!view.complete) {
            GmsPackageQueries.populateAdmittedCoreEntries(view, route);
        } else {
            prewarmCompleteView(view);
        }
        java.util.Map<String, List<Resolved>> byAuth = new java.util.HashMap<>(wanted.size());
        for (GmsBmsCatalogue.Entry e : view.entries.values()) {
            boolean foreignCore = !view.complete && GmsPackageQueries.foreignCoreCandidate(e.identity.packageName, route);
            com.android.server.pm.pkg.AndroidPackage parsedPkg;
            if (foreignCore) {
                try {
                    parsedPkg = view.parsed(e.identity.packageName);
                } catch (IllegalStateException | SecurityException unreadable) {
                    view.foreignCoreUnreadable = true;
                    continue;
                }
            } else {
                parsedPkg = view.parsed(e.identity.packageName);
            }
            ApplicationInfo cachedApp = null;
            for (ParsedProvider declaration : parsedPkg.getProviders()) {
                String rawAuth = declaration.getAuthority();
                if (rawAuth == null || rawAuth.isEmpty()) continue;
                for (String rawPart : rawAuth.split(";")) {
                    String part = rawPart.trim();
                    if (part.isEmpty() || !wanted.contains(part)) continue;
                    ProviderInfo info = new ProviderInfo();
                    info.name = declaration.getName();
                    info.packageName = e.identity.packageName;
                    info.authority = rawAuth;
                    info.splitName = declaration.getSplitName();
                    info.processName = declaration.getProcessName();
                    if (info.processName == null || info.processName.isEmpty()) info.processName = info.packageName;
                    info.exported = declaration.isExported();
                    info.enabled = declaration.isEnabled();
                    info.directBootAware = declaration.isDirectBootAware();
                    info.readPermission = declaration.getReadPermission();
                    info.writePermission = declaration.getWritePermission();
                    info.grantUriPermissions = declaration.isGrantUriPermissions();
                    info.forceUriPermissions = declaration.isForceUriPermissions();
                    info.initOrder = declaration.getInitOrder();
                    info.multiprocess = declaration.isMultiProcess();
                    info.pathPermissions = declaration.getPathPermissions().toArray(new android.content.pm.PathPermission[0]);
                    info.uriPermissionPatterns = declaration.getUriPermissionPatterns().toArray(new android.os.PatternMatcher[0]);
                    info.metaData = new android.os.Bundle(declaration.getMetaData());
                    if (cachedApp == null) {
                        ApplicationInfo app;
                        if (view.complete) {
                            app = new ApplicationInfo(
                                    ((com.android.internal.pm.parsing.pkg.AndroidPackageHidden) parsedPkg).toAppInfoWithoutState());
                        } else if (foreignCore && e.enabled) {
                            app = new ApplicationInfo(
                                    ((com.android.internal.pm.parsing.pkg.AndroidPackageHidden) parsedPkg).toAppInfoWithoutState());
                            app.sourceDir = GmsModernMetadata.committedBase(e.identity).getAbsolutePath();
                        } else if (e.enabled) {
                            app = AndroidPackageResolver.getApplicationInfo(
                                    info.packageName, android.content.pm.PackageManager.GET_META_DATA, route);
                            if (app == null) throw new IllegalStateException("Provider application metadata unavailable");
                        } else {
                            app = new ApplicationInfo();
                            app.packageName = info.packageName;
                            app.sourceDir = GmsModernMetadata.committedBase(e.identity).getAbsolutePath();
                        }
                        app.uid = e.identity.uid;
                        app.enabled = e.enabled && app.enabled;
                        if (foreignCore) {
                            app = PackageManagerAdapter.redactApplicationInfoForRoute(app, route);
                        }
                        cachedApp = app;
                    }
                    info.applicationInfo = new ApplicationInfo(cachedApp);
                    boolean enabled = !isLegacyGsfMigratedProvider(e, parsedPkg, part)
                            && e.enabled && AndroidPackageResolver.isEnabledNow(info);
                    Resolved record = new Resolved(info, e.identity, enabled, view.m403Enabled);
                    record.catalogueBacked = view.complete;
                    record.foreignCore = foreignCore;
                    record.versionCode = e.versionCode;
                    record.matchedAuthority = part;
                    record.route = route;
                    byAuth.computeIfAbsent(part, k -> new ArrayList<>()).add(record);
                }
            }
        }
        java.util.Map<String, Resolved> resolvedMap = new java.util.HashMap<>(wanted.size());
        for (String auth : wanted) {
            List<Resolved> allRecords = byAuth.get(auth);
            if (allRecords == null || allRecords.isEmpty()) continue;
            List<Resolved> visibleRecords = new ArrayList<>();
            for (Resolved r : allRecords) {
                if (view.visible(r.info.packageName)) visibleRecords.add(r);
            }
            if (visibleRecords.isEmpty()) continue;
            Resolved selected = null;
            if (GservicesProviderPolicy.GSERVICES.equals(auth)
                    || GservicesProviderPolicy.SETTINGS.equals(auth)) {
                if (view.foreignCoreUnreadable) continue;
                List<GservicesProviderPolicy.Provider> policy = new ArrayList<>();
                for (Resolved r : visibleRecords) {
                    policy.add(new GservicesProviderPolicy.Provider(
                            auth, r.info.packageName, r.info.name, r.info.processName,
                            r.identity.uid, view.targetUser, r.identity.installTime, r.enabled, true));
                }
                GservicesProviderPolicy.Resolution decision = GservicesProviderPolicy.resolve(
                        view.targetUser, auth, Boolean.TRUE, android.os.Build.VERSION.SDK_INT, policy);
                if (decision.status != GservicesProviderPolicy.Status.RESOLVED) continue;
                for (Resolved r : visibleRecords) {
                    if (r.enabled && r.info.name.equals(decision.provider.component)
                            && r.info.packageName.equals(decision.provider.packageName)) {
                        selected = r;
                    }
                }
                if (selected != null && selected.enabled) {
                    resolvedMap.put(auth, selected);
                }
                continue;
            }
            boolean collision = false;
            for (Resolved r : visibleRecords) {
                if (r.enabled) {
                    if (selected != null) {
                        if (selected.identity.packageName.equals(r.identity.packageName)
                                && selected.identity.uid == r.identity.uid) {
                            continue;
                        }
                        collision = true;
                        break;
                    }
                    selected = r;
                }
            }
            if (!collision && selected != null && selected.enabled
                    && !(view.foreignCoreUnreadable && selected.foreignCore)) {
                resolvedMap.put(auth, selected);
            }
        }
        view.requireSnapshotCurrent();
        requireOwnCommittedEnabled(view.self);
        if (!resolvedMap.isEmpty()) {
            PUBLISH_BATCH.set(new PublishBatch(resolvedMap, view.self));
        }
    }

    /** Re-verifies own-process committed enabled state live against BMS at the end of a publish batch. */
    public static void verifyPublishBatchCommit() {
        PublishBatch batch = PUBLISH_BATCH.get();
        if (batch != null) {
            requireOwnCommittedEnabled(batch.ownIdentity);
        }
    }

    public static void closePublishBatch() {
        PUBLISH_BATCH.remove();
    }

    private static void requireOwnCommittedEnabled(BmsInstallationIdentity identity) {
        String json = PackageManagerAdapter.gmsCommittedBundleInfo(identity.packageName);
        if (json != null && json.contains("\"fingerprint\"") && json.contains("\"installTime\"")) {
            try {
                org.json.JSONObject rec = new org.json.JSONObject(json);
                BmsInstallationIdentity current = new BmsInstallationIdentity(
                        rec.getString("name"), rec.getInt("uid"), rec.getLong("installTime"),
                        rec.getLong("updateTime"), rec.getString("codePath"), rec.getString("fingerprint"));
                identity.requireSame(current);
                Object enabled = rec.getJSONObject("applicationInfo").get("enabled");
                if (!(enabled instanceof Boolean)) throw new IllegalStateException("BMS enabled state unknown");
                if (!(Boolean) enabled) throw new SecurityException("Provider owner disabled");
                return;
            } catch (org.json.JSONException invalid) {
                throw new IllegalStateException("BMS installation metadata incomplete", invalid);
            }
        }
        identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
        if (!PackageManagerAdapter.gmsInstallationEnabled(identity.packageName)) {
            throw new SecurityException("Provider owner disabled");
        }
        identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
    }

    /** Observer authorization and publication require an enabled owner with current evidence. */
    public static Resolved requireResolved(String authority) {
        PublishBatch batch = PUBLISH_BATCH.get();
        if (batch != null) {
            Resolved pre = batch.resolved.remove(authority);
            if (pre != null) {
                if (!pre.enabled) throw new SecurityException("Provider owner disabled/unproven");
                if (pre.identity.uid == android.os.Process.myUid()
                        && pre.identity.equals(batch.ownIdentity)) {
                    if (!AndroidPackageResolver.isEnabledNow(pre.info)) {
                        throw new SecurityException("Provider component disabled");
                    }
                } else {
                    pre.requireEnabledCurrent();
                }
                return pre;
            }
        }
        try {
            Resolved owner = resolve(authority);
            if (owner == null) throw new SecurityException("Provider owner unavailable");
            if (!owner.enabled) throw new SecurityException("Provider owner disabled/unproven");
            if (!owner.catalogueBacked || owner.foreignCore) {
                owner.requireEnabledCurrent();
            } else if (!AndroidPackageResolver.isEnabledNow(owner.info)) {
                throw new SecurityException("Provider component disabled");
            }
            return owner;
        } catch (IllegalStateException unavailable) {
            throw new SecurityException("Provider owner evidence unavailable", unavailable);
        }
    }

    /** This view has no owner and cannot attest catalogue-wide absence. */
    public static final class IncompleteProviderCatalogue extends IllegalStateException {
        private static final long serialVersionUID = 1L;

        private IncompleteProviderCatalogue() {
            super("Provider ownership catalogue unknown");
        }
    }

    public static Resolved resolve(String authority){
        return resolveInternal(authority, PackageManagerAdapter.packageReadRoute(), true);
    }

    static Resolved resolve(String authority, PackageManagerAdapter.PackageReadRoute route){
        return resolveInternal(authority, route, false);
    }

    private static Resolved resolveInternal(String authority, PackageManagerAdapter.PackageReadRoute route, boolean rejectHiddenOwner){
        if(authority==null||authority.isEmpty())throw new IllegalArgumentException("Empty authority");
        GmsPackageQueries.View view=new GmsPackageQueries.View(null, route.m403(), route.d2(), route.targetUser());
        if(!view.complete)GmsPackageQueries.populateAdmittedCoreEntries(view,route);
        List<Resolved> allRecords=records(view,authority,route);Resolved selected=null;
        if(view.targetUser!=view.user&&allRecords.isEmpty())return null;
        if(!view.complete&&allRecords.isEmpty()){
            if("settings".equals(authority)&&view.targetUser==view.user
                    &&PackageManagerAdapter.bmsAttestsSettingsAbsent()){
                view.requireSnapshotCurrent();
                return null;
            }
            throw new IncompleteProviderCatalogue();
        }
        List<Resolved> records=new ArrayList<>();
        for(Resolved r:allRecords){
            if(view.visible(r.info.packageName))records.add(r);
        }
        if(!allRecords.isEmpty()&&records.isEmpty()){
            view.requireSnapshotCurrent();
            if(!rejectHiddenOwner)return null;
            selected=allRecords.get(0);
            if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");
        }
        if(GservicesProviderPolicy.GSERVICES.equals(authority)||GservicesProviderPolicy.SETTINGS.equals(authority)){
            List<GservicesProviderPolicy.Provider> policy=new ArrayList<>();
            for(Resolved r:records)policy.add(new GservicesProviderPolicy.Provider(authority,r.info.packageName,r.info.name,r.info.processName,r.identity.uid,view.targetUser,r.identity.installTime,r.enabled,true));
            Boolean switchValue=android.os.Build.VERSION.SDK_INT>=35?Boolean.TRUE:null;
            if(android.os.Build.VERSION.SDK_INT<35&&GservicesProviderPolicy.GSERVICES.equals(authority)){
                try{
                    Context app=ActivityThread.currentApplication();if(app==null&&ActivityThread.currentActivityThread()!=null)app=ActivityThread.currentActivityThread().getSystemContext();
                    if(app==null)throw new IllegalStateException("GServices context unavailable");
                    android.content.res.Resources res=app.getPackageManager().getResourcesForApplication(GservicesProviderPolicy.GMS);
                    int id=res.getIdentifier("enableGSFProvidersInGmsCore","bool",GservicesProviderPolicy.GMS);
                    if(id!=0)switchValue=res.getBoolean(id);
                }catch(android.content.pm.PackageManager.NameNotFoundException|android.content.res.Resources.NotFoundException unknown){throw new IllegalStateException("GServices resource configuration unknown",unknown);}
            }
            GservicesProviderPolicy.Resolution decision=GservicesProviderPolicy.resolve(view.targetUser,authority,switchValue,android.os.Build.VERSION.SDK_INT,policy);
            if(decision.status==GservicesProviderPolicy.Status.ABSENT){
                view.requireSnapshotCurrent();
                if(!records.isEmpty())throw new SecurityException("Android GServices declaration is not an admitted owner");
                return null;
            }
            if(decision.status!=GservicesProviderPolicy.Status.RESOLVED)throw new SecurityException("GServices owner resolution "+decision.status);
            for(Resolved r:records)if(r.enabled&&r.info.name.equals(decision.provider.component)&&r.info.packageName.equals(decision.provider.packageName))selected=r;
        }else{
            for(Resolved r:records)if(r.enabled){
                if(selected!=null){
                    if(selected.identity.packageName.equals(r.identity.packageName)&&selected.identity.uid==r.identity.uid)continue;
                    throw new SecurityException("Provider authority collision");
                }
                selected=r;
            }
        }
        if(selected==null&&!records.isEmpty())selected=records.get(0);
        view.requireSnapshotCurrent();
        if(selected!=null){
            if(view.foreignCoreUnreadable&&(selected.foreignCore||GservicesProviderPolicy.GSERVICES.equals(authority)||GservicesProviderPolicy.SETTINGS.equals(authority))){
                throw new SecurityException("Provider authority ambiguous with unreadable foreign core peer");
            }
            if(selected.enabled){
                if(selected.catalogueBacked&&!selected.foreignCore){
                    if(!AndroidPackageResolver.isEnabledNow(selected.info))throw new SecurityException("Provider component disabled");
                }else{
                    selected.requireEnabledCurrent();
                }
            }
        }
        return selected;
    }
}
