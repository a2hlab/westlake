package adapter.activity;

import android.os.Binder;
import android.os.DeadObjectException;
import android.os.Parcel;
import android.os.RemoteException;

import java.io.IOException;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Objects;

/** Binder API facade for an object in an authenticated D2 session. */
final class D2BinderProxy extends Binder {
    final D2BinderSession session;
    final long id;
    private final Map<DeathRecipient, Runnable> deaths = new IdentityHashMap<>();

    D2BinderProxy(D2BinderSession session, long id) {
        this.session = session;
        this.id = id;
    }

    @Override
    public String getInterfaceDescriptor() {
        if (!isBinderAlive()) return null;
        Parcel request = Parcel.obtain();
        Parcel response = Parcel.obtain();
        try {
            return session.call(id, INTERFACE_TRANSACTION, request, response, 0)
                    ? response.readString() : null;
        } catch (IOException invalid) {
            return null;
        } finally {
            response.recycle();
            request.recycle();
        }
    }

    @Override
    public boolean pingBinder() {
        return isBinderAlive();
    }

    @Override
    public boolean isBinderAlive() {
        return session.isAlive();
    }

    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        try {
            return session.call(id, code, data, reply, flags);
        } catch (IOException e) {
            DeadObjectException dead = new DeadObjectException(e.getMessage());
            dead.initCause(e);
            throw dead;
        } finally {
            java.lang.ref.Reference.reachabilityFence(this);
        }
    }

    @Override
    public synchronized void linkToDeath(DeathRecipient recipient, int flags) {
        Objects.requireNonNull(recipient);
        if (deaths.containsKey(recipient)) return;
        Runnable notify = () -> {
            synchronized (this) {
                deaths.remove(recipient);
            }
            recipient.binderDied(this);
        };
        try {
            session.link(notify);
            deaths.put(recipient, notify);
        } catch (IOException ignored) {
            // Binder's local override narrows IBinder's declared RemoteException.
            D2BinderProxy.<RuntimeException>throwUnchecked(new DeadObjectException());
        }
    }

    @SuppressWarnings("unchecked")
    private static <T extends Throwable> void throwUnchecked(Throwable error) throws T {
        throw (T) error;
    }

    @Override
    public synchronized boolean unlinkToDeath(DeathRecipient recipient, int flags) {
        Runnable callback = deaths.remove(recipient);
        return callback != null && session.unlink(callback);
    }
}
