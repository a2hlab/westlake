#!/usr/bin/env python3
"""Host test of the dexopt commit (R-ADP-075): package-manager/jni/dexopt_commit.h compiled against a fake file system.

The defect: DexOptDeployedApk renamed base.vdex first and base.odex last; a process that died, or an odex rename that
failed, in between left a NEW vdex beside the OLD odex.  ART never checks that pairing: an accepted odex reads its type
lookup table at an offset recorded into its own vdex, so a mispaired odex resolves classes through garbage
(ClassNotFoundException for classes that exist).

The fake file system holds files as name -> generation ("old" in the oat dir, "new" in the temp dir) and can fail
(errno EIO / EACCES) or stop dead (a killed process: no cleanup) at any operation.  Checks:
  - success with and without an app image, and on a first install (nothing to retire: ENOENT tolerated);
  - a failure at every operation: the failing step and its errno reported; retiring the old odex failing leaves the
    old set exactly as it was; any later failure leaves no odex, no vdex, no app image (the partial set removed);
  - a stop after every operation prefix, both artifact shapes: the invariant at each point -- an odex on disk is
    always beside the vdex (and app image, when there is one) of its own generation;
  - an old app image never survives beside a new odex;
  - a failure to retire the old odex followed by a kill at any later point: nothing ran after the failure.
Source audit: DexOptDeployedApk commits through CommitDexoptArtifacts with the POSIX ops and renames no artifact itself.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as a survivor).
Run: python3 tool/tests/host_dexopt_commit_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HDR = 'src/framework/app-bridge/package-manager/jni/dexopt_commit.h'
CPP = 'src/framework/app-bridge/package-manager/jni/apk_installer.cpp'

DRIVER = r"""
#include "dexopt_commit.h"
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <map>
#include <stdexcept>
#include <string>

static int n = 0, fails = 0;
static void check(bool ok, const std::string& what) { ++n; if (!ok) { ++fails; std::printf("FAIL  %s\n", what.c_str()); } }

struct Stop {};   // a killed process: the commit stops dead, no cleanup

struct FakeFs : oh_adapter::DexoptFsOps {
    std::map<std::string, std::string> files;   // path -> generation
    int ops = 0, fail_at = -1, fail_errno = EIO, stop_at = -1;
    bool gate() {   // true: this operation fails
        int i = ops++;
        if (i == stop_at) throw Stop();
        return i == fail_at;
    }
    int Unlink(const std::string& p) override {
        if (gate()) { errno = fail_errno; return -1; }
        if (!files.erase(p)) { errno = ENOENT; return -1; }
        return 0;
    }
    int Rename(const std::string& a, const std::string& b) override {
        if (gate()) { errno = fail_errno; return -1; }
        auto it = files.find(a);
        if (it == files.end()) { errno = ENOENT; return -1; }
        files[b] = it->second;
        files.erase(it);
        return 0;
    }
    std::string gen(const std::string& p) const { auto it = files.find(p); return it == files.end() ? "-" : it->second; }
};

static const std::string O = "/oat", T = "/oat/.dexopt-tmp";
static void setup(FakeFs& fs, bool oldSet, bool oldArt, bool newArt) {
    if (oldSet) { fs.files[O + "/base.odex"] = "old"; fs.files[O + "/base.vdex"] = "old"; }
    if (oldArt) fs.files[O + "/base.art"] = "old";
    fs.files[T + "/base.odex"] = "new"; fs.files[T + "/base.vdex"] = "new";
    if (newArt) fs.files[T + "/base.art"] = "new";
}
static std::string state(const FakeFs& fs) {
    return fs.gen(O + "/base.odex") + "/" + fs.gen(O + "/base.vdex") + "/" + fs.gen(O + "/base.art");
}
// the invariant: an odex on disk is beside the vdex of its generation, and any app image beside it is of that generation
static bool paired(const FakeFs& fs) {
    std::string od = fs.gen(O + "/base.odex"), vd = fs.gen(O + "/base.vdex"), ar = fs.gen(O + "/base.art");
    if (od == "-") return true;
    return vd == od && (ar == "-" || ar == od);
}

