/*
 * LocationManagerAdapter.java
 *
 * ILocationManager adapter for the "location" service (Context.LOCATION_SERVICE).
 * AOSP serves it from LocationManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("location").  AOSP 17 creates
 * LocationManager with ServiceManager.getServiceOrThrow(Context.LOCATION_SERVICE)
 * (SystemServiceRegistry.java:697); while unrouted getSystemService returned null
 * and the apps died on it: perplexity (Mapbox LocationServiceImpl.<init>),
 * chachastation, donki and salaat (LocationManager casts).  R-ADP-053.
 *
 * S2 Phase A: LocationLogic answers as AOSP 17 LocationManagerService does on a
 * device with location OFF -- "passive", "network", "fused" and "gps" exist and
 * are disabled, network / fused / gps unbound -- with no GNSS HAL and no geocoder:
 * a degraded state until the OH Locator is bridged (Phase B).  This class is the
 * binder surface: it delivers what the logic decides (provider disabled at
 * registration, onLocation(null), onFlushComplete, onError(null)), gives AOSP's
 * constant answers where GNSS is absent, and runs the generated @EnforcePermission
 * helpers first, as LocationManagerService does (an in-process call never goes
 * through onTransact).
 *
 * Callbacks never run inside the binder call: LPM delivers to a caller in its own
 * process on FgThread (LPM:1101-1103, 1244-1246), and the callback interfaces are
 * oneway (ILocationListener / ILocationCallback / IGeocodeCallback.aidl:25), so a
 * remote caller gets them on another thread after the call returns.  Delivering
 * inline would run them while LocationManager.requestLocationUpdates still holds
 * sLocationListeners and before it records the transport (LocationManager.java:
 * 1587-1601).  Every delivery goes to one ordered background thread (CALLBACKS)
 * and runs only while its registration is current (LocationLogic tokens, one per
 * (callback, provider)) or the request is not cancelled (LPM:2032-2034), as
 * ListenerExecutor.java:113-127; an exception from a callback is logged, not
 * thrown (oneway: Binder.java:1371-1384).
 * Evidence: system-services bridge specification 2.2 and
 * s2-location/LOCATION-AOSP17.md (per-method AOSP table with cites).
 */
package adapter.location;

import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.Criteria;
import android.location.Geofence;
import android.location.GnssAntennaInfo;
import android.location.GnssCapabilities;
import android.location.GnssMeasurementCorrections;
import android.location.GnssMeasurementRequest;
import android.location.IGnssAntennaInfoListener;
import android.location.IGnssMeasurementsListener;
import android.location.IGnssNavigationMessageListener;
import android.location.IGnssNmeaListener;
import android.location.IGnssStatusListener;
import android.location.ILocationCallback;
import android.location.ILocationListener;
import android.location.ILocationManager;
import android.location.LastLocationRequest;
import android.location.Location;
import android.location.LocationManager;
import android.location.LocationRequest;
import android.location.LocationTime;
import android.location.provider.ForwardGeocodeRequest;
import android.location.provider.IGeocodeCallback;
import android.location.provider.IProviderRequestListener;
import android.location.provider.ProviderProperties;
import android.location.provider.ReverseGeocodeRequest;
import android.os.Binder;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.IBinder;
import android.os.ICancellationSignal;
import android.os.PackageTagsList;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import dalvik.system.VMRuntime;

import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

public final class LocationManagerAdapter extends ILocationManager.Stub {

    private static final String TAG = "OH_LocationAdapter";

