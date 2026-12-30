#!/usr/bin/env python3
"""Compile the real SettingsSeededDefaults and the settings read paths of ContentProviderBridge, and run them
against AOSP 17 SettingsProvider's seed of Settings.Global.DEVICE_NAME (R-ADP-103).

AOSP: on first boot SettingsProvider migrates a freshly created DatabaseHelper database, whose onCreate seeds the
global table with DEVICE_NAME = getDefaultDeviceName() = def_device_name_simple ("%1$s" in every translation)
formatted with Build.MODEL.  The key is global only (in no MOVED_TO_* set), and nothing in SettingsProvider.java
rewrites it.  Settings.NameValueCache reads it through call(GET_global) and, when that gives no Bundle, through
query(content://settings/global, {value}, "name=?", {name}), which SettingsProvider answers with
packageSettingForQuery: no row for an unset setting, else one row in the normalized projection.

The adapter: query, call, SettingValue, querySettingValue, readSettingRow, generationRegistry and
synthesizeAndroidOnlyKey are cut from ContentProviderBridge.java as they are and compiled into a slice class whose
natives are a fixture OH settingsdata (nativeQuerySetting, through which every single-name read goes: the status
codes of the production header oh_datashare_client.h, which must equal OhSettingRead's; nativeQuery only for the
passthrough).  SettingsSeededDefaults,
OhSettingRead and SettingsGenerationRegistry are compiled as they are (MemoryIntArray / Parcel fixtures share slots
like ashmem; parceling can be made to fail).  android.provider.Settings constants are read from the AOSP tree.
A replica of NameValueCache's reply handling (pinned) drives both paths: the seed only on a read that succeeded
with no row, an OH row over the seed, a stored NULL as null, and a failed read answered with no Bundle and no
cursor, so in no interleaving does it cache a null or re-validate a value a write invalidated.  OH
DataShareResultSet's NULL-cell behaviour is pinned in the in-tree OH kit.
--selftest-mutations applies MUTATIONS one at a time.  A mutant is KILLED only by a failed source check or by a run
that completes with the harness's own "passed=N failed=1 <reason>" summary; one javac does not build is NOCOMPILE,
any other outcome (launcher or tool fault, a crash without the summary) is ERROR, and the gate fails unless every
mutant is KILLED.  --inject-tool-failure gives every mutant run a missing Java launcher (runner self-check: the run
must then fail with ERROR, not report kills).
AOSP: $AOSP_ROOT, else ~/aosp, ~/aosp, ~/aosp,
~/aosp.  JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.
Run: python3 tool/tests/host_settings_seeded_defaults_test.py [--selftest-mutations [--inject-tool-failure]]
"""
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CP = ROOT / 'src/framework/app-bridge/contentprovider/java'
SEEDED = CP / 'SettingsSeededDefaults.java'
BRIDGE = CP / 'ContentProviderBridge.java'
READ = CP / 'OhSettingRead.java'
REGISTRY = CP / 'SettingsGenerationRegistry.java'
HEADER = ROOT / 'src/framework/app-bridge/contentprovider/jni/oh_datashare_client.h'
# Native statuses (production header) and the Java constants that must equal them (OhSettingRead).
STATUS_PAIRS = [('SETTING_PRESENT', 'PRESENT'), ('SETTING_ABSENT', 'ABSENT'), ('SETTING_FAILED', 'FAILED'),
                ('SETTING_PRESENT_NULL', 'NATIVE_PRESENT_NULL')]

SP = 'frameworks/base/packages/SettingsProvider/'
HELPER = SP + 'src/com/android/providers/settings/DatabaseHelper.java'
PROVIDER = SP + 'src/com/android/providers/settings/SettingsProvider.java'
STATE = SP + 'src/com/android/providers/settings/SettingsState.java'
GEN_REGISTRY = SP + 'src/com/android/providers/settings/GenerationRegistry.java'
DEFAULTS = SP + 'res/values/defaults.xml'
SETTINGS = 'frameworks/base/core/java/android/provider/Settings.java'
BASE_COLUMNS = 'frameworks/base/core/java/android/provider/BaseColumns.java'
RESOURCES = 'frameworks/base/core/java/android/content/res/Resources.java'
BUILD = 'frameworks/base/core/java/android/os/Build.java'

# (AOSP file, text that must still be there): the seed and the two read paths the adapter reproduces.
AOSP_PINS = [
    # The seed.
    (HELPER, '        // Load inital settings values\n        loadSettings(db);'),
    (HELPER, '        if (mUserHandle == UserHandle.USER_SYSTEM) {\n            loadGlobalSettings(db);'),
    (HELPER, '    private String getDefaultDeviceName() {\n'
             '        return mContext.getResources().getString(R.string.def_device_name_simple, Build.MODEL);'),
    (HELPER, '    private void loadSetting(SQLiteStatement stmt, String key, Object value) {\n'
             '        stmt.bindString(1, key);\n        stmt.bindString(2, value.toString());'),
    (PROVIDER, '            if (secureFile == null || SettingsState.stateFileExists(secureFile)) {\n'
               '                return;\n            }\n\n'
               '            DatabaseHelper dbHelper = new DatabaseHelper(getContext(), userId);\n'
               '            SQLiteDatabase database = dbHelper.getWritableDatabase();'),
    (DEFAULTS, '<string name="def_device_name_simple">%1$s</string>'),
    (RESOURCES, '        final String raw = getString(id);\n'
                '        return String.format(mResourcesImpl.getConfiguration().getLocales().get(0), raw,\n'
                '                formatArgs);'),
    (SETTINGS, '        @Readable\n        public static final String DEVICE_NAME = "device_name";'),
    (BUILD, '    public static final String MODEL = getString("ro.product.model");'),
    (BUILD, '    private static String getString(String property) {\n'
            '        return SystemProperties.get(property, UNKNOWN);'),
    # The cursor read NameValueCache falls back to, and how SettingsProvider answers it.
    (SETTINGS, '        private static final String[] SELECT_VALUE_PROJECTION = new String[] {\n'
               '                Settings.NameValueTable.VALUE\n        };'),
    (SETTINGS, '        private static final String NAME_EQ_PLACEHOLDER = "name=?";'),
    (SETTINGS, '                    // If the response Bundle is null, we fall through\n'
               '                    // to the query interface below.'),
    (SETTINGS, '                if (c == null) {\n                    Log.w(TAG, "Can\'t get key " + name + " from " + mUri);\n'
               '                    return null;\n                }\n\n'
               '                String value = c.moveToNext() ? c.getString(0) : null;'),
    (PROVIDER, '            case TABLE_GLOBAL -> {\n                if (args.name != null) {\n'
               '                    Setting setting = getGlobalSetting(args.name);\n'
               '                    return packageSettingForQuery(setting, normalizedProjection,'),
    (PROVIDER, '        if (setting.isNull()) {\n            return new MatrixCursor(projection, 0);\n        }\n\n'
               '        MatrixCursor cursor = new MatrixCursor(projection, 1);'),
    (PROVIDER, '    private static final String[] ALL_COLUMNS = new String[] {\n'
               '            Settings.NameValueTable._ID,\n            Settings.NameValueTable.NAME,\n'
               '            Settings.NameValueTable.VALUE,\n            Settings.NameValueTable.IS_PRESERVED_IN_RESTORE,\n'
               '    };'),
    (PROVIDER, '        if (projection == null) {\n            return ALL_COLUMNS;\n        }'),
    (PROVIDER, 'throw new IllegalArgumentException("Invalid column: " + column);'),
    (PROVIDER, '                case Settings.NameValueTable.VALUE -> {\n                    values[i] = settingValue;'),
    (PROVIDER, '                            && whereArgs.length == 1) {\n                        name = whereArgs[0];'),
    (PROVIDER, '                    if (where == null && whereArgs == null) {\n'
               '                        name = uri.getPathSegments().get(1);'),
    (PROVIDER, '                        final int startIndex = Math.max(where.indexOf("\'"),\n'
               '                                where.indexOf("\\"")) + 1;'),
    (STATE, '        Setting setting = mSettings.get(name);\n        if (setting != null) {\n'
            '            return new Setting(setting);\n        }\n        return mNullSetting;'),
    # A stored setting with a null value: non-null Setting, null value on both paths.
    (STATE, '        public boolean isNull() {\n            return false;\n        }'),
    (PROVIDER, '            return Bundle.forPair(Settings.NameValueTable.VALUE, setting.getValue());'),
    # NameValueCache keeps a call() value only under a generation tracker whose generation is unchanged;
    # a reply without the tracker keys installs none, and a changed generation drops value and tracker first.
    (SETTINGS, '                                    if (array != null && index >= 0) {'),
    (SETTINGS, '                                GenerationTracker tracker = mGenerationTrackers.get(key);\n'
               '                                if (tracker != null && !tracker.isGenerationChanged()) {'),
    (SETTINGS, '                            mValues.remove(key);\n                            generationTracker.destroy();\n'
               '                            mGenerationTrackers.remove(key);'),
    (SETTINGS, '                return null;  // Return null, but don\'t cache it.'),
    # The reply handling a stale tracker relies on: under the NameValueCache lock, every tracker a reply carries
    # (array and index) replaces the key's tracker with the reply's generation, and the value is kept only if
    # that generation is still current; isGenerationChanged then adopts the current generation.
    (SETTINGS, '                        if (isSelf) {\n                            synchronized (NameValueCache.this) {\n'
               '                                if (needsGenerationTracker) {'),
    (SETTINGS, '                                    final int index = b.getInt(\n'
               '                                            CALL_METHOD_GENERATION_INDEX_KEY, -1);\n'
               '                                    if (array != null && index >= 0) {\n'
               '                                        final int generation = b.getInt(\n'
               '                                                CALL_METHOD_GENERATION_KEY, 0);'),
    (SETTINGS, '                                        mGenerationTrackers.put(key, new GenerationTracker(key,\n'
               '                                                array, index, generation,'),
    (SETTINGS, '            if (currentGeneration >= 0) {\n                if (currentGeneration == mCurrentGeneration) {\n'
               '                    return false;\n                }\n                mCurrentGeneration = currentGeneration;\n'
               '            }\n            return true;'),
    # The fall-through query: no cursor returns before the cache; a cursor's value is cached like a call value.
    (SETTINGS, '                String value = c.moveToNext() ? c.getString(0) : null;\n'
               '                synchronized (NameValueCache.this) {\n'
               '                    GenerationTracker tracker = mGenerationTrackers.get(key);\n'
               '                    if (tracker != null && !tracker.isGenerationChanged()) {'),
    (SETTINGS, '                    if (b != null) {\n                        String value = b.getString(Settings.NameValueTable.VALUE);'),
    # ... and closes the fall-through cursor last, after that check (the bridge bumps on close).
    (SETTINGS, '                        mValues.put(key, value);\n                    }\n                }\n'
               '                return value;\n            } catch (RemoteException e) {\n'
               '                Log.w(TAG, "Can\'t get key " + name + " from " + mUri, e);\n'
               '                return null;  // Return null, but don\'t cache it.\n'
               '            } finally {\n                if (c != null) c.close();\n            }'),
    # The provider side: a reply carries the slot's generation at reply time; a change bumps the slot.
    (GEN_REGISTRY, '                bundle.putInt(Settings.CALL_METHOD_GENERATION_KEY, backingStore.get(index));'),
    (GEN_REGISTRY, '                final int generation = backingStore.get(index) + 1;\n'
                   '                backingStore.set(index, generation);'),
]

