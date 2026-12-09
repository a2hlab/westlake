"""Shell entry points. Publish takes destination and input pairs after --."""

import argparse
import shutil
import sys
import subprocess
from pathlib import Path

from publish import (ContractError, MANIFEST, init_lock, matches, path_norm,
                     publish_group, read_group, run, safe_path, verify_group)


def snapshot(group, destination, paths=None):
    with read_group(group) as (raw, rows):
        paths = sorted(rows) if paths is None else [path_norm(path) for path in paths]
        if any(path not in rows for path in paths):
            raise ContractError("snapshot paths must be present in the generation", 3)
        destination.mkdir()
        try:
            for rel in paths:
                target = destination / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(safe_path(group, rel), target)
                if not matches(target, rows[rel]):
                    raise ContractError(f"snapshot copy differs: {rel}", 3)
            # A snapshot carries a full manifest only when it includes every row.
            if set(paths) == rows.keys():
                (destination / MANIFEST).write_bytes(raw)
        except BaseException:
            shutil.rmtree(destination)
            raise


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "verify", "snapshot", "publish"):
        command = commands.add_parser(name)
        command.add_argument("group", type=Path)
    commands.choices["snapshot"].add_argument("destination", type=Path)
    pub = commands.choices["publish"]
    pub.add_argument("--producer", required=True)
    pub.add_argument("--complete", action="store_true")
    pub.add_argument("--validator", type=Path)
    modes = pub.add_mutually_exclusive_group()
    modes.add_argument("--check", dest="mode", action="store_const", const="check")
    modes.add_argument("--dry-run", dest="mode", action="store_const", const="dry")
    pub.set_defaults(mode="write")
    argv = sys.argv[1:]
    inputs = []
    if argv and argv[0] == "publish" and "--" in argv:
        index = argv.index("--")
        argv, inputs = argv[:index], argv[index + 1:]
    args = parser.parse_args(argv)
    group = args.group.absolute()
    if args.command == "init":
        init_lock(group)
    elif args.command == "verify":
        verify_group(group)
    elif args.command == "snapshot":
        snapshot(group, args.destination)
    else:
        sources = {}
        if len(inputs) % 2:
            raise ContractError("expected DEST INPUT pairs")
        for rel, source in zip(inputs[::2], inputs[1::2]):
            if rel in sources:
                raise ContractError(f"duplicate destination: {rel}")
            sources[rel] = Path(source)

        def validate(path):
            if args.validator:
                try:
                    subprocess.run([str(args.validator.absolute()), str(path.absolute())], check=True)
                except subprocess.CalledProcessError as exc:
                    raise ContractError(f"validator failed (rc={exc.returncode}): {path}") from exc

        publish_group(group, sources, args.producer, complete=args.complete,
                      mode=args.mode, validate=validate if args.validator else None)


if __name__ == "__main__":
    sys.exit(run(main))
