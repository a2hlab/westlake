/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
import adapter.contentprovider.OwnSyncThreads;
import adapter.contentprovider.OwnSyncCompletion;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

public final class GmsSyncCompletionTest {
    private static int checks;
    private static void check(boolean ok,String message){checks++;if(!ok)throw new AssertionError(message);}
    private static void waitFor(java.util.function.BooleanSupplier test,String message)throws Exception{
        long end=System.nanoTime()+TimeUnit.SECONDS.toNanos(2);
        while(!test.getAsBoolean()&&System.nanoTime()-end<0)Thread.sleep(1);
        check(test.getAsBoolean(),message);
    }
    private static void afterBlockingMetadata(boolean expire)throws Exception{
        AtomicLong now=new AtomicLong();AtomicBoolean revoked=new AtomicBoolean();AtomicInteger delivered=new AtomicInteger();
        CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);AtomicReference<Thread> worker=new AtomicReference<>();
        try(OwnSyncThreads threads=new OwnSyncThreads(4,1000,100,now::get)){
            OwnSyncCompletion<String> work=new OwnSyncCompletion<>(revoked::get,()->{
                worker.set(Thread.currentThread());entered.countDown();
                try{release.await();}catch(InterruptedException e){Thread.currentThread().interrupt();}
            },"whole computed sync result",value->{check(value.equals("whole computed sync result"),"exact result");delivered.incrementAndGet();});
            OwnSyncThreads.Ticket<Boolean> ticket=threads.submit(new Object(),"a",false,work);
            check(entered.await(2,TimeUnit.SECONDS),"real metadata gate entered");
            if(expire)now.set(1000);else revoked.set(true);
            release.countDown();
            // Deliberately do not poll/cancel: the final admission must independently read the absolute clock/permit.
            waitFor(()->!worker.get().isAlive(),"worker actually exited");
            check(delivered.get()==0,"no completion after blocking metadata loses admission");threads.poll();
            check(ticket.await(0,TimeUnit.SECONDS).state==(expire?OwnSyncThreads.State.UNKNOWN:OwnSyncThreads.State.FAILED),"honest rejected state");
        }
    }
    public static void main(String[] ignored)throws Exception{
        afterBlockingMetadata(true);afterBlockingMetadata(false);
        AtomicLong now=new AtomicLong();AtomicInteger delivered=new AtomicInteger();
        try(OwnSyncThreads threads=new OwnSyncThreads(4,1000,100,now::get)){
            OwnSyncThreads.Ticket<Boolean> good=threads.submit(new Object(),"a",false,
                    new OwnSyncCompletion<>(()->false,()->{},"result",v->delivered.incrementAndGet()));
            waitFor(()->{threads.poll();return good.isDone();},"timely callback observed");
            check(good.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.SUCCEEDED&&delivered.get()==1,"timely callback exactly once");
            OwnSyncThreads.Ticket<Boolean> bad=threads.submit(new Object(),"a",false,
                    new OwnSyncCompletion<>(()->false,()->{},"result",v->{throw new IllegalStateException("application callback failure");}));
            waitFor(()->{threads.poll();return bad.isDone();},"throwing callback observed");
            check(bad.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.FAILED,"throwing callback not success");
            AtomicBoolean revoked=new AtomicBoolean();
            OwnSyncThreads.Ticket<Boolean> during=threads.submit(new Object(),"a",false,
                    new OwnSyncCompletion<>(revoked::get,()->{},"result",v->{delivered.incrementAndGet();revoked.set(true);}));
            waitFor(()->{threads.poll();return during.isDone();},"revoked after callback observed");
            check(delivered.get()==2,"entered callback was not claimed withdrawn");
            check(during.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.FAILED,"revocation during callback not adopted as success");
        }
        System.out.println("GMS_SYNC_COMPLETION_PASS assertions="+checks);
    }
}
