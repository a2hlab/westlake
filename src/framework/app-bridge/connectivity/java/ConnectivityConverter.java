/*
 * ConnectivityConverter — Android <-> OpenHarmony network type conversion.
 *
 * Pure Java, no native dependency: the JNI layer hands over flattened
 * primitive arrays (int[] of OH NetCap / NetBearType values, String fields of
 * NetLinkInfo) and this class rebuilds the Android Parcelables from them.
 * Keeping the conversion native-free makes the mapping tables verifiable
 * without a device.
 *
 * THE CENTRAL RULE OF THIS FILE (design doc §5.3, risk R1):
 *   OH NetCap / NetBearType values coincide with Android's for MOST entries,
 *   but NOT all:
 *       OH NET_CAPABILITY_IA   = 3   vs Android NET_CAPABILITY_IA   = 7
 *       OH NET_CAPABILITY_XCAP = 4   vs Android NET_CAPABILITY_XCAP = 9
 *       OH NET_CAPABILITY_BIP  = 5   -- no Android equivalent
 *       OH 18 = INTERNAL_DEFAULT     vs Android 18 = NET_CAPABILITY_NOT_ROAMING
 *       OH 25 = INTERNAL_CHANNEL, 31 = CHECKING_CONNECTIVITY -- OH only
 *   A bit-for-bit copy would therefore silently mistranslate.  Every value
 *   goes through an explicit table below; unknown values are DROPPED and
 *   logged, never passed through.
 *
 * See doc/design/sub-service/ConnectivityManager_Adapter_design.html §5.3/§5.4.
 */
package adapter.connectivity;

import android.net.InetAddresses;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkInfo;
import android.net.RouteInfo;
import adapter.core.AdapterLog;

import java.net.Inet6Address;
import java.net.InetAddress;
import java.util.ArrayList;

public final class ConnectivityConverter {

    private static final String TAG = "OH_ConnAdapter";

    private ConnectivityConverter() {}

    // ------------------------------------------------------------------
    // OH NetBearType (net_all_capabilities.h:55-62)
    // ------------------------------------------------------------------
    public static final int OH_BEARER_CELLULAR   = 0;
    public static final int OH_BEARER_WIFI       = 1;
    public static final int OH_BEARER_BLUETOOTH  = 2;
    public static final int OH_BEARER_ETHERNET   = 3;
    public static final int OH_BEARER_VPN        = 4;
    public static final int OH_BEARER_WIFI_AWARE = 5;

    // ------------------------------------------------------------------
    // OH NetCap (net_all_capabilities.h:26-47)
    // ------------------------------------------------------------------
    public static final int OH_CAP_MMS                   = 0;
    public static final int OH_CAP_SUPL                  = 1;
    public static final int OH_CAP_DUN                   = 2;
    public static final int OH_CAP_IA                    = 3;
    public static final int OH_CAP_XCAP                  = 4;
    public static final int OH_CAP_BIP                   = 5;
    public static final int OH_CAP_NOT_METERED           = 11;
    public static final int OH_CAP_INTERNET              = 12;
    public static final int OH_CAP_NOT_VPN               = 15;
    public static final int OH_CAP_VALIDATED             = 16;
    public static final int OH_CAP_PORTAL                = 17;
    public static final int OH_CAP_INTERNAL_DEFAULT      = 18;
    public static final int OH_CAP_INTERNAL_CHANNEL      = 25;
    public static final int OH_CAP_CHECKING_CONNECTIVITY = 31;

    // ------------------------------------------------------------------
    // Bearer / transport (values coincide, but still routed through the
    // table so a future OH renumbering cannot silently break us).
    // ------------------------------------------------------------------

