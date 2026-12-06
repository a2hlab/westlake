package android.content.pm;
public final class SigningDetails {
    public static final class CertCapabilities { public static final int PERMISSION = 4; }
    public Signature[] signatures;
    public boolean hasCommonSignerWithCapability(SigningDetails requester, int capability) {
        return java.util.Arrays.equals(signatures[0].value(), requester.signatures[0].value());
    }
}
