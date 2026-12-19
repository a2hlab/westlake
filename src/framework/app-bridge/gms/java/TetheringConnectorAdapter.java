/*
 * TetheringConnectorAdapter.java
 *
 * In-process ITetheringConnector.Stub adapter for "tethering".
 * AOSP TetheringManager waits up to 60s for callbacks on requests such as isTetheringSupported()
 * and getTetherable*Regexs() (which dereference mTetheringConfiguration populated by
 * ITetheringEventCallback.onCallbackStarted), throwing IllegalStateException / NPE when
 * getService("tethering") is null or drops the initial callback.
 *
 * Answers every request honestly as a device that does not support tethering:
 *   - Authorized IIntResultListener calls -> TETHER_ERROR_UNSUPPORTED (3)
 *   - Authorized requestLatestTetheringEntitlementResult -> TETHER_ERROR_ENTITLEMENT_UNKNOWN (13)
 *   - Authorized registerTetheringEventCallback -> immediately delivers onCallbackStarted with
 *     empty TetheringConfigurationParcel and TetherStatesParcel off the caller's thread.
 *   - Unauthorized or non-local callers -> TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION /
 *     TETHER_ERROR_NO_ACCESS_TETHERING_PERMISSION.
 */
package adapter.gms;

import android.Manifest;
import android.app.ActivityThread;
import android.net.IIntResultListener;
import android.net.ITetheringConnector;
import android.net.ITetheringEventCallback;
import android.net.NetworkStack;
import android.net.TetherStatesParcel;
import android.net.TetheredClient;
import android.net.TetheringCallbackStartedParcel;
import android.net.TetheringConfigurationParcel;
import android.net.TetheringInterface;
import android.net.TetheringManager;
import android.net.TetheringRequestParcel;
import android.os.Binder;
import android.os.Process;
import android.os.RemoteException;
import android.os.ResultReceiver;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

public final class TetheringConnectorAdapter extends ITetheringConnector.Stub {

    private static final String TAG = "OH_TetheringAdapter";
    private static volatile TetheringConnectorAdapter sInstance;
    // Local callbacks may enter app code that awaits another manager's startup.
    private static final Executor CALLBACKS = Executors.newCachedThreadPool(task -> {
        Thread thread = new Thread(task, "OH_TetheringCallbacks");
        thread.setDaemon(true);
        return thread;
    });

    private TetheringConnectorAdapter() {}

