#!/usr/bin/env python3
"""Run AOSP TelephonyManager client methods against a missing phone service and the adapter.

On an AOSP device without FEATURE_TELEPHONY the "phone" service is not published, so each
TelephonyManager method takes its null-service branch.  This test excerpts the real client
methods from AOSP 17, runs each once with a null ITelephony (the AOSP answer) and once with the
production TelephonyManagerAdapter methods, and requires the same outcome.  The two documented
remainders are asserted exactly, so any change to them is seen.

In-process assumption: OHServiceManager hands the app the adapter object itself, so the client's
ITelephony.Stub.asInterface returns it and a RemoteException thrown by getCellLocation or
purchasePremiumCapability reaches the client's catch.  The harness client goes through the same
asInterface and fails on anything but the local object.  Over a real Binder a RemoteException
cannot be written into the reply; this test does not prove cross-process marshalling.
Run: python3 tool/tests/host_telephony_null_path_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / 'src/framework/app-bridge/telephony/java/TelephonyManagerAdapter.java'
TM = 'frameworks/base/telephony/java/android/telephony/TelephonyManager.java'
TSM = 'frameworks/base/telephony/java/android/telephony/TelephonyScanManager.java'

# (signature regex, source) for each client method excerpted verbatim.
CLIENT_METHODS = [
    (r'public CellLocation getCellLocation\(\)', TM),
    (r'public @TtyMode int getCurrentTtyMode\(\)', TM),
    (r'public boolean setPreferredNetworkType\(int subId,', TM),
    (r'public boolean setPreferredNetworkTypeToGlobal\(\)', TM),
    (r'public boolean setPreferredNetworkTypeToGlobal\(int subId\)', TM),
    (r'public boolean setPreferredNetworkTypeBitmask\(', TM),
    (r'public boolean setAllowedNetworkTypes\(', TM),
    (r'public void setAllowedNetworkTypesForReason\(', TM),
    (r'public static boolean isValidAllowedNetworkTypesReason\(', TM),
    (r'private long checkNetworkTypeBitmask\(', TM),
    (r'public void rebootModem\(\)', TM),
    (r'public boolean rebootRadio\(\)', TM),
    (r'public boolean nvResetConfig\(int resetType\)', TM),
    (r'public void purchasePremiumCapability\(', TM),
]
SCAN_METHOD = r'public NetworkScan requestNetworkScan\(int subId,'

# Adapter methods changed by this alignment, plus the helpers they use.
ADAPTER_METHODS = [
    r'public android\.telephony\.CellIdentity getCellLocation\(',
    r'public int requestNetworkScan\(',
    r'public void purchasePremiumCapability\(',
    r'public int getCurrentTtyMode\(',
    r'public boolean setAllowedNetworkTypesForReason\(',
    r'public boolean rebootModem\(',
    r'public boolean resetModemConfig\(',
]

FIXTURES = {
    'android/os/RemoteException.java': '''package android.os;
public class RemoteException extends Exception {
    public RemoteException() {}
    public RemoteException(String m) { super(m); }
    public RuntimeException rethrowAsRuntimeException() { throw new RuntimeException(this); }
    public RuntimeException rethrowFromSystemServer() { throw new RuntimeException(this); }
}''',
    'android/os/IBinder.java': '''package android.os;
public interface IBinder {
    interface DeathRecipient { void binderDied(); }
    default void linkToDeath(DeathRecipient r, int flags) throws RemoteException {}
}''',
    'android/os/Binder.java': 'package android.os;\npublic class Binder implements IBinder {}',
    'android/os/Messenger.java': 'package android.os;\npublic class Messenger {}',
    'android/telephony/CellLocation.java': '''package android.telephony;
public class CellLocation { public boolean isEmpty() { return false; } }''',
    'android/telephony/CellIdentity.java': '''package android.telephony;
public class CellIdentity { public CellLocation asCellLocation() { return new CellLocation(); } }''',
    'android/telephony/NetworkScanRequest.java': 'package android.telephony;\npublic class NetworkScanRequest {}',
    'com/android/internal/telephony/IIntegerConsumer.java': '''package com.android.internal.telephony;
public interface IIntegerConsumer {
    void accept(int result);
    abstract class Stub implements IIntegerConsumer {}
}''',
    'com/android/internal/telephony/ITelephony.java': '''package com.android.internal.telephony;
public interface ITelephony extends android.os.IBinder {
    android.telephony.CellIdentity getCellLocation(String a0, String a1) throws android.os.RemoteException;
    int getCurrentTtyMode() throws android.os.RemoteException;
    boolean setAllowedNetworkTypesForReason(int a0, int a1, long a2, String a3) throws android.os.RemoteException;
    boolean rebootModem(int a0) throws android.os.RemoteException;
    boolean resetModemConfig(int a0) throws android.os.RemoteException;
    void purchasePremiumCapability(int a0, IIntegerConsumer a1, int a2) throws android.os.RemoteException;
    int requestNetworkScan(int a0, boolean a1, android.telephony.NetworkScanRequest a2, android.os.Messenger a3,
            android.os.IBinder a4, String a5, String a6) throws android.os.RemoteException;
    default android.os.IBinder asBinder() { return this; }
    abstract class Stub {
        // The real asInterface returns the local object for an in-process binder.  A remote proxy is
        // not modelled: the RemoteException rows depend on the local adapter.
        public static ITelephony asInterface(android.os.IBinder b) {
            if (b == null) return null;
            if (b instanceof ITelephony) return (ITelephony) b;
            throw new AssertionError("remote proxy not modelled");
        }
    }
}''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public final class AdapterLog {
    public static String last;
    public static void partial(String tag, String msg) { last = "[PARTIAL] " + msg; }
    public static void i(String tag, String msg) { last = msg; }
    public static void stub(String tag, String msg) { last = "[STUB] " + msg; }
    public static SecurityException systemOnly(String tag, String m) { return new SecurityException(m); }
}''',
}

HARNESS = r'''
import adapter.core.AdapterLog;
import android.os.Binder;
import android.os.IBinder;
import android.os.Messenger;
import android.os.RemoteException;
import android.telephony.CellIdentity;
import android.telephony.CellLocation;
import android.telephony.NetworkScanRequest;
import com.android.internal.telephony.IIntegerConsumer;
import com.android.internal.telephony.ITelephony;
import java.util.Objects;
import java.util.concurrent.Executor;
import java.util.function.Consumer;

public class NullPathTest {
    static final String TAG = "test";
    static class Rlog {
        static void d(String t, String m) {}
        static void e(String t, String m) {}
        static void e(String t, String m, Throwable e) {}
    }
    static class Log { static void e(String t, String m, Throwable e) {} }
    static class TelephonyUtils { static final boolean IS_DEBUGGABLE = false; }
    static class RILConstants { static final int NETWORK_MODE_NR_LTE_CDMA_EVDO_GSM_WCDMA = 27; }
    static class RadioAccessFamily { static long getRafFromNetworkType(int t) { return 0x7fffL; } }

    static class TelephonyManager {
        static final int ALLOWED_NETWORK_TYPES_REASON_USER = 0, ALLOWED_NETWORK_TYPES_REASON_POWER = 1,
            ALLOWED_NETWORK_TYPES_REASON_CARRIER = 2, ALLOWED_NETWORK_TYPES_REASON_ENABLE_2G = 3,
            ALLOWED_NETWORK_TYPES_REASON_TEST = 4;
        static final long NETWORK_TYPE_BITMASK_LTE_CA = 1L << 18, NETWORK_TYPE_BITMASK_LTE = 1L << 12;
        static final int TTY_MODE_OFF = 0, PURCHASE_PREMIUM_CAPABILITY_RESULT_REQUEST_FAILED = 11;
        IBinder binder;
        ITelephony getITelephony() { return ITelephony.Stub.asInterface(binder); }
        String getOpPackageName() { return "own"; }
        String getAttributionTag() { return null; }
        int getSubId() { return 1; }
        int getSlotIndex() { return 0; }
        %CLIENT%
    }

    static class TelephonyScanManager {
        static final int INVALID_SCAN_ID = -1;
        static class NetworkScan { NetworkScan(int id, int sub) {} }
        interface NetworkScanCallback {}
        final java.util.Map<Integer, Object> mScanInfo = new java.util.HashMap<>();
        final Messenger mMessenger = new Messenger();
        final IBinder.DeathRecipient mDeathRecipient = () -> {};
        IBinder binder;
        ITelephony getITelephony() { return ITelephony.Stub.asInterface(binder); }
        void saveScanInfo(int id, NetworkScanRequest r, Executor e, NetworkScanCallback c) { mScanInfo.put(id, r); }
        %SCAN%
    }

    static class Adapter implements ITelephony {
        static final String TAG = "OH_TelephonyAdapter";
        private static void logStub(String m) { AdapterLog.stub(TAG, m); }
        // ITelephony.Default, which the production adapter delegates contract stubs to.
        static class ContractDefault {
            boolean rebootModem(int a0) { return false; }
            boolean resetModemConfig(int a0) { return false; }
        }
        private final ContractDefault mContract = new ContractDefault();
        %HELPERS%
        %ADAPTER%
    }

    static int passed;
    static void check(boolean ok, String name) { if (!ok) throw new AssertionError(name); passed++; }

    interface Call { Object run(TelephonyManager tm, TelephonyScanManager sm) throws Exception; }

    /** "ret:<value>" or "throw:<class>:<message>". */
    static String outcome(ITelephony binder, Call call) {
        TelephonyManager tm = new TelephonyManager();
        TelephonyScanManager sm = new TelephonyScanManager();
        tm.binder = binder;
        sm.binder = binder;
        try {
            return "ret:" + call.run(tm, sm);
        } catch (Throwable t) {
            if (t instanceof AssertionError) throw (AssertionError) t;
            return "throw:" + t.getClass().getName() + ":" + t.getMessage();
        }
    }

    /** Exception types the adapter shows where AOSP shows a different outcome. */
    static void tally(String aosp, String adapter) {
        String t = exceptionType(adapter);
        if (!aosp.equals(adapter) && !t.equals("-") && !t.equals(exceptionType(aosp))) beforeTally.merge(t, 1, Integer::sum);
    }

    static String exceptionType(String o) {
        return o.startsWith("throw:") ? o.split(":", 3)[1] : "-";
    }

    static boolean report = false;
    static final java.util.Map<String, Integer> beforeTally = new java.util.TreeMap<>();

    static void same(String name, Call call) {
        String aosp = outcome(null, call), adapter = outcome(new Adapter(), call);
        System.out.println("ROW\t" + name + "\t" + exceptionType(aosp) + "\t" + exceptionType(adapter) + "\t" + aosp + "\t" + adapter);
        tally(aosp, adapter);
        if (!report) check(aosp.equals(adapter), name + ": AOSP <" + aosp + "> adapter <" + adapter + ">");
    }

    static void remainder(String name, Call call, String aospWant, String adapterWant) {
        String aosp = outcome(null, call), adapter = outcome(new Adapter(), call);
        System.out.println("ROW\t" + name + "\t" + exceptionType(aosp) + "\t" + exceptionType(adapter) + "\t" + aosp + "\t" + adapter + "\tREMAINDER");
        tally(aosp, adapter);
        if (report) return;
        check(aosp.equals(aospWant), name + ": AOSP <" + aosp + ">");
        check(adapter.equals(adapterWant), name + ": adapter <" + adapter + ">");
    }

    public static void main(String[] args) {
        report = args.length > 0 && args[0].equals("--report");
        same("getCellLocation", (tm, sm) -> tm.getCellLocation());
        same("getCurrentTtyMode", (tm, sm) -> tm.getCurrentTtyMode());
        same("setPreferredNetworkTypeToGlobal", (tm, sm) -> tm.setPreferredNetworkTypeToGlobal());
        same("setPreferredNetworkType", (tm, sm) -> tm.setPreferredNetworkType(1, 10));
        same("setPreferredNetworkTypeBitmask", (tm, sm) -> tm.setPreferredNetworkTypeBitmask(1L << 18));
        same("setAllowedNetworkTypes", (tm, sm) -> tm.setAllowedNetworkTypes(1L));
        // Client-only: the reason check throws before the service is reached.
        same("setAllowedNetworkTypesForReason(bad reason, client-only)", (tm, sm) -> { tm.setAllowedNetworkTypesForReason(99, 1L); return null; });
        same("rebootRadio", (tm, sm) -> tm.rebootRadio());
        same("nvResetConfig", (tm, sm) -> tm.nvResetConfig(1));
        same("requestNetworkScan", (tm, sm) -> sm.requestNetworkScan(1, false, new NetworkScanRequest(),
                r -> { throw new AssertionError("executor used"); }, new TelephonyScanManager.NetworkScanCallback() {},
                "own", null));
        // AOSP reports RESULT_REQUEST_FAILED straight to the callback on the caller thread.
        same("purchasePremiumCapability", (tm, sm) -> {
            int[] got = {-1};
            Thread caller = Thread.currentThread();
            tm.purchasePremiumCapability(1, r -> { throw new AssertionError("executor used"); },
                    v -> { check(Thread.currentThread() == caller, "callback on caller thread"); got[0] = v; });
            return got[0];
        });
        // One ITelephony method serves four callers; false matches three of them.
        remainder("setAllowedNetworkTypesForReason", (tm, sm) -> { tm.setAllowedNetworkTypesForReason(0, 1L); return null; },
                "throw:java.lang.IllegalStateException:telephony service is null.", "ret:null");
        // rebootModem's two sibling callers need false; the public method throws its own RuntimeException.
        remainder("rebootModem", (tm, sm) -> { tm.rebootModem(); return null; },
                "throw:java.lang.IllegalStateException:telephony service is null.",
                "throw:java.lang.RuntimeException:Couldn't reboot modem (it may be not supported)");
        System.out.println("SUMMARY adapter exception types not thrown by AOSP on that path: " + beforeTally);
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTANTS = [
    ('getCellLocation returns the contract null', 'throw noPhoneService("getCellLocation");', 'return null;'),
    ('getCellLocation throws an unchecked exception', 'throw noPhoneService("getCellLocation");',
     'throw new IllegalStateException("no phone service");'),
    ('purchase never calls back', 'throw noPhoneService("purchasePremiumCapability");', 'return;'),
    ('purchase reports through the executor', 'throw noPhoneService("purchasePremiumCapability");',
     'a1.accept(11); return;'),
    ('scan id 0 leaves a dead scan', 'return INVALID_SCAN_ID;', 'return 0;'),
    ('TTY mode throws again', 'return TTY_MODE_OFF;', 'throw new SecurityException("getCurrentTtyMode");'),
    ('allowed types throw again', 'the public setter is silent where AOSP throws");\n        return false;',
     'the public setter is silent where AOSP throws");\n        throw new SecurityException("setAllowedNetworkTypesForReason");'),
    ('allowed types throw the public setter exception', 'the public setter is silent where AOSP throws");\n        return false;',
     'the public setter is silent where AOSP throws");\n        throw new IllegalStateException("telephony service is null.");'),
]


def method(source, signature):
    """The text of the one method whose declaration matches, from `public`/`private` to its brace."""
    found = [m.start() for m in re.finditer(r'^    (?:@\w+(?:\([^)]*\))?\s+)*' + signature, source, re.M)]
    if len(found) != 1:
        raise ValueError(f'expected one method {signature}, got {len(found)}')
    start = source.index(re.search(signature, source[found[0]:]).group(0), found[0])
    depth, i = 0, source.index('{', start)
    for j in range(i, len(source)):
        depth += {'{': 1, '}': -1}.get(source[j], 0)
        if depth == 0:
            return source[start:j + 1]
    raise ValueError(f'unterminated method {signature}')


def strip_annotations(text):
    return re.sub(r'@\w+(?:\([^)]*\))?\s*', '', text)


def build(aosp, adapter_text):
    tm = (aosp / TM).read_text()
    client = '\n'.join(strip_annotations(method((aosp / src).read_text() if src != TM else tm, sig))
                       for sig, src in CLIENT_METHODS)
    scan = strip_annotations(method((aosp / TSM).read_text(), SCAN_METHOD))
    scan = scan.replace('SparseArray', 'java.util.Map')
    helpers = adapter_text[adapter_text.index('    // TelephonyManager.TTY_MODE_OFF'):
                           adapter_text.index('    }', adapter_text.index('private static android.os.RemoteException noPhoneService')) + 5]
    adapter = '\n'.join(method(adapter_text, sig) for sig in ADAPTER_METHODS)
    return (HARNESS.replace('%CLIENT%', client).replace('%SCAN%', scan)
            .replace('%HELPERS%', helpers).replace('%ADAPTER%', adapter))


def run(jdk, source, extra=()):
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        for name, text in FIXTURES.items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + '\n')
        (work / 'NullPathTest.java').write_text(source)
        compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', td, *map(str, work.rglob('*.java'))],
                                  capture_output=True, text=True)
        if compiled.returncode:
            compiled.stage = 'compile'
            return compiled
        return subprocess.run([str(jdk / 'java'), '-cp', td, 'NullPathTest', *extra], capture_output=True, text=True)


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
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


def main():
    aosp = os.environ.get('AOSP_ROOT')
    bases = [Path(aosp)] if aosp else [Path.home() / 'aosp', Path('~/aosp')]
    aosp_root = next((base for base in bases if (base / TM).is_file()), None)
    if aosp_root is None:
        print('FAIL AOSP TelephonyManager.java is missing, set AOSP_ROOT')
        return 1
    jdk = find_jdk(aosp_root)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    adapter_text = ADAPTER.read_text()
    if '--before' in sys.argv:
        # The base answers, i.e. every revert mutant except the executor variant at once: prints
        # the exception set before this alignment without asserting.
        before = adapter_text
        for name, old, new in MUTANTS:
            if name not in ('purchase reports through the executor', 'allowed types throw the public setter exception'):
                before = before.replace(old, new)
        result = run(jdk, build(aosp_root, before), ['--report'])
        print(result.stdout + result.stderr, end='')
        return result.returncode
    result = run(jdk, build(aosp_root, adapter_text))
    if result.returncode:
        print(result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTANTS:
            if adapter_text.count(old) != 1:
                print(f'MUTATION BADPAT {name}')
                continue
            result = run(jdk, build(aosp_root, adapter_text.replace(old, new)))
            if getattr(result, 'stage', None) == 'compile':
                print(f'MUTATION NOCOMPILE {name}')
                continue
            failed = result.returncode != 0
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTANTS)} killed')
        if killed != len(MUTANTS):
            return 1
    print('host_telephony_null_path_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
