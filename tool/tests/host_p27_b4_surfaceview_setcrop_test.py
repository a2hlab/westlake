#!/usr/bin/env python3
"""Compile the production crop JNI entry, transaction apply and B-4 state with a recording RS sink."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None
from host_surface_blast_test import ANW_SRC, BBQ_SRC, ROOT, SC_SRC, block, line, sources

MUTANTS = [
    ('SC1', '{ "nativeSetCrop", "(JJFFFF)V",', '{ "nativeSetCrop", "(JJIIII)V",'),
    ('SC2', '    g.hasCrop = true;\n    g.cl = l;', '    g.cl = l;'),
    ('SC3', 'if (!finite || r <= l || b <= t)', 'if (!finite)'),
    ('SC4', 'if (!finite || r <= l || b <= t)', 'if (r <= l || b <= t)'),
    ('SC5', '(p.hasCrop || p.hasPos) && effW', 'p.hasCrop && effW'),
    ('SC6', 'p.x + (p.hasCrop ? p.cl * p.sx : 0.0f)', 'p.x'),
    ('SC7', '            dst.cl = src.cl; dst.ct = src.ct;\n', ''),
    ('SC8', 'auto* sc = LiveScLocked(scH);\n    if (sc == nullptr) return;\n\n    const float width',
     'auto* sc = reinterpret_cast<OhSurfaceControl*>(scH);\n    if (sc == nullptr) return;\n\n    const float width'),
    ('mixed-window-crop', '    g.x = g.hasPos ? g.px : l;\n    g.y = g.hasPos ? g.py : t;',
     '    if (!g.hasPos) { g.x = l; g.y = t; }'),
]

DRIVER = r'''
#include <limits>
static LayerStateUpdate observed;
static int layers, windows, flushes, failures;
extern "C" void test_log(const char*, const char*, ...) {}
extern "C" int32_t oh_wm_get_last_session() { return 31; }
extern "C" void oh_wm_detach_layer_surface_async(int32_t) {}
extern "C" void oh_rs_set_layer_bounds(int32_t, float x, float y, float w, float h) {
    ++windows; observed.x = x; observed.y = y; observed.w = w; observed.h = h;
}
extern "C" void oh_rs_set_layer_alpha(int32_t, float) {}
extern "C" void oh_rs_set_layer_visible(int32_t, int32_t) {}
extern "C" void oh_rs_flush_transaction() { ++flushes; }
extern "C" int32_t oh_wm_set_layer_state(int32_t alias, uint64_t version, uint32_t mask,
        float x, float y, float w, float h, float, int32_t, int32_t, float, int32_t) {
    ++layers; observed = {alias, version, mask, x, y, w, h}; return 0;
}
static void check(const char* id, bool ok) {
    std::printf("%s %s\n", ok ? "PASS" : "FAIL", id);
    failures += !ok;
}
static bool rect(float x, float y, float w, float h) {
    return layers == 1 && windows == 0 && flushes == 1 && observed.alias == 62
        && (observed.mask & kLayerRect) && std::fabs(observed.x - x) < 0.01f
        && std::fabs(observed.y - y) < 0.01f && std::fabs(observed.w - w) < 0.01f
        && std::fabs(observed.h - h) < 0.01f;
}
static void reset() { observed = {}; layers = windows = flushes = 0; }
static void apply(jlong tx) { reset(); SC_nativeApplyTransaction(nullptr, nullptr, tx, 0, 0); }
using Crop = void (*)(JNIEnv*, jclass, jlong, jlong, jfloat, jfloat, jfloat, jfloat);
int main() {
    JNIEnv env;
    int rc = register_SurfaceControlBridge(&env);
    auto crop = reinterpret_cast<Crop>(env.crop);
    check("SC1", rc == 0 && crop != nullptr && crop == EXPECTED_CROP);
    auto setCrop = [crop](jlong tx, jlong sc, float l, float t, float r, float b) {
        if (crop) crop(nullptr, nullptr, tx, sc, l, t, r, b);
    };
    jlong win = test_sc_create("window", 0);
    oh_sc_attach_session(win, 31);
    jlong container = test_sc_create_sized("container", win, kFxSurfaceContainer, 0, 0);
    jlong blast = test_sc_create_sized("BLAST", container, kFxSurfaceBlast, 1080, 608);
    if (oh_sc_attach_layer(blast, oh_sc_identity(blast), 62) != 0) return 2;
    jlong tx = SC_nativeCreateTransaction(nullptr, nullptr);
    jlong other = SC_nativeCreateTransaction(nullptr, nullptr);
    SC_nativeSetPosition(nullptr, nullptr, tx, container, 0, 109);
    apply(tx);
    check("SC5", rect(0, 109, 1080, 608));

    auto render = [&](float x, float y, float sx, float sy) {
        SC_nativeSetPosition(nullptr, nullptr, tx, container, x, y);
        test_tx_matrix(tx, container, sx, 0, 0, sy);
        setCrop(tx, container, 0, 0, 1080, 608);
        apply(tx);
    };
    render(0, 109, 1, 1);
    bool portrait = rect(0, 109, 1080, 608);
    setCrop(tx, container, 0, 0, 1000, 600);
    apply(tx);
    bool explicitCrop = rect(0, 109, 1000, 600);
    render(180, 0, 1920.0f / 1080, 1080.0f / 608);
    check("SC2", portrait && explicitCrop && rect(180, 0, 1920, 1080));

    auto rejects = [&](float l, float t, float r, float b) {
        // No pending entry or transaction emission, and the previous geometry remains replayable.
        setCrop(tx, container, l, t, r, b);
        bool empty = test_tx_pending(tx) == 0;
        apply(tx);
        bool untouched = layers == 0 && windows == 0 && flushes == 0;
        SC_nativeSetPosition(nullptr, nullptr, tx, container, 180, 0);
        apply(tx);
        return empty && untouched && rect(180, 0, 1920, 1080);
    };
    bool empty = rejects(0, 0, 0, 0);
    bool inverted = rejects(100, 100, 50, 100);
    check("SC3", empty && inverted);
    float nan = std::numeric_limits<float>::quiet_NaN();
    float inf = std::numeric_limits<float>::infinity();
    float max = std::numeric_limits<float>::max();
    bool badL = rejects(nan, 0, 1080, 608);
    bool badR = rejects(0, 0, inf, 608);
    bool badT = rejects(0, -inf, 1080, 608);
    bool overflow = rejects(-max, 0, max, 608);
    check("SC4", badL && badR && badT && overflow);

    SC_nativeSetPosition(nullptr, nullptr, tx, container, 0, 380);
    test_tx_matrix(tx, container, 2, 0, 0, 2);
    setCrop(tx, container, 10, 20, 110, 220);
    apply(tx);
    check("SC6", rect(20, 420, 200, 400));
    test_tx_crop_at(tx, container, 25, 30, 250, 360);
    apply(tx);
    check("window-crop", rect(50, 440, 450, 660));
    test_tx_crop_at(tx, container, 12, 15, 300, 320);
    setCrop(other, container, 10, 20, 110, 220);
    test_tx_merge(tx, other);
    apply(tx);
    bool merged = rect(20, 420, 200, 400);
    apply(other);
    check("SC7", merged && layers == 0 && flushes == 0);

    bool cleared = true;
    for (jlong clearTx : {tx, other}) {
        setCrop(tx, container, 10, 20, 110, 220);
        apply(tx);
        setCrop(tx, container, 10, 20, 110, 220);
        setCrop(clearTx, container, 0, 0, -1, -1);
        if (clearTx != tx) test_tx_merge(tx, clearTx);
        apply(tx);
        cleared &= rect(0, 380, 2160, 1216);
    }
    check("clear-crop", cleared);

    auto windowRect = [&] {
        return windows == 1 && layers == 0 && flushes == 1
            && observed.x == 300 && observed.y == 400 && observed.w == 100 && observed.h == 200;
    };
    bool windowOrder = true;
    for (bool cropFirst : {false, true}) {
        if (cropFirst) setCrop(tx, win, 10, 20, 110, 220);
        SC_nativeSetPosition(nullptr, nullptr, tx, win, 300, 400);
        if (!cropFirst) setCrop(tx, win, 10, 20, 110, 220);
        apply(tx);
        windowOrder &= windowRect();
    }
    check("window-order", windowOrder);
    SC_nativeSetPosition(nullptr, nullptr, tx, win, 300, 400);
    setCrop(other, win, 10, 20, 110, 220);
    test_tx_merge(tx, other);
    apply(tx);
    check("window-merge", windowRect());

    bool mixedCrop = true;
    for (jlong cropTx : {tx, other}) {
        SC_nativeSetPosition(nullptr, nullptr, tx, win, 300, 400);
        test_tx_crop_at(tx, win, 20, 30, 220, 330);
        setCrop(cropTx, win, 10, 20, 110, 220);
        if (cropTx != tx) test_tx_merge(tx, cropTx);
        apply(tx);
        mixedCrop &= windowRect();
    }
    check("mixed-window-crop", mixedCrop);

    // Layout-compatible but unregistered objects make missing membership observable without invalid memory.
    OhSurfaceControl foreign{}; foreign.magic = kScMagic; foreign.identity = 999;
    OhTransaction foreignTx{}; foreignTx.magic = kTxMagic;
    setCrop(tx, reinterpret_cast<jlong>(&foreign), 10, 20, 110, 220);
    setCrop(reinterpret_cast<jlong>(&foreignTx), container, 10, 20, 110, 220);
    bool foreignIgnored = test_tx_pending(tx) == 0 && foreignTx.pending.empty();
    apply(tx);
    jlong released = test_sc_create("released", win);
    test_sc_release(released);
    if (foreignIgnored) setCrop(tx, released, 10, 20, 110, 220);
    check("SC8", foreignIgnored && test_tx_pending(tx) == 0 && layers == 0 && windows == 0);
    jlong releasedTx = SC_nativeCreateTransaction(nullptr, nullptr);
    SC_txRelease(releasedTx);
    setCrop(releasedTx, container, 10, 20, 110, 220);
    check("released-transaction", test_tx_pending(tx) == 0);
    SC_txRelease(tx); SC_txRelease(other);
    test_sc_release(blast); test_sc_release(container); test_sc_release(win);
    return failures ? 1 : 0;
}
'''


def execute(source, root, cxx, folder):
    folder.mkdir()
    core, _, _ = sources(source, (root / BBQ_SRC).read_text(), (root / ANW_SRC).read_text())
    core = core.replace('struct JNIEnv {', r"""
