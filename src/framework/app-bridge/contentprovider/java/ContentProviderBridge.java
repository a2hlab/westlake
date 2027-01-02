/*
 * ContentProviderBridge.java
 *
 * Implements Android IContentProvider and routes data operations to
 * OpenHarmony DataShareExtensionAbility (Stage model) via JNI.
 *
 * Supports two scenarios:
 *   1. Android App -> OH system DataShare (contacts, media, etc.)
 *      URI converted from content://authority to datashare:///bundleName.
 *      Data operations forwarded to OH DataShareHelper via JNI/IPC.
 *
 *   2. Android App -> Another Android App's ContentProvider
 *      Managed by ContentProviderRegistry (in-process registry).
 *      No OH system service involvement.
 *
 * Extends ContentProviderNative (Binder stub) so it can be returned
 * directly from ActivityManagerAdapter.getContentProvider() as a valid
 * IContentProvider Binder reference.
 *
 * Reference:
 *   Android: core/java/android/content/ContentProviderNative.java
 *   OH:      DataShare::DataShareHelper (Stage model client)
 */
package adapter.contentprovider;

import android.content.AttributionSource;
import android.content.ContentProviderNative;
import android.content.ContentValues;
import android.content.IContentProvider;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.ICancellationSignal;
import android.os.ParcelFileDescriptor;
import android.os.RemoteCallback;
import android.provider.Settings;
import android.util.ArrayMap;
import adapter.core.AdapterLog;

import adapter.contentprovider.ContentProviderUriConverter;

import java.io.FileNotFoundException;
import java.util.ArrayList;

/**
 * Bridge that implements IContentProvider and forwards operations to
 * OH DataShareHelper (Stage model) or a local Android ContentProvider.
 *
 * One instance per authority (content provider).
 */
public class ContentProviderBridge extends ContentProviderNative {

    private static final String TAG = "OH_CPBridge";

    private final String mAuthority;
    private final String mOhBundleName;

    // Native OH DataShareHelper connection handle, obtained via JNI.
    // 0 means not connected.
    private long mNativeHandle;

    // Settings read-cache contract (content_provider_datashare_design_v2 ch.10):
    // one generation registry per Android settings table, and one OH
    // settingsdata key observer per tracked setting name.  Only the bridge for
    // com.ohos.settingsdata uses these; sSettingsBridge is that instance, the
    // target of the native onOhKeyChanged upcall.
    private final ArrayMap<String, SettingsGenerationRegistry> mGenerations = new ArrayMap<>();
    private final ArrayMap<String, Long> mKeyObservers = new ArrayMap<>();
    private static volatile ContentProviderBridge sSettingsBridge;

    public ContentProviderBridge(String authority) {
        mAuthority = authority;
        mOhBundleName = ContentProviderUriConverter.authorityToBundleName(authority);
        // The DataShare natives are staged out of the direction-2 bridge build
        // (OH_BRIDGE_MOD_DATASHARE off): nativeConnect then throws
        // UnsatisfiedLinkError, which no caller on the acquireProvider chain
        // catches.  Fail loud but survivable: handle 0 routes every CRUD method
        // into its existing "not connected" guard.
        long handle = 0;
        if (MEDIA_BUNDLE.equals(mOhBundleName)) {
            // Extension-mode provider: connected lazily on first use (needs a live
            // OH ability token, and Creator may block up to 2 s -- not on the
            // acquireProvider path).  mediastore_bridge_design 6.2.
            AdapterLog.i(TAG, "media provider: extension connect deferred to first use");
        } else {
            try {
                handle = nativeConnect(mOhBundleName);
            } catch (Throwable t) {
                AdapterLog.e(TAG, "nativeConnect unavailable (DataShare natives staged out"
                        + " of liboh_adapter_bridge.so), authority=" + authority, t);
            }
        }
        mNativeHandle = handle;
        if (SETTINGS_BUNDLE.equals(mOhBundleName) && mNativeHandle != 0) {
            sSettingsBridge = this;
        }
        AdapterLog.d(TAG, "Created bridge: authority=" + authority
                + " -> ohBundle=" + mOhBundleName
                + ", handle=" + mNativeHandle);
    }

    /**
     * Release native resources. Called when this bridge is no longer needed.
     */
    public void release() {
        if (mNativeHandle != 0) {
            synchronized (mKeyObservers) {
                for (int i = 0; i < mKeyObservers.size(); i++) {
                    nativeUnregisterObserver(mNativeHandle,
                            settingKeyUri(mKeyObservers.keyAt(i)), mKeyObservers.valueAt(i));
                }
                mKeyObservers.clear();
            }
            synchronized (mGenerations) {
                for (int i = 0; i < mGenerations.size(); i++) mGenerations.valueAt(i).close();
                mGenerations.clear();
            }
            if (sSettingsBridge == this) sSettingsBridge = null;
            nativeDisconnect(mNativeHandle);
            mNativeHandle = 0;
            AdapterLog.d(TAG, "Released bridge: authority=" + mAuthority);
        }
    }

    public String getAuthority() {
        return mAuthority;
    }

    // ========================================================================
    // IContentProvider implementation: CRUD operations
    // ========================================================================

