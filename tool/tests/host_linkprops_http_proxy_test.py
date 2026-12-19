#!/usr/bin/env python3
# host-suite: darwin-safe
"""Exercise the production proxy methods and converter on a JDK without a device.

NetConn IPC, Android Parcelables and receiver delivery are fixture boundaries.
The proxy property and selector update methods come from the local AOSP 17 Proxy.java.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None

from host_conn_numeric_address_test import EXPORTS, STUBS, aosp_root, cut_method, jdk_bin

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "src/framework/app-bridge/connectivity/java"
PROXY = "frameworks/base/core/java/android/net/Proxy.java"
ADAPTER = "ConnectivityManagerAdapter.java"
CONVERTER = "ConnectivityConverter.java"
JNI = "oh_net_conn_client.cpp"
SOURCES = {ADAPTER: JAVA / ADAPTER, CONVERTER: JAVA / CONVERTER, JNI: JAVA.parent / "jni" / JNI}
MUTATIONS = [
    ("fetch-proxy", ADAPTER,
     "        lp.setHttpProxy(resolveProxy(netId, defaultNetId, proxy, preReadEffective, preReadOhBoundNetId));",
     "        lp.setHttpProxy(null);", "fetch"),
    ("repeat-effective-read-in-refresh", ADAPTER,
     "                : fetchLinkProperties(defaultNetId, defaultNetId, rawEffective, ohBoundNetId);",
     "                : fetchLinkProperties(defaultNetId, defaultNetId);", "single-effective-read-keeps-proxy"),
    ("callback-proxy", ADAPTER, "                lp.setHttpProxy(self.resolveProxy(netId, defaultNetId, proxy));",
     "                lp.setHttpProxy(null);", "callback-nondefault"),
    ("skip-process-sync", ADAPTER, "            Proxy.setHttpProxyConfiguration(processProxy);",
     "            // Skip process proxy update.", "process-proxy"),
    ("retain-on-clear", ADAPTER, "            Proxy.setHttpProxyConfiguration(processProxy);",
     "            if (force || processProxy != null) Proxy.setHttpProxyConfiguration(processProxy);", "clear"),
    ("skip-global", ADAPTER, "        if (global != null) return global;",
     "        // Ignore global proxy.", "precedence"),
    ("invalid-port", ADAPTER, " || port <= 0 || port > 65535) {",
     ") {", "invalid"),
    ("leak-default", ADAPTER, "netId > 0 && netId == defaultNetId && (rawGlobal == null || local == null)",
     "netId > 0 && (rawGlobal == null || local == null)", "nondefault"),
    ("duplicate-callback", ADAPTER, "        if (!Objects.equals(previous, lp)) {",
     "        if (true) {", "dedup"),
    ("duplicate-broadcast", ADAPTER, "        if (!changed && !processChanged) return lp;",
     "        // Announce even an unchanged proxy.", "dedup-broadcast"),
    ("ignore-process-binding", ADAPTER, "        if (boundNetId > 0 && boundNetId != defaultNetId) {",
     "        if (false) {", "bound-process"),
    ("skip-public-default", ADAPTER, "            return toProxyInfo(nativeGetDefaultHttpProxy());",
     "            return null;", "public-effective"),
    ("retain-on-read-failure", ADAPTER,
     "        if (rawEffective == null) return refreshProcessProxyAfterDefaultReadFailure(boundNetId);",
     "        if (rawEffective == null) return null;", "read-failure-direct"),
    ("clear-on-same-network-read-failure", ADAPTER,
     "        if (mProcessProxyNetId == defaultNetId) return null;",
     "        // Lose the proxy even when no handover occurred.",
     "same-network-read-failure-keeps-proxy"),
    ("unbound-default-proxy-sample", ADAPTER,
     "        return nativeGetDefaultNet() == defaultNetId && nativeGetAppNet() == ohBoundNetId\n"
     "                ? raw : null;",
     "        return raw;", "default-id-proxy-race"),
    ("skip-bind-entry-effective-proxy", ADAPTER,
     "        if (netId > 0 && netId == NetworkUtils.getBoundNetworkForProcess()) {\n"
     "            String[] effective = nativeGetBoundHttpProxy(netId);",
     "        if (false) {\n"
     "            String[] effective = nativeGetBoundHttpProxy(netId);", "bind-entry-global-precedence"),
    ("clear-new-binding", ADAPTER,
     "        if (NetworkUtils.getBoundNetworkForProcess() != boundNetId) {\n"
     "            // Let a newly completed bind keep its proxy while the handler reads",
     "        if (false) {\n"
     "            // Let a newly completed bind keep its proxy while the handler reads", "refresh-races-new-bind"),
    ("no-default-monitor", ADAPTER, "        if (ok) mCallbacks.handler().post(() -> startProxyMonitoring(0));",
     "        // Skip monitor startup.", "monitor-start"),
    ("no-oh-proxy-events", ADAPTER, "        if (!mWatchingProxyEvents) {",
     "        if (false) {", "external-change"),
    ("drop-link-on-proxy-failure", ADAPTER, "                    if (current != null) {",
     "                    if (current == null) return;\n                    if (current != null) {",
     "callback-when-proxy-unavailable"),
    ("stale-binding-cache", ADAPTER, " || mProcessProxyNetId != processNetId",
     "", "binding-cache"),
    ("bound-global-priority", ADAPTER, "            processProxy = resolveBoundProcessProxy(boundProxy);",
     "            processProxy = effective;", "bound-process"),
    ("clear-bound-proxy-on-default-handover", ADAPTER,
     "        if (boundNetId > 0) {\n            refreshBoundProcessProxy(boundNetId);",
     "        if (false) {\n            refreshBoundProcessProxy(boundNetId);",
     "bound-survives-default-handover"),
    ("skip-authoritative-global-on-bound-failure", ADAPTER,
     "        return boundProxy == null ? getGlobalProxy() : toProxyInfo(boundProxy);",
     "        return toProxyInfo(boundProxy);", "bound-failure-keeps-authoritative-global"),
    ("reuse-other-network-proxy", ADAPTER, "ProxyInfo cached = self.mDefaultProxyNetId == netId",
     "ProxyInfo cached = true", "new-default-no-old-proxy"),
    ("metered-read-failure", ADAPTER, "nc == null || !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)",
     "nc != null && !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)",
     "active-caps-unavailable"),
    ("callback-descriptor", JNI, 'ILjava/lang/String;[Ljava/lang/String;)V");',
     'ILjava/lang/String;)V");', "jni-descriptor"),
    ("skip-native-proxy-post-check", JNI, "        && canReadBoundProxy() && isBound();",
     "        && isBound();", "native-disconnected-during-read"),
    ("ignore-native-proxy-ipc-failure", JNI,
     "        && Client().GetDefaultHttpProxyForNetwork(netId, proxy) == OHOS::NetManagerStandard::NETMANAGER_SUCCESS",
     "        && (Client().GetDefaultHttpProxyForNetwork(netId, proxy), true)",
     "native-effective-read-failure"),
    ("lose-native-bound-proxy-payload", JNI, "    return valid ? PackProxy(env, proxy) : nullptr;",
     "    return valid ? PackProxy(env, HttpProxy{}) : nullptr;", "native-proxy-payload"),
    ("delete-foreground", CONVERTER,
     "            nc.addCapability(NetworkCapabilities.NET_CAPABILITY_FOREGROUND);",
     "            // Omit FOREGROUND.", "foreground-connected"),
    ("foreground-without-transport", CONVERTER,
     "        if (hasMappedTransport && (!backgroundNetwork || hasVpn)) {",
     "        if (!backgroundNetwork || hasVpn) {", "foreground-unmapped"),
    ("foreground-in-background", CONVERTER,
     "        if (hasMappedTransport && (!backgroundNetwork || hasVpn)) {",
     "        if (hasMappedTransport) {", "foreground-background"),
    ("metered-wifi", CONVERTER, "        if (hasWifiOrEthernet && !hasCellular) {",
     "        if (false) {", "unmetered"),
    ("unmetered-cellular", CONVERTER, "        if (hasWifiOrEthernet && !hasCellular) {",
     "        if (hasWifiOrEthernet || hasCellular) {", "cellular"),
]


def methods(source, *signatures):
    extracted = [cut_method(source, signature + r"\([^)]*\)\s*\{") for signature in signatures]
    if any(method is None for method in extracted):
        raise ValueError("production method missing: " + repr(signatures))
    return "\n".join(extracted)


def test_bound_proxy(source):
    fixture = Path(__file__).with_name("data") / "linkprops-bound-proxy-driver.cpp"
    method = methods(source, "jobjectArray GetBoundHttpProxy_impl")
    with tempfile.TemporaryDirectory() as work:
        driver = Path(work) / "driver.cpp"
        binary = driver.with_suffix("")
        driver.write_text(fixture.read_text().replace("// PRODUCTION_GET_BOUND_HTTP_PROXY", method))
        subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        str(driver), "-o", str(binary)], check=True)
        return subprocess.run([str(binary)], text=True, capture_output=True)


def test(sources):
    aosp = aosp_root()
    if aosp is None:
        raise ValueError("AOSP 17 source required")
    stubs = {key: value for key, value in STUBS.items() if not key.startswith("hostdns/")}
    stubs["android/net/Network.java"] = """
