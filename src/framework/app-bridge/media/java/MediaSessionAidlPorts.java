/*
 * MediaSessionAidlPorts.java
 *
 * The MediaSessionPorts interfaces over the real AIDL types: each wraps one
 * callback binder (ISessionCallback, ISessionControllerCallback, the listener
 * interfaces) and KeyEvent.
 *
 * Every wrapped interface is oneway in AOSP.  The session service normally
 * calls them across processes, where Binder delivers a RemoteException
 * (dead peer) to the caller and logs-and-drops any exception the callee
 * throws.  In the app process the callee is usually a local Stub called
 * directly, so the wrapper reproduces that contract: RemoteException ->
 * RemoteFailure (the core handles it exactly where AOSP handles
 * RemoteException), and a RuntimeException from the callee is logged with
 * its stack and not propagated, as Binder does for a oneway transaction.
 *
 * Death: linkToDeath / unlinkToDeath go to the callback's IBinder.  For a
 * local Binder they are no-ops (it cannot die before this process); for a
 * BinderProxy they are real.  The cleanup paths behind them are the core's
 * and are exercised by the host test with fakes.
 */
package adapter.media;

import adapter.core.AdapterLog;
import adapter.media.MediaSessionPorts.ActiveSessionsListener;
import adapter.media.MediaSessionPorts.ControllerCallback;
import adapter.media.MediaSessionPorts.Key;
import adapter.media.MediaSessionPorts.MediaKeyEventDispatchedListener;
import adapter.media.MediaSessionPorts.MediaKeyEventSessionChangedListener;
import adapter.media.MediaSessionPorts.MediaKeyListener;
import adapter.media.MediaSessionPorts.Remote;
import adapter.media.MediaSessionPorts.RemoteFailure;
import adapter.media.MediaSessionPorts.RemoteSessionCallback;
import adapter.media.MediaSessionPorts.Session2TokensListener;
import adapter.media.MediaSessionPorts.SessionCallback;
import adapter.media.MediaSessionPorts.VolumeInfo;
import adapter.media.MediaSessionPorts.VolumeKeyLongPressListener;

import android.content.Intent;
import android.content.pm.ParceledListSlice;
import android.media.AudioAttributes;
import android.media.IRemoteSessionCallback;
import android.media.MediaMetadata;
import android.media.Rating;
import android.media.session.IActiveSessionsListener;
import android.media.session.IOnMediaKeyEventDispatchedListener;
import android.media.session.IOnMediaKeyEventSessionChangedListener;
import android.media.session.IOnMediaKeyListener;
import android.media.session.IOnVolumeKeyLongPressListener;
import android.media.session.ISession2TokensListener;
import android.media.session.ISessionCallback;
import android.media.session.ISessionControllerCallback;
import android.media.session.MediaController;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.ResultReceiver;
import android.view.KeyEvent;

import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;

final class MediaSessionAidlPorts {
    private MediaSessionAidlPorts() {}

    private static final String TAG = MediaSessionServiceAdapter.TAG;

    // ------------------------------------------------------------------
    // KeyEvent
    // ------------------------------------------------------------------

    static final class AndroidKey implements Key {
        final KeyEvent event;

        AndroidKey(KeyEvent event) {
            this.event = event;
        }

        static AndroidKey wrap(KeyEvent event) {
            return event == null ? null : new AndroidKey(event);
        }

        @Override public int keyCode() { return event.getKeyCode(); }
        @Override public int action() { return event.getAction(); }
        @Override public int repeatCount() { return event.getRepeatCount(); }
        @Override public int flags() { return event.getFlags(); }
        @Override public long downTime() { return event.getDownTime(); }
        @Override public boolean isCanceled() { return event.isCanceled(); }

        @Override
        public Key withAction(int action) {
            return new AndroidKey(KeyEvent.changeAction(event, action));
        }

        @Override
        public String describe() {
            return String.valueOf(event);
        }
    }

    static KeyEvent unwrap(Key key) {
        return key == null ? null : ((AndroidKey) key).event;
    }

