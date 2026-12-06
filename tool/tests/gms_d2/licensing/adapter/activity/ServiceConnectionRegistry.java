package adapter.activity;

import android.app.IServiceConnection;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

final class ServiceConnectionRegistry {
    private static final ServiceConnectionRegistry INSTANCE = new ServiceConnectionRegistry();
    private final Map<IServiceConnection, Integer> connections = new ConcurrentHashMap<>();
    private final AtomicInteger nextId = new AtomicInteger();
    static ServiceConnectionRegistry getInstance() { return INSTANCE; }
    int register(IServiceConnection connection) {
        int id = nextId.incrementAndGet();
        connections.put(connection, id);
        return id;
    }
    List<Integer> unregisterConnections(IServiceConnection connection) {
        Integer id = connections.remove(connection);
        return id == null ? List.of() : List.of(id);
    }
    int active() { return connections.size(); }
}
