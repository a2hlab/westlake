package android.content.pm;
public final class PermissionInfo {
    public static final int PROTECTION_NORMAL = 0, PROTECTION_SIGNATURE = 2;
    public static final int PROTECTION_MASK_BASE = 15, PROTECTION_FLAG_INSTANT = 0x1000;
    public String name;
    public int protectionLevel;
}
