/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.core;

import adapter.activity.D2HandleTransport;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.PackageManagerAdapter;
import android.app.ActivityThread;
import android.content.pm.ApplicationInfo;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.Process;
import android.os.UserHandle;
import java.io.File;
import java.io.IOException;
import java.util.Objects;

/** Binds metadata to the process's real owner before app code, without depending on a D2 implementation head. */
public final class GmsM403Runtime {
    private GmsM403Runtime() {}
    private static volatile BmsInstallationIdentity pending;
    private static volatile Session session;
    private static volatile D2HandleTransport<IBinder> transport;
    private static volatile boolean t149Used;
    private static volatile boolean dynamicUsed,providersUsed;
    private static final ThreadLocal<BmsInstallationIdentity> ACTIVE_PUBLISH_BATCH = new ThreadLocal<>();
    public static boolean dynamicWasUsed(){return dynamicUsed;}
    public static void markDynamicUsed(){dynamicUsed=true;}
    public static boolean providersWereUsed(){return providersUsed;}
    public static void markProvidersUsed(){providersUsed=true;}
    public static boolean t149WasUsed(){return t149Used;}
    public static void markT149Used(){t149Used=true;}

    private static void requireBindCaller(Class<?> caller) {
        if(caller.getClassLoader()!=GmsM403Runtime.class.getClassLoader()
                ||!caller.getName().equals("adapter.activity.AppSchedulerBridge"))throw new SecurityException("Not the framework bind entry");
    }
    private static void requirePublishBatchCaller(Class<?> caller) {
        if(caller.getClassLoader()!=GmsM403Runtime.class.getClassLoader()
                ||!caller.getName().equals("adapter.activity.ActivityManagerAdapter"))throw new SecurityException("Not the framework publish batch entry");
    }
    /** Opens a synchronous own-process provider publication batch after a live BMS session check. */
    public static void beginPublishBatch() {
        requirePublishBatchCaller(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
        ACTIVE_PUBLISH_BATCH.remove();
        Session current = session();
        ACTIVE_PUBLISH_BATCH.set(current.identity);
    }
    /** Closes the batch and (when verifyCurrent is true) re-verifies session live against BMS. */
    public static void endPublishBatch(boolean verifyCurrent) {
        requirePublishBatchCaller(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
        ACTIVE_PUBLISH_BATCH.remove();
        if (verifyCurrent) {
            session();
        }
    }
    public static synchronized BmsInstallationIdentity beforeLookup(String packageName) {
        if(!GmsM403Flags.anyEnabled()){pending=null;return null;}
        requireBindCaller(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
        BmsInstallationIdentity identity=PackageManagerAdapter.d2InstalledIdentity(packageName);
        if(identity.uid!=Process.myUid())throw new SecurityException("BMS owner is not this kernel UID");
        PackageManagerAdapter.refreshOwnBindMetadata(packageName);
        pending=identity;
        return identity;
    }
    public static synchronized void beforeBind(BmsInstallationIdentity initial,ApplicationInfo info,String process) {
        if(initial==null&&!GmsM403Flags.anyEnabled())return;
        requireBindCaller(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
        if(initial==null)throw new IllegalStateException("Feature enabled after bind preparation");
        if(!GmsM403Flags.anyEnabled())throw new IllegalStateException("Bind capability revoked");
        initial.requireSame(PackageManagerAdapter.d2InstalledIdentity(initial.packageName));
        if(info==null||info.uid!=Process.myUid()||!initial.packageName.equals(info.packageName)||process==null||process.isEmpty()) {
            throw new SecurityException("Unproven bind owner/process");
        }
        requireCodePath(initial,info.sourceDir);
        Session next=new Session(initial,process);
        if(session!=null){session.identity.requireSame(initial);if(!session.process.equals(process))throw new SecurityException("Process owner changed");}
        session=next;pending=null;
    }
    /** Previously authenticated owner, including the window before ActivityThread publishes its bind. */
    public static String preparedPackageName() {
        // beforeBind publishes session before clearing pending.
        BmsInstallationIdentity prepared = pending;
        Session current = session;
        BmsInstallationIdentity identity = current == null ? prepared : current.identity;
        return identity == null ? null : identity.packageName;
    }

    public static BmsInstallationIdentity principal() {
        return principal(GmsM403Flags.anyEnabled());
    }
    public static BmsInstallationIdentity principal(boolean m403Enabled) {
        Session s=session;BmsInstallationIdentity identity=s==null?pending:s.identity;
        if(identity==null||identity.uid!=Process.myUid())throw new IllegalStateException("No proven process owner");
        if(!m403Enabled)throw new IllegalStateException("M4-03 disabled");
        BmsInstallationIdentity batched = ACTIVE_PUBLISH_BATCH.get();
        if (batched != null && batched == identity) return identity;
        identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName));
        return identity;
    }
    public static Session session() {
        Session value=session;if(value==null)throw new IllegalStateException("Bind ownership unverified");
        value.requireCurrent();return value;
    }
    public static final class Session {
        public final BmsInstallationIdentity identity;
        public final int user;
        public final String process;
        private Session(BmsInstallationIdentity identity,String process) {
            this.identity=identity;this.process=process;this.user=UserHandle.getUserId(Process.myUid());
        }
        public void requireCurrent() {
            identity.requireSame(principal());
            String actual=ActivityThread.currentProcessName();
            if(actual!=null&&!actual.isEmpty()&&!actual.equals(process))throw new SecurityException("Different running process");
        }
        public void requireService(ServiceInfo info) {
            requireCurrent();
            String declared=info==null?null:info.processName;
            if(info==null||info.applicationInfo==null||!identity.packageName.equals(info.packageName)
                    ||info.applicationInfo.uid!=identity.uid||!info.enabled||!info.applicationInfo.enabled
                    ||!process.equals(declared==null||declared.isEmpty()?info.packageName:declared)) {
                throw new SecurityException("Service does not belong to the current enabled owner/process");
            }
            requireCodePath(identity,info.applicationInfo.sourceDir);
        }
    }
    private static void requireCodePath(BmsInstallationIdentity identity,String source) {
        if(source==null)throw new SecurityException("Missing installed source");
        try{
            File committed=new File(identity.codePath).getCanonicalFile(), actual=new File(source).getCanonicalFile();
            if(!actual.equals(committed)&&!committed.equals(actual.getParentFile()))throw new SecurityException("Source escaped committed codePath");
        }catch(IOException error){throw new IllegalStateException("Source identity unverified",error);}
    }
    /** M4-05 bootstrap supplies the approved implementation of the unchanged frozen interface. */
    public static synchronized void installTransport(D2HandleTransport<IBinder> installed) {
        Objects.requireNonNull(installed);
        if(installed.getClass().getClassLoader()!=D2HandleTransport.class.getClassLoader())throw new SecurityException("Transport is not framework-owned");
        if(transport!=null&&transport!=installed)throw new IllegalStateException("Transport already installed");
        transport=installed;
    }
    public static D2HandleTransport<IBinder> transport() throws IOException {
        if(!GmsM403Flags.d2())throw new IOException("D2 disabled");
        D2HandleTransport<IBinder> value=transport;
        if(value==null){
            // Runtime entry supplied by M4-01; only its frozen interface is a source dependency here.
            try {
                Class<?> entry=Class.forName("adapter.activity.D2AndroidHandleTransport",true,D2HandleTransport.class.getClassLoader());
                Object supplied=entry.getMethod("get").invoke(null);
                if(!(supplied instanceof D2HandleTransport<?>))throw new IOException("D2 runtime entry returned another type");
                @SuppressWarnings("unchecked") D2HandleTransport<IBinder> approved=(D2HandleTransport<IBinder>)supplied;
                installTransport(approved);value=transport;
            }catch(ReflectiveOperationException|LinkageError failure){throw new IOException("M4-01 runtime entry unavailable",failure);}
        }
        return value;
    }
}
