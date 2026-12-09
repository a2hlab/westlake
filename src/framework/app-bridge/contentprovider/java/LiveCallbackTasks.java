/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;

/** Bounded ownership of live callback work; an UNKNOWN key remains until its exact threads exit. */
public final class LiveCallbackTasks implements AutoCloseable {
    public static final class Event {
        public final OwnSyncThreads.State state;
        public final boolean ownedThreadActive;
        public final Throwable failure;
        private Event(OwnSyncThreads.State state,boolean active,Throwable failure){this.state=state;ownedThreadActive=active;this.failure=failure;}
    }
    private static final class Entry {
        final OwnSyncThreads.Ticket<?> ticket;
        boolean reported;
        Entry(OwnSyncThreads.Ticket<?> ticket){this.ticket=ticket;}
    }
    private final OwnSyncThreads tracker;
    private final int capacity;
    private final Consumer<Event> diagnostics;
    private final List<Entry> entries=new ArrayList<>();
    private final ScheduledExecutorService monitor;
    private int reserved;
    private boolean closed;
    private volatile Throwable diagnosticsFailure;
    public LiveCallbackTasks(int activeLimit,int receiptLimit,long timeoutNanos,long graceNanos,Consumer<Event> diagnostics){
        if(receiptLimit<activeLimit||receiptLimit>4096)throw new IllegalArgumentException("Callback receipt capacity");
        this.capacity=receiptLimit;this.diagnostics=Objects.requireNonNull(diagnostics);
        tracker=new OwnSyncThreads(activeLimit,timeoutNanos,graceNanos,System::nanoTime);
        monitor=Executors.newSingleThreadScheduledExecutor(r->{Thread t=new Thread(r,"nhp-live-callback-monitor");t.setDaemon(true);return t;});
        monitor.scheduleWithFixedDelay(this::poll,0,10,TimeUnit.MILLISECONDS);
    }
    public <T> OwnSyncThreads.Ticket<T> submit(Object owner,OwnSyncThreads.Work<T> work){
        synchronized(entries){if(closed)throw new IllegalStateException("Callback queue closed");if(reserved>=capacity)throw new java.util.concurrent.RejectedExecutionException("Callback receipt limit");reserved++;}
        try{
            OwnSyncThreads.Ticket<T> ticket=tracker.submit(owner,new Object(),true,work);
            synchronized(entries){entries.add(new Entry(ticket));}return ticket;
        }catch(RuntimeException|Error failure){synchronized(entries){reserved--;}throw failure;}
    }
    private synchronized void poll(){
        tracker.poll();List<Entry> ready=new ArrayList<>();
        synchronized(entries){for(Entry entry:entries)if(entry.ticket.isDone())ready.add(entry);}
        for(Entry entry:ready){
            boolean active=tracker.isActive(entry.ticket);
            if(!entry.reported){
                try{
                    OwnSyncThreads.Outcome<?> outcome=entry.ticket.await(0,TimeUnit.MILLISECONDS);
                    diagnostics.accept(new Event(outcome.state,active,outcome.error));entry.reported=true;
                }catch(InterruptedException interrupted){Thread.currentThread().interrupt();return;}
                catch(Throwable unrecorded){diagnosticsFailure=unrecorded;continue;} // Keep the bounded receipt and retry; never silently drop it.
            }
            if(!active){synchronized(entries){if(entries.remove(entry))reserved--;}}
        }
        synchronized(entries){if(closed&&reserved==0&&tracker.activeCount()==0)monitor.shutdown();}
    }
    public Throwable diagnosticsFailure(){return diagnosticsFailure;}
    public int activeCount(){return tracker.activeCount();}
    public int receiptCount(){synchronized(entries){return reserved;}}
    @Override public void close(){
        synchronized(entries){closed=true;}
        tracker.close();poll();
        synchronized(entries){if(reserved==0&&tracker.activeCount()==0)monitor.shutdown();}
    }
}
