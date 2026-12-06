#!/usr/bin/env python3
"""Execute real ContentService sync dispatch and GmsLocalSync request/cancel methods.
Android Bundle/SyncRequest and scheduler/account state are explicit host boundary fixtures.
Does not prove real bind/adapter execution, persistent periodic sync or a device lifecycle.
"""
import argparse
import hashlib
import datetime
import tempfile
import json
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None
import hostreq
ROOT=Path(__file__).resolve().parents[2]
SERVICE='src/framework/app-bridge/contentprovider/java/ContentServiceAdapter.java'
LOCAL='src/framework/app-bridge/contentprovider/java/GmsLocalSync.java'
MUTANTS=[
 ('E01_sync_entry',SERVICE,'if(adapter.core.GmsM403Flags.content()){GmsLocalSync.get().request(request,callingPackage);return;}', 'if(adapter.core.GmsM403Flags.content()){return;}',1),
 ('E02_sync_user_entry',SERVICE,'GmsLocalSync.get().checkUser(userId);GmsLocalSync.get().request(request,callingPackage);return;', 'GmsLocalSync.get().request(request,callingPackage);return;',1),
 ('E03_cancel_entry',SERVICE,'GmsLocalSync.get().cancelRequest(request);return;','return;',1),
 ('E04_feature_off',SERVICE,'if(adapter.core.GmsM403Flags.content()){GmsLocalSync.get().request(request,callingPackage);return;}','if(true){GmsLocalSync.get().request(request,callingPackage);return;}',1),
 ('E05_periodic_request',LOCAL,'if(request.isPeriodic())throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");\n        request(', 'if(false)throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");\n        request(',1),
 ('E06_cancel_exact_extras',LOCAL,'job!=null&&sameExtras(job.extras,extras)','job!=null',1),
 ('E07_cancel_owner',LOCAL,'requireAccount(request.getAccount());','current();',1),
 ('E08_extras_values',LOCAL,'||!java.util.Objects.equals(left.get(key),right.get(key))','',1),
 ('E09_extras_size',LOCAL,'if(left.size()!=right.size())return false;','if(false)return false;',1),
 ('E10_service_component',SERVICE,'if(component!=null)throw new UnsupportedOperationException("UNSUPPORTED_SYNC_SERVICE_COMPONENT");','if(false)throw new UnsupportedOperationException("UNSUPPORTED_SYNC_SERVICE_COMPONENT");',1),
 ('E11_periodic_cancel',LOCAL,'if(request.isPeriodic())throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");\n        requireAccount(', 'if(false)throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");\n        requireAccount(',1),
]
def method(text,signature):
 found=re.findall(r'^    '+signature+r'[^\{]*\{\n.*?^    \}',text,re.M|re.S)
 if len(found)!=1:raise ValueError('method count '+signature+' '+str(len(found)))
 return found[0]
def save(p,obj):p.write_text(json.dumps(obj,indent=2)+'\n')
def run(out,name,argv):
 save(out/(name+'.argv.json'),[str(x) for x in argv]);q=subprocess.run(argv,capture_output=True,timeout=30)
 (out/(name+'.stdout')).write_bytes(q.stdout);(out/(name+'.stderr')).write_bytes(q.stderr);(out/(name+'.rc')).write_text(str(q.returncode)+'\n');return q
