/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.contentprovider.OwnSyncThreads;
import adapter.core.AdapterLog;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.GmsPackageTrust;
import adapter.packagemanager.GmsSameUidProcesses;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.ScopedD2Peer;
import android.content.IIntentReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/** Live same-UID unordered dynamic notifications. There is deliberately no ManifestProcessLauncher reference. */
public final class D2DynamicBroadcasts {
    private static final String KIND="dynamic";
    private static final List<Entry> entries=new ArrayList<>();
    private static volatile D2HandleTransport.Registration publication;
    private static final adapter.contentprovider.LiveCallbackTasks workers=new adapter.contentprovider.LiveCallbackTasks(8,64,TimeUnit.SECONDS.toNanos(2),TimeUnit.MILLISECONDS.toNanos(250),e->AdapterLog.i("OH_D2Dynamic","host task terminal="+e.state+" owned_thread_active="+e.ownedThreadActive));
    private D2DynamicBroadcasts(){}
    private static final class Entry {
        final IIntentReceiver receiver;final IntentFilter filter;final String permission;final int user;
        volatile boolean active=true;
        Entry(IIntentReceiver receiver,IntentFilter filter,String permission,int user){this.receiver=receiver;this.filter=new IntentFilter(filter);this.permission=permission;this.user=user;}
    }
    public static boolean handles(String action){return GmsM403Flags.dynamicReceivers()&&ManifestProcessLauncher.LaunchRequest.allowlisted(action);}
    public static synchronized void prepare(){
        if(publication!=null)return;
        GmsM403Runtime.Session session=GmsM403Runtime.session();
        GmsSameUidProcesses.Record own=GmsSameUidProcesses.own();own.requireCurrent();
        try{
            publication=GmsM403Runtime.transport().register(D2HandleTransport.Kind.RECEIVER,own.target(KIND),(caller,peer,action)->{
                own.requireCurrent();
                if(!GmsM403Flags.dynamicReceivers()||peer.uid!=session.identity.uid||caller.uid!=peer.uid||!handles(action))throw new SecurityException("Dynamic sender scope rejected");
                adapter.packagemanager.BmsInstallationIdentity sender=PackageManagerAdapter.d2InstalledIdentity(caller.packageName);
                if(sender.uid!=peer.uid)throw new SecurityException("Dynamic sender installation changed");
                IIntentReceiver endpoint=new IIntentReceiver.Stub(){public void performReceive(Intent intent,int code,String data,Bundle extras,boolean ordered,boolean sticky,int user)throws android.os.RemoteException{
                    int actualUid=android.os.Binder.getCallingUid();
                    if(actualUid!=peer.uid||android.os.UserHandle.getUserId(actualUid)!=session.user)throw new SecurityException("Dynamic actual Binder caller differs from handshake");
                    own.requireCurrent();sender.requireSame(PackageManagerAdapter.d2InstalledIdentity(caller.packageName));
                    if(!handles(action)||intent==null||!action.equals(intent.getAction())||ordered||(user!=0&&user!=session.user))throw new SecurityException("Dynamic frame changed");
                    List<Entry> targets=new ArrayList<>();synchronized(entries){targets.addAll(entries);}
                    for(Entry e:targets){
                        if(!e.active||e.user!=session.user)continue;
                        if(intent.getPackage()!=null&&!intent.getPackage().equals(session.identity.packageName))continue;
                        if(intent.getComponent()!=null)continue; // Explicit components belong to manifest routing.
                        if(e.filter.match(intent.getAction(),intent.getType(),intent.getScheme(),intent.getData(),intent.getCategories(),"D2Dynamic")<0)continue;
                        if(e.permission!=null&&!e.permission.isEmpty())continue; // Skip this unverified target; later eligible receivers still receive.
                        own.requireCurrent();if(!e.active||!handles(action))continue;
                        e.receiver.performReceive(new Intent(intent),code,data,extras,false,sticky,session.user);
                    }
                }};
                return new D2HandleTransport.Endpoint<IBinder>(){public IBinder handle(){own.requireCurrent();return endpoint.asBinder();}public void close(){}};
            });
        }catch(IOException failure){throw new IllegalStateException("D2 dynamic endpoint unavailable",failure);}
    }
    public static void add(String callerPackage,IIntentReceiver receiver,IntentFilter filter,String permission,int user){
        GmsM403Runtime.Session session=GmsM403Runtime.session();session.requireCurrent();
        boolean sameUid = Binder.getCallingUid() == Process.myUid();
        if (!session.identity.packageName.equals(callerPackage)
                || (user != 0 && user != session.user && user != android.os.UserHandle.USER_CURRENT)) {
            throw scopeDenied();
        }
        ScopedD2Peer peer = sameUid ? null : scopedSelfRegistration(session, receiver);
        if (!sameUid && peer == null) throw scopeDenied();
        if (sameUid) prepare();
        Entry entry = new Entry(receiver,filter,permission,session.user);
        synchronized (entries) {
            if (entries.size() >= 512) throw new IllegalStateException("Dynamic receiver limit");
            if (peer != null && !currentRegistrationPeer(session, peer)) throw scopeDenied();
            entries.add(entry);
            GmsM403Runtime.markDynamicUsed();
        }
    }

