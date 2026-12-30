/*
 * PlatformCompatAdapter.java
 *
 * Routes Context.PLATFORM_COMPAT_SERVICE ("platform_compat") -> IPlatformCompat.
 *
 * Eliminates high-frequency `getService("platform_compat") -> null` failures
 * and `RuntimeException("Could not get PlatformCompatService instance!")` in
 * android.app.compat.ChangeIdStateCache on every app startup.
 */
package adapter.compat;

import android.app.ActivityThread;
import android.compat.Compatibility;
import android.content.pm.ApplicationInfo;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;

import com.android.internal.compat.CompatibilityChangeConfig;
import com.android.internal.compat.CompatibilityChangeInfo;
import com.android.internal.compat.CompatibilityOverrideConfig;
import com.android.internal.compat.CompatibilityOverridesByPackageConfig;
import com.android.internal.compat.CompatibilityOverridesToRemoveByPackageConfig;
import com.android.internal.compat.CompatibilityOverridesToRemoveConfig;
import com.android.internal.compat.IOverrideValidator;
import com.android.internal.compat.IPlatformCompat;

import adapter.core.AdapterLog;

import java.util.Collections;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class PlatformCompatAdapter
        extends IPlatformCompat.Stub
        implements IPlatformCompat {

    private static final String TAG = "OH_PlatformCompat";

    private static volatile PlatformCompatAdapter sInstance;

    public static PlatformCompatAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PlatformCompatAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PlatformCompatAdapter();
                }
            }
        }
        return sInstance;
    }

    private final PlatformCompatLogic mLogic = new PlatformCompatLogic(new PlatformCompatLogic.Host() {
        @Override
        public int myUid() {
            return Process.myUid();
        }

        @Override
        public int myUserId() {
            return UserHandle.myUserId();
        }

        @Override
        public String ownPackageName() {
            return ActivityThread.currentPackageName();
        }

        @Override
        public boolean isChangeEnabledLocal(long changeId) {
            return Compatibility.isChangeEnabled(changeId);
        }

        @Override
        public SecurityException systemOnly(String method) {
            return AdapterLog.systemOnly(TAG, method);
        }
    });

    private PlatformCompatAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"platform_compat\"; AOSP 17 local Compatibility baseline)");
    }

    @Override
    public void reportChange(long changeId, ApplicationInfo appInfo) throws RemoteException {
        if (appInfo == null) {
            throw new IllegalArgumentException("reportChange: appInfo must not be null");
        }
        mLogic.reportChange(changeId, appInfo.packageName, appInfo.uid);
    }

    @Override
    public void reportChangeByPackageName(long changeId, String packageName, int userId)
            throws RemoteException {
        mLogic.reportChangeByPackageName(changeId, packageName, userId);
    }

    @Override
    public void reportChangeByUid(long changeId, int uid) throws RemoteException {
        mLogic.reportChangeByUid(changeId, uid);
    }

    @Override
    public boolean isChangeEnabled(long changeId, ApplicationInfo appInfo) throws RemoteException {
        if (appInfo == null) {
            throw new IllegalArgumentException("isChangeEnabled: appInfo must not be null");
        }
        return mLogic.isChangeEnabled(changeId, appInfo.packageName, appInfo.uid);
    }

    @Override
    public boolean isChangeEnabledByPackageName(long changeId, String packageName, int userId)
            throws RemoteException {
        return mLogic.isChangeEnabledByPackageName(changeId, packageName, userId);
    }

    @Override
    public boolean isChangeEnabledByUid(long changeId, int uid) throws RemoteException {
        return mLogic.isChangeEnabledByUid(changeId, uid);
    }

    @Override
    public CompatibilityChangeConfig getAppConfig(ApplicationInfo appInfo) throws RemoteException {
        if (appInfo == null) {
            throw new IllegalArgumentException("getAppConfig: appInfo must not be null");
        }
        mLogic.enforceAppConfigAccess(appInfo.packageName, appInfo.uid);
        return new CompatibilityChangeConfig(
                new Compatibility.ChangeConfig(Collections.emptySet(), Collections.emptySet()));
    }

    @Override
    public CompatibilityChangeInfo[] listAllChanges() throws RemoteException {
        return new CompatibilityChangeInfo[0];
    }

    @Override
    public CompatibilityChangeInfo[] listUIChanges() throws RemoteException {
        return new CompatibilityChangeInfo[0];
    }

    @Override
    public IOverrideValidator getOverrideValidator() throws RemoteException {
        return null;
    }

    @Override
    public boolean isLogChangeChecksToStatsd() throws RemoteException {
        return mLogic.isLogChangeChecksToStatsd();
    }

    // ------------------------------------------------------------------ Privileged mutators (fail-closed)

    @Override
    public void setOverrides(CompatibilityChangeConfig overrides, String packageName)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("setOverrides");
    }

    @Override
    public void setOverridesForTest(CompatibilityChangeConfig overrides, String packageName)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("setOverridesForTest");
    }

    @Override
    public void putAllOverridesOnReleaseBuilds(
            CompatibilityOverridesByPackageConfig overridesByPackage) throws RemoteException {
        mLogic.rejectPrivilegedMutator("putAllOverridesOnReleaseBuilds");
    }

    @Override
    public void putOverridesOnReleaseBuilds(
            CompatibilityOverrideConfig overrides, String packageName) throws RemoteException {
        mLogic.rejectPrivilegedMutator("putOverridesOnReleaseBuilds");
    }

    @Override
    public int enableTargetSdkChanges(String packageName, int targetSdkVersion)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("enableTargetSdkChanges");
        return 0;
    }

    @Override
    public int disableTargetSdkChanges(String packageName, int targetSdkVersion)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("disableTargetSdkChanges");
        return 0;
    }

    @Override
    public void clearOverrides(String packageName) throws RemoteException {
        mLogic.rejectPrivilegedMutator("clearOverrides");
    }

    @Override
    public void clearOverridesForTest(String packageName) throws RemoteException {
        mLogic.rejectPrivilegedMutator("clearOverridesForTest");
    }

    @Override
    public boolean clearOverride(long changeId, String packageName) throws RemoteException {
        mLogic.rejectPrivilegedMutator("clearOverride");
        return false;
    }

    @Override
    public boolean clearOverrideForTest(long changeId, String packageName) throws RemoteException {
        mLogic.rejectPrivilegedMutator("clearOverrideForTest");
        return false;
    }

    @Override
    public void removeAllOverridesOnReleaseBuilds(
            CompatibilityOverridesToRemoveByPackageConfig overridesToRemoveByPackage)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("removeAllOverridesOnReleaseBuilds");
    }

    @Override
    public void removeOverridesOnReleaseBuilds(
            CompatibilityOverridesToRemoveConfig overridesToRemove, String packageName)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("removeOverridesOnReleaseBuilds");
    }

    @Override
    public void setLogChangeChecksToStatsd(boolean enable) throws RemoteException {
        mLogic.rejectPrivilegedMutator("setLogChangeChecksToStatsd");
    }
}
