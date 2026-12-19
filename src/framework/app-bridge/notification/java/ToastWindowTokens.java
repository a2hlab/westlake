/*
 * ToastWindowTokens.java
 *
 * Window tokens handed out by ToastQueue (NotificationManager_Adapter_design_v2
 * 5.1).  AOSP NotificationManagerService registers each toast's windowToken
 * with WMS via addWindowToken(TYPE_TOAST); WMS then accepts a TYPE_TOAST window
 * only when its attrs.token is such a token.  In-process, this registry is that
 * WMS-side record: WindowSessionAdapter asks it "is this a toast token?"
 * (design 5.6 W-2).
 */
package adapter.notification;

import android.os.IBinder;

import java.util.Collections;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public final class ToastWindowTokens {

    private static final Set<IBinder> sTokens =
            Collections.newSetFromMap(new ConcurrentHashMap<>());

    private ToastWindowTokens() {}

    static void register(IBinder windowToken) {
        if (windowToken != null) sTokens.add(windowToken);
    }

    static void unregister(IBinder windowToken) {
        if (windowToken != null) sTokens.remove(windowToken);
    }

    /** True for a live window token issued by ToastQueue. */
    public static boolean isToastToken(IBinder token) {
        return token != null && sTokens.contains(token);
    }
}
