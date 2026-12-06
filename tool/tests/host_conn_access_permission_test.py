#!/usr/bin/env python3
"""Host test of ACCESS_NETWORK_STATE in ConnectivityManagerAdapter (R-ADP-080).

AOSP 17 ConnectivityService.enforceAccessPermission (:4245-4248) =
mContext.enforceCallingOrSelfPermission(ACCESS_NETWORK_STATE, "ConnectivityService").  It is the first statement of
23 IConnectivityManager methods, the second of getNetworkCapabilities (after AppOpsManager.checkPackage, which the
adapter does not model), and conditional in three: requestNetwork (TRACK_DEFAULT and LISTEN_FOR_BEST only),
listenForNetwork and pendingListenForNetwork (`if (!hasWifiNetworkListenPermission(nc))`: exactly [TRANSPORT_WIFI]
with ACCESS_WIFI_STATE needs no ACCESS_NETWORK_STATE).

1. The real ConnectivityPermission.java, compiled as it is and driven with a recording Enforcer: enforceAccess asks
   for ACCESS_NETWORK_STATE with "ConnectivityService" and lets the SecurityException through; requestNeedsAccess
   is true exactly for TRACK_DEFAULT and LISTEN_FOR_BEST among AOSP's NetworkRequest.Type names; enforceListen asks
   for ACCESS_WIFI_STATE only for exactly [TRANSPORT_WIFI], skips ACCESS_NETWORK_STATE only when that is granted,
   and otherwise asks for (and throws without) ACCESS_NETWORK_STATE -- for null, [], [WIFI, WIFI], [WIFI, CELLULAR],
   [CELLULAR], [ETHERNET].
2. Source audit of ConnectivityManagerAdapter: each of the 24 unconditional methods has enforceAccessPermission() as
   its first statement; requestNetwork checks requestNeedsAccess(type.name()) on the derived type before it
   registers; the two listen methods call enforceListen(nc == null ? null : nc.getTransportTypes(), ENFORCER) first;
   no other method calls either; no method calls one of the checked methods internally (getActiveNetworkForUid /
   getActiveNetworkInfoForUid use the unchecked private bodies); the Enforcer is Context.enforceCallingOrSelfPermission
   and a missing Context is a SecurityException, never a pass.
3. AOSP 17 still says what this test pins (the method sets above, enforceAccessPermission's body, the requestNetwork
   switch, the listen condition, hasWifiNetworkListenPermission, TRANSPORT_WIFI, the NetworkRequest.Type names), and
   the adapter overrides every AOSP method that enforces the permission.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as killed).
Needs a JDK and the AOSP 17 source (AOSP_ROOT or the usual places).
Run: python3 tool/tests/host_conn_access_permission_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PERM = 'src/framework/app-bridge/connectivity/java/ConnectivityPermission.java'
ADAPTER = 'src/framework/app-bridge/connectivity/java/ConnectivityManagerAdapter.java'
A_CS = 'packages/modules/Connectivity/service/src/com/android/server/ConnectivityService.java'
A_NR = 'packages/modules/Connectivity/framework/src/android/net/NetworkRequest.java'
A_NC = 'packages/modules/Connectivity/framework/src/android/net/NetworkCapabilities.java'

# AOSP 17: enforceAccessPermission() is the first statement
FIRST = ['getActiveNetworkInfo', 'getActiveNetwork', 'getNetworkInfo', 'getNetworkInfoForUid', 'getAllNetworkInfo',
         'getNetworkForType', 'getAllNetworks', 'getDefaultNetworkCapabilitiesForUser', 'isNetworkSupported',
         'getActiveLinkProperties', 'getLinkPropertiesForType', 'getLinkProperties', 'getRestrictBackgroundStatusByCaller',
         'isActiveNetworkMetered', 'getMultipathPreference', 'getLastTetherError', 'getTetherableIfaces',
         'getTetheredIfaces', 'getTetheringErroredIfaces', 'getTetherableUsbRegexs', 'getTetherableWifiRegexs',
         'reportNetworkConnectivity', 'requestBandwidthUpdate']
# second, after mAppOpsManager.checkPackage (not modelled: the adapter checks first)
AFTER_CHECK_PACKAGE = ['getNetworkCapabilities']
UNCONDITIONAL = FIRST + AFTER_CHECK_PACKAGE
LISTEN = ['listenForNetwork', 'pendingListenForNetwork']
REQUEST = 'requestNetwork'
CHECKED = UNCONDITIONAL + LISTEN + [REQUEST]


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


def blank(src):
    """comments and the contents of string / char literals replaced by spaces (offsets kept)"""
    out, i, n = list(src), 0, len(src)
    while i < n:
        c, d = src[i], src[i:i + 2]
        if d == '//':
            j = src.find('\n', i)
            j = n if j < 0 else j
        elif d == '/*':
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
        elif c in '"\'':
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n':
                    out[k] = ' '
            i = j + 1
            continue
        else:
            i += 1
            continue
        for k in range(i, j):
            if out[k] != '\n':
                out[k] = ' '
        i = j
    return ''.join(out)


METHOD = re.compile(r'(?:@Override\s+)?public\s+(?:@\w+(?:\([^)]*\))?\s+)*[\w<>\[\], .]+?\s+(\w+)\s*\(([^)]*)\)\s*'
                    r'(?:throws\s+[\w., ]+)?\{')


def methods(src):
    """name -> [(body start, body end, body text)] of the public methods, on the blanked source"""
    b = blank(src)
    out = {}
    for m in METHOD.finditer(b):
        i, depth = m.end(), 1
        while depth and i < len(b):
            depth += (b[i] == '{') - (b[i] == '}')
            i += 1
        out.setdefault(m.group(1), []).append((m.end(), i - 1, src[m.end():i - 1]))
    return out


def statements(body):
    """the body's statements in order (split at ; { }), whitespace collapsed, comments dropped"""
    parts = (re.sub(r'\s+', ' ', x).strip() for x in re.findall(r'[^;{}]*[;{}]', blank(body)))
    return [x for x in parts if x not in ('', '}')]