    /** MediaSessionRecord.SessionCb.createMediaButtonIntent. */
    static Intent createMediaButtonIntent(Key key) {
        Intent mediaButtonIntent = new Intent(Intent.ACTION_MEDIA_BUTTON);
        mediaButtonIntent.putExtra(Intent.EXTRA_KEY_EVENT, unwrap(key));
        return mediaButtonIntent;
    }

    /** MediaController.PlaybackInfo from the core's volume fields. */
    static MediaController.PlaybackInfo toPlaybackInfo(VolumeInfo v) {
        AudioAttributes attrs = v.audioAttrs != null ? (AudioAttributes) v.audioAttrs
                : new AudioAttributes.Builder().build();
        return new MediaController.PlaybackInfo(v.playbackType, v.volumeControl, v.maxVolume,
                v.currentVolume, attrs, v.volumeControlId);
    }

    // ------------------------------------------------------------------
    // Binder plumbing
    // ------------------------------------------------------------------

    private interface Call {
        void run() throws RemoteException;
    }

    abstract static class BinderRemote implements Remote {
        final IBinder mBinder;
        private final Map<Runnable, IBinder.DeathRecipient> mLinks = new IdentityHashMap<>();

        BinderRemote(IBinder binder) {
            mBinder = binder;
        }

        @Override
        public Object binder() {
            return mBinder;
        }

        @Override
        public void linkToDeath(Runnable onDeath) throws RemoteFailure {
            IBinder.DeathRecipient recipient = onDeath::run;
            try {
                mBinder.linkToDeath(recipient, 0);
            } catch (RemoteException e) {
                throw new RemoteFailure("linkToDeath: binder already dead", e);
            }
            synchronized (mLinks) {
                mLinks.put(onDeath, recipient);
            }
        }

        @Override
        public boolean unlinkToDeath(Runnable onDeath) {
            IBinder.DeathRecipient recipient;
            synchronized (mLinks) {
                recipient = mLinks.remove(onDeath);
            }
            if (recipient == null) {
                return false;
            }
            try {
                return mBinder.unlinkToDeath(recipient, 0);
            } catch (NoSuchElementException e) {
                // BinderProxy: recipient no longer registered (the AOSP callers
                // catch exactly this).
                return false;
            }
        }

