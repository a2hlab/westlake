#!/usr/bin/env python3
"""Exercise the production AOSP library entry point with a local Soong fixture.

Run with Bash >= 4 and Python 3. Use --mutants to verify each failure assertion.
The fixture supplies preflight, m and tool outputs without a native build.
"""
import argparse
import hashlib
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


SCRIPT = Path(__file__).resolve().parents[2] / "build/build_aosp_lib.sh"
SHARED = "android_arm64_armv8-a_shared"
ART = f"out/soong/.intermediates/art/libart/{SHARED}/libart.so"
ART_CFI = f"out/soong/.intermediates/art/libart/{SHARED}_cfi/libart.so"
CFI = f"out/soong/.intermediates/external/libfixture/{SHARED}_cfi/libfixture-1.so"
CRYPTO = f"out/soong/.intermediates/cronet/stable_cronet_libcrypto/{SHARED}/libcrypto_httpengine.so"
HTTP = (
    "out/soong/.intermediates/cronet/stable_cronet_components_cronet_android_cronet/"
    f"{SHARED}/libhttpengine.so"
)
OLD_INDEX = CFI + "\n"
OLD_STAMP = "previous stamp\n"

TOOL = r'''
tool=${0##*/}
hit() { echo "FAULT-HIT $FAULT" >&2; }
dynamic_table() {
    local count=3
    [[ -z "$1" ]] || count=4
    printf 'Dynamic section at offset 0x2e48 contains %s entries:\n' "$count"
    printf '  Tag        Type                         Name/Value\n'
    printf ' 0x0000000000000005 (STRTAB)              0x1200\n'
    printf ' 0x000000000000000a (STRSZ)               32 (bytes)\n'
    [[ -z "$1" ]] || printf '%s\n' "$1"
    printf ' 0x0000000000000000 (NULL)                0x0\n'
}
case "$tool:$FAULT" in
    grep:graph-fail)
        if [[ "$1" == "-xE" ]]; then
            hit
            printf '%s\n' "$FIXTURE_ART"
            exit 2
        fi ;;
    grep:lookup-fail)
        if [[ "$1" == "-m" ]]; then
            hit
            printf '%s\n' "$FIXTURE_ART"
            exit 2
        fi ;;
    sort:sort-fail)
        if [[ "$1" == "-u" ]]; then
            hit
            cat
            exit 7
        fi ;;
    mv:publish-fail)
        if [[ "$*" == *".adapter_arm64_shared_index" ]]; then
            hit
            exit 8
        fi ;;
    find:find-fail)
        if [[ "$1" == */aosp_patches ]]; then
            hit
            "$REAL_FIND" "$@"
            exit 9
        fi ;;
    cat:cat-fail)
        hit
        printf 'partial input\n'
        exit 10 ;;
    nm:nm-fail)
        hit
        printf '0001 T ordinary_symbol\n'
        exit 11 ;;
    nm:nm-empty) hit; exit 0 ;;
    nm:nm-leak)
        hit
        printf '0001 T kUseBakerReadBarrier\n'
        exit 0 ;;
    readelf:elf-fail)
        hit
        printf 'Dynamic section\n'
        exit 12 ;;
    readelf:musl)
        hit
        printf '0x0000000000000001 (NEEDED) Shared library: [libc.MUSL.so]\n'
        exit 0 ;;
    readelf:needed-fail)
        if [[ "$1" == "-dW" && "$2" == */libhttpengine.so ]]; then
            hit
            dynamic_table '0x0000000000000001 (NEEDED) Shared library: [libc.so]'
            exit 13
        fi ;;
    readelf:no-table|readelf:blank-table|readelf:malformed-needed|readelf:truncated-table)
        if [[ "$1" == "-dW" && "$2" == */libhttpengine.so ]]; then
            hit
            case "$FAULT" in
                no-table) printf 'There is no dynamic section in this file.\n' ;;
                blank-table) ;;
                malformed-needed) dynamic_table '0x0000000000000001 (NEEDED) 0x61' ;;
                truncated-table)
                    printf 'Dynamic section at offset 0x2e48 contains 3 entries:\n'
                    printf ' 0x0000000000000005 (STRTAB) 0x1200\n' ;;
            esac
            exit 0
        fi ;;
    readelf:unexpected)
        if [[ "$1" == "-dW" ]]; then
            hit
            dynamic_table '0x0000000000000001 (NEEDED) Shared library: [libfixture.so]'
            exit 0
        fi ;;
    readelf:needed-space)
        if [[ "$1" == "-dW" ]]; then
            hit
            dynamic_table '0x0000000000000001 (NEEDED) Shared library: [libc.so libm.so]'
            exit 0
        fi ;;
    file:not-elf)
        hit
        printf 'ASCII text\n'
        exit 0 ;;
    file:relocatable)
        hit
        printf 'ELF 64-bit LSB relocatable, ARM aarch64\n'
        exit 0 ;;
    awk:parser-fail)
        if [[ "$1" == *"rows != expected"* ]]; then
            hit
            cat >/dev/null
            exit 14
        fi ;;
esac
case "$tool" in
    file) printf 'ELF 64-bit LSB shared object, ARM aarch64\n' ;;
    stat) printf '16384\n' ;;
    nm) printf '0001 T ordinary_symbol\n' ;;
    readelf)
        if [[ "$1" == "-lW" ]]; then
            if [[ "$FAULT" != "missing-dynamic" ]]; then
                printf '  LOAD           0x000000 0x0000000000001000 0x0000000000001000 0x004000 0x004000 RW  0x1000\n'
                printf '  DYNAMIC        0x002e48 0x0000000000003e48 0x0000000000003e48 0x000050 0x000050 RW  0x8\n'
            else
                hit
            fi
        elif [[ "$1" == "-SW" ]]; then
            printf '  [ 5] .dynstr           STRTAB          0000000000001200 000200 000040 00   A  0   0  1\n'
            printf '  [21] .dynamic          DYNAMIC         0000000000003e48 002e48 000050 10  WA  5   0  8\n'
        elif [[ "$FAULT" == "elf-empty" ]]; then
            hit
            dynamic_table ''
        else
            dynamic_table '0x0000000000000001 (NEEDED) Shared library: [libc.so]'
        fi ;;
    md5sum)
        if [[ "$FAULT" == "digest-empty" ]]; then
            hit
            cat >/dev/null
            exit 0
        fi
        exec "$PYTHON" -c 'import hashlib, sys; print(hashlib.md5(sys.stdin.buffer.read()).hexdigest())' ;;
    *) real="REAL_${tool^^}"; exec "${!real}" "$@" ;;
esac
'''


