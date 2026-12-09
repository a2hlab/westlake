#!/usr/bin/env python3
"""Targeted false-success cases for build/build_aosp_lib.sh (PR #223 review, C793/C794).

REJECT cases are runs a correct script must refuse (most were accepted by the reviewed head
eaceccbd: entry rc 0, DONE).  HttpEngine artifacts are real minimal AArch64 ELF64 files from
elf_fixture.py; damaged variants change one ELF property.  A fixed script must exit nonzero, print no
success receipt, leave the published pair and the Android.bp stamp untouched and leak
no staging directory.  ACCEPT cases are the legal runs that must keep passing.

The fixture is self-contained (it does not import host_aosp_lib_failclosed_test.py), so
the same file runs unchanged against the old and the fixed script:
    python3 tool/tests/host_aosp_lib_failclosed_more_test.py [--only a,b] [--script PATH]
Bash >= 4 and Python 3 are required.  Exit 0 only when every case holds.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import elf_fixture  # noqa: E402
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it


SCRIPT = Path(__file__).resolve().parents[2] / "build/build_aosp_lib.sh"
SHARED = "android_arm64_armv8-a_shared"
CRYPTO = f"out/soong/.intermediates/cronet/stable_cronet_libcrypto/{SHARED}/libcrypto_httpengine.so"
HTTP = ("out/soong/.intermediates/cronet/stable_cronet_components_cronet_android_cronet/"
        f"{SHARED}/libhttpengine.so")
BASE_INSTALL = "out/target/product/oh_adapter/system/lib64/libbase.so"
BASE_INTERMEDIATE = f"out/soong/.intermediates/system/libbase/{SHARED}/libbase.so"
OLD_STAMP = "previous stamp\n"
PREVIOUS = {"libcrypto_httpengine.so": "old crypto", "libhttpengine.so": "old http"}

# Stand-ins for the external tools.  HttpEngine artifacts are REAL minimal AArch64 ELF64 files
# (elf_fixture.make_elf); for them `file` is the host's real file(1), stat reports the real size
# and readelf is elf_fixture.py's GNU-readelf-layout printer over the real bytes (the Mac nodes
# have no readelf).  Only the text stand-ins of the core group keep the canned answers.
TOOL = r"""
tool=${0##*/}
last=${@: -1}
dynamic_table() {
    printf 'Dynamic section at offset 0x2e48 contains 3 entries:\n'
    printf '  Tag        Type                         Name/Value\n'
    printf ' 0x0000000000000005 (STRTAB)              0x200\n'
    printf ' 0x0000000000000001 (NEEDED)              Shared library: [libc.so]\n'
    printf ' 0x0000000000000000 (NULL)                0x0\n'
}
case "$tool:$FAULT" in
    cp:second-copy)
        if [[ "$last" == */collected/httpengine/* && "$last" == */libhttpengine.so ]]; then
            echo "fixture: cp fault on $last" >&2
            exit 27
        fi ;;
    mv:second-rename|mv:symlink-rollback)
        # the rename of a staged libhttpengine.so onto the published one (any staging name)
        if [[ "$last" == */collected/httpengine/libhttpengine.so &&
              "$*" == */collected/httpengine/.*/libhttpengine.so\ * && "$*" != */prev/* ]]; then
            echo "fixture: mv fault on $*" >&2
            exit 28
        fi ;;
    mv:stamp-fail)
        # fail the atomic rename of the Android.bp patch stamp into place
        if [[ "$last" == */.adapter_bp_sig ]]; then
            echo "fixture: mv fault on stamp $last" >&2
            exit 29
        fi ;;
