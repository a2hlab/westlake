#!/usr/bin/env python3
# host-suite: covers tool/tests/host_gms_d2_ipc_test.py tool/tests/gms_d2/**
# host-suite: covers src/framework/app-bridge/activity/** src/framework/app-bridge/core/java/GmsD2Feature.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageDataDirs.java
"""Compile the D2 route/storage/credential sources and replay two host processes."""
import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import platform
import select
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / "src/framework/app-bridge"
FIXTURE = ROOT / "tool/tests/gms_d2"
ROUTER = BRIDGE / "activity/java/D2ServiceRouter.java"
FEATURE = BRIDGE / "core/java/GmsD2Feature.java"
DIRS = BRIDGE / "package-manager/java/PackageDataDirs.java"
PEER = BRIDGE / "activity/jni/d2_peer_credentials.cpp"
NATIVE_SOCKET = PEER.with_name("d2_socket_jni.cpp")
WIRE = ROUTER.with_name("D2Frame.java")
TRANSPORT = ROUTER.with_name("D2SocketTransport.java")
CHANNEL = ROUTER.with_name("D2Channel.java")
REBINDING = ROUTER.with_name("D2ReconnectingBinding.java")
UNIX_SOCKET = ROUTER.with_name("D2UnixSocket.java")
OPERATION = ROUTER.with_name("D2OperationPermission.java")
OS = platform.system()

MUTANTS = (
    ("D2-ROUTE", ROUTER, "!enabled || servicePackage.equals(callerPackage)", "true", "policy"),
    ("D2-DISABLED", ROUTER, "enabled && callerPackage != null ? Route.REMOTE", "callerPackage != null ? Route.REMOTE", "policy"),
    ("D2-CALLER", ROUTER, "peer.uid != resolvedCaller.uid", "false", "policy"),
    ("D2-EXPORTED", ROUTER, "if (!target.exported)", "if (false)", "policy"),
    ("D2-PERMISSION", ROUTER, "!permissions.granted(peer.uid, peer.pid, target.permission)", "false", "policy"),
    ("D2-ENDPOINT", ROUTER, "peer.uid != target.owner.uid", "false", "policy"),
    ("D2-GMS-HOST-SCOPE", ROUTER, "enabled && GMS.equals(servicePackage) ? GMS", "enabled ? GMS", "policy"),
    ("D2-GMS-HOST-GATE", ROUTER, "enabled && GMS.equals(servicePackage) ? GMS", "GMS.equals(servicePackage) ? GMS",
     "policy"),
    ("D2-OPTIN", FEATURE,
     'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);',
     'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", true);', "feature"),
    ("D2-OPTIN-READ", FEATURE,
     'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);',
     'return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_m403", false);', "feature"),
    ("D2-DIR-OFF-NULL", DIRS,
     "if (!split) return new PackageDataDirs(base, base, base);\n        Objects.requireNonNull(base);",
     "Objects.requireNonNull(base);\n        if (!split) return new PackageDataDirs(base, base, base);",
     "dirs"),
    ("D2-DIR", DIRS, 'new File(base, ".device_protected").getPath()', "base", "dirs"),
    ("D2-SOCKET-PEER", PEER, "credentials = peer;", "credentials = {peer.uid, peer.gid, getpid()};", "socket"),
    ("D2-SOCKET-ERROR", PEER, "if (getpeername(fd, reinterpret_cast<sockaddr*>(&remote), &remoteSize) != 0) {\n        return false;",
     "if (getpeername(fd, reinterpret_cast<sockaddr*>(&remote), &remoteSize) != 0) {\n        credentials = {getuid(), getgid(), getpid()}; return true;", "socket"),
    ("D2-PEER-PIDFD", UNIX_SOCKET, "return peerProcessAlive(fd);", "return true;", "peer-pidfd"),
    ("D2-RECEIVE-FD-CLOSE", NATIVE_SOCKET, "for (size_t i = 0; i < count; i++) close(values[i]);",
     "(void) count;", "fd-errors"),
    ("D2-WIRE-KIND", TRANSPORT, "out.writeByte(kind.ordinal());", "out.writeByte(Kind.SERVICE.ordinal());",
     "handles"),
    ("D2-WIRE-LENGTH", WIRE, "payload.length > MAX_PAYLOAD", "false", "wire"),
    ("D2-WIRE-FDS", WIRE, "fds.length > MAX_FDS", "false", "wire"),
    ("D2-WIRE-AUTH", TRANSPORT, "if (hello.type != D2Frame.HELLO) throw new IOException(\"Expected D2 HELLO\");",
     "if (hello.type != D2Frame.HELLO) { socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, EMPTY), deadline);"
     " throw new IOException(\"Expected D2 HELLO\"); }", "auth"),
    ("D2-DEATH-WAITER", CHANNEL, "for (Pending waiter : waiters) waiter.cancel();", "", "death"),
    ("D2-REBIND", REBINDING, "retryDelayMillis = 1000;\n        schedule(retryDelayMillis);",
     "retryDelayMillis = 1000;", "rebinding"),
    ("D2-DRAIN", CHANNEL, "teardown = active == 0;", "teardown = true;", "drain"),
    ("D2-REVALIDATE-BEFORE-ACK", TRANSPORT,
     "                    }, deadline);\n                    identity.validate();",
     "                    }, deadline);", "handshake-replacement"),
    ("D2-HANDSHAKE-LATE-AUTH", TRANSPORT,
     "identity.validate();\n                D2UnixSocket.remainingMillis(deadline);",
     "identity.validate();", "handshake-late-auth"),
    ("D2-HANDSHAKE-DEADLINE", TRANSPORT, "socket.receiveHandshake(deadline)) {\n                if (hello",
     "socket.receive()) {\n                if (hello", "handshake-deadline"),
    ("D2-NESTED", CHANNEL, "frame.type == D2Frame.REPLY || frame.parent != 0",
     "frame.type == D2Frame.REPLY", "socket"),
    ("D2-DARWIN-ACCEPT-CONFIGURE", NATIVE_SOCKET,
     "if (accepted && (error == EINVAL || error == ECONNRESET || error == EPIPE))",
     "if (false && accepted && (error == EINVAL || error == ECONNRESET || error == EPIPE))", "darwin-accept"),
    ("D2-DARWIN-ACCEPT-FCNTL", NATIVE_SOCKET,
     "if (fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {\n        return ConfigureResult::Failed;",
     "if (fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {\n"
     "        if (accepted && errno == EINVAL) return ConfigureResult::PeerDisconnected;\n"
     "        return ConfigureResult::Failed;", "darwin-fcntl"),
)

