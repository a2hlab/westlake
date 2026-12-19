#!/usr/bin/env python3
"""Host test: the "no factory rule lost" gate of compile_selinux_policy.sh (R-OH-003), build/inner/oh-service/
selinux_lost_rules.sh.

Until 2026-11-24 the gate's splitter used gawk's three-argument match(); under mawk (the default awk on Debian/Ubuntu
and build-host) it was a syntax error, both .lines files came out empty and the gate passed with "0 factory lines,
0 added, 0 lost".  This test runs the REAL helper:
  - under every awk this host has (mawk, gawk, nawk, the BSD/one-true awk, AOSP's prebuilt one-true-awk when
    AOSP_ROOT is set): a superset passes; a lost permission, a lost attribute member and a lost non-allow statement
    fail with the exact lost line; identical inputs pass with a non-empty split;
  - with stand-in awks: one that fails, one that prints nothing, one that prints but exits non-zero -> exit 2;
  - missing or empty CIL -> exit 2; the guard without BUILD_INNER_INVOKED -> exit 2;
  - compile_selinux_policy.sh calls the helper; its factory-baseline decompile and section 5d, run as is with a
    stand-in checkpolicy and a stand-in (or the real) helper, fail on any helper exit but 0 (1 lost, 2 undecidable,
    127 helper missing) and on a factory decompile that fails, leaves a prefix, or writes blanks or nothing; blank
    CILs -> exit 2; a booleanif block -> exit 2; no shell script under build/,
    deploy/ or tool/ uses the gawk-only three-argument match();
  - the known gaps (selinux_lost_rules.known, R-OH-006), under every awk with identical results: each listed line
    lost alone passes, all of them pass, one more line fails naming only that line, a listed line that is not lost is
    named as a notice; a missing, edited or malformed known file (no tab, no reason, not a CIL line, a line twice)
    is undecidable; an entry that looks like a pattern excuses nothing but its exact text; section 5d, run as is with
    the real helper, passes a known-only loss and fails one more line.
Run: python3 tool/tests/host_selinux_lost_rules_test.py
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / 'build/inner/oh-service/selinux_lost_rules.sh'
KNOWN = ROOT / 'build/inner/oh-service/selinux_lost_rules.known'
# board firmware policy; R-OH-003 baseline.  Not out/oh-service/policy.31: that is the policy this tree ships, which
# B' (#245) builds as the factory plus its fragment.  Hand-maintained together with the list's factory line.
FACTORY_POLICY_SHA256 = 'da472de06670ad27201ad446c9a6872b1db55f2d865ee6ae6c7e3c63bd7e704c'
POLICY = ROOT / 'build/inner/oh-service/compile_selinux_policy.sh'

BASE = '''(type appspawn)
(type dev_file)
(typeattribute domain)
(typeattributeset domain (appspawn init))
(allow appspawn dev_file (dir (write create getattr)))
(allow init appspawn (process (transition)))
(typetransition appspawn dev_file dir "__properties__" androidprop_file)
(allowx appspawn dev_file (ioctl chr_file ((range 0x1 0x2))))
'''

PASSED = FAILED = 0


def check(name, got, want):
    global PASSED, FAILED
    if got == want:
        PASSED += 1
    else:
        FAILED += 1
        print('FAIL %s: got %r want %r' % (name, got, want))


def awks():
    """(label, path) for every awk on this host"""
    seen, out = set(), []
    for n in ('mawk', 'gawk', 'nawk', 'original-awk', 'awk'):
        p = shutil.which(n)
        if p and os.path.realpath(p) not in seen:
            seen.add(os.path.realpath(p)); out.append((n, p))
    aosp = os.environ.get('AOSP_ROOT')
    if aosp:
        for plat in ('linux-x86', 'darwin-x86'):
            p = Path(aosp) / 'prebuilts/build-tools' / plat / 'bin/one-true-awk'
            if not p.is_file():
                continue
            try:   # only a prebuilt this host can run (the linux-x86 ELF on a Mac cannot)
                ok = subprocess.run([str(p), 'BEGIN { print 1 }'], capture_output=True, text=True, timeout=10).stdout == '1\n'
            except OSError:
                ok = False
            if ok:
                out.append(('one-true-awk(%s)' % plat, str(p)))
            else:
                print('note: %s does not run on this host, not used' % p)
    return out


def gate(td, base, new, awk=None, inner=True, helper=HELPER, factory=None, path=None):
    b, n, o = td / 'base.cil', td / 'new.cil', td / 'out'
    if o.exists():
        shutil.rmtree(o)
    if base is not None:
        b.write_text(base)
    elif b.exists():
        b.unlink()
    n.write_text(new)
    env = {'PATH': path or os.environ['PATH']}
    if inner:
        env['BUILD_INNER_INVOKED'] = '1'
    if awk:
        env['AWK'] = awk
    r = subprocess.run(['bash', str(helper), str(b), str(n), str(o)] + ([str(factory)] if factory else []),
                       capture_output=True, text=True, env=env)
    read = lambda f: (o / f).read_text().splitlines() if (o / f).exists() else None
    gate.extra = {f: read(f + '.txt') for f in ('lost_known', 'lost_unexplained', 'known_not_lost')}
    return r.returncode, read('lost_factory.txt'), read('added.txt'), read('baseline.lines'), r.stderr


def known_lines():
    return [l.split('\t', 1)[0] for l in KNOWN.read_text().splitlines()
            if l and not l.startswith('#') and not l.startswith('factory\t')]


def sha256(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


def for_factory(known_text, factory_bytes):
    """The known file's text with its factory line naming factory_bytes (the real one names da472de0)."""
    return re.sub(r'^factory\t[0-9a-f]{64}$', 'factory\t' + sha256(factory_bytes), known_text, flags=re.M)


