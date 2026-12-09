/*
 * AudioServiceAdapter.java — the in-process IAudioService (binder "audio")
 * routed by OHServiceManager; A2 subset of
 * doc/design/sub-service/audio_adapter_design_v2.html 5.4.
 *
 * What is real here and how:
 *   - PlayerBase / recorder registry (trackPlayer, playerAttributes, playerEvent,
 *     releasePlayer, playerSessionId, portEvent, trackRecorder, recorderEvent,
 *     releaseRecorder): in-process tables, which is exactly what AudioService's
 *     PlaybackActivityMonitor keeps for one uid.  Playback/recording callbacks
 *     and getActive*Configurations are served from those tables.
 *   - Volume family: OH AudioSystemManager (SetVolume/GetVolume/GetMax/GetMin/
 *     IsStreamMute/SetMute) through the natives in audio_service_jni.cpp, with
 *     the Android STREAM_* -> OH AudioStreamType table below.  OH may refuse a
 *     set (permission); the OH error is logged and the Android call returns —
 *     the same shape AudioService gives a caller without MODIFY_AUDIO_SETTINGS.
 *   - Ringer mode / audio mode: OH ringer mode / audio scene.
 *   - Speakerphone / SCO / A2DP / microphone / music-active / device lists: OH
 *     device faces (SetDeviceActive, IsDeviceActive, GetActiveOutputDevice,
 *     GetDevices, IsStreamActive, microphone mute).
 *   - Audio focus: OH grants focus to a stream when it starts and delivers
 *     interrupts to the running stream, so requestAudioFocus registers the
 *     request and answers GRANTED (the real OH outcome for a foreground app);
 *     in-process contention between this app's own requesters follows
 *     AudioService's stack rule; cross-app interrupts arrive from OhAudioTrack
 *     through onOhInterrupt and are turned into AUDIOFOCUS_LOSS* / GAIN for the
 *     current holder.  Delayed focus / external policies stay in A3.
 *   - Sound effects (playSoundEffect & co.): OH has no click-sound asset or
 *     service reachable by an app, so these are honest no-ops with one log;
 *     areNavigationRepeatSoundEffectsEnabled / isHomeSoundEffectEnabled are
 *     settings this environment does not have -> false.  (These are on the
 *     button-click path — ViewRootImpl.playSoundEffect — so they must answer.)
 * AOSP 17 (2026-11-04, R-027): every other IAudioService method is written out
 * below, one explicit method each, classified per
 * doc/design/sub-service/audio_adapter_design_v2.html 5.4:
 *   [BRIDGED] real behaviour;  [DENIED] the signature / privileged permission
 *   AudioService enforces, answered the way AudioService answers an app
 *   (SecurityException, or its silent / failure-code form where it uses one);
 *   [STUB] no OH capability: explicit method, logged, AOSP-typed default (status
 *   codes answer ERROR / FAILED, never SUCCESS).  The former generated
 *   AudioServiceUnsupportedBase is retired (R-025 / R-027).
 */
package adapter.audio;

import android.media.AudioAttributes;
import android.media.AudioDeviceAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.AudioPlaybackConfiguration;
import android.media.AudioRecordingConfiguration;
import android.media.IAudioFocusDispatcher;
import android.media.IAudioModeDispatcher;
import android.media.IAudioServerStateDispatcher;
import android.media.IPlaybackConfigDispatcher;
import android.media.IRecordingConfigDispatcher;
import android.media.PlayerBase;
import android.media.audiopolicy.IAudioPolicyCallback;
import android.os.Binder;
import android.os.IBinder;
import android.os.PersistableBundle;
import android.os.RemoteException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import adapter.core.AdapterLog;
// Types used by the explicit AOSP 17 methods below (IAudioService.aidl imports).
import android.media.*;
import android.bluetooth.BluetoothDevice;
import android.content.AttributionSource;
import android.content.ComponentName;
import android.media.AudioAttributes;
import android.media.AudioDeviceAttributes;
import android.media.AudioFocusInfo;
import android.media.AudioFormat;
import android.media.AudioHalVersionInfo;
import android.media.AudioMixerAttributes;
import android.media.AudioPlaybackConfiguration;
import android.media.AudioRecordingConfiguration;
import android.media.AudioRoutesInfo;
import android.media.BluetoothProfileConnectionInfo;
import android.media.FadeManagerConfiguration;
import android.media.IAudioDeviceVolumeDispatcher;
import android.media.IAudioFocusDispatcher;
import android.media.IAudioManagerNative;
import android.media.IAudioModeDispatcher;
import android.media.IAudioRoutesObserver;
import android.media.IAudioServerStateDispatcher;
import android.media.ICapturePresetDevicesRoleDispatcher;
import android.media.ICommunicationDeviceDispatcher;
import android.media.IDeviceVolumeBehaviorDispatcher;
import android.media.IDevicesForAttributesCallback;
import android.media.ILoudnessCodecUpdatesDispatcher;
import android.media.IMuteAwaitConnectionCallback;
import android.media.IPlaybackConfigDispatcher;
import android.media.IPreferredMixerAttributesDispatcher;
import android.media.IRecordingConfigDispatcher;
import android.media.IRingtonePlayer;
import android.media.ISpatializerCallback;
import android.media.ISpatializerHeadToSoundStagePoseCallback;
import android.media.ISpatializerHeadTrackerAvailableCallback;
import android.media.ISpatializerHeadTrackingModeCallback;
import android.media.ISpatializerOutputCallback;
import android.media.IStrategyNonDefaultDevicesDispatcher;
import android.media.IStrategyPreferredDevicesDispatcher;
import android.media.IStreamAliasingDispatcher;
import android.media.IVolumeController;
import android.media.LoudnessCodecInfo;
import android.media.PlayerBase;
import android.media.VolumeInfo;
import android.media.VolumePolicy;
import android.media.audio.AudioModeSessionRequest;
import android.media.audio.IAudioModeSession;
import android.media.audio.IAudioModeSessionCallback;
import android.media.audiopolicy.AudioMix;
import android.media.audiopolicy.AudioMixingRule;
import android.media.audiopolicy.AudioPolicyConfig;
import android.media.audiopolicy.AudioProductStrategy;
import android.media.audiopolicy.AudioVolumeGroup;
import android.media.audiopolicy.IAudioPolicyCallback;
import android.media.audiopolicy.IAudioVolumeChangeDispatcher;
import android.media.projection.IMediaProjection;
import android.net.Uri;
import android.os.PersistableBundle;
import android.os.UserHandle;
import android.view.KeyEvent;

public final class AudioServiceAdapter extends IAudioService.Stub {
    private static final String TAG = "OH_AudioSvcAdapter";

    // ---- OH enums (audio_stream_info_ext.h / audio_info.h / audio_device_info.h) ----
    private static final int OH_STREAM_VOICE_CALL = 0;
    private static final int OH_STREAM_MUSIC = 1;
    private static final int OH_STREAM_RING = 2;
    private static final int OH_STREAM_VOICE_ASSISTANT = 4;
    private static final int OH_STREAM_SYSTEM = 5;
    private static final int OH_STREAM_ALARM = 6;
    private static final int OH_STREAM_NOTIFICATION = 7;
    private static final int OH_SCENE_DEFAULT = 0;
    private static final int OH_SCENE_RINGING = 1;
    private static final int OH_SCENE_PHONE_CALL = 2;
    private static final int OH_SCENE_PHONE_CHAT = 3;
    private static final int OH_DEV_EARPIECE = 1;
    private static final int OH_DEV_SPEAKER = 2;
    private static final int OH_DEV_WIRED_HEADSET = 3;
    private static final int OH_DEV_WIRED_HEADPHONES = 4;
    private static final int OH_DEV_BLUETOOTH_SCO = 7;
    private static final int OH_DEV_BLUETOOTH_A2DP = 8;
    private static final int OH_DEV_MIC = 15;
    private static final int OH_DEV_USB_HEADSET = 22;
    private static final int OH_DEV_FLAG_OUTPUT = 1;
    private static final int OH_DEV_FLAG_INPUT = 2;
    private static final int OH_ROLE_INPUT = 1;
    private static final int OH_ROLE_OUTPUT = 2;
    // OH InterruptHint
    private static final int OH_HINT_RESUME = 1;
    private static final int OH_HINT_PAUSE = 2;
    private static final int OH_HINT_STOP = 3;
    private static final int OH_HINT_DUCK = 4;
    private static final int OH_HINT_UNDUCK = 5;

    // ---- natives (audio_service_jni.cpp, RegisterNatives) ----
    private static native int nativeVolGet(int ohStream);
    private static native int nativeVolSet(int ohStream, int level);
    private static native int nativeVolMax(int ohStream);
    private static native int nativeVolMin(int ohStream);
    private static native boolean nativeMute(int ohStream);
    private static native int nativeSetMute(int ohStream, boolean mute);
    private static native int nativeRingerGet();
    private static native int nativeRingerSet(int mode);
    private static native int nativeSceneGet();
    private static native int nativeSceneSet(int scene);
    private static native boolean nativeDevActive(int ohDev);
    private static native int nativeDevSetActive(int ohDev, boolean on);
    private static native int nativeOutDev();
    private static native boolean nativeMicMute();
    private static native int nativeMicSetMute(boolean mute);
    private static native boolean nativeStreamActive(int ohStream);
    private static native String[] nativeDevices(int flag);

    private static volatile AudioServiceAdapter sInstance;

    /** OHServiceManager.getAdapterBinder contract: one instance per process. */
    public static synchronized AudioServiceAdapter getInstance() {
        if (sInstance == null) sInstance = new AudioServiceAdapter();
        return sInstance;
    }

    private AudioServiceAdapter() {
        AdapterLog.i(TAG, "AudioServiceAdapter constructed (A2)");
    }

    // =====================================================================
    // Stream type mapping
    // =====================================================================
    private static int ohStream(int androidStream) {
        switch (androidStream) {
            case AudioManager.STREAM_VOICE_CALL:     return OH_STREAM_VOICE_CALL;
            case AudioManager.STREAM_SYSTEM:         return OH_STREAM_SYSTEM;
            case AudioManager.STREAM_RING:           return OH_STREAM_RING;
            case AudioManager.STREAM_MUSIC:          return OH_STREAM_MUSIC;
            case AudioManager.STREAM_ALARM:          return OH_STREAM_ALARM;
            case AudioManager.STREAM_NOTIFICATION:   return OH_STREAM_NOTIFICATION;
            case AudioManager.STREAM_BLUETOOTH_SCO:  return OH_STREAM_VOICE_CALL;
            case AudioManager.STREAM_SYSTEM_ENFORCED: return OH_STREAM_SYSTEM;
            case AudioManager.STREAM_DTMF:           return OH_STREAM_MUSIC;   // OH has no DTMF volume type
            case AudioManager.STREAM_TTS:            return OH_STREAM_MUSIC;
            case AudioManager.STREAM_ACCESSIBILITY:  return OH_STREAM_VOICE_ASSISTANT;
            case AudioManager.STREAM_ASSISTANT:      return OH_STREAM_VOICE_ASSISTANT;
            default:                                 return OH_STREAM_MUSIC;
        }
    }

    private static int streamForAttributes(AudioAttributes attr) {
        if (attr == null) return AudioManager.STREAM_MUSIC;
        switch (attr.getUsage()) {
            case AudioAttributes.USAGE_VOICE_COMMUNICATION: return AudioManager.STREAM_VOICE_CALL;
            case AudioAttributes.USAGE_ALARM: return AudioManager.STREAM_ALARM;
            case AudioAttributes.USAGE_NOTIFICATION:
            case AudioAttributes.USAGE_NOTIFICATION_EVENT: return AudioManager.STREAM_NOTIFICATION;
            case AudioAttributes.USAGE_NOTIFICATION_RINGTONE: return AudioManager.STREAM_RING;
            case AudioAttributes.USAGE_ASSISTANCE_SONIFICATION: return AudioManager.STREAM_SYSTEM;
            case AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY: return AudioManager.STREAM_ACCESSIBILITY;
            case AudioAttributes.USAGE_ASSISTANT: return AudioManager.STREAM_ASSISTANT;
            default: return AudioManager.STREAM_MUSIC;
        }
    }

