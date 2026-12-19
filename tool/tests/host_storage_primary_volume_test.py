#!/usr/bin/env python3
"""Exercise the real StorageManagerAdapter method excerpts against a fake bind and filesystem."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import ROUTED_MEMBERS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'src/framework/app-bridge/storage/java/StorageManagerAdapter.java'

HARNESS = r'''
import java.io.File;

public final class VolumeTest {
    static final String TAG = "test";
    static final String PKG = "test.volume";
    static final String APP_DIR = "/data/app/el2/100/base/" + PKG;
    static final int USER = 200;
    static int writes, probes;
    static boolean mkdirOk = true;
    static String nativeRoot = "";
    static String written;

    static class RemoteException extends Exception {}
    static class UserHandle {
        static int myUserId() { return USER; }
        static int of(int id) { return id; }
    }
    static class ApplicationInfo {
        final String dataDir;
        ApplicationInfo(String dataDir) { this.dataDir = dataDir; }
    }
    static class Application {
        ApplicationInfo getApplicationInfo() { return new ApplicationInfo(APP_DIR); }
    }
    static class LoadedApk {
        ApplicationInfo getApplicationInfo() { return new ApplicationInfo(APP_DIR); }
    }
    static class ActivityThread {
        static Application app;
        static LoadedApk bound = new LoadedApk();
        static Application currentApplication() { return app; }
        static String currentPackageName() { return PKG; }
        static ActivityThread currentActivityThread() { return new ActivityThread(); }
        LoadedApk peekPackageInfo(String name, boolean includeCode) {
            check(PKG.equals(name) && includeCode, "query the cached code package");
            return bound;
        }
    }
    static class android {
        static class R {
            static class string { static final int unknownName = 10; }
        }
    }
    static class Resources {
        static Resources getSystem() { return new Resources(); }
        String getString(int id) { return id == android.R.string.unknownName ? "Unknown" : "Unexpected"; }
    }
    static class Environment {
        static final String MEDIA_REMOVED = "removed", MEDIA_MOUNTED = "mounted";
        static File getLegacyExternalStorageDirectory() { return new File(System.getenv("EXTERNAL_STORAGE")); }
    }
    record StorageVolume(String id, File path, File internalPath, String desc, boolean primary,
            boolean removable, boolean emulated, boolean externallyManaged, boolean massStorage,
            long maxFileSize, int owner, Object uuid, String fsUuid, String state) {}

    static class AdapterLog {
        static void i(String tag, String msg) {}
        static void w(String tag, String msg) {}
        static void e(String tag, String msg) {}
''' + ROUTED_MEMBERS + r'''
    }
    static void logPartial(String msg) {}
    static boolean nativeMkdirs(String path) { writes++; written = path; return mkdirOk; }
    static String nativeResolveAppExternalRoot(String pkg, int uid) { probes++; return nativeRoot; }

    %s

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
    }

    static void primary(StorageVolume[] volumes, String id, String path, String desc, int user, String state) {
        check(volumes.length == 1, "AOSP primary volume invariant");
        StorageVolume volume = volumes[0];
        check(volume.equals(new StorageVolume(id, new File(path), new File(path), desc,
                true, false, true, false, false, 0L, user, null, null, state)),
                "primary volume fields: " + volume);
    }

    public static void main(String[] args) throws RemoteException {
        VolumeTest adapter = new VolumeTest();
        primary(adapter.getVolumeList(USER, PKG, 0), "emulated;200", APP_DIR + "/ext",
                "Internal shared storage", USER, "mounted");
        check(writes == 1 && probes == 0 && (APP_DIR + "/ext").equals(written), "bound path during constructor");
        check(AdapterLog.routedLines.equals(java.util.List.of("mount.getVolumeList[MOUNTED] result=array(1)")),
                "mounted gate line: " + AdapterLog.routedLines);
        ActivityThread.app = new Application();
        primary(adapter.getVolumeList(USER, PKG, 0), "emulated;200", APP_DIR + "/ext",
                "Internal shared storage", USER, "mounted");
        check(writes == 2 && probes == 0, "mounted volume after construction");
        ActivityThread.app = null;
        String legacy = args[0];
        primary(adapter.getVolumeList(USER, "other.pkg", 0), "stub_primary", legacy, "Unknown", USER, "removed");
        primary(adapter.getVolumeList(USER + 1, PKG, 0), "stub_primary", legacy, "Unknown", USER + 1, "removed");
        check(writes == 2 && probes == 2, "bound package directory only for its own package and user");
        check(AdapterLog.routedLines.equals(java.util.List.of("mount.getVolumeList[MOUNTED] result=array(1)",
                "mount.getVolumeList[REMOVED] result=array(1)")), "one line per volume state: " + AdapterLog.routedLines);
        mkdirOk = false;
        primary(adapter.getVolumeList(USER, PKG, 0), "stub_primary", legacy, "Unknown", USER, "removed");
        check(writes == 3 && probes == 3, "failed mkdir goes through native fallback; no mkdir for the removed volume");
        ActivityThread.bound = null;
        nativeRoot = "/real/native/ext";
        primary(adapter.getVolumeList(USER, PKG, 0), "emulated;200", nativeRoot,
                "Internal shared storage", USER, "mounted");
        check(writes == 3 && probes == 4, "existing native fallback when there is no bound package");
        System.out.println("6 scenarios passed");
    }
}
'''

MUTATIONS = [
    ('skip early bound package', 'if (bound != null) {', 'if (false) {'),
    ('ignore requested user', 'userId == UserHandle.myUserId() && ', ''),
    ('ignore requested package', 'callingPackage.equals(ActivityThread.currentPackageName())', 'true'),
    ('report removed volume as mounted', 'userId, Environment.MEDIA_REMOVED', 'userId, Environment.MEDIA_MOUNTED'),
    ('use the wrong legacy fallback path', 'new File("/sdcard")', 'new File("/wrong")'),
    ('one case for both volume states', 'routedVolumes(ROUTED_VOLUMES_REMOVED,', 'routedVolumes(ROUTED_VOLUMES_MOUNTED,'),
    ('log a constant volume count', '"array", volumes.length', '"array", 2'),
    ('skip the gate line', 'if (ev != null) ev.size(AdapterLog.RoutedField.RESULT, "array"', 'if (false) ev.size(AdapterLog.RoutedField.RESULT, "array"'),
]


def run(jdk, excerpt):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        source = work / 'VolumeTest.java'
        source.write_text(HARNESS % excerpt)
        subprocess.run([jdk / 'javac', '-d', work, source], check=True)
        return [subprocess.run([jdk / 'java', '-cp', work, 'VolumeTest', legacy or '/sdcard'],
                               capture_output=True, text=True, env=dict(os.environ, EXTERNAL_STORAGE=legacy))
                for legacy in ('', '/legacy')]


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
    text = SOURCE.read_text()
    excerpt = text[text.index('    public StorageVolume[] getVolumeList('):
                   text.index('    /** [BRIDGED] Real recursive mkdir')]
    aosp = Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp'))
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    results = run(jdk, excerpt)
    for result in results:
        if result.returncode:
            print(result.stderr, end='')
            return 1
    print('passed=12 failed=0')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for label, old, new in MUTATIONS:
            if excerpt.count(old) != 1:
                print(f'MUTATION BADPAT {label}')
                continue
            failed = any(r.returncode != 0 and 'AssertionError' in r.stderr
                         for r in run(jdk, excerpt.replace(old, new)))
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {label}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_storage_primary_volume_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
