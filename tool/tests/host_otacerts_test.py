#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the otacerts group (R-AOSP-011): build/build_aosp_fwk.sh --group=otacerts and
build/inner/aosp_fwk/compile_fw_otacerts.sh, run for real in a fixture tree (2026-11-19, Master #153 B1).

The fixture is a copy of this repo's build/ plus a stand-in AOSP tree: the stock module definition
(build/make/target/product/security/Android.bp, name "otacerts"), a test certificate, and a build/envsetup.sh whose
lunch / m are stubs -- m logs that it ran and writes the module's intermediate zip the way soong_zip -j would.
The Phase 0 dry-run uses a one-target manifest pinned to the fixture source and runs the real admission,
verification and staging logic against a writable fixture AOSP tree. The other cases isolate the group
helper with NO_APPLY=1.

1. --dry-run on the public entry writes nothing: exit 0, m never runs, no out/aosp_fwk/otacerts, and every file of the
   fixture (adapter tree and AOSP tree) is byte-identical afterwards; the would-be operations are printed.
   Phase 0 rejects both a changed input signature and a wrong staged-target digest before writes.
2. --preflight-only: exit 0, m never runs, nothing written.
3. A real group build: m otacerts runs once, out/aosp_fwk/otacerts/otacerts.zip is the module's zip, the check passes.
4. The content guard: an extra zip entry, or a certificate that differs from the source, fails the build.
5. The default-certificate guard: a PRODUCT_DEFAULT_DEV_CERTIFICATE assignment in the repo product file or in the copy
   installed in the AOSP tree fails the preflight; a comment naming the variable does not (CI host run ota2).
--selftest-mutations: each mutation of the group helper or Phase 0 copy must make the test fail.
Needs bash >= 4 (build/config.sh uses declare -A): TEST_BASH, else bash on PATH; without it the test SKIPs (rc 77,
hostreq.py), and a TEST_BASH that is not bash >= 4 FAILS (T63).
Run: python3 tool/tests/host_otacerts_test.py [--selftest-mutations]
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = 'build/build_aosp_fwk.sh'
HELPER = 'build/inner/aosp_fwk/compile_fw_otacerts.sh'
PHASE0 = 'build/inner/apply_aosp_fwk_patches.sh'
PATCH_SOURCE = 'src/framework/zygote-x/java/OhZygoteConnection.java'
FIXTURE_SOURCE = b'// Phase 0 source copy fixture\n'
PHASE0_MARKER = 'aosp/.adapter_applied/aosp_fwk'
PATCH_TARGET = 'frameworks/base/core/java/com/android/internal/os/OhZygoteConnection.java'
PHASE0_MANIFEST = 'build/inner/aosp_fwk/aosp-fwk-fb6bbb9e.sha256'
PHASE0_SIGNATURE = 'fb6bbb9e6c1d3b99685afa24cba91a7e'
PHASE0_DRY_RUN_GATE = '        if [ "${DRY_RUN:-0}" = 1 ]; then\n            return 0\n        fi'
DARWIN_GNUBIN = '/opt/homebrew/opt/coreutils/libexec/gnubin'
BASH = os.environ.get('TEST_BASH') or shutil.which('bash')
SEC = 'build/make/target/product/security'
PEM = '-----BEGIN CERTIFICATE-----\nZml4dHVyZSB0ZXN0IGtleQ==\n-----END CERTIFICATE-----\n'
BP = 'otacerts_zip {\n    name: "otacerts",\n    relative_install_path: "security",\n    filename: "otacerts.zip",\n}\n'
# lunch / m stand-ins.  m logs its arguments and writes the intermediate zip: one entry testkey.x509.pem
# (FIXTURE_EXTRA=1 adds a second entry; FIXTURE_BADCERT=1 stores other bytes).
ENVSETUP = r'''lunch() { return 0; }
m() {
    echo "m $*" >> "$ADAPTER_ROOT/m.log"
    local d=out/soong/.intermediates/build/make/target/product/security/otacerts/android_common
    mkdir -p "$d"
    python3 - "$d/otacerts.zip" <<'PY'
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    data = open("build/make/target/product/security/testkey.x509.pem", "rb").read()
    if os.environ.get("FIXTURE_BADCERT") == "1":
        data = data.replace(b"Zml4", b"QUJD")
    z.writestr("testkey.x509.pem", data)
    if os.environ.get("FIXTURE_EXTRA") == "1":
        z.writestr("extra.x509.pem", data)
PY
}
'''


def pin_phase0_fixture(td, source, wrong_target_digest):
    """Set the roster and digests in the private helper copy, leaving its guards intact."""
    helper = td / PHASE0
    script = helper.read_text()
    for name, entries in (('FWK_PATCHES', ''), ('FWK_COPIES', f'        "{PATCH_SOURCE}|{PATCH_TARGET}"\n')):
        script, matches = re.subn(rf'^    local {name}=\(\n.*?^    \)$',
                                  lambda _: f'    local {name}=(\n{entries}    )',
                                  script, flags=re.M | re.S)
        if matches != 1:
            raise ValueError(f'expected one Phase 0 fixture roster for {name}')
    if script.count(PHASE0_SIGNATURE) != 1 or script.count('local -r manifest_count=19') != 1:
        raise ValueError('Phase 0 fixture pins no longer match the real helper')
    target_digest = '0' * 64 if wrong_target_digest else hashlib.sha256(source).hexdigest()
    (td / PHASE0_MANIFEST).write_text(f'{target_digest}  {PATCH_TARGET}  -\n')
    helper.write_text(script.replace(PHASE0_SIGNATURE, hashlib.md5(source, usedforsecurity=False).hexdigest())
                      .replace('local -r manifest_count=19', 'local -r manifest_count=1'))


def fixture(root, td, installed_mk=None, repo_mk_extra='', apply_phase0=False, corrupt_phase0=False,
            wrong_target_digest=False):
    shutil.copytree(root / 'build', td / 'build')
    if repo_mk_extra:
        with open(td / 'build/aosp-product/oh_adapter.mk', 'a') as f:
            f.write(repo_mk_extra)
    if apply_phase0:
        (td / 'aosp' / PATCH_TARGET).parent.mkdir(parents=True)
        patch_source = td / PATCH_SOURCE
        patch_source.parent.mkdir(parents=True)
        patch_source.write_bytes(FIXTURE_SOURCE)
        pin_phase0_fixture(td, FIXTURE_SOURCE, wrong_target_digest)
        if corrupt_phase0:
            patch_source.write_bytes(FIXTURE_SOURCE + b'// changed after pinning\n')
    a = td / 'aosp'
    (a / SEC).mkdir(parents=True)
    (a / SEC / 'Android.bp').write_text(BP)
    (a / SEC / 'testkey.x509.pem').write_text(PEM)
    (a / 'build/envsetup.sh').write_text(ENVSETUP)
    if installed_mk is not None:
        (a / 'device/adapter/oh_adapter').mkdir(parents=True)
        (a / 'device/adapter/oh_adapter/oh_adapter.mk').write_text(installed_mk)


def snapshot(td):
    out = {}
    for p in sorted(td.rglob('*')):
        if p.is_file() or p.is_symlink():
            out[str(p.relative_to(td))] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'link'
        elif p.is_dir():
            out[str(p.relative_to(td)) + '/'] = 'dir'
    return out


def run_group(root, *args, extra_env=None, apply_phase0=False, corrupt_phase0=False,
              wrong_target_digest=False, **fx):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        fixture(root, td, apply_phase0=apply_phase0, corrupt_phase0=corrupt_phase0,
                wrong_target_digest=wrong_target_digest, **fx)
        before = snapshot(td)
        env = dict(os.environ, NO_APPLY='0' if apply_phase0 else '1',
                   ADAPTER_ROOT=str(td), AOSP_ROOT=str(td / 'aosp'), OH_ROOT='/nonexistent-oh',
                   JOBS='2', **(extra_env or {}))
        if sys.platform == 'darwin':
            env['PATH'] = DARWIN_GNUBIN + os.pathsep + env['PATH']
        r = subprocess.run([BASH, str(td / SCRIPT), '--group=otacerts', '--no-boot-image'] + list(args), cwd=str(td),
                           env=env, capture_output=True, text=True, timeout=120)
        after = snapshot(td)
        out = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + r.stderr)
        m_log = (td / 'm.log').read_text() if (td / 'm.log').exists() else ''
        z = td / 'out/aosp_fwk/otacerts/otacerts.zip'
        zbytes = z.read_bytes() if z.exists() else None
        inter = td / 'aosp/out/soong/.intermediates/build/make/target/product/security/otacerts/android_common/otacerts.zip'
        ibytes = inter.read_bytes() if inter.exists() else None
        changed = sorted(set(before.items()) ^ set(after.items()))
        return r.returncode, out, m_log, zbytes, ibytes, changed


