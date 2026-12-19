/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.LongSupplier;

/**
 * Tracks actual owned threads per adapter identity and AOSP account/serial key.
 * The framework coordinator must call poll(); neither cancellation nor a returned
 * SyncResult proves a thread has exited. No Android calling UID is changed.
 */
public final class OwnSyncThreads implements AutoCloseable {
    public enum State { SUCCEEDED, FAILED, DEFERRED, ALREADY_IN_PROGRESS, CANCELLED, UNKNOWN }

    public static final class Outcome<R> {
        public final State state;
        public final R result;
        public final Throwable error;
        private Outcome(State state, R result, Throwable error) {
            this.state = state; this.result = result; this.error = error;
        }
        public static <R> Outcome<R> completed(R result) {
            return new Outcome<>(State.SUCCEEDED, Objects.requireNonNull(result), null);
        }
        public static <R> Outcome<R> failed(R result, Throwable error) {
            return new Outcome<>(State.FAILED, result, error);
        }
        public static <R> Outcome<R> deferred() { return new Outcome<>(State.DEFERRED, null, null); }
    }

    public interface Work<R> {
        Outcome<R> run(Cancellation cancellation) throws Exception;
        /** Called outside all registry locks; the tracker also interrupts explicitly. */
        void cancel(Thread ownedThread);
        /** Runs on the actual worker even if cancelled before run(); no resources is the default. */
        default void afterExit() {}
    }

    public static final class Cancellation {
        private volatile boolean cancelled;
        private final LongSupplier clock;
        private final long deadline;
        private Cancellation(LongSupplier clock, long deadline) { this.clock=clock; this.deadline=deadline; }
        public boolean isCancelled() {
            return cancelled || Thread.currentThread().isInterrupted() || clock.getAsLong()-deadline>=0;
        }
        public void check() throws InterruptedException {
            if (isCancelled()) throw new InterruptedException("Local sync cancelled");
        }
    }

    public static final class Ticket<R> {
        private final CountDownLatch done = new CountDownLatch(1);
        private volatile Outcome<R> outcome;
        private Task<R> task;
        private synchronized void complete(Outcome<R> value) {
            if (outcome != null) return;
            outcome = value;
            done.countDown();
        }
        public boolean isDone() { return done.getCount() == 0; }
        /** Late computation evidence never supersedes this ticket's adopted terminal state. */
        public R observedResult() { return task==null || task.computed==null ? null : task.computed.result; }
        public Throwable executionFailure() { return task==null || task.computed==null ? null : task.computed.error; }
        public Throwable cleanupFailure() { return task==null ? null : task.cleanupError; }
        public Throwable cancelFailure() { return task==null ? null : task.cancelError; }
        public Outcome<R> await(long timeout, TimeUnit unit) throws InterruptedException, TimeoutException {
            if (!done.await(timeout, unit)) throw new TimeoutException("Local sync outcome not observed");
            return outcome;
        }
    }

    private static final Object SERIAL = new Object();
    private static final AtomicLong IDS = new AtomicLong();
    private final IdentityHashMap<Object, Map<Object, Task<?>>> tasks = new IdentityHashMap<>();
    private final int capacity;
    private final long deadlineNanos;
    private final long graceNanos;
    private final LongSupplier clock;
    private final ThreadFactory workers;
    private boolean closed;

    private static final class Task<R> {
        final Object adapter;
        final Object key;
        final Work<R> work;
        final Ticket<R> ticket = new Ticket<>();
        final Cancellation cancellation;
        final long deadline;
        final LongSupplier clock;
        volatile long endedAt;
        volatile boolean ended;
        volatile boolean interruptedAtExit;
        volatile Throwable cancelError;
        volatile Throwable cleanupError;
        Thread thread;
        Thread cancelThread;
        volatile Outcome<R> computed;
        long cancelStarted;
        boolean cancelStartedFlag;
        Task(Object adapter, Object key, Work<R> work, long deadline, LongSupplier clock) {
            this.adapter = adapter; this.key = key; this.work = work; this.deadline = deadline; this.clock = clock;
            cancellation = new Cancellation(clock, deadline);
            ticket.task = this;
        }
        void run() {
            try {
                cancellation.check();
                computed = Objects.requireNonNull(work.run(cancellation), "Missing sync outcome");
            } catch (Throwable error) {
                computed = new Outcome<>(State.FAILED, null, error);
            } finally {
                try { work.afterExit(); }
                catch (Throwable error) { cleanupError = error; }
                interruptedAtExit = Thread.currentThread().isInterrupted();
                try { endedAt = clock.getAsLong(); }
                catch (RuntimeException failure) { endedAt = deadline; }
                ended = true;
            }
        }
        synchronized void cancel(long now) {
            if (cancelStartedFlag) return;
            cancelStartedFlag = true;
            cancelStarted = now;
            cancellation.cancelled = true;
            if (!thread.isAlive()) return;
            thread.interrupt();
            cancelThread = new Thread(() -> {
                try { work.cancel(thread); }
                catch (Throwable error) {
                    cancelError = error;
                    // A throwing application hook cannot defeat interruption or turn cancellation into success.
                } finally { thread.interrupt(); }
            }, "nhp-sync-cancel-" + IDS.incrementAndGet());
            cancelThread.setDaemon(true);
            try { cancelThread.start(); }
            catch (RuntimeException | Error failure) {
                ticket.complete(new Outcome<>(State.UNKNOWN, null, failure));
            }
        }
        synchronized boolean cancelled() { return cancelStartedFlag; }
        synchronized boolean hookAlive() { return cancelThread != null && cancelThread.isAlive(); }
    }

