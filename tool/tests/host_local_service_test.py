#!/usr/bin/env python3
"""Exercise production service bookkeeping with isolated host-only Android doubles.

These doubles never enter the product classpath or jar. This behavioral test does
not replace compilation against real AOSP AIDL or later on-device lifecycle tests.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run on ECS: python3 tool/tests/host_local_service_test.py
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[2]


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_local_service_test.py')   # a JDK that runs here, else SKIP (T121)


JDK = jdk_bin()
SOURCES = {
    'android/os/IBinder.java': 'package android.os; public interface IBinder {}',
    'android/os/Binder.java': 'package android.os; public class Binder implements IBinder {}',
    'android/os/RemoteException.java': 'package android.os; public class RemoteException extends Exception {}',
    'android/app/IBinderSession.java': 'package android.app; public interface IBinderSession {}',
    'android/content/ComponentName.java': '''
        package android.content;
        public final class ComponentName {
            final String pkg, cls;
            public ComponentName(String p, String c) { pkg=p; cls=c; }
            public String getPackageName() { return pkg; }
            public String getClassName() { return cls; }
            public String flattenToShortString() { return pkg+"/"+cls; }
            public boolean equals(Object o) { return o instanceof ComponentName c && pkg.equals(c.pkg) && cls.equals(c.cls); }
            public int hashCode() { return java.util.Objects.hash(pkg,cls); }
        }
    ''',
    'android/content/Intent.java': '''
        package android.content;
        public class Intent {
            final String action;
            public Intent(String a) { action=a; }
            public Intent(Intent i) { action=i.action; }
            public String getAction() { return action; }
            public static final class FilterComparison {
                final String action;
                public FilterComparison(Intent i) { action=i.action; }
                public boolean equals(Object o) { return o instanceof FilterComparison f && java.util.Objects.equals(action,f.action); }
                public int hashCode() { return java.util.Objects.hashCode(action); }
            }
        }
    ''',
    'android/content/pm/ServiceInfo.java': 'package android.content.pm; public class ServiceInfo {}',
    'android/content/pm/ParceledListSlice.java': '''
        package android.content.pm;
        public class ParceledListSlice<T> { public ParceledListSlice(java.util.List<T> list) {} }
    ''',
    'android/app/ServiceStartArgs.java': '''
        package android.app;
        public class ServiceStartArgs { public ServiceStartArgs(boolean removed,int id,int flags,android.content.Intent intent) {} }
    ''',
    'android/app/IServiceConnection.java': '''
        package android.app;
        import android.os.*; import android.content.ComponentName;
        public interface IServiceConnection {
            IBinder asBinder();
            void connected(ComponentName name, IBinder service, IBinderSession session, boolean dead) throws RemoteException;
        }
    ''',
    'android/app/IApplicationThread.java': '''
        package android.app;
        import android.os.*; import android.content.*; import android.content.pm.*;
        public interface IApplicationThread {
            void scheduleCreateService(IBinder token, ServiceInfo info, Object compat, int state) throws Exception;
            void scheduleBindService(IBinder token, IBinder binding, Intent intent, boolean rebind, int state, long seq) throws Exception;
            void scheduleUnbindService(IBinder token, IBinder binding, Intent intent) throws Exception;
            void scheduleStopService(IBinder token) throws Exception;
            void scheduleServiceArgs(IBinder token, ParceledListSlice<ServiceStartArgs> args) throws Exception;
        }
    ''',
    'android/app/ActivityThread.java': '''
        package android.app;
        public class ActivityThread {
            public static final int SERVICE_DONE_EXECUTING_UNBIND=4;
            public static IApplicationThread thread;
            public static ActivityThread currentActivityThread() { return new ActivityThread(); }
            public IApplicationThread getApplicationThread() { return thread; }
        }
    ''',
    'adapter/core/AdapterLog.java': '''
        package adapter.core;
        public class AdapterLog {
            public static void d(String t,String m) {} public static void i(String t,String m) {}
            public static void w(String t,String m) {} public static void e(String t,String m) {}
            public static void e(String t,String m,Throwable e) {}
        }
    ''',
    'adapter/activity/LocalServiceHostTest.java': '''
        package adapter.activity;
        import android.app.*; import android.os.*; import android.content.*; import android.content.pm.*;
        import java.util.*;

        public class LocalServiceHostTest {
            static void check(boolean ok,String message) { if(!ok) throw new AssertionError(message); }
            static final ComponentName COMP=new ComponentName("pkg","Svc");
            static final ServiceInfo INFO=new ServiceInfo();
            record Bind(IBinder service,IBinder binding,Intent intent,boolean rebind) {}
            static class ThreadDouble implements IApplicationThread {
                List<Bind> binds=new ArrayList<>(), unbinds=new ArrayList<>();
                int creates,stops; String failAction;
                public void scheduleCreateService(IBinder t,ServiceInfo i,Object c,int s) { creates++; }
                public void scheduleBindService(IBinder t,IBinder b,Intent i,boolean r,int s,long seq) throws Exception {
                    if(Objects.equals(i.getAction(),failAction)) throw new Exception("injected bind failure");
                    binds.add(new Bind(t,b,i,r));
                }
                public void scheduleUnbindService(IBinder t,IBinder b,Intent i) { unbinds.add(new Bind(t,b,i,false)); }
                public void scheduleStopService(IBinder t) { stops++; }
                public void scheduleServiceArgs(IBinder t,ParceledListSlice<ServiceStartArgs> a) {}
            }
            static class Connection implements IServiceConnection {
                IBinder token=new Binder(); List<IBinder> services=new ArrayList<>();
                public IBinder asBinder() { return token; }
                public void connected(ComponentName n,IBinder s,IBinderSession session,boolean dead) {
                    check(session==null,"no fabricated BinderSession");
                    check(!dead,"successful binding marked dead"); services.add(s);
                }
            }
            record Fixture(LocalServiceManager manager,ThreadDouble thread) {}
            static Fixture fixture() throws Exception {
                ServiceConnectionRegistry.getInstance().disconnectAll();
                var ctor=LocalServiceManager.class.getDeclaredConstructor(); ctor.setAccessible(true);
                ThreadDouble thread=new ThreadDouble(); ActivityThread.thread=thread;
                return new Fixture(ctor.newInstance(),thread);
            }
            static void bind(Fixture f,String action,Connection c) {
                check(f.manager.bindLocalService(new Intent(action),c,COMP,INFO)==1,"bind rejected");
            }
            static void publish(Fixture f,int index,IBinder binder) {
                Bind b=f.thread.binds.get(index); f.manager.publishService(b.service,b.binding,binder);
            }
            static void unbind(Fixture f,Connection c) {
                var ids=ServiceConnectionRegistry.getInstance().unregisterConnections(c);
                check(!ids.isEmpty(),"connection was lost");
                for(int id:ids) check(f.manager.unbindLocalService(id),"binding was lost");
            }
            public static void main(String[] args) throws Exception {
                Fixture f=fixture(); Connection a=new Connection(),b=new Connection();
                bind(f,"a",a); bind(f,"a",b);
                check(f.thread.binds.size()==1 && f.thread.creates==1,"duplicate service/onBind");
                IBinder value=new Binder(); publish(f,0,value);
                check(a.services.equals(List.of(value)) && b.services.equals(List.of(value)),"shared binding not published");
                Connection cached=new Connection(); bind(f,"a",cached);
                check(cached.services.equals(List.of(value)) && f.thread.binds.size()==1,"cached binder not reused");
                System.out.println("PASS same Intent shares one binding and cached binder");

                f=fixture(); a=new Connection(); b=new Connection(); bind(f,"a",a); bind(f,"b",b);
                check(f.thread.binds.get(0).binding!=f.thread.binds.get(1).binding,"Intent tokens conflated");
                publish(f,0,value); check(a.services.size()==1 && b.services.isEmpty(),"cross-Intent binder leak");
                publish(f,1,null); check(b.services.size()==1 && b.services.get(0)==null,"null binding lost");
                System.out.println("PASS Intent separation and null binder");

                f=fixture(); a=new Connection(); bind(f,"a",a); bind(f,"b",a);
                unbind(f,a); check(f.thread.unbinds.size()==2 && f.thread.stops==0,"multi-bind cleanup premature");
                IBinder service=f.thread.binds.get(0).service;
                f.manager.serviceDoneExecuting(service,4); check(f.thread.stops==0,"destroyed before second ack");
                f.manager.serviceDoneExecuting(service,4); check(f.thread.stops==1,"onUnbind(false) never destroyed");
                System.out.println("PASS one connection removes all bindings; false-unbind waits for all acknowledgements");

                f=fixture(); f.manager.startLocalService(new Intent("start"),COMP,INFO);
                a=new Connection(); bind(f,"a",a); publish(f,0,value); unbind(f,a);
                Bind original=f.thread.binds.get(0); f.manager.unbindFinished(original.service,original.binding);
                b=new Connection(); bind(f,"a",b);
                check(f.thread.binds.size()==2 && f.thread.binds.get(1).rebind,"onRebind not dispatched");
                check(f.thread.binds.get(1).binding==original.binding && b.services.get(0)==value,"rebind identity changed");
                check(f.thread.stops==0,"started service destroyed");
                System.out.println("PASS true-unbind retains binder identity and dispatches rebind");

                f=fixture(); a=new Connection(); bind(f,"a",a); publish(f,0,value); unbind(f,a);
                b=new Connection(); bind(f,"a",b); original=f.thread.binds.get(0);
                f.manager.unbindFinished(original.service,original.binding);
                check(f.thread.binds.size()==2 && f.thread.binds.get(1).rebind && f.thread.stops==0,"unbind/rebind race");
                System.out.println("PASS bind arriving before unbind acknowledgement");

                f=fixture(); a=new Connection(); bind(f,"a",a); f.thread.failAction="bad";
                check(f.manager.bindLocalService(new Intent("bad"),a,COMP,INFO)==0,"failed bind reported success");
                publish(f,0,value); check(a.services.size()==1,"rollback removed another live binding");
                check(ServiceConnectionRegistry.getInstance().unregisterConnections(a).size()==1,"rollback leaked connection");
                System.out.println("PASS failure rollback preserves other bindings");

                f=fixture(); a=new Connection(); bind(f,"a",a);
                Bind one=f.thread.binds.get(0); boolean rejected=false;
                try { f.manager.publishService(one.service,new Binder(),value); }
                catch(IllegalArgumentException expected) { rejected=true; }
                check(rejected && a.services.isEmpty(),"unknown bind token accepted");
                System.out.println("PASS invalid binding token rejected");
            }
        }
    ''',
}

with tempfile.TemporaryDirectory(prefix='local-service-host-') as temp:
    work = Path(temp)
    sources = []
    for name, data in SOURCES.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(data), encoding='utf-8')
        sources.append(path)
    sources += [ROOT / f'src/framework/app-bridge/activity/java/{name}.java'
                for name in ('LocalServiceManager', 'ServiceConnectionRegistry')]
    output = work / 'classes'
    subprocess.run([str(JDK / 'javac'), '--release', '17', '-d', str(output), *map(str, sources)], check=True)
    subprocess.run([str(JDK / 'java'), '-ea', '-cp', str(output), 'adapter.activity.LocalServiceHostTest'], check=True)
