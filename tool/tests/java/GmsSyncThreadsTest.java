/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
import adapter.contentprovider.OwnSyncThreads;
import adapter.contentprovider.OwnSyncThreads.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

public final class GmsSyncThreadsTest {
    private static int checks;
    private static void check(boolean value, String message) {
        checks++;
        if (!value) throw new AssertionError(message);
    }
    private static void waitFor(java.util.function.BooleanSupplier condition, String message) throws Exception {
        long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        while (!condition.getAsBoolean() && System.nanoTime() - end < 0) Thread.sleep(1);
        check(condition.getAsBoolean(), message);
    }
    private static final class Controlled implements Work<String> {
        final CountDownLatch entered = new CountDownLatch(1);
        final CountDownLatch release = new CountDownLatch(1);
        final CountDownLatch hookEntered = new CountDownLatch(1);
        final CountDownLatch hookRelease = new CountDownLatch(1);
        final AtomicInteger hooks = new AtomicInteger();
        volatile Thread worker;
        volatile Thread cancelledThread;
        boolean ignoreInterrupt;
        boolean hangHook;
        boolean throwHook;
        boolean selfInterrupt;
        @Override public Outcome<String> run(Cancellation cancellation) throws Exception {
            worker = Thread.currentThread(); entered.countDown();
            try {
                while (true) {
                    try { release.await(); break; }
                    catch (InterruptedException interrupted) {
                        if (!ignoreInterrupt) throw interrupted;
                    }
                }
                if (selfInterrupt) worker.interrupt();
                return Outcome.completed("real work result");
            } finally { /* Actual thread liveness is checked by the product tracker. */ }
        }
        @Override public void cancel(Thread thread) {
            cancelledThread = thread; hooks.incrementAndGet(); hookEntered.countDown();
            if (throwHook) throw new IllegalStateException("application cancel failure");
            if (hangHook) {
                while (true) {
                    try { hookRelease.await(); break; }
                    catch (InterruptedException ignored) { }
                }
            }
        }
        void entered() throws Exception { check(entered.await(2, TimeUnit.SECONDS), "worker entered"); }
        void release() { release.countDown(); hookRelease.countDown(); }
    }
    private static OwnSyncThreads tracker(AtomicLong clock) {
        return new OwnSyncThreads(8, 1000, 100, clock::get);
    }
    private static State done(OwnSyncThreads tracker, Ticket<?> ticket) throws Exception {
        waitFor(() -> { tracker.poll(); return ticket.isDone(); }, "terminal observed");
        return ticket.await(0, TimeUnit.NANOSECONDS).state;
    }
    private static void drained(OwnSyncThreads tracker) throws Exception {
        waitFor(() -> { tracker.poll(); return tracker.activeCount() == 0; }, "actual owned threads exited");
    }
    private static void keys() throws Exception {
        AtomicLong clock = new AtomicLong(); Object adapter = new Object();
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled a = new Controlled(); Ticket<String> first = tracker.submit(adapter, "a", false, a); a.entered();
            check(tracker.submit(adapter, "b", false, new Controlled()).await(0, TimeUnit.SECONDS).state
                    == State.ALREADY_IN_PROGRESS, "serial adapter ignores different account key");
            Controlled other = new Controlled(); Ticket<String> independent = tracker.submit(new Object(), "a", false, other); other.entered();
            a.release(); other.release();
            check(done(tracker, first) == State.SUCCEEDED, "actual success");
            check(first.await(0, TimeUnit.SECONDS).result.equals("real work result"), "result retained");
            check(done(tracker, independent) == State.SUCCEEDED, "independent adapter identity"); drained(tracker);
            Controlled one = new Controlled(), two = new Controlled();
            Ticket<String> t1 = tracker.submit(adapter, "a", true, one); one.entered();
            Ticket<String> t2 = tracker.submit(adapter, "b", true, two); two.entered();
            check(tracker.activeCount() == 2, "parallel accounts run together");
            check(tracker.submit(adapter, new String("a"), true, new Controlled()).await(0, TimeUnit.SECONDS).state
                    == State.ALREADY_IN_PROGRESS, "parallel duplicate uses account equality");
            one.release(); two.release();
            check(done(tracker, t1) == State.SUCCEEDED && done(tracker, t2) == State.SUCCEEDED, "parallel completion");
            drained(tracker);
            check(!tracker.cancel(first), "stale ticket cannot cancel replacement");
        }
    }
    private static void cancellation() throws Exception {
        AtomicLong clock = new AtomicLong(); Object adapter = new Object();
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled work = new Controlled(); work.ignoreInterrupt = true;
            Ticket<String> ticket = tracker.submit(adapter, "a", false, work); work.entered();
            check(tracker.cancel(ticket), "cancel accepted");
            check(work.hookEntered.await(2, TimeUnit.SECONDS), "real cancel hook entered");
            tracker.cancel(ticket);
            check(work.cancelledThread == work.worker, "hook given exact owned thread");
            work.release(); // Keep the actual worker alive through both cancel calls; then drain the last real hook.
            check(done(tracker, ticket) == State.CANCELLED, "interrupt cannot complete successfully"); drained(tracker);
            check(work.hooks.get() == 1, "cancel hook once");
        }
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled work = new Controlled(); work.selfInterrupt = true;
            Ticket<String> ticket = tracker.submit(adapter, "a", false, work); work.entered(); work.release();
            check(done(tracker, ticket) == State.CANCELLED, "self-interrupted return not success"); drained(tracker);
        }
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled work = new Controlled(); work.throwHook = true;
            Ticket<String> ticket = tracker.submit(adapter, "a", false, work); work.entered(); tracker.cancel(ticket);
            check(work.hookEntered.await(2, TimeUnit.SECONDS), "throwing hook entered");
            waitFor(() -> !work.worker.isAlive(), "interrupt survives throwing hook"); drained(tracker);
            check(ticket.await(0, TimeUnit.SECONDS).state == State.UNKNOWN, "throwing cancel hook unknown");
        }
    }
    private static void unknownRetainsKey(boolean hangHook) throws Exception {
        AtomicLong clock = new AtomicLong(); Object adapter = new Object();
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled work = new Controlled(); work.ignoreInterrupt = !hangHook; work.hangHook = hangHook;
            Ticket<String> ticket = tracker.submit(adapter, "a", false, work); work.entered();
            clock.set(1000); tracker.poll();
            check(work.hookEntered.await(2, TimeUnit.SECONDS), "deadline cancellation hook");
            clock.set(1100); tracker.poll();
            check(ticket.await(0, TimeUnit.SECONDS).state == State.UNKNOWN, "grace expiry unknown");
            check(tracker.isActive(ticket) && tracker.activeCount() == 1, "unknown retains actual thread or hook");
            check(tracker.submit(adapter, "a", false, new Controlled()).await(0, TimeUnit.SECONDS).state
                    == State.ALREADY_IN_PROGRESS, "unknown forbids concurrent restart");
            work.release(); drained(tracker);
            check(ticket.await(0, TimeUnit.SECONDS).state == State.UNKNOWN, "late exit cannot wash away unknown");
            Controlled replacement = new Controlled(); Ticket<String> next = tracker.submit(adapter, "a", false, replacement);
            replacement.entered(); check(!tracker.cancel(ticket), "old ticket cannot interrupt new exact worker");
            replacement.release(); check(done(tracker, next) == State.SUCCEEDED, "restart only after actual exit"); drained(tracker);
        }
    }
    private static void lateAndDeferred() throws Exception {
        AtomicLong clock = new AtomicLong(); Object adapter = new Object();
        try (OwnSyncThreads tracker = tracker(clock)) {
            Controlled work = new Controlled(); Ticket<String> ticket = tracker.submit(adapter, "a", false, work); work.entered();
            clock.set(1001); work.release(); waitFor(() -> !work.worker.isAlive(), "late worker exited before poll");
            check(done(tracker, ticket) == State.UNKNOWN, "late complete result cannot defeat deadline"); drained(tracker);
            Ticket<String> deferred = tracker.submit(adapter, "a", false, new Work<String>() {
                public Outcome<String> run(Cancellation ignored) { return Outcome.deferred(); }
                public void cancel(Thread thread) { thread.interrupt(); }
            });
            check(done(tracker, deferred) == State.DEFERRED, "onUnsyncableAccount false is deferred"); drained(tracker);
            Ticket<String> failed = tracker.submit(adapter, "a", false, new Work<String>() {
                public Outcome<String> run(Cancellation ignored) { throw new SecurityException("denied"); }
                public void cancel(Thread thread) { thread.interrupt(); }
            });
            check(done(tracker, failed) == State.FAILED, "actual failure recorded");
            check(failed.await(0, TimeUnit.SECONDS).error instanceof SecurityException, "exception retained"); drained(tracker);
        }
    }
    private static void capacityAndClose() throws Exception {
        AtomicLong clock = new AtomicLong();
        OwnSyncThreads tracker = new OwnSyncThreads(1, 1000, 100, clock::get);
        Controlled work = new Controlled(); work.ignoreInterrupt = true;
        Ticket<String> ticket = tracker.submit(new Object(), "a", true, work); work.entered();
        try { tracker.submit(new Object(), "a", true, new Controlled()); throw new AssertionError("capacity bypass"); }
        catch (RejectedExecutionException expected) { checks++; }
        tracker.close();
        check(ticket.await(0, TimeUnit.SECONDS).state == State.UNKNOWN, "close bounded unknown when work ignores interrupt");
        check(tracker.activeCount() == 1, "close does not erase live task");
        try { tracker.submit(new Object(), "a", true, new Controlled()); throw new AssertionError("closed admission bypass"); }
        catch (RejectedExecutionException expected) { checks++; }
        work.release(); drained(tracker);
        try { tracker.submit(new Object(), "a", true, new Controlled()); throw new AssertionError("closed admission after drain"); }
        catch (RejectedExecutionException expected) { checks++; }
    }
    private static void cancelledBeforeWorkAndCleanupFailure() throws Exception {
        AtomicLong clock=new AtomicLong(); CountDownLatch ready=new CountDownLatch(1), release=new CountDownLatch(1);
        AtomicInteger runs=new AtomicInteger(), exits=new AtomicInteger();
        OwnSyncThreads tracker=new OwnSyncThreads(2,1000,100,clock::get,action->new Thread(()->{
            ready.countDown();while(true){try{release.await();break;}catch(InterruptedException ignored){}}
            action.run();
        }));
        Ticket<String> ticket=tracker.submit(new Object(),"a",false,new Work<String>(){
            public Outcome<String> run(Cancellation c){runs.incrementAndGet();return Outcome.completed("unexpected");}
            public void cancel(Thread t){t.interrupt();}
            public void afterExit(){exits.incrementAndGet();}
        });
        check(ready.await(2,TimeUnit.SECONDS),"real worker held before task entry");
        tracker.cancel(ticket); release.countDown();check(done(tracker,ticket)==State.CANCELLED,"cancel before run");
        drained(tracker);check(runs.get()==0 && exits.get()==1,"pre-run cancellation still closes transferred ownership once");tracker.close();
        tracker=tracker(clock);Object adapter=new Object();
        Ticket<String> failed=tracker.submit(adapter,"a",false,new Work<String>(){
            public Outcome<String> run(Cancellation c){return Outcome.completed("computed result");}
            public void cancel(Thread t){t.interrupt();}
            public void afterExit(){throw new IllegalStateException("unbind unconfirmed");}
        });
        check(done(tracker,failed)==State.UNKNOWN,"cleanup failure cannot be success");
        check(tracker.activeCount()==1,"unconfirmed cleanup keeps ownership key");
        check(tracker.submit(adapter,"a",false,new Controlled()).await(0,TimeUnit.SECONDS).state==State.ALREADY_IN_PROGRESS,
                "unconfirmed cleanup cannot restart");tracker.close();
    }
    public static void main(String[] args) throws Exception {
        try {
            keys(); cancellation(); unknownRetainsKey(false); unknownRetainsKey(true); lateAndDeferred(); capacityAndClose(); cancelledBeforeWorkAndCleanupFailure();
        } catch (java.util.concurrent.TimeoutException missingTerminal) {
            throw new AssertionError("Expected an immediate/previously observed terminal receipt", missingTerminal);
        }
        System.out.println("GMS_SYNC_THREADS_PASS assertions=" + checks);
    }
}
