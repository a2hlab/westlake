#!/usr/bin/env python3
"""Check the shipping RenderScript configuration and, with --artifacts, its ELF closure."""

import argparse
from collections import Counter, deque
import fcntl
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
BUILD = Path("build/build_aosp_lib.sh")
CLOSURE = Path("build/verify_symbol_closure.sh")
NEEDED_CLOSURE = Path("build/verify_rs_needed_closure.py")
ASSETS = Path("src/framework/assets/etc")
PROPS = ASSETS / "build.prop"
PUBLIC = ASSETS / "public.libraries.txt"
VERIFIER = Path("deploy/verify_rs_bundle.py")
TARGETS = Path("deploy/rs_artifact_manifest.tsv")
LIVE_MANIFEST = Path("deploy/deploy_manifest.tsv")
TEST = Path(__file__).resolve().relative_to(ROOT)
MODULES = set("""
    librs_jni libRS android.hardware.renderscript@1.0 libutilscallstack
    libRSCacheDir libRS_internal libRSDriver libRSCpuRef libbcinfo libLLVM_android libblas libcompiler_rt
""".split())
ORDINARY_L2_PASS = "[closure] Level 2 PASS: every non-weak UND symbol is exported by the set"
RS_L2_PASS = "[closure] Level 2 PASS: every non-weak UND symbol resolves within its required closure"
MUTATIONS = (
    ("RS1_default_switch_enabled", PROPS,
     "config.disable_renderscript=true", "config.disable_renderscript=false", "config.disable_renderscript"),
    ("RS2_partial_seal_accepted", VERIFIER,
     "if hashes.keys() != LIBRARIES:", "if False:", "RenderScript seal member mismatch"),
    ("RS3_public_libraries_exposes_libRS", PUBLIC,
     "#   libRS.so            RenderScript (deprecated upstream).", "libRS.so", "public libRS.so"),
    ("RS4_build_group_missing_core_rs_module", BUILD,
     "libRS_internal libRSDriver libRSCpuRef", "libRS_internal libRSDriver", "rs missing libRSCpuRef"),
    ("RS5_group_all_omits_rs", BUILD, '    printf \'%s\\n\' "${GROUPS_ALL[@]}"',
     '    printf \'%s\\n\' "${GROUPS_ALL[@]}" | grep -vx rs',
     "all missing android.hardware.renderscript@1.0"),
    ("RS7_live_manifest_includes_rs", LIVE_MANIFEST,
     "# Android-side build.prop (AOSP /system/etc/build.prop)",
     "libRSCacheDir.so\tout/aosp_lib/rs/libRSCacheDir.so\t/system/android/lib64/libRSCacheDir.so\t0644\tsystem_lib_file\taosp_lib_rs\tstop_zygote\n"
     "# Android-side build.prop (AOSP /system/etc/build.prop)", "RenderScript source in the live manifest"),
    ("RS8_partial_generation_on_log_failure", BUILD,
     '            collected_rs+=("collected $name ($size bytes) <- ${sources[$i]}")',
     '            selog "collected $name ($size bytes) <- ${sources[$i]}"', "partial RS generation"),
    ("RS9_seal_published_first", BUILD, 'then names+=(SHA256SUMS); fi',
     'then names=(SHA256SUMS "${names[@]}"); fi', "RS seal published before libraries"),
    ("RS12_wrong_offline_destination", VERIFIER, "def check_targets(contents):\n",
     "def check_targets(contents):\n    return\n", "accepted a wrong RenderScript destination"),
    ("RS15_unlocked_publisher", BUILD, '        flock -n 7 || sefail "another collector is publishing the RS library set"',
     '        :', "concurrent RS publication ignored the lock"),
    ("RS17_interrupted_publication_not_restored", BUILD,
     "trap 'if ! rollback_published; then trap - EXIT; fi; exit 143' TERM",
     "trap 'exit 143' TERM", "RS publication did not restore the old generation after TERM"),
    ("RS18_private_symbol_accepted", VERIFIER,
     'if "@" not in symbol or "@@" in symbol:\n                defined.add(symbol.split("@@", 1)[0])',
     'defined.add(symbol.split("@", 1)[0])', "private rsdHalInit version accepted"),
    ("RS19_needed_edge_break_not_closed", NEEDED_CLOSURE,
     "scope = reachable(item, graph)", "scope = graph",
     "L2 UNRESOLVED: cblas_sgemv  (imported by libRSCpuRef.so)"),
    ("RS6_elf_dt_needed_closure_broken", CLOSURE,
     "            L1_FAIL=1", "            :", "L1 MISSING: libandroid_runtime.so  (DT_NEEDED of libRSCacheDir.so)"),
    ("RS11_unsealed_closure_accepted", CLOSURE,
     r'''    python3 -I "$(dirname "${BASH_SOURCE[0]}")/../deploy/verify_rs_bundle.py" \
        --artifact-dir "$RS_INPUT" --snapshot "$RS_SNAPSHOT"''',
     '    cp "$RS_INPUT/"*.so "$RS_SNAPSHOT/"', "RenderScript SHA-256 mismatch"),
    ("RS16_symlinked_roots_bypass_seal", CLOSURE,
     '"$lexical" = "$RS_LEXICAL/"* || "$resolved" = "$RS_CANONICAL/"*',
     '"$resolved" = "$RS_CANONICAL/"*', "RenderScript seal must be a regular file"),
    ("RS13_cpu_driver_dlsym_unchecked", VERIFIER, '            check_cpu_exports(stream, name)',
     '            pass', "missing RenderScript CPU exports in libRSDriver.so: rsdHalInit"),
    ("RS14_bionic_section_table_unchecked", VERIFIER,
     'dynamic_sections = [section for section in sections if section[1] == 6]',
     'dynamic_sections = [section for section in sections if section[4:6] == (start, length)]',
     "expected one SHT_DYNAMIC section: libcompiler_rt.so"),
    ("RS10_elf_header_only_accepted", VERIFIER, '            check_elf(stream, header, name)',
     '            pass', "invalid AArch64 ELF program headers: libcompiler_rt.so"),
)
REPORT_MUTATION = (
    "RS20_rs_success_reported_for_ordinary_roots", CLOSURE,
    f'    if [ -n "$RS_SNAPSHOT" ]; then\n        echo "{RS_L2_PASS}"',
    f'    if true; then\n        echo "{RS_L2_PASS}"',
    "ordinary closure stdout differs from baseline",
)


