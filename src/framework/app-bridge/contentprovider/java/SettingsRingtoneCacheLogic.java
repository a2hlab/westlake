/*
 * SettingsRingtoneCacheLogic.java
 *
 * Pure Java routing & fail-closed mode validation for AOSP SettingsProvider's
 * three default-sound cache URIs:
 *   - content://[user@]settings/system/alarm_alert_cache
 *   - content://[user@]settings/system/ringtone_cache
 *   - content://[user@]settings/system/notification_sound_cache
 *
 * AOSP RingtoneManager / MediaPlayer.setDataSource(Context, DEFAULT_*_URI) opens
 * these cache URIs read-only via ContentProvider.openFile().  OHOS settingsdata
 * DataShare exposes key/value rows only (no file provider: extSpCtl is nullptr),
 * so forwarding these URIs to OH DataShare always threw FileNotFoundException
 * and cascaded into a NullPointerException in MediaPlayer.setDataSource().
 */
package adapter.contentprovider;

import java.util.List;
import java.util.function.Predicate;

public final class SettingsRingtoneCacheLogic {
    public static final String CACHE_ALARM = "alarm_alert_cache";
    public static final String CACHE_RINGTONE = "ringtone_cache";
    public static final String CACHE_NOTIFICATION = "notification_sound_cache";

    // Real, world-readable OHOS system audio files (0644 u:object_r:system_etc_file:s0).
    // PCM WAV files are preferred first so MediaPlayer decodes cleanly even without an
    // external Ogg MediaExtractor service; Ogg files act as fallback when WAV is absent.
    private static final String[] ALARM_AND_RINGTONE_CANDIDATES = new String[] {
            "/system/etc/graphic/bootsound.wav",
            "/system/etc/demo.wav",
            "/system/etc/capture.ogg",
            "/system/etc/arkui/timepicker.ogg",
    };

    private static final String[] NOTIFICATION_CANDIDATES = new String[] {
            "/system/etc/graphic/bootsound.wav",
            "/system/etc/capture.ogg",
            "/system/etc/arkui/timepicker.ogg",
            "/system/etc/demo.wav",
    };

    private SettingsRingtoneCacheLogic() {}

    /**
     * Accepts {@code "settings"} or {@code "<digits>@settings"} (e.g. {@code "200@settings"}
     * from multi-user ContentResolver URIs), rejecting all other authorities.
     */
    public static boolean isSettingsAuthority(String authority) {
        if (authority == null || authority.isEmpty()) return false;
        if ("settings".equals(authority)) return true;
        int at = authority.indexOf('@');
        if (at <= 0 || !authority.substring(at + 1).equals("settings")) return false;
        for (int i = 0; i < at; i++) {
            char c = authority.charAt(i);
            if (c < '0' || c > '9') return false;
        }
        return true;
    }

    /**
     * Returns the cache key ({@link #CACHE_ALARM}, {@link #CACHE_RINGTONE}, or
     * {@link #CACHE_NOTIFICATION}) iff {@code segments} is exactly
     * {@code ["system", "<cache_key>"]}; {@code null} for all other paths.
     */
    public static String resolveCacheKey(List<String> segments) {
        if (segments == null || segments.size() != 2) return null;
        if (!"system".equals(segments.get(0))) return null;
        String key = segments.get(1);
        if (CACHE_ALARM.equals(key) || CACHE_RINGTONE.equals(key) || CACHE_NOTIFICATION.equals(key)) {
            return key;
        }
        return null;
    }

    /**
     * AOSP SettingsProvider requires {@code WRITE_SETTINGS} for any write mode on
     * ringtone cache URIs.  Ordinary callers are admitted strictly for read-only
     * {@code "r"} mode; every other mode fails closed.
     */
    public static boolean isReadOnlyMode(String mode) {
        return "r".equals(mode);
    }

    /**
     * Selects the first readable OHOS system sound file for {@code cacheKey}, or
     * {@code null} if no candidate file exists / is readable.
     */
    public static String selectBackingFile(String cacheKey, Predicate<String> isReadableFile) {
        if (cacheKey == null || isReadableFile == null) return null;
        String[] candidates;
        if (CACHE_ALARM.equals(cacheKey) || CACHE_RINGTONE.equals(cacheKey)) {
            candidates = ALARM_AND_RINGTONE_CANDIDATES;
        } else if (CACHE_NOTIFICATION.equals(cacheKey)) {
            candidates = NOTIFICATION_CANDIDATES;
        } else {
            return null;
        }
        for (String path : candidates) {
            if (isReadableFile.test(path)) {
                return path;
            }
        }
        return null;
    }

    /** MIME type matching the resolved backing file extension. */
    public static String mimeTypeForPath(String path) {
        if (path == null) return null;
        if (path.endsWith(".wav")) return "audio/wav";
        if (path.endsWith(".ogg")) return "audio/ogg";
        if (path.endsWith(".mp3")) return "audio/mpeg";
        return "application/octet-stream";
    }
}
