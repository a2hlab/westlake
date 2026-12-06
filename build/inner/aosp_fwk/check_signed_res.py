#!/usr/bin/env python3
"""check_signed_res.py UNSIGNED SIGNED -- the signed framework-res must be the unsigned one plus a signature.

Every entry of UNSIGNED is in SIGNED with byte-identical content (resources.arsc, AndroidManifest.xml, res/...), and
SIGNED has nothing more outside META-INF/ (where the v1 JAR signature lives; v2 / v3 live in the APK signing block,
outside the zip entries).  Exit 0 when that holds, 1 otherwise (compile_fw_res.sh fails the build), 2 on bad usage.
R-ADP-062: signing must never change a resource the zygote or an app loads.
"""
import hashlib
import sys
import zipfile


def digests(path):
    out = {}
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            with z.open(info) as f:
                h = hashlib.sha256()
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            out[info.filename] = h.hexdigest()
    return out


def check(unsigned, signed):
    """The list of problems (empty: the signed file is the unsigned one plus a signature)."""
    u, s = digests(unsigned), digests(signed)
    problems = []
    for name, d in sorted(u.items()):
        if name.startswith('META-INF/'):
            problems.append('unsigned input already has %s' % name)
        elif name not in s:
            problems.append('missing in the signed file: %s' % name)
        elif s[name] != d:
            problems.append('content differs: %s' % name)
    for name in sorted(set(s) - set(u)):
        if not name.startswith('META-INF/'):
            problems.append('added outside META-INF/: %s' % name)
    return problems, len(u)


def main(argv):
    if len(argv) != 3:
        print('usage: check_signed_res.py UNSIGNED SIGNED', file=sys.stderr)
        return 2
    problems, n = check(argv[1], argv[2])
    for p in problems:
        print('[check_signed_res] FAIL %s' % p)
    if problems:
        return 1
    print('[check_signed_res] OK: %d entries byte-identical, only META-INF/ added' % n)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
