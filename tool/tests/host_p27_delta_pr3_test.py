#!/usr/bin/env python3
# host-suite: darwin-safe
"""Production permission/peer-view/trust entries and entry-specific compiled behavioral mutants.

The complete Registry/runtime and registered production provider EndpointFactory execute on
explicit BMS/transport boundaries. The real observer registration method executes with a
local storage/transport fixture. Verified SigningDetails is an injected Android boundary;
production androidPermission/signer/defines/signatureGrant methods are unchanged.
Large PM/DPM classes use unchanged complete methods; peer visibility uses the whole
GmsPackageQueries and GmsPackageVisibility classes. Parsing context is the complete
production helper called by GmsModernMetadata.read. This proves host decisions,
not Binder/OH IPC, signer persistence or app lifecycle/device success.
"""
from pathlib import Path
import hashlib,json,os,re,shutil,subprocess,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
ROOT=Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:ROOT=Path(sys.argv[sys.argv.index('--source-root')+1]).resolve()
P='src/framework/app-bridge/package-manager/java/'
A='src/framework/app-bridge/activity/java/'
C='src/framework/app-bridge/contentprovider/java/'
D='src/framework/app-bridge/devicepolicy/java/DevicePolicyManagerAdapter.java'
FILES=[P+'PermissionCheckerAdapter.java',A+'D2OperationPermission.java',P+'GmsPackageTrust.java',P+'BmsInstallationIdentity.java',P+'GmsPackageQueries.java',P+'GmsPackageVisibility.java',C+'GservicesProviderPolicy.java',C+'GmsProviderRuntime.java',C+'D2ProviderClient.java',A+'D2HandleTransport.java',A+'D2ServiceRouter.java',P+'GmsModernMetadata.java',P+'PackageManagerAdapter.java',A+'D2PeerIdentity.java',A+'ActivityManagerAdapter.java',C+'D2ObserverRuntime.java',C+'ContentProviderRegistry.java',C+'ProviderAcquireDecision.java',C+'ContentServiceAdapter.java','src/framework/app-bridge/core/java/AccountServiceCall.java',D]
MUTANTS=[
 ('M1_permchecker_null_attr_allow',P+'PermissionCheckerAdapter.java','if(!adapter.core.GmsM403Flags.content()||source==null','if(source==null)return PERMISSION_GRANTED;\n        if(!adapter.core.GmsM403Flags.content()||source==null'),
 ('M2_permchecker_signature_from_manifest',A+'D2PeerIdentity.java','if (definingPackage == null) return false;', 'if (licensing == null && requestingApk.requestedPermissions.contains(permission)) return true; if (definingPackage == null) return false;'),
 ('M3_dpm_nongms_device_owner_allow',D,'if (!deviceAdminFeatureDisabled() && !hasPermission(MANAGE_USERS) && !adapter.packagemanager.GmsPackageTrust.ownerQueryCaller())','if (false)'),
 ('M4_m403visible_broad_d2_scope_leak',P+'PackageManagerAdapter.java','boolean visible = view.visible(packageName); view.requireSnapshotCurrent(); return visible;','return GmsPackageQueries.visible(packageName, route);'),
 ('M5_m403visible_uid_mismatch_in_scope',A+'D2OperationPermission.java','scope.uid() != Binder.getCallingUid()','false'),
 ('M6_provider_unexported_triad_allow',P+'GmsPackageTrust.java','boolean allowed=exported&&','boolean allowed=true&&'),
 ('M7_provider_spoofed_triad_pkg',P+'GmsPackageTrust.java','pin.equals(','name.equals('),
 ('M8_gservices_api35_wrong_owner',C+'GservicesProviderPolicy.java','sdk>=35 ||','false ||'),
 ('M9_modern_meta_null_app_npe',P+'GmsModernMetadata.java','if(available==null){ActivityThread','if(false){ActivityThread'),
 ('M11_ams_legacy_permission_allow',A+'ActivityManagerAdapter.java','if (adapter.core.GmsM403Flags.content()) {\n            if (uid == android.os.Process.myUid()','if (false) {\n            if (uid == android.os.Process.myUid()'),
 ('M12_ams_blank_uri_grant',A+'ActivityManagerAdapter.java','if (adapter.core.GmsM403Flags.content()) return -1; // No authoritative URI-grant ledger.','if (false) return -1; // No authoritative URI-grant ledger.'),
 ('M13_observer_permission_allow',C+'GmsProviderRuntime.java','if(info.forceUriPermissions||permission!=null&&!permission.isEmpty()||info.pathPermissions!=null&&info.pathPermissions.length!=0)','if(false)'),
 ('M14_signer_first_snapshot',P+'GmsPackageTrust.java','||!pin.equals(first.fingerprint)',''),
 ('M15_signer_last_snapshot',P+'GmsPackageTrust.java','&&pin.equals(last.fingerprint)',''),
 ('M16_metadata_read_null_application',P+'GmsModernMetadata.java','final Context context=parsingContext();','if(ActivityThread.currentApplication()==null)throw new IllegalStateException("early null app");final Context context=parsingContext();'),
 ('M17_account_oneshot_shadowed',A+'ActivityManagerAdapter.java','if (permission == null) return -1; // PERMISSION_DENIED','if (permission == null) return -1; // PERMISSION_DENIED\n        if(adapter.core.GmsM403Flags.content()&&adapter.core.AccountServiceCall.ACCOUNT_MANAGER.equals(permission))return -1;'),
 ('M10_default_off_m403_drift',P+'PackageManagerAdapter.java','if (!route.visibility()) return true;','if (false) return true;'),
]
MUTANTS += [
 ('R2_owner_reresolve',C+'ContentProviderRegistry.java','if (owner != null) return GmsProviderRuntime.acquire(authority, stable, owner);','if(owner!=null){android.app.ContentProviderHolder h=GmsProviderRuntime.acquire(authority,stable,owner);if(h!=null)return h;if(adapter.packagemanager.GmsProviderDirectory.resolve(authority)!=null)return null;}'),
 ('R2_datasource',P+'PermissionCheckerAdapter.java','||datasource||source.next','||source.next'),
 ('R2_observer_uri',C+'D2ObserverRuntime.java','if(owner.info.forceUriPermissions)GmsProviderRuntime.requireObserverAccess(owner.info,write);',''),
 ('R2_observer_entry',C+'ContentServiceAdapter.java','D2ObserverRuntime.requireUri(uri);D2ObserverRuntime.prepare();','D2ObserverRuntime.prepare();'),
 ('R2_server_permissions',C+'GmsProviderRuntime.java','if(peer.uid!=session.identity.uid){requireObserverAccess(resolved.info,false);requireObserverAccess(resolved.info,true);}',''),
 ('R2_server_trust',C+'GmsProviderRuntime.java','if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(\n                        requester,resolved.identity,resolved.info.exported))','if(false)'),
 ('R2_server_handle',C+'GmsProviderRuntime.java','if(peer.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(requester,resolved.identity,resolved.info.exported))','if(false)'),
 ('R2_user_main',A+'ActivityManagerAdapter.java','acquireProvider(name,stable,userId)','acquireProvider(name,stable)'),
 ('R2_user_external',A+'ActivityManagerAdapter.java','acquireExternalProvider(name, userId, token, authorized)','acquireExternalProvider(name, 0, token, authorized)'),
 ('R2_signature_capability',A+'D2PeerIdentity.java','SigningDetails.CertCapabilities.PERMISSION','99'),
 ('R2_signature_direction',A+'D2PeerIdentity.java','definer.hasCommonSignerWithCapability(\n                requester,','requester.hasCommonSignerWithCapability(\n                definer,'),
]
MUTANT_SELECTORS={'R2_owner_reresolve':'owner-race','M13_observer_permission_allow':'server',**{n:selector for n,selector in [('R2_datasource','datasource'),('R2_observer_uri','observer'),('R2_observer_entry','observer'),('R2_server_permissions','server'),('R2_server_trust','server'),('R2_server_handle','server'),('R2_user_main','user'),('R2_user_external','user')]}}
def method(text,signature):
 start=text.index(signature)
 # Preserve offsets while ignoring braces/quotes inside Java comments and strings.
 token=re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
 clean=token.sub(lambda m:' '*len(m.group()),text)
 brace=clean.index('{',start);depth=0
 for i in range(brace,len(clean)):
  if clean[i]=='{':depth+=1
  elif clean[i]=='}':
   depth-=1
   if depth==0:return text[start:i+1]
 raise ValueError('unclosed production method '+signature)
