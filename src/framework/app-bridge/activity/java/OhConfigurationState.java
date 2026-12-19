/*
 * OhConfigurationState.java
 *
 * The full OH system configuration of this process
 * (doc/design/core-service/Runtime_Configuration_Change_design.html 4.3).
 *
 * OH pushes configuration changes as a DIFF: IAppScheduler::
 * ScheduleConfigurationUpdated carries only the changed keys, and OH's own
 * client (OHOSApplication::OnConfigurationUpdated) keeps the full state and
 * merges each diff into it (Configuration::CompareDifferent + Merge).  This
 * class plays that role for the adapter: initialised from the launch
 * configuration, merged with every runtime diff, and read by
 * AppSchedulerBridge.buildConfiguration (the single OH -> Android converter
 * shared by launch and runtime).
 *
 * Wire format (app_scheduler_adapter.cpp MakeOhConfigKvArray): flat
 * {k0,v0,k1,v1,...}; an empty value means "not in this diff".
 */
package adapter.activity;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class OhConfigurationState {

    private static final Map<String, String> sValues = new LinkedHashMap<>();
    private static boolean sInitialized;

    private OhConfigurationState() {
    }

    /** Launch configuration (bind): every key the launch path delivered. */
    public static synchronized void init(String[] kv) {
        sValues.clear();
        sInitialized = true;
        if (kv == null) return;
        for (int i = 0; i + 1 < kv.length; i += 2) {
            if (kv[i] != null) sValues.put(kv[i], kv[i + 1] != null ? kv[i + 1] : "");
        }
    }

    /**
     * Merge a runtime diff; returns the keys whose value changed (the role of
     * Configuration::CompareDifferent).  Empty values are "not in the diff".
     */
    public static synchronized List<String> merge(String[] kv) {
        List<String> changed = new ArrayList<>();
        if (kv == null) return changed;
        for (int i = 0; i + 1 < kv.length; i += 2) {
            String k = kv[i];
            String v = kv[i + 1];
            if (k == null || v == null || v.isEmpty()) continue;
            String old = sValues.put(k, v);
            if (!v.equals(old)) changed.add(k);
        }
        return changed;
    }

    /** Has the launch configuration been received? */
    public static synchronized boolean initialized() {
        return sInitialized;
    }

    /** Raw value of one key; null when OH did not deliver it (an empty value counts as absent). */
    public static synchronized String get(String key) {
        String v = sValues.get(key);
        return v == null || v.isEmpty() ? null : v;
    }

    /** Full configuration in the same flat format, for buildConfiguration. */
    public static synchronized String[] snapshot() {
        String[] out = new String[sValues.size() * 2];
        int i = 0;
        for (Map.Entry<String, String> e : sValues.entrySet()) {
            out[i++] = e.getKey();
            out[i++] = e.getValue();
        }
        return out;
    }
}
