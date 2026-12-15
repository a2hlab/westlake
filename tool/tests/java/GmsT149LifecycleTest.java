/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;
import adapter.activity.*;
import adapter.core.*;
import adapter.packagemanager.*;
import android.app.*;
import android.content.*;
import android.os.*;
import host.Events;
import java.lang.reflect.*;
import java.util.concurrent.TimeUnit;

/** Production T149 + actual patched AOSP lifecycle; platform/transport/BMS boundaries are explicit fixtures. */
public final class GmsT149LifecycleTest {
    static int checks;
    static BroadcastReceiver.PendingResult ownAsync;
    static BroadcastReceiver.PendingResult ordinaryAsync;
    static void check(boolean value,String reason){checks++;if(!value)throw new AssertionError(reason);}
    interface Action {void run()throws Exception;}
    static void denied(Action action)throws Exception{
        try{action.run();throw new AssertionError("unapproved frame/issuer was accepted");}
        catch(SecurityException expected){checks++;}
    }
    static void until(java.util.function.BooleanSupplier condition,String reason)throws Exception{
        long end=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
        while(!condition.getAsBoolean()){if(System.nanoTime()>=end)throw new AssertionError("timeout "+reason);Thread.sleep(2);}
    }
    static void flags(boolean d2,boolean legacy){
        SystemProperties.set("fixture.d2.enabled",d2);
        SystemProperties.set("persist.nanhaiplus.gms.manifest_receivers",legacy);
        SystemProperties.set("persist.nanhaiplus.gms.dynamic_receivers",legacy);
        SystemProperties.set("persist.nanhaiplus.gms.content",legacy);
        SystemProperties.set("persist.nanhaiplus.gms.visibility",legacy);
    }
    static Intent frame(String mode){return new Intent(ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE).setComponent(new ComponentName("owner","owner.R")).putExtra("mode",mode);}
    static void emit(Intent intent,int user,String[] excluded)throws Exception{
        ActivityManagerAdapter.INSTANCE.broadcastIntentWithFeature(null,null,intent,null,null,0,null,null,null,null,excluded,
                AppOpsManager.OP_NONE,null,false,false,user);
    }
    static ActivityThread.ReceiverData next()throws Exception{
        until(()->ActivityThread.queued()>0,"actual H.RECEIVER enqueue");return ActivityThread.poll();
    }
    static IBinder token(ActivityThread.ReceiverData data)throws Exception{
        Field f=BroadcastReceiver.PendingResult.class.getDeclaredField("mToken");f.setAccessible(true);return (IBinder)f.get(data);
    }
    static void run(ActivityThread.ReceiverData data,boolean throwsExpected){
        try{ActivityThread.run(data);if(throwsExpected)throw new AssertionError("receiver exception not propagated by actual handleReceiver");}
        catch(RuntimeException exception){if(!throwsExpected)throw exception;System.out.println("ACTUAL_HANDLE_EXCEPTION "+exception.getClass().getSimpleName());}
    }
    static void receipt(String state)throws Exception{
        until(()->AdapterLog.lines.stream().anyMatch(s->s.startsWith("receiver=")),"actual executor receipt observed");
        check(AdapterLog.lines.stream().anyMatch(s->s.startsWith("receiver="+state+" ")),"observed actual receiver terminal must be "+state);
    }
    static String completion(){return Events.completions.isEmpty()?null:Events.completions.get(Events.completions.size()-1).getStringExtra("adapter.broadcast.T149.state");}
    static final class Receiver extends BroadcastReceiver {
        public void onReceive(Context context,Intent intent){
            String mode=intent.getStringExtra("mode");
            if(!mode.startsWith("ordinary")){
                check(intent.getExtras()==null||intent.getExtras().getBinder("adapter.broadcast.T149.completion")==null,"internal callback removed from APK intent");
                check(intent.getLongExtra("adapter.broadcast.T149.deadline",-1)==-1,"internal deadline removed from APK intent");
                check(intent.getStringExtra("adapter.broadcast.T149.completion_token")==null,"completion token removed from APK intent");
            }
            if("throw".equals(mode))throw new IllegalStateException("fixture onReceive failure");
            if("early".equals(mode)||"early-throw".equals(mode)){
                BroadcastReceiver.PendingResult result=goAsync();result.finish();
                Events.drainCallbacks();
                check(Events.completions.isEmpty(),"finish before onReceive returns cannot prove normal completion");
                if("early-throw".equals(mode))throw new IllegalStateException("failure after early finish");
            }else if("async".equals(mode))ownAsync=goAsync();
            else if("ordinary-async".equals(mode))ordinaryAsync=goAsync();
        }
    }
    static ManifestProcessLauncher.LaunchRequest shapedRequest()throws Exception{
        // Host instrumentation supplies valid sealed data to challenge the real boundary; not a production mint API.
        Field cap=T149ManifestBroadcastExecutor.class.getDeclaredField("CAPABILITY");cap.setAccessible(true);Object seal=cap.get(null);
        Constructor<ManifestProcessLauncher.LaunchRequest> ctor=ManifestProcessLauncher.LaunchRequest.class.getDeclaredConstructor(
                ManifestProcessLauncher.CapabilityToken.class,int.class,D2ServiceRouter.App.class,long.class,String.class,String.class,String.class,
                boolean.class,boolean.class,long.class,long.class);
        ctor.setAccessible(true);long now=SystemClock.elapsedRealtime();
        return ctor.newInstance(seal,0,new D2ServiceRouter.App("owner",101),20L,"owner:receiver","owner/owner.R",
                ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE,true,true,now,now+3000);
    }
    static void off(boolean staleProperty)throws Exception{
        flags(false,staleProperty);
        SystemProperties.set("persist.oh.adapter.gms_d2",staleProperty);
        check(!adapter.core.GmsM403Flags.d2(),"legacy property cannot enable dormant D2");
        check(!adapter.core.GmsM403Flags.manifestReceivers()&&!adapter.core.GmsM403Flags.dynamicReceivers()
                &&!adapter.core.GmsM403Flags.content()&&!adapter.core.GmsM403Flags.visibility()
                &&!adapter.core.GmsM403Flags.anyEnabled(),"legacy sub-properties cannot enable any GmsM403Flags gate when D2 is OFF");
        var routes=adapter.core.GmsM403Flags.broadcastRoutes();
        check(!routes.manifest()&&!routes.dynamic(),"legacy sub-properties cannot enable broadcastRoutes when D2 is OFF");
        int before=ActivityThread.queuedTotal;T149AndroidRuntime.publishOwnReceivers();
        emit(new Intent(ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE),0,null);
        check(ActivityManagerAdapter.legacyPublishes==1&&ActivityThread.queuedTotal==before&&GmsM403Runtime.wire.opens==0,
                "unrestricted OFF broadcast uses only legacy route");
        int hookLookups=ActivityThread.receiverHookLookups;
        ActivityThread.currentActivityThread().getApplicationThread().scheduleReceiver(frame("ordinary-sync"),GmsManifestDirectory.record.info,
                android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO,0,null,null,false,false,0,20,101,"owner");
        check(ActivityThread.receiverHookLookups==hookLookups,"OFF cannot look up the T149 runtime");
        ActivityThread.ReceiverData d=next();check(token(d)==ActivityThread.shared(),"OFF exact original shared token");run(d,false);
        check(ActivityManagerAdapter.legacyFinishes==1&&Events.completions.isEmpty(),"OFF real PendingResult follows original finish path");
    }
    static void interleave()throws Exception{
        emit(frame("async"),0,null);ActivityThread.ReceiverData own=next();run(own,false);check(ownAsync!=null,"real goAsync pending result");
        for(String mode:new String[]{"ordinary-sync","ordinary-async"}){
            ActivityThread.currentActivityThread().getApplicationThread().scheduleReceiver(frame(mode),GmsManifestDirectory.record.info,
                    android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO,0,null,null,false,false,0,20,101,"owner");
            ActivityThread.ReceiverData other=next();check(token(other)==ActivityThread.shared(),"ordinary manifest keeps shared token");run(other,false);
            if("ordinary-async".equals(mode)){check(ordinaryAsync!=null,"ordinary real goAsync");ordinaryAsync.finish();}
            check(Events.completions.isEmpty(),"ordinary sync/async finish cannot finish pending T149");
        }
        check(token(own)!=ActivityThread.shared(),"T149 has its exact dedicated token");ownAsync.finish();receipt("FINISHED");
        check("FINISHED".equals(completion())&&Events.completions.size()==1,"one real unique-token normal completion");
        try{ownAsync.finish();throw new AssertionError("actual PendingResult accepted duplicate finish");}catch(IllegalStateException expected){checks++;}
        check(Events.completions.size()==1,"duplicate finish cannot re-complete T149");
    }
    static void exception(String mode)throws Exception{
        emit(frame(mode),0,null);run(next(),true);receipt("FAILED");
        check("FAILED".equals(completion())&&!AdapterLog.lines.stream().anyMatch(s->s.startsWith("receiver=FINISHED ")),"actual exception cleanup is FAILED, never FINISHED");
    }
    static void early(boolean throwsAfter)throws Exception{
        emit(frame(throwsAfter?"early-throw":"early"),0,null);run(next(),throwsAfter);receipt(throwsAfter?"FAILED":"FINISHED");
        check((throwsAfter?"FAILED":"FINISHED").equals(completion()),"early actual finish waits for lifecycle outcome");
    }
    static void noCold()throws Exception{
        GmsM403Runtime.wire.ready=false;
        ManifestProcessLauncher.LaunchOutcome result=new AndroidManifestProcessLauncher().ensureProcessStarted(shapedRequest());
        check(result.state==ManifestProcessLauncher.State.LAUNCH_FAILED,"missing headless backend explicitly LAUNCH_FAILED");
        check(ActivityManagerAdapter.nativeStarts==0&&ActivityThread.queuedTotal==0,"receiver-only path has zero ability/UI/start side effects");
    }
    static void twoLive()throws Exception{
        emit(frame("async"),0,null);ActivityThread.ReceiverData first=next();run(first,false);
        emit(frame("sync"),0,null);Thread.sleep(100);check(ActivityThread.queuedTotal==1,"second live delivery waits for owned slot");
        ownAsync.finish();
        until(()->ActivityThread.queuedTotal>=2||AdapterLog.lines.stream().filter(line->line.startsWith("host task terminal=")).count()>=2,"second queue or both actual task terminals");
        check(ActivityThread.queuedTotal>=2,"busy-slot delivery must eventually enqueue instead of terminating early");
        ActivityThread.ReceiverData second=next();check(token(first)!=token(second),"queued delivery has another unique token");run(second,false);
        until(()->Events.completions.size()==2,"both actual deliveries finish");
        until(()->AdapterLog.lines.stream().filter(line->line.startsWith("receiver=")).count()==2,"both receipts");
        check(AdapterLog.lines.stream().filter(line->line.startsWith("receiver=FINISHED ")).count()==2,"both live receivers complete without dropping busy slot");
    }
    static void actualCaller()throws Exception{
        java.util.concurrent.atomic.AtomicInteger finished=new java.util.concurrent.atomic.AtomicInteger();
        IIntentReceiver callback=new IIntentReceiver.Stub(){public void performReceive(Intent i,int c,String d,Bundle e,boolean o,boolean sticky,int u){finished.incrementAndGet();}};
        try(D2HandleTransport.Binding<IBinder> b=GmsM403Runtime.wire.open(new D2ServiceRouter.App("owner",101),D2HandleTransport.Kind.RECEIVER,AndroidManifestProcessLauncher.target(GmsManifestDirectory.record),ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE)){
            IIntentReceiver receiver=IIntentReceiver.Stub.asInterface(b.handle());Intent i=frame("sync");Bundle controls=new Bundle(i.getExtras());controls.putBinder("adapter.broadcast.T149.completion",callback.asBinder());controls.putLong("adapter.broadcast.T149.deadline",SystemClock.elapsedRealtime()+3000);
            controls.putString("adapter.broadcast.T149.completion_token",java.util.UUID.randomUUID().toString());i.replaceExtras(controls);
            for(int uid:new int[]{202,100101}){Binder.hostCallingUid=uid;try{denied(()->receiver.performReceive(new Intent(i),0,null,null,false,false,0));}finally{Binder.hostCallingUid=101;}check(ActivityThread.queuedTotal==0,"foreign first Binder UID/user has zero queue effect");}
            receiver.performReceive(new Intent(i),0,null,null,false,false,0);run(next(),false);
            until(()->finished.get()==1,"approved oneway callback");
            check(finished.get()==1,"rejected first foreign calls did not consume endpoint; approved UID finishes");
        }
    }
    static void finishSource(boolean foreignUid)throws Exception{
        emit(frame("async"),0,null);ActivityThread.ReceiverData d=next();run(d,false);
        if(foreignUid){Binder.hostCallingUid=202;try{denied(()->ownAsync.finish());}finally{Binder.hostCallingUid=101;}}
        else denied(()->ActivityManagerAdapter.INSTANCE.finishReceiver(token(d),0,null,null,false,0));
        check(Events.completions.isEmpty(),"holder cannot submit a finish without exact sendFinished source and UID");
        if(!foreignUid){ownAsync.finish();receipt("FINISHED");}
    }
    static void callbackPid()throws Exception{
        emit(frame("async"),0,null);run(next(),false);
        IBinder issued=Events.sent.getExtras().getBinder("adapter.broadcast.T149.completion");
        Binder.hostCallingPid=17;
        try{
            check(IIntentReceiver.Stub.asInterface(new Binder())==null,"same UID other process does not hold this callback Binder");
            IIntentReceiver callback=IIntentReceiver.Stub.asInterface(issued);
            callback.performReceive(new Intent("adapter.broadcast.T149.finished")
                    .putExtra("adapter.broadcast.T149.state","FINISHED")
                    .putExtra("adapter.broadcast.T149.completion_token","another-session"),0,null,null,false,false,0);
            Events.drainCallbacks();
            check(Events.completions.size()==1,"wrong-token call reached callback object");
            Thread.sleep(100);
            check(AdapterLog.lines.stream().noneMatch(v->v.startsWith("receiver=")),"same UID wrong session token cannot complete");
        }finally{Binder.hostCallingPid=9;}
        ownAsync.finish();
        until(()->Events.completions.size()==2,"real goAsync completion reached callback object");
        check(Events.completionPid==0,"remote oneway receipt has Binder calling PID zero");
        long until=System.nanoTime()+TimeUnit.SECONDS.toNanos(2);
        while(System.nanoTime()<until&&AdapterLog.lines.stream().noneMatch(v->v.startsWith("receiver=FINISHED ")))Thread.sleep(2);
        check(AdapterLog.lines.stream().anyMatch(v->v.startsWith("receiver=FINISHED ")),
                "real goAsync oneway callback must finish with PID zero");
    }
    static void restrictions(boolean flip)throws Exception{
        Intent input=frame("sync");Bundle options=flip?null:new Bundle();if(options!=null)options.putStringArray("android:broadcast.includedPackageNames",new String[]{"another.package"});
        if(flip){flags(false,false);SystemProperties.afterD2.set(()->SystemProperties.set("fixture.d2.enabled",true));}
        boolean rejected=false;
        try{ActivityManagerAdapter.INSTANCE.broadcastIntentWithFeature(null,null,input,null,null,0,null,null,flip?new String[]{"must.hold"}:null,null,null,AppOpsManager.OP_NONE,options,false,false,0);}
        catch(UnsupportedOperationException expected){rejected=true;}
        Thread.sleep(100);check(ActivityThread.queuedTotal==0&&GmsM403Runtime.wire.opens==0,"broadcast options/permissions cannot disappear at an OFF-to-ON boundary");
        if(!flip)check(rejected,"unsupported nonempty included-packages options explicitly rejected");
    }
    static void cesPackageFlip() throws Exception {
        flags(false,true);
        SystemProperties.d2Reads=0;
        SystemProperties.afterD2.set(()->SystemProperties.set("fixture.d2.enabled",true));
        Bundle options=new Bundle();
        options.putStringArray("android:broadcast.includedPackageNames",new String[]{"another.package"});
        boolean rejected=false;
        try{
            ActivityManagerAdapter.INSTANCE.broadcastIntentWithFeature(null,null,
                    new Intent(ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE),null,null,0,null,null,
                    null,null,null,AppOpsManager.OP_NONE,options,false,false,0);
        }catch(UnsupportedOperationException expected){rejected=true;}
        check(rejected&&ActivityManagerAdapter.legacyPublishes==0&&GmsM403Runtime.wire.opens==0
                &&ActivityThread.queuedTotal==0&&SystemProperties.d2Reads==1,
                "D2 OFF-to-ON between old reads cannot publish a CES frame after losing the included package list");
    }
    static void cesPermissions() throws Exception {
        flags(false,false);
        Intent action=new Intent(ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE);
        for(String[][] restrictions:new String[][][]{
                {new String[]{"ohos.permission.EXAMPLE"},null,null},
                {null,null,new String[]{"owner"}},
                {null,new String[]{"deny"},null}}){
            boolean rejected=false;
            try{ActivityManagerAdapter.INSTANCE.broadcastIntentWithFeature(null,null,action,null,null,0,null,null,
                    restrictions[0],restrictions[1],restrictions[2],AppOpsManager.OP_NONE,null,false,false,0);}
            catch(UnsupportedOperationException expected){rejected=true;}
            check(rejected&&ActivityManagerAdapter.legacyPublishes==0,"CES cannot bypass or drop package/permission restrictions");
        }
    }
    static void issuer()throws Exception{
        java.util.concurrent.atomic.AtomicInteger launches=new java.util.concurrent.atomic.AtomicInteger();
        ManifestProcessLauncher fake=r->{launches.incrementAndGet();return ManifestProcessLauncher.LaunchOutcome.failed(ManifestProcessLauncher.State.LAUNCH_FAILED,"fixture");};
        T149ManifestBroadcastExecutor.Host host=new T149ManifestBroadcastExecutor.Host(){
            public boolean d2Enabled(){return true;}public boolean manifestEnabled(){return true;}
            public void requireCurrent(T149ManifestBroadcastExecutor.Receiver r,String a){}
            public T149ManifestBroadcastExecutor.Delivery dispatch(T149ManifestBroadcastExecutor.Receiver r,String a,ManifestProcessLauncher.LaunchRequest q,T149ManifestBroadcastExecutor.Admission permit){throw new AssertionError("no delivery");}
        };
        denied(()->new T149ManifestBroadcastExecutor(fake,host,SystemClock::elapsedRealtime).execute(GmsManifestDirectory.record.receiver,
                ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE,SystemClock.elapsedRealtime()+3000));
        check(launches.get()==0,"untrusted injected Host cannot mint a usable launch request");
    }
    static void destination(boolean excluded)throws Exception{
        if(excluded){emit(frame("sync"),0,new String[]{"owner"});until(()->ActivityThread.queued()>0||AdapterLog.lines.stream().anyMatch(s->s.startsWith("host task terminal=")),"excluded target task exit or observed queue");}
        else denied(()->emit(frame("sync"),1,null));
        check(ActivityThread.queuedTotal==0&&ActivityManagerAdapter.nativeStarts==0&&GmsM403Runtime.wire.opens==0,"user/excluded target rejected before readiness or queue");
    }
    static void replay()throws Exception{
        emit(frame("sync"),0,null);run(next(),false);receipt("FINISHED");int before=ActivityThread.queuedTotal;
        check(Events.endpoint!=null&&Events.sent!=null,"original actual endpoint and frame retained at transport boundary");
        denied(()->Events.endpoint.performReceive(new Intent(Events.sent),0,null,null,false,false,0));
        check(ActivityThread.queuedTotal==before&&Events.completions.size()==1,"completed endpoint cannot schedule a second receiver");
    }
    static void claimFailure(boolean deadline,boolean revoke)throws Exception{
        int before=ActivityThread.queuedTotal;
        ActivityThread.beforeUpdate.set(()->{if(revoke)flags(false,false);else if(deadline)SystemClock.advance(31000);else GmsManifestDirectory.valid=false;});
        emit(frame("sync"),0,null);
        until(()->ActivityThread.queuedTotal>before||AdapterLog.lines.stream().anyMatch(s->s.startsWith("receiver=")),"claim result or actual queue observed");
        check(ActivityThread.queuedTotal==before&&Events.completions.isEmpty(),"expired/unverified claim creates zero H.RECEIVER messages");
        receipt("UNKNOWN");
    }
    static void lateFinish(boolean installChange)throws Exception{
        emit(frame("async"),0,null);run(next(),false);
        if(installChange)PackageManagerAdapter.current=new BmsInstallationIdentity("owner",101,30,31,"/data/owner","test-signer");else SystemClock.advance(31000);
        ownAsync.finish();receipt("UNKNOWN");check("UNKNOWN".equals(completion()),"late/changed-install real finish cannot become FINISHED");
    }
    static void exactIntent()throws Exception{
        ActivityThread.beforeUpdate.set(()->{
            try{ActivityThread.currentActivityThread().getApplicationThread().scheduleReceiver(new Intent(Events.sent).putExtra("mode","ordinary-sync"),GmsManifestDirectory.record.info,
                    android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO,0,null,null,false,false,0,20,101,"owner");}
            catch(android.os.RemoteException e){throw new IllegalStateException(e);}
        });
        emit(frame("sync"),0,null);ActivityThread.ReceiverData other=next();
        check(token(other)==ActivityThread.shared(),"identical fields in another Intent object cannot claim a T149 token");run(other,false);check(Events.completions.isEmpty(),"other Intent's finish cannot consume pending T149");
        ActivityThread.ReceiverData own=next();check(token(own)!=ActivityThread.shared(),"original Intent alone claims token");run(own,false);receipt("FINISHED");
    }
    public static void main(String[] args)throws Exception{
        ActivityThread.currentActivityThread();LoadedApk.factory=i->new Receiver();
        String which=args[0];
        if("off".equals(which)||"off-stale-property".equals(which)){off("off-stale-property".equals(which));}else{
            flags(true,true);T149AndroidRuntime.publishOwnReceivers();
            switch(which){
                case "actual-caller":actualCaller();break;
                case "finish-source":finishSource(false);break;
                case "finish-uid":finishSource(true);break;
                case "callback-pid":callbackPid();break;
                case "options":restrictions(false);break;
                case "permission-flip":restrictions(true);break;
                case "ces-package-flip":cesPackageFlip();break;
                case "ces-permissions":cesPermissions();break;
                case "two-live":twoLive();break;
                case "interleave":interleave();break;
                case "instantiate":exception("instantiate-fail");break;
                case "receive-throw":exception("throw");break;
                case "early":early(false);break;
                case "early-throw":early(true);break;
                case "no-cold":noCold();break;
                case "issuer":issuer();break;
                case "user":destination(false);break;
                case "excluded":destination(true);break;
                case "replay":replay();break;
                case "claim-off":claimFailure(false,true);break;
                case "claim-stale":claimFailure(false,false);break;
                case "claim-late":claimFailure(true,false);break;
                case "finish-late":lateFinish(false);break;
                case "install-change":lateFinish(true);break;
                case "intent-reference":exactIntent();break;
                default:throw new IllegalArgumentException(which);
            }
        }
        System.out.println("GMS_T149_LIFECYCLE_PASS case="+which+" assertions="+checks);
    }
}
