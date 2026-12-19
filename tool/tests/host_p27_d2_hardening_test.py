#!/usr/bin/env python3
# host-suite: linux-required
# host-suite: covers tool/tests/host_p27_d2_hardening_test.py tool/tests/gms_d2/**
# host-suite: covers tool/tests/host_gms_d2_ipc_test.py tool/tests/host_conn_numeric_address_test.py
# host-suite: covers src/framework/app-bridge/activity/** src/aosp_patches/frameworks/base/core/java/android/**
"""Run the D2 transaction contracts with production bridge classes and a host Android ABI."""
import argparse
import errno
import hashlib
import os
import re
from pathlib import Path
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
import host_gms_d2_ipc_test as d2
from host_conn_numeric_address_test import cut_method
try:
    import mutanchors
except ImportError:
    mutanchors = None

JAVA = d2.ROUTER.parent
FIXTURE = d2.FIXTURE / "hardening"
AMS = JAVA / "ActivityManagerAdapter.java"
SESSION = JAVA / "D2BinderSession.java"
OPERATION = JAVA / "D2OperationPermission.java"
REMOTE = JAVA / "D2RemoteServiceBindings.java"
HANDLES = JAVA / "D2AndroidHandleTransport.java"
PERMISSION_PATCH = d2.ROOT / "src/aosp_patches/frameworks/base/core/java/android/permission/PermissionManager.java.patch"
ATTRIBUTION_PATCH = PERMISSION_PATCH.parent.parent / "content/AttributionSource.java.patch"
BINDER_PATCH = PERMISSION_PATCH.parent.parent / "os/Binder.java.patch"
FWK = d2.ROOT / "src/aosp_patches/frameworks/base/core/java/android/app"
CONTEXT = FWK / "ContextImpl.gms-d2-preferences.java.patch"
PREFS_PATCH = FWK / "SharedPreferencesImpl.java.patch"
PREFS = FIXTURE / "prefs"
VERIFY = """            try {
                connection.checkAuthority(() -> { peerCheck.validate(); return null; });
            } catch (IOException | RuntimeException unavailable) {
                connection.close();
                throw new IOException("D2 peer identity no longer verified", unavailable);
            }
"""
GATE = """        if (remoteD2Check) {
            return D2OperationPermission.checkInTransaction(uid, pid, permission)
                    == D2OperationPermission.Decision.GRANTED ? 0 : -1;
        }
"""
SCOPE = """                previous = D2OperationPermission.install(
                        new D2OperationPermission.Scope(permissionCaller, targetPackage,
                                providerAuthority, peer.uid, peer.pid, oneway, connection));
                scopeInstalled = true;
"""
POLICY = "            StrictMode.ThreadPolicy originalPolicy = StrictMode.getThreadPolicy();\n"
MUTANTS = (
    ("636B-attribution-unconditional", ATTRIBUTION_PATCH,
     "+        if (d2 ? !android.permission.PermissionManager.isD2ScopedTransaction()",
     "+        if (d2 ? false", "receipts-on", "nested-binder-borrowed-attribution"),
    ("636B-r2-kernel-context-attribution", ATTRIBUTION_PATCH,
     "+        if (d2 ? !android.permission.PermissionManager.isD2ScopedTransaction()",
     "+        if (d2 && !Binder.isDirectlyHandlingTransaction()"
     " ? !android.permission.PermissionManager.isD2ScopedTransaction()",
     "receipts-on", "nested-native-context-borrowed-attribution"),
    ("636B-unpinned-relay", JAVA / "D2PeerIdentity.java", "Proof relayProof = authenticate(socket, relay, GMS, GMS);",
     "Proof relayProof = new Proof(PackageManagerAdapter.d2Installation(relay.uid, frame.origin.name()), GMS_SIGNER);",
     "relay-untrusted", "unverified-origin-dispatched"),
    ("636B-uses-relay-pid-for-origin", JAVA / "D2PeerIdentity.java", "Peer peer = new Peer(origin.uid(), origin.pid());",
     "Peer peer = new Peer(origin.uid(), relay.pid);",
     "relay-wrong-pidfd", "unverified-origin-dispatched"),
    ("636B-ignores-origin-update", JAVA / "D2PeerIdentity.java",
     "|| installed.updateTime() != origin.updated() || installed.version() != origin.version()) {",
     "|| installed.version() != origin.version()) {", "relay-stale-origin", "unverified-origin-dispatched"),
    ("636B-drops-origin-on-pinned-proxy", SESSION,
     "return forward(proxy, receipt, request, identity.caller(), code, data, reply);",
     "return proxy.session.call(proxy.id, code, data, reply, 0);",
     "relay-end-to-end", "pinned-proxy-lost-original"),
    ("636B-skip-socket-receipt", SESSION, "if (!GmsD2Feature.enabled()) {", "if (true) {",
     "receipts-on", "fabricated-receipt-dispatched"),
    ("636B-unreceived-frame", d2.CHANNEL, "(receivedForDispatch == null || receivedForDispatch.remove(frame))",
     "true", "receipts-on", "fabricated-receipt-dispatched"),
    ("636B-r2-request-binding", d2.CHANNEL, "frame.txn != frame.origin.sequence() || ", "",
     "relay-wrong-request", "unverified-origin-dispatched"),
    ("636B-r2-request-replay", d2.CHANNEL, " || frame.txn <= lastForwarded", "",
     "relay-replayed", "replayed-origin-dispatched"),
    ("636B-r2-connection-binding", d2.CHANNEL, "|| !localNonce.equals(frame.origin.receiver())", "",
     "relay-wrong-connection", "unverified-origin-dispatched"),
    ("636B-r2-target-binding", SESSION, "request.origin.target() != call.id", "false",
     "relay-wrong-target", "unverified-origin-dispatched"),
    ("636B-r2-local-binder", BINDER_PATCH, "call.binder() == binder && call.parent() == parent",
     "call.binder() != null",
     "receipts-on", "nested-binder-borrowed-permission"),
    ("636B-r2-proof-source", d2.TRANSPORT,
     "issuer != D2SocketTransport.class && issuer != ClientHandshake.class", "false",
     "untrusted-constructor", "reflective-handshake-proof-issued"),
    ("636B-r3-proof-identity", d2.CHANNEL, "if (!D2SocketTransport.ownsConnectionProof(socket, proof, this)) {",
     "if (localNonce == null || remoteNonce == null) {",
     "untrusted-constructor", "untrusted-receipt-dispatched"),
    ("636B-r2-fresh-attribution", OPERATION, "&& verifiedPackage(scope) != null;", ";",
     "relay-install-changed", "stale-origin-attribution-accepted"),
    ("636B-r3-origin-send", d2.CHANNEL,
     "requireCurrentOrigin(originCheck);", "",
     "relay-origin-exit-send", "retired-origin-sent"),
    ("636B-r3-origin-decode", SESSION, """connection.requireCurrentOrigin(origin == null ? null
                            : () -> D2PeerIdentity.requireOriginCurrent(origin, pidFd));""", "",
     "relay-origin-change-decode", "stale-origin-reply-decoded"),
    ("636B-r3-poison", SESSION, "if (receipt != null) D2OperationPermission.poisonThread();", "",
     "poisoned-after-restore", "poisoned-thread-granted-ams"),
    ("636B-r3-poison-native", ATTRIBUTION_PATCH,
     "+        if (android.permission.PermissionManager.isD2IdentityPoisoned()) {",
     "+        if (!Binder.isDirectlyHandlingTransaction() && android.permission.PermissionManager.isD2IdentityPoisoned()) {",
     "poisoned-after-restore", "poisoned-native-attribution"),
    ("636B-r2-off-setter", PERMISSION_PATCH, "+        if (!D2ScopedBinder.enabled()) {",
     "+        if (false) {", "framework-setter-off", "off-setter-wrong-rejection"),
    ("636B-r2-feature-method-missing", PERMISSION_PATCH, "+            if (IS_ENABLED == null) return ADAPTER_PRESENT;",
     "+            if (IS_ENABLED == null) return false;", "framework-feature-method-missing",
     "missing-feature-hook-enabled-legacy-setter"),
    ("636B-r2-queue-preservation", d2.CHANNEL, "if (txn != 0) close();", "close();",
     "full-queue", "full-queue-closed-active-channel"),
    ("636B-missing-process-registration", d2.CHANNEL, "activeSyncReceipts.add(this);", "",
     "receipts-on", "first-receipt-count"),
    ("636B-missing-native-restore", SESSION, "Binder.setThreadStrictModePolicy(originalNativePolicy);", "",
     "restore-failure-identity", "restore-steps-out-of-order-or-incomplete"),
    ("636B-framework-setter-forgery", PERMISSION_PATCH,
     '+            if (caller != Class.forName("adapter.activity.D2OperationPermission", false,',
     '+            if (false && caller != Class.forName("adapter.activity.D2OperationPermission", false,',
     "framework-setter-forgery", "untrusted-framework-setter"),
    ("636B-scope-setter-forgery", OPERATION,
     "caller != D2BinderSession.class && caller != D2OperationPermission.class", "false",
     "scope-setter-forgery", "untrusted-scope-setter"),
    ("M-H1a", AMS, GATE, "", "permissions", "unmapped-denied"),
    ("M-H1b", AMS,
     """return D2OperationPermission.checkInTransaction(uid, pid, permission)
                    == D2OperationPermission.Decision.GRANTED ? 0 : -1;""",
     """return D2OperationPermission.checkInTransaction(uid, pid, permission)
                    != D2OperationPermission.Decision.DENIED ? 0 : -1;""",
     "permissions", "unknown-denied"),
    ("M-H1c", SESSION, "new D2OperationPermission.Scope(identity.caller(), targetPackage,",
     "oneway ? null : new D2OperationPermission.Scope(identity.caller(), targetPackage,",
     "permissions", "oneway-denied"),
    ("M-H1d", SESSION, "if (identitySaved) Binder.restoreCallingIdentity(original);", "",
     "permissions", "identity-restored"),
    ("M-H1e", PERMISSION_PATCH,
     "+        if ((scoped && sD2ThreadScope.get() != null) || legacy != null) {", "+        if (false) {",
     "framework-shortcut", "framework-shortcut-denied"),
    ("M-H1f", OPERATION,
     """return scope.channel().checkAuthority(() -> scope.caller().check(uid, pid, permission));
        } catch (java.io.IOException | RuntimeException unavailable)""",
     """return scope.caller().check(uid, pid, permission);
        } catch (RuntimeException unavailable)""", "permission-deadline", "authority-overran-deadline"),
    ("M-H1g", PERMISSION_PATCH, "(pid != -1 && pid != Process.myPid())",
     "pid != Process.myPid()", "permissions", "framework-cleared-self-uid-only"),
    ("M-H1h", SESSION, POLICY, """            D2OperationPermission.install(
                    new D2OperationPermission.Scope(permissionCaller, targetPackage,
                            providerAuthority, peer.uid, peer.pid, oneway, connection));
""" + POLICY,
     "scope-setup-failure", "scope-leaked-on-setup-failure"),
    ("M-H3a", d2.CHANNEL, "txn, async || incoming == null ? 0 : incoming.txn()",
     "txn, incoming == null ? 0 : incoming.txn()", "fifo", "outer-reply"),
    ("M-H3b", d2.CHANNEL, "        if ((frame.flags & D2Frame.ONEWAY) != 0 && frame.parent != 0) return false;\n",
     "", "route", "oneway-parent-refused"),
    ("M-H3c", d2.CHANNEL, 'executor("D2 oneway", 1)', 'executor("D2 oneway", 2)',
     "fifo", "oneway-not-queued"),
    ("M-H3d", d2.CHANNEL, """        } finally {
            try {
                close();
            } finally {
                endCall();
            }
        }
    }

    @Override
    public void close()""", """        } finally {
            endCall();
        }
    }

    @Override
    public void close()""", "invalid-oneway", "invalid-oneway-did-not-close-channel"),
    ("M-H4h", SESSION, VERIFY, "", "authority-unavailable-sync", "unavailable-authority-dispatched"),
    ("M-H4i", SESSION, VERIFY, "", "authority-unavailable-oneway", "unavailable-authority-dispatched"),
    ("M-H4j", d2.NATIVE_SOCKET,
     "senderVerified = adapter::d2::MatchesFrameSender(\n                        {sender.uid, sender.gid, sender.pid}, peer);",
     "senderVerified = true; (void)peer;", "inherited-peer-live-sync", "inherited-peer-dispatched"),
    ("M-H4k", d2.NATIVE_SOCKET,
     "senderVerified = adapter::d2::MatchesFrameSender(\n                        {sender.uid, sender.gid, sender.pid}, peer);",
     "senderVerified = true; (void)peer;", "inherited-peer-live-oneway", "inherited-peer-dispatched"),
    ("M-H4a", SESSION, VERIFY, "", "peer-reinstalled", "peer-rejected-before-dispatch"),
    ("M-H4b", SESSION, VERIFY, VERIFY.replace("                connection.close();\n", ""),
     "peer-io", "unverified-peer-closed"),
    ("M-H4c", SESSION, VERIFY,
     VERIFY.replace("                connection.checkAuthority", "                if (!oneway) connection.checkAuthority"),
     "peer-retired", "peer-rejected-before-dispatch"),
    ("M-H4d", d2.CHANNEL, "        T result = D2SocketTransport.checkAuthority(check, deadline);",
     "        T result; try { result = check.call(); } catch (Exception e) { throw new IOException(e); }",
     "peer-deadline", "authority-overran-deadline"),
    ("M-H4e", REMOTE, "new D2BinderSession(connection.binder, cleanup, caller, authorized.owner.packageName)",
     "new D2BinderSession(connection.binder, cleanup, caller.operationCaller(), authorized.owner.packageName, () -> {})",
     "manifest-wiring", "published-peer-dispatched-after-retirement"),
    ("M-H4f", HANDLES, """new D2BinderSession(handle, endpoint::close, caller, targetPackage,
                        kind == Kind.PROVIDER ? target.component : null)""",
     """new D2BinderSession(handle, endpoint::close, caller.operationCaller(), targetPackage, () -> {})""",
     "handle-wiring", "published-peer-dispatched-after-retirement"),
    ("M-H4g", HANDLES, "                    verified.verify().validate();", "",
     "reverse-wiring", "published-peer-dispatched-after-retirement"),
    ("M-H2a", CONTEXT, """+            if (primary.toPath().startsWith(nestedDe.toPath())
+                    || backup.toPath().startsWith(nestedDe.toPath())
+                    || (!de.equals(ce) && (primary.toPath().startsWith(de.toPath())
+                            || backup.toPath().startsWith(de.toPath())))) return false;""",
     "+            if (false) return false;\n+\n+\n+", "ce-de-subtree", "invalid-backup-recovered"),
    ("M-H2b", CONTEXT, """+            if (root == null || ce == null || !root.isDirectory()
+                    || !root.getAbsoluteFile().equals(new File(canonicalStoragePath(ce), ".device_protected"))
+                    || !root.getAbsoluteFile().equals(canonicalStoragePath(root))) {""",
     "+            if (false) {\n+\n+", "de-outside", "invalid-backup-recovered"),
    ("M-H2e", CONTEXT, """+    private File d2PreferencesDataDir() {
+        if (isDeviceProtectedStorage() && mPackageInfo != null) {""",
     "+    private File d2PreferencesDataDir() {\n+        if (false) {", "de-missing", "missing-de-root-created"),
    ("M-H2c", PREFS_PATCH, "return mRecoveryRootCheck != null && mRecoveryRootCheck.getAsBoolean();",
     "return true;", "ce-de-link", "invalid-backup-recovered"),
    ("M-H2d", PREFS_PATCH, "a.st_nlink == 1 && b.st_nlink == 1 && ",
     "", "ce-hardlink", "invalid-backup-recovered"),
)


