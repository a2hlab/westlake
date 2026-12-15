#!/usr/bin/env python3
# host-suite: darwin-safe
"""Run real adapter methods and branches with host platform types for the P27 compatibility helpers."""
import os
from pathlib import Path
import platform
import shutil
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_service_routes_test as routes
from host_task_reuse_finish_test import method_body, find_jdk
try:
    import mutanchors
except ImportError:
    mutanchors = None

BRIDGE = routes.ROOT / routes.BRIDGE
FILES = dict(pm='package-manager/java/PackageManagerAdapter.java',
             supervision='devicepolicy/java/SupervisionManagerAdapter.java')
MUTATIONS = [
    ('M1_installed_modules_null','pm','return java.util.Collections.emptyList();','return null;'),
    ('M2_installed_apps_null','pm','logStub("getInstalledApplications", "");\n        return new android.content.pm.ParceledListSlice<>(java.util.Collections.emptyList());','return null;'),
    ('installed_apps_permission_removed','pm',
     '        enforceInstalledApplicationsPermission(flags, userId);\n', ''),
    ('m403_inventory_path_redaction_removed','pm',
     'apps.add(redactForeignApplicationDataDirs(info.applicationInfo, callerUid, route.d2(), route.m403()));', 'apps.add(info.applicationInfo);'),
    ('installed_apps_privileged_uid_bypass','pm',
     '    private static void enforceInstalledApplicationsPermission(long flags, int userId) {\n'
     '        int uid = android.os.Binder.getCallingUid();',
     '    private static void enforceInstalledApplicationsPermission(long flags, int userId) {\n'
     '        int uid = android.os.Binder.getCallingUid();\n'
     '        if (uid == android.os.Process.ROOT_UID || uid == android.os.Process.SYSTEM_UID) return;'),
    ('installed_apps_missing_authority_granted','pm',
     '            return authority != null\n                    && adapter.appops.AppOpsManagerAdapter.verifyOhPermission',
     '            return authority == null\n                    || adapter.appops.AppOpsManagerAdapter.verifyOhPermission'),
    ('installed_apps_unavailable_verifier_granted','pm',
     '        } catch (RuntimeException | LinkageError unavailable) {\n            return false;',
     '        } catch (RuntimeException | LinkageError unavailable) {\n            return true;'),
    ('installed_apps_pseudo_permission_rejected','pm',
     '            String authority = PermissionMapper.installedApplicationsCrossUserAuthority(mapped);',
     '            if (PermissionMapper.isPseudo(mapped)) return false;\n'
     '            String authority = PermissionMapper.installedApplicationsCrossUserAuthority(mapped);'),
    ('M5_supervision_enabled_true','supervision','requireSameUser(userId);\n        return false;\n    }\n\n    @Override public void setSupervisionEnabledForUser', 'requireSameUser(userId);\n        return true;\n    }\n\n    @Override public void setSupervisionEnabledForUser'),
    ('M6_supervision_setter_noop','supervision','public void setSupervisionEnabledForUser(int userId, boolean enabled) {\n        throw new SecurityException("Supervision change unsupported");','public void setSupervisionEnabledForUser(int userId, boolean enabled) {'),
    ('M9_gles_first_not_last','pm','features.add(gles);','features.add(0, gles);'),
    ('M10_unbacked_feature_claimed','pm','if (queryFeature(name)) {','if (name != null) {'),
    ('camera_service_as_capability','pm',
     'boolean supported = Boolean.TRUE.equals(adapter.camera.CameraFeatures.has(name));',
     'boolean supported = hasSa(3008) || Boolean.TRUE.equals(adapter.camera.CameraFeatures.has(name));'),
    ('supervision_cross_user_read','supervision',
     'if (UserHandle.getUserId(Binder.getCallingUid()) != userId) {', 'if (false) {'),
    ('supervision_non_system_approval','supervision',
     'querySupervisionApprovalActivities(int userId) {\n        requireSystemCaller();',
     'querySupervisionApprovalActivities(int userId) {'),
    ('supervision_recovery_write_silently_discarded','supervision',
     'throw new SecurityException("Supervision recovery write unsupported");',
     'requireSystemCaller();\n        AdapterLog.partial(TAG, "setSupervisionRecoveryInfo unsupported");'),
    ('supervision_listener_cross_user_guard_removed','supervision',
     'registerSupervisionListener(int userId, ISupervisionListener listener) {\n        requireSameUser(userId);',
     'registerSupervisionListener(int userId, ISupervisionListener listener) {'),
]


