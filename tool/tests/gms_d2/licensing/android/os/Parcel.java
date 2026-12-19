package android.os;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.TreeMap;

public final class Parcel {
    private final TreeMap<Integer, IBinder> objects = new TreeMap<>();
    private byte[] bytes = new byte[128];
    private int position;
    private int size;
    public static Parcel obtain() { return new Parcel(); }
    public int dataPosition() { return position; }
    public void setDataPosition(int value) {
        if (value < 0 || value > size) throw new IllegalArgumentException("bad position");
        position = value;
    }
    public void setDataSize(int value) {
        if (value == 0) { size = position = 0; objects.clear(); }
        else throw new UnsupportedOperationException("unexpected fixture resize");
    }
    public void recycle() {}
    public byte[] snapshotBytes() { return Arrays.copyOf(bytes, size); }
    public int[] snapshotSlots() {
        int[] entries = new int[2 * objects.size()];
        int i = 0;
        for (int offset : objects.keySet()) { entries[i++] = offset; entries[i++] = 1; }
        return entries;
    }
    public void unmarshall(byte[] input, int offset, int length) {
        objects.clear();
        bytes = Arrays.copyOfRange(input, offset, offset + length);
        size = length;
        position = 0;
    }
    private void reserve(int count) {
        if (position + count > bytes.length) bytes = Arrays.copyOf(bytes, position + count + 32);
        size = Math.max(size, position + count);
    }
    public void writeInt(int value) {
        reserve(4);
        ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).putInt(position, value);
        position += 4;
    }
    public int readInt() {
        int value = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).getInt(position);
        position += 4;
        return value;
    }
    public String readString() { throw new UnsupportedOperationException("fixture sends no strings"); }
    public void writeStrongBinder(IBinder binder) {
        reserve(28);
        objects.put(position, binder);
        Arrays.fill(bytes, position, position + 28, (byte) 0);
        position += 28;
    }
    public IBinder readStrongBinder() {
        IBinder binder = objects.get(position);
        position += 28;
        return binder;
    }
    public void writeException(Exception e) { throw new AssertionError("Unexpected remote failure", e); }
    public ParcelFileDescriptor readFileDescriptor() { throw new AssertionError("unexpected FD"); }
    public void writeFileDescriptor(java.io.FileDescriptor fd) { throw new AssertionError("unexpected FD"); }
}
