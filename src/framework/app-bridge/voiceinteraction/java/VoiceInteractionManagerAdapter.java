/*
 * VoiceInteractionManagerAdapter.java
 *
 * Routes Context.VOICE_INTERACTION_MANAGER_SERVICE ("voiceinteraction") ->
 * IVoiceInteractionManagerService.
 *
 * Eliminates repeated `getService("voiceinteraction") -> null` lookups across
 * Activity / VoiceInteractor / Assist queries, answering AOSP 17's honest
 * 0-active-service baseline and failing closed via AdapterLog.systemOnly on
 * every privileged session, sound-trigger, hotword, and keyphrase mutator.
 */
package adapter.voiceinteraction;

import android.content.ComponentName;
import android.content.Intent;
import android.hardware.soundtrigger.KeyphraseMetadata;
import android.hardware.soundtrigger.SoundTrigger;
import android.media.AudioFormat;
import android.media.permission.Identity;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.PersistableBundle;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.SharedMemory;
import android.service.voice.IMicrophoneHotwordDetectionVoiceInteractionCallback;
import android.service.voice.IVisualQueryDetectionVoiceInteractionCallback;
import android.service.voice.IVoiceInteractionSession;

import com.android.internal.app.IHotwordRecognitionStatusCallback;
import com.android.internal.app.IVisualQueryDetectionAttentionListener;
import com.android.internal.app.IVisualQueryRecognitionStatusListener;
import com.android.internal.app.IVoiceActionCheckCallback;
import com.android.internal.app.IVoiceInteractionAccessibilitySettingsListener;
import com.android.internal.app.IVoiceInteractionManagerService;
import com.android.internal.app.IVoiceInteractionSessionListener;
import com.android.internal.app.IVoiceInteractionSessionShowCallback;
import com.android.internal.app.IVoiceInteractionSoundTriggerSession;
import com.android.internal.app.IVoiceInteractor;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class VoiceInteractionManagerAdapter
        extends IVoiceInteractionManagerService.Stub
        implements IVoiceInteractionManagerService {

    private static final String TAG = "OH_VoiceInteraction";

    private static volatile VoiceInteractionManagerAdapter sInstance;

    public static VoiceInteractionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (VoiceInteractionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new VoiceInteractionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final VoiceInteractionLogic mLogic = new VoiceInteractionLogic(
            method -> AdapterLog.systemOnly(TAG, method));

    private VoiceInteractionManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"voiceinteraction\"; honest 0-service AOSP 17 baseline)");
    }

    // ------------------------------------------------------------------ Read-only honest 0-service queries

    @Override
    public boolean activeServiceSupportsAssist() throws RemoteException {
        return mLogic.activeServiceSupportsAssist();
    }

    @Override
    public boolean activeServiceSupportsLaunchFromKeyguard() throws RemoteException {
        return mLogic.activeServiceSupportsLaunchFromKeyguard();
    }

    @Override
    public boolean isSessionRunning() throws RemoteException {
        return mLogic.isSessionRunning();
    }

    @Override
    public ComponentName getActiveServiceComponentName() throws RemoteException {
        return null;
    }

    @Override
    public void getActiveServiceSupportedActions(List<String> voiceActions,
            IVoiceActionCheckCallback callback) throws RemoteException {
        if (callback != null) {
            callback.onComplete(Collections.emptyList());
        }
    }

    @Override
    public int getDisabledShowContext() throws RemoteException {
        return mLogic.getDisabledShowContext();
    }

    @Override
    public int getUserDisabledShowContext() throws RemoteException {
        return mLogic.getUserDisabledShowContext();
    }

    @Override
    public boolean getAccessibilityDetectionEnabled() throws RemoteException {
        return mLogic.getAccessibilityDetectionEnabled();
    }

    @Override
    public boolean isEnrolledForKeyphrase(int keyphraseId, String bcp47Locale)
            throws RemoteException {
        return mLogic.isEnrolledForKeyphrase();
    }

    @Override
    public KeyphraseMetadata getEnrolledKeyphraseMetadata(String keyphrase, String bcp47Locale)
            throws RemoteException {
        return null;
    }

    @Override
    public List<SoundTrigger.ModuleProperties> listModuleProperties(Identity originatorIdentity)
            throws RemoteException {
        return Collections.emptyList();
    }

    // ------------------------------------------------------------------ Privileged / active-service operations (fail-closed)

    @Override
    public void showSession(Bundle sessionArgs, int flags, String attributionTag)
            throws RemoteException {
        mLogic.rejectPrivileged("showSession");
    }

    @Override
    public boolean deliverNewSession(IBinder token, IVoiceInteractionSession session,
            IVoiceInteractor interactor) throws RemoteException {
        mLogic.rejectPrivileged("deliverNewSession");
        return false;
    }

    @Override
    public boolean showSessionFromSession(IBinder token, Bundle sessionArgs, int flags,
            String attributionTag) throws RemoteException {
        mLogic.rejectPrivileged("showSessionFromSession");
        return false;
    }

    @Override
    public boolean hideSessionFromSession(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("hideSessionFromSession");
        return false;
    }

    @Override
    public int startVoiceActivity(IBinder token, Intent intent, String resolvedType,
            String attributionTag) throws RemoteException {
        mLogic.rejectPrivileged("startVoiceActivity");
        return 0;
    }

    @Override
    public int startAssistantActivity(IBinder token, Intent intent, String resolvedType,
            String attributionTag, Bundle bundle) throws RemoteException {
        mLogic.rejectPrivileged("startAssistantActivity");
        return 0;
    }

    @Override
    public void requestDirectActions(IBinder token, int taskId, IBinder assistToken,
            RemoteCallback cancellationCallback, RemoteCallback callback) throws RemoteException {
        mLogic.rejectPrivileged("requestDirectActions");
    }

    @Override
    public void performDirectAction(IBinder token, String actionId, Bundle arguments, int taskId,
            IBinder assistToken, RemoteCallback cancellationCallback, RemoteCallback resultCallback)
            throws RemoteException {
        mLogic.rejectPrivileged("performDirectAction");
    }

    @Override
    public void setKeepAwake(IBinder token, boolean keepAwake) throws RemoteException {
        mLogic.rejectPrivileged("setKeepAwake");
    }

    @Override
    public void closeSystemDialogs(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("closeSystemDialogs");
    }

    @Override
    public void finish(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("finish");
    }

    @Override
    public void setDisabledShowContext(int flags) throws RemoteException {
        mLogic.rejectPrivileged("setDisabledShowContext");
    }

    @Override
    public SoundTrigger.KeyphraseSoundModel getKeyphraseSoundModel(int keyphraseId,
            String bcp47Locale) throws RemoteException {
        mLogic.rejectPrivileged("getKeyphraseSoundModel");
        return null;
    }

    @Override
    public int updateKeyphraseSoundModel(SoundTrigger.KeyphraseSoundModel model)
            throws RemoteException {
        mLogic.rejectPrivileged("updateKeyphraseSoundModel");
        return -1;
    }

    @Override
    public int deleteKeyphraseSoundModel(int keyphraseId, String bcp47Locale)
            throws RemoteException {
        mLogic.rejectPrivileged("deleteKeyphraseSoundModel");
        return -1;
    }

    @Override
    public void launchVoiceAssistFromKeyguard() throws RemoteException {
        mLogic.rejectPrivileged("launchVoiceAssistFromKeyguard");
    }

    @Override
    public boolean showSessionForActiveService(Bundle args, int sourceFlags, String attributionTag,
            IVoiceInteractionSessionShowCallback showCallback, IBinder activityToken)
            throws RemoteException {
        mLogic.rejectPrivileged("showSessionForActiveService");
        return false;
    }

    @Override
    public void hideCurrentSession() throws RemoteException {
        mLogic.rejectPrivileged("hideCurrentSession");
    }

    @Override
    public void onLockscreenShown() throws RemoteException {
        mLogic.rejectPrivileged("onLockscreenShown");
    }

    @Override
    public void registerVoiceInteractionSessionListener(IVoiceInteractionSessionListener listener)
            throws RemoteException {
        mLogic.rejectPrivileged("registerVoiceInteractionSessionListener");
    }

    @Override
    public void setUiHints(Bundle hints) throws RemoteException {
        mLogic.rejectPrivileged("setUiHints");
    }

    @Override
    public void setDisabled(boolean disabled) throws RemoteException {
        mLogic.rejectPrivileged("setDisabled");
    }

    @Override
    public void startListeningVisibleActivityChanged(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("startListeningVisibleActivityChanged");
    }

    @Override
    public void stopListeningVisibleActivityChanged(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("stopListeningVisibleActivityChanged");
    }

    @Override
    public void notifyActivityEventChanged(IBinder activityToken, int type) throws RemoteException {
        mLogic.notifyActivityEventChanged();
    }

    @Override
    public void updateState(PersistableBundle options, SharedMemory sharedMemory, IBinder token)
            throws RemoteException {
        mLogic.rejectPrivileged("updateState");
    }

    @Override
    public void initAndVerifyDetector(Identity voiceInteractorIdentity, PersistableBundle options,
            SharedMemory sharedMemory, IBinder token,
            IHotwordRecognitionStatusCallback callback, int detectorType) throws RemoteException {
        mLogic.rejectPrivileged("initAndVerifyDetector");
    }

    @Override
    public void destroyDetector(IBinder token) throws RemoteException {
        mLogic.rejectPrivileged("destroyDetector");
    }

    @Override
    public void shutdownHotwordDetectionService() throws RemoteException {
        mLogic.rejectPrivileged("shutdownHotwordDetectionService");
    }

    @Override
    public void subscribeVisualQueryRecognitionStatus(
            IVisualQueryRecognitionStatusListener listener) throws RemoteException {
        mLogic.rejectPrivileged("subscribeVisualQueryRecognitionStatus");
    }

    @Override
    public void enableVisualQueryDetection(IVisualQueryDetectionAttentionListener listener)
            throws RemoteException {
        mLogic.rejectPrivileged("enableVisualQueryDetection");
    }

    @Override
    public void disableVisualQueryDetection() throws RemoteException {
        mLogic.rejectPrivileged("disableVisualQueryDetection");
    }

    @Override
    public void startPerceiving(IVisualQueryDetectionVoiceInteractionCallback callback)
            throws RemoteException {
        mLogic.rejectPrivileged("startPerceiving");
    }

    @Override
    public void stopPerceiving() throws RemoteException {
        mLogic.rejectPrivileged("stopPerceiving");
    }

    @Override
    public void startListeningFromMic(AudioFormat audioFormat,
            IMicrophoneHotwordDetectionVoiceInteractionCallback callback) throws RemoteException {
        mLogic.rejectPrivileged("startListeningFromMic");
    }

    @Override
    public void startListeningFromExternalSource(ParcelFileDescriptor audioStream,
            AudioFormat audioFormat, PersistableBundle options, IBinder token,
            IMicrophoneHotwordDetectionVoiceInteractionCallback callback) throws RemoteException {
        mLogic.rejectPrivileged("startListeningFromExternalSource");
    }

    @Override
    public void stopListeningFromMic() throws RemoteException {
        mLogic.rejectPrivileged("stopListeningFromMic");
    }

    @Override
    public void triggerHardwareRecognitionEventForTest(
            SoundTrigger.KeyphraseRecognitionEvent event,
            IHotwordRecognitionStatusCallback callback) throws RemoteException {
        mLogic.rejectPrivileged("triggerHardwareRecognitionEventForTest");
    }

    @Override
    public IVoiceInteractionSoundTriggerSession createSoundTriggerSessionAsOriginator(
            Identity originatorIdentity, IBinder client,
            SoundTrigger.ModuleProperties moduleProperties) throws RemoteException {
        mLogic.rejectPrivileged("createSoundTriggerSessionAsOriginator");
        return null;
    }

    @Override
    public void setModelDatabaseForTestEnabled(boolean enabled, IBinder token)
            throws RemoteException {
        mLogic.rejectPrivileged("setModelDatabaseForTestEnabled");
    }

    @Override
    public void setSessionWindowVisible(IBinder token, boolean visible) throws RemoteException {
        mLogic.rejectPrivileged("setSessionWindowVisible");
    }

    @Override
    public void registerAccessibilityDetectionSettingsListener(
            IVoiceInteractionAccessibilitySettingsListener listener) throws RemoteException {
        mLogic.rejectPrivileged("registerAccessibilityDetectionSettingsListener");
    }

    @Override
    public void unregisterAccessibilityDetectionSettingsListener(
            IVoiceInteractionAccessibilitySettingsListener listener) throws RemoteException {
        mLogic.rejectPrivileged("unregisterAccessibilityDetectionSettingsListener");
    }

    @Override
    public void setInvocationEffectEnabled(boolean enabled) throws RemoteException {
        mLogic.rejectPrivileged("setInvocationEffectEnabled");
    }

    @Override
    public int getReadScreenContextRequestState(int userId) throws RemoteException {
        mLogic.rejectPrivileged("getReadScreenContextRequestState");
        return 0;
    }

    @Override
    public void incrementReadScreenContextRequestDeniedCountForUser(int userId)
            throws RemoteException {
        mLogic.rejectPrivileged("incrementReadScreenContextRequestDeniedCountForUser");
    }

    @Override
    public void clearReadScreenContextRequestDeniedCountForUser(int userId)
            throws RemoteException {
        mLogic.rejectPrivileged("clearReadScreenContextRequestDeniedCountForUser");
    }
}
