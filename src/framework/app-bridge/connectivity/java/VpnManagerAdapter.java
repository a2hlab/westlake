/*
 * VpnManagerAdapter.java
 *
 * Adapter implementation of IVpnManager (Context.VPN_MANAGEMENT_SERVICE =
 * "vpn_management").
 *
 * VpnService.prepare(Context) calls IVpnManager.prepareVpn(pkg, null, userId)
 * without a null guard on the binder from ServiceManager.getService("vpn_management").
 * Returning false from prepareVpn() honestly reports that VPN consent has not
 * been granted, so VpnService.prepare() returns Android's standard VPN consent
 * Intent (com.android.vpndialogs/.ConfirmDialog) instead of throwing NPE.
 */
package adapter.connectivity;

import android.net.IVpnManager;
import android.net.Network;
import android.net.VpnProfileState;
import android.os.ParcelFileDescriptor;
import com.android.internal.net.LegacyVpnInfo;
import com.android.internal.net.VpnConfig;
import com.android.internal.net.VpnProfile;

import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public final class VpnManagerAdapter extends IVpnManager.Stub {

    private static volatile VpnManagerAdapter sInstance;

    public static VpnManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (VpnManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new VpnManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final Map<String, byte[]> mProfileStore = new ConcurrentHashMap<>();

    private VpnManagerAdapter() {
    }

    @Override
    public boolean prepareVpn(String oldPackage, String newPackage, int userId) {
        // Honest baseline: no app currently holds VPN consent on OH.
        return false;
    }

    @Override
    public void setVpnPackageAuthorization(String packageName, int userId, int vpnType) {
    }

    @Override
    public ParcelFileDescriptor establishVpn(VpnConfig config) {
        return null;
    }

    @Override
    public boolean addVpnAddress(String address, int prefixLength) {
        return false;
    }

    @Override
    public boolean removeVpnAddress(String address, int prefixLength) {
        return false;
    }

    @Override
    public boolean setUnderlyingNetworksForVpn(Network[] networks) {
        return false;
    }

    @Override
    public boolean provisionVpnProfile(VpnProfile profile, String packageName) {
        return false;
    }

    @Override
    public void deleteVpnProfile(String packageName) {
    }

    @Override
    public String startVpnProfile(String packageName) {
        return null;
    }

    @Override
    public void stopVpnProfile(String packageName) {
    }

    @Override
    public VpnProfileState getProvisionedVpnProfileState(String packageName) {
        return null;
    }

    @Override
    public void startLegacyVpn(VpnProfile profile) {
    }

    @Override
    public LegacyVpnInfo getLegacyVpnInfo(int userId) {
        return null;
    }

    @Override
    public VpnConfig getVpnConfig(int userId) {
        return null;
    }

    @Override
    public boolean updateLockdownVpn() {
        return false;
    }

    @Override
    public boolean isAlwaysOnVpnPackageSupported(int userId, String packageName) {
        return false;
    }

    @Override
    public boolean setAlwaysOnVpnPackage(int userId, String packageName, boolean lockdown,
            List<String> lockdownAllowlist) {
        return false;
    }

    @Override
    public String getAlwaysOnVpnPackage(int userId) {
        return null;
    }

    @Override
    public boolean isVpnLockdownEnabled(int userId) {
        return false;
    }

    @Override
    public List<String> getVpnLockdownAllowlist(int userId) {
        return Collections.emptyList();
    }

    @Override
    public boolean setAppExclusionList(int userId, String vpnPackage, List<String> excludedApps) {
        return false;
    }

    @Override
    public List<String> getAppExclusionList(int userId, String vpnPackage) {
        return Collections.emptyList();
    }

    @Override
    public boolean isCallerCurrentAlwaysOnVpnApp() {
        return false;
    }

    @Override
    public boolean isCallerCurrentAlwaysOnVpnLockdownApp() {
        return false;
    }

    @Override
    public byte[] getFromVpnProfileStore(String name) {
        return name == null ? null : mProfileStore.get(name);
    }

    @Override
    public boolean putIntoVpnProfileStore(String name, byte[] blob) {
        if (name == null || blob == null) return false;
        mProfileStore.put(name, blob.clone());
        return true;
    }

    @Override
    public boolean removeFromVpnProfileStore(String name) {
        return name != null && mProfileStore.remove(name) != null;
    }

    @Override
    public String[] listFromVpnProfileStore(String prefix) {
        if (prefix == null) {
            return mProfileStore.keySet().toArray(new String[0]);
        }
        return mProfileStore.keySet().stream()
                .filter(k -> k.startsWith(prefix))
                .toArray(String[]::new);
    }

    @Override
    public void factoryReset() {
        mProfileStore.clear();
    }
}
