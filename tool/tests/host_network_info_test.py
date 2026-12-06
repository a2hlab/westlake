#!/usr/bin/env python3
"""Host test of ConnectivityManager.getNetworkInfo(type) with no network of that type (R-ADP-078).

AOSP 17 ConnectivityService.getFilteredNetworkInfoForType (:2951-2961): an unsupported legacy type -> null; a supported
one with no network -> makeFakeNetworkInfo (:2936-2949): new NetworkInfo(type, 0, getNetworkTypeName(type), ""),
available, DISCONNECTED.  Supported is the device's own answer (loadSupportedTypes :1298-1334): WIFI with FEATURE_WIFI,
WIFI_P2P with FEATURE_WIFI_DIRECT, the ten mobile types when TelephonyManager.isDataCapable (FEATURE_TELEPHONY_DATA),
BLUETOOTH with FEATURE_BLUETOOTH, PROXY with FEATURE_WATCH, ETHERNET with FEATURE_ETHERNET or FEATURE_USB_HOST
(deviceSupportsEthernet :2576-2580), VPN always.  Here the features come from the app's PackageManager
(PackageManagerAdapter); a feature that cannot be read counts as absent.

1. The real ConnectivityConverter.isLegacyTypeSupported / toFakeNetworkInfo / legacyTypeName (with FeatureSource and
   the feature constants) and the real ConnectivityManagerAdapter.getNetworkInfo body, cut out of the sources and
   compiled against a recording android.net.NetworkInfo, a fake feature table, netIdForLegacyType and networkInfoFor
   (ACCESS_NETWORK_STATE granted: the permission check is host_conn_access_permission_test's, R-ADP-080);
   for every type -1..19 and 99, exactly the supported ones get the fake (with AOSP's name) and the rest null: Wi-Fi
   only, cellular data supported but disconnected, Wi-Fi unsupported, all features, each optional feature alone,
   usb.host for Ethernet, no features and unknown features (VPN only), an existing network still answered with its own
   info (the unchanged path), a fresh object per call.
2. Source audit of the adapter's feature lookup: the app's PackageManager.hasSystemFeature, null (unknown) without a
   Context or on a failed lookup.
3. AOSP 17 still says what this test pins (the fake info, the null for unsupported types, the feature conditions of
   the supported set, isDataCapable's feature, the feature names, the type names).
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as killed).
Needs a JDK and the AOSP 17 source (AOSP_ROOT or the usual places).
Run: python3 tool/tests/host_network_info_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CONV = 'src/framework/app-bridge/connectivity/java/ConnectivityConverter.java'
ADAPTER = 'src/framework/app-bridge/connectivity/java/ConnectivityManagerAdapter.java'
A_CS = 'packages/modules/Connectivity/service/src/com/android/server/ConnectivityService.java'
A_CM = 'packages/modules/Connectivity/framework/src/android/net/ConnectivityManager.java'
A_TM = 'frameworks/base/telephony/java/android/telephony/TelephonyManager.java'
A_PM = 'frameworks/base/core/java/android/content/pm/PackageManager.java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp', str(Path.home() / 'aosp')):
        if p and (Path(p) / A_CS).exists():
            return Path(p)
    return None


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    a = aosp_root()
    subs = ('linux-x86',) if sys.platform.startswith('linux') else ('darwin-arm64', 'darwin-x86')
    for sub in subs:
        if a and (a / 'prebuilts/jdk/jdk21' / sub / 'bin/javac').exists():
            return a / 'prebuilts/jdk/jdk21' / sub / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


NETWORK_INFO = r'''
package android.net;

/** Records what the code under test does to it; only the members the cut-out code uses. */
public class NetworkInfo {
    public enum DetailedState { IDLE, SCANNING, CONNECTING, AUTHENTICATING, OBTAINING_IPADDR, CONNECTED, SUSPENDED,
        DISCONNECTING, DISCONNECTED, FAILED, BLOCKED, VERIFYING_POOR_LINK, CAPTIVE_PORTAL_CHECK }
    public final int type, subtype;
    public final String typeName, subtypeName;
    public boolean available;
    public DetailedState state = DetailedState.IDLE;   // AOSP's constructor starts at IDLE
    public String origin = "fake";

    public NetworkInfo(int type, int subtype, String typeName, String subtypeName) {
        this.type = type; this.subtype = subtype; this.typeName = typeName; this.subtypeName = subtypeName;
    }
    public void setIsAvailable(boolean isAvailable) { available = isAvailable; }
    public void setDetailedState(DetailedState detailedState, String reason, String extraInfo) { state = detailedState; }
    public boolean isConnected() { return state == DetailedState.CONNECTED; }
}
'''

DRIVER = r'''
package adapter.connectivity;

import android.net.NetworkInfo;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class NetworkInfoTest {
    static int passed = 0;
    static List<String> fails = new ArrayList<>();
    static final String WIFI = "android.hardware.wifi", DATA = "android.hardware.telephony.data";

    static void check(boolean ok, String what) {
        if (ok) passed++; else fails.add("FAIL " + what);
    }

    static String show(NetworkInfo ni) {
        return ni == null ? "null" : ni.origin + "(" + ni.type + "," + ni.subtype + "," + ni.typeName + ",'" + ni.subtypeName
                + "'," + ni.available + "," + ni.state + ")";
    }

    static void fake(AdapterUnderTest d, int t, String name, String scenario) {
        NetworkInfo ni = d.getNetworkInfo(t);
        String s = show(ni);
        check(ni != null && ni.origin.equals("fake") && ni.type == t && ni.subtype == 0 && name.equals(ni.typeName)
                && "".equals(ni.subtypeName), scenario + ": type " + t + " without a network: AOSP fake info expected, got " + s);
        check(ni != null && ni.available && ni.state == NetworkInfo.DetailedState.DISCONNECTED && !ni.isConnected(),
                scenario + ": type " + t + ": available + DISCONNECTED expected, got " + s);
        check(ni != null && d.getNetworkInfo(t) != ni, scenario + ": type " + t + ": a fresh object per call");
    }

    static void none(AdapterUnderTest d, int t, String scenario) {
        NetworkInfo ni = d.getNetworkInfo(t);
        check(ni == null, scenario + ": type " + t + " unsupported: null expected, got " + show(ni));
    }

    static final String DIRECT = "android.hardware.wifi.direct", BT = "android.hardware.bluetooth",
            WATCH = "android.hardware.type.watch", ETH = "android.hardware.ethernet", USB = "android.hardware.usb.host";
    /** AOSP ConnectivityManager.getNetworkTypeName for TYPE_NONE .. TYPE_VPN. */
    static final String[] NAMES = { "MOBILE", "WIFI", "MOBILE_MMS", "MOBILE_SUPL", "MOBILE_DUN", "MOBILE_HIPRI", "WIMAX",
            "BLUETOOTH", "DUMMY", "ETHERNET", "MOBILE_FOTA", "MOBILE_IMS", "MOBILE_CBS", "WIFI_P2P", "MOBILE_IA",
            "MOBILE_EMERGENCY", "PROXY", "VPN" };
    static final int[] MOBILE_TYPES = { 0, 2, 3, 4, 5, 10, 11, 12, 14, 15 };
    static final int[] ALL = { -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 99 };

    static AdapterUnderTest device(Map<String, Boolean> f, Map<Integer, Integer> nets) {
        AdapterUnderTest.features.clear();
        AdapterUnderTest.features.putAll(f);
        return new AdapterUnderTest(nets);
    }

    static Map<String, Boolean> feats(Object... kv) {
        Map<String, Boolean> m = new HashMap<>();
        for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], (Boolean) kv[i + 1]);
        return m;
    }

    /** Every type in ALL: a fake for exactly the types in `supported`, null for the rest. */
    static void exactly(AdapterUnderTest d, String scenario, int... supported) {
        java.util.Set<Integer> s = new java.util.HashSet<>();
        for (int t : supported) s.add(t);
        for (int t : ALL) {
            if (s.contains(t)) fake(d, t, NAMES[t], scenario); else none(d, t, scenario);
        }
    }

    public static void main(String[] a) {
        Map<Integer, Integer> noNets = new HashMap<>();
        Boolean T = Boolean.TRUE, F = Boolean.FALSE;

        // Wi-Fi only, no cellular (this board: PackageManagerAdapter answers telephony.data false); VPN always
        exactly(device(feats(WIFI, T, DATA, F), noNets), "wifi-only", 1, 17);
        // cellular data supported but disconnected (a phone with no network up): every mobile type
        exactly(device(feats(WIFI, T, DATA, T), noNets), "cellular-disconnected", 0, 1, 2, 3, 4, 5, 10, 11, 12, 14, 15, 17);
        // cellular only, Wi-Fi unsupported
        exactly(device(feats(WIFI, F, DATA, T), noNets), "wifi-unsupported", 0, 2, 3, 4, 5, 10, 11, 12, 14, 15, 17);
        // every feature: the full AOSP set; WIMAX / DUMMY / unknown types still unsupported
        exactly(device(feats(WIFI, T, DIRECT, T, DATA, T, BT, T, WATCH, T, ETH, T), noNets), "all-features",
                0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17);
        // one feature at a time
        exactly(device(feats(DIRECT, T), noNets), "wifi-direct-only", 13, 17);
        exactly(device(feats(BT, T), noNets), "bluetooth-only", 7, 17);
        exactly(device(feats(WATCH, T), noNets), "watch-only", 16, 17);
        exactly(device(feats(ETH, T), noNets), "ethernet-feature", 9, 17);
        exactly(device(feats(USB, T), noNets), "usb-host (deviceSupportsEthernet)", 9, 17);
        exactly(device(feats(ETH, F, USB, F), noNets), "no-ethernet", 17);
        // nothing declared / capability unknown: only VPN (no VPN up -> the fake DISCONNECTED info, not null)
        exactly(device(feats(WIFI, F, DIRECT, F, DATA, F, BT, F, WATCH, F, ETH, F, USB, F), noNets), "no-features", 17);
        exactly(device(feats(), noNets), "unknown", 17);
        exactly(device(feats(WIFI, T), noNets), "data-unknown", 1, 17);

        // a network exists: its own info, unchanged (also with unknown features and outside the supported set)
        Map<Integer, Integer> nets = new HashMap<>();
        nets.put(1, 100);
        nets.put(7, 101);
        nets.put(17, 102);
        AdapterUnderTest d = device(feats(), nets);
        NetworkInfo wifi = d.getNetworkInfo(1);
        check(wifi != null && wifi.origin.equals("net100"), "type 1 with a network: that network's info, got " + show(wifi));
        NetworkInfo bt = d.getNetworkInfo(7);
        check(bt != null && bt.origin.equals("net101"), "type 7 with a network: that network's info, got " + show(bt));
        NetworkInfo vpn = d.getNetworkInfo(17);
        check(vpn != null && vpn.origin.equals("net102"), "type 17 with a VPN up: that network's info, got " + show(vpn));
        none(d, 0, "wifi-network-up, features unknown");
        d = device(feats(WIFI, T, DATA, T), nets);
        NetworkInfo wifiUp = d.getNetworkInfo(1);
        check(wifiUp != null && wifiUp.origin.equals("net100"), "type 1 with a network on a Wi-Fi device: that network's info, not the fake, got " + show(wifiUp));
        NetworkInfo mobile = d.getNetworkInfo(0);
        check(mobile != null && mobile.origin.equals("fake") && mobile.type == 0, "type 0 with only Wi-Fi up on a data-capable device: fake, got " + show(mobile));

        System.out.println("passed=" + passed);
        for (String s : fails) System.out.println(s);
        System.exit(fails.isEmpty() ? 0 : 1);
    }
}
'''

def cut_method(src, signature_re):
    """The full text of the method whose header matches signature_re (annotations before it dropped)."""
    m = re.search(signature_re, src)
    if not m:
        return None
    i = src.index('{', m.end() - 1)
    depth = 0
    for j in range(i, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return src[m.start():j + 1]
    return None


def sources(root):
    conv = (root / CONV).read_text()
    adapter = (root / ADAPTER).read_text()
    parts, missing = [], []
    for c in ('FEATURE_WIFI', 'FEATURE_WIFI_DIRECT', 'FEATURE_TELEPHONY_DATA', 'FEATURE_BLUETOOTH', 'FEATURE_WATCH',
              'FEATURE_ETHERNET', 'FEATURE_USB_HOST'):
        m = re.search(r'    public static final String %s = "[^"]*";' % c, conv)
        (parts if m else missing).append(m.group(0) if m else 'ConnectivityConverter.%s' % c)
    iface = cut_method(conv, r'public interface FeatureSource\s*\{')
    (parts if iface else missing).append(iface or 'ConnectivityConverter.FeatureSource')
    for name, args in (('isLegacyTypeSupported', r'int \w+, FeatureSource \w+'), ('toFakeNetworkInfo', r'int \w+'),
                       ('legacyTypeName', r'int \w+'), ('has', r'FeatureSource \w+, String \w+')):
        body = cut_method(conv, r'(?:public|private) static \w+ %s\(%s\)\s*\{' % (name, args))
        (parts if body else missing).append(body or 'ConnectivityConverter.%s' % name)
    gni = cut_method(adapter, r'public NetworkInfo getNetworkInfo\(int networkType\)\s*\{')
    if gni is None:
        missing.append('ConnectivityManagerAdapter.getNetworkInfo')
    if missing:
        return None, ['FAIL cannot cut %s out of the sources' % ', '.join(missing)]
    conv_cls = ('package adapter.connectivity;\nimport android.net.NetworkInfo;\n'
                'public final class ConnectivityConverter {\n%s\n}\n' % '\n'.join(parts))
    under = ('package adapter.connectivity;\nimport android.net.NetworkInfo;\nimport java.util.HashMap;\nimport java.util.Map;\n'
             'class AdapterUnderTest {\n'
             '    static final Map<String, Boolean> features = new HashMap<>();\n'
             '    private final Map<Integer, Integer> nets;\n'
             '    AdapterUnderTest(Map<Integer, Integer> nets) { this.nets = nets; }\n'
             '    private static Boolean hasSystemFeature(String f) { return features.get(f); }\n'
             '    private int netIdForLegacyType(int t) { Integer n = nets.get(t); return n == null ? -1 : n; }\n'
             '    private NetworkInfo networkInfoFor(int netId) {\n'
             '        NetworkInfo ni = new NetworkInfo(-7, 0, "REAL", "");\n'
             '        ni.origin = "net" + netId;\n'
             '        return ni;\n'
             '    }\n'
             '    private void logPartial(String s) { }\n'
             '    private static void enforceAccessPermission() { }   // granted here; R-ADP-080 has its own test\n'
             '%s\n}\n' % gni)
    return {'android/net/NetworkInfo.java': NETWORK_INFO,
            'adapter/connectivity/ConnectivityConverter.java': conv_cls,
            'adapter/connectivity/AdapterUnderTest.java': under,
            'adapter/connectivity/NetworkInfoTest.java': DRIVER}, []


def adapter_audit(root):
    a = (root / ADAPTER).read_text()
    body = cut_method(a, r'private static Boolean hasSystemFeature\(String feature\)\s*\{') or ''
    fails = []
    if not re.search(r'if \(ctx == null\) \{\s*return null;\s*\}', body):
        fails.append('FAIL adapter hasSystemFeature: no Context must be unknown (null)')
    if 'return ctx.getPackageManager().hasSystemFeature(feature);' not in body:
        fails.append("FAIL adapter hasSystemFeature does not ask the app's PackageManager")
    if not re.search(r'catch \(RuntimeException e\) \{[^}]*return null;\s*\}', body):
        fails.append('FAIL adapter hasSystemFeature: a failed lookup must be unknown (null)')
    if 'ConnectivityConverter.isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))' not in a:
        fails.append('FAIL getNetworkInfo does not decide support from the feature lookup')
    return fails

def behaviour(root, td):
    jb = jdk_bin()
    files, fails = sources(root)
    if fails:
        return fails, 0
    paths = []
    for rel, text in files.items():
        p = td / 'src' / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        paths.append(str(p))
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls')] + paths, capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile: ' + r.stderr.strip()[:600]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.connectivity.NetworkInfoTest'],
                       capture_output=True, text=True)
    out = r.stdout.splitlines()
    passed = int(out[0].split('=')[1]) if out and out[0].startswith('passed=') else 0
    fails = [l for l in out if l.startswith('FAIL')]
    if r.returncode and not fails:
        fails = ['FAIL driver rc=%d %s' % (r.returncode, r.stderr.strip()[:400])]
    return fails, passed


def aosp_pins(aosp):
    cs = (aosp / A_CS).read_text()
    cm = (aosp / A_CM).read_text()
    tm = (aosp / A_TM).read_text()
    pmj = (aosp / A_PM).read_text()
    fails = []
    fake = cut_method(cs, r'private NetworkInfo makeFakeNetworkInfo\(int networkType, int uid\)\s*\{') or ''
    filt = cut_method(cs, r'private NetworkInfo getFilteredNetworkInfoForType\(int networkType, int uid\)\s*\{') or ''
    load = cut_method(cs, r'public void loadSupportedTypes\(@NonNull Context ctx, @NonNull TelephonyManager tm\)\s*\{') or ''
    for what, text, needle in (
            ('fake info constructor', fake, 'new NetworkInfo(networkType, 0 /* subtype */,'),
            ('fake info names', fake, 'getNetworkTypeName(networkType), "" /* subtypeName */);'),
            ('fake info available', fake, 'info.setIsAvailable(true);'),
            ('fake info DISCONNECTED', fake, ': DetailedState.DISCONNECTED;'),
            ('null for an unsupported type', filt, 'if (!mLegacyTypeTracker.isTypeSupported(networkType)) {\n            return null;'),
            ('fake for a supported type without a network', filt, 'return makeFakeNetworkInfo(networkType, uid);'),
            ('TYPE_WIFI only with FEATURE_WIFI', load, 'if (pm.hasSystemFeature(FEATURE_WIFI)) {\n                addSupportedType(TYPE_WIFI);'),
            ('TYPE_MOBILE only when data capable', load, 'if (tm.isDataCapable()) {'),
            ('TYPE_MOBILE in the data-capable set', load, 'addSupportedType(TYPE_MOBILE);'),
            ('the whole mobile set with it', load, 'addSupportedType(TYPE_MOBILE_MMS);\n                addSupportedType(TYPE_MOBILE_SUPL);\n'
             '                addSupportedType(TYPE_MOBILE_DUN);\n                addSupportedType(TYPE_MOBILE_HIPRI);\n'
             '                addSupportedType(TYPE_MOBILE_FOTA);\n                addSupportedType(TYPE_MOBILE_IMS);\n'
             '                addSupportedType(TYPE_MOBILE_CBS);\n                addSupportedType(TYPE_MOBILE_IA);\n'
             '                addSupportedType(TYPE_MOBILE_EMERGENCY);'),
            ('TYPE_WIFI_P2P only with FEATURE_WIFI_DIRECT', load, 'if (pm.hasSystemFeature(FEATURE_WIFI_DIRECT)) {\n                addSupportedType(TYPE_WIFI_P2P);'),
            ('TYPE_BLUETOOTH only with FEATURE_BLUETOOTH', load, 'if (pm.hasSystemFeature(FEATURE_BLUETOOTH)) {\n                addSupportedType(TYPE_BLUETOOTH);'),
            ('TYPE_PROXY only with FEATURE_WATCH', load, 'if (pm.hasSystemFeature(FEATURE_WATCH)) {\n                // TYPE_PROXY is only used on Wear\n                addSupportedType(TYPE_PROXY);'),
            ('TYPE_ETHERNET only with deviceSupportsEthernet', load, 'if (deviceSupportsEthernet(ctx)) {\n                addSupportedType(TYPE_ETHERNET);'),
            ('deviceSupportsEthernet = ethernet or usb.host', cs, 'return pm.hasSystemFeature(PackageManager.FEATURE_ETHERNET)\n                || pm.hasSystemFeature(PackageManager.FEATURE_USB_HOST);'),
            ('TYPE_VPN always', load, '// Always add TYPE_VPN as a supported type\n            addSupportedType(TYPE_VPN);'),
            ('isDataCapable is FEATURE_TELEPHONY_DATA', tm, 'return hasCapability(PackageManager.FEATURE_TELEPHONY_DATA,'),
            ('FEATURE_WIFI name', pmj, 'public static final String FEATURE_WIFI = "android.hardware.wifi";'),
            ('FEATURE_TELEPHONY_DATA name', pmj, 'public static final String FEATURE_TELEPHONY_DATA = "android.hardware.telephony.data";'),
            ('FEATURE_WIFI_DIRECT name', pmj, 'public static final String FEATURE_WIFI_DIRECT = "android.hardware.wifi.direct";'),
            ('FEATURE_BLUETOOTH name', pmj, 'public static final String FEATURE_BLUETOOTH = "android.hardware.bluetooth";'),
            ('FEATURE_WATCH name', pmj, 'public static final String FEATURE_WATCH = "android.hardware.type.watch";'),
            ('FEATURE_ETHERNET name', pmj, 'public static final String FEATURE_ETHERNET = "android.hardware.ethernet";'),
            ('FEATURE_USB_HOST name', pmj, 'public static final String FEATURE_USB_HOST = "android.hardware.usb.host";'),
            ('MOBILE name', cm, 'case TYPE_MOBILE:\n                return "MOBILE";'),
            ('WIFI name', cm, 'case TYPE_WIFI:\n                return "WIFI";')) + tuple(
                ('%s name' % n, cm, 'case TYPE_%s:\n                return "%s";' % (n, n))
                for n in ('MOBILE_MMS', 'MOBILE_SUPL', 'MOBILE_DUN', 'MOBILE_HIPRI', 'WIMAX', 'BLUETOOTH', 'DUMMY', 'ETHERNET',
                          'MOBILE_FOTA', 'MOBILE_IMS', 'MOBILE_CBS', 'WIFI_P2P', 'MOBILE_IA', 'MOBILE_EMERGENCY', 'PROXY', 'VPN')):
        if needle not in text:
            fails.append('FAIL AOSP 17 no longer has the %s (%s)' % (what, needle))
    return fails


def run(root):
    fails = aosp_pins(aosp_root()) + adapter_audit(root)
    with tempfile.TemporaryDirectory() as td:
        f2, passed = behaviour(root, Path(td))
    return fails + f2, passed


MUTATIONS = [
    ('the old null for a missing network', ADAPTER,
     '            if (!ConnectivityConverter.isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))) {\n                return null;\n            }\n',
     '            if (true) {\n                return null;\n            }\n'),
    ('fake for every type', ADAPTER,
     '            if (!ConnectivityConverter.isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))) {\n                return null;\n            }\n', ''),
    ('features ignored by the adapter', ADAPTER, 'isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))',
     'isLegacyTypeSupported(networkType, f -> Boolean.TRUE)'),
    ('fake shadows an existing network', ADAPTER,
     '        int netId = netIdForLegacyType(networkType);\n        if (netId < 0) {\n            // AOSP getFilteredNetworkInfoForType',
     '        if (ConnectivityConverter.isLegacyTypeSupported(networkType, f -> hasSystemFeature(f))) {\n'
     '            return ConnectivityConverter.toFakeNetworkInfo(networkType);\n        }\n'
     '        int netId = netIdForLegacyType(networkType);\n        if (netId < 0) {\n            // AOSP getFilteredNetworkInfoForType'),
    ('adapter: no Context taken as present', ADAPTER, '        if (ctx == null) {\n            return null;\n        }\n        try {\n            return ctx.getPackageManager()',
     '        if (ctx == null) {\n            return Boolean.TRUE;\n        }\n        try {\n            return ctx.getPackageManager()'),
    ('adapter: failed lookup taken as present', ADAPTER, '            AdapterLog.w(TAG, "hasSystemFeature(" + feature + ") unreadable: " + e);\n            return null;',
     '            AdapterLog.w(TAG, "hasSystemFeature(" + feature + ") unreadable: " + e);\n            return Boolean.TRUE;'),
    ('MOBILE treated as supported unconditionally', CONV, '                     return has(features, FEATURE_TELEPHONY_DATA);', '                     return true;'),
    ('WIFI treated as supported unconditionally', CONV, '            case 1:  return has(features, FEATURE_WIFI);', '            case 1:  return true;'),
    ('MOBILE keyed on FEATURE_WIFI', CONV, '                     return has(features, FEATURE_TELEPHONY_DATA);', '                     return has(features, FEATURE_WIFI);'),
    ('MOBILE keyed on android.hardware.telephony', CONV, '    public static final String FEATURE_TELEPHONY_DATA = "android.hardware.telephony.data";',
     '    public static final String FEATURE_TELEPHONY_DATA = "android.hardware.telephony";'),
    ('MOBILE_MMS not in the data-capable set', CONV, '            case 0: case 2: case 3:', '            case 0: case 3:'),
    ('unknown counts as present', CONV, '        return b != null && b.booleanValue();', '        return b == null || b.booleanValue();'),
    ('VPN not supported', CONV, '            case 17: return true;', '            case 17: return false;'),
    ('BLUETOOTH unconditional', CONV, '            case 7:  return has(features, FEATURE_BLUETOOTH);', '            case 7:  return true;'),
    ('PROXY unconditional', CONV, '            case 16: return has(features, FEATURE_WATCH);', '            case 16: return true;'),
    ('WIFI_P2P keyed on FEATURE_WIFI', CONV, '            case 13: return has(features, FEATURE_WIFI_DIRECT);', '            case 13: return has(features, FEATURE_WIFI);'),
    ('ETHERNET ignores usb.host', CONV, '            case 9:  return has(features, FEATURE_ETHERNET) || has(features, FEATURE_USB_HOST);',
     '            case 9:  return has(features, FEATURE_ETHERNET);'),
    ('WIMAX supported too', CONV, '            case 17: return true;\n            default: return false;', '            case 17: return true;\n            default: return type == 6;'),
    ('a mobile subtype named wrongly', CONV, '            case 2:  return "MOBILE_MMS";', '            case 2:  return "MMS";'),
    ('fake info not available', CONV, '        ni.setIsAvailable(true);\n        ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED',
     '        ni.setIsAvailable(false);\n        ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED'),
    ('fake info claims a connection', CONV, 'ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED, null, null);\n        return ni;\n    }\n\n    /** Convenience',
     'ni.setDetailedState(NetworkInfo.DetailedState.CONNECTED, null, null);\n        return ni;\n    }\n\n    /** Convenience'),
    ('fake info left IDLE', CONV, '        ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED, null, null);\n        return ni;\n    }\n\n    /** Convenience',
     '        return ni;\n    }\n\n    /** Convenience'),
    ('fake info names the type wrongly', CONV, '        NetworkInfo ni = new NetworkInfo(type, 0, legacyTypeName(type), "");',
     '        NetworkInfo ni = new NetworkInfo(type, 0, "", "");'),
    ('fake info subtype not 0', CONV, '        NetworkInfo ni = new NetworkInfo(type, 0, legacyTypeName(type), "");',
     '        NetworkInfo ni = new NetworkInfo(type, 1, legacyTypeName(type), "");'),
    ('fake info subtype name null', CONV, '        NetworkInfo ni = new NetworkInfo(type, 0, legacyTypeName(type), "");',
     '        NetworkInfo ni = new NetworkInfo(type, 0, legacyTypeName(type), null);'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_network_info_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    if aosp_root() is None:
        print('host_network_info_test: no AOSP 17 source; set AOSP_ROOT')
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (CONV, ADAPTER):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_network_info_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
