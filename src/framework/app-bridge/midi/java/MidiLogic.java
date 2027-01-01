/*
 * MidiLogic.java
 *
 * Pure JVM-testable logic for Context.MIDI_SERVICE ("midi").
 * Honest 0-MIDI-device hardware baseline with bounded LRU listener tracking
 * and fail-closed device-server publication guard.
 */
package adapter.midi;

import java.util.LinkedHashMap;
import java.util.Map;

public final class MidiLogic<T> {
    public static final int MAX_LISTENERS = 32;

    private final LinkedHashMap<Object, T> mListeners =
            new LinkedHashMap<Object, T>(8, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<Object, T> eldest) {
                    return size() > MAX_LISTENERS;
                }
            };

    public static boolean hasMidiHardware() {
        return false;
    }

    public static boolean canPublishDeviceServer() {
        return false;
    }

    public synchronized void registerListener(Object key, T listener) {
        if (key == null || listener == null) {
            return;
        }
        mListeners.put(key, listener);
    }

    public synchronized void unregisterListener(Object key) {
        if (key == null) {
            return;
        }
        mListeners.remove(key);
    }

    public synchronized int listenerCount() {
        return mListeners.size();
    }

    public synchronized void clearAllForTest() {
        mListeners.clear();
    }
}
