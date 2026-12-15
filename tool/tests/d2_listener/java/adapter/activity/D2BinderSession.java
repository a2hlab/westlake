package adapter.activity;
/** The local-bind retirement control never executes publication or real Binder transactions. */
final class D2BinderSession implements D2Channel.Dispatcher {
    D2BinderSession(android.os.IBinder binder,Runnable cleanup,D2SocketTransport.Caller caller,String target){throw new AssertionError("CONTRACT local-bind publication unexpectedly executed");}
    public void transact(D2Channel channel,D2ServiceRouter.Peer caller,D2Frame request){throw new AssertionError("CONTRACT no Binder execution in retirement control");}
}