def per_awk_known(td, awk, helper, fact):
    """The known-gap results under one awk (the real list, bound to the fixture factory fact), as one value."""
    K = known_lines()
    gate_ = lambda b, n: gate(td, b, n, awk, helper=helper, factory=fact)
    base = BASE + ''.join(l + '\n' for l in K)
    out = {}
    for i, k in enumerate(K):   # each listed line lost alone passes
        rc, lost, _, _, _ = gate_(base, ''.join(l + '\n' for l in base.splitlines() if l != k))
        out['alone-%d' % i] = (rc, lost, gate.extra['lost_known'], gate.extra['lost_unexplained'])
    rc, lost, _, _, _ = gate_(base, BASE)
    out['all'] = (rc, len(lost or []), gate.extra['lost_unexplained'])
    rc, lost, _, _, err = gate_(base, BASE.replace('(write create getattr)', '(write getattr)'))
    out['ninth'] = (rc, gate.extra['lost_unexplained'], len(gate.extra['lost_known'] or []))
    rc, _, _, _, err = gate_(base, base)
    out['none'] = (rc, gate.extra['known_not_lost'] == sorted(K, key=lambda s: s.encode()), 'not lost any more' in err)
    return out


def helper_with_known(td, known_text, pin=True):
    """A copy of the real helper next to known_text; pin=True re-pins the copy's KNOWN_SHA256 to that text."""
    import hashlib
    d = Path(tempfile.mkdtemp(dir=td))
    h = HELPER.read_text()
    if pin:
        h = re.sub(r'^KNOWN_SHA256=[0-9a-f]{64}$', 'KNOWN_SHA256=' + hashlib.sha256(known_text.encode()).hexdigest(), h, flags=re.M)
    (d / HELPER.name).write_text(h)
    if known_text is not None:
        (d / KNOWN.name).write_text(known_text)
    return d / HELPER.name


def per_awk(td, label, awk):
    t = 'awk=%s: ' % label
    rc, lost, added, bl, _ = gate(td, BASE, BASE + '(allow init dev_file (dir (search)))\n', awk)
    check(t + 'superset passes, the extra rule is listed as added', (rc, lost, added),
          (0, [], ['(allow init dev_file (dir (search)))']))
    check(t + 'the split has one line per permission and per member', sorted(l for l in bl or [] if '(dir' in l or 'domain (' in l),
          sorted(['(allow appspawn dev_file (dir (create)))', '(allow appspawn dev_file (dir (getattr)))',
                  '(allow appspawn dev_file (dir (write)))', '(typeattributeset domain (appspawn))',
                  '(typeattributeset domain (init))']))
    rc, lost, _, _, _ = gate(td, BASE, BASE.replace('(write create getattr)', '(write getattr)'), awk)
    check(t + 'a lost permission fails with that line', (rc, lost), (1, ['(allow appspawn dev_file (dir (create)))']))
    rc, lost, _, _, _ = gate(td, BASE, BASE.replace('(appspawn init)', '(appspawn)'), awk)
    check(t + 'a lost attribute member fails with that line', (rc, lost), (1, ['(typeattributeset domain (init))']))
    rc, lost, _, _, _ = gate(td, BASE, ''.join(l + '\n' for l in BASE.splitlines() if 'typetransition' not in l), awk)
    check(t + 'a lost typetransition fails', (rc, lost),
          (1, ['(typetransition appspawn dev_file dir "__properties__" androidprop_file)']))
    rc, lost, added, bl, _ = gate(td, BASE, BASE, awk)
    check(t + 'identical inputs pass with a non-empty split', (rc, lost, added, len(bl or [])), (0, [], [], 11))
    cond = BASE + '(booleanif b1\n    (true\n        (allow appspawn dev_file (file (read)))\n    )\n)\n'
    rc, _, _, _, err = gate(td, cond, cond, awk)
    check(t + 'a booleanif block makes the gate undecidable (exit 2), for that reason', (rc, 'has booleanif blocks' in err), (2, True))


