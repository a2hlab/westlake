/*
 * MediaRouterLogic.java
 *
 * The app-facing part of AOSP 17 MediaRouterService (frameworks/base/services/core/java/com/android/
 * server/media/MediaRouterService.java) and MediaRouter2ServiceImpl (MediaRouter2ServiceImpl.java,
 * SystemMediaRoute2Provider.java, LegacyDeviceRouteController.java) for a device with no Bluetooth
 * adapter, no remote display provider and no third-party MediaRoute2ProviderService.  Served in the
 * app process by MediaRouterAdapter ("media_router").
 *
 * What AOSP does on such a device, and therefore what this class does:
 *  - legacy MediaRouter clients (registerClientAsUser ...) are checked (package / uid, cross-user) and
 *    kept as ClientRecords keyed by the client binder.  getState() is always null: an untrusted client
 *    (no CONFIGURE_WIFI_DISPLAY) gets null from ClientRecord.getState, and a trusted one gets
 *    UserRecord.mRouterState, which only updateClientState() builds, and nothing schedules that without
 *    a remote display provider.  No IMediaRouterClient callback is ever made;
 *  - MediaRouter2: the system provider ("com.android.server.media/.SystemMediaRoute2Provider") has one
 *    device route, the built-in speaker (LegacyDeviceRouteController, chosen because there is no
 *    Bluetooth adapter).  A router without system routing permission (MODIFY_AUDIO_ROUTING, or both
 *    BLUETOOTH_CONNECT and BLUETOOTH_SCAN) sees only the default route (a copy of the device route with
 *    id DEFAULT_ROUTE) and the default session; with that permission it sees the device route and the
 *    system session;
 *  - registerRouter2 posts notifyRouterRegistered(routes, session) asynchronously (AOSP: a UserHandler
 *    message, then a oneway call); creating a session on (or transferring to) a system route other than
 *    the default one fails for a router without system routing permission (notifySessionCreated(id,
 *    null)); creating one on the default route answers the default session; transferring to the selected
 *    device route (or, with permission, creating a session on it) records TRANSFER_REASON_APP and the
 *    initiator in the system session and tells every router (notifySessionInfoChanged) when that changed it;
 *  - MediaRouter2Manager registration needs MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL
 *    (SecurityException otherwise), so for an ordinary app every other manager call meets an
 *    unregistered manager: argument checks, then empty / no effect.
 *
 * No Android types: callbacks / routers / managers are Objects whose identity is Host.binderOf(x)
 * (AOSP: x.asBinder(), compared with ==); routes and sessions are the Route / Session descriptors below,
 * which MediaRouterAdapter turns into MediaRoute2Info / RoutingSessionInfo.  Host supplies the caller,
 * the permission answers, the aconfig flags, the audio facts and an asynchronous executor, so the host
 * test drives every branch.
 *
 * Design: doc/design/sub-service/media_router_adapter_design_v3.html
 */
package adapter.media;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;

final class MediaRouterLogic {

    /** The platform side (MediaRouterAdapter.AndroidHost on the device, a fake in the host test). */
    interface Host {
        int callingUid();

        int callingPid();

        /** UserHandle.getUserId(callingUid()). */
        int callingUserId();

        /** PackageManager.getPackagesForUid(uid); null when unknown. */
        String[] packagesForUid(int uid);

        /** Context.checkCallingOrSelfPermission / checkPermission(permission, pid, uid) == GRANTED. */
        boolean hasPermission(String permission);

        /** com.android.media.flags.Flags.<name>() as framework.jar answers it (adapter.core.BootFlags). */
        boolean flag(String name);

        /** R.string.default_audio_route_name in the current configuration ("Phone" / "Tablet" / "TV"). */
        String deviceRouteName();

        /** AudioManager.isVolumeFixed(). */
        boolean volumeFixed();

        /** AudioManager.getStreamVolume(STREAM_MUSIC). */
        int musicVolume();

        /** AudioManager.getStreamMaxVolume(STREAM_MUSIC). */
        int musicMaxVolume();

        /** R.integer.config_mediaRouter_builtInSpeakerSuitability. */
        int builtInSpeakerSuitabilityConfig();

        /**
         * MediaServerUtils.isValidActivityComponentName: the component resolves, for the calling user, to
         * an activity of that package handling the action.
         */
        boolean isValidActivityComponent(String packageName, String className, String action);

        /** x.asBinder(). */
        Object binderOf(Object x);

        /** Run later on the adapter's handler thread (AOSP: UserHandler message + oneway binder call). */
        void post(Runnable r);

        /** IMediaRouter2.notifyRouterRegistered(routes, session). */
        void notifyRouterRegistered(Object router, List<Route> routes, Session session);

        /** IMediaRouter2.notifySessionCreated(requestId, session); session null = creation failed. */
        void notifySessionCreated(Object router, int requestId, Session session);

        /** IMediaRouter2.notifySessionInfoChanged(session). */
        void notifySessionInfoChanged(Object router, Session session);

        /** IMediaRouter2.notifyDeviceSuggestionsUpdated(suggestingPackageName, suggestions). */
        void notifyDeviceSuggestionsUpdated(Object router, String suggestingPackageName, Object suggestions);

        void log(String message);

        /** One "[PARTIAL] ..." line. */
        void logPartial(String message);
    }

    // ------------------------------------------------------------------ AOSP 17 constants

    // Manifest.permission
    static final String CONFIGURE_WIFI_DISPLAY = "android.permission.CONFIGURE_WIFI_DISPLAY";
    static final String MODIFY_AUDIO_ROUTING = "android.permission.MODIFY_AUDIO_ROUTING";
    static final String BLUETOOTH_CONNECT = "android.permission.BLUETOOTH_CONNECT";
    static final String BLUETOOTH_SCAN = "android.permission.BLUETOOTH_SCAN";
    static final String MEDIA_CONTENT_CONTROL = "android.permission.MEDIA_CONTENT_CONTROL";
    static final String MEDIA_ROUTING_CONTROL = "android.permission.MEDIA_ROUTING_CONTROL";
    static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";

    // com.android.media.flags (media_better_together.aconfig)
    static final String FLAG_PRIVILEGED_ROUTING_FOR_MRC = "enable_privileged_routing_for_media_routing_control";
    static final String FLAG_HIDE_BT_ADDRESS = "hide_bt_address_from_apps_without_bt_permission";
    static final String FLAG_MIRRORING_IN_MR2 = "enable_mirroring_in_media_router_2";
    static final String FLAG_FULL_SCAN_WITH_MCC = "enable_full_scan_with_media_content_control";
    static final String FLAG_ROUTE_VISIBILITY_CONTROL_API = "enable_route_visibility_control_api";

