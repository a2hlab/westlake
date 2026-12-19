/*
 * OhSettingRead.java
 *
 * One key of an OH settingsdata KEYWORD/VALUE table, with the three outcomes
 * kept apart: PRESENT (value), ABSENT (the query succeeded and returned no
 * row), FAILED (anything else).  Built from the native
 * OHDataShareClient::querySetting result {status, value, detail}, which
 * checks the OH business error, the ResultSet, GetRowCount and the row read.
 * For PRESENT, detail is the native description of the result (row count,
 * column names, each row's VALUE type), or null.  A row whose VALUE is a
 * stored NULL is PRESENT with a null value (native status 3,
 * SETTING_PRESENT_NULL).
 * No Android types (tool/tests/host_uimode_test.py runs fromNative).
 */
package adapter.contentprovider;

public final class OhSettingRead {
    public static final int PRESENT = 0, ABSENT = 1, FAILED = 2;
    /** Native status only: OHDataShareClient::SETTING_PRESENT_NULL. */
    private static final int NATIVE_PRESENT_NULL = 3;

    public final int status;
    public final String value;
    public final String detail;

    OhSettingRead(int status, String value, String detail) {
        this.status = status;
        this.value = value;
        this.detail = detail;
    }

    static OhSettingRead failed(String detail) {
        return new OhSettingRead(FAILED, null, detail);
    }

    /** {status, value, detail} from nativeQuerySetting; anything malformed is FAILED. */
    public static OhSettingRead fromNative(String[] r) {
        if (r == null || r.length != 3 || r[0] == null) {
            return failed("malformed native result");
        }
        final int status;
        try {
            status = Integer.parseInt(r[0]);
        } catch (NumberFormatException e) {
            return failed("malformed native status '" + r[0] + "'");
        }
        switch (status) {
            case PRESENT:
                return r[1] != null ? new OhSettingRead(PRESENT, r[1], r[2])
                        : failed("PRESENT without a value");
            case NATIVE_PRESENT_NULL:
                return new OhSettingRead(PRESENT, null, r[2]);
            case ABSENT:
                return new OhSettingRead(ABSENT, null, null);
            case FAILED:
                return failed(r[2] != null ? r[2] : "native read failed");
            default:
                return failed("unknown native status " + status);
        }
    }
}
