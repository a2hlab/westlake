/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;
import adapter.activity.D2ServiceRouter;
import adapter.broadcast.ManifestProcessLauncher.LaunchRequest;
import adapter.broadcast.ManifestProcessLauncher.LaunchOutcome;
import adapter.broadcast.T149ManifestBroadcastExecutor.*;
import java.io.IOException;

/** Real executor, launcher/transport/catalogue are explicit host boundaries. Android lifecycle qualified separately. */
// Exact trusted issuer is an explicit host environment boundary; not shipped in production.
final class T149AndroidRuntime {
    static T149ManifestBroadcastExecutor create(ManifestProcessLauncher launcher,T149ManifestBroadcastExecutor.Host host,java.util.function.LongSupplier clock){
        return new T149ManifestBroadcastExecutor(launcher,host,clock);
    }
}

public final class T149ManifestExecutorTest {
    static int checks;
    static void check(boolean value,String why){checks++;if(!value)throw new AssertionError(why);}
    static final Receiver RECEIVER=new Receiver(0,new D2ServiceRouter.App("owner",101),20,"owner:receiver","owner/.R",true);
    static final String ACTION=LaunchRequest.CHECKIN_COMPLETE;
    static final class Fixture implements Host,ManifestProcessLauncher {
        long now=100;boolean wrongPeer;boolean d2=true,manifest=true,failCurrent,staleAfterLaunch,lateLaunch,lateOpen,lateFinish,disableAfterOpen,interruptWait,failClose,throwAfterEnter,noEnter,secondEnter;
        int launches,opens,dispatches,closes,reads;Completion outcome=Completion.FINISHED;
        ManifestProcessLauncher.State launchState=ManifestProcessLauncher.State.COLD_STARTED_READY;
        final T149ManifestBroadcastExecutor executor=T149AndroidRuntime.create(this,this,()->now);
        public boolean d2Enabled(){return d2;}
        public boolean manifestEnabled(){return manifest;}
        public void requireCurrent(Receiver r,String action){reads++;if(failCurrent)throw new SecurityException("stale catalogue");}
        public LaunchOutcome ensureProcessStarted(LaunchRequest request){
            launches++;if(staleAfterLaunch)failCurrent=true;if(lateLaunch)now=200;
            if(launchState!=ManifestProcessLauncher.State.ALREADY_RUNNING&&launchState!=ManifestProcessLauncher.State.COLD_STARTED_READY)return LaunchOutcome.failed(launchState,"rejected");
            return LaunchOutcome.ready(launchState,request,new D2ServiceRouter.Peer(101,501));
        }
        public Delivery dispatch(Receiver r,String action,LaunchRequest request,Admission admission)throws IOException{
            opens++;if(lateOpen)now=200;if(disableAfterOpen)manifest=false;
            if(!noEnter)admission.enter(new D2ServiceRouter.Peer(wrongPeer?102:101,501));
            if(secondEnter)admission.enter(new D2ServiceRouter.Peer(wrongPeer?102:101,501));
            if(admission.attempted())dispatches++;
            if(throwAfterEnter)throw new IOException("RPC uncertain after submission");
            return new Delivery(){
                public Completion await(long deadline)throws InterruptedException{if(interruptWait)throw new InterruptedException();if(lateFinish)now=200;return outcome;}
                public void close()throws IOException{closes++;if(failClose)throw new IOException("close failed");}
            };
        }
        Receipt run(){return executor.execute(RECEIVER,ACTION,200);}
    }
    public static void main(String[] args){
        Fixture a=new Fixture();
        try{new T149ManifestBroadcastExecutor(a,a,()->100L);throw new AssertionError("untrusted executor issuer accepted");}
        catch(SecurityException expected){checks++;}
        Receipt r=a.run();check(r.state==State.FINISHED&&r.dispatchAttempted&&r.observedCompletion==Completion.FINISHED,"real completion adopted");check(a.closes==1&&a.dispatches==1,"binding closed once, one dispatch");
        a=new Fixture();a.d2=false;r=a.run();check(r.state==State.REJECTED&&a.launches==0&&a.reads==0,"OFF zero backend");
        a=new Fixture();a.manifest=false;r=a.run();check(r.state==State.REJECTED&&a.opens==0,"manifest OFF no open");
        a=new Fixture();r=a.executor.execute(new Receiver(0,RECEIVER.owner,20,RECEIVER.process,RECEIVER.component,false),ACTION,200);check(r.state==State.REJECTED&&a.launches==0,"disabled no cold start");
        a=new Fixture();r=a.executor.execute(RECEIVER,"other",200);check(r.state==State.REJECTED&&a.launches==0,"nonallowlisted no cold start");
        a=new Fixture();a.failCurrent=true;r=a.run();check(!r.dispatchAttempted&&a.launches==0,"stale before launch zero launch");
        a=new Fixture();a.staleAfterLaunch=true;r=a.run();check(!r.dispatchAttempted&&a.opens==0,"stale after launch zero dispatch");
        a=new Fixture();a.lateLaunch=true;r=a.run();check(!r.dispatchAttempted&&a.opens==0,"late launcher zero dispatch");
        a=new Fixture();a.lateOpen=true;r=a.run();check(!r.dispatchAttempted&&a.dispatches==0,"late D2 open zero dispatch");
        a=new Fixture();a.disableAfterOpen=true;r=a.run();check(!r.dispatchAttempted&&a.dispatches==0,"revoked after D2 open zero dispatch");
        a=new Fixture();a.launchState=ManifestProcessLauncher.State.LAUNCH_FAILED;r=a.run();check(r.state==State.NOT_DISPATCHED&&a.opens==0,"launch failure zero open");
        a=new Fixture();a.outcome=Completion.FAILED;r=a.run();check(r.state==State.FAILED&&r.dispatchAttempted,"actual receiver exception is FAILED, never FINISHED");
        a=new Fixture();a.outcome=Completion.PROCESS_DIED;r=a.run();check(r.state==State.UNKNOWN&&r.dispatchAttempted&&a.closes==1,"process death not completion");
        a=new Fixture();a.outcome=Completion.TIMED_OUT;r=a.run();check(r.state==State.UNKNOWN,"unfinished goAsync unknown");
        a=new Fixture();a.lateFinish=true;r=a.run();check(r.state==State.UNKNOWN&&r.observedCompletion==Completion.FINISHED,"late whole completion retained, not adopted");
        a=new Fixture();a.throwAfterEnter=true;r=a.run();check(r.state==State.UNKNOWN&&r.dispatchAttempted,"throw after enter cannot mean no dispatch");
        a=new Fixture();a.wrongPeer=true;r=a.run();check(!r.dispatchAttempted&&a.dispatches==0,"wrong dispatch UID zero dispatch");
        a=new Fixture();a.failClose=true;r=a.run();check(r.state==State.UNKNOWN&&r.observedCompletion==Completion.FINISHED,"cleanup failure cannot mean success");
        a=new Fixture();a.noEnter=true;r=a.run();check(r.state!=State.FINISHED&&!r.dispatchAttempted,"no admission witness no success");
        a=new Fixture();a.secondEnter=true;r=a.run();check(r.state==State.UNKNOWN&&a.dispatches==0,"one-use admission rejects second enter");
        a=new Fixture();a.interruptWait=true;r=a.run();check(r.state==State.UNKNOWN&&Thread.interrupted(),"interrupt retained, no false success");
        System.out.println("T149_MANIFEST_EXECUTOR_PASS assertions="+checks);
    }
}
