"""What a host test needs from the host it runs on, and the one way a test says it cannot run here (T63).

A test that cannot run on this host prints `SKIP <test>: <reason>` as its LAST line and exits SKIP_RC (77).  It never
exits 0: a pass means the checks ran.  tool/tests/run_host_suite.py records rc 77 with that line (this test's name, at
the start of the line, the last line) as "skip" (not run here: not a pass, not a failure); rc 77 otherwise is a failure;
rc 0 with a SKIP line (a part not run) is a skip too.  tool/proc_check treats a skip as not run (see its README).

bash4_first_on_path (T141): scripts under test start children with plain `bash`, so a private dir whose only entry is
`bash` -> the bash >= 4 (absolute) goes first on PATH -- a Mac run must not depend on the caller's PATH (ssh gives
/bin/bash 3.2), and no other tool's resolution changes.  jdk_bin (T121): the first JDK that runs here (java and javac
-version, rc 0, major >= JDK_MIN), never one only because its files exist (the AOSP linux-x86 prebuilt on an arm64 Mac
is an Exec format error).  NH_TEST_JDK_CANDIDATES (os.pathsep list) replaces jdk_candidates() -- for
host_skip_contract_test only; run_host_suite.py refuses to start with it set, as with NH_TEST_HOST_OS.

host_exclusive (T196): a host-wide lock for a GROUP of tests that must not run at the same time on one host, whoever
runs them (two host suites, a suite and a manual run, two users).  lockctl refuses a stale-lock takeover while any
live process on the host names the board's serial or the run (lockctl.py live_refs) -- right on a real board, but
the board-lock fixtures of several tests share their serials, so two copies of such a test on one host (main-green
and a PR suite on a shared CI host, 2026-11-27, T196) refused each other's takeovers.  A POSIX record lock (fcntl.lockf:
held by this process only, released when it exits, never by a child that outlives it) on
/tmp/nanhaiplus-hosttest-<group>.lock (mode 0666: any user of the host), waited for at most
min(HOST_EXCLUSIVE_WAIT_S, NH_SUITE_TIMEOUT - HOST_EXCLUSIVE_BUDGET_S) -- below run_host_suite's per-test timeout, so
a queued test fails with its reason, not as a TIMEOUT; NH_SUITE_TIMEOUT is the runner's --timeout (it exports it).
The holder exports NH_HOST_EXCLUSIVE_HELD=<group>:<pid>:<start> (its pid and that pid's start time) so its own
children (case workers, mutant copies) do not wait for it: a process re-enters only when that pid is alive, has that
start (a reused pid cannot stand in for the holder), is one of its ancestors (the ppid chain), AND still holds the lock:
F_GETLK on the group's lock file names exactly that pid as the write-lock holder (a holder that exec'd keeping the flag
has lost its O_CLOEXEC lock while its pid and start stay the same: Codex T196 r2).  Anything else -- a
flag that leaked into a shell or another tree, a bare group name, an ancestry or start that cannot be read -- queues
like any other run: re-entry never fails open.  run_host_suite.py drops the flag before it starts a test.
A wait prints `HOST-EXCLUSIVE <group> waited <n>s` (the suite log has it); a lock it cannot open or take is a FAIL
(exit 1, `FAIL HOST-EXCLUSIVE <group>: ...`), never a skip.

ps_scope (T196, test-host): the lock above only keeps TESTS apart.  A real tool elsewhere on the host can name a fixture
serial too: on a shared test host another process may poll a device serial, and
a test may reuse that fixture serial, so lockctl's live_refs saw the guard
and refused the test's takeovers (#294's head suite).  ps_scope(dir) writes a `ps` into DIR and returns the env for the
tool under test: that ps first on PATH (lockctl reads the table through `ps` on PATH, lockctl.PS), the real ps, and the
test's pid.  For lockctl's one snapshot call (-axo pid=,ppid=,etime=,command=) it prints only the rows of processes
under that pid (the test's own tree: its workers, decoys, owners); any other call it passes through.  A table it
cannot trust makes it exit 3, so lockctl reads "unreadable" and the test fails -- it never hides rows by guessing: a
row it cannot parse (pid, ppid, etime as lockctl reads them), a pid listed twice, the root not listed, a ppid that is
neither 0 nor a listed pid, a ppid cycle (the table is read up to 3 times first: a process can exit between rows).

NH_TEST_HOST_OS overrides the host's OS name (platform.system()) -- for host_skip_contract_test only, to see a
Linux-only test skip on a Linux host.  run_host_suite.py refuses to start with it set (Codex #243 r1-8).
"""
import atexit
import functools
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