    // [BRIDGED] query -> OH DataShareHelper.Query()
    @Override
    public Cursor query(AttributionSource attributionSource, Uri uri,
            String[] projection, Bundle queryArgs,
            ICancellationSignal cancellationSignal) {
        if (!ensureConnected()) {
            AdapterLog.e(TAG, "query: not connected, authority=" + mAuthority);
            return null;
        }

        String ohUri = ContentProviderUriConverter.toOhUri(uri);

        // Extract SQL selection/selectionArgs from Bundle (AOSP 14 style)
        String selection = null;
        String[] selectionArgs = null;
        String sortOrder = null;
        if (queryArgs != null) {
            selection = queryArgs.getString("android:query-arg-sql-selection");
            selectionArgs = queryArgs.getStringArray("android:query-arg-sql-selection-args");
            sortOrder = queryArgs.getString("android:query-arg-sql-sort-order");
        }

        // Settings.NameValueCache falls back to this cursor read when call()
        // gives no Bundle (which call() does for a failed OH read): a
        // single-name read of the global / secure / system table gets the
        // call() answer, in SettingsProvider.query's single-name shape.
        String[] single = SETTINGS_BUNDLE.equals(mOhBundleName) && uri != null
                ? SettingsSeededDefaults.queryRead(uri.getPathSegments(), selection, selectionArgs)
                : null;
        if (single != null) {
            String[] columns = SettingsSeededDefaults.columns(projection);
            SettingValue read = querySettingValue(single[0], single[1]);
            // OH read failed with nothing to answer: no cursor, NameValueCache's
            // error branch, which returns before its cache and its trackers are
            // touched.
            if (!read.answered) return null;
            final String table = single[0].substring(4);
            final String name = single[1];
            // A cursor value is never left current in a reader's cache.  For a
            // cursor NameValueCache reads the value, then checks the key's
            // tracker under its lock (caching only if unchanged; a changed one
            // adopts the current generation and keeps the value cached before),
            // and closes the cursor last.  As this query is its fall-through
            // after a failed call(), the tracker may predate a write; the bump
            // on close leaves it behind again, so the next read drops whatever
            // is cached and asks.  Cost: one more call() for that key.
            MatrixCursor cursor = new MatrixCursor(columns, read.present ? 1 : 0) {
                private boolean mBumped;

                @Override
                public void close() {
                    super.close();
                    if (mBumped) return;
                    mBumped = true;
                    SettingsGenerationRegistry reg = generationRegistry(table);
                    if (reg != null) reg.increment(name, "cursor read");
                }
            };
            if (read.present) cursor.addRow(SettingsSeededDefaults.row(columns, name, read.value));
            return cursor;
        }

        AdapterLog.d(TAG, "[BRIDGED] query: " + uri + " -> " + ohUri);
        return nativeQuery(mNativeHandle, ohUri, projection, selection, selectionArgs, sortOrder);
    }

    // [BRIDGED] insert -> OH DataShareHelper.Insert()
    @Override
    public Uri insert(AttributionSource attributionSource, Uri uri,
            ContentValues values, Bundle extras) {
        if (!ensureConnected()) {
            AdapterLog.e(TAG, "insert: not connected, authority=" + mAuthority);
            return null;
        }

        String ohUri = ContentProviderUriConverter.toOhUri(uri);
        AdapterLog.d(TAG, "[BRIDGED] insert: " + uri + " -> " + ohUri);

        int rowId = nativeInsert(mNativeHandle, ohUri,
                contentValuesToKeys(values), contentValuesToValues(values),
                contentValuesToTypes(values));
        if (rowId >= 0) {
            return Uri.withAppendedPath(uri, String.valueOf(rowId));
        }
        return null;
    }

    // [BRIDGED] update -> OH DataShareHelper.Update()
    @Override
    public int update(AttributionSource attributionSource, Uri uri,
            ContentValues values, Bundle extras) {
        if (!ensureConnected()) {
            AdapterLog.e(TAG, "update: not connected, authority=" + mAuthority);
            return 0;
        }

        String ohUri = ContentProviderUriConverter.toOhUri(uri);

        String selection = null;
        String[] selectionArgs = null;
        if (extras != null) {
            selection = extras.getString("android:query-arg-sql-selection");
            selectionArgs = extras.getStringArray("android:query-arg-sql-selection-args");
        }

        AdapterLog.d(TAG, "[BRIDGED] update: " + uri + " -> " + ohUri);
        return nativeUpdate(mNativeHandle, ohUri,
                contentValuesToKeys(values), contentValuesToValues(values),
                contentValuesToTypes(values), selection, selectionArgs);
    }

    // [BRIDGED] delete -> OH DataShareHelper.Delete()
    @Override
    public int delete(AttributionSource attributionSource, Uri uri,
            Bundle extras) {
        if (!ensureConnected()) {
            AdapterLog.e(TAG, "delete: not connected, authority=" + mAuthority);
            return 0;
        }

        String ohUri = ContentProviderUriConverter.toOhUri(uri);

        String selection = null;
        String[] selectionArgs = null;
        if (extras != null) {
            selection = extras.getString("android:query-arg-sql-selection");
            selectionArgs = extras.getStringArray("android:query-arg-sql-selection-args");
        }

        AdapterLog.d(TAG, "[BRIDGED] delete: " + uri + " -> " + ohUri);
        return nativeDelete(mNativeHandle, ohUri, selection, selectionArgs);
    }

    // ========================================================================
    // IContentProvider implementation: Bulk operations
    // ========================================================================

    // [BRIDGED] bulkInsert -> OH DataShareHelper.BatchInsert()
    @Override
    public int bulkInsert(AttributionSource attributionSource, Uri uri,
            ContentValues[] values) {
        if (!ensureConnected()) {
            AdapterLog.e(TAG, "bulkInsert: not connected, authority=" + mAuthority);
            return 0;
        }

        String ohUri = ContentProviderUriConverter.toOhUri(uri);
        AdapterLog.d(TAG, "[BRIDGED] bulkInsert: " + uri + " -> " + ohUri + ", count=" + values.length);

        // Batch insert: serialize all ContentValues into parallel arrays
        int count = 0;
        for (ContentValues cv : values) {
            int result = nativeInsert(mNativeHandle, ohUri,
                    contentValuesToKeys(cv), contentValuesToValues(cv),
                    contentValuesToTypes(cv));
            if (result >= 0) count++;
        }
        return count;
    }

