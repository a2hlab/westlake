#!/usr/bin/env python3
# host-suite: darwin-safe
"""Round r5r host & mutation tests for:
  1. OHOS BMS patch registration completeness (prevents silent patch drops like
     bundle_mgr_host_impl.gms-auth-read.cpp.patch / base_bundle_installer.vending-source.cpp.patch
     from apply_ohos_patches.sh and libbms.z.so).
  2. ContextImpl.getFilesDir() fail-closed redacted GMS placeholder return so GMS
     ProviderInstallerImpl.insertProvider() installs GmsCore_OpenSSL under gms_d2=true
     without touching disk, exposing private paths, or weakening DE/foreign-UID/stream isolation.

Run:
  python3 tool/tests/host_r5r_bms_auth_read_and_gms_ssl_test.py
  python3 tool/tests/host_r5r_bms_auth_read_and_gms_ssl_test.py --selftest-mutations
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

ROOT = Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index('--source-root') + 1]).resolve()

APPLY_OHOS = 'build/inner/apply_ohos_patches.sh'
BMS_PATCH_DIR = 'src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src'
GMS_AUTH_READ_PATCH = f'{BMS_PATCH_DIR}/bundle_mgr_host_impl.gms-auth-read.cpp.patch'
VENDING_SOURCE_PATCH = f'{BMS_PATCH_DIR}/base_bundle_installer.vending-source.cpp.patch'
CONTEXT_PATCH = 'src/aosp_patches/frameworks/base/core/java/android/app/ContextImpl.java.patch'
CONTEXT_PREFS_PATCH = (
    'src/aosp_patches/frameworks/base/core/java/android/app/ContextImpl.gms-d2-preferences.java.patch'
)
SCENE_CLIENT_CPP = 'src/framework/app-bridge/window/jni/oh_scene_session_client.cpp'
RDB_PATCH = f'{BMS_PATCH_DIR}/rdb/rdb_data_manager.cpp.patch'

FILESDIR_MUTANTS = [
    (
        'R5R_M01_drop_de_guard_filesdir',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
        '+            if (d2StorageEnabled() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
    ),
    (
        'R5R_M02_drop_placeholder_guard_filesdir',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && true\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
    ),
    (
        'R5R_M03_drop_exact_path_guard_filesdir',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && true) {',
    ),
    (
        'R5R_M04_drop_d2_gate_filesdir',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
        '+            if (true && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {',
    ),
    (
        'R5R_M05_mkdir_on_redacted_filesdir',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {\n'
        '+                return mFilesDir;\n'
        '+            }',
        '+            if (d2StorageEnabled() && !isDeviceProtectedStorage() && isRedactedGmsPlaceholder()\n'
        '+                    && "/nonexistent/redacted/com.google.android.gms/files".equals(mFilesDir.getPath())) {\n'
        '+                return ensurePrivateDirExists(mFilesDir);\n'
        '+            }',
    ),
]


def find_jdk() -> tuple[str, str]:
    candidates = []
    if os.environ.get('JAVA_HOME'):
        candidates.append(Path(os.environ['JAVA_HOME']) / 'bin')
    for aosp in (os.environ.get('AOSP_ROOT', ''), '/build/aosp17'):
        if not aosp:
            continue
        p = Path(aosp) / 'prebuilts/jdk/jdk21'
        for host in ('linux-x86', 'darwin-arm64'):
            if (p / host / 'bin/javac').is_file():
                candidates.append(p / host / 'bin')
    for b in candidates:
        if (b / 'javac').is_file() and (b / 'java').is_file():
            return str(b / 'javac'), str(b / 'java')
    jc, jv = shutil.which('javac'), shutil.which('java')
    if jc and jv:
        return jc, jv
    hostreq.skip('host_r5r_bms_auth_read_and_gms_ssl_test', 'JDK required')


def verify_bms_patch_registration(apply_sh_text: str) -> None:
    patch_dir = ROOT / BMS_PATCH_DIR
    host_patches = sorted(p.name for p in patch_dir.glob('bundle_mgr_host_impl*.patch'))
    installer_patches = sorted(p.name for p in patch_dir.glob('base_bundle_installer*.patch'))
    assert len(host_patches) >= 7, f'Expected >=7 bundle_mgr_host_impl patches, found {host_patches}'
    assert 'bundle_mgr_host_impl.gms-auth-read.cpp.patch' in host_patches
    assert 'base_bundle_installer.vending-source.cpp.patch' in installer_patches

    # Every bundle_mgr_host_impl patch MUST appear in OH_DIFF_PATCH_LIST, the group case, AND _oh_apply_bms_host_patches call.
    for name in host_patches:
        rel = f'foundation/bundlemanager/bundle_framework/services/bundlemgr/src/{name}'
        assert f'"{rel}"' in apply_sh_text, f'Missing {rel} from OH_DIFF_PATCH_LIST in {APPLY_OHOS}'
        suffix = name[len('bundle_mgr_host_impl'):]
        assert f'$patch_prefix{suffix}' in apply_sh_text, (
            f'Missing $patch_prefix{suffix} from _oh_apply_bms_host_patches invocation in {APPLY_OHOS}'
        )
        if name != 'bundle_mgr_host_impl.cpp.patch':
            assert f'${{host_impl_rel%.cpp}}{suffix}' in apply_sh_text, (
                f'Missing ${{host_impl_rel%.cpp}}{suffix} from host group case in {APPLY_OHOS}'
            )

    for name in installer_patches:
        rel = f'foundation/bundlemanager/bundle_framework/services/bundlemgr/src/{name}'
        assert f'"{rel}"' in apply_sh_text, f'Missing {rel} from OH_DIFF_PATCH_LIST in {APPLY_OHOS}'

    # Structural security invariants of gms-auth-read & vending-source patches
    auth_patch = (ROOT / GMS_AUTH_READ_PATCH).read_text()
    for req in (
        'constexpr int32_t ADAPTER_MINIMAL_PACKAGE_RECORD = 0x20000081;',
        'if (!IsGmsD2Enabled())',
        'if (uid < 0 || userId != uid / Constants::BASE_USER_RANGE)',
        '5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402',
        '7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053',
        'storage->ReadStoredBundle(bundleName, committed)',
        'minimal.applicationInfo.accessTokenId = 0;',
    ):
        assert req in auth_patch, f'gms-auth-read patch missing required invariant: {req}'

    vend_patch = (ROOT / VENDING_SOURCE_PATCH).read_text()
    assert 'APK install refused: %{public}s is an existing non-Android bundle' in vend_patch
    assert 'appInfo.installSource   = GetInstallSource(installParam);' in vend_patch

    # If a built libbms.z.so exists in out/oh-service, verify both patches actually compiled into the ELF!
    libbms = ROOT / 'out/oh-service/libbms.z.so'
    if libbms.is_file():
        data = libbms.read_bytes()
        has_refused = b'APK install refused:' in data
        has_lit = struct.pack('<I', 0x20000081) in data
        # Also detect ARM64 mov wX, #0x81; movk wX, #0x2000, lsl #16 (in case compiler uses mov/movk instead of literal pool)
        has_movk = False
        if not has_lit:
            for off in range(0, len(data) - 4, 4):
                ins = struct.unpack_from('<I', data, off)[0]
                if (ins & 0xFFFFFFE0) == 0x72A40000:
                    prev = struct.unpack_from('<I', data, off - 4)[0] if off >= 4 else 0
                    if (prev & 0xFFFFFFE0) == 0x52801020:
                        has_movk = True
                        break
        assert has_refused, f'{libbms} missing vending-source patch string (APK install refused:)'
        assert has_lit or has_movk, f'{libbms} missing gms-auth-read 0x20000081 handler!'


def strip_patch_added(patch_text: str, start_marker: str, end_marker: str) -> str:
    lines = patch_text.splitlines()
    out = []
    collecting = False
    for line in lines:
        if not collecting and start_marker in line:
            collecting = True
        if collecting:
            if line.startswith('+') and not line.startswith('+++'):
                out.append(line[1:])
            elif line.startswith(' '):
                out.append(line[1:])
            if end_marker in line:
                break
    assert out, f'Could not extract {start_marker!r}..{end_marker!r}'
    return '\n'.join(out)


def extract_filesdir_body(prefs_patch_text: str) -> str:
    lines = prefs_patch_text.splitlines()
    out = []
    collecting = False
    for line in lines:
        if not collecting and 'if (mFilesDir == null)' in line:
            collecting = True
        if collecting:
            if line.startswith('@@') or line.startswith('---') or line.startswith('+++'):
                break
            if line.startswith('+') and not line.startswith('+++'):
                out.append(line[1:])
            elif line.startswith(' '):
                out.append(line[1:])
            if 'return ensurePrivateDirExists(mFilesDir);' in line:
                break
    assert out, 'Could not extract getFilesDir() hunk from ContextImpl.gms-d2-preferences.java.patch'
    return '        synchronized (mSync) {\n' + '\n'.join(out) + '\n        }\n    }'


def run_filesdir_suite(javac: str, java: str, ctx_patch_text: str, prefs_patch_text: str) -> tuple[bool, str]:
    placeholder_fn = strip_patch_added(
        ctx_patch_text,
        '+    private boolean isRedactedGmsPlaceholder() {',
        '+                && !new File("/nonexistent").exists();',
    ) + '\n    }'
    check_owner_fn = strip_patch_added(
        ctx_patch_text,
        '+    private void checkD2StorageOwner() {',
        '+            throw new SecurityException("Data directory belongs to another UID");',
    ) + '\n        }\n    }'
    check_path_fn = strip_patch_added(
        ctx_patch_text,
        '+    private void checkD2StoragePath(File path) {',
        '+                throw new SecurityException("Path escaped device-protected storage");',
    ) + '\n            }\n        }\n    }'
    filesdir_body = extract_filesdir_body(prefs_patch_text)

    driver = f'''import java.io.File;
import java.io.IOException;

public class R5rFilesDirTest {{
    static final String PH = "/nonexistent/redacted/com.google.android.gms";

    static class Process {{
        static int myUid = 20010500;
        static int myUid() {{ return myUid; }}
    }}

    static class ApplicationInfo {{
        int uid;
        String packageName;
        String dataDir;
        String credentialProtectedDataDir;
        String deviceProtectedDataDir;
    }}

    static class LoadedApk {{
        final ApplicationInfo ai;
        LoadedApk(ApplicationInfo ai) {{ this.ai = ai; }}
        ApplicationInfo getApplicationInfo() {{ return ai; }}
    }}

    static class ContextHarness {{
        static boolean sD2 = true;
        final Object mSync = new Object();
        final LoadedApk mPackageInfo;
        final boolean mDeviceProtected;
        File mFilesDir;
        int mkdirCalls = 0;

        ContextHarness(ApplicationInfo ai, boolean de) {{
            this.mPackageInfo = new LoadedApk(ai);
            this.mDeviceProtected = de;
        }}

        static boolean d2StorageEnabled() {{ return sD2; }}
        boolean isDeviceProtectedStorage() {{ return mDeviceProtected; }}

        private static File canonicalStoragePath(File path) {{
            try {{ return path.getCanonicalFile(); }}
            catch (IOException e) {{ throw new IllegalStateException(e); }}
        }}

        File getDataDir() {{
            final boolean d2 = d2StorageEnabled();
            final boolean redacted = d2 && isRedactedGmsPlaceholder();
            if (d2 && !redacted) checkD2StorageOwner();
            ApplicationInfo ai = mPackageInfo.getApplicationInfo();
            String dir = mDeviceProtected ? ai.deviceProtectedDataDir : ai.credentialProtectedDataDir;
            return dir != null ? new File(dir) : null;
        }}

        File ensurePrivateDirExists(File file) {{
            mkdirCalls++;
            return file;
        }}

        static File makeFilename(File base, String name) {{
            return new File(base, name);
        }}

{check_owner_fn}

{check_path_fn}

{placeholder_fn}

        public File getFilesDir() {{
{filesdir_body}

        public File getFileStreamPath(String name) {{
            final File path = makeFilename(getFilesDir(), name);
            checkD2StoragePath(path);
            return path;
        }}
    }}

    static void expectSec(String label, Runnable r) {{
        try {{
            r.run();
            throw new AssertionError("Expected SecurityException for: " + label);
        }} catch (SecurityException expected) {{
            // PASS
        }}
    }}

    static ApplicationInfo makeAi(String pkg, int uid, String data, String ce, String de) {{
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = pkg;
        ai.uid = uid;
        ai.dataDir = data;
        ai.credentialProtectedDataDir = ce;
        ai.deviceProtectedDataDir = de;
        return ai;
    }}

    public static void main(String[] args) {{
        ContextHarness.sD2 = true;
        Process.myUid = 20010500;

        // 1. Positive: CE verified redacted GMS placeholder returns /nonexistent/redacted/com.google.android.gms/files with ZERO mkdir!
        ContextHarness ceGms = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, PH, PH, PH), false);
        File f = ceGms.getFilesDir();
        if (!new File(PH, "files").equals(f)) throw new AssertionError("Unexpected filesDir: " + f);
        if (ceGms.mkdirCalls != 0) throw new AssertionError("Redacted GMS getFilesDir must NOT call ensurePrivateDirExists!");

        // 2. Negative: openFile/getFileStreamPath on the SAME redacted GMS context MUST still fail closed!
        expectSec("getFileStreamPath on redacted GMS", () -> ceGms.getFileStreamPath("phenotype.pb"));

        // 3. Negative: DE storage on redacted GMS context MUST fail closed!
        ContextHarness deGms = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, PH, PH, PH), true);
        expectSec("DE redacted GMS getFilesDir", deGms::getFilesDir);

        // 4. Negative: Foreign non-GMS package with placeholder MUST fail closed (both cold and cached mFilesDir)!
        ContextHarness otherForeign = new ContextHarness(
                makeAi("com.evil.other", 20010100, PH, PH, PH), false);
        expectSec("foreign non-GMS getFilesDir", otherForeign::getFilesDir);
        ContextHarness otherForeignCached = new ContextHarness(
                makeAi("com.evil.other", 20010100, PH, PH, PH), false);
        otherForeignCached.mFilesDir = new File(PH, "files");
        expectSec("foreign non-GMS cached mFilesDir getFilesDir", otherForeignCached::getFilesDir);

        // 5. Negative: Foreign GMS with real dataDir MUST fail closed!
        ContextHarness realGms = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, "/data/app/el2/100/base/com.google.android.gms",
                        "/data/app/el2/100/base/com.google.android.gms", "/data/app/el1/100/base/com.google.android.gms"), false);
        expectSec("foreign real GMS dataDir getFilesDir", realGms::getFilesDir);

        // 6. Negative: Foreign GMS with partial placeholder (DE null) MUST fail closed!
        ContextHarness partialGms = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, PH, PH, null), false);
        expectSec("partial placeholder GMS getFilesDir", partialGms::getFilesDir);

        // 7. Negative: Pre-populated non-placeholder mFilesDir on redacted GMS context MUST fail closed!
        ContextHarness tampered = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, PH, PH, PH), false);
        tampered.mFilesDir = new File("/data/app/el2/100/base/com.google.android.gms/files");
        expectSec("tampered mFilesDir on redacted GMS", tampered::getFilesDir);

        // 8. Positive: Own process (GMS calling its own getFilesDir) runs normal ensurePrivateDirExists!
        ContextHarness ownGms = new ContextHarness(
                makeAi("com.google.android.gms", Process.myUid, "/tmp/own_gms", "/tmp/own_gms", "/tmp/own_gms_de"), false);
        File ownF = ownGms.getFilesDir();
        if (!new File("/tmp/own_gms", "files").equals(ownF) || ownGms.mkdirCalls != 1) {{
            throw new AssertionError("Own GMS getFilesDir broken: " + ownF + " mkdir=" + ownGms.mkdirCalls);
        }}

        // 9. Dormancy: When gms_d2=false, placeholder bypass is inactive and ensurePrivateDirExists runs!
        ContextHarness.sD2 = false;
        ContextHarness dormantGms = new ContextHarness(
                makeAi("com.google.android.gms", 20010100, PH, PH, PH), false);
        File dormF = dormantGms.getFilesDir();
        if (!new File(PH, "files").equals(dormF) || dormantGms.mkdirCalls != 1) {{
            throw new AssertionError("Dormant getFilesDir should not take D2 placeholder fast-path! mkdir=" + dormantGms.mkdirCalls);
        }}

        System.out.println("PASS_R5R_FILESDIR_SUITE");
    }}
}}
'''
    with tempfile.TemporaryDirectory(prefix='r5r-filesdir-') as td:
        src = Path(td) / 'R5rFilesDirTest.java'
        src.write_text(driver)
        c = subprocess.run([javac, '--release', '17', str(src)], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f'javac failed:\n{c.stderr}\n---\n{driver}'
        r = subprocess.run([java, '-cp', td, 'R5rFilesDirTest'], capture_output=True, text=True)
        return (r.returncode == 0 and 'PASS_R5R_FILESDIR_SUITE' in r.stdout), (r.stdout + r.stderr)


def run_nav_indicator_cpp_suite(scene_cpp_text: str) -> tuple[bool, str]:
    cxx = shutil.which('g++') or shutil.which('c++')
    assert cxx, 'C++ compiler required'
    # Extract production OhSceneSessionClient::getSystemBarInsets body
    m = re.search(
        r'bool OhSceneSessionClient::getSystemBarInsets\(int32_t persistentId, int32_t out\[8\]\)\s*\{(.*?)\n\}',
        scene_cpp_text,
        re.S,
    )
    assert m, 'Could not extract getSystemBarInsets from oh_scene_session_client.cpp'
    body = m.group(1)
    harness = f'''#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <mutex>
#define LOGW(...) ((void)0)
#define LOGI(...) ((void)0)

namespace OHOS::Rosen {{
enum class AvoidAreaType : uint32_t {{ TYPE_SYSTEM = 0, TYPE_CUTOUT = 1, TYPE_SYSTEM_GESTURE = 2, TYPE_KEYBOARD = 3, TYPE_NAVIGATION_INDICATOR = 4 }};
struct Rect {{ int32_t posX_ = 0; int32_t posY_ = 0; uint32_t width_ = 0; uint32_t height_ = 0; }};
struct AvoidArea {{ Rect topRect_; Rect bottomRect_; }};
struct FakeSession {{
    AvoidArea sysArea;
    AvoidArea navIndArea;
    AvoidArea GetAvoidAreaByType(AvoidAreaType t) {{
        if (t == AvoidAreaType::TYPE_SYSTEM) return sysArea;
        if (t == AvoidAreaType::TYPE_NAVIGATION_INDICATOR) return navIndArea;
        return {{}};
    }}
}};
}}

struct Record {{
    OHOS::Rosen::FakeSession* session;
    int32_t x = 0;
    int32_t width = 1080;
    std::mutex m;
}};
using RecordPtr = Record*;

struct OhSceneSessionClient {{
    Record* cur = nullptr;
    std::atomic<bool> navBarPresent_{{false}};
    std::atomic<bool> navBarKnown_{{false}};
    RecordPtr find(int32_t) {{ return cur; }}
    bool getSystemBarInsets(int32_t persistentId, int32_t out[8]);
}};

bool OhSceneSessionClient::getSystemBarInsets(int32_t persistentId, int32_t out[8]) {{{body}
}}

int main() {{
    OhSceneSessionClient cli;
    OHOS::Rosen::FakeSession sess;
    Record rec{{&sess, 0, 1080}};
    cli.cur = &rec;

    // 1. Gesture-nav OHOS 7.0 (real OP6T/OP8T geometry): TYPE_SYSTEM has status bar only;
    //    TYPE_NAVIGATION_INDICATOR returns centered 378px pill [351,2262,378x78], which MUST
    //    expand horizontally to full window width [0,2262,1080,2340] so AOSP InsetsSource
    //    produces navigationBars().bottom == 78 instead of 0!
    sess.sysArea.topRect_ = {{0, 0, 1080, 109}};
    sess.sysArea.bottomRect_ = {{0, 0, 0, 0}};
    sess.navIndArea.bottomRect_ = {{351, 2262, 378, 78}};
    int32_t out[8] = {{}};
    bool ok = cli.getSystemBarInsets(1, out);
    assert(ok);
    assert(out[0] == 0 && out[1] == 0 && out[2] == 1080 && out[3] == 109);
    assert(out[4] == 0 && out[5] == 2262 && out[6] == 1080 && out[7] == 2340);
    assert(cli.navBarPresent_.load() == true);

    // 1b. Early connect before rec->width arrives: falls back to status bar span.
    rec.width = 0;
    ok = cli.getSystemBarInsets(1, out);
    assert(ok);
    assert(out[4] == 0 && out[5] == 2262 && out[6] == 1080 && out[7] == 2340);
    rec.width = 1080;

    // 2. 3-button nav: TYPE_SYSTEM has non-empty bottomRect_ (must take precedence over indicator).
    sess.sysArea.bottomRect_ = {{0, 2256, 1080, 144}};
    sess.navIndArea.bottomRect_ = {{351, 2322, 378, 78}};
    ok = cli.getSystemBarInsets(1, out);
    assert(ok);
    assert(out[4] == 0 && out[5] == 2256 && out[6] == 1080 && out[7] == 2400);

    // 3. Fullscreen / hidden: both empty -> navBarPresent_ == false, out[4..7] == 0.
    sess.sysArea.bottomRect_ = {{0, 0, 0, 0}};
    sess.navIndArea.bottomRect_ = {{0, 0, 0, 0}};
    ok = cli.getSystemBarInsets(1, out);
    assert(ok); // status bar still present
    assert(out[4] == 0 && out[5] == 0 && out[6] == 0 && out[7] == 0);
    assert(cli.navBarPresent_.load() == false);

    std::puts("PASS_R5R_NAV_INDICATOR_CPP");
    return 0;
}}
'''
    with tempfile.TemporaryDirectory(prefix='r5r-nav-') as td:
        src = Path(td) / 'test_nav.cpp'
        exe = Path(td) / 'test_nav'
        src.write_text(harness)
        c = subprocess.run([cxx, '-std=c++17', '-Wall', '-Werror', str(src), '-o', str(exe)], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f'cxx failed:\n{c.stderr}'
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        return (r.returncode == 0 and 'PASS_R5R_NAV_INDICATOR_CPP' in r.stdout), (r.stdout + r.stderr)


def run_rdb_healthy_pending_cpp_suite(rdb_patch_text: str) -> tuple[bool, str]:
    cxx = shutil.which('g++') or shutil.which('c++')
    assert cxx, 'C++ compiler required'
    # Extract the exact production healthy-pending promotion block from rdb_data_manager.cpp.patch
    lines = rdb_patch_text.splitlines()
    block: list[str] = []
    collecting = False
    for line in lines:
        if not collecting and '+    if (!healthy && !emptyPending && hasPending &&' in line:
            collecting = True
        if collecting:
            assert line.startswith('+'), f'Unexpected line in healthy-pending block: {line!r}'
            block.append(line[1:])
            if '+    const char *pendingPrefix =' in line:
                break
    assert block, 'Could not extract healthy-pending promotion block from rdb_data_manager.cpp.patch'
    prod_block = '\n'.join(block)
    harness = f'''#include <cassert>
#include <cstdio>
#include <string>

struct Entry {{
    int ino = 0;
    bool operator==(const Entry& o) const {{ return ino == o.ino; }}
}};
struct Binding {{
    bool complete = false;
    bool bound = false;
    bool healthyState = false;
    Entry entry{{}};
    std::string digest;
    bool IsBound() const {{ return bound; }}
    bool IsHealthy() const {{ return healthyState; }}
    bool Matches(const Entry& e) const {{ return entry == e; }}
}};
static bool IsRestoreDigest(const std::string& s) {{
    return s.size() == 64;
}}
static constexpr const char* HEALTHY_PENDING_PREFIX = "healthy-pending:";
static constexpr const char* RESTORE_PENDING_PREFIX = "restore-pending:";

static bool evalHealthy(bool initHealthy, bool emptyPending, bool hasPending, bool hasNativeMarker,
                        const Binding& binding, const Entry& primaryEntry, const std::string& proof,
                        const char** outPrefix) {{
    bool healthy = initHealthy;
{prod_block}
    *outPrefix = pendingPrefix;
    return healthy;
}}

int main() {{
    const std::string D1(64, 'a');
    const std::string D2(64, 'b');
    const Entry E1{{101}}, E2{{202}};
    Binding good{{true, true, true, E1, D1}};
    const char* pfx = nullptr;

    // 1. Positive: crash after publishing pending proof on already-bound healthy primary -> promotes to healthy!
    assert(evalHealthy(false, false, true, false, good, E1, D1, &pfx) == true);
    assert(std::string(pfx) == HEALTHY_PENDING_PREFIX);

    // 2. Negative: native restore marker present (real repair in progress) -> MUST stay unhealthy!
    assert(evalHealthy(false, false, true, true, good, E1, D1, &pfx) == false);
    assert(std::string(pfx) == RESTORE_PENDING_PREFIX);

    // 3. Negative: mismatched pending proof digest -> MUST stay unhealthy!
    assert(evalHealthy(false, false, true, false, good, E1, D2, &pfx) == false);

    // 4. Negative: primary inode changed (not matching bound primary) -> MUST stay unhealthy!
    assert(evalHealthy(false, false, true, false, good, E2, D1, &pfx) == false);

    // 5. Negative: emptyPending (ENOSPC fallback path) -> MUST NOT take non-empty promotion!
    assert(evalHealthy(false, true, true, false, good, E1, D1, &pfx) == false);

    // 6. Negative: incomplete or non-healthy or non-bound binding -> MUST stay unhealthy!
    Binding incomplete = good; incomplete.complete = false;
    assert(evalHealthy(false, false, true, false, incomplete, E1, D1, &pfx) == false);
    Binding restored = good; restored.healthyState = false;
    assert(evalHealthy(false, false, true, false, restored, E1, D1, &pfx) == false);
    Binding pendingState = good; pendingState.bound = false;
    assert(evalHealthy(false, false, true, false, pendingState, E1, D1, &pfx) == false);
    Binding badDigest = good; badDigest.digest = "short";
    assert(evalHealthy(false, false, true, false, badDigest, E1, "short", &pfx) == false);

    std::puts("PASS_R5R_RDB_HEALTHY_PENDING_CPP");
    return 0;
}}
'''
    with tempfile.TemporaryDirectory(prefix='r5r-rdb-') as td:
        src = Path(td) / 'test_rdb.cpp'
        exe = Path(td) / 'test_rdb'
        src.write_text(harness)
        c = subprocess.run([cxx, '-std=c++17', '-Wall', '-Werror', str(src), '-o', str(exe)], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f'cxx failed:\n{c.stderr}'
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        return (r.returncode == 0 and 'PASS_R5R_RDB_HEALTHY_PENDING_CPP' in r.stdout), (r.stdout + r.stderr)


def main() -> int:
    javac, java = find_jdk()
    apply_sh_text = (ROOT / APPLY_OHOS).read_text()
    ctx_patch_text = (ROOT / CONTEXT_PATCH).read_text()
    prefs_patch_text = (ROOT / CONTEXT_PREFS_PATCH).read_text()
    scene_cpp_text = (ROOT / SCENE_CLIENT_CPP).read_text()
    rdb_patch_text = (ROOT / RDB_PATCH).read_text()

    verify_bms_patch_registration(apply_sh_text)
    print('PASS r5r-bms-patch-registration-completeness', flush=True)

    ok, out = run_filesdir_suite(javac, java, ctx_patch_text, prefs_patch_text)
    assert ok, f'r5r ContextImpl.getFilesDir() production suite failed:\n{out}'
    print('PASS r5r-contextimpl-redacted-gms-filesdir-production', flush=True)

    nok, nout = run_nav_indicator_cpp_suite(scene_cpp_text)
    assert nok, f'r5r OhSceneSessionClient TYPE_NAVIGATION_INDICATOR suite failed:\n{nout}'
    print('PASS r5r-oh-nav-indicator-bottom-inset-cpp', flush=True)

    rok, rout = run_rdb_healthy_pending_cpp_suite(rdb_patch_text)
    assert rok, f'r5r rdb_data_manager healthy-pending WAL recovery suite failed:\n{rout}'
    print('PASS r5r-rdb-healthy-pending-wal-recovery-cpp', flush=True)

    if '--selftest-mutations' in sys.argv:
        # 1. Mutant: dropping gms-auth-read from apply_ohos_patches.sh MUST be caught!
        mutated_apply = apply_sh_text.replace('bundle_mgr_host_impl.gms-auth-read.cpp.patch', 'REMOVED')
        try:
            verify_bms_patch_registration(mutated_apply)
            raise AssertionError('MUTANT SURVIVED: R5R_M00_drop_gms_auth_read_from_apply_sh')
        except AssertionError as e:
            if 'MUTANT SURVIVED' in str(e):
                raise
            print('KILLED R5R_M00_drop_gms_auth_read_from_apply_sh', flush=True)

        # 2. Mutants on ContextImpl.getFilesDir() fail-closed guards
        for name, target, repl in FILESDIR_MUTANTS:
            assert target in prefs_patch_text, f'Anchor not found for mutant {name}'
            mutated = prefs_patch_text.replace(target, repl, 1)
            m_ok, _ = run_filesdir_suite(javac, java, ctx_patch_text, mutated)
            assert not m_ok, f'MUTANT SURVIVED: {name}'
            print(f'KILLED {name}', flush=True)

        # 3. Mutant: dropping TYPE_NAVIGATION_INDICATOR fallback in oh_scene_session_client.cpp MUST be caught!
        nav_anchor = '    if (n.width_ == 0 || n.height_ == 0) {'
        assert nav_anchor in scene_cpp_text
        m_nav_ok, _ = run_nav_indicator_cpp_suite(scene_cpp_text.replace(nav_anchor, '    if (false) {', 1))
        assert not m_nav_ok, 'MUTANT SURVIVED: R5R_M06_drop_nav_indicator_fallback'
        print('KILLED R5R_M06_drop_nav_indicator_fallback', flush=True)

        # 4. Mutant: dropping horizontal full-width expansion of centered pill MUST be caught!
        exp_anchor = 'if (spanW > static_cast<int32_t>(n.width_)) {'
        assert exp_anchor in scene_cpp_text
        m_exp_ok, _ = run_nav_indicator_cpp_suite(scene_cpp_text.replace(exp_anchor, 'if (false) {', 1))
        assert not m_exp_ok, 'MUTANT SURVIVED: R5R_M07_drop_nav_indicator_width_expand'
        print('KILLED R5R_M07_drop_nav_indicator_width_expand', flush=True)

        # 5. Mutants on rdb_data_manager.cpp.patch healthy-pending WAL recovery fail-closed guards
        for rname, rtarget, rrepl in (
            ('R5R_M08_drop_proof_check_rdb', 'proof == binding.digest)', 'true)'),
            ('R5R_M09_drop_native_marker_guard_rdb', '&& !hasNativeMarker &&', '&& true &&'),
            ('R5R_M10_drop_binding_match_guard_rdb', 'binding.Matches(primaryEntry) &&', 'true &&'),
        ):
            assert rtarget in rdb_patch_text, f'Anchor not found for mutant {rname}'
            m_rdb_ok, _ = run_rdb_healthy_pending_cpp_suite(rdb_patch_text.replace(rtarget, rrepl, 1))
            assert not m_rdb_ok, f'MUTANT SURVIVED: {rname}'
            print(f'KILLED {rname}', flush=True)

        print(f'PASS r5r-mutations ({len(FILESDIR_MUTANTS) + 6}/{len(FILESDIR_MUTANTS) + 6} killed)', flush=True)

    return 0


if __name__ == '__main__':
    sys.exit(main())