def compile_bridge(work, jdk, aosp, edits):
    sources = []
    for line in (FIXTURE / "binder-stubs.tsv").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, body = line.split("\t", 1)
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body + "\n")
            sources.append(target)
    check = cut_method(edits.get(AMS, AMS.read_text()), r"public int checkPermission\(")
    local = cut_method(AMS.read_text(), r"private static int m403LocalPermission\(")
    assert check and local, "permission entry missing"
    fixture_ams = work / AMS.name
    fixture_ams.write_text("""package adapter.activity;
    import android.os.RemoteException;
    final class ActivityManagerAdapter {
        private boolean sAccountServiceCallNoted, sNormalPermissionFailureNoted;
        private void logPartial(String operation, String text) {}
        private void logBridged(String operation, String text) {}
    """ + check + local + "\n}\n")
    fixture_remote = work / REMOTE.name
    caller = re.search(r"return new D2BinderSession\(connection\.binder, cleanup,[^;]+;",
                       edits.get(REMOTE, REMOTE.read_text()))
    if caller is None:
        raise RuntimeError("manifest service session construction missing")
    fixture_remote.write_text("""package adapter.activity;
    import android.os.IBinder;
    final class D2RemoteServiceBindings {
        static boolean available() { return true; }
        static boolean isListening() { return true; }
        static Object startAndGetListenerIdentity(Object unused, String process) { return new Object(); }
        static boolean isCurrentListener(Object identity) { return identity != null; }
        static void start(Object unused, String process) {}
        record Connection(IBinder binder) {}
        static D2BinderSession manifestSession(Connection connection, Runnable cleanup,
                D2SocketTransport.Caller caller, D2ServiceRouter.Target authorized) {
    """ + caller.group() + "\n}\n}\n")
    permission = work / "frameworks/base/core/java/android/permission/PermissionManager.java"
    permission.parent.mkdir(parents=True)
    permission.write_bytes(subprocess.check_output(
        ["git", "-C", aosp, "show", "HEAD:core/java/android/permission/PermissionManager.java"]))
    apply_patch(work, PERMISSION_PATCH, edits)
    raw = permission.read_text()
    start = raw.index("    private static final ThreadLocal<Boolean> sD2ThreadScope")
    end = raw.index("    /** @hide */\n    public static int checkPermission", start)
    lookup = cut_method(raw, r"public static int checkPermission\(")
    assert lookup, "PermissionManager.checkPermission entry missing"
    fixture_permission = work / "PermissionManager.java"
    fixture_permission.write_text((FIXTURE / "PermissionManager.java.in").read_text().replace(
        "// PRODUCTION_METHODS", (raw[start:end] + lookup).replace(
            'find(FEATURE_CLASS, "enabled", boolean.class)',
            'find(FEATURE_CLASS, Boolean.getBoolean("d2.fixture.missingFeature")'
            ' ? "noSuchMethod" : "enabled", boolean.class)')))
    attribution = work / "frameworks/base/core/java/android/content/AttributionSource.java"
    attribution.parent.mkdir(parents=True)
    attribution.write_bytes(subprocess.check_output(
        ["git", "-C", aosp, "show", "HEAD:core/java/android/content/AttributionSource.java"]))
    apply_patch(work, ATTRIBUTION_PATCH, edits)
    raw_attribution = attribution.read_text()
    methods = (
        r"AttributionSource\(@NonNull Parcel in\)", r"public void enforceCallingUid\(",
        r"public boolean checkCallingUid\(", r"public void enforceCallingPid\(",
        r"private boolean checkCallingPid\(")
    extracted = [cut_method(raw_attribution, sig) for sig in methods]
    assert all(extracted), "Missing AttributionSource method"
    fixture_attribution = work / "AttributionSource.java"
    fixture_attribution.write_text("""package android.content;
        import android.os.Binder;
        import android.os.Process;
        public final class AttributionSource {
            private record Parcel(int uid, int pid) {}
            private static final class UserHandle {
                static int getAppId(int uid) { return uid % 100000; }
            }
            private static final class AttributionSourceState {
                static final java.util.function.Function<Parcel, AttributionSourceState> from = p -> {
                    var state = new AttributionSourceState();
                    state.uid = p.uid();
                    state.pid = p.pid();
                    return state;
                };
                static final class CREATOR {
                    static AttributionSourceState createFromParcel(Parcel p) { return from.apply(p); }
                }
                int uid, pid;
            }
            private final AttributionSourceState mAttributionSourceState;
            private AttributionSource(AttributionSourceState state) { mAttributionSourceState = state; }
            public static void fixtureCheck(int uid, int pid) { new AttributionSource(new Parcel(uid, pid)); }
    """ + "\n".join(extracted).replace("@NonNull ", "") + "}\n")
    sources.append(fixture_attribution)
    binder = work / "frameworks/base/core/java/android/os/Binder.java"
    binder.parent.mkdir(parents=True)
    binder.write_bytes(subprocess.check_output(
        ["git", "-C", aosp, "show", "HEAD:core/java/android/os/Binder.java"]))
    apply_patch(work, BINDER_PATCH, edits)
    binder_source = binder.read_text()
    start = binder_source.index("    private record D2LocalCall")
    end = binder_source.index("    /**\n     * Default implementation rewinds", start)
    transact = cut_method(binder_source, r"public final boolean transact\(")
    assert transact, "Binder.transact entry missing"
    transact = transact.replace("@NonNull ", "").replace("@Nullable ", "")
    transact = transact.replace('        if (false) Log.v("Binder", "Transact: " + code + " to " + this);', "")
    fixture_binder = work / "Binder.java"
    fixture_binder.write_text((FIXTURE / "Binder.java").read_text()
        .replace("public class Binder {", "public class Binder implements IBinder {")
        .replace("// PRODUCTION_LOCAL_BINDER", binder_source[start:end] + transact
                 + "\nprotected boolean onTransact(int code, Parcel data, Parcel reply, int flags)"
                   " throws RemoteException { return false; }"))
    sources.append(fixture_binder)
    for name in ("D2ServiceRouter", "D2HandleTransport", "D2ReconnectingBinding", "D2Frame",
                 "D2SocketTransport", "D2Channel", "D2UnixSocket", "D2OperationPermission",
                 "D2BinderSession", "D2PeerIdentity", "D2ParcelCodec", "D2AndroidHandleTransport",
                 "D2GmsColdstart", "GmsHeadlessLauncher"):
        original = JAVA / (name + ".java")
        target = work / original.name
        source = edits.get(original, original.read_text())
        if name == "D2ParcelCodec":
            source = source.replace("private static native Snapshot snapshot(Parcel parcel) throws IOException;",
                """private static Snapshot snapshot(Parcel parcel) {
                    if (!Boolean.getBoolean("d2.fixture.receiptReply")) throw new AssertionError();
                    return new Snapshot(new byte[0], new int[0]);
                }""")
        if name == "D2PeerIdentity":
            pin = '"5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402"'
            fixture_pin = hashlib.sha256(b"\x01").hexdigest()
            source = source.replace(pin, f'Boolean.getBoolean("d2.fixture.relay") ? "{fixture_pin}" : {pin}')
        if name == "D2SocketTransport":
            # The scope tests project BMS and the framework binder onto a JVM.
            # Inject the successful handshake result into those tests only.
            source = source[:source.rindex("}")] + """
                static Object fixtureConnectionProof(
                        D2UnixSocket socket, D2ServiceRouter.Peer peer, D2Channel.Dispatcher dispatcher,
                        java.util.UUID local, java.util.UUID remote) {
                    return new ConnectionProof(socket, peer, dispatcher, local, remote);
                }
            }
            """
        target.write_text(source)
        sources.append(target)
    feature = work / d2.FEATURE.name
    feature.write_text(d2.FEATURE.read_text().replace(
        'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);',
        'return Boolean.getBoolean("d2.fixture.receipts") || android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);'))
    sources.extend((feature, FIXTURE.parent / "platform_stubs/D2GmsInstallation.java"))
    d2.invoke([jdk / "javac", "--release", "17", "-d", work / "classes", fixture_ams, fixture_remote, fixture_permission,
               *sorted(source for source in FIXTURE.glob("*.java") if source.name != "Binder.java"),
               *sources])
    return [jdk / "java", "-cp", work / "classes"]


