/*
 * TelephonyManagerAdapter -- forward bridge for the Android "phone" binder service.
 *
 * The 439 ITelephony methods (AOSP 17) fall into these classes:
 *
 *   CONTRACT STUB (322)  answers the value the AIDL contract itself defines,
 *       taken from the compiler-generated ITelephony.Default rather than from a
 *       hand-written guess, and names itself in the log on every call.  That log
 *       is a measurement: it turns "which of these methods does the target app
 *       actually use" into an observation instead of a guess.
 *
 *   PRIVILEGED IDENTIFIER (5)  IMEI / IMSI / ICCID and relatives.  Answers
 *       null, and says so.  This is not a gap we intend to close: the AOSP side
 *       gates them behind READ_PRIVILEGED_PHONE_STATE
 *       (TelephonyManager.java:2132), which no ordinary app holds on a real
 *       device, and the OH side gates the matching CoreService calls behind
 *       CheckCallerIsSystemApp (core_service.cpp).  Both ends refuse; null is
 *       the honest answer, and the log line makes it attributable instead of
 *       silent.
 *
 *   SIM-DEPENDENT (2)  line 1 number, MSISDN, voicemail.  Answers null
 *       because this board has no modem and no SIM -- measured, not assumed:
 *       no cellular network interface, no ril/modem/radio process, and
 *       /vendor/lib/libhril*.z.so present but instantiated by nothing.  A real
 *       device without a SIM answers null here too.
 *
 *   SYSTEM (101)  added or re-signed in AOSP 17 and gated by AOSP behind a
 *       signature/privileged permission or shell-only: throw
 *       AdapterLog.systemOnly, as AOSP throws SecurityException.
 *
 *   AOSP NO-PHONE-SERVICE (5)  AOSP publishes no "phone" service without
 *       FEATURE_TELEPHONY, so TelephonyManager takes its null-service branch.
 *       Where the contract default or a SecurityException made the client crash
 *       or wait instead, the method gives that branch's answer through the
 *       client: getCellLocation and purchasePremiumCapability throw
 *       RemoteException (the client's catch is its no-service answer),
 *       getCurrentTtyMode returns TTY_MODE_OFF, requestNetworkScan returns
 *       INVALID_SCAN_ID, setAllowedNetworkTypesForReason returns false.
 *
 *   AOSP 17 SPECIAL (4)  getServiceStateForSlot (null, deferred),
 *       getSimAutoPinManagementEnrollmentStatus (IllegalArgumentException,
 *       as AOSP for an unknown subscription), requestIsSatelliteSupported
 *       (replies "not supported" through the ResultReceiver), and
 *       getNetworkCountryIsoForPhone (empty without Android radio access).
 *
 *   NOTE (2026-11-04, R-033): the "no modem / no SIM" measurement quoted
 *       above was taken on DAYU200.  DAYU600 runs modem_control.bin, telephony,
 *       riladapter_host and telecom, with const.telephony.slotCount=1; SIM
 *       presence is not yet known.  The null answers stay until the OH
 *       CoreService bridge is designed (telephony_adapter_design.html, AOSP 17
 *       chapter); the CONTRACT STUB block is registered for re-classification
 *       there (AdapterLog.stub is deprecated; signature-permission methods
 *       should throw like AOSP; async methods taking a ResultReceiver /
 *       IIntegerConsumer currently never call back).
 *
 * Why the service must exist at all: TelephonyManager reaches both services
 * through ServiceManager.getService (TelephonyServiceManager.java:114-115 for
 * "phone", :146-147 for "iphonesubinfo").  Returning null there is not benign
 * -- it leaves the app unable to distinguish "no telephony on this device"
 * from "the platform is broken".
 *
 * Design: doc/design/sub-service/telephony_adapter_design.html
 */
package adapter.telephony;

import adapter.core.AdapterLog;

