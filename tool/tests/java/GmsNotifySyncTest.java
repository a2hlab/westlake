/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
import adapter.contentprovider.NotifySyncCoalescer;
import adapter.contentprovider.NotifySyncCoalescer.Scope;
import java.util.List;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

public final class GmsNotifySyncTest {
    private static int checks;
    private static void check(boolean value,String message) { checks++; if(!value)throw new AssertionError(message); }
    private static Scope scope(long generation,String authority) { return new Scope(0,100,generation,"owner",authority); }
    public static void main(String[] ignored) throws Exception {
        check(NotifySyncCoalescer.DELAY_NANOS==30_000_000_000L,"AOSP/westlake fixed 30-second delay");
        AtomicLong now=new AtomicLong(); NotifySyncCoalescer queue=new NotifySyncCoalescer(8,now::get);
        Scope first=scope(1,"a"), second=scope(1,"b");queue.record(first);
        now.set(NotifySyncCoalescer.DELAY_NANOS-1);queue.record(scope(1,"a"));
        check(queue.takeDue().isEmpty(),"not before first deadline");queue.record(second);
        now.set(NotifySyncCoalescer.DELAY_NANOS);
        List<Scope> due=queue.takeDue();check(due.size()==1&&due.get(0).equals(first),"exact first deadline does not slide");
        check(queue.pendingCount()==1,"other authority remains pending");check(queue.takeDue().isEmpty(),"dispatch once");
        now.set(NotifySyncCoalescer.DELAY_NANOS*2-1);check(queue.takeDue().equals(java.util.Arrays.asList(second)),"second authority independent");
        check(queue.pendingCount()==0,"due removes exact entry");
        queue.record(first);queue.cancel(scope(1,"a"));now.addAndGet(NotifySyncCoalescer.DELAY_NANOS);
        check(queue.takeDue().isEmpty(),"revoked scope removed");
        Scope next=scope(2,"a");check(!first.equals(next),"new install generation is distinct");queue.record(first);queue.record(next);
        queue.record(new Scope(10,100,1,"owner","a"));queue.record(new Scope(0,101,1,"owner","a"));
        queue.record(new Scope(0,100,1,"other","a"));check(queue.pendingCount()==5,"generation user UID package all isolate");
        now.addAndGet(NotifySyncCoalescer.DELAY_NANOS);check(queue.takeDue().size()==5,"all isolated scopes due");
        queue.record(first);queue.clear();check(queue.pendingCount()==0,"shutdown clears pending dispatches");
        NotifySyncCoalescer bounded=new NotifySyncCoalescer(1,now::get);bounded.record(first);bounded.record(scope(1,"a"));
        check(bounded.pendingCount()==1,"duplicate does not exhaust capacity");
        try { bounded.record(second);throw new AssertionError("unbounded queue"); }catch(RejectedExecutionException expected){checks++;}
        now.set(Long.MAX_VALUE-NotifySyncCoalescer.DELAY_NANOS/2);queue.record(first);
        check(queue.takeDue().isEmpty(),"wrapped future deadline not due while clock positive");
        now.addAndGet(NotifySyncCoalescer.DELAY_NANOS-1);check(queue.takeDue().isEmpty(),"nanoTime wrap not early");
        now.incrementAndGet();check(queue.takeDue().size()==1,"nanoTime wrap exact deadline");
        now.set(0);CountDownLatch ready=new CountDownLatch(8),start=new CountDownLatch(1);
        List<Thread> workers=new ArrayList<>();AtomicReference<Throwable> error=new AtomicReference<>();
        for(int i=0;i<8;i++){
            Thread thread=new Thread(()->{
                ready.countDown();try {start.await();for(int j=0;j<100;j++)queue.record(scope(1,"same"));}
                catch(Throwable failure){error.compareAndSet(null,failure);}
            });workers.add(thread);thread.start();
        }
        check(ready.await(2,java.util.concurrent.TimeUnit.SECONDS),"real concurrent notifiers ready");start.countDown();
        for(Thread thread:workers){thread.join(2000);check(!thread.isAlive(),"notifier actual exit");}
        check(error.get()==null,"no concurrent lost-state exception");check(queue.pendingCount()==1,"800 events coalesced");
        now.set(NotifySyncCoalescer.DELAY_NANOS);check(queue.takeDue().size()==1,"single first-event dispatch after concurrent calls");
        try{scope(0,"a");throw new AssertionError("generation missing");}catch(IllegalArgumentException expected){checks++;}
        System.out.println("GMS_NOTIFY_SYNC_PASS assertions="+checks);
    }
}
