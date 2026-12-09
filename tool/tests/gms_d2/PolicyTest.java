package adapter.activity;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Route;
import adapter.activity.D2ServiceRouter.Target;

public final class PolicyTest {
    private static void check(boolean condition, String invariant) {
        if (!condition) throw new AssertionError(invariant);
    }

    private static void denied(Runnable operation, String invariant) {
        try {
            operation.run();
        } catch (SecurityException expected) {
            return;
        }
        throw new AssertionError(invariant);
    }

    public static void main(String[] args) {
        App client = new App("toy.client", 10001);
        App server = new App("toy.service", 20002);
        Peer caller = new Peer(client.uid, 132);
        Peer owner = new Peer(server.uid, 913);
        Target open = new Target(server, ".Echo", "one", true, "toy.ECHO");
        Target closed = new Target(server, ".Private", "one", false, null);
        D2ServiceRouter.PermissionCheck allows = (uid, pid, permission) ->
                uid == client.uid && pid == caller.pid && permission.equals("toy.ECHO");

        check(D2ServiceRouter.route(false, "toy.client", "one", "toy.service", "one")
                == Route.LOCAL, "disabled routing preserves the existing process comparison");
        check(D2ServiceRouter.route(false, "toy.client", "one", "toy.service", "two")
                == Route.UNAVAILABLE, "feature defaults to disabled");
        check(D2ServiceRouter.route(true, "toy.client", "one", "toy.service", "one")
                == Route.REMOTE, "a cross-package service sharing a process label routes remotely");
        check(D2ServiceRouter.route(true, "toy.client", "one", "toy.client", "one")
                == Route.LOCAL, "same app and process stay local");
        check(D2ServiceRouter.route(true, "toy.client", "one", "toy.client", "two")
                == Route.REMOTE, "different process routes remotely");
        check(D2ServiceRouter.route(true, "toy.client", "", "toy.client", null)
                == Route.LOCAL, "unspecified manifest process defaults to the package");
        check(D2ServiceRouter.route(true, null, "one", "toy.client", "one")
                == Route.UNAVAILABLE, "missing caller package cannot route");

        check(D2ServiceRouter.authorize(caller, client, open, allows) == caller, "caller passed intact");
        check(D2ServiceRouter.authorize(owner, server, closed, allows) == owner, "owner may bind private");
        denied(() -> D2ServiceRouter.authorize(null, client, open, allows), "missing kernel creds");
        denied(() -> D2ServiceRouter.authorize(caller, null, open, allows), "unknown caller package");
        denied(() -> D2ServiceRouter.authorize(caller, server, open, allows), "claimed another UID");
        denied(() -> D2ServiceRouter.authorize(caller, client, closed, allows), "non-exported service");
        denied(() -> D2ServiceRouter.authorize(caller, client, open, null), "permission resolver absent");
        denied(() -> D2ServiceRouter.authorize(caller, client, open, (uid, pid, permission) -> false),
                "required permission denied");
        check(D2ServiceRouter.authorize(caller, client,
                new Target(server, ".Public", "one", true, null), allows) == caller,
                "public service without permission");
        D2ServiceRouter.requireOwner(owner, open);
        denied(() -> D2ServiceRouter.requireOwner(caller, open), "endpoint UID mismatch");
        denied(() -> D2ServiceRouter.requireOwner(null, open), "endpoint identity absent");
        System.out.println("D2 POLICY PASS");
    }
}
