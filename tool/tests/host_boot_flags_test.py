#!/usr/bin/env python3
"""Host test of adapter.core.BootFlags: the AOSP aconfig flags read through framework.jar's jarjar names.

BootFlags is compiled as is with small fixtures: adapter.core.AdapterLog (records [PARTIAL] lines) and, per scenario,
com.android.internal.hidden_from_bootclasspath.<package>.Flags classes.
  - present: every flag returns the jarjar class's answer (the opposite of its build value, so a constant cannot pass),
    the jarjar method runs once per flag however often and from however many threads (16 at once) it is read, and
    nothing is logged;
  - absent: every flag returns its AOSP 17 build value, and one [PARTIAL] line per flag names the jarjar class, even
    when the flag is read again;
  - broken: a jarjar class that lacks the method, one whose method throws, one whose static initializer throws
    (ExceptionInInitializerError, a LinkageError) and one whose method returns a non-boolean: build value, logged;
  - error: a static initializer that throws AssertionError: build value, logged; one that throws OutOfMemoryError and a
    method that throws StackOverflowError: the VirtualMachineError reaches the caller, and a later read retries;
  - stale: a claim left by a thread that has finished is released by the next reader, which then resolves the jarjar
    answer; a claim held by a live thread is not taken over (that read gets the build value);
  - reentrant: a Flags.<clinit> that reads its own flag gets the build value (no recursion), and two whose
    initializers read each other's flag on two threads at once both finish (no deadlock; a 60 s watchdog).
Pins, always: the (package, method, build value) table in BootFlags.java equals BUILD_VALUES, each value checked in with
its provenance (the generated Flags.java of the AOSP 17 cp2a build on the build host and its sha256, GENERATED); every accessor
reads its own flag; the pinned BCP list (tool/tests/data/bcp_classes.txt.gz) defines every jarjar class.  When the AOSP
tree with those generated sources is present (AOSP_ROOT), each Flags.java must still have the pinned sha256 and answer the
pinned value.
Why the AOSP cross-check may be skipped: the eight values and their provenance are checked in (BUILD_VALUES, GENERATED) and
asserted unconditionally against BootFlags' table, so a wrong fallback fails everywhere; the generated sources only exist in
a built AOSP tree, and when present they are re-verified as an extra (Copilot, #209 r2 triage).
Run: python3 tool/tests/host_boot_flags_test.py [--selftest-mutations]   (needs a JDK: hostreq.jdk_bin; SKIP rc 77 without one)
"""
import gzip
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'src/framework/app-bridge/core/java/BootFlags.java'
PINNED = ROOT / 'tool/tests/data/bcp_classes.txt.gz'
HIDDEN = 'com.android.internal.hidden_from_bootclasspath.'
# (aconfig package, accessor) -> AOSP 17 build value; the generated library that answers it in the AOSP build.
BUILD_VALUES = {
    ('android.app.admin.flags', 'removeDeviceAdminFeatureChecks'): (True, 'device_policy_aconfig_flags_lib'),
    ('android.app.usage', 'getAppBytesByDataTypeApi'): (True, 'android.app.usage.flags-aconfig-java'),
    ('com.android.media.flags', 'enablePrivilegedRoutingForMediaRoutingControl'):
        (True, 'com.android.media.flags.bettertogether-aconfig-java'),
    ('com.android.media.flags', 'hideBtAddressFromAppsWithoutBtPermission'):
        (False, 'com.android.media.flags.bettertogether-aconfig-java'),
    ('com.android.media.flags', 'enableMirroringInMediaRouter2'):
        (False, 'com.android.media.flags.bettertogether-aconfig-java'),
    ('com.android.media.flags', 'enableFullScanWithMediaContentControl'):
        (True, 'com.android.media.flags.bettertogether-aconfig-java'),
    ('com.android.media.flags', 'enableRouteVisibilityControlApi'):
        (True, 'com.android.media.flags.bettertogether-aconfig-java'),
    ('android.view.flags', 'redactWebOtpSmsApi'): (True, 'android.view.flags-aconfig-java'),
}
GEN = 'out/soong/.intermediates/frameworks/base/%s/android_common/gen/%s.srcjar'
# library -> sha256 of its generated Flags.java (AOSP 17.0.0_r1 build, lunch oh_adapter-cp2a, 2026-11-22)
GENERATED = {
    'device_policy_aconfig_flags_lib': '2f3b13cb2a694ac2cd639df2fe068d53511d3d1c89213263813b624b16e1326b',
    'android.app.usage.flags-aconfig-java': 'd252e9cdd51156e083f306595c39f87daa29326143b45f237258156c492324a0',
    'com.android.media.flags.bettertogether-aconfig-java': 'f590bad83471e81bf51056b3653c720eca24cd846dd88d9227c16f27f25fe17c',
    'android.view.flags-aconfig-java': 'c3af68d6326b1172f5e76929bda15b0fbf447eee292d0d27b6ea6804245e856a',
}

