/*
 * MediaSessionServiceAdapter.java
 *
 * ISessionManager adapter for the "media_session" service
 * (Context.MEDIA_SESSION_SERVICE).  AOSP serves it from MediaSessionService in
 * system_server; here it is served in the app process, by an in-process port
 * of AOSP 17 MediaSessionService / MediaSessionRecord / MediaSessionStack /
 * AudioPlayerStateMonitor (MediaSessionCore and friends).
 *
 * Installed via OHServiceManager.lookupAdapter("media_session").
 * MediaSessionManager takes this binder (MediaServiceManager
 * .getMediaSessionServiceRegisterer().get()).  Without the route its
 * mService is null and every `new MediaSession(...)` -- framework,
 * androidx MediaSessionCompat, media3 -- dies in its constructor with a
 * NullPointerException from MediaSessionManager.createSession (RTHK,
 * com.songn.est, Douyin, com.fzones.removeit).
 *
 * Design: doc/design/sub-service/media_session_adapter_design_v3.html
 *
 * Boundary (M1): the process sees and serves only its own sessions.  They are
 * not projected to OH AVSession, so OH system media controls, the control
 * center, and media/volume keys routed by OH (not delivered to this app's
 * focused window) do not reach them -- milestone M2, logged once as
 * [DEFERRED].  Keys that ARE delivered to the app's window and not consumed
 * come here through PhoneWindow / PhoneFallbackEventHandler
 * (dispatch*AsSystemService) and are dispatched to this process's sessions as
 * AOSP does -- except that media keys are dropped while
 * Settings.Secure.user_setup_complete reads 0, AOSP's setup-incomplete branch
 * (design doc D13; the settings bridge is expected to read it unset).
 *
 * Calling identity: every ISessionManager and ISession entry runs under
 * Binder.clearCallingIdentity(), so the core sees this process even when the
 * app calls in from a thread that is serving an incoming binder transaction
 * (there Binder.getCallingUid() is the remote uid; on AOSP the same call goes
 * to system_server as the app).  ISessionController keeps the binder identity,
 * as AOSP does, since a token can be handed to another process.  Two residues
 * (PR #45 review F2): (a) this process's MediaController called on such a
 * thread is recorded with the remote uid (controller attribution only:
 * RemoteUserInfo, controller permission checks); (b) if the app handed its
 * ISession or ISessionManager binder to another process (the framework never
 * does; a token carries only ISessionController), that process's calls would
 * run as this app, e.g. setFlags' MODIFY_PHONE_STATE check would test the app.
 * tool/tests/host_media_session_test.py checks the wrapping on the source
 * (group bindingIdentity).
 *
 * Permissions follow AOSP 17 method by method (MediaSessionCore).  Checks go
 * Context.checkPermission -> ActivityManagerAdapter.checkPermission; the
 * signature permissions involved have no OH mapping, so an installed app is
 * refused, except that ActivityManagerAdapter grants on an unknown token or an
 * exception (design doc D2).
 */
package adapter.media;

import adapter.audio.AudioServiceAdapter;
import adapter.core.AdapterLog;
import adapter.media.MediaSessionAidlPorts.ActiveSessionsListenerPort;
import adapter.media.MediaSessionAidlPorts.AndroidKey;
import adapter.media.MediaSessionAidlPorts.MediaKeyEventDispatchedListenerPort;
import adapter.media.MediaSessionAidlPorts.MediaKeyEventSessionChangedListenerPort;
import adapter.media.MediaSessionAidlPorts.MediaKeyListenerPort;
import adapter.media.MediaSessionAidlPorts.RemoteSessionCallbackPort;
import adapter.media.MediaSessionAidlPorts.Session2TokensListenerPort;
import adapter.media.MediaSessionAidlPorts.SessionCallbackPort;
import adapter.media.MediaSessionAidlPorts.VolumeKeyLongPressListenerPort;
import adapter.media.MediaSessionBinders.ControllerStub;
import adapter.media.MediaSessionBinders.SessionStub;
import adapter.media.MediaSessionPorts.C;
import adapter.media.MediaSessionPorts.Key;
import adapter.media.MediaSessionPorts.PlayerConfig;
import adapter.media.MediaSessionPorts.SessionBinders;

