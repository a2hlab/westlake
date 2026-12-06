#!/usr/bin/env python3
"""Host test of the B-4 layer-surface switch (PHASE1-DESIGN.md D-4, b4_layer_switch.h): DecideB4Layer(main, off, pkg).

The header is compiled as is and driven with the switch matrix:
- persist.oh_adapter.b4layer unset / "" / "default" / "on" / " on " -> layer; "off" (also padded, and in any case:
  "OFF", "Off" -- a kill switch must not fail open on case) -> C1 for every package; "ON" / "Default" -> layer; an
  unrecognised value ("1", "true", "of") -> layer, reported as unrecognised;
- persist.oh_adapter.b4layer.off: the package listed alone, first, middle, last, with spaces around it -> C1; a prefix,
  a suffix, a longer name, another case (package names are case-sensitive), an empty package, empty entries,
  "default" / "DEFAULT", "" -> layer;
- "off" wins over the list; the list applies whatever the main value (unset, on, default, unrecognised);
- a value of 96 bytes or more (PARAM_VALUE_LEN_MAX, the NUL included, so `param set` keeps at most 95) is refused and
  counts as unset: a 96-byte main "off..." does not turn the path off, a 96-byte list naming the package does not take
  it out, and the reason says "96+ bytes"; 95 bytes are still read.

--selftest-mutations applies source mutations; each must fail a check.  Needs clang++ or g++ (exit 3 with
--require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_b4_layer_switch_test.py [--selftest-mutations] [--require-cxx]
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HDR = 'src/framework/app-bridge/window/jni/b4_layer_switch.h'

MAIN = r'''
#include <cstdio>
#include <string>
#include "b4_layer_switch.h"
using namespace oh_adapter;
static int g_pass = 0, g_fail = 0;
static void expect(const char* what, const std::string& m, const std::string& o, const std::string& pkg,
                   bool layer, const char* whyPart) {
    B4LayerDecision d = DecideB4Layer(m, o, pkg);
    bool ok = d.layer == layer && std::string(d.why).find(whyPart) != std::string::npos;
    if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL %s: layer=%d why='%s'\n", what, d.layer, d.why); }
}
int main() {
    const std::string P = "com.example.game";
    // main parameter
    expect("unset", "", "", P, true, "on");
    expect("default", "default", "", P, true, "on");
    expect("on", "on", "", P, true, "on");
    expect("padded on", " on ", "", P, true, "on");
    expect("off", "off", "", P, false, "b4layer=off");
    expect("padded off", "\toff ", "", P, false, "b4layer=off");
    expect("unrecognised 1", "1", "", P, true, "unrecognised");
    expect("unrecognised true", "true", "", P, true, "unrecognised");
    expect("upper OFF is off", "OFF", "", P, false, "b4layer=off");
    expect("mixed Off is off", " Off ", "", P, false, "b4layer=off");
    expect("prefix of off is unrecognised", "of", "", P, true, "unrecognised");
    expect("plain on is not unrecognised", "on", "", P, true, "on");
    for (const char* v : {"", "default", "on", " on ", " default", "ON", "Default"}) {   // the exact reason: not "unrecognised"
        B4LayerDecision d = DecideB4Layer(v, "", P);
        if (d.layer && std::string(d.why) == "on") ++g_pass;
        else { ++g_fail; std::printf("FAIL exact reason for '%s': '%s'\n", v, d.why); }
    }
    // per-package list
    expect("listed alone", "", P, P, false, "package");
    expect("listed first", "", P + ",a.b", P, false, "package");
    expect("listed middle", "", "a.b," + P + ",c.d", P, false, "package");
    expect("listed last", "", "a.b," + P, P, false, "package");
    expect("listed with spaces", "", "a.b ,  " + P + " , c", P, false, "package");
    expect("prefix only", "", "com.example", P, true, "on");
    expect("longer name", "", P + ".lite", P, true, "on");
    expect("suffix only", "", "example.game", P, true, "on");
    expect("empty entries", "", ",, ,", P, true, "on");
    expect("empty package never listed", "", ",a,", "", true, "on");
    expect("list default", "", "default", P, true, "on");
    expect("package named default is not taken by the list value default", "", "default", "default", true, "on");
    expect("other package", "", "a.b,c.d", P, true, "on");
    expect("package in another case is not listed", "", "COM.EXAMPLE.GAME", P, true, "on");
    expect("list DEFAULT means no package", "", "DEFAULT", "DEFAULT", true, "on");
    // combinations
    expect("off wins over a list without the package", "off", "a.b", P, false, "b4layer=off");
    expect("list with main on", "on", P, P, false, "package");
    expect("list with main default", "default", P, P, false, "package");
    expect("list with main unrecognised", "x", P, P, false, "package");
    // the 96-byte limit
    const std::string pad95(95 - 3, ' ');
    expect("95-byte main off is read", "off" + pad95, "", P, false, "b4layer=off");
    expect("96-byte main refused, counted as unset", "off" + pad95 + " ", "", P, true, "96+ bytes");
    std::string list95 = P + "," + std::string(95 - P.size() - 1, 'x');
    expect("95-byte list is read", "", list95, P, false, "package");
    std::string list96 = list95 + "x";
    expect("96-byte list refused, counted as unset", "", list96, P, true, "96+ bytes");
    expect("refused list with main off: still off", "off", list96, P, false, "b4layer=off");
    std::printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
'''


def run(root, cxx):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        shutil.copy(root / HDR, td / 'b4_layer_switch.h')
        (td / 'm.cpp').write_text(MAIN)
        r = subprocess.run([cxx, '-std=c++17', '-w', '-I', str(td), str(td / 'm.cpp'), '-o', str(td / 't')],
                           capture_output=True, text=True)
        if r.returncode:
            return 0, 1, ['FAIL compile:\n' + r.stderr[-3000:]]
        r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60)
        out = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        passed = failed = 0
        for l in r.stdout.splitlines():
            if l.startswith('passed='):
                passed, failed = (int(x.split('=')[1]) for x in l.split())
        if r.returncode and failed == 0:
            failed = 1
            out.append('FAIL binary rc=%d' % r.returncode)
        return passed, failed, out


MUTATIONS = [
    ('limit off by one', '    const bool mainTooLong = mainRaw.size() >= kOhParamValueLenMax;',
     '    const bool mainTooLong = mainRaw.size() > kOhParamValueLenMax;'),
    ('list limit ignored', '    const bool offTooLong = offRaw.size() >= kOhParamValueLenMax;', '    const bool offTooLong = false;'),
    ('main not trimmed', '    const std::string mainVal = mainTooLong ? std::string() : B4Lower(B4Trim(mainRaw));',
     '    const std::string mainVal = mainTooLong ? std::string() : B4Lower(mainRaw);'),
    ('main case-sensitive', '    const std::string mainVal = mainTooLong ? std::string() : B4Lower(B4Trim(mainRaw));',
     '    const std::string mainVal = mainTooLong ? std::string() : B4Trim(mainRaw);'),
    ('list default case-sensitive', '    if (B4Lower(offVal) != "default" && B4PackageListed(offVal, pkg)) {',
     '    if (offVal != "default" && B4PackageListed(offVal, pkg)) {'),
    ('list match case-insensitive', '        if (B4Trim(list.substr(start, comma - start)) == pkg) {',
     '        if (B4Lower(B4Trim(list.substr(start, comma - start))) == B4Lower(pkg)) {'),
    ('list entries not trimmed', '        if (B4Trim(list.substr(start, comma - start)) == pkg) {',
     '        if (list.substr(start, comma - start) == pkg) {'),
    ('substring match', '        if (B4Trim(list.substr(start, comma - start)) == pkg) {',
     '        if (B4Trim(list.substr(start, comma - start)).find(pkg) != std::string::npos) {'),
    ('last entry skipped', '            comma = list.size();\n        }', '            return false;\n        }'),
    ('empty package matches empty entry', '    if (pkg.empty()) {\n        return false;\n    }\n', ''),
    ('list checked before off', '''    if (mainVal == "off") {
        return {false, "off (persist.oh_adapter.b4layer=off)"};
    }''', '''    if (mainVal == "off" && offRaw.empty()) {
        return {false, "off (persist.oh_adapter.b4layer=off)"};
    }'''),
    ('unrecognised turns it off', '        return {true, "on (persist.oh_adapter.b4layer unrecognised, default)"};',
     '        return {false, "on (persist.oh_adapter.b4layer unrecognised, default)"};'),
    ('refusal not reported', '''    if (mainTooLong || offTooLong) {''', '''    if (false) {'''),
    ('default not recognised', ' && mainVal != "default") {', ') {'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if cxx is None:
        print('host_b4_layer_switch_test: no C++ compiler' + ('' if '--require-cxx' in sys.argv else ' - SKIP'))
        return 3 if '--require-cxx' in sys.argv else 0
    passed, failed, out = run(ROOT, cxx)
    for l in out:
        print(l)
    print('passed=%d failed=%d' % (passed, failed))
    rc = 1 if failed else 0
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                (td / HDR).parent.mkdir(parents=True)
                s = (ROOT / HDR).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / HDR).write_text(s.replace(a, b))
                _, f2, o2 = run(td, cxx)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + o2[0][:100]) if o2 else ''))
        print('mutations: %d survived' % survived)
        rc = rc or (1 if survived else 0)
    return rc


if __name__ == '__main__':
    sys.exit(main())
