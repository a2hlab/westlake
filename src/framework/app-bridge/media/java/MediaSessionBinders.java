/*
 * MediaSessionBinders.java
 *
 * The two binders of one session, as AOSP 17 MediaSessionRecord.SessionStub
 * and ControllerStub: ISession goes to the session owner (MediaSession),
 * ISessionController -- a SEPARATE binder -- is what MediaSession.<init>
 * fetches right after createSession (mBinder.getController()) to build
 * Token(Process.myUid(), controller) and its MediaController, and what every
 * MediaController of the session talks to.
 *
 * Both hold the record through SessionRecordCore.RecordRef.  After the
 * session is destroyed the reference is released and every method takes
 * AOSP's "Ignoring call to destroyed session" branch, returning exactly what
 * AOSP returns there.
 *
 * Design: doc/design/sub-service/media_session_adapter_design_v3.html ch.4
 */
package adapter.media;

import adapter.core.AdapterLog;
import adapter.media.MediaSessionAidlPorts.AndroidKey;
import adapter.media.MediaSessionAidlPorts.ControllerCallbackPort;

import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.pm.ParceledListSlice;
import android.media.AudioAttributes;
import android.media.MediaMetadata;
import android.media.Rating;
import android.media.session.ISession;
import android.media.session.ISessionController;
import android.media.session.ISessionControllerCallback;
import android.media.session.MediaController;
import android.media.session.MediaSession;
import android.media.session.ParcelableListBinder;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.ResultReceiver;
import android.view.KeyEvent;

import java.util.List;

final class MediaSessionBinders {
    private MediaSessionBinders() {}

    private static final String TAG = SessionRecordCore.TAG;

    private static SessionRecordCore live(SessionRecordCore.RecordRef ref) {
        SessionRecordCore record = ref.get();
        if (record == null) {
            AdapterLog.w(TAG, SessionRecordCore.IGNORE_CALL_TO_DESTROYED_SESSION_MESSAGE);
        }
        return record;
    }

    // ------------------------------------------------------------------
    // ISession (MediaSessionRecord.SessionStub)
    // ------------------------------------------------------------------

    // Direct 'implements' kept deliberately: app hook frameworks proxy via
    // getClass().getInterfaces(), which omits interfaces inherited from Stub.
    static final class SessionStub extends ISession.Stub implements ISession {
        private final SessionRecordCore.RecordRef mRef;

        SessionStub(SessionRecordCore.RecordRef ref) {
            mRef = ref;
        }

        @Override
        public void sendEvent(String event, Bundle data) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.sendEvent(event, data);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public ISessionController getController() throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return null;
                return (ISessionController) r.getController();
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setFlags(int flags) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setFlags(flags);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setActive(boolean active) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setActive(active);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setMediaButtonReceiver(PendingIntent mbr) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setMediaButtonReceiver(mbr, mbr != null && mbr.isActivity());
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setMediaButtonBroadcastReceiver(ComponentName broadcastReceiver)
                throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setMediaButtonBroadcastReceiver(broadcastReceiver,
                        broadcastReceiver == null ? null : broadcastReceiver.getPackageName());
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setLaunchPendingIntent(PendingIntent pi) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setLaunchPendingIntent(pi);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void destroySession() throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.destroySession();
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setMetadata(MediaMetadata metadata, long duration, String metadataDescription)
                throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setMetadata(metadata, duration, metadataDescription);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setPlaybackState(PlaybackState state) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setPlaybackState(state);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void resetQueue() throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.resetQueue();
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        /**
         * A ParcelableListBinder the session sends its queue through
         * (MediaSession.setQueue -> ParcelableListBinder.send); its consumer
         * stores the list and posts the queue push.
         */
        @Override
        public IBinder getBinderForSetQueue() throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return null;
                return new ParcelableListBinder<MediaSession.QueueItem>(MediaSession.QueueItem.class,
                        r::setQueueFromBinder);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setQueueTitle(CharSequence title) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setQueueTitle(title);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setExtras(Bundle extras) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setExtras(extras);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setRatingType(int type) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setRatingType(type);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setPlaybackToLocal(AudioAttributes attributes) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setPlaybackToLocal(attributes);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setPlaybackToRemote(int control, int max, String controlId)
                throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setPlaybackToRemote(control, max, controlId);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }

        @Override
        public void setCurrentVolume(int currentVolume) throws RemoteException {
            final long ident = Binder.clearCallingIdentity();
            try {
                SessionRecordCore r = live(mRef);
                if (r == null) return;
                r.setCurrentVolume(currentVolume);
            } finally {
                Binder.restoreCallingIdentity(ident);
            }
        }
    }

    // ------------------------------------------------------------------
    // ISessionController (MediaSessionRecord.ControllerStub)
    // ------------------------------------------------------------------

    // Direct 'implements' kept deliberately (see SessionStub).
    static final class ControllerStub extends ISessionController.Stub
            implements ISessionController {
        private final SessionRecordCore.RecordRef mRef;
        private final String mPackageName;

        /** {@code packageName}: the override package if set, else the owner package. */
        ControllerStub(SessionRecordCore.RecordRef ref, String packageName) {
            mRef = ref;
            mPackageName = packageName;
        }

        @Override
        public void sendCommand(String packageName, String command, Bundle args,
                ResultReceiver cb) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.sendCommand(packageName, command, args, cb);
        }

        @Override
        public boolean sendMediaButton(String packageName, KeyEvent mediaButton)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return false;
            return r.sendMediaButtonFromController(packageName, AndroidKey.wrap(mediaButton));
        }

        @Override
        public void registerCallback(String packageName, ISessionControllerCallback cb)
                throws RemoteException {
            SessionRecordCore r = mRef.get();
            if (r == null) {
                try {
                    // If this session is already destroyed tell the caller.
                    cb.onSessionDestroyed();
                } catch (Exception e) {
                    // ignored (AOSP)
                }
                return;
            }
            r.registerCallback(packageName, new ControllerCallbackPort(cb));
        }

        @Override
        public void unregisterCallback(ISessionControllerCallback cb) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.unregisterCallback(new ControllerCallbackPort(cb));
        }

        @Override
        public String getPackageName() throws RemoteException {
            live(mRef);
            return mPackageName;
        }

        @Override
        public String getTag() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return "";
            return r.getTag();
        }

        @Override
        public Bundle getSessionInfo() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return Bundle.EMPTY;
            return (Bundle) r.getSessionInfo();
        }

        @Override
        public PendingIntent getLaunchPendingIntent() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            return (PendingIntent) r.getLaunchPendingIntent();
        }

        @Override
        public long getFlags() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return 0;
            return r.getFlags();
        }

        @Override
        public MediaController.PlaybackInfo getVolumeAttributes() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) {
                return new MediaController.PlaybackInfo(
                        MediaController.PlaybackInfo.PLAYBACK_TYPE_LOCAL,
                        android.media.VolumeProvider.VOLUME_CONTROL_ABSOLUTE,
                        /* maxVolume= */ 0,
                        /* currentVolume= */ 0,
                        new AudioAttributes.Builder().build(),
                        /* volumeControlId= */ null);
            }
            return MediaSessionAidlPorts.toPlaybackInfo(r.getVolumeAttributes());
        }

        @Override
        public void adjustVolume(String packageName, String opPackageName, int direction,
                int flags) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.adjustVolumeFromController(packageName, opPackageName, direction, flags);
        }

        @Override
        public void setVolumeTo(String packageName, String opPackageName, int value, int flags)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.setVolumeToFromController(packageName, opPackageName, value, flags);
        }

        @Override
        public void prepare(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.prepare(packageName);
        }

        @Override
        public void prepareFromMediaId(String packageName, String mediaId, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.prepareFromMediaId(packageName, mediaId, extras);
        }

        @Override
        public void prepareFromSearch(String packageName, String string, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.prepareFromSearch(packageName, string, extras);
        }

        @Override
        public void prepareFromUri(String packageName, Uri uri, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.prepareFromUri(packageName, uri, extras);
        }

        @Override
        public void play(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.play(packageName);
        }

        @Override
        public void playFromMediaId(String packageName, String mediaId, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.playFromMediaId(packageName, mediaId, extras);
        }

        @Override
        public void playFromSearch(String packageName, String string, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.playFromSearch(packageName, string, extras);
        }

        @Override
        public void playFromUri(String packageName, Uri uri, Bundle extras)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.playFromUri(packageName, uri, extras);
        }

        @Override
        public void skipToQueueItem(String packageName, long id) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.skipToQueueItem(packageName, id);
        }

        @Override
        public void pause(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.pause(packageName);
        }

        @Override
        public void stop(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.stop(packageName);
        }

        @Override
        public void next(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.next(packageName);
        }

        @Override
        public void previous(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.previous(packageName);
        }

        @Override
        public void fastForward(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.fastForward(packageName);
        }

        @Override
        public void rewind(String packageName) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.rewind(packageName);
        }

        @Override
        public void seekTo(String packageName, long pos) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.seekTo(packageName, pos);
        }

        @Override
        public void rate(String packageName, Rating rating) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.rate(packageName, rating);
        }

        @Override
        public void setPlaybackSpeed(String packageName, float speed) throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.setPlaybackSpeed(packageName, speed);
        }

        @Override
        public void sendCustomAction(String packageName, String action, Bundle args)
                throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return;
            r.sendCustomAction(packageName, action, args);
        }

        @Override
        public MediaMetadata getMetadata() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            return (MediaMetadata) r.getMetadata();
        }

        @Override
        public PlaybackState getPlaybackState() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            return (PlaybackState) r.getPlaybackState();
        }

        @Override
        @SuppressWarnings({"unchecked", "rawtypes"})
        public ParceledListSlice getQueue() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            List<?> queue = r.getQueue();
            return queue == null ? null
                    : new ParceledListSlice<>((List<MediaSession.QueueItem>) queue);
        }

        @Override
        public CharSequence getQueueTitle() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            return r.getQueueTitle();
        }

        @Override
        public Bundle getExtras() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return null;
            return (Bundle) r.getExtras();
        }

        @Override
        public int getRatingType() throws RemoteException {
            SessionRecordCore r = live(mRef);
            if (r == null) return Rating.RATING_NONE;
            return r.getRatingType();
        }
    }
}
