/*
 * SensitiveContentProtectionLogic.java
 *
 * Pure testable logic for AOSP 17 ISensitiveContentProtectionManager
 * ("sensitive_content_protection_service").
 *
 * Contract:
 *   - setSensitiveContentProtection(windowToken, packageName, isProtected):
 *       1. windowToken == null -> IllegalArgumentException (matching AOSP)
 *       2. packageName must match the calling app's bound package name ->
 *          fail-closed SecurityException on cross-package spoofing
 *       3. Tracks active protected window tokens in-process (bounded map;
 *          clears entry on isProtected == false so closed windows do not leak)
 *       4. Logs [PARTIAL] once on first isProtected == true (honest boundary:
 *          OH has no cross-process Android screen-projection redaction service).
 */
package adapter.window;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

final class SensitiveContentProtectionLogic {

    static final int MAX_TRACKED_TOKENS = 256;

    interface Host {
        String callingPackageName();
        SecurityException systemOnly(String method);
        void logPartial(String message);
    }

    private final Host mHost;
    private final Object mLock = new Object();
    private final Map<Object, Boolean> mProtectedWindows = new LinkedHashMap<Object, Boolean>(16, 0.75f, true) {
        @Override
        protected boolean removeEldestEntry(Map.Entry<Object, Boolean> eldest) {
            return size() > MAX_TRACKED_TOKENS;
        }
    };
    private final AtomicBoolean mPartialLogged = new AtomicBoolean();

    SensitiveContentProtectionLogic(Host host) {
        mHost = host;
    }

    void setSensitiveContentProtection(Object windowToken, String packageName, boolean isProtected) {
        if (windowToken == null) {
            throw new IllegalArgumentException("windowToken must not be null");
        }
        String callerPkg = mHost.callingPackageName();
        if (packageName == null || packageName.isEmpty()
                || callerPkg == null || callerPkg.isEmpty()
                || !callerPkg.equals(packageName)) {
            throw mHost.systemOnly("setSensitiveContentProtection(packageName=" + packageName + ")");
        }
        synchronized (mLock) {
            if (isProtected) {
                mProtectedWindows.put(windowToken, Boolean.TRUE);
            } else {
                mProtectedWindows.remove(windowToken);
            }
        }
        if (isProtected && mPartialLogged.compareAndSet(false, true)) {
            mHost.logPartial("setSensitiveContentProtection(" + packageName
                    + ", true): tracked in-process; OH has no cross-process screen-projection redaction service");
        }
    }

    boolean isWindowProtected(Object windowToken) {
        if (windowToken == null) return false;
        synchronized (mLock) {
            return Boolean.TRUE.equals(mProtectedWindows.get(windowToken));
        }
    }

    int trackedWindowCount() {
        synchronized (mLock) {
            return mProtectedWindows.size();
        }
    }

    Map<Object, Boolean> snapshot() {
        synchronized (mLock) {
            return Collections.unmodifiableMap(new LinkedHashMap<>(mProtectedWindows));
        }
    }
}
