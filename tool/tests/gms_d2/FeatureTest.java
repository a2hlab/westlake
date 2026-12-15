package adapter.activity;

import adapter.core.GmsD2Feature;

public final class FeatureTest {
    public static void main(String[] args) {
        boolean expected = Boolean.parseBoolean(System.getProperty("persist.oh.adapter.gms_d2", "false"));
        if (GmsD2Feature.enabled() != expected) {
            throw new AssertionError("GmsD2Feature.enabled() mismatch: expected=" + expected);
        }
        // Verify dynamic read (no static-final latch): toggle true -> false -> restore.
        String prev = System.getProperty("persist.oh.adapter.gms_d2");
        System.setProperty("persist.oh.adapter.gms_d2", "true");
        if (!GmsD2Feature.enabled()) {
            throw new AssertionError("GmsD2Feature did not enable when persist.oh.adapter.gms_d2=true");
        }
        System.setProperty("persist.oh.adapter.gms_d2", "false");
        if (GmsD2Feature.enabled()) {
            throw new AssertionError("GmsD2Feature latched true after flip to false");
        }
        if (prev == null) System.clearProperty("persist.oh.adapter.gms_d2");
        else System.setProperty("persist.oh.adapter.gms_d2", prev);
        System.out.println("D2 FEATURE PASS expected=" + expected);
    }
}
