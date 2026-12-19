#!/usr/bin/env python3
"""Host test: the adapter-rule presence check of compile_selinux_contexts.sh (section 5b, T131 from #129's review,
hardened for #273's review).

The check must find every adapter file_contexts rule (the zz_adapter_* whole files P3 copies in, and the + lines of
every file_contexts.patch) in the built file as a WHOLE rule -- path regex, optional file type, context -- whitespace
normalised.  Before T131 it matched the path field as a substring, so a longer path (/system/bin/zygote inside
/system/bin/zygote_launcher) or the same path with another context passed.  The #273 review added that the check must
also never pass VACUOUSLY: an empty expected set, a missing source dir, a dropped extraction, or an ignored awk/grep
failure must all FAIL closed, even though the whole section runs via `if verify_adapter_rules` (which disables `set -e`
inside it).

This test runs the REAL section 5b (taken from the script by its markers, with stand-in log functions) under the
PRODUCTION shell options `set -euo pipefail`, on a fake adapter tree:
  - every rule present with other spacing / tabs, a type field (`--`) and trailing whitespace: passes, 4 rules counted
    (never a vacuous pass);
  - a longer path, a tail-containing path, the same path with another context, a .patch rule absent, a comment-only
    rule: each FAILS, naming the rule, VERIFY_FAIL=1;
  - fail-closed: an empty expected set (sepolicy dir present, no rules), a missing sepolicy dir, an injected awk
    failure, and an injected extraction (sed) failure that would drop a rule: each FAILS, never a vacuous pass.
Run: python3 tool/tests/host_contexts_rule_presence_test.py [--selftest-mutations [OUTDIR]]
  --selftest-mutations: each mutant weakens exactly one property; the test must fail on every one (KILLED).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASH = os.environ.get('TEST_BASH') or 'bash'   # an empty TEST_BASH is unset, as in hostreq.bash4
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'build/inner/oh-service/compile_selinux_contexts.sh'
START, END = '# 5b. Every rule our own patches add must survive', 'if [ "$VERIFY_FAIL" -ne 0 ]; then'
SEP = 'src/ohos_patches/base/security/selinux_adapter/sepolicy'
# zz_adapter whole-file rules: a plain rule, a regex-path rule, and a rule WITH a file-type field (`--`) plus trailing
# whitespace -- the type field and trailing blanks must survive normalisation and still match (no false reject).
ZZ = ['/system/bin/zygote          u:object_r:zygote_launcher_exec:s0',
      '/system/android/etc/permissions(/.*)?   u:object_r:system_etc_file:s0',
      '/dev/block/by-name/super   --   u:object_r:super_block_device:s0   ']
PATCH = '/system/bin/app_process64   u:object_r:appspawn_exec:s0'
N_RULES = 4  # 3 zz + 1 patch
# the built file: the same four rules, each normalised to single spaces / a tab, plus a comment and an unrelated rule.
GOOD = ['# factory lines', '/system(/.*)?    u:object_r:system_file:s0',
        '/system/bin/zygote\tu:object_r:zygote_launcher_exec:s0',
        '/system/android/etc/permissions(/.*)?  u:object_r:system_etc_file:s0',
        '/dev/block/by-name/super -- u:object_r:super_block_device:s0',
        '/system/bin/app_process64 u:object_r:appspawn_exec:s0']
# (name, built lines, expected VERIFY_FAIL, text the failure must name)
CASES = [
    ('all rules present, other spacing + type field + trailing ws', GOOD, 0, None),
    ('a longer path starting with the rule path', [l if 'zygote' not in l else '/system/bin/zygote_launcher u:object_r:zygote_launcher_exec:s0' for l in GOOD], 1, '/system/bin/zygote '),
    ('another path whose tail is the whole rule', [l if 'zygote' not in l else '/vendor/system/bin/zygote u:object_r:zygote_launcher_exec:s0' for l in GOOD], 1, '/system/bin/zygote '),
    ('the same path, another context', [l if 'permissions' not in l else '/system/android/etc/permissions(/.*)? u:object_r:system_file:s0' for l in GOOD], 1, 'permissions'),
    ('a .patch rule absent', [l for l in GOOD if 'app_process64' not in l], 1, 'app_process64'),
    ('a rule only in a comment', [l if 'zygote' not in l else '# /system/bin/zygote u:object_r:zygote_launcher_exec:s0' for l in GOOD], 1, '/system/bin/zygote '),
]
# fail-closed cases (must never pass vacuously). (name, tree_setup, built lines, prelude, text the failure must name)
FAILCLOSED = [
    ('empty expected set: sepolicy dir present, no rule files', 'empty', GOOD, '', 'vacuous'),
    ('source sepolicy dir missing entirely', 'missing', GOOD, '', 'sepolicy dir absent'),
    ('injected awk failure must not pass', 'full', GOOD, 'awk() { return 2; }\n', None),
    ('injected extraction (sed) failure would drop the patch rule', 'full', GOOD, 'sed() { return 1; }\n', 'failed to extract'),
]
MUTANTS = [
    ('M1', 'the path field as a substring (the pre-T131 check)',
     '        grep -qxF -- "$want" "$norm"; grc=$?', '        grep -qF -- "${want%% *}" "$norm"; grc=$?'),
    ('M2', 'the whole rule as a substring, not a whole line',
     '        grep -qxF -- "$want" "$norm"; grc=$?', '        grep -qF -- "$want" "$norm"; grc=$?'),
    ('M3', 'the built file not whitespace-normalised',
     '''    if ! awk '!/^[[:space:]]*(#|$)/ { $1 = $1; print }' "$built" > "$norm"; then''',
     '''    if ! grep -v '^#' "$built" > "$norm"; then'''),
    ('M4', 'the .patch channel dropped',
     '''    list="$(find "$1" -name 'file_contexts.patch' -type f 2>/dev/null)" || return 1''',
     '''    list="" || return 1'''),
    ('M5', 'comments kept (un-commented) in the normalised built file',
     '''    if ! awk '!/^[[:space:]]*(#|$)/ { $1 = $1; print }' "$built" > "$norm"; then''',
     '''    if ! awk '!/^[[:space:]]*$/ { sub(/^#[[:space:]]*/, ""); $1 = $1; print }' "$built" > "$norm"; then'''),
    ('M6', 'a missing rule does not fail the build (VERIFY_FAIL not set)',
     '''    log_error "adapter rule presence check failed ($RULE_MISSING of $RULE_TOTAL missing, or a source/extraction error) — sources not picked up"
    VERIFY_FAIL=1''',
     '''    log_error "adapter rule presence check failed ($RULE_MISSING of $RULE_TOTAL missing, or a source/extraction error) — sources not picked up"'''),
    ('M7', 'an empty expected set passes vacuously (RULE_TOTAL>0 guard removed)',
     '''    if [ "$RULE_TOTAL" -eq 0 ]; then
        log_error "no adapter file_contexts rules were discovered in $patch_dir — refusing a vacuous pass"
        return 1
    fi
    [ "$RULE_MISSING" -eq 0 ]''',
     '''    [ "$RULE_MISSING" -eq 0 ]'''),
    ('M8', 'a missing source dir is skipped, not failed (pre-fix behaviour)',
     '''    [ -d "$patch_dir" ] || { log_error "adapter sepolicy dir absent: $patch_dir — cannot verify adapter rules"; return 1; }''',
     '''    [ -d "$patch_dir" ] || return 0'''),
    ('M9', 'the extraction exit status is discarded (pre-fix process substitution)',
     '''    if ! adapter_contexts_rules "$patch_dir" "$adapter_root" > "$rules"; then
        log_error "failed to extract the expected adapter rules from $patch_dir"; rm -f "$norm" "$rules"; return 1
    fi''',
     '''    adapter_contexts_rules "$patch_dir" "$adapter_root" > "$rules" || true'''),
]


def block(text):
    i, j = text.index(START), text.index(END)
    return text[i:j]


def make_tree(d, kind):
    base = Path(d) / SEP
    if kind == 'missing':
        return
    if kind == 'empty':
        base.mkdir(parents=True)  # dir exists, no rule files
        return
    (base / 'ohos_policy/zz_adapter_a/system').mkdir(parents=True)
    (base / 'ohos_policy/zz_adapter_a/system/file_contexts').write_text('# adapter rules\n' + '\n'.join(ZZ) + '\n')
    (base / 'appspawn').mkdir()
    (base / 'appspawn/file_contexts.patch').write_text(
        '--- a/file_contexts\n+++ b/file_contexts\n@@ -1,1 +1,2 @@\n /system(/.*)?    u:object_r:system_file:s0\n+' + PATCH + '\n')


def run_block(sec, adapter_root, built_path, prelude=''):
    sh = ('set -euo pipefail\n'
          'log_error() { echo "ERROR $*"; }; log_ok() { echo "OK $*"; }; log_warn() { echo "WARN $*"; }\n'
          + prelude +
          'ADAPTER_ROOT="$1"; SRC_CONTEXTS="$2"; VERIFY_FAIL=0\n' + sec +
          '\necho "RESULT VERIFY_FAIL=$VERIFY_FAIL RULE_TOTAL=$RULE_TOTAL RULE_MISSING=$RULE_MISSING"\n')
    p = subprocess.run([BASH, '-c', sh, 'presence', adapter_root, built_path], capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


def result(out):
    r = [l for l in out.splitlines() if l.startswith('RESULT ')]
    if not r:
        return None, None, None
    f = dict(tok.split('=', 1) for tok in r[-1].split()[1:])
    return f.get('VERIFY_FAIL'), f.get('RULE_TOTAL'), f.get('RULE_MISSING')


def check(text):
    """[failure, ...] for one version of the script text (empty: every case behaves as required)."""
    fails = []
    sec = block(text)
    # standard whole-rule cases (fixed full tree)
    d = tempfile.mkdtemp(prefix='contexts-presence-')
    try:
        make_tree(d, 'full')
        built = Path(d) / 'built_file_contexts'
        for name, lines, want_vf, names in CASES:
            built.write_text('\n'.join(lines) + '\n')
            rc, out = run_block(sec, d, str(built))
            vf, total, _ = result(out)
            if rc != 0:
                fails.append('%s: the block exited %d: %s' % (name, rc, out[-300:]))
            elif total != str(N_RULES):
                fails.append('%s: RULE_TOTAL=%s, not %d (a vacuous check)' % (name, total, N_RULES))
            elif vf != ('1' if want_vf else '0'):
                fails.append('%s: VERIFY_FAIL=%s (wanted %s)' % (name, vf, want_vf))
            elif names and not any(l.startswith('ERROR adapter rule missing') and names in l for l in out.splitlines()):
                fails.append('%s: the failure does not name the rule (%s)' % (name, names))
            else:
                print('PASS  %s' % name)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # fail-closed cases (each its own tree)
    for name, kind, lines, prelude, names in FAILCLOSED:
        d = tempfile.mkdtemp(prefix='contexts-failclosed-')
        try:
            make_tree(d, kind)
            built = Path(d) / 'built_file_contexts'
            built.write_text('\n'.join(lines) + '\n')
            rc, out = run_block(sec, d, str(built), prelude)
            vf, total, _ = result(out)
            # must fail closed: VERIFY_FAIL=1, OR the block aborted non-zero before even reporting (also a refusal)
            if vf == '1':
                if names and names not in out:
                    fails.append('FAILCLOSED %s: failed but did not say %r: %s' % (name, names, out[-300:]))
                else:
                    print('PASS  FAILCLOSED %s' % name)
            elif vf is None and rc != 0:
                print('PASS  FAILCLOSED %s (block aborted rc=%d)' % (name, rc))
            else:
                fails.append('FAILCLOSED %s: VACUOUS PASS (VERIFY_FAIL=%s RULE_TOTAL=%s rc=%d): %s'
                             % (name, vf, total, rc, out[-300:]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    for f in fails:
        print('FAIL  ' + f)
    return fails


def main(argv):
    text = SCRIPT.read_text()
    if '--selftest-mutations' not in argv:
        fails = check(text)
        print('host_contexts_rule_presence_test: %s (%d cases + %d fail-closed)'
              % ('FAIL' if fails else 'PASS', len(CASES), len(FAILCLOSED)))
        return 1 if fails else 0
    i = argv.index('--selftest-mutations')
    out = Path(argv[i + 1]) if len(argv) > i + 1 else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    rows, bad = [], 0
    base = check(text)
    if base:
        print('MUTANTS baseline does not pass: not run')
        return 1
    for mid, what, old, new in MUTANTS:
        n = text.count(old)
        if n != 1:
            status = 'NOT_RUN'
            print('%s NOT_RUN anchor found %d times' % (mid, n))
            rows.append({'id': mid, 'name': what, 'status': status, 'anchor': None, 'first_failure': None})
        else:
            fails = check(text.replace(old, new))
            status = 'KILLED' if fails else 'SURVIVED'
            line = text[:text.index(old)].count('\n') + 1
            rows.append({'id': mid, 'name': what, 'status': status, 'anchor': 'build/inner/oh-service/compile_selinux_contexts.sh:%d' % line,
                         'first_failure': fails[0] if fails else None})
            print('%s %s  [%s]%s' % (mid, status, what, ('  > ' + fails[0][:160]) if fails else ''))
        bad += status != 'KILLED'
    if out:
        (out / 'mutants.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    print('MUTANTS %d/%d KILLED' % (len(MUTANTS) - bad, len(MUTANTS)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
