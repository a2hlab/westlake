#!/usr/bin/env python3
# host-suite: darwin-safe
"""Exercise M4-03E local and unscoped entry calls with real bind and catalogue logic."""
import argparse
from pathlib import Path
import os
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
from host_p27_delta_pr3_test import method, run

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = 'src/framework/app-bridge/'
PM = BRIDGE + 'package-manager/java/PackageManagerAdapter.java'
DYNAMIC = BRIDGE + 'broadcast/java/D2DynamicBroadcasts.java'
WHOLE = {
    'adapter.activity.' + name: BRIDGE + 'activity/java/' + name + '.java'
    for name in ('D2OperationPermission', 'D2HandleTransport', 'D2ServiceRouter')
}
WHOLE.update({
    'adapter.packagemanager.' + name: BRIDGE + 'package-manager/java/' + name + '.java'
    for name in ('BmsInstallationIdentity', 'GmsBmsCatalogue', 'GmsPackageTrust')
})
WHOLE.update({
    'adapter.core.' + name: BRIDGE + 'core/java/' + name + '.java'
    for name in ('GmsM403Flags', 'GmsM403Runtime')
})

CORE_ONLY = ('if (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner)\n'
             '                && !"com.android.vending".equals(owner)) return null;')
MUTANTS = [
    ('A1_foreign_before_gms_shared_uid', PM,
     '        if (GmsPackageQueries.isCorePackage(owner)) {\n            if (shared == null) {',
     '        if (GmsPackageQueries.isCorePackage(owner)) {\n            if (true) {',
     'gms-shared-uid-precedence'),
    ('A2_visibility_off_skips_legacy_cache', PM,
     '        PackageReadRoute route = packageReadRoute();\n        if (route.visibility()) {\n            String[] visible = visiblePackagesForUid(arg0, route);',
     '        PackageReadRoute route = packageReadRoute();\n        if (arg0 != Process.myUid() || route.visibility()) {\n            String[] visible = visiblePackagesForUid(arg0, route);',
     'self'),
    ('M3E2', PM, CORE_ONLY, CORE_ONLY + '\n'
     '        if ("com.google.android.gms".equals(android.app.ActivityThread.currentPackageName())) '
     'return GmsBmsCatalogue.current().all().stream().map(row -> row.identity)'
     '.filter(identity -> identity.uid == uid).map(identity -> identity.packageName)'
     '.toArray(String[]::new);', 'spoof'),
    ('M3E3', PM,
     '        PackageReadRoute route = packageReadRoute();\n        if (route.visibility()) {\n            String[] visible = visiblePackagesForUid(arg0, route);',
     '        PackageReadRoute route = packageReadRoute();\n        if (arg0 != Process.myUid() && !route.visibility()) adapter.core.GmsM403Runtime.session();\n        if (route.visibility()) {\n            String[] visible = visiblePackagesForUid(arg0, route);', 'off'),
    ('M3E4', PM, ' || UserHandle.getUserId(uid) != session.user', '', 'cross-user'),
    ('M3E5', PM, 'return packages.toArray(new String[0]);', 'return null;', 'lookup'),
    ('M3E6', DYNAMIC, 'if (!sameUid && peer == null) throw scopeDenied();', '', 'unscoped'),
    ('M3E7', DYNAMIC, '!session.identity.packageName.equals(callerPackage)',
     'false', 'wrong-owner'),
]

