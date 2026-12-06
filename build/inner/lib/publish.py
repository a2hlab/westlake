"""Shared generation transactions for host artifacts on macOS and Linux."""

import contextlib
try:
    import fcntl
except ImportError:
    fcntl = None
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MANIFEST = ".generation.json"
LOCK = ".publish.lock"
JOURNAL = ".publish.journal"


class ContractError(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


class Interrupted(BaseException):
    def __init__(self, signum):
        self.code = 128 + signum


def interrupt(signum, _frame):
    raise Interrupted(signum)


def path_norm(value):
    if not isinstance(value, str):
        raise ContractError(f"expected string path: {value!r}")
    parts = value.split("/")
    if value.startswith("/") or "\\" in value or any(ord(c) < 32 for c in value):
        raise ContractError(f"invalid relative path: {value!r}")
    if ".." in parts:
        raise ContractError(f"parent traversal: {value!r}")
    parts = [part for part in parts if part not in ("", ".")]
    if not parts or parts[0].casefold() in (MANIFEST, LOCK, JOURNAL):
        raise ContractError(f"invalid artifact path: {value!r}")
    return "/".join(parts)


def safe_path(root, rel):
    """Reject symlinks and non-directory ancestors, including dangling links."""
    path = root
    parts = rel.split("/")
    for index, part in enumerate(parts):
        path = path / part
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        expected = stat.S_ISREG if index == len(parts) - 1 else stat.S_ISDIR
        if not expected(mode):
            raise ContractError(f"unexpected file type: {path}")
    return path


def digest(value):
    return hashlib.sha256(value).hexdigest()


def fingerprint(path):
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
            size += len(block)
    return sha.hexdigest(), size


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


@dataclass(frozen=True)
class Payload:
    content: bytes
    mode: int

    def fingerprint(self):
        return digest(self.content), len(self.content)

    def copy(self, target):
        target.write_bytes(self.content)
        target.chmod(self.mode & 0o777)


def official_manifest(group):
    path = safe_path(group, MANIFEST)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return b""
    if not raw:
        raise ContractError("empty official manifest")
    return raw


def check_aliases(paths):
    names = {}
    paths = set(paths)
    for rel in sorted(paths):
        parts = rel.split("/")
        for count in range(1, len(parts) + 1):
            spelling = "/".join(parts[:count])
            if count < len(parts) and spelling in paths:
                raise ContractError(f"artifact is also a directory: {spelling}")
            key = unicodedata.normalize("NFC", spelling).casefold()
            prior = names.setdefault(key, spelling)
            if prior != spelling:
                raise ContractError(f"ambiguous path spelling: {prior} and {spelling}")


def manifest_rows(raw):
    value = json.loads(raw)
    if not isinstance(value, dict) or not all(
        isinstance(value.get(key), str) and value[key] for key in ("gen_id", "producer")
    ):
        raise ContractError("invalid manifest identity")
    if not isinstance(value["rows"], list):
        raise ContractError("invalid manifest rows")
    rows = {}
    for row in value["rows"]:
        rel = row["path"]
        if (path_norm(rel) != rel or rel in rows or
                not isinstance(row["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", row["sha256"]) or
                type(row["size"]) is not int or row["size"] < 0 or
                not isinstance(row["producer"], str) or not row["producer"]):
            raise ContractError(f"invalid manifest row: {row!r}")
        rows[rel] = row
    check_aliases(rows)
    return rows


def matches(path, row):
    return fingerprint(path) == (row["sha256"], row["size"])


def verify_rows(root, rows):
    for rel, row in rows.items():
        if not matches(safe_path(root, rel), row):
            raise ContractError(f"digest or size differs: {rel}")


def require_lock_platform():
    if sys.platform not in ("darwin", "linux") or fcntl is None:
        raise ContractError("publish locking requires Python on macOS or Linux (Windows: use WSL)", 3)


def init_lock(group):
    require_lock_platform()
    if group.resolve() != group.absolute() or not group.is_dir():
        raise ContractError(f"group must be an existing real directory: {group}")
    fd = os.open(group / LOCK, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ContractError("publish lock is not a regular file")
    finally:
        os.close(fd)


@contextlib.contextmanager
def locked(group, write=False, *, nonblocking=False):
    require_lock_platform()
    if group.resolve() != group.absolute() or not group.is_dir():
        raise ContractError(f"group must be an existing real directory: {group}", 3)
    try:
        fd = os.open(group / LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ContractError(f"cannot open stable lock {group / LOCK}; initialize it explicitly: {exc}", 3)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ContractError("publish lock is not a regular file", 3)
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX | fcntl.LOCK_NB if write else
                            fcntl.LOCK_SH | (fcntl.LOCK_NB if nonblocking else 0)))
        except BlockingIOError:
            raise ContractError(f"publisher is busy: {group}", 75)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def read_group(group):
    with locked(group):
        try:
            if safe_path(group, JOURNAL).exists():
                raise ContractError("pending journal")
            raw = safe_path(group, MANIFEST).read_bytes()
            rows = manifest_rows(raw)
            verify_rows(group, rows)
        except (ContractError, OSError, ValueError, TypeError, KeyError) as exc:
            raise ContractError(f"cannot read generation: {exc}", 3) from exc
        yield raw, rows


def verify_group(group):
    with read_group(group):
        pass


def write_synced(path, data):
    with path.open("xb") as target:
        target.write(data)
        target.flush()
        os.fsync(target.fileno())


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def stage_parent(group):
    # Groups may be nested under out/. Keep the staging tree under that out/.
    out = next((parent for parent in group.parents if parent.name == "out"), group.parent)
    base = out / ".stage" / group.relative_to(out)
    if base.resolve() != base:
        raise ContractError(f"symlink in staging path: {base}")
    return base


def finish(group, stage):
    (group / JOURNAL).unlink()
    fsync_dir(group)
    shutil.rmtree(stage)


def verify_backup(stage, rel, row):
    if not matches(safe_path(stage, f"backup/{rel}"), row):
        raise ContractError(f"backup differs: {rel}")


def recover(group):
    """Validate all evidence before touching files. Keep backups through rollback."""
    try:
        journal = json.loads(safe_path(group, JOURNAL).read_bytes())
        token = journal["stage"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", token):
            raise ContractError("invalid journal staging directory")
        stage = stage_parent(group) / token
        if stage.resolve() != stage:
            raise ContractError("symlink in journal staging path")
        old = safe_path(stage, "old.json").read_bytes()
        new = safe_path(stage, "new.json").read_bytes()
        if digest(old) != journal["old"] or digest(new) != journal["new"]:
            raise ContractError("journal manifest identity differs")
        before, after = manifest_rows(old) if old else {}, manifest_rows(new)
        changed = changed_rows(before, after)
        if changed != journal["changed"]:
            raise ContractError("journal paths differ from manifests")
        for rel in changed:
            if rel in before:
                verify_backup(stage, rel, before[rel])
        current = digest(official_manifest(group))
        if current == journal["new"]:
            verify_rows(group, after)
            for rel in before.keys() - after.keys():
                if safe_path(group, rel).exists():
                    raise ContractError(f"committed removal still exists: {rel}")
        elif current == journal["old"]:
            allowed_dirs = {parent.as_posix() for rel in changed if rel in after
                            for parent in Path(rel).parents if parent != Path(".")}
            new_dirs = journal["new_dirs"]
            if not isinstance(new_dirs, list) or not set(new_dirs) <= allowed_dirs:
                raise ContractError("invalid new directories in journal")
            for rel in changed:
                target = safe_path(group, rel)
                if rel in before and rel in after and not target.exists():
                    raise ContractError(f"replaced file missing: {rel}")
                if target.exists() and not any(
                    row is not None and matches(target, row)
                    for row in (before.get(rel), after.get(rel))
                ):
                    raise ContractError(f"file matches neither generation: {rel}")
            verify_rows(group, {rel: row for rel, row in before.items() if rel not in changed})
            for rel in changed:
                target = safe_path(group, rel)
                if rel in before:
                    if target.exists() and matches(target, before[rel]):
                        continue
                    scratch = stage / "restore"
                    scratch.unlink(missing_ok=True)
                    os.link(stage / "backup" / rel, scratch)
                    os.replace(scratch, target)
                elif target.exists():
                    target.unlink()
            for rel in sorted(new_dirs, key=lambda value: value.count("/"), reverse=True):
                path = group / rel
                if path.exists():
                    path.rmdir()
            verify_rows(group, before)
        else:
            raise ContractError("official manifest matches neither journal identity")
        finish(group, stage)
    except (ContractError, OSError, ValueError, TypeError, KeyError) as exc:
        raise ContractError(f"UNKNOWN: recovery failed: {exc}", 4) from exc


def generation_id(root):
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{sha}-{utc}"


def plan(group, before, inputs, producer, complete):
    after = before.copy()
    if complete:
        after = {rel: row for rel, row in before.items() if row["producer"] != producer}
    for rel, (sha, size) in inputs.items():
        prior = before.get(rel)
        target = safe_path(group, rel)
        if prior and prior["producer"] != producer:
            raise ContractError(f"another producer owns {rel}")
        if prior is None and target.exists():
            raise ContractError(f"unmanaged file at {rel}")
        after[rel] = {"path": rel, "producer": producer, "sha256": sha, "size": size}
    check_aliases(before.keys() | after.keys())
    return after


def stage_inputs(group, gen_id, sources, inputs, validate):
    base = stage_parent(group)
    base.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f"{gen_id}-", dir=base))
    try:
        if stage.stat().st_dev != group.stat().st_dev:
            raise ContractError("staging and official paths must share a filesystem")
        for rel, source in sources.items():
            staged = stage / "files" / rel
            staged.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(source, Payload):
                source.copy(staged)
            else:
                shutil.copy2(source, staged)
            if validate:
                validate(staged)
            if fingerprint(staged) != inputs[rel]:
                raise ContractError(f"staged contents differ: {rel}")
        return stage
    except (Exception, Interrupted):
        shutil.rmtree(stage)
        raise


def apply(group, before, after, old, new, stage, changed):
    try:
        for rel in changed:
            if rel in after and not matches(safe_path(stage, f"files/{rel}"), after[rel]):
                raise ContractError(f"staged contents differ: {rel}")
        for rel in changed:
            if rel in before:
                backup = stage / "backup" / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.link(group / rel, backup)
        write_synced(stage / "old.json", old)
        write_synced(stage / "new.json", new)
        write_synced(stage / "commit.json", new)
        new_dirs = {parent.relative_to(group).as_posix()
                    for rel in changed if rel in after
                    for parent in (group / rel).parents
                    if group in parent.parents and not parent.exists()}
        journal = {"stage": stage.name, "old": digest(old), "new": digest(new),
                   "changed": changed, "new_dirs": sorted(new_dirs)}
        write_synced(stage / "journal", encode(journal))
        os.replace(stage / "journal", group / JOURNAL)
        fsync_dir(group)
        for rel in changed:
            target = group / rel
            if rel in after:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / "files" / rel, target)
            else:
                target.unlink()
        verify_rows(group, after)
        for rel in before.keys() - after.keys():
            if safe_path(group, rel).exists():
                raise ContractError(f"removal did not complete: {rel}")
        os.replace(stage / "commit.json", group / MANIFEST)
        fsync_dir(group)
        finish(group, stage)
    except (Exception, Interrupted):
        if (group / JOURNAL).exists():
            # Retain the journal if a further interruption prevents recovery.
            recover(group)
        elif stage.exists():
            shutil.rmtree(stage)
        raise


