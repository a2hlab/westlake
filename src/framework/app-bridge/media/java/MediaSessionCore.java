/*
 * MediaSessionCore.java
 *
 * Port of AOSP 17 com.android.server.media.MediaSessionService (its
 * SessionManagerImpl binder methods, FullUserRecord, the listener records,
 * KeyEventHandler, KeyEventWakeLockReceiver, MediaKeyListenerResultReceiver
 * and MessageHandler), running in the app process.  Platform-free: Android
 * types arrive as Object or through MediaSessionPorts, everything platform
 * side goes through Host.  MediaSessionServiceAdapter is the
 * ISessionManager.Stub in front of it.
 *
 * Topology (design doc ch.3): one instance per app process.  The process sees
 * only its own sessions, the calling uid is this process's uid, and
 * "getSessions" etc. answer truthfully with this process's sessions -- no
 * cross-process view is invented.  Sessions do not reach OH system media
 * controls, and keys routed by OH (control center, headset while the app is
 * not focused) do not reach sessions: that is the OH AVSession projection,
 * milestone M2.
 *
 * Custom MediaKeyDispatcher / MediaSessionPolicyProvider: services.jar types
 * that do not exist in an app process (design doc D10), so they are always
 * null and every "custom dispatcher" branch of AOSP's key handling, including
 * the multi-tap tracking, is unreachable and not ported; the remaining
 * branches are ported as written.
 */
package adapter.media;

import adapter.media.MediaSessionPorts.ActiveSessionsListener;
import adapter.media.MediaSessionPorts.C;
import adapter.media.MediaSessionPorts.Key;
import adapter.media.MediaSessionPorts.MediaKeyEventDispatchedListener;
import adapter.media.MediaSessionPorts.MediaKeyEventSessionChangedListener;
import adapter.media.MediaSessionPorts.MediaKeyListener;
import adapter.media.MediaSessionPorts.PlayerConfig;
import adapter.media.MediaSessionPorts.Remote;
import adapter.media.MediaSessionPorts.RemoteFailure;
import adapter.media.MediaSessionPorts.RemoteSessionCallback;
import adapter.media.MediaSessionPorts.Session2TokensListener;
import adapter.media.MediaSessionPorts.SessionBinders;
import adapter.media.MediaSessionPorts.SessionCallback;
import adapter.media.MediaSessionPorts.VolumeKeyLongPressListener;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.IntConsumer;

final class MediaSessionCore implements PlayerStateMonitor.Listener {
    static final String TAG = "MediaSessionService";

    /** Log levels of Host.log (hilog numbering, as AdapterLog). */
    static final int DEBUG = 3;
    static final int INFO = 4;
    static final int WARN = 5;
    static final int ERROR = 6;

    /**
     * Package reported for "asSystemService" events.  AOSP reports its own
     * context's package, which is system_server's "android", with SYSTEM_UID:
     * the session is told the key came from the system, not from an app.
     */
    static final String SYSTEM_PACKAGE_NAME = "android";

    static final int WAKELOCK_TIMEOUT = 5000;
    static final int MEDIA_KEY_LISTENER_TIMEOUT = 1000;
    static final int SESSION_CREATION_LIMIT_PER_UID = 100;

    /** Everything platform side.  MediaSessionServiceAdapter.AndroidHost implements it. */
    interface Host {
        // identity
        int callingUid();
        int callingPid();
        int myPid();
        int currentUserId();
        /** userId -> its full (parent) user id, for every user the device has. */
        Map<Integer, Integer> userToFullUser();
        /** PackageManager.getPackageUidAsUser; -1 when not installed. */
        int packageUid(String packageName, int userId);
        String[] packagesForUid(int uid);
        /** PackageManagerInternal.filterAppAccess, negated. */
        boolean packageVisibleToCaller(String packageName);
        /** Context.checkPermission(permission, pid, uid) == GRANTED. */
        boolean checkPermission(String permission, int pid, int uid);
        /** NotificationManager.hasEnabledNotificationListener(packageName, user). */
        boolean hasEnabledNotificationListener(String packageName, int userId);
        boolean isUserSetupComplete();
        boolean hasFeatureLeanback();
        boolean hasFeatureDesktop();
        int targetSdkVersion();
        /** The failure of a pure system gate: logs [SYSTEM], returns AOSP's exception. */
        SecurityException systemOnly(String method, String aospMessage);

        // scheduling (AOSP: Handlers on the service / SessionRecordThread loopers)
        void post(Runnable r);
        void postDelayed(Runnable r, long delayMs);
        void removeCallbacks(Runnable r);
        long elapsedRealtime();

        // binders
        SessionBinders createBinders(SessionRecordCore.RecordRef ref,
                String controllerPackageName, int ownerUid);
        /** An android.os.ResultReceiver whose onReceiveResult calls onResult. */
        Object newResultReceiver(IntConsumer onResult);

        // payload inspection
        Object copyBundle(Object bundle);
        int playbackStateCode(Object state);
        boolean playbackStateIsActive(Object state);
        long playbackStatePosition(Object state);
        float playbackStateSpeed(Object state);
        long playbackStateLastPositionUpdateTime(Object state);
        Object playbackStateWithPosition(Object state, long position, long updateTime);
        Object defaultAudioAttributes();
        int volumeControlStream(Object audioAttributes);

        // audio (AOSP: AudioSystem / AudioManager.*ForUid, see design doc D6)
        boolean isStreamActive(int stream);
        int streamMaxVolume(int stream);
        int streamVolume(int stream);
        void adjustSuggestedStreamVolume(int suggestedStream, int direction, int flags);
        void adjustStreamVolume(int stream, int direction, int flags);
        void setStreamVolume(int stream, int index, int flags);

        // media button receivers
        int pendingIntentComponentType(Object pendingIntent);
        Object resolvePendingIntentComponent(Object pendingIntent, int componentType);
        String componentPackage(Object componentName);
        int componentNameLength(Object componentName);
        /** MediaSessionRecord.componentNameExists: resolves as a broadcast receiver. */
        boolean isBroadcastReceiverComponent(Object componentName, int userId);
        boolean sendMediaButtonToPendingIntent(Object pendingIntent, Key key,
                String reportedPackageName, int resultCode, IntConsumer finished);
        boolean sendMediaButtonToComponent(Object componentName, int componentType, int userId,
                Key key, String reportedPackageName);

        // key handling side effects
        void acquireWakeLock();
        void releaseWakeLock();
        void startVoiceInput(boolean needWakeLock);

        // logging
        void log(int level, String tag, String msg);
        void logError(String tag, String msg, Throwable t);
        /** One [NO-EQUIV] line per key per process. */
        void noEquivOnce(String key, String msg);
    }

    private final Host mHost;
    private final Object mLock = new Object();
    // userId -> full user id (SparseIntArray in AOSP)
    private final Map<Integer, Integer> mFullUserIds = new HashMap<>();
    // full user id -> record (SparseArray, key order)
    private final Map<Integer, FullUserRecord> mUserRecords = new TreeMap<>();
    private final ArrayList<SessionsListenerRecord> mSessionsListeners = new ArrayList<>();
    private final List<Session2TokensListenerRecord> mSession2TokensListenerRecords =
            new ArrayList<>();
    private final List<SessionsListenerForPackageRecord> mSessionsListenerForPackageRecords =
            new ArrayList<>();
    // uid -> user engaged sessions (usage logging / FGS), see design doc D11
    private final Map<Integer, Set<SessionRecordCore>> mUserEngagedSessionsForUsageLogging =
            new HashMap<>();
    private final Map<Integer, Set<SessionRecordCore>> mUserEngagedSessionsForFgs =
            new HashMap<>();
    private FullUserRecord mCurrentFullUserRecord;
    private SessionRecordCore mGlobalPrioritySession;
    private final PlayerStateMonitor mAudioPlayerStateMonitor;
    private final CallbackList<RemoteSessionCallback> mRemoteVolumeControllers =
            new CallbackList<>();
    private final boolean mHasFeatureLeanback;
    private final boolean mHasFeatureDesktop;
    private final KeyEventHandler mMediaKeyEventHandler =
            new KeyEventHandler(KeyEventHandler.KEY_TYPE_MEDIA);
    private final KeyEventHandler mVolumeKeyEventHandler =
            new KeyEventHandler(KeyEventHandler.KEY_TYPE_VOLUME);
    private final KeyEventWakeLockReceiver mKeyEventReceiver = new KeyEventWakeLockReceiver();
    private final Map<Object, Runnable> mPendingPushes = new HashMap<>();

    /**
     * onStart(): the monitor (filter_session_audio_playback_by_usage ENABLED:
     * {@code ignoredAudioUsages} are AOSP's IGNORED_AUDIO_USAGE_TYPES_FOR_
     * PLAYBACK_TRACKING) and the users.
     */
    MediaSessionCore(Host host, Set<Integer> ignoredAudioUsages) {
        mHost = host;
        mAudioPlayerStateMonitor = new PlayerStateMonitor(ignoredAudioUsages);
        mAudioPlayerStateMonitor.registerListener(this, host::post);
        mHasFeatureLeanback = host.hasFeatureLeanback();
        mHasFeatureDesktop = host.hasFeatureDesktop();
        updateUser();
    }

    Host host() {
        return mHost;
    }

    PlayerStateMonitor playerStateMonitor() {
        return mAudioPlayerStateMonitor;
    }

