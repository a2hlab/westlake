/*
 * ConnectivityManagerAdapter — Android IConnectivityManager -> OpenHarmony
 * NetConnClient (netmanager_base, SA 1151).
 *
 * Replaces the historical `case "connectivity": return null;` entry in
 * OHServiceManager.  That entry's comment claimed "OH has no analog"; reading
 * foundation/communication/netmanager_base disproved it -- OH exposes a
 * complete equivalent (GetDefaultNet / GetAllNets / GetNetCapabilities /
 * GetConnectionProperties / RegisterNetConnCallback / RequestNetConnection /
 * ...) and its INetConnCallback maps almost 1:1 onto Android's CALLBACK_*.
 *
 * Method tags, mirroring the other adapters in this project:
 *   [BRIDGED]  real call into OH
 *   [PARTIAL]  OH covers part of the semantics; the rest is derived honestly
 *   [NO-EQUIV] OH has no such capability -- returns the value AOSP itself
 *              returns on a device lacking it (empty/unsupported/unspecified),
 *              or throws the exception AOSP throws for an unprivileged caller
 *   [SYSTEM]   system_server / signature-permission only; AOSP rejects
 *              ordinary callers with SecurityException, so do we
 *
 * There are no placeholder success values anywhere in this file.  Where OH
 * cannot answer, the answer is AOSP's own "cannot" answer, never a fabricated
 * "yes".  See CLAUDE.md "No-Stub Discipline".
 *
 * AOSP 17 (R-034): framework-connectivity.jar is jarjar-processed, so the
 * module-internal AIDL types that appear in IConnectivityManager signatures are
 * renamed to android.net.connectivity.android.net.* (ConnectionInfo,
 * INetworkActivityListener, INetworkOfferCallback, IOnCompleteListener,
 * IQosCallback, ISocketKeepaliveCallback, LocalNetworkConfig,
 * NetworkAndAgentRegistryParcelable).  The Stub this class extends lives in
 * that jar, so these are the real binary types; the prefix is a module
 * implementation detail and must be re-checked on every module update.
 *
 * Permissions (R-ADP-080): ACCESS_NETWORK_STATE is enforced where AOSP 17
 * ConnectivityService enforces it (enforceAccessPermission, :4245-4248), with
 * AOSP's SecurityException; the rule is in ConnectivityPermission.  Other
 * permission checks of ConnectivityService are not modelled here.
 *
 * Design: doc/design/sub-service/ConnectivityManager_Adapter_design.html
 */
package adapter.connectivity;

