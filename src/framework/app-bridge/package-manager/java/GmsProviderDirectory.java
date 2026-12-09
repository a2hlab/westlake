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
        private Resolved(ProviderInfo info,BmsInstallationIdentity identity,boolean enabled){this.info=info;this.identity=identity;this.enabled=enabled;}
        public void requireEnabledCurrent(){
            if(catalogueBacked){
                GmsBmsCatalogue.Entry current=GmsBmsCatalogue.current().get(identity.packageName);
                if(!enabled||current==null||!current.enabled)throw new SecurityException("Provider owner disabled/unproven");
                identity.requireSame(current.identity);
            }else{
                if(!enabled||!PackageManagerAdapter.gmsInstallationEnabled(identity.packageName))throw new SecurityException("Provider owner disabled");
                identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
            }
            if(!AndroidPackageResolver.isEnabledNow(info))throw new SecurityException("Provider component disabled");
        }
    }
    private static List<Resolved> records(GmsPackageQueries.View view,String authority){
        List<Resolved> result=new ArrayList<>();
        for(GmsBmsCatalogue.Entry e:view.entries.values())for(ParsedProvider declaration:view.parsed(e.identity.packageName).getProviders()){
            if(declaration.getAuthority()==null||!java.util.Arrays.asList(declaration.getAuthority().split(";")).contains(authority))continue;
            ProviderInfo info=new ProviderInfo();
            info.name=declaration.getName();info.packageName=e.identity.packageName;info.authority=declaration.getAuthority();
            info.processName=declaration.getProcessName();if(info.processName==null||info.processName.isEmpty())info.processName=info.packageName;
            info.exported=declaration.isExported();info.enabled=declaration.isEnabled();info.directBootAware=declaration.isDirectBootAware();
            info.readPermission=declaration.getReadPermission();info.writePermission=declaration.getWritePermission();info.grantUriPermissions=declaration.isGrantUriPermissions();
            info.forceUriPermissions=declaration.isForceUriPermissions();info.initOrder=declaration.getInitOrder();info.multiprocess=declaration.isMultiProcess();
            info.pathPermissions=declaration.getPathPermissions().toArray(new android.content.pm.PathPermission[0]);
            info.uriPermissionPatterns=declaration.getUriPermissionPatterns().toArray(new android.os.PatternMatcher[0]);info.metaData=new android.os.Bundle(declaration.getMetaData());
            ApplicationInfo app;
            if(view.complete){app=new ApplicationInfo(((com.android.internal.pm.parsing.pkg.AndroidPackageHidden)view.parsed(info.packageName)).toAppInfoWithoutState());}
            else if(e.enabled){app=AndroidPackageResolver.getApplicationInfo(info.packageName,android.content.pm.PackageManager.GET_META_DATA);if(app==null)throw new IllegalStateException("Provider application metadata unavailable");}
            else{app=new ApplicationInfo();app.packageName=info.packageName;app.sourceDir=GmsModernMetadata.committedBase(e.identity).getAbsolutePath();}
            app.uid=e.identity.uid;app.enabled=e.enabled&&app.enabled;info.applicationInfo=app;
            boolean enabled=e.enabled&&AndroidPackageResolver.isEnabledNow(info);
            Resolved record=new Resolved(info,e.identity,enabled);record.catalogueBacked=view.complete;result.add(record);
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
        if(authority==null||authority.isEmpty())throw new IllegalArgumentException("Empty authority");
        GmsPackageQueries.View view=new GmsPackageQueries.View();
        List<Resolved> records=records(view,authority);Resolved selected=null;
        if(!view.complete&&records.isEmpty())throw new IncompleteProviderCatalogue();
        if(GservicesProviderPolicy.GSERVICES.equals(authority)||GservicesProviderPolicy.SETTINGS.equals(authority)){
            List<GservicesProviderPolicy.Provider> policy=new ArrayList<>();
            for(Resolved r:records)policy.add(new GservicesProviderPolicy.Provider(authority,r.info.packageName,r.info.name,r.info.processName,r.identity.uid,view.user,r.identity.installTime,r.enabled,true));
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
            GservicesProviderPolicy.Resolution decision=GservicesProviderPolicy.resolve(view.user,authority,switchValue,android.os.Build.VERSION.SDK_INT,policy);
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
        if(selected!=null){if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");if(selected.enabled)selected.requireEnabledCurrent();}
        return selected;
    }
}
