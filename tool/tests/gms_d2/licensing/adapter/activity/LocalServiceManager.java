package adapter.activity;

import android.app.IServiceConnection;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.Parcel;
import android.os.RemoteException;
import java.util.concurrent.LinkedBlockingQueue;

final class LocalServiceManager {
    private static final LocalServiceManager INSTANCE = new LocalServiceManager();
    final LinkedBlockingQueue<String> actions = new LinkedBlockingQueue<>();
    final LinkedBlockingQueue<Integer> released = new LinkedBlockingQueue<>();
    static LocalServiceManager getInstance() { return INSTANCE; }

    int bindLocalService(Intent intent, IServiceConnection connection, ComponentName name,
            ServiceInfo info) {
        if (!name.equals(intent.getComponent())) throw new AssertionError("wrong service component");
        actions.add(java.util.Objects.toString(intent.getAction(), ""));
        int id = ServiceConnectionRegistry.getInstance().register(connection);
        try {
            connection.connected(name, new Binder() {
                @Override
                protected boolean onTransact(int code, Parcel request, Parcel response, int flags)
                        throws RemoteException {
                    if (code != 17) return false;
                    var listener = request.readStrongBinder();
                    var callback = Parcel.obtain();
                    var answer = Parcel.obtain();
                    callback.writeInt(request.readInt());
                    if (!listener.transact(19, callback, answer, 0)) return false;
                    response.writeInt(answer.readInt());
                    // Exercise RETURNED as well as EXPORTED when crossing object tables.
                    response.writeStrongBinder(listener);
                    return true;
                }
            }, null, false);
        } catch (RemoteException e) {
            throw new AssertionError(e);
        }
        return id;
    }

    void unbindLocalService(int id) { released.add(id); }
}
