package adapter.activity;

import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** The wire contains zeroed object slots and an explicit, validated object table. */
final class D2ParcelCodec {
    private static final int FD_OBJECT_SIZE = 24;
    private static final int BINDER_OBJECT_SIZE = 28;
    private static final int WIRE_OBJECT_SIZE = 16;
    private static final int EXPORTED = 1, RETURNED = 2, FD = 3;

    interface Objects {
        long export(IBinder binder) throws IOException;
        void rollback(long id);
        long returned(IBinder binder);
        IBinder local(long id) throws IOException;
        IBinder proxy(long id) throws IOException;
    }

    static final class Snapshot {
        final byte[] data;
        final int[] slots;

        Snapshot(byte[] data, int[] slots) {
            this.data = data;
            this.slots = slots;
        }
    }

    static final class Encoded implements AutoCloseable {
        final byte[] data;
        final int[] files;
        private final List<ParcelFileDescriptor> open;
        private final List<IBinder> returned;
        private final Objects objects;
        private final long[] exports;
        private boolean committed;

        Encoded(byte[] data, List<ParcelFileDescriptor> open, List<IBinder> returned,
                Objects objects, long[] exports) {
            this.data = data;
            this.open = open;
            this.returned = returned;
            this.objects = objects;
            this.exports = exports;
            files = new int[open.size()];
            for (int i = 0; i < files.length; i++) files[i] = open.get(i).getFd();
        }

        void sent() {
            committed = true;
        }

        @Override
        public void close() {
            if (!committed) {
                for (long export : exports) if (export != 0) objects.rollback(export);
            }
            java.lang.ref.Reference.reachabilityFence(returned);
            for (ParcelFileDescriptor fd : open) {
                try {
                    fd.close();
                } catch (IOException ignored) {
                    // Each duplicate is closed independently.
                }
            }
        }
    }

    private D2ParcelCodec() {}

    static native boolean available();
    private static native Snapshot snapshot(Parcel parcel) throws IOException;

    static Encoded encode(Parcel parcel, Objects objects, long id, int code) throws IOException {
        Snapshot snapshot = parcel == null ? new Snapshot(new byte[0], new int[0]) : snapshot(parcel);
        int entries = snapshot.slots.length / 2;
        int length = 20 + snapshot.data.length + entries * WIRE_OBJECT_SIZE;
        if (length > D2Frame.MAX_PAYLOAD) throw new IOException("D2 Parcel exceeds transaction limit");
        ByteBuffer wire = ByteBuffer.allocate(length).order(ByteOrder.LITTLE_ENDIAN);
        wire.putLong(id).putInt(code).putInt(snapshot.data.length).putInt(entries).put(snapshot.data);
        List<ParcelFileDescriptor> files = new ArrayList<>();
        List<IBinder> returned = new ArrayList<>();
        long[] exports = new long[entries];
        boolean success = false;
        int original = parcel == null ? 0 : parcel.dataPosition();
        try {
            for (int i = 0; i < snapshot.slots.length; i += 2) {
                int offset = snapshot.slots[i];
                parcel.setDataPosition(offset);
                wire.putInt(offset);
                if (snapshot.slots[i + 1] == 1) {
                    IBinder binder = parcel.readStrongBinder();
                    long back = binder == null ? 0 : objects.returned(binder);
                    if (back != 0) {
                        returned.add(binder);
                        wire.putInt(RETURNED).putLong(back);
                    } else {
                        long export = binder == null ? 0 : objects.export(binder);
                        exports[i / 2] = export;
                        wire.putInt(EXPORTED).putLong(export);
                    }
                } else {
                    if (files.size() >= D2Frame.MAX_FDS) throw new IOException("Too many Parcel FDs");
                    ParcelFileDescriptor fd = parcel.readFileDescriptor();
                    if (fd == null) throw new IOException("Parcel FD unreadable");
                    wire.putInt(FD).putLong(files.size());
                    files.add(fd);
                }
            }
            Encoded result = new Encoded(wire.array(), files, returned, objects, exports);
            success = true;
            return result;
        } finally {
            if (parcel != null) parcel.setDataPosition(original);
            if (!success) {
                for (long export : exports) if (export != 0) objects.rollback(export);
                for (ParcelFileDescriptor fd : files) {
                    try {
                        fd.close();
                    } catch (IOException ignored) {
                    }
                }
            }
        }
    }