def run_gate(pol, helper_rc, cp_mode="ok", factory=BASE, new=None, logs=False, publish=False, late_baseline=False):
    """Runs, as is and in order, compile_selinux_policy.sh's candidate staging and factory copy (from 'CAND=' to
    '# 5a.'), its factory-baseline decompile (the block that writes $VERIFY/baseline.cil) and its section 5d (from
    '# 5d.' to the VERIFY_FAIL exit test; with publish=True through the end: the exit, the status and the publish
    step), under set -e.  Nothing is prewritten but the build's own outputs (SRC_POLICY = 'candidate', the factory
    'x', NEW_CIL, out.31 = 'tracked'): a stand-in checkpolicy in TOOL_PATH writes the factory CIL (cp_mode ok: all of
    BASE, rc 0; partial: BASE's first two lines, rc 1; blank: two newlines, rc 0; silent: nothing, rc 0) and records
    the file it read.  helper_rc: an int = a stand-in selinux_lost_rules.sh exiting that rc (it writes no
    lost_known.txt), None = no helper at all, "real" = the real helper.  Returns VERIFY_FAIL, or with publish
    (rc, out.31, status word, status line, last log line)."""
    g = pol.index('CAND="$VERIFY/policy.31.candidate"')
    g_end = pol.index('# 5a.', g)
    a = pol.index('if [ -f "$FACTORY" ]; then\n    # The factory CIL')
    a_end = pol.index('\nfi\n', a) + 4
    s = pol.index('# 5d.')
    e = pol.index('if [ "$VERIFY_FAIL" -ne 0 ]; then', s)
    if publish:   # through the end: the VERIFY_FAIL exit and the publish step, OUT_POLICY a tracked stand-in
        e = len(pol)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for sub in ('verify', 'tools', 'bin'):
            (d / sub).mkdir()
        (d / 'fixture.cil').write_text(factory)
        (d / 'new.cil').write_text(new if new is not None else BASE + '(allow init dev_file (dir (search)))\n')
        if not late_baseline:   # late: absent at the copy step, written right after it (before the decompile)
            (d / 'base.31').write_text('x')
        (d / 'src.31').write_text('candidate')
        (d / 'out.31').write_text('tracked')
        # GNU stat -c %s, portable (macOS stat has no -c)
        (d / 'bin/stat').write_text('#!/bin/sh\n[ "$1" = -c ] && [ "$2" = %s ] || exit 9\nwc -c < "$3" | tr -d " "\n')
        (d / 'bin/stat').chmod(0o755)
        body = {"ok": 'cp "%s" "$5"; exit 0' % (d / 'fixture.cil'),
                "partial": 'head -2 "%s" > "$5"; exit 1' % (d / 'fixture.cil'),
                "blank": 'printf "\\n\\n" > "$5"; exit 0',
                "silent": 'exit 0'}[cp_mode]
        (d / 'tools/checkpolicy').write_text('#!/bin/bash\n[ "$4" = -o ] || exit 9\nprintf "%%s\\n" "$6" >> %s/cp-read\n%s\n'
                                             % (d, body))
        (d / 'tools/checkpolicy').chmod(0o755)
        if helper_rc == "real":
            # the real list, bound to this run's factory binary (base.31) and re-pinned
            kt = for_factory(KNOWN.read_text(), b'x')
            (d / KNOWN.name).write_text(kt)
            (d / 'selinux_lost_rules.sh').write_text(re.sub(r'^KNOWN_SHA256=[0-9a-f]{64}$', 'KNOWN_SHA256=' + sha256(kt.encode()),
                                                            HELPER.read_text(), flags=re.M))
        elif helper_rc is not None:
            (d / 'selinux_lost_rules.sh').write_text('#!/bin/bash\nprintf "%%s\\n" "$@" > %s/helper-args\n'
                                                      ': > "$3/lost_factory.txt"; : > "$3/added.txt"; '
                                                      'echo x > "$3/baseline.lines"; exit %d\n' % (d, helper_rc))
        script = ('set -e\nPATH=%s:$PATH\n'
                  'log_info() { :; }; log_ok() { echo "LOG_OK $*"; }; log_warn() { echo "LOG_WARN $*"; }; log_error() { echo "LOG_ERROR $*"; }\n'
                  'export BUILD_INNER_INVOKED=1\n'
                  'SCRIPT_DIR=%s WORK=%s VERIFY=%s NEW_CIL=%s BASELINE=%s TOOL_PATH=%s SRC_POLICY=%s OUT_POLICY=%s\n'
                  '%s\n%s\n%s\n%s\necho "VERIFY_FAIL=$VERIFY_FAIL"\n'
                  % (d / 'bin', d, d, d / 'verify', d / 'new.cil', d / 'base.31', d / 'tools', d / 'src.31', d / 'out.31',
                     pol[g:g_end], "printf x > %s" % (d / 'base.31') if late_baseline else ":", pol[a:a_end], pol[s:e]))
        r = subprocess.run(['bash', '-c', script], capture_output=True, text=True)
        read_by_cp = (d / 'cp-read').read_text().splitlines() if (d / 'cp-read').exists() else []
        copy = str(d / 'verify/factory.31')
        if read_by_cp != ([] if late_baseline else [copy]):   # one decompile, of the private copy, never of $BASELINE
            return 'checkpolicy read %r, want %r' % (read_by_cp, [] if late_baseline else [copy])
        if publish:
            cand = d / 'verify/policy.31.candidate.status'
            st = cand.read_text() if cand.exists() else None
            last = [l for l in r.stdout.splitlines() if l.startswith('LOG_')][-1:]
            return r.returncode, (d / 'out.31').read_text(), (st.split()[0] if st else None), st, last
        m = re.search(r'^VERIFY_FAIL=(\d+)$', r.stdout, re.M)
        res = m.group(1) if m else 'no result (rc %d): %s' % (r.returncode, r.stderr[-300:])
        if isinstance(helper_rc, int) and not late_baseline:   # the gate compares the factory CIL with the candidate
            args = (d / 'helper-args').read_text().splitlines() if (d / 'helper-args').exists() else None
            want = [str(d / 'verify/baseline.cil'), str(d / 'new.cil'), str(d / 'verify'), copy]
            if args != want:
                res = 'helper called with %r, want %r' % (args, want)
        return (res, r.stdout) if logs else res


