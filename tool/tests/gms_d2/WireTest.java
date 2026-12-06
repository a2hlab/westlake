package adapter.activity;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public final class WireTest {
    private interface Construct {
        D2Frame run() throws IOException;
    }

    private static void refused(Construct construct, String invariant) throws IOException {
        try (D2Frame frame = construct.run()) {
            throw new AssertionError(invariant);
        } catch (IOException expected) {
            // Invalid wire must be refused before dispatch.
        }
    }

    public static void main(String[] args) throws IOException {
        byte[] data = {3, 1, 4};
        byte[] wire = new D2Frame(D2Frame.TXN, 11, 10, 0, data).bytes();
        try (D2Frame result = D2Frame.received(wire, new int[0])) {
            if (result.txn != 11 || result.parent != 10 || result.payload[2] != 4) {
                throw new AssertionError("valid round trip changed");
            }
        }
        refused(() -> new D2Frame(D2Frame.TXN, 1, 0, 0, new byte[(1 << 20) + 1]),
                "frame payload exceeded 1 MiB");
        refused(() -> new D2Frame(D2Frame.TXN, 1, 0, D2Frame.HAS_FDS, data, new int[33]),
                "frame descriptor count exceeded 32");
        refused(() -> new D2Frame(D2Frame.HELLO, 1, 0, 0, data), "control transaction has ID");
        refused(() -> new D2Frame(D2Frame.TXN, 0, 0, 0, data), "data transaction lacks ID");
        refused(() -> new D2Frame(D2Frame.TXN, 1, 0, D2Frame.HAS_FDS, data),
                "advertised descriptors missing");
        ByteBuffer.wrap(wire).order(ByteOrder.LITTLE_ENDIAN).putInt(20, 5);
        refused(() -> D2Frame.received(wire, new int[0]), "wire payload length not validated");
        System.out.println("D2 WIRE PASS");
    }
}
