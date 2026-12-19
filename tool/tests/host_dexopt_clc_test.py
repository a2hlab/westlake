#!/usr/bin/env python3
"""Host test of the dexopt class loader context (R-ADP-076 F1): package-manager/jni/shared_library_clc.h (installd's
C++ port) against adapter.packagemanager.SharedLibraryLogic (what the app process resolves; LoadedApk builds the class
loader from it), plus the wiring in apk_installer.cpp.

ART accepts an odex only when the context it was compiled for matches the one at run time, paths included, so the
two sides must agree byte for byte.
1. Parity: both resolve the same inputs and the full context strings must be equal -- the 1029 library apps of the
   R-ADP-076 real-data set (tool/tests/data/shared_library_apps.tsv: package, targetSdk, required, optional), the
   device's permissions XMLs (src/framework/assets/etc/permissions), the device's jars (the deploy manifest's
   framework rows), plus synthetic rows (implicit libraries by targetSdk, test.runner with its dependencies, an
   <apex-library>, sdk bounds, a later declaration replacing an earlier one, duplicates).  The run-time side is
   encoded from the SharedLibraryInfo graph exactly as AndroidPackageResolver builds it (dependencies attached when
   present) with PrimaryDexUtils' encoding.
2. Literal expectations: ColorNote (com.socialnmobile.dictapps.notepad.color.note) -> the http.legacy context; two
   libraries, one required and present, one optional and absent; implicit android.test.base + http.legacy for
   targetSdk 27; test.runner nesting; a missing jar -> left out (PCL[] for ColorNote).
3. Fail safe (C++): a dependency cycle, a path the context syntax cannot carry -> PCL[] with the reason; the PCL[]
   retry only on a dex2oat exit code (not a signal, fork or exec failure); the per-package fallback marker (the
   context that failed -> PCL[] for both tools; removed when the computed context compiles).
4. Audits: the same PERMISSIONS_DIR on both sides; platform.xml read last on both; apk_installer passes the context
   to dexoptanalyzer and dex2oat and logs both; dex2oat retries with PCL[] on failure; no fixed PCL[] left; the parser
   keeps android:required (0x0101028e); targetSdk falls back to minSdk; kDeviceSdk = build.prop's sdk; the bind's
   fallbacks ask GET_SHARED_LIBRARY_FILES (F3); the XML library paths are deploy manifest destinations.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as a survivor).
Needs a JDK and a C++ compiler.  Run: python3 tool/tests/host_dexopt_clc_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HDR = 'src/framework/app-bridge/package-manager/jni/shared_library_clc.h'
LOGIC = 'src/framework/app-bridge/package-manager/java/SharedLibraryLogic.java'
RESOLVER = 'src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java'
INST = 'src/framework/app-bridge/package-manager/jni/apk_installer.cpp'
PARSER = 'src/framework/app-bridge/package-manager/jni/apk_manifest_parser.cpp'
PARSER_H = 'src/framework/app-bridge/package-manager/jni/apk_manifest_parser.h'
SCHED = 'src/framework/app-bridge/activity/java/AppSchedulerBridge.java'
LAUNCH = 'src/framework/app-bridge/activity/java/ActivityLaunchHelper.java'
PERMS = 'src/framework/assets/etc/permissions'
BUILDPROP = 'src/framework/assets/etc/build.prop'
MANIFEST = 'deploy/deploy_manifest.tsv'
APPS = 'tool/tests/data/shared_library_apps.tsv'
FW = '/system/android/framework/'


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    for a in (Path.home() / 'aosp', Path('~/aosp')):
        for sub in (('darwin-arm64', 'darwin-x86', 'linux-x86') if sys.platform == 'darwin' else ('linux-x86',)):
            if (a / 'prebuilts/jdk/jdk21' / sub / 'bin/javac').exists():
                return a / 'prebuilts/jdk/jdk21' / sub / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


# Synthetic cases: id, targetSdk, required, optional, extra XML (appended as its own file, read before platform.xml),
# jars missing on the device.
SYNTH = [
    ('implicit-27', 27, '', '', '', ''),
    ('implicit-28', 28, '', '', '', ''),
    ('implicit-29', 29, '', '', '', ''),
    ('implicit-30', 30, '', '', '', ''),
    ('runner-30', 30, 'android.test.runner', '', '', ''),
    ('runner-opt-30', 30, '', 'android.test.runner', '', ''),
    ('runner-25', 25, 'android.test.runner', '', '', ''),
    ('two-libs-req-present-opt-absent', 33, 'org.apache.http.legacy', 'com.google.android.wearable', '', ''),
    ('dup-and-cross', 33, 'org.apache.http.legacy,org.apache.http.legacy', 'org.apache.http.legacy,android.test.mock', '', ''),
    ('maps-ike-wear-removed', 33, 'com.google.android.maps,android.net.ipsec.ike,wear-sdk', 'org.apache.http.legacy', '', ''),
    ('hidl-removed', 26, 'android.hidl.base-V1.0-java', 'android.hidl.manager-V1.0-java', '', ''),
    ('apex-library', 33, 'com.example.apexlib', '',
     '<permissions><apex-library name="com.example.apexlib" file="/system/android/framework/apexlib.jar"/></permissions>', ''),
    ('apex-before', 30, '', '',
     '<permissions><apex-library name="com.example.split" file="/system/android/framework/split.jar" '
     'on-bootclasspath-before="33"/></permissions>', ''),
    ('apex-since-ignorable', 33, 'com.example.since', '',
     '<permissions><library name="com.example.since" file="/system/android/framework/since.jar" '
     'on-bootclasspath-since="30"/></permissions>', ''),
    ('sdk-bounds', 33, 'com.example.min,com.example.max,com.example.code', '',
     '<permissions><library name="com.example.min" file="/system/android/framework/min.jar" min-device-sdk="38"/>'
     '<library name="com.example.max" file="/system/android/framework/max.jar" max-device-sdk="36"/>'
     '<library name="com.example.code" file="/system/android/framework/code.jar" min-device-sdk="Baklava"/></permissions>', ''),
    ('dep-chain', 33, 'com.example.top', '',
     '<permissions><library name="com.example.top" file="/system/android/framework/top.jar" dependency="com.example.mid:com.example.gone:"/>'
     '<!-- <library name="com.example.top" file="/system/android/framework/r2.jar"/> -->'
     '<library name="com.example.mid" file="/system/android/framework/mid.jar" dependency="org.apache.http.legacy"/></permissions>', ''),
    ('replaced-in-place', 33, 'com.example.r1,com.example.r2', '',
     '<permissions><library name="com.example.r1" file="/system/android/framework/r1-old.jar"/>'
     '<library name="com.example.r2" file="/system/android/framework/r2.jar"/>'
     '<library name="com.example.r1" file="/system/android/framework/r1-new.jar"/></permissions>', ''),
    ('missing-jar-colornote', 36, '', 'org.apache.http.legacy,androidx.window.extensions,androidx.window.sidecar', '',
     FW + 'org.apache.http.legacy.jar'),
    ('missing-dep-jar', 30, 'android.test.runner', '', '', FW + 'android.test.mock.jar'),
    ('no-name-or-file', 33, 'com.example.nofile', '',
     '<permissions><library name="com.example.nofile"/><library file="/system/android/framework/noname.jar"/></permissions>', ''),
]
EXTRA_JARS = [FW + j for j in ('apexlib.jar', 'split.jar', 'since.jar', 'min.jar', 'max.jar', 'code.jar', 'top.jar', 'mid.jar',
                               'r1-old.jar', 'r1-new.jar', 'r2.jar', 'noname.jar')]

JAVA = r'''
package adapter.packagemanager;

import java.nio.file.*;
import java.util.*;

public class ClcParity {
    // PrimaryDexUtils.encodeSharedLibraries over the SharedLibraryInfo graph AndroidPackageResolver builds
    static String enc(SharedLibraryLogic.Entry e, Map<String, SharedLibraryLogic.Entry> all) {
        StringBuilder b = new StringBuilder("PCL[" + e.file + "]");
        List<SharedLibraryLogic.Entry> deps = SharedLibraryLogic.presentDependencies(e, all);
        if (!deps.isEmpty()) {
            b.append("{");
            for (int i = 0; i < deps.size(); i++) b.append(i == 0 ? "" : "#").append(enc(deps.get(i), all));
            b.append("}");
        }
        return b.toString();
    }

    public static void main(String[] a) throws Exception {
        // a: casesFile xmlDir jarsFile
        Set<String> jars = new HashSet<>(Files.readAllLines(Paths.get(a[2])));
        for (String line : Files.readAllLines(Paths.get(a[0]))) {
            String[] f = line.split("\t", -1);   // id target req opt extraXmlFile missingJar
            List<Path> xs = new ArrayList<>();
            try (DirectoryStream<Path> ds = Files.newDirectoryStream(Paths.get(a[1]), "*.xml")) { for (Path p : ds) xs.add(p); }
            if (!f[4].isEmpty()) xs.add(Paths.get(f[4]));
            xs.sort((x, y) -> x.getFileName().toString().equals("platform.xml") ? 1
                    : y.getFileName().toString().equals("platform.xml") ? -1
                    : x.getFileName().toString().compareTo(y.getFileName().toString()));
            Map<String, SharedLibraryLogic.Entry> dev = new LinkedHashMap<>();
            List<String> log = new ArrayList<>();
            for (Path p : xs) {
                SharedLibraryLogic.readLibraries(new String(Files.readAllBytes(p), "UTF-8"), 37,
                        s -> jars.contains(s) && !s.equals(f[5]), dev, log);
            }
            List<String> req = f[2].isEmpty() ? new ArrayList<>() : Arrays.asList(f[2].split(","));
            List<String> opt = f[3].isEmpty() ? new ArrayList<>() : Arrays.asList(f[3].split(","));
            SharedLibraryLogic.Requested r = new SharedLibraryLogic.Requested(req, opt);
            SharedLibraryLogic.update(r, Integer.parseInt(f[1]), false, 37, dev);
            SharedLibraryLogic.Resolution res = SharedLibraryLogic.resolve(r, dev);
            StringBuilder clc = new StringBuilder("PCL[]");
            if (!res.libraries.isEmpty()) {
                clc.append("{");
                for (int i = 0; i < res.libraries.size(); i++) clc.append(i == 0 ? "" : "#").append(enc(res.libraries.get(i), dev));
                clc.append("}");
            }
            System.out.println(f[0] + "\t" + clc + "\t" + String.join(",", res.missingRequired));
        }
    }
}
'''

CXX = r'''
#include "shared_library_clc.h"
#include <algorithm>
#include <dirent.h>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>
using namespace oh_adapter::shlib;
static std::string Read(const std::string& p) { std::ifstream in(p, std::ios::binary); std::stringstream s; s << in.rdbuf(); return s.str(); }
static std::vector<std::string> Split(const std::string& s, char c) {
    std::vector<std::string> out; std::string cur; std::stringstream ss(s);
    while (std::getline(ss, cur, c)) out.push_back(cur);
    if (!s.empty() && s.back() == c) out.push_back("");
    return out;
}
int main(int argc, char** argv) {
    std::set<std::string> jars; { std::ifstream in(argv[3]); std::string l; while (std::getline(in, l)) jars.insert(l); }
    std::vector<std::pair<std::string, std::string>> base;   // (filename, content)
    DIR* d = opendir(argv[2]);
    while (struct dirent* e = readdir(d)) { std::string n = e->d_name; if (n.size() > 4 && n.substr(n.size() - 4) == ".xml") base.push_back({n, Read(std::string(argv[2]) + "/" + n)}); }
    closedir(d);
    std::ifstream cases(argv[1]); std::string line;
    while (std::getline(cases, line)) {
        auto f = Split(line, '\t');
        while (f.size() < 6) f.push_back("");
        auto files = base;
        if (!f[4].empty()) files.push_back({f[4].substr(f[4].rfind('/') + 1), Read(f[4])});
        std::sort(files.begin(), files.end(), [](const auto& a, const auto& b) {
            if (a.first == "platform.xml" || b.first == "platform.xml") return b.first == "platform.xml" && a.first != "platform.xml";
            return a.first < b.first;
        });
        std::vector<std::string> xmls; for (auto& x : files) xmls.push_back(x.second);
        std::vector<UsesLibrary> uses;
        for (auto& n : f[2].empty() ? std::vector<std::string>{} : Split(f[2], ',')) uses.push_back({n, true});
        for (auto& n : f[3].empty() ? std::vector<std::string>{} : Split(f[3], ',')) uses.push_back({n, false});
        std::string missingJar = f[5];
        auto exists = [&](const std::string& p) { return jars.count(p) && p != missingJar; };
        std::vector<std::string> log;
        std::string clc = ClassLoaderContext(xmls, exists, uses, std::stoi(f[1]), false, &log);
        std::string missing;
        for (auto& l : log) if (l.rfind("required shared library ", 0) == 0) {
            std::string n = l.substr(24, l.find(' ', 24) - 24); missing += (missing.empty() ? "" : ",") + n; }
        std::cout << f[0] << "\t" << clc << "\t" << missing << "\n";
    }
    // fail safe
    std::vector<std::string> log;
    Libraries libs;
    std::string cyc = "<permissions><library name=\"a\" file=\"/f/a.jar\" dependency=\"b\"/><library name=\"b\" file=\"/f/b.jar\" dependency=\"a\"/></permissions>";
    std::cout << "FAILSAFE cycle\t" << ClassLoaderContext({cyc}, [](const std::string&) { return true; }, {{"a", true}}, 33, false, &log) << "\t" << (log.empty() ? "" : log.back()) << "\n";
    log.clear();
    std::string colon = "<permissions><library name=\"c\" file=\"/f/c:d.jar\"/></permissions>";
    std::cout << "FAILSAFE colon\t" << ClassLoaderContext({colon}, [](const std::string&) { return true; }, {{"c", true}}, 33, false, &log) << "\t" << (log.empty() ? "" : log.back()) << "\n";
    log.clear();
    std::cout << "FAILSAFE nofiles\t" << ClassLoaderContext({}, [](const std::string&) { return true; }, {{"org.apache.http.legacy", false}}, 33, false, &log) << "\t-\n";
    // Java String.split / Integer.parseInt edges
    std::cout << "SPLIT\t" << JavaSplitColon("").size() << JavaSplitColon(":").size() << JavaSplitColon("a::b:").size() << JavaSplitColon("a").size() << "\n";
    // the PCL[] fallback (#121 review)
    const std::string L = "PCL[]{PCL[/system/android/framework/org.apache.http.legacy.jar]}";
    std::cout << "RETRY\t" << ShouldRetryWithEmptyClc(1, L) << ShouldRetryWithEmptyClc(5, L) << ShouldRetryWithEmptyClc(0, L)
              << ShouldRetryWithEmptyClc(-1, L) << ShouldRetryWithEmptyClc(-2, L) << ShouldRetryWithEmptyClc(127, L)
              << ShouldRetryWithEmptyClc(1, kEmptyClc) << "\n";
    std::cout << "EFFECTIVE\t" << EffectiveClc(L, "") << "|" << EffectiveClc(L, L) << "|"
              << EffectiveClc(L, "PCL[]{PCL[/old.jar]}") << "|" << EffectiveClc(kEmptyClc, kEmptyClc) << "\n";
    auto act = [](MarkerAction a) { return a == MarkerAction::WRITE ? "W" : a == MarkerAction::REMOVE ? "R" : "K"; };
    std::cout << "MARKER\t" << act(AfterCommit(L, L)) << act(AfterCommit(L, kEmptyClc)) << act(AfterCommit(kEmptyClc, kEmptyClc))
              << "\n";
    int v = 0;
    std::cout << "PARSE\t" << ParseLevel(" +37 ", &v) << v << ParseLevel("Baklava", &v) << ParseLevel("2147483648", &v) << ParseLevel("-2147483648", &v) << v << "\n";
    return 0;
}
'''


def device_jars(root):
    jars = []
    for l in (root / MANIFEST).read_text().splitlines():
        c = l.split('\t')
        if len(c) >= 6 and c[5] == 'framework_jar':
            jars.append(c[2])
    return jars


def cases_file(root, td):
    rows = []
    for l in (root / APPS).read_text().splitlines():
        f = l.split('\t')
        rows.append('\t'.join(['app:' + f[0], f[1], f[2], f[3], '', '']))
    for i, (cid, t, req, opt, xml, miss) in enumerate(SYNTH):
        xf = ''
        if xml:
            xf = str(td / ('extra%02d-%s.xml' % (i, cid)))
            Path(xf).write_text(xml)
        rows.append('\t'.join([cid, str(t), req, opt, xf, miss]))
    (td / 'cases.tsv').write_text('\n'.join(rows) + '\n')
    (td / 'jars.txt').write_text('\n'.join(device_jars(root) + EXTRA_JARS) + '\n')


def run_sides(root, td):
    jb = jdk_bin()
    pk = td / 'adapter/packagemanager'
    pk.mkdir(parents=True)
    shutil.copy(root / LOGIC, pk / 'SharedLibraryLogic.java')
    (pk / 'ClcParity.java').write_text(JAVA)
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls'), str(pk / 'SharedLibraryLogic.java'), str(pk / 'ClcParity.java')],
                       capture_output=True, text=True)
    if r.returncode:
        return None, None, 'FAIL compile (Java):\n' + r.stderr[-1500:]
    args = [str(td / 'cases.tsv'), str(root / PERMS), str(td / 'jars.txt')]
    jr = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.packagemanager.ClcParity'] + args,
                        capture_output=True, text=True, timeout=120)
    if jr.returncode:
        return None, None, 'FAIL Java side rc=%d: %s' % (jr.returncode, jr.stderr[-800:])
    cxx = shutil.which('clang++') or shutil.which('g++')
    (td / 'p.cpp').write_text(CXX)
    r = subprocess.run([cxx, '-std=c++17', '-Wall', '-Werror', '-I', str((root / HDR).parent), str(td / 'p.cpp'), '-o', str(td / 'p')],
                       capture_output=True, text=True)
    if r.returncode:
        return None, None, 'FAIL compile (C++):\n' + r.stderr[-1500:]
    cr = subprocess.run([str(td / 'p')] + args, capture_output=True, text=True, timeout=120)
    if cr.returncode:
        return None, None, 'FAIL C++ side rc=%d: %s' % (cr.returncode, cr.stderr[-800:])
    return jr.stdout.splitlines(), cr.stdout.splitlines(), None


LEGACY = 'PCL[' + FW + 'org.apache.http.legacy.jar]'
BASE, MOCK, RUNNER = ('PCL[' + FW + j + ']' for j in ('android.test.base.jar', 'android.test.mock.jar', 'android.test.runner.jar'))
EXPECT = {
    'app:com.socialnmobile.dictapps.notepad.color.note': 'PCL[]{' + LEGACY + '}',
    'two-libs-req-present-opt-absent': 'PCL[]{' + LEGACY + '}',
    'implicit-27': 'PCL[]{' + BASE + '#' + LEGACY + '}',
    'implicit-28': 'PCL[]{' + BASE + '}',
    'implicit-29': 'PCL[]{' + BASE + '}',
    'implicit-30': 'PCL[]',
    'runner-30': 'PCL[]{' + BASE + '#' + MOCK + '#' + RUNNER + '{' + BASE + '#' + MOCK + '}}',
    'missing-jar-colornote': 'PCL[]',
    'missing-dep-jar': 'PCL[]{' + BASE + '#' + RUNNER + '{' + BASE + '}}',
    'apex-library': 'PCL[]{PCL[' + FW + 'apexlib.jar]}',
    'apex-before': 'PCL[]{PCL[' + FW + 'split.jar]}',
    'apex-since-ignorable': 'PCL[]',
    'sdk-bounds': 'PCL[]',
    'dep-chain': 'PCL[]{PCL[' + FW + 'top.jar]{PCL[' + FW + 'mid.jar]{' + LEGACY + '}}}',
    'replaced-in-place': 'PCL[]{PCL[' + FW + 'r1-new.jar]#PCL[' + FW + 'r2.jar]}',
    'hidl-removed': 'PCL[]{' + BASE + '#' + LEGACY + '}',
}


def behaviour(root):
    fails, n = [], 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cases_file(root, td)
        java, cxx, err = run_sides(root, td)
        if err:
            return [err], 0
    jm = dict((l.split('\t')[0], l) for l in java)
    cm = dict((l.split('\t')[0], l) for l in cxx)
    ids = [l.split('\t')[0] for l in java]
    for cid in ids:
        n += 1
        if jm[cid] != cm.get(cid):
            fails.append('FAIL parity %s: Java %r / C++ %r' % (cid, jm[cid], cm.get(cid)))
    apps = [i for i in ids if i.startswith('app:')]
    with_libs = sum(1 for i in apps if jm[i].split('\t')[1] != 'PCL[]')
    print('real data: %d apps, %d compile with a shared-library context, %d contexts agree' % (
        len(apps), with_libs, sum(1 for i in apps if jm[i] == cm.get(i))))
    n += 1
    if len(apps) != 1029 or with_libs < 600:
        fails.append('FAIL real data: %d apps, %d with a shared-library context (expected 1029, >= 600)' % (len(apps), with_libs))
    for cid, want in EXPECT.items():
        if want is None:
            continue
        n += 1
        got = cm.get(cid, '\t?').split('\t')[1]
        if got != want:
            fails.append('FAIL expect %s: %s want %s' % (cid, got, want))
    n += 1
    if cm['two-libs-req-present-opt-absent'].split('\t')[2] != '':
        fails.append('FAIL an absent optional library is not "missing required"')
    n += 1
    if cm['apex-before'].split('\t')[1] == 'PCL[]' or 'split.jar' not in cm['apex-before']:
        fails.append('FAIL on-bootclasspath-before: an older app gets the split-out library: %s' % cm['apex-before'])
    fs = dict((l.split('\t')[0], l.split('\t')) for l in cxx if l.startswith(('FAILSAFE', 'SPLIT', 'PARSE', 'RETRY', 'EFFECTIVE', 'MARKER')))
    for k, want, why in (('FAILSAFE cycle', 'PCL[]', 'deeper than 8'), ('FAILSAFE colon', 'PCL[]', 'cannot be carried'),
                         ('FAILSAFE nofiles', 'PCL[]', '')):
        n += 1
        if fs[k][1] != want or why not in fs[k][2]:
            fails.append('FAIL %s: %s' % (k, fs[k][1:]))
    n += 1
    if fs['SPLIT'][1] != '1031':
        fails.append('FAIL JavaSplitColon edges: %s (want sizes 1,0,3,1)' % fs['SPLIT'][1])
    n += 1
    if fs['RETRY'][1] != '1100000':
        fails.append('FAIL retry: only a dex2oat exit code 1..126 with a library context retries (got %s; want 1100000 for '
                     'exit 1, exit 5, exit 0, signal -1, fork -2, exec 127, PCL[] already)' % fs['RETRY'][1])
    legacy = 'PCL[]{PCL[' + FW + 'org.apache.http.legacy.jar]}'
    n += 1
    if fs['EFFECTIVE'][1:] != ['|'.join([legacy, 'PCL[]', legacy, 'PCL[]'])]:
        fails.append('FAIL marker: the context that failed before -> PCL[]; another context is tried: %s' % fs['EFFECTIVE'][1:])
    n += 1
    if fs['MARKER'][1] != 'RWR':
        fails.append('FAIL marker action: computed compiled -> remove, only PCL[] compiled -> write (got %s)' % fs['MARKER'][1])
    n += 1
    if fs['PARSE'][1] != '137001-2147483648':
        fails.append('FAIL ParseLevel edges: %s' % fs['PARSE'][1])
    return fails, n


def audit(root):
    out = []
    inst = (root / INST).read_text()
    checks = [
        ('the same permissions directory as the app process', INST, r'constexpr const char\* PERMISSIONS_DIR = "/system/android/etc/permissions";'),
        ('... the app process side', RESOLVER, r'static final String PERMISSIONS_DIR = "/system/android/etc/permissions";'),
        ('platform.xml last (C++)', INST, r'if \(a == "platform\.xml" \|\| b == "platform\.xml"\) return b == "platform\.xml" && a != "platform\.xml";\s*return a < b;'),
        ('platform.xml last (Java)', RESOLVER, r'a\.getName\(\)\.equals\("platform\.xml"\) \? 1\s*: b\.getName\(\)\.equals\("platform\.xml"\) \? -1 : a\.getName\(\)\.compareTo\(b\.getName\(\)\)'),
        ('a library jar must exist (stat)', INST, r'return stat\(path\.c_str\(\), &st\) == 0;   // File\.exists'),
        ('no manifest -> PCL[]', INST, r'if \(md == nullptr\) \{\s*Trace\(logPath, "\[clc\] manifest unreadable -> %s", oh_adapter::shlib::kEmptyClc\);\s*return oh_adapter::shlib::kEmptyClc;'),
        ('no permissions dir -> PCL[]', INST, r'if \(dir == nullptr\) \{\s*Trace\(logPath, "\[clc\] %s unreadable \(%s\) -> %s".*?return oh_adapter::shlib::kEmptyClc;'),
        ('one context for both tools, logged', INST, r'const std::string computedClc = DexoptClassLoaderContext\(haveManifest \? &md : nullptr, logPath\);.*?Trace\(logPath, "\[engine\] class-loader-context=%s", clc\.c_str\(\)\);'),
        ('dexoptanalyzer gets it', INST, r'"--class-loader-context=" \+ clc,'),
        ('dexoptanalyzer context logged', INST, r'Trace\(logPath, "\[engine\] dexoptanalyzer --class-loader-context=%s", clc\.c_str\(\)\);'),
        ('dex2oat gets it', INST, r'"--class-loader-context=" \+ dex2oatClc,'),
        ('dex2oat context logged', INST, r'Trace\(logPath, "\[engine\] dex2oat --class-loader-context=%s", dex2oatClc\.c_str\(\)\);'),
        ('dex2oat retried with PCL[] only on an exit code (not a signal / fork / exec)', INST, r'if \(!oh_adapter::shlib::ShouldRetryWithEmptyClc\(code, dex2oatClc\)\) break;.*?dex2oatClc = oh_adapter::shlib::kEmptyClc;'),
        ('the fallback marker read before both tools', INST, r'const std::string markerPath = oatDir \+ "/" \+ oh_adapter::shlib::kClcFallbackMarker;.*?const std::string clc = oh_adapter::shlib::EffectiveClc\(computedClc, marker\);\s*if \(clc != computedClc\) \{\s*Trace\('),
        ('the marker written / removed after a committed compile', INST, r'switch \(oh_adapter::shlib::AfterCommit\(computedClc, dex2oatClc\)\) \{\s*case oh_adapter::shlib::MarkerAction::WRITE: \{\s*// No O_APPEND.*?open\(markerPath\.c_str\(\), O_WRONLY \| O_CREAT \| O_TRUNC \| O_CLOEXEC, 0644\);.*?case oh_adapter::shlib::MarkerAction::REMOVE:\s*if \(unlink\(markerPath\.c_str\(\)\) == 0\)'),
        ('the marker step only after the commit succeeded', INST, r'if \(!committed\.ok\) \{.*?return false;\s*\}\s*switch \(oh_adapter::shlib::AfterCommit'),
        ('no fixed PCL[] left', INST, r'^(?![\s\S]*"--class-loader-context=PCL\[\]")'),
        ('targetSdk falls back to minSdk, then 1', INST, r'md->targetSdkVersion > 0 \? md->targetSdkVersion : \(md->minSdkVersion > 0 \? md->minSdkVersion : 1\)'),
        ('installd dexopts non-system bundles', INST, r'ClassLoaderContext\(xmls, exists, uses, target, false, &log\)'),
        ('the parser keeps android:required', PARSER, r'ATTR_REQUIRED\s*= 0x0101028e;.*?outData\.sharedLibraryRequired\.push_back\(req >= 0 \? GetBoolAttr\(tree, req, true\) : true\);'),
        ('the parser field', PARSER_H, r'std::vector<bool> sharedLibraryRequired;'),
        ('F2: <apex-library> read as <library> (Java)', LOGIC, r'Pattern\.compile\("<\(\?:apex-\)\?library\\\\b\(\[\^>\]\*\)>"\)'),
        ('F3: the bind fallback asks GET_SHARED_LIBRARY_FILES', SCHED, r'\.getApplicationInfo\(packageName, android\.content\.pm\.PackageManager\.GET_SHARED_LIBRARY_FILES, 0\);'),
        ('F3: the launch fallback too', LAUNCH, r'\.getApplicationInfo\(component\.getPackageName\(\),\s*android\.content\.pm\.PackageManager\.GET_SHARED_LIBRARY_FILES, 0\);'),
    ]
    for what, f, pat in checks:
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL audit: %s' % what)
    sdk = re.search(r'^ro\.build\.version\.sdk=(\d+)', (root / BUILDPROP).read_text(), re.M)
    hs = re.search(r'constexpr int kDeviceSdk = (\d+);', (root / HDR).read_text())
    if not sdk or not hs or sdk.group(1) != hs.group(1):
        out.append('FAIL audit: kDeviceSdk %s != build.prop sdk %s' % (hs and hs.group(1), sdk and sdk.group(1)))
    dsts = set(device_jars(root))
    for x in sorted((root / PERMS).glob('*.xml')):
        for m in re.finditer(r'<(?:apex-)?library\b[^>]*\bfile="([^"]+)"', re.sub(r'<!--.*?-->', '', x.read_text(), flags=re.S)):
            if m.group(1).startswith(FW) and m.group(1) not in dsts:
                out.append('FAIL audit: %s declares %s, which the deploy manifest does not ship' % (x.name, m.group(1)))
    return out, len(checks) + 2


def run(root):
    fa, na = audit(root)
    fb, nb = behaviour(root)
    return fa + fb, na - len(fa) + nb - len([f for f in fb if not f.startswith('FAIL compile')])


MUTATIONS = [
    ('C++: optional before required', HDR, '    for (int pass = 0; pass < 2; ++pass) {\n        for (const auto& name : pass == 0 ? r.required : r.optional) {',
     '    for (int pass = 0; pass < 2; ++pass) {\n        for (const auto& name : pass == 1 ? r.required : r.optional) {'),
    ('C++: http.legacy for < Q', HDR, '    if (targetSdk < kP) r->PrefixRequired(ORG_APACHE_HTTP_LEGACY);', '    if (targetSdk <= kQ) r->PrefixRequired(ORG_APACHE_HTTP_LEGACY);'),
    ('C++: test.base for <= P only', HDR, '    if (targetSdk <= kQ) {\n        r->PrefixRequired(ANDROID_TEST_BASE);', '    if (targetSdk <= kP) {\n        r->PrefixRequired(ANDROID_TEST_BASE);'),
    ('C++: a re-declaration appended, not replaced in place', HDR, '            entries_[it->second] = std::move(e);', '            entries_.push_back(std::move(e));'),
    ('C++: dependencies not nested', HDR, '        if (!EncodeLibraries(PresentDependencies(*libs[i], all), all, depth + 1, out, why)) return false;\n', ''),
    ('C++: separator ;', HDR, '        if (i > 0) *out += "#";', '        if (i > 0) *out += ";";'),
    ('C++: missing jar kept', HDR, '        bool exists = fileExists(file->second);', '        bool exists = true;'),
    ('C++: apex-library ignored', HDR, '        if (s.compare(t, 5, "apex-") == 0) t += 5;\n', ''),
    ('C++: comments not stripped', HDR, '    const std::string s = detail::StripComments(xml);', '    const std::string s = xml;'),
    ('C++: no cycle guard', HDR, '    if (depth > 8) {', '    if (depth > 100000) {'),
    ('C++: bad path carried', HDR, '        if (f.empty() || f.find_first_of("[]{}#;:~*") != std::string::npos) {', '        if (f.empty()) {'),
    ('C++: trailing empty dependency kept', HDR, '    while (!out.empty() && out.back().empty()) out.pop_back();', ''),
    ('C++: ike kept', HDR, '    r->Remove(ANDROID_NET_IPSEC_IKE);\n', ''),
    ('C++: min-device-sdk codename allowed', HDR, '    return ParseLevel(version, &v) && sdkInt >= v;', '    return !ParseLevel(version, &v) || sdkInt >= v;'),
    ('C++: on-bootclasspath-before ignored', HDR, '            r->PrefixRequired(e.name);\n        }\n        if (e.canBeSafelyIgnored) r->Remove(e.name);', '        }\n        if (e.canBeSafelyIgnored) r->Remove(e.name);'),
    ('Java: apex-library ignored', LOGIC, 'Pattern.compile("<(?:apex-)?library\\\\b([^>]*)>")', 'Pattern.compile("<library\\\\b([^>]*)>")'),
    ('installer: dexoptanalyzer keeps PCL[]', INST, '"--class-loader-context=" + clc,', '"--class-loader-context=PCL[]",'),
    ('installer: no retry', INST, '        if (!oh_adapter::shlib::ShouldRetryWithEmptyClc(code, dex2oatClc)) break;   // signal / fork / exec: no retry', '        break;'),
    ('C++: a signal retries', HDR, '    return dex2oatCode > 0 && dex2oatCode != kExecFailed && usedClc != kEmptyClc;', '    return dex2oatCode != 0 && dex2oatCode != kExecFailed && usedClc != kEmptyClc;'),
    ('C++: a failed exec retries', HDR, '    return dex2oatCode > 0 && dex2oatCode != kExecFailed && usedClc != kEmptyClc;', '    return dex2oatCode > 0 && usedClc != kEmptyClc;'),
    ('C++: the marker ignored', HDR, '    return (computed != kEmptyClc && !marker.empty() && marker == computed) ? std::string(kEmptyClc) : computed;', '    return computed;'),
    ('C++: any marker forces PCL[]', HDR, '    return (computed != kEmptyClc && !marker.empty() && marker == computed) ? std::string(kEmptyClc) : computed;', '    return (computed != kEmptyClc && !marker.empty()) ? std::string(kEmptyClc) : computed;'),
    ('C++: the marker never removed', HDR, '    if (used == computed) return MarkerAction::REMOVE;', '    if (used == computed) return MarkerAction::KEEP;'),
    ('installer: tools get the computed context despite the marker', INST, '    const std::string clc = oh_adapter::shlib::EffectiveClc(computedClc, marker);', '    const std::string clc = computedClc;'),
    ('installer: target without the minSdk fallback', INST, 'md->targetSdkVersion > 0 ? md->targetSdkVersion : (md->minSdkVersion > 0 ? md->minSdkVersion : 1)', 'md->targetSdkVersion'),
    ('installer: platform.xml first', INST, 'return b == "platform.xml" && a != "platform.xml";', 'return a == "platform.xml" && b != "platform.xml";'),
    ('parser: required ignored', PARSER, 'outData.sharedLibraryRequired.push_back(req >= 0 ? GetBoolAttr(tree, req, true) : true);', 'outData.sharedLibraryRequired.push_back(true);'),
    ('F3: launch fallback flags 0', LAUNCH, 'android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES, 0);', '0, 0);'),
    ('device sdk 36', HDR, 'constexpr int kDeviceSdk = 37;', 'constexpr int kDeviceSdk = 36;'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_dexopt_clc_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        files = (HDR, LOGIC, RESOLVER, INST, PARSER, PARSER_H, SCHED, LAUNCH, BUILDPROP, MANIFEST, APPS)
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in files:
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                shutil.copytree(ROOT / PERMS, td / PERMS)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                if any(x.startswith('FAIL compile') for x in f2):
                    print('MUTATION COMPILE-ERROR %s (counted as a survivor)' % name)
                    survived += 1
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:110]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_dexopt_clc_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