def declarations(source, *names):
    return '\n'.join((m := re.search(r'^    (?:public|private|static) [^\n]+\b' + name + r'\(', source, re.M)).group()
                     + source[m.end():source.index('{', m.end())+1] + method_body(source[m.start():], m.group()) + '}'
                     for name in names)


def model(s):
    return JAVA.replace('/*PM*/', declarations(s['pm'], 'getInstalledModules',
        'getInstalledApplications', 'redactForeignApplicationDataDirs', 'enforceInstalledApplicationsPermission',
        'holdsInstalledApplicationsPermission', 'getPersistentApplications', 'hasSystemFeature',
        'queryFeature', 'getSystemAvailableFeatures'))


JAVA = r'''
import java.util.*;
import android.app.supervision.*;
import android.content.pm.*;
import android.os.Binder;
import adapter.core.AdapterLog;
import adapter.devicepolicy.SupervisionManagerAdapter;
class Delta {
    static final String TAG = "test";
    static void logStub(String name,String detail) {}
    static void logBridged(String name,String detail) {}
    static boolean hasSa(int id) { return id == 3008; }
    static String ohParam(String key) { return ""; }
    static final List<String> CAMERA_FEATURES = List.of(
        "android.hardware.camera", "android.hardware.camera.any", "android.hardware.camera.front",
        "android.hardware.camera.external", "android.hardware.camera.autofocus", "android.hardware.camera.flash");
    /*PM*/

    final List<PackageInfo> installed = new ArrayList<>();
    int inventoryQueries;
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {}
    static PackageReadRoute packageReadRoute() {
        boolean vis = adapter.core.GmsM403Flags.visibility();
        return new PackageReadRoute(vis, vis, false, vis, false);
    }
    ParceledListSlice<PackageInfo> getInstalledPackages(long flags, int userId, PackageReadRoute route) {
        return getInstalledPackages(flags, userId);
    }
    ParceledListSlice<PackageInfo> getInstalledPackages(long flags, int userId) {
        inventoryQueries++;
        return new ParceledListSlice<>(installed);
    }

    static PackageInfo inventoryEntry(int uid, String path) {
        PackageInfo entry = new PackageInfo();
        entry.applicationInfo = new ApplicationInfo();
        entry.applicationInfo.uid = uid;
        entry.applicationInfo.dataDir = path;
        entry.applicationInfo.credentialProtectedDataDir = path + "/ce";
        entry.applicationInfo.deviceProtectedDataDir = path + "/de";
        return entry;
    }

    static void need(boolean ok,String label) {
        if (!ok) throw new AssertionError(label);
    }

    interface CheckedCall { void run() throws Exception; }

    static void denied(CheckedCall invocation, String label) throws Exception {
        try { invocation.run(); } catch (SecurityException expected) { return; }
        need(false,label);
    }

    void verifyCameraFeatures(String scenario, Set<String> expected) throws Exception {
        var features=(List<FeatureInfo>) getSystemAvailableFeatures().getList();
        for (String name : CAMERA_FEATURES) {
            boolean listed=features.stream().anyMatch(feature->name.equals(feature.name));
            need(hasSystemFeature(name,0)==listed,scenario + ": APIs disagree for " + name);
            need(listed==expected.contains(name),scenario + ": wrong capability for " + name);
        }
    }

    private static native void selectToken(int token);
    private static native int tokenChecks();
    private static native void unregisterTokenVerifier();

    void verifyInstalledApplications() throws Exception {
        final long anyUser = UserQueryPolicy.MATCH_ANY_USER;
        final String oh = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS";
        for (String requested : List.of(UserQueryPolicy.INTERACT_ACROSS_USERS,
                UserQueryPolicy.INTERACT_ACROSS_USERS_FULL)) {
            String mapped = PermissionMapper.mapToOH(requested);
            need(PermissionMapper.isPseudo(mapped), "ordinary mapper produces synthetic name");
            need(oh.equals(PermissionMapper.installedApplicationsCrossUserAuthority(mapped)),
                "scoped permission resolves to the OH BMS authority");
        }
        Binder.callingUid = android.os.Process.myUid();
        android.app.ActivityThread.boundUid = Binder.callingUid;
        selectToken(11);
        var own = getInstalledApplications(0, 10);
        need(own != null && own.getList().isEmpty(), "same-user empty inventory");
        need(tokenChecks() == 0, "same-user inventory needs no cross-user grant");
        denied(() -> getInstalledApplications(anyUser, 10), "same-user MATCH_ANY_USER without permission");
        denied(() -> getInstalledApplications(0, 0), "cross-user without permission");
        denied(() -> getInstalledApplications(0, 11), "unknown user without permission");
        selectToken(0);
        denied(() -> getInstalledApplications(0, 0), "unknown token is not a grant");
        need(tokenChecks() == 0, "no token reaches the OH verifier");

        selectToken(12);
        try {
            need(getInstalledApplications(0, 0).getList().isEmpty(), "cross-user empty inventory");
            need(getInstalledApplications(anyUser, 10).getList().isEmpty(), "MATCH_ANY_USER empty inventory");
        } catch (SecurityException rejected) {
            throw new AssertionError("test token holds the OH cross-account permission", rejected);
        }
        need(tokenChecks() == 2, "both queries used the production token verifier once");
        android.app.ActivityThread.boundUid = -1;
        denied(() -> getInstalledApplications(0, 10), "unbound application does not confirm the calling user");
        android.app.ActivityThread.boundUid = Binder.callingUid + 1;
        denied(() -> getInstalledApplications(0, 10), "bound UID differs from calling UID");
        Binder.callingUid++;
        denied(() -> getInstalledApplications(0, 10), "foreign UID in own user does not confirm caller identity");
        denied(() -> getInstalledApplications(0, 0), "foreign caller cannot inherit the self token");
        need(tokenChecks() == 2, "unverified callers never queried the self token");
        selectToken(11);
        for (int uid : new int[]{android.os.Process.ROOT_UID, android.os.Process.SYSTEM_UID}) {
            Binder.callingUid = uid;
            denied(() -> getInstalledApplications(anyUser, 10), "UID " + uid + " has no cross-user grant");
        }

        Binder.callingUid = android.os.Process.myUid();
        selectToken(12);
        unregisterTokenVerifier();
        denied(() -> getInstalledApplications(anyUser, 10), "native verification entry unavailable");
        need(tokenChecks() == 0, "unavailable native entry did not call OH");
    }

    void verifyM403InstalledApplications() throws Exception {
        int uid = android.os.Process.myUid();
        Binder.callingUid = uid;
        android.app.ActivityThread.boundUid = uid;
        installed.add(inventoryEntry(uid, "/self"));
        PackageInfo other = inventoryEntry(uid + 1, "/other");
        installed.add(other);
        need(getInstalledApplications(0, 10).getList().isEmpty() && inventoryQueries == 0,
                "visibility off stays empty without consulting the catalogue");

        adapter.core.GmsM403Flags.enabled = true;
        Binder.callingUid = uid + 1;
        denied(() -> getInstalledApplications(0, 10), "foreign caller cannot query the M4-03 catalogue");
        need(inventoryQueries == 0, "permission checked before the catalogue");
        Binder.callingUid = uid;

        need(!adapter.core.GmsD2Feature.enabled(), "production D2 flag is off");
        var apps = (List<ApplicationInfo>) getInstalledApplications(0, 10).getList();
        need(inventoryQueries == 1 && apps.size() == 2, "admitted M4-03 catalogue read once");
        need("/self".equals(apps.get(0).dataDir), "self paths preserved");
        need(apps.get(1).dataDir == null && apps.get(1).credentialProtectedDataDir == null
                && apps.get(1).deviceProtectedDataDir == null, "foreign data paths redacted");
        need("/other".equals(other.applicationInfo.dataDir), "original metadata unchanged");
    }

    void verifyMissingAuthority() throws Exception {
        Binder.callingUid = android.os.Process.myUid();
        selectToken(12);
        denied(() -> getInstalledApplications(0, 0), "unconfirmed OH authority cannot authorize inventory");
        need(tokenChecks() == 0, "no OH check without a resolved authority");
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        Delta d=new Delta();
        if (args.length > 1 && args[1].equals("missing-authority")) {
            d.verifyMissingAuthority();
            return;
        }
        need(d.getInstalledModules(0)!=null && d.getInstalledModules(0).isEmpty(),"modules");
        d.verifyInstalledApplications();
        d.verifyM403InstalledApplications();
        need(d.getPersistentApplications(0)!=null && d.getPersistentApplications(0).getList().isEmpty(),"persistent");
        need(hasSa(3008),"fixture camera service present");
        d.verifyCameraFeatures("ability unreadable", Set.of());
        adapter.camera.CameraFeatures.profile=Set.of();
        d.verifyCameraFeatures("ability false despite SA 3008", Set.of());
        adapter.camera.CameraFeatures.profile=Set.of("android.hardware.camera","android.hardware.camera.any");
        d.verifyCameraFeatures("rear camera", adapter.camera.CameraFeatures.profile);
        adapter.camera.CameraFeatures.profile=Set.of("android.hardware.camera.front","android.hardware.camera.any");
        d.verifyCameraFeatures("front-only camera", adapter.camera.CameraFeatures.profile);
        var f=(List<FeatureInfo>) d.getSystemAvailableFeatures().getList();
        var last=f.get(f.size()-1);
        android.os.SystemProperties.value=0x30000;
        var alternate=(List<FeatureInfo>) d.getSystemAvailableFeatures().getList();
        need(alternate.get(alternate.size()-1).reqGlEsVersion==0x30000,"different GLES property");
        android.os.SystemProperties.value=null;
        var missing=(List<FeatureInfo>) d.getSystemAvailableFeatures().getList();
        need(missing.get(missing.size()-1).reqGlEsVersion==0,"missing GLES property");
        need(last.name==null && last.reqGlEsVersion==0x30001,"GLES last/property");
        need(f.stream().limit(f.size()-1).allMatch(x->x.name!=null && queryFeature(x.name))
              && f.stream().anyMatch(x->"android.hardware.camera.front".equals(x.name))
              && f.stream().noneMatch(x->"android.hardware.camera".equals(x.name)),"backed features");
        var s=SupervisionManagerAdapter.getInstance();
        need(s instanceof ISupervisionManager.Stub && s==SupervisionManagerAdapter.getInstance(),"singleton");
        android.os.Binder.callingUid=1010123;
        need(!s.isSupervisionEnabledForUser(10) && s.getActiveSupervisionAppPackage(10)==null,
            "same-user app compatibility");
        denied(()->s.isSupervisionEnabledForUser(0), "user-10 app cannot check user 0");
        denied(()->s.getActiveSupervisionAppPackage(0), "cross-user active package");
        denied(()->s.createConfirmSupervisionCredentialsIntent(10), "confirm credentials");
        denied(()->s.hasSupervisionCredentials(), "has credentials");
        denied(()->s.getSupervisionRecoveryInfo(), "read recovery info");
        denied(()->s.shouldAllowBypassingSupervisionRoleQualification(), "read bypass policy");
        denied(()->s.getPolicies(10), "read policies");
        denied(()->s.getUsersThatRequirePlatformCredential(), "read users with credentials");
        denied(()->s.querySupervisionApprovalActivities(10), "non-system approval query");
        denied(()->s.canLaunchPinRecovery(10), "non-system PIN recovery query");
        denied(()->s.hasValidRecoveryMethod(10), "non-system recovery method query");
        denied(()->s.setSupervisionEnabledForUser(10,true), "write supervision enabled");
        denied(()->s.setPolicy(10,null), "write policy");
        denied(()->s.setShouldAllowBypassingSupervisionRoleQualification(true), "write role bypass");
        denied(()->s.setSupervisionRecoveryInfo(null), "non-system write recovery info");
        var listener=new ISupervisionListener();
        denied(()->s.registerSupervisionListener(0,listener), "non-null cross-user listener");
        denied(()->s.registerSupervisionListener(0,null), "null cross-user listener");
        s.registerSupervisionListener(10,listener);
        s.unregisterSupervisionListener(listener);
        android.os.Binder.callingUid=android.os.Process.SYSTEM_UID;
        need(s.querySupervisionApprovalActivities(0).isEmpty(), "system approval query");
        need(!s.canLaunchPinRecovery(0) && !s.hasValidRecoveryMethod(0), "system recovery defaults");
        denied(()->s.querySupervisionApprovalActivities(10), "system cross-user approval query unsupported");
        var recoveryInfo=new SupervisionRecoveryInfo("parent@example.org","example",
            SupervisionRecoveryInfo.STATE_VERIFIED,null);
        denied(()->s.setSupervisionRecoveryInfo(recoveryInfo), "system non-null recovery write");
        need(AdapterLog.oneway==2 && !s.isSupervisionEnabledForUser(0),"oneway diagnosis");
    }
}
'''

