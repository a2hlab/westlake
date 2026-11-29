package adapter.core;

import android.accounts.Account;
import android.app.ActivityThread;
import android.app.Application;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.util.Properties;

/**
 * The sync settings of an app's accounts (IContentService's syncable, automatic-sync and master-sync calls), kept in
 * the app's data folder. Android's SyncManager keeps them for every app; Westlake answered every one with false/0 and
 * dropped the app's own settings, so an app that asks whether its account syncs (Gmail's account list) saw "not
 * syncable" for an account it had just set syncable. Defaults are Android's (SyncStorageEngine): syncable unknown (-1),
 * automatic sync off, master sync on. No sync runs here; requestSync and the like keep their empty answers.
 */
public final class LocalSyncSettings {
    private static final Object LOCK = new Object();
    private static Properties sValues;
    private static File sFile;

    private LocalSyncSettings() {}

    /** Answers a sync-settings call of IContentService; returns NOT_HANDLED for any other method. */
    public static final Object NOT_HANDLED = new Object();

    public static Object answer(String name, Object[] a) {
        if (name.contains("Sync") && sLogged.add(name)) System.err.println("[WL-SYNC] " + name);
        LocalSyncManager.start();
        switch (name) {
            case "requestSync":
                LocalSyncManager.request((Account) a[0], (String) a[1], (android.os.Bundle) a[2]);
                return null;
            case "sync":
            case "syncAsUser": {
                android.content.SyncRequest request = (android.content.SyncRequest) a[0];
                if (request != null && !request.isPeriodic()) {
                    LocalSyncManager.request(request.getAccount(), request.getProvider(), request.getBundle());
                }
                return null;
            }
            case "getIsSyncable":
            case "getIsSyncableAsUser":
                return Integer.valueOf(intValue(key("s", a), -1));
            case "setIsSyncable":
            case "setIsSyncableAsUser":
                put(key("s", a), String.valueOf(((Integer) a[2]).intValue() > 0 ? 1 : ((Integer) a[2]).intValue()));
                return null;
            case "getSyncAutomatically":
            case "getSyncAutomaticallyAsUser":
                return Boolean.valueOf(intValue(key("a", a), 0) == 1);
            case "setSyncAutomatically":
            case "setSyncAutomaticallyAsUser":
                put(key("a", a), ((Boolean) a[2]).booleanValue() ? "1" : "0");
                if (((Boolean) a[2]).booleanValue() && intValue(key("s", a), -1) < 0) put(key("s", a), "1");
                return null;
            case "getMasterSyncAutomatically":
            case "getMasterSyncAutomaticallyAsUser":
                return Boolean.valueOf(intValue("master", 1) == 1);
            case "setMasterSyncAutomatically":
            case "setMasterSyncAutomaticallyAsUser":
                put("master", ((Boolean) a[0]).booleanValue() ? "1" : "0");
                return null;
            default:
                return NOT_HANDLED;
        }
    }

    private static String key(String kind, Object[] a) {
        Account account = (Account) a[0];
        String who = account == null ? "*" : account.type + "/" + account.name;
        return kind + "|" + who + "|" + a[1];
    }

    private static int intValue(String key, int fallback) {
        synchronized (LOCK) {
            String v = values().getProperty(key);
            if (v == null) return fallback;
            try {
                return Integer.parseInt(v);
            } catch (NumberFormatException e) {
                return fallback;
            }
        }
    }

    private static void put(String key, String value) {
        synchronized (LOCK) {
            values().setProperty(key, value);
            File f = file();
            if (f == null) return;
            try (FileOutputStream out = new FileOutputStream(f)) {
                sValues.store(out, null);
            } catch (Exception e) {
                System.err.println("[WL-SYNC] could not save sync settings: " + e);
            }
        }
    }

    private static Properties values() {
        File f = file();
        if (sValues == null || (f != null && f.lastModified() != sLoaded)) {
            Properties p = new Properties();
            if (f != null && f.isFile()) {
                try (FileInputStream in = new FileInputStream(f)) {
                    p.load(in);
                    sLoaded = f.lastModified();
                } catch (Exception e) {
                    System.err.println("[WL-SYNC] could not read sync settings: " + e);
                }
            }
            if (sValues == null || f != null) sValues = p;
        }
        return sValues;
    }

    private static long sLoaded = -1;
    private static final java.util.Set<String> sLogged = java.util.Collections.synchronizedSet(new java.util.HashSet<>());

    private static File file() {
        if (sFile != null) return sFile;
        Application app = ActivityThread.currentApplication();
        if (app == null) return null;
        sFile = new File(app.getDataDir(), "westlake-sync-settings.properties");
        return sFile;
    }
}