STUBS={
'adapter.webview.PreinstalledApkInfoBuilder':'public class PreinstalledApkInfoBuilder {public static String apkPathFor(String n){return null;}}',
 'android.permission.PermissionManager': "public final class PermissionManager { public static void setD2ThreadPermissionCheck(java.util.function.ToIntFunction<String> check) {} }",
'adapter.activity.D2Channel': "final class D2Channel { static final class Receipt { boolean isCurrent(D2Channel c) { return false; } boolean matchesTarget() { return false; } Object target() { throw new AssertionError(); } void retire() {} } Receipt claimInbound(Object session, D2ServiceRouter.Peer peer, Object request, Object target) { throw new AssertionError(); } <T> T checkAuthority(java.util.concurrent.Callable<T> check) throws java.io.IOException { try { return check.call(); } catch (Exception unavailable) { throw new java.io.IOException(unavailable); } } void close() {} }",
'android.os.Binder':'''public class Binder implements IBinder {public static int uid=20010054,pid=9;public static int getCallingUid(){return uid;}public static int getCallingPid(){return pid;}}''',
'android.os.RemoteException':'public class RemoteException extends Exception {}',
'android.net.Uri':'public class Uri {private final String a;public Uri(String s){a=s;}public String getAuthority(){return a;}}',
'android.app.IApplicationThread':'public interface IApplicationThread {}',
'adapter.packagemanager.PermissionMapper':'public class PermissionMapper {public static boolean isPseudo(String s){return false;}public static String[] mapToOHAll(String s){return "network".equals(s)||"android.permission.ACCESS_CONTENT_PROVIDERS_EXTERNALLY".equals(s)?new String[]{"oh.network"}:null;}}',
'adapter.appops.AppOpsManagerAdapter':'public class AppOpsManagerAdapter {public static int state=0;public static int verifyOhPermission(int u,String p,String o){return state;}}',
'android.os.IBinder':'public interface IBinder {}',
'android.content.IContentProvider':'public interface IContentProvider {android.os.IBinder asBinder();}',
'android.content.ContentProviderNative':'public class ContentProviderNative {public static IContentProvider asInterface(android.os.IBinder b){return ()->b;}}',
'android.content.pm.SigningDetails':'public class SigningDetails {public boolean hasSignatures(){return true;}}',
'android.content.pm.ApplicationInfo':'public class ApplicationInfo {public int uid;}',
'android.content.pm.ProviderInfo':'public class ProviderInfo {public String name,packageName,processName;public boolean exported,forceUriPermissions;public String readPermission,writePermission;public Object[] pathPermissions;public ApplicationInfo applicationInfo=new ApplicationInfo();}',
'android.app.ContentProviderHolder':'public class ContentProviderHolder {public android.content.pm.ProviderInfo info;public android.content.IContentProvider provider;public android.os.IBinder connection;public boolean noReleaseNeeded;public ContentProviderHolder(android.content.pm.ProviderInfo i){info=i;}}',
'android.os.Process':'''public class Process {public static final int INVALID_UID=-1;public static int myUid(){return 20010053;}public static int myPid(){return 13;}}''',
'android.os.UserHandle':'''public class UserHandle {public static int USER_NULL=-10000;public static int getUserId(int uid){return uid/100000;}public static int getCallingUserId(){return getUserId(android.os.Binder.uid);}}''',
'android.content.AttributionSourceState':'''public class AttributionSourceState {public int uid=20010054,pid=9;public String packageName="com.android.vending";public AttributionSourceState[] next;}''',
'android.content.Context':'public class Context {public static class Resources {public Object getConfiguration(){return "config";}public Object getDisplayMetrics(){return null;}}public static class PM {public boolean hasSystemFeature(String s){return false;}}public Resources getResources(){return new Resources();}public PM getPackageManager(){return new PM();}public <T>T getSystemService(Class<T> c){try{return c.getConstructor().newInstance();}catch(Exception e){throw new AssertionError(e);}}}',
'android.app.AppOpsManager':'public class AppOpsManager {public static final int OP_NONE=-1;public static int permissionToOpCode(String p){return "camera".equals(p)?26:-1;}}',
'android.app.ActivityThread':'''public class ActivityThread {public static android.content.Context app,system=new android.content.Context();public static ActivityThread thread=new ActivityThread();public static android.content.Context currentApplication(){return app;}public static ActivityThread currentActivityThread(){return thread;}public android.content.Context getSystemContext(){return system;}public static PM getPackageManager(){return new PM();}public static class PM {public String[] getPackagesForUid(int u){return null;}}public static String currentPackageName(){return "com.google.android.gms";}}''',
'android.permission.IPermissionChecker':'''public interface IPermissionChecker {int PERMISSION_GRANTED=0,PERMISSION_HARD_DENIED=2;abstract class Stub implements IPermissionChecker {public abstract int checkPermission(String p,android.content.AttributionSourceState s,String m,boolean d,boolean st,boolean f,int op);public abstract int checkOp(int o,android.content.AttributionSourceState s,String m,boolean d,boolean st);public abstract void finishDataDelivery(int o,android.content.AttributionSourceState s,boolean f);}}''',
'adapter.core.GmsM403Flags':'''public class GmsM403Flags {public static boolean on=true;public static boolean visibility(){return on;}public static boolean content(){return on;}public static boolean anyEnabled(){return on;}}''',
'adapter.core.GmsM403Runtime':'''public class GmsM403Runtime {public static adapter.packagemanager.BmsInstallationIdentity own;public static String preparedPackageName(){return own.packageName;}public static adapter.packagemanager.BmsInstallationIdentity principal(){return own;}public static adapter.packagemanager.BmsInstallationIdentity principal(boolean m403){return own;}public static void markProvidersUsed(){}public static Session session(){return new Session();}public static class Session {public final adapter.packagemanager.BmsInstallationIdentity identity=own;public final String process=own.packageName;public void requireCurrent(){}}public static adapter.activity.D2HandleTransport<android.os.IBinder> transport(){return new adapter.activity.D2HandleTransport<android.os.IBinder>(){public Binding<android.os.IBinder> open(adapter.activity.D2ServiceRouter.App a,Kind k,adapter.activity.D2ServiceRouter.Target t,String act)throws java.io.IOException{throw new java.io.IOException("endpoint offline");}public Registration register(Kind k,adapter.activity.D2ServiceRouter.Target t,EndpointFactory<android.os.IBinder> f)throws java.io.IOException{throw new java.io.IOException("offline");}};}}''',
'adapter.packagemanager.BmsMinimalPackageRecord':'''public record BmsMinimalPackageRecord(Status status,BmsInstallationIdentity identity,boolean enabled,long versionCode) {public enum Status{PRESENT,ABSENT,DENIED,READ_FAILED,DISABLED}static BmsMinimalPackageRecord failed(Status s){return new BmsMinimalPackageRecord(s,null,false,0);}}''',
'adapter.packagemanager.GmsBmsCatalogue':'''class GmsBmsCatalogue {static class Entry {final BmsInstallationIdentity identity;boolean enabled=true;long versionCode;String fingerprint;Entry(BmsInstallationIdentity i,String f){identity=i;fingerprint=f;}Entry(BmsInstallationIdentity i,boolean e,long v,String f){identity=i;enabled=e;versionCode=v;fingerprint=f;}}static final java.util.Map<String,Entry> rows=new java.util.LinkedHashMap<>();static Runnable onCurrent;static int reads;static GmsBmsCatalogue current(){reads++;if(onCurrent!=null)onCurrent.run();return new GmsBmsCatalogue();}static GmsBmsCatalogue current(boolean m403){return current();}Entry get(String n){return rows.get(n);}java.util.List<Entry> all(){return new java.util.ArrayList<>(rows.values());}}''',
'adapter.packagemanager.GmsProviderDirectory':'''public class GmsProviderDirectory {public static final class IncompleteProviderCatalogue extends IllegalStateException {}public static Resolved selected;public static boolean ordinary;public static IllegalStateException ownerReadFailure;public static boolean ordinaryAcquisition(){return ordinary;}public static int reads;public static Resolved resolve(String s){reads++;if(ownerReadFailure!=null)throw ownerReadFailure;return selected;}static Resolved resolve(String s,PackageManagerAdapter.PackageReadRoute r){return resolve(s);}public static Resolved requireResolved(String s){if(selected==null)throw new SecurityException();selected.requireEnabledCurrent();return selected;}public static class Resolved {public android.content.pm.ProviderInfo info;public BmsInstallationIdentity identity;public boolean enabled=true;public void requireEnabledCurrent(){identity.requireSame(GmsPackageTrust.currentIdentity(identity.packageName));}}}''',
'adapter.packagemanager.AndroidPackageResolver':'''public class AndroidPackageResolver {public static final class StaleProviderDeclaration extends IllegalStateException {}public static boolean ownSettingsAbsent;public static android.content.pm.ProviderInfo findCurrentDeclaredProvider(String a){if(ownSettingsAbsent&&"settings".equals(a))return null;throw new AssertionError("settings covered by host_p27_m403b_unverified_query_test");}static final String PLATFORM_PACKAGE="android";static boolean canResolve(String s){return true;}static boolean canResolve(String s,PackageManagerAdapter.PackageReadRoute r){return canResolve(s);}public static boolean verifiedPreinstalledApk(String p){return false;}public static android.content.pm.ApplicationInfo getApplicationInfo(String p,int f){var a=new android.content.pm.ApplicationInfo();a.uid=1000;return a;}public static android.content.pm.ApplicationInfo getApplicationInfo(String p,int f,PackageManagerAdapter.PackageReadRoute r){return getApplicationInfo(p,f);}public static void invalidate(String n){}public static boolean isEnabledNow(android.content.pm.ProviderInfo i){return true;}}''',
'com.android.server.pm.pkg.AndroidPackage':'''public class AndroidPackage {public final java.util.Set<String> queries=new java.util.HashSet<>();public java.util.Set<String> getProtectedBroadcasts(){return java.util.Set.of();}public java.util.List<Object> getQueriesIntents(){return java.util.List.of();}public java.util.Set<String> getQueriesPackages(){return queries;}public java.util.List<String> getRequestedPermissions(){return java.util.List.of();}public java.util.Set<String> getUsesLibraries(){return java.util.Set.of();}public java.util.Set<String> getUsesOptionalLibraries(){return java.util.Set.of();}public java.util.Set<String> getLibraryNames(){return java.util.Set.of();}public int getTargetSdkVersion(){return 35;}public boolean isForceQueryable(){return false;}}''',
'org.json.JSONException':'public class JSONException extends Exception {}',
'org.json.JSONObject':'''public class JSONObject {public JSONObject(String s)throws JSONException{}public JSONObject getJSONObject(String k)throws JSONException{return this;}public Object get(String k)throws JSONException{return true;}public long getLong(String k)throws JSONException{return 1;}}''',
'android.content.pm.PermissionInfo':'public class PermissionInfo {public static final int PROTECTION_NORMAL=0,PROTECTION_SIGNATURE=2,PROTECTION_MASK_BASE=15,PROTECTION_FLAG_INSTANT=4096;public String name;public int protectionLevel;}',
'android.content.pm.PackageParser':'''public class PackageParser {public static class Package {public java.util.List<String> requestedPermissions=new java.util.ArrayList<>();public java.util.List<Permission> permissions=new java.util.ArrayList<>();}public static class Permission {public boolean tree;public PermissionInfo info=new PermissionInfo();}}''',
}