STUBS = {
    'android.os.Binder': 'public static int callingUid; public static int getCallingUid(){return callingUid;}',
    'android.os.Process': 'public static final int SYSTEM_UID=1000, ROOT_UID=0; '
        'public static int myUid(){return 1010123;}',
    'android.content.pm.PackageManager': 'public static final int PERMISSION_GRANTED=0;',
    'android.content.pm.ApplicationInfo': 'public int uid; public String packageName, dataDir, credentialProtectedDataDir, deviceProtectedDataDir; '
        'public ApplicationInfo() {} public ApplicationInfo(ApplicationInfo other) { uid=other.uid; '
        'packageName=other.packageName; dataDir=other.dataDir; credentialProtectedDataDir=other.credentialProtectedDataDir; '
        'deviceProtectedDataDir=other.deviceProtectedDataDir; }',
    'android.content.pm.PackageInfo': 'public ApplicationInfo applicationInfo;',
    'adapter.packagemanager.GmsPackageTrust': 'public static boolean signedCore(String name, int uid){return false;}public static boolean signedCore(String name, int uid, boolean m403){return false;}',
    'adapter.core.GmsM403Flags': 'public static boolean enabled; public static boolean visibility(){return enabled;}',
    'android.app.Application': 'public android.content.pm.ApplicationInfo getApplicationInfo(){'
        'var result=new android.content.pm.ApplicationInfo(); result.uid=ActivityThread.boundUid; return result;}',
    'android.app.ActivityThread': 'public static int boundUid=-1; '
        'public static Application currentApplication(){return boundUid<0?null:new Application();}',
    'android.os.UserHandle': 'public static int getUserId(int uid){return uid/100000;}',
    'android.os.PersistableBundle': '',
    'android.app.supervision.SupervisionRecoveryInfo': 'public static final int STATE_VERIFIED=1; '
        'public SupervisionRecoveryInfo(String name,String type,int state,android.os.PersistableBundle data){}',
    'android.content.pm.FeatureInfo': 'public static final int GL_ES_VERSION_UNDEFINED=0; public String name; public int reqGlEsVersion;',
    'android.os.SystemProperties': 'public static Integer value=0x30001; public static int getInt(String key,int fallback){return key.equals("ro.opengles.version") && value!=null?value:fallback;} public static boolean getBoolean(String key,boolean fallback){return fallback;}',
    'adapter.camera.CameraFeatures': 'public static java.util.Set<String> profile; public static Boolean has(String s){'
        'return profile == null ? null : profile.contains(s);}',
    'adapter.core.AdapterLog': 'public static int oneway; public static void partial(String t,String s){if(t.equals("OH_Supervision"))oneway++;}'
        + ''.join('public static void '+m+'(String t,String s){}' for m in ('i','d','bridged')),
}
for name in ('android.content.Intent','android.content.pm.ResolveInfo','android.content.pm.UserInfo',
             'android.content.pm.ModuleInfo','android.app.supervision.ISupervisionListener',
             'android.app.supervision.Policy'):
    STUBS[name] = ''


