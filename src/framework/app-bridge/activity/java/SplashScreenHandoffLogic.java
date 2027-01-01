/*
 * SplashScreenHandoffLogic.java
 *
 * Pure JVM-testable decision & color helpers for SplashScreenHandoff:
 *   - nonTransparentOrNull: rejects unset or alpha==0 color values
 *   - fallbackBackgroundColor: night -> BLACK (0xFF000000), day -> WHITE (0xFFFFFFFF)
 *   - forceOpaque: ensures splash background alpha channel is 0xFF
 *   - shouldHandoff: gates handoff strictly on handleSplashScreenExit && non-null token/activity
 */
package adapter.activity;

public final class SplashScreenHandoffLogic {
    public static final int COLOR_BLACK = 0xFF000000;
    public static final int COLOR_WHITE = 0xFFFFFFFF;

    private SplashScreenHandoffLogic() {}

    public static boolean shouldHandoff(
            Object token, Object activity, boolean handleSplashScreenExit) {
        return handleSplashScreenExit && token != null && activity != null;
    }

    /**
     * Guard before creating & attaching SplashScreenView to decor (668a647 case 4):
     * activity must not be finishing/destroyed, decor must be attached to a window,
     * and the exit listener must still be registered.
     */
    public static boolean canAttach(
            boolean finishing, boolean destroyed, boolean attachedToWindow,
            boolean hasExitListener) {
        return !finishing && !destroyed && attachedToWindow && hasExitListener;
    }

    /**
     * Guard before handing SplashScreenView over to exit listener (668a647 case 6):
     * activity must not be finishing or destroyed and exit listener must still be registered;
     * otherwise the temporary SplashScreenView must be removed immediately.
     */
    public static boolean canHandOver(
            boolean finishing, boolean destroyed, boolean hasExitListener) {
        return !finishing && !destroyed && hasExitListener;
    }

    public static Integer nonTransparentOrNull(Integer color) {
        if (color == null) {
            return null;
        }
        int alpha = (color >>> 24) & 0xFF;
        return alpha != 0 ? color : null;
    }

    public static int fallbackBackgroundColor(boolean isNightMode) {
        return isNightMode ? COLOR_BLACK : COLOR_WHITE;
    }

    public static int forceOpaque(int color) {
        return color | 0xFF000000;
    }
}
