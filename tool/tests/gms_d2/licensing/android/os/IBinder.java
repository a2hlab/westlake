package android.os;
public interface IBinder {
    int FLAG_ONEWAY = 1, INTERFACE_TRANSACTION = 1598968902;
    interface DeathRecipient { void binderDied(); default void binderDied(IBinder who) { binderDied(); } }
    boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException;
    void linkToDeath(DeathRecipient recipient, int flags) throws RemoteException;
    boolean unlinkToDeath(DeathRecipient recipient, int flags);
    String getInterfaceDescriptor();
    boolean pingBinder();
    boolean isBinderAlive();
}
