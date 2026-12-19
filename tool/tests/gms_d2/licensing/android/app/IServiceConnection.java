package android.app;
import android.content.ComponentName;
import android.os.Binder;
import android.os.IBinder;
import android.os.RemoteException;
public interface IServiceConnection {
    IBinder asBinder();
    void connected(ComponentName name, IBinder binder, IBinderSession session, boolean dead) throws RemoteException;
    abstract class Stub extends Binder implements IServiceConnection {
        public IBinder asBinder() { return this; }
    }
}
