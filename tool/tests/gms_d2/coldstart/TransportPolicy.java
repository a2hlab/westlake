package adapter.activity;

import android.os.Binder;
import android.os.Process;
import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Target;
import java.io.IOException;

final class TransportPolicy {
    static final class D2OperationPermission {
        static boolean scoped;
        static boolean hasOperationScope() { return scoped; }
    }

    // PRODUCTION_POLICY
    // PRODUCTION_LAUNCHER

    static Object begin(App caller, Target target) throws IOException {
        return Coldstart.INSTANCE.begin(localColdstartCaller(), caller, Kind.SERVICE, target,
                D2UnixSocket.handshakeDeadline(), new D2GmsColdstart.Rebind(),
                (endpoint, deadline, detect, coldWindow, expected) -> {
                    if (expected != null) throw new AssertionError("production unavailable launcher returned generation");
                    throw new D2UnixSocket.EndpointUnavailable("offline fixture");
                });
    }
}
