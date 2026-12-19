/*
 * SessionPriorityStack.java
 *
 * Port of AOSP 17 com.android.server.media.MediaSessionStack: the priority
 * list of one full user's sessions, the cached active lists, and the media
 * button session (the session that receives media keys), chosen from
 * PlayerStateMonitor's "lastly played" uid order.
 *
 * MediaSession2Record entries never exist here (no MediaCommunicationService
 * in an app process, design doc D9), so the AOSP "instanceof
 * MediaSession2Record" branches are not ported; every record is a
 * SessionRecordCore.  Not thread-safe, as in AOSP: MediaSessionCore calls it
 * under its lock.
 */
package adapter.media;

import adapter.media.MediaSessionPorts.C;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

final class SessionPriorityStack {

    /** MediaSessionPolicyProvider.SESSION_POLICY_IGNORE_BUTTON_RECEIVER. */
    static final int SESSION_POLICY_IGNORE_BUTTON_RECEIVER = 1 << 0;
    /** MediaSessionPolicyProvider.SESSION_POLICY_IGNORE_BUTTON_SESSION. */
    static final int SESSION_POLICY_IGNORE_BUTTON_SESSION = 1 << 1;

    interface OnMediaButtonSessionChangedListener {
        void onMediaButtonSessionChanged(SessionRecordCore oldMediaButtonSession,
                SessionRecordCore newMediaButtonSession);
    }

    private final List<SessionRecordCore> mSessions = new ArrayList<>();
    private final PlayerStateMonitor mAudioPlayerStateMonitor;
    private final OnMediaButtonSessionChangedListener mOnMediaButtonSessionChangedListener;
    private SessionRecordCore mMediaButtonSession;
    private final Map<Integer, List<SessionRecordCore>> mCachedActiveLists = new HashMap<>();

    SessionPriorityStack(PlayerStateMonitor monitor, OnMediaButtonSessionChangedListener listener) {
        mAudioPlayerStateMonitor = monitor;
        mOnMediaButtonSessionChangedListener = listener;
    }

    void addSession(SessionRecordCore record) {
        mSessions.add(record);
        clearCache(record.getUserId());
        // The added session could be the session from the package with the
        // audio playback (an app may start playback before creating the session).
        updateMediaButtonSessionIfNeeded();
    }

    void removeSession(SessionRecordCore record) {
        mSessions.remove(record);
        if (mMediaButtonSession == record) {
            // Do not search for an alternative session within the app: it might
            // be a fake that cannot handle media keys (AOSP b/154456172).
            updateMediaButtonSession(null);
        }
        clearCache(record.getUserId());
    }

    boolean contains(SessionRecordCore record) {
        return mSessions.contains(record);
    }

    /** getMediaSessionRecord(MediaSession.Token): Objects.equals on the token. */
    SessionRecordCore getMediaSessionRecord(Object sessionToken) {
        for (SessionRecordCore record : mSessions) {
            if (Objects.equals(record.getSessionToken(), sessionToken)) {
                return record;
            }
        }
        return null;
    }

    void onPlaybackStateChanged(SessionRecordCore record, boolean shouldUpdatePriority) {
        if (shouldUpdatePriority) {
            mSessions.remove(record);
            mSessions.add(0, record);
            clearCache(record.getUserId());
        }
        // Playback state is only a hint when an app has several local
        // sessions: pick the one whose PlaybackState matches the audio playback.
        if (mMediaButtonSession != null && mMediaButtonSession.getUid() == record.getUid()) {
            SessionRecordCore newMediaButtonSession =
                    findMediaButtonSession(mMediaButtonSession.getUid());
            if (newMediaButtonSession != mMediaButtonSession
                    && (newMediaButtonSession.getSessionPolicies()
                            & SESSION_POLICY_IGNORE_BUTTON_SESSION) == 0) {
                updateMediaButtonSession(newMediaButtonSession);
            }
        }
    }

    void onSessionActiveStateChanged(SessionRecordCore record) {
        clearCache(record.getUserId());
    }