# OH DataShareResultSet as the adapter's OH kit has it: GetString leaves the value untouched for a NULL cell,
# IsColumnNull tells it apart (oh_datashare_client.cpp querySetting).
OH_RS = ROOT / ('src/framework/oh-kit/datashare/pristine/foundation/distributeddatamgr/data_share/frameworks/native/'
                'common/src/datashare_result_set.cpp')
OH_PINS = [
    '    } else if (type == AppDataFwk::SharedBlock::CELL_UNIT_TYPE_NULL) {\n        return E_OK;\n',
    '    if (cellUnit->type == AppDataFwk::SharedBlock::CELL_UNIT_TYPE_NULL) {\n        isNull = true;\n'
    '        return E_OK;\n    }\n    isNull = false;\n    return E_OK;',
]

# SettingsProvider.Arguments selection patterns; the adapter must carry each verbatim.
WHERE_PATTERNS = ['WHERE_PATTERN_WITH_PARAM_NO_BRACKETS', 'WHERE_PATTERN_WITH_PARAM_IN_BRACKETS',
                  'WHERE_PATTERN_NO_PARAM_IN_BRACKETS', 'WHERE_PATTERN_NO_PARAM_NO_BRACKETS']

# android.provider.Settings constants the compiled code uses, read from AOSP.
SETTINGS_CONSTANTS = {
    '': ['AUTHORITY', 'CALL_METHOD_GET_GLOBAL', 'CALL_METHOD_GET_SECURE', 'CALL_METHOD_GET_SYSTEM',
         'CALL_METHOD_TRACK_GENERATION_KEY', 'CALL_METHOD_GENERATION_INDEX_KEY', 'CALL_METHOD_GENERATION_KEY'],
    'Global': ['DEVICE_NAME', 'WINDOW_ANIMATION_SCALE', 'TRANSITION_ANIMATION_SCALE', 'ANIMATOR_DURATION_SCALE',
               'DISABLE_WINDOW_BLURS'],
    'NameValueTable': ['NAME', 'VALUE', 'IS_PRESERVED_IN_RESTORE'],
}

FIXTURES = {
    'android/os/Build.java': '''package android.os;
public class Build {
    public static String MODEL = "unknown";
    public static String MANUFACTURER = "unknown";
}
''',
    'android/os/Bundle.java': '''package android.os;
public class Bundle {
    public static final Bundle EMPTY = new Bundle();
    private final java.util.HashMap<String, Object> map = new java.util.HashMap<>();
    public void putString(String k, String v) { map.put(k, v); }
    public void putStringArray(String k, String[] v) { map.put(k, v); }
    public void putParcelable(String k, Object v) { map.put(k, v); }
    public void putInt(String k, int v) { map.put(k, v); }
    public Object getParcelable(String k) { return map.get(k); }
    public int getInt(String k, int d) { Object v = map.get(k); return v instanceof Integer ? (Integer) v : d; }
    public String getString(String k) { return (String) map.get(k); }
    public String[] getStringArray(String k) { return (String[]) map.get(k); }
    public boolean containsKey(String k) { return map.containsKey(k); }
}
''',
    'android/os/ICancellationSignal.java': 'package android.os;\npublic interface ICancellationSignal {}\n',
    'android/content/AttributionSource.java': 'package android.content;\npublic class AttributionSource {}\n',
    'android/net/Uri.java': '''package android.net;
public class Uri {
    private final String s;
    private Uri(String s) { this.s = s; }
    public static Uri parse(String s) { return new Uri(s); }
    public java.util.List<String> getPathSegments() {
        String path = s.substring(s.indexOf("://") + 3);
        java.util.List<String> out = new java.util.ArrayList<>(java.util.Arrays.asList(path.split("/")));
        out.remove(0);   // authority
        out.removeIf(String::isEmpty);
        return out;
    }
    public String toString() { return s; }
}
''',
    'android/database/Cursor.java': '''package android.database;
public interface Cursor {
    boolean moveToFirst();
    boolean moveToNext();
    String getString(int column);
    int getCount();
    String[] getColumnNames();
    void close();
}
''',
    'android/database/MatrixCursor.java': '''package android.database;
public class MatrixCursor implements Cursor {
    private final String[] columns;
    private final java.util.List<Object[]> rows = new java.util.ArrayList<>();
    private int pos = -1;
    public MatrixCursor(String[] columns, int initialCapacity) { this.columns = columns; }
    public void addRow(Object[] values) {
        if (values.length != columns.length) throw new IllegalArgumentException("columnNames.length != values.length");
        rows.add(values);
    }
    public boolean moveToFirst() { pos = 0; return !rows.isEmpty(); }
    public boolean moveToNext() { pos++; return pos < rows.size(); }
    public String getString(int column) { Object v = rows.get(pos)[column]; return v == null ? null : v.toString(); }
    public int getCount() { return rows.size(); }
    public String[] getColumnNames() { return columns; }
    public void close() {}
    public Object[] row(int i) { return rows.get(i); }
}
''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public final class AdapterLog {
    public static final java.util.List<String> warnings = new java.util.ArrayList<>();
    public static void d(String tag, String m) {}
    public static void e(String tag, String m) {}
    public static void w(String tag, String m) { warnings.add(m); }
    public static void i(String tag, String m) {}
}
''',
    'adapter/packagemanager/PackageManagerAdapter.java': '''package adapter.packagemanager;
public final class PackageManagerAdapter {
    public static String animationScale;
    public static String getOhSystemProperty(String key, String defaultValue) {
        if (!"persist.sys.arkui.animationscale".equals(key)) throw new AssertionError("unexpected OH key " + key);
        return animationScale == null ? defaultValue : animationScale;
    }
}
''',
    'adapter/contentprovider/ContentProviderUriConverter.java': '''package adapter.contentprovider;
final class ContentProviderUriConverter {
    static String toOhUri(android.net.Uri uri) { return "datashare:///passthrough" + uri; }
}
''',
    'adapter/contentprovider/BootCountSetting.java': '''package adapter.contentprovider;
final class BootCountSetting {
    static android.os.Bundle call(String authority, String method, String name) { return null; }
}
''',
    'adapter/contentprovider/SettingsConfigBridge.java': '''package adapter.contentprovider;
final class SettingsConfigBridge {
    static android.os.Bundle call(String method, android.os.Bundle extras,
            java.util.function.Supplier<SettingsGenerationRegistry> registryFn) { return null; }
}
''',
    'android/os/Parcel.java': '''package android.os;
public final class Parcel {
    public Object value;
    public static Parcel obtain() { return new Parcel(); }
    public void setDataPosition(int pos) {}
    public void recycle() {}
}
''',
    # Shared memory: every view made through a Parcel reads and writes the owner's slots.
    'android/util/MemoryIntArray.java': '''package android.util;
public final class MemoryIntArray {
    private final int[] slots;
    public MemoryIntArray(int size) throws java.io.IOException { slots = new int[size]; }
    private MemoryIntArray(int[] shared) { slots = shared; }
    public static int getMaxSize() { return 1024; }
    public int size() { return slots.length; }
    public int get(int index) throws java.io.IOException { return slots[index]; }
    public void set(int index, int value) throws java.io.IOException { slots[index] = value; }
    /** Fault injection: parceling fails as it does when no descriptor can be dup'd (EMFILE). */
    public static boolean failParcel;
    public void writeToParcel(android.os.Parcel parcel, int flags) {
        if (failParcel) throw new RuntimeException("dup: EMFILE (Too many open files)");
        parcel.value = slots;
    }
    public void close() throws java.io.IOException {}
    public static final Creator CREATOR = new Creator();
    public static final class Creator {
        public MemoryIntArray createFromParcel(android.os.Parcel parcel) { return new MemoryIntArray((int[]) parcel.value); }
    }
}
''',
    'android/util/ArrayMap.java': '''package android.util;
public class ArrayMap<K, V> extends java.util.LinkedHashMap<K, V> {}
''',
}

