#!/usr/bin/env python3
"""Compile and exercise the production adapter and AOSP client method excerpts.

The adapter jar build separately compiles the complete Binder service. This test
uses AOSP_ROOT (or ~/aosp or ~/aosp) and a host JDK.
Run: python3 tool/tests/host_telephony_country_iso_test.py [--selftest-mutations]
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
from routed_fixture import ROUTED_MEMBERS  # noqa: E402
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / 'src/framework/app-bridge/telephony/java/TelephonyManagerAdapter.java'
TELEPHONY = 'frameworks/base/telephony/java/android/telephony/TelephonyManager.java'


def excerpt(source, signature):
    matches = re.findall(r'^    public ' + signature + r' \{\n.*?^    \}', source, re.M | re.S)
    if len(matches) != 1:
        raise ValueError(f'Expected one method matching {signature}, got {len(matches)}')
    return matches[0]


HARNESS = r'''
import android.os.RemoteException;

public class CountryIsoTest {
    interface ITelephony {
        String getNetworkCountryIsoForPhone(int slot) throws RemoteException;
    }

    static class AdapterLog {
''' + ROUTED_MEMBERS + r'''
    }

    static class SubscriptionManager {
        static final int DEFAULT_SIM_SLOT_INDEX = Integer.MAX_VALUE;
        static boolean isValidSlotIndex(int slot) { return slot == 0; }
    }

    static class Client {
        ITelephony binder;
        ITelephony getITelephony() { return binder; }
        int getSlotIndex() { return SubscriptionManager.DEFAULT_SIM_SLOT_INDEX; }
        %s
        %s
    }

    static class Adapter implements ITelephony {
        %s
    }

    static void check(boolean ok, String name) {
        if (!ok) throw new AssertionError(name);
    }

    public static void main(String[] args) {
        Client client = new Client();
        check("".equals(client.getNetworkCountryIso()), "missing Binder fallback");
        client.binder = new Adapter();
        check("".equals(client.getNetworkCountryIso()), "default slot on the adapter");
        check("".equals(client.getNetworkCountryIso(0)), "valid explicit slot on the adapter");
        check(AdapterLog.routedLines.equals(java.util.List.of("phone.getNetworkCountryIsoForPhone[DEFAULT] result=str(0)")),
                "one gate line: " + AdapterLog.routedLines);
        client.binder = slot -> { throw new AssertionError("invalid slot reached Binder"); };
        try {
            client.getNetworkCountryIso(-1);
            throw new AssertionError("expected IllegalArgumentException for invalid slot");
        } catch (IllegalArgumentException expected) {
            check("invalid slot index -1".equals(expected.getMessage()), "invalid explicit slot");
        }
        client.binder = slot -> { throw new RemoteException(); };
        check("".equals(client.getNetworkCountryIso()), "RemoteException fallback");
        System.out.println("passed=6 failed=0");
    }
}
'''


MUTATIONS = [
    ('missing country returns null', 'return null;'),
    ('fabricated country', 'return "hk";'),
    ('feature exception in the no-phone configuration', 'throw new UnsupportedOperationException();'),
]
ROUTED_MUTATIONS = [
    ('log a constant length', '"str", iso.length()', '"str", 2'),
    ('skip the gate line', 'if (ev != null) ev.size(', 'if (false) ev.size('),
]
ROUTED_KEY = (r'private static final AdapterLog\.RoutedKey ROUTED_COUNTRY_ISO =\s*'
              r'AdapterLog\.routedKey\("phone", "getNetworkCountryIsoForPhone", "DEFAULT"\);')


def run(jdk, client, adapter):
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        stub = work / 'android/os/RemoteException.java'
        stub.parent.mkdir(parents=True)
        stub.write_text('package android.os; public class RemoteException extends Exception {}\n')
        source = work / 'CountryIsoTest.java'
        source.write_text(HARNESS % (*client, adapter))
        subprocess.run([str(jdk / 'javac'), '-d', td, str(source), str(stub)], check=True)
        return subprocess.run([str(jdk / 'java'), '-cp', td, 'CountryIsoTest'],
                              capture_output=True, text=True)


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


def adapter_excerpt():
    """(the adapter excerpt the fixture compiles, '') or (None, the failure)"""
    production = ADAPTER.read_text()
    key = re.findall(ROUTED_KEY, production)
    if len(key) != 1:
        return None, 'FAIL production must declare ROUTED_COUNTRY_ISO once with the phone DEFAULT case'
    adapter = excerpt(production,
                      r'java\.lang\.String getNetworkCountryIsoForPhone\(int \w+\) throws android\.os\.RemoteException')
    return adapter + '\n        ' + key[0], ''


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in the adapter excerpt
        adapter, why = adapter_excerpt()
        for label, old, new in [(label, 'return iso;', r) for label, r in MUTATIONS] + ROUTED_MUTATIONS:
            mutanchors.check(label, adapter or '', old)
        mutanchors.done(len(MUTATIONS) + len(ROUTED_MUTATIONS))
    aosp = os.environ.get('AOSP_ROOT')
    bases = [Path(aosp)] if aosp else [Path.home() / 'aosp', Path('~/aosp')]
    aosp_root = next((base for base in bases if (base / TELEPHONY).is_file()), None)
    if aosp_root is None:
        print('FAIL AOSP TelephonyManager.java is missing, set AOSP_ROOT')
        return 1
    text = (aosp_root / TELEPHONY).read_text()
    client = [excerpt(text, r'String getNetworkCountryIso\(' + arg + r'\)') for arg in ('', 'int slotIndex')]
    adapter, why = adapter_excerpt()
    if adapter is None:
        print(why)
        return 1
    jdk = find_jdk(aosp_root)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    result = run(jdk, client, adapter)
    if result.returncode:
        print(result.stderr, end='')
        return result.returncode
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        mutants = [(label, 'return iso;', replacement) for label, replacement in MUTATIONS] + ROUTED_MUTATIONS
        if any(adapter.count(old) != 1 for _, old, _ in mutants):
            print('FAIL mutation target must occur once')
            return 1
        killed = 0
        for label, old, new in mutants:
            result = run(jdk, client, adapter.replace(old, new))
            failed = result.returncode != 0 and bool(re.search(r'AssertionError|UnsupportedOperationException', result.stderr))
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {label}')
        print(f'mutations: {killed}/{len(mutants)} killed')
        if killed != len(mutants):
            return 1
    print('host_telephony_country_iso_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
