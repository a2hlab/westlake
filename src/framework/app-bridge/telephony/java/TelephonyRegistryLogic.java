/*
 * TelephonyRegistryLogic.java
 *
 * The app-facing part of AOSP 17 TelephonyRegistry (frameworks/base/services/core/java/com/
 * android/server/TelephonyRegistry.java) for a device with no telephony: 0 active modems and no
 * subscription.  Served in the app process by TelephonyRegistryAdapter ("telephony.registry").
 *
 * What AOSP does on such a device, and therefore what this class does:
 *  - registrations (listenWithEventList, add*Listener) are checked exactly as AOSP checks them
 *    (AppOpsManager.checkPackage, checkListenerPermission with LocationAccessPolicy and
 *    TelephonyPermissions.checkReadPhoneState, READ_PRECISE / READ_PRIVILEGED /
 *    READ_ACTIVE_EMERGENCY_SESSION / READ_BASIC_PHONE_STATE, the per-pid registration limit) and
 *    kept as Records keyed by the callback binder;
 *  - nothing is reported at registration.  listen() sends the initial state only when
 *    notifyNow && validatePhoneId(r.phoneId); getPhoneIdFromSubId answers INVALID_SIM_SLOT_INDEX
 *    when there is no active subscription, and validatePhoneId also needs
 *    phoneId < getActiveModemCount() (0 here).  addOn(Opportunistic)SubscriptionsChangedListener
 *    reports only after a notifySubscriptionInfoChanged has occurred, addSatelliteStateChangeListener
 *    only after a notifySatelliteStateChanged; with no modem neither ever occurs;
 *  - no event is reported later either: every notify* comes from the phone process / system_server
 *    (MODIFY_PHONE_STATE), which do not exist for this device;
 *  - the notify* calls an app can make are answered as AOSP answers an app: most are dropped after
 *    the "Modify Phone State Permission Denial" check (no exception), notifyCarrierNetworkChange*
 *    throw SecurityException (no carrier privilege without a subscription), notifyCarrierConfigChanged
 *    throws IllegalArgumentException (invalid phoneId), notifySatellitePurchaseModeChanged returns.
 *
 * No Android types: callbacks are Objects whose identity is Host.binderOf(callback) (AOSP:
 * callback.asBinder(), compared with ==).  Host supplies the caller and the permission / app-op /
 * location answers, so the host test drives every branch.
 *
 * Design: doc/design/sub-service/telephony_registry_adapter_design_v3.html
 */
package adapter.telephony;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.atomic.AtomicBoolean;

final class TelephonyRegistryLogic {

    /** The platform side (TelephonyRegistryAdapter.AndroidHost on the device, a fake in the host test). */
    interface Host {
        int callingUid();

        int callingPid();

        /** PackageManager.getPackageUidAsUser; -1 when the package is not installed for that user. */
        int packageUidAsUser(String packageName, int userId);

        /** targetSdkVersion of the calling app (CompatChanges.isChangeEnabled reads it in AOSP). */
        int targetSdkVersion();

        /** Context.checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED. */
        boolean hasPermission(String permission);

        /** Context.enforceCallingOrSelfPermission: throws SecurityException when not granted. */
        void enforcePermission(String permission, String message);

        /** AppOpsManager.noteOpNoThrow(op, uid, packageName, featureId, null). */
        int noteOp(String op, int uid, String packageName, String featureId);

        /** LocationManager.isLocationEnabledForUser; false when there is no LocationManager. */
        boolean isLocationEnabledForUser(int userId);

        /** callback.asBinder(). */
        Object binderOf(Object callback);

        void log(String message);

        /** One "[PARTIAL] ..." line. */
        void logPartial(String message);
    }

    // ------------------------------------------------------------------ AOSP 17 constants

