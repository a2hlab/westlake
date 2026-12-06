#!/usr/bin/env python3
"""Compile the real process memory adapter and its IActivityManager entry method.

The rest of ActivityManagerAdapter depends on Android/OH services. As in the
permission host tests, place the unchanged entry method in a minimal shell and
stub only its platform dependencies. Run with --selftest-mutations to also check
that each mutant reaches its designated failing assertion.
"""

import argparse
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ACTIVITY = ROOT / 'src/framework/app-bridge/activity/java'
IMPL = ACTIVITY / 'ProcessMemoryInfoAdapter.java'
ENTRY = ACTIVITY / 'ActivityManagerAdapter.java'
AM_SOURCE = 'frameworks/base/services/core/java/com/android/server/am'
PINS = (
    ('ActivityManagerService.java:4654-4656', 4654, 'new Debug.MemoryInfo[pids.length]'),
    ('ActivityManagerService.java:4654-4656', 4656, 'infos[i] = new Debug.MemoryInfo()'),
    ('ActivityManagerService.java:4672-4682', 4675, 'callingUid != targetUid'),
    ('ActivityManagerService.java:4672-4682', 4676, 'if (!allUids)'),
    ('ActivityManagerService.java:4672-4682', 4680, 'targetUserId != callingUserId'),
    ('ActivityManagerService.java:4684-4699', 4690, 'mi.set(profile.getLastMemInfo())'),
    ('ActivityManagerService.java:4684-4699', 4697, 'Debug.getMemoryInfo(pids[i], memInfo)'),
    ('ActivityManagerConstants.java:232', 232, 'DEFAULT_MEMORY_INFO_THROTTLE_TIME = 5*60*1000'),
)

PLATFORM = {
    'android/os/Binder.java': '''package android.os;
public class Binder {
    public static int callingPid = Process.myPid();
    public static int getCallingPid() { return callingPid; }
}
''',
    'android/os/Process.java': '''package android.os;
public class Process {
    public static int myPid() { return 421; }
}
''',
    'android/os/SystemClock.java': '''package android.os;
public class SystemClock {
    public static long now;
    public static long uptimeMillis() { return now; }
}
''',
    'android/os/RemoteException.java': '''package android.os;
public class RemoteException extends Exception {}
''',
    'android/os/Debug.java': '''package android.os;
public class Debug {
    public static int calls;
    public static int mode;
    public static int pss = 73;
    public static class MemoryInfo {
        public int pss;
        public void set(MemoryInfo other) { pss = other.pss; }
    }
    public static boolean getMemoryInfo(int pid, MemoryInfo result) {
        calls++;
        if (pid != Process.myPid()) throw new AssertionError("read of foreign PID");
        result.pss = pss;
        if (mode == 2) throw new UnsatisfiedLinkError("scanner unavailable");
        if (mode == 3) throw new SecurityException("scanner denied");
        return mode == 0;
    }
}
''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public class AdapterLog {
    public static int partials;
    public static void partial(String tag, String detail) { partials++; }
}
''',
}

JAVA_TEST = '''
package adapter.activity;

import adapter.core.AdapterLog;
import android.os.Binder;
import android.os.Debug;
import android.os.Process;
import android.os.SystemClock;

public class ProcessMemoryInfoHostTest {
    private static int checks;

    private static void check(boolean result, String message) {
        if (!result) throw new AssertionError(message);
        checks++;
    }

    public static void main(String[] args) throws Exception {
        ActivityManagerAdapter am = new ActivityManagerAdapter();
        int self = Process.myPid();
        int other = self + 1;

        Debug.MemoryInfo[] own = am.getProcessMemoryInfo(new int[] {self});
        check(own != null && own.length == 1, "self length");
        check(own[0] != null, "self slot");
        check(own[0].pss == 73, "self sample");
        own[0].pss = 999;

        Debug.MemoryInfo[] foreign = am.getProcessMemoryInfo(new int[] {other});
        check(foreign.length == 1 && foreign[0] != null, "foreign slot");
        check(foreign[0].pss == 0, "foreign privacy");

        Debug.MemoryInfo[] mixed = am.getProcessMemoryInfo(new int[] {other, self, self});
        check(mixed.length == 3, "duplicate length");
        check(mixed[0].pss == 0 && mixed[1].pss == 73 && mixed[2].pss == 73, "input order");
        check(mixed[1] != mixed[2], "independent duplicate entries");
        check(Debug.calls == 1, "cached sampling");

        check(am.getProcessMemoryInfo(new int[0]).length == 0, "empty input");
        check(Debug.calls == 1, "no extra sampling");

        try {
            am.getProcessMemoryInfo(null);
            throw new AssertionError("null input was accepted");
        } catch (NullPointerException expected) {
            checks++;
        }

        Debug.pss = 81;
        SystemClock.now = 300_000;
        check(am.getProcessMemoryInfo(new int[] {self})[0].pss == 73, "throttle boundary");
        SystemClock.now++;
        Binder.callingPid = other;
        Debug.MemoryInfo[] inbound = am.getProcessMemoryInfo(new int[] {self, other});
        check(inbound[0].pss == 81, "self sample on inbound Binder thread");
        check(inbound[1].pss == 0, "foreign privacy on inbound Binder thread");
        Binder.callingPid = self;
        check(Debug.calls == 2, "one refresh");

        for (int failure = 1; failure <= 3; failure++) {
            Debug.mode = failure;
            SystemClock.now += 300_001;
            Debug.MemoryInfo[] fallback = am.getProcessMemoryInfo(new int[] {self, self});
            check(fallback[0].pss == 0 && fallback[1].pss == 0, "zeroed fallback " + failure);
            check(Debug.calls == 2 + failure, "one failed attempt " + failure);
            check(AdapterLog.partials == failure, "partial diagnostic " + failure);
        }
        System.out.println("PASS Java assertions=" + checks);
    }
}
'''