    /** The media key goes to the lastly played app; if it has a session, to that session. */
    void updateMediaButtonSessionIfNeeded() {
        List<Integer> audioPlaybackUids = mAudioPlayerStateMonitor.getSortedAudioPlaybackClientUids();
        for (int i = 0; i < audioPlaybackUids.size(); i++) {
            int audioPlaybackUid = audioPlaybackUids.get(i);
            SessionRecordCore mediaButtonSession = findMediaButtonSession(audioPlaybackUid);
            if (mediaButtonSession == null) {
                // The lastly played app isn't a media app (has no session).
                continue;
            }
            boolean ignoreButtonSession = (mediaButtonSession.getSessionPolicies()
                    & SESSION_POLICY_IGNORE_BUTTON_SESSION) != 0;
            if (!ignoreButtonSession) {
                mAudioPlayerStateMonitor.cleanUpAudioPlaybackUids(mediaButtonSession.getUid());
                if (mediaButtonSession != mMediaButtonSession) {
                    updateMediaButtonSession(mediaButtonSession);
                }
                return;
            }
        }
    }

    void updateMediaButtonSessionBySessionPolicyChange(SessionRecordCore record) {
        if ((record.getSessionPolicies() & SESSION_POLICY_IGNORE_BUTTON_SESSION) != 0) {
            if (record == mMediaButtonSession) {
                updateMediaButtonSession(null);
            }
        } else {
            updateMediaButtonSessionIfNeeded();
        }
    }

    /**
     * The session of {@code uid} whose PlaybackState matches the uid's audio
     * playback state; otherwise its top-priority session; null if it has none.
     */
    private SessionRecordCore findMediaButtonSession(int uid) {
        SessionRecordCore mediaButtonSession = null;
        for (SessionRecordCore session : mSessions) {
            if (uid == session.getUid()) {
                if (session.checkPlaybackActiveState(
                        mAudioPlayerStateMonitor.isPlaybackActive(session.getUid()))) {
                    return session;
                }
                if (mediaButtonSession == null) {
                    mediaButtonSession = session;
                }
            }
        }
        return mediaButtonSession;
    }

    /** Active sessions of {@code userId} (USER_ALL: all) in priority order, cached. */
    List<SessionRecordCore> getActiveSessions(int userId) {
        List<SessionRecordCore> cachedActiveList = mCachedActiveLists.get(userId);
        if (cachedActiveList == null) {
            cachedActiveList = getPriorityList(true, userId);
            mCachedActiveLists.put(userId, cachedActiveList);
        }
        return cachedActiveList;
    }

    SessionRecordCore getMediaButtonSession() {
        return mMediaButtonSession;
    }

    void updateMediaButtonSession(SessionRecordCore newMediaButtonSession) {
        SessionRecordCore oldMediaButtonSession = mMediaButtonSession;
        mMediaButtonSession = newMediaButtonSession;
        mOnMediaButtonSessionChangedListener.onMediaButtonSessionChanged(
                oldMediaButtonSession, newMediaButtonSession);
    }

    SessionRecordCore getDefaultVolumeSession() {
        List<SessionRecordCore> records = getPriorityList(true, C.USER_ALL);
        for (SessionRecordCore record : records) {
            if (record.checkPlaybackActiveState(true) && record.canHandleVolumeKey()) {
                return record;
            }
        }
        return null;
    }

    SessionRecordCore getDefaultRemoteSession(int userId) {
        List<SessionRecordCore> records = getPriorityList(true, userId);
        for (SessionRecordCore record : records) {
            if (!record.isPlaybackTypeLocal()) {
                return record;
            }
        }
        return null;
    }

    /**
     * Priority order: active sessions whose PlaybackState is active, then
     * active sessions whose PlaybackState is not, then (activeOnly == false)
     * inactive sessions.
     */
    List<SessionRecordCore> getPriorityList(boolean activeOnly, int userId) {
        List<SessionRecordCore> result = new ArrayList<>();
        int lastPlaybackActiveIndex = 0;
        int lastActiveIndex = 0;
        for (SessionRecordCore session : mSessions) {
            if (userId != C.USER_ALL && userId != session.getUserId()) {
                continue;
            }
            if (!session.isActive()) {
                if (!activeOnly) {
                    result.add(session);
                }
                continue;
            }
            if (session.checkPlaybackActiveState(true)) {
                result.add(lastPlaybackActiveIndex++, session);
                lastActiveIndex++;
            } else {
                result.add(lastActiveIndex++, session);
            }
        }
        return result;
    }

    private void clearCache(int userId) {
        mCachedActiveLists.remove(userId);
        // The USER_ALL list includes every user's sessions.
        mCachedActiveLists.remove(C.USER_ALL);
    }

    String dump() {
        StringBuilder sb = new StringBuilder();
        sb.append("Media button session is ").append(mMediaButtonSession)
                .append("; Sessions Stack - have ").append(mSessions.size()).append(" sessions:");
        for (SessionRecordCore record : mSessions) {
            sb.append("\n    ").append(record.dump());
        }
        return sb.toString();
    }
}