ADAPTER_LOG = '''package adapter.core;
public final class AdapterLog {
    public static final java.util.List<String> partials = new java.util.ArrayList<>();
    public static void partial(String tag, String msg) { partials.add(tag + " [PARTIAL] " + msg); }
}
'''


def flags_class(pkg, body):
    return 'package %s%s;\npublic final class Flags {\n%s\n}\n' % (HIDDEN, pkg, body)


def present_fixtures():
    out = {}
    for (pkg, name), (value, _) in BUILD_VALUES.items():
        out.setdefault(pkg, []).append('    public static int %sReads;\n    public static boolean %s() { %sReads++; return %s; }'
                                       % (name, name, name, 'false' if value else 'true'))
    return {pkg: flags_class(pkg, '\n'.join(body)) for pkg, body in out.items()}


BROKEN = {   # package -> a jarjar class that cannot answer
    'android.app.admin.flags': '    public static boolean somethingElse() { return false; }',
    'android.app.usage': '    public static boolean getAppBytesByDataTypeApi() { throw new IllegalStateException("x"); }',
    'com.android.media.flags': '    static { if (true) throw new RuntimeException("init"); }\n'
                               + '\n'.join('    public static boolean %s() { return true; }' % n
                                           for (p, n) in BUILD_VALUES if p == 'com.android.media.flags'),
    'android.view.flags': '    public static Object redactWebOtpSmsApi() { return "yes"; }',
}