STUBS.update({
 'android.content.pm.Signature':'public class Signature {private final byte[] bytes;public Signature(byte b){bytes=new byte[]{b};}public byte[] toByteArray(){return bytes.clone();}}',
 'android.content.pm.SigningDetails':'''public class SigningDetails {public static boolean grant,reverse;public static int requiredCapability=4;public static class CertCapabilities {public static final int PERMISSION=4;}public final String owner;public Signature[] signatures;public SigningDetails(){this("unknown");}public SigningDetails(String o){owner=o;signatures=new Signature[]{new Signature((byte)("definer".equals(o)?8:7))};}public boolean hasSignatures(){return true;}public boolean hasCommonSignerWithCapability(SigningDetails requester,int cap){return grant&&cap==requiredCapability&&(reverse?"requester":"definer").equals(owner)&&"requester".equals(requester.owner);}}''',
 'android.app.Application':'public class Application extends android.content.Context {public android.content.pm.ApplicationInfo getApplicationInfo(){var i=new android.content.pm.ApplicationInfo();i.packageName="com.google.android.gms";return i;}}',
 'adapter.core.AdapterLog':'public class AdapterLog {public static void d(String a,String b){}public static void w(String a,String b){}public static void e(String a,String b){}}',
 'android.database.IContentObserver':'public interface IContentObserver {default android.os.IBinder asBinder(){return null;}abstract class Stub extends android.os.Binder implements IContentObserver {}}',
 'adapter.contentprovider.ContentProviderUriConverter':'public class ContentProviderUriConverter {}',
 'adapter.contentprovider.ContentProviderBridge':'public class ContentProviderBridge implements android.content.IContentProvider {public static int created;public ContentProviderBridge(String a){created++;}public android.os.IBinder asBinder(){return new android.os.Binder();}public void release(){}public static void onSettingsObserverRegistered(android.net.Uri u){}}',
 'adapter.activity.D2RemoteServiceBindings':'public final class D2RemoteServiceBindings {public static Object startAndGetListenerIdentity(android.app.Application app,String process){return new Object();}public static boolean isCurrentListener(Object id){return id!=null;}}',
 'adapter.activity.D2AndroidHandleTransport':'public final class D2AndroidHandleTransport {public static D2HandleTransport.Registration register(D2HandleTransport<android.os.IBinder> transport,D2HandleTransport.Kind kind,D2ServiceRouter.Target target,D2HandleTransport.EndpointFactory<android.os.IBinder> factory,Object listenerIdentity)throws java.io.IOException{return transport.register(kind,target,factory);}}',
})
STUBS['android.content.pm.PackageParser']=STUBS['android.content.pm.PackageParser'].replace('public static class Package {','public static class Package {public SigningDetails mSigningDetails=new SigningDetails();')
STUBS['android.content.pm.ApplicationInfo']=STUBS['android.content.pm.ApplicationInfo'].replace('public int uid;','public int uid;public String packageName;')
STUBS['android.content.pm.ProviderInfo']=STUBS['android.content.pm.ProviderInfo'].replace('public String name,','public String authority;public String name,')
STUBS['android.app.ContentProviderHolder']=STUBS['android.app.ContentProviderHolder'].replace('boolean noReleaseNeeded','boolean mLocal,noReleaseNeeded')
STUBS['android.app.ActivityThread']=STUBS['android.app.ActivityThread'].replace('public static android.content.Context app,system=new android.content.Context();','public static Application app;public static android.content.Context system=new android.content.Context();').replace('static android.content.Context currentApplication()','static Application currentApplication()').replace('public static class PM {','public static class PM {public android.content.pm.ApplicationInfo getApplicationInfo(String p,int f,int u){var i=new android.content.pm.ApplicationInfo();i.packageName=p;return i;}')
STUBS['android.os.UserHandle']=STUBS['android.os.UserHandle'].replace('USER_NULL=-10000','USER_CURRENT=-2,USER_CURRENT_OR_SELF=-3,USER_ALL=-1,USER_NULL=-10000')
STUBS['adapter.packagemanager.AndroidPackageResolver']=STUBS['adapter.packagemanager.AndroidPackageResolver'].replace('public static void invalidate','public static android.content.pm.ProviderInfo declared;public static android.content.pm.ProviderInfo findDeclaredProvider(String p,String a){return declared;}public static void invalidate')
STUBS['adapter.core.GmsM403Runtime']='''public class GmsM403Runtime {public static adapter.packagemanager.BmsInstallationIdentity own;public static Runnable onOpen;public static String preparedPackageName(){return own.packageName;}public static adapter.activity.D2HandleTransport.EndpointFactory<android.os.IBinder> factory;public static adapter.packagemanager.BmsInstallationIdentity principal(){return own;}public static adapter.packagemanager.BmsInstallationIdentity principal(boolean m403){return own;}public static void markProvidersUsed(){}public static boolean providersWereUsed(){return true;}public static Session session(){return new Session();}public static class Session {public final adapter.packagemanager.BmsInstallationIdentity identity=own;public final int user=android.os.UserHandle.getUserId(own.uid);public final String process=own.packageName;public void requireCurrent(){}}public static adapter.activity.D2HandleTransport<android.os.IBinder> transport(){return new adapter.activity.D2HandleTransport<android.os.IBinder>(){public Binding<android.os.IBinder> open(adapter.activity.D2ServiceRouter.App a,Kind k,adapter.activity.D2ServiceRouter.Target t,String act)throws java.io.IOException{if(onOpen!=null)onOpen.run();throw new java.io.IOException("endpoint offline");}public Registration register(Kind k,adapter.activity.D2ServiceRouter.Target t,EndpointFactory<android.os.IBinder> f){factory=f;return ()->{};}};}}'''

