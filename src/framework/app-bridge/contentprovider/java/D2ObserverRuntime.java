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
        String remoteObserverSender = null;
        if (android.os.Binder.getCallingUid() != Process.myUid()) {
            scopedCaller = adapter.activity.D2OperationPermission.authenticatedProviderPackage(uri.getAuthority());
            if (scopedCaller == null && write && !"settings".equals(uri.getAuthority())) {
                remoteObserverSender = adapter.activity.D2OperationPermission.authenticatedPackage();
            }
            if ((scopedCaller == null && remoteObserverSender == null) || "settings".equals(uri.getAuthority()))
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
        } else if (!write && scopedCaller == null && remoteObserverSender == null
                && "media".equals(uri.getAuthority())) {
            // Local read-only MediaStore observation (e.g. screenshot/photo observers in
            // ordinary apps) routes to OH DataShare when no Android owner is resolved and
            // the caller's own APK does not declare "media". Writes, cross-UID callers,
            // Android-owned "media", and non-catalogue failures remain fail-closed.
            try {
                owner = GmsProviderDirectory.resolve(uri.getAuthority());
            } catch (GmsProviderDirectory.IncompleteProviderCatalogue incomplete) {
                if (!GmsProviderDirectory.ordinaryAcquisition())
                    throw new SecurityException("Media observer owner evidence unavailable", incomplete);
                owner = null;
            } catch (IllegalStateException unavailable) {
                throw new SecurityException("Media observer owner evidence unavailable", unavailable);
            }
            if (owner == null) {
                try {
                    if (adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider(uri.getAuthority()) != null)
                        throw new SecurityException("Android media observer owner unavailable");
                } catch (IllegalStateException unavailable) {
                    throw new SecurityException("Media observer declaration unavailable", unavailable);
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
        if (remoteObserverSender != null) {
            var sender = adapter.packagemanager.GmsPackageTrust.currentIdentity(remoteObserverSender);
            if (sender.uid != android.os.Binder.getCallingUid()
                    || sender.uid != owner.identity.uid
                    || !GmsProviderRuntime.isAdmittedCrossUidGservicesObserver(
                            uri.getAuthority(), GmsM403Runtime.session().identity, owner))
                throw new SecurityException("Cross-UID observer delivery rejected");
            try {
                owner.requireEnabledCurrent();
            } catch (IllegalStateException unavailable) {
                throw new SecurityException("Observer owner evidence unavailable", unavailable);
            }
            return;
        }
        final boolean admittedTriadReadCandidate = !write && !owner.info.forceUriPermissions
                && owner.identity.uid != Process.myUid()
                && "com.android.vending".equals(GmsM403Runtime.session().identity.packageName)
                && (GservicesProviderPolicy.GSERVICES.equals(uri.getAuthority())
                    || GservicesProviderPolicy.SETTINGS.equals(uri.getAuthority()));
        if (!admittedTriadReadCandidate && owner.identity.uid != Process.myUid()) {
            boolean trustedProvider;
            try {
                trustedProvider = adapter.packagemanager.GmsPackageTrust.provider(
                        GmsM403Runtime.session().identity, owner.identity, owner.info.exported);
            } catch (IllegalStateException unavailable) {
                throw new SecurityException("Observer provider permission UNKNOWN", unavailable);
            }
            if (!trustedProvider) {
                throw new SecurityException("Observer provider permission UNKNOWN");
            }
        }
        // forceUriPermissions also applies within one UID; no authoritative URI grant is available.
        if(owner.info.forceUriPermissions)GmsProviderRuntime.requireObserverAccess(owner.info,write);
        if(owner.identity.uid!=Process.myUid()){
            if(!write&&GmsProviderRuntime.isAdmittedCrossUidGservicesObserver(uri.getAuthority(),GmsM403Runtime.session().identity,owner)){
                try {
                    owner.requireEnabledCurrent();
                } catch (IllegalStateException unavailable) {
                    throw new SecurityException("Observer owner evidence unavailable", unavailable);
                }
                return;
            }
            GmsProviderRuntime.requireObserverAccess(owner.info,write);throw new SecurityException("UNSUPPORTED_CROSS_UID_OBSERVER_DELIVERY");
        }
        try {
            owner.requireEnabledCurrent();
        } catch (IllegalStateException unavailable) {
            throw new SecurityException("Observer owner evidence unavailable", unavailable);
        }
    }
    public static boolean remoteFrame(String callingPackage){
        if(callingPackage==null||!callingPackage.startsWith(REMOTE))return false;
        requireCaller();String source=callingPackage.substring(REMOTE.length());
        if(android.os.Binder.getCallingUid()==Process.myUid()){
            if(PackageManagerAdapter.d2InstalledIdentity(source).uid!=Process.myUid())throw new SecurityException("Observer source UID changed");
            return true;
        }
        String peerPkg=adapter.activity.D2OperationPermission.authenticatedPackage();
        if(peerPkg==null||!peerPkg.equals(source))throw new SecurityException("Observer source UID changed");
        var sender=adapter.packagemanager.GmsPackageTrust.currentIdentity(source);
        if(sender.uid!=android.os.Binder.getCallingUid()
                ||!GmsProviderRuntime.isAdmittedCrossUidObserverPeer(sender,GmsM403Runtime.session().identity))
            throw new SecurityException("Observer source UID changed");
        return true;
    }
    public static synchronized void prepare(){
        requireCaller();if(publication!=null)return;
        GmsSameUidProcesses.Record own=GmsSameUidProcesses.own();
        boolean acceptTriadGservices="com.android.vending".equals(own.identity.packageName)
                &&adapter.packagemanager.GmsPackageTrust.signedCore("com.android.vending",own.identity.uid);
        D2ServiceRouter.Target ownTarget=acceptTriadGservices
                ?new D2ServiceRouter.Target(new D2ServiceRouter.App(own.identity.packageName,own.identity.uid),own.key(KIND),own.process,true,null)
                :own.target(KIND);
        try{
            publication=GmsM403Runtime.transport().register(D2HandleTransport.Kind.OBSERVER,ownTarget,(caller,peer,action)->{
                own.requireCurrent();if(!GmsM403Flags.content()||caller.uid!=peer.uid)throw new SecurityException("Observer peer rejected");
                final boolean crossUidPeer=peer.uid!=Process.myUid();
                if(!crossUidPeer){
                    if(PackageManagerAdapter.d2InstalledIdentity(caller.packageName).uid!=peer.uid)throw new SecurityException("Observer source owner changed");
                }else{
                    var sender=adapter.packagemanager.GmsPackageTrust.currentIdentity(caller.packageName);
                    if(sender.uid!=peer.uid||!GmsProviderRuntime.isAdmittedCrossUidObserverPeer(sender,own.identity))
                        throw new SecurityException("Observer peer rejected");
                }
                return new D2HandleTransport.Endpoint<IBinder>(){
                    public IBinder handle(){
                        own.requireCurrent();
                        if(crossUidPeer){
                            var sender=adapter.packagemanager.GmsPackageTrust.currentIdentity(caller.packageName);
                            if(sender.uid!=peer.uid||!GmsProviderRuntime.isAdmittedCrossUidObserverPeer(sender,own.identity))
                                throw new SecurityException("Observer peer revoked");
                        }
                        return ContentServiceAdapter.getInstance().asBinder();
                    }
                    public void close(){} // Local service owns registrations; ending a notification creates no new observer.
                };
            });
        }catch(IOException error){throw new IllegalStateException("Observer endpoint unavailable",error);}
    }
    public static void notifyRemote(Uri[] supplied,IContentObserver observer,boolean wantsSelf,int flags,int user){
        requireCaller();GmsM403Runtime.Session session=GmsM403Runtime.session();
        if(supplied.length>256)throw new IllegalArgumentException("Observer notification limit");
        Uri[] uris=supplied.clone();for(Uri uri:uris)if(uri!=null)requireUri(uri,true);
        java.util.ArrayList<Uri> crossUrisList=new java.util.ArrayList<>();
        if((GservicesProviderPolicy.GMS.equals(session.identity.packageName)||GservicesProviderPolicy.GSF.equals(session.identity.packageName))
                &&adapter.packagemanager.GmsPackageTrust.signedCore(session.identity.packageName,session.identity.uid)){
            for(Uri uri:uris){
                if(uri==null)continue;
                String auth=uri.getAuthority();
                if(!GservicesProviderPolicy.GSERVICES.equals(auth)&&!GservicesProviderPolicy.SETTINGS.equals(auth))continue;
                try{
                    GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.resolve(auth);
                    if(resolved!=null&&resolved.identity.uid==session.identity.uid)crossUrisList.add(uri);
                }catch(RuntimeException ignored){}
            }
        }
        final Uri[] crossUris=crossUrisList.isEmpty()?null:crossUrisList.toArray(new Uri[0]);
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
                if(crossUris!=null){
                    adapter.packagemanager.BmsInstallationIdentity vending=null;
                    try{vending=adapter.packagemanager.GmsPackageTrust.currentIdentity("com.android.vending");}catch(RuntimeException absent){}
                    if(vending!=null&&GmsProviderRuntime.isAdmittedCrossUidObserverPeer(session.identity,vending)){
                        cancellation.check();session.requireCurrent();
                        String vendingKey=KIND+":"+vending.packageName+":"+vending.packageName+":"+vending.installTime+":"+vending.updateTime;
                        D2ServiceRouter.Target vendingTarget=new D2ServiceRouter.Target(new D2ServiceRouter.App(vending.packageName,vending.uid),vendingKey,vending.packageName,true,null);
                        try(D2HandleTransport.Binding<IBinder> binding=GmsM403Runtime.transport().open(new D2ServiceRouter.App(session.identity.packageName,session.identity.uid),D2HandleTransport.Kind.OBSERVER,vendingTarget,KIND)){
                            cancellation.check();
                            adapter.packagemanager.BmsInstallationIdentity currentVending=adapter.packagemanager.GmsPackageTrust.currentIdentity("com.android.vending");
                            vending.requireSame(currentVending);
                            if(!GmsProviderRuntime.isAdmittedCrossUidObserverPeer(session.identity,currentVending))throw new SecurityException("Cross-UID observer target revoked");
                            if(!GmsM403Flags.content()||SystemClock.elapsedRealtime()>=until)throw new IOException("Observer deadline");
                            if(binding==null||!binding.isAlive())throw new IOException("Observer binding not alive");
                            D2ServiceRouter.requireOwner(binding.peer(),vendingTarget);
                            IContentService remote=IContentService.Stub.asInterface(binding.handle());if(remote==null)throw new IOException("Observer service missing");
                            cancellation.check();if(!GmsM403Flags.content()||SystemClock.elapsedRealtime()>=until)throw new IOException("Observer admission expired");
                            remote.notifyChange(crossUris,null,wantsSelf,flags&~android.content.ContentResolver.NOTIFY_SYNC_TO_NETWORK,user,37,REMOTE+session.identity.packageName);queued++;
                        }catch(IOException unobserved){unknown=true;AdapterLog.w("OH_D2Observer","UNKNOWN live cross-UID observer endpoint; no cold start attempted");}
                    }
                }
                AdapterLog.i("OH_D2Observer","queued="+queued+" some_endpoints_unknown="+unknown);
                return unknown?OwnSyncThreads.Outcome.failed(queued,new IOException("Observer endpoints unverified")):OwnSyncThreads.Outcome.completed(queued);
            }
            public void cancel(Thread owned){owned.interrupt();}
        });
    }
}
