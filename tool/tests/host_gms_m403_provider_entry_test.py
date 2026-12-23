#!/usr/bin/env python3
# host-suite: darwin-safe
"""Real registry, real provider resolver method and real D2 lease client on host boundaries.
APK discovery/BMS current identity, Android objects and D2 transport are fixtures; no real IPC/lifecycle.
Supports --source-root to run this same harness against the frozen old source without modifying it.
"""
import argparse,datetime,hashlib,json,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
REG='src/framework/app-bridge/contentprovider/java/ContentProviderRegistry.java'
DIRECTORY='src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java'
LEASE='src/framework/app-bridge/contentprovider/java/D2ProviderClient.java'
FILES=[REG,DIRECTORY,LEASE,'src/framework/app-bridge/contentprovider/java/ProviderAcquireDecision.java','src/framework/app-bridge/contentprovider/java/GservicesProviderPolicy.java','src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java','src/framework/app-bridge/activity/java/D2HandleTransport.java','src/framework/app-bridge/activity/java/D2ServiceRouter.java']
MUTANTS=[
 ('PENTRY1_visibility',DIRECTORY,'if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");','if(!view.visible(selected.info.packageName))return null;'),
 ('PENTRY2_publish_residue',REG,'if(adapter.core.GmsM403Flags.content())GmsProviderRuntime.publish(auth,holder);\n                    mLocalProviders.put(auth, holder);','mLocalProviders.put(auth, holder);\n                    if(adapter.core.GmsM403Flags.content())GmsProviderRuntime.publish(auth,holder);'),
 ('PENTRY4_offline_bridge',REG,'if (owner != null) return GmsProviderRuntime.acquire(authority, stable, owner);', 'if (owner != null) { ContentProviderHolder h=GmsProviderRuntime.acquire(authority, stable, owner); if(h!=null)return h; }'),
 ('PENTRY3_cross_uid',LEASE,'if (caller.uid != provider.target.owner.uid && (!provider.target.exported || !catalogue.crossUid(caller,provider)))','if (false)'),
]
def method(text,sig):
 found=re.findall(r'^    '+sig+r'[^\{]*\{\n.*?^    \}',text,re.M|re.S)
 if len(found)!=1:raise ValueError('method count '+sig+' '+str(len(found)))
 return found[0]
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def run(d,n,args):
 save(d/(n+'.argv.json'),[str(x) for x in args]);q=subprocess.run(args,capture_output=True,timeout=45)
 (d/(n+'.stdout')).write_bytes(q.stdout);(d/(n+'.stderr')).write_bytes(q.stderr);(d/(n+'.rc')).write_text(str(q.returncode)+'\n');return q
