/*
 * WifiManagerAdapter -- the Android "wifi" binder service in the app process (R-ADP-074 A-1).
 *
 * The real framework-wifi (BCP since A-1 part 1) registers WIFI_SERVICE in WifiFrameworkInitializer
 * (:49-60): new WifiManager(context, IWifiManager.Stub.asInterface(binder)) with the binder from
 * getServiceOrThrow("wifi").  Unrouted, getSystemService(WIFI_SERVICE) was null (Disney HK, JOOX,
 * ofcaspeedtest, PayPal; doc/design/sub-service/wifi_adapter_design_v3.html chapter 2).  This class is
 * that binder: it overrides every method of AOSP 17 IWifiManager.aidl and answers as AOSP 17
 * WifiServiceImpl answers an ordinary app while ActiveModeWarden.getWifiState() == WIFI_STATE_DISABLED
 * on a device with no Wi-Fi chip (design v3 4.2).  WifiLogic holds the checks and the state (locks,
 * registrations); see its header for the device model.
 *
 * Each override's comment is its row of tool/tests/wifi_methods.tsv: the WifiServiceImpl declaration
 * line, the check WifiServiceImpl performs first, the A-1 answer and the status -- A-1 (AOSP's answer
 * for the modelled state) or A-2 (not fully determined; logged once as [PARTIAL], design v3 4.5).
 * The signatures are generated mechanically from IWifiManager.aidl.  framework-wifi is jarjar'd
 * (packages/modules/Wifi/framework/jarjar-rules.txt: com.android.modules.utils.** ->
 * com.android.wifi.x.@0), so the AIDL's ParceledListSlice is com.android.wifi.x.com.android.modules.
 * utils.ParceledListSlice in the Stub this class extends.
 *
 * No connection, SSID, BSSID or MAC is ever invented or read from hardware: getConnectionInfo answers
 * AOSP's default WifiInfo (unknown SSID, null BSSID, 02:00:00:00:00:00, networkId -1),
 * getFactoryMacAddresses an empty array, getDhcpInfo a zero DhcpInfo.
 *
 * In-process hosting: WifiManager's asInterface returns this Stub itself, so calls are direct method
 * calls.  Two-way methods throw exactly what the remote service's exceptions would rethrow in the app;
 * for the 4 oneway methods a RuntimeException is logged and dropped as Binder.execTransactInternal does
 * for FLAG_ONEWAY (Binder.java:1378-1384).  Same Binder.getCallingUid caveat as DeviceIdentifiersPolicy-
 * Adapter (#137): inside the app's own incoming binder transaction the caller is the remote uid.
 */
package adapter.wifi;

import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.content.AttributionSource;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.net.DhcpInfo;
import android.net.DhcpOption;
import android.net.Network;
import android.net.TetheringManager;
import android.net.wifi.BlockingOption;
import android.net.wifi.CoexUnsafeChannel;
import android.net.wifi.IActionListener;
import android.net.wifi.IBooleanListener;
import android.net.wifi.IByteArrayListener;
import android.net.wifi.ICoexCallback;
import android.net.wifi.IDppCallback;
import android.net.wifi.IIntegerListener;
import android.net.wifi.IInterfaceCreationInfoCallback;
import android.net.wifi.ILastCallerListener;
import android.net.wifi.IListListener;
import android.net.wifi.ILocalOnlyConnectionStatusListener;
import android.net.wifi.ILocalOnlyDisconnectionStatusListener;
import android.net.wifi.ILocalOnlyHotspotCallback;
import android.net.wifi.IMacAddressListListener;
import android.net.wifi.IMapListener;
import android.net.wifi.INetworkRequestMatchCallback;
import android.net.wifi.IOnWifiActivityEnergyInfoListener;
import android.net.wifi.IOnWifiDriverCountryCodeChangedListener;
import android.net.wifi.IOnWifiUsabilityStatsListener;
import android.net.wifi.IPnoScanResultsCallback;
import android.net.wifi.IPrivilegedConfiguredNetworksListener;
import android.net.wifi.IRestrictAutoJoinToSubIdCallback;
import android.net.wifi.IScanResultsCallback;
import android.net.wifi.ISoftApCallback;
import android.net.wifi.IStringListener;
import android.net.wifi.ISubsystemRestartCallback;
import android.net.wifi.ISuggestionConnectionStatusListener;
import android.net.wifi.ISuggestionUserApprovalStatusListener;
import android.net.wifi.ITrafficStateCallback;
import android.net.wifi.ITwtCallback;
import android.net.wifi.ITwtCapabilitiesListener;
import android.net.wifi.ITwtStatsListener;
import android.net.wifi.IWifiBandsListener;
import android.net.wifi.IWifiConnectedNetworkScorer;
import android.net.wifi.IWifiLowLatencyLockListener;
import android.net.wifi.IWifiManager;
import android.net.wifi.IWifiNetworkSelectionConfigListener;
import android.net.wifi.IWifiNetworkStateChangedListener;
import android.net.wifi.IWifiStateChangedListener;
import android.net.wifi.IWifiVerboseLoggingStatusChangedListener;
import android.net.wifi.MscsParams;
import android.net.wifi.QosPolicyParams;
import android.net.wifi.ScanResult;
import android.net.wifi.SoftApConfiguration;
import android.net.wifi.WifiAvailableChannel;
import android.net.wifi.WifiConfiguration;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.net.wifi.WifiNetworkSelectionConfig;
import android.net.wifi.WifiNetworkSuggestion;
import android.net.wifi.WifiScanner;
import android.net.wifi.WifiSsid;
import android.net.wifi.hotspot2.IProvisioningCallback;
import android.net.wifi.hotspot2.OsuProvider;
import android.net.wifi.hotspot2.PasspointConfiguration;
import android.net.wifi.twt.TwtRequest;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;
import android.os.WorkSource;

