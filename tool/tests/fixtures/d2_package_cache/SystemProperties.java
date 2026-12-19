package android.os;

public final class SystemProperties {
    public static volatile boolean d2;
    public static volatile boolean visibility;

    public static boolean getBoolean(String name, boolean defaultValue) {
        return name.equals("persist.oh.adapter.gms_d2") ? d2 : defaultValue;
    }
}
