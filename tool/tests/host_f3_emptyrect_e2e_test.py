#!/usr/bin/env python3
"""End-to-end host test of the Surface design F3 invariant (PR #195 review S3; westlake 6b80c26, WESTLAKE-DAILY-20261121
card B3): the guard's one production trigger, through the real code on both sides of the C face.

A parentless, session-attached SurfaceControl created 0x0 (WindowSessionAdapter.relayout's shape when the size is not
known yet) given only a setPosition: SC_nativeSetPosition falls back to the creation size, ApplyTransaction commits it
for the window's session, and oh_rs_set_layer_bounds(session, 5, 6, 0, 0) reaches the session client's real C face ->
OhSceneSessionClient::setWindowBounds, which refuses it.  Checked: the refusal W line, whole (the format the board
check pb_strict w1 pairs with the zero-size [IPC] ENTER trace), and no bounds and no frame on the window's content
node.  Control: the same path with a 640x480 window SurfaceControl lands bounds + frame on its node.

How: the SurfaceControl bridge as host_surface_blast_test.py builds it (its fakes; its main renamed away), whose fake
oh_rs_set_layer_bounds also forwards to the client; the session client as host_layer_surface_test.py builds it (its
fake RS), its real oh_rs_set_layer_bounds renamed e2e_client_rs_set_layer_bounds, compiled into a shared library with
hidden visibility so the two harnesses' same-named fakes (g_rs, test_log, oh_wm_*) never meet; only e2e_* is
exported.

--selftest-mutations: the guard removed / the bridge's container-only rule ignored must fail a check.
Needs clang++ or g++ (SKIP otherwise; --require-cxx exits 3).
Run: python3 tool/tests/host_f3_emptyrect_e2e_test.py [--selftest-mutations] [--require-cxx]
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import host_layer_surface_test as LS   # noqa: E402
import host_surface_blast_test as BL   # noqa: E402

ROOT = HERE.parents[1]

CLIENT_API = r'''
#include <cstdarg>
std::vector<std::string> g_wlog;
extern "C" void test_log(const char* lvl, const char* fmt, ...) {
    if (std::string(lvl) != "W") return;
    std::string f(fmt);
    for (size_t k; (k = f.find("{public}")) != std::string::npos;) f.erase(k, 8);
    char buf[1024];
    va_list ap; va_start(ap, fmt); std::vsnprintf(buf, sizeof buf, f.c_str(), ap); va_end(ap);
    g_wlog.push_back(buf);
}
using oh_adapter::OhSceneSessionClient;
#define E2E extern "C" __attribute__((visibility("default")))
E2E uint64_t e2e_session(int32_t pid) {   // a session with root and content node (as host_layer_surface_test's newSession)
    OhSceneSessionClient& c = OhSceneSessionClient::getInstance();
    auto rec = std::make_shared<OhSceneSessionClient::SessionRecord>();
    rec->persistentId = pid; rec->width = 1000; rec->height = 2000;
    rec->windowNodeId = ++g_rs.nextId; rec->rootNodeId = ++g_rs.nextId; rec->childNodeId = ++g_rs.nextId;
    g_rs.kids[rec->windowNodeId].push_back(rec->rootNodeId);
    g_rs.kids[rec->rootNodeId].push_back(rec->childNodeId);
    std::lock_guard<std::mutex> l(c.tableMutex_);
    c.sessions_[pid] = rec;
    return rec->childNodeId;
}
E2E int e2e_bounds(uint64_t n) { return g_rs.boundsCalls[n]; }
E2E int e2e_frames(uint64_t n) { return g_rs.frameCalls[n]; }
E2E int e2e_rect_is(uint64_t n, float x, float y, float w, float h) { return g_rs.rect[n] == std::vector<float>({x, y, w, h}); }
E2E int e2e_wlog(const char* needle) { int k = 0; for (auto& l : g_wlog) if (l.find(needle) != std::string::npos) ++k; return k; }
'''

DRIVER = r'''
#include <cstdint>
#include <cstdio>
#include <string>
extern "C" uint64_t e2e_session(int32_t);
extern "C" int e2e_bounds(uint64_t);
extern "C" int e2e_frames(uint64_t);
extern "C" int e2e_rect_is(uint64_t, float, float, float, float);
extern "C" int e2e_wlog(const char*);
extern "C" long long test_sc_create_sized(const char*, long long, int, int, int);
extern "C" int oh_sc_attach_session(long long, int32_t);
extern "C" long long oh_tx_new();
extern "C" void test_tx_pos(long long, long long);
extern "C" int oh_tx_apply(long long);
extern int e2e_forwarded;
static int passes = 0, fails = 0;
static void check(const char* n, bool ok) { if (ok) ++passes; else { ++fails; std::printf("FAIL %s\n", n); } }
int main() {
    // the westlake shape's only path to the C face: a window SurfaceControl created 0x0, setPosition only
    const uint64_t node = e2e_session(43);
    long long win = test_sc_create_sized("VRI[e2e0x0]", 0, 0, 0, 0);
    check("e2e: the window SurfaceControl attached to session 43", oh_sc_attach_session(win, 43) == 0);
    long long tx = oh_tx_new();
    test_tx_pos(tx, win);
    oh_tx_apply(tx);
    check("e2e: the bridge sent the 0x0 bounds through the C face (the trigger is real)", e2e_forwarded == 1);
    check("e2e: setWindowBounds refused it -- the whole refusal line",
          e2e_wlog("setWindowBounds: window=43 empty rect [5.0,6.0,0.0,0.0] not written (invariant: an empty rectangle "
                   "never overwrites a window / content node or a layer node; Android hides by visibility, not by a 0x0 "
                   "rect; westlake 6b80c26)") == 1);
    check("e2e: no bounds and no frame on the window's content node", e2e_bounds(node) == 0 && e2e_frames(node) == 0);
    // control: the same path with a sized window SurfaceControl lands
    const uint64_t node2 = e2e_session(44);
    long long win2 = test_sc_create_sized("VRI[e2e640]", 0, 0, 640, 480);
    oh_sc_attach_session(win2, 44);
    long long tx2 = oh_tx_new();
    test_tx_pos(tx2, win2);
    oh_tx_apply(tx2);
    check("e2e control: a 640x480 window's setPosition lands bounds + frame on its node",
          e2e_bounds(node2) == 1 && e2e_frames(node2) == 1 && e2e_rect_is(node2, 5, 6, 640, 480));
    check("e2e control: nothing refused for it", e2e_wlog("setWindowBounds: window=44 empty rect") == 0);
    std::printf("passed=%d failed=%d\n", passes, fails);
    return fails ? 1 : 0;
}
'''

FAKE_BOUNDS = 'extern "C" void oh_rs_set_layer_bounds(int32_t s, float x, float y, float w, float h) {\n'


def sources(root):
    cpp, hdr = (root / LS.CPP).read_text(), (root / LS.HDR).read_text()
    client, _ = LS.sources(cpp, hdr)
    real = 'extern "C" void oh_rs_set_layer_bounds('
    if client.count(real) != 1:
        raise SystemExit('the client C face oh_rs_set_layer_bounds not found once')
    client = client.replace(real, 'extern "C" __attribute__((visibility("default"))) void e2e_client_rs_set_layer_bounds(') + CLIENT_API
    sc, bbq, anw = ((root / p).read_text() for p in (BL.SC_SRC, BL.BBQ_SRC, BL.ANW_SRC))
    sess = (root / BL.SESSION_H).read_text()
    bits = ''.join('constexpr uint32_t %s = %s;\n' % (k, re.search(r'static constexpr uint32_t %s = (.*);$' % k, sess, re.M).group(1))
                   for k in BL.LAYER_BITS)
    main = re.sub(r'// @@LAYER_BITS.*?// LAYER_BITS@@\n', lambda _: bits, BL.MAIN, flags=re.S)
    if main.count('int main() {') != 1 or main.count(FAKE_BOUNDS) != 1:
        raise SystemExit('host_surface_blast_test MAIN changed shape')
    main = main.replace('int main() {', 'int blast_main() {')
    main = main.replace(FAKE_BOUNDS, 'extern "C" void e2e_client_rs_set_layer_bounds(int32_t, float, float, float, float);\n'
                        'int e2e_forwarded = 0;\n' + FAKE_BOUNDS
                        + '    ++e2e_forwarded; e2e_client_rs_set_layer_bounds(s, x, y, w, h);\n')
    return client, BL.sources(sc, bbq, anw) + (main,)


def run(root, cxx):
    if cxx is None:
        return 0, 0, ['SKIP: no clang++ / g++'], True
    client, bridge = sources(root)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        shutil.copy(root / LS.MODEL, td / 'root_child_order.h')
        shutil.copy(root / LS.SWITCH, td / 'b4_layer_switch.h')
        (td / 'client.cpp').write_text(client)
        lib = td / 'libe2eclient.so'
        r = subprocess.run([cxx, '-std=c++17', '-w', '-fPIC', '-shared', '-fvisibility=hidden', '-I', str(td),
                            str(td / 'client.cpp'), '-o', str(lib), '-lpthread'], capture_output=True, text=True)
        if r.returncode:
            return 0, 1, ['FAIL compile client:\n' + r.stderr[-4000:]], False
        objs = []
        for n, text in zip(('sc', 'bbq', 'anw', 'blastmain', 'driver'), bridge + (DRIVER,)):
            (td / (n + '.cpp')).write_text(text)
            r = subprocess.run([cxx, '-std=c++17', '-c', '-w', str(td / (n + '.cpp')), '-o', str(td / (n + '.o'))],
                               capture_output=True, text=True)
            if r.returncode:
                return 0, 1, ['FAIL compile %s:\n%s' % (n, r.stderr[-4000:])], False
            objs.append(str(td / (n + '.o')))
        r = subprocess.run([cxx] + objs + [str(lib), '-Wl,-rpath,' + str(td), '-o', str(td / 't'), '-lpthread'],
                           capture_output=True, text=True)
        if r.returncode:
            return 0, 1, ['FAIL link:\n' + r.stderr[-4000:]], False
        try:
            r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return 0, 1, ['FAIL behaviour binary hung'], False
        out, passed, failed = [], 0, 0
        for l in r.stdout.splitlines():
            if l.startswith('FAIL'):
                out.append(l)
            m = re.match(r'passed=(\d+) failed=(\d+)', l)
            if m:
                passed, failed = int(m.group(1)), int(m.group(2))
        if r.returncode and not out:
            failed += 1
            out.append('FAIL behaviour binary rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return passed, failed, out, False


MUTATIONS = [
    ('the setWindowBounds guard removed', LS.CPP,
     '            refused = RefuseEmptyRectLocked(w, h, (child != nullptr) ? child->emptyRectNoted : rec->emptyRectNoted, say);\n',
     ''),
    ('setPosition takes no creation-size fallback (the trigger lost)', BL.SC_SRC,
     '    if (g.w == 0.0f && g.h == 0.0f) {\n        g.w = static_cast<float>(sc->width);',
     '    if (false) {\n        g.w = static_cast<float>(sc->width);'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('host_f3_emptyrect_e2e_test: no C++ compiler')
        return 3
    passed, failed, out, skipped = run(ROOT, cxx)
    for l in out:
        print(l)
    print('passed=%d failed=%d' % (passed, failed))
    if '--selftest-mutations' in sys.argv and not skipped:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LS.CPP, LS.HDR, LS.MODEL, LS.SWITCH, BL.SC_SRC, BL.BBQ_SRC, BL.ANW_SRC, BL.SESSION_H):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                _, f2, o2, _ = run(td, cxx)
                killed = f2 > 0
                survived += 0 if killed else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if killed else 'SURVIVED', name,
                                            ('  <- ' + o2[0].splitlines()[0][:100]) if o2 else ''))
        print('mutations: %d survived' % survived)
        failed += survived
    print('host_f3_emptyrect_e2e_test:', 'PASS' if failed == 0 else 'FAIL', '(skipped)' if skipped else '')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
