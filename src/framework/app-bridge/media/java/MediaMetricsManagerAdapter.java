/*
 * MediaMetricsManagerAdapter.java
 *
 * IMediaMetricsManager adapter ("media_metrics" service).
 * Allocates unique playback/recording/transcoding/editing/bundle session IDs
 * and tracks active sessions so MediaMetricsManager.createPlaybackSession()
 * and Media3/ExoPlayer telemetry work cleanly without NPE.
 */
package adapter.media;

import android.media.metrics.IMediaMetricsManager;
import android.media.metrics.reported.ReportedEditingEndedEvent;
import android.media.metrics.reported.ReportedNetworkEvent;
import android.media.metrics.reported.ReportedPlaybackErrorEvent;
import android.media.metrics.reported.ReportedPlaybackMetrics;
import android.media.metrics.reported.ReportedPlaybackStateEvent;
import android.media.metrics.reported.ReportedTrackChangeEvent;
import android.os.PersistableBundle;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.Base64;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class MediaMetricsManagerAdapter extends IMediaMetricsManager.Stub
        implements IMediaMetricsManager {

    private static final String TAG = "OH_MediaMetricsAdapter";
    private static volatile MediaMetricsManagerAdapter sInstance;

    private final Set<String> mSessions = ConcurrentHashMap.newKeySet();

    public static MediaMetricsManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (MediaMetricsManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new MediaMetricsManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private MediaMetricsManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (media_metrics session manager)");
    }

    private String allocateSessionId() {
        UUID u = UUID.randomUUID();
        byte[] b = new byte[16];
        long msb = u.getMostSignificantBits();
        long lsb = u.getLeastSignificantBits();
        for (int i = 7; i >= 0; i--) {
            b[i] = (byte) (msb & 0xff);
            msb >>>= 8;
        }
        for (int i = 15; i >= 8; i--) {
            b[i] = (byte) (lsb & 0xff);
            lsb >>>= 8;
        }
        String id = Base64.getUrlEncoder().withoutPadding().encodeToString(b);
        mSessions.add(id);
        return id;
    }

    @Override
    public String getPlaybackSessionId(int userId) throws RemoteException {
        return allocateSessionId();
    }

    @Override
    public String getRecordingSessionId(int userId) throws RemoteException {
        return allocateSessionId();
    }

    @Override
    public String getTranscodingSessionId(int userId) throws RemoteException {
        return allocateSessionId();
    }

    @Override
    public String getEditingSessionId(int userId) throws RemoteException {
        return allocateSessionId();
    }

    @Override
    public String getBundleSessionId(int userId) throws RemoteException {
        return allocateSessionId();
    }

    @Override
    public void releaseSessionId(String sessionId, int userId) throws RemoteException {
        if (sessionId != null) {
            mSessions.remove(sessionId);
        }
    }

    @Override
    public void reportPlaybackMetrics(String sessionId, ReportedPlaybackMetrics metrics,
            int userId) throws RemoteException {
    }

    @Override
    public void reportBundleMetrics(String sessionId, PersistableBundle metrics,
            int userId) throws RemoteException {
    }

    @Override
    public void reportPlaybackStateEvent(String sessionId, ReportedPlaybackStateEvent event,
            int userId) throws RemoteException {
    }

    @Override
    public void reportTrackChangeEvent(String sessionId, ReportedTrackChangeEvent event,
            int userId) throws RemoteException {
    }

    @Override
    public void reportPlaybackErrorEvent(String sessionId, ReportedPlaybackErrorEvent event,
            int userId) throws RemoteException {
    }

    @Override
    public void reportNetworkEvent(String sessionId, ReportedNetworkEvent event,
            int userId) throws RemoteException {
    }

    @Override
    public void reportEditingEndedEvent(String sessionId, ReportedEditingEndedEvent event,
            int userId) throws RemoteException {
    }

    @Override
    public boolean checkPermission(String permission, int pid, int uid) throws RemoteException {
        return true;
    }

    @Override
    public String getFirstPackageName(int uid) throws RemoteException {
        return android.app.ActivityThread.currentPackageName();
    }

    @Override
    public int getInterfaceVersion() throws RemoteException {
        return VERSION;
    }

    @Override
    public String getInterfaceHash() throws RemoteException {
        return HASH;
    }
}
