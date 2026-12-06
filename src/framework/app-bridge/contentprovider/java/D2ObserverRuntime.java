/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.AdapterLog;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.GmsSameUidProcesses;
import adapter.packagemanager.GmsProviderDirectory;
import adapter.packagemanager.PackageManagerAdapter;
import android.content.IContentService;
import android.database.IContentObserver;
import android.net.Uri;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;
import java.io.IOException;
import java.util.concurrent.TimeUnit;

/** Real content service Binder callbacks on live same-UID D2 processes; no cold-start or secondary transport. */
public final class D2ObserverRuntime {
    private static final String KIND="observe";
    private static final String REMOTE="@D2_OBSERVER:";
    private static D2HandleTransport.Registration publication;
    private static final LiveCallbackTasks workers=new LiveCallbackTasks(8,64,TimeUnit.SECONDS.toNanos(2),TimeUnit.MILLISECONDS.toNanos(250),e->AdapterLog.i("OH_D2Observer","host task terminal="+e.state+" owned_thread_active="+e.ownedThreadActive));
    private D2ObserverRuntime(){}
    public static void requireCaller(){
        GmsM403Runtime.session().requireCurrent();
        if(android.os.Binder.getCallingUid()!=Process.myUid())throw new SecurityException("Cross-UID observer permission backend unverified");
    }
    public static int canonicalUser(int user){
        requireCaller();int own=GmsM403Runtime.session().user;
        if(user==0||user==android.os.UserHandle.USER_CURRENT||user==android.os.UserHandle.USER_CURRENT_OR_SELF||user==own)return own;
        throw new SecurityException("Cross-user observer backend unverified");
    }
    public static void requireUri(Uri uri){
        requireCaller();if(uri==null||uri.getAuthority()==null)throw new IllegalArgumentException("Missing observed authority");
        if("settings".equals(uri.getAuthority()))return; // Existing OH property-backed settings surface remains local.
        GmsProviderDirectory.Resolved owner=GmsProviderDirectory.resolve(uri.getAuthority());
        if(owner==null||owner.identity.uid!=Process.myUid())throw new SecurityException("Observer provider owner/permission UNKNOWN");
        owner.requireEnabledCurrent();
    }
    public static boolean remoteFrame(String callingPackage){
        if(callingPackage==null||!callingPackage.startsWith(REMOTE))return false;
        requireCaller();String source=callingPackage.substring(REMOTE.length());
        if(PackageManagerAdapter.d2InstalledIdentity(source).uid!=Process.myUid())throw new SecurityException("Observer source UID changed");
        return true;
    }
    public static synchronized void prepare(){
        requireCaller();if(publication!=null)return;
        GmsSameUidProcesses.Record own=GmsSameUidProcesses.own();
        try{
            publication=GmsM403Runtime.transport().register(D2HandleTransport.Kind.OBSERVER,own.target(KIND),(caller,peer,action)->{
                own.requireCurrent();if(!GmsM403Flags.content()||caller.uid!=peer.uid||peer.uid!=Process.myUid())throw new SecurityException("Observer peer rejected");
                if(PackageManagerAdapter.d2InstalledIdentity(caller.packageName).uid!=peer.uid)throw new SecurityException("Observer source owner changed");
                return new D2HandleTransport.Endpoint<IBinder>(){
                    public IBinder handle(){own.requireCurrent();return ContentServiceAdapter.getInstance().asBinder();}
                    public void close(){} // Local service owns registrations; ending a notification creates no new observer.
                };
            });
        }catch(IOException error){throw new IllegalStateException("Observer endpoint unavailable",error);}
    }
    public static void notifyRemote(Uri[] supplied,IContentObserver observer,boolean wantsSelf,int flags,int user){
        requireCaller();GmsM403Runtime.Session session=GmsM403Runtime.session();
        if(supplied.length>256)throw new IllegalArgumentException("Observer notification limit");
        Uri[] uris=supplied.clone();for(Uri uri:uris)if(uri!=null)requireUri(uri);
        long until=SystemClock.elapsedRealtime()+2_000;
        workers.submit(session,new OwnSyncThreads.Work<Integer>(){
            public OwnSyncThreads.Outcome<Integer> run(OwnSyncThreads.Cancellation cancellation)throws Exception{
                int queued=0;boolean unknown=false;
                for(GmsSameUidProcesses.Record target:GmsSameUidProcesses.current()){
                    if(target.identity.packageName.equals(session.identity.packageName)&&target.process.equals(session.process))continue;
                    cancellation.check();session.requireCurrent();target.requireCurrent();
                    try(D2HandleTransport.Binding<IBinder> binding=GmsM403Runtime.transport().open(new D2ServiceRouter.App(session.identity.packageName,session.identity.uid),D2HandleTransport.Kind.OBSERVER,target.target(KIND),KIND)){
                        cancellation.check();target.requireCurrent();
                        if(!GmsM403Flags.content()||SystemClock.elapsedRealtime()>=until)throw new IOException("Observer deadline");
                        if(binding==null||!binding.isAlive())throw new IOException("Observer binding not alive");
                        D2ServiceRouter.requireOwner(binding.peer(),target.target(KIND));
                        IContentService remote=IContentService.Stub.asInterface(binding.handle());if(remote==null)throw new IOException("Observer service missing");
                        cancellation.check();if(!GmsM403Flags.content()||SystemClock.elapsedRealtime()>=until)throw new IOException("Observer admission expired");
                        // Sync upload coalescing belongs only to the originating process. Marker prevents re-forwarding.
                        remote.notifyChange(uris,observer,wantsSelf,flags&~android.content.ContentResolver.NOTIFY_SYNC_TO_NETWORK,user,37,REMOTE+session.identity.packageName);queued++;
                    }catch(IOException unobserved){unknown=true;AdapterLog.w("OH_D2Observer","UNKNOWN live observer endpoint; no cold start attempted");}
                }
                AdapterLog.i("OH_D2Observer","queued="+queued+" some_endpoints_unknown="+unknown);
                return unknown?OwnSyncThreads.Outcome.failed(queued,new IOException("Observer endpoints unverified")):OwnSyncThreads.Outcome.completed(queued);
            }
            public void cancel(Thread owned){owned.interrupt();}
        });
    }
}
