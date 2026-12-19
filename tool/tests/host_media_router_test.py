#!/usr/bin/env python3
"""Host test of the media router (adapter.media.MediaRouterLogic), R-ADP-081.

MediaRouterLogic has no Android types: its platform side is the Host interface, replaced here by a fake with the
caller (uid / pid / user), a uid -> packages table, granted permissions, the com.android.media.flags answers, the
audio facts the device route is built from, the activities a RouteListingPreference may name, callbacks whose
identity is a binder object (IInterface.asBinder), a manual executor for the adapter thread, and recorders for the
router callbacks, the log and the [PARTIAL] lines.

The checks are AOSP 17 MediaRouterService / MediaRouter2ServiceImpl semantics for an ordinary app on a device with
no Bluetooth adapter (LegacyDeviceRouteController) and no remote routes (frameworks/base android-17.0.0_r1:
services/core/java/com/android/server/media/MediaRouterService.java, MediaRouter2ServiceImpl.java,
SystemMediaRoute2Provider.java, LegacyDeviceRouteController.java, DeviceRouteController.java, MediaServerUtils.java):
  - legacy clients: package / uid check, handleIncomingUser, registration by binder, getState null (trusted or not),
    the remote-display discovery mask, null routeId volume requests, setBluetoothA2dpOn(null), never a callback;
  - MediaRouter2: getSystemRoutes with and without system routing permission (MODIFY_AUDIO_ROUTING, or both Bluetooth
    permissions) and for a proxy router (MEDIA_CONTENT_CONTROL, MEDIA_ROUTING_CONTROL behind its flag); the default
    route and device route fields; the default / system session; registerRouter2's asynchronous
    notifyRouterRegistered; session creation / transfer to the default route, to another system route, to an unknown
    provider, with a manager request id; scanning-state validation and the full-scan permission; the route listing
    preference component checks; device suggestions; the output switcher answer;
  - MediaRouter2Manager: registration refused (SecurityException) without the privileged permissions, the argument
    checks and empty answers of every other manager call;
  - the once-per-process [PARTIAL] line, and concurrency.

Source audit of MediaRouterAdapter / OHServiceManager (they need the real framework, so the jar build compiles them):
every AOSP 17 IMediaRouterService method (45) is overridden and delegates to the Logic; the Host implementation facts;
the "media_router" route.  AOSP pins: when the AOSP 17 tree is present, the AIDL method list and every constant
MediaRouterLogic mirrors are compared with the AOSP sources.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_media_router_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/media/java/MediaRouterLogic.java'
ADAPTER = 'src/framework/app-bridge/media/java/MediaRouterAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_media_router_test.py')   # a JDK that runs here, else SKIP (T121)


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / 'frameworks/base/media/java/android/media/IMediaRouterService.aidl').exists():
            return Path(p)
    return None


# AOSP 17 IMediaRouterService: method -> regex its MediaRouterAdapter body must match (delegation to the Logic).
AIDL = {
    # [ROUTED] gate evidence only after the Logic's checks returned; one case per router kind.
    'registerClientAsUser': r'mLogic\.registerClientAsUser\(client, packageName, userId\);\s*(?://[^\n]*\s*)?'
                            r'AdapterLog\.Routed ev = AdapterLog\.routedFirst\(ROUTED_REGISTER\);\s*if \(ev != null\) \{\s*'
                            r'ev\.token\(AdapterLog\.RoutedField\.BRANCH, "REGISTERED"\)\s*'
                            r'\.token\(AdapterLog\.RoutedField\.OWNER, "UID_PACKAGE_MATCH"\)\.emit\(\);\s*\}',
    'unregisterClient': r'mLogic\.unregisterClient\(client\)',
    'registerClientGroupId': r'mLogic\.registerClientGroupId\(client, groupId\)',
    'getState': r'return \(MediaRouterClientState\) mLogic\.getState\(client\)',
    'isPlaybackActive': r'return mLogic\.isPlaybackActive\(client\)',
    'setBluetoothA2dpOn': r'mLogic\.setBluetoothA2dpOn\(client, on\)',
    'setDiscoveryRequest': r'mLogic\.setDiscoveryRequest\(client, routeTypes, activeScan\)',
    'setSelectedRoute': r'mLogic\.setSelectedRoute\(client, routeId, explicit\)',
    'requestSetVolume': r'mLogic\.requestSetVolume\(client, routeId, volume\)',
    'requestUpdateVolume': r'mLogic\.requestUpdateVolume\(client, routeId, direction\)',
    'getSystemRoutes': r'List<MediaRoute2Info> routes = toRoutes\(mLogic\.getSystemRoutes\(callerPackageName, isProxyRouter\)\);\s*'
                       r'AdapterLog\.Routed ev = AdapterLog\.routedFirst\(\s*isProxyRouter \? ROUTED_SYSTEM_ROUTES_PROXY : ROUTED_SYSTEM_ROUTES_ROUTER\);\s*'
                       r'if \(ev != null\) \{\s*ev\.size\(AdapterLog\.RoutedField\.RESULT, "list", routes\.size\(\)\)\s*'
                       r'\.token\(AdapterLog\.RoutedField\.OWNER, "UID_PACKAGE_MATCH"\)\.emit\(\);\s*\}\s*return routes;',
    'getSystemSessionInfo': r'return toSession\(mLogic\.getSystemSessionInfo\(\)\)',
    'showMediaOutputSwitcherWithRouter2': r'mLogic\.showMediaOutputSwitcherWithRouter2\(packageName, sessionToken != null, sessionUid, owner\)',
    'registerRouter2': r'mLogic\.registerRouter2\(router, packageName\)',
    'unregisterRouter2': r'mLogic\.unregisterRouter2\(router\)',
    'updateScanningStateWithRouter2': r'mLogic\.updateScanningStateWithRouter2\(router, scanningState\)',
    'setDiscoveryRequestWithRouter2': r'mLogic\.setDiscoveryRequestWithRouter2\(router, preference\)',
    'setRouteListingPreference': r'getLinkedItemComponentName\(\).*getMissingPermissionsComponentName\(\).*mLogic\.setRouteListingPreference\(router, routeListingPreference,\s*linked == null \? null : linked\.getPackageName\(\), linked == null \? null : linked\.getClassName\(\),\s*missing == null \? null : missing\.getPackageName\(\), missing == null \? null : missing\.getClassName\(\)\)',
    'setRouteVolumeWithRouter2': r'mLogic\.setRouteVolumeWithRouter2\(router, ref\(route\), volume\)',
    'requestCreateSessionWithRouter2': r'mLogic\.requestCreateSessionWithRouter2\(router, requestId, managerRequestId, oldSession, ref\(route\)\)',
    'selectRouteWithRouter2': r'mLogic\.selectRouteWithRouter2\(router, sessionId, ref\(route\)\)',
    'deselectRouteWithRouter2': r'mLogic\.deselectRouteWithRouter2\(router, sessionId, ref\(route\)\)',
    'transferToRouteWithRouter2': r'mLogic\.transferToRouteWithRouter2\(router, sessionId, ref\(route\)\)',
    'setSessionVolumeWithRouter2': r'mLogic\.setSessionVolumeWithRouter2\(router, sessionId, volume\)',
    'releaseSessionWithRouter2': r'mLogic\.releaseSessionWithRouter2\(router, sessionId\)',
    'setDeviceSuggestionsWithRouter2': r'mLogic\.setDeviceSuggestionsWithRouter2\(router, suggestedDeviceInfo\)',
    'getDeviceSuggestionsWithRouter2': r'mLogic\.getDeviceSuggestionsWithRouter2\(router\)',
    'getRemoteSessions': r'return mLogic\.emptyManagerList\(manager\)',
    'getSystemSessionInfoForPackage': r'return toSession\(mLogic\.getSystemSessionInfoForPackage\(callerPackageName, targetPackageName\)\)',
    'getSystemSessionOverridesAppIds': r'return mLogic\.emptyManagerList\(manager\)',
    'registerManager': r'mLogic\.registerManager\(manager, packageName\)',
    'registerProxyRouter': r'mLogic\.registerProxyRouter\(manager, callingPackageName, targetPackageName, targetUser\)',
    'unregisterManager': r'mLogic\.unregisterManager\(manager\)',
    'setRouteVolumeWithManager': r'mLogic\.setRouteVolumeWithManager\(manager, ref\(route\)\)',
    'updateScanningState': r'mLogic\.updateScanningState\(manager, scanningState\)',
    'requestCreateSessionWithManager': r'mLogic\.requestCreateSessionWithManager\(manager, oldSession, ref\(route\)\)',
    'selectRouteWithManager': r'mLogic\.selectOrDeselectRouteWithManager\(manager, sessionId, ref\(route\)\)',
    'deselectRouteWithManager': r'mLogic\.selectOrDeselectRouteWithManager\(manager, sessionId, ref\(route\)\)',
    'transferToRouteWithManager': r'mLogic\.transferToRouteWithManager\(manager, sessionId, ref\(route\), transferInitiatorUserHandle,\s*transferInitiatorPackageName\)',
    'setSessionVolumeWithManager': r'mLogic\.sessionCallWithManager\(manager, sessionId\)',
    'releaseSessionWithManager': r'mLogic\.sessionCallWithManager\(manager, sessionId\)',
    'showMediaOutputSwitcherWithProxyRouter': r'return mLogic\.showMediaOutputSwitcherWithProxyRouter\(manager\)',
    'setDeviceSuggestionsWithManager': r'mLogic\.setDeviceSuggestionsWithManager\(manager\)',
    'getDeviceSuggestionsWithManager': r'return mLogic\.getDeviceSuggestionsWithManager\(manager\)',
    'onDeviceSuggestionRequestedWithManager': r'mLogic\.onDeviceSuggestionRequestedWithManager\(manager\)',
}

# Facts of MediaRouterAdapter's Android side.
HOST = [
    ('caller uid / pid / user from Binder', r'return Binder\.getCallingUid\(\);.*return Binder\.getCallingPid\(\);.*return UserHandle\.getUserId\(Binder\.getCallingUid\(\)\);'),
    ('packages of the uid from PackageManager', r'getPackageManager\(\)\.getPackagesForUid\(uid\)'),
    ('permission = checkCallingOrSelfPermission', r'checkCallingOrSelfPermission\(permission\) == PackageManager\.PERMISSION_GRANTED'),
    ('every com.android.media.flags flag read through its jarjar name (BootFlags)', r'FLAG_PRIVILEGED_ROUTING_FOR_MRC:\s*return BootFlags\.enablePrivilegedRoutingForMediaRoutingControl\(\);\s*case MediaRouterLogic\.FLAG_HIDE_BT_ADDRESS:\s*return BootFlags\.hideBtAddressFromAppsWithoutBtPermission\(\);\s*case MediaRouterLogic\.FLAG_MIRRORING_IN_MR2:\s*return BootFlags\.enableMirroringInMediaRouter2\(\);\s*case MediaRouterLogic\.FLAG_FULL_SCAN_WITH_MCC:\s*return BootFlags\.enableFullScanWithMediaContentControl\(\);\s*case MediaRouterLogic\.FLAG_ROUTE_VISIBILITY_CONTROL_API:\s*return BootFlags\.enableRouteVisibilityControlApi\(\);'),
    ('device route name = R.string.default_audio_route_name', r'com\.android\.internal\.R\.string\.default_audio_route_name'),
    ('volume facts from AudioManager STREAM_MUSIC', r'am\.isVolumeFixed\(\).*am\.getStreamVolume\(AudioManager\.STREAM_MUSIC\).*am\.getStreamMaxVolume\(AudioManager\.STREAM_MUSIC\)'),
    ('built-in speaker suitability from config', r'com\.android\.internal\.R\.integer\.config_mediaRouter_builtInSpeakerSuitability'),
    ('listing component resolved as MediaServerUtils does', r'new Intent\(action\)\.setComponent\(new ComponentName\(packageName, className\)\).*queryIntentActivitiesAsUser\(intent, /\* flags= \*/ 0,\s*Binder\.getCallingUserHandle\(\)\)'),
    ('identity is asBinder()', r'return \(\(IInterface\) x\)\.asBinder\(\);'),
    ('callbacks posted to the adapter thread, every failure caught', r'new HandlerThread\("MediaRouterService"\).*public void post\(Runnable r\) \{.*?mHandler\.post\(\(\) -> \{\s*try \{\s*r\.run\(\);\s*\} catch \(Throwable t\) \{'),
    ('route built with providerId and every field', r'new MediaRoute2Info\.Builder\(r\.originalId, r\.name\)\s*\.setVolumeHandling\(r\.volumeHandling\)\s*\.setVolume\(r\.volume\)\s*\.setVolumeMax\(r\.volumeMax\)\s*\.setType\(r\.type\)\s*\.setConnectionState\(r\.connectionState\)\s*\.setSystemRoute\(r\.systemRoute\)\s*\.setSuitabilityStatus\(r\.suitabilityStatus\)\s*\.setProviderId\(r\.providerId\);\s*if \(r\.providerPackageName != null\) b\.setProviderPackageName\(r\.providerPackageName\);\s*for \(String f : r\.features\) b\.addFeature\(f\);'),
    ('session built with providerId and every field', r'new RoutingSessionInfo\.Builder\(s\.originalId, ""\)\s*\.setClientPackageName\(s\.clientPackageName\)\s*\.setProviderId\(s\.providerId\)\s*\.setSystemSession\(s\.systemSession\)\s*\.setReleaseType\(s\.releaseType\)\s*\.setTransferReason\(s\.transferReason\)\s*\.setTransferInitiator\(s\.initiatorUserId == null \? null : UserHandle\.of\(s\.initiatorUserId\),\s*s\.initiatorPackageName\);\s*for \(String id : s\.selectedRoutes\) b\.addSelectedRoute\(id\);'),
    ('app route passed by unique id / provider / original id / system flag', r'new MediaRouterLogic\.RouteRef\(route\.getId\(\), route\.getProviderId\(\), route\.getOriginalId\(\),\s*route\.isSystemRoute\(\)\)'),
    ('session-changed callback', r'\(\(IMediaRouter2\) router\)\.notifySessionInfoChanged\(toSession\(session\)\)'),
    ('session owner resolved lazily', r'java\.util\.function\.Supplier<String> owner = \(\) -> \{.*new MediaController\(ctx, sessionToken\)\.getPackageName\(\);'),
    ('router callbacks', r'\(\(IMediaRouter2\) router\)\.notifyRouterRegistered\(toRoutes\(routes\), toSession\(session\)\).*\(\(IMediaRouter2\) router\)\.notifySessionCreated\(requestId, toSession\(session\)\).*\(\(IMediaRouter2\) router\)\.notifyDeviceSuggestionsUpdated\(suggestingPackageName,'),
    ('[PARTIAL] prefix', r'AdapterLog\.w\(TAG, "\[PARTIAL\] " \+ message\);'),
    ('[ROUTED] keys: register DEFAULT, getSystemRoutes ROUTER and PROXY',
     r'ROUTED_REGISTER =\s*AdapterLog\.routedKey\("media_router", "registerClientAsUser", "DEFAULT"\);\s*'
     r'private static final AdapterLog\.RoutedKey ROUTED_SYSTEM_ROUTES_ROUTER =\s*'
     r'AdapterLog\.routedKey\("media_router", "getSystemRoutes", "ROUTER"\);\s*'
     r'private static final AdapterLog\.RoutedKey ROUTED_SYSTEM_ROUTES_PROXY =\s*'
     r'AdapterLog\.routedKey\("media_router", "getSystemRoutes", "PROXY"\);'),
    ('package context before the Application (never the system context for the app)', r'ActivityThread\.currentApplication\(\).*sys\.createPackageContext\(pkg, 0\)'),
]

# AOSP pins: MediaRouterLogic constant -> (AOSP file under frameworks/base, regex whose group(1) is AOSP's value).
PINS = {
    'ROUTE_ID_DEFAULT': ('media/java/android/media/MediaRoute2Info.java', r'String ROUTE_ID_DEFAULT = "([^"]+)"'),
    'PLAYBACK_VOLUME_FIXED': ('media/java/android/media/MediaRoute2Info.java', r'int PLAYBACK_VOLUME_FIXED = (\d+);'),
    'PLAYBACK_VOLUME_VARIABLE': ('media/java/android/media/MediaRoute2Info.java', r'int PLAYBACK_VOLUME_VARIABLE = (\d+);'),
    'CONNECTION_STATE_CONNECTED': ('media/java/android/media/MediaRoute2Info.java', r'int CONNECTION_STATE_CONNECTED = (\d+);'),
    'FEATURE_LIVE_AUDIO': ('media/java/android/media/MediaRoute2Info.java', r'String FEATURE_LIVE_AUDIO = "([^"]+)"'),
    'FEATURE_LIVE_VIDEO': ('media/java/android/media/MediaRoute2Info.java', r'String FEATURE_LIVE_VIDEO = "([^"]+)"'),
    'FEATURE_LOCAL_PLAYBACK': ('media/java/android/media/MediaRoute2Info.java', r'String FEATURE_LOCAL_PLAYBACK =\s*"([^"]+)"'),
    'SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER': ('media/java/android/media/MediaRoute2Info.java', r'int SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER = (\d+);'),
    'SUITABILITY_STATUS_SUITABLE_FOR_MANUAL_TRANSFER': ('media/java/android/media/MediaRoute2Info.java', r'int SUITABILITY_STATUS_SUITABLE_FOR_MANUAL_TRANSFER = (\d+);'),
    'SUITABILITY_STATUS_NOT_SUITABLE_FOR_TRANSFER': ('media/java/android/media/MediaRoute2Info.java', r'int SUITABILITY_STATUS_NOT_SUITABLE_FOR_TRANSFER = (\d+);'),
    'TYPE_BUILTIN_SPEAKER': ('media/java/android/media/AudioDeviceInfo.java', r'int TYPE_BUILTIN_SPEAKER\s*=\s*(\d+);'),
    'RELEASE_UNSUPPORTED': ('media/java/android/media/RoutingSessionInfo.java', r'int RELEASE_UNSUPPORTED = (\d+);'),
    'TRANSFER_REASON_FALLBACK': ('media/java/android/media/RoutingSessionInfo.java', r'int TRANSFER_REASON_FALLBACK = (\d+);'),
    'TRANSFER_REASON_APP': ('media/java/android/media/RoutingSessionInfo.java', r'int TRANSFER_REASON_APP = (\d+);'),
    'SCANNING_STATE_NOT_SCANNING': ('media/java/android/media/MediaRouter2.java', r'int SCANNING_STATE_NOT_SCANNING = (\d+);'),
    'SCANNING_STATE_WHILE_INTERACTIVE': ('media/java/android/media/MediaRouter2.java', r'int SCANNING_STATE_WHILE_INTERACTIVE = (\d+);'),
    'SCANNING_STATE_SCANNING_FULL': ('media/java/android/media/MediaRouter2.java', r'int SCANNING_STATE_SCANNING_FULL = (\d+);'),
    'ROUTE_TYPE_REMOTE_DISPLAY': ('media/java/android/media/MediaRouter.java', r'int ROUTE_TYPE_REMOTE_DISPLAY = (1 << \d+);'),
    'SEPARATOR': ('media/java/android/media/MediaRouter2Utils.java', r'String SEPARATOR = "([^"]+)"'),
    'SYSTEM_SESSION_ID': ('services/core/java/com/android/server/media/SystemMediaRoute2Provider.java', r'String SYSTEM_SESSION_ID = "([^"]+)"'),
    'DEVICE_ROUTE_ID': ('services/core/java/com/android/server/media/LegacyDeviceRouteController.java', r'String DEVICE_ROUTE_ID = "([^"]+)"'),
    'ACTION_TRANSFER_MEDIA': ('media/java/android/media/RouteListingPreference.java', r'String ACTION_TRANSFER_MEDIA =\s*"([^"]+)"'),
    'ACTION_RESOLVE_MISSING_PERMISSIONS': ('media/java/android/media/RouteListingPreference.java', r'String ACTION_RESOLVE_MISSING_PERMISSIONS =\s*"([^"]+)"'),
    'LEGACY_DEFAULT_AUDIO_ROUTE_ID': ('core/res/res/values/strings.xml', r'<string name="default_audio_route_id">([^<]+)</string>'),
    'SYSTEM_UID': ('core/java/android/os/Process.java', r'public static final int SYSTEM_UID = (\d+);'),
    'FIRST_APPLICATION_UID': ('core/java/android/os/Process.java', r'public static final int FIRST_APPLICATION_UID = (\d+);'),
    'FIRST_APP_ZYGOTE_ISOLATED_UID': ('core/java/android/os/Process.java', r'public static final int FIRST_APP_ZYGOTE_ISOLATED_UID = (\d+);'),
    'FIRST_ISOLATED_UID': ('core/java/android/os/Process.java', r'public static final int FIRST_ISOLATED_UID = (\d+);'),
    'LAST_ISOLATED_UID': ('core/java/android/os/Process.java', r'public static final int LAST_ISOLATED_UID = (\d+);'),
    'PER_USER_RANGE': ('core/java/android/os/UserHandle.java', r'public static final int PER_USER_RANGE = (\d+);'),
}
# Values that are derived rather than declared as one constant in AOSP.
DERIVED = [
    # SystemMediaRoute2Provider.COMPONENT_NAME = new ComponentName(<its package>, <its class>); unique id =
    # flattenToShortString() (MediaRoute2Provider constructor).
    ('SYSTEM_PROVIDER_ID', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'package (com\.android\.server\.media);', lambda pkg: pkg + '/.SystemMediaRoute2Provider'),
    ('SYSTEM_PROVIDER_PACKAGE', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'package (com\.android\.server\.media);', lambda pkg: pkg),
    ('provider routes stamped with the provider package', 'services/core/java/com/android/server/media/MediaRoute2Provider.java',
     r'(\.setUniqueId\(mComponentName\.getPackageName\(\), mUniqueId\))', None),
    ('MediaRouter2 transfers to the selected system route on purpose', 'media/java/android/media/MediaRouter2.java',
     r'(in order to update the transfer reason and\s*//\s*initiator data\.\s*boolean isSystemRouteReselection =)', None),
    ('a transfer records reason and initiator in the system session', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'(if \(isTransferringToTheSelectedRoute\) \{\s*transferReason = mPendingTransferRequest\.mTransferReason;\s*transferInitiatorUserHandle =)', None),
    ('routers get the system or the default session on a change', 'services/core/java/com/android/server/media/MediaRouter2ServiceImpl.java',
     r'(notifySessionInfoChangedToRouters\(getRouterRecords\(true\), sessionInfo\);\s*notifySessionInfoChangedToRouters\(\s*getRouterRecords\(false\), getSystemProvider\(\)\.getDefaultSessionInfo\(\)\);)', None),
    ('only the initiating app sees the initiator', 'services/core/java/com/android/server/media/MediaRouter2ServiceImpl.java',
     r'(\.setTransferInitiator\(null, null\))', None),
    ('getSessionForPackage sets the target as client package', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'(return new RoutingSessionInfo\.Builder\(mSessionInfos\.get\(0\)\)\s*\.setClientPackageName\(targetPackageName\))', None),
    ('MediaRoute2Provider unique id is flattenToShortString', 'services/core/java/com/android/server/media/MediaRoute2Provider.java',
     r'(mUniqueId = componentName\.flattenToShortString\(\);)', None),
    ('BLUETOOTH_PERMISSIONS_FOR_SYSTEM_ROUTING = CONNECT + SCAN', 'services/core/java/com/android/server/media/MediaRouter2ServiceImpl.java',
     r'BLUETOOTH_PERMISSIONS_FOR_SYSTEM_ROUTING =\s*new String\[\] \{\s*(Manifest\.permission\.BLUETOOTH_CONNECT, Manifest\.permission\.BLUETOOTH_SCAN)\s*\};', None),
    ('legacy controller without a Bluetooth adapter', 'services/core/java/com/android/server/media/DeviceRouteController.java',
     r'(if \(strategyForMedia != null && btAdapter != null\))', None),
    ('device route = built-in speaker, LIVE_AUDIO/LIVE_VIDEO/LOCAL_PLAYBACK, connected', 'services/core/java/com/android/server/media/LegacyDeviceRouteController.java',
     r'(\.addFeature\(FEATURE_LIVE_AUDIO\)\s*\.addFeature\(FEATURE_LIVE_VIDEO\)\s*\.addFeature\(FEATURE_LOCAL_PLAYBACK\)\s*\.setConnectionState\(MediaRoute2Info\.CONNECTION_STATE_CONNECTED\))', None),
    ('untrusted legacy client gets no state', 'services/core/java/com/android/server/media/MediaRouterService.java',
     r'(return mTrusted \? mUserRecord\.mRouterState : null;)', None),
    ('default session selects only DEFAULT_ROUTE, release unsupported', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'(\.addSelectedRoute\(MediaRoute2Info\.ROUTE_ID_DEFAULT\)[\s\S]{0,400}\.setReleaseType\(RoutingSessionInfo\.RELEASE_UNSUPPORTED\))', None),
    ('creating a session on DEFAULT_ROUTE answers the default session', 'services/core/java/com/android/server/media/SystemMediaRoute2Provider.java',
     r'(if \(TextUtils\.equals\(routeOriginalId, MediaRoute2Info\.ROUTE_ID_DEFAULT\)\) \{\s*notifySessionCreated\(requestId, mDefaultSessionInfo\);)', None),
    ('manager registration needs privileged routing permissions', 'services/core/java/com/android/server/media/MediaRouter2ServiceImpl.java',
     r'(throw new SecurityException\(\s*"Must hold MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL permissions\."\);)', None),
]


def logic_constant(src, name):
    m = re.search(r'static final (?:int|long|String) %s = ([^;]+);' % name, src)
    if not m:
        return None
    v = m.group(1).strip()
    return v[1:-1] if v.startswith('"') else v


def pins(root):
    out = []
    aosp = aosp_root()
    if aosp is None:
        return ['SKIP AOSP pins: no AOSP 17 tree (set AOSP_ROOT)'], 0
    fb = aosp / 'frameworks/base'
    src = (root / LOGIC).read_text()
    n = 0
    for name, (rel, pat) in PINS.items():
        n += 1
        text = (fb / rel).read_text(errors='replace')
        m = re.search(pat, text)
        ours = logic_constant(src, name)
        if not m:
            out.append('FAIL pin %s: pattern not found in AOSP %s' % (name, rel))
        elif ours is None:
            out.append('FAIL pin %s: constant missing in MediaRouterLogic' % name)
        elif ours != m.group(1):
            out.append('FAIL pin %s: MediaRouterLogic %r != AOSP %r (%s)' % (name, ours, m.group(1), rel))
    for what, rel, pat, fn in DERIVED:
        n += 1
        text = (fb / rel).read_text(errors='replace')
        m = re.search(pat, text)
        if not m:
            out.append('FAIL pin %s: not found in AOSP %s' % (what, rel))
        elif fn is not None and logic_constant(src, what) != fn(m.group(1)):
            out.append('FAIL pin %s: MediaRouterLogic %r != %r' % (what, logic_constant(src, what), fn(m.group(1))))
    n += 1
    aidl = (fb / 'media/java/android/media/IMediaRouterService.aidl').read_text()
    body = re.sub(r'//[^\n]*', '', aidl[aidl.index('interface IMediaRouterService'):])
    names = set(re.findall(r'([a-zA-Z0-9]+)\(', body)) - {'annotation', 'JavaPassthrough', 'RequiresPermission'}
    if names != set(AIDL):
        out.append('FAIL pin AIDL: AOSP-only %s, test-only %s' % (sorted(names - set(AIDL)), sorted(set(AIDL) - names)))
    return out, n


def body_of(src, name):
    m = re.search(r'public [^\n;{]*\b%s\(' % re.escape(name), src)
    if not m:
        return None
    i = src.index('{', m.end())
    depth = 0
    for j in range(i, len(src)):
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    return None


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    for name, pat in AIDL.items():
        body = body_of(src, name)
        if body is None:
            out.append('FAIL adapter: %s not overridden' % name)
        elif not re.search(pat, body, re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
    for what, pat in HOST:
        if not re.search(pat, src, re.S):
            out.append('FAIL adapter host: %s' % what)
    if 'extends IMediaRouterService.Stub implements IMediaRouterService' not in src:
        out.append('FAIL adapter: must extend IMediaRouterService.Stub')
    code = re.sub(r'//[^\n]*|/\*.*?\*/', '', src, flags=re.S)
    if code.count('new MediaController(') != 1:
        out.append('FAIL adapter: a MediaController is built outside the lazy owner supplier')
    if re.search(r'\bclient\)?\.on[A-Z]\w*\(|IMediaRouterClient\)\s*\w+\)\.on', code):
        out.append('FAIL adapter: invokes an IMediaRouterClient callback (AOSP sends none on this device)')
    sm = (root / SM).read_text()
    if not re.search(r'case "media_router":\s*return getAdapterBinder\("adapter\.media\.MediaRouterAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "media_router" not routed to MediaRouterAdapter')
    return out


TEST = r'''
package adapter.media;

import java.util.*;
import java.util.concurrent.*;

public final class MediaRouterHostTest {
    static int passed, failed;

    static void check(boolean ok, String what) {
        if (ok) passed++; else { failed++; System.out.println("FAIL " + what); }
    }

    interface Body { void run() throws Exception; }

    static void expect(Class<? extends Throwable> type, String msgPart, String what, Body b) {
        try {
            b.run();
            check(false, what + ": no " + type.getSimpleName());
        } catch (Throwable t) {
            boolean ok = type.isInstance(t) && (msgPart == null || String.valueOf(t.getMessage()).contains(msgPart));
            check(ok, what + ": got " + t);
        }
    }

    static void noThrow(String what, Body b) {
        try { b.run(); check(true, what); } catch (Throwable t) { check(false, what + ": threw " + t); }
    }

    /** A callback / router / manager stub; its binder is a separate object (IInterface.asBinder). */
    static final class Cb { final Object binder = new Object(); }

    static final class FakeHost implements MediaRouterLogic.Host {
        int uid = 20010130, pid = 4242;
        final Map<Integer, String[]> packages = new HashMap<>();
        final Set<String> perms = new HashSet<>();
        final Map<String, Boolean> flags = new HashMap<>();
        String routeName = "Phone";
        boolean volumeFixed = false;
        int volume = 7, maxVolume = 15, suitability = 0;
        final Set<String> activities = new HashSet<>();
        final Deque<Runnable> queue = new ConcurrentLinkedDeque<>();
        final List<String> calls = Collections.synchronizedList(new ArrayList<>());
        final List<Object[]> registered = Collections.synchronizedList(new ArrayList<>());
        final List<Object[]> created = Collections.synchronizedList(new ArrayList<>());
        final List<Object[]> changed = Collections.synchronizedList(new ArrayList<>());
        final List<Object[]> suggestions = Collections.synchronizedList(new ArrayList<>());
        final List<String> logs = Collections.synchronizedList(new ArrayList<>());
        final List<String> partials = Collections.synchronizedList(new ArrayList<>());

        FakeHost() { packages.put(uid, new String[] {"com.app"}); }

        public int callingUid() { return uid; }
        public int callingPid() { return pid; }
        public int callingUserId() { return uid / 100000; }
        public String[] packagesForUid(int u) { return packages.get(u); }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public boolean flag(String n) { return flags.getOrDefault(n, Boolean.TRUE); }
        public String deviceRouteName() { return routeName; }
        public boolean volumeFixed() { return volumeFixed; }
        public int musicVolume() { return volume; }
        public int musicMaxVolume() { return maxVolume; }
        public int builtInSpeakerSuitabilityConfig() { return suitability; }
        public boolean isValidActivityComponent(String p, String c, String a) { return activities.contains(p + "/" + c + "#" + a); }
        public Object binderOf(Object x) { return ((Cb) x).binder; }
        public void post(Runnable r) { queue.add(r); }
        public void notifyRouterRegistered(Object router, List<MediaRouterLogic.Route> routes, MediaRouterLogic.Session s) {
            registered.add(new Object[] {router, routes, s});
        }
        public void notifySessionInfoChanged(Object router, MediaRouterLogic.Session s) {
            changed.add(new Object[] {router, s});
        }
        public void notifySessionCreated(Object router, int requestId, MediaRouterLogic.Session s) {
            created.add(new Object[] {router, requestId, s});
        }
        public void notifyDeviceSuggestionsUpdated(Object router, String pkg, Object list) {
            suggestions.add(new Object[] {router, pkg, list});
        }
        public void log(String m) { logs.add(m); }
        public void logPartial(String m) { partials.add(m); }

        void drain() { Runnable r; while ((r = queue.poll()) != null) r.run(); }
    }

    static final String PROVIDER = "com.android.server.media/.SystemMediaRoute2Provider";

    static MediaRouterLogic.RouteRef ref(String originalId, boolean system) {
        return new MediaRouterLogic.RouteRef(PROVIDER + ":" + originalId, PROVIDER, originalId, system);
    }

    static void checkDefaultRoute(MediaRouterLogic.Route r, String what) {
        check(r.originalId.equals("DEFAULT_ROUTE"), what + ": id DEFAULT_ROUTE, got " + r.originalId);
        check(r.uniqueId().equals(PROVIDER + ":DEFAULT_ROUTE"), what + ": unique id " + r.uniqueId());
        check(r.providerPackageName == null, what + ": the default route carries no provider package");
        checkSpeakerFields(r, what);
    }

    static void checkSpeakerFields(MediaRouterLogic.Route r, String what) {
        check(r.providerId.equals(PROVIDER), what + ": provider " + r.providerId);
        check(r.systemRoute, what + ": system route");
        check(r.type == 2, what + ": TYPE_BUILTIN_SPEAKER, got " + r.type);
        check(r.name.equals("Phone"), what + ": name " + r.name);
        check(r.volumeHandling == 1, what + ": PLAYBACK_VOLUME_VARIABLE, got " + r.volumeHandling);
        check(r.volume == 7 && r.volumeMax == 15, what + ": volume " + r.volume + "/" + r.volumeMax);
        check(r.features.equals(Arrays.asList("android.media.route.feature.LIVE_AUDIO",
                "android.media.route.feature.LIVE_VIDEO", "android.media.route.feature.LOCAL_PLAYBACK")), what + ": features " + r.features);
        check(r.connectionState == 2, what + ": CONNECTION_STATE_CONNECTED, got " + r.connectionState);
        check(r.suitabilityStatus == 0, what + ": suitability " + r.suitabilityStatus);
    }

    static void checkDefaultSession(MediaRouterLogic.Session s, String client, String what) {
        check(s != null, what + ": session present");
        if (s == null) return;
        check(s.originalId.equals("SYSTEM_SESSION"), what + ": id " + s.originalId);
        check(s.providerId.equals(PROVIDER), what + ": provider " + s.providerId);
        check(s.systemSession, what + ": system session");
        check(s.selectedRoutes.equals(Collections.singletonList("DEFAULT_ROUTE")), what + ": selected " + s.selectedRoutes);
        check(s.releaseType == 0, what + ": RELEASE_UNSUPPORTED, got " + s.releaseType);
        check(s.transferReason == 0, what + ": TRANSFER_REASON_FALLBACK, got " + s.transferReason);
        check(Objects.equals(s.clientPackageName, client), what + ": clientPackageName " + s.clientPackageName + " != " + client);
    }

    public static void main(String[] a) throws Exception {
        legacy();
        routes();
        sessions();
        router2();
        sessionOps();
        scanningAndListing();
        suggestions();
        managers();
        switcher();
        partial();
        concurrency();
        System.out.println("passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }

    static void legacy() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        Cb c = new Cb();
        expect(SecurityException.class, "packageName must match the calling uid", "register other package",
                () -> l.registerClientAsUser(c, "com.other", 200));
        expect(SecurityException.class, "packageName must match the calling uid", "register null package",
                () -> l.registerClientAsUser(c, null, 200));
        expect(SecurityException.class, "Permission Denial: registerClientAsUser from com.app asks to run as user 0 but is calling from uid u200a130; this requires android.permission.INTERACT_ACROSS_USERS_FULL",
                "register as another user", () -> l.registerClientAsUser(c, "com.app", 0));
        expect(SecurityException.class, "asks to run as user -2", "USER_CURRENT needs INTERACT_ACROSS_USERS_FULL (ALLOW_FULL_ONLY)",
                () -> l.registerClientAsUser(c, "com.app", -2));
        expect(SecurityException.class, "asks to run as user -1", "USER_ALL without permission: denial first",
                () -> l.registerClientAsUser(c, "com.app", -1));
        check(l.clientCount() == 0, "refused registrations keep nothing");
        noThrow("register as USER_CURRENT_OR_SELF (falls back to the caller)", () -> l.registerClientAsUser(c, "com.app", -3));
        noThrow("register again (same binder)", () -> l.registerClientAsUser(c, "com.app", 200));
        check(l.clientCount() == 1, "one record per binder, got " + l.clientCount());
        check(l.getState(c) == null, "untrusted getState null");
        check(l.getState(new Cb()) == null, "unregistered getState null");
        l.setDiscoveryRequest(c, 0x7, true);
        check(l.clientRouteTypes(c) == 0x3, "untrusted discovery loses ROUTE_TYPE_REMOTE_DISPLAY, got " + l.clientRouteTypes(c));
        l.setDiscoveryRequest(new Cb(), 0x7, true);
        noThrow("setSelectedRoute", () -> l.setSelectedRoute(c, "default_audio_route", true));
        expect(NullPointerException.class, "routeId must not be null", "requestSetVolume(null)", () -> l.requestSetVolume(c, null, 3));
        expect(NullPointerException.class, "routeId must not be null", "requestUpdateVolume(null)", () -> l.requestUpdateVolume(c, null, 1));
        noThrow("requestSetVolume(id)", () -> l.requestSetVolume(c, "x", 3));
        expect(IllegalArgumentException.class, "client must not be null", "setBluetoothA2dpOn(null)", () -> l.setBluetoothA2dpOn(null, true));
        noThrow("setBluetoothA2dpOn", () -> l.setBluetoothA2dpOn(c, true));
        check(!l.isPlaybackActive(c) && !l.isPlaybackActive(new Cb()), "isPlaybackActive false");
        l.registerClientGroupId(c, "g");
        check(h.logs.stream().anyMatch(s -> s.contains("CONFIGURE_WIFI_DISPLAY")), "group id without CONFIGURE_WIFI_DISPLAY ignored with a log");
        check(h.queue.isEmpty(), "legacy calls never schedule a callback");

        FakeHost t = new FakeHost();
        t.perms.add(MediaRouterLogic.CONFIGURE_WIFI_DISPLAY);
        MediaRouterLogic lt = new MediaRouterLogic(t);
        Cb ct = new Cb();
        lt.registerClientAsUser(ct, "com.app", 200);
        check(lt.getState(ct) == null, "trusted getState null (no remote display provider ever built the state)");
        lt.setDiscoveryRequest(ct, 0x7, true);
        check(lt.clientRouteTypes(ct) == 0x7, "trusted discovery keeps remote display, got " + lt.clientRouteTypes(ct));
        lt.registerClientGroupId(ct, "g");
        check(t.queue.isEmpty(), "trusted client: still no callback");
        l.unregisterClient(c);
        check(l.clientCount() == 0, "unregister removes");
        l.unregisterClient(new Cb());

        FakeHost x = new FakeHost();
        x.perms.add(MediaRouterLogic.INTERACT_ACROSS_USERS_FULL);
        MediaRouterLogic lx = new MediaRouterLogic(x);
        noThrow("cross-user with INTERACT_ACROSS_USERS_FULL", () -> lx.registerClientAsUser(new Cb(), "com.app", 0));
        noThrow("USER_CURRENT with INTERACT_ACROSS_USERS_FULL", () -> lx.registerClientAsUser(new Cb(), "com.app", -2));
        expect(IllegalArgumentException.class, "Call does not support special user #-1", "USER_ALL with permission: special user refused",
                () -> lx.registerClientAsUser(new Cb(), "com.app", -1));
        FakeHost root = new FakeHost();
        root.uid = 1000;
        root.packages.put(1000, new String[] {"android"});
        MediaRouterLogic lr = new MediaRouterLogic(root);
        noThrow("system uid needs no cross-user permission", () -> lr.registerClientAsUser(new Cb(), "android", 10));
        StringBuilder sb = new StringBuilder();
        MediaRouterLogic.formatUid(sb, 99005);
        sb.append(',');
        MediaRouterLogic.formatUid(sb, 1090003);
        sb.append(',');
        MediaRouterLogic.formatUid(sb, 1027);
        sb.append(',');
        MediaRouterLogic.formatUid(sb, 201000);
        check(sb.toString().equals("u0i5,u10ai3,1027,u2s1000"), "UserHandle.formatUid: " + sb);
    }

    static void routes() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        expect(SecurityException.class, "callerPackageName does not match calling uid.", "getSystemRoutes other package",
                () -> l.getSystemRoutes("com.other", false));
        List<MediaRouterLogic.Route> r = l.getSystemRoutes("com.app", false);
        check(r.size() == 1, "one route without system routing permission, got " + r.size());
        checkDefaultRoute(r.get(0), "no permission");
        h.perms.add(MediaRouterLogic.BLUETOOTH_CONNECT);
        check(l.getSystemRoutes("com.app", false).get(0).originalId.equals("DEFAULT_ROUTE"), "BLUETOOTH_CONNECT alone is not enough");
        h.perms.add(MediaRouterLogic.BLUETOOTH_SCAN);
        r = l.getSystemRoutes("com.app", false);
        check(r.size() == 1 && r.get(0).originalId.equals("DEVICE_ROUTE"), "both Bluetooth permissions: the device route");
        checkSpeakerFields(r.get(0), "device route");
        check("com.android.server.media".equals(r.get(0).providerPackageName), "device route carries the provider package (setProviderState)");
        check(l.getSystemRoutes("com.app", false).get(0).providerPackageName != null, "with permission: package on the device route");
        h.perms.clear();
        h.perms.add(MediaRouterLogic.MODIFY_AUDIO_ROUTING);
        check(l.getSystemRoutes("com.app", false).get(0).originalId.equals("DEVICE_ROUTE"), "MODIFY_AUDIO_ROUTING: the device route");
        check(l.getSystemRoutes("com.app", true).get(0).originalId.equals("DEFAULT_ROUTE"), "proxy router: MODIFY_AUDIO_ROUTING does not count");
        h.perms.clear();
        h.perms.add(MediaRouterLogic.MEDIA_CONTENT_CONTROL);
        check(l.getSystemRoutes("com.app", true).get(0).originalId.equals("DEVICE_ROUTE"), "proxy router with MEDIA_CONTENT_CONTROL");
        h.perms.clear();
        h.perms.add(MediaRouterLogic.MEDIA_ROUTING_CONTROL);
        check(l.getSystemRoutes("com.app", true).get(0).originalId.equals("DEVICE_ROUTE"), "proxy router with MEDIA_ROUTING_CONTROL (flag on)");
        h.flags.put(MediaRouterLogic.FLAG_PRIVILEGED_ROUTING_FOR_MRC, false);
        check(l.getSystemRoutes("com.app", true).get(0).originalId.equals("DEFAULT_ROUTE"), "MEDIA_ROUTING_CONTROL ignored with its flag off");
        h.perms.clear();
        h.volumeFixed = true;
        check(l.getSystemRoutes("com.app", false).get(0).volumeHandling == 0, "fixed volume: PLAYBACK_VOLUME_FIXED");
        h.volumeFixed = false;
        h.suitability = 2;
        check(l.getSystemRoutes("com.app", false).get(0).suitabilityStatus == 2, "configured suitability kept");
        h.suitability = 9;
        check(l.getSystemRoutes("com.app", false).get(0).suitabilityStatus == 0, "invalid suitability config -> SUITABLE_FOR_DEFAULT_TRANSFER");
        h.suitability = 0;
        h.routeName = "Tablet";
        check(l.getSystemRoutes("com.app", false).get(0).name.equals("Tablet"), "name from the configuration");
    }

    static void sessions() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        checkDefaultSession(l.getSystemSessionInfo(), null, "getSystemSessionInfo without permission");
        h.perms.add(MediaRouterLogic.MODIFY_AUDIO_ROUTING);
        MediaRouterLogic.Session s = l.getSystemSessionInfo();
        check(s.selectedRoutes.equals(Collections.singletonList("DEVICE_ROUTE")), "with MODIFY_AUDIO_ROUTING: selected DEVICE_ROUTE, got " + s.selectedRoutes);
        check(s.clientPackageName == null, "getSystemSessionInfo with permission: getSessionForPackage(null) -> client null, got " + s.clientPackageName);
        h.perms.clear();
        expect(SecurityException.class, "callerPackageName does not match calling uid.", "ForPackage other caller",
                () -> l.getSystemSessionInfoForPackage("com.other", "com.x"));
        checkDefaultSession(l.getSystemSessionInfoForPackage("com.app", "com.x"), "com.x", "ForPackage without privileged permission");
        h.perms.add(MediaRouterLogic.MODIFY_AUDIO_ROUTING);
        checkDefaultSession(l.getSystemSessionInfoForPackage("com.app", "com.x"), "com.x", "ForPackage: MODIFY_AUDIO_ROUTING is not privileged");
        h.perms.clear();
        h.perms.add(MediaRouterLogic.MEDIA_CONTENT_CONTROL);
        s = l.getSystemSessionInfoForPackage("com.app", "com.x");
        check(s.selectedRoutes.equals(Collections.singletonList("DEVICE_ROUTE")) && "com.x".equals(s.clientPackageName), "ForPackage privileged: system session for the target");
    }

    static void router2() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        expect(SecurityException.class, "packageName must match the calling uid", "registerRouter2 other package checked first",
                () -> l.registerRouter2(null, "com.other"));
        expect(NullPointerException.class, "router must not be null", "registerRouter2(null)", () -> l.registerRouter2(null, "com.app"));
        expect(SecurityException.class, "packageName must match the calling uid", "registerRouter2 empty package", () -> l.registerRouter2(new Cb(), ""));
        Cb r = new Cb();
        l.registerRouter2(r, "com.app");
        check(h.registered.isEmpty(), "notifyRouterRegistered is not made inside registerRouter2");
        check(h.queue.size() == 1, "one notification posted, got " + h.queue.size());
        l.registerRouter2(r, "com.app");
        check(h.queue.size() == 1 && l.routerCount() == 1, "same binder registered once");
        h.drain();
        check(h.registered.size() == 1, "notifyRouterRegistered delivered once, got " + h.registered.size());
        if (!h.registered.isEmpty()) {
            Object[] e = h.registered.get(0);
            check(e[0] == r, "delivered to the router");
            @SuppressWarnings("unchecked") List<MediaRouterLogic.Route> routes = (List<MediaRouterLogic.Route>) e[1];
            check(routes.size() == 1, "one route");
            checkDefaultRoute(routes.get(0), "registered route");
            checkDefaultSession((MediaRouterLogic.Session) e[2], "", "registered session");
        }
        Cb r2 = new Cb();
        l.registerRouter2(r2, "com.app");
        l.unregisterRouter2(r2);
        h.drain();
        check(h.registered.size() == 2, "posted notification still delivered after unregister (AOSP holds the record)");
        expect(NullPointerException.class, "router must not be null", "unregisterRouter2(null)", () -> l.unregisterRouter2(null));

        FakeHost p = new FakeHost();
        p.perms.add(MediaRouterLogic.MODIFY_AUDIO_ROUTING);
        MediaRouterLogic lp = new MediaRouterLogic(p);
        lp.registerRouter2(new Cb(), "com.app");
        p.drain();
        Object[] e = p.registered.get(0);
        @SuppressWarnings("unchecked") List<MediaRouterLogic.Route> routes = (List<MediaRouterLogic.Route>) e[1];
        check(routes.get(0).originalId.equals("DEVICE_ROUTE"), "with system routing permission: the device route");
        check(((MediaRouterLogic.Session) e[2]).selectedRoutes.equals(Collections.singletonList("DEVICE_ROUTE")), "with system routing permission: the system session");
    }

    static void sessionOps() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        Cb r = new Cb();
        Object old = new Object();
        l.requestCreateSessionWithRouter2(r, 1, 0, old, ref("DEFAULT_ROUTE", true));
        check(h.queue.isEmpty(), "unregistered router: create session ignored");
        l.registerRouter2(r, "com.app");
        h.drain();
        expect(NullPointerException.class, "oldSession must not be null", "create session null old session",
                () -> l.requestCreateSessionWithRouter2(r, 1, 0, null, ref("DEFAULT_ROUTE", true)));
        expect(NullPointerException.class, "route must not be null", "create session null route",
                () -> l.requestCreateSessionWithRouter2(r, 1, 0, old, null));
        l.requestCreateSessionWithRouter2(r, 5, 0, old, ref("DEFAULT_ROUTE", true));
        check(h.created.isEmpty(), "session result not delivered inside the call");
        h.drain();
        check(h.created.size() == 1 && (int) h.created.get(0)[1] == 5, "create on DEFAULT_ROUTE: one answer for request 5");
        checkDefaultSession((MediaRouterLogic.Session) h.created.get(0)[2], "", "created session");
        l.requestCreateSessionWithRouter2(r, 6, 0, old, ref("DEVICE_ROUTE", true));
        h.drain();
        check(h.created.get(1)[2] == null && (int) h.created.get(1)[1] == 6, "create on another system route without permission fails");
        l.requestCreateSessionWithRouter2(r, 7, 0, old, new MediaRouterLogic.RouteRef("x/.P:R", "x/.P", "R", false));
        h.drain();
        check(h.created.get(2)[2] == null, "create on a route of an unknown provider fails");
        l.requestCreateSessionWithRouter2(r, 8, 42, old, ref("DEFAULT_ROUTE", true));
        h.drain();
        check(h.created.get(3)[2] == null, "a manager request id without a manager fails");

        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "transfer empty session id",
                () -> l.transferToRouteWithRouter2(r, "", ref("DEFAULT_ROUTE", true)));
        int n = h.created.size();
        Cb other = new Cb();
        h.packages.put(h.uid, new String[] {"com.app", "com.app.b"});
        l.registerRouter2(other, "com.app.b");
        h.drain();
        check(l.getSystemSessionInfo().transferReason == 0, "before any transfer: TRANSFER_REASON_FALLBACK");
        l.transferToRouteWithRouter2(r, "x/.P:S", ref("DEFAULT_ROUTE", true));
        l.transferToRouteWithRouter2(r, PROVIDER + ":SYSTEM_SESSION", new MediaRouterLogic.RouteRef("x/.P:DEFAULT_ROUTE", "x/.P", "DEFAULT_ROUTE", false));
        h.drain();
        check(h.changed.isEmpty() && h.created.size() == n, "transfer in a foreign session or to a foreign provider's route: ignored");
        l.transferToRouteWithRouter2(r, PROVIDER + ":SYSTEM_SESSION", ref("DEFAULT_ROUTE", true));
        check(h.changed.isEmpty(), "session change not reported inside the call");
        h.drain();
        check(h.created.size() == n, "transfer to the default route answers no creation");
        check(h.changed.size() == 2, "transfer to the selected route: every router told the session changed, got " + h.changed.size());
        for (Object[] e : h.changed) {
            MediaRouterLogic.Session cs = (MediaRouterLogic.Session) e[1];
            check(cs.transferReason == 2 && cs.selectedRoutes.equals(Collections.singletonList("DEFAULT_ROUTE")), "changed default session: reason APP, got " + cs.transferReason);
            if (e[0] == r) check(Integer.valueOf(200).equals(cs.initiatorUserId) && "com.app".equals(cs.initiatorPackageName), "the initiating router sees itself as initiator");
            else check(cs.initiatorUserId == null && cs.initiatorPackageName == null, "another package's router does not see the initiator (maybeClearTransferInitiatorIdentity)");
        }
        MediaRouterLogic.Session after = l.getSystemSessionInfo();
        check(after.transferReason == 2 && "com.app".equals(after.initiatorPackageName), "the session keeps reason APP and the initiator");
        l.transferToRouteWithRouter2(r, PROVIDER + ":SYSTEM_SESSION", ref("DEFAULT_ROUTE", true));
        h.drain();
        check(h.changed.size() == 2, "the same transfer again changes nothing and reports nothing");
        l.transferToRouteWithRouter2(other, PROVIDER + ":SYSTEM_SESSION", ref("DEFAULT_ROUTE", true));
        h.drain();
        check(h.changed.size() == 4 && "com.app.b".equals(l.getSystemSessionInfo().initiatorPackageName), "another initiator changes the session again");
        l.requestCreateSessionWithRouter2(r, 11, 0, old, ref("DEFAULT_ROUTE", true));
        h.drain();
        MediaRouterLogic.Session cr = (MediaRouterLogic.Session) h.created.get(h.created.size() - 1)[2];
        check(cr.transferReason == 2 && cr.initiatorPackageName == null, "created default session: current reason, initiator hidden from another package");
        n = h.created.size();
        l.transferToRouteWithRouter2(r, PROVIDER + ":SYSTEM_SESSION", ref("DEVICE_ROUTE", true));
        h.drain();
        check(h.created.size() == n + 1 && h.created.get(n)[2] == null && (int) h.created.get(n)[1] == -1,
                "transfer to another system route without permission: creation failed for DUMMY_REQUEST_ID");

        FakeHost p = new FakeHost();
        p.perms.add(MediaRouterLogic.MODIFY_AUDIO_ROUTING);
        MediaRouterLogic lp = new MediaRouterLogic(p);
        Cb rp = new Cb();
        lp.registerRouter2(rp, "com.app");
        p.drain();
        lp.requestCreateSessionWithRouter2(rp, 9, 0, old, ref("DEVICE_ROUTE", true));
        p.drain();
        MediaRouterLogic.Session sp = (MediaRouterLogic.Session) p.created.get(0)[2];
        check(sp != null && sp.selectedRoutes.equals(Collections.singletonList("DEVICE_ROUTE")), "with permission: device route answers the system session");
        check(sp != null && sp.transferReason == 2 && "com.app".equals(sp.initiatorPackageName), "create on the device route: reason APP, this router as initiator");
        check(p.changed.size() == 1 && ((MediaRouterLogic.Session) p.changed.get(0)[1]).selectedRoutes.equals(Collections.singletonList("DEVICE_ROUTE")),
                "create on the device route: routers with permission told the system session changed");
        lp.transferToRouteWithRouter2(rp, PROVIDER + ":SYSTEM_SESSION", ref("DEVICE_ROUTE", true));
        p.drain();
        check(p.created.size() == 1 && p.changed.size() == 1, "with permission: the same initiator transferring again reports nothing");

        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "select empty session", () -> l.selectRouteWithRouter2(r, "", ref("DEFAULT_ROUTE", true)));
        expect(NullPointerException.class, "route must not be null", "deselect null route", () -> l.deselectRouteWithRouter2(r, "s", null));
        expect(NullPointerException.class, "uniqueSessionId must not be null", "session volume null id", () -> l.setSessionVolumeWithRouter2(r, null, 1));
        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "session volume empty id", () -> l.setSessionVolumeWithRouter2(r, "", 1));
        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "release empty id", () -> l.releaseSessionWithRouter2(r, ""));
        expect(NullPointerException.class, "route must not be null", "route volume null route", () -> l.setRouteVolumeWithRouter2(r, null, 1));
        n = h.created.size();
        noThrow("select / deselect / volume / release", () -> {
            l.selectRouteWithRouter2(r, "s", ref("DEFAULT_ROUTE", true));
            l.deselectRouteWithRouter2(r, "s", ref("DEFAULT_ROUTE", true));
            l.setSessionVolumeWithRouter2(r, "s", 3);
            l.releaseSessionWithRouter2(r, "s");
            l.setRouteVolumeWithRouter2(r, ref("DEFAULT_ROUTE", true), 3);
        });
        h.drain();
        check(h.created.size() == n, "no callback from the system session operations");
    }

    static void scanningAndListing() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        Cb r = new Cb();
        expect(IllegalArgumentException.class, "Scanning state 3 is not valid.", "invalid scanning state", () -> l.updateScanningStateWithRouter2(r, 3));
        noThrow("unregistered router: full scan ignored", () -> l.updateScanningStateWithRouter2(r, 2));
        l.registerRouter2(r, "com.app");
        noThrow("scan while interactive", () -> l.updateScanningStateWithRouter2(r, 1));
        expect(SecurityException.class, "Screen off scan requires MEDIA_ROUTING_CONTROL", "full scan without permission", () -> l.updateScanningStateWithRouter2(r, 2));
        FakeHost m = new FakeHost();
        m.perms.add(MediaRouterLogic.MEDIA_CONTENT_CONTROL);
        MediaRouterLogic lm = new MediaRouterLogic(m);
        Cb rm = new Cb();
        lm.registerRouter2(rm, "com.app");
        noThrow("full scan with MEDIA_CONTENT_CONTROL and its flag", () -> lm.updateScanningStateWithRouter2(rm, 2));
        m.flags.put(MediaRouterLogic.FLAG_FULL_SCAN_WITH_MCC, false);
        Cb rm2 = new Cb();
        lm.registerRouter2(rm2, "com.app");
        expect(SecurityException.class, "MEDIA_ROUTING_CONTROL", "MEDIA_CONTENT_CONTROL without its flag", () -> lm.updateScanningStateWithRouter2(rm2, 2));

        expect(NullPointerException.class, "preference must not be null", "discovery null preference", () -> l.setDiscoveryRequestWithRouter2(r, null));
        noThrow("discovery preference recorded", () -> l.setDiscoveryRequestWithRouter2(r, new Object()));

        noThrow("listing without components", () -> l.setRouteListingPreference(r, new Object(), null, null, null, null));
        noThrow("listing null preference", () -> l.setRouteListingPreference(r, null, null, null, null, null));
        expect(IllegalArgumentException.class, "packageName does not belong to the calling uid", "listing component of another package",
                () -> l.setRouteListingPreference(r, new Object(), "com.other", "A", null, null));
        expect(IllegalArgumentException.class, "Unable to resolve", "listing component that is not an activity for the action",
                () -> l.setRouteListingPreference(r, new Object(), "com.app", "A", null, null));
        h.activities.add("com.app/A#android.media.action.TRANSFER_MEDIA");
        noThrow("listing with a valid transfer activity", () -> l.setRouteListingPreference(r, new Object(), "com.app", "A", null, null));
        expect(IllegalArgumentException.class, "android.media.action.RESOLVE_MISSING_PERMISSIONS", "missing-permissions component checked with its own action",
                () -> l.setRouteListingPreference(r, new Object(), null, null, "com.app", "A"));
        h.uid = 2000;
        h.activities.add("com.other/B#android.media.action.TRANSFER_MEDIA");
        noThrow("shell uid: package ownership not checked", () -> l.setRouteListingPreference(r, new Object(), "com.other", "B", null, null));
    }

    static void suggestions() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        Cb a = new Cb(), b = new Cb(), x = new Cb();
        check(l.getDeviceSuggestionsWithRouter2(x).isEmpty(), "unregistered router: no suggestions");
        noThrow("unregistered router: set ignored", () -> l.setDeviceSuggestionsWithRouter2(x, "L"));
        check(h.queue.isEmpty(), "unregistered set posts nothing");
        l.registerRouter2(a, "com.app");
        l.registerRouter2(b, "com.app");
        h.drain();
        List<String> list = new ArrayList<>(Arrays.asList("s1", "s2"));
        l.setDeviceSuggestionsWithRouter2(a, list);
        check(h.suggestions.isEmpty(), "suggestion update not delivered inside the call");
        h.drain();
        check(h.suggestions.size() == 2, "every router of the package told, got " + h.suggestions.size());
        check(h.suggestions.stream().allMatch(e -> "com.app".equals(e[1]) && e[2] == list), "suggesting package and list");
        Object kept = l.getDeviceSuggestionsWithRouter2(a).get("com.app");
        check(list.equals(kept), "kept on the suggesting router");
        list.add("s3");
        check(Arrays.asList("s1", "s2").equals(l.getDeviceSuggestionsWithRouter2(a).get("com.app")), "a copy is kept (the app's later change does not show)");
        check(l.getDeviceSuggestionsWithRouter2(b).isEmpty(), "kept per router record");
        l.setDeviceSuggestionsWithRouter2(a, null);
        h.drain();
        check(l.getDeviceSuggestionsWithRouter2(a).isEmpty(), "null removes");
        expect(NullPointerException.class, "router must not be null", "suggestions null router", () -> l.getDeviceSuggestionsWithRouter2(null));
    }

    static void managers() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        Cb m = new Cb();
        expect(SecurityException.class, "callerPackageName must match the calling uid", "registerManager other package", () -> l.registerManager(m, "com.other"));
        expect(SecurityException.class, "Must hold MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL permissions.", "registerManager unprivileged", () -> l.registerManager(m, "com.app"));
        expect(NullPointerException.class, "manager must not be null", "registerManager(null)", () -> l.registerManager(null, "com.app"));
        expect(SecurityException.class, "Must hold MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL permissions.", "registerProxyRouter unprivileged",
                () -> l.registerProxyRouter(m, "com.app", "com.x", new Object()));
        expect(IllegalArgumentException.class, "targetPackageName must not be empty", "registerProxyRouter empty target",
                () -> l.registerProxyRouter(m, "com.app", "", new Object()));
        h.perms.add(MediaRouterLogic.MEDIA_ROUTING_CONTROL);
        h.flags.put(MediaRouterLogic.FLAG_PRIVILEGED_ROUTING_FOR_MRC, false);
        expect(SecurityException.class, "Must hold", "MEDIA_ROUTING_CONTROL without its flag", () -> l.registerManager(m, "com.app"));
        h.perms.add(MediaRouterLogic.MEDIA_CONTENT_CONTROL);
        int pBefore = h.partials.size();
        expect(UnsupportedOperationException.class, "MediaRouter2Manager is not supported", "privileged manager refused loudly", () -> l.registerManager(m, "com.app"));
        check(h.partials.size() == pBefore + 1, "privileged manager refusal logs [PARTIAL]");
        expect(NullPointerException.class, "manager must not be null", "unregisterManager(null)", () -> l.unregisterManager(null));
        check(l.emptyManagerList(m).isEmpty(), "remote sessions / overrides empty");
        check(l.getDeviceSuggestionsWithManager(m).isEmpty(), "manager suggestions empty");
        expect(IllegalArgumentException.class, "Scanning state 7 is not valid.", "manager scanning state", () -> l.updateScanningState(m, 7));
        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "manager select empty session", () -> l.selectOrDeselectRouteWithManager(m, "", ref("DEFAULT_ROUTE", true)));
        expect(NullPointerException.class, "route must not be null", "manager select null route", () -> l.selectOrDeselectRouteWithManager(m, "s", null));
        expect(NullPointerException.class, null, "manager transfer null initiator", () -> l.transferToRouteWithManager(m, "s", ref("DEFAULT_ROUTE", true), null, "p"));
        expect(NullPointerException.class, "oldSession must not be null", "manager create null old session", () -> l.requestCreateSessionWithManager(m, null, ref("DEFAULT_ROUTE", true)));
        expect(IllegalArgumentException.class, "uniqueSessionId must not be empty", "manager release empty", () -> l.sessionCallWithManager(m, ""));
        expect(NullPointerException.class, "mTargetPackageName", "output switcher via an unregistered proxy router", () -> l.showMediaOutputSwitcherWithProxyRouter(m));
        noThrow("unregistered manager calls", () -> {
            l.unregisterManager(m);
            l.setDeviceSuggestionsWithManager(m);
            l.onDeviceSuggestionRequestedWithManager(m);
            l.setRouteVolumeWithManager(m, ref("DEFAULT_ROUTE", true));
            l.sessionCallWithManager(m, "s");
        });
        check(h.queue.isEmpty(), "manager calls schedule nothing");
    }

    static void switcher() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        expect(SecurityException.class, "packageName must match the calling identity", "switcher other package",
                () -> l.showMediaOutputSwitcherWithRouter2("com.other", false, -1, () -> null));
        check(!l.showMediaOutputSwitcherWithRouter2("com.app", false, -1, () -> null), "no output switcher: false");
        expect(SecurityException.class, "must own the provided session token", "foreign session token",
                () -> l.showMediaOutputSwitcherWithRouter2("com.app", true, 1, () -> "com.other"));
        check(!l.showMediaOutputSwitcherWithRouter2("com.app", true, h.uid, () -> "com.other"), "own uid's token accepted");
        check(!l.showMediaOutputSwitcherWithRouter2("com.app", true, 1, () -> "com.app"), "a token of the caller's package accepted");
        h.flags.put(MediaRouterLogic.FLAG_ROUTE_VISIBILITY_CONTROL_API, false);
        boolean[] asked = {false};
        check(!l.showMediaOutputSwitcherWithRouter2("com.app", true, 1, () -> { asked[0] = true; return "com.other"; }), "token ignored with the visibility flag off");
        check(!asked[0], "with the flag off the session owner is not resolved (no MediaController)");
    }

    static void partial() {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        l.registerClientAsUser(new Cb(), "com.app", 200);
        l.getSystemRoutes("com.app", false);
        l.registerRouter2(new Cb(), "com.app");
        check(h.partials.size() == 1, "[PARTIAL] once per process, got " + h.partials.size());
        check(!h.partials.isEmpty() && h.partials.get(0).contains("built-in speaker only"), "[PARTIAL] names the limit");
        FakeHost h2 = new FakeHost();
        MediaRouterLogic l2 = new MediaRouterLogic(h2);
        l2.getSystemRoutes("com.app", false);
        check(h2.partials.size() == 1, "getSystemRoutes alone logs the [PARTIAL]");
    }

    static void concurrency() throws Exception {
        FakeHost h = new FakeHost();
        MediaRouterLogic l = new MediaRouterLogic(h);
        int threads = 8, per = 200;
        ExecutorService ex = Executors.newFixedThreadPool(threads);
        List<Cb> routers = Collections.synchronizedList(new ArrayList<>());
        List<Future<?>> fs = new ArrayList<>();
        Cb shared = new Cb();
        for (int t = 0; t < threads; t++) {
            fs.add(ex.submit(() -> {
                for (int i = 0; i < per; i++) {
                    Cb c = new Cb();
                    l.registerClientAsUser(c, "com.app", 200);
                    Cb r = new Cb();
                    routers.add(r);
                    l.registerRouter2(r, "com.app");
                    l.registerRouter2(shared, "com.app");
                    if (i % 2 == 0) l.unregisterClient(c);
                }
                return null;
            }));
        }
        for (Future<?> f : fs) f.get(60, TimeUnit.SECONDS);
        ex.shutdown();
        check(l.clientCount() == threads * per / 2, "concurrent client registrations, got " + l.clientCount());
        check(l.routerCount() == threads * per + 1, "concurrent router registrations (shared once), got " + l.routerCount());
        check(h.queue.size() == threads * per + 1, "one notification per router, got " + h.queue.size());
    }
}
'''


def run(root):
    fails = audit(root)
    pin_out, pin_n = pins(root)
    fails += [p for p in pin_out if p.startswith('FAIL')]
    skips = [p for p in pin_out if p.startswith('SKIP')]
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/media').mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/media/MediaRouterLogic.java')
        (td / 'adapter/media/MediaRouterHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/media/MediaRouterLogic.java', 'adapter/media/MediaRouterHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0, skips, pin_n
        try:
            r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.media.MediaRouterHostTest'],
                               capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return fails + ['FAIL java: timeout'], 0, skips, pin_n
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0), skips, pin_n


MUTATIONS = [
    ('legacy package check dropped', LOGIC, '        if (!validatePackageName(uid, packageName)) {\n            throw new SecurityException("packageName must match the calling uid");\n        }\n        final int pid = mHost.callingPid();\n        final int resolvedUserId',
     '        final int pid = mHost.callingPid();\n        final int resolvedUserId'),
    ('cross-user allowed without INTERACT_ACROSS_USERS_FULL', LOGIC, '        if (!mHost.hasPermission(INTERACT_ACROSS_USERS_FULL)) {', '        if (false) {'),
    ('special user accepted', LOGIC, '        if (targetUserId < 0) {\n            throw new IllegalArgumentException("Call does not support special user #" + targetUserId);\n        }\n', ''),
    ('USER_CURRENT accepted without permission', LOGIC, '                if (userId == USER_CURRENT_OR_SELF) {\n                    targetUserId = callingUserId;', '                if (userId == USER_CURRENT_OR_SELF || userId == USER_CURRENT) {\n                    targetUserId = callingUserId;'),
    ('USER_CURRENT_OR_SELF refused without permission', LOGIC, '                if (userId == USER_CURRENT_OR_SELF) {\n                    targetUserId = callingUserId;', '                if (false) {\n                    targetUserId = callingUserId;'),
    ('system uid not exempt from the cross-user check', LOGIC, '        if (uid != ROOT_UID && uid != SYSTEM_UID) {\n            if (!mHost.hasPermission(INTERACT_ACROSS_USERS_FULL)) {', '        if (uid != ROOT_UID) {\n            if (!mHost.hasPermission(INTERACT_ACROSS_USERS_FULL)) {'),
    ('formatUid app id not offset', LOGIC, "            sb.append('a').append(appId - FIRST_APPLICATION_UID);", "            sb.append('a').append(appId);"),
    ('duplicate client replaces the record', LOGIC, '            if (mAllClientRecords.get(binder) == null) {\n                mAllClientRecords.put(binder,',
     '            if (true) {\n                mAllClientRecords.put(new Object(),'),
    ('remote display not masked for untrusted', LOGIC, '                routeTypes &= ~ROUTE_TYPE_REMOTE_DISPLAY;', '                routeTypes &= ~0;'),
    ('null routeId accepted', LOGIC, '    void requestSetVolume(Object client, String routeId, int volume) {\n        Objects.requireNonNull(routeId, "routeId must not be null");',
     '    void requestSetVolume(Object client, String routeId, int volume) {'),
    ('setBluetoothA2dpOn(null) accepted', LOGIC, '            throw new IllegalArgumentException("client must not be null");', '            return;'),
    ('getSystemRoutes package check dropped', LOGIC, '    List<Route> getSystemRoutes(String callerPackageName, boolean isProxyRouter) {\n        if (!validatePackageName(mHost.callingUid(), callerPackageName)) {',
     '    List<Route> getSystemRoutes(String callerPackageName, boolean isProxyRouter) {\n        if (false) {'),
    ('one Bluetooth permission enough', LOGIC, '(mHost.hasPermission(BLUETOOTH_CONNECT) && mHost.hasPermission(BLUETOOTH_SCAN))',
     '(mHost.hasPermission(BLUETOOTH_CONNECT) || mHost.hasPermission(BLUETOOTH_SCAN))'),
    ('everyone has system routing permission', LOGIC, '        return mHost.hasPermission(MODIFY_AUDIO_ROUTING)\n                ||', '        return true\n                ||'),
    ('MEDIA_ROUTING_CONTROL flag ignored', LOGIC, '        if (!mHost.flag(FLAG_PRIVILEGED_ROUTING_FOR_MRC)) return false;\n', ''),
    ('proxy router uses system routing permission', LOGIC, 'isProxyRouter ? hasPrivilegedRoutingPermissions() : hasSystemRoutingPermissions()', 'hasSystemRoutingPermissions()'),
    ('default route id wrong', LOGIC, '    static final String ROUTE_ID_DEFAULT = "DEFAULT_ROUTE";', '    static final String ROUTE_ID_DEFAULT = "DEVICE_ROUTE";'),
    ('provider id wrong', LOGIC, '    static final String SYSTEM_PROVIDER_ID = "com.android.server.media/.SystemMediaRoute2Provider";',
     '    static final String SYSTEM_PROVIDER_ID = "com.android.server.media.SystemMediaRoute2Provider";'),
    ('default route not a system route', LOGIC, 'd.volumeMax, d.features, d.connectionState, true, d.suitabilityStatus, null);', 'd.volumeMax, d.features, d.connectionState, false, d.suitabilityStatus, null);'),
    ('fixed volume ignored', LOGIC, 'mHost.volumeFixed() ? PLAYBACK_VOLUME_FIXED : PLAYBACK_VOLUME_VARIABLE', 'PLAYBACK_VOLUME_VARIABLE'),
    ('feature dropped', LOGIC, '        features.add(FEATURE_LIVE_VIDEO);\n', ''),
    ('invalid suitability passed through', LOGIC, '            default:\n                return SUITABILITY_STATUS_SUITABLE_FOR_DEFAULT_TRANSFER;', '            default:\n                return s;'),
    ('route not connected', LOGIC, 'features, CONNECTION_STATE_CONNECTED,', 'features, 0,'),
    ('default session selects the device route', LOGIC, '                    Collections.singletonList(ROUTE_ID_DEFAULT), RELEASE_UNSUPPORTED, mTransferReason,',
     '                    Collections.singletonList(DEVICE_ROUTE_ID), RELEASE_UNSUPPORTED, mTransferReason,'),
    ('default session keeps an empty client instead of the target', LOGIC, '        return defaultSession().withClientPackageName(targetPackageName);', '        return defaultSession();'),
    ('ForPackage uses system routing permission', LOGIC, '        boolean permitted = targetPackageName == null\n                ? hasSystemRoutingPermissions()\n                : hasPrivilegedRoutingPermissions();',
     '        boolean permitted = hasSystemRoutingPermissions();'),
    ('notifyRouterRegistered made synchronously', LOGIC, '        mHost.post(() -> {\n            List<Route> routes', '        ((Runnable) () -> {\n            List<Route> routes'),
    ('duplicate router registered twice', LOGIC, '            if (mAllRouterRecords.get(binder) != null) {\n                mHost.log("registerRouter2Locked: Same router already exists. packageName=" + packageName);\n                return;\n            }\n', ''),
    ('router package checked after null check', LOGIC, '        if (!validatePackageName(uid, packageName)) {\n            throw new SecurityException("packageName must match the calling uid");\n        }\n        Objects.requireNonNull(router, "router must not be null");',
     '        Objects.requireNonNull(router, "router must not be null");\n        if (!validatePackageName(uid, packageName)) {\n            throw new SecurityException("packageName must match the calling uid");\n        }'),
    ('session to another system route allowed', LOGIC, '        if (route.systemRoute && !hasSystemRoutingPermissions() && !Objects.equals(route.uniqueId, defaultRouteId)) {\n            mHost.log(',
     '        if (false) {\n            mHost.log('),
    ('manager request id ignored', LOGIC, '        if (managerRequestId != MANAGER_REQUEST_ID_NONE) {', '        if (false) {'),
    ('session answered synchronously', LOGIC, '        mHost.post(() -> mHost.notifySessionCreated(r.router, requestId, session));', '        mHost.notifySessionCreated(r.router, requestId, session);'),
    ('transfer to another system route not refused', LOGIC, '            postSessionCreated(r, ORIGINAL_DUMMY_REQUEST_ID, null);\n            return;', '            return;'),
    ('scanning state not validated', LOGIC, '            throw new IllegalArgumentException("Scanning state " + scanningState + " is not valid.");', '            return;'),
    ('full scan allowed without permission', LOGIC, '            throw new SecurityException("Screen off scan requires MEDIA_ROUTING_CONTROL");', '            ;'),
    ('listing component ownership not checked', LOGIC, '            if (!validatePackageName(uid, pkg)) {\n                String[] names', '            if (false) {\n                String[] names'),
    ('listing activity not resolved', LOGIC, '        if (!mHost.isValidActivityComponent(pkg, cls, action)) {', '        if (false) {'),
    ('suggestions told only to the caller', LOGIC, '                if (Objects.equals(r.packageName, self.packageName)) samePackage.add(r);', '                if (r == self) samePackage.add(r);'),
    ('suggestion null does not remove', LOGIC, '                self.deviceSuggestions.remove(self.packageName);', '                ;'),
    ('manager registration allowed', LOGIC, '            throw new SecurityException("Must hold MEDIA_CONTENT_CONTROL or MEDIA_ROUTING_CONTROL permissions.");', '            return;'),
    ('output switcher answers true', LOGIC, '        logPartialOnce();\n        return false;\n    }\n\n    void registerRouter2', '        logPartialOnce();\n        return true;\n    }\n\n    void registerRouter2'),
    ('session token ownership not checked', LOGIC, '            if (callerUid != sessionUid && !Objects.equals(sessionOwnerPackageName, packageName)) {', '            if (false) {'),
    ('[PARTIAL] every time', LOGIC, '        if (mPartialLogged.compareAndSet(false, true)) {', '        if (true) {'),
    ('client map not locked', LOGIC, '        final Object binder = mHost.binderOf(client);\n        synchronized (mLock) {', '        final Object binder = mHost.binderOf(client);\n        {'),
    ('adapter: identity is the wrapper, not asBinder()', ADAPTER, 'return ((IInterface) x).asBinder();', 'return x;'),
    ('adapter: callback failure not caught', ADAPTER, '                } catch (Throwable t) {\n                    AdapterLog.e(TAG, "[mediarouter] posted callback failed: " + t);', '                } catch (RuntimeException t) {\n                    AdapterLog.e(TAG, "[mediarouter] posted callback failed: " + t);'),
    ('adapter: initiator not set on sessions', ADAPTER, '                .setTransferReason(s.transferReason)\n                .setTransferInitiator(s.initiatorUserId == null ? null : UserHandle.of(s.initiatorUserId),\n                        s.initiatorPackageName);', '                .setTransferReason(s.transferReason);'),
    ('adapter: session change not delivered', ADAPTER, '                ((IMediaRouter2) router).notifySessionInfoChanged(toSession(session));', '                toSession(session);'),
    ('adapter: owner resolved eagerly', ADAPTER, '        java.util.function.Supplier<String> owner = () -> {', '        String eager = sessionToken == null ? null : new MediaController(context(), sessionToken).getPackageName();\n        java.util.function.Supplier<String> owner = () -> {'),
    ('transfer to the selected route not recorded', LOGIC, '            if (transferToSelectedDeviceRoute(r)) postSystemSessionChanged();', '            ;'),
    ('transfer change not reported', LOGIC, '            if (transferToSelectedDeviceRoute(r)) postSystemSessionChanged();', '            transferToSelectedDeviceRoute(r);'),
    ('repeat transfer reported', LOGIC, '            if (mTransferReason == TRANSFER_REASON_APP && Objects.equals(mInitiatorUserId, initiator.userId)\n                    && Objects.equals(mInitiatorPackageName, initiator.packageName)) {\n                return false;\n            }', ''),
    ('initiator not cleared for other packages', LOGIC, '        return s.initiatorUserId == null && s.initiatorPackageName == null ? s : s.withoutInitiator();', '        return s;'),
    ('foreign session transferred', LOGIC, '        if (!SYSTEM_PROVIDER_ID.equals(route.providerId) || !SYSTEM_PROVIDER_ID.equals(providerIdOf(uniqueSessionId))) {', '        if (!SYSTEM_PROVIDER_ID.equals(route.providerId)) {'),
    ('create on the device route does not transfer', LOGIC, '            boolean changed = transferToSelectedDeviceRoute(r);', '            boolean changed = false;'),
    ('device route without provider package', LOGIC, '                /* systemRoute= */ true, builtInSpeakerSuitability(), SYSTEM_PROVIDER_PACKAGE);', '                /* systemRoute= */ true, builtInSpeakerSuitability(), null);'),
    ('default route gets the provider package', LOGIC, '                d.volumeMax, d.features, d.connectionState, true, d.suitabilityStatus, null);', '                d.volumeMax, d.features, d.connectionState, true, d.suitabilityStatus, d.providerPackageName);'),
    ('null target answered with an empty client', LOGIC, '            return systemSession().withClientPackageName(targetPackageName);\n        }\n        return defaultSession()', '            return systemSession().withClientPackageName(targetPackageName == null ? "" : targetPackageName);\n        }\n        return defaultSession()'),
    ('suggestions kept by reference', LOGIC, 'suggestions instanceof List ? new ArrayList<>((List<?>) suggestions) : suggestions);', 'suggestions);'),
    ('session owner resolved before the flag', LOGIC, '        if (hasSessionToken && mHost.flag(FLAG_ROUTE_VISIBILITY_CONTROL_API)) {\n            // AOSP builds', '        String early = hasSessionToken ? sessionOwnerPackage.get() : null;\n        if (hasSessionToken && mHost.flag(FLAG_ROUTE_VISIBILITY_CONTROL_API)) {\n            // AOSP builds'),
    ('adapter: providerId not set on routes', ADAPTER, '                .setSuitabilityStatus(r.suitabilityStatus)\n                .setProviderId(r.providerId);', '                .setSuitabilityStatus(r.suitabilityStatus);'),
    ('adapter: [PARTIAL] prefix lost', ADAPTER, 'AdapterLog.w(TAG, "[PARTIAL] " + message);', 'AdapterLog.w(TAG, message);'),
    ('adapter: proxy flag dropped', ADAPTER, 'mLogic.getSystemRoutes(callerPackageName, isProxyRouter)', 'mLogic.getSystemRoutes(callerPackageName, false)'),
    ('adapter: register line claimed before the Logic check', ADAPTER,
     "        mLogic.registerClientAsUser(client, packageName, userId);\n        // Gate evidence after the logic's package-for-uid check passed and the client was recorded.\n        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_REGISTER);",
     "        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_REGISTER);\n        mLogic.registerClientAsUser(client, packageName, userId);"),
    ('adapter: one case for router and proxy', ADAPTER, 'isProxyRouter ? ROUTED_SYSTEM_ROUTES_PROXY : ROUTED_SYSTEM_ROUTES_ROUTER', 'ROUTED_SYSTEM_ROUTES_ROUTER'),
    ('adapter: proxy key logs the router case', ADAPTER, '"getSystemRoutes", "PROXY"', '"getSystemRoutes", "ROUTER"'),
    ('adapter: constant route count', ADAPTER, '"list", routes.size()', '"list", 1'),
    ('adapter: wrong owner source', ADAPTER, '.token(AdapterLog.RoutedField.OWNER, "UID_PACKAGE_MATCH").emit();\n        }\n        return routes;',
     '.token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();\n        }\n        return routes;'),
    ('route dropped', SM, '            case "media_router":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_media_router_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed, skips, pin_n = run(ROOT)
    for s in skips:
        print(s)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(HOST) + 4 + (0 if skips else pin_n)
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager', 'FAIL pin')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _, _, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_media_router_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
