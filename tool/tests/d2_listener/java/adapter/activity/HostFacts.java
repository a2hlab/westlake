package adapter.activity;
import java.util.*;import java.io.*;import android.app.*;
public final class HostFacts {
    static {System.load(System.getProperty("d2.native"));}
    public static String pkg=System.getProperty("fixture.pkg","com.google.android.calendar"),process=pkg,apk;
    public static int ownUid=uid(),strictCalls,bmsReads,exits;
    public static boolean enabled=true,strictAllow=true,missingClass,slowProof,drift;
    public static List<String> members=List.of(pkg);
    public static Runnable onFirstRead,afterStrict;
    public static volatile boolean pausePublication,pauseEndpointCommit,pauseProviderCommit;
    public static int providerHandles;
    public static volatile int endpointWrites,publicationWrites;
    public static volatile boolean pauseBeforeRegister;
    public static final java.util.concurrent.CountDownLatch beforeRegisterRead=new java.util.concurrent.CountDownLatch(1),releaseBeforeRegister=new java.util.concurrent.CountDownLatch(1);
    public static void beforeProviderRegister(){pause(pauseBeforeRegister,beforeRegisterRead,releaseBeforeRegister);}
    public static final java.util.concurrent.CountDownLatch endpointCommitRead=new java.util.concurrent.CountDownLatch(1),releaseEndpointCommit=new java.util.concurrent.CountDownLatch(1),providerCommitRead=new java.util.concurrent.CountDownLatch(1),releaseProviderCommit=new java.util.concurrent.CountDownLatch(1);
    private static void pause(boolean enabled,java.util.concurrent.CountDownLatch entered,java.util.concurrent.CountDownLatch release){if(enabled){entered.countDown();try{release.await();}catch(InterruptedException e){Thread.currentThread().interrupt();throw new IllegalStateException(e);}}}
    public static void beforeEndpointCommit(){pause(pauseEndpointCommit,endpointCommitRead,releaseEndpointCommit);}
    public static void beforeProviderCommit(){pause(pauseProviderCommit,providerCommitRead,releaseProviderCommit);}
    public static final java.util.concurrent.CountDownLatch registrationCommitted=new java.util.concurrent.CountDownLatch(1),releasePublication=new java.util.concurrent.CountDownLatch(1);
    public static void afterRegistration(){if(pausePublication){registrationCommitted.countDown();try{releasePublication.await();}catch(InterruptedException e){Thread.currentThread().interrupt();throw new IllegalStateException(e);}}}
    public static boolean missingApk;
    public static boolean productionLoop;
    public static final java.util.concurrent.BlockingQueue<Boolean> completedHandshakes=new java.util.concurrent.LinkedBlockingQueue<>();
    public static volatile boolean holdAccepted,serviceMode,pauseFinalAck;
    public static final java.util.concurrent.CountDownLatch handshakeReturned=new java.util.concurrent.CountDownLatch(1);
    public static final java.util.concurrent.CountDownLatch beforeFinalAck=new java.util.concurrent.CountDownLatch(1),continueAck=new java.util.concurrent.CountDownLatch(1);
    public static void beforeSend(byte[] frame) {
        if(pauseFinalAck&&frame.length==24&&java.nio.ByteBuffer.wrap(frame).order(java.nio.ByteOrder.LITTLE_ENDIAN).getShort(6)==D2Frame.HELLO_ACK){
            beforeFinalAck.countDown();try{continueAck.await();}catch(InterruptedException e){Thread.currentThread().interrupt();throw new IllegalStateException(e);}
        }
    }
    public static volatile D2UnixSocket accepted;
    public static final java.util.concurrent.CountDownLatch acceptReady=new java.util.concurrent.CountDownLatch(1),releaseAccepted=new java.util.concurrent.CountDownLatch(1);
    public static void afterStrict(){if(afterStrict!=null)afterStrict.run();}
    public static void beforeRead(){if(onFirstRead!=null){Runnable r=onFirstRead;onFirstRead=null;r.run();}}
    public static native int uid();
    public static native void terminate(boolean security,boolean last);
    public static void exit(String name){exits++;if(!missingClass&&D2RemoteServiceBindings.isListening())throw new AssertionError("CONTRACT stop before "+name);}
    public static android.content.pm.ServiceInfo serviceInfo(){
        android.content.pm.ServiceInfo i=new android.content.pm.ServiceInfo();i.packageName=pkg;i.name=pkg+".Service";i.processName=process;i.exported=true;i.applicationInfo=holder().info.applicationInfo;return i;
    }
    public static ContentProviderHolder holder(){
        ContentProviderHolder h=new ContentProviderHolder();h.info=new android.content.pm.ProviderInfo();
        h.info.name=pkg+".Provider";h.info.packageName=pkg;h.info.processName=process;
        h.info.applicationInfo=new android.content.pm.ApplicationInfo();h.info.applicationInfo.uid=ownUid;h.info.applicationInfo.sourceDir=missingApk?null:apk;
        h.provider=()->{providerHandles++;return new android.os.Binder();};return h;
    }
}