    public static TetheringConnectorAdapter getInstance() {
        TetheringConnectorAdapter inst = sInstance;
        if (inst == null) {
            synchronized (TetheringConnectorAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new TetheringConnectorAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private static boolean hasPermission(String permission) {
        return GmsStubPermissions.hasPermission(permission);
    }

    private static boolean isLocalCaller(String callerPackage) {
        return Binder.getCallingUid() == Process.myUid()
                && callerPackage != null && callerPackage.equals(ActivityThread.currentPackageName());
    }

    private static boolean canChangeTethering(String callerPackage) {
        return isLocalCaller(callerPackage) && hasPermission(Manifest.permission.TETHER_PRIVILEGED);
    }

    private static void replyUnsupported(String op, String callerPackage, IIntResultListener receiver) {
        int result = canChangeTethering(callerPackage)
                ? TetheringManager.TETHER_ERROR_UNSUPPORTED
                : TetheringManager.TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION;
        reply(op, receiver, result);
    }

    private static void reply(String op, IIntResultListener receiver, int result) {
        AdapterLog.bridged(TAG, op + " -> " + result);
        if (receiver == null) {
            return;
        }
        CALLBACKS.execute(() -> {
            try {
                receiver.onResult(result);
            } catch (RemoteException ignored) {
                // Caller went away before receiving the oneway reply.
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "Tethering result listener failed: " + e);
            }
        });
    }

    private static TetheringCallbackStartedParcel buildEmptyStartedParcel() {
        TetheringConfigurationParcel config = new TetheringConfigurationParcel();
        config.tetherableUsbRegexs = new String[0];
        config.tetherableWifiRegexs = new String[0];
        config.tetherableBluetoothRegexs = new String[0];
        config.legacyDhcpRanges = new String[0];
        config.provisioningApp = new String[0];
        config.provisioningAppNoUi = "";

        TetherStatesParcel states = new TetherStatesParcel();
        states.availableList = new TetheringInterface[0];
        states.tetheredList = new TetheringInterface[0];
        states.localOnlyList = new TetheringInterface[0];
        states.erroredIfaceList = new TetheringInterface[0];
        states.lastErrorList = new int[0];

        TetheringCallbackStartedParcel parcel = new TetheringCallbackStartedParcel();
        parcel.supportedTypes = 0L;
        parcel.upstreamNetwork = null;
        parcel.config = config;
        parcel.states = states;
        parcel.tetheredClients = Collections.<TetheredClient>emptyList();
        parcel.offloadStatus = TetheringManager.TETHER_HARDWARE_OFFLOAD_STOPPED;
        return parcel;
    }

    @Override
    public void tether(String iface, String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        replyUnsupported("tether", callerPkg, receiver);
    }

    @Override
    public void untether(String iface, String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        replyUnsupported("untether", callerPkg, receiver);
    }

    @Override
    public void setUsbTethering(boolean enable, String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        replyUnsupported("setUsbTethering", callerPkg, receiver);
    }

    @Override
    public void startTethering(TetheringRequestParcel request, String callerPkg,
            String callingAttributionTag, IIntResultListener receiver) {
        boolean onlyAllowPrivileged = request != null
                && (request.exemptFromEntitlementCheck || request.interfaceName != null);
        boolean allowed = isLocalCaller(callerPkg)
                && (!onlyAllowPrivileged
                        || hasPermission(Manifest.permission.NETWORK_STACK)
                        || hasPermission(NetworkStack.PERMISSION_MAINLINE_NETWORK_STACK)
                        || hasPermission(Manifest.permission.NETWORK_SETTINGS))
                && hasPermission(Manifest.permission.TETHER_PRIVILEGED);
        reply("startTethering", receiver, allowed
                ? TetheringManager.TETHER_ERROR_UNSUPPORTED
                : TetheringManager.TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION);
    }

    @Override
    public void stopTethering(int type, String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        replyUnsupported("stopTethering", callerPkg, receiver);
    }

    @Override
    public void stopTetheringRequest(TetheringManager.TetheringRequest request, String callerPkg,
            String callingAttributionTag, IIntResultListener receiver) {
        replyUnsupported("stopTetheringRequest", callerPkg, receiver);
    }

    @Override
    public void requestLatestTetheringEntitlementResult(int type, ResultReceiver receiver,
            boolean showEntitlementUi, String callerPkg, String callingAttributionTag) {
        if (receiver == null) {
            return;
        }
        int entitlementResult = canChangeTethering(callerPkg)
                ? TetheringManager.TETHER_ERROR_ENTITLEMENT_UNKNOWN
                : TetheringManager.TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION;
        CALLBACKS.execute(() -> {
            try {
                receiver.send(entitlementResult, null);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "Tethering entitlement listener failed: " + e);
            }
        });
    }

    @Override
    public void registerTetheringEventCallback(ITetheringEventCallback callback, String callerPkg) {
        if (callback == null) {
            return;
        }
        boolean allowed = isLocalCaller(callerPkg)
                && (hasPermission(Manifest.permission.TETHER_PRIVILEGED)
                        || hasPermission(Manifest.permission.ACCESS_NETWORK_STATE));
        CALLBACKS.execute(() -> {
            try {
                if (!allowed) {
                    callback.onCallbackStopped(
                            TetheringManager.TETHER_ERROR_NO_ACCESS_TETHERING_PERMISSION);
                } else {
                    callback.onCallbackStarted(buildEmptyStartedParcel());
                }
            } catch (RemoteException ignored) {
                // Caller went away before receiving the oneway initial callback.
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "Tethering registration callback failed: " + e);
            }
        });
    }

    @Override
    public void unregisterTetheringEventCallback(ITetheringEventCallback callback, String callerPkg) {
        AdapterLog.bridged(TAG, "unregisterTetheringEventCallback -> no-op");
    }

    @Override
    public void isTetheringSupported(String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        int result = (isLocalCaller(callerPkg)
                && (hasPermission(Manifest.permission.TETHER_PRIVILEGED)
                        || hasPermission(Manifest.permission.WRITE_SETTINGS)
                        || hasPermission(Manifest.permission.ACCESS_NETWORK_STATE)))
                ? TetheringManager.TETHER_ERROR_UNSUPPORTED
                : TetheringManager.TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION;
        reply("isTetheringSupported", receiver, result);
    }

    @Override
    public void stopAllTethering(String callerPkg, String callingAttributionTag,
            IIntResultListener receiver) {
        replyUnsupported("stopAllTethering", callerPkg, receiver);
    }

    @Override
    public void setPreferTestNetworks(boolean prefer, IIntResultListener listener) {
        int result = hasPermission(Manifest.permission.NETWORK_SETTINGS)
                ? TetheringManager.TETHER_ERROR_UNSUPPORTED
                : TetheringManager.TETHER_ERROR_NO_CHANGE_TETHERING_PERMISSION;
        reply("setPreferTestNetworks", listener, result);
    }
}
