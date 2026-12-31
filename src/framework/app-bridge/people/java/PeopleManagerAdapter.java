/*
 * PeopleManagerAdapter.java
 *
 * Route B in-process adapter for Context.PEOPLE_SERVICE ("people").
 * Supports own-user/own-pkg bounded LRU conversation statuses (addOrUpdateStatus,
 * clearStatus, clearStatuses, getStatuses) and honest empty baseline for
 * isConversation/getLastInteraction, while privileged cross-app conversation
 * listing/removal/listener APIs fail closed via AdapterLog.systemOnly.
 */
package adapter.people;

import android.app.ActivityThread;
import android.app.people.ConversationChannel;
import android.app.people.ConversationStatus;
import android.app.people.IConversationListener;
import android.app.people.IPeopleManager;
import android.content.pm.ParceledListSlice;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class PeopleManagerAdapter extends IPeopleManager.Stub {
    private static final String TAG = "OH_People";
    private static final PeopleManagerAdapter INSTANCE = new PeopleManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final PeopleLogic<ConversationStatus> mLogic = new PeopleLogic<>();

    private PeopleManagerAdapter() {}

    public static PeopleManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "people: bounded in-process status store (system conversation service deferred)");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static int myUserId() {
        return UserHandle.myUserId();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("PeopleManager." + method + " requires system privilege");
    }

    // --- Safe own-app status & query surface ---

    @Override
    public boolean isConversation(String packageName, int userId, String shortcutId)
            throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return false;
    }

    @Override
    public long getLastInteraction(String packageName, int userId, String shortcutId)
            throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return 0L;
    }

    @Override
    public void addOrUpdateStatus(
            String packageName, int userId, String conversationId, ConversationStatus status)
            throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        if (status != null) {
            mLogic.addOrUpdateStatus(packageName, userId, conversationId, status.getId(), status);
        }
    }

    @Override
    public void clearStatus(
            String packageName, int userId, String conversationId, String statusId)
            throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        mLogic.clearStatus(packageName, userId, conversationId, statusId);
    }

    @Override
    public void clearStatuses(String packageName, int userId, String conversationId)
            throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        mLogic.clearStatuses(packageName, userId, conversationId);
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public ParceledListSlice getStatuses(
            String packageName, int userId, String conversationId) throws RemoteException {
        PeopleLogic.checkOwnUser(userId, myUserId());
        PeopleLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        List<ConversationStatus> list = mLogic.getStatuses(packageName, userId, conversationId);
        return new ParceledListSlice(list);
    }

    // --- Privileged / system-only conversation directory APIs (fail closed) ---

    @Override
    public ConversationChannel getConversation(String packageName, int userId, String shortcutId) {
        throw denySystemOnly("getConversation");
    }

    @Override
    @SuppressWarnings("rawtypes")
    public ParceledListSlice getRecentConversations() {
        throw denySystemOnly("getRecentConversations");
    }

    @Override
    public void removeRecentConversation(String packageName, int userId, String shortcutId) {
        throw denySystemOnly("removeRecentConversation");
    }

    @Override
    public void removeAllRecentConversations() {
        throw denySystemOnly("removeAllRecentConversations");
    }

    @Override
    public void registerConversationListener(
            String packageName, int userId, String shortcutId, IConversationListener callback) {
        throw denySystemOnly("registerConversationListener");
    }

    @Override
    public void unregisterConversationListener(IConversationListener callback) {
        throw denySystemOnly("unregisterConversationListener");
    }
}