def checked(argv, root):
    print('argv:', repr(list(map(str, argv))), flush=True)
    result = subprocess.run(argv, cwd=root, text=True, capture_output=True, timeout=90)
    print(result.stdout, end='')
    print(result.stderr, end='', file=sys.stderr)
    print('rc:', result.returncode, flush=True)
    return result


TOKEN_HEADER = r'''
#pragma once
#include <cstdint>
#include <string>
#include <vector>

extern uint32_t selectedToken;
extern int permissionChecks;
inline uint32_t GetSelfTokenID() { return selectedToken; }

namespace OHOS::Security::AccessToken {
using AccessTokenID = uint32_t;
inline constexpr int TOKEN_HAP = 1, PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1;
class AccessTokenKit {
public:
    static AccessTokenID GetHapTokenID(int, const std::string&, int) { return 0; }
    static int GetTokenTypeFlag(AccessTokenID) { return TOKEN_HAP; }
    static int VerifyAccessToken(AccessTokenID token, const std::string& permission) {
        ++permissionChecks;
        return token == 12 && permission == "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS"
            ? PERMISSION_GRANTED : PERMISSION_DENIED;
    }
    static int VerifyAccessToken(AccessTokenID, const std::vector<std::string>&,
                                 std::vector<int32_t>&, bool) { return -1; }
};
class PrivacyKit {
public:
    static void AddPermissionUsedRecord(AccessTokenID, const std::string&, int, int) {}
    static void StartUsingPermission(AccessTokenID, const std::string&) {}
    static void StopUsingPermission(AccessTokenID, const std::string&) {}
};
}
'''

