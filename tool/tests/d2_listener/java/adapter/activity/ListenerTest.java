package adapter.activity;
import adapter.contentprovider.GmsProviderRuntime;
import android.app.ActivityThread;
import java.io.*;import java.net.*;import java.nio.file.*;import java.util.*;import java.util.concurrent.*;
public final class ListenerTest {
    static Path out;
    static void check(boolean b,String message){if(!b)throw new AssertionError("CONTRACT "+message);}
    interface Action {void run() throws Exception;}
    static void rejected(Action action,String reason)throws Exception {
        boolean denied=false;try{action.run();}catch(IOException|IllegalStateException|SecurityException expected){denied=true;}
        check(denied,reason);
    }
    static void configure(String process)throws Exception {
        HostFacts.process=process;
        Path apk=Files.createTempFile(out,"installed-",".apk");HostFacts.apk=apk.toString();
    }
    static void awaitAcceptUser()throws Exception {
        java.lang.reflect.Field active=D2RemoteServiceBindings.class.getDeclaredField("activeListener");active.setAccessible(true);
        D2UnixSocket listener=(D2UnixSocket)active.get(null);
        java.lang.reflect.Field users=D2UnixSocket.class.getDeclaredField("users");users.setAccessible(true);
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(2);
        for(;;){synchronized(listener){if(users.getInt(listener)>0)return;}if(System.nanoTime()>=deadline)throw new AssertionError("CONTRACT native accept user readiness");Thread.yield();}
    }
    static void publish(){GmsProviderRuntime.publish("test.authority",HostFacts.holder());}
    static Object endpoints()throws Exception{java.lang.reflect.Field f=D2AndroidHandleTransport.class.getDeclaredField("endpoints");f.setAccessible(true);return f.get(D2AndroidHandleTransport.get());}
    static Map<Object,Map<Object,Object>> endpointSnapshot()throws Exception{
        Object lock=endpoints();Map<Object,Map<Object,Object>> result=new HashMap<>();
        synchronized(lock){for(Map.Entry<?,?> entry:((Map<?,?>)lock).entrySet()){
            Map<Object,Object> values=new HashMap<>();values.putAll((Map<?,?>)entry.getValue());result.put(entry.getKey(),values);
        }}return result;
    }
    static Map<?,?> publicationSnapshot()throws Exception{
        java.lang.reflect.Field f=GmsProviderRuntime.class.getDeclaredField("publications");f.setAccessible(true);
        return new HashMap<>((Map<?,?>)f.get(null));
    }
    static int endpointCount()throws Exception{Object lock=endpoints();synchronized(lock){int n=0;for(Object entries:((Map<?,?>)lock).values())n+=((Map<?,?>)entries).size();return n;}}
    static void awaitBlockedOn(Thread t,Object monitor)throws Exception{awaitBlockedBy(t,monitor,Thread.currentThread().getId(),"publication reached endpoint monitor");}
    static void awaitBlockedBy(Thread t,Object monitor,long owner,String message)throws Exception{
        long end=System.nanoTime()+TimeUnit.SECONDS.toNanos(2);
        for(;;){java.lang.management.ThreadInfo i=java.lang.management.ManagementFactory.getThreadMXBean().getThreadInfo(t.getId());
            if(i!=null&&i.getThreadState()==Thread.State.BLOCKED&&i.getLockInfo()!=null&&i.getLockInfo().getIdentityHashCode()==System.identityHashCode(monitor)&&i.getLockOwnerId()==owner)return;
            if(!t.isAlive()||System.nanoTime()>=end)throw new AssertionError("CONTRACT "+message);Thread.yield();}
    }
    static D2HandleTransport.Registration registerDirect()throws IOException{return registerDirect("test.authority");}
    static D2HandleTransport.Registration registerDirect(String component)throws IOException{
        D2ServiceRouter.Target target=new D2ServiceRouter.Target(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),component,HostFacts.process,true,null);
        return D2AndroidHandleTransport.get().register(D2HandleTransport.Kind.PROVIDER,target,(caller,peer,action)->{throw new AssertionError("CONTRACT registration invoked endpoint factory");});
    }
    static D2UnixSocket activeListener()throws Exception{
        java.lang.reflect.Field f=D2RemoteServiceBindings.class.getDeclaredField("activeListener");f.setAccessible(true);
        synchronized(D2RemoteServiceBindings.class){return (D2UnixSocket)f.get(null);}
    }
    static void exitAcceptLoop(D2UnixSocket listener)throws Exception{
        check(listener.closeListenerAndAwait(),"original accept descriptor closed");
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(2);
        while(D2RemoteServiceBindings.isListening()&&System.nanoTime()<deadline)Thread.yield();
        check(!D2RemoteServiceBindings.isListening()&&activeListener()==null,"real accept failure cleared original listener");
    }
    static D2HandleTransport.EndpointFactory<android.os.IBinder> providerFactory()throws Exception{
        Object lock=endpoints();Object registration;
        synchronized(lock){registration=((Map<?,?>)((Map<?,?>)lock).get(D2HandleTransport.Kind.PROVIDER)).get("test.authority");}
        java.lang.reflect.Field f=registration.getClass().getDeclaredField("factory");f.setAccessible(true);
        @SuppressWarnings("unchecked") D2HandleTransport.EndpointFactory<android.os.IBinder> factory=(D2HandleTransport.EndpointFactory<android.os.IBinder>)f.get(registration);
        return factory;
    }
    static void useProvider(D2HandleTransport.EndpointFactory<android.os.IBinder> factory)throws IOException{
        try(D2HandleTransport.Endpoint<android.os.IBinder> e=factory.open(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),new D2ServiceRouter.Peer(HostFacts.ownUid,android.os.Process.myPid()),"test.authority")){e.handle();}
    }
    static final class Child implements AutoCloseable {
        final Process process;final BufferedReader reader;
        Child(String name)throws Exception {
            List<String> argv=List.of(System.getProperty("java.home")+"/bin/java","-Dd2.native="+System.getProperty("d2.native"),"-Dfixture.pkg="+HostFacts.pkg,"-cp",System.getProperty("java.class.path"),ListenerTest.class.getName(),"child",out.toString(),HostFacts.process,name);
            Files.writeString(out.resolve("child.argv"),argv.toString()+"\n");
            ProcessBuilder builder=new ProcessBuilder(argv);builder.redirectError(out.resolve("child.stderr").toFile());process=builder.start();
            reader=new BufferedReader(new InputStreamReader(process.getInputStream()));
            check("READY".equals(line()),"incumbent ready");
        }
        String line()throws Exception {String s=reader.readLine();if(s!=null)Files.writeString(out.resolve("child.stdout"),s+"\n",StandardOpenOption.CREATE,StandardOpenOption.APPEND);return s;}
        void command()throws Exception {process.getOutputStream().write(10);process.getOutputStream().flush();}
        public void close()throws Exception {
            if(process.isAlive()){process.getOutputStream().close();if(!process.waitFor(3,TimeUnit.SECONDS)){process.destroy();if(!process.waitFor(2,TimeUnit.SECONDS)){process.destroyForcibly();process.waitFor();}}}
            for(String s;(s=line())!=null;){}
            Files.writeString(out.resolve("child.rc"),process.exitValue()+"\n");
            check(process.exitValue()==0,"incumbent exited cleanly");
        }
    }
    static void child(String mode)throws Exception {
        D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);
        check(D2RemoteServiceBindings.isListening(),"incumbent listener ready");
        System.out.println("READY");System.out.flush();
        if(System.in.read()!=10)return;
        if(mode.equals("release"))Thread.sleep(50);
        HostFacts.terminate(false,false);
        check(!D2RemoteServiceBindings.isListening(),"incumbent stop releases listener");
        Thread.sleep(25);
        try(java.util.stream.Stream<Path> fds=Files.list(Path.of("/proc/self/fd"))){fds.forEach(p->{try{System.err.println("FD_AFTER_STOP "+p+" "+Files.readSymbolicLink(p));}catch(IOException ignored){}});}
        System.out.println("RELEASED");System.out.flush();
        while(System.in.read()!=-1){}
    }
    static D2ListenerRetry.Operations ops(String address,D2ListenerRetry.Owner owner,int[] attempts) {
        return new D2ListenerRetry.Operations(){
            public D2UnixSocket bind()throws IOException{attempts[0]++;return D2UnixSocket.listen(address);}
            public void verify(long deadline)throws IOException{try(D2UnixSocket incumbent=D2UnixSocket.connect(address,deadline)){owner.verify(incumbent);}}
        };
    }
    public static void main(String[] args)throws Exception {
        String test=args[0];if(test.equals("core")){HostFacts.pkg="com.google.android.gms";HostFacts.members=List.of(HostFacts.pkg);HostFacts.strictAllow=false;}out=Path.of(args[1]);Files.createDirectories(out);
        configure(test.equals("child")?args[2]:HostFacts.pkg+":host-"+UUID.randomUUID());
        if(test.equals("child")){child(args[3]);return;}
        String address=D2SocketTransport.address(HostFacts.ownUid,HostFacts.process);
        Throwable primary=null;
        try {
            if(test.equals("identity-opaque")) {
                HostFacts.productionLoop=true;
                Object identity=D2RemoteServiceBindings.class.getMethod("startAndGetListenerIdentity",android.app.Application.class,String.class).invoke(null,ActivityThread.currentApplication(),HostFacts.process);
                check(identity!=null&&!(identity instanceof AutoCloseable)&&(Boolean)D2RemoteServiceBindings.class.getMethod("isCurrentListener",Object.class).invoke(null,identity),"listener identity is opaque and current");
            } else if(test.equals("register-generation")||test.equals("publish-generation")) {
                boolean provider=test.equals("publish-generation");HostFacts.productionLoop=true;
                D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);awaitAcceptUser();
                D2UnixSocket original=activeListener();Object lock=endpoints();Throwable[] failed={null};
                D2HandleTransport.Registration[] old={null},replacement={null};HostFacts.pausePublication=provider;
                Thread pending=new Thread(()->{try{if(provider)publish();else old[0]=registerDirect();}catch(Throwable e){failed[0]=e;}});pending.setDaemon(true);
                try{
                    if(provider){
                        pending.start();check(HostFacts.registrationCommitted.await(2,TimeUnit.SECONDS),"old publication registered before listener replacement");
                        exitAcceptLoop(original);replacement[0]=registerDirect("replacement.authority");
                        check(D2RemoteServiceBindings.isListening()&&activeListener()!=original,"replacement listener actually started");
                        HostFacts.releasePublication.countDown();
                    }else{
                        synchronized(lock){
                            pending.start();awaitBlockedOn(pending,lock);exitAcceptLoop(original);
                            replacement[0]=registerDirect("replacement.authority");
                            check(D2RemoteServiceBindings.isListening()&&activeListener()!=original,"replacement listener actually started");
                        }
                    }
                    pending.join(2000);
                    check(!pending.isAlive()&&(provider?failed[0] instanceof IllegalStateException:failed[0] instanceof IOException)&&old[0]==null&&endpointCount()==1&&GmsProviderRuntime.publicationCount()==0,provider?"publication cannot commit across listener replacement":"registration cannot commit across listener replacement");
                }finally{HostFacts.releasePublication.countDown();pending.join(2000);if(old[0]!=null)old[0].close();if(replacement[0]!=null)replacement[0].close();}
            } else if(test.equals("publish-before-register-generation")) {
                HostFacts.productionLoop=true;D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);awaitAcceptUser();
                D2UnixSocket original=activeListener();Throwable[] failed={null};D2HandleTransport.Registration[] replacement={null};
                HostFacts.pauseBeforeRegister=true;
                Thread pending=new Thread(()->{try{publish();}catch(Throwable e){failed[0]=e;}});pending.setDaemon(true);pending.start();
                try{
                    check(HostFacts.beforeRegisterRead.await(2,TimeUnit.SECONDS),"old publication captured identity before register");
                    exitAcceptLoop(original);replacement[0]=registerDirect("replacement.authority");
                    check(D2RemoteServiceBindings.isListening()&&activeListener()!=original,"replacement listener actually started");
                    int writesBefore=HostFacts.endpointWrites,publicationsBefore=HostFacts.publicationWrites;
                    Map<Object,Map<Object,Object>> endpointsBefore=endpointSnapshot();Map<?,?> publishedBefore=publicationSnapshot();
                    HostFacts.releaseBeforeRegister.countDown();pending.join(2000);
                    check(!pending.isAlive()&&failed[0] instanceof IllegalStateException&&HostFacts.endpointWrites==writesBefore
                            &&HostFacts.publicationWrites==publicationsBefore&&endpointSnapshot().equals(endpointsBefore)&&publicationSnapshot().equals(publishedBefore)
                            &&((D2AndroidHandleTransport)D2AndroidHandleTransport.get()).lookup(D2HandleTransport.Kind.PROVIDER,"test.authority")==null&&HostFacts.providerHandles==0,
                            "publication identity reaches endpoint commit unchanged");
                }finally{HostFacts.releaseBeforeRegister.countDown();pending.join(2000);if(replacement[0]!=null)replacement[0].close();}
            } else if(test.equals("failed-provider")) {
                HostFacts.pausePublication=true;Throwable[] failed={null};
                Thread publisher=new Thread(()->{try{publish();}catch(Throwable e){failed[0]=e;}});publisher.setDaemon(true);publisher.start();
                D2HandleTransport.EndpointFactory<android.os.IBinder> factory;
                try{check(HostFacts.registrationCommitted.await(2,TimeUnit.SECONDS),"failed publication reached registered endpoint");factory=providerFactory();D2RemoteServiceBindings.stop();}
                finally{HostFacts.releasePublication.countDown();publisher.join(2000);}
                check(!publisher.isAlive()&&failed[0] instanceof IllegalStateException,"publication rollback completed");
                boolean denied=false;try{useProvider(factory);}catch(IOException expected){denied=true;}
                check(denied&&HostFacts.providerHandles==0,"failed publication cannot expose handle");
            } else if(test.equals("pending-success")||test.equals("precommit-provider")) {
                boolean success=test.equals("pending-success");
                HostFacts.pausePublication=success;HostFacts.pauseProviderCommit=!success;
                Throwable[] failed={null,null};
                Thread publisher=new Thread(()->{try{publish();}catch(Throwable e){failed[0]=e;}});publisher.setDaemon(true);publisher.start();
                Thread client=null;
                try{
                    check((success?HostFacts.registrationCommitted:HostFacts.providerCommitRead).await(2,TimeUnit.SECONDS),"pending request reached publication boundary");
                    D2HandleTransport.EndpointFactory<android.os.IBinder> factory=providerFactory();
                    client=new Thread(()->{try{useProvider(factory);}catch(Throwable e){failed[1]=e;}});client.setDaemon(true);client.start();
                    if(success){
                        long end=System.nanoTime()+TimeUnit.SECONDS.toNanos(1);
                        while(client.isAlive()&&client.getState()!=Thread.State.TIMED_WAITING&&System.nanoTime()<end)Thread.yield();
                        java.lang.management.ThreadInfo waiting=java.lang.management.ManagementFactory.getThreadMXBean().getThreadInfo(client.getId());
                        check(client.isAlive()&&waiting!=null&&waiting.getThreadState()==Thread.State.TIMED_WAITING&&waiting.getLockInfo()!=null&&waiting.getLockInfo().getClassName().equals("java.util.concurrent.CountDownLatch$Sync")&&HostFacts.providerHandles==0,"pending acquisition waits for publication outcome");
                        HostFacts.releasePublication.countDown();publisher.join(2000);client.join(2000);
                        check(!publisher.isAlive()&&!client.isAlive()&&failed[0]==null&&failed[1]==null&&HostFacts.providerHandles==1,"successful concurrent publish serves waiting request");
                    }else{
                        client.join(2000);
                        check(!client.isAlive()&&failed[1] instanceof IOException&&HostFacts.providerHandles==0,"precommit request cannot obtain provider");
                    }
                }finally{HostFacts.releasePublication.countDown();HostFacts.releaseProviderCommit.countDown();publisher.join(2000);if(client!=null)client.join(2000);}
            } else if(test.equals("provider-ready")) {
                publish();
                try{
                    Object lock=endpoints();Object registration;
                    synchronized(lock){registration=((Map<?,?>)((Map<?,?>)lock).get(D2HandleTransport.Kind.PROVIDER)).get("test.authority");}
                    java.lang.reflect.Field f=registration.getClass().getDeclaredField("factory");f.setAccessible(true);
                    @SuppressWarnings("unchecked") D2HandleTransport.EndpointFactory<android.os.IBinder> factory=(D2HandleTransport.EndpointFactory<android.os.IBinder>)f.get(registration);
                    try(D2HandleTransport.Endpoint<android.os.IBinder> endpoint=factory.open(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),new D2ServiceRouter.Peer(HostFacts.ownUid,android.os.Process.myPid()),"test.authority")){check(endpoint.handle()!=null&&HostFacts.providerHandles==1,"committed provider exposes handle");}
                }catch(IOException e){throw new AssertionError("CONTRACT committed provider exposes handle",e);}
            } else if(test.equals("early-provider")) {
                HostFacts.pausePublication=true;Throwable[] failed={null};Thread publisher=new Thread(()->{try{publish();}catch(Throwable e){failed[0]=e;}});publisher.setDaemon(true);publisher.start();
                boolean denied=false;
                try{
                    check(HostFacts.registrationCommitted.await(2,TimeUnit.SECONDS),"early provider reached actual registration");
                    Object lock=endpoints();Object registration;
                    synchronized(lock){registration=((Map<?,?>)((Map<?,?>)lock).get(D2HandleTransport.Kind.PROVIDER)).get("test.authority");}
                    java.lang.reflect.Field f=registration.getClass().getDeclaredField("factory");f.setAccessible(true);
                    @SuppressWarnings("unchecked") D2HandleTransport.EndpointFactory<android.os.IBinder> factory=(D2HandleTransport.EndpointFactory<android.os.IBinder>)f.get(registration);
                    try(D2HandleTransport.Endpoint<android.os.IBinder> endpoint=factory.open(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),new D2ServiceRouter.Peer(HostFacts.ownUid,android.os.Process.myPid()),"test.authority")){endpoint.handle();}
                    catch(IOException expected){denied="D2 provider publication pending".equals(expected.getMessage());}
                }finally{D2RemoteServiceBindings.stop();HostFacts.releasePublication.countDown();publisher.join(2000);}
                check(denied&&HostFacts.providerHandles==0,"uncommitted provider cannot expose handle");
            } else if(test.equals("register-linearize")||test.equals("publish-linearize")) {
                boolean provider=test.equals("publish-linearize");D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);awaitAcceptUser();
                HostFacts.pauseEndpointCommit=!provider;HostFacts.pauseProviderCommit=provider;
                Throwable[] failed={null,null};D2HandleTransport.Registration[] registered={null};
                Thread committer=new Thread(()->{try{if(provider)publish();else registered[0]=registerDirect();}catch(Throwable e){failed[0]=e;}});committer.setDaemon(true);
                Thread stopper=new Thread(()->{try{D2RemoteServiceBindings.stop();}catch(Throwable e){failed[1]=e;}});stopper.setDaemon(true);
                try{
                    committer.start();check((provider?HostFacts.providerCommitRead:HostFacts.endpointCommitRead).await(2,TimeUnit.SECONDS),"commit state read reached real map mutation boundary");
                    stopper.start();awaitBlockedBy(stopper,D2RemoteServiceBindings.class,committer.getId(),provider?"provider commit holds retirement monitor":"register commit holds retirement monitor");
                }finally{
                    HostFacts.releaseEndpointCommit.countDown();HostFacts.releaseProviderCommit.countDown();committer.join(2000);if(stopper.getState()==Thread.State.NEW)stopper.start();stopper.join(2000);if(registered[0]!=null)registered[0].close();
                }
                check(!committer.isAlive()&&!stopper.isAlive()&&failed[0]==null&&failed[1]==null,"commit-before-stop linearization completes without deadlock");
            } else if(test.equals("register-stop")) {
                D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);awaitAcceptUser();
                Object lock=endpoints();Throwable[] failure={null};D2HandleTransport.Registration[] registration={null};
                D2ServiceRouter.Target target=new D2ServiceRouter.Target(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),"test.authority",HostFacts.process,true,null);
                Thread registrar=new Thread(()->{try{registration[0]=D2AndroidHandleTransport.get().register(D2HandleTransport.Kind.PROVIDER,target,(caller,peer,action)->{throw new AssertionError("CONTRACT registration invoked endpoint factory");});}catch(Throwable e){failure[0]=e;}});registrar.setDaemon(true);
                try{
                    synchronized(lock){registrar.start();awaitBlockedOn(registrar,lock);D2RemoteServiceBindings.stop();}
                    registrar.join(2000);
                    check(!registrar.isAlive()&&failure[0] instanceof IOException&&registration[0]==null&&GmsProviderRuntime.publicationCount()==0&&endpointCount()==0,"registration cannot commit after stop");
                }finally{if(registration[0]!=null)registration[0].close();}
            } else if(test.equals("publish-stop")) {
                HostFacts.pausePublication=true;Throwable[] failure={null};Thread publisher=new Thread(()->{try{publish();}catch(Throwable e){failure[0]=e;}});publisher.setDaemon(true);publisher.start();
                try{
                    check(HostFacts.registrationCommitted.await(2,TimeUnit.SECONDS),"real registration reached provider commit boundary");
                    check(endpointCount()==1&&GmsProviderRuntime.publicationCount()==0,"registered endpoint not yet published");
                    D2RemoteServiceBindings.stop();
                }finally{HostFacts.releasePublication.countDown();}
                publisher.join(2000);
                check(!publisher.isAlive()&&failure[0] instanceof IllegalStateException&&GmsProviderRuntime.publicationCount()==0&&endpointCount()==0,"provider publication cannot commit after stop");
            } else if(test.equals("self-entry")) {
                int[] called={0};boolean kernelDenied=false;
                try(D2UnixSocket incumbent=D2UnixSocket.listen(address)){
                    try{D2ListenerRetry.listen(address,peer->{called[0]++;throw new IOException("authority reached");});}
                    catch(IOException expected){kernelDenied="D2 listener collision has an untrusted kernel peer".equals(expected.getMessage());}
                    check(kernelDenied&&called[0]==0,"self peer rejected before authority executor");
                }
            } else if(test.equals("foreign-entry")) {
                try(Child child=new Child("hold")){
                    HostFacts.ownUid++;int[] called={0};boolean kernelDenied=false;
                    try{D2ListenerRetry.listen(address,peer->{called[0]++;throw new IOException("authority reached");});}
                    catch(IOException expected){kernelDenied="D2 listener collision has an untrusted kernel peer".equals(expected.getMessage());}
                    finally{HostFacts.ownUid--;}
                    check(kernelDenied&&called[0]==0,"foreign peer rejected before authority executor");
                }
            } else if(test.equals("index-singleton")) {
                try(Child child=new Child("hold")){
                    HostFacts.members=List.of(HostFacts.pkg);HostFacts.strictAllow=false;
                    rejected(ListenerTest::publish,"unproven indexed owner cannot publish");
                    check(HostFacts.strictCalls==1&&GmsProviderRuntime.publicationCount()==0&&!D2RemoteServiceBindings.isListening(),"singleton UID index does not prove exclusive ownership");
                }
            } else if(test.equals("quota-release")) {
                HostFacts.productionLoop=true;publish();
                for(int i=0;i<24;i++) {
                    try(D2UnixSocket abandoned=D2UnixSocket.connect(address)) { /* real disconnect before HELLO */ }
                    check(HostFacts.completedHandshakes.poll(2,TimeUnit.SECONDS)!=null,"quota recycled after disconnected handshake");
                }
                D2SocketTransport transport=new D2SocketTransport(t->address,D2HandleTransport.Kind.SERVICE,"",(c,p,r)->{},(s,p,t)->()->{});
                try(D2SocketTransport.ClientHandshake pending=transport.begin(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),ListenerServices.target())) {
                    D2SocketTransport.Opened opened=pending.finish();
                    check(opened!=null,"valid publication after more than one UID quota of abandoned connections");opened.channel().close();
                }
            } else if(test.equals("closed-socket")) {
                HostFacts.holdAccepted=true;publish();
                try(D2UnixSocket client=D2UnixSocket.connect(address)) {
                    check(HostFacts.acceptReady.await(2,TimeUnit.SECONDS),"closed socket accepted while listener remains active");
                    java.lang.reflect.Field f=D2RemoteServiceBindings.class.getDeclaredField("activeListener");f.setAccessible(true);
                    D2RemoteServiceBindings.BindGate gate=new D2RemoteServiceBindings.BindGate((D2UnixSocket)f.get(null));
                    D2SocketTransport.Caller caller=new ListenerServices().authenticate(client,client.peer(),HostFacts.pkg);
                    HostFacts.accepted.close();boolean denied=false;
                    try{gate.beginServiceBind(ListenerServices.target(),caller,"",D2UnixSocket.handshakeDeadline(),r->{},HostFacts.accepted);}
                    catch(IOException expected){denied="D2 socket closed".equals(expected.getMessage());}
                    check(denied&&D2RemoteServiceBindings.isListening()&&LocalServiceManager.calls==0,"closed socket rejected before local service dispatch");
                } finally {HostFacts.releaseAccepted.countDown();}
            } else if(test.equals("local-bind-stop")) {
                HostFacts.holdAccepted=true;publish();
                try(D2UnixSocket client=D2UnixSocket.connect(address)) {
                    check(HostFacts.acceptReady.await(2,TimeUnit.SECONDS),"accepted local-bind operation socket");
                    java.lang.reflect.Field f=D2RemoteServiceBindings.class.getDeclaredField("activeListener");f.setAccessible(true);
                    D2RemoteServiceBindings.BindGate gate=new D2RemoteServiceBindings.BindGate((D2UnixSocket)f.get(null));
                    CountDownLatch validated=new CountDownLatch(1);Throwable[] failed={null};
                    D2SocketTransport.Caller identity=new ListenerServices().authenticate(client,client.peer(),HostFacts.pkg);
                    D2SocketTransport.Caller caller=new D2SocketTransport.Caller(){public D2ServiceRouter.App app(){return identity.app();}public void validate()throws IOException{identity.validate();validated.countDown();}};
                    Thread bind=new Thread(()->{try{gate.beginServiceBind(ListenerServices.target(),caller,"",D2UnixSocket.handshakeDeadline(),r->{},HostFacts.accepted);}catch(Throwable e){failed[0]=e;}});bind.setDaemon(true);
                    synchronized(LocalServiceManager.getInstance()){
                        bind.start();check(validated.await(2,TimeUnit.SECONDS),"service validated before waiting for manager");D2RemoteServiceBindings.stop();
                    }
                    bind.join(2000);check(!bind.isAlive()&&failed[0] instanceof IOException&&LocalServiceManager.calls==0,"retirement rechecked after manager wait");
                } finally{HostFacts.releaseAccepted.countDown();}
            } else if(test.equals("async-stop")) {
                HostFacts.serviceMode=true;HostFacts.pauseFinalAck=true;publish();
                D2SocketTransport transport=new D2SocketTransport(t->address,D2HandleTransport.Kind.SERVICE,"",(c,p,r)->{},(s,p,t)->()->{});
                try(D2SocketTransport.ClientHandshake pending=transport.begin(new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),ListenerServices.target())) {
                    check(HostFacts.beforeFinalAck.await(5,TimeUnit.SECONDS),"publication reached real final native ACK boundary");
                    check(HostFacts.handshakeReturned.await(5,TimeUnit.SECONDS),"production handshake handoff completed before stop");
                    D2RemoteServiceBindings.stop();HostFacts.continueAck.countDown();
                    boolean denied=false;D2SocketTransport.Opened opened=null;
                    try{opened=pending.finish();}catch(IOException expected){denied=true;}
                    if(opened!=null)opened.channel().close();
                    check(denied,"retirement closes asynchronous publication socket");
                } finally {HostFacts.continueAck.countDown();}
            } else if(test.equals("concurrent-start")) {
                HostFacts.missingApk=true;CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
                HostFacts.onFirstRead=()->{entered.countDown();try{release.await();}catch(InterruptedException e){Thread.currentThread().interrupt();}};
                Thread first=new Thread(()->D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process));first.setDaemon(true);first.start();
                check(entered.await(2,TimeUnit.SECONDS),"first lookup held before startup admission");
                android.app.Application ready=new android.app.Application(){public android.content.pm.ApplicationInfo getApplicationInfo(){android.content.pm.ApplicationInfo i=new android.content.pm.ApplicationInfo();i.sourceDir=HostFacts.apk;return i;}};
                try{D2RemoteServiceBindings.start(ready,HostFacts.process);check(D2RemoteServiceBindings.isListening(),"ready startup not blocked by another metadata RPC");}
                finally{release.countDown();first.join(2000);}
            } else if(test.equals("stop-stalled-start")) {
                HostFacts.missingApk=true;
                CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
                HostFacts.onFirstRead=()->{entered.countDown();try{release.await();}catch(InterruptedException e){Thread.currentThread().interrupt();}};
                Thread startup=new Thread(()->D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process));startup.setDaemon(true);startup.start();
                check(entered.await(2,TimeUnit.SECONDS),"startup stalled in BMS boundary");
                Thread exit=new Thread(()->HostFacts.terminate(true,false));exit.setDaemon(true);exit.start();exit.join(500);
                boolean completed=!exit.isAlive();release.countDown();startup.join(2000);exit.join(2000);
                check(completed&&HostFacts.exits==1,"security exit independent of stalled startup");
                check(!startup.isAlive()&&!D2RemoteServiceBindings.isListening(),"late startup cannot reopen retired listener");
            } else if(test.equals("stop-unverified")) {
                publish();awaitAcceptUser();java.lang.reflect.Field field=D2RemoteServiceBindings.class.getDeclaredField("activeListener");field.setAccessible(true);
                D2UnixSocket listener=(D2UnixSocket)field.get(null);
                java.lang.reflect.Method begin=D2UnixSocket.class.getDeclaredMethod("begin"),end=D2UnixSocket.class.getDeclaredMethod("end");begin.setAccessible(true);end.setAccessible(true);begin.invoke(listener);
                try {
                    rejected(D2RemoteServiceBindings::stop,"first unverified close rejected");
                    rejected(D2RemoteServiceBindings::stop,"repeat stop cannot report unverified close success");
                } finally {end.invoke(listener);}
                D2RemoteServiceBindings.stop();try(D2UnixSocket free=D2UnixSocket.listen(address)){check(free!=null,"verified late descriptor release");}
            } else if(test.equals("queued-stop")) {
                HostFacts.holdAccepted=true;publish();
                try(D2UnixSocket client=D2UnixSocket.connect(address)) {
                    check(HostFacts.acceptReady.await(2,TimeUnit.SECONDS),"real accepted socket tracked before queue hold");
                    java.lang.reflect.Field listenerField=D2RemoteServiceBindings.class.getDeclaredField("activeListener");listenerField.setAccessible(true);D2UnixSocket previousListener=(D2UnixSocket)listenerField.get(null);
                    D2RemoteServiceBindings.stop();
                    rejected(()->HostFacts.accepted.receive(),"queued accepted socket closed by retirement");
                    java.lang.reflect.Method current=D2RemoteServiceBindings.class.getDeclaredMethod("acceptOnListener",D2UnixSocket.class,D2UnixSocket.class,D2ServiceRouter.App.class,String.class,D2SocketTransport.Services.class,long.class,Runnable.class,java.util.concurrent.Executor.class,java.util.function.Consumer.class);current.setAccessible(true);
                    boolean denied=false;
                    try{current.invoke(null,previousListener,HostFacts.accepted,new D2ServiceRouter.App(HostFacts.pkg,HostFacts.ownUid),HostFacts.process,new ListenerServices(),D2UnixSocket.handshakeDeadline(),(Runnable)()->{},(java.util.concurrent.Executor)Runnable::run,null);}
                    catch(java.lang.reflect.InvocationTargetException e){denied=e.getCause() instanceof IOException&&"D2 listener retired".equals(e.getCause().getMessage());}
                    check(denied,"exact production admission rejection");
                } finally {HostFacts.releaseAccepted.countDown();}
            } else if(test.equals("budget")||test.equals("late-proof-clock")||test.equals("refused-budget")) {
                long[] clock={0};int[] binds={0};List<Long> sleeps=new ArrayList<>();
                rejected(()->D2ListenerRetry.listen(new D2ListenerRetry.Operations(){
                    public D2UnixSocket bind()throws IOException{binds[0]++;throw new BindException("busy");}
                    public void verify(long deadline)throws IOException{
                        if(test.equals("late-proof-clock"))clock[0]=TimeUnit.MILLISECONDS.toNanos(501);
                        if(test.equals("refused-budget")){clock[0]+=TimeUnit.MILLISECONDS.toNanos(100);throw new ConnectException("released");}
                    }
                },()->clock[0],m->{sleeps.add(m);clock[0]+=TimeUnit.MILLISECONDS.toNanos(m);}),"injected monotonic budget fails closed");
                if(test.equals("budget"))check(sleeps.equals(List.of(10L,20L,40L,80L,150L,150L))&&binds[0]==7,"exact retry schedule and finite attempts");
                if(test.equals("late-proof-clock"))check(sleeps.isEmpty()&&binds[0]==1,"late authority never rebinds");
                if(test.equals("refused-budget"))check(sleeps.isEmpty()&&binds[0]==5,"immediate retries share one deadline");
            } else if(test.equals("late-bind")) {
                long[] clock={0};
                rejected(()->D2ListenerRetry.listen(new D2ListenerRetry.Operations(){
                    public D2UnixSocket bind()throws IOException{D2UnixSocket s=D2UnixSocket.listen(address);clock[0]=TimeUnit.MILLISECONDS.toNanos(501);return s;}
                    public void verify(long d){throw new AssertionError("CONTRACT late bind probed");}
                },()->clock[0],m->{}),"late successful bind denied");
                try(D2UnixSocket free=D2UnixSocket.listen(address)){check(free!=null,"late bind closed its descriptor");}
            } else if(test.equals("off")) {
                HostFacts.enabled=false;D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);
                check(!D2RemoteServiceBindings.isListening()&&HostFacts.bmsReads==0,"OFF no listener or authority work");
                try(D2UnixSocket free=D2UnixSocket.listen(address)){check(free!=null,"OFF leaves address free");}
            } else if(test.equals("other")) {
                int[] probes={0};rejected(()->D2ListenerRetry.listen(new D2ListenerRetry.Operations(){
                    public D2UnixSocket bind()throws IOException{throw new IOException("Permission denied");}
                    public void verify(long d){probes[0]++;}
                },System::nanoTime,m->{throw new AssertionError("CONTRACT non-bind error slept");}),"non-bind error denied");
                check(probes[0]==0,"non-bind error never probed");
                rejected(()->D2UnixSocket.listen("@"+"x".repeat(200)),"native non-bind error denied");
            } else if(test.equals("stop")||test.equals("security-stop")||test.equals("stop-error")) {
                publish();awaitAcceptUser();check(GmsProviderRuntime.publicationCount()==1&&D2RemoteServiceBindings.isListening(),"publication before exit");
                HostFacts.missingClass=test.equals("stop-error");
                HostFacts.terminate(test.equals("security-stop"),false);
                check(HostFacts.exits==1,"native exit not blocked by shutdown failure");
                if(!HostFacts.missingClass){
                    check(!D2RemoteServiceBindings.isListening(),"native callback closes listener");
                    try(D2UnixSocket successor=D2UnixSocket.listen(address)){check(successor!=null,"stop unbound address before process exit");}
                    catch(IOException e){throw new AssertionError("CONTRACT stop unbound address before process exit",e);}
                    D2RemoteServiceBindings.start(ActivityThread.currentApplication(),HostFacts.process);
                    check(!D2RemoteServiceBindings.isListening(),"retiring process cannot reopen");
                }
            } else if(test.equals("different")) {
                try(D2UnixSocket a=D2UnixSocket.listen(address);D2UnixSocket b=D2UnixSocket.listen(D2SocketTransport.address(HostFacts.ownUid,HostFacts.process+":child"))){check(a!=null&&b!=null,"different process names coexist");}
            } else if(test.equals("interrupt")) {
                Thread.currentThread().interrupt();rejected(()->D2ListenerRetry.listen(address,s->{}),"interrupted admission denied");check(Thread.interrupted(),"interrupt retained");
            } else try(Child child=new Child((test.equals("release")||test.equals("shared-allowed")||test.equals("shared-generation"))?"release":"hold")) {
                if(test.equals("release")||test.equals("shared-allowed")) {
                    if(test.equals("shared-allowed")){HostFacts.members=List.of(HostFacts.pkg,"other.package");HostFacts.strictAllow=true;}
                    HostFacts.onFirstRead=()->{try{child.command();}catch(Exception e){throw new IllegalStateException(e);}};
                    long start=System.nanoTime();
                    try {publish();}catch(Throwable e){throw new AssertionError("CONTRACT collision retry reaches publication",e);}
                    long elapsed=System.nanoTime()-start;
                    check(GmsProviderRuntime.publicationCount()==1&&D2RemoteServiceBindings.isListening(),"retry reaches real register and publication");
                    check(elapsed<TimeUnit.MILLISECONDS.toNanos(500),"retry within500ms");
                    if(test.equals("shared-allowed"))check(HostFacts.strictCalls>0,"shared UID positive uses strict authority");
                    System.out.println("elapsed_ns="+elapsed);check("RELEASED".equals(child.line()),"old process closed listener");
                } else if(test.equals("refused")) {
                    int[] attempts={0},sleeps={0};
                    D2ListenerRetry.Operations operations=new D2ListenerRetry.Operations(){
                        public D2UnixSocket bind()throws IOException{attempts[0]++;return D2UnixSocket.listen(address);}
                        public void verify(long deadline)throws IOException {
                            try{child.command();check("RELEASED".equals(child.line()),"release between bind and probe");}
                            catch(IOException e){throw e;}catch(Exception e){throw new IOException(e);}
                            try(D2UnixSocket incumbent=D2UnixSocket.connect(address,deadline)){throw new AssertionError("CONTRACT released listener connected");}
                        }
                    };
                    try(D2UnixSocket successor=D2ListenerRetry.listen(operations,System::nanoTime,m->sleeps[0]++)){check(successor!=null&&attempts[0]==2&&sleeps[0]==0,"refused probe immediately rebinds");}
                } else if(test.equals("foreign")||test.equals("self")) {
                    int[] attempts={0},sleeps={0};
                    rejected(()->D2ListenerRetry.listen(ops(address,s->D2ListenerOwner.require(s,HostFacts.pkg,HostFacts.process,
                        HostFacts.ownUid+(test.equals("foreign")?1:0),test.equals("self")?(int)child.process.pid():android.os.Process.myPid()),attempts),System::nanoTime,m->{sleeps[0]++;throw new AssertionError("CONTRACT untrusted peer slept");}),"untrusted peer denied");
                    check(attempts[0]==1&&sleeps[0]==0&&HostFacts.bmsReads==0,"untrusted peer zero retries and authority queries");
                } else {
                    if(test.equals("shared")||test.equals("late-proof")){HostFacts.members=List.of(HostFacts.pkg,"another.package");HostFacts.slowProof=test.equals("late-proof");HostFacts.strictAllow=false;}
                    if(test.equals("generation"))HostFacts.drift=true;
                    if(test.equals("shared-generation")){
                        HostFacts.members=List.of(HostFacts.pkg,"other.package");HostFacts.strictAllow=true;
                        HostFacts.afterStrict=()->HostFacts.drift=true;
                        HostFacts.onFirstRead=()->{try{child.command();}catch(Exception e){throw new IllegalStateException(e);}};
                    }
                    if(test.equals("members-unknown"))HostFacts.members=List.of();
                    long start=System.nanoTime();rejected(ListenerTest::publish,"timeout/unknown must reject publication");long elapsed=System.nanoTime()-start;
                    check(GmsProviderRuntime.publicationCount()==0&&!D2RemoteServiceBindings.isListening(),"failure has no false publication/listener");
                    if(test.equals("shared")||test.equals("core"))check(HostFacts.strictCalls==1,"shared UID strictly verified once, no UID fallback");
                    if(test.equals("generation")||test.equals("shared-generation"))check(HostFacts.bmsReads==2,"generation revalidated before waiting");
                    if(test.equals("timeout"))check(elapsed>=TimeUnit.MILLISECONDS.toNanos(400)&&elapsed<TimeUnit.MILLISECONDS.toNanos(700),"bounded collision failure");
                    if(test.equals("late-proof"))check(elapsed<TimeUnit.MILLISECONDS.toNanos(700),"blocking authority cannot extend retry window");
                    System.out.println("elapsed_ns="+elapsed+" strict_calls="+HostFacts.strictCalls);
                }
            }
            System.out.println("LISTENER_PASS "+test);
        } catch(Exception|Error failure) {
            primary=failure;throw failure;
        } finally {
            try{D2RemoteServiceBindings.stop();}
            catch(RuntimeException|Error cleanup){if(primary!=null)primary.addSuppressed(cleanup);else throw cleanup;}
        }
    }
}