    /** OH NetBearType -> Android TRANSPORT_*; -1 when unmapped. */
    public static int ohBearerToTransport(int ohBearer) {
        switch (ohBearer) {
            case OH_BEARER_CELLULAR:   return NetworkCapabilities.TRANSPORT_CELLULAR;
            case OH_BEARER_WIFI:       return NetworkCapabilities.TRANSPORT_WIFI;
            case OH_BEARER_BLUETOOTH:  return NetworkCapabilities.TRANSPORT_BLUETOOTH;
            case OH_BEARER_ETHERNET:   return NetworkCapabilities.TRANSPORT_ETHERNET;
            case OH_BEARER_VPN:        return NetworkCapabilities.TRANSPORT_VPN;
            case OH_BEARER_WIFI_AWARE: return NetworkCapabilities.TRANSPORT_WIFI_AWARE;
            default:
                AdapterLog.w(TAG, "ohBearerToTransport: unmapped OH bearer " + ohBearer + " (dropped)");
                return -1;
        }
    }

    /** Android TRANSPORT_* -> OH NetBearType; -1 when unmapped. */
    public static int transportToOhBearer(int transport) {
        switch (transport) {
            case NetworkCapabilities.TRANSPORT_CELLULAR:   return OH_BEARER_CELLULAR;
            case NetworkCapabilities.TRANSPORT_WIFI:       return OH_BEARER_WIFI;
            case NetworkCapabilities.TRANSPORT_BLUETOOTH:  return OH_BEARER_BLUETOOTH;
            case NetworkCapabilities.TRANSPORT_ETHERNET:   return OH_BEARER_ETHERNET;
            case NetworkCapabilities.TRANSPORT_VPN:        return OH_BEARER_VPN;
            case NetworkCapabilities.TRANSPORT_WIFI_AWARE: return OH_BEARER_WIFI_AWARE;
            default:
                AdapterLog.w(TAG, "transportToOhBearer: unmapped transport " + transport + " (dropped)");
                return -1;
        }
    }

    // ------------------------------------------------------------------
    // Capability.  The dangerous table -- see the file header.
    // ------------------------------------------------------------------

    /** OH NetCap -> Android NET_CAPABILITY_*; -1 when OH-only / unmapped. */
    public static int ohCapToAndroid(int ohCap) {
        switch (ohCap) {
            case OH_CAP_MMS:         return NetworkCapabilities.NET_CAPABILITY_MMS;          // 0 == 0
            case OH_CAP_SUPL:        return NetworkCapabilities.NET_CAPABILITY_SUPL;         // 1 == 1
            case OH_CAP_DUN:         return NetworkCapabilities.NET_CAPABILITY_DUN;          // 2 == 2
            case OH_CAP_IA:          return NetworkCapabilities.NET_CAPABILITY_IA;           // 3 -> 7
            case OH_CAP_XCAP:        return NetworkCapabilities.NET_CAPABILITY_XCAP;         // 4 -> 9
            case OH_CAP_NOT_METERED: return NetworkCapabilities.NET_CAPABILITY_NOT_METERED;  // 11 == 11
            case OH_CAP_INTERNET:    return NetworkCapabilities.NET_CAPABILITY_INTERNET;     // 12 == 12
            case OH_CAP_NOT_VPN:     return NetworkCapabilities.NET_CAPABILITY_NOT_VPN;      // 15 == 15
            case OH_CAP_VALIDATED:   return NetworkCapabilities.NET_CAPABILITY_VALIDATED;    // 16 == 16
            case OH_CAP_PORTAL:      return NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL; // 17 == 17
            // OH-only: BIP(5), INTERNAL_DEFAULT(18), INTERNAL_CHANNEL(25),
            // CHECKING_CONNECTIVITY(31).  NOTE 18 must NOT become
            // NET_CAPABILITY_NOT_ROAMING -- same number, different meaning.
            default:
                return -1;
        }
    }

