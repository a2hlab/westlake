/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.AdapterLog;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.contentprovider.OwnSyncThreads;
import adapter.packagemanager.GmsManifestDirectory;
import adapter.packagemanager.PackageManagerAdapter;
import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.content.ComponentName;
import android.content.IIntentReceiver;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import java.io.IOException;
import java.util.List;
import java.util.ArrayList;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Android side of T149: real scheduleReceiver and finishReceiver; no app receiver construction shortcut. */
public final class T149AndroidRuntime {
    private static final String CALLBACK="adapter.broadcast.T149.completion";
    private static final String COMPLETION_TOKEN="adapter.broadcast.T149.completion_token";
    private static final String DEADLINE="adapter.broadcast.T149.deadline";
    private static final String RESULT="adapter.broadcast.T149.finished";
    private static final String COMPLETION_STATE="adapter.broadcast.T149.state";
    private static final ConcurrentHashMap<String,D2HandleTransport.Registration> registrations=new ConcurrentHashMap<>();
    private static final OwnSyncThreads workers=new OwnSyncThreads(8,TimeUnit.SECONDS.toNanos(30),TimeUnit.SECONDS.toNanos(2),System::nanoTime);
    private static final List<OwnSyncThreads.Ticket<List<T149ManifestBroadcastExecutor.Receipt>>> tasks=new ArrayList<>();
    private static boolean monitorStarted;
    private static final java.util.Set<Object> reported=java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
    private static final Object PENDING_LOCK=new Object();
    private static int reserved;
    private static Pending pending; // One receiver slot; unknown work waits for its exact finish and lifecycle witness.
    private T149AndroidRuntime(){}
    private static boolean enabled(){return GmsM403Flags.manifestReceivers();}
    private static final class Pending {
        final IBinder deliveryToken=new android.os.Binder();
        final IBinder sharedToken;
        final IIntentReceiver completion;
        final String completionToken;
        final GmsManifestDirectory.Record record;
        final adapter.packagemanager.BmsInstallationIdentity sender;
        final long deadline;
        final String action;
        Intent registeredIntent;
        boolean claimed,normalReturned,aborted,finishSeen,finalizing,callbackSent;
        String abortStage;
        int resultCode;
        String resultData;
        Bundle resultExtras;
        Pending(IBinder sharedToken,IIntentReceiver completion,String completionToken,GmsManifestDirectory.Record record,
                adapter.packagemanager.BmsInstallationIdentity sender,Intent intent,long deadline){
            this.sharedToken=sharedToken;this.completion=completion;this.completionToken=completionToken;this.record=record;
            this.sender=sender;registeredIntent=intent;this.action=intent.getAction();this.deadline=deadline;
        }
    }
    private static void requireFrameworkFrame(StackWalker.StackFrame caller,String name,String method){
        if(caller.getDeclaringClass().getClassLoader()!=T149AndroidRuntime.class.getClassLoader()
                ||!caller.getClassName().equals(name)||!caller.getMethodName().equals(method))throw new SecurityException("Not the ActivityThread lifecycle entry");
    }
    /** Called reflectively only by the patched real ApplicationThread.scheduleReceiver. */
    public static IBinder claimTokenIfT149(Intent intent,android.content.pm.ActivityInfo info,int user,int uid,String packageName){
        requireFrameworkFrame(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).walk(f->f.skip(1).findFirst().orElseThrow()),
                "android.app.ActivityThread$ApplicationThread","scheduleReceiver");
        Pending task;
        synchronized(PENDING_LOCK){task=pending;if(task==null||task.registeredIntent!=intent||task.claimed)return null;}
        task.record.requireCurrent(intent.getAction());task.sender.requireSame(PackageManagerAdapter.d2InstalledIdentity(task.sender.packageName));
        if(info!=task.record.info||user!=task.record.receiver.user||uid!=task.sender.uid||!task.sender.packageName.equals(packageName)
                ||!new ComponentName(info.packageName,info.name).equals(intent.getComponent()))throw new SecurityException("T149 claim context changed");
        synchronized(PENDING_LOCK){
            if(pending!=task||task.registeredIntent!=intent||task.claimed||!enabled()
                    ||Thread.currentThread().isInterrupted()||SystemClock.elapsedRealtime()>=task.deadline)throw new SecurityException("T149 claim expired or changed");
            task.registeredIntent=null;task.claimed=true;return task.deliveryToken;
        }
    }
    /** Positive normal-return witness or explicit abort, emitted by the patched real handleReceiver. */
    public static void recordReceiverLifecycle(IBinder token,String event){
        requireFrameworkFrame(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).walk(f->f.skip(1).findFirst().orElseThrow()),
                "android.app.ActivityThread","ohT149Lifecycle");
        Pending task;
        synchronized(PENDING_LOCK){
            task=pending;if(task==null||!task.claimed||token==null||token==task.sharedToken||token!=task.deliveryToken||task.callbackSent)return;
            if("RETURNED".equals(event))task.normalReturned=true;
            else if("ABORT_INSTANTIATE".equals(event)||"ABORT_RECEIVE".equals(event)){task.aborted=true;task.abortStage=event;}
            else throw new SecurityException("Unknown T149 lifecycle event");
        }
        completeIfReady(task);
    }
    private static void completeIfReady(Pending task){
        synchronized(PENDING_LOCK){
            if(pending!=task||task.finalizing||task.callbackSent||!task.finishSeen||(!task.normalReturned&&!task.aborted))return;
            task.finalizing=true;
        }
        boolean verified=false;
        try{
            task.record.requireCurrent(task.action);
            task.sender.requireSame(PackageManagerAdapter.d2InstalledIdentity(task.sender.packageName));
            verified=enabled()&&SystemClock.elapsedRealtime()<task.deadline;
        }catch(RuntimeException|LinkageError unknown){AdapterLog.w("OH_T149","UNKNOWN completion metadata/gate/deadline");}
        T149ManifestBroadcastExecutor.Completion terminal;
        synchronized(PENDING_LOCK){
            if(pending!=task||task.callbackSent)return;
            terminal=(!verified||!enabled()||SystemClock.elapsedRealtime()>=task.deadline)?T149ManifestBroadcastExecutor.Completion.UNKNOWN:task.aborted?T149ManifestBroadcastExecutor.Completion.FAILED:
                    T149ManifestBroadcastExecutor.Completion.FINISHED;
            task.callbackSent=true;pending=null;PENDING_LOCK.notifyAll();
        }
        if(task.aborted)AdapterLog.w("OH_T149","receiver_abort="+task.abortStage+" completion="+terminal);
        try{task.completion.performReceive(new Intent(RESULT).putExtra(COMPLETION_TOKEN,task.completionToken).putExtra(COMPLETION_STATE,terminal.name()).putExtra("adapter.broadcast.T149.abort_stage",task.abortStage),task.resultCode,task.resultData,task.resultExtras,false,false,task.record.receiver.user);}
        catch(RemoteException|RuntimeException dead){AdapterLog.w("OH_T149","UNKNOWN completion callback after actual unique-token finish");}
    }
    public static synchronized void publishOwnReceivers(){
        if(!enabled())return;
        try{ActivityThread.class.getMethod("enableAdapterT149Hook").invoke(null);}
        catch(ReflectiveOperationException|LinkageError unavailable){throw new IllegalStateException("T149 framework hook unavailable",unavailable);}
        GmsM403Runtime.Session session=GmsM403Runtime.session();
        PackageInfo own=adapter.packagemanager.AndroidPackageResolver.getPackageInfo(session.identity.packageName,PackageManager.GET_RECEIVERS|PackageManager.GET_META_DATA);
        if(own==null)throw new IllegalStateException("Own receiver declarations unknown");
        if(own.receivers==null)return;
        for(android.content.pm.ActivityInfo info:own.receivers){
            if(!session.process.equals(info.processName)||!info.enabled||!info.applicationInfo.enabled)continue;
            String component=new ComponentName(info.packageName,info.name).flattenToString();
            for(String action:new String[]{ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE,ManifestProcessLauncher.LaunchRequest.GSERVICES_CHANGED}){
                GmsManifestDirectory.Record record;
                try{record=GmsManifestDirectory.exact(component,action);}catch(SecurityException notThisAction){continue;}
                String key=AndroidManifestProcessLauncher.key(component);
                if(registrations.containsKey(key))break;
                try{
                    D2HandleTransport.Registration registration=GmsM403Runtime.transport().register(D2HandleTransport.Kind.RECEIVER,AndroidManifestProcessLauncher.target(record),(caller,peer,requestedAction)->{
                        session.requireCurrent();record.requireCurrent(requestedAction);
                        if(!enabled()||!ManifestProcessLauncher.LaunchRequest.allowlisted(requestedAction)||caller.uid!=peer.uid||peer.uid!=session.identity.uid)throw new SecurityException("T149 sender permission backend unverified");
                        adapter.packagemanager.BmsInstallationIdentity sender=PackageManagerAdapter.d2InstalledIdentity(caller.packageName);
                        if(sender.uid!=peer.uid)throw new SecurityException("Sender owner changed");
                        java.util.concurrent.atomic.AtomicBoolean consumed=new java.util.concurrent.atomic.AtomicBoolean();
                        IIntentReceiver endpoint=new IIntentReceiver.Stub(){
                            public void performReceive(Intent input,int code,String data,Bundle extras,boolean ordered,boolean sticky,int user)throws RemoteException{
                                final int actualUid=android.os.Binder.getCallingUid();
                                if(actualUid!=peer.uid||android.os.UserHandle.getUserId(actualUid)!=session.user)throw new SecurityException("T149 actual Binder caller differs from handshake");
                                session.requireCurrent();sender.requireSame(PackageManagerAdapter.d2InstalledIdentity(caller.packageName));record.requireCurrent(requestedAction);
                                if(!enabled()||input==null||ordered||sticky||(input.getFlags()&Intent.FLAG_RECEIVER_REGISTERED_ONLY)!=0||!requestedAction.equals(input.getAction())||!new ComponentName(record.info.packageName,record.info.name).equals(input.getComponent())||user!=record.receiver.user)throw new SecurityException("T149 request changed");
                                Bundle control=input.getExtras();IBinder callback=control==null?null:control.getBinder(CALLBACK);long deadline=input.getLongExtra(DEADLINE,-1);
                                String completionToken=input.getStringExtra(COMPLETION_TOKEN);
                                IIntentReceiver completion=IIntentReceiver.Stub.asInterface(callback);
                                if(completion==null||completionToken==null||completionToken.length()!=36
                                        ||deadline<=SystemClock.elapsedRealtime()||deadline-SystemClock.elapsedRealtime()>30_000)throw new SecurityException("T149 callback/token/deadline invalid");
                                Intent intent=new Intent(input);intent.removeExtra(CALLBACK);intent.removeExtra(DEADLINE);
                                intent.removeExtra(COMPLETION_TOKEN);
                                IApplicationThread thread=ActivityThread.currentActivityThread().getApplicationThread();
                                Pending task;
                                synchronized(PENDING_LOCK){
                                    if(consumed.get())throw new SecurityException("T149 endpoint already consumed");
                                    while(pending!=null){
                                        if(!enabled()||Thread.currentThread().isInterrupted()||SystemClock.elapsedRealtime()>=deadline)throw new SecurityException("T149 waiting delivery expired or revoked");
                                        try{PENDING_LOCK.wait(Math.max(1,Math.min(100,deadline-SystemClock.elapsedRealtime())));}
                                        catch(InterruptedException interrupted){Thread.currentThread().interrupt();throw new RemoteException("T149 waiting delivery interrupted");}
                                    }
                                    if(!consumed.compareAndSet(false,true))throw new SecurityException("T149 endpoint already consumed");
                                    task=new Pending(thread.asBinder(),completion,completionToken,record,sender,intent,deadline);
                                    pending=task;GmsM403Runtime.markT149Used();
                                }
                                // From this boundary a queued receiver may run. Failure/timeout never removes pending.
                                if(!enabled()||Thread.currentThread().isInterrupted()||SystemClock.elapsedRealtime()>=deadline){
                                    synchronized(PENDING_LOCK){if(pending==task){pending=null;PENDING_LOCK.notifyAll();}}
                                    throw new SecurityException("T149 admission expired before scheduleReceiver");
                                }
                                try{
                                    thread.scheduleReceiver(intent,record.info,android.content.res.CompatibilityInfo.DEFAULT_COMPATIBILITY_INFO,code,data,extras,
                                            ordered,false,user,20,peer.uid,caller.packageName);
                                }finally{
                                    synchronized(PENDING_LOCK){if(!task.claimed&&pending==task){task.registeredIntent=null;pending=null;PENDING_LOCK.notifyAll();}}
                                }
                                if(!task.claimed)throw new RemoteException("UNKNOWN T149 framework did not claim the exact delivery token");
                            }
                        };
                        return new D2HandleTransport.Endpoint<IBinder>(){
                            public IBinder handle(){session.requireCurrent();record.requireCurrent(requestedAction);return endpoint.asBinder();}
                            public void close(){} // A dispatched/goAsync receiver stays owned until the real finishReceiver.
                        };
                    });
                    D2HandleTransport.Registration old=registrations.putIfAbsent(key,registration);if(old!=null)registration.close();
                }catch(IOException failure){throw new IllegalStateException("T149 endpoint publication failed",failure);}
                break;
            }
        }
    }
    public static boolean finish(IBinder who,int resultCode,String resultData,Bundle extras,boolean abort){
        Pending task;
        synchronized(PENDING_LOCK){
            task=pending;
            if(task==null||who==null||who==task.sharedToken||who!=task.deliveryToken||!task.claimed||task.finishSeen)return false;
            final int actualUid=android.os.Binder.getCallingUid();
            if(actualUid!=task.record.receiver.owner.uid||android.os.UserHandle.getUserId(actualUid)!=task.record.receiver.user)throw new SecurityException("T149 finish caller UID/user rejected");
            java.util.List<StackWalker.StackFrame> frames=StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).walk(f->f.skip(1).limit(2).collect(java.util.stream.Collectors.toList()));
            if(frames.size()!=2)throw new SecurityException("T149 finish source missing");
            requireFrameworkFrame(frames.get(0),"adapter.activity.ActivityManagerAdapter","finishReceiver");
            requireFrameworkFrame(frames.get(1),"android.content.BroadcastReceiver$PendingResult","sendFinished");
            task.finishSeen=true;task.resultCode=resultCode;task.resultData=resultData;task.resultExtras=extras;
        }
        completeIfReady(task);return true;
    }
    /** Queues bounded work; a successful queue operation is never logged as a completed broadcast. */
    public static void schedule(Intent supplied,int user,String[] excludedPackages,android.os.Bundle options,String[] requiredPermissions,String[] excludePermissions){
        Class<?> issuer=StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass();
        if(issuer.getClassLoader()!=T149AndroidRuntime.class.getClassLoader()
                ||!issuer.getName().equals("adapter.activity.ActivityManagerAdapter"))throw new SecurityException("Not the framework broadcast entry");
        if(options!=null&&!options.isEmpty()||(requiredPermissions!=null&&requiredPermissions.length>0)||(excludePermissions!=null&&excludePermissions.length>0))throw new UnsupportedOperationException("T149 broadcast restrictions require an approved permission/options backend");
        if(!enabled()||!ManifestProcessLauncher.LaunchRequest.allowlisted(supplied.getAction()))return;
        GmsM403Runtime.Session session=GmsM403Runtime.session();session.requireCurrent();
        if(android.os.Binder.getCallingUid()!=Process.myUid()||(user!=0&&user!=session.user&&user!=android.os.UserHandle.USER_CURRENT))throw new SecurityException("T149 sender/user rejected before queue");
        String[] excluded=excludedPackages==null?new String[0]:excludedPackages.clone();
        Intent intent=new Intent(supplied);if(supplied.getExtras()!=null)intent.replaceExtras(supplied.getExtras().deepCopy());
        long deadline=SystemClock.elapsedRealtime()+30_000;
        synchronized(tasks){if(reserved>=32)throw new IllegalStateException("T149 receipt capacity");reserved++;}
        OwnSyncThreads.Ticket<List<T149ManifestBroadcastExecutor.Receipt>> ticket;
        try{ticket=workers.submit(session,intent,true,new OwnSyncThreads.Work<List<T149ManifestBroadcastExecutor.Receipt>>(){
            public OwnSyncThreads.Outcome<List<T149ManifestBroadcastExecutor.Receipt>> run(OwnSyncThreads.Cancellation cancellation)throws Exception{
                List<T149ManifestBroadcastExecutor.Receipt> receipts=new ArrayList<>();
                for(GmsManifestDirectory.Record record:GmsManifestDirectory.resolve(intent)){
                    if(java.util.Arrays.asList(excluded).contains(record.receiver.owner.packageName))continue;
                    if(record.receiver.user!=session.user)throw new SecurityException("T149 target user changed");
                    cancellation.check();session.requireCurrent();
                    T149ManifestBroadcastExecutor.Host host=new T149ManifestBroadcastExecutor.Host(){
                        public boolean d2Enabled(){return GmsM403Flags.d2();}
                        public boolean manifestEnabled(){return enabled()&&!cancellation.isCancelled();}
                        public void requireCurrent(T149ManifestBroadcastExecutor.Receiver receiver,String action){
                            session.requireCurrent();record.requireCurrent(action);
                            if(receiver.owner.uid!=session.identity.uid)throw new SecurityException("T149 cross-UID permission backend unverified");
                            if(!record.info.exported&&receiver.owner.uid!=session.identity.uid)throw new SecurityException("Receiver not exported");
                        }
                        public T149ManifestBroadcastExecutor.Delivery dispatch(T149ManifestBroadcastExecutor.Receiver receiver,String action,ManifestProcessLauncher.LaunchRequest request,T149ManifestBroadcastExecutor.Admission admission)throws IOException{
                            D2ServiceRouter.App caller=new D2ServiceRouter.App(session.identity.packageName,session.identity.uid);
                            D2HandleTransport.Binding<IBinder> binding=GmsM403Runtime.transport().open(caller,D2HandleTransport.Kind.RECEIVER,AndroidManifestProcessLauncher.target(record),action);
                            boolean accepted=false;
                            try{
                                if(binding==null||!binding.isAlive())throw new IOException("Receiver binding not alive");
                                final D2ServiceRouter.Peer callbackPeer=binding.peer();
                                D2ServiceRouter.requireOwner(callbackPeer,AndroidManifestProcessLauncher.target(record));
                                IIntentReceiver remote=IIntentReceiver.Stub.asInterface(binding.handle());if(remote==null)throw new IOException("Receiver handle missing");
                                CountDownLatch finished=new CountDownLatch(1);
                                String completionToken=java.util.UUID.randomUUID().toString();
                                java.util.concurrent.atomic.AtomicReference<T149ManifestBroadcastExecutor.Completion> completion=new java.util.concurrent.atomic.AtomicReference<>();
                                IIntentReceiver callback=new IIntentReceiver.Stub(){public void performReceive(Intent result,int rc,String data,Bundle extras,boolean ordered,boolean sticky,int user){
                                    // The per-delivery Binder and token were sent only on the admitted binding.
                                    // oneway Binder has no calling PID; the driver still supplies the UID.
                                    if(result==null||!RESULT.equals(result.getAction())||user!=receiver.user||android.os.Binder.getCallingUid()!=receiver.owner.uid
                                            ||!completionToken.equals(result.getStringExtra(COMPLETION_TOKEN)))return;
                                    String state=result.getStringExtra(COMPLETION_STATE);
                                    T149ManifestBroadcastExecutor.Completion observed;
                                    if("FINISHED".equals(state))observed=T149ManifestBroadcastExecutor.Completion.FINISHED;
                                    else if("FAILED".equals(state))observed=T149ManifestBroadcastExecutor.Completion.FAILED;
                                    else if("UNKNOWN".equals(state))observed=T149ManifestBroadcastExecutor.Completion.UNKNOWN;
                                    else return;
                                    if(completion.compareAndSet(null,observed))finished.countDown();
                                }};
                                Intent outgoing=new Intent(intent).setComponent(new ComponentName(record.info.packageName,record.info.name))
                                        .putExtra(COMPLETION_TOKEN,completionToken);
                                Bundle extras=outgoing.getExtras()==null?new Bundle():new Bundle(outgoing.getExtras());extras.putBinder(CALLBACK,callback.asBinder());extras.putLong(DEADLINE,request.deadlineMs);outgoing.replaceExtras(extras);
                                admission.enter(binding.peer());
                                try{remote.performReceive(outgoing,0,null,null,false,false,receiver.user);}catch(RemoteException failure){throw new IOException("Receiver dispatch uncertain",failure);}
                                T149ManifestBroadcastExecutor.Delivery delivery=new T149ManifestBroadcastExecutor.Delivery(){
                                    public T149ManifestBroadcastExecutor.Completion await(long until)throws InterruptedException{
                                        long remaining=until-SystemClock.elapsedRealtime();
                                        return remaining>0&&finished.await(remaining,TimeUnit.MILLISECONDS)?completion.get():T149ManifestBroadcastExecutor.Completion.TIMED_OUT;
                                    }
                                    public void close(){binding.close();}
                                };accepted=true;return delivery;
                            }finally{if(!accepted&&binding!=null)binding.close();}
                        }
                    };
                    receipts.add(new T149ManifestBroadcastExecutor(new AndroidManifestProcessLauncher(),host,SystemClock::elapsedRealtime).execute(record.receiver,intent.getAction(),deadline));
                }
                return OwnSyncThreads.Outcome.completed(receipts);
            }
            public void cancel(Thread thread){thread.interrupt();}
        });}catch(RuntimeException|Error failure){synchronized(tasks){reserved--;}throw failure;}
        synchronized(tasks){tasks.add(ticket);
            if(!monitorStarted){monitorStarted=true;Executors.newSingleThreadScheduledExecutor(r->{Thread t=new Thread(r,"nhp-t149-monitor");t.setDaemon(true);return t;}).scheduleWithFixedDelay(T149AndroidRuntime::poll,0,25,TimeUnit.MILLISECONDS);}
        }
    }
    private static void poll(){
        workers.poll();synchronized(tasks){java.util.Iterator<OwnSyncThreads.Ticket<List<T149ManifestBroadcastExecutor.Receipt>>> iterator=tasks.iterator();while(iterator.hasNext()){
            OwnSyncThreads.Ticket<List<T149ManifestBroadcastExecutor.Receipt>> ticket=iterator.next();
            if(ticket.isDone()){
                try{
                    OwnSyncThreads.Outcome<List<T149ManifestBroadcastExecutor.Receipt>> result=ticket.await(0,TimeUnit.MILLISECONDS);
                    if(reported.add(ticket)){
                        AdapterLog.i("OH_T149","host task terminal="+result.state+" owned_work_active="+workers.isActive(ticket));
                        if(result.result!=null)for(T149ManifestBroadcastExecutor.Receipt receipt:result.result)AdapterLog.i("OH_T149","receiver="+receipt.state+" attempted="+receipt.dispatchAttempted+" completion="+receipt.observedCompletion);
                    }
                }catch(InterruptedException interrupted){Thread.currentThread().interrupt();AdapterLog.w("OH_T149","UNKNOWN monitor interrupted");continue;}
                catch(java.util.concurrent.TimeoutException impossible){AdapterLog.w("OH_T149","UNKNOWN inconsistent terminal ticket");continue;}
                if(!workers.isActive(ticket)){iterator.remove();reported.remove(ticket);reserved--;}
            }
        }}
    }
}
