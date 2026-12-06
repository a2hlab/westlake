/*
 * MediaSessionPorts.java
 *
 * Platform-free views of everything the media session core talks to: the AIDL
 * callbacks it calls (ISessionCallback, ISessionControllerCallback, the
 * listener interfaces), the KeyEvent it inspects, and the Android constants
 * its AOSP logic branches on.  The core (MediaSessionCore, SessionRecordCore,
 * SessionPriorityStack, PlayerStateMonitor) uses only these types, so it
 * compiles and runs on a host JDK (tool/tests/host_media_session_test.py).
 * MediaSessionServiceAdapter implements every port over the real AIDL types,
 * and verifies at construction that each constant below equals the framework
 * constant it mirrors (MediaSessionServiceAdapter.verifyConstants).
 *
 * Android payloads the core only stores and forwards (Bundle, MediaMetadata,
 * PlaybackState, PendingIntent, Uri, Rating, ResultReceiver, AudioAttributes,
 * MediaSession.Token) travel as Object; whatever the core must read out of
 * them goes through MediaSessionCore.Host.
 *
 * Design: doc/design/sub-service/media_session_adapter_design_v3.html
 */
package adapter.media;

import java.util.List;

final class MediaSessionPorts {
    private MediaSessionPorts() {}

    // ------------------------------------------------------------------
    // Remote end points
    // ------------------------------------------------------------------

    /** android.os.RemoteException (DeadObjectException included) of the call it wraps. */
    static final class RemoteFailure extends Exception {
        private static final long serialVersionUID = 1L;

        RemoteFailure(String message, Throwable cause) {
            super(message, cause);
        }
    }

    /** The IBinder behind an AIDL callback: identity and death link. */
    interface Remote {
        /** asBinder(); AOSP keys and compares callbacks by it. */
        Object binder();

        /** IBinder.linkToDeath.  RemoteFailure when the binder is already dead. */
        void linkToDeath(Runnable onDeath) throws RemoteFailure;

        /**
         * IBinder.unlinkToDeath.  False where the platform reports the
         * recipient was not linked (NoSuchElementException on a BinderProxy).
         */
        boolean unlinkToDeath(Runnable onDeath);
    }

    /** android.view.KeyEvent, as far as the dispatch logic reads it. */
    interface Key {
        int keyCode();
        int action();
        int repeatCount();
        int flags();
        long downTime();
        boolean isCanceled();
        /** KeyEvent.changeAction(this, action). */
        Key withAction(int action);
        String describe();
    }

    /** ISessionCallback (oneway).  Key is turned into the media button Intent by the port. */
    interface SessionCallback extends Remote {
        void onCommand(String pkg, int pid, int uid, String command, Object args, Object cb)
                throws RemoteFailure;
        void onMediaButton(String pkg, int pid, int uid, Key key, int sequenceNumber, Object cb)
                throws RemoteFailure;
        void onMediaButtonFromController(String pkg, int pid, int uid, Key key)
                throws RemoteFailure;
        void onPrepare(String pkg, int pid, int uid) throws RemoteFailure;
        void onPrepareFromMediaId(String pkg, int pid, int uid, String mediaId, Object extras)
                throws RemoteFailure;
        void onPrepareFromSearch(String pkg, int pid, int uid, String query, Object extras)
                throws RemoteFailure;
        void onPrepareFromUri(String pkg, int pid, int uid, Object uri, Object extras)
                throws RemoteFailure;
        void onPlay(String pkg, int pid, int uid) throws RemoteFailure;
        void onPlayFromMediaId(String pkg, int pid, int uid, String mediaId, Object extras)
                throws RemoteFailure;
        void onPlayFromSearch(String pkg, int pid, int uid, String query, Object extras)
                throws RemoteFailure;
        void onPlayFromUri(String pkg, int pid, int uid, Object uri, Object extras)
                throws RemoteFailure;
        void onSkipToTrack(String pkg, int pid, int uid, long id) throws RemoteFailure;
        void onPause(String pkg, int pid, int uid) throws RemoteFailure;
        void onStop(String pkg, int pid, int uid) throws RemoteFailure;
        void onNext(String pkg, int pid, int uid) throws RemoteFailure;
        void onPrevious(String pkg, int pid, int uid) throws RemoteFailure;
        void onFastForward(String pkg, int pid, int uid) throws RemoteFailure;
        void onRewind(String pkg, int pid, int uid) throws RemoteFailure;
        void onSeekTo(String pkg, int pid, int uid, long pos) throws RemoteFailure;
        void onRate(String pkg, int pid, int uid, Object rating) throws RemoteFailure;
        void onSetPlaybackSpeed(String pkg, int pid, int uid, float speed) throws RemoteFailure;
        void onCustomAction(String pkg, int pid, int uid, String action, Object args)
                throws RemoteFailure;
        void onAdjustVolume(String pkg, int pid, int uid, int direction) throws RemoteFailure;
        void onSetVolumeTo(String pkg, int pid, int uid, int value) throws RemoteFailure;
    }

