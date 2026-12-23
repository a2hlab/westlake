/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2AndroidHandleTransport;
import adapter.activity.D2RemoteServiceBindings;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.GmsProviderDirectory;
import android.app.ContentProviderHolder;
import android.content.IContentProvider;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import java.io.IOException;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** Provider publication/acquisition on the unchanged frozen D2 transport. */
public final class GmsProviderRuntime {
    private GmsProviderRuntime(){}
    private static final class PendingClose {
        D2ProviderClient<IBinder>.Lease lease;
        TrackedBinding binding;
        java.util.concurrent.atomic.AtomicInteger closeFlags;
        String authority;
        boolean closing;
        void assign(D2ProviderClient<IBinder>.Lease l, String a, boolean c, java.util.concurrent.atomic.AtomicInteger f) {
            lease = l; binding = null; closeFlags = f; authority = a; closing = c;
        }
        void assignBinding(TrackedBinding b, String a, boolean c) {
            lease = null; binding = b; closeFlags = b != null ? b.closeFlags : null; authority = a; closing = c;
        }
        boolean hasTarget() { return lease != null || binding != null; }
        Object target() { return lease != null ? (Object) lease : binding; }
        void clear() { lease = null; binding = null; closeFlags = null; authority = null; closing = false; }
    }
    private static final int CLOSE_FLAG_CLEAN = 1;
    private static final int CLOSE_FLAG_FAILED = 2;
    private static final class TrackedBinding implements D2HandleTransport.Binding<IBinder> {
        final java.util.concurrent.atomic.AtomicInteger closeFlags = new java.util.concurrent.atomic.AtomicInteger();
        D2HandleTransport.Binding<IBinder> raw;
        volatile boolean opened;
        volatile Throwable lastCloseError;
        volatile IBinder cachedHandle;
        @Override public IBinder handle() {
            RefState refState = REF_STATE.get();
            if (refState != null && refState.deferredErr != null && cachedHandle != null) {
                return cachedHandle;
            }
            IBinder h = raw.handle();
            if (h != null) cachedHandle = h;
            return h;
        }
        @Override public D2ServiceRouter.Peer peer() { return raw.peer(); }
        @Override public boolean isAlive() {
            RefState refState = REF_STATE.get();
            if (refState != null) {
                try {
                    return raw.isAlive();
                } catch (RuntimeException | Error probeErr) {
                    // R8: transient isAlive() probe error rejects ref without closing healthy shared binding.
                    refState.deferredErr = probeErr;
                    return true;
                }
            }
            return raw.isAlive();
        }
        @Override public void close() {
            try {
                raw.close();
                lastCloseError = null;
                closeFlags.set(CLOSE_FLAG_CLEAN);
            } catch (RuntimeException | Error err) {
                lastCloseError = err;
                closeFlags.set(CLOSE_FLAG_FAILED);
                throw err;
            }
        }
    }
    private static final class RefState {
        static final class RouteDisabledException extends SecurityException {
            RouteDisabledException() { super("Provider route disabled"); }
        }
        boolean rejectedByOff;
        Throwable deferredErr;
    }
    private static final int MAX_CONNECTIONS = 128;
    private static final Map<String,D2HandleTransport.Registration> publications=new ConcurrentHashMap<>();
    private static final Map<IBinder,Connection> connections=new IdentityHashMap<>();
    private static final Map<String,Connection> byAuthority=new java.util.HashMap<>();
    private static final PendingClose[] pendingCloses=new PendingClose[MAX_CONNECTIONS];
    static { for(int i=0;i<MAX_CONNECTIONS;i++)pendingCloses[i]=new PendingClose(); }
    private static int pendingCloseCount;
    private static final String[] inFlightColdAuthorities=new String[MAX_CONNECTIONS];
    private static int inFlightColdOpens;
    private static final ThreadLocal<Boolean> REUSING_HANDLE=new ThreadLocal<>();
    private static final ThreadLocal<RefState> REF_STATE=new ThreadLocal<>();
    private static D2ServiceRouter.Target target(GmsProviderDirectory.Resolved r,String authority){
        return new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),authority,D2ServiceRouter.hostProcess(true,r.identity.packageName,r.info.processName),r.info.exported,null);
    }
    private static boolean isUnprotectedProvider(android.content.pm.ProviderInfo info) {
        return info != null && !info.forceUriPermissions
                && (info.readPermission == null || info.readPermission.isEmpty())
                && (info.writePermission == null || info.writePermission.isEmpty())
                && (info.pathPermissions == null || info.pathPermissions.length == 0);
    }
    private static final String VENDING_PACKAGE = "com.android.vending";
    private static final String GMS_PACKAGE = "com.google.android.gms";
    private static final String GSF_PACKAGE = "com.google.android.gsf";
    private static final String GSERVICES_AUTHORITY = "com.google.android.gsf.gservices";
    private static final String GOOGLE_SETTINGS_AUTHORITY = "com.google.settings";
    private static final String PERM_READ_GSERVICES = "com.google.android.providers.gsf.permission.READ_GSERVICES";
    private static final String PERM_WRITE_GSERVICES = "com.google.android.providers.gsf.permission.WRITE_GSERVICES";
    private static final String PERM_WRITE_GSETTINGS = "com.google.android.providers.settings.permission.WRITE_GSETTINGS";

    private static boolean isGservicesOwnerPackage(String packageName) {
        return GMS_PACKAGE.equals(packageName) || GSF_PACKAGE.equals(packageName);
    }

    /**
     * Narrow, fail-closed admission for cryptographically pinned Google Play Store
     * ({@code com.android.vending}) accessing official GMS/GSF's {@code GservicesProvider}
     * ({@code com.google.android.gsf.gservices}) across UIDs.
     *
     * <p>Official GMS/GSF declare {@code readPermission=READ_GSERVICES} and
     * {@code writePermission=WRITE_GSERVICES}, and official Play Store both requests those
     * permissions and shares Google's APK v3 signing lineage ({@code CertCapabilities.PERMISSION}).
     * RPC-time permission enforcement inside GMS still independently verifies the caller's signed
     * manifest, defining package(s), and APK v3 lineage via {@code D2PeerIdentity}. Any other
     * authority, caller, spoofed signer, {@code forceUriPermissions}, {@code pathPermissions}, or
     * unexpected permission name stays denied by {@link #requireObserverAccess(ProviderInfo, boolean)}.
     */
    static boolean isAdmittedTriadGservicesProvider(String authority,
            adapter.packagemanager.BmsInstallationIdentity caller,
            GmsProviderDirectory.Resolved resolved) {
        return isAdmittedTriadGservicesProvider(authority, caller, resolved, false);
    }

    private static boolean isAdmittedTriadGoogleSettingsProvider(
            adapter.packagemanager.BmsInstallationIdentity caller,
            GmsProviderDirectory.Resolved resolved,
            boolean trustAlreadyVerified) {
        if (!VENDING_PACKAGE.equals(caller.packageName)
                || !isGservicesOwnerPackage(resolved.identity.packageName)
                || !resolved.identity.packageName.equals(resolved.info.packageName)
                || caller.uid == resolved.identity.uid) {
            return false;
        }
        android.content.pm.ProviderInfo info = resolved.info;
        if (!info.exported || info.forceUriPermissions
                || (info.pathPermissions != null && info.pathPermissions.length != 0)) {
            return false;
        }
        // Reads of com.google.settings (/partner client_id, etc.) are unprotected (readPermission == null);
        // writes remain strictly fail-closed at RPC time via D2PeerIdentity (WRITE_GSETTINGS is not granted).
        if (info.readPermission != null && !info.readPermission.isEmpty()) {
            return false;
        }
        if (info.writePermission != null && !info.writePermission.isEmpty()
                && !PERM_WRITE_GSETTINGS.equals(info.writePermission)) {
            return false;
        }
        return trustAlreadyVerified || adapter.packagemanager.GmsPackageTrust.provider(caller, resolved.identity, info.exported);
    }

    private static boolean isAdmittedTriadGservicesProvider(String authority,
            adapter.packagemanager.BmsInstallationIdentity caller,
            GmsProviderDirectory.Resolved resolved,
            boolean trustAlreadyVerified) {
        if (caller == null || resolved == null || resolved.identity == null || resolved.info == null) {
            return false;
        }
        if (GOOGLE_SETTINGS_AUTHORITY.equals(authority)) {
            return isAdmittedTriadGoogleSettingsProvider(caller, resolved, trustAlreadyVerified);
        }
        if (!GSERVICES_AUTHORITY.equals(authority)
                || !VENDING_PACKAGE.equals(caller.packageName)
                || !isGservicesOwnerPackage(resolved.identity.packageName)
                || !resolved.identity.packageName.equals(resolved.info.packageName)
                || caller.uid == resolved.identity.uid) {
            return false;
        }
        android.content.pm.ProviderInfo info = resolved.info;
        if (!info.exported || info.forceUriPermissions
                || (info.pathPermissions != null && info.pathPermissions.length != 0)) {
            return false;
        }
        if (info.readPermission != null && !info.readPermission.isEmpty()
                && !PERM_READ_GSERVICES.equals(info.readPermission)) {
            return false;
        }
        if (info.writePermission != null && !info.writePermission.isEmpty()
                && !PERM_WRITE_GSERVICES.equals(info.writePermission)) {
            return false;
        }
        return trustAlreadyVerified || adapter.packagemanager.GmsPackageTrust.provider(caller, resolved.identity, info.exported);
    }

    /**
     * Narrow, fail-closed admission for cryptographically pinned Play Store observing official
     * GMS/GSF {@code com.google.android.gsf.gservices} ({@code READ_GSERVICES}) or
     * {@code com.google.settings} (unprotected read), and for live owner-emitted change delivery
     * back to Play Store over {@code Kind.OBSERVER}.
     */
    public static boolean isAdmittedCrossUidGservicesObserver(String authority,
            adapter.packagemanager.BmsInstallationIdentity observerPkg,
            GmsProviderDirectory.Resolved owner) {
        if (observerPkg == null || owner == null || owner.identity == null || owner.info == null) {
            return false;
        }
        if (!VENDING_PACKAGE.equals(observerPkg.packageName)
                || !isGservicesOwnerPackage(owner.identity.packageName)
                || !owner.identity.packageName.equals(owner.info.packageName)
                || observerPkg.uid == owner.identity.uid) {
            return false;
        }
        android.content.pm.ProviderInfo info = owner.info;
        if (!info.exported || info.forceUriPermissions
                || (info.pathPermissions != null && info.pathPermissions.length != 0)) {
            return false;
        }
        if (GSERVICES_AUTHORITY.equals(authority)) {
            if (info.readPermission != null && !info.readPermission.isEmpty()
                    && !PERM_READ_GSERVICES.equals(info.readPermission)) {
                return false;
            }
        } else if (GOOGLE_SETTINGS_AUTHORITY.equals(authority)) {
            if (info.readPermission != null && !info.readPermission.isEmpty()) {
                return false;
            }
        } else {
            return false;
        }
        return adapter.packagemanager.GmsPackageTrust.provider(observerPkg, owner.identity, info.exported);
    }

    /**
     * Strictly asymmetric cross-UID observer peer check: only cryptographically pinned GMS/GSF
     * may open pinned Play Store's {@code Kind.OBSERVER} endpoint for live change delivery.
     */
    public static boolean isAdmittedCrossUidObserverPeer(
            adapter.packagemanager.BmsInstallationIdentity sender,
            adapter.packagemanager.BmsInstallationIdentity receiver) {
        if (sender == null || receiver == null || sender.uid == receiver.uid) return false;
        if (!isGservicesOwnerPackage(sender.packageName)
                || !VENDING_PACKAGE.equals(receiver.packageName)) {
            return false;
        }
        return adapter.packagemanager.GmsPackageTrust.provider(sender, receiver, true);
    }

    private static boolean crossUidProviderTrusted(String authority,
            adapter.packagemanager.BmsInstallationIdentity caller,
            GmsProviderDirectory.Resolved resolved) {
        if (adapter.packagemanager.GmsPackageTrust.publicGmsChimeraProvider(
                authority, caller, resolved.identity, resolved.info.packageName,
                resolved.info.exported, isUnprotectedProvider(resolved.info), false)) {
            return true;
        }
        return adapter.packagemanager.GmsPackageTrust.provider(
                caller, resolved.identity, resolved.info.exported);
    }
    public static void requireLocalEnabled(android.content.pm.ProviderInfo info) {
        GmsM403Runtime.Session session=GmsM403Runtime.session();session.requireCurrent();
        if(info==null||!session.identity.packageName.equals(info.packageName)
                ||!adapter.packagemanager.PackageManagerAdapter.gmsInstallationEnabled(info.packageName)
                ||!adapter.packagemanager.AndroidPackageResolver.isEnabledNow(info))throw new SecurityException("Local provider disabled/unverified");
    }
    public static synchronized void publish(String authority,ContentProviderHolder holder){
        if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
        GmsM403Runtime.markProvidersUsed();
        GmsM403Runtime.Session session;
        try {
            session = GmsM403Runtime.session();
        } catch (IllegalStateException unavailable) {
            throw new SecurityException("Provider publication owner evidence unavailable", unavailable);
        }
        if(holder.info==null||holder.provider==null||holder.info.applicationInfo==null
                ||!session.identity.packageName.equals(holder.info.packageName)||holder.info.applicationInfo.uid!=Process.myUid()
                ||(!session.process.equals(holder.info.processName)&&!session.process.equals(D2ServiceRouter.hostProcess(true,holder.info.packageName,holder.info.processName))))throw new SecurityException("Provider publication owner mismatch");
        GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.requireResolved(authority);
        if(!resolved.info.name.equals(holder.info.name)||!resolved.identity.equals(session.identity))throw new SecurityException("Provider not current enabled declaration");
        D2HandleTransport.Registration previous=publications.get(authority);
        if(previous!=null){previous.close();publications.remove(authority,previous);}
        final java.util.concurrent.atomic.AtomicBoolean publicationReady=new java.util.concurrent.atomic.AtomicBoolean();
        final java.util.concurrent.CountDownLatch publicationDone=new java.util.concurrent.CountDownLatch(1);
        try {
            final Object listenerIdentity=D2RemoteServiceBindings.startAndGetListenerIdentity(android.app.ActivityThread.currentApplication(),session.process);
            if(listenerIdentity==null)throw new IOException("D2 listener unavailable before provider registration");
            D2HandleTransport.Registration registration=D2AndroidHandleTransport.register(GmsM403Runtime.transport(),D2HandleTransport.Kind.PROVIDER,target(resolved,authority),(caller,peer,action)->{
                try{
                    if(!publicationDone.await(500,java.util.concurrent.TimeUnit.MILLISECONDS))throw new IOException("D2 provider publication pending");
                }catch(InterruptedException interrupted){Thread.currentThread().interrupt();throw new IOException("D2 provider publication interrupted",interrupted);}
                if(!publicationReady.get())throw new IOException("D2 provider publication pending");
                session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();
                if(!authority.equals(action)||caller.uid!=peer.uid)throw new SecurityException("Provider request owner/action mismatch");
                adapter.packagemanager.BmsInstallationIdentity requester=peer.uid==session.identity.uid?session.identity:adapter.packagemanager.GmsPackageTrust.currentIdentity(caller.packageName);
                if(requester.uid!=peer.uid)throw new SecurityException("Provider peer installation UID changed");
                boolean gservicesAdmitted = peer.uid != session.identity.uid
                        && isAdmittedTriadGservicesProvider(authority, requester, resolved);
                if (!gservicesAdmitted) {
                if(peer.uid!=session.identity.uid){requireObserverAccess(resolved.info,false);requireObserverAccess(resolved.info,true);}
                }
                if(!gservicesAdmitted)
                if(peer.uid==session.identity.uid||!adapter.packagemanager.GmsPackageTrust.publicGmsChimeraProvider(authority,requester,resolved.identity,resolved.info.packageName,resolved.info.exported,true,true))
                if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(
                        requester,resolved.identity,resolved.info.exported))throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
                return new D2HandleTransport.Endpoint<IBinder>(){
                    public IBinder handle(){session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();if(gservicesAdmitted&&!isAdmittedTriadGservicesProvider(authority,requester,resolved))throw new SecurityException("Provider caller revoked");if(!gservicesAdmitted)if(peer.uid==session.identity.uid||!adapter.packagemanager.GmsPackageTrust.publicGmsChimeraProvider(authority,requester,resolved.identity,resolved.info.packageName,resolved.info.exported,true,true))if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(requester,resolved.identity,resolved.info.exported))throw new SecurityException("Provider caller revoked");return holder.provider.asBinder();}
                    public void validate(){
                        if (peer.uid != session.identity.uid) resolved.requireEnabledCurrent();
                    }
                    public void close(){} // No separate provider instance is created; publication owns its lifetime.
                };
            },listenerIdentity);
            boolean committed=false;
            try {
                synchronized(D2RemoteServiceBindings.class){
                    if(!D2RemoteServiceBindings.isCurrentListener(listenerIdentity))throw new IOException("D2 listener retired before provider commit");
                    publications.put(authority,registration);
                    publicationReady.set(true);
                    committed=true;
                }
            }finally{
                if(!committed)registration.close();
            }
        }catch(IOException error){throw new IllegalStateException("D2 provider publication failed",error);}
        finally{publicationDone.countDown();}
    }
    public static synchronized void unpublish(String authority){
        D2HandleTransport.Registration old=publications.get(authority);
        if(old!=null){old.close();publications.remove(authority,old);}
    }
    private static boolean isContentEnabled() {
        return adapter.core.GmsM403Flags.content();
    }
    private static final class Connection {
        final String authority;
        final IBinder token;
        final String leaseIdentity;
        final D2ProviderClient<IBinder>.Lease lease;
        final java.util.concurrent.atomic.AtomicInteger closeFlags;
        final Runnable recheckCurrent;
        final java.util.function.BooleanSupplier isAliveProbe;
        int stable,unstable;
        int activeHandleChecks;
        int activeReuses;
        int refCommitWaiters;
        int handleCommitWaiters;
        int ownerCloseWaiters;
        long reuseSeq;
        boolean retiring;
        boolean crossGenRetiring;
        boolean leaseClosed;
        boolean closeUncertain;
        boolean retryingClose;
        // #626 Part2: external (getContentProviderExternal) holders of this shared lease; each entry owns
        // exactly one stable reference and is released by removeExternal(). Guarded by connections.
        java.util.ArrayList<ExternalLease> externals;
        Connection(String authority,IBinder token,String leaseIdentity,D2ProviderClient<IBinder>.Lease lease,boolean stable){
            this(authority,token,leaseIdentity,lease,stable,null,null,null);
        }
        Connection(String authority,IBinder token,String leaseIdentity,D2ProviderClient<IBinder>.Lease lease,boolean stable,java.util.concurrent.atomic.AtomicInteger closeFlags,Runnable recheckCurrent,java.util.function.BooleanSupplier isAliveProbe){
            this.authority=authority;this.token=token;this.leaseIdentity=leaseIdentity;this.lease=lease;this.closeFlags=closeFlags;this.recheckCurrent=recheckCurrent;this.isAliveProbe=isAliveProbe;
            this.stable=stable?1:0;this.unstable=stable?0:1;
        }
    }
    record ExternalLease(String authority, IBinder token, int uid, int pid) {
        boolean matches(ExternalLease other) {
            return java.util.Objects.equals(authority, other.authority) && token == other.token
                    && uid == other.uid && pid == other.pid;
        }
    }
    static ExternalLease externalLease(String authority, IBinder token) {
        return new ExternalLease(authority, token, Binder.getCallingUid(), Binder.getCallingPid());
    }
    public static void requireUser(int user) {
        if (!allowsUser(user, GmsM403Runtime.session().user))
            throw new SecurityException("Cross-user provider backend unverified");
    }
    private static boolean allowsUser(int user, int own) {
        return user == 0 || user == own || user == android.os.UserHandle.USER_CURRENT
                || user == android.os.UserHandle.USER_CURRENT_OR_SELF;
    }
    private static void closeClaimedRetiring(Connection retire) {
        try {
            retire.lease.close();
        } catch (RuntimeException | Error err) {
            synchronized (connections) {
                retire.closeUncertain = true;
                retire.retryingClose = false;
                connections.notifyAll();
            }
            throw err;
        }
        synchronized (connections) {
            retire.retryingClose = false;
            retire.closeUncertain = false;
            connections.remove(retire.token, retire);
            connections.notifyAll();
        }
    }
    private static void markRefClosingLocked(Connection c) {
        byAuthority.remove(c.authority, c);
        c.leaseClosed = true;
    }
    private static void closeRefLeaseAndMark(IBinder token, Connection c, Throwable primary) {
        synchronized (connections) {
            if (connections.get(token) == c) {
                markRefClosingLocked(c);
            }
        }
        boolean uncertain = false;
        try {
            c.lease.close();
        } catch (RuntimeException | Error cleanup) {
            uncertain = true;
            if (primary != null && cleanup != primary) {
                try { primary.addSuppressed(cleanup); } catch (Throwable ignored) {}
            }
        }
        synchronized (connections) {
            if (connections.get(token) == c) {
                byAuthority.remove(c.authority, c);
                c.leaseClosed = true;
                if (uncertain) c.closeUncertain = true;
            }
            connections.notifyAll();
        }
    }
    private static void closeIfSoleHolderOff(IBinder token, Connection c, int expectedRefCommitWaiters, SecurityException offErr) {
        boolean shouldClose;
        synchronized (connections) {
            shouldClose = connections.get(token) == c && !c.retiring && !c.leaseClosed
                    && !c.closeUncertain && !c.retryingClose
                    && (c.stable + c.unstable == 1) && c.activeReuses == 0
                    && c.activeHandleChecks == 1 && c.refCommitWaiters == expectedRefCommitWaiters;
            if (shouldClose) markRefClosingLocked(c);
        }
        if (shouldClose) closeRefLeaseAndMark(token, c, offErr);
    }
    private static boolean isLeaseCurrent(
            GmsM403Runtime.Session session,
            GmsProviderDirectory.Resolved resolved,
            D2ProviderClient.Resolved provider) {
        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {
            return provider.installation.equals(resolved.identity.leaseIdentity());
        }
        RefState refState = REF_STATE.get();
        if (refState != null) {
            if (!isContentEnabled()) {
                refState.rejectedByOff = true;
                return true;
            }
            try {
                session.requireCurrent();
                if (!isContentEnabled()) {
                    refState.rejectedByOff = true;
                    return true;
                }
                resolved.requireEnabledCurrent();
            } catch (SecurityException revoked) {
                if (!isContentEnabled()) {
                    refState.rejectedByOff = true;
                    return true;
                }
                throw revoked;
            } catch (Throwable transientOrOff) {
                if (!isContentEnabled()
                        || (transientOrOff instanceof IllegalStateException
                            && "M4-03 disabled".equals(transientOrOff.getMessage()))) {
                    refState.rejectedByOff = true;
                    return true;
                }
                // R8: transient BMS IllegalStateException or Error rejects ref without closing healthy binding.
                refState.deferredErr = transientOrOff;
                return true;
            }
            if (!isContentEnabled()) {
                refState.rejectedByOff = true;
                return true;
            }
            return provider.installation.equals(resolved.identity.leaseIdentity());
        }
        session.requireCurrent();
        if (!adapter.core.GmsM403Flags.content()) {
            throw new SecurityException("Provider route disabled");
        }
        resolved.requireEnabledCurrent();
        return provider.installation.equals(resolved.identity.leaseIdentity());
    }
    private static void evictIfSameConnectionAndSeq(String authority, Connection expected, long expectedSeq) {
        if (expected == null) return;
        Connection retire = null;
        synchronized(connections){
            if(adapter.core.GmsM403Flags.content()){
                Connection cached=byAuthority.get(authority);
                if(cached==expected&&cached.reuseSeq==expectedSeq&&connections.get(cached.token)==cached
                        &&cached.activeHandleChecks==0&&cached.activeReuses==0&&cached.refCommitWaiters==0
                        &&!cached.retiring&&!cached.leaseClosed
                        &&!cached.retryingClose){
                    byAuthority.remove(cached.authority,cached);
                    cached.retiring=true;
                    cached.retryingClose=true;
                    retire=cached;
                }
            }
        }
        if(retire!=null)closeClaimedRetiring(retire);
    }
    private static void evictIfSameConnectionAndIdentityAndSeq(String authority, Connection expected, String identity, long expectedSeq) {
        if (expected == null) return;
        Connection retire = null;
        synchronized(connections){
            if(adapter.core.GmsM403Flags.content()){
                Connection cached=byAuthority.get(authority);
                if(cached==expected&&cached.reuseSeq==expectedSeq&&identity.equals(cached.leaseIdentity)
                        &&connections.get(cached.token)==cached&&cached.activeHandleChecks==0
                        &&cached.activeReuses==0&&cached.refCommitWaiters==0
                        &&!cached.retiring&&!cached.leaseClosed&&!cached.retryingClose){
                    byAuthority.remove(cached.authority,cached);
                    cached.retiring=true;
                    cached.retryingClose=true;
                    retire=cached;
                }
            }
        }
        if(retire!=null)closeClaimedRetiring(retire);
    }
    private static int retireConnectionIfOnAndSeq(Connection target, long expectedSeq,
            String authority, GmsProviderDirectory.Resolved resolved, String expectedIdentity) {
        Connection retire = null;
        boolean holdingGate = false;
        try {
            boolean waited = false;
            synchronized(connections){
                if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                if(connections.get(target.token)==target&&byAuthority.get(target.authority)==target
                        &&!target.retiring&&!target.leaseClosed&&!target.retryingClose){
                    if(target.reuseSeq!=expectedSeq
                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){
                        target.handleCommitWaiters++;
                        holdingGate=true;
                        waited=true;
                        while(connections.get(target.token)==target&&byAuthority.get(target.authority)==target
                                &&!target.retiring&&!target.leaseClosed&&!target.retryingClose
                                &&(target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0)){
                            if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                            try{connections.wait();}
                            catch(InterruptedException ie){
                                Thread.currentThread().interrupt();
                                throw new IllegalStateException("Provider cleanup interrupted",ie);
                            }
                        }
                    }else{
                        byAuthority.remove(target.authority,target);
                        target.retiring=true;
                        target.crossGenRetiring=true;
                        target.retryingClose=true;
                        retire=target;
                    }
                }
            }
            if(waited){
                try{
                    requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);
                }catch(IllegalStateException unverified){
                    if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                    return -1;
                }
                synchronized(connections){
                    if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                    if(connections.get(target.token)==target&&byAuthority.get(target.authority)==target
                            &&!target.retiring&&!target.leaseClosed&&!target.retryingClose){
                        if(target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0)return 0;
                        byAuthority.remove(target.authority,target);
                        target.retiring=true;
                        target.crossGenRetiring=true;
                        target.retryingClose=true;
                        retire=target;
                    }
                }
            }
        } finally {
            if(holdingGate){
                synchronized(connections){
                    target.handleCommitWaiters--;
                    connections.notifyAll();
                }
            }
        }
        if(retire!=null)closeClaimedRetiring(retire);
        return 1;
    }
    private static boolean hasReclaimableRetiringLocked(String skipAuthority) {
        for (Connection c : connections.values()) {
            if (c.retiring && !c.retryingClose && c.ownerCloseWaiters == 0 && c.activeHandleChecks == 0
                    && (skipAuthority == null || !skipAuthority.equals(c.authority))) {
                return true;
            }
        }
        return false;
    }
    private static void drainRetiringClosesIfOn(String skipAuthority) {
        java.util.List<Connection> claimed = null;
        synchronized (connections) {
            if (!adapter.core.GmsM403Flags.content()) return;
            boolean removedClean = false;
            java.util.Iterator<java.util.Map.Entry<IBinder, Connection>> it = connections.entrySet().iterator();
            while (it.hasNext()) {
                Connection c = it.next().getValue();
                if (c.retiring && !c.retryingClose && c.ownerCloseWaiters == 0 && c.activeHandleChecks == 0
                        && (skipAuthority == null || !skipAuthority.equals(c.authority))) {
                    if (c.leaseClosed && !c.closeUncertain) {
                        byAuthority.remove(c.authority, c);
                        it.remove();
                        removedClean = true;
                    } else {
                        if (claimed == null) claimed = new java.util.ArrayList<>();
                        claimed.add(c);
                    }
                }
            }
            if (claimed != null) {
                for (int i = 0; i < claimed.size(); i++) {
                    Connection c = claimed.get(i);
                    byAuthority.remove(c.authority, c);
                    c.retryingClose = true;
                }
            }
            if (removedClean) connections.notifyAll();
        }
        if (claimed == null) return;
        int nextUnstarted = 0;
        try {
            for (int idx = 0; idx < claimed.size(); idx++) {
                Connection target = claimed.get(idx);
                nextUnstarted = idx + 1;
                try {
                    closeClaimedRetiring(target);
                } catch (RuntimeException transientErr) {
                    // Recoverable close failure stays closeUncertain for future retry.
                }
            }
        } finally {
            if (nextUnstarted < claimed.size()) {
                synchronized (connections) {
                    for (int j = nextUnstarted; j < claimed.size(); j++) {
                        claimed.get(j).retryingClose = false;
                    }
                    connections.notifyAll();
                }
            }
        }
    }
    private static boolean retryStuckCloseIfOn(Connection target) {
        boolean doRetire = false;
        boolean doRetryClose = false;
        boolean removedClean = false;
        synchronized(connections){
            if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
            if(connections.get(target.token)==target){
                if(target.retiring){
                    if(!target.retryingClose&&target.ownerCloseWaiters==0&&target.activeHandleChecks==0){
                        if(target.leaseClosed&&!target.closeUncertain){
                            byAuthority.remove(target.authority,target);
                            connections.remove(target.token,target);
                            connections.notifyAll();
                            removedClean=true;
                        }else{
                            byAuthority.remove(target.authority,target);
                            target.retryingClose=true;
                            doRetire=true;
                        }
                    }
                }else if(target.closeUncertain&&!target.retryingClose&&target.ownerCloseWaiters==0&&target.activeHandleChecks==0){
                    byAuthority.remove(target.authority,target);
                    target.retryingClose=true;
                    doRetryClose=true;
                }
            }
        }
        if(doRetire){
            closeClaimedRetiring(target);
            return true;
        }else if(doRetryClose){
            try{
                target.lease.close();
                synchronized(connections){
                    target.retryingClose=false;
                    target.closeUncertain=false;
                    connections.remove(target.token,target);
                    connections.notifyAll();
                }
            }catch(RuntimeException | Error err){
                synchronized(connections){
                    target.retryingClose=false;
                    connections.notifyAll();
                }
                throw err;
            }
            return true;
        }
        return removedClean;
    }
    private static Connection findRetiring(String authority) {
        for (Connection c : connections.values()) {
            if ((c.retiring || c.closeUncertain) && authority.equals(c.authority)) return c;
        }
        return null;
    }
    private static boolean hasClosingHandleCheck(String authority) {
        for (Connection c : connections.values()) {
            if ((c.leaseClosed || c.retiring) && c.activeHandleChecks > 0 && authority.equals(c.authority)) return true;
        }
        return false;
    }
    private static boolean hasInFlightClose(String authority) {
        for (Connection c : connections.values()) {
            if ((c.retryingClose || c.ownerCloseWaiters > 0) && authority.equals(c.authority)) return true;
        }
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            PendingClose p = pendingCloses[i];
            if (p.closing && authority.equals(p.authority)) return true;
        }
        return false;
    }
    private static boolean isCloseUncertain(Throwable err) {
        if (err == null) return false;
        if (err instanceof Error) return true;
        try {
            if (err.getSuppressed().length > 0) return true;
            Throwable cause = err.getCause();
            return cause != null && cause.getSuppressed().length > 0;
        } catch (Throwable oom) {
            return true;
        }
    }
    private static boolean isHandleCloseUncertain(java.util.concurrent.atomic.AtomicInteger flags, Throwable err) {
        if (flags == null) return isCloseUncertain(err);
        int f = flags.get();
        if ((f & CLOSE_FLAG_FAILED) != 0) return true;
        if ((f & CLOSE_FLAG_CLEAN) != 0) return false;
        return true;
    }
    private static boolean hasInFlightColdOpen(String authority) {
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            if (authority.equals(inFlightColdAuthorities[i])) return true;
        }
        return false;
    }
    private static int reserveColdOpenLocked(String authority) {
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            if (inFlightColdAuthorities[i] == null) {
                inFlightColdAuthorities[i] = authority;
                inFlightColdOpens++;
                return i;
            }
        }
        throw new IllegalStateException("Provider connection limit");
    }
    private static void releaseColdOpenLocked(int slot) {
        if (slot >= 0 && inFlightColdAuthorities[slot] != null) {
            inFlightColdAuthorities[slot] = null;
            inFlightColdOpens--;
            connections.notifyAll();
        }
    }
    private static boolean hasPendingClose(String authority) {
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            PendingClose p = pendingCloses[i];
            if (p.authority != null && authority.equals(p.authority)) return true;
        }
        return false;
    }
    /** Lock-held zero-allocation insert into pre-allocated 128-slot table (caller already reserved 1 slot via inFlightColdOpens). */
    private static void parkPendingCloseLocked(D2ProviderClient<IBinder>.Lease lease, String authority, boolean closing,
            java.util.concurrent.atomic.AtomicInteger closeFlags) {
        if (lease != null) {
            for (int i = 0; i < MAX_CONNECTIONS; i++) {
                if (pendingCloses[i].lease == lease) {
                    pendingCloses[i].closing = closing;
                    if (closeFlags != null) pendingCloses[i].closeFlags = closeFlags;
                    return;
                }
            }
        }
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            if (pendingCloses[i].authority == null) {
                pendingCloses[i].assign(lease, authority, closing, closeFlags);
                pendingCloseCount++;
                return;
            }
        }
        throw new IllegalStateException("Pending close table exhausted");
    }
    private static void parkPendingBindingLocked(TrackedBinding binding, String authority) {
        for (int i = 0; i < MAX_CONNECTIONS; i++) {
            if (pendingCloses[i].authority == null) {
                pendingCloses[i].assignBinding(binding, authority, false);
                pendingCloseCount++;
                return;
            }
        }
        throw new IllegalStateException("Pending close table exhausted");
    }
    private static void releasePendingCloseClaim(Object target) {
        synchronized(connections){
            for(int i=0;i<MAX_CONNECTIONS;i++){
                if(pendingCloses[i].target()==target){pendingCloses[i].closing=false;connections.notifyAll();return;}
            }
        }
    }
    private static Error firstSuppressedError(Throwable err) {
        if (err == null) return null;
        try {
            for (Throwable s : err.getSuppressed()) if (s instanceof Error) return (Error) s;
            Throwable cause = err.getCause();
            if (cause != null) {
                for (Throwable s : cause.getSuppressed()) if (s instanceof Error) return (Error) s;
                if (cause instanceof Error) return (Error) cause;
            }
            return null;
        } catch (Error oom) {
            return oom;
        }
    }
    private static RuntimeException firstSuppressedRuntime(Throwable err) {
        if (err == null) return null;
        try {
            for (Throwable s : err.getSuppressed()) if (s instanceof RuntimeException) return (RuntimeException) s;
            Throwable cause = err.getCause();
            if (cause != null) {
                for (Throwable s : cause.getSuppressed()) if (s instanceof RuntimeException) return (RuntimeException) s;
            }
            return null;
        } catch (Throwable oom) {
            return null;
        }
    }
    private static void untrackPendingClose(Object target) {
        synchronized(connections){
            for(int i=0;i<MAX_CONNECTIONS;i++){
                if(pendingCloses[i].target()==target){pendingCloses[i].clear();pendingCloseCount--;connections.notifyAll();return;}
            }
        }
    }
    private static String leaseOwnerKey(GmsProviderDirectory.Resolved r) {
        return r.identity.leaseIdentity() + "\0" + r.info.name + "\0" + r.info.processName + "\0" + r.info.exported;
    }
    private static boolean isUnrelatedCatalogueDrift(SecurityException err) {
        String msg = err.getMessage();
        return "Catalogue membership changed".equals(msg)
                || "Catalogue membership/enable changed".equals(msg);
    }
    /** R2: Retry catalogue snapshot at most once on unrelated package membership drift; never evict/close a healthy binding on drift. */
    private static GmsProviderDirectory.Resolved resolveAuthorityRetrySnapshot(String authority) {
        try {
            return GmsProviderDirectory.resolve(authority);
        } catch (SecurityException drift) {
            if (!isUnrelatedCatalogueDrift(drift)) throw drift;
            return GmsProviderDirectory.resolve(authority);
        }
    }
    /** Revalidates package identity/enabled state then authoritative directory ownership/component/collision off-lock (BMS IPC must not hold connections monitor, matching main cold-start). */
    private static void requireAuthorityOwnerCurrent(String authority, GmsProviderDirectory.Resolved resolved, String expectedIdentity) {
        resolved.requireEnabledCurrent();
        GmsProviderDirectory.Resolved currentOwner = resolveAuthorityRetrySnapshot(authority);
        if (currentOwner == null || !currentOwner.enabled
                || !expectedIdentity.equals(leaseOwnerKey(currentOwner))) {
            throw new SecurityException("Provider authority owner changed");
        }
    }
    static int drainPendingCloses() {
        int[] closedCount = new int[1];
        drainPendingClosesFor(null, 0, closedCount, null);
        return closedCount[0];
    }
    /** Claims non-closing pending leases/bindings exclusively under lock, closes each once off-lock; mode: 0=all, 1=onlyAuthority, 2=excludeAuthority; returns true iff at least one close for authority failed during this drain. */
    private static boolean drainPendingClosesFor(String authority, int mode) {
        return drainPendingClosesFor(authority, mode, null, null);
    }
    private static boolean drainPendingClosesFor(String authority, int mode, int[] closedCount, boolean[] claimedForAuthority) {
        java.util.List<Object> claimed=null;
        java.util.List<Boolean> claimedMatches=null;
        synchronized(connections){
            if(pendingCloseCount==0)return false;
            for(int i=0;i<MAX_CONNECTIONS;i++){
                PendingClose p=pendingCloses[i];
                if(!p.hasTarget())continue;
                boolean matches=authority!=null&&authority.equals(p.authority);
                if(mode==1&&!matches)continue;
                if(mode==2&&matches)continue;
                if(!p.closing){
                    if(claimed==null){claimed=new java.util.ArrayList<>();claimedMatches=new java.util.ArrayList<>();}
                    claimed.add(p.target());
                    claimedMatches.add(matches);
                    if(matches&&claimedForAuthority!=null)claimedForAuthority[0]=true;
                }
            }
            if(claimed!=null){
                for(int i=0;i<claimed.size();i++){
                    Object t=claimed.get(i);
                    for(int k=0;k<MAX_CONNECTIONS;k++){
                        if(pendingCloses[k].target()==t){pendingCloses[k].closing=true;break;}
                    }
                }
            }
        }
        if(claimed==null)return false;
        boolean failedForAuthority=false;
        int nextUnstarted=0;
        try{
            for(int idx=0;idx<claimed.size();idx++){
                Object target=claimed.get(idx);
                nextUnstarted=idx+1;
                try{
                    if(target instanceof TrackedBinding)((TrackedBinding)target).close();
                    else ((D2ProviderClient<?>.Lease)target).close();
                    untrackPendingClose(target);
                    if(closedCount!=null)closedCount[0]++;
                }catch(RuntimeException | Error stillUnknown){
                    releasePendingCloseClaim(target);
                    if(stillUnknown instanceof Error)throw (Error)stillUnknown;
                    if(claimedMatches.get(idx))failedForAuthority=true;
                }
            }
        }finally{
            if(nextUnstarted<claimed.size()){
                synchronized(connections){
                    for(int j=nextUnstarted;j<claimed.size();j++){
                        Object t=claimed.get(j);
                        for(int k=0;k<MAX_CONNECTIONS;k++){
                            if(pendingCloses[k].target()==t){pendingCloses[k].closing=false;break;}
                        }
                    }
                    connections.notifyAll();
                }
            }
        }
        return failedForAuthority;
    }
    public static ContentProviderHolder acquire(String authority,boolean stable){
        if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
        GmsM403Runtime.markProvidersUsed(); // #626 Part2 P-24b: mark before any resolution can fail
        Connection cachedBeforeResolve;
        long seqBeforeResolve = 0L;
        synchronized(connections){
            cachedBeforeResolve=byAuthority.get(authority);
            if(cachedBeforeResolve!=null)seqBeforeResolve=cachedBeforeResolve.reuseSeq;
        }
        GmsProviderDirectory.Resolved resolved = resolveAuthorityRetrySnapshot(authority);
        if(resolved==null){
            evictIfSameConnectionAndSeq(authority, cachedBeforeResolve, seqBeforeResolve);
            return null;
        }
        return acquire(authority, stable, resolved);
    }
    static ContentProviderHolder acquire(String authority, boolean stable, GmsProviderDirectory.Resolved resolved) {
        return acquire(authority, stable, resolved, null);
    }
    static ContentProviderHolder acquireExternal(String authority, GmsProviderDirectory.Resolved resolved,
            ExternalLease external) {
        return acquire(authority, true, resolved, external);
    }
    private static ContentProviderHolder acquire(String authority, boolean stable, GmsProviderDirectory.Resolved resolved,
            ExternalLease external) {
        ContentProviderHolder holder = acquireShared(authority, stable, resolved);
        if (holder == null || external == null) return holder;
        // #626 Part2 on M2 dedup: an external acquisition is one stable reference on the shared per-authority
        // connection; removeExternal() releases exactly that reference through remove(token, true).
        synchronized (connections) {
            Connection connection = connections.get(holder.connection);
            if (connection != null) {
                if (connection.externals == null) connection.externals = new java.util.ArrayList<>();
                connection.externals.add(external);
            }
        }
        return holder;
    }
    private static ContentProviderHolder acquireShared(String authority, boolean stable, GmsProviderDirectory.Resolved resolved) {
        if (!adapter.core.GmsM403Flags.content()) throw new SecurityException("Provider route disabled");
        String expectedIdentity=leaseOwnerKey(resolved);
        if (!resolved.enabled) {
            Connection cachedBefore;
            long seqBefore = 0L;
            synchronized(connections){
                cachedBefore=byAuthority.get(authority);
                if (cachedBefore != null) seqBefore = cachedBefore.reuseSeq;
            }
            if (cachedBefore != null && expectedIdentity.equals(cachedBefore.leaseIdentity)) {
                boolean shouldEvict = false;
                try {
                    GmsProviderDirectory.Resolved currentNow = resolveAuthorityRetrySnapshot(authority);
                    if (currentNow == null || !currentNow.enabled) {
                        shouldEvict = true;
                    }
                } catch (RuntimeException transientOrDrift) {
                    // Transient/unverified BMS error or unrelated catalogue snapshot drift must not evict an existing healthy lease.
                }
                if (shouldEvict) evictIfSameConnectionAndSeq(authority, cachedBefore, seqBefore);
            }
        }
        if (!resolved.enabled && GmsProviderDirectory.ordinaryAcquisition()) return null;
        if (!resolved.enabled) throw new SecurityException("Provider owner disabled");
        GmsM403Runtime.markProvidersUsed();
        Connection cachedBeforePrecheck;
        long seqBeforePrecheck = 0L;
        synchronized(connections){
            cachedBeforePrecheck=byAuthority.get(authority);
            if(cachedBeforePrecheck!=null)seqBeforePrecheck=cachedBeforePrecheck.reuseSeq;
        }
        GmsM403Runtime.Session session;
        try {
            session = GmsM403Runtime.session();
            session.requireCurrent();
        } catch (SecurityException denied) {
            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);
            throw denied;
        } catch (IllegalStateException unverified) {
            if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
            return null;
        }
        try {
            if (resolved.identity.uid != session.identity.uid
                    && !crossUidProviderTrusted(authority, session.identity, resolved))
                throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
            resolved.requireEnabledCurrent();
        } catch (SecurityException denied) {
            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);
            throw denied;
        } catch (IllegalStateException unverified) {
            if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
            return null;
        }
        if(resolved.identity.uid!=session.identity.uid
                && !isAdmittedTriadGservicesProvider(authority, session.identity, resolved, true)){
            try{requireObserverAccess(resolved.info,false);requireObserverAccess(resolved.info,true);}
            catch(SecurityException denied){evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);throw denied;}
        }
        boolean retriedPending = drainPendingClosesFor(authority, 1);
        boolean waitedBeforeColdOpen = retriedPending;
        boolean retriedRetiring=false;
        boolean reclaimedGlobalPending=false;
        int coldYields=0;
        Connection lastRetryConn=null;
        int sameConnRetries=0;
        while(true){
            Connection existing;
            long existingSeq=0L;
            Connection retiring;
            boolean pendingForAuthority;
            boolean reclaimGlobalNow=false;
            int coldSlot=-1;
            synchronized(connections){
                while(hasInFlightColdOpen(authority)||hasClosingHandleCheck(authority)||hasInFlightClose(authority)){
                    waitedBeforeColdOpen = true;
                    try{connections.wait();}
                    catch(InterruptedException ie){
                        Thread.currentThread().interrupt();
                        throw new IllegalStateException("Provider open interrupted",ie);
                    }
                }
                retiring=findRetiring(authority);
                pendingForAuthority=hasPendingClose(authority);
                existing=(retiring==null&&!pendingForAuthority)?byAuthority.get(authority):null;
                if(existing!=null&&(existing.retiring||existing.leaseClosed))existing=null;
                if(existing!=null)existingSeq=existing.reuseSeq;
                if(retiring==null&&!pendingForAuthority&&existing==null){
                    if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                    if(connections.size()+pendingCloseCount+inFlightColdOpens>=MAX_CONNECTIONS){
                        if(!reclaimedGlobalPending&&(pendingCloseCount>0||hasReclaimableRetiringLocked(authority))){
                            reclaimGlobalNow=true;
                        }else{
                            throw new IllegalStateException("Provider connection limit");
                        }
                    }else{
                        coldSlot=reserveColdOpenLocked(authority);
                    }
                }
            }
            if(reclaimGlobalNow){
                waitedBeforeColdOpen = true;
                reclaimedGlobalPending=true;
                if(drainPendingClosesFor(authority, retriedPending ? 2 : 0))retriedPending=true;
                drainRetiringClosesIfOn(authority);
                continue;
            }
            if(pendingForAuthority){
                waitedBeforeColdOpen = true;
                if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                if(retriedPending)throw new IllegalStateException("Pending provider close failed");
                boolean[] claimedPending = {false};
                boolean failedPending = drainPendingClosesFor(authority, 1, null, claimedPending);
                if(!claimedPending[0]){
                    synchronized(connections){
                        if(hasInFlightClose(authority)||!hasPendingClose(authority))continue;
                    }
                }
                retriedPending=true;
                if(failedPending)throw new IllegalStateException("Pending provider close failed");
                synchronized(connections){
                    if(hasPendingClose(authority)&&!hasInFlightClose(authority))throw new IllegalStateException("Pending provider close failed");
                }
                continue;
            }
            if(retiring!=null){
                waitedBeforeColdOpen = true;
                if(!expectedIdentity.equals(retiring.leaseIdentity)){
                    try{
                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);
                    }catch(IllegalStateException unverified){
                        if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                        return null;
                    }
                }
                if(retriedRetiring)throw new IllegalStateException("Retiring provider close pending");
                boolean acted=retryStuckCloseIfOn(retiring);
                if(!acted){
                    synchronized(connections){
                        if(hasInFlightClose(authority)||hasClosingHandleCheck(authority)||findRetiring(authority)==null)continue;
                    }
                }
                retriedRetiring=true;
                synchronized(connections){
                    if(connections.get(retiring.token)==retiring&&(retiring.retiring||retiring.closeUncertain))
                        throw new IllegalStateException("Retiring provider close pending");
                }
                continue;
            }
            if(existing!=null){
                waitedBeforeColdOpen = true;
                if(!expectedIdentity.equals(existing.leaseIdentity)){
                    try{
                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);
                    }catch(IllegalStateException unverified){
                        if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                        return null;
                    }
                    int retireRes=retireConnectionIfOnAndSeq(existing, existingSeq, authority, resolved, expectedIdentity);
                    if(retireRes<0)return null;
                    if(retireRes==0){
                        if(existing==lastRetryConn){
                            if(++sameConnRetries>8)throw new IllegalStateException("Provider reuse contention");
                        }else{
                            lastRetryConn=existing;
                            sameConnRetries=1;
                        }
                    }
                    continue;
                }else{
                    if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                    boolean contentDisabled=false;
                    boolean refOverflow=false;
                    boolean interrupted=false;
                    IBinder binder=null;
                    boolean handleOk=false;
                    boolean handleCloseUncertain=false;
                    boolean canHandle=false;
                    long reuseSeqBefore=0L;
                    boolean evictReuseOnExit=false;
                    SecurityException reuseSecErr=null;
                    try{
                    try{
                        try{
                            REUSING_HANDLE.set(Boolean.TRUE);
                            synchronized(connections){
                                while(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                        &&!existing.closeUncertain&&!existing.retryingClose
                                        &&!hasPendingClose(authority)&&existing.handleCommitWaiters>0){
                                    if(!adapter.core.GmsM403Flags.content()){contentDisabled=true;break;}
                                    try{connections.wait();}
                                    catch(InterruptedException ie){
                                        Thread.currentThread().interrupt();
                                        interrupted=true;
                                        break;
                                    }
                                }
                                if(!contentDisabled&&!interrupted&&byAuthority.get(authority)==existing
                                        &&!existing.retiring&&!existing.leaseClosed&&!existing.closeUncertain
                                        &&!existing.retryingClose&&!hasPendingClose(authority)){
                                    existing.activeHandleChecks++;
                                    existing.activeReuses++;
                                    reuseSeqBefore=existing.reuseSeq;
                                    canHandle=true;
                                }
                            }
                            if(canHandle){
                                boolean handleCompleted=false;
                                Throwable handleErr=null;
                                try{
                                    binder=existing.lease.handle();
                                    handleCompleted=true;
                                }catch(Throwable err){
                                    handleErr=err;
                                    throw err;
                                }finally{
                                    boolean uncertain=isHandleCloseUncertain(existing.closeFlags,handleErr);
                                    if(!handleCompleted&&uncertain)handleCloseUncertain=true;
                                    synchronized(connections){
                                        if(!handleCompleted&&connections.get(existing.token)==existing){
                                            byAuthority.remove(existing.authority,existing);
                                            existing.leaseClosed=true;
                                            if(uncertain)existing.closeUncertain=true;
                                        }
                                        existing.activeHandleChecks--;
                                        connections.notifyAll();
                                    }
                                }
                                handleOk=true;
                            }
                        }finally{
                            REUSING_HANDLE.remove();
                        }
                    }catch(IOException stale){
                        if(handleCloseUncertain||stale.getSuppressed().length>0){
                            throw new IllegalStateException("Provider lease close failed during reuse",stale);
                        }
                    }catch(SecurityException revoked){
                        throw revoked;
                    }catch(IllegalStateException unverified){
                        if(handleCloseUncertain||unverified.getSuppressed().length>0)throw unverified;
                        if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                        return null;
                    }
                    if(contentDisabled)throw new SecurityException("Provider route disabled");
                    if(interrupted)throw new IllegalStateException("Provider reuse interrupted");
                    if(!canHandle){
                        if(existing==lastRetryConn){
                            if(++sameConnRetries>8)throw new IllegalStateException("Provider reuse contention");
                        }else{
                            lastRetryConn=existing;
                            sameConnRetries=1;
                        }
                        continue;
                    }
                    if(handleOk){
                        if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                        boolean evictOnSec=true;
                        boolean holdingCommitGate=false;
                        try{
                            IContentProvider provider=android.content.ContentProviderNative.asInterface(binder);
                            if(provider!=null){
                                ContentProviderHolder reused=new ContentProviderHolder(resolved.info);
                                reused.provider=provider;
                                reused.connection=existing.token;
                                reused.noReleaseNeeded=false;
                                try{
                                    for(int commitPass=0;;commitPass++){
                                        resolved.requireEnabledCurrent();
                                        evictOnSec=false;
                                        GmsProviderDirectory.Resolved currentOwner=resolveAuthorityRetrySnapshot(authority);
                                        evictOnSec=true;
                                        if(currentOwner==null||!currentOwner.enabled
                                                ||!expectedIdentity.equals(leaseOwnerKey(currentOwner))){
                                            throw new SecurityException("Provider authority owner changed");
                                        }
                                        if(resolved.identity.uid!=session.identity.uid
                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))
                                            throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
                                        session.requireCurrent();
                                        boolean waitedForRef=false;
                                        boolean stillReusable=true;
                                        boolean readyForFinalHandle=false;
                                        synchronized(connections){
                                            if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                                    &&!existing.closeUncertain&&!existing.retryingClose
                                                    &&(existing.activeHandleChecks>0||existing.refCommitWaiters>0)&&!hasPendingClose(authority)){
                                                waitedForRef=true;
                                                if(!holdingCommitGate){
                                                    existing.handleCommitWaiters++;
                                                    holdingCommitGate=true;
                                                }
                                                while(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                                        &&!existing.closeUncertain&&!existing.retryingClose
                                                        &&(existing.activeHandleChecks>0||existing.refCommitWaiters>0)&&!hasPendingClose(authority)){
                                                    if(!adapter.core.GmsM403Flags.content()){contentDisabled=true;break;}
                                                    try{connections.wait();}
                                                    catch(InterruptedException ie){
                                                        Thread.currentThread().interrupt();
                                                        interrupted=true;
                                                        break;
                                                    }
                                                }
                                                stillReusable=byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                                        &&!existing.closeUncertain&&!existing.retryingClose
                                                        &&!hasPendingClose(authority);
                                            }
                                            if(!contentDisabled&&!interrupted&&!waitedForRef){
                                                if(!adapter.core.GmsM403Flags.content()){
                                                    contentDisabled=true;
                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                                        &&!existing.closeUncertain&&!existing.retryingClose
                                                        &&existing.activeHandleChecks==0&&existing.refCommitWaiters==0
                                                        &&!hasPendingClose(authority)
                                                        &&expectedIdentity.equals(existing.leaseIdentity)){
                                                    if(!holdingCommitGate){
                                                        existing.handleCommitWaiters++;
                                                        holdingCommitGate=true;
                                                    }
                                                    existing.activeHandleChecks++;
                                                    readyForFinalHandle=true;
                                                }else{
                                                    break;
                                                }
                                            }
                                        }
                                        if(readyForFinalHandle){
                                            boolean finalHandleEntered=false;
                                            boolean finalHandleOk=false;
                                            Throwable finalHandleErr=null;
                                            try{
                                                try{
                                                    REUSING_HANDLE.set(Boolean.TRUE);
                                                    finalHandleEntered=true;
                                                    existing.lease.handle();
                                                    finalHandleOk=true;
                                                }finally{
                                                    REUSING_HANDLE.remove();
                                                }
                                            }catch(IOException stale){
                                                finalHandleErr=stale;
                                                if(isCloseUncertain(stale)){
                                                    throw new IllegalStateException("Provider lease close failed during reuse",stale);
                                                }
                                            }catch(Throwable err){
                                                finalHandleErr=err;
                                                throw err;
                                            }finally{
                                                if(!finalHandleOk){
                                                    boolean uncertain=finalHandleEntered&&isHandleCloseUncertain(existing.closeFlags,finalHandleErr);
                                                    synchronized(connections){
                                                        if(finalHandleEntered&&connections.get(existing.token)==existing){
                                                            byAuthority.remove(existing.authority,existing);
                                                            existing.leaseClosed=true;
                                                            if(uncertain)existing.closeUncertain=true;
                                                        }
                                                        existing.activeHandleChecks--;
                                                        connections.notifyAll();
                                                    }
                                                }
                                            }
                                            if(!finalHandleOk)break;
                                            synchronized(connections){
                                                existing.activeHandleChecks--;
                                                connections.notifyAll();
                                                if(!adapter.core.GmsM403Flags.content()){
                                                    contentDisabled=true;
                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed
                                                        &&!existing.closeUncertain&&!existing.retryingClose
                                                        &&existing.activeHandleChecks==0
                                                        &&!hasPendingClose(authority)
                                                        &&expectedIdentity.equals(existing.leaseIdentity)){
                                                    long nextTotal=(long)existing.stable+existing.unstable+1L;
                                                    if((stable&&existing.stable==Integer.MAX_VALUE)
                                                            ||(!stable&&existing.unstable==Integer.MAX_VALUE)
                                                            ||nextTotal>Integer.MAX_VALUE){
                                                        refOverflow=true;
                                                    }else{
                                                        if(stable)existing.stable++;else existing.unstable++;
                                                        existing.reuseSeq++;
                                                        return reused;
                                                    }
                                                }
                                                break;
                                            }
                                        }
                                        if(contentDisabled||interrupted||!stillReusable)break;
                                    }
                                }finally{
                                    if(holdingCommitGate){
                                        synchronized(connections){
                                            existing.handleCommitWaiters--;
                                            connections.notifyAll();
                                        }
                                    }
                                }
                            }else{
                                evictReuseOnExit=true;
                            }
                        }catch(SecurityException revoked){
                            if(evictOnSec)evictReuseOnExit=true;
                            reuseSecErr=revoked;
                        }catch(IllegalStateException unverified){
                            if(isCloseUncertain(unverified))throw unverified;
                            if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                            if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                            return null;
                        }
                    }
                    }finally{
                        if(canHandle){
                            synchronized(connections){
                                existing.activeReuses--;
                                connections.notifyAll();
                            }
                        }
                        if(evictReuseOnExit)evictIfSameConnectionAndSeq(authority, existing, reuseSeqBefore);
                    }
                    if(reuseSecErr!=null)throw reuseSecErr;
                    if(contentDisabled)throw new SecurityException("Provider route disabled");
                    if(interrupted)throw new IllegalStateException("Provider reuse interrupted");
                    if(refOverflow)throw new IllegalStateException("Provider reference overflow");
                    if(existing==lastRetryConn){
                        if(++sameConnRetries>8)throw new IllegalStateException("Provider reuse contention");
                    }else{
                        lastRetryConn=existing;
                        sameConnRetries=1;
                    }
                    continue;
                }
            }
            if(coldSlot<0)continue;
            try{
                final D2HandleTransport<IBinder> rawTransport = GmsM403Runtime.transport();
                final TrackedBinding tracked = new TrackedBinding();
                final boolean[] openAttempted = {false};
                final boolean reusePrecheckBeforeOpen = !waitedBeforeColdOpen;
                final int[] preOpenCurrentChecks = {0};
                D2HandleTransport<IBinder> trackedTransport = new D2HandleTransport<IBinder>() {
                    @Override public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target, String action) throws IOException {
                        openAttempted[0] = true;
                        Binding<IBinder> opened = rawTransport.open(caller, kind, target, action);
                        if (opened == null) return null;
                        tracked.raw = opened;
                        tracked.opened = true;
                        return tracked;
                    }
                    @Override public Registration register(Kind kind, D2ServiceRouter.Target target, EndpointFactory<IBinder> factory) throws IOException {
                        return rawTransport.register(kind, target, factory);
                    }
                };
                D2ProviderClient.Catalogue catalogue=new D2ProviderClient.Catalogue(){
                    public boolean crossUid(D2ServiceRouter.App caller,D2ProviderClient.Resolved provider){
                        if(reusePrecheckBeforeOpen&&!openAttempted[0]&&resolved.identity.uid!=session.identity.uid){
                            return true;
                        }
                        resolved.requireEnabledCurrent();
                        return crossUidProviderTrusted(authority,session.identity,resolved);
                    }
                    public D2ServiceRouter.App caller(){session.requireCurrent();return new D2ServiceRouter.App(session.identity.packageName,session.identity.uid);}
                    public D2ProviderClient.Resolved resolve(String requested){
                        if(!authority.equals(requested))throw new SecurityException("Authority changed");
                        if(!reusePrecheckBeforeOpen||openAttempted[0])resolved.requireEnabledCurrent();
                        return new D2ProviderClient.Resolved(target(resolved,authority),authority,resolved.identity.leaseIdentity(),resolved.enabled);
                    }
                    public boolean isCurrent(D2ProviderClient.Resolved provider){
                        if(reusePrecheckBeforeOpen&&!openAttempted[0]&&preOpenCurrentChecks[0]++==0){
                            session.requireCurrent();
                            if(!isContentEnabled())return false;
                            return provider.installation.equals(resolved.identity.leaseIdentity());
                        }
                        return isLeaseCurrent(session,resolved,provider);
                    }
                };
                D2ProviderClient<IBinder> client=new D2ProviderClient<>(trackedTransport,catalogue);
                D2ProviderClient<IBinder>.Lease lease;
                try {
                    lease = client.acquire(authority);
                } catch (Throwable acquireErr) {
                    Throwable recordedCloseErr = tracked.lastCloseError;
                    boolean closeFailed = tracked.opened && isHandleCloseUncertain(tracked.closeFlags, acquireErr);
                    if (closeFailed) {
                        synchronized (connections) {
                            parkPendingBindingLocked(tracked, authority);
                            releaseColdOpenLocked(coldSlot);
                            coldSlot = -1;
                        }
                        Error closeError = (recordedCloseErr instanceof Error)
                                ? (Error) recordedCloseErr
                                : firstSuppressedError(acquireErr);
                        if (closeError != null) {
                            if (closeError != acquireErr) {
                                try { closeError.addSuppressed(acquireErr); } catch (Throwable ignored) {}
                            }
                            throw closeError;
                        }
                        RuntimeException rt = (recordedCloseErr instanceof RuntimeException)
                                ? (RuntimeException) recordedCloseErr
                                : firstSuppressedRuntime(acquireErr);
                        if (rt != null) {
                            if (rt != acquireErr) {
                                try { rt.addSuppressed(acquireErr); } catch (Throwable ignored) {}
                            }
                            throw rt;
                        }
                        if (acquireErr instanceof Error) throw (Error) acquireErr;
                        throw new IllegalStateException("Provider acquire close failed", acquireErr);
                    }
                    if (acquireErr instanceof IllegalStateException && GmsProviderDirectory.ordinaryAcquisition()) return null;
                    throw acquireErr;
                }
                boolean yieldedToIncumbent=false;
                boolean differentGenIncumbent=false;
                boolean ordinaryUnverified=false;
                boolean handleFailed=false;
                try{
                    IBinder handle;
                    try {
                        handle = lease.handle();
                    } catch (Throwable hErr) {
                        handleFailed = true;
                        throw hErr;
                    }
                    ContentProviderHolder holder=new ContentProviderHolder(resolved.info);holder.provider=android.content.ContentProviderNative.asInterface(handle);
                    if(holder.provider==null)throw new IOException("Missing provider interface");
                    holder.connection=new Binder();holder.noReleaseNeeded=false;
                    // Decision 2b: post-wait ref() recheck matches main (session.requireCurrent + resolved.requireEnabledCurrent;
                    // no directory resolve in ref(), so unrelated Catalogue membership drift never kills healthy bindings).
                    Runnable recheckCurrent=()->{
                        session.requireCurrent();
                        if(!isContentEnabled())throw new RefState.RouteDisabledException();
                        resolved.requireEnabledCurrent();
                    };
                    Connection created=new Connection(authority,holder.connection,expectedIdentity,lease,stable,tracked.closeFlags,recheckCurrent,tracked::isAlive);
                    try {
                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);
                        session.requireCurrent();
                    } catch (IllegalStateException unverified) {
                        if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                        synchronized(connections){parkPendingCloseLocked(lease,authority,true,tracked.closeFlags);releaseColdOpenLocked(coldSlot);coldSlot=-1;}
                        ordinaryUnverified = true;
                    }
                    if (!ordinaryUnverified) {
                        boolean finalColdEntered = false;
                        try {
                            try {
                                REUSING_HANDLE.set(Boolean.TRUE);
                                finalColdEntered = true;
                                lease.handle();
                            } finally {
                                REUSING_HANDLE.remove();
                            }
                        } catch (Throwable hErr) {
                            if (finalColdEntered) handleFailed = true;
                            throw hErr;
                        }
                        synchronized(connections){
                            if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
                            Connection incumbent=byAuthority.get(authority);
                            Connection retiringNow=findRetiring(authority);
                            boolean pendingNow=hasPendingClose(authority);
                            if((incumbent!=null&&!incumbent.retiring&&!incumbent.leaseClosed)||retiringNow!=null||pendingNow||hasClosingHandleCheck(authority)){
                                parkPendingCloseLocked(lease,authority,true,tracked.closeFlags);
                                releaseColdOpenLocked(coldSlot);
                                coldSlot=-1;
                                yieldedToIncumbent=true;
                                differentGenIncumbent=incumbent==null||incumbent.retiring||incumbent.leaseClosed||!expectedIdentity.equals(incumbent.leaseIdentity);
                            }else{
                                try{
                                    connections.put(holder.connection,created);
                                    byAuthority.put(authority,created);
                                    releaseColdOpenLocked(coldSlot);
                                    coldSlot=-1;
                                }catch(Throwable commitErr){
                                    connections.remove(holder.connection,created);
                                    byAuthority.remove(authority,created);
                                    throw commitErr;
                                }
                                return holder;
                            }
                        }
                    }
                }catch(Throwable failure){
                    if(handleFailed){
                        // Lease.handle() already invoked close() on failure; do NOT double-close.
                        Throwable recordedCloseErr=tracked.lastCloseError;
                        boolean uncertain=tracked.opened&&isHandleCloseUncertain(tracked.closeFlags,failure);
                        synchronized(connections){
                            if(uncertain){
                                parkPendingCloseLocked(lease,authority,false,tracked.closeFlags);
                            }
                            releaseColdOpenLocked(coldSlot);
                            coldSlot=-1;
                        }
                        if(uncertain){
                            Error closeError=(recordedCloseErr instanceof Error)
                                    ?(Error)recordedCloseErr
                                    :firstSuppressedError(failure);
                            if(closeError!=null){
                                if(closeError!=failure){
                                    try{closeError.addSuppressed(failure);}catch(Throwable ignored){}
                                }
                                throw closeError;
                            }
                            RuntimeException rt=(recordedCloseErr instanceof RuntimeException)
                                    ?(RuntimeException)recordedCloseErr
                                    :firstSuppressedRuntime(failure);
                            if(rt!=null){
                                if(rt!=failure){
                                    try{rt.addSuppressed(failure);}catch(Throwable ignored){}
                                }
                                throw rt;
                            }
                            if(failure instanceof Error)throw (Error)failure;
                            throw new IllegalStateException("Provider lease close failed",failure);
                        }
                        if(failure instanceof IllegalStateException && GmsProviderDirectory.ordinaryAcquisition()) return null;
                        throw failure;
                    }
                    // Zero-allocation parking into pre-allocated 128-slot pendingCloses array cannot OOM.
                    synchronized(connections){
                        parkPendingCloseLocked(lease,authority,true,tracked.closeFlags);
                        releaseColdOpenLocked(coldSlot);
                        coldSlot=-1;
                    }
                    Throwable closeErr=null;
                    try{
                        lease.close();
                        untrackPendingClose(lease);
                    }catch(RuntimeException | Error c){
                        releasePendingCloseClaim(lease);
                        closeErr=c;
                    }
                    if(closeErr!=null){
                        if(closeErr!=failure){
                            try{closeErr.addSuppressed(failure);}catch(Throwable ignored){}
                        }
                        if(closeErr instanceof Error)throw (Error)closeErr;
                        throw (RuntimeException)closeErr;
                    }
                    throw failure;
                }
                if(ordinaryUnverified){
                    try{
                        lease.close();
                        untrackPendingClose(lease);
                    }catch(RuntimeException | Error closeErr){
                        releasePendingCloseClaim(lease);
                        throw closeErr;
                    }
                    return null;
                }
                if(yieldedToIncumbent){
                    waitedBeforeColdOpen = true;
                    try{
                        lease.close();
                        untrackPendingClose(lease);
                    }catch(RuntimeException | Error closeErr){
                        releasePendingCloseClaim(lease);
                        throw closeErr;
                    }
                    if(differentGenIncumbent){
                        try{
                            requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);
                        }catch(IllegalStateException unverified){
                            if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;
                            return null;
                        }
                    }
                    if(++coldYields>8)throw new IllegalStateException("Provider cold-open contention");
                }
            }catch(IOException unavailable){return null;} // No provider data is manufactured for an absent live endpoint.
            finally{
                if(coldSlot>=0){synchronized(connections){releaseColdOpenLocked(coldSlot);}}
            }
        }
    }
    /** Local observer has no synchronous remote permission/URI-grant authority.
     * Only an unprotected operation can pass; path-restricted providers stay denied.
     */
    public static void requireObserverAccess(android.content.pm.ProviderInfo info,boolean write) {
        String permission=write?info.writePermission:info.readPermission;
        if(info.forceUriPermissions||permission!=null&&!permission.isEmpty()||info.pathPermissions!=null&&info.pathPermissions.length!=0)
            throw new SecurityException("Observer permission/URI grant authority UNKNOWN");
    }
    public static boolean ref(IBinder token,int stable,int unstable){
        long netDelta=(long)stable+unstable;
        boolean checkHandle=netDelta>0;
        boolean closeSoleOffImmediate=false;
        Connection c;
        synchronized(connections){c=connections.get(token);if(c==null)return false;
            if(netDelta>Integer.MAX_VALUE||netDelta<Integer.MIN_VALUE)throw new IllegalStateException("Provider reference overflow");
            if(checkHandle){
                while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed
                        &&!c.closeUncertain&&!c.retryingClose&&c.handleCommitWaiters>0){
                    if(!isContentEnabled())throw new SecurityException("Provider route disabled");
                    try{connections.wait();}
                    catch(InterruptedException ie){
                        Thread.currentThread().interrupt();
                        throw new IllegalStateException("Provider validation interrupted",ie);
                    }
                }
                if(connections.get(token)!=c)return false;
                if(c.retiring)throw new IllegalStateException("Provider cleanup pending");
                if(c.closeUncertain||c.retryingClose)throw new IllegalStateException("Provider cleanup pending");
                if(c.leaseClosed)throw new IllegalStateException("Provider connection retired during validation");
                if(!isContentEnabled()){
                    boolean soleHolder=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==0;
                    if(!soleHolder)throw new SecurityException("Provider route disabled");
                    // Decision 1a (R10): single holder OFF closes sole binding identically to main.
                    markRefClosingLocked(c);
                    closeSoleOffImmediate=true;
                }
                c.activeHandleChecks++;
            }
        }
        if(closeSoleOffImmediate){
            SecurityException offErr=new SecurityException("Provider route disabled");
            try{
                closeRefLeaseAndMark(token,c,offErr);
            }finally{
                synchronized(connections){c.activeHandleChecks--;connections.notifyAll();}
            }
            throw offErr;
        }
        // Only this lease's own monitor can block; unrelated connections remain releasable.
        boolean handleCompleted=false;
        boolean leaseCallActive=false;
        Throwable handleErr=null;
        RefState refState=null;
        boolean refStateArmed=false;
        boolean reusingArmed=false;
        try{
            if(checkHandle){
                if(c.recheckCurrent!=null){
                    if(!isContentEnabled()){
                        SecurityException offErr=new SecurityException("Provider route disabled");
                        closeIfSoleHolderOff(token,c,0,offErr);
                        throw offErr;
                    }
                    try{
                        c.recheckCurrent.run();
                    }catch(SecurityException revoked){
                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){
                            SecurityException offErr=new SecurityException("Provider route disabled");
                            closeIfSoleHolderOff(token,c,0,offErr);
                            throw offErr;
                        }
                        closeRefLeaseAndMark(token,c,revoked);
                        throw revoked;
                    }catch(Throwable transientOrOff){
                        if(!isContentEnabled()
                                ||(transientOrOff instanceof IllegalStateException
                                    &&"M4-03 disabled".equals(transientOrOff.getMessage()))){
                            SecurityException offErr=new SecurityException("Provider route disabled");
                            closeIfSoleHolderOff(token,c,0,offErr);
                            throw offErr;
                        }
                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.
                        if(c.isAliveProbe!=null){
                            boolean stillAlive=true;
                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}
                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);
                        }
                        throw transientOrOff;
                    }
                    if(!isContentEnabled()){
                        SecurityException offErr=new SecurityException("Provider route disabled");
                        closeIfSoleHolderOff(token,c,0,offErr);
                        throw offErr;
                    }
                }
                refState=new RefState();
                REF_STATE.set(refState);
                refStateArmed=true;
                if(c.recheckCurrent!=null){
                    REUSING_HANDLE.set(Boolean.TRUE);
                    reusingArmed=true;
                }
            }
            leaseCallActive=checkHandle;
            if(stable+unstable>0)try{c.lease.handle();}catch(IOException error){throw new IllegalStateException("Provider connection died",error);}
            leaseCallActive=false;
            if(refState!=null&&refState.rejectedByOff){
                SecurityException offErr=new SecurityException("Provider route disabled");
                closeIfSoleHolderOff(token,c,0,offErr);
                throw offErr;
            }
            if(refState!=null&&refState.deferredErr!=null){
                if(refState.deferredErr instanceof Error)throw (Error)refState.deferredErr;
                if(refState.deferredErr instanceof RuntimeException)throw (RuntimeException)refState.deferredErr;
                throw new IllegalStateException("Provider validation failed",refState.deferredErr);
            }
            handleCompleted=true;
        }catch(Throwable err){
            handleErr=err;
            throw err;
        }finally{
            if(reusingArmed)REUSING_HANDLE.remove();
            if(refStateArmed)REF_STATE.remove();
            if(!handleCompleted){
                boolean uncertain=leaseCallActive&&isHandleCloseUncertain(c.closeFlags,handleErr);
                synchronized(connections){
                    if(leaseCallActive&&connections.get(token)==c){
                        byAuthority.remove(c.authority,c);
                        c.leaseClosed=true;
                        if(uncertain)c.closeUncertain=true;
                    }
                    if(checkHandle){c.activeHandleChecks--;}
                    connections.notifyAll();
                }
            }
        }
        boolean waited=false;
        boolean holdingRefGate=false;
        boolean closeSoleOffOnCommit=false;
        try{
            synchronized(connections){
                if(!checkHandle){
                    boolean waitRetireInterrupted=false;
                    while(connections.get(token)==c&&c.crossGenRetiring&&c.retryingClose&&!c.closeUncertain&&isContentEnabled()){
                        try{connections.wait();}
                        catch(InterruptedException ie){waitRetireInterrupted=true;}
                    }
                    if(waitRetireInterrupted)Thread.currentThread().interrupt();
                    if(connections.get(token)!=c)return false;
                    if(c.retiring||c.retryingClose)throw new IllegalStateException("Provider cleanup pending");
                    long nextStable=(long)c.stable+stable;
                    long nextUnstable=(long)c.unstable+unstable;
                    if(nextStable<0||nextUnstable<0)throw new IllegalStateException("Provider reference underflow");
                    if(nextStable>Integer.MAX_VALUE||nextUnstable>Integer.MAX_VALUE||nextStable+nextUnstable>Integer.MAX_VALUE)throw new IllegalStateException("Provider reference overflow");
                    c.stable=(int)nextStable;c.unstable=(int)nextUnstable;return true;
                }
                c.activeHandleChecks--;connections.notifyAll();
                if(connections.get(token)==c&&!c.retiring&&!c.leaseClosed&&c.activeHandleChecks>0){
                    c.handleCommitWaiters++;
                    c.refCommitWaiters++;
                    holdingRefGate=true;
                    waited=true;
                    while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed&&c.activeHandleChecks>0){
                        try{connections.wait();}
                        catch(InterruptedException ie){
                            Thread.currentThread().interrupt();
                            throw new IllegalStateException("Provider validation interrupted",ie);
                        }
                    }
                    if(connections.get(token)==c&&!c.retiring&&!c.leaseClosed&&!c.closeUncertain&&c.activeHandleChecks==0){
                        c.activeHandleChecks++;
                    }else{
                        throw new IllegalStateException("Provider connection retired during validation");
                    }
                }
                if(!waited){
                    if(connections.get(token)!=c||c.retiring||(checkHandle&&(c.leaseClosed||c.closeUncertain||c.activeHandleChecks>0)))
                        throw new IllegalStateException("Provider connection retired during validation");
                    if(!isContentEnabled()){
                        boolean soleNow=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==0;
                        if(!soleNow)throw new SecurityException("Provider route disabled");
                        markRefClosingLocked(c);
                        c.activeHandleChecks++;
                        closeSoleOffOnCommit=true;
                    }else{
                        long nextStable=(long)c.stable+stable;
                        long nextUnstable=(long)c.unstable+unstable;
                        if(nextStable<0||nextUnstable<0)throw new IllegalStateException("Provider reference underflow");
                        if(nextStable>Integer.MAX_VALUE||nextUnstable>Integer.MAX_VALUE||nextStable+nextUnstable>Integer.MAX_VALUE)throw new IllegalStateException("Provider reference overflow");
                        c.stable=(int)nextStable;c.unstable=(int)nextUnstable;if(checkHandle)c.reuseSeq++;return true;
                    }
                }
            }
            if(closeSoleOffOnCommit){
                SecurityException offErr=new SecurityException("Provider route disabled");
                try{
                    closeRefLeaseAndMark(token,c,offErr);
                }finally{
                    synchronized(connections){c.activeHandleChecks--;connections.notifyAll();}
                }
                throw offErr;
            }
            boolean postWaitEntered=false;
            boolean postWaitOk=false;
            Throwable postWaitErr=null;
            try{
                if(!isContentEnabled()){
                    SecurityException offErr=new SecurityException("Provider route disabled");
                    closeIfSoleHolderOff(token,c,1,offErr);
                    throw offErr;
                }
                if(c.recheckCurrent!=null){
                    try{
                        c.recheckCurrent.run();
                    }catch(SecurityException revoked){
                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){
                            SecurityException offErr=new SecurityException("Provider route disabled");
                            closeIfSoleHolderOff(token,c,1,offErr);
                            throw offErr;
                        }
                        closeRefLeaseAndMark(token,c,revoked);
                        throw revoked;
                    }catch(Throwable transientOrOff){
                        if(!isContentEnabled()
                                ||(transientOrOff instanceof IllegalStateException
                                    &&"M4-03 disabled".equals(transientOrOff.getMessage()))){
                            SecurityException offErr=new SecurityException("Provider route disabled");
                            closeIfSoleHolderOff(token,c,1,offErr);
                            throw offErr;
                        }
                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.
                        if(c.isAliveProbe!=null){
                            boolean stillAlive=true;
                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}
                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);
                        }
                        throw transientOrOff;
                    }
                }
                if(!isContentEnabled()){
                    SecurityException offErr=new SecurityException("Provider route disabled");
                    closeIfSoleHolderOff(token,c,1,offErr);
                    throw offErr;
                }
                RefState postWaitRefState=null;
                boolean postWaitRefArmed=false;
                boolean postWaitReusingArmed=false;
                try{
                    postWaitRefState=new RefState();
                    REF_STATE.set(postWaitRefState);
                    postWaitRefArmed=true;
                    REUSING_HANDLE.set(Boolean.TRUE);
                    postWaitReusingArmed=true;
                    postWaitEntered=true;
                    try{c.lease.handle();}catch(IOException error){throw new IllegalStateException("Provider connection died",error);}
                    postWaitEntered=false;
                    if(postWaitRefState.deferredErr!=null){
                        if(postWaitRefState.deferredErr instanceof Error)throw (Error)postWaitRefState.deferredErr;
                        if(postWaitRefState.deferredErr instanceof RuntimeException)throw (RuntimeException)postWaitRefState.deferredErr;
                        throw new IllegalStateException("Provider validation failed",postWaitRefState.deferredErr);
                    }
                    postWaitOk=true;
                }finally{
                    if(postWaitReusingArmed)REUSING_HANDLE.remove();
                    if(postWaitRefArmed)REF_STATE.remove();
                }
            }catch(Throwable err){
                postWaitErr=err;
                throw err;
            }finally{
                if(!postWaitOk){
                    boolean uncertain=postWaitEntered&&isHandleCloseUncertain(c.closeFlags,postWaitErr);
                    synchronized(connections){
                        if(postWaitEntered&&connections.get(token)==c){
                            byAuthority.remove(c.authority,c);
                            c.leaseClosed=true;
                            if(uncertain)c.closeUncertain=true;
                        }
                        c.activeHandleChecks--;
                        connections.notifyAll();
                    }
                }
            }
            boolean closeSoleOffPostWait=false;
            synchronized(connections){
                c.activeHandleChecks--;
                connections.notifyAll();
                if(connections.get(token)!=c||c.retiring||c.leaseClosed||c.closeUncertain||c.activeHandleChecks>0)
                    throw new IllegalStateException("Provider connection retired during validation");
                if(!isContentEnabled()){
                    boolean soleNow=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==1;
                    if(!soleNow)throw new SecurityException("Provider route disabled");
                    markRefClosingLocked(c);
                    c.activeHandleChecks++;
                    closeSoleOffPostWait=true;
                }else{
                    long nextStable=(long)c.stable+stable;
                    long nextUnstable=(long)c.unstable+unstable;
                    if(nextStable<0||nextUnstable<0)throw new IllegalStateException("Provider reference underflow");
                    if(nextStable>Integer.MAX_VALUE||nextUnstable>Integer.MAX_VALUE||nextStable+nextUnstable>Integer.MAX_VALUE)throw new IllegalStateException("Provider reference overflow");
                    c.stable=(int)nextStable;c.unstable=(int)nextUnstable;c.reuseSeq++;return true;
                }
            }
            if(closeSoleOffPostWait){
                SecurityException offErr=new SecurityException("Provider route disabled");
                try{
                    closeRefLeaseAndMark(token,c,offErr);
                }finally{
                    synchronized(connections){c.activeHandleChecks--;connections.notifyAll();}
                }
                throw offErr;
            }
            return false;
        }finally{
            if(holdingRefGate){
                synchronized(connections){
                    c.refCommitWaiters--;
                    c.handleCommitWaiters--;
                    connections.notifyAll();
                }
            }
        }
    }
    public static boolean remove(IBinder token,boolean stable){
        Connection retire;
        synchronized(connections){Connection c=connections.get(token);if(c==null)return false;
            if(!c.retiring){
                if(stable){if(c.stable<1)throw new IllegalStateException("Provider stable reference underflow");c.stable--;}
                else{if(c.unstable<1)throw new IllegalStateException("Provider unstable reference underflow");c.unstable--;}
                if(c.stable!=0||c.unstable!=0)return true;
                c.retiring=true;
                byAuthority.remove(c.authority,c);
                connections.notifyAll();
            }
            c.ownerCloseWaiters++;
            boolean interrupted=false;
            try{
                while(connections.get(token)==c&&(c.activeHandleChecks>0||(c.retiring&&c.retryingClose&&!c.closeUncertain))){
                    try{connections.wait();}
                    catch(InterruptedException ie){interrupted=true;}
                }
                if(interrupted)Thread.currentThread().interrupt();
                if(connections.get(token)!=c)return true;
                if(c.retryingClose)throw new IllegalStateException("Provider cleanup pending");
                if(c.leaseClosed&&!c.closeUncertain){connections.remove(token,c);connections.notifyAll();return true;}
                c.retryingClose=true;
                retire=c;
            }finally{
                c.ownerCloseWaiters--;
                connections.notifyAll();
            }
        }
        closeClaimedRetiring(retire);return true;
    }
    public static boolean died(IBinder token){
        Connection retire=null;
        boolean claimed=false;
        try{
            synchronized(connections){retire=connections.get(token);if(retire==null)return false;byAuthority.remove(retire.authority,retire);
                retire.retiring=true;
                retire.ownerCloseWaiters++;
                connections.notifyAll();
                boolean interrupted=false;
                try{
                    while(connections.get(token)==retire&&(retire.activeHandleChecks>0||(retire.retiring&&retire.retryingClose&&!retire.closeUncertain))){
                        try{connections.wait();}
                        catch(InterruptedException ie){interrupted=true;}
                    }
                    if(interrupted)Thread.currentThread().interrupt();
                    if(connections.get(token)!=retire)return true;
                    if(retire.retryingClose)throw new IllegalStateException("Provider cleanup pending");
                    if(retire.leaseClosed&&!retire.closeUncertain){connections.remove(token,retire);connections.notifyAll();return true;}
                    retire.retryingClose=true;claimed=true;
                }finally{
                    retire.ownerCloseWaiters--;
                    connections.notifyAll();
                }
                retire.retiring=true;}
        retire.lease.close();synchronized(connections){connections.remove(token,retire);}
            synchronized(connections){retire.closeUncertain=false;retire.retryingClose=false;connections.notifyAll();}
            return true;
        }catch(RuntimeException | Error err){
            if(claimed){
                synchronized(connections){
                    retire.closeUncertain=true;
                    retire.retryingClose=false;
                    connections.notifyAll();
                }
            }
            throw err;
        }
    }

    public static boolean removeExternal(String authority, IBinder token, int user) {
        if (token == null || !allowsUser(user, android.os.UserHandle.getUserId(Process.myUid()))) return false;
        ExternalLease request = externalLease(authority, token);
        IBinder key = null;
        synchronized (connections) {
            for (Map.Entry<IBinder, Connection> entry : connections.entrySet()) {
                java.util.ArrayList<ExternalLease> externals = entry.getValue().externals;
                if (externals == null) continue;
                for (int i = 0; i < externals.size(); i++) {
                    if (!externals.get(i).matches(request)) continue;
                    externals.remove(i);
                    key = entry.getKey();
                    break;
                }
                if (key != null) break;
            }
        }
        if (key == null) return false;
        remove(key, true);
        return true;
    }
}
