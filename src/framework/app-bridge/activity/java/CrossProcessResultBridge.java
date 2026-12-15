/*
 * CrossProcessResultBridge.java
 *
 * OH-native cross-process startActivityForResult / setResult / finish bridge
 * (RC-52, zero broker).
 *
 * Flow:
 *   1. Caller calls startActivityForResult / startIntentSenderForResult ->
 *      ActivityTaskManagerAdapter.startActivity(..., resultTo, resultWho, requestCode).
 *      When the target runs in another process (or separate OH ability), we attach
 *      (resultTo, resultWho, requestCode) to the Intent before V12 pause-then-start
 *      so bridgeStartAbility passes requestCode to OH IAbilityManager::StartAbility
 *      and registers (callerOhTokenAddr, requestCode) -> (resultTo, resultWho).
 *   2. Callee calls setResult(resultCode, data) + finish() ->
 *      ActivityClientControllerAdapter.finishActivity stashes `data` and forwards
 *      resultCode + packed Want fields through ISession::TerminateSession (connected
 *      or RC-47 headless) or IAbilityManager::TerminateAbility.
 *   3. OH AMS runs UIAbilityLifecycleManager::PrepareCloseUIAbility ->
 *      AbilityRecord::SaveResultToCallers -> SendResultToCallers ->
 *      AbilitySchedulerAdapter::SendResult(requestCode, resultCode, resultWant).
 *   4. AbilitySchedulerBridge.onSendResult delegates here to decode the Want back
 *      into Android (resultCode, Intent) and deliver via PermissionRequestBridge.deliver,
 *      which dispatches immediately if the caller is ON_RESUME or parks the ResultInfo
 *      for the caller's next resume transaction.
 */
package adapter.activity;

import android.app.Activity;
import android.app.ResultInfo;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import adapter.core.AdapterLog;

import org.json.JSONObject;

import java.util.IdentityHashMap;
import java.util.Iterator;
import java.util.concurrent.ConcurrentHashMap;

public final class CrossProcessResultBridge {

    private static final String TAG = "OH_CrossProcResult";

    /** Internal ohParams key consumed by native startAbilityWithCaller to set OH requestCode. */
    public static final String WANT_PARAM_OH_REQUEST_CODE = "__android_oh_request_code";
    /** Want param carrying the exact Android resultCode (-1=RESULT_OK, 0=RESULT_CANCELED, ...). */
    public static final String WANT_PARAM_RESULT_CODE = "__android_result_code";
    /** Want param distinguishing a non-null empty result Intent from a null result Intent. */
    public static final String WANT_PARAM_RESULT_HAS_DATA = "__android_result_has_data";

    private static final String WANT_PARAM_ADAPTER_APP = "__android_adapter_app";
    private static final String WANT_PARAM_ANDROID_ACTION = "__android_action";
    private static final String WANT_PARAM_ANDROID_EXTRAS_JSON = "android_extras_json";

    private static final int MAX_PENDING_STARTS = 64;
    private static final int MAX_STASHED_FINISH_RESULTS = 64;

    public static final class PendingStart {
        public final IBinder resultTo;
        public final String resultWho;
        public final int requestCode;

        PendingStart(IBinder resultTo, String resultWho, int requestCode) {
            this.resultTo = resultTo;
            this.resultWho = resultWho;
            this.requestCode = requestCode;
        }
    }

    public static final class PendingResult {
        public final IBinder resultTo;
        public final String resultWho;

        PendingResult(IBinder resultTo, String resultWho) {
            this.resultTo = resultTo;
            this.resultWho = resultWho;
        }
    }

    public static final class PackedResult {
        public final String action;
        public final String uri;
        public final String type;
        public final String extrasJson;
        public final boolean hasData;

        PackedResult(String action, String uri, String type, String extrasJson, boolean hasData) {
            this.action = action;
            this.uri = uri;
            this.type = type;
            this.extrasJson = extrasJson;
            this.hasData = hasData;
        }
    }

    public static final class DecodedResult {
        public final int resultCode;
        public final Intent data;

        DecodedResult(int resultCode, Intent data) {
            this.resultCode = resultCode;
            this.data = data;
        }
    }

    /** Handoff from ATM.startActivity* -> bridgeStartAbility across V12 async pause. */
    private static final Object sStartLock = new Object();
    private static final IdentityHashMap<Intent, PendingStart> sPendingStarts =
            new IdentityHashMap<>();

    /** Active cross-process requests keyed by callerOhTokenAddr + ":" + requestCode. */
    private static final ConcurrentHashMap<String, PendingResult> sPendingResults =
            new ConcurrentHashMap<>();

    /** Stashed finishActivity(token, code, data) result Intents keyed by Activity IBinder. */
    private static final ConcurrentHashMap<IBinder, Intent> sFinishResults =
            new ConcurrentHashMap<>();

