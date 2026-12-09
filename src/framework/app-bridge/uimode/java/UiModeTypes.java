/*
 * UiModeTypes.java
 *
 * OH const.build.characteristics -> android.content.res.Configuration
 * UI_MODE_TYPE_*.  The single mapping used by AppSchedulerBridge.buildConfiguration
 * (the uiMode type every Configuration of this process carries) and by the
 * uimode service's getCurrentModeType, so the two cannot disagree (AOSP serves
 * both from UiModeManagerService.mCurUiMode).  No Android types.
 */
package adapter.uimode;

import java.util.Locale;

public final class UiModeTypes {

    public static final int UI_MODE_TYPE_NORMAL = 0x01;
    public static final int UI_MODE_TYPE_DESK = 0x02;
    public static final int UI_MODE_TYPE_CAR = 0x03;
    public static final int UI_MODE_TYPE_TELEVISION = 0x04;
    public static final int UI_MODE_TYPE_WATCH = 0x06;
    public static final int UI_MODE_TYPE_VR_HEADSET = 0x07;

    private UiModeTypes() {
    }

    public static final int UI_MODE_TYPE_MASK = 0x0f;
    public static final int UI_MODE_NIGHT_MASK = 0x30;
    public static final int UI_MODE_NIGHT_NO = 0x10;
    public static final int UI_MODE_NIGHT_YES = 0x20;

    /**
     * Configuration.uiMode of this process before any application override, as
     * AppSchedulerBridge.buildConfiguration has always computed it: night YES for
     * colorMode "dark" (any case), otherwise NO; type from the characteristics
     * (a missing or empty value leaves NORMAL).  The uimode service does not read
     * applied night from here: its missing-colorMode answer is UNKNOWN.
     */
    public static int globalUiMode(String colorMode, String characteristics) {
        int uiMode = UI_MODE_TYPE_NORMAL
                | ("dark".equalsIgnoreCase(colorMode) ? UI_MODE_NIGHT_YES : UI_MODE_NIGHT_NO);
        if (characteristics != null && !characteristics.isEmpty()) {
            uiMode = (uiMode & ~UI_MODE_TYPE_MASK) | forCharacteristics(characteristics);
        }
        return uiMode;
    }

    /** Missing or unrecognised characteristics (phone: "default", "phone") are NORMAL. */
    public static int forCharacteristics(String characteristics) {
        if (characteristics == null || characteristics.isEmpty()) return UI_MODE_TYPE_NORMAL;
        switch (characteristics.toLowerCase(Locale.ROOT)) {
            case "watch": return UI_MODE_TYPE_WATCH;
            case "tv": return UI_MODE_TYPE_TELEVISION;
            case "car": return UI_MODE_TYPE_CAR;
            case "vr": return UI_MODE_TYPE_VR_HEADSET;
            case "desktop": return UI_MODE_TYPE_DESK;
            default: return UI_MODE_TYPE_NORMAL;
        }
    }
}