def aosp_pins(aosp):
    fails = []
    if aosp is None:
        return ['FAIL no AOSP 17 source (set AOSP_ROOT)']
    cs = (aosp / A_CS).read_text()
    ms = methods(cs)
    first = sorted(n for n, bs in ms.items() if any(statements(b[2])[:1] == ['enforceAccessPermission();'] for b in bs))
    if first != sorted(FIRST):
        fails.append('FAIL AOSP: methods with enforceAccessPermission() first: %s, pinned %s' % (first, sorted(FIRST)))
    anywhere = sorted(n for n, bs in ms.items() if any('enforceAccessPermission();' in blank(b[2]) for b in bs))
    if anywhere != sorted(CHECKED):
        fails.append('FAIL AOSP: methods calling enforceAccessPermission(): %s, pinned %s' % (anywhere, sorted(CHECKED)))
    nc = ms.get('getNetworkCapabilities', [(0, 0, '')])[0][2]
    if statements(nc)[:2] != ['mAppOpsManager.checkPackage(mDeps.getCallingUid(), callingPackageName);',
                              'enforceAccessPermission();']:
        fails.append('FAIL AOSP: getNetworkCapabilities no longer checkPackage + enforceAccessPermission: %s' % statements(nc)[:2])
    m = re.search(r'private void enforceAccessPermission\(\) \{\s*mContext\.enforceCallingOrSelfPermission\(\s*'
                  r'android\.Manifest\.permission\.ACCESS_NETWORK_STATE,\s*"ConnectivityService"\);\s*\}', cs)
    if not m:
        fails.append('FAIL AOSP: enforceAccessPermission() is no longer enforceCallingOrSelfPermission(ACCESS_NETWORK_STATE, "ConnectivityService")')
    rq = ms.get(REQUEST, [(0, 0, '')])[0][2]
    sw = re.search(r'switch \(reqType\) \{(.*?)\n            default:', rq, re.S)
    if not sw:
        fails.append('FAIL AOSP: requestNetwork has no switch (reqType)')
    else:
        enforcing = set()
        for case in re.split(r'\n\s*case ', sw.group(1))[1:]:
            label = case.split(':', 1)[0].strip()
            if 'enforceAccessPermission();' in case:
                enforcing.add(label)
        if enforcing != {'TRACK_DEFAULT', 'LISTEN_FOR_BEST'}:
            fails.append('FAIL AOSP: requestNetwork enforces ACCESS_NETWORK_STATE for %s, pinned TRACK_DEFAULT, LISTEN_FOR_BEST' % sorted(enforcing))
    for n in LISTEN:
        body = ms.get(n, [(0, 0, '')])[0][2]
        if not re.search(r'if \(!hasWifiNetworkListenPermission\(networkCapabilities\)\) \{\s*enforceAccessPermission\(\);\s*\}', body):
            fails.append('FAIL AOSP: %s no longer "if (!hasWifiNetworkListenPermission(nc)) enforceAccessPermission()"' % n)
    hw = re.search(r'private boolean hasWifiNetworkListenPermission\(NetworkCapabilities nc\) \{(.*?)\n    \}', cs, re.S)
    hw = re.sub(r'\s+', ' ', hw.group(1)) if hw else ''
    for want in ('if (nc == null) { return false; }',
                 'if (transportTypes.length != 1 || transportTypes[0] != NetworkCapabilities.TRANSPORT_WIFI) { return false; }',
                 'mContext.enforceCallingOrSelfPermission( android.Manifest.permission.ACCESS_WIFI_STATE, "ConnectivityService");',
                 '} catch (SecurityException e) { return false; } return true;'):
        if want not in hw:
            fails.append('FAIL AOSP: hasWifiNetworkListenPermission lacks %r' % want)
    if not re.search(r'public static final int TRANSPORT_WIFI = 1;', (aosp / A_NC).read_text()):
        fails.append('FAIL AOSP: TRANSPORT_WIFI is no longer 1')
    if request_types(aosp) != ['NONE', 'LISTEN', 'TRACK_DEFAULT', 'REQUEST', 'BACKGROUND_REQUEST', 'TRACK_SYSTEM_DEFAULT',
                               'LISTEN_FOR_BEST', 'RESERVATION']:
        fails.append('FAIL AOSP: NetworkRequest.Type is now %s' % request_types(aosp))
    return fails