    /** Android NET_CAPABILITY_* -> OH NetCap; -1 when OH has no equivalent. */
    public static int androidCapToOh(int cap) {
        switch (cap) {
            case NetworkCapabilities.NET_CAPABILITY_MMS:            return OH_CAP_MMS;
            case NetworkCapabilities.NET_CAPABILITY_SUPL:           return OH_CAP_SUPL;
            case NetworkCapabilities.NET_CAPABILITY_DUN:            return OH_CAP_DUN;
            case NetworkCapabilities.NET_CAPABILITY_IA:             return OH_CAP_IA;
            case NetworkCapabilities.NET_CAPABILITY_XCAP:           return OH_CAP_XCAP;
            case NetworkCapabilities.NET_CAPABILITY_NOT_METERED:    return OH_CAP_NOT_METERED;
            case NetworkCapabilities.NET_CAPABILITY_INTERNET:       return OH_CAP_INTERNET;
            case NetworkCapabilities.NET_CAPABILITY_NOT_VPN:        return OH_CAP_NOT_VPN;
            case NetworkCapabilities.NET_CAPABILITY_VALIDATED:      return OH_CAP_VALIDATED;
            case NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL: return OH_CAP_PORTAL;
            // NOT_RESTRICTED(13) / TRUSTED(14) / NOT_ROAMING(18) / FOREGROUND(19)
            // / NOT_CONGESTED(20) / NOT_SUSPENDED(21): no OH equivalent.  Dropping
            // them from a NetSpecifier only widens the request, which is the safe
            // direction (OH returns a network that may have more properties than
            // asked, and the App re-checks via onCapabilitiesChanged).
            default:
                return -1;
        }
    }

    // ------------------------------------------------------------------
    // NetworkCapabilities <- OH NetAllCapabilities (flattened by JNI)
    // ------------------------------------------------------------------

    /**
     * @param ohBearers OH NetBearType values (NetAllCapabilities.bearerTypes_)
     * @param ohCaps    OH NetCap values      (NetAllCapabilities.netCaps_)
     * @param upKbps    linkUpBandwidthKbps_
     * @param downKbps  linkDownBandwidthKbps_
     */
    public static NetworkCapabilities toNetworkCapabilities(int[] ohBearers, int[] ohCaps,
                                                            int upKbps, int downKbps) {
        // OH does not expose whether a network is kept alive only by background requests.
        return toNetworkCapabilities(ohBearers, ohCaps, upKbps, downKbps, false);
    }

