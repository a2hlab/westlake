package adapter.search;

import android.app.ActivityThread;
import android.app.ISearchManager;
import android.app.SearchManager;
import android.app.SearchableInfo;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Bundle;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;

/**
 * RC-59: AOSP-conformant ISearchManager adapter for Context.SEARCH_SERVICE ("search").
 *
 * Activity.getSystemService(Context.SEARCH_SERVICE) constructs SearchManager via
 * ServiceManager.getServiceOrThrow("search"). While unrouted, any Activity inflating a
 * SearchView in onCreateOptionsMenu (e.g. tw.com.gamer.android.animad) threw
 * IllegalStateException(ServiceNotFoundException: No service published for: search).
 *
 * Implements real AOSP Searchables semantics in-process over PackageManagerAdapter:
 *  - getSearchableInfo(): parses the target activity's android.app.searchable XML via
 *    SearchableInfo.getActivityMetaData(), with android.app.default_searchable fallback
 *    on both <activity> and <application> metadata.
 *  - getSearchablesInGlobalSearch() / getGlobalSearchActivities() / getGlobalSearchActivity()
 *    / getWebSearchActivity(): real PackageManager intent queries.
 *  - launchAssist(): no OH system assist service is bound; logs honestly and returns.
 */
public final class SearchManagerAdapter extends ISearchManager.Stub implements ISearchManager {
    private static final String TAG = "OH_SearchManagerAdapter";
    private static final String MD_LABEL_DEFAULT_SEARCHABLE = "android.app.default_searchable";
    private static final String MD_SEARCHABLE_SYSTEM_SEARCH = "*";

    private static final class CacheEntry {
        final SearchableInfo info;
        CacheEntry(SearchableInfo info) {
            this.info = info;
        }
    }

    private static final class Instance {
        static final SearchManagerAdapter SERVICE = new SearchManagerAdapter();
    }

    public static SearchManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private final ConcurrentHashMap<ComponentName, CacheEntry> mCache = new ConcurrentHashMap<>();

    private SearchManagerAdapter() {
        AdapterLog.i(TAG, "created (route \"search\"; real AOSP Searchables metadata + PackageManager queries)");
    }