def manifest_identity(group):
    with locked(group):
        return digest(official_manifest(group))


def publish_group(group, sources, producer, *, complete=False, mode="write", validate=None,
                  origin=None, inventory=None, expected_identity=None):
    """Publish explicit paths, or replace all rows owned by producer with complete=True."""
    if not isinstance(producer, str) or not producer.strip():
        raise ContractError("producer must be a nonempty name")
    normalized = {}
    for path, source in sources.items():
        rel = path_norm(path)
        if rel in normalized:
            raise ContractError(f"duplicate normalized destination: {rel}")
        normalized[rel] = source
    check_aliases(normalized)
    inputs = {rel: input_fingerprint(source) for rel, source in normalized.items()}
    if mode != "write":
        with locked(group):
            _, before, after = publication_plan(
                group, inputs, producer, complete, mode, inventory, expected_identity)
            changed = changed_rows(before, after)
            if not changed:
                print("NO_CHANGE")
            elif mode == "check":
                raise ContractError("STALE: " + ", ".join(changed))
            else:
                print("WOULD_CHANGE: " + ", ".join(changed))
        return

    # The initial shared probe only decides whether scratch is needed.
    # All ownership, inventory, recovery, and generation decisions are made
    # again under the nonblocking exclusive lock.
    with locked(group, nonblocking=True):
        pending = safe_path(group, JOURNAL).exists()
        if not pending:
            _, before, after = publication_plan(
                group, inputs, producer, complete, mode, inventory, expected_identity)
        needs_stage = pending or before != after

    gen_id = None
    stage = None
    try:
        if needs_stage:
            gen_id = generation_id(origin or group)
            stage = stage_inputs(group, gen_id, normalized, inputs, validate)
        elif validate:
            for rel, source in normalized.items():
                validate(source)
                if input_fingerprint(source) != inputs[rel]:
                    raise ContractError(f"validated input changed: {rel}")

        with locked(group, write=True):
            old, before, after = publication_plan(
                group, inputs, producer, complete, mode, inventory, expected_identity)
            changed = changed_rows(before, after)
            if not changed:
                print("NO_CHANGE")
                return
            if stage is None:
                raise ContractError("generation advanced during validation; retry publication", 75)
            new = encode({"gen_id": gen_id, "producer": producer,
                          "rows": [after[rel] for rel in sorted(after)]})
            # apply owns this staging directory once it may create a journal.
            transaction_stage, stage = stage, None
            apply(group, before, after, old, new, transaction_stage, changed)
    finally:
        if stage is not None:
            shutil.rmtree(stage)


def input_fingerprint(source):
    return source.fingerprint() if isinstance(source, Payload) else fingerprint(source)


def changed_rows(before, after):
    return sorted(rel for rel in before.keys() | after.keys() if before.get(rel) != after.get(rel))


def publication_plan(group, inputs, producer, complete, mode, inventory, expected_identity):
    if safe_path(group, JOURNAL).exists():
        if mode != "write":
            raise ContractError("pending journal", 3)
        recover(group)
    old = official_manifest(group)
    if expected_identity is not None and digest(old) != expected_identity:
        raise ContractError("local generation advanced during transfer; retry this pull", 75)
    before = manifest_rows(old) if old else {}
    verify_rows(group, before)
    if inventory:
        inventory(group, before)
    return old, before, plan(group, before, inputs, producer, complete)


def run(main):
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        return main() or 0
    except Interrupted as exc:
        return exc.code
    except ContractError as exc:
        print(exc, file=sys.stderr)
        return exc.code
    except subprocess.CalledProcessError as exc:
        print(exc, file=sys.stderr)
        return exc.returncode if exc.returncode > 0 else 128 - exc.returncode
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1