SKIP_RC = 77
SKIP_LINE = re.compile(r"^SKIP (\S+): (\S.*)$", re.M)


def host_os():
    return os.environ.get("NH_TEST_HOST_OS") or platform.system()


HOST_EXCLUSIVE_WAIT_S = 1800     # at most this long in the queue ...
HOST_EXCLUSIVE_BUDGET_S = 900    # ... and the runner's per-test timeout must leave the test this much after it
_HOST_EXCLUSIVE = {}


def proc_start(pid):
    """a process's start time as text (Linux: /proc/<pid>/stat field 22, clock ticks since boot; elsewhere:
    `ps -o lstart=`), or None when it cannot be read"""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[19]   # fields after "(comm)" start at field 3
    except (OSError, IndexError):
        pass
    try:
        r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return (" ".join(r.stdout.split()) or None) if r.returncode == 0 else None   # ps pads lstart's day field


def proc_ppid(pid):
    """a process's parent pid, or None when it cannot be read"""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        pass
    try:
        r = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


def holder_is_ancestor(pid, start):
    """True: PID, started at START, is one of this process's ancestors; False: it is not; None: undecided"""
    a = os.getppid()
    for _ in range(4096):
        if a == pid:
            return proc_start(pid) == start
        if a <= 1:
            return False
        a = proc_ppid(a)
        if a is None:
            return None
    return None


def lock_holder_pid(path):
    """the pid holding a POSIX write lock on PATH (F_GETLK), 0 when nobody holds one, None when it cannot be asked"""
    import fcntl
    import struct
    if sys.platform.startswith("linux"):     # struct flock { short l_type, l_whence; off_t l_start, l_len; pid_t l_pid; }
        fmt, pad = "hhqqi", 4
    elif sys.platform == "darwin":           # struct flock { off_t l_start, l_len; pid_t l_pid; short l_type, l_whence; }
        fmt, pad = "qqihh", 0
    else:
        return None
    try:
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        if fmt == "hhqqi":
            arg = struct.pack(fmt, fcntl.F_WRLCK, 0, 0, 0, 0) + bytes(pad)
            l_type, _, _, _, l_pid = struct.unpack(fmt, fcntl.fcntl(fd, fcntl.F_GETLK, arg)[:struct.calcsize(fmt)])
        else:
            arg = struct.pack(fmt, 0, 0, 0, fcntl.F_WRLCK, 0)
            _, _, l_pid, l_type, _ = struct.unpack(fmt, fcntl.fcntl(fd, fcntl.F_GETLK, arg))
    except OSError:
        return None
    finally:
        os.close(fd)   # this process holds no lock on the file, so closing it releases nothing
    if l_type == fcntl.F_UNLCK:
        return 0
    return l_pid if l_type == fcntl.F_WRLCK else None


def window_env(receipt):
    """Translate an actual v3 acquisition receipt for a synthetic child entry."""
    identity = receipt["identity"]
    return {
        "WINDOW_LOCK": receipt["token"],
        "WINDOW_ROOT_ID": ":".join(str(identity[k]) for k in ("root_dev", "root_ino")),
        "WINDOW_LOCK_ID": ":".join(str(identity[k]) for k in ("dev", "ino", "journal_dev", "journal_ino")),
    }