    /** The AudioPlayerStateMonitor listener registered in onStart. */
    @Override
    public void onAudioPlayerActiveStateChanged(PlayerConfig config, boolean isRemoved) {
        if (config.playerType == C.PLAYER_TYPE_JAM_SOUNDPOOL) {
            return;
        }
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(C.userIdOf(config.clientUid));
            if (user != null) {
                user.mPriorityStack.updateMediaButtonSessionIfNeeded();
            }
        }
    }

    // ==================================================================
    // Service internals
    // ==================================================================

    private boolean isGlobalPriorityActiveLocked() {
        return mGlobalPrioritySession != null && mGlobalPrioritySession.isActive();
    }

    void onSessionActiveStateChanged(SessionRecordCore record, Object playbackState) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            if (user == null) {
                mHost.log(WARN, TAG, "Unknown session updated. Ignoring.");
                return;
            }
            if (record.isSystemPriority()) {
                user.pushAddressedPlayerChangedLocked();
                mHost.post(this::notifyGlobalPrioritySessionActiveChanged);
            } else {
                if (!user.mPriorityStack.contains(record)) {
                    mHost.log(WARN, TAG, "Unknown session updated. Ignoring.");
                    return;
                }
                user.mPriorityStack.onSessionActiveStateChanged(record);
            }
            boolean isUserEngaged = playbackState != null
                    && mHost.playbackStateIsActive(playbackState);
            mHost.log(DEBUG, TAG, "onSessionActiveStateChanged: record=" + record + " active="
                    + record.isActive());
            reportMediaInteractionEvent(record, isUserEngaged);
            postSessionsChanged(record);
        }
    }

    /** Only media1 sessions become the global priority session. */
    void setGlobalPrioritySession(SessionRecordCore record) {
        boolean globalPrioritySessionActiveChanged = false;
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            if (mGlobalPrioritySession != record) {
                mHost.log(DEBUG, TAG, "Global priority session is changed from "
                        + mGlobalPrioritySession + " to " + record);
                globalPrioritySessionActiveChanged =
                        (mGlobalPrioritySession == null && record.isActive())
                                || (mGlobalPrioritySession != null
                                        && mGlobalPrioritySession.isActive() != record.isActive());
                mGlobalPrioritySession = record;
                if (user != null && user.mPriorityStack.contains(record)) {
                    // The global priority session is handled separately.
                    user.mPriorityStack.removeSession(record);
                }
            }
        }
        if (globalPrioritySessionActiveChanged) {
            mHost.post(this::notifyGlobalPrioritySessionActiveChanged);
        }
    }

    boolean isGlobalPrioritySessionActive() {
        synchronized (mLock) {
            return isGlobalPriorityActiveLocked();
        }
    }

    private void notifyGlobalPrioritySessionActiveChanged() {
        synchronized (mLock) {
            boolean isGlobalPriorityActive = isGlobalPriorityActiveLocked();
            for (Set<SessionRecordCore> records : mUserEngagedSessionsForFgs.values()) {
                for (SessionRecordCore record : records) {
                    record.onGlobalPrioritySessionActiveChanged(isGlobalPriorityActive);
                }
            }
        }
    }

    private List<SessionRecordCore> getActiveSessionsLocked(int userId) {
        List<SessionRecordCore> records = new ArrayList<>();
        if (userId == C.USER_ALL) {
            for (FullUserRecord user : mUserRecords.values()) {
                records.addAll(user.mPriorityStack.getActiveSessions(userId));
            }
        } else {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "getSessions failed. Unknown user " + userId);
                return records;
            }
            records.addAll(user.mPriorityStack.getActiveSessions(userId));
        }
        // Return the global priority session first whenever it's asked.
        if (isGlobalPriorityActiveLocked()
                && (userId == C.USER_ALL || userId == mGlobalPrioritySession.getUserId())) {
            records.add(0, mGlobalPrioritySession);
        }
        return records;
    }

    /** Tells the remote volume controllers that an active remote session's volume changed. */
    void notifyRemoteVolumeChanged(int flags, SessionRecordCore session) {
        if (!session.isActive()) {
            return;
        }
        synchronized (mLock) {
            Object token = session.getSessionToken();
            for (RemoteSessionCallback cb : mRemoteVolumeControllers.snapshot()) {
                try {
                    cb.onVolumeChanged(token, flags);
                } catch (RemoteFailure e) {
                    mHost.log(WARN, TAG, "Error sending volume change. " + e);
                }
            }
        }
    }

    void onSessionPlaybackStateChanged(SessionRecordCore record, boolean shouldUpdatePriority,
            Object playbackState) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            if (user == null || !user.mPriorityStack.contains(record)) {
                mHost.log(DEBUG, TAG, "Unknown session changed playback state. Ignoring.");
                return;
            }
            user.mPriorityStack.onPlaybackStateChanged(record, shouldUpdatePriority);
            boolean isUserEngaged = playbackState != null
                    && mHost.playbackStateIsActive(playbackState);
            reportMediaInteractionEvent(record, isUserEngaged);
        }
    }

    void onSessionPlaybackTypeChanged(SessionRecordCore record) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            if (user == null || !user.mPriorityStack.contains(record)) {
                mHost.log(DEBUG, TAG, "Unknown session changed playback type. Ignoring.");
                return;
            }
            pushRemoteVolumeUpdateLocked(record.getUserId());
        }
    }

    /** enforcePhoneStatePermission: FLAG_EXCLUSIVE_GLOBAL_PRIORITY needs MODIFY_PHONE_STATE. */
    void enforcePhoneStatePermission(int pid, int uid) {
        if (!mHost.checkPermission(C.MODIFY_PHONE_STATE, pid, uid)) {
            throw mHost.systemOnly("ISession.setFlags(FLAG_EXCLUSIVE_GLOBAL_PRIORITY)",
                    "Must hold the MODIFY_PHONE_STATE permission.");
        }
    }

    /** Owner callback died, or the session asked to be destroyed. */
    void onSessionDied(SessionRecordCore session) {
        synchronized (mLock) {
            destroySessionLocked(session);
        }
    }

    private void updateUser() {
        synchronized (mLock) {
            mFullUserIds.clear();
            for (Map.Entry<Integer, Integer> e : mHost.userToFullUser().entrySet()) {
                int user = e.getKey();
                int parent = e.getValue();
                mFullUserIds.put(user, parent);
                if (user == parent && mUserRecords.get(user) == null) {
                    mUserRecords.put(user, new FullUserRecord(user));
                }
            }
            // Ensure that the current full user exists.
            int currentFullUserId = mHost.currentUserId();
            mCurrentFullUserRecord = mUserRecords.get(currentFullUserId);
            if (mCurrentFullUserRecord == null) {
                mHost.log(WARN, TAG, "Cannot find FullUserInfo for the current user "
                        + currentFullUserId);
                mCurrentFullUserRecord = new FullUserRecord(currentFullUserId);
                mUserRecords.put(currentFullUserId, mCurrentFullUserRecord);
            }
            mFullUserIds.put(currentFullUserId, currentFullUserId);
        }
    }

    /**
     * Re-checks every listener's authorization (AOSP: on
     * ACTION_NOTIFICATION_LISTENER_ENABLED_CHANGED).  Listener access never
     * changes on this device (design doc D8), so nothing calls it at runtime;
     * kept for parity and exercised by the host test.
     */
    void updateActiveSessionListeners() {
        synchronized (mLock) {
            for (int i = mSessionsListeners.size() - 1; i >= 0; i--) {
                SessionsListenerRecord listener = mSessionsListeners.get(i);
                try {
                    enforceMediaPermissions(listener.componentPackageName, listener.pid,
                            listener.uid, listener.userId);
                } catch (SecurityException e) {
                    mHost.log(INFO, TAG, "ActiveSessionsListener " + listener.componentPackageName
                            + " is no longer authorized. Disconnecting.");
                    mSessionsListeners.remove(i);
                    try {
                        listener.listener.onActiveSessionsChanged(new ArrayList<>());
                    } catch (RemoteFailure e1) {
                        // ignore (AOSP)
                    }
                }
            }
        }
    }

    /**
     * Removing a session: from its user and the priority stack; clear the
     * global priority session; unlink the owner's death; final cleanup (close).
     */
    private void destroySessionLocked(SessionRecordCore session) {
        if (session.isClosed()) {
            mHost.log(WARN, TAG, "Destroying already destroyed session. Ignoring.");
            return;
        }
        FullUserRecord user = getFullUserRecordLocked(session.getUserId());
        if (user != null) {
            final int uid = session.getUid();
            final int sessionCount = user.mUidToSessionCount.getOrDefault(uid, 0);
            if (sessionCount <= 0) {
                mHost.log(WARN, TAG, "destroySessionLocked: sessionCount should be positive. "
                        + "sessionCount=" + sessionCount);
            } else {
                user.mUidToSessionCount.put(uid, sessionCount - 1);
            }
        }
        if (mGlobalPrioritySession == session) {
            mGlobalPrioritySession = null;
            if (session.isActive()) {
                if (user != null) {
                    user.pushAddressedPlayerChangedLocked();
                }
                mHost.post(this::notifyGlobalPrioritySessionActiveChanged);
            }
        } else {
            if (user != null) {
                user.mPriorityStack.removeSession(session);
            }
        }
        session.close();
        mHost.log(DEBUG, TAG, "destroySessionLocked: record=" + session);
        reportMediaInteractionEvent(session, /* userEngaged= */ false);
        postSessionsChanged(session);
    }

    void onSessionUserEngagementStateChange(SessionRecordCore record, boolean isUserEngaged) {
        if (isUserEngaged) {
            addUserEngagedSession(record);
        } else {
            removeUserEngagedSession(record);
        }
        // setFgsActive/InactiveIfSessionIsLinkedToNotification: AOSP matches the
        // session against media notifications seen by its system
        // NotificationListener and tells ActivityManagerInternal.  No app can
        // run that listener, so no session is ever linked (design doc D11).
        mHost.noEquivOnce("fgsMedia", "ActivityManagerInternal.notify(In)ActiveMedia"
                + "ForegroundService: no system notification listener in an app process");
    }

    private void addUserEngagedSession(SessionRecordCore record) {
        synchronized (mLock) {
            mUserEngagedSessionsForFgs.computeIfAbsent(record.getUid(), k -> new HashSet<>())
                    .add(record);
        }
    }

    private void removeUserEngagedSession(SessionRecordCore record) {
        synchronized (mLock) {
            int uid = record.getUid();
            Set<SessionRecordCore> set = mUserEngagedSessionsForFgs.get(uid);
            if (set == null) {
                return;
            }
            set.remove(record);
            if (set.isEmpty()) {
                mUserEngagedSessionsForFgs.remove(uid);
            }
        }
    }

    int userEngagedFgsCountForTest(int uid) {
        synchronized (mLock) {
            Set<SessionRecordCore> set = mUserEngagedSessionsForFgs.get(uid);
            return set == null ? 0 : set.size();
        }
    }

    private void reportMediaInteractionEvent(SessionRecordCore record, boolean userEngaged) {
        int sessionUid = record.getUid();
        if (userEngaged) {
            if (!mUserEngagedSessionsForUsageLogging.containsKey(sessionUid)) {
                mUserEngagedSessionsForUsageLogging.put(sessionUid, new HashSet<>());
                reportUserInteractionEvent("start");
            }
            mUserEngagedSessionsForUsageLogging.get(sessionUid).add(record);
        } else if (mUserEngagedSessionsForUsageLogging.containsKey(sessionUid)) {
            mUserEngagedSessionsForUsageLogging.get(sessionUid).remove(record);
            if (mUserEngagedSessionsForUsageLogging.get(sessionUid).isEmpty()) {
                reportUserInteractionEvent("stop");
                mUserEngagedSessionsForUsageLogging.remove(sessionUid);
            }
        }
    }

    private void reportUserInteractionEvent(String action) {
        mHost.noEquivOnce("usageStats", "UsageStatsManagerInternal.reportUserInteractionEvent"
                + "(android.media, " + action + "): no app-process counterpart");
    }

    /**
     * tempAllowlistTargetPkgIfPossible.  The caller's package must belong to
     * the caller's uid (IllegalArgumentException otherwise, as AOSP).  The
     * allowlist itself is only for a different target uid; in the app process
     * the target is normally this same uid, and then AOSP does nothing more.
     */
    void tempAllowlistTargetPkgIfPossible(int targetUid, String targetPackage, int callingPid,
            int callingUid, String callingPackage, String reason) {
        enforcePackageName(callingPackage, callingUid);
        if (targetUid != callingUid) {
            // ActivityManagerInternal.canAllowWhileInUsePermissionInFgs /
            // canStartForegroundService / tempAllowWhileInUsePermissionInFgs and
            // PowerExemptionManager.addToTemporaryAllowList need system privileges.
            mHost.noEquivOnce("tempAllowlist", "tempAllowlistTargetPkgIfPossible(" + targetPackage
                    + ", " + reason + "): ActivityManagerInternal FGS allowlisting has no "
                    + "app-process counterpart; no allowlist granted");
        }
    }

    /**
     * enforceMediaPermissions: STATUS_BAR_SERVICE, MEDIA_CONTENT_CONTROL, or an
     * enabled notification listener of {@code packageName} for the caller's user.
     */
    private void enforceMediaPermissions(String packageName, int pid, int uid,
            int resolvedUserId) {
        if (hasStatusBarServicePermission(pid, uid)) return;
        if (hasMediaControlPermission(pid, uid)) return;
        if (packageName == null || !hasEnabledNotificationListener(packageName,
                C.userIdOf(uid), resolvedUserId)) {
            throw mHost.systemOnly("media session control (MEDIA_CONTENT_CONTROL / "
                    + "enabled notification listener)", "Missing permission to control media.");
        }
    }

    private boolean hasStatusBarServicePermission(int pid, int uid) {
        return mHost.checkPermission(C.STATUS_BAR_SERVICE, pid, uid);
    }

    private void enforceStatusBarServicePermission(String action, int pid, int uid) {
        if (!hasStatusBarServicePermission(pid, uid)) {
            throw mHost.systemOnly("ISessionManager (" + action + ")",
                    "Only System UI and Settings may " + action);
        }
    }

    private boolean hasMediaControlPermission(int pid, int uid) {
        // system_server itself has no MEDIA_CONTENT_CONTROL, hence the uid check.
        return uid == C.SYSTEM_UID || mHost.checkPermission(C.MEDIA_CONTENT_CONTROL, pid, uid);
    }

    private boolean hasPermissionToRegisterSessionForOthers(int pid, int uid) {
        return uid == C.SYSTEM_UID
                || mHost.checkPermission(C.OVERRIDE_MEDIA_SESSION_OWNER, pid, uid);
    }

    /** Enabled listeners only act for the user they run as. */
    private boolean hasEnabledNotificationListener(String packageName, int callerUserId,
            int forUserId) {
        if (callerUserId != forUserId) {
            return false;
        }
        return mHost.hasEnabledNotificationListener(packageName, callerUserId);
    }

    /**
     * createSessionInternal: link the owner's callback to death (record
     * constructor), add to the priority stack and the user, announce.
     */
    private SessionRecordCore createSessionInternal(int callerPid, int callerUid, int userId,
            String callerPackageName, String overridePackageName, SessionCallback cb,
            String tag, Object sessionInfo) {
        synchronized (mLock) {
            // mCustomMediaSessionPolicyProvider is always null here (D10): policies 0.
            int policies = 0;
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "Request from invalid user: " + userId + ", pkg="
                        + callerPackageName);
                throw new RuntimeException("Session request from invalid user.");
            }
            final int sessionCount = user.mUidToSessionCount.getOrDefault(callerUid, 0);
            if (sessionCount >= SESSION_CREATION_LIMIT_PER_UID
                    && !hasMediaControlPermission(callerPid, callerUid)) {
                throw new RuntimeException("Created too many sessions. count="
                        + sessionCount + ")");
            }
            final SessionRecordCore session;
            try {
                session = new SessionRecordCore(callerPid, callerUid, userId, callerPackageName,
                        overridePackageName, cb, tag, sessionInfo, this, policies);
            } catch (RemoteFailure e) {
                throw new RuntimeException("Media Session owner died prematurely.", e);
            }
            user.mUidToSessionCount.put(callerUid, sessionCount + 1);
            user.mPriorityStack.addSession(session);
            postSessionsChanged(session);
            return session;
        }
    }

    private int findIndexOfSessionsListenerLocked(ActiveSessionsListener listener) {
        for (int i = mSessionsListeners.size() - 1; i >= 0; i--) {
            if (mSessionsListeners.get(i).listener.binder() == listener.binder()) {
                return i;
            }
        }
        return -1;
    }

    private int findIndexOfSession2TokensListenerLocked(Session2TokensListener listener) {
        for (int i = mSession2TokensListenerRecords.size() - 1; i >= 0; i--) {
            if (mSession2TokensListenerRecords.get(i).listener.binder() == listener.binder()) {
                return i;
            }
        }
        return -1;
    }

    private int findIndexOfSessionsChangedForPackageListenerLocked(
            ActiveSessionsListener listener) {
        for (int i = mSessionsListenerForPackageRecords.size() - 1; i >= 0; i--) {
            if (mSessionsListenerForPackageRecords.get(i).listener.binder()
                    == listener.binder()) {
                return i;
            }
        }
        return -1;
    }

    private void pushSession1Changed(int userId) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "pushSession1ChangedOnHandler failed. No user with id="
                        + userId);
                return;
            }
            List<SessionRecordCore> records = getActiveSessionsLocked(userId);
            ArrayList<Object> tokens = new ArrayList<>();
            for (SessionRecordCore r : records) {
                tokens.add(r.getSessionToken());
            }
            pushRemoteVolumeUpdateLocked(userId);
            for (int i = mSessionsListeners.size() - 1; i >= 0; i--) {
                SessionsListenerRecord record = mSessionsListeners.get(i);
                if (record.userId == C.USER_ALL || record.userId == userId) {
                    try {
                        record.listener.onActiveSessionsChanged(tokens);
                    } catch (RemoteFailure e) {
                        mHost.log(WARN, TAG, "Dead ActiveSessionsListener in pushSessionsChanged,"
                                + " removing " + e);
                        mSessionsListeners.remove(i);
                    }
                }
            }
        }
    }

    private void pushSessionForPackageChanged(int userId, String packageNameFilter) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "pushSessionForPackageChanged failed. No user with id="
                        + userId);
                return;
            }
            List<SessionRecordCore> records = getActiveSessionsLocked(userId);
            List<Object> tokens = new ArrayList<>();
            for (SessionRecordCore currRecord : records) {
                if (currRecord.getOwnerPackageName().equals(packageNameFilter)) {
                    tokens.add(currRecord.getSessionToken());
                }
            }
            for (int i = mSessionsListenerForPackageRecords.size() - 1; i >= 0; i--) {
                SessionsListenerForPackageRecord record = mSessionsListenerForPackageRecords.get(i);
                if (record.packageName.equals(packageNameFilter)
                        && (record.userId == C.USER_ALL || record.userId == userId)) {
                    try {
                        record.listener.onActiveSessionsChanged(tokens);
                    } catch (RemoteFailure e) {
                        mHost.log(WARN, TAG, "Dead ActiveSessionsListener in "
                                + "pushSessionChangedForPackage, removing " + e);
                        mSessionsListenerForPackageRecords.remove(i);
                    }
                }
            }
        }
    }

    private void pushRemoteVolumeUpdateLocked(int userId) {
        FullUserRecord user = getFullUserRecordLocked(userId);
        if (user == null) {
            mHost.log(WARN, TAG, "pushRemoteVolumeUpdateLocked failed. No user with id=" + userId);
            return;
        }
        SessionRecordCore record = user.mPriorityStack.getDefaultRemoteSession(userId);
        Object token = record == null ? null : record.getSessionToken();
        for (RemoteSessionCallback cb : mRemoteVolumeControllers.snapshot()) {
            try {
                cb.onSessionChanged(token);
            } catch (RemoteFailure e) {
                mHost.log(WARN, TAG, "Error sending default remote volume. " + e);
            }
        }
    }

    /** The media button receiver of {@code record} changed. */
    void onMediaButtonReceiverChanged(SessionRecordCore record) {
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            SessionRecordCore mediaButtonSession = user.mPriorityStack.getMediaButtonSession();
            if (record == mediaButtonSession) {
                user.rememberMediaButtonReceiverLocked(mediaButtonSession);
            }
        }
    }

    private String getCallingPackageName(int uid) {
        String[] packages = mHost.packagesForUid(uid);
        if (packages != null && packages.length > 0) {
            return packages[0];
        }
        return "";
    }

    private void dispatchVolumeKeyLongPressLocked(Key keyEvent) {
        if (mCurrentFullUserRecord.mOnVolumeKeyLongPressListener == null) {
            return;
        }
        try {
            mCurrentFullUserRecord.mOnVolumeKeyLongPressListener.onVolumeKeyLongPress(keyEvent);
        } catch (RemoteFailure e) {
            mHost.log(WARN, TAG, "Failed to send " + keyEvent.describe()
                    + " to volume key long-press listener");
        }
    }

    private FullUserRecord getFullUserRecordLocked(int userId) {
        Integer fullUserId = mFullUserIds.get(userId);
        if (fullUserId == null || fullUserId < 0) {
            return null;
        }
        return mUserRecords.get(fullUserId);
    }

    private SessionRecordCore getMediaSessionRecordLocked(Object sessionToken, int tokenUid) {
        FullUserRecord user = getFullUserRecordLocked(C.userIdOf(tokenUid));
        if (user != null) {
            return user.mPriorityStack.getMediaSessionRecord(sessionToken);
        }
        return null;
    }

    /** MessageHandler.postSessionsChanged: replaces a pending push for the same key. */
    private void postSessionsChanged(SessionRecordCore record) {
        final int userId = record.getUserId();
        postReplacing("sessions1:" + userId, () -> pushSession1Changed(userId));
        final String pkg = record.getOwnerPackageName();
        postReplacing(Collections.unmodifiableList(java.util.Arrays.asList(userId, pkg)),
                () -> pushSessionForPackageChanged(userId, pkg));
    }

    private void postReplacing(Object key, Runnable work) {
        Runnable r;
        synchronized (mPendingPushes) {
            Runnable old = mPendingPushes.remove(key);
            if (old != null) {
                mHost.removeCallbacks(old);
            }
            r = new Runnable() {
                @Override
                public void run() {
                    synchronized (mPendingPushes) {
                        if (mPendingPushes.get(key) == this) {
                            mPendingPushes.remove(key);
                        }
                    }
                    work.run();
                }
            };
            mPendingPushes.put(key, r);
        }
        mHost.post(r);
    }

    // ==================================================================
    // FullUserRecord and listener records
    // ==================================================================

    /** A full user and its profiles: one priority stack, one media button session. */
    final class FullUserRecord implements SessionPriorityStack.OnMediaButtonSessionChangedListener {
        final int mFullUserId;
        final SessionPriorityStack mPriorityStack;
        final Map<Object, OnMediaKeyEventDispatchedListenerRecord>
                mOnMediaKeyEventDispatchedListeners = new LinkedHashMap<>();
        final Map<Object, OnMediaKeyEventSessionChangedListenerRecord>
                mOnMediaKeyEventSessionChangedListeners = new LinkedHashMap<>();
        final Map<Integer, Integer> mUidToSessionCount = new HashMap<>();
        // Process-local; AOSP persists it in Settings.Secure "media_button_receiver" (D5).
        SessionRecordCore.ButtonReceiverHolder mLastMediaButtonReceiverHolder;
        VolumeKeyLongPressListener mOnVolumeKeyLongPressListener;
        int mOnVolumeKeyLongPressListenerUid;
        MediaKeyListener mOnMediaKeyListener;
        int mOnMediaKeyListenerUid;

        FullUserRecord(int fullUserId) {
            mFullUserId = fullUserId;
            mPriorityStack = new SessionPriorityStack(mAudioPlayerStateMonitor, this);
        }

        void destroySessionsForUserLocked(int userId) {
            for (SessionRecordCore session : mPriorityStack.getPriorityList(false, userId)) {
                destroySessionLocked(session);
            }
        }

        void addOnMediaKeyEventDispatchedListenerLocked(MediaKeyEventDispatchedListener listener,
                int uid) {
            Object cbBinder = listener.binder();
            OnMediaKeyEventDispatchedListenerRecord cr =
                    new OnMediaKeyEventDispatchedListenerRecord(listener, uid);
            mOnMediaKeyEventDispatchedListeners.put(cbBinder, cr);
            try {
                listener.linkToDeath(cr.death);
            } catch (RemoteFailure e) {
                mHost.log(WARN, TAG, "Failed to add listener " + e);
                mOnMediaKeyEventDispatchedListeners.remove(cbBinder);
            }
        }

        void removeOnMediaKeyEventDispatchedListenerLocked(
                MediaKeyEventDispatchedListener listener) {
            OnMediaKeyEventDispatchedListenerRecord cr =
                    mOnMediaKeyEventDispatchedListeners.remove(listener.binder());
            if (cr != null) {
                cr.callback.unlinkToDeath(cr.death);
            }
        }

        void addOnMediaKeyEventSessionChangedListenerLocked(
                MediaKeyEventSessionChangedListener listener, int uid) {
            Object cbBinder = listener.binder();
            OnMediaKeyEventSessionChangedListenerRecord cr =
                    new OnMediaKeyEventSessionChangedListenerRecord(listener, uid);
            mOnMediaKeyEventSessionChangedListeners.put(cbBinder, cr);
            try {
                listener.linkToDeath(cr.death);
            } catch (RemoteFailure e) {
                mHost.log(WARN, TAG, "Failed to add listener " + e);
                mOnMediaKeyEventSessionChangedListeners.remove(cbBinder);
            }
        }

        void removeOnMediaKeyEventSessionChangedListener(
                MediaKeyEventSessionChangedListener listener) {
            OnMediaKeyEventSessionChangedListenerRecord cr =
                    mOnMediaKeyEventSessionChangedListeners.remove(listener.binder());
            if (cr != null) {
                cr.callback.unlinkToDeath(cr.death);
            }
        }

        @Override
        public void onMediaButtonSessionChanged(SessionRecordCore oldMediaButtonSession,
                SessionRecordCore newMediaButtonSession) {
            mHost.log(DEBUG, TAG, "Media button session is changed to " + newMediaButtonSession);
            synchronized (mLock) {
                if (oldMediaButtonSession != null) {
                    postSessionsChanged(oldMediaButtonSession);
                }
                if (newMediaButtonSession != null) {
                    rememberMediaButtonReceiverLocked(newMediaButtonSession);
                    postSessionsChanged(newMediaButtonSession);
                }
                pushAddressedPlayerChangedLocked();
            }
        }

        void rememberMediaButtonReceiverLocked(SessionRecordCore record) {
            mLastMediaButtonReceiverHolder = record.getMediaButtonReceiver();
        }

        private void pushAddressedPlayerChangedLocked(MediaKeyEventSessionChangedListener cb) {
            try {
                SessionRecordCore mediaButtonSession = getMediaButtonSessionLocked();
                if (mediaButtonSession != null) {
                    cb.onMediaKeyEventSessionChanged(mediaButtonSession.getPackageName(),
                            mediaButtonSession.getSessionToken());
                } else if (mCurrentFullUserRecord.mLastMediaButtonReceiverHolder != null) {
                    String packageName =
                            mCurrentFullUserRecord.mLastMediaButtonReceiverHolder.getPackageName();
                    cb.onMediaKeyEventSessionChanged(packageName, null);
                } else {
                    cb.onMediaKeyEventSessionChanged("", null);
                }
            } catch (RemoteFailure e) {
                mHost.log(WARN, TAG, "Failed to pushAddressedPlayerChangedLocked " + e);
            }
        }

        void pushAddressedPlayerChangedLocked() {
            for (OnMediaKeyEventSessionChangedListenerRecord cr
                    : new ArrayList<>(mOnMediaKeyEventSessionChangedListeners.values())) {
                pushAddressedPlayerChangedLocked(cr.callback);
            }
        }

        SessionRecordCore getMediaButtonSessionLocked() {
            return isGlobalPriorityActiveLocked()
                    ? mGlobalPrioritySession : mPriorityStack.getMediaButtonSession();
        }

        final class OnMediaKeyEventDispatchedListenerRecord {
            final MediaKeyEventDispatchedListener callback;
            final int uid;
            final Runnable death = this::binderDied;

            OnMediaKeyEventDispatchedListenerRecord(MediaKeyEventDispatchedListener callback,
                    int uid) {
                this.callback = callback;
                this.uid = uid;
            }

            void binderDied() {
                synchronized (mLock) {
                    mOnMediaKeyEventDispatchedListeners.remove(callback.binder());
                }
            }
        }

        final class OnMediaKeyEventSessionChangedListenerRecord {
            final MediaKeyEventSessionChangedListener callback;
            final int uid;
            final Runnable death = this::binderDied;

            OnMediaKeyEventSessionChangedListenerRecord(
                    MediaKeyEventSessionChangedListener callback, int uid) {
                this.callback = callback;
                this.uid = uid;
            }

            void binderDied() {
                synchronized (mLock) {
                    mOnMediaKeyEventSessionChangedListeners.remove(callback.binder());
                }
            }
        }
    }

    final class SessionsListenerRecord {
        final ActiveSessionsListener listener;
        final String componentPackageName;
        final int userId;
        final int pid;
        final int uid;
        final Runnable death = this::binderDied;

        SessionsListenerRecord(ActiveSessionsListener listener, String componentPackageName,
                int userId, int pid, int uid) {
            this.listener = listener;
            this.componentPackageName = componentPackageName;
            this.userId = userId;
            this.pid = pid;
            this.uid = uid;
        }

        void binderDied() {
            synchronized (mLock) {
                mSessionsListeners.remove(this);
            }
        }
    }

    /** A same-app listener: no permission, updates for {@code packageName} only. */
    final class SessionsListenerForPackageRecord {
        final ActiveSessionsListener listener;
        final int userId;
        final String packageName;
        final Runnable death = this::binderDied;

        SessionsListenerForPackageRecord(ActiveSessionsListener listener, int userId,
                String packageName) {
            this.listener = listener;
            this.userId = userId;
            this.packageName = packageName;
        }

        void binderDied() {
            synchronized (mLock) {
                mSessionsListenerForPackageRecords.remove(this);
            }
        }
    }

    final class Session2TokensListenerRecord {
        final Session2TokensListener listener;
        final int userId;
        final Runnable death = this::binderDied;

        Session2TokensListenerRecord(Session2TokensListener listener, int userId) {
            this.listener = listener;
            this.userId = userId;
        }

        void binderDied() {
            synchronized (mLock) {
                mSession2TokensListenerRecords.remove(this);
            }
        }
    }

    /** android.os.RemoteCallbackList: keyed by binder, entries dropped on death. */
    final class CallbackList<T extends Remote> {
        private final Map<Object, Entry> mEntries = new LinkedHashMap<>();

        private final class Entry implements Runnable {
            final T callback;

            Entry(T callback) {
                this.callback = callback;
            }

            @Override
            public void run() {
                synchronized (mEntries) {
                    mEntries.remove(callback.binder());
                }
            }
        }

        boolean register(T callback) {
            synchronized (mEntries) {
                unregister(callback);
                Entry e = new Entry(callback);
                try {
                    callback.linkToDeath(e);
                } catch (RemoteFailure ex) {
                    return false;
                }
                mEntries.put(callback.binder(), e);
                return true;
            }
        }

        boolean unregister(T callback) {
            synchronized (mEntries) {
                Entry e = mEntries.remove(callback.binder());
                if (e == null) {
                    return false;
                }
                e.callback.unlinkToDeath(e);
                return true;
            }
        }

        List<T> snapshot() {
            synchronized (mEntries) {
                List<T> out = new ArrayList<>();
                for (Entry e : mEntries.values()) {
                    out.add(e.callback);
                }
                return out;
            }
        }
    }

    // ==================================================================
    // ISessionManager (SessionManagerImpl), method by method
    // ==================================================================

    /** createSession; returns the record (the adapter hands out its ISession). */
    SessionRecordCore createSession(String packageName, String overridePackageName,
            SessionCallback cb, String tag, Object sessionInfo, int userId) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        try {
            enforcePackageName(packageName, uid);
            int resolvedUserId = handleIncomingUser(pid, uid, userId, packageName);
            if (cb == null) {
                throw new IllegalArgumentException("Controller callback cannot be null");
            }
            if (overridePackageName != null
                    && !packageName.equals(overridePackageName)
                    && !hasPermissionToRegisterSessionForOthers(pid, uid)) {
                throw mHost.systemOnly("ISessionManager.createSession(overridePackageName)",
                        "OVERRIDE_MEDIA_SESSION_OWNER is required for "
                                + "registering media session for other applications");
            }
            SessionRecordCore session = createSessionInternal(pid, uid, resolvedUserId,
                    packageName, overridePackageName, cb, tag, sessionInfo);
            if (session == null) {
                throw new IllegalStateException("Failed to create a new session record");
            }
            if (session.getSessionBinder() == null) {
                throw new IllegalStateException("Invalid session record");
            }
            return session;
        } catch (RuntimeException e) {
            mHost.log(WARN, TAG, "Exception in creating a new session: " + e);
            throw e;
        }
    }

    /**
     * getSessions: the ACTIVE sessions of the resolved user in priority order.
     * A same-app {@code packageNameFilter} needs no permission; otherwise
     * verifySessionsRequest.
     */
    List<Object> getSessions(String componentPackageName, int userId, String packageNameFilter) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        int resolvedUserId;
        if (isSameApp(packageNameFilter, uid)) {
            resolvedUserId = handleIncomingUser(pid, uid, userId, packageNameFilter);
        } else {
            resolvedUserId = verifySessionsRequest(componentPackageName, userId, pid, uid);
        }
        ArrayList<Object> tokens = new ArrayList<>();
        synchronized (mLock) {
            for (SessionRecordCore record : getActiveSessionsLocked(resolvedUserId)) {
                if (packageNameFilter == null
                        || packageNameFilter.equals(record.getOwnerPackageName())) {
                    tokens.add(record.getSessionToken());
                }
            }
        }
        return tokens;
    }

    Object getMediaKeyEventSession(String packageName) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        enforcePackageName(packageName, uid);
        enforceMediaPermissions(packageName, pid, uid, userId);
        SessionRecordCore record;
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "No matching user record to get the media key event "
                        + "session, userId=" + userId);
                return null;
            }
            record = user.getMediaButtonSessionLocked();
        }
        return record != null ? record.getSessionToken() : null;
    }

    String getMediaKeyEventSessionPackageName(String packageName) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        enforcePackageName(packageName, uid);
        enforceMediaPermissions(packageName, pid, uid, userId);
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null) {
                mHost.log(WARN, TAG, "No matching user record to get the media key event "
                        + "session package , userId=" + userId);
                return "";
            }
            SessionRecordCore record = user.getMediaButtonSessionLocked();
            if (record != null) {
                return record.getPackageName();
            } else if (user.mLastMediaButtonReceiverHolder != null) {
                return user.mLastMediaButtonReceiverHolder.getPackageName();
            }
        }
        return "";
    }

    void addSessionsListener(ActiveSessionsListener listener, String componentPackageName,
            int userId, String packageNameFilter) {
        if (listener == null) {
            mHost.log(WARN, TAG, "addSessionsListener: listener is null, ignoring");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        boolean isSameApp = isSameApp(packageNameFilter, uid);
        int resolvedUserId;
        if (isSameApp) {
            resolvedUserId = handleIncomingUser(pid, uid, userId, packageNameFilter);
        } else {
            resolvedUserId = verifySessionsRequest(componentPackageName, userId, pid, uid);
        }
        synchronized (mLock) {
            // Permissions have already been checked, continue with addition.
            if (packageNameFilter != null) {
                addPackageListener(listener, resolvedUserId, packageNameFilter);
            } else {
                addListener(listener, componentPackageName, resolvedUserId, pid, uid);
            }
        }
    }

    private void addListener(ActiveSessionsListener listener, String componentPackageName,
            int resolvedUserId, int pid, int uid) {
        if (findIndexOfSessionsListenerLocked(listener) != -1) {
            mHost.log(WARN, TAG, "ActiveSessionsListener is already added, ignoring");
            return;
        }
        SessionsListenerRecord record = new SessionsListenerRecord(listener, componentPackageName,
                resolvedUserId, pid, uid);
        try {
            listener.linkToDeath(record.death);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "ActiveSessionsListener is dead, ignoring it", e);
            return;
        }
        mSessionsListeners.add(record);
    }

    private void addPackageListener(ActiveSessionsListener listener, int resolvedUserId,
            String packageName) {
        if (findIndexOfSessionsChangedForPackageListenerLocked(listener) != -1) {
            mHost.log(WARN, TAG, "ActiveSessionsListener is already added, ignoring");
            return;
        }
        SessionsListenerForPackageRecord record = new SessionsListenerForPackageRecord(listener,
                resolvedUserId, packageName);
        try {
            listener.linkToDeath(record.death);
        } catch (RemoteFailure e) {
            mHost.logError(TAG, "ActiveSessionsListener is dead, ignoring it", e);
            return;
        }
        mSessionsListenerForPackageRecords.add(record);
    }

    void removeSessionsListener(ActiveSessionsListener listener) {
        synchronized (mLock) {
            int index = findIndexOfSessionsListenerLocked(listener);
            if (index != -1) {
                SessionsListenerRecord record = mSessionsListeners.remove(index);
                record.listener.unlinkToDeath(record.death);
            }
        }
    }

    void removeSessionsListenerForPackage(ActiveSessionsListener listener) {
        synchronized (mLock) {
            int index = findIndexOfSessionsChangedForPackageListenerLocked(listener);
            if (index != -1) {
                SessionsListenerForPackageRecord record =
                        mSessionsListenerForPackageRecords.remove(index);
                record.listener.unlinkToDeath(record.death);
            }
        }
    }

    int sessionsListenerCountForTest() {
        synchronized (mLock) {
            return mSessionsListeners.size();
        }
    }

    int packageListenerCountForTest() {
        synchronized (mLock) {
            return mSessionsListenerForPackageRecords.size();
        }
    }

    /**
     * addSession2TokensListener.  AOSP 17 does not link this listener to death
     * (it is dropped when a push to it fails); ported as is.  No Session2
     * record exists in an app process (D9), so it is never called back.
     */
    void addSession2TokensListener(Session2TokensListener listener, int userId) {
        if (listener == null) {
            mHost.log(WARN, TAG, "addSession2TokensListener: listener is null, ignoring");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        int resolvedUserId = handleIncomingUser(pid, uid, userId, null);
        synchronized (mLock) {
            if (findIndexOfSession2TokensListenerLocked(listener) >= 0) {
                mHost.log(WARN, TAG, "addSession2TokensListener: listener is already added, "
                        + "ignoring");
                return;
            }
            mSession2TokensListenerRecords.add(
                    new Session2TokensListenerRecord(listener, resolvedUserId));
        }
    }

    void removeSession2TokensListener(Session2TokensListener listener) {
        synchronized (mLock) {
            int index = findIndexOfSession2TokensListenerLocked(listener);
            if (index >= 0) {
                Session2TokensListenerRecord listenerRecord =
                        mSession2TokensListenerRecords.remove(index);
                listenerRecord.listener.unlinkToDeath(listenerRecord.death);
            }
        }
    }

    int session2ListenerCountForTest() {
        synchronized (mLock) {
            return mSession2TokensListenerRecords.size();
        }
    }

    /** dispatchMediaKeyEvent: media key from an app (or, asSystemService, from its window). */
    void dispatchMediaKeyEvent(String packageName, boolean asSystemService, Key keyEvent,
            boolean needWakeLock) {
        if (keyEvent == null || !C.isMediaSessionKey(keyEvent.keyCode())) {
            mHost.log(WARN, TAG, "Attempted to dispatch null or non-media key event.");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        mHost.log(DEBUG, TAG, "dispatchMediaKeyEvent, pkg=" + packageName + " pid=" + pid
                + ", uid=" + uid + ", asSystem=" + asSystemService + ", event="
                + keyEvent.describe());
        if (!mHost.isUserSetupComplete()) {
            // Global media key handling can start activities; not during setup.
            mHost.log(INFO, TAG, "Not dispatching media key event because user "
                    + "setup is in progress.");
            return;
        }
        synchronized (mLock) {
            boolean isGlobalPriorityActive = isGlobalPriorityActiveLocked();
            if (isGlobalPriorityActive && uid != C.SYSTEM_UID) {
                mHost.log(INFO, TAG, "Only the system can dispatch media key event "
                        + "to the global priority session.");
                return;
            }
            if (!isGlobalPriorityActive) {
                if (mCurrentFullUserRecord.mOnMediaKeyListener != null) {
                    try {
                        MediaKeyListenerResultReceiver r = new MediaKeyListenerResultReceiver(
                                packageName, pid, uid, asSystemService, keyEvent, needWakeLock);
                        mCurrentFullUserRecord.mOnMediaKeyListener.onMediaKey(keyEvent,
                                mHost.newResultReceiver(r::onReceiveResult));
                        return;
                    } catch (RemoteFailure e) {
                        mHost.log(WARN, TAG, "Failed to send " + keyEvent.describe()
                                + " to the media key listener");
                    }
                }
            }
            if (isGlobalPriorityActive) {
                dispatchMediaKeyEventLocked(packageName, pid, uid, asSystemService, keyEvent,
                        needWakeLock);
            } else {
                mMediaKeyEventHandler.handleMediaKeyEventLocked(packageName, pid, uid,
                        asSystemService, keyEvent, needWakeLock);
            }
        }
    }

    /** dispatchMediaKeyEventToSessionAsSystemService.  AOSP 17 checks no permission. */
    boolean dispatchMediaKeyEventToSessionAsSystemService(String packageName, Key keyEvent,
            Object sessionToken, int tokenUid) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        synchronized (mLock) {
            SessionRecordCore record = getMediaSessionRecordLocked(sessionToken, tokenUid);
            if (record == null) {
                mHost.log(WARN, TAG, "Failed to find session to dispatch key event.");
                return false;
            }
            return record.sendMediaButton(packageName, pid, uid, true /* asSystemService */,
                    keyEvent, 0, null);
        }
    }

    void addOnMediaKeyEventDispatchedListener(MediaKeyEventDispatchedListener listener) {
        if (listener == null) {
            mHost.log(WARN, TAG, "addOnMediaKeyEventDispatchedListener: listener is null, "
                    + "ignoring");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        if (!hasMediaControlPermission(pid, uid)) {
            throw mHost.systemOnly("ISessionManager.addOnMediaKeyEventDispatchedListener",
                    "MEDIA_CONTENT_CONTROL permission is required to"
                            + "  add MediaKeyEventDispatchedListener");
        }
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can add the listener, userId=" + userId);
                return;
            }
            user.addOnMediaKeyEventDispatchedListenerLocked(listener, uid);
        }
    }

    void removeOnMediaKeyEventDispatchedListener(MediaKeyEventDispatchedListener listener) {
        if (listener == null) {
            mHost.log(WARN, TAG, "removeOnMediaKeyEventDispatchedListener: listener is null, "
                    + "ignoring");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        if (!hasMediaControlPermission(pid, uid)) {
            throw mHost.systemOnly("ISessionManager.removeOnMediaKeyEventDispatchedListener",
                    "MEDIA_CONTENT_CONTROL permission is required to"
                            + "  remove MediaKeyEventDispatchedListener");
        }
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can remove the listener, userId="
                        + userId);
                return;
            }
            user.removeOnMediaKeyEventDispatchedListenerLocked(listener);
        }
    }

    void addOnMediaKeyEventSessionChangedListener(MediaKeyEventSessionChangedListener listener,
            String packageName) {
        if (listener == null) {
            mHost.log(WARN, TAG, "addOnMediaKeyEventSessionChangedListener: listener is null, "
                    + "ignoring");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        enforcePackageName(packageName, uid);
        enforceMediaPermissions(packageName, pid, uid, userId);
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can add the listener, userId=" + userId);
                return;
            }
            user.addOnMediaKeyEventSessionChangedListenerLocked(listener, uid);
        }
    }

    void removeOnMediaKeyEventSessionChangedListener(
            MediaKeyEventSessionChangedListener listener) {
        if (listener == null) {
            mHost.log(WARN, TAG, "removeOnMediaKeyEventSessionChangedListener: listener is null,"
                    + " ignoring");
            return;
        }
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        synchronized (mLock) {
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can remove the listener, userId="
                        + userId);
                return;
            }
            user.removeOnMediaKeyEventSessionChangedListener(listener);
        }
    }

    void setOnVolumeKeyLongPressListener(VolumeKeyLongPressListener listener) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        if (!mHost.checkPermission(C.SET_VOLUME_KEY_LONG_PRESS_LISTENER, pid, uid)) {
            throw mHost.systemOnly("ISessionManager.setOnVolumeKeyLongPressListener",
                    "Must hold the SET_VOLUME_KEY_LONG_PRESS_LISTENER permission.");
        }
        synchronized (mLock) {
            int userId = C.userIdOf(uid);
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can set the volume key long-press "
                        + "listener, userId=" + userId);
                return;
            }
            if (user.mOnVolumeKeyLongPressListener != null
                    && user.mOnVolumeKeyLongPressListenerUid != uid) {
                mHost.log(WARN, TAG, "The volume key long-press listener cannot be reset by "
                        + "another app , mOnVolumeKeyLongPressListener="
                        + user.mOnVolumeKeyLongPressListenerUid + ", uid=" + uid);
                return;
            }
            user.mOnVolumeKeyLongPressListener = listener;
            user.mOnVolumeKeyLongPressListenerUid = uid;
            if (user.mOnVolumeKeyLongPressListener != null) {
                try {
                    user.mOnVolumeKeyLongPressListener.linkToDeath(() -> {
                        synchronized (mLock) {
                            user.mOnVolumeKeyLongPressListener = null;
                        }
                    });
                } catch (RemoteFailure e) {
                    mHost.log(WARN, TAG, "Failed to set death recipient "
                            + user.mOnVolumeKeyLongPressListener);
                    user.mOnVolumeKeyLongPressListener = null;
                }
            }
        }
    }

    void setOnMediaKeyListener(MediaKeyListener listener) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        if (!mHost.checkPermission(C.SET_MEDIA_KEY_LISTENER, pid, uid)) {
            throw mHost.systemOnly("ISessionManager.setOnMediaKeyListener",
                    "Must hold the SET_MEDIA_KEY_LISTENER permission.");
        }
        synchronized (mLock) {
            int userId = C.userIdOf(uid);
            FullUserRecord user = getFullUserRecordLocked(userId);
            if (user == null || user.mFullUserId != userId) {
                mHost.log(WARN, TAG, "Only the full user can set the media key listener, userId="
                        + userId);
                return;
            }
            if (user.mOnMediaKeyListener != null && user.mOnMediaKeyListenerUid != uid) {
                mHost.log(WARN, TAG, "The media key listener cannot be reset by another app. "
                        + ", mOnMediaKeyListenerUid=" + user.mOnMediaKeyListenerUid
                        + ", uid=" + uid);
                return;
            }
            user.mOnMediaKeyListener = listener;
            user.mOnMediaKeyListenerUid = uid;
            if (user.mOnMediaKeyListener != null) {
                try {
                    user.mOnMediaKeyListener.linkToDeath(() -> {
                        synchronized (mLock) {
                            user.mOnMediaKeyListener = null;
                        }
                    });
                } catch (RemoteFailure e) {
                    mHost.log(WARN, TAG, "Failed to set death recipient "
                            + user.mOnMediaKeyListener);
                    user.mOnMediaKeyListener = null;
                }
            }
        }
    }

    /** dispatchVolumeKeyEvent: volume key not consumed by the foreground window, or from an app. */
    void dispatchVolumeKeyEvent(String packageName, String opPackageName,
            boolean asSystemService, Key keyEvent, int stream, boolean musicOnly) {
        if (keyEvent == null
                || (keyEvent.keyCode() != C.KEYCODE_VOLUME_UP
                        && keyEvent.keyCode() != C.KEYCODE_VOLUME_DOWN
                        && keyEvent.keyCode() != C.KEYCODE_VOLUME_MUTE)) {
            mHost.log(WARN, TAG, "Attempted to dispatch null or non-volume key event.");
            return;
        }
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        mHost.log(DEBUG, TAG, "dispatchVolumeKeyEvent, pkg=" + packageName + ", opPkg="
                + opPackageName + ", pid=" + pid + ", uid=" + uid + ", asSystem="
                + asSystemService + ", event=" + keyEvent.describe() + ", stream=" + stream
                + ", musicOnly=" + musicOnly);
        synchronized (mLock) {
            if (isGlobalPriorityActiveLocked()) {
                dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid,
                        asSystemService, keyEvent, stream, musicOnly);
            } else {
                mVolumeKeyEventHandler.handleVolumeKeyEventLocked(packageName, pid, uid,
                        asSystemService, keyEvent, opPackageName, stream, musicOnly);
            }
        }
    }

    private void dispatchVolumeKeyEventLocked(String packageName, String opPackageName, int pid,
            int uid, boolean asSystemService, Key keyEvent, int stream, boolean musicOnly) {
        boolean down = keyEvent.action() == C.ACTION_DOWN;
        boolean up = keyEvent.action() == C.ACTION_UP;
        int direction = 0;
        boolean isMute = false;
        switch (keyEvent.keyCode()) {
            case C.KEYCODE_VOLUME_UP:
                direction = C.ADJUST_RAISE;
                break;
            case C.KEYCODE_VOLUME_DOWN:
                direction = C.ADJUST_LOWER;
                break;
            case C.KEYCODE_VOLUME_MUTE:
                isMute = true;
                break;
            default:
                break;
        }
        if (down || up) {
            int flags = C.FLAG_FROM_KEY;
            if (!musicOnly) {
                // Consistent with the home screen.
                if (up) {
                    flags |= C.FLAG_PLAY_SOUND | C.FLAG_VIBRATE;
                } else {
                    flags |= C.FLAG_SHOW_UI | C.FLAG_VIBRATE;
                }
            }
            if (direction != 0) {
                // On action up, send a beep for non-music events.
                if (up) {
                    direction = 0;
                }
                dispatchAdjustVolumeLocked(packageName, opPackageName, pid, uid, asSystemService,
                        stream, direction, flags, musicOnly);
            } else if (isMute) {
                if (down && keyEvent.repeatCount() == 0) {
                    int muteDirection = mHasFeatureDesktop
                            ? C.ADJUST_MUTE : C.ADJUST_TOGGLE_MUTE;
                    dispatchAdjustVolumeLocked(packageName, opPackageName, pid, uid,
                            asSystemService, stream, muteDirection, flags, musicOnly);
                }
            }
        }
    }

    /** dispatchVolumeKeyEventToSessionAsSystemService.  AOSP 17 checks no permission. */
    void dispatchVolumeKeyEventToSessionAsSystemService(String packageName, String opPackageName,
            Key keyEvent, Object sessionToken, int tokenUid) {
        int pid = mHost.callingPid();
        int uid = mHost.callingUid();
        synchronized (mLock) {
            SessionRecordCore record = getMediaSessionRecordLocked(sessionToken, tokenUid);
            if (record == null) {
                mHost.log(WARN, TAG, "Failed to find session to dispatch key event, token="
                        + sessionToken + ". Fallbacks to the default handling.");
                dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid, true,
                        keyEvent, C.USE_DEFAULT_STREAM_TYPE, false);
                return;
            }
            if (!record.canHandleVolumeKey()) {
                mHost.log(DEBUG, TAG, "Session with packageName=" + record.getPackageName()
                        + " doesn't support volume adjustment. Fallbacks to the default "
                        + "handling.");
                dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid, true,
                        keyEvent, C.USE_DEFAULT_STREAM_TYPE, false);
                return;
            }
            switch (keyEvent.action()) {
                case C.ACTION_DOWN: {
                    int direction = 0;
                    switch (keyEvent.keyCode()) {
                        case C.KEYCODE_VOLUME_UP:
                            direction = C.ADJUST_RAISE;
                            break;
                        case C.KEYCODE_VOLUME_DOWN:
                            direction = C.ADJUST_LOWER;
                            break;
                        case C.KEYCODE_VOLUME_MUTE:
                            direction = mHasFeatureDesktop
                                    ? C.ADJUST_MUTE : C.ADJUST_TOGGLE_MUTE;
                            break;
                        default:
                            break;
                    }
                    record.adjustVolume(packageName, opPackageName, pid, uid,
                            true /* asSystemService */, direction, C.FLAG_SHOW_UI,
                            false /* useSuggested */);
                    break;
                }
                case C.ACTION_UP: {
                    final int flags = C.FLAG_PLAY_SOUND | C.FLAG_VIBRATE | C.FLAG_FROM_KEY;
                    record.adjustVolume(packageName, opPackageName, pid, uid,
                            true /* asSystemService */, 0, flags, false /* useSuggested */);
                    break;
                }
                default:
                    break;
            }
        }
    }

    void dispatchAdjustVolume(String packageName, String opPackageName, int suggestedStream,
            int delta, int flags) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        synchronized (mLock) {
            dispatchAdjustVolumeLocked(packageName, opPackageName, pid, uid, false,
                    suggestedStream, delta, flags, false);
        }
    }

    void registerRemoteSessionCallback(RemoteSessionCallback rvc) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        synchronized (mLock) {
            enforceStatusBarServicePermission("listen for volume changes", pid, uid);
            mRemoteVolumeControllers.register(rvc);
        }
    }

    void unregisterRemoteSessionCallback(RemoteSessionCallback rvc) {
        final int pid = mHost.callingPid();
        final int uid = mHost.callingUid();
        synchronized (mLock) {
            enforceStatusBarServicePermission("listen for volume changes", pid, uid);
            mRemoteVolumeControllers.unregister(rvc);
        }
    }

    boolean isGlobalPriorityActive() {
        synchronized (mLock) {
            return isGlobalPriorityActiveLocked();
        }
    }

    /**
     * isTrusted: the controller package holds MEDIA_CONTENT_CONTROL or has an
     * enabled notification listener; false when the caller cannot see it.
     */
    boolean isTrusted(String controllerPackageName, int controllerPid, int controllerUid) {
        final int uid = mHost.callingUid();
        final int userId = C.userIdOf(uid);
        if (!mHost.packageVisibleToCaller(controllerPackageName)) {
            // The controllerPackageName is not visible to the caller.
            return false;
        }
        // No check between controllerPackageName and controllerUid (android:process).
        return hasMediaControlPermission(controllerPid, controllerUid)
                || hasEnabledNotificationListener(userId, controllerPackageName, controllerUid);
    }

    /**
     * setCustomMediaKeyDispatcher(name): AOSP instantiates {@code name} as a
     * services.jar MediaKeyDispatcher by reflection and, on any reflection
     * failure, logs and keeps null.  That type does not exist in an app
     * process, so the result is always null (D10).  No permission in AOSP 17.
     */
    void setCustomMediaKeyDispatcher(String name) {
        mHost.noEquivOnce("customDispatcher", "setCustomMediaKeyDispatcher(" + name
                + "): com.android.server.media.MediaKeyDispatcher is not loadable in an app "
                + "process; dispatcher stays null");
    }

    /** setCustomMediaSessionPolicyProvider(name): as setCustomMediaKeyDispatcher (D10). */
    void setCustomMediaSessionPolicyProvider(String name) {
        mHost.noEquivOnce("customPolicy", "setCustomMediaSessionPolicyProvider(" + name
                + "): com.android.server.media.MediaSessionPolicyProvider is not loadable in an "
                + "app process; provider stays null");
    }

    /** False: the custom dispatcher is null (D10). */
    boolean hasCustomMediaKeyDispatcher(String componentName) {
        return false;
    }

    /** False: the custom provider is null (D10). */
    boolean hasCustomMediaSessionPolicyProvider(String componentName) {
        return false;
    }

    int getSessionPolicies(Object token, int tokenUid) {
        synchronized (mLock) {
            SessionRecordCore record = getMediaSessionRecordLocked(token, tokenUid);
            if (record != null) {
                return record.getSessionPolicies();
            }
        }
        return 0;
    }

    /**
     * setSessionPolicies.  AOSP 17 dereferences the record before its null
     * check, so an unknown token reaches the caller as NullPointerException;
     * kept as is.  No permission in AOSP 17.
     */
    void setSessionPolicies(Object token, int tokenUid, int policies) {
        synchronized (mLock) {
            SessionRecordCore record = getMediaSessionRecordLocked(token, tokenUid);
            if (record == null) {
                throw new NullPointerException("setSessionPolicies: no session for token "
                        + token + " (AOSP 17 record.getUserId() on a null record)");
            }
            FullUserRecord user = getFullUserRecordLocked(record.getUserId());
            if (user != null) {
                record.setSessionPolicies(policies);
                user.mPriorityStack.updateMediaButtonSessionBySessionPolicyChange(record);
            }
        }
    }

    /** verifySessionsRequest: own the component, may act for the user, may control media. */
    private int verifySessionsRequest(String componentPackageName, int userId, final int pid,
            final int uid) {
        String packageName = null;
        if (componentPackageName != null) {
            packageName = componentPackageName;
            enforcePackageName(packageName, uid);
        }
        int resolvedUserId = handleIncomingUser(pid, uid, userId, packageName);
        enforceMediaPermissions(packageName, pid, uid, resolvedUserId);
        return resolvedUserId;
    }

    /**
     * MediaSessionService's own handleIncomingUser: the caller's own user
     * passes; anything else needs INTERACT_ACROSS_USERS_FULL, with which
     * USER_CURRENT resolves to the current user.
     */
    int handleIncomingUser(int pid, int uid, int userId, String packageName) {
        int callingUserId = C.userIdOf(uid);
        if (userId == callingUserId) {
            return userId;
        }
        boolean canInteractAcrossUsersFull =
                mHost.checkPermission(C.INTERACT_ACROSS_USERS_FULL, pid, uid);
        if (canInteractAcrossUsersFull) {
            if (userId == C.USER_CURRENT) {
                return mHost.currentUserId();
            }
            return userId;
        }
        throw mHost.systemOnly("media_session cross-user call (INTERACT_ACROSS_USERS_FULL)",
                "Permission denied while calling from " + packageName + " with user id: "
                        + userId + "; Need to run as either the calling user id ("
                        + callingUserId + "), or with " + C.INTERACT_ACROSS_USERS_FULL
                        + " permission");
    }

    /** The isTrusted variant: verifies package and uid first. */
    private boolean hasEnabledNotificationListener(int callingUserId,
            String controllerPackageName, int controllerUid) {
        int controllerUserId = C.userIdOf(controllerUid);
        if (callingUserId != controllerUserId) {
            return false;
        }
        int actualControllerUid = mHost.packageUid(controllerPackageName,
                C.userIdOf(controllerUid));
        if (actualControllerUid < 0) {
            mHost.log(WARN, TAG, "Failed to check enabled notification listener. Package name "
                    + "doesn't exist");
            return false;
        }
        if (controllerUid != actualControllerUid) {
            mHost.log(WARN, TAG, "Failed to check enabled notification listener. Package name "
                    + "and UID doesn't match");
            return false;
        }
        return mHost.hasEnabledNotificationListener(controllerPackageName, controllerUserId);
    }

    private void dispatchAdjustVolumeLocked(String packageName, String opPackageName, int pid,
            int uid, boolean asSystemService, int suggestedStream, int direction, int flags,
            boolean musicOnly) {
        SessionRecordCore session = isGlobalPriorityActiveLocked() ? mGlobalPrioritySession
                : mCurrentFullUserRecord.mPriorityStack.getDefaultVolumeSession();

        boolean preferSuggestedStream = isValidLocalStreamType(suggestedStream)
                && mHost.isStreamActive(suggestedStream);

        // sessionless_vol_key_zero_cooldown ENABLED: isPlaybackActive(uid).
        if (session != null && session.getUid() != uid
                && mAudioPlayerStateMonitor.isPlaybackActive(uid)) {
            // Volume events go to the caller's local music stream instead.
            mHost.log(DEBUG, TAG, "Ignoring session=" + session + " and adjusting "
                    + "suggestedStream=" + suggestedStream + " instead");
            session = null;
        }

        if (session == null || preferSuggestedStream) {
            mHost.log(DEBUG, TAG, "Adjusting suggestedStream=" + suggestedStream + " by "
                    + direction + ". flags=" + flags + ", preferSuggestedStream="
                    + preferSuggestedStream + ", session=" + session);
            if (musicOnly && !mHost.isStreamActive(C.STREAM_MUSIC)) {
                mHost.log(DEBUG, TAG, "Nothing is playing on the music stream. Skipping volume "
                        + "event, flags=" + flags);
                return;
            }
            // MediaRouter2ServiceImpl.maybeHandleVolumeKeyEvent: no routing
            // service in an app process.  AOSP posts the audio call to release
            // its lock sooner; same here.
            mHost.post(() -> {
                try {
                    mHost.adjustSuggestedStreamVolume(suggestedStream, direction, flags);
                } catch (SecurityException | IllegalArgumentException e) {
                    mHost.logError(TAG, "Cannot adjust volume: direction=" + direction
                            + ", suggestedStream=" + suggestedStream + ", flags=" + flags
                            + ", packageName=" + packageName + ", uid=" + uid
                            + ", asSystemService=" + asSystemService, e);
                }
            });
        } else {
            mHost.log(DEBUG, TAG, "Adjusting " + session + " by " + direction + ". flags="
                    + flags + ", suggestedStream=" + suggestedStream
                    + ", preferSuggestedStream=" + preferSuggestedStream);
            session.adjustVolume(packageName, opPackageName, pid, uid, asSystemService,
                    direction, flags, true);
        }
    }

    private void dispatchMediaKeyEventLocked(String packageName, int pid, int uid,
            boolean asSystemService, Key keyEvent, boolean needWakeLock) {
        // mCustomMediaKeyDispatcher is always null (D10).
        SessionRecordCore session = mCurrentFullUserRecord.getMediaButtonSessionLocked();
        SessionRecordCore.ButtonReceiverHolder mediaButtonReceiverHolder = null;
        if (session == null) {
            mediaButtonReceiverHolder = mCurrentFullUserRecord.mLastMediaButtonReceiverHolder;
        }
        if (session != null) {
            mHost.log(DEBUG, TAG, "Sending " + keyEvent.describe() + " to " + session);
            if (needWakeLock) {
                mKeyEventReceiver.acquireWakeLockLocked();
            }
            // Without a wakelock use -1 as the id so it is not released later.
            session.sendMediaButton(packageName, pid, uid, asSystemService, keyEvent,
                    needWakeLock ? mKeyEventReceiver.mLastTimeoutId : -1,
                    mKeyEventReceiver.resultReceiver());
            try {
                for (FullUserRecord.OnMediaKeyEventDispatchedListenerRecord cr
                        : new ArrayList<>(mCurrentFullUserRecord
                                .mOnMediaKeyEventDispatchedListeners.values())) {
                    cr.callback.onMediaKeyEventDispatched(keyEvent, session.getPackageName(),
                            session.getSessionToken());
                }
            } catch (RemoteFailure e) {
                mHost.log(WARN, TAG, "Failed to send callback " + e);
            }
        } else if (mediaButtonReceiverHolder != null) {
            if (needWakeLock) {
                mKeyEventReceiver.acquireWakeLockLocked();
            }
            String reportedPackageName = asSystemService ? SYSTEM_PACKAGE_NAME : packageName;
            boolean sent = mediaButtonReceiverHolder.send(this, keyEvent, packageName, pid, uid,
                    reportedPackageName, needWakeLock ? mKeyEventReceiver.mLastTimeoutId : -1,
                    mKeyEventReceiver::onReceiveResult);
            if (sent) {
                String pkgName = mediaButtonReceiverHolder.getPackageName();
                for (FullUserRecord.OnMediaKeyEventDispatchedListenerRecord cr
                        : new ArrayList<>(mCurrentFullUserRecord
                                .mOnMediaKeyEventDispatchedListeners.values())) {
                    try {
                        cr.callback.onMediaKeyEventDispatched(keyEvent, pkgName, null);
                    } catch (RemoteFailure e) {
                        mHost.log(WARN, TAG, "Failed notify key event dispatch, uid=" + cr.uid
                                + " " + e);
                    }
                }
            }
        } else {
            mHost.log(DEBUG, TAG, "No media button session and no remembered receiver: "
                    + keyEvent.describe() + " not dispatched");
        }
    }

    private boolean isVoiceKey(int keyCode) {
        return keyCode == C.KEYCODE_HEADSETHOOK
                || (!mHasFeatureLeanback && keyCode == C.KEYCODE_MEDIA_PLAY_PAUSE);
    }

    /** Public stream types 0-5. */
    private static boolean isValidLocalStreamType(int streamType) {
        return streamType >= C.STREAM_VOICE_CALL && streamType <= C.STREAM_NOTIFICATION;
    }

    /** expireTempEngagedSessions (flag ENABLED); AOSP 17 checks no permission. */
    void expireTempEngagedSessions() {
        synchronized (mLock) {
            for (Set<SessionRecordCore> uidSessions : mUserEngagedSessionsForFgs.values()) {
                for (SessionRecordCore sessionRecord : uidSessions) {
                    sessionRecord.expireTempEngaged();
                }
            }
        }
    }

    // ==================================================================
    // MediaServerUtils
    // ==================================================================

    /**
     * MediaServerUtils.enforcePackageName: IllegalArgumentException unless
     * {@code packageName} belongs to {@code uid} (root and shell trusted).
     */
    void enforcePackageName(String packageName, int uid) {
        if (uid == C.ROOT_UID || uid == C.SHELL_UID) {
            return;
        }
        if (packageName == null || packageName.isEmpty()) {
            throw new IllegalArgumentException("packageName may not be empty");
        }
        if (!isSameApp(packageName, uid)) {
            String[] uidPackages = mHost.packagesForUid(uid);
            throw new IllegalArgumentException("packageName does not belong to the calling uid; "
                    + "pkg=" + packageName + ", uid=" + uid + " ("
                    + java.util.Arrays.toString(uidPackages) + ")");
        }
    }

    /** PackageManagerInternal.isSameApp: same appId as the package's uid in uid's user. */
    boolean isSameApp(String packageName, int uid) {
        if (packageName == null || packageName.isEmpty()) {
            return false;
        }
        int pkgUid = mHost.packageUid(packageName, C.userIdOf(uid));
        return pkgUid >= 0 && C.appIdOf(pkgUid) == C.appIdOf(uid);
    }

    // ==================================================================
    // Key handling
    // ==================================================================

    private void startVoiceInput(boolean needWakeLock) {
        mHost.startVoiceInput(needWakeLock);
    }

    /** MediaKeyListenerResultReceiver: falls back to normal dispatch on timeout / not handled. */
    private final class MediaKeyListenerResultReceiver implements Runnable {
        private final String mPackageName;
        private final int mPid;
        private final int mUid;
        private final boolean mAsSystemService;
        private final Key mKeyEvent;
        private final boolean mNeedWakeLock;
        private boolean mHandled;

        MediaKeyListenerResultReceiver(String packageName, int pid, int uid,
                boolean asSystemService, Key keyEvent, boolean needWakeLock) {
            mHost.postDelayed(this, MEDIA_KEY_LISTENER_TIMEOUT);
            mPackageName = packageName;
            mPid = pid;
            mUid = uid;
            mAsSystemService = asSystemService;
            mKeyEvent = keyEvent;
            mNeedWakeLock = needWakeLock;
        }

        @Override
        public void run() {
            mHost.log(DEBUG, TAG, "The media key listener is timed-out for "
                    + mKeyEvent.describe());
            dispatchMediaKeyEvent();
        }

        void onReceiveResult(int resultCode) {
            if (resultCode == C.RESULT_MEDIA_KEY_HANDLED) {
                mHandled = true;
                mHost.removeCallbacks(this);
                return;
            }
            dispatchMediaKeyEvent();
        }

        private void dispatchMediaKeyEvent() {
            if (mHandled) {
                return;
            }
            mHandled = true;
            mHost.removeCallbacks(this);
            synchronized (mLock) {
                if (isGlobalPriorityActiveLocked()) {
                    dispatchMediaKeyEventLocked(mPackageName, mPid, mUid, mAsSystemService,
                            mKeyEvent, mNeedWakeLock);
                } else {
                    mMediaKeyEventHandler.handleMediaKeyEventLocked(mPackageName, mPid, mUid,
                            mAsSystemService, mKeyEvent, mNeedWakeLock);
                }
            }
        }
    }

    /** KeyEventWakeLockReceiver: ref-counted wake lock released by results or a timeout. */
    final class KeyEventWakeLockReceiver implements Runnable {
        private int mRefCount = 0;
        int mLastTimeoutId = 0;
        private Object mResultReceiver;

        Object resultReceiver() {
            if (mResultReceiver == null) {
                mResultReceiver = mHost.newResultReceiver(this::onReceiveResult);
            }
            return mResultReceiver;
        }

        void onTimeout() {
            synchronized (mLock) {
                if (mRefCount == 0) {
                    return;
                }
                mLastTimeoutId++;
                mRefCount = 0;
                releaseWakeLockLocked();
            }
        }

        void acquireWakeLockLocked() {
            if (mRefCount == 0) {
                mHost.acquireWakeLock();
            }
            mRefCount++;
            mHost.removeCallbacks(this);
            mHost.postDelayed(this, WAKELOCK_TIMEOUT);
        }

        @Override
        public void run() {
            onTimeout();
        }

        void onReceiveResult(int resultCode) {
            if (resultCode < mLastTimeoutId) {
                // Ignore results from calls before the last timeout.
                return;
            }
            synchronized (mLock) {
                if (mRefCount > 0) {
                    mRefCount--;
                    if (mRefCount == 0) {
                        releaseWakeLockLocked();
                    }
                }
            }
        }

        private void releaseWakeLockLocked() {
            mHost.releaseWakeLock();
            mHost.removeCallbacks(this);
        }

        int refCountForTest() {
            synchronized (mLock) {
                return mRefCount;
            }
        }
    }

    KeyEventWakeLockReceiver keyEventReceiverForTest() {
        return mKeyEventReceiver;
    }

    /**
     * KeyEventHandler.  Without a custom dispatcher overriddenKeyEvents is
     * always 0, so tracking happens only for voice keys (media) and while a
     * volume long-press listener is set (volume); tap tracking is never
     * entered.
     */
    final class KeyEventHandler {
        static final int KEY_TYPE_MEDIA = 0;
        static final int KEY_TYPE_VOLUME = 1;

        private Key mTrackingFirstDownKeyEvent;
        private boolean mIsLongPressing;
        private final int mKeyType;

        KeyEventHandler(int keyType) {
            mKeyType = keyType;
        }

        void handleMediaKeyEventLocked(String packageName, int pid, int uid,
                boolean asSystemService, Key keyEvent, boolean needWakeLock) {
            handleKeyEventLocked(packageName, pid, uid, asSystemService, keyEvent, needWakeLock,
                    null, 0, false);
        }

        void handleVolumeKeyEventLocked(String packageName, int pid, int uid,
                boolean asSystemService, Key keyEvent, String opPackageName, int stream,
                boolean musicOnly) {
            handleKeyEventLocked(packageName, pid, uid, asSystemService, keyEvent, false,
                    opPackageName, stream, musicOnly);
        }

        void handleKeyEventLocked(String packageName, int pid, int uid, boolean asSystemService,
                Key keyEvent, boolean needWakeLock, String opPackageName, int stream,
                boolean musicOnly) {
            if (keyEvent.isCanceled()) {
                return;
            }
            cancelTrackingIfNeeded(packageName, pid, uid, asSystemService, keyEvent,
                    needWakeLock, opPackageName, stream, musicOnly);
            if (!needTracking(keyEvent)) {
                if (mKeyType == KEY_TYPE_VOLUME) {
                    dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid,
                            asSystemService, keyEvent, stream, musicOnly);
                } else {
                    dispatchMediaKeyEventLocked(packageName, pid, uid, asSystemService, keyEvent,
                            needWakeLock);
                }
                return;
            }
            if (isFirstDownKeyEvent(keyEvent)) {
                mTrackingFirstDownKeyEvent = keyEvent;
                mIsLongPressing = false;
                return;
            }
            // Long press is always overridden here, otherwise already handled.
            if (isFirstLongPressKeyEvent(keyEvent)) {
                mIsLongPressing = true;
            }
            if (mIsLongPressing) {
                handleLongPressLocked(keyEvent, needWakeLock);
                return;
            }
            if (keyEvent.action() == C.ACTION_UP) {
                mTrackingFirstDownKeyEvent = null;
                // shouldTrackForMultipleTapsLocked(0) is false.
                dispatchDownAndUpKeyEventsLocked(packageName, pid, uid, asSystemService,
                        keyEvent, needWakeLock, opPackageName, stream, musicOnly);
            }
        }

        private void cancelTrackingIfNeeded(String packageName, int pid, int uid,
                boolean asSystemService, Key keyEvent, boolean needWakeLock,
                String opPackageName, int stream, boolean musicOnly) {
            if (mTrackingFirstDownKeyEvent == null) {
                return;
            }
            if (isFirstDownKeyEvent(keyEvent)) {
                resetLongPressTracking();
                return;
            }
            if (mTrackingFirstDownKeyEvent.downTime() == keyEvent.downTime()
                    && mTrackingFirstDownKeyEvent.keyCode() == keyEvent.keyCode()
                    && keyEvent.action() == C.ACTION_DOWN) {
                if (isFirstLongPressKeyEvent(keyEvent)) {
                    // (overriddenKeyEvents & KEY_EVENT_LONG_PRESS) == 0
                    if (mKeyType == KEY_TYPE_VOLUME) {
                        if (mCurrentFullUserRecord.mOnVolumeKeyLongPressListener == null) {
                            dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid,
                                    asSystemService, keyEvent, stream, musicOnly);
                            mTrackingFirstDownKeyEvent = null;
                        }
                    } else if (!isVoiceKey(keyEvent.keyCode())) {
                        dispatchMediaKeyEventLocked(packageName, pid, uid, asSystemService,
                                keyEvent, needWakeLock);
                        mTrackingFirstDownKeyEvent = null;
                    }
                } else if (keyEvent.repeatCount() > 1 && !mIsLongPressing) {
                    resetLongPressTracking();
                }
            }
        }

        private boolean needTracking(Key keyEvent) {
            if (!isFirstDownKeyEvent(keyEvent)) {
                if (mTrackingFirstDownKeyEvent == null) {
                    return false;
                } else if (mTrackingFirstDownKeyEvent.downTime() != keyEvent.downTime()
                        || mTrackingFirstDownKeyEvent.keyCode() != keyEvent.keyCode()) {
                    return false;
                }
            }
            // overriddenKeyEvents == 0
            if (mKeyType == KEY_TYPE_VOLUME) {
                if (mCurrentFullUserRecord.mOnVolumeKeyLongPressListener == null) {
                    return false;
                }
            } else if (!isVoiceKey(keyEvent.keyCode())) {
                return false;
            }
            return true;
        }

        private void handleLongPressLocked(Key keyEvent, boolean needWakeLock) {
            if (mKeyType == KEY_TYPE_VOLUME) {
                if (isFirstLongPressKeyEvent(keyEvent)) {
                    dispatchVolumeKeyLongPressLocked(mTrackingFirstDownKeyEvent);
                }
                dispatchVolumeKeyLongPressLocked(keyEvent);
            } else if (isFirstLongPressKeyEvent(keyEvent) && isVoiceKey(keyEvent.keyCode())) {
                // Default implementation
                startVoiceInput(needWakeLock);
                resetLongPressTracking();
            }
        }

        private void resetLongPressTracking() {
            mTrackingFirstDownKeyEvent = null;
            mIsLongPressing = false;
        }

        private boolean isFirstLongPressKeyEvent(Key keyEvent) {
            return ((keyEvent.flags() & C.FLAG_LONG_PRESS) != 0) && keyEvent.repeatCount() == 1;
        }

        private boolean isFirstDownKeyEvent(Key keyEvent) {
            return keyEvent.action() == C.ACTION_DOWN && keyEvent.repeatCount() == 0;
        }

        private void dispatchDownAndUpKeyEventsLocked(String packageName, int pid, int uid,
                boolean asSystemService, Key keyEvent, boolean needWakeLock,
                String opPackageName, int stream, boolean musicOnly) {
            Key downEvent = keyEvent.withAction(C.ACTION_DOWN);
            if (mKeyType == KEY_TYPE_VOLUME) {
                dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid,
                        asSystemService, downEvent, stream, musicOnly);
                dispatchVolumeKeyEventLocked(packageName, opPackageName, pid, uid,
                        asSystemService, keyEvent, stream, musicOnly);
            } else {
                dispatchMediaKeyEventLocked(packageName, pid, uid, asSystemService, downEvent,
                        needWakeLock);
                dispatchMediaKeyEventLocked(packageName, pid, uid, asSystemService, keyEvent,
                        needWakeLock);
            }
        }
    }

    // ==================================================================
    // Test / dump access
    // ==================================================================

    SessionRecordCore mediaButtonSessionForTest() {
        synchronized (mLock) {
            return mCurrentFullUserRecord.getMediaButtonSessionLocked();
        }
    }

    SessionRecordCore.ButtonReceiverHolder lastMediaButtonReceiverForTest() {
        synchronized (mLock) {
            return mCurrentFullUserRecord.mLastMediaButtonReceiverHolder;
        }
    }

    int remoteVolumeControllerCountForTest() {
        return mRemoteVolumeControllers.snapshot().size();
    }

    int mediaKeyEventSessionChangedListenerCountForTest() {
        synchronized (mLock) {
            return mCurrentFullUserRecord.mOnMediaKeyEventSessionChangedListeners.size();
        }
    }

    String dump() {
        synchronized (mLock) {
            StringBuilder sb = new StringBuilder("MEDIA SESSION SERVICE (in-process)\n");
            sb.append(mSessionsListeners.size()).append(" sessions listeners.\n");
            sb.append("Global priority session is ").append(mGlobalPrioritySession).append('\n');
            for (FullUserRecord u : mUserRecords.values()) {
                sb.append("Record for full_user=").append(u.mFullUserId).append(": ")
                        .append(u.mPriorityStack.dump()).append('\n');
            }
            sb.append(mAudioPlayerStateMonitor.dump());
            return sb.toString();
        }
    }

}
