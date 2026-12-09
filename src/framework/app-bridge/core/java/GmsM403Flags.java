/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.core;

import android.os.SystemProperties;

/** Every sub-capability defaults OFF. Fresh gates reject new bridge work; already-issued handles retain their normal lifetime. */
public final class GmsM403Flags {
    private GmsM403Flags() {}
    public static boolean d2() {return GmsD2Feature.enabled();}
    public static boolean content() {return d2()&&SystemProperties.getBoolean("persist.nanhaiplus.gms.content",false);}
    public static boolean visibility() {return d2()&&SystemProperties.getBoolean("persist.nanhaiplus.gms.visibility",false);}
    public static boolean dynamicReceivers() {return d2()&&SystemProperties.getBoolean("persist.nanhaiplus.gms.dynamic_receivers",false);}
    public static boolean manifestReceivers() {return d2()&&SystemProperties.getBoolean("persist.nanhaiplus.gms.manifest_receivers",false);}
    /** Snapshot the broadcast dispatch lanes using a single read of the D2 gate. */
    public static BroadcastRoutes broadcastRoutes() {
        boolean enabled=d2();
        return new BroadcastRoutes(
                enabled&&SystemProperties.getBoolean("persist.nanhaiplus.gms.manifest_receivers",false),
                enabled&&SystemProperties.getBoolean("persist.nanhaiplus.gms.dynamic_receivers",false));
    }
    public record BroadcastRoutes(boolean manifest,boolean dynamic) {}
    public static boolean anyEnabled() {return d2()&&(content()||visibility()||dynamicReceivers()||manifestReceivers());}
}