    // android.telephony.TelephonyCallback.EVENT_*
    static final int EVENT_SERVICE_STATE_CHANGED = 1;
    static final int EVENT_SIGNAL_STRENGTH_CHANGED = 2;
    static final int EVENT_MESSAGE_WAITING_INDICATOR_CHANGED = 3;
    static final int EVENT_CALL_FORWARDING_INDICATOR_CHANGED = 4;
    static final int EVENT_CELL_LOCATION_CHANGED = 5;
    static final int EVENT_CALL_STATE_CHANGED = 6;
    static final int EVENT_DATA_CONNECTION_STATE_CHANGED = 7;
    static final int EVENT_DATA_ACTIVITY_CHANGED = 8;
    static final int EVENT_SIGNAL_STRENGTHS_CHANGED = 9;
    static final int EVENT_ALWAYS_REPORTED_SIGNAL_STRENGTH_CHANGED = 10;
    static final int EVENT_CELL_INFO_CHANGED = 11;
    static final int EVENT_PRECISE_CALL_STATE_CHANGED = 12;
    static final int EVENT_PRECISE_DATA_CONNECTION_STATE_CHANGED = 13;
    static final int EVENT_DATA_CONNECTION_REAL_TIME_INFO_CHANGED = 14;
    static final int EVENT_OEM_HOOK_RAW = 15;
    static final int EVENT_SRVCC_STATE_CHANGED = 16;
    static final int EVENT_CARRIER_NETWORK_CHANGED = 17;
    static final int EVENT_VOICE_ACTIVATION_STATE_CHANGED = 18;
    static final int EVENT_DATA_ACTIVATION_STATE_CHANGED = 19;
    static final int EVENT_USER_MOBILE_DATA_STATE_CHANGED = 20;
    static final int EVENT_DISPLAY_INFO_CHANGED = 21;
    static final int EVENT_PHONE_CAPABILITY_CHANGED = 22;
    static final int EVENT_ACTIVE_DATA_SUBSCRIPTION_ID_CHANGED = 23;
    static final int EVENT_RADIO_POWER_STATE_CHANGED = 24;
    static final int EVENT_EMERGENCY_NUMBER_LIST_CHANGED = 25;
    static final int EVENT_CALL_DISCONNECT_CAUSE_CHANGED = 26;
    static final int EVENT_CALL_ATTRIBUTES_CHANGED = 27;
    static final int EVENT_IMS_CALL_DISCONNECT_CAUSE_CHANGED = 28;
    static final int EVENT_OUTGOING_EMERGENCY_CALL = 29;
    static final int EVENT_OUTGOING_EMERGENCY_SMS = 30;
    static final int EVENT_REGISTRATION_FAILURE = 31;
    static final int EVENT_BARRING_INFO_CHANGED = 32;
    static final int EVENT_PHYSICAL_CHANNEL_CONFIG_CHANGED = 33;
    static final int EVENT_DATA_ENABLED_CHANGED = 34;
    static final int EVENT_ALLOWED_NETWORK_TYPE_LIST_CHANGED = 35;
    static final int EVENT_LEGACY_CALL_STATE_CHANGED = 36;
    static final int EVENT_LINK_CAPACITY_ESTIMATE_CHANGED = 37;
    static final int EVENT_TRIGGER_NOTIFY_ANBR = 38;
    static final int EVENT_MEDIA_QUALITY_STATUS_CHANGED = 39;
    static final int EVENT_EMERGENCY_CALLBACK_MODE_CHANGED = 40;
    static final int EVENT_SIMULTANEOUS_CELLULAR_CALLING_SUBSCRIPTIONS_CHANGED = 41;
    static final int EVENT_CARRIER_ROAMING_NTN_MODE_CHANGED = 42;
    static final int EVENT_CARRIER_ROAMING_NTN_ELIGIBLE_STATE_CHANGED = 43;
    static final int EVENT_CARRIER_ROAMING_NTN_AVAILABLE_SERVICES_CHANGED = 44;
    static final int EVENT_CARRIER_ROAMING_NTN_SIGNAL_STRENGTH_CHANGED = 45;
    static final int EVENT_SECURITY_ALGORITHMS_CHANGED = 46;
    static final int EVENT_CELLULAR_IDENTIFIER_DISCLOSED_CHANGED = 47;
    static final int EVENT_NETWORK_SECURITY_EVENTS = 48;
    static final int EVENT_DOMAIN_SELECTION_EMERGENCY_MODE_CHANGED = 49;
    static final int EVENT_SATELLITE_PURCHASE_MODE_CHANGED = 50;