    // android.media.MediaRouter.ROUTE_TYPE_REMOTE_DISPLAY
    static final int ROUTE_TYPE_REMOTE_DISPLAY = 1 << 2;

    // android.media.MediaRoute2Info
    static final String ROUTE_ID_DEFAULT = "DEFAULT_ROUTE";
    static final int TYPE_BUILTIN_SPEAKER = 2;           // AudioDeviceInfo.TYPE_BUILTIN_SPEAKER
    static final int PLAYBACK_VOLUME_FIXED = 0;
    static final int PLAYBACK_VOLUME_VARIABLE = 1;
    static final int CONNECTION_STATE_CONNECTED = 2;
    static final String FEATURE_LIVE_AUDIO = "android.media.route.feature.LIVE_AUDIO";
    static final String FEATURE_LIVE_VIDEO = "android.media.route.feature.LIVE_VIDEO";
    static final String FEATURE_LOCAL_PLAYBACK = "android.media.route.feature.LOCAL_PLAYBACK";
    static final int SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER = 0;
    static final int SUITABILITY_STATUS_SUITABLE_FOR_MANUAL_TRANSFER = 1;
    static final int SUITABILITY_STATUS_NOT_SUITABLE_FOR_TRANSFER = 2;

    // android.media.RoutingSessionInfo
    static final int RELEASE_UNSUPPORTED = 0;
    static final int TRANSFER_REASON_FALLBACK = 0;
    static final int TRANSFER_REASON_APP = 2;

    // android.media.MediaRouter2 scanning states
    static final int SCANNING_STATE_NOT_SCANNING = 0;
    static final int SCANNING_STATE_WHILE_INTERACTIVE = 1;
    static final int SCANNING_STATE_SCANNING_FULL = 2;

    // android.media.RouteListingPreference actions
    static final String ACTION_TRANSFER_MEDIA = "android.media.action.TRANSFER_MEDIA";
    static final String ACTION_RESOLVE_MISSING_PERMISSIONS = "android.media.action.RESOLVE_MISSING_PERMISSIONS";

    // UserHandle special ids (UserController.handleIncomingUser)
    static final int USER_CURRENT = -2;
    static final int USER_CURRENT_OR_SELF = -3;

    // SystemMediaRoute2Provider: COMPONENT_NAME.flattenToShortString(), SYSTEM_SESSION_ID;
    // LegacyDeviceRouteController.DEVICE_ROUTE_ID; MediaRouter2Utils.SEPARATOR.
    static final String SYSTEM_PROVIDER_ID = "com.android.server.media/.SystemMediaRoute2Provider";
    static final String SYSTEM_SESSION_ID = "SYSTEM_SESSION";
    static final String DEVICE_ROUTE_ID = "DEVICE_ROUTE";
    static final String SEPARATOR = ":";

    // ------------------------------------------------------------------ descriptors

    /** A MediaRoute2Info as the system provider builds it (originalId; getId() is providerId:originalId). */
    static final class Route {
        final String originalId;
        final String providerId;
        final String name;
        final int type;
        final int volumeHandling;
        final int volume;
        final int volumeMax;
        final List<String> features;
        final int connectionState;
        final boolean systemRoute;
        final int suitabilityStatus;
        final String providerPackageName;   // null for the default route

        Route(String originalId, String providerId, String name, int type, int volumeHandling, int volume,
                int volumeMax, List<String> features, int connectionState, boolean systemRoute,
                int suitabilityStatus, String providerPackageName) {
            this.originalId = originalId;
            this.providerId = providerId;
            this.name = name;
            this.type = type;
            this.volumeHandling = volumeHandling;
            this.volume = volume;
            this.volumeMax = volumeMax;
            this.features = Collections.unmodifiableList(new ArrayList<>(features));
            this.connectionState = connectionState;
            this.systemRoute = systemRoute;
            this.suitabilityStatus = suitabilityStatus;
            this.providerPackageName = providerPackageName;
        }

        String uniqueId() {
            return providerId + SEPARATOR + originalId;
        }
    }

    /** A RoutingSessionInfo of the system provider. */
    static final class Session {
        final String originalId;
        final String clientPackageName;
        final String providerId;
        final boolean systemSession;
        final List<String> selectedRoutes;      // original ids
        final int releaseType;
        final int transferReason;
        final Integer initiatorUserId;          // RoutingSessionInfo.getTransferInitiatorUserHandle(); null = none
        final String initiatorPackageName;

        Session(String originalId, String clientPackageName, String providerId, boolean systemSession,
                List<String> selectedRoutes, int releaseType, int transferReason, Integer initiatorUserId,
                String initiatorPackageName) {
            this.originalId = originalId;
            this.clientPackageName = clientPackageName;
            this.providerId = providerId;
            this.systemSession = systemSession;
            this.selectedRoutes = Collections.unmodifiableList(new ArrayList<>(selectedRoutes));
            this.releaseType = releaseType;
            this.transferReason = transferReason;
            this.initiatorUserId = initiatorUserId;
            this.initiatorPackageName = initiatorPackageName;
        }

        Session withClientPackageName(String pkg) {
            return new Session(originalId, pkg, providerId, systemSession, selectedRoutes, releaseType,
                    transferReason, initiatorUserId, initiatorPackageName);
        }

        Session withoutInitiator() {
            return new Session(originalId, clientPackageName, providerId, systemSession, selectedRoutes,
                    releaseType, transferReason, null, null);
        }
    }

    /** What the adapter passes in for an app-supplied MediaRoute2Info. */
    static final class RouteRef {
        final String uniqueId;
        final String providerId;
        final String originalId;
        final boolean systemRoute;

        RouteRef(String uniqueId, String providerId, String originalId, boolean systemRoute) {
            this.uniqueId = uniqueId;
            this.providerId = providerId;
            this.originalId = originalId;
            this.systemRoute = systemRoute;
        }
    }

    // ------------------------------------------------------------------ records

    private static final class ClientRecord {
        final Object client;
        final int uid;
        final int pid;
        final String packageName;
        final int userId;
        final boolean trusted;
        int routeTypes;
        boolean activeScan;
        String selectedRouteId;
        String groupId;

        ClientRecord(Object client, int uid, int pid, String packageName, int userId, boolean trusted) {
            this.client = client;
            this.uid = uid;
            this.pid = pid;
            this.packageName = packageName;
            this.userId = userId;
            this.trusted = trusted;
        }
    }

    private static final class RouterRecord {
        final Object router;
        final int uid;
        final int pid;
        final String packageName;
        final int userId;
        final boolean hasConfigureWifiDisplay;
        final boolean hasModifyAudioRouting;
        final boolean hasMediaContentControl;
        final boolean hasMediaRoutingControl;
        Object discoveryPreference;
        Object routeListingPreference;
        int scanningState = SCANNING_STATE_NOT_SCANNING;
        final Map<String, Object> deviceSuggestions = new HashMap<>();

