package adapter.core;

import android.database.IContentObserver;
import android.net.Uri;
import android.os.RemoteException;
import android.util.Log;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * ContentService's observers, within one process. The shared Play services process needs them (it caches
 * Gservices values until told they changed), and so does any app that watches its own provider.
 */
public final class LocalContentObservers {
    private static final String TAG = "WL_Observers";

    private static final class Registration {
        final Uri uri;
        final boolean descendants;
        final IContentObserver observer;

        Registration(Uri uri, boolean descendants, IContentObserver observer) {
            this.uri = uri;
            this.descendants = descendants;
            this.observer = observer;
        }
    }

    private static final List<Registration> sRegistrations = new CopyOnWriteArrayList<>();

    private LocalContentObservers() {}

    /**
     * Whether this process delivers them: every process, as Android's ContentService does, unless
     * WESTLAKE_CONTENT_OBSERVERS=0. They ran only in the shared Play services process at first; an app that
     * watches its own provider never heard of a change (Gmail's account list waits for its mail provider's
     * "accounts loaded" notice, and stayed empty).
     */
    public static boolean active() {
        boolean on = !"0".equals(System.getenv("WESTLAKE_CONTENT_OBSERVERS"));
        if (on && !sLogged) {
            sLogged = true;
            Log.i(TAG, "content observers delivered in this process");
            System.err.println("[WL-OBSERVERS] content observers delivered in this process");
        }
        return on;
    }

    private static volatile boolean sLogged;

    public static void register(Uri uri, boolean descendants, IContentObserver observer) {
        if (uri != null && observer != null) sRegistrations.add(new Registration(uri, descendants, observer));
    }

    public static void unregister(IContentObserver observer) {
        if (observer == null) return;
        sRegistrations.removeIf(r -> r.observer.asBinder() == observer.asBinder());
    }

    /**
     * As ObserverNode.collectObservers: an observer hears of a change to its own URI or below it if it
     * asked for descendants, and of a change at any URI above it.
     */
    public static void notifyChange(Uri[] uris, IContentObserver origin, boolean originWantsSelf, int flags, int user) {
        if (uris == null) return;
        for (Uri uri : uris) {
            for (Registration registration : sRegistrations) {
                if (!matches(registration, uri)) continue;
                boolean own = origin != null && registration.observer.asBinder() == origin.asBinder();
                if (own && !originWantsSelf) continue;
                try {
                    registration.observer.onChangeEtc(own, new Uri[] {uri}, flags, user);
                } catch (RemoteException | RuntimeException e) {
                    Log.w(TAG, "observer failed: " + e.getClass().getName());
                }
            }
        }
    }

    private static boolean matches(Registration registration, Uri changed) {
        String observed = registration.uri.toString();
        String uri = changed.toString();
        return uri.equals(observed) || observed.startsWith(uri + "/")
                || (registration.descendants && uri.startsWith(observed + "/"));
    }
}