STUBS = {
    'android.app.AppOpsManager': 'public final class AppOpsManager {public static final int OP_NONE=-1; public static int permissionToOpCode(String permission){return OP_NONE;}}',
    'android.permission.PermissionManager': 'public final class PermissionManager {public static void setD2ThreadPermissionCheck(java.util.function.ToIntFunction<String> check){}}',
    'adapter.activity.D2BinderSession': 'final class D2BinderSession {}',
    'adapter.activity.D2Channel': 'final class D2Channel { static final class Receipt { boolean isCurrent(D2Channel c) { return false; } boolean matchesTarget() { return false; } } <T> T checkAuthority(java.util.concurrent.Callable<T> operation) throws java.io.IOException {try{return operation.call();}catch(Exception e){throw new java.io.IOException(e);}}}',

    'android.os.Binder': '''public class Binder implements IBinder {
        public static int uid=Process.myUid(), pid=Process.myPid();
        public static int getCallingUid(){return uid;} public static int getCallingPid(){return pid;}
    }''',
    'android.os.Process': '''public class Process {
        public static int myUid(){return 20010053;} public static int myPid(){return 13;}
    }''',
    'android.os.UserHandle': 'public class UserHandle { public static final int USER_CURRENT=-2;'
                             'public static int getUserId(int uid){return uid/100000;} }',
    'android.os.SystemProperties': '''public class SystemProperties {
        public static boolean visibility=true;
        public static boolean getBoolean(String name,boolean fallback){
            if(name.endsWith(".gms_d2") || name.endsWith(".visibility"))return visibility;
            return name.endsWith(".dynamic_receivers");
        }
    }''',
    'android.os.IBinder': 'public interface IBinder {}',
    'android.os.RemoteException': 'public class RemoteException extends Exception {}',
    'adapter.core.AdapterLog': '''public class AdapterLog {
        public static int unknowns;
        public static void w(String tag,String msg){if(msg.startsWith("UNKNOWN "))unknowns++;}
    }''',
    'adapter.core.GmsD2Feature': '''public final class GmsD2Feature {
        public static boolean enabled(){return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2",false);}
    }''',
    'android.content.IIntentReceiver': '''public interface IIntentReceiver {
        android.os.IBinder asBinder();
        abstract class Stub extends android.os.Binder implements IIntentReceiver {
            public android.os.IBinder asBinder(){return this;}
        }
    }''',
    'android.content.IntentFilter': 'public class IntentFilter {}',
    'android.content.pm.ApplicationInfo': 'public class ApplicationInfo {public int uid; public String packageName,sourceDir; public boolean enabled=true;}',
    'android.content.pm.ServiceInfo': 'public class ServiceInfo {public ApplicationInfo applicationInfo;public String packageName,processName;public boolean enabled=true;}',
    'android.app.ActivityThread': '''public class ActivityThread {
        public static String name, process;
        public static String currentPackageName(){return name;}
        public static String currentProcessName(){return process;}
    }''',
    'adapter.packagemanager.AndroidPackageResolver': '''public class AndroidPackageResolver {
        static boolean cache;
        public static String packageNameForUid(int uid){return cache && uid==20010056?"legacy.cached":null;}
        static String packageNameForUid(int uid, PackageManagerAdapter.PackageReadRoute route){return route.visibility()?null:packageNameForUid(uid);}
        static String sharedUserIdForPackage(String pkg, PackageManagerAdapter.PackageReadRoute route){return null;}
    }''',
    'adapter.activity.AppSchedulerBridge': '''public class AppSchedulerBridge {
        public static void bind(String name,boolean finish) {
            var identity=adapter.core.GmsM403Runtime.beforeLookup(name);
            if(!finish)return;
            var info=new android.content.pm.ApplicationInfo();
            info.packageName=name;info.uid=identity.uid;info.sourceDir=identity.codePath+"/base.apk";
            adapter.core.GmsM403Runtime.beforeBind(identity,info,name);
        }
    }''',
    'android.annotation.SystemApi': '''public @interface SystemApi {
        Client client() default Client.MODULE_LIBRARIES; enum Client { MODULE_LIBRARIES }
    }''',
    'android.compat.annotation.UnsupportedAppUsage': '''public @interface UnsupportedAppUsage {
        int maxTargetSdk() default 0; long trackingBug() default 0;
    }''',
    'libcore.util.NonNull': '@java.lang.annotation.Target({java.lang.annotation.ElementType.TYPE_USE}) public @interface NonNull {}',
    'libcore.util.Nullable': '@java.lang.annotation.Target({java.lang.annotation.ElementType.TYPE_USE}) public @interface Nullable {}',
}