def aosp_framework():
    paths = [os.environ["AOSP_ROOT"]] if os.environ.get("AOSP_ROOT") else (
        "~/aosp", "~/aosp")
    for path in paths:
        base = Path(path).expanduser() / "frameworks/base"
        if (base / ".git").exists():
            return base
    return None


def apply_patch(work, patch, edits):
    result = subprocess.run(["git", "apply", "--unidiff-zero", "-"], cwd=work,
                            input=edits.get(patch, patch.read_text()), text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)


def check_attribution_migration(work, aosp):
    phase_dir = d2.ROOT / "build/inner/aosp_fwk"
    manifest, = phase_dir.glob("aosp-fwk-*.sha256")
    entries = [line.split() for line in manifest.read_text().splitlines()]
    work.mkdir()
    for _, name, pristine in entries:
        if pristine == "-":
            continue
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        relative = name.removeprefix("frameworks/base/")
        target.write_bytes(subprocess.check_output(["git", "-C", aosp, "show", "HEAD:" + relative]))

    def production_phase(adapter):
        return subprocess.run(
            ["bash", "-c", '''
            set -uo pipefail
            ADAPTER_ROOT=$1 AOSP_ROOT=$2 DRY_RUN=0
            run() { eval "$@"; }
            log_info() { printf '%s\\n' "$*"; }
            log_ok() { printf '%s\\n' "$*"; }
            log_warn() { printf '%s\\n' "$*" >&2; }
            source "$ADAPTER_ROOT/build/inner/apply_aosp_fwk_patches.sh"
            apply_aosp_fwk_patches
            ''', "phase0", adapter, work], text=True, capture_output=True)

    result = production_phase(d2.ROOT)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    for name in ("AttributionSource-d2-r3-poison.patch", "AttributionSource-d2-frame-migration.patch"):
        subprocess.run(["git", "apply", "--unidiff-zero", "--reverse", str(phase_dir / name)], cwd=work, check=True)
    target = work / "frameworks/base/core/java/android/content/AttributionSource.java"
    digest = "f770976ffae57c6ac76eaf7a0dff58d8f5e1ccbac050eb1019c0adab8ac23e4b"
    assert hashlib.sha256(target.read_bytes()).hexdigest() == digest
    marker = work / ".adapter_applied/aosp_fwk"
    marker.unlink()
    adapter = work.parent / "adapter-without-old-migration"
    shutil.copytree(d2.ROOT / "build/inner", adapter / "build/inner", symlinks=True)
    (adapter / "src").symlink_to(d2.ROOT / "src", target_is_directory=True)
    missing = "AttributionSource-d2-frame-migration.patch"
    (adapter / "build/inner/aosp_fwk" / missing).unlink()
    result = production_phase(adapter)
    assert result.returncode == 1 and missing in result.stderr, result.stdout + result.stderr
    assert not marker.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest
    result = production_phase(d2.ROOT)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    assert marker.is_file()
    for digest, name, _ in entries:
        assert hashlib.sha256((work / name).read_bytes()).hexdigest() == digest, name
    print("PASS phase0-attribution-migration", flush=True)