        RouterRecord(Object router, int uid, int pid, String packageName, int userId,
                boolean hasConfigureWifiDisplay, boolean hasModifyAudioRouting, boolean hasMediaContentControl,
                boolean hasMediaRoutingControl) {
            this.router = router;
            this.uid = uid;
            this.pid = pid;
            this.packageName = packageName;
            this.userId = userId;
            this.hasConfigureWifiDisplay = hasConfigureWifiDisplay;
            this.hasModifyAudioRouting = hasModifyAudioRouting;
            this.hasMediaContentControl = hasMediaContentControl;
            this.hasMediaRoutingControl = hasMediaRoutingControl;
        }
    }

    private final Host mHost;
    private final Object mLock = new Object();
    // Keyed by binder identity (IBinder equality is identity).
    private final Map<Object, ClientRecord> mAllClientRecords = new IdentityHashMap<>();
    private final Map<Object, RouterRecord> mAllRouterRecords = new IdentityHashMap<>();
    private final AtomicBoolean mPartialLogged = new AtomicBoolean();

    MediaRouterLogic(Host host) {
        mHost = host;
    }

    private void logPartialOnce() {
        if (mPartialLogged.compareAndSet(false, true)) {
            mHost.logPartial("media router: built-in speaker only (no Bluetooth / wired / remote routes); "
                    + "isPlaybackActive does not observe other processes; no output switcher");
        }
    }

    // ------------------------------------------------------------------ caller checks

    /** MediaRouterService.validatePackageName: false for null or a package not of uid. */
    private boolean validatePackageName(int uid, String packageName) {
        if (packageName != null) {
            String[] names = mHost.packagesForUid(uid);
            if (names != null) {
                for (String n : names) {
                    if (n.equals(packageName)) return true;
                }
            }
        }
        return false;
    }

