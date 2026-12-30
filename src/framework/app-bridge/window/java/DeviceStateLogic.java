/*
 * DeviceStateLogic.java
 *
 * Pure testable logic for AOSP 17 IDeviceStateManager ("device_state").
 *
 * Candybar non-foldable OnePlus hardware exposes exactly one device state:
 *   - identifier = 0 (DEFAULT_STATE_IDENTIFIER)
 *   - name = "DEFAULT"
 *   - empty physical/system properties
 *   - baseState = DEFAULT, currentState = DEFAULT
 *
 * Privileged state-override mutators (requestState, cancelStateRequest,
 * requestBaseStateOverride, cancelBaseStateOverride,
 * onStateRequestOverlayDismissed) require CONTROL_DEVICE_STATE and fail closed.
 */
package adapter.window;

import java.util.LinkedHashSet;
import java.util.Set;

final class DeviceStateLogic {

    static final int DEFAULT_STATE_IDENTIFIER = 0;
    static final String DEFAULT_STATE_NAME = "DEFAULT";
    static final int MAX_CALLBACKS = 64;

    interface Host {
        SecurityException systemOnly(String method);
    }

    private final Host mHost;
    private final Object mLock = new Object();
    private final Set<Object> mCallbacks = new LinkedHashSet<>();

    DeviceStateLogic(Host host) {
        mHost = host;
    }

    int defaultIdentifier() {
        return DEFAULT_STATE_IDENTIFIER;
    }

    String defaultName() {
        return DEFAULT_STATE_NAME;
    }

    void registerCallback(Object callback) {
        if (callback == null) {
            throw new IllegalArgumentException("callback must not be null");
        }
        synchronized (mLock) {
            if (mCallbacks.size() >= MAX_CALLBACKS && !mCallbacks.contains(callback)) {
                Object oldest = mCallbacks.iterator().next();
                mCallbacks.remove(oldest);
            }
            mCallbacks.add(callback);
        }
    }

    int callbackCount() {
        synchronized (mLock) {
            return mCallbacks.size();
        }
    }

    void requestState() {
        throw mHost.systemOnly("requestState");
    }

    void cancelStateRequest() {
        throw mHost.systemOnly("cancelStateRequest");
    }

    void requestBaseStateOverride() {
        throw mHost.systemOnly("requestBaseStateOverride");
    }

    void cancelBaseStateOverride() {
        throw mHost.systemOnly("cancelBaseStateOverride");
    }

    void onStateRequestOverlayDismissed() {
        throw mHost.systemOnly("onStateRequestOverlayDismissed");
    }
}