    private static Context resolveContext() {
        Context app = ActivityThread.currentApplication();
        if (app != null) return app;
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    @Override
    public SearchableInfo getSearchableInfo(ComponentName launchActivity) throws RemoteException {
        if (launchActivity == null) return null;
        CacheEntry cached = mCache.get(launchActivity);
        if (cached != null) return cached.info;

        SearchableInfo resolved = resolveSearchableInfo(launchActivity);
        mCache.put(launchActivity, new CacheEntry(resolved));
        return resolved;
    }

    private SearchableInfo resolveSearchableInfo(ComponentName launchActivity) {
        Context ctx = resolveContext();
        if (ctx == null) return null;
        PackageManager pm = ctx.getPackageManager();
        if (pm == null) return null;

        ActivityInfo ai;
        try {
            ai = pm.getActivityInfo(launchActivity, PackageManager.GET_META_DATA);
        } catch (PackageManager.NameNotFoundException e) {
            return null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "getActivityInfo(" + launchActivity + ") failed: " + t);
            return null;
        }
        if (ai == null) return null;

        // 1) Direct android.app.searchable XML metadata on the activity itself.
        SearchableInfo direct = loadSearchableMetaData(ctx, ai);
        if (direct != null) return direct;

        // 2) AOSP default_searchable fallback on <activity>, then <application>.
        String refActivityName = null;
        Bundle md = ai.metaData;
        if (md != null) {
            refActivityName = md.getString(MD_LABEL_DEFAULT_SEARCHABLE);
        }
        if (refActivityName == null) {
            Bundle appMd = (ai.applicationInfo != null) ? ai.applicationInfo.metaData : null;
            if (appMd == null) {
                try {
                    ApplicationInfo appInfo = pm.getApplicationInfo(
                            launchActivity.getPackageName(), PackageManager.GET_META_DATA);
                    if (appInfo != null) appMd = appInfo.metaData;
                } catch (Throwable ignored) {
                }
            }
            if (appMd != null) {
                refActivityName = appMd.getString(MD_LABEL_DEFAULT_SEARCHABLE);
            }
        }
        if (refActivityName == null || refActivityName.isEmpty()
                || MD_SEARCHABLE_SYSTEM_SEARCH.equals(refActivityName)) {
            return null;
        }

        String pkg = launchActivity.getPackageName();
        ComponentName referred = refActivityName.charAt(0) == '.'
                ? new ComponentName(pkg, pkg + refActivityName)
                : new ComponentName(pkg, refActivityName);
        if (referred.equals(launchActivity)) return null;

        try {
            ActivityInfo refAi = pm.getActivityInfo(referred, PackageManager.GET_META_DATA);
            return refAi != null ? loadSearchableMetaData(ctx, refAi) : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static SearchableInfo loadSearchableMetaData(Context ctx, ActivityInfo ai) {
        if (ai == null || ai.metaData == null || !ai.metaData.containsKey("android.app.searchable")) {
            return null;
        }
        try {
            return SearchableInfo.getActivityMetaData(ctx, ai, UserHandle.USER_SYSTEM);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "SearchableInfo.getActivityMetaData(" + ai.packageName + "/" + ai.name
                    + ") failed: " + t);
            return null;
        }
    }

    @Override
    public List<SearchableInfo> getSearchablesInGlobalSearch() throws RemoteException {
        Context ctx = resolveContext();
        if (ctx == null) return Collections.emptyList();
        PackageManager pm = ctx.getPackageManager();
        if (pm == null) return Collections.emptyList();

        List<ResolveInfo> list;
        try {
            list = pm.queryIntentActivities(new Intent(Intent.ACTION_SEARCH), PackageManager.GET_META_DATA);
        } catch (Throwable t) {
            return Collections.emptyList();
        }
        if (list == null || list.isEmpty()) return Collections.emptyList();

        ArrayList<SearchableInfo> out = new ArrayList<>();
        for (ResolveInfo ri : list) {
            if (ri == null || ri.activityInfo == null) continue;
            SearchableInfo info = loadSearchableMetaData(ctx, ri.activityInfo);
            if (info != null && info.shouldIncludeInGlobalSearch()) {
                out.add(info);
            }
        }
        return out;
    }

    @Override
    public List<ResolveInfo> getGlobalSearchActivities() throws RemoteException {
        Context ctx = resolveContext();
        if (ctx == null) return Collections.emptyList();
        PackageManager pm = ctx.getPackageManager();
        if (pm == null) return Collections.emptyList();

        try {
            List<ResolveInfo> list = pm.queryIntentActivities(
                    new Intent(SearchManager.INTENT_ACTION_GLOBAL_SEARCH),
                    PackageManager.MATCH_DEFAULT_ONLY);
            return list != null ? new ArrayList<>(list) : Collections.emptyList();
        } catch (Throwable t) {
            return Collections.emptyList();
        }
    }

    @Override
    public ComponentName getGlobalSearchActivity() throws RemoteException {
        List<ResolveInfo> list = getGlobalSearchActivities();
        if (list != null && !list.isEmpty()) {
            ResolveInfo top = list.get(0);
            if (top != null && top.activityInfo != null) {
                return new ComponentName(top.activityInfo.packageName, top.activityInfo.name);
            }
        }
        return null;
    }

    @Override
    public ComponentName getWebSearchActivity() throws RemoteException {
        Context ctx = resolveContext();
        if (ctx == null) return null;
        PackageManager pm = ctx.getPackageManager();
        if (pm == null) return null;

        try {
            ResolveInfo ri = pm.resolveActivity(
                    new Intent(Intent.ACTION_WEB_SEARCH),
                    PackageManager.MATCH_DEFAULT_ONLY);
            if (ri != null && ri.activityInfo != null) {
                return new ComponentName(ri.activityInfo.packageName, ri.activityInfo.name);
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    @Override
    public void launchAssist(int userHandle, Bundle args) throws RemoteException {
        AdapterLog.partial(TAG, "launchAssist(user=" + userHandle + "): no OH system assist service bound");
    }
}
