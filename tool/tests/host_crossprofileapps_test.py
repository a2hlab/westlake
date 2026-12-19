#!/usr/bin/env python3
"""Compile the real CrossProfileApps adapter with the pinned AOSP Binder signatures."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
ADAPTER = BRIDGE / 'crossprofile/java/CrossProfileAppsAdapter.java'
AIDL = 'frameworks/base/core/java/android/content/pm/ICrossProfileApps.aidl'

TYPES = {
    'android.app.ActivityThread': 'class ActivityThread {'
        ' public static String currentPackageName() { return "own"; } }',
    'android.app.IApplicationThread': 'interface IApplicationThread {}',
    'android.content.ComponentName': 'record ComponentName(String name) {'
        ' public String getPackageName() { return name; } }',
    'android.content.Intent': '''class Intent {
        public android.content.ComponentName component;
        public String pkg, type;
        public Intent() {}
        public Intent(Intent other) { component = other.component; pkg = other.pkg; type = other.type; }
        public ComponentName getComponent() { return component; }
        public String getType() { return type; }
        public Intent setPackage(String name) { pkg = name; return this; }
    }''',
    'android.content.pm.PackageManager': 'class PackageManager {'
        ' public static final int MATCH_DIRECT_BOOT_AWARE = 1, MATCH_DIRECT_BOOT_UNAWARE = 2; }',
    'android.os.Bundle': 'class Bundle {}',
    'android.os.IBinder': 'interface IBinder {}',
    'android.os.RemoteException': 'class RemoteException extends Exception {}',
    'android.os.UserHandle': 'class UserHandle { public static int myUserId() { return 200; } }',
    'adapter.core.AdapterLog': with_routed('class AdapterLog { public static void partial(String tag, String text) {} }'),
    'adapter.packagemanager.PackageManagerAdapter': '''class PackageManagerAdapter {
        public static boolean resolves = true;
        public static int calls, user;
        public static long flags;
        public static android.content.Intent intent;
        public static String type;
        public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
        public PackageManagerAdapter queryIntentActivities(android.content.Intent target,
                String resolvedType, long matchFlags, int userId) {
            calls++; intent = target; type = resolvedType; flags = matchFlags; user = userId;
            return this;
        }
        public java.util.List<String> getList() {
            return resolves ? java.util.List.of("activity") : java.util.List.of();
        }
    }''',
    'adapter.activity.ActivityTaskManagerAdapter': '''class ActivityTaskManagerAdapter {
        public static int calls, user, request, flags;
        public static android.content.Intent intent;
        public static String pkg, feature, type;
        public static android.app.IApplicationThread app;
        public static android.os.IBinder result;
        public static android.os.Bundle bundle;
        public static ActivityTaskManagerAdapter getInstance() { return new ActivityTaskManagerAdapter(); }
        public int startActivityAsUser(android.app.IApplicationThread caller, String callingPackage,
                String featureId, android.content.Intent target, String resolvedType,
                android.os.IBinder token, String who, int requestCode, int startFlags,
                Object profilerInfo, android.os.Bundle options, int userId) {
            calls++; app = caller; pkg = callingPackage; feature = featureId; intent = target;
            type = resolvedType; result = token; request = requestCode; flags = startFlags;
            bundle = options; user = userId;
            return 0;
        }
    }''',
}

HARNESS = r'''
import adapter.activity.ActivityTaskManagerAdapter;
import adapter.core.AdapterLog;
import adapter.crossprofile.CrossProfileAppsAdapter;
import adapter.packagemanager.PackageManagerAdapter;
import android.app.IApplicationThread;
import android.content.ComponentName;
import android.content.Intent;
import android.os.Bundle;
import android.os.IBinder;
import java.util.List;

public class Main {
    private static int passed;
    interface Action { void run() throws Exception; }

    private static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    private static void rejects(Class<? extends Exception> kind, String text, Action call) {
        Exception error = null;
        try { call.run(); } catch (Exception e) { error = e; }
        check(error != null && error.getClass() == kind
                && (text == null || error.getMessage().contains(text)), "unexpected exception: " + error);
    }

    public static void main(String[] args) throws Exception {
        var service = CrossProfileAppsAdapter.getInstance();
        check(service == CrossProfileAppsAdapter.getInstance(), "same Binder");
        var targets = service.getTargetUserProfiles("own");
        check(targets != null && targets.isEmpty(), "empty targets");
        targets.add(null);
        check(service.getTargetUserProfiles("own").isEmpty(), "fresh targets");
        check(AdapterLog.routedLines.equals(List.of("crossprofileapps.getTargetUserProfiles[DEFAULT] result=list(0) owner=BOUND_PACKAGE")), "one gate line: " + AdapterLog.routedLines);
        // A rejected caller logs nothing: the line follows the passed ownership check.
        AdapterLog.routedReset();
        rejects(SecurityException.class, "does not belong", () -> service.getTargetUserProfiles("other"));
        check(AdapterLog.routedLines.isEmpty(), "no gate line for a rejected caller");
        service.getTargetUserProfiles("own");
        check(AdapterLog.routedLines.equals(List.of("crossprofileapps.getTargetUserProfiles[DEFAULT] result=list(0) owner=BOUND_PACKAGE")), "gate line after the check: " + AdapterLog.routedLines);
        check(!service.canInteractAcrossProfiles("own"), "interaction not available");
        check(!service.canRequestInteractAcrossProfiles("own"), "request not available");
        check(!service.canConfigureInteractAcrossProfiles(200, "own"), "configuration not available");
        check(!service.canUserAttemptToConfigureInteractAcrossProfiles(100, "other"), "no other profile");
        rejects(SecurityException.class, "does not belong", () -> service.getTargetUserProfiles("other"));
        rejects(SecurityException.class, "does not belong", () -> service.canInteractAcrossProfiles("other"));
        rejects(SecurityException.class, "does not belong", () -> service.canRequestInteractAcrossProfiles("other"));
        rejects(NullPointerException.class, null, () -> service.getTargetUserProfiles(null));

        var app = new IApplicationThread() {};
        var token = new IBinder() {};
        var options = new Bundle();
        var own = new ComponentName("own");
        var intent = new Intent();
        intent.component = own;
        intent.type = "text/plain";
        rejects(SecurityException.class, "unrelated user", () -> service.startActivityAsUser(
                app, "own", "feature", own, 200, true, token, options));
        rejects(NullPointerException.class, "Component", () -> service.startActivityAsUserByIntent(
                app, "own", "feature", new Intent(), 200, token, options));
        rejects(SecurityException.class, "does not belong", () -> service.startActivityAsUserByIntent(
                app, "other", "feature", intent, 200, token, options));
        rejects(SecurityException.class, "unrelated user", () -> service.startActivityAsUserByIntent(
                app, "own", "feature", intent, 100, token, options));
        intent.component = new ComponentName("other");
        rejects(SecurityException.class, "other package", () -> service.startActivityAsUserByIntent(
                app, "own", "feature", intent, 200, token, options));
        check(PackageManagerAdapter.calls == 0 && ActivityTaskManagerAdapter.calls == 0, "reject before forwarding");
        intent.component = own;
        PackageManagerAdapter.resolves = false;
        rejects(SecurityException.class, "cannot handle intent", () -> service.startActivityAsUserByIntent(
                app, "own", "feature", intent, 200, token, options));
        check(ActivityTaskManagerAdapter.calls == 0, "unresolved target not started");
        PackageManagerAdapter.resolves = true;
        service.startActivityAsUserByIntent(app, "own", "feature", intent, 200, token, options);
        check(PackageManagerAdapter.calls == 2 && PackageManagerAdapter.flags == 3
                && PackageManagerAdapter.user == 200 && "text/plain".equals(PackageManagerAdapter.type), "resolution");
        check(ActivityTaskManagerAdapter.calls == 1 && ActivityTaskManagerAdapter.user == 200
                && ActivityTaskManagerAdapter.app == app && ActivityTaskManagerAdapter.result == token
                && ActivityTaskManagerAdapter.bundle == options && ActivityTaskManagerAdapter.request == -1
                && ActivityTaskManagerAdapter.flags == 0 && "own".equals(ActivityTaskManagerAdapter.pkg)
                && "feature".equals(ActivityTaskManagerAdapter.feature)
                && "text/plain".equals(ActivityTaskManagerAdapter.type), "forward launch details");
        check(ActivityTaskManagerAdapter.intent == PackageManagerAdapter.intent
                && ActivityTaskManagerAdapter.intent != intent && intent.pkg == null
                && ActivityTaskManagerAdapter.intent.component == own
                && "own".equals(ActivityTaskManagerAdapter.intent.pkg), "forward the resolved copy");
        String denied = "INTERACT_ACROSS_USERS";
        rejects(SecurityException.class, denied, () -> service.setInteractAcrossProfilesAppOp(200, "own", 0));
        rejects(SecurityException.class, denied, () -> service.clearInteractAcrossProfilesAppOps(200));
        rejects(SecurityException.class, denied, () -> service.resetInteractAcrossProfilesAppOps(200, List.of("own")));
        try {
            service.resetInteractAcrossProfilesAppOps(200, List.of());
        } catch (SecurityException e) {
            throw new AssertionError("empty reset must succeed", e);
        }
        check(ActivityTaskManagerAdapter.calls == 1, "empty reset does not dispatch");
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTATIONS = [
    ('null targets', 'return profiles;', 'return null;'),
    ('missing caller check', '!callingPackage.equals(ActivityThread.currentPackageName())', 'false'),
    ('wrong target user allowed', 'UserHandle.myUserId() != userId', 'false'),
    ('other package allowed', '!callingPackage.equals(component.getPackageName())', 'false'),
    ('ignore resolution result', 'MATCH_FLAGS, userId).getList().isEmpty())',
     'MATCH_FLAGS, userId).getList().isEmpty() && false)'),
    ('discard activity token', 'resolvedType, callingActivity, null, -1', 'resolvedType, null, null, -1'),
    ('empty reset is denied', '!packageNames.isEmpty()', 'true'),
    ('missing set permission', 'int newMode) {\n        throw appOpMutationDenied();', 'int newMode) {\n        return;'),
    ('log before the ownership check', 'enforceCallingPackage(callingPackage);\n        List<UserHandle> profiles = new ArrayList<>();',
     'List<UserHandle> profiles = new ArrayList<>();\n        AdapterLog.Routed early = AdapterLog.routedFirst(ROUTED_TARGET_PROFILES);\n'
     '        if (early != null) early.size(AdapterLog.RoutedField.RESULT, "list", 0)'
     '.token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();\n        enforceCallingPackage(callingPackage);'),
    ('log a different result', '.size(AdapterLog.RoutedField.RESULT, "list", profiles.size())',
     '.size(AdapterLog.RoutedField.RESULT, "list", 1)'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + declaration)


def run(jdk, binder, adapter):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in TYPES.items():
            write(root, name, 'public ' + declaration)
        write(root, 'android.content.pm.ICrossProfileApps', binder)
        write(root, 'Main', HARNESS)
        path = root / 'CrossProfileAppsAdapter.java'
        path.write_text(adapter)
        subprocess.run([jdk / 'javac', '-d', root, *root.rglob('*.java')], check=True)
        return subprocess.run([jdk / 'java', '-cp', root, 'Main'], capture_output=True, text=True)


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def main():
    candidates = (Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp')),
                  Path('~/aosp'))
    aosp = next((p for p in candidates if (p / AIDL).is_file()), None)
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    aidl = re.sub(r'/\*.*?\*/|//[^\n]*', '', (aosp / AIDL).read_text(), flags=re.S)
    methods = re.sub(r'\bin\s+', '', aidl[aidl.index('{') + 1:aidl.rindex('}')])
    methods = methods.replace(');', ') throws android.os.RemoteException;')
    # AIDL provides IBinder implicitly and can contain unused imports (e.g. Rect).
    imports = [name for name in re.findall(r'^import ([^;]+);', aidl, re.M)
               if re.search(r'\b' + re.escape(name.rsplit('.', 1)[1]) + r'\b', methods)]
    imports += ['android.os.IBinder', 'java.util.List']
    binder = (''.join(f'import {name};\n' for name in imports)
              + 'public interface ICrossProfileApps {\n'
              + '    abstract class Stub implements ICrossProfileApps {}\n' + methods + '}\n')
    route = (BRIDGE / 'core/java/OHServiceManager.java').read_text()
    if not re.search(r'case "crossprofileapps":\s+return getAdapterBinder\('
                     r'"adapter\.crossprofile\.CrossProfileAppsAdapter"\);', route):
        print('FAIL crossprofileapps Binder route missing')
        return 1
    adapter = ADAPTER.read_text()
    result = run(jdk, binder, adapter)
    if result.returncode:
        print(result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTATIONS:
            if adapter.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, binder, adapter.replace(old, new))
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_crossprofileapps_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