    static NetworkCapabilities toNetworkCapabilities(int[] ohBearers, int[] ohCaps,
                                                       int upKbps, int downKbps,
                                                       boolean backgroundNetwork) {
        NetworkCapabilities nc = new NetworkCapabilities();
        // Keep the default ctor's NOT_RESTRICTED/TRUSTED/NOT_VPN seed and add the
        // remaining "no such restriction" bits below.  OH has no concept of
        // restricted/roaming/congested/suspended for a normal usable network, so
        // in Android terms such a network IS not-restricted/trusted/not-roaming/
        // not-congested/not-suspended.  These NOT_* bits are exactly what a
        // default NetworkRequest requires; a synthesized network missing them can
        // never satisfy registerNetworkCallback (canBeSatisfiedBy -> false), which
        // left Apps (Toutiao) seeing "network unavailable" even though OH had a
        // validated internet network.  So do NOT strip them (former
        // clearDefaultCapabilities call removed).

        boolean hasMappedTransport = false;
        boolean hasVpn = false;
        boolean hasCellular = false;
        boolean hasWifiOrEthernet = false;
        if (ohBearers != null) {
            for (int b : ohBearers) {
                int t = ohBearerToTransport(b);
                if (t >= 0) {
                    nc.addTransportType(t);
                    hasMappedTransport = true;
                    hasVpn |= t == NetworkCapabilities.TRANSPORT_VPN;
                }
                hasCellular |= b == OH_BEARER_CELLULAR;
                hasWifiOrEthernet |= b == OH_BEARER_WIFI || b == OH_BEARER_ETHERNET;
            }
        }
        if (ohCaps != null) {
            for (int c : ohCaps) {
                int a = ohCapToAndroid(c);
                if (a >= 0) {
                    nc.addCapability(a);
                } else {
                    AdapterLog.d(TAG, "toNetworkCapabilities: OH-only cap " + c + " dropped");
                }
            }
        }
        // Imply the "no such restriction" bits a normal OH network satisfies but
        // does not explicitly advertise (see the note at the top of this method).
        final int[] impliedDefaults = {
            NetworkCapabilities.NET_CAPABILITY_NOT_RESTRICTED,
            NetworkCapabilities.NET_CAPABILITY_TRUSTED,
            NetworkCapabilities.NET_CAPABILITY_NOT_VPN,
            NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING,
            NetworkCapabilities.NET_CAPABILITY_NOT_CONGESTED,
            NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED,
            // OH has no VCN (Virtual Carrier Network) concept; a normal OH network
            // is not VCN-managed.  A default NetworkRequest on Android 12+ requires
            // this bit, so omitting it makes canBeSatisfiedBy() fail (Toutiao saw
            // "network unavailable" with only this bit missing, 2026-08-14).
            NetworkCapabilities.NET_CAPABILITY_NOT_VCN_MANAGED,
        };
        for (int c : impliedDefaults) {
            try { nc.addCapability(c); } catch (IllegalArgumentException ignored) { }
        }
        if (hasMappedTransport && (!backgroundNetwork || hasVpn)) {
            nc.addCapability(NetworkCapabilities.NET_CAPABILITY_FOREGROUND);
        }
        // OH does not report NOT_METERED for Wi-Fi/Ethernet.  Match AOSP's
        // ordinary-link default while never widening cellular or mixed links.
        if (hasWifiOrEthernet && !hasCellular) {
            nc.addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
        }
        if (upKbps > 0) {
            nc.setLinkUpstreamBandwidthKbps(upKbps);
        }
        if (downKbps > 0) {
            nc.setLinkDownstreamBandwidthKbps(downKbps);
        }
        // OH exposes no signal strength; AOSP defines an explicit "unknown"
        // value for exactly this case -- using it is correct, not a placeholder.
        nc.setSignalStrength(NetworkCapabilities.SIGNAL_STRENGTH_UNSPECIFIED);
        return nc;
    }

    /**
     * new NetworkCapabilities() seeds NOT_RESTRICTED/TRUSTED/NOT_VPN and friends.
     * We must report OH's真实 set, so strip whatever the ctor added first.
     * removeCapability() throws for the non-removable NOT_VPN, hence the guard.
     */
    private static void clearDefaultCapabilities(NetworkCapabilities nc) {
        final int[] defaults = {
            NetworkCapabilities.NET_CAPABILITY_NOT_RESTRICTED,
            NetworkCapabilities.NET_CAPABILITY_TRUSTED,
            NetworkCapabilities.NET_CAPABILITY_NOT_VPN,
            NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING,
            NetworkCapabilities.NET_CAPABILITY_NOT_CONGESTED,
            NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED,
        };
        for (int c : defaults) {
            try {
                nc.removeCapability(c);
            } catch (IllegalArgumentException ignored) {
                // Non-removable in this AOSP version -- leaving it set is the
                // AOSP-consistent behaviour, so this is not an error.
            }
        }
    }

    /** Android NetworkCapabilities -> OH NetCap int[] for a NetSpecifier. */
    public static int[] toOhCaps(NetworkCapabilities nc) {
        if (nc == null) {
            return new int[0];
        }
        int[] tmp = new int[32];
        int n = 0;
        for (int cap : nc.getCapabilities()) {
            int oh = androidCapToOh(cap);
            if (oh >= 0) {
                tmp[n++] = oh;
            }
        }
        int[] out = new int[n];
        System.arraycopy(tmp, 0, out, 0, n);
        return out;
    }