    static final String READ_PHONE_STATE = "android.permission.READ_PHONE_STATE";
    static final String READ_PRIVILEGED_PHONE_STATE = "android.permission.READ_PRIVILEGED_PHONE_STATE";
    static final String READ_PRECISE_PHONE_STATE = "android.permission.READ_PRECISE_PHONE_STATE";
    static final String READ_ACTIVE_EMERGENCY_SESSION = "android.permission.READ_ACTIVE_EMERGENCY_SESSION";
    static final String READ_BASIC_PHONE_STATE = "android.permission.READ_BASIC_PHONE_STATE";
    static final String MODIFY_PHONE_STATE = "android.permission.MODIFY_PHONE_STATE";
    static final String ACCESS_FINE_LOCATION = "android.permission.ACCESS_FINE_LOCATION";
    static final String ACCESS_COARSE_LOCATION = "android.permission.ACCESS_COARSE_LOCATION";

    // AppOpsManager
    static final String OPSTR_READ_PHONE_STATE = "android:read_phone_state";
    static final String OPSTR_FINE_LOCATION = "android:fine_location";
    static final String OPSTR_COARSE_LOCATION = "android:coarse_location";
    static final int MODE_ALLOWED = 0;
    static final int MODE_ERRORED = 2;

    // SubscriptionManager
    static final int INVALID_SUBSCRIPTION_ID = -1;
    static final int DEFAULT_SUBSCRIPTION_ID = Integer.MAX_VALUE;
    static final int INVALID_SIM_SLOT_INDEX = -1;

    static final int Q = 29;
    static final int S = 31;
    static final int PER_USER_RANGE = 100000;
    static final int ROOT_UID = 0;
    static final int SYSTEM_UID = 1000;
    static final int PHONE_UID = 1001;
    static final int NETWORK_STACK_UID = 1073;

    /** TelephonyCallback.DEFAULT_PER_PID_REGISTRATION_LIMIT (DeviceConfig telephony flag unset here). */
    static final int DEFAULT_PER_PID_REGISTRATION_LIMIT = 50;

    /**
     * TelephonyManager.getActiveModemCount() as TelephonyRegistry sees it on this device: no modem
     * the app can use (PackageManagerAdapter reports no android.hardware.telephony*; no subscription).
     */
    static final int ACTIVE_MODEM_COUNT = 0;

    static final String NO_MODEM_PARTIAL = "telephony registry: no modem; static no-service state"
            + " (0 active modems, no subscription: registrations are kept and checked as AOSP does;"
            + " AOSP reports no initial state for an invalid phoneId and no event ever follows)";

    // ------------------------------------------------------------------ records

    /** TelephonyRegistry.Record: one per callback binder, whatever kind of callback it is. */
    static final class Record {
        final Object binder;
        Object callback;                                     // IPhoneStateListener
        Object onSubscriptionsChangedListenerCallback;       // IOnSubscriptionsChangedListener
        Object onOpportunisticSubscriptionsChangedListenerCallback;
        Object carrierConfigChangeListener;                  // ICarrierConfigChangeListener
        Object satelliteStateChangeListener;                 // ISatelliteStateChangeListener
        String callingPackage;
        String callingFeatureId;
        int callerUid;
        int callerPid;
        int subId = INVALID_SUBSCRIPTION_ID;
        int phoneId = INVALID_SIM_SLOT_INDEX;
        boolean renounceFineLocationAccess;
        boolean renounceCoarseLocationAccess;
        Set<Integer> eventList = Collections.emptySet();

        Record(Object binder) {
            this.binder = binder;
        }
    }

    private final Host host;
    private final ArrayList<Record> mRecords = new ArrayList<>();
    private final AtomicBoolean mNoModemNoted = new AtomicBoolean();

    TelephonyRegistryLogic(Host host) {
        this.host = host;
    }

    // ------------------------------------------------------------------ registrations

    void addOnSubscriptionsChangedListener(String callingPackage, String callingFeatureId, Object callback) {
        addSubscriptionsListener(callingPackage, callingFeatureId, callback, false);
    }

    void addOnOpportunisticSubscriptionsChangedListener(String callingPackage, String callingFeatureId,
            Object callback) {
        addSubscriptionsListener(callingPackage, callingFeatureId, callback, true);
    }