# Every fault the stand-ins inject prints "FAULT-HIT <fault>"; a case with such a fault must show
# it, so a case can no longer pass by stopping before its injection point (C794 r223b 7).
MARKED_FAULTS = set(re.findall(r"^    (?:[a-z0-9]+:([a-z0-9-]+)\|?)+", TOOL, re.M))
MARKED_FAULTS |= {f for label in re.findall(r"^    ([a-z0-9:|-]+)\)", TOOL, re.M)
                  for f in re.findall(r"[a-z0-9]+:([a-z0-9-]+)", label)}
MARKED_FAULTS |= {"m-fail", "missing-dynamic", "elf-empty", "digest-empty"}


def write(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    if executable:
        path.chmod(0o755)


def run_case(name, bash, source, group, args, fault="", old=None, fresh=False,
             graph=True, patch=True, fallback=False, expected_error=None, m_runs=True,
             old_pair=False, tripwire=False):
    with tempfile.TemporaryDirectory(prefix=f"{name}-") as tmp:
        root = Path(tmp)
        aosp = root / "aosp"
        output = root / "collected"
        build = root / "build"
        script = build / SCRIPT.name
        write(script, source)
        write(build / "config.sh", "")
        write(build / "inner/apply_aosp_native_patches.sh",
              "apply_bionic_runtime_patches() { :; }\n"
              "apply_aosp_singlefile_patches() { :; }\n"
              "apply_aosp_art_patches() { :; }\n")
        write(build / "inner/apply_zygote_x_patches.sh", "apply_zygote_x_patches() { :; }\n")
        write(build / "inner/aosp_soong_env.sh", "aosp_soong_env() { :; }\n")
        write(build / f"inner/aosp_lib/compile_{group}.sh", "exit 0\n")
        write(aosp / "build/envsetup.sh",
              'lunch() { export TARGET_PRODUCT=oh_adapter; }\n'
              'm() { printf "%s\\n" "$@" > "$M_LOG"; [[ "$FAULT" != "m-fail" ]] || { echo "FAULT-HIT m-fail" >&2; false; }; }\n')
        graph_outputs = (ART, ART_CFI, CFI, CRYPTO, HTTP)
        for rel in graph_outputs:
            write(aosp / rel, "fixture")
        write((aosp / ART).parent / "unstripped/libart.so", "fixture")
        product = aosp / "out/target/product/oh_adapter"
        product.mkdir(parents=True)
        if fallback:
            write(aosp / f"out/soong/.intermediates/base/libbase/{SHARED}/libbase.so", "fixture")
        else:
            write(product / "system/lib64/libbase.so", "fixture")
        graph_path = aosp / "out/soong/build.oh_adapter.ninja"
        write(graph_path, "".join(f"build {rel}: rule\n" for rel in graph_outputs)
              if graph else "build irrelevant: rule\n")
        index = graph_path.parent / ".adapter_arm64_shared_index"
        stamp = graph_path.parent / ".adapter_bp_sig"
        if fault == "stamp-write":
            stamp.mkdir()
        else:
            write(stamp, OLD_STAMP)
        def index_header():
            st = graph_path.stat()
            return (f"#adapter-index scanner=ninja-outputs-v4 {graph_path.name}:{st.st_size}:{st.st_ino}:"
                    f"{st.st_ctime_ns}:{st.st_mtime_ns}\n")
        if old is not None:
            if fresh:
                os.utime(graph_path, (10, 10))   # before the header: it records the graph's times
            old = index_header() + old           # an index from this scanner and this graph
            write(index, old)
            if not fresh:
                os.utime(index, (10, 10))
        patch_dir = root / "src/aosp_patches"
        patch_dir.mkdir(parents=True)
        if patch:
            write(patch_dir / "a.bp.patch", "patch\n")

        env = dict(os.environ, AOSP_ROOT=str(aosp), COLLECT_ROOT=str(output),
                   M_LOG=str(root / "m.log"), FAULT=fault, FIXTURE_ART=ART,
                   PYTHON=sys.executable, LC_ALL="C")
        for tool in ("grep", "sort", "find", "cat", "awk", "mv"):
            env[f"REAL_{tool.upper()}"] = shutil.which(tool)
        for tool in ("grep", "sort", "find", "cat", "awk", "mv",
                     "file", "stat", "nm", "readelf", "md5sum"):
            write(root / "bin" / tool, f"#!{bash}\n" + TOOL, executable=True)
        (root / "bin/bash").symlink_to(bash)
        env["PATH"] = f"{root / 'bin'}:{env['PATH']}"
        if fault == "directory-destination":
            (output / group / "libhttpengine.so").mkdir(parents=True)
        previous = {"libcrypto_httpengine.so": "old crypto", "libhttpengine.so": "old http"}
        if old_pair:
            for name_in_pair, content in previous.items():
                write(output / group / name_in_pair, content)
        command = [bash, str(script), f"--group={group}", *args]
        result = subprocess.run(command, env=env, cwd=root, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
        print(f"{name} | {shlex.join(command)} | rc={result.returncode}", flush=True)
        print(result.stdout, end="", flush=True)

        def check(condition, message):
            if not condition:
                raise AssertionError(f"{name}: {message}")

        check((root / "m.log").is_file() == m_runs, "unexpected m dispatch")
        if name == "art-no-refs" and m_runs:
            check((root / "m.log").read_text().splitlines()[1:] == [ART],
                  "preferred plain ARM64 variant was not dispatched")
        check(not list(index.parent.glob(index.name + ".*")), "temporary index leaked")
        if tripwire:
            # the fault guards a step that must NOT run (e.g. a rescan of a reusable index)
            check(f"FAULT-HIT {fault}" not in result.stdout, f"tripwire {fault} fired")
        elif fault in MARKED_FAULTS:
            check(f"FAULT-HIT {fault}" in result.stdout, f"fault {fault} never reached its injection point")
        if expected_error:
            check(result.returncode != 0, "entry point accepted a failed operation")
            check(expected_error in result.stdout, f"missing diagnostic: {expected_error}")
            check(not any(receipt in result.stdout for receipt in
                          ("DONE:", "gate PASS", "self-check PASS", "collect skipped")),
                  "failed operation printed a success receipt")
            if fault == "stamp-write":
                check(stamp.is_dir(), "failed operation changed stamp target")
            else:
                check(stamp.read_text() == OLD_STAMP, "failed operation changed stamp")
            if fault == "directory-destination":
                check(not any(p.is_file() for p in (output / group).rglob("*")),
                      "directory collision published artifacts")
            elif old_pair:
                check({p.name: p.read_text() for p in (output / group).iterdir()} == previous,
                      "failed operation changed the published pair")
            else:
                check(not (output / group).exists() or not any((output / group).iterdir()),
                      "failed inspection published artifacts")
        else:
            check(result.returncode == 0, "entry point rejected a legal result")
            check(("DONE:" in result.stdout) == ("--no-collect" not in args),
                  "missing or unexpected collection receipt")
            data = b"patch\n" if patch else b""
            check(stamp.read_text() == hashlib.md5(data).hexdigest() + "\n", "wrong patch stamp")
            if group == "httpengine":
                check("httpengine NEEDED gate PASS" in result.stdout, "missing dependency receipt")
                check(sorted(p.name for p in (output / group).iterdir()) ==
                      ["libcrypto_httpengine.so", "libhttpengine.so"], "wrong Cronet outputs")
        if old is not None:
            check(index.read_text() == old, "old index was overwritten")
        elif not m_runs or group == "core":
            check(not index.exists(), "published an unexpected index")
        else:
            check(index.read_text() == index_header() + "".join(f"{o}\n" for o in sorted(graph_outputs)),
                  "wrong published index")
        if group == "art" and not expected_error and "--no-collect" not in args:
            check((output / group / Path(CFI).name).is_file(), "versioned CFI artifact missing")


ART_ARGS = ("--modules=libart", "--no-collect")
CORE_ARGS = ("--modules=libbase",)
CASES = {
    "m-mode": dict(group="core", args=CORE_ARGS),
    # Collection is bound to the targets m built: no intermediates fallback (C793 review 2).
    "fallback": dict(group="core", args=CORE_ARGS, fallback=True,
                     expected_error="requested artifact missing after m"),
    "m-fail": dict(group="core", args=CORE_ARGS, fault="m-fail", expected_error="m failed"),
    "empty-patch-set": dict(group="core", args=CORE_ARGS, patch=False),
    "hash-find": dict(group="core", args=CORE_ARGS, fault="find-fail", m_runs=False,
                      expected_error="cannot hash Android.bp patch inputs"),
    "hash-cat": dict(group="core", args=CORE_ARGS, fault="cat-fail", m_runs=False,
                     expected_error="cannot hash Android.bp patch inputs"),
    "hash-empty-digest": dict(group="core", args=CORE_ARGS, fault="digest-empty", m_runs=False,
                              expected_error="invalid Android.bp patch digest"),
    "graph-empty": dict(group="art", args=ART_ARGS, graph=False, m_runs=False,
                        expected_error="shared index scan failed or came out empty"),
    "graph-failed-first": dict(group="art", args=ART_ARGS, fault="graph-fail", m_runs=False,
                               expected_error="shared index scan failed or came out empty"),
    "graph-failed-stale": dict(group="art", args=ART_ARGS, fault="graph-fail", old=OLD_INDEX,
                               m_runs=False, expected_error="shared index scan failed or came out empty"),
    "graph-sort": dict(group="art", args=ART_ARGS, fault="sort-fail", m_runs=False,
                       expected_error="shared index scan failed or came out empty"),
    "graph-publish": dict(group="art", args=ART_ARGS, fault="publish-fail", old=OLD_INDEX,
                          m_runs=False, expected_error="cannot publish arm64 shared index"),
    "graph-reuse": dict(group="art", args=("--modules=libfixture",), fault="graph-fail",
                        old=OLD_INDEX, fresh=True, tripwire=True),
    "index-lookup": dict(group="art", args=ART_ARGS, fault="lookup-fail", old=ART + "\n",
                         fresh=True, m_runs=False, expected_error="cannot search shared index"),
    "art-no-refs": dict(group="art", args=ART_ARGS),
    "nm-fail": dict(group="art", args=ART_ARGS, fault="nm-fail", expected_error="cannot scan symbols"),
    "nm-empty": dict(group="art", args=ART_ARGS, fault="nm-empty", expected_error="no symbol table"),
    "nm-leak": dict(group="art", args=ART_ARGS, fault="nm-leak", expected_error="RB leaked in"),
    "elf-fail": dict(group="core", args=CORE_ARGS, fault="elf-fail",
                     expected_error="cannot scan ELF dynamic entries"),
    "not-elf": dict(group="core", args=CORE_ARGS, fault="not-elf",
                    expected_error="not ELF 64-bit aarch64"),
    "relocatable": dict(group="httpengine", args=(), fault="relocatable",
                        expected_error="not an ELF shared object"),
    "elf-musl": dict(group="core", args=CORE_ARGS, fault="musl",
                     expected_error="musl-related dynamic entry"),
    "needed-allowed": dict(group="httpengine", args=()),
    "needed-empty": dict(group="httpengine", args=(), fault="elf-empty"),
    "missing-dynamic": dict(group="httpengine", args=(), fault="missing-dynamic",
                            expected_error="cannot verify ELF dynamic segment"),
    "directory-destination": dict(group="httpengine", args=(), fault="directory-destination",
                                  expected_error="artifact destination is a directory"),
    "needed-fail": dict(group="httpengine", args=(), fault="needed-fail",
                        expected_error="cannot scan ELF dependencies"),
    "needed-parser-fail": dict(group="httpengine", args=(), fault="parser-fail",
                               expected_error="cannot scan ELF dependencies"),
    "no-table": dict(group="httpengine", args=(), fault="no-table", old_pair=True,
                     expected_error="cannot scan ELF dependencies"),
    "blank-table": dict(group="httpengine", args=(), fault="blank-table",
                        expected_error="cannot scan ELF dependencies"),
    "malformed-needed": dict(group="httpengine", args=(), fault="malformed-needed",
                             expected_error="cannot scan ELF dependencies"),
    "truncated-table": dict(group="httpengine", args=(), fault="truncated-table",
                            expected_error="cannot scan ELF dependencies"),
    "stamp-write": dict(group="httpengine", args=(), fault="stamp-write", old_pair=True, m_runs=False,
                        expected_error="cannot write Android.bp patch stamp"),
    "stamp-write-fresh": dict(group="httpengine", args=(), fault="stamp-write", m_runs=False,
                              expected_error="cannot write Android.bp patch stamp"),
    "needed-unexpected": dict(group="httpengine", args=(), fault="unexpected",
                              expected_error="unexpected dependency(ies)"),
    "needed-space": dict(group="httpengine", args=(), fault="needed-space",
                         expected_error="needs unexpected libc.so libm.so"),
}

MUTANTS = {
    "graph-failed-stale": ("if ! (set -o pipefail", "if ! (set +o pipefail"),
    "graph-sort": ('                LC_ALL=C sort -u > "$tmp"', '                LC_ALL=C sort -u > "$tmp" || true'),
    "index-lookup": ('"$SHARED_INDEX") ||\n            [ "$?" -eq 1 ] || sefail',
                     '"$SHARED_INDEX") ||\n            true || sefail'),
    "hash-find": ("BP_SIG=$(set -o pipefail", "BP_SIG=$(set +o pipefail"),
    "m-fail": ('[ "$m_rc" -eq 0 ] || sefail "m failed (rc $m_rc)"', 'true'),
    "nm-fail": ("counts=$(set -o pipefail", "counts=$(set +o pipefail"),
    "elf-fail": ('dynamic=$(readelf -d "$f") || sefail "cannot scan ELF dynamic entries: ${sources[$i]}"',
                 'dynamic=$(readelf -d "$f") || true'),
    "needed-fail": ("needed=$(set -o pipefail", "needed=$(set +o pipefail"),
    "needed-parser-fail": (') || sefail "httpengine: cannot scan ELF dependencies: $f"', ') || true'),
    "no-table": (') || sefail "httpengine: cannot scan ELF dependencies: $f"', ') || true'),
    "stamp-write": ('    stamp_target_ok "$AOSP_ROOT/out/soong/.adapter_bp_sig" ||', '    true ||'),
    "art-no-refs": ("for v in android_arm64_armv8-a_shared android_arm64_armv8-a_shared_cfi",
                    "for v in android_arm64_armv8-a_shared_cfi android_arm64_armv8-a_shared"),
    "not-elf": ('kind=$(file -b "$f")', 'kind="ELF 64-bit LSB shared object, ARM aarch64"'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutants", action="store_true")
    args = parser.parse_args()
    # build_aosp_lib.sh uses declare -A and starts helpers with plain `bash`: bash >= 4 first on PATH, else SKIP (T141)
    bash = hostreq.bash4_first_on_path("host_aosp_lib_failclosed_test.py", "build_aosp_lib.sh uses declare -A")
    source = SCRIPT.read_text()
    for name, case in CASES.items():
        run_case(name, bash, source, **case)
    print(f"PASS cases={len(CASES)}")
    if args.mutants:
        for name, (before, after) in MUTANTS.items():
            if source.count(before) != 1:
                raise SystemExit(f"{name}: expected exactly one mutation site")
            try:
                run_case(name, bash, source.replace(before, after, 1), **CASES[name])
            except AssertionError as error:
                print(f"KILLED {error}")
            else:
                raise SystemExit(f"SURVIVED {name}")
        print(f"PASS mutants={len(MUTANTS)}")


if __name__ == "__main__":
    main()