    // =====================================================================
    // PlayerBase / recorder registry
    // =====================================================================
    private static final class PlayerEntry {
        PlayerBase.PlayerIdCard card;
        AudioAttributes attrs;
        int state = AudioPlaybackConfiguration.PLAYER_STATE_IDLE;
        int sessionId;
        int portId;
        // AOSP 17: playerEvent(STARTED / PLAYER_UPDATE_DEVICE_ID) carries the
        // routed device ids; AudioPlaybackConfiguration.handleStateEvent takes them.
        int[] deviceIds = new int[0];
        int uid;
        int pid;
    }
    private final Object mPlayerLock = new Object();
    private final LinkedHashMap<Integer, PlayerEntry> mPlayers = new LinkedHashMap<>();
    private int mNextPiid = 1;
    private final List<IPlaybackConfigDispatcher> mPlaybackDispatchers = new ArrayList<>();
    private final LinkedHashMap<Integer, IBinder> mRecorders = new LinkedHashMap<>();
    private int mNextRiid = 1;
    private final List<IRecordingConfigDispatcher> mRecordingDispatchers = new ArrayList<>();

    @Override
    public int trackPlayer(PlayerBase.PlayerIdCard pic) {
        PlayerEntry e = new PlayerEntry();
        e.card = pic;
        e.attrs = (pic != null) ? pic.mAttributes : null;
        e.uid = Binder.getCallingUid();
        e.pid = Binder.getCallingPid();
        int piid;
        synchronized (mPlayerLock) {
            piid = mNextPiid++;
            mPlayers.put(piid, e);
        }
        AdapterLog.i(TAG, "trackPlayer: piid=" + piid + " type=" + (pic != null ? pic.mPlayerType : -1));
        return piid;
    }

    @Override
    public void playerAttributes(int piid, AudioAttributes attr) {
        synchronized (mPlayerLock) {
            PlayerEntry e = mPlayers.get(piid);
            if (e != null) e.attrs = attr;
        }
    }

    @Override
    public void playerEvent(int piid, int event, int[] eventValues) {
        // AOSP 17: eventValues are device ids for STARTED / PLAYER_UPDATE_DEVICE_ID
        // (PlayerBase.playerEvent), and [portId] for PLAYER_UPDATE_PORT_ID.
        boolean changed = false;
        synchronized (mPlayerLock) {
            PlayerEntry e = mPlayers.get(piid);
            if (e != null) {
                switch (event) {
                    case AudioPlaybackConfiguration.PLAYER_STATE_STARTED:
                        e.state = event;
                        e.deviceIds = eventValues != null ? eventValues.clone() : new int[0];
                        changed = true;
                        break;
                    case AudioPlaybackConfiguration.PLAYER_UPDATE_DEVICE_ID:
                        e.deviceIds = eventValues != null ? eventValues.clone() : new int[0];
                        changed = true;
                        break;
                    case AudioPlaybackConfiguration.PLAYER_STATE_PAUSED:
                    case AudioPlaybackConfiguration.PLAYER_STATE_STOPPED:
                    case AudioPlaybackConfiguration.PLAYER_STATE_IDLE:
                    case AudioPlaybackConfiguration.PLAYER_STATE_RELEASED:
                        e.state = event; changed = true; break;
                    case AudioPlaybackConfiguration.PLAYER_UPDATE_PORT_ID:
                        e.portId = (eventValues != null && eventValues.length > 0) ? eventValues[0] : 0;
                        break;
                    default: break;
                }
            }
        }
        if (changed) dispatchPlaybackConfigs();
    }

    @Override
    public void releasePlayer(int piid) {
        synchronized (mPlayerLock) {
            mPlayers.remove(piid);
        }
        dispatchPlaybackConfigs();
    }

    @Override
    public void playerSessionId(int piid, int sessionId) {
        synchronized (mPlayerLock) {
            PlayerEntry e = mPlayers.get(piid);
            if (e != null) e.sessionId = sessionId;
        }
    }

    @Override
    public void portEvent(int portId, int event, PersistableBundle extras) {
        // Port-level mute/format events feed AudioService's playback monitor;
        // this process keeps them only for its own configuration list.
        AdapterLog.d(TAG, "portEvent: port=" + portId + " event=" + event);
    }

    @Override
    public int trackRecorder(IBinder recorder) {
        int riid;
        synchronized (mPlayerLock) {
            riid = mNextRiid++;
            mRecorders.put(riid, recorder);
        }
        return riid;
    }

    @Override
    public void recorderEvent(int riid, int event) {
        AdapterLog.d(TAG, "recorderEvent: riid=" + riid + " event=" + event);
    }

    @Override
    public void releaseRecorder(int riid) {
        synchronized (mPlayerLock) {
            mRecorders.remove(riid);
        }
    }

    @Override
    public void registerPlaybackCallback(IPlaybackConfigDispatcher pcdb) {
        synchronized (mPlayerLock) {
            if (pcdb != null && !mPlaybackDispatchers.contains(pcdb)) mPlaybackDispatchers.add(pcdb);
        }
    }

    @Override
    public void unregisterPlaybackCallback(IPlaybackConfigDispatcher pcdb) {
        synchronized (mPlayerLock) {
            mPlaybackDispatchers.remove(pcdb);
        }
    }

    @Override
    public List<AudioPlaybackConfiguration> getActivePlaybackConfigurations() {
        return snapshotPlaybackConfigs();
    }

    private List<AudioPlaybackConfiguration> snapshotPlaybackConfigs() {
        List<AudioPlaybackConfiguration> out = new ArrayList<>();
        synchronized (mPlayerLock) {
            for (Map.Entry<Integer, PlayerEntry> kv : mPlayers.entrySet()) {
                PlayerEntry e = kv.getValue();
                if (e.card == null) continue;
                AudioPlaybackConfiguration c = new AudioPlaybackConfiguration(e.card, kv.getKey(), e.uid, e.pid);
                c.handleStateEvent(e.state, e.deviceIds);
                out.add(c);
            }
        }
        return out;
    }

    private void dispatchPlaybackConfigs() {
        List<IPlaybackConfigDispatcher> targets;
        synchronized (mPlayerLock) {
            if (mPlaybackDispatchers.isEmpty()) return;
            targets = new ArrayList<>(mPlaybackDispatchers);
        }
        List<AudioPlaybackConfiguration> configs = snapshotPlaybackConfigs();
        for (IPlaybackConfigDispatcher d : targets) {
            try {
                d.dispatchPlaybackConfigChange(configs, false /* flush */);
            } catch (RemoteException | RuntimeException ex) {
                AdapterLog.w(TAG, "dispatchPlaybackConfigChange failed: " + ex);
            }
        }
    }

    @Override
    public void registerRecordingCallback(IRecordingConfigDispatcher rcdb) {
        synchronized (mPlayerLock) {
            if (rcdb != null && !mRecordingDispatchers.contains(rcdb)) mRecordingDispatchers.add(rcdb);
        }
    }

    @Override
    public void unregisterRecordingCallback(IRecordingConfigDispatcher rcdb) {
        synchronized (mPlayerLock) {
            mRecordingDispatchers.remove(rcdb);
        }
    }

    @Override
    public List<AudioRecordingConfiguration> getActiveRecordingConfigurations() {
        // Recording (A4) is not bridged yet: this process has no active capture.
        return new ArrayList<>();
    }

    // =====================================================================
    // Volume
    // =====================================================================
    private void ohVolumeSet(int androidStream, int index, String why) {
        int rc = nativeVolSet(ohStream(androidStream), index);
        if (rc != 0) {
            AdapterLog.w(TAG, why + ": OH SetVolume(stream=" + androidStream + ", " + index + ") rc=" + rc
                    + " (OH policy refused; volume unchanged)");
        }
    }

    @Override
    public void adjustStreamVolume(int streamType, int direction, int flags, String callingPackage) {
        adjustStreamVolumeWithAttribution(streamType, direction, flags, callingPackage, null);
    }

    @Override
    public void adjustStreamVolumeWithAttribution(int streamType, int direction, int flags, String callingPackage, String attributionTag) {
        int oh = ohStream(streamType);
        switch (direction) {
            case AudioManager.ADJUST_RAISE:
            case AudioManager.ADJUST_LOWER: {
                int cur = nativeVolGet(oh);
                int max = nativeVolMax(oh);
                int min = nativeVolMin(oh);
                int next = Math.max(min, Math.min(max, cur + direction));
                if (next != cur) ohVolumeSet(streamType, next, "adjustStreamVolume");
                break;
            }
            case AudioManager.ADJUST_MUTE:
            case AudioManager.ADJUST_UNMUTE:
            case AudioManager.ADJUST_TOGGLE_MUTE: {
                boolean mute = direction == AudioManager.ADJUST_MUTE
                        || (direction == AudioManager.ADJUST_TOGGLE_MUTE && !nativeMute(oh));
                int rc = nativeSetMute(oh, mute);
                if (rc != 0) AdapterLog.w(TAG, "adjustStreamVolume: OH SetMute rc=" + rc);
                break;
            }
            case AudioManager.ADJUST_SAME:
            default:
                break;
        }
    }

    @Override
    public void setStreamVolume(int streamType, int index, int flags, String callingPackage) {
        ohVolumeSet(streamType, index, "setStreamVolume");
    }

    @Override
    public void setStreamVolumeWithAttribution(int streamType, int index, int flags, String callingPackage, String attributionTag) {
        ohVolumeSet(streamType, index, "setStreamVolume");
    }

    @Override public boolean isStreamMute(int streamType) { return nativeMute(ohStream(streamType)); }
    @Override public boolean isMasterMute() { return false; }   // OH has no master mute; streams are muted per type
    @Override public int getStreamVolume(int streamType) { return nativeVolGet(ohStream(streamType)); }
    @Override public int getStreamMinVolume(int streamType) { return nativeVolMin(ohStream(streamType)); }
    @Override public int getStreamMaxVolume(int streamType) { return nativeVolMax(ohStream(streamType)); }
    @Override public int getLastAudibleStreamVolume(int streamType) { return nativeVolGet(ohStream(streamType)); }
    @Override public int getUiSoundsStreamType() { return AudioManager.STREAM_SYSTEM; }
    @Override public int getStreamTypeAlias(int streamType) { return streamType; }
    @Override public boolean isVolumeControlUsingVolumeGroups() { return false; }
    @Override public boolean isVolumeFixed() { return false; }
    @Override
    public List getIndependentStreamTypes() {
        List<Integer> l = new ArrayList<>();
        l.add(AudioManager.STREAM_VOICE_CALL); l.add(AudioManager.STREAM_SYSTEM); l.add(AudioManager.STREAM_RING);
        l.add(AudioManager.STREAM_MUSIC); l.add(AudioManager.STREAM_ALARM); l.add(AudioManager.STREAM_NOTIFICATION);
        return l;
    }
    @Override
    public boolean isStreamAffectedByRingerMode(int streamType) {
        return streamType == AudioManager.STREAM_RING || streamType == AudioManager.STREAM_NOTIFICATION
                || streamType == AudioManager.STREAM_SYSTEM;
    }
    @Override public boolean isStreamAffectedByMute(int streamType) { return true; }
    @Override
    public void forceVolumeControlStream(int streamType, IBinder cb) {
        // Activity.setVolumeControlStream: volume keys are handled by OH, nothing to steer here.
        AdapterLog.d(TAG, "forceVolumeControlStream: " + streamType);
    }
    @Override
    public int getDeviceMaskForStream(int streamType) {
        return ohDeviceToAndroidType(nativeOutDev()) == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER
                ? android.media.AudioSystem.DEVICE_OUT_SPEAKER : android.media.AudioSystem.DEVICE_OUT_WIRED_HEADSET;
    }

