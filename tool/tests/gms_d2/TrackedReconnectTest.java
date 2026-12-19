package adapter.activity;

import adapter.activity.D2HandleTransport.Binding;
import adapter.activity.D2ServiceRouter.Peer;
import java.lang.reflect.Method;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.Callable;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Repeating a still-registered bind during backoff schedules a new transport attempt. */
final class TrackedReconnectTest {
    private static final class Handle implements Binding<Integer> {
        final int id;
        Handle(int id) { this.id = id; }
        public Integer handle() { return id; }
        public Peer peer() { return null; }
        public boolean isAlive() { return true; }
        public void close() {}
    }

    public static void main(String[] args) throws Exception {
        ScheduledThreadPoolExecutor worker = new ScheduledThreadPoolExecutor(1) {
            @Override
            public ScheduledFuture<?> schedule(Runnable task, long delay, TimeUnit unit) {
                // Give the explicit rebind an observation window before automatic backoff expires.
                return super.schedule(task, delay == 0 ? 0 : 5, TimeUnit.SECONDS);
            }
            @Override
            public <T> ScheduledFuture<T> schedule(Callable<T> task, long delay, TimeUnit unit) {
                return super.schedule(task, delay == 0 ? 0 : 5, TimeUnit.SECONDS);
            }
        };
        AtomicInteger next = new AtomicInteger();
        AtomicReference<Runnable> firstDeath = new AtomicReference<>();
        BlockingQueue<Integer> connections = new LinkedBlockingQueue<>();
        try (D2ReconnectingBinding<Integer> binding = new D2ReconnectingBinding<>(worker,
                new D2ReconnectingBinding.Lifecycle<Integer>() {
                    @Override
                    public Binding<Integer> open() { return new Handle(next.incrementAndGet()); }

                    @Override
                    public void watchDeath(Integer id, Runnable expired) {
                        if (id == 1) firstDeath.set(expired);
                    }

                    @Override
                    public void connected(Integer handle) { connections.add(handle); }

                    @Override
                    public void denied(SecurityException denied) { throw denied; }

                    @Override
                    public void failed(Throwable failed) { throw new AssertionError(failed); }
                })) {
            if (binding.start() != 1 || !Integer.valueOf(1).equals(connections.poll(2, TimeUnit.SECONDS))) {
                throw new AssertionError("initial binding did not connect");
            }
            firstDeath.get().run();
            Method repeat;
            try {
                repeat = D2ReconnectingBinding.class.getDeclaredMethod("repeat");
            } catch (NoSuchMethodException baseline) {
                repeat = D2ReconnectingBinding.class.getDeclaredMethod("awaitInitialResult");
            }
            if (!Integer.valueOf(1).equals(repeat.invoke(binding))) {
                throw new AssertionError("registered binding was not accepted");
            }
            if (!Integer.valueOf(2).equals(connections.poll(1, TimeUnit.SECONDS))) {
                throw new AssertionError("repeated bind did not expedite a fresh handshake");
            }
            System.out.println("REPEATED BIND EXPEDITED RECONNECT AND PUBLISHED A NEW HANDLE");
        } finally {
            worker.shutdownNow();
        }
    }
}