# The bridge methods cut out as they are, in a class whose natives are a fixture OH settingsdata.
SLICE = '''package adapter.contentprovider;
import android.content.AttributionSource;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.ICancellationSignal;
import android.provider.Settings;
import adapter.core.AdapterLog;
import android.util.ArrayMap;
import java.util.HashMap;
import java.util.Map;

public final class BridgeSlice {
    private static final String TAG = "OH_CPBridge";
    static final String OH_ANIMATION_SCALE = "persist.sys.arkui.animationscale";
    private static final String SETTINGS_PROXY_URI = "proxy";
    private static final String SETTINGS_BUNDLE = "com.ohos.settingsdata";
    private final String mAuthority = "settings";
    private final String mOhBundleName = SETTINGS_BUNDLE;
    private long mNativeHandle = 1;

    /** OH settingsdata SETTINGSDATA rows; a null value is a stored NULL VALUE cell. */
    public static final Map<String, String> ohRows = new HashMap<>();
    /** OH read failure: nativeQuery gives no cursor, nativeQuerySetting FAILED. */
    public static boolean ohFails;
    /** OH business error: nativeQuery still gives an empty cursor, nativeQuerySetting FAILED. */
    public static boolean ohBusinessError;
    /** The narrow native itself throws (e.g. staged out of the bridge library). */
    public static boolean ohThrows;
    public static int passthroughQueries, settingReads, proxyQueries;

    private static Cursor nativeQuery(long handle, String ohUri, String[] projection, String selection,
            String[] selectionArgs, String sortOrder) {
        if (!SETTINGS_PROXY_URI.equals(ohUri)) {
            passthroughQueries++;
            return null;
        }
        if (handle != 1 || !"KEYWORD = ?".equals(selection)) throw new AssertionError("unexpected settingsdata query");
        proxyQueries++;
        if (ohFails) return null;
        MatrixCursor c = new MatrixCursor(new String[] {"VALUE"}, 1);
        if (!ohBusinessError && ohRows.containsKey(selectionArgs[0])) c.addRow(new Object[] {ohRows.get(selectionArgs[0])});
        return c;
    }
    private static String[] nativeQuerySetting(long handle, String ohUri, String key) {
        settingReads++;
        if (ohThrows) throw new UnsatisfiedLinkError("nativeQuerySetting");
        if (handle != 1 || !SETTINGS_PROXY_URI.equals(ohUri)) throw new AssertionError("unexpected setting read");
        // Status codes as the production header oh_datashare_client.h defines them (checked against OhSettingRead).
        if (ohFails || ohBusinessError) return new String[] {"@@SETTING_FAILED@@", null, "business error 401"};
        if (!ohRows.containsKey(key)) return new String[] {"@@SETTING_ABSENT@@", null, null};
        String v = ohRows.get(key);
        // OHDataShareClient::querySetting: a NULL cell is SETTING_PRESENT_NULL; the JNI value stays null.
        return v == null ? new String[] {"@@SETTING_PRESENT_NULL@@", null, "rows=1 cols=VALUE types=NULL"}
                : new String[] {"@@SETTING_PRESENT@@", v, "rows=1"};
    }
    private static String stableAndroidId() { return "0123456789abcdef"; }
    static boolean ensureParamWatch(String ohParam) { return true; }
    private boolean ensureConnected() { return true; }
    /** Whether this process has a change source for a key (the precondition for a tracker). */
    public static boolean observed = true;
    private boolean ensureKeyObserver(String name) { return observed; }
    private final ArrayMap<String, SettingsGenerationRegistry> mGenerations = new ArrayMap<>();
    private void putSettingValue(String name, String value) { ohRows.put(name, value); }
    private static void nativePublishSettingChanged(String name) {}
    private static Bundle nativeCall(long handle, String authority, String method, String arg, Bundle extras) {
        return null;
    }

@@METHODS@@
}
'''