def request_types(aosp):
    m = re.search(r'public (?:static )?enum Type \{(.*?)\}', blank((aosp / A_NR).read_text()), re.S)
    return re.findall(r'\b([A-Z_]+)\b', m.group(1).split(';')[0]) if m else []


def adapter_audit(root, aosp):
    fails = []
    src = (root / ADAPTER).read_text()
    b = blank(src)
    ms = methods(src)
    spans = {}
    for n in CHECKED:
        if n not in ms:
            fails.append('FAIL adapter: %s not overridden' % n)
            continue
        if len(ms[n]) != 1:
            fails.append('FAIL adapter: %s defined %d times' % (n, len(ms[n])))
        spans[n] = ms[n][0]
    for n in UNCONDITIONAL:
        if n in spans and statements(spans[n][2])[:1] != ['enforceAccessPermission();']:
            fails.append('FAIL adapter: %s does not start with enforceAccessPermission(): %s' % (n, statements(spans[n][2])[:1]))
    if REQUEST in spans:
        body = blank(spans[REQUEST][2])
        derive = body.find('type = NetworkRequest.Type.values()[reqType];')
        chk = re.search(r'if \(ConnectivityPermission\.requestNeedsAccess\(type\.name\(\)\)\) \{\s*enforceAccessPermission\(\);\s*\}', body)
        reg = body.find('registerCommon(')
        if derive < 0 or not chk or reg < 0 or not derive < chk.start() < reg:
            fails.append('FAIL adapter: requestNetwork does not check requestNeedsAccess(type.name()) between deriving the type and registering')
    for n in LISTEN:
        if n in spans:
            st = statements(spans[n][2])[:1]
            if st != ['ConnectivityPermission.enforceListen( networkCapabilities == null ? null : '
                      'networkCapabilities.getTransportTypes(), ENFORCER);']:
                fails.append('FAIL adapter: %s does not start with enforceListen(nc transports, ENFORCER): %s' % (n, st))
    # every call site lies in exactly the method it belongs to
    for label, pat, owners in (('enforceAccessPermission()', r'(?<![\w.])enforceAccessPermission\(\);', UNCONDITIONAL + [REQUEST]),
                               ('enforceListen()', r'ConnectivityPermission\.enforceListen\(', LISTEN)):
        seen = {}
        for m in re.finditer(pat, b):
            where = [n for n, (s, e, _) in spans.items() if s <= m.start() < e]
            if not where or where[0] not in owners:
                line = b.count('\n', 0, m.start()) + 1
                fails.append('FAIL adapter: %s at line %d, in %s' % (label, line, where[0] if where else 'no checked method'))
            else:
                seen[where[0]] = seen.get(where[0], 0) + 1
        for n in owners:
            if n in spans and seen.get(n, 0) != 1:
                fails.append('FAIL adapter: %s has %d permission check(s), want 1' % (n, seen.get(n, 0)))
    # no checked method is called from inside the adapter (an internal call would check the app again, or a
    # NETWORK_STACK method would answer ACCESS_NETWORK_STATE's exception)
    for n in CHECKED:
        for m in re.finditer(r'(?<![\w.])(?:this\.)?%s\(' % n, b):
            if not re.search(r'public\s+[\w<>\[\], .@]+\s+$', b[max(0, m.start() - 80):m.start()]):   # not its definition
                fails.append('FAIL adapter: %s called internally at line %d' % (n, b.count('\n', 0, m.start()) + 1))
    for n, own in (('getActiveNetworkForUid', 'activeNetwork()'), ('getActiveNetworkInfoForUid', 'activeNetworkInfo()')):
        body = ms.get(n, [(0, 0, '')])[0][2]
        if 'return %s;' % own not in body:
            fails.append('FAIL adapter: %s does not answer through the unchecked %s' % (n, own))
    hb = re.sub(r'\s+', ' ', b)
    for want, why in (
            ('private static void enforceAccessPermission() { ConnectivityPermission.enforceAccess(ENFORCER); }', 'the helper'),
            ('ConnectivityPermission.Enforcer ENFORCER = ConnectivityManagerAdapter::enforcePermission;', 'the Enforcer'),
            ('private static void enforcePermission(String permission, String message) { android.content.Context ctx = permissionContext(); '
             'if (ctx == null) { throw new SecurityException(', 'no Context = SecurityException'),
            ('ctx.enforceCallingOrSelfPermission(permission, message); }', 'Context.enforceCallingOrSelfPermission')):
        if want not in hb:
            fails.append('FAIL adapter: %s: %r missing' % (why, want[:80]))
    if aosp is not None:
        cs_methods = methods((aosp / A_CS).read_text())
        for n, bs in sorted(cs_methods.items()):
            if any('enforceAccessPermission();' in blank(x[2]) for x in bs) and n not in ms:
                fails.append('FAIL adapter: AOSP %s enforces ACCESS_NETWORK_STATE and the adapter does not override it' % n)
    return fails