TOKEN_FIXTURE = r'''
#include <jni.h>
#include "accesstoken_kit.h"

uint32_t selectedToken = 0;
int permissionChecks = 0;
int register_AppOpsManagerAdapter(JNIEnv*);

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM* vm, void*) {
    JNIEnv* env = nullptr;
    if (vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) != JNI_OK
            || register_AppOpsManagerAdapter(env) != JNI_OK) return JNI_ERR;
    return JNI_VERSION_1_6;
}
extern "C" JNIEXPORT void JNICALL
Java_adapter_packagemanager_Delta_selectToken(JNIEnv*, jclass, jint token) {
    selectedToken = static_cast<uint32_t>(token);
    permissionChecks = 0;
}
extern "C" JNIEXPORT jint JNICALL
Java_adapter_packagemanager_Delta_tokenChecks(JNIEnv*, jclass) {
    return permissionChecks;
}
extern "C" JNIEXPORT void JNICALL
Java_adapter_packagemanager_Delta_unregisterTokenVerifier(JNIEnv* env, jclass) {
    jclass verifier = env->FindClass("adapter/appops/AppOpsManagerAdapter");
    if (verifier && env->UnregisterNatives(verifier) != JNI_OK && !env->ExceptionCheck()) {
        env->ThrowNew(env->FindClass("java/lang/AssertionError"), "fixture could not unregister the verifier");
    }
}
'''


