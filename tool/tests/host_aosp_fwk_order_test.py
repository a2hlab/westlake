#!/usr/bin/env python3
"""Host test of build/build_aosp_fwk.sh's target path order (2026-11-19, r9 build attempt 1; DeepSeek / Master #151).

The target path (`build_aosp_fwk.sh [--target=...] --no-boot-image`, what the integration builds call) used to compile
the adapter jar (compile_oh_adapter_framework.sh) before Phase A (compile_apex_module.sh) built the real APEX modules,
and Phase A ran only with mainline-stubs.jar selected.  Since R-ADP-074 A-1 (#140) the adapter jar's mainline classpath
needs framework-wifi's class jar, which only Phase A builds, so a fresh tree stopped with "[mainline-classpath] no
complete class jar".  The target path also had no compatcfg step, so wifi-compat-config.xml (not tracked in out/) was
never built by a default build.  Phase X (check_bcp_stub_xor.sh) reads every kBootClasspath jar, the adapter jar
included, so it must run after the adapter jar: S -> A -> adapter -> X.  T181 (2026-11-27, T46 clean-room build): the
target path had no res and no otacerts step either, so a default build (BUILD_ORDER step 10) never rebuilt the deployed
framework-res-package.jar and otacerts.zip; both are default targets now, and every --group must have a default-target
counterpart (the drift guard below).

1. Dry run (the real script, --dry-run, NO_APPLY=1: dispatch only logs; nothing is built, no AOSP source is touched):
   default targets: framework, bcp < S < A < adapter < X, compatcfg dispatched; --target=framework.jar: A < adapter <
   X, no S, no compatcfg; --target=mainline-stubs.jar,framework.jar: S < A < adapter < X, no compatcfg;
   --target=compatcfg: compatcfg only; --help lists compatcfg.  T181: the default targets dispatch compile_fw_res and
   compile_fw_otacerts, each once, after Phase X (so S < A < adapter < X is unchanged); --target=framework.jar,
   --target=compatcfg and --target=mainline-stubs.jar,framework.jar dispatch neither; --target=res: res only;
   --target=otacerts: otacerts only; --help lists both.  Drift guard: every group of the script's own GROUP_ORDER is
   covered by the default targets -- its GROUP_WRAPPER helper is dispatched, or, for the two groups whose target path
   calls the helpers the wrapper delegates to (TARGET_HELPERS), those helpers are; a group without a wrapper fails.
2. Behaviour: the real build_aosp_fwk.sh (not a dry run) in a fixture tree whose build helpers are stubs that log their
   order -- Phase A writes framework-wifi.jar, the adapter-jar stub fails like the real one ("[mainline-classpath] no
   complete class jar") unless Phase A ran first in this build, and writes a fresh adapter jar -- and whose Phase X is
   the REAL check_bcp_stub_xor.sh (fixture kBootClasspath of three jars, stand-in dexdump):
   - fresh tree, no adapter jar: the default build passes (X saw this run's jar), S < A < adapter, and res and
     otacerts ran (T181);
   - fresh tree, --target=res, Phase 0 not skipped (a stub apply_aosp_fwk_patches that logs): Phase 0 runs before
     compile_fw_res (T181: the patch set includes core/res dimens.xml.patch);
   - a stale adapter jar from an earlier build (a class duplicated in framework-wifi.jar): the default build passes,
     because X checks the jar this run wrote;
   - fresh tree, --target=framework.jar: passes, Phase A ran before the adapter jar, no S, no res, no otacerts;
   - the real checker alone REJECTS a missing adapter jar (shell exit 1 -- its internal status 4 is translated -- and
     "BCP jar(s) missing: oh-adapter-framework.jar") and a stale adapter jar (exit 1, duplicate class), and passes the
     fresh set (exit 0).
--selftest-mutations [OUTDIR]: each mutation must make the test fail (the X-before-adapter mutant fails the behaviour
cases).  With OUTDIR it also writes OUTDIR/mutants.jsonl in proc_check's mutant format (host_proc_check_lint_test.py's
convention: head from NH_MUT_HEAD, run id from NH_MUT_RUN_ID; an incomplete record and MUTANTS-RUN-START first, one
MUTANTS-BASELINE line, one MUTANT-RESULT line per mutant, MUTANTS-RUN-END, then the complete record), each mutant
anchored at the first line of build/build_aosp_fwk.sh it changes.
Needs bash >= 4 (build/config.sh uses declare -A): TEST_BASH, else bash on PATH; without it the test SKIPs (rc 77,
hostreq.py), and a TEST_BASH that is not bash >= 4 FAILS (T63).
Run: python3 tool/tests/host_aosp_fwk_order_test.py [--selftest-mutations [OUTDIR]]
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = 'build/build_aosp_fwk.sh'
BASH = os.environ.get('TEST_BASH') or shutil.which('bash')
XOR = 'build/inner/aosp_fwk/check_bcp_stub_xor.sh'
# the groups whose target path dispatches the helpers their --group wrapper delegates to, not the wrapper itself
# (compile_fw_framework.sh -> compile_aosp_framework.sh; compile_fw_mainline.sh -> Phase S + Phase A)
TARGET_HELPERS = {'framework': ['compile_aosp_framework'], 'mainline': ['compile_apex_stubs', 'compile_apex_module']}


def dispatched(root, *args):
    """the helper scripts the dry run would dispatch, in order (basename without .sh)"""
    env = dict(os.environ, NO_APPLY='1', ADAPTER_ROOT=str(root), AOSP_ROOT='/nonexistent-aosp', OH_ROOT='/nonexistent-oh')
    r = subprocess.run([BASH, str(root / SCRIPT), '--no-boot-image', '--dry-run'] + list(args), cwd=str(root), env=env,
                       capture_output=True, text=True, timeout=120)
    out = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + r.stderr)
    return r.returncode, [m.group(1) for m in re.finditer(r'\[DRY-RUN\] would: bash \S*/([\w-]+)\.sh', out)], out


def dry(root):
    fails = []
    rc, d, out = dispatched(root)
    if rc != 0:
        return ['FAIL default dry run rc %d: %s' % (rc, out.strip()[-300:])]

    def order(seq, what, *names):
        """names dispatched, each once, in this order"""
        missing = [n for n in names if seq.count(n) != 1]
        if missing:
            fails.append('FAIL %s: %s not dispatched exactly once: %s' % (what, missing, seq))
        elif [seq.index(n) for n in names] != sorted(seq.index(n) for n in names):
            fails.append('FAIL %s: want %s in this order, got %s' % (what, ' < '.join(names), seq))
    for first in ('compile_aosp_framework', 'compile_fw_bcp'):
        order(d, 'default targets', first, 'compile_apex_stubs', 'compile_apex_module', 'compile_oh_adapter_framework',
              'check_bcp_stub_xor')
    if 'compile_fw_compatconfig' not in d:
        fails.append('FAIL default targets: compile_fw_compatconfig not dispatched: %s' % d)
    for late in ('compile_fw_res', 'compile_fw_otacerts'):   # T181: once each, after Phase X
        order(d, 'default targets', 'check_bcp_stub_xor', late)
    fails.extend(drift(root, d))
    for t, want in (('res', 'compile_fw_res'), ('otacerts', 'compile_fw_otacerts')):
        rc, dt, out = dispatched(root, '--target=' + t)
        if rc != 0 or dt != [want]:
            fails.append('FAIL --target=%s: rc %d, dispatched %s (want [%s])' % (t, rc, dt, want))
    rc, d2, out = dispatched(root, '--target=compatcfg')
    if rc != 0 or d2 != ['compile_fw_compatconfig']:
        fails.append('FAIL --target=compatcfg: rc %d, dispatched %s' % (rc, d2))
    rc, d3, out = dispatched(root, '--target=framework.jar')
    if rc != 0:
        fails.append('FAIL --target=framework.jar: rc %d' % rc)
    order(d3, '--target=framework.jar', 'compile_aosp_framework', 'compile_apex_module', 'compile_oh_adapter_framework',
          'check_bcp_stub_xor')
    for absent in ('compile_apex_stubs', 'compile_fw_compatconfig', 'compile_fw_res', 'compile_fw_otacerts'):
        if absent in d3:
            fails.append('FAIL --target=framework.jar dispatches %s: %s' % (absent, d3))
    rc, d4, out = dispatched(root, '--target=mainline-stubs.jar,framework.jar')
    if rc != 0:
        fails.append('FAIL --target=mainline-stubs.jar,framework.jar: rc %d' % rc)
    order(d4, '--target=mainline-stubs.jar,framework.jar', 'compile_apex_stubs', 'compile_apex_module',
          'compile_oh_adapter_framework', 'check_bcp_stub_xor')
    for absent in ('compile_fw_compatconfig', 'compile_fw_res', 'compile_fw_otacerts'):
        if absent in d4:
            fails.append('FAIL --target=mainline-stubs.jar,framework.jar dispatches %s: %s' % (absent, d4))
    r = subprocess.run([BASH, str(root / SCRIPT), '--help'], cwd=str(root), capture_output=True, text=True,
                       env=dict(os.environ, ADAPTER_ROOT=str(root)))
    for t in ('compatcfg', 'res', 'otacerts'):
        if not re.search(r'(?m)^  %s$' % t, r.stdout):
            fails.append('FAIL --help does not list %s' % t)
    return fails


def drift(root, d):
    """every group of the script's GROUP_ORDER has a default-target counterpart among the dispatched helpers d"""
    s = (root / SCRIPT).read_text()
    m = re.search(r'(?m)^GROUP_ORDER="([^"]*)"', s)
    if not m:
        return ['FAIL drift guard: no GROUP_ORDER="..." in %s' % SCRIPT]
    wrapper = dict(re.findall(r'(?m)^\s*(?:GROUP_WRAPPER)?\[([\w-]+)\]="inner/aosp_fwk/([\w-]+)\.sh"', s))
    fails = []
    for g in m.group(1).split():
        if g not in wrapper and g not in TARGET_HELPERS:
            fails.append('FAIL drift guard: group %s has no GROUP_WRAPPER entry' % g)
            continue
        miss = [h for h in TARGET_HELPERS.get(g, [wrapper.get(g)]) if h not in d]
        if miss:
            fails.append('FAIL drift guard: --group=%s has no default-target counterpart (%s not dispatched by the '
                         'default targets: %s)' % (g, ', '.join(miss), d))
    return fails


