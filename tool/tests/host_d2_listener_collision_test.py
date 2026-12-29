#!/usr/bin/env python3
# host-suite: covers tool/tests/host_d2_listener_collision_test.py
# host-suite: covers src/framework/app-bridge/activity/** src/framework/app-bridge/core/java/GmsD2Feature.java
"""Real Linux abstract socket collision/stop tests; BMS/AppMgr and exit delivery are host boundaries."""
import argparse, hashlib, importlib.util, json, os, platform, shutil, subprocess, sys, tempfile, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT/'src/framework/app-bridge/activity/java'
NATIVE = JAVA.parent/'jni'
FIXTURE = Path(__file__).resolve().parent/'d2_listener'
MUTANTS = [
 ('D2LC27_RECAPTURE_REGISTER_IDENTITY',JAVA/'D2AndroidHandleTransport.java',
  '            Object listenerIdentity) throws IOException {\n',
  '            Object listenerIdentity) throws IOException {\n        listenerIdentity = D2RemoteServiceBindings.startAndGetListenerIdentity(ActivityThread.currentApplication(), target.process);\n',
  'publish-before-register-generation'),
 ('D2LC25_REGISTER_GENERATION',JAVA/'D2AndroidHandleTransport.java','if (!D2RemoteServiceBindings.isCurrentListener(listenerIdentity))','if (!D2RemoteServiceBindings.isListening())','register-generation'),
 ('D2LC26_PUBLISH_GENERATION',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','if(!D2RemoteServiceBindings.isCurrentListener(listenerIdentity))','if(!D2RemoteServiceBindings.isListening())','publish-generation'),

 ('D2LC24_SLEEP_NOT_WAKEUP',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','                    if(!publicationDone.await(500,java.util.concurrent.TimeUnit.MILLISECONDS))throw new IOException("D2 provider publication pending");','                    Thread.sleep(500);','pending-success'),

 ('D2LC22_PREMATURE_DONE',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','                    publications.put(authority,registration);','                    publicationReady.set(true);publicationDone.countDown();\n                    publications.put(authority,registration);','precommit-provider'),
 ('D2LC23_NO_PENDING_WAIT',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','if(!publicationDone.await(500,java.util.concurrent.TimeUnit.MILLISECONDS))','if(!publicationDone.await(0,java.util.concurrent.TimeUnit.MILLISECONDS))','pending-success'),

 ('D2LC21_NO_ACTIVATION',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','                    publicationReady.set(true);','                    // removed activation','provider-ready'),

 ('D2LC18_EARLY_PROVIDER',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','                if(!publicationReady.get())throw new IOException("D2 provider publication pending");','                // removed activation fence','failed-provider'),
 ('D2LC19_REGISTER_MONITOR',JAVA/'D2AndroidHandleTransport.java','synchronized (D2RemoteServiceBindings.class)','synchronized (endpoints)','register-linearize'),
 ('D2LC20_PUBLISH_MONITOR',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','synchronized(D2RemoteServiceBindings.class)','synchronized(publications)','publish-linearize'),

 ('D2LC15_REGISTER_FENCE',JAVA/'D2AndroidHandleTransport.java','                if (!D2RemoteServiceBindings.isCurrentListener(listenerIdentity)) throw new IOException("D2 listener unavailable");','                // removed retirement fence','register-stop'),
 ('D2LC16_PUBLISH_FENCE',ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java','                    if(!D2RemoteServiceBindings.isCurrentListener(listenerIdentity))throw new IOException("D2 listener retired before provider commit");','                    // removed publication retirement fence','publish-stop'),
 ('D2LC17_SINGLETON_INDEX',JAVA/'D2ListenerOwner.java','if (!D2PeerIdentity.matchesProcess(peer, installed, process))','if (installed.uidMembers().size() != 1 && !D2PeerIdentity.matchesProcess(peer, installed, process))','index-singleton'),

 ('D2LC13_QUOTA_RELEASE',JAVA/'D2RemoteServiceBindings.java','() -> sessions.release(slot)','() -> {}','quota-release'),
 ('D2LC14_CLOSED_SOCKET',JAVA/'D2RemoteServiceBindings.java','        if (socket != null) socket.requireOpen();','        // removed socket identity gate','closed-socket'),
 ('D2LC1_BIND_TYPE',NATIVE/'d2_socket_jni.cpp','? "java/net/BindException" : "java/io/IOException"','? "java/io/IOException" : "java/io/IOException"','release'),
 ('D2LC2_NO_RETRY',JAVA/'D2ListenerRetry.java','if (waits == DELAYS_MS.length ||','if (true ||','release'),
 ('D2LC3_FOREIGN_UID',JAVA/'D2ListenerOwner.java','peer.uid != uid ||','false ||','foreign'),
 ('D2LC4_SHARED_UID',JAVA/'D2ListenerOwner.java','!D2PeerIdentity.matchesProcess(peer, installed, process)','false','shared'),
 ('D2LC5_FALSE_SUCCESS',JAVA/'D2RemoteServiceBindings.java','AdapterLog.w(TAG, "D2 listener unavailable: " + denied);','started = true; AdapterLog.w(TAG, "D2 listener unavailable: " + denied);','timeout'),
 ('D2LC12_EARLY_RETIRE',JAVA/'D2RemoteServiceBindings.java','        } finally {\n            if (sessions != null) sessions.endHandshake(slot);\n            if (!handedOff) {\n                accepted.close();','        } finally {\n            if (sessions != null) sessions.endHandshake(slot);\n            synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n            if (!handedOff) {\n                accepted.close();','async-stop'),
 ('D2LC11_LATE_BIND',JAVA/'D2RemoteServiceBindings.java','                requireBeforeLocalBind(listener, socket, deadline);','                // removed retirement gate','local-bind-stop'),
 ('D2LC10_DROP_DEFERRED',JAVA/'D2RemoteServiceBindings.java',
  '        D2SocketTransport.accept(accepted, owner, process, services, deadline, release,\n                publications, onActivated);',
  '        D2SocketTransport.accept(accepted, owner, process, services, deadline, release,\n                publications, onActivated);\n        synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }','async-stop'),
 ('D2LC9_ENTRY_GATE',JAVA/'D2RemoteServiceBindings.java','        requireActiveListener(listener);\n        D2SocketTransport.accept(accepted, owner, process, services, deadline, release,\n                publications, onActivated);','        D2SocketTransport.accept(accepted, owner, process, services, deadline, release,\n                publications, onActivated);','queued-stop'),
 ('D2LC8_PROOF_ORDER',JAVA/'D2ListenerOwner.java',
  '        if (!D2PeerIdentity.matchesProcess(peer, installed, process)) {\n            throw new IOException("D2 collision process unverified");\n        }\n        if (!installed.equals(PackageManagerAdapter.d2Installation(uid, bundle))) {\n            throw new IOException("D2 listener collision installation changed");\n        }',
  '        if (!installed.equals(PackageManagerAdapter.d2Installation(uid, bundle))) {\n            throw new IOException("D2 listener collision installation changed");\n        }\n        if (!D2PeerIdentity.matchesProcess(peer, installed, process)) {\n            throw new IOException("D2 collision process unverified");\n        }','shared-generation'),
 ('D2LC7_NO_ACCEPT_HANGUP',NATIVE/'d2_socket_jni.cpp','(state.revents & (POLLHUP | POLLERR | POLLNVAL))','false','stop'),
 ('D2LC6_NO_STOP',NATIVE/'app_scheduler_adapter.cpp','ScheduleTerminateApplication(bool isLastProcess)\n{\n    stopD2Listener();','ScheduleTerminateApplication(bool isLastProcess)\n{','stop'),
]

def extract(text, signature):
    start=text.index(signature); brace=text.index('{', start); depth=1; cursor=brace+1
    # Target bodies have no brace-bearing strings/comments. Fail count is checked by javac too.
    while depth:
        if text[cursor]=='{':depth+=1
        elif text[cursor]=='}':depth-=1
        cursor+=1
    return text[start:cursor]

def fixture(texts):
    def source(p):return texts.get(p, p.read_text())
    runtime=source(JAVA/'D2RemoteServiceBindings.java')
    start=extract(runtime,'public static void start(')+'\n'+extract(runtime,'private static Object startLocked(' if 'private static Object startLocked(' in runtime else 'private static void startLocked(')
    stop=extract(runtime,'public static void stop(')+'\n'+extract(runtime,'private static synchronized void requireActiveListener(')+'\n'+extract(runtime,'private static synchronized void trackAccepted(')+'\n'+extract(runtime,'private static void acceptOnListener(')+'\n'+extract(runtime,'private static void requireBeforeLocalBind(')+'\n'+extract(runtime,'private static Runnable retireAccepted(')+'\n'+extract(runtime,'private static void dispatchAccepted(')
    final=runtime[runtime.index('                if (activeListener == listener) {'):]
    final=final[:final.index('\n            }')]
    production_listen=extract(runtime,'private static void listen(').replace('private static void listen(', 'private static void listenProduction(',1)
    # Only metadata/service resolution is replaced. Pool, accept, quota callbacks and dispatch are production.
    production_listen=production_listen.replace('new RuntimeServices(owner, process, installed, listener)','new ListenerServices()')
    production_listen=production_listen.replace('deadline, release, publications, sessions, slot));','deadline, release, publications, sessions, slot); HostFacts.completedHandshakes.add(Boolean.TRUE); });')
    production_listen=production_listen.replace('handshakes.execute(() -> dispatchAccepted(', 'handshakes.execute(() -> { dispatchAccepted(')
    remote='''package adapter.activity;
import android.app.*;import android.os.Process;import android.os.IBinder;import android.content.*;import android.content.pm.ServiceInfo;import adapter.core.AdapterLog;import adapter.core.GmsD2Feature;
import adapter.activity.D2ServiceRouter.App;import adapter.activity.D2ServiceRouter.Peer;import adapter.activity.D2ServiceRouter.Target;import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;import java.io.*;import java.util.*;import java.util.concurrent.*;import java.util.function.Consumer;import java.util.concurrent.atomic.AtomicBoolean;
public final class D2RemoteServiceBindings {
 private static final String TAG="OH_D2Service";
 private static boolean started,stopping;private static D2UnixSocket activeListener;private static Object activeListenerIdentity;
 static final int MAX_SERVER_SESSIONS=64;
 static final int MAX_SESSIONS_PER_UID=16;
 static final int MAX_HANDSHAKES_PER_UID=4;
 static final int HANDSHAKE_QUEUE_CAPACITY=16;
 static final int PUBLICATION_WORKERS=16;
 static final long IDLE_RECLAIM_NANOS=TimeUnit.SECONDS.toNanos(30);
 private static final java.util.concurrent.locks.ReentrantLock START_LOCK=new java.util.concurrent.locks.ReentrantLock();
 private static final Set<D2UnixSocket> PENDING_HANDSHAKES=new HashSet<>();
 static boolean available(){return HostFacts.enabled;}
 public static synchronized boolean isListening(){return started;}
'''+''.join(extract(runtime,sig)+'\n' for sig in ('public static synchronized Object listenerIdentity(', 'public static Object startAndGetListenerIdentity(', 'public static synchronized boolean isCurrentListener(') if sig in runtime)+extract(runtime,'static final class ServerSessionPool')+'\n'+start+'\n'+stop+'\n'+extract(runtime,'private static boolean ownsRunningApk(')+'\n'+production_listen+'''
 private static void listen(D2UnixSocket listener,App owner,String process,String apk,D2Installation expected){
  if(HostFacts.productionLoop){listenProduction(listener,owner,process,apk,expected);return;}
  ExecutorService pubs=Executors.newCachedThreadPool(r->{Thread t=new Thread(r);t.setDaemon(true);return t;});
  try(D2UnixSocket bound=listener){for(;;){D2UnixSocket accepted=bound.accept();boolean transferred=false;
   try{trackAccepted(listener,accepted);
    HostFacts.accepted=accepted;HostFacts.acceptReady.countDown();
    if(HostFacts.holdAccepted)HostFacts.releaseAccepted.await();
    if(HostFacts.serviceMode){
      dispatchAccepted(listener,accepted,owner,process,new ListenerServices(),D2UnixSocket.handshakeDeadline(),
       retireAccepted(accepted,()->{}),pubs,null,null);
      transferred=true;HostFacts.handshakeReturned.countDown();
    }
   }finally{if(!transferred){accepted.close();synchronized(D2RemoteServiceBindings.class){PENDING_HANDSHAKES.remove(accepted);}}}
  }}
  catch(InterruptedException interrupted){Thread.currentThread().interrupt();}
  catch(IOException closed){System.err.println("ACCEPT_ENDED "+closed);}finally{synchronized(D2RemoteServiceBindings.class){
'''+final+'''}}}
}
'''
    peer=source(JAVA/'D2PeerIdentity.java')
    peer='''package adapter.activity;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
final class D2PeerIdentity {
 static final String VENDING="com.android.vending";
 private static final String VENDING_SIGNER="7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
 private static native boolean nativeMatchesProcess(int pid,int uid,int token,String bundle,String process);
'''+extract(peer,'static boolean matchesProcess(')+'\n'+extract(peer,'static boolean isOfficialVending(')+'\n'+extract(peer,'static boolean isRunningVending(')+'\n'+extract(peer,'private static String fingerprint(')+'\n}\n'
    transport=source(JAVA/'D2AndroidHandleTransport.java')
    register=extract(transport,'public Registration register(')
    for signature in ('public static Registration register(',
                      'public Registration register(Kind kind, Target target, EndpointFactory<IBinder> factory,\n'):
        if signature in transport:register+='\n'+extract(transport,signature)
    # Scheduling-only barriers immediately after the real state read; no predicate is replaced.
    register=register.replace('Published published = new Published(', 'HostFacts.beforeEndpointCommit();\n Published published = new Published(')
    register=register.replace('ignored -> new HashMap<>()', 'ignored -> new TrackedEndpoints<>()')
    android='''package adapter.activity;
import android.app.*;import android.os.*;import android.os.Process;
import adapter.activity.D2HandleTransport.*;import adapter.activity.D2ServiceRouter.*;
import java.io.*;import java.util.*;
public final class D2AndroidHandleTransport implements D2HandleTransport<IBinder>{
 private static final D2AndroidHandleTransport INSTANCE=new D2AndroidHandleTransport();
 public static D2HandleTransport<IBinder> get(){return INSTANCE;}
 private final Map<Kind,Map<String,Published>> endpoints=new HashMap<>();
 private static final class TrackedEndpoints<K,V> extends HashMap<K,V> {
  public V putIfAbsent(K key,V value){HostFacts.endpointWrites++;return super.putIfAbsent(key,value);}
 }
 public Binding<IBinder> open(App caller,Kind kind,Target target,String action){throw new AssertionError("not a collision-test open");}
 final class Published implements Registration {final Kind kind;final Target target;final EndpointFactory<IBinder> factory;
 final Set<D2Channel> accepting=new HashSet<>();private boolean closed;
 Published(Kind k,Target t,EndpointFactory<IBinder> f){kind=k;target=t;factory=f;}
'''+extract(transport[transport.rindex('        public void close() {'):],'public void close(')+'''
 }
'''+register+'\n'+extract(transport,'Published lookup(')+'\n}\n'
    provider=extract(source(ROOT/'src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java'),'public static synchronized void publish(')
    provider=provider.replace('publications.put(authority,registration);','HostFacts.beforeProviderCommit();\n publications.put(authority,registration);')
    provider=provider.replace('boolean committed=false;', 'HostFacts.afterRegistration();\n boolean committed=false;')
    published='''package adapter.contentprovider;
import adapter.activity.*;import adapter.core.*;import adapter.packagemanager.*;
import android.app.*;import android.os.*;import android.os.Process;import java.io.*;import java.util.*;
public final class GmsProviderRuntime {
 private static final class TrackedPublications<K,V> extends HashMap<K,V> {
  public V put(K key,V value){HostFacts.publicationWrites++;return super.put(key,value);}
 }
 private static final Map<String,D2HandleTransport.Registration> publications=new TrackedPublications<>();
 private static D2ServiceRouter.Target target(GmsProviderDirectory.Resolved r,String a){return new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),a,r.info.processName,true,null);}
 public static boolean allowCrossUidRead(String a,String b,android.content.pm.ProviderInfo c){return false;}
 private static boolean isAdmittedTriadGservicesProvider(String a,BmsInstallationIdentity c,GmsProviderDirectory.Resolved r){return false;}
 private static void requireObserverAccess(android.content.pm.ProviderInfo i,boolean w){}
 public static int publicationCount(){return publications.size();}
'''+provider+'\n}\n'
    bind_gate="""static final class BindGate {
        final App owner=new App(HostFacts.pkg,HostFacts.ownUid);final String process=HostFacts.process;
        final D2UnixSocket listener;final D2Installation runningInstall;
        static final String POTOKENS_WIRE_ACTION="wire",POTOKENS_CHIMERA_ACTION="chimera",POTOKENS_CHIMERA_DATA="data";
        BindGate(D2UnixSocket l){listener=l;runningInstall=PackageManagerAdapter.d2Installation(owner.uid,owner.packageName);}
        android.content.pm.ServiceInfo serviceInfo(android.content.ComponentName n){return HostFacts.serviceInfo();}
        boolean isEnabled(android.content.pm.ServiceInfo i){return true;}
        boolean runsInHost(android.content.pm.ServiceInfo i){return true;}
        Target target(android.content.ComponentName n,android.content.pm.ServiceInfo i){return ListenerServices.target();}
    """+extract(runtime,'private void requireCurrentOwner(')+'\n'+extract(runtime,'public D2SocketTransport.Publication beginServiceBind(')+"\n}\n"
    remote=remote[:-2]+bind_gate+"}\n"
    files={p.relative_to(FIXTURE/'java').as_posix():p.read_text() for p in (FIXTURE/'java').rglob('*.java')}
    for name in ('D2ListenerRetry','D2ListenerOwner','D2UnixSocket','D2ServiceRouter','D2HandleTransport','D2Frame','D2Channel','D2SocketTransport','D2ReconnectingBinding'):
        files['adapter/activity/'+name+'.java']=source(JAVA/(name+'.java'))
    files.update({'adapter/activity/D2RemoteServiceBindings.java':remote,'adapter/activity/D2PeerIdentity.java':peer,
                  'adapter/activity/D2AndroidHandleTransport.java':android,'adapter/contentprovider/GmsProviderRuntime.java':published})
    files['adapter/core/GmsD2Feature.java'] = source(
        ROOT/'src/framework/app-bridge/core/java/GmsD2Feature.java')
    files['android/os/SystemProperties.java'] = (
        'package android.os; public final class SystemProperties {'
        ' public static boolean getBoolean(String k, boolean d) { String v = System.getProperty(k); return v == null ? d : Boolean.parseBoolean(v); } }\n')
    cpp=source(NATIVE/'app_scheduler_adapter.cpp')
    bodies='\n'.join(extract(cpp,'void AppSchedulerAdapter::'+s+'(') for s in ('stopD2Listener','ScheduleTerminateApplication','ScheduleProcessSecurityExit'))
    return files,(FIXTURE/'native.cpp.in').read_text().replace('/* PRODUCTION_CALLBACKS */',bodies)

def invoke(out,name,argv):
    env={k:v for k,v in os.environ.items() if k in ('PATH','JAVA_HOME','HOME','USER','LANG','LC_ALL','TZ','TMPDIR','HOST_TEST_SLOT','HOST_SLOT_RUN','AOSP_ROOT','OH_ROOT')}
    env['PYTHONDONTWRITEBYTECODE']='1'
    (out/(name+'.argv.json')).write_text(json.dumps(dict(argv=list(map(str,argv)),cwd=str(Path.cwd()),env=env),indent=2)+'\n')
    p=subprocess.run(list(map(str,argv)),capture_output=True,timeout=40,env=env)
    for k,v in [('stdout',p.stdout),('stderr',p.stderr),('rc',(str(p.returncode)+'\n').encode())]:(out/(name+'.'+k)).write_bytes(v)
    return p

def build(out,jdk,texts):
    out.mkdir(parents=True)
    java,cpp=fixture(texts)
    paths=[]
    for path,body in java.items():
        p=out/'src'/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body);paths.append(p)
    p=invoke(out,'javac',[jdk/'javac','--release','17','-d',out/'classes',*paths])
    if p.returncode:raise RuntimeError('javac failed '+str(out))
    (out/'callbacks.cpp').write_text(cpp)
    sockets=out/'d2_socket_jni.cpp'
    native_text=texts.get(NATIVE/'d2_socket_jni.cpp',(NATIVE/'d2_socket_jni.cpp').read_text())
    # Scheduling hook only: pause after Java send admission, before the real kernel send. No gate is replaced.
    native_text='#include <jni.h>\nextern "C" void ListenerBeforeSend(JNIEnv*,jbyteArray);\n'+native_text
    native_text=native_text.replace('    const jsize total = env->GetArrayLength(data);','    ListenerBeforeSend(env,data);\n    if (env->ExceptionCheck()) return;\n    const jsize total = env->GetArrayLength(data);')
    sockets.write_text(native_text)
    native=out/'liblistener.so';inc=jdk.resolve().parent/'include'
    p=invoke(out,'c++',[shutil.which('c++'),'-std=c++17','-Wall','-Wextra','-Werror','-fPIC','-shared',
        '-I',inc,'-I',inc/'linux','-I',NATIVE,sockets,NATIVE/'d2_peer_credentials.cpp',out/'callbacks.cpp','-o',native])
    if p.returncode:raise RuntimeError('native compile failed '+str(out))
    return [jdk/'java','-Dd2.native='+str(native),'-cp',out/'classes','adapter.activity.ListenerTest']

def check_runner_modes(out):
    runner_path=ROOT/'tool/tests/run_host_suite.py'
    if not runner_path.is_file():
        return
    spec=importlib.util.spec_from_file_location('d2_test_runner',runner_path)
    runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
    child=out/'host_mode_fixture_test.py'
    nonce=uuid.uuid4().hex
    child.write_text("import os,sys\nbad=any(k in os.environ for k in ('NH_MUT_ANCHORS_ONLY','MUTATION_ANCHORS_ONLY'))\nprint("+repr(nonce)+" if not bad else 'inherited mode')\nsys.exit(int(bad))\n")
    names=('NH_MUT_ANCHORS_ONLY','MUTATION_ANCHORS_ONLY');saved={k:os.environ.get(k) for k in names}
    try:
        os.environ.update({k:'1' for k in names})
        rc,_=runner.run_one(out,child.name,out/'runner-modes.log',15)
        log=out/'runner-modes.log'
        if rc!=0 or not log.is_file() or log.read_bytes()!=(nonce+'\n').encode():
            raise RuntimeError('ordinary runner inherited anchors-only mode or missed child evidence')
    finally:
        for k,v in saved.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path);parser.add_argument('--mutations','--selftest-mutations',dest='mutations',action='store_true');a=parser.parse_args()
    anchors_only=any(os.environ.get(k)=='1' for k in ('MUTATION_ANCHORS_ONLY','NH_MUT_ANCHORS_ONLY'))
    if anchors_only or a.mutations:
        if mutanchors is None:raise RuntimeError('mutanchors unavailable')
        good=all(mutanchors.check(n,p.read_text(),old) for n,p,old,_,_ in MUTANTS)
        mutanchors.done(len(MUTANTS))
        if not good:return 1
        if anchors_only:return 0
    if platform.system()!='Linux':return hostreq.skip(Path(__file__).name,'Linux abstract Unix sockets required')
    out=(a.out or Path(tempfile.mkdtemp(prefix='d2-listener-',dir=os.environ.get('TMPDIR')))).resolve()
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        previous=out/'RESULT.json'
        if previous.is_file():previous.rename(out/('RESULT.previous-'+uuid.uuid4().hex+'.json'))
        (out/'RESULT.json').write_text(json.dumps(dict(verdict='FAIL',reason='output directory is not fresh'))+'\n')
        print('Output directory is not fresh',file=sys.stderr);return 1
    jdk=hostreq.jdk_bin(Path(__file__).name)
    check_runner_modes(out)
    (out/'HOST.json').write_text(json.dumps(dict(host=platform.node(),system=platform.platform(),jdk=str(jdk),slot=os.environ.get('HOST_TEST_SLOT'),run=os.environ.get('HOST_SLOT_RUN')),indent=2)+'\n')
    command=build(out/'baseline',jdk,{})
    cases=['release','shared-allowed','refused','foreign','shared','core','members-unknown','timeout','other','stop','security-stop','stop-error','different','generation','late-proof','self','interrupt','off','budget','late-proof-clock','refused-budget','late-bind','stop-stalled-start','stop-unverified','queued-stop','shared-generation','async-stop','concurrent-start','local-bind-stop','closed-socket','quota-release','register-stop','publish-stop','index-singleton','self-entry','foreign-entry','early-provider','register-linearize','publish-linearize','provider-ready','pending-success','precommit-provider','failed-provider','register-generation','publish-generation','identity-opaque','publish-before-register-generation']
    results=[]
    for case in cases:
        p=invoke(out/'baseline',case,[*command,case,str(out/'baseline'/('child-'+case))]);results.append(dict(case=case,rc=p.returncode))
        if p.returncode:raise RuntimeError('baseline failed '+case)
    if a.mutations:
        with (out/'MUTATIONS.jsonl').open('w') as stream:
            for name,path,before,after,case in MUTANTS:
                if path.read_text().count(before)!=1:raise RuntimeError('mutation is not unique '+name)
                command=build(out/name,jdk,{path:path.read_text().replace(before,after,1)})
                p=invoke(out/name,case,[*command,case,str(out/name/('child-'+case))])
                expected={
                    'D2LC27_RECAPTURE_REGISTER_IDENTITY':'publication identity reaches endpoint commit unchanged',
                    'D2LC22_PREMATURE_DONE':'precommit request cannot obtain provider',
                    'D2LC23_NO_PENDING_WAIT':'pending acquisition waits for publication outcome',
                    'D2LC24_SLEEP_NOT_WAKEUP':'pending acquisition waits for publication outcome',
                    'D2LC25_REGISTER_GENERATION':'registration cannot commit across listener replacement',
                    'D2LC26_PUBLISH_GENERATION':'publication cannot commit across listener replacement',
                    'D2LC21_NO_ACTIVATION':'committed provider exposes handle',
                    'D2LC18_EARLY_PROVIDER':'failed publication cannot expose handle',
                    'D2LC19_REGISTER_MONITOR':'register commit holds retirement monitor',
                    'D2LC20_PUBLISH_MONITOR':'provider commit holds retirement monitor',
                    'D2LC15_REGISTER_FENCE':'registration cannot commit after stop',
                    'D2LC16_PUBLISH_FENCE':'provider publication cannot commit after stop',
                    'D2LC17_SINGLETON_INDEX':'singleton UID index does not prove exclusive ownership',
                    'D2LC13_QUOTA_RELEASE':'quota recycled after disconnected handshake',
                    'D2LC14_CLOSED_SOCKET':'closed socket rejected before local service dispatch',
                    'D2LC1_BIND_TYPE':'collision retry reaches publication','D2LC2_NO_RETRY':'collision retry reaches publication',
                    'D2LC3_FOREIGN_UID':'untrusted peer slept','D2LC4_SHARED_UID':'shared UID strictly verified once, no UID fallback',
                    'D2LC5_FALSE_SUCCESS':'failure has no false publication/listener','D2LC6_NO_STOP':'stop before scheduleSuicide',
                    'D2LC7_NO_ACCEPT_HANGUP':'stop unbound address before process exit','D2LC8_PROOF_ORDER':'timeout/unknown must reject publication',
                    'D2LC9_ENTRY_GATE':'exact production admission rejection','D2LC10_DROP_DEFERRED':'retirement closes asynchronous publication socket','D2LC11_LATE_BIND':'retirement rechecked after manager wait','D2LC12_EARLY_RETIRE':'retirement closes asynchronous publication socket',
                }[name]
                killed=p.returncode!=0 and ('java.lang.AssertionError: CONTRACT '+expected).encode() in p.stderr
                row=dict(name=name,case=case,expected_assertion=expected,status='KILLED' if killed else 'SURVIVED_OR_ERROR',rc=p.returncode,source=str(path.relative_to(ROOT)))
                stream.write(json.dumps(row)+'\n');stream.flush()
                if not killed:raise RuntimeError('mutation not killed '+name)
    (out/'RESULT.json').write_text(json.dumps(dict(verdict='PASS',cases=results,mutations=len(MUTANTS) if a.mutations else 0,scope='production collision/start/stop/register/publish/callback bodies; BMS/AppMgr and terminal exit are boundary fixtures'),indent=2)+'\n')
    print('PASS',out,flush=True);return 0
if __name__=='__main__':sys.exit(main())