esac
case "$tool" in
    file)
        if "$PYTHON" "$ELFTOOL" is-elf "$last"; then exec "$REAL_FILE" "$@"; fi
        printf 'ELF 64-bit LSB shared object, ARM aarch64\n' ;;
    stat) exec "$PYTHON" -c 'import os, sys; print(os.path.getsize(sys.argv[1]))' "$last" ;;
    nm) printf '0001 T ordinary_symbol\n' ;;
    readelf)
        if "$PYTHON" "$ELFTOOL" is-elf "$last"; then exec "$PYTHON" "$ELFTOOL" readelf "$1" "$last"; fi
        if [[ "$1" == "-lW" ]]; then
            printf '  DYNAMIC        0x002e48 0x0000000000003e48 0x0000000000003e48 0x000030 0x000030 RW  0x8\n'
        elif [[ "$1" == "-SW" ]]; then
            printf '  [21] .dynamic          DYNAMIC         0000000000003e48 002e48 000030 10  WA  6   0  8\n'
        else
            dynamic_table
        fi ;;
    md5sum) exec "$PYTHON" -c 'import hashlib, sys; print(hashlib.md5(sys.stdin.buffer.read()).hexdigest())' ;;
    *) real="REAL_${tool^^}"; exec "${!real}" "$@" ;;
