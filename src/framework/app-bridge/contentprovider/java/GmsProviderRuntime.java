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
        GmsM403Runtime.Session session=GmsM403Runtime.session();
        if(holder.info==null||holder.provider==null||holder.info.applicationInfo==null
                ||!session.identity.packageName.equals(holder.info.packageName)||holder.info.applicationInfo.uid!=Process.myUid()
                ||!session.process.equals(holder.info.processName))throw new SecurityException("Provider publication owner mismatch");
        GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.resolve(authority);
        if(resolved==null||!resolved.info.name.equals(holder.info.name)||!resolved.identity.equals(session.identity))throw new SecurityException("Provider not current enabled declaration");
        resolved.requireEnabledCurrent();
        D2HandleTransport.Registration previous=publications.get(authority);
        if(previous!=null){previous.close();publications.remove(authority,previous);}
        try {
            D2HandleTransport.Registration registration=GmsM403Runtime.transport().register(D2HandleTransport.Kind.PROVIDER,target(resolved,authority),(caller,peer,action)->{
                session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();
                if(!authority.equals(action)||caller.uid!=peer.uid)throw new SecurityException("Provider request owner/action mismatch");
                // The frozen transport proves UID; a cross-UID provider needs a checked per-operation permission wrapper.
                // Never rely on the legacy ActivityManagerAdapter grant-on-error path for that wrapper.
                if(peer.uid!=session.identity.uid)throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
                return new D2HandleTransport.Endpoint<IBinder>(){
                    public IBinder handle(){session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();return holder.provider.asBinder();}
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
    public static ContentProviderHolder acquire(String authority,boolean stable){
        if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");
        GmsM403Runtime.markProvidersUsed();
        GmsM403Runtime.Session session=GmsM403Runtime.session();
        GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.resolve(authority);
        if(resolved==null)return null;
        if(resolved.identity.uid!=session.identity.uid)throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
        resolved.requireEnabledCurrent();
        D2ProviderClient.Catalogue catalogue=new D2ProviderClient.Catalogue(){
            public D2ServiceRouter.App caller(){session.requireCurrent();return new D2ServiceRouter.App(session.identity.packageName,session.identity.uid);}
            public D2ProviderClient.Resolved resolve(String requested){if(!authority.equals(requested))throw new SecurityException("Authority changed");resolved.requireEnabledCurrent();return new D2ProviderClient.Resolved(target(resolved,authority),authority,resolved.identity.leaseIdentity(),resolved.enabled);}
            public boolean isCurrent(D2ProviderClient.Resolved provider){session.requireCurrent();if(!adapter.core.GmsM403Flags.content())throw new SecurityException("Provider route disabled");resolved.requireEnabledCurrent();return provider.installation.equals(resolved.identity.leaseIdentity());}
        };
        try{
            D2ProviderClient<IBinder> client=new D2ProviderClient<>(GmsM403Runtime.transport(),catalogue);
            D2ProviderClient<IBinder>.Lease lease=client.acquire(authority);
            try{
                ContentProviderHolder holder=new ContentProviderHolder(resolved.info);holder.provider=android.content.ContentProviderNative.asInterface(lease.handle());
                if(holder.provider==null)throw new IOException("Missing provider interface");
                holder.connection=new Binder();holder.noReleaseNeeded=false;
                synchronized(connections){if(connections.size()>=128)throw new IOException("Provider connection limit");connections.put(holder.connection,new Connection(lease,stable));}
                return holder;
            }catch(Throwable failure){lease.close();throw failure;}
        }catch(IOException failure){throw new IllegalStateException("D2 provider acquisition failed",failure);}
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
