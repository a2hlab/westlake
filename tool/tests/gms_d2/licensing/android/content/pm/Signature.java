package android.content.pm;
public record Signature(byte[] value) {
    public byte[] toByteArray() { return value.clone(); }
}
