/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import java.io.IOException;
import java.util.Objects;

/** Authenticated acquisition/lifetime logic, using the M4-01 transport unchanged. */
public final class D2ProviderClient<B> {
    public interface Catalogue {
        /** Must verify the local package/UID/user and current installation. */
        D2ServiceRouter.App caller();
        /** Full provider resolution including enabled state, collision and visibility checks. */
        Resolved resolve(String authority);
        /** Recheck installation identity; never just the package's version number. */
        boolean isCurrent(Resolved provider);
        default boolean crossUid(D2ServiceRouter.App caller,Resolved provider){return false;}
    }

    public static final class Resolved {
        public final D2ServiceRouter.Target target;
        public final String authority;
        public final String installation;
        public final boolean enabled;
        public Resolved(D2ServiceRouter.Target target, String authority, String installation, boolean enabled) {
            this.target = Objects.requireNonNull(target);
            if (authority == null || authority.isEmpty() || !authority.equals(target.component)
                    || installation == null || installation.isEmpty()) {
                throw new IllegalArgumentException("Incomplete provider resolution");
            }
            this.authority = authority;
            this.installation = installation;
            this.enabled = enabled;
        }
    }

    public final class Lease implements AutoCloseable {
        private final Resolved provider;
        private D2HandleTransport.Binding<B> binding;
        private boolean closeRequested;
        private Lease(Resolved provider, D2HandleTransport.Binding<B> binding) {
            this.provider = provider;
            this.binding = binding;
        }
        public synchronized B handle() throws IOException {
            if (binding == null || closeRequested) throw new IOException("Provider lease closed");
            try {
                if (!binding.isAlive() || !catalogue.isCurrent(provider)) {
                    throw new IOException("Provider or installation is no longer alive");
                }
                D2ServiceRouter.requireOwner(binding.peer(), provider.target);
                return Objects.requireNonNull(binding.handle(), "Provider Binder missing");
            } catch (IOException | RuntimeException | Error invalid) {
                try { close(); } catch (RuntimeException | Error cleanup) { invalid.addSuppressed(cleanup); }
                throw invalid;
            }
        }
        public Resolved provider() { return provider; }
        @Override public synchronized void close() {
            D2HandleTransport.Binding<B> old = binding;
            closeRequested = true;
            if (old != null) old.close();
            binding = null; // Retain cleanup ownership if close throws; never expose its handle again.
        }
    }

    private final D2HandleTransport<B> transport;
    private final Catalogue catalogue;
    public D2ProviderClient(D2HandleTransport<B> transport, Catalogue catalogue) {
        this.transport = Objects.requireNonNull(transport);
        this.catalogue = Objects.requireNonNull(catalogue);
    }

    public Lease acquire(String authority) throws IOException {
        if (authority == null || authority.isEmpty()) throw new IllegalArgumentException("Empty authority");
        D2ServiceRouter.App caller = Objects.requireNonNull(catalogue.caller(), "Caller unavailable");
        Resolved provider = catalogue.resolve(authority);
        if (provider == null) throw new IOException("Provider is not available to the caller");
        if (!provider.enabled || !authority.equals(provider.authority) || !authority.equals(provider.target.component)
                || !catalogue.isCurrent(provider)) {
            throw new SecurityException("Provider resolution changed");
        }
        if (caller.uid != provider.target.owner.uid && (!provider.target.exported || !catalogue.crossUid(caller,provider))) {
            throw new SecurityException("UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND");
        }
        D2HandleTransport.Binding<B> binding = transport.open(caller,
                D2HandleTransport.Kind.PROVIDER, provider.target, authority);
        if (binding == null) throw new IOException("Provider transport returned no binding");
        try {
            D2ServiceRouter.requireOwner(binding.peer(), provider.target);
            if (!binding.isAlive() || !catalogue.isCurrent(provider) || binding.handle() == null) {
                throw new IOException("Provider admission did not remain valid");
            }
            return new Lease(provider, binding);
        } catch (IOException | RuntimeException | Error invalid) {
            try { binding.close(); } catch (RuntimeException | Error cleanup) { invalid.addSuppressed(cleanup); }
            throw invalid;
        }
    }
}