def host_exclusive(group):
    """Hold the host-wide lock of GROUP until this process exits (see the module doc)."""
    import errno
    import fcntl
    import time
    held = [e for e in os.environ.get("NH_HOST_EXCLUSIVE_HELD", "").split(",") if e]
    if group in _HOST_EXCLUSIVE:   # already ours
        return
    path = "/tmp/nanhaiplus-hosttest-%s.lock" % group
    for e in held:                 # our parent's (or further up): a live ancestor with that start that HOLDS the lock
        g, _, rest = e.partition(":")
        pid, _, start = rest.partition(":")
        if g == group and pid.isdigit() and start:
            if holder_is_ancestor(int(pid), start) is True:
                if lock_holder_pid(path) == int(pid):
                    return

    def fail(why):
        print("FAIL HOST-EXCLUSIVE %s: %s" % (group, why), flush=True)
        sys.exit(1)
    limit = HOST_EXCLUSIVE_WAIT_S
    t = os.environ.get("NH_SUITE_TIMEOUT", "")
    if t.isdigit():
        limit = min(limit, int(t) - HOST_EXCLUSIVE_BUDGET_S)
    fd = None
    for _ in range(5):   # an existing file is opened WITHOUT O_CREAT: Linux fs.protected_regular refuses O_CREAT on
        try:             # another user's file in sticky /tmp (Codex T196 r1)
            fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
            break
        except FileNotFoundError:
            pass
        except OSError as e:
            fail("cannot open %s: %s (another user's lock file must be mode 0666)" % (path, e))
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o666)
            break
        except FileExistsError:
            continue     # another run created it meanwhile: open it as it is
        except OSError as e:
            fail("cannot create %s: %s" % (path, e))
    if fd is None:
        fail("cannot open %s: it keeps appearing and vanishing" % path)
    try:
        st = os.fstat(fd)
        if st.st_uid == os.geteuid() and st.st_mode & 0o777 != 0o666:
            os.fchmod(fd, 0o666)   # umask: every user of the host must be able to take it
    except OSError as e:
        fail("cannot make %s mode 0666: %s" % (path, e))
    t0 = time.monotonic()
    while True:
        try:
            fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError as e:
            if e.errno not in (errno.EACCES, errno.EAGAIN):
                fail("cannot lock %s: %s" % (path, e))
        if time.monotonic() - t0 >= limit:
            fail("%s held by another run for %ds (limit %ds); not run" % (path, time.monotonic() - t0, limit))
        time.sleep(1)
    waited = time.monotonic() - t0
    if waited >= 1:
        print("HOST-EXCLUSIVE %s waited %ds" % (group, waited), flush=True)
    _HOST_EXCLUSIVE[group] = fd   # open (and locked) until this process exits
    me = proc_start(os.getpid())
    if not me:
        fail("cannot read this process's start time: its children could not re-enter %s" % group)
    os.environ["NH_HOST_EXCLUSIVE_HELD"] = ",".join([e for e in held if e.partition(":")[0] != group]
                                                    + ["%s:%d:%s" % (group, os.getpid(), me)])


PS_SCOPE_ARGS = ["-axo", "pid=,ppid=,etime=,command="]    # lockctl.snapshot()'s call
PS_SCOPE_SHIM = """#!%s
# hostreq.ps_scope's ps (T196): lockctl's snapshot call shows only NH_PS_SCOPE_ROOT's process tree
import os, re, subprocess, sys
ETIME = re.compile(r"^(?:(?:\\d+-)?\\d+:)?\\d+:\\d+$")
if sys.argv[1:] != %r:
    p = subprocess.run([os.environ["NH_PS_REAL"]] + sys.argv[1:], stdout=subprocess.PIPE)
    sys.stdout.buffer.write(p.stdout)
    sys.exit(p.returncode)
root = int(os.environ["NH_PS_SCOPE_ROOT"])


def table():
    # (rows, why): the rows of root's tree, or None and why the table cannot be trusted
    p = subprocess.run([os.environ["NH_PS_REAL"]] + sys.argv[1:], stdout=subprocess.PIPE)
    if p.returncode != 0:
        return None, "ps rc %%d" %% p.returncode
    parent, rows = {}, []
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        f = line.split(None, 3)
        if len(f) < 3 or not f[0].isdigit() or not f[1].isdigit() or not ETIME.match(f[2]):
            return None, "row not parsed: %%r" %% line[:80]
        if int(f[0]) in parent:
            return None, "pid %%s listed twice" %% f[0]
        parent[int(f[0])] = int(f[1])
        rows.append((int(f[0]), line))
    if root not in parent:
        return None, "root %%d not listed" %% root
    for pid, pp in parent.items():
        if pp != 0 and pp not in parent:
            return None, "pid %%d: ppid %%d not listed" %% (pid, pp)
    keep = set()
    for pid in parent:   # every chain up to 0, with a visited set: any revisit is a cycle, through the root or not
        seen, a = set(), pid
        while a != 0:
            if a in seen:
                return None, "ppid cycle at pid %%d" %% a
            seen.add(a)
            a = parent[a]
        if root in seen:
            keep.add(pid)
    return [(pid, line) for pid, line in rows if pid in keep], None


for attempt in range(3):
    rows, why = table()
    if rows is not None:
        sys.stdout.write("".join(line + "\\n" for pid, line in rows))
        sys.exit(0)
sys.stderr.write("ps_scope: process table not trusted: %%s\\n" %% why)
sys.exit(3)
"""