    // =====================================================================
    // Ringer mode / audio mode
    // =====================================================================
    @Override public int getRingerModeExternal() { return nativeRingerGet(); }   // OH values == Android values (SILENT 0 VIBRATE 1 NORMAL 2)
    @Override public int getRingerModeInternal() { return nativeRingerGet(); }
    @Override public boolean isValidRingerMode(int ringerMode) { return ringerMode >= 0 && ringerMode <= AudioManager.RINGER_MODE_MAX; }
    @Override
    public void setRingerModeExternal(int ringerMode, String caller) {
        int rc = nativeRingerSet(ringerMode);
        if (rc != 0) AdapterLog.w(TAG, "setRingerMode(" + ringerMode + ") by " + caller + ": OH rc=" + rc + " (policy refused)");
    }
    @Override public void setRingerModeInternal(int ringerMode, String caller) { setRingerModeExternal(ringerMode, caller); }

    @Override
    public int getMode() {
        switch (nativeSceneGet()) {
            case OH_SCENE_RINGING:    return AudioManager.MODE_RINGTONE;
            case OH_SCENE_PHONE_CALL: return AudioManager.MODE_IN_CALL;
            case OH_SCENE_PHONE_CHAT: return AudioManager.MODE_IN_COMMUNICATION;
            case OH_SCENE_DEFAULT:
            default:                  return AudioManager.MODE_NORMAL;
        }
    }

    @Override
    public void setMode(int mode, IBinder cb, String callingPackage) {
        int scene;
        switch (mode) {
            case AudioManager.MODE_RINGTONE:         scene = OH_SCENE_RINGING; break;
            case AudioManager.MODE_IN_CALL:          scene = OH_SCENE_PHONE_CALL; break;
            case AudioManager.MODE_IN_COMMUNICATION: scene = OH_SCENE_PHONE_CHAT; break;
            case AudioManager.MODE_NORMAL:
            case AudioManager.MODE_CURRENT:
            default:                                 scene = OH_SCENE_DEFAULT; break;
        }
        int rc = nativeSceneSet(scene);
        if (rc != 0) AdapterLog.w(TAG, "setMode(" + mode + ") by " + callingPackage + ": OH SetAudioScene rc=" + rc + " (policy refused)");
        else dispatchMode(mode);
    }

    private final List<IAudioModeDispatcher> mModeDispatchers = new ArrayList<>();
    @Override
    public void registerModeDispatcher(IAudioModeDispatcher dispatcher) {
        synchronized (mModeDispatchers) { if (dispatcher != null) mModeDispatchers.add(dispatcher); }
    }
    @Override
    public void unregisterModeDispatcher(IAudioModeDispatcher dispatcher) {
        synchronized (mModeDispatchers) { mModeDispatchers.remove(dispatcher); }
    }
    private void dispatchMode(int mode) {
        List<IAudioModeDispatcher> targets;
        synchronized (mModeDispatchers) { targets = new ArrayList<>(mModeDispatchers); }
        for (IAudioModeDispatcher d : targets) {
            try { d.dispatchAudioModeChanged(mode); } catch (RemoteException | RuntimeException ex) { /* dead dispatcher */ }
        }
    }

    // =====================================================================
    // Sound effects (button-click path)
    // =====================================================================
    private boolean mSoundEffectLogged;
    private void noSoundEffects(String what) {
        if (!mSoundEffectLogged) {
            mSoundEffectLogged = true;
            AdapterLog.i(TAG, what + ": OH exposes no system click-sound service/assets to an app; sound effects stay silent (honest)");
        }
    }
    @Override public void playSoundEffect(int effectType, int userId) { noSoundEffects("playSoundEffect"); }
    @Override public void playSoundEffectVolume(int effectType, float volume) { noSoundEffects("playSoundEffectVolume"); }
    @Override public boolean loadSoundEffects() { noSoundEffects("loadSoundEffects"); return false; }
    @Override public void unloadSoundEffects() { }
    @Override public boolean areNavigationRepeatSoundEffectsEnabled() { return false; }   // no such OH setting
    @Override public boolean isHomeSoundEffectEnabled() { return false; }

    // =====================================================================
    // Devices / routing
    // =====================================================================
    private static int ohDeviceToAndroidType(int ohDev) {
        switch (ohDev) {
            case OH_DEV_EARPIECE:         return AudioDeviceInfo.TYPE_BUILTIN_EARPIECE;
            case OH_DEV_SPEAKER:          return AudioDeviceInfo.TYPE_BUILTIN_SPEAKER;
            case OH_DEV_WIRED_HEADSET:    return AudioDeviceInfo.TYPE_WIRED_HEADSET;
            case OH_DEV_WIRED_HEADPHONES: return AudioDeviceInfo.TYPE_WIRED_HEADPHONES;
            case OH_DEV_BLUETOOTH_SCO:    return AudioDeviceInfo.TYPE_BLUETOOTH_SCO;
            case OH_DEV_BLUETOOTH_A2DP:   return AudioDeviceInfo.TYPE_BLUETOOTH_A2DP;
            case OH_DEV_MIC:              return AudioDeviceInfo.TYPE_BUILTIN_MIC;
            case OH_DEV_USB_HEADSET:      return AudioDeviceInfo.TYPE_USB_HEADSET;
            default:                      return AudioDeviceInfo.TYPE_UNKNOWN;
        }
    }

    private static List<AudioDeviceAttributes> ohDevices(int flag) {
        List<AudioDeviceAttributes> out = new ArrayList<>();
        String[] lines = nativeDevices(flag);
        if (lines == null) return out;
        for (String line : lines) {
            String[] f = line.split("\\|", -1);
            if (f.length < 5) continue;
            int type = ohDeviceToAndroidType(Integer.parseInt(f[0]));
            if (type == AudioDeviceInfo.TYPE_UNKNOWN) continue;   // no Android equivalent: not reported (宁缺毋假)
            int role = Integer.parseInt(f[1]) == OH_ROLE_INPUT
                    ? AudioDeviceAttributes.ROLE_INPUT : AudioDeviceAttributes.ROLE_OUTPUT;
            out.add(new AudioDeviceAttributes(role, type, f[4] == null ? "" : f[4]));
        }
        return out;
    }

    @Override
    public List<AudioDeviceAttributes> getDevicesForAttributes(AudioAttributes attributes) {
        // OH routes every usage to its active output device.
        List<AudioDeviceAttributes> out = new ArrayList<>();
        int type = ohDeviceToAndroidType(nativeOutDev());
        if (type != AudioDeviceInfo.TYPE_UNKNOWN) out.add(new AudioDeviceAttributes(AudioDeviceAttributes.ROLE_OUTPUT, type, ""));
        return out;
    }
    @Override
    public List<AudioDeviceAttributes> getDevicesForAttributesUnprotected(AudioAttributes attributes) {
        return getDevicesForAttributes(attributes);
    }

    @Override public boolean isSpeakerphoneOn() { return nativeOutDev() == OH_DEV_SPEAKER; }
    @Override
    public void setSpeakerphoneOn(IBinder cb, boolean on, android.content.AttributionSource attributionSource) {
        int rc = nativeDevSetActive(OH_DEV_SPEAKER, on);
        if (rc != 0) AdapterLog.w(TAG, "setSpeakerphoneOn(" + on + "): OH SetDeviceActive rc=" + rc);
    }
    @Override public boolean isBluetoothScoOn() { return nativeDevActive(OH_DEV_BLUETOOTH_SCO); }
    @Override
    public void setBluetoothScoOn(boolean on) {
        int rc = nativeDevSetActive(OH_DEV_BLUETOOTH_SCO, on);
        if (rc != 0) AdapterLog.w(TAG, "setBluetoothScoOn(" + on + "): OH SetDeviceActive rc=" + rc);
    }
    // AOSP 17 adds the caller's AttributionSource (used by AudioService for app-op
    // attribution); OH device activation takes no attribution.
    @Override public void startBluetoothSco(IBinder cb, int targetSdkVersion, android.content.AttributionSource attributionSource) { setBluetoothScoOn(true); }
    @Override public void startBluetoothScoVirtualCall(IBinder cb, android.content.AttributionSource attributionSource) { setBluetoothScoOn(true); }
    @Override public void stopBluetoothSco(IBinder cb, android.content.AttributionSource attributionSource) { setBluetoothScoOn(false); }
    @Override public boolean isBluetoothA2dpOn() { return nativeOutDev() == OH_DEV_BLUETOOTH_A2DP; }
    @Override
    public void setBluetoothA2dpOn(boolean on) {
        int rc = nativeDevSetActive(OH_DEV_BLUETOOTH_A2DP, on);
        if (rc != 0) AdapterLog.w(TAG, "setBluetoothA2dpOn(" + on + "): OH SetDeviceActive rc=" + rc);
    }
    @Override public boolean isMicrophoneMuted() { return nativeMicMute(); }
    @Override
    public void setMicrophoneMute(boolean on, String callingPackage, int userId, String attributionTag) {
        int rc = nativeMicSetMute(on);
        if (rc != 0) AdapterLog.w(TAG, "setMicrophoneMute(" + on + ") by " + callingPackage + ": OH rc=" + rc + " (policy refused)");
    }
    @Override
    public boolean isMusicActive(boolean remotely) {
        return !remotely && nativeStreamActive(OH_STREAM_MUSIC);
    }

    /**
     * [BRIDGED] AudioSystem.isStreamActive(stream, 0) for in-process callers
     * (2026-11-17, adapter.media.MediaSessionServiceAdapter: AOSP
     * MediaSessionService / MediaSessionRecord pick the volume target with it).
     * The framework's own AudioSystem.isStreamActive goes to the native audio
     * policy adapter, which does not implement it; this asks OH
     * AudioSystemManager::IsStreamActive for the mapped OH stream type, the
     * same query isMusicActive makes for STREAM_MUSIC.
     */
    public static boolean isStreamActiveNow(int androidStream) {
        return nativeStreamActive(ohStream(androidStream));
    }
    // AOSP 17: getAvailableCommunicationDeviceIds was removed; the communication
    // device is now an AudioDeviceAttributes (see getAvailableCommunicationDevices
    // below for the list).
    @Override
    public AudioDeviceAttributes getCommunicationDevice() {
        int type = ohDeviceToAndroidType(nativeOutDev());
        if (type == AudioDeviceInfo.TYPE_UNKNOWN) return null;   // no Android equivalent
        return new AudioDeviceAttributes(AudioDeviceAttributes.ROLE_OUTPUT, type, "");
    }
    @Override
    public boolean setCommunicationDevice(IBinder cb, AudioDeviceAttributes device,
            android.content.AttributionSource attributionSource) {
        if (device == null) {
            // clearCommunicationDevice: OH falls back to its own routing.
            AdapterLog.i(TAG, "setCommunicationDevice(null): cleared, OH default routing");
            return true;
        }
        String[] lines = nativeDevices(OH_DEV_FLAG_OUTPUT);
        if (lines != null) {
            for (String line : lines) {
                String[] f = line.split("\\|", -1);
                if (f.length >= 1 && ohDeviceToAndroidType(Integer.parseInt(f[0])) == device.getType()) {
                    return nativeDevSetActive(Integer.parseInt(f[0]), true) == 0;
                }
            }
        }
        AdapterLog.w(TAG, "setCommunicationDevice: no OH output device of type " + device.getType());
        return false;
    }
    @Override public void registerCommunicationDeviceDispatcher(android.media.ICommunicationDeviceDispatcher dispatcher) { }
    @Override public void unregisterCommunicationDeviceDispatcher(android.media.ICommunicationDeviceDispatcher dispatcher) { }

    // =====================================================================
    // Audio focus (OH model, design 5.4 ③)
    // =====================================================================
    private static final class FocusEntry {
        String clientId;
        IAudioFocusDispatcher fd;
        AudioAttributes attrs;
        int gainRequest;
        IBinder cb;
    }
    private final Object mFocusLock = new Object();
    private final ArrayList<FocusEntry> mFocusStack = new ArrayList<>();   // top = last

