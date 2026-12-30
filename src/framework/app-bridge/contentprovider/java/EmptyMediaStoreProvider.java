/*
 * EmptyMediaStoreProvider.java
 *
 * r5w: Strictly read-only, zero-row AOSP MediaStore ("media") ContentProvider
 * fallback returned to ordinary apps when GmsProviderDirectory throws
 * IncompleteProviderCatalogue (no QUERY_ALL_PACKAGES) and the caller's own APK
 * does not declare "media".
 *
 * Security invariants (zero P27 weakening):
 *  - Never connects to OH DataShare or reads any external storage/media file.
 *  - query() returns a fresh 0-row MatrixCursor with the requested projection
 *    columns (matching AOSP 13+/17 MediaProvider with no accessible rows) and
 *    rejects any non-"media" URI authority with null.
 *  - Every mutator/file-open/permission API fails closed:
 *      insert -> null, bulkInsert/update/delete -> 0,
 *      openFile/openAssetFile/openTypedAssetFile -> FileNotFoundException,
 *      call -> null, getType -> null,
 *      checkUriPermission -> PackageManager.PERMISSION_DENIED (-1).
 */
package adapter.contentprovider;

import android.app.ContentProviderHolder;
import android.content.AttributionSource;
import android.content.ContentProviderNative;
import android.content.ContentProviderOperation;
import android.content.ContentProviderResult;
import android.content.ContentValues;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ProviderInfo;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.ICancellationSignal;
import android.os.ParcelFileDescriptor;
import android.os.RemoteCallback;

import adapter.core.AdapterLog;

import java.io.FileNotFoundException;
import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;

public final class EmptyMediaStoreProvider extends ContentProviderNative {

    private static final String TAG = "OH_EmptyMediaStore";
    private static final String AUTHORITY = "media";

    static final String[] DEFAULT_COLUMNS = new String[]{
            "_id",
            "_display_name",
            "mime_type",
            "_size",
            "date_added",
            "date_modified",
            "relative_path",
    };

    private static final EmptyMediaStoreProvider INSTANCE = new EmptyMediaStoreProvider();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private EmptyMediaStoreProvider() {}

    public static EmptyMediaStoreProvider getInstance() {
        return INSTANCE;
    }