    private void addSubscriptionsListener(String callingPackage, String callingFeatureId, Object callback,
            boolean opportunistic) {
        noteNoModem();
        final int uid = host.callingUid();
        final int pid = host.callingPid();
        checkPackage(uid, callingPackage);
        synchronized (mRecords) {
            Record r = add(host.binderOf(callback), uid, pid, doesLimitApplyForListeners(uid));
            if (opportunistic) {
                r.onOpportunisticSubscriptionsChangedListenerCallback = callback;
            } else {
                r.onSubscriptionsChangedListenerCallback = callback;
            }
            r.callingPackage = callingPackage;
            r.callingFeatureId = callingFeatureId;
            r.callerUid = uid;
            r.callerPid = pid;
            r.eventList = new TreeSet<>();
            // AOSP reports onSubscriptionsChanged at once only if a notify(Opportunistic)
            // SubscriptionInfoChanged has occurred; with no modem none has.
        }
    }

    void removeOnSubscriptionsChangedListener(String pkgForDebug, Object callback) {
        remove(host.binderOf(callback));
    }

    void listenWithEventList(boolean renounceFineLocationAccess, boolean renounceCoarseLocationAccess, int subId,
            String callingPackage, String callingFeatureId, Object callback, int[] events, boolean notifyNow) {
        Set<Integer> eventList = new TreeSet<>();
        for (int e : events) {
            eventList.add(e);
        }
        noteNoModem();
        final int uid = host.callingUid();
        final int pid = host.callingPid();
        checkPackage(uid, callingPackage);

        if (eventList.isEmpty()) {
            remove(host.binderOf(callback));
            return;
        }

        // Throws SecurityException for disallowed operations; false (pre-M app whose permission is
        // revoked through its app-op) means: do not register, do not crash.
        if (!checkListenerPermission(eventList, subId, callingPackage, callingFeatureId, "listen")) {
            return;
        }

        final int subscriptionId = isValidSubscriptionId(subId) ? subId : DEFAULT_SUBSCRIPTION_ID;
        final int phoneId = getPhoneIdFromSubId(subscriptionId);

        synchronized (mRecords) {
            Record r = add(host.binderOf(callback), uid, pid, doesLimitApplyForListeners(uid));
            r.callback = callback;
            r.callingPackage = callingPackage;
            r.callingFeatureId = callingFeatureId;
            r.renounceCoarseLocationAccess = renounceCoarseLocationAccess;
            r.renounceFineLocationAccess = renounceFineLocationAccess;
            r.callerUid = uid;
            r.callerPid = pid;
            r.subId = subscriptionId;
            r.phoneId = phoneId;
            r.eventList = eventList;
            // AOSP: if (notifyNow && validatePhoneId(r.phoneId)) { the stored state of each event }.
            // r.phoneId is INVALID_SIM_SLOT_INDEX and there are 0 active modems, so AOSP sends
            // nothing here (TelephonyManager passes notifyNow = getITelephony() != null, true here).
        }
    }