# ---------------------------------------------------------------------------------------------------- behaviour
MKJAR = r'''import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.writestr("classes.dex", "".join(c + "\n" for c in sys.argv[2:]))
'''
# stand-in for prebuilts/sdk/tools/linux/bin/dexdump -f JAR: the fixture jars hold their descriptors as text
DEXDUMP = r'''#!/usr/bin/env python3
import sys, zipfile
jar = sys.argv[2]
with zipfile.ZipFile(jar) as z:
    cs = [l for l in z.read("classes.dex").decode().splitlines() if l]
print("Opened '%s:classes.dex', DEX version '039'" % jar)
print("class_defs_size     : %d" % len(cs))
for c in cs:
    print("  Class descriptor  : '%s'" % c)
'''
BOOTCP = '''inline constexpr char kBootClasspath[] =
    "/system/android/framework/adapter-mainline-stubs.jar:"
    "/system/android/framework/framework-wifi.jar:"
    "/system/android/framework/oh-adapter-framework.jar";
'''
STUBS_CLASS, WIFI_CLASS, FRESH_CLASS = 'Landroid/adservices/Stub;', 'Landroid/net/wifi/WifiManager;', 'Ladapter/core/Fresh;'
HELPERS = {   # helper -> what its stub does after logging its name
    'inner/aosp_fwk/compile_aosp_framework.sh': '',
    'inner/aosp_fwk/compile_fw_bcp.sh': '',
    'inner/aosp_fwk/compile_shared_libraries.sh': '',
    'inner/aosp_fwk/compile_fw_compatconfig.sh': '',
    'inner/aosp_fwk/compile_fw_res.sh': '',
    'inner/aosp_fwk/compile_fw_otacerts.sh': '',
    'inner/aosp_fwk/compile_apex_stubs.sh': 'mkjar out/aosp_fwk/adapter-mainline-stubs.jar "%s"' % STUBS_CLASS,
    'inner/aosp_fwk/compile_apex_module.sh': 'mkjar out/aosp_fwk/framework-wifi.jar "%s" && touch out/.phase-a-this-build' % WIFI_CLASS,
    # the real compile_oh_adapter_framework.sh fails like this when framework-wifi's class jar was not built first
    'inner/app-bridge/compile_oh_adapter_framework.sh':
        '[ -f out/.phase-a-this-build ] || { echo "[mainline-classpath] no complete class jar in the encoded input variant:'
        ' .../framework-wifi.impl/android_common_apex31" >&2; exit 1; }\n'
        'mkjar out/app-bridge/oh-adapter-framework.jar "%s"' % FRESH_CLASS,
}


