#!/usr/bin/env python3
"""Compile and exercise the real BootCountSetting with a fixture OH reader."""

from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402
import hostreq  # noqa: E402
import os  # noqa: E402  (T194)
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge/contentprovider/java'

FIXTURES = {
    'android/os/Bundle.java': '''package android.os;
public final class Bundle extends java.util.HashMap<String, String> {
    public void putString(String key, String value) { put(key, value); }
}
''',
    'android/provider/Settings.java': '''package android.provider;
public final class Settings {
    public static final String AUTHORITY = "settings";
    public static final String CALL_METHOD_GET_GLOBAL = "GET_global";
    public static final String CALL_METHOD_PUT_GLOBAL = "PUT_global";
    public static final String CALL_METHOD_DELETE_GLOBAL = "DELETE_global";
    public static final class Global { public static final String BOOT_COUNT = "boot_count"; }
}
''',
    'adapter/core/AdapterLog.java': with_routed('''package adapter.core;
public final class AdapterLog {
    public static void partial(String tag, String message) {}
}
'''),
    'adapter/packagemanager/PackageManagerAdapter.java': '''package adapter.packagemanager;
public final class PackageManagerAdapter {
    public static String bootCount;
    public static int reads;
    public static String getOhSystemProperty(String key, String defaultValue) {
        reads++;
        if (!"persist.startup.bootcount".equals(key)) throw new AssertionError("wrong OH key");
        return bootCount == null ? defaultValue : bootCount;
    }
}
''',
    'adapter/contentprovider/Probe.java': '''package adapter.contentprovider;
import android.os.Bundle;
import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;
import java.util.Objects;

public final class Probe {
    private static int passed;

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
        passed++;
    }

    private static void read(String raw, String expected) {
        PackageManagerAdapter.bootCount = raw;
        Bundle reply = BootCountSetting.call("settings", "GET_global", "boot_count");
        check(reply != null && reply.size() == 1 && reply.containsKey("value")
                && Objects.equals(expected, reply.get("value")), "read with OH value " + raw);
    }

    private static void reject(String method) {
        try {
            BootCountSetting.call("settings", method, "boot_count");
        } catch (SecurityException expected) {
            passed++;
            return;
        }
        throw new AssertionError("Global boot count write accepted: " + method);
    }

    public static void main(String[] ignored) {
        check(BootCountSetting.call("other", "GET_global", "boot_count") == null, "other authority");
        check(BootCountSetting.call("settings", "GET_secure", "boot_count") == null, "secure table");
        check(BootCountSetting.call("settings", "GET_system", "boot_count") == null, "system table");
        check(BootCountSetting.call("settings", "GET_global", "other") == null, "other key");
        check(BootCountSetting.call("settings", null, "boot_count") == null, "null method");
        check(BootCountSetting.call("settings", "PUT_global", "other") == null, "other write");
        reject("PUT_global");
        reject("DELETE_global");
        check(PackageManagerAdapter.reads == 0, "only a boot count read queries OH");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "settings.boot_count[WRITE] result=throw:SecurityException")), "one WRITE line: " + AdapterLog.routedLines);
        read("17", "17");
        read("0", "0");
        read("18", "18");
        read("2147483647", "2147483647");
        read(null, null);
        read("", null);
        read("-1", null);
        read("2147483648", null);
        read("oops", null);
        check(PackageManagerAdapter.reads == 9, "fresh read for each request, none for logging");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "settings.boot_count[WRITE] result=throw:SecurityException",
                "settings.boot_count[GET] result=17 source=OH_PERSIST_STARTUP_BOOTCOUNT")),
                "one GET line with the returned (non-zero) counter: " + AdapterLog.routedLines);
        System.out.println("passed=" + passed + " failed=0");
    }
}
''',
}

MUTATIONS = [
    ('wrong OH parameter', 'persist.startup.bootcount', 'persist.startup.fakecount'),
    ('accept another authority', '!Settings.AUTHORITY.equals(authority) || ', ''),
    ('accept any GET table', '!Settings.CALL_METHOD_GET_GLOBAL.equals(method)',
     'method == null || !method.startsWith("GET_")'),
    ('permit DELETE', 'Settings.CALL_METHOD_DELETE_GLOBAL.equals(method)', 'false'),
    ('invent zero on failure', 'String value = null;', 'String value = "0";'),
    ('accept negative count', 'count >= 0', 'true'),
    ('log a re-read counter', 'ev.num(AdapterLog.RoutedField.RESULT, count);',
     'ev.num(AdapterLog.RoutedField.RESULT, Integer.parseInt(PackageManagerAdapter.getOhSystemProperty(OH_BOOT_COUNT, "0")));'),
    ('log a constant counter', 'ev.num(AdapterLog.RoutedField.RESULT, count);', 'ev.num(AdapterLog.RoutedField.RESULT, 0);'),
    ('one case for reads and writes', '"boot_count", "GET");', '"boot_count", "WRITE");'),
]


def find_jdk():
    return hostreq.jdk_bin('host_boot_count_test.py')   # a JDK that runs here, else SKIP (T121)


def run(jdk, source):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in {**FIXTURES, 'adapter/contentprovider/BootCountSetting.java': source}.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        subprocess.run([jdk / 'javac', '-d', root, *root.rglob('*.java')], check=True)
        return subprocess.run([jdk / 'java', '-cp', root, 'adapter.contentprovider.Probe'],
                              capture_output=True, text=True)


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in BootCountSetting.java
        source = (BRIDGE / 'BootCountSetting.java').read_text()
        for name, old, new in MUTATIONS:
            mutanchors.check(name, source, old)
        mutanchors.done(len(MUTATIONS))
    jdk = find_jdk()
    source = (BRIDGE / 'BootCountSetting.java').read_text()
    bridge = (BRIDGE / 'ContentProviderBridge.java').read_text().split('public Bundle call(', 1)[1]
    hook = 'Bundle bootCount = BootCountSetting.call(authority, method, arg);'
    if hook not in bridge.partition('if (!ensureConnected())')[0] or 'return bootCount;' not in bridge:
        print('FAIL ContentProviderBridge must dispatch the boot count before connecting to DataShare')
        return 1
    result = run(jdk, source)
    if result.returncode:
        print(result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTATIONS:
            if source.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, source.replace(old, new))
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_boot_count_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
