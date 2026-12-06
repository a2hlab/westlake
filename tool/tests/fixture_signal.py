"""Signal a host fixture only after verifying its recorded argv and session."""
import ctypes
import json
import os
from pathlib import Path
import signal
import sys


def fixture_python():
    if sys.platform != "darwin":
        return sys.executable
    # Apple's Python launcher execs a different binary and replaces argv[0].
    # Start that binary directly so the recorded argv matches the worker.
    proc_pidpath = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True).proc_pidpath
    proc_pidpath.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
    path = ctypes.create_string_buffer(4096)
    if proc_pidpath(os.getpid(), path, len(path)) <= 0:
        raise OSError(ctypes.get_errno(), "proc_pidpath for fixture Python")
    return os.fsdecode(path.value)


def darwin_argv(pid):
    sysctl = ctypes.CDLL(None, use_errno=True).sysctl
    sysctl.argtypes = (ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p,
                       ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t)
    mib = (ctypes.c_int * 3)(1, 49, pid)  # CTL_KERN, KERN_PROCARGS2
    size = ctypes.c_size_t()
    if sysctl(mib, len(mib), None, ctypes.byref(size), None, 0) != 0:
        raise OSError(ctypes.get_errno(), "sysctl size for fixture argv")
    data = ctypes.create_string_buffer(size.value)
    if sysctl(mib, len(mib), data, ctypes.byref(size), None, 0) != 0:
        raise OSError(ctypes.get_errno(), "sysctl read for fixture argv")
    raw = data.raw[:size.value]
    # The native argc is followed by the executable path, null padding and argv.
    count_size = ctypes.sizeof(ctypes.c_int)
    argc = int.from_bytes(raw[:count_size], sys.byteorder, signed=True)
    arg_data = raw[count_size:].partition(b"\0")[2].lstrip(b"\0")
    args = arg_data.split(b"\0", argc) if argc > 0 else []
    if len(args) != argc + 1:
        raise RuntimeError("incomplete fixture argv")
    return args[:argc]


def signal_verified(pid, argv, sig, *, group=False, session=None):
    if session is None:
        session = pid
    if pid <= 1 or os.getsid(pid) != session or (group and os.getpgid(pid) != pid):
        raise RuntimeError("fixture signal target is not the recorded session leader")
    if sys.platform.startswith("linux"):
        actual = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")[:-1]
    else:
        actual = darwin_argv(pid)
    if actual != [os.fsencode(arg) for arg in argv]:
        raise RuntimeError("fixture signal target does not match the recorded argv")
    if group:
        os.killpg(pid, sig)
    else:
        os.kill(pid, sig)


def stop_fixture_child(child, *, group=False):
    if child.poll() is None:
        try:
            signal_verified(child.pid, child.args, signal.SIGKILL, group=group)
        except (OSError, RuntimeError):
            if child.poll() is None:
                raise
    child.wait()


if __name__ == "__main__":
    target = json.loads(Path(os.environ["FAKE_SIGNAL_TARGET"]).read_text())
    pid, argv = target["pid"], target["argv"]
    if len(sys.argv) == 3 and pid != int(sys.argv[2]):
        raise RuntimeError("fixture signal target does not match the expected PID")
    sig = {"TERM": signal.SIGTERM, "INT": signal.SIGINT, "KILL": signal.SIGKILL, "9": signal.SIGKILL}[sys.argv[1]]
    signal_verified(pid, argv, sig)
