#!/usr/bin/env python3
"""Shared parallel mutation-test scheduler for tool/*/tests/mutants.py.

Core guarantees (no verdict relaxation; compatible with make_receipts.py & proc_check check 5):
  1. Deduplicated baselines: each unique baseline test runs once across workers before any mutant runs.
     Any failed, errored, or timed-out baseline aborts the run ("MUTANTS baseline not clean") before
     mutating; incomplete mutants.jsonl is left behind so make_receipts refuses partial evidence.
  2. Intra-host concurrency: bounded by NH_MUT_JOBS / --jobs (default: min(8, max(2, cpu_count//2))).
     Each baseline and mutant executes in an isolated 0o700 scratch directory, an isolated 0o700 TMPDIR,
     and its own process group.
  3. Adaptive per-row timeout + timeout_cap retry + full process-tree kill:
       timeout_s = min(timeout_cap, max(timeout_floor, timeout_mult * baseline_elapsed_s))
     Enforces timeout_floor >= 5.0s and timeout_mult >= 2.0. On first mutant timeout (with clean tree
     teardown), the mutant is re-run ONCE at timeout_cap (same cap as baseline) so a slow-but-passing
     mutant is scored SURVIVED rather than falsely KILLED. Only a second timeout at timeout_cap with
     verified zero surviving descendants (recursive ppid + pgid tree, including setsid children) is
     scored KILLED with timeout_kill=True (recorded in mutants.jsonl and TIMEOUT-KILLS.txt). Any
     surviving process after SIGKILL is an infrastructure NOT_RUN (never KILLED).
  4. Strict completion contract: if ANY row is NOT_RUN (anchor mismatch, test ERROR, or timeout cleanup
     failure) OR any watched module directory is dirty in git after the run, all diagnostic rows are
     preserved, but complete:true and MUTANTS-RUN-END are NOT emitted and summary.complete is False.
  5. Deterministic table-order output & strict permissions: enforces umask 077 (0o600 files; never
     chmods pre-existing parent directories of --json outputs).
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import datetime
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

sys.dont_write_bytecode = True

DEFAULT_TIMEOUT_FLOOR = 15.0
DEFAULT_TIMEOUT_MULT = 6.0
DEFAULT_TIMEOUT_CAP = 300.0
MIN_TIMEOUT_FLOOR = 5.0
MIN_TIMEOUT_MULT = 2.0
KILL_GRACE_S = 1.0


@dataclass(frozen=True)
class MutantSpec:
    mid: str
    name: str
    anchor: str | None
    anchor_matches: int
    baseline_key: object
    payload: object = None


@dataclass
class RunOutcome:
    kind: str  # "PASS" | "FAIL" | "ERROR" | "TIMEOUT"
    detail: str = ""
    elapsed_s: float = 0.0
    returncode: int | None = None
    pgid: int | None = None
    timeout_s: float | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class MutantResult:
    mid: str
    name: str
    status: str  # "KILLED" | "SURVIVED" | "NOT_RUN"
    anchor: str | None
    anchor_matches: int
    control: str
    reason: str = ""
    elapsed_s: float = 0.0
    timeout_kill: bool = False
    timeout_s: float | None = None
    baseline_s: float = 0.0
    pgid: int | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class RunSummary:
    run_id: str
    jobs: int
    baseline_clean: bool
    baseline_total: int
    baseline_passed: int
    baseline_failed: int
    baseline_outcomes: dict
    results: list
    timeout_kills: list
    elapsed_s: float
    complete: bool = False
    dirty_dirs: list = field(default_factory=list)


def default_jobs():
    cpu = os.cpu_count() or 4
    return min(8, max(2, cpu // 2))


def resolve_jobs(cli_jobs=None, env=None):
    env = os.environ if env is None else env
    raw = cli_jobs if cli_jobs is not None else env.get("NH_MUT_JOBS")
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return default_jobs()
    try:
        n = int(str(raw).strip())
    except ValueError as exc:
        raise ValueError("invalid NH_MUT_JOBS/--jobs value: %r" % (raw,)) from exc
    if n < 1:
        raise ValueError("NH_MUT_JOBS/--jobs must be >= 1, got %d" % n)
    return n


def _parse_pos_float(val, label):
    try:
        x = float(str(val).strip())
    except ValueError as exc:
        raise ValueError("invalid %s: %r" % (label, val)) from exc
    if not (x > 0.0) or x != x or x == float("inf"):
        raise ValueError("%s must be a finite positive number, got %r" % (label, val))
    return x


def resolve_timeouts(floor=None, mult=None, cap=None, env=None,
                     default_floor=DEFAULT_TIMEOUT_FLOOR,
                     default_mult=DEFAULT_TIMEOUT_MULT,
                     default_cap=DEFAULT_TIMEOUT_CAP):
    env = os.environ if env is None else env

    def pick(cli_v, env_k, dflt, label):
        raw = cli_v if cli_v is not None else env.get(env_k)
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            return _parse_pos_float(dflt, label)
        return _parse_pos_float(raw, label)

    f = pick(floor, "NH_MUT_TIMEOUT_FLOOR", default_floor, "timeout_floor")
    m = pick(mult, "NH_MUT_TIMEOUT_MULT", default_mult, "timeout_mult")
    c = pick(cap, "NH_MUT_TIMEOUT_CAP", default_cap, "timeout_cap")
    if f < MIN_TIMEOUT_FLOOR:
        raise ValueError("timeout_floor must be >= %.1fs, got %.3f" % (MIN_TIMEOUT_FLOOR, f))
    if m < MIN_TIMEOUT_MULT:
        raise ValueError("timeout_mult must be >= %.1f, got %.3f" % (MIN_TIMEOUT_MULT, m))
    if f > c:
        raise ValueError("timeout_floor (%.3f) exceeds timeout_cap (%.3f)" % (f, c))
    return f, m, c


def compute_adaptive_timeout(baseline_s, floor=DEFAULT_TIMEOUT_FLOOR,
                             mult=DEFAULT_TIMEOUT_MULT, cap=DEFAULT_TIMEOUT_CAP):
    b = max(0.0, float(baseline_s))
    return min(cap, max(floor, mult * b))


def reject_paths_inside(paths, forbidden_dirs):
    """Reject any output path that lies inside (or equals) any watched/forbidden directory."""
    if not forbidden_dirs:
        return
    resolved_dirs = [os.path.realpath(os.path.abspath(str(d))) for d in forbidden_dirs if d]
    for label, p in paths:
        if not p:
            continue
        cand = os.path.realpath(os.path.abspath(str(p)))
        for fdir in resolved_dirs:
            if cand == fdir or cand.startswith(fdir + os.sep):
                raise ValueError("%s path %r must not lie inside watched directory %r" % (label, str(p), fdir))


def parse_common_args(argv, default_cap=DEFAULT_TIMEOUT_CAP, forbidden_dirs=None):
    """Parse shared flags from argv, returning (opts_dict, remaining_argv)."""
    opts = {
        "verbose": False,
        "json_out": None,
        "out_dir": None,
        "jobs": None,
        "timeout_floor": None,
        "timeout_mult": None,
        "timeout_cap": None,
        "receipt_log": False,
    }
    rem = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-v":
            opts["verbose"] = True
            i += 1
        elif a == "--receipt-log":
            opts["receipt_log"] = True
            i += 1
        elif a in ("--json", "--out-dir", "--jobs", "--timeout-floor", "--timeout-mult", "--timeout-cap"):
            if i + 1 >= len(argv):
                raise ValueError("%s requires a value" % a)
            val = argv[i + 1]
            if a == "--json":
                opts["json_out"] = val
            elif a == "--out-dir":
                opts["out_dir"] = val
            elif a == "--jobs":
                opts["jobs"] = val
            elif a == "--timeout-floor":
                opts["timeout_floor"] = val
            elif a == "--timeout-mult":
                opts["timeout_mult"] = val
            elif a == "--timeout-cap":
                opts["timeout_cap"] = val
            i += 2
        elif a.startswith("--jobs="):
            opts["jobs"] = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--json="):
            opts["json_out"] = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--out-dir="):
            opts["out_dir"] = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--timeout-floor="):
            opts["timeout_floor"] = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--timeout-mult="):
            opts["timeout_mult"] = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--timeout-cap="):
            opts["timeout_cap"] = a.split("=", 1)[1]
            i += 1
        else:
            rem.append(a)
            i += 1
    opts["jobs"] = resolve_jobs(opts["jobs"])
    opts["timeout_floor"], opts["timeout_mult"], opts["timeout_cap"] = resolve_timeouts(
        opts["timeout_floor"], opts["timeout_mult"], opts["timeout_cap"], default_cap=default_cap
    )
    if opts["out_dir"]:
        opts["receipt_log"] = True
    reject_paths_inside(
        [("--json", opts["json_out"]), ("--out-dir", opts["out_dir"])],
        forbidden_dirs,
    )
    return opts, rem


def _ensure_private_dir(path):
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, 0o700)
    return p


def _write_private_file(path, text):
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.parent / (".%s.%s.tmp" % (p.name, uuid.uuid4().hex))
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def anchor_for(src, old, rel_path):
    """Return (match_count, 'rel_path:line' | None). Only an exact 1-match gets an anchor."""
    n = src.count(old)
    if n != 1:
        return n, None
    line = src[: src.index(old)].count("\n") + 1
    return 1, "%s:%d" % (rel_path, line)


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _pgid_alive(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _collect_tree_pids(root_pid):
    """Collect root_pid, all members of pgid==root_pid, and all recursive ppid descendants (incl. setsid).

    Returns (pids_set, scan_ok).
    """
    try:
        p = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,pgid="],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
        if p.returncode != 0:
            return {root_pid}, False
    except (OSError, subprocess.SubprocessError):
        return {root_pid}, False

    children = {}
    seeds = {root_pid}
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        try:
            pid, ppid, pgid = int(parts[0]), int(parts[1]), int(parts[2])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
        if pgid == root_pid:
            seeds.add(pid)

    visited = set()
    stack = list(seeds)
    while stack:
        cur = stack.pop()
        if cur in visited or cur <= 0:
            continue
        visited.add(cur)
        for ch in children.get(cur, ()):
            if ch not in visited:
                stack.append(ch)
    return visited, True


def _collect_env_tagged_pids(row_token):
    """Enumerate all processes of the current user carrying NH_MUT_ROW=<row_token> (incl. PID-1 orphans).

    Linux: reads /proc/<pid>/environ; macOS/BSD: runs `ps -u <uid> -E -ww -o pid=,command=`.
    Returns (pids_set, scan_ok).
    """
    if not row_token:
        return set(), True
    my_pid = os.getpid()
    my_uid = os.getuid()
    if os.path.isfile("/proc/self/environ"):
        needle = ("NH_MUT_ROW=" + row_token).encode("ascii")
        try:
            entries = os.listdir("/proc")
        except OSError:
            return set(), False
        hits = set()
        for name in entries:
            if not name.isdigit():
                continue
            pid = int(name)
            if pid == my_pid or pid <= 0:
                continue
            env_path = "/proc/%d/environ" % pid
            try:
                if os.stat(env_path).st_uid != my_uid:
                    continue
                with open(env_path, "rb") as fh:
                    raw = fh.read()
            except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
                continue
            if needle in raw.split(b"\x00"):
                hits.add(pid)
        return hits, True

    try:
        p = subprocess.run(
            ["ps", "-u", str(my_uid), "-E", "-ww", "-o", "pid=,command="],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=10,
        )
        if p.returncode != 0:
            return set(), False
    except (OSError, subprocess.SubprocessError):
        return set(), False

    pat = re.compile(r"(?:^|\s)NH_MUT_ROW=" + re.escape(row_token) + r"(?:\s|$)")
    hits = set()
    for line in p.stdout.splitlines():
        if not pat.search(line):
            continue
        parts = line.strip().split(None, 1)
        if not parts:
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        if pid != my_pid and pid > 0:
            hits.add(pid)
    return hits, True


def kill_process_tree(proc, root_pid, grace_s=KILL_GRACE_S, row_token=None):
    """Kill the entire process tree (pgid + ppid descendants + NH_MUT_ROW env-tagged orphans).

    Returns (all_dead: bool, survivor_pids: list[int]).
    """
    pids, scan1_ok = _collect_tree_pids(root_pid)
    env1, env1_ok = _collect_env_tagged_pids(row_token)
    pids |= env1
    termed = set(pids)
    try:
        os.killpg(root_pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    deadline = time.monotonic() + max(0.05, float(grace_s))
    while time.monotonic() < deadline:
        if proc.poll() is not None and not _pgid_alive(root_pid) and not any(_pid_alive(p) for p in pids):
            break
        time.sleep(0.05)

    pids2, scan2_ok = _collect_tree_pids(root_pid)
    env2, env2_ok = _collect_env_tagged_pids(row_token)
    newly_found = (pids2 | env2) - termed
    pids |= pids2 | env2

    if newly_found:
        for pid in newly_found:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        sub_deadline = time.monotonic() + min(0.2, max(0.05, float(grace_s)))
        while time.monotonic() < sub_deadline:
            if not any(_pid_alive(p) for p in newly_found):
                break
            time.sleep(0.05)
        env2b, env2b_ok = _collect_env_tagged_pids(row_token)
        env2_ok = env2_ok and env2b_ok
        pids |= env2b

    if proc.poll() is None or _pgid_alive(root_pid) or any(_pid_alive(p) for p in pids):
        try:
            os.killpg(root_pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        pass

    env_final = set()
    env_final_ok = True
    reap_deadline = time.monotonic() + 2.0
    while time.monotonic() < reap_deadline:
        env_final, env_final_ok = _collect_env_tagged_pids(row_token)
        if (proc.poll() is not None and not _pgid_alive(root_pid)
                and not any(_pid_alive(p) for p in pids) and env_final_ok and not env_final):
            break
        time.sleep(0.05)

    env_verify, env_verify_ok = _collect_env_tagged_pids(row_token)
    survivors = sorted({p for p in (pids | env_verify) if _pid_alive(p)} | env_verify)
    if proc.poll() is None and root_pid not in survivors:
        survivors.insert(0, root_pid)
    all_dead = (
        scan1_ok and scan2_ok and env1_ok and env2_ok and env_final_ok and env_verify_ok
        and (not survivors) and (not env_verify) and (not _pgid_alive(root_pid)) and (proc.poll() is not None)
    )
    return all_dead, survivors


_LIVE_LOCK = threading.Lock()
_LIVE_GROUPS = {}


def _terminate_all_live():
    with _LIVE_LOCK:
        items = list(_LIVE_GROUPS.items())
    for pgid, (proc, row_token) in items:
        kill_process_tree(proc, pgid, grace_s=0.2, row_token=row_token)


def run_process_group(argv, env=None, cwd=None, timeout_s=DEFAULT_TIMEOUT_CAP,
                      grace_s=KILL_GRACE_S):
    """Run argv in its own session/process group with private TMPDIR, unique NH_MUT_ROW tag, and file capture.

    Returns dict: {timed_out, cleanup_ok, survivor_pids, returncode, stdout, stderr, elapsed_s, pgid, timeout_s, row_token}.
    """
    t0 = time.monotonic()
    row_token = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="mutrun-io-") as io_dir:
        os.chmod(io_dir, 0o700)
        row_tmp = os.path.join(io_dir, "tmp")
        os.makedirs(row_tmp, mode=0o700)
        os.chmod(row_tmp, 0o700)
        run_env = dict(os.environ if env is None else env)
        run_env["PYTHONDONTWRITEBYTECODE"] = "1"
        run_env["TMPDIR"] = row_tmp
        run_env["TEMP"] = row_tmp
        run_env["TMP"] = row_tmp
        run_env["NH_MUT_ROW"] = row_token

        out_p = os.path.join(io_dir, "stdout.log")
        err_p = os.path.join(io_dir, "stderr.log")
        out_fd = os.open(out_p, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        err_fd = os.open(err_p, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(out_fd, "w+", encoding="utf-8", errors="replace") as out_f, \
                os.fdopen(err_fd, "w+", encoding="utf-8", errors="replace") as err_f:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
                env=run_env,
                cwd=cwd,
                start_new_session=True,
            )
            pgid = proc.pid
            with _LIVE_LOCK:
                _LIVE_GROUPS[pgid] = (proc, row_token)
            timed_out = False
            cleanup_ok = True
            survivor_pids = []
            try:
                try:
                    proc.wait(timeout=timeout_s)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    cleanup_ok, survivor_pids = kill_process_tree(
                        proc, pgid, grace_s=grace_s, row_token=row_token
                    )
            finally:
                with _LIVE_LOCK:
                    _LIVE_GROUPS.pop(pgid, None)
            elapsed_s = time.monotonic() - t0
            out_f.seek(0)
            err_f.seek(0)
            stdout = out_f.read()
            stderr = err_f.read()
            return {
                "timed_out": timed_out,
                "cleanup_ok": cleanup_ok,
                "survivor_pids": survivor_pids,
                "returncode": None if timed_out else proc.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "elapsed_s": elapsed_s,
                "pgid": pgid,
                "timeout_s": timeout_s,
                "row_token": row_token,
            }


def classify_unittest(proc_res):
    """Standard unittest classification used by proc_check, rq, merge, obs."""
    if proc_res["timed_out"]:
        if not proc_res.get("cleanup_ok", True):
            return RunOutcome(
                kind="ERROR",
                detail="timeout cleanup failed (surviving pids=%r, pgid=%s)"
                % (proc_res.get("survivor_pids"), proc_res["pgid"]),
                elapsed_s=proc_res["elapsed_s"],
                returncode=None,
                pgid=proc_res["pgid"],
                timeout_s=proc_res["timeout_s"],
                meta={"cleanup_ok": False, "survivor_pids": proc_res.get("survivor_pids", [])},
            )
        return RunOutcome(
            kind="TIMEOUT",
            detail="timeout after %.2fs (bound %.2fs, pgid=%s)"
            % (proc_res["elapsed_s"], proc_res["timeout_s"], proc_res["pgid"]),
            elapsed_s=proc_res["elapsed_s"],
            returncode=None,
            pgid=proc_res["pgid"],
            timeout_s=proc_res["timeout_s"],
            meta={"cleanup_ok": True},
        )
    stderr = proc_res["stderr"]
    lines = stderr.strip().splitlines()
    tail = lines[-1] if lines else ""
    if proc_res["returncode"] == 0 and tail == "OK":
        return RunOutcome(
            kind="PASS",
            detail=stderr,
            elapsed_s=proc_res["elapsed_s"],
            returncode=0,
            pgid=proc_res["pgid"],
            timeout_s=proc_res["timeout_s"],
        )
    if proc_res["returncode"] != 0 and tail.startswith("FAILED (failures=") and "errors" not in tail:
        return RunOutcome(
            kind="FAIL",
            detail=stderr,
            elapsed_s=proc_res["elapsed_s"],
            returncode=proc_res["returncode"],
            pgid=proc_res["pgid"],
            timeout_s=proc_res["timeout_s"],
        )
    return RunOutcome(
        kind="ERROR",
        detail=stderr,
        elapsed_s=proc_res["elapsed_s"],
        returncode=proc_res["returncode"],
        pgid=proc_res["pgid"],
        timeout_s=proc_res["timeout_s"],
    )


def check_clean_dirs(dirs):
    """Verify git status --porcelain is empty for each watched directory. Returns list of dirty entries."""
    dirty = []
    for d in dirs or ():
        dp = os.path.abspath(str(d))
        try:
            p = subprocess.run(
                ["git", "-C", dp, "status", "--porcelain", "--", dp],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            dirty.append("%s: git status failed (%s)" % (dp, exc))
            continue
        if p.returncode != 0:
            dirty.append("%s: git status rc=%d (%s)" % (dp, p.returncode, p.stderr.strip()[-200:]))
        elif p.stdout.strip():
            dirty.append("%s: %s" % (dp, " | ".join(p.stdout.strip().splitlines()[:5])))
    return dirty


def format_timeout_kills(timeout_kills):
    lines = ["# id\tname\tanchor\tbaseline_s\ttimeout_s\telapsed_s\tpgid\tutc"]
    for tk in timeout_kills:
        lines.append(
            "%s\t%s\t%s\t%.3f\t%.3f\t%.3f\t%s\t%s"
            % (
                tk["id"],
                tk["name"].replace("\t", " ").replace("\n", " "),
                tk["anchor"] or "",
                tk["baseline_s"],
                tk["timeout_s"],
                tk["elapsed_s"],
                tk["pgid"],
                tk["utc"],
            )
        )
    return "\n".join(lines) + "\n"


def write_json_private(path, obj):
    _write_private_file(path, json.dumps(obj, indent=1) + "\n")


def run_mutants(
    specs,
    run_baseline_fn,
    run_mutant_fn,
    *,
    jobs=None,
    timeout_floor=DEFAULT_TIMEOUT_FLOOR,
    timeout_mult=DEFAULT_TIMEOUT_MULT,
    timeout_cap=DEFAULT_TIMEOUT_CAP,
    out_dir=None,
    receipt_log=False,
    head=None,
    run_id=None,
    baseline_note="deduplicated unmutated baselines",
    clean_dirs=None,
    log_stream=None,
):
    """Execute deduplicated baselines then parallel mutants in deterministic table order.

    run_baseline_fn(baseline_key, timeout_s) -> RunOutcome
    run_mutant_fn(spec, timeout_s) -> RunOutcome
    """
    os.umask(0o077)
    stream = sys.stdout if log_stream is None else log_stream
    if not specs:
        raise ValueError("mutants list is empty")
    seen = set()
    for sp in specs:
        if not sp.mid or sp.mid in seen:
            raise ValueError("duplicate or empty mutant id: %r" % (sp.mid,))
        seen.add(sp.mid)
    n_jobs = resolve_jobs(jobs)
    t_floor, t_mult, t_cap = resolve_timeouts(timeout_floor, timeout_mult, timeout_cap)
    reject_paths_inside([("--out-dir", out_dir)], clean_dirs)
    rid = run_id or os.environ.get("NH_MUT_RUN_ID") or uuid.uuid4().hex
    head_sha = os.environ.get("NH_MUT_HEAD", "") if head is None else head
    emit_markers = bool(receipt_log or out_dir)
    t_start = time.monotonic()

    unique_keys = []
    seen_keys = set()
    for sp in specs:
        if sp.baseline_key not in seen_keys:
            seen_keys.add(sp.baseline_key)
            unique_keys.append(sp.baseline_key)

    def write_jsonl(rows, complete, bl_total, bl_passed, bl_failed, incomplete_reason=None):
        if not out_dir:
            return
        meta = {
            "_meta": True,
            "head": head_sha,
            "run_id": rid,
            "jobs": n_jobs,
            "baseline": {"total": bl_total, "passed": bl_passed, "failed": bl_failed},
            "baseline_note": baseline_note,
        }
        if complete:
            meta["complete"] = True
            meta["rows"] = len(rows)
        elif incomplete_reason:
            meta["incomplete_reason"] = incomplete_reason
        buf = [json.dumps(meta)]
        for r in rows:
            row_obj = {
                "id": r.mid,
                "name": r.name,
                "status": r.status,
                "anchor": r.anchor,
            }
            if r.timeout_kill:
                row_obj["timeout_kill"] = True
            buf.append(json.dumps(row_obj))
        _write_private_file(os.path.join(out_dir, "mutants.jsonl"), "\n".join(buf) + "\n")

    # Claim the run before any slow baseline work (make_receipts Codex r6 rule).
    if out_dir:
        _ensure_private_dir(out_dir)
        write_jsonl([], complete=False, bl_total=len(unique_keys), bl_passed=0, bl_failed=len(unique_keys))
    if emit_markers:
        print("MUTANTS-RUN-START %s" % rid, file=stream, flush=True)

    # Phase 1: Deduplicated baselines across workers.
    bl_outcomes = {}
    try:
        with ThreadPoolExecutor(max_workers=n_jobs) as ex:
            futs = [(k, ex.submit(run_baseline_fn, k, t_cap)) for k in unique_keys]
            for k, fut in futs:
                bl_outcomes[k] = fut.result()
    except BaseException:
        _terminate_all_live()
        raise

    bl_total = len(unique_keys)
    bl_passed = sum(1 for k in unique_keys if bl_outcomes[k].kind == "PASS")
    bl_failed = bl_total - bl_passed

    if bl_failed > 0:
        print("MUTANTS baseline not clean: %d/%d failed" % (bl_failed, bl_total), file=stream, flush=True)
        for k in unique_keys:
            o = bl_outcomes[k]
            if o.kind != "PASS":
                print("  BASELINE-FAIL %r kind=%s detail=%s" % (k, o.kind, o.detail.strip()[-300:]),
                      file=stream, flush=True)
        return RunSummary(
            run_id=rid,
            jobs=n_jobs,
            baseline_clean=False,
            baseline_total=bl_total,
            baseline_passed=bl_passed,
            baseline_failed=bl_failed,
            baseline_outcomes=bl_outcomes,
            results=[],
            timeout_kills=[],
            elapsed_s=time.monotonic() - t_start,
            complete=False,
        )

    if emit_markers:
        print("MUTANTS-BASELINE total=%d passed=%d failed=0" % (bl_total, bl_passed), file=stream, flush=True)

    # Phase 2: Parallel mutants with per-row adaptive timeout + timeout_cap retry on first timeout.
    def eval_one(sp):
        bl = bl_outcomes[sp.baseline_key]
        if sp.anchor_matches != 1:
            return MutantResult(
                mid=sp.mid,
                name=sp.name,
                status="NOT_RUN",
                anchor=None,
                anchor_matches=sp.anchor_matches,
                control=bl.kind,
                reason="patch matches %d times" % sp.anchor_matches,
                baseline_s=bl.elapsed_s,
            )
        row_timeout = compute_adaptive_timeout(bl.elapsed_s, floor=t_floor, mult=t_mult, cap=t_cap)
        out = run_mutant_fn(sp, row_timeout)
        effective_timeout = row_timeout
        if out.kind == "TIMEOUT":
            if not out.meta.get("cleanup_ok", True):
                return MutantResult(
                    mid=sp.mid,
                    name=sp.name,
                    status="NOT_RUN",
                    anchor=sp.anchor,
                    anchor_matches=sp.anchor_matches,
                    control=bl.kind,
                    reason="timeout cleanup failed: %s" % out.detail,
                    elapsed_s=out.elapsed_s,
                    timeout_s=row_timeout,
                    baseline_s=bl.elapsed_s,
                    pgid=out.pgid,
                    meta=out.meta,
                )
            # Retry once at baseline's full timeout_cap before scoring timeout as KILLED (A1 ruling).
            effective_timeout = t_cap
            out = run_mutant_fn(sp, t_cap)

        if out.kind == "FAIL":
            return MutantResult(
                mid=sp.mid,
                name=sp.name,
                status="KILLED",
                anchor=sp.anchor,
                anchor_matches=sp.anchor_matches,
                control=bl.kind,
                elapsed_s=out.elapsed_s,
                timeout_s=effective_timeout,
                baseline_s=bl.elapsed_s,
                pgid=out.pgid,
                meta=out.meta,
            )
        if out.kind == "TIMEOUT":
            if not out.meta.get("cleanup_ok", True):
                return MutantResult(
                    mid=sp.mid,
                    name=sp.name,
                    status="NOT_RUN",
                    anchor=sp.anchor,
                    anchor_matches=sp.anchor_matches,
                    control=bl.kind,
                    reason="timeout cleanup failed on retry: %s" % out.detail,
                    elapsed_s=out.elapsed_s,
                    timeout_s=effective_timeout,
                    baseline_s=bl.elapsed_s,
                    pgid=out.pgid,
                    meta=out.meta,
                )
            return MutantResult(
                mid=sp.mid,
                name=sp.name,
                status="KILLED",
                anchor=sp.anchor,
                anchor_matches=sp.anchor_matches,
                control=bl.kind,
                reason="timeout_kill: %s" % out.detail,
                elapsed_s=out.elapsed_s,
                timeout_kill=True,
                timeout_s=effective_timeout,
                baseline_s=bl.elapsed_s,
                pgid=out.pgid,
                meta=out.meta,
            )
        if out.kind == "PASS":
            return MutantResult(
                mid=sp.mid,
                name=sp.name,
                status="SURVIVED",
                anchor=sp.anchor,
                anchor_matches=sp.anchor_matches,
                control=bl.kind,
                reason="named test still passes",
                elapsed_s=out.elapsed_s,
                timeout_s=effective_timeout,
                baseline_s=bl.elapsed_s,
                pgid=out.pgid,
                meta=out.meta,
            )
        return MutantResult(
            mid=sp.mid,
            name=sp.name,
            status="NOT_RUN",
            anchor=sp.anchor,
            anchor_matches=sp.anchor_matches,
            control=bl.kind,
            reason="mutated run errored: %s" % out.detail.strip()[-300:],
            elapsed_s=out.elapsed_s,
            timeout_s=effective_timeout,
            baseline_s=bl.elapsed_s,
            pgid=out.pgid,
            meta=out.meta,
        )

    results = [None] * len(specs)
    try:
        with ThreadPoolExecutor(max_workers=n_jobs) as ex:
            futs = [(idx, ex.submit(eval_one, sp)) for idx, sp in enumerate(specs)]
            for idx, fut in futs:
                results[idx] = fut.result()
    except BaseException:
        _terminate_all_live()
        raise

    # Phase 3: Post-run clean-dir check (A4) & deterministic table-order audit.
    dirty_dirs = check_clean_dirs(clean_dirs)
    not_run_ids = [r.mid for r in results if r.status == "NOT_RUN"]
    is_complete = (not not_run_ids) and (not dirty_dirs)
    incomplete_reasons = []
    if not_run_ids:
        incomplete_reasons.append("NOT_RUN=%d (%s)" % (len(not_run_ids), ",".join(not_run_ids[:10])))
    if dirty_dirs:
        incomplete_reasons.append("dirty_dirs=%s" % "; ".join(dirty_dirs))
    incomplete_reason = "; ".join(incomplete_reasons) if incomplete_reasons else None

    utc_now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    timeout_kills = []
    for r in results:
        if r.timeout_kill:
            timeout_kills.append(
                {
                    "id": r.mid,
                    "name": r.name,
                    "anchor": r.anchor,
                    "baseline_s": r.baseline_s,
                    "timeout_s": r.timeout_s,
                    "elapsed_s": r.elapsed_s,
                    "pgid": r.pgid,
                    "utc": utc_now,
                }
            )
        if emit_markers:
            print("MUTANT-RESULT %s %s" % (r.mid, r.status), file=stream, flush=True)

    if dirty_dirs:
        print("MUTANTS dirty working tree after run: %s" % "; ".join(dirty_dirs), file=stream, flush=True)

    if out_dir:
        _write_private_file(os.path.join(out_dir, "TIMEOUT-KILLS.txt"), format_timeout_kills(timeout_kills))
        write_jsonl(results, complete=is_complete, bl_total=bl_total, bl_passed=bl_passed, bl_failed=0,
                    incomplete_reason=incomplete_reason)
    if emit_markers and is_complete:
        print("MUTANTS-RUN-END %s rows=%d" % (rid, len(results)), file=stream, flush=True)

    return RunSummary(
        run_id=rid,
        jobs=n_jobs,
        baseline_clean=True,
        baseline_total=bl_total,
        baseline_passed=bl_passed,
        baseline_failed=0,
        baseline_outcomes=bl_outcomes,
        results=results,
        timeout_kills=timeout_kills,
        elapsed_s=time.monotonic() - t_start,
        complete=is_complete,
        dirty_dirs=dirty_dirs,
    )