HARNESS = r'''package adapter.contentprovider;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import java.util.Arrays;
import java.util.Objects;

public final class Main {
    static int passed;
    static final String MISSING = "<no cursor>";
    static final String NO_BUNDLE = "<no bundle>";
    static void eq(Object got, Object want, String what) {
        if (!Objects.deepEquals(got, want)) {
            throw new AssertionError(what + ": got " + (got instanceof Object[] ? Arrays.toString((Object[]) got) : got)
                    + " want " + (want instanceof Object[] ? Arrays.toString((Object[]) want) : want));
        }
        passed++;
    }
    static final BridgeSlice bridge = new BridgeSlice();

    /** The call() reply alone: its "value", or NO_BUNDLE. */
    static String viaCall(String method, String name) {
        Bundle b = bridge.call(null, Settings.AUTHORITY, method, name, null);
        return b == null ? NO_BUNDLE : b.getString("value");
    }
    /** NameValueCache's call() on a cache miss: it asks for a generation tracker (_track_generation). */
    static Bundle callTracked(String method, String name) {
        Bundle args = new Bundle();
        args.putString(Settings.CALL_METHOD_TRACK_GENERATION_KEY, null);
        return bridge.call(null, Settings.AUTHORITY, method, name, args);
    }
    /**
     * Settings.NameValueCache.getStringForUser for the caller's own user, split at the provider call so replies
     * can be interleaved: lookup() is the cache check before the call; receive() the reply handling after it,
     * including the fall-through to query() when call() gives no Bundle; both under the cache lock, as in
     * AOSP 17 (pinned).
     */
    static final class Reader {
        static final Object MISS = new Object();
        final java.util.Map<String, String> values = new java.util.HashMap<>();
        final java.util.Map<String, Tracker> trackers = new java.util.HashMap<>();
        static final class Tracker {
            final android.util.MemoryIntArray array;
            final int index;
            int current;
            Tracker(android.util.MemoryIntArray array, int index, int generation) {
                this.array = array; this.index = index; this.current = generation;
            }
            boolean isGenerationChanged() {
                int now;
                try { now = array.get(index); } catch (java.io.IOException e) { now = -1; }
                if (now >= 0) {
                    if (now == current) return false;
                    current = now;
                }
                return true;
            }
        }
        synchronized Object lookup(String key) {
            Tracker t = trackers.get(key);
            if (t != null) {
                if (t.isGenerationChanged()) {
                    values.remove(key);
                    trackers.remove(key);
                } else if (values.containsKey(key)) {
                    return values.get(key);
                }
            }
            return MISS;
        }
        String receive(String method, String key, Bundle b) {
            if (b != null) {
                synchronized (this) {
                    String value = b.getString(Settings.NameValueTable.VALUE);
                    Object array = b.getParcelable(Settings.CALL_METHOD_TRACK_GENERATION_KEY);
                    int index = b.getInt(Settings.CALL_METHOD_GENERATION_INDEX_KEY, -1);
                    if (array != null && index >= 0) {
                        int generation = b.getInt(Settings.CALL_METHOD_GENERATION_KEY, 0);
                        trackers.put(key, new Tracker((android.util.MemoryIntArray) array, index, generation));
                    }
                    Tracker t = trackers.get(key);
                    if (t != null && !t.isGenerationChanged()) values.put(key, value);
                    return value;
                }
            }
            // No Bundle: query(mUri, {value}, "name=?", {name}); no cursor returns before the cache.
            Cursor c = query("content://settings/" + method.substring(4), new String[] {Settings.NameValueTable.VALUE},
                    "name=?", new String[] {key});
            if (c == null) return null;
            try {
                String value = c.moveToNext() ? c.getString(0) : null;
                synchronized (this) {
                    Tracker t = trackers.get(key);
                    if (t != null && !t.isGenerationChanged()) values.put(key, value);
                }
                return value;
            } finally {
                c.close();   // AOSP closes the cursor last, after the cache check
            }
        }
        String get(String method, String key) {
            Object hit = lookup(key);
            return hit != MISS ? (String) hit : receive(method, key, callTracked(method, key));
        }
        boolean cachedNull(String key) { return values.containsKey(key) && values.get(key) == null; }
    }
    /** Whether a fresh reader would cache this call() reply's value (no Bundle: false). */
    static boolean cacheable(Bundle b) {
        if (b == null) return false;
        Reader r = new Reader();
        r.receive(Settings.CALL_METHOD_GET_GLOBAL, "k", b);
        return r.values.containsKey("k");
    }
    /** A query as NameValueCache and apps make it. */
    static Cursor query(String uri, String[] projection, String where, String[] args) {
        Bundle q = null;
        if (where != null || args != null) {
            q = new Bundle();
            q.putString("android:query-arg-sql-selection", where);
            q.putStringArray("android:query-arg-sql-selection-args", args);
        }
        return bridge.query(null, Uri.parse(uri), projection, q, null);
    }
    static String viaCursor(String table, String name) {
        Cursor c = query("content://settings/" + table, new String[] {Settings.NameValueTable.VALUE}, "name=?",
                new String[] {name});
        if (c == null) return MISSING;
        return c.moveToNext() ? c.getString(0) : null;
    }
    static String thrown(Runnable r) {
        try { r.run(); return "none"; } catch (RuntimeException e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }
    static void put(String name, String value) {
        Bundle v = new Bundle();
        v.putString("value", value);
        bridge.call(null, Settings.AUTHORITY, "PUT_global", name, v);
    }

    /** The harness's summary: "passed=N failed=0", or "passed=N failed=1 <reason>" and exit 1. */
    public static void main(String[] ignored) {
        try {
            checks();
        } catch (Throwable t) {
            System.out.println("passed=" + passed + " failed=1 " + t);
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }

    static void checks() {
        String g = Settings.CALL_METHOD_GET_GLOBAL, s = Settings.CALL_METHOD_GET_SECURE,
                y = Settings.CALL_METHOD_GET_SYSTEM, name = Settings.Global.DEVICE_NAME;
        Build.MANUFACTURER = "Maker";
        // A read that succeeded with no row: the AOSP seed, Build.MODEL as def_device_name_simple renders it,
        // on both paths.
        for (String model : new String[] {"ohos", "Pixel 8 Pro", "unknown", "100% Model %1$s", "  x  "}) {
            Build.MODEL = model;
            eq(viaCall(g, name), model, "call: seed for MODEL " + model);
            eq(viaCursor("global", name), model, "cursor: seed for MODEL " + model);
            eq(SettingsSeededDefaults.get(g, name), model, "seeded device_name for MODEL " + model);
        }
        Build.MODEL = "ohos";
        int reads = BridgeSlice.settingReads, pass = BridgeSlice.passthroughQueries;
        viaCall(g, name);
        viaCursor("global", name);
        eq(BridgeSlice.settingReads, reads + 2, "each path reads OH settingsdata once, with outcomes kept apart");
        eq(BridgeSlice.passthroughQueries, pass, "the cursor read does not take the passthrough route");
        // A successful read hands out a tracker when this process has a change source, as before.
        Bundle ok = callTracked(g, name);
        eq(ok.getString("value"), "ohos", "tracked call: seed");
        eq(cacheable(ok), true, "tracked call: a clean miss is cacheable");
        BridgeSlice.observed = false;
        eq(cacheable(callTracked(g, name)), false, "tracked call: no change source, no tracker");
        BridgeSlice.observed = true;
        // A failed read: no Bundle from call(), no cursor from query(); said once per failed read.
        for (boolean business : new boolean[] {false, true}) {
            BridgeSlice.ohFails = !business;
            BridgeSlice.ohBusinessError = business;
            BridgeSlice.ohRows.put(name, "Living room tablet");
            int warned = adapter.core.AdapterLog.warnings.size();
            String what = business ? "business error (nativeQuery shows no row)" : "read failure";
            eq(viaCall(g, name), NO_BUNDLE, "call: " + what + " gives no Bundle");
            eq(viaCursor("global", name), MISSING, "cursor: " + what + " gives no cursor, as NameValueCache's error");
            eq(adapter.core.AdapterLog.warnings.size(), warned + 2, what + " logged per read");
            eq(callTracked(g, name), null, "tracked call: " + what + " gives no Bundle");
            BridgeSlice.ohRows.clear();
            eq(viaCall(g, name), NO_BUNDLE, "call: " + what + " with no row gives no Bundle");
            eq(viaCursor("global", name), MISSING, "cursor: " + what + " with no row gives no cursor");
        }
        BridgeSlice.ohFails = false;
        BridgeSlice.ohBusinessError = false;
        BridgeSlice.ohThrows = true;
        eq(viaCall(g, name), NO_BUNDLE, "call: a throwing read gives no Bundle");
        eq(viaCursor("global", name), MISSING, "cursor: a throwing read gives no cursor");
        BridgeSlice.ohThrows = false;
        // A stored NULL VALUE: a row, so no seed; null on both paths, as SettingsProvider returns a null value.
        BridgeSlice.ohRows.put(name, null);
        eq(viaCall(g, name), null, "call: stored NULL stays null (no seed, not \"\")");
        Cursor nullRow = query("content://settings/global", new String[] {"value"}, "name=?", new String[] {name});
        eq(nullRow != null ? nullRow.getCount() : -1, 1, "cursor: stored NULL is one row");
        eq(viaCursor("global", name), null, "cursor: stored NULL stays null");
        Bundle nullTracked = callTracked(g, name);
        eq(cacheable(nullTracked) && nullTracked.getString("value") == null, true,
                "tracked call: stored NULL is a successful read, cacheable");
        BridgeSlice.ohRows.clear();
        // An OH row wins over the seed, on both paths, including an empty value and a value written through PUT.
        BridgeSlice.ohRows.put(name, "Living room tablet");
        eq(viaCall(g, name), "Living room tablet", "call: OH row wins");
        eq(viaCursor("global", name), "Living room tablet", "cursor: OH row wins");
        BridgeSlice.ohRows.put(name, "");
        eq(viaCall(g, name), "", "call: empty OH row wins");
        eq(viaCursor("global", name), "", "cursor: empty OH row wins");
        BridgeSlice.ohRows.clear();
        put(name, "Den");
        eq(viaCall(g, name), "Den", "call: written value wins");
        eq(viaCursor("global", name), "Den", "cursor: written value wins");
        BridgeSlice.ohRows.clear();
        // [PARTIAL] after a delete the row is gone and the key reads as never set: the seed again.
        eq(viaCall(g, name), "ohos", "call: deleted row reads as never set (seed) [PARTIAL]");
        // Only the global table holds it: secure / system answer unset, a null value and no row.
        eq(viaCall(s, name), null, "call: secure device_name absent");
        eq(viaCall(y, name), null, "call: system device_name absent");
        eq(SettingsSeededDefaults.get(null, name), null, "no method: absent");
        eq(SettingsSeededDefaults.answer(g, name, OhSettingRead.failed("business error 401")), null,
                "answer: a failed read never gives the seed");
        eq(SettingsSeededDefaults.get("GET_config", name), null, "other table: absent");
        pass = BridgeSlice.passthroughQueries;
        Cursor sec = query("content://settings/secure", new String[] {"value"}, "name=?", new String[] {name});
        eq(sec != null ? sec.getCount() : -1, 0, "cursor: secure device_name, no row");
        eq(viaCursor("system", name), null, "cursor: system device_name absent");
        eq(BridgeSlice.passthroughQueries, pass, "secure / system single-name reads are answered, not passed through");
        // [PARTIAL] recorded, not endorsed: OH has one table for global / secure / system, so after a global
        // write the secure and system reads see the row too (AOSP: null / no row).  call() did so before
        // R-ADP-103; the cursor path gives exactly the call() answer, table by table.
        put(name, "Den");
        for (String table : new String[] {"global", "secure", "system"}) {
            String m = "GET_" + table;
            eq(viaCall(m, name), "Den", "shared OH table: call " + table + " device_name after a global write [PARTIAL]");
            eq(viaCursor(table, name), viaCall(m, name), "shared OH table: cursor " + table + " = call " + table);
        }
        BridgeSlice.ohRows.clear();
        for (String table : new String[] {"global", "secure", "system"}) {
            String m = "GET_" + table;
            String call = viaCall(m, name);
            eq(viaCursor(table, name), call, "no row: cursor " + table + " = call " + table);
        }
        // Other keys: an OH read that fails after a result set came back (business error, first row advance)
        // is FAILED, not "no row": no Bundle, no cursor, nothing cached; the next read gives the row.
        BridgeSlice.ohRows.put("wifi_on", "1");
        for (boolean business : new boolean[] {false, true}) {
            Reader wr = new Reader();
            BridgeSlice.ohFails = !business;
            BridgeSlice.ohBusinessError = business;
            eq(viaCall(g, "wifi_on"), NO_BUNDLE, "wifi_on failed read: no Bundle" + (business ? " (business error)" : ""));
            eq(viaCursor("global", "wifi_on"), MISSING, "wifi_on failed read: no cursor");
            eq(wr.get(g, "wifi_on"), null, "wifi_on failed read: the reader gets null");
            BridgeSlice.ohFails = false;
            BridgeSlice.ohBusinessError = false;
            eq(wr.cachedNull("wifi_on"), false, "wifi_on failed read: no cached null");
            eq(wr.get(g, "wifi_on"), "1", "wifi_on: the next read gives the row");
        }
        BridgeSlice.ohRows.clear();
        // Other keys: the cursor path gives the call() answer too.
        BridgeSlice.ohRows.put("wifi_on", "1");
        eq(viaCursor("global", "wifi_on"), "1", "cursor: other key, OH row");
        BridgeSlice.ohRows.clear();
        Cursor none = query("content://settings/global", new String[] {"value"}, "name=?", new String[] {"wifi_on"});
        eq(none != null ? none.getCount() : -1, 0, "cursor: other key without a row, no row");
        eq(viaCursor("secure", "android_id"), "0123456789abcdef", "cursor: synthesized key");
        // SettingsProvider.query's shape: null projection = all four columns; unknown columns rejected.
        Cursor all = query("content://settings/global", null, "name=?", new String[] {name});
        eq(all.getColumnNames(), new String[] {"_id", "name", "value", "is_preserved_in_restore"}, "null projection");
        eq(all.getCount(), 1, "one row");
        eq(((android.database.MatrixCursor) all).row(0), new Object[] {null, name, "ohos", "false"}, "row cells");
        Cursor two = query("content://settings/global", new String[] {"value", "name"}, "name=?", new String[] {name});
        eq(((android.database.MatrixCursor) two).row(0), new Object[] {"ohos", name}, "projection order kept");
        eq(thrown(() -> query("content://settings/global", new String[] {"value", "bogus"}, "name=?",
                new String[] {name})), "IllegalArgumentException: Invalid column: bogus", "invalid column");
        // The single-name forms SettingsProvider.Arguments accepts.
        String[][] forms = {
            {"content://settings/global", " name = ? ", name},
            {"content://settings/global", "( name=? )", name},
            {"content://settings/global", "name='" + name + "'", null},
            {"content://settings/global", "(name = \"" + name + "\")", null},
            {"content://settings/global/" + name, null, null},
        };
        for (String[] f : forms) {
            Cursor c = query(f[0], new String[] {"value"}, f[1], f[2] == null ? null : new String[] {f[2]});
            eq(c != null && c.moveToNext() ? c.getString(0) : MISSING, "ohos", "form " + f[0] + " " + f[1]);
        }
        String[][] spaced = {{"content://settings/global", "name=?", "device_name "}};
        Cursor sp = query(spaced[0][0], new String[] {"value"}, spaced[0][1], new String[] {spaced[0][2]});
        eq(sp != null ? sp.getCount() : -1, 0, "a near-miss name is another key: no row");
        // Queries that are not a single-name read of global / secure / system keep their existing route.
        String[][] others = {
            {"content://settings/global", null, null},                       // all settings
            {"content://settings/global", "value=?", name},
            {"content://settings/global/" + name, "name=?", name},          // path name with a selection
            {"content://settings/global/" + name + "/x", null, null},
            {"content://settings/config", "name=?", name},                   // not a settings table read here
        };
        for (String[] f : others) {
            pass = BridgeSlice.passthroughQueries;
            query(f[0], new String[] {"value"}, f[1], f[2] == null ? null : new String[] {f[2]});
            eq(BridgeSlice.passthroughQueries, pass + 1, "passthrough for " + f[0] + " " + f[1] + " " + f[2]);
        }
        eq(SettingsSeededDefaults.queryRead(java.util.List.of("global"), "name=?", new String[] {name, "x"}), null,
                "two selection args: not a single-name read");
        eq(SettingsSeededDefaults.queryRead(java.util.List.of(), null, null), null, "no table");
        // Concurrent misses: a successful and a failed reply, in every call order and every processing order, on
        // the seeded key and on other keys, with and without a slot already handed out.  No order may leave a
        // cached null; the next read must give the OH answer.  The failed reply's fall-through query meets the
        // same OH failure.
        BridgeSlice.ohRows.clear();
        int fresh = 0;
        for (String key : new String[] {name, "fresh", "fresh", "wifi_on"}) {
            for (int order = 0; order < 4; order++) {
                String k = "fresh".equals(key) ? "fresh_" + (fresh++) : key;
                String want = name.equals(k) ? "ohos" : "v";
                if (!name.equals(k)) BridgeSlice.ohRows.put(k, "v");
                Reader r = new Reader();
                eq(r.lookup(k) == Reader.MISS && r.lookup(k) == Reader.MISS, true, k + ": both readers miss");
                boolean failedFirst = order >= 2;
                BridgeSlice.ohFails = failedFirst;
                Bundle first = callTracked(g, k);
                BridgeSlice.ohFails = !failedFirst;
                Bundle second = callTracked(g, k);
                Bundle good = failedFirst ? second : first, bad = failedFirst ? first : second;
                eq(good != null ? good.getString("value") : NO_BUNDLE, want, k + ": the successful reply");
                eq(bad, null, k + ": the failed read gives no Bundle");
                String how = k + (failedFirst ? " failed call first" : " successful call first")
                        + ((order % 2 == 0) ? ", success processed first" : ", failure processed first");
                if (order % 2 == 0) {
                    BridgeSlice.ohFails = false;
                    r.receive(g, k, good);
                    BridgeSlice.ohFails = true;
                    eq(r.receive(g, k, bad), null, how + ": the failed read answers null");
                } else {
                    BridgeSlice.ohFails = true;
                    eq(r.receive(g, k, bad), null, how + ": the failed read answers null");
                    BridgeSlice.ohFails = false;
                    r.receive(g, k, good);
                }
                BridgeSlice.ohFails = false;
                eq(r.cachedNull(k), false, how + ": no cached null");
                eq(r.get(g, k), want, how + ": the next read gives the OH answer");
                eq(r.get(g, k), want, how + ": and then from the cache");
            }
            BridgeSlice.ohRows.remove(key);
        }
        BridgeSlice.ohRows.clear();
        // A write between: one read caches "Living room", a write of "Den" invalidates it, the other read's failed
        // reply arrives last.  It must neither cache null nor re-validate "Living room": the next read gives "Den".
        for (boolean failedBeforeWrite : new boolean[] {true, false}) {
            BridgeSlice.ohRows.put(name, "Living room");
            Reader r = new Reader();
            eq(r.lookup(name), Reader.MISS, "write between: first reader misses");
            eq(r.lookup(name), Reader.MISS, "write between: second reader misses");
            Bundle lr = callTracked(g, name);
            r.receive(g, name, lr);
            eq(r.values.get(name), "Living room", "write between: Living room cached");
            Bundle failed = null;
            if (failedBeforeWrite) {
                BridgeSlice.ohFails = true;
                failed = callTracked(g, name);
                BridgeSlice.ohFails = false;
            }
            put(name, "Den");
            if (!failedBeforeWrite) {
                BridgeSlice.ohFails = true;
                failed = callTracked(g, name);
                BridgeSlice.ohFails = false;
            }
            BridgeSlice.ohFails = true;   // the fall-through query meets the same failure
            eq(r.receive(g, name, failed), null, "write between: the failed read answers null");
            BridgeSlice.ohFails = false;
            String how = failedBeforeWrite ? "failed before the write" : "failed after the write";
            eq(r.cachedNull(name), false, "write between, " + how + ": no cached null");
            eq(r.get(g, name), "Den", "write between, " + how + ": Living room is not re-validated");
            BridgeSlice.ohRows.clear();
        }
        // The same, but OH recovers before the failed call's fall-through query, which then returns "Den".  The
        // reader's tracker predates the write: AOSP adopts the current generation while checking it and keeps
        // "Living room" cached.  The cursor's bump on close leaves the tracker behind again: next read "Den".
        for (boolean failedBeforeWrite : new boolean[] {true, false}) {
            BridgeSlice.ohRows.put(name, "Living room");
            Reader r = new Reader();
            eq(r.lookup(name) == Reader.MISS && r.lookup(name) == Reader.MISS, true, "recovered fallback: both miss");
            r.receive(g, name, callTracked(g, name));
            eq(r.values.get(name), "Living room", "recovered fallback: Living room cached");
            Bundle failed = null;
            if (failedBeforeWrite) {
                BridgeSlice.ohFails = true;
                failed = callTracked(g, name);
                BridgeSlice.ohFails = false;
            }
            put(name, "Den");
            if (!failedBeforeWrite) {
                BridgeSlice.ohFails = true;
                failed = callTracked(g, name);
                BridgeSlice.ohFails = false;
            }
            eq(failed, null, "recovered fallback: the failed call gives no Bundle");
            String how = failedBeforeWrite ? "failed before the write" : "failed after the write";
            eq(r.receive(g, name, failed), "Den", "recovered fallback, " + how + ": the query answers Den");
            int seen = BridgeSlice.settingReads;
            eq(r.get(g, name), "Den", "recovered fallback, " + how + ": Living room is not kept current");
            eq(BridgeSlice.settingReads, seen + 1, "recovered fallback, " + how + ": the next read asks OH");
            BridgeSlice.ohRows.clear();
        }
        // A synthesized value answering a failed read is not cached: an android_id read fails while OH holds a
        // row; the reader still gets the synthesized id, and after recovery the next lookup reads OH.
        for (boolean warmFirst : new boolean[] {false, true}) {
            Reader ar = new Reader();
            BridgeSlice.ohRows.put("android_id", "feedfacefeedface");
            if (warmFirst) {
                eq(ar.get(g, "android_id"), "feedfacefeedface", "android_id: cached row first");
                put("android_id", "beefbeefbeefbeef");
            }
            BridgeSlice.ohFails = true;
            eq(ar.get(g, "android_id"), "0123456789abcdef", "android_id failed read: the synthesized value answers");
            eq(callTracked(g, "android_id"), null, "android_id failed read: no Bundle (not cacheable)");
            BridgeSlice.ohFails = false;
            int seen = BridgeSlice.settingReads;
            String want = warmFirst ? "beefbeefbeefbeef" : "feedfacefeedface";
            eq(ar.get(g, "android_id"), want, "android_id after recovery: the OH row" + (warmFirst ? " (after a write)" : ""));
            eq(BridgeSlice.settingReads > seen, true, "android_id after recovery: the lookup read OH");
            BridgeSlice.ohRows.clear();
        }
        // Tracker creation fails (MemoryIntArray parceling, e.g. EMFILE).  A failed read needs no tracker, so
        // nothing is cached; a successful read answers without a tracker, as AOSP's provider does when its
        // backing store fails.
        BridgeSlice.ohRows.put(name, "Living room");
        Reader inj = new Reader();
        eq(inj.get(g, name), "Living room", "injected: a tracker is installed first");
        put(name, "Den");
        android.util.MemoryIntArray.failParcel = true;
        int warnedInj = adapter.core.AdapterLog.warnings.size();
        BridgeSlice.ohFails = true;
        eq(inj.get(g, name), null, "injected: failed read under a parcel failure answers null");
        BridgeSlice.ohFails = false;
        eq(inj.cachedNull(name), false, "injected: no cached null");
        Bundle noTracker = callTracked(g, name);
        eq(noTracker.getString("value") + noTracker.getParcelable(Settings.CALL_METHOD_TRACK_GENERATION_KEY), "Dennull",
                "injected: successful read answers without a tracker");
        eq(adapter.core.AdapterLog.warnings.size() > warnedInj, true, "injected: the store failure is logged");
        eq(inj.get(g, name), "Den", "injected: the next read gives the OH answer");
        android.util.MemoryIntArray.failParcel = false;
        BridgeSlice.ohRows.clear();
        // A late failed reply after a cached success leaves the reader as it was: the last good value stays.
        Reader warm = new Reader();
        eq(warm.get(g, name), "ohos", "warm reader: cached seed");
        int before = BridgeSlice.settingReads;
        eq(warm.get(g, name), "ohos", "warm reader: served from the cache");
        eq(BridgeSlice.settingReads, before, "warm reader: no OH read on a hit");
        BridgeSlice.ohFails = true;
        Bundle late = callTracked(g, name);
        warm.receive(g, name, late);
        BridgeSlice.ohFails = false;
        eq(warm.cachedNull(name), false, "warm reader: a late failed reply is not cached");
        eq(warm.get(g, name), "ohos", "warm reader: the last good value");
        eq(BridgeSlice.settingReads, before + 2, "warm reader: only the failed call and its query reached OH");
        // No change source: no tracker at all, so nothing is cached.
        BridgeSlice.observed = false;
        Reader blind = new Reader();
        BridgeSlice.ohFails = true;
        eq(blind.get(g, name), null, "no change source: failed read");
        BridgeSlice.ohFails = false;
        eq(blind.get(g, name), "ohos", "no change source: next read");
        eq(blind.trackers.isEmpty() && blind.values.isEmpty(), true, "no change source: reader holds nothing");
        BridgeSlice.observed = true;
        // No other key gets a seed: the rest of loadGlobalSettings / loadSecureSettings stays absent.
        for (String other : new String[] {"device_name ", "DEVICE_NAME", "wifi_p2p_device_name",
                "bluetooth_name", "device_provisioned", "user_setup_complete", "airplane_mode_on",
                "wifi_on", "bluetooth_on", "auto_time", "mode_ringer", "install_non_market_apps"}) {
            for (String m : new String[] {g, s, y}) {
                eq(viaCall(m, other), null, m + " " + other + " absent");
            }
        }
        eq(viaCall(g, null), null, "null name absent");
        // The keys synthesized before keep their answers (and their trackers) in every table, also when
        // nativeQuery fails; a key with no answer gets no Bundle on a failed read.
        adapter.packagemanager.PackageManagerAdapter.animationScale = "0.5";
        for (boolean fails : new boolean[] {false, true}) {
            BridgeSlice.ohFails = fails;
            for (String m : new String[] {g, s, y}) {
                // What the app reads (call(), or on a failed read the fall-through query).
                eq(new Reader().get(m, "android_id"), "0123456789abcdef", m + " android_id");
                eq(new Reader().get(m, Settings.Global.WINDOW_ANIMATION_SCALE), "0.5", m + " window scale");
                eq(new Reader().get(m, Settings.Global.TRANSITION_ANIMATION_SCALE), "0.5", m + " transition scale");
                eq(new Reader().get(m, Settings.Global.ANIMATOR_DURATION_SCALE), "0.5", m + " animator scale");
                eq(new Reader().get(m, Settings.Global.DISABLE_WINDOW_BLURS), "0", m + " blurs");
                eq(cacheable(callTracked(m, "android_id")), !fails, m + " android_id cacheable only after a good read");
                eq(cacheable(callTracked(m, Settings.Global.TRANSITION_ANIMATION_SCALE)), !fails,
                        m + " transition scale cacheable only after a good read");
                eq(viaCall(m, "wifi_on"), fails ? NO_BUNDLE : null, m + " wifi_on" + (fails ? ": no Bundle" : ": unset"));
            }
        }
        BridgeSlice.ohFails = false;
        BridgeSlice.ohRows.put("wifi_on", "1");
        Bundle row = callTracked(g, "wifi_on");
        eq(row.getString("value") + cacheable(row), "1true", "other key: OH row, tracker as before");
        BridgeSlice.ohRows.clear();
        eq(BridgeSlice.proxyQueries, 0, "settings reads never use nativeQuery (it cannot tell a failure from no row)");
    }
}
'''

