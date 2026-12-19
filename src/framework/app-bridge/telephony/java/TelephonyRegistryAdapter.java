/*
 * TelephonyRegistryAdapter.java
 *
 * ITelephonyRegistry adapter for the "telephony.registry" service
 * (Context.TELEPHONY_REGISTRY_SERVICE).  AOSP serves it from TelephonyRegistry in
 * system_server; here it is served in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("telephony.registry").  AOSP 17
 * TelephonyRegistryManager caches ITelephonyRegistry.Stub.asInterface(
 * ServiceManager.getService("telephony.registry")) in a static and calls it without a null
 * check; while unrouted, TelephonyManager.registerTelephonyCallback / listen died with an NPE
 * on ITelephonyRegistry.listenWithEventList (TelephonyRegistryManager.listenFromCallback:323):
 * memeandsticker (Flurry FlurryContentProvider.onCreate), ofcaspeedtest (samknows
 * TelephonyDisplayInfoRegister in BaseApplication), tencent.mm (mars NetworkSignalUtil on
 * [GT]HotPool).
 *
 * Design: doc/design/sub-service/telephony_registry_adapter_design_v3.html
 *
 * Behaviour is TelephonyRegistryLogic's (AOSP 17 TelephonyRegistry for an app caller on a
 * device with 0 active modems and no subscription); this class is the binder surface and the
 * Android side of TelephonyRegistryLogic.Host:
 *  - caller: Binder.getCallingUid / getCallingPid (the app itself for an in-process call);
 *  - AppOpsManager.checkPackage: PackageManager.getPackageUidAsUser compared with the uid;
 *  - permissions: Context.check/enforceCallingOrSelfPermission (ActivityManagerAdapter: OH
 *    mapping, requested normal permissions granted per R-ADP-060);
 *  - app-ops: AppOpsManager.noteOpNoThrow (AppOpsManagerAdapter); location switch:
 *    LocationManager.isLocationEnabledForUser (LocationManagerAdapter);
 *  - callback identity: IInterface.asBinder().
 * No callback is ever invoked: on this device AOSP reports no initial state (invalid phoneId)
 * and no event (no phone process), so there is nothing to dispatch.  The callbacks are
 * oneway interfaces; a future modem bridge must dispatch them off the caller's thread.
 */
package adapter.telephony;

import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.os.Binder;
import android.os.IInterface;
import android.os.UserHandle;
import android.telephony.BarringInfo;
import android.telephony.CallQuality;
import android.telephony.CellIdentity;
import android.telephony.CellInfo;
import android.telephony.CellularIdentifierDisclosure;
import android.telephony.LinkCapacityEstimate;
import android.telephony.NetworkSecurityEvent;
import android.telephony.PhoneCapability;
import android.telephony.PhysicalChannelConfig;
import android.telephony.PreciseDataConnectionState;
import android.telephony.SecurityAlgorithmUpdate;
import android.telephony.ServiceState;
import android.telephony.SignalStrength;
import android.telephony.TelephonyDisplayInfo;
import android.telephony.emergency.EmergencyNumber;
import android.telephony.ims.ImsReasonInfo;
import android.telephony.ims.MediaQualityStatus;
import android.telephony.satellite.NtnSignalStrength;

import com.android.internal.telephony.ICarrierConfigChangeListener;
import com.android.internal.telephony.ICarrierPrivilegesCallback;
import com.android.internal.telephony.IOnSubscriptionsChangedListener;
import com.android.internal.telephony.IPhoneStateListener;
import com.android.internal.telephony.ISatelliteStateChangeListener;
import com.android.internal.telephony.ITelephonyRegistry;

import adapter.core.AdapterLog;

