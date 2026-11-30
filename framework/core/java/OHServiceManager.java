/*
 * OHServiceManager.java
 *
 * Real-routed adapter implementation of android.os.IServiceManager.
 * Replaces the Proxy.newProxyInstance hack (which spins indefinitely under
 * init service due to ART class generation issue with multi-interface Proxy
 * over @hide AIDL types).
 *
 * Routing strategy (per 2026-04-28 user feedback):
 *   - getService("connectivity") → null    (stub, OH has no analog, harmless skip in handleBindApplication)
 *   - getService("display")      → null    (stub for now; real OH IDisplayManagerSAID route TBD)
 *   - other names                → null    (default stub)
 *   - non-getService methods     → safe defaults (empty arrays, false, no-op)
 *
 * Future: route specific service names to OH SystemAbilityManager via JNI:
 *     adapter.core.OHEnvironment.nativeGetOHSystemAbility(int saId).  Per
 *     "feedback_blame_adapter_first" rule we adapt at the IPC interface,
 *     never modify android.os.ServiceManager itself.
 */
package adapter.core;

import android.os.IBinder;
import android.os.IServiceManager;
import android.os.IServiceCallback;
import android.os.IClientCallback;
import android.os.RemoteException;
import android.os.ConnectionInfo;
import android.os.ServiceDebugInfo;

public final class OHServiceManager extends IServiceManager.Stub {

    private static final String TAG = "OHServiceManager";

    public OHServiceManager() {
        System.err.println("[" + TAG + "] instantiated (real-routed adapter, not Proxy)");
    }

    // --- Service lookup ---

    @Override
    public IBinder getService(String name) throws RemoteException {
        IBinder b = lookupAdapter(name);
        if (b != null) {
            System.err.println("[" + TAG + "] getService(\"" + name + "\") → adapter (real-routed)");
            return b;
        }
        // Track per-service stub status for the inventory.  Once a service
        // has a real adapter, add it to lookupAdapter() switch below.
        // Production HelloWorld currently hits 4 stub services:
        //   connectivity        — Network state queries (low priority for HelloWorld)
        //   network_management  — Same family
        //   content_capture     — View tree capture (analytics, low priority)
        //   game                — Game mode (low priority)
        // Future P3: each requires real OH IPC bridge to corresponding OH SA.
        System.err.println("[" + TAG + "] getService(\"" + name + "\") → null (stub — see doc/shortcuts_inventory.html#chC)");
        return null;
    }

    @Override
    public IBinder checkService(String name) throws RemoteException {
        return lookupAdapter(name);
    }