STUBS['android.content.pm.PackageManager'] = "public class PackageManager {public static final int MATCH_SYSTEM_ONLY=0x100000,PERMISSION_DENIED=-1;}"
STUBS['adapter.packagemanager.AndroidPackageResolver'] = STUBS['adapter.packagemanager.AndroidPackageResolver'].replace(
 'public static void invalidate', 'static boolean isSystemPartition(String path){return path.startsWith("/system/");}public static void invalidate')

PROBE='''package adapter.packagemanager;
import adapter.activity.*;import adapter.contentprovider.GservicesProviderPolicy;import android.os.Binder;
public class DeltaProbe {
 static final String GMS="com.google.android.gms",PLAY="com.android.vending",PIN="7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
 static int checks;static void check(boolean b,String n){checks++;if(!b)throw new AssertionError(n);}
 static void denied(Runnable r,String n){try{r.run();}catch(SecurityException ok){checks++;return;}throw new AssertionError(n);}
 static BmsInstallationIdentity row(String n,int uid,String pin){var i=new BmsInstallationIdentity(n,uid,10,11,"/data/"+n,"test-signer");GmsBmsCatalogue.rows.put(n,new GmsBmsCatalogue.Entry(i,pin));GmsModernMetadata.apks.put(n,new com.android.server.pm.pkg.AndroidPackage());return i;}
 public static void main(String[] args)throws Exception{
  var gms=row(GMS,20010053,"5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402");var peer=row(PLAY,20010054,PIN);row("hidden",20010100,"");row("visible",20010101,"");
  adapter.core.GmsM403Runtime.own=gms;GmsModernMetadata.apks.get(GMS).queries.add("hidden");GmsModernMetadata.apks.get(PLAY).queries.add("visible");
  if(args.length!=0){entry(args[0],gms,peer);System.out.println("DELTA_R2_ENTRY_PASS "+args[0]+" controls="+checks);return;}
  ScopeFixture.install(20010054,9,PLAY);var pc=PermissionCheckerAdapter.getInstance();
  check(pc.checkPermission("normal",null,"",false,false,false,-1)==2,"M1 null attribution denies");
  var attr=new android.content.AttributionSourceState();check(pc.checkPermission("normal",attr,"",false,false,false,-1)==0,"known direct D2 permission grants");
  check(pc.checkPermission("unknown",attr,"",false,false,false,-1)==2,"unknown permission denies");check(pc.checkPermission("camera",attr,"",false,false,false,-1)==2,"unknown AppOp state denies");
  check(!PeerPermissionProbe.platformSignature(),"platform signature manifest is no grant");check(!PeerPermissionProbe.customSignature(),"M2 custom signature manifest is no grant");check(PeerPermissionProbe.platformNormal(),"normal requested installed permission");check(PeerPermissionProbe.signaturePositive(),"verified signature PERMISSION capability grants");check(!PeerPermissionProbe.signatureWrongCapability(),"other signing capability denies");check(!PeerPermissionProbe.signatureWrongDirection(),"reversed signing capability denies");check(PeerPermissionProbe.badFingerprint(),"verified signing bytes must match stored fingerprint");check(!PeerPermissionProbe.customNormal()&&PeerPermissionProbe.lastUnknown,"custom normal without install-grant authority is UNKNOWN");
  Binder.uid=20010177;ScopeFixture.install(20010177,9,"ordinary");denied(()->adapter.devicepolicy.OwnerProbe.getDeviceOwnerUserId(),"M3 ordinary owner query denies");
  Binder.uid=20010053;ScopeFixture.install(20010053,9,"com.google.android.gsf");denied(()->adapter.devicepolicy.OwnerProbe.getDeviceOwnerUserId(),"same UID peer cannot borrow local GMS owner-query privilege");
  Binder.uid=20010054;ScopeFixture.install(20010054,9,PLAY);check(PackageManagerAdapter.visible(PLAY),"peer self visible");check(new PackageManagerAdapter().getPackageUid("android",0,200)==1000,"peer platform UID preserves platform route");check(new PackageManagerAdapter().getPackageUid(PLAY,0,200)==peer.uid,"actual peer getPackageUid completes without foreign single lookup");check(PackageManagerAdapter.visible("visible"),"peer queries visible");check(!PackageManagerAdapter.visible("hidden"),"M4 cannot borrow local GMS view");
  Binder.uid=20010055;check(D2OperationPermission.authenticatedPackage()==null,"M5 peer uid mismatch denies");Binder.uid=20010054;
  check(!GmsPackageTrust.provider(peer,gms,false),"M6 unexported denies");check(GmsPackageTrust.provider(peer,gms,true),"signed exported triad permits");
  var ams=new PermissionEntryProbe();check(ams.checkPermission("unknown",Binder.pid,Binder.uid)==-1,"M11 no grant-on-error");check(ams.checkPermission("normal",Binder.pid,Binder.uid)==0,"authenticated exact permission");check(ams.checkPermission("camera",Binder.pid,Binder.uid)==-1,"AMS unknown AppOp denies");check(ams.checkPermission("normal",123,Binder.uid)==-1,"wrong AMS PID denies");
  check(ams.checkUriPermission(new android.net.Uri("a"),Binder.pid,Binder.uid,1,200,null)==-1,"M12 URI ledger absent denies");check(ams.checkUriPermissions(java.util.List.of(new android.net.Uri("a")),Binder.pid,Binder.uid,1,200,null)[0]==-1,"batch URI denies");denied(()->{try{ams.grantUriPermission(null,PLAY,new android.net.Uri("a"),1,200);}catch(android.os.RemoteException e){throw new AssertionError(e);}},"unproven URI grant rejected");
  var resolved=new GmsProviderDirectory.Resolved();resolved.identity=peer;resolved.info=new android.content.pm.ProviderInfo();resolved.info.name="P";resolved.info.packageName=PLAY;resolved.info.processName=PLAY;resolved.info.exported=true;resolved.info.applicationInfo.uid=peer.uid;GmsProviderDirectory.selected=resolved;
  check(adapter.contentprovider.GmsProviderRuntime.acquire("a",true)==null,"offline provider is null, never data");
  ScopeFixture.clear();check(ams.checkPermission("unknown",Binder.pid,Binder.uid)==-1,"content route without a scope denies");Binder.uid=20010053;Binder.pid=13;
  resolved.info.readPermission="normal";denied(()->adapter.contentprovider.GmsProviderRuntime.acquire("a",true),"protected provider acquisition refuses Binder before call can bypass permission");denied(()->adapter.contentprovider.ObserverEntryProbe.requireUri(new android.net.Uri("a")),"M13 observer read permission has no grant authority");resolved.info.readPermission=null;
  resolved.info.writePermission="normal";denied(()->adapter.contentprovider.ObserverEntryProbe.requireUri(new android.net.Uri("a"),true),"observer notify write permission unknown");resolved.info.writePermission=null;
  resolved.info.pathPermissions=new Object[]{new Object()};denied(()->adapter.contentprovider.ObserverEntryProbe.requireUri(new android.net.Uri("a")),"observer path permission unknown");resolved.info.pathPermissions=null;resolved.info.forceUriPermissions=true;denied(()->adapter.contentprovider.ObserverEntryProbe.requireUri(new android.net.Uri("a")),"forced URI permission has no grant authority");resolved.info.forceUriPermissions=false;denied(()->adapter.contentprovider.ObserverEntryProbe.requireUri(new android.net.Uri("a")),"cross UID observer delivery unverified, registration refuses");
  check(ams.checkPermission("network",13,20010053)==0,"real local mapped permission remains granted with verified token");adapter.appops.AppOpsManagerAdapter.state=1;check(ams.checkPermission("network",13,20010053)==-1,"unknown local token denies");adapter.appops.AppOpsManagerAdapter.state=0;check(ams.checkPermission("unknown",13,20010053)==-1,"unmapped local permission unknown denies");
  String accountPermission=adapter.core.AccountServiceCall.ACCOUNT_MANAGER;
  check(ams.checkPermission(accountPermission,13,20010053)==-1,"account grant absent outside actual marked call");
  adapter.core.AccountServiceCall.run(()->{check(ams.checkPermission(null,13,20010053)==-1,"null check cannot consume account marker");check(ams.checkPermission(accountPermission+"_X",13,20010053)==-1,"different permission cannot consume account marker");check(ams.checkPermission(accountPermission,9,20010054)==-1,"foreign UID cannot consume own account marker");check(ams.checkPermission(accountPermission,13,20010053)==0,"M17 actual account one-shot precedes M403 generic gate");check(ams.checkPermission(accountPermission,13,20010053)==-1,"marked account call grants only once");});
  Binder.uid=20010054;Binder.pid=9;ScopeFixture.install(20010054,9,PLAY);
  adapter.core.AccountServiceCall.run(()->{
   check(ams.checkPermission(accountPermission,13,20010053)==-1,
         "remote D2 caller cannot use or consume the local account mark with self arguments");
   Binder.uid=20010053;Binder.pid=13;
   try {
    check(ams.checkPermission(accountPermission,13,20010053)==0,
          "cleared-self check retains the one-shot account grant inside a D2 transaction");
    check(ams.checkPermission(accountPermission,13,20010053)==-1,
          "cleared-self account grant is consumed exactly once");
   } finally {
    Binder.uid=20010054;Binder.pid=9;
   }
  });

  var previous=GmsBmsCatalogue.rows.get(PLAY);GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(new BmsInstallationIdentity(PLAY,peer.uid,20,21,peer.codePath,"test-signer"),PIN));denied(()->GmsPackageTrust.provider(peer,gms,true),"installation generation drift denies");GmsBmsCatalogue.rows.put(PLAY,previous);
  GmsBmsCatalogue.rows.get(PLAY).fingerprint=PLAY;GmsBmsCatalogue.rows.get(GMS).fingerprint=GMS;check(!GmsPackageTrust.provider(peer,gms,true),"M7 name is not signer");GmsBmsCatalogue.rows.get(PLAY).fingerprint=PIN;GmsBmsCatalogue.rows.get(GMS).fingerprint="5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
  GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(peer,"bad"));GmsBmsCatalogue.reads=0;GmsBmsCatalogue.onCurrent=()->{if(GmsBmsCatalogue.reads==2)GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(peer,PIN));};check(!GmsPackageTrust.signedCore(PLAY,peer.uid),"M14 first signer snapshot cannot be bad");
  GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(peer,PIN));GmsBmsCatalogue.reads=0;GmsBmsCatalogue.onCurrent=()->{if(GmsBmsCatalogue.reads==3)GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(peer,"bad"));};check(!GmsPackageTrust.signedCore(PLAY,peer.uid),"M15 signer cannot drift after initial proof");GmsBmsCatalogue.onCurrent=null;GmsBmsCatalogue.rows.put(PLAY,new GmsBmsCatalogue.Entry(peer,PIN));
  var provider=new GservicesProviderPolicy.Provider(GservicesProviderPolicy.SETTINGS,GMS,"G.P",GMS,gms.uid,200,10,true,true);
  check(GservicesProviderPolicy.resolve(200,GservicesProviderPolicy.SETTINGS,false,35,java.util.List.of(provider)).status==GservicesProviderPolicy.Status.RESOLVED,"M8 API35 settings uses GMS");
  try{check(MetadataReadProbe.probe(),"M16 actual read at attach with null Application");}catch(Exception missing){throw new AssertionError("M16 real metadata read failed",missing);}
  try{check(GmsModernMetadata.parsingContext()==android.app.ActivityThread.system,"M9 system context at attach");}catch(IllegalStateException missing){throw new AssertionError("M9 attach context",missing);}
  ScopeFixture.clear();Binder.uid=20010053;Binder.pid=9;denied(()->adapter.devicepolicy.OwnerProbe.getDeviceOwnerUserId(),"same UID unknown remote process denies");Binder.pid=13;check(adapter.devicepolicy.OwnerProbe.getDeviceOwnerUserId()==-10000,"local signed GMS owner read");
  adapter.core.GmsM403Flags.on=false;ScopeFixture.clear();Binder.uid=999;try{check(PackageManagerAdapter.visible("hidden"),"M10 default OFF preserves original route");}catch(SecurityException changed){throw new AssertionError("M10 default OFF rejected baseline call",changed);}
  check(ams.checkPermission("unknown",9,999)==0,"OFF original permissive permission route unchanged");check(ams.checkUriPermission(null,9,999,1,200,null)==0,"OFF original URI route unchanged");
  System.out.println("DELTA_PR3_PASS controls="+checks);
 }
 static GmsProviderDirectory.Resolved provider(BmsInstallationIdentity owner){var r=new GmsProviderDirectory.Resolved();r.identity=owner;r.info=new android.content.pm.ProviderInfo();r.info.authority="a";r.info.name="P";r.info.packageName=owner.packageName;r.info.processName=owner.packageName;r.info.exported=true;r.info.applicationInfo.uid=owner.uid;GmsProviderDirectory.selected=r;return r;}
 static void entry(String selector,BmsInstallationIdentity gms,BmsInstallationIdentity peer)throws Exception {
  Binder.uid=gms.uid;Binder.pid=13;
  if(selector.equals("owner-race")){
   provider(peer);GmsProviderDirectory.reads=0;adapter.core.GmsM403Runtime.onOpen=()->GmsProviderDirectory.selected=null;
   var h=adapter.contentprovider.ContentProviderRegistry.getInstance().acquireProvider("a",true);
   check(h==null&&adapter.contentprovider.ContentProviderBridge.created==0,"A1 known Android owner removed during failed open cannot become OH holder");check(GmsProviderDirectory.reads==1,"A1 single ownership resolution");
  }else if(selector.equals("user")){
   provider(peer);var ams=new ProviderEntryProbe();denied(()->{try{ams.getContentProvider(null,GMS,"a",201,true);}catch(android.os.RemoteException e){throw new AssertionError(e);}},"A2 getContentProvider rejects other user");denied(()->{try{ams.getContentProviderExternal("a",201,new Binder(),"");}catch(android.os.RemoteException e){throw new AssertionError(e);}},"A2 external rejects other user");check(ams.getContentProvider(null,GMS,"a",200,true)==null,"own user offline returns null");check(ams.getContentProviderExternal("a",0,new Binder(),"")==null,"single Android user alias preserves offline behavior");adapter.core.GmsM403Flags.on=false;check(ams.getContentProviderExternal("oh",201,null,"")!=null,"OFF original user behavior unchanged");
  }else if(selector.equals("observer")){
   var r=provider(gms);r.info.forceUriPermissions=true;var svc=new adapter.contentprovider.ObserverRegistrationProbe();var observer=new android.database.IContentObserver(){};
   denied(()->svc.registerContentObserver(new android.net.Uri("a"),false,observer,200,37),"A2 same UID forced URI permission must deny real registration");check(svc.size()==0,"no observer residue");r.info.forceUriPermissions=false;svc.registerContentObserver(new android.net.Uri("a"),false,observer,200,37);check(svc.size()==1,"unprotected same UID actual registration positive");r.info.forceUriPermissions=true;denied(()->svc.registerContentObserver(new android.net.Uri("settings"),false,observer,200,37),"Android settings owner cannot skip forced URI gate");
   GmsProviderDirectory.ordinary=true;GmsProviderDirectory.ownerReadFailure=new IllegalStateException("Owner generation read failed");AndroidPackageResolver.ownSettingsAbsent=true;
   try {denied(()->svc.registerContentObserver(new android.net.Uri("settings"),false,observer,200,37),"Settings owner evidence failure must not become OH observation");}
   finally {GmsProviderDirectory.ordinary=false;GmsProviderDirectory.ownerReadFailure=null;AndroidPackageResolver.ownSettingsAbsent=false;}
  }else if(selector.equals("datasource")){
   Binder.uid=peer.uid;Binder.pid=9;ScopeFixture.install(peer.uid,9,PLAY);var pc=PermissionCheckerAdapter.getInstance();var attr=new android.content.AttributionSourceState();check(pc.checkPermission("normal",attr,"",false,false,false,-1)==0,"direct supported positive");check(pc.checkPermission("normal",attr,"",false,false,true,-1)==2,"A3 datasource unsupported even without next attribution");
  }else if(selector.equals("server")){
   var r=provider(gms);var h=new android.app.ContentProviderHolder(r.info);h.provider=()->new android.os.Binder();adapter.contentprovider.GmsProviderRuntime.publish("a",h);
   var factory=adapter.core.GmsM403Runtime.factory;check(factory!=null,"production publication installed factory");var caller=new D2ServiceRouter.App(PLAY,peer.uid);var kernel=new D2ServiceRouter.Peer(peer.uid,9);
   var endpoint=factory.open(caller,kernel,"a");check(endpoint.handle()!=null,"real registered production factory permits verified unprotected peer");endpoint.close();
   r.info.readPermission="normal";denied(()->{try{factory.open(caller,kernel,"a");}catch(java.io.IOException e){throw new AssertionError(e);}},"A4 server read permission factory rejects without client acquire");r.info.readPermission=null;r.info.writePermission="normal";denied(()->{try{factory.open(caller,kernel,"a");}catch(java.io.IOException e){throw new AssertionError(e);}},"server write permission factory rejects");r.info.writePermission=null;
   GmsBmsCatalogue.rows.get(PLAY).fingerprint="bad";denied(()->{try{factory.open(caller,kernel,"a");}catch(java.io.IOException e){throw new AssertionError(e);}},"server trust checked independently");denied(()->endpoint.handle(),"admitted endpoint revalidates signer");
  }else throw new AssertionError("unknown selector "+selector);
 }
}'''
SCOPE='''package adapter.activity;final class D2BinderSession {public static void install(int uid,int pid,String pkg){D2OperationPermission.install(new D2OperationPermission.Scope(new D2OperationPermission.Caller(){public int uid(){return uid;}public int pid(){return pid;}public String packageName(){return pkg;}public D2OperationPermission.Decision check(int u,int p,String s){return "normal".equals(s)?D2OperationPermission.Decision.GRANTED:D2OperationPermission.Decision.DENIED;}},"com.google.android.gms",null,uid,pid,false,new D2Channel()));}public static void clear(){D2OperationPermission.install(null);}}'''
def mutation_jobs(original):
 jobs=[]
 for n,p,b,a in MUTANTS:
  if n=='M7_provider_spoofed_triad_pkg':
   b=method(original[p],'    public static boolean signedCore(');a=b.replace('pin.equals(','name.equals(')
  jobs.append((n,p,b,a))
 return jobs