    @Override
    public int requestAudioFocus(AudioAttributes aa, int durationHint, IBinder cb, IAudioFocusDispatcher fd,
            String clientId, String callingPackageName, String attributionTag, int flags, IAudioPolicyCallback pcb, int sdk,
            IBinder focusEnvToken) {
        // focusEnvToken (AOSP 17): focus environments (createFocusEnvironment) are
        // a privileged facility; apps use the default environment (null token).
        if (fd == null || clientId == null) return AudioManager.AUDIOFOCUS_REQUEST_FAILED;
        FocusEntry newTop = new FocusEntry();
        newTop.clientId = clientId; newTop.fd = fd; newTop.attrs = aa; newTop.gainRequest = durationHint; newTop.cb = cb;
        FocusEntry prev = null;
        synchronized (mFocusLock) {
            for (int i = mFocusStack.size() - 1; i >= 0; i--) {
                if (clientId.equals(mFocusStack.get(i).clientId)) mFocusStack.remove(i);
            }
            if (!mFocusStack.isEmpty()) prev = mFocusStack.get(mFocusStack.size() - 1);
            mFocusStack.add(newTop);
        }
        if (prev != null && prev.fd != fd) {
            // Same-process contention: AudioService's stack rule (the new top wins;
            // the previous holder gets the loss matching the new request's duration).
            int loss;
            switch (durationHint) {
                case AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK: loss = AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK; break;
                case AudioManager.AUDIOFOCUS_GAIN_TRANSIENT:
                case AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE: loss = AudioManager.AUDIOFOCUS_LOSS_TRANSIENT; break;
                default: loss = AudioManager.AUDIOFOCUS_LOSS; break;
            }
            dispatchFocus(prev, loss);
        }
        AdapterLog.i(TAG, "requestAudioFocus: client=" + clientId + " hint=" + durationHint + " pkg=" + callingPackageName
                + " -> GRANTED (OH grants focus to the stream at Start; interrupts arrive via onOhInterrupt)");
        return AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
    }

    @Override
    public int abandonAudioFocus(IAudioFocusDispatcher fd, String clientId, AudioAttributes aa, String callingPackageName,
            IBinder focusEnvToken) {
        FocusEntry newTop = null;
        boolean wasTop = false;
        synchronized (mFocusLock) {
            for (int i = mFocusStack.size() - 1; i >= 0; i--) {
                if (clientId != null && clientId.equals(mFocusStack.get(i).clientId)) {
                    wasTop = (i == mFocusStack.size() - 1);
                    mFocusStack.remove(i);
                }
            }
            if (wasTop && !mFocusStack.isEmpty()) newTop = mFocusStack.get(mFocusStack.size() - 1);
        }
        if (newTop != null) dispatchFocus(newTop, AudioManager.AUDIOFOCUS_GAIN);
        return AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
    }

    @Override
    public void unregisterAudioFocusClient(String clientId) {
        synchronized (mFocusLock) {
            for (int i = mFocusStack.size() - 1; i >= 0; i--) {
                if (clientId != null && clientId.equals(mFocusStack.get(i).clientId)) mFocusStack.remove(i);
            }
        }
    }

    @Override
    public int getCurrentAudioFocus(IBinder focusEnvToken) {
        synchronized (mFocusLock) {
            if (mFocusStack.isEmpty()) return AudioManager.AUDIOFOCUS_NONE;
            return mFocusStack.get(mFocusStack.size() - 1).gainRequest;
        }
    }

    @Override
    public int getFocusRampTimeMs(int focusGain, AudioAttributes attr) {
        // AudioService derives this from the content type for ducking ramps; OH
        // ducks on its side, so no client-side ramp is needed.
        return 0;
    }

    private void dispatchFocus(FocusEntry e, int focusChange) {
        try {
            e.fd.dispatchAudioFocusChange(focusChange, e.clientId);
        } catch (RemoteException | RuntimeException ex) {
            AdapterLog.w(TAG, "dispatchAudioFocusChange(" + focusChange + ") to " + e.clientId + " failed: " + ex);
        }
    }

    /** Called from native (audio_service_jni.cpp) on the OH renderer callback thread. */
    public static void onOhInterrupt(int forceType, int hint, int portId) {
        AudioServiceAdapter self = sInstance;
        if (self == null) return;
        int change;
        switch (hint) {
            case OH_HINT_PAUSE:  change = AudioManager.AUDIOFOCUS_LOSS_TRANSIENT; break;
            case OH_HINT_STOP:   change = AudioManager.AUDIOFOCUS_LOSS; break;
            case OH_HINT_DUCK:   change = AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK; break;
            case OH_HINT_RESUME:
            case OH_HINT_UNDUCK: change = AudioManager.AUDIOFOCUS_GAIN; break;
            default:             return;   // MUTE/UNMUTE and suggestions have no focus equivalent
        }
        FocusEntry top = null;
        synchronized (self.mFocusLock) {
            if (!self.mFocusStack.isEmpty()) top = self.mFocusStack.get(self.mFocusStack.size() - 1);
        }
        AdapterLog.i(TAG, "onOhInterrupt: force=" + forceType + " hint=" + hint + " port=" + portId
                + " -> " + change + (top != null ? " to " + top.clientId : " (no focus holder)"));
        if (top != null) self.dispatchFocus(top, change);
    }

    // =====================================================================
    // Server state / misc queries with a real answer
    // =====================================================================
    private final List<IAudioServerStateDispatcher> mServerStateDispatchers = new ArrayList<>();
    @Override public boolean isAudioServerRunning() { return true; }   // media.audio_flinger is this process
    @Override
    public void registerAudioServerStateDispatcher(IAudioServerStateDispatcher asd) {
        synchronized (mServerStateDispatchers) { if (asd != null) mServerStateDispatchers.add(asd); }
    }
    @Override
    public void unregisterAudioServerStateDispatcher(IAudioServerStateDispatcher asd) {
        synchronized (mServerStateDispatchers) { mServerStateDispatchers.remove(asd); }
    }
    @Override public boolean isCameraSoundForced() { return false; }              // no OH equivalent setting
    @Override public boolean isCallScreeningModeSupported() { return false; }
    @Override public boolean isUltrasoundSupported() { return false; }
    @Override public boolean isHotwordStreamSupported(boolean lookbackAudio) { return false; }
    @Override public boolean isPstnCallAudioInterceptable() { return false; }
    @Override public int getAllowedCapturePolicy() { return AudioAttributes.ALLOW_CAPTURE_BY_ALL; }
    @Override public int setAllowedCapturePolicy(int capturePolicy) { return 0; }   // OH has no capture policy; recorded, no effect (logged once elsewhere in A4)
    @Override public boolean isSpatializerEnabled() { return false; }             // spatialization not bridged (A3)
    @Override public boolean isSpatializerAvailable() { return false; }
    @Override public int getSpatializerImmersiveAudioLevel() { return 0; }        // SPATIALIZER_IMMERSIVE_LEVEL_NONE
    @Override public boolean canBeSpatialized(AudioAttributes aa, android.media.AudioFormat af) { return false; }
    @Override public boolean isSurroundFormatEnabled(int audioFormat) { return false; }
    @Override public int getEncodedSurroundMode(int targetSdkVersion) { return 0; }   // ENCODED_SURROUND_OUTPUT_AUTO
    @Override public Map getSurroundFormats() { return new HashMap(); }
    @Override public List getReportedSurroundFormats() { return new ArrayList(); }
    @Override public void setRttEnabled(boolean rttEnabled) { }
    @Override public boolean hasHapticChannels(android.net.Uri uri) { return false; }

    // =====================================================================
    // AOSP 17: the remaining IAudioService methods, one explicit method each
    // (audio_adapter_design_v2 5.4 per-method table, R-027)
    // =====================================================================



    /** Volume-key stream when no stream is suggested: the subset of
     *  AudioService.getActiveStreamType this process can evaluate. */
    private int activeStreamForVolumeKeys() {
        int mode = getMode();
        return (mode == AudioManager.MODE_IN_CALL || mode == AudioManager.MODE_IN_COMMUNICATION)
                ? AudioManager.STREAM_VOICE_CALL : AudioManager.STREAM_MUSIC;
    }

    // Vibrate setting, kept as AudioService keeps mVibrateSetting (2 bits per
    // type); initial value = AudioService.readPersistedSettings defaults.
    private final Object mVibrateLock = new Object();
    private int mVibrateSetting = initialVibrateSetting();

    private static int initialVibrateSetting() {
        int v = android.media.AudioSystem.getValueForVibrateSetting(0,
                AudioManager.VIBRATE_TYPE_RINGER, AudioManager.VIBRATE_SETTING_ONLY_SILENT);
        return android.media.AudioSystem.getValueForVibrateSetting(v,
                AudioManager.VIBRATE_TYPE_NOTIFICATION, AudioManager.VIBRATE_SETTING_ONLY_SILENT);
    }

    /** [SYSTEM] abandonAudioFocusForTest (R-027 class P) */
    @Override
    public int abandonAudioFocusForTest(IAudioFocusDispatcher fd, String clientId, AudioAttributes aa, String callingPackageName, IBinder focusEnvToken) throws RemoteException {
        AdapterLog.w(TAG, "abandonAudioFocusForTest: without QUERY_AUDIO_STATE -> FAILED");
        return AudioManager.AUDIOFOCUS_REQUEST_FAILED;
    }