DRIVER = r'''
package adapter.connectivity;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class PermTest {
    static int passed = 0;
    static List<String> fails = new ArrayList<>();
    static final String ANS = "android.permission.ACCESS_NETWORK_STATE", AWS = "android.permission.ACCESS_WIFI_STATE";

    static void check(boolean ok, String what) {
        if (ok) passed++; else fails.add("FAIL " + what);
    }

    /** Records each check; throws as Context.enforceCallingOrSelfPermission does for an ungranted permission. */
    static final class Rec implements ConnectivityPermission.Enforcer {
        final Set<String> granted;
        final List<String> asked = new ArrayList<>();
        Rec(String... g) { granted = new HashSet<>(Arrays.asList(g)); }
        public void enforce(String permission, String message) {
            asked.add(permission + "/" + message);
            if (!granted.contains(permission)) throw new SecurityException(message + ": Neither user 10000 nor current process has " + permission + ".");
        }
    }

    static String run(Runnable r) {
        try { r.run(); return "ok"; } catch (SecurityException e) { return "SE:" + e.getMessage(); }
    }

    static void listen(int[] t, String[] grants, boolean wifiAsked, boolean ansAsked, boolean throwsSe) {
        Rec rec = new Rec(grants);
        String got = run(() -> ConnectivityPermission.enforceListen(t, rec));
        List<String> want = new ArrayList<>();
        if (wifiAsked) want.add(AWS + "/ConnectivityService");
        if (ansAsked) want.add(ANS + "/ConnectivityService");
        String what = "enforceListen(" + (t == null ? "null" : Arrays.toString(t)) + ", granted " + Arrays.toString(grants) + ")";
        check(rec.asked.equals(want), what + ": asked " + rec.asked + ", want " + want);
        check(got.startsWith("SE:") == throwsSe, what + ": " + got + (throwsSe ? ", want SecurityException" : ", want no exception"));
        if (throwsSe) check(got.contains(ANS), what + ": the exception names " + got + ", want ACCESS_NETWORK_STATE");
    }

    public static void main(String[] args) {
        Rec ok = new Rec(ANS);
        check(run(() -> ConnectivityPermission.enforceAccess(ok)).equals("ok") && ok.asked.equals(List.of(ANS + "/ConnectivityService")),
              "enforceAccess with ACCESS_NETWORK_STATE: asked " + ok.asked);
        Rec no = new Rec();
        String got = run(() -> ConnectivityPermission.enforceAccess(no));
        check(got.startsWith("SE:ConnectivityService: ") && got.contains(ANS) && no.asked.equals(List.of(ANS + "/ConnectivityService")),
              "enforceAccess without it: " + got + ", asked " + no.asked);
        Rec wifiOnly = new Rec(AWS);
        got = run(() -> ConnectivityPermission.enforceAccess(wifiOnly));
        check(got.startsWith("SE:"), "enforceAccess with only ACCESS_WIFI_STATE: " + got);

        for (String type : args) {
            boolean want = type.equals("TRACK_DEFAULT") || type.equals("LISTEN_FOR_BEST");
            check(ConnectivityPermission.requestNeedsAccess(type) == want, "requestNeedsAccess(" + type + ") != " + want);
        }
        check(!ConnectivityPermission.requestNeedsAccess(null), "requestNeedsAccess(null)");

        final int WIFI = 1, CELL = 0, ETH = 3;
        String[] none = {}, wifi = {AWS}, ans = {ANS}, both = {AWS, ANS};
        int[] w = {WIFI};
        listen(w, wifi, true, false, false);
        listen(w, both, true, false, false);
        listen(w, ans, true, true, false);
        listen(w, none, true, true, true);
        for (int[] t : new int[][] { null, {}, {WIFI, WIFI}, {WIFI, CELL}, {CELL, WIFI}, {CELL}, {ETH} }) {
            listen(t, wifi, false, true, true);
            listen(t, ans, false, true, false);
            listen(t, both, false, true, false);
            listen(t, none, false, true, true);
        }
        for (String f : fails) System.out.println(f);
        System.out.println("PASSED " + passed);
    }
}
'''


