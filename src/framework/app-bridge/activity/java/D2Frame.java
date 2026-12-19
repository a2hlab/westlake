package adapter.activity;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.UUID;

/** D2 frame envelope. A received frame owns its descriptors until closed or transferred. */
final class D2Frame implements AutoCloseable {
    static final int MAGIC = 0x4e484432;
    static final int VERSION = 2;
    static final int HEADER_SIZE = 24;
    static final int MAX_PAYLOAD = 1 << 20;
    static final int MAX_FDS = 32;
    static final int HELLO = 1, HELLO_ACK = 2, TXN = 3, REPLY = 4, RELEASE = 5, PING = 6, ERROR = 7;
    static final int ONEWAY = 1, HAS_FDS = 2, FORWARDED = 4;
    private static final int MAX_ORIGIN_BYTES = 512;
    private static final int[] NO_FDS = new int[0];

    final int type;
    final int txn;
    final int parent;
    final int flags;
    final byte[] payload;
    final Origin origin;
    private final byte[] envelope;
    private int[] descriptors;
    private final boolean ownsDescriptors;
    private Runnable onClose;

    D2Frame(int type, int txn, int parent, int flags, byte[] payload, int... fds) throws IOException {
        this(type, txn, parent, flags, payload, fds, false);
    }

    /** Dispatch identity attested by the independently authenticated immediate relay. */
    record Origin(String name, int uid, int pid, int token, long installed, long updated, long version,
            UUID sender, UUID receiver, int sequence, long target) {
        Origin(String name, int uid, int pid, int token, long installed, long updated, long version) {
            this(name, uid, pid, token, installed, updated, version, null, null, 0, 0);
        }

        private Origin(DataInputStream input) throws IOException {
            this(input.readUTF(), input.readInt(), input.readInt(), input.readInt(),
                    input.readLong(), input.readLong(), input.readLong(),
                    readNonce(input), readNonce(input), input.readInt(), input.readLong());
            if (input.available() != 0 || name.isEmpty() || uid < 0 || pid <= 0 || token == 0
                    || sequence <= 0 || target <= 0) {
                throw new IOException("Invalid D2 origin");
            }
        }

        Origin bind(UUID sender, UUID receiver, int sequence, long target) {
            return new Origin(name, uid, pid, token, installed, updated, version,
                    sender, receiver, sequence, target);
        }

        byte[] attach(byte[] parcel) throws IOException {
            if (sender == null || receiver == null || sequence <= 0 || target <= 0) {
                throw new IOException("D2 origin has no request binding");
            }
            var identity = new ByteArrayOutputStream();
            try (var data = new DataOutputStream(identity)) {
                data.writeUTF(name);
                data.writeInt(uid);
                data.writeInt(pid);
                data.writeInt(token);
                data.writeLong(installed);
                data.writeLong(updated);
                data.writeLong(version);
                writeNonce(data, sender);
                writeNonce(data, receiver);
                data.writeInt(sequence);
                data.writeLong(target);
            }
            byte[] proof = identity.toByteArray();
            if (proof.length > MAX_ORIGIN_BYTES || parcel.length + proof.length > MAX_PAYLOAD - 4) {
                throw new IOException("D2 forwarded transaction exceeds the frame limit");
            }
            return ByteBuffer.allocate(4 + proof.length + parcel.length).order(ByteOrder.LITTLE_ENDIAN)
                    .putInt(proof.length).put(proof).put(parcel).array();
        }
    }

    static UUID readNonce(DataInputStream input) throws IOException {
        return new UUID(input.readLong(), input.readLong());
    }

    static void writeNonce(DataOutputStream output, UUID nonce) throws IOException {
        output.writeLong(nonce.getMostSignificantBits());
        output.writeLong(nonce.getLeastSignificantBits());
    }

    private D2Frame(int type, int txn, int parent, int flags, byte[] payload, int[] fds,
            boolean ownsDescriptors) throws IOException {
        if (type < HELLO || type > ERROR || txn < 0 || parent < 0
                || ((type == TXN || type == REPLY) != (txn != 0))
                || (type != TXN && parent != 0)
                || (flags & ~(ONEWAY | HAS_FDS | FORWARDED)) != 0
                || (type != TXN && (flags & (ONEWAY | FORWARDED)) != 0)
                || ((flags & FORWARDED) != 0 && ((flags & ONEWAY) != 0 || fds.length == 0))
                || ((flags & HAS_FDS) != 0) != (fds.length != 0)
                || (fds.length != 0 && type != TXN && type != REPLY)
                || payload.length > MAX_PAYLOAD || fds.length > MAX_FDS) {
            throw new IOException("Invalid D2 frame envelope");
        }
        this.type = type;
        this.txn = txn;
        this.parent = parent;
        this.flags = flags;
        envelope = payload;
        if ((flags & FORWARDED) != 0) {
            if (payload.length < 4) throw new IOException("Short D2 origin");
            int size = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN).getInt();
            if (size <= 0 || size > MAX_ORIGIN_BYTES || size > payload.length - 4) {
                throw new IOException("Invalid D2 origin length");
            }
            origin = new Origin(new DataInputStream(new ByteArrayInputStream(payload, 4, size)));
            this.payload = Arrays.copyOfRange(payload, 4 + size, payload.length);
        } else {
            origin = null;
            this.payload = payload;
        }
        descriptors = fds;
        this.ownsDescriptors = ownsDescriptors;
    }

    byte[] bytes() {
        return ByteBuffer.allocate(HEADER_SIZE + envelope.length).order(ByteOrder.LITTLE_ENDIAN)
                .putInt(MAGIC).putShort((short) VERSION).putShort((short) type).putInt(txn)
                .putInt(parent).putInt(flags).putInt(envelope.length).put(envelope).array();
    }

    int[] descriptors() {
        return descriptors;
    }

    int parcelDescriptorCount() {
        return descriptors.length - (origin == null ? 0 : 1);
    }

    int wireSize() { return HEADER_SIZE + envelope.length; }

    int originPidFd() { return descriptors[descriptors.length - 1]; }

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