    /** Android NetworkCapabilities -> OH NetBearType int[] for a NetSpecifier. */
    public static int[] toOhBearers(NetworkCapabilities nc) {
        if (nc == null) {
            return new int[0];
        }
        int[] transports = nc.getTransportTypes();
        int[] tmp = new int[transports.length];
        int n = 0;
        for (int t : transports) {
            int oh = transportToOhBearer(t);
            if (oh >= 0) {
                tmp[n++] = oh;
            }
        }
        int[] out = new int[n];
        System.arraycopy(tmp, 0, out, 0, n);
        return out;
    }

    // ------------------------------------------------------------------
    // LinkProperties <- OH NetLinkInfo (flattened by JNI)
    // ------------------------------------------------------------------

    /**
     * @param addrs    "address/prefixlen" strings from NetLinkInfo.netAddrList_
     * @param dnses    bare address strings from NetLinkInfo.dnsList_
     * @param routes   "destination/prefixlen,gateway,iface" from routeList_
     */
    public static LinkProperties toLinkProperties(String iface, String domains,
                                                  String[] addrs, String[] dnses,
                                                  String[] routes, int mtu,
                                                  String tcpBufferSizes) {
        LinkProperties lp = new LinkProperties();
        if (iface != null && !iface.isEmpty()) {
            lp.setInterfaceName(iface);
        }
        if (domains != null && !domains.isEmpty()) {
            lp.setDomains(domains);
        }
        if (addrs != null) {
            for (String a : addrs) {
                LinkAddress la = parseLinkAddress(a);
                if (la != null) {
                    lp.addLinkAddress(la);
                }
            }
        }
        if (dnses != null) {
            ArrayList<InetAddress> parsedDnses = new ArrayList<>(dnses.length);
            boolean hasUsableAlternativeDns = false;
            for (String d : dnses) {
                InetAddress ia = parseInetAddress(d);
                if (ia != null) {
                    parsedDnses.add(ia);
                    hasUsableAlternativeDns |= !isIpv6LinkLocal(ia) && !ia.isAnyLocalAddress();
                }
            }
            for (InetAddress ia : parsedDnses) {
                // Cronet reads raw bytes and loses the IPv6 scope. Keep scoped resolvers
                // available to other callers when there is no non-link-local alternative.
                if (hasUsableAlternativeDns && isIpv6LinkLocal(ia)) {
                    continue;
                }
                lp.addDnsServer(ia);
            }
        }
        if (routes != null) {
            // LinkProperties.addRoute throws IllegalArgumentException for a route whose interface is set and differs
            // from the link's (AOSP 17 LinkProperties.java:700-703); this runs on the app's thread, so such a route
            // is dropped here, and the call is guarded too.
            String linkIface = (iface != null && !iface.isEmpty()) ? iface : null;
            for (String r : routes) {
                RouteInfo ri = parseRoute(r, linkIface);
                if (ri == null) {
                    continue;
                }
                if (ri.getInterface() != null && !ri.getInterface().equals(linkIface)) {
                    AdapterLog.w(TAG, "route " + r + " dropped: interface " + ri.getInterface()
                            + " is not the link's (" + linkIface + ")");
                    continue;
                }
                try {
                    lp.addRoute(ri);
                } catch (IllegalArgumentException e) {
                    AdapterLog.w(TAG, "route " + r + " dropped: " + e);
                }
            }
        }
        if (mtu > 0) {
            lp.setMtu(mtu);
        }
        if (tcpBufferSizes != null && !tcpBufferSizes.isEmpty()) {
            lp.setTcpBufferSizes(tcpBufferSizes);
        }
        return lp;
    }

    private static boolean isIpv6LinkLocal(InetAddress address) {
        return address instanceof Inet6Address && address.isLinkLocalAddress();
    }