    // ========================================================================
    // IContentProvider implementation: Type & File operations
    // ========================================================================

    // [BRIDGED] getType -> OH DataShareHelper.GetType()
    @Override
    public String getType(AttributionSource attributionSource, Uri uri) {
        if (Settings.AUTHORITY.equals(mAuthority) && uri != null
                && SettingsRingtoneCacheLogic.isSettingsAuthority(uri.getAuthority())) {
            String cacheKey = SettingsRingtoneCacheLogic.resolveCacheKey(uri.getPathSegments());
            if (cacheKey != null) {
                String path = SettingsRingtoneCacheLogic.selectBackingFile(cacheKey, p -> {
                    java.io.File f = new java.io.File(p);
                    return f.isFile() && f.canRead();
                });
                return path != null ? SettingsRingtoneCacheLogic.mimeTypeForPath(path) : null;
            }
        }
        if (!ensureConnected()) return null;
        String ohUri = ContentProviderUriConverter.toOhUri(uri);
        AdapterLog.d(TAG, "[BRIDGED] getType: " + uri);
        return nativeGetType(mNativeHandle, ohUri);
    }

    // [BRIDGED] openFile -> OH DataShareHelper.OpenFile()
    @Override
    public ParcelFileDescriptor openFile(AttributionSource attributionSource,
            Uri uri, String mode, ICancellationSignal signal) throws FileNotFoundException {
        // r6g: AOSP SettingsProvider serves content://[user@]settings/system/*_cache
        // read-only for RingtoneManager / MediaPlayer default alarm/ringtone/notification
        // playback.  OH settingsdata DataShare has no file provider (extSpCtl == nullptr).
        if (Settings.AUTHORITY.equals(mAuthority) && uri != null
                && SettingsRingtoneCacheLogic.isSettingsAuthority(uri.getAuthority())) {
            String cacheKey = SettingsRingtoneCacheLogic.resolveCacheKey(uri.getPathSegments());
            if (cacheKey != null) {
                if (!SettingsRingtoneCacheLogic.isReadOnlyMode(mode)) {
                    throw AdapterLog.systemOnly(TAG, "openFile(" + uri + ", " + mode + ")");
                }
                String path = SettingsRingtoneCacheLogic.selectBackingFile(cacheKey, p -> {
                    java.io.File f = new java.io.File(p);
                    return f.isFile() && f.canRead();
                });
                if (path == null) {
                    throw new FileNotFoundException("No readable OH system sound for: " + uri);
                }
                AdapterLog.partial(TAG, "openFile(" + uri + ") -> OH system sound " + path);
                return ParcelFileDescriptor.open(new java.io.File(path),
                        ParcelFileDescriptor.MODE_READ_ONLY);
            }
        }
        if (!ensureConnected()) {
            throw new FileNotFoundException("Not connected: " + uri);
        }
        String ohUri = ContentProviderUriConverter.toOhUri(uri);
        AdapterLog.d(TAG, "[BRIDGED] openFile: " + uri + ", mode=" + mode);

        int fd = nativeOpenFile(mNativeHandle, ohUri, mode);
        if (fd < 0) {
            throw new FileNotFoundException("OH DataShare openFile failed: " + uri);
        }
        return ParcelFileDescriptor.adoptFd(fd);
    }

    // [BRIDGED] call -> OH DataShareHelper.Call() (custom extension method)
    @Override
    public Bundle call(AttributionSource attributionSource, String authority,
            String method, String arg, Bundle extras) {
        // The boot count comes from OH init and needs no settingsdata connection.
        if (Settings.AUTHORITY.equals(mAuthority)) {
            Bundle bootCount = BootCountSetting.call(authority, method, arg);
            if (bootCount != null) return bootCount;
        }
        if (!ensureConnected()) return null;
        AdapterLog.d(TAG, "[BRIDGED] call: authority=" + authority
                + ", method=" + method + ", arg=" + arg);
        // Settings reads/writes values via call(GET_*/PUT_*, name); OH settingsdata
        // has no Call extension, so map them onto its single KEYWORD/VALUE table
        // (AOSP Settings.NameValueCache expects the reply Bundle's "value" key).
        if (SETTINGS_BUNDLE.equals(mOhBundleName) && method != null) {
            if (method.startsWith("GET_")) {
                SettingValue read = querySettingValue(method, arg);
                // A failed OH read gets no Bundle.  NameValueCache handles any
                // Bundle under its lock against the key's tracker: it caches the
                // value if that tracker is current, and a tracker whose
                // generation moved adopts the new one without dropping the value
                // cached before (Settings.NameValueCache.getStringForUser,
                // GenerationTracker.isGenerationChanged).  A failed reply would
                // either cache its null or re-validate an invalidated value,
                // whatever tracker a SettingsProvider-style reply (a slot and its
                // generation at reply time) carries.  With no Bundle the reader falls
                // through to query(), which gets no cursor for the same failure
                // and returns before touching its cache or trackers.
                // A synthesized value that answers a failed read takes the same
                // route (NameValueCache could cache any Bundle under a tracker it
                // already holds); the fall-through query still returns it.
                if (read.readFailed) return null;
                Bundle b = new Bundle();
                b.putString("value", read.value);  // null = unset -> App uses default
                // The provider half of NameValueCache: when the reader asked for
                // a generation tracker (Settings.NameValueCache.getStringForUser
                // puts _track_generation into args), attach one -- but only if
                // this process can learn about changes to that key, i.e. the OH
                // settingsdata observer for it is up.  Without it the reader
                // keeps calling per read, as it does today.
                if (extras != null && extras.containsKey(Settings.CALL_METHOD_TRACK_GENERATION_KEY)
                        && arg != null && ensureKeyObserver(arg)) {
                    SettingsGenerationRegistry reg = generationRegistry(method.substring(4));
                    if (reg != null) reg.addGenerationData(b, arg);
                }
                return b;
            }
            if (method.startsWith("PUT_")) {
                putSettingValue(arg, extras != null ? extras.getString("value") : null);
                // Our own write: bump now (SettingsProvider does so in the same
                // call), then announce it to every other Android process --
                // a normal HAP cannot observe settingsdata, so the writer is
                // the change source (design ch.10, D).  The announcement also
                // comes back to this process; a second bump is harmless.
                SettingsGenerationRegistry reg = generationRegistry(method.substring(4));
                if (reg != null && arg != null) reg.increment(arg, "PUT");
                if (arg != null) {
                    try {
                        nativePublishSettingChanged(arg);
                    } catch (Throwable t) {
                        AdapterLog.w(TAG, "announce setting change " + arg + ": " + t);
                    }
                }
                return Bundle.EMPTY;
            }
            Bundle configReply = SettingsConfigBridge.call(method, extras,
                    () -> generationRegistry("config"));
            if (configReply != null) return configReply;
        }
        return nativeCall(mNativeHandle, authority, method, arg, extras);
    }