    /** ISessionControllerCallback (oneway). */
    interface ControllerCallback extends Remote {
        void onEvent(String event, Object extras) throws RemoteFailure;
        void onSessionDestroyed() throws RemoteFailure;
        void onPlaybackStateChanged(Object state) throws RemoteFailure;
        void onMetadataChanged(Object metadata) throws RemoteFailure;
        /** null clears the queue; the port wraps a list in ParceledListSlice. */
        void onQueueChanged(List<?> queue) throws RemoteFailure;
        void onQueueTitleChanged(CharSequence title) throws RemoteFailure;
        void onExtrasChanged(Object extras) throws RemoteFailure;
        void onVolumeInfoChanged(VolumeInfo info) throws RemoteFailure;
    }

    /** IActiveSessionsListener (oneway); tokens are MediaSession.Token. */
    interface ActiveSessionsListener extends Remote {
        void onActiveSessionsChanged(List<Object> tokens) throws RemoteFailure;
    }

    /**
     * ISession2TokensListener (oneway).  Only registered and removed: no
     * MediaSession2 record exists in an app process (design doc D9), so AOSP's
     * pushSession2Changed has nothing to push and its callback is not ported
     * (which also keeps the media-APEX type Session2Token out of this code).
     */
    interface Session2TokensListener extends Remote {
    }

    /** IRemoteSessionCallback (oneway). */
    interface RemoteSessionCallback extends Remote {
        void onVolumeChanged(Object token, int flags) throws RemoteFailure;
        void onSessionChanged(Object token) throws RemoteFailure;
    }

    /** IOnMediaKeyEventDispatchedListener (oneway). */
    interface MediaKeyEventDispatchedListener extends Remote {
        void onMediaKeyEventDispatched(Key key, String pkg, Object token) throws RemoteFailure;
    }

    /** IOnMediaKeyEventSessionChangedListener (oneway). */
    interface MediaKeyEventSessionChangedListener extends Remote {
        void onMediaKeyEventSessionChanged(String pkg, Object token) throws RemoteFailure;
    }

    /** IOnMediaKeyListener (oneway); resultReceiver is an android.os.ResultReceiver. */
    interface MediaKeyListener extends Remote {
        void onMediaKey(Key key, Object resultReceiver) throws RemoteFailure;
    }

    /** IOnVolumeKeyLongPressListener (oneway). */
    interface VolumeKeyLongPressListener extends Remote {
        void onVolumeKeyLongPress(Key key) throws RemoteFailure;
    }

    // ------------------------------------------------------------------
    // Values
    // ------------------------------------------------------------------

    /** MediaController.PlaybackInfo fields; the adapter builds the Parcelable. */
    static final class VolumeInfo {
        final int playbackType;
        final int volumeControl;
        final int maxVolume;
        final int currentVolume;
        /** AudioAttributes; null means "new AudioAttributes.Builder().build()". */
        final Object audioAttrs;
        final String volumeControlId;