def compile_prefs(work, jdk, aosp, edits):
    source = work / "frameworks/base/core/java/android/app"
    source.mkdir(parents=True)
    for name in ("ContextImpl.java", "SharedPreferencesImpl.java"):
        pristine = subprocess.check_output(["git", "-C", aosp, "show", f"HEAD:core/java/android/app/{name}"])
        (source / name).write_bytes(pristine)
    for patch in (FWK / "ContextImpl.java.patch", CONTEXT, PREFS_PATCH):
        apply_patch(work, patch, edits)
    raw = (source / "ContextImpl.java").read_text()
    start = raw.index("    private static final ArrayMap<File, Runnable> sD2PreferenceChecks")
    end = raw.index("    @Override\n    @RavenwoodKeep\n    public SharedPreferences getSharedPreferences(File", start)
    pieces = [raw[start:end]]
    for match in (
        r"public SharedPreferences getSharedPreferences\(File",
        r"private SharedPreferences finishSharedPreferencesLookup\(",
        r"private File d2PreferencesDataDir\(",
        r"private Runnable d2SharedPreferencesCheck\(",
        r"private static void checkD2PreferencesFile\(",
        r"static boolean d2StorageEnabled\(",
        r"private void checkD2StorageOwner\(",
        r"private static File canonicalStoragePath\(",
    ):
        piece = cut_method(raw, match)
        assert piece, f"missing patched ContextImpl method: {match}"
        if match.startswith("static boolean"):
            # Exercise the D2-enabled storage path in the host preferences fixture.
            target_stmt = 'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);'
            assert piece.count(target_stmt) == 1
            piece = piece.replace(target_stmt, "return true;")
        pieces.append(piece)
    driver = (PREFS / "ContextImpl.java.in").read_text()
    (source / "ContextImpl.java").write_text(driver.replace("// PRODUCTION_METHODS", "\n\n".join(pieces)))
    interface = work / "android/content/SharedPreferences.java"
    interface.parent.mkdir(parents=True)
    interface.write_bytes(subprocess.check_output(
        ["git", "-C", aosp, "show", "HEAD:core/java/android/content/SharedPreferences.java"]))
    for line in (PREFS / "stubs.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            path, body = line.split("\t", 1)
            target = work / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body + "\n")
    d2.invoke([jdk / "javac", "--release", "17", "-d", work / "classes",
               PREFS / "Os.java", *sorted(work.rglob("*.java"))])
    return [jdk / "java", "--add-opens=java.base/java.io=ALL-UNNAMED",
            "-cp", work / "classes", "android.app.ContextImpl"]