    // OH settingsdata proxy URI: single KEYWORD/VALUE table under silent access.
    // Ref OH SettingProvider (setting_provider.cpp): SETTINGSDATA?Proxy=true.
    private static final String SETTINGS_PROXY_URI =
            "datashare:///com.ohos.settingsdata/entry/settingsdata/SETTINGSDATA?Proxy=true";
    private static final String SETTINGS_BUNDLE = "com.ohos.settingsdata";
    private static final String MEDIA_BUNDLE = "com.ohos.medialibrary.medialibrarydata";
    /** medialibrary DataShareExtAbility base URI (base_data_uri.h MEDIALIBRARY_DATA_URI). */
    private static final String MEDIA_EXT_URI = "datashare:///media";
    /** M-1 probe: Photos query through the photo-access entry (userfilemgr_uri.h). */
    private static final String MEDIA_PROBE_URI =
            "datashare:///media/phaccess_photo_operation/query";

    /**
     * Connected handle available?  For the media provider this is where the
     * extension connection is made, with the OH token of the current foreground
     * ability (mediastore_bridge_design 6.2).  A failed attempt is not cached:
     * the next call retries.
     */
    private synchronized boolean ensureConnected() {
        if (mNativeHandle != 0) return true;
        if (!MEDIA_BUNDLE.equals(mOhBundleName)) return false;
        long tokenAddr = 0L;
        try {
            android.os.IBinder fg = adapter.core.OhTokenRegistry.getForegroundToken();
            Long addr = fg == null ? null : adapter.core.OhTokenRegistry.findOhToken(fg);
            if (addr != null) tokenAddr = addr.longValue();
        } catch (Throwable t) {
            AdapterLog.w(TAG, "media connect: token lookup threw: " + t);
        }
        if (tokenAddr == 0L) {
            AdapterLog.w(TAG, "media connect: no foreground OH ability token yet, not connected");
            return false;
        }
        long handle = 0;
        try {
            handle = nativeConnectExt(mOhBundleName, MEDIA_EXT_URI, tokenAddr);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeConnectExt unavailable, authority=" + mAuthority, t);
        }
        if (handle == 0) {
            AdapterLog.w(TAG, "media connect: extension connect failed (will retry)");
            return false;
        }
        mNativeHandle = handle;
        AdapterLog.i(TAG, "media connect: extension connect OK handle=" + handle);
        if (AdapterLog.probeOn()) probeMedia();
        return true;
    }

    /**
     * M-1 diagnostic, only with "hilog -b D -T Adapter_Probe": one fixed Photos
     * query to establish connection, permission chain and whether Photos has
     * rows.  Not a delivery path (the MediaStore translation is M-2).
     */
    private void probeMedia() {
        try {
            Cursor c = nativeQuery(mNativeHandle, MEDIA_PROBE_URI,
                    new String[] {"file_id", "display_name", "media_type"}, null, null, null);
            int rows = c == null ? -1 : c.getCount();
            StringBuilder first = new StringBuilder();
            if (c != null && c.moveToFirst()) {
                for (int i = 0; i < c.getColumnCount(); i++) {
                    first.append(c.getColumnName(i)).append('=').append(c.getString(i)).append(' ');
                }
            }
            if (c != null) c.close();
            AdapterLog.w(TAG, "[PROBE] media " + MEDIA_PROBE_URI + " rows=" + rows
                    + (first.length() > 0 ? " first={" + first.toString().trim() + "}" : ""));
        } catch (Throwable t) {
            AdapterLog.w(TAG, "[PROBE] media query threw: " + t);
        }
    }

    private static final String SETTINGS_USER_URI_PREFIX =
            "datashare:///com.ohos.settingsdata/entry/settingsdata/USER_SETTINGSDATA_";
    private static long sUserSettingsHandle;

    /**
     * Read one key of OH settingsdata's per-user table USER_SETTINGSDATA_<ohUserId>
     * (the table OH ui_appearance DarkModeManager keeps settings.uiappearance.* in,
     * setting_data_manager.cpp SETTING_DATA_USER_URI_PREFIX), on a connection of
     * its own, through the narrow native nativeQuerySetting: an OH business error,
     * no ResultSet, an unreadable row count or an unreadable row is FAILED, and
     * only a query that succeeded with zero rows is ABSENT.  nativeQuery cannot
     * tell these apart and is not used.  Used by the uimode service; the
     * SETTINGSDATA reads of querySettingValue use the same native.
     */
    public static OhSettingRead readOhUserSetting(int ohUserId, String key) {
        long handle;
        synchronized (ContentProviderBridge.class) {
            if (sUserSettingsHandle == 0) {
                try {
                    sUserSettingsHandle = nativeConnect(SETTINGS_BUNDLE);
                } catch (Throwable t) {
                    return OhSettingRead.failed("nativeConnect threw " + t);
                }
                if (sUserSettingsHandle == 0) {
                    return OhSettingRead.failed("settingsdata connect failed");
                }
            }
            handle = sUserSettingsHandle;
        }
        String uri = SETTINGS_USER_URI_PREFIX + ohUserId + "?Proxy=true";
        try {
            return OhSettingRead.fromNative(nativeQuerySetting(handle, uri, key));
        } catch (Throwable t) {
            return OhSettingRead.failed("nativeQuerySetting threw " + t);
        }
    }