PROBE = '''
import adapter.activity.AppSchedulerBridge;
import adapter.activity.D2OperationPermission;
import adapter.broadcast.D2DynamicBroadcasts;
import adapter.core.AdapterLog;
import adapter.core.GmsM403Runtime;
import android.app.ActivityThread;
import android.content.IntentFilter;
import android.content.IIntentReceiver;
import android.os.Binder;
import android.os.Process;
import android.os.SystemProperties;
import android.os.UserHandle;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONObject;

public final class M403EProbe {
    static final String GMS="com.google.android.gms", GSF="com.google.android.gsf", VENDING="com.android.vending";
    static final String Gmail="com.google.android.gm", Maps="com.google.android.apps.maps";
    static final String CORE_SIGNER="7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String GMS_SIGNER="5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final int TARGET=20010056, OTHER_USER=20110056;
    static final PackageManagerAdapter PM=new PackageManagerAdapter();
    static final IIntentReceiver RECEIVER=new IIntentReceiver.Stub(){};
    static final IntentFilter FILTER=new IntentFilter();

    static JSONObject row(String pkg,int uid,String pin) throws Exception {
        return new JSONObject().put("name",pkg).put("uid",uid).put("codePath","/data/app/"+pkg)
                .put("installTime",1).put("updateTime",2).put("versionCode",20)
                .put("enabled",true).put("fingerprint",pin);
    }
    static String ownerFor(String scenario) {
        return switch(scenario) {
            case "ordinary", "local", "spoof-other" -> Maps;
            case "vending-query" -> VENDING;
            case "gsf" -> GSF;
            default -> GMS;
        };
    }
    static void check(boolean ok){if(!ok)throw new AssertionError("contract");}
    static void behaviorFailure(String scenario, String reason) {
        System.err.println("BEHAVIOR_FAIL "+scenario+": "+reason);
        System.exit(10);
    }
    static void add(String owner,int user){D2DynamicBroadcasts.add(owner,RECEIVER,FILTER,null,user);}
    static void denied(Runnable run){
        try {run.run();} catch(SecurityException expected){return;}
        throw new AssertionError("unauthorized registration");
    }
    static void peer(){Binder.uid=TARGET;Binder.pid=9;}
    static void run(String name) throws Exception {
        String owner=ownerFor(name);
        String pin=owner.equals(GMS)?GMS_SIGNER:CORE_SIGNER;
        JSONObject self=row(owner,Process.myUid(),name.startsWith("bad-")?"wrong":pin);
        JSONObject target=row(Gmail,TARGET,"gmail");
        JSONArray rows=new JSONArray().put(self);
        if(!name.equals("absent")) {
            rows.put(target);
            if(name.equals("lookup") || name.equals("gsf")) rows.put(row("a.shared",TARGET,"other"));
            if(name.equals("cross-user")) rows.put(row("other.user",OTHER_USER,"other"));
        }
        PackageManagerAdapter.self=self.toString();
        PackageManagerAdapter.catalogue=new JSONObject()
                .put("status",name.equals("incomplete")?"INCOMPLETE":"COMPLETE_CATALOGUE")
                .put("packages",rows).toString();
        ActivityThread.name=ActivityThread.process=owner;
        AppSchedulerBridge.bind(owner,!name.equals("spoof"));
        if(name.equals("spoof-other"))ActivityThread.name=GMS;
        if(name.equals("stale"))PackageManagerAdapter.self=self.put("updateTime",3).toString();
        if(name.equals("off"))SystemProperties.visibility=false;
        PackageManagerAdapter.ownerReads=0;
        int user=UserHandle.getUserId(Process.myUid());
        switch(name) {
            case "off" -> {
                int sessions = GmsM403Runtime.testSessionCalls;
                try {
                    check(PM.getPackagesForUid(TARGET)==null && PackageManagerAdapter.catalogueReads==0);
                } finally {
                    int sessionCalls = GmsM403Runtime.testSessionCalls - sessions;
                    if (sessionCalls != 0) {
                        behaviorFailure(name, "visibility OFF entered GmsM403Runtime.session(): calls="+sessionCalls);
                    }
                }
                if (PackageManagerAdapter.ownerReads != 0) throw new AssertionError("visibility OFF reached BMS owner");
            }
            case "ordinary", "spoof", "spoof-other", "stale" ->
                check(PM.getPackagesForUid(TARGET)==null && PackageManagerAdapter.catalogueReads==0);
            case "vending-query" -> {
                check(Arrays.equals(PM.getPackagesForUid(TARGET),new String[]{Gmail}));
                check(Gmail.equals(PM.getNameForUid(TARGET)));
            }
            case "bad-signer", "absent" -> check(PM.getPackagesForUid(TARGET)==null);
            case "incomplete" -> check(PM.getPackagesForUid(TARGET)==null && AdapterLog.unknowns==1);
            case "cross-user" ->
                check(PM.getPackagesForUid(OTHER_USER)==null && PackageManagerAdapter.catalogueReads==0);
            case "invalid-uid" -> check(PM.getPackagesForUid(-1)==null && PackageManagerAdapter.catalogueReads==0);
            case "lookup", "gsf" -> {
                int sessions = GmsM403Runtime.testSessionCalls;
                check(Arrays.equals(PM.getPackagesForUid(TARGET),new String[]{"a.shared",Gmail}));
                if (GmsM403Runtime.testSessionCalls <= sessions) {
                    throw new AssertionError("visibility ON did not observe GmsM403Runtime.session()");
                }
            }
            case "gms-shared-uid-dormant" -> {
                SystemProperties.visibility=false;
                int gmsUid=TARGET+77;
                PackageManagerAdapter.gmsSharedUidReplies.put(gmsUid,new JSONArray().put(GMS).put(GSF).toString());
                check(Arrays.equals(PM.getPackagesForUid(gmsUid),new String[]{GMS,GSF}) && PackageManagerAdapter.catalogueReads==0);
            }
            case "gms-shared-uid-precedence" -> {
                int gmsUid=TARGET+77;
                PackageManagerAdapter.gmsSharedUidReplies.put(gmsUid,new JSONArray().put(GMS).put(GSF).toString());
                check(Arrays.equals(PM.getPackagesForUid(gmsUid),new String[]{GMS,GSF}) && PackageManagerAdapter.catalogueReads==0);
            }
            case "self" -> {
                AndroidPackageResolver.cache=true;
                SystemProperties.visibility=false;
                check(Arrays.equals(PM.getPackagesForUid(Process.myUid()),new String[]{owner}));
                check(Arrays.equals(PM.getPackagesForUid(TARGET),new String[]{"legacy.cached"}));
                check("legacy.cached".equals(PM.getNameForUid(TARGET)));
                check(PackageManagerAdapter.catalogueReads==0);
            }
            case "unscoped-lookup" -> {
                peer();check(PM.getPackagesForUid(TARGET)==null && PackageManagerAdapter.catalogueReads==0);
            }
            case "local" -> {add(owner,0);check(D2DynamicBroadcasts.count()==1);}
            case "same-uid" -> {Binder.pid=9;add(owner,user);check(D2DynamicBroadcasts.count()==1);}
            case "unscoped" -> {D2DynamicBroadcasts.prepare();peer();denied(()->add(owner,user));}
            case "wrong-owner" -> denied(()->add(Gmail,user));
            default -> throw new IllegalArgumentException(name);
        }
    }
    public static void main(String[] args) throws Exception {
        try {
            run(args[0]);
            System.out.println("PASS "+args[0]);
        } catch(AssertionError failure) {
            behaviorFailure(args[0], failure.getMessage());
        }
    }
}
'''