def sources(original):
 out={}
 for path in FILES:
  if path in (P+'GmsModernMetadata.java',P+'PackageManagerAdapter.java',A+'D2PeerIdentity.java',A+'ActivityManagerAdapter.java',C+'D2ObserverRuntime.java',C+'ContentServiceAdapter.java',D):continue
  text=original[path];pkg=re.search(r'package ([\w.]+);',text).group(1);out[pkg+'.'+Path(path).stem]=text
 meta=original[P+'GmsModernMetadata.java'];assert 'final Context context=parsingContext();' in meta
 out['adapter.packagemanager.GmsModernMetadata']='package adapter.packagemanager;import android.app.ActivityThread;import android.content.Context;class GmsModernMetadata {static java.io.File committedBase(BmsInstallationIdentity i){return new java.io.File(i.codePath);}static final java.util.Map<String,com.android.server.pm.pkg.AndroidPackage> apks=new java.util.HashMap<>();static com.android.server.pm.pkg.AndroidPackage read(BmsInstallationIdentity i,Runnable r){r.run();return apks.get(i.packageName);}static com.android.server.pm.pkg.AndroidPackage readPinnedForeign(BmsInstallationIdentity i,long v,Runnable r){return read(i,r);}static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i,long v){return null;}static boolean componentsMatch(Object a,Object b,Object c){return false;}'+method(meta,'    static Context parsingContext()')+'}'
 out['adapter.packagemanager.MetadataReadProbe']='''package adapter.packagemanager;
import java.io.File;import java.util.*;import android.content.Context;import android.app.ActivityThread;import com.android.server.pm.pkg.AndroidPackage;
public class MetadataReadProbe {
 static final LinkedHashMap<String,AndroidPackage> CACHE=new LinkedHashMap<>();static String name;
 public static class PermissionManager {public PermissionManager(){}public Object getSplitPermissions(boolean b){return null;}}
 static class TypedArray {}static class ParseTypeImpl {static Object forParsingWithoutPlatformCompat(){return null;}}
 static class ParseResult<T> {final T v;ParseResult(T v){this.v=v;}boolean isSuccess(){return true;}T getResult(){return v;}String getErrorMessage(){return "fixture";}}
 static class ParsedPackage extends AndroidPackage {String getPackageName(){return name;}void setSigningDetails(android.content.pm.SigningDetails s){}void hideAsFinal(){}}
 static class ParsingPackage {ParsedPackage hideAsParsed(){return new ParsedPackage();}}
 static class PackageImpl {static ParsingPackage forParsing(String n,String b,String c,TypedArray a,boolean core,Object callback){return new ParsingPackage();}}
 static class ParsingPackageUtils {interface Callback {boolean hasFeature(String f);ParsingPackage startParsingPackage(String n,String b,String c,TypedArray a,boolean core);Set<String> getHiddenApiWhitelistedApps();Set<String> getInstallConstraintsAllowlist();}ParsingPackageUtils(Object a,Object b,Object c,Callback callback){}ParseResult<ParsingPackage> parsePackage(Object a,File f,int flags){return new ParseResult<>(new ParsingPackage());}static ParseResult<android.content.pm.SigningDetails> getSigningDetails(Object a,ParsedPackage p,boolean b){return new ParseResult<>(new android.content.pm.SigningDetails());}}
 public static boolean probe()throws Exception {name="metadata.fixture";java.nio.file.Path dir=java.nio.file.Files.createDirectory(java.nio.file.Path.of("metadata-input"));java.nio.file.Files.write(dir.resolve("base.apk"),new byte[]{1});BmsInstallationIdentity id=new BmsInstallationIdentity(name,20010053,1,1,dir.toAbsolutePath().toString(),"test-signer");ActivityThread.app=null;return read(id,()->{})!=null;}
'''+method(meta,'    static AndroidPackage read(BmsInstallationIdentity identity,Runnable requireCurrent)')+method(meta,'    static Context parsingContext()')+method(meta,'    static File committedBase(')+'}'
 body=method(original[P+'PackageManagerAdapter.java'],'    private static boolean m403Visible(')
 out['adapter.packagemanager.PackageManagerAdapter']='package adapter.packagemanager;import android.content.pm.ApplicationInfo;public class PackageManagerAdapter {record PackageReadRoute(boolean admitted,boolean visibility,boolean content,boolean m403,boolean d2,int targetUser) {static final int CALLER_USER=-10000;PackageReadRoute(boolean a,boolean v,boolean c,boolean m,boolean d){this(a,v,c,m,d,CALLER_USER);}PackageReadRoute forUser(int u){return new PackageReadRoute(admitted,visibility,content,m403,d2,u);}boolean hasTargetUser(){return targetUser!=CALLER_USER;}}record D2Installation(String bundle,int uid,int user,int token,String codePath,String fingerprint,long installTime,long updateTime,long version){}static D2Installation d2DiscoverInstallation(String n){return null;}static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n,PackageReadRoute r){throw new AssertionError("PR-M4b foreign record belongs to host_p27_m4b_fetch_route_test");}static PackageReadRoute packageReadRoute(){boolean v=adapter.core.GmsM403Flags.visibility();return new PackageReadRoute(false,v,adapter.core.GmsM403Flags.content(),adapter.core.GmsM403Flags.anyEnabled(),false);}static final Users sUsers=new Users();static class Users {boolean admitPackageQuery(long f,int u,String n){return u==android.os.UserHandle.getCallingUserId();}int canonicalUserId(int u){return u;}}static void logBridged(String a,String b){}static boolean noPackageName(String p){return p==null||p.isEmpty();}static int nativeGetUidByBundleName(String p){throw new AssertionError("Unexpected ordinary UID path");}public static BmsInstallationIdentity d2InstalledIdentity(String n){if(!n.equals(adapter.core.GmsM403Runtime.own.packageName))throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");return GmsBmsCatalogue.rows.get(n).identity;}public static boolean grantsNormalPermission(String s,int uid){return false;}public static boolean gmsInstallationEnabled(String s){return true;}static String gmsCommittedBundleInfo(String n){return "{}";}private static boolean localOrdinaryQuery(PackageReadRoute route){return true;}public ApplicationInfo getApplicationInfo(String n,long f,int u){throw new AssertionError("Dedicated M4-03B test required");}private ApplicationInfo getApplicationInfo(String n,long f,int u,PackageReadRoute r){return getApplicationInfo(n,f,u);}public static boolean visible(String n){return m403Visible(n,packageReadRoute());}'+body+method(original[P+'PackageManagerAdapter.java'],'    public int getPackageUid(')+'}'
 dpm=original[D];out['adapter.devicepolicy.OwnerProbe']='package adapter.devicepolicy;import android.os.UserHandle;import static android.os.UserHandle.USER_NULL;public class OwnerProbe {static final String MANAGE_USERS="manage",MANAGE_PROFILE_AND_DEVICE_OWNERS="owner";static boolean deviceAdminFeatureDisabled(){return false;}static boolean hasPermission(String s){return false;}'+method(dpm,'    private static void enforceOwnerQueryPermission(')+method(dpm,'    public int getDeviceOwnerUserId(').replace('public int','public static int')+'}'
 peer=original[A+'D2PeerIdentity.java'];permission=method(peer,'    private static boolean androidPermission(')
 out['adapter.activity.PeerPermissionProbe']='''package adapter.activity;import java.util.*;import java.io.IOException;import java.util.function.Consumer;import android.content.pm.*;public class PeerPermissionProbe {
 static final String CERT=java.util.HexFormat.of().formatHex(digest((byte)7)),DEFINER_CERT=java.util.HexFormat.of().formatHex(digest((byte)8));static byte[] digest(byte b){try{return java.security.MessageDigest.getInstance("SHA-256").digest(new byte[]{b});}catch(Exception e){throw new AssertionError(e);}}
 record D2Installation(int uid,int token,String bundle,String fingerprint){}record Proof(D2Installation installation,String signerDigest){}
 static final String VENDING="com.android.vending",VENDING_SIGNER="licensing fixture only";
 static final class Target { final Owner owner=new Owner(); }
 static final class Owner { int uid; }
 static boolean isOfficialVending(D2Installation owner){throw new AssertionError("licensing exercised by the T148 fixture");}
 record D2PermissionPackage(String bundle,String fingerprint){int uid(){return bundle.equals("own")?9:10;}boolean matches(D2Installation p){return bundle.equals(p.bundle());}}
 static class PackageManagerAdapter {static D2Installation d2Installation(int uid,String bundle){throw new AssertionError("licensing exercised by the T148 fixture");}static java.util.List<D2PermissionPackage> d2PermissionPackages(){return AndroidPackageResolver.level<0?java.util.List.of(new D2PermissionPackage("definer",DEFINER_CERT),new D2PermissionPackage("own",CERT)):java.util.List.of(new D2PermissionPackage("own",CERT));}}
 static class AndroidPackageResolver {static int level;static PackageParser.Package d2ReadInstalledManifest(D2Installation i){var p=new PackageParser.Package();p.requestedPermissions.add("p");p.mSigningDetails=new SigningDetails("requester");return p;}static java.util.Map<String,Integer> frameworkPermissionLevels(){return level<0?Map.of("other",0):Map.of("p",level);}static PackageParser.Package d2ReadPermissionManifest(D2PermissionPackage i,boolean v){if(!i.bundle().equals("definer"))throw new AssertionError("unexpected definition owner");var p=new PackageParser.Package();var permission=new PackageParser.Permission();permission.info.name="p";permission.info.protectionLevel=level==-2?2:0;p.permissions.add(permission);p.mSigningDetails=new SigningDetails("definer");return p;}static SigningDetails d2VerifiedSigningDetails(PackageParser.Package p){return p.mSigningDetails;}}
 static void requireCurrentInstallation(D2Installation i){}
 public static boolean lastUnknown;public static boolean platformSignature(){return run(2);}public static boolean platformNormal(){return run(0);}public static boolean customNormal(){return run(-1);}public static boolean customSignature(){return run(-2);}static boolean run(int level){lastUnknown=false;AndroidPackageResolver.level=level;try{return androidPermission(new Proof(new D2Installation(9,1,"own",CERT),CERT),"p",null,null);}catch(IOException e){if("UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT".equals(e.getMessage())){lastUnknown=true;return false;}throw new AssertionError(e);}}
 '''+permission+method(peer,'    private static PackageParser.Package verifiedRequester(')+method(peer,'    private static boolean defines(')+method(peer,'    private static boolean signatureGrant(')+method(peer,'    private static String fingerprint(')+method(peer,'    private static String signer(')+'''
 public static boolean signaturePositive(){SigningDetails.grant=true;try{return customSignature();}finally{SigningDetails.grant=false;}}
 public static boolean signatureWrongCapability(){SigningDetails.grant=true;SigningDetails.requiredCapability=99;try{return customSignature();}finally{SigningDetails.grant=false;SigningDetails.requiredCapability=SigningDetails.CertCapabilities.PERMISSION;}}
 public static boolean signatureWrongDirection(){SigningDetails.grant=true;SigningDetails.reverse=true;try{return customSignature();}finally{SigningDetails.grant=false;SigningDetails.reverse=false;}}
 public static boolean badFingerprint(){String before=CERT;return signer("bad",AndroidPackageResolver.d2ReadInstalledManifest(new D2Installation(9,1,"own",before)))==null;}
 }'''
 out['adapter.activity.PeerPermissionProbe']=out['adapter.activity.PeerPermissionProbe'].replace('import java.util.*;','import java.util.*;import java.security.MessageDigest;import java.security.NoSuchAlgorithmException;')
 ams=original[A+'ActivityManagerAdapter.java']
 out['adapter.activity.PermissionEntryProbe']='package adapter.activity;import java.util.List;import android.net.Uri;import android.os.IBinder;import android.os.RemoteException;import android.app.IApplicationThread;public class PermissionEntryProbe {static boolean sAccountServiceCallNoted,sNormalPermissionFailureNoted;static void logPartial(String a,String b){}static void logBridged(String a,String b){}static void logStub(String a,String b){}'+''.join(method(ams,'    public '+sig) for sig in ['int checkPermission(','int checkUriPermission(','int[] checkUriPermissions(','void grantUriPermission(','void revokeUriPermission('])+method(ams,'    private static int m403LocalPermission(')+'}'
 obs=original[C+'D2ObserverRuntime.java']
 out['adapter.contentprovider.D2ObserverRuntime']='package adapter.contentprovider;import android.net.Uri;import android.os.Process;import adapter.core.GmsM403Runtime;import adapter.packagemanager.GmsProviderDirectory;public class D2ObserverRuntime {public static void prepare(){}'+method(obs,'    public static void requireCaller(')+method(obs,'    public static int canonicalUser(')+method(obs,'    public static void requireUri(Uri uri){')+method(obs,'    public static void requireUri(Uri uri,boolean write){')+'}'
 out['adapter.contentprovider.ObserverEntryProbe']='package adapter.contentprovider;public class ObserverEntryProbe {public static void requireUri(android.net.Uri u){D2ObserverRuntime.requireUri(u);}public static void requireUri(android.net.Uri u,boolean w){D2ObserverRuntime.requireUri(u,w);}}'
 content=original[C+'ContentServiceAdapter.java']
 out['adapter.contentprovider.ObserverRegistrationProbe']='package adapter.contentprovider;import android.net.Uri;import android.database.IContentObserver;import android.os.UserHandle;import adapter.core.AdapterLog;public class ObserverRegistrationProbe {static final String TAG="fixture";static final int TOO_MANY_OBSERVERS_THRESHOLD=1000;boolean mLeakWarned;final java.util.List<ObserverEntry> mObservers=new java.util.ArrayList<>();static class ObserverEntry {ObserverEntry(IContentObserver o,Uri u,boolean n,int user){}}static void logBridged(String s){}public int size(){return mObservers.size();}'+method(content,'    private static int normalizeUser(')+method(content,'    private static void requireLocalObserverBinder(')+method(content,'    public void registerContentObserver(')+'}'
 out['adapter.activity.ProviderEntryProbe']='package adapter.activity;import android.app.ContentProviderHolder;import android.app.IApplicationThread;import android.os.IBinder;import android.os.RemoteException;import adapter.contentprovider.ContentProviderRegistry;public class ProviderEntryProbe extends PermissionEntryProbe {static void logBridged(String a,String b){}static void logStub(String a,String b){}'+method(ams,'    public ContentProviderHolder getContentProvider(')+method(ams,'    public ContentProviderHolder getContentProviderExternal(')+'}'
 out.update({n:'package '+n.rsplit('.',1)[0]+';'+b for n,b in STUBS.items()});out['adapter.packagemanager.DeltaProbe']=PROBE;out['adapter.activity.D2BinderSession']=SCOPE
 out['adapter.activity.ScopeFixture']='''package adapter.activity;
 public class ScopeFixture {
  public static void install(int uid,int pid,String pkg){D2BinderSession.install(uid,pid,pkg);}
  public static void clear(){D2BinderSession.clear();}
 }'''
 return out
