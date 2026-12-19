"""Config inventory, source validation, and host-only transfer."""

import argparse
import io
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

from publish import (ContractError, JOURNAL, LOCK, MANIFEST, Payload, init_lock,
                     manifest_identity, manifest_rows, matches, path_norm, publish_group, read_group,
                     run, safe_path)

PRODUCER = "build_deploy_config.sh"
TABLE = "build/deploy_config_sources.tsv"


def under(value, prefix):
    normalized = path_norm(value)
    if not normalized.startswith(prefix + "/"):
        raise ContractError(f"expected path under {prefix}: {value!r}")
    return normalized[len(prefix) + 1:]


def load_table(table):
    result = {}
    for lineno, line in enumerate(table.read_text().splitlines(), 1):
        if not line or line.startswith("#") or line == "out\tsrc":
            continue
        columns = line.split("\t")
        if len(columns) != 2 or any(c in line for c in "*?["):
            raise ContractError(f"{table}:{lineno}: expected two literal paths")
        rel, source = under(columns[0], "out/config"), under(columns[1], "src")
        if rel in result:
            raise ContractError(f"{table}:{lineno}: duplicate normalized destination {rel}")
        result[rel] = source
    if not result:
        raise ContractError(f"no config files in {table}")
    return result


def source_path(root, path):
    return safe_path(root, f"src/{path}")


def inventory(group, rows):
    def check(directory):
        for entry in directory.iterdir():
            if directory == group and entry.name in (MANIFEST, LOCK, JOURNAL):
                continue
            mode = entry.lstat().st_mode
            if stat.S_ISDIR(mode):
                check(entry)
            elif not stat.S_ISREG(mode) or entry.relative_to(group).as_posix() not in rows:
                raise ContractError(f"unexpected config entry: {entry}")
    check(group)


def check_table_rows(table, rows):
    owned = {rel for rel, row in rows.items() if row["producer"] == PRODUCER}
    if owned != table.keys():
        raise ContractError(f"config table differs from generation: missing={sorted(table.keys() - owned)} "
                            f"extra={sorted(owned - table.keys())}")


def config_relative(root, value):
    rel = path_norm(value)
    prefix = "out/config/"
    if rel.startswith(prefix):
        return rel[len(prefix):]

    group = root / "out/config"
    original = root / rel
    # realpath handles directory and file symlinks. samefile also recognizes
    # case aliases on volumes that resolve them to the same inode.
    for path in (original, original.resolve()):
        for parent in path.parents:
            if parent == root or root not in parent.parents:
                break
            try:
                if parent.samefile(group):
                    return path.relative_to(parent).as_posix()
            except FileNotFoundError:
                continue
    return None


def ensure_consumer_lock(group):
    try:
        (group / LOCK).lstat()
    except FileNotFoundError:
        init_lock(group)


def selected_config_paths(table, selected):
    names = {path.casefold(): path for path in table}
    for path in selected:
        rel = under(path, "out/config")
        canonical = names.get(rel.casefold())
        if canonical is None:
            raise ContractError(f"selected config path missing from table: {path}", 3)
        yield rel, canonical


def snapshot_config(root, destination, selected):
    group = root / "out/config"
    table = load_table(root / TABLE)
    ensure_consumer_lock(group)
    with read_group(group) as (_, rows):
        check_table_rows(table, rows)
        inventory(group, rows)
        resolved = []
        for rel, canonical in selected_config_paths(table, selected):
            if rel != canonical:
                alias = safe_path(group, rel)
                target = safe_path(group, canonical)
                if not alias.exists() or not os.path.samefile(alias, target):
                    raise ContractError(f"config path does not resolve to its inventory entry: {rel}", 3)
            resolved.append(canonical)
        for rel in sorted(set(resolved)):
            if not matches(source_path(root, table[rel]), rows[rel]):
                raise ContractError(f"STALE: out/config/{rel} differs from src/{table[rel]}", 3)
            target = destination / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with safe_path(group, rel).open("rb") as source, target.open("xb") as copy:
                shutil.copyfileobj(source, copy)
            if not matches(target, rows[rel]):
                raise ContractError(f"snapshot copy differs: {rel}", 3)
        return resolved


