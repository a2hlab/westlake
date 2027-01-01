/*
 * OHServiceManager.java
 *
 * Real-routed adapter implementation of android.os.IServiceManager.
 * Replaces the Proxy.newProxyInstance hack (which spins indefinitely under
 * init service due to ART class generation issue with multi-interface Proxy
 * over @hide AIDL types).
 *
 * Routing strategy (per 2026-04-28 user feedback):
 *   - getService("connectivity") → ConnectivityManagerAdapter (OH netmanager_base, SA 1151)
 *   - getService("display")      → DisplayManagerAdapter (null only while the system context
 *                                  is being bootstrapped, see OHEnvironment.ensureSystemContext)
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
        // Log, not System.err: app-process fd 2 is /dev/null in direction 2
        // (debug report P5-10); android.util.Log reaches hilog via the
        // impersonated liblog.
        AdapterLog.i(TAG, "instantiated (real-routed adapter; installed by OhZygoteConnection, impl plan 6.9)");
    }

    // --- Service lookup ---

    @Override
    public IBinder getService(String name) throws RemoteException {
        IBinder b = lookupAdapter(name);
        if (b != null) {
            AdapterLog.i(TAG, "getService(\"" + name + "\") -> adapter (real-routed)");
            return b;
        }
        // Track per-service status.  Once a service has a real adapter, add it
        // to lookupAdapter() switch below.  Known unrouted names
        // (no OH analog established by source reading — connectivity sat here
        // for months before netmanager_base was checked and found to cover it):
        //   network_management  — netd-level interface control
        //   content_capture     — View tree capture (analytics, low priority)
        //   game                — Game mode (low priority)
        AdapterLog.w(TAG, "getService(\"" + name + "\") -> null (no adapter route)");
        return null;
    }

    @Override
    public IBinder checkService(String name) throws RemoteException {
        return lookupAdapter(name);
    }

    /**
     * AOSP 17 (R-036): ServiceManager.rawGetService / checkService now call
     * getService2 / checkService2 and read
     * .getServiceWithMetadata().service, so EVERY service lookup in the app
     * process goes through these two.  Always the serviceWithMetadata arm
     * (getServiceWithMetadata() throws on the accessor arm); a missing route is
     * that arm with a null binder, as servicemanager answers.
     */
    @Override
    public android.os.Service getService2(String name) throws RemoteException {
        return wrapService(getService(name));
    }

    @Override
    public android.os.Service checkService2(String name) throws RemoteException {
        return wrapService(checkService(name));
    }

    private static android.os.Service wrapService(IBinder binder) {
        android.os.ServiceWithMetadata swm = new android.os.ServiceWithMetadata();
        swm.service = binder;
        swm.isLazyService = false;
        return android.os.Service.serviceWithMetadata(swm);
    }

    /**
     * [PARTIAL] checkServiceAccess - servicemanager's SELinux check made on
     * behalf of another process ("find" / "list" / "add").  There is no SELinux
     * service policy in this in-process manager: "find" is allowed exactly for
     * routed names, "list" always, "add" never (an app cannot register a
     * system service here).
     */
    @Override
    public boolean checkServiceAccess(IServiceManager.CallerContext callerCtx, String name,
            String permission) throws RemoteException {
        boolean allowed;
        if ("find".equals(permission)) {
            allowed = lookupAdapter(name) != null;
        } else if ("list".equals(permission)) {
            allowed = true;
        } else {
            allowed = false;
        }
        AdapterLog.partial(TAG, "checkServiceAccess " + permission + " \"" + name + "\" -> "
                + allowed + " (no SELinux service policy in-process)");
        return allowed;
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
     * Per feedback.txt line 12, services with no OH analog
     * (network_management / content_capture / game) explicitly return null
     * here; framework code on the boot path is expected to handle that null
     * gracefully (登记 in shortcuts_inventory.html#chC).  Note "no OH analog"
     * must be established by reading the OH source, not assumed: connectivity
     * sat on that list for months before netmanager_base was checked and found
     * to cover it in full.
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
            case "window":
                return getAdapterBinder("adapter.window.WindowManagerAdapter");
            // display / input_method go through the same reflective path as
            // every other route — the direct adapter.window.* references that
            // used to sit here contradicted this class's own no-hard-dep rule
            // (header note) and widened the BCP compile-time dependency face.
            case "display":
                // While OHEnvironment.ensureSystemContext() builds the system
                // context on this thread, answer null exactly like AOSP before the
                // display service is registered; constructing DisplayManagerAdapter
                // here would need that same context (Stub() -> currentSystemContext).
                if (Boolean.TRUE.equals(OHEnvironment.sSystemContextBootstrap.get())) {
                    AdapterLog.i(TAG, "getService(\"display\") -> null during system context bootstrap");
                    return null;
                }
                return getAdapterBinder("adapter.window.DisplayManagerAdapter");
            // 2026-04-30 G2.9: input_method real-routed via InputMethodManagerAdapter
            // returning NO_IME baseline. Editor / TextView startup paths require
            // a non-null IInputMethodManager binder or AOSP IMM throws
            // IllegalStateException("IInputMethodManager is not available").
            case "input_method":
                return getAdapterBinder("adapter.window.InputMethodManagerAdapter");
            // 2026-06-24: storage ("mount") real-routed via StorageManagerAdapter.
            // android.app.NativeActivity.onCreate -> getObbDir()/getExternalFilesDir(null)
            // -> StorageManager.getVolumeList() -> IStorageManager requires a non-null
            // "mount" binder (else NPE at NativeActivity.java:171).  Adapter returns a
            // single primary emulated volume rooted at the app's real OH sandbox dir.
            // See doc/design/sub-service/Storage_Manager_Adapter_design.html.
            case "mount":
                return getAdapterBinder("adapter.storage.StorageManagerAdapter");
            // 2026-11-19 (fix/storagestats, R-ADP-082): Context.STORAGE_STATS_SERVICE.  The fetcher calls
            // getServiceOrThrow("storagestats"); unrouted, getSystemService(StorageStatsManager) was null (Signal
            // DiskUtil.getAvailableSpace NPE, LINE MAN startup cast).  AOSP 17 StorageStatsService answers for an
            // ordinary app on a device with only the private internal volume and no installd
            // (doc/design/sub-service/storagestats_adapter_design_v3.html).
            case "storagestats":
                return getAdapterBinder("adapter.storage.StorageStatsAdapter");
            // 2026-07-01: user ("user") real-routed via UserManagerAdapter.
            // ContextImpl.getSharedPreferences (ContextImpl.java:599-602) ->
            // getSystemService(UserManager.class).isUserUnlockingOrUnlocked() requires
            // a non-null "user" binder (else NPE at app startup — org.fossify.gallery).
            // Adapter returns single-user always-unlocked real values (OH device model).
            // See doc/design/sub-service/UserManager_Adapter_design.html.
            case "user":
                return getAdapterBinder("adapter.user.UserManagerAdapter");
            // 2026-07-02: jobscheduler ("jobscheduler") real-routed via
            // JobSchedulerAdapter.  The real AOSP
            // JobSchedulerFrameworkInitializer.registerServiceWrappers() fetcher
            // (un-stubbed by deleting the mainline no-op stub) resolves the
            // JobScheduler binder via ServiceManager.getServiceOrThrow("jobscheduler")
            // (SystemServiceRegistry.registerContextAwareService).  OH has no
            // JobSchedulerService binder, so without this route getServiceOrThrow
            // returns null and org.fossify.gallery NPEs at
            // JobScheduler.getAllPendingJobs() on startup.  Adapter bridges to OH
            // WorkScheduler (SA 1904).
            // See doc/design/sub-service/JobScheduler_Adapter_design.html.
            case "jobscheduler":
                return getAdapterBinder("adapter.jobscheduler.JobSchedulerAdapter");
            case "auth":
                return getAdapterBinder("adapter.gms.NoHardwareAuthServiceAdapter");
            case "biometric":
                return getAdapterBinder("adapter.biometrics.BiometricServiceAdapter");
            case "media_metrics":
                return getAdapterBinder("adapter.media.MediaMetricsManagerAdapter");
            case "vpn_management":
                return getAdapterBinder("adapter.connectivity.VpnManagerAdapter");
            // 2026-07-02: appops ("appops") real-routed via AppOpsManagerAdapter.
            // SystemServiceRegistry's APP_OPS_SERVICE fetcher (SystemServiceRegistry
            // .java:813-819) resolves the binder via getServiceOrThrow("appops");
            // without this route getSystemService(AppOpsManager.class) is null and
            // org.fossify.gallery MainActivity.refreshMenuItems NPEs on checkOpNoThrow.
            // Adapter bridges AppOps -> OH access_token (AccessTokenKit gating +
            // PrivacyKit accounting).
            // See doc/design/sub-service/AppOps_Adapter_design.html.
            case "appops":
                return getAdapterBinder("adapter.appops.AppOpsManagerAdapter");
            // 2026-09-18 audio A2: IAudioService (AudioManager.getService /
            // PlayerBase.getService) -> in-process AudioServiceAdapter; replaces the
            // reflect.Proxy default-value stub the zygote used to stamp
            // (audio_adapter_design_v2.html 2.2 / 5.4).
            case "audio":
                return getAdapterBinder("adapter.audio.AudioServiceAdapter");
            case "bluetooth_manager":
                return getAdapterBinder("adapter.bluetooth.BluetoothManagerAdapter");
            // 2026-09-23 camera C-1: "media.camera" -> CameraServiceAdapter.
            // camera2 is reachable from here at all because its whole service
            // face is a JAVA binder: CameraManagerGlobal looks the name up via
            // ServiceManager and casts it with ICameraService.Stub.asInterface,
            // and the device handle it gets back (ICameraDeviceUser) is a Java
            // binder too.  A null here made CameraManager log "Camera service is
            // unavailable" and every App see a device with no cameras.
            // Stage C-1 answers enumeration + characteristics from OH
            // camera_service (SA 3008); device open / session / streams report
            // ERROR_* until C-2/C-3.
            // See doc/design/core-service/camera_adapter_design.html.
            case "media.camera":
                return getAdapterBinder("adapter.camera.CameraServiceAdapter");
            // 2026-07-23: connectivity ("connectivity") real-routed via
            // ConnectivityManagerAdapter.  ConnectivityFrameworkInitializer
            // .registerServiceWrappers() resolves the binder with
            // getServiceOrThrow("connectivity") and feeds it to
            // IConnectivityManager.Stub.asInterface; a null binder made
            // getSystemService(CONNECTIVITY_SERVICE) return null, which a
            // networked app either NPEs on or silently reads as "device is
            // offline" (今日头条 TTNet).  The stub-null comment below used to
            // cover this service claiming OH had no analog -- reading
            // foundation/communication/netmanager_base disproved it:
            // NetConnClient (SA 1151) covers the queries and its
            // INetConnCallback maps ~1:1 onto Android's CALLBACK_*.
            // See doc/design/sub-service/ConnectivityManager_Adapter_design.html.
            case "connectivity":
                return getAdapterBinder("adapter.connectivity.ConnectivityManagerAdapter");
            // 2026-11-17 (fix/netstats, R-ADP-051): "netstats" real-routed to the
            // in-process NetworkStatsAdapter.  TrafficStats.init (ActivityThread
            // .handleBindApplication) takes this binder from NetworkStatsManager;
            // unrouted, every TrafficStats counter read threw "TrafficStats not
            // initialized" (clean.master, fancyclean, discord, sharechat).  Phase A
            // answers NetworkStatsService's "kernel stat unavailable" values
            // (counters UNSUPPORTED); see NetStatsLogic.
            case "netstats":
                return getAdapterBinder("adapter.netstats.NetworkStatsAdapter");
            // 2026-11-17 (fix/locale, R-ADP-052): "locale" real-routed to the in-process
            // LocaleManagerAdapter.  LocaleManager comes from getServiceOrThrow
            // (SystemServiceRegistry.java:1743); unrouted, getSystemService(LOCALE_SERVICE)
            // was null and yandex taxi / viber / hermes / paypal / disney died on it.
            // AOSP LocaleManagerService semantics for this package; see LocaleLogic.
            case "locale":
                return getAdapterBinder("adapter.locale.LocaleManagerAdapter");
            // 2026-11-17 (fix/location, R-ADP-053): "location" real-routed to the in-process
            // LocationManagerAdapter.  LocationManager comes from getServiceOrThrow
            // (SystemServiceRegistry.java:697); unrouted, getSystemService(LOCATION_SERVICE) was
            // null and perplexity (Mapbox) / chachastation / donki / salaat died on it.  Phase A:
            // AOSP's answers for location OFF, passive only, no GNSS / geocoder (LocationLogic).
            case "location":
                return getAdapterBinder("adapter.location.LocationManagerAdapter");
            // 2026-11-17 (fix/account, R-ADP-054): "account" real-routed to the in-process
            // AccountManagerAdapter.  AccountManager has no null guard (SystemServiceRegistry.java:
            // 406-413); unrouted, getSystemService(ACCOUNT_SERVICE) was null and GitHub / Google
            // Authenticator / YouTube Studio / Truecaller died on it.  AOSP AccountManagerService
            // semantics for this app's own store and authenticators (AccountLogic).
            case "account":
                return getAdapterBinder("adapter.account.AccountManagerAdapter");
            // 2026-11-17 (fix/alarm-trust-s5, S5): "alarm" real-routed to the in-process
            // AlarmManagerAdapter.  AlarmManager comes from getServiceOrThrow (SystemServiceRegistry
            // ALARM_SERVICE fetcher); unrouted, getSystemService(ALARM_SERVICE) was null and zenly /
            // bptracker (AlarmManager.cancel) and chattranslator (a cast) died on it.  AOSP
            // AlarmManagerService semantics for this package; alarms live as long as the process
            // (AlarmLogic, doc/design/sub-service/alarm_adapter_design_v3.html).
            case "alarm":
                return getAdapterBinder("adapter.alarm.AlarmManagerAdapter");
            // 2026-08-18: content ("content") real-routed via ContentServiceAdapter.
            // ContentResolver.getContentService() (ContentResolver.java:3929-3936)
            // resolves this binder and caches it; ALL 37 of ContentResolver's
            // getContentService() call sites dereference it without a null check
            // (catch blocks only rethrowFromSystemServer).  A null here crashed
            // Toutiao with an NPE at registerContentObserver (ContentResolver
            // .java:2676, AudioDataManager.<init> on the main thread) -- and that
            // crash put the app into its crash-protect mode whose hook chain then
            // broke every subsequent launch.  Adapter: real in-process observer
            // registry (AOSP ObserverNode semantics), honest sync-off for the
            // sync surface.
            // See doc/design/sub-service/content_service_adapter_design_v2.html.
            case "content":
                return getAdapterBinder("adapter.contentprovider.ContentServiceAdapter");
            // 2026-09-08: power ("power") real-routed via PowerManagerAdapter.
            // SystemServiceRegistry's POWER_SERVICE fetcher resolves the binder
            // with getServiceOrThrow("power") and hands it to
            // IPowerManager.Stub.asInterface; a null binder makes
            // getSystemService(PowerManager.class) throw, which kills every
            // newWakeLock() / isInteractive() call site in an app.  Adapter
            // bridges to OH PowerMgrClient / RunningLock (SA 3301):
            // wake locks, screen interactivity, standby and power mode are real
            // IPC; privileged transitions (wakeUp / goToSleep / reboot /
            // shutdown / userActivity) are really issued and OH's refusal is
            // reported as SecurityException, matching AOSP's own answer for an
            // app without DEVICE_POWER.
            // See doc/design/sub-service/power_manager_adapter_design_v2.html.
            case "power":
                return getAdapterBinder("adapter.power.PowerManagerAdapter");
            // 2026-09-08: thermalservice ("thermalservice") real-routed via
            // ThermalManagerAdapter.  This is NOT an independent feature: the
            // POWER_SERVICE fetcher in SystemServiceRegistry does TWO
            // getServiceOrThrow calls -- "power" and "thermalservice" -- and
            // feeds both to the PowerManager constructor.  While thermalservice
            // was unrouted the second call threw ServiceNotFoundException, the
            // CachedServiceFetcher swallowed it, and getSystemService(
            // POWER_SERVICE) returned null for every app, with only a
            // "No service published for: thermalservice" line to say why.
            // Adapter bridges to OH ThermalMgrClient: thermal level, sensor
            // temperatures and both listener families are real IPC; cooling
            // devices and thermal headroom have no OH equivalent and return
            // empty / NaN honestly.
            // See doc/design/sub-service/thermal_service_adapter_design.html.
            case "thermalservice":
                return getAdapterBinder("adapter.thermal.ThermalManagerAdapter");
            // 2026-11-17 (fix/deviceidle): Context.DEVICE_IDLE_CONTROLLER.
            // JobSchedulerFrameworkInitializer wraps this binder in
            // DeviceIdleManager, and PowerExemptionManager / Power-
            // WhitelistManager take their service from it; while unrouted,
            // PowerExemptionManager.<init> threw NullPointerException, so any
            // PowerManager.isIgnoringBatteryOptimizations() crashed the app
            // (Zello, Patreon).  The adapter runs AOSP DeviceIdleController's
            // allowlist logic in-process over sysconfig; the OH standby
            // service refuses non-system HAP callers, see
            // doc/design/sub-service/deviceidle_adapter_design_v3.html.
            case "deviceidle":
                return getAdapterBinder("adapter.deviceidle.DeviceIdleControllerAdapter");
            // 2026-11-17: uimode real-routed to the in-process
            // UiModeManagerAdapter.  AOSP 17 UiModeManager(Context) calls
            // ServiceManager.getServiceOrThrow("uimode"); while unrouted
            // getSystemService(UI_MODE_SERVICE) was null, so WebView died in
            // AwContents.<init> (getContrast) and giffgaff / Reader on the null
            // manager.  AOSP UiModeManagerService logic over the OH colorMode,
            // device type and ui_appearance dark mode settings, see
            // doc/design/sub-service/uimode_adapter_design_v3.html.
            case "uimode":
                return getAdapterBinder("adapter.uimode.UiModeManagerAdapter");
            // 2026-11-17 (fix/alarm-trust-s5, S5): "trust" real-routed to the in-process
            // TrustManagerAdapter.  KeyguardManager's constructor and the TRUST_SERVICE fetcher call
            // getServiceOrThrow("trust"); unrouted, getSystemService(KEYGUARD_SERVICE) was null and
            // phonetracker (a KeyguardManager cast in Application.onCreate) died on it.  AOSP
            // TrustManagerService semantics over the OH ScreenLock SA (TrustLogic,
            // doc/design/sub-service/trust_adapter_design_v3.html).
            case "trust":
                return getAdapterBinder("adapter.trust.TrustManagerAdapter");
            // 2026-11-17 (fix/shortcut-s4, S4): Context.SHORTCUT_SERVICE.
            // SystemServiceRegistry builds ShortcutManager from
            // ServiceManager.getServiceOrThrow("shortcut"); while unrouted
            // getSystemService(SHORTCUT_SERVICE) was null and play-services-games
            // (getDynamicShortcuts) and a Cocos game (isRequestPinShortcutSupported
            // in Activity.onCreate) died on the null manager.  AOSP 17
            // ShortcutService publisher logic in the app process, store in the
            // app's data dir; no Android launcher, so pin requests answer
            // "unsupported" as AOSP does without one.  See
            // doc/design/sub-service/shortcut_adapter_design_v3.html.
            case "shortcut":
                return getAdapterBinder("adapter.shortcut.ShortcutServiceAdapter");
            // 2026-11-17 (fix/media-session, M1): Context.MEDIA_SESSION_SERVICE.
            // MediaSessionManager takes this binder from MediaServiceManager's
            // registerer; while unrouted its mService was null and every
            // `new MediaSession(...)` (framework, MediaSessionCompat, media3)
            // threw NullPointerException in MediaSessionManager.createSession
            // (RTHK, com.songn.est, Douyin, com.fzones.removeit).  The adapter
            // runs AOSP 17 MediaSessionService / MediaSessionRecord logic in
            // the app process (this process's sessions only); projection to OH
            // AVSession is M2.  See
            // doc/design/sub-service/media_session_adapter_design_v3.html.
            case "media_session":
                return getAdapterBinder("adapter.media.MediaSessionServiceAdapter");
            // 2026-11-19 (fix/media-router, R-ADP-081): Context.MEDIA_ROUTER_SERVICE.  MediaRouter$Static
            // .rebindAsUser calls registerClientAsUser and MediaRouter2's constructor calls getSystemRoutes on
            // this binder unchecked; unrouted, both NPE'd (Google TV, Maps, MOX, Substack, Apple Music,
            // Apple TV).  AOSP 17 MediaRouterService / MediaRouter2ServiceImpl answers for an ordinary app on a
            // device with no Bluetooth adapter and no remote routes: the built-in speaker as the only (default)
            // route (doc/design/sub-service/media_router_adapter_design_v3.html).
            case "media_router":
                return getAdapterBinder("adapter.media.MediaRouterAdapter");
            // R-ADP-085: the stock VirtualDeviceManager fetcher requires this Binder.
            // This product exposes the AOSP empty inventory to ordinary callers.
            case "virtualdevice":
                return getAdapterBinder("adapter.virtualdevice.VirtualDeviceManagerAdapter");
            // R-ADP-096: DomainVerificationManager for an ordinary app; no verifier or user selections.
            case "domain_verification":
                return getAdapterBinder("adapter.domainverification.DomainVerificationManagerAdapter");
            // R-ADP-111: WallpaperManager for an ordinary app; factory static wallpaper, none set by the user.
            case "wallpaper":
                return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");
            // R-ADP-086: RestrictionsManager on a device with no Android policy admins.
            case "restrictions":
                return getAdapterBinder("adapter.restrictions.RestrictionsManagerAdapter");
            // R-ADP-087: CrossProfileApps on the single-profile Android product.
            case "crossprofileapps":
                return getAdapterBinder("adapter.crossprofile.CrossProfileAppsAdapter");
            // R-ADP-112: SliceManager for an ordinary app; pins and grants kept in this process.
            case "slice":
                return getAdapterBinder("adapter.slice.SliceManagerAdapter");
            // R-ADP-089: device-policy reads for an ordinary app without Android admins.
            case "supervision":
                return getAdapterBinder("adapter.devicepolicy.SupervisionManagerAdapter");
            case "device_policy":
                return getAdapterBinder("adapter.devicepolicy.DevicePolicyManagerAdapter");
            // R-ADP-092: usage stats answers for an ordinary app with app standby disabled.
            case "usagestats":
                return getAdapterBinder("adapter.usagestats.UsageStatsManagerAdapter");
            // R-ADP-090: system gallery role reads through the stock RoleManager wrapper.
            case "role":
                return getAdapterBinder("adapter.role.RoleManagerAdapter");
            // RC-71: SafetyCenterManager wrapper (framework-permission-s.jar) requires this
            // binder so getSystemService(SafetyCenterManager.class) is non-null and honestly
            // reports isSafetyCenterEnabled() == false instead of causing null-manager NPEs.
            case "safety_center":
                return getAdapterBinder("adapter.gms.SafetyCenterManagerAdapter");
            case "grammatical_inflection":
                return getAdapterBinder("adapter.gms.GrammaticalInflectionManagerAdapter");
            case "tethering":
                return getAdapterBinder("adapter.gms.TetheringConnectorAdapter");
            // R-ADP-091: URI grant reads for an ordinary app without an Android grant store.
            case "uri_grants":
                return getAdapterBinder("adapter.urigrants.UriGrantsManagerAdapter");
            // R-ADP-113: LauncherApps for an ordinary app that is not the default home; one user, no profiles.
            case "launcherapps":
                return getAdapterBinder("adapter.launcherapps.LauncherAppsAdapter");
            // 2026-11-13: webviewupdate real-routed to the in-process
            // WebViewUpdateServiceAdapter.  AOSP 17 ships the read-only flag
            // android.webkit.update_service_ipc_wrapper ENABLED, so
            // WebViewFactory (getWebViewProviderClass / loadWebViewNative-
            // LibraryFromPackage) asks getSystemService(WebViewUpdateManager.class),
            // which WebViewBootstrapFrameworkInitializer builds from this
            // ServiceManager binder; without the route the manager is null and
            // every WebView fails with a null WebViewFactoryProvider.
            // See doc/design/core-service/webview_adapter_design_v2.html ch5.
            case "webviewupdate":
                return getAdapterBinder("adapter.webview.WebViewUpdateServiceAdapter");
            // 2026-08-19: permissionmgr real-routed via PermissionManagerAdapter.
            // ActivityThread.getPermissionManager() (ActivityThread.java:2581-2587)
            // resolves this binder; PackageParser.parseBaseApkCommon
            // (PackageParser.java:2436-2444) calls getSplitPermissions() on it
            // and only catches RemoteException, so a null binder NPEs the whole
            // parse of ANY apk fed to the public API PackageManager
            // .getPackageArchiveInfo().  That killed every Toutiao plugin
            // install (report PI-25) and left the detail page ("暂无内容")
            // rendering against a degraded plugin Resources without the host
            // package.  Adapter: real platform split-permission table (same
            // platform.xml data AOSP SystemConfig reads) + honest degradation
            // for the rest of the surface.
            // See doc/design/sub-service/PermissionManager_Adapter_design_v2.html.
            case "permission_checker":
                if (!GmsM403Flags.content()) return null;
                return getAdapterBinder("adapter.packagemanager.PermissionCheckerAdapter");
            case "permissionmgr":
                return getAdapterBinder("adapter.packagemanager.PermissionManagerAdapter");
            // 2026-08-19: clipboard real-routed via ClipboardManagerAdapter.
            // ClipboardManager's ctor does ServiceManager.getServiceOrThrow
            // ("clipboard") (ClipboardManager.java:130-134); on failure the
            // SystemServiceRegistry fetcher swallows it and getSystemService
            // returns null.  Kotlin call sites cast non-null — Jetpack Compose
            // AndroidComposeView.<init> crashed Toutiao's main feed with
            // "null cannot be cast to non-null type ClipboardManager" the
            // moment PM-P1 unblocked plugin installs and a plugin brought
            // Compose UI onto the feed.  CB-P1 backend: real in-process
            // clipboard (set/get/has/clear/listeners all functional; honest
            // boundary = clips don't cross apps until the CB-P2 OH pasteboard
            // bridge).  See doc/design/sub-service/Clipboard_Adapter_design_v2.html.
            // 2026-09-22: "textservices" real-routed (TextServices_Adapter_design_v2 ch4/5).
            // OH has no spell-checker provider; the adapter answers exactly what AOSP
            // TSMS answers with zero providers.  Without a binder every
            // getSystemService(TEXT_SERVICES_MANAGER_SERVICE) threw + logged per
            // keystroke (SystemServiceRegistry never caches the null) and Apps using
            // the public TextServicesManager API got null where Android never does.
            case "textservices":
                return getAdapterBinder("adapter.textservice.TextServicesManagerAdapter");
            // 2026-09-23: "notification".  Toast and NotificationManager call
            // getService() without a null check, so a missing route NPE'd every
            // public API (gallery crashed in Toast.show -> enqueueTextToast).
            // Toasts run in-process with NotificationManagerService queue
            // semantics on an OH WINDOW_TYPE_TOAST window (OH has no system toast
            // service); notifications bridge to OH ANS in phase N.
            // See doc/design/sub-service/NotificationManager_Adapter_design_v2.html.
            case "notification":
                return getAdapterBinder("adapter.notification.NotificationManagerAdapter");
            case "clipboard":
                return getAdapterBinder("adapter.clipboard.ClipboardManagerAdapter");
            // 2026-08-19: appwidget real-routed via AppWidgetServiceAdapter.
            // getService("appwidget") returning null made AppWidgetManager.getInstance()
            // null -> Toutiao's background getAppWidgetIds() NPE'd the process (SIG 9).
            // Query surface bridges to OH Form (FMS SA403); render surface honestly
            // degrades (RemoteViews<->FormProviderData not mechanically convertible).
            // See doc/design/core-service/appwidget_adapter_design_v2.html.
            case "appwidget":
                return getAdapterBinder("adapter.appwidget.AppWidgetServiceAdapter");
            // 2026-08-25 P1.1: telephony.  TelephonyManager reaches both names
            // through ServiceManager.getService (TelephonyServiceManager.java:
            // 114-115 and :146-147), so a null here is what the app sees.  The
            // adapters answer AIDL contract defaults and log every call, which
            // is how P1.2 learns which of the 421 methods are actually used.
            // Identifier methods stay unbridged by design (READ_PRIVILEGED_
            // PHONE_STATE, TelephonyManager.java:2132) -- no ordinary app gets
            // them on a real device either.
            // See doc/design/sub-service/telephony_adapter_design.html.
            case "phone":
                return getAdapterBinder("adapter.telephony.TelephonyManagerAdapter");
            case "iphonesubinfo":
                return getAdapterBinder("adapter.telephony.PhoneSubInfoAdapter");
            case "isub":
                return getAdapterBinder("adapter.telephony.SubscriptionManagerAdapter");
            // 2026-11-18 (fix/telephony-registry, R-ADP-070): "telephony.registry" real-routed to
            // the in-process TelephonyRegistryAdapter.  TelephonyRegistryManager caches
            // getService("telephony.registry") in a static and calls it unchecked; unrouted,
            // TelephonyManager.registerTelephonyCallback died with an NPE on
            // ITelephonyRegistry.listenWithEventList (memeandsticker, ofcaspeedtest, tencent.mm).
            // AOSP TelephonyRegistry for 0 active modems: registrations checked and kept, no state
            // reported (doc/design/sub-service/telephony_registry_adapter_design_v3.html).
            case "telephony.registry":
                return getAdapterBinder("adapter.telephony.TelephonyRegistryAdapter");
            // 2026-11-18 (fix/battery, R-ADP-073): SystemServiceRegistry's BATTERY_SERVICE fetcher (:606) needs both
            // with getServiceOrThrow; unrouted, getSystemService(BATTERY_SERVICE) was null (inDriver
            // MainApplication.onCreate NPE, tencent.mm).  Answers from OH's battery state (adapter.battery).
            case "batterystats":
                return getAdapterBinder("adapter.battery.BatteryStatsAdapter");
            case "batteryproperties":
                return getAdapterBinder("adapter.battery.BatteryPropertiesAdapter");
            // 2026-11-18 (fix/adp-svc-gaps, R-ADP-079): Build.getSerial calls getSerialForPackage on
            // getService("device_identifiers") unchecked; unrouted, it was an NPE (both Bibles).  Answers as
            // AOSP DeviceIdentifiersPolicyService does an ordinary app (UNKNOWN or SecurityException), no serial.
            case "device_identifiers":
                return getAdapterBinder("adapter.telephony.DeviceIdentifiersPolicyAdapter");
            // 2026-11-18 (fix/wifi-a1, R-ADP-074 A-1): the real WifiFrameworkInitializer (:49-60, framework-wifi
            // on the BCP since part 1) fetches getServiceOrThrow("wifi"); unrouted, getSystemService(WIFI_SERVICE)
            // was null (Disney HK, JOOX, ofcaspeedtest, PayPal).  Answers as AOSP WifiServiceImpl does an ordinary
            // app with Wi-Fi DISABLED and no chip: no connection, no scan result, no MAC / SSID
            // (doc/design/sub-service/wifi_adapter_design_v3.html 4.2; per-method table tool/tests/wifi_methods.tsv).
            case "wifi":
                return getAdapterBinder("adapter.wifi.WifiManagerAdapter");
            // RC-49: Context.USB_SERVICE. SystemServiceRegistry builds UsbManager via
            // getServiceOrThrow("usb"); unrouted, getSystemService(USB_SERVICE) returned null
            // and Kotlin apps casting `as UsbManager` crashed at startup (e.g. Insta360).
            case "usb":
                return getAdapterBinder("adapter.usb.UsbManagerAdapter");
            // RC-59: Context.SEARCH_SERVICE. Activity.ensureSearchManager() builds SearchManager
            // via ServiceManager.getServiceOrThrow("search"); unrouted, any Activity using
            // SearchView in onCreateOptionsMenu crashed (e.g. tw.com.gamer.android.animad).
            case "search":
                return getAdapterBinder("adapter.search.SearchManagerAdapter");
            // RC-60: Context.STATUS_BAR_SERVICE. StatusBarManager.requestTileServiceListeningState()
            // (called by TileService.requestListeningState() in VPN/utility apps like ExpressVPN)
            // dereferences IStatusBarService unchecked and NPEd while "statusbar" was unrouted.
            case "statusbar":
                return getAdapterBinder("adapter.statusbar.StatusBarServiceAdapter");
            // RC-63: Context.NSD_SERVICE ("servicediscovery"). ConnectivityFrameworkInitializerTiramisu
            // resolves INsdManager via getServiceOrThrow("servicediscovery"); unrouted,
            // getSystemService(NSD_SERVICE) returned null and microG CastMediaRouteProvider /
            // smart-TV remote apps NPEd in NsdManager.discoverServices().
            case "servicediscovery":
                return getAdapterBinder("adapter.nsd.NsdServiceAdapter");
            // r5a: Context.ROLLBACK_SERVICE ("rollback"). RollbackManagerFrameworkInitializer
            // resolves IRollbackManager via getServiceOrThrow("rollback"); unrouted,
            // getSystemService("rollback") returned null and Play Store threw
            // UnsupportedOperationException("Android is missing rollback service") on Install.
            case "rollback":
                return getAdapterBinder("adapter.rollback.RollbackManagerAdapter");
            // r5v: Context.ACCESSIBILITY_SERVICE ("accessibility"). AccessibilityManager.getInstance()
            // looks up IAccessibilityManager; unrouted, every app (Jetpack Compose, Material 3,
            // ViewRootImpl, YouTube, Translate, Trip.com, VLC) repeatedly re-queried a null binder.
            case "accessibility":
                return getAdapterBinder("adapter.accessibility.AccessibilityManagerAdapter");
            // r5v: Context.SENSITIVE_CONTENT_PROTECTION_SERVICE. Every Android 17 ViewRootImpl
            // queries ISensitiveContentProtectionManager and logs E ViewRootImpl when null.
            case "sensitive_content_protection_service":
                return getAdapterBinder("adapter.window.SensitiveContentProtectionManagerAdapter");
            // r5v: Context.DEVICE_STATE_SERVICE ("device_state"). DeviceStateManagerGlobal
            // (Jetpack WindowManager / Compose Adaptive) queries IDeviceStateManager; candybar
            // non-foldable hardware exposes a single DEFAULT state.
            case "device_state":
                return getAdapterBinder("adapter.window.DeviceStateManagerAdapter");
            // r5w: Context.PLATFORM_COMPAT_SERVICE ("platform_compat"). ChangeIdStateCache
            // throws RuntimeException("Could not get PlatformCompatService instance!") when null,
            // firing 20-35x per app startup across CompatChanges threads.
            case "platform_compat":
                return getAdapterBinder("adapter.compat.PlatformCompatAdapter");
            // r5w: Context.AUTOFILL_MANAGER_SERVICE ("autofill"). ViewRootImpl / AutofillManager
            // queries IAutoFillManager on activities with text inputs; answers immediately to
            // IResultReceiver so SyncResultReceiver never blocks 5s.
            case "autofill":
                return getAdapterBinder("adapter.autofill.AutofillManagerAdapter");
            // r5w: Context.VOICE_INTERACTION_MANAGER_SERVICE ("voiceinteraction"). Honest
            // 0-active-service AOSP 17 baseline with fail-closed privileged mutators.
            case "voiceinteraction":
                return getAdapterBinder("adapter.voiceinteraction.VoiceInteractionManagerAdapter");
            // r5w: Context.LEGACY_PERMISSION_SERVICE ("legacy_permission"). Fail-closed
            // device-identifier / phone-number denial (-1) and privileged mutator rejection.
            case "legacy_permission":
                return getAdapterBinder("adapter.packagemanager.LegacyPermissionManagerAdapter");
            // r5x: Context.VIBRATOR_MANAGER_SERVICE ("vibrator_manager"). Android 12-17
            // haptics manager; honest 0-vibrator baseline with fail-closed privileged APIs.
            case "vibrator_manager":
                return getAdapterBinder("adapter.vibrator.VibratorManagerAdapter");
            // r5x: Context.APP_FUNCTION_SERVICE ("app_function"). Android 16-17
            // AppFunctionManager; honest disabled/empty baseline with cross-user & foreign denial.
            case "app_function":
                return getAdapterBinder("adapter.appfunctions.AppFunctionManagerAdapter");
            // r5x: GraphicsStatsService ("graphicsstats"). HardwareRenderer queries
            // IGraphicsStats on GPU init; validates own package & returns null gracefully.
            case "graphicsstats":
                return getAdapterBinder("adapter.graphics.GraphicsStatsAdapter");
            // r5x: ProfilingServiceManager ("profiling_service"). Android 15-17
            // ProfilingManager; immediately resolves requests with ERROR_UNKNOWN & denies system APIs.
            case "profiling_service":
                return getAdapterBinder("adapter.profiling.ProfilingServiceAdapter");
            // r5x: Context.PROTOLOG_CONFIGURATION_SERVICE ("protolog_configuration").
            // Bounded in-process client tracking; eliminates ProtoLogConfigurationClient ERROR logs.
            case "protolog_configuration":
                return getAdapterBinder("adapter.protolog.ProtoLogConfigurationAdapter");
            // r5y: Context.FINGERPRINT_SERVICE ("fingerprint"). Honest 0-sensor baseline matching
            // BiometricServiceAdapter/NoHardwareAuthServiceAdapter with fail-closed system APIs.
            case "fingerprint":
                return getAdapterBinder("adapter.biometrics.FingerprintServiceAdapter");
            // r5y: Context.BACKUP_SERVICE ("backup"). Honest backup-disabled baseline for ordinary
            // apps (own-pkg dataChanged no-op, FD-safe & fail-closed privileged backup/restore).
            case "backup":
                return getAdapterBinder("adapter.backup.BackupManagerAdapter");
            // r5y: Context.PERFORMANCE_HINT_SERVICE ("performance_hint"). Honest Power-HAL-hint-
            // unavailable baseline for PerformanceHintManager and SystemHealthManager.
            case "performance_hint":
                return getAdapterBinder("adapter.perfhint.HintManagerAdapter");
            // r5y: Context.POWER_STATS_SERVICE ("powerstats"). Immediately resolves
            // SystemHealthManager power-monitor callbacks with honest 0-monitor baseline.
            case "powerstats":
                return getAdapterBinder("adapter.powerstats.PowerStatsServiceAdapter");
            // r5y: Context.ADVANCED_PROTECTION_SERVICE ("advanced_protection"). Honest disabled
            // baseline with bounded callback tracking and fail-closed @SystemApi control methods.
            case "advanced_protection":
                return getAdapterBinder("adapter.security.AdvancedProtectionServiceAdapter");
            // r5z: Context.BLOB_STORE_SERVICE ("blob_store"). Honest empty baseline (0L quota,
            // immediate waitForIdle callback, fail-closed cross-user/admin blob APIs).
            case "blob_store":
                return getAdapterBinder("adapter.blob.BlobStoreManagerAdapter");
            // r5z: Context.CONSUMER_IR_SERVICE ("consumer_ir"). Honest no-IR-blaster baseline.
            case "consumer_ir":
                return getAdapterBinder("adapter.hardware.ConsumerIrServiceAdapter");
            // r5z: Context.WIFI_P2P_SERVICE ("wifip2p"). Honest Wi-Fi Direct unavailable baseline.
            case "wifip2p":
                return getAdapterBinder("adapter.wifi.WifiP2pManagerAdapter");
            // r5z: Context.WIFI_AWARE_SERVICE ("wifiaware"). Honest Wi-Fi Aware unavailable
            // baseline with immediate callback failure replies (no hangs) & fail-closed controls.
            case "wifiaware":
                return getAdapterBinder("adapter.wifi.WifiAwareManagerAdapter");
            // r5z: Context.WIFI_RTT_RANGING_SERVICE ("wifirtt"). Honest Wi-Fi RTT unavailable
            // baseline with immediate STATUS_CODE_FAIL_RTT_NOT_AVAILABLE callback replies.
            case "wifirtt":
                return getAdapterBinder("adapter.wifi.WifiRttManagerAdapter");
            // r6a: Context.FACE_SERVICE ("face"). Honest 0-sensor face biometric baseline with
            // immediate FACE_ERROR_HW_UNAVAILABLE callbacks & fail-closed privileged APIs.
            case "face":
                return getAdapterBinder("adapter.biometrics.FaceServiceAdapter");
            // r6a: Context.IRIS_SERVICE ("iris"). Completes biometric triad; fail-closed HAL registration.
            case "iris":
                return getAdapterBinder("adapter.biometrics.IrisServiceAdapter");
            // r6a: Context.CREDENTIAL_SERVICE ("credential"). Honest CredentialManager disabled
            // baseline with immediate TYPE_NO_CREDENTIAL / TYPE_NO_CREATE_OPTIONS callbacks.
            case "credential":
                return getAdapterBinder("adapter.credentials.CredentialManagerAdapter");
            // r6a: Context.COMPANION_DEVICE_SERVICE ("companiondevice"). Honest 0-association
            // baseline with immediate failure callbacks, safe PFD close, & fail-closed privileged APIs.
            case "companiondevice":
                return getAdapterBinder("adapter.companion.CompanionDeviceManagerAdapter");
            // r6a: Context.PEOPLE_SERVICE ("people"). Bounded LRU in-process conversation status
            // store with fail-closed privileged conversation directory APIs.
            case "people":
                return getAdapterBinder("adapter.people.PeopleManagerAdapter");
            // r6b: Context.TEXT_CLASSIFICATION_SERVICE ("textclassification"). Resolves live
            // SystemTextClassifier getServiceOrThrow lookups with fast-fail NO_OP fallback
            // callbacks and bounded LRU session tracking.
            case "textclassification":
                return getAdapterBinder("adapter.textclassifier.TextClassificationServiceAdapter");
            // r6b: Context.SELECTION_TOOLBAR_SERVICE ("selection_toolbar"). Resolves live
            // SelectionToolbarManager getServiceOrThrow lookups on phones and replies onInvisible.
            case "selection_toolbar":
                return getAdapterBinder("adapter.selectiontoolbar.SelectionToolbarManagerAdapter");
            // r6b: Context.FONT_SERVICE ("font"). Read-only preinstalled SystemFonts config with
            // fail-closed privileged UPDATE_FONTS endpoints.
            case "font":
                return getAdapterBinder("adapter.fonts.FontManagerAdapter");
            // r6b: Context.MIDI_SERVICE ("midi"). Honest 0-MIDI-device baseline with bounded
            // listener tracking, non-blocking open callbacks, & fail-closed device servers.
            case "midi":
                return getAdapterBinder("adapter.midi.MidiManagerAdapter");
            // r6b: Context.TRANSLATION_MANAGER_SERVICE ("translation"). Honest on-device
            // translation unavailable baseline with immediate ResultReceiver replies (no hangs),
            // own-user checks, bounded callback maps, & fail-closed UI translation updates.
            case "translation":
                return getAdapterBinder("adapter.translation.TranslationManagerAdapter");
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
        // Adapter Stubs need the system context first (OHEnvironment.ensureSystemContext).
        OHEnvironment.ensureSystemContext();
        try {
            Class<?> cls = Class.forName(fqcn);
            Object inst = cls.getMethod("getInstance").invoke(null);
            return ((android.os.IBinder) inst);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getAdapterBinder(" + fqcn + ") FAIL: " + t);
            // Full cause chain under OHEnvironment.DIAG_REFLECTIVE_CAUSE.
            OHEnvironment.logCauseChain(TAG, "getAdapterBinder " + fqcn, t);
            return null;
        }
    }

    @Override
    public void addService(String name, IBinder service, boolean allowIsolated, int dumpPriority)
            throws RemoteException {
        // No-op: adapter does not register services with OH SAM via this path.
        AdapterLog.w(TAG, "addService(\"" + name + "\") ignored");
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