    /**
     * Build a non-exported in-process ContentProviderHolder owned by the
     * caller's verified ApplicationInfo. Returns null if host is null.
     */
    public static ContentProviderHolder holderForHost(ApplicationInfo host) {
        if (host == null) return null;
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.partial(TAG,
                    "media authority: serving read-only 0-row MediaStore fallback "
                            + "(ordinary app with incomplete provider catalogue)");
        }
        ProviderInfo info = new ProviderInfo();
        info.authority = AUTHORITY;
        info.name = EmptyMediaStoreProvider.class.getName();
        info.exported = false;
        info.processName = host.processName != null ? host.processName : host.packageName;
        info.packageName = host.packageName;
        info.applicationInfo = host;
        ContentProviderHolder holder = new ContentProviderHolder(info);
        holder.provider = INSTANCE;
        holder.noReleaseNeeded = true;
        return holder;
    }

    /**
     * Pure helper: returns true only when rawAuthority is "media" or "<digits>@media".
     */
    static boolean isMediaAuthority(String rawAuthority) {
        if (rawAuthority == null || rawAuthority.isEmpty()) return false;
        int at = rawAuthority.indexOf('@');
        if (at < 0) return AUTHORITY.equals(rawAuthority);
        if (at == 0) return false;
        for (int i = 0; i < at; i++) {
            char c = rawAuthority.charAt(i);
            if (c < '0' || c > '9') return false;
        }
        return AUTHORITY.equals(rawAuthority.substring(at + 1));
    }

    /**
     * Pure helper: sanitize projection into a non-empty column list for MatrixCursor.
     */
    static String[] sanitizeProjection(String[] projection) {
        if (projection == null || projection.length == 0) {
            return DEFAULT_COLUMNS.clone();
        }
        ArrayList<String> cols = new ArrayList<>(projection.length);
        for (String col : projection) {
            if (col != null && !col.isEmpty()) {
                cols.add(col);
            }
        }
        if (cols.isEmpty()) {
            return DEFAULT_COLUMNS.clone();
        }
        return cols.toArray(new String[0]);
    }

    @Override
    public Cursor query(AttributionSource attributionSource, Uri uri,
            String[] projection, Bundle queryArgs,
            ICancellationSignal cancellationSignal) {
        if (uri == null || !isMediaAuthority(uri.getAuthority())) {
            return null;
        }
        return new MatrixCursor(sanitizeProjection(projection), 0);
    }

    @Override
    public String getType(AttributionSource attributionSource, Uri uri) {
        return null;
    }

    @Override
    public void getTypeAsync(AttributionSource attributionSource, Uri uri, RemoteCallback callback) {
        if (callback != null) {
            callback.sendResult(null);
        }
    }

    @Override
    public void getTypeAnonymousAsync(Uri uri, RemoteCallback callback) {
        if (callback != null) {
            callback.sendResult(null);
        }
    }

    @Override
    public Uri insert(AttributionSource attributionSource, Uri uri,
            ContentValues initialValues, Bundle extras) {
        return null;
    }

    @Override
    public int bulkInsert(AttributionSource attributionSource, Uri uri,
            ContentValues[] initialValues) {
        return 0;
    }

    @Override
    public int delete(AttributionSource attributionSource, Uri uri, Bundle extras) {
        return 0;
    }

    @Override
    public int update(AttributionSource attributionSource, Uri uri,
            ContentValues values, Bundle extras) {
        return 0;
    }

    @Override
    public ParcelFileDescriptor openFile(AttributionSource attributionSource,
            Uri uri, String mode, ICancellationSignal signal) throws FileNotFoundException {
        throw new FileNotFoundException("EmptyMediaStoreProvider is read-only (no accessible media)");
    }

    @Override
    public AssetFileDescriptor openAssetFile(AttributionSource attributionSource,
            Uri uri, String mode, ICancellationSignal signal) throws FileNotFoundException {
        throw new FileNotFoundException("EmptyMediaStoreProvider is read-only (no accessible media)");
    }

    @Override
    public ContentProviderResult[] applyBatch(AttributionSource attributionSource,
            String authority, ArrayList<ContentProviderOperation> operations) {
        return new ContentProviderResult[0];
    }

    @Override
    public Bundle call(AttributionSource attributionSource, String authority,
            String method, String arg, Bundle extras) {
        return null;
    }

    @Override
    public String[] getStreamTypes(AttributionSource attributionSource,
            Uri uri, String mimeTypeFilter) {
        return null;
    }

    @Override
    public AssetFileDescriptor openTypedAssetFile(AttributionSource attributionSource,
            Uri uri, String mimeTypeFilter, Bundle opts,
            ICancellationSignal signal) throws FileNotFoundException {
        throw new FileNotFoundException("EmptyMediaStoreProvider is read-only (no accessible media)");
    }

    @Override
    public ICancellationSignal createCancellationSignal() {
        return null;
    }

    @Override
    public Uri canonicalize(AttributionSource attributionSource, Uri uri) {
        return null;
    }

    @Override
    public void canonicalizeAsync(AttributionSource attributionSource, Uri uri, RemoteCallback callback) {
        if (callback != null) {
            callback.sendResult(null);
        }
    }

    @Override
    public Uri uncanonicalize(AttributionSource attributionSource, Uri uri) {
        return null;
    }

    @Override
    public void uncanonicalizeAsync(AttributionSource attributionSource, Uri uri, RemoteCallback callback) {
        if (callback != null) {
            callback.sendResult(null);
        }
    }

    @Override
    public boolean refresh(AttributionSource attributionSource, Uri uri,
            Bundle extras, ICancellationSignal cancellationSignal) {
        return false;
    }

    @Override
    public int checkUriPermission(AttributionSource attributionSource,
            Uri uri, int uid, int modeFlags) {
        return PackageManager.PERMISSION_DENIED;
    }

    @Override
    public String getProviderName() {
        return AUTHORITY;
    }
}
