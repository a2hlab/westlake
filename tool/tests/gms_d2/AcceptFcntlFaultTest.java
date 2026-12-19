package adapter.activity;

import java.io.IOException;

public final class AcceptFcntlFaultTest {
    public static void main(String[] args) throws IOException {
        int uid = HostNative.uid();
        try (D2UnixSocket listener = D2UnixSocket.listen(args[0]);
             D2UnixSocket first = D2UnixSocket.connect(args[0]);
             D2UnixSocket queued = D2UnixSocket.connect(args[0])) {
            try (D2UnixSocket unexpected = listener.accept()) {
                throw new AssertionError("accepted F_SETFL failure did not throw");
            } catch (IOException expected) {
                if (!"Invalid argument".equals(expected.getMessage())) throw expected;
                System.out.println("ACCEPT F_SETFL EINVAL THREW");
            }
            try (D2UnixSocket next = listener.accept()) {
                if (next.peer().uid != uid) throw new AssertionError("unexpected queued peer");
                System.out.println("ACCEPT NEXT PEER PASS");
            }
        }
    }
}