int main() {
    // success
    for (int newArt = 0; newArt < 2; ++newArt) {
        FakeFs fs; setup(fs, true, true, newArt);
        auto r = oh_adapter::CommitDexoptArtifacts(fs, O, T, newArt);
        check(r.ok && r.failed_step == nullptr, "success (app image " + std::to_string(newArt) + ")");
        check(state(fs) == (newArt ? "new/new/new" : "new/new/-"),
              "success: the new set, the old app image gone when none was written: " + state(fs));
    }
    {
        FakeFs fs; setup(fs, false, false, true);
        auto r = oh_adapter::CommitDexoptArtifacts(fs, O, T, true);
        check(r.ok && state(fs) == "new/new/new", "first install: nothing to retire (ENOENT tolerated): " + state(fs));
    }
    // a failure at every operation (5 operations with an app image, 4 without)
    const char* steps[] = {"unlink old odex", "unlink old app image", "rename vdex", "rename app image", "rename odex"};
    for (int newArt = 0; newArt < 2; ++newArt) {
        int count = newArt ? 5 : 4;
        for (int k = 0; k < count; ++k) {
            FakeFs fs; setup(fs, true, true, newArt);
            fs.fail_at = k; fs.fail_errno = (k % 2) ? EACCES : EIO;
            auto r = oh_adapter::CommitDexoptArtifacts(fs, O, T, newArt);
            int stepIdx = (!newArt && k >= 3) ? k + 1 : k;
            std::string tag = std::string(steps[stepIdx]) + (newArt ? " (with image)" : "");
            check(!r.ok && r.failed_step && std::strcmp(r.failed_step, steps[stepIdx]) == 0,
                  "failure reported at " + tag + ": " + (r.failed_step ? r.failed_step : "null"));
            check(r.error == fs.fail_errno, "failure at " + tag + ": its errno, not a later one's");
            if (k == 0) {
                check(state(fs) == "old/old/old", "retiring the old odex fails: the old set untouched: " + state(fs));
            } else {
                check(state(fs) == "-/-/-", "failure at " + tag + ": no odex, vdex or app image left: " + state(fs));
            }
            check(paired(fs), "failure at " + tag + ": never a mispaired odex");
        }
    }
    // a failure to retire the old odex followed by a kill later on: the commit must have stopped at the failure
    // (#114 review: without this, ignoring that failure is only caught by the step name)
    for (int newArt = 0; newArt < 2; ++newArt) {
        for (int k = 1; k < 6; ++k) {
            FakeFs fs; setup(fs, true, true, newArt);
            fs.fail_at = 0; fs.stop_at = k;
            bool stopped = false;
            try { oh_adapter::CommitDexoptArtifacts(fs, O, T, newArt); } catch (const Stop&) { stopped = true; }
            std::string tag = "odex not retired, kill at op " + std::to_string(k) + " image " + std::to_string(newArt);
            check(!stopped, tag + ": nothing ran after the failed retirement");
            check(state(fs) == "old/old/old" && paired(fs), tag + ": the old set untouched: " + state(fs));
        }
    }
    // a stop (killed) after every prefix
    for (int newArt = 0; newArt < 2; ++newArt) {
        for (int oldArt = 0; oldArt < 2; ++oldArt) {
            for (int k = 0; k < 6; ++k) {
                FakeFs fs; setup(fs, true, oldArt, newArt);
                fs.stop_at = k;
                bool stopped = false;
                try { oh_adapter::CommitDexoptArtifacts(fs, O, T, newArt); } catch (const Stop&) { stopped = true; }
                std::string tag = "stop at op " + std::to_string(k) + " image " + std::to_string(newArt)
                                  + " old image " + std::to_string(oldArt);
                check(paired(fs), tag + ": an odex only beside its own vdex / image: " + state(fs));
                if (stopped && k > 0) check(fs.gen(O + "/base.odex") == "-", tag + ": the old odex already retired");
            }
        }
    }
    std::printf("passed=%d failed=%d\n", n - fails, fails);
    return fails ? 1 : 0;
}
"""

AUDITS = [
    ('installer commits through CommitDexoptArtifacts with the POSIX ops', CPP,
     r'oh_adapter::PosixDexoptFsOps fs;\s*const oh_adapter::DexoptCommitResult committed = oh_adapter::CommitDexoptArtifacts\(fs, oatDir, tmpDir, haveArt\);\s*if \(!committed\.ok\) \{'),
    ('a failed commit removes the temp dir', CPP, r'if \(!committed\.ok\) \{.*?RemoveTreeShallow\(tmpDir\);\s*unlink\(refTmp\.c_str\(\)\);\s*return false;'),
    ('installer includes the header', CPP, r'#include "dexopt_commit\.h"'),
]


def audit(root):
    out = []
    src = (root / CPP).read_text()
    for what, f, pat in AUDITS:
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL audit: %s' % what)
    body = src[src.index('---- 5. Commit'):]
    body = body[:body.index('Trace(logPath, "[engine] committed')]
    if re.search(r'\brename\(\s*tmp(Vdex|Art|Oat)', body) or 'unlink(artFile' in body:
        out.append('FAIL audit: DexOptDeployedApk still renames / unlinks artifacts itself')
    return out


def run(root):
    fails = audit(root)
    passed = len(AUDITS) + 1 - len(fails)
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        return fails + ['FAIL no C++ compiler'], passed
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'driver.cpp').write_text(DRIVER)
        r = subprocess.run([cxx, '-std=c++17', '-Wall', '-Werror', '-I', str((root / HDR).parent), str(td / 'driver.cpp'),
                            '-o', str(td / 'driver')], capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL compile:\n' + r.stderr[-2000:]], passed
        r = subprocess.run([str(td / 'driver')], capture_output=True, text=True, timeout=60)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL driver rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-400:]))
        passed += int(m.group(1)) if m else 0
    return fails, passed


MUTATIONS = [
    ('old odex not retired first', HDR, '    if (fs.Unlink(odex) != 0 && errno != ENOENT) {\n        return {false, "unlink old odex", errno};   // nothing changed: the old set is still a set\n    }\n', ''),
    ('failure to retire the old odex ignored', HDR, '        return {false, "unlink old odex", errno};   // nothing changed: the old set is still a set', '        (void)0;   // ignored'),
    ('ENOENT not tolerated on the odex', HDR, '    if (fs.Unlink(odex) != 0 && errno != ENOENT) {', '    if (fs.Unlink(odex) != 0) {'),
    ('ENOENT not tolerated on the app image', HDR, '    if (fs.Unlink(art) != 0 && errno != ENOENT) {', '    if (fs.Unlink(art) != 0) {'),
    ('old app image kept', HDR, '    if (fs.Unlink(art) != 0 && errno != ENOENT) {\n        const int e = errno;\n        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "unlink old app image", e};\n    }\n', ''),
    ('vdex failure keeps the rest', HDR, '        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename vdex", e};', '        return {false, "rename vdex", e};'),
    ('image failure keeps the rest', HDR, '        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename app image", e};', '        return {false, "rename app image", e};'),
    ('odex failure keeps the rest', HDR, '        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename odex", e};', '        return {false, "rename odex", e};'),
    ('abandon leaves the vdex', HDR, '    fs.Unlink(oatDir + "/base.vdex");\n', ''),
    ('abandon leaves the image', HDR, '    fs.Unlink(oatDir + "/base.art");\n}', '}'),
    ('odex published before the vdex', HDR,
     '    if (fs.Rename(tmpDir + "/base.vdex", vdex) != 0) {\n        const int e = errno;\n        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename vdex", e};\n    }\n',
     '    if (fs.Rename(tmpDir + "/base.odex", odex) != 0) {\n        const int e = errno;\n        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename odex", e};\n    }\n    if (fs.Rename(tmpDir + "/base.vdex", vdex) != 0) {\n        const int e = errno;\n        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename vdex", e};\n    }\n'),
    ('app image ignored', HDR, '    if (haveArt && fs.Rename(tmpDir + "/base.art", art) != 0) {', '    if (false && fs.Rename(tmpDir + "/base.art", art) != 0) {'),
    ('errno read after the cleanup', HDR, '        const int e = errno;\n        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename vdex", e};', '        AbandonDexoptArtifacts(fs, oatDir);\n        return {false, "rename vdex", errno};'),
    ('wrong step named', HDR, 'return {false, "rename odex", e};', 'return {false, "rename vdex", e};'),
    ('installer renames itself again', CPP, '    const oh_adapter::DexoptCommitResult committed = oh_adapter::CommitDexoptArtifacts(fs, oatDir, tmpDir, haveArt);',
     '    rename(tmpVdex.c_str(), (oatDir + "/base.vdex").c_str());\n    const oh_adapter::DexoptCommitResult committed = oh_adapter::CommitDexoptArtifacts(fs, oatDir, tmpDir, haveArt);'),
    ('installer keeps the temp dir on failure', CPP, '        Trace(logPath, "[engine] commit failed at %s: %s", committed.failed_step, strerror(committed.error));\n        RemoveTreeShallow(tmpDir);', '        Trace(logPath, "[engine] commit failed at %s: %s", committed.failed_step, strerror(committed.error));'),
]


def main():
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (HDR, CPP):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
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
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_dexopt_commit_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