def check(root):
    fails = []
    rc, out, m_log, z, _, changed = run_group(root, '--dry-run')
    if rc != 0 or m_log or z is not None or changed or '[DRY-RUN] would: (cd' not in out:
        fails.append('FAIL --dry-run on the public entry must write nothing: rc %d, m ran %r, zip %s, changed %s: %s'
                     % (rc, m_log.strip(), z is not None, [c[0] for c in changed][:6], out.strip()[-300:]))
    rc, out, m_log, z, _, changed = run_group(root, '--dry-run', apply_phase0=True)
    if (rc != 0 or m_log or z is not None or changed or 'Phase 0: apply AOSP framework' not in out
            or '[DRY-RUN] would: (cd' not in out):
        fails.append('FAIL Phase 0 dry-run must verify the pinned fixture without writing: rc %d, changed %s: %s'
                     % (rc, [c[0] for c in changed][:6], out.strip()[-300:]))
    rc, out, m_log, z, inter, changed = run_group(root, apply_phase0=True)
    published = {
        'aosp/' + PATCH_TARGET: hashlib.sha256(FIXTURE_SOURCE).hexdigest(),
        PHASE0_MARKER: hashlib.sha256(hashlib.md5(FIXTURE_SOURCE, usedforsecurity=False).hexdigest()
                                     .encode('ascii') + b'\n').hexdigest(),
    }
    if (rc != 0 or not re.fullmatch(r'm -j\d+ otacerts\n', m_log) or z is None or z != inter
            or any(entry not in changed for entry in published.items())):
        fails.append('FAIL normal Phase 0 must publish the exact target and marker, then build: rc %d, changed %s: %s'
                     % (rc, [c[0] for c in changed][:6], out.strip()[-300:]))
    rc, out, m_log, z, _, changed = run_group(root, apply_phase0=True, corrupt_phase0=True)
    if (rc != 1 or m_log or z is not None or changed or '===== group: otacerts =====' in out
            or 'patch inputs do not match the pinned target manifest' not in out):
        fails.append('FAIL Phase 0 must refuse changed fixture input before writes: rc %d, changed %s: %s'
                     % (rc, [c[0] for c in changed][:6], out.strip()[-300:]))
    for args in ((), ('--dry-run',)):
        rc, out, m_log, z, _, changed = run_group(root, *args, apply_phase0=True, wrong_target_digest=True)
        if (rc != 1 or m_log or z is not None or changed or '===== group: otacerts =====' in out
                or '[DRY-RUN] would: (cd' in out or f'target digest mismatch: {PATCH_TARGET}' not in out):
            fails.append('FAIL Phase 0 must reject a staged-target digest mismatch before publication '
                         '(dry-run=%s): rc %d, changed %s: %s'
                         % (bool(args), rc, [c[0] for c in changed][:6], out.strip()[-300:]))
    rc, out, m_log, z, _, changed = run_group(root, '--preflight-only')
    if rc != 0 or m_log or z is not None or changed or 'preflight OK' not in out:
        fails.append('FAIL --preflight-only: rc %d, m ran %r, zip %s, changed %s: %s'
                     % (rc, m_log.strip(), z is not None, [c[0] for c in changed][:6], out.strip()[-300:]))
    rc, out, m_log, z, inter, _ = run_group(root)
    if not (rc == 0 and re.fullmatch(r'm -j\d+ otacerts\n', m_log) and z is not None and z == inter
            and 'check OK: one entry' in out):
        fails.append('FAIL group build: rc %d, m %r, zip %s (== module output %s): %s'
                     % (rc, m_log.strip(), z is not None, z == inter, out.strip()[-300:]))
    rc, out, _, _, _, _ = run_group(root, extra_env={'FIXTURE_EXTRA': '1'})
    if rc == 0 or 'unexpected entries' not in out:
        fails.append('FAIL an extra zip entry must fail the build: rc %d: %s' % (rc, out.strip()[-200:]))
    rc, out, _, _, _, _ = run_group(root, extra_env={'FIXTURE_BADCERT': '1'})
    if rc == 0 or 'differs from' not in out:
        fails.append('FAIL a certificate other than the source must fail the build: rc %d: %s' % (rc, out.strip()[-200:]))
    rc, out, m_log, _, _, _ = run_group(root, '--preflight-only',
                                        installed_mk='PRODUCT_DEFAULT_DEV_CERTIFICATE := vendor/x/releasekey\n')
    if rc == 0 or 'sets PRODUCT_DEFAULT_DEV_CERTIFICATE' not in out:
        fails.append('FAIL an assignment in the installed product file must fail the preflight: rc %d: %s' % (rc, out.strip()[-200:]))
    rc, out, _, _, _, _ = run_group(root, '--preflight-only', repo_mk_extra='PRODUCT_DEFAULT_DEV_CERTIFICATE ?= x/y\n')
    if rc == 0 or 'sets PRODUCT_DEFAULT_DEV_CERTIFICATE' not in out:
        fails.append('FAIL an assignment in the repo product file must fail the preflight: rc %d: %s' % (rc, out.strip()[-200:]))
    rc, out, _, _, _, _ = run_group(root, '--preflight-only',
                                    installed_mk='# no PRODUCT_DEFAULT_DEV_CERTIFICATE here: the AOSP test key\n')
    if rc != 0:
        fails.append('FAIL a comment naming PRODUCT_DEFAULT_DEV_CERTIFICATE must not fail the preflight: rc %d: %s'
                     % (rc, out.strip()[-200:]))
    return fails


