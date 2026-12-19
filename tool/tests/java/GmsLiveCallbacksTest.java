/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
import adapter.contentprovider.LiveCallbackTasks;
import adapter.contentprovider.OwnSyncThreads;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

public final class GmsLiveCallbacksTest {
    static int checks;
    static void check(boolean good,String why){checks++;if(!good)throw new AssertionError(why);}
    static void until(java.util.function.BooleanSupplier condition,String why)throws Exception{
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(3);
        while(!condition.getAsBoolean()){if(System.nanoTime()>=deadline)throw new AssertionError("Timeout "+why);Thread.sleep(2);}
    }
    static OwnSyncThreads.Work<Integer> quick(){return new OwnSyncThreads.Work<Integer>(){
        public OwnSyncThreads.Outcome<Integer> run(OwnSyncThreads.Cancellation cancel)throws Exception{cancel.check();return OwnSyncThreads.Outcome.completed(7);}
        public void cancel(Thread thread){thread.interrupt();}
    };}
    static void rejected(Runnable operation){try{operation.run();throw new AssertionError("Callback admitted unexpectedly");}catch(java.util.concurrent.RejectedExecutionException expected){checks++;}}
    public static void main(String[] args)throws Exception{
        List<LiveCallbackTasks.Event> events=new CopyOnWriteArrayList<>();
        LiveCallbackTasks queue=new LiveCallbackTasks(1,1,TimeUnit.MILLISECONDS.toNanos(100),TimeUnit.MILLISECONDS.toNanos(20),events::add);
        try{
            OwnSyncThreads.Ticket<Integer> ticket=queue.submit(new Object(),quick());
            final LiveCallbackTasks initial=queue;
            until(()->initial.receiptCount()==0,"normal receipt retired");
            check(ticket.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.SUCCEEDED,"normal real work success");
            check(events.size()==1&&events.get(0).state==OwnSyncThreads.State.SUCCEEDED,"one terminal event");
        }finally{queue.close();}
        final LiveCallbackTasks closed=queue;
        try{closed.submit(new Object(),quick());throw new AssertionError("closed queue admitted");}
        catch(RuntimeException rejected){check(rejected instanceof IllegalStateException,"public closed-queue contract precedes tracker admission: "+rejected);}
        AtomicBoolean fail=new AtomicBoolean(true);events.clear();
        queue=new LiveCallbackTasks(1,1,TimeUnit.MILLISECONDS.toNanos(100),TimeUnit.MILLISECONDS.toNanos(20),event->{if(fail.get())throw new IllegalStateException("record failed");events.add(event);});
        try{
            queue.submit(new Object(),quick());final LiveCallbackTasks blocked=queue;
            until(()->blocked.diagnosticsFailure()!=null,"record failure retained");
            check(queue.receiptCount()==1,"unrecorded terminal receipt retained");
            rejected(()->blocked.submit(new Object(),quick()));
            fail.set(false);until(()->blocked.receiptCount()==0,"record retry closes receipt");
            check(events.size()==1,"failure did not lose/duplicate recorded event");
        }finally{fail.set(false);queue.close();}
        CountDownLatch started=new CountDownLatch(1),release=new CountDownLatch(1);events.clear();
        queue=new LiveCallbackTasks(1,1,TimeUnit.MILLISECONDS.toNanos(30),TimeUnit.MILLISECONDS.toNanos(10),events::add);
        final LiveCallbackTasks held=queue;
        try{
            OwnSyncThreads.Ticket<Integer> ticket=queue.submit(new Object(),new OwnSyncThreads.Work<Integer>(){
                public OwnSyncThreads.Outcome<Integer> run(OwnSyncThreads.Cancellation cancellation){
                    started.countDown();while(release.getCount()!=0){try{release.await(2,TimeUnit.MILLISECONDS);}catch(InterruptedException ignored){}}
                    return OwnSyncThreads.Outcome.completed(8);
                }
                public void cancel(Thread thread){thread.interrupt();}
            });
            check(started.await(1,TimeUnit.SECONDS),"real worker started");
            until(ticket::isDone,"deadline produces bounded UNKNOWN");
            check(ticket.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.UNKNOWN,"unexited worker not success");
            until(()->!events.isEmpty(),"UNKNOWN reported before worker exit");
            check(events.get(0).state==OwnSyncThreads.State.UNKNOWN,"diagnostic preserves actual UNKNOWN terminal state");
            check(events.get(0).ownedThreadActive&&queue.receiptCount()==1&&queue.activeCount()==1,"UNKNOWN keeps its exact receipt and owned thread");
            rejected(()->held.submit(new Object(),quick()));
            queue.close();check(queue.receiptCount()==1,"close keeps unknown owned worker");
            release.countDown();until(()->held.receiptCount()==0,"real exit retires key");
            check(ticket.await(0,TimeUnit.SECONDS).state==OwnSyncThreads.State.UNKNOWN,"late result cannot wash UNKNOWN");
        }finally{release.countDown();queue.close();}
        System.out.println("GMS_LIVE_CALLBACKS_PASS assertions="+checks);
    }
}
