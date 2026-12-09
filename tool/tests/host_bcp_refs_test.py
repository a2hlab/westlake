#!/usr/bin/env python3
"""Every type the adapter names must be defined by a jar on the boot class path.

oh-adapter-framework.jar is the last entry of BOOTCLASSPATH, so its classes resolve their references in the boot class
loader.  A reference to a class that no BCP jar defines fails at run time with ART's pre-allocated
"NoClassDefFoundError: Class not found using the boot class loader; no stack trace available" on the calling app
thread.  The adapter compiles against AOSP header jars, which still carry names framework.jar renames (the aconfig
Flags classes live there only as com.android.internal.hidden_from_bootclasspath.<package>.Flags), so javac cannot
catch it.  r10 shipped three such references and WeChat died of the first one it reached (r11 gate, 2026-11-22).

Checks (all against the pinned class list tool/tests/data/bcp_classes.txt.gz unless --bcp-out is given):
  1. the pinned list covers exactly the BCP jars of kBootClasspath (src/framework/zygote-x/src/oh_zygote_env.h)
     except oh-adapter-framework.jar itself;
  2. sources: every fully qualified android.* / com.android.* / dalvik.* / libcore.* type that the adapter's Java
     sources (src/framework/app-bridge, package adapter.*) name in imports or code resolves to a BCP class or to an
     adapter class;
  3. the jar: every type the dex files of out/app-bridge/oh-adapter-framework.jar (or --jar JAR) reference resolves to
     a BCP class or to a class the jar defines;
  4. built-in fixtures: a synthetic dex and source with a missing reference are reported, their resolvable twins are not.
ALLOWLIST must stay empty: fix the reference instead (adapter.core.BootFlags reads the aconfig flags).

Run: python3 tool/tests/host_bcp_refs_test.py [--jar JAR] [--bcp-out OUT_DIR] [--selftest-mutations]
     python3 tool/tests/host_bcp_refs_test.py --regen OUT_DIR   (rewrite the pinned list from a products tree's jars)
--bcp-out takes a products tree (an archived integration out/, or a build's out/) holding every BCP jar under
aosp_fwk/ or app-bridge/; with it, its own oh-adapter-framework.jar is the default --jar.
"""
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import os  # noqa: E402  (T194)
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = ROOT / 'src/framework/zygote-x/src/oh_zygote_env.h'
PINNED = ROOT / 'tool/tests/data/bcp_classes.txt.gz'
SOURCES = ROOT / 'src/framework/app-bridge'
ADAPTER_JAR = 'oh-adapter-framework.jar'
ALLOWLIST = frozenset()   # descriptors tolerated unresolved; must stay empty
SCOPE = re.compile(r'\b((?:android|com\.android|dalvik|libcore)(?:\.[a-z_][a-z0-9_]*)+(?:\.[A-Z][A-Za-z0-9_]*)+)')


# ---- dex -------------------------------------------------------------------------------------------------------
def uleb(b, o):
    r = s = 0
    while True:
        x = b[o]
        o += 1
        r |= (x & 0x7f) << s
        s += 7
        if x < 0x80:
            return r, o


def dex_tables(d):
    """(defined class descriptors, referenced type descriptors, {type: member names it owns})."""
    if d[:4] != b'dex\n':
        raise ValueError('not a dex file')
    sz, so, tz, to, pz, po, fz, fo, mz, mo, cz, co = struct.unpack_from('<12I', d, 0x38)

    def s(i):
        _, o = uleb(d, struct.unpack_from('<I', d, so + 4 * i)[0])
        return d[o:d.index(b'\0', o)].decode('utf-8', 'replace')
    types = [s(struct.unpack_from('<I', d, to + 4 * i)[0]) for i in range(tz)]
    members = {}
    for off, n in ((mo, mz), (fo, fz)):
        for i in range(n):
            c, _, name = struct.unpack_from('<HHI', d, off + 8 * i)
            members.setdefault(types[c], set()).add(s(name))
    defined = {types[struct.unpack_from('<I', d, co + 32 * i)[0]] for i in range(cz)}
    return defined, set(types), members


def jar_tables(path):
    defined, refs, members = set(), set(), {}
    with zipfile.ZipFile(path) as z:
        dexes = sorted(n for n in z.namelist() if re.fullmatch(r'classes\d*\.dex', n))
        if not dexes:
            raise ValueError('%s holds no classes*.dex' % path)
        for n in dexes:
            d, r, m = dex_tables(z.read(n))
            defined |= d
            refs |= r
            for k, v in m.items():
                members.setdefault(k, set()).update(v)
    return defined, refs, members


