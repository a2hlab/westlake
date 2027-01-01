/*
 * ScreenLayoutLogic.java
 *
 * Pure-JVM implementation of AOSP's Configuration.reduceScreenLayout size-class and
 * long-screen derivation (ported from upstream commit 3a1d930).
 *
 * Previously AppSchedulerBridge derived SCREENLAYOUT_SIZE_* from smallestScreenWidthDp
 * alone with an ad-hoc 480dp cutoff, classifying every standard phone (<480dp wide, e.g.
 * 384x810dp / 411x795dp) as SCREENLAYOUT_SIZE_SMALL (which Android reserves for screens
 * whose long side is under 470dp). That broke Google Play device compatibility filtering
 * (Uber, X, Waze -> "only for your other devices") and layout-small vs layout-normal
 * resource selection.
 */
package adapter.window;

public final class ScreenLayoutLogic {

    // Exact AOSP android.content.res.Configuration constants (pure ints for host JVM tests).
    public static final int SCREENLAYOUT_SIZE_SMALL = 0x01;
    public static final int SCREENLAYOUT_SIZE_NORMAL = 0x02;
    public static final int SCREENLAYOUT_SIZE_LARGE = 0x03;
    public static final int SCREENLAYOUT_SIZE_XLARGE = 0x04;
    public static final int SCREENLAYOUT_SIZE_MASK = 0x0f;

    public static final int SCREENLAYOUT_LONG_NO = 0x10;
    public static final int SCREENLAYOUT_LONG_YES = 0x20;
    public static final int SCREENLAYOUT_LONG_MASK = 0x30;

    public static final int SCREENLAYOUT_LAYOUTDIR_LTR = 0x40;
    public static final int SCREENLAYOUT_LAYOUTDIR_MASK = 0xc0;

    private ScreenLayoutLogic() {}

    /**
     * Compute {@code Configuration.screenLayout} size, long, and default LTR layoutdir bits
     * from the screen's width and height in dp using AOSP's Configuration.reduceScreenLayout
     * thresholds.
     */
    public static int computeScreenLayout(int screenWidthDp, int screenHeightDp) {
        return applySizeAndLong(SCREENLAYOUT_LAYOUTDIR_LTR, screenWidthDp, screenHeightDp);
    }

    /**
     * Replace the size and long bits in {@code existingScreenLayout} while preserving any
     * existing layout direction / round bits.
     */
    public static int applySizeAndLong(int existingScreenLayout, int screenWidthDp, int screenHeightDp) {
        int preserved = existingScreenLayout & ~(SCREENLAYOUT_SIZE_MASK | SCREENLAYOUT_LONG_MASK);
        if ((preserved & SCREENLAYOUT_LAYOUTDIR_MASK) == 0) {
            preserved |= SCREENLAYOUT_LAYOUTDIR_LTR;
        }
        int longDp = Math.max(screenWidthDp, screenHeightDp);
        int shortDp = Math.min(screenWidthDp, screenHeightDp);
        final int sizeMask;
        final boolean longScreen;
        if (longDp < 470) {
            sizeMask = SCREENLAYOUT_SIZE_SMALL;
            longScreen = false;
        } else {
            if (longDp >= 960 && shortDp >= 720) {
                sizeMask = SCREENLAYOUT_SIZE_XLARGE;
            } else if (longDp >= 640 && shortDp >= 480) {
                sizeMask = SCREENLAYOUT_SIZE_LARGE;
            } else {
                sizeMask = SCREENLAYOUT_SIZE_NORMAL;
            }
            longScreen = (longDp * 3) / 5 >= shortDp - 1;
        }
        return preserved | sizeMask | (longScreen ? SCREENLAYOUT_LONG_YES : SCREENLAYOUT_LONG_NO);
    }
}