SCENARIOS = (
    'ordinary', 'spoof', 'spoof-other', 'off', 'gms-shared-uid-dormant', 'gms-shared-uid-precedence', 'cross-user', 'invalid-uid', 'lookup', 'incomplete', 'absent', 'gsf',
    'bad-signer', 'stale', 'vending-query', 'self', 'unscoped-lookup',
    'local', 'same-uid', 'unscoped', 'wrong-owner',
)


def fixture_sources(texts):
    files = {name: 'package '+name.rsplit('.', 1)[0]+';'+body for name, body in STUBS.items()}
    files.update({name: texts[path] for name, path in WHOLE.items()})
    # Count entry into the real session body, including calls that fail before any BMS read.
    runtime_name = 'adapter.core.GmsM403Runtime'
    session_entry = 'public static Session session() {'
    runtime = files[runtime_name]
    if runtime.count(session_entry) != 1:
        raise ValueError('GmsM403Runtime.session() observer anchor is not unique')
    files[runtime_name] = runtime.replace(
        session_entry, 'public static int testSessionCalls;\n    ' + session_entry + '\n        testSessionCalls++;', 1)
    pm = texts[PM]
    methods = ['public java.lang.String[] getPackagesForUid(', 'public java.lang.String getNameForUid(',
               'private static String[] visiblePackagesForUid(', 'private static boolean isVisibleGmsSharedUid(',
               'private static String packageNameForUid(', 'public static BmsInstallationIdentity d2InstalledIdentity(',
               'static String gmsCommittedBundleInfo(', 'static String gmsBundleCatalogue() {',
               'private static String[] foreignPackagesForUid(', 'public static final class ScopedD2Peer',
               'public record D2Installation(', 'public static D2Installation d2Installation(',
               'public record D2PermissionPackage(']
    for optional_sig in ('static String gmsBundleCatalogue(String ',
                         'private static BmsInstallationIdentity identityFromCommittedRecord(',
                         'private static boolean isGmsUidPackage(',
                         'private static String[] gmsPackagesForUid('):
        if optional_sig in pm:
            methods.append(optional_sig)
    gms_uid_fallback = '' if 'private static String[] gmsPackagesForUid(' in pm else 'static String[] gmsPackagesForUid(int uid){return null;}'
    files['adapter.packagemanager.PackageManagerAdapter'] = '''
        package adapter.packagemanager;
        import adapter.core.*;
        import adapter.activity.D2OperationPermission;
        import android.os.*;
        import android.os.Process;
        import java.util.*;
        public class PackageManagerAdapter {
            record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {}
            static PackageReadRoute packageReadRoute() {
                boolean vis = GmsM403Flags.visibility();
                boolean d2 = GmsD2Feature.enabled();
                return new PackageReadRoute(false, vis, false, vis, d2);
            }
            static boolean safeM403Visible(String name, PackageReadRoute route) { return true; }
            static final String TAG="PackageManagerAdapter";
            private static final String GMS_SHARED_USER="com.google.uid.shared";
            private static final String GMS_PACKAGE="com.google.android.gms";
            private static final String GSF_PACKAGE="com.google.android.gsf";
            static String self, catalogue;
            static int catalogueReads, ownerReads;
            static final java.util.Map<Integer, String> gmsSharedUidReplies = new java.util.HashMap<>();
            static String nativeGetGmsPackagesForUid(int uid){return gmsSharedUidReplies.get(uid);}
            static int gmsSharedUid(String name){return -1;}
            static int nativeGetUidByBundleName(String name){return -1;}
            static void logBridged(String op,String msg){} static void logStub(String op,String msg){}
            static String selfPackageName(){return android.app.ActivityThread.currentPackageName();}
            static boolean noPackageName(String name){return name==null||name.isEmpty();}
            ''' + gms_uid_fallback + '''
            public static java.util.List<D2PermissionPackage> d2PermissionPackages(){return java.util.List.of();}
            public static void refreshOwnBindMetadata(String name){}
            static String nativeGetInstalledIdentity(){ownerReads++;return self;}
            static String nativeGetAndroidCatalogue(String name){catalogueReads++;return catalogue;}
            static String nativeGetD2Installation(int uid,String name){throw new AssertionError("unscoped identity query");}
    ''' + '\n'.join(method(pm, signature) for signature in methods) + '}'
    files['adapter.packagemanager.GmsPackageQueries'] = '''
        package adapter.packagemanager;
        final class GmsPackageQueries {
            static boolean isCorePackage(String name) {
                return "com.google.android.gms".equals(name) || "com.google.android.gsf".equals(name) || "com.android.vending".equals(name);
            }
            static java.util.List<String> admittedForeignCorePackagesForUid(int uid, PackageManagerAdapter.PackageReadRoute route) {
                return java.util.Collections.emptyList();
            }
        }
    '''
    dynamic = texts[DYNAMIC]
    signatures = ('public static void add(', 'private static ScopedD2Peer scopedSelfRegistration(',
                  'private static boolean currentRegistrationPeer(', 'private static SecurityException scopeDenied(')
    add = '\n'.join(method(dynamic, signature) for signature in signatures)
    files['adapter.broadcast.D2DynamicBroadcasts'] = '''
        package adapter.broadcast;
        import adapter.activity.D2HandleTransport;
        import adapter.packagemanager.PackageManagerAdapter.ScopedD2Peer;
        import adapter.core.AdapterLog;
        import adapter.core.GmsM403Runtime;
        import adapter.packagemanager.GmsPackageTrust;
        import android.content.*;
        import android.os.Binder;
        import android.os.Process;
        import java.util.*;
        public class D2DynamicBroadcasts {
            record Entry(IIntentReceiver receiver,IntentFilter filter,String permission,int user){}
            static final List<Entry> entries=new ArrayList<>();
            private static D2HandleTransport.Registration publication;
            public static void prepare(){publication=()->{};}
            public static int count(){return entries.size();}
    ''' + add + '}'
    files['adapter.packagemanager.M403EProbe'] = 'package adapter.packagemanager;'+PROBE
    return files