MUTATIONS = [
    # SettingsSeededDefaults: the seed
    ('seed in every table', SEEDED, 'Settings.CALL_METHOD_GET_GLOBAL.equals(method)\n                && ', ''),
    ('seed in the secure table', SEEDED, 'Settings.CALL_METHOD_GET_GLOBAL.equals(method)\n                && ',
     'Settings.CALL_METHOD_GET_SECURE.equals(method)\n                && '),
    ('legacy MANUFACTURER MODEL name', SEEDED, 'String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL)',
     'String.format("%1$s %2$s", Build.MANUFACTURER, Build.MODEL)'),
    ('invented name', SEEDED, 'String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL)', '"Android"'),
    ('model used as the format', SEEDED, 'String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL)',
     'String.format(Build.MODEL)'),
    ('trimmed model', SEEDED, 'String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL)',
     'String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL.trim())'),
    ('drifted resource text', SEEDED, 'DEF_DEVICE_NAME_SIMPLE = "%1$s";', 'DEF_DEVICE_NAME_SIMPLE = "%1$s ";'),
    ('empty instead of absent', SEEDED, '            return String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL);\n'
     '        }\n        return null;', '            return String.format(DEF_DEVICE_NAME_SIMPLE, Build.MODEL);\n'
     '        }\n        return "";'),
    ('device_name matched loosely', SEEDED, 'Settings.Global.DEVICE_NAME.equals(name)',
     'Settings.Global.DEVICE_NAME.equalsIgnoreCase(String.valueOf(name).trim())'),
    # SettingsSeededDefaults: the outcome of the OH read
    ('seed on read failure', SEEDED, '            default:\n                return null;',
     '            default:\n                return get(method, name);'),
    ('seed over an OH row', SEEDED, '            case OhSettingRead.PRESENT:\n                return read.value;',
     '            case OhSettingRead.PRESENT:\n                return get(method, name);'),
    ('no seed on a clean miss', SEEDED, '                // [PARTIAL] never set and deleted read alike (class comment).\n'
     '                return get(method, name);', '                return null;'),
    # SettingsSeededDefaults: the cursor shape and the single-name forms
    ('null projection reads value only', SEEDED, 'if (projection == null) return ALL_COLUMNS;',
     'if (projection == null) return new String[] {Settings.NameValueTable.VALUE};'),
    ('any column accepted', SEEDED, 'if (!known) throw new IllegalArgumentException("Invalid column: " + column);', ''),
    ('name in the value column', SEEDED, '                values[i] = value;', '                values[i] = name;'),
    ('restored flag claimed', SEEDED, 'values[i] = String.valueOf(false);', 'values[i] = String.valueOf(true);'),
    ('invented row id', SEEDED, '            if (Settings.NameValueTable.NAME.equals(columns[i])) {',
     '            if ("_id".equals(columns[i])) {\n                values[i] = "1";\n            } else '
     'if (Settings.NameValueTable.NAME.equals(columns[i])) {'),
    ('bracket form ignored', SEEDED, '                    || WHERE_PATTERN_WITH_PARAM_IN_BRACKETS.matcher(where).matches())\n',
     '                    )\n'),
    ('literal form ignored', SEEDED, '            } else if (WHERE_PATTERN_NO_PARAM_NO_BRACKETS.matcher(where).matches()',
     '            } else if (false && WHERE_PATTERN_NO_PARAM_NO_BRACKETS.matcher(where).matches()'),
    ('path form ignored', SEEDED, '            name = segments.get(1);', '            name = null;'),
    ('path form with a selection', SEEDED, 'segments.size() == 2 && where == null && whereArgs == null',
     'segments.size() == 2'),
    ('any arg count', SEEDED, '&& whereArgs != null && whereArgs.length == 1) {', '&& whereArgs != null) {'),
    ('cursor seed in a fixed table', SEEDED, 'String method = "GET_" + segments.get(0);',
     'String method = Settings.CALL_METHOD_GET_GLOBAL;'),
    # ContentProviderBridge: wiring of both paths
    ('seeded read path skipped', BRIDGE,
     '        if (SettingsSeededDefaults.get(method, name) != null) {\n            return new SettingValue(',
     '        if (false) {\n            return new SettingValue('),
    ('other keys: OH row ignored', BRIDGE, '        if (read.status == OhSettingRead.PRESENT) {\n            return new SettingValue(read.value',
     '        if (false) {\n            return new SettingValue(read.value'),
    ('other keys read through nativeQuery (a failed read looks like no row)', BRIDGE,
     '        if (read.status == OhSettingRead.PRESENT) {\n            return new SettingValue(read.value, true, false, true);\n        }\n',
     '        Cursor nq = nativeQuery(mNativeHandle, SETTINGS_PROXY_URI, new String[]{"VALUE"}, "KEYWORD = ?",'
     ' new String[]{name}, null);\n'
     '        if (nq != null && nq.moveToFirst()) return new SettingValue(nq.getString(0), true, false, true);\n'
     '        failed = nq == null;\n'),
    ('seed on a thrown read', BRIDGE, 'read = OhSettingRead.failed("nativeQuerySetting threw " + t);',
     'read = OhSettingRead.fromNative(new String[] {"1", null, null});'),
    ('seeded failure as a clean miss', BRIDGE, 'boolean failed = read.status == OhSettingRead.FAILED;',
     'boolean failed = false;'),
    ('other keys: failed read as no row', BRIDGE,
     'return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);',
     'return new SettingValue(synthesized, synthesized != null, false, true);'),
    ('other keys: no row counted as a failure', BRIDGE,
     'return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);',
     'return new SettingValue(synthesized, synthesized != null, synthesized == null, synthesized != null);'),
    ('call path drops the value', BRIDGE, 'b.putString("value", read.value);', 'b.putString("value", null);'),
    ('cursor path without the answer', BRIDGE, '        if (single != null) {\n            String[] columns',
     '        if (false) {\n            String[] columns'),
    ('cursor path returning the seed over the row', BRIDGE,
     'cursor.addRow(SettingsSeededDefaults.row(columns, name, read.value));',
     'cursor.addRow(SettingsSeededDefaults.row(columns, name, SettingsSeededDefaults.get(single[0], name)));'),
    ('cursor path returning a constant', BRIDGE,
     'cursor.addRow(SettingsSeededDefaults.row(columns, name, read.value));',
     'cursor.addRow(SettingsSeededDefaults.row(columns, name, "unknown"));'),
    ('cursor empty on read failure', BRIDGE, '            if (!read.answered) return null;\n',
     '            if (!read.answered) return new MatrixCursor(columns, 0);\n'),
    ('cursor row on read failure', BRIDGE, '            if (!read.answered) return null;\n', ''),
    ('GET passes a fixed table', BRIDGE, 'SettingValue read = querySettingValue(method, arg);',
     'SettingValue read = querySettingValue("GET_global", arg);'),
    # ContentProviderBridge: a failed read is not cacheable
    ('failed read answered with a Bundle', BRIDGE, '                if (read.readFailed) return null;\n                Bundle b',
     '                Bundle b'),
    ('failed read answered with an empty Bundle', BRIDGE, '                if (read.readFailed) return null;\n                Bundle b',
     '                if (read.readFailed) return Bundle.EMPTY;\n                Bundle b'),
    ('failed read answered with a stale tracker', BRIDGE, '                if (read.readFailed) return null;\n                Bundle b',
     '                if (read.readFailed) {\n                    Bundle st = new Bundle();\n'
     '                    st.putString("value", null);\n'
     '                    SettingsGenerationRegistry sr = generationRegistry(method.substring(4));\n'
     '                    if (sr != null && arg != null && sr.addGenerationData(st, arg)) sr.increment(arg, "failed");\n'
     '                    return st;\n                }\n                Bundle b'),
    ('cursor path only for seeded keys', SEEDED, 'return name != null && table ? new String[] {method, name} : null;',
     'return name != null && table && get(method, name) != null ? new String[] {method, name} : null;'),
    ('cursor path for any table', SEEDED, 'return name != null && table ? new String[] {method, name} : null;',
     'return name != null ? new String[] {method, name} : null;'),
    ('absent key read as a row', BRIDGE, 'return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);',
     'return new SettingValue(synthesized, true, failed, synthesized != null || !failed);'),
    ('synthesized key lost on a failed read', BRIDGE,
     'return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);',
     'return new SettingValue(synthesized, synthesized != null, failed, synthesized == null && !failed);'),
    ('cursor row count ignores presence', BRIDGE, '            if (read.present) cursor.addRow(',
     '            if (true) cursor.addRow('),
    # Round-4 review: nothing a failed read produced, and no cursor value, stays current in a reader's cache
    ('fallback cursor not self-invalidating', BRIDGE, '                    if (reg != null) reg.increment(name, "cursor read");\n', ''),
    ('bump before the reader checks its tracker', BRIDGE,
     '            if (read.present) cursor.addRow(SettingsSeededDefaults.row(columns, name, read.value));\n'
     '            return cursor;',
     '            if (read.present) cursor.addRow(SettingsSeededDefaults.row(columns, name, read.value));\n'
     '            cursor.close();\n            return cursor;'),
    ('synthesized after a failure cacheable', BRIDGE, 'return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);',
     'return new SettingValue(synthesized, synthesized != null, synthesized == null && failed, synthesized != null || !failed);'),
    # Production constants: the status the native code reports must be the one Java decodes
    ('production constant changed to 4', HEADER, 'static constexpr int SETTING_PRESENT_NULL = 3;',
     'static constexpr int SETTING_PRESENT_NULL = 4;'),
    ('Java constant changed to 4', READ, 'private static final int NATIVE_PRESENT_NULL = 3;',
     'private static final int NATIVE_PRESENT_NULL = 4;'),
    # OhSettingRead: a stored NULL
    ('NULL cell read as ""', READ, 'return new OhSettingRead(PRESENT, null, r[2]);',
     'return new OhSettingRead(PRESENT, "", r[2]);'),
    ('NULL cell read as a failure', READ, 'return new OhSettingRead(PRESENT, null, r[2]);',
     'return failed("NULL cell");'),
    ('NULL cell read as no row', READ, 'return new OhSettingRead(PRESENT, null, r[2]);',
     'return new OhSettingRead(ABSENT, null, null);'),
]


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / HELPER).is_file():
            return Path(p)
    return None


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def check_aosp(aosp):
    """Pins and structural facts of the AOSP tree; returns (failures, Settings fixture, AOSP where patterns)."""
    fails = []
    for path, text in AOSP_PINS:
        if text not in (aosp / path).read_text():
            fails.append(f'FAIL pin {path}: {text.strip()[:70]!r}')
    helper = (aosp / HELPER).read_text()
    body = re.search(r'\n    private void loadGlobalSettings\(SQLiteDatabase db\) \{\n(.*?)\n    \}\n', helper, re.S)
    if not body or 'loadSetting(stmt, Settings.Global.DEVICE_NAME, getDefaultDeviceName());' not in body.group(1):
        fails.append('FAIL loadGlobalSettings no longer seeds DEVICE_NAME with getDefaultDeviceName()')
    provider = (aosp / PROVIDER).read_text()
    if 'DEVICE_NAME' in provider:
        fails.append('FAIL SettingsProvider.java now touches DEVICE_NAME (an upgrade step may change the seed)')
    settings = (aosp / SETTINGS).read_text()
    if re.search(r'MOVED_TO_\w+\.add\((Settings\.)?(Global\.)?DEVICE_NAME\)', settings):
        fails.append('FAIL DEVICE_NAME is in a MOVED_TO_* set: other tables would redirect to it')
    # Every translation of def_device_name_simple renders the model alone.  The pseudo-locales (en-XA, ar-XB,
    # en-XC: developer options that wrap every string in marker characters) are left out.
    texts = {}
    for f in sorted((aosp / SP / 'res').glob('values*/defaults.xml')):
        if f.parent.name in ('values-en-rXA', 'values-ar-rXB', 'values-en-rXC'):
            continue
        m = re.search(r'<string name="def_device_name_simple"[^>]*>"?([^"<]*)"?</string>', f.read_text())
        if m:
            texts[f.parent.name] = m.group(1)
    if len(texts) < 80 or set(texts.values()) != {'%1$s'}:
        fails.append(f'FAIL def_device_name_simple differs by locale: {sorted(set(texts.values()))}')
    patterns = {}
    for name in WHERE_PATTERNS:
        m = re.search(r'private static final Pattern %s =\s*Pattern\.compile\(("[^\n]*")\);' % name, provider)
        if not m:
            fails.append(f'FAIL SettingsProvider.Arguments.{name} not found')
        else:
            patterns[name] = m.group(1)
    sources = {'': settings, 'Global': settings, 'NameValueTable': settings}
    decls = {}
    for cls, names in SETTINGS_CONSTANTS.items():
        for name in names:
            v = re.search(r'public static final String %s = "([^"]+)";' % name, sources[cls])
            if not v:
                fails.append(f'FAIL constant Settings.{cls + "." if cls else ""}{name}')
                continue
            decls.setdefault(cls, []).append(f'        public static final String {name} = "{v.group(1)}";')
    base_id = re.search(r'public static final String _ID = "([^"]+)";', (aosp / BASE_COLUMNS).read_text())
    if not base_id:
        fails.append('FAIL constant BaseColumns._ID')
    else:
        decls.setdefault('NameValueTable', []).append(f'        public static final String _ID = "{base_id.group(1)}";')
    fixture = ('package android.provider;\npublic final class Settings {\n' + '\n'.join(decls.get('', [])) + '\n'
               + '    public static final class Global {\n' + '\n'.join(decls.get('Global', [])) + '\n    }\n'
               + '    public static class NameValueTable {\n' + '\n'.join(decls.get('NameValueTable', []))
               + '\n    }\n}\n')
    return fails, fixture, patterns