SYS_PROPS = """package android.os;
public final class SystemProperties {
    public static boolean getBoolean(String key, boolean fallback) {
        String value = System.getProperty(key);
        return value == null ? fallback : Boolean.parseBoolean(value);
    }
}
"""


class TestedAssertion(Exception):
    """A named fixture reached and failed a contract assertion."""


def invoke(argv, *, assertion=False):
    p = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    if p.returncode:
        message = f"{' '.join(map(str, argv))}\n{p.stdout}{p.stderr}"
        if assertion and "java.lang.AssertionError:" in p.stderr:
            raise TestedAssertion(message)
        raise RuntimeError(message)
    return p.stdout


def java_module(root, jdk, sources, extra=()):
    out = root / "classes"
    out.mkdir()
    system = root / "SystemProperties.java"
    system.write_text(SYS_PROPS)
    platform = FIXTURE / "hardening"
    session = root / "D2BinderSession.java"
    session.write_text("package adapter.activity; final class D2BinderSession {}\n")
    compiled = [platform / "Binder.java", platform / "Process.java", session]
    for line in (platform / "binder-stubs.tsv").read_text().splitlines():
        if line.startswith(("android/app/", "adapter/core/GmsM403Flags.java")):
            name, body = line.split("\t", 1)
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body + "\n")
            compiled.append(target)
    for source in (ROUTER, ROUTER.with_name("D2HandleTransport.java"), FEATURE,
                   DIRS, WIRE, CHANNEL, REBINDING, TRANSPORT, UNIX_SOCKET, OPERATION,
                   *sorted(p for p in FIXTURE.glob("*.java") if not p.name.startswith("._")), *extra):
        target = root / source.name
        target.write_text(sources.get(source, source.read_text()))
        compiled.append(target)
    invoke([jdk / "javac", "--release", "17", "-d", out, system, *compiled])
    return [jdk / "java", "-cp", out]


