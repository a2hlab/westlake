#!/usr/bin/env python3
"""Host test of the linker's absolute-path remap of Bionic core libraries (C3, linker.cpp.patch [N4]).

The remap block (struct, table, oh_remap_bionic_path) is taken from the '+' lines of
src/aosp_patches/bionic/linker/linker.cpp.patch as it is in the tree, compiled with a counting DL_WARN, and
driven in both table variants (LP64 and, with -U__LP64__, the 32-bit one):
  - every allowlisted path maps to its /system/android copy, and only on an exact match (no prefix,
    suffix, case, double-slash or relative-name matches; names without a slash are never remapped);
  - each remap logs once per process, the second call is silent, and other paths never log;
  - every target is a /system/android/lib{64,} path with the same basename as the source.
A static check confirms that open_library's slash branch is the only caller and that the search-path
branch is unchanged.  --selftest-mutations applies mutations to the block; each must fail.
The linker build itself (Soong) and the device run are not covered here.
Needs clang++ or g++ on PATH (skips with exit 0 and a SKIP line otherwise; --require-cxx makes that exit 3).
Run: python3 tool/tests/host_linker_remap_test.py [--selftest-mutations] [--require-cxx]
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / 'src/aosp_patches/bionic/linker/linker.cpp.patch'

patch = PATCH.read_text()
added = '\n'.join(l[1:] for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++'))
m = re.search(r'// OH-Adapter direction 2 \[N4\].*?\nstatic const char\* oh_remap_bionic_path\(const char\* name\) \{.*?\n\}\n',
              added, re.S)
BLOCK = m.group(0)

PRELUDE = r'''
#include <cstdio>
#include <cstring>
#include <cstddef>
static int g_warns = 0;
#define DL_WARN(fmt, ...) do { ++g_warns; std::fprintf(stdout, "  [warn] " fmt "\n", ##__VA_ARGS__); } while (0)
'''

MAIN = r'''
#if defined(__LP64__)
#define LIB "lib64"
#else
#define LIB "lib"
#endif
static int fails = 0;
static void expect(const char* in, const char* want, int warns_delta) {
  int before = g_warns;
  const char* got = oh_remap_bionic_path(in);
  bool ok = std::strcmp(got, want) == 0 && (g_warns - before) == warns_delta;
  if (!ok) { ++fails; std::printf("FAIL %s -> %s (want %s), warns +%d (want +%d)\n", in, got, want, g_warns - before, warns_delta); }
  else std::printf("ok   %-52s -> %s%s\n", in, got, warns_delta ? "  (logged)" : "");
}
int main() {
  const char* sys = "/system/" LIB "/";
  const char* apex = "/apex/com.android.runtime/" LIB "/bionic/";
  const char* dst = "/system/android/" LIB "/";
  const char* names[] = {"libc.so", "libm.so", "libdl.so"};
  char a[256], b[256];
  // every allowlisted path: first call logs, second is silent
  for (const char* n : names) {
    std::snprintf(a, sizeof a, "%s%s", sys, n); std::snprintf(b, sizeof b, "%s%s", dst, n);
    expect(a, b, 1); expect(a, b, 0);
    std::snprintf(a, sizeof a, "%s%s", apex, n);
    expect(a, b, 1); expect(a, b, 0);
  }
  std::snprintf(a, sizeof a, "%slibOpenSLES.so", sys); std::snprintf(b, sizeof b, "%slibOpenSLES.so", dst);
  expect(a, b, 1); expect(a, b, 0);
  // never remapped, never logged
  const char* keep[] = {
    "libc.so", "libdl.so", "libOpenSLES.so",
    "/system/" LIB "/libc.so.1", "/system/" LIB "/libc.so ", "/system/" LIB "/libcrypto.so",
    "/system/" LIB "/libc++.so", "/system/" LIB "/liblog.so", "/system/" LIB "/libz.so",
    "/system/" LIB "//libc.so", "/system/" LIB "/../" LIB "/libc.so", "/SYSTEM/" LIB "/libc.so",
    "/system/android/" LIB "/libc.so", "/data/app/x/lib/arm64/libc.so", "/vendor/" LIB "/libc.so",
    "/apex/com.android.runtime/" LIB "/bionic/libc++.so", "/apex/com.android.art/" LIB "/libc.so",
    "/system/lib64x/libc.so", "",
#if defined(__LP64__)
    "/system/lib/libc.so", "/apex/com.android.runtime/lib/bionic/libc.so",
#else
    "/system/lib64/libc.so", "/apex/com.android.runtime/lib64/bionic/libc.so",
#endif
  };
  for (const char* k : keep) expect(k, k, 0);
  // table shape: targets under /system/android/<lib>/ with the source basename
  for (size_t i = 0; i < kOhBionicPathRemapCount; ++i) {
    const char* f = kOhBionicPathRemaps[i].from; const char* t = kOhBionicPathRemaps[i].to;
    const char* fb = std::strrchr(f, '/'); const char* tb = std::strrchr(t, '/');
    if (std::strncmp(t, dst, std::strlen(dst)) != 0 || std::strchr(t + std::strlen(dst), '/') != nullptr ||
        std::strcmp(fb, tb) != 0) { ++fails; std::printf("FAIL table entry %s -> %s\n", f, t); }
  }
  if (kOhBionicPathRemapCount != 7) { ++fails; std::printf("FAIL table has %zu entries, want 7\n", kOhBionicPathRemapCount); }
  std::printf("%zu entries: %d failure(s), %d warn line(s)\n", kOhBionicPathRemapCount, fails, g_warns);
  return fails ? 1 : 0;
}
'''

MUTS = [
    ('always return name', '      return kOhBionicPathRemaps[i].to;', '      return name;'),
    ('prefix match', 'if (strcmp(name, kOhBionicPathRemaps[i].from) == 0) {',
     'if (strncmp(name, kOhBionicPathRemaps[i].from, strlen(kOhBionicPathRemaps[i].from)) == 0) {'),
    ('basename match', 'if (strcmp(name, kOhBionicPathRemaps[i].from) == 0) {',
     'if (strcmp(strrchr(name, \'/\') ? strrchr(name, \'/\') : name, strrchr(kOhBionicPathRemaps[i].from, \'/\')) == 0) {'),
    ('log every time', '      if (!g_oh_bionic_path_remap_logged[i]) {', '      if (true) {'),
    ('never log', '        g_oh_bionic_path_remap_logged[i] = true;\n        DL_WARN(',
     '        g_oh_bionic_path_remap_logged[i] = true;\n        if (0) DL_WARN('),
    ('drop libc entry (LP64)', '  {"/system/lib64/libc.so",                          "/system/android/lib64/libc.so"},\n', ''),
    ('drop libc entry (32-bit)', '  {"/system/lib/libc.so",                            "/system/android/lib/libc.so"},\n', ''),
    ('libdl -> libc target', '  {"/system/lib64/libdl.so",                         "/system/android/lib64/libdl.so"},',
     '  {"/system/lib64/libdl.so",                         "/system/android/lib64/libc.so"},'),
    ('32-bit table points at lib64', '  {"/system/lib/libm.so",                            "/system/android/lib/libm.so"},',
     '  {"/system/lib/libm.so",                            "/system/android/lib64/libm.so"},'),
    ('loop skips last entry', 'for (size_t i = 0; i < kOhBionicPathRemapCount; ++i) {',
     'for (size_t i = 0; i + 1 < kOhBionicPathRemapCount; ++i) {'),
]


def static_checks():
    """open_library: only the slash branch goes through the remap; the search paths are untouched."""
    bad = []
    want = ('-    return open_library_at_path(zip_archive_cache, name, file_offset, realpath);\n'
            '+    return open_library_at_path(zip_archive_cache, oh_remap_bionic_path(name), file_offset, realpath);')
    if patch.count(want) != 1:
        bad.append('open_library slash branch hunk not found exactly once')
    if added.count('oh_remap_bionic_path(') != 2:  # definition + the one call
        bad.append('oh_remap_bionic_path referenced %d times (want definition + 1 call)' % added.count('oh_remap_bionic_path('))
    for l in patch.splitlines():
        if l.startswith(('-', '+')) and 'open_library_on_paths' in l:
            bad.append('search-path branch changed: ' + l)
    return bad


def build(work, block, tag, lp64):
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        return 'nocxx', ''
    src = work / (tag + '.cpp')
    exe = work / tag
    src.write_text(PRELUDE + block + MAIN)
    flags = [] if lp64 else ['-U__LP64__', '-Wno-builtin-macro-redefined']
    c = subprocess.run([cxx, '-std=c++17'] + flags + ['-o', str(exe), str(src)], capture_output=True, text=True)
    if c.returncode != 0:
        return 'compile', c.stdout + c.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    return r.returncode, r.stdout


def run_both(work, block, tag):
    out_all, worst = '', 0
    for lp64 in (True, False):
        rc, out = build(work, block, tag + ('64' if lp64 else '32'), lp64)
        if rc == 'nocxx':
            return 'nocxx', ''
        out_all += '== %s table\n%s\n' % ('LP64' if lp64 else '32-bit', out)
        if rc != 0:
            worst = rc
    return worst, out_all


def main():
    bad = static_checks()
    for b in bad:
        print('FAIL static: ' + b)
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        rc, out = run_both(work, BLOCK, 'base')
        if rc == 'nocxx':
            print('SKIP: no clang++/g++ on PATH')
            return 3 if '--require-cxx' in sys.argv else 0
        print(out)
        if rc != 0 or bad:
            print('BASE FAILED (%s)' % rc)
            return 1
        print('static checks: ok (slash branch only; search paths unchanged)')
        if '--selftest-mutations' not in sys.argv:
            return 0
        missed = 0
        for name, old, new in MUTS:
            if BLOCK.count(old) != 1:
                print('MUTATION SETUP ERROR %s (anchor found %d times)' % (name, BLOCK.count(old)))
                missed += 1
                continue
            rc, out = run_both(work, BLOCK.replace(old, new), 'mut')
            first = next((l for l in (out or '').splitlines() if l.startswith('FAIL')), '')
            if rc == 0:
                print('MUTATION SURVIVED %-34s' % name)
                missed += 1
            else:
                print('mutation detected %-34s %s' % (name, first[:100]))
        print('mutations: %d/%d detected' % (len(MUTS) - missed, len(MUTS)))
        return 0 if missed == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
