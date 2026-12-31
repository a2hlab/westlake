/*
 * ConsumerIrLogic.java
 *
 * Pure, host-testable logic for Context.CONSUMER_IR_SERVICE ("consumer_ir").
 */
package adapter.hardware;

public final class ConsumerIrLogic {
    private ConsumerIrLogic() {}

    public static boolean hasIrEmitter() {
        return false;
    }

    public static int[] getCarrierFrequencies() {
        return new int[0];
    }

    public static void checkOwnPackage(String requestedPkg, String myPkg) {
        if (requestedPkg != null && !requestedPkg.isEmpty()
                && (myPkg == null || !myPkg.equals(requestedPkg))) {
            throw new SecurityException("Foreign package consumer_ir access denied: " + requestedPkg);
        }
    }

    public static void validateTransmitArgs(int carrierFrequency, int[] pattern) {
        if (carrierFrequency <= 0) {
            throw new IllegalArgumentException("carrierFrequency must be positive: " + carrierFrequency);
        }
        if (pattern == null || pattern.length == 0) {
            throw new IllegalArgumentException("pattern must be non-empty");
        }
    }
}
