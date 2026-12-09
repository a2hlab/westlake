package adapter.activity;

import adapter.activity.D2HandleTransport.Binding;
import java.io.IOException;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executor;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** One logical service connection, with a different remote binding after each peer restart. */
final class D2ReconnectingBinding<B> implements AutoCloseable {
    /** Admission was received, but a transient failure prevented proving the same peer again. */
    static final class AdmissionInterrupted extends IOException {
        AdmissionInterrupted(IOException cause) {
            super("D2 accepted binding lost before owner revalidation", cause);
        }
    }

    interface Pending<B> extends AutoCloseable {
        Binding<B> finish() throws IOException;
        @Override
        void close();
    }

    interface Lifecycle<B> {
        Binding<B> open() throws IOException;
        default Pending<B> begin() throws IOException {
            return new Pending<B>() {
                private Binding<B> opened = open();

                @Override
                public synchronized Binding<B> finish() throws IOException {
                    Binding<B> result = opened;
                    if (result == null) throw new IOException("D2 binding already closed");
                    opened = null;
                    return result;
                }

                @Override
                public synchronized void close() {
                    if (opened != null) {
                        opened.close();
                        opened = null;
                    }
                }
            };
        }
        default Pending<B> begin(long deadline) throws IOException {
            return begin();
        }
        void watchDeath(B handle, Runnable expired) throws IOException;
        default void watchNullDeath(Binding<B> binding, Runnable expired) throws IOException {}
        void connected(B handle) throws IOException;
        default void nullBinding() throws IOException {}
        void denied(SecurityException denied);
        void failed(Throwable failed);
        default void retired(D2ReconnectingBinding<B> binding, boolean notifyBindingDied) {}
    }

    private static final int MAX_RECONNECT_ATTEMPTS = 6;
    private static final long MAX_RETRY_DELAY_MILLIS = 4000;

    private final ScheduledExecutorService worker;
    private final Executor publications;
    private final Lifecycle<B> lifecycle;
    private final CompletableFuture<Integer> firstResult = new CompletableFuture<>();
    private final long firstDeadline = D2UnixSocket.handshakeDeadline();
    private Binding<B> remote;
    private Pending<B> publication;
    private ScheduledFuture<?> attempt;
    private long ticket;
    private int remainingAttempts;
    private long retryDelayMillis;
    private boolean reconnecting;
    private boolean retired;

    D2ReconnectingBinding(ScheduledExecutorService worker, Lifecycle<B> lifecycle) {
        this(worker, worker, lifecycle);
    }

    D2ReconnectingBinding(ScheduledExecutorService worker, Executor publications,
            Lifecycle<B> lifecycle) {
        this.worker = worker;
        this.publications = publications;
        this.lifecycle = lifecycle;
    }

    /** The caller waits for admission. The worker waits separately for onBind's result. */
    int start() {
        try {
            Pending<B> pending;
            try {
                pending = lifecycle.begin(firstDeadline);
            } catch (AdmissionInterrupted retryable) {
                synchronized (this) {
                    if (retired) return 0;
                    startReconnect();
                    firstResult.complete(1);
                    return 1;
                }
            }
            synchronized (this) {
                if (!retired) {
                    publication = pending;
                    publications.execute(() -> connect(pending));
                    firstResult.complete(1);
                    return 1;
                }
            }
            pending.close();
            return 0;
        } catch (SecurityException denied) {
            retire(-1, false);
            lifecycle.denied(denied);
            return -1;
        } catch (IOException | RuntimeException | LinkageError failed) {
            retire(0, false);
            lifecycle.failed(failed);
            return 0;
        } catch (Error failed) {
            retire(0, false);
            throw failed;
        }
    }

    int repeat() {
        // Avoid the monitor while the first admission result is outstanding.
        // All joiners use the reservation's deadline, including late joiners.
        if (!firstResult.isDone()) {
            try {
                return firstResult.get(Math.max(0, firstDeadline - System.nanoTime()),
                        TimeUnit.NANOSECONDS);
            } catch (TimeoutException timeout) {
                return stop(0, true, () -> lifecycle.retired(this, false));
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return 0;
            } catch (ExecutionException failed) {
                return 0;
            }
        }
        synchronized (this) {
            if (retired) return 0;
            if (remote != null || publication != null || reconnecting) {
                // This connection remains registered. Expedite an outstanding backoff,
                // or share the current publication or reconnect already in progress.
                if (attempt != null) {
                    attempt.cancel(false);
                    schedule(0);
                }
                return 1;
            }
            return 0;
        }
    }

