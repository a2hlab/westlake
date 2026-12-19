package android.app;
import android.content.ComponentName;
import android.content.pm.ServiceInfo;
import android.os.RemoteException;
import java.util.concurrent.ConcurrentHashMap;
public final class ActivityThread {
    public static volatile Application application;
    public static final InheritableThreadLocal<String> boundProcess = new InheritableThreadLocal<>();
    public static String currentPackageName() { return application.packageName(); }
    public static String currentProcessName() { return boundProcess.get(); }
    public static Application currentApplication() { return application; }
    public static final class Manager {
        public final ConcurrentHashMap<ComponentName, ServiceInfo> services = new ConcurrentHashMap<>();
        public ServiceInfo getServiceInfo(ComponentName name, int flags, int user) throws RemoteException {
            return services.get(name);
        }
    }
    private static final Manager MANAGER = new Manager();
    public static Manager getPackageManager() { return MANAGER; }
}