APPLY_STUB = 'apply_aosp_fwk_patches() { echo apply_aosp_fwk_patches >> "$ADAPTER_ROOT/order.log"; }\n'


def fixture(root, td, stale=False, adapter=False, wifi=False):
    """td: a tree with root's build/ (helpers stubbed, the real Phase X), the fixture kBootClasspath and registry, a
    stand-in dexdump under td/aosp, the stubs jar as tracked in out/; optionally framework-wifi.jar (wifi, or with the
    fresh adapter jar) and an adapter jar: stale (a class that duplicates framework-wifi.jar's) or fresh."""
    shutil.copytree(root / 'build', td / 'build')
    (td / 'mkjar.py').write_text(MKJAR)
    for h, body in HELPERS.items():
        name = Path(h).stem
        (td / 'build' / h).write_text('#!/bin/bash\nset -e\ncd "$ADAPTER_ROOT"\nmkjar() { python3 "$ADAPTER_ROOT/mkjar.py" "$@"; }\n'
                                       'echo "%s" >> order.log\n%s\n' % (name, body))
    (td / 'build/inner/apply_aosp_fwk_patches.sh').write_text(APPLY_STUB)   # sourced by Phase 0; never touches AOSP
    (td / 'build/inner/aosp_native_modules.txt').write_text('# fixture registry\nstand-in android.adservices.Stub\n')
    cpp = td / 'src/framework/zygote-x/src/oh_zygote_env.h'
    cpp.parent.mkdir(parents=True)
    cpp.write_text(BOOTCP)
    dd = td / 'aosp/prebuilts/sdk/tools/linux/bin/dexdump'
    dd.parent.mkdir(parents=True)
    dd.write_text(DEXDUMP)
    dd.chmod(0o755)
    for d in ('out/aosp_fwk', 'out/app-bridge'):
        (td / d).mkdir(parents=True)
    mk = lambda jar, *c: subprocess.run(['python3', str(td / 'mkjar.py'), str(td / jar)] + list(c), check=True)
    mk('out/aosp_fwk/adapter-mainline-stubs.jar', STUBS_CLASS)
    if stale:
        mk('out/app-bridge/oh-adapter-framework.jar', WIFI_CLASS)
    if wifi or adapter:
        mk('out/aosp_fwk/framework-wifi.jar', WIFI_CLASS)
    if adapter:
        mk('out/app-bridge/oh-adapter-framework.jar', FRESH_CLASS)


