package android.content.pm;
public final class ServiceInfo {
    public static final int FLAG_ISOLATED_PROCESS = 2, FLAG_EXTERNAL_SERVICE = 4;
    public String packageName, name, processName, permission;
    public boolean exported, enabled = true;
    public int flags;
    public ApplicationInfo applicationInfo;
}
