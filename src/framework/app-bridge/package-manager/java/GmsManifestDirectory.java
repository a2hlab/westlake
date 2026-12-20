/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;
import adapter.broadcast.T149ManifestBroadcastExecutor.Receiver;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsM403Runtime;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import com.android.internal.pm.pkg.component.ParsedActivity;
import java.util.ArrayList;
import java.util.List;

/** Committed receiver declarations. Disabled declarations never authorize a launch. */
public final class GmsManifestDirectory {
    public static final class Record {
        public final Receiver receiver;
        public final ActivityInfo info;
        public final BmsInstallationIdentity identity;
        Record(Receiver receiver,ActivityInfo info,BmsInstallationIdentity identity){this.receiver=receiver;this.info=info;this.identity=identity;}
        public void requireCurrent(String action){
            identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
            if(!receiver.enabled||!PackageManagerAdapter.gmsInstallationEnabled(identity.packageName)||!AndroidPackageResolver.isEnabledNow(info))throw new SecurityException("Receiver disabled");
            boolean declared=false;
            for(ParsedActivity r:GmsModernMetadata.read(identity).getReceivers())if(r.getComponentName().flattenToString().equals(receiver.component)&&r.isEnabled()&&(r.getProcessName()==null?r.getPackageName():r.getProcessName()).equals(receiver.process)){
                for(com.android.internal.pm.pkg.component.ParsedIntentInfo filter:r.getIntents())if(filter.getIntentFilter().hasAction(action))declared=true;
            }
            if(!declared)throw new SecurityException("Receiver declaration/action changed");
        }
    }
    private GmsManifestDirectory(){}
    public static List<Record> resolve(Intent intent){
        GmsPackageQueries.View view=new GmsPackageQueries.View();
        if(!view.complete && (intent.getComponent()==null
                ||!intent.getComponent().getPackageName().equals(view.self.packageName)))throw new IllegalStateException("Manifest receiver catalogue UNKNOWN for this caller");
        String targetPkg=intent.getPackage();
        if(targetPkg==null&&intent.getComponent()!=null)targetPkg=intent.getComponent().getPackageName();
        List<Record> records=new ArrayList<>();
        for(GmsBmsCatalogue.Entry e:view.entries.values()){
            if(targetPkg!=null&&!targetPkg.equals(e.identity.packageName))continue;
            for(ParsedActivity declaration:view.parsed(e.identity.packageName).getReceivers()){
                if(intent.getComponent()!=null&&!intent.getComponent().equals(declaration.getComponentName()))continue;
                boolean matched=intent.getComponent()!=null;
                for(com.android.internal.pm.pkg.component.ParsedIntentInfo filter:declaration.getIntents()){
                    if(filter.getIntentFilter().match(intent.getAction(),intent.getType(),intent.getScheme(),intent.getData(),intent.getCategories(),"T149")>=0)matched=true;
                }
                if(!matched||!view.visible(e.identity.packageName))continue;
                ActivityInfo info;
                if(e.enabled){info=AndroidPackageResolver.getReceiverInfo(declaration.getComponentName(),PackageManager.GET_META_DATA|PackageManager.MATCH_DISABLED_COMPONENTS);if(info==null)throw new IllegalStateException("Receiver metadata unknown");}
                else{info=new ActivityInfo();info.name=declaration.getName();info.packageName=e.identity.packageName;info.applicationInfo=new android.content.pm.ApplicationInfo();info.applicationInfo.uid=e.identity.uid;info.applicationInfo.enabled=false;}
                info.processName=declaration.getProcessName();if(info.processName==null||info.processName.isEmpty())info.processName=info.packageName;
                info.exported=declaration.isExported();info.permission=declaration.getPermission();info.enabled=e.enabled&&declaration.isEnabled();
                boolean enabled=info.enabled&&AndroidPackageResolver.isEnabledNow(info);
                Receiver receiver=new Receiver(view.user,new D2ServiceRouter.App(e.identity.packageName,e.identity.uid),e.identity.installTime,info.processName,declaration.getComponentName().flattenToString(),enabled);
                records.add(new Record(receiver,info,e.identity));
            }
        }
        view.requireSnapshotCurrent();return records;
    }
    public static Record exact(String component,String action){
        ComponentName name=ComponentName.unflattenFromString(component);if(name==null)throw new SecurityException("Invalid receiver component");
        BmsInstallationIdentity self=GmsM403Runtime.principal();
        if(name.getPackageName().equals(self.packageName)){
            boolean hasAction=false;
            for(ParsedActivity r:GmsModernMetadata.read(self).getReceivers()){
                if(name.equals(r.getComponentName())){
                    for(com.android.internal.pm.pkg.component.ParsedIntentInfo f:r.getIntents()){
                        if(f.getIntentFilter().hasAction(action)){hasAction=true;break;}
                    }
                    if(hasAction)break;
                }
            }
            if(!hasAction)throw new SecurityException("Receiver declaration/action not present");
        }
        List<Record> found=resolve(new Intent(action).setComponent(name));
        if(found.size()!=1)throw new SecurityException("Receiver declaration not unique/current");
        Record record=found.get(0);record.requireCurrent(action);return record;
    }
}
