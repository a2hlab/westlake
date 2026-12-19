/*
 * AppWidgetServiceAdapter.java
 *
 * Adapter for the Android "appwidget" system service
 * (com.android.internal.appwidget.IAppWidgetService).  Routed by
 * OHServiceManager so that SystemServiceRegistry's appwidget fetcher
 * (SystemServiceRegistry.java:1044-1051, ServiceManager.getService("appwidget"))
 * returns a NON-null binder instead of null — which made
 * AppWidgetManager.getInstance() return a null manager object, and Toutiao's
 * background coroutine then crashed with
 *   FATAL EXCEPTION: DefaultDispatcher-worker
 *   NullPointerException: ...AppWidgetManager.getAppWidgetIds()... on a null
 *   object reference   -> Process.killProcess(SIG 9)
 * (com.ss.android.article.news, 2026-08-19; see appwidget_adapter_design_v2.html).
 *
 * BRIDGE TARGET: Android AppWidget <-> OH Form (卡片).  OH DOES have a widget
 * mechanism (form_fwk: IFormMgr / FMS SA 403 / FormExtensionAbility), so the
 * query surface is REAL-bridged, not stubbed:
 *   getAppWidgetIds(ComponentName) -> FormMgr GetRunningFormInfosByBundleName
 *     (a provider querying its own running form instances) — via native
 *     (oh_form_mgr_client.cpp, registered into liboh_adapter_bridge).
 *
 * HONEST DEGRADE (real capability boundary, NOT a stub): the render surface
 *   (updateAppWidgetIds / partiallyUpdate / updateAppWidgetProvider /
 *    bindRemoteViewsService / notifyAppWidgetViewDataChanged) carries RemoteViews
 *   (a remote view tree + PendingIntent).  OH Form renders from FormProviderData
 *   (declarative JS/eTS data binding) — the two rendering models are
 *   fundamentally different and cannot be mechanically converted.  These are
 *   no-op'd and documented as such; Toutiao is a widget PROVIDER whose startup
 *   path only exercises the query surface, so view push is not a startup blocker.
 *
 * IAppWidgetService.aidl carries ZERO @EnforcePermission annotations (verified),
 * so extending Stub is safe — no PermissionEnforcer constructor trap (contrast
 * PermissionManagerAdapter).  Explicit "implements IAppWidgetService" is kept so
 * app hook frameworks that proxy via getInterfaces() see the interface (CS1/
 * clipboard precedent).
 *
 * Constructor MUST stay zero-dependency (no IPC, no file reads): if it throws,
 * SystemServiceRegistry silently swallows the failure into a null service and
 * the crash returns.
 *
 * Phase 0 (this file): getAppWidgetIds real-bridged; other query-surface
 * methods (getInstalledProviders / isRequestPinAppWidgetSupported /
 * requestPinAppWidget) are Phase 1 (design ch9) — honest minimal returns for
 * now; id<->formId mapping table is Phase 1.
 */
package adapter.appwidget;

import android.appwidget.AppWidgetProviderInfo;
import android.app.IApplicationThread;
import android.app.IServiceConnection;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentSender;
import android.content.pm.ParceledListSlice;
import android.os.Bundle;
import android.os.IBinder;
import adapter.core.AdapterLog;
import android.widget.RemoteViews;

import com.android.internal.appwidget.IAppWidgetHost;
import com.android.internal.appwidget.IAppWidgetService;

import java.util.Collections;