    private static Handler sMainHandler;

    private CrossProcessResultBridge() {}

    private static synchronized Handler mainHandler() {
        if (sMainHandler == null) {
            sMainHandler = new Handler(Looper.getMainLooper());
        }
        return sMainHandler;
    }

    private static String resultKey(long callerOhTokenAddr, int requestCode) {
        return callerOhTokenAddr + ":" + requestCode;
    }

    // ---- Caller side: attach -> register -> cancel / take ----

    public static void attachStartRequest(Intent intent, IBinder resultTo,
            String resultWho, int requestCode) {
        if (intent == null || resultTo == null || requestCode < 0) return;
        synchronized (sStartLock) {
            if (sPendingStarts.size() >= MAX_PENDING_STARTS) {
                sPendingStarts.clear();
            }
            sPendingStarts.put(intent, new PendingStart(resultTo, resultWho, requestCode));
        }
    }

    public static PendingStart consumeStartRequest(Intent intent) {
        if (intent == null) return null;
        synchronized (sStartLock) {
            return sPendingStarts.remove(intent);
        }
    }

    public static void registerPendingResult(long callerOhTokenAddr, int requestCode,
            IBinder resultTo, String resultWho) {
        if (callerOhTokenAddr == 0L || requestCode < 0 || resultTo == null) return;
        sPendingResults.put(resultKey(callerOhTokenAddr, requestCode),
                new PendingResult(resultTo, resultWho));
    }

    public static void cancelPendingResult(long callerOhTokenAddr, int requestCode) {
        if (callerOhTokenAddr == 0L || requestCode < 0) return;
        sPendingResults.remove(resultKey(callerOhTokenAddr, requestCode));
    }

    static PendingResult takePendingResult(long callerOhTokenAddr, int requestCode) {
        if (callerOhTokenAddr == 0L || requestCode < 0) return null;
        return sPendingResults.remove(resultKey(callerOhTokenAddr, requestCode));
    }

    // ---- Callee side: stash & pack finishActivity result Intent ----

    public static void stashFinishResult(IBinder token, Intent data) {
        if (token == null) return;
        if (data == null) {
            sFinishResults.remove(token);
            return;
        }
        if (sFinishResults.size() >= MAX_STASHED_FINISH_RESULTS) {
            sFinishResults.clear();
        }
        sFinishResults.put(token, new Intent(data));
    }

    public static Intent takeFinishResult(IBinder token) {
        if (token == null) return null;
        return sFinishResults.remove(token);
    }

    public static PackedResult packResultIntent(Intent data) {
        if (data == null) {
            return new PackedResult(null, null, null, null, false);
        }
        String action = data.getAction();
        Uri uriObj = data.getData();
        String uri = uriObj != null ? uriObj.toString() : null;
        String type = data.getType();
        String extrasJson = null;
        Bundle extras = data.getExtras();
        if (extras != null && !extras.isEmpty()) {
            extrasJson = IntentWantConverter.encodeExtrasJson(extras);
        }
        return new PackedResult(action, uri, type, extrasJson, true);
    }

    // ---- Receiver side: decode OH result Want JSON & deliver ResultInfo ----