import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class TelephonyRegistryAdapter extends ITelephonyRegistry.Stub implements ITelephonyRegistry {

    private static final String TAG = "OH_TelephonyRegistry";

    private static volatile TelephonyRegistryAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static TelephonyRegistryAdapter getInstance() {
        if (sInstance == null) {
            synchronized (TelephonyRegistryAdapter.class) {
                if (sInstance == null) {
                    sInstance = new TelephonyRegistryAdapter();
                }
            }
        }
        return sInstance;
    }

    private final TelephonyRegistryLogic mLogic = new TelephonyRegistryLogic(new AndroidHost());

    private TelephonyRegistryAdapter() {
        AdapterLog.i(TAG, "created (route \"telephony.registry\"; AOSP TelephonyRegistry logic in-process, "
                + "0 active modems)");
    }

    // ------------------------------------------------------------------ registrations

    @Override
    public void addOnSubscriptionsChangedListener(String pkg, String featureId,
            IOnSubscriptionsChangedListener callback) {
        mLogic.addOnSubscriptionsChangedListener(pkg, featureId, callback);
    }

    @Override
    public void addOnOpportunisticSubscriptionsChangedListener(String pkg, String featureId,
            IOnSubscriptionsChangedListener callback) {
        mLogic.addOnOpportunisticSubscriptionsChangedListener(pkg, featureId, callback);
    }

    @Override
    public void removeOnSubscriptionsChangedListener(String pkg, IOnSubscriptionsChangedListener callback) {
        mLogic.removeOnSubscriptionsChangedListener(pkg, callback);
    }

    @Override
    public void listenWithEventList(boolean renounceFineLocationAccess, boolean renounceCoarseLocationAccess,
            int subId, String pkg, String featureId, IPhoneStateListener callback, int[] events,
            boolean notifyNow) {
        mLogic.listenWithEventList(renounceFineLocationAccess, renounceCoarseLocationAccess, subId, pkg,
                featureId, callback, events, notifyNow);
    }

    @Override
    public void addCarrierPrivilegesCallback(int phoneId, ICarrierPrivilegesCallback callback, String pkg,
            String featureId) {
        mLogic.addCarrierPrivilegesCallback(phoneId, callback, pkg, featureId);
    }

    @Override
    public void removeCarrierPrivilegesCallback(ICarrierPrivilegesCallback callback, String pkg) {
        mLogic.removeCarrierPrivilegesCallback(callback, pkg);
    }

    @Override
    public void addCarrierConfigChangeListener(ICarrierConfigChangeListener listener, String pkg,
            String featureId) {
        mLogic.addCarrierConfigChangeListener(listener, pkg, featureId);
    }

    @Override
    public void removeCarrierConfigChangeListener(ICarrierConfigChangeListener listener, String pkg) {
        mLogic.removeCarrierConfigChangeListener(listener, pkg);
    }

    @Override
    public void addSatelliteStateChangeListener(ISatelliteStateChangeListener listener, String pkg,
            String featureId) {
        mLogic.addSatelliteStateChangeListener(listener, pkg, featureId);
    }

    @Override
    public void removeSatelliteStateChangeListener(ISatelliteStateChangeListener listener, String pkg) {
        mLogic.removeSatelliteStateChangeListener(listener, pkg);
    }

    // ------------------------------------------------------------------ notify* with their own AOSP checks

    @Override
    public void notifyCarrierNetworkChange(boolean active) {
        mLogic.notifyCarrierNetworkChange();
    }

    @Override
    public void notifyCarrierNetworkChangeForPhoneAndSubId(int phoneId, int subId, boolean active) {
        mLogic.notifyCarrierNetworkChangeForPhoneAndSubId(subId);
    }

    @Override
    public void notifyCarrierConfigChanged(int phoneId, int subId, int carrierId, int specificCarrierId) {
        mLogic.notifyCarrierConfigChanged(phoneId);
    }

    @Override
    public void notifySatellitePurchaseModeChanged(int subId, boolean inProgress, int purchaseModeState) {
        mLogic.notifySatellitePurchaseModeChanged(subId);
    }

    // ------------------------------------------------------------------ notify*: checkNotifyPermission(<AOSP string>)

    @Override
    public void notifyCallStateForAllSubs(int state, String incomingNumber) {
        mLogic.notify("notifyCallState()");
    }

    @Override
    public void notifyCallState(int phoneId, int subId, int state, String incomingNumber) {
        mLogic.notify("notifyCallState()");
    }

    @Override
    public void notifyServiceStateForPhoneId(int phoneId, int subId, ServiceState state) {
        mLogic.notify("notifyServiceState()");
    }

    @Override
    public void notifySignalStrengthForPhoneId(int phoneId, int subId, SignalStrength signalStrength) {
        mLogic.notify("notifySignalStrength()");
    }

    @Override
    public void notifyMessageWaitingChangedForPhoneId(int phoneId, int subId, boolean mwi) {
        mLogic.notify("notifyMessageWaitingChanged()");
    }

    @Override
    public void notifyCallForwardingChanged(boolean cfi) {
        mLogic.notify("notifyCallForwardingChanged()");
    }

    @Override
    public void notifyCallForwardingChangedForSubscriber(int subId, boolean cfi) {
        mLogic.notify("notifyCallForwardingChanged()");
    }

    @Override
    public void notifyDataActivityForSubscriber(int subId, int state) {
        mLogic.notify("notifyDataActivity()");
    }

    @Override
    public void notifyDataActivityForSubscriberWithSlot(int phoneId, int subId, int state) {
        mLogic.notify("notifyDataActivityWithSlot()");
    }

    @Override
    public void notifyDataConnectionForSubscriber(int phoneId, int subId, PreciseDataConnectionState preciseState) {
        mLogic.notify("notifyDataConnection()");
    }

    @Override
    public void notifyCellLocationForSubscriber(int subId, CellIdentity cellLocation) {
        mLogic.notify("notifyCellLocation()");
    }

    @Override
    public void notifyCellInfo(List<CellInfo> cellInfo) {
        mLogic.notify("notifyCellInfoForSubscriber()");
    }

    @Override
    public void notifyPreciseCallState(int phoneId, int subId, int[] callStates, String[] imsCallIds, int[] imsCallServiceTypes, int[] imsCallTypes) {
        mLogic.notify("notifyPreciseCallState()");
    }

    @Override
    public void notifyDisconnectCause(int phoneId, int subId, int disconnectCause, int preciseDisconnectCause) {
        mLogic.notify("notifyDisconnectCause()");
    }

    @Override
    public void notifyCellInfoForSubscriber(int subId, List<CellInfo> cellInfo) {
        mLogic.notify("notifyCellInfoForSubscriber()");
    }

    @Override
    public void notifySrvccStateChanged(int subId, int lteState) {
        mLogic.notify("notifySrvccStateChanged()");
    }

    @Override
    public void notifySimActivationStateChangedForPhoneId(int phoneId, int subId, int activationState, int activationType) {
        mLogic.notify("notifySimActivationState()");
    }

    @Override
    public void notifyOemHookRawEventForSubscriber(int phoneId, int subId, byte[] rawData) {
        mLogic.notify("notifyOemHookRawEventForSubscriber");
    }

    @Override
    public void notifySubscriptionInfoChanged() {
        mLogic.notify("notifySubscriptionInfoChanged()");
    }

    @Override
    public void notifyOpportunisticSubscriptionInfoChanged() {
        mLogic.notify("notifyOpportunisticSubscriptionInfoChanged()");
    }

    @Override
    public void notifyUserMobileDataStateChangedForPhoneId(int phoneId, int subId, boolean state) {
        mLogic.notify("notifyUserMobileDataStateChanged()");
    }

    @Override
    public void notifyDisplayInfoChanged(int slotIndex, int subId, TelephonyDisplayInfo telephonyDisplayInfo) {
        mLogic.notify("notifyDisplayInfoChanged()");
    }

    @Override
    public void notifyPhoneCapabilityChanged(PhoneCapability capability) {
        mLogic.notify("notifyPhoneCapabilityChanged()");
    }

    @Override
    public void notifyActiveDataSubIdChanged(int activeDataSubId) {
        mLogic.notify("notifyActiveDataSubIdChanged()");
    }

    @Override
    public void notifyRadioPowerStateChanged(int phoneId, int subId, int state) {
        mLogic.notify("notifyRadioPowerStateChanged()");
    }

    @Override
    public void notifyEmergencyNumberList(int phoneId, int subId) {
        mLogic.notify("notifyEmergencyNumberList()");
    }

    @Override
    public void notifyOutgoingEmergencyCall(int phoneId, int subId, EmergencyNumber emergencyNumber) {
        mLogic.notify("notifyOutgoingEmergencyCall()");
    }

    @Override
    public void notifyOutgoingEmergencySms(int phoneId, int subId, EmergencyNumber emergencyNumber) {
        mLogic.notify("notifyOutgoingEmergencySms()");
    }

    @Override
    public void notifyCallQualityChanged(CallQuality callQuality, int phoneId, int subId, int callNetworkType) {
        mLogic.notify("notifyCallQualityChanged()");
    }

    @Override
    public void notifyMediaQualityStatusChanged(int phoneId, int subId, MediaQualityStatus status) {
        mLogic.notify("notifyMediaQualityStatusChanged()");
    }

    @Override
    public void notifyImsDisconnectCause(int subId, ImsReasonInfo imsReasonInfo) {
        mLogic.notify("notifyImsCallDisconnectCause()");
    }

    @Override
    public void notifyRegistrationFailed(int slotIndex, int subId, CellIdentity cellIdentity, String chosenPlmn, int domain, int causeCode, int additionalCauseCode) {
        mLogic.notify("notifyRegistrationFailed()");
    }

    @Override
    public void notifyBarringInfoChanged(int slotIndex, int subId, BarringInfo barringInfo) {
        mLogic.notify("notifyBarringInfo()");
    }

    @Override
    public void notifyPhysicalChannelConfigForSubscriber(int phoneId, int subId, List<PhysicalChannelConfig> configs) {
        mLogic.notify("notifyPhysicalChannelConfig()");
    }

    @Override
    public void notifyDataEnabled(int phoneId, int subId, boolean enabled, int reason) {
        mLogic.notify("notifyDataEnabled()");
    }

    @Override
    public void notifyAllowedNetworkTypesChanged(int phoneId, int subId, int reason, long allowedNetworkType) {
        mLogic.notify("notifyAllowedNetworkTypesChanged()");
    }

    @Override
    public void notifyLinkCapacityEstimateChanged(int phoneId, int subId, List<LinkCapacityEstimate> linkCapacityEstimateList) {
        mLogic.notify("notifyLinkCapacityEstimateChanged()");
    }

    @Override
    public void notifySimultaneousCellularCallingSubscriptionsChanged(int[] subIds) {
        mLogic.notify("notifySimultaneousCellularCallingSubscriptionsChanged()");
    }

    @Override
    public void notifyCarrierPrivilegesChanged(int phoneId, List<String> privilegedPackageNames, int[] privilegedUids) {
        mLogic.notify("notifyCarrierPrivilegesChanged");
    }

    @Override
    public void notifyCarrierServiceChanged(int phoneId, String packageName, int uid) {
        mLogic.notify("notifyCarrierServiceChanged");
    }

    @Override
    public void notifyCallbackModeStarted(int phoneId, int subId, int type, long durationMillis) {
        mLogic.notify("notifyCallbackModeStarted()");
    }

    @Override
    public void notifyCallbackModeRestarted(int phoneId, int subId, int type, long durationMillis) {
        mLogic.notify("notifyCallbackModeRestarted()");
    }

    @Override
    public void notifyCallbackModeStopped(int phoneId, int subId, int type, int reason) {
        mLogic.notify("notifyCallbackModeStopped()");
    }

    @Override
    public void notifyCarrierRoamingNtnModeChanged(int subId, boolean active) {
        mLogic.notify("notifyCarrierRoamingNtnModeChanged");
    }

    @Override
    public void notifyCarrierRoamingNtnEligibleStateChanged(int subId, boolean eligible) {
        mLogic.notify("notifyCarrierRoamingNtnEligibleStateChanged");
    }

    @Override
    public void notifyCarrierRoamingNtnAvailableServicesChanged(int subId, int[] availableServices) {
        mLogic.notify("notifyCarrierRoamingNtnEligibleStateChanged");
    }

    @Override
    public void notifyCarrierRoamingNtnSignalStrengthChanged(int subId, NtnSignalStrength ntnSignalStrength) {
        mLogic.notify("notifyCarrierRoamingNtnSignalStrengthChanged");
    }

    @Override
    public void notifySatelliteStateChanged(boolean isEnabled) {
        mLogic.notify("notifySatelliteStateChanged");
    }

    @Override
    public void notifySecurityAlgorithmsChanged(int phoneId, int subId, SecurityAlgorithmUpdate update) {
        mLogic.notify("notifySecurityAlgorithmChanged()");
    }

    @Override
    public void notifyCellularIdentifierDisclosedChanged(int phoneId, int subId, CellularIdentifierDisclosure disclosure) {
        mLogic.notify("notifyCellularIdentifierDisclosedChanged()");
    }

    @Override
    public void notifyDomainSelectionEmergencyModeChanged(int phoneId, int subId, int type, boolean isEntered) {
        mLogic.notify("notifyDomainSelectionEmergencyModeChanged");
    }

    @Override
    public void notifyNetworkSecurityEvents(int phoneId, int subId, List<NetworkSecurityEvent> events) {
        mLogic.notify("notifyNetworkSecurityEvents()");
    }

    // ------------------------------------------------------------------ context

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context.  Before Application.attach returns, ActivityThread.mInitialApplication
     * is not set but the bound package is, so this is a package context for that package,
     * never the system context ("android"), as AlarmManagerAdapter.context().
     */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[telreg] no package context for " + pkg + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private static final class AndroidHost implements TelephonyRegistryLogic.Host {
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
        public int targetSdkVersion() {
            Context ctx = context();
            return ctx == null ? 0 : ctx.getApplicationInfo().targetSdkVersion;
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public int noteOp(String op, int uid, String packageName, String featureId) {
            Context ctx = context();
            AppOpsManager ops = ctx == null ? null : ctx.getSystemService(AppOpsManager.class);
            if (ops == null) return AppOpsManager.MODE_ERRORED;
            return ops.noteOpNoThrow(op, uid, packageName, featureId, null);
        }

        @Override
        public boolean isLocationEnabledForUser(int userId) {
            Context ctx = context();
            LocationManager lm = ctx == null ? null : ctx.getSystemService(LocationManager.class);
            if (lm == null) return false;   // LocationAccessPolicy.isLocationModeEnabled: no manager -> denied
            try {
                return lm.isLocationEnabledForUser(UserHandle.of(userId));
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[telreg] location switch unreadable: " + e);
                return false;
            }
        }

        @Override
        public Object binderOf(Object callback) {
            return ((IInterface) callback).asBinder();
        }

        @Override
        public void log(String message) {
            AdapterLog.i(TAG, "[telreg] " + message);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, "[PARTIAL] " + message);
        }
    }
}