public final class TelephonyManagerAdapter extends com.android.internal.telephony.ITelephony.Stub
        implements com.android.internal.telephony.ITelephony {

    private static final String TAG = "OH_TelephonyAdapter";

    private static final String PRIVILEGED_ID =
            "privileged identifier: refused by AOSP (READ_PRIVILEGED_PHONE_STATE) "
            + "and by OH (CheckCallerIsSystemApp); a real device refuses it too";
    private static final String NO_SIM =
            "no SIM / no modem on this board (measured: no cellular interface, "
            + "no ril process); a real device without a SIM answers null too";

    private static void logStub(String m) { AdapterLog.stub(TAG, m); }

    // TelephonyManager.TTY_MODE_OFF and TelephonyScanManager.INVALID_SCAN_ID.
    private static final int TTY_MODE_OFF = 0;
    private static final int INVALID_SCAN_ID = -1;

    /**
     * The phone service is not published on an AOSP device without FEATURE_TELEPHONY
     * (PhoneGlobals.onCreate returns early), so each TelephonyManager method takes its
     * null-service branch.  These methods reproduce that answer through the client.
     */
    private static void logNoPhone(String m) {
        AdapterLog.i(TAG, m + " -> AOSP answer without a phone service");
    }

    /**
     * For a client whose RemoteException branch is its no-phone-service answer.  This relies on
     * the route being in-process: OHServiceManager hands the app this object, so
     * ITelephony.Stub.asInterface returns it and the checked exception reaches the client's
     * catch.  Across a real Binder a RemoteException cannot be written into the reply (Parcel
     * rejects it) and the client would read default values instead.  The other three rows
     * return values and do not depend on this.
     */
    private static android.os.RemoteException noPhoneService(String m) {
        logNoPhone(m);
        return new android.os.RemoteException("no Android phone service on this configuration");
    }

    private static void logPartial(String m, String why) {
        AdapterLog.partial(TAG, m + " -> null (" + why + ")");
    }

    /**
     * The AIDL compiler's own no-op implementation.  Delegating to it keeps the
     * contract defaults authoritative: they move with the AIDL instead of
     * drifting from a copy someone typed by hand.  It is also what makes the
     * two honest-degradation classes above return null without this file
     * hard-coding that choice.
     */
    private final com.android.internal.telephony.ITelephony mContract =
            new com.android.internal.telephony.ITelephony.Default();

    private static volatile TelephonyManagerAdapter sInstance;

    public static TelephonyManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (TelephonyManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new TelephonyManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private TelephonyManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"phone\"; 322 contract stubs, "
                + "5 privileged-identifier, 2 SIM-dependent, "
                + "101 system, 5 no-phone-service, 4 special)");
        AdapterLog.partial(TAG, "getNetworkCountryIsoForPhone: OH network-country lookup is unavailable");
    }

    @Override
    public void dial(java.lang.String a0) throws android.os.RemoteException {
        logStub("dial");
        mContract.dial(a0);
    }

    @Override
    public void call(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("call");
        mContract.call(a0, a1);
    }

    @Override
    public boolean isRadioOn(java.lang.String a0) throws android.os.RemoteException {
        logStub("isRadioOn");
        return mContract.isRadioOn(a0);
    }

    @Override
    public boolean isRadioOnWithFeature(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("isRadioOnWithFeature");
        return mContract.isRadioOnWithFeature(a0, a1);
    }

    @Override
    public boolean isRadioOnForSubscriber(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("isRadioOnForSubscriber");
        return mContract.isRadioOnForSubscriber(a0, a1);
    }

    @Override
    public boolean isRadioOnForSubscriberWithFeature(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("isRadioOnForSubscriberWithFeature");
        return mContract.isRadioOnForSubscriberWithFeature(a0, a1, a2);
    }

    @Override
    public void setCallComposerStatus(int a0, int a1) throws android.os.RemoteException {
        logStub("setCallComposerStatus");
        mContract.setCallComposerStatus(a0, a1);
    }

    @Override
    public int getCallComposerStatus(int a0) throws android.os.RemoteException {
        logStub("getCallComposerStatus");
        return mContract.getCallComposerStatus(a0);
    }

    @Override
    public boolean supplyPinForSubscriber(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("supplyPinForSubscriber");
        return mContract.supplyPinForSubscriber(a0, a1);
    }

    @Override
    public boolean supplyPukForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("supplyPukForSubscriber");
        return mContract.supplyPukForSubscriber(a0, a1, a2);
    }

    @Override
    public int[] supplyPinReportResultForSubscriber(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("supplyPinReportResultForSubscriber");
        return mContract.supplyPinReportResultForSubscriber(a0, a1);
    }

    @Override
    public int[] supplyPukReportResultForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("supplyPukReportResultForSubscriber");
        return mContract.supplyPukReportResultForSubscriber(a0, a1, a2);
    }

    @Override
    public boolean handlePinMmi(java.lang.String a0) throws android.os.RemoteException {
        logStub("handlePinMmi");
        return mContract.handlePinMmi(a0);
    }

    @Override
    public void handleUssdRequest(int a0, java.lang.String a1, android.os.ResultReceiver a2) throws android.os.RemoteException {
        logStub("handleUssdRequest");
        mContract.handleUssdRequest(a0, a1, a2);
    }

    @Override
    public boolean handlePinMmiForSubscriber(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("handlePinMmiForSubscriber");
        return mContract.handlePinMmiForSubscriber(a0, a1);
    }

    @Override
    public void toggleRadioOnOff() throws android.os.RemoteException {
        logStub("toggleRadioOnOff");
        mContract.toggleRadioOnOff();
    }

    @Override
    public void toggleRadioOnOffForSubscriber(int a0) throws android.os.RemoteException {
        logStub("toggleRadioOnOffForSubscriber");
        mContract.toggleRadioOnOffForSubscriber(a0);
    }

    @Override
    public boolean setRadio(boolean a0) throws android.os.RemoteException {
        logStub("setRadio");
        return mContract.setRadio(a0);
    }

    @Override
    public boolean setRadioForSubscriber(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setRadioForSubscriber");
        return mContract.setRadioForSubscriber(a0, a1);
    }

    @Override
    public boolean setRadioPower(boolean a0) throws android.os.RemoteException {
        logStub("setRadioPower");
        return mContract.setRadioPower(a0);
    }

    @Override
    public boolean requestRadioPowerOffForReason(int a0, int a1) throws android.os.RemoteException {
        logStub("requestRadioPowerOffForReason");
        return mContract.requestRadioPowerOffForReason(a0, a1);
    }

    @Override
    public boolean clearRadioPowerOffForReason(int a0, int a1) throws android.os.RemoteException {
        logStub("clearRadioPowerOffForReason");
        return mContract.clearRadioPowerOffForReason(a0, a1);
    }

    @Override
    public java.util.List getRadioPowerOffReasons(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getRadioPowerOffReasons");
        return mContract.getRadioPowerOffReasons(a0, a1, a2);
    }

    @Override
    public void updateServiceLocation() throws android.os.RemoteException {
        logStub("updateServiceLocation");
        mContract.updateServiceLocation();
    }

    @Override
    public void updateServiceLocationWithPackageName(java.lang.String a0) throws android.os.RemoteException {
        logStub("updateServiceLocationWithPackageName");
        mContract.updateServiceLocationWithPackageName(a0);
    }

    @Override
    public void enableLocationUpdates() throws android.os.RemoteException {
        logStub("enableLocationUpdates");
        mContract.enableLocationUpdates();
    }

    @Override
    public void disableLocationUpdates() throws android.os.RemoteException {
        logStub("disableLocationUpdates");
        mContract.disableLocationUpdates();
    }

    @Override
    public boolean enableDataConnectivity(java.lang.String a0) throws android.os.RemoteException {
        logStub("enableDataConnectivity");
        return mContract.enableDataConnectivity(a0);
    }

    @Override
    public boolean disableDataConnectivity(java.lang.String a0) throws android.os.RemoteException {
        logStub("disableDataConnectivity");
        return mContract.disableDataConnectivity(a0);
    }

    @Override
    public boolean isDataConnectivityPossible(int a0) throws android.os.RemoteException {
        logStub("isDataConnectivityPossible");
        return mContract.isDataConnectivityPossible(a0);
    }

    @Override
    public android.telephony.CellIdentity getCellLocation(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        // AOSP TelephonyManager.getCellLocation (:2640-2660) returns null without a phone service
        // and also on RemoteException; the contract's null CellIdentity made the client NPE.
        throw noPhoneService("getCellLocation");
    }

    @Override
    public java.lang.String getNetworkCountryIsoForPhone(int phoneId) throws android.os.RemoteException {
        // This product exposes no Android telephony radio. Match TelephonyManager's missing-phone
        // fallback for this call, including when the framework sends DEFAULT_SIM_SLOT_INDEX.
        String iso = "";
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_COUNTRY_ISO);
        if (ev != null) ev.size(AdapterLog.RoutedField.RESULT, "str", iso.length()).emit();
        return iso;
    }

    private static final AdapterLog.RoutedKey ROUTED_COUNTRY_ISO =
            AdapterLog.routedKey("phone", "getNetworkCountryIsoForPhone", "DEFAULT");

    @Override
    public java.util.List<android.telephony.NeighboringCellInfo> getNeighboringCellInfo(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getNeighboringCellInfo");
        return mContract.getNeighboringCellInfo(a0, a1);
    }

    @Override
    public int getCallState() throws android.os.RemoteException {
        logStub("getCallState");
        return mContract.getCallState();
    }

    @Override
    public int getCallStateForSubscription(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getCallStateForSubscription");
        return mContract.getCallStateForSubscription(a0, a1, a2);
    }

    @Override
    public int getDataActivity() throws android.os.RemoteException {
        logStub("getDataActivity");
        return mContract.getDataActivity();
    }

    @Override
    public int getDataActivityForSubId(int a0) throws android.os.RemoteException {
        logStub("getDataActivityForSubId");
        return mContract.getDataActivityForSubId(a0);
    }

    @Override
    public int getDataState() throws android.os.RemoteException {
        logStub("getDataState");
        return mContract.getDataState();
    }

    @Override
    public int getDataStateForSubId(int a0) throws android.os.RemoteException {
        logStub("getDataStateForSubId");
        return mContract.getDataStateForSubId(a0);
    }

    @Override
    public boolean setVoiceMailNumber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setVoiceMailNumber");
        return mContract.setVoiceMailNumber(a0, a1, a2);
    }

    @Override
    public void setVoiceActivationState(int a0, int a1) throws android.os.RemoteException {
        logStub("setVoiceActivationState");
        mContract.setVoiceActivationState(a0, a1);
    }

    @Override
    public void setDataActivationState(int a0, int a1) throws android.os.RemoteException {
        logStub("setDataActivationState");
        mContract.setDataActivationState(a0, a1);
    }

    @Override
    public int getVoiceActivationState(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getVoiceActivationState");
        return mContract.getVoiceActivationState(a0, a1);
    }

    @Override
    public int getDataActivationState(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getDataActivationState");
        return mContract.getDataActivationState(a0, a1);
    }

    @Override
    public int getVoiceMessageCountForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getVoiceMessageCountForSubscriber");
        return mContract.getVoiceMessageCountForSubscriber(a0, a1, a2);
    }

    @Override
    public boolean isConcurrentVoiceAndDataAllowed(int a0) throws android.os.RemoteException {
        logStub("isConcurrentVoiceAndDataAllowed");
        return mContract.isConcurrentVoiceAndDataAllowed(a0);
    }

    @Override
    public android.os.Bundle getVisualVoicemailSettings(java.lang.String a0, int a1) throws android.os.RemoteException {
        logStub("getVisualVoicemailSettings");
        return mContract.getVisualVoicemailSettings(a0, a1);
    }

    @Override
    public java.lang.String getVisualVoicemailPackageName(java.lang.String a0, java.lang.String a1, int a2) throws android.os.RemoteException {
        logStub("getVisualVoicemailPackageName");
        return mContract.getVisualVoicemailPackageName(a0, a1, a2);
    }

    @Override
    public void enableVisualVoicemailSmsFilter(java.lang.String a0, int a1, android.telephony.VisualVoicemailSmsFilterSettings a2) throws android.os.RemoteException {
        logStub("enableVisualVoicemailSmsFilter");
        mContract.enableVisualVoicemailSmsFilter(a0, a1, a2);
    }

    @Override
    public void disableVisualVoicemailSmsFilter(java.lang.String a0, int a1) throws android.os.RemoteException {
        logStub("disableVisualVoicemailSmsFilter");
        mContract.disableVisualVoicemailSmsFilter(a0, a1);
    }

    @Override
    public android.telephony.VisualVoicemailSmsFilterSettings getVisualVoicemailSmsFilterSettings(java.lang.String a0, int a1) throws android.os.RemoteException {
        logStub("getVisualVoicemailSmsFilterSettings");
        return mContract.getVisualVoicemailSmsFilterSettings(a0, a1);
    }

    @Override
    public android.telephony.VisualVoicemailSmsFilterSettings getActiveVisualVoicemailSmsFilterSettings(int a0) throws android.os.RemoteException {
        logStub("getActiveVisualVoicemailSmsFilterSettings");
        return mContract.getActiveVisualVoicemailSmsFilterSettings(a0);
    }

    @Override
    public void sendVisualVoicemailSmsForSubscriber(java.lang.String a0, java.lang.String a1, int a2, java.lang.String a3, int a4, java.lang.String a5, android.app.PendingIntent a6) throws android.os.RemoteException {
        logStub("sendVisualVoicemailSmsForSubscriber");
        mContract.sendVisualVoicemailSmsForSubscriber(a0, a1, a2, a3, a4, a5, a6);
    }

    @Override
    public void sendDialerSpecialCode(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("sendDialerSpecialCode");
        mContract.sendDialerSpecialCode(a0, a1);
    }

    @Override
    public int getNetworkTypeForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getNetworkTypeForSubscriber");
        return mContract.getNetworkTypeForSubscriber(a0, a1, a2);
    }

    @Override
    public int getDataNetworkType(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getDataNetworkType");
        return mContract.getDataNetworkType(a0, a1);
    }

    @Override
    public int getDataNetworkTypeForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getDataNetworkTypeForSubscriber");
        return mContract.getDataNetworkTypeForSubscriber(a0, a1, a2);
    }

    @Override
    public int getVoiceNetworkTypeForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getVoiceNetworkTypeForSubscriber");
        return mContract.getVoiceNetworkTypeForSubscriber(a0, a1, a2);
    }

    @Override
    public boolean hasIccCard() throws android.os.RemoteException {
        logStub("hasIccCard");
        return mContract.hasIccCard();
    }

    @Override
    public boolean hasIccCardUsingSlotIndex(int a0) throws android.os.RemoteException {
        logStub("hasIccCardUsingSlotIndex");
        return mContract.hasIccCardUsingSlotIndex(a0);
    }

    @Override
    public java.util.List<android.telephony.CellInfo> getAllCellInfo(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getAllCellInfo");
        return mContract.getAllCellInfo(a0, a1);
    }

    @Override
    public void requestCellInfoUpdate(int a0, android.telephony.ICellInfoCallback a1, java.lang.String a2, java.lang.String a3) throws android.os.RemoteException {
        logStub("requestCellInfoUpdate");
        mContract.requestCellInfoUpdate(a0, a1, a2, a3);
    }

    @Override
    public void requestCellInfoUpdateWithWorkSource(int a0, android.telephony.ICellInfoCallback a1, java.lang.String a2, java.lang.String a3, android.os.WorkSource a4) throws android.os.RemoteException {
        logStub("requestCellInfoUpdateWithWorkSource");
        mContract.requestCellInfoUpdateWithWorkSource(a0, a1, a2, a3, a4);
    }

    @Override
    public void setCellInfoListRate(int a0, int a1) throws android.os.RemoteException {
        logStub("setCellInfoListRate");
        mContract.setCellInfoListRate(a0, a1);
    }

    @Override
    public android.telephony.IccOpenLogicalChannelResponse iccOpenLogicalChannel(com.android.internal.telephony.IccLogicalChannelRequest a0) throws android.os.RemoteException {
        logStub("iccOpenLogicalChannel");
        return mContract.iccOpenLogicalChannel(a0);
    }

    @Override
    public boolean iccCloseLogicalChannel(com.android.internal.telephony.IccLogicalChannelRequest a0) throws android.os.RemoteException {
        logStub("iccCloseLogicalChannel");
        return mContract.iccCloseLogicalChannel(a0);
    }

    @Override
    public java.lang.String iccTransmitApduLogicalChannelByPort(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7, java.lang.String a8) throws android.os.RemoteException {
        logStub("iccTransmitApduLogicalChannelByPort");
        return mContract.iccTransmitApduLogicalChannelByPort(a0, a1, a2, a3, a4, a5, a6, a7, a8);
    }

    @Override
    public java.lang.String iccTransmitApduLogicalChannel(int a0, int a1, int a2, int a3, int a4, int a5, int a6, java.lang.String a7) throws android.os.RemoteException {
        logStub("iccTransmitApduLogicalChannel");
        return mContract.iccTransmitApduLogicalChannel(a0, a1, a2, a3, a4, a5, a6, a7);
    }

    @Override
    public java.lang.String iccTransmitApduBasicChannelByPort(int a0, int a1, java.lang.String a2, int a3, int a4, int a5, int a6, int a7, java.lang.String a8) throws android.os.RemoteException {
        logStub("iccTransmitApduBasicChannelByPort");
        return mContract.iccTransmitApduBasicChannelByPort(a0, a1, a2, a3, a4, a5, a6, a7, a8);
    }

    @Override
    public java.lang.String iccTransmitApduBasicChannel(int a0, java.lang.String a1, int a2, int a3, int a4, int a5, int a6, java.lang.String a7) throws android.os.RemoteException {
        logStub("iccTransmitApduBasicChannel");
        return mContract.iccTransmitApduBasicChannel(a0, a1, a2, a3, a4, a5, a6, a7);
    }

    @Override
    public byte[] iccExchangeSimIO(int a0, int a1, int a2, int a3, int a4, int a5, java.lang.String a6) throws android.os.RemoteException {
        logStub("iccExchangeSimIO");
        return mContract.iccExchangeSimIO(a0, a1, a2, a3, a4, a5, a6);
    }

    @Override
    public java.lang.String sendEnvelopeWithStatus(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("sendEnvelopeWithStatus");
        return mContract.sendEnvelopeWithStatus(a0, a1);
    }

    @Override
    public boolean resetModemConfig(int a0) throws android.os.RemoteException {
        logStub("resetModemConfig");
        return mContract.resetModemConfig(a0);
    }

    @Override
    public boolean rebootModem(int a0) throws android.os.RemoteException {
        logStub("rebootModem");
        return mContract.rebootModem(a0);
    }

    @Override
    public int getAllowedNetworkTypesBitmask(int a0) throws android.os.RemoteException {
        logStub("getAllowedNetworkTypesBitmask");
        return mContract.getAllowedNetworkTypesBitmask(a0);
    }

    @Override
    public boolean isTetheringApnRequiredForSubscriber(int a0) throws android.os.RemoteException {
        logStub("isTetheringApnRequiredForSubscriber");
        return mContract.isTetheringApnRequiredForSubscriber(a0);
    }

    @Override
    public void enableIms(int a0) throws android.os.RemoteException {
        logStub("enableIms");
        mContract.enableIms(a0);
    }

    @Override
    public void disableIms(int a0) throws android.os.RemoteException {
        logStub("disableIms");
        mContract.disableIms(a0);
    }

    @Override
    public void resetIms(int a0) throws android.os.RemoteException {
        logStub("resetIms");
        mContract.resetIms(a0);
    }

    @Override
    public void registerMmTelFeatureCallback(int a0, com.android.ims.internal.IImsServiceFeatureCallback a1) throws android.os.RemoteException {
        logStub("registerMmTelFeatureCallback");
        mContract.registerMmTelFeatureCallback(a0, a1);
    }

    @Override
    public void unregisterImsFeatureCallback(com.android.ims.internal.IImsServiceFeatureCallback a0) throws android.os.RemoteException {
        logStub("unregisterImsFeatureCallback");
        mContract.unregisterImsFeatureCallback(a0);
    }

    @Override
    public android.telephony.ims.aidl.IImsRegistration getImsRegistration(int a0, int a1) throws android.os.RemoteException {
        logStub("getImsRegistration");
        return mContract.getImsRegistration(a0, a1);
    }

    @Override
    public android.telephony.ims.aidl.IImsConfig getImsConfig(int a0, int a1) throws android.os.RemoteException {
        logStub("getImsConfig");
        return mContract.getImsConfig(a0, a1);
    }

    @Override
    public boolean clearCarrierImsServiceOverride(int a0) throws android.os.RemoteException {
        logStub("clearCarrierImsServiceOverride");
        return mContract.clearCarrierImsServiceOverride(a0);
    }

    @Override
    public java.lang.String getBoundImsServicePackage(int a0, boolean a1, int a2) throws android.os.RemoteException {
        logStub("getBoundImsServicePackage");
        return mContract.getBoundImsServicePackage(a0, a1, a2);
    }

    @Override
    public void getImsMmTelFeatureState(int a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException {
        logStub("getImsMmTelFeatureState");
        mContract.getImsMmTelFeatureState(a0, a1);
    }

    @Override
    public void setNetworkSelectionModeAutomatic(int a0) throws android.os.RemoteException {
        logStub("setNetworkSelectionModeAutomatic");
        mContract.setNetworkSelectionModeAutomatic(a0);
    }

    @Override
    public com.android.internal.telephony.CellNetworkScanResult getCellNetworkScanResults(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getCellNetworkScanResults");
        return mContract.getCellNetworkScanResults(a0, a1, a2);
    }

    @Override
    public int requestNetworkScan(int a0, boolean a1, android.telephony.NetworkScanRequest a2, android.os.Messenger a3, android.os.IBinder a4, java.lang.String a5, java.lang.String a6) throws android.os.RemoteException {
        // AOSP TelephonyScanManager.requestNetworkScan (:253, :265-267) returns null without a
        // phone service and for INVALID_SCAN_ID; the contract's 0 left a scan that never reported.
        logNoPhone("requestNetworkScan");
        return INVALID_SCAN_ID;
    }

    @Override
    public void stopNetworkScan(int a0, int a1) throws android.os.RemoteException {
        logStub("stopNetworkScan");
        mContract.stopNetworkScan(a0, a1);
    }

    @Override
    public boolean setNetworkSelectionModeManual(int a0, com.android.internal.telephony.OperatorInfo a1, boolean a2) throws android.os.RemoteException {
        logStub("setNetworkSelectionModeManual");
        return mContract.setNetworkSelectionModeManual(a0, a1, a2);
    }

    @Override
    public long getAllowedNetworkTypesForReason(int a0, int a1) throws android.os.RemoteException {
        logStub("getAllowedNetworkTypesForReason");
        return mContract.getAllowedNetworkTypesForReason(a0, a1);
    }

    @Override
    public boolean getDataEnabled(int a0) throws android.os.RemoteException {
        logStub("getDataEnabled");
        return mContract.getDataEnabled(a0);
    }

    @Override
    public boolean isUserDataEnabled(int a0) throws android.os.RemoteException {
        logStub("isUserDataEnabled");
        return mContract.isUserDataEnabled(a0);
    }

    @Override
    public boolean isDataEnabled(int a0) throws android.os.RemoteException {
        logStub("isDataEnabled");
        return mContract.isDataEnabled(a0);
    }

    @Override
    public void setDataEnabledForReason(int a0, int a1, boolean a2, java.lang.String a3) throws android.os.RemoteException {
        logStub("setDataEnabledForReason");
        mContract.setDataEnabledForReason(a0, a1, a2, a3);
    }

    @Override
    public boolean isDataEnabledForReason(int a0, int a1) throws android.os.RemoteException {
        logStub("isDataEnabledForReason");
        return mContract.isDataEnabledForReason(a0, a1);
    }

    @Override
    public boolean isManualNetworkSelectionAllowed(int a0) throws android.os.RemoteException {
        logStub("isManualNetworkSelectionAllowed");
        return mContract.isManualNetworkSelectionAllowed(a0);
    }

    @Override
    public void setImsRegistrationState(boolean a0) throws android.os.RemoteException {
        logStub("setImsRegistrationState");
        mContract.setImsRegistrationState(a0);
    }

    @Override
    public void requestNumberVerification(android.telephony.PhoneNumberRange a0, long a1, com.android.internal.telephony.INumberVerificationCallback a2, java.lang.String a3) throws android.os.RemoteException {
        logStub("requestNumberVerification");
        mContract.requestNumberVerification(a0, a1, a2, a3);
    }

    @Override
    public int getCarrierPrivilegeStatus(int a0) throws android.os.RemoteException {
        logStub("getCarrierPrivilegeStatus");
        return mContract.getCarrierPrivilegeStatus(a0);
    }

    @Override
    public int getCarrierPrivilegeStatusForUid(int a0, int a1) throws android.os.RemoteException {
        logStub("getCarrierPrivilegeStatusForUid");
        return mContract.getCarrierPrivilegeStatusForUid(a0, a1);
    }

    @Override
    public int checkCarrierPrivilegesForPackage(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("checkCarrierPrivilegesForPackage");
        return mContract.checkCarrierPrivilegesForPackage(a0, a1);
    }

    @Override
    public int checkCarrierPrivilegesForPackageAnyPhone(java.lang.String a0) throws android.os.RemoteException {
        logStub("checkCarrierPrivilegesForPackageAnyPhone");
        return mContract.checkCarrierPrivilegesForPackageAnyPhone(a0);
    }

    @Override
    public java.util.List<java.lang.String> getCarrierPackageNamesForIntentAndPhone(android.content.Intent a0, int a1) throws android.os.RemoteException {
        logStub("getCarrierPackageNamesForIntentAndPhone");
        return mContract.getCarrierPackageNamesForIntentAndPhone(a0, a1);
    }

    @Override
    public boolean setLine1NumberForDisplayForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setLine1NumberForDisplayForSubscriber");
        return mContract.setLine1NumberForDisplayForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getLine1NumberForDisplay(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getLine1NumberForDisplay", NO_SIM);
        return mContract.getLine1NumberForDisplay(a0, a1, a2);
    }

    @Override
    public java.lang.String getLine1AlphaTagForDisplay(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getLine1AlphaTagForDisplay", NO_SIM);
        return mContract.getLine1AlphaTagForDisplay(a0, a1, a2);
    }

    @Override
    public java.lang.String[] getMergedSubscriberIds(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getMergedSubscriberIds", PRIVILEGED_ID);
        return mContract.getMergedSubscriberIds(a0, a1, a2);
    }

    @Override
    public java.lang.String[] getMergedImsisFromGroup(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getMergedImsisFromGroup");
        return mContract.getMergedImsisFromGroup(a0, a1);
    }

    @Override
    public boolean setOperatorBrandOverride(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setOperatorBrandOverride");
        return mContract.setOperatorBrandOverride(a0, a1);
    }

    @Override
    public boolean setRoamingOverride(int a0, java.util.List<java.lang.String> a1, java.util.List<java.lang.String> a2, java.util.List<java.lang.String> a3, java.util.List<java.lang.String> a4) throws android.os.RemoteException {
        logStub("setRoamingOverride");
        return mContract.setRoamingOverride(a0, a1, a2, a3, a4);
    }

    @Override
    public boolean needMobileRadioShutdown() throws android.os.RemoteException {
        logStub("needMobileRadioShutdown");
        return mContract.needMobileRadioShutdown();
    }

    @Override
    public void shutdownMobileRadios() throws android.os.RemoteException {
        logStub("shutdownMobileRadios");
        mContract.shutdownMobileRadios();
    }

    @Override
    public int getRadioAccessFamily(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getRadioAccessFamily");
        return mContract.getRadioAccessFamily(a0, a1);
    }

    @Override
    public void uploadCallComposerPicture(int a0, java.lang.String a1, java.lang.String a2, android.os.ParcelFileDescriptor a3, android.os.ResultReceiver a4) throws android.os.RemoteException {
        logStub("uploadCallComposerPicture");
        mContract.uploadCallComposerPicture(a0, a1, a2, a3, a4);
    }

    @Override
    public void enableVideoCalling(boolean a0) throws android.os.RemoteException {
        logStub("enableVideoCalling");
        mContract.enableVideoCalling(a0);
    }

    @Override
    public boolean isVideoCallingEnabled(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("isVideoCallingEnabled");
        return mContract.isVideoCallingEnabled(a0, a1);
    }

    @Override
    public boolean canChangeDtmfToneLength(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("canChangeDtmfToneLength");
        return mContract.canChangeDtmfToneLength(a0, a1, a2);
    }

    @Override
    public boolean isWorldPhone(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("isWorldPhone");
        return mContract.isWorldPhone(a0, a1, a2);
    }

    @Override
    public boolean isTtyModeSupported() throws android.os.RemoteException {
        logStub("isTtyModeSupported");
        return mContract.isTtyModeSupported();
    }

    @Override
    public boolean isRttSupported(int a0) throws android.os.RemoteException {
        logStub("isRttSupported");
        return mContract.isRttSupported(a0);
    }

    @Override
    public boolean isHearingAidCompatibilitySupported() throws android.os.RemoteException {
        logStub("isHearingAidCompatibilitySupported");
        return mContract.isHearingAidCompatibilitySupported();
    }

    @Override
    public boolean isImsRegistered(int a0) throws android.os.RemoteException {
        logStub("isImsRegistered");
        return mContract.isImsRegistered(a0);
    }

    @Override
    public boolean isWifiCallingAvailable(int a0) throws android.os.RemoteException {
        logStub("isWifiCallingAvailable");
        return mContract.isWifiCallingAvailable(a0);
    }

    @Override
    public boolean isVideoTelephonyAvailable(int a0) throws android.os.RemoteException {
        logStub("isVideoTelephonyAvailable");
        return mContract.isVideoTelephonyAvailable(a0);
    }

    @Override
    public int getImsRegTechnologyForMmTel(int a0) throws android.os.RemoteException {
        logStub("getImsRegTechnologyForMmTel");
        return mContract.getImsRegTechnologyForMmTel(a0);
    }

    @Override
    public java.lang.String getDeviceId(java.lang.String a0) throws android.os.RemoteException {
        logPartial("getDeviceId", PRIVILEGED_ID);
        return mContract.getDeviceId(a0);
    }

    @Override
    public java.lang.String getDeviceIdWithFeature(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getDeviceIdWithFeature", PRIVILEGED_ID);
        return mContract.getDeviceIdWithFeature(a0, a1);
    }

    @Override
    public java.lang.String getImeiForSlot(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getImeiForSlot", PRIVILEGED_ID);
        return mContract.getImeiForSlot(a0, a1, a2);
    }

    @Override
    public java.lang.String getPrimaryImei(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getPrimaryImei", PRIVILEGED_ID);
        return mContract.getPrimaryImei(a0, a1);
    }

    @Override
    public java.lang.String getTypeAllocationCodeForSlot(int a0) throws android.os.RemoteException {
        logStub("getTypeAllocationCodeForSlot");
        return mContract.getTypeAllocationCodeForSlot(a0);
    }

    @Override
    public java.lang.String getDeviceSoftwareVersionForSlot(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getDeviceSoftwareVersionForSlot");
        return mContract.getDeviceSoftwareVersionForSlot(a0, a1, a2);
    }

    @Override
    public int getSubIdForPhoneAccountHandle(android.telecom.PhoneAccountHandle a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getSubIdForPhoneAccountHandle");
        return mContract.getSubIdForPhoneAccountHandle(a0, a1, a2);
    }

    @Override
    public android.telecom.PhoneAccountHandle getPhoneAccountHandleForSubscriptionId(int a0) throws android.os.RemoteException {
        logStub("getPhoneAccountHandleForSubscriptionId");
        return mContract.getPhoneAccountHandleForSubscriptionId(a0);
    }

    @Override
    public void factoryReset(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("factoryReset");
        mContract.factoryReset(a0, a1);
    }

    @Override
    public java.lang.String getSimLocaleForSubscriber(int a0) throws android.os.RemoteException {
        logStub("getSimLocaleForSubscriber");
        return mContract.getSimLocaleForSubscriber(a0);
    }

    @Override
    public void requestModemActivityInfo(android.os.ResultReceiver a0) throws android.os.RemoteException {
        logStub("requestModemActivityInfo");
        mContract.requestModemActivityInfo(a0);
    }

    @Override
    public android.net.Uri getVoicemailRingtoneUri(android.telecom.PhoneAccountHandle a0) throws android.os.RemoteException {
        logStub("getVoicemailRingtoneUri");
        return mContract.getVoicemailRingtoneUri(a0);
    }

    @Override
    public void setVoicemailRingtoneUri(java.lang.String a0, android.telecom.PhoneAccountHandle a1, android.net.Uri a2) throws android.os.RemoteException {
        logStub("setVoicemailRingtoneUri");
        mContract.setVoicemailRingtoneUri(a0, a1, a2);
    }

    @Override
    public boolean isVoicemailVibrationEnabled(android.telecom.PhoneAccountHandle a0) throws android.os.RemoteException {
        logStub("isVoicemailVibrationEnabled");
        return mContract.isVoicemailVibrationEnabled(a0);
    }

    @Override
    public void setVoicemailVibrationEnabled(java.lang.String a0, android.telecom.PhoneAccountHandle a1, boolean a2) throws android.os.RemoteException {
        logStub("setVoicemailVibrationEnabled");
        mContract.setVoicemailVibrationEnabled(a0, a1, a2);
    }

    @Override
    public java.util.List<java.lang.String> getPackagesWithCarrierPrivileges(int a0) throws android.os.RemoteException {
        logStub("getPackagesWithCarrierPrivileges");
        return mContract.getPackagesWithCarrierPrivileges(a0);
    }

    @Override
    public java.util.List<java.lang.String> getPackagesWithCarrierPrivilegesForAllPhones() throws android.os.RemoteException {
        logStub("getPackagesWithCarrierPrivilegesForAllPhones");
        return mContract.getPackagesWithCarrierPrivilegesForAllPhones();
    }

    @Override
    public java.lang.String getAidForAppType(int a0, int a1) throws android.os.RemoteException {
        logStub("getAidForAppType");
        return mContract.getAidForAppType(a0, a1);
    }

    @Override
    public java.util.List<android.telephony.TelephonyHistogram> getTelephonyHistograms() throws android.os.RemoteException {
        logStub("getTelephonyHistograms");
        return mContract.getTelephonyHistograms();
    }

    @Override
    public int setAllowedCarriers(android.telephony.CarrierRestrictionRules a0) throws android.os.RemoteException {
        logStub("setAllowedCarriers");
        return mContract.setAllowedCarriers(a0);
    }

    @Override
    public android.telephony.CarrierRestrictionRules getAllowedCarriers() throws android.os.RemoteException {
        logStub("getAllowedCarriers");
        return mContract.getAllowedCarriers();
    }

    @Override
    public int getSubscriptionCarrierId(int a0) throws android.os.RemoteException {
        logStub("getSubscriptionCarrierId");
        return mContract.getSubscriptionCarrierId(a0);
    }

    @Override
    public java.lang.String getSubscriptionCarrierName(int a0) throws android.os.RemoteException {
        logStub("getSubscriptionCarrierName");
        return mContract.getSubscriptionCarrierName(a0);
    }

    @Override
    public int getSubscriptionSpecificCarrierId(int a0) throws android.os.RemoteException {
        logStub("getSubscriptionSpecificCarrierId");
        return mContract.getSubscriptionSpecificCarrierId(a0);
    }

    @Override
    public java.lang.String getSubscriptionSpecificCarrierName(int a0) throws android.os.RemoteException {
        logStub("getSubscriptionSpecificCarrierName");
        return mContract.getSubscriptionSpecificCarrierName(a0);
    }

    @Override
    public int getCarrierIdFromMccMnc(int a0, java.lang.String a1, boolean a2) throws android.os.RemoteException {
        logStub("getCarrierIdFromMccMnc");
        return mContract.getCarrierIdFromMccMnc(a0, a1, a2);
    }

    @Override
    public void carrierActionSetRadioEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("carrierActionSetRadioEnabled");
        mContract.carrierActionSetRadioEnabled(a0, a1);
    }

    @Override
    public void carrierActionReportDefaultNetworkStatus(int a0, boolean a1) throws android.os.RemoteException {
        logStub("carrierActionReportDefaultNetworkStatus");
        mContract.carrierActionReportDefaultNetworkStatus(a0, a1);
    }

    @Override
    public void carrierActionResetAll(int a0) throws android.os.RemoteException {
        logStub("carrierActionResetAll");
        mContract.carrierActionResetAll(a0);
    }

    @Override
    public void getCallForwarding(int a0, int a1, com.android.internal.telephony.ICallForwardingInfoCallback a2) throws android.os.RemoteException {
        logStub("getCallForwarding");
        mContract.getCallForwarding(a0, a1, a2);
    }

    @Override
    public void setCallForwarding(int a0, android.telephony.CallForwardingInfo a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException {
        logStub("setCallForwarding");
        mContract.setCallForwarding(a0, a1, a2);
    }

    @Override
    public void getCallWaitingStatus(int a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException {
        logStub("getCallWaitingStatus");
        mContract.getCallWaitingStatus(a0, a1);
    }

    @Override
    public void setCallWaitingStatus(int a0, boolean a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException {
        logStub("setCallWaitingStatus");
        mContract.setCallWaitingStatus(a0, a1, a2);
    }

    @Override
    public java.util.List<android.telephony.ClientRequestStats> getClientRequestStats(java.lang.String a0, java.lang.String a1, int a2) throws android.os.RemoteException {
        logStub("getClientRequestStats");
        return mContract.getClientRequestStats(a0, a1, a2);
    }

    @Override
    public void setSimPowerStateForSlot(int a0, int a1) throws android.os.RemoteException {
        logStub("setSimPowerStateForSlot");
        mContract.setSimPowerStateForSlot(a0, a1);
    }

    @Override
    public void setSimPowerStateForSlotWithCallback(int a0, int a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException {
        logStub("setSimPowerStateForSlotWithCallback");
        mContract.setSimPowerStateForSlotWithCallback(a0, a1, a2);
    }

    @Override
    public java.lang.String[] getForbiddenPlmns(int a0, int a1, java.lang.String a2, java.lang.String a3) throws android.os.RemoteException {
        logStub("getForbiddenPlmns");
        return mContract.getForbiddenPlmns(a0, a1, a2, a3);
    }

    @Override
    public int setForbiddenPlmns(int a0, int a1, java.util.List<java.lang.String> a2, java.lang.String a3, java.lang.String a4) throws android.os.RemoteException {
        logStub("setForbiddenPlmns");
        return mContract.setForbiddenPlmns(a0, a1, a2, a3, a4);
    }

    @Override
    public boolean getEmergencyCallbackMode(int a0) throws android.os.RemoteException {
        logStub("getEmergencyCallbackMode");
        return mContract.getEmergencyCallbackMode(a0);
    }

    @Override
    public android.telephony.SignalStrength getSignalStrength(int a0) throws android.os.RemoteException {
        logStub("getSignalStrength");
        return mContract.getSignalStrength(a0);
    }

    @Override
    public int getCardIdForDefaultEuicc(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getCardIdForDefaultEuicc");
        return mContract.getCardIdForDefaultEuicc(a0, a1);
    }

    @Override
    public java.util.List<android.telephony.UiccCardInfo> getUiccCardsInfo(java.lang.String a0) throws android.os.RemoteException {
        logStub("getUiccCardsInfo");
        return mContract.getUiccCardsInfo(a0);
    }

    @Override
    public android.telephony.UiccSlotInfo[] getUiccSlotsInfo(java.lang.String a0) throws android.os.RemoteException {
        logStub("getUiccSlotsInfo");
        return mContract.getUiccSlotsInfo(a0);
    }

    @Override
    public boolean switchSlots(int[] a0) throws android.os.RemoteException {
        logStub("switchSlots");
        return mContract.switchSlots(a0);
    }

    @Override
    public boolean setSimSlotMapping(java.util.List<android.telephony.UiccSlotMapping> a0) throws android.os.RemoteException {
        logStub("setSimSlotMapping");
        return mContract.setSimSlotMapping(a0);
    }

    @Override
    public boolean isDataRoamingEnabled(int a0) throws android.os.RemoteException {
        logStub("isDataRoamingEnabled");
        return mContract.isDataRoamingEnabled(a0);
    }

    @Override
    public void setDataRoamingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setDataRoamingEnabled");
        mContract.setDataRoamingEnabled(a0, a1);
    }

    @Override
    public void setCarrierTestOverride(int a0, java.lang.String a1, java.lang.String a2, java.lang.String a3, java.lang.String a4, java.lang.String a5, java.lang.String a6, java.lang.String a7, java.lang.String a8, java.lang.String a9) throws android.os.RemoteException {
        logStub("setCarrierTestOverride");
        mContract.setCarrierTestOverride(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9);
    }

    @Override
    public void setCarrierServicePackageOverride(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setCarrierServicePackageOverride");
        mContract.setCarrierServicePackageOverride(a0, a1, a2);
    }

    @Override
    public int getCarrierIdListVersion(int a0) throws android.os.RemoteException {
        logStub("getCarrierIdListVersion");
        return mContract.getCarrierIdListVersion(a0);
    }

    @Override
    public void refreshUiccProfile(int a0) throws android.os.RemoteException {
        logStub("refreshUiccProfile");
        mContract.refreshUiccProfile(a0);
    }

    @Override
    public int getNumberOfModemsWithSimultaneousDataConnections(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getNumberOfModemsWithSimultaneousDataConnections");
        return mContract.getNumberOfModemsWithSimultaneousDataConnections(a0, a1, a2);
    }

    @Override
    public int getNetworkSelectionMode(int a0) throws android.os.RemoteException {
        logStub("getNetworkSelectionMode");
        return mContract.getNetworkSelectionMode(a0);
    }

    @Override
    public boolean isInEmergencySmsMode() throws android.os.RemoteException {
        logStub("isInEmergencySmsMode");
        return mContract.isInEmergencySmsMode();
    }

    @Override
    public int getRadioPowerState(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getRadioPowerState");
        return mContract.getRadioPowerState(a0, a1, a2);
    }

    @Override
    public void registerImsRegistrationCallback(int a0, android.telephony.ims.aidl.IImsRegistrationCallback a1) throws android.os.RemoteException {
        logStub("registerImsRegistrationCallback");
        mContract.registerImsRegistrationCallback(a0, a1);
    }

    @Override
    public void unregisterImsRegistrationCallback(int a0, android.telephony.ims.aidl.IImsRegistrationCallback a1) throws android.os.RemoteException {
        logStub("unregisterImsRegistrationCallback");
        mContract.unregisterImsRegistrationCallback(a0, a1);
    }

    @Override
    public void getImsMmTelRegistrationState(int a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException {
        logStub("getImsMmTelRegistrationState");
        mContract.getImsMmTelRegistrationState(a0, a1);
    }

    @Override
    public void getImsMmTelRegistrationTransportType(int a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException {
        logStub("getImsMmTelRegistrationTransportType");
        mContract.getImsMmTelRegistrationTransportType(a0, a1);
    }

    @Override
    public void registerMmTelCapabilityCallback(int a0, android.telephony.ims.aidl.IImsCapabilityCallback a1) throws android.os.RemoteException {
        logStub("registerMmTelCapabilityCallback");
        mContract.registerMmTelCapabilityCallback(a0, a1);
    }

    @Override
    public void unregisterMmTelCapabilityCallback(int a0, android.telephony.ims.aidl.IImsCapabilityCallback a1) throws android.os.RemoteException {
        logStub("unregisterMmTelCapabilityCallback");
        mContract.unregisterMmTelCapabilityCallback(a0, a1);
    }

    @Override
    public boolean isCapable(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("isCapable");
        return mContract.isCapable(a0, a1, a2);
    }

    @Override
    public boolean isAvailable(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("isAvailable");
        return mContract.isAvailable(a0, a1, a2);
    }

    @Override
    public void isMmTelCapabilitySupported(int a0, com.android.internal.telephony.IIntegerConsumer a1, int a2, int a3) throws android.os.RemoteException {
        logStub("isMmTelCapabilitySupported");
        mContract.isMmTelCapabilitySupported(a0, a1, a2, a3);
    }

    @Override
    public boolean isAdvancedCallingSettingEnabled(int a0) throws android.os.RemoteException {
        logStub("isAdvancedCallingSettingEnabled");
        return mContract.isAdvancedCallingSettingEnabled(a0);
    }

    @Override
    public void setAdvancedCallingSettingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setAdvancedCallingSettingEnabled");
        mContract.setAdvancedCallingSettingEnabled(a0, a1);
    }

    @Override
    public boolean isVtSettingEnabled(int a0) throws android.os.RemoteException {
        logStub("isVtSettingEnabled");
        return mContract.isVtSettingEnabled(a0);
    }

    @Override
    public void setVtSettingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setVtSettingEnabled");
        mContract.setVtSettingEnabled(a0, a1);
    }

    @Override
    public boolean isVoWiFiSettingEnabled(int a0) throws android.os.RemoteException {
        logStub("isVoWiFiSettingEnabled");
        return mContract.isVoWiFiSettingEnabled(a0);
    }

    @Override
    public void setVoWiFiSettingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setVoWiFiSettingEnabled");
        mContract.setVoWiFiSettingEnabled(a0, a1);
    }

    @Override
    public boolean isCrossSimCallingEnabledByUser(int a0) throws android.os.RemoteException {
        logStub("isCrossSimCallingEnabledByUser");
        return mContract.isCrossSimCallingEnabledByUser(a0);
    }

    @Override
    public void setCrossSimCallingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setCrossSimCallingEnabled");
        mContract.setCrossSimCallingEnabled(a0, a1);
    }

    @Override
    public boolean isVoWiFiRoamingSettingEnabled(int a0) throws android.os.RemoteException {
        logStub("isVoWiFiRoamingSettingEnabled");
        return mContract.isVoWiFiRoamingSettingEnabled(a0);
    }

    @Override
    public void setVoWiFiRoamingSettingEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setVoWiFiRoamingSettingEnabled");
        mContract.setVoWiFiRoamingSettingEnabled(a0, a1);
    }

    @Override
    public void setVoWiFiNonPersistent(int a0, boolean a1, int a2) throws android.os.RemoteException {
        logStub("setVoWiFiNonPersistent");
        mContract.setVoWiFiNonPersistent(a0, a1, a2);
    }

    @Override
    public int getVoWiFiModeSetting(int a0) throws android.os.RemoteException {
        logStub("getVoWiFiModeSetting");
        return mContract.getVoWiFiModeSetting(a0);
    }

    @Override
    public void setVoWiFiModeSetting(int a0, int a1) throws android.os.RemoteException {
        logStub("setVoWiFiModeSetting");
        mContract.setVoWiFiModeSetting(a0, a1);
    }

    @Override
    public int getVoWiFiRoamingModeSetting(int a0) throws android.os.RemoteException {
        logStub("getVoWiFiRoamingModeSetting");
        return mContract.getVoWiFiRoamingModeSetting(a0);
    }

    @Override
    public void setVoWiFiRoamingModeSetting(int a0, int a1) throws android.os.RemoteException {
        logStub("setVoWiFiRoamingModeSetting");
        mContract.setVoWiFiRoamingModeSetting(a0, a1);
    }

    @Override
    public void setRttCapabilitySetting(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setRttCapabilitySetting");
        mContract.setRttCapabilitySetting(a0, a1);
    }

    @Override
    public boolean isTtyOverVolteEnabled(int a0) throws android.os.RemoteException {
        logStub("isTtyOverVolteEnabled");
        return mContract.isTtyOverVolteEnabled(a0);
    }

    @Override
    public java.util.Map getEmergencyNumberList(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getEmergencyNumberList");
        return mContract.getEmergencyNumberList(a0, a1);
    }

    @Override
    public boolean isEmergencyNumber(java.lang.String a0, boolean a1) throws android.os.RemoteException {
        logStub("isEmergencyNumber");
        return mContract.isEmergencyNumber(a0, a1);
    }

    @Override
    public java.util.List<java.lang.String> getCertsFromCarrierPrivilegeAccessRules(int a0) throws android.os.RemoteException {
        logStub("getCertsFromCarrierPrivilegeAccessRules");
        return mContract.getCertsFromCarrierPrivilegeAccessRules(a0);
    }

    @Override
    public void registerImsProvisioningChangedCallback(int a0, android.telephony.ims.aidl.IImsConfigCallback a1) throws android.os.RemoteException {
        logStub("registerImsProvisioningChangedCallback");
        mContract.registerImsProvisioningChangedCallback(a0, a1);
    }

    @Override
    public void unregisterImsProvisioningChangedCallback(int a0, android.telephony.ims.aidl.IImsConfigCallback a1) throws android.os.RemoteException {
        logStub("unregisterImsProvisioningChangedCallback");
        mContract.unregisterImsProvisioningChangedCallback(a0, a1);
    }

    @Override
    public void registerFeatureProvisioningChangedCallback(int a0, android.telephony.ims.aidl.IFeatureProvisioningCallback a1) throws android.os.RemoteException {
        logStub("registerFeatureProvisioningChangedCallback");
        mContract.registerFeatureProvisioningChangedCallback(a0, a1);
    }

    @Override
    public void unregisterFeatureProvisioningChangedCallback(int a0, android.telephony.ims.aidl.IFeatureProvisioningCallback a1) throws android.os.RemoteException {
        logStub("unregisterFeatureProvisioningChangedCallback");
        mContract.unregisterFeatureProvisioningChangedCallback(a0, a1);
    }

    @Override
    public void setImsProvisioningStatusForCapability(int a0, int a1, int a2, boolean a3) throws android.os.RemoteException {
        logStub("setImsProvisioningStatusForCapability");
        mContract.setImsProvisioningStatusForCapability(a0, a1, a2, a3);
    }

    @Override
    public boolean getImsProvisioningStatusForCapability(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("getImsProvisioningStatusForCapability");
        return mContract.getImsProvisioningStatusForCapability(a0, a1, a2);
    }

    @Override
    public boolean getRcsProvisioningStatusForCapability(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("getRcsProvisioningStatusForCapability");
        return mContract.getRcsProvisioningStatusForCapability(a0, a1, a2);
    }

    @Override
    public void setRcsProvisioningStatusForCapability(int a0, int a1, int a2, boolean a3) throws android.os.RemoteException {
        logStub("setRcsProvisioningStatusForCapability");
        mContract.setRcsProvisioningStatusForCapability(a0, a1, a2, a3);
    }

    @Override
    public int getImsProvisioningInt(int a0, int a1) throws android.os.RemoteException {
        logStub("getImsProvisioningInt");
        return mContract.getImsProvisioningInt(a0, a1);
    }

    @Override
    public java.lang.String getImsProvisioningString(int a0, int a1) throws android.os.RemoteException {
        logStub("getImsProvisioningString");
        return mContract.getImsProvisioningString(a0, a1);
    }

    @Override
    public int setImsProvisioningInt(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("setImsProvisioningInt");
        return mContract.setImsProvisioningInt(a0, a1, a2);
    }

    @Override
    public int setImsProvisioningString(int a0, int a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setImsProvisioningString");
        return mContract.setImsProvisioningString(a0, a1, a2);
    }

    @Override
    public void startEmergencyCallbackMode() throws android.os.RemoteException {
        logStub("startEmergencyCallbackMode");
        mContract.startEmergencyCallbackMode();
    }

    @Override
    public void updateEmergencyNumberListTestMode(int a0, android.telephony.emergency.EmergencyNumber a1) throws android.os.RemoteException {
        logStub("updateEmergencyNumberListTestMode");
        mContract.updateEmergencyNumberListTestMode(a0, a1);
    }

    @Override
    public java.util.List<java.lang.String> getEmergencyNumberListTestMode() throws android.os.RemoteException {
        logStub("getEmergencyNumberListTestMode");
        return mContract.getEmergencyNumberListTestMode();
    }

    @Override
    public int getEmergencyNumberDbVersion(int a0) throws android.os.RemoteException {
        logStub("getEmergencyNumberDbVersion");
        return mContract.getEmergencyNumberDbVersion(a0);
    }

    @Override
    public void notifyOtaEmergencyNumberDbInstalled() throws android.os.RemoteException {
        logStub("notifyOtaEmergencyNumberDbInstalled");
        mContract.notifyOtaEmergencyNumberDbInstalled();
    }

    @Override
    public void updateOtaEmergencyNumberDbFilePath(android.os.ParcelFileDescriptor a0) throws android.os.RemoteException {
        logStub("updateOtaEmergencyNumberDbFilePath");
        mContract.updateOtaEmergencyNumberDbFilePath(a0);
    }

    @Override
    public void resetOtaEmergencyNumberDbFilePath() throws android.os.RemoteException {
        logStub("resetOtaEmergencyNumberDbFilePath");
        mContract.resetOtaEmergencyNumberDbFilePath();
    }

    @Override
    public boolean enableModemForSlot(int a0, boolean a1) throws android.os.RemoteException {
        logStub("enableModemForSlot");
        return mContract.enableModemForSlot(a0, a1);
    }

    @Override
    public void setMultiSimCarrierRestriction(boolean a0) throws android.os.RemoteException {
        logStub("setMultiSimCarrierRestriction");
        mContract.setMultiSimCarrierRestriction(a0);
    }

    @Override
    public int isMultiSimSupported(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("isMultiSimSupported");
        return mContract.isMultiSimSupported(a0, a1);
    }

    @Override
    public void switchMultiSimConfig(int a0) throws android.os.RemoteException {
        logStub("switchMultiSimConfig");
        mContract.switchMultiSimConfig(a0);
    }

    @Override
    public boolean doesSwitchMultiSimConfigTriggerReboot(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("doesSwitchMultiSimConfigTriggerReboot");
        return mContract.doesSwitchMultiSimConfigTriggerReboot(a0, a1, a2);
    }

    @Override
    public java.util.List<android.telephony.UiccSlotMapping> getSlotsMapping(java.lang.String a0) throws android.os.RemoteException {
        logStub("getSlotsMapping");
        return mContract.getSlotsMapping(a0);
    }

    @Override
    public int getRadioHalVersion() throws android.os.RemoteException {
        logStub("getRadioHalVersion");
        return mContract.getRadioHalVersion();
    }

    @Override
    public int getHalVersion(int a0) throws android.os.RemoteException {
        logStub("getHalVersion");
        return mContract.getHalVersion(a0);
    }

    @Override
    public java.lang.String getCurrentPackageName() throws android.os.RemoteException {
        logStub("getCurrentPackageName");
        return mContract.getCurrentPackageName();
    }

    @Override
    public boolean isApplicationOnUicc(int a0, int a1) throws android.os.RemoteException {
        logStub("isApplicationOnUicc");
        return mContract.isApplicationOnUicc(a0, a1);
    }

    @Override
    public boolean isModemEnabledForSlot(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("isModemEnabledForSlot");
        return mContract.isModemEnabledForSlot(a0, a1, a2);
    }

    @Override
    public boolean isDataEnabledForApn(int a0, int a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("isDataEnabledForApn");
        return mContract.isDataEnabledForApn(a0, a1, a2);
    }

    @Override
    public boolean isApnMetered(int a0, int a1) throws android.os.RemoteException {
        logStub("isApnMetered");
        return mContract.isApnMetered(a0, a1);
    }

    @Override
    public void setSystemSelectionChannels(java.util.List<android.telephony.RadioAccessSpecifier> a0, int a1, com.android.internal.telephony.IBooleanConsumer a2) throws android.os.RemoteException {
        logStub("setSystemSelectionChannels");
        mContract.setSystemSelectionChannels(a0, a1, a2);
    }

    @Override
    public java.util.List<android.telephony.RadioAccessSpecifier> getSystemSelectionChannels(int a0) throws android.os.RemoteException {
        logStub("getSystemSelectionChannels");
        return mContract.getSystemSelectionChannels(a0);
    }

    @Override
    public boolean isMvnoMatched(int a0, int a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("isMvnoMatched");
        return mContract.isMvnoMatched(a0, a1, a2);
    }

    @Override
    public void enqueueSmsPickResult(java.lang.String a0, java.lang.String a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException {
        logStub("enqueueSmsPickResult");
        mContract.enqueueSmsPickResult(a0, a1, a2);
    }

    @Override
    public void showSwitchToManagedProfileDialog() throws android.os.RemoteException {
        logStub("showSwitchToManagedProfileDialog");
        mContract.showSwitchToManagedProfileDialog();
    }

    @Override
    public java.lang.String getMmsUserAgent(int a0) throws android.os.RemoteException {
        logStub("getMmsUserAgent");
        return mContract.getMmsUserAgent(a0);
    }

    @Override
    public java.lang.String getMmsUAProfUrl(int a0) throws android.os.RemoteException {
        logStub("getMmsUAProfUrl");
        return mContract.getMmsUAProfUrl(a0);
    }

    @Override
    public void setMobileDataPolicyEnabled(int a0, int a1, boolean a2) throws android.os.RemoteException {
        logStub("setMobileDataPolicyEnabled");
        mContract.setMobileDataPolicyEnabled(a0, a1, a2);
    }

    @Override
    public boolean isMobileDataPolicyEnabled(int a0, int a1) throws android.os.RemoteException {
        logStub("isMobileDataPolicyEnabled");
        return mContract.isMobileDataPolicyEnabled(a0, a1);
    }

    @Override
    public void setCepEnabled(boolean a0) throws android.os.RemoteException {
        logStub("setCepEnabled");
        mContract.setCepEnabled(a0);
    }

    @Override
    public void notifyRcsAutoConfigurationReceived(int a0, byte[] a1, boolean a2) throws android.os.RemoteException {
        logStub("notifyRcsAutoConfigurationReceived");
        mContract.notifyRcsAutoConfigurationReceived(a0, a1, a2);
    }

    @Override
    public boolean isIccLockEnabled(int a0) throws android.os.RemoteException {
        logStub("isIccLockEnabled");
        return mContract.isIccLockEnabled(a0);
    }

    @Override
    public int setIccLockEnabled(int a0, boolean a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setIccLockEnabled");
        return mContract.setIccLockEnabled(a0, a1, a2);
    }

    @Override
    public int changeIccLockPassword(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("changeIccLockPassword");
        return mContract.changeIccLockPassword(a0, a1, a2);
    }

    @Override
    public void requestUserActivityNotification() throws android.os.RemoteException {
        logStub("requestUserActivityNotification");
        mContract.requestUserActivityNotification();
    }

    @Override
    public void userActivity() throws android.os.RemoteException {
        logStub("userActivity");
        mContract.userActivity();
    }

    @Override
    public java.lang.String getManualNetworkSelectionPlmn(int a0) throws android.os.RemoteException {
        logStub("getManualNetworkSelectionPlmn");
        return mContract.getManualNetworkSelectionPlmn(a0);
    }

    @Override
    public boolean canConnectTo5GInDsdsMode() throws android.os.RemoteException {
        logStub("canConnectTo5GInDsdsMode");
        return mContract.canConnectTo5GInDsdsMode();
    }

    @Override
    public java.util.List<java.lang.String> getEquivalentHomePlmns(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getEquivalentHomePlmns");
        return mContract.getEquivalentHomePlmns(a0, a1, a2);
    }

    @Override
    public int setVoNrEnabled(int a0, boolean a1) throws android.os.RemoteException {
        logStub("setVoNrEnabled");
        return mContract.setVoNrEnabled(a0, a1);
    }

    @Override
    public boolean isVoNrEnabled(int a0) throws android.os.RemoteException {
        logStub("isVoNrEnabled");
        return mContract.isVoNrEnabled(a0);
    }

    @Override
    public int setNrDualConnectivityState(int a0, int a1) throws android.os.RemoteException {
        logStub("setNrDualConnectivityState");
        return mContract.setNrDualConnectivityState(a0, a1);
    }

    @Override
    public boolean isNrDualConnectivityEnabled(int a0) throws android.os.RemoteException {
        logStub("isNrDualConnectivityEnabled");
        return mContract.isNrDualConnectivityEnabled(a0);
    }

    @Override
    public boolean isRadioInterfaceCapabilitySupported(java.lang.String a0) throws android.os.RemoteException {
        logStub("isRadioInterfaceCapabilitySupported");
        return mContract.isRadioInterfaceCapabilitySupported(a0);
    }

    @Override
    public int sendThermalMitigationRequest(int a0, android.telephony.ThermalMitigationRequest a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("sendThermalMitigationRequest");
        return mContract.sendThermalMitigationRequest(a0, a1, a2);
    }

    @Override
    public void bootstrapAuthenticationRequest(int a0, int a1, android.net.Uri a2, android.telephony.gba.UaSecurityProtocolIdentifier a3, boolean a4, android.telephony.IBootstrapAuthenticationCallback a5) throws android.os.RemoteException {
        logStub("bootstrapAuthenticationRequest");
        mContract.bootstrapAuthenticationRequest(a0, a1, a2, a3, a4, a5);
    }

    @Override
    public boolean setBoundGbaServiceOverride(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setBoundGbaServiceOverride");
        return mContract.setBoundGbaServiceOverride(a0, a1);
    }

    @Override
    public java.lang.String getBoundGbaService(int a0) throws android.os.RemoteException {
        logStub("getBoundGbaService");
        return mContract.getBoundGbaService(a0);
    }

    @Override
    public boolean setGbaReleaseTimeOverride(int a0, int a1) throws android.os.RemoteException {
        logStub("setGbaReleaseTimeOverride");
        return mContract.setGbaReleaseTimeOverride(a0, a1);
    }

    @Override
    public int getGbaReleaseTime(int a0) throws android.os.RemoteException {
        logStub("getGbaReleaseTime");
        return mContract.getGbaReleaseTime(a0);
    }

    @Override
    public void setRcsClientConfiguration(int a0, android.telephony.ims.RcsClientConfiguration a1) throws android.os.RemoteException {
        logStub("setRcsClientConfiguration");
        mContract.setRcsClientConfiguration(a0, a1);
    }

    @Override
    public boolean isRcsVolteSingleRegistrationCapable(int a0) throws android.os.RemoteException {
        logStub("isRcsVolteSingleRegistrationCapable");
        return mContract.isRcsVolteSingleRegistrationCapable(a0);
    }

    @Override
    public void registerRcsProvisioningCallback(int a0, android.telephony.ims.aidl.IRcsConfigCallback a1) throws android.os.RemoteException {
        logStub("registerRcsProvisioningCallback");
        mContract.registerRcsProvisioningCallback(a0, a1);
    }

    @Override
    public void unregisterRcsProvisioningCallback(int a0, android.telephony.ims.aidl.IRcsConfigCallback a1) throws android.os.RemoteException {
        logStub("unregisterRcsProvisioningCallback");
        mContract.unregisterRcsProvisioningCallback(a0, a1);
    }

    @Override
    public void triggerRcsReconfiguration(int a0) throws android.os.RemoteException {
        logStub("triggerRcsReconfiguration");
        mContract.triggerRcsReconfiguration(a0);
    }

    @Override
    public void setRcsSingleRegistrationTestModeEnabled(boolean a0) throws android.os.RemoteException {
        logStub("setRcsSingleRegistrationTestModeEnabled");
        mContract.setRcsSingleRegistrationTestModeEnabled(a0);
    }

    @Override
    public boolean getRcsSingleRegistrationTestModeEnabled() throws android.os.RemoteException {
        logStub("getRcsSingleRegistrationTestModeEnabled");
        return mContract.getRcsSingleRegistrationTestModeEnabled();
    }

    @Override
    public void setDeviceSingleRegistrationEnabledOverride(java.lang.String a0) throws android.os.RemoteException {
        logStub("setDeviceSingleRegistrationEnabledOverride");
        mContract.setDeviceSingleRegistrationEnabledOverride(a0);
    }

    @Override
    public boolean getDeviceSingleRegistrationEnabled() throws android.os.RemoteException {
        logStub("getDeviceSingleRegistrationEnabled");
        return mContract.getDeviceSingleRegistrationEnabled();
    }

    @Override
    public boolean setCarrierSingleRegistrationEnabledOverride(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setCarrierSingleRegistrationEnabledOverride");
        return mContract.setCarrierSingleRegistrationEnabledOverride(a0, a1);
    }

    @Override
    public void sendDeviceToDeviceMessage(int a0, int a1) throws android.os.RemoteException {
        logStub("sendDeviceToDeviceMessage");
        mContract.sendDeviceToDeviceMessage(a0, a1);
    }

    @Override
    public void setActiveDeviceToDeviceTransport(java.lang.String a0) throws android.os.RemoteException {
        logStub("setActiveDeviceToDeviceTransport");
        mContract.setActiveDeviceToDeviceTransport(a0);
    }

    @Override
    public void setDeviceToDeviceForceEnabled(boolean a0) throws android.os.RemoteException {
        logStub("setDeviceToDeviceForceEnabled");
        mContract.setDeviceToDeviceForceEnabled(a0);
    }

    @Override
    public boolean getCarrierSingleRegistrationEnabled(int a0) throws android.os.RemoteException {
        logStub("getCarrierSingleRegistrationEnabled");
        return mContract.getCarrierSingleRegistrationEnabled(a0);
    }

    @Override
    public boolean setImsFeatureValidationOverride(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setImsFeatureValidationOverride");
        return mContract.setImsFeatureValidationOverride(a0, a1);
    }

    @Override
    public boolean getImsFeatureValidationOverride(int a0) throws android.os.RemoteException {
        logStub("getImsFeatureValidationOverride");
        return mContract.getImsFeatureValidationOverride(a0);
    }

    @Override
    public java.lang.String getMobileProvisioningUrl() throws android.os.RemoteException {
        logStub("getMobileProvisioningUrl");
        return mContract.getMobileProvisioningUrl();
    }

    @Override
    public int removeContactFromEab(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("removeContactFromEab");
        return mContract.removeContactFromEab(a0, a1);
    }

    @Override
    public java.lang.String getContactFromEab(java.lang.String a0) throws android.os.RemoteException {
        logStub("getContactFromEab");
        return mContract.getContactFromEab(a0);
    }

    @Override
    public java.lang.String getCapabilityFromEab(java.lang.String a0) throws android.os.RemoteException {
        logStub("getCapabilityFromEab");
        return mContract.getCapabilityFromEab(a0);
    }

    @Override
    public boolean getDeviceUceEnabled() throws android.os.RemoteException {
        logStub("getDeviceUceEnabled");
        return mContract.getDeviceUceEnabled();
    }

    @Override
    public void setDeviceUceEnabled(boolean a0) throws android.os.RemoteException {
        logStub("setDeviceUceEnabled");
        mContract.setDeviceUceEnabled(a0);
    }

    @Override
    public android.telephony.ims.RcsContactUceCapability addUceRegistrationOverrideShell(int a0, java.util.List<java.lang.String> a1) throws android.os.RemoteException {
        logStub("addUceRegistrationOverrideShell");
        return mContract.addUceRegistrationOverrideShell(a0, a1);
    }

    @Override
    public android.telephony.ims.RcsContactUceCapability removeUceRegistrationOverrideShell(int a0, java.util.List<java.lang.String> a1) throws android.os.RemoteException {
        logStub("removeUceRegistrationOverrideShell");
        return mContract.removeUceRegistrationOverrideShell(a0, a1);
    }

    @Override
    public android.telephony.ims.RcsContactUceCapability clearUceRegistrationOverrideShell(int a0) throws android.os.RemoteException {
        logStub("clearUceRegistrationOverrideShell");
        return mContract.clearUceRegistrationOverrideShell(a0);
    }

    @Override
    public android.telephony.ims.RcsContactUceCapability getLatestRcsContactUceCapabilityShell(int a0) throws android.os.RemoteException {
        logStub("getLatestRcsContactUceCapabilityShell");
        return mContract.getLatestRcsContactUceCapabilityShell(a0);
    }

    @Override
    public java.lang.String getLastUcePidfXmlShell(int a0) throws android.os.RemoteException {
        logStub("getLastUcePidfXmlShell");
        return mContract.getLastUcePidfXmlShell(a0);
    }

    @Override
    public boolean removeUceRequestDisallowedStatus(int a0) throws android.os.RemoteException {
        logStub("removeUceRequestDisallowedStatus");
        return mContract.removeUceRequestDisallowedStatus(a0);
    }

    @Override
    public boolean setCapabilitiesRequestTimeout(int a0, long a1) throws android.os.RemoteException {
        logStub("setCapabilitiesRequestTimeout");
        return mContract.setCapabilitiesRequestTimeout(a0, a1);
    }

    @Override
    public void setSignalStrengthUpdateRequest(int a0, android.telephony.SignalStrengthUpdateRequest a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setSignalStrengthUpdateRequest");
        mContract.setSignalStrengthUpdateRequest(a0, a1, a2);
    }

    @Override
    public void clearSignalStrengthUpdateRequest(int a0, android.telephony.SignalStrengthUpdateRequest a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("clearSignalStrengthUpdateRequest");
        mContract.clearSignalStrengthUpdateRequest(a0, a1, a2);
    }

    @Override
    public android.telephony.PhoneCapability getPhoneCapability() throws android.os.RemoteException {
        logStub("getPhoneCapability");
        return mContract.getPhoneCapability();
    }

    @Override
    public int prepareForUnattendedReboot() throws android.os.RemoteException {
        logStub("prepareForUnattendedReboot");
        return mContract.prepareForUnattendedReboot();
    }

    @Override
    public void getSlicingConfig(android.os.ResultReceiver a0) throws android.os.RemoteException {
        logStub("getSlicingConfig");
        mContract.getSlicingConfig(a0);
    }

    @Override
    public boolean isPremiumCapabilityAvailableForPurchase(int a0, int a1) throws android.os.RemoteException {
        logStub("isPremiumCapabilityAvailableForPurchase");
        return mContract.isPremiumCapabilityAvailableForPurchase(a0, a1);
    }

    @Override
    public void purchasePremiumCapability(int a0, com.android.internal.telephony.IIntegerConsumer a1, int a2) throws android.os.RemoteException {
        // AOSP TelephonyManager.purchasePremiumCapability (:18662-18668) reports
        // RESULT_REQUEST_FAILED on the caller thread without a phone service and on
        // RemoteException; the contract's no-op never called back.
        throw noPhoneService("purchasePremiumCapability");
    }

    @Override
    public void registerImsStateCallback(int a0, int a1, com.android.internal.telephony.IImsStateCallback a2, java.lang.String a3) throws android.os.RemoteException {
        logStub("registerImsStateCallback");
        mContract.registerImsStateCallback(a0, a1, a2, a3);
    }

    @Override
    public void unregisterImsStateCallback(com.android.internal.telephony.IImsStateCallback a0) throws android.os.RemoteException {
        logStub("unregisterImsStateCallback");
        mContract.unregisterImsStateCallback(a0);
    }

    @Override
    public android.telephony.CellIdentity getLastKnownCellIdentity(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getLastKnownCellIdentity");
        return mContract.getLastKnownCellIdentity(a0, a1, a2);
    }

    @Override
    public boolean setModemService(java.lang.String a0) throws android.os.RemoteException {
        logStub("setModemService");
        return mContract.setModemService(a0);
    }

    @Override
    public java.lang.String getModemService() throws android.os.RemoteException {
        logStub("getModemService");
        return mContract.getModemService();
    }

    @Override
    public boolean isProvisioningRequiredForCapability(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("isProvisioningRequiredForCapability");
        return mContract.isProvisioningRequiredForCapability(a0, a1, a2);
    }

    @Override
    public boolean isRcsProvisioningRequiredForCapability(int a0, int a1, int a2) throws android.os.RemoteException {
        logStub("isRcsProvisioningRequiredForCapability");
        return mContract.isRcsProvisioningRequiredForCapability(a0, a1, a2);
    }

    @Override
    public void setVoiceServiceStateOverride(int a0, boolean a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("setVoiceServiceStateOverride");
        mContract.setVoiceServiceStateOverride(a0, a1, a2);
    }

    @Override
    public java.lang.String getCarrierServicePackageNameForLogicalSlot(int a0) throws android.os.RemoteException {
        logStub("getCarrierServicePackageNameForLogicalSlot");
        return mContract.getCarrierServicePackageNameForLogicalSlot(a0);
    }

    @Override
    public void setRemovableEsimAsDefaultEuicc(boolean a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setRemovableEsimAsDefaultEuicc");
        mContract.setRemovableEsimAsDefaultEuicc(a0, a1);
    }

    @Override
    public boolean isRemovableEsimDefaultEuicc(java.lang.String a0) throws android.os.RemoteException {
        logStub("isRemovableEsimDefaultEuicc");
        return mContract.isRemovableEsimDefaultEuicc(a0);
    }

    @Override
    public android.content.ComponentName getDefaultRespondViaMessageApplication(int a0, boolean a1) throws android.os.RemoteException {
        logStub("getDefaultRespondViaMessageApplication");
        return mContract.getDefaultRespondViaMessageApplication(a0, a1);
    }

    @Override
    public int getSimStateForSlotIndex(int a0) throws android.os.RemoteException {
        logStub("getSimStateForSlotIndex");
        return mContract.getSimStateForSlotIndex(a0);
    }

    @Override
    public void persistEmergencyCallDiagnosticData(java.lang.String a0, boolean a1, long a2, boolean a3, boolean a4) throws android.os.RemoteException {
        logStub("persistEmergencyCallDiagnosticData");
        mContract.persistEmergencyCallDiagnosticData(a0, a1, a2, a3, a4);
    }

    @Override
    public void setNullCipherAndIntegrityEnabled(boolean a0) throws android.os.RemoteException {
        logStub("setNullCipherAndIntegrityEnabled");
        mContract.setNullCipherAndIntegrityEnabled(a0);
    }

    @Override
    public boolean isNullCipherAndIntegrityPreferenceEnabled() throws android.os.RemoteException {
        logStub("isNullCipherAndIntegrityPreferenceEnabled");
        return mContract.isNullCipherAndIntegrityPreferenceEnabled();
    }

    @Override
    public java.util.List<android.telephony.CellBroadcastIdRange> getCellBroadcastIdRanges(int a0) throws android.os.RemoteException {
        logStub("getCellBroadcastIdRanges");
        return mContract.getCellBroadcastIdRanges(a0);
    }

    @Override
    public void setCellBroadcastIdRanges(int a0, java.util.List<android.telephony.CellBroadcastIdRange> a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException {
        logStub("setCellBroadcastIdRanges");
        mContract.setCellBroadcastIdRanges(a0, a1, a2);
    }

    @Override
    public boolean isDomainSelectionSupported() throws android.os.RemoteException {
        logStub("isDomainSelectionSupported");
        return mContract.isDomainSelectionSupported();
    }

    @Override
    public void getCarrierRestrictionStatus(com.android.internal.telephony.IIntegerConsumer a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("getCarrierRestrictionStatus");
        mContract.getCarrierRestrictionStatus(a0, a1);
    }

    @Override
    public boolean setSatelliteGatewayServicePackageName(java.lang.String a0) throws android.os.RemoteException {
        logStub("setSatelliteGatewayServicePackageName");
        return mContract.setSatelliteGatewayServicePackageName(a0);
    }

    @Override
    public boolean setSatelliteListeningTimeoutDuration(long a0) throws android.os.RemoteException {
        logStub("setSatelliteListeningTimeoutDuration");
        return mContract.setSatelliteListeningTimeoutDuration(a0);
    }

    @Override
    public boolean setSatellitePointingUiClassName(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("setSatellitePointingUiClassName");
        return mContract.setSatellitePointingUiClassName(a0, a1);
    }

    @Override
    public java.util.List<java.lang.String> getShaIdFromAllowList(java.lang.String a0, int a1) throws android.os.RemoteException {
        logStub("getShaIdFromAllowList");
        return mContract.getShaIdFromAllowList(a0, a1);
    }

    // ====================================================================
    // AOSP 17 (R-033): methods added or re-signed in 17, classified with the
    // AdapterLog vocabulary.  The legacy blocks above are registered for
    // re-classification together with the real CoreService bridge.
    // ====================================================================

    /**
     * [DEFERRED] getServiceStateForSlot - AOSP 17 replacement of
     * getServiceStateForSubscriber, reached from the public
     * TelephonyManager.getServiceState().  OH CoreService has network state but
     * no ServiceState bridge exists yet (R-033), so this keeps the previous
     * answer, null, which AOSP documents for an inactive subscription.
     */
    @Override
    public android.telephony.ServiceState getServiceStateForSlot(int a0, boolean a1, boolean a2, java.lang.String a3, java.lang.String a4) throws android.os.RemoteException {
        AdapterLog.deferred(TAG, "getServiceStateForSlot -> null (no ServiceState bridge yet)");
        return null;
    }

    /**
     * getSimAutoPinManagementEnrollmentStatus - AOSP enforces no permission and
     * throws IllegalArgumentException for a subscription it does not know; that
     * exception crosses binder to the caller there too.  This adapter knows no
     * active subscription (no SIM bridge yet, R-033), so it answers the same.
     */
    @Override
    public int getSimAutoPinManagementEnrollmentStatus(int a0) throws android.os.RemoteException {
        AdapterLog.deferred(TAG, "getSimAutoPinManagementEnrollmentStatus(" + a0
                + ") -> IllegalArgumentException (no subscription bridge yet)");
        throw new IllegalArgumentException("Invalid subscription ID: " + a0);
    }

    /**
     * requestIsSatelliteSupported - AOSP enforces no permission here.  Answered
     * the way SatelliteController.handleRequestIsSatelliteSupported answers once
     * the modem has reported no satellite support: SATELLITE_RESULT_SUCCESS with
     * KEY_SATELLITE_SUPPORTED=false.  OH has no satellite service to bridge.
     * Replying matters: the caller waits on this ResultReceiver.
     */
    @Override
    public void requestIsSatelliteSupported(android.os.ResultReceiver a0) throws android.os.RemoteException {
        AdapterLog.noEquiv(TAG, "requestIsSatelliteSupported -> not supported (no OH satellite service)");
        android.os.Bundle bundle = new android.os.Bundle();
        bundle.putBoolean(android.telephony.satellite.SatelliteManager.KEY_SATELLITE_SUPPORTED, false);
        // SatelliteController.SATELLITE_SUBSCRIPTION_ID (frameworks/opt/telephony, not on this classpath).
        bundle.putInt("satellite_subscription_id",
                android.telephony.SubscriptionManager.INVALID_SUBSCRIPTION_ID);
        a0.send(android.telephony.satellite.SatelliteManager.SATELLITE_RESULT_SUCCESS, bundle);
    }

    // ---- [SYSTEM] shell-only test / override hooks -- AOSP: shell only (TelephonyPermissions.enforceShellOnly) ----
    @Override public boolean clearDomainSelectionServiceOverride() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "clearDomainSelectionServiceOverride"); }
    @Override public boolean overrideCarrierRoamingNtnEligibilityChanged(boolean a0, boolean a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "overrideCarrierRoamingNtnEligibilityChanged"); }
    @Override public boolean overrideConfigDataVersion(boolean a0, int a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "overrideConfigDataVersion"); }
    @Override public boolean overrideSatelliteEntilementQueryConditions(boolean a0, boolean a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "overrideSatelliteEntilementQueryConditions"); }
    @Override public boolean overrideSatelliteEntilementStatusResponseForCtsTest(java.lang.String a0, boolean a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "overrideSatelliteEntilementStatusResponseForCtsTest"); }
    @Override public boolean setBoundImsServiceOverride(int a0, int a1, boolean a2, int[] a3, java.lang.String a4) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setBoundImsServiceOverride"); }
    @Override public boolean setCountryCodes(boolean a0, java.util.List<java.lang.String> a1, java.util.Map a2, java.lang.String a3, long a4) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setCountryCodes"); }
    @Override public boolean setCtsMode(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setCtsMode"); }
    @Override public boolean setDatagramControllerBooleanConfig(boolean a0, int a1, boolean a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setDatagramControllerBooleanConfig"); }
    @Override public boolean setDatagramControllerTimeoutDuration(boolean a0, int a1, long a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setDatagramControllerTimeoutDuration"); }
    @Override public boolean setDomainSelectionServiceOverride(android.content.ComponentName a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setDomainSelectionServiceOverride"); }
    @Override public boolean setEmergencyCallToSatelliteHandoverType(int a0, int a1, int a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setEmergencyCallToSatelliteHandoverType"); }
    @Override public boolean setIsSatelliteCommunicationAllowedForCurrentLocationCache(java.lang.String a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setIsSatelliteCommunicationAllowedForCurrentLocationCache"); }
    @Override public boolean setMaxAllowedSatelliteDataModeForCtsTest(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setMaxAllowedSatelliteDataModeForCtsTest"); }
    @Override public boolean setOemEnabledSatelliteProvisionStatus(boolean a0, boolean a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setOemEnabledSatelliteProvisionStatus"); }
    @Override public boolean setSatelliteAccessAllowedForSubscriptions(boolean a0, java.lang.String a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteAccessAllowedForSubscriptions"); }
    @Override public boolean setSatelliteAccessControlOverlayConfigs(boolean a0, boolean a1, java.lang.String a2, long a3, java.util.List<java.lang.String> a4, java.lang.String a5) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteAccessControlOverlayConfigs"); }
    @Override public boolean setSatelliteControllerTimeoutDuration(boolean a0, int a1, long a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteControllerTimeoutDuration"); }
    @Override public boolean setSatelliteIgnoreCellularServiceState(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteIgnoreCellularServiceState"); }
    @Override public boolean setSatelliteIgnorePlmnListFromStorage(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteIgnorePlmnListFromStorage"); }
    @Override public boolean setSatelliteServicePackageName(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteServicePackageName"); }
    @Override public boolean setSatelliteSubscriberIdListChangedIntentComponent(java.lang.String a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSatelliteSubscriberIdListChangedIntentComponent"); }
    @Override public boolean setShouldSendDatagramToModemInDemoMode(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setShouldSendDatagramToModemInDemoMode"); }
    @Override public boolean setSupportDisableSatelliteWhileEnableInProgress(boolean a0, boolean a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setSupportDisableSatelliteWhileEnableInProgress"); }
    @Override public boolean setTnScanningSupport(boolean a0, boolean a1, boolean a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setTnScanningSupport"); }
    @Override public boolean uncapMaxAllowedSatelliteDataMode() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "uncapMaxAllowedSatelliteDataMode"); }

    // ---- [SYSTEM] satellite (SatelliteManager, @SystemApi / @hide) -- AOSP: SATELLITE_COMMUNICATION (signature|privileged) ----
    @Override public void addAttachRestrictionForCarrier(int a0, int a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "addAttachRestrictionForCarrier"); }
    @Override public void deprovisionSatellite(java.util.List<android.telephony.satellite.SatelliteSubscriberInfo> a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "deprovisionSatellite"); }
    @Override public void deprovisionSatelliteService(java.lang.String a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "deprovisionSatelliteService"); }
    @Override public int[] getAttachRestrictionReasonsForCarrier(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getAttachRestrictionReasonsForCarrier"); }
    @Override public int[] getCarrierRoamingNtnAvailableServices(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getCarrierRoamingNtnAvailableServices"); }
    @Override public android.telephony.satellite.PlmnSatelliteConfig getPlmnSatelliteConfig(int a0, java.lang.String a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getPlmnSatelliteConfig"); }
    @Override public java.util.List<java.lang.String> getSatelliteDataOptimizedApps() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatelliteDataOptimizedApps"); }
    @Override public int getSatelliteDataSupportMode(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatelliteDataSupportMode"); }
    @Override public int[] getSatelliteDisallowedReasons() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatelliteDisallowedReasons"); }
    @Override public java.lang.String getSatelliteEntitlementServerUrl(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatelliteEntitlementServerUrl"); }
    @Override public int getSatelliteNtnConnectType(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatelliteNtnConnectType"); }
    @Override public java.util.List<java.lang.String> getSatellitePlmnsForCarrier(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSatellitePlmnsForCarrier"); }
    @Override public boolean isInCarrierRoamingNtnMode(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isInCarrierRoamingNtnMode"); }
    @Override public boolean isSatelliteAttachSupported(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isSatelliteAttachSupported"); }
    @Override public boolean isSatelliteEntitlementSupported(int a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isSatelliteEntitlementSupported"); }
    @Override public void pollPendingDatagrams(com.android.internal.telephony.IIntegerConsumer a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "pollPendingDatagrams"); }
    @Override public void provisionSatellite(java.util.List<android.telephony.satellite.SatelliteSubscriberInfo> a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "provisionSatellite"); }
    @Override public android.os.ICancellationSignal provisionSatelliteService(java.lang.String a0, byte[] a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "provisionSatelliteService"); }
    @Override public int registerForCapabilitiesChanged(android.telephony.satellite.ISatelliteCapabilitiesCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForCapabilitiesChanged"); }
    @Override public int registerForCommunicationAccessStateChanged(int a0, android.telephony.satellite.ISatelliteCommunicationAccessStateCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForCommunicationAccessStateChanged"); }
    @Override public int registerForIncomingDatagram(android.telephony.satellite.ISatelliteDatagramCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForIncomingDatagram"); }
    @Override public void registerForNtnSignalStrengthChanged(android.telephony.satellite.INtnSignalStrengthCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForNtnSignalStrengthChanged"); }
    @Override public void registerForSatelliteDisallowedReasonsChanged(android.telephony.satellite.ISatelliteDisallowedReasonsCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForSatelliteDisallowedReasonsChanged"); }
    @Override public int registerForSatelliteModemStateChanged(android.telephony.satellite.ISatelliteModemStateCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForSatelliteModemStateChanged"); }
    @Override public int registerForSatelliteProvisionStateChanged(android.telephony.satellite.ISatelliteProvisionStateCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForSatelliteProvisionStateChanged"); }
    @Override public int registerForSatelliteSupportedStateChanged(com.android.internal.telephony.IBooleanConsumer a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForSatelliteSupportedStateChanged"); }
    @Override public int registerForSelectedNbIotSatelliteSubscriptionChanged(android.telephony.satellite.ISelectedNbIotSatelliteSubscriptionCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerForSelectedNbIotSatelliteSubscriptionChanged"); }
    @Override public void removeAttachRestrictionForCarrier(int a0, int a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "removeAttachRestrictionForCarrier"); }
    @Override public void requestEnableSatellite(int a0, android.telephony.satellite.EnableRequestAttributes a1, com.android.internal.telephony.IIntegerConsumer a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestEnableSatellite"); }
    @Override public void requestEnableSatelliteStatus(int a0, int a1, android.os.ResultReceiver a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestEnableSatelliteStatus"); }
    @Override public void requestEntitlementRefresh(int a0, com.android.internal.telephony.IIntegerConsumer a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestEntitlementRefresh"); }
    @Override public void requestIsCommunicationAllowedForCurrentLocation(int a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestIsCommunicationAllowedForCurrentLocation"); }
    @Override public void requestIsDemoModeEnabled(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestIsDemoModeEnabled"); }
    @Override public void requestIsEmergencyModeEnabled(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestIsEmergencyModeEnabled"); }
    @Override public void requestIsSatelliteEnabled(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestIsSatelliteEnabled"); }
    @Override public void requestIsSatelliteProvisioned(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestIsSatelliteProvisioned"); }
    @Override public void requestNtnSignalStrength(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestNtnSignalStrength"); }
    @Override public void requestPointingUiAppLaunchIntent(android.telephony.satellite.PointingUiAppLaunchIntentAttributes a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestPointingUiAppLaunchIntent"); }
    @Override public void requestSatelliteAccessConfigurationForCurrentLocation(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteAccessConfigurationForCurrentLocation"); }
    @Override public void requestSatelliteCapabilities(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteCapabilities"); }
    @Override public void requestSatelliteDisplayName(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteDisplayName"); }
    @Override public void requestSatelliteEnabled(boolean a0, boolean a1, boolean a2, com.android.internal.telephony.IIntegerConsumer a3) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteEnabled"); }
    @Override public void requestSatelliteSessionStats(int a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteSessionStats"); }
    @Override public void requestSatelliteSubscriberProvisionStatus(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSatelliteSubscriberProvisionStatus"); }
    @Override public void requestSelectedNbIotSatelliteSubscriptionId(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestSelectedNbIotSatelliteSubscriptionId"); }
    @Override public void requestTimeForNextSatelliteVisibility(android.os.ResultReceiver a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "requestTimeForNextSatelliteVisibility"); }
    @Override public void sendDatagram(int a0, android.telephony.satellite.SatelliteDatagram a1, boolean a2, com.android.internal.telephony.IIntegerConsumer a3) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "sendDatagram"); }
    @Override public void setDeviceAlignedWithSatellite(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setDeviceAlignedWithSatellite"); }
    @Override public void setNtnSmsSupported(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setNtnSmsSupported"); }
    @Override public void startSatelliteTransmissionUpdates(com.android.internal.telephony.IIntegerConsumer a0, android.telephony.satellite.ISatelliteTransmissionUpdateCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "startSatelliteTransmissionUpdates"); }
    @Override public void stopSatelliteTransmissionUpdates(com.android.internal.telephony.IIntegerConsumer a0, android.telephony.satellite.ISatelliteTransmissionUpdateCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "stopSatelliteTransmissionUpdates"); }
    @Override public void unregisterForCapabilitiesChanged(android.telephony.satellite.ISatelliteCapabilitiesCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForCapabilitiesChanged"); }
    @Override public void unregisterForCommunicationAccessStateChanged(int a0, android.telephony.satellite.ISatelliteCommunicationAccessStateCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForCommunicationAccessStateChanged"); }
    @Override public void unregisterForIncomingDatagram(android.telephony.satellite.ISatelliteDatagramCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForIncomingDatagram"); }
    @Override public void unregisterForModemStateChanged(android.telephony.satellite.ISatelliteModemStateCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForModemStateChanged"); }
    @Override public void unregisterForNtnSignalStrengthChanged(android.telephony.satellite.INtnSignalStrengthCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForNtnSignalStrengthChanged"); }
    @Override public void unregisterForSatelliteDisallowedReasonsChanged(android.telephony.satellite.ISatelliteDisallowedReasonsCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForSatelliteDisallowedReasonsChanged"); }
    @Override public void unregisterForSatelliteProvisionStateChanged(android.telephony.satellite.ISatelliteProvisionStateCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForSatelliteProvisionStateChanged"); }
    @Override public void unregisterForSatelliteSupportedStateChanged(com.android.internal.telephony.IBooleanConsumer a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForSatelliteSupportedStateChanged"); }
    @Override public void unregisterForSelectedNbIotSatelliteSubscriptionChanged(android.telephony.satellite.ISelectedNbIotSatelliteSubscriptionCallback a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterForSelectedNbIotSatelliteSubscriptionChanged"); }

    // ---- [SYSTEM] privileged read / modify -- AOSP: READ_PRIVILEGED_PHONE_STATE / MODIFY_PHONE_STATE ----
    @Override public int getCarrierIdFromIdentifier(android.service.carrier.CarrierIdentifier a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getCarrierIdFromIdentifier"); }
    @Override public int getCurrentTtyMode() throws android.os.RemoteException {
        // AOSP TelephonyManager.getCurrentTtyMode (:10924-10934) returns TTY_MODE_OFF without a
        // phone service; the client does not catch the SecurityException thrown here before.
        logNoPhone("getCurrentTtyMode");
        return TTY_MODE_OFF;
    }
    @Override public int[] getSupportedNetworkAlertCategories() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getSupportedNetworkAlertCategories"); }
    @Override public android.content.ComponentName getTestEuiccUiComponent() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getTestEuiccUiComponent"); }
    @Override public boolean isAospDomainSelectionService() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isAospDomainSelectionService"); }
    @Override public boolean isCellularIdentifierDisclosureNotificationsEnabled() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isCellularIdentifierDisclosureNotificationsEnabled"); }
    @Override public boolean isNullCipherNotificationsEnabled() throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "isNullCipherNotificationsEnabled"); }
    @Override public void notifyEntitlementStatusChanged(int a0, java.util.List<java.lang.String> a1, long a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "notifyEntitlementStatusChanged"); }
    @Override public boolean setAllowedNetworkTypesForReason(int a0, int a1, long a2, java.lang.String a3) throws android.os.RemoteException {
        // Four TelephonyManager callers share this method.  Without a phone service AOSP returns
        // false from setPreferredNetworkType (:9902-9913), setPreferredNetworkTypeBitmask
        // (:9945-9957) and setAllowedNetworkTypes (:10000-10011), and throws
        // IllegalStateException from setAllowedNetworkTypesForReason (:10107-10114).  One answer
        // cannot give both: false matches the three and leaves the last one silent [PARTIAL],
        // instead of the uncaught SecurityException all four saw before.
        AdapterLog.partial(TAG, "setAllowedNetworkTypesForReason -> false: AOSP answer for three of"
                + " its four callers; the public setter is silent where AOSP throws");
        return false;
    }
    @Override public void setEnableCellularIdentifierDisclosureNotifications(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setEnableCellularIdentifierDisclosureNotifications"); }
    @Override public void setNullCipherNotificationsEnabled(boolean a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setNullCipherNotificationsEnabled"); }
    @Override public void setTestEuiccUiComponent(android.content.ComponentName a0) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "setTestEuiccUiComponent"); }

    // ---- [SYSTEM] SIM auto PIN management -- AOSP: enforceControlSimAutoPinManagementPermission ----
    @Override public void enrollSimInAutoPinManagement(int a0, java.lang.String a1, android.os.ResultReceiver a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "enrollSimInAutoPinManagement"); }
    @Override public void getAutoManagedPinForSim(int a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getAutoManagedPinForSim"); }
    @Override public void unenrollSimFromAutoPinManagement(int a0, android.os.ResultReceiver a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unenrollSimFromAutoPinManagement"); }

    // ---- [SYSTEM] IMS emergency registration callback -- AOSP: READ_PRECISE_PHONE_STATE or carrier privilege ----
    @Override public void registerImsEmergencyRegistrationCallback(int a0, android.telephony.ims.aidl.IImsRegistrationCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "registerImsEmergencyRegistrationCallback"); }
    @Override public void unregisterImsEmergencyRegistrationCallback(int a0, android.telephony.ims.aidl.IImsRegistrationCallback a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "unregisterImsEmergencyRegistrationCallback"); }
}
