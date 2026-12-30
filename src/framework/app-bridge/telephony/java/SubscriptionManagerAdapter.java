/*
 * SubscriptionManagerAdapter.java
 *
 * ISub binder adapter for the Android "isub" service (SubscriptionManager).
 *
 * TelephonyManagerAdapter ("phone"), PhoneSubInfoAdapter ("iphonesubinfo"), and
 * TelephonyRegistryAdapter ("telephony.registry") are already routed in
 * OHServiceManager; leaving "isub" unrouted logged 130+ warnings per test suite
 * ("OHServiceManager: getService(\"isub\") -> null (no adapter route)") across
 * YouTube, WhatsApp, Klook, Trip.com, and telecom/ad SDKs.
 *
 * Implements AOSP 17's honest 0-SIM-card contract:
 *   - Subscription list queries return Collections.emptyList() (never null);
 *   - Active sub ID list returns an empty int[0], counts return 0;
 *   - Default/active/slot/phone ID lookups return SubscriptionManager.INVALID_* (-1);
 *   - Phone number lookups return "";
 *   - Boolean membership/capability checks return false;
 *   - Privileged write/backup/default-mutator operations fail closed with
 *     AdapterLog.systemOnly (SecurityException), as AOSP SubscriptionManagerService
 *     rejects ordinary apps lacking MODIFY_PHONE_STATE / WRITE_EMBEDDED_SUBSCRIPTIONS.
 */
package adapter.telephony;

import adapter.core.AdapterLog;
import android.os.ParcelUuid;
import android.os.RemoteException;
import android.os.UserHandle;
import android.telephony.SubscriptionInfo;
import android.telephony.SubscriptionManager;
import android.telephony.SubscriptionPlan;
import com.android.internal.telephony.ISetOpportunisticDataCallback;
import com.android.internal.telephony.ISub;

import java.util.Collections;
import java.util.List;

