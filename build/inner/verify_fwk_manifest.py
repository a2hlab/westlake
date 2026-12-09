#!/usr/bin/env python3
"""Strict, single-read verifier for the AOSP framework target manifest."""

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path
from pathlib import PurePosixPath

SHA256 = re.compile(r"^[0-9a-f]{64}$")


def read_rows(manifest: Path, expected: int):
    fd = os.open(manifest, os.O_RDONLY)
    try:
        size = os.fstat(fd).st_size
        chunks = []
        remaining = size
        while remaining:
            chunk = os.read(fd, remaining)
            if not chunk:
                raise ValueError("manifest ended before its recorded size")
            chunks.append(chunk)
            remaining -= len(chunk)
        if len(b"".join(chunks)) != size or os.fstat(fd).st_size != size:
            raise ValueError("manifest size changed during read")
        raw = b"".join(chunks)
    finally:
        os.close(fd)
    rows = raw.splitlines(keepends=True)
    if len(rows) != expected or not rows or any(not row.endswith(b"\n") for row in rows):
        raise ValueError(f"manifest row count or termination is invalid ({len(rows)}/{expected})")
    parsed = []
    seen = set()
    for number, row in enumerate(rows, 1):
        try:
            fields = row[:-1].decode("ascii").split()
        except UnicodeDecodeError as exc:
            raise ValueError(f"manifest row {number} is not ASCII") from exc
        if len(fields) != 3 or not SHA256.fullmatch(fields[0]):
            raise ValueError(f"manifest row {number} has invalid fields")
        digest, path, pristine = fields
        if pristine != "-" and not SHA256.fullmatch(pristine):
            raise ValueError(f"manifest row {number} has invalid pristine hash")
        candidate = PurePosixPath(path)
        if (candidate.is_absolute() or path != str(candidate) or "" in candidate.parts or
                "." in candidate.parts or ".." in candidate.parts or path in seen):
            raise ValueError(f"manifest row {number} has an unsafe or duplicate path")
        seen.add(path)
        parsed.append((digest, path, pristine))
    return parsed


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--expected-count", required=True, type=int)
    parser.add_argument("--root", default=".")
    parser.add_argument("--activity-thread")
    parser.add_argument("--expected-path", action="append", default=[])
    parser.add_argument("--check-paths", action="store_true")
    args = parser.parse_args()
    try:
        rows = read_rows(Path(args.manifest), args.expected_count)
        actual_paths = {path for _, path, _ in rows}
        expected_paths = set(args.expected_path)
        if expected_paths and actual_paths != expected_paths:
            raise ValueError("manifest paths do not match the expected target set")
        if args.check_paths:
            return 0
        if not expected_paths:
            raise ValueError("expected target set is required")
        root = Path(args.root)
        verified = 0
        for expected, relative, _ in rows:
            target = Path(args.activity_thread) if args.activity_thread and relative == "frameworks/base/core/java/android/app/ActivityThread.java" else root / relative
            if target.is_symlink() or not target.is_file() or digest(target) != expected:
                raise ValueError(f"target digest mismatch: {relative}")
            verified += 1
        if verified != args.expected_count:
            raise ValueError(f"incomplete target verification ({verified}/{args.expected_count})")
    except (OSError, ValueError) as exc:
        print(f"fwk manifest verification failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
