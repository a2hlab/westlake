#!/usr/bin/env python3
"""Compile the production virtual-device adapter against stand-ins for AOSP framework types.

The two Binder interfaces use the method signatures from the pinned AOSP AIDL, and the
full adapter build independently checks the real generated Stub classes.
"""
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
ADAPTER = ROOT / 'src/framework/app-bridge/virtualdevice/java/VirtualDeviceManagerAdapter.java'
MANAGER = ROOT / 'src/framework/app-bridge/core/java/OHServiceManager.java'
CORE = 'frameworks/base/core/java'
VIRTUAL = 'android.companion.virtual'
CONSENT = VIRTUAL + '.computercontrol'

TYPES = {
    'android.app.IApplicationThread': 'interface IApplicationThread {}',
    'android.app.ActivityThread': 'class ActivityThread { public static String currentPackageName() { return "agent"; } }',
    'android.content.AttributionSource': 'class AttributionSource {}',
    'android.content.Context': 'class Context { public static final int DEVICE_ID_DEFAULT = 0; }',
    'android.content.Intent': 'class Intent {}',
    'android.media.AudioManager': 'class AudioManager { public static final int AUDIO_SESSION_ID_GENERATE = 0; }',
    'android.os.IBinder': 'interface IBinder {}',
    'android.os.Process': 'class Process { public static int myUid() { return 12345; } }',
    'android.os.RemoteCallbackList': 'class RemoteCallbackList<T> { '
        'public static int registered; public boolean register(T t) { registered++; return true; } '
        'public boolean unregister(T t) { registered--; return true; } }',
    'adapter.core.AdapterLog': with_routed('class AdapterLog { public static void partial(String tag, String msg) {} }'),
    VIRTUAL + '.VirtualDevice': 'class VirtualDevice {}',
    VIRTUAL + '.VirtualDeviceParams': 'class VirtualDeviceParams { '
        'public static final int DEVICE_POLICY_DEFAULT = 0, DEVICE_POLICY_INVALID = -1; }',
}
for name in ('IVirtualDevice', 'IVirtualDeviceActivityListener', 'IVirtualDeviceListener',
             'IVirtualDeviceSoundEffectListener'):
    TYPES[VIRTUAL + '.' + name] = f'interface {name} {{}}'
for name in ('IAutomatedPackageListener', 'IComputerControlSessionCallback', 'ComputerControlSessionParams'):
    TYPES[CONSENT + '.' + name] = f'interface {name} {{}}'

HARNESS = r'''
import adapter.virtualdevice.VirtualDeviceManagerAdapter;
import android.companion.virtual.IVirtualDeviceListener;
import android.content.AttributionSource;
import android.content.Intent;
import android.os.RemoteCallbackList;

public class Main {
    private static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
    }

    private static void denied(Runnable call, String message) {
        try {
            call.run();
            throw new AssertionError("expected denial: " + message);
        } catch (SecurityException e) {
            check(e.getMessage().contains(message), "wrong denial: " + e.getMessage());
        }
    }

    public static void main(String[] args) {
        var service = VirtualDeviceManagerAdapter.getInstance();
        check(service == VirtualDeviceManagerAdapter.getInstance(), "same service");
        var list = service.getVirtualDevices();
        check(list.isEmpty(), "empty inventory");
        list.add(null);
        check(service.getVirtualDevices().isEmpty(), "fresh inventory snapshot");
        check(adapter.core.AdapterLog.routedLines.equals(java.util.List.of(
                "virtualdevice.getVirtualDevices[DEFAULT] result=list(0)")),
                "one gate line: " + adapter.core.AdapterLog.routedLines);
        check(service.getVirtualDevice(42) == null && !service.isValidVirtualDeviceId(42), "unknown device");
        check(service.getAllPersistentDeviceIds().isEmpty()
                && service.getDisplayNameForPersistentDeviceId("none") == null, "no associations");
        check(service.getDeviceIdForDisplayId(42) == 0 && !service.isVirtualDeviceOwnedMirrorDisplay(42),
                "ordinary display on the default device");
        check(service.getDevicePolicy(0, 0) == 0 && service.getDevicePolicy(42, 0) == -1
                && service.getDevicePolicyForDisplayId(42, 0) == 0, "device and display policies");
        check(service.getAudioPlaybackSessionId(42) == 0 && service.getAudioRecordingSessionId(42) == 0
                && service.getAudioFocusEnvironment(42) == null, "no virtual audio environment");
        var listener = new IVirtualDeviceListener() {};
        service.registerVirtualDeviceListener(listener);
        check(RemoteCallbackList.registered == 1, "listener registered");
        service.unregisterVirtualDeviceListener(listener);
        check(RemoteCallbackList.registered == 0, "listener unregistered");
        denied(() -> service.createVirtualDevice(null, null, 0, null, null, null), "CREATE_VIRTUAL_DEVICE");
        denied(() -> service.registerAutomatedPackageListener(null), "HOME role holder");
        denied(() -> service.unregisterAutomatedPackageListener(null), "HOME role holder");
        check(!service.validateAutomatedAppLaunchWarningIntent(new Intent()), "no automated packages");
        check(!service.isComputerControlAvailable(new AttributionSource(), 1), "no computer control backend");
        try {
            service.requestComputerControlSession(null, null, null, null);
            throw new AssertionError("expected unavailable session");
        } catch (IllegalStateException e) {
            check(e.getMessage().contains("backend unavailable"), "unavailable session");
        }
        String permission = "MANAGE_COMPUTER_CONTROL_CONSENT";
        denied(() -> service.isPackageApprovedToRunComputerControlAutomation("agent", 0), permission);
        denied(() -> service.isPackageTargetableForComputerControlAutomation("agent", 0), permission);
        var consent = service.getComputerControlConsentManager();
        denied(() -> consent.addAppToAutomatableAppListForAgent(12345, "agent", "target"), permission);
        denied(() -> consent.removeAppFromAutomatableAppListForAgent(12345, "agent", "target"), permission);
        denied(() -> consent.clearAutomatableAppListForAgent(12345, "agent"), permission);
        denied(() -> consent.getAutomatableAppListForAgent(12346, "other"), permission);
        denied(() -> consent.getAutomatableAppListForAgent(12345, "other"), "does not belong");
        check(consent.getAutomatableAppListForAgent(12345, "agent").length == 0, "empty own consent list");
        System.out.println("passed=24 failed=0");
    }
}
'''