struct JNINativeMethod { const char* name; const char* signature; void* fn; };
constexpr int JNI_OK = 0;
struct JNIEnv {
    void* crop = nullptr;
    jclass FindClass(const char* name) { return const_cast<char*>(name); }
    bool ExceptionCheck() { return false; }
    void ExceptionClear() {}
    void DeleteLocalRef(jobject) {}
    int RegisterNatives(jclass cls, const JNINativeMethod* methods, int count) {
        if (count != 1) return -1;
        const auto& m = methods[0];
        if (std::strcmp(static_cast<const char*>(cls), "android/view/SurfaceControl") == 0 &&
                std::strcmp(m.name, "nativeSetCrop") == 0) {
            if (std::strcmp(m.signature, "(JJFFFF)V") != 0) return -1;
            crop = m.fn;
        }
        return JNI_OK;
    }
""", 1)
    crop = 'void SC_nativeSetCrop(' in source
    entries = ('SC_nativeCreateTransaction', 'SC_txRelease', 'SC_nativeApplyTransaction',
               'SC_nativeGetNativeSurfaceControlFinalizer', 'SC_nativeGetHandle', 'SC_nativeGetLayerId',
               'SC_nativeSetTransformHint', 'SC_nativeGetTransformHint', 'SC_nativeGetNativeTransactionFinalizer',
               'SS_nativeCreate', 'SS_nativeDestroy')
    if crop:
        entries += ('SC_nativeSetCrop',)
    unit = core + '\nnamespace oh_adapter { namespace {\n' + block(source, r'^struct OhSurfaceSession \{')
    unit += line(source, r'^constexpr uint32_t kSsMagic.*$')
    for name in entries:
        unit += block(source, rf'^(?:void|jlong|jint) {name}\(')
    for table in ('kMethods', 'kSessionMethods'):
        unit += block(source, rf'^const JNINativeMethod {table}\[\]')
    unit += '}\n' + block(source, r'^int register_SurfaceControlBridge\(') + '}\n'
    unit += '#define EXPECTED_CROP ' + ('SC_nativeSetCrop' if crop else 'nullptr') + '\n'
    (folder / 'core.cpp').write_text(unit + DRIVER)
    build = [cxx, '-std=c++17', '-pthread', 'core.cpp', '-o', 'probe']
    for label, argv in [('compile', build), ('run', ['./probe'])]:
        result = subprocess.run(argv, cwd=folder, capture_output=True, text=True, timeout=90)
        for key, value in [('stdout', result.stdout), ('stderr', result.stderr), ('rc', f'{result.returncode}\n')]:
            (folder / f'{label}.{key}').write_text(value)
        if label == 'compile' and result.returncode:
            raise RuntimeError(result.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--expect-old', action='store_true')
    parser.add_argument('--selftest-mutations', action='store_true')
    args = parser.parse_args()
    paths = (SC_SRC, BBQ_SRC, ANW_SRC)
    source = (args.source_root / SC_SRC).read_text()
    if mutanchors is None:
        print('setCrop probe requires mutanchors.py', file=sys.stderr)
        return 3
    if mutanchors.only():
        for test, old, _ in MUTANTS:
            mutanchors.check(test, source, old)
        mutanchors.done(len(MUTANTS))
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        return 3
    folder = args.out or Path(tempfile.mkdtemp(prefix='b4-setcrop-'))
    folder.mkdir(parents=True, exist_ok=True)
    for path in paths:
        print(f'{hashlib.sha256((args.source_root / path).read_bytes()).hexdigest()}  {path}')
    result = execute(source, args.source_root, cxx, folder / 'production')
    print(result.stdout, end='')
    failed = set(re.findall(r'^FAIL (\S+)$', result.stdout, re.M))
    if args.expect_old:
        return int(result.returncode != 1 or not {'SC1', 'SC2', 'SC5'} <= failed)
    if result.returncode:
        return 1
    if args.selftest_mutations:
        for test, old, new in MUTANTS:
            if source.count(old) != 1:
                raise ValueError(f'{test}: mutation anchor is not unique')
            result = execute(source.replace(old, new, 1), args.source_root, cxx, folder / test)
            if result.returncode != 1 or f'FAIL {test}' not in result.stdout.splitlines():
                print(f'{test} SURVIVED rc={result.returncode}')
                return 1
            print(f'{test} KILLED rc=1')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
