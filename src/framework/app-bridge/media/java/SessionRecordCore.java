/*
 * SessionRecordCore.java
 *
 * Port of AOSP 17 com.android.server.media.MediaSessionRecord (and its
 * SessionCb, ISessionControllerCallbackHolder and MessageHandler), method by
 * method: the state a session publishes, the ISessionController callbacks it
 * pushes that state to, the transport commands it forwards to the session's
 * ISessionCallback, local / remote volume handling, and the user-engagement
 * state machine.
 *
 * The AIDL stubs (MediaSessionBinders.SessionStub / ControllerStub) hold a
 * RecordRef; close() releases it, after which every stub method takes AOSP's
 * "Ignoring call to destroyed session" branch.
 *
 * Asynchrony: AOSP posts every push (MSG_UPDATE_*) to a Handler on
 * "SessionRecordThread"; here the same messages go to the core scheduler
 * (Host.post), a single HandlerThread in the app process
 * (MediaSessionServiceAdapter).  Order within a session is preserved.
 */
package adapter.media;

import adapter.media.MediaSessionPorts.C;
import adapter.media.MediaSessionPorts.ControllerCallback;
import adapter.media.MediaSessionPorts.Key;
import adapter.media.MediaSessionPorts.RemoteFailure;
import adapter.media.MediaSessionPorts.SessionBinders;
import adapter.media.MediaSessionPorts.SessionCallback;
import adapter.media.MediaSessionPorts.VolumeInfo;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

final class SessionRecordCore {
    static final String TAG = "MediaSessionRecord";
    static final String IGNORE_CALL_TO_DESTROYED_SESSION_MESSAGE =
            "Ignoring call to destroyed session";

    /** Time an assumed (optimistic) remote volume is reported after the last command. */
    static final int OPTIMISTIC_VOLUME_TIMEOUT = 1000;

    /** States that indicate a user action and bump priority regardless of the old state. */
    private static final List<Integer> ALWAYS_PRIORITY_STATES = Arrays.asList(
            C.STATE_FAST_FORWARDING,
            C.STATE_REWINDING,
            C.STATE_SKIPPING_TO_PREVIOUS,
            C.STATE_SKIPPING_TO_NEXT);
    /** States that indicate a user action when entered from a non-priority state. */
    private static final List<Integer> TRANSITION_PRIORITY_STATES = Arrays.asList(
            C.STATE_BUFFERING,
            C.STATE_CONNECTING,
            C.STATE_PLAYING);

    static final int USER_ENGAGEMENT_UNSET = -1;
    static final int USER_PERMANENTLY_ENGAGED = 0;
    static final int USER_TEMPORARILY_ENGAGED = 1;
    static final int USER_DISENGAGED = 2;

    /** MediaSessionDeviceConfig default (no DeviceConfig service here, design doc D12). */
    static final long TEMP_USER_ENGAGED_DURATION_MS = 600_000;

    /**
     * What the ISession / ISessionController stubs hold.  AOSP gives each stub
     * its own WeakReference and clears both in close(); one shared reference
     * cleared once is the same thing.
     */
    static final class RecordRef {
        private volatile WeakReference<SessionRecordCore> mRef;

        RecordRef(SessionRecordCore record) {
            mRef = new WeakReference<>(record);
        }

        SessionRecordCore get() {
            return mRef.get();
        }

        void release() {
            mRef.clear();
        }
    }

    private final MediaSessionCore mService;
    private final MediaSessionCore.Host mHost;

    private final int mOwnerPid;
    private final int mOwnerUid;
    private final int mUserId;
    private final String mPackageName;
    private final String mOverridePackageName;
    private final String mTag;
    private final Object mSessionInfo;
    private final RecordRef mRef;
    private final SessionBinders mBinders;
    private final SessionCallback mCb;
    private final Runnable mDeathRecipient;

    private final Object mLock = new Object();
    // Writes and index-based iteration under mLock; iterators are safe without it.
    private final CopyOnWriteArrayList<ControllerCallbackHolder> mControllerCallbackHolders =
            new CopyOnWriteArrayList<>();

    private volatile long mFlags;
    private volatile ButtonReceiverHolder mMediaButtonReceiverHolder;
    private volatile Object mLaunchIntent;

    // TransportPerformer fields
    private Object mExtras;
    private Object mMetadata;
    private volatile Object mPlaybackState;
    private List<?> mQueue;
    private volatile CharSequence mQueueTitle;
    private volatile int mRatingType;

    // Volume handling fields
    private Object mAudioAttrs;
    private int mVolumeType = C.PLAYBACK_TYPE_LOCAL;
    private int mVolumeControlType = C.VOLUME_CONTROL_ABSOLUTE;
    private int mMaxVolume = 0;
    private volatile int mCurrentVolume = 0;
    private volatile int mOptimisticVolume = -1;
    private String mVolumeControlId;

    private volatile boolean mIsActive = false;
    private boolean mDestroyed = false;

    private long mDuration = -1;
    private String mMetadataDescription;

    private int mPolicies;

    private int mUserEngagementState = USER_ENGAGEMENT_UNSET;

    private final Runnable mUserEngagementTimeoutExpirationRunnable = () -> {
        synchronized (mLock) {
            updateUserEngagedStateIfNeededLocked(
                    /* isTimeoutExpired= */ true, /* isGlobalPrioritySessionActive= */ false);
        }
    };

    private final Runnable mClearOptimisticVolumeRunnable = () -> {
        boolean needUpdate = (mOptimisticVolume != mCurrentVolume);
        mOptimisticVolume = -1;
        if (needUpdate) {
            pushVolumeUpdate();
        }
    };

