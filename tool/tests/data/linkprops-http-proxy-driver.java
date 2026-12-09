// Test shell for exact ConnectivityManagerAdapter methods appended by the host test.
package adapter.connectivity;

import adapter.activity.ActivityManagerAdapter;
import adapter.core.AdapterLog;
import android.net.*;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.URI;
import java.util.*;

public final class ConnectivityManagerAdapter {
    private static final int PROXY_MONITOR_REQUEST = 0;
    private static final String TAG = "fixture";
    private final boolean mNativeReady;
    private static ConnectivityManagerAdapter instance;
    private static int monitorStarts;
    private boolean mWatchingDefaultNetwork, mWatchingProxyEvents;
    private ProxyInfo mDefaultProxy;
    private int mDefaultProxyNetId;
    private ProxyInfo mProcessProxy;
    private int mProcessProxyNetId;
    private boolean mProxyInitialized;
    private final NetworkCallbackBridge mCallbacks = new NetworkCallbackBridge();
    private static int defaultId = 42;
    private static int switchDefaultOnEffectiveRead;
    private static int bindOnConnectionRead;
    private static boolean checkProxyAtRefreshRetry;
    private static int ohBound;
    private static int[] bearers = {1}, capabilities = {};
    private static String[] global, fallback;
    private static boolean globalDenied, readFails, monitoringFailure, capsUnavailable;
    private static boolean failNextEffectiveRead;
    private static int effectiveReadsBeforeFailure = -1;
    private static final HashMap<Integer, String[]> properties = new HashMap<>();
    private static ConnectivityManagerAdapter getInstance() { return instance; }
    private static boolean nativeInit() { return true; }
    private static long nativeRegisterNetConnCallback(int requestId, int[] bearers, int[] caps,
                                                      int timeout, boolean request) {
        require(requestId == PROXY_MONITOR_REQUEST, "monitor-registration");
        return ++monitorStarts == 1 && monitoringFailure ? 0 : 1;
    }
    private static int nativeGetAppNet() { return ohBound; }
    private static int nativeGetDefaultNet() { return defaultId; }
    private static String[] nativeGetConnectionProperties(int id) {
        if (bindOnConnectionRead != 0) {
            int bound = bindOnConnectionRead;
            bindOnConnectionRead = 0;
            NetworkUtils.bound = bound;
            Proxy.setHttpProxyConfiguration(instance.getProxyForNetwork(new Network(bound)));
        }
        return properties.get(id);
    }
    private static String[] nativeGetGlobalHttpProxy() {
        return globalDenied ? null : global == null ? proxy("", 0, "") : global;
    }
    private static String[] nativeGetDefaultHttpProxy() {
        if (effectiveReadsBeforeFailure == 0) return null;
        if (effectiveReadsBeforeFailure > 0) effectiveReadsBeforeFailure--;
        if (failNextEffectiveRead) {
            failNextEffectiveRead = false;
            return null;
        }
        if (readFails) return null;
        if (switchDefaultOnEffectiveRead != 0) {
            defaultId = switchDefaultOnEffectiveRead;
            switchDefaultOnEffectiveRead = 0;
        }
        if (global != null && !global[0].isEmpty()) return global;
        if (fallback != null) return fallback;
        String[] link = properties.get(ohBound > 0 ? ohBound : defaultId);
        return link == null || link.length == 7 ? proxy("", 0, "")
                : Arrays.copyOfRange(link, 7, link.length);
    }
    private static String[] nativeGetBoundHttpProxy(int id) {
        if (readFails || NetworkUtils.bound != id || !properties.containsKey(id)) return null;
        if (global != null && !global[0].isEmpty()) return global;
        String[] link = properties.get(id);
        return link.length == 7 ? proxy("", 0, "") : Arrays.copyOfRange(link, 7, link.length);
    }
    private static int nativeSetGlobalHttpProxy(String host, int port, String exclusions, String pac) {
        global = proxy(host, port, exclusions);
        return 0;
    }
    private static void logBridged(String message) {}
    private static void enforceAccessPermission() {}
    private static int[] nativeGetNetCapabilities(int id) {
        require(id >= 0, "negative-id-reached-native");
        if (capsUnavailable) return null;
        int capabilityCountIndex = bearers.length + 1;
        int bandwidthIndex = capabilityCountIndex + capabilities.length + 1;
        int[] packed = new int[bandwidthIndex + 2];
        packed[0] = bearers.length;
        System.arraycopy(bearers, 0, packed, 1, bearers.length);
        packed[capabilityCountIndex] = capabilities.length;
        System.arraycopy(capabilities, 0, packed, capabilityCountIndex + 1, capabilities.length);
        packed[bandwidthIndex] = 1000;
        packed[bandwidthIndex + 1] = 8000;
        return packed;
    }
    private void deliverOrDrop(NetworkCallbackBridge.Entry e, int type, int arg, Network net,
                               NetworkCapabilities caps, LinkProperties lp) {
        require(type == NetworkCallbackBridge.CALLBACK_IP_CHANGED, "callback-code");
        e.changes++;
        e.last = lp;
    }
    public static final class Intent {
        public final String action;
        public Object extra;
        Intent(String action) { this.action = action; }
        void putExtra(String key, Object value) {
            require(key.equals(Proxy.EXTRA_PROXY_INFO), "proxy-extra");
            extra = value;
        }
    }
    private static final class NetworkRequest {
        enum Type { TRACK_DEFAULT, TRACK_SYSTEM_DEFAULT, LISTEN }
        final Type type;
        NetworkRequest(Type type) { this.type = type; }
    }
    private static final class NetworkCallbackBridge {
        static final int CALLBACK_IP_CHANGED = 7;
        static final class Entry {
            NetworkRequest request;
            int lastNetId;
            final HashMap<Integer, LinkProperties> linkProperties = new HashMap<>();
            LinkProperties last;
            int changes;
            Entry(int id, NetworkRequest.Type type) { lastNetId = id; request = new NetworkRequest(type); }
        }
        final Entry primary = new Entry(42, NetworkRequest.Type.TRACK_DEFAULT);
        final Entry secondary = new Entry(43, NetworkRequest.Type.LISTEN);
        Entry get(int id) { return id == 1 ? primary : id == 2 ? secondary : null; }
        int[] allRequestIds() { return new int[]{1, 2}; }
        Handler handler() { return new Handler(); }
    }
    private static final class Handler {
        void post(Runnable runnable) {
            if (checkProxyAtRefreshRetry) {
                checkProxyAtRefreshRetry = false;
                require("bound.example".equals(System.getProperty("http.proxyHost")), "refresh-races-new-bind");
            }
            runnable.run();
        }
        void postDelayed(Runnable runnable, long delay) { runnable.run(); }
    }