def export_config(root):
    group = root / "out/config"
    table = load_table(root / TABLE)
    with read_group(group) as (raw, rows):
        check_table_rows(table, rows)
        inventory(group, rows)
        with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
            header = tarfile.TarInfo(MANIFEST)
            header.size = len(raw)
            archive.addfile(header, io.BytesIO(raw))
            for rel in sorted(table):
                archive.add(group / rel, arcname=rel, recursive=False)


def import_config(root, target, host, remote_root, dry_run):
    table = load_table(root / TABLE)
    if dry_run:
        print(f"WOULD_PULL: {len(table)} config files as a verified generation")
        return
    ensure_consumer_lock(target)
    expected_identity = manifest_identity(target)
    command = shlex.join(["python3", "-B", f"{remote_root}/build/inner/lib/deploy_config.py",
                          "export", remote_root])
    data = subprocess.check_output(["ssh", "-o", "ConnectTimeout=5", host, command])
    payloads = {}
    raw = None
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive:
            if not member.isreg():
                raise ContractError(f"non-file in config snapshot: {member.name}")
            body = archive.extractfile(member).read()
            if member.name == MANIFEST and raw is None:
                raw = body
            elif member.name in table and member.name not in payloads:
                payloads[member.name] = Payload(body, member.mode)
            else:
                raise ContractError(f"unexpected snapshot member: {member.name}")
    if raw is None:
        raise ContractError("remote snapshot lacks manifest")
    rows = manifest_rows(raw)
    check_table_rows(table, rows)
    if payloads.keys() != table.keys():
        raise ContractError("partial config snapshot received")
    for rel, payload in payloads.items():
        if payload.fingerprint() != (rows[rel]["sha256"], rows[rel]["size"]):
            raise ContractError(f"remote config digest differs: {rel}")
    publish_group(target, payloads, PRODUCER, complete=True, origin=root,
                  inventory=inventory, expected_identity=expected_identity)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "export", "pull", "snapshot", "classify"):
        command = commands.add_parser(name)
        command.add_argument("root", type=Path)
    build = commands.choices["build"]
    build.add_argument("mode", choices=("write", "check", "dry", "init"))
    pull = commands.choices["pull"]
    pull.add_argument("target", type=Path)
    pull.add_argument("host")
    pull.add_argument("remote_root")
    pull.add_argument("--dry-run", action="store_true")
    pull.add_argument("--prior-errors", type=int, default=0)
    commands.choices["classify"].add_argument("paths", nargs="*")
    snap = commands.choices["snapshot"]
    snap.add_argument("destination", type=Path)
    snap.add_argument("paths", nargs="+")
    args = parser.parse_args()
    root = args.root.resolve()
    group = root / "out/config"
    if args.command == "export":
        export_config(root)
    elif args.command == "pull":
        import_config(root, args.target.absolute(), args.host, args.remote_root, args.dry_run)
        print("deploy-config generation processed")
        if args.prior_errors:
            raise ContractError(f"{args.prior_errors} errors in other pull categories")
    elif args.command == "classify":
        for path in args.paths:
            rel = config_relative(root, path)
            print(f"out/config/{rel}" if rel is not None else "-")
    elif args.command == "snapshot":
        for rel in snapshot_config(root, args.destination, args.paths):
            print(rel)
    elif args.mode == "init":
        init_lock(group)
    else:
        table = load_table(root / TABLE)
        sources = {rel: source_path(root, src) for rel, src in table.items()}
        publish_group(group, sources, PRODUCER, complete=True, mode=args.mode,
                      origin=root, inventory=inventory)


if __name__ == "__main__":
    try:
        sys.exit(run(main))
    except tarfile.TarError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
