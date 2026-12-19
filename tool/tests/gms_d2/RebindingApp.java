package adapter.activity;

import adapter.activity.D2HandleTransport.Binding;
import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Starts one production binding and reuses it after the original server process dies. */
final class RebindingApp {
    private static final class Handle implements Binding<D2Channel> {
        final D2Channel channel;

        Handle(D2Channel channel) {
            this.channel = channel;
        }

        @Override
        public D2Channel handle() { return channel; }

        @Override
        public Peer peer() { return channel.peer; }

        @Override
        public boolean isAlive() { return channel.isAlive(); }

        @Override
        public void close() { channel.close(); }
    }

    public static void main(String[] args) throws Exception {
        App caller = new App("toy.client", HostNative.uid());
        Target target = new Target(new App("toy.service", Integer.parseInt(args[1])),
                "toy.service/.Echo", "toy.service:remote", true, "toy.permission.ECHO");
        D2SocketTransport transport = new D2SocketTransport(service -> args[0], Kind.SERVICE,
                "toy.ECHO", null, (socket, peer, service) -> () -> {});
        ScheduledThreadPoolExecutor worker = new ScheduledThreadPoolExecutor(2);
        AtomicInteger opens = new AtomicInteger();
        AtomicReference<Runnable> firstDeath = new AtomicReference<>();
        LinkedBlockingQueue<D2Channel> connected = new LinkedBlockingQueue<>();
        D2ReconnectingBinding.Lifecycle<D2Channel> lifecycle =
                new D2ReconnectingBinding.Lifecycle<>() {
                    @Override
                    public Binding<D2Channel> open() throws IOException {
                        opens.incrementAndGet();
                        return new Handle(transport.bind(caller, target));
                    }

                    @Override
                    public void watchDeath(D2Channel channel, Runnable expired) throws IOException {
                        firstDeath.compareAndSet(null, expired);
                        channel.linkToDeath(expired);
                    }

                    @Override
                    public void connected(D2Channel channel) {
                        connected.add(channel);
                    }

                    @Override
                    public void denied(SecurityException denied) {
                        throw new AssertionError("fixture binding unexpectedly denied", denied);
                    }

                    @Override
                    public void failed(Throwable failed) {
                        System.out.println("RETRY " + failed.getClass().getSimpleName());
                    }
                };
        try (D2ReconnectingBinding<D2Channel> binding = new D2ReconnectingBinding<>(worker, lifecycle);
             BufferedReader control = new BufferedReader(new InputStreamReader(System.in))) {
            binding.start();
            for (int generation = 1; generation <= 2; generation++) {
                D2Channel channel = connected.poll(5, TimeUnit.SECONDS);
                if (channel == null) throw new AssertionError("lost registration after peer death");
                try (D2Frame response = channel.transact(new byte[]{1}, false)) {
                    if (response.payload.length < Integer.BYTES) throw new AssertionError("empty service reply");
                }
                System.out.println("CONNECTED generation=" + generation + " pid=" + channel.peer.pid);
            }
            int beforeStaleDeath = opens.get();
            firstDeath.get().run();
            if (connected.poll(1200, TimeUnit.MILLISECONDS) != null || opens.get() != beforeStaleDeath) {
                throw new AssertionError("stale death displaced the replacement binding");
            }
            System.out.println("STALE DEATH IGNORED");
            if (!"unbind".equals(control.readLine())) throw new AssertionError("missing explicit unbind");
            binding.close();
            int afterUnbind = opens.get();
            if (connected.poll(1200, TimeUnit.MILLISECONDS) != null || opens.get() != afterUnbind) {
                throw new AssertionError("explicit unbind allowed another attempt");
            }
            System.out.println("EXPLICIT UNBIND PASS");
        } finally {
            worker.shutdownNow();
        }
    }
}
