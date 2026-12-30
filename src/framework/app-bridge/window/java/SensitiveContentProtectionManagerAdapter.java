/*
 * SensitiveContentProtectionManagerAdapter.java
 *
 * Routes Context.SENSITIVE_CONTENT_PROTECTION_SERVICE
 * ("sensitive_content_protection_service") -> ISensitiveContentProtectionManager.
 *
 * Without this route, every Android 17 ViewRootImpl emits
 * `E ViewRootImpl: SensitiveContentProtectionService shouldn't be null` and
 * `W OHServiceManager: getService("sensitive_content_protection_service") -> null`.
 *
 * Enforces non-null windowToken and fail-closed caller package verification via
 * SensitiveContentProtectionLogic, tracking protected window tokens honestly in-process.
 */
package adapter.window;

import android.app.ActivityThread;
import android.os.IBinder;
import android.os.RemoteException;
import android.view.ISensitiveContentProtectionManager;

import adapter.core.AdapterLog;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class SensitiveContentProtectionManagerAdapter
        extends ISensitiveContentProtectionManager.Stub
        implements ISensitiveContentProtectionManager {

    private static final String TAG = "OH_SensitiveContent";

    private static volatile SensitiveContentProtectionManagerAdapter sInstance;

    public static SensitiveContentProtectionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (SensitiveContentProtectionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new SensitiveContentProtectionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final SensitiveContentProtectionLogic mLogic =
            new SensitiveContentProtectionLogic(new AndroidHost());

    private SensitiveContentProtectionManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"sensitive_content_protection_service\")");
    }

    @Override
    public void setSensitiveContentProtection(IBinder windowToken, String packageName,
            boolean isProtected) throws RemoteException {
        mLogic.setSensitiveContentProtection(windowToken, packageName, isProtected);
    }

    private static final class AndroidHost implements SensitiveContentProtectionLogic.Host {
        @Override
        public String callingPackageName() {
            return ActivityThread.currentPackageName();
        }

        @Override
        public SecurityException systemOnly(String method) {
            return AdapterLog.systemOnly(TAG, method);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.partial(TAG, message);
        }
    }
}
