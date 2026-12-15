package android.app;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** Platform boundaries for AOSP's query and local-disable methods, inserted by the host harness. */
public abstract class PropertyInvalidatedCache<Query, Result> {
    private @interface NonNull {}
    private @interface Nullable {}
    private static final int NONCE_UNSET = 0, NONCE_DISABLED = 1, NONCE_BYPASS = 3;
    private static final boolean DEBUG = false, sEnabled = true;
    private static final String TAG = "cache";
    private static final Object sGlobalLock = new Object();
    private static final Map<PropertyInvalidatedCache<?, ?>, Boolean> sCaches = new HashMap<>();
    private static final Set<String> sDisabledKeys = new HashSet<>();
    private static volatile long nonce = 4;

    public static volatile Runnable onClear;
    private final Object mLock = new Object();
    private final Map<Query, Result> mCache = new HashMap<>() {
        @Override
        public void clear() {
            super.clear();
            Runnable hook = onClear;
            if (hook != null) hook.run();
        }
    };
    private final int[] mSkips = new int[4];
    private final String name;
    private final boolean mCacheNullResults;
    private long mLastSeenNonce = NONCE_UNSET;
    private int mClears, mHits, mMisses, mNulls;
    private boolean mDisabled;

    public static final class Args {
        private boolean cacheNulls;
        public Args(String module) {}
        public Args maxEntries(int entries) { return this; }
        public Args api(String api) { return this; }
        public Args cacheNulls(boolean value) { cacheNulls = value; return this; }
    }

    protected PropertyInvalidatedCache(Args args, String name, Object handler) {
        this.name = name;
        mCacheNullResults = args.cacheNulls;
        synchronized (sGlobalLock) {
            mDisabled = sDisabledKeys.contains(name);
            sCaches.put(this, Boolean.TRUE);
        }
    }

    private String cacheName() { return name; }
    private long getCurrentNonce() { return nonce; }
    private static boolean isReservedNonce(long value) { return value >= 0 && value <= 3; }
    public boolean bypass(Query query) { return false; }
    public static String apiFromProperty(String property) { return property; }
    public void invalidateCache() { nonce++; }
    public abstract Result recompute(Query query);

    private static final class Log {
        static void d(String tag, String message) {}
    }

    // AOSP cache methods
}