    private void connect(Pending<B> pending) {
        boolean initial = pending != null;
        synchronized (this) {
            if (retired) return;
        }

        Binding<B> candidate = null;
        B proxy;
        try {
            try (Pending<B> opening = initial ? pending : lifecycle.begin()) {
                synchronized (this) {
                    if (retired) return;
                    publication = opening;
                }
                candidate = opening.finish();
            }
            Binding<B> generation = candidate;
            proxy = candidate.handle();
            synchronized (this) {
                if (retired) {
                    candidate.close();
                    return;
                }
                if (proxy != null) lifecycle.watchDeath(proxy, () -> disconnected(generation));
                if (!candidate.isAlive()) throw new IOException("D2 service disconnected during bind");
                remote = candidate;
                publication = null;
                reconnecting = false;
            }
        } catch (SecurityException denied) {
            if (candidate != null) candidate.close();
            lifecycle.denied(denied);
            retire(0, true);
            return;
        } catch (IOException | RuntimeException | LinkageError failed) {
            if (candidate != null) candidate.close();
            lifecycle.failed(failed);
            if (!initial || failed instanceof IOException) {
                synchronized (this) {
                    if (retired) return;
                    publication = null;
                    if (initial) {
                        startReconnect();
                        return;
                    }
                    if (--remainingAttempts > 0) {
                        retryDelayMillis = Math.min(MAX_RETRY_DELAY_MILLIS, retryDelayMillis * 2);
                        schedule(retryDelayMillis);
                        return;
                    }
                }
            }
            retire(0, true);
            return;
        } catch (Error failed) {
            try {
                if (candidate != null) candidate.close();
            } finally {
                retire(0, true);
            }
            throw failed;
        }

        try {
            if (proxy == null) {
                lifecycle.nullBinding();
                Binding<B> empty = candidate;
                lifecycle.watchNullDeath(empty, () -> disconnected(empty));
            } else {
                lifecycle.connected(proxy);
            }
        } catch (IOException | RuntimeException failed) {
            lifecycle.failed(failed);
            retire(0, true);
        } catch (Error failed) {
            retire(0, true);
            throw failed;
        }
    }

    private void schedule(long delayMillis) {
        long next = ++ticket;
        attempt = worker.schedule(() -> {
            synchronized (this) {
                if (retired || ticket != next) return;
                attempt = null;
            }
            connect(null);
        }, delayMillis, TimeUnit.MILLISECONDS);
    }

    private void disconnected(Binding<B> generation) {
        synchronized (this) {
            if (retired || remote != generation) return;
            remote = null;
            if (generation.handle() != null) {
                // The framework watches the published proxy and delivers onServiceDisconnected.
                startReconnect();
                return;
            }
        }
        retire(0, true);
    }

    private void startReconnect() {
        reconnecting = true;
        remainingAttempts = MAX_RECONNECT_ATTEMPTS;
        retryDelayMillis = 1000;
        schedule(retryDelayMillis);
    }

    private void retire(int result, boolean notifyBindingDied) {
        stop(result, false, () -> lifecycle.retired(this, notifyBindingDied));
    }

    private int stop(int result, boolean onlyAwaitingFirst, Runnable untrack) {
        Binding<B> closing;
        Pending<B> pending;
        synchronized (this) {
            if (retired) return 0;
            if (onlyAwaitingFirst && firstResult.isDone()) return firstResult.getNow(0);
            retired = true;
            if (attempt != null) attempt.cancel(false);
            closing = remote;
            remote = null;
            pending = publication;
            publication = null;
            firstResult.complete(result);
        }
        try {
            try {
                if (closing != null) closing.close();
            } finally {
                if (pending != null) pending.close();
            }
        } finally {
            if (untrack != null) untrack.run();
        }
        return result;
    }

    @Override
    public void close() {
        stop(0, false, null); // Explicit unbind already removed the registration.
    }
}
