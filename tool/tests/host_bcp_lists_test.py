#!/usr/bin/env python3
"""Host test: the boot class path lists that must never drift (DeepSeek #140; R-ADP-074 A-1 made it 31 jars).

The runtime BCP is written down in four places:
  1. zygote-x  src/framework/zygote-x/src/oh_zygote_env.h          kBootClasspath          (BOOTCLASSPATH of every app)
  2. installd  src/framework/app-bridge/package-manager/jni/apk_installer.h  DEX2OAT_BOOTCLASSPATH (what dex2oat compiles
               every app against; its checksum list is in each odex)
  3. zygote-x  kDex2oatBootClasspath                                                     (the boot image's BCP)
  4. build     build/inner/gen_boot_image.sh  JARS="core-oj.jar ..."                     (the jars the image is built from)
Checks: 1 and 2 are the same list (order included) with no duplicate; 3 is a prefix of 1 (ART: the image BCP must be
a prefix of the runtime BCP, image_space.cc); 4 names exactly 3's jars in 3's order; every entry is a
/system/android/framework/*.jar that deploy/deploy_manifest.tsv deploys.
--selftest-mutations: each mutation must make the test fail.
Run: python3 tool/tests/host_bcp_lists_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import os  # noqa: E402  (T194)
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
ZYG = 'src/framework/zygote-x/src/oh_zygote_env.h'
APK = 'src/framework/app-bridge/package-manager/jni/apk_installer.h'
GEN = 'build/inner/gen_boot_image.sh'
MAN = 'deploy/deploy_manifest.tsv'


def c_list(text, name):
    """the colon list of a C string constant `name` (adjacent literals concatenated); None when absent"""
    m = re.search(r'\b%s(?:\[\])?\s*=\s*((?:\s*"[^"]*")+)\s*;' % re.escape(name), text)
    if not m:
        return None
    return ''.join(re.findall(r'"([^"]*)"', m.group(1))).split(':')


def check(root):
    fails = []
    zyg = (root / ZYG).read_text()
    boot = c_list(zyg, 'kBootClasspath')
    image = c_list(zyg, 'kDex2oatBootClasspath')
    apk = c_list((root / APK).read_text(), 'DEX2OAT_BOOTCLASSPATH')
    m = re.search(r'^\s*JARS="(core-oj\.jar[^"]*)"', (root / GEN).read_text(), re.M)
    gen = m.group(1).split() if m else None
    for name, v in (('kBootClasspath', boot), ('kDex2oatBootClasspath', image), ('DEX2OAT_BOOTCLASSPATH', apk), ('gen_boot_image JARS', gen)):
        if not v:
            fails.append('FAIL cannot read %s' % name)
    if fails:
        return fails
    if boot != apk:
        fails.append('FAIL zygote kBootClasspath (%d) != apk_installer DEX2OAT_BOOTCLASSPATH (%d): first difference %s' % (
            len(boot), len(apk), next(((i, a, b) for i, (a, b) in enumerate(zip(boot, apk)) if a != b), 'length')))
    for name, v in (('kBootClasspath', boot), ('DEX2OAT_BOOTCLASSPATH', apk)):
        dup = sorted({x for x in v if v.count(x) > 1})
        if dup:
            fails.append('FAIL %s has duplicates: %s' % (name, dup))
        if image != v[:len(image)]:
            fails.append('FAIL the image BCP (kDex2oatBootClasspath, %d) is not a prefix of %s' % (len(image), name))
    if [p.rsplit('/', 1)[-1] for p in image] != gen:
        fails.append('FAIL gen_boot_image.sh JARS %s != the image BCP %s' % (gen, [p.rsplit('/', 1)[-1] for p in image]))
    dsts = set()
    for line in (root / MAN).read_text().splitlines():
        c = line.split('\t')
        if not line.startswith('#') and len(c) >= 3:
            dsts.add(c[2])
    for p in boot:
        if not re.fullmatch(r'/system/android/framework/[A-Za-z0-9._-]+\.jar', p):
            fails.append('FAIL BCP entry %r is not a /system/android/framework/*.jar' % p)
        elif p not in dsts:
            fails.append('FAIL BCP entry %s has no deploy_manifest.tsv row' % p)
    return fails


MUTATIONS = [
    ('apk_installer misses framework-wifi', APK, '        "/system/android/framework/framework-wifi.jar:"\n', ''),
    ('zygote misses framework-wifi', ZYG, '    "/system/android/framework/framework-wifi.jar:"\n', ''),
    ('tail order differs', ZYG, '    "/system/android/framework/framework-sdksandbox.jar:"\n    "/system/android/framework/framework-wifi.jar:"\n',
     '    "/system/android/framework/framework-wifi.jar:"\n    "/system/android/framework/framework-sdksandbox.jar:"\n'),
    ('duplicate entry in both lists', [(ZYG, '    "/system/android/framework/framework-wifi.jar:"\n',
                                        '    "/system/android/framework/framework-wifi.jar:"\n    "/system/android/framework/framework-wifi.jar:"\n'),
                                       (APK, '        "/system/android/framework/framework-wifi.jar:"\n',
                                        '        "/system/android/framework/framework-wifi.jar:"\n        "/system/android/framework/framework-wifi.jar:"\n')]),
    ('image BCP not a prefix', ZYG, 'inline constexpr char kDex2oatBootClasspath[] =\n    "/system/android/framework/core-oj.jar:"\n    "/system/android/framework/core-libart.jar:"',
     'inline constexpr char kDex2oatBootClasspath[] =\n    "/system/android/framework/core-libart.jar:"\n    "/system/android/framework/core-oj.jar:"'),
    ('gen_boot_image drops a jar', GEN, ' framework-sdkextensions.jar framework.jar"', ' framework.jar"'),
    ('BCP jar without a manifest row', MAN, 'framework-wifi.jar\tout/aosp_fwk/framework-wifi.jar\t/system/android/framework/framework-wifi.jar', 'framework-wifi.jar\tout/aosp_fwk/framework-wifi.jar\t/system/android/framework/framework-wifi-x.jar'),
]


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each edit in order, as the loop applies them
        for m in MUTATIONS:
            name, edits = m[0], (m[1] if isinstance(m[1], list) else [m[1:]])
            texts = {}
            for i, (f, a, b) in enumerate(edits, 1):
                t = texts.setdefault(f, (ROOT / f).read_text())
                if mutanchors.check(name if len(edits) == 1 else '%s, edit %d' % (name, i), t, a):
                    texts[f] = t.replace(a, b)
        mutanchors.done(sum(len(m[1]) if isinstance(m[1], list) else 1 for m in MUTATIONS))
    fails = check(ROOT)
    for f in fails:
        print(f)
    zyg = (ROOT / ZYG).read_text()
    print('BCP: %d jars, image prefix %d' % (len(c_list(zyg, 'kBootClasspath') or []), len(c_list(zyg, 'kDex2oatBootClasspath') or [])))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for m in MUTATIONS:
            name, edits = m[0], (m[1] if isinstance(m[1], list) else [m[1:]])
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (ZYG, APK, GEN, MAN):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                bad = False
                for f, a, b in edits:
                    s = (td / f).read_text()
                    if s.count(a) != 1:
                        print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                        bad = True
                        break
                    (td / f).write_text(s.replace(a, b))
                if bad:
                    survived += 1
                    continue
                f2 = check(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0][:110]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_bcp_lists_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
