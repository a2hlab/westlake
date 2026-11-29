package adapter.core;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.app.ActivityThread;
import android.app.Application;
import android.content.AbstractThreadedSyncAdapter;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.ISyncAdapter;
import android.content.ISyncContext;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.SyncResult;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.res.Resources;
import android.content.res.XmlResourceParser;
import android.os.Bundle;
import android.os.IBinder;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Runs an app's own sync adapters, as Android's SyncManager does for it: once the app runs, each adapter it declares
 * (android.content.SyncAdapter) is initialized for every account of its type whose syncable state is still unknown,
 * and syncs once there when automatic sync is on; the app's requestSync calls run the adapter. Westlake had no sync
 * manager, so an adapter never ran: Gmail registers a Google account for its mail (gmail-ls) in that first sync and
 * listed none ("add at least one email address"). Syncs run one at a time per app; no periodic syncs, no backoff.
 */
public final class LocalSyncManager {
    private static final String ANDROID_NS = "http://schemas.android.com/apk/res/android";
    private static final ExecutorService RUNNER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "westlake-sync");
        t.setDaemon(true);
        return t;
    });
    private static volatile boolean sStarted;
    private static final Set<String> sRunning = java.util.Collections.synchronizedSet(new HashSet<>());

    private LocalSyncManager() {}

    private static final class Adapter {
        final ComponentName component;
        final String authority;
        final String accountType;
        Adapter(ComponentName component, String authority, String accountType) {
            this.component = component;
            this.authority = authority;
            this.accountType = accountType;
        }
    }

    /** Starts initializing the app's adapters once the Application exists (first content service call). */
    public static void start() {
        if (sStarted || ActivityThread.currentApplication() == null) return;
        synchronized (LocalSyncManager.class) {
            if (sStarted) return;
            sStarted = true;
        }
        RUNNER.execute(() -> {
            try {
                Thread.sleep(3000);
                initializeAll();
            } catch (Throwable t) {
                System.err.println("[WL-SYNC] initialization failed: " + t);
            }
        });
    }

    /** IContentService.requestSync / sync: runs the named adapter (all of the account type's when account is null). */
    public static void request(Account account, String authority, Bundle extras) {
        RUNNER.execute(() -> {
            try {
                for (Adapter adapter : adapters()) {
                    if (authority != null && !authority.equals(adapter.authority)) continue;
                    for (Account a : accountsFor(adapter)) {
                        if (account != null && !account.equals(a)) continue;
                        if (intValue(a, adapter.authority) <= 0) continue;
                        runSync(adapter, a, extras == null ? new Bundle() : extras);
                    }
                }
            } catch (Throwable t) {
                System.err.println("[WL-SYNC] requested sync failed: " + t);
            }
        });
    }

    private static void initializeAll() throws InterruptedException {
        for (Adapter adapter : adapters()) {
            for (Account account : accountsFor(adapter)) {
                if (intValue(account, adapter.authority) < 0) {
                    Bundle init = new Bundle();
                    init.putBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE, true);
                    runSync(adapter, account, init);
                }
                if (intValue(account, adapter.authority) > 0 && ContentResolver.getMasterSyncAutomatically()
                        && ContentResolver.getSyncAutomatically(account, adapter.authority)) {
                    runSync(adapter, account, new Bundle());
                }
            }
        }
    }

    private static int intValue(Account account, String authority) {
        return ContentResolver.getIsSyncable(account, authority);
    }

    private static List<Account> accountsFor(Adapter adapter) {
        List<Account> out = new ArrayList<>();
        try {
            for (Account a : AccountManager.get(ActivityThread.currentApplication()).getAccountsByType(adapter.accountType)) {
                out.add(a);
            }
        } catch (RuntimeException e) {
            System.err.println("[WL-SYNC] accounts of " + adapter.accountType + ": " + e);
        }
        return out;
    }

    private static List<Adapter> adapters() {
        List<Adapter> out = new ArrayList<>();
        Application app = ActivityThread.currentApplication();
        PackageManager pm = app.getPackageManager();
        Intent probe = new Intent("android.content.SyncAdapter").setPackage(app.getPackageName());
        for (ResolveInfo r : pm.queryIntentServices(probe, PackageManager.GET_META_DATA)) {
            if (r.serviceInfo == null || !app.getPackageName().equals(r.serviceInfo.packageName)) continue;
            try (XmlResourceParser xml = r.serviceInfo.loadXmlMetaData(pm, "android.content.SyncAdapter")) {
                if (xml == null) continue;
                Resources res = pm.getResourcesForApplication(r.serviceInfo.applicationInfo);
                int type;
                while ((type = xml.next()) != XmlResourceParser.END_DOCUMENT) {
                    if (type != XmlResourceParser.START_TAG || !"sync-adapter".equals(xml.getName())) continue;
                    String authority = attribute(xml, res, "contentAuthority");
                    String accountType = attribute(xml, res, "accountType");
                    if (authority != null && accountType != null) {
                        out.add(new Adapter(new ComponentName(r.serviceInfo.packageName, r.serviceInfo.name),
                                authority, accountType));
                    }
                    break;
                }
            } catch (Exception e) {
                System.err.println("[WL-SYNC] sync adapter " + r.serviceInfo.name + ": " + e);
            }
        }
        if (!out.isEmpty()) System.err.println("[WL-SYNC] " + out.size() + " sync adapter(s)");
        return out;
    }

    private static String attribute(XmlResourceParser xml, Resources res, String name) {
        int id = xml.getAttributeResourceValue(ANDROID_NS, name, 0);
        if (id != 0) {
            try {
                return res.getString(id);
            } catch (Resources.NotFoundException e) {
                return null;
            }
        }
        return xml.getAttributeValue(ANDROID_NS, name);
    }

    /** Binds the adapter, runs one sync and waits (up to 5 minutes) for it to finish. Runs on the sync thread. */
    private static void runSync(Adapter adapter, Account account, Bundle extras) throws InterruptedException {
        System.err.println("[WL-SYNC] run " + adapter.authority + " for a " + account.type + " account"
                + (extras.getBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE, false) ? " (initialize)" : ""));
        String key = adapter.authority + "/" + account.type;
        if (!sRunning.add(key)) return;
        Application app = ActivityThread.currentApplication();
        final java.util.concurrent.CountDownLatch done = new java.util.concurrent.CountDownLatch(1);
        final boolean init = extras.getBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE, false);
        ISyncContext context = new ISyncContext.Stub() {
            @Override
            public void sendHeartbeat() {}

            @Override
            public void onFinished(SyncResult result) {
                System.err.println("[WL-SYNC] " + (init ? "initialized " : "synced ") + adapter.authority + " ("
                        + account.type + "): " + (result == null ? "done" : result.toDebugString()));
                done.countDown();
            }
        };
        ServiceConnection connection = new ServiceConnection() {
            @Override
            public void onServiceConnected(ComponentName name, IBinder binder) {
                System.err.println("[WL-SYNC] connected " + adapter.authority + " adapter: " + binder);
                RUNNER_CALLS.execute(() -> {
                    try {
                        AbstractThreadedSyncAdapter local = localAdapter(binder);
                        if (local != null) {
                            // ISyncAdapterImpl.startSync returns at once unless the caller is the system (uid 1000);
                            // this does what it does for the system: initialize, or run onPerformSync on its own thread.
                            perform(local, adapter.authority, account, extras, context);
                            return;
                        }
                        ISyncAdapter.Stub.asInterface(binder).startSync(context, adapter.authority, account, extras);
                        System.err.println("[WL-SYNC] started " + (init ? "initialization of " : "sync of ") + adapter.authority);
                    } catch (Exception e) {
                        System.err.println("[WL-SYNC] startSync " + adapter.authority + ": " + e);
                        done.countDown();
                    }
                });
            }

            @Override
            public void onServiceDisconnected(ComponentName name) {
                done.countDown();
            }
        };
        try {
            if (!app.bindService(new Intent("android.content.SyncAdapter").setComponent(adapter.component), connection,
                    android.content.Context.BIND_AUTO_CREATE)) {
                System.err.println("[WL-SYNC] could not bind " + adapter.component.getClassName());
                return;
            }
            if (!done.await(5, java.util.concurrent.TimeUnit.MINUTES)) {
                System.err.println("[WL-SYNC] " + adapter.authority + " still running after 5 minutes");
            }
            try {
                app.unbindService(connection);
            } catch (RuntimeException ignored) {
            }
        } finally {
            sRunning.remove(key);
        }
    }

    private static AbstractThreadedSyncAdapter localAdapter(IBinder binder) {
        if (binder == null || !binder.getClass().getName().equals("android.content.AbstractThreadedSyncAdapter$ISyncAdapterImpl")) {
            return null;
        }
        try {
            java.lang.reflect.Field outer = binder.getClass().getDeclaredField("this$0");
            outer.setAccessible(true);
            return (AbstractThreadedSyncAdapter) outer.get(binder);
        } catch (ReflectiveOperationException | RuntimeException e) {
            System.err.println("[WL-SYNC] sync adapter object: " + e);
            return null;
        }
    }

    private static void perform(AbstractThreadedSyncAdapter adapter, String authority, Account account, Bundle extras,
            ISyncContext context) throws Exception {
        SyncResult result = new SyncResult();
        boolean autoInitialize = true;
        try {
            java.lang.reflect.Field f = AbstractThreadedSyncAdapter.class.getDeclaredField("mAutoInitialize");
            f.setAccessible(true);
            autoInitialize = f.getBoolean(adapter);
        } catch (ReflectiveOperationException e) {
            System.err.println("[WL-SYNC] mAutoInitialize: " + e);
        }
        try {
            if (autoInitialize && extras.getBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE, false)) {
                if (ContentResolver.getIsSyncable(account, authority) < 0) ContentResolver.setIsSyncable(account, authority, 1);
                return;
            }
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
            android.content.ContentProviderClient provider = ActivityThread.currentApplication().getContentResolver()
                    .acquireContentProviderClient(authority);
            if (provider == null) {
                result.databaseError = true;
                return;
            }
            try {
                adapter.onPerformSync(account, extras, authority, provider, result);
            } finally {
                provider.close();
            }
        } catch (SecurityException e) {
            System.err.println("[WL-SYNC] " + authority + ": " + e);
            result.databaseError = true;
        } finally {
            context.onFinished(result);
        }
    }

    private static final ExecutorService RUNNER_CALLS = Executors.newCachedThreadPool(r -> {
        Thread t = new Thread(r, "westlake-sync-call");
        t.setDaemon(true);
        return t;
    });
}
