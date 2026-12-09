#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of ConnectivityConverter's numeric-only address parsing and its route / LinkProperties handling (T104).

WGame (com.wgame.codeball, original 2c3d9af0) died at launch on r8 (pid 27565) and on a networked r12 (pid 7251):
getLinkProperties -> ConnectivityConverter.toLinkProperties (the DNS loop) -> parseInetAddress -> InetAddress.getByName
-> NetworkOnMainThreadException.  OH's DNS list for that process carried "*": the r12 pid logs `[DNS] dropped server '*'` (r8 had no such log line)
and, on both, off the main thread a moment before the crash, the converter itself logs `parseInetAddress(*) failed`.  Those lines
are fixtures (tool/tests/data/t104-wgame-{r12-pid7251,r8-pid27565}.txt: verbatim, with their source path and sha256);
the value the test feeds the converter is read from them.

1. The full production ConnectivityConverter.java compiled against host test doubles for Android types:
   - android.net.InetAddresses with AOSP's contract: parseNumericAddress takes what AI_NUMERICHOST getaddrinfo takes --
     an IPv4 dotted quad, IPv6 including an embedded IPv4 and a numeric %scope, an IPv4-mapped address as IPv4 -- and
     throws IllegalArgumentException for anything else (brackets included: only getByName strips them); built on the
     JDK's own literal parser (sun.net.util.IPAddressUtil), never a lookup;
   - LinkProperties whose addRoute throws IllegalArgumentException for a route whose interface is set and differs from
     the link's, as AOSP 17's does; RouteInfo / IpPrefix / LinkAddress records; a recording AdapterLog.
   A JDK InetAddressResolverProvider records every name lookup of the JVM: any lookup is a FAIL.
   Cases: the WGame value; hostnames, malformed / bracketed / port forms; "", whitespace, null; numeric IPv4 / IPv6 /
   scoped / embedded-IPv4 / bracketed IPv6 (stripped as libcore's getByName); DNS filtering (P27); link addresses; routes,
   asserting destination, prefix, gateway and interface -- a route whose destination or gateway does not parse is
   dropped whole (never a null destination = the default route, never a null gateway = directly connected), a route on
   another interface is dropped (logged) and never reaches addRoute's exception; OH's "/0" (a default route with its
   destination omitted, as the JNI writes it) is the default route of the gateway's family, as RouteInfo makes it.
2. Source audit: nothing in ConnectivityConverter calls InetAddress.getByName / getAllByName; parseInetAddress parses
   with InetAddresses.parseNumericAddress.
3. AOSP 17 pins: InetAddresses.parseNumericAddress = InetAddressUtils.parseNumericAddress (AI_NUMERICHOST, an
   IllegalArgumentException otherwise); getByName strips IPv6 brackets, then the numeric parse, then lookupHostByName
   (BlockGuard onNetwork); LinkProperties.addRoute's interface check and addDnsServer's null check; RouteInfo's null
   destination (the default route of the gateway's family).
--selftest-mutations: each mutation must fail the check named for it (a mutant that does not compile is killed only
where the compile failure is the expected one).
Needs a JDK 21 (JAVA_HOME, or the AOSP prebuilt) and the AOSP 17 source (AOSP_ROOT or the usual places); without a
working javac or the AOSP source it prints UNTESTED and exits 3 (never a pass, never a kill).
Run: python3 tool/tests/host_conn_numeric_address_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:  # Standalone copies can still run the behaviour checks.
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
CONV = 'src/framework/app-bridge/connectivity/java/ConnectivityConverter.java'
FIXTURES = ('tool/tests/data/t104-wgame-r12-pid7251.txt', 'tool/tests/data/t104-wgame-r8-pid27565.txt')
A_IA = 'packages/modules/Connectivity/framework/src/android/net/InetAddresses.java'
A_IAU = 'libcore/luni/src/main/java/libcore/net/InetAddressUtils.java'
A_I6 = 'libcore/ojluni/src/main/java/java/net/Inet6AddressImpl.java'
A_LP = 'packages/modules/Connectivity/framework/src/android/net/LinkProperties.java'
A_RI = 'packages/modules/Connectivity/framework/src/android/net/RouteInfo.java'
EXPORTS = ['--add-exports', 'java.base/sun.net.util=ALL-UNNAMED']


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp', str(Path.home() / 'aosp')):
        if p and (Path(p) / A_IA).exists():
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


STUBS = {
    'android/net/InetAddresses.java': r'''
package android.net;

import java.net.Inet6Address;
import java.net.InetAddress;
import java.net.UnknownHostException;
import sun.net.util.IPAddressUtil;

/** AOSP's contract (InetAddressUtils.parseNumericAddress, getaddrinfo AI_NUMERICHOST): a numeric literal -- IPv4 dotted
 *  quad, IPv6 with an embedded IPv4 and a %scope (a number, or an interface name the device knows: getaddrinfo maps it
 *  with if_nametoindex, here a fixed table eth0=2 / wlan0=3), IPv4-mapped returned as IPv4 -- or
 *  IllegalArgumentException; no brackets (only getByName strips them); never a lookup.  Built on the JDK's own literal
 *  parser. */
public final class InetAddresses {
    public static int calls;
    static final java.util.Map<String, Integer> IFINDEX = java.util.Map.of("eth0", 2, "wlan0", 3);
    public static InetAddress parseNumericAddress(String a) {
        calls++;
        IllegalArgumentException no = new IllegalArgumentException("Not a numeric address: " + a);
        try {
            if (a.indexOf(':') >= 0) {
                String s = a, scope = null;
                int pct = a.indexOf('%');
                if (pct >= 0) {
                    scope = a.substring(pct + 1); s = a.substring(0, pct);
                    if (IFINDEX.containsKey(scope)) scope = String.valueOf(IFINDEX.get(scope));
                    if (!scope.matches("[0-9]+")) throw no;   // an interface the device does not have
                }
                byte[] b = IPAddressUtil.textToNumericFormatV6(s);
                if (b == null) throw no;
                if (b.length == 4) return InetAddress.getByAddress(b);   // IPv4-mapped
                return scope == null ? InetAddress.getByAddress(b) : Inet6Address.getByAddress(null, b, Integer.parseInt(scope));
            }
            if (!a.matches("(0|[1-9][0-9]{0,2})(\\.(0|[1-9][0-9]{0,2})){3}")) throw no;
            byte[] b = IPAddressUtil.textToNumericFormatV4(a);
            if (b == null) throw no;
            return InetAddress.getByAddress(b);
        } catch (UnknownHostException e) {
            throw no;
        }
    }
}
''',
    'android/net/LinkAddress.java': r'''
package android.net;
public class LinkAddress {
    public final java.net.InetAddress addr; public final int prefix;
    public LinkAddress(java.net.InetAddress addr, int prefix) { this.addr = addr; this.prefix = prefix; }
    public String toString() { return addr.getHostAddress() + "/" + prefix; }
}
''',
    'android/net/IpPrefix.java': r'''
package android.net;
public class IpPrefix {
    public final java.net.InetAddress addr; public final int prefix;
    public IpPrefix(java.net.InetAddress addr, int prefix) { this.addr = addr; this.prefix = prefix; }
    public String toString() { return addr.getHostAddress() + "/" + prefix; }
}
''',
    'android/net/RouteInfo.java': r'''
package android.net;
public class RouteInfo {
    public final IpPrefix dest; public final java.net.InetAddress gw; public final String iface;
    /** AOSP 17 RouteInfo.java:192-204: a null destination is the default route of the gateway's family; neither is invalid. */
    public RouteInfo(IpPrefix dest, java.net.InetAddress gw, String iface) {
        if (dest == null) {
            if (gw == null) throw new IllegalArgumentException("Invalid arguments passed in: " + gw + "," + dest);
            try {
                dest = new IpPrefix(java.net.InetAddress.getByAddress(new byte[gw instanceof java.net.Inet4Address ? 4 : 16]), 0);
            } catch (java.net.UnknownHostException e) { throw new AssertionError(e); }
        }
        this.dest = dest; this.gw = gw; this.iface = iface;
    }
    private RouteInfo(IpPrefix dest, java.net.InetAddress gw, String iface, boolean stored) { this.dest = dest; this.gw = gw; this.iface = iface; }
    public static RouteInfo stored(RouteInfo r, String iface) { return new RouteInfo(r.dest, r.gw, iface, true); }
    public String getInterface() { return iface; }
    public String toString() { return dest + " via " + (gw == null ? "-" : gw.getHostAddress()) + " dev " + iface; }
}
''',
    'android/net/LinkProperties.java': r'''
package android.net;
import java.util.ArrayList;
import java.util.List;
/** Records what the converter does; addRoute's interface check is AOSP 17's (LinkProperties.java:700-703). */
public class LinkProperties {
    public String iface, domains, tcp; public int mtu;
    public final List<LinkAddress> addrs = new ArrayList<>();
    public final List<java.net.InetAddress> dns = new ArrayList<>();
    public final List<RouteInfo> routes = new ArrayList<>();
    public void setInterfaceName(String s) { iface = s; }
    public void setDomains(String s) { domains = s; }
    public boolean addLinkAddress(LinkAddress a) { return addrs.add(a); }
    public int dnsNullAdds;   // AOSP ignores a null server (LinkProperties.java:375-381); the test checks the converter's own guard
    public boolean addDnsServer(java.net.InetAddress a) {
        if (a == null) { dnsNullAdds++; return false; }
        if (dns.contains(a)) return false;
        return dns.add(a);
    }
    public boolean addRoute(RouteInfo r) {
        if (r.getInterface() != null && !r.getInterface().equals(iface))
            throw new IllegalArgumentException("Route added with non-matching interface: " + r.getInterface() + " vs. " + iface);
        return routes.add(RouteInfo.stored(r, iface));
    }
    public void setMtu(int m) { mtu = m; }
    public void setTcpBufferSizes(String s) { tcp = s; }
}
''',
    'android/net/Network.java': r'''
package android.net;
public class Network {
    public Network(int id) { throw new UnsupportedOperationException(); }
}
''',
    'android/net/NetworkCapabilities.java': r'''
package android.net;
public class NetworkCapabilities {
    public static final int TRANSPORT_CELLULAR = 0, TRANSPORT_WIFI = 1, TRANSPORT_BLUETOOTH = 2,
            TRANSPORT_ETHERNET = 3, TRANSPORT_VPN = 4, TRANSPORT_WIFI_AWARE = 5;
    public static final int NET_CAPABILITY_MMS = 0, NET_CAPABILITY_SUPL = 1, NET_CAPABILITY_DUN = 2,
            NET_CAPABILITY_IA = 7, NET_CAPABILITY_XCAP = 9, NET_CAPABILITY_NOT_METERED = 11,
            NET_CAPABILITY_INTERNET = 12, NET_CAPABILITY_NOT_RESTRICTED = 13,
            NET_CAPABILITY_TRUSTED = 14, NET_CAPABILITY_NOT_VPN = 15, NET_CAPABILITY_VALIDATED = 16,
            NET_CAPABILITY_CAPTIVE_PORTAL = 17, NET_CAPABILITY_NOT_ROAMING = 18,
            NET_CAPABILITY_FOREGROUND = 19, NET_CAPABILITY_NOT_CONGESTED = 20,
            NET_CAPABILITY_NOT_SUSPENDED = 21,
            NET_CAPABILITY_NOT_VCN_MANAGED = 28, SIGNAL_STRENGTH_UNSPECIFIED = Integer.MIN_VALUE;
    public NetworkCapabilities() { throw new UnsupportedOperationException(); }
    public NetworkCapabilities addTransportType(int t) { throw new UnsupportedOperationException(); }
    public NetworkCapabilities addCapability(int c) { throw new UnsupportedOperationException(); }
    public NetworkCapabilities removeCapability(int c) { throw new UnsupportedOperationException(); }
    public NetworkCapabilities setLinkUpstreamBandwidthKbps(int kbps) { throw new UnsupportedOperationException(); }
    public NetworkCapabilities setLinkDownstreamBandwidthKbps(int kbps) { throw new UnsupportedOperationException(); }
    public NetworkCapabilities setSignalStrength(int strength) { throw new UnsupportedOperationException(); }
    public int[] getCapabilities() { throw new UnsupportedOperationException(); }
    public int[] getTransportTypes() { throw new UnsupportedOperationException(); }
}
''',
    'android/net/NetworkInfo.java': r'''
package android.net;
public class NetworkInfo {
    public enum DetailedState { CONNECTED, CONNECTING, DISCONNECTED }
    public NetworkInfo(int type, int subtype, String name, String subtypeName) {
        throw new UnsupportedOperationException();
    }
    public void setDetailedState(DetailedState state, String reason, String extraInfo) {
        throw new UnsupportedOperationException();
    }
    public void setIsAvailable(boolean available) { throw new UnsupportedOperationException(); }
}
''',
    'adapter/core/AdapterLog.java': r'''
package adapter.core;
public final class AdapterLog {
    public static final java.util.List<String> warnings = new java.util.ArrayList<>();
    public static void w(String tag, String msg) { warnings.add(tag + ": " + msg); }
    public static void i(String tag, String msg) { }
    public static void d(String tag, String msg) { }
    public static void e(String tag, String msg) { }
}
''',
    'hostdns/RecordingResolverProvider.java': r'''
package hostdns;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.net.spi.InetAddressResolver;
import java.net.spi.InetAddressResolverProvider;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;

/** Every name lookup of this JVM lands here: recorded, then refused (the test FAILs on any record). */
public class RecordingResolverProvider extends InetAddressResolverProvider {
    public static final List<String> lookups = new ArrayList<>();
    @Override public InetAddressResolver get(Configuration c) {
        return new InetAddressResolver() {
            @Override public Stream<InetAddress> lookupByName(String host, LookupPolicy p) throws UnknownHostException {
                lookups.add(host);
                throw new UnknownHostException("host test: no DNS (" + host + ")");
            }
            @Override public String lookupByAddress(byte[] addr) throws UnknownHostException {
                lookups.add("reverse");
                throw new UnknownHostException("host test: no reverse DNS");
            }
        };
    }
    @Override public String name() { return "host-test-recording"; }
}
''',
}

DRIVER = r'''
package adapter.connectivity;

import adapter.core.AdapterLog;
import android.net.LinkProperties;
import android.net.RouteInfo;
import hostdns.RecordingResolverProvider;
import java.net.Inet4Address;
import java.net.Inet6Address;
import java.net.InetAddress;

public class NumericAddressTest {
    static int passed;
    static int failed;
    static void check(boolean ok, String what) {
        if (ok) {
            passed++;
        } else {
            failed++;
            System.out.println("FAIL " + what);
        }
    }
    static void noLookup(String what) {
        check(RecordingResolverProvider.lookups.isEmpty(), what + ": a DNS lookup happened " + RecordingResolverProvider.lookups);
        RecordingResolverProvider.lookups.clear();
    }
    static InetAddress parse(String s) {
        try {
            java.lang.reflect.Method m = ConnectivityConverter.class.getDeclaredMethod("parseInetAddress", String.class);
            m.setAccessible(true);
            return (InetAddress) m.invoke(null, s);
        } catch (java.lang.reflect.InvocationTargetException e) {
            throw new RuntimeException("parseInetAddress(" + s + ") threw " + e.getCause(), e.getCause());
        } catch (ReflectiveOperationException e) {
            throw new RuntimeException(e);
        }
    }
    static void skipped(String s, String what) {
        AdapterLog.warnings.clear();
        InetAddress a = null;
        try { a = parse(s); } catch (RuntimeException e) { check(false, what + ": " + e.getMessage()); }
        check(a == null, what + ": parsed to " + a);
        noLookup(what);
    }
    static InetAddress numeric(String s, String want, Class<?> kind, String what) {
        InetAddress a = null;
        try { a = parse(s); } catch (RuntimeException e) { check(false, what + ": " + e.getMessage()); }
        check(a != null && kind.isInstance(a) && a.getHostAddress().equals(want), what + ": got " + a + " want " + want);
        noLookup(what);
        return a;
    }
    static LinkProperties lp(String iface, String[] addrs, String[] dns, String[] routes, String what) {
        AdapterLog.warnings.clear();
        try {
            LinkProperties r = ConnectivityConverter.toLinkProperties(iface, "", addrs, dns, routes, 1500, "");
            noLookup(what);
            check(r != null, what + ": toLinkProperties returned null");
            return r;
        } catch (RuntimeException e) {
            check(false, what + ": toLinkProperties threw " + e);
            return null;
        }
    }
    static void checkDns(String what, String[] dns, String... expected) {
        LinkProperties link = lp("wlan0", null, dns, null, what);
        if (link == null) return; // lp already recorded the exception.
        var actual = link.dns.stream().map(InetAddress::getHostAddress).toList();
        check(actual.equals(java.util.List.of(expected)), what + ": expected "
                + java.util.List.of(expected) + ", got " + actual);
    }
    static String routes(LinkProperties l) {
        if (l == null) return "null";
        StringBuilder b = new StringBuilder();
        for (RouteInfo r : l.routes) b.append(b.length() > 0 ? "; " : "").append(r);
        return b.toString();
    }
    static boolean warned(String part) {
        for (String w : AdapterLog.warnings) if (w.contains(part)) return true;
        return false;
    }
    public static void main(String[] args) {
        // the value the crash received, read from the WGame fixtures (r12 pid 7251, r8 pid 27565): OH's DNS list carried it
        for (String v : args) {
            skipped(v, "\"" + v + "\" (the WGame value, from the fixtures)");
            check(AdapterLog.warnings.size() == 1 && AdapterLog.warnings.get(0).contains("parseInetAddress(" + v + ")"),
                  "\"" + v + "\" is warned once: " + AdapterLog.warnings);
        }
        check(args.length >= 1, "the fixtures gave the crashing value");
        skipped("dns.google", "a hostname");
        skipped("localhost", "localhost");
        skipped("1:2:::3", "a malformed IPv6 literal");
        skipped("1.2.3", "a three-part IPv4");
        skipped("256.1.1.1", "an IPv4 octet over 255");
        skipped("192.0.2.1:53", "an IPv4 address with a port");
        skipped("[2001:db8::1]:53", "a bracketed IPv6 with a port");
        skipped("[1.2.3.4]", "an IPv4 in brackets (getByName strips brackets for IPv6 only)");
        skipped("[fe80::1", "an unbalanced bracket");
        skipped("", "the empty string");
        skipped("   ", "whitespace only (getByName(\"\") would be loopback)");
        skipped(null, "null");
        numeric("8.8.8.8", "8.8.8.8", Inet4Address.class, "numeric IPv4");
        numeric(" 10.0.0.1 ", "10.0.0.1", Inet4Address.class, "numeric IPv4 with spaces");
        numeric("2001:4860:4860::8888", "2001:4860:4860:0:0:0:0:8888", Inet6Address.class, "numeric IPv6");
        InetAddress sc = numeric("fe80::1%2", "fe80:0:0:0:0:0:0:1%2", Inet6Address.class, "a scoped IPv6 (numeric scope)");
        check(sc instanceof Inet6Address && ((Inet6Address) sc).getScopeId() == 2, "scoped IPv6 keeps scope 2: " + sc);
        numeric("::ffff:1.2.3.4", "1.2.3.4", Inet4Address.class, "an IPv4-mapped IPv6");
        numeric("64:ff9b::192.0.2.33", "64:ff9b:0:0:0:0:c000:221", Inet6Address.class, "an IPv6 with an embedded IPv4");
        numeric("[2001:db8::1]", "2001:db8:0:0:0:0:0:1", Inet6Address.class, "a bracketed IPv6 (stripped as getByName does)");
        numeric("[fe80::1%2]", "fe80:0:0:0:0:0:0:1%2", Inet6Address.class, "a bracketed scoped IPv6");
        InetAddress ns = numeric("fe80::1%eth0", "fe80:0:0:0:0:0:0:1%2", Inet6Address.class, "a named scope (eth0 = index 2 on this device)");
        check(ns instanceof Inet6Address && ((Inet6Address) ns).getScopeId() == 2, "a named scope maps to its index: " + ns);
        skipped("fe80::1%nosuch0", "a named scope of an interface the device does not have");

        // the DNS loop of the crash
        LinkProperties l = lp("eth0", new String[] {"192.168.1.5/24", "*/24", "[fe80::1%2]/64"},
                new String[] {"*", "10.0.0.1", "dns.google", "[2001:db8::53]"}, new String[0], "the DNS loop");
        check(l != null && l.dns.size() == 2 && l.dns.get(0).getHostAddress().equals("10.0.0.1")
              && l.dns.get(1).getHostAddress().equals("2001:db8:0:0:0:0:0:53"), "DNS servers = [10.0.0.1, 2001:db8::53]: " + (l == null ? null : l.dns));
        check(l != null && l.dnsNullAdds == 0, "a null DNS server reached addDnsServer (the converter's own guard): " + (l == null ? null : l.dnsNullAdds));
        check(l != null && l.addrs.size() == 2 && l.addrs.get(0).toString().equals("192.168.1.5/24")
              && l.addrs.get(1).toString().equals("fe80:0:0:0:0:0:0:1%2/64"), "link addresses: " + (l == null ? null : l.addrs));

        checkDns("IPv6 link-local and IPv4 DNS", new String[] {"fe80::1%wlan0", "8.8.8.8", "1.1.1.1"},
                "8.8.8.8", "1.1.1.1");
        checkDns("IPv6 link-local and global IPv6 DNS",
                new String[] {"fe80::1", "2001:4860:4860::8888", "fe80::2%wlan0"},
                "2001:4860:4860:0:0:0:0:8888");
        checkDns("IPv4-only DNS", new String[] {"192.168.1.1", "8.8.4.4"}, "192.168.1.1", "8.8.4.4");
        checkDns("IPv6 link-local DNS only", new String[] {"fe80::1%wlan0", "febf::53%wlan0"},
                "fe80:0:0:0:0:0:0:1%3", "febf:0:0:0:0:0:0:53%3");
        checkDns("empty DNS list", new String[0]);
        checkDns("absent DNS list", null);
        checkDns("invalid DNS with valid alternatives", new String[] {"not-an-ip", "fe80::1%wlan0", "8.8.8.8"},
                "8.8.8.8");
        checkDns("all DNS invalid", new String[] {"not-an-ip", "", null});
        checkDns("unspecified IPv4 cannot replace scoped DNS", new String[] {"fe80::53%wlan0", "0.0.0.0"},
                "fe80:0:0:0:0:0:0:53%3", "0.0.0.0");
        checkDns("unspecified IPv6 cannot replace scoped DNS", new String[] {"fe80::53%wlan0", "::"},
                "fe80:0:0:0:0:0:0:53%3", "0:0:0:0:0:0:0:0");
        checkDns("IPv4 link-local DNS and IPv4 DNS", new String[] {"169.254.1.1", "8.8.8.8"},
                "169.254.1.1", "8.8.8.8");
        checkDns("IPv4 link-local DNS as an alternative", new String[] {"fe80::1%wlan0", "169.254.1.1"},
                "169.254.1.1");
        checkDns("IPv4 link-local DNS retained with another resolver",
                new String[] {"fe80::1%wlan0", "169.254.1.1", "8.8.8.8"}, "169.254.1.1", "8.8.8.8");

        l = lp("wlan0", new String[] {"fe80::1234/64", "192.168.1.5/24"},
                new String[] {"fe80::1%wlan0", "192.168.1.1"}, null, "link-local link address with mixed DNS");
        check(l != null && l.addrs.stream().map(Object::toString).toList()
                .equals(java.util.List.of("fe80:0:0:0:0:0:0:1234/64", "192.168.1.5/24")),
                "link-local link address with mixed DNS: " + (l == null ? null : l.addrs));
        check(l != null && l.dns.stream().map(InetAddress::getHostAddress).toList().equals(java.util.List.of("192.168.1.1")),
                "mixed DNS alongside a link-local link address: " + (l == null ? null : l.dns));

        // routes: destination, prefix, gateway, interface
        l = lp("eth0", new String[0], new String[0], new String[] {"0.0.0.0/0,192.168.1.1,eth0"}, "an IPv4 default route");
        check(routes(l).equals("0.0.0.0/0 via 192.168.1.1 dev eth0"), "IPv4 default route: " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"[2001:db8:1::]/64,fe80::1%2,eth0"}, "a bracketed IPv6 route");
        check(routes(l).equals("2001:db8:1:0:0:0:0:0/64 via fe80:0:0:0:0:0:0:1%2 dev eth0"), "bracketed IPv6 route: " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"10.0.0.0/8,,eth0"}, "a directly connected route");
        check(routes(l).equals("10.0.0.0/8 via - dev eth0"), "directly connected route (empty gateway): " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {",192.0.2.1,eth0"}, "a route with no destination");
        check(routes(l).equals("0.0.0.0/0 via 192.0.2.1 dev eth0"), "no destination given -> the default route via the gateway: " + routes(l));
        // OH's default route with its destination omitted, as the JNI writes it: address_ ("") + "/" + prefixlen_ (0)
        l = lp("eth0", new String[0], new String[0], new String[] {"/0,192.0.2.1,eth0"}, "the /0 wire form, IPv4 gateway");
        check(routes(l).equals("0.0.0.0/0 via 192.0.2.1 dev eth0"), "the /0 wire form (IPv4 gateway) -> the IPv4 default route: " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"/0,fe80::1%2,eth0"}, "the /0 wire form, IPv6 gateway");
        check(routes(l).equals("0:0:0:0:0:0:0:0/0 via fe80:0:0:0:0:0:0:1%2 dev eth0"), "the /0 wire form (IPv6 gateway) -> the IPv6 default route: " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"/0,,eth0"}, "the /0 wire form with no gateway");
        check(l != null && l.routes.isEmpty(), "/0 with no gateway: no route (RouteInfo would reject it): " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"/24,192.0.2.1,eth0"}, "an empty address with a nonzero prefix");
        check(l != null && l.routes.isEmpty() && warned("destination is not a numeric address"), "/24 with no address dropped: " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"*/0,192.0.2.1,eth0"}, "a destination that does not parse");
        check(l != null && l.routes.isEmpty() && warned("destination is not a numeric address"), "*/0 dropped whole (not a default route): " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"0.0.0.0/0,*,eth0"}, "a gateway that does not parse");
        check(l != null && l.routes.isEmpty() && warned("gateway is not a numeric address"), "0.0.0.0/0 via * dropped whole (not directly connected): " + routes(l));
        l = lp("eth0", new String[0], new String[0], new String[] {"10.1.0.0/16,10.0.0.1,wlan0", "10.2.0.0/16,10.0.0.1,eth0"}, "a route on another interface");
        check(routes(l).equals("10.2.0.0/16 via 10.0.0.1 dev eth0") && warned("is not the link's"), "wlan0 route dropped (logged), eth0 route kept: " + routes(l));
        l = lp("", new String[0], new String[0], new String[] {"10.3.0.0/16,10.0.0.1,eth0"}, "a route on a link with no interface name");
        check(l != null && l.routes.isEmpty() && warned("is not the link's"), "eth0 route on an unnamed link dropped: " + routes(l));
        l = lp("", new String[0], new String[0], new String[] {"10.10.0.0/16,,"}, "an unnamed link with an omitted route interface");
        check(routes(l).equals("10.10.0.0/16 via - dev null"), "unnamed link with an omitted route interface: the route kept: " + routes(l));
        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed != 0) System.exit(1);
    }
}
'''


def cut_method(src, signature_re):
    """The full text of the method whose header matches signature_re."""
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


def fixture_values(root):
    """(values, fails): the strings the WGame process's converter failed on, from the fixtures (each a verbatim cut)."""
    vals, fails = [], []
    for f in FIXTURES:
        p = root / f
        if not p.exists():
            fails.append('FAIL fixture %s missing' % f); continue
        t = p.read_text()
        if not re.search(r'^# source sha256: [0-9a-f]{64}$', t, re.M):
            fails.append('FAIL fixture %s has no source sha256' % f)
        got = set(re.findall(r'OH_ConnAdapter: parseInetAddress\((.*?)\) failed', t))
        dropped = set(re.findall(r"\[DNS\] dropped server '(.*?)'", t))
        stack = all(x in t for x in ('NetworkOnMainThreadException', 'java.net.InetAddress.getByName',
                                     'ConnectivityConverter.parseInetAddress', 'ConnectivityConverter.toLinkProperties'))
        if not got or (dropped and got != dropped) or not stack:   # r8 had no `dropped server` log
            fails.append('FAIL fixture %s: failed values %s, dropped servers %s, crash stack %s' % (f, got, dropped, stack))
        vals += sorted(got)
    return sorted(set(vals)), fails


def sources(root):
    files = dict(STUBS)
    files['adapter/connectivity/ConnectivityConverter.java'] = (root / CONV).read_text()
    files['adapter/connectivity/NumericAddressTest.java'] = DRIVER
    return files


def source_audit(root):
    conv = (root / CONV).read_text()
    fails = []
    code = re.sub(r'/\*.*?\*/|//[^\n]*', '', conv, flags=re.S)   # comments may name getByName
    for call in ('InetAddress.getByName(', 'InetAddress.getAllByName(', '.getCanonicalHostName(', '.getHostName('):
        if call in code:
            fails.append('FAIL %s calls %s (a DNS lookup)' % (CONV, call))
    body = cut_method(conv, r'private static InetAddress parseInetAddress\(String \w+\)\s*\{') or ''
    if 'InetAddresses.parseNumericAddress(' not in body:
        fails.append('FAIL parseInetAddress does not parse with InetAddresses.parseNumericAddress')
    return fails


def behaviour(root, td):
    jb = jdk_bin()
    vals, fails = fixture_values(root)
    if fails:
        return fails, 0
    paths = []
    for rel, text in sources(root).items():
        p = td / 'src' / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        paths.append(str(p))
    r = subprocess.run([str(jb / 'javac'), '-nowarn'] + EXPORTS + ['-d', str(td / 'cls')] + paths, capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile: ' + r.stderr.strip()[:800]], 0
    svc = td / 'cls/META-INF/services/java.net.spi.InetAddressResolverProvider'
    svc.parent.mkdir(parents=True, exist_ok=True)
    svc.write_text('hostdns.RecordingResolverProvider\n')
    r = subprocess.run([str(jb / 'java')] + EXPORTS + ['-cp', str(td / 'cls'), 'adapter.connectivity.NumericAddressTest'] + vals,
                       capture_output=True, text=True)
    out = r.stdout.splitlines()
    summary = re.fullmatch(r'passed=(\d+) failed=(\d+)', out[-1]) if out else None
    fails = [line for line in out if line.startswith('FAIL ')]
    if (not summary or int(summary[1]) == 0 or int(summary[2]) != len(fails)
            or r.returncode != int(bool(fails))):
        print('Driver stdout: %r; stderr: %r' % (r.stdout[-400:], r.stderr[-400:]))
        return ['FAIL driver did not finish its assertions: rc=%d' % r.returncode], 0
    return fails, int(summary[1])


def aosp_pins(aosp):
    fails = []
    ia, iau, i6, lp, ri = ((aosp / f).read_text() for f in (A_IA, A_IAU, A_I6, A_LP, A_RI))
    pn = cut_method(ia, r'public static @NonNull InetAddress parseNumericAddress\(@NonNull String address\)\s*\{') or ''
    nt = cut_method(iau, r'public static InetAddress parseNumericAddressNoThrow\(String address\)\s*\{') or ''
    pt = cut_method(iau, r'public static InetAddress parseNumericAddress\(String address\)\s*\{') or ''
    sb = cut_method(iau, r'public static InetAddress parseNumericAddressNoThrowStripOptionalBrackets\(String address\)\s*\{') or ''
    la = cut_method(i6, r'public InetAddress\[\] lookupAllHostAddr\(String host, int netId\)') or ''
    lh = cut_method(i6, r'private static InetAddress\[\] lookupHostByName\(String host, int netId\)') or ''
    ar = cut_method(lp, r'public boolean addRoute\(@NonNull RouteInfo route\)\s*\{') or ''
    ad = cut_method(lp, r'public boolean addDnsServer\(@NonNull InetAddress dnsServer\)\s*\{') or ''
    for what, text, needle in (
            ('InetAddresses.parseNumericAddress = InetAddressUtils.parseNumericAddress', pn, 'return InetAddressUtils.parseNumericAddress(address);'),
            ('numeric parse with AI_NUMERICHOST', nt, 'hints.ai_flags = AI_NUMERICHOST;'),
            ('IllegalArgumentException for a non-numeric string', pt, 'throw new IllegalArgumentException("Not a numeric address: " + address);'),
            ('getByName strips IPv6 (only) brackets', sb, 'if (address.startsWith("[") && address.endsWith("]") && address.indexOf(\':\') != -1) {'),
            ('getByName tries the numeric parse first', la, 'InetAddressUtils.parseNumericAddressNoThrowStripOptionalBrackets(host);'),
            ('then a name lookup', la, 'return lookupHostByName(host, netId);'),
            ('the name lookup tells StrictMode (NetworkOnMainThreadException)', lh, 'BlockGuard.getThreadPolicy().onNetwork();'),
            ("addRoute rejects a route on another interface", ar, 'if (routeIface != null && !routeIface.equals(mIfaceName)) {'),
            ("with IllegalArgumentException", ar, 'throw new IllegalArgumentException(\n                    "Route added with non-matching interface: "'),
            ("addDnsServer's null check", ad, 'if (dnsServer != null && !mDnses.contains(dnsServer)) {'),
            ("RouteInfo's null destination = the IPv4 default for an IPv4 gateway", ri, 'destination = new IpPrefix(NetworkStackConstants.IPV4_ADDR_ANY, 0);'),
            ("RouteInfo's null destination = the IPv6 default otherwise", ri, 'destination = new IpPrefix(NetworkStackConstants.IPV6_ADDR_ANY, 0);'),
            ("RouteInfo rejects no destination and no gateway", ri, '// no destination, no gateway. invalid.')):
        if needle not in text:
            fails.append('FAIL AOSP 17 no longer has the %s (%s)' % (what, needle))
    return fails


def javac_runs():
    try:
        return subprocess.run([str(jdk_bin() / 'javac'), '-version'], capture_output=True, text=True).returncode == 0
    except OSError:
        return False


def run(root):
    fails = aosp_pins(aosp_root()) + source_audit(root)
    with tempfile.TemporaryDirectory() as td:
        f2, passed = behaviour(root, Path(td))
    return fails + f2, passed


PI = '''        try {
            return InetAddresses.parseNumericAddress(t);
        } catch (IllegalArgumentException e) {'''
PARSE = '            return InetAddresses.parseNumericAddress(t);'
ROUTE_BLOCK = '''                if (ri.getInterface() != null && !ri.getInterface().equals(linkIface)) {
                    AdapterLog.w(TAG, "route " + r + " dropped: interface " + ri.getInterface()
                            + " is not the link's (" + linkIface + ")");
                    continue;
                }
                try {
                    lp.addRoute(ri);
                } catch (IllegalArgumentException e) {
                    AdapterLog.w(TAG, "route " + r + " dropped: " + e);
                }'''
DNS_FILTER = '                if (hasUsableAlternativeDns && isIpv6LinkLocal(ia)) {'
DNS_ALTERNATIVE = '                    hasUsableAlternativeDns |= !isIpv6LinkLocal(ia) && !ia.isAnyLocalAddress();'
IPV6_LINK_LOCAL = '        return address instanceof Inet6Address && address.isLinkLocalAddress();'
DNS_PARSE = '                InetAddress ia = parseInetAddress(d);'
LINK_ADD = '                    lp.addLinkAddress(la);'
DNS_LOOP = '            for (InetAddress ia : parsedDnses) {'
MUTATIONS = [
    ('CD1_no_linklocal_filter', CONV, DNS_FILTER, '                if (false) {'),
    ('CD2_drops_all_ipv6', CONV, DNS_FILTER, '                if (hasUsableAlternativeDns && ia instanceof Inet6Address) {'),
    ('CD3_drops_sole_linklocal_to_empty', CONV, DNS_FILTER,
     '                if (isIpv6LinkLocal(ia)) {'),
    ('CD4_filters_link_addresses_too', CONV, LINK_ADD,
     '                    if (!parseInetAddress(a.split("/")[0]).isLinkLocalAddress()) lp.addLinkAddress(la);'),
    ('CD5_reorders_non_linklocal_dns', CONV, DNS_LOOP,
     '            parsedDnses.sort(java.util.Comparator.comparing(InetAddress::getHostAddress));\n' + DNS_LOOP),
    ('CD6_breaks_scoped_ipv6_parse', CONV, DNS_PARSE,
     '                InetAddress ia = parseInetAddress(d != null && d.contains("%") ? null : d);'),
    ('CD7_anylocal_triggers_drop', CONV, DNS_ALTERNATIVE,
     '                    hasUsableAlternativeDns |= !isIpv6LinkLocal(ia);'),
    ('CD8_drops_ipv4_linklocal', CONV, IPV6_LINK_LOCAL,
     '        return address.isLinkLocalAddress();'),
    ('returns null for a DNS-only link', CONV, DNS_PARSE,
     '                if (addrs == null && routes == null) return null;\n' + DNS_PARSE),
    ('reverses the IPv6 link-local DNS filter', CONV, DNS_FILTER,
     '                if (hasUsableAlternativeDns && !isIpv6LinkLocal(ia)) {'),
    ('back to getByName (a DNS lookup)', CONV, PI, '''        try {
            return InetAddress.getByName(t);
        } catch (java.net.UnknownHostException e) {'''),
    ('the IllegalArgumentException escapes', CONV, '        } catch (IllegalArgumentException e) {\n            AdapterLog.w(TAG, "parseInetAddress(',
     '        } catch (UnsupportedOperationException e) {\n            AdapterLog.w(TAG, "parseInetAddress('),
    ('no trim', CONV, '        String t = s.trim();', '        String t = s;'),
    ('whitespace resolved as the empty name (loopback)', CONV, '''        if (t.isEmpty()) {
            return null;
        }''', '''        if (t.isEmpty()) {
            try { return InetAddress.getByName(t); } catch (java.net.UnknownHostException e) { return null; }
        }'''),
    ('every address skipped', CONV, PARSE, '            return null;'),
    ('a non-numeric value not warned', CONV, '            AdapterLog.w(TAG, "parseInetAddress(" + s + ") skipped: not a numeric address");\n', ''),
    ('the DNS loop keeps a null server', CONV, DNS_PARSE,
     DNS_PARSE + '\n                if (ia == null) lp.addDnsServer(ia);'),
    ('a non-numeric value resolved as a fallback', CONV, '''            AdapterLog.w(TAG, "parseInetAddress(" + s + ") skipped: not a numeric address");
            return null;''', '''            AdapterLog.w(TAG, "parseInetAddress(" + s + ") skipped: not a numeric address");
            try { return InetAddress.getByName(t); } catch (java.net.UnknownHostException u) { return null; }'''),
    # round 2 (Codex / GLM #260 r1): the four survivors, brackets, routes, addRoute
    ('scoped IPv6 dropped', CONV, PARSE, '            if (t.indexOf(\'%\') >= 0) {\n                return null;\n            }\n' + PARSE),
    ('embedded-IPv4 IPv6 dropped', CONV, PARSE, '            if (t.indexOf(\':\') >= 0 && t.indexOf(\'.\') >= 0) {\n                return null;\n            }\n' + PARSE),
    ('IPv4 with a port accepted', CONV, PARSE, '            if (t.indexOf(\':\') > 0 && t.indexOf(\':\') == t.lastIndexOf(\':\') && t.indexOf(\'.\') > 0) {\n'
     '                t = t.substring(0, t.indexOf(\':\'));\n            }\n' + PARSE),
    ('every route destination discarded', CONV, '                    dest = new android.net.IpPrefix(ia, prefix);', '                    dest = null;'),
    ('the production InetAddresses import removed', CONV, 'import android.net.InetAddresses;\n', ''),
    ('IPv6 brackets not stripped', CONV, '        if (t.startsWith("[") && t.endsWith("]") && t.indexOf(\':\') != -1) {', '        if (false) {'),
    ('a failed destination becomes the default route', CONV, '''                    if (ia == null) {
                        // never a null destination from a failed parse: RouteInfo reads null as the default route
                        AdapterLog.w(TAG, "parseRoute(" + s + ") dropped: destination is not a numeric address");
                        return null;
                    }
                    dest = new android.net.IpPrefix(ia, prefix);''', '''                    if (ia != null) {
                        dest = new android.net.IpPrefix(ia, prefix);
                    }'''),
    ('a failed gateway becomes directly connected', CONV, '''                if (gw == null) {
                    // nor a null gateway: that would make the route directly connected
                    AdapterLog.w(TAG, "parseRoute(" + s + ") dropped: gateway is not a numeric address");
                    return null;
                }''', ''),
    ('a route on another interface reaches addRoute unguarded', CONV, ROUTE_BLOCK, '                lp.addRoute(ri);'),
    ('the interface pre-check removed (the exception path only)', CONV, '                if (ri.getInterface() != null && !ri.getInterface().equals(linkIface)) {',
     '                if (false) {'),
    # round 2 (Codex #260 r2)
    ("OH's omitted destination (/0) dropped", CONV, '                if (host.isEmpty() && prefix == 0) {', '                if (false) {'),
    ('the route fallback is the raw link name', CONV, '                RouteInfo ri = parseRoute(r, linkIface);', '                RouteInfo ri = parseRoute(r, iface);'),
    ('named scopes rejected', CONV, PARSE, '            if (t.matches(".*%[^0-9].*")) {\n                return null;\n            }\n' + PARSE),
]
# the check each mutant must fail (its name in the FAIL line)
EXPECT = {
    'CD1_no_linklocal_filter': 'IPv6 link-local and IPv4 DNS: expected [8.8.8.8, 1.1.1.1], got [fe80:',
    'CD2_drops_all_ipv6': 'IPv6 link-local and global IPv6 DNS: expected [2001:4860:4860:0:0:0:0:8888], got []',
    'CD3_drops_sole_linklocal_to_empty': 'IPv6 link-local DNS only: expected [fe80:',
    'CD4_filters_link_addresses_too': 'FAIL link-local link address with mixed DNS: [192.168.1.5/24]',
    'CD5_reorders_non_linklocal_dns': 'IPv6 link-local and IPv4 DNS: expected [8.8.8.8, 1.1.1.1], got [1.1.1.1, 8.8.8.8]',
    'CD6_breaks_scoped_ipv6_parse': 'IPv6 link-local DNS only: expected [fe80:',
    'CD7_anylocal_triggers_drop': 'unspecified IPv4 cannot replace scoped DNS: expected [fe80:',
    'CD8_drops_ipv4_linklocal': 'IPv4 link-local DNS and IPv4 DNS: expected [169.254.1.1, 8.8.8.8], got [8.8.8.8]',
    'returns null for a DNS-only link': 'IPv6 link-local and IPv4 DNS: toLinkProperties returned null',
    'reverses the IPv6 link-local DNS filter': 'IPv4-only DNS: expected [192.168.1.1, 8.8.4.4], got []',
    'back to getByName (a DNS lookup)': '(the WGame value, from the fixtures): a DNS lookup happened',
    'the IllegalArgumentException escapes': 'parseInetAddress(*) threw',
    'no trim': 'numeric IPv4 with spaces: got null',
    'whitespace resolved as the empty name (loopback)': 'whitespace only',
    'every address skipped': 'numeric IPv6: got null',
    'a non-numeric value not warned': 'is warned once',
    'the DNS loop keeps a null server': 'a null DNS server reached addDnsServer',
    'a non-numeric value resolved as a fallback': '(the WGame value, from the fixtures): a DNS lookup happened',
    'scoped IPv6 dropped': 'a scoped IPv6 (numeric scope): got null',
    'embedded-IPv4 IPv6 dropped': 'an IPv4-mapped IPv6: got null',
    'IPv4 with a port accepted': 'an IPv4 address with a port: parsed to',
    'every route destination discarded': 'bracketed IPv6 route:',
    'the production InetAddresses import removed': 'variable InetAddresses',
    'IPv6 brackets not stripped': 'a bracketed IPv6 (stripped as getByName does): got null',
    'a failed destination becomes the default route': '*/0 dropped whole',
    'a failed gateway becomes directly connected': 'dropped whole (not directly connected)',
    'a route on another interface reaches addRoute unguarded': 'a route on another interface: toLinkProperties threw',
    'the interface pre-check removed (the exception path only)': 'wlan0 route dropped (logged)',
    "OH's omitted destination (/0) dropped": 'the /0 wire form (IPv4 gateway)',
    'the route fallback is the raw link name': 'unnamed link with an omitted route interface: the route kept',
    'named scopes rejected': 'a named scope (eth0 = index 2 on this device): got null',
}


def main():
    mutations_requested = '--selftest-mutations' in sys.argv
    if mutations_requested and mutanchors is None:
        print('FAIL mutation checks require tool/tests/mutanchors.py')
        return 1
    if mutations_requested and mutanchors.only():
        for name, f, before, _ in MUTATIONS:
            mutanchors.check(name, (ROOT / f).read_text(), before)
        mutanchors.done(len(MUTATIONS))
    if not javac_runs():
        print('UNTESTED: javac does not run (%s): no verdict, no mutation kills' % (jdk_bin() / 'javac'))
        return 3
    if aosp_root() is None:
        print('UNTESTED: no AOSP 17 source (AOSP_ROOT)')
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('%s: %d behaviour checks passed, %d failure(s)' % ('PASS' if not fails else 'FAIL', passed, len(fails)))
    if fails:
        return 1
    if mutations_requested:
        if set(EXPECT) != {m[0] for m in MUTATIONS}:
            print('FAIL mutation expectations do not match the mutation table')
            return 1
        survived = 0
        for name, f, a, b in MUTATIONS:
            text = (ROOT / f).read_text()
            if not mutanchors.check(name, text, a):
                print('MUTATION %s: anchor not found exactly once' % name)
                return 1
            with tempfile.TemporaryDirectory() as td:
                (Path(td) / f).parent.mkdir(parents=True)
                (Path(td) / f).write_text(text.replace(a, b))
                for fx in FIXTURES:
                    (Path(td) / fx).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / fx, Path(td) / fx)
                mf, mutant_passed = run(Path(td))
            expected = EXPECT[name]
            if name == 'the production InetAddresses import removed':
                # This existing mutant specifically checks that javac requires the production import.
                hit = [x for x in mf if x.startswith('FAIL compile:') and 'cannot find symbol' in x
                       and re.search(r'(?m)^\s*symbol:\s+variable InetAddresses\s*$', x)]
            else:
                hit = [x for x in mf if mutant_passed > 0 and x.startswith('FAIL ') and expected in x]
            survived += not hit
            print('mutant %-60s %s' % (name, ('killed by: ' + hit[0][:110]) if hit else
                                       'SURVIVED (expected %r; failed: %s)' % (EXPECT[name], (mf or ['nothing'])[0][:90])))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        return 1 if survived else 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
