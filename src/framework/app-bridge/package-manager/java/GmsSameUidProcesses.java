/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsM403Runtime;
import com.android.internal.pm.pkg.component.ParsedMainComponent;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Manifest process catalogue for live same-UID callbacks. This class cannot launch any process. */
public final class GmsSameUidProcesses {
    private GmsSameUidProcesses(){}
    public static final class Record {
        public final BmsInstallationIdentity identity;
        public final String process;
        private Record(BmsInstallationIdentity identity,String process){this.identity=identity;this.process=process;}
        public String key(String kind){return kind+":"+identity.packageName+":"+process+":"+identity.installTime+":"+identity.updateTime;}
        public D2ServiceRouter.Target target(String kind){return new D2ServiceRouter.Target(new D2ServiceRouter.App(identity.packageName,identity.uid),key(kind),process,false,null);}
        public void requireCurrent(){
            if(identity.uid!=GmsM403Runtime.principal().uid)throw new SecurityException("Callback crossed UID");
            identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
            if(!PackageManagerAdapter.gmsInstallationEnabled(identity.packageName))throw new SecurityException("Callback owner disabled");
        }
    }
    public static Record own(){
        GmsM403Runtime.Session session=GmsM403Runtime.session();return new Record(session.identity,session.process);
    }
    public static List<Record> current(){
        GmsPackageQueries.View view=new GmsPackageQueries.View();List<Record> result=new ArrayList<>();
        for(GmsBmsCatalogue.Entry e:view.entries.values()){
            if(e.identity.uid!=view.self.uid||!e.enabled)continue;
            com.android.server.pm.pkg.AndroidPackage apk=view.parsed(e.identity.packageName);
            Set<String> processes=new LinkedHashSet<>();processes.add(apk.getProcessName()==null?e.identity.packageName:apk.getProcessName());
            List<ParsedMainComponent> components=new ArrayList<>();components.addAll(apk.getActivities());components.addAll(apk.getServices());components.addAll(apk.getReceivers());components.addAll(apk.getProviders());
            for(ParsedMainComponent component:components)processes.add(component.getProcessName()==null?e.identity.packageName:component.getProcessName());
            for(String process:processes)if(process!=null&&!process.isEmpty())result.add(new Record(e.identity,process));
        }
        view.requireSnapshotCurrent();return result;
    }
}
