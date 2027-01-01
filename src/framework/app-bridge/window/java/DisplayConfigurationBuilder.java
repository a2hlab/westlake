/*
 * DisplayConfigurationBuilder.java
 *
 * Single source for the display-derived geometry of an Android Configuration:
 * WindowConfiguration bounds / appBounds / maxBounds / windowingMode /
 * activityType / rotation and the screen dp fields.  Mirrors what AOSP's WMS
 * computes server-side (DisplayContent.computeScreenAppConfiguration):
 *   bounds, maxBounds = the display area
 *   appBounds         = display minus the decor insets (navigation bar)
 *   screenWidthDp/HeightDp = the config frame (display minus status and
 *                       navigation bars) in dp
 *
 * Three producers hand a Configuration to the app and must agree, or every
 * first relayout looks like a configuration change to ViewRootImpl:
 *   AppSchedulerBridge.buildConfiguration  (bindApplication / LaunchActivityItem)
 *   WindowSessionAdapter relayout          (outMergedConfiguration)
 *   WindowSessionAdapter reversePushSize   (IWindow.resized on rotation)
 *
 * Bar heights: before any window exists there is no OH avoid area to query
 * (OH GetAvoidAreaByType needs a windowId and Display.GetAvailableArea returns
 * the full display on this device), so the heights come from framework-res
 * status_bar_height / navigation_bar_height, the same channel apps read
 * (both 48dp).  Read as dp and scaled here so the value does not depend on the
 * DisplayMetrics Resources.getSystem() happens to hold at call time.
 */
package adapter.window;

import android.app.WindowConfiguration;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.graphics.Rect;
import android.util.TypedValue;

import adapter.core.AdapterLog;

public final class DisplayConfigurationBuilder {
    private static final String TAG = "OH_DisplayCfg";
    private static final float DEFAULT_BAR_DP = 48f;

    private DisplayConfigurationBuilder() {}

    /**
     * Write the display-derived geometry into {@code cfg}.
     *
     * @param widthPx    display width in px (after rotation)
     * @param heightPx   display height in px (after rotation)
     * @param densityDpi logical density
     * @param rotation   Surface.ROTATION_*
     */
    public static void apply(Configuration cfg, int widthPx, int heightPx,
                             int densityDpi, int rotation) {
        if (cfg == null || widthPx <= 0 || heightPx <= 0) return;
        final float density = (densityDpi > 0 ? densityDpi : 160) / 160f;
        final int statusPx = Math.round(barDp("status_bar_height") * density);
        final int navPx = Math.round(barDp("navigation_bar_height") * density);

        final Rect display = new Rect(0, 0, widthPx, heightPx);
        final Rect appBounds = new Rect(0, 0, widthPx, Math.max(0, heightPx - navPx));
        final int configH = Math.max(0, heightPx - statusPx - navPx);

        WindowConfiguration wc = cfg.windowConfiguration;
        wc.setBounds(display);
        wc.setMaxBounds(display);
        wc.setAppBounds(appBounds);
        wc.setWindowingMode(WindowConfiguration.WINDOWING_MODE_FULLSCREEN);
        wc.setActivityType(WindowConfiguration.ACTIVITY_TYPE_STANDARD);
        wc.setRotation(rotation);

        if (densityDpi > 0) cfg.densityDpi = densityDpi;
        cfg.screenWidthDp = (int) (widthPx / density + 0.5f);
        cfg.screenHeightDp = (int) (configH / density + 0.5f);
        // Rotation-invariant, as DisplayContent.computeSizeRanges derives it: the
        // smallest width the display can present across rotations, i.e. its
        // shorter side.  min(screenWidthDp, screenHeightDp) would shrink it in
        // landscape (bars are taken out of screenHeightDp) and report a
        // CONFIG_SMALLEST_SCREEN_SIZE change that a real device never sends.
        cfg.smallestScreenWidthDp = (int) (Math.min(widthPx, heightPx) / density + 0.5f);
        cfg.screenLayout = ScreenLayoutLogic.applySizeAndLong(
                cfg.screenLayout, cfg.screenWidthDp, cfg.screenHeightDp);
        cfg.orientation = widthPx >= heightPx
                ? Configuration.ORIENTATION_LANDSCAPE : Configuration.ORIENTATION_PORTRAIT;
    }

    /** One-line summary for logs. */
    public static String describe(Configuration cfg) {
        if (cfg == null) return "null";
        WindowConfiguration wc = cfg.windowConfiguration;
        return "bounds=" + wc.getBounds() + " appBounds=" + wc.getAppBounds()
                + " maxBounds=" + wc.getMaxBounds() + " mode=" + wc.getWindowingMode()
                + " dp=" + cfg.screenWidthDp + "x" + cfg.screenHeightDp
                + " sw=" + cfg.smallestScreenWidthDp + " dpi=" + cfg.densityDpi;
    }

    /** Raw dp value of a framework-res dimen, independent of current metrics. */
    private static float barDp(String dimenName) {
        try {
            Resources sys = Resources.getSystem();
            int id = sys.getIdentifier(dimenName, "dimen", "android");
            if (id != 0) {
                TypedValue tv = new TypedValue();
                sys.getValue(id, tv, true);
                if (tv.type == TypedValue.TYPE_DIMENSION
                        && ((tv.data >> TypedValue.COMPLEX_UNIT_SHIFT) & TypedValue.COMPLEX_UNIT_MASK)
                                == TypedValue.COMPLEX_UNIT_DIP) {
                    return TypedValue.complexToFloat(tv.data);
                }
                // Not a dp dimension: fall back to px at the system density.
                return sys.getDimension(id) / sys.getDisplayMetrics().density;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "barDp(" + dimenName + ") failed: " + t);
        }
        return DEFAULT_BAR_DP;
    }
}
