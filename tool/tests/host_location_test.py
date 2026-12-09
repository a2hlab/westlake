#!/usr/bin/env python3
"""Host test of the location service (adapter.location.LocationLogic, LocationManagerAdapter), S2 Phase A, R-ADP-053.

LocationLogic has no Android types: its platform side is the Host interface, replaced here by a fake (caller uid,
granted permissions, package -> uid table, the MOCK_LOCATION op mode, a log).  The checks are AOSP 17
LocationManagerService answers for an app caller on a device with location OFF -- "passive", "network", "fused" and
"gps" exist and are disabled, network / fused / gps unbound (no properties) -- no GNSS HAL and no geocoder (per-method
table: evidence/fix-system-services-batch/s2-location/LOCATION-AOSP17.md): caller identity ("invalid package"), the
coarse / fine / bypass permission texts and their order before the provider lookup (LOCATION_BYPASS counting for
getLastLocation too), validateLocationRequest's and validateLastLocationRequest's checks in AOSP's order, the
PendingIntent system-API refusal by target SDK, providers / criteria / best provider in LMS order and priority, known
and unknown provider properties, registrations per (callback, provider) as each LocationProviderManager keeps one
(registering on a second provider keeps the first; unregister removes every provider's), registration tokens (a
replaced or removed registration gets no queued delivery), flush of registered and unregistered callbacks per
provider, the low-power LOCATION_HARDWARE check by target SDK, injectLocation's completeness check, geofences (FINE before identity)
kept but inactive, geocoding, handleIncomingUser on the per-user settings, the throwing MOCK_LOCATION op (errored /
ignored / allowed), sendExtraCommand, the ADAS allowlist permission, and each Phase A limit logged once ([PARTIAL]).

Source audit of LocationManagerAdapter (it needs the real framework, so the jar build compiles it): all 62 AOSP 17
ILocationManager methods are overridden; the bodies deliver what LocationManagerService delivers (provider disabled at
registration, onLocation(null), onFlushComplete, onError(null), the PendingIntent extras), each through post() -- one
dedicated single-thread executor, never inside the binder call -- and only while the registration token is current or
the request is not cancelled; a RuntimeException from a callback is logged and swallowed (oneway); no callback is
invoked outside post(); they give AOSP's constant answers without GNSS
and call the generated @EnforcePermission helpers first; OHServiceManager routes "location".

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_location_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/location/java/LocationLogic.java'
ADAPTER = 'src/framework/app-bridge/location/java/LocationManagerAdapter.java'
IU = 'src/framework/app-bridge/core/java/IncomingUser.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_location_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.location;

import java.util.*;

public class LocationHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    static class Fake implements LocationLogic.Host {
        int uid = 10123;
        String mock = "errored";
        Set<String> perms = new HashSet<>();
        Map<String, Integer> pkgs = new HashMap<>();
        List<String> log = new ArrayList<>();
        Fake() { pkgs.put("com.example.app", 10123); pkgs.put("com.other", 10200); }
        public int callingUid() { return uid; }
        public int userId() { return 0; }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public void enforcePermission(String p, String m) {
            if (!perms.contains(p)) throw new SecurityException((m != null ? m + ": " : "") + "Neither user " + uid + " nor current process has " + p + ".");
        }
        public int packageUid(String p) { Integer u = pkgs.get(p); return u == null ? -1 : u; }
        public boolean noteMockLocation(String p) {
            if (mock.equals("errored")) throw new SecurityException(p + " from uid " + uid + " not allowed to perform MOCK_LOCATION");
            return mock.equals("allowed");
        }
        int target = 34;
        public int targetSdkVersion() { return target; }
        public void logPartial(String m) { log.add(m); }
        int count(String s) { int c = 0; for (String l : log) if (l.contains(s)) c++; return c; }
    }

    static final String P = "com.example.app";
    static final String COARSE_TXT = "SecurityException: uid 10123 does not have android.permission.ACCESS_COARSE_LOCATION or android.permission.ACCESS_FINE_LOCATION.";

    public static void main(String[] a) {
        Fake h = new Fake();
        LocationLogic l = new LocationLogic(h);
        // identity and permissions
        eq(thrown(() -> l.checkPackage("com.other")), "SecurityException: invalid package \"com.other\" for uid 10123", "another app's package: invalid package");
        eq(thrown(() -> l.getLastLocation("passive", P, false, false, false)), COARSE_TXT, "no location permission: coarse-or-fine text");
        eq(thrown(() -> l.getLastLocation("bogus", P, false, false, false)), COARSE_TXT, "no permission: thrown before the provider lookup (missing provider)");
        eq(thrown(() -> l.getCurrentLocation("bogus", P)), COARSE_TXT, "getCurrentLocation: permission before the provider (no permission)");
        eq(thrown(() -> l.registerListener("L0", "bogus", P)), COARSE_TXT, "register: permission before the provider (no permission)");
        h.perms.add(LocationLogic.LOCATION_BYPASS);
        eq(thrown(() -> l.getCurrentLocation("passive", P)), "none", "LOCATION_BYPASS stands in for the location permission (register / current)");
        eq(thrown(() -> l.getLastLocation("passive", P, false, false, false)), "none", "... and for getLastLocation (LMS:1100-1106)");
        eq(thrown(() -> l.getLastLocation("passive", P, false, false, true)), "none", "bypass holder: settings-ignored last location passes");
        h.perms.clear(); h.perms.add(LocationLogic.COARSE);
        eq(thrown(() -> l.getLastLocation("bogus", P, false, false, false)), "none", "getLastLocation for a missing provider: null, no exception");
        // validateLastLocationRequest order: hidden, adas, settings ignored (LMS:1133-1156)
        eq(thrown(() -> l.getLastLocation("gps", P, true, true, true)),
           "SecurityException: hiding from app ops requires android.permission.UPDATE_APP_OPS_STATS: Neither user 10123 nor current process has android.permission.UPDATE_APP_OPS_STATS.",
           "last location: hidden from app ops checked first");
        eq(thrown(() -> l.getLastLocation("gps", P, false, true, true)), "IllegalArgumentException: adas gnss bypass requests are only allowed on automotive devices", "last location: then adas bypass");
        eq(thrown(() -> l.getLastLocation("gps", P, false, false, true)), "SecurityException: uid10123 does not have android.permission.LOCATION_BYPASS.", "last location: then settings ignored");
        eq(thrown(() -> l.getCurrentLocation("gps", P)), "none", "getCurrentLocation(gps): exists (disabled)");
        eq(thrown(() -> l.getCurrentLocation("bogus", P)), "IllegalArgumentException: provider \"bogus\" does not exist", "getCurrentLocation(bogus): does not exist");
        eq(thrown(() -> l.registerListener("L1", "bogus", P)), "IllegalArgumentException: provider \"bogus\" does not exist", "register(bogus): does not exist");
        eq(thrown(() -> l.requestGeofence("G1", P)), "SecurityException: uid 10123 does not have android.permission.ACCESS_FINE_LOCATION.", "geofence with COARSE only: fine text");
        eq(thrown(() -> l.requestGeofence("G1", "com.other")), "SecurityException: uid 10123 does not have android.permission.ACCESS_FINE_LOCATION.", "geofence: FINE before identity (GFM:350-353)");
        // validateLocationRequest order
        eq(thrown(() -> l.validateRequest("passive", true, true, true, true, true)),
           "SecurityException: setting a work source requires android.permission.UPDATE_DEVICE_STATS: Neither user 10123 nor current process has android.permission.UPDATE_DEVICE_STATS.",
           "work source checked first");
        eq(thrown(() -> l.validateRequest("passive", false, false, true, true, true)),
           "SecurityException: hiding from app ops requires android.permission.UPDATE_APP_OPS_STATS: Neither user 10123 nor current process has android.permission.UPDATE_APP_OPS_STATS.",
           "then hidden from app ops");
        eq(thrown(() -> l.validateRequest("passive", false, false, false, true, true)), "IllegalArgumentException: adas gnss bypass requests are only allowed on automotive devices", "then adas bypass");
        eq(thrown(() -> l.validateRequest("passive", false, false, false, false, true)), "SecurityException: uid10123 does not have android.permission.LOCATION_BYPASS.", "then settings ignored");
        eq(thrown(() -> l.validateRequest("passive", false, false, false, false, false)), "none", "a plain request passes");
        // low power (LOW_POWER_EXCEPTIONS, enabled after R): LOCATION_HARDWARE after work source, before hidden (LMS:1024-1028)
        String lpTxt = "SecurityException: low power request requires android.permission.LOCATION_HARDWARE: Neither user 10123 nor current process has android.permission.LOCATION_HARDWARE.";
        eq(thrown(() -> l.validateRequest("passive", false, true, true, true, true)), lpTxt, "low power without LOCATION_HARDWARE (target 34): refused, before hidden");
        eq(thrown(() -> l.validateRequest("passive", false, true, false, false, false)), lpTxt, "low power alone (target 34): refused");
        h.target = 31;
        eq(thrown(() -> l.validateRequest("passive", false, true, false, false, false)), lpTxt, "low power (target S): refused");
        h.target = 30;
        eq(thrown(() -> l.validateRequest("passive", false, true, false, false, false)), "none", "low power (target R): silently cleared (LMS:993-998)");
        h.target = 34;
        h.perms.add(LocationLogic.LOCATION_HARDWARE);
        eq(thrown(() -> l.validateRequest("passive", false, true, false, false, false)), "none", "low power with LOCATION_HARDWARE: passes");
        h.perms.remove(LocationLogic.LOCATION_HARDWARE);
        eq(thrown(() -> l.validateRequest("passive", true, true, false, false, false)),
           "SecurityException: setting a work source requires android.permission.UPDATE_DEVICE_STATS: Neither user 10123 nor current process has android.permission.UPDATE_DEVICE_STATS.",
           "work source checked before low power");
        // PendingIntent requests may not use system APIs above R (LMS:957-966)
        String piTxt = "SecurityException: PendingIntent location requests may not use system APIs: REQ";
        eq(thrown(() -> l.checkPendingIntentRequest(true, false, false, false, "REQ")), piTxt, "PI request: low power refused (target 34)");
        eq(thrown(() -> l.checkPendingIntentRequest(false, true, false, false, "REQ")), piTxt, "PI request: hidden from app ops refused");
        eq(thrown(() -> l.checkPendingIntentRequest(false, false, true, false, "REQ")), piTxt, "PI request: settings ignored refused");
        eq(thrown(() -> l.checkPendingIntentRequest(false, false, false, true, "REQ")), piTxt, "PI request: work source refused");
        eq(thrown(() -> l.checkPendingIntentRequest(false, false, false, false, "REQ")), "none", "PI request: plain passes");
        h.target = 30;
        eq(thrown(() -> l.checkPendingIntentRequest(true, true, true, true, "REQ")), "none", "PI request: target R -> change not enabled");
        h.target = 31;
        eq(thrown(() -> l.checkPendingIntentRequest(true, false, false, false, "REQ")), piTxt, "PI request: target S -> enabled");
        h.target = 34;
        // registrations, tokens and flush
        LocationLogic.Registration r1 = l.registerListener("L1", "passive", P);
        eq(l.registeredProviders(), List.of("passive"), "listener registered on passive");
        check(l.isCurrentListener("L1", r1), "registration token current");
        eq(l.flushListener("passive", "L1"), r1, "flush of a registered listener: its registration gets onFlushComplete");
        eq(thrown(() -> l.flushListener("passive", "L2")), "IllegalArgumentException: unregistered listener cannot be flushed", "flush of an unregistered listener");
        eq(thrown(() -> l.flushListener("gps", "L1")), "IllegalArgumentException: unregistered listener cannot be flushed", "flush on another (existing) provider");
        eq(thrown(() -> l.flushListener("bogus", "L1")), "IllegalArgumentException: provider \"bogus\" does not exist", "flush on a missing provider");
        // a second provider is a second registration (one per provider manager, LPM:2064-2098): the first stays
        LocationLogic.Registration r2 = l.registerListener("L1", "gps", P);
        check(r2 != r1 && l.isCurrentListener("L1", r1) && l.isCurrentListener("L1", r2), "register on gps keeps the passive registration: both deliveries run");
        eq(l.registeredProviders(), List.of("passive", "gps"), "listener on passive and gps");
        eq(l.flushListener("gps", "L1"), r2, "flush on gps: that provider's registration completes the flush");
        eq(l.flushListener("passive", "L1"), r1, "flush on passive: still registered there");
        eq(thrown(() -> l.flushListener("network", "L1")), "IllegalArgumentException: unregistered listener cannot be flushed", "flush on a third provider: not registered there");
        // same provider again: replaces only that provider's registration
        LocationLogic.Registration r3 = l.registerListener("L1", "gps", P);
        check(!l.isCurrentListener("L1", r2) && l.isCurrentListener("L1", r3) && l.isCurrentListener("L1", r1),
              "re-registration on gps replaces gps's token only: its old queued delivery is dropped, passive's is not");
        eq(l.registeredProviders(), List.of("passive", "gps"), "still one registration per provider");
        eq(l.flushListener("gps", "L1"), r3, "flush on gps: the new registration");
        check(!l.isCurrentListener("L2", r3) && !l.isCurrentListener("L1", null), "token is per listener");
        LocationLogic.Registration o1 = l.registerListener("L2", "network", P);
        l.unregisterListener("L1");
        check(!l.isCurrentListener("L1", r1) && !l.isCurrentListener("L1", r3), "unregister: removed from every provider, no delivery after it");
        eq(thrown(() -> l.flushListener("gps", "L1")), "IllegalArgumentException: unregistered listener cannot be flushed", "flush on gps after unregister");
        eq(thrown(() -> l.flushListener("passive", "L1")), "IllegalArgumentException: unregistered listener cannot be flushed", "flush on passive after unregister");
        check(l.isCurrentListener("L2", o1), "unregister leaves another listener's registration");
        l.unregisterListener("L2");
        l.unregisterListener("L9");
        eq(l.registeredProviders(), List.of(), "unregister of an unknown listener: no-op");
        LocationLogic.Registration p1 = l.registerPendingIntent("PI1", "fused", P);
        check(l.isCurrentPendingIntent("PI1", p1), "PendingIntent token current");
        eq(l.flushPendingIntent("fused", "PI1"), p1, "flush of a registered PendingIntent");
        eq(thrown(() -> l.flushPendingIntent("fused", "PI2")), "IllegalArgumentException: unregistered pending intent cannot be flushed", "flush of an unregistered PendingIntent");
        eq(thrown(() -> l.flushPendingIntent("passive", "PI1")), "IllegalArgumentException: unregistered pending intent cannot be flushed", "flush of a PendingIntent on another provider");
        eq(thrown(() -> l.flushPendingIntent("bogus", "PI1")), "IllegalArgumentException: provider \"bogus\" does not exist", "PendingIntent flush on a missing provider");
        LocationLogic.Registration p2 = l.registerPendingIntent("PI1", "network", P);
        check(l.isCurrentPendingIntent("PI1", p1) && l.isCurrentPendingIntent("PI1", p2), "PendingIntent on a second provider: both registrations current");
        eq(l.flushPendingIntent("network", "PI1"), p2, "PendingIntent flush on network");
        eq(l.flushPendingIntent("fused", "PI1"), p1, "PendingIntent flush on fused still completes");
        LocationLogic.Registration p3 = l.registerPendingIntent("PI1", "fused", P);
        check(!l.isCurrentPendingIntent("PI1", p1) && l.isCurrentPendingIntent("PI1", p3) && l.isCurrentPendingIntent("PI1", p2),
              "PendingIntent re-registration on fused replaces fused's only");
        eq(l.registeredProviders(), List.of("fused", "network"), "PendingIntent: one registration per provider");
        l.unregisterPendingIntent("PI1");
        check(!l.isCurrentPendingIntent("PI1", p2) && !l.isCurrentPendingIntent("PI1", p3), "PendingIntent unregistered from every provider: no delivery after it");
        eq(thrown(() -> l.flushPendingIntent("network", "PI1")), "IllegalArgumentException: unregistered pending intent cannot be flushed", "PendingIntent flush after unregister");
        eq(l.registeredProviders(), List.of(), "nothing left registered");
        eq(h.count("location is reported off"), 1, "location-off [PARTIAL] once");
        check(h.log.get(0).contains("\"passive\", \"network\", \"fused\" and \"gps\" exist but are disabled"), "[PARTIAL] names the four disabled providers");
        // injectLocation (after the @EnforcePermission helper, in the adapter)
        eq(thrown(() -> l.injectLocation(false)), "IllegalArgumentException: null", "injectLocation: incomplete location refused (LMS:1170)");
        eq(thrown(() -> l.injectLocation(true)), "none", "injectLocation: complete -> nothing enabled to inject into");
        // providers
        List<String> four = List.of("passive", "network", "fused", "gps");
        eq(l.getAllProviders(), four, "all providers: passive, network, fused, gps (LMS order)");
        eq(l.getProviders(false, false), four, "providers(no criteria, all): the four");
        eq(l.getProviders(false, true), List.of(), "providers(enabled only): none (all disabled)");
        eq(l.getProviders(true, false), List.of(), "providers(criteria): none (passive never matches, unbound ones have no properties)");
        eq(l.getBestProvider(true, false), "fused", "best(criteria, all): falls back to all, fused first");
        eq(l.getBestProvider(false, false), "fused", "best(no criteria, all): fused");
        eq(l.getBestProvider(true, true), null, "best(enabled only): null");
        check(l.hasProvider("passive") && l.hasProvider("gps") && l.hasProvider("fused") && l.hasProvider("network") && !l.hasProvider("bogus") && !l.hasProvider(null),
              "hasProvider: the four, nothing else");
        check(l.providerPropertiesKnown("passive"), "passive properties known");
        check(!l.providerPropertiesKnown("gps") && !l.providerPropertiesKnown("fused") && !l.providerPropertiesKnown("network"), "unbound providers: properties null");
        eq(thrown(() -> l.providerPropertiesKnown("bogus")), "IllegalArgumentException: provider \"bogus\" does not exist", "properties of a missing provider");
        h.perms.clear();
        eq(l.getProviders(false, false), List.of(), "no permission: providers empty");
        eq(l.getBestProvider(false, false), null, "no permission: best null");
        eq(l.getAllProviders(), four, "no permission: getAllProviders unchanged");
        // settings
        eq(l.isProviderEnabledForUser("passive", 0), false, "passive enabled: false");
        eq(l.isProviderEnabledForUser("fused", 0), false, "fused enabled: false (exists, disabled)");
        eq(l.isLocationEnabledForUser(0), false, "location enabled: false");
        eq(thrown(() -> l.isLocationEnabledForUser(10)),
           "SecurityException: Permission Denial: isLocationEnabledForUser asks to run as user 10 but is calling from uid u0a123; this requires android.permission.INTERACT_ACROSS_USERS_FULL or android.permission.INTERACT_ACROSS_USERS",
           "another user: handleIncomingUser denial");
        eq(thrown(() -> l.setLocationEnabledForUser(true, 0)), "SecurityException: Neither user 10123 nor current process has android.permission.WRITE_SECURE_SETTINGS.", "setLocationEnabled without WRITE_SECURE_SETTINGS");
        h.perms.add(LocationLogic.WRITE_SECURE_SETTINGS);
        check(thrown(() -> l.setLocationEnabledForUser(true, 0)).startsWith("UnsupportedOperationException"), "setLocationEnabled with the permission: UOE (switch not bridged)");
        eq(thrown(() -> l.setAdasGnssLocationEnabledForUser(true, 0)), "SecurityException: uid10123 does not have android.permission.LOCATION_BYPASS.", "setAdas without bypass");
        eq(l.isAdasGnssLocationEnabledForUser(0), false, "adas enabled: false");
        h.perms.clear();
        // geofences, geocoding
        h.perms.add(LocationLogic.FINE);
        l.requestGeofence("G1", P);
        check(l.hasGeofence("G1"), "geofence stored (inactive)");
        l.removeGeofence("G1");
        check(!l.hasGeofence("G1"), "geofence removed");
        eq(h.count("geofences are kept but never fire"), 1, "geofence [PARTIAL]");
        eq(thrown(() -> l.geocode("com.other", 10123)), "SecurityException: invalid package \"com.other\" for uid 10123", "geocode: package check");
        eq(thrown(() -> l.geocode(P, 10200)), "IllegalArgumentException: null", "geocode: request uid must be the caller's");
        eq(thrown(() -> l.geocode(P, 10123)), "none", "geocode: then onError(null)");
        // test providers
        eq(thrown(() -> l.testProvider("addTestProvider", P)), "SecurityException: com.example.app from uid 10123 not allowed to perform MOCK_LOCATION", "test provider: MOCK_LOCATION errored");
        h.mock = "ignored";
        eq(thrown(() -> l.testProvider("addTestProvider", P)), "none", "test provider: op ignored -> silent");
        h.mock = "allowed";
        check(thrown(() -> l.testProvider("addTestProvider", P)).startsWith("UnsupportedOperationException"), "test provider: mock app -> UOE");
        // extra commands, allowlists, extra controller
        h.perms.clear();
        eq(thrown(() -> l.sendExtraCommand("passive", "x")), COARSE_TXT, "sendExtraCommand: coarse first");
        h.perms.add(LocationLogic.COARSE);
        eq(thrown(() -> l.sendExtraCommand("passive", "x")), "SecurityException: Neither user 10123 nor current process has android.permission.ACCESS_LOCATION_EXTRA_COMMANDS.", "then ACCESS_LOCATION_EXTRA_COMMANDS");
        h.perms.add(LocationLogic.ACCESS_LOCATION_EXTRA_COMMANDS);
        eq(thrown(() -> l.sendExtraCommand(null, "x")), "NullPointerException: null", "null provider: NPE");
        eq(thrown(() -> l.sendExtraCommand("passive", null)), "NullPointerException: null", "passive, null command: NPE");
        eq(thrown(() -> l.sendExtraCommand("gps", null)), "NullPointerException: null", "gps (exists), null command: NPE");
        eq(thrown(() -> l.sendExtraCommand("gps", "delete_aiding_data")), "none", "gps: dropped by the unbound provider");
        eq(thrown(() -> l.sendExtraCommand("bogus", null)), "none", "missing provider: silent");
        eq(thrown(l::enforceReadBypassAllowlist), "SecurityException: uid10123 does not have android.permission.READ_LOCATION_BYPASS_ALLOWLIST.", "ADAS allowlist permission");
        eq(l.isExtraLocationControllerPackageEnabled(), false, "extra controller: off");
        l.setExtraLocationControllerPackageEnabled(true);
        eq(l.isExtraLocationControllerPackageEnabled(), false, "enabled without a package: false");
        l.setExtraLocationControllerPackage("pkg.x");
        eq(l.getExtraLocationControllerPackage() + "/" + l.isExtraLocationControllerPackageEnabled(), "pkg.x/true", "package + enabled");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

ENF = ('injectLocation', 'addProviderRequestListener', 'startGnssBatch', 'flushGnssBatch', 'stopGnssBatch', 'isProviderPackage',
       'getProviderPackages', 'setExtraLocationControllerPackage', 'setExtraLocationControllerPackageEnabled',
       'isAutomotiveGnssSuspended', 'setAutomotiveGnssSuspended')
# AOSP 17 ILocationManager.aidl (62 methods) and what each body must contain.
AIDL = {
    'getLastLocation': r'mLogic\.getLastLocation\(provider, packageName, request\.isHiddenFromAppOps\(\), request\.isAdasGnssBypass\(\),\s*request\.isLocationSettingsIgnored\(\)\);\s*return null;',
    'getCurrentLocation': r'validate\(provider, request, packageName\);\s*mLogic\.getCurrentLocation\(provider, packageName\);\s*ICancellationSignal transport = CancellationSignal\.createTransport\(\);\s*CancellationSignal cancel = CancellationSignal\.fromTransport\(transport\);.*post\("getCurrentLocation", \(\) -> \{\s*if \(!cancel\.isCanceled\(\)\) callback\.onLocation\(null\);\s*\}\);\s*return transport;',
    'registerLocationListener': r'validate\(provider, request, packageName\);\s*IBinder key = listener\.asBinder\(\);\s*LocationLogic\.Registration reg = mLogic\.registerListener\(key, provider, packageName\);\s*post\("registerLocationListener", \(\) -> \{\s*if \(mLogic\.isCurrentListener\(key, reg\)\) listener\.onProviderEnabledChanged\(provider, false\);',
    'unregisterLocationListener': r'mLogic\.unregisterListener\(listener\.asBinder\(\)\)',
    'registerLocationPendingIntent': r'mLogic\.checkPackage\(packageName\);\s*mLogic\.enforceCoarse\(true\);\s*mLogic\.checkPendingIntentRequest\(request\.isLowPower\(\), request\.isHiddenFromAppOps\(\),\s*request\.isLocationSettingsIgnored\(\), !request\.getWorkSource\(\)\.isEmpty\(\), String\.valueOf\(request\)\);\s*validateRequest\(provider, request\);\s*LocationLogic\.Registration reg = mLogic\.registerPendingIntent\(pendingIntent, provider, packageName\);\s*post\("registerLocationPendingIntent", \(\) -> \{\s*if \(mLogic\.isCurrentPendingIntent\(pendingIntent, reg\)\) \{\s*send\(pendingIntent, new Intent\(\)\.putExtra\(LocationManager\.KEY_PROVIDER_ENABLED, false\)\);',
    'unregisterLocationPendingIntent': r'mLogic\.unregisterPendingIntent\(pendingIntent\)',
    'injectLocation': r'super\.injectLocation_enforcePermission\(\);\s*mLogic\.injectLocation\(location\.isComplete\(\)\);',
    'requestListenerFlush': r'IBinder key = listener\.asBinder\(\);\s*LocationLogic\.Registration reg = mLogic\.flushListener\(provider, key\);\s*post\("requestListenerFlush", \(\) -> \{\s*if \(mLogic\.isCurrentListener\(key, reg\)\) listener\.onFlushComplete\(requestCode\);',
    'requestPendingIntentFlush': r'LocationLogic\.Registration reg = mLogic\.flushPendingIntent\(provider, pendingIntent\);\s*post\("requestPendingIntentFlush", \(\) -> \{\s*if \(mLogic\.isCurrentPendingIntent\(pendingIntent, reg\)\) \{\s*send\(pendingIntent, new Intent\(\)\.putExtra\(LocationManager\.KEY_FLUSH_COMPLETE, requestCode\)\);',
    'requestGeofence': r'mLogic\.requestGeofence\(intent, packageName\)',
    'removeGeofence': r'mLogic\.removeGeofence\(intent\)',
    'isGeocodeAvailable': r'return false;',
    'reverseGeocode': r'mLogic\.geocode\(request\.getCallingPackage\(\), request\.getCallingUid\(\)\);\s*post\("reverseGeocode", \(\) -> callback\.onError\(null\)\);',
    'forwardGeocode': r'mLogic\.geocode\(request\.getCallingPackage\(\), request\.getCallingUid\(\)\);\s*post\("forwardGeocode", \(\) -> callback\.onError\(null\)\);',
    'getGnssCapabilities': r'return new GnssCapabilities\.Builder\(\)\.build\(\);',
    'getGnssYearOfHardware': r'return 0;',
    'getGnssHardwareModelName': r'return "";',
    'getGnssAntennaInfos': r'return null;',
    'registerGnssStatusCallback': r'^\{\s*\}$', 'unregisterGnssStatusCallback': r'^\{\s*\}$',
    'registerGnssNmeaCallback': r'^\{\s*\}$', 'unregisterGnssNmeaCallback': r'^\{\s*\}$',
    'addGnssMeasurementsListener': r'^\{\s*\}$', 'removeGnssMeasurementsListener': r'^\{\s*\}$',
    'injectGnssMeasurementCorrections': r'^\{\s*\}$',
    'addGnssNavigationMessageListener': r'^\{\s*\}$', 'removeGnssNavigationMessageListener': r'^\{\s*\}$',
    'addGnssAntennaInfoListener': r'^\{\s*\}$', 'removeGnssAntennaInfoListener': r'^\{\s*\}$',
    'addProviderRequestListener': r'super\.addProviderRequestListener_enforcePermission\(\);',
    'removeProviderRequestListener': r'^\{\s*\}$',
    'getGnssBatchSize': r'return 0;',
    'startGnssBatch': r'super\.startGnssBatch_enforcePermission\(\);',
    'flushGnssBatch': r'super\.flushGnssBatch_enforcePermission\(\);',
    'stopGnssBatch': r'super\.stopGnssBatch_enforcePermission\(\);',
    'hasProvider': r'return mLogic\.hasProvider\(provider\);',
    'getAllProviders': r'return mLogic\.getAllProviders\(\);',
    'getProviders': r'return mLogic\.getProviders\(criteria != null, enabledOnly\);',
    'getBestProvider': r'return mLogic\.getBestProvider\(criteria != null, enabledOnly\);',
    'getProviderProperties': r'if \(!mLogic\.providerPropertiesKnown\(provider\)\) \{\s*return null;.*\}.*setPowerUsage\(ProviderProperties\.POWER_USAGE_LOW\)\s*\.setAccuracy\(ProviderProperties\.ACCURACY_FINE\)\s*\.build\(\);',
    'isProviderPackage': r'super\.isProviderPackage_enforcePermission\(\);\s*return false;',
    'getProviderPackages': r'super\.getProviderPackages_enforcePermission\(\);\s*return Collections\.emptyList\(\);',
    'setExtraLocationControllerPackage': r'super\.setExtraLocationControllerPackage_enforcePermission\(\);\s*mLogic\.setExtraLocationControllerPackage\(packageName\);',
    'getExtraLocationControllerPackage': r'return mLogic\.getExtraLocationControllerPackage\(\);',
    'setExtraLocationControllerPackageEnabled': r'super\.setExtraLocationControllerPackageEnabled_enforcePermission\(\);\s*mLogic\.setExtraLocationControllerPackageEnabled\(enabled\);',
    'isExtraLocationControllerPackageEnabled': r'return mLogic\.isExtraLocationControllerPackageEnabled\(\);',
    'isProviderEnabledForUser': r'return mLogic\.isProviderEnabledForUser\(provider, userId\);',
    'isLocationEnabledForUser': r'return mLogic\.isLocationEnabledForUser\(userId\);',
    'setLocationEnabledForUser': r'mLogic\.setLocationEnabledForUser\(enabled, userId\);',
    'isAdasGnssLocationEnabledForUser': r'return mLogic\.isAdasGnssLocationEnabledForUser\(userId\);',
    'setAdasGnssLocationEnabledForUser': r'mLogic\.setAdasGnssLocationEnabledForUser\(enabled, userId\);',
    'isAutomotiveGnssSuspended': r'super\.isAutomotiveGnssSuspended_enforcePermission\(\);\s*throw new IllegalStateException\("isAutomotiveGnssSuspended only allowed on automotive devices"\);',
    'setAutomotiveGnssSuspended': r'super\.setAutomotiveGnssSuspended_enforcePermission\(\);\s*throw new IllegalStateException\("setAutomotiveGnssSuspended only allowed on automotive devices"\);',
    'addTestProvider': r'mLogic\.testProvider\("addTestProvider", packageName\);',
    'removeTestProvider': r'mLogic\.testProvider\("removeTestProvider", packageName\);',
    'setTestProviderLocation': r'mLogic\.testProvider\("setTestProviderLocation", packageName\);',
    'setTestProviderEnabled': r'mLogic\.testProvider\("setTestProviderEnabled", packageName\);',
    'getGnssTimeMillis': r'return null;',
    'sendExtraCommand': r'mLogic\.sendExtraCommand\(provider, command\);',
    'getBackgroundThrottlingWhitelist': r'mLogic\.allowlistsUnread\(\);\s*return new String\[0\];',
    'getIgnoreSettingsAllowlist': r'mLogic\.allowlistsUnread\(\);\s*return new PackageTagsList\.Builder\(\)\.build\(\);',
    'getAdasAllowlist': r'mLogic\.enforceReadBypassAllowlist\(\);\s*return new PackageTagsList\.Builder\(\)\.build\(\);',
}


def body_of(src, name):
    m = re.search(r'@Override\s+public [\w.<>\[\] ]+ %s\(' % name, src)
    if not m:
        return None
    body = src[m.end():]
    depth, i = 0, body.index('{')
    for j in range(i, len(body)):
        depth += {'{': 1, '}': -1}.get(body[j], 0)
        if depth == 0:
            return body[i:j + 1]


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    if len(AIDL) != 62:
        out.append('FAIL test: the AIDL table must list 62 methods (has %d)' % len(AIDL))
    for name, pat in AIDL.items():
        b = body_of(src, name)
        if b is None:
            out.append('FAIL adapter: %s not overridden' % name)
            continue
        if not re.search(pat, b, re.S | re.M):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
        if name in ENF and not re.match(r'\{\s*super\.%s_enforcePermission\(\);' % name, b):
            out.append('FAIL adapter %s: the @EnforcePermission helper must come first' % name)
    v = src[src.index('private void validate('):]
    v = v[:v.index('\n    }\n')]
    if not re.search(r'mLogic\.checkPackage\(packageName\);\s*mLogic\.enforceCoarse\(true\);\s*validateRequest\(provider, request\);', v):
        out.append('FAIL adapter: validate must check identity, then permission, then the request (LMS order)')
    v = src[src.index('private void validateRequest('):]
    v = v[:v.index('\n    }\n')]
    if not re.search(r'mLogic\.validateRequest\(provider, !request\.getWorkSource\(\)\.isEmpty\(\), request\.isLowPower\(\),\s*'
                     r'request\.isHiddenFromAppOps\(\), request\.isAdasGnssBypass\(\), request\.isLocationSettingsIgnored\(\)\);', v):
        out.append('FAIL adapter: validateRequest must pass work source, low power, hidden, adas, settings ignored')
    out += audit_delivery(src)
    sm = (root / SM).read_text()
    if not re.search(r'case "location":\s*return getAdapterBinder\("adapter\.location\.LocationManagerAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "location" not routed to LocationManagerAdapter')
    return out


def audit_delivery(src):
    """Callbacks run on one dedicated ordered thread, after the binder call, never inline (LPM:1101-1103, 1244-1246)."""
    out = []
    if not re.search(r'private static final Executor CALLBACKS = Executors\.newSingleThreadExecutor\(r -> \{\s*'
                     r'Thread t = new Thread\(r, "OH_LocationCallbacks"\);\s*t\.setDaemon\(true\);\s*return t;\s*\}\);', src):
        out.append('FAIL adapter delivery: CALLBACKS must be a dedicated single-thread executor')
    m = re.search(r'private static void post\(String what, Delivery d\) \{(.*?)\n    \}\n', src, re.S)
    if not m or not re.match(r'\s*CALLBACKS\.execute\(\(\) -> \{\s*try \{\s*d\.run\(\);\s*'
                             r'\} catch \(RemoteException e\) \{\s*AdapterLog\.w\(TAG, [^;]*\);\s*'
                             r'\} catch \(RuntimeException e\) \{\s*AdapterLog\.w\(TAG, [^;]*, e\);\s*\}\s*\}\);\s*$', m.group(1)):
        out.append('FAIL adapter delivery: post must hand the delivery to CALLBACKS, log a RemoteException and log '
                   'and swallow a RuntimeException (oneway: Binder.java:1371-1384)')
    # every callback invocation sits inside a post(...) lambda; post is called nowhere else than from method bodies
    calls = [x for x in re.finditer(r'\b(callback\.onLocation|callback\.onError|listener\.onProviderEnabledChanged|'
                                    r'listener\.onFlushComplete|send\(pendingIntent)\(?', src)]
    for c in calls:
        head = src[:c.start()]
        p = head.rfind('post("')
        if p < 0 or head.rfind('\n    }\n') > p or head[p:].count('});') > 0:
            out.append('FAIL adapter delivery: %s is not inside a post() lambda' % c.group(1))
    if len(calls) != 7:
        out.append('FAIL adapter delivery: expected 7 callback invocations, found %d' % len(calls))
    if re.search(r'\.(onLocation|onProviderEnabledChanged|onFlushComplete|onError)\(', src.replace(
            'callback.onLocation(', '').replace('callback.onError(', '').replace(
            'listener.onProviderEnabledChanged(', '').replace('listener.onFlushComplete(', '')):
        out.append('FAIL adapter delivery: a callback is invoked by another name')
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for pkg in ('location', 'core'):
            (td / 'adapter' / pkg).mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/location/LocationLogic.java')
        shutil.copy(root / IU, td / 'adapter/core/IncomingUser.java')
        (td / 'adapter/location/LocationHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/location/LocationLogic.java', 'adapter/core/IncomingUser.java',
                                       'adapter/location/LocationHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.location.LocationHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('package check dropped', LOGIC, '        if (packageName == null || host.packageUid(packageName) != uid) {', '        if (false) {'),
    ('coarse check passes everyone', LOGIC, '        if (anyLocationPermission()) return;\n        if (bypassCounts', '        if (true) return;\n        if (bypassCounts'),
    ('bypass ignored for getLastLocation', LOGIC, '        checkPackage(packageName);\n        enforceCoarse(true);\n        if (hiddenFromAppOps) {', '        checkPackage(packageName);\n        enforceCoarse(false);\n        if (hiddenFromAppOps) {'),
    ('last location: adas accepted', LOGIC, '        if (adasGnssBypass) {\n            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");\n        }\n        if (settingsIgnored) {\n            enforceBypass();\n        }\n        locationOff();',
     '        if (settingsIgnored) {\n            enforceBypass();\n        }\n        locationOff();'),
    ('last location: settings before adas', LOGIC, '        if (adasGnssBypass) {\n            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");\n        }\n        if (settingsIgnored) {\n            enforceBypass();\n        }\n        locationOff();',
     '        if (settingsIgnored) {\n            enforceBypass();\n        }\n        if (adasGnssBypass) {\n            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");\n        }\n        locationOff();'),
    ('PI system api not gated on target', LOGIC, '        if (host.targetSdkVersion() > R && (lowPower', '        if ((lowPower'),
    ('PI system api: target R enabled', LOGIC, '        if (host.targetSdkVersion() > R && (lowPower', '        if (host.targetSdkVersion() >= R && (lowPower'),
    ('PI system api: low power allowed', LOGIC, '(lowPower || hiddenFromAppOps || settingsIgnored || workSource)', '(hiddenFromAppOps || settingsIgnored || workSource)'),
    ('PI system api: work source allowed', LOGIC, '(lowPower || hiddenFromAppOps || settingsIgnored || workSource)', '(lowPower || hiddenFromAppOps || settingsIgnored)'),
    ('geofence: identity before FINE', LOGIC, '        enforceFine();\n        checkPackage(packageName);', '        checkPackage(packageName);\n        enforceFine();'),
    ('inject: incomplete accepted', LOGIC, '        if (!complete) {\n            throw new IllegalArgumentException();', '        if (false) {\n            throw new IllegalArgumentException();'),
    ('token: stale registration still current', LOGIC, '        return r != null && get(map, key, r.provider) == r;', '        return r != null && get(map, key, r.provider) != null;'),
    ('token: any registration of the key current', LOGIC, '        return r != null && get(map, key, r.provider) == r;', '        return r != null && map.containsKey(key);'),
    ('registration keyed by callback only (second provider replaces the first)', LOGIC,
     '            map.computeIfAbsent(key, k -> new LinkedHashMap<>()).put(provider, r);',
     '            Map<String, Registration> m1 = new LinkedHashMap<>();\n            m1.put(provider, r);\n            map.put(key, m1);'),
    ('unregister removes only one provider', LOGIC, '            map.remove(key);',
     '            Map<String, Registration> m1 = map.get(key);\n            if (m1 != null && !m1.isEmpty()) m1.remove(m1.keySet().iterator().next());\n            if (m1 != null && m1.isEmpty()) map.remove(key);'),
    ('unregister no-op', LOGIC, '            map.remove(key);', '            map.get(key);'),
    ('PendingIntent unregister no-op', LOGIC, '    public void unregisterPendingIntent(Object intent) {\n        removeAll(intents, intent);', '    public void unregisterPendingIntent(Object intent) {\n        ;'),
    ('PendingIntent stored in the listener map', LOGIC, '        Registration r = put(intents, intent, provider);', '        Registration r = put(listeners, intent, provider);'),
    ('flush finds any provider of the listener', LOGIC, '        Registration r = get(listeners, listener, provider);',
     '        Registration r = get(listeners, listener, provider);\n        if (r == null) synchronized (listeners) { Map<String, Registration> m1 = listeners.get(listener); if (m1 != null && !m1.isEmpty()) r = m1.values().iterator().next(); }'),
    ('low power accepted without LOCATION_HARDWARE', LOGIC, '            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n', ''),
    ('low power: target R enforced', LOGIC, '        if (lowPower && host.targetSdkVersion() > R) {', '        if (lowPower && host.targetSdkVersion() >= R) {'),
    ('low power: not gated on target', LOGIC, '        if (lowPower && host.targetSdkVersion() > R) {', '        if (lowPower) {'),
    ('low power before work source', LOGIC,
     '        if (workSource) {\n            host.enforcePermission(UPDATE_DEVICE_STATS, "setting a work source requires " + UPDATE_DEVICE_STATS);\n        }\n        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }',
     '        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }\n        if (workSource) {\n            host.enforcePermission(UPDATE_DEVICE_STATS, "setting a work source requires " + UPDATE_DEVICE_STATS);\n        }'),
    ('low power after hidden from app ops', LOGIC,
     '        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }\n        if (hiddenFromAppOps) {\n            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);\n        }\n',
     '        if (hiddenFromAppOps) {\n            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);\n        }\n        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }\n'),
    ('adapter: low power not passed', ADAPTER, 'request.isLowPower(),\n                request.isHiddenFromAppOps(), request.isAdasGnssBypass()', 'false,\n                request.isHiddenFromAppOps(), request.isAdasGnssBypass()'),
    ('adapter: callback RuntimeException rethrown', ADAPTER, '            } catch (RuntimeException e) {\n                AdapterLog.w(TAG, what + ": caught a RuntimeException from the callback", e);\n            }\n', ''),
    ('adapter: callback RuntimeException rethrown after logging', ADAPTER, 'AdapterLog.w(TAG, what + ": caught a RuntimeException from the callback", e);',
     'AdapterLog.w(TAG, what + ": caught a RuntimeException from the callback", e);\n                throw e;'),
    ('providers: gps missing', LOGIC, 'Arrays.asList(PASSIVE, NETWORK, FUSED, GPS)', 'Arrays.asList(PASSIVE, NETWORK, FUSED)'),
    ('providers: LMS order lost', LOGIC, 'Arrays.asList(PASSIVE, NETWORK, FUSED, GPS)', 'Arrays.asList(PASSIVE, FUSED, GPS, NETWORK)'),
    ('best provider: first, not fused', LOGIC, '        if (p.contains(FUSED)) return FUSED;\n', ''),
    ('unbound provider properties faked', LOGIC, '        return PASSIVE.equals(provider);\n    }', '        return true;\n    }'),
    ('fine check accepts coarse', LOGIC, '        if (host.hasPermission(FINE)) return;\n        throw new SecurityException("uid " + host.callingUid() + " does not have " + FINE',
     '        if (anyLocationPermission()) return;\n        throw new SecurityException("uid " + host.callingUid() + " does not have " + FINE'),
    ('provider checked before permission', LOGIC, '        checkPackage(packageName);\n        enforceCoarse(true);\n        requireProvider(provider);\n        locationOff();\n    }',
     '        requireProvider(provider);\n        checkPackage(packageName);\n        enforceCoarse(true);\n        locationOff();\n    }'),
    ('missing provider accepted for listeners', LOGIC, '        requireProvider(provider);\n        Registration r = put(listeners, listener, provider);', '        Registration r = put(listeners, listener, provider);'),
    ('validate order: hidden before work source', LOGIC,
     '        if (workSource) {\n            host.enforcePermission(UPDATE_DEVICE_STATS, "setting a work source requires " + UPDATE_DEVICE_STATS);\n        }\n        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }\n        if (hiddenFromAppOps) {\n            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);\n        }',
     '        if (hiddenFromAppOps) {\n            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);\n        }\n        if (workSource) {\n            host.enforcePermission(UPDATE_DEVICE_STATS, "setting a work source requires " + UPDATE_DEVICE_STATS);\n        }\n        if (lowPower && host.targetSdkVersion() > R) {\n            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);\n        }'),
    ('adas bypass accepted', LOGIC, '            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");\n        }\n        if (settingsIgnored) {\n            enforceBypass();\n        }\n    }', '            ;\n        }\n        if (settingsIgnored) {\n            enforceBypass();\n        }\n    }'),
    ('flush of an unregistered listener accepted', LOGIC, '        if (r == null) {\n            throw new IllegalArgumentException("unregistered listener', '        if (false) {\n            throw new IllegalArgumentException("unregistered listener'),
    ('flush of an unregistered PendingIntent accepted', LOGIC, '        if (r == null) {\n            throw new IllegalArgumentException("unregistered pending intent', '        if (false) {\n            throw new IllegalArgumentException("unregistered pending intent'),
    ('PendingIntent flush looks up the listeners', LOGIC, '        Registration r = get(intents, intent, provider);', '        Registration r = get(listeners, intent, provider);'),
    ('providers when disabled', LOGIC, '        return (!hasCriteria && !enabledOnly) ? PROVIDERS', '        return (!hasCriteria) ? PROVIDERS'),
    ('providers without permission', LOGIC, '        if (!anyLocationPermission()) return Collections.emptyList();\n        locationOff();', '        locationOff();'),
    ('best provider without fallback', LOGIC, '        if (p.isEmpty()) p = getProviders(false, enabledOnly);\n', ''),
    ('location reported on', LOGIC, '        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isLocationEnabledForUser");\n        locationOff();\n        return false;',
     '        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isLocationEnabledForUser");\n        locationOff();\n        return true;'),
    ('other user not checked', LOGIC, '        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isLocationEnabledForUser");\n', ''),
    ('setLocationEnabled without WRITE_SECURE_SETTINGS', LOGIC, '        host.enforcePermission(WRITE_SECURE_SETTINGS, null);\n', ''),
    ('geofence not stored', LOGIC, '            geofences.add(intent);\n', ''),
    ('geocode uid mismatch accepted', LOGIC, '        if (host.callingUid() != requestUid) {', '        if (false) {'),
    ('mock op ignored treated as allowed', LOGIC, '        if (!host.noteMockLocation(packageName)) return;', '        host.noteMockLocation(packageName);'),
    ('extra command without its permission', LOGIC, '        host.enforcePermission(ACCESS_LOCATION_EXTRA_COMMANDS, null);\n', ''),
    ('extra controller enabled without package', LOGIC, '        return extraControllerEnabled && extraControllerPackage != null;', '        return extraControllerEnabled;'),
    ('partial said every time', LOGIC, '            if (!said.add(key)) return;', '            said.add(key);'),
    ('adapter: registration delivers no disabled', ADAPTER, 'if (mLogic.isCurrentListener(key, reg)) listener.onProviderEnabledChanged(provider, false);', ';'),
    ('adapter: current location never answered', ADAPTER, '            if (!cancel.isCanceled()) callback.onLocation(null);', '            ;'),
    ('adapter: delivery inline', ADAPTER, '        CALLBACKS.execute(() -> {\n            try {\n                d.run();', '        ((Executor) Runnable::run).execute(() -> {\n            try {\n                d.run();'),
    ('adapter: shared pool, not a dedicated thread', ADAPTER, 'Executors.newSingleThreadExecutor(r -> {', 'Executors.newCachedThreadPool(r -> {'),
    ('adapter: listener delivered before post', ADAPTER, '        post("registerLocationListener", () -> {\n            if (mLogic.isCurrentListener(key, reg)) listener.onProviderEnabledChanged(provider, false);   // LPM:861-868\n        });',
     '        try { listener.onProviderEnabledChanged(provider, false); } catch (RemoteException e) { }'),
    ('adapter: flush ignores the token', ADAPTER, '            if (mLogic.isCurrentListener(key, reg)) listener.onFlushComplete(requestCode);', '            listener.onFlushComplete(requestCode);'),
    ('adapter: cancel ignored', ADAPTER, '            if (!cancel.isCanceled()) callback.onLocation(null);', '            callback.onLocation(null);'),
    ('adapter: geocode inline', ADAPTER, '        post("reverseGeocode", () -> callback.onError(null));', '        try { callback.onError(null); } catch (RemoteException e) { }'),
    ('adapter: PI system api check skipped', ADAPTER, '        mLogic.checkPendingIntentRequest(request.isLowPower(), request.isHiddenFromAppOps(),\n                request.isLocationSettingsIgnored(), !request.getWorkSource().isEmpty(), String.valueOf(request));\n', ''),
    ('adapter: last location adas dropped', ADAPTER, 'request.isHiddenFromAppOps(), request.isAdasGnssBypass(),\n                request.isLocationSettingsIgnored());', 'request.isHiddenFromAppOps(), false,\n                request.isLocationSettingsIgnored());'),
    ('adapter: inject skips completeness', ADAPTER, '        mLogic.injectLocation(location.isComplete());\n', ''),
    ('adapter: unknown properties faked', ADAPTER, '            return null;   // an unbound provider service has no properties', '            ;   // an unbound provider service has no properties'),
    ('adapter: helper skipped', ADAPTER, '        super.startGnssBatch_enforcePermission();\n', ''),
    ('adapter: GNSS model null', ADAPTER, '        return "";\n', '        return null;\n'),
    ('adapter: validate skips identity', ADAPTER, '        mLogic.checkPackage(packageName);\n        mLogic.enforceCoarse(true);\n        validateRequest(provider, request);\n    }', '        mLogic.enforceCoarse(true);\n        validateRequest(provider, request);\n    }'),
    ('route dropped', SM, '            case "location":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_location_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(ENF) + 4 + 5
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager', 'FAIL test')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, IU, SM):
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
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_location_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