    public static DecodedResult decodeResultWantJson(int ohResultCode, String resultWantJson) {
        int androidResultCode = ohResultCode;
        Intent resultIntent = null;
        boolean hasAdapterResultCode = false;
        boolean adapterCaller = false;

        if (resultWantJson != null && !resultWantJson.isEmpty()) {
            try {
                JSONObject w = new JSONObject(resultWantJson);
                JSONObject paramsObj = null;
                Object p = w.opt("parameters");
                if (p instanceof JSONObject) {
                    paramsObj = (JSONObject) p;
                } else if (p instanceof String && !((String) p).isEmpty()) {
                    try {
                        paramsObj = new JSONObject((String) p);
                    } catch (Throwable ignored) {}
                }

                if (paramsObj != null) {
                    adapterCaller = paramsObj.optBoolean(WANT_PARAM_ADAPTER_APP, false);
                    if (paramsObj.has(WANT_PARAM_RESULT_CODE)) {
                        androidResultCode = paramsObj.optInt(WANT_PARAM_RESULT_CODE, ohResultCode);
                        hasAdapterResultCode = true;
                    }
                }

                // OH AMS sends resultCode=-1 with empty Want on scheduler-died or
                // TerminateSelf without result.  On Android -1 is RESULT_OK, so only
                // preserve -1 when an adapter callee explicitly encoded it.
                if (!hasAdapterResultCode && ohResultCode == -1) {
                    androidResultCode = Activity.RESULT_CANCELED;
                }

                boolean hasData = paramsObj != null
                        && paramsObj.optBoolean(WANT_PARAM_RESULT_HAS_DATA, false);
                String action = w.optString("action", "");
                if ((action == null || action.isEmpty()) && paramsObj != null) {
                    action = paramsObj.optString(WANT_PARAM_ANDROID_ACTION, "");
                }
                String uri = w.optString("uri", "");
                String type = w.optString("type", "");
                String androidExtras = paramsObj != null
                        ? paramsObj.optString(WANT_PARAM_ANDROID_EXTRAS_JSON, "") : "";

                Bundle ohExtras = null;
                if (!adapterCaller && paramsObj != null) {
                    ohExtras = extractNonSystemOhParams(paramsObj);
                }

                boolean anyField = hasData
                        || (action != null && !action.isEmpty())
                        || (uri != null && !uri.isEmpty())
                        || (type != null && !type.isEmpty())
                        || (androidExtras != null && !androidExtras.isEmpty())
                        || (ohExtras != null && !ohExtras.isEmpty());

                if (anyField) {
                    Intent out = new Intent();
                    if (action != null && !action.isEmpty()) {
                        out.setAction(action);
                    }
                    Uri parsedUri = (uri != null && !uri.isEmpty()) ? Uri.parse(uri) : null;
                    boolean hasType = type != null && !type.isEmpty();
                    if (parsedUri != null && hasType) {
                        out.setDataAndType(parsedUri, type);
                    } else if (parsedUri != null) {
                        out.setData(parsedUri);
                    } else if (hasType) {
                        out.setType(type);
                    }
                    if (androidExtras != null && !androidExtras.isEmpty()) {
                        Bundle decoded = IntentWantConverter.decodeExtrasJson(androidExtras);
                        if (decoded != null && !decoded.isEmpty()) {
                            out.putExtras(decoded);
                        }
                    } else if (ohExtras != null && !ohExtras.isEmpty()) {
                        out.putExtras(ohExtras);
                    }
                    resultIntent = out;
                }
            } catch (Throwable t) {
                AdapterLog.w(TAG, "decodeResultWantJson failed: " + t);
                if (!hasAdapterResultCode && ohResultCode == -1) {
                    androidResultCode = Activity.RESULT_CANCELED;
                }
            }
        } else if (ohResultCode == -1) {
            androidResultCode = Activity.RESULT_CANCELED;
        }

        return new DecodedResult(androidResultCode, resultIntent);
    }

    private static Bundle extractNonSystemOhParams(JSONObject paramsObj) {
        Bundle b = new Bundle();
        Iterator<String> keys = paramsObj.keys();
        while (keys.hasNext()) {
            String k = keys.next();
            if (k == null || k.startsWith("ohos.") || k.startsWith("__android_")
                    || k.equals("moduleName") || k.equals("abilityName")
                    || k.equals("bundleName") || k.equals(WANT_PARAM_ANDROID_EXTRAS_JSON)) {
                continue;
            }
            Object v = paramsObj.opt(k);
            if (v instanceof String) {
                b.putString(k, (String) v);
            } else if (v instanceof Integer) {
                b.putInt(k, (Integer) v);
            } else if (v instanceof Long) {
                b.putLong(k, (Long) v);
            } else if (v instanceof Boolean) {
                b.putBoolean(k, (Boolean) v);
            } else if (v instanceof Double) {
                b.putDouble(k, (Double) v);
            }
        }
        return b;
    }

    public static void onSendResult(long tokenAddr, int requestCode,
            int ohResultCode, String resultWantJson) {
        PendingResult pending = takePendingResult(tokenAddr, requestCode);
        IBinder targetToken = pending != null ? pending.resultTo : null;
        String resultWho = pending != null ? pending.resultWho : null;
        if (targetToken == null && tokenAddr != 0L) {
            targetToken = adapter.core.OhTokenRegistry.findByOhToken(tokenAddr);
        }
        if (targetToken == null) {
            AdapterLog.w(TAG, "onSendResult: no caller token for ohToken=0x"
                    + Long.toHexString(tokenAddr) + " req=" + requestCode + " — dropped");
            return;
        }
        DecodedResult decoded = decodeResultWantJson(ohResultCode, resultWantJson);
        final IBinder fToken = targetToken;
        final ResultInfo info = new ResultInfo(resultWho, requestCode,
                decoded.resultCode, decoded.data);
        AdapterLog.i(TAG, "onSendResult: ohToken=0x" + Long.toHexString(tokenAddr)
                + " req=" + requestCode + " ohRes=" + ohResultCode
                + " -> androidRes=" + decoded.resultCode
                + " hasData=" + (decoded.data != null));
        mainHandler().post(() -> PermissionRequestBridge.deliver(fToken, info));
    }

    /** Test-only reset helper for deterministic unit tests. */
    static void clearForTest() {
        synchronized (sStartLock) {
            sPendingStarts.clear();
        }
        sPendingResults.clear();
        sFinishResults.clear();
    }
}