    /**
     * Returns the adapter IBinder for service names that have a real OH route,
     * or null if no adapter exists yet.  Wired services are real adapters that
     * bridge to OH inner_api via JNI — not stubs.  Add new entries here when a
     * real adapter ships.
     *
     * 2026-04-29 (post-B.29): per feedback.txt line 4, ServiceManager 真适配
     * 扩展.  Wire all 4 core Adapters that already extend IXxx.Stub via
     * Reflection so OHServiceManager doesn't have a hard compile-time dep on
     * adapter.activity.* / adapter.window.* / adapter.packagemanager.* (which
     * live in oh-adapter-framework.jar, not in core / not always loaded
     * depending on caller).  Adapter classes are loaded by the same
     * PathClassLoader that loaded OHServiceManager so reflection lookup is
     * cheap (one Class.forName + getMethod cache miss on first call).
     *
     * Per feedback.txt line 12, services with no OH analog (connectivity /
     * network_management / content_capture / game) explicitly return null
     * here.  Framework code that tries getService(CONNECTIVITY_SERVICE) on
     * Hello World path is expected to handle null gracefully (boot-path
     * skips for these are登记 in shortcuts_inventory.html#chC).
     */
    private static IBinder lookupAdapter(String name) {
        if (name == null) return null;
        switch (name) {
            case "activity":
                return getAdapterBinder("adapter.activity.ActivityManagerAdapter");
            case "activity_task":
                return getAdapterBinder("adapter.activity.ActivityTaskManagerAdapter");
            case "package":
                return getAdapterBinder("adapter.packagemanager.PackageManagerAdapter");
            case "permissionmgr":
                return adapter.packagemanager.PermissionManagerAdapter.getInstance().asBinder();
            case "window":
                return getAdapterBinder("adapter.window.WindowManagerAdapter");
            case "display":
                return adapter.window.DisplayManagerAdapter.getInstance().asBinder();
            // 2026-04-30 G2.9: input_method real-routed via InputMethodManagerAdapter
            // returning NO_IME baseline. Editor / TextView startup paths require
            // a non-null IInputMethodManager binder or AOSP IMM throws
            // IllegalStateException("IInputMethodManager is not available").
            // See doc/window_manager_ipc_adapter_design.html §5.
            case "input_method":
                return adapter.window.InputMethodManagerAdapter.getInstance().asBinder();
            // Android SystemServer normally publishes WebViewUpdateService.
            // OHOS has no Android SystemServer, so expose the explicitly
            // configured AOSP provider at this service boundary. WebViewFactory
            // itself remains untouched and performs its normal verification,
            // context creation, native load, and provider instantiation.
            case "webviewupdate":
                return WebViewUpdateServiceAdapter.isAvailable()
                        ? WebViewUpdateServiceAdapter.getInstance().asBinder()
                        : null;
            // Real-routed: OH manages the radio/Wi-Fi itself, so the platform does
            // have connectivity -- only the Android-shaped answer was missing. While
            // this returned null, ConnectivityFrameworkInitializer built a
            // ConnectivityManager whose every reachability query failed, so Toutiao
            // decided it was offline and rendered "network unavailable" on every page
            // WITHOUT issuing a single request (observed: 19 socket fds, zero
            // established TCP connections, while the device pinged out normally).
            case "connectivity":
                return ConnectivityManagerAdapter.getBinder();
            // Real-shaped, switched off: without a binder here getSystemService
            // returns null and apps that never null-check LocationManager crash
            // before first frame (McDonald's, AnalyticsHelper on splash).
            case "location":
                return LocationManagerAdapter.getBinder();
            // No OH service to route to, and a null manager throws in Kotlin callers
            // (`as UiModeManager`): answered in process, see LocalServiceBinders.
            case "uimode":
            case "power":
            case "thermalservice":
            case "alarm":
            case "clipboard":
            case "account":
            // A manager an app dereferences without checking. getSystemService returns null when
            // the fetcher cannot find these, and the NPE lands wherever the app first touched it:
            // OONI Probe in its Application constructor, NewPipe starting its main activity.
            case "audio":
            case "appops":
            case "locale":
            case "batterystats":
            case "batteryproperties":
            // Their managers are dereferenced inside the framework itself:
            // AppWidgetManager.getInstance (Catima's widget refresh in onResume) and
            // PowerManager.isIgnoringBatteryOptimizations (DAVx5's intro).
            case "appwidget":
            case "deviceidle":
            // SearchManager's fetcher requires "search" (Catima); Aurora Store dereferences
            // DomainVerificationManager.
            case "search":
            case "domain_verification":
            // RoleManager's constructor requires it; Fossify Messages asks whether it holds the
            // SMS role before its first screen.
            case "role":
            // The Play Store requires a RollbackManager ("Android is missing rollback service" from
            // its main thread ended its process once its :background process answered); no rollbacks.
            case "rollback":
            // Play services casts SafetyCenterManager non-null and asks whether it is enabled; it is not.
            case "safety_center":
            // Settings.System.getConfiguration reads the user's grammatical gender from this manager
            // (Google's sign-in screens ask); none is set.
            case "grammatical_inflection":
            // WallpaperManager's globals dereference the service (Retro Music); Kotlin casts the
            // WifiManager non-null (openHAB).
            case "wallpaper":
            case "wifi":
            // MediaRouter registers its client with the service in its constructor (RadioDroid).
            case "media_router":
            // KeyguardManager's constructor requires the trust service (Nextcloud Talk casts the
            // manager non-null).
            case "trust":
            // ContentResolver.getPersistedUriPermissions goes straight to it (Fossify Voice
            // Recorder; Voice logged the same null).
            case "uri_grants":
            // TrafficStats.init needs NetworkStatsManager's service (Waze, Shazam); TelephonyManager
            // .listen needs the registry (Waze).
            case "netstats":
            case "telephony.registry":
            // CameraX casts DevicePolicyManager non-null to ask whether the camera is disabled
            // (FairScan); Obtainium, Termux and others ask about device and profile owners.
            case "device_policy":
            // NsdManager's constructor connects to the service and throws without it (Internet
            // Radio's FCast discoverer, at process start).
            case "servicediscovery":
            // Their fetchers require the binder, so the manager was null: linphone asks for its
            // standby bucket while it starts; USB and storage-stats callers in 26 and 18 apps.
            case "usagestats":
            case "usb":
            case "storagestats":
            // BluetoothAdapter, present and off (aat, Beatbridge used a null adapter unchecked).
            case "bluetooth_manager":
            // Build.getSerial asks it, and dereferenced a null one (wormhole2's device-info plugin).
            case "device_identifiers":
            // LauncherApps' profiles and activity list (the launchers: cclauncher dereferenced a null
            // one in getUserProfiles; clauncher, gadgetbridge and kdeconnect list activities).
            case "launcherapps":
            // VpnService fetches it itself (prepare, establish); a null one threw in socks5's onCreate.
            case "vpn_management":
            // Android's camera service over OH's cameras (OhCameraService).
            case "media.camera":
            // TileService.requestListeningState reaches it through StatusBarManager (Chrono's timer).
            case "statusbar":
            // Adobe Reader casts RestrictionsManager non-null in Application.onCreate.
            case "restrictions":
            // androidx.slice's provider and Calendar's Application.onCreate; see LocalServiceBinders.
            case "slice":
            case "crossprofileapps":
            // PermissionCheckerManager's constructor requires it. A content provider asks it about a
            // caller of another uid, which a provider served to an app over a Play channel has:
            // without it every such query died with a NullPointerException in the provider's process.
            case "permission_checker":
            // statsd, which Android always runs. Play services' metrics init (run as the system user) calls
            // StatsManager.removeConfig, which uses the service without a null check: null killed its main process.
            case "statsmanager":
            // Tethering, which Android always runs (as a module): a device without it answers "unsupported".
            case "tethering":
                return LocalServiceBinders.get(name);
            // Explicit stub-null whitelist (feedback.txt line 12): services
            // for which OH has no analog and HelloWorld path tolerates null.
            case "network_management":
            case "content_capture":
            case "game":
                return null;
            default:
                return null;
        }
    }