    static final class Call {
        final long id;
        final int code;

        Call(long id, int code) {
            this.id = id;
            this.code = code;
        }
    }

    private record Layout(Call call, int length, int count) {}

    private static Layout readLayout(D2Frame frame) throws IOException {
        byte[] bytes = frame.payload;
        if (bytes.length < 20) throw new IOException("Short D2 Parcel");
        ByteBuffer wire = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        long id = wire.getLong();
        int code = wire.getInt();
        int length = wire.getInt();
        int count = wire.getInt();
        if (id < 0 || length < 0 || count < 0 || count > length / FD_OBJECT_SIZE
                || 20L + length + (long) count * WIRE_OBJECT_SIZE != bytes.length) {
            throw new IOException("Invalid D2 Parcel lengths");
        }
        return new Layout(new Call(id, code), length, count);
    }

    @FunctionalInterface
    interface LocalBinders {
        IBinder get(long id) throws IOException;
    }

    static Map<Long, IBinder> pinLocalBinders(D2Frame frame, Objects objects) throws IOException {
        Layout layout = readLayout(frame);
        Map<Long, IBinder> local = new HashMap<>();
        if (frame.type == D2Frame.TXN) {
            local.put(layout.call().id, objects.local(layout.call().id));
        }
        ByteBuffer wire = ByteBuffer.wrap(frame.payload).order(ByteOrder.LITTLE_ENDIAN);
        wire.position(20 + layout.length());
        for (int i = 0; i < layout.count(); i++) {
            wire.getInt(); // object offset
            int kind = wire.getInt();
            long value = wire.getLong();
            if (kind == RETURNED && !local.containsKey(value)) {
                local.put(value, objects.local(value));
            }
        }
        return local;
    }

    static Call decode(D2Frame frame, Parcel parcel, Objects objects) throws IOException {
        return decode(frame, parcel, objects, objects::local);
    }

    static Call decode(D2Frame frame, Parcel parcel, Objects objects, LocalBinders local)
            throws IOException {
        Layout layout = readLayout(frame);
        byte[] bytes = frame.payload;
        ByteBuffer wire = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        int length = layout.length();
        int count = layout.count();
        int[] fds = frame.descriptors();
        int parcelFdCount = frame.parcelDescriptorCount();
        int next = 0;
        int used = 0;
        wire.position(20 + length);
        // Validate all offsets and ownership claims before touching a native Parcel.
        for (int i = 0; i < count; i++) {
            int offset = wire.getInt();
            int kind = wire.getInt();
            long value = wire.getLong();
            if ((kind != EXPORTED && kind != RETURNED && kind != FD)
                    || value < 0 || (kind == RETURNED && value == 0)) {
                throw new IOException("Invalid D2 Parcel object");
            }
            // A strong Binder includes a 32-bit stability word after the native object.
            int size = kind == FD ? FD_OBJECT_SIZE : BINDER_OBJECT_SIZE;
            if ((offset & 3) != 0 || offset < next || offset > length - size) {
                throw new IOException("Invalid D2 Parcel object");
            }
            if (kind == FD && (value != used || used++ >= parcelFdCount)) {
                throw new IOException("Unexpected D2 Parcel FD index");
            }
            for (int j = 20 + offset; j < 20 + offset + size; j++) {
                if (bytes[j] != 0) throw new IOException("Uncleared D2 Parcel object bytes");
            }
            next = offset + size;
        }
        if (used != parcelFdCount) throw new IOException("Unreferenced D2 Parcel file descriptor");
        parcel.setDataSize(0);
        parcel.unmarshall(bytes, 20, length);
        wire.position(20 + length);
        for (int i = 0; i < count; i++) {
            parcel.setDataPosition(wire.getInt());
            int kind = wire.getInt();
            long value = wire.getLong();
            if (kind == FD) {
                // The frame owns the received FD. fromFd duplicates it, and Parcel
                // writes its own duplicate, so each owner closes only its own FD.
                try (ParcelFileDescriptor fd = ParcelFileDescriptor.fromFd(fds[(int) value])) {
                    parcel.writeFileDescriptor(fd.getFileDescriptor());
                }
            } else {
                IBinder binder = kind == RETURNED ? local.get(value)
                        : value == 0 ? null : objects.proxy(value);
                parcel.writeStrongBinder(binder);
            }
        }
        parcel.setDataPosition(0);
        return layout.call();
    }
}