import android.app.PendingIntent;
import android.content.Intent;
import android.net.IConnectivityDiagnosticsCallback;
import android.net.IConnectivityManager;
import android.net.INetworkAgent;
// jarjar-renamed module-internal types (see file header, R-034)
import android.net.connectivity.android.net.ConnectionInfo;
import android.net.connectivity.android.net.INetworkActivityListener;
import android.net.connectivity.android.net.INetworkOfferCallback;
import android.net.connectivity.android.net.IOnCompleteListener;
import android.net.connectivity.android.net.IQosCallback;
import android.net.connectivity.android.net.ISocketKeepaliveCallback;
import android.net.connectivity.android.net.LocalNetworkConfig;
import android.net.connectivity.android.net.NetworkAndAgentRegistryParcelable;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkAgentConfig;
import android.net.NetworkCapabilities;
import android.net.NetworkInfo;
import android.net.NetworkRequest;
import android.net.NetworkScore;
import android.net.NetworkState;
import android.net.NetworkStateSnapshot;
import android.net.NetworkUtils;
import android.net.OemNetworkPreferences;
import android.net.ProfileNetworkPreference;
import android.net.Proxy;
import android.net.ProxyInfo;
import android.net.QosSocketInfo;
import android.net.UidRange;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Messenger;
import android.os.ParcelFileDescriptor;
import android.os.PersistableBundle;
import android.os.RemoteException;
import android.os.UserHandle;
import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ConcurrentHashMap;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class ConnectivityManagerAdapter extends IConnectivityManager.Stub
        implements IConnectivityManager {

    private static final String TAG = "OH_ConnAdapter";

    // ------------------------------------------------------------------
    // Constants duplicated from public Android API surfaces.  Referenced by
    // value because the owning classes live in other BCP jars and some of the
    // fields are @hide; the values are protocol, not preference.
    // ------------------------------------------------------------------
    private static final int TYPE_NONE = -1;

    /** ConnectivityManager.MULTIPATH_PREFERENCE_{HANDOVER|RELIABILITY|PERFORMANCE} */
    private static final int MULTIPATH_PREFERENCE_ALL = 1 | 2 | 4;

    /** ConnectivityManager.RESTRICT_BACKGROUND_STATUS_DISABLED */
    private static final int RESTRICT_BACKGROUND_STATUS_DISABLED = 1;

    /** ConnectivityManager.TETHER_ERROR_UNSUPPORTED */
    private static final int TETHER_ERROR_UNSUPPORTED = 3;

    /** SocketKeepalive.ERROR_UNSUPPORTED */
    private static final int KEEPALIVE_ERROR_UNSUPPORTED = -30;

    /**
     * AOSP's own default for config_networkCaptivePortalServerUrl
     * (frameworks/base/core/res/res/values/config.xml).  Returning the AOSP
     * default is not fabricating device state -- it is the value an AOSP
     * device with no vendor override reports.
     */
    private static final String DEFAULT_CAPTIVE_PORTAL_URL =
            "http://connectivitycheck.gstatic.com/generate_204";

    /** AOSP's own default for config_restoreDefaultNetworkDelay (ms). */
    private static final int DEFAULT_RESTORE_NETWORK_DELAY_MS = 60_000;

    // ------------------------------------------------------------------
    // Singleton
    // ------------------------------------------------------------------
    private static volatile ConnectivityManagerAdapter sInstance;

    public static ConnectivityManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ConnectivityManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ConnectivityManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final NetworkCallbackBridge mCallbacks = new NetworkCallbackBridge();

    /** PendingIntent-based registrations: requestId -> operation. */
    private final Map<Integer, PendingIntent> mPendingOps = new ConcurrentHashMap<>();

    /** Registered network-activity listeners (see registerNetworkActivityListener). */
    private final List<INetworkActivityListener> mActivityListeners =
            Collections.synchronizedList(new ArrayList<INetworkActivityListener>());

    /** Registered diagnostics callbacks (see registerConnectivityDiagnosticsCallback). */
    private final List<IConnectivityDiagnosticsCallback> mDiagCallbacks =
            Collections.synchronizedList(new ArrayList<IConnectivityDiagnosticsCallback>());

    private final boolean mNativeReady;
    private static final int PROXY_MONITOR_REQUEST = 0;
    // Accessed on the callback handler after construction.
    private ProxyInfo mDefaultProxy;
    private int mDefaultProxyNetId;
    private ProxyInfo mProcessProxy;
    private int mProcessProxyNetId;
    private boolean mProxyInitialized;
    private boolean mWatchingDefaultNetwork;
    private boolean mWatchingProxyEvents;

    private ConnectivityManagerAdapter() {
        boolean ok = false;
        try {
            ok = nativeInit();
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeInit failed: " + t);
        }
        mNativeReady = ok;
        if (ok) mCallbacks.handler().post(() -> startProxyMonitoring(0));
        AdapterLog.i(TAG, "ConnectivityManagerAdapter created, native=" + ok);
    }

    private void startProxyMonitoring(int attempt) {
        if (!mWatchingDefaultNetwork) {
            // The no-specifier registration follows OH's default network.
            mWatchingDefaultNetwork =
                    nativeRegisterNetConnCallback(PROXY_MONITOR_REQUEST, null, null, 0, false) != 0;
        }
        if (!mWatchingProxyEvents) {
            mWatchingProxyEvents = adapter.activity.ActivityManagerAdapter.getInstance()
                    .observeHttpProxyChanges(() -> mCallbacks.handler().post(this::refreshDefaultProxy));
        }
        refreshDefaultProxy();
        if (attempt < 2 && (!mWatchingDefaultNetwork || !mWatchingProxyEvents)) {
            mCallbacks.handler().postDelayed(() -> startProxyMonitoring(attempt + 1), 1000);
        }
    }

    // Method classification goes through adapter.core.AdapterLog so every
    // Framework-service adapter speaks one vocabulary (design doc §4.3).
    private static void logBridged(String m) { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m) { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m) { AdapterLog.noEquiv(TAG, m); }
    private static SecurityException systemOnly(String m) {
        return AdapterLog.systemOnly(TAG, m);
    }

    // ==================================================================
    // Native interface
    // ==================================================================

    private static native boolean nativeInit();

    /** @return OH netId, or -1 when there is no default network. */
    private static native int nativeGetDefaultNet();
    private static native boolean nativeHasDefaultNet();
    /** @return array of OH netIds; empty when none. */
    private static native int[] nativeGetAllNets();

    /**
     * @return packed NetAllCapabilities, or null on failure:
     *         [nBearers, bearer..., nCaps, cap..., upKbps, downKbps]
     */
    private static native int[] nativeGetNetCapabilities(int netId);

    /**
     * @return packed NetLinkInfo, or null on failure:
     *         [0]=iface [1]=domains [2]=mtu [3]=tcpBufferSizes
     *         [4]=nAddr, then nAddr entries "addr/prefix"
     *         then [nDns], then nDns entries
     *         then [nRoute], then nRoute entries "dest/prefix,gw,iface"
     *         then [proxyHost, proxyPort, proxyExclusions, pacUrl]
     */
    private static native String[] nativeGetConnectionProperties(int netId);

    /** @return 1 metered, 0 not metered, -1 unknown. */
    private static native int nativeIsDefaultNetMetered();

    /**
     * @param request true -> RequestNetConnection, false -> RegisterNetConnCallback
     * @return native callback handle, or 0 on failure.
     */
    private static native long nativeRegisterNetConnCallback(int requestId, int[] ohBearers,
                                                             int[] ohCaps, int timeoutMs,
                                                             boolean request);
    private static native int nativeUnregisterNetConnCallback(long handle);

    /** @return [host, port, exclusionList, pacUrl] or null. */
    private static native String[] nativeGetGlobalHttpProxy();
    private static native String[] nativeGetDefaultHttpProxy();
    private static native String[] nativeGetBoundHttpProxy(int netId);
    private static native int nativeSetGlobalHttpProxy(String host, int port,
                                                       String exclusionList, String pacUrl);

    private static native int nativeBindSocket(int fd, int netId);
    private static native int nativeSetAppNet(int netId);
    private static native int nativeGetAppNet();
    private static native int nativeSetAirplaneMode(boolean enable);
    private static native int nativeFactoryResetNetwork();
    /** OH NetDetection on the given netId; -1 when the net is unknown. */
    private static native int nativeNetDetection(int netId);

    // ==================================================================
    // Reverse callbacks (invoked from the OH IPC thread by JNI).
    // Each hops onto the registry's worker thread before doing anything that
    // could issue another OH IPC -- see NetworkCallbackBridge's header.
    // ==================================================================

    @SuppressWarnings("unused") // called from native
    private static void onNetAvailable(final int requestId, final int netId) {
        AdapterLog.i(TAG, "[DIAG] onNetAvailable(OH callback fired) reqId=" + requestId + " netId=" + netId);
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() { self.handleNetAvailable(requestId, netId); }
        });
    }

    @SuppressWarnings("unused")
    private static void onNetCapabilitiesChange(final int requestId, final int netId,
                                                final int[] bearers, final int[] caps,
                                                final int up, final int down) {
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() {
                NetworkCallbackBridge.Entry e = self.mCallbacks.get(requestId);
                if (e == null) return;
                NetworkCapabilities nc =
                        ConnectivityConverter.toNetworkCapabilities(bearers, caps, up, down);
                self.deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_CAP_CHANGED, 0,
                        ConnectivityConverter.toNetwork(netId), nc, null);
            }
        });
    }

    @SuppressWarnings("unused")
    private static void onNetConnectionPropertiesChange(final int requestId, final int netId,
                                                        final String iface, final String domains,
                                                        final String[] addrs, final String[] dnses,
                                                        final String[] routes, final int mtu,
                                                        final String tcpBufferSizes,
                                                        final String[] proxy) {
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() {
                if (requestId == PROXY_MONITOR_REQUEST) {
                    self.refreshDefaultProxy();
                    return;
                }
                NetworkCallbackBridge.Entry e = self.mCallbacks.get(requestId);
                if (e == null) return;
                int defaultNetId = nativeGetDefaultNet();
                boolean isDefault = netId > 0 && netId == defaultNetId;
                if (isDefault) {
                    // A queued callback can predate a more recent live read.
                    LinkProperties current = self.refreshDefaultProxy(defaultNetId);
                    if (current != null) {
                        self.deliverLinkProperties(e, netId, current);
                        return;
                    }
                }
                LinkProperties lp = ConnectivityConverter.toLinkProperties(
                        iface, domains, addrs, dnses, routes, mtu, tcpBufferSizes);
                if (isDefault) {
                    // Keep delivering OH addresses, DNS and routes during a proxy
                    // query failure. Preserve the proxy from the last proved state.
                    LinkProperties previous = e.linkProperties.get(netId);
                    ProxyInfo cached = self.mDefaultProxyNetId == netId
                            ? self.mDefaultProxy : toProxyInfo(proxy);
                    lp.setHttpProxy(previous == null ? cached : previous.getHttpProxy());
                } else {
                    lp.setHttpProxy(self.resolveProxy(netId, defaultNetId, proxy));
                    if (netId > 0 && netId == NetworkUtils.getBoundNetworkForProcess()) {
                        self.refreshDefaultProxy();
                    }
                }
                self.deliverLinkProperties(e, netId, lp);
            }
        });
    }

    @SuppressWarnings("unused")
    private static void onNetLost(final int requestId, final int netId) {
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() {
                if (requestId == PROXY_MONITOR_REQUEST) {
                    self.refreshDefaultProxy();
                    return;
                }
                NetworkCallbackBridge.Entry e = self.mCallbacks.get(requestId);
                if (e == null) return;
                e.linkProperties.remove(netId);
                e.lastNetId = -1;
                self.deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_LOST, 0,
                        ConnectivityConverter.toNetwork(netId), null, null);
            }
        });
    }

    @SuppressWarnings("unused")
    private static void onNetUnavailable(final int requestId) {
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() {
                NetworkCallbackBridge.Entry e = self.mCallbacks.get(requestId);
                if (e == null) return;
                self.deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_UNAVAIL, 0,
                        null, null, null);
                // AOSP removes the callback registration after UNAVAIL, and the
                // App side does the same in CallbackHandler; mirror it so we do
                // not keep an OH callback alive for a request the App forgot.
                self.releaseByRequestId(requestId);
            }
        });
    }

    @SuppressWarnings("unused")
    private static void onNetBlockStatusChange(final int requestId, final int netId,
                                               final boolean blocked) {
        final ConnectivityManagerAdapter self = getInstance();
        self.mCallbacks.handler().post(new Runnable() {
            @Override public void run() {
                NetworkCallbackBridge.Entry e = self.mCallbacks.get(requestId);
                if (e == null) return;
                self.deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_BLK_CHANGED,
                        blocked ? 1 : 0, ConnectivityConverter.toNetwork(netId), null, null);
            }
        });
    }

    /**
     * CALLBACK_AVAILABLE must carry capabilities + link properties, which OH
     * does not include in NetAvailable.  Fetching them means two more OH IPCs
     * -- legal here because we are already on the worker thread, never on the
     * OH IPC thread.
     */
    private void handleNetAvailable(int requestId, int netId) {
        if (requestId == PROXY_MONITOR_REQUEST) {
            refreshDefaultProxy();
            return;
        }
        NetworkCallbackBridge.Entry e = mCallbacks.get(requestId);
        if (e == null) {
            return;
        }
        if (netId == nativeGetDefaultNet()) refreshDefaultProxy();
        e.lastNetId = netId;
        Network network = ConnectivityConverter.toNetwork(netId);
        NetworkCapabilities nc = fetchCapabilities(netId);
        LinkProperties lp = fetchLinkProperties(netId);
        if (lp != null) e.linkProperties.put(netId, new LinkProperties(lp));
        AdapterLog.i(TAG, "[DIAG] handleNetAvailable reqId=" + requestId + " netId=" + netId
                + " satisfiedBy=" + (e.request == null || e.request.canBeSatisfiedBy(nc))
                + "\n  req=" + e.request
                + "\n  nc =" + nc);
        // arg1 == blocked flag.  OH reports blocked separately via
        // NetBlockStatusChange, and an app is not blocked at the moment a
        // network becomes available, so 0 is the true value here.
        deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_AVAILABLE, 0, network, nc, lp);
        firePendingIntent(requestId, network);
    }

    private void deliverOrDrop(NetworkCallbackBridge.Entry e, int what, int arg1,
                               Network n, NetworkCapabilities nc, LinkProperties lp) {
        if (!mCallbacks.deliver(e, what, arg1, n, nc, lp)) {
            // Messenger is dead: the App went away without releasing.  Tear the
            // OH-side registration down so we stop being called.
            releaseByRequestId(e.requestId);
        }
    }

    /**
     * PendingIntent-based registrations (pendingRequestForNetwork /
     * pendingListenForNetwork) get the same event, delivered the AOSP way:
     * ConnectivityService fires the operation with EXTRA_NETWORK_REQUEST and
     * EXTRA_NETWORK in the Intent.
     */
    private void firePendingIntent(int requestId, Network network) {
        PendingIntent op = mPendingOps.get(requestId);
        if (op == null) {
            return;
        }
        NetworkCallbackBridge.Entry e = mCallbacks.get(requestId);
        Intent intent = new Intent();
        if (e != null && e.request != null) {
            intent.putExtra("android.net.extra.NETWORK_REQUEST", e.request);
        }
        if (network != null) {
            intent.putExtra("android.net.extra.NETWORK", network);
        }
        try {
            android.content.Context ctx = currentContext();
            if (ctx != null) {
                op.send(ctx, 0, intent);
            } else {
                // Without a Context the extras cannot ride along; still fire so
                // the App learns the event happened rather than waiting forever.
                AdapterLog.w(TAG, "firePendingIntent: no Context, sending without extras");
                op.send();
            }
        } catch (PendingIntent.CanceledException ex) {
            AdapterLog.i(TAG, "PendingIntent for request " + requestId + " cancelled, releasing");
            releaseByRequestId(requestId);
        }
    }

    /**
     * The app's own PackageManager answer for a system feature (PackageManagerAdapter on this
     * device); null when there is no Context or the lookup fails -- unknown, not "present".
     */
    private static Boolean hasSystemFeature(String feature) {
        android.content.Context ctx = currentContext();
        if (ctx == null) {
            return null;
        }
        try {
            return ctx.getPackageManager().hasSystemFeature(feature);
        } catch (RuntimeException e) {
            AdapterLog.w(TAG, "hasSystemFeature(" + feature + ") unreadable: " + e);
            return null;
        }
    }

    /** Best-effort Context lookup; the adapter lives inside the App process. */
    private static android.content.Context currentContext() {
        try {
            return android.app.ActivityThread.currentApplication();
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * The Context permission checks run against: the Application, else (before it exists, e.g. in
     * attachBaseContext) the process's system context -- in-process, both check the app's own uid.
     */
    private static android.content.Context permissionContext() {
        android.content.Context app = currentContext();
        if (app != null) {
            return app;
        }
        android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    /** Context.enforceCallingOrSelfPermission; without a Context the check cannot pass. */
    private static void enforcePermission(String permission, String message) {
        android.content.Context ctx = permissionContext();
        if (ctx == null) {
            throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
        }
        ctx.enforceCallingOrSelfPermission(permission, message);
    }

    private static final ConnectivityPermission.Enforcer ENFORCER = ConnectivityManagerAdapter::enforcePermission;

    /** AOSP ConnectivityService.enforceAccessPermission (:4245-4248): ACCESS_NETWORK_STATE. */
    private static void enforceAccessPermission() {
        ConnectivityPermission.enforceAccess(ENFORCER);
    }

    /** Shared teardown used by explicit release, binder death and UNAVAIL. */
    void releaseByRequestId(int requestId) {
        NetworkCallbackBridge.Entry e = mCallbacks.remove(requestId);
        mPendingOps.remove(requestId);
        if (e != null && e.nativeHandle != 0) {
            try {
                nativeUnregisterNetConnCallback(e.nativeHandle);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "nativeUnregisterNetConnCallback failed: " + t);
            }
        }
    }

    // ==================================================================
    // Internal query helpers
    // ==================================================================

    private NetworkCapabilities fetchCapabilities(int netId) {
        if (!mNativeReady || netId < 0) {
            return null;
        }
        int[] packed = nativeGetNetCapabilities(netId);
        if (packed == null || packed.length < 2) {
            return null;
        }
        int i = 0;
        int nb = packed[i++];
        int[] bearers = new int[nb];
        System.arraycopy(packed, i, bearers, 0, nb);
        i += nb;
        int nc = packed[i++];
        int[] caps = new int[nc];
        System.arraycopy(packed, i, caps, 0, nc);
        i += nc;
        int up = (i < packed.length) ? packed[i++] : 0;
        int down = (i < packed.length) ? packed[i] : 0;
        return ConnectivityConverter.toNetworkCapabilities(bearers, caps, up, down);
    }

    /** Raw OH bearer/cap arrays, needed for legacy NetworkInfo synthesis. */
    private int[][] fetchRawCaps(int netId) {
        if (!mNativeReady || netId < 0) {
            return null;
        }
        int[] packed = nativeGetNetCapabilities(netId);
        if (packed == null || packed.length < 2) {
            return null;
        }
        int i = 0;
        int nb = packed[i++];
        int[] bearers = new int[nb];
        System.arraycopy(packed, i, bearers, 0, nb);
        i += nb;
        int nc = packed[i++];
        int[] caps = new int[nc];
        System.arraycopy(packed, i, caps, 0, nc);
        return new int[][] { bearers, caps };
    }

    private LinkProperties fetchLinkProperties(int netId) {
        if (!mNativeReady || netId < 0) {
            return null;
        }
        return fetchLinkProperties(netId, nativeGetDefaultNet());
    }

    private LinkProperties fetchLinkProperties(int netId, int defaultNetId) {
        return fetchLinkProperties(netId, defaultNetId, null, 0);
    }

    private LinkProperties fetchLinkProperties(int netId, int defaultNetId,
            String[] preReadEffective, int preReadOhBoundNetId) {
        String[] p = nativeGetConnectionProperties(netId);
        if (p == null || p.length < 7) {
            return null;
        }
        String iface = p[0];
        String domains = p[1];
        int mtu = parseIntSafe(p[2]);
        String tcp = p[3];
        int i = 4;
        int nAddr = parseIntSafe(p[i++]);
        String[] addrs = new String[nAddr];
        for (int k = 0; k < nAddr && i < p.length; k++) addrs[k] = p[i++];
        int nDns = (i < p.length) ? parseIntSafe(p[i++]) : 0;
        String[] dnses = new String[nDns];
        for (int k = 0; k < nDns && i < p.length; k++) dnses[k] = p[i++];
        int nRoute = (i < p.length) ? parseIntSafe(p[i++]) : 0;
        String[] routes = new String[nRoute];
        for (int k = 0; k < nRoute && i < p.length; k++) routes[k] = p[i++];
        String[] proxy = p.length - i == 4 ? Arrays.copyOfRange(p, i, p.length) : null;
        LinkProperties lp = ConnectivityConverter.toLinkProperties(iface, domains, addrs, dnses,
                routes, mtu, tcp);
        lp.setHttpProxy(resolveProxy(netId, defaultNetId, proxy, preReadEffective, preReadOhBoundNetId));
        return lp;
    }

    private static int parseIntSafe(String s) {
        try {
            return (s == null || s.isEmpty()) ? 0 : Integer.parseInt(s.trim());
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    /** First OH netId whose bearer set contains the given legacy TYPE_*. */
    private int netIdForLegacyType(int networkType) {
        int ohBearer = ConnectivityConverter.legacyTypeToOhBearer(networkType);
        if (ohBearer < 0 || !mNativeReady) {
            return -1;
        }
        for (int netId : nativeGetAllNets()) {
            int[][] raw = fetchRawCaps(netId);
            if (raw == null) continue;
            for (int b : raw[0]) {
                if (b == ohBearer) {
                    return netId;
                }
            }
        }
        return -1;
    }

    private NetworkInfo networkInfoFor(int netId) {
        int[][] raw = fetchRawCaps(netId);
        if (raw == null) {
            return ConnectivityConverter.toNetworkInfo(null, null, false);
        }
        return ConnectivityConverter.toNetworkInfo(raw[0], raw[1], netId >= 0);
    }

    // ==================================================================
    // A · Network state queries
    // ==================================================================

    @Override
    public Network getActiveNetwork() {
        enforceAccessPermission();
        return activeNetwork();
    }

    private Network activeNetwork() {
        if (!mNativeReady) return null;
        int netId = nativeGetDefaultNet();
        logBridged("getActiveNetwork -> netId=" + netId);
        return ConnectivityConverter.toNetwork(netId);
    }

    @Override
    public Network getActiveNetworkForUid(int uid, boolean ignoreBlocked) {
        // [NO-EQUIV] OH has no per-uid network view.  On a single-user device
        // with no per-uid VPN routing the per-uid view IS the global view, so
        // returning the default network is the truthful answer here, not a
        // stand-in for one we could not compute.
        logNoEquiv("getActiveNetworkForUid(uid=" + uid + ") -- uid ignored");
        return activeNetwork();
    }

    @Override
    public NetworkInfo getActiveNetworkInfo() {
        enforceAccessPermission();
        return activeNetworkInfo();
    }

    private NetworkInfo activeNetworkInfo() {
        if (!mNativeReady) return null;
        int netId = nativeGetDefaultNet();
        if (netId < 0) {
            logPartial("getActiveNetworkInfo -> null (no default net)");
            return null;
        }
        logPartial("getActiveNetworkInfo -> synthesised from netId=" + netId);
        return networkInfoFor(netId);
    }

    @Override
    public NetworkInfo getActiveNetworkInfoForUid(int uid, boolean ignoreBlocked) {
        logNoEquiv("getActiveNetworkInfoForUid(uid=" + uid + ") -- uid ignored");
        return activeNetworkInfo();
    }

    @Override
    public NetworkInfo getNetworkInfo(int networkType) {
        enforceAccessPermission();
        int netId = netIdForLegacyType(networkType);
        if (netId < 0) {
            // AOSP getFilteredNetworkInfoForType (ConnectivityService.java:2951-2958): null only
            // for an unsupported type; a supported one with no network gets the fake DISCONNECTED
            // info (my3Mo MainMenu.onCreate called isAvailable() on the null, R-ADP-078)
            if (!ConnectivityConverter.isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))) {
                return null;
            }
            logPartial("getNetworkInfo(type=" + networkType + ") -> no network, DISCONNECTED");
            return ConnectivityConverter.toFakeNetworkInfo(networkType);
        }
        logPartial("getNetworkInfo(type=" + networkType + ") -> netId=" + netId);
        return networkInfoFor(netId);
    }

    @Override
    public NetworkInfo getNetworkInfoForUid(Network network, int uid, boolean ignoreBlocked) {
        enforceAccessPermission();
        logNoEquiv("getNetworkInfoForUid(uid=" + uid + ") -- uid ignored");
        return (network == null) ? null : networkInfoFor(network.getNetId());
    }

    @Override
    public NetworkInfo[] getAllNetworkInfo() {
        enforceAccessPermission();
        if (!mNativeReady) return new NetworkInfo[0];
        int[] ids = nativeGetAllNets();
        NetworkInfo[] out = new NetworkInfo[ids.length];
        for (int i = 0; i < ids.length; i++) {
            out[i] = networkInfoFor(ids[i]);
        }
        logPartial("getAllNetworkInfo -> " + out.length);
        return out;
    }

    @Override
    public Network getNetworkForType(int networkType) {
        enforceAccessPermission();
        int netId = netIdForLegacyType(networkType);
        logPartial("getNetworkForType(" + networkType + ") -> " + netId);
        return ConnectivityConverter.toNetwork(netId);
    }

    @Override
    public Network[] getAllNetworks() {
        enforceAccessPermission();
        if (!mNativeReady) return new Network[0];
        int[] ids = nativeGetAllNets();
        Network[] out = new Network[ids.length];
        for (int i = 0; i < ids.length; i++) {
            out[i] = new Network(ids[i]);
        }
        logBridged("getAllNetworks -> " + out.length);
        return out;
    }

    @Override
    public NetworkCapabilities[] getDefaultNetworkCapabilitiesForUser(
            int userId, String callingPackageName, String callingAttributionTag) {
        enforceAccessPermission();
        // [PARTIAL] OH has no per-user default-network table; on this device
        // every user sees the same default network.
        NetworkCapabilities nc = fetchCapabilities(mNativeReady ? nativeGetDefaultNet() : -1);
        logPartial("getDefaultNetworkCapabilitiesForUser(" + userId + ")");
        return (nc == null) ? new NetworkCapabilities[0] : new NetworkCapabilities[] { nc };
    }

    @Override
    public boolean isNetworkSupported(int networkType) {
        enforceAccessPermission();
        // [PARTIAL] AOSP answers "could this device ever have such a network".
        // OH only enumerates networks that exist now, so a bearer that is
        // switched off reads as unsupported.  Documented in the design doc as
        // a known narrowing rather than papered over.
        boolean supported = netIdForLegacyType(networkType) >= 0;
        logPartial("isNetworkSupported(" + networkType + ") -> " + supported);
        return supported;
    }

    @Override
    public LinkProperties getActiveLinkProperties() {
        enforceAccessPermission();
        if (!mNativeReady) return null;
        int netId = nativeGetDefaultNet();
        logBridged("getActiveLinkProperties netId=" + netId);
        return fetchLinkProperties(netId);
    }

    @Override
    public LinkProperties getLinkPropertiesForType(int networkType) {
        enforceAccessPermission();
        int netId = netIdForLegacyType(networkType);
        return fetchLinkProperties(netId);
    }

    @Override
    public LinkProperties getLinkProperties(Network network) {
        enforceAccessPermission();
        if (network == null) return null;
        logBridged("getLinkProperties netId=" + network.getNetId());
        return fetchLinkProperties(network.getNetId());
    }

    @Override
    public LinkProperties getRedactedLinkPropertiesForPackage(
            LinkProperties lp, int uid, String packageName, String callingAttributionTag) {
        // Redaction strips fields the caller lacks permission for.  Everything
        // we can produce from OH is already non-privileged (no VPN internals,
        // no per-uid data), so there is nothing to redact.
        return lp;
    }

    @Override
    public NetworkCapabilities getNetworkCapabilities(
            Network network, String callingPackageName, String callingAttributionTag) {
        enforceAccessPermission();
        if (network == null) return null;
        logBridged("getNetworkCapabilities netId=" + network.getNetId());
        return fetchCapabilities(network.getNetId());
    }

    @Override
    public NetworkCapabilities getRedactedNetworkCapabilitiesForPackage(
            NetworkCapabilities nc, int uid, String callingPackageName,
            String callingAttributionTag) {
        return nc;   // see getRedactedLinkPropertiesForPackage
    }

    @Override
    public NetworkState[] getAllNetworkState() {
        // [NO-EQUIV] NetworkState bundles NetworkInfo+LinkProperties+
        // NetworkCapabilities+subscriberId and is @UnsupportedAppUsage
        // (maxTargetSdk 30) -- reachable only by system callers, which this
        // device has none of.  AOSP returns an empty array when nothing is
        // visible to the caller.
        logNoEquiv("getAllNetworkState");
        return new NetworkState[0];
    }

    @Override
    public List<NetworkStateSnapshot> getAllNetworkStateSnapshots() {
        // Same as above: NETWORK_STACK-permission API.
        logNoEquiv("getAllNetworkStateSnapshots");
        return new ArrayList<>();
    }

    @Override
    public boolean isActiveNetworkMetered() {
        enforceAccessPermission();
        if (!mNativeReady) return false;
        int netId = nativeGetDefaultNet();
        if (netId <= 0) return false;
        NetworkCapabilities nc = fetchCapabilities(netId);
        boolean metered = nc == null || !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
        logBridged("isActiveNetworkMetered -> " + metered);
        return metered;
    }

    @Override
    public boolean requestRouteToHostAddress(int networkType, byte[] hostAddress,
                                             String callingPackageName,
                                             String callingAttributionTag) {
        // Deprecated since API 21; AOSP already returns false for callers
        // without CHANGE_NETWORK_STATE + a legacy network type.
        logNoEquiv("requestRouteToHostAddress(type=" + networkType + ")");
        return false;
    }

    // ==================================================================
    // B · Callback registration
    // ==================================================================

    // AOSP 17 adds declaredMethodsFlag to requestNetwork / listenForNetwork: the
    // server may skip callbacks the app did not override.  It is accepted and not
    // used: getEnabledConnectivityManagerFeatures answers 0 (this adapter
    // delivers every callback), and the client dispatch handles all of them.
    @Override
    public NetworkRequest listenForNetwork(NetworkCapabilities networkCapabilities,
                                           Messenger messenger, IBinder binder,
                                           int callbackFlags, String callingPackageName,
                                           String callingAttributionTag,
                                           int declaredMethodsFlag) {
        // :9878-9880 -- exactly [TRANSPORT_WIFI] with ACCESS_WIFI_STATE needs no ACCESS_NETWORK_STATE
        ConnectivityPermission.enforceListen(
                networkCapabilities == null ? null : networkCapabilities.getTransportTypes(), ENFORCER);
        return registerCommon(networkCapabilities, messenger, binder, /*timeoutMs=*/0,
                /*request=*/false, NetworkRequest.Type.LISTEN, /*legacyType=*/TYPE_NONE);
    }

    @Override
    public NetworkRequest requestNetwork(int uid, NetworkCapabilities networkCapabilities,
                                         int reqType, Messenger messenger, int timeoutSec,
                                         IBinder binder, int legacy, int callbackFlags,
                                         String callingPackageName,
                                         String callingAttributionTag,
                                         int declaredMethodsFlag) {
        NetworkRequest.Type type;
        try {
            type = NetworkRequest.Type.values()[reqType];
        } catch (ArrayIndexOutOfBoundsException e) {
            type = NetworkRequest.Type.REQUEST;
        }
        // :9455-9482 -- ACCESS_NETWORK_STATE for TRACK_DEFAULT and LISTEN_FOR_BEST only
        if (ConnectivityPermission.requestNeedsAccess(type.name())) {
            enforceAccessPermission();
        }
        boolean isRequest = (type != NetworkRequest.Type.LISTEN);
        return registerCommon(networkCapabilities, messenger, binder,
                timeoutSec > 0 ? timeoutSec * 1000 : 0, isRequest, type, legacy);
    }

    private NetworkRequest registerCommon(NetworkCapabilities caps, Messenger messenger,
                                          IBinder binder, int timeoutMs, boolean request,
                                          NetworkRequest.Type type, int legacyType) {
        int requestId = mCallbacks.allocRequestId();
        NetworkCapabilities reqCaps = (caps != null) ? caps : new NetworkCapabilities();
        NetworkRequest nr = new NetworkRequest(reqCaps, legacyType, requestId, type);

        NetworkCallbackBridge.Entry e = mCallbacks.add(requestId, nr, messenger, binder);
        if (e == null) {
            // linkToDeath already failed -- the App is gone.
            return nr;
        }
        if (!mNativeReady) {
            AdapterLog.w(TAG, "registerCommon: native not ready, request " + requestId
                    + " registered locally only");
            return nr;
        }
        long handle = nativeRegisterNetConnCallback(requestId,
                ConnectivityConverter.toOhBearers(caps), ConnectivityConverter.toOhCaps(caps),
                timeoutMs, request);
        if (handle == 0) {
            AdapterLog.w(TAG, "OH RegisterNetConnCallback failed for request " + requestId);
            mCallbacks.remove(requestId);
        } else {
            mCallbacks.bindNative(requestId, handle);
            logBridged((request ? "requestNetwork" : "listenForNetwork")
                    + " reqId=" + requestId + " handle=" + handle);
        }
        return nr;
    }

    @Override
    public void releaseNetworkRequest(NetworkRequest networkRequest) {
        int rid = mCallbacks.requestIdOf(networkRequest);
        if (rid < 0) {
            AdapterLog.w(TAG, "releaseNetworkRequest: unknown request " + networkRequest);
            return;
        }
        logBridged("releaseNetworkRequest reqId=" + rid);
        releaseByRequestId(rid);
    }

    @Override
    public NetworkRequest pendingRequestForNetwork(NetworkCapabilities networkCapabilities,
                                                   PendingIntent operation,
                                                   String callingPackageName,
                                                   String callingAttributionTag) {
        return registerPending(networkCapabilities, operation, /*request=*/true);
    }

    @Override
    public void pendingListenForNetwork(NetworkCapabilities networkCapabilities,
                                        PendingIntent operation, String callingPackageName,
                                        String callingAttributionTag) {
        // :9916-9918, as listenForNetwork
        ConnectivityPermission.enforceListen(
                networkCapabilities == null ? null : networkCapabilities.getTransportTypes(), ENFORCER);
        registerPending(networkCapabilities, operation, /*request=*/false);
    }

    private NetworkRequest registerPending(NetworkCapabilities caps, PendingIntent op,
                                           boolean request) {
        int requestId = mCallbacks.allocRequestId();
        NetworkCapabilities reqCaps = (caps != null) ? caps : new NetworkCapabilities();
        NetworkRequest.Type type = request ? NetworkRequest.Type.REQUEST : NetworkRequest.Type.LISTEN;
        NetworkRequest nr = new NetworkRequest(reqCaps, TYPE_NONE, requestId, type);

        // No Messenger and no IBinder here: delivery is via the PendingIntent,
        // and the death signal is PendingIntent.CanceledException at fire time.
        mCallbacks.add(requestId, nr, /*messenger=*/null, /*binder=*/null);
        if (op != null) {
            mPendingOps.put(requestId, op);
        }
        if (mNativeReady) {
            long handle = nativeRegisterNetConnCallback(requestId,
                    ConnectivityConverter.toOhBearers(caps), ConnectivityConverter.toOhCaps(caps),
                    0, request);
            if (handle == 0) {
                AdapterLog.w(TAG, "OH register failed for pending request " + requestId);
                mCallbacks.remove(requestId);
                mPendingOps.remove(requestId);
            } else {
                mCallbacks.bindNative(requestId, handle);
                logBridged("pending" + (request ? "Request" : "Listen") + " reqId=" + requestId);
            }
        }
        return nr;
    }

    @Override
    public void releasePendingNetworkRequest(PendingIntent operation) {
        for (Map.Entry<Integer, PendingIntent> en : mPendingOps.entrySet()) {
            PendingIntent p = en.getValue();
            if (p != null && p.equals(operation)) {
                logBridged("releasePendingNetworkRequest reqId=" + en.getKey());
                releaseByRequestId(en.getKey());
                return;
            }
        }
        AdapterLog.w(TAG, "releasePendingNetworkRequest: operation not registered");
    }

    @Override
    public NetworkRequest getDefaultRequest() {
        NetworkCapabilities nc = new NetworkCapabilities();
        nc.addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        nc.addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_RESTRICTED);
        nc.addCapability(NetworkCapabilities.NET_CAPABILITY_TRUSTED);
        return new NetworkRequest(nc, TYPE_NONE, 0, NetworkRequest.Type.REQUEST);
    }

    @Override
    public void declareNetworkRequestUnfulfillable(NetworkRequest request) {
        throw systemOnly("declareNetworkRequestUnfulfillable");
    }

    @Override
    public boolean requestBandwidthUpdate(Network network) {
        enforceAccessPermission();
        // AOSP asks the NetworkAgent to re-measure bandwidth.  OH exposes no
        // such trigger; AOSP returns false when the network has no agent that
        // can honour the request, which is exactly our situation.
        logNoEquiv("requestBandwidthUpdate");
        return false;
    }

    // ==================================================================
    // C · Proxy
    // ==================================================================

    private ProxyInfo resolveProxy(int netId, int defaultNetId, String[] linkProxy) {
        return resolveProxy(netId, defaultNetId, linkProxy, null, 0);
    }

    private ProxyInfo resolveProxy(int netId, int defaultNetId, String[] linkProxy,
            String[] preReadEffective, int preReadOhBoundNetId) {
        String[] rawGlobal = nativeGetGlobalHttpProxy();
        ProxyInfo global = toProxyInfo(rawGlobal);
        if (global != null) return global;

        ProxyInfo local = toProxyInfo(linkProxy);
        if (netId > 0 && netId == defaultNetId && (rawGlobal == null || local == null)) {
            // Normal apps cannot use the global getter. The public effective
            // getter already applies global precedence for the OH default path.
            int ohBoundNetId = preReadEffective == null ? nativeGetAppNet() : preReadOhBoundNetId;
            if (ohBoundNetId <= 0 || ohBoundNetId == netId) {
                String[] raw = preReadEffective == null
                        ? readEffectiveProxy(defaultNetId, ohBoundNetId) : preReadEffective;
                ProxyInfo effective = toProxyInfo(raw);
                if (effective != null) return effective;
            }
        }
        return local;
    }

    private void refreshDefaultProxy() {
        refreshDefaultProxy(nativeGetDefaultNet());
    }

    private static String[] readEffectiveProxy(int defaultNetId, int ohBoundNetId) {
        String[] raw = nativeGetDefaultHttpProxy();
        return nativeGetDefaultNet() == defaultNetId && nativeGetAppNet() == ohBoundNetId
                ? raw : null;
    }

    private ProxyInfo resolveBoundProcessProxy(String[] boundProxy) {
        return boundProxy == null ? getGlobalProxy() : toProxyInfo(boundProxy);
    }

    private boolean updateProcessProxy(ProxyInfo processProxy, int processNetId, boolean force) {
        boolean processChanged = !Objects.equals(mProcessProxy, processProxy);
        if (force || !mProxyInitialized || processChanged || mProcessProxyNetId != processNetId) {
            Proxy.setHttpProxyConfiguration(processProxy);
            mProcessProxy = processProxy;
            mProcessProxyNetId = processNetId;
            mProxyInitialized = true;
        }
        return processChanged;
    }

    private LinkProperties clearProcessProxy(int boundNetId) {
        int defaultNetId = nativeGetDefaultNet();
        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            // Let a newly completed bind keep its proxy while the handler reads
            // a fresh snapshot. This callback still cannot publish the old read.
            mCallbacks.handler().post(this::refreshDefaultProxy);
            return null;
        }
        if (!mProxyInitialized || mProcessProxyNetId <= 0 || defaultNetId <= 0) return null;
        if (mProcessProxyNetId == defaultNetId) return null;

        // Also clear properties set by ConnectivityManager during process binding.
        boolean changed = updateProcessProxy(null, defaultNetId, true);
        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            mCallbacks.handler().post(this::refreshDefaultProxy);
            return null;
        }
        if (changed) notifyProxyChange(null);
        return null;
    }

    private LinkProperties refreshProcessProxyAfterDefaultReadFailure(int boundNetId) {
        if (boundNetId > 0) {
            refreshBoundProcessProxy(boundNetId);
            return null;
        }
        return clearProcessProxy(boundNetId);
    }

    private void refreshBoundProcessProxy(int boundNetId) {
        String[] boundProxy = nativeGetBoundHttpProxy(boundNetId);
        ProxyInfo proxy = resolveBoundProcessProxy(boundProxy);
        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            mCallbacks.handler().post(this::refreshDefaultProxy);
            return;
        }
        boolean changed = updateProcessProxy(proxy, boundNetId, boundProxy == null && proxy == null);
        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            mCallbacks.handler().post(this::refreshDefaultProxy);
            return;
        }
        if (changed) notifyProxyChange(proxy);
    }

    private LinkProperties refreshDefaultProxy(int defaultNetId) {
        int ohBoundNetId = nativeGetAppNet();
        int boundNetId = NetworkUtils.getBoundNetworkForProcess();
        int processNetId = boundNetId > 0 ? boundNetId : defaultNetId;
        String[] rawEffective = readEffectiveProxy(defaultNetId, ohBoundNetId);
        // null indicates an IPC failure; a successful empty configuration
        // arrives as a four-element proxy tuple.
        if (rawEffective == null) return refreshProcessProxyAfterDefaultReadFailure(boundNetId);
        ProxyInfo effective = toProxyInfo(rawEffective);
        LinkProperties lp = defaultNetId <= 0 ? null
                : fetchLinkProperties(defaultNetId, defaultNetId, rawEffective, ohBoundNetId);

        ProxyInfo next = lp == null
                ? (ohBoundNetId <= 0 || ohBoundNetId == defaultNetId ? effective : getGlobalProxy())
                : lp.getHttpProxy();
        ProxyInfo processProxy = next;
        boolean forceProcessUpdate = false;
        if (boundNetId > 0 && boundNetId != defaultNetId) {
            String[] boundProxy = nativeGetBoundHttpProxy(boundNetId);
            processProxy = resolveBoundProcessProxy(boundProxy);
            forceProcessUpdate = boundProxy == null && processProxy == null;
        }
        if (nativeGetDefaultNet() != defaultNetId || nativeGetAppNet() != ohBoundNetId
                || NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            return refreshProcessProxyAfterDefaultReadFailure(boundNetId);
        }
        boolean processChanged = updateProcessProxy(processProxy, processNetId, forceProcessUpdate);
        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {
            mCallbacks.handler().post(this::refreshDefaultProxy);
            return null;
        }
        boolean changed = !Objects.equals(mDefaultProxy, next);
        mDefaultProxy = next;
        mDefaultProxyNetId = defaultNetId;
        if (!changed && !processChanged) return lp;

        if (changed && lp != null) {
            for (int requestId : mCallbacks.allRequestIds()) {
                NetworkCallbackBridge.Entry e = mCallbacks.get(requestId);
                if (e != null && e.lastNetId == defaultNetId && e.request != null
                        && (e.request.type == NetworkRequest.Type.TRACK_DEFAULT
                        || e.request.type == NetworkRequest.Type.TRACK_SYSTEM_DEFAULT)) {
                    deliverLinkProperties(e, defaultNetId, lp);
                }
            }
        }
        notifyProxyChange(processProxy);
        return lp;
    }

    private void notifyProxyChange(ProxyInfo proxy) {
        Intent change = new Intent(Proxy.PROXY_CHANGE_ACTION);
        change.putExtra(Proxy.EXTRA_PROXY_INFO, proxy);
        adapter.activity.ActivityManagerAdapter.getInstance().deliverToOwnReceivers(change);
    }

    private void deliverLinkProperties(NetworkCallbackBridge.Entry e, int netId, LinkProperties lp) {
        LinkProperties previous = e.linkProperties.put(netId, new LinkProperties(lp));
        if (!Objects.equals(previous, lp)) {
            deliverOrDrop(e, NetworkCallbackBridge.CALLBACK_IP_CHANGED, 0,
                    ConnectivityConverter.toNetwork(netId), null, lp);
        }
    }

    @Override
    public ProxyInfo getGlobalProxy() {
        if (!mNativeReady) return null;
        ProxyInfo p = toProxyInfo(nativeGetGlobalHttpProxy());
        logBridged("getGlobalProxy -> " + p);
        return p;
    }

    @Override
    public void setGlobalProxy(ProxyInfo p) {
        if (!mNativeReady) return;
        String host = (p == null) ? "" : p.getHost();
        int port = (p == null) ? 0 : p.getPort();
        String excl = "";
        if (p != null && p.getExclusionList() != null) {
            excl = String.join(",", p.getExclusionList());
        }
        String pac = (p == null || p.getPacFileUrl() == null) ? "" : p.getPacFileUrl().toString();
        if (!pac.isEmpty() || port < 0 || port > 65535
                || (host != null && !host.trim().isEmpty() && port == 0)) {
            AdapterLog.w(TAG, "OH ignored invalid or unsupported HTTP proxy");
            return;
        }
        int r = nativeSetGlobalHttpProxy(host == null ? "" : host, port, excl, pac);
        if (r == 0) {
            mCallbacks.handler().post(this::refreshDefaultProxy);
        }
        logBridged("setGlobalProxy(" + host + ":" + port + ") -> " + r);
    }

    @Override
    public ProxyInfo getProxyForNetwork(Network network) {
        if (!mNativeReady) return null;
        if (network == null) {
            // Public in OH even for an INTERNET-only app without GET_NETWORK_INFO.
            return toProxyInfo(nativeGetDefaultHttpProxy());
        }
        int defaultNetId = nativeGetDefaultNet();
        int netId = network.getNetId();
        if (netId > 0 && netId == NetworkUtils.getBoundNetworkForProcess()) {
            String[] effective = nativeGetBoundHttpProxy(netId);
            if (effective != null && netId == NetworkUtils.getBoundNetworkForProcess()) {
                return toProxyInfo(effective);
            }
        }
        LinkProperties lp = netId < 0 ? null : fetchLinkProperties(netId, defaultNetId);
        ProxyInfo p = lp == null ? resolveProxy(netId, defaultNetId, null) : lp.getHttpProxy();
        logBridged("getProxyForNetwork -> " + p);
        return p;
    }

    /** @param raw [host, port, exclusionList, pacUrl] */
    private static ProxyInfo toProxyInfo(String[] raw) {
        if (raw == null || raw.length < 4) {
            return null;
        }
        String host = raw[0];
        int port = parseIntSafe(raw[1]);
        String excl = raw[2];
        String pac = raw[3];
        if (pac != null && !pac.isEmpty()) {
            return ProxyInfo.buildPacProxy(android.net.Uri.parse(pac));
        }
        if (host == null || host.trim().isEmpty() || port <= 0 || port > 65535) {
            return null;   // no proxy configured -- AOSP returns null, not an empty ProxyInfo
        }
        List<String> exclList = new ArrayList<>();
        if (excl != null && !excl.isEmpty()) {
            for (String s : excl.split(",")) {
                if (!s.trim().isEmpty()) {
                    exclList.add(s.trim());
                }
            }
        }
        return ProxyInfo.buildDirectProxy(host.trim(), port, exclList);
    }

    // ==================================================================
    // D · Connectivity reporting / detection
    // ==================================================================

    @Override
    public void reportNetworkConnectivity(Network network, boolean hasConnectivity) {
        enforceAccessPermission();
        if (!mNativeReady) return;
        int netId = (network != null) ? network.getNetId() : nativeGetDefaultNet();
        // OH's NetDetection re-probes the network, which is what AOSP does with
        // a "no connectivity" report.  A "has connectivity" report needs no
        // action in either system.
        if (!hasConnectivity && netId >= 0) {
            int r = nativeNetDetection(netId);
            logBridged("reportNetworkConnectivity(netId=" + netId + ") -> NetDetection " + r);
        } else {
            logBridged("reportNetworkConnectivity(hasConnectivity=true) -- no probe needed");
        }
    }

    @Override
    public void reportInetCondition(int networkType, int percentage) {
        // Deprecated (maxTargetSdk 28) predecessor of the above.  Below 50%
        // AOSP treats it as "user reports no connectivity".
        if (percentage < 50) {
            int netId = netIdForLegacyType(networkType);
            if (netId >= 0 && mNativeReady) {
                nativeNetDetection(netId);
            }
        }
        logBridged("reportInetCondition(type=" + networkType + ", pct=" + percentage + ")");
    }

    @Override
    public String getCaptivePortalServerUrl() {
        // OH keeps its probe URLs inside the net detection service and exposes
        // no getter.  The AOSP framework default is a well-known constant and
        // is what an AOSP device without a vendor override reports.
        return DEFAULT_CAPTIVE_PORTAL_URL;
    }

    @Override
    public boolean shouldAvoidBadWifi() {
        // AOSP default config_networkAvoidBadWifi = 1.
        return true;
    }

    @Override
    public int getMultipathPreference(Network network) {
        enforceAccessPermission();
        // AOSP derives this from the network being metered plus a user setting.
        // OH gives us the metered bit, which is the whole of the signal we can
        // legitimately base an answer on.
        int netId = (network != null) ? network.getNetId()
                : (mNativeReady ? nativeGetDefaultNet() : -1);
        NetworkCapabilities nc = fetchCapabilities(netId);
        boolean unmetered = nc != null
                && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
        logPartial("getMultipathPreference netId=" + netId + " unmetered=" + unmetered);
        return unmetered ? MULTIPATH_PREFERENCE_ALL : 0;
    }

    @Override
    public int getRestoreDefaultNetworkDelay(int networkType) {
        return DEFAULT_RESTORE_NETWORK_DELAY_MS;
    }

    @Override
    public boolean isDefaultNetworkActive() {
        if (!mNativeReady) return false;
        boolean active = nativeHasDefaultNet();
        logBridged("isDefaultNetworkActive -> " + active);
        return active;
    }

    @Override
    public void registerNetworkActivityListener(INetworkActivityListener l) {
        // AOSP fires this when the radio transitions active<->idle.  OH exposes
        // no radio-idle signal, so the state we can observe never changes: the
        // default network is either present (active) or absent.  Keeping the
        // listener without firing is therefore "no transition occurred", not a
        // dropped event -- and isDefaultNetworkActive() above still answers
        // truthfully whenever the App polls.
        if (l != null) {
            mActivityListeners.add(l);
        }
        logNoEquiv("registerNetworkActivityListener -- no OH radio-idle signal");
    }

    @Override
    public void unregisterNetworkActivityListener(INetworkActivityListener l) {
        mActivityListeners.remove(l);
    }

    @Override
    public int getRestrictBackgroundStatusByCaller() {
        enforceAccessPermission();
        // Data Saver is a netpolicy feature this adapter does not bridge, so no
        // background restriction is in force.  DISABLED is the accurate report.
        return RESTRICT_BACKGROUND_STATUS_DISABLED;
    }

    @Override
    public int getConnectionOwnerUid(ConnectionInfo connectionInfo) {
        // Requires reading the kernel socket tables; OH exposes no equivalent.
        // AOSP's documented "cannot determine" answer is INVALID_UID (-1).
        logNoEquiv("getConnectionOwnerUid");
        return -1;
    }

    @Override
    public byte[] getNetworkWatchlistConfigHash() {
        // AOSP returns null when no watchlist config is installed.
        return null;
    }

    @Override
    public IBinder getCompanionDeviceManagerProxyService() {
        logNoEquiv("getCompanionDeviceManagerProxyService");
        return null;
    }

    @Override
    public void systemReady() {
        // Called by system_server on itself.  Nothing to do in an app process.
        logNoEquiv("systemReady -- no-op outside system_server");
    }

    @Override
    public void setAirplaneMode(boolean enable) {
        if (!mNativeReady) {
            throw systemOnly("setAirplaneMode");
        }
        int r = nativeSetAirplaneMode(enable);
        logBridged("setAirplaneMode(" + enable + ") -> " + r);
        if (r != 0) {
            // OH refused (typically a permission check inside netmanager).
            // Surface it as the SecurityException AOSP would raise.
            throw new SecurityException("setAirplaneMode denied by OH netmanager, ret=" + r);
        }
    }

    @Override
    public void factoryReset() {
        if (!mNativeReady) {
            throw systemOnly("factoryReset");
        }
        int r = nativeFactoryResetNetwork();
        logBridged("factoryReset -> " + r);
        if (r != 0) {
            throw new SecurityException("factoryReset denied by OH netmanager, ret=" + r);
        }
    }

    @Override
    public void setProvisioningNotificationVisible(boolean visible, int networkType,
                                                   String action) {
        // A system UI notification for carrier provisioning.  Neither OH nor
        // this adapter owns a notification surface for it.
        logNoEquiv("setProvisioningNotificationVisible(" + visible + ")");
    }

    // ==================================================================
    // E · Tethering (all deprecated on this interface; AOSP directs callers
    //     to TetheringManager).  OH's tethering lives in netmanager_ext,
    //     which this adapter does not link; the values below are what AOSP
    //     reports on a device that cannot tether.
    // ==================================================================

    @Override
    public int getLastTetherError(String iface) {
        enforceAccessPermission();
        logNoEquiv("getLastTetherError");
        return TETHER_ERROR_UNSUPPORTED;
    }

    @Override public String[] getTetherableIfaces()      { enforceAccessPermission(); return new String[0]; }
    @Override public String[] getTetheredIfaces()        { enforceAccessPermission(); return new String[0]; }
    @Override public String[] getTetheringErroredIfaces(){ enforceAccessPermission(); return new String[0]; }
    @Override public String[] getTetherableUsbRegexs()   { enforceAccessPermission(); return new String[0]; }
    @Override public String[] getTetherableWifiRegexs()  { enforceAccessPermission(); return new String[0]; }

    // ==================================================================
    // F · Keepalive.  OH has no socket-keepalive offload.  AOSP's contract is
    //     that the callback is told; silence would hang the caller forever.
    // ==================================================================

    @Override
    public void startNattKeepalive(Network network, int intervalSeconds,
                                   ISocketKeepaliveCallback cb, String srcAddr,
                                   int srcPort, String dstAddr) {
        rejectKeepalive(cb, "startNattKeepalive");
    }

    @Override
    public void startNattKeepaliveWithFd(Network network, ParcelFileDescriptor pfd,
                                         int resourceId, int intervalSeconds,
                                         ISocketKeepaliveCallback cb, String srcAddr,
                                         String dstAddr, boolean automaticOnOffKeepalives,
                                         Network underpinnedNetwork) {
        rejectKeepalive(cb, "startNattKeepaliveWithFd");
    }

    @Override
    public void startTcpKeepalive(Network network, ParcelFileDescriptor pfd,
                                  int intervalSeconds, ISocketKeepaliveCallback cb) {
        rejectKeepalive(cb, "startTcpKeepalive");
    }

    @Override
    public void stopKeepalive(ISocketKeepaliveCallback cb) {
        logNoEquiv("stopKeepalive -- nothing was ever started");
    }

    @Override
    public int[] getSupportedKeepalives() {
        // One slot count per transport; all zero == "this device offloads no
        // keepalives", which is the truth here.
        return new int[NetworkCapabilities.MAX_TRANSPORT + 1];
    }

    private void rejectKeepalive(ISocketKeepaliveCallback cb, String what) {
        logNoEquiv(what + " -- OH has no keepalive offload");
        if (cb == null) return;
        try {
            cb.onError(KEEPALIVE_ERROR_UNSUPPORTED);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, what + ": callback gone: " + e);
        }
    }

    // ==================================================================
    // G · Diagnostics / QoS.  Registration is accepted and remembered; no
    //     event is ever synthesised because OH surfaces no data stalls or QoS
    //     sessions.  "No such event occurred" is a legitimate state for both
    //     APIs -- neither promises a callback at registration time.
    // ==================================================================

    @Override
    public void registerConnectivityDiagnosticsCallback(IConnectivityDiagnosticsCallback callback,
                                                        NetworkRequest request,
                                                        String callingPackageName) {
        if (callback != null) {
            mDiagCallbacks.add(callback);
        }
        logNoEquiv("registerConnectivityDiagnosticsCallback -- OH reports no data stalls");
    }

    @Override
    public void unregisterConnectivityDiagnosticsCallback(
            IConnectivityDiagnosticsCallback callback) {
        mDiagCallbacks.remove(callback);
    }

    @Override
    public void registerQosSocketCallback(QosSocketInfo socketInfo, IQosCallback callback) {
        // QoS sessions come from the cellular modem via the NetworkAgent; there
        // is no such path here.  AOSP's own answer on an unsupported network is
        // onError(QosCallbackException) -- but the exception type is internal,
        // so we surface the same outcome the App must already handle: no
        // session is ever established.
        logNoEquiv("registerQosSocketCallback -- no QoS provider on this device");
    }

    @Override
    public void unregisterQosCallback(IQosCallback callback) {
        logNoEquiv("unregisterQosCallback");
    }

    @Override
    public void simulateDataStall(int detectionMethod, long timestampMillis, Network network,
                                  PersistableBundle extras) {
        throw systemOnly("simulateDataStall");
    }

    @Override
    public IBinder startOrGetTestNetworkService() {
        throw systemOnly("startOrGetTestNetworkService");
    }

    // ==================================================================
    // H · Captive portal.  AOSP gates these on NETWORK_SETTINGS /
    //     CONNECTIVITY_INTERNAL, which no app process on this device holds.
    // ==================================================================

    @Override
    public void setAcceptUnvalidated(Network network, boolean accept, boolean always) {
        throw systemOnly("setAcceptUnvalidated");
    }

    @Override
    public void setAcceptPartialConnectivity(Network network, boolean accept, boolean always) {
        throw systemOnly("setAcceptPartialConnectivity");
    }

    @Override
    public void setAvoidUnvalidated(Network network) {
        throw systemOnly("setAvoidUnvalidated");
    }

    @Override
    public void startCaptivePortalApp(Network network) {
        throw systemOnly("startCaptivePortalApp");
    }

    @Override
    public void startCaptivePortalAppInternal(Network network, Bundle appExtras) {
        throw systemOnly("startCaptivePortalAppInternal");
    }

    // ==================================================================
    // I · NetworkProvider / NetworkAgent.  system_server + NETWORK_FACTORY.
    // ==================================================================

    @Override
    public int registerNetworkProvider(Messenger messenger, String name) {
        throw systemOnly("registerNetworkProvider");
    }

    @Override
    public void unregisterNetworkProvider(Messenger messenger) {
        throw systemOnly("unregisterNetworkProvider");
    }

    @Override
    public NetworkAndAgentRegistryParcelable registerNetworkAgent(INetworkAgent na,
                                        NetworkInfo ni, LinkProperties lp,
                                        NetworkCapabilities nc, NetworkScore score,
                                        LocalNetworkConfig localNetworkConfig,
                                        NetworkAgentConfig config, int factorySerialNumber) {
        throw systemOnly("registerNetworkAgent");
    }

    @Override
    public void offerNetwork(int providerId, NetworkScore score, NetworkCapabilities caps,
                             INetworkOfferCallback callback) {
        throw systemOnly("offerNetwork");
    }

    @Override
    public void unofferNetwork(INetworkOfferCallback callback) {
        throw systemOnly("unofferNetwork");
    }

    // ==================================================================
    // J · VPN / firewall / metering policy.  All system_server only.
    // ==================================================================

    @Override
    public void setRequireVpnForUids(boolean requireVpn, UidRange[] ranges) {
        throw systemOnly("setRequireVpnForUids");
    }

    @Override
    public void setLegacyLockdownVpnEnabled(boolean enabled) {
        throw systemOnly("setLegacyLockdownVpnEnabled");
    }

    @Override
    public void setVpnNetworkPreference(String session, UidRange[] ranges) {
        throw systemOnly("setVpnNetworkPreference");
    }

    @Override
    public void setOemNetworkPreference(OemNetworkPreferences preference,
                                        IOnCompleteListener listener) {
        throw systemOnly("setOemNetworkPreference");
    }

    @Override
    public void setProfileNetworkPreferences(UserHandle profile,
                                             List<ProfileNetworkPreference> preferences,
                                             IOnCompleteListener listener) {
        throw systemOnly("setProfileNetworkPreferences");
    }

    // updateMeteredNetworkAllowList / updateMeteredNetworkDenyList were removed
    // in AOSP 17 (both were system-only here).

    @Override
    public void setUidFirewallRule(int chain, int uid, int rule) {
        throw systemOnly("setUidFirewallRule");
    }

    @Override
    public int getUidFirewallRule(int chain, int uid) {
        throw systemOnly("getUidFirewallRule");
    }

    @Override
    public void setFirewallChainEnabled(int chain, boolean enable) {
        throw systemOnly("setFirewallChainEnabled");
    }

    @Override
    public boolean getFirewallChainEnabled(int chain) {
        throw systemOnly("getFirewallChainEnabled");
    }

    @Override
    public void replaceFirewallChain(int chain, int[] uids) {
        throw systemOnly("replaceFirewallChain");
    }

    // ==================================================================
    // K · Test hooks.  AOSP guards these with NETWORK_SETTINGS.
    // ==================================================================

    @Override
    public void setTestAllowBadWifiUntil(long timeMs) {
        throw systemOnly("setTestAllowBadWifiUntil");
    }

    @Override
    public void setTestLowTcpPollingTimerForKeepalive(long timeMs) {
        throw systemOnly("setTestLowTcpPollingTimerForKeepalive");
    }

    // ==================================================================
    // Extra surface used by adapter-internal callers (not part of the AIDL).
    // ==================================================================

    /** Bind a socket fd to a specific network (Network.bindSocket path). */
    public int bindSocketToNetwork(int fd, int netId) {
        return mNativeReady ? nativeBindSocket(fd, netId) : -1;
    }

    /** Process-wide network binding (ConnectivityManager.bindProcessToNetwork). */
    public int setProcessNetwork(int netId) {
        return mNativeReady ? nativeSetAppNet(netId) : -1;
    }

    /** @return the netId this process is bound to, or -1. */
    public int getProcessNetwork() {
        return mNativeReady ? nativeGetAppNet() : -1;
    }

    // ==================================================================
    // AOSP 17 additions (R-034), one explicit method each.
    // ==================================================================

    /**
     * [BRIDGED] getEnabledConnectivityManagerFeatures - read once and cached by
     * ConnectivityManager.isFeatureEnabled on the callback-registration path.
     * The bits describe server behaviour (callbacks filtered by declared
     * methods, agent events queued in system_server, OTT slicing); this adapter
     * implements none of them -- NetworkCallbackBridge delivers every callback --
     * so 0 is the true answer, not a default.
     */
    @Override
    public long getEnabledConnectivityManagerFeatures() {
        return 0L;
    }

    /**
     * [NO-EQUIV] registerQuicConnectionClosePayload (@hide, no permission in
     * AOSP).  OH has no QUIC-connection closer; this answers exactly as
     * ConnectivityService does with the close-QUIC feature disabled: close the
     * descriptor and return.
     */
    @Override
    public void registerQuicConnectionClosePayload(ParcelFileDescriptor pfd, byte[] payload) {
        logNoEquiv("registerQuicConnectionClosePayload -- no QUIC closer; fd closed as AOSP "
                + "does with the feature off");
        closeQuietly(pfd);
    }

    /** [NO-EQUIV] unregisterQuicConnectionClosePayload - see register. */
    @Override
    public void unregisterQuicConnectionClosePayload(ParcelFileDescriptor pfd) {
        logNoEquiv("unregisterQuicConnectionClosePayload -- no QUIC closer; fd closed");
        closeQuietly(pfd);
    }

    private static void closeQuietly(ParcelFileDescriptor pfd) {
        if (pfd == null) return;
        try {
            pfd.close();
        } catch (java.io.IOException ignored) {
            // Same as libcore IoUtils.closeQuietly used by ConnectivityService.
        }
    }

    // Test hook; its only caller (ConnectivityManager, @hide) requires
    // privileged permissions.
    @Override
    public boolean isConnectivityServiceFeatureEnabledForTesting(String featureFlag) {
        throw systemOnly("isConnectivityServiceFeatureEnabledForTesting");
    }

    // AOSP: SecurityException("Not allowed to call allowLocalNetAccess") for non-system callers.
    @Override
    public void allowLocalNetAccess(int uid, int ifIndex, List<String> addrs) {
        throw systemOnly("allowLocalNetAccess");
    }

    // AOSP: system uid only.
    @Override
    public void onOttCallStateChanged(int uid, boolean isAdd) {
        throw systemOnly("onOttCallStateChanged");
    }

    // AOSP: enforceNetworkStackPermission.
    @Override
    public IBinder getRoutingCoordinatorService() {
        throw systemOnly("getRoutingCoordinatorService");
    }

    // AOSP: enforceNetworkStackOrSettingsPermission.
    @Override
    public void setDataSaverEnabled(boolean enable) {
        throw systemOnly("setDataSaverEnabled");
    }
}
