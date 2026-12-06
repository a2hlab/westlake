package android.content.pm;
import java.util.ArrayList;
import java.util.List;
public final class PackageParser {
    public static final class Package {
        public final List<String> requestedPermissions = new ArrayList<>();
        public final List<Permission> permissions = new ArrayList<>();
        public final List<Service> services = new ArrayList<>();
        public final SigningDetails mSigningDetails = new SigningDetails();
    }
    public static final class Permission {
        public final PermissionInfo info = new PermissionInfo();
        public boolean tree;
    }
    public static final class Service {
        public String className;
        public ServiceInfo info;
    }
}