    private static volatile LocationManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract (the system context exists first: @EnforcePermission). */
    public static LocationManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (LocationManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new LocationManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final LocationLogic mLogic = new LocationLogic(new AndroidHost());

    /** The callback thread (FgThread's role for an in-process caller): one thread, deliveries in order. */
    private static final Executor CALLBACKS = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "OH_LocationCallbacks");
        t.setDaemon(true);
        return t;
    });

    private interface Delivery {
        void run() throws RemoteException;
    }

    private LocationManagerAdapter() {
    }

    // ---- locations ----

    @Override
    public Location getLastLocation(String provider, LastLocationRequest request, String packageName, String attributionTag) {
        mLogic.getLastLocation(provider, packageName, request.isHiddenFromAppOps(), request.isAdasGnssBypass(),
                request.isLocationSettingsIgnored());
        return null;
    }

    @Override
    public ICancellationSignal getCurrentLocation(String provider, LocationRequest request, ILocationCallback callback,
            String packageName, String attributionTag, String listenerId) {
        validate(provider, request, packageName);
        mLogic.getCurrentLocation(provider, packageName);
        ICancellationSignal transport = CancellationSignal.createTransport();
        CancellationSignal cancel = CancellationSignal.fromTransport(transport);
        // LPM:2019-2030: never active -> deliverNull; a cancel before it removes the registration (LPM:2032-2034)
        post("getCurrentLocation", () -> {
            if (!cancel.isCanceled()) callback.onLocation(null);
        });
        return transport;
    }

    @Override
    public void registerLocationListener(String provider, LocationRequest request, ILocationListener listener,
            String packageName, String attributionTag, String listenerId) {
        validate(provider, request, packageName);
        IBinder key = listener.asBinder();
        LocationLogic.Registration reg = mLogic.registerListener(key, provider, packageName);
        post("registerLocationListener", () -> {
            if (mLogic.isCurrentListener(key, reg)) listener.onProviderEnabledChanged(provider, false);   // LPM:861-868
        });
    }

    @Override
    public void unregisterLocationListener(ILocationListener listener) {
        mLogic.unregisterListener(listener.asBinder());
    }

    @Override
    public void registerLocationPendingIntent(String provider, LocationRequest request, PendingIntent pendingIntent,
            String packageName, String attributionTag) {
        mLogic.checkPackage(packageName);
        mLogic.enforceCoarse(true);
        mLogic.checkPendingIntentRequest(request.isLowPower(), request.isHiddenFromAppOps(),
                request.isLocationSettingsIgnored(), !request.getWorkSource().isEmpty(), String.valueOf(request));
        validateRequest(provider, request);
        LocationLogic.Registration reg = mLogic.registerPendingIntent(pendingIntent, provider, packageName);
        post("registerLocationPendingIntent", () -> {
            if (mLogic.isCurrentPendingIntent(pendingIntent, reg)) {
                send(pendingIntent, new Intent().putExtra(LocationManager.KEY_PROVIDER_ENABLED, false));
            }
        });
    }

    @Override
    public void unregisterLocationPendingIntent(PendingIntent pendingIntent) {
        mLogic.unregisterPendingIntent(pendingIntent);
    }

    @Override
    public void requestListenerFlush(String provider, ILocationListener listener, int requestCode) {
        IBinder key = listener.asBinder();
        LocationLogic.Registration reg = mLogic.flushListener(provider, key);
        post("requestListenerFlush", () -> {
            if (mLogic.isCurrentListener(key, reg)) listener.onFlushComplete(requestCode);   // LPM:537-542
        });
    }

    @Override
    public void requestPendingIntentFlush(String provider, PendingIntent pendingIntent, int requestCode) {
        LocationLogic.Registration reg = mLogic.flushPendingIntent(provider, pendingIntent);
        post("requestPendingIntentFlush", () -> {
            if (mLogic.isCurrentPendingIntent(pendingIntent, reg)) {
                send(pendingIntent, new Intent().putExtra(LocationManager.KEY_FLUSH_COMPLETE, requestCode));
            }
        });
    }

    @Override
    public void injectLocation(Location location) {
        super.injectLocation_enforcePermission();
        mLogic.injectLocation(location.isComplete());
    }

    // ---- geofences, geocoding ----

    @Override
    public void requestGeofence(Geofence geofence, PendingIntent intent, String packageName, String attributionTag) {
        mLogic.requestGeofence(intent, packageName);
    }

    @Override
    public void removeGeofence(PendingIntent intent) {
        mLogic.removeGeofence(intent);
    }

    @Override
    public boolean isGeocodeAvailable() {
        return false;
    }

    @Override
    public void reverseGeocode(ReverseGeocodeRequest request, IGeocodeCallback callback) {
        mLogic.geocode(request.getCallingPackage(), request.getCallingUid());
        post("reverseGeocode", () -> callback.onError(null));   // LMS:1507-1514: no geocode provider
    }

    @Override
    public void forwardGeocode(ForwardGeocodeRequest request, IGeocodeCallback callback) {
        mLogic.geocode(request.getCallingPackage(), request.getCallingUid());
        post("forwardGeocode", () -> callback.onError(null));   // LMS:1507-1514: no geocode provider
    }

    // ---- GNSS: none on this device (LMS returns these when mGnssManagerService == null) ----

    @Override
    public GnssCapabilities getGnssCapabilities() {
        return new GnssCapabilities.Builder().build();
    }

    @Override
    public int getGnssYearOfHardware() {
        return 0;
    }

    @Override
    public String getGnssHardwareModelName() {
        return "";
    }

    @Override
    public List<GnssAntennaInfo> getGnssAntennaInfos() {
        return null;
    }

    @Override
    public void registerGnssStatusCallback(IGnssStatusListener callback, String packageName, String attributionTag, String listenerId) {
    }

    @Override
    public void unregisterGnssStatusCallback(IGnssStatusListener callback) {
    }

    @Override
    public void registerGnssNmeaCallback(IGnssNmeaListener callback, String packageName, String attributionTag, String listenerId) {
    }

    @Override
    public void unregisterGnssNmeaCallback(IGnssNmeaListener callback) {
    }

    @Override
    public void addGnssMeasurementsListener(GnssMeasurementRequest request, IGnssMeasurementsListener listener,
            String packageName, String attributionTag, String listenerId) {
    }

    @Override
    public void removeGnssMeasurementsListener(IGnssMeasurementsListener listener) {
    }

    @Override
    public void injectGnssMeasurementCorrections(GnssMeasurementCorrections corrections) {
    }

    @Override
    public void addGnssNavigationMessageListener(IGnssNavigationMessageListener listener, String packageName,
            String attributionTag, String listenerId) {
    }

    @Override
    public void removeGnssNavigationMessageListener(IGnssNavigationMessageListener listener) {
    }

    @Override
    public void addGnssAntennaInfoListener(IGnssAntennaInfoListener listener, String packageName, String attributionTag,
            String listenerId) {
    }

    @Override
    public void removeGnssAntennaInfoListener(IGnssAntennaInfoListener listener) {
    }

    @Override
    public int getGnssBatchSize() {
        return 0;
    }

    @Override
    public void startGnssBatch(long periodNanos, ILocationListener listener, String packageName, String attributionTag,
            String listenerId) {
        super.startGnssBatch_enforcePermission();
    }

    @Override
    public void flushGnssBatch() {
        super.flushGnssBatch_enforcePermission();
    }

    @Override
    public void stopGnssBatch() {
        super.stopGnssBatch_enforcePermission();
    }

    @Override
    public LocationTime getGnssTimeMillis() {
        return null;   // LMS:1888-1899: "gps" has no last location
    }

    // ---- provider requests (system) ----

    @Override
    public void addProviderRequestListener(IProviderRequestListener listener) {
        super.addProviderRequestListener_enforcePermission();
    }

    @Override
    public void removeProviderRequestListener(IProviderRequestListener listener) {
    }

    // ---- providers ----

    @Override
    public boolean hasProvider(String provider) {
        return mLogic.hasProvider(provider);
    }

    @Override
    public List<String> getAllProviders() {
        return mLogic.getAllProviders();
    }

    @Override
    public List<String> getProviders(Criteria criteria, boolean enabledOnly) {
        return mLogic.getProviders(criteria != null, enabledOnly);
    }

    @Override
    public String getBestProvider(Criteria criteria, boolean enabledOnly) {
        return mLogic.getBestProvider(criteria != null, enabledOnly);
    }

    @Override
    public ProviderProperties getProviderProperties(String provider) {
        if (!mLogic.providerPropertiesKnown(provider)) {
            return null;   // an unbound provider service has no properties (AbstractLocationProvider:72)
        }
        // PassiveLocationProvider (PLP:44-47): low power, fine accuracy, every requirement / support flag false
        return new ProviderProperties.Builder()
                .setPowerUsage(ProviderProperties.POWER_USAGE_LOW)
                .setAccuracy(ProviderProperties.ACCURACY_FINE)
                .build();
    }

    @Override
    public boolean isProviderPackage(String provider, String packageName, String attributionTag) {
        super.isProviderPackage_enforcePermission();
        return false;
    }

    @Override
    public List<String> getProviderPackages(String provider) {
        super.getProviderPackages_enforcePermission();
        return Collections.emptyList();
    }

    @Override
    public void setExtraLocationControllerPackage(String packageName) {
        super.setExtraLocationControllerPackage_enforcePermission();
        mLogic.setExtraLocationControllerPackage(packageName);
    }

    @Override
    public String getExtraLocationControllerPackage() {
        return mLogic.getExtraLocationControllerPackage();
    }

    @Override
    public void setExtraLocationControllerPackageEnabled(boolean enabled) {
        super.setExtraLocationControllerPackageEnabled_enforcePermission();
        mLogic.setExtraLocationControllerPackageEnabled(enabled);
    }

    @Override
    public boolean isExtraLocationControllerPackageEnabled() {
        return mLogic.isExtraLocationControllerPackageEnabled();
    }

    // ---- settings ----

    @Override
    public boolean isProviderEnabledForUser(String provider, int userId) {
        return mLogic.isProviderEnabledForUser(provider, userId);
    }

    @Override
    public boolean isLocationEnabledForUser(int userId) {
        return mLogic.isLocationEnabledForUser(userId);
    }

    @Override
    public void setLocationEnabledForUser(boolean enabled, int userId) {
        mLogic.setLocationEnabledForUser(enabled, userId);
    }

    @Override
    public boolean isAdasGnssLocationEnabledForUser(int userId) {
        return mLogic.isAdasGnssLocationEnabledForUser(userId);
    }

    @Override
    public void setAdasGnssLocationEnabledForUser(boolean enabled, int userId) {
        mLogic.setAdasGnssLocationEnabledForUser(enabled, userId);
    }

    @Override
    public boolean isAutomotiveGnssSuspended() {
        super.isAutomotiveGnssSuspended_enforcePermission();
        throw new IllegalStateException("isAutomotiveGnssSuspended only allowed on automotive devices");
    }

    @Override
    public void setAutomotiveGnssSuspended(boolean suspended) {
        super.setAutomotiveGnssSuspended_enforcePermission();
        throw new IllegalStateException("setAutomotiveGnssSuspended only allowed on automotive devices");
    }

    // ---- test providers, extra commands, allowlists ----

    @Override
    public void addTestProvider(String name, ProviderProperties properties, List<String> locationTags,
            String packageName, String attributionTag) {
        mLogic.testProvider("addTestProvider", packageName);
    }

    @Override
    public void removeTestProvider(String provider, String packageName, String attributionTag) {
        mLogic.testProvider("removeTestProvider", packageName);
    }

    @Override
    public void setTestProviderLocation(String provider, Location location, String packageName, String attributionTag) {
        mLogic.testProvider("setTestProviderLocation", packageName);
    }

    @Override
    public void setTestProviderEnabled(String provider, boolean enabled, String packageName, String attributionTag) {
        mLogic.testProvider("setTestProviderEnabled", packageName);
    }

    @Override
    public void sendExtraCommand(String provider, String command, Bundle extras) {
        mLogic.sendExtraCommand(provider, command);
    }

    @Override
    public String[] getBackgroundThrottlingWhitelist() {
        mLogic.allowlistsUnread();
        return new String[0];
    }

    @Override
    public PackageTagsList getIgnoreSettingsAllowlist() {
        mLogic.allowlistsUnread();
        return new PackageTagsList.Builder().build();
    }

    @Override
    public PackageTagsList getAdasAllowlist() {
        mLogic.enforceReadBypassAllowlist();
        return new PackageTagsList.Builder().build();
    }

    // ------------------------------------------------------------------

    /** Identity, permission, then LMS.validateLocationRequest's checks (LMS:872-936). */
    private void validate(String provider, LocationRequest request, String packageName) {
        mLogic.checkPackage(packageName);
        mLogic.enforceCoarse(true);
        validateRequest(provider, request);
    }

    private void validateRequest(String provider, LocationRequest request) {
        mLogic.validateRequest(provider, !request.getWorkSource().isEmpty(), request.isLowPower(),
                request.isHiddenFromAppOps(), request.isAdasGnssBypass(), request.isLocationSettingsIgnored());
    }

    /**
     * Runs d on CALLBACKS, after the binder call returns.  A RemoteException is logged (LMS ignores a dead
     * client).  A RuntimeException thrown by the callback is logged and swallowed, never crashing the app: for an
     * app the callbacks are oneway binder calls, and Binder.execTransactInternal logs a oneway call's
     * RuntimeException and drops it (Binder.java:1371-1384).
     */
    private static void post(String what, Delivery d) {
        CALLBACKS.execute(() -> {
            try {
                d.run();
            } catch (RemoteException e) {
                AdapterLog.w(TAG, what + ": callback failed: " + e);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, what + ": caught a RuntimeException from the callback", e);
            }
        });
    }

    private static void send(PendingIntent pi, Intent fill) {
        try {
            pi.send(context(), 0, fill);
        } catch (PendingIntent.CanceledException e) {
            AdapterLog.w(TAG, "location PendingIntent cancelled: " + e);
        }
    }

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    private static final class AndroidHost implements LocationLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int userId() {
            return UserHandle.myUserId();
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException((message != null ? message + ": " : "") + "requires " + permission
                        + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public int packageUid(String packageName) {
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean noteMockLocation(String packageName) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(packageName + " from uid " + Binder.getCallingUid()
                        + " not allowed to perform MOCK_LOCATION");
            }
            // the throwing form, as LMS (SystemAppOpsHelper.noteOp -> AppOpsManager.noteOp): errored throws
            return ctx.getSystemService(AppOpsManager.class).noteOp(AppOpsManager.OPSTR_MOCK_LOCATION,
                    Binder.getCallingUid(), packageName, null, null) == AppOpsManager.MODE_ALLOWED;
        }

        @Override
        public int targetSdkVersion() {
            // the caller is this process: its target SDK, set at bindApplication (as Compatibility reads it)
            return VMRuntime.getRuntime().getTargetSdkVersion();
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, message);
        }
    }
}
