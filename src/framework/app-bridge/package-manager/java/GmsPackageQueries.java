/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import adapter.core.GmsM403Runtime;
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
    private static boolean core(String name) {
        return name.equals("com.google.android.gms")||name.equals("com.google.android.gsf")||name.equals("com.android.vending");
    }
    static final class View {
        final BmsInstallationIdentity self=GmsM403Runtime.principal();
        final int user=UserHandle.getUserId(self.uid);
        final Map<String,GmsBmsCatalogue.Entry> entries=new LinkedHashMap<>();
        final Map<String,AndroidPackage> metadata=new HashMap<>();
        final boolean complete;
        GmsPackageVisibility policy;
        final GmsBmsCatalogue catalogue;
        View() {
            if(self.uid!=Process.myUid())throw new SecurityException("Unproven package caller");
            if(core(self.packageName)) {
                catalogue=GmsBmsCatalogue.current();complete=true;
                for(GmsBmsCatalogue.Entry e:catalogue.all())entries.put(e.identity.packageName,e);
            } else {
                catalogue=null;complete=false;
                entries.put(self.packageName,known(self.packageName));

            }
        }
        AndroidPackage parsed(String name) {
            AndroidPackage found=metadata.get(name);if(found!=null)return found;
            GmsBmsCatalogue.Entry e=entries.get(name);if(e==null)throw new IllegalStateException("Package not in admitted view");
            found=GmsModernMetadata.read(e.identity,()->requireEntryCurrent(e));metadata.put(name,found);return found;
        }
        void requireEntryCurrent(GmsBmsCatalogue.Entry entry) {
            if(catalogue!=null) {
                GmsBmsCatalogue.Entry now=GmsBmsCatalogue.current().get(entry.identity.packageName);
                if(now==null||now.enabled!=entry.enabled)throw new SecurityException("Catalogue owner/enable changed");
                entry.identity.requireSame(now.identity);
            } else entry.identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(entry.identity.packageName));
        }
        boolean visible(String name) {
            if(name==null||name.isEmpty())return false;
            if(self.packageName.equals(name))return true;
            GmsBmsCatalogue.Entry target=entries.get(name);
            if(!complete) {
                AndroidPackage own=parsed(self.packageName);
                if(!own.getQueriesPackages().contains(name)) {
                    if(own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL))throw new IllegalStateException("CALLER_NOT_ADMITTED_FOR_BULK_CATALOGUE");
                    return false;
                }
                if(target==null){target=known(name);entries.put(name,target);}
                requireEntryCurrent(target);return true;
            }
            if(target==null)return false;
            if(policy==null)buildPolicy();
            boolean visible=policy.canQuery(new GmsPackageVisibility.Caller(self.uid,user,self.packageName,self.installTime),user,name);
            self.requireSame(GmsM403Runtime.principal());
            return visible;
        }
        private void buildPolicy() {
            List<GmsPackageVisibility.PackageFacts> facts=new ArrayList<>();
            Set<String> protectedBroadcasts=new HashSet<>();
            for(String pkg:entries.keySet())protectedBroadcasts.addAll(parsed(pkg).getProtectedBroadcasts());
            for(GmsBmsCatalogue.Entry e:entries.values()) {
                AndroidPackage apk=parsed(e.identity.packageName);
                Set<String> componentTargets=new HashSet<>(),libraries=new HashSet<>();
                for(GmsBmsCatalogue.Entry t:entries.values()) {
                    AndroidPackage targetApk=parsed(t.identity.packageName);
                    if(GmsModernMetadata.componentsMatch(apk,targetApk,protectedBroadcasts))componentTargets.add(t.identity.packageName);
                    if(!Collections.disjoint(apk.getUsesLibraries(),targetApk.getLibraryNames())
                            ||!Collections.disjoint(apk.getUsesOptionalLibraries(),targetApk.getLibraryNames()))libraries.add(t.identity.packageName);
                }
                facts.add(new GmsPackageVisibility.PackageFacts(e.identity.uid,user,e.identity.packageName,
                        e.identity.installTime,false, // No authoritative force-queryable policy is available from BMS.
                        apk.getTargetSdkVersion()>=30,new HashSet<>(apk.getRequestedPermissions()),new HashSet<>(apk.getQueriesPackages()),
                        componentTargets,Collections.emptySet(),libraries,Collections.emptySet()));
            }
            policy=new GmsPackageVisibility(facts);
        }
        void requireSnapshotCurrent() {
            self.requireSame(GmsM403Runtime.principal());
            if(catalogue==null) {for(GmsBmsCatalogue.Entry e:entries.values())requireEntryCurrent(e);return;}
            GmsBmsCatalogue now=GmsBmsCatalogue.current();
            if(now.all().size()!=entries.size())throw new SecurityException("Catalogue membership changed");
            for(GmsBmsCatalogue.Entry e:entries.values()){
                GmsBmsCatalogue.Entry n=now.get(e.identity.packageName);
                if(n==null||e.enabled!=n.enabled)throw new SecurityException("Catalogue membership/enable changed");
                e.identity.requireSame(n.identity);
            }
        }
        List<String> visibleNames() {
            if(!complete)throw new IllegalStateException("CALLER_NOT_ADMITTED_FOR_BULK_CATALOGUE");
            List<String> result=new ArrayList<>();
            for(String name:entries.keySet())if(visible(name))result.add(name);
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
    static boolean visible(String name) {
        if(AndroidPackageResolver.PLATFORM_PACKAGE.equals(name))return AndroidPackageResolver.canResolve(name);
        BmsInstallationIdentity self=GmsM403Runtime.principal();
        if(self.packageName.equals(name))return true;
        View view=new View();boolean result=view.visible(name);view.requireSnapshotCurrent();return result;
    }
}
