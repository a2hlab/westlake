#!/usr/bin/env python3
# host-suite: darwin-safe
"""M4-03B public adapter entries with BMS JNI, APK declarations and transport fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
from host_gms_m403_provider_entry_test import STUBS as PROVIDER_STUBS
from host_p27_delta_pr3_test import STUBS as DELTA_STUBS, method, run

ROOT = Path(__file__).resolve().parents[2]
P = 'src/framework/app-bridge/package-manager/java/'
C = 'src/framework/app-bridge/contentprovider/java/'
A = 'src/framework/app-bridge/activity/java/'
PM, REG, QUERY, OBS = (P+'PackageManagerAdapter.java', C+'ContentProviderRegistry.java',
                       P+'GmsPackageQueries.java', C+'D2ObserverRuntime.java')
OP, DISPATCH, TRANSPORT = [A+name+'.java' for name in ('D2OperationPermission', 'D2BinderSession', 'D2AndroidHandleTransport')]
APR = P+'AndroidPackageResolver.java'
DIRECTORY = P+'GmsProviderDirectory.java'
RUNTIME = C+'GmsProviderRuntime.java'
CONTENT = C+'ContentServiceAdapter.java'
WEBVIEW = 'src/framework/app-bridge/webview/java/PreinstalledApkInfoBuilder.java'
WHOLE = [OP, P+'GmsPackageTrust.java', QUERY, REG, P+'GmsProviderDirectory.java', C+'GmsProviderRuntime.java',
         P+'BmsInstallationIdentity.java', P+'GmsPackageVisibility.java', P+'UserQueryPolicy.java',
         C+'GservicesProviderPolicy.java', C+'D2ProviderClient.java', C+'ProviderAcquireDecision.java',
         A+'D2ServiceRouter.java', A+'D2HandleTransport.java']
MUTANTS = [
    ('PR472-A1_bypass_settings_owner_directory', REG,
     '            adapter.packagemanager.GmsProviderDirectory.Resolved owner;',
     '            if (ohSettings && !knownAndroidOwner) return acquireOhBridge(authority, true);\n'
     '            adapter.packagemanager.GmsProviderDirectory.Resolved owner;',
     'settings-foreign-owner'),
    ('PR472-A2_skip_final_provider_cluster_check', APR,
     '        if (base != null && !before.equals(providerClusterStamp(base))) {\n'
     '            throw new StaleProviderDeclaration();\n        }',
     '        // Mutant: publish a declaration after the cluster changed.',
     'settings-cluster-provider-info-drift'),
    ('M3B1_settings_still_routed_to_gms_directory', REG, '&& "settings".equals(authority)',
     '&& false', 'settings'),
    ('M3B2_gsf_settings_misclassified_as_oh_settings', REG, '"settings".equals(authority)',
     'authority.endsWith("settings")', 'gsf-settings'),
    ('M3B3_unknown_provider_falls_through_to_oh_bridge', REG,
     'owner = adapter.packagemanager.GmsProviderDirectory.resolve(authority);\n            } catch (IllegalStateException unverified) {\n                if (!adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n                return null;',
     'owner = adapter.packagemanager.GmsProviderDirectory.resolve(authority);\n            } catch (IllegalStateException unverified) {\n                owner = null;',
     'incomplete-directory'),
    ('M3B4_unverified_foreign_pkg_visible_true', QUERY, 'return isBoundOwnPackage(name);',
     'return true;', 'foreign-unknown'),
    ('M3B5_cross_uid_pm_security_exception_swallowed', PM,
     'if (peer == null) throw new SecurityException("Foreign PM caller requires an authenticated package route");',
     'if (peer == null) return false;', 'cross-uid'),
    ('M3B6_d2_installed_identity_silently_null', PM,
     'if (json == null || json.isEmpty()) throw new IllegalStateException("BMS committed record unverified");',
     'if (json == null || json.isEmpty()) return packageName;', 'identity'),
    ('M3B7_observer_unverified_authority_allowed', OBS,
     'owner = GmsProviderDirectory.requireResolved(uri.getAuthority());',
     'owner = GmsProviderDirectory.resolve(uri.getAuthority());',
     'observer'),
    ('M3B8_default_off_behavior_changed', PM,
     'if (!route.visibility()) return true;', 'if (false) return true;', 'off-pm'),
    ('M3B9_preinstalled_webview_not_visible_or_unverified', APR,
     'PackageParser.collectCertificates(parsed, false /* skipVerify */);',
     'if (parsed != null) return parsed;', 'webview-unsigned'),
    ('M3B11_caller_evidence_throws_from_public_query', PM,
     'if (!localOrdinaryQuery(route)) throw unverified;\n                AdapterLog.w(TAG, "canPackageQuery: BMS evidence unavailable; using bound-self view");\n                // Partial local view:',
     'if (unverified != null) throw unverified;\n                AdapterLog.w(TAG, "canPackageQuery: BMS evidence unavailable; using bound-self view");\n                // Partial local view:', 'can-query-unknown'),
    ('M3B12_cross_uid_borrows_host_query', PM,
     'if (android.os.Binder.getCallingUid() != android.os.Process.myUid()) {\n                if (scope == null',
     'if (adapter.activity.D2OperationPermission.hasOperationScope()) {\n                if (scope == null', 'can-query-foreign-caller'),
    ('M3B13_resolve_content_provider_exposes_unverified', PM,
     'if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n                return null;',
     'if (unverified != null) throw unverified;\n                return null;', 'pm-provider-unknown'),
    ('M3B14_unverified_settings_creates_bridge', REG,
     'if (!routeAndroid || !adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n                    return null;',
     'if (!routeAndroid || !adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n                    return ohSettings ? acquireOhBridge(authority, true) : null;', 'settings-uncertain'),
    ('M3B15_publication_directory_throws_illegal_state', RUNTIME,
     'GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.requireResolved(authority);',
     'GmsProviderDirectory.Resolved resolved=GmsProviderDirectory.resolve(authority);', 'publication-unknown'),
    ('M3B16_disabled_triad_provider_returns_null', RUNTIME,
     'if (!resolved.enabled && GmsProviderDirectory.ordinaryAcquisition()) return null;',
     'if (!resolved.enabled) return null;', 'triad-disabled-provider'),
    ('M3B17_webview_reuses_stale_proof', APR,
     ' && prior.generation().equals(generation)', '', 'webview-replaced'),
    ('M3B18_certified_wrong_package_visible', APR,
     'if (!packageName.equals(parsed.packageName)) return null;\n            PackageParser.collectCertificates',
     'PackageParser.collectCertificates', 'webview-name-mismatch'),
    ('M3B19_same_uid_authenticated_scope_rejected', PM,
     '|| (hasRemotePmScope() && !GmsPackageQueries.isBoundOwnPackage(\n                            adapter.activity.D2OperationPermission.authenticatedPackage()))',
     '|| hasRemotePmScope()', 'same-uid-resolve-provider'),
    ('M3B20_unproven_local_scope_hides_bound_self', PM,
     'boolean boundCaller = GmsPackageQueries.isBoundOwnPackage(callerPackage);',
     'boolean boundCaller = false;', 'can-query-bound-self'),
    ('M3B21_webview_metadata_uses_unverified_cache', APR,
     'return preinstalledPackage(pkgName);', 'return parseApk(locateApk(pkgName));', 'webview-direct-unverified'),
    ('M3B22_webview_implicit_provider_missing', APR,
     'if (webview != null) out.add(webview);', 'if (false) out.add(webview);', 'webview-implicit-provider'),
    ('M3B23_self_settings_relies_on_shared_uid_index', APR,
     'PackageParser.Package pkg = readManifest(identity.packageName, manifestPath, version, true, true);',
     'var installed = PackageManagerAdapter.d2Installation(identity.uid, identity.packageName);\n'
     '        PackageParser.Package pkg = installed == null ? null : d2ReadInstalledManifest(installed);',
     'gsf-settings-token'),
    ('M3B24_cleared_binder_scope_still_treated_as_peer', PM,
     'return android.os.Binder.getCallingPid() != android.os.Process.myPid()\n                && adapter.activity.D2OperationPermission.hasOperationScope();',
     'return adapter.activity.D2OperationPermission.hasOperationScope();', 'cleared-peer-pm'),
    ('M3B25_settings_accepts_stale_apk_version', APR,
     'readManifest(identity.packageName, manifestPath, version, true, true);',
     'readManifest(identity.packageName, manifestPath, 1L, true, true);', 'settings-stale-version'),
    ('M3B26_off_queries_reuse_on_webview_cache', APR,
     'String webviewPath = route.visibility()',
     'String webviewPath = route.visibility() || sVerifiedPreinstalled != null',
     'webview-off-on-cache'),
    ('M3B27_settings_unknown_is_treated_as_absent', APR,
     'long version = PackageManagerAdapter.committedOwnVersion(identity);',
     'long version; try { version = PackageManagerAdapter.committedOwnVersion(identity); }'
     ' catch (IllegalStateException unknown) { return null; }', 'settings-low32-unknown'),
    ('M3B28_off_resolve_ignores_user_existence', PM,
     'if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;',
     'if (adapter.core.GmsM403Flags.content() && !sUsers.admitResolve(arg2, "resolveContentProvider")) return null;',
     'webview-off-user-check'),
    ('M3B10_d2_observer_scope_leak_or_unauth_cross_uid', DISPATCH,
     'if (receipt == null && scopeInstalled) {', 'if (false) {', 'scope-finally'),
    ('M3B29_platform_can_resolve_resamples', PM,
     'if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName))\n            return AndroidPackageResolver.canResolve(packageName, route);',
     'if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName))\n            return AndroidPackageResolver.canResolve(packageName);',
     'interleave-platform-can-resolve'),
    ('M3B30_get_package_uid_resamples', PM,
     'ApplicationInfo own = getApplicationInfo(packageName, flags, userId, route);',
     'ApplicationInfo own = getApplicationInfo(packageName, flags, userId);',
     'interleave-own-uid-route'),
    ('M3B31_can_package_query_fallback_resamples', PM,
     'if (!localOrdinaryQuery(route)) throw unverified;\n                AdapterLog.w(TAG, "canPackageQuery',
     'if (!localOrdinaryQuery(packageReadRoute())) throw unverified;\n                AdapterLog.w(TAG, "canPackageQuery',
     'interleave-can-query-fallback'),
    ('M3B32_principal_resamples_any_enabled', P+'GmsPackageQueries.java',
     'BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());',
     'BmsInstallationIdentity self = GmsM403Runtime.principal();',
     'interleave-principal-m403'),
    ('M3B33_remote_can_query_resamples_identity', PM,
     'var view = new GmsPackageQueries.View(GmsPackageTrust.currentIdentity(scope, route.m403()), route.m403());',
     'var view = new GmsPackageQueries.View(GmsPackageTrust.currentIdentity(scope), route.m403());',
     'interleave-remote-can-query'),
    ('M3B34_resolve_provider_resamples_content', PM,
     '        if (route.content()) {\n'
     '            if (android.os.Binder.getCallingUid() != android.os.Process.myUid()\n'
     '                    || (hasRemotePmScope() && !GmsPackageQueries.isBoundOwnPackage(\n'
     '                            adapter.activity.D2OperationPermission.authenticatedPackage())))\n'
     '                throw new SecurityException("Provider query requires the local package identity");\n'
     '            try {\n'
     '                // The M4-03 directory retains its enabled-provider-only query contract.\n'
     '                GmsProviderDirectory.Resolved provider = GmsProviderDirectory.resolve(arg0, route);',
     '        if (adapter.core.GmsM403Flags.content()) {\n'
     '            if (android.os.Binder.getCallingUid() != android.os.Process.myUid()\n'
     '                    || (hasRemotePmScope() && !GmsPackageQueries.isBoundOwnPackage(\n'
     '                            adapter.activity.D2OperationPermission.authenticatedPackage())))\n'
     '                throw new SecurityException("Provider query requires the local package identity");\n'
     '            try {\n'
     '                // The M4-03 directory retains its enabled-provider-only query contract.\n'
     '                GmsProviderDirectory.Resolved provider = GmsProviderDirectory.resolve(arg0);',
     'interleave-resolve-provider-content'),
    ('M3B35_view_remote_recheck_resamples_identity', P+'GmsPackageQueries.java',
     '        void requireSnapshotCurrent() {\n'
     '            if(remote)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName,m403Enabled));',
     '        void requireSnapshotCurrent() {\n'
     '            if(remote)self.requireSame(GmsPackageTrust.currentIdentity(self.packageName));',
     'interleave-remote-recheck'),
]
PM_METHODS = [
    'public boolean[] canPackageQuery(', 'public android.content.pm.ProviderInfo resolveContentProvider(',
    'public PackageInfo getPackageInfo(',
    'private PackageInfo getPackageInfo(String packageName, long flags, int userId, PackageReadRoute route)',
    'private PackageInfo getPackageInfoRouted(String packageName, long flags, int userId, PackageReadRoute route)',
    'public ApplicationInfo getApplicationInfo(',
    'private ApplicationInfo getApplicationInfo(String packageName, long flags, int userId, PackageReadRoute route)',
    'private ApplicationInfo getApplicationInfoRouted(String packageName, long flags, int userId, PackageReadRoute route)',
    'private ApplicationInfo applicationInfoFor(String packageName, long flags, PackageReadRoute route)',
    'static String ohApplicationInfoJson(String packageName)',
    'static String ohApplicationInfoJson(String packageName,', 'static String ordinaryApplicationInfoJson(',
    'public static BmsInstallationIdentity d2InstalledIdentity(', 'static String gmsCommittedBundleInfo(',
    'private static BmsInstallationIdentity identityFromCommittedRecord(', 'static long committedOwnVersion(',
    'private static boolean m403Visible(String packageName, PackageReadRoute route)',
    'static boolean isCrossUserQuery(PackageReadRoute route)',
    'private static boolean safeM403Visible(String packageName, PackageReadRoute route)',
    'private static android.content.pm.ProviderInfo filterProviderInfoPost(',
    'private static boolean hasRemotePmScope(',
    'public static boolean gmsInstallationEnabled(',
    'public android.content.pm.PackageInfoList getInstalledPackages(',
    'private android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId, PackageReadRoute route)',
    'public int getPackageUid(',
    'private static boolean localOrdinaryQuery(PackageReadRoute route)',
    'private static ApplicationInfo boundApplicationInfo(',
]
PM_FIXTURE = '''
import android.content.pm.*;import java.util.*;import adapter.core.AdapterLog;
public class PackageManagerAdapter {
 static PackageInfo withGmsSharedUser(PackageInfo p){return p;} // Exercised by the package absence regression.
 static boolean admittedPackageReadEnabled(){return false;}
 static boolean bmsAttestsSettingsAbsent(){return false;}
 static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n){throw new AssertionError("unexpected admitted route");}
 static final String TAG="pm";public static boolean unverified=true;public static long committedVersion=1;
 public static boolean lowOnly;public static int lowVersionReads;
 static final UserQueryPolicy sUsers=new UserQueryPolicy(new UserQueryPolicy.Host() {
  public int callingUid(){return android.os.Binder.getCallingUid();}
  public boolean userExists(int user){return user==200;}
  public boolean hasPermission(String permission){return false;}
 });
 static void logBridged(String a,String b){}static void logStub(String a,String b){}static boolean noPackageName(String n){return n==null||n.isEmpty();}
 record PackageReadRoute(boolean admitted,boolean visibility,boolean content,boolean m403,boolean d2,int targetUser) {
  static final int CALLER_USER=-10000;
  PackageReadRoute(boolean a,boolean v,boolean c,boolean m,boolean d){this(a,v,c,m,d,CALLER_USER);}
  PackageReadRoute forUser(int u){return new PackageReadRoute(admitted,visibility,content,m403,d2,u);}
  boolean hasTargetUser(){return targetUser!=CALLER_USER;}
 }
 static Runnable onRoute;
 static PackageReadRoute packageReadRoute(){
  PackageReadRoute r=new PackageReadRoute(admittedPackageReadEnabled(),adapter.core.GmsM403Flags.visibility(),adapter.core.GmsM403Flags.content(),adapter.core.GmsM403Flags.anyEnabled(),adapter.core.GmsM403Flags.d2());
  if(onRoute!=null){Runnable h=onRoute;onRoute=null;h.run();}
  return r;
 }
 static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n,PackageReadRoute route){
  return readAdmittedPackageMinimalRecord(n);
 }
 static ApplicationInfo redactApplicationDataDirs(ApplicationInfo a){return a;}
 static ApplicationInfo redactApplicationDataDirs(ApplicationInfo a,PackageReadRoute r){return a;}
 static ApplicationInfo redactApplicationInfoForRoute(ApplicationInfo a,PackageReadRoute r){return a;}
 static android.content.pm.ProviderInfo applyProviderFlags(GmsProviderDirectory.Resolved p,long flags){return p!=null&&p.enabled?p.info:null;}
 static boolean isM403Visible(String p,PackageReadRoute r){return m403Visible(p,r);}
 static String currentSelfPackageName(){return null;}
 static PackageInfo redactPackageDataDirs(PackageInfo p){return p;}
 static PackageInfo redactPackageDataDirs(PackageInfo p,PackageReadRoute r){return p;}
 static int nativeGetUidByBundleName(String s){return -1;}
 static String nativeGetInstalledIdentity(){return unverified?"":android.app.ActivityThread.pkg;}
 static String nativeGetBundleInfo(String s,int f){return s;}
 static String nativeGetApplicationInfo(String s,int f){return s;}
 static String nativeGetAllBundleInfos(int f){return "";}
 record D2Installation(String bundle,int uid,int user,int token,String codePath,String fingerprint,long installTime,long updateTime,long version){}
 public static D2Installation d2Installation(int uid,String n){
  return unverified||n.equals("com.google.android.gsf")?null:new D2Installation(n,uid,uid<0?200:uid/200000,1,"/data/"+n,"test-signer",1,1,1);
 }
 static D2Installation d2DiscoverInstallation(String n){return d2Installation(-1,n);}
'''
OVERRIDES = {
    'adapter.packagemanager.BmsMinimalPackageRecord': 'public record BmsMinimalPackageRecord(Status status,BmsInstallationIdentity identity,boolean enabled,long versionCode) {public enum Status{PRESENT,ABSENT,DENIED,READ_FAILED,DISABLED}public String applicationInfoJson(){return null;}public void requireSame(BmsMinimalPackageRecord other){if(other==null||!equals(other))throw new SecurityException("record changed");}static BmsMinimalPackageRecord failed(Status s){return new BmsMinimalPackageRecord(s,null,false,0);}}',
    'android.app.ActivityThread': '''public class ActivityThread {
 public static String pkg="com.google.android.apps.maps";public static String currentPackageName(){return pkg;}
 public static boolean appReady=true;
 public static Application currentApplication(){return pkg==null||!appReady?null:new Application();}
 public LoadedApk peekPackageInfo(String name,boolean includeCode){return includeCode&&name.equals(pkg)?new LoadedApk():null;}
 public static ActivityThread currentActivityThread(){return new ActivityThread();}
 public android.content.Context getSystemContext(){return new android.content.Context();}
 public static adapter.packagemanager.PackageManagerAdapter getPackageManager(){return new adapter.packagemanager.PackageManagerAdapter();}
}''',
    'android.app.LoadedApk': 'public class LoadedApk {public android.content.pm.ApplicationInfo getApplicationInfo(){return new Application().getApplicationInfo();}}',
    'android.app.Application': '''public class Application extends android.content.Context {
 public android.content.pm.ApplicationInfo getApplicationInfo(){var a=new android.content.pm.ApplicationInfo();
 a.packageName=ActivityThread.pkg;a.uid=android.os.Process.myUid();a.sharedLibraryFiles=new String[]{"bound"};return a;}
}''',
    'android.content.pm.ApplicationInfo': '''public class ApplicationInfo {
 public static final int FLAG_SYSTEM=1;public int uid,flags;public String packageName,sourceDir;public boolean enabled=true;public boolean isSystemApp(){return (flags&FLAG_SYSTEM)!=0;}public ApplicationInfo(){}
 public android.os.Bundle metaData;public String[] sharedLibraryFiles;public Object sharedLibraryInfos;
 public ApplicationInfo(ApplicationInfo a){uid=a.uid;flags=a.flags;packageName=a.packageName;sourceDir=a.sourceDir;enabled=a.enabled;sharedLibraryFiles=a.sharedLibraryFiles;}
}''',
    'android.content.pm.ProviderInfo': '''public class ProviderInfo {
 public String name,packageName,authority,processName,readPermission,writePermission,splitName;public int initOrder;
 public boolean enabled=true,exported,directBootAware,forceUriPermissions,grantUriPermissions,multiprocess;
 public PathPermission[] pathPermissions;public android.os.PatternMatcher[] uriPermissionPatterns;
 public android.os.Bundle metaData;public ApplicationInfo applicationInfo;
 public ProviderInfo(){}
 public ProviderInfo(ProviderInfo o){name=o.name;packageName=o.packageName;authority=o.authority;processName=o.processName;readPermission=o.readPermission;writePermission=o.writePermission;splitName=o.splitName;initOrder=o.initOrder;enabled=o.enabled;exported=o.exported;directBootAware=o.directBootAware;forceUriPermissions=o.forceUriPermissions;grantUriPermissions=o.grantUriPermissions;multiprocess=o.multiprocess;pathPermissions=o.pathPermissions;uriPermissionPatterns=o.uriPermissionPatterns;metaData=o.metaData;applicationInfo=o.applicationInfo;}
}''',
    'android.content.pm.PathPermission': 'public class PathPermission {}',
    'android.os.PatternMatcher': 'public class PatternMatcher {}',
    'android.os.Bundle': 'public class Bundle {public Bundle(Bundle b){}}',
    'android.content.pm.PackageInfo': 'public class PackageInfo {public String packageName;public ApplicationInfo applicationInfo;public long firstInstallTime,lastUpdateTime;}',
    'android.content.pm.PackageInfoList': 'public class PackageInfoList extends java.util.ArrayList<PackageInfo> {public PackageInfoList(java.util.List<PackageInfo> a){super(a);}}',
    'adapter.packagemanager.PackageInfoBuilder': '''class PackageInfoBuilder {
 static android.content.pm.PackageInfo fromBundleInfo(String name){var p=new android.content.pm.PackageInfo();
 p.applicationInfo=new android.content.pm.ApplicationInfo();p.packageName=p.applicationInfo.packageName=name;return p;}
 static android.content.pm.PackageInfo fromBundleInfo(String name, PackageManagerAdapter.PackageReadRoute route){return fromBundleInfo(name);}
}''',
    'adapter.core.GmsM403Flags': 'public class GmsM403Flags {public static boolean on=true,contentOff;public static boolean d2(){return false;}public static boolean visibility(){return on;}public static boolean content(){return on&&!contentOff;}public static boolean anyEnabled(){return on;}}',
    'adapter.core.GmsM403Runtime': '''public class GmsM403Runtime {
 public static String preparedPackageName(){return android.app.ActivityThread.pkg;}
 public static Runnable onPrincipal;
 public static adapter.packagemanager.BmsInstallationIdentity principal(){return principal(adapter.core.GmsM403Flags.anyEnabled());}
 public static adapter.packagemanager.BmsInstallationIdentity principal(boolean m403Enabled){
  if(onPrincipal!=null)onPrincipal.run();
  if(preparedPackageName()==null)throw new IllegalStateException("No proven process owner");
  if(!m403Enabled)throw new IllegalStateException("M4-03 disabled");
  return adapter.packagemanager.PackageManagerAdapter.d2InstalledIdentity(preparedPackageName());
 }
 public static boolean providersWereUsed(){return false;}public static void markProvidersUsed(){}
 public static Session session(){return new Session();}
 public static class Session {public final int user=200;public final adapter.packagemanager.BmsInstallationIdentity identity=principal();public final String process=identity.packageName;public void requireCurrent(){identity.requireSame(principal());}}
 public static boolean loseProof;public static int closed,transportCalls;
 public static adapter.activity.D2HandleTransport<android.os.IBinder> transport()throws java.io.IOException{
    transportCalls++;if(!loseProof)throw new java.io.IOException("host endpoint offline");
    return new adapter.activity.D2HandleTransport<android.os.IBinder>(){
      public Binding<android.os.IBinder> open(adapter.activity.D2ServiceRouter.App caller,Kind k,adapter.activity.D2ServiceRouter.Target t,String action){
        adapter.packagemanager.PackageManagerAdapter.unverified=true;
        return new Binding<android.os.IBinder>(){
          public android.os.IBinder handle(){return new android.os.Binder();}public boolean isAlive(){return true;}
          public adapter.activity.D2ServiceRouter.Peer peer(){return new adapter.activity.D2ServiceRouter.Peer(t.owner.uid,9);}
          public void close(){closed++;}
        };}
      public Registration register(Kind k,adapter.activity.D2ServiceRouter.Target t,EndpointFactory<android.os.IBinder> f){throw new AssertionError("unexpected publish");}
    };
 }
}''',
    'adapter.packagemanager.AndroidPackageResolver': '''public class AndroidPackageResolver {
 static boolean isSystemPartition(String apk){return apk.startsWith("/system/");}
 public static android.content.pm.PackageInfo getAdmittedPackageInfo(String n,int f,BmsMinimalPackageRecord r){throw new AssertionError("unexercised admitted route");}
 public static android.content.pm.PackageInfo getAdmittedPackageInfo(String n,int f,BmsMinimalPackageRecord r,PackageManagerAdapter.PackageReadRoute route){throw new AssertionError("unexercised admitted route");}
 public static final String PLATFORM_PACKAGE="android";
 static final String TAG="resolver-fixture";
 public static final class StaleProviderDeclaration extends IllegalStateException {}
 static android.content.pm.ProviderInfo declaredSettings;
 public static java.nio.file.Path fixtureCluster;
 public static boolean changeDuringParse, changeDuringProviderInfo;
 static int installedManifestReads;
 public static void changeSplit(){
  try {java.nio.file.Files.writeString(fixtureCluster.resolve("split_feature.apk"),"new split generation");}
  catch(java.io.IOException unexpected){throw new AssertionError(unexpected);}
 }
 public static android.content.pm.ProviderInfo findDeclaredProvider(String p,String a){
  if("settings".equals(a)&&declarationLost)throw new IllegalStateException("legacy declaration read interrupted");
  return "settings".equals(a)?declaredSettings:null;
 }
 public static boolean isEnabledNow(android.content.pm.ProviderInfo i){return i.enabled;}
 static android.content.pm.PackageParser.Package d2ReadInstalledManifest(PackageManagerAdapter.D2Installation row){
  if (declarationLost) return null;
  var p=new android.content.pm.PackageParser.Package(row.bundle());
  if(declaredSettings!=null)p.providers.add(new android.content.pm.PackageParser.Provider(declaredSettings));
  return p;
 }
 static void normalize(android.content.pm.ProviderInfo i){}
 static void normalize(android.content.pm.ProviderInfo i, PackageManagerAdapter.PackageReadRoute route){}
 static int adjustFlags(int flags){return flags;}
 static boolean declarationLost;
 static final java.util.Map<String,android.content.pm.PackageParser.Package> legacyCache=new java.util.HashMap<>();
 static android.content.pm.PackageParser.Package parseApk(String path){return legacyCache.computeIfAbsent(path,AndroidPackageResolver::parseFixtureApk);}
 public static android.content.pm.PackageParser.Package parseFixtureApk(String path){
  try{
    var bytes=java.nio.file.Files.readAllBytes(java.nio.file.Path.of(path));
    if(bytes.length!=1)return null;
    var p=new android.content.pm.PackageParser.Package(bytes[0]==3?"com.wrong.pkg":"com.android.webview");
    p.fixture=bytes[0];
    var pi=new android.content.pm.ProviderInfo();pi.authority="com.android.webview.LicenseContentProvider";
    pi.packageName=p.packageName;pi.applicationInfo=p.applicationInfo;
    p.providers.add(new android.content.pm.PackageParser.Provider(pi));return p;
  }catch(java.io.IOException e){return null;}
 }
 static void ensureCertificates(android.content.pm.PackageParser.Package p,String name){
  if(p.fixture==1||p.fixture==3)p.mSigningDetails.signatures=new Object[]{"test-cert"};
 }
 static final Object sCallback=new Object();
 static void markSystemPartition(android.content.pm.ApplicationInfo info,String path){}
 static void applySharedLibraries(android.content.pm.PackageParser.Package parsed){}
 static boolean certsRejected(android.content.pm.PackageParser.Package p){return p.fixture==4;}
 static boolean enabledFor(android.content.pm.ProviderInfo p,int flags){return p.enabled;}
 static final String FRAMEWORK_RES="/system/framework/framework-res.apk";
 static final java.util.Map<String,android.content.pm.PackageParser.Package> sParsed=legacyCache;
 static final java.util.Set<String> sKnownClusters=java.util.Set.of();
 static final java.util.Set<String> sWarmPackagesBeforeFlip=java.util.concurrent.ConcurrentHashMap.newKeySet();
 static android.content.pm.PackageParser.Package parseApk(String path,boolean knownOnly){return parseApk(path);}
 static boolean currentSplitSnapshot(android.content.pm.PackageParser.Package p){
  throw new AssertionError("Cluster revalidation belongs to the split launcher regression");
 }
 static String locateApk(String n,PackageManagerAdapter.PackageReadRoute route){return locateApk(n);}
 static void syncVisibilityRoute(boolean d2,boolean visibility){}
 private record ForeignCandidate(android.content.pm.PackageParser.Package pkg, BmsMinimalPackageRecord record, java.util.List<ApkMemberStamp> clusterStamp) {}
 static final ThreadLocal<java.util.Map<android.content.pm.PackageParser.Package, ForeignCandidate>> sForeignBeforeScope = new ThreadLocal<>();
 static ForeignCandidate parseAdmittedForeignCandidate(BmsMinimalPackageRecord r, PackageManagerAdapter.PackageReadRoute rt){return null;}
 static boolean foreignSplitSnapshotCurrent(ForeignCandidate fc){return true;}
 static String resolveBaseApkPath(String codePath,String name){return codePath==null||codePath.isEmpty()?null:(codePath.endsWith(".apk")?codePath:new java.io.File(codePath,"base.apk").getPath());}
 static String locateApk(String n){
  String path=adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(n);
  return path!=null&&new java.io.File(path).isFile()?path:null;
 }
 public static android.content.pm.PackageParser.Package parseFixtureInstalled(String path){
  String name=android.app.ActivityThread.pkg;
  String expected=fixtureCluster==null?"/data/"+name:fixtureCluster.toString();
  if(declarationLost||!path.equals(expected))return null;
  installedManifestReads++;
  var p=new android.content.pm.PackageParser.Package(name);
  p.mVersionCode=installedVersion;p.mVersionCodeMajor=installedVersionMajor;
  if(fixtureCluster!=null){
    p.baseCodePath=fixtureCluster.resolve("base.apk").toString();
    p.splitNames=new String[]{"feature"};
    if(changeDuringParse)changeSplit();
  }
  if(declaredSettings!=null)p.providers.add(new android.content.pm.PackageParser.Provider(declaredSettings));
  return p;
 }
 static int installedVersion=1,installedVersionMajor;
 static int metadataReads,noRouteCanResolveCalls;static boolean webviewPresent;
 static PackageManagerAdapter.PackageReadRoute lastGetAppRoute;
 static Runnable onResolveForUid;
 static boolean canResolve(String n){noRouteCanResolveCalls++;return canResolve(n,PackageManagerAdapter.packageReadRoute());}
 static boolean canResolve(String n,PackageManagerAdapter.PackageReadRoute route){metadataReads++;if(adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(n)!=null)return webviewPresent && new java.io.File(adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(n)).isFile();return "android".equals(n)||PackageManagerAdapter.ohApplicationInfoJson(n,route)!=null;}
 public static android.content.pm.ApplicationInfo getApplicationInfo(String n,int f){return getApplicationInfo(n,f,PackageManagerAdapter.packageReadRoute());}
 static android.content.pm.ApplicationInfo getApplicationInfo(String n,int f,PackageManagerAdapter.PackageReadRoute route){
 lastGetAppRoute=route;if(onResolveForUid!=null)onResolveForUid.run();
 if(n.equals(android.app.ActivityThread.pkg)&&(f&0x00100000)!=0)return null;var p=getPackageInfo(n,f,route);return p==null?null:p.applicationInfo;}
 public static android.content.pm.PackageInfo getPackageInfo(String n,int f){return getPackageInfo(n,f,PackageManagerAdapter.packageReadRoute());}
 static android.content.pm.PackageInfo getPackageInfo(String n,int f,PackageManagerAdapter.PackageReadRoute route){
 if(adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(n)!=null&&getParsedPackage(n)==null)return null;
 var p=PackageInfoBuilder.fromBundleInfo(n);p.applicationInfo.uid=1000;return p;
 }
}''',
    'adapter.packagemanager.GmsModernMetadata': '''class GmsModernMetadata {
 static final com.android.server.pm.pkg.AndroidPackage APK=new com.android.server.pm.pkg.AndroidPackage();
 static com.android.server.pm.pkg.AndroidPackage read(BmsInstallationIdentity i,Runnable recheck){
 recheck.run();if(ownSettingsCandidate!=null&&i.packageName.equals("com.google.android.gms"))return ownSettingsCandidate;
 return i.packageName.equals("com.android.vending")&&!foreignSettings
     ?new com.android.server.pm.pkg.AndroidPackage(false):APK;}
 static com.android.server.pm.pkg.AndroidPackage readPinnedForeign(BmsInstallationIdentity i,long v,Runnable recheck){return read(i,recheck);}
 static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i,long v){return null;}
 static boolean foreignSettings;
 static com.android.server.pm.pkg.AndroidPackage ownSettingsCandidate;
 static java.io.File committedBase(BmsInstallationIdentity i){
  return AndroidPackageResolver.fixtureCluster==null?new java.io.File(i.codePath)
      :AndroidPackageResolver.fixtureCluster.resolve("base.apk").toFile();
 }
 static boolean componentsMatch(Object a,Object b,Object c){return false;}
}''',
    'com.android.internal.pm.parsing.pkg.AndroidPackageHidden': 'public interface AndroidPackageHidden {android.content.pm.ApplicationInfo toAppInfoWithoutState();}',
    'org.json.JSONObject': '''public class JSONObject {final String text;
 public JSONObject(String s)throws JSONException{if(s==null||s.isEmpty())throw new JSONException();text=s;}
 public String getString(String k)throws JSONException{
  if(k.equals("fingerprint"))return "test-signer";
  if(!k.equals("codePath"))return text;
  var cluster=adapter.packagemanager.AndroidPackageResolver.fixtureCluster;
  return cluster==null?"/data/"+text:cluster.toString();
 }
 public int getInt(String k)throws JSONException{return android.os.Process.myUid();}
 public long getLong(String k)throws JSONException{
  if(!k.equals("versionCode"))return 1;
  adapter.packagemanager.PackageManagerAdapter.lowVersionReads++;
  return adapter.packagemanager.PackageManagerAdapter.committedVersion & 0xffffffffL;
 }
 public Object get(String k)throws JSONException{
  if(!k.equals("longVersionCode"))return true;
  if(adapter.packagemanager.PackageManagerAdapter.lowOnly)throw new JSONException();
  return Long.valueOf(adapter.packagemanager.PackageManagerAdapter.committedVersion);
 }public JSONObject getJSONObject(String k)throws JSONException{return this;}
}''',
    'org.json.JSONArray': 'public class JSONArray {public JSONArray(String s)throws JSONException{}public int length(){return 0;}public String getString(int i)throws JSONException{return "";}}',
}
DECLARATION = '''
public class ParsedProvider {
 public String getAuthority(){return settingsAuthority?"settings":"offline.owner";}
 public static boolean settingsAuthority;
 public String getName(){return "TestProvider";}public String getProcessName(){return android.app.ActivityThread.pkg;}public String getSplitName(){return null;}
 public static boolean disabled;
 public boolean isExported(){return true;}public boolean isEnabled(){return !disabled;}public boolean isDirectBootAware(){return false;}
 public boolean isGrantUriPermissions(){return false;}public boolean isForceUriPermissions(){return false;}public boolean isMultiProcess(){return false;}
 public static String writePermission;
 public String getReadPermission(){return null;}public String getWritePermission(){return writePermission;}public int getInitOrder(){return 0;}
 public java.util.List<android.content.pm.PathPermission> getPathPermissions(){return java.util.List.of();}
 public java.util.List<android.os.PatternMatcher> getUriPermissionPatterns(){return java.util.List.of();}
 public android.os.Bundle getMetaData(){return null;}
}'''
DISPATCH_FIXTURE = '''
import android.os.*;import android.os.Process;import java.io.IOException;
import adapter.activity.D2HandleTransport.Kind;
public class D2BinderSession {
 record DispatchIdentity(D2ServiceRouter.Peer peer,D2OperationPermission.Caller caller,D2Channel.Receipt receipt){}
 DispatchIdentity identify(D2Channel c,D2ServiceRouter.Peer peer,D2Frame f,IBinder target){
    return new DispatchIdentity(peer,permissionCaller,null);
 }
 boolean dispatchTarget(IBinder target,DispatchIdentity identity,D2Frame f,boolean oneway,int code,Parcel data,Parcel reply)throws RemoteException {
    return target.transact(code,data,reply,oneway?IBinder.FLAG_ONEWAY:0);
 }
 interface IBinder {int FLAG_ONEWAY=1;boolean transact(int c,Parcel d,Parcel r,int f)throws RemoteException;}
 static class Parcel {static Parcel obtain(){return new Parcel();}void setDataSize(int n){}void setDataPosition(int n){}void writeException(RuntimeException e){throw e;}void recycle(){}}
 static class StrictMode {static class ThreadPolicy{}static ThreadPolicy getThreadPolicy(){return new ThreadPolicy();}static void setThreadPolicy(ThreadPolicy p){}}
 static class D2Frame {record Origin(long target){}final Origin origin=null;static final int ONEWAY=1;int flags;}
 static class D2ParcelCodec {static class Call {long id;int code;}static Call decode(D2Frame f,Parcel d,D2BinderSession p,java.util.function.LongFunction<IBinder> pin){return new Call();}}
 void attached(D2Channel c){}void sendReply(D2Channel c,D2Frame f,Parcel p,boolean h,DispatchIdentity id){}
 IBinder pinnedLocal(D2Frame f,long id){return (c,d,r,flags)->{action.run();return true;};}
 D2OperationPermission.Caller permissionCaller;String targetPackage,providerAuthority;
 D2SocketTransport.Verification peerCheck;Runnable action;
 public D2BinderSession(){}
 D2BinderSession(IBinder root,Runnable close,D2SocketTransport.Caller caller,String targetPackage,String providerAuthority){
    this.permissionCaller=caller.operationCaller();this.targetPackage=targetPackage;
    this.providerAuthority=providerAuthority;this.peerCheck=caller::validate;
 }
 interface Endpoint<T> {void close();}
 final class Published {
    final D2HandleTransport.Kind kind;final D2ServiceRouter.Target target;
    Published(String authority){kind=authority==null?D2HandleTransport.Kind.OBSERVER:D2HandleTransport.Kind.PROVIDER;
      target=new D2ServiceRouter.Target(new D2ServiceRouter.App("com.google.android.gms",android.os.Process.myUid()),
        authority==null?"observer":authority,"gms",true,null);}
    final class PublishedSession {final D2BinderSession binder;/*SESSION*/}
 }
 public void run(String authority,Runnable action) {
    run(authority,"com.android.vending",Process.myUid()+1,action);
 }
 public void run(String authority,String name,int uid,Runnable action) {
    var caller=new D2OperationPermission.Caller(){public int uid(){return uid;}public int pid(){return 9;}
      public String packageName(){return name;}
      public D2OperationPermission.Decision check(int u,int p,String permission){return D2OperationPermission.Decision.DENIED;}};
    var authenticated=new D2SocketTransport.Caller(){public D2OperationPermission.Caller operationCaller(){return caller;}};
    var bind=new Published(authority).new PublishedSession(null,()->{},authenticated,"com.google.android.gms");
    bind.binder.action=action;
    try{bind.binder.transact(new D2Channel(),new D2ServiceRouter.Peer(uid,9),new D2Frame());}
    catch(IOException e){throw new AssertionError(e);}
 }
'''
NOTIFY_FIXTURE = '''
import android.net.Uri;import android.os.*;import java.util.*;
public class NotificationProbe {
 interface IContentObserver {
    IBinder asBinder();void onChangeEtc(boolean own,Uri[] u,int f,int user)throws RemoteException;
    abstract class Stub extends Binder implements IContentObserver {public IBinder asBinder(){return this;}}
 }
 record ObserverEntry(IBinder binder,IContentObserver observer,int userHandle,String[] segments,boolean notifyForDescendants){}
 final List<ObserverEntry> mObservers=new ArrayList<>();public int callbacks,proxyCallbacks;
 public NotificationProbe(Uri uri){IContentObserver observer=new IContentObserver.Stub(){
    public void onChangeEtc(boolean own,Uri[] uris,int flags,int user){
      if(adapter.core.GmsM403Flags.content()&&(Binder.getCallingUid()!=android.os.Process.myUid()
          ||adapter.activity.D2OperationPermission.hasOperationScope()))
        throw new AssertionError("Observer inherited peer identity or scope");
      callbacks++;
    }
 };mObservers.add(new ObserverEntry(observer.asBinder(),observer,200,toSegments(uri),false));
 var proxy=new IContentObserver(){
    final IBinder binder=new Binder();public IBinder asBinder(){return binder;}
    public void onChangeEtc(boolean own,Uri[] uris,int flags,int user){proxyCallbacks++;}
 };mObservers.add(new ObserverEntry(proxy.asBinder(),proxy,200,toSegments(uri),false));}
 static String[] toSegments(Uri uri){return new String[]{uri.getAuthority()};}
 static int normalizeUser(int user){return user;}static void logBridged(String s){}
 static final class D2ObserverRuntime {
    static boolean remoteFrame(String name){return false;}
    static void requireCaller(){ObserverEntryProbe.requireCaller();}
    static int canonicalUser(int user){return ObserverEntryProbe.canonicalUser(user);}
    static void requireUri(Uri uri,boolean write){ObserverEntryProbe.requireUri(uri,write);}
    static void notifyRemote(Uri[] u,IContentObserver o,boolean self,int f,int user){throw new AssertionError("Provider scope propagated remotely");}
 }
 static final class GmsLocalSync {static GmsLocalSync get(){throw new UnsupportedOperationException("Provider scope reached network scheduler");}
    void checkUser(int user){}void notifyNetwork(String authority){}}
 public void notifyLocal(Uri... uris){notifyChange(uris,null,false,1,200,37,"com.google.android.gms");}
 public void requireLocalCallback(boolean local){
    if(local)requireLocalObserverBinder(mObservers.get(0).observer);
    else requireLocalObserverBinder(new IContentObserver(){
      public IBinder asBinder(){return new Binder();}
      public void onChangeEtc(boolean own,Uri[] u,int f,int user){}
    });
 }
'''
PROBE = '''
import android.app.ActivityThread;import android.os.Binder;import adapter.contentprovider.*;
import adapter.core.GmsM403Flags;
public class Probe {
 static final String SELF="com.google.android.apps.maps", OTHER="com.other.optional";
 static final PackageManagerAdapter PM=new PackageManagerAdapter();
 static final ContentProviderRegistry REG=ContentProviderRegistry.getInstance();
 static int failed;
 static void check(boolean ok){if(!ok)throw new AssertionError("unexpected query result");}
 static void denied(Runnable r,boolean security){try{r.run();}catch(SecurityException e){return;}
  catch(IllegalStateException e){if(!security)return;throw e;}throw new AssertionError("strict rejection disappeared");}
 interface ProbeCase {void run() throws Exception;}
 static void test(String name,ProbeCase r){try{r.run();System.out.println("PASS "+name);}
  catch(Exception|AssertionError e){failed++;System.err.println("FAIL "+name+" "+e);}}
 static boolean bridge(String a){var h=REG.acquireProvider(a);return h!=null&&h.provider instanceof ContentProviderBridge;}
 static final String WEBVIEW="com.android.webview";
 static final java.nio.file.Path APK=java.nio.file.Path.of(adapter.webview.PreinstalledApkInfoBuilder.WEBVIEW_APK_PATH);
 static boolean webviewVisible() {
  return PM.canPackageQuery(SELF,new String[]{WEBVIEW},200)[0];
 }
 static void settingsCluster(boolean parseDrift,boolean infoDrift)throws Exception {
  var root=java.nio.file.Files.createTempDirectory(java.nio.file.Path.of("."),"settings-apks-").toAbsolutePath().normalize();
  var base=root.resolve("base.apk");var split=root.resolve("split_feature.apk");
  java.nio.file.Files.writeString(base,"base");java.nio.file.Files.writeString(split,"old");
  var info=new android.content.pm.ProviderInfo();
  info.authority="settings";info.name="FeatureSettings";info.packageName=SELF;info.processName=SELF;
  AndroidPackageResolver.fixtureCluster=root;AndroidPackageResolver.declaredSettings=info;
  AndroidPackageResolver.changeDuringParse=parseDrift;AndroidPackageResolver.changeDuringProviderInfo=infoDrift;
  var constructor=ContentProviderRegistry.class.getDeclaredConstructor();
  constructor.setAccessible(true);
  var registry=constructor.newInstance();
  try {
    var holder=registry.acquireProvider("settings");
    if(parseDrift||infoDrift)check(holder==null&&!registry.hasProvider("settings"));
    else check(holder!=null&&holder.mLocal&&"FeatureSettings".equals(holder.info.name));
  } finally {
    registry.releaseAll();AndroidPackageResolver.fixtureCluster=null;AndroidPackageResolver.declaredSettings=null;
    AndroidPackageResolver.changeDuringParse=false;AndroidPackageResolver.changeDuringProviderInfo=false;
    java.nio.file.Files.delete(split);java.nio.file.Files.delete(base);java.nio.file.Files.delete(root);
  }
 }
 public static void main(String[] args) throws Exception {
  Binder.uid=android.os.Process.myUid();
  PackageManagerAdapter.unverified=false;
  ActivityThread.pkg="com.google.android.gms";
  test("settings",()->{
    int reads=AndroidPackageResolver.installedManifestReads;
    check(bridge("settings")&&AndroidPackageResolver.installedManifestReads>reads);
  });
  REG.releaseAll();
  test("settings-foreign-owner",()->{
    var own=PackageManagerAdapter.d2InstalledIdentity(ActivityThread.pkg);
    var owner=new BmsInstallationIdentity("com.android.vending",own.uid,1,1,"/data/com.android.vending","test-signer");
    GmsBmsCatalogue.rows.put(own.packageName,new GmsBmsCatalogue.Entry(own,""));
    GmsBmsCatalogue.rows.put(owner.packageName,new GmsBmsCatalogue.Entry(owner,""));
    GmsModernMetadata.foreignSettings=true;
    com.android.internal.pm.pkg.component.ParsedProvider.settingsAuthority=true;
    try {
      // Only the foreign catalogue entry advertises settings in this fixture.
      var selfApk=new com.android.server.pm.pkg.AndroidPackage(false);
      GmsModernMetadata.ownSettingsCandidate=selfApk;
      int opens=adapter.core.GmsM403Runtime.transportCalls;
      check(REG.acquireProvider("settings")==null&&!REG.hasProvider("settings")
            &&adapter.core.GmsM403Runtime.transportCalls==opens+1);
    } finally {
      GmsModernMetadata.ownSettingsCandidate=null;
      GmsModernMetadata.foreignSettings=false;
      com.android.internal.pm.pkg.component.ParsedProvider.settingsAuthority=false;
      GmsBmsCatalogue.rows.clear();
      REG.releaseAll();
    }
  });
  test("settings-directory-read-failed",()->{
    GmsBmsCatalogue.onCurrent=()->{throw new IllegalStateException("Directory unreadable");};
    try{denied(()->REG.acquireProvider("settings"),false);check(!REG.hasProvider("settings"));}
    finally{GmsBmsCatalogue.onCurrent=null;REG.releaseAll();}
  });
  test("empty-authority-cross-user",()->denied(()->REG.acquireProvider(null,true,201),true));
  ActivityThread.pkg=SELF;
  test("settings-directory-incomplete",()->check(REG.acquireProvider("settings")==null&&!REG.hasProvider("settings")));
  PackageManagerAdapter.unverified=true;
  test("can-query-unknown",()->check(!PM.canPackageQuery(SELF,new String[]{OTHER},200)[0]));
  test("can-query-bound-self",()->check(PM.canPackageQuery(SELF,new String[]{SELF},200)[0]));
  test("pm-provider-unknown",()->check(PM.resolveContentProvider("offline.owner",0,200)==null));
  PackageManagerAdapter.unverified=false;
  test("gsf-settings",()->{
    int reads=AndroidPackageResolver.installedManifestReads;
    check(REG.acquireProvider("com.google.android.gsf.settings")==null
          &&AndroidPackageResolver.installedManifestReads==reads);
  });
  REG.releaseAll();
  PackageManagerAdapter.unverified=true;
  test("gservices",()->check(REG.acquireProvider("com.google.android.gsf.gservices")==null));
  test("unknown-principal",()->check(REG.acquireProvider("com.thirdparty.unknown")==null));
  test("bound-self",()->{var app=PM.getApplicationInfo(SELF,0,200);check(app!=null&&SELF.equals(app.packageName));});
  ActivityThread.appReady=false;
  test("bound-before-application",()->check(PM.getApplicationInfo(SELF,0,200)!=null));
  test("own-system-only",()->check(PM.getApplicationInfo(SELF,0x00100000,200)==null));
  test("own-flags",()->check(PM.getApplicationInfo(SELF,0,200).sharedLibraryFiles==null&&PM.getApplicationInfo(SELF,0x400,200).sharedLibraryFiles!=null));
  test("own-uid",()->check(PM.getPackageUid(SELF,0,200)==android.os.Process.myUid()));
  test("interleave-platform-can-resolve",()->{
    int before=AndroidPackageResolver.noRouteCanResolveCalls;
    check(PM.getPackageInfo("android",0,200)!=null && AndroidPackageResolver.noRouteCanResolveCalls==before);
  });
  test("interleave-can-query-fallback",()->{
    adapter.core.GmsM403Runtime.onPrincipal=()->GmsM403Flags.on=false;
    try {
      check(PM.canPackageQuery(SELF,new String[]{SELF},200)[0]);
    } finally {
      adapter.core.GmsM403Runtime.onPrincipal=null;
      GmsM403Flags.on=true;
    }
  });
  test("interleave-own-uid-route",()->{
    adapter.core.GmsM403Runtime.onPrincipal=()->GmsM403Flags.on=false;
    try {
      check(PM.getPackageUid(SELF,0,200)==android.os.Process.myUid());
    } finally {
      adapter.core.GmsM403Runtime.onPrincipal=null;
      GmsM403Flags.on=true;
    }
  });
  test("interleave-principal-m403",()->{
    String savedPkg=ActivityThread.pkg;
    ActivityThread.pkg="com.google.android.gms";
    PackageManagerAdapter.unverified=false;
    var onRoute=PackageManagerAdapter.packageReadRoute();
    GmsM403Flags.on=false;
    try {
      check(GmsPackageQueries.visible("com.google.android.gms",onRoute));
    } finally {
      GmsM403Flags.on=true;
      PackageManagerAdapter.unverified=true;
      ActivityThread.pkg=savedPkg;
    }
  });
  ActivityThread.appReady=true;
  PackageManagerAdapter.unverified=false;
  AndroidPackageResolver.webviewPresent=true;
  AndroidPackageResolver.legacyCache.clear();
  java.nio.file.Files.write(APK,new byte[0]);
  test("webview-empty",()->check(!webviewVisible()&&PM.getApplicationInfo(WEBVIEW,0,200)==null));
  AndroidPackageResolver.legacyCache.clear();
  java.nio.file.Files.write(APK,new byte[]{2});
  test("webview-unsigned",()->check(!webviewVisible()&&PM.getPackageInfo(WEBVIEW,0,200)==null));
  test("webview-direct-unverified",()->check(AndroidPackageResolver.getPackageInfo(WEBVIEW,0)==null));
  AndroidPackageResolver.legacyCache.clear();
  java.nio.file.Files.write(APK,new byte[]{3});
  test("webview-name-mismatch",()->check(!webviewVisible()&&PM.getApplicationInfo(WEBVIEW,0,200)==null));
  AndroidPackageResolver.legacyCache.clear();
  java.nio.file.Files.write(APK,new byte[]{1});
  test("webview-present",()->check(webviewVisible()&&PM.getApplicationInfo(WEBVIEW,0,200)!=null));
  test("webview-uid",()->check(PM.getPackageUid(WEBVIEW,0,200)==1000));
  test("webview-implicit-provider",()->{
    GmsM403Flags.contentOff=true;
    try {check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,200)!=null);}
    finally{GmsM403Flags.contentOff=false;}
  });
  test("webview-off-on-cache",()->{
    AndroidPackageResolver.legacyCache.clear();
    check(webviewVisible());
    GmsM403Flags.on=false;
    try {check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,200)==null);}
    finally{GmsM403Flags.on=true;}
  });
  test("webview-off-user-check",()->{
    GmsM403Flags.on=false;
    try {
      check(PM.getApplicationInfo(WEBVIEW,0,200)!=null);
      check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,200)!=null);
      check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,999999)==null);
    } finally {AndroidPackageResolver.legacyCache.clear();GmsM403Flags.on=true;}
  });
  test("webview-toggle-off",()->{
    AndroidPackageResolver.legacyCache.clear();
    check(webviewVisible());
    GmsM403Flags.on=false;
    try {check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,999999)==null);}
    finally{GmsM403Flags.on=true;}
  });
  var timestamp=java.nio.file.Files.getLastModifiedTime(APK);
  var replacement=java.nio.file.Files.write(APK.resolveSibling("webview-replacement.apk"),new byte[]{2});
  java.nio.file.Files.setLastModifiedTime(replacement,timestamp);
  java.nio.file.Files.move(replacement,APK,java.nio.file.StandardCopyOption.REPLACE_EXISTING,
      java.nio.file.StandardCopyOption.ATOMIC_MOVE);
  test("webview-replaced",()->check(!webviewVisible()&&PM.getApplicationInfo(WEBVIEW,0,200)==null));
  test("webview-implicit-replaced",()->{
    GmsM403Flags.contentOff=true;
    try {check(PM.resolveContentProvider("com.android.webview.LicenseContentProvider",0,200)==null);}
    finally{GmsM403Flags.contentOff=false;}
  });
  java.nio.file.Files.delete(APK);
  test("webview-missing",()->check(!webviewVisible()&&PM.getApplicationInfo(WEBVIEW,0,200)==null));
  AndroidPackageResolver.webviewPresent=false;
  PackageManagerAdapter.unverified=true;
  test("foreign-unknown",()->{int before=AndroidPackageResolver.metadataReads;check(PM.getApplicationInfo(OTHER,0,200)==null&&PM.getPackageInfo(OTHER,0,200)==null&&AndroidPackageResolver.metadataReads==before);});
  test("bulk-unknown",()->check(PM.getInstalledPackages(0,200).isEmpty()));
  test("identity",()->{denied(()->PackageManagerAdapter.d2InstalledIdentity(SELF),false);
      denied(()->PackageManagerAdapter.gmsCommittedBundleInfo(SELF),false);});
  Binder.uid++;
  PackageManagerAdapter.unverified=false;
  test("can-query-foreign-caller",()->denied(()->PM.canPackageQuery(SELF,new String[]{SELF},200),true));
  test("cross-uid",()->denied(()->PM.getApplicationInfo(OTHER,0,200),true));
  test("cross-uid-bulk",()->denied(()->PM.getInstalledPackages(0,200),true));
  Binder.uid--;
  PackageManagerAdapter.unverified=false;
  test("own-uid-system-only",()->check(PM.getPackageUid(SELF,0x00100000,200)==-1));
  test("declared-disabled-settings",()->{
    var info=new android.content.pm.ProviderInfo();info.authority="settings";info.packageName=SELF;info.processName=SELF;info.enabled=false;
    AndroidPackageResolver.declaredSettings=info;
    try{check(REG.acquireProvider("settings")==null);}finally{AndroidPackageResolver.declaredSettings=null;}
  });
  test("settings-uncertain",()->{
    var info=new android.content.pm.ProviderInfo();info.authority="settings";info.packageName=SELF;info.processName=SELF;info.enabled=false;
    AndroidPackageResolver.declaredSettings=info;
    AndroidPackageResolver.declarationLost=true;
    try {
      check(REG.acquireProvider("settings")==null && !REG.hasProvider("settings"));
      AndroidPackageResolver.declarationLost=false;
      check(REG.acquireProvider("settings")==null && !REG.hasProvider("settings"));
    } finally {AndroidPackageResolver.declarationLost=false;AndroidPackageResolver.declaredSettings=null;REG.releaseAll();}
  });
  test("settings-cluster-stable",()->settingsCluster(false,false));
  test("settings-cluster-parse-drift",()->settingsCluster(true,false));
  test("settings-cluster-provider-info-drift",()->settingsCluster(false,true));
  test("settings-stale-version",()->{
    ActivityThread.pkg="com.google.android.gsf";
    PackageManagerAdapter.committedVersion=42;
    try {denied(()->REG.acquireProvider("settings"),false);check(!REG.hasProvider("settings"));}
    finally{ActivityThread.pkg=SELF;PackageManagerAdapter.committedVersion=1;REG.releaseAll();}
  });
  test("settings-low32-unknown",()->{
    ActivityThread.pkg="com.google.android.gsf";
    PackageManagerAdapter.committedVersion=(2L<<32)|7;
    AndroidPackageResolver.installedVersion=7;
    AndroidPackageResolver.installedVersionMajor=2;
    var disabled=new android.content.pm.ProviderInfo();
    disabled.authority="settings";disabled.packageName=ActivityThread.pkg;disabled.processName=ActivityThread.pkg;disabled.enabled=false;
    AndroidPackageResolver.declaredSettings=disabled;
    try {
      check(REG.acquireProvider("settings")==null && !REG.hasProvider("settings"));
      AndroidPackageResolver.installedVersionMajor=1;
      AndroidPackageResolver.declaredSettings=null;
      PackageManagerAdapter.lowOnly=true;
      PackageManagerAdapter.lowVersionReads=0;
      denied(()->REG.acquireProvider("settings"),false);
      System.out.println("SETTINGS_LOW32_READS "+PackageManagerAdapter.lowVersionReads);
      check(!REG.hasProvider("settings"));
    } finally {
      ActivityThread.pkg=SELF;
      PackageManagerAdapter.lowOnly=false;
      PackageManagerAdapter.committedVersion=1;
      AndroidPackageResolver.installedVersion=1;
      AndroidPackageResolver.installedVersionMajor=0;
      AndroidPackageResolver.declaredSettings=null;
      REG.releaseAll();
    }
  });
  test("incomplete-directory",()->check(REG.acquireProvider("com.thirdparty.unknown")==null));
  test("pm-provider-verified",()->check(PM.resolveContentProvider("offline.owner",0,200)!=null));
  var ownPeer=new adapter.activity.D2BinderSession();
  test("same-uid-resolve-provider",()->ownPeer.run("offline.owner",SELF,android.os.Process.myUid(),()->{
    try{check(PM.resolveContentProvider("offline.owner",0,200)!=null);}
    catch(android.os.RemoteException unexpected){throw new AssertionError(unexpected);}
  }));
  test("same-uid-can-query",()->ownPeer.run("offline.owner",SELF,android.os.Process.myUid(),
      ()->check(PM.canPackageQuery(SELF,new String[]{SELF},200)[0])));
  test("cleared-peer-pm",()->ownPeer.run("offline.owner",SELF,android.os.Process.myUid(),()->{
    long original=Binder.clearCallingIdentity();
    try{check(PM.canPackageQuery(SELF,new String[]{SELF},200)[0]);
        check(PM.resolveContentProvider("offline.owner",0,200)!=null);}
    catch(android.os.RemoteException unexpected){throw new AssertionError(unexpected);}
    finally{Binder.restoreCallingIdentity(original);}
  }));
  test("offline-owner",()->check(REG.acquireProvider("offline.owner")==null));
  test("lost-owner-proof",()->{
    adapter.core.GmsM403Runtime.loseProof=true;
    try{check(REG.acquireProvider("offline.owner")==null&&adapter.core.GmsM403Runtime.closed==1);}
    finally{adapter.core.GmsM403Runtime.loseProof=false;PackageManagerAdapter.unverified=false;}
  });
  test("observer",()->denied(()->ObserverEntryProbe.requireUri(new android.net.Uri("com.google.android.gsf.gservices")),true));
  test("publication-unknown",()->{
    var info=new android.content.pm.ProviderInfo();info.name="OwnProvider";info.authority="missing.owner";info.packageName=SELF;info.processName=SELF;
    info.applicationInfo=new android.content.pm.ApplicationInfo();info.applicationInfo.uid=android.os.Process.myUid();
    var holder=new android.app.ContentProviderHolder(info);
    holder.provider=new android.content.IContentProvider(){public android.os.IBinder asBinder(){return new Binder();}};
    denied(()->GmsProviderRuntime.publish("missing.owner",holder),true);
    check(!REG.hasProvider("missing.owner"));
  });
  test("observer-settings",()->ObserverEntryProbe.requireUri(new android.net.Uri("settings")));
  test("observer-settings-unverified-declaration",()->{
    AndroidPackageResolver.declarationLost=true;
    try {denied(()->ObserverEntryProbe.requireUri(new android.net.Uri("settings")),true);}
    finally {AndroidPackageResolver.declarationLost=false;}
  });
  test("observer-settings-own-android-declaration",()->{
    var declared=new android.content.pm.ProviderInfo();
    declared.authority="settings";declared.packageName=SELF;declared.forceUriPermissions=true;
    AndroidPackageResolver.declaredSettings=declared;
    try {denied(()->ObserverEntryProbe.requireUri(new android.net.Uri("settings")),true);}
    finally {AndroidPackageResolver.declaredSettings=null;}
  });
  test("foreign-without-queries",()->check(PM.getApplicationInfo(OTHER,0,200)==null));
  GmsModernMetadata.APK.queries.add(OTHER);
  test("foreign-with-queries",()->check(PM.getApplicationInfo(OTHER,0,200)==null));
  GmsModernMetadata.APK.permissions.add(GmsPackageVisibility.QUERY_ALL);
  test("foreign-query-all",()->check(PM.getApplicationInfo("another.package",0,200)==null));
  test("bulk-incomplete",()->{var rows=PM.getInstalledPackages(0,200);check(rows.size()==1&&SELF.equals(rows.get(0).packageName));});
  test("visible-names",()->check(new GmsPackageQueries.View().visibleNames().equals(java.util.List.of(SELF))));
  ActivityThread.pkg=null;
  test("unbound",()->check(PM.getApplicationInfo(SELF,0,200)==null));
  test("unbound-settings",()->check(REG.acquireProvider("settings")==null));
  ActivityThread.pkg="com.google.android.gsf";
  test("gsf-settings-token",()->check(bridge("settings")));
  REG.releaseAll();
  ActivityThread.pkg="com.google.android.gms";
  test("triad-absent",()->check(bridge("verified.absent")));
  test("triad-catalogue-unavailable",()->{
    GmsBmsCatalogue.onCurrent=()->{throw new IllegalStateException("BMS catalogue unavailable");};
    try{denied(()->REG.acquireProvider("com.google.android.gsf.gservices"),false);}finally{GmsBmsCatalogue.onCurrent=null;}
  });
  var gms=PackageManagerAdapter.d2InstalledIdentity(ActivityThread.pkg);
  var play=new BmsInstallationIdentity("com.android.vending",gms.uid+1,1,1,"/data/com.android.vending","test-signer");
  GmsBmsCatalogue.rows.put(gms.packageName,new GmsBmsCatalogue.Entry(gms,"5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402"));
  test("triad-bulk",()->check(PM.getInstalledPackages(0,200).stream().anyMatch(p->p.packageName.equals(gms.packageName))));
  test("triad-disabled-provider",()->{
    com.android.internal.pm.pkg.component.ParsedProvider.disabled=true;
    try{denied(()->REG.acquireProvider("offline.owner"),true);}
    finally{com.android.internal.pm.pkg.component.ParsedProvider.disabled=false;}
  });
  GmsBmsCatalogue.rows.put(play.packageName,new GmsBmsCatalogue.Entry(play,"7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053"));
  var dispatch=new adapter.activity.D2BinderSession();var uri=new android.net.Uri("offline.owner");
  test("scope-peer-bulk",()->dispatch.run("offline.owner",()->check(PM.getInstalledPackages(0,200).isEmpty())));
  test("scope-provider",()->dispatch.run("offline.owner",()->{
    var service=new NotificationProbe(uri);service.requireLocalCallback(true);service.notifyLocal(uri);
    check(service.callbacks==1&&service.proxyCallbacks==0&&Binder.getCallingUid()==play.uid
          &&adapter.activity.D2OperationPermission.hasActiveAuthenticatedScope());
  }));
  test("scope-foreign-callback",()->dispatch.run("offline.owner",()->denied(()->new NotificationProbe(uri).requireLocalCallback(false),true)));
  test("scope-notify-batch",()->dispatch.run("offline.owner",()->{
    var service=new NotificationProbe(uri);
    denied(()->service.notifyLocal(uri,new android.net.Uri("other.owner")),true);check(service.callbacks==0);
  }));
  test("scope-unverified",()->dispatch.run("missing.owner",()->denied(()->ObserverEntryProbe.requireUri(new android.net.Uri("missing.owner"),true),true)));
  test("scope-wrong-authority",()->dispatch.run("other.owner",()->denied(()->ObserverEntryProbe.requireUri(uri,true),true)));
  test("scope-service",()->dispatch.run(null,()->denied(()->ObserverEntryProbe.requireCaller(),true)));
  test("scope-write",()->dispatch.run("offline.owner",()->{
    try{com.android.internal.pm.pkg.component.ParsedProvider.writePermission="restricted";denied(()->ObserverEntryProbe.requireUri(uri,true),true);}
    finally{com.android.internal.pm.pkg.component.ParsedProvider.writePermission=null;}
  }));
  test("scope-finally",()->{dispatch.run("offline.owner",()->{});Binder.uid=play.uid;Binder.pid=9;
    try{denied(()->ObserverEntryProbe.requireCaller(),true);}finally{Binder.uid=gms.uid;}});
  test("interleave-remote-can-query",()->dispatch.run("offline.owner",()->{
    PackageManagerAdapter.onRoute=()->GmsM403Flags.on=false;
    try{check(PM.canPackageQuery("com.android.vending",new String[]{"com.android.vending"},200)[0]);}
    finally{PackageManagerAdapter.onRoute=null;GmsM403Flags.on=true;}
  }));
  test("interleave-remote-recheck",()->dispatch.run("offline.owner",()->{
    GmsBmsCatalogue.onCurrent=()->GmsM403Flags.on=false;
    try{check(PM.canPackageQuery("com.android.vending",new String[]{"com.android.vending"},200)[0]);}
    finally{GmsBmsCatalogue.onCurrent=null;GmsM403Flags.on=true;}
  }));
  test("interleave-resolve-provider-content",()->{
    PackageManagerAdapter.onRoute=()->{GmsM403Flags.contentOff=true;GmsM403Flags.on=false;};
    try{check(PM.resolveContentProvider("offline.owner",0,200)!=null);}
    catch(android.os.RemoteException unexpected){throw new AssertionError(unexpected);}
    finally{PackageManagerAdapter.onRoute=null;GmsM403Flags.contentOff=false;GmsM403Flags.on=true;}
  });
  test("local-settings",()->{
    var info=new android.content.pm.ProviderInfo();info.authority="settings";info.packageName=ActivityThread.pkg;
    REG.registerOwnAppProviders(java.util.List.of(info));check(REG.acquireProvider("settings").mLocal);REG.releaseAll();
  });
  PackageManagerAdapter.unverified=true;
  test("triad-strict",()->denied(()->PM.getApplicationInfo(OTHER,0,200),false));
  GmsM403Flags.on=false;
  test("off-provider",()->check(bridge("com.thirdparty.unknown")));
  test("off-observer-proxy",()->{
    Binder.uid=play.uid;try{var service=new NotificationProbe(uri);service.notifyLocal(uri);
      check(service.callbacks==1&&service.proxyCallbacks==1&&Binder.getCallingUid()==play.uid);
    }finally{Binder.uid=gms.uid;}
  });
  test("off-pm",()->check(PM.getApplicationInfo(OTHER,0,200)!=null));
  System.exit(failed==0?0:1);
 }
}'''


def sources(src):
    stubs = {key: 'package '+key.rsplit('.', 1)[0]+';'+body for key, body in DELTA_STUBS.items()}
    stubs.update({key.removesuffix('.java').replace('/', '.'): body for key, body in PROVIDER_STUBS.items()})
    stubs['android.os.Binder'] = stubs['android.os.Binder'].replace('public static int getCallingUid()', """
        public static long clearCallingIdentity(){long old=((long)uid<<32)|pid;uid=Process.myUid();pid=Process.myPid();return old;}
        public static void restoreCallingIdentity(long n){uid=(int)(n>>>32);pid=(int)n&0x3fffffff;}
        public static long clearCallingWorkSource(){return 0;}public static void restoreCallingWorkSource(long n){}
        public static int getThreadStrictModePolicy(){return 0;}public static void setThreadStrictModePolicy(int n){}
        public static int getCallingUid()""")
    for key in ('android.os.Process', 'adapter.packagemanager.GmsBmsCatalogue'):
        stubs[key] = 'package '+key.rsplit('.',1)[0]+';'+DELTA_STUBS[key]
    stubs['adapter.packagemanager.GmsBmsCatalogue'] = stubs['adapter.packagemanager.GmsBmsCatalogue'].replace(
        'static GmsBmsCatalogue current(){reads++;if(onCurrent!=null)onCurrent.run();return new GmsBmsCatalogue();}static GmsBmsCatalogue current(boolean m403){return current();}',
        'static GmsBmsCatalogue current(){return current(adapter.core.GmsM403Flags.anyEnabled());}static GmsBmsCatalogue current(boolean m403){reads++;if(onCurrent!=null)onCurrent.run();if(!m403)throw new IllegalStateException("M4-03 disabled");return new GmsBmsCatalogue();}',
    )
    stubs['adapter.core.AdapterLog'] = stubs['adapter.core.AdapterLog'].replace(
        'class AdapterLog {', 'class AdapterLog {public static void e(String a,String b,Throwable t){}public static void e(String a,String b){}')
    stubs['android.content.ContentProviderNative'] = (
        'package android.content;public class ContentProviderNative {public static IContentProvider asInterface(android.os.IBinder b){return new IContentProvider(){public android.os.IBinder asBinder(){return b;}};}}')
    package = DELTA_STUBS['com.android.server.pm.pkg.AndroidPackage'].replace(
        'class AndroidPackage {', '''class AndroidPackage implements com.android.internal.pm.parsing.pkg.AndroidPackageHidden {
 public android.content.pm.ApplicationInfo toAppInfoWithoutState(){return new android.content.pm.ApplicationInfo();}
 final boolean providers;public AndroidPackage(){this(true);}public AndroidPackage(boolean p){providers=p;}
 public java.util.List<com.android.internal.pm.pkg.component.ParsedProvider> getProviders(){return providers?java.util.List.of(new com.android.internal.pm.pkg.component.ParsedProvider()):java.util.List.of();}
 public final java.util.List<String> permissions=new java.util.ArrayList<>();''').replace(
        'getRequestedPermissions(){return java.util.List.of();}', 'getRequestedPermissions(){return permissions;}')
    overrides = dict(OVERRIDES)
    overrides['com.android.server.pm.pkg.AndroidPackage'] = package
    overrides['com.android.internal.pm.pkg.component.ParsedProvider'] = DECLARATION
    stubs.update({key: 'package '+key.rsplit('.', 1)[0]+';'+body for key, body in overrides.items()})
    stubs['android.content.pm.PackageManager'] = stubs['android.content.pm.PackageManager'].replace(
        'class PackageManager {', 'class PackageManager {public static final int GET_META_DATA=128,GET_SHARED_LIBRARY_FILES=0x400,MATCH_SYSTEM_ONLY=0x00100000,MATCH_DIRECT_BOOT_UNAWARE=0x00040000,MATCH_DIRECT_BOOT_AWARE=0x00080000;')
    stubs['android.app.ContentProviderHolder'] = stubs['android.app.ContentProviderHolder'].replace(
        'public boolean mLocal', 'public android.os.IBinder connection;public boolean mLocal')
    stubs['android.content.IContentProvider'] = 'package android.content;public interface IContentProvider {default android.os.IBinder asBinder(){return null;}}'
    stubs['android.content.ContentResolver'] = ('package android.content;public class ContentResolver {'
        'public static final int NOTIFY_SYNC_TO_NETWORK=1,NOTIFY_SKIP_NOTIFY_FOR_DESCENDANTS=2;}')
    stubs['org.json.JSONObject'] = stubs['org.json.JSONObject'].replace(
        'public String getString', 'public String optString(String k,String fallback){return text;}public String getString')
    session = method(src[TRANSPORT], '            PublishedSession(IBinder handle')
    dispatch = DISPATCH_FIXTURE.replace('/*SESSION*/', session)
    stubs['adapter.activity.D2SocketTransport'] = (
        'package adapter.activity;final class D2SocketTransport {'
        'interface Caller { D2OperationPermission.Caller operationCaller(); default void validate() throws java.io.IOException {} }'
        'interface Verification {void validate() throws java.io.IOException;} }')
    stubs['adapter.activity.D2BinderSession'] = ('package adapter.activity;'+dispatch
        +method(src[DISPATCH], '    public void transact(D2Channel')+'}')
    webview = src[WEBVIEW]
    stubs['adapter.webview.PreinstalledApkInfoBuilder'] = (
        'package adapter.webview;public class PreinstalledApkInfoBuilder {'
        +webview[webview.index('    public static final String PROVIDER_PACKAGE'):webview.index('    private PreinstalledApkInfoBuilder')].replace(
            '"/system/android/app/webview/webview.apk"', '"webview-fixture.apk"')
        +method(webview, '    public static String apkPathFor(')+'}')
    resolver = src[APR]
    key = 'adapter.packagemanager.AndroidPackageResolver'
    stubs[key] = stubs[key].rstrip()[:-1] + ''.join(
        line for line in resolver.splitlines(keepends=True)
        if line.startswith(('    private record PreinstalledProof(', '    private static volatile PreinstalledProof ')))
    stubs[key] += ''.join(
        method(resolver, '    '+sig) for sig in (
            'static boolean verifiedPreinstalledApk(', 'private static PackageParser.Package preinstalledPackage(',
            'private static Map<String, Object> preinstalledGeneration(', 'private static PackageParser.Package readPreinstalledPackage(',
            'public static ProviderInfo findCurrentDeclaredProvider(', 'private static ProviderInfo declaredProvider(',
            'private record ApkMemberStamp(', 'private static FileTime readCtime(', 'private static List<ApkMemberStamp> apkClusterStamp(',
            'private static List<ApkMemberStamp> providerClusterStamp(',
            'private static PackageParser.Package d2ReadManifest(', 'private static final class D2ManifestCache {',
            'private static List<ApkMemberStamp> d2ManifestStamp(', 'private static PackageParser.Package readManifest(',
            'private static PackageParser.Package getParsedPackage(String pkgName)',
            'private static PackageParser.Package getParsedPackage(String pkgName,', 'private static List<PackageParser.Package> implicitCandidates(',
            'public static ProviderInfo resolveContentProvider(',
            'static ProviderInfo resolveContentProvider(String authority, int flags,')
        if '    '+sig in resolver)
    if 'verifiedPreinstalledApk(' not in resolver:
        stubs[key] += 'static boolean verifiedPreinstalledApk(String n){return canResolve(n);}'
    stubs[key] = stubs[key].replace('package adapter.packagemanager;', 'package adapter.packagemanager;import adapter.core.AdapterLog;import android.content.pm.*;import java.io.*;import java.nio.file.*;import java.nio.file.attribute.*;import java.util.*;import android.content.pm.pkg.FrameworkPackageUserState;')+'}'
    stubs['android.content.pm.PackageParser'] = """package android.content.pm;