    /** [SYSTEM] addAssistantServicesUids (R-027 class P) */
    @Override
    public void addAssistantServicesUids(int[] assistantUID) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "addAssistantServicesUids");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] addLoudnessCodecInfo (R-027 class D) */
    @Override
    public void addLoudnessCodecInfo(int sessionId, int mediaCodecHash, LoudnessCodecInfo codecInfo) throws RemoteException {
        AdapterLog.noEquiv(TAG, "addLoudnessCodecInfo - no OH loudness source");
    }

    /** [NO-EQUIV] addMixForPolicy (R-027 class S) */
    @Override
    public int addMixForPolicy(AudioPolicyConfig policyConfig, IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "addMixForPolicy - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [SYSTEM] addOnDevicesForAttributesChangedListener (R-027 class P) */
    @Override
    public void addOnDevicesForAttributesChangedListener(AudioAttributes attributes, IDevicesForAttributesCallback callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "addOnDevicesForAttributesChangedListener");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE
    }

    /** [SYSTEM] addSpatializerCompatibleAudioDevice (R-027 class P) */
    @Override
    public void addSpatializerCompatibleAudioDevice(AudioDeviceAttributes ada) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "addSpatializerCompatibleAudioDevice");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] adjustStreamVolumeForUid (R-027 class P) */
    @Override
    public void adjustStreamVolumeForUid(int streamType, int direction, int flags, String packageName, int uid, int pid, UserHandle userHandle, int targetSdkVersion) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "adjustStreamVolumeForUid");  // AOSP requires system uid (Process.SYSTEM_UID)
    }

    /** [BRIDGED] adjustSuggestedStreamVolume (R-027 class R) */
    @Override
    public void adjustSuggestedStreamVolume(int direction, int suggestedStreamType, int flags) throws RemoteException {
        int stream = (suggestedStreamType >= 0
                && suggestedStreamType < android.media.AudioSystem.getNumStreamTypes())
                ? suggestedStreamType : activeStreamForVolumeKeys();
        adjustStreamVolume(stream, direction, flags, null);
    }

    /** [SYSTEM] adjustSuggestedStreamVolumeForUid (R-027 class P) */
    @Override
    public void adjustSuggestedStreamVolumeForUid(int streamType, int direction, int flags, String packageName, int uid, int pid, UserHandle userHandle, int targetSdkVersion) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "adjustSuggestedStreamVolumeForUid");  // AOSP requires system uid (Process.SYSTEM_UID)
    }

    /** [BRIDGED] adjustVolume (R-027 class R) */
    @Override
    public void adjustVolume(int direction, int flags) throws RemoteException {
        // AOSP picks the active stream (AudioService.getActiveStreamType); the
        // subset this process can evaluate: in a call -> VOICE_CALL, else MUSIC.
        adjustStreamVolume(activeStreamForVolumeKeys(), direction, flags, null);
    }

    /** [SYSTEM] adjustVolumeForDevice (R-027 class P) */
    @Override
    public void adjustVolumeForDevice(VolumeInfo vi, int direction, AudioDeviceAttributes ada, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "adjustVolumeForDevice");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [BRIDGED] adjustVolumeGroupVolume (R-027 class R) */
    @Override
    public void adjustVolumeGroupVolume(int groupId, int direction, int flags, String callingPackage) throws RemoteException {
        // Unknown volume group (see isVolumeGroupMuted): AudioService ignores it.
        AdapterLog.w(TAG, "adjustVolumeGroupVolume: unknown volume group " + groupId + " ignored");
    }

    /** [SYSTEM] cancelMuteAwaitConnection (R-027 class P) */
    @Override
    public void cancelMuteAwaitConnection(AudioDeviceAttributes dev) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "cancelMuteAwaitConnection");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] clearFadeManagerConfigurationForFocusLoss (R-027 class P) */
    @Override
    public int clearFadeManagerConfigurationForFocusLoss() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "clearFadeManagerConfigurationForFocusLoss");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] clearPreferredDevicesForCapturePreset (R-027 class P) */
    @Override
    public int clearPreferredDevicesForCapturePreset(int capturePreset) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "clearPreferredDevicesForCapturePreset");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] clearPreferredMixerAttributes (R-027 class D) */
    @Override
    public int clearPreferredMixerAttributes(AudioAttributes aa, int portId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "clearPreferredMixerAttributes - no OH mixer control -> ERROR");
        return android.media.AudioSystem.ERROR;
    }

    /** [SYSTEM] createAudioModeSession (R-027 class P) */
    @Override
    public IAudioModeSession createAudioModeSession(AudioModeSessionRequest request, IAudioModeSessionCallback callback) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "createAudioModeSession");  // AOSP requires android.permission.MODIFY_PHONE_STATE
    }

    /** [SYSTEM] createFocusEnvironment (R-027 class P) */
    @Override
    public boolean createFocusEnvironment(IBinder focusEnvToken) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "createFocusEnvironment");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] destroyFocusEnvironment (R-027 class P) */
    @Override
    public boolean destroyFocusEnvironment(IBinder focusEnvToken) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "destroyFocusEnvironment");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] disableSafeMediaVolume (R-027 class P) */
    @Override
    public void disableSafeMediaVolume(String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "disableSafeMediaVolume");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [NO-EQUIV] dispatchFocusChange (R-027 class S) */
    @Override
    public int dispatchFocusChange(AudioFocusInfo afi, int focusChange, IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "dispatchFocusChange - hidden / system-only caller (HIDDEN)");
        return AudioManager.AUDIOFOCUS_REQUEST_FAILED;
    }

    /** [SYSTEM] dispatchFocusChangeWithFade (R-027 class P) */
    @Override
    public int dispatchFocusChangeWithFade(AudioFocusInfo afi, int focusChange, IAudioPolicyCallback pcb, List<AudioFocusInfo> otherActiveAfis, FadeManagerConfiguration transientFadeMgrConfig) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "dispatchFocusChangeWithFade");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] enterAudioFocusFreezeForTest (R-027 class P) */
    @Override
    public boolean enterAudioFocusFreezeForTest(IBinder cb, int[] uids) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "enterAudioFocusFreezeForTest");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] enterFocusIsolation (R-027 class P) */
    @Override
    public boolean enterFocusIsolation(int uid, IBinder cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "enterFocusIsolation");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] exitAudioFocusFreezeForTest (R-027 class P) */
    @Override
    public boolean exitAudioFocusFreezeForTest(IBinder cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "exitAudioFocusFreezeForTest");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] exitFocusIsolation (R-027 class P) */
    @Override
    public boolean exitFocusIsolation(IBinder cb, int mode) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "exitFocusIsolation");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] forceComputeCsdOnAllDevices (R-027 class P) */
    @Override
    public void forceComputeCsdOnAllDevices(boolean computeCsdOnAllDevices) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "forceComputeCsdOnAllDevices");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] forceRemoteSubmixFullVolume (R-027 class P) */
    @Override
    public void forceRemoteSubmixFullVolume(boolean startForcing, IBinder cb) throws RemoteException {
        // AudioService: without CAPTURE_AUDIO_OUTPUT it logs and returns.
        AdapterLog.w(TAG, "forceRemoteSubmixFullVolume: without CAPTURE_AUDIO_OUTPUT, ignored");
    }

    /** [SYSTEM] forceUseFrameworkMel (R-027 class P) */
    @Override
    public void forceUseFrameworkMel(boolean useFrameworkMel) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "forceUseFrameworkMel");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getActiveAssistantServiceUids (R-027 class P) */
    @Override
    public int[] getActiveAssistantServiceUids() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getActiveAssistantServiceUids");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getActualHeadTrackingMode (R-027 class P) */
    @Override
    public int getActualHeadTrackingMode() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getActualHeadTrackingMode");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] getAdditionalOutputDeviceDelay (R-027 class S) */
    @Override
    public long getAdditionalOutputDeviceDelay(AudioDeviceAttributes device) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getAdditionalOutputDeviceDelay - hidden / system-only caller (HIDDEN)");
        return 0;
    }

    /** [SYSTEM] getAssistantServicesUids (R-027 class P) */
    @Override
    public int[] getAssistantServicesUids() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAssistantServicesUids");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getAudioProductStrategies (R-027 class P) */
    @Override
    public List<AudioProductStrategy> getAudioProductStrategies(boolean filterInternal) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAudioProductStrategies");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getAudioVolumeGroups (R-027 class P) */
    @Override
    public List<AudioVolumeGroup> getAudioVolumeGroups() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAudioVolumeGroups");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [BRIDGED] getAvailableCommunicationDevices (R-027 class R) */
    @Override
    public List<AudioDeviceAttributes> getAvailableCommunicationDevices() throws RemoteException {
        // OH output devices with an Android equivalent (same source as
        // getAvailableCommunicationDeviceIds in AOSP 14).
        return ohDevices(OH_DEV_FLAG_OUTPUT);
    }

    /** [SYSTEM] getBluetoothAudioDeviceCategory (R-027 class P) */
    @Override
    public int getBluetoothAudioDeviceCategory(String address) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getBluetoothAudioDeviceCategory");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getCsd (R-027 class P) */
    @Override
    public float getCsd() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getCsd");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [BRIDGED] getDefaultVolumeInfo (R-027 class R) */
    @Override
    public VolumeInfo getDefaultVolumeInfo() throws RemoteException {
        return new VolumeInfo.Builder(AudioManager.STREAM_MUSIC)
                .setMinVolumeIndex(getStreamMinVolume(AudioManager.STREAM_MUSIC))
                .setMaxVolumeIndex(getStreamMaxVolume(AudioManager.STREAM_MUSIC))
                .build();
    }

    /** [SYSTEM] getDesiredHeadTrackingMode (R-027 class P) */
    @Override
    public int getDesiredHeadTrackingMode() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDesiredHeadTrackingMode");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] getDeviceVolume (R-027 class P) */
    @Override
    public VolumeInfo getDeviceVolume(VolumeInfo vi, AudioDeviceAttributes ada, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDeviceVolume");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getDeviceVolumeBehavior (R-027 class P) */
    @Override
    public int getDeviceVolumeBehavior(AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDeviceVolumeBehavior");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getDevicesForAttributesAndUid (R-027 class P) */
    @Override
    public List<AudioDeviceAttributes> getDevicesForAttributesAndUid(AudioAttributes attributes, int uid) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDevicesForAttributesAndUid");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] getDirectPlaybackSupport (R-027 class D) */
    @Override
    public int getDirectPlaybackSupport(AudioFormat format, AudioAttributes attributes) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getDirectPlaybackSupport - no OH direct/offload query bridged -> NOT_SUPPORTED");
        return AudioManager.DIRECT_PLAYBACK_NOT_SUPPORTED;
    }

    /** [SYSTEM] getFadeManagerConfigurationForFocusLoss (R-027 class P) */
    @Override
    public FadeManagerConfiguration getFadeManagerConfigurationForFocusLoss() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getFadeManagerConfigurationForFocusLoss");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getFadeOutDurationOnFocusLossMillis (R-027 class P) */
    @Override
    public long getFadeOutDurationOnFocusLossMillis(AudioAttributes aa) throws RemoteException {
        // AudioService: without QUERY_AUDIO_STATE it returns 0.
        return 0;
    }

    /** [SYSTEM] getFocusDuckedUidsForTest (R-027 class P) */
    @Override
    public List getFocusDuckedUidsForTest() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getFocusDuckedUidsForTest");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [SYSTEM] getFocusFadeOutDurationForTest (R-027 class P) */
    @Override
    public long getFocusFadeOutDurationForTest() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getFocusFadeOutDurationForTest");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [SYSTEM] getFocusStack (R-027 class P) */
    @Override
    public List<AudioFocusInfo> getFocusStack() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getFocusStack");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getFocusUnmuteDelayAfterFadeOutForTest (R-027 class P) */
    @Override
    public long getFocusUnmuteDelayAfterFadeOutForTest() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getFocusUnmuteDelayAfterFadeOutForTest");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [NO-EQUIV] getHalVersion (R-027 class S) */
    @Override
    public AudioHalVersionInfo getHalVersion() throws RemoteException {
        AdapterLog.noEquiv(TAG, "getHalVersion - hidden / system-only caller (HIDDEN)");
        return null;
    }

    /** [SYSTEM] getInputGainIndex (R-027 class P) */
    @Override
    public int getInputGainIndex(AudioDeviceAttributes ada) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getInputGainIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getLastAudibleVolumeForVolumeGroup (R-027 class P) */
    @Override
    public int getLastAudibleVolumeForVolumeGroup(int groupId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getLastAudibleVolumeForVolumeGroup");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [NO-EQUIV] getLoudnessParams (R-027 class D) */
    @Override
    public PersistableBundle getLoudnessParams(LoudnessCodecInfo codecInfo) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getLoudnessParams - no OH loudness source -> empty");
        return new PersistableBundle();
    }

    /** [NO-EQUIV] getMaxAdditionalOutputDeviceDelay (R-027 class S) */
    @Override
    public long getMaxAdditionalOutputDeviceDelay(AudioDeviceAttributes device) throws RemoteException {
        AdapterLog.noEquiv(TAG, "getMaxAdditionalOutputDeviceDelay - hidden / system-only caller (HIDDEN)");
        return 0;
    }

    /** [SYSTEM] getMaxInputGainIndex (R-027 class P) */
    @Override
    public int getMaxInputGainIndex() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getMaxInputGainIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getMinInputGainIndex (R-027 class P) */
    @Override
    public int getMinInputGainIndex() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getMinInputGainIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getMutingExpectedDevice (R-027 class P) */
    @Override
    public AudioDeviceAttributes getMutingExpectedDevice() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getMutingExpectedDevice");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] getNativeInterface (R-027 class S) */
    @Override
    public IAudioManagerNative getNativeInterface() throws RemoteException {
        AdapterLog.noEquiv(TAG, "getNativeInterface - hidden / system-only caller (NOCALLER)");
        return null;
    }

    /** [SYSTEM] getNonDefaultDevicesForStrategy (R-027 class P) */
    @Override
    public List<AudioDeviceAttributes> getNonDefaultDevicesForStrategy(int strategy) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getNonDefaultDevicesForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getOutputRs2UpperBound (R-027 class P) */
    @Override
    public float getOutputRs2UpperBound() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getOutputRs2UpperBound");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getPreferredDevicesForCapturePreset (R-027 class P) */
    @Override
    public List<AudioDeviceAttributes> getPreferredDevicesForCapturePreset(int capturePreset) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getPreferredDevicesForCapturePreset");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getPreferredDevicesForStrategy (R-027 class P) */
    @Override
    public List<AudioDeviceAttributes> getPreferredDevicesForStrategy(int strategy) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getPreferredDevicesForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [BRIDGED] getPreferredMixerAttributes (R-027 class R) */
    @Override
    public AudioMixerAttributes getPreferredMixerAttributes(AudioAttributes attributes, int portId) throws RemoteException {
        return null;   // none set (setPreferredMixerAttributes is not bridged)
    }

    /** [NO-EQUIV] getRegisteredPolicyMixes (R-027 class S) */
    @Override
    public List<AudioMix> getRegisteredPolicyMixes() throws RemoteException {
        AdapterLog.noEquiv(TAG, "getRegisteredPolicyMixes - hidden / system-only caller (HIDDEN)");
        return new ArrayList<AudioMix>();
    }

    /** [BRIDGED] getRingtonePlayer (R-027 class R) */
    @Override
    public IRingtonePlayer getRingtonePlayer() throws RemoteException {
        // No system ringtone player service; AOSP Ringtone then plays locally.
        return null;
    }

    /** [BRIDGED] getSpatializedChannelMasks (R-027 class R) */
    @Override
    public List getSpatializedChannelMasks() throws RemoteException {
        return new ArrayList<Integer>();   // spatializer unavailable: no masks
    }

    /** [SYSTEM] getSpatializerCompatibleAudioDevices (R-027 class P) */
    @Override
    public List<AudioDeviceAttributes> getSpatializerCompatibleAudioDevices() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getSpatializerCompatibleAudioDevices");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] getSpatializerOutput (R-027 class P) */
    @Override
    public int getSpatializerOutput() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getSpatializerOutput");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] getSpatializerParameter (R-027 class P) */
    @Override
    public void getSpatializerParameter(int key, byte[] value) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getSpatializerParameter");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] getSupportedHeadTrackingModes (R-027 class P) */
    @Override
    public int[] getSupportedHeadTrackingModes() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getSupportedHeadTrackingModes");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] getSupportedSystemUsages (R-027 class P) */
    @Override
    public int[] getSupportedSystemUsages() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getSupportedSystemUsages");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getUserHandleForZoneId (R-027 class P) */
    @Override
    public UserHandle getUserHandleForZoneId(int zoneId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getUserHandleForZoneId");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [BRIDGED] getVibrateSetting (R-027 class R) */
    @Override
    public int getVibrateSetting(int vibrateType) throws RemoteException {
        synchronized (mVibrateLock) {
            return (mVibrateSetting >> (vibrateType * 2)) & 3;
        }
    }

    /** [SYSTEM] getVolumeController (R-027 class P) */
    @Override
    public IVolumeController getVolumeController() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getVolumeController");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [SYSTEM] getVolumeGroupIdForAttributes (R-027 class P) */
    @Override
    public int getVolumeGroupIdForAttributes(AudioAttributes attributes, int zoneId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getVolumeGroupIdForAttributes");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] getVolumeGroupMaxVolumeIndex (R-027 class P) */
    @Override
    public int getVolumeGroupMaxVolumeIndex(int groupId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getVolumeGroupMaxVolumeIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getVolumeGroupMinVolumeIndex (R-027 class P) */
    @Override
    public int getVolumeGroupMinVolumeIndex(int groupId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getVolumeGroupMinVolumeIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] getVolumeGroupVolumeIndex (R-027 class P) */
    @Override
    public int getVolumeGroupVolumeIndex(int groupId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getVolumeGroupVolumeIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] getVolumePolicy (R-027 class S) */
    @Override
    public VolumePolicy getVolumePolicy() throws RemoteException {
        AdapterLog.noEquiv(TAG, "getVolumePolicy - hidden / system-only caller (HIDDEN)");
        return null;
    }

    /** [SYSTEM] getZoneIdForAudioVolumeGroupId (R-027 class P) */
    @Override
    public int getZoneIdForAudioVolumeGroupId(int groupId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getZoneIdForAudioVolumeGroupId");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] handleBluetoothActiveDeviceChanged (R-027 class P) */
    @Override
    public void handleBluetoothActiveDeviceChanged(BluetoothDevice newDevice, BluetoothDevice previousDevice, BluetoothProfileConnectionInfo info) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "handleBluetoothActiveDeviceChanged");  // AOSP requires android.permission.BLUETOOTH_STACK
    }

    /** [SYSTEM] handleBluetoothHfpAudioDisconnected (R-027 class P) */
    @Override
    public void handleBluetoothHfpAudioDisconnected(BluetoothDevice device, int reason) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "handleBluetoothHfpAudioDisconnected");  // AOSP requires android.permission.BLUETOOTH_STACK
    }

    /** [NO-EQUIV] handleVolumeKey (R-027 class S) */
    @Override
    public void handleVolumeKey(KeyEvent event, boolean isOnTv, String callingPackage, String caller) throws RemoteException {
        AdapterLog.noEquiv(TAG, "handleVolumeKey - hidden / system-only caller (NOCALLER)");
    }

    /** [SYSTEM] hasAudioFocus (R-027 class P) */
    @Override
    public boolean hasAudioFocus(String packageName) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "hasAudioFocus");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [SYSTEM] hasHeadTracker (R-027 class P) */
    @Override
    public boolean hasHeadTracker(AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "hasHeadTracker");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] hasRegisteredDynamicPolicy (R-027 class S) */
    @Override
    public boolean hasRegisteredDynamicPolicy() throws RemoteException {
        AdapterLog.noEquiv(TAG, "hasRegisteredDynamicPolicy - hidden / system-only caller (HIDDEN)");
        return false;
    }

    /** [SYSTEM] isBluetoothAudioDeviceCategoryFixed (R-027 class P) */
    @Override
    public boolean isBluetoothAudioDeviceCategoryFixed(String address) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isBluetoothAudioDeviceCategoryFixed");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] isBluetoothVariableLatencyEnabled (R-027 class P) */
    @Override
    public boolean isBluetoothVariableLatencyEnabled() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isBluetoothVariableLatencyEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] isCsdAsAFeatureAvailable (R-027 class P) */
    @Override
    public boolean isCsdAsAFeatureAvailable() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isCsdAsAFeatureAvailable");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] isCsdAsAFeatureEnabled (R-027 class P) */
    @Override
    public boolean isCsdAsAFeatureEnabled() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isCsdAsAFeatureEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] isCsdEnabled (R-027 class P) */
    @Override
    public boolean isCsdEnabled() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isCsdEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] isHdmiSystemAudioSupported (R-027 class S) */
    @Override
    public boolean isHdmiSystemAudioSupported() throws RemoteException {
        AdapterLog.noEquiv(TAG, "isHdmiSystemAudioSupported - hidden / system-only caller (HIDDEN)");
        return false;
    }

    /** [BRIDGED] isHeadTrackerAvailable (R-027 class R) */
    @Override
    public boolean isHeadTrackerAvailable() throws RemoteException {
        return false;   // consistent with isSpatializerAvailable() == false
    }

    /** [SYSTEM] isHeadTrackerEnabled (R-027 class P) */
    @Override
    public boolean isHeadTrackerEnabled(AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isHeadTrackerEnabled");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] isInputGainFixed (R-027 class P) */
    @Override
    public boolean isInputGainFixed(AudioDeviceAttributes ada) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isInputGainFixed");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] isMultiAudioFocusEnabled (R-027 class S) */
    @Override
    public boolean isMultiAudioFocusEnabled() throws RemoteException {
        AdapterLog.noEquiv(TAG, "isMultiAudioFocusEnabled - hidden / system-only caller (HIDDEN)");
        return false;
    }

    /** [SYSTEM] isScoManagedByAudio (R-027 class P) */
    @Override
    public boolean isScoManagedByAudio() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isScoManagedByAudio");  // AOSP requires android.permission.BLUETOOTH_PRIVILEGED
    }

    /** [SYSTEM] isSpatializerAvailableForDevice (R-027 class P) */
    @Override
    public boolean isSpatializerAvailableForDevice(AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "isSpatializerAvailableForDevice");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] isStreamMutableByUi (R-027 class S) */
    @Override
    public boolean isStreamMutableByUi(int streamType) throws RemoteException {
        AdapterLog.noEquiv(TAG, "isStreamMutableByUi - hidden / system-only caller (HIDDEN)");
        return false;
    }

    /** [BRIDGED] isVolumeGroupMuted (R-027 class R) */
    @Override
    public boolean isVolumeGroupMuted(int groupId) throws RemoteException {
        // No volume groups are exposed (isVolumeControlUsingVolumeGroups() ==
        // false, getAudioVolumeGroups refused), so groupId is unknown: false.
        AdapterLog.w(TAG, "isVolumeGroupMuted: unknown volume group " + groupId);
        return false;
    }

    /** [SYSTEM] lowerVolumeToRs1 (R-027 class P) */
    @Override
    public void lowerVolumeToRs1(String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "lowerVolumeToRs1");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [SYSTEM] muteAwaitConnection (R-027 class P) */
    @Override
    public void muteAwaitConnection(int[] usagesToMute, AudioDeviceAttributes dev, long timeOutMs) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "muteAwaitConnection");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] notifyAbsoluteVolumeChanged (R-027 class P) */
    @Override
    public void notifyAbsoluteVolumeChanged(VolumeInfo vi, AudioDeviceAttributes ada, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "notifyAbsoluteVolumeChanged");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.BLUETOOTH_PRIVILEGED
    }

    /** [SYSTEM] notifyVolumeControllerVisible (R-027 class P) */
    @Override
    public void notifyVolumeControllerVisible(IVolumeController controller, boolean visible) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "notifyVolumeControllerVisible");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [NO-EQUIV] permissionUpdateBarrier (R-027 class S) */
    @Override
    public void permissionUpdateBarrier(boolean forRecord) throws RemoteException {
        AdapterLog.noEquiv(TAG, "permissionUpdateBarrier - hidden / system-only caller (HIDDEN)");
    }

    /** [NO-EQUIV] playerHasOpPlayAudio (R-027 class S) */
    @Override
    public void playerHasOpPlayAudio(int piid, boolean hasOpPlayAudio) throws RemoteException {
        AdapterLog.noEquiv(TAG, "playerHasOpPlayAudio - hidden / system-only caller (NOCALLER)");
    }

    /** [SYSTEM] recenterHeadTracker (R-027 class P) */
    @Override
    public void recenterHeadTracker() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "recenterHeadTracker");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] registerAudioPolicy (R-027 class P) */
    @Override
    public String registerAudioPolicy(AudioPolicyConfig policyConfig, IAudioPolicyCallback pcb, boolean hasFocusListener, boolean isFocusPolicy, boolean isTestFocusPolicy, boolean isVolumeController, IMediaProjection projection, AttributionSource attributionSource) throws RemoteException {
        // AudioService returns null when the caller has neither a system
        // permission nor an audio-capable MediaProjection (no exception).
        AdapterLog.w(TAG, "registerAudioPolicy: denied (system permission / audio MediaProjection) -> null");
        return null;
    }

    /** [SYSTEM] registerAudioVolumeCallback (R-027 class P) */
    @Override
    public void registerAudioVolumeCallback(IAudioVolumeChangeDispatcher avc) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerAudioVolumeCallback");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] registerCapturePresetDevicesRoleDispatcher (R-027 class P) */
    @Override
    public void registerCapturePresetDevicesRoleDispatcher(ICapturePresetDevicesRoleDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerCapturePresetDevicesRoleDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] registerDeviceVolumeBehaviorDispatcher (R-027 class P) */
    @Override
    public void registerDeviceVolumeBehaviorDispatcher(boolean register, IDeviceVolumeBehaviorDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerDeviceVolumeBehaviorDispatcher");  // AOSP requires android.permission.QUERY_AUDIO_STATE | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] registerDeviceVolumeDispatcherForAbsoluteVolume (R-027 class P) */
    @Override
    public void registerDeviceVolumeDispatcherForAbsoluteVolume(boolean register, IAudioDeviceVolumeDispatcher cb, String packageName, AudioDeviceAttributes device, List<VolumeInfo> volumes, boolean handlesvolumeAdjustment, int volumeBehavior) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerDeviceVolumeDispatcherForAbsoluteVolume");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] registerHeadToSoundstagePoseCallback (R-027 class P) */
    @Override
    public void registerHeadToSoundstagePoseCallback(ISpatializerHeadToSoundStagePoseCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerHeadToSoundstagePoseCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] registerLoudnessCodecUpdatesDispatcher (R-027 class D) */
    @Override
    public void registerLoudnessCodecUpdatesDispatcher(ILoudnessCodecUpdatesDispatcher dispatcher) throws RemoteException {
        AdapterLog.noEquiv(TAG, "registerLoudnessCodecUpdatesDispatcher - no OH loudness source -> never fires");
    }

    /** [SYSTEM] registerMuteAwaitConnectionDispatcher (R-027 class P) */
    @Override
    public void registerMuteAwaitConnectionDispatcher(IMuteAwaitConnectionCallback cb, boolean register) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerMuteAwaitConnectionDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] registerPreferredMixerAttributesDispatcher (R-027 class D) */
    @Override
    public void registerPreferredMixerAttributesDispatcher(IPreferredMixerAttributesDispatcher dispatcher) throws RemoteException {
        AdapterLog.noEquiv(TAG, "registerPreferredMixerAttributesDispatcher - no OH mixer control -> never fires");
    }

    /** [BRIDGED] registerSpatializerCallback (R-027 class R) */
    @Override
    public void registerSpatializerCallback(ISpatializerCallback cb) throws RemoteException {
        // Spatializer unavailable: no state change will ever be reported.
    }

    /** [BRIDGED] registerSpatializerHeadTrackerAvailableCallback (R-027 class R) */
    @Override
    public void registerSpatializerHeadTrackerAvailableCallback(ISpatializerHeadTrackerAvailableCallback cb, boolean register) throws RemoteException {
        // Spatializer unavailable (isSpatializerAvailable() == false): the
        // availability never changes, so the callback never fires.
    }

    /** [SYSTEM] registerSpatializerHeadTrackingCallback (R-027 class P) */
    @Override
    public void registerSpatializerHeadTrackingCallback(ISpatializerHeadTrackingModeCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerSpatializerHeadTrackingCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] registerSpatializerOutputCallback (R-027 class P) */
    @Override
    public void registerSpatializerOutputCallback(ISpatializerOutputCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerSpatializerOutputCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] registerStrategyNonDefaultDevicesDispatcher (R-027 class P) */
    @Override
    public void registerStrategyNonDefaultDevicesDispatcher(IStrategyNonDefaultDevicesDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerStrategyNonDefaultDevicesDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] registerStrategyPreferredDevicesDispatcher (R-027 class P) */
    @Override
    public void registerStrategyPreferredDevicesDispatcher(IStrategyPreferredDevicesDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerStrategyPreferredDevicesDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] registerStreamAliasingDispatcher (R-027 class P) */
    @Override
    public void registerStreamAliasingDispatcher(IStreamAliasingDispatcher isad, boolean register) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerStreamAliasingDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] reloadAudioSettings (R-027 class S) */
    @Override
    public void reloadAudioSettings() throws RemoteException {
        AdapterLog.noEquiv(TAG, "reloadAudioSettings - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] removeAssistantServicesUids (R-027 class P) */
    @Override
    public void removeAssistantServicesUids(int[] assistantUID) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removeAssistantServicesUids");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] removeDeviceAsNonDefaultForStrategy (R-027 class P) */
    @Override
    public int removeDeviceAsNonDefaultForStrategy(int strategy, AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removeDeviceAsNonDefaultForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] removeLoudnessCodecInfo (R-027 class D) */
    @Override
    public void removeLoudnessCodecInfo(int sessionId, LoudnessCodecInfo codecInfo) throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeLoudnessCodecInfo - no OH loudness source");
    }

    /** [NO-EQUIV] removeMixForPolicy (R-027 class S) */
    @Override
    public int removeMixForPolicy(AudioPolicyConfig policyConfig, IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeMixForPolicy - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [BRIDGED] removeOnDevicesForAttributesChangedListener (R-027 class R) */
    @Override
    public void removeOnDevicesForAttributesChangedListener(IDevicesForAttributesCallback callback) throws RemoteException {
        // The add side requires MODIFY_AUDIO_ROUTING and is refused, so no
        // listener can be registered; removing an absent listener is a no-op
        // in AudioService too.
    }

    /** [SYSTEM] removePreferredDevicesForStrategy (R-027 class P) */
    @Override
    public int removePreferredDevicesForStrategy(int strategy) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removePreferredDevicesForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] removeSpatializerCompatibleAudioDevice (R-027 class P) */
    @Override
    public void removeSpatializerCompatibleAudioDevice(AudioDeviceAttributes ada) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "removeSpatializerCompatibleAudioDevice");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] removeUidDeviceAffinity (R-027 class S) */
    @Override
    public int removeUidDeviceAffinity(IAudioPolicyCallback pcb, int uid) throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeUidDeviceAffinity - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [NO-EQUIV] removeUserIdDeviceAffinity (R-027 class S) */
    @Override
    public int removeUserIdDeviceAffinity(IAudioPolicyCallback pcb, int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "removeUserIdDeviceAffinity - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [SYSTEM] requestAudioFocusForTest (R-027 class P) */
    @Override
    public int requestAudioFocusForTest(AudioAttributes aa, int focusReqType, IBinder cb, IAudioFocusDispatcher fd, String clientId, String callingPackageName, int flags, int uid, int sdk, IBinder focusEnvToken) throws RemoteException {
        // AudioService: without QUERY_AUDIO_STATE it returns REQUEST_FAILED.
        AdapterLog.w(TAG, "requestAudioFocusForTest: without QUERY_AUDIO_STATE -> FAILED");
        return AudioManager.AUDIOFOCUS_REQUEST_FAILED;
    }

    /** [SYSTEM] resetProductStrategiesZoneIdForUser (R-027 class P) */
    @Override
    public int resetProductStrategiesZoneIdForUser(UserHandle userHandle) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "resetProductStrategiesZoneIdForUser");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] sendFocusLoss (R-027 class P) */
    @Override
    public boolean sendFocusLoss(AudioFocusInfo focusLoser, IAudioPolicyCallback apcb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "sendFocusLoss");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] sendFocusLossAndUpdate (R-027 class P) */
    @Override
    public void sendFocusLossAndUpdate(AudioFocusInfo focusLoser, IAudioPolicyCallback apcb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "sendFocusLossAndUpdate");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setA2dpSuspended (R-027 class P) */
    @Override
    public void setA2dpSuspended(boolean on) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setA2dpSuspended");  // AOSP requires android.permission.BLUETOOTH_STACK
    }

    /** [SYSTEM] setActiveAssistantServiceUids (R-027 class P) */
    @Override
    public void setActiveAssistantServiceUids(int[] activeUids) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setActiveAssistantServiceUids");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setAdditionalOutputDeviceDelay (R-027 class P) */
    @Override
    public boolean setAdditionalOutputDeviceDelay(AudioDeviceAttributes device, long delayMillis) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setAdditionalOutputDeviceDelay");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setBluetoothAudioDeviceCategory (R-027 class P) */
    @Override
    public boolean setBluetoothAudioDeviceCategory(String address, int deviceCategory) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setBluetoothAudioDeviceCategory");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setBluetoothVariableLatencyEnabled (R-027 class P) */
    @Override
    public void setBluetoothVariableLatencyEnabled(boolean enabled) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setBluetoothVariableLatencyEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setCsd (R-027 class P) */
    @Override
    public void setCsd(float csd) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setCsd");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setCsdAsAFeatureEnabled (R-027 class P) */
    @Override
    public void setCsdAsAFeatureEnabled(boolean csdToggleValue) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setCsdAsAFeatureEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setDesiredHeadTrackingMode (R-027 class P) */
    @Override
    public void setDesiredHeadTrackingMode(int mode) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDesiredHeadTrackingMode");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] setDeviceAsNonDefaultForStrategy (R-027 class P) */
    @Override
    public int setDeviceAsNonDefaultForStrategy(int strategy, AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceAsNonDefaultForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setDeviceVolume (R-027 class P) */
    @Override
    public void setDeviceVolume(VolumeInfo vi, AudioDeviceAttributes ada, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceVolume");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setDeviceVolumeBehavior (R-027 class P) */
    @Override
    public void setDeviceVolumeBehavior(AudioDeviceAttributes device, int deviceVolumeBehavior, String pkgName) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setDeviceVolumeBehavior");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] setEncodedSurroundMode (R-027 class D) */
    @Override
    public boolean setEncodedSurroundMode(int mode) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setEncodedSurroundMode - no OH surround passthrough control -> false");
        return false;
    }

    /** [SYSTEM] setFadeManagerConfigurationForFocusLoss (R-027 class P) */
    @Override
    public int setFadeManagerConfigurationForFocusLoss(FadeManagerConfiguration fmcForFocusLoss) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setFadeManagerConfigurationForFocusLoss");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] setFocusPropertiesForPolicy (R-027 class S) */
    @Override
    public int setFocusPropertiesForPolicy(int duckingBehavior, IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setFocusPropertiesForPolicy - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [NO-EQUIV] setFocusRequestResultFromExtPolicy (R-027 class S) */
    @Override
    public void setFocusRequestResultFromExtPolicy(AudioFocusInfo afi, int requestResult, IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setFocusRequestResultFromExtPolicy - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] setHardeningOverride (R-027 class P) */
    @Override
    public void setHardeningOverride(int hardeningOverride) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setHardeningOverride");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [NO-EQUIV] setHdmiSystemAudioSupported (R-027 class S) */
    @Override
    public int setHdmiSystemAudioSupported(boolean on) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setHdmiSystemAudioSupported - hidden / system-only caller (HIDDEN)");
        return 0;
    }

    /** [SYSTEM] setHeadTrackerEnabled (R-027 class P) */
    @Override
    public void setHeadTrackerEnabled(boolean enabled, AudioDeviceAttributes device) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setHeadTrackerEnabled");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] setHomeSoundEffectEnabled (R-027 class S) */
    @Override
    public void setHomeSoundEffectEnabled(boolean enabled) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setHomeSoundEffectEnabled - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] setInputGainIndex (R-027 class P) */
    @Override
    public void setInputGainIndex(AudioDeviceAttributes ada, int index) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setInputGainIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setLeAudioSuspended (R-027 class P) */
    @Override
    public void setLeAudioSuspended(boolean enable) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setLeAudioSuspended");  // AOSP requires android.permission.BLUETOOTH_STACK
    }

    /** [SYSTEM] setMasterMute (R-027 class P) */
    @Override
    public void setMasterMute(boolean mute, int flags, String callingPackage, int userId, String attributionTag) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setMasterMute");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] setMicrophoneMuteFromSwitch (R-027 class S) */
    @Override
    public void setMicrophoneMuteFromSwitch(boolean on) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setMicrophoneMuteFromSwitch - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] setMultiAudioFocusEnabled (R-027 class P) */
    @Override
    public void setMultiAudioFocusEnabled(boolean enabled) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setMultiAudioFocusEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] setNavigationRepeatSoundEffectsEnabled (R-027 class S) */
    @Override
    public void setNavigationRepeatSoundEffectsEnabled(boolean enabled) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setNavigationRepeatSoundEffectsEnabled - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] setNotifAliasRingForTest (R-027 class P) */
    @Override
    public void setNotifAliasRingForTest(boolean alias) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setNotifAliasRingForTest");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setOutputRs2UpperBound (R-027 class P) */
    @Override
    public void setOutputRs2UpperBound(float rs2Value) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setOutputRs2UpperBound");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setPreferredDevicesForCapturePreset (R-027 class P) */
    @Override
    public int setPreferredDevicesForCapturePreset(int capturePreset, List<AudioDeviceAttributes> devices) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPreferredDevicesForCapturePreset");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setPreferredDevicesForStrategy (R-027 class P) */
    @Override
    public int setPreferredDevicesForStrategy(int strategy, List<AudioDeviceAttributes> devices) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPreferredDevicesForStrategy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] setPreferredMixerAttributes (R-027 class D) */
    @Override
    public int setPreferredMixerAttributes(AudioAttributes aa, int portId, AudioMixerAttributes mixerAttributes) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setPreferredMixerAttributes - no OH mixer control -> ERROR");
        return android.media.AudioSystem.ERROR;
    }

    /** [SYSTEM] setProductStrategiesZoneIdForUser (R-027 class P) */
    @Override
    public int setProductStrategiesZoneIdForUser(UserHandle userHandle, int zoneId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setProductStrategiesZoneIdForUser");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setRingtonePlayer (R-027 class P) */
    @Override
    public void setRingtonePlayer(IRingtonePlayer player) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setRingtonePlayer");  // AOSP requires android.permission.REMOTE_AUDIO_PLAYBACK
    }

    /** [SYSTEM] setSpatializerEnabled (R-027 class P) */
    @Override
    public void setSpatializerEnabled(boolean enabled) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSpatializerEnabled");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] setSpatializerGlobalTransform (R-027 class P) */
    @Override
    public void setSpatializerGlobalTransform(float[] transform) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSpatializerGlobalTransform");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] setSpatializerParameter (R-027 class P) */
    @Override
    public void setSpatializerParameter(int key, byte[] value) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSpatializerParameter");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] setStreamVolumeForUid (R-027 class P) */
    @Override
    public void setStreamVolumeForUid(int streamType, int direction, int flags, String packageName, int uid, int pid, UserHandle userHandle, int targetSdkVersion) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setStreamVolumeForUid");  // AOSP requires system uid (Process.SYSTEM_UID)
    }

    /** [SYSTEM] setSupportedSystemUsages (R-027 class P) */
    @Override
    public void setSupportedSystemUsages(int[] systemUsages) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setSupportedSystemUsages");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] setSurroundFormatEnabled (R-027 class D) */
    @Override
    public boolean setSurroundFormatEnabled(int audioFormat, boolean enabled) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setSurroundFormatEnabled - no OH surround format control -> false");
        return false;
    }

    /** [SYSTEM] setTestDeviceConnectionState (R-027 class P) */
    @Override
    public void setTestDeviceConnectionState(AudioDeviceAttributes device, boolean connected) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setTestDeviceConnectionState");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] setUidDeviceAffinity (R-027 class S) */
    @Override
    public int setUidDeviceAffinity(IAudioPolicyCallback pcb, int uid, int[] deviceTypes, String[] deviceAddresses) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setUidDeviceAffinity - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [NO-EQUIV] setUserIdDeviceAffinity (R-027 class S) */
    @Override
    public int setUserIdDeviceAffinity(IAudioPolicyCallback pcb, int userId, int[] deviceTypes, String[] deviceAddresses) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setUserIdDeviceAffinity - hidden / system-only caller (HIDDEN)");
        return AudioManager.ERROR;
    }

    /** [BRIDGED] setVibrateSetting (R-027 class R) */
    @Override
    public void setVibrateSetting(int vibrateType, int vibrateSetting) throws RemoteException {
        // Stored per type exactly as AudioService keeps mVibrateSetting.
        synchronized (mVibrateLock) {
            mVibrateSetting = android.media.AudioSystem.getValueForVibrateSetting(
                    mVibrateSetting, vibrateType, vibrateSetting);
        }
    }

    /** [SYSTEM] setVolumeController (R-027 class P) */
    @Override
    public void setVolumeController(IVolumeController controller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVolumeController");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [SYSTEM] setVolumeControllerLongPressTimeoutEnabled (R-027 class P) */
    @Override
    public void setVolumeControllerLongPressTimeoutEnabled(boolean enable) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVolumeControllerLongPressTimeoutEnabled");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setVolumeForDevice (R-027 class P) */
    @Override
    public void setVolumeForDevice(VolumeInfo vi, AudioDeviceAttributes ada, String callingPackage) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVolumeForDevice");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING | android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] setVolumeGroupVolumeIndex (R-027 class P) */
    @Override
    public void setVolumeGroupVolumeIndex(int groupId, int index, int flags, String callingPackage, String attributionTag) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVolumeGroupVolumeIndex");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED | android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] setVolumePolicy (R-027 class P) */
    @Override
    public void setVolumePolicy(VolumePolicy policy) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVolumePolicy");  // AOSP requires android.permission.STATUS_BAR_SERVICE
    }

    /** [SYSTEM] setWiredDeviceConnectionState (R-027 class P) */
    @Override
    public void setWiredDeviceConnectionState(AudioDeviceAttributes aa, int state, String caller) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setWiredDeviceConnectionState");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] shouldNotificationSoundPlay (R-027 class P) */
    @Override
    public boolean shouldNotificationSoundPlay(AudioAttributes aa) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "shouldNotificationSoundPlay");  // AOSP requires android.permission.QUERY_AUDIO_STATE
    }

    /** [BRIDGED] shouldVibrate (R-027 class R) */
    @Override
    public boolean shouldVibrate(int vibrateType) throws RemoteException {
        // AudioService.shouldVibrate rule over the stored setting + ringer mode.
        int ringer = getRingerModeExternal();
        switch (getVibrateSetting(vibrateType)) {
            case AudioManager.VIBRATE_SETTING_ON:
                return ringer != AudioManager.RINGER_MODE_SILENT;
            case AudioManager.VIBRATE_SETTING_ONLY_SILENT:
                return ringer == AudioManager.RINGER_MODE_VIBRATE;
            default:
                return false;
        }
    }

    /** [NO-EQUIV] startLoudnessCodecUpdates (R-027 class D) */
    @Override
    public void startLoudnessCodecUpdates(int sessionId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "startLoudnessCodecUpdates - no OH loudness source -> no updates");
    }

    /** [BRIDGED] startWatchingRoutes (R-027 class R) */
    @Override
    public AudioRoutesInfo startWatchingRoutes(IAudioRoutesObserver observer) throws RemoteException {
        // [PARTIAL] current main route from the OH active output device; route
        // changes are not pushed to the observer (no OH route event bridged).
        AudioRoutesInfo ri = new AudioRoutesInfo();
        switch (ohDeviceToAndroidType(nativeOutDev())) {
            case AudioDeviceInfo.TYPE_WIRED_HEADSET:    ri.mainType = AudioRoutesInfo.MAIN_HEADSET; break;
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES: ri.mainType = AudioRoutesInfo.MAIN_HEADPHONES; break;
            case AudioDeviceInfo.TYPE_USB_HEADSET:      ri.mainType = AudioRoutesInfo.MAIN_USB; break;
            default:                                    ri.mainType = AudioRoutesInfo.MAIN_SPEAKER; break;
        }
        return ri;
    }

    /** [NO-EQUIV] stopLoudnessCodecUpdates (R-027 class D) */
    @Override
    public void stopLoudnessCodecUpdates(int sessionId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "stopLoudnessCodecUpdates - no OH loudness source");
    }

    /** [SYSTEM] supportsBluetoothVariableLatency (R-027 class P) */
    @Override
    public boolean supportsBluetoothVariableLatency() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "supportsBluetoothVariableLatency");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [BRIDGED] unregisterAudioPolicy (R-027 class R) */
    @Override
    public void unregisterAudioPolicy(IAudioPolicyCallback pcb) throws RemoteException {
        // No policy can be registered (registerAudioPolicy is refused), so the
        // policy is unknown; AudioService logs and returns in that case.
        if (pcb != null) AdapterLog.w(TAG, "unregisterAudioPolicy: unknown audio policy");
    }

    /** [NO-EQUIV] unregisterAudioPolicyAsync (R-027 class S) */
    @Override
    public void unregisterAudioPolicyAsync(IAudioPolicyCallback pcb) throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterAudioPolicyAsync - hidden / system-only caller (HIDDEN)");
    }

    /** [SYSTEM] unregisterAudioVolumeCallback (R-027 class P) */
    @Override
    public void unregisterAudioVolumeCallback(IAudioVolumeChangeDispatcher avc) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterAudioVolumeCallback");  // AOSP requires android.permission.MODIFY_AUDIO_SETTINGS_PRIVILEGED
    }

    /** [SYSTEM] unregisterCapturePresetDevicesRoleDispatcher (R-027 class P) */
    @Override
    public void unregisterCapturePresetDevicesRoleDispatcher(ICapturePresetDevicesRoleDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterCapturePresetDevicesRoleDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] unregisterHeadToSoundstagePoseCallback (R-027 class P) */
    @Override
    public void unregisterHeadToSoundstagePoseCallback(ISpatializerHeadToSoundStagePoseCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterHeadToSoundstagePoseCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [NO-EQUIV] unregisterLoudnessCodecUpdatesDispatcher (R-027 class D) */
    @Override
    public void unregisterLoudnessCodecUpdatesDispatcher(ILoudnessCodecUpdatesDispatcher dispatcher) throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterLoudnessCodecUpdatesDispatcher - no OH loudness source");
    }

    /** [NO-EQUIV] unregisterPreferredMixerAttributesDispatcher (R-027 class D) */
    @Override
    public void unregisterPreferredMixerAttributesDispatcher(IPreferredMixerAttributesDispatcher dispatcher) throws RemoteException {
        AdapterLog.noEquiv(TAG, "unregisterPreferredMixerAttributesDispatcher - no OH mixer control");
    }

    /** [BRIDGED] unregisterSpatializerCallback (R-027 class R) */
    @Override
    public void unregisterSpatializerCallback(ISpatializerCallback cb) throws RemoteException {
        // Nothing is kept for spatializer callbacks (see registerSpatializerCallback).
    }

    /** [SYSTEM] unregisterSpatializerHeadTrackingCallback (R-027 class P) */
    @Override
    public void unregisterSpatializerHeadTrackingCallback(ISpatializerHeadTrackingModeCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterSpatializerHeadTrackingCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] unregisterSpatializerOutputCallback (R-027 class P) */
    @Override
    public void unregisterSpatializerOutputCallback(ISpatializerOutputCallback cb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterSpatializerOutputCallback");  // AOSP requires android.permission.MODIFY_DEFAULT_AUDIO_EFFECTS
    }

    /** [SYSTEM] unregisterStrategyNonDefaultDevicesDispatcher (R-027 class P) */
    @Override
    public void unregisterStrategyNonDefaultDevicesDispatcher(IStrategyNonDefaultDevicesDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterStrategyNonDefaultDevicesDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] unregisterStrategyPreferredDevicesDispatcher (R-027 class P) */
    @Override
    public void unregisterStrategyPreferredDevicesDispatcher(IStrategyPreferredDevicesDispatcher dispatcher) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "unregisterStrategyPreferredDevicesDispatcher");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [SYSTEM] updateMixingRulesForPolicy (R-027 class P) */
    @Override
    public int updateMixingRulesForPolicy(AudioMix[] mixesToUpdate, AudioMixingRule[] updatedMixingRules, IAudioPolicyCallback pcb) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "updateMixingRulesForPolicy");  // AOSP requires android.permission.MODIFY_AUDIO_ROUTING
    }

    /** [NO-EQUIV] waitForAudioHandlerBarrier (R-027 class S) */
    @Override
    public void waitForAudioHandlerBarrier() throws RemoteException {
        AdapterLog.noEquiv(TAG, "waitForAudioHandlerBarrier - hidden / system-only caller (HIDDEN)");
    }
}