ERROR = {   # package -> a jarjar class whose initializer or method throws an Error
    'com.android.media.flags': '    static { if (true) throw new AssertionError("init"); }\n'
                               + '\n'.join('    public static boolean %s() { return true; }' % n
                                           for (p, n) in BUILD_VALUES if p == 'com.android.media.flags'),
    'android.view.flags': '    static { if (true) throw new OutOfMemoryError("init"); }\n'
                          '    public static boolean redactWebOtpSmsApi() { return false; }',
    'android.app.usage': '    public static boolean getAppBytesByDataTypeApi() { throw new StackOverflowError("x"); }',
}
HARNESS_ERROR = """import adapter.core.AdapterLog;
import adapter.core.BootFlags;
public class Main {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] a) {
        check(BootFlags.removeDeviceAdminFeatureChecks(), "error: absent admin flag -> build value");
        check(BootFlags.enablePrivilegedRoutingForMediaRoutingControl() && !BootFlags.hideBtAddressFromAppsWithoutBtPermission()
                && !BootFlags.enableMirroringInMediaRouter2() && BootFlags.enableFullScanWithMediaContentControl()
                && BootFlags.enableRouteVisibilityControlApi(), "error: AssertionError in <clinit> -> build values");
        boolean oom = false;
        try { BootFlags.redactWebOtpSmsApi(); } catch (OutOfMemoryError e) { oom = true; }
        check(oom, "error: OutOfMemoryError from <clinit> reaches the caller");
        check(BootFlags.redactWebOtpSmsApi(), "error: the read after it retries and gets the build value");
        for (int i = 0; i < 2; i++) {
            boolean soe = false;
            try { BootFlags.getAppBytesByDataTypeApi(); } catch (StackOverflowError e) { soe = true; }
            check(soe, "error: StackOverflowError from the flag method reaches the caller, read " + i);
        }
        check(AdapterLog.partials.size() == 7, "error: 7 [PARTIAL] lines (admin, 5 media, view retry) " + AdapterLog.partials);
        System.out.println("scenario error: OK");
    }
}
"""
HARNESS_STALE = """import adapter.core.AdapterLog;
import adapter.core.BootFlags;
import java.util.concurrent.atomic.AtomicReference;
public class Main {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    @SuppressWarnings("unchecked")
    static AtomicReference<Object> state(String flag) throws Exception {
        java.lang.reflect.Field f = BootFlags.class.getDeclaredField(flag);
        f.setAccessible(true);
        Object o = f.get(null);
        java.lang.reflect.Field s = o.getClass().getDeclaredField("mState");
        s.setAccessible(true);
        return (AtomicReference<Object>) s.get(o);
    }
    public static void main(String[] a) throws Exception {
        Thread dead = new Thread(() -> { });
        dead.start();
        dead.join();
        state("REDACT_WEB_OTP_SMS_API").set(dead);
        check(!BootFlags.redactWebOtpSmsApi(), "stale: a finished thread's claim released, the jarjar answer read");
        check(state("REDACT_WEB_OTP_SMS_API").get() == Boolean.FALSE, "stale: the answer is published");
        Thread live = new Thread(() -> { try { Thread.sleep(600000); } catch (InterruptedException e) { } });
        live.setDaemon(true);
        live.start();
        state("ENABLE_ROUTE_VISIBILITY_CONTROL_API").set(live);
        check(BootFlags.enableRouteVisibilityControlApi(), "stale: a live claim is not taken over (build value)");
        check(state("ENABLE_ROUTE_VISIBILITY_CONTROL_API").get() == live, "stale: the live claim stays");
        live.interrupt();
        check(AdapterLog.partials.isEmpty(), "stale: nothing logged " + AdapterLog.partials);
        System.out.println("scenario stale: OK");
    }
}
"""
REENTRANT = {   # admin re-enters its own flag; media and view read each other's flag from their initializers
    'android.app.admin.flags': '    public static Boolean seen;\n'
        '    static { seen = adapter.core.BootFlags.removeDeviceAdminFeatureChecks(); }\n'
        '    public static boolean removeDeviceAdminFeatureChecks() { return false; }',
    'com.android.media.flags': '    public static Boolean seen;\n'
        '    static { try { Thread.sleep(300); } catch (InterruptedException e) { }\n'
        '             seen = adapter.core.BootFlags.redactWebOtpSmsApi(); }\n'
        + '\n'.join('    public static boolean %s() { return %s; }' % (n, 'false' if v else 'true')
                    for (p, n), (v, _) in BUILD_VALUES.items() if p == 'com.android.media.flags'),
    'android.view.flags': '    public static Boolean seen;\n'
        '    static { try { Thread.sleep(300); } catch (InterruptedException e) { }\n'
        '             seen = adapter.core.BootFlags.enableRouteVisibilityControlApi(); }\n'
        '    public static boolean redactWebOtpSmsApi() { return false; }',
}
HARNESS_REENTRANT = """import adapter.core.BootFlags;
public class Main {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] a) throws Exception {
        String H = "com.android.internal.hidden_from_bootclasspath.";
        check(!BootFlags.removeDeviceAdminFeatureChecks(), "reentrant: the jarjar answer after its <clinit> re-entered");
        check(com.android.internal.hidden_from_bootclasspath.android.app.admin.flags.Flags.seen == Boolean.TRUE,
                "reentrant: the re-entrant read got the build value");
        Thread t1 = new Thread(BootFlags::enableRouteVisibilityControlApi);
        Thread t2 = new Thread(BootFlags::redactWebOtpSmsApi);
        t1.setDaemon(true); t2.setDaemon(true);
        t1.start(); t2.start();
        t1.join(60000); t2.join(60000);
        check(!t1.isAlive() && !t2.isAlive(), "reentrant: two initializers reading each other's flag deadlocked");
        check(!BootFlags.enableRouteVisibilityControlApi() && !BootFlags.redactWebOtpSmsApi(),
                "reentrant: both flags then answer from their jarjar classes");
        System.out.println("scenario reentrant: OK");
    }
}
"""


def harness(scenario):
    calls = '\n'.join(
        '        check(BootFlags.%s() == %s, "%s %s");' % (
            name, ('false' if value else 'true') if scenario == 'present' else ('true' if value else 'false'),
            scenario, name)
        for (_, name), (value, _) in BUILD_VALUES.items())
    reads = '\n'.join('        check(%s%s.Flags.%sReads == 1, "present: %s read through the jarjar class once, then cached");'
                      % (HIDDEN, pkg, name, name) for (pkg, name) in BUILD_VALUES) if scenario == 'present' else ''
    logged = ('        check(AdapterLog.partials.isEmpty(), "present: nothing logged " + AdapterLog.partials);'
              if scenario == 'present' else
              '        check(AdapterLog.partials.size() == %d, "%s: one [PARTIAL] per flag " + AdapterLog.partials);\n'
              '        for (String l : AdapterLog.partials) check(l.startsWith("OH_BootFlags [PARTIAL] %s")'
              ' && l.contains(".Flags.") && l.contains("using the AOSP 17 build value"), "%s: line " + l);'
              % (len(BUILD_VALUES), scenario, HIDDEN, scenario))
    return '''import adapter.core.AdapterLog;
import adapter.core.BootFlags;
public class Main {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] a) throws Exception {
        // 16 threads take the first read of one flag together
        java.util.concurrent.CountDownLatch go = new java.util.concurrent.CountDownLatch(1);
        Thread[] ts = new Thread[16];
        for (int i = 0; i < ts.length; i++) {
            ts[i] = new Thread(() -> { try { go.await(); } catch (InterruptedException e) { return; } BootFlags.redactWebOtpSmsApi(); });
            ts[i].start();
        }
        go.countDown();
        for (Thread t : ts) t.join();
%s
%s
%s
%s
        System.out.println("scenario %s: OK");
    }
}
''' % (calls, calls, reads, logged, scenario)


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def find_jdk():
    return hostreq.jdk_bin('host_boot_flags_test.py')   # a JDK that runs here, else SKIP (T121)