esac
"""

M_DEFAULT = 'm() { printf "%s\\n" "$@" > "$M_LOG"; }\n'
M_BODIES = {
    # (a) an internal failure followed by a successful last command
    "m-errexit": 'm() { printf "%s\\n" "$@" > "$M_LOG"; false; echo "fixture: m continued after false"; }\n',
    # (d) a regenerated graph names other outputs after m ran
    "graph-retarget": ('m() { printf "%s\\n" "$@" > "$M_LOG"; '
                       'sed "s@/cronet/@/older/@g" "$AOSP_ROOT/out/soong/build.oh_adapter.ninja" > "$M_LOG.graph"; '
                       'mv "$M_LOG.graph" "$AOSP_ROOT/out/soong/build.oh_adapter.ninja"; '
                       'touch -t 203001010000 "$AOSP_ROOT/out/soong/build.oh_adapter.ninja"; }\n'),
    # a real rebuild: m replaces exactly the targets it was given (cwd = AOSP_ROOT) with new ELF bytes
    "fresh": ('m() { printf "%s\\n" "$@" > "$M_LOG"; local t; for t in "$@"; do '
              '[[ "$t" == -* ]] || cp "$FRESH_DIR/${t##*/}" "$t"; done; }\n'),
}


def write(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    if executable:
        path.chmod(0o755)


def run_case(name, bash, source, group="httpengine", args=(), fault="", expect="reject",
             old_pair=True, relative_root=False):
    with tempfile.TemporaryDirectory(prefix=f"more-{name}-") as tmp:
        root = Path(tmp)
        aosp, output, build = root / "aosp", root / "collected", root / "build"
        script = build / SCRIPT.name
        write(script, source)
        write(build / "config.sh", "")
        write(build / "inner/apply_aosp_native_patches.sh",
              "apply_bionic_runtime_patches() { :; }\n"
              "apply_aosp_singlefile_patches() { :; }\n"
              "apply_aosp_art_patches() { :; }\n")
        write(build / "inner/apply_zygote_x_patches.sh", "apply_zygote_x_patches() { :; }\n")
        write(build / "inner/aosp_soong_env.sh", "aosp_soong_env() { :; }\n")
        for g in ((group,) if group != "all" else ("bionic", "core")):
            write(build / f"inner/aosp_lib/compile_{g}.sh", "exit 0\n")
        # helpers the script under test ships next to it (e.g. a Python ELF reader) come along as-is
        for helper in sorted((SCRIPT.parent / "inner/aosp_lib").glob("*.py")):
            shutil.copyfile(helper, build / "inner/aosp_lib" / helper.name)
        write(aosp / "build/envsetup.sh", 'lunch() { export TARGET_PRODUCT=oh_adapter; }\n'
              + M_BODIES.get(fault, M_BODIES["fresh"] if expect == "fresh" else M_DEFAULT))
        crypto, http = CRYPTO, HTTP
        if fault == "versioned":
            http = HTTP.replace("/libhttpengine.so", "/libhttpengine-2.so")
        variant = fault if fault in elf_fixture.VARIANTS else "valid"
        http_needed = {"zero-needed": (), "forbidden-needed": ("libforbidden.so",),
                       "versioned": ("libforbidden.so",)}.get(fault, ("libc.so", "libcrypto_httpengine.so"))
        targeted = {crypto: elf_fixture.make_elf(("libc.so",)),
                    http: elf_fixture.make_elf(http_needed, variant)}
        outputs = [crypto, http]
        for rel in outputs:
            (aosp / rel).parent.mkdir(parents=True, exist_ok=True)
            (aosp / rel).write_bytes(targeted[rel])
        if fault == "graph-retarget":
            for rel in outputs:
                alt = aosp / rel.replace("/cronet/", "/older/")
                alt.parent.mkdir(parents=True, exist_ok=True)
                alt.write_bytes(elf_fixture.make_elf(("libc.so",), marker="alternate"))
        fresh = {Path(rel).name: elf_fixture.make_elf(("libc.so", "libm.so"), marker="fresh") for rel in outputs}
        for name_, data in fresh.items():
            write(root / "fresh" / name_, "")
            (root / "fresh" / name_).write_bytes(data)
        expected_bytes = ({Path(r).name: fresh[Path(r).name] for r in outputs} if expect == "fresh"
                          else {Path(r).name: targeted[r] for r in outputs})
        (aosp / "out/target/product/oh_adapter").mkdir(parents=True)
        if group == "all":
            # bionic builds and collects; core's outputs are missing, so the run fails after bionic
            for rel in ("system/bin/bootstrap/linker64", "system/lib64/bootstrap/libc.so",
                        "system/lib64/bootstrap/libm.so", "system/lib64/bootstrap/libdl.so",
                        "system/lib64/libc++.so", "system/lib64/libstdc++.so"):
                write(aosp / "out/target/product/oh_adapter" / rel, "fixture")
        if group == "core":
            if fault == "fallback":
                write(aosp / BASE_INTERMEDIATE, "intermediate never targeted")
            else:
                write(aosp / BASE_INSTALL, "fixture")
        graph_lines = [f"build {rel}: rule\n" for rel in outputs]
        if fault == "toc-suffix":
            graph_lines = [line.replace("/libhttpengine.so:", "/libhttpengine.so.toc:") for line in graph_lines]
        if fault == "nested-prefix":
            graph_lines = [line.replace("build out/", "build vendor/elsewhere/out/") if "libhttpengine" in line
                           else line for line in graph_lines]
        if fault == "graph-multiline":
            # the real Soong form (x86 graph excerpt, build.oh_adapter.6.ninja): "build $" and one
            # path per continuation line; an implicit output with an escaped "$:" comes first; a
            # phony edge names both .so files only as inputs
            cdir = crypto.rsplit("/", 1)[0]
            graph_lines = [
                "build $\n", f"        {crypto}: $\n", "        g.android.CpRule $\n",
                f"        {cdir}/before_final_validations/libcrypto_httpengine.so $\n",
                "        | Rm-deps Cp-deps\n",
                "build $\n", "        out/soong/.intermediates/misc/stamp/a$:b.stamp $\n",
                f"        {http}: $\n", "        g.android.CpRule in.so\n",
                f"build out/soong/.intermediates/misc/phony_all: phony {http} {crypto}\n"]
        if fault == "graph-multiline-esc":
            # escapes only, one line: "$:", "$ " and "$$" inside output paths listed before libhttpengine.so
            graph_lines = [f"build {crypto}: rule\n",
                           "build out/soong/.intermediates/misc/a$:b.stamp out/soong/.intermediates/misc/c$ d.stamp "
                           f"out/soong/.intermediates/misc/e$$f.stamp {http}: rule in.so\n"]
        if fault == "graph-phony-output":
            # libhttpengine.so is the OUTPUT of a phony edge only: nothing builds it
            graph_lines = [f"build {crypto}: rule\n", f"build {http}: phony out/soong/.intermediates/misc/x.stamp\n"]
        if fault == "graph-phony-passthrough":
            # both are built by REAL rules; a phony "all" alias names them only as INPUTS.
            # The scan must skip the phony edge yet still index the real outputs -> accept
            # (the complement of graph-phony-output: phony edges are let through, not refused).
            graph_lines = [f"build {crypto}: rule\n", f"build {http}: rule\n",
                           f"build out/soong/.intermediates/misc/phony_all: phony {http} {crypto}\n"]
        if fault in ("graph-input-only", "index-old-scanner"):
            # libhttpengine's .so appears ONLY on a rule's input side, never as an output node
            graph_lines = [l for l in graph_lines if "libhttpengine" not in l]
            graph_lines.append(
                f"build out/soong/.intermediates/misc/httpengine_stamp/httpengine.timestamp: touch {http}\n")
        graph = aosp / "out/soong/build.oh_adapter.ninja"
        write(graph, "".join(graph_lines))
        if fault == "index-old-scanner":
            # an index from an older scanner that listed input-only .so files, newer than the graph
            idx = graph.parent / ".adapter_arm64_shared_index"
            write(idx, "".join(f"{rel}\n" for rel in sorted(outputs)))
            os.utime(graph, (1000, 1000))
        stamp = graph.parent / ".adapter_bp_sig"
        if fault == "stamp-dir":
            stamp.mkdir(parents=True)
        else:
            write(stamp, OLD_STAMP)
        patch_dir = root / "src/aosp_patches"
        write(patch_dir / "a.bp.patch", "patch\n")
        if old_pair:
            for pair_name, content in PREVIOUS.items():
                write(output / group / pair_name, content)
        if fault == "symlink-rollback" and old_pair:
            # the published libcrypto is a RELATIVE symlink to a file OUTSIDE the group
            # dir; copied into prev/ it dangles, so a bare -e in rollback would delete it
            # and falsely report it restored.
            tgt = output / group / "libcrypto_httpengine.so"
            write(output / "libcrypto_real.so", PREVIOUS["libcrypto_httpengine.so"])
            tgt.unlink()
            tgt.symlink_to("../libcrypto_real.so")
        before = {p.name: p.read_bytes() for p in (output / group).iterdir()} if (output / group).is_dir() else {}

        env = dict(os.environ, AOSP_ROOT="aosp" if relative_root else str(aosp), COLLECT_ROOT=str(output),
                   M_LOG=str(root / "m.log"), FAULT=fault, PYTHON=sys.executable, LC_ALL="C")
        env["ELFTOOL"] = str(Path(__file__).resolve().parent / "elf_fixture.py")
        env["FRESH_DIR"] = str(root / "fresh")
        env["REAL_FILE"] = shutil.which("file") or "/usr/bin/file"
        stubs = ("file", "stat", "nm", "readelf", "md5sum", "cp", "mv")
        for tool in stubs:
            if tool != "file":
                env[f"REAL_{tool.upper()}"] = shutil.which(tool) or ""
            write(root / "bin" / tool, f"#!{bash}\n" + TOOL, executable=True)
        (root / "bin/bash").symlink_to(bash)
        env["PATH"] = f"{root / 'bin'}:{env['PATH']}"
        command = [bash, str(script), f"--group={group}", *args]
        pre = ""
        run1_rc = 0
        if fault == "index-same-size":
            # run 1 builds the index from a graph that names libhttpengine.so as an output; then the
            # graph is rewritten in place with the SAME size so it no longer does, and its mtime set
            # back: only ino/ctime can tell, and run 2 (judged) must rebuild and refuse
            first = subprocess.run(command, env=env, cwd=root, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            pre = f"(run 1 rc={first.returncode}) "
            if first.returncode != 0:
                print(first.stdout)
            run1_rc = first.returncode
            st = graph.stat()
            text = graph.read_text()
            new = text.replace("_shared/libhttpengine.so", "_sharee/libhttpengine.so")
            assert new != text and len(new) == len(text)
            with open(graph, "r+") as fh:      # in place: same inode
                fh.write(new)
            os.utime(graph, ns=(st.st_atime_ns, st.st_mtime_ns))
            before = {p.name: p.read_bytes() for p in (output / group).iterdir()
                      if not p.name.startswith(".")} if (output / group).is_dir() else {}
        stamp_before = stamp.read_text() if stamp.is_file() else None
        result = subprocess.run(command, env=env, cwd=root, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        log = pre + result.stdout
        print(f"--- {name} | {shlex.join(command)} | FAULT={fault} | rc={result.returncode}", flush=True)
        print(log, end="", flush=True)
        problems = []
        if fault == "index-same-size" and run1_rc != 0:
            # run 1 must build the index, or run 2 proves nothing about reusing a stale one
            problems.append(f"run 1 (index build) rc={run1_rc}, want 0")
        after = {p.name: p.read_bytes() for p in (output / group).iterdir()
                 if not p.name.startswith(".")} if (output / group).is_dir() else {}
        # any hidden entry left in the group directory counts as a staging leak (any implementation)
        leaked = sorted(p.name for p in (output / group).iterdir()
                        if p.name.startswith(".")) if (output / group).is_dir() else []
        receipts = [r for r in ("DONE:", "gate PASS", "self-check PASS") if r in log]
        stamp_now = (("DIR:" + ",".join(sorted(x.name for x in stamp.iterdir()))) if stamp.is_dir()
                     else stamp.read_text())
        old_stamp = "DIR:" if fault == "stamp-dir" else (stamp_before if fault == "index-same-size" else OLD_STAMP)
        want_stamp = hashlib.md5(b"patch\n").hexdigest() + "\n"
        if leaked:
            problems.append(f"staging leaked: {leaked}")
        if expect == "reject":
            if result.returncode == 0:
                problems.append("entry rc 0 (accepted)")
            if receipts and group != "all":
                problems.append(f"success receipt printed: {receipts}")
            if stamp_now != old_stamp:
                problems.append(f"Android.bp stamp advanced or changed ({stamp_now[:40]!r})")
            if after != before:
                problems.append(f"published files changed: {sorted(set(after) | set(before))}")
        elif expect == "bound":
            # (d): whatever the outcome, bytes m never targeted must not be published
            if any(b"alternate" in v or b"never targeted" in v for v in after.values()):
                problems.append(f"published bytes from a path m never targeted: {after}")
            if result.returncode == 0 and "DONE:" not in log:
                problems.append("rc 0 without DONE")
            if result.returncode != 0 and (after != before or stamp_now != old_stamp):
                problems.append("rejected run changed outputs or stamp")
        elif expect == "stamp-fail":
            # the stamp is written last: its failure fails the run and leaves the old stamp
            if result.returncode == 0:
                problems.append("entry rc 0 (accepted)")
            if "cannot write Android.bp patch stamp" not in log:
                problems.append("no stamp diagnostic")
            if stamp_now != old_stamp:
                problems.append("Android.bp stamp changed")
        else:
            if result.returncode != 0:
                problems.append(f"legal run rejected (rc {result.returncode})")
            if "DONE:" not in log:
                problems.append("no DONE receipt")
            if stamp_now != want_stamp:
                problems.append("stamp not the patch digest")
            if group == "httpengine":
                if "httpengine NEEDED gate PASS" not in log:
                    problems.append("no NEEDED gate receipt")
                if sorted(after) != sorted(PREVIOUS):
                    problems.append(f"wrong published set {sorted(after)}")
                elif after != expected_bytes:
                    problems.append("published bytes are not " +
                                    ("m's fresh outputs" if expect == "fresh" else "the targeted outputs"))
        if fault == "symlink-rollback" and old_pair:
            link = output / group / "libcrypto_httpengine.so"
            if not link.is_symlink() or os.readlink(link) != "../libcrypto_real.so":
                problems.append("restored libcrypto is not the original relative symlink "
                                f"({os.readlink(link) if link.is_symlink() else 'not a symlink'})")
        verdict = "OK" if not problems else "BAD"
        print(f"RESULT {name} {verdict} expect={expect} rc={result.returncode} " + "; ".join(problems), flush=True)
        return not problems


CORE = ("--modules=libbase",)
CASES = {
    # ---- false successes reported against eaceccbd (C793 probes / Codex review) ----
    "m-errexit": dict(group="core", args=CORE, fault="m-errexit", old_pair=False),          # review 5
    "segment-disagrees": dict(fault="segment-disagrees"),                                   # review 4 (real ELF)
    "segment-past-eof": dict(fault="segment-past-eof"),                                     # review 4 (real ELF)
    "graph-retarget": dict(fault="graph-retarget", expect="bound", old_pair=False),         # review 2
    "fallback": dict(group="core", args=CORE, fault="fallback", expect="bound", old_pair=False),  # review 2
    "versioned": dict(fault="versioned"),                                                   # review 3 (real ELF)
    "toc-suffix": dict(fault="toc-suffix", old_pair=False),                                 # review 6
    "nested-prefix": dict(fault="nested-prefix", old_pair=False),                           # review 6
    "second-copy": dict(fault="second-copy"),                                               # review 1
    # ---- damaged ELF the old head may already reject; new-mechanism control ----
    "section-only": dict(fault="section-only"),                                             # no PT_DYNAMIC
    "truncated": dict(fault="truncated"),
    "static": dict(fault="static"),
    "forbidden-needed": dict(fault="forbidden-needed"),
    "second-rename": dict(fault="second-rename"),
    # ---- C794 review 1: Bionic reads PT_DYNAMIC by p_vaddr; NEEDED via DT_STRTAB (real ELF, load bias) ----
    "vaddr-unmapped": dict(fault="vaddr-unmapped"),      # PT_DYNAMIC p_vaddr outside every PT_LOAD
    "strtab-unmapped": dict(fault="strtab-unmapped"),    # DT_STRTAB vaddr in no PT_LOAD
    "strtab-moved": dict(fault="strtab-moved"),          # DT_STRTAB -> a 2nd table with a forbidden name
    "no-sections": dict(fault="no-sections"),            # a .so with no section headers is refused
    # ---- C794 review 4: a .so only on a rule's input side is not an output ----
    "graph-input-only": dict(fault="graph-input-only", old_pair=False),
    # ---- C794 review 2 / 3: symlink-safe rollback, atomic stamp before the backup is dropped ----
    "symlink-rollback": dict(fault="symlink-rollback"),
    "stamp-fail": dict(fault="stamp-fail", expect="stamp-fail"),        # the stamp is last; its failure is reported
    # ---- C794 r223b (Codex delta review of 180d9ed2) ----
    "dynamic-in-bss": dict(fault="dynamic-in-bss"),                     # 1: table only in PT_LOAD's memsz tail
    "graph-multiline": dict(fault="graph-multiline", expect="accept"),  # 3: Soong "build $" continuation form
    "graph-multiline-esc": dict(fault="graph-multiline-esc", expect="accept"),  # 3: "$:", "$ ", "$$" in outputs
    "graph-phony-output": dict(fault="graph-phony-output"),             # r223c 3: a phony edge's .so output
    "graph-phony-passthrough": dict(fault="graph-phony-passthrough", expect="accept"),  # r223c 3: phony let through (Alvin)
    "index-same-size": dict(fault="index-same-size"),                   # r223c 4: same-size rewrite, mtime set back
    "index-old-scanner": dict(fault="index-old-scanner", old_pair=False),   # 4: cached index from an old scanner
    "group-all-partial": dict(group="all", fault="group-all", old_pair=False),  # 5: bionic ok, core fails
    "no-collect-stamp-dir": dict(args=("--no-collect",), fault="stamp-dir", old_pair=False),  # 6
    # ---- C794 extra fixtures: only one of the HttpEngine pair; the pair must build together ----
    "single-module": dict(args=("--modules=stable_cronet_libcrypto",)),
    # ---- legal runs ----
    "no-op": dict(expect="accept"),
    "no-op-fresh-pair": dict(expect="accept", old_pair=False),
    "fresh": dict(expect="fresh"),
    "zero-needed": dict(fault="zero-needed", expect="accept"),
    "core-no-op": dict(group="core", args=CORE, expect="accept_core", old_pair=False),
    "relative-root": dict(expect="accept", relative_root=True),
}

# Hand mutants of the fixed script: each removes one new guard; the named case must catch it.
MUTANTS = {
    "m-errexit": ('(set -e; m -j"$JOBS" "${NINJA_TARGETS[@]}")', '(m -j"$JOBS" "${NINJA_TARGETS[@]}")'),
    # With GNU readelf semantics (real bytes) the section check, the -d table offset check and the
    # bounds check overlap: each damaged file trips two or three of them, so a mutant drops them together.
    "segment-disagrees": [('[ "$seg_off" -eq "$sec_off" ] && [ "$seg_size" -eq "$sec_size" ] ||', 'true ||'),
                          ('[ $((16#${tab_off#0x})) -eq "$seg_off" ] && [ $((rows * 16)) -le "$seg_size" ] ||', 'true ||')],
    "segment-past-eof": [('[ "$seg_off" -eq "$sec_off" ] && [ "$seg_size" -eq "$sec_size" ] ||', 'true ||'),
                         ('[ $((16#${tab_off#0x})) -eq "$seg_off" ] && [ $((rows * 16)) -le "$seg_size" ] ||', 'true ||'),
                         ('[ $((seg_off + seg_size)) -le "$size" ] ||', 'true ||'),
                         ('[ "$vaddr_ok" -eq 1 ] ||', 'true ||')],   # a near-EOF segment also fails the vaddr check
    # versioned: no single-guard mutant -- the resolver refuses a versioned stem for MODULE_STEM
    # modules, collection refuses a non-runtime file name and the NEEDED gate reads the staged
    # canonical names, so removing any one layer still rejects the case (checked by hand, see log).
    "toc-suffix": ('                LC_ALL=C grep -xE \\', '                LC_ALL=C grep -oE \\'),
    "second-rename": ('    for n in "${published[@]}"; do', '    for n in; do'),
    "graph-retarget": ('        rel=${BOUND_TARGET[$mod]:-}\n',
                       '        rel=$(resolve_intermediate "$mod") || exit 1\n'),
    "second-copy": ('    cp -f "${sources[$i]}" "$COLLECT_STAGE/${names[$i]}" ||\n            sefail "cannot stage ${sources[$i]}"\n',
                    '    cp -f "${sources[$i]}" "$COLLECT_DIR/${names[$i]}" || sefail "cannot stage ${sources[$i]}"\n'
                    '    cp -f "${sources[$i]}" "$COLLECT_STAGE/${names[$i]}" ||\n            sefail "cannot stage ${sources[$i]}"\n'),
    # ---- C794 review 1: PT_DYNAMIC p_vaddr must be mapped by a PT_LOAD at a consistent bias ----
    "vaddr-unmapped": ('        [ "$vaddr_ok" -eq 1 ] ||\n'
                       '            sefail "httpengine: PT_DYNAMIC vaddr $seg_vaddr+$seg_memsz is not mapped by a PT_LOAD at a consistent file offset: $f"',
                       '        [ "$vaddr_ok" -eq 1 ] || :'),
    # the NEEDED allowlist (also what catches strtab-moved / strtab-unmapped)
    "forbidden-needed": ('                *) selog "httpengine: $(basename "$f") needs unexpected $n"; bad=$((bad+1)) ;;',
                         '                *) ;;'),
    # ---- C794 review 4: index only a rule's output nodes, never its inputs ----
    "graph-input-only": ('                        outs = substr(rest, 1, ci - 1)',
                         '                        outs = rest; gsub(/:/, " ", outs)'),
    # ---- C794 r223b ----
    "dynamic-in-bss": ('$1 == "LOAD"    { print "LOAD", $2, $3, $5 }', '$1 == "LOAD"    { print "LOAD", $2, $3, $6 }'),
    "strtab-moved": ('        [ "$str_ok" -eq 1 ] && [ "$str_off" -eq "$dynstr_off" ] && [ "$strsz" -le "$dynstr_size" ] && [ $((str_off + strsz)) -le "$size" ] ||', '        true ||'),
    "strtab-unmapped": ('        [ "$str_ok" -eq 1 ] && [ "$str_off" -eq "$dynstr_off" ] && [ "$strsz" -le "$dynstr_size" ] && [ $((str_off + strsz)) -le "$size" ] ||', '        true ||'),
    "graph-multiline": ('                        while (trailing(line) % 2 == 1) {', '                        while (0) {'),
    "graph-multiline-esc": ('gsub(/\\$:/, "\\002", rest); ', ''),
    "graph-phony-output": ('                        if (rule == "phony") next', '                        if (0) next'),
    "index-same-size": ('    print("%s:%d:%d:%d:%d" % (os.path.basename(p), st.st_size, st.st_ino, st.st_ctime_ns, st.st_mtime_ns))',
                        '    print("%s:%d:%d" % (os.path.basename(p), st.st_size, st.st_mtime_ns))'),
    "index-old-scanner": ('    if [ ! -s "$idx" ] || [ "$first" != "$header" ]; then', '    if [ ! -s "$idx" ]; then'),
    "group-all-partial": ('        run_group "$g"\n    done\n    commit_bp_stamp\n',
                          '        run_group "$g"\n        commit_bp_stamp\n    done\n'),
    "no-collect-stamp-dir": [('    stamp_target_ok "$AOSP_ROOT/out/soong/.adapter_bp_sig" ||', '    true ||'),
                             ('    stamp_target_ok "$stamp" || return 1', '    true || return 1')],
    # ---- C794 review 2: rollback detects a dangling symlink backup with -L, not bare -e ----
    "symlink-rollback": ('        if [ -e "$COLLECT_STAGE/prev/$n" ] || [ -L "$COLLECT_STAGE/prev/$n" ]; then',
                         '        if [ -e "$COLLECT_STAGE/prev/$n" ]; then'),
    # ---- C794 review 3: a failed atomic stamp write must propagate (so the pair is rolled back) ----
    "stamp-fail": ('    mv -f "$tmp" "$stamp" || { rm -f "$tmp"; return 1; }',
                   '    mv -f "$tmp" "$stamp" || { rm -f "$tmp"; return 0; }'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default="")
    parser.add_argument("--script", type=Path, default=SCRIPT)
    parser.add_argument("--mutants", "--selftest-mutations", action="store_true",
                        help="also run MUTANTS against the script (--selftest-mutations: the suite-wide name)")
    args = parser.parse_args()
    if args.mutants and mutanchors.only():   # T194: every site of every mutant in the script, as below
        source = args.script.read_text()
        for name, sites in MUTANTS.items():   # in order, each on the text the edits before it left (K37 rule-18)
            sites, mutated = sites if isinstance(sites, list) else [sites], source
            for i, (before, after) in enumerate(sites, 1):
                if mutanchors.check(name if len(sites) == 1 else "%s site %d" % (name, i), mutated, before):
                    mutated = mutated.replace(before, after, 1)
        mutanchors.done(sum(len(s) if isinstance(s, list) else 1 for s in MUTANTS.values()))
    # build_aosp_lib.sh uses declare -A and starts helpers with plain `bash`: bash >= 4 first on PATH, else SKIP (T141)
    bash = hostreq.bash4_first_on_path("host_aosp_lib_failclosed_more_test.py", "build_aosp_lib.sh uses declare -A")
    source = args.script.read_text()
    print("script sha256", hashlib.sha256(source.encode()).hexdigest(), flush=True)
    names = [n for n in args.only.split(",") if n] or list(CASES)
    bad = []
    for name in names:
        case = dict(CASES[name])
        if case.get("expect") == "accept_core":
            case["expect"] = "accept"
        if not run_case(name, bash, source, **case):
            bad.append(name)
    print(f"SUMMARY cases={len(names)} bad={len(bad)} {' '.join(bad)}")
    survived = []
    if args.mutants:
        for name, sites in MUTANTS.items():
            sites = sites if isinstance(sites, list) else [sites]
            try:   # each site exactly once on the text the edits before it left (T194 K37 rule-18)
                mutated = mutanchors.apply_in_order(source, sites, name)
            except ValueError as e:
                print(f"MUTANT {name} NO-SITE {e}")
                survived.append(name)
                continue
            case = dict(CASES[name])
            if case.get("expect") == "accept_core":
                case["expect"] = "accept"
            if run_case(f"mutant-{name}", bash, mutated, **case):
                print(f"MUTANT {name} SURVIVED")
                survived.append(name)
            else:
                print(f"MUTANT {name} KILLED")
        print(f"MUTANTS total={len(MUTANTS)} survived={len(survived)} {' '.join(survived)}")
    sys.exit(1 if bad or survived else 0)


if __name__ == "__main__":
    main()
