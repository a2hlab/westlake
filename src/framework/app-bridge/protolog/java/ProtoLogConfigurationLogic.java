package adapter.protolog;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Pure Java bounded client-tracking logic for {@link ProtoLogConfigurationAdapter}.
 *
 * <p>Validates non-null client/args and tracks registered clients in a bounded LRU
 * map (max {@link #MAX_CLIENTS}) so repeated client registrations never leak memory.
 */
public final class ProtoLogConfigurationLogic {
    public static final int MAX_CLIENTS = 64;

    private final Map<Object, Boolean> mClients = Collections.synchronizedMap(
            new LinkedHashMap<Object, Boolean>(16, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<Object, Boolean> eldest) {
                    return size() > MAX_CLIENTS;
                }
            });

    public void registerClient(Object clientKey, boolean hasArgs) {
        if (clientKey == null) {
            throw new IllegalArgumentException("ProtoLog client must not be null");
        }
        if (!hasArgs) {
            throw new IllegalArgumentException("RegisterClientArgs must not be null");
        }
        mClients.put(clientKey, Boolean.TRUE);
    }

    public void registerGroups(Object clientKey, boolean hasArgs) {
        if (clientKey == null) {
            throw new IllegalArgumentException("ProtoLog client must not be null");
        }
        if (!hasArgs) {
            throw new IllegalArgumentException("RegisterGroupsArgs must not be null");
        }
        mClients.put(clientKey, Boolean.TRUE);
    }

    public boolean unregisterClient(Object clientKey) {
        if (clientKey == null) {
            return false;
        }
        return mClients.remove(clientKey) != null;
    }

    public int clientCount() {
        return mClients.size();
    }
}
