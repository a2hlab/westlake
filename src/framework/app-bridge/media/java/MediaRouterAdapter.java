/*
 * MediaRouterAdapter.java
 *
 * "media_router" (Context.MEDIA_ROUTER_SERVICE): the IMediaRouterService binder served in the app
 * process.  Every AIDL method delegates to MediaRouterLogic, which answers as AOSP 17 MediaRouterService /
 * MediaRouter2ServiceImpl answer an ordinary app on a device with no Bluetooth adapter and no remote
 * routes.  This class owns the Android side: the caller identity, permissions, aconfig flags, AudioManager
 * facts, MediaRoute2Info / RoutingSessionInfo construction, and the callback thread (AOSP's callbacks are
 * oneway binder calls from the UserHandler thread, never made inside the caller's own call).
 *
 * Without the route, MediaRouter$Static.rebindAsUser (registerClientAsUser) and MediaRouter2's constructor
 * (loadSystemRoutes -> getSystemRoutes) threw NullPointerException on the null service (Google TV, Maps,
 * MOX, Substack, Apple Music, Apple TV).
 *
 * Design: doc/design/sub-service/media_router_adapter_design_v3.html
 */
package adapter.media;

import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.media.AppId;
import android.media.AudioManager;
import android.media.IMediaRouter2;
import android.media.IMediaRouter2Manager;
import android.media.IMediaRouterClient;
import android.media.IMediaRouterService;
import android.media.MediaRoute2Info;
import android.media.MediaRouterClientState;
import android.media.RouteDiscoveryPreference;
import android.media.RouteListingPreference;
import android.media.RoutingChangeInfo;
import android.media.RoutingSessionInfo;
import android.media.SuggestedDeviceInfo;
import android.media.session.MediaController;
import android.media.session.MediaSession;
import android.os.Binder;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IInterface;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;
import adapter.core.BootFlags;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class MediaRouterAdapter extends IMediaRouterService.Stub implements IMediaRouterService {

    private static final String TAG = "OH_MediaRouter";

    private static volatile MediaRouterAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static MediaRouterAdapter getInstance() {
        if (sInstance == null) {
            synchronized (MediaRouterAdapter.class) {
                if (sInstance == null) {
                    sInstance = new MediaRouterAdapter();
                }
            }
        }
        return sInstance;
    }

    private final HandlerThread mThread;
    private final Handler mHandler;
    private final MediaRouterLogic mLogic;

    private MediaRouterAdapter() {
        mThread = new HandlerThread("MediaRouterService");
        mThread.start();
        mHandler = new Handler(mThread.getLooper());
        mLogic = new MediaRouterLogic(new AndroidHost());
        AdapterLog.i(TAG, "created (route \"media_router\"; AOSP MediaRouterService / MediaRouter2ServiceImpl "
                + "logic in-process, built-in speaker only)");
    }

    // ------------------------------------------------------------------ conversions

    private static MediaRoute2Info toRoute(MediaRouterLogic.Route r) {
        MediaRoute2Info.Builder b = new MediaRoute2Info.Builder(r.originalId, r.name)
                .setVolumeHandling(r.volumeHandling)
                .setVolume(r.volume)
                .setVolumeMax(r.volumeMax)
                .setType(r.type)
                .setConnectionState(r.connectionState)
                .setSystemRoute(r.systemRoute)
                .setSuitabilityStatus(r.suitabilityStatus)
                .setProviderId(r.providerId);
        if (r.providerPackageName != null) b.setProviderPackageName(r.providerPackageName);
        for (String f : r.features) b.addFeature(f);
        return b.build();
    }

    private static List<MediaRoute2Info> toRoutes(List<MediaRouterLogic.Route> routes) {
        List<MediaRoute2Info> out = new ArrayList<>(routes.size());
        for (MediaRouterLogic.Route r : routes) out.add(toRoute(r));
        return out;
    }

    private static RoutingSessionInfo toSession(MediaRouterLogic.Session s) {
        if (s == null) return null;
        RoutingSessionInfo.Builder b = new RoutingSessionInfo.Builder(s.originalId, "")
                .setClientPackageName(s.clientPackageName)
                .setProviderId(s.providerId)
                .setSystemSession(s.systemSession)
                .setReleaseType(s.releaseType)
                .setTransferReason(s.transferReason)
                .setTransferInitiator(s.initiatorUserId == null ? null : UserHandle.of(s.initiatorUserId),
                        s.initiatorPackageName);
        for (String id : s.selectedRoutes) b.addSelectedRoute(id);
        return b.build();
    }

    private static MediaRouterLogic.RouteRef ref(MediaRoute2Info route) {
        if (route == null) return null;
        return new MediaRouterLogic.RouteRef(route.getId(), route.getProviderId(), route.getOriginalId(),
                route.isSystemRoute());
    }

    // ------------------------------------------------------------------ legacy MediaRouter

    private static final AdapterLog.RoutedKey ROUTED_REGISTER =
            AdapterLog.routedKey("media_router", "registerClientAsUser", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_SYSTEM_ROUTES_ROUTER =
            AdapterLog.routedKey("media_router", "getSystemRoutes", "ROUTER");
    private static final AdapterLog.RoutedKey ROUTED_SYSTEM_ROUTES_PROXY =
            AdapterLog.routedKey("media_router", "getSystemRoutes", "PROXY");

    @Override
    public void registerClientAsUser(IMediaRouterClient client, String packageName, int userId) {
        mLogic.registerClientAsUser(client, packageName, userId);
        // Gate evidence after the logic's package-for-uid check passed and the client was recorded.
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_REGISTER);
        if (ev != null) {
            ev.token(AdapterLog.RoutedField.BRANCH, "REGISTERED")
                    .token(AdapterLog.RoutedField.OWNER, "UID_PACKAGE_MATCH").emit();
        }
    }

    @Override
    public void unregisterClient(IMediaRouterClient client) {
        mLogic.unregisterClient(client);
    }

    @Override
    public void registerClientGroupId(IMediaRouterClient client, String groupId) {
        mLogic.registerClientGroupId(client, groupId);
    }

    @Override
    public MediaRouterClientState getState(IMediaRouterClient client) {
        return (MediaRouterClientState) mLogic.getState(client);
    }

    @Override
    public boolean isPlaybackActive(IMediaRouterClient client) {
        return mLogic.isPlaybackActive(client);
    }

    @Override
    public void setBluetoothA2dpOn(IMediaRouterClient client, boolean on) {
        mLogic.setBluetoothA2dpOn(client, on);
    }

    @Override
    public void setDiscoveryRequest(IMediaRouterClient client, int routeTypes, boolean activeScan) {
        mLogic.setDiscoveryRequest(client, routeTypes, activeScan);
    }

    @Override
    public void setSelectedRoute(IMediaRouterClient client, String routeId, boolean explicit) {
        mLogic.setSelectedRoute(client, routeId, explicit);
    }

    @Override
    public void requestSetVolume(IMediaRouterClient client, String routeId, int volume) {
        mLogic.requestSetVolume(client, routeId, volume);
    }

    @Override
    public void requestUpdateVolume(IMediaRouterClient client, String routeId, int direction) {
        mLogic.requestUpdateVolume(client, routeId, direction);
    }

    // ------------------------------------------------------------------ MediaRouter2

    @Override
    public List<MediaRoute2Info> getSystemRoutes(String callerPackageName, boolean isProxyRouter) {
        List<MediaRoute2Info> routes = toRoutes(mLogic.getSystemRoutes(callerPackageName, isProxyRouter));
        AdapterLog.Routed ev = AdapterLog.routedFirst(
                isProxyRouter ? ROUTED_SYSTEM_ROUTES_PROXY : ROUTED_SYSTEM_ROUTES_ROUTER);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", routes.size())
                    .token(AdapterLog.RoutedField.OWNER, "UID_PACKAGE_MATCH").emit();
        }
        return routes;
    }

    @Override
    public RoutingSessionInfo getSystemSessionInfo() {
        return toSession(mLogic.getSystemSessionInfo());
    }

    @Override
    public boolean showMediaOutputSwitcherWithRouter2(String packageName, MediaSession.Token sessionToken) {
        int sessionUid = sessionToken == null ? -1 : sessionToken.getUid();
        // The owner is resolved (a MediaController built) only when the logic needs it, as AOSP does.
        java.util.function.Supplier<String> owner = () -> {
            Context ctx = context();
            return ctx == null ? null : new MediaController(ctx, sessionToken).getPackageName();
        };
        return mLogic.showMediaOutputSwitcherWithRouter2(packageName, sessionToken != null, sessionUid, owner);
    }

    @Override
    public void registerRouter2(IMediaRouter2 router, String packageName) {
        mLogic.registerRouter2(router, packageName);
    }

    @Override
    public void unregisterRouter2(IMediaRouter2 router) {
        mLogic.unregisterRouter2(router);
    }

    @Override
    public void updateScanningStateWithRouter2(IMediaRouter2 router, int scanningState) {
        mLogic.updateScanningStateWithRouter2(router, scanningState);
    }

    @Override
    public void setDiscoveryRequestWithRouter2(IMediaRouter2 router, RouteDiscoveryPreference preference) {
        mLogic.setDiscoveryRequestWithRouter2(router, preference);
    }

    @Override
    public void setRouteListingPreference(IMediaRouter2 router, RouteListingPreference routeListingPreference) {
        ComponentName linked = routeListingPreference != null
                ? routeListingPreference.getLinkedItemComponentName() : null;
        ComponentName missing = routeListingPreference != null
                ? routeListingPreference.getMissingPermissionsComponentName() : null;
        mLogic.setRouteListingPreference(router, routeListingPreference,
                linked == null ? null : linked.getPackageName(), linked == null ? null : linked.getClassName(),
                missing == null ? null : missing.getPackageName(), missing == null ? null : missing.getClassName());
    }

    @Override
    public void setRouteVolumeWithRouter2(IMediaRouter2 router, MediaRoute2Info route, int volume) {
        mLogic.setRouteVolumeWithRouter2(router, ref(route), volume);
    }

    @Override
    public void requestCreateSessionWithRouter2(IMediaRouter2 router, int requestId, long managerRequestId,
            RoutingSessionInfo oldSession, MediaRoute2Info route, RoutingChangeInfo routingChangeInfo,
            Bundle sessionHints) {
        mLogic.requestCreateSessionWithRouter2(router, requestId, managerRequestId, oldSession, ref(route));
    }

    @Override
    public void selectRouteWithRouter2(IMediaRouter2 router, String sessionId, MediaRoute2Info route,
            RoutingChangeInfo routingChangeInfo) {
        mLogic.selectRouteWithRouter2(router, sessionId, ref(route));
    }

    @Override
    public void deselectRouteWithRouter2(IMediaRouter2 router, String sessionId, MediaRoute2Info route,
            RoutingChangeInfo routingChangeInfo) {
        mLogic.deselectRouteWithRouter2(router, sessionId, ref(route));
    }

    @Override
    public void transferToRouteWithRouter2(IMediaRouter2 router, String sessionId, MediaRoute2Info route,
            RoutingChangeInfo routingChangeInfo) {
        mLogic.transferToRouteWithRouter2(router, sessionId, ref(route));
    }

    @Override
    public void setSessionVolumeWithRouter2(IMediaRouter2 router, String sessionId, int volume) {
        mLogic.setSessionVolumeWithRouter2(router, sessionId, volume);
    }

    @Override
    public void releaseSessionWithRouter2(IMediaRouter2 router, String sessionId) {
        mLogic.releaseSessionWithRouter2(router, sessionId);
    }

    @Override
    public void setDeviceSuggestionsWithRouter2(IMediaRouter2 router, List<SuggestedDeviceInfo> suggestedDeviceInfo) {
        mLogic.setDeviceSuggestionsWithRouter2(router, suggestedDeviceInfo);
    }

    @Override
    @SuppressWarnings("unchecked")
    public Map<String, List<SuggestedDeviceInfo>> getDeviceSuggestionsWithRouter2(IMediaRouter2 router) {
        Map<String, ?> m = mLogic.getDeviceSuggestionsWithRouter2(router);
        return (Map<String, List<SuggestedDeviceInfo>>) m;
    }

    // ------------------------------------------------------------------ MediaRouter2Manager

    @Override
    public List<RoutingSessionInfo> getRemoteSessions(IMediaRouter2Manager manager) {
        return mLogic.emptyManagerList(manager);
    }

    @Override
    public RoutingSessionInfo getSystemSessionInfoForPackage(String callerPackageName, String targetPackageName) {
        return toSession(mLogic.getSystemSessionInfoForPackage(callerPackageName, targetPackageName));
    }

    @Override
    public List<AppId> getSystemSessionOverridesAppIds(IMediaRouter2Manager manager) {
        return mLogic.emptyManagerList(manager);
    }

    @Override
    public void registerManager(IMediaRouter2Manager manager, String packageName) {
        mLogic.registerManager(manager, packageName);
    }

    @Override
    public void registerProxyRouter(IMediaRouter2Manager manager, String callingPackageName,
            String targetPackageName, UserHandle targetUser) {
        mLogic.registerProxyRouter(manager, callingPackageName, targetPackageName, targetUser);
    }

    @Override
    public void unregisterManager(IMediaRouter2Manager manager) {
        mLogic.unregisterManager(manager);
    }

    @Override
    public void setRouteVolumeWithManager(IMediaRouter2Manager manager, int requestId, MediaRoute2Info route,
            int volume) {
        mLogic.setRouteVolumeWithManager(manager, ref(route));
    }

    @Override
    public void updateScanningState(IMediaRouter2Manager manager, int scanningState) {
        mLogic.updateScanningState(manager, scanningState);
    }

    @Override
    public void requestCreateSessionWithManager(IMediaRouter2Manager manager, int requestId,
            RoutingSessionInfo oldSession, RoutingChangeInfo routingChangeInfo, MediaRoute2Info route) {
        mLogic.requestCreateSessionWithManager(manager, oldSession, ref(route));
    }

    @Override
    public void selectRouteWithManager(IMediaRouter2Manager manager, int requestId, String sessionId,
            MediaRoute2Info route, RoutingChangeInfo routingChangeInfo) {
        mLogic.selectOrDeselectRouteWithManager(manager, sessionId, ref(route));
    }

    @Override
    public void deselectRouteWithManager(IMediaRouter2Manager manager, int requestId, String sessionId,
            MediaRoute2Info route, RoutingChangeInfo routingChangeInfo) {
        mLogic.selectOrDeselectRouteWithManager(manager, sessionId, ref(route));
    }

    @Override
    public void transferToRouteWithManager(IMediaRouter2Manager manager, int requestId, String sessionId,
            MediaRoute2Info route, UserHandle transferInitiatorUserHandle, String transferInitiatorPackageName,
            RoutingChangeInfo routingChangeInfo) {
        mLogic.transferToRouteWithManager(manager, sessionId, ref(route), transferInitiatorUserHandle,
                transferInitiatorPackageName);
    }

    @Override
    public void setSessionVolumeWithManager(IMediaRouter2Manager manager, int requestId, String sessionId,
            int volume) {
        mLogic.sessionCallWithManager(manager, sessionId);
    }

    @Override
    public void releaseSessionWithManager(IMediaRouter2Manager manager, int requestId, String sessionId) {
        mLogic.sessionCallWithManager(manager, sessionId);
    }

    @Override
    public boolean showMediaOutputSwitcherWithProxyRouter(IMediaRouter2Manager manager,
            MediaSession.Token sessionToken) {
        return mLogic.showMediaOutputSwitcherWithProxyRouter(manager);
    }

    @Override
    public void setDeviceSuggestionsWithManager(IMediaRouter2Manager manager,
            List<SuggestedDeviceInfo> suggestedDeviceInfo) {
        mLogic.setDeviceSuggestionsWithManager(manager);
    }

    @Override
    public Map<String, List<SuggestedDeviceInfo>> getDeviceSuggestionsWithManager(IMediaRouter2Manager manager) {
        return mLogic.getDeviceSuggestionsWithManager(manager);
    }

    @Override
    public void onDeviceSuggestionRequestedWithManager(IMediaRouter2Manager manager) {
        mLogic.onDeviceSuggestionRequestedWithManager(manager);
    }

    // ------------------------------------------------------------------ platform side

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context.  Before the Application exists (Google TV builds MediaRouter in
     * Application.onCreate's call chain, Maps in onResume) ActivityThread.currentApplication() is null; the
     * bound package's context is used then, as TelephonyRegistryAdapter.context().  The system context is
     * returned when no package is bound yet (or it is "android" itself), and when the bound package's context
     * cannot be created: a fallback, not an app context, so permission and package answers made through it are
     * the system context's.
     */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[mediarouter] no package context for " + pkg
                        + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private AudioManager audio() {
        Context ctx = context();
        return ctx == null ? null : ctx.getSystemService(AudioManager.class);
    }

    private final class AndroidHost implements MediaRouterLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int callingPid() {
            return Binder.getCallingPid();
        }

        @Override
        public int callingUserId() {
            return UserHandle.getUserId(Binder.getCallingUid());
        }

        @Override
        public String[] packagesForUid(int uid) {
            Context ctx = context();
            return ctx == null ? null : ctx.getPackageManager().getPackagesForUid(uid);
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null
                    && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public boolean flag(String name) {
            switch (name) {
                case MediaRouterLogic.FLAG_PRIVILEGED_ROUTING_FOR_MRC:
                    return BootFlags.enablePrivilegedRoutingForMediaRoutingControl();
                case MediaRouterLogic.FLAG_HIDE_BT_ADDRESS:
                    return BootFlags.hideBtAddressFromAppsWithoutBtPermission();
                case MediaRouterLogic.FLAG_MIRRORING_IN_MR2:
                    return BootFlags.enableMirroringInMediaRouter2();
                case MediaRouterLogic.FLAG_FULL_SCAN_WITH_MCC:
                    return BootFlags.enableFullScanWithMediaContentControl();
                case MediaRouterLogic.FLAG_ROUTE_VISIBILITY_CONTROL_API:
                    return BootFlags.enableRouteVisibilityControlApi();
                default:
                    throw new IllegalArgumentException("unknown media flag " + name);
            }
        }

        @Override
        public String deviceRouteName() {
            Context ctx = context();
            return ctx == null ? "Phone"
                    : ctx.getResources().getText(com.android.internal.R.string.default_audio_route_name).toString();
        }

        @Override
        public boolean volumeFixed() {
            AudioManager am = audio();
            return am != null && am.isVolumeFixed();
        }

        @Override
        public int musicVolume() {
            AudioManager am = audio();
            return am == null ? 0 : am.getStreamVolume(AudioManager.STREAM_MUSIC);
        }

        @Override
        public int musicMaxVolume() {
            AudioManager am = audio();
            return am == null ? 0 : am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        }

        @Override
        public int builtInSpeakerSuitabilityConfig() {
            Context ctx = context();
            return ctx == null ? MediaRouterLogic.SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER
                    : ctx.getResources().getInteger(
                            com.android.internal.R.integer.config_mediaRouter_builtInSpeakerSuitability);
        }

        @Override
        public boolean isValidActivityComponent(String packageName, String className, String action) {
            Context ctx = context();
            if (ctx == null) return false;
            Intent intent = new Intent(action).setComponent(new ComponentName(packageName, className));
            List<ResolveInfo> r = ctx.getPackageManager().queryIntentActivitiesAsUser(intent, /* flags= */ 0,
                    Binder.getCallingUserHandle());
            return !r.isEmpty();
        }

        @Override
        public Object binderOf(Object x) {
            return ((IInterface) x).asBinder();
        }

        @Override
        public void post(Runnable r) {
            // A callback failure must not reach the "MediaRouterService" thread's uncaught handler (it would end the
            // app process, where AOSP's failure would stay in system_server or be a RemoteException).
            mHandler.post(() -> {
                try {
                    r.run();
                } catch (Throwable t) {
                    AdapterLog.e(TAG, "[mediarouter] posted callback failed: " + t);
                }
            });
        }

        @Override
        public void notifyRouterRegistered(Object router, List<MediaRouterLogic.Route> routes,
                MediaRouterLogic.Session session) {
            try {
                ((IMediaRouter2) router).notifyRouterRegistered(toRoutes(routes), toSession(session));
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[mediarouter] notifyRouterRegistered failed: " + e);
            }
        }

        @Override
        public void notifySessionCreated(Object router, int requestId, MediaRouterLogic.Session session) {
            try {
                ((IMediaRouter2) router).notifySessionCreated(requestId, toSession(session));
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[mediarouter] notifySessionCreated failed: " + e);
            }
        }

        @Override
        public void notifySessionInfoChanged(Object router, MediaRouterLogic.Session session) {
            try {
                ((IMediaRouter2) router).notifySessionInfoChanged(toSession(session));
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[mediarouter] notifySessionInfoChanged failed: " + e);
            }
        }

        @Override
        @SuppressWarnings("unchecked")
        public void notifyDeviceSuggestionsUpdated(Object router, String suggestingPackageName, Object suggestions) {
            try {
                ((IMediaRouter2) router).notifyDeviceSuggestionsUpdated(suggestingPackageName,
                        (List<SuggestedDeviceInfo>) suggestions);
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[mediarouter] notifyDeviceSuggestionsUpdated failed: " + e);
            }
        }

        @Override
        public void log(String message) {
            AdapterLog.i(TAG, "[mediarouter] " + message);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, "[PARTIAL] " + message);
        }
    }
}