    /**
     * MediaSessionRecord(...).  Throws RemoteFailure when the owner's callback
     * binder is already dead (linkToDeath); MediaSessionCore turns that into
     * AOSP's RuntimeException("Media Session owner died prematurely.").
     */
    SessionRecordCore(int ownerPid, int ownerUid, int userId, String ownerPackageName,
            String overridePackageName, SessionCallback cb, String tag, Object sessionInfo,
            MediaSessionCore service, int policies) throws RemoteFailure {
        mOwnerPid = ownerPid;
        mOwnerUid = ownerUid;
        mUserId = userId;
        mPackageName = ownerPackageName;
        mOverridePackageName = overridePackageName;
        mTag = tag;
        mSessionInfo = sessionInfo;
        mService = service;
        mHost = service.host();
        mRef = new RecordRef(this);
        // ControllerStub(this, TextUtils.isEmpty(override) ? package : override);
        // Token(ownerUid, controller); SessionStub(this).
        String controllerPackageName = (mOverridePackageName == null
                || mOverridePackageName.isEmpty()) ? mPackageName : mOverridePackageName;
        mBinders = mHost.createBinders(mRef, controllerPackageName, ownerUid);
        mCb = cb;
        mAudioAttrs = mHost.defaultAudioAttributes();
        mPolicies = policies;
        mDeathRecipient = () -> mService.onSessionDied(this);
        // May throw if the session app is killed.
        mCb.linkToDeath(mDeathRecipient);
    }

    // ------------------------------------------------------------------
    // Identity
    // ------------------------------------------------------------------

    Object getSessionBinder() {
        return mBinders.session;
    }

    Object getSessionToken() {
        return mBinders.token;
    }

    Object getControllerBinder() {
        return mBinders.controller;
    }

    RecordRef getRef() {
        return mRef;
    }

    String getPackageName() {
        return mPackageName;
    }

    String getOwnerPackageName() {
        return mOverridePackageName == null ? mPackageName : mOverridePackageName;
    }

    ButtonReceiverHolder getMediaButtonReceiver() {
        return mMediaButtonReceiverHolder;
    }

    int getUid() {
        return mOwnerUid;
    }

    int getUserId() {
        return mUserId;
    }

    boolean isSystemPriority() {
        return (mFlags & C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY) != 0;
    }

    // ------------------------------------------------------------------
    // Volume (called by the service and by the controller)
    // ------------------------------------------------------------------

    private int getVolumeStream(Object attr) {
        if (attr == null) {
            return mHost.volumeControlStream(mHost.defaultAudioAttributes());
        }
        final int stream = mHost.volumeControlStream(attr);
        if (stream == C.USE_DEFAULT_STREAM_TYPE) {
            return mHost.volumeControlStream(mHost.defaultAudioAttributes());
        }
        return stream;
    }

    /**
     * adjustVolume(packageName, opPackageName, pid, uid, asSystemService,
     * direction, flags, useSuggested).
     */
    void adjustVolume(String packageName, String opPackageName, int pid, int uid,
            boolean asSystemService, int direction, int flags, boolean useSuggested) {
        int previousFlagPlaySound = flags & C.FLAG_PLAY_SOUND;
        if (checkPlaybackActiveState(true) || isSystemPriority()) {
            flags &= ~C.FLAG_PLAY_SOUND;
        }
        if (mVolumeType == C.PLAYBACK_TYPE_LOCAL) {
            // Adjust with the handler, not to be blocked by another service.
            int stream = getVolumeStream(mAudioAttrs);
            postAdjustLocalVolume(stream, direction, flags, asSystemService, useSuggested,
                    previousFlagPlaySound);
        } else {
            if (mVolumeControlType == C.VOLUME_CONTROL_FIXED) {
                mHost.log(MediaSessionCore.DEBUG, TAG, "Session does not support volume adjustment");
            } else if (direction == C.ADJUST_TOGGLE_MUTE
                    || direction == C.ADJUST_MUTE
                    || direction == C.ADJUST_UNMUTE) {
                mHost.log(MediaSessionCore.WARN, TAG, "Muting remote playback is not supported");
            } else {
                sessionCbAdjustVolume(packageName, pid, uid, asSystemService, direction);

                int volumeBefore = (mOptimisticVolume < 0 ? mCurrentVolume : mOptimisticVolume);
                mOptimisticVolume = volumeBefore + direction;
                mOptimisticVolume = Math.max(0, Math.min(mOptimisticVolume, mMaxVolume));
                mHost.removeCallbacks(mClearOptimisticVolumeRunnable);
                mHost.postDelayed(mClearOptimisticVolumeRunnable, OPTIMISTIC_VOLUME_TIMEOUT);
                if (volumeBefore != mOptimisticVolume) {
                    pushVolumeUpdate();
                }
            }
            // Always notify, even if the volume hasn't changed.
            mService.notifyRemoteVolumeChanged(flags, this);
        }
    }

    private void setVolumeTo(String packageName, String opPackageName, int pid, int uid,
            int value, int flags) {
        if (mVolumeType == C.PLAYBACK_TYPE_LOCAL) {
            final int stream = getVolumeStream(mAudioAttrs);
            final int volumeValue = value;
            mHost.post(() -> setStreamVolumeForUid(flags, stream, volumeValue));
        } else {
            if (mVolumeControlType != C.VOLUME_CONTROL_ABSOLUTE) {
                mHost.log(MediaSessionCore.DEBUG, TAG, "Session does not support setting volume");
            } else {
                value = Math.max(0, Math.min(value, mMaxVolume));
                sessionCbSetVolumeTo(packageName, pid, uid, value);

                int volumeBefore = (mOptimisticVolume < 0 ? mCurrentVolume : mOptimisticVolume);
                mOptimisticVolume = Math.max(0, Math.min(value, mMaxVolume));
                mHost.removeCallbacks(mClearOptimisticVolumeRunnable);
                mHost.postDelayed(mClearOptimisticVolumeRunnable, OPTIMISTIC_VOLUME_TIMEOUT);
                if (volumeBefore != mOptimisticVolume) {
                    pushVolumeUpdate();
                }
            }
            // Always notify, even if the volume hasn't changed.
            mService.notifyRemoteVolumeChanged(flags, this);
        }
    }