class Failure(Exception):
    pass


def run(argv):
    output = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    if output.returncode:
        raise Failure(f"{argv!r} rc={output.returncode}: {output.stderr.strip()}")
    return output.stdout


def check_config(root, bash):
    active = [line.strip() for line in (root / PROPS).read_text().splitlines()
              if not line.lstrip().startswith("#")]
    for key, expected in (("config.disable_renderscript", "true"),):
        values = [value.strip() for line in active for name, sep, value in [line.partition("=")]
                  if sep and name.strip() == key]
        if values != [expected]:
            raise Failure(f"{key}: expected sole value {expected}, got {values}")
    entries = [line.strip().split() for line in (root / PUBLIC).read_text().splitlines()]
    if any(entry and entry[0] in {f"{mod}.so" for mod in MODULES} for entry in entries):
        raise Failure("public libRS.so: must remain outside the shipping list")
    for line in (root / LIVE_MANIFEST).read_text().splitlines():
        if line and not line.startswith("#") and "out/aosp_lib/rs/" in line:
            raise Failure("RenderScript source in the live manifest")
    verifier = runpy.run_path(str(root / VERIFIER))
    with open(root / VERIFIER, "rb") as stream:
        for name in ("rsdHalInit", "rsdHalInit@@RS_PUBLIC", "rsdHalInit@RS_PRIVATE"):
            symbols = "\n".join(
                f"     1: 0000 0 FUNC GLOBAL DEFAULT 1 {symbol}"
                for symbol in ("rsdHalQueryVersion", "rsdHalQueryHal", "rsdHalAbort", name)
            )
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, symbols, "")):
                try:
                    verifier["check_cpu_exports"](stream, "libRSDriver.so")
                except ValueError as error:
                    if name != "rsdHalInit@RS_PRIVATE" or "rsdHalInit" not in str(error):
                        raise
                else:
                    if name == "rsdHalInit@RS_PRIVATE":
                        raise Failure("private rsdHalInit version accepted")
    targets = (root / TARGETS).read_text()
    verifier["check_targets"](targets)
    try:
        verifier["check_targets"](targets.replace("/system/android/lib64/libRS.so", "/system/lib64/libRS.so"))
    except ValueError as error:
        if "invalid or duplicate RenderScript target" not in str(error):
            raise Failure(f"unexpected target refusal: {error}") from error
    else:
        raise Failure("accepted a wrong RenderScript destination")
    try:
        verifier["check_seal"](("a" * 64 + "  libRSCacheDir.so\n").encode())
    except ValueError as error:
        if "RenderScript seal member mismatch" not in str(error):
            raise Failure(f"unexpected seal refusal: {error}") from error
    else:
        raise Failure("RenderScript seal member mismatch: an incomplete seal was accepted")
    for group in ("rs", "all"):
        modules = run([bash, root / BUILD, f"--group={group}", "--list-modules"]).split()
        selected = Counter(modules)
        for module in sorted(MODULES):
            if selected[module] != 1:
                raise Failure(f"{group} missing {module} or lists it more than once")
        if group == "all" and ("libc" not in modules or MODULES.intersection(modules[:modules.index("libc")])):
            raise Failure("all must build bionic before the RS intermediates")