def prefs_native(work, jdk):
    includes = (jdk / "javac").resolve().parent.parent / "include"
    darwin = d2.OS == "Darwin"
    output = work / ("libprefs_syscalls.dylib" if darwin else "libprefs_syscalls.so")
    d2.invoke([shutil.which(os.environ.get("CC", "cc")) or "cc", "-fPIC", "-Wall", "-Wextra", "-Werror",
               "-dynamiclib" if darwin else "-shared", "-I", includes,
               "-I", includes / ("darwin" if darwin else "linux"),
               PREFS / "prefs_syscalls.c", "-o", output])
    return output


def run_prefs(command, native, work, case):
    with tempfile.TemporaryDirectory(dir=work, prefix=case + "-") as tmp:
        out = d2.invoke([command[0], f"-Djava.library.path={native.parent}", *command[1:], case, tmp],
                        assertion=True)
        if out.strip() != f"PASS {case}":
            raise RuntimeError(out)
        print(out, end="", flush=True)


def native_module(work, jdk, compiler, edits=None):
    includes = (jdk / "javac").resolve().parent.parent / "include"
    darwin = d2.OS == "Darwin"
    library = work / ("libhardening.dylib" if darwin else "libhardening.so")
    socket_source = d2.NATIVE_SOCKET
    if edits is not None:
        socket_source = work / d2.NATIVE_SOCKET.name
        socket_source.write_text(edits)
    d2.invoke([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fPIC",
               "-dynamiclib" if darwin else "-shared", "-I", includes,
               "-I", includes / ("darwin" if darwin else "linux"), "-I", d2.PEER.parent,
               d2.PEER, socket_source, FIXTURE / "permission-backend.cpp", "-o", library])
    return library


