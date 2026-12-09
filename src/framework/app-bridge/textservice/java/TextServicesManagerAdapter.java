/*
 * TextServicesManagerAdapter.java
 *
 * Adapter implementation of ITextServicesManager ("textservices") for the OH
 * environment -- the App-process stand-in for AOSP TextServicesManagerService.
 *
 * Design: doc/design/sub-service/TextServices_Adapter_design_v2.html
 *   ch3  OH has no spell-checker capability (IMF / ArkUI / kika / ai_engine
 *        expose no "text -> misspellings + suggestions" face).
 *   ch4  L2 of the three-layer plan: this class answers exactly what AOSP's
 *        TSMS answers when NO spell-checker provider is installed (source:
 *        TextServicesManagerService, zero-provider branches).  It states the
 *        real state of this system; it never fabricates a session that would
 *        say "everything is spelled right" (that would be a stub).
 *   ch5  per-method table.  L1 (the IME-side suppress flag) lives in
 *        InputMethodManagerAdapter; L3 (an in-process engine, TS-P2) would
 *        turn these answers into real provider information without any App
 *        code change.
 *
 * Why this exists at all: TextServicesManager.createInstance() calls
 * ServiceManager.getServiceOrThrow("textservices"); with no binder the
 * SystemServiceRegistry fetcher throws + logs on EVERY getSystemService
 * (null is not cached), and Apps using the public TextServicesManager API
 * get null where Android never returns null.
 */
package adapter.textservice;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.app.Application;
import android.os.Bundle;
import android.os.RemoteException;
import android.provider.Settings;
import android.view.textservice.SpellCheckerInfo;
import android.view.textservice.SpellCheckerSubtype;

import com.android.internal.textservice.ISpellCheckerSessionListener;
import com.android.internal.textservice.ITextServicesManager;
import com.android.internal.textservice.ITextServicesSessionListener;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class TextServicesManagerAdapter extends ITextServicesManager.Stub
        implements ITextServicesManager {

    private static final String TAG = "OH_TSMAdapter";

    private static volatile TextServicesManagerAdapter sInstance;

    /** First "no provider" answer is WARN-level (design I8 / honest boundary); later ones DEBUG. */
    private volatile boolean mNoProviderAnnounced;

    public static TextServicesManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (TextServicesManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new TextServicesManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    public TextServicesManagerAdapter() {
        AdapterLog.i(TAG, "[" + TAG + "] instantiated (zero-provider TSMS semantics; "
                + "OH has no spell-checker service, design TextServices_Adapter_design_v2 ch3)");
    }

    private void noProvider(String what) {
        if (!mNoProviderAnnounced) {
            mNoProviderAnnounced = true;
            AdapterLog.noEquiv(TAG, what + ": no spell-checker provider on OH -> same answer as an"
                    + " Android device with no SpellCheckerService installed");
        } else if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, what + " -> none (zero-provider)");
        }
    }

    // ------------------------------------------------------------------
    // Provider enumeration (zero-provider branches of TSMS)
    // ------------------------------------------------------------------

    @Override
    public SpellCheckerInfo getCurrentSpellChecker(int userId, String locale) throws RemoteException {
        noProvider("getCurrentSpellChecker(locale=" + locale + ")");
        return null;
    }

    @Override
    public SpellCheckerSubtype getCurrentSpellCheckerSubtype(int userId,
            boolean allowImplicitlySelectedSubtype) throws RemoteException {
        noProvider("getCurrentSpellCheckerSubtype");
        return null;
    }

    @Override
    public SpellCheckerInfo[] getEnabledSpellCheckers(int userId) throws RemoteException {
        noProvider("getEnabledSpellCheckers");
        return new SpellCheckerInfo[0];
    }

    // ------------------------------------------------------------------
    // Session binding: TSMS returns silently when there is no provider
    // (no ITextServicesSessionListener.onServiceConnected), so the client
    // SpellCheckerSession stays unconnected and its requests are never run.
    // ------------------------------------------------------------------

    @Override
    public void getSpellCheckerService(int userId, String sciId, String locale,
            ITextServicesSessionListener tsListener, ISpellCheckerSessionListener scListener,
            Bundle bundle, int supportedAttributes) throws RemoteException {
        AdapterLog.w(TAG, "getSpellCheckerService(sciId=" + sciId + ", locale=" + locale
                + "): no provider on OH, session not connected (TS-P2 would bind an in-process engine)");
    }

    @Override
    public void finishSpellCheckerService(int userId, ISpellCheckerSessionListener listener)
            throws RemoteException {
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "finishSpellCheckerService: nothing bound");
        }
    }

    // ------------------------------------------------------------------
    // Settings-backed enable flag: the same key TSMS reads
    // (Settings.Secure.SPELL_CHECKER_ENABLED, default true), independent of
    // whether a provider exists -- exactly AOSP.
    // ------------------------------------------------------------------

    @Override
    public boolean isSpellCheckerEnabled(int userId) throws RemoteException {
        boolean enabled = true;
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                enabled = Settings.Secure.getInt(app.getContentResolver(),
                        Settings.Secure.SPELL_CHECKER_ENABLED, 1) == 1;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "isSpellCheckerEnabled: Settings read failed, using AOSP default true: " + t);
        }
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "isSpellCheckerEnabled -> " + enabled);
        }
        return enabled;
    }
}
