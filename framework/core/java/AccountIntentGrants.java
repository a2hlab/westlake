/*
 * Westlake: the account manager's consent screens for the app that asked, in the authenticator's process.
 */
package adapter.core;

import android.content.ComponentName;
import android.os.SystemClock;

import java.util.HashMap;
import java.util.Map;

/**
 * Android's account manager hands an app the authenticator's intent (KEY_INTENT) when a token needs the user's
 * consent first, and the app starts it although the authenticator's screen is not exported: microG's
 * AskPackageOverrideActivity and AskPermissionActivity are not. Here the authenticator's process (LocalAccounts)
 * records, when it gives such an intent to a package, that this package may start that one screen of its own
 * package for a while; the remote activity route (RemoteActivities.resolveHere) lets exactly that through.
 */
public final class AccountIntentGrants {
    private static final long VALID_MS = 10 * 60 * 1000;
    private static final Map<String, Long> GRANTS = new HashMap<>();

    private AccountIntentGrants() {}

    static synchronized void grant(String packageName, ComponentName screen) {
        if (packageName == null || screen == null) return;
        GRANTS.put(packageName + "/" + screen.flattenToString(), SystemClock.elapsedRealtime() + VALID_MS);
        System.err.println("[WL-ACCOUNTS] consent screen " + screen.getClassName() + " may be started by " + packageName);
    }

    public static synchronized boolean allows(String packageName, ComponentName screen) {
        if (packageName == null || screen == null) return false;
        Long until = GRANTS.get(packageName + "/" + screen.flattenToString());
        if (until == null) return false;
        if (until < SystemClock.elapsedRealtime()) {
            GRANTS.remove(packageName + "/" + screen.flattenToString());
            return false;
        }
        return true;
    }
}
