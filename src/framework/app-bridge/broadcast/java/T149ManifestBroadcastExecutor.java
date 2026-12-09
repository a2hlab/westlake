/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;

import adapter.activity.D2ServiceRouter;
import java.io.IOException;
import java.util.Objects;
import java.util.function.LongSupplier;
import adapter.broadcast.ManifestProcessLauncher.*;

/** T149's only cold-start issuer. Platform delivery uses the real ActivityThread receiver lifecycle. */
public final class T149ManifestBroadcastExecutor {
    private static final CapabilityToken CAPABILITY=CapabilityToken.issueForExecutor();
    public enum State { REJECTED, NOT_DISPATCHED, FINISHED, FAILED, UNKNOWN }
    public enum Completion { FINISHED, FAILED, UNKNOWN, PROCESS_DIED, TIMED_OUT, REJECTED }
    public static final class Receiver {
        public final int user;
        public final D2ServiceRouter.App owner;
        public final long generation;
        public final String process,component;
        public final boolean enabled;
        public Receiver(int user,D2ServiceRouter.App owner,long generation,String process,String component,boolean enabled){
            this.owner=Objects.requireNonNull(owner);
            if(user<0||generation<=0||process==null||process.isEmpty()||component==null||!component.startsWith(owner.packageName+"/"))throw new IllegalArgumentException("Invalid manifest receiver");
            this.user=user;this.generation=generation;this.process=process;this.component=component;this.enabled=enabled;
        }
    }
    public interface Host {
        boolean d2Enabled();
        boolean manifestEnabled();
        /** Fresh local BMS/manifest, sender permission and enabled-state proof. Never trust frame claims. */
        void requireCurrent(Receiver receiver,String action);
        /** Opens Kind.RECEIVER. After all blocking work, check admission immediately before scheduleReceiver. */
        Delivery dispatch(Receiver receiver,String action,LaunchRequest request,Admission admission)throws IOException;
    }
    public interface Delivery extends AutoCloseable {
        /** Real finishReceiver, not bind/dispatch success; goAsync stays pending until finish(). */
        Completion await(long absoluteDeadlineMs)throws IOException,InterruptedException;
        @Override void close()throws IOException;
    }
    public static final class Receipt {
        public final State state;
        public final boolean dispatchAttempted;
        public final LaunchOutcome launch;
        public final Completion observedCompletion;
        public final String detail;
        public final D2ServiceRouter.Peer dispatchPeer;
        private Receipt(State state,boolean attempted,LaunchOutcome launch,Completion observed,String detail,D2ServiceRouter.Peer dispatchPeer){
            this.state=state;dispatchAttempted=attempted;this.launch=launch;observedCompletion=observed;this.detail=detail;this.dispatchPeer=dispatchPeer;
        }
    }
    /** One-use, exact receiver admission; an exception after enter() cannot become 'not dispatched'. */
    public final class Admission {
        private final Receiver receiver;
        private final String action;
        private final LaunchRequest request;
        private boolean attempted;
        private D2ServiceRouter.Peer peer;
        private Admission(Receiver receiver,String action,LaunchRequest request){this.receiver=receiver;this.action=action;this.request=request;}
        public synchronized void enter(D2ServiceRouter.Peer peer){
            if(attempted)throw new SecurityException("Receiver dispatch already attempted");
            requireCurrent(receiver,action,request);
            if(peer==null||peer.uid!=receiver.owner.uid)throw new SecurityException("Dispatch peer owner mismatch");
            this.peer=peer;
            attempted=true;
        }
        public synchronized boolean attempted(){return attempted;}
    }
    private final ManifestProcessLauncher launcher;
    private final Host host;
    private final LongSupplier clock;
    T149ManifestBroadcastExecutor(ManifestProcessLauncher launcher,Host host,LongSupplier elapsedMillis){
        Class<?> caller=StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass();
        Class<?> issuer=caller;
        while(issuer.getEnclosingClass()!=null)issuer=issuer.getEnclosingClass();
        if(caller.getClassLoader()!=T149ManifestBroadcastExecutor.class.getClassLoader()
                ||!issuer.getName().equals("adapter.broadcast.T149AndroidRuntime"))throw new SecurityException("Not the framework T149 runtime issuer");
        this.launcher=Objects.requireNonNull(launcher);this.host=Objects.requireNonNull(host);clock=Objects.requireNonNull(elapsedMillis);
    }
    private void requireCurrent(Receiver receiver,String action,LaunchRequest request){
        if(Thread.currentThread().isInterrupted())throw new SecurityException("Receiver execution interrupted");
        if(!host.d2Enabled()||!host.manifestEnabled()||!receiver.enabled||!LaunchRequest.allowlisted(action))throw new SecurityException("Receiver gate/enable/action rejected",null);
        host.requireCurrent(receiver,action);
        // A catalogue read can block; read gates and the same absolute clock after it.
        request.requireCurrent(receiver.user,receiver.owner,receiver.generation,receiver.process,receiver.component,
                receiver.enabled,host.d2Enabled(),host.manifestEnabled(),clock.getAsLong());
    }
    public Receipt execute(Receiver receiver,String action,long deadlineMs){
        Objects.requireNonNull(receiver);
        LaunchOutcome launch=null;Completion observed=null;Admission admission=null;Delivery delivery=null;
        State result=State.NOT_DISPATCHED;String detail=null;
        try{
            long issued=clock.getAsLong();
            if(!host.d2Enabled()||!host.manifestEnabled()||!receiver.enabled||!LaunchRequest.allowlisted(action))return new Receipt(State.REJECTED,false,null,null,"Receiver gate/enable/action rejected",null);
            LaunchRequest request=LaunchRequest.issue(CAPABILITY,receiver.user,receiver.owner,receiver.generation,receiver.process,receiver.component,
                    action,host.d2Enabled(),host.manifestEnabled(),issued,deadlineMs);
            requireCurrent(receiver,action,request);
            launch=launcher.ensureProcessStarted(request);
            if(launch==null)throw new IOException("Launcher returned no outcome");
            requireCurrent(receiver,action,request);
            if(launch.state!=ManifestProcessLauncher.State.ALREADY_RUNNING&&launch.state!=ManifestProcessLauncher.State.COLD_STARTED_READY){
                detail="Launch "+launch.state;
            }else{
                if(launch.peer==null||launch.peer.uid!=receiver.owner.uid)throw new SecurityException("Launcher owner unverified");
                admission=new Admission(receiver,action,request);
                delivery=host.dispatch(receiver,action,request,admission);
                if(delivery==null||!admission.attempted())throw new IOException("Receiver dispatch not witnessed");
                observed=delivery.await(deadlineMs);
                requireCurrent(receiver,action,request);
                if(observed==Completion.FINISHED)result=State.FINISHED;
                else if(observed==Completion.FAILED)result=State.FAILED;
                else{result=State.UNKNOWN;detail="Receiver completion "+observed;}
            }
        }catch(InterruptedException interrupted){
            Thread.currentThread().interrupt();detail="Receiver wait interrupted";result=admission!=null&&admission.attempted()?State.UNKNOWN:State.NOT_DISPATCHED;
        }catch(IOException|RuntimeException failure){
            detail=failure.getClass().getSimpleName()+": "+failure.getMessage();result=admission!=null&&admission.attempted()?State.UNKNOWN:State.NOT_DISPATCHED;
        }finally{
            if(delivery!=null)try{delivery.close();}catch(IOException|RuntimeException cleanup){result=State.UNKNOWN;detail="Receiver binding cleanup unverified: "+cleanup.getClass().getSimpleName();}
        }
        return new Receipt(result,admission!=null&&admission.attempted(),launch,observed,detail,admission==null?null:admission.peer);
    }
}