def compile_token_fixture(root, jdk):
    # Bind the platform library boundary only. The registered JNI verifier is the real production TU.
    (root / 'hilog').mkdir()
    (root / 'hilog/log.h').touch()
    (root / 'accesstoken_kit.h').write_text(TOKEN_HEADER)
    for name in ('privacy_kit.h', 'token_setproc.h'):
        (root / name).write_text('#include "accesstoken_kit.h"\n')
    (root / 'oh_adapter_log.h').write_text('#define LOGE(...)\n#define LOGI(...)\n')
    fixture = root / 'token.cpp'
    fixture.write_text(TOKEN_FIXTURE)
    darwin = platform.system() == 'Darwin'
    include = (jdk / 'javac').resolve().parent.parent / 'include'
    lib = root / ('token.dylib' if darwin else 'token.so')
    cxx = os.environ.get('CXX') or shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        raise RuntimeError('host requires C++ compiler for the production token verifier')
    native = BRIDGE / 'appops/jni/oh_access_token_client.cpp'
    # A test-only symbol name prevents the JVM from finding a fallback after unregistering.
    argv = [cxx, '-std=c++17', '-fPIC', '-dynamiclib' if darwin else '-shared',
            '-DJava_adapter_appops_AppOpsManagerAdapter_nativeVerifyAccessToken=DeltaRegisteredTokenVerifier',
            '-I', root, '-I', include, '-I', include / ('darwin' if darwin else 'linux'),
            native, fixture, '-o', lib]
    if checked(argv, root).returncode:
        raise RuntimeError('token verifier compile failed')
    return lib


