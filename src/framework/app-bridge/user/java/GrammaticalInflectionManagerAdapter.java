/*
 * GrammaticalInflectionManagerAdapter.java
 *
 * IGrammaticalInflectionManager adapter ("grammatical_inflection" service, API 34+).
 * Maintains per-package and system grammatical gender values in-process so apps calling
 * Context.getSystemService(GrammaticalInflectionManager.class) receive a non-null manager
 * with standard AOSP default semantics (GRAMMATICAL_GENDER_NOT_SPECIFIED = 0).
 */
package adapter.user;

import android.app.IGrammaticalInflectionManager;
import android.content.AttributionSource;
import android.content.res.Configuration;
import adapter.core.AdapterLog;

import java.util.concurrent.ConcurrentHashMap;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class GrammaticalInflectionManagerAdapter
        extends IGrammaticalInflectionManager.Stub
        implements IGrammaticalInflectionManager {

    private static final String TAG = "OH_GrammaticalInflection";
    private static volatile GrammaticalInflectionManagerAdapter sInstance;

    private final ConcurrentHashMap<String, Integer> mAppGender = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<Integer, Integer> mSystemGender = new ConcurrentHashMap<>();

    public static GrammaticalInflectionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (GrammaticalInflectionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new GrammaticalInflectionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private GrammaticalInflectionManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"grammatical_inflection\")");
    }

    @Override
    public void setRequestedApplicationGrammaticalGender(
            String appPackageName, int userId, int gender) {
        if (appPackageName != null) {
            mAppGender.put(userId + ":" + appPackageName, gender);
        }
    }

    @Override
    public void setSystemWideGrammaticalGender(int grammaticalGender, int userId) {
        mSystemGender.put(userId, grammaticalGender);
    }

    @Override
    public int getSystemGrammaticalGender(AttributionSource attributionSource, int userId) {
        return mSystemGender.getOrDefault(userId, Configuration.GRAMMATICAL_GENDER_NOT_SPECIFIED);
    }

    @Override
    public int peekSystemGrammaticalGenderByUserId(AttributionSource attributionSource, int userId) {
        return mSystemGender.getOrDefault(userId, Configuration.GRAMMATICAL_GENDER_NOT_SPECIFIED);
    }
}
