# host-suite: legacy-name
"""Formal CI runs must use --require-aosp and supply an AOSP 17 tree via --aosp PATH or AOSP_ROOT.
An unset or empty AOSP_ROOT supplies no tree. Any invocation without a tree reports SKIP (rc 77, hostreq.py)
unless --require-aosp is set (rc 3). Only completed tests count as PASS. An invalid tree,
including an explicit --aosp "", is a usage error (rc 2). The run compiles Linux init code (sys/signalfd.h): on a
host that is not Linux a valid tree reports SKIP (rc 77), or rc 3 with --require-aosp (T63).
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "src/framework/zygote-x/native"
ZYGOTE = "frameworks/base/core/jni/com_android_internal_os_Zygote.cpp"
BP = "frameworks/base/core/jni/Android.bp"
APP_PROCESS = "frameworks/base/cmds/app_process"
ZX_PATCHES = (
    APP_PROCESS + "/app_main.cpp.patch",
    APP_PROCESS + "/Android.bp.patch",
    BP + ".patch",
    BP + ".seccomp.patch",
)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def check_patches(aosp, work):
    # Run both production staging functions in an isolated miniature AOSP tree.
    # Only the four upstream files owned by zygote-x are patch targets here.
    tree = work / "aosp"
    tree.mkdir()
    run("git", "init", "-q", tree)
    base = aosp / "frameworks/base"
    for name in (ZYGOTE, BP, "frameworks/base/cmds/app_process/app_main.cpp",
                 "frameworks/base/cmds/app_process/Android.bp"):
        target = tree / name
        target.parent.mkdir(exist_ok=True, parents=True)
        rel = Path(name).relative_to("frameworks/base")
        if (base / ".git").exists():
            with target.open("wb") as out:
                run("git", "-C", base, "show", f"HEAD:{rel}", stdout=out)
        else:
            upstream = aosp / name
            backup = Path(str(upstream) + ".bak")
            shutil.copyfile(backup if backup.is_file() else upstream, target)
    for patch in (*ZX_PATCHES, ZYGOTE + ".patch"):
        run("git", "apply", "--check", ROOT / "src/aosp_patches" / patch, cwd=tree)

    single = ROOT / "build/inner/apply_aosp_native_patches.sh"
    copies = single.read_text().split("local A2C_COPIES=(", 1)[1].split("\n    )", 1)[0]
    for dest in re.findall(r'^\s*"[^"|]+\|([^"]+)"', copies, re.M):
        (tree / dest).parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, AOSP_ROOT=str(tree), ADAPTER_ROOT=str(ROOT), DRY_RUN="0")
    staging = '''
set -eu
log_info() { :; }
log_ok() { echo "$*"; }
log_warn() { echo "$*" >&2; }
log_error() { echo "$*" >&2; }
run() { eval "$1"; }
source "$ADAPTER_ROOT/build/inner/apply_aosp_native_patches.sh"
source "$ADAPTER_ROOT/build/inner/apply_zygote_x_patches.sh"
apply_aosp_singlefile_patches
apply_zygote_x_patches
'''
    marker = tree / ".adapter_applied/zygote_x"
    jni = tree / "frameworks/base/core/jni"

    def stage(expected):
        result = subprocess.run(["bash", "-c", staging], cwd=tree, env=env, capture_output=True, text=True)
        if result.returncode or not any(line.endswith(expected) for line in result.stdout.splitlines()):
            raise RuntimeError(f"Expected {expected} in staging result:\n{result.stdout}\n{result.stderr}")
        for patch in (*ZX_PATCHES, ZYGOTE + ".patch"):
            run("git", "apply", "-R", "--check", ROOT / "src/aosp_patches" / patch, cwd=tree)
        for name in ("oh_os_Zygote.h", "oh_zygote_seccomp.cpp"):
            assert (jni / name).read_bytes() == (NATIVE / name).read_bytes()

    stage(" / 4 applied / 0 skipped / 0 failed")
    stage("+ reverse checks) — skip")  # All four patches still present.
    marker.unlink()  # Exercise per-patch skips without the marker shortcut.
    stage(" / 0 applied / 4 skipped / 0 failed")
    # A matching marker and three applied patches must not mask a missing fourth.
    run("git", "apply", "-R", ROOT / "src/aosp_patches" / ZX_PATCHES[-1], cwd=tree)
    stage(" / 1 applied / 3 skipped / 0 failed")
    # Drift in a context shared by both directions of the seccomp patch.
    target = tree / BP
    intact = target.read_bytes()
    context = b'        "system/media/private/camera/include",'
    assert intact.count(context) == 1
    drifted = intact.replace(context, b'        "test-only-drift",')
    target.write_bytes(drifted)
    failed = subprocess.run(["bash", "-c", staging], cwd=tree, env=env, capture_output=True, text=True)
    if (failed.returncode == 0 or "zygote-x FAIL: Android.bp.seccomp.patch" not in failed.stderr
            or target.read_bytes() != drifted):
        raise RuntimeError(f"Expected untouched source and rejected patch: {failed}")
    target.write_bytes(intact)
    check_dispatch(tree / ZYGOTE, work)
    print("PASS all four ZX patches applied on clean tree, reverse checks, skips, repair, drift rejection and UID dispatch")
    return tree / "frameworks/base/core/jni"


def check_dispatch(patched, work):
    # Exercise the exact function after the production patch script applies it.
    text = patched.read_text()
    start = text.index("static void SetUpSeccompFilter(")
    fn = text[start:text.index("\n}", start) + 2]
    source = work / "dispatch.cpp"
    source.write_text('''
#include <sys/types.h>
#include <cstdlib>
#include "oh_os_Zygote.h"
using android::zygote_oh::OhSeccompMode;
static OhSeccompMode gOhSeccompMode;
constexpr uid_t AID_APP_START = 10000;
static int calls;
namespace android::zygote_oh { void OhSetAppSeccompFilterLog() { calls += 1; } }
static void set_app_seccomp_filter() { calls += 2; }
static void set_app_zygote_seccomp_filter() { calls += 4; }
static void set_system_seccomp_filter() { calls += 8; }
''' + fn + '''
int main() {
    for (auto mode : {OhSeccompMode::Off, OhSeccompMode::Log, OhSeccompMode::Enforce}) {
        gOhSeccompMode = mode;
        for (uid_t uid : {9999u, 10000u, 20000001u}) {
            for (bool child : {false, true}) {
                calls = 0;
                SetUpSeccompFilter(uid, child);
                int expected = 0;
                if (mode == OhSeccompMode::Log && uid >= 10000 && !child) expected = 1;
                if (mode == OhSeccompMode::Enforce) expected = uid < 10000 ? 8 : child ? 4 : 2;
                if (calls != expected) return 1;
            }
        }
    }
}
''')
    exe = work / "dispatch"
    run(os.environ.get("CXX", "c++"), "-std=c++17", "-I", NATIVE, "-I", work / "jdk",
        "-I", work / "jdk/linux", source, "-o", exe)
    run(exe)


def generate_tables(libc, work):
    mappings = []
    for arch in ("arm64", "arm"):
        path = work / ("libseccomp_gen_syscall_nrs_" + arch)
        with path.open("wb") as out:
            run(os.environ.get("CXX", "c++"), "-E", "-dD", "-nostdinc",
                "-I", libc / ("kernel/uapi/asm-" + arch), "-I", libc / "kernel/uapi",
                libc / "seccomp/gen_syscall_nrs.cpp", stdout=out)
        mappings.append(path)
    lists = ("SYSCALLS", "SECCOMP_ALLOWLIST_COMMON", "SECCOMP_ALLOWLIST_APP",
             "SECCOMP_BLOCKLIST_COMMON", "SECCOMP_BLOCKLIST_APP", "SECCOMP_PRIORITY")
    run(sys.executable, "-B", libc / "tools/genseccomp.py", "--out-dir", work, "--name-modifier",
        "app", *(libc / (name + ".TXT") for name in lists), *mappings)
    return [work / (arch + "_app_policy.cpp") for arch in ("arm64", "arm")]


def compile_param_writer(work):
    init = ROOT / "src/framework/oh-kit/begetutil/pristine/base/startup/init"
    include = init / "interfaces/innerkits/include"
    param = init / "services/param"
    objects = []
    for source in (param / "base/param_trie.c", Path(__file__).with_name("host_seccomp_parity_fixture.c")):
        obj = work / (source.stem + ".o")
        run(os.environ.get("CC", "cc"), "-std=gnu11", "-D_GNU_SOURCE", "-DPARAM_BASE",
            "-DPARAM_SUPPORT_STDATOMIC", "-ffunction-sections", "-I", include, "-I", include / "param",
            "-I", param / "include", "-I", param / "base", "-c", source, "-o", obj)
        objects.append(obj)
    return objects


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aosp", metavar="PATH", default=os.environ.get("AOSP_ROOT") or None,
                        help="AOSP 17 source tree (defaults to AOSP_ROOT)")
    parser.add_argument("--require-aosp", action="store_true", help="fail if no tree was supplied")
    args = parser.parse_args()
    if args.aosp is None:
        message = "host_seccomp_parity needs an AOSP 17 tree (--aosp PATH or AOSP_ROOT)"
        if args.require_aosp:
            parser.exit(3, message + "\n")
        hostreq.skip("host_seccomp_parity.py", f"{message}; the real run is on the build host")
    if not args.aosp:
        parser.error("AOSP tree path is empty")
    aosp = Path(args.aosp).resolve()
    if not aosp.is_dir():
        parser.error(f"AOSP tree is not a directory: {aosp}")
    for required in ("bionic/libc/tools/genseccomp.py", "bionic/libc/seccomp/gen_syscall_nrs.cpp"):
        if not (aosp / required).is_file():
            parser.error(f"invalid AOSP 17 tree: missing {aosp / required}")
    jdk_include = aosp / "prebuilts/jdk/jdk21/linux-x86/include"
    libbase_include = aosp / "system/libbase/include"
    for directory in (jdk_include, jdk_include / "linux", libbase_include):
        if not directory.is_dir():
            parser.error(f"invalid AOSP 17 tree: missing directory {directory}")
    if hostreq.host_os() != "Linux":
        if args.require_aosp:
            parser.exit(3, f"host_seccomp_parity compiles Linux init code (sys/signalfd.h); this host is {hostreq.host_os()}\n")
        hostreq.require_linux("host_seccomp_parity.py", "compiles Linux init code: sys/signalfd.h")
    libc = aosp / "bionic/libc"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "jdk").symlink_to(jdk_include)
        jni = check_patches(aosp, work)
        tables = generate_tables(libc, work)
        param_writer = compile_param_writer(work)
        # Only the Android log sink used by the post-fork installer is substituted.
        # Pre-fork diagnostics are captured at the actual write to kmsg or stderr.
        (work / "log").mkdir()
        (work / "log/log.h").write_text('#include <cstdio>\n#define ALOGE(...) std::fprintf(stderr, __VA_ARGS__)\n')
        shutil.copy(jni / "oh_zygote_seccomp.cpp", work)
        header = (jni / "oh_os_Zygote.h").read_text()
        default = "kOhDefaultSeccompMode = OhSeccompMode::Off;"
        if header.count(default) != 1:
            raise RuntimeError("Could not identify the production default")
        for mode in ("Off", "Log", "Enforce"):
            (work / "oh_os_Zygote.h").write_text(header.replace(default, default.replace("::Off", "::" + mode)))
            binary = work / "host-test"
            run(os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                "-I", work, "-isystem", work / "jdk", "-isystem", work / "jdk/linux",
                "-isystem", libbase_include, "-isystem", jni / "oh_include",
                "-I", libc / "seccomp", "-idirafter", libc, work / "oh_zygote_seccomp.cpp",
                Path(__file__).with_suffix(".cpp"), *tables, *param_writer, "-Wl,--gc-sections",
                "-Wl,--wrap=open,--wrap=pread,--wrap=prctl",
                "-o", binary)
            result = subprocess.run([binary], capture_output=True, text=True)
            if mode == "Off":
                if result.returncode or "PR_SET_SECCOMP failed" not in result.stderr:
                    raise RuntimeError("Baseline failed: " + result.stderr)
                print("PASS production parameter read, reasons, cleanup, generated BPF and install failure")
            elif result.returncode == 1 and result.stderr.strip() == "FAIL unset":
                print("PASS rejected default-" + mode.lower() + " mutant")
            else:
                raise RuntimeError(f"Unexpected {mode} mutation result: {result}")


if __name__ == "__main__":
    main()
