#!/usr/bin/env python3
"""Standalone public host unit & mutation test runner for Westlake v2.

Usage:
    PATH=/usr/bin:/bin python3 tool/tests/run_public_host_tests.py
    PATH=/usr/bin:/bin python3 tool/tests/run_public_host_tests.py --match anw
    PATH=/usr/bin:/bin python3 tool/tests/run_public_host_tests.py --list
"""
import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
SKIP_RC = 77


def discover_tests(pattern: str | None) -> list[Path]:
    tests = sorted(
        p for p in TESTS_DIR.iterdir()
        if p.is_file() and (
            (p.name.startswith("host_") and p.name.endswith("_test.py"))
            or (p.name.startswith("host_") and p.name.endswith("_test.sh"))
        )
    )
    if pattern:
        rx = re.compile(pattern)
        tests = [p for p in tests if rx.search(p.name)]
    return tests


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Westlake v2 standalone host tests.")
    ap.add_argument("--match", default=None, help="Regex filter on test filenames")
    ap.add_argument("--list", action="store_true", help="List discovered tests and exit")
    ap.add_argument("--timeout", type=int, default=180, help="Per-test timeout in seconds")
    ap.add_argument("--fail-fast", action="store_true", help="Stop on first failure")
    args = ap.parse_args()

    tests = discover_tests(args.match)
    if args.list:
        for t in tests:
            print(t.relative_to(REPO_ROOT).as_posix())
        print(f"Total: {len(tests)} tests")
        return 0

    passed = 0
    skipped = 0
    failed = []
    t0_all = time.monotonic()

    env = os.environ.copy()
    env.setdefault("NH_SUITE_TIMEOUT", str(args.timeout))

    for t in tests:
        rel = t.relative_to(REPO_ROOT).as_posix()
        cmd = [sys.executable, str(t)] if t.suffix == ".py" else ["bash", str(t)]
        t0 = time.monotonic()
        try:
            res = subprocess.run(
                cmd,
                cwd=REPO_ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=args.timeout,
            )
            dt = time.monotonic() - t0
            if res.returncode == 0:
                passed += 1
                print(f"PASS  {rel} ({dt:.1f}s)")
            elif res.returncode == SKIP_RC:
                skipped += 1
                reason = ""
                for line in reversed(res.stdout.splitlines()):
                    if line.startswith("SKIP "):
                        reason = f" — {line}"
                        break
                print(f"SKIP  {rel} ({dt:.1f}s){reason}")
            else:
                failed.append((rel, res.returncode, res.stdout[-1500:]))
                print(f"FAIL  {rel} (rc={res.returncode}, {dt:.1f}s)")
                if args.fail_fast:
                    break
        except subprocess.TimeoutExpired:
            failed.append((rel, 124, f"TIMEOUT after {args.timeout}s"))
            print(f"FAIL  {rel} (TIMEOUT {args.timeout}s)")
            if args.fail_fast:
                break

    elapsed = time.monotonic() - t0_all
    print(f"\nSummary: {passed} PASS, {skipped} SKIP, {len(failed)} FAIL ({elapsed:.1f}s)")
    if failed:
        print("\n=== Failures ===")
        for rel, rc, out in failed:
            print(f"\n--- {rel} (rc={rc}) ---\n{out}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