def native_module(root, jdk, compiler, sources, accept_fault=False):
    jdk_root = (jdk / "javac").resolve().parent.parent
    include = jdk_root / "include"
    native_os = "darwin" if OS == "Darwin" else "linux"
    name = "libtoy-fcntl-fault.dylib" if accept_fault else ("libtoy.dylib" if OS == "Darwin" else "libtoy.so")
    native = root / name
    peer = root / PEER.name
    socket = root / NATIVE_SOCKET.name
    for target, source in ((peer, PEER), (socket, NATIVE_SOCKET)):
        target.write_text(sources.get(source, source.read_text()))
    fault = ["-include", FIXTURE / "accept_fcntl_fault.h"] if accept_fault else []
    invoke([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fPIC", *fault,
            "-dynamiclib" if OS == "Darwin" else "-shared",
            "-I", include, "-I", include / native_os, "-I", PEER.parent,
            peer, socket, FIXTURE / "host_native.cpp", "-o", native])
    return native


def accept_fcntl_fault(java, native, root):
    address = socket_address(root)
    try:
        result = subprocess.run([*java, "-Dd2.toy.native=" + str(native),
                                 "adapter.activity.AcceptFcntlFaultTest", address],
                                capture_output=True, text=True, timeout=15)
        marker = "INJECT accepted F_SETFL EINVAL"
        lines = result.stderr.splitlines()
        if lines.count(marker) != 1:
            raise RuntimeError(f"missing or repeated F_SETFL injection\n{result.stdout}{result.stderr}")
        if result.returncode and "java.lang.AssertionError: accepted F_SETFL failure did not throw" in result.stderr:
            raise TestedAssertion(result.stderr)
        if (result.returncode or lines != [marker]
                or result.stdout.splitlines() != ["ACCEPT F_SETFL EINVAL THREW", "ACCEPT NEXT PEER PASS"]):
            raise RuntimeError(result.stdout + result.stderr)
        print(result.stderr + result.stdout, end="")
    finally:
        Path(address).unlink(missing_ok=True)


def read_line(proc, timeout, invariant):
    if not select.select([proc.stdout], [], [], timeout)[0]:
        raise RuntimeError(invariant)
    line = proc.stdout.readline()
    if not line:
        _, err = proc.communicate(timeout=5)
        messages = err.decode(errors="replace")
        if "java.lang.AssertionError:" in messages:
            raise TestedAssertion(messages)
        raise RuntimeError(invariant + "\n" + messages)
    return line.decode().rstrip()


def socket_address(root):
    if OS == "Linux":
        return f"@nhp.d2.v1.{os.getuid()}.{uuid.uuid4().hex[:16]}"
    return str(root / "s")


def socket_workspace():
    # Darwin's sun_path holds 104 bytes including the terminator. The
    # registered runner's per-test TMPDIR can exceed that before the suffix.
    if OS == "Darwin":
        return tempfile.TemporaryDirectory(prefix="nh-d2-", dir="/private/tmp")
    return nullcontext()


def stop(proc):
    if proc.poll() is None:
        proc.kill()
    proc.communicate(timeout=5)


