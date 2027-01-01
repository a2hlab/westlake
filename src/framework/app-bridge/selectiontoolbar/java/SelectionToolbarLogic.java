/*
 * SelectionToolbarLogic.java
 *
 * Pure JVM-testable logic for Context.SELECTION_TOOLBAR_SERVICE ("selection_toolbar").
 * Honest remote-toolbar unavailable baseline tracking clean show/hide/dismiss state
 * transitions without blocking callers.
 */
package adapter.selectiontoolbar;

public final class SelectionToolbarLogic {
    private boolean mVisible = false;
    private long mShowCount = 0L;

    public static boolean isRemoteToolbarSupported() {
        return false;
    }

    public synchronized void onShowRequested() {
        mShowCount++;
        // Remote selection toolbar is not rendered on this platform; remains invisible.
        mVisible = false;
    }

    public synchronized void onHide() {
        mVisible = false;
    }

    public synchronized void onDismiss() {
        mVisible = false;
    }

    public synchronized boolean isVisible() {
        return mVisible;
    }

    public synchronized long showRequestCount() {
        return mShowCount;
    }
}
