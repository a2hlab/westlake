/*
 * Copyright (C) 2026 Nanhai+ contributors
 * SPDX-License-Identifier: Apache-2.0
 *
 * Android 11+ visibility decisions for the opt-in GMS route. Compare AOSP 17
 * AppsFilterBase and AppsFilterUtils. No permission to use a component or its
 * data is granted by a VISIBLE result.
 */
package adapter.packagemanager;

import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/** Immutable, per-installation snapshot. All inputs come from the trusted package catalogue. */
public final class GmsPackageVisibility {
    public static final String QUERY_ALL = "android.permission.QUERY_ALL_PACKAGES";

    public enum Reason {
        SELF_UID, FILTERING_DISABLED, FORCE_QUERYABLE, QUERY_ALL_PACKAGES,
        QUERIES_PACKAGE, QUERIES_COMPONENT, INSTALL_RELATION, USES_LIBRARY,
        INTERACTION, HIDDEN, OTHER_USER, NOT_INSTALLED
    }

    /** The transport authenticates this UID; packageName is verified against the catalogue. */
    public static final class Caller {
        public final int uid;
        public final int user;
        public final String packageName;
        public final long installGeneration;
        public Caller(int uid, int user, String packageName, long installGeneration) {
            requireIdentity(uid, user, packageName, installGeneration);
            this.uid = uid;
            this.user = user;
            this.packageName = packageName;
            this.installGeneration = installGeneration;
        }
    }

    /**
     * Component targets are the result of Android IntentFilter/authority matching, not
     * package names supplied by the querying app. Relationship sets are trusted PMS
     * facts (installer/update owner, uses-library, or a still-live interaction grant).
     * forceQueryable is installation/system policy, never an app's asserted flag.
     */
    public static final class PackageFacts {
        public final int uid;
        public final int user;
        public final String name;
        public final long generation;
        public final boolean forceQueryable;
        public final boolean visibilityFiltering;
        private final Set<String> permissions;
        private final Set<String> queriesPackages;
        private final Set<String> componentTargets;
        private final Set<String> installRelations;
        private final Set<String> libraryTargets;
        private final Set<String> interactionTargets;

        public PackageFacts(int uid, int user, String name, long generation,
                boolean forceQueryable, boolean visibilityFiltering,
                Set<String> permissions, Set<String> queriesPackages,
                Set<String> componentTargets, Set<String> installRelations,
                Set<String> libraryTargets, Set<String> interactionTargets) {
            requireIdentity(uid, user, name, generation);
            this.uid = uid;
            this.user = user;
            this.name = name;
            this.generation = generation;
            this.forceQueryable = forceQueryable;
            this.visibilityFiltering = visibilityFiltering;
            this.permissions = copy(permissions);
            this.queriesPackages = copy(queriesPackages);
            this.componentTargets = copy(componentTargets);
            this.installRelations = copy(installRelations);
            this.libraryTargets = copy(libraryTargets);
            this.interactionTargets = copy(interactionTargets);
        }
    }

    private final Map<String, PackageFacts> packages;

    public GmsPackageVisibility(Collection<PackageFacts> completeCatalogue) {
        Objects.requireNonNull(completeCatalogue, "Complete catalogue unavailable");
        Map<String, PackageFacts> built = new HashMap<>();
        for (PackageFacts facts : completeCatalogue) {
            Objects.requireNonNull(facts, "Incomplete catalogue row");
            if (built.put(key(facts.user, facts.name), facts) != null) {
                throw new IllegalArgumentException("Duplicate installed package");
            }
        }
        packages = Collections.unmodifiableMap(built);
    }

    public Reason reason(Caller caller, int targetUser, String targetPackage) {
        Objects.requireNonNull(caller, "Trusted caller unavailable");
        PackageFacts calling = packages.get(key(caller.user, caller.packageName));
        if (calling == null || calling.uid != caller.uid
                || calling.generation != caller.installGeneration) {
            throw new SecurityException("Caller identity or installation changed");
        }
        if (targetUser != caller.user) return Reason.OTHER_USER;
        PackageFacts target = packages.get(key(targetUser, targetPackage));
        if (target == null) return Reason.NOT_INSTALLED;
        if (target.uid == caller.uid) return Reason.SELF_UID;
        if (target.forceQueryable) return Reason.FORCE_QUERYABLE;
        // Android shared UIDs combine their members' visibility declarations.
        for (PackageFacts member : packages.values()) {
            if (member.uid != caller.uid || member.user != caller.user) continue;
            if (!member.visibilityFiltering) return Reason.FILTERING_DISABLED;
            if (member.permissions.contains(QUERY_ALL)) return Reason.QUERY_ALL_PACKAGES;
            if (member.queriesPackages.contains(targetPackage)) return Reason.QUERIES_PACKAGE;
            if (member.componentTargets.contains(targetPackage)) return Reason.QUERIES_COMPONENT;
            if (member.installRelations.contains(targetPackage)) return Reason.INSTALL_RELATION;
            if (member.libraryTargets.contains(targetPackage)) return Reason.USES_LIBRARY;
            if (member.interactionTargets.contains(targetPackage)) return Reason.INTERACTION;
        }
        return Reason.HIDDEN;
    }

    public boolean canQuery(Caller caller, int targetUser, String targetPackage) {
        Reason reason = reason(caller, targetUser, targetPackage);
        return reason != Reason.HIDDEN && reason != Reason.OTHER_USER
                && reason != Reason.NOT_INSTALLED;
    }

    private static String key(int user, String name) {
        if (user < 0 || name == null || name.isEmpty()) {
            throw new IllegalArgumentException("Invalid package query");
        }
        return user + ":" + name;
    }

    private static Set<String> copy(Set<String> source) {
        Objects.requireNonNull(source, "Visibility metadata unavailable");
        Set<String> values = new HashSet<>();
        for (String value : source) {
            if (value == null || value.isEmpty()) {
                throw new IllegalArgumentException("Incomplete visibility metadata");
            }
            values.add(value);
        }
        return Collections.unmodifiableSet(values);
    }

    private static void requireIdentity(int uid, int user, String name, long generation) {
        key(user, name);
        if (uid < 0 || generation <= 0) throw new IllegalArgumentException("Incomplete identity");
    }
}
