package adapter.core;
import adapter.activity.*;import adapter.packagemanager.*;
public class GmsM403Runtime {
 public static void markProvidersUsed(){}
 public static Session session(){return new Session();}
 public static D2HandleTransport<android.os.IBinder> transport(){
  HostFacts.beforeProviderRegister();return D2AndroidHandleTransport.get();
 }
 public static class Session {
  public final GmsProviderDirectory.Identity identity=new GmsProviderDirectory.Identity();
  public final String process=adapter.activity.HostFacts.process;
  public void requireCurrent(){}
 }
}