def env_for(td):
    return dict(os.environ, NO_APPLY='1', ADAPTER_ROOT=str(td), AOSP_ROOT=str(td / 'aosp'), OH_ROOT='/nonexistent-oh',
                BUILD_INNER_INVOKED='1')


def build(root, *args, stale=False, apply=False):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        fixture(root, td, stale=stale)
        env = env_for(td)
        if apply:   # Phase 0 runs (the fixture's apply_aosp_fwk_patches only logs)
            del env['NO_APPLY']
        r = subprocess.run([BASH, str(td / SCRIPT), '--no-boot-image'] + list(args), cwd=str(td), env=env,
                           capture_output=True, text=True, timeout=300)
        log = (td / 'order.log').read_text().split() if (td / 'order.log').exists() else []
        jar = td / 'out/app-bridge/oh-adapter-framework.jar'
        fresh = jar.exists() and FRESH_CLASS.encode() in jar.read_bytes()
        out = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + r.stderr)
        return r.returncode, log, fresh, out


def checker(root, **fx):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        fixture(root, td, **fx)
        r = subprocess.run([BASH, str(td / XOR)], cwd=str(td), env=env_for(td), capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr


def behaviour(root):
    fails = []
    rc, log, fresh, out = build(root)
    if not (rc == 0 and fresh and 'no duplicate classes' in out
            and all(n in log for n in ('compile_apex_stubs', 'compile_apex_module', 'compile_oh_adapter_framework'))
            and log.index('compile_apex_stubs') < log.index('compile_apex_module') < log.index('compile_oh_adapter_framework')
            and log.count('compile_fw_res') == 1 and log.count('compile_fw_otacerts') == 1):
        fails.append('FAIL behaviour, fresh tree, default targets: rc %d, steps %s, fresh jar %s: %s' % (rc, log, fresh, out.strip()[-240:]))
    rc, log, fresh, out = build(root, stale=True)
    if not (rc == 0 and fresh and 'no duplicate classes' in out):
        fails.append('FAIL behaviour, stale adapter jar, default targets (Phase X must check this run\'s jar): rc %d, steps %s: %s'
                     % (rc, log, out.strip()[-240:]))
    rc, log, fresh, out = build(root, '--target=framework.jar')
    if not (rc == 0 and fresh and 'compile_apex_stubs' not in log and 'compile_apex_module' in log
            and 'compile_fw_res' not in log and 'compile_fw_otacerts' not in log
            and 'compile_oh_adapter_framework' in log and log.index('compile_apex_module') < log.index('compile_oh_adapter_framework')):
        fails.append('FAIL behaviour, fresh tree, --target=framework.jar (Phase A first): rc %d, steps %s: %s' % (rc, log, out.strip()[-240:]))
    rc, log, fresh, out = build(root, '--target=res', apply=True)
    if not (rc == 0 and log == ['apply_aosp_fwk_patches', 'compile_fw_res']):
        fails.append('FAIL behaviour, --target=res: want Phase 0 (apply_aosp_fwk_patches) then compile_fw_res, got rc %d, '
                     'steps %s: %s' % (rc, log, out.strip()[-240:]))
    rc, out = checker(root, wifi=True)
    if rc != 1 or 'BCP jar(s) missing: oh-adapter-framework.jar' not in out:
        fails.append('FAIL the real Phase X with no adapter jar: exit %d (want 1, "BCP jar(s) missing: oh-adapter-framework.jar"): %s'
                     % (rc, out.strip()[-200:]))
    rc, out = checker(root, wifi=True, stale=True)
    if rc != 1 or 'duplicate' not in out:
        fails.append('FAIL the real Phase X with a stale adapter jar: exit %d (want 1, duplicate class): %s' % (rc, out.strip()[-200:]))
    rc, out = checker(root, adapter=True)
    if rc != 0:
        fails.append('FAIL the real Phase X on the fresh fixture set: exit %d (want 0): %s' % (rc, out.strip()[-200:]))
    return fails


def check(root):
    return dry(root) + behaviour(root)


def x_before_adapter(s):
    """Phase X's block moved in front of the adapter-jar dispatch (DeepSeek #151's blocker)"""
    a = mutanchors.once(s, 'if [ "$NEEDS_MAINLINE_STUBS" = "1" ] || [ "$RAN_PHASE_A" = "1" ]; then\n    log_info "Phase X',
                        'Phase X')
    b = s.index('\nfi\n', s.index('        exit 1\n    fi\n', a)) + len('\nfi\n')
    x = s[a:b]
    s = s[:a] + s[b:]
    k = mutanchors.once(s, '# The adapter jar: after Phase A', 'the insertion site')   # T194: a move, never a deletion
    return s[:k] + x + '\n' + s[k:]


MUTATIONS = [   # name, old, new (or a function of the script text)
    ('adapter jar before Phase A again', """# --- Phase 0.7: stock BCP jars""",
     """if [ "$NEEDS_AOSP_FW" = "1" ]; then
    dispatch bash "$SCRIPT_DIR/inner/app-bridge/compile_oh_adapter_framework.sh" "${FORWARD_ARGS[@]}"
fi
# --- Phase 0.7: stock BCP jars"""),
    ('Phase X before the adapter jar (DeepSeek #151)', None, x_before_adapter),
    ('Phase A only with mainline-stubs.jar', """if [ "$NEEDS_MAINLINE_STUBS" = "1" ] || [ "$NEEDS_AOSP_FW" = "1" ]; then
    log_info "Dispatching to compile_apex_module.sh""", """if [ "$NEEDS_MAINLINE_STUBS" = "1" ]; then
    log_info "Dispatching to compile_apex_module.sh"""),
    ('Phase X skipped when only Phase A ran', """if [ "$NEEDS_MAINLINE_STUBS" = "1" ] || [ "$RAN_PHASE_A" = "1" ]; then
    log_info "Phase X""", """if [ "$NEEDS_MAINLINE_STUBS" = "1" ]; then
    log_info "Phase X"""),
    ('compatcfg not in the default targets', """    "shared-libs"
    "compatcfg"
""", """    "shared-libs"
"""),
    ('compatcfg never dispatched', """    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_compatconfig.sh" "${FORWARD_ARGS[@]}"
""", ''),
    ('compatcfg for every target', 'NEEDS_COMPATCFG=0\n', 'NEEDS_COMPATCFG=1\n'),
    # T181
    ('res not in the default targets', """    "compatcfg"
    "res"
""", """    "compatcfg"
"""),
    ('otacerts never dispatched', """    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_otacerts.sh" "${FORWARD_ARGS[@]}"
""", ''),
    ('res for every target (also --target=framework.jar)', 'NEEDS_RES=0\n', 'NEEDS_RES=1\n'),
    ('--target=res without Phase 0 (unpatched dimens.xml)',
     'elif [ "$NEEDS_AOSP_FW" = "1" ] || [ "$NEEDS_RES" = "1" ]; then', 'elif [ "$NEEDS_AOSP_FW" = "1" ]; then'),
    ('a new --group with no default target', 'GROUP_ORDER="framework bcp mainline res compatcfg otacerts"\n',
     'GROUP_WRAPPER[icu]="inner/aosp_fwk/compile_fw_icu.sh"\nGROUP_ORDER="framework bcp mainline res compatcfg otacerts icu"\n'),
]


def first_changed_line(s, t):
    """1-based line of the script text s where the mutated text t first differs (the mutant's anchor)"""
    a, b = s.split('\n'), t.split('\n')
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i + 1
    return min(len(a), len(b)) + 1


def main():
    global BASH
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor (or mutating function) on the
        src = (ROOT / SCRIPT).read_text()                          # script; nothing run
        for name, a, b in MUTATIONS:
            if a is None:
                mutanchors.call(name, b, src)
            else:
                mutanchors.check(name, src, a)
        mutanchors.done(len(MUTATIONS))
    BASH = hostreq.bash4('host_aosp_fwk_order_test.py', 'build/config.sh uses declare -A')
    argv = sys.argv[1:]
    mut = '--selftest-mutations' in argv
    outdir = None
    if mut:
        i = argv.index('--selftest-mutations')
        outdir = argv[i + 1] if len(argv) > i + 1 and not argv[i + 1].startswith('-') else None
    run_id = os.environ.get('NH_MUT_RUN_ID') or uuid.uuid4().hex

    def write_jsonl(rows, complete):
        if not outdir:
            return
        os.makedirs(outdir, exist_ok=True)
        meta = {'_meta': True, 'head': os.environ.get('NH_MUT_HEAD', ''), 'run_id': run_id,
                'baseline': {'total': 1, 'passed': 1, 'failed': 0},
                'baseline_note': 'host_aosp_fwk_order_test.py unmutated run: the whole dry-run + behaviour check passes'}
        if complete:   # only a finished run is complete; an interrupted one stays incomplete (make_receipts refuses it)
            meta['complete'] = True
            meta['rows'] = len(rows)
        with open(os.path.join(outdir, 'mutants.jsonl'), 'w') as f:
            f.write(json.dumps(meta) + '\n')
            for r in rows:
                f.write(json.dumps(r) + '\n')

    if mut:   # claim the run before the slow baseline check
        write_jsonl([], complete=False)
        print('MUTANTS-RUN-START %s' % run_id, flush=True)
    fails = check(ROOT)
    for f in fails:
        print(f)
    print('dispatch order (default): %s' % ' < '.join(dispatched(ROOT)[1]))
    if mut:
        if fails:
            print('MUTANTS baseline not clean: %d failure(s)' % len(fails))
            return 1
        print('MUTANTS-BASELINE total=1 passed=1 failed=0', flush=True)
        rows = []
        src = (ROOT / SCRIPT).read_text()
        for n, (name, a, b) in enumerate(MUTATIONS, 1):
            mid = 'FWO%02d' % n
            if a is not None and src.count(a) != 1:
                print('MUTATION BADPAT %s (%d)' % (name, src.count(a)))
                status, anchor = 'NOT_RUN', None
            else:
                mutated = b(src) if a is None else src.replace(a, b)
                with tempfile.TemporaryDirectory() as td:
                    td = Path(td)
                    shutil.copytree(ROOT / 'build', td / 'build')
                    (td / SCRIPT).write_text(mutated)
                    f2 = check(td)
                status = 'KILLED' if f2 else 'SURVIVED'
                anchor = '%s:%d' % (SCRIPT, first_changed_line(src, mutated))
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0][:110]) if f2 else ''))
            rows.append({'id': mid, 'name': name, 'status': status, 'anchor': anchor})
            print('MUTANT-RESULT %s %s' % (mid, status), flush=True)
        print('MUTANTS-RUN-END %s rows=%d' % (run_id, len(rows)))
        write_jsonl(rows, complete=True)
        bad = [r['id'] for r in rows if r['status'] != 'KILLED']
        print('mutations: %d/%d killed' % (len(rows) - len(bad), len(rows)))
        fails = fails + ['survivor'] * len(bad)
    print('host_aosp_fwk_order_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
