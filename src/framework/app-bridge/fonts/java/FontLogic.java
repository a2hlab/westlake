/*
 * FontLogic.java
 *
 * Pure JVM-testable logic for Context.FONT_SERVICE ("font").
 * Read-only preinstalled system FontConfig baseline; privileged font updates
 * fail closed (requires UPDATE_FONTS / fs-verity system updater).
 */
package adapter.fonts;

public final class FontLogic {
    /** FontManager.RESULT_ERROR_FONT_UPDATER_DISABLED = -7. */
    public static final int RESULT_ERROR_FONT_UPDATER_DISABLED = -7;

    private FontLogic() {}

    public static boolean canUpdateSystemFonts() {
        return false;
    }

    public static int updaterDisabledErrorCode() {
        return RESULT_ERROR_FONT_UPDATER_DISABLED;
    }
}
