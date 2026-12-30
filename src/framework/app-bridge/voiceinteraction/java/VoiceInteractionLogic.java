/*
 * VoiceInteractionLogic.java
 *
 * Pure testable logic for AOSP 17 IVoiceInteractionManagerService
 * ("voiceinteraction") on a device with no active Android
 * VoiceInteractionService / hotword detector configured.
 *
 * Semantics:
 *  - Read-only capability/state queries return honest 0-service answers:
 *      activeServiceSupportsAssist -> false,
 *      activeServiceSupportsLaunchFromKeyguard -> false,
 *      isSessionRunning -> false,
 *      getDisabledShowContext / getUserDisabledShowContext -> 0,
 *      getAccessibilityDetectionEnabled -> false,
 *      isEnrolledForKeyphrase -> false,
 *      getActiveServiceComponentName -> null,
 *      listModuleProperties -> empty list.
 *  - Every privileged session, detector, sound-trigger, keyphrase model, and
 *    assist-control mutator fails closed with systemOnly SecurityException.
 */
package adapter.voiceinteraction;

import java.util.Objects;

public final class VoiceInteractionLogic {

    public interface Host {
        SecurityException systemOnly(String method);
    }

    private final Host mHost;

    public VoiceInteractionLogic(Host host) {
        mHost = Objects.requireNonNull(host, "host");
    }

    public boolean activeServiceSupportsAssist() {
        return false;
    }

    public boolean activeServiceSupportsLaunchFromKeyguard() {
        return false;
    }

    public boolean isSessionRunning() {
        return false;
    }

    public int getDisabledShowContext() {
        return 0;
    }

    public int getUserDisabledShowContext() {
        return 0;
    }

    public boolean getAccessibilityDetectionEnabled() {
        return false;
    }

    public boolean isEnrolledForKeyphrase() {
        return false;
    }

    /**
     * Activity.onPostCreate / onResume / onPause / onDestroy calls
     * IVoiceInteractionManagerService.notifyActivityEventChanged(mToken, type)
     * in every app process. When no active VoiceInteractionService exists
     * (mImpl == null), AOSP returns cleanly as a no-op without requiring any
     * system permission.
     */
    public void notifyActivityEventChanged() {
        // Honest 0-service no-op.
    }

    public void rejectPrivileged(String method) {
        throw mHost.systemOnly(method);
    }
}
