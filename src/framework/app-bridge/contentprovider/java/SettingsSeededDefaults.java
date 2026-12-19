/*
 * SettingsSeededDefaults.java
 *
 * Values AOSP SettingsProvider seeds into a fresh settings database
 * (DatabaseHelper.onCreate -> loadSettings -> loadGlobalSettings; the
 * provider migrates that database into its XML state on first boot) for keys
 * OH settingsdata has no row for.  OH's row wins; the seed stands in only for
 * a read that succeeded and found no row (answer).  [PARTIAL] OH settingsdata
 * keeps no record of a deleted row, so after a delete the key reads as never
 * set and answers the seed again, where SettingsProvider answers null (call)
 * and no row (query).  A delete made on the OH side does not pass through the
 * bridge, and the bridge translates no Android-side delete (call DELETE_* is
 * not mapped), so there is nowhere to keep a tombstone.  The cursor query
 * Settings.NameValueCache falls back to is answered in SettingsProvider.query's
 * shape (queryRead / columns / row), for every single-name read, seeded or not.
 *
 * Only seeds whose AOSP value this product can state truthfully are listed.
 * Seeds that are live hardware or radio state, that setup flows overwrite, or
 * that name files and components this product does not ship stay absent.
 */
package adapter.contentprovider;

import android.os.Build;
import android.provider.Settings;

import java.util.List;
import java.util.regex.Pattern;

final class SettingsSeededDefaults {
    /**
     * SettingsProvider res/values/defaults.xml def_device_name_simple.  Every
     * translation in the AOSP tree carries the same text, so the default
     * locale's value is the value for all locales.  [PARTIAL] the en-XC
     * pseudo-locale (a developer option) wraps it in bidi marks; not modelled.
     */
    private static final String DEF_DEVICE_NAME_SIMPLE = "%1$s";

    /** SettingsProvider.ALL_COLUMNS: the columns of a null projection. */
    private static final String[] ALL_COLUMNS = new String[] {
            Settings.NameValueTable._ID,
            Settings.NameValueTable.NAME,
            Settings.NameValueTable.VALUE,
            Settings.NameValueTable.IS_PRESERVED_IN_RESTORE,
    };

    // SettingsProvider.Arguments: the selections that name one setting.
    private static final Pattern WHERE_PATTERN_WITH_PARAM_NO_BRACKETS =
            Pattern.compile("[\\s]*name[\\s]*=[\\s]*\\?[\\s]*");
    private static final Pattern WHERE_PATTERN_WITH_PARAM_IN_BRACKETS =
            Pattern.compile("[\\s]*\\([\\s]*name[\\s]*=[\\s]*\\?[\\s]*\\)[\\s]*");
    private static final Pattern WHERE_PATTERN_NO_PARAM_IN_BRACKETS =
            Pattern.compile("[\\s]*\\([\\s]*name[\\s]*=[\\s]*['\"].*['\"][\\s]*\\)[\\s]*");
    private static final Pattern WHERE_PATTERN_NO_PARAM_NO_BRACKETS =
            Pattern.compile("[\\s]*name[\\s]*=[\\s]*['\"].*['\"][\\s]*");

    private SettingsSeededDefaults() {}

