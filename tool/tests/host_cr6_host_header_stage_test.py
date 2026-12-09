#!/usr/bin/env python3
"""CR-6: before a host dex2oat build, build/inner/cr6_stage_host_header.sh must verify
(read-only) that the oh_probe.h already staged in the AOSP tree matches the adapter source,
and refuse fail-closed otherwise, so the host build can never compile a stale staged header
that re-references oh_adapter_probe_on. build_dex2oat.sh AND compile_dex2oat_host.sh must run
this guard BEFORE compiling.

Platform-independent (bash). --selftest-mutations applies MUTATIONS one at a time to a copy of
the guard, build_dex2oat.sh, or compile_dex2oat_host.sh; each must make this test fail."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile


class _Timeout:
    """Stand-in result when a guard/build run exceeds its timeout (e.g. a mutant that lets
    the guard block on a FIFO). Scenarios see a non-zero rc and no output, so they fail (KILL)."""
    returncode = 124
    stdout = ''
    stderr = 'TIMEOUT'


def _run(argv, env, timeout=30):
    try:
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return _Timeout()


REPO = Path(__file__).resolve().parents[2]
INNER = REPO / 'build' / 'inner' / 'cr6_stage_host_header.sh'
DRIVER = REPO / 'build' / 'build_dex2oat.sh'
COMPILE = REPO / 'build' / 'inner' / 'compile_dex2oat_host.sh'
SOONG_ENV = REPO / 'build' / 'inner' / 'aosp_soong_env.sh'
PRIVATE_TMP = REPO / 'build' / 'inner' / 'private_tmp.sh'
APPLY = REPO / 'build' / 'inner' / 'apply_aosp_native_patches.sh'
CONFIG = REPO / 'build' / 'config.sh'
SRC_HEADER = REPO / 'src' / 'framework' / 'app-bridge' / 'liblog-hilog' / 'include' / 'log' / 'oh_probe.h'
SRC_REL = 'src/framework/app-bridge/liblog-hilog/include/log/oh_probe.h'
DST_SUBPATH = 'system/logging/liblog/include/log/oh_probe.h'
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it
import hostreq  # noqa: E402
# T194 (K37 C522 r2): the anchors-only pass reads files only -- it never needs bash >= 4, so it never skips for it.
# Read from the environment, not from mutanchors: without the module the run then fails where it uses it (rule-18).
ANCHORS_ONLY = '--selftest-mutations' in sys.argv and os.environ.get('NH_MUT_ANCHORS_ONLY') == '1'
BASH = None if ANCHORS_ONLY else hostreq.bash4_first_on_path('host_cr6_host_header_stage_test.py',
                                                             'build/config.sh uses declare -A')   # T141
CLANG = shutil.which('clang') or shutil.which('cc')
SRC_BYTES = SRC_HEADER.read_bytes()


def run_device(driver, aosp_root, adapter_env, marker):
    """Drive build_dex2oat.sh --target=device with a stub apply + stub device compile that records
    the ADAPTER_ROOT it ran with, to prove the device Phase-0 honors the configured ADAPTER_ROOT."""
    root = aosp_root.parent / 'drv'
    (root / 'build' / 'inner').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(driver, root / 'build' / 'build_dex2oat.sh')
    shutil.copyfile(CONFIG, root / 'build' / 'config.sh')
    # stub apply: Phase-0's apply_aosp_art_patches becomes a no-op (no real AOSP needed)
    (root / 'build' / 'inner' / 'apply_aosp_native_patches.sh').write_text('apply_aosp_art_patches() { :; }\n')
    (root / 'build' / 'inner' / 'compile_dex2oat_device.sh').write_text(
        '#!/bin/bash\nif [ "${BUILD_INNER_INVOKED}" != "1" ]; then exit 2; fi\n'
        'printf "%s" "${ADAPTER_ROOT:-UNSET}" > "$CR6_DEV_MARKER"\nexit 0\n')
    env = dict(os.environ)
    env['AOSP_ROOT'] = str(aosp_root)
    env['CR6_DEV_MARKER'] = str(marker)
    env.pop('ADAPTER_ROOT', None)
    if adapter_env is not None:
        env['ADAPTER_ROOT'] = str(adapter_env)
    return _run([BASH, str(root / 'build' / 'build_dex2oat.sh'), '--target=device'], env, timeout=30)


def run_guard(inner, adapter_root, aosp_root, *, invoked=True, dry_run=False, bash_env=None):
    env = dict(os.environ)
    if invoked:
        env['BUILD_INNER_INVOKED'] = '1'
    else:
        env.pop('BUILD_INNER_INVOKED', None)
    env['ADAPTER_ROOT'] = str(adapter_root)
    env['AOSP_ROOT'] = str(aosp_root)
    env['DRY_RUN'] = '1' if dry_run else '0'
    if bash_env:
        env['BASH_ENV'] = str(bash_env)
    return _run([BASH, str(inner)], env)


def make_aosp(tmp, *, staged, envsetup=True, name='aosp'):
    aosp = tmp / name
    if envsetup:
        (aosp / 'build').mkdir(parents=True, exist_ok=True)
        # when sourced (only the real compile reaches it, after the guard), record that Soong prep
        # was reached by touching CR6_ENVSETUP_SENTINEL; the guard scenarios never source this.
        (aosp / 'build' / 'envsetup.sh').write_text('touch "${CR6_ENVSETUP_SENTINEL:-/dev/null}" 2>/dev/null || true\n')
    dst = aosp / DST_SUBPATH
    dst.parent.mkdir(parents=True, exist_ok=True)
    if staged is not None:
        dst.write_bytes(staged if isinstance(staged, bytes) else staged.encode())
    return aosp, dst


def make_adapter(tmp):
    adapter = tmp / 'adapter'
    (adapter / Path(SRC_REL).parent).mkdir(parents=True, exist_ok=True)
    (adapter / SRC_REL).write_bytes(SRC_BYTES)
    return adapter


STUB_COMPILE = ('#!/bin/bash\n'
                'if [ "${BUILD_INNER_INVOKED}" != "1" ]; then exit 2; fi\n'
                ': "${CR6_TEST_MARKER:?}"\n'
                'echo STUB-COMPILE-RAN > "$CR6_TEST_MARKER"\n'
                'exit 0\n')


def run_driver(driver, inner, adapter_root, aosp_root, marker):
    root = aosp_root.parent / 'drv'
    (root / 'build' / 'inner').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(driver, root / 'build' / 'build_dex2oat.sh')
    shutil.copyfile(CONFIG, root / 'build' / 'config.sh')
    shutil.copyfile(inner, root / 'build' / 'inner' / 'cr6_stage_host_header.sh')
    (root / 'build' / 'inner' / 'compile_dex2oat_host.sh').write_text(STUB_COMPILE)
    (root / Path(SRC_REL).parent).mkdir(parents=True, exist_ok=True)
    (root / SRC_REL).write_bytes(SRC_BYTES)
    env = dict(os.environ)
    env['AOSP_ROOT'] = str(aosp_root)
    env['CR6_TEST_MARKER'] = str(marker)
    return _run([BASH, str(root / 'build' / 'build_dex2oat.sh'), '--target=host'], env, timeout=60)


def run_compile(compile_sh, aosp_root, *, with_guard, adapter_env=None):
    """Run the real compile_dex2oat_host.sh (guard present or absent) against a fake AOSP.
    adapter_env, if given, is exported as ADAPTER_ROOT to prove the guard IGNORES an inherited
    value and uses the script's own tree. Returns (result, sentinel): sentinel exists only if
    execution reached the Soong prep (cd + source build/envsetup.sh), i.e. the guard did NOT stop."""
    root = aosp_root.parent / 'cmp'
    (root / 'build' / 'inner').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(compile_sh, root / 'build' / 'inner' / 'compile_dex2oat_host.sh')
    shutil.copyfile(SOONG_ENV, root / 'build' / 'inner' / 'aosp_soong_env.sh')
    shutil.copyfile(PRIVATE_TMP, root / 'build' / 'inner' / 'private_tmp.sh')
    if with_guard:
        shutil.copyfile(INNER, root / 'build' / 'inner' / 'cr6_stage_host_header.sh')
    (root / Path(SRC_REL).parent).mkdir(parents=True, exist_ok=True)
    (root / SRC_REL).write_bytes(SRC_BYTES)
    sentinel = root / 'soong_prep_reached'
    env = dict(os.environ)
    env['BUILD_INNER_INVOKED'] = '1'
    env['AOSP_ROOT'] = str(aosp_root)
    env['DRY_RUN'] = '0'
    env['CR6_ENVSETUP_SENTINEL'] = str(sentinel)
    env.pop('ADAPTER_ROOT', None)
    if adapter_env is not None:
        env['ADAPTER_ROOT'] = str(adapter_env)
    r = _run([BASH, str(root / 'build' / 'inner' / 'compile_dex2oat_host.sh')], env, timeout=30)
    return r, sentinel


APPLY_HARNESS = '''set -u
run() {{ eval "$@"; }}
log_info() {{ :; }}; log_ok() {{ :; }}; log_warn() {{ :; }}; log_error() {{ echo "$*" >&2; }}
export ADAPTER_ROOT AOSP_ROOT DRY_RUN=0
source "{apply}"
apply_aosp_art_patches
'''


def run_apply_art(apply_sh, adapter_root, aosp_root):
    env = dict(os.environ)
    env['ADAPTER_ROOT'] = str(adapter_root)
    env['AOSP_ROOT'] = str(aosp_root)
    return _run([BASH, '-c', APPLY_HARNESS.format(apply=apply_sh)], env, timeout=30)


def check(inner, driver, compile_sh, apply_sh, oh_probe_h, stop_on_first=False):
    fails = []

    def scenario(fn):
        with tempfile.TemporaryDirectory() as d:
            fn(Path(d))

    # --- read-only guard scenarios ---
    def g_match(tmp):
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES)
        r = run_guard(inner, make_adapter(tmp), aosp)
        if r.returncode != 0 or 'matches' not in r.stdout:
            fails.append('matching staged header not accepted (rc=%d)' % r.returncode)

    def g_differ(tmp):
        aosp, dst = make_aosp(tmp, staged='/* STALE differs */\n')
        r = run_guard(inner, make_adapter(tmp), aosp)
        if r.returncode != 1 or dst.read_text() != '/* STALE differs */\n':
            fails.append('differing staged header not refused (rc=%d)' % r.returncode)

    def g_missing(tmp):
        aosp, dst = make_aosp(tmp, staged=None)
        r = run_guard(inner, make_adapter(tmp), aosp)
        if r.returncode != 1 or 'missing' not in (r.stderr + r.stdout):
            fails.append('missing staged header not refused (rc=%d)' % r.returncode)

    def g_unreadable(tmp):
        aosp, dst = make_aosp(tmp, staged='/* STALE */\n')
        os.chmod(dst, 0)
        try:
            r = run_guard(inner, make_adapter(tmp), aosp)
            if os.access(str(dst), os.R_OK):
                return  # running as root: 0-mode still readable
            if r.returncode != 1:
                fails.append('unreadable staged header treated as fresh (rc=%d)' % r.returncode)
        finally:
            os.chmod(dst, 0o644)

    def g_dryrun(tmp):
        aosp, dst = make_aosp(tmp, staged='/* STALE */\n')
        r = run_guard(inner, make_adapter(tmp), aosp, dry_run=True)
        if r.returncode != 0 or 'would refuse' not in (r.stderr + r.stdout):
            fails.append('dry-run mismatch should warn and exit 0 (rc=%d)' % r.returncode)

    def g_not_aosp(tmp):
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES, envsetup=False)
        r = run_guard(inner, make_adapter(tmp), aosp)
        if r.returncode != 1 or 'not an AOSP checkout' not in (r.stderr + r.stdout):
            fails.append('missing build/envsetup.sh not refused (rc=%d)' % r.returncode)

    def g_guard(tmp):
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES)
        r = run_guard(inner, make_adapter(tmp), aosp, invoked=False)
        if r.returncode != 2:
            fails.append('internal-helper guard did not refuse with exit 2 (rc=%d)' % r.returncode)

    def g_missing_src(tmp):
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES)
        r = run_guard(inner, tmp / 'empty-adapter', aosp)
        if r.returncode != 1 or 'adapter source' not in (r.stderr + r.stdout):
            fails.append('missing adapter source not caught (rc=%d)' % r.returncode)

    def g_fifo(tmp):  # a FIFO destination must be refused, never read/compared
        aosp, dst = make_aosp(tmp, staged=None)
        os.mkfifo(dst)
        try:
            r = run_guard(inner, make_adapter(tmp), aosp)
            if r.returncode != 1 or 'regular file' not in (r.stderr + r.stdout):
                fails.append('FIFO destination not refused as non-regular (rc=%d)' % r.returncode)
        finally:
            os.remove(dst)

    def g_cmp_hijack(tmp):  # an exported/BASH_ENV cmp function must NOT be used (command cmp)
        aosp, dst = make_aosp(tmp, staged='/* STALE differs */\n')
        be = tmp / 'bashenv.sh'
        be.write_text('cmp() { return 0; }\n')  # lies: claims every compare is identical
        r = run_guard(inner, make_adapter(tmp), aosp, bash_env=be)
        if r.returncode != 1:  # real `command cmp` still sees the difference -> refuse
            fails.append('a fake cmp function was trusted; differing header passed (rc=%d)' % r.returncode)

    def g_physical(tmp):  # AOSP_ROOT via a symlink -> messages/paths use the resolved physical tree
        real, dst = make_aosp(tmp, staged=None, name='realaosp')
        sl = tmp / 'sl'
        os.symlink(real, sl)
        r = run_guard(inner, make_adapter(tmp), sl)
        msg = r.stderr + r.stdout
        if r.returncode != 1 or '/sl/' in msg:  # physical path must not carry the symlink name
            fails.append('AOSP_ROOT symlink not resolved to its physical path (rc=%d)' % r.returncode)

    # --- ordering: build_dex2oat.sh host path runs the guard BEFORE compile ---
    def d_fresh_compiles(tmp):
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES)
        marker = tmp / 'marker'
        r = run_driver(driver, inner, make_adapter(tmp), aosp, marker)
        if r.returncode != 0 or not marker.exists():
            fails.append('fresh header: host build did not reach compile (rc=%d) %s' % (r.returncode, r.stderr[-200:]))

    def d_stale_refuses_before_compile(tmp):
        aosp, dst = make_aosp(tmp, staged='/* STALE */\n')
        marker = tmp / 'marker'
        r = run_driver(driver, inner, make_adapter(tmp), aosp, marker)
        if r.returncode == 0 or marker.exists():
            fails.append('stale header: guard did not block before compile (rc=%d, marker=%s)'
                         % (r.returncode, marker.exists()))

    # --- compile_dex2oat_host.sh must itself invoke the guard, before Soong (static) ---
    def c_compile_runs_guard_first(tmp):
        text = Path(compile_sh).read_text()
        gi = text.find('bash "$CR6_GUARD"')      # the actual guard invocation (not the CR6_GUARD= path)
        si = text.find('m "${TARGETS')           # the actual Soong `m` build command
        if gi < 0 or si < 0 or not (gi < si):
            fails.append('compile_dex2oat_host.sh does not invoke the guard before Soong (guard=%d soong=%d)' % (gi, si))

    def c_compile_helper_missing(tmp):  # a missing guard helper must stop the inner compile before Soong prep
        aosp, dst = make_aosp(tmp, staged=SRC_BYTES)
        r, sentinel = run_compile(compile_sh, aosp, with_guard=False)
        out = r.stderr + r.stdout
        if r.returncode == 0 or sentinel.exists() or 'guard missing' not in out:
            fails.append('missing guard helper did not fail closed before Soong (rc=%d, reached=%s)'
                         % (r.returncode, sentinel.exists()))

    def c_compile_guard_stale(tmp):  # the inner guard must actually REFUSE a stale staged header before Soong
        aosp, dst = make_aosp(tmp, staged='/* STALE */\n')     # helper present, but staged header is stale
        r, sentinel = run_compile(compile_sh, aosp, with_guard=True)
        out = r.stderr + r.stdout
        # not just non-zero: the specific refusal message AND no Soong-prep sentinel (pass-for-wrong-reason guard)
        if r.returncode == 0 or sentinel.exists() or 'differs' not in out:
            fails.append('inner guard did not refuse a stale header before Soong (rc=%d, reached=%s)'
                         % (r.returncode, sentinel.exists()))

    def c_compile_inherited_adapter(tmp):  # the guard uses the script's own tree, never an inherited ADAPTER_ROOT
        # script tree header = SRC_BYTES; staged + the inherited-adapter header = a matching STALE copy.
        # a guard that trusted the inherited ADAPTER_ROOT would compare STALE vs STALE and wrongly pass.
        stale = b'/* STALE inherited-match */\n'
        aosp, dst = make_aosp(tmp, staged=stale)
        other = tmp / 'other-adapter'
        (other / Path(SRC_REL).parent).mkdir(parents=True)
        (other / SRC_REL).write_bytes(stale)
        r, sentinel = run_compile(compile_sh, aosp, with_guard=True, adapter_env=other)
        out = r.stderr + r.stdout
        if r.returncode == 0 or sentinel.exists() or 'ignoring inherited ADAPTER_ROOT' not in out:
            fails.append('guard trusted an inherited ADAPTER_ROOT (rc=%d, reached=%s)' % (r.returncode, sentinel.exists()))

    def c_apply_space(tmp):  # device art-patch apply must survive a space in the path (quoted cd)
        base = tmp / 'a a'                       # <-- space
        art = base / 'aosp' / 'art'
        art.mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(art)], check=True)
        subprocess.run(['git', '-C', str(art), 'config', 'user.email', 'a@nh'], check=True)
        subprocess.run(['git', '-C', str(art), 'config', 'user.name', 'a'], check=True)
        (art / 'x.txt').write_text('old\n')
        subprocess.run(['git', '-C', str(art), 'add', 'x.txt'], check=True)
        subprocess.run(['git', '-C', str(art), 'commit', '-qm', 'base'], check=True)
        (art / 'x.txt').write_text('new\n')
        diff = subprocess.run(['git', '-C', str(art), 'diff', 'x.txt'], capture_output=True, text=True).stdout
        subprocess.run(['git', '-C', str(art), 'checkout', '-q', 'x.txt'], check=True)
        adapter = tmp / 'adapter'
        pdir = adapter / 'src' / 'aosp_patches' / 'art'
        pdir.mkdir(parents=True)
        (pdir / 'x.patch').write_text(diff)
        r = run_apply_art(apply_sh, adapter, base / 'aosp')
        if r.returncode != 0 or (art / 'x.txt').read_text() != 'new\n':   # applied AND the harness succeeded
            fails.append('art patch not applied through a space-in-path (rc=%d) %s' % (r.returncode, r.stderr[-200:]))

    def d_device_adapter_root(tmp):  # the device Phase-0 must honor the configured (inherited) ADAPTER_ROOT
        aosp, _ = make_aosp(tmp, staged=SRC_BYTES)
        marker = tmp / 'dev_adapter'
        r = run_device(driver, aosp, tmp / 'product-patches', marker)
        got = marker.read_text() if marker.exists() else '(no marker)'
        if r.returncode != 0 or got != str(tmp / 'product-patches'):   # not forced to the script's own tree
            fails.append('device build did not honor the configured ADAPTER_ROOT (rc=%d, got=%s)' % (r.returncode, got))

    def g_oh_probe_hostnoop(tmp):  # the REAL oh_probe.h: host expansion calls no device symbol; device keeps it
        if not CLANG:
            return  # no C compiler on this host -> skip (covered elsewhere / on build hosts)
        inc = tmp / 'inc'
        (inc / 'android').mkdir(parents=True); (inc / 'sys').mkdir(parents=True); (inc / 'log').mkdir(parents=True)
        (inc / 'android' / 'log.h').write_text(
            '#pragma once\n#include <stdarg.h>\n#include <stddef.h>\n#define LOG_ID_MAIN 0\n#define ANDROID_LOG_DEBUG 3\n'
            'struct __android_log_message{size_t a;int b;int c;const char*d;const char*e;unsigned f;const char*g;};\n'
            'void __android_log_write_log_message(struct __android_log_message*);\n')
        (inc / 'sys' / 'cdefs.h').write_text('#pragma once\n#define __BEGIN_DECLS\n#define __END_DECLS\n')
        (inc / 'log' / 'oh_probe.h').write_bytes(Path(oh_probe_h).read_bytes())
        tu = tmp / 'tu.c'
        tu.write_text('#include <log/oh_probe.h>\nint e; int gettid(void);\nvoid f(void){ OH_PROBE("x %d", e); }\n')

        def pp(defs):
            return _run([CLANG, '-E', '-P', *defs, '-I', str(inc), '-x', 'c', str(tu)], dict(os.environ), timeout=20)
        host = pp([]).stdout
        dev = pp(['-D__ANDROID__']).stdout
        # a CALL is `oh_adapter_probe_on()`; the extern decl is `oh_adapter_probe_on(void)`, so only calls match.
        if 'oh_adapter_probe_on()' in host:
            fails.append('host OH_PROBE expansion calls the on-device-only oh_adapter_probe_on()')
        if 'oh_adapter_probe_on()' not in dev:
            fails.append('device OH_PROBE expansion lost its oh_adapter_probe_on() body')

    for fn in (g_match, g_differ, g_missing, g_unreadable, g_dryrun, g_not_aosp, g_guard,
               g_missing_src, g_fifo, g_cmp_hijack, g_physical,
               d_fresh_compiles, d_stale_refuses_before_compile, c_compile_runs_guard_first,
               c_compile_helper_missing, c_compile_guard_stale, c_compile_inherited_adapter, c_apply_space,
               d_device_adapter_root, g_oh_probe_hostnoop):
        scenario(fn)
        if stop_on_first and fails:  # a mutant is KILLED the moment any scenario fails
            break
    return fails


# (name, which_file, find, replace); each find occurs once in its file and must KILL the test.
MUTATIONS = [
    ('differ treated as match', 'inner',
     '1) refuse "staged oh_probe.h at $DST differs from the adapter source" ;;', '1) exit 0 ;;'),
    ('missing treated as fresh', 'inner',
     'refuse "staged oh_probe.h is missing at $DST"', 'exit 0'),
    ('unreadable treated as fresh', 'inner',
     '*) refuse "staged oh_probe.h at $DST could not be read/compared (cmp rc $rc) — not treating it as fresh" ;;',
     '*) exit 0 ;;'),
    ('fifo destination not refused', 'inner',
     'refuse "staged oh_probe.h at $DST is not a regular file"', 'true'),
    ('cmp function trusted (no command/--)', 'inner',
     'command cmp -s -- "$SRC" "$DST" || rc=$?', 'cmp -s "$SRC" "$DST" || rc=$?'),
    ('AOSP_ROOT not resolved to physical', 'inner',
     'AOSP_PHYS="$(cd -P "$AOSP_ROOT" 2>/dev/null && pwd -P || true)"', 'AOSP_PHYS="$AOSP_ROOT"'),
    ('guard skipped in driver', 'driver',
     'bash "$SCRIPT_DIR/inner/cr6_stage_host_header.sh"', 'true'),
    ('guard after compile in driver', 'driver',
     '''BUILD_INNER_INVOKED=1 DRY_RUN="${DRY_RUN:-0}" ADAPTER_ROOT="$CR6_ADAPTER_ROOT" AOSP_ROOT="$AOSP_ROOT" \\
            bash "$SCRIPT_DIR/inner/cr6_stage_host_header.sh"
        # host build participates in the full-build gating used elsewhere
        export OH_FULL_BUILD_INVOKED=1
        log_info "Forwarding to compile_dex2oat_host.sh..."
        bash "$SCRIPT_DIR/inner/compile_dex2oat_host.sh" "${FORWARD_ARGS[@]}"''',
     '''export OH_FULL_BUILD_INVOKED=1
        log_info "Forwarding to compile_dex2oat_host.sh..."
        bash "$SCRIPT_DIR/inner/compile_dex2oat_host.sh" "${FORWARD_ARGS[@]}"
        BUILD_INNER_INVOKED=1 DRY_RUN="${DRY_RUN:-0}" ADAPTER_ROOT="$CR6_ADAPTER_ROOT" AOSP_ROOT="$AOSP_ROOT" \\
            bash "$SCRIPT_DIR/inner/cr6_stage_host_header.sh"'''),
    ('guard removed from compile', 'compile',
     'bash "$CR6_GUARD" || exit $?', 'true'),
    ('compile fail-open on missing helper', 'compile',
     'if [ ! -f "$CR6_GUARD" ]; then', 'if false; then'),
    ('inner guard call wrapped in if false', 'compile',
     '''BUILD_INNER_INVOKED=1 DRY_RUN="${DRY_RUN:-0}" ADAPTER_ROOT="$CR6_ADAPTER" \\
    AOSP_ROOT="$AOSP_ROOT" bash "$CR6_GUARD" || exit $?''',
     '''if false; then BUILD_INNER_INVOKED=1 DRY_RUN="${DRY_RUN:-0}" ADAPTER_ROOT="$CR6_ADAPTER" \\
    AOSP_ROOT="$AOSP_ROOT" bash "$CR6_GUARD" || exit $?; fi'''),
    ('compile trusts inherited ADAPTER_ROOT', 'compile',
     'ADAPTER_ROOT="$CR6_ADAPTER"', 'ADAPTER_ROOT="${ADAPTER_ROOT:-$CR6_ADAPTER}"'),
    ('host OH_PROBE reverts to device body', 'oh_probe',
     '(void)sizeof((__VA_ARGS__, 0));', 'if (oh_adapter_probe_on()) { oh_probe_emit(__VA_ARGS__); }'),
    ('device uses the script tree (global ADAPTER_ROOT override)', 'driver',
     'source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"',
     'ADAPTER_ROOT="$(cd -P "$SCRIPT_DIR/.." && pwd -P)"; source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"'),
    ('apply cd unquoted (space-in-path)', 'apply',
     'run "(cd \\"$ART_REPO\\" && git apply \\"$p\\")"', 'run "(cd $ART_REPO && git apply $p)"'),
]
NUM_SCENARIOS = 20


def mutation_texts():
    return {'inner': INNER.read_text(), 'driver': DRIVER.read_text(),
            'compile': COMPILE.read_text(), 'apply': APPLY.read_text(), 'oh_probe': SRC_HEADER.read_text()}


def main():
    for p in (INNER, DRIVER, COMPILE, SOONG_ENV, PRIVATE_TMP, APPLY, CONFIG, SRC_HEADER):
        assert p.is_file(), f'missing {p}'
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in texts[which], as below
        texts = mutation_texts()
        for name, which, a, b in MUTATIONS:
            mutanchors.check(name, texts[which], a)
        mutanchors.done(len(MUTATIONS))
    fails = check(INNER, DRIVER, COMPILE, APPLY, SRC_HEADER)
    for f in fails:
        print('FAIL', f)
    print('passed=%d failed=%d' % (NUM_SCENARIOS - len(fails), len(fails)))

    if '--selftest-mutations' in sys.argv:
        survived = 0
        texts = mutation_texts()
        for name, which, a, b in MUTATIONS:
            if texts[which].count(a) != 1:
                print('MUTATION BADPAT %s (%d)' % (name, texts[which].count(a)))
                survived += 1
                continue
            with tempfile.TemporaryDirectory() as d:
                paths = {}
                for key, fname in (('inner', 'cr6_stage_host_header.sh'), ('driver', 'build_dex2oat.sh'),
                                   ('compile', 'compile_dex2oat_host.sh'), ('apply', 'apply_aosp_native_patches.sh'), ('oh_probe', 'oh_probe.h')):
                    p = Path(d) / fname
                    p.write_text(texts[key] if key != which else texts[key].replace(a, b))
                    paths[key] = p
                f2 = check(paths['inner'], paths['driver'], paths['compile'], paths['apply'], paths['oh_probe'], stop_on_first=True)
                survived += 0 if f2 else 1
                print('MUTATION %s %s' % ('KILLED  ' if f2 else 'SURVIVED', name))
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived

    print('host_cr6_host_header_stage_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