def run_scenario(jdk, source, scenario):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        main = {'error': HARNESS_ERROR, 'reentrant': HARNESS_REENTRANT, 'stale': HARNESS_STALE}.get(scenario) \
            or harness(scenario)
        files = {'adapter/core/BootFlags.java': source, 'adapter/core/AdapterLog.java': ADAPTER_LOG, 'Main.java': main}
        fx = {'present': present_fixtures(), 'stale': present_fixtures(), 'broken': {p: flags_class(p, b) for p, b in BROKEN.items()},
              'error': {p: flags_class(p, b) for p, b in ERROR.items()},
              'reentrant': {p: flags_class(p, b) for p, b in REENTRANT.items()}}.get(scenario, {})
        for pkg, text in fx.items():
            files[(HIDDEN + pkg).replace('.', '/') + '/Flags.java'] = text
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        out = root / 'classes'
        r = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)] + [str(root / f) for f in files],
                           capture_output=True, text=True)
        if r.returncode:
            return 'compile', r
        try:
            return 'run', subprocess.run([str(jdk / 'java'), '-cp', str(out), 'Main'], capture_output=True, text=True,
                                         timeout=120)
        except subprocess.TimeoutExpired:
            return 'run', subprocess.CompletedProcess([], 124, '', 'scenario %s hung (120 s)' % scenario)


FLAG_DECL = r'private static final Flag (\w+) =\s*new Flag\("([\w.]+)", "(\w+)", (true|false)\);'
ACCESSOR = r'public static boolean (\w+)\(\) \{\s*return (\w+)\.get\(\);'


def source_table(source):
    return {(pkg, method): value == 'true' for _, pkg, method, value in re.findall(FLAG_DECL, source)}


def pin_checks(source):
    fails = []
    table = source_table(source)
    want = {k: v for k, (v, _) in BUILD_VALUES.items()}
    if table != want:
        fails.append('FAIL BootFlags table %s != BUILD_VALUES %s' % (sorted(table.items()), sorted(want.items())))
    consts = {c: method for c, _, method, _ in re.findall(FLAG_DECL, source)}
    accessors = re.findall(ACCESSOR, source)
    if sorted(c for _, c in accessors) != sorted(consts):
        fails.append('FAIL BootFlags accessors %s do not read each flag once (%s)' % (accessors, sorted(consts)))
    for name, const in accessors:
        if consts.get(const) != name:
            fails.append('FAIL BootFlags.%s reads %s (%s)' % (name, const, consts.get(const)))
    if set(lib for _, lib in BUILD_VALUES.values()) != set(GENERATED):
        fails.append('FAIL BUILD_VALUES libraries %s have no pinned provenance in GENERATED'
                     % sorted(set(lib for _, lib in BUILD_VALUES.values()) ^ set(GENERATED)))
    if 'static final String HIDDEN = "%s";' % HIDDEN not in source:
        fails.append('FAIL BootFlags.HIDDEN is not %s' % HIDDEN)
    if not PINNED.is_file():
        return fails + ['FAIL pinned BCP list %s missing' % PINNED]
    with gzip.open(PINNED, 'rt') as f:
        pinned = {line.rstrip('\n').split('\t')[1] for line in f if not line.startswith('#')}
    for pkg in sorted({p for p, _ in BUILD_VALUES}):
        desc = 'L%s/Flags;' % (HIDDEN + pkg).replace('.', '/')
        if desc not in pinned:
            fails.append('FAIL pinned BCP list lacks %s' % desc)
        if 'L%s/Flags;' % pkg.replace('.', '/') in pinned:
            fails.append('FAIL pinned BCP list defines the original %s.Flags: BootFlags is not needed for it' % pkg)
    aosp = Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp'))
    pins = 0
    for (pkg, name), (value, lib) in BUILD_VALUES.items():
        jar = aosp / (GEN % (lib, lib))
        if not jar.is_file():
            continue
        with zipfile.ZipFile(jar) as z:
            raw = z.read(pkg.replace('.', '/') + '/Flags.java')
        text = raw.decode()
        if hashlib.sha256(raw).hexdigest() != GENERATED[lib]:
            fails.append('FAIL %s: Flags.java sha256 %s != pinned %s; re-derive BUILD_VALUES and GENERATED'
                         % (jar, hashlib.sha256(raw).hexdigest(), GENERATED[lib]))
        m = re.search(r'public static boolean %s\(\) \{\s*return (true|false);' % name, text)
        if not m:
            fails.append('FAIL %s: %s.%s is not a read-only constant there' % (jar, pkg, name))
        elif (m.group(1) == 'true') != value:
            fails.append('FAIL %s: %s.%s builds %s, BUILD_VALUES says %s' % (jar, pkg, name, m.group(1), value))
        pins += 1
    print('AOSP generated-source pins: %d of %d checked%s' % (pins, len(BUILD_VALUES),
                                                           '' if pins else ' (set AOSP_ROOT to the built AOSP 17 tree)'))
    return fails


