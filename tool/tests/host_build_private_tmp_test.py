#!/usr/bin/env python3
"""Host test of the build scripts' private scratch directories (fix/build-inner-private-tmp): build/inner/private_tmp.sh
and the five scripts that use it.

compile_apk_installer.sh used the fixed /tmp/apk_installer_build and rm -rf'd it at the start of every run -- another
user's build of the same script running at the same time lost its objects; gen_boot_image.sh and aot_precompile_apk.sh
used the predictable /tmp/<name>_$$; compile_dex2oat_{host,device}.sh wrote their envsetup / lunch logs with `>` to
fixed /tmp names (clobbering another user's log, following a planted symlink).  Each now takes its directory from
private_tmp_make (mktemp -d under ${TMPDIR:-/tmp}, checked; removed on success, kept and reported on failure).  No
device, no OH or AOSP tree: nothing here touches the real /tmp -- every script copy run here (the helper included) has
its literal "/tmp" rewritten to a sandbox directory first, so a regression (a mutant) cannot remove a real shared path.

Covers:
- private_tmp.sh itself (run under the bash on PATH and, when there is one, a bash >= 4): a fresh mode-700
  NAME.XXXXXX directory under TMPDIR, absolute for a relative TMPDIR, removed on exit 0; on a failure kept, and its path
  and the last lines of its logs printed on the original stderr even when the failing command's output was redirected;
  the exit status kept; an EXIT trap set before it and one set later (private_tmp_keep_trap) both still run; a variable
  reassigned by later code does not redirect the cleanup; a TMPDIR that cannot be used is an error with nothing made;
- compile_apk_installer.sh, end to end against a fake OH tree (clang/clang++ create their -o file, the link requires
  object arguments and records how many, readelf reports the entry symbol only for such a library): a decoy
  apk_installer_build of another run under TMPDIR and under the default root survives; the objects go to a fresh
  mode-700 directory, gone after a successful run (TMPDIR set, unset, with a space), kept and reported when a compile
  fails;
- gen_boot_image.sh and aot_precompile_apk.sh: their ANDROID_DATA block (from the `source .../private_tmp.sh` line to the
  next blank line), under set -e, ANDROID_DATA unset in the environment, TMPDIR with a space: a fresh mode-700
  directory with its dalvik-cache, exported to a child, gone after success, kept and reported after a later failure
  and after a failing cache mkdir;
- compile_dex2oat_host.sh / compile_dex2oat_device.sh, end to end (--dry-run, bash >= 4 as on the Linux build hosts;
  without one this part is a SKIP) against a fake AOSP whose build/envsetup.sh defines lunch and m: symlinks planted at
  every old log name leave their target untouched; the logs' directory is gone after success (TMPDIR set, unset,
  relative), kept and reported with the failing step's log when lunch or envsetup fails; an EXIT trap set by envsetup
  still runs and the directory still goes; envsetup reassigning LOGD does not redirect the cleanup;
- source: no script under build/inner rm -rf's a literal /tmp path, assigns a fixed /tmp path, redirects to one, or
  uses /tmp/<name>_$$; each of the five scripts sources private_tmp.sh, calls private_tmp_make once and sets no EXIT
  trap of its own.
--selftest-mutations: each mutation (pattern exactly once) must make its named case fail.
Run: python3 tool/tests/host_build_private_tmp_test.py [--selftest-mutations]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HELPER = "build/inner/private_tmp.sh"
INST = "build/inner/oh-service/compile_apk_installer.sh"
GEN = "build/inner/gen_boot_image.sh"
AOT = "build/inner/aot_precompile_apk.sh"
D2H = "build/inner/compile_dex2oat_host.sh"
D2D = "build/inner/compile_dex2oat_device.sh"
SCRIPTS = (INST, GEN, AOT, D2H, D2D)
OLD_LOGS = ("envsetup.log", "lunch.log", "envsetup_dev.log", "lunch_dev.log")
KEPT = "private scratch kept for diagnosis"

# a directory's permission string (drwx------ for mode 700), portable across BSD and GNU (stat differs)
MODE_OF = 'ls -ld "%s" | cut -c1-10'
# fake clang / clang++: a compile creates its -o file (FAIL_ON=<substring> fails a matching source); a link (-shared)
# requires at least one object argument, each an existing file, and writes how many it got; every -o path is logged
FAKE_CC = r'''#!/bin/bash
out=""; src=""; shared=0; objs=()
while [ $# -gt 0 ]; do
    case "$1" in
        -o) out="$2"; shift 2 ;;
        -shared) shared=1; shift ;;
        *.cpp|*.c) src="$1"; shift ;;
        *.o) objs+=("$1"); shift ;;
        *) shift ;;
    esac
done
echo "$out" >> "$FAKE_LOG"
case "$out" in *.o) [ -n "$FAKE_MODE_LOG" ] && ls -ld "$(dirname "$out")" | cut -c1-10 >> "$FAKE_MODE_LOG" ;; esac
[ -n "$FAIL_ON" ] && [ "${src#*$FAIL_ON}" != "$src" ] && { echo "fake compile error in $src" >&2; exit 1; }
if [ $shared = 1 ]; then
    [ ${#objs[@]} -gt 0 ] || { echo "fake link: no objects" >&2; exit 1; }
    for o in "${objs[@]}"; do [ -f "$o" ] || { echo "fake link: no such object: $o" >&2; exit 1; }; done
    echo "FAKE-SO objects=${#objs[@]}" > "$out"
    exit 0
fi
[ -n "$out" ] && : > "$out"
exit 0
'''
# Fake readelf reports the pinned installer ABI only for a library linked from fixture objects.
FAKE_READELF = r'''#!/bin/bash
f="${@: -1}"
grep -q '^FAKE-SO objects=[1-9]' "$f" 2>/dev/null || { echo "readelf: not an ELF file: $f" >&2; exit 1; }
echo "  1: 0000000000001000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_install_apk_with_manifest"
echo "  2: 0000000000002000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_apk_isolated_facts"
echo "  3: 0000000000003000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_install_apk_page_manifest"
echo "  4: 0000000000004000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_probe_page_apk"
echo "  5: 0000000000005000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_lock_page_generation_for_replacement"
echo "  6: 0000000000006000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_bind_apk_read_views"
echo "  7: 0000000000007000   16 FUNC    GLOBAL DEFAULT   12 oh_adapter_apk_sha256"
'''
# fake AOSP build/envsetup.sh (sourced by the dex2oat scripts): lunch records the script's LOGD and sets TARGET_PRODUCT;
# FAKE_*_FAIL make envsetup / lunch fail after printing a marker; FAKE_ENVSETUP_TRAP sets envsetup's own EXIT trap;
# FAKE_REASSIGN reassigns LOGD to another directory
FAKE_ENVSETUP = r'''echo "envsetup ran"
lunch() { echo "lunch $1 ran"; echo "LOGD=${LOGD:-}" >> "$FAKE_LOG"; [ -n "$FAKE_LUNCH_FAIL" ] && { echo "lunch broke"; return 1; }
          export TARGET_PRODUCT=oh_adapter; }
m() { :; }
[ -z "$FAKE_ENVSETUP_TRAP" ] || trap 'echo ENVSETUP_TRAP_RAN' EXIT
[ -z "$FAKE_REASSIGN" ] || { echo "LOGD_ORIG=$LOGD" >> "$FAKE_LOG"; LOGD="$FAKE_REASSIGN"; }
if [ -n "$FAKE_ENVSETUP_FAIL" ]; then echo "envsetup broke"; false; else true; fi
'''


def sandboxed(text, sb):
    """The script with every literal /tmp rewritten to the sandbox root (never the real /tmp)."""
    return re.sub(r"(?<![\w$}])/tmp\b", str(sb / "roottmp"), text)


def tree_copy(tree, sb):
    """The helper and the five scripts at their build/inner paths under sb, sandboxed."""
    for rel in (HELPER,) + SCRIPTS + ("build/inner/aosp_soong_env.sh", "build/inner/cr6_stage_host_header.sh",
                                      "build/inner/lib/find_patchelf.sh"):   # compile_dex2oat_device.sh sources it (T177)
        d = sb / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(sandboxed((tree / rel).read_text(), sb))
    return sb / "build/inner"


def bashes():
    """(label, bash): the bash on PATH, and a bash >= 4 (TEST_BASH, PATH, Homebrew; possibly the same one)."""
    out = [("default bash", shutil.which("bash") or "/bin/bash")]
    b4 = bash4()
    if b4:
        out.append(("bash>=4", b4))
    elif "SKIP helper part under bash >= 4: none found (TEST_BASH, PATH, Homebrew)" not in SKIPPED:
        SKIPPED.append("SKIP helper part under bash >= 4: none found (TEST_BASH, PATH, Homebrew)")
    return out


def bash4():
    for b in (os.environ.get("TEST_BASH"), shutil.which("bash"), "/opt/homebrew/bin/bash", "/usr/local/bin/bash"):
        v = hostreq.bash_major(b) if b and os.path.exists(b) else None
        if v is not None and v >= 4:
            return b
    return None


SKIPPED = []


def clean_env(**kw):
    env = {k: v for k, v in os.environ.items()
           if k not in ("TMPDIR", "ANDROID_DATA", "BASH_ENV", "ENV", "CDPATH") and not k.startswith("FAKE_")}
    env.update({k: str(v) for k, v in kw.items() if v is not None})
    return env


def helper_cases(res, tree):
    for label, bash in bashes():
        with tempfile.TemporaryDirectory() as td:
            sb = Path(td)
            inner = tree_copy(tree, sb)
            h = inner / "private_tmp.sh"
            tmpdir = sb / "tmpdir"
            tmpdir.mkdir()
            (sb / "roottmp").mkdir()

            def go(body, tmp=tmpdir, cwd=None):
                prog = 'source "%s"\n%s\n' % (h, body)
                return subprocess.run([bash, "-c", prog], capture_output=True, text=True, timeout=60,
                                      env=clean_env(TMPDIR=tmp), cwd=str(cwd or sb))

            def dirof(r):
                m = re.search(r"^DIR=(.*)$", r.stdout, re.M)
                return Path(m.group(1)) if m else None

            n = "HELPER [%s]" % label
            r = go('private_tmp_make t X\ntouch "$X/a"\necho "DIR=$X"\n%s | sed "s/^/MODE=/"' % (MODE_OF % "$X"))
            d = dirof(r)
            res["%s success: a fresh mode-700 t.XXXXXX directory under TMPDIR, removed at exit" % n] = \
                r.returncode == 0 and d is not None and d.parent == tmpdir and re.fullmatch(r"t\.\w{6}", d.name) is not None \
                and "MODE=drwx------" in r.stdout and not d.exists()
            # uutils mktemp collapses repeated separators in its returned path.
            r = go('set -e\n'
                   'mktemp() { local template="$2"; printf "TEMPLATE=%s\\n" "$template" >&2; '
                   'while [[ "$template" == *//* ]]; do '
                   'template="${template/\\/\\//\\/}"; done; command mktemp "$1" "$template"; }\n'
                   'private_tmp_make t X\necho "DIR=$X"', tmp=str(tmpdir) + "///")
            d = dirof(r)
            res["%s trailing TMPDIR slashes: a direct child, removed after success" % n] = (
                r.returncode == 0 and d is not None and d.parent == tmpdir
                and r.stderr == f"TEMPLATE={tmpdir}/t.XXXXXX\n"
                and re.fullmatch(r"t\.\w{6}", d.name) is not None and not d.exists()
            )
            # the failure inside a sourced file whose output is redirected (as envsetup.sh is): set -e ends the script
            # while that redirection is active
            (sb / "failing.sh").write_text("echo inner-output\nfalse\necho after-false\n")
            r = go('set -e\nprivate_tmp_make t X\necho "DIR=$X"\necho boom-in-log > "$X/step.log"\n'
                   'source "%s" > "$X/redirected.log" 2>&1\necho UNREACHED' % (sb / "failing.sh"))
            d = dirof(r)
            res["%s failure: the directory is kept, its path and log tails printed on the original stderr" % n] = \
                r.returncode == 1 and d is not None and d.is_dir() and KEPT in r.stderr and str(d) in r.stderr \
                and "boom-in-log" in r.stderr and "inner-output" in r.stderr and "UNREACHED" not in r.stdout
            # a syntax error in a sourced file with redirected output (envsetup.sh's case): bash runs the EXIT trap
            # with that redirection still active, so the report must go to the saved original stderr.  Bash 3.2 does
            # not even fail here (the build hosts' bash is 5): the bash >= 4 runs only.
            if label == "bash>=4":
                (sb / "syntax.sh").write_text("echo inner-output\nif then fi\n")
                r = go('set -e\nprivate_tmp_make t X\necho "DIR=$X"\necho boom-in-log > "$X/step.log"\n'
                       'source "%s" > "$X/redirected.log" 2>&1\necho UNREACHED' % (sb / "syntax.sh"))
                d = dirof(r)
                res["%s a syntax error in a redirected sourced file: kept, reported on the original stderr" % n] = \
                    r.returncode != 0 and d is not None and d.is_dir() and KEPT in r.stderr and str(d) in r.stderr \
                    and "boom-in-log" in r.stderr and "UNREACHED" not in r.stdout
            r = go('private_tmp_make t X\necho "DIR=$X"\nexit 3')
            d = dirof(r)
            res["%s exit 3: status kept, directory kept" % n] = r.returncode == 3 and d is not None and d.is_dir()
            r = go('trap \'echo EARLIER_TRAP; false\' EXIT\nprivate_tmp_make t X\necho "DIR=$X"\ntrue')
            d = dirof(r)
            res["%s an EXIT trap set before still runs; status 0 kept; directory removed" % n] = \
                r.returncode == 0 and "EARLIER_TRAP" in r.stdout and d is not None and not d.exists()
            # a chained trap sees the script's status in $?, and cannot change it with an exit of its own
            r = go('trap \'echo "PREV_SAW=$?"\' EXIT\nprivate_tmp_make t X\nexit 23')
            res["%s a chained EXIT trap sees the script's status (23) in $?" % n] = r.returncode == 23 and "PREV_SAW=23" in r.stdout
            r1 = go('trap \'exit "$?"\' EXIT\nprivate_tmp_make t X\nexit 23')
            r2 = go('trap \'exit 0\' EXIT\nprivate_tmp_make t X\nexit 23')
            res["%s a chained EXIT trap's own exit (\"$?\" / 0) keeps the script's status 23" % n] = r1.returncode == 23 and r2.returncode == 23
            if os.geteuid() != 0:   # root removes the read-only directory anyway
                r = go('private_tmp_make t X\necho "DIR=$X"\nmkdir "$X/ro"\ntouch "$X/ro/f"\nchmod 500 "$X/ro"\ntrue')
                d = dirof(r)
                res["%s a failed removal on success: a WARN naming the directory, status 0" % n] = \
                    r.returncode == 0 and d is not None and "WARN: private scratch not (fully) removed: %s" % d in r.stderr
                if d is not None and (d / "ro").exists():
                    (d / "ro").chmod(0o700)
            elif "SKIP failed-removal case: running as root" not in SKIPPED:
                SKIPPED.append("SKIP failed-removal case: running as root")
            r = go('private_tmp_make t X\necho "DIR=$X"\ntrap \'echo LATER_TRAP\' EXIT\nprivate_tmp_keep_trap\ntrue')
            d = dirof(r)
            res["%s an EXIT trap set later still runs after private_tmp_keep_trap; directory removed" % n] = \
                r.returncode == 0 and "LATER_TRAP" in r.stdout and d is not None and not d.exists()
            other = sb / "other-dir"
            other.mkdir()
            (other / "keep").write_text("x")
            r = go('private_tmp_make t X\necho "DIR=$X"\nX="%s"\ntrue' % other)
            d = dirof(r)
            res["%s the variable reassigned later: only the captured directory is removed" % n] = \
                r.returncode == 0 and d is not None and not d.exists() and (other / "keep").exists()
            (sb / "rel").mkdir()
            r = go('private_tmp_make t X\ncd /\necho "DIR=$X"', tmp="rel")
            d = dirof(r)
            res["%s relative TMPDIR: an absolute path under it, removed after a cd" % n] = \
                r.returncode == 0 and d is not None and d.is_absolute() and d.parent.resolve() == (sb / "rel").resolve() \
                and not d.exists()
            before = sorted(os.listdir(sb))
            r = go('private_tmp_make t X || { echo MAKE_FAILED; exit 4; }\necho "DIR=$X"', tmp=sb / "no-such-dir")
            res["%s a TMPDIR that cannot be used: an error, nothing made" % n] = \
                r.returncode == 4 and "MAKE_FAILED" in r.stdout and sorted(os.listdir(sb)) == before \
                and not list((sb / "roottmp").iterdir())


def installer_cases(res, tree):
    with tempfile.TemporaryDirectory() as td:
        sb = Path(td)
        inner = tree_copy(tree, sb)
        script = inner / "oh-service/compile_apk_installer.sh"
        oh, ad, fb = sb / "oh", sb / "adapter", sb / "fakebin"
        (oh / "out/wukong100").mkdir(parents=True)
        cb = oh / "prebuilts/clang/ohos/linux-x86_64/llvm/bin"
        cb.mkdir(parents=True)
        fb.mkdir()
        ad.mkdir()
        for p, body in ((cb / "clang", FAKE_CC), (cb / "clang++", FAKE_CC), (fb / "readelf", FAKE_READELF)):
            p.write_text(body)
            p.chmod(0o755)
        for name, tmpdir, fail_on in (("TMPDIR set", sb / "tmpdir", ""), ("no TMPDIR", None, ""),
                                      ("TMPDIR with a space", sb / "tmp dir", ""),
                                      ("TMPDIR set, a compile fails", sb / "tmpdir", "axml_parser")):
            root = tmpdir or sb / "roottmp"
            for d in (sb / "tmpdir", sb / "roottmp", sb / "tmp dir"):
                (d / "apk_installer_build").mkdir(parents=True, exist_ok=True)
                (d / "apk_installer_build/another-run.o").write_text("x")
            log, modes = sb / "fake.log", sb / "fake.mode"
            log.write_text("")
            modes.write_text("")
            so = ad / "out/app-bridge/libapk_installer.so"
            so.unlink(missing_ok=True)
            r = subprocess.run(["bash", str(script)], capture_output=True, text=True, timeout=120,
                               env=clean_env(BUILD_INNER_INVOKED=1, OH_ROOT=oh, ADAPTER_ROOT=ad, OH_PRODUCT_NAME="wukong100",
                                             FAKE_LOG=log, FAKE_MODE_LOG=modes, FAIL_ON=fail_on or None, TMPDIR=tmpdir,
                                             PATH=str(fb) + os.pathsep + os.environ.get("PATH", "")))
            outs = [l for l in log.read_text().splitlines() if l.endswith(".o")]
            dirs = {str(Path(o).parent) for o in outs}
            d = Path(dirs.pop()) if len(outs) >= 3 and len(dirs) == 1 else None
            decoys = all((x / "apk_installer_build/another-run.o").exists() for x in (sb / "tmpdir", sb / "roottmp", sb / "tmp dir"))
            fresh = d is not None and d.parent == root and re.fullmatch(r"apk_installer_build\.\w{6}", d.name) is not None
            mode_ok = set(modes.read_text().split()) == {"drwx------"}
            if fail_on:
                end = r.returncode == 1 and "failed to compile" in r.stdout and d is not None and d.is_dir() \
                    and KEPT in r.stderr and str(d) in r.stderr and "fake compile error" in r.stderr
                what = "kept and reported after the failure"
            else:
                end = r.returncode == 0 and d is not None and not d.exists() and "FAKE-SO objects=" in (so.read_text() if so.exists() else "")
                what = "gone after a successful run (link and ELF gates passed)"
            res["INSTALLER %s: objects in a fresh mode-700 apk_installer_build.XXXXXX under %s" % (
                name, "TMPDIR" if tmpdir else "the default root")] = fresh and mode_ok
            res["INSTALLER %s: another run's apk_installer_build untouched" % name] = decoys
            res["INSTALLER %s: the private directory is %s" % (name, what)] = end
            if not (fresh and mode_ok and decoys and end):
                print("INSTALLER", name, r.returncode, outs[:3], r.stdout[-500:], r.stderr[-700:])


def block(text):
    """The ANDROID_DATA block: from the `source .../private_tmp.sh` line to the next blank line."""
    lines = text.splitlines()
    k = next((i for i, l in enumerate(lines) if re.match(r"\s*source .*private_tmp\.sh", l)), None)
    if k is None:
        return None
    end = next((i for i in range(k, len(lines)) if not lines[i].strip()), len(lines))
    return "\n".join(lines[k:end])


def android_data_cases(res, tree, rel, label):
    with tempfile.TemporaryDirectory() as td:
        sb = Path(td)
        inner = tree_copy(tree, sb)
        b = block((inner.parent.parent / rel).read_text())
        if b is None:
            res["%s ANDROID_DATA block found" % label] = False
            return
        tmpdir = sb / "tmp dir"   # a valid TMPDIR with a space
        tmpdir.mkdir()
        (sb / "roottmp").mkdir()
        seen = []
        # the block finds private_tmp.sh next to the script: dirname of an empty BASH_SOURCE is ".", or $SCRIPT_DIR
        head = "set -e\nISA=arm64\nSCRIPT_DIR=\"%s\"\ncd \"%s\"\n" % (inner, inner)
        for name, tail in (("success", "true"), ("a later failure", "false"), ("a failing cache mkdir", None)):
            if tail is None:
                prog = head + "mkdir() { return 1; }\n%s\necho UNREACHED\n" % b
            else:
                prog = head + "%s\n[ -d \"$ANDROID_DATA/dalvik-cache/arm64\" ]\necho \"DIR=$ANDROID_DATA\"\n" \
                    "sh -c 'echo \"CHILD=$ANDROID_DATA\"'\n%s | sed 's/^/MODE=/'\n%s\n" % (b, MODE_OF % "$ANDROID_DATA", tail)
            r = subprocess.run(["bash", "-c", prog], capture_output=True, text=True, timeout=60, env=clean_env(TMPDIR=tmpdir))
            m = re.search(r"^DIR=(.*)$", r.stdout, re.M) or re.search(re.escape(KEPT) + r" \(exit \d+\): (.*) \(\$ANDROID_DATA\)", r.stderr)
            child = re.search(r"^CHILD=(.*)$", r.stdout, re.M)
            mode = re.search(r"^MODE=(\S+)$", r.stdout, re.M)
            d = Path(m.group(1)) if m else None
            stray = [x.name for x in sb.iterdir() if x.name not in ("tmp dir", "roottmp", "build")]
            if tail is None:
                ok = r.returncode != 0 and "UNREACHED" not in r.stdout and d is not None and d.parent == tmpdir \
                    and d.is_dir() and KEPT in r.stderr
                res["%s %s: the directory is kept and reported" % (label, name)] = ok
            else:
                seen.append(str(d))
                res["%s %s: ANDROID_DATA is a fresh mode-700 directory under TMPDIR, exported" % (label, name)] = \
                    d is not None and d.parent == tmpdir and bool(mode) and mode.group(1) == "drwx------" and \
                    bool(child) and child.group(1) == str(d) and not stray
                ok = (r.returncode == 0 and d is not None and not d.exists()) if tail == "true" else \
                    (r.returncode == 1 and d is not None and d.is_dir() and KEPT in r.stderr and str(d) in r.stderr)
                res["%s %s: ANDROID_DATA is %s" % (label, name, "gone after exit" if tail == "true" else "kept and reported")] = ok
            if not ok or stray:
                print(label, name, r.returncode, stray, r.stdout[-400:], r.stderr[-400:])
        res["%s two runs get different directories" % label] = len(set(seen)) == 2


def dex2oat_cases(res, tree, rel, label):
    bash = bash4()
    if bash is None:
        if "SKIP dex2oat part: no bash >= 4 (TEST_BASH, PATH, Homebrew)" not in SKIPPED:
            SKIPPED.append("SKIP dex2oat part: no bash >= 4 (TEST_BASH, PATH, Homebrew)")
        return
    with tempfile.TemporaryDirectory() as td:
        sb = Path(td)
        inner = tree_copy(tree, sb)
        script = sb / rel
        (sb / "aosp/build").mkdir(parents=True)
        (sb / "aosp/build/envsetup.sh").write_text(FAKE_ENVSETUP)
        # [CR-6] compile_dex2oat_host.sh now runs the read-only host-header guard before Soong (it derives
        # ADAPTER_ROOT from its own tree = sb). Give it a matching adapter-source + staged oh_probe.h so the
        # guard PASSES and these private_tmp cases reach envsetup/lunch again instead of failing closed.
        _oh = "/* CR-6 oh_probe.h private_tmp fixture */\n"
        for _hp in (sb / "src/framework/app-bridge/liblog-hilog/include/log/oh_probe.h",
                    sb / "aosp/system/logging/liblog/include/log/oh_probe.h"):
            _hp.parent.mkdir(parents=True, exist_ok=True)
            _hp.write_text(_oh)
        reached_envsetup = False
        (sb / "reltmp").mkdir()
        victim = sb / "victim.txt"
        other = sb / "other-logs"
        for name, tmpdir, extra in (("success", sb / "tmpdir", {}), ("no TMPDIR", None, {}), ("relative TMPDIR", "reltmp", {}),
                                    ("envsetup sets its own EXIT trap", sb / "tmpdir", {"FAKE_ENVSETUP_TRAP": 1}),
                                    ("envsetup reassigns LOGD", sb / "tmpdir", {"FAKE_REASSIGN": other}),
                                    ("envsetup sets its own EXIT trap, lunch fails", sb / "tmpdir",
                                     {"FAKE_ENVSETUP_TRAP": 1, "FAKE_LUNCH_FAIL": 1}),
                                    ("lunch fails", sb / "tmpdir", {"FAKE_LUNCH_FAIL": 1}),
                                    ("envsetup fails", sb / "tmpdir", {"FAKE_ENVSETUP_FAIL": 1})):
            victim.write_text("victim\n")
            other.mkdir(exist_ok=True)
            (other / "theirs.log").write_text("theirs\n")
            for d in (sb / "tmpdir", sb / "roottmp"):
                d.mkdir(exist_ok=True)
                for n in OLD_LOGS:
                    if (d / n).is_symlink() or (d / n).exists():
                        (d / n).unlink()
                    (d / n).symlink_to(victim)
            log = sb / "fake.log"
            log.write_text("")
            r = subprocess.run([bash, str(script), "--dry-run"], capture_output=True, text=True, timeout=60, cwd=str(sb),
                               env=clean_env(BUILD_INNER_INVOKED=1, AOSP_ROOT=sb / "aosp", FAKE_LOG=log, TMPDIR=tmpdir, **extra))
            facts = log.read_text()
            m = re.search(r"^LOGD_ORIG=(.*)$", facts, re.M) or re.search(r"^LOGD=(.+)$", facts, re.M) or \
                re.search(re.escape(KEPT) + r" \(exit \d+\): (.*) \(\$LOGD\)", r.stderr)
            d = Path(m.group(1)) if m else None
            root = (sb / tmpdir if isinstance(tmpdir, str) else tmpdir) or sb / "roottmp"
            fresh = d is not None and d.parent.resolve() == root.resolve() and d.name.startswith("dex2oat_")
            if "FAKE_LUNCH_FAIL" in extra or "FAKE_ENVSETUP_FAIL" in extra:
                marker = "lunch broke" if "FAKE_LUNCH_FAIL" in extra else "envsetup broke"
                ok = r.returncode == 1 and fresh and d.is_dir() and KEPT in r.stderr and marker in r.stderr
                if "FAKE_ENVSETUP_TRAP" in extra:
                    ok = ok and "ENVSETUP_TRAP_RAN" in r.stdout + r.stderr
                what = "kept, reported with the failing step's log"
            else:
                ok = r.returncode == 0 and fresh and not d.exists()
                what = "gone after exit"
                if "FAKE_ENVSETUP_TRAP" in extra:
                    ok = ok and "ENVSETUP_TRAP_RAN" in r.stdout + r.stderr
                if "FAKE_REASSIGN" in extra:
                    ok = ok and (other / "theirs.log").exists()
            res["%s %s: the logs' private directory is %s" % (label, name, what)] = ok
            res["%s %s: a symlink planted at an old /tmp log name is not followed" % (label, name)] = victim.read_text() == "victim\n"
            if name == "success" and "LOGD=" in facts:
                reached_envsetup = True   # [CR-6] lunch (from the fake envsetup) ran -> the guard let it through
            if not ok:
                print(label, name, r.returncode, d, r.stdout[-500:], r.stderr[-500:])
        if label == "DEX2OAT_HOST":
            # [CR-6] explicit: with a matching staged header the guard must NOT block; the private_tmp
            # cases above are only meaningful because execution reached envsetup/lunch past the guard.
            res["DEX2OAT_HOST reaches envsetup past the CR-6 host-header guard"] = reached_envsetup


def source_cases(res, tree):
    bad = []
    for p in sorted((tree / "build/inner").rglob("*.sh")):
        for n, l in enumerate(p.read_text(errors="replace").splitlines(), 1):
            s = l.split("#", 1)[0]
            if re.search(r"rm\s+-[a-z]*r[a-z]*f?[a-z]*\s+[\"']?/tmp/", s) or re.search(r"/tmp/[\w.-]*\$\$", s) or \
                    re.search(r"(^|[\s;])(export\s+)?\w+=[\"']?/tmp/[\w.-]+[\"']?(\s|;|$)", s) or \
                    re.search(r">>?\s*[\"']?/tmp/[\w.-]+", s):
                bad.append("%s:%d: %s" % (p.relative_to(tree), n, l.strip()))
    for b in bad:
        print("SOURCE", b)
    res["SOURCE no build/inner script rm -rf's a literal /tmp path, assigns a fixed /tmp path, writes to one or uses a /tmp/<name>_$$ path"] = not bad
    wrong = []
    for rel in SCRIPTS:
        code = "\n".join(l.split("#", 1)[0] for l in (tree / rel).read_text().splitlines())
        if len(re.findall(r"^\s*source .*private_tmp\.sh", code, re.M)) != 1 or len(re.findall(r"\bprivate_tmp_make\b", code)) != 1 \
                or re.search(r"\btrap\b.*\bEXIT\b", code) or "mktemp" in code:
            wrong.append(rel)
    for w in wrong:
        print("SOURCE helper use", w)
    res["SOURCE each script takes its directory from private_tmp.sh once and sets no EXIT trap or mktemp of its own"] = not wrong


def run(tree):
    res = {}
    helper_cases(res, tree)
    installer_cases(res, tree)
    android_data_cases(res, tree, GEN, "GEN_BOOT_IMAGE")
    android_data_cases(res, tree, AOT, "AOT_PRECOMPILE")
    dex2oat_cases(res, tree, D2H, "DEX2OAT_HOST")
    dex2oat_cases(res, tree, D2D, "DEX2OAT_DEVICE")
    source_cases(res, tree)
    return res


H0 = "HELPER [default bash] "
# (name, file, pattern, replacement, the case that must fail)
MUTATIONS = [
    ("helper: trailing TMPDIR slashes kept", HELPER,
     '    while [ "${base%/}" != "$base" ]; do base="${base%/}"; done\n', "",
     H0 + "trailing TMPDIR slashes: a direct child, removed after success"),
    ("helper: removed on failure too", HELPER, '    if [ "$rc" -eq 0 ]; then\n', "    if true; then\n",
     H0 + "failure: the directory is kept, its path and log tails printed on the original stderr"),
    ("helper: the report on the redirected stderr", HELPER, "        } >&199 2>&1\n", "        } >&2\n",
     "HELPER [bash>=4] a syntax error in a redirected sourced file: kept, reported on the original stderr"),
    ("helper: a relative TMPDIR kept relative", HELPER, '    case "$base" in /*) ;; *) base="$PWD/$base" ;; esac\n', "",
     H0 + "relative TMPDIR: an absolute path under it, removed after a cd"),
    ("helper: the cleanup follows the variable", HELPER, '! rm -rf -- "$_NH_PRIVATE_TMP"; then',
     '! eval "rm -rf -- \\"\\$$_NH_PRIVATE_TMP_VAR\\""; then',
     H0 + "the variable reassigned later: only the captured directory is removed"),
    ("helper: an earlier EXIT trap dropped", HELPER,
     '    _nh_read_exit_trap\n    [ -z "$_nh_exit_cmd" ] || _NH_CHAINED_EXIT_TRAPS+=("$_nh_exit_cmd")\n    trap _nh_private_tmp_exit EXIT\n}\n\nprivate_tmp_keep_trap',
     '    trap _nh_private_tmp_exit EXIT\n}\n\nprivate_tmp_keep_trap',
     H0 + "an EXIT trap set before still runs; status 0 kept; directory removed"),
    ("helper: chained traps run without the script's status", HELPER, '        ( (exit "$rc"); eval "${_NH_CHAINED_EXIT_TRAPS[$i]}" )',
     '        ( eval "${_NH_CHAINED_EXIT_TRAPS[$i]}" )', H0 + "a chained EXIT trap sees the script's status (23) in $?"),
    ("helper: chained traps run in the script's own shell", HELPER, '        ( (exit "$rc"); eval "${_NH_CHAINED_EXIT_TRAPS[$i]}" )',
     '        (exit "$rc"); eval "${_NH_CHAINED_EXIT_TRAPS[$i]}"', H0 + "a chained EXIT trap's own exit (\"$?\" / 0) keeps the script's status 23"),
    ("helper: a failed removal is silent", HELPER, '                    echo "WARN: private scratch not (fully) removed: $_NH_PRIVATE_TMP" >&199\n', "                    :\n",
     H0 + "a failed removal on success: a WARN naming the directory, status 0"),
    ("helper: private_tmp_keep_trap does nothing", HELPER, '    if [ "$_nh_exit_cmd" != "_nh_private_tmp_exit" ]; then',
     '    if false; then', H0 + "an EXIT trap set later still runs after private_tmp_keep_trap; directory removed"),
    ("installer: the fixed shared directory back", INST,
     "private_tmp_make apk_installer_build TMP || exit 1", "TMP=/tmp/apk_installer_build; rm -rf $TMP && mkdir -p $TMP",
     "INSTALLER no TMPDIR: another run's apk_installer_build untouched"),
    ("installer: mktemp without cleanup", INST,
     "private_tmp_make apk_installer_build TMP || exit 1", 'TMP=$(mktemp -d "${TMPDIR:-/tmp}/apk_installer_build.XXXXXX")',
     "INSTALLER TMPDIR set: the private directory is gone after a successful run (link and ELF gates passed)"),
    ("installer: object paths unquoted", INST, '-c -o "$TMP/$name.o" $src 2>"$TMP/$name.err"; then', '-c -o $TMP/$name.o $src 2>$TMP/$name.err; then',
     "INSTALLER TMPDIR with a space: the private directory is gone after a successful run (link and ELF gates passed)"),
    ("installer: link objects unquoted", INST, '"${OBJ[@]}"', "${OBJ[@]}",
     "INSTALLER TMPDIR with a space: the private directory is gone after a successful run (link and ELF gates passed)"),
    ("installer: link without objects", INST, '-shared -fPIC "${OBJ[@]}" $LIBS', "-shared -fPIC $LIBS",
     "INSTALLER TMPDIR set: the private directory is gone after a successful run (link and ELF gates passed)"),
    ("gen_boot_image: the pid-named directory back", GEN, "private_tmp_make dex2oat_data ANDROID_DATA\n",
     "ANDROID_DATA=/tmp/dex2oat_data_$$\n",
     "GEN_BOOT_IMAGE success: ANDROID_DATA is a fresh mode-700 directory under TMPDIR, exported"),
    ("gen_boot_image: ANDROID_DATA not exported", GEN, "export ANDROID_DATA\nmkdir", "mkdir",
     "GEN_BOOT_IMAGE success: ANDROID_DATA is a fresh mode-700 directory under TMPDIR, exported"),
    ("gen_boot_image: the cache path unquoted", GEN, 'mkdir -p "$ANDROID_DATA/dalvik-cache/arm64"', "mkdir -p $ANDROID_DATA/dalvik-cache/arm64",
     "GEN_BOOT_IMAGE success: ANDROID_DATA is a fresh mode-700 directory under TMPDIR, exported"),
    ("aot_precompile: the pid-named directory back", AOT, "private_tmp_make aot_data ANDROID_DATA\n",
     'ANDROID_DATA="/tmp/aot_data_$$"\n',
     "AOT_PRECOMPILE success: ANDROID_DATA is a fresh mode-700 directory under TMPDIR, exported"),
    ("dex2oat_host: the fixed /tmp logs back", D2H,
     'source build/envsetup.sh > "$LOGD/envsetup.log" 2>&1\n', 'source build/envsetup.sh > /tmp/envsetup.log 2>&1\n',
     "DEX2OAT_HOST success: a symlink planted at an old /tmp log name is not followed"),
    ("dex2oat_host: envsetup's EXIT trap not chained", D2H,
     'source build/envsetup.sh > "$LOGD/envsetup.log" 2>&1\nprivate_tmp_keep_trap\n', 'source build/envsetup.sh > "$LOGD/envsetup.log" 2>&1\n',
     "DEX2OAT_HOST envsetup sets its own EXIT trap, lunch fails: the logs' private directory is kept, reported with the failing step's log"),
    ("dex2oat_device: the fixed /tmp logs back", D2D,
     'lunch "$LUNCH_TARGET" > "$LOGD/lunch.log" 2>&1 ||', 'lunch "$LUNCH_TARGET" > /tmp/lunch_dev.log 2>&1 ||',
     "DEX2OAT_DEVICE success: a symlink planted at an old /tmp log name is not followed"),
]


def mutant_tree(td, f, a, b):
    t = td / "mt"
    shutil.copytree(ROOT / "build", t / "build")
    p = t / f
    p.write_text(p.read_text().replace(a, b, 1))
    return t


def main():
    res = run(ROOT)
    fails = [k for k, v in res.items() if not v]
    for k, v in res.items():
        print("%s  %s" % ("PASS" if v else "FAIL", k))
    print("passed=%d failed=%d" % (len(res) - len(fails), len(fails)))
    rc = 1 if fails or not res else 0
    if "--selftest-mutations" in sys.argv and rc == 0:
        bad = [(n, (ROOT / f).read_text().count(a)) for n, f, a, b, c in MUTATIONS if (ROOT / f).read_text().count(a) != 1]
        for n, c in bad:
            print("MUTATION BADPAT %s (matches %d, must be exactly 1)" % (n, c))
        unknown = [c for n, f, a, b, c in MUTATIONS if c not in res]
        for c in unknown:
            print("MUTATION UNKNOWN CASE %s" % c)
        survived = 0
        for n, f, a, b, c in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                r = run(mutant_tree(Path(td), f, a, b))
            killed = r.get(c) is False
            print("MUTATION %s %s (case: %s)" % ("KILLED  " if killed else "SURVIVED", n, c))
            survived += 0 if killed else 1
        print("MUTATIONS total=%d survived=%d" % (len(MUTATIONS), survived))
        rc = 1 if bad or unknown or survived else 0
    for s in SKIPPED:
        print(s)
    print("host_build_private_tmp_test: %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