    /**
     * AOSP: AudioManager.setStreamVolumeForUid(stream, value, flags, opPackage,
     * uid, pid, targetSdk) on behalf of the controller.  In the app process the
     * controller is this process, so the volume call is made with this
     * process's own identity (design doc D6).
     */
    private void setStreamVolumeForUid(int flags, int stream, int volumeValue) {
        try {
            mHost.setStreamVolume(stream, volumeValue, flags);
        } catch (IllegalArgumentException | SecurityException e) {
            mHost.logError(TAG, "Cannot set volume: stream=" + stream + ", value=" + volumeValue
                    + ", flags=" + flags, e);
        }
    }

    private void postAdjustLocalVolume(final int stream, final int direction, final int flags,
            final boolean asSystemService, final boolean useSuggested,
            final int previousFlagPlaySound) {
        // AOSP picks the attribution here (asSystemService: system uid / the
        // service's op package; else the caller).  The audio call below is made
        // by this process either way (design doc D6).
        mHost.post(() -> adjustSuggestedStreamVolumeForUid(stream, direction, flags, useSuggested,
                previousFlagPlaySound, asSystemService));
    }

    private void adjustSuggestedStreamVolumeForUid(int stream, int direction, int flags,
            boolean useSuggested, int previousFlagPlaySound, boolean asSystemService) {
        // MediaRouter2ServiceImpl.maybeHandleVolumeKeyEvent: no routing service
        // in an app process, so the routing framework never takes the key.
        try {
            if (useSuggested) {
                if (mHost.isStreamActive(stream)) {
                    mHost.adjustSuggestedStreamVolume(stream, direction, flags);
                } else {
                    mHost.adjustSuggestedStreamVolume(C.USE_DEFAULT_STREAM_TYPE, direction,
                            flags | previousFlagPlaySound);
                }
            } else {
                mHost.adjustStreamVolume(stream, direction, flags);
            }
        } catch (IllegalArgumentException | SecurityException e) {
            mHost.logError(TAG, "Cannot adjust volume: direction=" + direction + ", stream="
                    + stream + ", flags=" + flags + ", asSystemService=" + asSystemService
                    + ", useSuggested=" + useSuggested
                    + ", previousFlagPlaySound=" + previousFlagPlaySound, e);
        }
    }

    // ------------------------------------------------------------------
    // State queries used by the service and the stack
    // ------------------------------------------------------------------

    /** Set active by the app and not destroyed. */
    boolean isActive() {
        return mIsActive && !mDestroyed;
    }

    /** False when the playback state is null (unknown). */
    boolean checkPlaybackActiveState(boolean expected) {
        Object state = mPlaybackState;
        if (state == null) {
            return false;
        }
        return mHost.playbackStateIsActive(state) == expected;
    }

    boolean isPlaybackTypeLocal() {
        return mVolumeType == C.PLAYBACK_TYPE_LOCAL;
    }

    boolean canHandleVolumeKey() {
        if (isPlaybackTypeLocal()) {
            return true;
        }
        return mVolumeControlType != C.VOLUME_CONTROL_FIXED;
    }

    int getSessionPolicies() {
        synchronized (mLock) {
            return mPolicies;
        }
    }

    void setSessionPolicies(int policies) {
        synchronized (mLock) {
            mPolicies = policies;
        }
    }

    /** IBinder.DeathRecipient.binderDied of the owner's callback. */
    void binderDied() {
        mService.onSessionDied(this);
    }

    Runnable deathRecipientForTest() {
        return mDeathRecipient;
    }