def behaviour(root, td, aosp):
    jb = jdk_bin()
    src = td / 'src/adapter/connectivity'
    src.mkdir(parents=True)
    shutil.copy(root / PERM, src / 'ConnectivityPermission.java')
    (src / 'PermTest.java').write_text(DRIVER)
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls'), str(src / 'ConnectivityPermission.java'),
                        str(src / 'PermTest.java')], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile: ' + r.stderr.strip()[:600]], 0
    types = request_types(aosp) if aosp else []
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.connectivity.PermTest'] + types,
                       capture_output=True, text=True)
    out = r.stdout.splitlines()
    fails = [l for l in out if l.startswith('FAIL')]
    m = [l for l in out if l.startswith('PASSED ')]
    if r.returncode or not m:
        fails.append('FAIL driver rc %d: %s' % (r.returncode, (r.stdout + r.stderr).strip()[-400:]))
    if len(types) != 8:
        fails.append('FAIL NetworkRequest.Type names not read from AOSP (%d)' % len(types))
    return fails, int(m[0].split()[1]) if m else 0


def run(root):
    aosp = aosp_root()
    fails = aosp_pins(aosp) + adapter_audit(root, aosp)
    with tempfile.TemporaryDirectory() as td:
        f2, passed = behaviour(root, Path(td), aosp)
    return fails + f2, passed


