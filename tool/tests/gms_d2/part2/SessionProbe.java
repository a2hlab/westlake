package adapter.activity;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.contentprovider.GmsProviderRuntime;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.GmsProviderDirectory;
import android.app.ContentProviderHolder;
import android.os.Binder;
import android.os.IBinder;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicInteger;

/** Retains one in-memory channel and Binder while driving actual adapter transaction dispatch. */
public final class SessionProbe {
    private static void check(boolean ok, String label) {
        if (!ok) throw new AssertionError(label);
        System.out.println("PASS " + label);
    }

    public static void run(GmsProviderDirectory.Resolved resolved, App requester, boolean revoke) throws Exception {
        AtomicInteger visits = new AtomicInteger();
        IBinder server = new Binder() {
            @Override public boolean transact(int code, android.os.Parcel data, android.os.Parcel reply, int flags) {
                visits.incrementAndGet();
                return true;
            }
        };
        var holder = new ContentProviderHolder(resolved.info);
        holder.provider = () -> server;
        GmsProviderRuntime.publish("a", holder);
        var target = new Target(new App(resolved.identity.packageName, resolved.identity.uid),
                "a", resolved.info.processName, true, null);
        var caller = new D2SocketTransport.Caller() {
            public App app() { return requester; }
        };
        var source = new MemoryTransportProbe(target, GmsM403Runtime.factory);
        var peer = new Peer(requester.uid, 9);
        var dispatch = source.bind(target, caller, peer, "a", 0, cleanup -> {});
        var channel = new D2Channel(dispatch);
        dispatch.attached(channel);
        dispatch.transact(channel, peer, new D2Frame());
        check(visits.get() == 1 && channel.isAlive(), "P-25a-first-transaction-dispatched");

        if (!revoke) {
            dispatch.transact(channel, peer, new D2Frame());
            check(visits.get() == 2 && channel.isAlive(), "P-25a-enabled-channel-reused");
        } else {
            resolved.enabled = false;
            boolean rejected = false;
            try {
                dispatch.transact(channel, peer, new D2Frame());
            } catch (IOException expected) {
                rejected = expected.getCause() instanceof IllegalStateException
                        && "fixture-provider-disabled".equals(expected.getCause().getMessage());
            }
            check(rejected && visits.get() == 1 && !channel.isAlive(),
                    "N-25a-disabled-old-channel-not-dispatched-and-closed");
        }
    }
}