        VolumeInfo(int playbackType, int volumeControl, int maxVolume, int currentVolume,
                Object audioAttrs, String volumeControlId) {
            this.playbackType = playbackType;
            this.volumeControl = volumeControl;
            this.maxVolume = maxVolume;
            this.currentVolume = currentVolume;
            this.audioAttrs = audioAttrs;
            this.volumeControlId = volumeControlId;
        }

        @Override
        public String toString() {
            return "VolumeInfo{type=" + playbackType + ", control=" + volumeControl
                    + ", max=" + maxVolume + ", current=" + currentVolume
                    + ", controlId=" + volumeControlId + "}";
        }
    }

    /** The AudioPlaybackConfiguration fields AudioPlayerStateMonitor reads. */
    static final class PlayerConfig {
        final int playerInterfaceId;
        final int clientUid;
        final boolean active;
        final int usage;
        final int playerType;

        PlayerConfig(int playerInterfaceId, int clientUid, boolean active, int usage,
                int playerType) {
            this.playerInterfaceId = playerInterfaceId;
            this.clientUid = clientUid;
            this.active = active;
            this.usage = usage;
            this.playerType = playerType;
        }

        @Override
        public String toString() {
            return "PlayerConfig{piid=" + playerInterfaceId + ", uid=" + clientUid
                    + ", active=" + active + ", usage=" + usage + ", type=" + playerType + "}";
        }
    }

    /** The binders a session record exposes; built by Host.createBinders. */
    static final class SessionBinders {
        /** ISession handed back by createSession. */
        final Object session;
        /** ISessionController, separate from the ISession (MediaSession.<init> needs it). */
        final Object controller;
        /** MediaSession.Token(ownerUid, controller). */
        final Object token;

        SessionBinders(Object session, Object controller, Object token) {
            this.session = session;
            this.controller = controller;
            this.token = token;
        }
    }

    // ------------------------------------------------------------------
    // Android constants the AOSP logic branches on.  Each one is checked
    // against the framework value by MediaSessionServiceAdapter.verifyConstants.
    // ------------------------------------------------------------------

    static final class C {
        private C() {}

        // android.media.session.PlaybackState
        static final int STATE_NONE = 0;
        static final int STATE_STOPPED = 1;
        static final int STATE_PAUSED = 2;
        static final int STATE_PLAYING = 3;
        static final int STATE_FAST_FORWARDING = 4;
        static final int STATE_REWINDING = 5;
        static final int STATE_BUFFERING = 6;
        static final int STATE_CONNECTING = 8;
        static final int STATE_SKIPPING_TO_PREVIOUS = 9;
        static final int STATE_SKIPPING_TO_NEXT = 10;

        // MediaController.PlaybackInfo / android.media.VolumeProvider
        static final int PLAYBACK_TYPE_LOCAL = 1;
        static final int PLAYBACK_TYPE_REMOTE = 2;
        static final int VOLUME_CONTROL_FIXED = 0;
        static final int VOLUME_CONTROL_RELATIVE = 1;
        static final int VOLUME_CONTROL_ABSOLUTE = 2;

        // android.media.AudioManager
        static final int ADJUST_RAISE = 1;
        static final int ADJUST_LOWER = -1;
        static final int ADJUST_SAME = 0;
        static final int ADJUST_MUTE = -100;
        static final int ADJUST_UNMUTE = 100;
        static final int ADJUST_TOGGLE_MUTE = 101;
        static final int FLAG_SHOW_UI = 1 << 0;
        static final int FLAG_PLAY_SOUND = 1 << 2;
        static final int FLAG_VIBRATE = 1 << 4;
        static final int FLAG_FROM_KEY = 1 << 12;
        static final int USE_DEFAULT_STREAM_TYPE = Integer.MIN_VALUE;
        static final int STREAM_VOICE_CALL = 0;
        static final int STREAM_MUSIC = 3;
        static final int STREAM_NOTIFICATION = 5;