def class_type(desc):
    """The class descriptor a type descriptor needs loaded, or None for a primitive (array of primitive)."""
    base = desc.lstrip('[')
    return base if base.startswith('L') and base.endswith(';') else None


def unresolved_jar_refs(jar, bcp):
    defined, refs, members = jar_tables(jar)
    known = bcp | defined
    out = {}
    for t in refs:
        c = class_type(t)
        if c and c not in known and c not in ALLOWLIST:
            out[c] = sorted(members.get(c, ()))
    return out


# ---- BCP ---------------------------------------------------------------------------------------------------------
def bcp_jars():
    m = re.search(r'kBootClasspath\[\]\s*=\s*((?:"[^"]*"\s*)+);', BOOTSTRAP.read_text())
    if not m:
        raise ValueError('kBootClasspath not found in %s' % BOOTSTRAP)
    return [p.rsplit('/', 1)[-1] for p in ''.join(re.findall(r'"([^"]*)"', m.group(1))).split(':')]


def load_pinned():
    per_jar, classes = {}, set()
    with gzip.open(PINNED, 'rt') as f:
        for line in f:
            if line.startswith('#'):
                continue
            jar, desc = line.rstrip('\n').split('\t')
            per_jar[jar] = per_jar.get(jar, 0) + 1
            classes.add(desc)
    return per_jar, classes


def out_jar(out, name):
    for sub in ('aosp_fwk', 'app-bridge'):
        p = Path(out) / sub / name
        if p.is_file():
            return p
    return None


def load_out(out):
    """Classes of every BCP jar but the adapter's, read from a products tree."""
    per_jar, classes, missing = {}, set(), []
    for name in bcp_jars():
        if name == ADAPTER_JAR:
            continue
        p = out_jar(out, name)
        if p is None:
            missing.append(name)
            continue
        d = jar_tables(p)[0]
        per_jar[name] = len(d)
        classes |= d
    return per_jar, classes, missing


def regen(out):
    per_jar, _, missing = load_out(out)
    if missing:
        print('FAIL --regen %s: BCP jar(s) missing: %s' % (out, ', '.join(missing)))
        return 1
    src = Path(out).resolve()
    lines = ['# BCP classes of every kBootClasspath jar but %s, from %s/%s' % (ADAPTER_JAR, src.parent.name, src.name)]
    rows = []
    for name in bcp_jars():
        if name == ADAPTER_JAR:
            continue
        p = out_jar(out, name)
        lines.append('# %s sha256 %s classes %d' % (name, hashlib.sha256(p.read_bytes()).hexdigest(), per_jar[name]))
        rows += ['%s\t%s' % (name, c) for c in sorted(jar_tables(p)[0])]
    with gzip.GzipFile(PINNED, 'wb', mtime=0) as f:
        f.write(('\n'.join(lines + rows) + '\n').encode())
    print('wrote %s: %d classes from %d jars' % (PINNED, len(rows), len(per_jar)))
    return 0


