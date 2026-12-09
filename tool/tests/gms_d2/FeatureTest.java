package adapter.activity;

import adapter.core.GmsD2Feature;

public final class FeatureTest {
    public static void main(String[] args) {
        if (GmsD2Feature.enabled()) {
            throw new AssertionError("D2 must stay disabled even if the old property is true");
        }
        System.out.println("D2 FEATURE PASS");
    }
}
