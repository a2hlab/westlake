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
        try {
            GmsM403Runtime.session().requireCurrent();
        } catch (IllegalStateException unavailable) {
            throw new SecurityException("Observer caller evidence unavailable", unavailable);
        }
        if (android.os.Binder.getCallingUid() != Process.myUid()
                && !adapter.activity.D2OperationPermission.hasActiveAuthenticatedScope())
            throw new SecurityException("Cross-UID observer permission backend unverified");
    }
    public static int canonicalUser(int user){
        requireCaller();int own=GmsM403Runtime.session().user;
        if(user==0||user==android.os.UserHandle.USER_CURRENT||user==android.os.UserHandle.USER_CURRENT_OR_SELF||user==own)return own;
        throw new SecurityException("Cross-user observer backend unverified");
    }
    public static void requireUri(Uri uri){requireUri(uri,false);}
    public static void requireUri(Uri uri,boolean write){
        requireCaller();if(uri==null||uri.getAuthority()==null)throw new IllegalArgumentException("Missing observed authority");
        String scopedCaller = null;
        if (android.os.Binder.getCallingUid() != Process.myUid()) {
            scopedCaller = adapter.activity.D2OperationPermission.authenticatedProviderPackage(uri.getAuthority());
            if (scopedCaller == null || "settings".equals(uri.getAuthority()))
                throw new SecurityException("Observer authority outside authenticated provider scope");
        }
        GmsProviderDirectory.Resolved owner;
        if ("settings".equals(uri.getAuthority())) {
            // An Android owner keeps its observer checks. The local OH route
            // requires a current self declaration lookup even without a catalogue.
            try {
                owner = GmsProviderDirectory.resolve(uri.getAuthority());
            } catch (GmsProviderDirectory.IncompleteProviderCatalogue incomplete) {
                if (!GmsProviderDirectory.ordinaryAcquisition())
                    throw new SecurityException("Settings observer owner evidence unavailable", incomplete);
                owner = null;
            } catch (IllegalStateException unavailable) {
                throw new SecurityException("Settings observer owner evidence unavailable", unavailable);
            }
            if (owner == null) {
                try {
                    if (adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider(uri.getAuthority()) != null)
                        throw new SecurityException("Android settings observer owner unavailable");
                } catch (IllegalStateException unavailable) {
                    throw new SecurityException("Settings observer declaration unavailable", unavailable);
                }
                return;
            }
        } else {
            owner = GmsProviderDirectory.requireResolved(uri.getAuthority());
        }
        if (scopedCaller != null) {
            var peer = adapter.packagemanager.GmsPackageTrust.currentIdentity(scopedCaller);
            if (peer.uid != android.os.Binder.getCallingUid()
                    || !adapter.packagemanager.GmsPackageTrust.provider(peer, owner.identity, owner.info.exported))
                throw new SecurityException("Authenticated provider observer permission UNKNOWN");
            GmsProviderRuntime.requireObserverAccess(owner.info, write);
        }
        if(owner.identity.uid!=Process.myUid()&&!adapter.packagemanager.GmsPackageTrust.provider(GmsM403Runtime.session().identity,owner.identity,owner.info.exported))throw new SecurityException("Observer provider permission UNKNOWN");
        // forceUriPermissions also applies within one UID; no authoritative URI grant is available.
        if(owner.info.forceUriPermissions)GmsProviderRuntime.requireObserverAccess(owner.info,write);
        if(owner.identity.uid!=Process.myUid()){GmsProviderRuntime.requireObserverAccess(owner.info,write);throw new SecurityException("UNSUPPORTED_CROSS_UID_OBSERVER_DELIVERY");}
        try {
            owner.requireEnabledCurrent();
        } catch (IllegalStateException unavailable) {
            throw new SecurityException("Observer owner evidence unavailable", unavailable);
        }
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
        Uri[] uris=supplied.clone();for(Uri uri:uris)if(uri!=null)requireUri(uri,true);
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