    /**
     * The seeded value of {@code name} for a settings GET call
     * ({@code method} names the table, e.g. Settings.CALL_METHOD_GET_GLOBAL),
     * or null when AOSP seeds nothing there.
     */
    static String get(String method, String name) {
        if (Settings.CALL_METHOD_GET_GLOBAL.equals(method)
                && Settings.Global.DEVICE_NAME.equals(name)) {
            // DatabaseHelper.getDefaultDeviceName(): Resources.getString formats
            // def_device_name_simple with Build.MODEL (this device's model,
            // never null: Build reports "unknown" when the property is unset).
            // The key is in no MOVED_TO_* set, so only the global table has it.
            // [PARTIAL] a name the user gave the device on the OH side is not
            // reflected; this is the name of a device nobody renamed.
            return String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL);
        }
        return null;
    }

    /**
     * The value of a seeded key given OH's read of it: the OH row (null for a
     * stored NULL, as SettingsProvider returns a null value), the seed when
     * the read succeeded with no row, null when the read failed.  A
     * failed read is never answered with the seed: OH may hold a row that
     * could not be read, and a reader's cache would keep the wrong value.
     */
    static String answer(String method, String name, OhSettingRead read) {
        switch (read.status) {
            case OhSettingRead.PRESENT:
                return read.value;
            case OhSettingRead.ABSENT:
                // [PARTIAL] never set and deleted read alike (class comment).
                return get(method, name);
            default:
                return null;
        }
    }

    /**
     * {GET method, name} when a settings query (URI path segments, selection,
     * selection args) reads one setting of the global, secure or system table
     * as SettingsProvider.Arguments accepts it: content://settings/<table> with
     * "name=?" and one argument or name='<name>', or
     * content://settings/<table>/<name> with no selection.  Null for any other
     * query, which keeps its existing route.
     */
    static String[] queryRead(List<String> segments, String where, String[] whereArgs) {
        if (segments == null || segments.isEmpty()) return null;
        String name = null;
        if (segments.size() == 1 && where != null) {
            if ((WHERE_PATTERN_WITH_PARAM_NO_BRACKETS.matcher(where).matches()
                    || WHERE_PATTERN_WITH_PARAM_IN_BRACKETS.matcher(where).matches())
                    && whereArgs != null && whereArgs.length == 1) {
                name = whereArgs[0];
            } else if (WHERE_PATTERN_NO_PARAM_NO_BRACKETS.matcher(where).matches()
                    || WHERE_PATTERN_NO_PARAM_IN_BRACKETS.matcher(where).matches()) {
                final int startIndex = Math.max(where.indexOf("'"), where.indexOf("\"")) + 1;
                final int endIndex = Math.max(where.lastIndexOf("'"), where.lastIndexOf("\""));
                name = where.substring(startIndex, endIndex);
            }
        } else if (segments.size() == 2 && where == null && whereArgs == null) {
            name = segments.get(1);
        }
        // The table segment ("global", "secure", "system") is what the GET
        // call method names (Settings.CALL_METHOD_GET_GLOBAL = "GET_global").
        String method = "GET_" + segments.get(0);
        boolean table = Settings.CALL_METHOD_GET_GLOBAL.equals(method)
                || Settings.CALL_METHOD_GET_SECURE.equals(method)
                || Settings.CALL_METHOD_GET_SYSTEM.equals(method);
        return name != null && table ? new String[] {method, name} : null;
    }

    /**
     * SettingsProvider.normalizeProjection: null means ALL_COLUMNS; a column
     * outside them is an IllegalArgumentException with AOSP's text.
     */
    static String[] columns(String[] projection) {
        if (projection == null) return ALL_COLUMNS;
        for (String column : projection) {
            boolean known = false;
            for (String c : ALL_COLUMNS) {
                if (c.equals(column)) known = true;
            }
            if (!known) throw new IllegalArgumentException("Invalid column: " + column);
        }
        return projection;
    }

    /**
     * SettingsProvider.appendSettingToCursor for one present setting.
     * [PARTIAL] _id is null: there is no SettingsState row id to report.
     * is_preserved_in_restore is "false", as for any value not restored.
     */
    static Object[] row(String[] columns, String name, String value) {
        Object[] values = new Object[columns.length];
        for (int i = 0; i < columns.length; i++) {
            if (Settings.NameValueTable.NAME.equals(columns[i])) {
                values[i] = name;
            } else if (Settings.NameValueTable.VALUE.equals(columns[i])) {
                values[i] = value;
            } else if (Settings.NameValueTable.IS_PRESERVED_IN_RESTORE.equals(columns[i])) {
                values[i] = String.valueOf(false);
            }
        }
        return values;
    }
}
