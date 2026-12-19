/*
 * LocationLogic.java
 *
 * The "location" service (ILocationManager) as AOSP 17 LocationManagerService
 * answers an app caller, stage S2 Phase A (R-ADP-053): the OH Locator is not
 * bridged yet, so this is AOSP's own answer for a device whose location setting
 * is OFF, with no GNSS HAL and no geocoder.  The providers are AOSP's four, in
 * LMS's order: "passive" (LMS:324-325), then "network", "fused" and "gps" as
 * provider services that are not bound (LMS:497-528, 574-576; the decision of
 * the #71 review: they exist, so a request on them is told "disabled" rather
 * than refused, but they have no properties and never a location).
 * No Android types: the platform side is Host, so tool/tests/host_location_test.py
 * drives every branch.  Callback objects (listeners, PendingIntents, geofences)
 * are opaque keys here; LocationManagerAdapter delivers what the logic decides.
 *
 * Source: frameworks/base android-17.0.0_r1 (94b4c163)
 *   services/core/java/com/android/server/location/LocationManagerService.java (LMS)
 *   services/core/java/com/android/server/location/provider/LocationProviderManager.java (LPM)
 *   services/core/java/com/android/server/location/LocationPermissions.java (LPerm)
 *   location/java/android/location/util/identity/CallerIdentity.java (CI)
 * Per-method table with cites: evidence/fix-system-services-batch/s2-location/LOCATION-AOSP17.md.
 *
 * Baseline: every provider is disabled while location is off (LPM:2795-2797),
 * so a registration gets "provider disabled" at once and never a location;
 * getLastLocation is null; getCurrentLocation answers null.  This is a DEGRADED
 * state, not a normal device: Phase B (the OH Locator) is the fix.
 *
 * Registrations: one per (listener binder, provider) and per (PendingIntent,
 * provider), as each LocationProviderManager keeps its own registration for a key
 * (LPM:2064-2098, putRegistration replaces only that provider's); unregister removes
 * the key from every provider (LMS:1075-1092).  Each registration is a token:
 * LocationManagerAdapter delivers on its own thread and only while the token is
 * still that provider's registration (LPM delivers through the registration:
 * ListenerExecutor.java:113-127 drops an operation whose registration was removed or
 * replaced meanwhile).
 */
package adapter.location;

import adapter.core.IncomingUser;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

public final class LocationLogic {

    public interface Host {
        int callingUid();
        int userId();
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
        /** Context.enforceCallingOrSelfPermission(permission, message); message may be null. */
        void enforcePermission(String permission, String message);
        /** The uid that owns packageName, or -1. */
        int packageUid(String packageName);
        /**
         * AppOpsManager.noteOp(OP_MOCK_LOCATION) in its throwing form: SecurityException when the op is errored (the
         * default -- this app is not the mock-location app); true when allowed, false when ignored.
         */
        boolean noteMockLocation(String packageName);
        /** The caller's targetSdkVersion (it runs in this process). */
        int targetSdkVersion();
        void logPartial(String message);
    }

    public static final String PASSIVE = "passive";
    public static final String NETWORK = "network";
    public static final String FUSED = "fused";
    public static final String GPS = "gps";
    /** LMS.mProviderManagers order: passive (constructor), network, fused, gps (onSystemThirdPartyAppsCanStart). */
    static final List<String> PROVIDERS = Collections.unmodifiableList(Arrays.asList(PASSIVE, NETWORK, FUSED, GPS));
    static final int R = 30;   // Build.VERSION_CODES.R
    public static final String FINE = "android.permission.ACCESS_FINE_LOCATION";
    public static final String COARSE = "android.permission.ACCESS_COARSE_LOCATION";
    public static final String LOCATION_BYPASS = "android.permission.LOCATION_BYPASS";
    public static final String UPDATE_DEVICE_STATS = "android.permission.UPDATE_DEVICE_STATS";
    public static final String UPDATE_APP_OPS_STATS = "android.permission.UPDATE_APP_OPS_STATS";
    public static final String WRITE_SECURE_SETTINGS = "android.permission.WRITE_SECURE_SETTINGS";
    public static final String ACCESS_LOCATION_EXTRA_COMMANDS = "android.permission.ACCESS_LOCATION_EXTRA_COMMANDS";
    public static final String READ_LOCATION_BYPASS_ALLOWLIST = "android.permission.READ_LOCATION_BYPASS_ALLOWLIST";
    public static final String LOCATION_HARDWARE = "android.permission.LOCATION_HARDWARE";

