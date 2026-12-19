package adapter.gms;

import android.app.IGrammaticalInflectionManager;
import android.content.AttributionSource;
import android.content.res.Configuration;
import android.os.Binder;
import android.os.UserHandle;

/**
 * In-process IGrammaticalInflectionManager.Stub adapter for Settings.System.getConfiguration.
 * getSystemGrammaticalGender enforces AOSP READ_SYSTEM_GRAMMATICAL_GENDER and AttributionSource
 * caller UID match before returning GRAMMATICAL_GENDER_NOT_SPECIFIED; peekSystemGrammaticalGenderByUserId
 * returns GRAMMATICAL_GENDER_NOT_SPECIFIED for same-user callers (matching AOSP); cross-user reads
 * and all writes fail closed.
 */
public final class GrammaticalInflectionManagerAdapter extends IGrammaticalInflectionManager.Stub {

    private static final String READ_SYSTEM_GRAMMATICAL_GENDER =
            "android.permission.READ_SYSTEM_GRAMMATICAL_GENDER";

    private static volatile GrammaticalInflectionManagerAdapter sInstance;

    private GrammaticalInflectionManagerAdapter() {}

    public static GrammaticalInflectionManagerAdapter getInstance() {
        GrammaticalInflectionManagerAdapter inst = sInstance;
        if (inst == null) {
            synchronized (GrammaticalInflectionManagerAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new GrammaticalInflectionManagerAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private static SecurityException unsupported(String op) {
        return new SecurityException("GrammaticalInflection." + op + " unsupported in OH adapter");
    }

    private static void enforceSameUser(int userId) {
        if (userId != UserHandle.getCallingUserId()) {
            throw new SecurityException("GrammaticalInflection cross-user access denied");
        }
    }

    @Override
    public void setRequestedApplicationGrammaticalGender(String appPackageName, int userId,
            int gender) {
        throw unsupported("setRequestedApplicationGrammaticalGender");
    }

    @Override
    public void setSystemWideGrammaticalGender(int gender, int userId) {
        throw unsupported("setSystemWideGrammaticalGender");
    }

    @Override
    public int getSystemGrammaticalGender(AttributionSource attributionSource, int userId) {
        if (attributionSource == null || attributionSource.getUid() != Binder.getCallingUid()) {
            throw new SecurityException("GrammaticalInflection AttributionSource UID mismatch");
        }
        GmsStubPermissions.enforcePermission("getSystemGrammaticalGender",
                READ_SYSTEM_GRAMMATICAL_GENDER);
        enforceSameUser(userId);
        return Configuration.GRAMMATICAL_GENDER_NOT_SPECIFIED;
    }

    @Override
    public int peekSystemGrammaticalGenderByUserId(AttributionSource attributionSource,
            int userId) {
        enforceSameUser(userId);
        return Configuration.GRAMMATICAL_GENDER_NOT_SPECIFIED;
    }
}