def run_guard(pol, baseline_rel, symlink=False, exists=True, verify_root=True, work=True):
    """compile_selinux_policy.sh's factory-baseline guard, run as is (from its comment to the end of its 'fi'): the
    build's work dir and verify root under a temp ADAPTER_OUT; baseline_rel is where SELINUX_POLICY_BASELINE points
    (relative to it), optionally through a symlink placed outside.  Returns (rc, refused message seen)."""
    g = pol.index('# The factory baseline must not be one of this build')
    g_end = pol.index('\ndone\n', pol.index('for d in "$WORK" "$VERIFY_ROOT"; do', g)) + 6
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        o = d / 'out'
        for sub in (('oh-service/selinux',) if work else ()) + ('factory',) + (('oh-service/selinux-verify/run.abc123',) if verify_root else ()):
            (o / sub).mkdir(parents=True)
        target = o / baseline_rel   # pathlib squeezes "//": the guard is given the string as written (raw)
        raw = '%s/%s' % (o, baseline_rel)
        if exists:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('x')
        b = raw
        if symlink:
            b = d / 'link.31'
            b.symlink_to(target)
        script = ('log_error() { echo "LOG_ERROR $*"; }\nADAPTER_OUT=%s BASELINE=%s\nWORK="$ADAPTER_OUT/oh-service/selinux"\n'
                  'VERIFY_ROOT="$ADAPTER_OUT/oh-service/selinux-verify"\n%s\necho PASSED\n' % (o, b, pol[g:g_end]))
        r = subprocess.run(['bash', '-c', script], capture_output=True, text=True)
        return r.returncode, 'refusing' in r.stdout and 'PASSED' not in r.stdout


