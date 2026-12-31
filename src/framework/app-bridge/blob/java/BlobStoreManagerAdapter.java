/*
 * BlobStoreManagerAdapter.java
 *
 * Route B in-process adapter for Context.BLOB_STORE_SERVICE ("blob_store").
 * Serves an honest no-shared-blob-daemon baseline to ordinary apps: own-package
 * read queries return 0L / empty / null, waitForIdle resolves its callback
 * immediately without hanging, and privileged cross-user/admin operations fail closed.
 */
package adapter.blob;

import android.app.ActivityThread;
import android.app.blob.BlobHandle;
import android.app.blob.BlobInfo;
import android.app.blob.IBlobStoreManager;
import android.app.blob.IBlobStoreSession;
import android.app.blob.LeaseInfo;
import android.os.ParcelFileDescriptor;
import android.os.RemoteCallback;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class BlobStoreManagerAdapter extends IBlobStoreManager.Stub {
    private static final String TAG = "OH_BlobStore";
    private static final BlobStoreManagerAdapter INSTANCE = new BlobStoreManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private BlobStoreManagerAdapter() {}

    public static BlobStoreManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "blob_store: honest empty baseline (no cross-app BlobStoreManagerService daemon)");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("BlobStoreManager." + method + " requires system privilege");
    }

    @Override
    public long createSession(BlobHandle blobHandle, String packageName) throws RemoteException {
        BlobStoreLogic.checkNonNull(blobHandle, "blobHandle");
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        throw new IllegalStateException("BlobStore sessions unsupported on OHOS");
    }

    @Override
    public IBlobStoreSession openSession(long sessionId, String packageName)
            throws RemoteException {
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        throw new IllegalStateException("BlobStore session not found: " + sessionId);
    }

    @Override
    public ParcelFileDescriptor openBlob(BlobHandle blobHandle, String packageName)
            throws RemoteException {
        BlobStoreLogic.checkNonNull(blobHandle, "blobHandle");
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return null;
    }

    @Override
    public void abandonSession(long sessionId, String packageName) throws RemoteException {
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public void acquireLease(
            BlobHandle blobHandle,
            int descriptionResId,
            CharSequence description,
            long leaseExpiryTimeMillis,
            String packageName) throws RemoteException {
        BlobStoreLogic.checkNonNull(blobHandle, "blobHandle");
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        throw new IllegalStateException("BlobStore lease unsupported on OHOS");
    }

    @Override
    public void releaseLease(BlobHandle blobHandle, String packageName) throws RemoteException {
        BlobStoreLogic.checkNonNull(blobHandle, "blobHandle");
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public void releaseAllLeases(String packageName) throws RemoteException {
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public long getRemainingLeaseQuotaBytes(String packageName) throws RemoteException {
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return BlobStoreLogic.getRemainingLeaseQuotaBytes();
    }

    @Override
    public void waitForIdle(RemoteCallback remoteCallback) throws RemoteException {
        BlobStoreLogic.checkNonNull(remoteCallback, "remoteCallback");
        logDeferredOnce();
        remoteCallback.sendResult(null);
    }

    @Override
    public List<BlobInfo> queryBlobsForUser(int userId) throws RemoteException {
        throw denySystemOnly("queryBlobsForUser");
    }

    @Override
    public void deleteBlob(long blobId) throws RemoteException {
        throw denySystemOnly("deleteBlob");
    }

    @Override
    public List<BlobHandle> getLeasedBlobs(String packageName) throws RemoteException {
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public LeaseInfo getLeaseInfo(BlobHandle blobHandle, String packageName)
            throws RemoteException {
        BlobStoreLogic.checkNonNull(blobHandle, "blobHandle");
        BlobStoreLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return null;
    }
}
