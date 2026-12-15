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
    private static List<Resolved> records(GmsPackageQueries.View view,String authority,PackageManagerAdapter.PackageReadRoute route){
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
                if(declaration.getAuthority()==null||!java.util.Arrays.asList(declaration.getAuthority().split(";")).contains(authority))continue;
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
                boolean enabled=e.enabled&&AndroidPackageResolver.isEnabledNow(info);
                Resolved record=new Resolved(info,e.identity,enabled,view.m403Enabled);record.catalogueBacked=view.complete;record.foreignCore=foreignCore;record.versionCode=e.versionCode;record.matchedAuthority=authority;record.route=route;result.add(record);
            }
        }
        return result;
    }
    /** The ordinary acquisition facade may fold unavailable evidence for non-catalogue callers. */
    public static boolean ordinaryAcquisition() {
        return GmsPackageQueries.ordinaryProcess();
    }
    /** Observer authorization and publication require an enabled owner with current evidence. */
    public static Resolved requireResolved(String authority) {
        try {
            Resolved owner = resolve(authority);
            if (owner == null) throw new SecurityException("Provider owner unavailable");
            owner.requireEnabledCurrent();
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
        if(!view.complete&&allRecords.isEmpty())throw new IncompleteProviderCatalogue();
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
            for(Resolved r:records)if(r.enabled){if(selected!=null)throw new SecurityException("Provider authority collision");selected=r;}
        }
        if(selected==null&&!records.isEmpty())selected=records.get(0);
        view.requireSnapshotCurrent();
        if(selected!=null){
            if(view.foreignCoreUnreadable&&(selected.foreignCore||GservicesProviderPolicy.GSERVICES.equals(authority)||GservicesProviderPolicy.SETTINGS.equals(authority))){
                throw new SecurityException("Provider authority ambiguous with unreadable foreign core peer");
            }
            if(selected.enabled)selected.requireEnabledCurrent();
        }
        return selected;
    }
}