def run_prune(pol, olds, root_link=False):
    """compile_selinux_policy.sh's verify-dir creation and pruning, run as is: VERIFY_ROOT holds `olds` older run
    dirs (oldest first), a non-run dir, a regular file run.file and a symlink run.link to a dir outside (root_link:
    VERIFY_ROOT itself is a symlink to that layout).  Returns (entries left other than this run, this run kept and
    $WORK/verify -> it, removals logged)."""
    import time
    g = pol.index('VERIFY=$(mktemp -d "$VERIFY_ROOT/run.XXXXXX")')
    g_end = pol.index('\nfi\n', pol.index('if [ -L "$VERIFY_ROOT" ]; then', g)) + 4
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        real, w, outside = d / 'verify-real', d / 'selinux', d / 'outside'
        for x in (real, w, outside):
            x.mkdir()
        vr = d / 'selinux-verify'
        if root_link:
            vr.symlink_to(real)
        else:
            vr = real
        now = time.time()
        for i in range(olds):
            x = real / ('run.old%02d' % i)
            x.mkdir()
            os.utime(x, (now - 1000 + i * 10, now - 1000 + i * 10))
        (real / 'not-a-run').mkdir()
        (real / 'run.file').write_text('x')
        (real / 'run.link').symlink_to(outside)
        os.utime(real / 'run.file', (now - 5000, now - 5000))
        script = ('log_error() { echo "LOG_ERROR $*"; }; log_warn() { echo "LOG_WARN $*"; }; log_info() { echo "LOG_INFO $*"; }\n'
                  'VERIFY_ROOT=%s WORK=%s\n%s\necho "VERIFY=$VERIFY"\n' % (vr, w, pol[g:g_end]))
        r = subprocess.run(['bash', '-c', script], capture_output=True, text=True)
        m = re.search(r'^VERIFY=(.*)$', r.stdout, re.M)
        cur = Path(m.group(1)).name if m else None
        left = sorted(x.name for x in real.iterdir())
        return ([x for x in left if x != cur],
                bool(cur and cur in left and (w / 'verify').resolve() == (real / cur).resolve()),
                len(re.findall(r'^LOG_INFO pruning old verify dir ', r.stdout, re.M)))


def fake_awk(td, name, body):
    p = td / name
    p.write_text('#!/bin/sh\n' + body + '\n')
    p.chmod(0o755)
    return str(p)