def extract(source, signature):
    """One method of the bridge, from its signature line to its closing brace at class indentation."""
    if source.count(signature) != 1:
        return None
    start = source.index(signature)
    return source[start:source.index('\n    }\n', start) + 7]


def statuses(header, read):
    """{native name: value} from the production header, after checking each against OhSettingRead's constant."""
    fails, values = [], {}
    for native, java in STATUS_PAIRS:
        n = re.findall(r'static constexpr int %s = (-?\d+);' % native, header)
        j = re.findall(r'(?:\b|, )%s = (-?\d+)[,;]' % java, read)
        if len(n) != 1 or len(j) != 1:
            fails.append(f'FAIL status {native} / OhSettingRead.{java} not found once ({len(n)}, {len(j)})')
        elif n[0] != j[0]:
            fails.append(f'FAIL status {native} = {n[0]} in oh_datashare_client.h, OhSettingRead.{java} = {j[0]}')
        else:
            values[native] = n[0]
    return fails, values


def check_sources(seeded, bridge, patterns, header, read):
    """Static checks of the adapter sources; returns (failures, slice source)."""
    fails, values = statuses(header, read)
    # The adapter's copy of the resource text and of the Arguments patterns is AOSP's (pinned above).
    m = re.search(r'DEF_DEVICE_NAME_SIMPLE = "([^"]*)";', seeded)
    if not m or m.group(1) != '%1$s':
        fails.append('FAIL SettingsSeededDefaults.DEF_DEVICE_NAME_SIMPLE is not the AOSP text %1$s')
    for name, text in patterns.items():
        if not re.search(r'private static final Pattern %s =\s*Pattern\.compile\(%s\);' % (name, re.escape(text)),
                         seeded):
            fails.append(f'FAIL SettingsSeededDefaults.{name} differs from SettingsProvider.Arguments')
    methods = []
    for sig in ('    public Cursor query(AttributionSource attributionSource, Uri uri,\n',
                '    public Bundle call(AttributionSource attributionSource, String authority,\n',
                '    private static final class SettingValue {\n',
                '    private SettingValue querySettingValue(String method, String name) {\n',
                '    private OhSettingRead readSettingRow(String name) {\n',
                '    private SettingsGenerationRegistry generationRegistry(String table) {\n',
                '    private String synthesizeAndroidOnlyKey(String name) {\n'):
        text = extract(bridge, sig)
        if text is None:
            fails.append(f'FAIL ContentProviderBridge: {sig.strip()} not found once')
        else:
            methods.append(text)
    slice_src = SLICE.replace('@@METHODS@@', '\n'.join(methods))
    for native, value in values.items():
        slice_src = slice_src.replace('@@%s@@' % native, value)
    return fails, slice_src


SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)( .*)?$', re.M)


def run(jdk, settings_fixture, patterns, srcs, java=None):
    """Static checks of the sources, then compile and run.  Returns (status, output), status one of 'pass'
    (exit 0 and "passed=N failed=0"), 'fail' (a source check, or exit 1 with the harness's own
    "passed=N failed=1 <reason>" summary), 'compile' (javac did not build it) and 'error' (anything else: a
    launcher or tool fault, a crash without the summary).  Only 'fail' is a kill."""
    seeded, bridge, read, registry = srcs[SEEDED], srcs[BRIDGE], srcs[READ], srcs[REGISTRY]
    fails, slice_src = check_sources(seeded, bridge, patterns, srcs[HEADER], read)
    if fails:
        return 'fail', '\n'.join(fails) + '\n'
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {**FIXTURES, 'android/provider/Settings.java': settings_fixture,
                 'adapter/contentprovider/SettingsSeededDefaults.java': seeded,
                 'adapter/contentprovider/OhSettingRead.java': read,
                 'adapter/contentprovider/SettingsGenerationRegistry.java': registry,
                 'adapter/contentprovider/BridgeSlice.java': slice_src,
                 'adapter/contentprovider/Main.java': HARNESS}
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        out = root / 'classes'
        try:
            compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)]
                                      + [str(p) for p in root.rglob('*.java')], capture_output=True, text=True)
        except OSError as e:
            return 'compile', str(e)
        if compiled.returncode or not (out / 'adapter/contentprovider/Main.class').exists():
            return 'compile', compiled.stdout + compiled.stderr
        try:
            result = subprocess.run([str(java or jdk / 'java'), '-cp', str(out), 'adapter.contentprovider.Main'],
                                    capture_output=True, text=True)
        except OSError as e:
            return 'error', str(e)
        text = result.stdout + result.stderr
        summary = SUMMARY.findall(result.stdout)
        if len(summary) == 1:
            if result.returncode == 0 and summary[0][1] == '0':
                return 'pass', text
            if result.returncode == 1 and summary[0][1] == '1':
                return 'fail', text
        return 'error', f'rc={result.returncode} ' + text