    /** "192.168.1.5/24" -> LinkAddress; null on parse failure. */
    private static LinkAddress parseLinkAddress(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        try {
            int slash = s.indexOf('/');
            String host = (slash > 0) ? s.substring(0, slash) : s;
            int prefix = (slash > 0) ? Integer.parseInt(s.substring(slash + 1)) : 0;
            InetAddress ia = parseInetAddress(host);
            if (ia == null) {
                return null;
            }
            if (prefix <= 0) {
                prefix = (ia.getAddress().length == 4) ? 32 : 128;
            }
            return new LinkAddress(ia, prefix);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "parseLinkAddress(" + s + ") failed: " + t);
            return null;
        }
    }

    /**
     * Numeric-literal only.  InetAddress.getByName() would attempt DNS for a
     * non-literal, and this can run on the OH IPC callback thread -- a blocking
     * resolve there is exactly the kind of stall the design doc §6.3 forbids --
     * or on the app's main thread (getLinkProperties), where StrictMode turns the
     * lookup into NetworkOnMainThreadException (T104: OH's DNS list carried "*").
     * InetAddresses.parseNumericAddress parses with AI_NUMERICHOST and never
     * resolves; anything else is skipped (null), as a failed parse was before.
     */
    private static InetAddress parseInetAddress(String s) {
        if (s == null) {
            return null;
        }
        String t = s.trim();
        // as libcore's getByName (InetAddressUtils.parseNumericAddressNoThrowStripOptionalBrackets): an IPv6
        // literal (only) may come in square brackets, e.g. "[fe80::1%2]"
        if (t.startsWith("[") && t.endsWith("]") && t.indexOf(':') != -1) {
            t = t.substring(1, t.length() - 1);
        }
        if (t.isEmpty()) {
            return null;
        }
        try {
            return InetAddresses.parseNumericAddress(t);
        } catch (IllegalArgumentException e) {
            AdapterLog.w(TAG, "parseInetAddress(" + s + ") skipped: not a numeric address");
            return null;
        }
    }

    /** "dest/prefix,gateway,iface" -> RouteInfo; null on parse failure. */
    private static RouteInfo parseRoute(String s, String fallbackIface) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        try {
            String[] parts = s.split(",", -1);
            String destStr = parts.length > 0 ? parts[0] : "";
            String gwStr   = parts.length > 1 ? parts[1] : "";
            String ifStr   = parts.length > 2 && !parts[2].isEmpty() ? parts[2] : fallbackIface;

            android.net.IpPrefix dest = null;
            if (!destStr.isEmpty()) {
                int slash = destStr.indexOf('/');
                String host = (slash >= 0) ? destStr.substring(0, slash) : destStr;
                int prefix = (slash >= 0) ? Integer.parseInt(destStr.substring(slash + 1)) : 0;
                if (host.isEmpty() && prefix == 0) {
                    // "/0": OH's unicast route with prefix length 0 and its destination omitted, a default route
                    // (route.cpp:194), as the JNI writes it (address_ + "/" + prefixlen_).  A null destination is
                    // exactly that to RouteInfo: the default route of the gateway's family.
                } else {
                    InetAddress ia = parseInetAddress(host);
                    if (ia == null) {
                        // never a null destination from a failed parse: RouteInfo reads null as the default route
                        AdapterLog.w(TAG, "parseRoute(" + s + ") dropped: destination is not a numeric address");
                        return null;
                    }
                    dest = new android.net.IpPrefix(ia, prefix);
                }
            }
            InetAddress gw = null;
            if (!gwStr.isEmpty()) {
                gw = parseInetAddress(gwStr);
                if (gw == null) {
                    // nor a null gateway: that would make the route directly connected
                    AdapterLog.w(TAG, "parseRoute(" + s + ") dropped: gateway is not a numeric address");
                    return null;
                }
            }
            if (dest == null && gw == null) {
                return null;
            }
            return new RouteInfo(dest, gw, ifStr);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "parseRoute(" + s + ") failed: " + t);
            return null;
        }
    }

    // ------------------------------------------------------------------
    // NetworkInfo (legacy) -- synthesised, OH has no equivalent structure.
    // Rules are documented in design doc §5.4; they were calibrated against
    // the device (P1.7).  Anything OH cannot tell us stays at the AOSP
    // "unknown" value rather than being invented.
    // ------------------------------------------------------------------

    /** OH NetBearType -> ConnectivityManager.TYPE_*; TYPE_NONE when unknown. */
    public static int ohBearerToLegacyType(int ohBearer) {
        switch (ohBearer) {
            case OH_BEARER_CELLULAR:  return 0;   // TYPE_MOBILE
            case OH_BEARER_WIFI:      return 1;   // TYPE_WIFI
            case OH_BEARER_BLUETOOTH: return 7;   // TYPE_BLUETOOTH
            case OH_BEARER_ETHERNET:  return 9;   // TYPE_ETHERNET
            case OH_BEARER_VPN:       return 17;  // TYPE_VPN
            // WIFI_AWARE has no legacy TYPE_* in AOSP.
            default:                  return -1;  // TYPE_NONE
        }
    }

    /** ConnectivityManager.TYPE_* -> OH NetBearType; -1 when unmapped. */
    public static int legacyTypeToOhBearer(int type) {
        switch (type) {
            case 0:  return OH_BEARER_CELLULAR;
            case 1:  return OH_BEARER_WIFI;
            case 7:  return OH_BEARER_BLUETOOTH;
            case 9:  return OH_BEARER_ETHERNET;
            case 17: return OH_BEARER_VPN;
            default: return -1;
        }
    }

    /** Human-readable legacy type name, matching AOSP's getNetworkTypeName(). */
    public static String legacyTypeName(int type) {
        switch (type) {
            case 0:  return "MOBILE";
            case 1:  return "WIFI";
            case 2:  return "MOBILE_MMS";
            case 3:  return "MOBILE_SUPL";
            case 4:  return "MOBILE_DUN";
            case 5:  return "MOBILE_HIPRI";
            case 6:  return "WIMAX";
            case 7:  return "BLUETOOTH";
            case 8:  return "DUMMY";
            case 9:  return "ETHERNET";
            case 10: return "MOBILE_FOTA";
            case 11: return "MOBILE_IMS";
            case 12: return "MOBILE_CBS";
            case 13: return "WIFI_P2P";
            case 14: return "MOBILE_IA";
            case 15: return "MOBILE_EMERGENCY";
            case 16: return "PROXY";
            case 17: return "VPN";
            default: return "NONE";
        }
    }

    /**
     * Synthesise a legacy NetworkInfo from what OH can tell us.
     *
     * connected==true requires OH to report NET_CAPABILITY_VALIDATED: that is
     * the closest OH analogue of "this network can actually reach the
     * internet", which is what AOSP's CONNECTED state promises.  A network
     * that exists but is not validated maps to CONNECTING, so an App polling
     * getActiveNetworkInfo().isConnected() does not get a false positive on a
     * captive-portal / no-internet Wi-Fi.
     */
    public static NetworkInfo toNetworkInfo(int[] ohBearers, int[] ohCaps, boolean hasNetwork) {
        int legacyType = -1;
        if (ohBearers != null && ohBearers.length > 0) {
            legacyType = ohBearerToLegacyType(ohBearers[0]);
        }
        boolean validated = false;
        if (ohCaps != null) {
            for (int c : ohCaps) {
                if (c == OH_CAP_VALIDATED) {
                    validated = true;
                    break;
                }
            }
        }
        // subtype 0: OH has no per-bearer subtype concept (Android uses it for
        // TelephonyManager.NETWORK_TYPE_*).  0 == NETWORK_TYPE_UNKNOWN.
        NetworkInfo ni = new NetworkInfo(legacyType, 0,
                legacyTypeName(legacyType), "");
        if (!hasNetwork || legacyType < 0) {
            ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED, null, null);
        } else if (validated) {
            ni.setDetailedState(NetworkInfo.DetailedState.CONNECTED, null, null);
        } else {
            ni.setDetailedState(NetworkInfo.DetailedState.CONNECTING, null, null);
        }
        ni.setIsAvailable(hasNetwork);
        return ni;
    }

    /** PackageManager feature names LegacyTypeTracker.loadSupportedTypes and deviceSupportsEthernet ask for. */
    public static final String FEATURE_WIFI = "android.hardware.wifi";
    public static final String FEATURE_WIFI_DIRECT = "android.hardware.wifi.direct";
    /** FEATURE_TELEPHONY_DATA: what TelephonyManager.isDataCapable asks for. */
    public static final String FEATURE_TELEPHONY_DATA = "android.hardware.telephony.data";
    public static final String FEATURE_BLUETOOTH = "android.hardware.bluetooth";
    public static final String FEATURE_WATCH = "android.hardware.type.watch";
    public static final String FEATURE_ETHERNET = "android.hardware.ethernet";
    public static final String FEATURE_USB_HOST = "android.hardware.usb.host";

    /** A system-feature answer: TRUE / FALSE, or null when it cannot be read. */
    public interface FeatureSource {
        Boolean has(String feature);
    }

    /**
     * Follows AOSP 17 LegacyTypeTracker.loadSupportedTypes (ConnectivityService.java:1298-1334)
     * with the features the app itself sees (PackageManagerAdapter):
     *   TYPE_WIFI             FEATURE_WIFI
     *   TYPE_WIFI_P2P         FEATURE_WIFI_DIRECT
     *   TYPE_MOBILE and MMS / SUPL / DUN / HIPRI / FOTA / IMS / CBS / IA / EMERGENCY
     *                         TelephonyManager.isDataCapable -> FEATURE_TELEPHONY_DATA (as a device
     *                         that declares its telephony features; the legacy
     *                         config_mobile_data_capable fallback is not followed)
     *   TYPE_BLUETOOTH        FEATURE_BLUETOOTH
     *   TYPE_PROXY            FEATURE_WATCH
     *   TYPE_ETHERNET         deviceSupportsEthernet (:2576-2580): FEATURE_ETHERNET or FEATURE_USB_HOST
     *   TYPE_VPN              always
     * A feature that cannot be read counts as absent, so an unknown device is not taken for a phone.
     * Every other type (WIMAX, DUMMY, ...) is unsupported (R-ADP-078).
     */
    public static boolean isLegacyTypeSupported(int type, FeatureSource features) {
        switch (type) {
            case 1:  return has(features, FEATURE_WIFI);
            case 13: return has(features, FEATURE_WIFI_DIRECT);
            case 0: case 2: case 3: case 4: case 5: case 10: case 11: case 12: case 14: case 15:
                     return has(features, FEATURE_TELEPHONY_DATA);
            case 7:  return has(features, FEATURE_BLUETOOTH);
            case 16: return has(features, FEATURE_WATCH);
            case 9:  return has(features, FEATURE_ETHERNET) || has(features, FEATURE_USB_HOST);
            case 17: return true;
            default: return false;
        }
    }

    private static boolean has(FeatureSource features, String feature) {
        Boolean b = features == null ? null : features.has(feature);
        return b != null && b.booleanValue();
    }

    /**
     * AOSP 17 ConnectivityService.makeFakeNetworkInfo (:2936-2949): the answer for a supported
     * legacy type with no network of that type -- available, DISCONNECTED (BLOCKED only under
     * a background-data restriction, which this device does not have).  Never a connection.
     */
    public static NetworkInfo toFakeNetworkInfo(int type) {
        NetworkInfo ni = new NetworkInfo(type, 0, legacyTypeName(type), "");
        ni.setIsAvailable(true);
        ni.setDetailedState(NetworkInfo.DetailedState.DISCONNECTED, null, null);
        return ni;
    }

    /** Convenience: OH netId -> android.net.Network. */
    public static Network toNetwork(int netId) {
        return (netId >= 0) ? new Network(netId) : null;
    }
}