package android.net;
public record Network(int getNetId) {}
"""
    stubs["android/net/NetworkUtils.java"] = """
package android.net;
public final class NetworkUtils {
    public static int bound;
    public static int getBoundNetworkForProcess() { return bound; }
}
"""
    lp = stubs["android/net/LinkProperties.java"]
    stubs["android/net/LinkProperties.java"] = lp.replace("    public String iface", """
    private ProxyInfo proxy;
    public LinkProperties() {}
    public LinkProperties(LinkProperties lp) { iface = lp.iface; proxy = lp.proxy; }
    public ProxyInfo getHttpProxy() { return proxy; }
    public void setHttpProxy(ProxyInfo value) { proxy = value; }
    public boolean equals(Object o) {
        return o instanceof LinkProperties lp && java.util.Objects.equals(iface, lp.iface)
                && java.util.Objects.equals(proxy, lp.proxy);
    }
    public String iface""")
    caps = stubs["android/net/NetworkCapabilities.java"]
    stubs["android/net/NetworkCapabilities.java"] = caps[:caps.index("    public NetworkCapabilities()")] + """
    private int upKbps, downKbps;
    private final java.util.Set<Integer> caps = new java.util.HashSet<>(), transports = new java.util.HashSet<>();
    public NetworkCapabilities addTransportType(int t) { transports.add(t); return this; }
    public NetworkCapabilities addCapability(int c) { caps.add(c); return this; }
    public NetworkCapabilities removeCapability(int c) { caps.remove(c); return this; }
    public NetworkCapabilities setLinkUpstreamBandwidthKbps(int kbps) { upKbps = kbps; return this; }
    public NetworkCapabilities setLinkDownstreamBandwidthKbps(int kbps) { downKbps = kbps; return this; }
    public int getLinkUpstreamBandwidthKbps() { return upKbps; }
    public int getLinkDownstreamBandwidthKbps() { return downKbps; }
    public NetworkCapabilities setSignalStrength(int strength) { return this; }
    public int[] getCapabilities() { return caps.stream().mapToInt(Integer::intValue).toArray(); }
    public int[] getTransportTypes() { return transports.stream().mapToInt(Integer::intValue).toArray(); }
    public boolean hasCapability(int c) { return caps.contains(c); }
}
"""
    stubs["android/net/Uri.java"] = """
