package adapter.activity;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;

/** D2 frame envelope. A received frame owns its descriptors until closed or transferred. */
final class D2Frame implements AutoCloseable {
    static final int MAGIC = 0x4e484432;
    static final int VERSION = 2;
    static final int HEADER_SIZE = 24;
    static final int MAX_PAYLOAD = 1 << 20;
    static final int MAX_FDS = 32;
    static final int HELLO = 1, HELLO_ACK = 2, TXN = 3, REPLY = 4, RELEASE = 5, PING = 6, ERROR = 7;
    static final int ONEWAY = 1, HAS_FDS = 2;
    private static final int[] NO_FDS = new int[0];

    final int type;
    final int txn;
    final int parent;
    final int flags;
    final byte[] payload;
    private int[] descriptors;
    private final boolean ownsDescriptors;
    private Runnable onClose;

    D2Frame(int type, int txn, int parent, int flags, byte[] payload, int... fds) throws IOException {
        this(type, txn, parent, flags, payload, fds, false);
    }

    private D2Frame(int type, int txn, int parent, int flags, byte[] payload, int[] fds,
            boolean ownsDescriptors) throws IOException {
        if (type < HELLO || type > ERROR || txn < 0 || parent < 0
                || ((type == TXN || type == REPLY) != (txn != 0))
                || (type != TXN && parent != 0)
                || (flags & ~(ONEWAY | HAS_FDS)) != 0
                || (type != TXN && (flags & ONEWAY) != 0)
                || ((flags & HAS_FDS) != 0) != (fds.length != 0)
                || (fds.length != 0 && type != TXN && type != REPLY)
                || payload.length > MAX_PAYLOAD || fds.length > MAX_FDS) {
            throw new IOException("Invalid D2 frame envelope");
        }
        this.type = type;
        this.txn = txn;
        this.parent = parent;
        this.flags = flags;
        this.payload = payload;
        descriptors = fds;
        this.ownsDescriptors = ownsDescriptors;
    }

    byte[] bytes() {
        return ByteBuffer.allocate(HEADER_SIZE + payload.length).order(ByteOrder.LITTLE_ENDIAN)
                .putInt(MAGIC).putShort((short) VERSION).putShort((short) type).putInt(txn)
                .putInt(parent).putInt(flags).putInt(payload.length).put(payload).array();
    }

    int[] descriptors() {
        return descriptors;
    }

    /** Native transfers descriptor ownership only after receiving a constructed frame. */
    static D2Frame received(byte[] bytes, int[] fds) throws IOException {
        if (bytes.length < HEADER_SIZE) throw new IOException("Short D2 frame header");
        ByteBuffer header = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        if (header.getInt() != MAGIC || Short.toUnsignedInt(header.getShort()) != VERSION) {
            throw new IOException("Bad D2 protocol magic or version");
        }
        int type = Short.toUnsignedInt(header.getShort());
        int txn = header.getInt();
        int parent = header.getInt();
        int flags = header.getInt();
        int length = header.getInt();
        if (length != bytes.length - HEADER_SIZE) throw new IOException("D2 frame length mismatch");
        return new D2Frame(type, txn, parent, flags,
                Arrays.copyOfRange(bytes, HEADER_SIZE, bytes.length), fds, true);
    }

    void onClose(Runnable done) {
        Runnable previous = onClose;
        onClose = previous == null ? done : () -> {
            try {
                previous.run();
            } finally {
                done.run();
            }
        };
    }

    @Override
    public void close() {
        int[] closing = descriptors;
        descriptors = NO_FDS;
        if (ownsDescriptors) {
            for (int fd : closing) D2UnixSocket.closeDescriptor(fd);
        }
        Runnable notify = onClose;
        onClose = null;
        if (notify != null) notify.run();
    }
}
