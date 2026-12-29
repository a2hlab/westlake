/*
 * PermissionManagerAdapter.java
 *
 * In-process adapter for the Android "permissionmgr" system service
 * (android.permission.IPermissionManager).  Routed by OHServiceManager so
 * ActivityThread.getPermissionManager() (ActivityThread.java:2581-2587) gets
 * a non-null binder instead of NPE-ing every caller.
 *
 * Driving defect (report PI-25, 2026-08-19): Toutiao's plugin framework calls
 * the public API PackageManager.getPackageArchiveInfo() to parse plugin APKs;
 * PackageParser.parseBaseApkCommon (PackageParser.java:2436-2444) fetches the
 * platform split-permission table via getPermissionManager()
 * .getSplitPermissions() and only catches RemoteException — a null manager
 * NPEs the whole parse, every plugin install fails, and the detail page
 * (hosted by the pugc plugin) degrades to an empty "no content" state.
 *
 * Phase PM-P1 scope (see doc/design/sub-service/
 * PermissionManager_Adapter_design_v2.html):
 *   - getSplitPermissions(): BRIDGED-real.  Parses the <split-permission>
 *     entries of /system/android/etc/permissions/platform.xml — the same
 *     authoritative data file AOSP's SystemConfig reads
 *     (SystemConfig.java:847 / readSplitPermission :1712-1752) — with
 *     structurally identical semantics.  Cached after first parse.
 *   - Every other method: honest degradation (null / false / 0 / no-op /
 *     empty) matching the AOSP "capability absent" semantics, never a crash.
 *
 * Class shape: extends Binder + implements IPermissionManager, NOT
 * "extends IPermissionManager.Stub".  IPermissionManager.aidl:82 carries an
 * @EnforcePermission annotation, and the AIDL-generated Stub default ctor
 * (verified by disassembling the framework-minus-apex class on the build
 * host) runs PermissionEnforcer.fromContext(ActivityThread
 * .currentActivityThread().getSystemContext()) — a server-side burden this
 * app-side adapter must not depend on.  attachInterface() makes
 * Stub.asInterface() resolve us via queryLocalInterface, so all in-process
 * callers invoke plain Java methods; onTransact is never exercised.
 */
package adapter.packagemanager;

import android.content.AttributionSourceState;
import android.content.pm.ParceledListSlice;
import android.content.pm.PermissionGroupInfo;
import android.content.pm.PermissionInfo;
import android.content.pm.permission.SplitPermissionInfoParcelable;
import android.os.Binder;
import android.os.Build;
import android.permission.IOnPermissionsChangeListener;
import android.permission.IPermissionManager;
import adapter.core.AdapterLog;
import android.util.Xml;

import org.xmlpull.v1.XmlPullParser;

