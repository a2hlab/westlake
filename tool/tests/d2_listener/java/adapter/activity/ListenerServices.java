package adapter.activity;
import java.io.IOException;
import java.util.function.Consumer;
import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2ServiceRouter.*;
/** BMS/service publication boundary; wire parsing, credentials, admission and ACK are real. */
final class ListenerServices implements D2SocketTransport.EarlyServices {
    static Target target(){return new Target(new App(HostFacts.pkg,HostFacts.ownUid),HostFacts.pkg+"/.Service",HostFacts.process,true,null);}
    public D2SocketTransport.Caller authenticate(D2UnixSocket socket,Peer peer,String name)throws IOException{
        if(peer.uid!=HostFacts.ownUid||!HostFacts.pkg.equals(name))throw new IOException("fixture BMS identity mismatch");
        return ()->new App(HostFacts.pkg,HostFacts.ownUid);
    }
    public Target endpoint(Kind kind,String component){return kind==Kind.SERVICE&&target().component.equals(component)?target():null;}
    public D2Channel.Dispatcher bind(Kind k,Target t,D2SocketTransport.Caller c,Peer p,String a,long d,Consumer<Runnable> r){throw new AssertionError("CONTRACT expected SERVICE publication");}
    public D2SocketTransport.Publication beginServiceBind(Target t,D2SocketTransport.Caller c,String a,long d,Consumer<Runnable> r,D2UnixSocket s){return deadline->(channel,peer,request)->{};}
    public void validatePublication(){}
}
