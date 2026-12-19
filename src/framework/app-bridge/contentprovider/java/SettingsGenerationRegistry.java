/*
 * SettingsGenerationRegistry.java
 *
 * The provider half of Settings' read cache, played in-process.
 *
 * Settings.NameValueCache only stores a value when the provider's reply to
 * call(GET_*) carries a generation tracker: an ashmem MemoryIntArray shared
 * by every reader, the slot index of this setting name in it, and the slot's
 * current generation.  The provider bumps the slot on every write of that
 * setting (SettingsProvider GenerationRegistry.incrementGeneration); a reader
 * whose stored generation differs drops its cached value and asks again.
 *
 * ContentProviderBridge answers Settings from OH settingsdata and used to
 * reply with the value only, so NameValueCache never cached and every
 * Settings.*.get* was one DataShare IPC.  This registry hands out the three
 * tracker fields per Android table (global / system / secure) and takes the
 * bumps from ContentProviderBridge: its own PUT_* writes and the OH
 * settingsdata key observers (content_provider_datashare_design_v2 ch.10).
 *
 * One backing store per table, MemoryIntArray.getMaxSize() slots; a table
 * whose slots are exhausted stops handing out trackers, which is exactly
 * what AOSP does (the reader then falls back to a call per read).
 */
package adapter.contentprovider;

import adapter.core.AdapterLog;
import android.os.Bundle;
import android.os.Parcel;
import android.provider.Settings;
import android.util.ArrayMap;
import android.util.MemoryIntArray;

import java.io.IOException;

final class SettingsGenerationRegistry {

    private static final String TAG = "OH_SettingsGen";

    private final String mTable;
    private final MemoryIntArray mStore;
    private final ArrayMap<String, Integer> mIndexByName = new ArrayMap<>();

    /** @throws IOException when the ashmem backing store cannot be created. */
    SettingsGenerationRegistry(String table) throws IOException {
        mTable = table;
        mStore = new MemoryIntArray(MemoryIntArray.getMaxSize());
        AdapterLog.i(TAG, "backing store for " + table + ": " + mStore.size() + " slots");
    }

    /**
     * Attach the tracker fields for {@code name} to a GET_* reply, allocating a
     * slot on first sight.  Returns false (reply left untouched) when the store
     * is full or unreadable — the reader then behaves as before: no caching.
     */
    synchronized boolean addGenerationData(Bundle reply, String name) {
        try {
            Integer index = mIndexByName.get(name);
            if (index == null) {
                if (mIndexByName.size() >= mStore.size()) {
                    AdapterLog.w(TAG, mTable + ": no free slot for " + name
                            + " (" + mStore.size() + " in use); not tracked");
                    return false;
                }
                index = mIndexByName.size();
                mIndexByName.put(name, index);
            }
            // A remote reader receives the array through Parcel: a dup'd fd and
            // its own non-owner mapping, which its GenerationTracker.destroy()
            // closes on every generation change.  This bridge is in-process, so
            // the reply is never parceled -- hand out the same kind of view
            // explicitly, or the first destroy() would close the owner store
            // under every other tracker of this table.
            Parcel parcel = Parcel.obtain();
            MemoryIntArray view;
            try {
                mStore.writeToParcel(parcel, 0);
                parcel.setDataPosition(0);
                view = MemoryIntArray.CREATOR.createFromParcel(parcel);
            } finally {
                parcel.recycle();
            }
            reply.putParcelable(Settings.CALL_METHOD_TRACK_GENERATION_KEY, view);
            reply.putInt(Settings.CALL_METHOD_GENERATION_INDEX_KEY, index);
            reply.putInt(Settings.CALL_METHOD_GENERATION_KEY, mStore.get(index));
            return true;
        } catch (IOException | RuntimeException e) {
            AdapterLog.w(TAG, mTable + ": backing store unreadable for " + name + ": " + e);
            return false;
        }
    }

    /** True once {@code name} has a slot, i.e. some reader may be caching it. */
    synchronized boolean isTracked(String name) {
        return mIndexByName.containsKey(name);
    }

    /**
     * The write-side duty: bump the slot so every reader's next get() sees a
     * changed generation.  A name never handed out has no reader to invalidate.
     */
    synchronized void increment(String name, String why) {
        Integer index = mIndexByName.get(name);
        if (index == null) return;
        try {
            int next = mStore.get(index) + 1;
            mStore.set(index, next);
            AdapterLog.i(TAG, mTable + "/" + name + " generation -> " + next + " (" + why + ")");
        } catch (IOException e) {
            AdapterLog.w(TAG, mTable + ": cannot bump " + name + ": " + e);
        }
    }

    synchronized void close() {
        try {
            mStore.close();
        } catch (IOException ignored) {
        }
        mIndexByName.clear();
    }
}