def check_elf(out, bash):
    with tempfile.TemporaryDirectory(prefix="rs-manifest-closure-") as temp:
        staging = Path(temp).resolve()
        snapshot = staging / "aosp_lib/rs"
        snapshot.mkdir(parents=True)
        run([sys.executable, "-IB", ROOT / VERIFIER, "--artifact-dir", out / "aosp_lib/rs", "--snapshot", snapshot])
        for line in (ROOT / LIVE_MANIFEST).read_text().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            _, source, destination, *_ = line.split("\t")
            if not (destination.startswith("/system/android/lib64/") or destination == "/system/android/bin/linker64"):
                continue
            relative = Path(source).relative_to("out")
            artifact = out / relative
            if artifact.is_file():
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(artifact)
        return check_manifest_closure(staging, bash)


def check_manifest_closure(out, bash, manifest=None):
    paths = {}
    if manifest is None:
        manifest = (ROOT / LIVE_MANIFEST).read_text()
    for line in manifest.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        _, source, destination, *_ = line.split("\t")
        if destination.startswith("/system/android/lib64/") and source.startswith(
                ("out/aosp_lib/", "out/oh-kit/", "out/app-bridge/")):
            path = out / Path(source).relative_to("out")
            if path.is_file():
                paths.setdefault(Path(destination).name, set()).add(path)
    pending = deque()
    for module in sorted(MODULES):
        root_file = out / "aosp_lib/rs" / f"{module}.so"
        if not root_file.is_file():
            raise Failure(f"missing RS root: {root_file.name}")
        paths.setdefault(root_file.name, set()).add(root_file)
        pending.append(root_file)
    visited = set()
    while pending:
        path = pending.popleft()
        if path in visited:
            continue
        visited.add(path)
        result = run(["readelf", "-W", "-h", "-d", path])
        for field, expected in (("Class", "ELF64"), ("Machine", "AArch64"), ("Type", "DYN")):
            if not re.search(rf"^\s*{field}:\s*{expected}\b", result, re.MULTILINE):
                raise Failure(f"{path.name}: expected {field} {expected}")
        sonames = re.findall(r"\(SONAME\).*?\[(.*?)\]", result)
        if sonames != [path.name]:
            raise Failure(f"{path.name}: unexpected SONAME {sonames}")
        for dep in re.findall(r"\(NEEDED\).*?\[(.*?)\]", result):
            if dep == "ld-android.so":  # Exported by the deployed linker, as in verify_symbol_closure.sh.
                continue
            matches = paths.get(dep, [])
            if len(matches) != 1:
                raise Failure(f"{path.name}: DT_NEEDED {dep} has {len(matches)} providers")
            print(f"ELF {path.name} -> {dep}")
            pending.extend(matches)
    roots = " ".join(str(out / "aosp_lib/rs" / f"{module}.so") for module in sorted(MODULES))
    print(run(["env", f"OUT={out}", bash, ROOT / CLOSURE, f"--roots={roots}"]), end="")
    return len(visited)


def must_reject(action, message):
    try:
        action()
    except Failure as rejected:
        if message in str(rejected):
            return
        raise
    raise Failure(f"mutation survived: expected {message}")