        /** One oneway transaction, with Binder's caller-side contract (see file header). */
        final void oneway(String what, Call call) throws RemoteFailure {
            try {
                call.run();
            } catch (RemoteException e) {
                throw new RemoteFailure(what, e);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "oneway " + what + ": the callee threw; dropped, as Binder "
                        + "drops a oneway callee's exception", e);
            }
        }
    }

    // ------------------------------------------------------------------
    // ISessionCallback
    // ------------------------------------------------------------------

    static final class SessionCallbackPort extends BinderRemote implements SessionCallback {
        private final ISessionCallback mCb;

        SessionCallbackPort(ISessionCallback cb) {
            super(cb.asBinder());
            mCb = cb;
        }

        @Override
        public void onCommand(String pkg, int pid, int uid, String command, Object args,
                Object cb) throws RemoteFailure {
            oneway("onCommand", () -> mCb.onCommand(pkg, pid, uid, command, (Bundle) args,
                    (ResultReceiver) cb));
        }

        @Override
        public void onMediaButton(String pkg, int pid, int uid, Key key, int sequenceNumber,
                Object cb) throws RemoteFailure {
            oneway("onMediaButton", () -> mCb.onMediaButton(pkg, pid, uid,
                    createMediaButtonIntent(key), sequenceNumber, (ResultReceiver) cb));
        }

        @Override
        public void onMediaButtonFromController(String pkg, int pid, int uid, Key key)
                throws RemoteFailure {
            oneway("onMediaButtonFromController", () -> mCb.onMediaButtonFromController(pkg, pid,
                    uid, createMediaButtonIntent(key)));
        }

        @Override
        public void onPrepare(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onPrepare", () -> mCb.onPrepare(pkg, pid, uid));
        }

        @Override
        public void onPrepareFromMediaId(String pkg, int pid, int uid, String mediaId,
                Object extras) throws RemoteFailure {
            oneway("onPrepareFromMediaId",
                    () -> mCb.onPrepareFromMediaId(pkg, pid, uid, mediaId, (Bundle) extras));
        }

        @Override
        public void onPrepareFromSearch(String pkg, int pid, int uid, String query,
                Object extras) throws RemoteFailure {
            oneway("onPrepareFromSearch",
                    () -> mCb.onPrepareFromSearch(pkg, pid, uid, query, (Bundle) extras));
        }

        @Override
        public void onPrepareFromUri(String pkg, int pid, int uid, Object uri, Object extras)
                throws RemoteFailure {
            oneway("onPrepareFromUri",
                    () -> mCb.onPrepareFromUri(pkg, pid, uid, (Uri) uri, (Bundle) extras));
        }

        @Override
        public void onPlay(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onPlay", () -> mCb.onPlay(pkg, pid, uid));
        }

        @Override
        public void onPlayFromMediaId(String pkg, int pid, int uid, String mediaId,
                Object extras) throws RemoteFailure {
            oneway("onPlayFromMediaId",
                    () -> mCb.onPlayFromMediaId(pkg, pid, uid, mediaId, (Bundle) extras));
        }

        @Override
        public void onPlayFromSearch(String pkg, int pid, int uid, String query, Object extras)
                throws RemoteFailure {
            oneway("onPlayFromSearch",
                    () -> mCb.onPlayFromSearch(pkg, pid, uid, query, (Bundle) extras));
        }

        @Override
        public void onPlayFromUri(String pkg, int pid, int uid, Object uri, Object extras)
                throws RemoteFailure {
            oneway("onPlayFromUri",
                    () -> mCb.onPlayFromUri(pkg, pid, uid, (Uri) uri, (Bundle) extras));
        }

        @Override
        public void onSkipToTrack(String pkg, int pid, int uid, long id) throws RemoteFailure {
            oneway("onSkipToTrack", () -> mCb.onSkipToTrack(pkg, pid, uid, id));
        }

        @Override
        public void onPause(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onPause", () -> mCb.onPause(pkg, pid, uid));
        }

        @Override
        public void onStop(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onStop", () -> mCb.onStop(pkg, pid, uid));
        }

        @Override
        public void onNext(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onNext", () -> mCb.onNext(pkg, pid, uid));
        }

        @Override
        public void onPrevious(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onPrevious", () -> mCb.onPrevious(pkg, pid, uid));
        }

        @Override
        public void onFastForward(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onFastForward", () -> mCb.onFastForward(pkg, pid, uid));
        }

        @Override
        public void onRewind(String pkg, int pid, int uid) throws RemoteFailure {
            oneway("onRewind", () -> mCb.onRewind(pkg, pid, uid));
        }

        @Override
        public void onSeekTo(String pkg, int pid, int uid, long pos) throws RemoteFailure {
            oneway("onSeekTo", () -> mCb.onSeekTo(pkg, pid, uid, pos));
        }

        @Override
        public void onRate(String pkg, int pid, int uid, Object rating) throws RemoteFailure {
            oneway("onRate", () -> mCb.onRate(pkg, pid, uid, (Rating) rating));
        }

        @Override
        public void onSetPlaybackSpeed(String pkg, int pid, int uid, float speed)
                throws RemoteFailure {
            oneway("onSetPlaybackSpeed", () -> mCb.onSetPlaybackSpeed(pkg, pid, uid, speed));
        }

        @Override
        public void onCustomAction(String pkg, int pid, int uid, String action, Object args)
                throws RemoteFailure {
            oneway("onCustomAction",
                    () -> mCb.onCustomAction(pkg, pid, uid, action, (Bundle) args));
        }

        @Override
        public void onAdjustVolume(String pkg, int pid, int uid, int direction)
                throws RemoteFailure {
            oneway("onAdjustVolume", () -> mCb.onAdjustVolume(pkg, pid, uid, direction));
        }

        @Override
        public void onSetVolumeTo(String pkg, int pid, int uid, int value) throws RemoteFailure {
            oneway("onSetVolumeTo", () -> mCb.onSetVolumeTo(pkg, pid, uid, value));
        }
    }

    // ------------------------------------------------------------------
    // ISessionControllerCallback
    // ------------------------------------------------------------------

    static final class ControllerCallbackPort extends BinderRemote implements ControllerCallback {
        private final ISessionControllerCallback mCb;

        ControllerCallbackPort(ISessionControllerCallback cb) {
            super(cb.asBinder());
            mCb = cb;
        }

        @Override
        public void onEvent(String event, Object extras) throws RemoteFailure {
            oneway("onEvent", () -> mCb.onEvent(event, (Bundle) extras));
        }

        @Override
        public void onSessionDestroyed() throws RemoteFailure {
            oneway("onSessionDestroyed", mCb::onSessionDestroyed);
        }

        @Override
        public void onPlaybackStateChanged(Object state) throws RemoteFailure {
            oneway("onPlaybackStateChanged", () -> mCb.onPlaybackStateChanged((PlaybackState) state));
        }

        @Override
        public void onMetadataChanged(Object metadata) throws RemoteFailure {
            oneway("onMetadataChanged", () -> mCb.onMetadataChanged((MediaMetadata) metadata));
        }

        @Override
        @SuppressWarnings("unchecked")
        public void onQueueChanged(List<?> queue) throws RemoteFailure {
            ParceledListSlice<MediaSession.QueueItem> parcelableQueue = null;
            if (queue != null) {
                parcelableQueue = new ParceledListSlice<>((List<MediaSession.QueueItem>) queue);
                // AOSP limits the initial Parcel (onQueueChanged is async binder).
                parcelableQueue.setInlineCountLimit(1);
            }
            final ParceledListSlice<MediaSession.QueueItem> slice = parcelableQueue;
            oneway("onQueueChanged", () -> mCb.onQueueChanged(slice));
        }

        @Override
        public void onQueueTitleChanged(CharSequence title) throws RemoteFailure {
            oneway("onQueueTitleChanged", () -> mCb.onQueueTitleChanged(title));
        }

        @Override
        public void onExtrasChanged(Object extras) throws RemoteFailure {
            oneway("onExtrasChanged", () -> mCb.onExtrasChanged((Bundle) extras));
        }

        @Override
        public void onVolumeInfoChanged(VolumeInfo info) throws RemoteFailure {
            final MediaController.PlaybackInfo pi = toPlaybackInfo(info);
            oneway("onVolumeInfoChanged", () -> mCb.onVolumeInfoChanged(pi));
        }
    }

    // ------------------------------------------------------------------
    // Listeners
    // ------------------------------------------------------------------

    static final class ActiveSessionsListenerPort extends BinderRemote
            implements ActiveSessionsListener {
        private final IActiveSessionsListener mListener;

        ActiveSessionsListenerPort(IActiveSessionsListener listener) {
            super(listener.asBinder());
            mListener = listener;
        }

        static ActiveSessionsListenerPort wrap(IActiveSessionsListener l) {
            return l == null ? null : new ActiveSessionsListenerPort(l);
        }

        @Override
        public void onActiveSessionsChanged(List<Object> tokens) throws RemoteFailure {
            final List<MediaSession.Token> list = new ArrayList<>(tokens.size());
            for (Object t : tokens) {
                list.add((MediaSession.Token) t);
            }
            oneway("onActiveSessionsChanged", () -> mListener.onActiveSessionsChanged(list));
        }
    }

    static final class Session2TokensListenerPort extends BinderRemote
            implements Session2TokensListener {
        Session2TokensListenerPort(ISession2TokensListener listener) {
            super(listener.asBinder());
        }

        static Session2TokensListenerPort wrap(ISession2TokensListener l) {
            return l == null ? null : new Session2TokensListenerPort(l);
        }
    }

    static final class RemoteSessionCallbackPort extends BinderRemote
            implements RemoteSessionCallback {
        private final IRemoteSessionCallback mCb;

        RemoteSessionCallbackPort(IRemoteSessionCallback cb) {
            super(cb.asBinder());
            mCb = cb;
        }

        static RemoteSessionCallbackPort wrap(IRemoteSessionCallback cb) {
            return cb == null ? null : new RemoteSessionCallbackPort(cb);
        }

        @Override
        public void onVolumeChanged(Object token, int flags) throws RemoteFailure {
            oneway("onVolumeChanged", () -> mCb.onVolumeChanged((MediaSession.Token) token, flags));
        }

        @Override
        public void onSessionChanged(Object token) throws RemoteFailure {
            oneway("onSessionChanged", () -> mCb.onSessionChanged((MediaSession.Token) token));
        }
    }

    static final class MediaKeyEventDispatchedListenerPort extends BinderRemote
            implements MediaKeyEventDispatchedListener {
        private final IOnMediaKeyEventDispatchedListener mListener;

        MediaKeyEventDispatchedListenerPort(IOnMediaKeyEventDispatchedListener listener) {
            super(listener.asBinder());
            mListener = listener;
        }

        static MediaKeyEventDispatchedListenerPort wrap(IOnMediaKeyEventDispatchedListener l) {
            return l == null ? null : new MediaKeyEventDispatchedListenerPort(l);
        }

        @Override
        public void onMediaKeyEventDispatched(Key key, String pkg, Object token)
                throws RemoteFailure {
            oneway("onMediaKeyEventDispatched", () -> mListener.onMediaKeyEventDispatched(
                    unwrap(key), pkg, (MediaSession.Token) token));
        }
    }

    static final class MediaKeyEventSessionChangedListenerPort extends BinderRemote
            implements MediaKeyEventSessionChangedListener {
        private final IOnMediaKeyEventSessionChangedListener mListener;

        MediaKeyEventSessionChangedListenerPort(IOnMediaKeyEventSessionChangedListener listener) {
            super(listener.asBinder());
            mListener = listener;
        }

        static MediaKeyEventSessionChangedListenerPort wrap(
                IOnMediaKeyEventSessionChangedListener l) {
            return l == null ? null : new MediaKeyEventSessionChangedListenerPort(l);
        }

        @Override
        public void onMediaKeyEventSessionChanged(String pkg, Object token) throws RemoteFailure {
            oneway("onMediaKeyEventSessionChanged", () -> mListener.onMediaKeyEventSessionChanged(
                    pkg, (MediaSession.Token) token));
        }
    }

    static final class MediaKeyListenerPort extends BinderRemote implements MediaKeyListener {
        private final IOnMediaKeyListener mListener;

        MediaKeyListenerPort(IOnMediaKeyListener listener) {
            super(listener.asBinder());
            mListener = listener;
        }

        static MediaKeyListenerPort wrap(IOnMediaKeyListener l) {
            return l == null ? null : new MediaKeyListenerPort(l);
        }

        @Override
        public void onMediaKey(Key key, Object resultReceiver) throws RemoteFailure {
            oneway("onMediaKey",
                    () -> mListener.onMediaKey(unwrap(key), (ResultReceiver) resultReceiver));
        }
    }

    static final class VolumeKeyLongPressListenerPort extends BinderRemote
            implements VolumeKeyLongPressListener {
        private final IOnVolumeKeyLongPressListener mListener;

        VolumeKeyLongPressListenerPort(IOnVolumeKeyLongPressListener listener) {
            super(listener.asBinder());
            mListener = listener;
        }

        static VolumeKeyLongPressListenerPort wrap(IOnVolumeKeyLongPressListener l) {
            return l == null ? null : new VolumeKeyLongPressListenerPort(l);
        }

        @Override
        public void onVolumeKeyLongPress(Key key) throws RemoteFailure {
            oneway("onVolumeKeyLongPress", () -> mListener.onVolumeKeyLongPress(unwrap(key)));
        }
    }
}