MUTATIONS = [   # name, old, new (in compile_fw_otacerts.sh unless specified below)
    ('--dry-run ignored (Master #153 B1)', '        --dry-run)        DRY_RUN=1 ;;\n', '        --dry-run)        ;;\n'),
    ('dry run stops after the output dir is made', 'if [ "$DRY_RUN" = "1" ]; then\n    log "[DRY-RUN] would: mkdir -p $FW_OUT"',
     'mkdir -p "$FW_OUT"\nif [ "$DRY_RUN" = "1" ]; then\n    log "[DRY-RUN] would: mkdir -p $FW_OUT"'),
    ('--preflight-only ignored', '[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }\n', ''),
    ('extra entries accepted', '[ "$entries" = "testkey.x509.pem" ] || fail', '[ -n "$entries" ] || fail'),
    ('certificate not compared', '    || fail "testkey.x509.pem in the zip differs from $DEV_CERT_PEM"', '    || true'),
    ('dev-certificate check matches comments', "grep -qE '^[[:space:]]*PRODUCT_DEFAULT_DEV_CERTIFICATE[[:space:]]*[:?+]?='",
     "grep -q 'PRODUCT_DEFAULT_DEV_CERTIFICATE'"),
    ('installed product file not checked', 'for mk in "$ADAPTER/build/aosp-product/oh_adapter.mk" "$AOSP/device/adapter/oh_adapter/oh_adapter.mk"; do',
     'for mk in "$ADAPTER/build/aosp-product/oh_adapter.mk"; do'),
    ('Phase 0 publishes during dry-run', PHASE0_DRY_RUN_GATE, ''),
    ('Phase 0 admits input after its pin changed',
     f'    if [ "$sig" != "{PHASE0_SIGNATURE}" ]; then',
     f'    if false && [ "$sig" != "{PHASE0_SIGNATURE}" ]; then'),
    ('Phase 0 skips staged-target verification in normal mode',
     '        _fwk_verify_targets "" "$stage" || return 1',
     '        if [ "${DRY_RUN:-0}" = 1 ]; then _fwk_verify_targets "" "$stage" || return 1; fi'),
    ('Phase 0 silently writes during dry-run', PHASE0_DRY_RUN_GATE,
     PHASE0_DRY_RUN_GATE.replace('            return 0',
                                '            mkdir -p "$marker_dir" 2>/dev/null || :\n            return 0')),
    ('Phase 0 skips staged-target verification in dry-run',
     '        _fwk_verify_targets "" "$stage" || return 1\n' + PHASE0_DRY_RUN_GATE,
     PHASE0_DRY_RUN_GATE + '\n        _fwk_verify_targets "" "$stage" || return 1'),
    ('Phase 0 exits before normal publication', PHASE0_DRY_RUN_GATE,
     '        return 0'),
    ('Group runs before Phase 0 verifies inputs',
     '        apply_aosp_fwk_patches             ||',
     '        bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_otacerts.sh" "${GFORWARD[@]}" || exit 1\n'
     '        apply_aosp_fwk_patches             ||'),
]
MUTATION_FILES = {name: PHASE0 for name, _, _ in MUTATIONS if name.startswith('Phase 0 ')}
MUTATION_FILES['Group runs before Phase 0 verifies inputs'] = SCRIPT


def main():
    global BASH
    BASH = hostreq.bash4('host_otacerts_test.py', 'build/config.sh uses declare -A')
    fails = check(ROOT)
    for f in fails:
        print(f)
    n = 13
    print('passed=%d failed=%d' % (n - len(fails), len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, a, b in MUTATIONS:
            path = MUTATION_FILES.get(name, HELPER)
            src = (ROOT / path).read_text()
            if src.count(a) != 1:
                print('MUTATION BADPAT %s (%d)' % (name, src.count(a)))
                survived += 1
                continue
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                shutil.copytree(ROOT / 'build', td / 'build')
                (td / path).write_text(src.replace(a, b))
                f2 = check(td)
            survived += 0 if f2 else 1
            print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0][:110]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        if survived:
            fails.append('mutation survived')
    print('host_otacerts_test: %s' % ('FAIL' if fails else 'PASS'))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