def verify(jdk, out, texts, json_sources, scenarios):
    out.mkdir()
    for name, body in fixture_sources(texts).items():
        path = out / (name.replace('.', '/') + '.java')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    classes = out / 'classes'
    compile_job = run(out, 'javac', [jdk/'javac', '-d', classes, *sorted(out.rglob('*.java')), *json_sources])
    if compile_job.returncode:
        sys.stderr.buffer.write(compile_job.stderr)
        return None
    return {scenario: run(out, scenario, [jdk/'java', '-cp', classes, 'adapter.packagemanager.M403EProbe', scenario])
            for scenario in scenarios}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-root', type=Path, default=ROOT)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--selftest-mutations', action='store_true')
    args = parser.parse_args()
    texts = {path: (args.source_root/path).read_text() for path in (PM,DYNAMIC,*WHOLE.values())}
    if mutanchors is not None and mutanchors.only():
        for name, path, old, _, _ in MUTANTS:
            mutanchors.check(name, texts[path], old)
        mutanchors.done(len(MUTANTS))
    jdk = hostreq.jdk_bin(__file__)
    aosp = Path(os.environ.get('AOSP_ROOT', '~/aosp'))
    json_sources = sorted((aosp/'libcore/json/src/main/java/org/json').glob('*.java'))
    if len(json_sources) != 6:
        hostreq.skip(Path(__file__).name, 'AOSP 17 libcore JSON sources required')
    out = args.out.resolve() if args.out else Path(tempfile.mkdtemp(prefix='m403e-'))
    out.mkdir(parents=True, exist_ok=True)
    baseline = verify(jdk, out/'baseline', texts, json_sources, SCENARIOS)
    if baseline is None:
        return 1
    failures = {name: job for name, job in baseline.items() if job.returncode or job.stdout.strip()!=f'PASS {name}'.encode()}
    for name, job in failures.items():
        print(f'{name}: rc={job.returncode}', file=sys.stderr)
        sys.stderr.buffer.write(job.stderr)
    print(f'M403E baseline {len(SCENARIOS)-len(failures)}/{len(SCENARIOS)}')
    if failures:
        return 1
    if not args.selftest_mutations:
        return 0
    killed = 0
    for name, path, old, new, scenario in MUTANTS:
        if texts[path].count(old) != 1:
            raise ValueError(f'{name}: mutation anchor is not unique')
        results = verify(jdk, out/name, {**texts, path:texts[path].replace(old,new,1)}, json_sources, [scenario])
        job = None if results is None else results[scenario]
        good = bool(job and job.returncode == 10 and job.stderr.startswith(f'BEHAVIOR_FAIL {scenario}:'.encode()))
        killed += int(good)
        print(f'{name} {"KILLED" if good else "FAILED"} {scenario} rc={job.returncode if job else "NOCOMPILE"}', flush=True)
    print(f'M403E mutants {killed}/{len(MUTANTS)}')
    return int(killed != len(MUTANTS))


if __name__ == '__main__':
    sys.exit(main())