    void addCarrierPrivilegesCallback(int phoneId, Object callback, String callingPackage, String callingFeatureId) {
        noteNoModem();
        checkPackage(host.callingUid(), callingPackage);
        host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, "addCarrierPrivilegesCallback");
        synchronized (mRecords) {
            if (!validatePhoneId(phoneId)) {
                throw new IllegalArgumentException("Invalid slot index: " + phoneId);
            }
        }
        // Not reached: no slot index is valid with 0 active modems.
    }

    void removeCarrierPrivilegesCallback(Object callback, String callingPackage) {
        checkPackage(host.callingUid(), callingPackage);
        host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, "removeCarrierPrivilegesCallback");
        remove(host.binderOf(callback));
    }

    void addCarrierConfigChangeListener(Object listener, String pkg, String featureId) {
        noteNoModem();
        final int uid = host.callingUid();
        final int pid = host.callingPid();
        checkPackage(uid, pkg);
        synchronized (mRecords) {
            Record r = add(host.binderOf(listener), uid, pid, doesLimitApplyForListeners(uid));
            r.carrierConfigChangeListener = listener;
            r.callingPackage = pkg;
            r.callingFeatureId = featureId;
            r.callerUid = uid;
            r.callerPid = pid;
            r.eventList = new TreeSet<>();
        }
    }

    void removeCarrierConfigChangeListener(Object listener, String pkg) {
        checkPackage(host.callingUid(), pkg);
        remove(host.binderOf(listener));
    }

    void addSatelliteStateChangeListener(Object listener, String pkg, String featureId) {
        noteNoModem();
        final int uid = host.callingUid();
        final int pid = host.callingPid();
        checkPackage(uid, pkg);
        enforceCallingOrSelfAtLeastReadBasicPhoneStatePermission("addSatelliteStateChangeListener");
        synchronized (mRecords) {
            Record r = add(host.binderOf(listener), uid, pid, doesLimitApplyForListeners(uid));
            r.satelliteStateChangeListener = listener;
            r.callingPackage = pkg;
            r.callingFeatureId = featureId;
            r.callerUid = uid;
            r.callerPid = pid;
            r.eventList = new TreeSet<>();
            // AOSP reports onSatelliteEnabledStateChanged at once only after a
            // notifySatelliteStateChanged; none occurs here.
        }
    }

    void removeSatelliteStateChangeListener(Object listener, String pkg) {
        checkPackage(host.callingUid(), pkg);
        enforceCallingOrSelfAtLeastReadBasicPhoneStatePermission("removeSatelliteStateChangeListener");
        remove(host.binderOf(listener));
    }

    // ------------------------------------------------------------------ notify* (phone process / system_server)

    /**
     * The notify* calls that AOSP opens with {@code if (!checkNotifyPermission(method)) return;}:
     * an app is refused without an exception.  {@code method} is AOSP's own string for that call.
     */
    void notify(String method) {
        if (!checkNotifyPermission(method)) {
            return;
        }
        notifyFromHolder(method);
    }

    /** AOSP: SecurityException unless an active subscription grants the caller carrier privilege; there is none. */
    void notifyCarrierNetworkChange() {
        host.log("notifyCarrierNetworkChange without carrier privilege");
        throw new SecurityException("notifyCarrierNetworkChange without carrier privilege");
    }

    /** AOSP: MODIFY_PHONE_STATE, else carrier privilege on subId (none without a subscription). */
    void notifyCarrierNetworkChangeForPhoneAndSubId(int subId) {
        if (!checkNotifyPermission("notifyCarrierNetworkChangeForPhoneAndSubId()")) {
            throw new SecurityException(
                    "notifyCarrierNetworkChange without carrier privilege on subId " + subId);
        }
        notifyFromHolder("notifyCarrierNetworkChangeForPhoneAndSubId()");
    }

    /** AOSP validates the phoneId before the permission. */
    void notifyCarrierConfigChanged(int phoneId) {
        if (!validatePhoneId(phoneId)) {
            throw new IllegalArgumentException("Invalid phoneId: " + phoneId);
        }
        notify("notifyCarrierConfigChanged");
    }

    /** AOSP 17 checks no permission here and returns when the subscription has no valid phone. */
    void notifySatellitePurchaseModeChanged(int subId) {
        if (!validatePhoneId(getPhoneIdFromSubId(subId))) {
            return;
        }
        notifyFromHolder("notifySatellitePurchaseModeChanged");
    }

    private boolean checkNotifyPermission(String method) {
        if (host.hasPermission(MODIFY_PHONE_STATE)) {
            return true;
        }
        host.log("Modify Phone State Permission Denial: " + method + " from pid=" + host.callingPid()
                + ", uid=" + host.callingUid());
        return false;
    }

    /** A MODIFY_PHONE_STATE holder: AOSP updates the phone's state; there is no phone here. */
    private void notifyFromHolder(String method) {
        host.logPartial("telephony registry: " + method + " from a MODIFY_PHONE_STATE holder dropped"
                + " (0 active modems: no phone state is kept in this process)");
    }

    // ------------------------------------------------------------------ queries (dump, tests)

    /** A copy of the records in registration order. */
    List<Record> records() {
        synchronized (mRecords) {
            return new ArrayList<>(mRecords);
        }
    }

    Record recordFor(Object binder) {
        synchronized (mRecords) {
            for (Record r : mRecords) {
                if (r.binder == binder) return r;
            }
            return null;
        }
    }

    // ------------------------------------------------------------------ AOSP internals

    private void noteNoModem() {
        if (mNoModemNoted.compareAndSet(false, true)) {
            host.logPartial(NO_MODEM_PARTIAL);
        }
    }

    /**
     * AppOpsManager.checkPackage: SecurityException unless the package belongs to the uid
     * (AppOpsService resolves the package uid in the uid's user and compares).
     */
    private void checkPackage(int uid, String packageName) {
        if (packageName == null || host.packageUidAsUser(packageName, uid / PER_USER_RANGE) != uid) {
            throw new SecurityException("Package " + packageName + " does not belong to " + uid);
        }
    }

    /**
     * AOSP: !isSystemOrPhone(callingUid) && callingUid != Process.myUid(), myUid being
     * system_server's.  In this process myUid() is the app's own uid, so it is not an exemption here.
     */
    private static boolean doesLimitApplyForListeners(int callingUid) {
        return !isSystemOrPhone(callingUid);
    }

    private static boolean isSystemOrPhone(int uid) {
        return isSameApp(uid, SYSTEM_UID) || isSameApp(uid, PHONE_UID);
    }

    private static boolean isSameApp(int uid1, int uid2) {
        return uid1 % PER_USER_RANGE == uid2 % PER_USER_RANGE;
    }

    private Record add(Object binder, int callingUid, int callingPid, boolean doesLimitApply) {
        synchronized (mRecords) {
            int numRecordsForPid = 0;
            for (Record r : mRecords) {
                if (binder == r.binder) {
                    return r;    // already registered
                }
                if (r.callerPid == callingPid) {
                    numRecordsForPid++;
                }
            }
            if (doesLimitApply && numRecordsForPid >= DEFAULT_PER_PID_REGISTRATION_LIMIT) {
                String errorMsg = "Pid " + callingPid + " has exceeded the number of permissible"
                        + " registered listeners. Ignoring request to add.";
                host.log(errorMsg);
                // PHONE_STATE_LISTENER_LIMIT_CHANGE_ID has no @EnabledSince: on for every app.
                throw new IllegalStateException(errorMsg);
            } else if (numRecordsForPid >= DEFAULT_PER_PID_REGISTRATION_LIMIT / 2) {
                host.log("Pid " + callingPid + " has exceeded half the number of permissible"
                        + " registered listeners. Now at " + numRecordsForPid);
            }
            Record r = new Record(binder);
            mRecords.add(r);
            return r;
        }
    }

    private void remove(Object binder) {
        synchronized (mRecords) {
            for (int i = 0; i < mRecords.size(); i++) {
                if (mRecords.get(i).binder == binder) {
                    mRecords.remove(i);
                    return;
                }
            }
        }
    }

    static boolean isValidSubscriptionId(int subId) {
        return subId > INVALID_SUBSCRIPTION_ID;
    }

    /** SubscriptionManager.getActiveSubscriptionInfo(subId) is null for every subId: no subscription. */
    private static int getPhoneIdFromSubId(int subId) {
        return INVALID_SIM_SLOT_INDEX;
    }

    static boolean validatePhoneId(int phoneId) {
        return phoneId >= 0 && phoneId < ACTIVE_MODEM_COUNT;
    }

    private static boolean isLocationPermissionRequired(Set<Integer> events) {
        return events.contains(EVENT_CELL_LOCATION_CHANGED) || events.contains(EVENT_CELL_INFO_CHANGED);
    }

    private boolean isPhoneStatePermissionRequired(Set<Integer> events) {
        if (events.contains(EVENT_CALL_FORWARDING_INDICATOR_CHANGED)
                || events.contains(EVENT_MESSAGE_WAITING_INDICATOR_CHANGED)
                || events.contains(EVENT_EMERGENCY_NUMBER_LIST_CHANGED)) {
            return true;
        }
        // ENABLE_GET_CALL_STATE_PERMISSION_PROTECTION and the REQUIRE_READ_PHONE_STATE_PERMISSION_FOR_*
        // changes are @EnabledSince(S); the display-info one is the reverse (needed below S only).
        final boolean atLeastS = host.targetSdkVersion() >= S;
        if ((events.contains(EVENT_LEGACY_CALL_STATE_CHANGED) || events.contains(EVENT_CALL_STATE_CHANGED))
                && atLeastS) {
            return true;
        }
        if (events.contains(EVENT_ACTIVE_DATA_SUBSCRIPTION_ID_CHANGED) && atLeastS) {
            return true;
        }
        if (events.contains(EVENT_CELL_INFO_CHANGED) && atLeastS) {
            return true;
        }
        if (events.contains(EVENT_DISPLAY_INFO_CHANGED) && !atLeastS) {
            return true;
        }
        return false;
    }

    private static boolean isPrecisePhoneStatePermissionRequired(Set<Integer> events) {
        return events.contains(EVENT_PRECISE_DATA_CONNECTION_STATE_CHANGED)
                || events.contains(EVENT_DATA_CONNECTION_REAL_TIME_INFO_CHANGED)
                || events.contains(EVENT_PRECISE_CALL_STATE_CHANGED)
                || events.contains(EVENT_CALL_DISCONNECT_CAUSE_CHANGED)
                || events.contains(EVENT_CALL_ATTRIBUTES_CHANGED)
                || events.contains(EVENT_IMS_CALL_DISCONNECT_CAUSE_CHANGED)
                || events.contains(EVENT_REGISTRATION_FAILURE)
                || events.contains(EVENT_BARRING_INFO_CHANGED)
                || events.contains(EVENT_PHYSICAL_CHANNEL_CONFIG_CHANGED)
                || events.contains(EVENT_DATA_ENABLED_CHANGED)
                || events.contains(EVENT_LINK_CAPACITY_ESTIMATE_CHANGED)
                || events.contains(EVENT_MEDIA_QUALITY_STATUS_CHANGED);
    }

    private static boolean isActiveEmergencySessionPermissionRequired(Set<Integer> events) {
        return events.contains(EVENT_OUTGOING_EMERGENCY_CALL) || events.contains(EVENT_OUTGOING_EMERGENCY_SMS);
    }

    private static boolean isPrivilegedPhoneStatePermissionRequired(Set<Integer> events) {
        return events.contains(EVENT_SRVCC_STATE_CHANGED)
                || events.contains(EVENT_VOICE_ACTIVATION_STATE_CHANGED)
                || events.contains(EVENT_RADIO_POWER_STATE_CHANGED)
                || events.contains(EVENT_ALLOWED_NETWORK_TYPE_LIST_CHANGED)
                || events.contains(EVENT_EMERGENCY_CALLBACK_MODE_CHANGED)
                || events.contains(EVENT_SIMULTANEOUS_CELLULAR_CALLING_SUBSCRIPTIONS_CHANGED)
                || events.contains(EVENT_CELLULAR_IDENTIFIER_DISCLOSED_CHANGED)
                || events.contains(EVENT_SECURITY_ALGORITHMS_CHANGED)
                || events.contains(EVENT_NETWORK_SECURITY_EVENTS);
    }

    private static boolean isBasicPhoneStatePermissionRequired(Set<Integer> events) {
        return events.contains(EVENT_DOMAIN_SELECTION_EMERGENCY_MODE_CHANGED);
    }

    private boolean checkListenerPermission(Set<Integer> events, int subId, String callingPackage,
            String callingFeatureId, String message) {
        boolean isPermissionCheckSuccessful = true;
        if (isLocationPermissionRequired(events)) {
            switch (checkLocationPermission(callingPackage, callingFeatureId)) {
                case DENIED_HARD:
                    throw new SecurityException("Unable to listen for events " + events + " due to "
                            + "insufficient location permissions.");
                case DENIED_SOFT:
                    isPermissionCheckSuccessful = false;
                    break;
                default:
                    break;
            }
        }

        if (isPhoneStatePermissionRequired(events)) {
            if (!checkReadPhoneState(subId, callingPackage, callingFeatureId, message)) {
                isPermissionCheckSuccessful = false;
            }
        }

        if (isPrecisePhoneStatePermissionRequired(events)) {
            // READ_PRECISE_PHONE_STATE, or carrier privilege on subId
            try {
                host.enforcePermission(READ_PRECISE_PHONE_STATE, null);
            } catch (SecurityException se) {
                enforceCarrierPrivilege(message);
            }
        }

        if (isActiveEmergencySessionPermissionRequired(events)) {
            host.enforcePermission(READ_ACTIVE_EMERGENCY_SESSION, null);
        }

        if (isPrivilegedPhoneStatePermissionRequired(events)) {
            host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, null);
        }

        if (isBasicPhoneStatePermissionRequired(events)) {
            host.enforcePermission(READ_BASIC_PHONE_STATE, null);
        }
        return isPermissionCheckSuccessful;
    }

    /** TelephonyPermissions.checkReadPhoneState for the calling app. */
    private boolean checkReadPhoneState(int subId, String callingPackage, String callingFeatureId, String message) {
        try {
            host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, message);
            return true;
        } catch (SecurityException privilegedPhoneStateException) {
            try {
                host.enforcePermission(READ_PHONE_STATE, message);
            } catch (SecurityException phoneStateException) {
                if (isValidSubscriptionId(subId)) {
                    enforceCarrierPrivilege(message);
                    return true;
                }
                throw phoneStateException;
            }
        }
        return host.noteOp(OPSTR_READ_PHONE_STATE, host.callingUid(), callingPackage, callingFeatureId)
                == MODE_ALLOWED;
    }

    /**
     * TelephonyPermissions.enforceCarrierPrivilege: carrier privilege comes from the carrier
     * config / UICC rules of an active subscription; with none the caller never has it.
     */
    private static void enforceCarrierPrivilege(String message) {
        throw new SecurityException(message);
    }

    private enum LocationResult { ALLOWED, DENIED_SOFT, DENIED_HARD }

    /**
     * LocationAccessPolicy.checkLocationPermission with TelephonyRegistry's query: fine enforced
     * from Q, coarse from SDK 0.  The location bypass packages (config_locationExtraPackageNames /
     * driver assistance) are system packages, and the caller's user is the current one.
     */
    private LocationResult checkLocationPermission(String callingPackage, String callingFeatureId) {
        final int uid = host.callingUid();
        if (isSystemOrPhone(uid) || isSameApp(uid, NETWORK_STACK_UID) || isSameApp(uid, ROOT_UID)) {
            return LocationResult.ALLOWED;
        }
        if (!host.isLocationEnabledForUser(uid / PER_USER_RANGE)) {
            return LocationResult.DENIED_SOFT;
        }
        LocationResult fine = checkAppLocationPermission(ACCESS_FINE_LOCATION, OPSTR_FINE_LOCATION, Q,
                uid, callingPackage, callingFeatureId);
        if (fine != null) {
            return fine;
        }
        LocationResult coarse = checkAppLocationPermission(ACCESS_COARSE_LOCATION, OPSTR_COARSE_LOCATION, 0,
                uid, callingPackage, callingFeatureId);
        if (coarse != null) {
            return coarse;
        }
        return LocationResult.ALLOWED;
    }

    /** LocationAccessPolicy.checkAppLocationPermissionHelper; null = let the next check decide. */
    private LocationResult checkAppLocationPermission(String permission, String op, int minSdkVersion, int uid,
            String callingPackage, String callingFeatureId) {
        if (host.hasPermission(permission)) {
            int mode = host.noteOp(op, uid, callingPackage, callingFeatureId);
            if (mode == MODE_ALLOWED) {
                return LocationResult.ALLOWED;
            }
            return mode == MODE_ERRORED ? LocationResult.DENIED_HARD : LocationResult.DENIED_SOFT;
        }
        // MAX_SDK_FOR_ANY_ENFORCEMENT is CUR_DEVELOPMENT, so only the app's targetSdk can excuse it.
        if (host.targetSdkVersion() < minSdkVersion) {
            return null;
        }
        return LocationResult.DENIED_HARD;
    }

    /**
     * READ_PHONE_STATE on any active subscription (there is none), else READ_BASIC_PHONE_STATE
     * (protection "normal": granted when requested, NormalPermissionPolicy R-ADP-060).
     */
    private void enforceCallingOrSelfAtLeastReadBasicPhoneStatePermission(String message) {
        host.enforcePermission(READ_BASIC_PHONE_STATE, message);
    }
}