// Direct 'implements ISub' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class SubscriptionManagerAdapter extends ISub.Stub implements ISub {

    private static final String TAG = "OH_ISubAdapter";
    private static final int[] EMPTY_INT_ARRAY = new int[0];
    private static final SubscriptionPlan[] EMPTY_PLANS = new SubscriptionPlan[0];

    private static volatile SubscriptionManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static SubscriptionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (SubscriptionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new SubscriptionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private SubscriptionManagerAdapter() {
        AdapterLog.i(TAG, "created (routes \"isub\"; AOSP 17 0-SIM subscription contract)");
    }

    // ------------------------------------------------------------------ 0-SIM read queries

    @Override
    public List<SubscriptionInfo> getAllSubInfoList(String callingPackage, String callingFeatureId)
            throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getActiveSubscriptionInfoList(String callingPackage,
            String callingFeatureId, boolean isForAllProfiles) throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getAvailableSubscriptionInfoList(String callingPackage,
            String callingFeatureId) throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getAccessibleSubscriptionInfoList(String callingPackage)
            throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getOpportunisticSubscriptions(String callingPackage,
            String callingFeatureId) throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getSubscriptionsInGroup(ParcelUuid groupUuid,
            String callingPackage, String callingFeatureId) throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public List<SubscriptionInfo> getSubscriptionInfoListAssociatedWithUser(UserHandle userHandle)
            throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public SubscriptionInfo getActiveSubscriptionInfo(int subId, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return null;
    }

    @Override
    public SubscriptionInfo getActiveSubscriptionInfoForIccId(String iccId, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return null;
    }

    @Override
    public SubscriptionInfo getActiveSubscriptionInfoForSimSlotIndex(int slotIndex,
            String callingPackage, String callingFeatureId) throws RemoteException {
        return null;
    }

    @Override
    public int getActiveSubInfoCount(String callingPackage, String callingFeatureId,
            boolean isForAllProfiles) throws RemoteException {
        return 0;
    }

    @Override
    public int getActiveSubInfoCountMax() throws RemoteException {
        return 0;
    }

    @Override
    public int[] getActiveSubIdList(boolean visibleOnly) throws RemoteException {
        return EMPTY_INT_ARRAY;
    }

    @Override
    public int getDefaultSubId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultSubIdAsUser(int userId) throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultDataSubId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultVoiceSubId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultVoiceSubIdAsUser(int userId) throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultSmsSubId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getDefaultSmsSubIdAsUser(int userId) throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getActiveDataSubscriptionId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getPreferredDataSubscriptionId() throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getEnabledSubscriptionId(int slotIndex) throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getSubId(int slotIndex) throws RemoteException {
        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;
    }

    @Override
    public int getPhoneId(int subId) throws RemoteException {
        return SubscriptionManager.INVALID_PHONE_INDEX;
    }

    @Override
    public int getSlotIndex(int subId) throws RemoteException {
        return SubscriptionManager.INVALID_SIM_SLOT_INDEX;
    }

    @Override
    public boolean isActiveSubId(int subId, String callingPackage, String callingFeatureId)
            throws RemoteException {
        return false;
    }

    @Override
    public boolean isSubscriptionEnabled(int subId) throws RemoteException {
        return false;
    }

    @Override
    public boolean isSubscriptionAssociatedWithCallingUser(int subId, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return false;
    }

    @Override
    public boolean isSubscriptionAssociatedWithUser(int subId, UserHandle userHandle)
            throws RemoteException {
        return false;
    }

    @Override
    public boolean canDisablePhysicalSubscription() throws RemoteException {
        return false;
    }

    @Override
    public boolean canManageSubscriptionAsUser(SubscriptionInfo info, String packageName,
            UserHandle user) throws RemoteException {
        return false;
    }

    @Override
    public String getPhoneNumber(int subId, int source, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return "";
    }

    @Override
    public String getPhoneNumberFromFirstAvailableSource(int subId, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return "";
    }

    @Override
    public String getLastKnownPhoneNumberFromFirstAvailableSource(int subId, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return "";
    }

    @Override
    public String getSubscriptionProperty(int subId, String propKey, String callingPackage,
            String callingFeatureId) throws RemoteException {
        return null;
    }

    @Override
    public UserHandle getSubscriptionUserHandle(int subId) throws RemoteException {
        return null;
    }

    @Override
    public SubscriptionPlan[] getEnrollableSubscriptionPlans(int subId, String callingPackage)
            throws RemoteException {
        return EMPTY_PLANS;
    }

    @Override
    public String getEnrollableSubscriptionPlansOwner(int subId) throws RemoteException {
        return null;
    }

    // ------------------------------------------------------------------ privileged/system mutators

    @Override
    public int addSubInfo(String uniqueId, String displayName, int slotIndex, int subscriptionType)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "addSubInfo");
    }

    @Override
    public boolean removeSubInfo(String uniqueId, int subscriptionType) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removeSubInfo");
    }

    @Override
    public void addSubscriptionsIntoGroup(int[] subIdList, ParcelUuid groupUuid,
            String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "addSubscriptionsIntoGroup");
    }

    @Override
    public ParcelUuid createSubscriptionGroup(int[] subIdList, String callingPackage)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "createSubscriptionGroup");
    }

    @Override
    public void removeSubscriptionsFromGroup(int[] subIdList, ParcelUuid groupUuid,
            String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removeSubscriptionsFromGroup");
    }

    @Override
    public void setGroupOwner(int subId, String groupOwner) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setGroupOwner");
    }

    @Override
    public int setIconTint(int tint, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setIconTint");
    }

    @Override
    public int setDisplayNameUsingSrc(String displayName, int subId, int nameSource)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDisplayNameUsingSrc");
    }

    @Override
    public int setDisplayNumber(String number, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDisplayNumber");
    }

    @Override
    public int setDataRoaming(int roaming, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDataRoaming");
    }

    @Override
    public void setDefaultDataSubId(int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDefaultDataSubId");
    }

    @Override
    public void setDefaultVoiceSubId(int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDefaultVoiceSubId");
    }

    @Override
    public void setDefaultSmsSubId(int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDefaultSmsSubId");
    }

    @Override
    public int setOpportunistic(boolean opportunistic, int subId, String callingPackage)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setOpportunistic");
    }

    @Override
    public void setPhoneNumber(int subId, int source, String number, String callingPackage,
            String callingFeatureId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPhoneNumber");
    }

    @Override
    public void setPreferredDataSubscriptionId(int subId, boolean needValidation,
            ISetOpportunisticDataCallback callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPreferredDataSubscriptionId");
    }

    @Override
    public void setSubscriptionProperty(int subId, String propKey, String propValue)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSubscriptionProperty");
    }

    @Override
    public int setSubscriptionUserHandle(UserHandle userHandle, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSubscriptionUserHandle");
    }

    @Override
    public void setTransferStatus(int subId, int status) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setTransferStatus");
    }

    @Override
    public void setUiccApplicationsEnabled(boolean enabled, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setUiccApplicationsEnabled");
    }

    @Override
    public int setUsageSetting(int usageSetting, int subId, String callingPackage)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setUsageSetting");
    }

    @Override
    public int setDeviceToDeviceStatusSharing(int sharing, int subId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceToDeviceStatusSharing");
    }

    @Override
    public int setDeviceToDeviceStatusSharingContacts(String contacts, int subId)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceToDeviceStatusSharingContacts");
    }

    @Override
    public void setEnrollableSubscriptionPlans(int subId, SubscriptionPlan[] plans,
            long expirationDurationMillis, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setEnrollableSubscriptionPlans");
    }

    @Override
    public void requestEmbeddedSubscriptionInfoListRefresh(int cardId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "requestEmbeddedSubscriptionInfoListRefresh");
    }

    @Override
    public byte[] getAllPlatformManagedPinsForBackup() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAllPlatformManagedPinsForBackup");
    }

    @Override
    public void restoreAllSimSpecificSettingsFromBackup(byte[] data) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "restoreAllSimSpecificSettingsFromBackup");
    }

    @Override
    public void restorePlatformManagedSimPins(byte[] data) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "restorePlatformManagedSimPins");
    }
}