def check_success_output(bash, artifacts, ordinary_out):
    ordinary = ordinary_out / "aosp_lib/bionic"
    ordinary.mkdir(parents=True)
    for name in ("libdl.so", "linker64"):
        (ordinary / name).symlink_to(artifacts / "aosp_lib/bionic" / name)
    root = ordinary / "libdl.so"
    expected = "\n".join((
        f"[closure] set: 2 files (roots: {root})",
        "[closure] Level 0 PASS: every file is ELF64",
        "[closure] Level 1 PASS: every DT_NEEDED resolves inside the set",
        ORDINARY_L2_PASS,
        "[closure] PASS",
        "",
    ))

    def check_ordinary(script):
        observed = run(["env", f"OUT={ordinary_out}", bash, script, f"--roots={root}"])
        if observed != expected:
            raise Failure(f"ordinary closure stdout differs from baseline\n{observed}")
        return observed

    print(check_ordinary(ROOT / CLOSURE), end="")
    rs_root = artifacts / "aosp_lib/rs/libRS.so"
    args = ["env", f"OUT={artifacts}", bash, ROOT / CLOSURE]
    ordinary_root = artifacts / "aosp_lib/bionic/libdl.so"
    for selected, expected_messages in (
        (str(rs_root), [RS_L2_PASS]),
        (f"{rs_root} {ordinary_root}", [ORDINARY_L2_PASS, RS_L2_PASS]),
    ):
        observed = run([*args, f"--roots={selected}"])
        messages = [line for line in observed.splitlines() if line.startswith("[closure] Level 2 PASS:")]
        if messages != expected_messages:
            raise Failure(f"unexpected closure success diagnostics for {selected}\n{observed}")
        print(observed, end="")

    name, source, old, new, witness = REPORT_MUTATION
    mutant = ordinary_out / source.name
    mutant.write_text((ROOT / source).read_text().replace(old, new, 1))
    must_reject(lambda: check_ordinary(mutant), witness)
    print(f"{name} KILLED")


