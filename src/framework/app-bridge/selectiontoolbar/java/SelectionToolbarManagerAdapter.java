/*
 * SelectionToolbarManagerAdapter.java
 *
 * Route B in-process adapter for Context.SELECTION_TOOLBAR_SERVICE
 * ("selection_toolbar"). Satisfies SystemServiceRegistry's getServiceOrThrow
 * on phone form factors and immediately replies callback.onInvisible() on
 * showToolbar so apps fall back cleanly to local selection toolbars.
 */
package adapter.selectiontoolbar;

import android.os.RemoteException;
import android.view.selectiontoolbar.ISelectionToolbarCallback;
import android.view.selectiontoolbar.ISelectionToolbarManager;
import android.view.selectiontoolbar.ShowInfo;

import adapter.core.AdapterLog;

import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;

public final class SelectionToolbarManagerAdapter extends ISelectionToolbarManager.Stub {
    private static final String TAG = "OH_SelectionToolbar";
    private static final SelectionToolbarManagerAdapter INSTANCE =
            new SelectionToolbarManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final SelectionToolbarLogic mLogic = new SelectionToolbarLogic();

    private SelectionToolbarManagerAdapter() {}

    public static SelectionToolbarManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "selection_toolbar: remote selection toolbar unavailable; replying onInvisible");
        }
    }

    @Override
    public void showToolbar(ShowInfo showInfo, ISelectionToolbarCallback callback)
            throws RemoteException {
        Objects.requireNonNull(showInfo);
        Objects.requireNonNull(callback);
        logDeferredOnce();
        mLogic.onShowRequested();
        try {
            callback.onInvisible();
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "showToolbar callback.onInvisible failed: " + e);
        }
    }

    @Override
    public void hideToolbar() throws RemoteException {
        logDeferredOnce();
        mLogic.onHide();
    }

    @Override
    public void dismissToolbar() throws RemoteException {
        logDeferredOnce();
        mLogic.onDismiss();
    }
}