def run_inherited_peer_case(command, native, work, case):
    oneway = case.endswith("oneway")
    keep_original = "-live-" in case
    address = d2.socket_address(work)
    sock_addr = b"\0" + address[1:].encode() if address.startswith("@") else address
    payload = struct.pack("<QIII", 1, 1, 0, 0)
    frame = struct.pack("<IHHIIII", 0x4E484432, 2, 3, 1, 0, 1 if oneway else 0, len(payload)) + payload
    server = subprocess.Popen(
        [*command, f"-Dd2.toy.native={native}", "adapter.activity.D2Hardening", case, address],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    acc_r = acc_w = pid_r = pid_w = go_r = go_w = res_r = res_w = -1
    peer_pid = None
    child_res = b""
    try:
        ready_listen = d2.read_line(server, 10, f"{case}: server did not listen")
        if ready_listen != "LISTENING":
            raise RuntimeError(f"{case}: unexpected listen line {ready_listen!r}")
        acc_r, acc_w = os.pipe()
        pid_r, pid_w = os.pipe()
        go_r, go_w = os.pipe()
        res_r, res_w = os.pipe()
        peer_pid = os.fork()
        if peer_pid == 0:
            for fd in (acc_w, pid_r, go_w, res_r):
                os.close(fd)
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(sock_addr)
                if os.read(acc_r, 1) != b"A":
                    os._exit(2)
                child = os.fork()
                if child == 0:
                    for fd in (acc_r, pid_w):
                        os.close(fd)
                    try:
                        if os.read(go_r, 1) != b"G":
                            os._exit(3)
                        sock.settimeout(5.0)
                        sock.sendall(frame)
                        data = sock.recv(1)
                        os.write(res_w, b"E" if data == b"" else b"D")
                    except OSError as failure:
                        try:
                            os.write(res_w, b"R" if failure.errno in (errno.ECONNRESET, errno.EPIPE) else b"X")
                        except OSError:
                            pass
                    finally:
                        sock.close()
                        os.close(go_r)
                        os.close(res_w)
                    os._exit(0)
                os.write(pid_w, f"{child}\n".encode())
                sock.close()
                for fd in (acc_r, pid_w, go_r, res_w):
                    os.close(fd)
                if keep_original:
                    _, status = os.waitpid(child, 0)
                    os._exit(os.waitstatus_to_exitcode(status))
                os._exit(0)
            except BaseException:
                os._exit(4)
        for fd in (acc_r, pid_w, go_r, res_w):
            os.close(fd)
        acc_r = pid_w = go_r = res_w = -1
        ready = d2.read_line(server, 10, f"{case}: server did not accept peer")
        if ready != f"READY {peer_pid}":
            raise RuntimeError(f"{case}: expected READY {peer_pid}, got {ready!r}")
        os.write(acc_w, b"A")
        os.close(acc_w)
        acc_w = -1
        if not select.select([pid_r], [], [], 5)[0]:
            raise RuntimeError(f"{case}: peer did not report inheritor pid")
        if int(os.read(pid_r, 64).decode().strip()) <= 0:
            raise RuntimeError(f"{case}: invalid inheritor pid")
        os.close(pid_r)
        pid_r = -1
        if not keep_original:
            _, status = os.waitpid(peer_pid, 0)
            peer_pid = None
            if not (os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0):
                raise RuntimeError(f"{case}: original peer exited abnormally status={status}")
        os.write(go_w, b"G")
        os.close(go_w)
        go_w = -1
        out_b, err_b = server.communicate(timeout=10)
        out = out_b.decode(errors="replace")
        err = err_b.decode(errors="replace")
        child_res = os.read(res_r, 1) if select.select([res_r], [], [], 5)[0] else b""
        if server.returncode:
            message = f"{case}\n{out}{err}"
            if "java.lang.AssertionError:" in err:
                raise d2.TestedAssertion(message)
            raise RuntimeError(message)
        if out.strip() != f"PASS {case}":
            raise RuntimeError(f"{case}: unexpected output {out!r} {err!r}")
        if child_res not in (b"E", b"R"):
            raise RuntimeError(f"{case}: inherited peer socket did not close (got {child_res!r})")
        print(out, end="", flush=True)
    finally:
        for fd in (acc_r, acc_w, pid_r, pid_w, go_r, go_w, res_r, res_w):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if server.poll() is None:
            server.kill()
            server.wait(timeout=5)
        if peer_pid is not None:
            try:
                os.kill(peer_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(peer_pid, 0)
            except ChildProcessError:
                pass
        # The grandchild is released by the closed go pipe or its bounded socket I/O.
        # It is no longer our waitable child, so its numeric PID is unsafe to signal.
        if not address.startswith("@"):
            Path(address).unlink(missing_ok=True)


def run_case(command, native, work, case):
    if case.startswith("inherited-peer-"):
        run_inherited_peer_case(command, native, work, case)
        return
    address = d2.socket_address(work)
    try:
        flags = []
        if case == "framework-feature-method-missing":
            flags = ["-Dd2.fixture.missingFeature=true"]
        if case in ("framework-setter-forgery", "poisoned-after-restore", "untrusted-constructor",
                    "full-queue"):
            flags = ["-Dd2.fixture.receipts=true"]
        if case in ("receipts-on", "receipts-off") or case.startswith("relay-"):
            flags = ["-Dd2.fixture.receiptReply=true", f"-Dd2.fixture.receipts={str(case != 'receipts-off').lower()}"]
            if case.startswith("relay-"):
                flags.append("-Dd2.fixture.relay=true")
        out = d2.invoke([*command, *flags, f"-Dd2.toy.native={native}", "adapter.activity.D2Hardening",
                         case, address], assertion=True)
        if out.strip() != f"PASS {case}":
            raise RuntimeError(out)
        print(out, end="", flush=True)
    finally:
        Path(address).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if mutanchors is None:
        raise SystemExit("mutanchors is required")
    if args.selftest_mutations:
        good = [mutanchors.check(name, path.read_text(), old)
                for name, path, old, *_ in MUTANTS]
        if mutanchors.only():
            mutanchors.done(len(MUTANTS))
        if not all(good):
            return 1
    jdk = hostreq.jdk_bin(__file__)
    compiler = shutil.which(os.environ.get("CXX", "c++"))
    if compiler is None:
        return hostreq.skip(__file__, "C++ compiler unavailable")
    aosp = aosp_framework()
    if aosp is None:
        return hostreq.skip(__file__, "AOSP 17 source for the preferences test is unavailable")
    with tempfile.TemporaryDirectory(prefix="d2-hardening-") as scratch, d2.socket_workspace() as socket_dir:
        work = Path(scratch)
        sockets = Path(socket_dir or scratch)
        native = native_module(work, jdk, compiler)
        base = work / "base"
        base.mkdir()
        command = compile_bridge(base, jdk, aosp, {})
        for case in ("permissions", "framework-shortcut", "framework-setter-off", "full-queue",
                     "framework-feature-method-missing",
                     "framework-setter-forgery", "scope-setter-forgery",
                     "content-app-op", "scope-setup-failure",
                     "restore-failure-identity", "restore-failure-work-source",
                     "restore-failure-java-policy", "restore-failure-native-policy",
                     "fifo", "route", "peer-current", "peer-retired",
                     "peer-reinstalled", "peer-io", "peer-deadline", "permission-deadline", "manifest-wiring",
                     "handle-wiring", "reverse-wiring", "invalid-oneway", "authority-unavailable-sync",
                     "authority-unavailable-oneway"):
            run_case(command, native, sockets, case)
        if d2.OS == "Linux":
            check_attribution_migration(work / "phase0-attribution", aosp)
            for case in ("receipts-on", "receipts-off", "relay-accepted", "relay-untrusted",
                         "relay-wrong-pidfd", "relay-stale-origin", "relay-wrong-request",
                         "relay-wrong-connection", "relay-wrong-target", "relay-replayed",
                         "relay-install-changed",
                         "poisoned-after-restore", "untrusted-constructor",
                         "relay-origin-exit-send", "relay-origin-change-decode",
                         "relay-end-to-end", "kernel-current", "kernel-retired", "kernel-retired-sync",
                         "inherited-peer-sync", "inherited-peer-oneway",
                         "inherited-peer-live-sync", "inherited-peer-live-oneway"):
                run_case(command, native, sockets, case)
        native_prefs = prefs_native(work, jdk)
        command = compile_prefs(work / "prefs", jdk, aosp, {})
        for case in ("ce-no-de", "ce-de-subtree", "ce-de-link", "ce-hardlink",
                     "de-valid", "de-missing", "de-link", "de-outside"):
            run_prefs(command, native_prefs, work, case)
        if args.selftest_mutations:
            for name, path, before, after, case, assertion in MUTANTS:
                if (case.startswith(("inherited-peer-", "relay-", "receipts-"))
                        or case in ("poisoned-after-restore", "untrusted-constructor")) and d2.OS != "Linux":
                    print(f"SKIP {name} requires Linux", flush=True)
                    continue
                trial = work / name
                updates = {path: path.read_text().replace(before, after, 1)}
                try:
                    if path == d2.NATIVE_SOCKET:
                        trial.mkdir()
                        mutated_native = native_module(trial, jdk, compiler, updates[path])
                        run_case(compile_bridge(trial, jdk, aosp, {}), mutated_native, sockets, case)
                    elif path.parent == FWK:
                        command = compile_prefs(trial, jdk, aosp, updates)
                        run_prefs(command, native_prefs, work, case)
                    else:
                        trial.mkdir()
                        command = compile_bridge(trial, jdk, aosp, updates)
                        run_case(command, native, sockets, case)
                except d2.TestedAssertion as failure:
                    if f"java.lang.AssertionError: {assertion}\n" not in str(failure):
                        raise
                    print(f"KILLED {name} {assertion}", flush=True)
                else:
                    raise RuntimeError(f"SURVIVED {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