MUTATIONS = [
    ('null device list', '        return devices;\n    }\n\n    @Override\n    public VirtualDevice getVirtualDevice(',
     '        return null;\n    }\n\n    @Override\n    public VirtualDevice getVirtualDevice('),
    ('log a constant size', '"list", devices.size()', '"list", 1'),
    ('device creation lacks a permission denial', 'throw permissionDenied("android.permission.CREATE_VIRTUAL_DEVICE");',
     'return null;'),
    ('invalid device reported as default', 'VirtualDeviceParams.DEVICE_POLICY_INVALID',
     'VirtualDeviceParams.DEVICE_POLICY_DEFAULT'),
    ('ordinary callers accepted for automated package callbacks', 'throw launcherOnly();', 'return;'),
    ('consent read ignores agent identity', 'if (callingUid != uid) {', 'if (false) {'),
    ('computer control falsely available', 'Objects.requireNonNull(source);\n        return false;',
     'Objects.requireNonNull(source);\n        return true;'),
]


def binder_java(aosp, fqcn):
    source = (aosp / CORE / (fqcn.replace('.', '/') + '.aidl')).read_text()
    source = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    imports = re.findall(r'^import [^;]+;', source, re.M)
    methods = source[source.index('{') + 1:source.rindex('}')]
    methods = re.sub(r'@\w+(?:\("[^"]+"\))?\s*|\bin\s+', '', methods)
    name = fqcn.rsplit('.', 1)[1]
    return ('import java.util.List;\nimport android.os.IBinder;\n' + '\n'.join(imports)
            + f'\npublic interface {name} {{\n'
            + f'    abstract class Stub implements {name} {{}}\n' + methods + '}\n')


def write(root, fqcn, contents):
    source = root / (fqcn.replace('.', '/') + '.java')
    source.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = fqcn.rpartition('.')
    source.write_text(('package ' + package + ';\n' if package else '') + contents)


def run(jdk, standins, adapter):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for name, source in standins.items():
            write(root, name, source)
        path = root / 'adapter/virtualdevice/VirtualDeviceManagerAdapter.java'
        path.parent.mkdir(parents=True)
        path.write_text(adapter)
        write(root, 'Main', HARNESS)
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
    aosp = Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp'))
    if not (aosp / CORE).is_dir():
        aosp = Path('~/aosp')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    standins = {name: 'public ' + source for name, source in TYPES.items()}
    for fqcn in (VIRTUAL + '.IVirtualDeviceManager', CONSENT + '.IComputerControlConsentManager'):
        standins[fqcn] = binder_java(aosp, fqcn)
    if not re.search(r'case "virtualdevice":\s+return getAdapterBinder\("adapter\.virtualdevice\.VirtualDeviceManagerAdapter"\);',
                     MANAGER.read_text()):
        print('FAIL virtualdevice is not routed to the adapter')
        return 1
    adapter = ADAPTER.read_text()
    result = run(jdk, standins, adapter)
    if result.returncode:
        print(result.stderr, end='')
        return result.returncode
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for label, old, new in MUTATIONS:
            expected = 2 if old == 'throw launcherOnly();' else 1
            if adapter.count(old) != expected:
                print(f'MUTATION BADPAT {label}')
                continue
            result = run(jdk, standins, adapter.replace(old, new))
            failed = result.returncode != 0 and bool(re.search(r'AssertionError|NullPointerException', result.stderr))
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {label}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_virtualdevice_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
