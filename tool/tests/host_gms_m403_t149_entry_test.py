#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile real T149/AMS entry bodies with actually applied AOSP17 lifecycle methods.
Actual scheduleReceiver, handleReceiver, PendingResult.finish/sendFinished and goAsync execute.
Platform objects, APK instantiation, BMS and D2/Binder transport remain explicit host fixtures.
No ART, OH backend, installed signer, real IPC, device or cold-start success is qualified here.
"""
import argparse,datetime,hashlib,importlib.util,json,os,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
RUNTIME='src/framework/app-bridge/broadcast/java/T149AndroidRuntime.java'
EXECUTOR='src/framework/app-bridge/broadcast/java/T149ManifestBroadcastExecutor.java'
LAUNCHER='src/framework/app-bridge/broadcast/java/AndroidManifestProcessLauncher.java'
AMS='src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'
PATCH='src/aosp_patches/frameworks/base/core/java/android/app/ActivityThread.java.patch'
PRODUCTION=[RUNTIME,EXECUTOR,LAUNCHER,AMS,'src/framework/app-bridge/broadcast/java/ManifestProcessLauncher.java','src/framework/app-bridge/activity/java/D2HandleTransport.java','src/framework/app-bridge/activity/java/D2ServiceRouter.java','src/framework/app-bridge/core/java/GmsM403Flags.java','src/framework/app-bridge/contentprovider/java/OwnSyncThreads.java','src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java',PATCH]
CASES=['actual-caller','finish-source','finish-uid','callback-pid','options','permission-flip','ces-package-flip','ces-permissions','two-live','off','off-stale-property','interleave','instantiate','receive-throw','early','early-throw','no-cold','issuer','user','excluded','replay','claim-stale','claim-late','claim-off','finish-late','install-change','intent-reference']
MUTANTS=[
 ('TENTRY15_legacy_d2','src/framework/app-bridge/core/java/GmsM403Flags.java',
  'return GmsD2Feature.enabled();',
  'return GmsD2Feature.enabled() || android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2",false);',1,'off-stale-property'),
 ('U1_legacy_manifest_subflag','src/framework/app-bridge/core/java/GmsM403Flags.java',
  'public static boolean manifestReceivers() {return d2();}',
  'public static boolean manifestReceivers() {return d2()||android.os.SystemProperties.getBoolean("persist.nanhaiplus.gms.manifest_receivers",false);}',1,'off-stale-property'),
 ('U1_broadcast_routes_double_read','src/framework/app-bridge/core/java/GmsM403Flags.java',
  'boolean enabled = d2();\n        return new BroadcastRoutes(enabled, enabled);',
  'return new BroadcastRoutes(d2(), d2());',1,'ces-package-flip'),
 ('TENTRY16_legacy_schedule',PATCH,'if (sAdapterT149HookActive) {',
  'if (sAdapterT149HookActive || (android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false) && android.os.SystemProperties.getBoolean("persist.nanhaiplus.gms.manifest_receivers", false))) {',
  1,'off-stale-property'),
 ('R5_options_policy',AMS,'(m403Options!=null&&!m403Options.isEmpty())||','',1,'options'),
 ('R6_gate_and_permission_policy',AMS,'if(m403Manifest && m403Action','if(adapter.core.GmsM403Flags.manifestReceivers() && m403Action',1,'permission-flip'),
 ('R1_actual_uid',RUNTIME,'actualUid!=peer.uid||android.os.UserHandle.getUserId(actualUid)!=session.user','false',1,'actual-caller'),
 ('R2_finish_source',RUNTIME,'requireFrameworkFrame(frames.get(1),"android.content.BroadcastReceiver$PendingResult","sendFinished");','frames.get(1);',1,'finish-source'),
 ('R3_finish_uid',RUNTIME,'actualUid!=task.record.receiver.owner.uid||android.os.UserHandle.getUserId(actualUid)!=task.record.receiver.user','false',1,'finish-uid'),
 ('R4_callback_token',RUNTIME,'||!completionToken.equals(result.getStringExtra(COMPLETION_TOKEN))','',1,'callback-pid'),
 ('R7_CES_restrictions',AMS,'if(m403Action&&((m403Options!=null&&!m403Options.isEmpty())','if(false&&((m403Options!=null&&!m403Options.isEmpty())',1,'ces-package-flip'),
 ('TENTRY14_sender_parallel',RUNTIME,'ticket=workers.submit(session,intent,true,','ticket=workers.submit(session,intent,false,',1,'two-live'),
 ('TENTRY13_busy_drop',RUNTIME,'while(pending!=null){','while(pending!=null){if(pending!=null)throw new IllegalStateException("busy");',1,'two-live'),
 ('TENTRY12_revoke_hook',PATCH,'if (sAdapterT149HookActive) {','if (false) {',1,'claim-off'),
 ('TENTRY1_shared_finish',RUNTIME,'who==task.sharedToken||who!=task.deliveryToken','(who!=task.sharedToken&&who!=task.deliveryToken)',1,'interleave'),
 ('TENTRY2_exact_intent',RUNTIME,'task.registeredIntent!=intent','false',2,'intent-reference'),
 ('TENTRY3_normal_return',RUNTIME,'||(!task.normalReturned&&!task.aborted)','',1,'early'),
 ('TENTRY4_abort_success',RUNTIME,'task.aborted?T149ManifestBroadcastExecutor.Completion.FAILED:','task.aborted?T149ManifestBroadcastExecutor.Completion.FINISHED:',1,'receive-throw'),
 ('TENTRY5_claim_current',RUNTIME,'task.record.requireCurrent(intent.getAction());task.sender.requireSame','task.sender.requireSame',1,'claim-stale'),
 ('TENTRY6_claim_deadline',RUNTIME,'||Thread.currentThread().isInterrupted()||SystemClock.elapsedRealtime()>=task.deadline','||Thread.currentThread().isInterrupted()',1,'claim-late'),
 ('TENTRY7_endpoint_replay',RUNTIME,'if(!consumed.compareAndSet(false,true))','if(false&&!consumed.compareAndSet(false,true))',1,'replay'),
 ('TENTRY8_no_backend',LAUNCHER,'return LaunchOutcome.failed(State.LAUNCH_FAILED,"OH headless process-start backend unavailable");','return LaunchOutcome.ready(State.COLD_STARTED_READY,request,new D2ServiceRouter.Peer(request.targetApp.uid,123));',1,'no-cold'),
 ('TENTRY9_issuer',EXECUTOR,'caller.getClassLoader()!=T149ManifestBroadcastExecutor.class.getClassLoader()\n                ||!issuer.getName().equals("adapter.broadcast.T149AndroidRuntime")','false',1,'issuer'),
 ('TENTRY10_excluded',RUNTIME,'if(java.util.Arrays.asList(excluded).contains(record.receiver.owner.packageName))continue;','if(false)continue;',1,'excluded'),
 ('TENTRY11_control_extras',RUNTIME,'intent.removeExtra(CALLBACK);intent.removeExtra(DEADLINE);','intent.hashCode();',1,'interleave'),
]
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def run(d,n,argv,cwd=None,timeout=40):
 save(d/(n+'.argv.json'),[str(x) for x in argv])
 try:q=subprocess.run(argv,cwd=cwd,capture_output=True,timeout=timeout)
 except subprocess.TimeoutExpired as error:
  (d/(n+'.stdout')).write_bytes(error.stdout or b'');(d/(n+'.stderr')).write_bytes(error.stderr or b'');(d/(n+'.rc')).write_text('TIMEOUT\n');raise
 (d/(n+'.stdout')).write_bytes(q.stdout);(d/(n+'.stderr')).write_bytes(q.stderr);(d/(n+'.rc')).write_text(str(q.returncode)+'\n');return q

def member(text,signature,indent=4,optional=False):
 found=re.findall(r'^'+(' '*indent)+signature+r'[^\{]*\{\n.*?^'+(' '*indent)+r'\}',text,re.M|re.S)
 if optional and not found:return ''
 if len(found)!=1:raise ValueError('extraction '+signature+' matches='+str(len(found)))
 return found[0]

def mutation(text,old,new,count):
 count=int(count)
 if text.count(old)!=count:raise ValueError('mutation anchor count '+old+' '+str(text.count(old)))
 return text.replace(old,new,count)

def extra_mutation(name,texts):
 if name=='R5_options_policy':
  anchor='options!=null&&!options.isEmpty()||'
  if texts[RUNTIME].count(anchor)!=1:raise ValueError('options scheduler anchor')
  texts[RUNTIME]=texts[RUNTIME].replace(anchor,'',1)
 if name=='R6_gate_and_permission_policy':
  anchor='if(options!=null&&!options.isEmpty()||(requiredPermissions!=null&&requiredPermissions.length>0)||(excludePermissions!=null&&excludePermissions.length>0))'
  if texts[RUNTIME].count(anchor)!=1:raise ValueError('restriction scheduler anchor')
  texts[RUNTIME]=texts[RUNTIME].replace(anchor,'if(false)',1)
 return texts

def compile_case(d,texts,platform,at,br,jdk,main_source):
 tree=d/'aosp';target=tree/'frameworks/base/core/java/android/app/ActivityThread.java';target.parent.mkdir(parents=True);target.write_text(at)
 change=d/'ActivityThread.patch';change.write_text(texts[PATCH])
 q=run(d,'apply-patch',['/usr/bin/patch','--batch','-p1','-i',str(change.resolve())],tree)
 if q.returncode:return None,'APPLY_ERROR'
 patched=target.read_text();(d/'AOSP-APPLIED-SHA256.json').write_text(json.dumps(dict(activitythread=hashlib.sha256(patched.encode()).hexdigest(),broadcastreceiver=hashlib.sha256(br.encode()).hexdigest()),indent=2)+'\n')
 files=dict(platform.STUBS)
 for n in PRODUCTION:
  if n in (AMS,PATCH):continue
  body=texts[n];package=re.search(r'^package ([\w.]+);',body,re.M).group(1)
  files[package.replace('.','/')+'/'+Path(n).name]=body
 body=platform.ACTIVITY_THREAD.replace('// RECEIVER_DATA',member(patched,r'public static final class ReceiverData'))
 schedule=member(patched,r'public final void scheduleReceiver\(',8)
 schedule=schedule.replace('Class.forName("adapter.broadcast.T149AndroidRuntime")',
                           'lookupReceiverHook("adapter.broadcast.T149AndroidRuntime")')
 body=body.replace('// SCHEDULE',schedule)
 body=body.replace('// ACTIVATE',member(patched,r'public static void enableAdapterT149Hook\(',optional=True))
 body=body.replace('// LIFECYCLE',member(patched,r'private static void ohT149Lifecycle\(',optional=True))
 body=body.replace('// HANDLE',member(patched,r'private void handleReceiver\('));files['android/app/ActivityThread.java']=body
 body=platform.BROADCAST_RECEIVER.replace('// PENDING',member(br,r'public static class PendingResult')).replace('// ASYNC',member(br,r'public final PendingResult goAsync\(')).replace('// SET_PENDING',member(br,r'public final void setPendingResult\(')).replace('// GET_PENDING',member(br,r'public final PendingResult getPendingResult\('))
 files['android/content/BroadcastReceiver.java']=body
 broadcast=member(texts[AMS],r'public int broadcastIntentWithFeature\(')
 files['adapter/activity/ActivityManagerAdapter.java']=platform.AMS.replace('// START',member(texts[AMS],r'public static int startManifestProcess\(',optional=True)).replace('// FINISH',member(texts[AMS],r'public void finishReceiver\(')).replace('// BROADCAST_PREFIX',broadcast).replace('// DELIVER_ORDERED',member(texts[AMS],r'private static void deliverOrderedResultReceiver\(',optional=True))
 files['adapter/broadcast/GmsT149LifecycleTest.java']=main_source
 sources=[]
 for name,source in files.items():
  p=d/'src'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(source);sources.append(p)
 classes=d/'classes';classes.mkdir();q=run(d,'javac',[jdk/'bin/javac','--release','17','-Xlint:all','-Werror','-d',classes]+sources,timeout=60)
 return (classes,None) if q.returncode==0 else (None,'NOCOMPILE')

def main():
 own={n:(ROOT/n).read_text() for n in PRODUCTION}
 if mutanchors.only():
  for name,path,old,new,count,case in MUTANTS:
   count=int(count)
   if name.startswith('R5') or name.startswith('R6'):
    candidate=dict(own);candidate[path]=mutation(candidate[path],old,new,count);extra_mutation(name,candidate);mutanchors.require(name,own[path].count(old)==count,'entry+scheduler compound policy')
   elif count==1:mutanchors.check(name,own[path],old)
   else:mutanchors.call(name,lambda text,o=old,n=new,c=count:mutation(text,o,n,c),own[path])
  mutanchors.done(len(MUTANTS))
 p=argparse.ArgumentParser();p.add_argument('--jdk',type=Path);p.add_argument('--aosp',type=Path);p.add_argument('--pristine',type=Path);p.add_argument('--out',type=Path);p.add_argument('--compare-old',type=Path);p.add_argument('--selftest-mutations',action='store_true');p.add_argument('--cases');p.add_argument('--old-label',default='old5d17a3d1');a=p.parse_args()
 if a.jdk is None:a.jdk=hostreq.jdk_bin('host_gms_m403_t149_entry_test.py').parent
 if a.aosp is None:a.aosp=Path(os.environ.get('AOSP_ROOT','~/aosp'))
 if a.out is None:
  parent=Path.home()/'.cache/westlake-host-tests'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-t149-lifecycle');parent.mkdir(parents=True,exist_ok=True);a.out=Path(tempfile.mkdtemp(dir=parent))/'receipt'
 a.out.mkdir(parents=True,exist_ok=False)
 fixture=ROOT/'tool/tests/fixtures/gms_m403_t149/platform.py';test=ROOT/'tool/tests/java/GmsT149LifecycleTest.java'
 import types
 fixture_bytes=fixture.read_bytes();main_bytes=test.read_bytes();platform=types.SimpleNamespace();exec(compile(fixture_bytes,str(fixture),'exec'),platform.__dict__)
 pins={n:hashlib.sha256(own[n].encode()).hexdigest() for n in PRODUCTION}
 pins.update({str(fixture.relative_to(ROOT)):hashlib.sha256(fixture_bytes).hexdigest(),str(test.relative_to(ROOT)):hashlib.sha256(main_bytes).hexdigest(),str(Path(__file__).relative_to(ROOT)):hashlib.sha256(Path(__file__).read_bytes()).hexdigest()});save(a.out/'SOURCE-SHA256.json',pins)
 if run(a.out,'java-version',[a.jdk/'bin/java','-version']).returncode:return 1
 project=a.aosp/'frameworks/base';contents=[]
 provenance=json.loads((a.pristine/'SOURCE-PROVENANCE.json').read_text()) if a.pristine else None
 for name,leaf in [('activitythread','core/java/android/app/ActivityThread.java'),('broadcastreceiver','core/java/android/content/BroadcastReceiver.java')]:
  if a.pristine:
   raw=(a.pristine/Path(leaf).name).read_bytes()
   if hashlib.sha256(raw).hexdigest()!=provenance['files'][Path(leaf).name]['sha256']:raise ValueError('pristine source pin')
   (a.out/('pristine-'+name+'.stdout')).write_bytes(raw)
  else:
   q=run(a.out,'pristine-'+name,['git','-C',str(project),'show','HEAD:'+leaf])
   if q.returncode:return 1
   raw=q.stdout
  contents.append(raw.decode())
 if provenance:save(a.out/'AOSP-PROVENANCE.json',provenance)
 at,br=contents;main_source=main_bytes.decode();results=[];cases=CASES if not a.cases else a.cases.split(',');variants=[('candidate',own,cases)]
 if a.compare_old is not None:variants.append((a.old_label,{n:(a.compare_old/n).read_text() for n in PRODUCTION},cases))
 for label,texts,cases in variants:
  d=a.out/label;d.mkdir();classes,error=compile_case(d,texts,platform,at,br,a.jdk,main_source)
  if error:save(a.out/'RESULT.json',dict(error=error,variant=label,cases=results));return 1
  for case in cases:
   q=run(d,'run-'+case,[a.jdk/'bin/java','-cp',classes,'adapter.broadcast.GmsT149LifecycleTest',case],timeout=12)
   success=q.returncode==0 and ('GMS_T149_LIFECYCLE_PASS case='+case).encode() in q.stdout
   assertion=q.returncode==1 and b'java.lang.AssertionError' in q.stderr and b'timeout ' not in q.stderr
   verdict='PASS' if success else 'FAIL' if assertion else 'ERROR'
   expected='PASS' if label=='candidate' or case=='off' else 'FAIL'
   results.append(dict(variant=label,case=case,verdict=verdict,expected=expected));save(a.out/'RESULT.json',dict(cases=results,scope=__doc__))
   if verdict!=expected:return 1
 if a.selftest_mutations:
  for name,path,old,new,count,case in MUTANTS:
   d=a.out/name;d.mkdir();texts=dict(own);texts[path]=mutation(texts[path],old,new,count);texts=extra_mutation(name,texts);classes,error=compile_case(d,texts,platform,at,br,a.jdk,main_source)
   if error:results.append(dict(case=name,verdict=error));save(a.out/'RESULT.json',dict(cases=results));return 1
   q=run(d,'run',[a.jdk/'bin/java','-cp',classes,'adapter.broadcast.GmsT149LifecycleTest',case],timeout=12)
   verdict='KILLED' if q.returncode==1 and b'java.lang.AssertionError' in q.stderr and b'timeout ' not in q.stderr else 'SURVIVED' if q.returncode==0 else 'ERROR'
   results.append(dict(case=name,scenario=case,verdict=verdict));save(a.out/'RESULT.json',dict(cases=results,scope=__doc__))
   if verdict!='KILLED':return 1
 print('GMS_T149_ENTRY_HOST_PASS variants='+str(len(variants))+' mutants='+str(len(MUTANTS) if a.selftest_mutations else 0));return 0
if __name__=='__main__':sys.exit(main())
