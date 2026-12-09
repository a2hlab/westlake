package adapter.activity;
import android.content.ComponentName;
import android.content.pm.ServiceInfo;
final class ServiceTargetClassifier {
    static final class Target {
        final ComponentName component;
        final ServiceInfo serviceInfo;
        Target(ComponentName component, ServiceInfo serviceInfo) {
            this.component = component;
            this.serviceInfo = serviceInfo;
        }
    }
}
