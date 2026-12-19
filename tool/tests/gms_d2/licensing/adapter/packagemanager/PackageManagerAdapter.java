package adapter.packagemanager;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;
public final class PackageManagerAdapter {
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {}
    public record D2PermissionPackage(String bundle, int uid, String path, String fingerprint,
            long installTime, long updateTime, long version) {
        public boolean matches(D2Installation installed) {
            return bundle.equals(installed.bundle()) && uid == installed.uid() && path.equals(installed.codePath())
                    && fingerprint.equals(installed.fingerprint()) && installTime == installed.installTime()
                    && updateTime == installed.updateTime() && version == installed.version();
        }
    }
    public static final Map<String, D2Installation> INSTALLED = new ConcurrentHashMap<>();
    public static final Map<Integer, D2Installation> PROCESSES = new ConcurrentHashMap<>();
    public static final Map<Integer, String> PROCESS_NAMES = new ConcurrentHashMap<>();
    public static volatile Supplier<List<D2PermissionPackage>> catalogue;
    public static D2Installation d2Installation(int uid, String name) {
        D2Installation installed = INSTALLED.get(name);
        return installed != null && uid == installed.uid() ? installed : null;
    }
    public static List<D2PermissionPackage> d2PermissionPackages() { return catalogue.get(); }
    public static java.util.function.IntConsumer afterProcessLookup = pid -> {};

    public static boolean matchesProcess(int pid, int uid, int token, String name, String process) {
        D2Installation installed = PROCESSES.get(pid);
        afterProcessLookup.accept(pid);
        return installed != null && uid == installed.uid() && token == installed.token()
                && name.equals(installed.bundle()) && (process == null || process.equals(PROCESS_NAMES.getOrDefault(pid, name)));
    }
}
