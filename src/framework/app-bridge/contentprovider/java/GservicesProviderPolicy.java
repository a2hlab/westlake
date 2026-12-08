/*
 * Copyright (C) 2026 Nanhai+ contributors
 * SPDX-License-Identifier: Apache-2.0
 *
 * The API 35 owner transition is also documented by westlake commits
 * f88506dce0abfa82327964febcd27ed686c2bc0c and
 * 2906f8710de1cd8a0fb21b52c03a9fc01d1e6b07 (Apache-2.0).
 * Only the ownership/read-path distinction is used; no database mirroring.
 */
package adapter.contentprovider;

import java.util.Collection;
import java.util.Objects;

/** Pure ownership policy; it never opens or writes a package's private database. */
public final class GservicesProviderPolicy {
    public static final String GSERVICES = "com.google.android.gsf.gservices";
    public static final String SETTINGS = "com.google.settings";
    public static final String GMS = "com.google.android.gms";
    public static final String GSF = "com.google.android.gsf";

    public enum Status { RESOLVED, ABSENT, COLLISION, WRONG_OWNER, UNVERIFIED_IDENTITY, UNKNOWN_CONFIGURATION, OUT_OF_SCOPE }

    /** Resource and PM-enabled state has already been resolved for the actual API/configuration. */
    public static final class Provider {
        public final String authority;
        public final String packageName;
        public final String component;
        public final String process;
        public final int uid;
        public final int user;
        public final long generation;
        public final boolean enabled;
        public final boolean verifiedInstallation;

        public Provider(String authority, String packageName, String component, String process,
                int uid, int user, long generation, boolean enabled, boolean verifiedInstallation) {
            if (empty(authority) || empty(packageName) || empty(component) || empty(process)
                    || uid < 0 || user < 0 || generation <= 0) {
                throw new IllegalArgumentException("Incomplete provider identity");
            }
            this.authority = authority;
            this.packageName = packageName;
            this.component = component;
            this.process = process;
            this.uid = uid;
            this.user = user;
            this.generation = generation;
            this.enabled = enabled;
            this.verifiedInstallation = verifiedInstallation;
        }
    }

    public static final class Resolution {
        public final Status status;
        public final Provider provider;
        private Resolution(Status status, Provider provider) {
            this.status = status;
            this.provider = provider;
        }
    }

    private GservicesProviderPolicy() {}

    /** The switch comes from the actual installed GMS resources, never an SDK-only guess. */
    public static Resolution resolve(int user, String authority, Boolean gservicesInGms,
            Collection<Provider> completeProviders) {
        return resolve(user,authority,gservicesInGms,34,completeProviders);
    }
    public static Resolution resolve(int user,String authority,Boolean gservicesInGms,int sdk,
            Collection<Provider> completeProviders) {
        if (user < 0) throw new IllegalArgumentException("Invalid user");
        Objects.requireNonNull(completeProviders, "Provider catalogue unavailable");
        if (!GSERVICES.equals(authority) && !SETTINGS.equals(authority)) {
            return new Resolution(Status.OUT_OF_SCOPE, null);
        }
        if (sdk<35 && GSERVICES.equals(authority) && gservicesInGms == null) {
            return new Resolution(Status.UNKNOWN_CONFIGURATION, null);
        }
        Provider selected = null;
        for (Provider provider : completeProviders) {
            Objects.requireNonNull(provider, "Incomplete provider catalogue");
            if (!authority.equals(provider.authority) || provider.user != user || !provider.enabled) {
                continue;
            }
            if (selected != null) return new Resolution(Status.COLLISION, null);
            selected = provider;
        }
        if (selected == null) return new Resolution(Status.ABSENT, null);
        String expected = sdk>=35 || (GSERVICES.equals(authority) && Boolean.TRUE.equals(gservicesInGms)) ? GMS : GSF;
        if (!expected.equals(selected.packageName)) return new Resolution(Status.WRONG_OWNER, null);
        if (!selected.verifiedInstallation) return new Resolution(Status.UNVERIFIED_IDENTITY, null);
        return new Resolution(Status.RESOLVED, selected);
    }

    private static boolean empty(String value) { return value == null || value.isEmpty(); }
}
