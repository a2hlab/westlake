/*
 * ContentProviderRegistry.java
 *
 * In-process registry for Android ContentProviders running within the adapter.
 *
 * Manages two categories of providers:
 *   1. Local providers: Android App's own ContentProviders, published via
 *      publishContentProviders(). Stored as IContentProvider Binder references.
 *   2. OH bridges: ContentProviderBridge instances that proxy to OH DataShare.
 *      Created on-demand when getContentProvider() is called for OH-backed data.
 *
 * This registry replaces the AMS-side ContentProvider management for the
 * adapter environment, since there is no real Android AMS running.
 *
 * Reference:
 *   Android: services/core/java/com/android/server/am/ContentProviderHelper.java
 */
package adapter.contentprovider;

import android.app.ActivityThread;
import android.app.ContentProviderHolder;
import android.content.IContentProvider;
import android.content.pm.ApplicationInfo;
import android.content.pm.ProviderInfo;
import android.os.IBinder;
import android.os.Process;
import adapter.core.AdapterLog;

import adapter.contentprovider.ContentProviderUriConverter;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public class ContentProviderRegistry {

    private static final String TAG = "OH_CPRegistry";

    // Singleton
    private static final ContentProviderRegistry sInstance = new ContentProviderRegistry();

    public static ContentProviderRegistry getInstance() {
        return sInstance;
    }

    // Map<authority, ContentProviderHolder> for locally published Android providers
    private final Map<String, ContentProviderHolder> mLocalProviders = new ConcurrentHashMap<>();

    // Map<authority, ContentProviderBridge> for OH DataShare bridges (cached)
    private final Map<String, ContentProviderBridge> mOhBridges = new ConcurrentHashMap<>();

    // Map<authority, ProviderInfo> of the app's OWN manifest providers, registered
    // at bind time (AppSchedulerBridge) BEFORE ActivityThread.installContentProviders
    // runs.  Closes the publish race: an early acquire of an own-app authority used
    // to fall through to the OH-bridge branch and poison ActivityThread's per-
    // authority cache with a dead DataShare bridge (Toutiao Mira PPMP 200ms retry
    // loop -> LIFECYCLE_TIMEOUT, 2026-08-18).
    private final Map<String, ProviderInfo> mOwnAppProviders = new ConcurrentHashMap<>();

    /**
     * Register the app's own manifest ProviderInfos (called from the bind path,
     * before any component code runs).  Authority strings may hold multiple
     * authorities separated by ";" — same convention as publishProviders().
     */
    public void registerOwnAppProviders(List<ProviderInfo> providers) {
        if (providers == null) return;
        for (ProviderInfo pi : providers) {
            if (pi == null || pi.authority == null) continue;
            for (String auth : pi.authority.split(";")) {
                auth = auth.trim();
                if (!auth.isEmpty()) {
                    mOwnAppProviders.put(auth, pi);
                }
            }
        }
        AdapterLog.d(TAG, "Registered " + providers.size() + " own-app manifest providers");
    }

    /** Optional same-APK cross-process provider resolver installed by SameAppSubProcessManager. */
    public interface RemoteSameAppResolver {
        ContentProviderHolder acquire(String authority, ProviderInfo info);
    }

    private static volatile RemoteSameAppResolver sRemoteSameAppResolver;

    public static void setRemoteSameAppResolver(RemoteSameAppResolver resolver) {
        sRemoteSameAppResolver = resolver;
    }

    private ContentProviderRegistry() {}

    // ========================================================================
    // Provider registration (called by ActivityManagerAdapter)
    // ========================================================================

    /**
     * Register locally published Android ContentProviders.
     * Called when an Android App process publishes its providers.
     *
     * @param providers List of ContentProviderHolder from the app
     */
    public void publishProviders(List<ContentProviderHolder> providers) {
        if (providers == null) return;

        for (ContentProviderHolder holder : providers) {
            if (holder == null || holder.info == null) continue;

            String authority = holder.info.authority;
            if (authority == null) continue;

            // An authority string may contain multiple authorities separated by ";"
            String[] authorities = authority.split(";");
            for (String auth : authorities) {
                auth = auth.trim();
                if (!auth.isEmpty()) {
                    if(adapter.core.GmsM403Flags.content())GmsProviderRuntime.publish(auth,holder);
                    mLocalProviders.put(auth, holder);
                    AdapterLog.d(TAG, "Published local provider: " + auth);
                }
            }
        }
    }

    /**
     * Remove a local provider reference.
     */
    public void removeProvider(String authority) {
        if (authority == null) return;
        if(adapter.core.GmsM403Runtime.providersWereUsed())GmsProviderRuntime.unpublish(authority);
        ContentProviderHolder removed = mLocalProviders.remove(authority);
        if (removed != null) {
            AdapterLog.d(TAG, "Removed local provider: " + authority);
        }
    }

    // ========================================================================
    // Provider acquisition (called by ActivityManagerAdapter.getContentProvider)
    // ========================================================================

    /**
     * Get a ContentProviderHolder for the given authority.
     *
     * Resolution order (ProviderAcquireDecision):
     *   1. locally published Android providers;
     *   2. the app's own providers installed at bind -> canRunHere info-only holder;
     *   3. an authority the host manifest declares but bind did not install: enabled now ->
     *      canRunHere holder, disabled -> null (as AOSP);
     *   4. otherwise an OH DataShare bridge (app-to-OH-system).
     *
     * @param authority The content provider authority
     * @return ContentProviderHolder with valid IContentProvider, or null
     */
    public ContentProviderHolder acquireProvider(String authority) {return acquireProvider(authority,true);}
    public ContentProviderHolder acquireProvider(String authority,boolean stable) {
        return acquireProvider(authority,stable,0);
    }
    public ContentProviderHolder acquireProvider(String authority,boolean stable,int userId) {
        ContentProviderHolder holder = acquireProvider(authority, stable, userId, null, false);
        if (holder != null) return holder;
        if ("media".equals(authority) && adapter.core.GmsM403Flags.content()
                && adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) {
            return maybeAcquireEmptyMediaStore();
        }
        return null;
    }

    /**
     * r5w: Read-only 0-row MediaStore fallback for ordinary apps when the provider
     * catalogue is incomplete (no QUERY_ALL_PACKAGES) and the caller's own APK does
     * not declare "media". Never creates an OH DataShare bridge, never exposes user
     * data, never runs for core/GMS callers or external-provider acquisitions, and
     * remains strictly fail-closed if an Android "media" provider is resolved or if
     * a non-catalogue BMS error occurs.
     */
    private ContentProviderHolder maybeAcquireEmptyMediaStore() {
        if (mLocalProviders.get("media") != null || mOwnAppProviders.get("media") != null) {
            return null;
        }
        try {
            if (adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider("media") != null) {
                return null;
            }
        } catch (RuntimeException | LinkageError unverified) {
            return null;
        }
        boolean incompleteCatalogue = false;
        try {
            adapter.packagemanager.GmsProviderDirectory.Resolved owner =
                    adapter.packagemanager.GmsProviderDirectory.resolve("media");
            if (owner != null) {
                return null;
            }
            return null;
        } catch (adapter.packagemanager.GmsProviderDirectory.IncompleteProviderCatalogue incomplete) {
            incompleteCatalogue = true;
        } catch (RuntimeException | LinkageError otherFailure) {
            return null;
        }
        if (!incompleteCatalogue) return null;
        ApplicationInfo host = hostAppInfo();
        if (host == null) return null;
        try {
            Class<?> cls = Class.forName("adapter.contentprovider.EmptyMediaStoreProvider");
            return (ContentProviderHolder) cls.getMethod("holderForHost", ApplicationInfo.class)
                    .invoke(null, host);
        } catch (Throwable unavailable) {
            AdapterLog.w(TAG, "EmptyMediaStoreProvider unavailable: " + unavailable);
            return null;
        }
    }

    public ContentProviderHolder acquireExternalProvider(String authority, int userId, IBinder token,
            boolean authorized) {
        GmsProviderRuntime.ExternalLease external = GmsProviderRuntime.externalLease(authority, token);
        if (external.uid() != android.os.Process.myUid() && !authorized) {
            throw new SecurityException("External provider permission denied");
        }
        return acquireProvider(authority, true, userId, external, authorized);
    }

    private ContentProviderHolder acquireProvider(String authority, boolean stable, int userId,
            GmsProviderRuntime.ExternalLease external, boolean authorized) {
        boolean routeAndroid = adapter.core.GmsM403Flags.content();
        if (authority == null) {
            if (routeAndroid) GmsProviderRuntime.requireUser(userId);
            return null;
        }

        ContentProviderHolder local = mLocalProviders.get(authority);
        ProviderInfo own = mOwnAppProviders.get(authority);
        boolean ohSettings = routeAndroid && "settings".equals(authority);
        if (routeAndroid) {
            try {
                GmsProviderRuntime.requireUser(userId);
                if (local != null) GmsProviderRuntime.requireLocalEnabled(local.info);
                else if (own != null) GmsProviderRuntime.requireLocalEnabled(own);
            } catch (IllegalStateException unverified) {
                if (!adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                return null;
            }
        }
        // Only when the authority is neither published nor installed at bind: does the host package's manifest declare
        // it (whatever its enabled state)?  Then it is the app's own provider and must never become an OH bridge.
        ProviderInfo declared = null;
        Boolean declaredEnabled = null;
        if ((local == null || local.provider == null) && own == null) {
            ApplicationInfo host = ohSettings ? null : hostAppInfo();
            if (ohSettings || (host != null && host.packageName != null)) {
                try {
                    declared = ohSettings
                            ? adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider(authority)
                            : adapter.packagemanager.AndroidPackageResolver.findDeclaredProvider(host.packageName, authority);
                    if (declared != null) {
                        declaredEnabled = adapter.packagemanager.AndroidPackageResolver.isEnabledNow(declared);
                    }
                } catch (adapter.packagemanager.AndroidPackageResolver.StaleProviderDeclaration stale) {
                    return null;
                } catch (IllegalStateException unverified) {
                    if (!routeAndroid || !adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                    return null;
                }
            }
        }
        boolean knownAndroidOwner = declared != null;
        if (ohSettings && local == null && own == null && Boolean.FALSE.equals(declaredEnabled)) return null;
        if (routeAndroid && local == null && own == null && declared != null) {
            try {
                String declaredHostProcess = adapter.activity.D2ServiceRouter.hostProcess(
                        routeAndroid, declared.packageName, declared.processName);
                if (!adapter.core.GmsM403Runtime.session().process.equals(declaredHostProcess)) {
                    // An own-package provider in another process requires D2.
                    declared = null;
                    declaredEnabled = null;
                }
            } catch (IllegalStateException unverified) {
                if (!adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                return null;
            }
        }
        if (routeAndroid && local == null && own == null && declared == null) {
            adapter.packagemanager.GmsProviderDirectory.Resolved owner;
            // The strict directory returns null for proven absence and throws for unavailable evidence.
            adapter.core.GmsM403Runtime.markProvidersUsed();
            try {
                owner = adapter.packagemanager.GmsProviderDirectory.resolve(authority);
            } catch (IllegalStateException unverified) {
                if (!adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                return null;
            }
            if (owner != null && external != null) {
                if (owner.identity.uid != external.uid() && !authorized) {
                    throw new SecurityException("External provider permission denied");
                }
                return GmsProviderRuntime.acquireExternal(authority, owner, external);
            }
            if (owner != null) return GmsProviderRuntime.acquire(authority, stable, owner);
            if (knownAndroidOwner) return null;
            if (GservicesProviderPolicy.GSERVICES.equals(authority)
                    || GservicesProviderPolicy.SETTINGS.equals(authority)) return null;
        }
        RemoteSameAppResolver remoteSameApp = sRemoteSameAppResolver;
        if (remoteSameApp != null && local == null && own == null
                && declared != null && Boolean.TRUE.equals(declaredEnabled)) {
            ContentProviderHolder remoteHolder = remoteSameApp.acquire(authority, declared);
            if (remoteHolder != null) {
                return remoteHolder;
            }
        }
        switch (ProviderAcquireDecision.decide(local != null && local.provider != null, own != null, declaredEnabled)) {
            case LOCAL:
                // 1. a provider this process published
                AdapterLog.d(TAG, "acquireProvider: found local provider for " + authority);
                return local;
            case CAN_RUN_HERE: {
                // 2. The app's OWN manifest provider, not (yet) published: replicate the
                // AMS canRunHere contract (ContentProviderHelper.java:256-275) — return an
                // info-only holder with provider == null and mLocal = true.  mLocal = true
                // makes ActivityThread.acquireProvider skip the publish wait
                // (ActivityThread.java:7331) and installProvider instantiate the provider
                // class in-process via the app ClassLoader (ActivityThread.java:7723/7770),
                // exactly as on stock Android when the caller's process may host the
                // provider.  Also reached for a provider the manifest disables but the app
                // enabled at runtime (setComponentEnabledSetting): AOSP installs it on demand.
                ProviderInfo info = own != null ? own : declared;
                if (own == null) mOwnAppProviders.put(authority, declared);
                AdapterLog.d(TAG, "acquireProvider: own-app authority " + authority
                        + " -> canRunHere info-only holder (client instantiates)"
                        + (own == null ? " [enabled after bind]" : ""));
                ContentProviderHolder ownHolder = new ContentProviderHolder(info);
                ownHolder.provider = null;
                ownHolder.mLocal = true;
                ownHolder.noReleaseNeeded = true;
                return ownHolder;
            }
            case NONE:
                // 3. Declared by the app but disabled (android:enabled="false" or a DISABLED
                // setting): AOSP ComputerEngine.resolveContentProvider returns null, so
                // getContentProviderImpl returns null and the client gets no provider.
                AdapterLog.w(TAG, "acquireProvider: own-app authority " + authority + " ("
                        + declared.name + ") is disabled -> null, as AOSP");
                return null;
            case OH_BRIDGE:
            default:
                break;
        }

        return acquireOhBridge(authority, routeAndroid);
    }

    private ContentProviderHolder acquireOhBridge(String authority, boolean requireHost) {
        ApplicationInfo host = requireHost ? hostAppInfo() : null;
        if (requireHost && host == null) return null;
        // Create or retrieve the OH DataShare bridge.
        ContentProviderBridge bridge = mOhBridges.get(authority);
        if (bridge == null) {
            AdapterLog.d(TAG, "acquireProvider: creating OH bridge for " + authority);
            bridge = new ContentProviderBridge(authority);
            mOhBridges.put(authority, bridge);
        }

        // Wrap bridge in a ContentProviderHolder.
        // G2.7 (2026-04-30): MUST populate info.applicationInfo + processName +
        // packageName, else AOSP ActivityThread.installProviderAuthoritiesLocked
        // NPEs on `holder.info.applicationInfo.uid` when DeviceConfig.getProperty
        // / Settings ContentResolver.call traverses the holder.
        ProviderInfo info = new ProviderInfo();
        info.authority = authority;
        info.name = "adapter.contentprovider.ContentProviderBridge";
        info.exported = true;
        info.processName = "com.adapter.cp_synth";
        info.packageName = "com.adapter.cp_synth";

        // Synthesize ApplicationInfo for the in-process bridge provider.
        // Field set kept minimal — installProviderAuthoritiesLocked reads
        // .uid; future paths may also read .packageName / .processName /
        // .targetSdkVersion / .flags.  Use current process identity so the
        // bridge looks like an in-process provider to AOSP framework code.
        info.applicationInfo = requireHost ? host : hostAppInfo();

        ContentProviderHolder holder = new ContentProviderHolder(info);
        holder.provider = bridge;
        holder.noReleaseNeeded = true;

        return holder;
    }

    /**
     * The host application's ApplicationInfo (produced by the real
     * PackageParser at bindApplication) — the process the bridge provider
     * runs in.  Never synthesized: the OH DataShare bridge has no manifest of
     * its own, so the only truthful ApplicationInfo is the host's.
     */
    private static ApplicationInfo hostAppInfo() {
        try {
            android.app.Application app = ActivityThread.currentApplication();
            if (app != null && app.getApplicationInfo() != null) {
                return app.getApplicationInfo();
            }
            String pkg = ActivityThread.currentPackageName();
            if (pkg != null) {
                return ActivityThread.getPackageManager().getApplicationInfo(pkg, 0, 0);
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "hostAppInfo unavailable: " + t);
        }
        return null;
    }

    /**
     * Check if a provider exists (either local or OH-backed).
     */
    public boolean hasProvider(String authority) {
        return mLocalProviders.containsKey(authority) || mOhBridges.containsKey(authority);
    }

    /**
     * Release all OH bridges. Called during adapter shutdown.
     */
    public void releaseAll() {
        for (ContentProviderBridge bridge : mOhBridges.values()) {
            bridge.release();
        }
        mOhBridges.clear();
        mLocalProviders.clear();
        AdapterLog.d(TAG, "Released all providers");
    }
}
