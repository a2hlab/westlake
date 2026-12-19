package android.app;
import android.content.pm.ApplicationInfo;
public record Application(String packageName, ApplicationInfo applicationInfo) {
    public String getPackageName() { return packageName; }
    public ApplicationInfo getApplicationInfo() { return applicationInfo; }
}