    private final Host host;
    private final Set<String> said = new HashSet<>();
    // key (listener binder / PendingIntent) -> provider -> registration: one per provider, as each LPM keeps its own
    private final Map<Object, Map<String, Registration>> listeners = new LinkedHashMap<>();
    private final Map<Object, Map<String, Registration>> intents = new LinkedHashMap<>();
    private final Set<Object> geofences = new HashSet<>();           // PendingIntent
    private String extraControllerPackage;
    private boolean extraControllerEnabled;

    public LocationLogic(Host host) {
        this.host = host;
    }

    /** One registration of a listener or PendingIntent; identity is the token. */
    public static final class Registration {
        final String provider;

        Registration(String provider) {
            this.provider = provider;
        }
    }

    // ---- caller identity and permissions ----

    /** CI.fromBinder: the package must belong to the calling uid. */
    public void checkPackage(String packageName) {
        int uid = host.callingUid();
        if (packageName == null || host.packageUid(packageName) != uid) {
            throw new SecurityException("invalid package \"" + packageName + "\" for uid " + uid);
        }
    }

    private boolean anyLocationPermission() {
        return host.hasPermission(FINE) || host.hasPermission(COARSE);
    }

    /** LPerm.enforceLocationPermission(PERMISSION_COARSE); LOCATION_BYPASS stands in for it (LMS:878-886). */
    public void enforceCoarse(boolean bypassCounts) {
        if (anyLocationPermission()) return;
        if (bypassCounts && host.hasPermission(LOCATION_BYPASS)) return;
        throw new SecurityException("uid " + host.callingUid() + " does not have " + COARSE + " or " + FINE + ".");
    }

    /** LPerm.enforceLocationPermission(PERMISSION_FINE): requestGeofence. */
    public void enforceFine() {
        if (host.hasPermission(FINE)) return;
        throw new SecurityException("uid " + host.callingUid() + " does not have " + FINE + ".");
    }

    /** LPerm.enforceCallingOrSelfBypassPermission (no space after "uid", LPerm:144-145). */
    public void enforceBypass() {
        if (host.hasPermission(LOCATION_BYPASS)) return;
        throw new SecurityException("uid" + host.callingUid() + " does not have " + LOCATION_BYPASS + ".");
    }

    /**
     * LMS:957-966, before validateLocationRequest: for a caller targeting above R
     * (BLOCK_PENDING_INTENT_SYSTEM_API_USAGE, LocationManager.java:112-120) a PendingIntent request may not use
     * lowPower, hiddenFromAppOps, settingsIgnored or a work source.
     */
    public void checkPendingIntentRequest(boolean lowPower, boolean hiddenFromAppOps, boolean settingsIgnored,
            boolean workSource, String request) {
        if (host.targetSdkVersion() > R && (lowPower || hiddenFromAppOps || settingsIgnored || workSource)) {
            throw new SecurityException("PendingIntent location requests may not use system APIs: " + request);
        }
    }