def check(jdk, source):
    fails = pin_checks(source)
    for scenario in ('present', 'absent', 'broken', 'error', 'stale', 'reentrant'):
        stage, r = run_scenario(jdk, source, scenario)
        if r.returncode:
            fails.append('FAIL %s scenario %s: %s' % (stage, scenario, (r.stdout + r.stderr).strip()[-600:]))
    return fails


MUTATIONS = [
    ('build value flipped', 'new Flag("android.app.admin.flags", "removeDeviceAdminFeatureChecks", true)',
     'new Flag("android.app.admin.flags", "removeDeviceAdminFeatureChecks", false)'),
    ('original names read', 'String cls = HIDDEN + flagPackage + ".Flags";', 'String cls = flagPackage + ".Flags";'),
    ('wrong package', 'new Flag("android.view.flags", "redactWebOtpSmsApi", true)', 'new Flag("android.view", "redactWebOtpSmsApi", true)'),
    ('answer not cached', '            mState.set(v);\n', '            mState.set(null);\n'),
    ('accessor reads another flag', 'return REDACT_WEB_OTP_SMS_API.get();', 'return ENABLE_ROUTE_VISIBILITY_CONTROL_API.get();'),
    ('a read during resolution waits', 'return now instanceof Boolean ? (Boolean) now : mBuildValue;',
     'while (!(mState.get() instanceof Boolean)) { Thread.yield(); }\n                return (Boolean) mState.get();'),
    ('AssertionError escapes', '        } catch (Throwable e) {\n',
     '        } catch (Throwable e) {\n            if (e instanceof AssertionError) throw (Error) e;\n'),
    ('a throwing flag escapes', '        } catch (Throwable e) {\n',
     '        } catch (Throwable e) {\n            if (e instanceof InvocationTargetException) throw new RuntimeException(e);\n'),
    ('VirtualMachineError swallowed', 'if (c instanceof VirtualMachineError || c instanceof ThreadDeath) {',
     'if (c instanceof ThreadDeath) {'),
    ('method Errors not unwrapped', 'Throwable c = e instanceof InvocationTargetException ? e.getCause() : e;',
     'Throwable c = e;'),
    ('claim kept after an Error', '                    if (!published) {', '                    if (false) {'),
    ('a dead claim never released', 'if (s instanceof Thread && s != me && !((Thread) s).isAlive() && attempt == 0) {',
     'if (false) {'),
    ('a live claim taken over', 'if (s instanceof Thread && s != me && !((Thread) s).isAlive() && attempt == 0) {',
     'if (s instanceof Thread && s != me && attempt == 0) {'),
    ('fallback not logged', '            AdapterLog.partial(TAG, cls', '            if (false) AdapterLog.partial(TAG, cls'),
]


def main():
    source = SRC.read_text()
    jdk = find_jdk()
    fails = check(jdk, source)
    for f in fails:
        print(f)
    if fails:
        print('host_boot_flags_test: FAIL (%d)' % len(fails))
        return 1
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTATIONS:
            if source.count(old) != 1:
                print('MUTATION BADPAT %s (%d)' % (name, source.count(old)))
                continue
            got = check(jdk, source.replace(old, new))
            # killed: a check failed on code that compiles (a compile error is not a kill)
            dead = bool(got) and not any(f.startswith('FAIL compile') for f in got)
            killed += dead
            print('MUTATION %s %s%s' % ('KILLED' if dead else 'SURVIVED', name, '' if dead else ' %s' % got[:2]))
        print('mutations: %d/%d killed' % (killed, len(MUTATIONS)))
        if killed != len(MUTATIONS):
            return 1
    print('host_boot_flags_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
