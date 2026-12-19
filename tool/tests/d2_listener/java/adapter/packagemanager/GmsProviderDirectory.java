package adapter.packagemanager;import adapter.activity.HostFacts;public class GmsProviderDirectory {
 public enum Status {RESOLVED,CATALOGUE_UNKNOWN}
 public static class Identity extends BmsInstallationIdentity {}
 public static class Resolved {public final Identity identity=new Identity();public final android.content.pm.ProviderInfo info=HostFacts.holder().info;public void requireEnabledCurrent(){}}
 public static class Lookup {public final Status status=Status.RESOLVED;public final Resolved resolved=new Resolved();}
 public static Resolved resolve(String a){return lookup(a).resolved;}
 public static Resolved requireResolved(String a){return resolve(a);}
 public static Lookup lookup(String a){return new Lookup();}
}
