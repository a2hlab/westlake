/*
 * PlayerStateMonitor.java
 *
 * Port of AOSP 17 com.android.server.media.AudioPlayerStateMonitor: which uids
 * have active audio playback, and the uids ordered by most recent playback
 * start.  MediaSessionStack picks the media button session from it.
 *
 * Input: AudioManager.AudioPlaybackCallback.onPlaybackConfigChanged, which
 * MediaSessionServiceAdapter registers on this process's AudioManager.  On this
 * system that callback is fed by AudioServiceAdapter's in-process player
 * registry, so only this process's players -- this uid -- ever appear (design
 * doc D3).  The adapter seeds the monitor once with
 * getActivePlaybackConfigurations() at start; AOSP needs no seed because its
 * monitor starts with system_server, before any player exists.
 *
 * Flags (AOSP 17 release config cp2a, all ENABLED):
 *  - filter_session_audio_playback_by_usage: the service builds the monitor
 *    with IGNORED_AUDIO_USAGE_TYPES_FOR_PLAYBACK_TRACKING;
 *  - remove_audioplayerstatemonitor_static_memoization: one instance per
 *    service, no static singleton.
 *
 * Listener messages go through the core's scheduler (AOSP: a Handler on the
 * registering thread's looper).
 */
package adapter.media;

import adapter.media.MediaSessionPorts.C;
import adapter.media.MediaSessionPorts.PlayerConfig;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

final class PlayerStateMonitor {

    /** OnAudioPlayerActiveStateChangedListener. */
    interface Listener {
        void onAudioPlayerActiveStateChanged(PlayerConfig config, boolean isRemoved);
    }

    /** Where listener messages are posted (AOSP: MessageHandler on a looper). */
    interface Poster {
        void post(Runnable r);
    }

    private final Object mLock = new Object();
    private final Set<Integer> mIgnoredAudioUsageTypes;
    private final Map<Listener, Poster> mListenerMap = new LinkedHashMap<>();
    private final Set<Integer> mActiveAudioUids = new HashSet<>();
    // AOSP uses ArrayMap<Integer, ...>, which iterates Integer keys in
    // ascending hash = ascending piid order; TreeMap keeps that order.
    private Map<Integer, PlayerConfig> mPrevActiveAudioPlaybackConfigs = new TreeMap<>();
    // Sorted list of uids that had active audio playback; the uid whose
    // playback became active last comes first.
    private final List<Integer> mSortedAudioPlaybackClientUids = new ArrayList<>();

    PlayerStateMonitor(Set<Integer> ignoredAudioUsageTypes) {
        mIgnoredAudioUsageTypes = Set.copyOf(ignoredAudioUsageTypes);
    }

    void registerListener(Listener listener, Poster poster) {
        synchronized (mLock) {
            mListenerMap.put(listener, poster);
        }
    }

    void unregisterListener(Listener listener) {
        synchronized (mLock) {
            mListenerMap.remove(listener);
        }
    }

    List<Integer> getSortedAudioPlaybackClientUids() {
        synchronized (mLock) {
            return new ArrayList<>(mSortedAudioPlaybackClientUids);
        }
    }

    boolean hasUidPlayedAudioLast(int uid) {
        synchronized (mLock) {
            return !mSortedAudioPlaybackClientUids.isEmpty()
                    && uid == mSortedAudioPlaybackClientUids.get(0);
        }
    }

    boolean isPlaybackActive(int uid) {
        synchronized (mLock) {
            return mActiveAudioUids.contains(uid);
        }
    }

    void cleanUpAudioPlaybackUids(int mediaButtonSessionUid) {
        synchronized (mLock) {
            int userId = C.userIdOf(mediaButtonSessionUid);
            for (int i = mSortedAudioPlaybackClientUids.size() - 1; i >= 0; i--) {
                if (mSortedAudioPlaybackClientUids.get(i) == mediaButtonSessionUid) {
                    break;
                }
                int uid = mSortedAudioPlaybackClientUids.get(i);
                if (userId == C.userIdOf(uid) && !mActiveAudioUids.contains(uid)) {
                    // Inactive and started before the media button session's
                    // playback: can no longer be the last played media app.
                    mSortedAudioPlaybackClientUids.remove(i);
                }
            }
        }
    }

    /** AudioManagerPlaybackListener.onPlaybackConfigChanged. */
    void onPlaybackConfigChanged(List<PlayerConfig> configs) {
        synchronized (mLock) {
            // Update mActiveAudioUids
            mActiveAudioUids.clear();
            Map<Integer, PlayerConfig> activeAudioPlaybackConfigs = new TreeMap<>();
            for (PlayerConfig config : configs) {
                if (config.active && !mIgnoredAudioUsageTypes.contains(config.usage)) {
                    mActiveAudioUids.add(config.clientUid);
                    activeAudioPlaybackConfigs.put(config.playerInterfaceId, config);
                }
            }
            // Update mSortedAudioPlaybackClientUids.
            for (PlayerConfig config : activeAudioPlaybackConfigs.values()) {
                final int uid = config.clientUid;
                if (!mPrevActiveAudioPlaybackConfigs.containsKey(config.playerInterfaceId)) {
                    // New active audio playback.
                    int index = mSortedAudioPlaybackClientUids.indexOf(uid);
                    if (index == 0) {
                        // It's the lastly played music app already. Skip updating.
                        continue;
                    } else if (index > 0) {
                        mSortedAudioPlaybackClientUids.remove(index);
                    }
                    mSortedAudioPlaybackClientUids.add(0, uid);
                }
            }
            if (mActiveAudioUids.size() > 0
                    && !mActiveAudioUids.contains(mSortedAudioPlaybackClientUids.get(0))) {
                int firstActiveUid = -1;
                int firstActiveUidIndex = -1;
                for (int i = 1; i < mSortedAudioPlaybackClientUids.size(); ++i) {
                    int uid = mSortedAudioPlaybackClientUids.get(i);
                    if (mActiveAudioUids.contains(uid)) {
                        firstActiveUidIndex = i;
                        firstActiveUid = uid;
                        break;
                    }
                }
                for (int i = firstActiveUidIndex; i > 0; --i) {
                    mSortedAudioPlaybackClientUids.set(i, mSortedAudioPlaybackClientUids.get(i - 1));
                }
                mSortedAudioPlaybackClientUids.set(0, firstActiveUid);
            }
            // Notify the active state change of audio players.
            for (PlayerConfig config : configs) {
                final int pii = config.playerInterfaceId;
                boolean wasActive = mPrevActiveAudioPlaybackConfigs.remove(pii) != null;
                if (wasActive != config.active) {
                    sendLocked(config, /* isRemoved= */ false);
                }
            }
            for (PlayerConfig config : mPrevActiveAudioPlaybackConfigs.values()) {
                sendLocked(config, /* isRemoved= */ true);
            }
            // Update mPrevActiveAudioPlaybackConfigs
            mPrevActiveAudioPlaybackConfigs = activeAudioPlaybackConfigs;
        }
    }

    private void sendLocked(PlayerConfig config, boolean isRemoved) {
        for (Map.Entry<Listener, Poster> e : mListenerMap.entrySet()) {
            final Listener l = e.getKey();
            e.getValue().post(() -> l.onAudioPlayerActiveStateChanged(config, isRemoved));
        }
    }

    String dump() {
        synchronized (mLock) {
            return "Audio playback (lastly played comes first) " + mSortedAudioPlaybackClientUids
                    + " active=" + mActiveAudioUids;
        }
    }
}