STUBS={
'android/content/pm/ApplicationInfo.java':'package android.content.pm;public class ApplicationInfo {public String packageName,sourceDir;public int uid=20010001;public boolean enabled=true;}',
'android/content/pm/ProviderInfo.java':'package android.content.pm;public class ProviderInfo {public String authority,name,packageName,processName;public boolean exported,enabled=true;public ApplicationInfo applicationInfo;}',
'android/content/pm/PackageManager.java':'package android.content.pm;public class PackageManager {public static class NameNotFoundException extends Exception {private static final long serialVersionUID=1L;}public android.content.res.Resources getResourcesForApplication(String s)throws NameNotFoundException{return new android.content.res.Resources();}}',
'android/content/res/Resources.java':'package android.content.res;public class Resources {public static class NotFoundException extends RuntimeException {private static final long serialVersionUID=1L;}public int getIdentifier(String a,String b,String c){return 1;}public boolean getBoolean(int i){return true;}}',
'android/content/Context.java':'package android.content;public class Context {public android.content.pm.PackageManager getPackageManager(){return new android.content.pm.PackageManager();}}',
'android/app/Application.java':'package android.app;public class Application extends android.content.Context {public android.content.pm.ApplicationInfo getApplicationInfo(){android.content.pm.ApplicationInfo i=new android.content.pm.ApplicationInfo();i.packageName="own";return i;}}',
'android/app/ActivityThread.java':'package android.app;public class ActivityThread {public static ActivityThread currentActivityThread(){return new ActivityThread();}public android.content.Context getSystemContext(){return currentApplication();}public static Application currentApplication(){return new Application();}public static String currentPackageName(){return "own";}public static PM getPackageManager(){return new PM();}public static class PM {public android.content.pm.ApplicationInfo getApplicationInfo(String p,int f,int u){return currentApplication().getApplicationInfo();}}}',
'android/os/Build.java':'package android.os;public class Build {public static class VERSION {public static int SDK_INT=34;}}',
'android/os/Process.java':'package android.os;public class Process {public static int myUid(){return 20010001;}}',
'android/content/IContentProvider.java':'package android.content;public interface IContentProvider {}',
'android/app/ContentProviderHolder.java':'package android.app;public class ContentProviderHolder {public android.content.pm.ProviderInfo info;public android.content.IContentProvider provider;public boolean mLocal,noReleaseNeeded;public ContentProviderHolder(android.content.pm.ProviderInfo i){info=i;}}',
'adapter/core/AdapterLog.java':'package adapter.core;public final class AdapterLog {public static void d(String a,String b){}public static void w(String a,String b){}}',
'adapter/core/GmsM403Flags.java':'package adapter.core;public final class GmsM403Flags {public static boolean on;public static boolean content(){return on;}}',
'adapter/core/GmsM403Runtime.java':'package adapter.core;public final class GmsM403Runtime {public static boolean providersWereUsed(){return false;}public static void markProvidersUsed(){}public static Session session(){return new Session();}public static class Session {public final String process="own";}}',
'adapter/packagemanager/AndroidPackageResolver.java': '''
package adapter.packagemanager;
public final class AndroidPackageResolver {
    @SuppressWarnings("serial")
    public static final class StaleProviderDeclaration extends IllegalStateException {
        private StaleProviderDeclaration() {
            super("APK cluster changed while reading a provider declaration");
        }
    }

    public static android.content.pm.ProviderInfo findDeclaredProvider(String p, String a) {
        return null;
    }

    public static android.content.pm.ProviderInfo findCurrentDeclaredProvider(String a) {
        return null;
    }

    public static boolean isEnabledNow(android.content.pm.ProviderInfo info) {
        return info.enabled && info.applicationInfo.enabled;
    }
}
''',
'adapter/packagemanager/PackageManagerAdapter.java':'package adapter.packagemanager;public final class PackageManagerAdapter {record PackageReadRoute(boolean admitted,boolean visibility,boolean content,boolean m403,boolean d2,int targetUser){static final int CALLER_USER=-10000;PackageReadRoute(boolean a,boolean v,boolean c,boolean m,boolean d){this(a,v,c,m,d,CALLER_USER);}PackageReadRoute forUser(int u){return new PackageReadRoute(admitted,visibility,content,m403,d2,u);}boolean hasTargetUser(){return targetUser!=CALLER_USER;}}static PackageReadRoute packageReadRoute(){boolean on=adapter.core.GmsM403Flags.content();return new PackageReadRoute(on,on,on,on,on);}public static boolean gmsInstallationEnabled(String p){return true;}public static BmsInstallationIdentity d2InstalledIdentity(String p){return GmsProviderDirectory.fixtureIdentity;}static boolean bmsAttestsSettingsAbsent(){return false;}}',
'adapter/packagemanager/GmsBmsCatalogue.java':'package adapter.packagemanager;final class GmsBmsCatalogue {static final class Entry {boolean enabled=true;BmsInstallationIdentity identity;}static GmsBmsCatalogue current(){return new GmsBmsCatalogue();}static GmsBmsCatalogue current(boolean m403Enabled){return new GmsBmsCatalogue();}Entry get(String p){Entry e=new Entry();e.identity=GmsProviderDirectory.fixtureIdentity;return e;}}',
'adapter/packagemanager/GmsModernMetadata.java':'package adapter.packagemanager;final class GmsModernMetadata {static com.android.server.pm.pkg.AndroidPackage readPinnedForeign(BmsInstallationIdentity i,long v,Runnable r){if(r!=null)r.run();return null;}}',
'com/android/server/pm/pkg/AndroidPackage.java':'package com.android.server.pm.pkg;public interface AndroidPackage {java.util.List<com.android.internal.pm.pkg.component.ParsedProvider> getProviders();}',
'com/android/internal/pm/pkg/component/ParsedProvider.java':'package com.android.internal.pm.pkg.component;public interface ParsedProvider {String getName();String getAuthority();boolean isEnabled();}',
'adapter/packagemanager/GmsPackageQueries.java':'package adapter.packagemanager;final class GmsPackageQueries {static boolean visible=true,current=true,complete=true;static void populateAdmittedCoreEntries(View v,PackageManagerAdapter.PackageReadRoute r){}static void requireAdmittedForeignCurrent(BmsInstallationIdentity i,PackageManagerAdapter.PackageReadRoute r){}static final class View {final int user=200;final int targetUser;final boolean complete=GmsPackageQueries.complete;final boolean m403Enabled;final boolean d2Enabled;boolean foreignCoreUnreadable;View(){this(null,true,false,PackageManagerAdapter.PackageReadRoute.CALLER_USER);}View(BmsInstallationIdentity self,boolean m403Enabled){this(self,m403Enabled,false,PackageManagerAdapter.PackageReadRoute.CALLER_USER);}View(BmsInstallationIdentity self,boolean m403Enabled,boolean d2Enabled){this(self,m403Enabled,d2Enabled,PackageManagerAdapter.PackageReadRoute.CALLER_USER);}View(BmsInstallationIdentity self,boolean m403Enabled,boolean d2Enabled,int targetUser){this.m403Enabled=m403Enabled;this.d2Enabled=d2Enabled;this.targetUser=targetUser==PackageManagerAdapter.PackageReadRoute.CALLER_USER?user:targetUser;}boolean visible(String p){return GmsPackageQueries.visible;}void requireSnapshotCurrent(){if(!current)throw new SecurityException("stale snapshot");}}}',
'adapter/contentprovider/ContentProviderUriConverter.java':'package adapter.contentprovider;public final class ContentProviderUriConverter {}',
'adapter/contentprovider/ContentProviderBridge.java':'package adapter.contentprovider;public final class ContentProviderBridge implements android.content.IContentProvider {public static int created;public ContentProviderBridge(String a){created++;}public void release(){}}',
}
DIR_TEMPLATE='''package adapter.packagemanager;
import adapter.contentprovider.GservicesProviderPolicy;
import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.ProviderInfo;
import com.android.internal.pm.pkg.component.ParsedProvider;
import java.util.*;
public final class GmsProviderDirectory {
 // RESOLVED
 static List<Resolved> fixture=new ArrayList<>();static BmsInstallationIdentity fixtureIdentity;
 private static List<Resolved> records(GmsPackageQueries.View v,String a,PackageManagerAdapter.PackageReadRoute route){return new ArrayList<>(fixture);}
 public static void configure(boolean exists,boolean visible,boolean current,boolean complete,int uid){
  GmsPackageQueries.visible=visible;GmsPackageQueries.current=current;GmsPackageQueries.complete=complete;fixture.clear();
  fixtureIdentity=new BmsInstallationIdentity("owner",uid,10,11,"/data/owner","test-signer");
  if(exists){ProviderInfo i=new ProviderInfo();i.authority="android.authority";i.name="owner.P";i.packageName="owner";i.processName="owner";i.applicationInfo=new android.content.pm.ApplicationInfo();i.applicationInfo.packageName="owner";i.applicationInfo.uid=uid;fixture.add(new Resolved(i,fixtureIdentity,true,adapter.core.GmsM403Flags.content()));}
 }
 public static boolean ordinaryAcquisition(){return !GmsPackageQueries.complete;}
 // RESOLVE
}
'''
RUNTIME='''package adapter.contentprovider;
import adapter.activity.*;import adapter.packagemanager.*;import android.app.ContentProviderHolder;import android.content.IContentProvider;import java.io.IOException;
public final class GmsProviderRuntime {
 record ExternalLease(int uid){}
 static ExternalLease externalLease(String a, android.os.IBinder token){throw new AssertionError("Part2 external route belongs to its dedicated fixture");}
 static ContentProviderHolder acquireExternal(String a,GmsProviderDirectory.Resolved r,ExternalLease e){throw new AssertionError("Part2 external route");}
 public static int opens,publishCalls;public static boolean rejectPublish,offline;
 public static void requireLocalEnabled(android.content.pm.ProviderInfo i){}
 public static void unpublish(String authority){}
 public static void publish(String authority,ContentProviderHolder h){publishCalls++;if(rejectPublish)throw new SecurityException("publication rejected at endpoint boundary");}
 public static void requireUser(int user){}
 public static ContentProviderHolder acquire(String authority,boolean stable,GmsProviderDirectory.Resolved r){
  if(offline)return null;
  D2ServiceRouter.Target target=new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),authority,r.info.processName,true,null);
  D2ProviderClient<IContentProvider> client=new D2ProviderClient<>(new D2HandleTransport<IContentProvider>(){
   public Binding<IContentProvider> open(D2ServiceRouter.App c,Kind k,D2ServiceRouter.Target t,String action){opens++;return new Binding<IContentProvider>(){
    public IContentProvider handle(){return new IContentProvider(){};}public D2ServiceRouter.Peer peer(){return new D2ServiceRouter.Peer(r.identity.uid,9);}public boolean isAlive(){return true;}public void close(){}
   };}
   public Registration register(Kind k,D2ServiceRouter.Target t,EndpointFactory<IContentProvider> f){throw new AssertionError("no second transport");}
  },new D2ProviderClient.Catalogue(){
   public D2ServiceRouter.App caller(){return new D2ServiceRouter.App("own",20010001);}
   public D2ProviderClient.Resolved resolve(String a){return new D2ProviderClient.Resolved(target,a,r.identity.leaseIdentity(),r.enabled);}
   public boolean isCurrent(D2ProviderClient.Resolved p){return true;}
  });
  try{D2ProviderClient<IContentProvider>.Lease lease=client.acquire(authority);ContentProviderHolder h=new ContentProviderHolder(r.info);h.provider=lease.handle();lease.close();return h;}catch(IOException e){throw new IllegalStateException(e);}
 }
}
'''
MAIN='''import adapter.contentprovider.*;import adapter.packagemanager.*;import adapter.core.GmsM403Flags;import android.app.ContentProviderHolder;
public final class Main {
 static int checks;static void check(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}interface Action {void run();}
 static void denied(Action a){try{a.run();throw new AssertionError("denied owner fell through");}catch(SecurityException|IllegalStateException expected){checks++;}}
 static void reset(){ContentProviderRegistry.getInstance().releaseAll();ContentProviderBridge.created=0;GmsProviderRuntime.opens=0;GmsProviderRuntime.publishCalls=0;GmsProviderRuntime.rejectPublish=false;GmsProviderRuntime.offline=false;}
 public static void main(String[] ignored){
  ContentProviderRegistry registry=ContentProviderRegistry.getInstance();reset();GmsM403Flags.on=false;GmsProviderDirectory.configure(true,false,false,false,20010002);
  check(registry.acquireProvider("android.authority")!=null&&ContentProviderBridge.created==1&&GmsProviderRuntime.opens==0,"OFF retains original OH route without new directory work");
  reset();GmsM403Flags.on=true;GmsProviderDirectory.configure(true,false,true,true,20010001);denied(()->registry.acquireProvider("android.authority"));check(ContentProviderBridge.created==0&&GmsProviderRuntime.opens==0,"invisible Android owner cannot use OH bridge or D2");
  reset();GmsProviderDirectory.configure(true,true,false,true,20010001);denied(()->registry.acquireProvider("android.authority"));check(ContentProviderBridge.created==0&&GmsProviderRuntime.opens==0,"stale owner no fallback");
  reset();GmsProviderDirectory.configure(false,true,true,false,20010001);check(registry.acquireProvider("android.authority")==null&&ContentProviderBridge.created==0,"unknown ownership returns null without OH fallback");
  reset();GmsProviderDirectory.configure(true,true,true,true,20010002);denied(()->registry.acquireProvider("android.authority"));check(GmsProviderRuntime.opens==0&&ContentProviderBridge.created==0,"unapproved cross UID rejected before real client open");
  reset();GmsProviderDirectory.configure(true,true,true,true,20010001);ContentProviderHolder h=registry.acquireProvider("android.authority");check(h!=null&&h.provider!=null&&GmsProviderRuntime.opens==1&&ContentProviderBridge.created==0,"same UID retains actual lease route");
  reset();GmsProviderDirectory.configure(true,true,true,true,20010001);GmsProviderRuntime.offline=true;check(registry.acquireProvider("android.authority")==null&&ContentProviderBridge.created==0,"offline Android owner never becomes OH holder");
  reset();GmsProviderDirectory.configure(false,true,true,true,20010001);check(registry.acquireProvider("oh.authority")!=null&&ContentProviderBridge.created==1,"complete no Android declaration retains supported OH route");
  reset();android.content.pm.ProviderInfo i=new android.content.pm.ProviderInfo();i.authority="rejected";i.packageName="own";i.applicationInfo=new android.content.pm.ApplicationInfo();ContentProviderHolder bad=new ContentProviderHolder(i);bad.provider=new android.content.IContentProvider(){};GmsProviderRuntime.rejectPublish=true;
  denied(()->registry.publishProviders(java.util.Collections.singletonList(bad)));check(!registry.hasProvider("rejected"),"publication rejection leaves no local holder");
  GmsM403Flags.on=false;registry.publishProviders(java.util.Collections.singletonList(bad));check(registry.hasProvider("rejected")&&GmsProviderRuntime.publishCalls==1,"OFF publication unchanged, no opt-in endpoint");
  reset();System.out.println("GMS_M403_PROVIDER_ENTRY_PASS assertions="+checks);
 }
}
'''
def main():
 originals={n:(ROOT/n).read_text() for n in FILES}
 if mutanchors.only():
  for name,path,old,new in MUTANTS:mutanchors.check(name,originals[path],old)
  mutanchors.done(len(MUTANTS))
 p=argparse.ArgumentParser();p.add_argument('--jdk',type=Path);p.add_argument('--out',type=Path);p.add_argument('--source-root',type=Path,default=ROOT);p.add_argument('--selftest-mutations',action='store_true');a=p.parse_args()
 if a.jdk is None:a.jdk=hostreq.jdk_bin('host_gms_m403_provider_entry_test.py').parent
 if a.out is None:
  root=Path.home()/'.cache/westlake-host-tests'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-m403-provider-entry');root.mkdir(parents=True,exist_ok=True);a.out=Path(tempfile.mkdtemp(dir=root))/'receipts'
 a.out.mkdir(parents=True,exist_ok=False);originals={n:(a.source_root/n).read_text() for n in FILES};save(a.out/'SOURCE-SHA256.json',{n:hashlib.sha256(v.encode()).hexdigest() for n,v in originals.items()});results=[]
 if run(a.out,'java-version',[a.jdk/'bin/java','-version']).returncode:return 1
 for name,path,old,new in [('baseline',None,None,None)]+(MUTANTS if a.selftest_mutations else []):
  d=a.out/name;d.mkdir();texts=dict(originals)
  if path:
   if texts[path].count(old)!=1:raise ValueError('BADPAT '+name)
   texts[path]=texts[path].replace(old,new,1)
  files=dict(STUBS)
  for n in FILES:
   if n==DIRECTORY:continue
   package=re.search(r'^package ([\w.]+);',texts[n],re.M).group(1);files[package.replace('.','/')+'/'+Path(n).name]=texts[n]
  resolve_body=method(texts[DIRECTORY],r'public static Resolved resolve\(')
  if re.search(r'^    static Resolved resolve\(',texts[DIRECTORY],re.M):resolve_body+='\n'+method(texts[DIRECTORY],r'static Resolved resolve\(')
  if re.search(r'^    private static Resolved resolveInternal\(',texts[DIRECTORY],re.M):resolve_body+='\n'+method(texts[DIRECTORY],r'private static Resolved resolveInternal\(')
  files['adapter/packagemanager/GmsProviderDirectory.java']=DIR_TEMPLATE.replace('// RESOLVED',method(texts[DIRECTORY],r'public static final class Resolved')).replace('// RESOLVE',method(texts[DIRECTORY],r'public static final class IncompleteProviderCatalogue')+resolve_body)
  files['android/os/IBinder.java']='package android.os;public interface IBinder {}'
  files['android/os/Binder.java']='package android.os;public class Binder implements IBinder {public static int getCallingUid(){return Process.myUid();}public static int getCallingPid(){return 1;}}'
  files['adapter/contentprovider/GmsProviderRuntime.java']=RUNTIME;files['Main.java']=MAIN;sources=[]
  for n,body in files.items():
   dest=d/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(body);sources.append(dest)
  classes=d/'classes';classes.mkdir();q=run(d,'javac',[a.jdk/'bin/javac','-Xlint:all','-Werror','-d',classes]+sources)
  if q.returncode:verdict='NOCOMPILE'
  else:
   q=run(d,'java',[a.jdk/'bin/java','-cp',classes,'Main']);ok=q.returncode==0 and b'GMS_M403_PROVIDER_ENTRY_PASS' in q.stdout
   verdict=('PASS' if ok else 'FAIL') if path is None else 'KILLED' if q.returncode!=0 and b'AssertionError' in q.stderr else 'SURVIVED' if ok else 'ERROR'
  results.append(dict(case=name,verdict=verdict));save(a.out/'RESULT.json',dict(cases=results,scope=__doc__))
  if verdict not in ('PASS','KILLED'):return 1
 print('GMS_M403_PROVIDER_ENTRY_HOST_PASS mutants='+str(len(results)-1));return 0
if __name__=='__main__':sys.exit(main())