    /**
     * OH settingsdata notifies per key on this URI form (its own native
     * clients observe it the same way, e.g. sensor_data_manager.cpp
     * AssembleUri: SETTING_URI_PROXY + "&key=" + key).
     */
    private static String settingKeyUri(String name) {
        return SETTINGS_PROXY_URI + "&key=" + name;
    }

    private SettingsGenerationRegistry generationRegistry(String table) {
        synchronized (mGenerations) {
            SettingsGenerationRegistry reg = mGenerations.get(table);
            if (reg == null && !mGenerations.containsKey(table)) {
                try {
                    reg = new SettingsGenerationRegistry(table);
                } catch (java.io.IOException e) {
                    AdapterLog.w(TAG, "settings generation store for " + table
                            + " unavailable, readers stay uncached: " + e);
                }
                mGenerations.put(table, reg);   // null = tried and failed, do not retry per read
            }
            return reg;
        }
    }

    /**
     * Register the OH settingsdata observer for {@code name} once.  Returns
     * true when this process is now told about changes to that key, which is
     * the precondition for handing out a generation tracker.
     */
    private boolean ensureKeyObserver(String name) {
        // A parameter-backed key has no settingsdata row to observe; its
        // change source is the OH parameter watcher.
        String param = ohParamBacking(name);
        if (param != null) return ensureParamWatch(param);
        synchronized (mKeyObservers) {
            Long existing = mKeyObservers.get(name);
            if (existing != null) return existing != 0L;
            long obs = 0L;
            try {
                obs = nativeRegisterObserver(mNativeHandle, settingKeyUri(name), name);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "nativeRegisterObserver(" + name + "): " + t);
            }
            if (obs == 0L) {
                AdapterLog.w(TAG, "no change source for setting " + name
                        + " (OH observer refused, relay not up); reads of it stay uncached");
            }
            mKeyObservers.put(name, obs);   // 0 = failed, remembered so it is not retried per read
            return obs != 0L;
        }
    }

    /**
     * Upcall from native (OH IPC thread): setting {@code name} changed --
     * either an OH settingsdata observer fired (when the platform allowed
     * one) or another Android process announced its write through
     * adapter.event.SETTING_CHANGED.  The write-side duties SettingsProvider
     * performs on a write: bump the generation so every NameValueCache drops
     * the value, and notify the Android ContentObservers registered on the
     * setting's URI.
     */
    static void onOhKeyChanged(String name) {
        if (name == null) return;
        // No settings bridge yet = no generation tracker was handed out in this
        // process; the observers below may still exist (an observer can be
        // registered without ever reading the key).
        ContentProviderBridge self = sSettingsBridge;
        if (self != null) {
            synchronized (self.mGenerations) {
                for (int i = 0; i < self.mGenerations.size(); i++) {
                    SettingsGenerationRegistry reg = self.mGenerations.valueAt(i);
                    if (reg != null && reg.isTracked(name)) reg.increment(name, "OH change");
                }
            }
        }
        try {
            // The table is not known here, so all three key URIs are notified --
            // de-duplicated: System/Secure.getUriFor return the Global URI for a
            // MOVED_TO_GLOBAL key, and an observer must hear one write once, as
            // from SettingsProvider.
            java.util.LinkedHashSet<Uri> distinct = new java.util.LinkedHashSet<>();
            distinct.add(Settings.System.getUriFor(name));
            distinct.add(Settings.Secure.getUriFor(name));
            distinct.add(Settings.Global.getUriFor(name));
            Uri[] uris = distinct.toArray(new Uri[0]);
            ContentServiceAdapter.getInstance().notifyChange(uris, null, false, 0,
                    android.os.UserHandle.myUserId(), 0, null);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "notifyChange for setting " + name + ": " + t);
        }
    }

    /**
     * One settings read: the value, whether the setting exists (a row, a seed
     * or a synthesized value; a stored NULL exists with a null value), whether
     * the OH read failed, and whether there is an answer at all.  Nothing from
     * a read that failed reaches a reader's cache: call(GET_*) returns no
     * Bundle, and the cursor path answers (a synthesized value) or gives no
     * cursor.
     */
    private static final class SettingValue {
        final String value;
        final boolean present;
        final boolean readFailed;
        final boolean answered;
        SettingValue(String value, boolean present, boolean readFailed, boolean answered) {
            this.value = value;
            this.present = present;
            this.readFailed = readFailed;
            this.answered = answered;
        }
    }

    /**
     * Read one setting value from OH settingsdata by KEYWORD, through
     * nativeQuerySetting, which keeps OH's outcomes apart (a business error,
     * an unreadable result or row is FAILED, not "no row").  {@code method} is
     * the GET_* call method, which names the Android settings table.  A row
     * wins (a stored NULL stays null); with no row, a key AOSP SettingsProvider
     * seeds (SettingsSeededDefaults) answers its seed and the known
     * Android-only keys their synthesized value (Phase 3, e.g. android_id); a
     * failed read has no answer, except that a synthesized key still answers
     * as it always has, uncached (no Bundle: through the fall-through query).
     * [PARTIAL] OH settingsdata has one KEYWORD/VALUE table for all three
     * Android tables, so a key written in one table is read back from the
     * others too (e.g. secure device_name after a global write), where
     * SettingsProvider keeps global, secure and system apart.  Both read
     * paths give that same answer; the shared table predates R-ADP-103.
     */
    private SettingValue querySettingValue(String method, String name) {
        OhSettingRead read = readSettingRow(name);
        boolean failed = read.status == OhSettingRead.FAILED;
        if (SettingsSeededDefaults.get(method, name) != null) {
            return new SettingValue(SettingsSeededDefaults.answer(method, name, read), !failed, failed, !failed);
        }
        if (read.status == OhSettingRead.PRESENT) {
            return new SettingValue(read.value, true, false, true);
        }
        // No row, or the read failed: synthesize known Android-only keys.  After
        // a failed read a synthesized value still answers, but stays a failed
        // read (uncacheable): OH may hold a row that could not be read.
        String synthesized = synthesizeAndroidOnlyKey(name);
        return new SettingValue(synthesized, synthesized != null, failed, synthesized != null || !failed);
    }

    /** One KEYWORD of SETTINGSDATA through nativeQuerySetting; a failure is logged. */
    private OhSettingRead readSettingRow(String name) {
        OhSettingRead read;
        try {
            read = OhSettingRead.fromNative(nativeQuerySetting(mNativeHandle, SETTINGS_PROXY_URI, name));
        } catch (Throwable t) {
            read = OhSettingRead.failed("nativeQuerySetting threw " + t);
        }
        if (read.status == OhSettingRead.FAILED) {
            AdapterLog.w(TAG, "settings read of " + name + " failed, answered as unset: " + read.detail);
        }
        return read;
    }

    /**
     * Synthesize values for Android-only setting keys that OH settingsdata has no
     * row for.  Unknown keys return null so the App falls back to its own default.
     * Extend here as Phase 1+2 device logs reveal which keys Toutiao actually reads.
     */
    private String synthesizeAndroidOnlyKey(String name) {
        if ("android_id".equals(name)) {
            return stableAndroidId();
        }
        // P2.2: the three Android animation scales.  OH has ONE animation
        // scale, ArkUI's persist.sys.arkui.animationscale (default "1"; ArkUI
        // SystemProperties reads and watches it), which the platform applies to
        // window, transition and animator animations alike.
        if (android.provider.Settings.Global.WINDOW_ANIMATION_SCALE.equals(name)
                || android.provider.Settings.Global.TRANSITION_ANIMATION_SCALE.equals(name)
                || android.provider.Settings.Global.ANIMATOR_DURATION_SCALE.equals(name)) {
            ensureParamWatch(OH_ANIMATION_SCALE);   // first use starts the change source
            return adapter.packagemanager.PackageManagerAdapter.getOhSystemProperty(
                    "persist.sys.arkui.animationscale", "1");
        }
        // P2.2: OH has no user switch that disables cross-window blur, so the
        // AOSP SettingsProvider default (0 = blurs allowed) is the value.
        if (android.provider.Settings.Global.DISABLE_WINDOW_BLURS.equals(name)) {
            return "0";
        }
        return null;
    }

    /**
     * A stable 64-bit device id rendered as 16 lowercase hex (Settings.Secure
     * ANDROID_ID format), derived from ro.serialno so it survives reboots and
     * differs per device.  Not persisted: the stable seed yields the same value.
     */
    private static String stableAndroidId() {
        String seed = android.os.SystemProperties.get("ro.serialno", "");
        if (seed == null || seed.isEmpty()) {
            seed = "oh-adapter-fallback-seed";
        }
        long h = 1125899906842597L;
        for (int i = 0; i < seed.length(); i++) {
            h = 31 * h + seed.charAt(i);
        }
        return String.format("%016x", h);
    }

    /**
     * Write one setting value into OH settingsdata by KEYWORD: update the existing
     * row, or insert a new KEYWORD/VALUE row when none matched.
     */
    private void putSettingValue(String name, String value) {
        int rows = nativeUpdate(mNativeHandle, SETTINGS_PROXY_URI,
                new String[]{"VALUE"}, new String[]{value}, new int[]{1},
                "KEYWORD = ?", new String[]{name});
        if (rows <= 0) {
            nativeInsert(mNativeHandle, SETTINGS_PROXY_URI,
                    new String[]{"KEYWORD", "VALUE"}, new String[]{name, value},
                    new int[]{1, 1});
        }
    }

    // ========================================================================
    // IContentProvider implementation: Stub methods (no OH equivalent)
    // ========================================================================

    // [STUB] openAssetFile - OH does not have a direct equivalent
    @Override
    public AssetFileDescriptor openAssetFile(AttributionSource attributionSource,
            Uri uri, String mode, ICancellationSignal signal) throws FileNotFoundException {
        AdapterLog.d(TAG, "[STUB] openAssetFile: " + uri);
        // Fall back to openFile and wrap as AssetFileDescriptor
        ParcelFileDescriptor pfd = openFile(attributionSource, uri, mode, signal);
        if (pfd != null) {
            return new AssetFileDescriptor(pfd, 0, AssetFileDescriptor.UNKNOWN_LENGTH);
        }
        return null;
    }

    // [STUB] openTypedAssetFile
    @Override
    public AssetFileDescriptor openTypedAssetFile(AttributionSource attributionSource,
            Uri uri, String mimeTypeFilter, Bundle opts,
            ICancellationSignal signal) throws FileNotFoundException {
        AdapterLog.d(TAG, "[STUB] openTypedAssetFile: " + uri);
        return openAssetFile(attributionSource, uri, "r", signal);
    }

    // [STUB] applyBatch
    @Override
    public android.content.ContentProviderResult[] applyBatch(
            AttributionSource attributionSource, String authority,
            ArrayList<android.content.ContentProviderOperation> operations) {
        AdapterLog.d(TAG, "[STUB] applyBatch: authority=" + authority
                + ", ops=" + (operations != null ? operations.size() : 0));
        // Return empty results for now
        return new android.content.ContentProviderResult[0];
    }

    // [STUB] getStreamTypes
    @Override
    public String[] getStreamTypes(AttributionSource attributionSource,
            Uri uri, String mimeTypeFilter) {
        AdapterLog.d(TAG, "[STUB] getStreamTypes: " + uri);
        return null;
    }

    // [STUB] canonicalize -> OH DataShareHelper.NormalizeUri()
    @Override
    public Uri canonicalize(AttributionSource attributionSource, Uri uri) {
        AdapterLog.d(TAG, "[STUB] canonicalize: " + uri);
        return uri;
    }

    // [STUB] uncanonicalize -> OH DataShareHelper.DenormalizeUri()
    @Override
    public Uri uncanonicalize(AttributionSource attributionSource, Uri uri) {
        AdapterLog.d(TAG, "[STUB] uncanonicalize: " + uri);
        return uri;
    }

    // [STUB] refresh
    @Override
    public boolean refresh(AttributionSource attributionSource, Uri uri,
            Bundle extras, ICancellationSignal signal) {
        AdapterLog.d(TAG, "[STUB] refresh: " + uri);
        return false;
    }

    // [STUB] checkUriPermission - OH uses different permission model
    @Override
    public int checkUriPermission(AttributionSource attributionSource,
            Uri uri, int uid, int modeFlags) {
        AdapterLog.d(TAG, "[STUB] checkUriPermission: " + uri);
        // Grant by default within adapter
        return android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    // [STUB] createCancellationSignal
    @Override
    public ICancellationSignal createCancellationSignal() {
        AdapterLog.d(TAG, "[STUB] createCancellationSignal");
        return null;
    }

    // [STUB] Async variants
    @Override
    public void getTypeAsync(AttributionSource attributionSource,
            Uri uri, RemoteCallback callback) {
        AdapterLog.d(TAG, "[STUB] getTypeAsync: " + uri);
    }

    @Override
    public void canonicalizeAsync(AttributionSource attributionSource,
            Uri uri, RemoteCallback callback) {
        AdapterLog.d(TAG, "[STUB] canonicalizeAsync: " + uri);
    }

    @Override
    public void uncanonicalizeAsync(AttributionSource attributionSource,
            Uri uri, RemoteCallback callback) {
        AdapterLog.d(TAG, "[STUB] uncanonicalizeAsync: " + uri);
    }

    @Override
    public void getTypeAnonymousAsync(Uri uri, RemoteCallback callback) {
        AdapterLog.d(TAG, "[STUB] getTypeAnonymousAsync: " + uri);
    }

    // ========================================================================
    // ContentValues serialization helpers
    // ========================================================================

    /**
     * Extract keys from ContentValues as a String array for JNI transfer.
     */
    private static String[] contentValuesToKeys(ContentValues values) {
        if (values == null || values.size() == 0) return new String[0];
        return values.keySet().toArray(new String[0]);
    }

    /**
     * Extract values from ContentValues as a String array for JNI transfer.
     * Each value is converted to its string representation.
     * null values are represented as the string "\0NULL\0".
     */
    private static String[] contentValuesToValues(ContentValues values) {
        if (values == null || values.size() == 0) return new String[0];
        String[] keys = contentValuesToKeys(values);
        String[] result = new String[keys.length];
        for (int i = 0; i < keys.length; i++) {
            Object val = values.get(keys[i]);
            result[i] = (val != null) ? val.toString() : "\0NULL\0";
        }
        return result;
    }

    /**
     * Extract value type codes from ContentValues for JNI type dispatch.
     * Type codes: 0=null, 1=string, 2=int, 3=long, 4=float, 5=double, 6=blob
     */
    private static int[] contentValuesToTypes(ContentValues values) {
        if (values == null || values.size() == 0) return new int[0];
        String[] keys = contentValuesToKeys(values);
        int[] types = new int[keys.length];
        for (int i = 0; i < keys.length; i++) {
            Object val = values.get(keys[i]);
            if (val == null) {
                types[i] = 0;
            } else if (val instanceof String) {
                types[i] = 1;
            } else if (val instanceof Integer) {
                types[i] = 2;
            } else if (val instanceof Long) {
                types[i] = 3;
            } else if (val instanceof Float) {
                types[i] = 4;
            } else if (val instanceof Double) {
                types[i] = 5;
            } else if (val instanceof byte[]) {
                types[i] = 6;
            } else {
                types[i] = 1; // Default to string
            }
        }
        return types;
    }

    // ========================================================================
    // Native methods (implemented in oh_datashare_client.cpp)
    // ========================================================================

    /**
     * Connect to OH DataShareHelper for the given bundleName.
     * @return native handle (>0 on success, 0 on failure)
     */
    private static native long nativeConnect(String bundleName);

    /** Extension-mode connect (ds_connectExt); 0 on failure. */
    private static native long nativeConnectExt(String bundleName, String extUri,
            long ohTokenAddr);

    /**
     * Disconnect and release OH DataShareHelper.
     */
    private static native void nativeDisconnect(long handle);

    /**
     * Execute query via OH DataShareHelper.Query().
     * Returns a MatrixCursor filled with results from OH AbsSharedResultSet.
     */
    private static native Cursor nativeQuery(long handle, String ohUri,
            String[] projection, String selection, String[] selectionArgs,
            String sortOrder);

    /**
     * Execute insert via OH DataShareHelper.Insert().
     * ContentValues are passed as parallel arrays: keys[], values[], types[].
     * @return row ID of inserted record, or -1 on error
     */
    /** {status, value, detail}: see OHDataShareClient::querySetting / OhSettingRead.fromNative. */
    private static native String[] nativeQuerySetting(long handle, String ohUri, String key);

    private static native int nativeInsert(long handle, String ohUri,
            String[] keys, String[] values, int[] types);

    /**
     * Execute update via OH DataShareHelper.Update().
     * @return number of rows updated
     */
    private static native int nativeUpdate(long handle, String ohUri,
            String[] keys, String[] values, int[] types,
            String selection, String[] selectionArgs);

    /**
     * Execute delete via OH DataShareHelper.Delete().
     * @return number of rows deleted
     */
    private static native int nativeDelete(long handle, String ohUri,
            String selection, String[] selectionArgs);

    /**
     * Get MIME type for the given URI.
     */
    private static native String nativeGetType(long handle, String ohUri);

    /**
     * Open file via OH DataShareHelper.OpenFile().
     * @return file descriptor (>= 0 on success, -1 on error)
     */
    private static native int nativeOpenFile(long handle, String ohUri, String mode);

    /**
     * Call custom method via OH DataShareHelper.
     */
    private static native Bundle nativeCall(long handle, String authority,
            String method, String arg, Bundle extras);

    /**
     * Register an OH DataAbilityObserver on {@code ohUri}; {@code tag} comes
     * back verbatim in onOhKeyChanged.  Returns an observer handle, 0 on failure.
     */
    private static native long nativeRegisterObserver(long handle, String ohUri, String tag);

    private static native void nativeUnregisterObserver(long handle, String ohUri, long observer);

    /** Publish adapter.event.SETTING_CHANGED (data = name) to every Android process. */
    private static native void nativePublishSettingChanged(String name);

    // ==================== OH-parameter-backed settings keys ====================
    // Settings keys with no OH settingsdata row whose value is synthesized from
    // an OH system parameter (synthesizeAndroidOnlyKey).  Their change source is
    // OH's parameter watcher (oh_param_watcher.cpp, liboh_kit_beget_proxy), not
    // a settingsdata observer.  Registered on demand: the first read or
    // observer registration of a backed key in this process (D3.5-03).

    /** ArkUI's single animation scale; OH applies it to all animation kinds. */
    static final String OH_ANIMATION_SCALE = "persist.sys.arkui.animationscale";

    private static final String[] ANIMATION_SCALE_KEYS = {
        Settings.Global.WINDOW_ANIMATION_SCALE,
        Settings.Global.TRANSITION_ANIMATION_SCALE,
        Settings.Global.ANIMATOR_DURATION_SCALE,
    };

    /** OH parameter -> last value seen (registration baseline); key absent = never watched. */
    private static final ArrayMap<String, String> sParamValues = new ArrayMap<>();
    /** OH parameter -> whether WatchParameter succeeded. */
    private static final ArrayMap<String, Boolean> sParamWatched = new ArrayMap<>();

    /** The OH parameter a settings key is synthesized from, or null. */
    static String ohParamBacking(String name) {
        for (String k : ANIMATION_SCALE_KEYS) {
            if (k.equals(name)) return OH_ANIMATION_SCALE;
        }
        return null;
    }

    /** The settings keys synthesized from {@code ohParam}. */
    private static String[] settingsKeysBackedBy(String ohParam) {
        return OH_ANIMATION_SCALE.equals(ohParam) ? ANIMATION_SCALE_KEYS : new String[0];
    }

    /**
     * Start watching {@code ohParam} once per process.  The value read just
     * before registering is the baseline, so the watcher's initial report of
     * the current value is not mistaken for a change.  Returns whether this
     * process now learns about changes to it.
     */
    static boolean ensureParamWatch(String ohParam) {
        synchronized (sParamWatched) {
            Boolean done = sParamWatched.get(ohParam);
            if (done != null) return done;
            String baseline = adapter.packagemanager.PackageManagerAdapter.getOhSystemProperty(ohParam, "");
            synchronized (sParamValues) {
                sParamValues.put(ohParam, baseline);
            }
            boolean ok = false;
            try {
                ok = nativeWatchParameter(ohParam);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "nativeWatchParameter(" + ohParam + "): " + t);
            }
            if (!ok) {
                AdapterLog.w(TAG, "no change source for OH parameter " + ohParam
                        + "; settings keys backed by it stay uncached and unobserved");
            }
            sParamWatched.put(ohParam, ok);   // remembered: not retried per read
            return ok;
        }
    }

    /**
     * Observer registration hook (ContentServiceAdapter): a settings URI
     * (content://settings/<table>/<name>) for a parameter-backed key starts
     * that parameter's change source, so the observer can be told.
     */
    static void onSettingsObserverRegistered(Uri uri) {
        if (uri == null || !Settings.AUTHORITY.equals(uri.getAuthority())) return;
        java.util.List<String> seg = uri.getPathSegments();
        if (seg == null || seg.size() != 2) return;
        String param = ohParamBacking(seg.get(1));
        if (param != null) ensureParamWatch(param);
    }

    /**
     * Upcall from native (OH IPC thread): OH parameter {@code ohParam} is now
     * {@code value}.  For each settings key backed by it, run the write-side
     * duties of SettingsProvider (onOhKeyChanged).  A report equal to the last
     * value seen is not a change and is dropped.
     */
    static void onOhParameterChanged(String ohParam, String value) {
        if (ohParam == null) return;
        String v = value != null ? value : "";
        synchronized (sParamValues) {
            if (v.equals(sParamValues.get(ohParam))) return;
            sParamValues.put(ohParam, v);
        }
        AdapterLog.i(TAG, "OH parameter " + ohParam + " -> " + v);
        for (String key : settingsKeysBackedBy(ohParam)) {
            onOhKeyChanged(key);
        }
    }

    private static native boolean nativeWatchParameter(String ohParam);

    @Override
    public String getProviderName() {
        return mAuthority;
    }
}