    /**
     * Reflectively load Adapter class + invoke getInstance() + asBinder().
     * Returns null on any failure so framework code falls through to its
     * null-handling path.  Each Adapter caches its singleton internally so
     * subsequent calls are cheap field reads after the first reflection.
     */
    private static IBinder getAdapterBinder(String fqcn) {
        try {
            Class<?> cls = Class.forName(fqcn);
            Object inst = cls.getMethod("getInstance").invoke(null);
            return ((android.os.IBinder) inst);
        } catch (Throwable t) {
            System.err.println("[" + TAG + "] getAdapterBinder(" + fqcn + ") FAIL: " + t);
            return null;
        }
    }

    @Override
    public void addService(String name, IBinder service, boolean allowIsolated, int dumpPriority)
            throws RemoteException {
        // No-op: adapter does not register services with OH SAM via this path.
        System.err.println("[" + TAG + "] addService(\"" + name + "\") ignored");
    }

    @Override
    public String[] listServices(int dumpPriority) throws RemoteException {
        return new String[0];
    }

    @Override
    public void registerForNotifications(String name, IServiceCallback callback)
            throws RemoteException {
        // No-op
    }

    @Override
    public void unregisterForNotifications(String name, IServiceCallback callback)
            throws RemoteException {
        // No-op
    }

    @Override
    public boolean isDeclared(String name) throws RemoteException {
        return false;
    }

    @Override
    public String[] getDeclaredInstances(String iface) throws RemoteException {
        return new String[0];
    }

    @Override
    public String updatableViaApex(String name) throws RemoteException {
        return null;
    }

    @Override
    public String[] getUpdatableNames(String apexName) throws RemoteException {
        return new String[0];
    }

    @Override
    public ConnectionInfo getConnectionInfo(String name) throws RemoteException {
        return null;
    }

    @Override
    public void registerClientCallback(String name, IBinder service, IClientCallback callback)
            throws RemoteException {
        // No-op
    }

    @Override
    public void tryUnregisterService(String name, IBinder service) throws RemoteException {
        // No-op
    }

    @Override
    public ServiceDebugInfo[] getServiceDebugInfo() throws RemoteException {
        return new ServiceDebugInfo[0];
    }
}
