#!/usr/bin/env python3
"""Host C11 ASan/UBSan test for RC-74: Adreno 650 Freedreno Mesa notile quirk.

Compiles the real production header src/framework/gpu-mali/egl-glue/glue_adreno_quirk.h
with -std=c11 -Wall -Wextra -Werror (plus -fsanitize=address,undefined when the host
toolchain links it) and verifies:
  1. Adreno 650 (gpu_id == 650) with unset FD_MESA_DEBUG -> sets FD_MESA_DEBUG=notile
     (overwrite=0), queries /dev/dri/renderD128 with O_RDWR|O_CLOEXEC and
     DRM_IOCTL_MSM_GET_PARAM (pipe=0x10, param=0x01), closes fd, logs 1 warning, returns 1.
  2. Adreno 630 (gpu_id == 630) -> leaves FD_MESA_DEBUG unset, closes fd, logs 0, returns 0.
  3. ioctl returns -1 (ENOTTY, Mali/non-MSM) -> leaves FD_MESA_DEBUG unset (even if stale
     value 650 is present), closes fd, logs 0, returns 0.
  4. open returns -1 (ENOENT) -> no ioctl/close/setenv/warn, returns 0.
  5. FD_MESA_DEBUG already set ("gmem" or "") -> preserves value, never opens DRM fd, returns 0.
  6. setenv failure, NULL ops, NULL warn_fn, and POSIX wrapper link/compile checks.
  7. Static wiring in glue_init.c: includes glue_adreno_quirk.h, invokes
     glue_apply_adreno650_mesa_quirk() inside glue_bootstrap() strictly before step 5
     g_h_blob = glue_ns_dlopen(GLUE_BLOB_PATH), and logs via glue_mark(GLUE_LV_WARN, ...).

--selftest-mutations applies surgical mutations to copies of glue_adreno_quirk.h and
glue_init.c; every mutant must fail a check.

Run: python3 tool/tests/host_rc74_adreno650_quirk_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:
    mutanchors = None

NAME = "host_rc74_adreno650_quirk_test"
ROOT = Path(__file__).resolve().parents[2]
QUIRK_H = "src/framework/gpu-mali/egl-glue/glue_adreno_quirk.h"
GLUE_INIT = "src/framework/gpu-mali/egl-glue/glue_init.c"

DRIVER = r'''
#define _GNU_SOURCE 1
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glue_adreno_quirk.h"

static int g_checks = 0;
static int g_fails = 0;

#define CHECK(cond, ...) do {                                            \
    g_checks++;                                                          \
    if (!(cond)) {                                                       \
        g_fails++;                                                       \
        printf("FAIL line %d: ", __LINE__);                              \
        printf(__VA_ARGS__);                                             \
        printf("\n");                                                    \
    }                                                                    \
} while (0)

struct fake_state {
    int open_rc;
    int open_errno;
    int ioctl_rc;
    int ioctl_errno;
    uint64_t ioctl_out_value;
    int ioctl_write_value_on_err;
    int fail_setenv;

    int open_calls;
    char last_open_path[128];
    int last_open_flags;

    int ioctl_calls;
    int last_ioctl_fd;
    unsigned long last_ioctl_req;
    uint32_t last_ioctl_pipe;
    uint32_t last_ioctl_param;
    uint64_t last_ioctl_in_value;

    int close_calls;
    int last_close_fd;

    int setenv_calls;
    int last_setenv_overwrite;

    int warn_calls;
    char last_warn[256];
};

static struct fake_state g_st;

static void reset_state(void)
{
    memset(&g_st, 0, sizeof(g_st));
    g_st.open_rc = 42;
    g_st.last_ioctl_fd = -1;
    g_st.last_close_fd = -1;
    g_st.last_setenv_overwrite = -1;
}

static char *fake_getenv(const char *name)
{
    return getenv(name);
}

static int fake_setenv(const char *name, const char *value, int overwrite)
{
    g_st.setenv_calls++;
    g_st.last_setenv_overwrite = overwrite;
    if (g_st.fail_setenv) {
        errno = ENOMEM;
        return -1;
    }
    return setenv(name, value, overwrite);
}

static int fake_open(const char *path, int flags)
{
    g_st.open_calls++;
    if (path != NULL) {
        snprintf(g_st.last_open_path, sizeof(g_st.last_open_path), "%s", path);
    }
    g_st.last_open_flags = flags;
    if (g_st.open_rc < 0) {
        errno = g_st.open_errno;
    }
    return g_st.open_rc;
}

static int fake_ioctl(int fd, unsigned long req, void *arg)
{
    struct glue_drm_msm_param *p = (struct glue_drm_msm_param *)arg;
    g_st.ioctl_calls++;
    g_st.last_ioctl_fd = fd;
    g_st.last_ioctl_req = req;
    if (p != NULL) {
        g_st.last_ioctl_pipe = p->pipe;
        g_st.last_ioctl_param = p->param;
        g_st.last_ioctl_in_value = p->value;
        if (g_st.ioctl_rc == 0 || g_st.ioctl_write_value_on_err) {
            p->value = g_st.ioctl_out_value;
        }
    }
    if (g_st.ioctl_rc != 0) {
        errno = g_st.ioctl_errno;
    }
    return g_st.ioctl_rc;
}

static int fake_close(int fd)
{
    g_st.close_calls++;
    g_st.last_close_fd = fd;
    return 0;
}

static void fake_warn(const char *msg)
{
    g_st.warn_calls++;
    if (msg != NULL) {
        snprintf(g_st.last_warn, sizeof(g_st.last_warn), "%s", msg);
    }
}

static struct glue_adreno_quirk_ops make_ops(glue_adreno_warn_fn warn_fn)
{
    struct glue_adreno_quirk_ops ops = {
        .getenv_fn = fake_getenv,
        .setenv_fn = fake_setenv,
        .open_fn = fake_open,
        .ioctl_fn = fake_ioctl,
        .close_fn = fake_close,
        .warn_fn = warn_fn,
    };
    return ops;
}

int main(void)
{
    struct glue_adreno_quirk_ops ops;
    const char *env;
    int rc;

    /* ABI layout and ioctl code checks */
    CHECK(sizeof(struct glue_drm_msm_param) == 16, "struct size is 16 bytes");
    CHECK(offsetof(struct glue_drm_msm_param, pipe) == 0, "pipe offset == 0");
    CHECK(offsetof(struct glue_drm_msm_param, param) == 4, "param offset == 4");
    CHECK(offsetof(struct glue_drm_msm_param, value) == 8, "value offset == 8");
    CHECK((unsigned long)GLUE_DRM_IOCTL_MSM_GET_PARAM == 0xC0106440UL,
          "DRM_IOCTL_MSM_GET_PARAM == 0xC0106440 (got 0x%lx)",
          (unsigned long)GLUE_DRM_IOCTL_MSM_GET_PARAM);

    /* Case 1: Adreno 650 + unset FD_MESA_DEBUG -> sets FD_MESA_DEBUG=notile */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_out_value = 650u;
    ops = make_ops(fake_warn);
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    env = getenv("FD_MESA_DEBUG");
    CHECK(rc == 1, "case1: Adreno 650 returns 1 (got %d)", rc);
    CHECK(env != NULL && strcmp(env, "notile") == 0,
          "case1: FD_MESA_DEBUG == notile (got %s)", env ? env : "(null)");
    CHECK(g_st.open_calls == 1, "case1: open called once (%d)", g_st.open_calls);
    CHECK(strcmp(g_st.last_open_path, "/dev/dri/renderD128") == 0,
          "case1: opened /dev/dri/renderD128 (got %s)", g_st.last_open_path);
    CHECK(g_st.last_open_flags == (O_RDWR | O_CLOEXEC),
          "case1: open flags O_RDWR|O_CLOEXEC (got 0x%x)", g_st.last_open_flags);
    CHECK(g_st.ioctl_calls == 1 && g_st.last_ioctl_fd == 42,
          "case1: ioctl called once on fd 42");
    CHECK(g_st.last_ioctl_req == 0xC0106440UL,
          "case1: ioctl req == 0xC0106440 (got 0x%lx)", g_st.last_ioctl_req);
    CHECK(g_st.last_ioctl_pipe == 0x10u && g_st.last_ioctl_param == 0x01u &&
          g_st.last_ioctl_in_value == 0u,
          "case1: pipe=0x10 param=0x01 in_value=0");
    CHECK(g_st.close_calls == 1 && g_st.last_close_fd == 42,
          "case1: fd closed once (%d, fd=%d)", g_st.close_calls, g_st.last_close_fd);
    CHECK(g_st.setenv_calls == 1 && g_st.last_setenv_overwrite == 0,
          "case1: setenv called once with overwrite=0");
    CHECK(g_st.warn_calls == 1 && strstr(g_st.last_warn, "notile") != NULL &&
          strstr(g_st.last_warn, "650") != NULL,
          "case1: warn logged once with 650/notile (%d: %s)", g_st.warn_calls, g_st.last_warn);

    /* Case 2: Adreno 630 -> no-op, leaves FD_MESA_DEBUG unset, closes fd */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_out_value = 630u;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    CHECK(rc == 0, "case2: Adreno 630 returns 0 (got %d)", rc);
    CHECK(getenv("FD_MESA_DEBUG") == NULL, "case2: FD_MESA_DEBUG remains unset");
    CHECK(g_st.open_calls == 1 && g_st.ioctl_calls == 1 &&
          g_st.close_calls == 1 && g_st.last_close_fd == 42,
          "case2: open/ioctl/close each called once");
    CHECK(g_st.setenv_calls == 0 && g_st.warn_calls == 0,
          "case2: no setenv or warn");

    /* Case 3a: ioctl returns -1 (ENOTTY, Mali/non-MSM) -> no-op, closes fd */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_rc = -1;
    g_st.ioctl_errno = ENOTTY;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    CHECK(rc == 0, "case3a: ENOTTY returns 0");
    CHECK(getenv("FD_MESA_DEBUG") == NULL, "case3a: FD_MESA_DEBUG remains unset");
    CHECK(g_st.open_calls == 1 && g_st.ioctl_calls == 1 &&
          g_st.close_calls == 1 && g_st.last_close_fd == 42,
          "case3a: fd closed on ioctl error");
    CHECK(g_st.setenv_calls == 0 && g_st.warn_calls == 0,
          "case3a: no setenv or warn");

    /* Case 3b: ioctl returns -1 even if value field happened to hold 650 */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_rc = -1;
    g_st.ioctl_errno = ENOTTY;
    g_st.ioctl_out_value = 650u;
    g_st.ioctl_write_value_on_err = 1;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    CHECK(rc == 0, "case3b: failed ioctl with value=650 still returns 0");
    CHECK(getenv("FD_MESA_DEBUG") == NULL, "case3b: FD_MESA_DEBUG remains unset");
    CHECK(g_st.close_calls == 1 && g_st.setenv_calls == 0 && g_st.warn_calls == 0,
          "case3b: closed fd without applying quirk");

    /* Case 4: open returns -1 -> no-op, no ioctl or close */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.open_rc = -1;
    g_st.open_errno = ENOENT;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    CHECK(rc == 0, "case4: open failure returns 0");
    CHECK(getenv("FD_MESA_DEBUG") == NULL, "case4: FD_MESA_DEBUG remains unset");
    CHECK(g_st.open_calls == 1 && g_st.ioctl_calls == 0 && g_st.close_calls == 0,
          "case4: no ioctl or close when open fails");
    CHECK(g_st.setenv_calls == 0 && g_st.warn_calls == 0,
          "case4: no setenv or warn");

    /* Case 5a: FD_MESA_DEBUG already set ("gmem") -> preserves value, never opens fd */
    setenv("FD_MESA_DEBUG", "gmem", 1);
    reset_state();
    g_st.ioctl_out_value = 650u;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    env = getenv("FD_MESA_DEBUG");
    CHECK(rc == 0, "case5a: preset env returns 0");
    CHECK(env != NULL && strcmp(env, "gmem") == 0,
          "case5a: preset FD_MESA_DEBUG=gmem preserved");
    CHECK(g_st.open_calls == 0 && g_st.ioctl_calls == 0 && g_st.close_calls == 0,
          "case5a: DRM render node not opened when env already set");
    CHECK(g_st.setenv_calls == 0 && g_st.warn_calls == 0,
          "case5a: no setenv or warn");

    /* Case 5b: FD_MESA_DEBUG explicitly empty ("") -> respected as caller override */
    setenv("FD_MESA_DEBUG", "", 1);
    reset_state();
    g_st.ioctl_out_value = 650u;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    env = getenv("FD_MESA_DEBUG");
    CHECK(rc == 0 && env != NULL && strcmp(env, "") == 0,
          "case5b: empty FD_MESA_DEBUG preserved");
    CHECK(g_st.open_calls == 0 && g_st.setenv_calls == 0,
          "case5b: no open or setenv on empty override");

    /* Case 6: setenv failure returns 0 and suppresses warning */
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_out_value = 650u;
    g_st.fail_setenv = 1;
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    CHECK(rc == 0 && g_st.close_calls == 1 && g_st.warn_calls == 0,
          "case6: setenv failure returns 0, closes fd, no false warning");

    /* Case 7: NULL ops and NULL warn_fn */
    CHECK(glue_apply_adreno650_mesa_quirk_with_ops(NULL) == 0, "case7a: NULL ops returns 0");
    unsetenv("FD_MESA_DEBUG");
    reset_state();
    g_st.ioctl_out_value = 650u;
    ops = make_ops(NULL);
    rc = glue_apply_adreno650_mesa_quirk_with_ops(&ops);
    env = getenv("FD_MESA_DEBUG");
    CHECK(rc == 1 && env != NULL && strcmp(env, "notile") == 0 && g_st.close_calls == 1,
          "case7b: NULL warn_fn still applies quirk cleanly");

    /* Case 8: POSIX default wrapper compiles/links and respects existing env without touching host DRM */
    setenv("FD_MESA_DEBUG", "keep", 1);
    rc = glue_apply_adreno650_mesa_quirk(fake_warn);
    env = getenv("FD_MESA_DEBUG");
    CHECK(rc == 0 && env != NULL && strcmp(env, "keep") == 0,
          "case8: POSIX entry point respects FD_MESA_DEBUG override");

    printf("checks=%d fails=%d\n", g_checks, g_fails);
    return g_fails ? 1 : 0;
}
'''

MUTATIONS = (
    (
        "skip-env-guard",
        QUIRK_H,
        '    if (ops->getenv_fn("FD_MESA_DEBUG") != NULL) {\n        return 0;\n    }',
        '    if (0 && ops->getenv_fn("FD_MESA_DEBUG") != NULL) {\n        return 0;\n    }',
    ),
    (
        "wrong-gpu-id-630",
        QUIRK_H,
        "#define GLUE_DRM_ADRENO_650_GPU_ID   650u",
        "#define GLUE_DRM_ADRENO_650_GPU_ID   630u",
    ),
    (
        "ignore-ioctl-rc",
        QUIRK_H,
        "    if (rc == 0 && qp.value == GLUE_DRM_ADRENO_650_GPU_ID) {",
        "    if ((void)rc, qp.value == GLUE_DRM_ADRENO_650_GPU_ID) {",
    ),
    (
        "leak-drm-fd",
        QUIRK_H,
        "    (void)ops->close_fn(fd);",
        "    (void)fd;",
    ),
    (
        "wrong-debug-value",
        QUIRK_H,
        '        if (ops->setenv_fn("FD_MESA_DEBUG", "notile", 0) == 0) {',
        '        if (ops->setenv_fn("FD_MESA_DEBUG", "gmem", 0) == 0) {',
    ),
    (
        "overwrite-env-flag",
        QUIRK_H,
        '        if (ops->setenv_fn("FD_MESA_DEBUG", "notile", 0) == 0) {',
        '        if (ops->setenv_fn("FD_MESA_DEBUG", "notile", 1) == 0) {',
    ),
    (
        "wrong-msm-param",
        QUIRK_H,
        "#define GLUE_DRM_MSM_PARAM_GPU_ID    0x01u",
        "#define GLUE_DRM_MSM_PARAM_GPU_ID    0x02u",
    ),
    (
        "drop-bootstrap-call",
        GLUE_INIT,
        "    (void)glue_apply_adreno650_mesa_quirk(glue_adreno_warn);\n",
        "",
    ),
    (
        "call-after-blob-dlopen",
        GLUE_INIT,
        "    (void)glue_apply_adreno650_mesa_quirk(glue_adreno_warn);\n\n"
        "    // ---- step 5: the blob ---------------------------------------------------\n"
        '    glue_step_begin(5, "dlopen " GLUE_BLOB_PATH " (40 MB Mali blob)");\n'
        "    g_h_blob = glue_ns_dlopen(GLUE_BLOB_PATH);",
        "    // ---- step 5: the blob ---------------------------------------------------\n"
        '    glue_step_begin(5, "dlopen " GLUE_BLOB_PATH " (40 MB Mali blob)");\n'
        "    g_h_blob = glue_ns_dlopen(GLUE_BLOB_PATH);\n"
        "    (void)glue_apply_adreno650_mesa_quirk(glue_adreno_warn);",
    ),
)


def pick_compiler():
    """Pick a C compiler, preferring one that compiles, links, and runs ASan+UBSan."""
    san_flags = [
        "-fsanitize=address,undefined",
        "-fno-sanitize-recover=all",
        "-fno-omit-frame-pointer",
    ]
    found = []
    for name in ("gcc", "clang", "cc"):
        path = shutil.which(name)
        if path and path not in found:
            found.append(path)
    if not found:
        return None, []
    with tempfile.TemporaryDirectory() as td:
        probe_c = Path(td) / "probe.c"
        probe_c.write_text("int main(void) { return 0; }\n")
        for cc in found:
            exe = Path(td) / "probe_san"
            r = subprocess.run(
                [cc, "-std=c11", "-Wall", "-Wextra", "-Werror"] + san_flags + [str(probe_c), "-o", str(exe)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if r.returncode == 0:
                r2 = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
                if r2.returncode == 0:
                    return cc, san_flags
    return found[0], []


def check_glue_init_wiring(init_text):
    fails = []
    if '#include "glue_adreno_quirk.h"' not in init_text:
        fails.append('glue_init.c missing #include "glue_adreno_quirk.h"')
    m_boot = re.search(r"static\s+int\s+glue_bootstrap\s*\(\s*void\s*\)\s*\{", init_text)
    if not m_boot:
        fails.append("glue_init.c missing glue_bootstrap(void)")
        return fails
    boot_tail = init_text[m_boot.end():]
    m_call = re.search(r"glue_apply_adreno650_mesa_quirk\s*\(\s*glue_adreno_warn\s*\)", boot_tail)
    m_blob = re.search(r"g_h_blob\s*=\s*glue_ns_dlopen\s*\(\s*GLUE_BLOB_PATH\s*\)", boot_tail)
    if not m_call:
        fails.append("glue_bootstrap() does not call glue_apply_adreno650_mesa_quirk(glue_adreno_warn)")
    if not m_blob:
        fails.append("glue_bootstrap() missing step 5 g_h_blob = glue_ns_dlopen(GLUE_BLOB_PATH)")
    if m_call and m_blob and m_call.start() > m_blob.start():
        fails.append("glue_apply_adreno650_mesa_quirk() must run BEFORE step 5 blob dlopen")
    m_warn = re.search(
        r"static\s+void\s+glue_adreno_warn\s*\(\s*const\s+char\s*\*\s*\w+\s*\)\s*\{([^}]*)\}",
        init_text,
    )
    if not m_warn or "glue_mark(GLUE_LV_WARN" not in m_warn.group(1):
        fails.append("glue_adreno_warn() must log via glue_mark(GLUE_LV_WARN, ...)")
    if "__android_log_" in init_text or "async_safe_" in init_text:
        fails.append("glue_init.c must not reference dead AOSP logging transports")
    return fails


def run_once(cc, san_flags, quirk_text, init_text):
    fails = check_glue_init_wiring(init_text)
    if fails:
        return 1, "\n".join("FAIL wiring: " + f for f in fails)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "glue_adreno_quirk.h").write_text(quirk_text)
        (td / "driver.c").write_text(DRIVER)
        exe = td / "quirk_test"
        cmd = [
            cc,
            "-std=c11",
            "-g",
            "-O1",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(td),
        ] + san_flags + [str(td / "driver.c"), "-o", str(exe)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return None, "compile failed:\n" + (r.stderr or r.stdout)[-2000:]
        env = dict(os.environ)
        env.pop("FD_MESA_DEBUG", None)
        if san_flags:
            env["ASAN_OPTIONS"] = "detect_leaks=1:halt_on_error=1"
            env["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1"
        r2 = subprocess.run([str(exe)], capture_output=True, text=True, env=env, timeout=60)
        return r2.returncode, r2.stdout + r2.stderr


def main():
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors.only():
        texts = {
            QUIRK_H: (ROOT / QUIRK_H).read_text(),
            GLUE_INIT: (ROOT / GLUE_INIT).read_text(),
        }
        for name, rel, old, _ in MUTATIONS:
            mutanchors.check(name, texts[rel], old)
        mutanchors.done(len(MUTATIONS))

    cc, san_flags = pick_compiler()
    if not cc:
        hostreq.skip(NAME, "no C compiler")

    print("compiler=%s sanitizers=%s" % (cc, " ".join(san_flags) if san_flags else "none"))
    quirk_text = (ROOT / QUIRK_H).read_text()
    init_text = (ROOT / GLUE_INIT).read_text()
    rc, out = run_once(cc, san_flags, quirk_text, init_text)
    print(out.strip())
    if rc != 0:
        print("%s: FAIL" % NAME)
        return 1

    if mutate:
        killed = 0
        for name, rel, old, new in MUTATIONS:
            src = quirk_text if rel == QUIRK_H else init_text
            if src.count(old) != 1:
                print("MUTATION BADPAT %s (%d matches)" % (name, src.count(old)))
                continue
            q = src.replace(old, new, 1) if rel == QUIRK_H else quirk_text
            g = src.replace(old, new, 1) if rel == GLUE_INIT else init_text
            mrc, mout = run_once(cc, san_flags, q, g)
            if mrc not in (0, None):
                killed += 1
                first = next((l for l in mout.splitlines() if "FAIL" in l), "")
                print("MUTATION KILLED   %s%s" % (name, ("  <- " + first[:110]) if first else ""))
            else:
                reason = "did not compile" if mrc is None else "passed all checks"
                print("MUTATION SURVIVED %s (%s)" % (name, reason))
        print("mutations: %d/%d killed" % (killed, len(MUTATIONS)))
        if killed != len(MUTATIONS):
            return 1

    print("%s: PASS" % NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