    public OwnSyncThreads(int capacity, long deadlineNanos, long graceNanos, LongSupplier clock) {
        this(capacity, deadlineNanos, graceNanos, clock, Thread::new);
    }
    /** Factory is local framework/test configuration, never caller or IPC input. */
    public OwnSyncThreads(int capacity, long deadlineNanos, long graceNanos, LongSupplier clock, ThreadFactory workers) {
        if (capacity < 1 || capacity > 64 || deadlineNanos <= 0 || graceNanos <= 0
                || deadlineNanos > TimeUnit.HOURS.toNanos(1) || graceNanos > TimeUnit.SECONDS.toNanos(5)) {
            throw new IllegalArgumentException("Invalid local sync bounds");
        }
        this.capacity = capacity; this.deadlineNanos = deadlineNanos;
        this.graceNanos = graceNanos; this.clock = Objects.requireNonNull(clock);
        this.workers = Objects.requireNonNull(workers);
    }

    public synchronized <R> Ticket<R> submit(Object adapter, Object accountKey, boolean allowParallel,
            Work<R> work) {
        if (closed) throw new RejectedExecutionException("Local sync tracker closed");
        Objects.requireNonNull(adapter); Objects.requireNonNull(work);
        Object key = allowParallel ? Objects.requireNonNull(accountKey) : SERIAL;
        Map<Object, Task<?>> group = tasks.get(adapter);
        if (group != null && group.containsKey(key)) {
            Ticket<R> duplicate = new Ticket<>();
            duplicate.complete(new Outcome<>(State.ALREADY_IN_PROGRESS, null, null));
            return duplicate;
        }
        if (activeCount() >= capacity) throw new RejectedExecutionException("Local sync capacity reached");
        Task<R> task = new Task<>(adapter, key, work, clock.getAsLong() + deadlineNanos, clock);
        task.thread = Objects.requireNonNull(workers.newThread(task::run), "Missing owned worker");
        if (task.thread.getState() != Thread.State.NEW) throw new IllegalStateException("Worker was already started");
        task.thread.setName("nhp-local-sync-" + IDS.incrementAndGet());
        task.thread.setDaemon(true);
        tasks.computeIfAbsent(adapter, ignored -> new HashMap<>()).put(key, task);
        try { task.thread.start(); }
        catch (RuntimeException | Error failure) { remove(task); throw failure; }
        return task.ticket;
    }

    public boolean cancel(Ticket<?> ticket) {
        Objects.requireNonNull(ticket);
        Task<?> task = ticket.task;
        if (task == null) return false;
        synchronized (task) {
            synchronized (this) { if (!contains(task)) return false; }
            task.cancel(clock.getAsLong());
            return true;
        }
    }

    /** Real liveness is checked before releasing a key, including after a grace-expired UNKNOWN. */
    public void poll() {
        List<Task<?>> snapshot;
        synchronized (this) { snapshot = snapshot(); }
        long now = clock.getAsLong();
        for (Task<?> task : snapshot) observe(task, now);
    }

    private <R> void observe(Task<R> task, long now) {
        synchronized (task) {
        if (!task.thread.isAlive() && !task.hookAlive()) {
            if (task.cleanupError != null) {
                if (!task.ticket.isDone()) task.ticket.complete(new Outcome<>(State.UNKNOWN, null, task.cleanupError));
                // Cleanup ownership is unproven: retain the key, requiring explicit reconciliation/new process.
                return;
            }
            Outcome<R> outcome = !task.ended || task.cancelError != null
                    || task.endedAt - task.deadline >= 0
                    ? new Outcome<>(State.UNKNOWN, null, task.cancelError)
                    : task.cancelled() || task.interruptedAtExit ? new Outcome<>(State.CANCELLED, null, null)
                    : task.computed == null ? new Outcome<>(State.UNKNOWN, null, null) : task.computed;
            task.ticket.complete(outcome);
            synchronized (this) { remove(task); }
            return;
        }
        if (!task.cancelled() && now - task.deadline >= 0) task.cancel(now);
        synchronized (task) {
            if (task.cancelStartedFlag && now - task.cancelStarted >= graceNanos) {
                task.ticket.complete(new Outcome<>(State.UNKNOWN, null, null));
                // Keep the exact task/key until both owned threads are observed dead.
            }
        }
        }
    }

    public synchronized boolean isActive(Ticket<?> ticket) {
        return ticket != null && ticket.task != null && contains(ticket.task);
    }

    public synchronized int activeCount() {
        int count = 0;
        for (Map<Object, Task<?>> group : tasks.values()) count += group.size();
        return count;
    }
    private boolean contains(Task<?> task) {
        Map<Object, Task<?>> group = tasks.get(task.adapter);
        return group != null && group.get(task.key) == task;
    }
    private void remove(Task<?> task) {
        Map<Object, Task<?>> group = tasks.get(task.adapter);
        if (group == null) return;
        group.remove(task.key, task);
        if (group.isEmpty()) tasks.remove(task.adapter);
    }
    private List<Task<?>> snapshot() {
        List<Task<?>> values = new ArrayList<>();
        for (Map<Object, Task<?>> group : tasks.values()) values.addAll(group.values());
        return values;
    }

    @Override public void close() {
        List<Task<?>> values;
        synchronized (this) { closed = true; values = snapshot(); }
        long now = clock.getAsLong();
        for (Task<?> task : values) cancel(task.ticket);
        long end = System.nanoTime() + graceNanos;
        while (System.nanoTime() - end < 0 && activeCount() != 0) {
            poll();
            try { Thread.sleep(2); }
            catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); break; }
        }
        poll();
        synchronized (this) {
            for (Task<?> task : snapshot()) task.ticket.complete(new Outcome<>(State.UNKNOWN, null, null));
        }
    }
}
