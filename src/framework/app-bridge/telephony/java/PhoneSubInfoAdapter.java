/*
 * PhoneSubInfoAdapter -- forward bridge for the Android "iphonesubinfo" binder service.
 *
 * The 40 IPhoneSubInfo methods (AOSP 17) fall into these classes:
 *
 *   CONTRACT STUB (12)  answers the value the AIDL contract itself defines,
 *       taken from the compiler-generated IPhoneSubInfo.Default rather than from a
 *       hand-written guess, and names itself in the log on every call.  That log
 *       is a measurement: it turns "which of these methods does the target app
 *       actually use" into an observation instead of a guess.
 *
 *   PRIVILEGED IDENTIFIER (14)  IMEI / IMSI / ICCID and relatives.  Answers
 *       null, and says so.  This is not a gap we intend to close: the AOSP side
 *       gates them behind READ_PRIVILEGED_PHONE_STATE
 *       (TelephonyManager.java:2132), which no ordinary app holds on a real
 *       device, and the OH side gates the matching CoreService calls behind
 *       CheckCallerIsSystemApp (core_service.cpp).  Both ends refuse; null is
 *       the honest answer, and the log line makes it attributable instead of
 *       silent.
 *
 *   SIM-DEPENDENT (10)  line 1 number, MSISDN, voicemail.  Answers null
 *       because this board has no modem and no SIM -- measured, not assumed:
 *       no cellular network interface, no ril/modem/radio process, and
 *       /vendor/lib/libhril*.z.so present but instantiated by nothing.  A real
 *       device without a SIM answers null here too.
 *
 *   SYSTEM (4)  added or re-signed in AOSP 17 and gated by AOSP behind a
 *       signature/privileged permission or shell-only: throw
 *       AdapterLog.systemOnly, as AOSP throws SecurityException.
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

public final class PhoneSubInfoAdapter extends com.android.internal.telephony.IPhoneSubInfo.Stub
        implements com.android.internal.telephony.IPhoneSubInfo {

    private static final String TAG = "OH_PhoneSubInfoAdapter";

    private static final String PRIVILEGED_ID =
            "privileged identifier: refused by AOSP (READ_PRIVILEGED_PHONE_STATE) "
            + "and by OH (CheckCallerIsSystemApp); a real device refuses it too";
    private static final String NO_SIM =
            "no SIM / no modem on this board (measured: no cellular interface, "
            + "no ril process); a real device without a SIM answers null too";

    private static void logStub(String m) { AdapterLog.stub(TAG, m); }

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
    private final com.android.internal.telephony.IPhoneSubInfo mContract =
            new com.android.internal.telephony.IPhoneSubInfo.Default();

    private static volatile PhoneSubInfoAdapter sInstance;

    public static PhoneSubInfoAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PhoneSubInfoAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PhoneSubInfoAdapter();
                }
            }
        }
        return sInstance;
    }

    private PhoneSubInfoAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"iphonesubinfo\"; 12 contract stubs, "
                + "14 privileged-identifier, 10 SIM-dependent, "
                + "4 system)");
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
    public java.lang.String getNaiForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getNaiForSubscriber", PRIVILEGED_ID);
        return mContract.getNaiForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getDeviceIdForPhone(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getDeviceIdForPhone", PRIVILEGED_ID);
        return mContract.getDeviceIdForPhone(a0, a1, a2);
    }

    @Override
    public java.lang.String getImeiForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getImeiForSubscriber", PRIVILEGED_ID);
        return mContract.getImeiForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getDeviceSvn(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getDeviceSvn", PRIVILEGED_ID);
        return mContract.getDeviceSvn(a0, a1);
    }

    @Override
    public java.lang.String getDeviceSvnUsingSubId(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getDeviceSvnUsingSubId", PRIVILEGED_ID);
        return mContract.getDeviceSvnUsingSubId(a0, a1, a2);
    }

    @Override
    public java.lang.String getSubscriberId(java.lang.String a0) throws android.os.RemoteException {
        logPartial("getSubscriberId", PRIVILEGED_ID);
        return mContract.getSubscriberId(a0);
    }

    @Override
    public java.lang.String getSubscriberIdWithFeature(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getSubscriberIdWithFeature", PRIVILEGED_ID);
        return mContract.getSubscriberIdWithFeature(a0, a1);
    }

    @Override
    public java.lang.String getSubscriberIdForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getSubscriberIdForSubscriber", PRIVILEGED_ID);
        return mContract.getSubscriberIdForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getGroupIdLevel1ForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getGroupIdLevel1ForSubscriber", PRIVILEGED_ID);
        return mContract.getGroupIdLevel1ForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getIccSerialNumber(java.lang.String a0) throws android.os.RemoteException {
        logPartial("getIccSerialNumber", PRIVILEGED_ID);
        return mContract.getIccSerialNumber(a0);
    }

    @Override
    public java.lang.String getIccSerialNumberWithFeature(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getIccSerialNumberWithFeature", PRIVILEGED_ID);
        return mContract.getIccSerialNumberWithFeature(a0, a1);
    }

    @Override
    public java.lang.String getIccSerialNumberForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getIccSerialNumberForSubscriber", PRIVILEGED_ID);
        return mContract.getIccSerialNumberForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getLine1Number(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getLine1Number", NO_SIM);
        return mContract.getLine1Number(a0, a1);
    }

    @Override
    public java.lang.String getLine1NumberForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getLine1NumberForSubscriber", NO_SIM);
        return mContract.getLine1NumberForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getLine1AlphaTag(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getLine1AlphaTag", NO_SIM);
        return mContract.getLine1AlphaTag(a0, a1);
    }

    @Override
    public java.lang.String getLine1AlphaTagForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getLine1AlphaTagForSubscriber", NO_SIM);
        return mContract.getLine1AlphaTagForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getMsisdn(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getMsisdn", NO_SIM);
        return mContract.getMsisdn(a0, a1);
    }

    @Override
    public java.lang.String getMsisdnForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getMsisdnForSubscriber", NO_SIM);
        return mContract.getMsisdnForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getVoiceMailNumber(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getVoiceMailNumber", NO_SIM);
        return mContract.getVoiceMailNumber(a0, a1);
    }

    @Override
    public java.lang.String getVoiceMailNumberForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getVoiceMailNumberForSubscriber", NO_SIM);
        return mContract.getVoiceMailNumberForSubscriber(a0, a1, a2);
    }

    @Override
    public android.telephony.ImsiEncryptionInfo getCarrierInfoForImsiEncryption(int a0, int a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getCarrierInfoForImsiEncryption");
        return mContract.getCarrierInfoForImsiEncryption(a0, a1, a2);
    }

    @Override
    public void setCarrierInfoForImsiEncryption(int a0, java.lang.String a1, android.telephony.ImsiEncryptionInfo a2) throws android.os.RemoteException {
        logStub("setCarrierInfoForImsiEncryption");
        mContract.setCarrierInfoForImsiEncryption(a0, a1, a2);
    }

    @Override
    public void resetCarrierKeysForImsiEncryption(int a0, java.lang.String a1) throws android.os.RemoteException {
        logStub("resetCarrierKeysForImsiEncryption");
        mContract.resetCarrierKeysForImsiEncryption(a0, a1);
    }

    @Override
    public java.lang.String getVoiceMailAlphaTag(java.lang.String a0, java.lang.String a1) throws android.os.RemoteException {
        logPartial("getVoiceMailAlphaTag", NO_SIM);
        return mContract.getVoiceMailAlphaTag(a0, a1);
    }

    @Override
    public java.lang.String getVoiceMailAlphaTagForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logPartial("getVoiceMailAlphaTagForSubscriber", NO_SIM);
        return mContract.getVoiceMailAlphaTagForSubscriber(a0, a1, a2);
    }

    @Override
    public java.lang.String getIsimImpi(int a0) throws android.os.RemoteException {
        logStub("getIsimImpi");
        return mContract.getIsimImpi(a0);
    }

    @Override
    public java.lang.String getImsPrivateUserIdentity(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException {
        logStub("getImsPrivateUserIdentity");
        return mContract.getImsPrivateUserIdentity(a0, a1, a2);
    }

    @Override
    public java.lang.String getIsimDomain(int a0) throws android.os.RemoteException {
        logStub("getIsimDomain");
        return mContract.getIsimDomain(a0);
    }

    @Override
    public java.lang.String[] getIsimImpu(int a0) throws android.os.RemoteException {
        logStub("getIsimImpu");
        return mContract.getIsimImpu(a0);
    }

    @Override
    public java.lang.String getIsimIst(int a0) throws android.os.RemoteException {
        logStub("getIsimIst");
        return mContract.getIsimIst(a0);
    }

    @Override
    public java.lang.String[] getIsimPcscf(int a0) throws android.os.RemoteException {
        logStub("getIsimPcscf");
        return mContract.getIsimPcscf(a0);
    }

    @Override
    public java.lang.String getIccSimChallengeResponse(int a0, int a1, int a2, java.lang.String a3, java.lang.String a4, java.lang.String a5) throws android.os.RemoteException {
        logStub("getIccSimChallengeResponse");
        return mContract.getIccSimChallengeResponse(a0, a1, a2, a3, a4, a5);
    }

    @Override
    public android.net.Uri getSmscIdentity(int a0, int a1) throws android.os.RemoteException {
        logStub("getSmscIdentity");
        return mContract.getSmscIdentity(a0, a1);
    }

    @Override
    public java.lang.String getSimServiceTable(int a0, int a1) throws android.os.RemoteException {
        logStub("getSimServiceTable");
        return mContract.getSimServiceTable(a0, a1);
    }

    // ====================================================================
    // AOSP 17 (R-033): methods added or re-signed in 17, classified with the
    // AdapterLog vocabulary.  The legacy blocks above are registered for
    // re-classification together with the real CoreService bridge.
    // ====================================================================

    // ---- [SYSTEM] privileged subscriber / IMS identity -- AOSP: READ_PRIVILEGED_PHONE_STATE or carrier privilege ----
    @Override public java.lang.String getGroupIdLevel2ForSubscriber(int a0, java.lang.String a1, java.lang.String a2) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getGroupIdLevel2ForSubscriber"); }
    @Override public java.util.List<java.lang.String> getImsPcscfAddresses(int a0, java.lang.String a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getImsPcscfAddresses"); }
    @Override public java.util.List<android.net.Uri> getImsPublicUserIdentities(int a0, java.lang.String a1) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getImsPublicUserIdentities"); }
    @Override public void getUiccIari(int a0, int a1, java.lang.String a2, android.os.ResultReceiver a3) throws android.os.RemoteException { throw AdapterLog.systemOnly(TAG, "getUiccIari"); }
}