# ---- sources -----------------------------------------------------------------------------------------------------
def code_only(text):
    """Java text with comments removed and string / char literals emptied."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            j = text.find('\n', i)
            i = n if j < 0 else j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            out.append(' ')
        elif text.startswith('"""', i):
            j = text.find('"""', i + 3)
            i = n if j < 0 else j + 3
            out.append('""')
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == '\\' else 1
            out.append(c + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def class_like(seg):
    return seg[:1].isupper() and (len(seg) == 1 or any(ch.islower() for ch in seg))


def unresolved_source_refs(text, names):
    """Fully qualified in-scope types named in a Java source that resolve to no known class (dotted, nested as '.')."""
    bad = set()
    for m in SCOPE.finditer(code_only(text)):
        parts = m.group(1).split('.')
        heads = [i for i in range(1, len(parts) + 1) if class_like(parts[i - 1])]
        if not heads:
            continue   # a package and a constant, e.g. android.net.extra.NETWORK
        first = heads[0]
        if not any('.'.join(parts[:i]) in names for i in heads if i >= first):
            missing = '.'.join(parts[:first])
            if 'L%s;' % missing.replace('.', '/') not in ALLOWLIST:
                bad.add(missing)
    return bad


def adapter_sources():
    out = []
    for f in sorted(SOURCES.rglob('*.java')):
        if '/retired/' in f.as_posix():
            continue
        text = f.read_text(errors='replace')
        if re.search(r'^\s*package\s+adapter[\w.]*\s*;', text, re.M):
            out.append((f, text))
    return out


def dotted(desc):
    return desc[1:-1].replace('/', '.').replace('$', '.')


def source_names(classes, sources):
    names = {dotted(c) for c in classes}
    for _, text in sources:
        pkg = re.search(r'^\s*package\s+([\w.]+)\s*;', text, re.M).group(1)
        for c in re.findall(r'\b(?:class|interface|enum|record|@interface)\s+([A-Z]\w*)', code_only(text)):
            names.add(pkg + '.' + c)
    return names


# ---- built-in fixtures -------------------------------------------------------------------------------------------
def mini_dex(defined, refs):
    """A dex holding only the tables dex_tables reads: strings, types, no protos / fields / methods, class_defs."""
    types = sorted(set(defined) | set(refs))
    strings = types
    head = 0x70
    sid_off = head
    tid_off = sid_off + 4 * len(strings)
    cdef_off = tid_off + 4 * len(types)
    data_off = cdef_off + 32 * len(defined)
    data, offsets = b'', []
    for st in strings:
        offsets.append(data_off + len(data))
        raw = st.encode()
        data += bytes([len(raw)]) + raw + b'\0'
    b = bytearray(data_off) + data
    b[0:8] = b'dex\n039\0'
    struct.pack_into('<12I', b, 0x38, len(strings), sid_off, len(types), tid_off, 0, 0, 0, 0, 0, 0,
                     len(defined), cdef_off)
    for i, off in enumerate(offsets):
        struct.pack_into('<I', b, sid_off + 4 * i, off)
    for i, t in enumerate(types):
        struct.pack_into('<I', b, tid_off + 4 * i, strings.index(t))
    for i, c in enumerate(sorted(defined)):
        struct.pack_into('<I', b, cdef_off + 32 * i, types.index(c))
    return bytes(b)


def fixture_checks():
    fails = []
    bcp = {'Landroid/os/Binder;', 'Lcom/android/internal/hidden_from_bootclasspath/android/app/admin/flags/Flags;'}
    with tempfile.TemporaryDirectory() as tmp:
        jar = Path(tmp) / 'a.jar'
        with zipfile.ZipFile(jar, 'w') as z:
            z.writestr('classes.dex', mini_dex(['Ladapter/core/A;'], [
                'Landroid/os/Binder;', '[Landroid/os/Binder;', 'I', '[[J', 'Ladapter/core/A;',
                'Lcom/android/internal/hidden_from_bootclasspath/android/app/admin/flags/Flags;']))
            z.writestr('classes2.dex', mini_dex(['Ladapter/core/B;'], ['[Landroid/app/admin/flags/Flags;']))
        got = sorted(unresolved_jar_refs(jar, bcp))
        if got != ['Landroid/app/admin/flags/Flags;']:
            fails.append('FAIL fixture jar: unresolved %s (want only Landroid/app/admin/flags/Flags; from classes2.dex)'
                         % got)
    names = {dotted(c) for c in bcp | {'Lcom/android/internal/R;', 'Landroid/view/View$OnClickListener;'}}
    src = '''package adapter.x;
import android.os.Binder;
import static android.os.Binder.FLAG_ONEWAY;
class X {
    // android.view.flags.Flags in a comment is not a reference
    String s = "android.app.usage.Flags.x()";
    char c = '"';
    boolean a() { return android.app.admin.flags.Flags.removeDeviceAdminFeatureChecks(); }
    boolean b() { return com.android.internal.hidden_from_bootclasspath.android.app.admin.flags.Flags.removeDeviceAdminFeatureChecks(); }
    int r = com.android.internal.R.string.config_x;
    android.view.View.OnClickListener l;
    String e = android.net.extra.NETWORK;
    Object m = com.android.media.flags.Flags.class;
}
'''
    got = sorted(unresolved_source_refs(src, names))
    if got != ['android.app.admin.flags.Flags', 'com.android.media.flags.Flags']:
        fails.append('FAIL fixture source: unresolved %s (want the admin and media Flags only)' % got)
    return fails


# ---- main --------------------------------------------------------------------------------------------------------
def arg(a, name):
    if name not in a:
        return None
    i = a.index(name)
    if i + 1 >= len(a):
        raise SystemExit('%s needs a value' % name)
    return a[i + 1]


def run(a):
    fails = fixture_checks()
    if ALLOWLIST:
        fails.append('FAIL ALLOWLIST is not empty: %s' % sorted(ALLOWLIST))
    bcp_out = arg(a, '--bcp-out')
    jars = [j for j in bcp_jars() if j != ADAPTER_JAR]
    if bcp_jars()[-1] != ADAPTER_JAR:
        fails.append('FAIL %s is not the last kBootClasspath entry' % ADAPTER_JAR)
    if bcp_out:
        per_jar, classes, missing = load_out(bcp_out)
        if missing:
            fails.append('FAIL --bcp-out %s: BCP jar(s) missing: %s' % (bcp_out, ', '.join(missing)))
        where = 'the BCP jars of %s' % bcp_out
    else:
        per_jar, classes = load_pinned()
        where = 'the pinned list %s' % PINNED.relative_to(ROOT)
        if sorted(per_jar) != sorted(jars):
            fails.append('FAIL pinned list jars %s != kBootClasspath jars %s; rerun --regen'
                         % (sorted(per_jar), sorted(jars)))
    for name in jars:
        if name in per_jar and per_jar[name] == 0:
            fails.append('FAIL %s defines no class' % name)

    sources = adapter_sources()
    if len(sources) < 50:
        fails.append('FAIL only %d adapter sources under %s' % (len(sources), SOURCES))
    names = source_names(classes, sources)
    src_bad = 0
    for f, text in sources:
        for missing in sorted(unresolved_source_refs(text, names)):
            src_bad += 1
            fails.append('FAIL source %s: %s is defined by no BCP jar' % (f.relative_to(ROOT), missing))

    jar = arg(a, '--jar') or (out_jar(bcp_out, ADAPTER_JAR) if bcp_out else ROOT / 'out/app-bridge' / ADAPTER_JAR)
    jar_bad = {}
    if jar is None or not Path(jar).is_file():
        fails.append('FAIL adapter jar not found: %s' % jar)
    else:
        jar_bad = unresolved_jar_refs(jar, classes)
        for c in sorted(jar_bad):
            fails.append('FAIL jar %s: references %s (members %s), defined by no BCP jar'
                         % (jar, c, ', '.join(jar_bad[c]) or '-'))
    print('resolved against %s: %d classes in %d jars; %d adapter sources, %d unresolved; jar %s, %d unresolved'
          % (where, len(classes), len(per_jar), len(sources), src_bad, jar, len(jar_bad)))
    return fails


MUTATIONS = [
    ('array types not stripped', "base = desc.lstrip('[')", "base = desc"),
    ('classes the jar defines not known', 'known = bcp | defined', 'known = bcp'),
    ('only classes.dex read', "re.fullmatch(r'classes\\d*\\.dex', n)", "n == 'classes.dex'"),
    ('string literals kept', "            out.append(c + c)\n", "            out.append(text[i:j + 1])\n"),
    ('line comments kept', "        if text.startswith('//', i):", "        if False:"),
    ('nested classes not dotted', ".replace('/', '.').replace('$', '.')", ".replace('/', '.')"),
    ('com.android.* out of scope', "(?:android|com\\.android|dalvik|libcore)", "(?:android|dalvik|libcore)"),
    ('constants taken for classes', "return seg[:1].isupper() and (len(seg) == 1 or any(ch.islower() for ch in seg))",
     "return seg[:1].isupper()"),
]


def selftest_mutations():
    me = Path(__file__).read_text()
    cut = me.index('\nMUTATIONS = [')   # patch the checker only, not this table
    code, rest = me[:cut], me[cut:]
    if mutanchors.only():   # T194: each anchor in the checker part of this file, as below
        for name, old, new in MUTATIONS:
            mutanchors.check(name, code, old)
        mutanchors.done(len(MUTATIONS))
    killed = 0
    for name, old, new in MUTATIONS:
        if code.count(old) != 1:
            print('MUTATION BADPAT %s (%d)' % (name, code.count(old)))
            continue
        mutant = (code.replace(old, new) + rest).replace(
            'ROOT = Path(__file__).resolve().parents[2]', 'ROOT = Path(%r)' % str(ROOT), 1)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'host_bcp_refs_test.py'
            copy.write_text(mutant)
            r = subprocess.run([sys.executable, '-I', str(copy), '--no-mutations'] + MUTANT_ARGS,
                               capture_output=True, text=True)
        dead = r.returncode == 1 and 'FAIL fixture' in r.stdout
        killed += dead
        print('MUTATION %s %s%s' % ('KILLED' if dead else 'SURVIVED', name,
                                    '' if dead else ' (rc %d: %s)' % (r.returncode, (r.stdout + r.stderr).strip()[-300:])))
    print('mutations: %d/%d killed' % (killed, len(MUTATIONS)))
    return killed == len(MUTATIONS)


MUTANT_ARGS = []


def main():
    a = sys.argv[1:]
    if '--regen' in a:
        return regen(arg(a, '--regen'))
    if '--selftest-mutations' in a and mutanchors.only():
        selftest_mutations()
    fails = run(a)
    for f in fails:
        print(f)
    if fails:
        print('host_bcp_refs_test: FAIL (%d)' % len(fails))
        return 1
    if '--selftest-mutations' in a and '--no-mutations' not in a:
        MUTANT_ARGS[:] = [x for x in a if x != '--selftest-mutations']
        if not selftest_mutations():
            return 1
    print('host_bcp_refs_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