def main():
    if not HELPER.is_file():
        print('FAIL helper missing: %s' % HELPER); return 1
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        found = awks()
        print('awks on this host: %s' % ', '.join('%s=%s' % a for a in found))
        check('at least one awk found', bool(found), True)
        for label, awk in found:
            per_awk(td, label, awk)
        K = known_lines()
        check('the known file lists the 8 ECS-revision lines', len(K), 8)
        fact = td / 'factory.31'
        fact.write_bytes(b'factory-fixture')
        good = KNOWN.read_text()
        kh = helper_with_known(td, for_factory(good, b'factory-fixture'))
        res = {label: per_awk_known(td, awk, kh, fact) for label, awk in found}
        if found:
            first = res[found[0][0]]
            for i, k in enumerate(K):
                check('known gap %d lost alone passes: %s' % (i, k), first['alone-%d' % i], (0, [k], [k], []))
            check('all known gaps lost together pass', first['all'], (0, 8, []))
            check('a 9th lost line fails, naming only it', first['ninth'],
                  (1, ['(allow appspawn dev_file (dir (create)))'], 8))
            check('known lines not lost: pass, each named as a notice', first['none'], (0, True, True))
            check('every awk gives the same known-gap results (%s)' % ', '.join(res), all(v == first for v in res.values()), True)
        kbase = BASE + ''.join(l + '\n' for l in K)
        rc, _, _, _, err = gate(td, kbase, BASE, factory=fact)
        check('the real list (da472de0) does not excuse losses against another factory policy, and says so',
              (rc, len(gate.extra['lost_unexplained'] or []), 'does not apply' in err), (1, 8, True))
        rc, _, _, _, err = gate(td, kbase, BASE, helper=kh)
        check('no factory policy given: the list excuses nothing, and says so',
              (rc, len(gate.extra['lost_unexplained'] or []), 'does not apply' in err), (1, 8, True))
        for name, text in (('no factory line', re.sub(r'^factory\t.*\n', '', good, flags=re.M)),
                           ('two factory lines', good + 'factory\t' + '0' * 64 + '\n'),
                           ('a factory line that is not a sha256', re.sub(r'^factory\t[0-9a-f]{64}$', 'factory\tda472de0', good, flags=re.M))):
            rc, _, _, _, err = gate(td, BASE, BASE, helper=helper_with_known(td, text), factory=fact)
            check('known file with %s (re-pinned) -> exit 2' % name, (rc, 'lost-rule gate' in err), (2, True))
        nouniq = td / 'nouniq'
        nouniq.mkdir()
        for tool in ('awk', 'mawk', 'sort', 'comm', 'mkdir', 'rm', 'basename', 'cat', 'grep', 'cp', 'dirname',
                     'sha256sum', 'shasum', 'perl', 'wc', 'tr', 'sed', 'bash', 'env'):
            w = shutil.which(tool)
            if w:
                (nouniq / tool).symlink_to(w)
        rc, _, _, _, err = gate(td, BASE, BASE, helper=kh, factory=fact, path=str(nouniq))
        check('uniq missing -> exit 2, never a pass', (rc, 'uniq failed' in err), (2, True))
        for name, text, want_err in (
                ('edited (one character)', good.replace('ECS', 'ECs', 1), 'not the pinned one'),
                ('missing', None, 'missing or unreadable')):
            rc, _, _, _, err = gate(td, BASE, BASE, helper=helper_with_known(td, text, pin=False), factory=fact)
            check('known file %s -> exit 2' % name, (rc, want_err in err), (2, True))
        first_entry = next(l for l in good.splitlines() if l.startswith('(allow '))   # a rule line, not the factory line
        for name, extra in (('an entry without a tab', '(allow a b (c (d)))\n'),
                            ('an entry without a reason', '(allow a b (c (d)))\t\n'),
                            ('an entry that is not a CIL line', 'allow a b c d\treason\n'),
                            ('a bare keyword', '(allow)\treason\n'),
                            ('unbalanced parentheses', '(allow a b (c (d))\treason\n'),
                            ('two top-level forms', '(allow a )(b)\treason\n'),
                            ('a NUL byte', '(allow a b (c (d)))\treas\x00on\n'),
                            ('a line listed twice', first_entry + '\n')):
            for fname, f in (('the list applies', fact), ('another factory: the list does not apply', HELPER)):
                rc, _, _, _, err = gate(td, BASE, BASE, helper=helper_with_known(td, for_factory(good, b'factory-fixture') + extra), factory=f)
                check('known file with %s (re-pinned; %s) -> exit 2' % (name, fname), (rc, 'lost-rule gate' in err), (2, True))
        lost_line = '(allow appspawn dev_file (dir (create)))'
        rc, _, _, _, _ = gate(td, BASE, BASE.replace('(write create getattr)', '(write getattr)'),
                              helper=helper_with_known(td, for_factory(good, b'factory-fixture')
                                                       + '(allow appspawn * (dir (create)))\tpattern\n'
                                                       + '(allow appspawn dev_file (dir (.*)))\tregex\n'), factory=fact)
        check('pattern-looking entries excuse nothing but their exact text', (rc, gate.extra['lost_unexplained']), (1, [lost_line]))
        for name, body in (('awk-fails', 'echo "awk: line 3: syntax error at or near ," >&2; exit 2'),
                           ('awk-silent', 'exit 0'),
                           ('awk-prints-then-fails', 'cat "$2"; exit 1')):
            rc, _, _, _, err = gate(td, BASE, BASE, fake_awk(td, name, body))
            check('stand-in %s: the gate cannot decide (exit 2), never passes' % name, rc, 2)
        bindir = td / 'nogrep'
        bindir.mkdir()
        for tool in ('awk', 'mawk', 'sort', 'comm', 'mkdir', 'rm', 'basename', 'cat'):
            w = shutil.which(tool)
            if w:
                (bindir / tool).symlink_to(w)
        # fails only for the booleanif scan's pattern, so the earlier blank-CIL grep passes and the scan is reached
        (bindir / 'grep').write_text('#!/bin/sh\nfor a in "$@"; do [ "$a" = "^(booleanif" ] && exit 127; done\nexec %s "$@"\n'
                                     % shutil.which('grep')); (bindir / 'grep').chmod(0o755)
        b_, n_, o_ = td / 'base.cil', td / 'new.cil', td / 'out-nogrep'
        b_.write_text(BASE); n_.write_text(BASE)
        r = subprocess.run(['/bin/bash', str(HELPER), str(b_), str(n_), str(o_)], capture_output=True, text=True,
                           env={'PATH': str(bindir), 'BUILD_INNER_INVOKED': '1'})
        check('grep failing (rc 127) in the booleanif scan -> exit 2, never a pass',
              (r.returncode, 'cannot scan' in r.stderr and 'grep rc=127' in r.stderr), (2, True))
        rc, _, _, _, _ = gate(td, None, BASE)
        check('missing baseline CIL -> exit 2', rc, 2)
        rc, _, _, _, _ = gate(td, '', BASE)
        check('empty baseline CIL -> exit 2', rc, 2)
        rc, _, _, _, err = gate(td, '\n\n  \n', BASE)
        check('blank (newline / space only) baseline CIL -> exit 2', (rc, 'blank CIL' in err), (2, True))
        rc, _, _, _, err = gate(td, BASE, '\n')
        check('blank (newline only) candidate CIL -> exit 2', (rc, 'blank CIL' in err), (2, True))
        rc, _, _, _, err = gate(td, BASE, BASE, inner=False)
        check('guard without BUILD_INNER_INVOKED -> exit 2', (rc, '[GUARD]' in err), (2, True))

    pol = POLICY.read_text()
    check('compile_selinux_policy.sh calls selinux_lost_rules.sh', 'selinux_lost_rules.sh" "$VERIFY/baseline.cil" "$NEW_CIL" "$VERIFY" "$FACTORY"' in pol, True)
    for helper_rc, want in ((0, '0'), (1, '1'), (2, '1'), (3, '1'), (None, '1')):
        check('compile_selinux_policy.sh factory decompile + section 5d, run as is: helper %s -> VERIFY_FAIL=%s'
              % ('missing (rc 127)' if helper_rc is None else 'rc %d' % helper_rc, want), run_gate(pol, helper_rc), want)
    for cp_mode, want in (("ok", '0'), ("partial", '1'), ("blank", '1'), ("silent", '1')):
        check('compile_selinux_policy.sh with the real helper: factory checkpolicy %s -> VERIFY_FAIL=%s' % (cp_mode, want),
              run_gate(pol, "real", cp_mode), want)
    K = known_lines()
    kbase = BASE + ''.join(l + '\n' for l in K)
    res, out = run_gate(pol, "real", factory=kbase, new=BASE, logs=True)
    check('compile_selinux_policy.sh section 5d with the real helper: only known gaps lost -> VERIFY_FAIL=0, a WARN naming them',
          (res, bool(re.search(r'^LOG_WARN \s*8 factory line\(s\) lost, all known gaps', out, re.M)), 'LOG_OK no factory rule lost' in out),
          ('0', True, False))
    import hashlib
    csha = hashlib.sha256(b'candidate').hexdigest()
    rc, out, word, st, last = run_gate(pol, "real", factory=kbase, new=BASE, publish=True)
    check('compile_selinux_policy.sh, real helper, through publish: a known-gaps-only candidate is not published (rc 0), '
          'the status says so with the count, the factory and the candidate sha, and the last log line says so',
          (rc, out, word, bool(st and re.search(r'known_gaps=8 factory=%s .*cand_sha=%s$' % (hashlib.sha256(b'x').hexdigest(), csha), st.strip())),
           bool(last and re.match(r'LOG_WARN POLICY NOT PUBLISHED \(known gaps only\): \S+/out\.31 unchanged$', last[0]))),
          (0, 'tracked', 'NOT_PUBLISHED', True, True))
    rc, out, word, st, _ = run_gate(pol, "real", factory=BASE, new=BASE, publish=True)
    check('compile_selinux_policy.sh, real helper, through publish: a candidate that lost nothing is published, status PUBLISHED',
          (rc, out, word), (0, 'candidate', 'PUBLISHED'))
    rc, out, word, st, _ = run_gate(pol, "real", factory=kbase, new=BASE.replace('(write create getattr)', '(write getattr)'), publish=True)
    check('compile_selinux_policy.sh, real helper, through publish: one more line lost -> rc 1, not published, status FAILED',
          (rc, out, word), (1, 'tracked', 'FAILED'))
    rc, out, word, _, _ = run_gate(pol, 2, publish=True)
    check('compile_selinux_policy.sh through publish: helper rc 2 (undecidable) -> the script exits non-zero, not published, FAILED',
          (rc != 0, out, word), (True, 'tracked', 'FAILED'))
    rc, out, word, st, _ = run_gate(pol, 0, publish=True)
    check('compile_selinux_policy.sh through publish: helper rc 0 but no lost_known.txt -> undecidable: rc 1, not published, FAILED',
          (rc, out, word, bool(st and 'lost_known_unreadable' in st)), (1, 'tracked', 'FAILED', True))
    writes = [l for l in pol.splitlines() if '"$OUT_POLICY"' in l and not l.lstrip().startswith('#')]
    check('compile_selinux_policy.sh writes $OUT_POLICY in one place only, after the not-published exit',
          (writes, pol.index('cp "$CAND" "$OUT_POLICY"') > pol.index('POLICY NOT PUBLISHED (known gaps only)')),
          (['cp "$CAND" "$OUT_POLICY"'], True))
    for rel, symlink, exists, vroot, want in (
            ('factory/policy.31', False, True, True, (0, False)),
            ('oh-service/selinux/policy.31', False, True, True, (1, True)),
            ('oh-service/selinux-verify/run.abc123/policy.31.candidate', False, True, True, (1, True)),
            ('oh-service/selinux-verify/run.abc123/factory.31', True, True, True, (1, True)),
            ('oh-service/selinux/verify/policy.31.candidate', False, False, True, (1, True)),
            ('oh-service/selinux-verify/run.new/policy.31.candidate', False, False, False, (1, True)),
            ('factory/../oh-service/selinux/x/../policy.31', False, False, True, (1, True)),
            ('factory/x/../../oh-service/selinux/policy.31', False, False, True, (1, True)),   # '..' leads into WORK
            ('factory/not-yet.31', False, False, True, (0, False))):
        check('compile_selinux_policy.sh baseline guard, run as is: SELINUX_POLICY_BASELINE -> %s%s%s%s -> %s'
              % (rel, ' (through a symlink)' if symlink else '', '' if exists else ' (not there yet)',
                 '' if vroot else ' (no verify root yet)', 'refused' if want[0] else 'accepted'),
              run_guard(pol, rel, symlink, exists, vroot), want)
    for rel in ('oh-service//selinux/verify/policy.31.candidate', 'oh-service/selinux-verify///run.x/policy.31.candidate'):
        check('compile_selinux_policy.sh baseline guard: repeated slashes, no oh-service yet: %s -> refused' % rel,
              run_guard(pol, rel, exists=False, verify_root=False, work=False), (1, True))
    check('compile_selinux_policy.sh: a baseline absent at the copy step and written later is never read; 5d refuses',
          run_gate(pol, 0, late_baseline=True), '1')
    check('compile_selinux_policy.sh verify dirs, run as is: 5 older runs -> the newest 3 kept, this run among them, '
          'other entries untouched, $WORK/verify -> this run',
          run_prune(pol, 5), (['not-a-run', 'run.file', 'run.link', 'run.old03', 'run.old04'], True, 3))
    check('compile_selinux_policy.sh verify dirs: VERIFY_ROOT a symlink -> nothing pruned',
          run_prune(pol, 5, root_link=True),
          (['not-a-run', 'run.file', 'run.link', 'run.old00', 'run.old01', 'run.old02', 'run.old03', 'run.old04'], True, 0))
    fl = [l.split('\t', 1)[1] for l in KNOWN.read_text().splitlines() if l.startswith('factory\t')]
    check('the shipped known list names the factory policy (FACTORY_POLICY_SHA256) by its sha256',
          fl, [FACTORY_POLICY_SHA256])
    check('compile_selinux_policy.sh section 5d with the real helper: known gaps + one more line lost -> VERIFY_FAIL=1',
          run_gate(pol, "real", factory=kbase, new=BASE.replace('(write create getattr)', '(write getattr)')), '1')
    check('compile_selinux_policy.sh has no inline splitter left', 'split_perms' in pol, False)
    gawkisms = []
    for top in ('build', 'deploy', 'tool'):
        for f in (ROOT / top).rglob('*.sh'):
            for i, l in enumerate(f.read_text(errors='replace').splitlines(), 1):
                if re.search(r'\bmatch\(\s*[^(),]+,\s*/[^/]*/\s*,\s*[A-Za-z_]+\s*\)', l):
                    gawkisms.append('%s:%d' % (f.relative_to(ROOT), i))
    check('no shell script uses the gawk-only three-argument match()', gawkisms, [])

    print('passed=%d failed=%d' % (PASSED, FAILED))
    print('host_selinux_lost_rules_test: %s' % ('PASS' if FAILED == 0 else 'FAIL'))
    return 0 if FAILED == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