    /**
     * UserController.handleIncomingUser(pid, uid, userId, allowAll=false, ALLOW_FULL_ONLY, name, pkg), as
     * ActivityManager.handleIncomingUser(..., allowAll=false, requireFull=true, ...) reaches it: any user id other than
     * the caller's own (USER_CURRENT included) needs INTERACT_ACROSS_USERS_FULL unless the caller is root / system;
     * without it USER_CURRENT_OR_SELF falls back to the caller's user and everything else is a SecurityException;
     * a special (negative) user left after that is an IllegalArgumentException (ensureNotSpecialUser).  The current
     * user is the app's own here (one user runs apps).
     */
    private int handleIncomingUser(int uid, int userId, String name, String callerPackage) {
        final int callingUserId = mHost.callingUserId();
        if (callingUserId == userId) return userId;
        int targetUserId = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF) ? callingUserId : userId;
        if (uid != ROOT_UID && uid != SYSTEM_UID) {
            if (!mHost.hasPermission(INTERACT_ACROSS_USERS_FULL)) {
                if (userId == USER_CURRENT_OR_SELF) {
                    targetUserId = callingUserId;
                } else {
                    StringBuilder b = new StringBuilder(128);
                    b.append("Permission Denial: ").append(name);
                    if (callerPackage != null) b.append(" from ").append(callerPackage);
                    b.append(" asks to run as user ").append(userId).append(" but is calling from uid ");
                    formatUid(b, uid);
                    b.append("; this requires ").append(INTERACT_ACROSS_USERS_FULL);
                    throw new SecurityException(b.toString());
                }
            }
        }
        if (targetUserId < 0) {
            throw new IllegalArgumentException("Call does not support special user #" + targetUserId);
        }
        return targetUserId;
    }

    // android.os.Process / UserHandle uid layout.
    static final int SYSTEM_UID = 1000;
    static final int FIRST_APPLICATION_UID = 10000;
    static final int FIRST_APP_ZYGOTE_ISOLATED_UID = 90000;
    static final int FIRST_ISOLATED_UID = 99000;
    static final int LAST_ISOLATED_UID = 99999;
    static final int PER_USER_RANGE = 100000;

    /** UserHandle.formatUid (no private-compute-core uid is an app's). */
    static void formatUid(StringBuilder sb, int uid) {
        if (uid < FIRST_APPLICATION_UID) {
            sb.append(uid);
            return;
        }
        sb.append('u').append(uid / PER_USER_RANGE);
        int appId = uid % PER_USER_RANGE;
        if (appId >= FIRST_APP_ZYGOTE_ISOLATED_UID && appId <= LAST_ISOLATED_UID) {
            if (appId > FIRST_ISOLATED_UID) {
                sb.append('i').append(appId - FIRST_ISOLATED_UID);
            } else {
                sb.append("ai").append(appId - FIRST_APP_ZYGOTE_ISOLATED_UID);
            }
        } else if (appId >= FIRST_APPLICATION_UID) {
            sb.append('a').append(appId - FIRST_APPLICATION_UID);
        } else {
            sb.append('s').append(appId);
        }
    }

    /**
     * MediaRouter2ServiceImpl.checkCallerHasSystemRoutingPermissions.  Evaluated at each use: AOSP records it at
     * registration and refreshes it when the app's permissions change (maybeUpdateSystemRoutingPermissionLocked,
     * which also sends updated routes / session); here a grant takes effect at the next call, without that push
     * ([PARTIAL]).
     */
    private boolean hasSystemRoutingPermissions() {
        return mHost.hasPermission(MODIFY_AUDIO_ROUTING)
                || (mHost.hasPermission(BLUETOOTH_CONNECT) && mHost.hasPermission(BLUETOOTH_SCAN));
    }

    /**
     * MediaRouter2ServiceImpl.checkMediaRoutingControlPermission.  AOSP asks PermissionChecker for data delivery
     * (the permission and its app-op); this is the permission alone.  Only a privileged holder can differ, and
     * such holders are outside this device model ([PARTIAL]).
     */
    private boolean hasMediaRoutingControl() {
        if (!mHost.flag(FLAG_PRIVILEGED_ROUTING_FOR_MRC)) return false;
        return mHost.hasPermission(MEDIA_ROUTING_CONTROL);
    }

    private boolean hasPrivilegedRoutingPermissions() {
        return mHost.hasPermission(MEDIA_CONTENT_CONTROL) || hasMediaRoutingControl();
    }

    /** MediaRouter2ServiceImpl.enforcePrivilegedRoutingPermissions. */
    private void enforcePrivilegedRoutingPermissions() {
        if (mHost.hasPermission(MEDIA_CONTENT_CONTROL)) return;
        if (!hasMediaRoutingControl()) {
            throw new SecurityException("Must hold MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL permissions.");
        }
    }

    private static boolean isEmpty(String s) {
        return s == null || s.isEmpty();
    }

    // ------------------------------------------------------------------ system provider state

    /** LegacyDeviceRouteController.createRouteFromAudioInfo, built-in speaker (no AudioRoutesInfo mapping). */
    Route deviceRoute() {
        List<String> features = new ArrayList<>();
        features.add(FEATURE_LIVE_AUDIO);
        features.add(FEATURE_LIVE_VIDEO);
        features.add(FEATURE_LOCAL_PLAYBACK);
        // As the system provider publishes it: MediaRoute2Provider.setProviderState stamps the provider's
        // package (MediaRoute2ProviderInfo.Builder.setUniqueId) on every route of its provider info.
        return new Route(DEVICE_ROUTE_ID, SYSTEM_PROVIDER_ID, mHost.deviceRouteName(), TYPE_BUILTIN_SPEAKER,
                mHost.volumeFixed() ? PLAYBACK_VOLUME_FIXED : PLAYBACK_VOLUME_VARIABLE,
                mHost.musicVolume(), mHost.musicMaxVolume(), features, CONNECTION_STATE_CONNECTED,
                /* systemRoute= */ true, builtInSpeakerSuitability(), SYSTEM_PROVIDER_PACKAGE);
    }

    // SystemMediaRoute2Provider.COMPONENT_NAME.getPackageName().
    static final String SYSTEM_PROVIDER_PACKAGE = "com.android.server.media";

    /** DeviceRouteController.getBuiltInSpeakerSuitabilityStatus. */
    private int builtInSpeakerSuitability() {
        int s = mHost.builtInSpeakerSuitabilityConfig();
        switch (s) {
            case SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER:
            case SUITABILITY_STATUS_SUITABLE_FOR_MANUAL_TRANSFER:
            case SUITABILITY_STATUS_NOT_SUITABLE_FOR_TRANSFER:
                return s;
            default:
                return SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER;
        }
    }

    /**
     * SystemMediaRoute2Provider.updateSessionInfosIfNeeded: mDefaultRoute is the selected device route
     * renamed ROUTE_ID_DEFAULT, setSystemRoute(true), providerId set (the address, which the built-in
     * speaker does not have, is cleared under hide_bt_address_from_apps_without_bt_permission).  It is built
     * from the device route controller's route, so it carries no provider package.
     */
    Route defaultRoute() {
        Route d = deviceRoute();
        return new Route(ROUTE_ID_DEFAULT, SYSTEM_PROVIDER_ID, d.name, d.type, d.volumeHandling, d.volume,
                d.volumeMax, d.features, d.connectionState, true, d.suitabilityStatus, null);
    }

    // The system session's transfer reason and initiator (SystemMediaRoute2Provider.updateSessionInfosIfNeeded):
    // FALLBACK and none until a router transfers to (or creates a session on) the selected device route.
    private int mTransferReason = TRANSFER_REASON_FALLBACK;
    private Integer mInitiatorUserId;
    private String mInitiatorPackageName;

    /** The system session: selected = [DEVICE_ROUTE], LegacyDeviceRouteController release type. */
    Session systemSession() {
        synchronized (mLock) {
            return new Session(SYSTEM_SESSION_ID, "", SYSTEM_PROVIDER_ID, true,
                    Collections.singletonList(DEVICE_ROUTE_ID), RELEASE_UNSUPPORTED, mTransferReason,
                    mInitiatorUserId, mInitiatorPackageName);
        }
    }

    /** mDefaultSessionInfo: selected = [DEFAULT_ROUTE], RELEASE_UNSUPPORTED, the system session's reason / initiator. */
    Session defaultSession() {
        synchronized (mLock) {
            return new Session(SYSTEM_SESSION_ID, "", SYSTEM_PROVIDER_ID, true,
                    Collections.singletonList(ROUTE_ID_DEFAULT), RELEASE_UNSUPPORTED, mTransferReason,
                    mInitiatorUserId, mInitiatorPackageName);
        }
    }

    /**
     * SystemMediaRoute2Provider.transferToRoute to the selected device route with TRANSFER_REASON_APP: the pending
     * request matches the selected route, so updateSessionInfosIfNeeded takes its reason and initiator.  True when
     * the session changed (then notifyGlobalSessionInfoUpdated); an identical repeat changes nothing.
     */
    private boolean transferToSelectedDeviceRoute(RouterRecord initiator) {
        synchronized (mLock) {
            if (mTransferReason == TRANSFER_REASON_APP && Objects.equals(mInitiatorUserId, initiator.userId)
                    && Objects.equals(mInitiatorPackageName, initiator.packageName)) {
                return false;
            }
            mTransferReason = TRANSFER_REASON_APP;
            mInitiatorUserId = initiator.userId;
            mInitiatorPackageName = initiator.packageName;
            return true;
        }
    }

    /** RouterRecord.maybeClearTransferInitiatorIdentity: only the initiating app sees who initiated. */
    private static Session forRouter(Session s, RouterRecord r) {
        if (Objects.equals(s.initiatorUserId, r.userId) && Objects.equals(s.initiatorPackageName, r.packageName)) {
            return s;
        }
        return s.initiatorUserId == null && s.initiatorPackageName == null ? s : s.withoutInitiator();
    }

    /**
     * UserHandler.onSessionInfoChangedOnHandler for the system provider: routers with system routing permission
     * get the system session, the others the default session (each through maybeClearTransferInitiatorIdentity).
     */
    private void postSystemSessionChanged() {
        final List<RouterRecord> routers;
        synchronized (mLock) {
            routers = new ArrayList<>(mAllRouterRecords.values());
        }
        mHost.post(() -> {
            boolean system = hasSystemRoutingPermissions();
            for (RouterRecord r : routers) {
                mHost.notifySessionInfoChanged(r.router, forRouter(system ? systemSession() : defaultSession(), r));
            }
        });
    }

    // ------------------------------------------------------------------ legacy MediaRouter (MediaRouterService)

    void registerClientAsUser(Object client, String packageName, int userId) {
        final int uid = mHost.callingUid();
        if (!validatePackageName(uid, packageName)) {
            throw new SecurityException("packageName must match the calling uid");
        }
        final int pid = mHost.callingPid();
        final int resolvedUserId = handleIncomingUser(uid, userId, "registerClientAsUser", packageName);
        final boolean trusted = mHost.hasPermission(CONFIGURE_WIFI_DISPLAY);
        final Object binder = mHost.binderOf(client);
        synchronized (mLock) {
            if (mAllClientRecords.get(binder) == null) {
                mAllClientRecords.put(binder,
                        new ClientRecord(client, uid, pid, packageName, resolvedUserId, trusted));
            }
        }
        logPartialOnce();
    }

    void registerClientGroupId(Object client, String groupId) {
        if (!mHost.hasPermission(CONFIGURE_WIFI_DISPLAY)) {
            mHost.log("Ignoring client group request because the client doesn't have the "
                    + "CONFIGURE_WIFI_DISPLAY permission.");
            return;
        }
        synchronized (mLock) {
            ClientRecord r = mAllClientRecords.get(mHost.binderOf(client));
            if (r == null) {
                mHost.log("Ignoring group id register request of a unregistered client.");
                return;
            }
            // No global route to report as the group's selection: MSG_NOTIFY_GROUP_ROUTE_SELECTED sends
            // onGroupRouteSelected only for a group whose mSelectedRouteId is set by a trusted explicit
            // selection of a global route, and there are none here.
            r.groupId = groupId;
        }
    }

    void unregisterClient(Object client) {
        synchronized (mLock) {
            mAllClientRecords.remove(mHost.binderOf(client));
        }
    }

    /** Always null here: see the class comment. */
    Object getState(Object client) {
        synchronized (mLock) {
            mAllClientRecords.get(mHost.binderOf(client));
        }
        return null;
    }

    /** True only for a registered client whose uid has active playback; see [PARTIAL]. */
    boolean isPlaybackActive(Object client) {
        synchronized (mLock) {
            if (mAllClientRecords.get(mHost.binderOf(client)) == null) return false;
        }
        logPartialOnce();
        return false;
    }

    void setBluetoothA2dpOn(Object client, boolean on) {
        if (client == null) {
            throw new IllegalArgumentException("client must not be null");
        }
        // AudioService.setBluetoothA2dpOn (or nothing under disable_set_bluetooth_ad2p_on_calls): no Bluetooth.
    }

    void setDiscoveryRequest(Object client, int routeTypes, boolean activeScan) {
        synchronized (mLock) {
            ClientRecord r = mAllClientRecords.get(mHost.binderOf(client));
            if (r == null) return;
            if (!r.trusted) {
                routeTypes &= ~ROUTE_TYPE_REMOTE_DISPLAY;
            }
            r.routeTypes = routeTypes;
            r.activeScan = activeScan;
        }
    }

    void setSelectedRoute(Object client, String routeId, boolean explicit) {
        synchronized (mLock) {
            ClientRecord r = mAllClientRecords.get(mHost.binderOf(client));
            if (r == null) return;
            // Recorded; selecting / unselecting a global route needs explicit && trusted and a global
            // route, and there are no global routes on this device.
            r.selectedRouteId = routeId;
        }
    }

    void requestSetVolume(Object client, String routeId, int volume) {
        Objects.requireNonNull(routeId, "routeId must not be null");
        // A registered client's request goes to the UserHandler, which applies it to a published global
        // route with that id; there are none.
    }

    void requestUpdateVolume(Object client, String routeId, int direction) {
        Objects.requireNonNull(routeId, "routeId must not be null");
    }

    // ------------------------------------------------------------------ MediaRouter2

    List<Route> getSystemRoutes(String callerPackageName, boolean isProxyRouter) {
        if (!validatePackageName(mHost.callingUid(), callerPackageName)) {
            throw new SecurityException("callerPackageName does not match calling uid.");
        }
        boolean permitted = isProxyRouter ? hasPrivilegedRoutingPermissions() : hasSystemRoutingPermissions();
        List<Route> out = new ArrayList<>();
        if (permitted) {
            out.add(deviceRoute());   // providerInfo.getRoutes(): the device route (no Bluetooth routes)
        } else {
            out.add(defaultRoute());
        }
        logPartialOnce();
        return out;
    }

    /** IMediaRouterService.getSystemSessionInfo(): callerPackageName null, targetPackageName null. */
    Session getSystemSessionInfo() {
        return systemSessionInfo(null, null, false);
    }

    Session getSystemSessionInfoForPackage(String callerPackageName, String targetPackageName) {
        final int uid = mHost.callingUid();
        if (!validatePackageName(uid, callerPackageName)) {
            throw new SecurityException("callerPackageName does not match calling uid.");
        }
        // setDeviceRouteSelected: a legacy client of targetPackageName selected mDefaultAudioRouteId, which the
        // legacy MediaRouter does on every rebind (publishClientSelectedRoute of its default audio route).
        boolean setDeviceRouteSelected = false;
        final int userId = mHost.callingUserId();
        synchronized (mLock) {
            for (ClientRecord r : mAllClientRecords.values()) {
                if (r.userId == userId && Objects.equals(r.packageName, targetPackageName)
                        && LEGACY_DEFAULT_AUDIO_ROUTE_ID.equals(r.selectedRouteId)) {
                    setDeviceRouteSelected = true;
                    break;
                }
            }
        }
        return systemSessionInfo(callerPackageName, targetPackageName, setDeviceRouteSelected);
    }

    // MediaRouterService.mDefaultAudioRouteId: the id of the legacy "default audio" system route
    // (com.android.internal.R.string.default_audio_route_id = "default_audio_route").
    static final String LEGACY_DEFAULT_AUDIO_ROUTE_ID = "default_audio_route";

    /** MediaRouter2ServiceImpl.getSystemSessionInfo(callerPackageName, targetPackageName, setDeviceRouteSelected). */
    private Session systemSessionInfo(String callerPackageName, String targetPackageName,
            boolean setDeviceRouteSelected) {
        boolean permitted = targetPackageName == null
                ? hasSystemRoutingPermissions()
                : hasPrivilegedRoutingPermissions();
        if (permitted) {
            if (!mHost.flag(FLAG_MIRRORING_IN_MR2) && setDeviceRouteSelected) {
                // generateDeviceRouteSelectedSessionInfo: device route selected, no Bluetooth to transfer to.
                return systemSession().withClientPackageName(targetPackageName);
            }
            // getSessionForPackage(target): a copy of the system session with the target as client package
            // (null for a null target); no per-app overrides without mirroring providers.
            return systemSession().withClientPackageName(targetPackageName);
        }
        return defaultSession().withClientPackageName(targetPackageName);
    }

    /**
     * showMediaOutputSwitcherWithRouter2.  AOSP shows SystemUI's switcher and answers true for a foreground
     * caller; there is no SystemUI output switcher here, so the answer is false ([PARTIAL]).
     */
    boolean showMediaOutputSwitcherWithRouter2(String packageName, boolean hasSessionToken,
            int sessionUid, java.util.function.Supplier<String> sessionOwnerPackage) {
        int callerUid = mHost.callingUid();
        if (!validatePackageName(callerUid, packageName)) {
            throw new SecurityException("packageName must match the calling identity");
        }
        if (hasSessionToken && mHost.flag(FLAG_ROUTE_VISIBILITY_CONTROL_API)) {
            // AOSP builds the MediaController for the owner only here, under the flag.
            String sessionOwnerPackageName = sessionOwnerPackage.get();
            if (callerUid != sessionUid && !Objects.equals(sessionOwnerPackageName, packageName)) {
                throw new SecurityException("showMediaOutputSwitcherWithRouter2: The caller (uid=" + callerUid
                        + ", pkg=" + packageName + ") must own the provided session token (owned by uid="
                        + sessionUid + ",pkg=" + sessionOwnerPackageName + ")");
            }
        }
        logPartialOnce();
        return false;
    }

    void registerRouter2(Object router, String packageName) {
        final int uid = mHost.callingUid();
        // MediaRouterService.registerRouter2 validates the package before MediaRouter2ServiceImpl checks
        // its arguments.
        if (!validatePackageName(uid, packageName)) {
            throw new SecurityException("packageName must match the calling uid");
        }
        Objects.requireNonNull(router, "router must not be null");
        if (isEmpty(packageName)) {
            throw new IllegalArgumentException("packageName must not be empty");
        }
        final int pid = mHost.callingPid();
        final int userId = mHost.callingUserId();
        boolean wifiDisplay = mHost.hasPermission(CONFIGURE_WIFI_DISPLAY);
        boolean audioRouting = mHost.hasPermission(MODIFY_AUDIO_ROUTING);
        boolean contentControl = mHost.hasPermission(MEDIA_CONTENT_CONTROL);
        boolean routingControl = hasMediaRoutingControl();
        final Object binder = mHost.binderOf(router);
        final RouterRecord record;
        synchronized (mLock) {
            if (mAllRouterRecords.get(binder) != null) {
                mHost.log("registerRouter2Locked: Same router already exists. packageName=" + packageName);
                return;
            }
            record = new RouterRecord(router, uid, pid, packageName, userId, wifiDisplay, audioRouting,
                    contentControl, routingControl);
            mAllRouterRecords.put(binder, record);
        }
        logPartialOnce();
        // UserHandler.notifyRouterRegistered, posted: routes visible to the router and the session.  AOSP
        // sends it even if the router unregistered in between (the message holds the record).
        mHost.post(() -> {
            List<Route> routes = new ArrayList<>();
            Session session;
            if (hasSystemRoutingPermissions()) {
                routes.add(deviceRoute());
                session = systemSession();
            } else {
                routes.add(defaultRoute());
                session = defaultSession();
            }
            mHost.notifyRouterRegistered(record.router, routes, session);
        });
    }

    void unregisterRouter2(Object router) {
        Objects.requireNonNull(router, "router must not be null");
        synchronized (mLock) {
            if (mAllRouterRecords.remove(mHost.binderOf(router)) == null) {
                mHost.log("Ignoring unregistering unknown router");
            }
        }
    }

    private static void validateScanningStateValue(int scanningState) {
        if (scanningState != SCANNING_STATE_NOT_SCANNING
                && scanningState != SCANNING_STATE_WHILE_INTERACTIVE
                && scanningState != SCANNING_STATE_SCANNING_FULL) {
            throw new IllegalArgumentException("Scanning state " + scanningState + " is not valid.");
        }
    }

    void updateScanningStateWithRouter2(Object router, int scanningState) {
        Objects.requireNonNull(router, "router must not be null");
        validateScanningStateValue(scanningState);
        synchronized (mLock) {
            RouterRecord r = mAllRouterRecords.get(mHost.binderOf(router));
            if (r == null) return;
            boolean scanViaContentControl = mHost.flag(FLAG_FULL_SCAN_WITH_MCC) && r.hasMediaContentControl;
            if (scanningState == SCANNING_STATE_SCANNING_FULL && !scanViaContentControl
                    && !r.hasMediaRoutingControl) {
                throw new SecurityException("Screen off scan requires MEDIA_ROUTING_CONTROL");
            }
            r.scanningState = scanningState;
        }
    }

    void setDiscoveryRequestWithRouter2(Object router, Object preference) {
        Objects.requireNonNull(router, "router must not be null");
        Objects.requireNonNull(preference, "preference must not be null");
        synchronized (mLock) {
            RouterRecord r = mAllRouterRecords.get(mHost.binderOf(router));
            if (r == null) {
                mHost.log("Ignoring updating discoveryRequest of null routerRecord.");
                return;
            }
            // No provider discovers anything new; the preference is only recorded.
            r.discoveryPreference = preference;
        }
    }

    /**
     * setRouteListingPreference.  The two optional component names must belong to the caller and resolve
     * to an activity for their action (MediaRouter2ServiceImpl.verifyActivityComponentName).
     */
    void setRouteListingPreference(Object router, Object preference, String linkedPkg, String linkedCls,
            String missingPermsPkg, String missingPermsCls) {
        verifyActivityComponentName(linkedPkg, linkedCls, ACTION_TRANSFER_MEDIA);
        verifyActivityComponentName(missingPermsPkg, missingPermsCls, ACTION_RESOLVE_MISSING_PERMISSIONS);
        synchronized (mLock) {
            RouterRecord r = mAllRouterRecords.get(mHost.binderOf(router));
            if (r == null) {
                mHost.log("Ignoring updating route listing of null routerRecord.");
                return;
            }
            r.routeListingPreference = preference;
        }
    }

    // android.os.Process.ROOT_UID / SHELL_UID (MediaServerUtils.enforcePackageName trusts them).
    static final int ROOT_UID = 0;
    static final int SHELL_UID = 2000;

    /** MediaServerUtils.enforcePackageName + isValidActivityComponentName; null component = nothing to check. */
    private void verifyActivityComponentName(String pkg, String cls, String action) {
        if (pkg == null && cls == null) return;
        int uid = mHost.callingUid();
        if (uid != ROOT_UID && uid != SHELL_UID) {
            if (isEmpty(pkg)) {
                throw new IllegalArgumentException("packageName may not be empty");
            }
            if (!validatePackageName(uid, pkg)) {
                String[] names = mHost.packagesForUid(uid);
                throw new IllegalArgumentException("packageName does not belong to the calling uid; pkg=" + pkg
                        + ", uid=" + uid + " (" + java.util.Arrays.toString(names) + ")");
            }
        }
        if (!mHost.isValidActivityComponent(pkg, cls, action)) {
            throw new IllegalArgumentException("Unable to resolve ComponentInfo{" + pkg + "/" + cls
                    + "} to a valid activity for " + action);
        }
    }

    void setRouteVolumeWithRouter2(Object router, RouteRef route, int volume) {
        Objects.requireNonNull(router, "router must not be null");
        Objects.requireNonNull(route, "route must not be null");
        // A registered router's request reaches SystemMediaRoute2Provider.setRouteVolume, then
        // LegacyDeviceRouteController.setVolume, which does nothing (or notifyRequestFailed for a route
        // that is not selected, which the router never sees for DUMMY_REQUEST_ID).
    }

    void requestCreateSessionWithRouter2(Object router, int requestId, long managerRequestId,
            Object oldSession, RouteRef route) {
        Objects.requireNonNull(router, "router must not be null");
        Objects.requireNonNull(oldSession, "oldSession must not be null");
        Objects.requireNonNull(route, "route must not be null");
        final RouterRecord r;
        synchronized (mLock) {
            r = mAllRouterRecords.get(mHost.binderOf(router));
        }
        if (r == null) return;
        if (managerRequestId != MANAGER_REQUEST_ID_NONE) {
            // A manager request id: there is no manager (registration needs privileged permissions).
            postSessionCreated(r, requestId, null);
            return;
        }
        String defaultRouteId = defaultRoute().uniqueId();
        if (route.systemRoute && !hasSystemRoutingPermissions() && !Objects.equals(route.uniqueId, defaultRouteId)) {
            mHost.log("MODIFY_AUDIO_ROUTING permission is required to transfer to " + route.uniqueId);
            postSessionCreated(r, requestId, null);
            return;
        }
        if (!SYSTEM_PROVIDER_ID.equals(route.providerId)) {
            // findProvider(route.getProviderId()) == null: no other provider exists here.
            postSessionCreated(r, requestId, null);
            return;
        }
        if (ROUTE_ID_DEFAULT.equals(route.originalId)) {
            // SystemMediaRoute2Provider.requestCreateSession: notifySessionCreated(mDefaultSessionInfo);
            // onSessionCreatedOnHandler keeps it (a system session) or substitutes the default session for a
            // router without system routing permission: the same session either way.
            postSessionCreated(r, requestId, forRouter(defaultSession(), r));
            return;
        }
        if (DEVICE_ROUTE_ID.equals(route.originalId)) {
            // Only a router with system routing permission gets here.  requestCreateSession -> transferToRoute
            // (DEVICE_ROUTE, TRANSFER_REASON_APP, this router as initiator): the route stays selected, the
            // session takes reason APP and the initiator; reportPendingSessionRequestResultLockedIfNeeded answers
            // the request with that session, then notifyGlobalSessionInfoUpdated if it changed.
            boolean changed = transferToSelectedDeviceRoute(r);
            postSessionCreated(r, requestId, forRouter(systemSession(), r));
            if (changed) postSystemSessionChanged();
            return;
        }
        // An unknown route of the system provider: the device route controller cannot transfer to it and
        // the pending request fails.
        postSessionCreated(r, requestId, null);
    }

    // android.media.MediaRouter2Manager.REQUEST_ID_NONE
    static final long MANAGER_REQUEST_ID_NONE = 0;

    private void postSessionCreated(RouterRecord r, int requestId, Session session) {
        mHost.post(() -> mHost.notifySessionCreated(r.router, requestId, session));
    }

    private static void checkSessionArgs(Object router, String uniqueSessionId, RouteRef route) {
        Objects.requireNonNull(router, "router must not be null");
        Objects.requireNonNull(route, "route must not be null");
        if (isEmpty(uniqueSessionId)) {
            throw new IllegalArgumentException("uniqueSessionId must not be empty");
        }
    }

    void selectRouteWithRouter2(Object router, String uniqueSessionId, RouteRef route) {
        checkSessionArgs(router, uniqueSessionId, route);
        // Reaches LegacyDeviceRouteController.selectRoute: nothing to select alongside the built-in speaker.
    }

    void deselectRouteWithRouter2(Object router, String uniqueSessionId, RouteRef route) {
        checkSessionArgs(router, uniqueSessionId, route);
    }

    void transferToRouteWithRouter2(Object router, String uniqueSessionId, RouteRef route) {
        checkSessionArgs(router, uniqueSessionId, route);
        final RouterRecord r;
        synchronized (mLock) {
            r = mAllRouterRecords.get(mHost.binderOf(router));
        }
        if (r == null) return;
        String defaultRouteId = defaultRoute().uniqueId();
        if (route.systemRoute && !hasSystemRoutingPermissions() && !Objects.equals(route.uniqueId, defaultRouteId)) {
            // RouterRecord.notifySessionCreationFailed(toOriginalRequestId(DUMMY_REQUEST_ID)).
            postSessionCreated(r, ORIGINAL_DUMMY_REQUEST_ID, null);
            return;
        }
        // transferToRouteOnHandler.checkArgumentsForSessionControl: the route's provider must exist, and the
        // session must be the system provider's (no other session is mapped to a router here).
        if (!SYSTEM_PROVIDER_ID.equals(route.providerId) || !SYSTEM_PROVIDER_ID.equals(providerIdOf(uniqueSessionId))) {
            mHost.log("Ignoring transferring to route " + route.uniqueId + " in session " + uniqueSessionId);
            return;
        }
        // SystemMediaRoute2Provider.transferToRoute(..., TRANSFER_REASON_APP): DEFAULT_ROUTE resolves to the selected
        // device route.  MediaRouter2 sends a transfer to the already selected route on purpose, to record the reason
        // and initiator: the session takes reason APP and this router as initiator, and every router is told
        // (notifySessionInfoChanged) when that changed it.  Any other route is not a device route here: nothing.
        if (ROUTE_ID_DEFAULT.equals(route.originalId) || DEVICE_ROUTE_ID.equals(route.originalId)) {
            if (transferToSelectedDeviceRoute(r)) postSystemSessionChanged();
        }
    }

    /** MediaRouter2Utils.getProviderId: the part before the first separator; null without one. */
    private static String providerIdOf(String uniqueId) {
        int i = uniqueId.indexOf(SEPARATOR);
        return i < 0 ? null : uniqueId.substring(0, i);
    }

    // MediaRouter2ServiceImpl.toOriginalRequestId(DUMMY_REQUEST_ID): DUMMY_REQUEST_ID = -1, the low 32 bits.
    static final int ORIGINAL_DUMMY_REQUEST_ID = -1;

    void setSessionVolumeWithRouter2(Object router, String uniqueSessionId, int volume) {
        Objects.requireNonNull(router, "router must not be null");
        Objects.requireNonNull(uniqueSessionId, "uniqueSessionId must not be null");
        if (isEmpty(uniqueSessionId)) {
            throw new IllegalArgumentException("uniqueSessionId must not be empty");
        }
        // SystemMediaRoute2Provider.setSessionVolume does nothing.
    }

    void releaseSessionWithRouter2(Object router, String uniqueSessionId) {
        Objects.requireNonNull(router, "router must not be null");
        if (isEmpty(uniqueSessionId)) {
            throw new IllegalArgumentException("uniqueSessionId must not be empty");
        }
        // SystemMediaRoute2Provider.releaseSession -> LegacyDeviceRouteController.releaseRoutingSession:
        // nothing.
    }

    void setDeviceSuggestionsWithRouter2(Object router, Object suggestions) {
        Objects.requireNonNull(router, "router must not be null");
        final RouterRecord self;
        final List<RouterRecord> samePackage = new ArrayList<>();
        synchronized (mLock) {
            self = mAllRouterRecords.get(mHost.binderOf(router));
            if (self == null) {
                mHost.log("Ignoring set device suggestion for unknown router");
                return;
            }
            if (suggestions != null) {
                // A copy, as the binder parcel would make (the app keeps its own list).
                self.deviceSuggestions.put(self.packageName,
                        suggestions instanceof List ? new ArrayList<>((List<?>) suggestions) : suggestions);
            } else {
                self.deviceSuggestions.remove(self.packageName);
            }
            for (RouterRecord r : mAllRouterRecords.values()) {
                if (Objects.equals(r.packageName, self.packageName)) samePackage.add(r);
            }
        }
        // notifyDeviceSuggestionsUpdatedOnHandler: every router of the package (managers: none).
        mHost.post(() -> {
            for (RouterRecord r : samePackage) {
                mHost.notifyDeviceSuggestionsUpdated(r.router, self.packageName, suggestions);
            }
        });
    }

    Map<String, Object> getDeviceSuggestionsWithRouter2(Object router) {
        Objects.requireNonNull(router, "router must not be null");
        synchronized (mLock) {
            RouterRecord r = mAllRouterRecords.get(mHost.binderOf(router));
            if (r == null) {
                mHost.log("Attempted to get device suggestion for unknown router");
                return Collections.emptyMap();
            }
            return new HashMap<>(r.deviceSuggestions);
        }
    }

    // ------------------------------------------------------------------ MediaRouter2Manager

    /** registerManager: privileged only; an app holding the permission is beyond this device model. */
    void registerManager(Object manager, String callerPackageName) {
        if (!validatePackageName(mHost.callingUid(), callerPackageName)) {
            throw new SecurityException("callerPackageName must match the calling uid");
        }
        Objects.requireNonNull(manager, "manager must not be null");
        if (isEmpty(callerPackageName)) {
            throw new IllegalArgumentException("callerPackageName must not be empty");
        }
        enforcePrivilegedRoutingPermissions();
        managerNotSupported("registerManager");
    }

    void registerProxyRouter(Object manager, String callerPackageName, String targetPackageName,
            Object targetUser) {
        if (!validatePackageName(mHost.callingUid(), callerPackageName)) {
            throw new SecurityException("callerPackageName must match the calling uid");
        }
        Objects.requireNonNull(manager, "manager must not be null");
        Objects.requireNonNull(targetUser, "targetUser must not be null");
        if (isEmpty(targetPackageName)) {
            throw new IllegalArgumentException("targetPackageName must not be empty");
        }
        enforcePrivilegedRoutingPermissions();
        managerNotSupported("registerProxyRouter");
    }

    /**
     * A caller that passed the privileged check (only a privileged app can) would be registered in AOSP.
     * This device model has no privileged media-routing holder; refuse loudly rather than fake a manager.
     */
    private void managerNotSupported(String what) {
        mHost.logPartial("media router: " + what + " by a MEDIA_CONTENT_CONTROL / MEDIA_ROUTING_CONTROL "
                + "holder is not modelled; no manager registered");
        throw new UnsupportedOperationException(what + ": MediaRouter2Manager is not supported on this device");
    }

    // Every other manager call meets an unregistered manager (no manager can register).

    static void requireManager(Object manager) {
        Objects.requireNonNull(manager, "manager must not be null");
    }

    static void requireSessionId(String uniqueSessionId) {
        if (isEmpty(uniqueSessionId)) {
            throw new IllegalArgumentException("uniqueSessionId must not be empty");
        }
    }

    void updateScanningState(Object manager, int scanningState) {
        requireManager(manager);
        validateScanningStateValue(scanningState);
    }

    void unregisterManager(Object manager) {
        requireManager(manager);
    }

    void setRouteVolumeWithManager(Object manager, RouteRef route) {
        requireManager(manager);
        Objects.requireNonNull(route, "route must not be null");
    }

    void requestCreateSessionWithManager(Object manager, Object oldSession, RouteRef route) {
        requireManager(manager);
        Objects.requireNonNull(oldSession, "oldSession must not be null");
        Objects.requireNonNull(route, "route must not be null");
    }

    void selectOrDeselectRouteWithManager(Object manager, String uniqueSessionId, RouteRef route) {
        requireManager(manager);
        requireSessionId(uniqueSessionId);
        Objects.requireNonNull(route, "route must not be null");
    }

    void transferToRouteWithManager(Object manager, String uniqueSessionId, RouteRef route,
            Object transferInitiatorUserHandle, String transferInitiatorPackageName) {
        requireManager(manager);
        requireSessionId(uniqueSessionId);
        Objects.requireNonNull(route, "route must not be null");
        Objects.requireNonNull(transferInitiatorUserHandle);
        Objects.requireNonNull(transferInitiatorPackageName);
    }

    void sessionCallWithManager(Object manager, String uniqueSessionId) {
        requireManager(manager);
        requireSessionId(uniqueSessionId);
    }

    /** getRemoteSessions / getSystemSessionOverridesAppIds of an unregistered manager. */
    <T> List<T> emptyManagerList(Object manager) {
        requireManager(manager);
        return Collections.emptyList();
    }

    void setDeviceSuggestionsWithManager(Object manager) {
        requireManager(manager);
    }

    <T> Map<String, T> getDeviceSuggestionsWithManager(Object manager) {
        requireManager(manager);
        return Collections.emptyMap();
    }

    void onDeviceSuggestionRequestedWithManager(Object manager) {
        requireManager(manager);
    }

    // ------------------------------------------------------------------ views for the host test

    int clientCount() {
        synchronized (mLock) {
            return mAllClientRecords.size();
        }
    }

    int routerCount() {
        synchronized (mLock) {
            return mAllRouterRecords.size();
        }
    }

    /** Recorded discovery route types of a legacy client; -1 when not registered. */
    int clientRouteTypes(Object client) {
        synchronized (mLock) {
            ClientRecord r = mAllClientRecords.get(mHost.binderOf(client));
            return r == null ? -1 : r.routeTypes;
        }
    }

    /** showMediaOutputSwitcherWithProxyRouter: AOSP dereferences the missing ManagerRecord (NPE). */
    boolean showMediaOutputSwitcherWithProxyRouter(Object manager) {
        Objects.requireNonNull(manager, "Proxy router must not be null");
        throw new NullPointerException("Attempt to read from field 'java.lang.String "
                + "com.android.server.media.MediaRouter2ServiceImpl$ManagerRecord.mTargetPackageName' "
                + "on a null object reference");
    }
}