import com.android.wifi.x.com.android.modules.utils.ParceledListSlice;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public final class WifiManagerAdapter extends IWifiManager.Stub {

    private static final String TAG = "OH_Wifi";

    /** WifiManager.LocalOnlyHotspotCallback.ERROR_GENERIC (WifiManager.java:7624). */
    private static final int LOHS_ERROR_GENERIC = 2;

    private static volatile WifiManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static WifiManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (WifiManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new WifiManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final WifiLogic mLogic = new WifiLogic(new AndroidHost());

    private WifiManagerAdapter() {
        AdapterLog.i(TAG, "created (route \"wifi\"; AOSP WifiServiceImpl answers for an ordinary app, "
                + "Wi-Fi DISABLED, no chip)");
    }

    /** Binder.execTransactInternal for a FLAG_ONEWAY call: the exception is logged, not returned. */
    private static void onewayFailed(String method, RuntimeException e) {
        AdapterLog.w(TAG, "Caught a RuntimeException from the binder stub implementation. (oneway "
                + method + ") " + e);
    }

    /** WifiPermissionsUtil.enforceNearbyDevicesPermission on the EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE parcelable. */
    private void enforceNearby(AttributionSource as, boolean checkForLocation) {
        mLogic.enforceNearbyDevicesPermission(as != null, as != null && as.checkCallingUid(),
                as == null ? -1 : as.getUid(), as == null ? null : as.getPackageName(), String.valueOf(as),
                checkForLocation);
    }

    /** WifiServiceImpl.isValidBandForGetUsableChannels (:8410-8424). */
    private static boolean isValidBandForGetUsableChannels(int band) {
        switch (band) {
            case WifiScanner.WIFI_BAND_UNSPECIFIED:
            case WifiScanner.WIFI_BAND_24_GHZ:
            case WifiScanner.WIFI_BAND_5_GHZ_WITH_DFS:
            case WifiScanner.WIFI_BAND_BOTH_WITH_DFS:
            case WifiScanner.WIFI_BAND_6_GHZ:
            case WifiScanner.WIFI_BAND_24_5_WITH_DFS_6_GHZ:
            case WifiScanner.WIFI_BAND_60_GHZ:
            case WifiScanner.WIFI_BAND_24_5_WITH_DFS_6_60_GHZ:
                return true;
            default:
                return false;
        }
    }

    // ============================== IWifiManager (generated from the AIDL) ==============================

    /** :3822 enforceAccessPermission -> false [A-1] no chip ever reported a feature: ActiveModeWarden.mSupportedFeatureSet empty */
    @Override
    public boolean isFeatureSupported(int feature) {
        mLogic.enforceAccessPermission();
        return false;
    }

    /** :3835 IAE listener; enforceAccessPermission (oneway) -> listener.onWifiActivityEnergyInfo(null) [A-1] */
    @Override
    public void getWifiActivityEnergyInfoAsync(IOnWifiActivityEnergyInfoListener listener) {
        try {
            WifiLogic.checkArgument(listener != null, "listener should not be null");
            mLogic.enforceAccessPermission();
            // WIFI_FEATURE_LINK_LAYER_STATS is not supported (:3846-3852): answered inline with null
            try {
                listener.onWifiActivityEnergyInfo(null);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "getWifiActivityEnergyInfoAsync: remote exception -- " + e);
            }
        } catch (RuntimeException e) {
            onewayFailed("getWifiActivityEnergyInfoAsync", e);
        }
    }

    /** :4071 IAE null/invalid; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setNetworkSelectionConfig(WifiNetworkSelectionConfig nsConfig) {
        WifiLogic.checkArgument(nsConfig != null, "Config can not be null");
        WifiLogic.checkArgument(nsConfig.isValid(), "Config is invalid.");
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to set network selection config", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setNetworkSelectionConfig");
    }

    /** :4105 IAE listener; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void getNetworkSelectionConfig(IWifiNetworkSelectionConfigListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to get network selection config", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("getNetworkSelectionConfig");
    }

    /** :4153 NETWORK_SETTINGS|NETWORK_SETUP_WIZARD (uid) -> SecurityException [A-1] */
    @Override
    public void setThirdPartyAppEnablingWifiConfirmationDialogEnabled(boolean enable) {
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to enable warning dialog to display when third party apps start wifi", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("setThirdPartyAppEnablingWifiConfirmationDialogEnabled");
    }

    /** :4183 NETWORK_SETTINGS|NETWORK_SETUP_WIZARD (uid) -> SecurityException [A-1] */
    @Override
    public boolean isThirdPartyAppEnablingWifiConfirmationDialogEnabled() {
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to check if warning dialog is enabled when third party apps start wifi", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("isThirdPartyAppEnablingWifiConfirmationDialogEnabled");
        return false;
    }

    /** :4198 IAE arguments; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setScreenOnScanSchedule(int[] scanScheduleSeconds, int[] scanType) {
        WifiLogic.checkArgument(!((scanScheduleSeconds == null && scanType != null) || (scanScheduleSeconds != null && scanType == null)), "scanSchedule and scanType should be either both non-null or both null");
        WifiLogic.checkArgument(scanScheduleSeconds == null || scanScheduleSeconds.length >= 1, "scanSchedule should have length > 0, or be null");
        if (scanType != null) {
            WifiLogic.checkArgument(scanType.length >= 1, "scanType should have length > 0, or be null");
            for (int type : scanType) {
                WifiLogic.checkArgument(type >= 0 && type <= WifiScanner.SCAN_TYPE_MAX, "scanType=" + type + " is not a valid value");
            }
        }
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to set scan schedule", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setScreenOnScanSchedule");
    }

    /** :4269 IAE delay; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setOneShotScreenOnConnectivityScanDelayMillis(int delayMs) {
        WifiLogic.checkArgument(delayMs >= 0, "delayMs should not be negative");
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to set screen-on scan delay", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setOneShotScreenOnConnectivityScanDelayMillis");
    }

    /** :3898 enforceAccessPermission; checkPackage; enforceCanAccessScanResults unless callerNetworksOnly (DO/PO/privileged) -> empty list (no saved network) [A-1] */
    @Override
    public ParceledListSlice getConfiguredNetworks(String packageName, String featureId, boolean callerNetworksOnly) {
        mLogic.getConfiguredNetworks(packageName, featureId, callerNetworksOnly);
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :3978 READ_WIFI_CREDENTIAL; enforceAccessPermission -> SecurityException [A-1] */
    @Override
    public ParceledListSlice getPrivilegedConfiguredNetworks(String packageName, String featureId, Bundle extras) {
        mLogic.enforceReadCredentialPermission();
        mLogic.enforceAccessPermission();
        mLogic.privileged("getPrivilegedConfiguredNetworks");
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :4025 READ_WIFI_CREDENTIAL; enforceAccessPermission -> SecurityException (networkId < 0 -> null past it) [A-1] */
    @Override
    public WifiConfiguration getPrivilegedConnectedNetwork(String packageName, String featureId, Bundle extras) {
        mLogic.enforceReadCredentialPermission();
        mLogic.enforceAccessPermission();
        mLogic.privileged("getPrivilegedConnectedNetwork");
        return null;
    }

    /** :4324 checkPackage; NETWORK_SETTINGS|DO/PO|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void setSsidsAllowlist(String packageName, List<WifiSsid> ssids) {
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("WifiServiceUid {uid}: Permission denied", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("setSsidsAllowlist");
    }

    /** :4348 checkPackage; NETWORK_SETTINGS|DO/PO|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public ParceledListSlice getSsidsAllowlist(String packageName) {
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("WifiService Uid {uid}: Permission denied", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("getSsidsAllowlist");
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :4375 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public Map getMatchingOsuProviders(List<ScanResult> scanResult) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("getMatchingOsuProviders");
        return new HashMap<>();
    }

    /** :4399 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public Map getMatchingPasspointConfigsForOsuProviders(List<OsuProvider> osuProviders) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("getMatchingPasspointConfigsForOsuProviders");
        return new HashMap<>();
    }

    /** :4512 enforceChangePermission; checkPackage; BSSID allowlist; isTargetSdkLessThanQOrPrivileged -> -1 (Q+: exact; pre-Q: AOSP saves the network, not modelled) [A-2] appId SYSTEM_UID attribution branch (:4519) unreachable for app uids */
    @Override
    public int addOrUpdateNetwork(WifiConfiguration config, String packageName, Bundle extras) {
        if (mLogic.enforceChangePermission(packageName) != WifiLogic.MODE_ALLOWED) {
            return -1;
        }
        mLogic.checkPackage(packageName);
        if (!mLogic.isPrivilegedSystemOrAdmin(packageName) && config.getBssidAllowlistInternal() != null) {
            return -1;
        }
        if (!mLogic.isTargetSdkLessThanQOrPrivileged(packageName)) {
            return -1;
        }
        mLogic.a2("addOrUpdateNetwork", "pre-Q / privileged caller: AOSP saves the network and answers its id; nothing is saved here, answered -1");
        return -1;
    }

    /** :4484 checkPackage; privileged|DO/PO|system app -> SecurityException; system app: STATUS_ADD_WIFI_CONFIG_FAILURE (not modelled) [A-2] */
    @Override
    public WifiManager.AddNetworkResult addOrUpdateNetworkPrivileged(WifiConfiguration config, String packageName) {
        mLogic.checkPackage(packageName);
        if (!mLogic.isPrivilegedSystemOrAdmin(packageName)) {
            throw new SecurityException("Caller is not a device owner, profile owner, system app, or privileged app");
        }
        mLogic.a2("addOrUpdateNetworkPrivileged", "system / privileged caller: AOSP saves the network; nothing is saved here, answered STATUS_ADD_WIFI_CONFIG_FAILURE");
        return new WifiManager.AddNetworkResult(WifiManager.AddNetworkResult.STATUS_ADD_WIFI_CONFIG_FAILURE, -1);
    }

    /** :5472 enforceChangePermission; checkPackage; isTargetSdkLessThanROrPrivileged -> false (R+: exact; pre-R: AOSP installs the profile, not modelled) [A-2] */
    @Override
    public boolean addOrUpdatePasspointConfiguration(PasspointConfiguration config, String packageName) {
        if (mLogic.enforceChangePermission(packageName) != WifiLogic.MODE_ALLOWED) {
            return false;
        }
        mLogic.checkPackage(packageName);
        if (!mLogic.isTargetSdkLessThanROrPrivileged(packageName)) {
            return false;
        }
        mLogic.a2("addOrUpdatePasspointConfiguration", "pre-R / privileged caller: AOSP installs the Passpoint profile; not stored here, answered false");
        return false;
    }

    /** :5531 checkPackage -> false (no provider installed) [A-1] */
    @Override
    public boolean removePasspointConfiguration(String fqdn, String packageName) {
        mLogic.checkPackage(packageName);
        return false;
    }

    /** :5566 checkPackage -> empty list (no provider installed) [A-1] */
    @Override
    public ParceledListSlice<PasspointConfiguration> getPasspointConfigurations(String packageName) {
        mLogic.checkPackage(packageName);
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :4428 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public ParceledListSlice<WifiConfiguration> getWifiConfigsForPasspointProfiles(List<String> fqdnList) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("getWifiConfigsForPasspointProfiles");
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :5590 enforceAccessPermission -> void (DefaultClientModeManager.syncQueryPasspointIcon no-op) [A-1] */
    @Override
    public void queryPasspointIcon(long bssid, String fileName) {
        mLogic.enforceAccessPermission();
    }

    /** :5604 none -> 0 (AOSP stub value) [A-1] */
    @Override
    public int matchProviderWithCurrentNetwork(String fqdn) {
        return 0;
    }

    /** :4707 enforceChangePermission; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (no saved network) [A-1] */
    @Override
    public boolean removeNetwork(int netId, String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, false)) {
            return false;
        }
        // WifiConfigManager.removeNetwork: no network with that id is saved
        return false;
    }

    /** :4725 CHANGE_WIFI_STATE (throws); checkPackage; organization-owned device admin -> SecurityException [A-1] */
    @Override
    public boolean removeNonCallerConfiguredNetworks(String packageName) {
        mLogic.requireChangePermission(packageName);
        mLogic.checkPackage(packageName);
        mLogic.requireOrganizationOwnedDeviceAdmin(packageName);
        mLogic.privileged("removeNonCallerConfiguredNetworks");
        return false;
    }

    /** :4787 enforceChangePermission; IAE null package; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (no saved network) [A-1] */
    @Override
    public boolean enableNetwork(int netId, boolean disableOthers, String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, true)) {
            return false;
        }
        // no saved network: enableNetwork / triggerConnectAndReturnStatus fail
        return false;
    }

    /** :4846 enforceChangePermission; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (no saved network) [A-1] */
    @Override
    public boolean disableNetwork(int netId, String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, false)) {
            return false;
        }
        // WifiConfigManager.disableNetwork: no network with that id is saved
        return false;
    }

    /** :5000 NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION|admin (uid) -> SecurityException [A-1] */
    @Override
    public void allowAutojoinGlobal(boolean choice, String packageName, Bundle extras) {
        mLogic.denyUnlessUid("Uid {uid} is not allowed to set wifi global autojoin", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("allowAutojoinGlobal");
    }

    /** :5036 IAE listener; NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION|DO/PO (uid) -> SecurityException [A-1] */
    @Override
    public void queryAutojoinGlobal(IBooleanListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.denyUnlessUid("Uid {uid} is not allowed to get wifi global autojoin", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("queryAutojoinGlobal");
    }

    /** :5062 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void allowAutojoin(int netId, boolean choice) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("allowAutojoin");
    }

    /** :5115 enforceNetworkSettingsPermission; IAE fqdn -> SecurityException [A-1] */
    @Override
    public void allowAutojoinPasspoint(String fqdn, boolean enableAutoJoin) {
        mLogic.enforceNetworkSettingsPermission();
        WifiLogic.checkArgument(fqdn != null, "FQDN cannot be null");
        mLogic.privileged("allowAutojoinPasspoint");
    }

    /** :5181 enforceNetworkSettingsPermission; IAE fqdn -> SecurityException [A-1] */
    @Override
    public void setMacRandomizationSettingPasspointEnabled(String fqdn, boolean enable) {
        mLogic.enforceNetworkSettingsPermission();
        WifiLogic.checkArgument(fqdn != null, "FQDN cannot be null");
        mLogic.privileged("setMacRandomizationSettingPasspointEnabled");
    }

    /** :5201 enforceNetworkSettingsPermission; IAE fqdn -> SecurityException [A-1] */
    @Override
    public void setPasspointMeteredOverride(String fqdn, int meteredOverride) {
        mLogic.enforceNetworkSettingsPermission();
        WifiLogic.checkArgument(fqdn != null, "FQDN cannot be null");
        mLogic.privileged("setPasspointMeteredOverride");
    }

    /** :1272 enforceChangePermission; checkPackage; enforceCanAccessScanResults (SecurityException -> false) -> false (scanning disabled) [A-1] the scan-failure broadcast to the package is not sent (A-2 item) */
    @Override
    public boolean startScan(String packageName, String featureId) {
        return mLogic.startScan(packageName, featureId);
    }

    /** :5346 enforceAccessPermission; enforceCanAccessScanResults (SecurityException -> null) -> empty list / null [A-1] */
    @Override
    public ParceledListSlice getScanResults(String callingPackage, String callingFeatureId) {
        if (!mLogic.getScanResults(callingPackage, callingFeatureId)) {
            return null;
        }
        // Wi-Fi off: scanning disabled, ScanRequestProxy cache cleared -> no results
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :5378 IAE listener; enforceNearbyDevicesPermission (its app-op data-delivery note is A-2) -> listener.onResult(empty list) [A-2] */
    @Override
    public void getChannelData(IListListener listener, String packageName, Bundle extras) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), false);
        mLogic.a2("getChannelData", "enforceNearbyDevicesPermission's app-op data-delivery note is not modelled");
        // getChannelDataInternal (:5398-5418) over no scan results
        try {
            listener.onResult(new ArrayList<>());
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "getChannelData: remote exception -- " + e);
        }
    }

    /** :5134 IAE ssids/listener; NETWORK_SETTINGS|NETWORK_SETUP_WIZARD (uid) -> SecurityException [A-1] */
    @Override
    public void getBssidBlocklist(List<WifiSsid> ssids, IMacAddressListListener listener) {
        WifiLogic.checkArgument(ssids != null, "Null ssids");
        WifiLogic.checkArgument(listener != null, "Null listener");
        mLogic.denyUnlessUid("No permission to call getBssidBlocklist", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("getBssidBlocklist");
    }

    /** :3732 enforceChangePermission; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (Q+) / true (pre-Q: posted to DefaultClientModeManager, a no-op) [A-1] */
    @Override
    public boolean disconnect(String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, false)) {
            return false;
        }
        // posted to the primary ClientModeManager, the DefaultClientModeManager while Wi-Fi is off (no-op, :3744)
        return true;
    }

    /** :3757 enforceChangePermission; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (Q+) / true (pre-Q: posted to DefaultClientModeManager, a no-op) [A-1] */
    @Override
    public boolean reconnect(String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, false)) {
            return false;
        }
        // posted to the primary ClientModeManager, the DefaultClientModeManager while Wi-Fi is off (no-op, :3769)
        return true;
    }

    /** :3779 enforceChangePermission; checkPackage; isTargetSdkLessThanQOrPrivileged -> false (Q+) / true (pre-Q: posted to DefaultClientModeManager, a no-op) [A-1] */
    @Override
    public boolean reassociate(String packageName) {
        if (!mLogic.legacyNetworkCall(packageName, false)) {
            return false;
        }
        // posted to the primary ClientModeManager, the DefaultClientModeManager while Wi-Fi is off (no-op, :3791)
        return true;
    }

    /** :5262 enforceAccessPermission; checkPackage -> new WifiInfo() (AOSP defaults) [A-1] */
    @Override
    public WifiInfo getConnectionInfo(String callingPackage, String callingFeatureId) {
        mLogic.getConnectionInfo(callingPackage);
        // WIFI_STATE_DISABLED != ENABLED (:5270-5271): AOSP's default WifiInfo, no SSID / BSSID / MAC of any kind
        return new WifiInfo();
    }

    /** :1681 enforceChangePermission; checkPackage; third-party targetSdk >= Q -> false -> false (pre-Q / privileged: [PARTIAL], AOSP would toggle) [A-2] */
    @Override
    public boolean setWifiEnabled(String packageName, boolean enable) {
        return mLogic.setWifiEnabled(packageName, enable);
    }

    /** :1973 enforceAccessPermission -> WIFI_STATE_DISABLED (1) [A-1] */
    @Override
    public int getWifiEnabledState() {
        return mLogic.getWifiEnabledState();
    }

    /** :1992 enforceAccessPermission; IAE listener -> registered; one onWifiStateChanged() as AOSP [A-1] */
    @Override
    public void addWifiStateChangedListener(IWifiStateChangedListener listener) {
        mLogic.enforceAccessPermission();
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.register("wifiState", listener.asBinder());
        // ActiveModeWarden.addWifiStateChangedListener (:287-294) notifies the new listener once; it then reads DISABLED
        try {
            listener.onWifiStateChanged();
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "onWifiStateChanged: remote exception -- " + e);
        }
    }

    /** :2007 enforceAccessPermission; IAE listener -> unregistered [A-1] */
    @Override
    public void removeWifiStateChangedListener(IWifiStateChangedListener listener) {
        mLogic.enforceAccessPermission();
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.unregister("wifiState", listener == null ? null : listener.asBinder());
    }

    /** :5623 IAE listener; checkPackage; coarse location in manifest -> registered; AOSP's first onDriverCountryCodeChanged(driver code) not sent [A-2] */
    @Override
    public void registerDriverCountryCodeChangedListener(IOnWifiDriverCountryCodeChangedListener listener, String packageName, String featureId) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.checkPackage(packageName);
        mLogic.enforceLocationPermissionInManifest(true);
        mLogic.register("driverCountryCode", listener.asBinder());
        mLogic.a2("registerDriverCountryCodeChangedListener", "registered; the first onDriverCountryCodeChanged(current driver country code) AOSP posts is not sent");
    }

    /** :5675 IAE listener -> unregistered [A-1] */
    @Override
    public void unregisterDriverCountryCodeChangedListener(IOnWifiDriverCountryCodeChangedListener listener) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.unregister("driverCountryCode", listener == null ? null : listener.asBinder());
    }

    /** :1913 IAE listener; enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void addWifiNetworkStateChangedListener(IWifiNetworkStateChangedListener listener) {
        WifiLogic.checkArgument(listener != null, null);
        mLogic.enforceNetworkSettingsPermission();
        mLogic.register("wifiNetworkState", listener.asBinder());
    }

    /** :1933 IAE listener -> unregistered [A-1] */
    @Override
    public void removeWifiNetworkStateChangedListener(IWifiNetworkStateChangedListener listener) {
        WifiLogic.checkArgument(listener != null, null);
        mLogic.unregister("wifiNetworkState", listener == null ? null : listener.asBinder());
    }

    /** :5703 checkPackage; NETWORK_SETTINGS (uid) or coarse location -> SecurityException; else null (country code source not modelled) [A-2] */
    @Override
    public String getCountryCode(String packageName, String featureId) {
        mLogic.checkPackage(packageName);
        if (!mLogic.checkNetworkSettingsUid() && !mLogic.checkCallersCoarseLocationPermission(packageName, featureId, "getCountryCode")) {
            throw new SecurityException("Caller has no permission to get country code.");
        }
        mLogic.a2("getCountryCode", "WifiCountryCode.pickCountryCode (telephony / ro.boot.wificountrycode / driver) not modelled; answered null");
        return null;
    }

    /** :5724 MANAGE_WIFI_COUNTRY_CODE -> SecurityException [A-1] */
    @Override
    public void setOverrideCountryCode(String country) {
        mLogic.enforce(WifiLogic.MANAGE_WIFI_COUNTRY_CODE);
        mLogic.privileged("setOverrideCountryCode");
    }

    /** :5750 MANAGE_WIFI_COUNTRY_CODE -> SecurityException [A-1] */
    @Override
    public void clearOverrideCountryCode() {
        mLogic.enforce(WifiLogic.MANAGE_WIFI_COUNTRY_CODE);
        mLogic.privileged("clearOverrideCountryCode");
    }

    /** :5771 MANAGE_WIFI_COUNTRY_CODE -> SecurityException [A-1] */
    @Override
    public void setDefaultCountryCode(String country) {
        mLogic.enforce(WifiLogic.MANAGE_WIFI_COUNTRY_CODE);
        mLogic.privileged("setDefaultCountryCode");
    }

    /** :5792 none -> true (config_wifi24ghzSupport default true) [A-1] */
    @Override
    public boolean is24GHzBandSupported() {
        return true;
    }

    /** :5809 none -> false (config false, no band reported) [A-1] */
    @Override
    public boolean is5GHzBandSupported() {
        return false;
    }

    /** :5825 none -> false (config false, no band reported) [A-1] */
    @Override
    public boolean is6GHzBandSupported() {
        return false;
    }

    /** :5841 none -> false (config false, no band reported) [A-1] */
    @Override
    public boolean is60GHzBandSupported() {
        return false;
    }

    /** :5861 none -> false (DefaultClientModeManager) [A-1] */
    @Override
    public boolean isWifiStandardSupported(int standard) {
        return false;
    }

    /** :5874 enforceAccessPermission; checkPackage -> new DhcpInfo() (all zero) [A-1] */
    @Override
    public DhcpInfo getDhcpInfo(String packageName) {
        mLogic.enforceAccessPermission();
        mLogic.checkPackage(packageName);
        // DefaultClientModeManager.syncGetDhcpResultsParcelable(): empty results -> zero DhcpInfo (:5887-5922)
        return new DhcpInfo();
    }

    /** :3695 enforceNetworkSettingsPermission; checkPackage -> SecurityException [A-1] */
    @Override
    public void setScanAlwaysAvailable(boolean isAvailable, String packageName) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.checkPackage(packageName);
        mLogic.privileged("setScanAlwaysAvailable");
    }

    /** :3720 enforceAccessPermission -> false (Settings.Global wifi_scan_always_enabled not read) [A-2] */
    @Override
    public boolean isScanAlwaysAvailable() {
        mLogic.enforceAccessPermission();
        mLogic.a2("isScanAlwaysAvailable", "WifiSettingsStore scan-always toggle (Settings.Global) not read; answered false");
        return false;
    }

    /** :6409 NPE null package; WAKE_LOCK; IAE lock mode -> true / false (binder already holds a lock) [A-1] WorkSource attribution is A-2 */
    @Override
    public boolean acquireWifiLock(IBinder lock, int lockType, String tag, WorkSource ws, String packageName, Bundle extras) {
        return mLogic.acquireWifiLock(lock, lockType, tag, packageName);
    }

    /** :6436 UPDATE_DEVICE_STATS; IAE lock not active -> SecurityException [A-1] */
    @Override
    public void updateWifiLockWorkSource(IBinder lock, WorkSource ws, String packageName, Bundle extras) {
        mLogic.updateWifiLockWorkSource(lock);
    }

    /** :6456 WAKE_LOCK -> true / false (no lock for that binder) [A-1] */
    @Override
    public boolean releaseWifiLock(IBinder lock) {
        return mLogic.releaseWifiLock(lock);
    }

    /** :6468 CHANGE_WIFI_MULTICAST_STATE -> void (no primary ClientModeManager) [A-1] */
    @Override
    public void initializeMulticastFiltering() {
        mLogic.enforceMulticastChangePermission();
    }

    /** :6492 enforceAccessPermission -> true while a multicast lock is held [A-2] lock owners taken as active: uid importance transitions not modelled */
    @Override
    public boolean isMulticastEnabled() {
        boolean enabled = mLogic.isMulticastEnabled();
        mLogic.a2("isMulticastEnabled", "multicast lock owners are taken as active; WifiMulticastLockManager uid importance transitions not modelled");
        return enabled;
    }

    /** :6475 CHANGE_WIFI_MULTICAST_STATE -> void (lock tracked) [A-1] */
    @Override
    public void acquireMulticastLock(IBinder binder, String lockTag, String attributionTag, String packageName) {
        mLogic.acquireMulticastLock(binder, lockTag);
    }

    /** :6484 CHANGE_WIFI_MULTICAST_STATE -> void (last matching lock removed) [A-1] */
    @Override
    public void releaseMulticastLock(IBinder binder, String lockTag) {
        mLogic.releaseMulticastLock(binder, lockTag);
    }

    /** :2049 enforceNetworkStackPermission -> SecurityException [A-1] */
    @Override
    public void updateInterfaceIpState(String ifaceName, int mode) {
        mLogic.enforceNetworkStackPermission();
        mLogic.privileged("updateInterfaceIpState");
    }

    /** :2063 none -> false (config_wifiDefaultCoexAlgorithmEnabled default) [A-1] */
    @Override
    public boolean isDefaultCoexAlgorithmEnabled() {
        return false;
    }

    /** :2075 WIFI_UPDATE_COEX_UNSAFE_CHANNELS -> SecurityException [A-1] */
    @Override
    public void setCoexUnsafeChannels(List<CoexUnsafeChannel> unsafeChannels, int mandatoryRestrictions) {
        mLogic.enforce(WifiLogic.WIFI_UPDATE_COEX_UNSAFE_CHANNELS);
        WifiLogic.checkArgument(unsafeChannels != null, "unsafeChannels cannot be null");
        mLogic.privileged("setCoexUnsafeChannels");
    }

    /** :2099 WIFI_ACCESS_COEX_UNSAFE_CHANNELS; IAE callback -> SecurityException [A-1] */
    @Override
    public void registerCoexCallback(ICoexCallback callback) {
        mLogic.enforce(WifiLogic.WIFI_ACCESS_COEX_UNSAFE_CHANNELS);
        WifiLogic.checkArgument(callback != null, "callback must not be null");
        mLogic.register("coex", callback.asBinder());
    }

    /** :2141 WIFI_ACCESS_COEX_UNSAFE_CHANNELS; IAE callback -> SecurityException [A-1] */
    @Override
    public void unregisterCoexCallback(ICoexCallback callback) {
        mLogic.enforce(WifiLogic.WIFI_ACCESS_COEX_UNSAFE_CHANNELS);
        WifiLogic.checkArgument(callback != null, "callback must not be null");
        mLogic.unregister("coex", callback == null ? null : callback.asBinder());
    }

    /** :2164 enforceNetworkStackPermission; checkPackage -> SecurityException [A-1] */
    @Override
    public boolean startSoftAp(WifiConfiguration wifiConfig, String packageName) {
        mLogic.enforceNetworkStackPermission();
        mLogic.checkPackage(packageName);
        mLogic.privileged("startSoftAp");
        return false;
    }

    /** :2219 enforceNetworkStackPermission; checkPackage -> SecurityException [A-1] */
    @Override
    public boolean startTetheredHotspot(SoftApConfiguration softApConfig, String packageName) {
        mLogic.enforceNetworkStackPermission();
        mLogic.checkPackage(packageName);
        mLogic.privileged("startTetheredHotspot");
        return false;
    }

    /** :2248 IAE request/callback; enforceNetworkStackPermission; checkPackage -> SecurityException [A-1] */
    @Override
    public void startTetheredHotspotRequest(TetheringManager.TetheringRequest request, ISoftApCallback callback, String packageName) {
        WifiLogic.checkArgument(request != null, "TetheringRequest must not be null");
        WifiLogic.checkArgument(callback != null, "callback must not be null");
        mLogic.enforceNetworkStackPermission();
        mLogic.checkPackage(packageName);
        mLogic.privileged("startTetheredHotspotRequest");
    }

    /** :2373 enforceNetworkStackPermission -> SecurityException [A-1] */
    @Override
    public boolean stopSoftAp() {
        mLogic.enforceNetworkStackPermission();
        mLogic.privileged("stopSoftAp");
        return true;
    }

    /** :2126 none -> false (WifiApConfigStore.validateApWifiConfiguration not ported) [A-2] */
    @Override
    public boolean validateSoftApConfiguration(SoftApConfiguration config) {
        mLogic.a2("validateSoftApConfiguration", "WifiApConfigStore.validateApWifiConfiguration not ported; answered false");
        return false;
    }

    /** :3362 checkPackage; enforceChangePermission; location (pre-T) / nearby devices (T+) -> ERROR_GENERIC (AOSP registers, then fails without a soft-AP chip) [A-2] */
    @Override
    public int startLocalOnlyHotspot(ILocalOnlyHotspotCallback callback, String packageName, String featureId, SoftApConfiguration customConfig, Bundle extras, boolean isCalledFromSystemApi) {
        mLogic.checkPackage(packageName);
        if (customConfig == null || !isCalledFromSystemApi) {
            if (mLogic.enforceChangePermission(packageName) != WifiLogic.MODE_ALLOWED) {
                return LOHS_ERROR_GENERIC;
            }
            if (mLogic.isPlatformOrTargetSdkLessThanT(packageName)) {
                mLogic.enforceLocationPermission(packageName, featureId);
                if (!mLogic.isLocationModeEnabled()) {
                    throw new SecurityException("Location mode is not enabled.");
                }
            } else {
                enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), false);
            }
        } else {
            if (mLogic.isPlatformOrTargetSdkLessThanT(packageName)) {
                mLogic.requireSettingsOrSuw();
            } else {
                enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), false);
            }
        }
        mLogic.a2("startLocalOnlyHotspot", "AOSP registers the request (REQUEST_REGISTERED) and the hotspot then fails; answered ERROR_GENERIC at once");
        return LOHS_ERROR_GENERIC;
    }

    /** :3454 none -> void (no hotspot for this pid) [A-1] */
    @Override
    public void stopLocalOnlyHotspot() {
        // LohsSoftApTracker.stopByPid: nothing started
    }

    /** :3472 IAE callback; enforceNearbyDevicesPermission -> registered; AOSP's initial state callbacks not sent [A-2] */
    @Override
    public void registerLocalOnlyHotspotSoftApCallback(ISoftApCallback callback, Bundle extras) {
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), false);
        mLogic.register("lohsSoftAp", callback.asBinder());
        mLogic.a2("registerLocalOnlyHotspotSoftApCallback", "registered; the initial onStateChanged / onCapabilityChanged AOSP sends are not sent");
    }

    /** :3501 IAE callback; enforceNearbyDevicesPermission (its app-op data-delivery note is A-2) -> unregistered [A-2] */
    @Override
    public void unregisterLocalOnlyHotspotSoftApCallback(ISoftApCallback callback, Bundle extras) {
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), false);
        mLogic.a2("unregisterLocalOnlyHotspotSoftApCallback", "enforceNearbyDevicesPermission's app-op data-delivery note is not modelled");
        mLogic.unregister("lohsSoftAp", callback == null ? null : callback.asBinder());
    }

    /** :3535 enforceNetworkSettingsPermission -> SecurityException / UnsupportedOperationException [A-1] */
    @Override
    public void startWatchLocalOnlyHotspot(ILocalOnlyHotspotCallback callback) {
        mLogic.enforceNetworkSettingsPermission();
        throw new UnsupportedOperationException("LocalOnlyHotspot is still in development");
    }

    /** :3546 enforceNetworkSettingsPermission -> SecurityException / UnsupportedOperationException [A-1] */
    @Override
    public void stopWatchLocalOnlyHotspot() {
        mLogic.enforceNetworkSettingsPermission();
        throw new UnsupportedOperationException("LocalOnlyHotspot is still in development");
    }

    /** :2028 enforceAccessPermission -> WIFI_AP_STATE_DISABLED (11) [A-1] */
    @Override
    public int getWifiApEnabledState() {
        mLogic.enforceAccessPermission();
        return WifiLogic.WIFI_AP_STATE_DISABLED;
    }

    /** :3560 enforceAccessPermission; OVERRIDE_WIFI_CONFIG (uid) -> SecurityException [A-1] */
    @Override
    public WifiConfiguration getWifiApConfiguration() {
        mLogic.enforceAccessPermission();
        mLogic.denyUnlessUid("App not allowed to read or update stored WiFi Ap config (uid = {uid})", WifiLogic.OVERRIDE_WIFI_CONFIG);
        mLogic.privileged("getWifiApConfiguration");
        return null;
    }

    /** :3587 OVERRIDE_WIFI_CONFIG|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public SoftApConfiguration getSoftApConfiguration() {
        mLogic.denyUnlessUid("App not allowed to read or update stored WiFi Ap config (uid = {uid})", WifiLogic.OVERRIDE_WIFI_CONFIG, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("getSoftApConfiguration");
        return null;
    }

    /** :3607 IAE listener; NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void queryLastConfiguredTetheredApPassphraseSinceBoot(IStringListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.denyUnlessUid("App not allowed to read last WiFi AP passphrase (uid = {uid})", WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("queryLastConfiguredTetheredApPassphraseSinceBoot");
    }

    /** :3633 enforceChangePermission; checkPackage; OVERRIDE_WIFI_CONFIG (uid) -> false / SecurityException [A-1] */
    @Override
    public boolean setWifiApConfiguration(WifiConfiguration wifiConfig, String packageName) {
        if (mLogic.enforceChangePermission(packageName) != WifiLogic.MODE_ALLOWED) {
            return false;
        }
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("App not allowed to read or update stored WiFi AP config (uid = {uid})", WifiLogic.OVERRIDE_WIFI_CONFIG);
        mLogic.privileged("setWifiApConfiguration");
        return false;
    }

    /** :3666 checkPackage; OVERRIDE_WIFI_CONFIG|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public boolean setSoftApConfiguration(SoftApConfiguration softApConfig, String packageName) {
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("App not allowed to read or update stored WiFi Ap config (uid = {uid})", WifiLogic.OVERRIDE_WIFI_CONFIG, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setSoftApConfiguration");
        return false;
    }

    /** :5987 IAE address -> void (no TDLS without a ClientModeManager) [A-1] */
    @Override
    public void enableTdls(String remoteIPAddress, boolean enable) {
        WifiLogic.checkArgument(remoteIPAddress != null, "remoteAddress cannot be null");
    }

    /** :6004 NPE address/listener -> listener.onResult(false) (ClientModeDefaults) [A-1] */
    @Override
    public void enableTdlsWithRemoteIpAddress(String remoteIPAddress, boolean enable, IBooleanListener listener) {
        WifiLogic.checkNotNull(remoteIPAddress, "remoteAddress cannot be null");
        WifiLogic.checkNotNull(listener, "listener should not be null");
        try {
            listener.onResult(false);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "enableTdlsWithRemoteIpAddress: remote exception -- " + e);
        }
    }

    /** :6031 IAE address -> void (no TDLS) [A-1] */
    @Override
    public void enableTdlsWithMacAddress(String remoteMacAddress, boolean enable) {
        WifiLogic.checkArgument(remoteMacAddress != null, "remoteMacAddress cannot be null");
    }

    /** :6051 NPE address/listener -> listener.onResult(false) (ClientModeDefaults) [A-1] */
    @Override
    public void enableTdlsWithRemoteMacAddress(String remoteMacAddress, boolean enable, IBooleanListener listener) {
        WifiLogic.checkNotNull(remoteMacAddress, "remoteAddress cannot be null");
        WifiLogic.checkNotNull(listener, "listener should not be null");
        try {
            listener.onResult(false);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "enableTdlsWithRemoteMacAddress: remote exception -- " + e);
        }
    }

    /** :6082 NPE listener -> listener.onResult(false) (ClientModeDefaults) [A-1] */
    @Override
    public void isTdlsOperationCurrentlyAvailable(IBooleanListener listener) {
        WifiLogic.checkNotNull(listener, "listener should not be null");
        try {
            listener.onResult(false);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "isTdlsOperationCurrentlyAvailable: remote exception -- " + e);
        }
    }

    /** :6102 NPE listener -> callback.onResult(-1) (ClientModeDefaults) [A-1] */
    @Override
    public void getMaxSupportedConcurrentTdlsSessions(IIntegerListener callback) {
        WifiLogic.checkNotNull(callback, "listener should not be null");
        try {
            callback.onResult(-1);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "getMaxSupportedConcurrentTdlsSessions: remote exception -- " + e);
        }
    }

    /** :6124 NPE listener -> callback.onResult(0) (ClientModeDefaults) [A-1] */
    @Override
    public void getNumberOfEnabledTdlsSessions(IIntegerListener callback) {
        WifiLogic.checkNotNull(callback, "listener should not be null");
        try {
            callback.onResult(0);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "getNumberOfEnabledTdlsSessions: remote exception -- " + e);
        }
    }

    /** :1343 enforceNetworkStackPermission -> SecurityException (null past it) [A-1] */
    @Override
    public String getCurrentNetworkWpsNfcConfigurationToken() {
        mLogic.enforceNetworkStackPermission();
        return null;
    }

    /** :6501 enforceAccessPermission; NETWORK_SETTINGS|DUMP -> SecurityException [A-1] */
    @Override
    public void enableVerboseLogging(int verbose) {
        mLogic.enforceAccessPermission();
        mLogic.denyUnlessCalling("Caller has neither NETWORK_SETTING nor dump permissions", WifiLogic.NETWORK_SETTINGS, WifiLogic.DUMP);
        mLogic.privileged("enableVerboseLogging");
    }

    /** :6590 none -> VERBOSE_LOGGING_LEVEL_DISABLED (0) [A-1] only NETWORK_SETTINGS / DUMP holders can enable it */
    @Override
    public int getVerboseLoggingLevel() {
        return 0;
    }

    /** :6143 CHANGE_WIFI_STATE; checkPackage; isPrivileged -> else return -> void [A-1] */
    @Override
    public void disableEphemeralNetwork(String SSID, String packageName) {
        mLogic.enforce(WifiLogic.CHANGE_WIFI_STATE);
        mLogic.checkPackage(packageName);
        if (!mLogic.isPrivileged()) {
            return;
        }
        mLogic.privileged("disableEphemeralNetwork");
    }

    /** :6608 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void factoryReset(String packageName) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("factoryReset");
    }

    /** :6700 isSettingsOrSuw -> SecurityException (null past it: not connected) [A-1] */
    @Override
    public Network getCurrentNetwork() {
        mLogic.requireSettingsOrSuw();
        return null;
    }

    /** :6776 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public byte[] retrieveBackupData() {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("retrieveBackupData");
        return null;
    }

    /** :6858 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void restoreBackupData(byte[] data) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("restoreBackupData");
    }

    /** :6871 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public byte[] retrieveSoftApBackupData() {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("retrieveSoftApBackupData");
        return null;
    }

    /** :6889 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public SoftApConfiguration restoreSoftApBackupData(byte[] data) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("restoreSoftApBackupData");
        return null;
    }

    /** :6911 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void restoreSupplicantBackupData(byte[] supplicantData, byte[] ipConfigData) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("restoreSupplicantBackupData");
    }

    /** :6926 IAE provider/callback; isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void startSubscriptionProvisioning(OsuProvider provider, IProvisioningCallback callback) {
        WifiLogic.checkArgument(provider != null, "Provider must not be null");
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("startSubscriptionProvisioning");
    }

    /** :3269 IAE callback; OVERRIDE_WIFI_CONFIG|NETWORK_SETTINGS|MAINLINE_NETWORK_STACK -> SecurityException [A-1] */
    @Override
    public void registerSoftApCallback(ISoftApCallback callback) {
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.denyUnlessCalling("App not allowed to read  WiFi Ap information (uid/pid = {uid}/{pid})", WifiLogic.OVERRIDE_WIFI_CONFIG, WifiLogic.NETWORK_SETTINGS, WifiLogic.MAINLINE_NETWORK_STACK);
        mLogic.register("softAp", callback.asBinder());
        mLogic.privileged("registerSoftApCallback");
    }

    /** :3306 OVERRIDE_WIFI_CONFIG|NETWORK_SETTINGS|MAINLINE_NETWORK_STACK -> SecurityException [A-1] */
    @Override
    public void unregisterSoftApCallback(ISoftApCallback callback) {
        mLogic.denyUnlessCalling("App not allowed to read  WiFi Ap information (uid/pid = {uid}/{pid})", WifiLogic.OVERRIDE_WIFI_CONFIG, WifiLogic.NETWORK_SETTINGS, WifiLogic.MAINLINE_NETWORK_STACK);
        mLogic.unregister("softAp", callback == null ? null : callback.asBinder());
    }

    /** :7417 IAE listener; enforceAccessPermission -> registered [A-1] */
    @Override
    public void addWifiVerboseLoggingStatusChangedListener(IWifiVerboseLoggingStatusChangedListener listener) {
        WifiLogic.checkArgument(listener != null, "Listener must not be null");
        mLogic.enforceAccessPermission();
        mLogic.register("verboseLogging", listener.asBinder());
    }

    /** :7436 IAE listener; enforceAccessPermission -> unregistered [A-1] */
    @Override
    public void removeWifiVerboseLoggingStatusChangedListener(IWifiVerboseLoggingStatusChangedListener listener) {
        WifiLogic.checkArgument(listener != null, "Listener must not be null");
        mLogic.enforceAccessPermission();
        mLogic.unregister("verboseLogging", listener == null ? null : listener.asBinder());
    }

    /** :7456 IAE listener; WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public void addOnWifiUsabilityStatsListener(IOnWifiUsabilityStatsListener listener) {
        WifiLogic.checkArgument(listener != null, "Listener must not be null");
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.register("usabilityStats", listener.asBinder());
    }

    /** :7481 IAE listener; WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public void removeOnWifiUsabilityStatsListener(IOnWifiUsabilityStatsListener listener) {
        WifiLogic.checkArgument(listener != null, "Listener must not be null");
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.unregister("usabilityStats", listener == null ? null : listener.asBinder());
    }

    /** :6957 IAE callback; enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void registerTrafficStateCallback(ITrafficStateCallback callback) {
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.enforceNetworkSettingsPermission();
        mLogic.register("trafficState", callback.asBinder());
    }

    /** :6980 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void unregisterTrafficStateCallback(ITrafficStateCallback callback) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.unregister("trafficState", callback == null ? null : callback.asBinder());
    }

    /** :7010 IAE callback; enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void registerNetworkRequestMatchCallback(INetworkRequestMatchCallback callback) {
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.enforceNetworkSettingsPermission();
        mLogic.register("networkRequestMatch", callback.asBinder());
    }

    /** :7035 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void unregisterNetworkRequestMatchCallback(INetworkRequestMatchCallback callback) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.unregister("networkRequestMatch", callback == null ? null : callback.asBinder());
    }

    /** :7057 enforceChangePermission (APP_DISALLOWED) -> SUCCESS for null; else ERROR_INTERNAL (suggestions not stored) [A-2] */
    @Override
    public int addNetworkSuggestions(List<WifiNetworkSuggestion> networkSuggestions, String packageName, String featureId) {
        return mLogic.addNetworkSuggestions(networkSuggestions == null, packageName);
    }

    /** :7121 enforceChangePermission (APP_DISALLOWED); action check -> SUCCESS for null; ERROR_REMOVE_INVALID (none stored) [A-1] */
    @Override
    public int removeNetworkSuggestions(List<WifiNetworkSuggestion> networkSuggestions, String packageName, int action) {
        return mLogic.removeNetworkSuggestions(networkSuggestions == null, packageName, action);
    }

    /** :7155 AppOps checkPackage; enforceAccessPermission -> empty list (none stored) [A-1] */
    @Override
    public ParceledListSlice<WifiNetworkSuggestion> getNetworkSuggestions(String packageName) {
        mLogic.getNetworkSuggestions(packageName);
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :7174 NETWORK_SETTINGS (uid) -> SecurityException (empty array past it: no factory MAC) [A-1] */
    @Override
    public String[] getFactoryMacAddresses() {
        mLogic.denyUnlessUid("App not allowed to get Wi-Fi factory MAC address (uid = {uid})", WifiLogic.NETWORK_SETTINGS);
        return new String[0];
    }

    /** :7202 WIFI_SET_DEVICE_MOBILITY_STATE -> SecurityException [A-1] */
    @Override
    public void setDeviceMobilityState(int state) {
        mLogic.enforce(WifiLogic.WIFI_SET_DEVICE_MOBILITY_STATE);
        mLogic.privileged("setDeviceMobilityState");
    }

    /** :7262 IAE arguments; checkPackage; AppOps checkPackage; isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void startDppAsConfiguratorInitiator(IBinder binder, String packageName, String enrolleeUri, int selectedNetworkId, int netRole, IDppCallback callback) {
        WifiLogic.checkArgument(binder != null, "Binder must not be null");
        WifiLogic.checkArgument(enrolleeUri != null && !enrolleeUri.isEmpty(), "Enrollee URI must not be null or empty");
        WifiLogic.checkArgument(selectedNetworkId >= 0, "Selected network ID invalid");
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.checkPackage(packageName);
        mLogic.appOpsCheckPackage(mLogic.callingUid(), packageName);
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("startDppAsConfiguratorInitiator");
    }

    /** :7306 IAE arguments; isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void startDppAsEnrolleeInitiator(IBinder binder, String configuratorUri, IDppCallback callback) {
        WifiLogic.checkArgument(binder != null, "Binder must not be null");
        WifiLogic.checkArgument(configuratorUri != null && !configuratorUri.isEmpty(), "Enrollee URI must not be null or empty");
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("startDppAsEnrolleeInitiator");
    }

    /** :7346 IAE arguments; isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void startDppAsEnrolleeResponder(IBinder binder, String deviceInfo, int curve, IDppCallback callback) {
        WifiLogic.checkArgument(binder != null, "Binder must not be null");
        WifiLogic.checkArgument(callback != null, "Callback must not be null");
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("startDppAsEnrolleeResponder");
    }

    /** :7397 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void stopDppSession() {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("stopDppSession");
    }

    /** :7504 WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public void updateWifiUsabilityScore(int seqNum, int score, int predictionHorizonSec) {
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.privileged("updateWifiUsabilityScore");
    }

    /** :7566 isPrivileged (or NFC uid) (oneway) -> SecurityException swallowed as Binder does for oneway [A-1] */
    @Override
    public void connect(WifiConfiguration config, int netId, IActionListener listener, String packageName, Bundle extras) {
        try {
            if (!mLogic.isPrivileged() && UserHandle.getAppId(mLogic.callingUid()) != Process.NFC_UID) {
                throw new SecurityException(WifiLogic.TAG + ": Permission denied");
            }
            WifiLogic.checkArgument(packageName != null, "packageName must not be null");
            mLogic.privileged("connect");
        } catch (RuntimeException e) {
            onewayFailed("connect", e);
        }
    }

    /** :7753 isPrivileged (oneway) -> SecurityException swallowed as Binder does for oneway [A-1] */
    @Override
    public void save(WifiConfiguration config, IActionListener listener, String packageName) {
        try {
            mLogic.requirePrivileged();
            WifiLogic.checkArgument(packageName != null, "packageName must not be null");
            mLogic.privileged("save");
        } catch (RuntimeException e) {
            onewayFailed("save", e);
        }
    }

    /** :7788 isPrivileged (oneway) -> SecurityException swallowed as Binder does for oneway [A-1] */
    @Override
    public void forget(int netId, IActionListener listener) {
        try {
            mLogic.requirePrivileged();
            mLogic.privileged("forget");
        } catch (RuntimeException e) {
            onewayFailed("forget", e);
        }
    }

    /** :7827 IAE callback; enforceAccessPermission -> registered (no scan, no event) [A-1] */
    @Override
    public void registerScanResultsCallback(IScanResultsCallback callback) {
        WifiLogic.checkArgument(callback != null, "callback must not be null");
        mLogic.enforceAccessPermission();
        mLogic.register("scanResults", callback.asBinder());
    }

    /** :7846 IAE callback; enforceAccessPermission -> unregistered [A-1] */
    @Override
    public void unregisterScanResultsCallback(IScanResultsCallback callback) {
        WifiLogic.checkArgument(callback != null, "callback must not be null");
        mLogic.enforceAccessPermission();
        mLogic.unregister("scanResults", callback == null ? null : callback.asBinder());
    }

    /** :7866 IAE listener; checkPackage; enforceAccessPermission; FINE location in manifest -> registered (no suggestion connects, no event) [A-1] */
    @Override
    public void registerSuggestionConnectionStatusListener(ISuggestionConnectionStatusListener listener, String packageName, String featureId) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.checkPackage(packageName);
        mLogic.enforceAccessPermission();
        mLogic.enforceLocationPermissionInManifest(false);
        mLogic.register("suggestionConnectionStatus", listener.asBinder());
    }

    /** :7893 IAE listener; enforceAccessPermission; checkPackage -> unregistered [A-1] */
    @Override
    public void unregisterSuggestionConnectionStatusListener(ISuggestionConnectionStatusListener listener, String packageName) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.enforceAccessPermission();
        mLogic.checkPackage(packageName);
        mLogic.unregister("suggestionConnectionStatus", listener == null ? null : listener.asBinder());
    }

    /** :7915 IAE listener; checkPackage; enforceAccessPermission -> registered (no event) [A-1] */
    @Override
    public void addLocalOnlyConnectionStatusListener(ILocalOnlyConnectionStatusListener listener, String packageName, String featureId) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.checkPackage(packageName);
        mLogic.enforceAccessPermission();
        mLogic.register("localOnlyConnectionStatus", listener.asBinder());
    }

    /** :7946 IAE listener; checkPackage -> unregistered [A-1] */
    @Override
    public void removeLocalOnlyConnectionStatusListener(ILocalOnlyConnectionStatusListener listener, String packageName) {
        WifiLogic.checkArgument(listener != null, "listener must not be null");
        mLogic.checkPackage(packageName);
        mLogic.unregister("localOnlyConnectionStatus", listener == null ? null : listener.asBinder());
    }

    /** :7967 NPE listener/package; enforceAccessPermission; checkPackage; REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION (uid) -> SecurityException / registered [A-1] */
    @Override
    public void addLocalOnlyDisconnectionStatusListener(ILocalOnlyDisconnectionStatusListener listener, String packageName) {
        WifiLogic.checkNotNull(listener, "Listener must not be null");
        WifiLogic.checkNotNull(packageName, "packageName must not be null");
        mLogic.enforceAccessPermission();
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("UID {uid} has no permission to access API", WifiLogic.REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION);
        mLogic.register("localOnlyDisconnectionStatus", listener.asBinder());
    }

    /** :8000 NPE listener/package; checkPackage -> unregistered [A-1] */
    @Override
    public void removeLocalOnlyDisconnectionStatusListener(ILocalOnlyDisconnectionStatusListener listener, String packageName) {
        WifiLogic.checkNotNull(listener, "Listener must not be null");
        WifiLogic.checkNotNull(packageName, "packageName must not be null");
        mLogic.checkPackage(packageName);
        mLogic.unregister("localOnlyDisconnectionStatus", listener == null ? null : listener.asBinder());
    }

    /** :8014 none -> RssiUtil level for config_wifiRssiLevelThresholds {-88,-77,-66,-55} [A-1] */
    @Override
    public int calculateSignalLevel(int rssi) {
        return WifiLogic.calculateSignalLevel(rssi);
    }

    /** :4457 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public ParceledListSlice<WifiConfiguration> getWifiConfigForMatchedNetworkSuggestionsSharedWithUser(List<ScanResult> scanResults) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("getWifiConfigForMatchedNetworkSuggestionsSharedWithUser");
        return new ParceledListSlice<>(new ArrayList<>());
    }

    /** :8165 IAE binder/scorer; WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public boolean setWifiConnectedNetworkScorer(IBinder binder, IWifiConnectedNetworkScorer scorer) {
        WifiLogic.checkArgument(binder != null, "Binder must not be null");
        WifiLogic.checkArgument(scorer != null, "Scorer must not be null");
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.privileged("setWifiConnectedNetworkScorer");
        return true;
    }

    /** :8190 WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public void clearWifiConnectedNetworkScorer() {
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.privileged("clearWifiConnectedNetworkScorer");
    }

    /** :8057 argument checks; checkPackage; REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION and FINE in manifest (uid) -> SecurityException / callback.onRegisterFailed(PNO_NOT_SUPPORTED) [A-1] automotive projection permission is signature|privileged: unreachable for apps */
    @Override
    public void setExternalPnoScanRequest(IBinder binder, IPnoScanResultsCallback callback, List<WifiSsid> ssids, int[] frequencies, String packageName, String featureId) {
        WifiLogic.checkArgument(binder != null, "binder cannot be null");
        WifiLogic.checkArgument(callback != null, "callback cannot be null");
        if (ssids == null || ssids.isEmpty()) {
            throw new IllegalStateException("Ssids can't be null or empty");
        }
        WifiLogic.checkArgument(ssids.size() <= 2, "Ssid list can't be greater than 2");
        WifiLogic.checkArgument(frequencies != null, "frequencies should not be null");
        WifiLogic.checkArgument(frequencies.length <= 10, "Length of frequencies must be smaller than 10");
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid(WifiLogic.TAG + " Caller uid {uid} has no permission", WifiLogic.REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION);
        mLogic.denyUnlessUid(WifiLogic.TAG + " Caller uid {uid} has no permission", WifiLogic.ACCESS_FINE_LOCATION);
        // isPnoSupported() is false (:8606-8610): REGISTER_PNO_CALLBACK_PNO_NOT_SUPPORTED
        try {
            callback.onRegisterFailed(WifiManager.PnoScanResultsCallback.REGISTER_PNO_CALLBACK_PNO_NOT_SUPPORTED);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "setExternalPnoScanRequest: remote exception -- " + e);
        }
    }

    /** :8022 NETWORK_SETTINGS|NETWORK_SETUP_WIZARD|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void setPnoScanEnabled(boolean enabled, boolean enablePnoScanAfterWifiToggle, String packageName) {
        mLogic.denyUnlessUid("Uid {uid} is not allowed to set PNO scan state", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("setPnoScanEnabled");
    }

    /** :8104 none -> void (no request) [A-1] */
    @Override
    public void clearExternalPnoScanRequest() {
        // WifiConnectivityManager.clearExternalPnoScanRequest: nothing registered
    }

    /** :8121 IAE listener/api; NETWORK_SETTINGS|NETWORK_STACK|MAINLINE_NETWORK_STACK (uid) -> SecurityException [A-1] */
    @Override
    public void getLastCallerInfoForApi(int api, ILastCallerListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        WifiLogic.checkArgument(api >= WifiLogic.API_SCANNING_ENABLED && api <= WifiLogic.API_MAX, "Invalid apiType " + api);
        mLogic.denyUnlessUid("Caller uid {uid} has no permission", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_STACK, WifiLogic.MAINLINE_NETWORK_STACK);
        mLogic.privileged("getLastCallerInfoForApi");
    }

    /** :5428 enforceAccessPermission; IAE suggestions; enforceCanAccessScanResults (SecurityException -> empty) -> empty map (no scan results) [A-1] */
    @Override
    public Map getMatchingScanResults(List<WifiNetworkSuggestion> networkSuggestions, List<ScanResult> scanResults, String callingPackage, String callingFeatureId) {
        mLogic.enforceAccessPermission();
        WifiLogic.checkArgument(networkSuggestions != null, "networkSuggestions must not be null.");
        try {
            mLogic.enforceCanAccessScanResults(callingPackage, callingFeatureId, mLogic.callingUid(), null);
        } catch (SecurityException e) {
            AdapterLog.w(TAG, "Permission violation - getMatchingScanResults not allowed for uid=" + mLogic.callingUid() + ", packageName=" + callingPackage + ", reason=" + e);
        }
        return new HashMap<>();
    }

    /** :8206 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void setScanThrottleEnabled(boolean enable) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("setScanThrottleEnabled");
    }

    /** :8218 enforceAccessPermission -> true (WIFI_SCAN_THROTTLE_ENABLED default, never written) [A-1] */
    @Override
    public boolean isScanThrottleEnabled() {
        mLogic.enforceAccessPermission();
        return true;
    }

    /** :4301 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public Map getAllMatchingPasspointProfilesForScanResults(List<ScanResult> scanResult) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("getAllMatchingPasspointProfilesForScanResults");
        return new HashMap<>();
    }

    /** :8232 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void setAutoWakeupEnabled(boolean enable) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("setAutoWakeupEnabled");
    }

    /** :8249 enforceAccessPermission -> false (WakeupController setting not read) [A-2] */
    @Override
    public boolean isAutoWakeupEnabled() {
        mLogic.enforceAccessPermission();
        mLogic.a2("isAutoWakeupEnabled", "WakeupController.isEnabled (Settings.Global wifi_wakeup_enabled) not read; answered false");
        return false;
    }

    /** :4873 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void startRestrictingAutoJoinToSubscriptionId(int subId) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("startRestrictingAutoJoinToSubscriptionId");
    }

    /** :4918 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void stopRestrictingAutoJoinToSubscriptionId() {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("stopRestrictingAutoJoinToSubscriptionId");
    }

    /** :4937 isSettingsOrSuw; NPE callback -> SecurityException [A-1] */
    @Override
    public void addRestrictAutoJoinToSubIdCallback(IRestrictAutoJoinToSubIdCallback callback) {
        mLogic.requireSettingsOrSuw();
        WifiLogic.checkNotNull(callback, null);
        mLogic.register("restrictAutoJoinToSubId", callback.asBinder());
    }

    /** :4976 isSettingsOrSuw; enforceAccessPermission; NPE callback -> SecurityException [A-1] */
    @Override
    public void removeRestrictAutoJoinToSubIdCallback(IRestrictAutoJoinToSubIdCallback callback) {
        mLogic.requireSettingsOrSuw();
        mLogic.enforceAccessPermission();
        WifiLogic.checkNotNull(callback, null);
        mLogic.unregister("restrictAutoJoinToSubId", callback == null ? null : callback.asBinder());
    }

    /** :8266 isSettingsOrSuwOrCarrierProvisioner -> SecurityException [A-1] */
    @Override
    public void setCarrierNetworkOffloadEnabled(int subscriptionId, boolean merged, boolean enabled) {
        mLogic.requireSettingsOrSuwOrCarrierProvisioner();
        mLogic.privileged("setCarrierNetworkOffloadEnabled");
    }

    /** :8287 enforceAccessPermission -> unmerged: true (default); merged: false (mobile data state not read) [A-2] */
    @Override
    public boolean isCarrierNetworkOffloadEnabled(int subscriptionId, boolean merged) {
        mLogic.enforceAccessPermission();
        if (!merged) {
            return true;
        }
        mLogic.a2("isCarrierNetworkOffloadEnabled", "merged: WifiCarrierInfoManager.isMobileDataEnabled(subId) not read; answered false");
        return false;
    }

    /** :1868 IAE callback; enforceAccessPermission -> registered (no restart, no event) [A-1] */
    @Override
    public void registerSubsystemRestartCallback(ISubsystemRestartCallback callback) {
        WifiLogic.checkArgument(callback != null, "Callback is null");
        mLogic.enforceAccessPermission();
        mLogic.register("subsystemRestart", callback.asBinder());
    }

    /** :1889 IAE callback; enforceAccessPermission -> unregistered [A-1] */
    @Override
    public void unregisterSubsystemRestartCallback(ISubsystemRestartCallback callback) {
        WifiLogic.checkArgument(callback != null, "Callback is null");
        mLogic.enforceAccessPermission();
        mLogic.unregister("subsystemRestart", callback == null ? null : callback.asBinder());
    }

    /** :1948 RESTART_WIFI_SUBSYSTEM -> SecurityException [A-1] */
    @Override
    public void restartWifiSubsystem() {
        mLogic.enforceRestartWifiSubsystemPermission();
        mLogic.privileged("restartWifiSubsystem");
    }

    /** :8305 NPE listener; enforceAccessPermission; checkPackage -> registered; onUserApprovalStatusChange(UNKNOWN / REJECTED_BY_USER) once as AOSP [A-1] */
    @Override
    public void addSuggestionUserApprovalStatusListener(ISuggestionUserApprovalStatusListener listener, String packageName) {
        WifiLogic.checkNotNull(listener, "listener must not be null");
        mLogic.enforceAccessPermission();
        mLogic.checkPackage(packageName);
        mLogic.register("suggestionUserApprovalStatus", listener.asBinder());
        // WifiNetworkSuggestionsManager.addSuggestionUserApprovalStatusListener (:2358-2363) reports the status at once
        try {
            listener.onUserApprovalStatusChange(mLogic.suggestionUserApprovalStatus(packageName));
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "addSuggestionUserApprovalStatusListener: remote exception -- " + e);
        }
    }

    /** :8336 checkPackage -> unregistered [A-1] */
    @Override
    public void removeSuggestionUserApprovalStatusListener(ISuggestionUserApprovalStatusListener listener, String packageName) {
        mLogic.checkPackage(packageName);
        mLogic.unregister("suggestionUserApprovalStatus", listener == null ? null : listener.asBinder());
    }

    /** :8355 enforceNetworkStackPermission -> SecurityException [A-1] */
    @Override
    public void setEmergencyScanRequestInProgress(boolean inProgress) {
        mLogic.enforceNetworkStackPermission();
        mLogic.privileged("setEmergencyScanRequestInProgress");
    }

    /** :8366 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void removeAppState(int targetAppUid, String targetApppackageName) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("removeAppState");
    }

    /** :8379 NETWORK_SETTINGS -> SecurityException [A-1] */
    @Override
    public boolean setWifiScoringEnabled(boolean enabled) {
        mLogic.enforce(WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setWifiScoringEnabled");
        return false;
    }

    /** :8551 checkPackage; DO/PO or NETWORK_SETTINGS|NETWORK_MANAGED_PROVISIONING|NETWORK_CARRIER_PROVISIONING -> SecurityException [A-1] */
    @Override
    public void flushPasspointAnqpCache(String packageName) {
        mLogic.checkPackage(packageName);
        mLogic.enforceAnyPermissionOf(WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_MANAGED_PROVISIONING, WifiLogic.NETWORK_CARRIER_PROVISIONING);
        mLogic.privileged("flushPasspointAnqpCache");
    }

    /** :8478 pre-U: location mode + LOCATION_HARDWARE (uid); U+: nearby devices with location -> SecurityException; past it IAE (band) / UnsupportedOperationException (no HAL) [A-2] */
    @Override
    public List<WifiAvailableChannel> getUsableChannels(int band, int mode, int filter, String packageName, Bundle extras) {
        if (mLogic.isPlatformOrTargetSdkLessThanU(packageName)) {
            if (!mLogic.isLocationModeEnabled()) {
                throw new SecurityException("Location mode is disabled for the device");
            }
            mLogic.denyUnlessUid("UID {uid} does not have location h/w permission", WifiLogic.LOCATION_HARDWARE);
        } else {
            enforceNearby(extras.getParcelable(WifiManager.EXTRA_PARAM_KEY_ATTRIBUTION_SOURCE), true);
        }
        if (!isValidBandForGetUsableChannels(band)) {
            throw new IllegalArgumentException("Unsupported band: " + band);
        }
        mLogic.a2("getUsableChannels", "nearby-devices location disavowal (renounce / neverForLocation) not modelled");
        // no Wi-Fi HAL: WifiNative.getUsableChannels -> null -> UnsupportedOperationException (:8521-8535)
        throw new UnsupportedOperationException();
    }

    /** :8568 enforceAccessPermission -> true (WIFI_PASSPOINT_ENABLED default; boot-time load not modelled) [A-2] */
    @Override
    public boolean isWifiPasspointEnabled() {
        mLogic.enforceAccessPermission();
        mLogic.a2("isWifiPasspointEnabled", "PasspointManager.mEnabled boot-time load not modelled; answered the settings default true");
        return true;
    }

    /** :8583 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void setWifiPasspointEnabled(boolean enabled) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("setWifiPasspointEnabled");
    }

    /** :8627 enforceAccessPermission -> WIFI_MULTI_INTERNET_MODE_DISABLED (0) [A-1] */
    @Override
    public int getStaConcurrencyForMultiInternetMode() {
        mLogic.enforceAccessPermission();
        return 0;
    }

    /** :8648 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public boolean setStaConcurrencyForMultiInternetMode(int mode) {
        mLogic.requireSettingsOrSuw();
        mLogic.privileged("setStaConcurrencyForMultiInternetMode");
        return false;
    }

    /** :8675 IAE level; MANAGE_DEVICE_ADMINS -> SecurityException [A-1] DevicePolicyManager.WIFI_SECURITY_OPEN..ENTERPRISE_192 = 0..3 */
    @Override
    public void notifyMinimumRequiredWifiSecurityLevelChanged(int level) {
        WifiLogic.checkArgument(level >= 0 && level <= 3, "Input security level is invalid");
        mLogic.denyUnlessCalling("Caller does not have MANAGE_DEVICE_ADMINS permission", WifiLogic.MANAGE_DEVICE_ADMINS);
        mLogic.privileged("notifyMinimumRequiredWifiSecurityLevelChanged");
    }

    /** :8717 IAE ssids; MANAGE_DEVICE_ADMINS -> SecurityException [A-1] */
    @Override
    public void notifyWifiSsidPolicyChanged(int policyType, List<WifiSsid> ssids) {
        WifiLogic.checkArgument(ssids != null, "SSID list may not be null");
        mLogic.denyUnlessCalling("Caller does not have MANAGE_DEVICE_ADMINS permission", WifiLogic.MANAGE_DEVICE_ADMINS);
        mLogic.privileged("notifyWifiSsidPolicyChanged");
    }

    /** :8825 none -> empty array (config_oemPrivilegedWifiAdminPackages) [A-1] */
    @Override
    public String[] getOemPrivilegedWifiAdminPackages() {
        return new String[0];
    }

    /** :8774 checkPackage(uid, WifiDialog APK) -> SecurityException (no WifiDialog APK) [A-1] */
    @Override
    public void replyToP2pInvitationReceivedDialog(int dialogId, boolean accepted, String optionalPin) {
        mLogic.checkPackage(mLogic.wifiDialogApkPkgName());
        mLogic.privileged("replyToP2pInvitationReceivedDialog");
    }

    /** :8756 checkPackage(uid, WifiDialog APK) -> SecurityException (no WifiDialog APK) [A-1] */
    @Override
    public void replyToSimpleDialog(int dialogId, int reply) {
        mLogic.checkPackage(mLogic.wifiDialogApkPkgName());
        mLogic.privileged("replyToSimpleDialog");
    }

    /** :8794 NETWORK_SETTINGS|OVERRIDE_WIFI_CONFIG -> SecurityException [A-1] */
    @Override
    public void addCustomDhcpOptions(WifiSsid ssid, byte[] oui, List<DhcpOption> options) {
        mLogic.enforceAnyPermissionOf(WifiLogic.NETWORK_SETTINGS, WifiLogic.OVERRIDE_WIFI_CONFIG);
        mLogic.privileged("addCustomDhcpOptions");
    }

    /** :8811 NETWORK_SETTINGS|OVERRIDE_WIFI_CONFIG -> SecurityException [A-1] */
    @Override
    public void removeCustomDhcpOptions(WifiSsid ssid, byte[] oui) {
        mLogic.enforceAnyPermissionOf(WifiLogic.NETWORK_SETTINGS, WifiLogic.OVERRIDE_WIFI_CONFIG);
        mLogic.privileged("removeCustomDhcpOptions");
    }

    /** :8835 IAE arguments; enforceAccessPermission; MANAGE_WIFI_INTERFACES (uid) -> SecurityException [A-1] */
    @Override
    public void reportCreateInterfaceImpact(String packageName, int interfaceType, boolean requireNewInterface, IInterfaceCreationInfoCallback callback) {
        WifiLogic.checkArgument(packageName != null, "Null packageName");
        WifiLogic.checkArgument(callback != null, "Null callback");
        WifiLogic.checkArgument(interfaceType == WifiManager.WIFI_INTERFACE_TYPE_STA || interfaceType == WifiManager.WIFI_INTERFACE_TYPE_AP || interfaceType == WifiManager.WIFI_INTERFACE_TYPE_AWARE || interfaceType == WifiManager.WIFI_INTERFACE_TYPE_DIRECT, "Invalid interfaceType");
        mLogic.enforceAccessPermission();
        mLogic.denyUnlessUid("WifiService Uid {uid} Missing MANAGE_WIFI_INTERFACES permission", WifiLogic.MANAGE_WIFI_INTERFACES);
        mLogic.checkPackage(packageName);
        mLogic.privileged("reportCreateInterfaceImpact");
    }

    /** :8907 none -> 5 (config_wifiNetworkSpecifierMaxPreferredChannels) [A-1] */
    @Override
    public int getMaxNumberOfChannelsPerRequest() {
        return 5;
    }

    /** :8956 checkPackage; NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void addQosPolicies(List<QosPolicyParams> policyParamsList, IBinder binder, String packageName, IListListener callback) {
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("Uid={uid} is not allowed to add QoS policies", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("addQosPolicies");
    }

    /** :9010 none reached: QoS feature disabled (no HAL) returns first -> void [A-1] */
    @Override
    public void removeQosPolicies(int[] policyIdList, String packageName) {
        // ApplicationQosPolicyRequestHandler.isFeatureEnabled() is false without a Wi-Fi HAL: returns before any check (:9013-9015)
    }

    /** :9041 none reached: QoS feature disabled (no HAL) returns first -> void [A-1] */
    @Override
    public void removeAllQosPolicies(String packageName) {
        // ApplicationQosPolicyRequestHandler.isFeatureEnabled() is false without a Wi-Fi HAL: returns before any check (:9044-9046)
    }

    /** :9064 MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void setLinkLayerStatsPollingInterval(int intervalMs) {
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkArgument(intervalMs >= 0, "intervalMs should not be smaller than 0");
        mLogic.privileged("setLinkLayerStatsPollingInterval");
    }

    /** :9081 NPE listener; MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void getLinkLayerStatsPollingInterval(IIntegerListener listener) {
        WifiLogic.checkNotNull(listener, "listener should not be null");
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("getLinkLayerStatsPollingInterval");
    }

    /** :9103 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void setMloMode(int mode, IBooleanListener listener) {
        mLogic.denyUnlessUid("Uid={uid} is not allowed to set MLO mode", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.privileged("setMloMode");
    }

    /** :9133 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void getMloMode(IIntegerListener listener) {
        mLogic.denyUnlessUid("Uid={uid} is not allowed to get MLO mode", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.privileged("getMloMode");
    }

    /** :9159 IAE listener; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void addWifiLowLatencyLockListener(IWifiLowLatencyLockListener listener) {
        WifiLogic.checkArgument(listener != null, null);
        mLogic.denyUnlessUid("WifiService Uid {uid} Missing MANAGE_WIFI_NETWORK_SELECTION permission", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.register("lowLatencyLock", listener.asBinder());
    }

    /** :9182 IAE listener -> unregistered [A-1] */
    @Override
    public void removeWifiLowLatencyLockListener(IWifiLowLatencyLockListener listener) {
        WifiLogic.checkArgument(listener != null, null);
        mLogic.unregister("lowLatencyLock", listener == null ? null : listener.asBinder());
    }

    /** :9212 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void getMaxMloAssociationLinkCount(IIntegerListener listener, Bundle extras) {
        mLogic.denyUnlessUid("Caller does not have MANAGE_WIFI_NETWORK_SELECTION permission", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.privileged("getMaxMloAssociationLinkCount");
    }

    /** :9245 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void getMaxMloStrLinkCount(IIntegerListener listener, Bundle extras) {
        mLogic.denyUnlessUid("Caller does not have MANAGE_WIFI_NETWORK_SELECTION permission", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.privileged("getMaxMloStrLinkCount");
    }

    /** :9277 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void getSupportedSimultaneousBandCombinations(IWifiBandsListener listener, Bundle extras) {
        mLogic.denyUnlessUid("Caller does not have MANAGE_WIFI_NETWORK_SELECTION permission", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.privileged("getSupportedSimultaneousBandCombinations");
    }

    /** :9347 NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setWepAllowed(boolean isAllowed) {
        mLogic.denyUnlessUid("Uid {uid} is not allowed to set wifi web allowed by user", WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setWepAllowed");
    }

    /** :9379 IAE listener; NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void queryWepAllowed(IBooleanListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.denyUnlessUid("Uid {uid} is not allowed to get wifi web allowed by user", WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("queryWepAllowed");
    }

    /** :9401 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void enableMscs(MscsParams mscsParams) {
        mLogic.denyUnlessUid("UID={uid} is not allowed to set network selection config", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkNotNull(mscsParams, null);
        mLogic.privileged("enableMscs");
    }

    /** :9421 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void disableMscs() {
        mLogic.denyUnlessUid("UID={uid} is not allowed to set network selection config", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("disableMscs");
    }

    /** :9439 IAE flags; isSettingsOrSuw or device owner -> SecurityException [A-1] */
    @Override
    public void setSendDhcpHostnameRestriction(String packageName, int restriction) {
        WifiLogic.checkArgument((restriction & ~WifiManager.FLAG_SEND_DHCP_HOSTNAME_RESTRICTION_OPEN & ~WifiManager.FLAG_SEND_DHCP_HOSTNAME_RESTRICTION_SECURE) == 0, "Unknown dhcp hostname restriction flags: " + restriction);
        mLogic.denyUnlessCalling("Uid {uid} is not allowed to query the global dhcp hostname restriction", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("setSendDhcpHostnameRestriction");
    }

    /** :9466 IAE listener; isSettingsOrSuw or device owner -> SecurityException [A-1] */
    @Override
    public void querySendDhcpHostnameRestriction(String packageName, IIntegerListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.denyUnlessCalling("Uid {uid} is not allowed to query the global dhcp hostname restriction", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("querySendDhcpHostnameRestriction");
    }

    /** :9495 enforceAccessPermission (via isFeatureSupported); aggressive mode unsupported; NPE ssid/package; IAE mode; checkPackage; DO|NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION (uid) -> UnsupportedOperationException / SecurityException [A-1] */
    @Override
    public void setPerSsidRoamingMode(WifiSsid ssid, int roamingMode, String packageName) {
        // isAggressiveRoamingModeSupported() -> isFeatureSupported (:8612-8613): ACCESS_WIFI_STATE first, feature absent
        mLogic.enforceAccessPermission();
        if (roamingMode == WifiManager.ROAMING_MODE_AGGRESSIVE) {
            throw new UnsupportedOperationException("Aggressive roaming mode not supported");
        }
        WifiLogic.checkNotNull(ssid, "ssid cannot be null");
        WifiLogic.checkNotNull(packageName, "packageName cannot be null");
        WifiLogic.checkArgument(roamingMode >= WifiManager.ROAMING_MODE_NONE && roamingMode <= WifiManager.ROAMING_MODE_AGGRESSIVE, "invalid roaming mode: " + roamingMode);
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("Uid={uid} is not allowed to add roaming policies", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("setPerSsidRoamingMode");
    }

    /** :9531 NPE ssid/package; checkPackage; DO|NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void removePerSsidRoamingMode(WifiSsid ssid, String packageName) {
        WifiLogic.checkNotNull(ssid, "ssid cannot be null");
        WifiLogic.checkNotNull(packageName, "packageName cannot be null");
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("Uid={uid} is not allowed to remove roaming policies", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("removePerSsidRoamingMode");
    }

    /** :9559 NPE package/listener; checkPackage; DO|NETWORK_SETTINGS|MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException [A-1] */
    @Override
    public void getPerSsidRoamingModes(String packageName, IMapListener listener) {
        WifiLogic.checkNotNull(packageName, "packageName cannot be null");
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.checkPackage(packageName);
        mLogic.denyUnlessUid("Uid={uid} is not allowed to get roaming policies", WifiLogic.NETWORK_SETTINGS, WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("getPerSsidRoamingModes");
    }

    /** :9593 MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void getTwtCapabilities(ITwtCapabilitiesListener listener, Bundle extras) {
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.privileged("getTwtCapabilities");
    }

    /** :9615 IAE callback/request; MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void setupTwtSession(TwtRequest twtRequest, ITwtCallback callback, Bundle extras) {
        WifiLogic.checkArgument(callback != null, "Callback should not be null");
        WifiLogic.checkArgument(twtRequest != null, "twtRequest should not be null");
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("setupTwtSession");
    }

    /** :9653 IAE listener; MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void getStatsTwtSession(int sessionId, ITwtStatsListener listener, Bundle extras) {
        WifiLogic.checkArgument(listener != null, "Callback should not be null");
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("getStatsTwtSession");
    }

    /** :9677 MANAGE_WIFI_NETWORK_SELECTION -> SecurityException [A-1] */
    @Override
    public void teardownTwtSession(int sessionId, Bundle extras) {
        mLogic.enforceAnyPermissionOf(WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        mLogic.privileged("teardownTwtSession");
    }

    /** :9696 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void setD2dAllowedWhenInfraStaDisabled(boolean isAllowed) {
        mLogic.denyUnlessCalling("Uid {uid} is not allowed to set d2d allowed when infra Sta is disabled", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("setD2dAllowedWhenInfraStaDisabled");
    }

    /** :9712 IAE listener -> listener.onResult(false) (D2D_ALLOWED_WHEN_INFRA_STA_DISABLED default) [A-1] */
    @Override
    public void queryD2dAllowedWhenInfraStaDisabled(IBooleanListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        try {
            listener.onResult(false);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "queryD2dAllowedWhenInfraStaDisabled: remote exception -- " + e);
        }
    }

    /** :6733 enforceNetworkSettingsPermission; IAE listener -> SecurityException [A-1] */
    @Override
    public void retrieveWifiBackupData(IByteArrayListener listener) {
        mLogic.enforceNetworkSettingsPermission();
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.privileged("retrieveWifiBackupData");
    }

    /** :6759 enforceNetworkSettingsPermission -> SecurityException [A-1] */
    @Override
    public void restoreWifiBackupData(byte[] data) {
        mLogic.enforceNetworkSettingsPermission();
        mLogic.privileged("restoreWifiBackupData");
    }

    /** :8606 enforceAccessPermission (via isFeatureSupported(WIFI_FEATURE_PNO), :8607) -> false (sw PNO off, no background scan, no PNO feature) [A-1] */
    @Override
    public boolean isPnoSupported() {
        mLogic.enforceAccessPermission();
        return false;
    }

    /** :9733 IAE extras/combinations; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setAutojoinDisallowedSecurityTypes(int restrictions, Bundle extras) {
        WifiLogic.checkArgument(extras != null, "extras cannot be null");
        WifiLogic.checkArgument(!((restrictions & (0x1 << WifiInfo.SECURITY_TYPE_OPEN)) == 0 && (restrictions & (0x1 << WifiInfo.SECURITY_TYPE_OWE)) != 0), "Restricting OWE but not OPEN is not allowed");
        WifiLogic.checkArgument(!((restrictions & (0x1 << WifiInfo.SECURITY_TYPE_PSK)) == 0 && (restrictions & (0x1 << WifiInfo.SECURITY_TYPE_SAE)) != 0), "Restricting SAE but not PSK is not allowed");
        WifiLogic.checkArgument(!((restrictions & (0x1 << WifiInfo.SECURITY_TYPE_EAP)) == 0 && (restrictions & (0x1 << WifiInfo.SECURITY_TYPE_EAP_WPA3_ENTERPRISE)) != 0), "Restricting EAP_WPA3_ENTERPRISE but not EAP is not allowed");
        mLogic.denyUnlessUid("Uid={uid} is not allowed to set AutoJoinRestrictionSecurityTypes", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setAutojoinDisallowedSecurityTypes");
    }

    /** :9777 IAE listener/extras; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void getAutojoinDisallowedSecurityTypes(IIntegerListener listener, Bundle extras) {
        WifiLogic.checkArgument(listener != null, "listener cannot be null");
        WifiLogic.checkArgument(extras != null, "extras cannot be null");
        mLogic.denyUnlessUid("Uid={uid} is not allowed to get AutoJoinRestrictionSecurityTypes", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("getAutojoinDisallowedSecurityTypes");
    }

    /** :9812 NPE option; checkPackage; CHANGE_WIFI_STATE (throws) -> void (Wi-Fi not enabled) [A-1] */
    @Override
    public void disallowCurrentSuggestedNetwork(BlockingOption option, String packageName) {
        WifiLogic.checkNotNull(option, "blockingOption cannot be null");
        mLogic.checkPackage(packageName);
        mLogic.requireChangePermission(packageName);
        // mActiveModeWarden.getWifiState() != WIFI_STATE_ENABLED: return (:9824-9826)
    }

    /** :8391 IAE listener; WIFI_UPDATE_USABILITY_STATS_SCORE -> SecurityException [A-1] */
    @Override
    public void storeCapturedData(int triggerType, boolean isFullCapture, long triggerStartTimeMillis, long triggerStopTimeMillis, IIntegerListener listener) {
        WifiLogic.checkArgument(listener != null, "listener should not be null");
        mLogic.enforce(WifiLogic.WIFI_UPDATE_USABILITY_STATS_SCORE);
        mLogic.privileged("storeCapturedData");
    }

    /** :4240 IAE negatives; MANAGE_WIFI_NETWORK_SELECTION|NETWORK_SETTINGS (uid) -> SecurityException [A-1] */
    @Override
    public void setScreenOffScanSchedule(int movingScanInterval, int stationaryScanInterval, int scanIterations, int scanMultiplier) {
        WifiLogic.checkArgument(movingScanInterval >= 0 && stationaryScanInterval >= 0 && scanIterations >= 0 && scanMultiplier >= 0, "Scan intervals and iterations should be non-negative");
        mLogic.denyUnlessUid("Uid={uid}, is not allowed to set PNO scan schedule", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS);
        mLogic.privileged("setScreenOffScanSchedule");
    }

    /** :9840 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException (false past it: USD unsupported) [A-1] */
    @Override
    public boolean isUsdSubscriberSupported() {
        mLogic.denyUnlessUid("App not allowed to use USD (uid = {uid})", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        return false;
    }

    /** :9858 MANAGE_WIFI_NETWORK_SELECTION (uid) -> SecurityException (false past it: USD unsupported) [A-1] */
    @Override
    public boolean isUsdPublisherSupported() {
        mLogic.denyUnlessUid("App not allowed to use USD (uid = {uid})", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION);
        return false;
    }

    /** :9880 NPE listener/extras; READ_WIFI_CREDENTIAL -> SecurityException [A-1] */
    @Override
    public void queryPrivilegedConfiguredNetworks(IPrivilegedConfiguredNetworksListener listener, Bundle extras) {
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        WifiLogic.checkNotNull(extras, "extras cannot be null");
        mLogic.enforceReadCredentialPermission();
        mLogic.privileged("queryPrivilegedConfiguredNetworks");
    }

    /** :9913 IAE netId; NETWORK_SETTINGS|NETWORK_SETUP_WIZARD (uid) -> SecurityException [A-1] */
    @Override
    public void refreshMacRandomization(int netId) {
        WifiLogic.checkArgument(netId >= 0, "networkId cannot be negative");
        mLogic.denyUnlessUid("Uid={uid} is not allowed to refreshMacRandomization", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("refreshMacRandomization");
    }

    /** :9936 isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void setOpenNetworkNotifierEnabled(boolean enable) {
        mLogic.denyUnlessCalling("Uid {uid} is not allowed to set open network notifier", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("setOpenNetworkNotifierEnabled");
    }

    /** :9955 NPE listener; isSettingsOrSuw -> SecurityException [A-1] */
    @Override
    public void isOpenNetworkNotifierEnabled(IBooleanListener listener) {
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.denyUnlessCalling("Uid {uid} is not allowed to get open network notifier", WifiLogic.NETWORK_SETTINGS, WifiLogic.NETWORK_SETUP_WIZARD);
        mLogic.privileged("isOpenNetworkNotifierEnabled");
    }

    /** :9977 NPE listener; MANAGE_WIFI_INTERFACES (uid) -> SecurityException [A-1] */
    @Override
    public void getSupportedInterfaceNames(IListListener listener) {
        WifiLogic.checkNotNull(listener, "listener cannot be null");
        mLogic.denyUnlessUid("Uid={uid} is not allowed to manage wifi interfaces", WifiLogic.MANAGE_WIFI_INTERFACES);
        mLogic.privileged("getSupportedInterfaceNames");
    }

    // ============================== platform side ==============================

    /** Any context with this process's PackageManager: the lookups are by name, uid and pid. */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at == null ? null : at.getSystemContext();
    }

    private static final class AndroidHost implements WifiLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int callingPid() {
            return Binder.getCallingPid();
        }

        @Override
        public int packageUidAsUser(String packageName, int userId) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, userId);
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public int targetSdkVersion(String packageName, int userId) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager()
                        .getApplicationInfoAsUser(packageName, 0, UserHandle.of(userId)).targetSdkVersion;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean hasPermission(String permission, int pid, int uid) {
            Context ctx = context();
            return ctx != null && ctx.checkPermission(permission, pid, uid) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException((message != null ? message + ": " : "") + "Neither user "
                        + Binder.getCallingUid() + " nor current process has " + permission + ".");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public int noteOp(String op, int uid, String packageName, String featureId, String message) {
            Context ctx = context();
            AppOpsManager ops = ctx == null ? null : ctx.getSystemService(AppOpsManager.class);
            if (ops == null) return AppOpsManager.MODE_ERRORED;
            return ops.noteOpNoThrow(op, uid, packageName, featureId, message);
        }

        @Override
        public int checkOp(String op, int uid, String packageName) {
            Context ctx = context();
            AppOpsManager ops = ctx == null ? null : ctx.getSystemService(AppOpsManager.class);
            if (ops == null) return AppOpsManager.MODE_ERRORED;
            return ops.unsafeCheckOpNoThrow(op, uid, packageName);
        }

        @Override
        public boolean isLocationEnabled() {
            Context ctx = context();
            LocationManager lm = ctx == null ? null : ctx.getSystemService(LocationManager.class);
            if (lm == null) return false;   // WifiPermissionsUtil.isLocationModeEnabled: no manager -> false
            try {
                return lm.isLocationEnabled();
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "location switch unreadable: " + e);
                return false;
            }
        }

        @Override
        public boolean isSystemApp(String packageName, int uid) {
            Context ctx = context();
            if (packageName == null || ctx == null) return false;
            try {
                ApplicationInfo info = ctx.getPackageManager().getApplicationInfoAsUser(packageName, 0,
                        UserHandle.getUserHandleForUid(uid));
                return (info.flags & (ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP)) != 0;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return false;
            }
        }

        @Override
        public boolean isSignedWithPlatformKey(int uid) {
            Context ctx = context();
            if (ctx == null) return false;
            try {
                return ctx.getPackageManager().checkSignatures(uid, Process.SYSTEM_UID)
                        == PackageManager.SIGNATURE_MATCH;
            } catch (RuntimeException e) {
                return false;
            }
        }

        @Override
        public void log(String line) {
            AdapterLog.i(TAG, line);
        }

        @Override
        public void partial(String line) {
            AdapterLog.partial(TAG, line);
        }
    }
}