def main():
    aosp = aosp_root()
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {HELPER}')
        return 1
    fails, settings_fixture, patterns = check_aosp(aosp)
    oh_rs = OH_RS.read_text()
    fails += [f'FAIL OH kit pin {OH_RS.name}: {t.strip()[:60]!r}' for t in OH_PINS if t not in oh_rs]
    if fails:
        print('\n'.join(fails))
        return 1
    print(f'pins: {len(AOSP_PINS)} AOSP texts, {len(OH_PINS)} OH kit texts, {len(patterns)} Arguments patterns, '
          f'{sum(map(len, SETTINGS_CONSTANTS.values())) + 1} constants, 4 structural checks')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    sources = {SEEDED: SEEDED.read_text(), BRIDGE: BRIDGE.read_text(), READ: READ.read_text(),
               REGISTRY: REGISTRY.read_text(), HEADER: HEADER.read_text()}
    status, output = run(jdk, settings_fixture, patterns, sources)
    print(output, end='')
    if status != 'pass':
        return 1
    if '--selftest-mutations' in sys.argv:
        # Fault injection for the runner itself: every mutant run gets a Java launcher that does not exist.
        java = Path('/nonexistent/java') if '--inject-tool-failure' in sys.argv else None
        counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}
        for name, target, old, new in MUTATIONS:
            if sources[target].count(old) != 1:
                print(f'MUTATION ERROR {name} (anchor found {sources[target].count(old)} times)')
                counts['ERROR'] += 1
                continue
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, settings_fixture, patterns, mutated, java)
            # Only a failed source check, or a run that completed with the harness's failure summary, kills.
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            counts[verdict] += 1
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'FAIL', 'rc='))), '')
            print(f'MUTATION {verdict} {name}' + (f'  [{reason[:120]}]' if verdict != 'SURVIVED' else ''))
        print('mutations: ' + ', '.join(f'{n} {k}' for k, n in counts.items()) + f' of {len(MUTATIONS)}')
        if counts['KILLED'] != len(MUTATIONS):
            return 1
    print('host_settings_seeded_defaults_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