def check_collector(root, bash):
    code = (root / BUILD).read_text()
    rollback = code[code.index("rollback_published() {"):code.index("\nengine_build() {")]
    start = code.index('    if [ "$group" = rs ]; then\n        # Serialize only the publication')
    end = code.index("\n    # Orphan prune", start)
    script = '''set -e
selog() { echo "fixture log sink failed" >&2; return 1; }
sefail() { echo "$*" >&2; exit 1; }
mv() {
    printf '%s\n' "${@: -1}" >>"$ORDER"
    command mv "$@" || return
    if [ "$INTERRUPT" = 1 ] && [ "${@: -2:1}" = "$COLLECT_STAGE/first.so" ]; then
        kill -TERM "$BASHPID"
    fi
}
''' + rollback + '''
publish() {
    local group=rs COLLECT_DIR=$1 COLLECT_STAGE=$2
    local names=(first.so second.so) sources=(first second seal) published=()
    local -A KEPT=()
''' + code[start:end] + '\n}\npublish "$@"\n'
    with tempfile.TemporaryDirectory(prefix="rs-collection-") as temp:
        output = Path(temp)
        staged = output / "staged"
        staged.mkdir()
        members = ("first.so", "second.so", "SHA256SUMS")
        for name in members:
            (output / name).write_text(f"old {name}\n")
            (staged / name).write_text(f"new {name}\n")
        order = output / "order.txt"
        def run_publisher(interrupt="0"):
            return subprocess.run([bash, "-c", script, "rs-collector", output, staged],
                                  env=dict(os.environ, ORDER=str(order), INTERRUPT=interrupt),
                                  capture_output=True, text=True, timeout=30)

        with (output / ".rs-publish.lock").open("wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            refused = run_publisher()
            if refused.returncode != 1 or "another collector is publishing" not in refused.stderr or order.exists():
                raise Failure("concurrent RS publication ignored the lock")
        result = run_publisher()
        if result.returncode != 1 or "fixture log sink failed" not in result.stderr:
            raise Failure(f"collector fixture did not reach the injected log failure: {result.stderr}")
        if any((output / name).read_text() != f"new {name}\n" for name in members):
            raise Failure("partial RS generation after collector log failure")
        if tuple(Path(path).name for path in order.read_text().splitlines()) != members:
            raise Failure("RS seal published before libraries")
        order.unlink()
        staged.mkdir(exist_ok=True)
        for name in members:
            (staged / name).write_text(f"next {name}\n")
        interrupted = run_publisher(interrupt="1")
        if interrupted.returncode != 143 or not order.is_file():
            raise Failure(f"collector fixture did not reach TERM: {interrupted.stderr}")
        if any((output / name).read_text() != f"new {name}\n" for name in members):
            raise Failure("RS publication did not restore the old generation after TERM")


def run_mutations(bash, artifacts):
    with tempfile.TemporaryDirectory(prefix="rs-cpu-") as temp:
        scratch = Path(temp)
        check_success_output(bash, artifacts, scratch / "ordinary-out")
        for name, relative, old, new, witness in MUTATIONS[:-7]:
            staged = scratch / name
            for item in (BUILD, PROPS, PUBLIC, VERIFIER, TARGETS, LIVE_MANIFEST):
                target = staged / item
                target.parent.mkdir(parents=True, exist_ok=True)
                text = (ROOT / item).read_text()
                target.write_text(text.replace(old, new, 1) if item == relative else text)
            check = check_collector if name.startswith(("RS8_", "RS9_", "RS15_", "RS17_")) else check_config
            must_reject(lambda: check(staged, bash), witness)
            print(f"{name} KILLED")
        name, source, old, new, witness = MUTATIONS[-7]
        staged = scratch / "RS19-out"
        shutil.copytree(artifacts, staged)
        roots = " ".join(str(staged / "aosp_lib/rs" / f"{mod}.so") for mod in sorted(MODULES))
        cmd = ["env", f"OUT={staged}", bash]
        # Adding sealed RS roots must not hide a broken ordinary root.
        ordinary = staged / "ordinary-probe.so"
        original_symbol = b"_ZN7android14AndroidRuntime9getJavaVMEv\x00"
        broken_symbol = b"_ZN7android14AndroidRuntime9badJavaVMEv\x00"
        original_probe = (staged / "aosp_lib/rs/libRSCacheDir.so").read_bytes()
        if original_symbol not in original_probe:
            raise Failure("mixed-root probe is missing its original import")
        ordinary.write_bytes(original_probe.replace(original_symbol, broken_symbol, 1))
        mixed_roots = subprocess.run([*cmd, ROOT / CLOSURE, f"--roots={roots} {ordinary}"],
                                     capture_output=True, text=True)
        mixed_witness = "L2 UNRESOLVED: _ZN7android14AndroidRuntime9badJavaVMEv  (imported by ordinary-probe.so)"
        if mixed_roots.returncode != 1 or mixed_witness not in mixed_roots.stdout:
            raise Failure(f"broken ordinary root masked by sealed RS roots\n{mixed_roots.stdout}\n{mixed_roots.stderr}")
        print(mixed_witness)
        ordinary.unlink()
        rs19 = staged / "aosp_lib/rs/libRSCpuRef.so"
        original = rs19.read_bytes()
        changed = original.replace(b"libblas.so\x00", b"libbase.so\x00", 1)
        if changed == original:
            raise Failure("RS19 fixture did not find libblas.so DT_NEEDED")
        rs19.write_bytes(changed)
        seal = staged / "aosp_lib/rs/SHA256SUMS"
        seal.write_bytes(seal.read_bytes().replace(
            hashlib.sha256(original).hexdigest().encode(), hashlib.sha256(changed).hexdigest().encode(), 1))
        args = [f"--roots={roots}"]
        rejected = subprocess.run([*cmd, ROOT / CLOSURE, *args], capture_output=True, text=True)
        if rejected.returncode != 1 or witness not in rejected.stdout or "Level 1 PASS" not in rejected.stdout:
            raise Failure(f"{name}: expected the missing cblas provider after Level 1\n"
                          f"{rejected.stdout}\n{rejected.stderr}")
        print(witness)
        mutant = scratch / name
        for item in (VERIFIER, TARGETS, CLOSURE, source):
            target = mutant / item
            target.parent.mkdir(parents=True, exist_ok=True)
            contents = (ROOT / item).read_text()
            target.write_text(contents.replace(old, new, 1) if item == source else contents)
        run([*cmd, mutant / CLOSURE, *args])
        print(f"{name} KILLED")

        name, source, old, new, witness = MUTATIONS[-6]
        staged = scratch / "out"
        (staged / "aosp_lib").mkdir(parents=True)
        for group in (artifacts / "aosp_lib").iterdir():
            if not group.is_dir():
                continue
            dest = staged / "aosp_lib" / group.name
            dependency = group / "libandroid_runtime.so"
            if not dependency.is_file():
                dest.symlink_to(group, target_is_directory=True)
                continue
            dest.mkdir(parents=True)
            for lib in group.iterdir():
                # Preserve the exports, so failure can only come from DT_NEEDED.
                basename = "rs6-provider.so" if lib == dependency else lib.name
                (dest / basename).symlink_to(lib)
        for item in ("oh-kit", "app-bridge"):
            if (artifacts / item).is_dir():
                (staged / item).symlink_to(artifacts / item, target_is_directory=True)
        roots = " ".join(str(staged / "aosp_lib/rs" / f"{mod}.so") for mod in sorted(MODULES))
        cmd = ["env", f"OUT={staged}", bash]
        relative_roots = " ".join(os.path.relpath(root) for root in roots.split())
        relative_args = [f"--roots={relative_roots}"]
        # Exercise the legacy L1 gate independently of the sealed RS graph.
        rs = staged / "aosp_lib/rs"
        legacy_group = rs.with_name("rs6-legacy")
        rs.rename(legacy_group)
        legacy_root = legacy_group / "libRSCacheDir.so"
        legacy_args = [f"--roots={legacy_root}"]
        reject = subprocess.run([*cmd, ROOT / source, *legacy_args], capture_output=True, text=True)
        if reject.returncode != 1 or witness not in reject.stdout or "Level 2 PASS" not in reject.stdout:
            raise Failure(f"{name}: wrong production closure result\n{reject.stdout}\n{reject.stderr}")
        mutant = scratch / source
        mutant.parent.mkdir(parents=True)
        for item in (VERIFIER, TARGETS, NEEDED_CLOSURE):
            companion = scratch / item
            companion.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / item, companion)
        mutant.write_text((ROOT / source).read_text().replace(old, new, 1))
        accepted = subprocess.run([*cmd, mutant, *legacy_args], capture_output=True, text=True)
        if accepted.returncode != 0 or witness not in accepted.stdout or "[closure] PASS" not in accepted.stdout:
            raise Failure(f"{name}: mutation did not expose the missing dependency\n{accepted.stdout}\n{accepted.stderr}")
        print(f"{name} KILLED")
        for provider in (staged / "aosp_lib").glob("*/rs6-provider.so"):
            provider.rename(provider.with_name("libandroid_runtime.so"))
        legacy_group.unlink()
        shutil.copytree(artifacts / "aosp_lib/rs", rs)
        seal = rs / "SHA256SUMS"
        contents = seal.read_bytes()
        replacement = b"0" if contents.startswith(b"1") else b"1"
        seal.write_bytes(replacement + contents[1:])
        name, source, old, new, witness = MUTATIONS[-5]
        reject = subprocess.run([*cmd, ROOT / source, *relative_args], capture_output=True, text=True)
        if reject.returncode != 1 or witness not in reject.stderr:
            raise Failure(f"{name}: damaged seal reached the closure gate\n{reject.stdout}\n{reject.stderr}")
        mutant.write_text((ROOT / source).read_text().replace(old, new, 1))
        accepted = subprocess.run([*cmd, mutant, *relative_args], capture_output=True, text=True)
        if accepted.returncode != 0 or "[closure] PASS" not in accepted.stdout:
            raise Failure(f"{name}: mutation did not bypass the bad seal\n{accepted.stdout}\n{accepted.stderr}")
        print(f"{name} KILLED")
        seal.unlink()
        for member in rs.glob("*.so"):
            member.unlink()
            member.symlink_to(artifacts / "aosp_lib/rs" / member.name)
        name, source, old, new, witness = MUTATIONS[-4]
        reject = subprocess.run([*cmd, ROOT / source, *relative_args], capture_output=True, text=True)
        if reject.returncode != 1 or witness not in reject.stderr:
            raise Failure(f"{name}: symlinked RS roots escaped the seal check\n{reject.stdout}\n{reject.stderr}")
        mutant.write_text((ROOT / source).read_text().replace(old, new, 1))
        accepted = subprocess.run([*cmd, mutant, *relative_args], capture_output=True, text=True)
        if accepted.returncode != 0 or "[closure] PASS" not in accepted.stdout:
            raise Failure(f"{name}: mutant did not bypass the seal check\n{accepted.stdout}\n{accepted.stderr}")
        print(f"{name} KILLED")

        for row, member in zip(MUTATIONS[-3:], ("libRSDriver.so", "libcompiler_rt.so", "libcompiler_rt.so")):
            name, source, old, new, witness = row
            directory = scratch / name
            shutil.copytree(artifacts / "aosp_lib/rs", directory)
            modified = directory / member
            original = modified.read_bytes()
            if member == "libRSDriver.so":
                edited = original.replace(b"rsdHalInit\0", b"rsdHalGone\0")
                if edited == original:
                    raise Failure("fixture did not find the AOSP rsdHalInit dynamic symbol")
            elif name.startswith("RS14_"):
                edited = bytearray(original)
                offset, = struct.unpack_from("<Q", edited, 40)
                size, count = struct.unpack_from("<HH", edited, 58)
                kinds = [offset + index * size + 4 for index in range(count)]
                dynamic = next(address for address in kinds if struct.unpack_from("<I", edited, address)[0] == 6)
                struct.pack_into("<I", edited, dynamic, 1)
            else:
                edited = original[:64]
            modified.write_bytes(edited)
            seal = directory / "SHA256SUMS"
            seal.write_bytes(seal.read_bytes().replace(
                hashlib.sha256(original).hexdigest().encode(), hashlib.sha256(edited).hexdigest().encode()
            ))
            argv = [sys.executable, "-IB", ROOT / source, "--artifact-dir", directory]
            must_reject(lambda: run(argv), witness)
            mutant = scratch / source
            mutant.write_text((ROOT / source).read_text().replace(old, new, 1))
            argv[2] = mutant
            run(argv)
            print(f"{name} KILLED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path,
                        default=os.getenv("NH_RS_ARTIFACTS"),
                        help="output tree with RS and deployed Bionic libraries (or NH_RS_ARTIFACTS)")
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if args.selftest_mutations:
        if mutanchors is None:
            raise Failure("mutation anchor helper unavailable")
        registered = (*MUTATIONS, REPORT_MUTATION)
        anchors = [mutanchors.check(name, (ROOT / item).read_text(), old)
                   for name, item, old, _, _ in registered]
        mutanchors.done(len(registered))
        if not all(anchors):
            raise Failure("one or more mutation anchors drifted")
        if args.artifacts is None:
            parser.error("--selftest-mutations requires --artifacts outside anchors-only mode")
    if args.artifacts is None and (ROOT / "out/aosp_lib/rs/SHA256SUMS").is_file():
        args.artifacts = ROOT / "out"
    bash = hostreq.bash4(TEST.name, "production AOSP build group dispatcher")
    check_config(ROOT, bash)
    if args.artifacts is None:
        print("PASS RenderScript configuration and group dispatch")
        return hostreq.skip(TEST.name, "ELF closure requires --artifacts with the built output tree")
    check_collector(ROOT, bash)
    print(f"PASS RenderScript ELF closure: {check_elf(args.artifacts.resolve(), bash)} ELF64 AArch64 libraries")
    artifacts = args.artifacts.resolve()
    missing = artifacts / "aosp_lib/rs/missing/libRS.so"
    must_reject(lambda: run(["env", f"OUT={artifacts}", bash, ROOT / CLOSURE, f"--roots={missing}"]),
                "invalid RS root")
    renamed = (ROOT / LIVE_MANIFEST).read_text().replace(
        "/system/android/lib64/libGLESv1_CM.so\t", "/system/android/lib64/libGLESv1_CM-renamed.so\t")
    must_reject(lambda: check_manifest_closure(artifacts, bash, renamed), "DT_NEEDED libGLESv1_CM.so has 0 providers")
    if args.selftest_mutations:
        run_mutations(bash, args.artifacts.resolve())
    print("host_p27_renderscript_cpu_enable_test: PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Failure as error:
        print(f"FAIL {error}", file=sys.stderr)
        sys.exit(1)