public final class PackageParser {
 public void setCallback(Object callback){}
 public Package parsePackage(java.io.File file,int flags,boolean useCaches) throws PackageParserException {
  var parsed=(file.getPath().startsWith("/data/")||file.isDirectory())
      ? adapter.packagemanager.AndroidPackageResolver.parseFixtureInstalled(file.getPath())
      : adapter.packagemanager.AndroidPackageResolver.parseFixtureApk(file.getPath());
  if(parsed==null)throw new PackageParserException();
  return parsed;
 }
 public static void collectCertificates(Package pkg,boolean skipVerify) throws PackageParserException {
  if(skipVerify||pkg.fixture==2||pkg.fixture==4)throw new PackageParserException();
  pkg.mSigningDetails.signatures=new Object[]{"test-cert"};
 }
 public static class PackageParserException extends Exception {}
 public static class Package {public final String packageName;public String mOverlayTarget;public String baseCodePath;public String[] splitNames,splitCodePaths;public byte fixture;public int mVersionCode,mVersionCodeMajor;
  public long getLongVersionCode(){return ((long)mVersionCodeMajor<<32)|Integer.toUnsignedLong(mVersionCode);}
  public final ApplicationInfo applicationInfo=new ApplicationInfo();
  public final Details mSigningDetails=new Details();
  public final java.util.List<Provider> providers=new java.util.ArrayList<>();
  public Package(String name){packageName=name;}
 }
 public static class Details {public Object[] signatures;}
 public static class Provider {public final ProviderInfo info;public Provider(ProviderInfo i){info=i;}}
 public static ProviderInfo generateProviderInfo(Provider p,int f,Object state,int user){
  if(adapter.packagemanager.AndroidPackageResolver.changeDuringProviderInfo)
      adapter.packagemanager.AndroidPackageResolver.changeSplit();
  return p.info;
 }
}
"""
    stubs['android.content.pm.pkg.FrameworkPackageUserState'] = (
        'package android.content.pm.pkg;public class FrameworkPackageUserState {public static final Object DEFAULT=new Object();}')
    stubs['android.content.pm.PackageManager'] = stubs['android.content.pm.PackageManager'].replace(
        'GET_META_DATA=128,', 'MATCH_DISABLED_COMPONENTS=512,GET_META_DATA=128,')
    obs = src[OBS]
    stubs['adapter.contentprovider.ObserverEntryProbe'] = (
        'package adapter.contentprovider;import android.net.Uri;import android.os.Process;'
        'import adapter.core.GmsM403Runtime;import adapter.packagemanager.GmsProviderDirectory;public class ObserverEntryProbe {'
        + method(obs, '    public static int canonicalUser(')
        + ''.join(method(obs, '    public static void '+sig) for sig in
                  ['requireCaller(', 'requireUri(Uri uri){', 'requireUri(Uri uri,boolean write){'])+'}')
    stubs['adapter.contentprovider.NotificationProbe'] = (
        'package adapter.contentprovider;'+NOTIFY_FIXTURE
        + method(src[CONTENT], '    public void notifyChange(Uri[]')
        + (method(src[CONTENT], '    private static void requireLocalObserverBinder(')
           if 'private static void requireLocalObserverBinder(' in src[CONTENT]
           else 'private static void requireLocalObserverBinder(IContentObserver o){}')
        + method(src[CONTENT], '    private static boolean matches(')+'}')
    pm = src[PM]
    stubs['adapter.packagemanager.PackageManagerAdapter'] = (
        'package adapter.packagemanager;'+PM_FIXTURE
        + ''.join(method(pm, '    '+sig) for sig in PM_METHODS if '    '+sig in pm)+'}')
    stubs['adapter.packagemanager.Probe'] = 'package adapter.packagemanager;'+(
        PROBE if 'hasActiveAuthenticatedScope(' in src[OP] else
        PROBE.replace('&&adapter.activity.D2OperationPermission.hasActiveAuthenticatedScope()', ''))
    for path in WHOLE:
        declaration = next(line for line in src[path].splitlines() if line.startswith('package '))
        pkg = declaration.removeprefix('package ').removesuffix(';')
        stubs[pkg+'.'+Path(path).stem] = src[path]
    return stubs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    parser.add_argument('--expect-old', action='store_true')
    parser.add_argument('--expect-c522-old', action='store_true')
    parser.add_argument('--expect-selfreview-old', action='store_true')
    parser.add_argument('--expect-e9-old', action='store_true')
    parser.add_argument('--expect-r3-old', action='store_true')
    parser.add_argument('--selftest-mutations', action='store_true')
    args = parser.parse_args()
    original = {p: (args.source_root/p).read_text() for p in [PM, APR, OBS, DISPATCH, TRANSPORT, CONTENT, WEBVIEW, *WHOLE]}
    if mutanchors is not None and mutanchors.only():
        for name, path, before, _, _ in MUTANTS:
            mutanchors.check(name, original[path], before)
        mutanchors.done(len(MUTANTS))
    jdk = hostreq.jdk_bin(__file__)
    out = (args.out or Path(tempfile.mkdtemp(prefix='m403b-', dir=os.environ.get('TMPDIR')))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    print(f'raw receipts {out}', flush=True)
    (out/'SOURCE-SHA256.json').write_text(json.dumps(
        {p: hashlib.sha256(v.encode()).hexdigest() for p, v in original.items()}, indent=2)+'\n')
    results = []
    jobs = [('production', None, None, None, None)]
    if args.selftest_mutations:
        jobs.extend(MUTANTS)
    for name, path, before, after, assertion in jobs:
        case = out/name
        case.mkdir()
        src = dict(original)
        if path:
            if src[path].count(before) != 1:
                raise ValueError(f'anchor cardinality changed for {name}')
            src[path] = src[path].replace(before, after, 1)
        files = []
        for fqcn, body in sources(src).items():
            dest = case/(fqcn.replace('.', '/')+'.java')
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body)
            files.append(dest)
        result = run(case, 'javac', [jdk/'javac', '-d', case/'classes', *sorted(files)])
        status = 'NOCOMPILE'
        if result.returncode == 0:
            result = run(case, 'java', [jdk/'java', '-cp', case/'classes', 'adapter.packagemanager.Probe'])
            failures = {line.split()[1] for line in result.stderr.decode().splitlines() if line.startswith('FAIL ')}
            if path:
                status = 'KILLED' if result.returncode == 1 and assertion in failures else 'ERROR'
            elif args.expect_r3_old:
                expected = {'settings-low32-unknown', 'webview-toggle-off', 'webview-off-on-cache',
                            'webview-off-user-check', 'triad-disabled-provider'}
                status = 'OLD-FAIL' if result.returncode == 1 and expected <= failures else 'ERROR'
            elif args.expect_e9_old:
                expected = {'webview-implicit-provider', 'gsf-settings-token', 'cleared-peer-pm'}
                status = 'OLD-FAIL' if result.returncode == 1 and expected <= failures else 'ERROR'
            elif args.expect_selfreview_old:
                expected = {'can-query-bound-self', 'same-uid-resolve-provider', 'same-uid-can-query',
                            'webview-replaced', 'triad-disabled-provider'}
                status = 'OLD-FAIL' if result.returncode == 1 and expected <= failures else 'ERROR'
            elif args.expect_c522_old:
                expected = {'can-query-unknown', 'can-query-foreign-caller', 'pm-provider-unknown',
                            'settings-uncertain', 'observer', 'publication-unknown',
                            'webview-empty', 'webview-unsigned', 'webview-name-mismatch'}
                status = 'OLD-FAIL' if result.returncode == 1 and expected <= failures else 'ERROR'
            elif args.expect_old:
                expected = {'settings', 'bound-self', 'foreign-unknown', 'incomplete-directory',
                            'foreign-with-queries', 'foreign-query-all', 'bulk-incomplete', 'webview-present', 'scope-provider'}
                status = 'OLD-FAIL' if result.returncode == 1 and expected <= failures else 'ERROR'
            else:
                status = 'PASS' if result.returncode == 0 else 'FAIL'
        results.append(dict(id=name, status=status, rc=result.returncode))
        print(name, status, result.returncode, flush=True)
        if name == 'production' and status not in ('PASS', 'OLD-FAIL'):
            break
    (out/'RESULTS.json').write_text(json.dumps(results, indent=2)+'\n')
    return int(any(r['status'] not in ('PASS', 'OLD-FAIL', 'KILLED') for r in results))


if __name__ == '__main__':
    sys.exit(main())