import android.app.ActivityThread;
import android.app.KeyguardManager;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.AudioPlaybackConfiguration;
import android.media.IAudioService;
import android.media.IRemoteSessionCallback;
import android.media.Rating;
import android.media.VolumeProvider;
import android.media.session.IActiveSessionsListener;
import android.media.session.IOnMediaKeyEventDispatchedListener;
import android.media.session.IOnMediaKeyEventSessionChangedListener;
import android.media.session.IOnMediaKeyListener;
import android.media.session.IOnVolumeKeyLongPressListener;
import android.media.session.ISession;
import android.media.session.ISession2TokensListener;
import android.media.session.ISessionCallback;
import android.media.session.ISessionManager;
import android.media.session.MediaController;
import android.media.session.MediaSession;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Binder;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.PowerManager;
import android.os.Process;
import android.os.RemoteException;
import android.os.ResultReceiver;
import android.os.ServiceManager;
import android.os.SystemClock;
import android.os.UserHandle;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.speech.RecognizerIntent;
import android.view.KeyEvent;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.IntConsumer;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class MediaSessionServiceAdapter extends ISessionManager.Stub
        implements ISessionManager {

    static final String TAG = "OH_MediaSessionAdapter";
    /** One WARN line per process on the first successful createSession (PR #41 review N2). */
    private static final AtomicBoolean sFirstSessionLogged = new AtomicBoolean(false);

    private static volatile MediaSessionServiceAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static MediaSessionServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (MediaSessionServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new MediaSessionServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private final HandlerThread mThread;
    private final Handler mHandler;
    private final AndroidHost mHost;
    private final MediaSessionCore mCore;
    private volatile boolean mPlaybackMonitorStarted;

    private MediaSessionServiceAdapter() {
        verifyConstants();
        // One thread for what AOSP runs on the service looper and on
        // "SessionRecordThread": controller pushes, sessions-changed pushes,
        // player-state messages, volume posts, key timeouts (design doc 4.4).
        mThread = new HandlerThread("MediaSessionService");
        mThread.start();
        mHandler = new Handler(mThread.getLooper());
        mHost = new AndroidHost();
        // IGNORED_AUDIO_USAGE_TYPES_FOR_PLAYBACK_TRACKING
        // (filter_session_audio_playback_by_usage, ENABLED in AOSP 17).
        Set<Integer> ignored = new HashSet<>();
        ignored.add(AudioAttributes.USAGE_NOTIFICATION);
        ignored.add(AudioAttributes.USAGE_NOTIFICATION_RINGTONE);
        ignored.add(AudioAttributes.USAGE_ALARM);
        ignored.add(AudioAttributes.USAGE_NOTIFICATION_EVENT);
        mCore = new MediaSessionCore(mHost, ignored);
        startPlaybackMonitorIfPossible();
        AdapterLog.i(TAG, "created (route \"media_session\"; AOSP 17 MediaSessionService "
                + "logic in-process, sessions of this process only)");
        AdapterLog.deferred(TAG, "media_session: sessions are not projected to OH AVSession -- "
                + "OH system media controls, the control center and OH-routed media/volume "
                + "keys do not reach them (milestone M2)");
    }

    /**
     * AudioPlayerStateMonitor's input: this process's AudioManager playback
     * callback, seeded with the current configurations (design doc D3).
     * Needs the application context; retried on each createSession until it
     * is there.
     */
    private void startPlaybackMonitorIfPossible() {
        if (mPlaybackMonitorStarted) {
            return;
        }
        synchronized (this) {
            if (mPlaybackMonitorStarted) {
                return;
            }
            Context ctx = ActivityThread.currentApplication();
            if (ctx == null) {
                return;
            }
            AudioManager am = ctx.getSystemService(AudioManager.class);
            if (am == null) {
                AdapterLog.w(TAG, "no AudioManager: media button session cannot follow "
                        + "playback yet");
                return;
            }
            am.registerAudioPlaybackCallback(new AudioManager.AudioPlaybackCallback() {
                @Override
                public void onPlaybackConfigChanged(List<AudioPlaybackConfiguration> configs) {
                    mCore.playerStateMonitor().onPlaybackConfigChanged(toPlayerConfigs(configs));
                }
            }, mHandler);
            List<AudioPlaybackConfiguration> current = am.getActivePlaybackConfigurations();
            mHandler.post(() -> mCore.playerStateMonitor()
                    .onPlaybackConfigChanged(toPlayerConfigs(current)));
            mPlaybackMonitorStarted = true;
            AdapterLog.partial(TAG, "media button session follows this process's audio "
                    + "players (AudioServiceAdapter registry); other apps' playback is not "
                    + "visible in-process");
        }
    }

    private static List<PlayerConfig> toPlayerConfigs(List<AudioPlaybackConfiguration> configs) {
        List<PlayerConfig> out = new ArrayList<>(configs.size());
        for (AudioPlaybackConfiguration c : configs) {
            AudioAttributes aa = c.getAudioAttributes();
            out.add(new PlayerConfig(c.getPlayerInterfaceId(), c.getClientUid(), c.isActive(),
                    aa != null ? aa.getUsage() : AudioAttributes.USAGE_UNKNOWN,
                    c.getPlayerType()));
        }
        return out;
    }

    /** The core mirrors framework constants; refuse to run if any drifted. */
    private static void verifyConstants() {
        int[][] pairs = {
            {C.STATE_NONE, PlaybackState.STATE_NONE},
            {C.STATE_STOPPED, PlaybackState.STATE_STOPPED},
            {C.STATE_PAUSED, PlaybackState.STATE_PAUSED},
            {C.STATE_PLAYING, PlaybackState.STATE_PLAYING},
            {C.STATE_FAST_FORWARDING, PlaybackState.STATE_FAST_FORWARDING},
            {C.STATE_REWINDING, PlaybackState.STATE_REWINDING},
            {C.STATE_BUFFERING, PlaybackState.STATE_BUFFERING},
            {C.STATE_CONNECTING, PlaybackState.STATE_CONNECTING},
            {C.STATE_SKIPPING_TO_PREVIOUS, PlaybackState.STATE_SKIPPING_TO_PREVIOUS},
            {C.STATE_SKIPPING_TO_NEXT, PlaybackState.STATE_SKIPPING_TO_NEXT},
            {C.PLAYBACK_TYPE_LOCAL, MediaController.PlaybackInfo.PLAYBACK_TYPE_LOCAL},
            {C.PLAYBACK_TYPE_REMOTE, MediaController.PlaybackInfo.PLAYBACK_TYPE_REMOTE},
            {C.VOLUME_CONTROL_FIXED, VolumeProvider.VOLUME_CONTROL_FIXED},
            {C.VOLUME_CONTROL_RELATIVE, VolumeProvider.VOLUME_CONTROL_RELATIVE},
            {C.VOLUME_CONTROL_ABSOLUTE, VolumeProvider.VOLUME_CONTROL_ABSOLUTE},
            {C.ADJUST_RAISE, AudioManager.ADJUST_RAISE},
            {C.ADJUST_LOWER, AudioManager.ADJUST_LOWER},
            {C.ADJUST_SAME, AudioManager.ADJUST_SAME},
            {C.ADJUST_MUTE, AudioManager.ADJUST_MUTE},
            {C.ADJUST_UNMUTE, AudioManager.ADJUST_UNMUTE},
            {C.ADJUST_TOGGLE_MUTE, AudioManager.ADJUST_TOGGLE_MUTE},
            {C.FLAG_SHOW_UI, AudioManager.FLAG_SHOW_UI},
            {C.FLAG_PLAY_SOUND, AudioManager.FLAG_PLAY_SOUND},
            {C.FLAG_VIBRATE, AudioManager.FLAG_VIBRATE},
            {C.FLAG_FROM_KEY, AudioManager.FLAG_FROM_KEY},
            {C.USE_DEFAULT_STREAM_TYPE, AudioManager.USE_DEFAULT_STREAM_TYPE},
            {C.STREAM_VOICE_CALL, AudioManager.STREAM_VOICE_CALL},
            {C.STREAM_MUSIC, AudioManager.STREAM_MUSIC},
            {C.STREAM_NOTIFICATION, AudioManager.STREAM_NOTIFICATION},
            {C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY, MediaSession.FLAG_EXCLUSIVE_GLOBAL_PRIORITY},
            {C.RESULT_MEDIA_KEY_HANDLED, MediaSessionManager.RESULT_MEDIA_KEY_HANDLED},
            {C.PLAYER_TYPE_JAM_SOUNDPOOL, AudioPlaybackConfiguration.PLAYER_TYPE_JAM_SOUNDPOOL},
            {C.RATING_NONE, Rating.RATING_NONE},
            {C.ACTION_DOWN, KeyEvent.ACTION_DOWN},
            {C.ACTION_UP, KeyEvent.ACTION_UP},
            {C.FLAG_LONG_PRESS, KeyEvent.FLAG_LONG_PRESS},
            {C.KEYCODE_HEADSETHOOK, KeyEvent.KEYCODE_HEADSETHOOK},
            {C.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE},
            {C.KEYCODE_MEDIA_STOP, KeyEvent.KEYCODE_MEDIA_STOP},
            {C.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_MEDIA_NEXT},
            {C.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_MEDIA_PREVIOUS},
            {C.KEYCODE_MEDIA_REWIND, KeyEvent.KEYCODE_MEDIA_REWIND},
            {C.KEYCODE_MEDIA_FAST_FORWARD, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD},
            {C.KEYCODE_MEDIA_PLAY, KeyEvent.KEYCODE_MEDIA_PLAY},
            {C.KEYCODE_MEDIA_PAUSE, KeyEvent.KEYCODE_MEDIA_PAUSE},
            {C.KEYCODE_MEDIA_RECORD, KeyEvent.KEYCODE_MEDIA_RECORD},
            {C.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_UP},
            {C.KEYCODE_VOLUME_DOWN, KeyEvent.KEYCODE_VOLUME_DOWN},
            {C.KEYCODE_VOLUME_MUTE, KeyEvent.KEYCODE_VOLUME_MUTE},
            {C.ROOT_UID, Process.ROOT_UID},
            {C.SYSTEM_UID, Process.SYSTEM_UID},
            {C.SHELL_UID, Process.SHELL_UID},
            {C.PER_USER_RANGE, UserHandle.PER_USER_RANGE},
            {C.USER_ALL, UserHandle.USER_ALL},
            {C.USER_CURRENT, UserHandle.USER_CURRENT},
            {C.UPSIDE_DOWN_CAKE, Build.VERSION_CODES.UPSIDE_DOWN_CAKE},
            {C.VANILLA_ICE_CREAM, Build.VERSION_CODES.VANILLA_ICE_CREAM},
        };
        for (int i = 0; i < pairs.length; i++) {
            if (pairs[i][0] != pairs[i][1]) {
                throw new IllegalStateException("media_session core constant #" + i + " is "
                        + pairs[i][0] + ", framework says " + pairs[i][1]);
            }
        }
        String[][] perms = {
            {C.INTERACT_ACROSS_USERS_FULL, android.Manifest.permission.INTERACT_ACROSS_USERS_FULL},
            {C.MEDIA_CONTENT_CONTROL, android.Manifest.permission.MEDIA_CONTENT_CONTROL},
            {C.STATUS_BAR_SERVICE, android.Manifest.permission.STATUS_BAR_SERVICE},
            {C.OVERRIDE_MEDIA_SESSION_OWNER,
                    android.Manifest.permission.OVERRIDE_MEDIA_SESSION_OWNER},
            {C.MODIFY_PHONE_STATE, android.Manifest.permission.MODIFY_PHONE_STATE},
            {C.SET_MEDIA_KEY_LISTENER, android.Manifest.permission.SET_MEDIA_KEY_LISTENER},
            {C.SET_VOLUME_KEY_LONG_PRESS_LISTENER,
                    android.Manifest.permission.SET_VOLUME_KEY_LONG_PRESS_LISTENER},
        };
        for (String[] p : perms) {
            if (!p[0].equals(p[1])) {
                throw new IllegalStateException("media_session permission " + p[0]
                        + " != framework " + p[1]);
            }
        }
    }

    // ==================================================================
    // ISessionManager
    // ==================================================================

    @Override
    public ISession createSession(String packageName, String overridePackageName,
            ISessionCallback sessionCb, String tag, Bundle sessionInfo, int userId)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            startPlaybackMonitorIfPossible();
            SessionRecordCore record = mCore.createSession(packageName, overridePackageName,
                    sessionCb == null ? null : new SessionCallbackPort(sessionCb), tag, sessionInfo,
                    userId);
            AdapterLog.i(TAG, "createSession(" + packageName + ", tag=" + tag + ") -> " + record
                    + " (in-process session; not projected to OH AVSession)");
            // One line per process at WARN (visible at the default threshold), so a
            // board log shows that a session was actually created, not only that the
            // route was taken (PR #41 review N2).
            if (sFirstSessionLogged.compareAndSet(false, true)) {
                AdapterLog.w(TAG, "createSession: first session in this process: pkg="
                        + packageName + " uid=" + android.os.Process.myUid() + " tag=" + tag);
            }
            return (ISession) record.getSessionBinder();
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public List<MediaSession.Token> getSessions(ComponentName compName, int userId,
            String packageNameFilter) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return toTokens(mCore.getSessions(compName == null ? null : compName.getPackageName(),
                    userId, packageNameFilter));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public MediaSession.Token getMediaKeyEventSession(String packageName) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return (MediaSession.Token) mCore.getMediaKeyEventSession(packageName);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public String getMediaKeyEventSessionPackageName(String packageName) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return mCore.getMediaKeyEventSessionPackageName(packageName);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void dispatchMediaKeyEvent(String packageName, boolean asSystemService,
            KeyEvent keyEvent, boolean needWakeLock) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.dispatchMediaKeyEvent(packageName, asSystemService, AndroidKey.wrap(keyEvent),
                    needWakeLock);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public boolean dispatchMediaKeyEventToSessionAsSystemService(String packageName,
            KeyEvent keyEvent, MediaSession.Token sessionToken) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            // AOSP dereferences the token (getUid) without a null check, as here.
            return mCore.dispatchMediaKeyEventToSessionAsSystemService(packageName,
                    AndroidKey.wrap(keyEvent), sessionToken, sessionToken.getUid());
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void dispatchVolumeKeyEvent(String packageName, String opPackageName,
            boolean asSystemService, KeyEvent keyEvent, int stream, boolean musicOnly)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.dispatchVolumeKeyEvent(packageName, opPackageName, asSystemService,
                    AndroidKey.wrap(keyEvent), stream, musicOnly);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void dispatchVolumeKeyEventToSessionAsSystemService(String packageName,
            String opPackageName, KeyEvent keyEvent, MediaSession.Token sessionToken)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.dispatchVolumeKeyEventToSessionAsSystemService(packageName, opPackageName,
                    AndroidKey.wrap(keyEvent), sessionToken, sessionToken.getUid());
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void dispatchAdjustVolume(String packageName, String opPackageName,
            int suggestedStream, int delta, int flags) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.dispatchAdjustVolume(packageName, opPackageName, suggestedStream, delta, flags);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void addSessionsListener(IActiveSessionsListener listener, ComponentName compName,
            int userId, String packageNameFilter) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.addSessionsListener(ActiveSessionsListenerPort.wrap(listener),
                    compName == null ? null : compName.getPackageName(), userId, packageNameFilter);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void removeSessionsListener(IActiveSessionsListener listener) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.removeSessionsListener(ActiveSessionsListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void removeSessionsListenerForPackage(IActiveSessionsListener listener)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.removeSessionsListenerForPackage(ActiveSessionsListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void addSession2TokensListener(ISession2TokensListener listener, int userId)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.addSession2TokensListener(Session2TokensListenerPort.wrap(listener), userId);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void removeSession2TokensListener(ISession2TokensListener listener)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.removeSession2TokensListener(Session2TokensListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void registerRemoteSessionCallback(IRemoteSessionCallback rvc)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.registerRemoteSessionCallback(RemoteSessionCallbackPort.wrap(rvc));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void unregisterRemoteSessionCallback(IRemoteSessionCallback rvc)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.unregisterRemoteSessionCallback(RemoteSessionCallbackPort.wrap(rvc));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public boolean isGlobalPriorityActive() throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return mCore.isGlobalPriorityActive();
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void addOnMediaKeyEventDispatchedListener(IOnMediaKeyEventDispatchedListener listener)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.addOnMediaKeyEventDispatchedListener(
                    MediaKeyEventDispatchedListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void removeOnMediaKeyEventDispatchedListener(
            IOnMediaKeyEventDispatchedListener listener) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.removeOnMediaKeyEventDispatchedListener(
                    MediaKeyEventDispatchedListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void addOnMediaKeyEventSessionChangedListener(
            IOnMediaKeyEventSessionChangedListener listener, String packageName)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.addOnMediaKeyEventSessionChangedListener(
                    MediaKeyEventSessionChangedListenerPort.wrap(listener), packageName);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void removeOnMediaKeyEventSessionChangedListener(
            IOnMediaKeyEventSessionChangedListener listener) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.removeOnMediaKeyEventSessionChangedListener(
                    MediaKeyEventSessionChangedListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void setOnVolumeKeyLongPressListener(IOnVolumeKeyLongPressListener listener)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.setOnVolumeKeyLongPressListener(VolumeKeyLongPressListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void setOnMediaKeyListener(IOnMediaKeyListener listener) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.setOnMediaKeyListener(MediaKeyListenerPort.wrap(listener));
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public boolean isTrusted(String controllerPackageName, int controllerPid, int controllerUid)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return mCore.isTrusted(controllerPackageName, controllerPid, controllerUid);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void setCustomMediaKeyDispatcher(String name) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.setCustomMediaKeyDispatcher(name);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void setCustomMediaSessionPolicyProvider(String name) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.setCustomMediaSessionPolicyProvider(name);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public boolean hasCustomMediaKeyDispatcher(String componentName) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return mCore.hasCustomMediaKeyDispatcher(componentName);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public boolean hasCustomMediaSessionPolicyProvider(String componentName)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            return mCore.hasCustomMediaSessionPolicyProvider(componentName);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public int getSessionPolicies(MediaSession.Token token) throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            // AOSP dereferences the token (getUid) without a null check, as here.
            return mCore.getSessionPolicies(token, token.getUid());
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void setSessionPolicies(MediaSession.Token token, int policies)
            throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.setSessionPolicies(token, token.getUid(), policies);
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    @Override
    public void expireTempEngagedSessions() throws RemoteException {
        final long ident = Binder.clearCallingIdentity();
        try {
            mCore.expireTempEngagedSessions();
        } finally {
            Binder.restoreCallingIdentity(ident);
        }
    }

    private static List<MediaSession.Token> toTokens(List<Object> tokens) {
        List<MediaSession.Token> out = new ArrayList<>(tokens.size());
        for (Object t : tokens) {
            out.add((MediaSession.Token) t);
        }
        return out;
    }

    // ==================================================================
    // Platform side
    // ==================================================================

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    private static Context requireContext() {
        Context ctx = context();
        if (ctx == null) {
            throw new IllegalStateException("media_session: no application or system context");
        }
        return ctx;
    }

    private static final AudioAttributes DEFAULT_ATTRIBUTES =
            new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build();

    private final class AndroidHost implements MediaSessionCore.Host {
        private final Set<String> mNoEquivLogged = Collections.synchronizedSet(new HashSet<>());
        private final Object mWakeLockLock = new Object();
        private PowerManager.WakeLock mWakeLock;
        private boolean mWakeLockResolved;
        private volatile boolean mSetupLogged;

        // ---- identity -------------------------------------------------

        @Override public int callingUid() { return Binder.getCallingUid(); }
        @Override public int callingPid() { return Binder.getCallingPid(); }
        @Override public int myPid() { return Process.myPid(); }

        /** Single-user device: the foreground user is this process's user (D4). */
        @Override
        public int currentUserId() {
            return UserHandle.myUserId();
        }

        /** The users this process can know of: its own, a full user (D4). */
        @Override
        public Map<Integer, Integer> userToFullUser() {
            int me = UserHandle.myUserId();
            return Collections.singletonMap(me, me);
        }

        @Override
        public int packageUid(String packageName, int userId) {
            if (packageName == null) {
                return -1;
            }
            try {
                return requireContext().getPackageManager()
                        .getPackageUidAsUser(packageName, userId);
            } catch (PackageManager.NameNotFoundException e) {
                return -1;
            }
        }

        @Override
        public String[] packagesForUid(int uid) {
            return requireContext().getPackageManager().getPackagesForUid(uid);
        }

        /**
         * filterAppAccess, negated.  This system's PackageManager has no
         * Android package-visibility model; "visible" is "resolves" (D3 of
         * the deviceidle design, same rule).
         */
        @Override
        public boolean packageVisibleToCaller(String packageName) {
            return packageUid(packageName, UserHandle.myUserId()) >= 0;
        }

        @Override
        public boolean checkPermission(String permission, int pid, int uid) {
            return requireContext().checkPermission(permission, pid, uid)
                    == PackageManager.PERMISSION_GRANTED;
        }

        /**
         * NotificationManager.hasEnabledNotificationListener is system-only
         * (INotificationManager rejects app callers).  What an app process can
         * ask is whether one of ITS OWN listener services has access
         * (isNotificationListenerAccessGranted); NotificationManagerAdapter
         * grants no listener access on this device, so the answer for any
         * package is false (D8).
         */
        @Override
        public boolean hasEnabledNotificationListener(String packageName, int userId) {
            Context ctx = requireContext();
            if (!packageName.equals(ctx.getPackageName())) {
                noEquivOnce("nlForeign", "enabled notification listener of another package ("
                        + packageName + ") is not queryable from an app process; no listener "
                        + "access is grantable on this device, so: none");
                return false;
            }
            Intent intent = new Intent(NotificationListenerService.SERVICE_INTERFACE)
                    .setPackage(packageName);
            List<ResolveInfo> services = ctx.getPackageManager().queryIntentServices(intent, 0);
            NotificationManager nm = ctx.getSystemService(NotificationManager.class);
            if (services == null || nm == null) {
                return false;
            }
            for (ResolveInfo ri : services) {
                if (ri.serviceInfo == null) continue;
                ComponentName cn = new ComponentName(ri.serviceInfo.packageName,
                        ri.serviceInfo.name);
                if (nm.isNotificationListenerAccessGranted(cn)) {
                    return true;
                }
            }
            return false;
        }

        /**
         * Settings.Secure.user_setup_complete through the settings bridge.  OH
         * keeps it in settingsdata's user-secure table, which the bridge does
         * not read; unset reads as AOSP's default 0, "setup in progress",
         * and AOSP then does not dispatch media keys (D13).
         */
        @Override
        public boolean isUserSetupComplete() {
            Context ctx = requireContext();
            String v = Settings.Secure.getString(ctx.getContentResolver(),
                    Settings.Secure.USER_SETUP_COMPLETE);
            if (v == null && !mSetupLogged) {
                mSetupLogged = true;
                AdapterLog.deferred(TAG, "Settings.Secure.user_setup_complete is unset in the "
                        + "settings bridge (OH keeps it in the settingsdata user-secure table); "
                        + "AOSP default 0 = setup in progress: media keys are not dispatched");
            }
            return Settings.Secure.getInt(ctx.getContentResolver(),
                    Settings.Secure.USER_SETUP_COMPLETE, 0) != 0;
        }

        @Override
        public boolean hasFeatureLeanback() {
            Context ctx = context();
            return ctx != null
                    && ctx.getPackageManager().hasSystemFeature(PackageManager.FEATURE_LEANBACK);
        }

        @Override
        public boolean hasFeatureDesktop() {
            Context ctx = context();
            return ctx != null
                    && ctx.getPackageManager().hasSystemFeature(PackageManager.FEATURE_PC);
        }

        @Override
        public int targetSdkVersion() {
            return requireContext().getApplicationInfo().targetSdkVersion;
        }

        @Override
        public SecurityException systemOnly(String method, String aospMessage) {
            AdapterLog.systemOnly(TAG, method);
            return new SecurityException(aospMessage);
        }

        // ---- scheduling -----------------------------------------------

        @Override public void post(Runnable r) { mHandler.post(r); }
        @Override public void postDelayed(Runnable r, long delayMs) { mHandler.postDelayed(r, delayMs); }
        @Override public void removeCallbacks(Runnable r) { mHandler.removeCallbacks(r); }
        @Override public long elapsedRealtime() { return SystemClock.elapsedRealtime(); }

        // ---- binders --------------------------------------------------

        @Override
        public SessionBinders createBinders(SessionRecordCore.RecordRef ref,
                String controllerPackageName, int ownerUid) {
            ControllerStub controller = new ControllerStub(ref, controllerPackageName);
            MediaSession.Token token = new MediaSession.Token(ownerUid, controller);
            SessionStub session = new SessionStub(ref);
            return new SessionBinders(session, controller, token);
        }

        @Override
        public Object newResultReceiver(IntConsumer onResult) {
            return new ResultReceiver(mHandler) {
                @Override
                protected void onReceiveResult(int resultCode, Bundle resultData) {
                    onResult.accept(resultCode);
                }
            };
        }

        // ---- payloads -------------------------------------------------

        @Override
        public Object copyBundle(Object bundle) {
            return bundle == null ? null : new Bundle((Bundle) bundle);
        }

        @Override public int playbackStateCode(Object s) { return ((PlaybackState) s).getState(); }
        @Override public boolean playbackStateIsActive(Object s) { return ((PlaybackState) s).isActive(); }
        @Override public long playbackStatePosition(Object s) { return ((PlaybackState) s).getPosition(); }
        @Override public float playbackStateSpeed(Object s) { return ((PlaybackState) s).getPlaybackSpeed(); }

        @Override
        public long playbackStateLastPositionUpdateTime(Object s) {
            return ((PlaybackState) s).getLastPositionUpdateTime();
        }

        @Override
        public Object playbackStateWithPosition(Object s, long position, long updateTime) {
            PlaybackState state = (PlaybackState) s;
            return new PlaybackState.Builder(state)
                    .setState(state.getState(), position, state.getPlaybackSpeed(), updateTime)
                    .build();
        }

        @Override public Object defaultAudioAttributes() { return DEFAULT_ATTRIBUTES; }

        @Override
        public int volumeControlStream(Object audioAttributes) {
            return ((AudioAttributes) audioAttributes).getVolumeControlStream();
        }

        // ---- audio ----------------------------------------------------

        /** AudioSystem.isStreamActive(stream, 0), bridged to OH (AudioServiceAdapter). */
        @Override
        public boolean isStreamActive(int stream) {
            return AudioServiceAdapter.isStreamActiveNow(stream);
        }

        private AudioManager audioManager() {
            AudioManager am = requireContext().getSystemService(AudioManager.class);
            if (am == null) {
                throw new IllegalStateException("media_session: no AudioManager");
            }
            return am;
        }

        @Override public int streamMaxVolume(int stream) { return audioManager().getStreamMaxVolume(stream); }
        @Override public int streamVolume(int stream) { return audioManager().getStreamVolume(stream); }

        /**
         * AOSP: AudioManager.adjustSuggestedStreamVolumeForUid, a system-uid
         * call.  Here IAudioService.adjustSuggestedStreamVolume is called with
         * this process's identity (D6) -- directly, not through
         * AudioManager.adjustSuggestedStreamVolume, which without auto
         * hardening routes back into MediaSessionManager.dispatchAdjustVolume.
         */
        @Override
        public void adjustSuggestedStreamVolume(int suggestedStream, int direction, int flags) {
            IAudioService audio = IAudioService.Stub.asInterface(
                    ServiceManager.getService(Context.AUDIO_SERVICE));
            if (audio == null) {
                throw new IllegalStateException("media_session: no \"audio\" service");
            }
            try {
                audio.adjustSuggestedStreamVolume(direction, suggestedStream, flags);
            } catch (RemoteException e) {
                throw e.rethrowFromSystemServer();
            }
        }

        /** AOSP: adjustStreamVolumeForUid (system uid); here AudioManager, own identity (D6). */
        @Override
        public void adjustStreamVolume(int stream, int direction, int flags) {
            audioManager().adjustStreamVolume(stream, direction, flags);
        }

        /** AOSP: setStreamVolumeForUid (system uid); here AudioManager, own identity (D6). */
        @Override
        public void setStreamVolume(int stream, int index, int flags) {
            audioManager().setStreamVolume(stream, index, flags);
        }

        // ---- media button receivers -----------------------------------

        @Override
        public int pendingIntentComponentType(Object pendingIntent) {
            PendingIntent pi = (PendingIntent) pendingIntent;
            if (pi.isBroadcast()) {
                return SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_BROADCAST;
            } else if (pi.isActivity()) {
                return SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_ACTIVITY;
            } else if (pi.isForegroundService() || pi.isService()) {
                return SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_SERVICE;
            }
            return SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_INVALID;
        }

        /**
         * AOSP resolves the PendingIntent's target with queryIntentComponents,
         * which needs GET_INTENT_SENDER_INTENT (signature); an app process
         * cannot (ActivityManagerAdapter refuses it).  Null: AOSP's
         * "unresolvable" branch -- the holder keeps the PendingIntent, which
         * send() uses anyway, and the session's package (D5).
         */
        @Override
        public Object resolvePendingIntentComponent(Object pendingIntent, int componentType) {
            noEquivOnce("piResolve", "PendingIntent.queryIntentComponents needs "
                    + "GET_INTENT_SENDER_INTENT; media button receiver keeps the PendingIntent "
                    + "and the session package");
            return null;
        }

        @Override
        public String componentPackage(Object componentName) {
            return ((ComponentName) componentName).getPackageName();
        }

        @Override
        public int componentNameLength(Object componentName) {
            ComponentName cn = (ComponentName) componentName;
            return cn.getPackageName().length() + cn.getClassName().length() + 1;
        }

        /** componentNameExists: resolves as an ACTION_MEDIA_BUTTON receiver (own user). */
        @Override
        public boolean isBroadcastReceiverComponent(Object componentName, int userId) {
            Intent mediaButtonIntent = new Intent(Intent.ACTION_MEDIA_BUTTON);
            mediaButtonIntent.addFlags(Intent.FLAG_RECEIVER_FOREGROUND);
            mediaButtonIntent.setComponent((ComponentName) componentName);
            List<ResolveInfo> resolveInfos = requireContext().getPackageManager()
                    .queryBroadcastReceivers(mediaButtonIntent, PackageManager.ResolveInfoFlags.of(0));
            return resolveInfos != null && !resolveInfos.isEmpty();
        }

        private Intent mediaButtonIntent(Key key, String reportedPackageName) {
            Intent mediaButtonIntent = new Intent(Intent.ACTION_MEDIA_BUTTON);
            mediaButtonIntent.addFlags(Intent.FLAG_RECEIVER_FOREGROUND);
            mediaButtonIntent.putExtra(Intent.EXTRA_KEY_EVENT, MediaSessionAidlPorts.unwrap(key));
            mediaButtonIntent.putExtra(Intent.EXTRA_PACKAGE_NAME, reportedPackageName);
            return mediaButtonIntent;
        }

        @Override
        public boolean sendMediaButtonToPendingIntent(Object pendingIntent, Key key,
                String reportedPackageName, int resultCode, IntConsumer finished) {
            PendingIntent pi = (PendingIntent) pendingIntent;
            PendingIntent.OnFinished onFinished = finished == null ? null
                    : (p, intent, code, data, extras) -> finished.accept(code);
            try {
                pi.send(requireContext(), resultCode, mediaButtonIntent(key, reportedPackageName),
                        onFinished, mHandler);
            } catch (PendingIntent.CanceledException e) {
                AdapterLog.w(SessionRecordCore.ButtonReceiverHolder.TAG,
                        "Error sending key event to media button receiver " + pi, e);
                return false;
            }
            return true;
        }

        /**
         * AOSP sends as the session's user (startActivityAsUser /
         * sendBroadcastAsUser / startForegroundService in a user context); the
         * session's user is this process's user, so the plain calls are the
         * same target without INTERACT_ACROSS_USERS (D4).
         */
        @Override
        public boolean sendMediaButtonToComponent(Object componentName, int componentType,
                int userId, Key key, String reportedPackageName) {
            Context ctx = requireContext();
            Intent intent = mediaButtonIntent(key, reportedPackageName);
            intent.setComponent((ComponentName) componentName);
            try {
                switch (componentType) {
                    case SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_ACTIVITY:
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        ctx.startActivity(intent);
                        break;
                    case SessionRecordCore.ButtonReceiverHolder.COMPONENT_TYPE_SERVICE:
                        ctx.startForegroundService(intent);
                        break;
                    default:
                        ctx.sendBroadcast(intent);
                }
            } catch (Exception e) {
                AdapterLog.w(SessionRecordCore.ButtonReceiverHolder.TAG,
                        "Error sending media button to the restored intent " + componentName
                                + ", type=" + componentType, e);
                return false;
            }
            return true;
        }

        // ---- key side effects -----------------------------------------

        /**
         * The service's PARTIAL "handleMediaEvent" wake lock.  system_server
         * always may hold it; an app only with WAKE_LOCK.  Without it there is
         * no lock -- the process is running the dispatch anyway (D14).
         */
        private PowerManager.WakeLock wakeLock() {
            synchronized (mWakeLockLock) {
                if (!mWakeLockResolved) {
                    mWakeLockResolved = true;
                    Context ctx = requireContext();
                    if (ctx.checkSelfPermission(android.Manifest.permission.WAKE_LOCK)
                            == PackageManager.PERMISSION_GRANTED) {
                        PowerManager pm = ctx.getSystemService(PowerManager.class);
                        if (pm != null) {
                            mWakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                                    "handleMediaEvent");
                        }
                    }
                    if (mWakeLock == null) {
                        noEquivOnce("wakelock", "media key wake lock: this app holds no "
                                + "WAKE_LOCK (AOSP holds it as system_server); dispatching "
                                + "without one");
                    }
                }
                return mWakeLock;
            }
        }

        @Override
        public void acquireWakeLock() {
            PowerManager.WakeLock wl = wakeLock();
            if (wl != null) {
                wl.acquire();
            }
        }

        @Override
        public void releaseWakeLock() {
            PowerManager.WakeLock wl = wakeLock();
            if (wl != null && wl.isHeld()) {
                wl.release();
            }
        }

        /**
         * startVoiceInput: ACTION_WEB_SEARCH when unlocked and the screen is
         * on, else ACTION_VOICE_SEARCH_HANDS_FREE.  AOSP starts it as
         * USER_CURRENT; that is this process's user (D4).
         */
        @Override
        public void startVoiceInput(boolean needWakeLock) {
            Context ctx = requireContext();
            PowerManager pm = ctx.getSystemService(PowerManager.class);
            KeyguardManager km = ctx.getSystemService(KeyguardManager.class);
            boolean isLocked = km != null && km.isKeyguardLocked();
            Intent voiceIntent;
            if (!isLocked && pm != null && pm.isScreenOn()) {
                voiceIntent = new Intent(RecognizerIntent.ACTION_WEB_SEARCH);
                AdapterLog.i(TAG, "voice-based interactions: about to use ACTION_WEB_SEARCH");
            } else {
                voiceIntent = new Intent(RecognizerIntent.ACTION_VOICE_SEARCH_HANDS_FREE);
                voiceIntent.putExtra(RecognizerIntent.EXTRA_SECURE,
                        isLocked && km.isKeyguardSecure());
                AdapterLog.i(TAG, "voice-based interactions: about to use "
                        + "ACTION_VOICE_SEARCH_HANDS_FREE");
            }
            if (needWakeLock) {
                acquireWakeLock();
            }
            try {
                voiceIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS);
                ctx.startActivity(voiceIntent);
            } catch (ActivityNotFoundException e) {
                AdapterLog.w(TAG, "No activity for search: " + e);
            } finally {
                if (needWakeLock) {
                    releaseWakeLock();
                }
            }
        }

        // ---- logging --------------------------------------------------

        @Override
        public void log(int level, String tag, String msg) {
            switch (level) {
                case MediaSessionCore.DEBUG: AdapterLog.d(TAG, tag + ": " + msg); break;
                case MediaSessionCore.INFO: AdapterLog.i(TAG, tag + ": " + msg); break;
                case MediaSessionCore.WARN: AdapterLog.w(TAG, tag + ": " + msg); break;
                default: AdapterLog.e(TAG, tag + ": " + msg); break;
            }
        }

        @Override
        public void logError(String tag, String msg, Throwable t) {
            AdapterLog.e(TAG, tag + ": " + msg, t);
        }

        @Override
        public void noEquivOnce(String key, String msg) {
            if (mNoEquivLogged.add(key)) {
                AdapterLog.noEquiv(TAG, msg);
            }
        }
    }
}