COMMON='''import java.util.*;
final class Account {final String name;Account(String n){name=n;}public boolean equals(Object o){return o instanceof Account&&name.equals(((Account)o).name);}public int hashCode(){return name.hashCode();}}
final class Bundle {final Map<String,Object> data=new HashMap<>();Bundle(){}Bundle(Bundle b){data.putAll(b.data);}int size(){return data.size();}Set<String> keySet(){return data.keySet();}boolean containsKey(String k){return data.containsKey(k);}Object get(String k){return data.get(k);}Bundle put(String k,Object v){data.put(k,v);return this;}}
final class SyncRequest {final Account a;final String authority;final Bundle extras;final boolean periodic;SyncRequest(Account a,String p,Bundle b,boolean v){this.a=a;authority=p;extras=b;periodic=v;}boolean isPeriodic(){return periodic;}Account getAccount(){return a;}String getProvider(){return authority;}Bundle getBundle(){return extras;}}
final class ComponentName {}
final class ContentResolver {static void validateSyncExtrasBundle(Bundle b){Objects.requireNonNull(b);}}
'''
LOCAL_CLASS='''final class GmsLocalSync {
 static final GmsLocalSync INSTANCE=new GmsLocalSync();static GmsLocalSync get(){return INSTANCE;}
 int requests,cancels;boolean valid=true;Account account=new Account("own");String requestedPackage;Bundle requestedExtras;
 void current(){if(!valid)throw new SecurityException("scope revoked");}void requireAccount(Account a){current();if(!account.equals(a))throw new SecurityException("foreign account");}
 void checkUser(int user){current();if(user!=200)throw new SecurityException("foreign user");}
 void request(Account a,String p,Bundle b,String caller){requireAccount(a);if(!"gms".equals(caller))throw new SecurityException("caller");requests++;requestedPackage=caller;requestedExtras=b;}
 void cancel(Account a,String p){current();cancels++;}
 static final class Key {final Account a;final String p;Key(Account a,String p){this.a=a;this.p=p;}public boolean equals(Object o){return o instanceof Key&&Objects.equals(a,((Key)o).a)&&Objects.equals(p,((Key)o).p);}public int hashCode(){return Objects.hash(a,p);}}
 static final class Job {final Bundle extras;boolean cancelled;Object submission=new Object();Job(Bundle b){extras=new Bundle(b);}}
 final Map<Key,Job> jobs=new HashMap<>();final Execution execution=new Execution();final class Execution {int count;void cancel(Object s){count++;}}
 // METHODS
}
'''
HARNESS='''public final class Main {
 static int checks;static void check(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}interface Action {void run();}
 static void rejects(Action a,Class<? extends RuntimeException> type){try{a.run();throw new AssertionError("accepted "+type);}catch(RuntimeException e){check(type.isInstance(e),"wrong failure "+e);}}
 public static void main(String[] ignored){
  Service service=new Service();GmsLocalSync local=GmsLocalSync.get();Bundle b=new Bundle().put("payload",17);SyncRequest r=new SyncRequest(local.account,"authority",b,false);
  adapter.core.GmsM403Flags.enabled=false;service.sync(r,"gms");check(local.requests==0,"OFF unchanged, no new scheduler");
  adapter.core.GmsM403Flags.enabled=true;service.sync(r,"gms");check(local.requests==1&&local.requestedExtras==b&&"gms".equals(local.requestedPackage),"actual sync endpoint forwards exact request");
  service.syncAsUser(r,200,"gms");check(local.requests==2,"same-user ordinary ContentResolver path");
  rejects(()->service.syncAsUser(r,201,"gms"),SecurityException.class);check(local.requests==2,"cross-user zero request");
  rejects(()->service.sync(new SyncRequest(local.account,"authority",b,true),"gms"),UnsupportedOperationException.class);check(local.requests==2,"periodic not silently accepted");
  local.valid=false;rejects(()->service.sync(r,"gms"),SecurityException.class);local.valid=true;check(local.requests==2,"revoked no request");
  rejects(()->service.sync(r,"other"),SecurityException.class);check(local.requests==2,"caller mismatch no request");
  GmsLocalSync.Job job=new GmsLocalSync.Job(b);local.jobs.put(new GmsLocalSync.Key(local.account,"authority"),job);
  service.cancelRequest(new SyncRequest(local.account,"authority",new Bundle(b).put("payload",18),false));check(!job.cancelled&&local.execution.count==0,"different payload not cancelled");
  service.cancelRequest(new SyncRequest(local.account,"authority",new Bundle(b).put("extra",1),false));check(!job.cancelled,"different extras cardinality not cancelled");
  rejects(()->service.cancelRequest(new SyncRequest(new Account("other"),"authority",b,false)),SecurityException.class);
  rejects(()->service.cancelRequest(new SyncRequest(local.account,"authority",b,true)),UnsupportedOperationException.class);
  service.cancelRequest(r);check(job.cancelled&&local.execution.count==1,"exact request reaches cancellation");
  rejects(()->service.cancelSync(local.account,"authority",new ComponentName()),UnsupportedOperationException.class);check(local.cancels==0,"component not interpreted as provider wildcard");
  service.cancelSync(local.account,"authority",null);check(local.cancels==1,"provider cancellation retained");
  System.out.println("GMS_M403_CONTENT_ENTRY_PASS assertions="+checks);
 }
}
'''
def main():
 originals={n:(ROOT/n).read_text() for n in [SERVICE,LOCAL]}
 if mutanchors.only():
  for name,path,old,new,count in MUTANTS:
   if originals[path].count(old)!=count:raise ValueError('BADPAT '+name)
   mutanchors.call(name,lambda text,o=old,n=new,c=count:text.replace(o,n,c),originals[path])
  mutanchors.done(len(MUTANTS))
 p=argparse.ArgumentParser();p.add_argument('--jdk',type=Path);p.add_argument('--out',type=Path);p.add_argument('--mutations','--selftest-mutations',action='store_true');a=p.parse_args()
 if a.jdk is None:a.jdk=hostreq.jdk_bin('host_gms_m403_content_entry_test.py').parent
 if a.out is None:
  parent=Path.home()/'.cache/westlake-host-tests'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-m403-content');parent.mkdir(parents=True,exist_ok=True)
  a.out=Path(tempfile.mkdtemp(dir=parent))/'receipts'
 a.out.mkdir(parents=True,exist_ok=False)
 save(a.out/'SOURCE-SHA256.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in [SERVICE,LOCAL,str(Path(__file__).relative_to(ROOT))]})
 if run(a.out,'java-version',[a.jdk/'bin/java','-version']).returncode:return 1
 results=[]
 for name,path,old,new,count in [('baseline',None,None,None,None)]+(MUTANTS if a.mutations else []):
  d=a.out/name;d.mkdir();texts=dict(originals)
  if path:
   if texts[path].count(old)!=count:raise ValueError('BADPAT '+name)
   texts[path]=texts[path].replace(old,new,count)
  service='\n'.join(method(texts[SERVICE],x) for x in [r'private static void requireProviderSyncTarget\(',r'public void sync\(',r'public void syncAsUser\(',r'public void cancelRequest\(',r'public void cancelSync\('])
  local='\n'.join(method(texts[LOCAL],x) for x in [r'public void request\(SyncRequest',r'public void cancelRequest\(',r'private static boolean sameExtras\('])
  unit=d/'Main.java';unit.write_text(COMMON+LOCAL_CLASS.replace('// METHODS',local)+'final class Service {void logNoEquiv(String ignored){}\n'+service+'}\n'+HARNESS)
  flags=d/'adapter/core/GmsM403Flags.java';flags.parent.mkdir(parents=True);flags.write_text('package adapter.core;public final class GmsM403Flags {public static boolean enabled;public static boolean content(){return enabled;}}\n')
  classes=d/'classes';classes.mkdir();q=run(d,'javac',[a.jdk/'bin/javac','-Xlint:all','-Werror','-d',classes,unit,flags])
  if q.returncode:verdict='NOCOMPILE'
  else:
   q=run(d,'java',[a.jdk/'bin/java','-cp',classes,'Main']);ok=q.returncode==0 and b'GMS_M403_CONTENT_ENTRY_PASS' in q.stdout
   verdict=('PASS' if ok else 'FAIL') if path is None else ('KILLED' if q.returncode!=0 and b'AssertionError' in q.stderr else 'SURVIVED' if ok else 'ERROR')
  results.append(dict(case=name,verdict=verdict));save(a.out/'RESULT.json',dict(cases=results,scope=__doc__))
  if verdict not in ('PASS','KILLED'):return 1
 print('GMS_M403_CONTENT_ENTRY_HOST_PASS mutants='+str(len(results)-1));return 0
if __name__=='__main__':sys.exit(main())