MUTATIONS = [
    ('getNetworkInfo unchecked', ADAPTER, '    public NetworkInfo getNetworkInfo(int networkType) {\n        enforceAccessPermission();\n',
     '    public NetworkInfo getNetworkInfo(int networkType) {\n'),
    ('getNetworkCapabilities unchecked', ADAPTER,
     'String callingAttributionTag) {\n        enforceAccessPermission();\n        if (network == null) return null;\n        logBridged("getNetworkCapabilities',
     'String callingAttributionTag) {\n        if (network == null) return null;\n        logBridged("getNetworkCapabilities'),
    ('a tether one-liner unchecked', ADAPTER, 'getTetheredIfaces()        { enforceAccessPermission(); return new String[0]; }',
     'getTetheredIfaces()        { return new String[0]; }'),
    ('reportNetworkConnectivity unchecked', ADAPTER,
     'public void reportNetworkConnectivity(Network network, boolean hasConnectivity) {\n        enforceAccessPermission();\n',
     'public void reportNetworkConnectivity(Network network, boolean hasConnectivity) {\n'),
    ('check after the native-ready shortcut', ADAPTER,
     '    public boolean isActiveNetworkMetered() {\n        enforceAccessPermission();\n        if (!mNativeReady) return false;\n',
     '    public boolean isActiveNetworkMetered() {\n        if (!mNativeReady) return false;\n        enforceAccessPermission();\n'),
    ('ForUid through the checked method', ADAPTER, '        return activeNetwork();\n    }\n\n    @Override\n    public NetworkInfo getActiveNetworkInfo()',
     '        return getActiveNetwork();\n    }\n\n    @Override\n    public NetworkInfo getActiveNetworkInfo()'),
    ('extra check in a NETWORK_STACK method', ADAPTER, '        logNoEquiv("getActiveNetworkInfoForUid(uid=" + uid + ") -- uid ignored");\n',
     '        enforceAccessPermission();\n        logNoEquiv("getActiveNetworkInfoForUid(uid=" + uid + ") -- uid ignored");\n'),
    ('requestNetwork unchecked', ADAPTER, '        if (ConnectivityPermission.requestNeedsAccess(type.name())) {\n            enforceAccessPermission();\n        }\n', ''),
    ('requestNetwork checks every type', ADAPTER, 'if (ConnectivityPermission.requestNeedsAccess(type.name())) {', 'if (true) {'),
    ('listenForNetwork unchecked', ADAPTER,
     '        // :9878-9880 -- exactly [TRANSPORT_WIFI] with ACCESS_WIFI_STATE needs no ACCESS_NETWORK_STATE\n'
     '        ConnectivityPermission.enforceListen(\n                networkCapabilities == null ? null : networkCapabilities.getTransportTypes(), ENFORCER);\n', ''),
    ('pendingListenForNetwork plain check', ADAPTER,
     '        // :9916-9918, as listenForNetwork\n        ConnectivityPermission.enforceListen(\n'
     '                networkCapabilities == null ? null : networkCapabilities.getTransportTypes(), ENFORCER);\n',
     '        enforceAccessPermission();\n'),
    ('no Context passes', ADAPTER, '        if (ctx == null) {\n            throw new SecurityException(message + ": requires " + permission + " (no context to check against)");\n        }\n',
     '        if (ctx == null) {\n            return;\n        }\n'),
    ('check, not enforce', ADAPTER, '        ctx.enforceCallingOrSelfPermission(permission, message);\n',
     '        ctx.checkCallingOrSelfPermission(permission);\n'),
    ('REQUEST needs it too', PERM, 'return "TRACK_DEFAULT".equals(requestType) || "LISTEN_FOR_BEST".equals(requestType);',
     'return "TRACK_DEFAULT".equals(requestType) || "LISTEN_FOR_BEST".equals(requestType) || "REQUEST".equals(requestType);'),
    ('LISTEN_FOR_BEST forgotten', PERM, 'return "TRACK_DEFAULT".equals(requestType) || "LISTEN_FOR_BEST".equals(requestType);',
     'return "TRACK_DEFAULT".equals(requestType);'),
    ('Wi-Fi exemption without ACCESS_WIFI_STATE', PERM, '                e.enforce(ACCESS_WIFI_STATE, MESSAGE);\n', ''),
    ('Wi-Fi exemption for any transport set containing Wi-Fi', PERM,
     'transports != null && transports.length == 1 && transports[0] == TRANSPORT_WIFI',
     'transports != null && transports.length >= 1 && transports[0] == TRANSPORT_WIFI'),
    ('no fall-through after a refused ACCESS_WIFI_STATE', PERM,
     '                // not granted: AOSP falls through to enforceAccessPermission\n', '                return;\n'),
    ('message not AOSP\'s', PERM, 'static final String MESSAGE = "ConnectivityService";', 'static final String MESSAGE = "ConnectivityManager";'),
    ('wrong permission', PERM, 'ACCESS_NETWORK_STATE = "android.permission.ACCESS_NETWORK_STATE";',
     'ACCESS_NETWORK_STATE = "android.permission.INTERNET";'),
    ('TRANSPORT_WIFI wrong', PERM, 'static final int TRANSPORT_WIFI = 1;', 'static final int TRANSPORT_WIFI = 0;'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_conn_access_permission_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    if aosp_root() is None:
        print('host_conn_access_permission_test: no AOSP 17 source; set AOSP_ROOT')
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d (checked methods: %d unconditional, %d listen, 1 request)' % (passed, len(fails), len(UNCONDITIONAL), len(LISTEN)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (PERM, ADAPTER):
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
    print('host_conn_access_permission_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