package android.net;
public record Uri(String value) {
    public static final Uri EMPTY = new Uri("");
    public static Uri parse(String value) { return new Uri(value); }
    public String toString() { return value; }
}
"""
    stubs["android/net/ProxyInfo.java"] = """
package android.net;
import java.util.List;
public record ProxyInfo(String getHost, int getPort, List<String> exclusions, Uri getPacFileUrl) {
    public static ProxyInfo buildDirectProxy(String host, int port, List<String> exclusions) {
        return new ProxyInfo(host, port, exclusions, Uri.EMPTY);
    }
    public static ProxyInfo buildPacProxy(Uri pac) { return new ProxyInfo("", -1, List.of(), pac); }
    public String[] getExclusionList() { return exclusions.toArray(String[]::new); }
}
"""
    stubs["android/net/Proxy.java"] = """
package android.net;
import java.net.ProxySelector;
import java.util.List;
public class Proxy {
    private static final ProxySelector sDefaultProxySelector = ProxySelector.getDefault();
    public static final String PROXY_CHANGE_ACTION = "android.intent.action.PROXY_CHANGE";
    public static final String EXTRA_PROXY_INFO = "android.intent.extra.PROXY_INFO";
    static class Log { static void d(String tag, String text) {} }
    static final String TAG = "Proxy";
    static class ProxyUtils { static String exclusionListAsString(String[] e) { return String.join(",", e); } }
    static class PacProxySelector extends ProxySelector {
        public List<java.net.Proxy> select(java.net.URI uri) { throw new UnsupportedOperationException(); }
        public void connectFailed(java.net.URI uri, java.net.SocketAddress address, java.io.IOException error) {}
    }
""" + methods((aosp / PROXY).read_text().replace("@Nullable ", ""),
              "public static void setHttpProxyConfiguration") + "\n" + cut_method(
                  (aosp / PROXY).read_text(),
                  r"public static void setHttpProxyConfiguration\(String host,[^)]*\)\s*\{") + "\n}"
    stubs["adapter/connectivity/" + CONVERTER] = sources[CONVERTER]
    adapter = sources[ADAPTER]
    stubs["adapter/connectivity/" + ADAPTER] = (
        (Path(__file__).with_name("data") / "linkprops-http-proxy-driver.java").read_text()
        + methods(adapter,
                  "private ConnectivityManagerAdapter",
                  "private void startProxyMonitoring",
                  "private static void onNetConnectionPropertiesChange",
                  "private LinkProperties fetchLinkProperties",
                  "private LinkProperties fetchLinkProperties(?=\\(int netId,)",
                  "private LinkProperties fetchLinkProperties(?=\\(int netId, int defaultNetId,)",
                  "private static int parseIntSafe",
                  "private NetworkCapabilities fetchCapabilities",
                  "public boolean isActiveNetworkMetered",
                  "private ProxyInfo resolveProxy",
                  "private ProxyInfo resolveProxy(?=\\(int netId, int defaultNetId, String\\[\\] linkProxy,)",
                  "private static String\\[\\] readEffectiveProxy",
                  "private void refreshDefaultProxy",
                  "private LinkProperties refreshDefaultProxy",
                  "private ProxyInfo resolveBoundProcessProxy",
                  "private boolean updateProcessProxy",
                  "private LinkProperties clearProcessProxy",
                  "private LinkProperties refreshProcessProxyAfterDefaultReadFailure",
                  "private void refreshBoundProcessProxy",
                  "private void notifyProxyChange",
                  "private void deliverLinkProperties",
                  "public ProxyInfo getGlobalProxy",
                  "public ProxyInfo getProxyForNetwork",
                  "private static ProxyInfo toProxyInfo",
                  "public void setGlobalProxy")
        + "\n}"
    )
    stubs["adapter/activity/ActivityManagerAdapter.java"] = """
package adapter.activity;
import adapter.connectivity.ConnectivityManagerAdapter.Intent;
public class ActivityManagerAdapter {
    private static final ActivityManagerAdapter INSTANCE = new ActivityManagerAdapter();
    public static ActivityManagerAdapter getInstance() { return INSTANCE; }
    public int count;
    public Intent latest;
    public String selectedHostAtDelivery;
    public Runnable refresh;
    public boolean observeHttpProxyChanges(Runnable action) { refresh = action; return true; }
    public int deliverToOwnReceivers(Intent intent) {
        selectedHostAtDelivery = System.getProperty("http.proxyHost");
        latest = intent;
        return ++count;
    }

}
"""
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        files = []
        for name, value in stubs.items():
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value)
            files.append(str(target))
        jdk = jdk_bin()
        subprocess.run([str(jdk / "javac"), *EXPORTS, "-d", work, *files], check=True)
        abi = subprocess.check_output([str(jdk / "javap"), "-p", "-s", "-cp", work,
                                       "adapter.connectivity.ConnectivityManagerAdapter"], text=True)
        java = re.search(r"\bonNetConnectionPropertiesChange\([^\n]+\n\s+descriptor: (\S+)", abi)
        native = re.search(r'GetStaticMethodID\(g_adapterClass, "onNetConnectionPropertiesChange",(.*?)\);',
                           sources[JNI], re.S)
        if not java or not native or java[1] != "".join(re.findall(r'"([^"]*)"', native[1])):
            return subprocess.CompletedProcess([], 1, "", "AssertionError: jni-descriptor\n")
        return subprocess.run([str(jdk / "java"), *EXPORTS, "-cp", work,
                               "adapter.connectivity.ConnectivityManagerAdapter"], text=True, capture_output=True)


def main():
    mutate = "--selftest-mutations" in sys.argv
    sources = {name: path.read_text() for name, path in SOURCES.items()}
    if mutate:
        if mutanchors is None:
            raise RuntimeError("mutation checks require mutanchors.py")
        anchors = [mutanchors.check(name, sources[file], before) for name, file, before, _, _ in MUTATIONS]
        if mutanchors.only():
            mutanchors.done(len(MUTATIONS))
        if not all(anchors):
            return 1

    baseline = test(sources)
    print(baseline.stdout, end="")
    print(baseline.stderr, end="", file=sys.stderr)
    if baseline.returncode:
        return baseline.returncode
    native_baseline = test_bound_proxy(sources[JNI])
    print(native_baseline.stdout, end="")
    print(native_baseline.stderr, end="", file=sys.stderr)
    if native_baseline.returncode:
        return native_baseline.returncode
    if not mutate:
        return 0
    killed = 0
    for name, file, before, after, assertion in MUTATIONS:
        changed = sources[file].replace(before, after)
        if name in {"skip-native-proxy-post-check", "ignore-native-proxy-ipc-failure",
                    "lose-native-bound-proxy-payload"}:
            result = test_bound_proxy(changed)
        else:
            result = test({**sources, file: changed})
        hit = result.returncode == 1 and re.search(r"AssertionError: " + assertion + r"\b", result.stderr)
        print(name, "KILLED" if hit else "SURVIVED_OR_ERROR", "rc=" + str(result.returncode),
              result.stderr.splitlines()[0] if result.stderr else "")
        killed += bool(hit)
    print(f"{killed}/{len(MUTATIONS)} KILLED")
    return int(killed != len(MUTATIONS))


if __name__ == "__main__":
    sys.exit(main())