    private static ScopedD2Peer scopedSelfRegistration(GmsM403Runtime.Session session, IIntentReceiver receiver) {
        String owner = session.identity.packageName;
        // The receiver entry point publishes this process's endpoint before registering.
        if (publication == null
                || (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner))
                || !(receiver instanceof IIntentReceiver.Stub) || receiver.asBinder() != receiver) return null;
        try {
            ScopedD2Peer peer = ScopedD2Peer.capture(session.user);
            return peer != null && GmsPackageTrust.signedCore(owner, session.identity.uid) ? peer : null;
        } catch (RuntimeException | LinkageError unavailable) {
            AdapterLog.w("OH_D2Dynamic", "UNKNOWN scoped receiver owner");
            return null;
        }
    }

    private static boolean currentRegistrationPeer(GmsM403Runtime.Session session, ScopedD2Peer peer) {
        try {
            session.requireCurrent();
            return peer.isCurrent();
        } catch (RuntimeException | LinkageError unavailable) {
            AdapterLog.w("OH_D2Dynamic", "UNKNOWN scoped receiver peer");
            return false;
        }
    }

    private static SecurityException scopeDenied() {
        return new SecurityException("Dynamic registration owner/user mismatch");
    }

    public static void remove(IIntentReceiver receiver){
        synchronized(entries){entries.removeIf(e->{if(e.receiver.asBinder()==receiver.asBinder()){e.active=false;return true;}return false;});}
    }
    public static void send(Intent supplied,String resolvedType,String[] requiredPermissions,String[] excludePermissions,String[] excludePackages,int user){
        GmsM403Runtime.Session session=GmsM403Runtime.session();session.requireCurrent();
        if(!handles(supplied.getAction())||(user!=0&&user!=session.user&&user!=android.os.UserHandle.USER_CURRENT))throw new SecurityException("Dynamic send user/action rejected");
        if((requiredPermissions!=null&&requiredPermissions.length>0)||(excludePermissions!=null&&excludePermissions.length>0))throw new SecurityException("Dynamic receiver permission backend unverified");
        Intent intent=new Intent(supplied);if(resolvedType!=null)intent.setDataAndType(intent.getData(),resolvedType);if(supplied.getExtras()!=null)intent.replaceExtras(supplied.getExtras().deepCopy());
        String[] excluded=excludePackages==null?new String[0]:excludePackages.clone();long until=SystemClock.elapsedRealtime()+2_000;
        workers.submit(session,new OwnSyncThreads.Work<Integer>(){
            public OwnSyncThreads.Outcome<Integer> run(OwnSyncThreads.Cancellation cancellation)throws Exception{
                int queued=0;boolean unknown=false;
                for(GmsSameUidProcesses.Record target:GmsSameUidProcesses.current()){
                    if(java.util.Arrays.asList(excluded).contains(target.identity.packageName))continue;
                    if(intent.getPackage()!=null&&!intent.getPackage().equals(target.identity.packageName))continue;
                    cancellation.check();session.requireCurrent();target.requireCurrent();
                    try(D2HandleTransport.Binding<IBinder> binding=GmsM403Runtime.transport().open(new D2ServiceRouter.App(session.identity.packageName,session.identity.uid),D2HandleTransport.Kind.RECEIVER,target.target(KIND),intent.getAction())){
                        cancellation.check();target.requireCurrent();if(!handles(intent.getAction())||SystemClock.elapsedRealtime()>=until)throw new IOException("Dynamic dispatch deadline");
                        if(binding==null||!binding.isAlive())throw new IOException("Dynamic binding not alive");
                        D2ServiceRouter.requireOwner(binding.peer(),target.target(KIND));
                        IIntentReceiver remote=IIntentReceiver.Stub.asInterface(binding.handle());if(remote==null)throw new IOException("Dynamic handle missing");
                        cancellation.check();if(!handles(intent.getAction())||SystemClock.elapsedRealtime()>=until)throw new IOException("Dynamic admission expired");
                        remote.performReceive(new Intent(intent),0,null,null,false,false,session.user);queued++;
                    }catch(IOException unavailable){unknown=true;AdapterLog.w("OH_D2Dynamic","UNKNOWN live callback endpoint; no cold start attempted");}
                }
                AdapterLog.i("OH_D2Dynamic","queued="+queued+" some_endpoints_unknown="+unknown);
                return unknown?OwnSyncThreads.Outcome.failed(queued,new IOException("Some callback endpoints unverified")):OwnSyncThreads.Outcome.completed(queued);
            }
            public void cancel(Thread owned){owned.interrupt();}
        });
    }
}