def run(s, jdk, aidl, native, missing_authority=False):
    with tempfile.TemporaryDirectory(prefix='p27-delta-pr1.') as td:
        root = Path(td)
        def write(name, text):
            path = root / (name.replace('.', '/') + '.java')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        for fqcn, body in STUBS.items():
            pkg, cls = fqcn.rsplit('.', 1)
            write(fqcn, f'package {pkg}; public class {cls} {{ {body} }}')
        write('android.content.pm.ParceledListSlice', 'package android.content.pm; public class ParceledListSlice<T> '
              '{ private final java.util.List<T> list; public ParceledListSlice(java.util.List<T> l){list=l;} '
              'public java.util.List<T> getList(){return list;} }')
        write('android.os.RemoteException', 'package android.os; public class RemoteException extends Exception {}')
        write('android.app.supervision.ISupervisionManager', aidl)
        write('adapter.devicepolicy.SupervisionManagerAdapter', s['supervision'])
        write('adapter.core.GmsD2Feature', (BRIDGE / 'core/java/GmsD2Feature.java').read_text())
        policy = (BRIDGE / 'package-manager/java/UserQueryPolicy.java').read_text()
        write('adapter.packagemanager.UserQueryPolicy', policy)
        mapper = (BRIDGE / 'package-manager/java/PermissionMapper.java').read_text()
        if missing_authority:
            authority = 'return "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS";'
            if mapper.count(authority) != 1:
                raise RuntimeError('expected exactly one cross-account authority at the injection point')
            mapper = mapper.replace(authority, 'return null;')
        write('adapter.packagemanager.PermissionMapper', mapper)
        appops = (BRIDGE / 'appops/java/AppOpsManagerAdapter.java').read_text()
        natives = '\n'.join(re.findall(r'(?m)^    private static native [^\n]+;', appops))
        write('adapter.appops.AppOpsManagerAdapter', 'package adapter.appops; public class AppOpsManagerAdapter {\n'
              + declarations(appops, 'verifyOhPermission') + '\n' + natives + '\n}')
        write('adapter.packagemanager.Delta', 'package adapter.packagemanager;\n' + model(s))
        if checked([jdk/'javac', '--release', '17', *sorted(root.rglob('*.java'))], root).returncode:
            raise RuntimeError('fixture compile failed')
        argv = [jdk/'java', '-cp', root, 'adapter.packagemanager.Delta', native]
        if missing_authority:
            argv.append('missing-authority')
        return checked(argv, root)


def run_inventory_cases(s, jdk, aidl, native):
    result = run(s, jdk, aidl, native)
    if result.returncode:
        return result
    return run(s, jdk, aidl, native, missing_authority=True)


def main():
    if mutanchors is None:
        raise RuntimeError('host requires tool/tests/mutanchors.py')
    texts = {key: (BRIDGE/path).read_text() for key,path in FILES.items()}
    mutants = {name: dict(texts, **{key: texts[key].replace(before, after, 1)})
               for name,key,before,after in MUTATIONS if mutanchors.check(name,texts[key],before)}
    if mutanchors.only():
        mutanchors.done(len(MUTATIONS))
    aosp, jdk = routes.aosp_root(), find_jdk()
    if not aosp or not jdk:
        raise RuntimeError('host requires AOSP 17 source and JDK')
    source = (aosp/'frameworks/base/core/java/android/app/supervision/ISupervisionManager.aidl').read_text()
    imports = '\n'.join(re.findall(r'^import (?!android.os.Bundle).*;', source, re.M))
    # The route fixture generator handles AIDL declaration syntax. Erase no signatures.
    source = re.sub(r'(?m)^\s*@JavaPassthrough[^\n]*', '', source)
    aidl, names = routes.aidl_interface(re.sub(r'List<(\w+)>', r'List__\1', source))
    aidl = re.sub(r'List__(\w+)', r'java.util.List<\1>', aidl)
    aidl = aidl.replace('public interface', imports+'\npublic interface', 1)
    if len(names) != 17 or len(mutants) != len(MUTATIONS):
        raise RuntimeError(f'expected 17 AIDL methods and {len(MUTATIONS)} mutation anchors: {names}, {list(mutants)}')
    with tempfile.TemporaryDirectory(prefix='p27-delta-token.') as td:
        native = compile_token_fixture(Path(td), jdk)
        if run_inventory_cases(texts, jdk, aidl, native).returncode:
            return 1
        if '--selftest-mutations' in sys.argv:
            for name, mutant in mutants.items():
                result = run_inventory_cases(mutant, jdk, aidl, native)
                if result.returncode != 1 or 'java.lang.AssertionError:' not in result.stderr:
                    print('MUTATION SURVIVED', name)
                    return 1
                print('MUTATION KILLED', name)
    print('host_p27_delta_pr1_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