MUTANTS = (
    ('shorter-array', 'return infos;',
     'return java.util.Arrays.copyOf(infos, Math.max(0, infos.length - 1));', 'self length'),
    ('null-entries', 'infos[i] = info;', 'infos[i] = null;', 'self slot'),
    ('wrong-order', 'infos[i] = info;', 'infos[pids.length - 1 - i] = info;', 'input order'),
    ('other-pid-leak', 'if (pids[i] == selfPid) {',
     'if (true) {', 'foreign privacy'),
    ('binder-calling-pid-gate', 'if (pids[i] == selfPid) {',
     'if (android.os.Binder.getCallingPid() == selfPid && pids[i] == selfPid) {',
     'self sample on inbound Binder thread'),
    ('dropped-pin', 'ActivityManagerService.java:4672-4682', '(UID rules)',
     'ActivityManagerService.java:4672-4682'),
)


def audit_pins(source, aosp):
    sources = {}
    for pin, line, expected in PINS:
        if pin not in source:
            return f'missing AOSP pin {pin}'
        if aosp:
            path = aosp / AM_SOURCE / pin.split(':')[0]
            if path not in sources:
                sources[path] = path.read_text().splitlines()
            lines = sources[path]
            if line > len(lines) or expected not in lines[line - 1]:
                raise RuntimeError(f'AOSP source differs at {path}:{line}')
    return None


def jdk_bin(aosp):
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    if aosp:
        arch = 'linux-x86'
        if platform.system() == 'Darwin':
            arch = 'darwin-arm64' if platform.machine() == 'arm64' else 'darwin-x86'
        candidate = aosp / 'prebuilts/jdk/jdk21' / arch / 'bin'
        if (candidate / 'javac').is_file():
            return candidate
    javac = shutil.which('javac')
    if javac is None:
        raise RuntimeError('javac is missing from JAVA_HOME, the AOSP tree, and PATH')
    return Path(javac).parent


def compile_and_run(source, java_bin):
    entry = re.search(
        r'public Debug\.MemoryInfo\[\] getProcessMemoryInfo\(int\[\] pids\)'
        r' throws RemoteException \{[^{}]*\}', ENTRY.read_text())
    if entry is None:
        raise RuntimeError('IActivityManager entry method missing')
    files = {
        **PLATFORM,
        'adapter/activity/ActivityManagerAdapter.java': (
            'package adapter.activity;\nimport android.os.Debug;\n'
            'import android.os.RemoteException;\nclass ActivityManagerAdapter {\n'
            + entry.group() + '\n}\n'),
        'adapter/activity/ProcessMemoryInfoAdapter.java': source,
        'adapter/activity/ProcessMemoryInfoHostTest.java': JAVA_TEST,
    }
    with tempfile.TemporaryDirectory(prefix='host-memory-info-') as folder:
        tmp = Path(folder)
        for relative, contents in files.items():
            target = tmp / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(contents)
        subprocess.run([java_bin / 'javac', '-d', 'classes', *files],
                       cwd=tmp, check=True, timeout=60)
        if not (tmp / 'classes/adapter/activity/ProcessMemoryInfoAdapter.class').is_file():
            raise RuntimeError('javac did not produce the adapter class')
        return subprocess.run(
            [java_bin / 'java', '-cp', 'classes', 'adapter.activity.ProcessMemoryInfoHostTest'],
            cwd=tmp, capture_output=True, text=True, timeout=60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aosp', type=Path, default=os.environ.get('AOSP_ROOT'))
    parser.add_argument('--selftest-mutations', action='store_true')
    args = parser.parse_args()
    if args.aosp is None:
        args.aosp = next((path for path in (
            Path('~/aosp'),
            Path.home() / 'os_source/aosp.17.0.0.r1',
            Path.home() / 'aosp',
        ) if path.is_dir()), None)
    java_bin = jdk_bin(args.aosp)
    for tool in ('javac', 'java'):
        print(java_bin / tool, flush=True)
        subprocess.run([java_bin / tool, '-version'], check=True, timeout=30)

    source = IMPL.read_text()
    pin_failure = audit_pins(source, args.aosp)
    if pin_failure:
        raise RuntimeError(pin_failure)
    print(f'PASS AOSP pins ({len(PINS)} anchors)')
    print(f'AOSP source: {args.aosp or "NOT_OBSERVED (adapter citations checked)"}')
    result = compile_and_run(source, java_bin)
    if result.returncode or not re.fullmatch(r'PASS Java assertions=[1-9][0-9]*\n', result.stdout):
        raise RuntimeError(f'java rc={result.returncode}\n{result.stdout}{result.stderr}')
    print(result.stdout, end='')

    if args.selftest_mutations:
        for name, old, new, expected in MUTANTS:
            if source.count(old) != 1:
                raise RuntimeError(f'mutation {name} must match exactly once')
            changed = source.replace(old, new, 1)
            pin_failure = audit_pins(changed, args.aosp)
            if pin_failure:
                killed = pin_failure == f'missing AOSP pin {expected}'
                evidence = pin_failure
            else:
                result = compile_and_run(changed, java_bin)
                marker = f'java.lang.AssertionError: {expected}\n'
                killed = result.returncode == 1 and marker in result.stderr
                evidence = (result.stdout + result.stderr).strip()
            if not killed:
                raise RuntimeError(f'{name}: expected assertion {expected!r}\n{evidence}')
            print(f'KILLED {name}: {evidence}')
        print(f'PASS mutants={len(MUTANTS)}/{len(MUTANTS)}')


if __name__ == '__main__':
    main()