def serve(command, address, uid, count, recovery=False):
    role = "serve-recovery" if recovery else "serve"
    proc = subprocess.Popen([*command, role, address, str(uid), str(count)],
                            stdin=subprocess.PIPE if recovery else None,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    try:
        ready = read_line(proc, 10, "toy server did not become ready")
        if ready != f"READY uid={os.getuid()} pid={proc.pid}":
            raise TestedAssertion(ready)
        print(ready)
        return proc
    except BaseException:
        stop(proc)
        raise


def toy(command, root, sockets, grant, repetitions):
    address = socket_address(sockets)
    owner = os.getuid()
    allowed_uid = owner if grant else owner + 1
    server = serve(command, address, allowed_uid, repetitions)
    try:
        file = root / "body"
        file.write_bytes(b"+")
        client = invoke([*command, "call", address, str(owner), str(grant).lower(),
                         str(repetitions), file], assertion=True)
        out, err = (part.decode(errors="replace") for part in server.communicate(timeout=15))
        if server.returncode:
            if "java.lang.AssertionError:" in err:
                raise TestedAssertion(out + err)
            raise RuntimeError(out + err)
        word = "ALLOW" if grant else "DENY"
        if sum(line.startswith(f"{word} uid={owner} pid=") for line in out.splitlines()) != repetitions:
            raise TestedAssertion(out + client)
        if err:
            raise RuntimeError(err)
        print(out + client, end="")
    finally:
        stop(server)
        if OS == "Darwin":
            Path(address).unlink(missing_ok=True)


def handles(command, root):
    address = socket_address(root)
    owner = os.getuid()
    server = serve(command, address, owner, 3)
    try:
        out = invoke([*command, "handles", address, str(owner)], assertion=True)
        if out.splitlines() != ["HANDLE PROVIDER PASS", "HANDLE OBSERVER PASS", "HANDLE RECEIVER PASS"]:
            raise TestedAssertion(out)
        _, err = server.communicate(timeout=15)
        if server.returncode or err:
            raise RuntimeError(err.decode(errors="replace"))
        print(out, end="")
    finally:
        stop(server)
        if OS == "Darwin":
            Path(address).unlink(missing_ok=True)


def socket_fds(pid):
    if OS != "Linux":
        return None
    files = Path(f"/proc/{pid}/fd")
    count = 0
    for entry in files.iterdir():
        try:
            count += os.readlink(entry).startswith("socket:[")
        except FileNotFoundError:
            # JVM background tasks may release an incidental fd during enumeration.
            continue
    return count


def controls(command, root, sockets):
    address = socket_address(sockets)
    uid = os.getuid()
    recovery = OS == "Darwin"
    server = serve(command, address, uid, 4 if recovery else 3, recovery=recovery)
    try:
        invoke([*command, "early", address], assertion=True)
        if recovery and read_line(server, 10, "missing pre-auth rejection") != "REFUSE FRAME":
            raise TestedAssertion("early transaction was not rejected before accept recovery")
        invoke([*command, "instant-close", address, str(uid)], assertion=True)
        file = root / "body"
        file.write_bytes(b"+")
        # Client checks the authenticated server UID before sending HELLO.
        invoke([*command, "call", address, str(uid + 1), "false", "1", file], assertion=True)
        if recovery:
            server.stdin.write(b"\n")
            try:
                client = invoke([*command, "call", address, str(uid), "true", "1", file], assertion=True)
            except RuntimeError:
                _, error = server.communicate(timeout=15)
                details = error.decode(errors="replace")
                if ("java.io.IOException: Invalid argument" in details
                        and "D2UnixSocket.accept(Native Method)" in details):
                    raise TestedAssertion("listener stopped after pre-HELLO disconnect\n" + details)
                raise
            if client.splitlines() != ["CLIENT ALLOWED"]:
                raise TestedAssertion("valid follow-up client was not admitted\n" + client)
        out, err = (part.decode(errors="replace") for part in server.communicate(timeout=15))
        lines = out.splitlines()
        if recovery:
            # The kernel can discard disconnected peers before Java sees them.
            expected = (lines[-1:] and len(lines) <= 3 and lines[-1].startswith(f"ALLOW uid={uid} pid=")
                        and all(line == "REFUSE FRAME" for line in lines[:-1]))
        else:
            expected = lines == ["REFUSE FRAME"] * 3
        if server.returncode or not expected or err:
            raise TestedAssertion(out + err)
        print("PREAUTH / INSTANT CLOSE / ENDPOINT-MISMATCH PASS")
    finally:
        stop(server)
        if OS == "Darwin":
            Path(address).unlink(missing_ok=True)


def death(command, root, rounds):
    address = socket_address(root)
    uid = os.getuid()
    with subprocess.Popen([*command, "death", address, str(uid)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0) as client:
        try:
            sockets = []
            for i in range(rounds):
                for operation, expected in (("stall", "DEAD"), ("call", "RECONNECTED")):
                    server = serve(command, address, uid, 1)
                    try:
                        client.stdin.write((operation + "\n").encode())
                        client.stdin.flush()
                        bound = read_line(client, 10, "client did not connect")
                        if bound != f"BOUND peer={server.pid}":
                            raise TestedAssertion(bound)
                        peer = read_line(server, 10, "server did not obtain peer credentials")
                        if peer != f"ALLOW uid={uid} pid={client.pid}":
                            raise TestedAssertion(peer)
                        if operation == "stall":
                            if read_line(server, 10, "call never reached service") != "STALLING":
                                raise TestedAssertion("call never reached the authenticated dispatcher")
                            started = time.monotonic_ns()
                            server.kill()
                            server.wait(timeout=5)
                            try:
                                line = read_line(client, 1, "pending caller was not released after SIGKILL")
                            except RuntimeError as e:
                                raise TestedAssertion(str(e)) from e
                            elapsed = (time.monotonic_ns() - started) / 1e6
                            # 宽松上限：只抓阻塞退化，不抓负载抖动（用户 12-07 计时假失败决定）
                            if elapsed > 5000:
                                raise TestedAssertion(f"death notification took {elapsed:.3f} ms")
                            print(f"DEATH round={i + 1} server={server.pid} client={client.pid} ms={elapsed:.3f}")
                        else:
                            line = read_line(client, 10, "reconnect failed")
                            server.wait(timeout=5)
                            sockets.append(socket_fds(client.pid))
                            print(f"RECONNECT round={i + 1} server={server.pid} client={client.pid}"
                                  f" client_socket_fds={sockets[-1]}")
                        if line != expected:
                            raise TestedAssertion(line)
                    finally:
                        stop(server)
                        if OS == "Darwin":
                            Path(address).unlink(missing_ok=True)
            if OS == "Linux" and max(sockets) != min(sockets):
                raise TestedAssertion(f"socket fd count changed across reconnects: {sockets}")
            client.stdin.write(b"exit\n")
            client.stdin.flush()
            _, err = client.communicate(timeout=10)
            if client.returncode or err:
                raise RuntimeError(err)
        finally:
            stop(client)

def rebinding(java, native, command, root):
    address = socket_address(root)
    uid = os.getuid()
    first = serve(command, address, uid, 1)
    second = None
    client = subprocess.Popen([*java, "-Dd2.toy.native=" + str(native),
                               "adapter.activity.RebindingApp", address, str(uid)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              bufsize=0)
    try:
        actual = read_line(client, 5, "initial binding never connected")
        if actual != f"CONNECTED generation=1 pid={first.pid}":
            raise TestedAssertion(actual)
        print(actual)
        first.kill()
        first.wait(timeout=5)
        if OS == "Darwin":
            Path(address).unlink(missing_ok=True)
        second = serve(command, address, uid, 1)
        actual = read_line(client, 8, "retained binding never reconnected")
        while actual.startswith("RETRY "):
            print(actual)
            actual = read_line(client, 8, "retained binding never reconnected")
        if actual != f"CONNECTED generation=2 pid={second.pid}":
            raise TestedAssertion(actual)
        print(actual)
        if read_line(client, 5, "stale generation check did not finish") != "STALE DEATH IGNORED":
            raise TestedAssertion("stale generation check failed")
        client.stdin.write(b"unbind\n")
        client.stdin.flush()
        if read_line(client, 5, "unbind check did not finish") != "EXPLICIT UNBIND PASS":
            raise TestedAssertion("listener reconnected after unbind")
        client.wait(timeout=5)
        second.wait(timeout=5)
        if client.returncode or second.returncode:
            raise RuntimeError("recovery child failed")
        print("STALE DEATH IGNORED / EXPLICIT UNBIND PASS")
    finally:
        stop(client)
        stop(first)
        if second is not None:
            stop(second)
        if OS == "Darwin":
            Path(address).unlink(missing_ok=True)


def run(jdk, compiler, run_root, label, sources=None, only=None):
    sources = sources or {}
    with tempfile.TemporaryDirectory(prefix=label + "-", dir=run_root) as temp, socket_workspace() as socket_dir:
        root = Path(temp)
        sockets = Path(socket_dir or temp)
        java = java_module(root, jdk, sources)
        if only in (None, "policy"):
            print(invoke([*java, "adapter.activity.PolicyTest"], assertion=True), end="")
        if only in (None, "feature"):
            for flags in ([], ["-Dpersist.oh.adapter.gms_m403=true"], ["-Dpersist.oh.adapter.gms_d2=true"]):
                print(invoke([*java, *flags, "adapter.activity.FeatureTest"], assertion=True), end="")
        if only in (None, "dirs"):
            print(invoke([*java, "adapter.packagemanager.DataDirsTest", root], assertion=True), end="")
        if only in (None, "wire"):
            print(invoke([*java, "adapter.activity.WireTest"], assertion=True), end="")
        if only is None:
            print(invoke([*java, "adapter.activity.TrackedReconnectTest"], assertion=True), end="")
        if OS == "Darwin" and only in (None, "darwin-fcntl"):
            accept_fcntl_fault(java, native_module(root, jdk, compiler, sources, accept_fault=True), sockets)
        if only in (None, "socket", "auth", "death", "fd-errors", "handles", "drain",
                    "handshake-deadline", "handshake-late-auth", "handshake-replacement",
                    "handshake-cleanup", "peer-pidfd",
                    "rebinding", "darwin-accept"):
            native = native_module(root, jdk, compiler, sources)
            command = [*java, "-Dd2.toy.native=" + str(native), "adapter.activity.ToyApp"]
            if only in (None, "socket"):
                toy(command, root, sockets, grant=True, repetitions=6 if only is None else 1)
                toy(command, root, sockets, grant=False, repetitions=1)
            if only in (None, "auth", "darwin-accept"):
                controls(command, root, sockets)
            if only in (None, "handles"):
                handles(command, sockets)
            if only in (None, "death"):
                death(command, sockets, 5 if only is None else 1)
            if only in (None, "rebinding"):
                rebinding(java, native, command, sockets)
            witnesses = (
                ("drain", "DrainTest", "false"),
                ("drain", "DrainTest", "true"),
                ("drain", "ReplyScopeTest"),
                ("handshake-deadline", "HandshakeDeadlineTest"),
                ("handshake-deadline", "HandshakeDeadlineTest", "busy"),
                ("handshake-late-auth", "HandshakeDeadlineTest", "late"),
                ("handshake-replacement", "HandshakeDeadlineTest", "replacement"),
                ("handshake-cleanup", "HandshakeCleanupTest"),
                ("handshake-cleanup", "PostAckCleanupTest"),
            )
            if OS == "Linux":
                witnesses += (("peer-pidfd", "PeerLifetimeTest"),)
            for check, name, *arguments in witnesses:
                if only not in (None, check):
                    continue
                address = socket_address(sockets)
                try:
                    print(invoke([*java, "-Dd2.toy.native=" + str(native),
                                  "adapter.activity." + name, address, *arguments],
                                 assertion=True), end="")
                finally:
                    if OS == "Darwin":
                        Path(address).unlink(missing_ok=True)
            if only in (None, "fd-errors") and OS == "Linux":
                print(invoke([*command, "fd-errors"], assertion=True), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, help="parent for temporary build and socket directories")
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if args.selftest_mutations:
        if not all([mutanchors.check(name, path.read_text(), before)
                    for name, path, before, _, _ in MUTANTS]):
            mutanchors.done(len(MUTANTS))
            return 1
        mutanchors.done(len(MUTANTS))
    if OS not in ("Linux", "Darwin"):
        return hostreq.skip(__file__, "Unix peer credentials require Linux or Darwin")
    jdk = hostreq.jdk_bin(__file__)
    compiler = shutil.which(os.environ.get("CXX", "c++"))
    if compiler is None:
        return hostreq.skip(__file__, "C++ compiler unavailable")
    print(f"HOST {platform.node()} {OS} {platform.machine()} {jdk} {compiler}", flush=True)
    run(jdk, compiler, args.work, "base")
    if args.selftest_mutations:
        killed = 0
        attempted = 0
        for name, path, before, after, check in MUTANTS:
            if (check in ("fd-errors", "peer-pidfd") and OS != "Linux"
                    or check.startswith("darwin-") and OS != "Darwin"):
                print(f"{name} SKIP requires {'Darwin' if check.startswith('darwin-') else 'Linux'}", flush=True)
                continue
            attempted += 1
            try:
                run(jdk, compiler, args.work, name, {path: path.read_text().replace(before, after, 1)}, check)
            except TestedAssertion as failure:
                print(f"{name} KILLED {failure}", flush=True)
                killed += 1
            else:
                print(f"{name} SURVIVED", flush=True)
        print(f"MUTANTS {killed}/{attempted} KILLED ({len(MUTANTS) - attempted} platform skips)", flush=True)
        return int(killed != attempted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
