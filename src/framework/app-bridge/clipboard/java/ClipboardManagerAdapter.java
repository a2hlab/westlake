/*
 * ClipboardManagerAdapter.java
 *
 * In-process adapter for the Android "clipboard" system service
 * (android.content.IClipboard).  Routed by OHServiceManager so
 * ClipboardManager's constructor (ClipboardManager.java:130-134,
 * ServiceManager.getServiceOrThrow("clipboard")) succeeds instead of making
 * getSystemService(CLIPBOARD_SERVICE) return null — which crashed Jetpack
 * Compose UIs with "null cannot be cast to non-null type ClipboardManager"
 * at AndroidComposeView.<init> (Toutiao main feed, 2026-08-19, after PM-P1
 * unblocked plugin installs; see Clipboard_Adapter_design_v2.html ch2).
 *
 * CB-P1 backend: a REAL in-process clipboard — set/get/has/clear and the
 * changed-listener surface all genuinely work; the honest boundary is that
 * clips do not cross into other apps (that is CB-P2, bridging OH pasteboard
 * via a new oh-kit module).  Same shape as ContentServiceAdapter's
 * in-process observer registry.
 *
 * IClipboard.aidl carries ZERO @EnforcePermission annotations (verified), so
 * extending Stub is safe here — no PermissionEnforcer constructor trap
 * (contrast PermissionManagerAdapter).  Explicit "implements IClipboard" is
 * kept deliberately: app hook frameworks proxy via getInterfaces() and see
 * an empty list on a bare Stub subclass (CS1 precedent).
 *
 * Constructor MUST stay zero-dependency (no file reads, no IPC): if it
 * throws, SystemServiceRegistry silently swallows the failure into a null
 * service and the Compose crash returns (design ch9 risk #1).
 */
package adapter.clipboard;

import android.content.ClipData;
import android.content.ClipDescription;
import android.content.IClipboard;
import android.content.IOnPrimaryClipChangedListener;
import android.os.RemoteCallbackList;
import adapter.core.AdapterLog;

public final class ClipboardManagerAdapter extends IClipboard.Stub
        implements IClipboard {

    private static final String TAG = "OH_ClipboardAdapter";

    private static volatile ClipboardManagerAdapter sInstance;

    private final Object mLock = new Object();
    private ClipData mPrimaryClip;          // guarded by mLock
    private String mPrimaryClipSource;      // callingPackage of last set

    private final RemoteCallbackList<IOnPrimaryClipChangedListener> mListeners =
            new RemoteCallbackList<>();

    public static ClipboardManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ClipboardManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ClipboardManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private ClipboardManagerAdapter() {
        // Zero-dependency by design — see class header.
        AdapterLog.i(TAG, "ClipboardManagerAdapter created (in-process backend, "
                + "route \"clipboard\")");
    }

    private void notifyChanged() {
        // ClipboardManager wraps each listener callback onto the caller's
        // handler itself (its own Stub posts to mHandler), so a direct
        // synchronous dispatch here matches AOSP threading semantics.
        int n = mListeners.beginBroadcast();
        for (int i = 0; i < n; i++) {
            try {
                mListeners.getBroadcastItem(i).dispatchPrimaryClipChanged();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "listener dispatch failed: " + t);
            }
        }
        mListeners.finishBroadcast();
    }

    // ------------------------------------------------------------------
    // Primary clip surface — real in-process implementation
    // ------------------------------------------------------------------

    @Override
    public void setPrimaryClip(ClipData clip, String callingPackage,
            String attributionTag, int userId, int deviceId) {
        synchronized (mLock) {
            mPrimaryClip = clip;
            mPrimaryClipSource = callingPackage;
        }
        AdapterLog.d(TAG, "[BRIDGED] setPrimaryClip from " + callingPackage);
        notifyChanged();
    }

    @Override
    public void setPrimaryClipAsPackage(ClipData clip, String callingPackage,
            String attributionTag, int userId, int deviceId, String sourcePackage) {
        synchronized (mLock) {
            mPrimaryClip = clip;
            mPrimaryClipSource = sourcePackage != null ? sourcePackage : callingPackage;
        }
        AdapterLog.d(TAG, "[BRIDGED] setPrimaryClipAsPackage src=" + sourcePackage);
        notifyChanged();
    }

    @Override
    public void clearPrimaryClip(String callingPackage, String attributionTag,
            int userId, int deviceId) {
        synchronized (mLock) {
            mPrimaryClip = null;
            mPrimaryClipSource = null;
        }
        AdapterLog.d(TAG, "[BRIDGED] clearPrimaryClip");
        notifyChanged();
    }

    @Override
    public ClipData getPrimaryClip(String pkg, String attributionTag,
            int userId, int deviceId) {
        synchronized (mLock) {
            return mPrimaryClip;
        }
    }

    @Override
    public ClipDescription getPrimaryClipDescription(String callingPackage,
            String attributionTag, int userId, int deviceId) {
        synchronized (mLock) {
            return mPrimaryClip != null ? mPrimaryClip.getDescription() : null;
        }
    }

    @Override
    public boolean hasPrimaryClip(String callingPackage, String attributionTag,
            int userId, int deviceId) {
        synchronized (mLock) {
            return mPrimaryClip != null;
        }
    }

    @Override
    public boolean hasClipboardText(String callingPackage, String attributionTag,
            int userId, int deviceId) {
        synchronized (mLock) {
            if (mPrimaryClip == null || mPrimaryClip.getItemCount() == 0) {
                return false;
            }
            CharSequence text = mPrimaryClip.getItemAt(0).getText();
            return text != null && text.length() > 0;
        }
    }

    @Override
    public String getPrimaryClipSource(String callingPackage,
            String attributionTag, int userId, int deviceId) {
        synchronized (mLock) {
            return mPrimaryClipSource;
        }
    }

    // ------------------------------------------------------------------
    // Listener surface — real registry, dead binders auto-pruned by
    // RemoteCallbackList
    // ------------------------------------------------------------------

    @Override
    public void addPrimaryClipChangedListener(IOnPrimaryClipChangedListener listener,
            String callingPackage, String attributionTag, int userId, int deviceId) {
        if (listener != null) {
            mListeners.register(listener);
            AdapterLog.d(TAG, "[BRIDGED] addPrimaryClipChangedListener " + callingPackage);
        }
    }

    @Override
    public void removePrimaryClipChangedListener(IOnPrimaryClipChangedListener listener,
            String callingPackage, String attributionTag, int userId, int deviceId) {
        if (listener != null) {
            mListeners.unregister(listener);
        }
    }

    // ------------------------------------------------------------------
    // HONEST surface: no system notification UI on this device
    // ------------------------------------------------------------------

    @Override
    public boolean areClipboardAccessNotificationsEnabledForUser(int userId) {
        return false;
    }

    @Override
    public void setClipboardAccessNotificationsEnabledForUser(boolean enable,
            int userId) {
        AdapterLog.d(TAG, "[HONEST] setClipboardAccessNotificationsEnabledForUser no-op");
    }
}