def ps_scope(directory, root=None):
    """env additions for a tool under test that reads the process table through `ps` on PATH (see the module doc)"""
    real = shutil.which("ps")
    if not real:
        print("FAIL PS-SCOPE: no ps on PATH", flush=True)
        sys.exit(1)
    d = Path(directory) / "ps-scope"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ps").write_text(PS_SCOPE_SHIM % (sys.executable, PS_SCOPE_ARGS))
    (d / "ps").chmod(0o755)
    return {"PATH": str(d) + os.pathsep + os.environ.get("PATH", ""), "NH_PS_REAL": real,
            "NH_PS_SCOPE_ROOT": str(root or os.getpid())}


def skip(test, reason):
    print("SKIP %s: %s" % (test, reason), flush=True)
    sys.exit(SKIP_RC)


def require_linux(test, why):
    """Skip unless the host is Linux; why = what in the test is Linux-only."""
    if host_os() != "Linux":
        skip(test, "Linux-only (%s); this host is %s" % (why, host_os()))


def bash_major(path, search=None):
    """bash's major version, or None.  Without BASH_ENV (a startup file that prints would hide the number), only from
    a probe that exits 0 (r2-5), from the last "\n" line of its output (Codex #243 r1-7).  search: the PATH the probe
    runs under (default: ours)."""
    env = {k: v for k, v in os.environ.items() if k not in ("BASH_ENV", "ENV")}
    if search is not None:
        env["PATH"] = search
    try:
        r = subprocess.run([path, "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True, timeout=30, env=env)
        if r.returncode != 0:
            return None
        return int(r.stdout.rstrip("\n").split("\n")[-1])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def bash4(test, why):
    """The bash for scripts that need bash >= 4: TEST_BASH when set (it must be >= 4, else the test fails: a broken
    setting is not a reason to skip), else bash on PATH when it is >= 4, else skip."""
    tb = os.environ.get("TEST_BASH")
    if tb:
        ab = tb if os.sep in tb else shutil.which(tb)   # a bare name only from PATH, never a file in the cwd (r280b-1)
        ab = os.path.abspath(ab) if ab else None
        v = bash_major(ab) if ab else None
        if v is None or v < 4:
            print("FAIL %s: TEST_BASH=%s is not bash >= 4 (major %s)" % (test, tb, v), flush=True)
            sys.exit(1)
        return ab
    b = shutil.which("bash")
    v = bash_major(b) if b else None
    if v is not None and v >= 4:
        return os.path.abspath(b)
    skip(test, "needs bash >= 4 (%s); bash on PATH is %s (major %s) and TEST_BASH is not set" % (why, b, v))


def bash4_first_on_path(test, why):
    """bash4() (absolute), and a private dir holding only `bash` -> it put first on PATH, so plain `bash` in every
    subprocess of this test is that bash (whatever its own name, e.g. bash5); checked: `bash` on the new PATH is the
    link and says >= 4, else FAIL.  Returns the bash."""
    b = bash4(test, why)
    d = tempfile.mkdtemp(prefix="hostreq-bash4-")
    atexit.register(shutil.rmtree, d, True)
    os.symlink(b, os.path.join(d, "bash"))
    path = d + os.pathsep + os.environ.get("PATH", "")
    got = shutil.which("bash", path=path)
    v = bash_major(got, path) if got else None   # under the new PATH: a wrapper that runs `bash` meets itself (r280b-1)
    if got != os.path.join(d, "bash") or v is None or v < 4:
        print("FAIL %s: bash on the test PATH is %s (major %s), not %s" % (test, got, v, b), flush=True)
        sys.exit(1)
    os.environ["PATH"] = path
    return b


JDK_MIN = 21


def jdk_major(bin_dir):
    """The JDK major version in bin_dir when `java -version` and `javac -version` both run there, exit 0 and agree."""
    majors = []
    for tool, pat in (("java", r'version "(\d+)'), ("javac", r"javac (\d+)")):
        try:   # any byte (a non-UTF-8 JAVA_TOOL_OPTIONS echo) decodes; any failure means: not this JDK
            r = subprocess.run([os.path.join(bin_dir, tool), "-version"], capture_output=True, timeout=60)
            out = (r.stdout + r.stderr).decode("utf-8", "replace")
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        m = re.search(pat, out)
        if r.returncode != 0 or not m:
            return None
        majors.append(int(m.group(1)))
    return majors[0] if majors[0] == majors[1] else None


def jdk_candidates():
    """Where a JDK is looked for when JAVA_HOME is not set, in order: the AOSP jdk21 prebuilt for this OS and CPU only
    (AOSP_ROOT, ~/aosp, ~/aosp, ~/aosp: the registered Mac nodes
    have no other JDK), Homebrew openjdk,
    /usr/libexec/java_home, javac on PATH."""
    if os.environ.get("NH_TEST_JDK_CANDIDATES") is not None:   # test-only (see the module doc)
        return [os.path.abspath(c) for c in os.environ["NH_TEST_JDK_CANDIDATES"].split(os.pathsep) if c]
    sub = {("Darwin", "arm64"): "darwin-arm64", ("Darwin", "x86_64"): "darwin-x86",
           ("Linux", "x86_64"): "linux-x86"}.get((platform.system(), platform.machine()))
    out = []
    if sub:
        for a in (os.environ.get("AOSP_ROOT"), "~/aosp", "~/aosp", "~/aosp"):
            if a:
                out.append(os.path.join(os.path.abspath(os.path.expanduser(a)), "prebuilts/jdk/jdk21", sub, "bin"))
    for brew in ("/opt/homebrew/opt", "/usr/local/opt"):
        out += [brew + "/openjdk@21/bin", brew + "/openjdk/bin"]
    try:
        r = subprocess.run(["/usr/libexec/java_home", "-v", "%d+" % JDK_MIN], capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            out.append(os.path.join(r.stdout.strip(), "bin"))
    except (OSError, subprocess.SubprocessError):   # not macOS, or it hangs
        pass
    j = shutil.which("javac")
    if j:
        out.append(os.path.dirname(j))
    return out


@functools.lru_cache(maxsize=None)
def _find_jdk(java_home):
    if java_home:
        b = os.path.join(os.path.abspath(java_home), "bin")
        v = jdk_major(b)
        if v is not None and v >= JDK_MIN:
            return b, v, None
        return None, v, "JAVA_HOME=%s is not a JDK >= %d that runs here (major %s)" % (java_home, JDK_MIN, v)
    for b in jdk_candidates():
        v = jdk_major(b)
        if v is not None and v >= JDK_MIN:
            return b, v, None
    return None, None, None


def find_jdk():
    """(bin dir, major, error) of the JDK the host tests use: JAVA_HOME when set (it must run, else error), else the
    first of jdk_candidates() that runs; (None, None, None) when there is none."""
    return _find_jdk(os.environ.get("JAVA_HOME") or "")


def jdk_bin(test):
    """The bin dir (a Path) of the JDK for this test; a JAVA_HOME that does not run FAILS (a broken setting is not a
    reason to skip); no JDK at all: skip."""
    b, _, err = find_jdk()
    if err:
        print("FAIL %s: %s" % (test, err), flush=True)
        sys.exit(1)
    if b is None:
        skip(test, "needs a JDK >= %d that runs here (java and javac); JAVA_HOME is not set and none of %s runs"
             % (JDK_MIN, ", ".join(jdk_candidates()) or "no candidate"))
    return Path(b)


def jdk_note():
    """What find_jdk() picks, for the suite's TESTS.json env line; never raises (the receipt is written regardless)."""
    try:
        b, v, err = find_jdk()
        return err or ("%s (major %d)" % (b, v) if b else "none")
    except Exception as e:
        return "unknown (%s: %s)" % (type(e).__name__, e)
