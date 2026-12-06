#!/usr/bin/env python3
"""Compile the real AdapterLog and check the first-sample [ROUTED] gate-evidence lines.

Controls from Master's C438 decision (evidence/svcroute-observability/master-c438/DECISION.md):
disabled / gate-off (no line, sample not consumed), enabled event, logger failure preserving the
caller's return and exception, concurrent first calls (exactly one line), forked-pid separation,
a gate case preceded by an unrelated case, before-bind identity (proc=UNKNOWN), no reads by the
logger beyond process facts (no PM / provider / flag calls), escaped / oversized / unapproved
values, and the per-process key and field bounds.
Run: python3 tool/tests/host_adapterlog_routed_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'src/framework/app-bridge/core/java/AdapterLog.java'

FIXTURES = {
    'android/util/Log.java': '''package android.util;
public final class Log {
    public static final java.util.List<String> lines = java.util.Collections.synchronizedList(new java.util.ArrayList<>());
    public static boolean failNext;
    static int put(char level, String tag, String msg) {
        if (failNext) { failNext = false; throw new IllegalStateException("log failure"); }
        lines.add(level + "/" + tag + ": " + msg); return 0;
    }
    public static int d(String t, String m) { return put('D', t, m); }
    public static int i(String t, String m) { return put('I', t, m); }
    public static int w(String t, String m) { return put('W', t, m); }
    public static int w(String t, String m, Throwable e) { return put('W', t, m); }
    public static int e(String t, String m) { return put('E', t, m); }
    public static int e(String t, String m, Throwable e) { return put('E', t, m); }
}''',
    'android/os/SystemClock.java': '''package android.os;
public final class SystemClock { public static long now = 0; public static long uptimeMillis() { return now; } }''',
    'android/os/Process.java': '''package android.os;
public final class Process {
    public static int pid = 4242;
    public static boolean failPid;
    public static int myPid() { if (failPid) throw new IllegalStateException("pid"); return pid; }
    public static int myUid() { return 20010065; }
}''',
    'android/os/Binder.java': '''package android.os;
public class Binder { public static int uid = 20010065; public static int getCallingUid() { return uid; } }''',
    'android/app/ActivityThread.java': '''package android.app;
public final class ActivityThread {
    public static String pkg = "com.example.app";
    public static String currentPackageName() { return pkg; }
}''',
    'adapter/core/OHEnvironment.java': '''package adapter.core;
public final class OHEnvironment {
    public static int threshold = 5;
    public static int nativeAdapterLogThreshold(int domain) { return threshold; }
}''',
    # Master F1 probe: Outer.class is deleted after javac, so Broken.getSimpleName() throws
    # NoClassDefFoundError while Broken itself stays loadable and constructible.
    'fixture/Outer.java': 'package fixture;\npublic class Outer { public static class Broken extends RuntimeException { public Broken() {} } }',
    # Any call from the logger into PM / settings / flags would show here.
    'adapter/packagemanager/PackageManagerAdapter.java': '''package adapter.packagemanager;
public final class PackageManagerAdapter {
    public static int calls;
    public static PackageManagerAdapter getInstance() { calls++; return new PackageManagerAdapter(); }
    public int getPackageUid(String p, long f, int u) { calls++; return -1; }
}''',
}

PROBE = r'''package adapter.core;

import android.util.Log;
import adapter.core.AdapterLog.RoutedField;
import adapter.core.AdapterLog.RoutedKey;

public class Probe {
    static int passed;
    static void check(boolean ok, String name) { if (!ok) throw new AssertionError(name); passed++; }

    static final RoutedKey GALLERY = AdapterLog.routedKey("role", "isRoleHeldAsUser", "SYSTEM_GALLERY");
    static final RoutedKey OTHER = AdapterLog.routedKey("role", "isRoleHeldAsUser", "OTHER");
    static final RoutedKey ADMINS = AdapterLog.routedKey("device_policy", "getActiveAdmins", "DEFAULT");
    static final RoutedKey URI = AdapterLog.routedKey("uri_grants", "getUriPermissions", "DEFAULT");
    static final RoutedKey BOOT = AdapterLog.routedKey("settings", "boot_count", "DEFAULT");
    static final RoutedKey RACE = AdapterLog.routedKey("usagestats", "getAppStandbyBucket", "OWN");
    static final RoutedKey FORK = AdapterLog.routedKey("mount", "getVolumeList", "DEFAULT");
    static final RoutedKey GATE = AdapterLog.routedKey("virtualdevice", "getVirtualDevices", "DEFAULT");

    static java.util.List<String> routed() {
        java.util.List<String> out = new java.util.ArrayList<>();
        synchronized (Log.lines) { for (String l : Log.lines) if (l.startsWith("W/OH_AdapterRouted: ")) out.add(l); }
        return out;
    }
    static String last() { java.util.List<String> r = routed(); return r.get(r.size() - 1); }
    static void tick() { android.os.SystemClock.now += 2000; }

    /** A call site as the adapters will write it: compute, record, then return or throw unchanged. */
    static boolean isRoleHeld(RoutedKey k, boolean answer) {
        boolean result = answer;
        AdapterLog.Routed ev = AdapterLog.routedFirst(k);
        if (ev != null) ev.bool(RoutedField.RESULT, result).token(RoutedField.OWNER, "BOUND").emit();
        return result;
    }
    static void denied(RoutedKey k) {
        SecurityException e = new SecurityException("Package other does not belong to calling UID 1");
        AdapterLog.Routed ev = AdapterLog.routedFirst(k);
        if (ev != null) ev.thrown(RoutedField.RESULT, e.getClass()).emit();
        throw e;
    }

    public static void main(String[] args) throws Exception {
        if (args.length > 0 && args[0].equals("cap")) {
            // Fresh process: exactly ROUTED_MAX_KEYS = 128 distinct tuples register; the next is refused.
            int valid = 0;
            for (int i = 0; i < 300; i++) {
                if (AdapterLog.routedFirst(AdapterLog.routedKey("cap", "m" + i, "C")) != null) valid++;
            }
            // The probe's 8 static RoutedKey constants are registered at class load.
            check(valid + 8 == 128, "exactly 128 keys in all: " + (valid + 8));
            System.out.println("cap passed=" + passed);
            return;
        }
        if (args.length > 0 && args[0].equals("disabled")) {
            // ROUTED_LOG=false: nothing is claimed or written.
            check(AdapterLog.routedFirst(GALLERY) == null && routed().isEmpty(), "compile-time switch off");
            System.out.println("disabled passed=" + passed);
            return;
        }
        // Gate case preceded by an unrelated case of the same method.
        check(!isRoleHeld(OTHER, false), "answer unchanged (other role)");
        check(!isRoleHeld(GALLERY, false), "answer unchanged (gallery)");
        check(!isRoleHeld(GALLERY, false), "answer unchanged on the repeat");
        check(routed().size() == 2, "OTHER does not consume the SYSTEM_GALLERY sample; repeats write nothing");
        check(last().equals("W/OH_AdapterRouted: [ROUTED] role.isRoleHeldAsUser[SYSTEM_GALLERY] FIRST_SAMPLE"
                + " pid=4242 nativeUid=20010065 callingUid=20010065 proc=com.example.app result=false owner=BOUND"),
                "line format: " + last());

        // Typed values.
        AdapterLog.Routed ev = AdapterLog.routedFirst(ADMINS);
        ev.isNull(RoutedField.RESULT).bool(RoutedField.FLAG, true).token(RoutedField.BRANCH, "FEATURE_DISABLED").emit();
        check(last().endsWith(" result=null flag=true branch=FEATURE_DISABLED"), "typed fields: " + last());

        // Escaped / oversized / unapproved values are replaced, never echoed.
        AdapterLog.routedFirst(URI).token(RoutedField.SOURCE, "content://secret/1")
                .token(RoutedField.BRANCH, "A".repeat(80)).size(RoutedField.RESULT, "toString()", 3)
                .token(RoutedField.OWNER, "line\nbreak").emit();
        String u = last();
        check(!u.contains("secret") && !u.contains("\n") && !u.contains("toString"), "no leakage: " + u);
        check(u.contains("source=INVALID") && u.contains("branch=INVALID") && u.endsWith(" result=INVALID owner=INVALID"), "replaced: " + u);

        // Field bound per line.
        AdapterLog.Routed many = AdapterLog.routedFirst(BOOT);
        for (int i = 0; i < 20; i++) many.num(RoutedField.RESULT, i);
        many.emit();
        check(last().split(" result=").length - 1 == 6, "field bound is 6 (C438)");

        // Invalid keys never log.
        check(AdapterLog.routedFirst(AdapterLog.routedKey("Role X", "m", "OK")) == null, "invalid service");
        check(AdapterLog.routedFirst(AdapterLog.routedKey("role", "m", "lower")) == null, "invalid case token");

        // Before bind: the process package is UNKNOWN, uids stay separate facts.
        android.app.ActivityThread.pkg = null;
        android.os.Binder.uid = 1000;
        check(isRoleHeld(AdapterLog.routedKey("role", "isRoleAvailableAsUser", "SYSTEM_GALLERY"), true), "answer unchanged");
        check(last().contains(" nativeUid=20010065 callingUid=1000 proc=UNKNOWN "), "identity facts: " + last());
        android.app.ActivityThread.pkg = "com.example.app";
        android.os.Binder.uid = 20010065;

        // Logger failure preserves the caller's return and exception.
        Log.failNext = true;
        check(isRoleHeld(AdapterLog.routedKey("role", "isRoleHeldAsUser", "LOG_FAIL"), true), "return survives a log failure");
        Log.failNext = true;
        try {
            denied(AdapterLog.routedKey("uri_grants", "takePersistableUriPermission", "DEFAULT"));
            throw new AssertionError("business exception swallowed");
        } catch (SecurityException expected) {
            check(expected.getMessage().startsWith("Package other"), "business exception unchanged");
        }

        // Gate off: no line, and the sample is not consumed.
        int before = routed().size();
        OHEnvironment.threshold = 8;
        tick();
        check(AdapterLog.routedFirst(GATE) == null && routed().size() == before, "gate off: nothing");
        OHEnvironment.threshold = 5;
        tick();
        check(AdapterLog.routedFirst(GATE) != null, "gate on again: sample still available");

        // Concurrent first calls: exactly one winner.
        java.util.concurrent.atomic.AtomicInteger winners = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.CountDownLatch go = new java.util.concurrent.CountDownLatch(1);
        Thread[] ts = new Thread[16];
        for (int i = 0; i < ts.length; i++) {
            ts[i] = new Thread(() -> {
                try { go.await(); } catch (InterruptedException e) { return; }
                AdapterLog.Routed r = AdapterLog.routedFirst(RACE);
                if (r != null) { winners.incrementAndGet(); r.num(RoutedField.RESULT, 5).emit(); }
            });
            ts[i].start();
        }
        go.countDown();
        for (Thread t : ts) t.join(5000);
        check(winners.get() == 1, "one winner among concurrent first calls: " + winners.get());
        long raceLines = routed().stream().filter(l -> l.contains("usagestats.getAppStandbyBucket[OWN]")).count();
        check(raceLines == 1, "exactly one RACE line: " + raceLines);
        check(routed().stream().anyMatch(l -> l.equals("W/OH_AdapterRouted: [ROUTED] usagestats.getAppStandbyBucket[OWN]"
                + " FIRST_SAMPLE pid=4242 nativeUid=20010065 callingUid=20010065 proc=com.example.app result=5")),
                "RACE line fields");

        // Forked child: a new pid gets its own first sample of the same key.
        AdapterLog.routedFirst(FORK).size(RoutedField.RESULT, "list", 1).emit();
        check(AdapterLog.routedFirst(FORK) == null, "parent sample consumed");
        android.os.Process.pid = 5151;
        AdapterLog.Routed child = AdapterLog.routedFirst(FORK);
        check(child != null, "child process gets its own sample");
        child.size(RoutedField.RESULT, "list", 1).emit();
        check(last().contains(" pid=5151 "), "child line carries the child pid");
        android.os.Process.pid = 4242;

        // B1: one claimed builder writes once, sequentially and concurrently.
        int before1 = routed().size();
        AdapterLog.Routed once = AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "REPEAT"));
        for (int i = 0; i < 129; i++) once.emit();
        check(routed().size() == before1 + 1, "repeated emit writes once: " + (routed().size() - before1));
        AdapterLog.Routed shared = AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "SHARED"));
        java.util.concurrent.CountDownLatch go2 = new java.util.concurrent.CountDownLatch(1);
        Thread[] es = new Thread[16];
        for (int i = 0; i < es.length; i++) {
            es[i] = new Thread(() -> { try { go2.await(); } catch (InterruptedException e) { return; } shared.emit(); });
            es[i].start();
        }
        go2.countDown();
        for (Thread t : es) t.join(5000);
        check(routed().size() == before1 + 2, "concurrent emit on one builder writes once");
        // A failed log attempt does not reopen emission.
        AdapterLog.Routed failing = AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "FAILED"));
        Log.failNext = true;
        failing.emit();
        failing.emit();
        check(routed().size() == before1 + 2, "a failed emit is not retried");

        // B1: identity is the tuple, not the object.
        RoutedKey firstReg = AdapterLog.routedKey("role", "isRoleHeldAsUser", "TWICE");
        RoutedKey secondReg = AdapterLog.routedKey("role", "isRoleHeldAsUser", "TWICE");
        check(firstReg == secondReg, "same tuple registered twice is the same key");
        int beforeTwice = routed().size();
        AdapterLog.Routed t1 = AdapterLog.routedFirst(firstReg);
        AdapterLog.Routed t2 = AdapterLog.routedFirst(secondReg);
        if (t1 != null) t1.emit();
        if (t2 != null) t2.emit();
        check(t1 != null && t2 == null && routed().size() == beforeTwice + 1, "same tuple shares one sample");
        check(!GALLERY.equals(OTHER), "SYSTEM_GALLERY and OTHER stay distinct");

        // B2: a negative size is INVALID, zero stays a real empty size.
        AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "NEGATIVE"))
                .size(RoutedField.RESULT, "list", -1).size(RoutedField.BRANCH, "list", 0)
                .size(RoutedField.SOURCE, "list", 7).emit();
        check(last().endsWith(" result=INVALID branch=list(0) source=list(7)"), "sizes: " + last());

        // OWNER is the call site's claim: absent unless the call site set it.
        AdapterLog.routedFirst(AdapterLog.routedKey("role", "isRoleAvailableAsUser", "NO_OWNER"))
                .bool(RoutedField.RESULT, true).emit();
        check(!last().contains(" owner="), "no owner field unless set: " + last());

        // routedFirst never throws, even if a process fact does.
        android.os.Process.failPid = true;
        check(AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "PID_FAIL")) == null,
                "a throwing pid read yields no builder");
        android.os.Process.failPid = false;

        // F1: a class name that cannot be read must not replace the caller's exception.
        Class<? extends Throwable> brokenClass = Class.forName("fixture.Outer$Broken").asSubclass(Throwable.class);
        RuntimeException original = (RuntimeException) brokenClass.getDeclaredConstructor().newInstance();
        boolean unreadable = false;
        try { brokenClass.getSimpleName(); } catch (Throwable t) { unreadable = true; }
        check(unreadable, "control: the class name is unreadable in this fixture");
        try {
            AdapterLog.Routed ev2 = AdapterLog.routedFirst(AdapterLog.routedKey("mount", "getVolumeList", "BROKEN_CLASS"));
            if (ev2 != null) ev2.thrown(RoutedField.RESULT, brokenClass).emit();
            throw original;
        } catch (Throwable t) {
            check(t == original, "business exception preserved: " + t);
        }
        check(last().contains("getVolumeList[BROKEN_CLASS]") && last().endsWith(" result=INVALID"),
                "unreadable class becomes INVALID: " + last());

        // Key cap: distinct tuples beyond ROUTED_MAX_KEYS never log.  Keys are code constants
        // registered at class load, so the registry is not reset in a forked child.
        int made = 0;
        RoutedKey lastValid = null, firstInvalid = null;
        for (int i = 0; i < 400 && firstInvalid == null; i++) {
            RoutedKey k = AdapterLog.routedKey("cap", "m" + i, "C");
            if (AdapterLog.routedFirst(k) != null) { made++; lastValid = k; } else firstInvalid = k;
        }
        check(firstInvalid != null && lastValid != null, "cap reached");
        int linesBefore = routed().size();
        check(AdapterLog.routedFirst(firstInvalid) == null && routed().size() == linesBefore, "beyond the cap: no line");
        check(AdapterLog.routedFirst(AdapterLog.routedKey("cap", "m0", "C")) == null, "an existing key is still the same key");

        // The logger made no PM / provider calls.
        check(adapter.packagemanager.PackageManagerAdapter.calls == 0, "no PM calls from the logger");

        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTANTS = [
    ('collapse case keys by equality', 'return svc.equals(k.svc) && method.equals(k.method) && kase.equals(k.kase);',
     'return svc.equals(k.svc) && method.equals(k.method);'),
    ('no emission guard', 'if (!emitted.compareAndSet(false, true)) return;', ''),
    ('retry after a failed emit', 'if (!emitted.compareAndSet(false, true)) return;',
     'if (emitted.get()) return;'),
    ('negative size becomes empty', 'return !known || nums[i] < 0 ? "INVALID" : k + "(" + nums[i] + ")";',
     'return !known ? "INVALID" : k + "(" + Math.max(nums[i], 0) + ")";'),
    ('format the class name eagerly', 'public Routed thrown(RoutedField f, Class<? extends Throwable> c) { return slot(f, K_THROWN, 0, c); }',
     'public Routed thrown(RoutedField f, Class<? extends Throwable> c) { c.getSimpleName(); return slot(f, K_THROWN, 0, c); }'),
    ('no per-field formatting boundary', '            } catch (Throwable ignored) {\n                return "INVALID";',
     '            } catch (StackOverflowError ignored) {\n                return "INVALID";'),
    ('no key cap', 'if (sRoutedKeys.size() >= ROUTED_MAX_KEYS) return INVALID_KEY;', ''),
    ('no interning', 'String id = svc + "." + method + "[" + kase + "]";',
     'String id = svc + "." + method + "[" + kase + "]" + sRoutedKeys.size();'),
    ('cap of 256 keys', 'static final int ROUTED_MAX_KEYS = 128;', 'static final int ROUTED_MAX_KEYS = 256;'),
    ('routedFirst lets a pid failure escape', '            return state.seen.add(key) ? new Routed(key, pid) : null;\n        } catch (Throwable ignored) {',
     '            return state.seen.add(key) ? new Routed(key, pid) : null;\n        } catch (StackOverflowError ignored) {'),
    ('no fork reset', 'while (state.pid != pid) {', 'while (state.pid != pid && state.pid == -1) {'),
    ('leak a token', 'return ROUTED_TOKEN.matcher(t).matches() ? t : "INVALID";', 'return t;'),
    ('leak a size kind', '|| "array".equals(k) || "str".equals(k);',
     '|| "array".equals(k) || "str".equals(k) || k != null;'),
    ('consume the sample with the gate off', 'if (!on(WARN)) return null;\n            int pid', 'int pid'),
    ('let a log failure escape', '                        + " proc=" + proc + fields);\n            } catch (Throwable ignored) {',
     '                        + " proc=" + proc + fields);\n            } catch (StackOverflowError ignored) {'),
    ('no field bound', 'static final int ROUTED_MAX_FIELDS = 6;', 'static final int ROUTED_MAX_FIELDS = 64;'),
    ('label the process package as the caller', '+ " proc=" + proc + fields);', '+ " caller=" + proc + fields);'),
    ('logger calls into PM', 'String pkg = android.app.ActivityThread.currentPackageName();',
     'String pkg = android.app.ActivityThread.currentPackageName();\n'
     '                adapter.packagemanager.PackageManagerAdapter.getInstance().getPackageUid(pkg, 0, 0);'),
    ('omit the calling uid', '+ " callingUid=" + android.os.Binder.getCallingUid()', ''),
]


def find_jdk():
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    aosp = Path(os.environ.get('AOSP_ROOT', '~/aosp'))
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    if javac := shutil.which('javac'):
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def run(jdk, source, extra=()):
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        files = {**FIXTURES, 'adapter/core/AdapterLog.java': source, 'adapter/core/Probe.java': PROBE}
        for name, text in files.items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', td, *map(str, work.rglob('*.java'))],
                                  capture_output=True, text=True)
        if compiled.returncode:
            compiled.stage = 'compile'
            return compiled
        (work / 'fixture/Outer.class').unlink()
        return subprocess.run([str(jdk / 'java'), '-cp', td, 'adapter.core.Probe', *extra],
                              capture_output=True, text=True)


def main():
    jdk = find_jdk()
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    source = SOURCE.read_text()
    result = run(jdk, source)
    if result.returncode:
        print(result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    off = source.replace('static final boolean ROUTED_LOG = true;', 'static final boolean ROUTED_LOG = false;')
    result = run(jdk, off, ['disabled'])
    if off == source or result.returncode:
        print('FAIL compile-time ROUTED_LOG=false control\n' + result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    result = run(jdk, source, ['cap'])
    if result.returncode:
        print('FAIL 128-key cap control\n' + result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTANTS:
            if source.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            mutated = source.replace(old, new)
            result = run(jdk, mutated)
            if result.returncode == 0 and getattr(result, 'stage', None) != 'compile':
                result = run(jdk, mutated, ['cap'])
            if getattr(result, 'stage', None) == 'compile':
                print(f'MUTATION NOCOMPILE {name}')
                continue
            failed = result.returncode != 0
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTANTS)} killed')
        if killed != len(MUTANTS):
            return 1
    print('host_adapterlog_routed_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
