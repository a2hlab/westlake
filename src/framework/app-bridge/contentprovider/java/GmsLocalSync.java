/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import adapter.account.AccountManagerAdapter;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.BmsInstallationIdentity;
import android.accounts.Account;
import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.ISyncContext;
import android.content.ServiceConnection;
import android.content.SyncAdapterType;
import android.content.SyncResult;
import android.content.SyncRequest;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.res.Resources;
import android.content.res.XmlResourceParser;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.xmlpull.v1.XmlPullParser;

/** Own-app scheduler only: each real bind and execution retains the actual owner UID/process. */
public final class GmsLocalSync {
    private static final String NS="http://schemas.android.com/apk/res/android";
    private static GmsLocalSync instance;
    public static synchronized GmsLocalSync get() {
        if(!GmsM403Flags.content())throw new IllegalStateException("GMS content route disabled");
        if(instance==null)instance=new GmsLocalSync();
        instance.current();return instance;
    }
    private final GmsM403Runtime.Session session=GmsM403Runtime.session();
    private final Context context=ActivityThread.currentApplication();
    private final SyncSettingsStore settings;
    private final OwnedSyncAdapter execution;
    private final ThreadLocal<OwnSyncThreads.Cancellation> settingCancellation=new ThreadLocal<>();
    private final ThreadPoolExecutor queue=new ThreadPoolExecutor(1,2,30,TimeUnit.SECONDS,new ArrayBlockingQueue<>(32),r->{Thread t=new Thread(r,"nhp-sync-launch");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    private final ScheduledThreadPoolExecutor scheduler=new ScheduledThreadPoolExecutor(1,r->{Thread t=new Thread(r,"nhp-sync-notify");t.setDaemon(true);return t;});
    private final NotifySyncCoalescer notifications=new NotifySyncCoalescer(128,System::nanoTime);
    private final Map<Key,Job> jobs=new ConcurrentHashMap<>();
    private final Map<Key,String> terminal=new ConcurrentHashMap<>();
    private GmsLocalSync() {
        if(context==null)throw new IllegalStateException("Application not ready");
        current();
        try {
            Path directory=context.getNoBackupFilesDir().toPath().resolve("nhp-sync-"+session.identity.installTime);
            if(!Files.exists(directory,LinkOption.NOFOLLOW_LINKS))Files.createDirectory(directory,PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
            settings=new SyncSettingsStore(directory,new SyncSettingsStore.Access(){
                public void check(SyncSettingsStore.Key key,boolean write){
                    current();if(key.ownerUid!=session.identity.uid||key.generation!=session.identity.settingsGeneration()||!key.ownerPackage.equals(session.identity.packageName)||key.user!=session.user)throw new SecurityException("Sync settings owner changed");
                    requireAccount(new Account(key.accountName,key.accountType));
                    if(write)permission("android.permission.WRITE_SYNC_SETTINGS");
                    else permission("android.permission.READ_SYNC_SETTINGS");
                    OwnSyncThreads.Cancellation cancellation=settingCancellation.get();
                    if(cancellation!=null&&cancellation.isCancelled())throw new IllegalStateException("Sync settings commit cancelled");
                }
                public void checkMaster(int user,boolean write){checkUser(user);permission(write?"android.permission.WRITE_SYNC_SETTINGS":"android.permission.READ_SYNC_SETTINGS");}
            },context.getResources().getBoolean(com.android.internal.R.bool.config_syncstorageengine_masterSyncAutomatically));
        }catch(IOException failure){throw new IllegalStateException("Sync storage unavailable",failure);}
        execution=new OwnedSyncAdapter(120_000,2_000);
        scheduler.setRemoveOnCancelPolicy(true);
        scheduler.scheduleWithFixedDelay(this::poll,100,100,TimeUnit.MILLISECONDS);
    }
    private void current(){
        if(!GmsM403Flags.content())throw new IllegalStateException("GMS content route revoked");
        session.requireCurrent();
        if(Binder.getCallingUid()!=Process.myUid())throw new UnsupportedOperationException("UNSUPPORTED_CROSS_UID_SYNC_SCHEDULER");
    }
    public void checkUser(int user){current();if(user!=0&&user!=session.user&&user!=android.os.UserHandle.USER_CURRENT)throw new SecurityException("Cross-user sync unsupported");}
    private void permission(String permission){
        try {
            android.content.pm.PackageInfo owner=context.getPackageManager().getPackageInfo(session.identity.packageName,PackageManager.GET_PERMISSIONS);
            android.content.pm.PermissionInfo definition=context.getPackageManager().getPermissionInfo(permission,0);
            if(owner.requestedPermissions==null||!Arrays.asList(owner.requestedPermissions).contains(permission)
                    ||definition.getProtection()!=android.content.pm.PermissionInfo.PROTECTION_NORMAL)throw new SecurityException(permission);
            session.requireCurrent();
        }catch(PackageManager.NameNotFoundException unknown){throw new SecurityException("Sync permission unverified",unknown);}
    }
    private void requireAccount(Account account){
        current();if(account==null)throw new IllegalArgumentException("An exact account is required");
        Account[] visible=AccountManagerAdapter.getInstance().getAccountsAsUser(account.type,session.user,session.identity.packageName);
        if(visible==null||!Arrays.asList(visible).contains(account))throw new SecurityException("Account not visible to this owner");
    }
    private SyncSettingsStore.Key key(Account a,String authority){requireAccount(a);return new SyncSettingsStore.Key(session.user,session.identity.uid,session.identity.settingsGeneration(),session.identity.packageName,a.name,a.type,authority);}
    public boolean automatic(Account a,String authority){try{return settings.get(key(a,authority)).automatic;}catch(IOException e){throw new IllegalStateException(e);}}
    public int syncable(Account a,String authority){try{return settings.get(key(a,authority)).syncable;}catch(IOException e){throw new IllegalStateException(e);}}
    public void automatic(Account a,String authority,boolean enabled){try{settings.setAutomatic(key(a,authority),enabled);}catch(IOException e){throw new IllegalStateException(e);}}
    public void syncable(Account a,String authority,int value){try{settings.setSyncable(key(a,authority),value);}catch(IOException e){throw new IllegalStateException(e);}}
    public boolean master(){try{return settings.master(session.user);}catch(IOException e){throw new IllegalStateException(e);}}
    public void master(boolean enabled){try{settings.setMaster(session.user,enabled);}catch(IOException e){throw new IllegalStateException(e);}}
    private static String attribute(XmlResourceParser parser,Resources resources,String name){int id=parser.getAttributeResourceValue(NS,name,0);return id==0?parser.getAttributeValue(NS,name):resources.getString(id);}
    static final class Declaration {
        final ServiceInfo service;final String authority,type;final SyncAdapterType descriptor;
        Declaration(ServiceInfo service,String authority,String type,boolean visible,boolean upload,boolean always,boolean parallel,String settingsActivity){this.service=service;this.authority=authority;this.type=type;descriptor=new SyncAdapterType(authority,type,visible,upload,always,parallel,settingsActivity,service.packageName);}
    }
    private List<Declaration> declarations(){
        current();List<Declaration> found=new ArrayList<>();
        List<ResolveInfo> resolved=context.getPackageManager().queryIntentServices(new Intent("android.content.SyncAdapter").setPackage(session.identity.packageName),PackageManager.GET_META_DATA);
        if(resolved==null)throw new IllegalStateException("SyncAdapter directory unknown");
        for(ResolveInfo result:resolved){ServiceInfo info=result.serviceInfo;session.requireService(info);
            try(XmlResourceParser xml=info.loadXmlMetaData(context.getPackageManager(),"android.content.SyncAdapter")){
                if(xml==null)throw new IllegalStateException("Missing SyncAdapter metadata");Resources resources=context.getPackageManager().getResourcesForApplication(info.applicationInfo);
                while(xml.next()!=XmlPullParser.END_DOCUMENT){if(xml.getEventType()!=XmlPullParser.START_TAG)continue;
                    if(!"sync-adapter".equals(xml.getName()))throw new IllegalStateException("Invalid SyncAdapter metadata");
                    String authority=attribute(xml,resources,"contentAuthority"),type=attribute(xml,resources,"accountType");
                    if(authority==null||authority.isEmpty()||type==null||type.isEmpty())throw new IllegalStateException("Incomplete SyncAdapter metadata");
                    found.add(new Declaration(info,authority,type,xml.getAttributeBooleanValue(NS,"userVisible",true),xml.getAttributeBooleanValue(NS,"supportsUploading",true),xml.getAttributeBooleanValue(NS,"isAlwaysSyncable",false),xml.getAttributeBooleanValue(NS,"allowParallelSyncs",false),attribute(xml,resources,"settingsActivity")));break;
                }
            }catch(Exception failure){throw new IllegalStateException("SyncAdapter metadata unavailable",failure);}
        }
        return found;
    }
    public SyncAdapterType[] types(){return declarations().stream().map(d->d.descriptor).toArray(SyncAdapterType[]::new);}
    private static final class Key {
        final Account account;final String authority;
        Key(Account account,String authority){this.account=account;this.authority=authority;}
        public boolean equals(Object o){return o instanceof Key&&account.equals(((Key)o).account)&&authority.equals(((Key)o).authority);}
        public int hashCode(){return java.util.Objects.hash(account,authority);}
    }
    private static final class Job {
        final long bindDeadline=SystemClock.elapsedRealtime()+10_000;
        final Bundle extras;
        volatile boolean cancelled;
        volatile OwnedSyncAdapter.Submission submission;
        volatile String state="PENDING";
        Job(Bundle extras){this.extras=new Bundle(extras);}
    }
    public void request(SyncRequest request,String callingPackage){
        current();java.util.Objects.requireNonNull(request,"SyncRequest");
        if(request.isPeriodic())throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");
        request(request.getAccount(),request.getProvider(),request.getBundle(),callingPackage);
    }
    public void cancelRequest(SyncRequest request){
        current();java.util.Objects.requireNonNull(request,"SyncRequest");
        if(request.isPeriodic())throw new UnsupportedOperationException("UNSUPPORTED_DURABLE_PERIODIC_SYNC");
        requireAccount(request.getAccount());
        String authority=request.getProvider();if(authority==null||authority.isEmpty())throw new IllegalArgumentException("Exact sync authority required");
        Bundle extras=new Bundle(request.getBundle());ContentResolver.validateSyncExtrasBundle(extras);
        Job job=jobs.get(new Key(request.getAccount(),authority));
        if(job!=null&&sameExtras(job.extras,extras)){job.cancelled=true;if(job.submission!=null)execution.cancel(job.submission);}
    }
    private static boolean sameExtras(Bundle left,Bundle right){
        if(left.size()!=right.size())return false;
        for(String key:left.keySet())if(!right.containsKey(key)||!java.util.Objects.equals(left.get(key),right.get(key)))return false;
        return true;
    }
    public void request(Account account,String authority,Bundle supplied,String callingPackage){
        current();if(!session.identity.packageName.equals(callingPackage))throw new SecurityException("Sync calling package changed");
        requireAccount(account);if(authority==null||authority.isEmpty())throw new IllegalArgumentException("Exact sync authority required");
        Bundle extras=supplied==null?new Bundle():new Bundle(supplied);ContentResolver.validateSyncExtrasBundle(extras);
        List<Declaration> matching=new ArrayList<>();for(Declaration d:declarations())if(d.authority.equals(authority)&&d.type.equals(account.type))matching.add(d);
        if(matching.size()!=1)throw new UnsupportedOperationException("UNSUPPORTED_SYNC_ADAPTER_TARGET");
        boolean manual=extras.getBoolean(ContentResolver.SYNC_EXTRAS_MANUAL,false),initialize=extras.getBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE,false);
        boolean ignoreSettings=extras.getBoolean(ContentResolver.SYNC_EXTRAS_IGNORE_SETTINGS,false);
        if(!manual&&!initialize&&((!ignoreSettings&&(!master()||!automatic(account,authority)))||syncable(account,authority)==0))return;
        Declaration declaration=matching.get(0);Key key=new Key(account,authority);Job job=new Job(extras);
        if(jobs.putIfAbsent(key,job)!=null)return; // The scheduler coalesces; the execution endpoint still completes duplicate bindings explicitly.
        try{queue.execute(()->launch(key,job,declaration,extras));}catch(RuntimeException failure){jobs.remove(key,job);throw failure;}
    }
    private void launch(Key key,Job job,Declaration declaration,Bundle extras){
        CountDownLatch connected=new CountDownLatch(1);IBinder[] binder=new IBinder[1];OwnedSyncAdapter.Bound[] bound=new OwnedSyncAdapter.Bound[1];
        ServiceConnection connection=new ServiceConnection(){
            public void onServiceConnected(ComponentName name,IBinder service){binder[0]=service;connected.countDown();}
            public void onServiceDisconnected(ComponentName name){job.cancelled=true;if(bound[0]!=null)bound[0].disconnected();connected.countDown();}
            public void onNullBinding(ComponentName name){connected.countDown();}
            public void onBindingDied(ComponentName name){onServiceDisconnected(name);}
        };
        boolean owns=false, cleanupVerified=true;
        try{
            current();requireAccount(key.account);session.requireService(declaration.service);
            if(job.cancelled)throw new InterruptedException("Cancelled before bind");
            long deadline=job.bindDeadline;
            if(SystemClock.elapsedRealtime()>=deadline)throw new IllegalStateException("SYNC_BIND_DEADLINE");
            cleanupVerified=false; // From this call onward binding ownership can be uncertain.
            owns=context.bindService(new Intent("android.content.SyncAdapter").setComponent(new ComponentName(declaration.service.packageName,declaration.service.name)),connection,Context.BIND_AUTO_CREATE);
            if(!owns){cleanupVerified=true;throw new IllegalStateException("SYNC_BIND_FAILED");}
            if(!connected.await(Math.max(1,deadline-SystemClock.elapsedRealtime()),TimeUnit.MILLISECONDS)||SystemClock.elapsedRealtime()>=deadline)throw new IllegalStateException("SYNC_BIND_TIMEOUT");
            current();requireAccount(key.account);session.requireService(declaration.service);
            if(job.cancelled||binder[0]==null)throw new IllegalStateException("SYNC_BIND_DISCONNECTED_OR_CANCELLED");
            // inspect takes cleanup ownership on both success and rejection.
            owns=false;
            bound[0]=OwnedSyncAdapter.inspect(context,new ComponentName(declaration.service.packageName,declaration.service.name),binder[0],connection,new OwnedSyncAdapter.Access(){
                public void requireCurrent(ServiceInfo service){current();session.requireService(service);GmsLocalSync.this.requireAccount(key.account);if(job.cancelled)throw new IllegalStateException("Sync cancelled");}
                public void requireAccount(Account account,String authority){GmsLocalSync.this.requireAccount(account);if(!key.authority.equals(authority))throw new SecurityException("Sync authority changed");}
                public int syncable(Account a,String authority){return GmsLocalSync.this.syncable(a,authority);}
                public void setSyncable(Account a,String authority,int value,OwnSyncThreads.Cancellation cancellation){settingCancellation.set(cancellation);try{GmsLocalSync.this.syncable(a,authority,value);}finally{settingCancellation.remove();}}
            });
            job.submission=execution.submit(bound[0],key.account,key.authority,extras,new ISyncContext.Stub(){
                public void sendHeartbeat(){}
                public void onFinished(SyncResult result){job.state=result.hasError()?"FAILED":"FINISHED";}
            });job.state="RUNNING";
            if(job.cancelled)execution.cancel(job.submission);
        }catch(Throwable failure){job.state="UNKNOWN:"+failure.getClass().getSimpleName();recordTerminal(key,job.state);}
        finally{
            if(owns)try{context.unbindService(connection);cleanupVerified=true;}catch(Throwable cleanup){job.state="UNKNOWN_CLEANUP";recordTerminal(key,job.state);}
            if(job.submission==null&&cleanupVerified)jobs.remove(key,job);
        }
    }
    public void cancel(Account a,String authority){current();for(Map.Entry<Key,Job> e:jobs.entrySet())if((a==null||e.getKey().account.equals(a))&&(authority==null||e.getKey().authority.equals(authority))){e.getValue().cancelled=true;if(e.getValue().submission!=null)execution.cancel(e.getValue().submission);}}
    public boolean active(Account a,String authority){current();return jobs.entrySet().stream().anyMatch(e->e.getKey().account.equals(a)&&e.getKey().authority.equals(authority)&&e.getValue().submission!=null&&!e.getValue().submission.physicalExitVerified);}
    public boolean pending(Account a,String authority){current();Job job=jobs.get(new Key(a,authority));return job!=null&&job.submission==null;}
    public void notifyNetwork(String authority){current();notifications.record(new NotifySyncCoalescer.Scope(session.user,session.identity.uid,session.identity.installTime,session.identity.packageName,authority));}
    private void recordTerminal(Key key,String state){if(terminal.size()>=128&&!terminal.containsKey(key))terminal.clear();terminal.put(key,state);}
    private void poll(){
        try{
            if(!adapter.core.GmsM403Flags.content()){
                for(Job job:jobs.values()){job.cancelled=true;if(job.submission!=null)execution.cancel(job.submission);}
                notifications.clear();
                return;
            }
            List<NotifySyncCoalescer.Scope> due=notifications.takeDue();
            if(due.isEmpty()&&jobs.isEmpty())return;
            current();for(NotifySyncCoalescer.Scope scope:due)for(Declaration d:declarations())if(d.authority.equals(scope.authority)&&d.descriptor.supportsUploading())for(Account a:AccountManagerAdapter.getInstance().getAccountsAsUser(d.type,session.user,session.identity.packageName)){
                Bundle extras=new Bundle();extras.putBoolean(ContentResolver.SYNC_EXTRAS_UPLOAD,true);request(a,d.authority,extras,session.identity.packageName);
            }
            for(Map.Entry<Key,Job> e:jobs.entrySet()){Job job=e.getValue();if(job.submission!=null&&job.submission.ticket.isDone()){
                OwnSyncThreads.Outcome<SyncResult> result=job.submission.ticket.await(0,TimeUnit.MILLISECONDS);job.state=job.submission.failure!=null?"UNKNOWN:"+job.submission.failure:result.state.name();recordTerminal(e.getKey(),job.state);
                if(job.submission.physicalExitVerified)jobs.remove(e.getKey(),job);
            }}
        }catch(Throwable failure){
            for(Job job:jobs.values()){job.cancelled=true;if(job.submission!=null)execution.cancel(job.submission);}
            notifications.clear();
        }
    }
}
