/*
 * CameraFeatures.java
 *
 * PackageManager.hasSystemFeature("android.hardware.camera*") answered from the
 * real OH camera ability instead of from "is the camera SA running".
 *
 * Why this exists: the earlier answer came from samgr CheckSystemAbility(3008),
 * which reports whether camera_service is present — not whether the device has
 * a camera, let alone a FRONT one, autofocus or a flash.  Those three features
 * had no mapping at all and fell through to false, so an App asking "do you
 * have a front camera" got a wrong answer on a device that has one.
 *
 * Every rule here is a property of the OH enums (camera_device_ability_items.h)
 * and of the Android feature definitions — not of any particular board.
 *
 * Design: doc/design/core-service/camera_adapter_design.html 8.4.
 */
package adapter.camera;

import java.util.ArrayList;
import java.util.List;

import adapter.core.AdapterLog;

public final class CameraFeatures {

    private static final String TAG = "OH_CameraAdapter";

    private static final String PREFIX = "android.hardware.camera";

    // camera_position_enum
    private static final int OH_POSITION_FRONT = 0;
    private static final int OH_POSITION_BACK = 1;

    // camera_connection_type
    private static final int OH_CONNECTION_BUILTIN = 0;

    // camera_focus_mode_enum
    private static final int OH_FOCUS_CONTINUOUS_AUTO = 1;
    private static final int OH_FOCUS_AUTO = 2;

    // camera_flash_mode_enum (CLOSE means "no flash used", not "no flash")
    private static final int OH_FLASH_CLOSE = 0;

    /** Resolved once per process; null until the first camera.* query. */
    private static List<CameraCharacteristicsBuilder.Ability> sAbilities;
    private static boolean sQueried;

    private CameraFeatures() { }

    /**
     * @return TRUE / FALSE for a camera feature this class can decide, or
     *         {@code null} when the name is not a camera feature or the ability
     *         could not be read — in which case the caller keeps its own
     *         answer rather than getting a fabricated one.
     */
    public static Boolean has(String feature) {
        if (feature == null || !feature.startsWith(PREFIX)) {
            return null;
        }
        List<CameraCharacteristicsBuilder.Ability> abilities = abilities();
        if (abilities == null) {
            return null;   // could not ask; caller falls back
        }
        switch (feature) {
            case "android.hardware.camera.any":
                return !abilities.isEmpty();
            case "android.hardware.camera":
                // Android's plain "camera" feature means a BACK-facing camera.
                return anyPosition(abilities, OH_POSITION_BACK);
            case "android.hardware.camera.front":
                return anyPosition(abilities, OH_POSITION_FRONT);
            case "android.hardware.camera.external":
                return anyExternal(abilities);
            case "android.hardware.camera.autofocus":
                return anyAutofocus(abilities);
            case "android.hardware.camera.flash":
                return anyFlash(abilities);
            default:
                // Other camera.* features (level.full, raw, capability.*,
                // concurrent, ar, …) describe capabilities this bridge does not
                // offer.  Returning null lets the caller answer (false) and log
                // the gap once, instead of this class claiming authority over
                // names it has not modelled.
                return null;
        }
    }

    private static synchronized List<CameraCharacteristicsBuilder.Ability> abilities() {
        if (sQueried) {
            return sAbilities;
        }
        sQueried = true;
        try {
            String[] ids = CameraServiceAdapter.nativeCamList();
            if (ids == null) {
                AdapterLog.w(TAG, "CameraFeatures: camera id list unavailable");
                return null;
            }
            List<CameraCharacteristicsBuilder.Ability> out = new ArrayList<>(ids.length);
            for (String id : ids) {
                String json = CameraServiceAdapter.nativeCamAbility(id);
                if (json == null || json.isEmpty()) {
                    AdapterLog.w(TAG, "CameraFeatures: no ability for camera " + id);
                    continue;
                }
                out.add(CameraCharacteristicsBuilder.parse(id, json));
            }
            sAbilities = out;
            AdapterLog.bridged(TAG, "CameraFeatures: " + out.size() + " camera ability(ies) cached");
        } catch (UnsatisfiedLinkError e) {
            // The camera natives are not registered in this process (no bridge
            // library): say so once and let the caller fall back.
            AdapterLog.w(TAG, "CameraFeatures: camera natives unavailable: " + e);
            sAbilities = null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "CameraFeatures: ability query failed: " + t);
            sAbilities = null;
        }
        return sAbilities;
    }

    private static boolean anyPosition(List<CameraCharacteristicsBuilder.Ability> abilities,
            int ohPosition) {
        for (CameraCharacteristicsBuilder.Ability a : abilities) {
            if (a.ohPosition == ohPosition) {
                return true;
            }
        }
        return false;
    }

    private static boolean anyExternal(List<CameraCharacteristicsBuilder.Ability> abilities) {
        for (CameraCharacteristicsBuilder.Ability a : abilities) {
            if (a.connectionType != OH_CONNECTION_BUILTIN) {
                return true;
            }
        }
        return false;
    }

    private static boolean anyAutofocus(List<CameraCharacteristicsBuilder.Ability> abilities) {
        for (CameraCharacteristicsBuilder.Ability a : abilities) {
            for (int mode : a.focusModes) {
                if (mode == OH_FOCUS_AUTO || mode == OH_FOCUS_CONTINUOUS_AUTO) {
                    return true;
                }
            }
        }
        return false;
    }

    private static boolean anyFlash(List<CameraCharacteristicsBuilder.Ability> abilities) {
        for (CameraCharacteristicsBuilder.Ability a : abilities) {
            if (a.flashAvailable) {
                return true;
            }
            for (int mode : a.flashModes) {
                if (mode != OH_FLASH_CLOSE) {
                    return true;
                }
            }
        }
        return false;
    }
}
