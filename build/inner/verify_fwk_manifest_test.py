#!/usr/bin/env python3
"""Small host regression for the strict AOSP framework manifest verifier."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve()
VERIFIER = HERE.parent / "verify_fwk_manifest.py"


def run(verifier, manifest, root):
    paths = []
    for line in manifest.read_text().splitlines():
        fields = line.split()
        if len(fields) >= 2:
            paths.append(fields[1])
    expected = [arg for path in paths for arg in ("--expected-path", path)]
    return subprocess.run(
        [sys.executable, str(verifier), "--manifest", str(manifest),
         "--expected-count", "15", "--root", str(root)] + expected,
        capture_output=True, text=True,
    )


def main():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        root = base / "root"
        root.mkdir()
        rows = []
        for number in range(15):
            relative = f"frameworks/base/file-{number}.java"
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(f"target-{number}".encode())
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            rows.append(f"{digest} {relative} -\n")
        manifest = base / "manifest"
        manifest.write_text("".join(rows))
        assert run(VERIFIER, manifest, root).returncode == 0
        manifest.write_text("".join(rows[:-1]))
        assert run(VERIFIER, manifest, root).returncode != 0
        manifest.write_bytes(("".join(rows[:-1]) + rows[-1][:24]).encode())
        assert run(VERIFIER, manifest, root).returncode != 0
        manifest.write_text(rows[0] + rows[0] + "".join(rows[2:]))
        assert run(VERIFIER, manifest, root).returncode != 0
        manifest.write_text("".join(rows))
        (root / "frameworks/base/file-7.java").write_bytes(b"wrong")
        assert run(VERIFIER, manifest, root).returncode != 0
    if "--selftest-mutations" in sys.argv:
        source = (HERE.parent / "verify_fwk_manifest.py").read_text()
        mutants = {
            "skip-one": source.replace("for expected, relative, _ in rows:",
                                         "for expected, relative, _ in rows[:-1]:", 1),
            "swallow-error": source.replace(
                "except (OSError, ValueError) as exc:\n        print(f\"fwk manifest verification failed: {exc}\", file=sys.stderr)\n        return 1",
                "except (OSError, ValueError):\n        return 0", 1),
        }
        for name, mutant in mutants.items():
            with tempfile.TemporaryDirectory() as directory:
                mutant_path = Path(directory) / "verify.py"
                mutant_path.write_text(mutant)
                root = Path(directory) / "root"
                root.mkdir()
                rows = []
                for number in range(15):
                    relative = f"frameworks/base/file-{number}.java"
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(f"target-{number}".encode())
                    rows.append(f"{hashlib.sha256(target.read_bytes()).hexdigest()} {relative} -\n")
                manifest = Path(directory) / "manifest"
                manifest.write_text("".join(rows[:-1]) if name == "swallow-error" else "".join(rows))
                probe = run(mutant_path, manifest, root)
                expected = 0 if name == "skip-one" else 1
                if probe.returncode == expected:
                    print(f"MUTATION SURVIVED {name}", file=sys.stderr)
                    return 1
                print(f"MUTATION KILLED {name}")
    print("verify_fwk_manifest: PASS")


if __name__ == "__main__":
    main()
