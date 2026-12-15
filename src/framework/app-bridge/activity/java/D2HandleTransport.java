package adapter.activity;

import java.io.IOException;

/** A single authenticated transport for Android service and callback handles. */
public interface D2HandleTransport<B>
        extends D2ServiceRouter.Transport<D2HandleTransport.Binding<B>> {
    enum Kind {
        SERVICE,
        PROVIDER,
        OBSERVER,
        RECEIVER,
        ACCOUNT
    }

    /**
     * Opens the registered endpoint. For SERVICE the target component is the flattened
     * ComponentName. For PROVIDER it is the resolved authority. For OBSERVER and RECEIVER
     * it is the exact registration key assigned by the process that publishes the handle.
     * Caller and target package identities come from the local installed-package resolver.
     */
    Binding<B> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target,
            String action) throws IOException;

    default Binding<B> open(D2ServiceRouter.App caller, Kind kind,
            D2ServiceRouter.Target target) throws IOException {
        return open(caller, kind, target, null);
    }

    @Override
    default Binding<B> bind(D2ServiceRouter.App caller, D2ServiceRouter.Target target)
            throws IOException {
        return open(caller, Kind.SERVICE, target);
    }

    /** Publishes the endpoint on the current app's authenticated transport. */
    Registration register(Kind kind, D2ServiceRouter.Target target, EndpointFactory<B> factory)
            throws IOException;

    /** A transport invokes this only after resolving the caller and authorizing the kernel peer. */
    @FunctionalInterface
    interface EndpointFactory<B> {
        Endpoint<B> open(D2ServiceRouter.App resolvedCaller, D2ServiceRouter.Peer peer, String action)
                throws IOException;
    }

    /** The service side of one admitted session, with cleanup on either side's close or death. */
    interface Endpoint<B> extends AutoCloseable {
        B handle();
        default void validate() throws IOException {}

        @Override
        void close();
    }

    /** The owned client binding and its transport-verified remote identity. */
    interface Binding<B> extends AutoCloseable {
        B handle();

        D2ServiceRouter.Peer peer();

        boolean isAlive();

        @Override
        void close();
    }

    /** Closing retires the published key and closes its admitted sessions. */
    interface Registration extends AutoCloseable {
        @Override
        void close();
    }
}
