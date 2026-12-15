#!/usr/bin/env python3
# host-suite: darwin-safe
"""Exercise production admission/lifetime bodies with explicit Android/BMS/resource fixtures.
The observer continuation and transport/resources are fixtures; no device, Binder IPC or full scheduler proof.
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
BASE='src/framework/app-bridge/'
DYNAMIC=BASE+'broadcast/java/D2DynamicBroadcasts.java'
CONTENT=BASE+'contentprovider/java/ContentServiceAdapter.java'
QUERIES=BASE+'package-manager/java/GmsPackageQueries.java'
PROVIDER=BASE+'contentprovider/java/GmsProviderRuntime.java'
AMS=BASE+'activity/java/ActivityManagerAdapter.java'
LOCAL=BASE+'contentprovider/java/GmsLocalSync.java'
PMA=BASE+'package-manager/java/PackageManagerAdapter.java'
FILES=[DYNAMIC,CONTENT,QUERIES,PROVIDER,AMS,LOCAL,PMA]
MUTANTS=[
 ('R1_foreign_java',PMA,'!packageName.equals(new org.json.JSONObject(json).getString("name"))','packageName.equals(new org.json.JSONObject(json).getString("name"))','metadata'),
 ('R4_prepared_foreign_java',PMA,'actualPackage != null && !actualPackage.equals(packageName)','false','metadata'),
 ('R1_dynamic_actual_uid',DYNAMIC,'actualUid!=peer.uid||android.os.UserHandle.getUserId(actualUid)!=session.user','false','dynamic'),
 ('BND12_failed_sync_retry',LOCAL,'if(job.submission.physicalExitVerified)jobs.remove(e.getKey(),job);','if(job.submission.physicalExitVerified&&job.submission.finishReturned)jobs.remove(e.getKey(),job);','sync'),
 ('BND13_visibility_bind',PMA,'if (!route.content()) return getProvidersForBind(packageName, route);','if (!route.m403()) return getProvidersForBind(packageName, route);','bind'),
 ('BND8_prebind_cleanup',LOCAL,'boolean owns=false, cleanupVerified=true;','boolean owns=false, cleanupVerified=false;','sync'),
 ('BND9_ignore_settings',LOCAL,'(!ignoreSettings&&(!master()||!automatic(account,authority)))','(!master()||!automatic(account,authority))','sync'),
 ('BND10_global_lock',PROVIDER,'if(stable+unstable>0)try{c.lease.handle();}catch(IOException error){throw new IllegalStateException("Provider connection died",error);}','synchronized(connections){if(stable+unstable>0)try{c.lease.handle();}catch(IOException error){throw new IllegalStateException("Provider connection died",error);}}','provider'),
 ('BND11_resolved_mime',DYNAMIC,'if(resolvedType!=null)intent.setDataAndType(intent.getData(),resolvedType);','if(false)intent.setDataAndType(intent.getData(),resolvedType);','dynamic'),
 ('BND1_skip_target',DYNAMIC,'if(e.permission!=null&&!e.permission.isEmpty())continue;','if(e.permission!=null&&!e.permission.isEmpty())throw new SecurityException("unverified");','dynamic'),
 ('BND2_authorize_batch',CONTENT,'for(Uri uri:uris)if(uri!=null)D2ObserverRuntime.requireUri(uri,true);','for(Uri uri:uris)if(false)D2ObserverRuntime.requireUri(uri,true);','observer'),
 ('BND3_no_name_visibility',QUERIES,'if(!own.getQueriesPackages().contains(name))','if(!own.getQueriesPackages().contains(name)&&!name.equals("com.google.android.gms"))','visibility'),
 ('BND4_no_name_force',QUERIES,'e.identity.installTime,false,','e.identity.installTime,true,','visibility'),
 ('BND5_release_off',PROVIDER,'if(stable+unstable>0)try{c.lease.handle();}','if(true)try{c.lease.handle();}','provider'),
 ('BND6_death_cleanup',AMS,'adapter.contentprovider.GmsProviderRuntime.died(connection)','false','provider'),
 ('BND7_close_ownership',PROVIDER,'retire.retiring=true;}\n        retire.lease.close();synchronized(connections){connections.remove(token,retire);}','retire.retiring=true;}\n        synchronized(connections){connections.remove(token,retire);}retire.lease.close();','provider'),
]
def member(text,sig):
 found=re.findall(r'^    '+sig+r'[^\{]*\{\n.*?^    \}',text,re.M|re.S)
 if len(found)!=1:raise ValueError('extraction '+sig+' '+str(len(found)))
 return found[0]
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def run(d,n,argv):
 save(d/(n+'.argv.json'),list(map(str,argv)));q=subprocess.run(argv,capture_output=True,timeout=45)
 (d/(n+'.stdout')).write_bytes(q.stdout);(d/(n+'.stderr')).write_bytes(q.stderr);(d/(n+'.rc')).write_text(str(q.returncode)+'\n');return q
COMMON='''import java.util.*;import java.io.*;import java.util.concurrent.TimeUnit;
public final class Main {
 static int checks;static void check(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}interface Action{void run()throws Exception;}
 static void denies(Action a)throws Exception{try{a.run();throw new AssertionError("unverified action admitted");}catch(SecurityException expected){checks++;}}
'''
END=''' public static void main(String[] args)throws Exception{test();System.out.println("M403_BOUNDARY_PASS assertions="+checks);}
}
'''
def dynamic(texts):
 t=texts[DYNAMIC];a=t.index('                    for(Entry e:targets){');b=t.index('\n                }};',a)
 loop=t[a:b]
 start=t.index('                    int actualUid=');stop=t.index('                    List<Entry> targets=',start);admission=t[start:stop]
 begin=t.index('        Intent intent=new Intent(supplied);');end=t.index('        String[] excluded=',begin);prepare=t[begin:end]
 return COMMON+'''
 static final class Intent {String getPackage(){return null;}Object getComponent(){return null;}String type;String getAction(){return "a";}String getType(){return type;}Object getData(){return null;}Intent setDataAndType(Object d,String t){type=t;return this;}Bundle getExtras(){return null;}void replaceExtras(Bundle b){}String getScheme(){return null;}Object getCategories(){return null;}Intent(){}Intent(Intent i){}}
 static final class Bundle {Bundle deepCopy(){return this;}}
 static final class Filter {int match(Object a,Object b,Object c,Object d,Object e,Object f){return 0;}}
 static final class Receiver {int calls;void performReceive(Intent i,int c,String d,Object e,boolean o,boolean s,int u){calls++;}}
 static final class Entry {boolean active=true;int user=0;String permission;Filter filter=new Filter();Receiver receiver=new Receiver();}
 static final class Identity {String packageName="owner";}static final class Session {int user=0;Identity identity=new Identity();}
 static final class Own {void requireCurrent(){}}static boolean handles(String a){return true;}
 static void deliver(List<Entry> targets){Session session=new Session();Own own=new Own();Intent intent=new Intent();String action="a";int code=0;String data=null;Object extras=null;boolean sticky=false;
'''+loop+'''
 }
 static final class Peer {int uid=101;}static final class Sender {void requireSame(Sender s){}}static final class PackageManagerAdapter {static Sender d2InstalledIdentity(String p){return new Sender();}}
 static void authorize(int uid){android.os.Binder.uid=uid;Session session=new Session();Own own=new Own();Peer peer=new Peer();Sender sender=new Sender();Identity caller=new Identity();Intent intent=new Intent();String action="a";boolean ordered=false;int user=0;
'''+admission+'''
 }
 static Intent prepare(Intent supplied,String resolvedType){
'''+prepare+'''return intent;}
 static void test()throws Exception{denies(()->authorize(202));denies(()->authorize(100101));authorize(101);check("image/png".equals(prepare(new Intent(),"image/png").getType()),"actual dynamic prefix retains resolved MIME type");Entry blocked=new Entry();blocked.permission="unverified";Entry admitted=new Entry();try{deliver(Arrays.asList(blocked,admitted));}catch(SecurityException e){throw new AssertionError("unverified first receiver aborted later eligible target",e);}check(blocked.receiver.calls==0&&admitted.receiver.calls==1,"skip protected target only");}
'''+END

def observer(texts):
 body=member(texts[CONTENT],r'public void notifyChange\(');body=body[:body.index('        final IBinder callerBinder')]+'        localCallbacks++;\n    }';body=body.replace('public void notifyChange','static void notifyChange')
 return COMMON+'''
 static int localCallbacks,network;static final class Uri {final String authority;Uri(String a){authority=a;}String getAuthority(){return authority;}}
 static final class IContentObserver {}static final class D2ObserverRuntime {static boolean remoteFrame(String p){return false;}static void requireCaller(){}static int canonicalUser(int user){if(user!=0)throw new SecurityException("user");return user;}static void requireUri(Uri u,boolean write){if(!"own".equals(u.authority))throw new SecurityException("owner unknown");}}
 static final class GmsLocalSync {static GmsLocalSync get(){return new GmsLocalSync();}void checkUser(int u){D2ObserverRuntime.canonicalUser(u);}void notifyNetwork(String a){network++;}}
'''+body+'''
 static void test()throws Exception{
  denies(()->notifyChange(new Uri[]{new Uri("own"),new Uri("unknown")},null,false,1,0,37,"owner"));check(localCallbacks==0&&network==0,"whole batch authorized before local callback/network work");
  denies(()->notifyChange(new Uri[]{new Uri("own")},null,false,0,1,37,"owner"));check(localCallbacks==0,"cross-user rejected before callback");
  notifyChange(new Uri[]{new Uri("own")},null,false,1,0,37,"owner");check(localCallbacks==1&&network==1,"authorized batch retains origin sync/callback continuation");
 }
'''+END

def visibility(texts):
 methods=member(texts[QUERIES],r'        boolean visible\(') if False else ''
 t=texts[QUERIES]; methods=[]
 for sig in [r'boolean visible\(',r'private void buildPolicy\(']:
  f=re.findall(r'^        '+sig+r'[^\{]*\{\n.*?^        \}',t,re.M|re.S)
  if len(f)!=1:raise ValueError('view method '+sig)
  methods.append(f[0])
 return COMMON+'''
 static final class Identity {String packageName;int uid=101;long installTime=1;Identity(String n){packageName=n;}void requireSame(Identity i){}}
 static final class GmsM403Runtime {static Identity principal(){return new Identity("ordinary");}static Identity principal(boolean m403){return principal();}}
 static final class AndroidPackage {Set<String> queries=new HashSet<>();Set<String> getQueriesPackages(){return queries;}Set<String> getRequestedPermissions(){return Collections.emptySet();}Set<String> getProtectedBroadcasts(){return Collections.emptySet();}Set<String> getUsesLibraries(){return Collections.emptySet();}Set<String> getUsesOptionalLibraries(){return Collections.emptySet();}Set<String> getLibraryNames(){return Collections.emptySet();}int getTargetSdkVersion(){return 37;}boolean isForceQueryable(){return false;}}
 static final class GmsBmsCatalogue {static final class Entry {Identity identity;Entry(String n){identity=new Identity(n);}}}
 static final class GmsPackageTrust {static Identity currentIdentity(String s){throw new AssertionError("Dedicated peer test required");}static Identity currentIdentity(String s,boolean m403){return currentIdentity(s);}}
 static final class GmsModernMetadata {static boolean componentsMatch(AndroidPackage a,AndroidPackage b,Set<String> c){return false;}}
 static final class GmsPackageVisibility {static final String QUERY_ALL="QUERY_ALL";final List<PackageFacts> facts;GmsPackageVisibility(List<PackageFacts> f){facts=f;}static final class Caller {Caller(int a,int b,String c,long d){}}static final class PackageFacts {final boolean force;PackageFacts(int uid,int user,String pkg,long gen,boolean force,boolean modern,Set<String> a,Set<String> b,Set<String> c,Set<String> d,Set<String> e,Set<String> f){this.force=force;}}boolean canQuery(Caller c,int user,String name){return facts.stream().anyMatch(f->f.force);}}
 static boolean core(String n){return "com.google.android.gms".equals(n)||"com.google.android.gsf".equals(n)||"com.android.vending".equals(n);}
 static boolean isSignedCorePin(String n,GmsBmsCatalogue.Entry e){return false;}
 static final class View {boolean remote;boolean m403Enabled=true;boolean d2Enabled=false;Identity self=new Identity("ordinary");int user=0;int targetUser=0;boolean complete;Map<String,GmsBmsCatalogue.Entry> entries=new LinkedHashMap<>();GmsPackageVisibility policy;AndroidPackage own=new AndroidPackage();AndroidPackage parsed(String n){return own;}GmsBmsCatalogue.Entry known(String n){return new GmsBmsCatalogue.Entry(n);}GmsBmsCatalogue.Entry knownTarget(String n){return known(n);}void requireEntryCurrent(GmsBmsCatalogue.Entry e){}
'''+ '\n'.join(methods)+'''
 }
 static void test(){View v=new View();check(!v.visible("com.google.android.gms")&&!v.visible("com.google.android.gsf"),"package names confer no implicit visibility");v.own.queries.add("com.google.android.gms");check(v.visible("com.google.android.gms"),"declared package query still allowed");v.complete=true;v.entries.put("com.google.android.gms",new GmsBmsCatalogue.Entry("com.google.android.gms"));v.buildPolicy();check(v.policy.facts.stream().noneMatch(f->f.force),"missing authoritative policy never force-queries names");}
'''+END

def provider(texts):
 t=texts[PROVIDER];conn=member(t,r'private static final class Connection')
 external=member(t,r'record ExternalLease') if 'record ExternalLease(' in t else ''
 methods='\n'.join(member(t,sig) for sig in [r'public static boolean ref\(',r'public static boolean remove\('])
 if '    private static final class RefState' in t:methods=member(t,r'private static final class RefState')+'\n'+methods
 if '    public static boolean died(' in t:methods+='\n'+member(t,r'public static boolean died\(')
 if '    private static boolean isCloseUncertain(' in t:methods+='\n'+member(t,r'private static boolean isCloseUncertain\(')
 if '    private static boolean isHandleCloseUncertain(' in t:methods+='\n'+member(t,r'private static boolean isHandleCloseUncertain\(')
 if '    private static void closeClaimedRetiring(' in t:methods+='\n'+member(t,r'private static void closeClaimedRetiring\(')
 if '    private static void markRefClosingLocked(' in t:methods+='\n'+member(t,r'private static void markRefClosingLocked\(')
 if '    private static void closeRefLeaseAndMark(' in t:methods+='\n'+member(t,r'private static void closeRefLeaseAndMark\(')
 if '    private static void closeIfSoleHolderOff(' in t:methods+='\n'+member(t,r'private static void closeIfSoleHolderOff\(')
 died=member(texts[AMS],r'public void unstableProviderDied\(').replace('public void','static void').replace(' throws RemoteException','').replace('adapter.core.GmsM403Runtime.providersWereUsed()','true').replace('adapter.contentprovider.GmsProviderRuntime.died(connection)','died(connection)')
 return COMMON+'''
 static final class IBinder {}static boolean enabled=true;static final class D2ProviderClient<B>{final class Lease {int closes,handles;boolean fail;Runnable onHandle;void handle()throws IOException{if(onHandle!=null)onHandle.run();handles++;if(!enabled)throw new SecurityException("OFF");}void close(){closes++;if(fail)throw new IllegalStateException("close unknown");}}}
 static final int CLOSE_FLAG_CLEAN=1,CLOSE_FLAG_FAILED=2;static final ThreadLocal<Boolean> REUSING_HANDLE=new ThreadLocal<>();static final ThreadLocal<RefState> REF_STATE=new ThreadLocal<>();static boolean isContentEnabled(){return enabled;}
 static final Map<IBinder,Connection> connections=new IdentityHashMap<>();static final Map<String,Connection> byAuthority=new HashMap<>();static void logStub(String a,String b){}
'''+external+'\n'+conn+'\n'+methods+'\n'+died+'''
 static void test()throws Exception{
  D2ProviderClient<IBinder> client=new D2ProviderClient<>();D2ProviderClient<IBinder>.Lease lease=client.new Lease();IBinder key=new IBinder();connections.put(key,new Connection("auth",key,"id",lease,true));enabled=false;
'''+(' check(connections.get(key).externals==null,"ordinary connection carries no external lease");\n' if external else '')+'''  try{ref(key,-1,1);}catch(SecurityException e){throw new AssertionError("ON to OFF stable-release conversion must not recheck acquisition",e);}check(lease.handles==0,"release has zero new handle access");remove(key,false);check(connections.isEmpty()&&lease.closes==1,"final release closes and retires");
  enabled=true;
  java.util.concurrent.CountDownLatch entered=new java.util.concurrent.CountDownLatch(1),release=new java.util.concurrent.CountDownLatch(1);
  D2ProviderClient<IBinder>.Lease stalled=client.new Lease();IBinder stalledKey=new IBinder();connections.put(stalledKey,new Connection("stalled",stalledKey,"id",stalled,false));
  stalled.onHandle=()->{entered.countDown();try{release.await();}catch(InterruptedException e){throw new IllegalStateException(e);}};
  Thread worker=new Thread(()->ref(stalledKey,1,0));worker.setDaemon(true);worker.start();check(entered.await(2,java.util.concurrent.TimeUnit.SECONDS),"ref reached actual transport boundary");
  D2ProviderClient<IBinder>.Lease other=client.new Lease();IBinder otherKey=new IBinder();connections.put(otherKey,new Connection("other",otherKey,"id",other,false));
  Thread cleanup=new Thread(()->remove(otherKey,false));cleanup.setDaemon(true);cleanup.start();cleanup.join(300);boolean independent=!cleanup.isAlive();release.countDown();worker.join(2000);cleanup.join(2000);check(independent,"one blocked lease cannot hold global cleanup lock");connections.clear();
  for(int i=0;i<130;i++){lease=client.new Lease();key=new IBinder();connections.put(key,new Connection("loop"+i,key,"id",lease,false));unstableProviderDied(key);check(!connections.containsKey(key)&&lease.closes==1,"actual unstableProviderDied retires each connection");}
  lease=client.new Lease();key=new IBinder();connections.put(key,new Connection("retry",key,"id",lease,false));lease.fail=true;try{unstableProviderDied(key);throw new AssertionError("cleanup failure hidden");}catch(IllegalStateException expected){}check(connections.containsKey(key),"uncertain cleanup retains ownership");lease.fail=false;unstableProviderDied(key);check(!connections.containsKey(key),"verified cleanup retry retires");
 }
'''+END
def sync(texts):
 t=texts[LOCAL];request=member(t,r'public void request\(Account');launch=member(t,r'private void launch\(')
 a=launch.index('        boolean owns=');b=launch.index('            if(!connected.await',a);c=launch.index('        }catch(Throwable failure)',b)
 # Actual pre-bind admission and catch/finally; bind continuation is deliberately outside this fixture's proof.
 poll=member(t,r'private void poll\(')
 prefix=launch[a:b]+'            throw new IllegalStateException("fixture stops after bind decision");\n'+launch[c:]
 return COMMON+'''
 static final class Account {String type="own";}
 static final class AccountManagerAdapter {static AccountManagerAdapter getInstance(){return new AccountManagerAdapter();}Account[] getAccountsAsUser(String a,int b,String c){return new Account[0];}}
 static final class Bundle {Map<String,Boolean> flags=new HashMap<>();Bundle(){}Bundle(Bundle b){flags.putAll(b.flags);}boolean getBoolean(String k,boolean d){return flags.getOrDefault(k,d);}void putBoolean(String k,boolean v){flags.put(k,v);}}
 static final class ContentResolver {static final String SYNC_EXTRAS_MANUAL="manual",SYNC_EXTRAS_INITIALIZE="initialize",SYNC_EXTRAS_IGNORE_SETTINGS="ignore",SYNC_EXTRAS_UPLOAD="upload";static void validateSyncExtrasBundle(Bundle b){}}
 static final class Session {int user=0;Identity identity=new Identity();void requireService(Object s){}}static final class Identity {String packageName="owner";}
 static final class Service {String packageName="owner",name="Sync";}static final class Declaration {String authority="authority",type="own";Service service=new Service();Descriptor descriptor=new Descriptor();}static final class Descriptor {boolean supportsUploading(){return true;}}
 static final class Key {Account account;String authority;Key(Account a,String p){account=a;authority=p;}}
 static final class Job {boolean cancelled;OwnedSyncAdapter.Submission submission;long bindDeadline=1000;String state;Job(Bundle b){}}
 static final class Intent {Intent(String a){}Intent setComponent(ComponentName n){return this;}}static final class ComponentName {ComponentName(String p,String c){}}static final class Context {static final int BIND_AUTO_CREATE=1;int binds,unbinds;boolean bindService(Intent i,Object c,int f){binds++;return false;}void unbindService(Object c){unbinds++;}}
 static final class SystemClock {static long elapsedRealtime(){return 0;}}
 static final class SyncResult {}static final class OwnSyncThreads {enum State {FAILED,CANCELLED,DEFERRED}static final class Outcome<R>{State state=State.FAILED;}static final class Ticket {boolean isDone(){return true;}Outcome<SyncResult> await(long n,java.util.concurrent.TimeUnit u){return new Outcome<>();}}}static final class OwnedSyncAdapter {static final class Submission {boolean physicalExitVerified,finishReturned;String failure;OwnSyncThreads.Ticket ticket=new OwnSyncThreads.Ticket();}}
 static final class NotifySyncCoalescer {static final class Scope {String authority;}List<Scope> takeDue(){return Collections.emptyList();}void clear(){}}static final NotifySyncCoalescer notifications=new NotifySyncCoalescer();
 static final class Queue {int enqueued;void execute(Runnable r){enqueued++;}}static final class Execution {void cancel(Object o){}}
 static final Session session=new Session();static final Context context=new Context();static final Queue queue=new Queue();static final Map<Key,Job> jobs=new HashMap<>();static final Execution execution=new Execution();
 static void current(){}static void requireAccount(Account a){}static List<Declaration> declarations(){return Collections.singletonList(new Declaration());}static boolean master(){return false;}static boolean automatic(Account a,String p){return false;}static int syncable(Account a,String p){return 1;}static void recordTerminal(Key k,String s){}
 '''+poll.replace('private void','static void')+'\n'+request.replace('public void','static void')+'\n    static void launch(Key key,Job job,Declaration declaration,Bundle extras){Object connection=new Object();\n'+prefix+'''
 static void test()throws Exception{Account a=new Account();Bundle b=new Bundle();b.flags.put(ContentResolver.SYNC_EXTRAS_IGNORE_SETTINGS,true);request(a,"authority",b,"owner");check(queue.enqueued==1,"one-shot IGNORE_SETTINGS bypasses master/automatic settings");jobs.clear();Key key=new Key(a,"authority");Job job=new Job(b);job.cancelled=true;jobs.put(key,job);launch(key,job,new Declaration(),b);check(context.binds==0&&context.unbinds==0&&!jobs.containsKey(key),"pre-bind cancellation releases zero-resource job key without bind/unbind");Job failed=new Job(b);failed.submission=new OwnedSyncAdapter.Submission();failed.submission.physicalExitVerified=true;jobs.put(key,failed);poll();check(!jobs.containsKey(key),"verified failed worker with no result permits a later retry");}
'''+END
def bind(texts):
 body=member(texts[PMA],r'public static java.util.List<android.content.pm.ProviderInfo> getProvidersForBind\(String packageName,String processName')
 return COMMON+'''
 static int legacy,process;
 record PackageReadRoute(boolean admitted,boolean visibility,boolean content,boolean m403,boolean d2) {}
 static PackageReadRoute packageReadRoute(){return new PackageReadRoute(false,false,adapter.core.GmsM403Flags.content(),adapter.core.GmsM403Flags.anyEnabled(),false);}
 static final class AndroidPackageResolver {static List<android.content.pm.ProviderInfo> getProvidersForProcess(String p,String n,int f,PackageReadRoute r){process++;return Collections.singletonList(new android.content.pm.ProviderInfo());}}
 static List<android.content.pm.ProviderInfo> getProvidersForBind(String p,PackageReadRoute r){legacy++;return Collections.singletonList(new android.content.pm.ProviderInfo());}
 '''+body+'''
 static void test(){adapter.core.GmsM403Flags.on=false;check(getProvidersForBind("own","own:push").size()==1&&legacy==1&&process==0,"visibility-only preserves existing complete bind provider list");adapter.core.GmsM403Flags.on=true;getProvidersForBind("own","own:push");check(process==1,"content opt-in applies exact process filter");}
'''+END
def metadata(texts):
 body=member(texts[PMA],r'static String gmsCommittedBundleInfo\(')
 return COMMON+'''
 static int nativeCalls;static String nativeGetInstalledIdentity(){nativeCalls++;return "own";}
 '''+body+'''
 static void test()throws Exception{
  android.app.ActivityThread.owner="com.google.android.gms";
  denies(()->gmsCommittedBundleInfo("com.google.android.gms"));check(nativeCalls==1,"startup authentication has no requested native package");
  check(gmsCommittedBundleInfo("own")!=null&&nativeCalls==2,"early self reaches authoritative native self proof");
  adapter.core.GmsM403Runtime.prepared="own";
  denies(()->gmsCommittedBundleInfo("com.google.android.gms"));check(nativeCalls==2,"certified owner rejects sibling before JNI even if ActivityThread owner is forged");
  check(gmsCommittedBundleInfo("own")!=null&&nativeCalls==3,"certified self reaches authoritative native self proof");
 }
'''+END
BUILDERS=dict(dynamic=dynamic,observer=observer,visibility=visibility,provider=provider,sync=sync,bind=bind,metadata=metadata)
EXTRAS={
'org/json/JSONObject.java':'package org.json;public final class JSONObject {private final String name;public JSONObject(String input){name=input;}public String getString(String key)throws JSONException{if(!key.equals("name"))throw new JSONException();return name;}}',
'org/json/JSONException.java':'package org.json;public final class JSONException extends Exception {}',
'android/app/ActivityThread.java':'package android.app;public final class ActivityThread {public static String owner="own";public static String currentPackageName(){return owner;}}',
'android/os/Binder.java':'package android.os;public final class Binder {public static int uid=101;public static int getCallingUid(){return uid;}}',
'android/os/Process.java':'package android.os;public final class Process {public static int myUid(){return 101;}}',
'android/os/UserHandle.java':'package android.os;public final class UserHandle {public static int getUserId(int uid){return uid/100000;}}',
'android/content/pm/ProviderInfo.java':'package android.content.pm;public final class ProviderInfo {}',
'android/content/pm/PackageManager.java':'package android.content.pm;public final class PackageManager {public static final int GET_SHARED_LIBRARY_FILES=1,GET_URI_PERMISSION_PATTERNS=2;}',
'adapter/core/GmsM403Flags.java':'package adapter.core;public final class GmsM403Flags {public static boolean on=true;public static boolean content(){return on;}public static boolean anyEnabled(){return true;}}',
'adapter/core/GmsM403Runtime.java':'package adapter.core;public final class GmsM403Runtime {public static String prepared;public static String preparedPackageName(){return prepared;}public static Identity principal(){return new Identity();}public static final class Identity {public String packageName="owner";}}',
'android/content/ContentResolver.java':'package android.content;public final class ContentResolver {public static final int NOTIFY_SYNC_TO_NETWORK=1;}',
}
def main():
 texts={n:(ROOT/n).read_text() for n in FILES}
 if mutanchors.only():
  for name,path,old,new,case in MUTANTS:mutanchors.check(name,texts[path],old)
  mutanchors.done(len(MUTANTS))
 p=argparse.ArgumentParser();p.add_argument('--jdk',type=Path);p.add_argument('--out',type=Path);p.add_argument('--source-root',type=Path,default=ROOT);p.add_argument('--selftest-mutations',action='store_true');p.add_argument('--cases');a=p.parse_args()
 if a.jdk is None:a.jdk=hostreq.jdk_bin(Path(__file__).name).parent
 if a.out is None:
  root=Path.home()/'.cache/westlake-host-tests'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-m403-boundaries');root.mkdir(parents=True,exist_ok=True);a.out=Path(tempfile.mkdtemp(dir=root))/'receipt'
 a.out.mkdir(parents=True,exist_ok=False);texts={n:(a.source_root/n).read_text() for n in FILES};save(a.out/'SOURCE-SHA256.json',{n:hashlib.sha256(t.encode()).hexdigest() for n,t in texts.items()});results=[]
 if run(a.out,'java-version',[a.jdk/'bin/java','-version']).returncode:return 1
 chosen=set(BUILDERS) if not a.cases else set(a.cases.split(','))
 jobs=[(case,None,None,None,case) for case in BUILDERS if case in chosen]+([m for m in MUTANTS if m[4] in chosen] if a.selftest_mutations else [])
 for name,path,old,new,case in jobs:
  d=a.out/name;d.mkdir();src=dict(texts)
  if path:
   count=src[path].count(old)
   if count<1:raise ValueError('BADPAT '+name)
   src[path]=src[path].replace(old,new)
  unit=d/'Main.java';unit.write_text(BUILDERS[case](src));sources=[unit]
  for n,body in EXTRAS.items():q=d/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(body);sources.append(q)
  classes=d/'classes';classes.mkdir();q=run(d,'javac',[a.jdk/'bin/javac','--release','17','-d',classes]+sources)
  if q.returncode:verdict='NOCOMPILE'
  else:
   q=run(d,'java',[a.jdk/'bin/java','-cp',classes,'Main']);ok=q.returncode==0 and b'M403_BOUNDARY_PASS' in q.stdout;assertion=q.returncode==1 and b'java.lang.AssertionError' in q.stderr
   verdict=('PASS' if ok else 'FAIL' if assertion else 'ERROR') if path is None else 'KILLED' if assertion else 'SURVIVED' if ok else 'ERROR'
  results.append(dict(case=name,verdict=verdict));save(a.out/'RESULT.json',dict(cases=results,scope=__doc__))
  if verdict not in ('PASS','KILLED'):return 1
 print('M403_BOUNDARIES_PASS mutants='+str(len(MUTANTS) if a.selftest_mutations else 0));return 0
if __name__=='__main__':sys.exit(main())
