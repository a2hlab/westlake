/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import adapter.activity.D2HandleTransport;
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
    private static final Map<String,D2HandleTransport.Registration> publications=new ConcurrentHashMap<>();
    private static final Map<IBinder,Connection> connections=new IdentityHashMap<>();
    private static D2ServiceRouter.Target target(GmsProviderDirectory.Resolved r,String authority){
        return new D2ServiceRouter.Target(new D2ServiceRouter.App(r.identity.packageName,r.identity.uid),authority,r.info.processName,r.info.exported,null);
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
                ||!session.process.equals(holder.info.processName))throw new SecurityException("Provider publication owner mismatch");
        GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.requireResolved(authority);
        if(!resolved.info.name.equals(holder.info.name)||!resolved.identity.equals(session.identity))throw new SecurityException("Provider not current enabled declaration");
        D2HandleTransport.Registration previous=publications.get(authority);
        if(previous!=null){previous.close();publications.remove(authority,previous);}
        try {
            D2HandleTransport.Registration registration=GmsM403Runtime.transport().register(D2HandleTransport.Kind.PROVIDER,target(resolved,authority),(caller,peer,action)->{
                session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();
                if(!authority.equals(action)||caller.uid!=peer.uid)throw new SecurityException("Provider request owner/action mismatch");
                adapter.packagemanager.BmsInstallationIdentity requester=peer.uid==session.identity.uid?session.identity:adapter.packagemanager.GmsPackageTrust.currentIdentity(caller.packageName);
                if(requester.uid!=peer.uid)throw new SecurityException("Provider peer installation UID changed");
                if(peer.uid!=session.identity.uid){requireObserverAccess(resolved.info,false);requireObserverAccess(resolved.info,true);}
                if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(
                        requester,resolved.identity,resolved.info.exported))throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
                return new D2HandleTransport.Endpoint<IBinder>(){
                    public IBinder handle(){session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(requester,resolved.identity,resolved.info.exported))throw new SecurityException("Provider caller revoked");return holder.provider.asBinder();}
                    public void close(){} // No separate provider instance is created; publication owns its lifetime.
                };
            });
            publications.put(authority,registration);
        }catch(IOException error){throw new IllegalStateException("D2 provider publication failed",error);}
    }
    public static synchronized void unpublish(String authority){
        D2HandleTransport.Registration old=publications.get(authority);
        if(old!=null){old.close();publications.remove(authority,old);}
    }
    private static final class Connection {
        final D2ProviderClient<IBinder>.Lease lease;
        int stable,unstable;
        boolean retiring;
        Connection(D2ProviderClient<IBinder>.Lease lease,boolean stable){this.lease=lease;this.stable=stable?1:0;unstable=stable?0:1;}
    }
    public static void requireUser(int user) {
        int own=GmsM403Runtime.session().user;
        if(user!=0&&user!=own&&user!=android.os.UserHandle.USER_CURRENT
                &&user!=android.os.UserHandle.USER_CURRENT_OR_SELF)
            throw new SecurityException("Cross-user provider backend unverified");
    }
    public static ContentProviderHolder acquire(String authority,boolean stable){
        if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
        GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.resolve(authority);
        return resolved == null ? null : acquire(authority, stable, resolved);
    }
    static ContentProviderHolder acquire(String authority, boolean stable, GmsProviderDirectory.Resolved resolved) {
        if (!adapter.core.GmsM403Flags.content()) throw new SecurityException("Provider route disabled");
        if (!resolved.enabled && GmsProviderDirectory.ordinaryAcquisition()) return null;
        GmsM403Runtime.markProvidersUsed();
        GmsM403Runtime.Session session;
        try {
            session = GmsM403Runtime.session();
            if (resolved.identity.uid != session.identity.uid
                    && !adapter.packagemanager.GmsPackageTrust.provider(session.identity, resolved.identity, resolved.info.exported))
                throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
            resolved.requireEnabledCurrent();
        } catch (IllegalStateException unverified) {
            if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
            return null;
        }
        if(resolved.identity.uid!=session.identity.uid){requireObserverAccess(resolved.info,false);requireObserverAccess(resolved.info,true);}
        D2ProviderClient.Catalogue catalogue=new D2ProviderClient.Catalogue(){
            public boolean crossUid(D2ServiceRouter.App caller,D2ProviderClient.Resolved provider){resolved.requireEnabledCurrent();return adapter.packagemanager.GmsPackageTrust.provider(session.identity,resolved.identity,resolved.info.exported);}
            public D2ServiceRouter.App caller(){session.requireCurrent();return new D2ServiceRouter.App(session.identity.packageName,session.identity.uid);}
            public D2ProviderClient.Resolved resolve(String requested){if(!authority.equals(requested))throw new SecurityException("Authority changed");resolved.requireEnabledCurrent();return new D2ProviderClient.Resolved(target(resolved,authority),authority,resolved.identity.leaseIdentity(),resolved.enabled);}
            public boolean isCurrent(D2ProviderClient.Resolved provider){session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();return provider.installation.equals(resolved.identity.leaseIdentity());}
        };
        try{
            D2ProviderClient<IBinder> client=new D2ProviderClient<>(GmsM403Runtime.transport(),catalogue);
            D2ProviderClient<IBinder>.Lease lease;
            try {
                lease = client.acquire(authority);
            } catch (IllegalStateException unverified) {
                if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                return null;
            }
            try{
                IBinder handle;
                try {
                    handle = lease.handle();
                } catch (IllegalStateException unverified) {
                    if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                    lease.close();
                    return null;
                }
                ContentProviderHolder holder=new ContentProviderHolder(resolved.info);holder.provider=android.content.ContentProviderNative.asInterface(handle);
                if(holder.provider==null)throw new IOException("Missing provider interface");
                holder.connection=new Binder();holder.noReleaseNeeded=false;
                synchronized(connections){if(connections.size()>=128)throw new IllegalStateException("Provider connection limit");connections.put(holder.connection,new Connection(lease,stable));}
                return holder;
            }catch(Throwable failure){lease.close();throw failure;}
        }catch(IOException unavailable){return null;} // No provider data is manufactured for an absent live endpoint.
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
        Connection c;
        synchronized(connections){c=connections.get(token);if(c==null)return false;
            if(c.retiring)throw new IllegalStateException("Provider cleanup pending");
        }
        // Only this lease's own monitor can block; unrelated connections remain releasable.
        if(stable+unstable>0)try{c.lease.handle();}catch(IOException error){throw new IllegalStateException("Provider connection died",error);}
        synchronized(connections){
            if(connections.get(token)!=c||c.retiring)throw new IllegalStateException("Provider connection retired during validation");
            if(c.stable+stable<0||c.unstable+unstable<0)throw new IllegalStateException("Provider reference underflow");
            c.stable+=stable;c.unstable+=unstable;return true;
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
            }
            retire=c;
        }
        retire.lease.close();synchronized(connections){connections.remove(token,retire);}return true;
    }
    public static boolean died(IBinder token){
        Connection retire;
        synchronized(connections){retire=connections.get(token);if(retire==null)return false;retire.retiring=true;}
        retire.lease.close();synchronized(connections){connections.remove(token,retire);}return true;
    }
}