    /**
     * close(): disconnect, drop the death link, release the stubs, and post
     * the destroyed notification to the controllers.
     */
    void close() {
        // AOSP: ActivityManagerInternal.logFgsApiEnd(MEDIA_PLAYBACK, ...).
        mHost.noEquivOnce("logFgsApi", "ActivityManagerInternal.logFgsApiBegin/End"
                + "(FOREGROUND_SERVICE_API_TYPE_MEDIA_PLAYBACK) has no app-process counterpart");
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            mCb.unlinkToDeath(mDeathRecipient);
            mRef.release();
            mDestroyed = true;
            mPlaybackState = null;
            mUserEngagementState = USER_DISENGAGED;
            mHost.removeCallbacks(mUserEngagementTimeoutExpirationRunnable);
            mHost.post(this::pushSessionDestroyed);
        }
    }

    boolean isClosed() {
        synchronized (mLock) {
            return mDestroyed;
        }
    }

    void expireTempEngaged() {
        mHost.post(mUserEngagementTimeoutExpirationRunnable);
    }

    void onGlobalPrioritySessionActiveChanged(boolean isGlobalPrioritySessionActive) {
        mHost.post(() -> {
            synchronized (mLock) {
                if (isGlobalPrioritySessionActive) {
                    mHost.removeCallbacks(mUserEngagementTimeoutExpirationRunnable);
                } else if (mUserEngagementState == USER_TEMPORARILY_ENGAGED) {
                    mHost.postDelayed(mUserEngagementTimeoutExpirationRunnable,
                            TEMP_USER_ENGAGED_DURATION_MS);
                }
            }
        });
    }

    int getUserEngagementStateForTest() {
        synchronized (mLock) {
            return mUserEngagementState;
        }
    }

    /** sendMediaButton(packageName, pid, uid, asSystemService, ke, sequenceId, cb). */
    boolean sendMediaButton(String packageName, int pid, int uid, boolean asSystemService,
            Key ke, int sequenceId, Object cb) {
        try {
            if (C.isMediaSessionKey(ke.keyCode())) {
                final String reason = "action=" + ke.action() + ";code=" + ke.keyCode();
                mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid,
                        packageName, reason);
            }
            if (asSystemService) {
                mCb.onMediaButton(MediaSessionCore.SYSTEM_PACKAGE_NAME, mHost.myPid(),
                        C.SYSTEM_UID, ke, sequenceId, cb);
            } else {
                mCb.onMediaButton(packageName, pid, uid, ke, sequenceId, cb);
            }
            return true;
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in sendMediaRequest.", e);
        }
        return false;
    }

    // ------------------------------------------------------------------
    // Pushes to the controllers (MessageHandler MSG_UPDATE_*)
    // ------------------------------------------------------------------

    private void pushPlaybackStateUpdate() {
        Object playbackState;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            playbackState = mPlaybackState;
        }
        performOnCallbackHolders("pushPlaybackStateUpdate",
                holder -> holder.mCallback.onPlaybackStateChanged(playbackState));
    }

    private void pushMetadataUpdate() {
        Object metadata;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            metadata = mMetadata;
        }
        performOnCallbackHolders("pushMetadataUpdate",
                holder -> holder.mCallback.onMetadataChanged(metadata));
    }

    private void pushQueueUpdate() {
        ArrayList<Object> toSend;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            toSend = mQueue == null ? null : new ArrayList<>(mQueue);
        }
        performOnCallbackHolders("pushQueueUpdate",
                holder -> holder.mCallback.onQueueChanged(toSend));
    }

    private void pushQueueTitleUpdate() {
        CharSequence queueTitle;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            queueTitle = mQueueTitle;
        }
        performOnCallbackHolders("pushQueueTitleUpdate",
                holder -> holder.mCallback.onQueueTitleChanged(queueTitle));
    }

    private void pushExtrasUpdate() {
        Object extras;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            extras = mExtras;
        }
        // AOSP parcels the Bundle to each controller: each gets its own copy.
        performOnCallbackHolders("pushExtrasUpdate",
                holder -> holder.mCallback.onExtrasChanged(mHost.copyBundle(extras)));
    }

    private void pushVolumeUpdate() {
        VolumeInfo info;
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
            info = getVolumeAttributes();
        }
        performOnCallbackHolders("pushVolumeUpdate",
                holder -> holder.mCallback.onVolumeInfoChanged(info));
    }

    private void pushEvent(String event, Object data) {
        synchronized (mLock) {
            if (mDestroyed) {
                return;
            }
        }
        performOnCallbackHolders("pushEvent",
                holder -> holder.mCallback.onEvent(event, mHost.copyBundle(data)));
    }

    private void pushSessionDestroyed() {
        synchronized (mLock) {
            // The only push that may (and can only) run after destruction.
            if (!mDestroyed) {
                return;
            }
        }
        mService.onSessionUserEngagementStateChange(this, /* isUserEngaged= */ false);
        performOnCallbackHolders("pushSessionDestroyed", holder -> {
            holder.mCallback.unlinkToDeath(holder.mDeathMonitor);
            holder.mCallback.onSessionDestroyed();
        });
        // After notifying clear all listeners
        synchronized (mLock) {
            mControllerCallbackHolders.clear();
        }
    }

    private interface ControllerCallbackCall {
        void performOn(ControllerCallbackHolder holder) throws RemoteFailure;
    }

    /** A holder whose call fails with RemoteException is dropped, as in AOSP. */
    private void performOnCallbackHolders(String operationName, ControllerCallbackCall call) {
        ArrayList<ControllerCallbackHolder> deadCallbackHolders = new ArrayList<>();
        for (ControllerCallbackHolder holder : mControllerCallbackHolders) {
            try {
                call.performOn(holder);
            } catch (RemoteFailure exception) {
                deadCallbackHolders.add(holder);
                mHost.log(MediaSessionCore.DEBUG, TAG, "Exception while executing: "
                        + operationName + ", this=" + this + ", callback package="
                        + holder.mPackageName + ", exception=" + exception);
            }
        }
        synchronized (mLock) {
            mControllerCallbackHolders.removeAll(deadCallbackHolders);
        }
    }

    /** PlaybackState with the position advanced to now while playing. */
    private Object getStateWithUpdatedPosition() {
        Object state;
        long duration;
        synchronized (mLock) {
            if (mDestroyed) {
                return null;
            }
            state = mPlaybackState;
            duration = mDuration;
        }
        Object result = null;
        if (state != null) {
            int code = mHost.playbackStateCode(state);
            if (code == C.STATE_PLAYING
                    || code == C.STATE_FAST_FORWARDING
                    || code == C.STATE_REWINDING) {
                long updateTime = mHost.playbackStateLastPositionUpdateTime(state);
                long currentTime = mHost.elapsedRealtime();
                if (updateTime > 0) {
                    long position = updatedPosition(mHost.playbackStatePosition(state),
                            mHost.playbackStateSpeed(state), updateTime, currentTime, duration);
                    result = mHost.playbackStateWithPosition(state, position, currentTime);
                }
            }
        }
        return result == null ? state : result;
    }

    /** The position arithmetic of getStateWithUpdatedPosition. */
    static long updatedPosition(long position, float speed, long updateTime, long currentTime,
            long duration) {
        long p = (long) (speed * (currentTime - updateTime)) + position;
        if (duration >= 0 && p > duration) {
            p = duration;
        } else if (p < 0) {
            p = 0;
        }
        return p;
    }

    private int getControllerHolderIndexForCb(ControllerCallback cb) {
        Object binder = cb.binder();
        for (int i = mControllerCallbackHolders.size() - 1; i >= 0; i--) {
            if (binder.equals(mControllerCallbackHolders.get(i).mCallback.binder())) {
                return i;
            }
        }
        return -1;
    }

    /** MediaController.PlaybackInfo of this session. */
    VolumeInfo getVolumeAttributes() {
        int volumeType;
        Object attributes;
        synchronized (mLock) {
            if (mVolumeType == C.PLAYBACK_TYPE_REMOTE) {
                int current = mOptimisticVolume != -1 ? mOptimisticVolume : mCurrentVolume;
                return new VolumeInfo(mVolumeType, mVolumeControlType, mMaxVolume, current,
                        mAudioAttrs, mVolumeControlId);
            }
            volumeType = mVolumeType;
            attributes = mAudioAttrs;
        }
        int stream = getVolumeStream(attributes);
        int max = mHost.streamMaxVolume(stream);
        int current = mHost.streamVolume(stream);
        return new VolumeInfo(volumeType, C.VOLUME_CONTROL_ABSOLUTE, max, current, attributes,
                null);
    }

    // ------------------------------------------------------------------
    // ISessionController side (ControllerStub delegates here)
    // ------------------------------------------------------------------

    void sendCommand(String packageName, String command, Object args, Object cb) {
        // Intentionally no tempAllowlistTargetPkgIfPossible: not a user action.
        try {
            mCb.onCommand(packageName, mHost.callingPid(), mHost.callingUid(), command, args, cb);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in sendCommand.", e);
        }
    }

    /** ISessionController.sendMediaButton: onMediaButtonFromController. */
    boolean sendMediaButtonFromController(String packageName, Key keyEvent) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        try {
            if (C.isMediaSessionKey(keyEvent.keyCode())) {
                final String reason = "action=" + keyEvent.action() + ";code="
                        + keyEvent.keyCode();
                mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid,
                        packageName, reason);
            }
            mCb.onMediaButtonFromController(packageName, pid, uid, keyEvent);
            return true;
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in sendMediaRequest.", e);
        }
        return false;
    }

    void registerCallback(String packageName, ControllerCallback cb) {
        synchronized (mLock) {
            if (getControllerHolderIndexForCb(cb) < 0) {
                ControllerCallbackHolder holder = new ControllerCallbackHolder(cb, packageName,
                        () -> unregisterCallback(cb));
                mControllerCallbackHolders.add(holder);
                // Avoid callback leaks
                try {
                    cb.linkToDeath(holder.mDeathMonitor);
                } catch (RemoteFailure e) {
                    unregisterCallback(cb);
                    mHost.log(MediaSessionCore.WARN, TAG,
                            "registerCallback failed to linkToDeath: " + e);
                }
            }
        }
    }

    void unregisterCallback(ControllerCallback cb) {
        synchronized (mLock) {
            int index = getControllerHolderIndexForCb(cb);
            if (index != -1) {
                ControllerCallbackHolder holder = mControllerCallbackHolders.get(index);
                // Through the stored callback: it owns the death link (same binder).
                if (!holder.mCallback.unlinkToDeath(holder.mDeathMonitor)) {
                    mHost.log(MediaSessionCore.WARN, TAG, "error unlinking to binder death");
                }
                mControllerCallbackHolders.remove(index);
            }
        }
    }

    int controllerCallbackCountForTest() {
        return mControllerCallbackHolders.size();
    }

    String getTag() {
        return mTag;
    }

    /** AOSP parcels the Bundle to the controller; in-process the caller gets a copy. */
    Object getSessionInfo() {
        return mHost.copyBundle(mSessionInfo);
    }

    Object getLaunchPendingIntent() {
        return mLaunchIntent;
    }

    long getFlags() {
        return mFlags;
    }

    /** ISessionController.adjustVolume. */
    void adjustVolumeFromController(String packageName, String opPackageName, int direction,
            int flags) {
        adjustVolume(packageName, opPackageName, mHost.callingPid(), mHost.callingUid(), false,
                direction, flags, /* useSuggested= */ false);
    }

    /** ISessionController.setVolumeTo. */
    void setVolumeToFromController(String packageName, String opPackageName, int value,
            int flags) {
        setVolumeTo(packageName, opPackageName, mHost.callingPid(), mHost.callingUid(), value,
                flags);
    }

    /** A transport command as SessionCb sends it: allowlist the target, then call. */
    private interface Transport {
        void call(int pid, int uid) throws RemoteFailure;
    }

    private void transport(String packageName, String what, Transport t) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        try {
            mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid,
                    packageName, TAG + ":" + what);
            t.call(pid, uid);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in " + what + ".", e);
        }
    }

    void prepare(String pkg) {
        transport(pkg, "prepare", (pid, uid) -> mCb.onPrepare(pkg, pid, uid));
    }

    void prepareFromMediaId(String pkg, String mediaId, Object extras) {
        transport(pkg, "prepareFromMediaId",
                (pid, uid) -> mCb.onPrepareFromMediaId(pkg, pid, uid, mediaId, extras));
    }

    void prepareFromSearch(String pkg, String query, Object extras) {
        transport(pkg, "prepareFromSearch",
                (pid, uid) -> mCb.onPrepareFromSearch(pkg, pid, uid, query, extras));
    }

    void prepareFromUri(String pkg, Object uri, Object extras) {
        transport(pkg, "prepareFromUri",
                (pid, uid) -> mCb.onPrepareFromUri(pkg, pid, uid, uri, extras));
    }

    void play(String pkg) {
        transport(pkg, "play", (pid, uid) -> mCb.onPlay(pkg, pid, uid));
    }

    void playFromMediaId(String pkg, String mediaId, Object extras) {
        transport(pkg, "playFromMediaId",
                (pid, uid) -> mCb.onPlayFromMediaId(pkg, pid, uid, mediaId, extras));
    }

    void playFromSearch(String pkg, String query, Object extras) {
        transport(pkg, "playFromSearch",
                (pid, uid) -> mCb.onPlayFromSearch(pkg, pid, uid, query, extras));
    }

    void playFromUri(String pkg, Object uri, Object extras) {
        transport(pkg, "playFromUri",
                (pid, uid) -> mCb.onPlayFromUri(pkg, pid, uid, uri, extras));
    }

    void skipToQueueItem(String pkg, long id) {
        transport(pkg, "skipToTrack", (pid, uid) -> mCb.onSkipToTrack(pkg, pid, uid, id));
    }

    void pause(String pkg) {
        transport(pkg, "pause", (pid, uid) -> mCb.onPause(pkg, pid, uid));
    }

    void stop(String pkg) {
        transport(pkg, "stop", (pid, uid) -> mCb.onStop(pkg, pid, uid));
    }

    void next(String pkg) {
        transport(pkg, "next", (pid, uid) -> mCb.onNext(pkg, pid, uid));
    }

    void previous(String pkg) {
        transport(pkg, "previous", (pid, uid) -> mCb.onPrevious(pkg, pid, uid));
    }

    void fastForward(String pkg) {
        transport(pkg, "fastForward", (pid, uid) -> mCb.onFastForward(pkg, pid, uid));
    }

    void rewind(String pkg) {
        transport(pkg, "rewind", (pid, uid) -> mCb.onRewind(pkg, pid, uid));
    }

    void seekTo(String pkg, long pos) {
        transport(pkg, "seekTo", (pid, uid) -> mCb.onSeekTo(pkg, pid, uid, pos));
    }

    void rate(String pkg, Object rating) {
        transport(pkg, "rate", (pid, uid) -> mCb.onRate(pkg, pid, uid, rating));
    }

    void setPlaybackSpeed(String pkg, float speed) {
        transport(pkg, "setPlaybackSpeed",
                (pid, uid) -> mCb.onSetPlaybackSpeed(pkg, pid, uid, speed));
    }

    void sendCustomAction(String pkg, String action, Object args) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        try {
            mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid, pkg,
                    TAG + ":custom-" + action);
            mCb.onCustomAction(pkg, pid, uid, action, args);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in sendCustomAction.", e);
        }
    }

    /** SessionCb.adjustVolume. */
    private void sessionCbAdjustVolume(String packageName, int pid, int uid,
            boolean asSystemService, int direction) {
        try {
            mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid,
                    packageName, TAG + ":adjustVolume");
            if (asSystemService) {
                mCb.onAdjustVolume(MediaSessionCore.SYSTEM_PACKAGE_NAME, mHost.myPid(),
                        C.SYSTEM_UID, direction);
            } else {
                mCb.onAdjustVolume(packageName, pid, uid, direction);
            }
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in adjustVolume.", e);
        }
    }

    /** SessionCb.setVolumeTo. */
    private void sessionCbSetVolumeTo(String packageName, int pid, int uid, int value) {
        try {
            mService.tempAllowlistTargetPkgIfPossible(getUid(), getPackageName(), pid, uid,
                    packageName, TAG + ":setVolumeTo");
            mCb.onSetVolumeTo(packageName, pid, uid, value);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "Remote failure in setVolumeTo.", e);
        }
    }

    Object getMetadata() {
        synchronized (mLock) {
            return mMetadata;
        }
    }

    Object getPlaybackState() {
        return getStateWithUpdatedPosition();
    }

    /** The queue as a list copy (the adapter wraps it in ParceledListSlice); null if unset. */
    List<?> getQueue() {
        synchronized (mLock) {
            return mQueue == null ? null : new ArrayList<>(mQueue);
        }
    }

    CharSequence getQueueTitle() {
        return mQueueTitle;
    }

    /** A copy, as the parcelled reply AOSP sends is one. */
    Object getExtras() {
        synchronized (mLock) {
            return mHost.copyBundle(mExtras);
        }
    }

    int getRatingType() {
        return mRatingType;
    }

    // ------------------------------------------------------------------
    // ISession side (SessionStub delegates here)
    // ------------------------------------------------------------------

    void destroySession() {
        mService.onSessionDied(this);
    }

    void sendEvent(String event, Object data) {
        final Object copy = mHost.copyBundle(data);
        mHost.post(() -> pushEvent(event, copy));
    }

    /** ISession.getController: the separate ISessionController binder. */
    Object getController() {
        return mBinders.controller;
    }

    void setActive(boolean active) {
        // AOSP: ActivityManagerInternal.logFgsApiBegin / logFgsApiEnd.
        mHost.noEquivOnce("logFgsApi", "ActivityManagerInternal.logFgsApiBegin/End"
                + "(FOREGROUND_SERVICE_API_TYPE_MEDIA_PLAYBACK) has no app-process counterpart");
        synchronized (mLock) {
            mIsActive = active;
        }
        mService.onSessionActiveStateChanged(this, mPlaybackState);
        // MSG_UPDATE_SESSION_STATE: AOSP's handler does nothing with it ("TODO
        // add session state"), so nothing is posted here.
    }

    void setFlags(int flags) {
        if ((flags & C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY) != 0) {
            mService.enforcePhoneStatePermission(mHost.callingPid(), mHost.callingUid());
        }
        mFlags = flags;
        if ((flags & C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY) != 0) {
            mService.setGlobalPrioritySession(this);
        }
        // MSG_UPDATE_SESSION_STATE: no-op in AOSP's handler, see setActive.
    }

    /**
     * setMediaButtonReceiver(PendingIntent).  {@code piIsActivity} is
     * PendingIntent.isActivity() of {@code pi}.
     */
    void setMediaButtonReceiver(Object pi, boolean piIsActivity) {
        if ((mPolicies & SessionPriorityStack.SESSION_POLICY_IGNORE_BUTTON_RECEIVER) != 0) {
            return;
        }
        if (pi != null && piIsActivity) {
            // THROW_FOR_ACTIVITY_MEDIA_BUTTON_RECEIVER, @EnabledSince(V).
            if (mHost.targetSdkVersion() >= C.VANILLA_ICE_CREAM) {
                throw new IllegalArgumentException(
                        "The media button receiver cannot be set to an activity.");
            } else {
                mHost.log(MediaSessionCore.WARN, TAG,
                        "Ignoring invalid media button receiver targeting an activity.");
                return;
            }
        }
        mMediaButtonReceiverHolder = ButtonReceiverHolder.create(mHost, mUserId, pi, mPackageName);
        mService.onMediaButtonReceiverChanged(this);
    }

    /** setMediaButtonBroadcastReceiver(ComponentName); {@code receiverPackage} its package. */
    void setMediaButtonBroadcastReceiver(Object receiver, String receiverPackage) {
        if ((mPolicies & SessionPriorityStack.SESSION_POLICY_IGNORE_BUTTON_RECEIVER) != 0) {
            return;
        }
        if (receiver != null) {
            // mPackageName was verified by MediaSessionCore.enforcePackageName.
            if (!mPackageName.equals(receiverPackage)) {
                throw new IllegalArgumentException("receiver does not belong to "
                        + "package name provided to MediaSessionRecord. Pkg = " + mPackageName
                        + ", Receiver Pkg = " + receiverPackage);
            }
            if (!mHost.isBroadcastReceiverComponent(receiver, mUserId)) {
                // THROW_FOR_INVALID_BROADCAST_RECEIVER, @EnabledSince(U).
                if (mHost.targetSdkVersion() >= C.UPSIDE_DOWN_CAKE) {
                    throw new IllegalArgumentException("Invalid component name: " + receiver);
                } else {
                    mHost.log(MediaSessionCore.WARN, TAG, "setMediaButtonBroadcastReceiver(): "
                            + "Ignoring invalid component name=" + receiver);
                }
                return;
            }
            mMediaButtonReceiverHolder = ButtonReceiverHolder.create(mHost, mUserId, receiver);
        } else {
            mMediaButtonReceiverHolder = null;
        }
        mService.onMediaButtonReceiverChanged(this);
    }

    void setLaunchPendingIntent(Object pi) {
        mLaunchIntent = pi;
    }

    /**
     * setMetadata.  null is stored as null and pushed, as AOSP does (it
     * clears the controllers' metadata).  AOSP's sanitizeMediaMetadata strips
     * art URIs the owner could not grant to a privileged reader; in the app
     * process every reader is the owner's own uid, so nothing is stripped
     * (design doc D7).
     */
    void setMetadata(Object metadata, long duration, String metadataDescription) {
        synchronized (mLock) {
            mDuration = duration;
            mMetadataDescription = metadataDescription;
            mMetadata = metadata;
        }
        mHost.post(this::pushMetadataUpdate);
    }

    /** setPlaybackState.  null is stored and pushed (STATE_NONE for priority). */
    void setPlaybackState(Object state) {
        Object old = mPlaybackState;
        int oldState = old == null ? C.STATE_NONE : mHost.playbackStateCode(old);
        int newState = state == null ? C.STATE_NONE : mHost.playbackStateCode(state);
        boolean shouldUpdatePriority = ALWAYS_PRIORITY_STATES.contains(newState)
                || (!TRANSITION_PRIORITY_STATES.contains(oldState)
                        && TRANSITION_PRIORITY_STATES.contains(newState));
        boolean isGlobalPrioritySessionActive = mService.isGlobalPrioritySessionActive();
        synchronized (mLock) {
            mPlaybackState = state;
            updateUserEngagedStateIfNeededLocked(
                    /* isTimeoutExpired= */ false, isGlobalPrioritySessionActive);
        }
        mService.onSessionPlaybackStateChanged(this, shouldUpdatePriority, mPlaybackState);
        mHost.post(this::pushPlaybackStateUpdate);
    }

    void resetQueue() {
        synchronized (mLock) {
            mQueue = null;
        }
        mHost.post(this::pushQueueUpdate);
    }

    /** The consumer behind getBinderForSetQueue's ParcelableListBinder. */
    void setQueueFromBinder(List<?> list) {
        synchronized (mLock) {
            mQueue = list;
        }
        mHost.post(this::pushQueueUpdate);
    }

    void setQueueTitle(CharSequence title) {
        mQueueTitle = title;
        mHost.post(this::pushQueueTitleUpdate);
    }

    void setExtras(Object extras) {
        synchronized (mLock) {
            mExtras = extras == null ? null : mHost.copyBundle(extras);
        }
        mHost.post(this::pushExtrasUpdate);
    }

    void setRatingType(int type) {
        mRatingType = type;
    }

    void setCurrentVolume(int volume) {
        mCurrentVolume = volume;
        mHost.post(this::pushVolumeUpdate);
    }

    void setPlaybackToLocal(Object attributes) {
        boolean typeChanged;
        synchronized (mLock) {
            typeChanged = mVolumeType == C.PLAYBACK_TYPE_REMOTE;
            mVolumeType = C.PLAYBACK_TYPE_LOCAL;
            mVolumeControlId = null;
            if (attributes != null) {
                mAudioAttrs = attributes;
            } else {
                mHost.log(MediaSessionCore.ERROR, TAG,
                        "Received null audio attributes, using existing attributes");
            }
        }
        if (typeChanged) {
            mService.onSessionPlaybackTypeChanged(this);
            mHost.post(this::pushVolumeUpdate);
        }
    }

    void setPlaybackToRemote(int control, int max, String controlId) {
        boolean typeChanged;
        synchronized (mLock) {
            typeChanged = mVolumeType == C.PLAYBACK_TYPE_LOCAL;
            mVolumeType = C.PLAYBACK_TYPE_REMOTE;
            mVolumeControlType = control;
            mMaxVolume = max;
            mVolumeControlId = controlId;
        }
        if (typeChanged) {
            mService.onSessionPlaybackTypeChanged(this);
            mHost.post(this::pushVolumeUpdate);
        }
    }

    // ------------------------------------------------------------------
    // User engagement (flag enable_notifying_activity_manager_with_media_
    // session_status_change, ENABLED in AOSP 17 cp2a)
    // ------------------------------------------------------------------

    private void updateUserEngagedStateIfNeededLocked(boolean isTimeoutExpired,
            boolean isGlobalPrioritySessionActive) {
        int oldUserEngagedState = mUserEngagementState;
        int newUserEngagedState;
        if (mPlaybackState != null && mHost.playbackStateIsActive(mPlaybackState)) {
            newUserEngagedState = USER_PERMANENTLY_ENGAGED;
        } else if (oldUserEngagedState == USER_PERMANENTLY_ENGAGED
                || oldUserEngagedState == USER_ENGAGEMENT_UNSET
                || (oldUserEngagedState == USER_TEMPORARILY_ENGAGED && !isTimeoutExpired)) {
            newUserEngagedState = USER_TEMPORARILY_ENGAGED;
        } else {
            newUserEngagedState = USER_DISENGAGED;
        }
        if (oldUserEngagedState == newUserEngagedState) {
            return;
        }

        mUserEngagementState = newUserEngagedState;
        if (newUserEngagedState == USER_TEMPORARILY_ENGAGED && !isGlobalPrioritySessionActive) {
            mHost.postDelayed(mUserEngagementTimeoutExpirationRunnable,
                    TEMP_USER_ENGAGED_DURATION_MS);
        } else {
            mHost.removeCallbacks(mUserEngagementTimeoutExpirationRunnable);
        }

        boolean wasUserEngaged = oldUserEngagedState != USER_DISENGAGED;
        boolean isNowUserEngaged = newUserEngagedState != USER_DISENGAGED;
        if (oldUserEngagedState == USER_ENGAGEMENT_UNSET || wasUserEngaged != isNowUserEngaged) {
            mHost.post(() -> mService.onSessionUserEngagementStateChange(this, isNowUserEngaged));
        }
    }

    // ------------------------------------------------------------------

    String dump() {
        return mTag + " " + this + " ownerPid=" + mOwnerPid + ", ownerUid=" + mOwnerUid
                + ", userId=" + mUserId + ", package=" + mPackageName
                + (mOverridePackageName != null ? ", overridePackageName=" + mOverridePackageName
                        : "")
                + ", active=" + mIsActive + ", flags=" + mFlags + ", rating type=" + mRatingType
                + ", controllers: " + mControllerCallbackHolders.size()
                + ", volumeType=" + mVolumeType + ", controlType=" + mVolumeControlType
                + ", max=" + mMaxVolume + ", current=" + mCurrentVolume
                + ", metadata: " + mMetadataDescription
                + ", mediaButtonReceiver=" + mMediaButtonReceiverHolder;
    }

    @Override
    public String toString() {
        return mPackageName + "/" + mTag + "/" + Integer.toHexString(System.identityHashCode(this))
                + " (userId=" + mUserId + ")";
    }

    // ------------------------------------------------------------------

    private static final class ControllerCallbackHolder {
        final ControllerCallback mCallback;
        final String mPackageName;
        final Runnable mDeathMonitor;

        ControllerCallbackHolder(ControllerCallback callback, String packageName,
                Runnable deathMonitor) {
            mCallback = callback;
            mPackageName = packageName;
            mDeathMonitor = deathMonitor;
        }
    }

    /**
     * Port of com.android.server.media.MediaButtonReceiverHolder: the media
     * button receiver a session registered, and how a media key is sent to it.
     */
    static final class ButtonReceiverHolder {
        static final String TAG = "PendingIntentHolder";
        static final int COMPONENT_TYPE_INVALID = 0;
        static final int COMPONENT_TYPE_BROADCAST = 1;
        static final int COMPONENT_TYPE_ACTIVITY = 2;
        static final int COMPONENT_TYPE_SERVICE = 3;
        static final int MAX_COMPONENT_NAME_LENGTH = 1024;

        final int mUserId;
        final Object mPendingIntent;
        final Object mComponentName;
        final String mPackageName;
        final int mComponentType;

        /** create(userId, PendingIntent, sessionPackageName); null for a null PendingIntent. */
        static ButtonReceiverHolder create(MediaSessionCore.Host host, int userId,
                Object pendingIntent, String sessionPackageName) {
            if (pendingIntent == null) {
                return null;
            }
            int componentType = host.pendingIntentComponentType(pendingIntent);
            Object componentName = host.resolvePendingIntentComponent(pendingIntent, componentType);
            if (componentName != null) {
                return new ButtonReceiverHolder(userId, pendingIntent, componentName,
                        host.componentPackage(componentName), componentType);
            }
            host.log(MediaSessionCore.WARN, TAG, "Unresolvable implicit intent is set, pi="
                    + pendingIntent);
            return new ButtonReceiverHolder(userId, pendingIntent, null, sessionPackageName,
                    COMPONENT_TYPE_INVALID);
        }

        /** create(userId, ComponentName broadcastReceiver). */
        static ButtonReceiverHolder create(MediaSessionCore.Host host, int userId,
                Object broadcastReceiver) {
            if (host.componentNameLength(broadcastReceiver) > MAX_COMPONENT_NAME_LENGTH) {
                throw new IllegalArgumentException("receiver name too long");
            }
            return new ButtonReceiverHolder(userId, null, broadcastReceiver,
                    host.componentPackage(broadcastReceiver), COMPONENT_TYPE_BROADCAST);
        }

        private ButtonReceiverHolder(int userId, Object pendingIntent, Object componentName,
                String packageName, int componentType) {
            mUserId = userId;
            mPendingIntent = pendingIntent;
            mComponentName = componentName;
            mPackageName = packageName;
            mComponentType = componentType;
        }

        String getPackageName() {
            return mPackageName;
        }

        /**
         * send(...): the PendingIntent if there is one, else the component.
         * {@code finished} receives PendingIntent.OnFinished's result code;
         * null when the caller does not need it.
         */
        boolean send(MediaSessionCore service, Key keyEvent, String callingPackageName,
                int callingPid, int callingUid, String reportedPackageName, int resultCode,
                java.util.function.IntConsumer finished) {
            MediaSessionCore.Host host = service.host();
            int targetUid = host.packageUid(mPackageName, mUserId);
            if (targetUid >= 0) {
                service.tempAllowlistTargetPkgIfPossible(targetUid, mPackageName, callingPid,
                        callingUid, callingPackageName, TAG);
            } else {
                host.log(MediaSessionCore.DEBUG, TAG, "Can't allowlist, package " + mPackageName
                        + "doesn't exist");
            }
            if (mPendingIntent != null) {
                return host.sendMediaButtonToPendingIntent(mPendingIntent, keyEvent,
                        reportedPackageName, resultCode, finished);
            } else if (mComponentName != null) {
                return host.sendMediaButtonToComponent(mComponentName, mComponentType, mUserId,
                        keyEvent, reportedPackageName);
            }
            host.log(MediaSessionCore.ERROR, TAG,
                    "Shouldn't be happen -- pending intent or component name must be set");
            return false;
        }

        @Override
        public String toString() {
            return "MBR {pi=" + mPendingIntent + ", componentName=" + mComponentName
                    + ", type=" + mComponentType + ", pkg=" + mPackageName + "}";
        }
    }
}