def run(out,name,argv):
 (out/(name+'.argv.json')).write_text(json.dumps(dict(argv=list(map(str,argv)),cwd=str(out),env={k:os.environ[k] for k in ['JAVA_HOME','AOSP_ROOT'] if k in os.environ}),indent=2)+'\n');q=subprocess.run(list(map(str,argv)),cwd=out,capture_output=True,timeout=90)
 for ext,b in [('stdout',q.stdout),('stderr',q.stderr),('rc',(str(q.returncode)+'\n').encode())]:(out/(name+'.'+ext)).write_bytes(b)
 return q

def main():
 original={p:(ROOT/p).read_text() for p in FILES}
 if mutanchors is not None and mutanchors.only():
  for n,p,b,a in mutation_jobs(original):mutanchors.check(n,original[p],b)
  mutanchors.done(len(MUTANTS))
 jdk=hostreq.jdk_bin(__file__)
 out=Path(tempfile.mkdtemp(prefix='delta-pr3-'))
 (out/'SOURCE-SHA256.json').write_text(json.dumps({p:hashlib.sha256(s.encode()).hexdigest() for p,s in original.items()},indent=2)+'\n')
 jobs=[('baseline',None,None,None)]+(mutation_jobs(original) if '--selftest-mutations' in sys.argv else [])
 results=[]
 for name,path,before,after in jobs:
  d=out/name;d.mkdir();texts=dict(original)
  if path:texts[path]=texts[path].replace(before,after)
  for n,body in sources(texts).items():
   f=d/(n.replace('.','/')+'.java');f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)
  q=run(d,'javac',[jdk/'javac','-d',d/'classes',*sorted(d.rglob('*.java'))]);status='NOCOMPILE'
  if q.returncode==0:
   selectors=([sys.argv[sys.argv.index('--selector')+1]] if '--selector' in sys.argv else ['owner-race','user','observer','datasource','server','all']) if path is None else [MUTANT_SELECTORS.get(name,'all')]
   status='PASS'
   for selector in selectors:
    q=run(d,'java-'+selector,[jdk/'java','-cp',d/'classes','adapter.packagemanager.DeltaProbe',*([selector] if selector!='all' else [])]);status='PASS' if q.returncode==0 else 'KILLED' if path and b'java.lang.AssertionError' in q.stderr else 'FAIL' if not path else 'ERROR'
    if q.returncode:break
   if path and status=='PASS':status='SURVIVED'
  results.append(dict(id=name,status=status,rc=q.returncode));print(name,status,q.returncode,flush=True)
  if name=='baseline' and status!='PASS':break
 (out/'RESULTS.json').write_text(json.dumps(results,indent=2)+'\n');return 0 if results[0]['status']=='PASS' and all(x['status']=='KILLED' for x in results[1:]) else 1
if __name__=='__main__':sys.exit(main())
