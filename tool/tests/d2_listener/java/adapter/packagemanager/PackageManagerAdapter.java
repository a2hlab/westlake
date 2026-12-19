package adapter.packagemanager;import java.util.*;import adapter.activity.HostFacts;public class PackageManagerAdapter {
 public record D2Installation(String bundle,int uid,int user,int token,String codePath,String fingerprint,long installTime,long updateTime,long version,List<String> uidMembers){}
 public static boolean gmsInstallationEnabled(String p){return true;}
 public static D2Installation d2Installation(int uid,String p){HostFacts.bmsReads++;HostFacts.beforeRead();return new D2Installation(p,uid,0,99,HostFacts.apk,"abc",1,1,HostFacts.drift&&HostFacts.bmsReads>1?2:1,HostFacts.members);}
}
