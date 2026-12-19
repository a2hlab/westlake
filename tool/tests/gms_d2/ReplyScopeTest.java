package adapter.activity;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** A reply already removed from its waiter still owns the local endpoint until consumed. */
final class ReplyScopeTest {
    public static void main(String[] args) throws Exception {
        HostNative.uid();
        CountDownLatch cleaned = new CountDownLatch(1);
        D2Channel.Dispatcher local = new D2Channel.Dispatcher() {
            @Override
            public void transact(D2Channel channel, D2ServiceRouter.Peer peer, D2Frame frame) {
                throw new AssertionError("unexpected inbound call");
            }

            @Override
            public void close() { cleaned.countDown(); }
        };
        try (D2UnixSocket listener = D2UnixSocket.listen(args[0]);
             D2UnixSocket outbound = D2UnixSocket.connect(args[0]);
             D2UnixSocket accepted = listener.accept();
             D2Channel client = new D2Channel(outbound, outbound.peer(), local);
             D2Channel server = new D2Channel(accepted, accepted.peer(),
                     (channel, peer, request) -> channel.reply(request, new byte[]{42}))) {
            client.beginCall();
            try (D2Frame reply = client.transact(new byte[]{1}, false)) {
                client.close();
                if (reply.payload[0] != 42 || cleaned.await(400, TimeUnit.MILLISECONDS)) {
                    throw new AssertionError("endpoint closed before consumption of the queued reply");
                }
            } finally {
                client.endCall();
            }
            if (!cleaned.await(5, TimeUnit.SECONDS)) throw new AssertionError("endpoint cleanup lost");
        }
        System.out.println("DRAIN reply PASS");
    }
}