import java.io.FileInputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class PermissionManagerAdapter extends Binder
        implements IPermissionManager {

    private static final String TAG = "OH_PermMgrAdapter";

    // Same file AOSP SystemConfig reads from /system/etc/permissions/; our
    // Android runtime root is /system/android (deployed from
    // framework/assets/etc/permissions/, label system_file:s0 — readable by
    // normal_hap unlike /system/etc's system_etc_file:s0).
    private static final String PLATFORM_XML =
            "/system/android/etc/permissions/platform.xml";

    private static volatile PermissionManagerAdapter sInstance;

    // Parsed once, then served from cache.  volatile: racing first callers
    // may both parse; both results are identical so last-write-wins is fine.
    private volatile List<SplitPermissionInfoParcelable> mSplitPermissions;

    public static PermissionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PermissionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PermissionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private PermissionManagerAdapter() {
        attachInterface(this, IPermissionManager.Stub.DESCRIPTOR);
        AdapterLog.i(TAG, "PermissionManagerAdapter created (Binder + implements, "
                + "route \"permissionmgr\")");
    }

    // ------------------------------------------------------------------
    // BRIDGED-real: split-permission platform policy table
    // ------------------------------------------------------------------

    /**
     * [BRIDGED] Real platform split-permission table, same data source and
     * parse semantics as SystemConfig.readSplitPermission
     * (SystemConfig.java:1712-1752).
     *
     * Hard safety rule (design ch4.4): PackageParser only catches
     * RemoteException around this call (PackageParser.java:2442-2444), so no
     * Throwable may escape here — any internal failure degrades to an empty
     * list, which matches AOSP's own RemoteException fallback (parse
     * continues, implicit permissions just aren't expanded).
     */
    /**
     * AOSP 17 adds includeDisabled (split permissions gated by a feature flag that
     * is off).  platform.xml entries carry no flag the adapter can evaluate, so
     * every parsed entry is treated as enabled and the answer is the same table
     * for both values (PARTIAL, R-030).
     */
    @Override
    public List<SplitPermissionInfoParcelable> getSplitPermissions(boolean includeDisabled) {
        List<SplitPermissionInfoParcelable> cached = mSplitPermissions;
        if (cached != null) {
            return cached;
        }
        List<SplitPermissionInfoParcelable> parsed;
        try {
            parsed = parsePlatformXmlSplitPermissions();
            AdapterLog.i(TAG, "[BRIDGED] getSplitPermissions: " + parsed.size()
                    + " entries from " + PLATFORM_XML);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getSplitPermissions: parse failed, serving EMPTY table"
                    + " (implicit-permission expansion disabled): " + t);
            parsed = Collections.emptyList();
        }
        mSplitPermissions = parsed;
        return parsed;
    }

    /**
     * Structural mirror of SystemConfig.readSplitPermission
     * (SystemConfig.java:1712-1752): <split-permission name=... [targetSdk=N]>
     * with nested <new-permission name=.../> children; targetSdk defaults to
     * CUR_DEVELOPMENT + 1; entries with a malformed targetSdk or no
     * new-permission children are skipped.
     */
    private static List<SplitPermissionInfoParcelable>
            parsePlatformXmlSplitPermissions() throws Exception {
        List<SplitPermissionInfoParcelable> out = new ArrayList<>();
        try (FileInputStream in = new FileInputStream(PLATFORM_XML)) {
            XmlPullParser parser = Xml.newPullParser();
            parser.setInput(in, null);
            int event;
            while ((event = parser.next()) != XmlPullParser.END_DOCUMENT) {
                if (event != XmlPullParser.START_TAG
                        || !"split-permission".equals(parser.getName())) {
                    continue;
                }
                String splitPerm = parser.getAttributeValue(null, "name");
                String targetSdkStr = parser.getAttributeValue(null, "targetSdk");
                int targetSdk = Build.VERSION_CODES.CUR_DEVELOPMENT + 1;
                boolean skip = (splitPerm == null);
                if (!skip && targetSdkStr != null && !targetSdkStr.isEmpty()) {
                    try {
                        targetSdk = Integer.parseInt(targetSdkStr);
                    } catch (NumberFormatException e) {
                        AdapterLog.w(TAG, "split-permission targetSdk not an integer at "
                                + parser.getPositionDescription());
                        skip = true;
                    }
                }
                final int depth = parser.getDepth();
                List<String> newPerms = new ArrayList<>();
                while (true) {
                    int ev = parser.next();
                    if (ev == XmlPullParser.END_DOCUMENT
                            || (ev == XmlPullParser.END_TAG
                                && parser.getDepth() <= depth)) {
                        break;
                    }
                    if (ev == XmlPullParser.START_TAG
                            && "new-permission".equals(parser.getName())) {
                        String newName = parser.getAttributeValue(null, "name");
                        if (newName != null && !newName.isEmpty()) {
                            newPerms.add(newName);
                        }
                    }
                }
                if (!skip && !newPerms.isEmpty()) {
                    // AOSP 17 ctor adds (featureFlag, featureFlagNegated): no flag.
                    out.add(new SplitPermissionInfoParcelable(
                            splitPerm, newPerms, targetSdk, null, false));
                }
            }
        }
        return out;
    }

    // ------------------------------------------------------------------
    // HONEST degradation surface (design ch5 table).  Values chosen per the
    // AOSP "no such permission / capability absent" semantics; none may
    // throw.  Rate-unlimited Log.d is acceptable: these are cold paths.
    // ------------------------------------------------------------------

    private static void logHonest(String method) {
        AdapterLog.d(TAG, "[HONEST] " + method);
    }

    @Override
    public ParceledListSlice getAllPermissionGroups(int flags) {
        logHonest("getAllPermissionGroups");
        return new ParceledListSlice<>(Collections.<PermissionGroupInfo>emptyList());
    }

    @Override
    public PermissionGroupInfo getPermissionGroupInfo(String groupName, int flags) {
        if (groupName != null && !groupName.isEmpty()) {
            try {
                PermissionGroupInfo platform =
                        PlatformPermissionGroups.permissionGroupInfo(groupName, flags);
                if (platform != null) {
                    return platform;
                }
            } catch (RuntimeException | LinkageError groupUnavailable) {
                AdapterLog.w(TAG, "getPermissionGroupInfo(" + groupName
                        + ") platform lookup failed: " + groupUnavailable);
            }
        }
        logHonest("getPermissionGroupInfo " + groupName);
        return null;  // AOSP semantics: unknown group -> null
    }

    @Override
    public PermissionInfo getPermissionInfo(String permissionName,
            String packageName, int flags) {
        if (adapter.core.GmsD2Feature.enabled()
                && permissionName != null && !permissionName.isEmpty()) {
            try {
                PermissionInfo platform = PlatformPackage.permissionInfo(permissionName, flags);
                if (platform != null) {
                    return platform;
                }
            } catch (RuntimeException | LinkageError unavailable) {
                AdapterLog.w(TAG, "getPermissionInfo(" + permissionName
                        + ") platform lookup failed: " + unavailable);
            }
        }
        logHonest("getPermissionInfo " + permissionName);
        return null;  // AOSP semantics: unknown permission -> null (PM-P2 real)
    }

    @Override
    public ParceledListSlice queryPermissionsByGroup(String groupName, int flags) {
        logHonest("queryPermissionsByGroup " + groupName);
        return null;  // AOSP semantics: unknown group -> null list
    }

    @Override
    public boolean addPermission(PermissionInfo permissionInfo, boolean async) {
        logHonest("addPermission");
        return false;  // dynamic permission trees unsupported
    }

    @Override
    public void removePermission(String permissionName) {
        logHonest("removePermission " + permissionName);
    }

    @Override
    public int getPermissionFlags(String packageName, String permissionName,
            String persistentDeviceId, int userId) {
        logHonest("getPermissionFlags " + permissionName);
        return 0;
    }

    @Override
    public void updatePermissionFlags(String packageName, String permissionName,
            int flagMask, int flagValues, boolean checkAdjustPolicyFlagPermission,
            String persistentDeviceId, int userId) {
        logHonest("updatePermissionFlags " + permissionName);
    }

    @Override
    public void updatePermissionFlagsForAllApps(int flagMask, int flagValues,
            int userId) {
        logHonest("updatePermissionFlagsForAllApps");
    }

    @Override
    public void addOnPermissionsChangeListener(
            IOnPermissionsChangeListener listener) {
        // Accepted but never fired: permission state never changes through
        // this adapter in PM-P1 (change events arrive with the PM-P3
        // AccessToken/PrivacyKit backend).
        logHonest("addOnPermissionsChangeListener");
    }

    @Override
    public void removeOnPermissionsChangeListener(
            IOnPermissionsChangeListener listener) {
        logHonest("removeOnPermissionsChangeListener");
    }

    @Override
    public List<String> getAllowlistedRestrictedPermissions(String packageName,
            int flags, int userId) {
        logHonest("getAllowlistedRestrictedPermissions " + packageName);
        return new ArrayList<>();
    }

    @Override
    public boolean addAllowlistedRestrictedPermission(String packageName,
            String permissionName, int flags, int userId) {
        logHonest("addAllowlistedRestrictedPermission");
        return false;
    }

    @Override
    public boolean removeAllowlistedRestrictedPermission(String packageName,
            String permissionName, int flags, int userId) {
        logHonest("removeAllowlistedRestrictedPermission");
        return false;
    }

    @Override
    public void grantRuntimePermission(String packageName, String permissionName,
            String persistentDeviceId, int userId) {
        logHonest("grantRuntimePermission " + permissionName + " (PM-P3)");
    }

    @Override
    public void revokeRuntimePermission(String packageName, String permissionName,
            String persistentDeviceId, int userId, String reason) {
        logHonest("revokeRuntimePermission " + permissionName + " (PM-P3)");
    }

    @Override
    public void revokePostNotificationPermissionWithoutKillForTest(
            String packageName, int userId) {
        logHonest("revokePostNotificationPermissionWithoutKillForTest");
    }

    @Override
    public boolean shouldShowRequestPermissionRationale(String packageName,
            String permissionName, int deviceId, int userId) {
        logHonest("shouldShowRequestPermissionRationale " + permissionName);
        return false;
    }

    @Override
    public boolean isPermissionRevokedByPolicy(String packageName,
            String permissionName, int deviceId, int userId) {
        logHonest("isPermissionRevokedByPolicy " + permissionName);
        return false;
    }

    @Override
    public void startOneTimePermissionSession(String packageName, int deviceId, int userId,
            long timeout, long revokeAfterKilledDelay) {
        logHonest("startOneTimePermissionSession");
    }

    @Override
    public void stopOneTimePermissionSession(String packageName, int userId) {
        // @EnforcePermission in the AIDL; enforcement is a Stub/onTransact
        // concern and this adapter is only reached via in-process calls.
        logHonest("stopOneTimePermissionSession");
    }

    @Override
    public List<String> getAutoRevokeExemptionRequestedPackages(int userId) {
        logHonest("getAutoRevokeExemptionRequestedPackages");
        return new ArrayList<>();
    }

    @Override
    public List<String> getAutoRevokeExemptionGrantedPackages(int userId) {
        logHonest("getAutoRevokeExemptionGrantedPackages");
        return new ArrayList<>();
    }

    @Override
    public boolean setAutoRevokeExempted(String packageName, boolean exempted,
            int userId) {
        logHonest("setAutoRevokeExempted " + packageName);
        return false;
    }

    @Override
    public boolean isAutoRevokeExempted(String packageName, int userId) {
        logHonest("isAutoRevokeExempted " + packageName);
        return false;
    }

    // ------------------------------------------------------------------
    // Attribution-source registry (AOSP 17, R-030).  PermissionManager
    // .registerAttributionSource calls source.withToken(<returned token>), so
    // the token must be real.  The registry is in-process, exactly the scope a
    // single app's attribution chain needs here.
    // ------------------------------------------------------------------
    private final java.util.concurrent.ConcurrentHashMap<android.os.IBinder, AttributionSourceState>
            mAttributionSources = new java.util.concurrent.ConcurrentHashMap<>();

    /** [BRIDGED] registerAttributionSource - mint a token and record the source. */
    @Override
    public android.os.IBinder registerAttributionSource(AttributionSourceState source) {
        android.os.IBinder token = new Binder();
        if (source != null) mAttributionSources.put(token, source);
        return token;
    }

    /** [BRIDGED] isRegisteredAttributionSource - the source's token was minted
     *  here and still names the same uid / package. */
    @Override
    public boolean isRegisteredAttributionSource(AttributionSourceState source) {
        if (source == null || source.token == null) return false;
        AttributionSourceState reg = mAttributionSources.get(source.token);
        return reg != null && reg.uid == source.uid
                && java.util.Objects.equals(reg.packageName, source.packageName);
    }

    /** [BRIDGED] getRegisteredAttributionSourceCount - entries recorded for uid. */
    @Override
    public int getRegisteredAttributionSourceCount(int uid) {
        int n = 0;
        for (AttributionSourceState s : mAttributionSources.values()) {
            if (s.uid == uid) n++;
        }
        return n;
    }

    // ------------------------------------------------------------------
    // AOSP 17 permission checks moved onto IPermissionManager (R-030)
    // ------------------------------------------------------------------

    /**
     * [BRIDGED] checkPermission(package, permission) - the PackageManager
     * .checkPermission path (PermissionManager.checkPackageNamePermissionUncached).
     * Same OH AccessTokenKit check as PackageManagerAdapter.checkPermission; only
     * the default device exists, so persistentDeviceId does not change it.
     */
    @Override
    public int checkPermission(String packageName, String permissionName,
            String persistentDeviceId, int userId) throws android.os.RemoteException {
        return PackageManagerAdapter.getInstance().checkPermission(permissionName, packageName, userId);
    }

    /**
     * [BRIDGED] checkUidPermission - ActivityManager.checkComponentPermission.
     * Routed to ActivityManagerAdapter.checkPermission (OH accesstoken by uid);
     * PackageManagerAdapter.checkUidPermission (IPackageManager) delegates here, as AOSP's does.
     */
    @Override
    public int checkUidPermission(int uid, String permissionName, int deviceId)
            throws android.os.RemoteException {
        // PermissionManagerService.checkUidPermission: a null name is DENIED, not an exception.
        if (permissionName == null) {
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        return adapter.activity.ActivityManagerAdapter.getInstance()
                .checkPermission(permissionName, -1, uid);
    }

    /**
     * [PARTIAL] getPermissionRequestState - Activity.requestPermissions asks it
     * for every permission first (flag permission_request_short_circuit_enabled
     * is ENABLED in cp2a).  GRANTED when the OH check grants it; REQUESTABLE when
     * the package declares it; otherwise UNREQUESTABLE.  OH's "fixed by user /
     * policy" state is not read, so a declared but user-fixed permission still
     * reads REQUESTABLE (the request then reaches OH, which answers it).
     */
    @Override
    public int getPermissionRequestState(String packageName, String permissionName,
            int deviceId) throws android.os.RemoteException {
        int userId = android.os.UserHandle.myUserId();
        if (checkPermission(packageName, permissionName, null, userId)
                == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            return android.content.Context.PERMISSION_REQUEST_STATE_GRANTED;
        }
        return declaresPermission(packageName, permissionName, userId)
                ? android.content.Context.PERMISSION_REQUEST_STATE_REQUESTABLE
                : android.content.Context.PERMISSION_REQUEST_STATE_UNREQUESTABLE;
    }

    /**
     * [PARTIAL] getAllPermissionStates (public API) - every permission the
     * package declares, with its OH grant state; permission flags are not
     * available from OH and are reported as 0.
     */
    @Override
    public java.util.Map<String, android.permission.PermissionManager.PermissionState>
            getAllPermissionStates(String packageName, String persistentDeviceId, int userId)
            throws android.os.RemoteException {
        java.util.Map<String, android.permission.PermissionManager.PermissionState> out =
                new java.util.HashMap<>();
        android.content.pm.PackageInfo pi = PackageManagerAdapter.getInstance().getPackageInfo(
                packageName, android.content.pm.PackageManager.GET_PERMISSIONS, userId);
        if (pi == null || pi.requestedPermissions == null) return out;
        for (String p : pi.requestedPermissions) {
            boolean granted = checkPermission(packageName, p, persistentDeviceId, userId)
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
            out.put(p, new android.permission.PermissionManager.PermissionState(granted, 0));
        }
        AdapterLog.partial(TAG, "getAllPermissionStates " + packageName + " -> " + out.size()
                + " permissions (flags not available from OH -> 0)");
        return out;
    }

    private static boolean declaresPermission(String packageName, String permissionName,
            int userId) {
        try {
            android.content.pm.PackageInfo pi = PackageManagerAdapter.getInstance().getPackageInfo(
                    packageName, android.content.pm.PackageManager.GET_PERMISSIONS, userId);
            if (pi == null || pi.requestedPermissions == null) return false;
            for (String p : pi.requestedPermissions) {
                if (p.equals(permissionName)) return true;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "declaresPermission " + permissionName + ": " + t);
        }
        return false;
    }

    @Override
    public android.os.IBinder asBinder() {
        return this;
    }
}