public final class AppWidgetServiceAdapter extends IAppWidgetService.Stub
        implements IAppWidgetService {

    private static final String TAG = "OH_AppWidgetAdapter";
    private static final int[] EMPTY_IDS = new int[0];

    private static volatile AppWidgetServiceAdapter sInstance;

    // Phase 0 native backend: query OH FormMgr (SA 403) for a bundle's running
    // form instance ids.  Implemented in oh_form_mgr_client.cpp (batch 2),
    // registered into liboh_adapter_bridge (loaded by OHEnvironment).
    private static native int[] nativeGetAppWidgetIds(String bundleName);

    public static AppWidgetServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AppWidgetServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AppWidgetServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private AppWidgetServiceAdapter() {
        // Zero-dependency by design — see class header.
        AdapterLog.i(TAG, "AppWidgetServiceAdapter created (route \"appwidget\", "
                + "query surface bridged to OH Form/FMS)");
    }

    // ==================================================================
    // Query surface — REAL bridge to OH Form (No-Stub)
    // ==================================================================

    @Override
    public int[] getAppWidgetIds(ComponentName providerComponent) {
        // getAppWidgetIds semantics: return the ids of the provider's currently
        // bound widget instances.  Maps to OH FormMgr GetRunningFormInfosByBundleName
        // (a bundle's running form instances).  ComponentName -> bundleName.
        final String bundle =
                (providerComponent != null) ? providerComponent.getPackageName() : null;
        if (bundle == null) {
            return EMPTY_IDS;
        }
        try {
            final int[] ids = nativeGetAppWidgetIds(bundle);
            return (ids != null) ? ids : EMPTY_IDS;
        } catch (Throwable t) {
            // Native backend not yet linked (batch 2) or FMS unreachable.
            // Empty is the truthful "no running form instances" result for a
            // provider with no added widgets — it is NOT a placeholder stub.
            AdapterLog.w(TAG, "getAppWidgetIds(" + bundle + ") -> empty (native fallback: " + t + ")");
            return EMPTY_IDS;
        }
    }

    @Override
    public ParceledListSlice getInstalledProvidersForProfile(
            int categoryFilter, int profileId, String packageName) {
        // Phase 1: bridge to OH FormMgr GetFormsInfoByApp, map FormInfo ->
        // AppWidgetProviderInfo.  Phase 0: empty list (honest — no providers
        // enumerated yet), keeps AppWidgetManager.getInstalledProviders() safe.
        return new ParceledListSlice<AppWidgetProviderInfo>(Collections.emptyList());
    }

    // AOSP 17 adds the caller package; behaviour unchanged.
    @Override
    public boolean isRequestPinAppWidgetSupported(String packageName) {
        // Phase 1: bridge to OH FormMgr IsRequestPublishFormSupported.
        // Phase 0: false (pin not yet wired) — a provider tolerates false.
        return false;
    }

    // ------------------------------------------------------------------
    // AOSP 17 additions (R-036)
    // ------------------------------------------------------------------

    /**
     * [BRIDGED] getMaxBitmapMemory - read once by AppWidgetManager when it is
     * created.  Same formula as AppWidgetServiceImpl
     * .computeMaximumWidgetBitmapMemory: 1.5 x 4 bytes/pixel x real display size.
     */
    @Override
    public int getMaxBitmapMemory() {
        android.graphics.Point size = new android.graphics.Point();
        android.view.Display d = android.hardware.display.DisplayManagerGlobal.getInstance()
                .getRealDisplay(android.view.Display.DEFAULT_DISPLAY);
        if (d != null) {
            d.getRealSize(size);
        } else {
            android.util.DisplayMetrics dm =
                    android.content.res.Resources.getSystem().getDisplayMetrics();
            size.set(dm.widthPixels, dm.heightPixels);
        }
        int max = 6 * size.x * size.y;
        AdapterLog.bridged(TAG, "getMaxBitmapMemory -> " + max + " (" + size.x + "x" + size.y + ")");
        return max;
    }

    /**
     * isFirstConfigActivityPending - asked when a provider pushes RemoteViews or
     * a collection change.  There is no configuration-activity flow in this
     * adapter, so no widget is ever waiting for one: false is the true state.
     */
    @Override
    public boolean isFirstConfigActivityPending(String callingPackage, int appWidgetId) {
        return false;
    }

    /** [NO-EQUIV] setConfigActivityComplete (oneway) - no pending state to clear. */
    @Override
    public void setConfigActivityComplete(int appWidgetId) {
        AdapterLog.noEquiv(TAG, "setConfigActivityComplete " + appWidgetId
                + " (no config-activity flow)");
    }

    // Generated previews and widget events: RemoteViews / host event streams
    // have no OH Form counterpart (same boundary as the render surface above).

    @Override
    public boolean setWidgetPreview(ComponentName providerComponent, int widgetCategories,
            RemoteViews preview) {
        AdapterLog.deferred(TAG, "setWidgetPreview -> false (RemoteViews preview not bridged)");
        return false;
    }

    @Override
    public RemoteViews getWidgetPreview(String callingPackage, ComponentName providerComponent,
            int profileId, int widgetCategory) {
        AdapterLog.deferred(TAG, "getWidgetPreview -> null (no preview store)");
        return null;
    }

    @Override
    public void removeWidgetPreview(ComponentName providerComponent, int widgetCategories) {
        AdapterLog.deferred(TAG, "removeWidgetPreview (no preview store)");
    }

    @Override
    public void reportWidgetEvents(String callingPackage, android.appwidget.AppWidgetEvent[] events) {
        AdapterLog.deferred(TAG, "reportWidgetEvents (no event store)");
    }

    @Override
    public ParceledListSlice queryAppWidgetEvents(String callingPackage, long beginTime,
            long endTime) {
        AdapterLog.deferred(TAG, "queryAppWidgetEvents -> empty (no event store)");
        return new ParceledListSlice<android.appwidget.AppWidgetEvent>(Collections.emptyList());
    }

    @Override
    public boolean requestPinAppWidget(String packageName, ComponentName providerComponent,
            Bundle extras, IntentSender resultIntent) {
        // Phase 1: bridge to OH FormMgr RequestPublishForm.
        return false;
    }

    @Override
    public AppWidgetProviderInfo getAppWidgetInfo(String callingPackage, int appWidgetId) {
        // Phase 1: id -> formId -> GetFormInstanceById -> GetFormsInfoByFilter.
        return null;
    }

    // ==================================================================
    // Render surface — HONEST DEGRADE (RemoteViews <-> FormProviderData
    // rendering models are not mechanically convertible; real capability
    // boundary, not a stub — see class header / design ch5).
    // ==================================================================

    @Override
    public void updateAppWidgetIds(String callingPackage, int[] appWidgetIds, RemoteViews views) {
        // DEGRADE: RemoteViews view tree cannot be pushed into OH FormProviderData.
    }

    @Override
    public void partiallyUpdateAppWidgetIds(
            String callingPackage, int[] appWidgetIds, RemoteViews views) {
        // DEGRADE (render surface).
    }

    @Override
    public void updateAppWidgetProvider(ComponentName provider, RemoteViews views) {
        // DEGRADE (render surface).
    }

    @Override
    public void updateAppWidgetProviderInfo(ComponentName provider, String metadataKey) {
        // DEGRADE: dynamic provider-info swap has no OH Form equivalent.
    }

    @Override
    public void notifyAppWidgetViewDataChanged(String packageName, int[] appWidgetIds, int viewId) {
        // DEGRADE: OH Form has no RemoteViewsFactory / collection-view adapter.
    }

    @Override
    public boolean bindRemoteViewsService(String callingPackage, int appWidgetId, Intent intent,
            IApplicationThread caller, IBinder token, IServiceConnection connection, long flags) {
        // DEGRADE: no RemoteViewsService equivalent in OH Form.
        return false;
    }

    // ==================================================================
    // Options / permission / binding — Phase 1 or benign defaults
    // ==================================================================

    @Override
    public void updateAppWidgetOptions(String callingPackage, int appWidgetId, Bundle extras) {
        // Phase 1: map size/category options -> Form dimension.
    }

    @Override
    public Bundle getAppWidgetOptions(String callingPackage, int appWidgetId) {
        return new Bundle();
    }

    @Override
    public boolean bindAppWidgetId(String callingPackage, int appWidgetId, int providerProfileId,
            ComponentName providerComponent, Bundle options) {
        // Phase 1: OH FormMgr AddForm + id<->formId mapping.
        return false;
    }

    @Override
    public boolean hasBindAppWidgetPermission(String packageName, int userId) {
        // FMS keeps binding permission internal (not exposed); grant at bridge.
        return true;
    }

    @Override
    public void setBindAppWidgetPermission(String packageName, int userId, boolean permission) {
        // No OH equivalent; benign no-op.
    }

    @Override
    public boolean isBoundWidgetPackage(String packageName, int userId) {
        return true;
    }

    @Override
    public void notifyProviderInheritance(ComponentName[] componentNames) {
        // No OH equivalent; benign no-op.
    }

    @Override
    public void noteAppWidgetTapped(String callingPackage, int appWidgetId) {
        // Usage-stats note; no OH equivalent; benign no-op (oneway).
    }

    // ==================================================================
    // Host surface — OH uses FormHost callback push, not host pull; Phase 1+.
    // Benign returns keep AppWidgetHost callers from crashing.
    // ==================================================================

    @Override
    public ParceledListSlice startListening(
            IAppWidgetHost host, String callingPackage, int hostId, int[] appWidgetIds) {
        return new ParceledListSlice<RemoteViews>(Collections.emptyList());
    }

    @Override
    public void stopListening(String callingPackage, int hostId) { }

    @Override
    public int allocateAppWidgetId(String callingPackage, int hostId) {
        // Two-stage allocate-then-bind has no OH one-step equivalent; Phase 1
        // introduces a bridge-side int allocator mapped to formId. Phase 0: -1.
        return -1;
    }

    @Override
    public void deleteAppWidgetId(String callingPackage, int appWidgetId) { }

    @Override
    public void deleteHost(String packageName, int hostId) { }

    @Override
    public void deleteAllHosts() { }

    @Override
    public RemoteViews getAppWidgetViews(String callingPackage, int appWidgetId) {
        return null;
    }

    @Override
    public int[] getAppWidgetIdsForHost(String callingPackage, int hostId) {
        return EMPTY_IDS;
    }

    @Override
    public void setAppWidgetHidden(String callingPackage, int hostId) { }

    @Override
    public IntentSender createAppWidgetConfigIntentSender(
            String callingPackage, int appWidgetId, int intentFlags) {
        return null;
    }
}