    private static void require(boolean value, String check) {
        if (!value) throw new AssertionError(check);
    }
    private static String[] proxy(String host, int port, String exclusions) {
        return new String[]{host, Integer.toString(port), exclusions, ""};
    }
    private static void link(int id, String[] proxy) {
        String[] link = {"wlan0", "", "1500", "", "0", "0", "0"};
        String[] packed = Arrays.copyOf(link, link.length + proxy.length);
        System.arraycopy(proxy, 0, packed, link.length, proxy.length);
        properties.put(id, packed);
    }
    private static void callback(int requestId, int netId, String[] proxy) {
        onNetConnectionPropertiesChange(requestId, netId, "wlan0", "", null, null, null,
                                        1500, "", proxy);
    }
    private static java.net.Proxy select(String host) {
        return ProxySelector.getDefault().select(URI.create("http://" + host)).get(0);
    }

    private static void checkForeground(ConnectivityManagerAdapter cm) {
        int foreground = NetworkCapabilities.NET_CAPABILITY_FOREGROUND;
        for (int[] connected : new int[][]{{1}, {0}, {4}, {0, 1}, {2}, {3}, {5}, {99, 1}}) {
            bearers = connected;
            NetworkCapabilities nc = cm.fetchCapabilities(42);
            require(nc.hasCapability(foreground)
                    && !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                    && !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED), "foreground-connected");
        }
        for (int[] unmapped : new int[][]{null, {}, {99}}) {
            require(!ConnectivityConverter.toNetworkCapabilities(unmapped, new int[]{12, 16}, 0, 0)
                    .hasCapability(foreground), "foreground-unmapped");
        }
        require(cm.fetchCapabilities(-1) == null, "foreground-negative-net-id");
        capsUnavailable = true;
        require(cm.fetchCapabilities(42) == null, "foreground-ipc-failure");
        capsUnavailable = false;
        require(!ConnectivityConverter.toNetworkCapabilities(new int[]{1}, new int[0], 0, 0, true)
                .hasCapability(foreground), "foreground-background");
        require(ConnectivityConverter.toNetworkCapabilities(new int[]{4}, new int[0], 0, 0, true)
                .hasCapability(foreground), "foreground-vpn-background");
        bearers = new int[]{1};
        capabilities = new int[]{12, 16};
        NetworkCapabilities nc = cm.fetchCapabilities(42);
        require(nc.hasCapability(foreground)
                && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                && nc.getLinkUpstreamBandwidthKbps() == 1000
                && nc.getLinkDownstreamBandwidthKbps() == 8000, "foreground-preserves-network-payload");
        capabilities = new int[0];
        System.out.println("PASS foreground mapped/unmapped transports, failed queries, background and VPN");
    }

    public static void main(String[] args) {
        monitoringFailure = true;
        instance = new ConnectivityManagerAdapter();
        var cm = instance;
        checkForeground(cm);
        require(monitorStarts == 2, "monitor-start");
        var receivers = ActivityManagerAdapter.getInstance();
        var primary = cm.mCallbacks.primary;
        var secondary = cm.mCallbacks.secondary;
        link(42, new String[0]);
        link(43, new String[0]);
        cm.refreshDefaultProxy();
        require(cm.fetchLinkProperties(42).getHttpProxy() == null, "no-proxy");
        require(System.getProperty("http.proxyHost") == null && select("example.org") == java.net.Proxy.NO_PROXY,
                "initial-direct");
        String[] wifi = proxy("192.0.2.10", 7891, "internal.example, *.launch.test");
        link(42, wifi);
        ProxyInfo fetched = cm.fetchLinkProperties(42).getHttpProxy();
        require(fetched != null && fetched.getPort() == 7891 && fetched.getExclusionList().length == 2, "fetch");
        callback(0, 42, wifi);
        callback(1, 42, wifi);
        require(primary.last != null && fetched.equals(primary.last.getHttpProxy()), "callback-default");
        require("192.0.2.10".equals(System.getProperty("http.proxyHost"))
                && "7891".equals(System.getProperty("https.proxyPort"))
                && select("example.org").address() instanceof InetSocketAddress address
                && address.getHostString().equals("192.0.2.10")
                && select("internal.example") == java.net.Proxy.NO_PROXY, "process-proxy");
        require(receivers.latest.action.equals(Proxy.PROXY_CHANGE_ACTION)
                && fetched.equals(receivers.latest.extra)
                && fetched.getHost().equals(receivers.selectedHostAtDelivery), "broadcast");
        require(receivers.count == 1, "dedup-broadcast");
        require(primary.changes == 1, "dedup");
        ProxySelector originalSelector = ProxySelector.getDefault();
        ProxySelector appDefaultSelector = ProxySelector.of(
                InetSocketAddress.createUnresolved("application.example", 8094));
        ProxySelector.setDefault(appDefaultSelector);
        String exclusionsBeforeFailure = System.getProperty("http.nonProxyHosts");
        failNextEffectiveRead = true;
        callback(0, 42, null);
        require(!failNextEffectiveRead
                && "192.0.2.10".equals(System.getProperty("http.proxyHost"))
                && "7891".equals(System.getProperty("https.proxyPort"))
                && Objects.equals(exclusionsBeforeFailure, System.getProperty("http.nonProxyHosts"))
                && ProxySelector.getDefault() == appDefaultSelector
                && receivers.count == 1 && fetched.equals(receivers.latest.extra),
                "same-network-read-failure-keeps-proxy");
        ProxySelector.setDefault(originalSelector);
        readFails = true;
        defaultId = 43;
        callback(0, 43, null);
        require(System.getProperty("http.proxyHost") == null
                && System.getProperty("https.proxyPort") == null
                && select("example.org") == java.net.Proxy.NO_PROXY
                && receivers.latest.extra == null && receivers.selectedHostAtDelivery == null
                && receivers.count == 2, "read-failure-direct");
        defaultId = 42;
        properties.remove(42);
        callback(0, 42, null);
        onNetConnectionPropertiesChange(1, 42, "fallback-iface", "", null, null, null, 1400, "", null);
        require(primary.last.iface.equals("fallback-iface") && fetched.equals(primary.last.getHttpProxy()),
                "callback-when-proxy-unavailable");
        defaultId = 43;
        callback(1, 43, proxy("", 0, ""));
        require(primary.last.getHttpProxy() == null, "new-default-no-old-proxy");
        defaultId = 42;
        readFails = false;
        link(42, wifi);
        callback(2, 43, proxy("secondary.example", 8080, ""));
        require(secondary.last != null && secondary.last.getHttpProxy() != null
                && secondary.last.getHttpProxy().getPort() == 8080, "callback-nondefault");
        cm.setGlobalProxy(ProxyInfo.buildDirectProxy("global.example", 8001, List.of()));
        require(cm.fetchLinkProperties(42).getHttpProxy().getPort() == 8001, "precedence");
        require(cm.fetchLinkProperties(43).getHttpProxy().getPort() == 8001
                && primary.last.getHttpProxy().getPort() == 8001, "global-callback");
        globalDenied = true;
        global = proxy("settings.example", 8002, "");
        require(receivers.refresh != null, "external-change");
        receivers.refresh.run();
        require("settings.example".equals(System.getProperty("http.proxyHost")), "external-change");
        require(cm.fetchLinkProperties(42).getHttpProxy().getPort() == 8002, "ordinary-effective");
        defaultId = -1;
        require(cm.getProxyForNetwork(null) != null
                && cm.getProxyForNetwork(null).getPort() == 8002, "public-effective");
        defaultId = 42;
        globalDenied = false;
        cm.setGlobalProxy(null);
        require(cm.fetchLinkProperties(42).getHttpProxy().getPort() == 7891, "fallback-link");
        globalDenied = true;
        link(43, proxy("other-network.example", 8090, ""));
        switchDefaultOnEffectiveRead = 43;
        require(fetched.equals(cm.fetchLinkProperties(42).getHttpProxy()), "default-id-proxy-race");
        defaultId = 42;
        switchDefaultOnEffectiveRead = 43;
        callback(1, 42, wifi);
        require(fetched.equals(primary.last.getHttpProxy()) && select("example.org") == java.net.Proxy.NO_PROXY,
                "default-id-callback-race");
        defaultId = 42;
        globalDenied = false;
        link(43, new String[0]);
        link(42, proxy("192.0.2.10", 7891, "changed.example"));
        callback(1, 42, wifi); // older queued notification
        require(primary.last.getHttpProxy().getExclusionList()[0].equals("changed.example"), "no-stale-event");
        require(select("changed.example") == java.net.Proxy.NO_PROXY
                && select("internal.example") != java.net.Proxy.NO_PROXY, "exclusion-only");
        for (int port : new int[]{-1, 0, 70000}) {
            link(42, proxy("invalid.example", port, ""));
            global = proxy("invalid-global.example", port, "");
            require(cm.fetchLinkProperties(42).getHttpProxy() == null, "invalid");
        }
        callback(0, 42, proxy("", 0, ""));
        require(System.getProperty("http.proxyHost") == null && System.getProperty("https.proxyPort") == null
                && System.getProperty("http.nonProxyHosts") == null
                && select("example.org") == java.net.Proxy.NO_PROXY && receivers.latest.extra == null, "clear");
        global = null;
        fallback = proxy("fallback.example", 8082, "");
        ProxyInfo fallbackProxy = cm.fetchLinkProperties(42).getHttpProxy();
        require(fallbackProxy != null && fallbackProxy.getPort() == 8082, "fallback");
        require(cm.fetchLinkProperties(43).getHttpProxy() == null, "nondefault");
        cm.refreshDefaultProxy();
        require("fallback.example".equals(System.getProperty("http.proxyHost")), "pre-bind-proxy");
        NetworkUtils.bound = 43;
        Proxy.setHttpProxyConfiguration(ProxyInfo.buildDirectProxy("stale-bound.example", 8085, List.of()));
        link(43, fallback);
        cm.refreshDefaultProxy();
        require("fallback.example".equals(System.getProperty("http.proxyHost")), "binding-cache");
        link(43, proxy("bound.example", 8084, ""));
        cm.refreshDefaultProxy();
        require("bound.example".equals(System.getProperty("http.proxyHost")), "bound-process");
        NetworkUtils.bound = 0;
        bindOnConnectionRead = 43;
        checkProxyAtRefreshRetry = true;
        cm.refreshDefaultProxy();
        require(!checkProxyAtRefreshRetry && "bound.example".equals(System.getProperty("http.proxyHost")),
                "refresh-races-new-bind");
        int broadcastsBeforeHandover = receivers.count;
        switchDefaultOnEffectiveRead = 44;
        cm.refreshDefaultProxy(42);
        require(defaultId == 44 && "bound.example".equals(System.getProperty("http.proxyHost"))
                && select("example.org") != java.net.Proxy.NO_PROXY
                && receivers.count == broadcastsBeforeHandover, "bound-survives-default-handover");
        defaultId = 42;
        link(43, proxy("", 0, ""));
        cm.refreshDefaultProxy();
        ProxySelector directSelector = ProxySelector.getDefault();
        ProxySelector appSelector = ProxySelector.of(InetSocketAddress.createUnresolved("app.example", 8092));
        ProxySelector.setDefault(appSelector);
        cm.refreshDefaultProxy();
        require(ProxySelector.getDefault() == appSelector, "successful-bound-direct-keeps-app-selector");
        ProxySelector.setDefault(directSelector);
        globalDenied = true;
        global = proxy("ordinary-global.example", 8086, "");
        require(ohBound == 0, "Android-only-bind-fixture");
        Proxy.setHttpProxyConfiguration(cm.getProxyForNetwork(new Network(43)));
        require("ordinary-global.example".equals(System.getProperty("http.proxyHost")),
                "bind-entry-global-precedence");
        cm.refreshDefaultProxy();
        require("ordinary-global.example".equals(System.getProperty("http.proxyHost")),
                "bound-global-precedence");
        properties.remove(43);
        globalDenied = false;
        global = proxy("global.example", 8086, "");
        cm.refreshDefaultProxy();
        require("global.example".equals(System.getProperty("http.proxyHost"))
                && select("example.org") != java.net.Proxy.NO_PROXY, "bound-failure-keeps-authoritative-global");
        global = null;
        globalDenied = true;
        require(cm.getProxyForNetwork(new Network(43)) == null, "disconnected-bound-no-default-proxy");
        link(42, proxy("new-wifi.example", 8091, ""));
        fallback = null;
        callback(1, 42, null);
        require("new-wifi.example".equals(primary.last.getHttpProxy().getHost())
                && select("example.org") == java.net.Proxy.NO_PROXY, "bound-failure-keeps-live-default-link");
        globalDenied = false;
        ohBound = 0;
        NetworkUtils.bound = 0;
        defaultId = 43;
        link(43, proxy("ethernet.example", 8083, ""));
        cm.refreshDefaultProxy();
        require("ethernet.example".equals(System.getProperty("http.proxyHost")), "switch-default");
        globalDenied = true;
        fallback = proxy("ethernet.example", 8083, "");
        link(43, new String[0]);
        ProxySelector.setDefault(appDefaultSelector);
        int broadcastsBeforeRepeatedRefresh = receivers.count;
        effectiveReadsBeforeFailure = 1;
        callback(0, 43, null);
        require(effectiveReadsBeforeFailure == 0
                && "ethernet.example".equals(System.getProperty("http.proxyHost"))
                && "8083".equals(System.getProperty("https.proxyPort"))
                && ProxySelector.getDefault() == appDefaultSelector
                && receivers.count == broadcastsBeforeRepeatedRefresh, "single-effective-read-keeps-proxy");
        effectiveReadsBeforeFailure = -1;
        ProxySelector.setDefault(originalSelector);
        for (int unmetered : new int[]{1, 3}) {
            bearers = new int[]{unmetered};
            require(!cm.isActiveNetworkMetered(), "unmetered");
        }
        for (int[] metered : new int[][]{{0}, {0, 1}, {0, 3}, {99}}) {
            bearers = metered;
            require(cm.isActiveNetworkMetered(), "cellular");
        }
        capsUnavailable = true;
        require(cm.isActiveNetworkMetered(), "active-caps-unavailable");
        defaultId = -1;
        fallback = null;
        cm.refreshDefaultProxy();
        require(!cm.isActiveNetworkMetered() && select("example.org") == java.net.Proxy.NO_PROXY, "no-default");
        ProxySelector.setDefault(appDefaultSelector);
        int broadcastsBeforeFirstDefault = receivers.count;
        defaultId = 43;
        failNextEffectiveRead = true;
        callback(0, 43, null);
        require(!failNextEffectiveRead && ProxySelector.getDefault() == appDefaultSelector
                && receivers.count == broadcastsBeforeFirstDefault, "first-default-without-previous-network");
        ProxySelector.setDefault(originalSelector);
        System.out.println("PASS proxy query, callbacks, priority, property sync, exclusions, and metering");
    }
