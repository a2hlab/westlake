/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.core;

/** Unified D2 gate facade. Every capability tracks {@link GmsD2Feature#enabled()} (default OFF).
 * Fresh gates reject new bridge work; already-issued handles retain their normal lifetime. */
public final class GmsM403Flags {
    private GmsM403Flags() {}
    public static boolean d2() {return GmsD2Feature.enabled();}
    public static boolean content() {return d2();}
    public static boolean visibility() {return d2();}
    public static boolean dynamicReceivers() {return d2();}
    public static boolean manifestReceivers() {return d2();}
    /** Snapshot the broadcast dispatch lanes using a single read of the D2 gate. */
    public static BroadcastRoutes broadcastRoutes() {
        boolean enabled = d2();
        return new BroadcastRoutes(enabled, enabled);
    }
    public record BroadcastRoutes(boolean manifest, boolean dynamic) {}
    /** Snapshot package-read routing and redaction flags once per call so mid-call flips cannot tear a single query. */
    public static PackageReadFlags packageReadFlags() {
        return readPackageFlags();
    }

    private static PackageReadFlags readPackageFlags() {
        boolean enabled = d2();
        if (!enabled) return new PackageReadFlags(false, false, false, false);
        return new PackageReadFlags(true, true, true, true);
    }
    public record PackageReadFlags(boolean d2, boolean visibility, boolean content, boolean anyEnabled) {}
    public static boolean anyEnabled() {
        return d2();
    }
}