        // android.media.session.MediaSession / MediaSessionManager
        static final int FLAG_EXCLUSIVE_GLOBAL_PRIORITY = 1 << 16;
        static final int RESULT_MEDIA_KEY_HANDLED = 1;

        // android.media.AudioPlaybackConfiguration
        static final int PLAYER_TYPE_JAM_SOUNDPOOL = 3;

        // android.media.Rating
        static final int RATING_NONE = 0;

        // android.view.KeyEvent
        static final int ACTION_DOWN = 0;
        static final int ACTION_UP = 1;
        static final int FLAG_LONG_PRESS = 0x80;
        static final int KEYCODE_HEADSETHOOK = 79;
        static final int KEYCODE_MEDIA_PLAY_PAUSE = 85;
        static final int KEYCODE_MEDIA_STOP = 86;
        static final int KEYCODE_MEDIA_NEXT = 87;
        static final int KEYCODE_MEDIA_PREVIOUS = 88;
        static final int KEYCODE_MEDIA_REWIND = 89;
        static final int KEYCODE_MEDIA_FAST_FORWARD = 90;
        static final int KEYCODE_MEDIA_PLAY = 126;
        static final int KEYCODE_MEDIA_PAUSE = 127;
        static final int KEYCODE_MEDIA_RECORD = 130;
        static final int KEYCODE_VOLUME_UP = 24;
        static final int KEYCODE_VOLUME_DOWN = 25;
        static final int KEYCODE_VOLUME_MUTE = 164;

        // android.os.Process / android.os.UserHandle
        static final int ROOT_UID = 0;
        static final int SYSTEM_UID = 1000;
        static final int SHELL_UID = 2000;
        static final int PER_USER_RANGE = 100000;
        static final int USER_ALL = -1;
        static final int USER_CURRENT = -2;

        // android.os.Build.VERSION_CODES used by the record's compat changes
        static final int UPSIDE_DOWN_CAKE = 34;
        static final int VANILLA_ICE_CREAM = 35;

        // android.Manifest.permission
        static final String INTERACT_ACROSS_USERS_FULL =
                "android.permission.INTERACT_ACROSS_USERS_FULL";
        static final String MEDIA_CONTENT_CONTROL = "android.permission.MEDIA_CONTENT_CONTROL";
        static final String STATUS_BAR_SERVICE = "android.permission.STATUS_BAR_SERVICE";
        static final String OVERRIDE_MEDIA_SESSION_OWNER =
                "android.permission.OVERRIDE_MEDIA_SESSION_OWNER";
        static final String MODIFY_PHONE_STATE = "android.permission.MODIFY_PHONE_STATE";
        static final String SET_MEDIA_KEY_LISTENER = "android.permission.SET_MEDIA_KEY_LISTENER";
        static final String SET_VOLUME_KEY_LONG_PRESS_LISTENER =
                "android.permission.SET_VOLUME_KEY_LONG_PRESS_LISTENER";

        /** KeyEvent.isMediaSessionKey. */
        static boolean isMediaSessionKey(int keyCode) {
            switch (keyCode) {
                case KEYCODE_MEDIA_PLAY:
                case KEYCODE_MEDIA_PAUSE:
                case KEYCODE_MEDIA_PLAY_PAUSE:
                case KEYCODE_HEADSETHOOK:
                case KEYCODE_MEDIA_STOP:
                case KEYCODE_MEDIA_NEXT:
                case KEYCODE_MEDIA_PREVIOUS:
                case KEYCODE_MEDIA_REWIND:
                case KEYCODE_MEDIA_RECORD:
                case KEYCODE_MEDIA_FAST_FORWARD:
                    return true;
                default:
                    return false;
            }
        }

        /** UserHandle.getUserId. */
        static int userIdOf(int uid) {
            return uid / PER_USER_RANGE;
        }

        /** UserHandle.getAppId. */
        static int appIdOf(int uid) {
            return uid % PER_USER_RANGE;
        }
    }
}
