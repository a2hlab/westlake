/*
 * IrisLogic.java
 *
 * Pure JVM-testable logic for Context.IRIS_SERVICE ("iris") fail-closed baseline.
 */
package adapter.biometrics;

public final class IrisLogic {
    private IrisLogic() {}

    public static boolean isHardwareDetected() {
        return false;
    }

    public static boolean canRegisterAuthenticators() {
        return false;
    }
}