    /**
     * LMS.validateLocationRequest (LMS:981-1055), in AOSP's order: work source; then a low-power request needs
     * LOCATION_HARDWARE for a caller targeting above R (LOW_POWER_EXCEPTIONS, LocationRequest.java:55-64: enforced at
     * LMS:1024-1028; at or below R the low-power flag is silently cleared instead, LMS:993-998); hidden from app ops;
     * adas bypass; settings ignored.
     */
    public void validateRequest(String provider, boolean workSource, boolean lowPower, boolean hiddenFromAppOps,
            boolean adasGnssBypass, boolean settingsIgnored) {
        if (workSource) {
            host.enforcePermission(UPDATE_DEVICE_STATS, "setting a work source requires " + UPDATE_DEVICE_STATS);
        }
        if (lowPower && host.targetSdkVersion() > R) {
            host.enforcePermission(LOCATION_HARDWARE, "low power request requires " + LOCATION_HARDWARE);
        }
        if (hiddenFromAppOps) {
            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);
        }
        if (adasGnssBypass) {
            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");
        }
        if (settingsIgnored) {
            enforceBypass();
        }
    }

    // ---- providers ----

    public boolean hasProvider(String provider) {
        return PROVIDERS.contains(provider);
    }

    private void requireProvider(String provider) {
        if (!hasProvider(provider)) {
            throw new IllegalArgumentException(String.format("provider \"%s\" does not exist", provider));
        }
    }

    private void locationOff() {
        partialOnce("off", "location is reported off: \"passive\", \"network\", \"fused\" and \"gps\" exist but are "
                + "disabled, and network / fused / gps are unbound (no properties, never a location): the OH Locator is "
                + "not bridged yet (AOSP's answers for a device with location off)");
    }

    /** LMS:790-799: every provider is visible (none has required permissions: LPM:1540-1543, 1717-1721). */
    public List<String> getAllProviders() {
        return PROVIDERS;
    }

    /**
     * LMS:801-826: no location permission -> empty; enabledOnly -> empty (all disabled); with criteria -> empty
     * (LocationProvider.propertiesMeetCriteria: passive never matches, an unbound provider's null properties never do).
     */
    public List<String> getProviders(boolean hasCriteria, boolean enabledOnly) {
        if (!anyLocationPermission()) return Collections.emptyList();
        locationOff();
        return (!hasCriteria && !enabledOnly) ? PROVIDERS : Collections.<String>emptyList();
    }

    /** LMS:828-851: the criteria's providers, else all providers; then fused, gps, network, else the first. */
    public String getBestProvider(boolean hasCriteria, boolean enabledOnly) {
        List<String> p = getProviders(hasCriteria, enabledOnly);
        if (p.isEmpty()) p = getProviders(false, enabledOnly);
        if (p.isEmpty()) return null;
        if (p.contains(FUSED)) return FUSED;
        if (p.contains(GPS)) return GPS;
        if (p.contains(NETWORK)) return NETWORK;
        return p.get(0);
    }

    /**
     * LMS:1335-1340: the provider must exist; true when its properties are known -- passive's (PLP:44-47).  An
     * unbound provider service has none (AbstractLocationProvider.State.EMPTY_STATE, AbstractLocationProvider:72),
     * so getProviderProperties is null for network / fused / gps.
     */
    public boolean providerPropertiesKnown(String provider) {
        requireProvider(provider);
        return PASSIVE.equals(provider);
    }

    public boolean isProviderEnabledForUser(String provider, int userId) {
        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isProviderEnabledForUser");
        locationOff();
        return false;
    }

    public boolean isLocationEnabledForUser(int userId) {
        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isLocationEnabledForUser");
        locationOff();
        return false;
    }

    public void setLocationEnabledForUser(boolean enabled, int userId) {
        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "setLocationEnabledForUser");
        host.enforcePermission(WRITE_SECURE_SETTINGS, null);
        throw unsupported("setLocationEnabledForUser", "the OH location switch is not bridged");
    }

    public boolean isAdasGnssLocationEnabledForUser(int userId) {
        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "isAdasGnssLocationEnabledForUser");
        return false;   // config_defaultAdasGnssLocationEnabled=false
    }

    public void setAdasGnssLocationEnabledForUser(boolean enabled, int userId) {
        IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, "setAdasGnssLocationEnabledForUser");
        enforceBypass();
        throw unsupported("setAdasGnssLocationEnabledForUser", "no ADAS GNSS on this device");
    }

    // ---- locations ----

    /**
     * LMS:1094-1120: identity, permission (LOCATION_BYPASS stands in, LMS:1100-1106), then
     * validateLastLocationRequest in AOSP's order (LMS:1133-1156): hidden from app ops, adas bypass, settings ignored.
     * Then null: a missing provider is null, an existing one is disabled and has no location.
     */
    public void getLastLocation(String provider, String packageName, boolean hiddenFromAppOps, boolean adasGnssBypass,
            boolean settingsIgnored) {
        checkPackage(packageName);
        enforceCoarse(true);
        if (hiddenFromAppOps) {
            host.enforcePermission(UPDATE_APP_OPS_STATS, "hiding from app ops requires " + UPDATE_APP_OPS_STATS);
        }
        if (adasGnssBypass) {
            throw new IllegalArgumentException("adas gnss bypass requests are only allowed on automotive devices");
        }
        if (settingsIgnored) {
            enforceBypass();
        }
        locationOff();
    }

    /** LMS:872-899: identity, permission, request, provider; the caller then gets onLocation(null) at once. */
    public void getCurrentLocation(String provider, String packageName) {
        checkPackage(packageName);
        enforceCoarse(true);
        requireProvider(provider);
        locationOff();
    }

    /**
     * LMS:901-936; the provider's registration for this listener (a new one replaces the listener's old one on the
     * same provider only, LPM:2064-2098) then gets onProviderEnabledChanged(provider, false) (LPM:861-868).
     */
    public Registration registerListener(Object listener, String provider, String packageName) {
        checkPackage(packageName);
        enforceCoarse(true);
        requireProvider(provider);
        Registration r = put(listeners, listener, provider);
        locationOff();
        return r;
    }

    /** LMS:1075-1086 (1082-1084): every provider manager unregisters the listener. */
    public void unregisterListener(Object listener) {
        removeAll(listeners, listener);
    }

    /** True while r is still the listener's registration on r's provider: a queued delivery for it may run. */
    public boolean isCurrentListener(Object listener, Registration r) {
        return isCurrent(listeners, listener, r);
    }

    /** LMS:938-979; the provider's registration for this PendingIntent then fires with providerEnabled=false. */
    public Registration registerPendingIntent(Object intent, String provider, String packageName) {
        checkPackage(packageName);
        enforceCoarse(true);
        requireProvider(provider);
        Registration r = put(intents, intent, provider);
        locationOff();
        return r;
    }

    /** LMS:1087-1092: every provider manager unregisters the PendingIntent. */
    public void unregisterPendingIntent(Object intent) {
        removeAll(intents, intent);
    }

    public boolean isCurrentPendingIntent(Object intent, Registration r) {
        return isCurrent(intents, intent, r);
    }

    /**
     * LMS:1057-1072 -> LPM:2100-2113: the provider must exist and the listener be registered on it; that provider's
     * registration then gets onFlushComplete -- an unbound provider service fails the flush binder call and runs the
     * callback (ProxyLocationProvider:223-251, ServiceWatcherImpl:273-278), passive runs it inline (PLP:67-69).
     */
    public Registration flushListener(String provider, Object listener) {
        requireProvider(provider);
        Registration r = get(listeners, listener, provider);
        if (r == null) {
            throw new IllegalArgumentException("unregistered listener cannot be flushed");
        }
        return r;
    }

    public Registration flushPendingIntent(String provider, Object intent) {
        requireProvider(provider);
        Registration r = get(intents, intent, provider);
        if (r == null) {
            throw new IllegalArgumentException("unregistered pending intent cannot be flushed");
        }
        return r;
    }

    private static Registration put(Map<Object, Map<String, Registration>> map, Object key, String provider) {
        Registration r = new Registration(provider);
        synchronized (map) {
            map.computeIfAbsent(key, k -> new LinkedHashMap<>()).put(provider, r);
        }
        return r;
    }

    private static Registration get(Map<Object, Map<String, Registration>> map, Object key, String provider) {
        synchronized (map) {
            Map<String, Registration> byProvider = map.get(key);
            return byProvider != null ? byProvider.get(provider) : null;
        }
    }

    private static void removeAll(Map<Object, Map<String, Registration>> map, Object key) {
        synchronized (map) {
            map.remove(key);
        }
    }

    private static boolean isCurrent(Map<Object, Map<String, Registration>> map, Object key, Registration r) {
        return r != null && get(map, key, r.provider) == r;
    }

    /** LMS:1168-1178: an incomplete location is refused; else injected only into an enabled provider -- none is. */
    public void injectLocation(boolean complete) {
        if (!complete) {
            throw new IllegalArgumentException();
        }
        locationOff();
    }

    /**
     * LMS:1181-1185 -> GeofenceManager.addGeofence (GeofenceManager:350-353): FINE before the caller's identity;
     * stored but inactive while location is off -- never fires.
     */
    public void requestGeofence(Object intent, String packageName) {
        enforceFine();
        checkPackage(packageName);
        synchronized (geofences) {
            geofences.add(intent);
        }
        partialOnce("geofence", "geofences are kept but never fire: location is off (AOSP keeps them inactive the same way)");
    }

    public void removeGeofence(Object intent) {
        synchronized (geofences) {
            geofences.remove(intent);
        }
    }

    public boolean hasGeofence(Object intent) {
        synchronized (geofences) {
            return geofences.contains(intent);
        }
    }

    /** LMS:1499-1533: identity, request uid; then the callback gets onError(null) (no geocoder). */
    public void geocode(String packageName, int requestUid) {
        checkPackage(packageName);
        if (host.callingUid() != requestUid) {
            throw new IllegalArgumentException();
        }
        partialOnce("geocode", "no geocoder: reverse / forward geocoding answer onError(null) (Geocoder.getFromLocation returns null)");
    }

    // ---- test providers, extra commands, allowlists ----

    /**
     * LMS:1535-1607: the throwing MOCK_LOCATION op first (SecurityException when errored); an ignored op returns
     * silently; a mock-location app still gets no test provider here.
     */
    public void testProvider(String what, String packageName) {
        if (!host.noteMockLocation(packageName)) return;
        throw unsupported(what, "test providers are not available here");
    }

    /**
     * LMS:1312-1333: an existing provider gets the command (non-null): passive's onExtraCommand is empty, an
     * unbound provider service drops it (ProxyLocationProvider:255-260 -> ServiceWatcherImpl:273-278).
     */
    public void sendExtraCommand(String provider, String command) {
        enforceCoarse(false);
        host.enforcePermission(ACCESS_LOCATION_EXTRA_COMMANDS, null);
        Objects.requireNonNull(provider);
        if (hasProvider(provider)) {
            Objects.requireNonNull(command);
        }
    }

    /** LMS:864-870 (flag change_get_adas_allowlist_from_hidden_to_system on in cp2a). */
    public void enforceReadBypassAllowlist() {
        if (host.hasPermission(READ_LOCATION_BYPASS_ALLOWLIST)) return;
        throw new SecurityException("uid" + host.callingUid() + " does not have " + READ_LOCATION_BYPASS_ALLOWLIST + ".");
    }

    public void allowlistsUnread() {
        partialOnce("allowlists", "the background-throttling and ignore-settings allowlists are empty: sysconfig / "
                + "DeviceConfig location allowlists are not read here");
    }

    // ---- extra location controller (LOCATION_HARDWARE setters are enforced by the adapter's stub helpers) ----

    public synchronized void setExtraLocationControllerPackage(String packageName) {
        extraControllerPackage = packageName;
    }

    public synchronized String getExtraLocationControllerPackage() {
        return extraControllerPackage;
    }

    public synchronized void setExtraLocationControllerPackageEnabled(boolean enabled) {
        extraControllerEnabled = enabled;
    }

    public synchronized boolean isExtraLocationControllerPackageEnabled() {
        return extraControllerEnabled && extraControllerPackage != null;
    }

    // ---- internals ----

    private UnsupportedOperationException unsupported(String what, String why) {
        partialOnce("unsupported:" + what, what + ": " + why + " - UnsupportedOperationException");
        return new UnsupportedOperationException("location: " + what + " is not available here (" + why + ")");
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] location S2 Phase A - " + message);
    }

    /** Test hook: the providers the listeners, then the PendingIntents, are registered on (registration order). */
    List<String> registeredProviders() {
        List<String> out = new ArrayList<>();
        synchronized (listeners) {
            for (Map<String, Registration> m : listeners.values()) out.addAll(m.keySet());
        }
        synchronized (intents) {
            for (Map<String, Registration> m : intents.values()) out.addAll(m.keySet());
        }
        return out;
    }
}
