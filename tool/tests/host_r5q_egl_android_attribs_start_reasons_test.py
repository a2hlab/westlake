#!/usr/bin/env python3
"""Host C + Java regression & mutation test for Round r5q:

  Fix 1 (src/framework/gpu-mali/egl-glue/glue_display.c):
    Strip Android-only EGL config attributes EGL_RECORDABLE_ANDROID (0x3142) and
    EGL_FRAMEBUFFER_TARGET_ANDROID (0x3147) in eglChooseConfig ONLY when their
    values are legal (EGL_TRUE / EGL_FALSE / EGL_DONT_CARE), preserving
    EGL_BAD_ATTRIBUTE on invalid values and keeping RC-53 config reordering intact.

  Fix 2 (src/framework/app-bridge/activity/java/ActivityManagerAdapter.java):
    getHistoricalProcessStartReasons returns ParceledListSlice.emptyList()
    instead of null (mirroring getHistoricalProcessExitReasons) so API-35/37
    callers reading ApplicationStartInfo never crash with NPE.

Run:
  python3 tool/tests/host_r5q_egl_android_attribs_start_reasons_test.py --selftest-mutations
"""
from __future__ import annotations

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

NAME = "host_r5q_egl_android_attribs_start_reasons_test"
ROOT = Path(__file__).resolve().parents[2]
GLUE_DIR = ROOT / "src/framework/gpu-mali/egl-glue"
GLUE_DISPLAY = GLUE_DIR / "glue_display.c"
AMA_JAVA = ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java"

SLOTS = r"""
#ifndef GLUE_SLOTS_H
#define GLUE_SLOTS_H
#define GLUE_SLOT_COUNT 16
extern void *g_mali_slots[GLUE_SLOT_COUNT];
#define GLUE_SLOT_eglGetDisplay 0
#define GLUE_SLOT_eglQueryString 1
#define GLUE_SLOT_eglGetProcAddress 2
#define GLUE_SLOT_eglChooseConfig 3
#define GLUE_SLOT_eglGetConfigs 4
#define GLUE_SLOT_eglGetConfigAttrib 5
#define GLUE_SLOT_eglCreateContext 6
#define GLUE_SLOT_eglDestroyContext 7
#define GLUE_SLOT_eglQueryContext 8
#define GLUE_SLOT_eglCreatePbufferSurface 9
#define GLUE_SLOT_eglQuerySurface 10
#endif
"""

DRIVER = r"""
#define EGL_EGLEXT_PROTOTYPES
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glue_slots.h"

#ifndef EGL_RECORDABLE_ANDROID
#define EGL_RECORDABLE_ANDROID 0x3142
#endif
#ifndef EGL_FRAMEBUFFER_TARGET_ANDROID
#define EGL_FRAMEBUFFER_TARGET_ANDROID 0x3147
#endif

EGLAPI EGLSurface EGLAPIENTRY eglCreateWindowSurface(EGLDisplay d, EGLConfig c,
                                                     EGLNativeWindowType w, const EGLint *a)
{ (void)d; (void)c; (void)w; (void)a; return EGL_NO_SURFACE; }
EGLAPI EGLBoolean EGLAPIENTRY eglDestroySurface(EGLDisplay d, EGLSurface s)
{ (void)d; (void)s; return EGL_TRUE; }
EGLAPI EGLImageKHR EGLAPIENTRY eglCreateImageKHR(EGLDisplay d, EGLContext c, EGLenum t,
                                                 EGLClientBuffer b, const EGLint *a)
{ (void)d; (void)c; (void)t; (void)b; (void)a; return EGL_NO_IMAGE_KHR; }
EGLAPI EGLint EGLAPIENTRY eglGetError(void) { return EGL_SUCCESS; }
EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformWindowSurfaceEXT(EGLDisplay d, EGLConfig c,
                                                                void *w, const EGLint *a)
{ (void)d; (void)c; (void)w; (void)a; return EGL_NO_SURFACE; }
EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformPixmapSurfaceEXT(EGLDisplay d, EGLConfig c,
                                                                void *p, const EGLint *a)
{ (void)d; (void)c; (void)p; (void)a; return EGL_NO_SURFACE; }

static int g_fails = 0;
#define CHECK(cond, ...) do { \
    if (!(cond)) { \
        g_fails++; \
        fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, "\n"); \
    } \
} while (0)

void glue_log(int level, const char *fmt, ...) { (void)level; (void)fmt; }

struct mock_cfg {
    EGLint id, r, g, b, a, depth, stencil, samples, sb, rt, st;
};
static struct mock_cfg k_cfg_rgb565 = {
    25, 5, 6, 5, 0, 24, 8, 0, 0,
    EGL_OPENGL_ES2_BIT | EGL_OPENGL_ES3_BIT,
    EGL_WINDOW_BIT | EGL_PBUFFER_BIT
};
static struct mock_cfg k_cfg_rgba8888 = {
    1, 8, 8, 8, 8, 24, 8, 0, 0,
    EGL_OPENGL_ES2_BIT | EGL_OPENGL_ES3_BIT,
    EGL_WINDOW_BIT | EGL_PBUFFER_BIT
};

static int g_last_saw_recordable = 0;
static int g_last_saw_fb_target = 0;
static int g_last_saw_red_size = -1;
static int g_last_saw_surface_type = -1;
static int g_last_saw_unknown = 0;
static int g_last_attrib_pairs = 0;

static EGLDisplay mock_getDisplay(EGLNativeDisplayType id) { (void)id; return (EGLDisplay)(uintptr_t)0x1; }
static const char *mock_queryString(EGLDisplay d, EGLint n) { (void)d; (void)n; return ""; }
static __eglMustCastToProperFunctionPointerType mock_getProcAddress(const char *n) { (void)n; return NULL; }

static EGLBoolean mock_getConfigAttrib(EGLDisplay d, EGLConfig c, EGLint attr, EGLint *val)
{
    const struct mock_cfg *mc = (const struct mock_cfg *)c;
    (void)d;
    if (!mc || !val) return EGL_FALSE;
    switch (attr) {
    case EGL_CONFIG_ID: *val = mc->id; return EGL_TRUE;
    case EGL_RED_SIZE: *val = mc->r; return EGL_TRUE;
    case EGL_GREEN_SIZE: *val = mc->g; return EGL_TRUE;
    case EGL_BLUE_SIZE: *val = mc->b; return EGL_TRUE;
    case EGL_ALPHA_SIZE: *val = mc->a; return EGL_TRUE;
    case EGL_DEPTH_SIZE: *val = mc->depth; return EGL_TRUE;
    case EGL_STENCIL_SIZE: *val = mc->stencil; return EGL_TRUE;
    case EGL_SAMPLES: *val = mc->samples; return EGL_TRUE;
    case EGL_SAMPLE_BUFFERS: *val = mc->sb; return EGL_TRUE;
    case EGL_RENDERABLE_TYPE: *val = mc->rt; return EGL_TRUE;
    case EGL_SURFACE_TYPE: *val = mc->st; return EGL_TRUE;
    default: return EGL_FALSE;
    }
}

/* Simulate strict OHOS Mali/Mesa blob that rejects 0x3142, 0x3147, and any unknown attr */
static EGLBoolean mock_chooseConfig(EGLDisplay d, const EGLint *attribs, EGLConfig *configs,
                                    EGLint config_size, EGLint *num_config)
{
    (void)d;
    g_last_saw_recordable = 0;
    g_last_saw_fb_target = 0;
    g_last_saw_red_size = -1;
    g_last_saw_surface_type = -1;
    g_last_saw_unknown = 0;
    g_last_attrib_pairs = 0;

    if (attribs != NULL) {
        for (int i = 0; attribs[i] != EGL_NONE; i += 2) {
            EGLint k = attribs[i];
            EGLint v = attribs[i + 1];
            g_last_attrib_pairs++;
            if (k == EGL_RECORDABLE_ANDROID) {
                g_last_saw_recordable = 1;
                return EGL_FALSE;
            }
            if (k == EGL_FRAMEBUFFER_TARGET_ANDROID) {
                g_last_saw_fb_target = 1;
                return EGL_FALSE;
            }
            if (k == EGL_RED_SIZE) {
                g_last_saw_red_size = v;
            } else if (k == EGL_SURFACE_TYPE) {
                g_last_saw_surface_type = v;
            } else if (k != EGL_GREEN_SIZE && k != EGL_BLUE_SIZE && k != EGL_ALPHA_SIZE &&
                       k != EGL_DEPTH_SIZE && k != EGL_STENCIL_SIZE && k != EGL_RENDERABLE_TYPE &&
                       k != EGL_SAMPLES && k != EGL_SAMPLE_BUFFERS) {
                g_last_saw_unknown = k;
                return EGL_FALSE;
            }
        }
    }
    if (num_config == NULL) return EGL_FALSE;
    if (configs && config_size >= 2) {
        configs[0] = (EGLConfig)&k_cfg_rgb565;
        configs[1] = (EGLConfig)&k_cfg_rgba8888;
        *num_config = 2;
    } else if (configs && config_size == 1) {
        configs[0] = (EGLConfig)&k_cfg_rgba8888;
        *num_config = 1;
    } else {
        *num_config = 2;
    }
    return EGL_TRUE;
}

static EGLBoolean mock_getConfigs(EGLDisplay d, EGLConfig *c, EGLint sz, EGLint *n)
{ (void)d; (void)c; (void)sz; if (n) *n = 0; return EGL_TRUE; }
static EGLContext mock_createContext(EGLDisplay d, EGLConfig c, EGLContext s, const EGLint *a)
{ (void)d; (void)c; (void)s; (void)a; return EGL_NO_CONTEXT; }
static EGLBoolean mock_destroyContext(EGLDisplay d, EGLContext c) { (void)d; (void)c; return EGL_TRUE; }
static EGLBoolean mock_queryContext(EGLDisplay d, EGLContext c, EGLint a, EGLint *v)
{ (void)d; (void)c; (void)a; (void)v; return EGL_FALSE; }
static EGLSurface mock_createPbufferSurface(EGLDisplay d, EGLConfig c, const EGLint *a)
{ (void)d; (void)c; (void)a; return EGL_NO_SURFACE; }
static EGLBoolean mock_querySurface(EGLDisplay d, EGLSurface s, EGLint a, EGLint *v)
{ (void)d; (void)s; (void)a; (void)v; return EGL_FALSE; }

void *g_mali_slots[GLUE_SLOT_COUNT];

int main(void)
{
    EGLDisplay dpy = (EGLDisplay)(uintptr_t)0x1;
    EGLConfig cfgs[4];
    EGLint n = 0;

    g_mali_slots[GLUE_SLOT_eglGetDisplay] = (void *)mock_getDisplay;
    g_mali_slots[GLUE_SLOT_eglQueryString] = (void *)mock_queryString;
    g_mali_slots[GLUE_SLOT_eglGetProcAddress] = (void *)mock_getProcAddress;
    g_mali_slots[GLUE_SLOT_eglChooseConfig] = (void *)mock_chooseConfig;
    g_mali_slots[GLUE_SLOT_eglGetConfigs] = (void *)mock_getConfigs;
    g_mali_slots[GLUE_SLOT_eglGetConfigAttrib] = (void *)mock_getConfigAttrib;
    g_mali_slots[GLUE_SLOT_eglCreateContext] = (void *)mock_createContext;
    g_mali_slots[GLUE_SLOT_eglDestroyContext] = (void *)mock_destroyContext;
    g_mali_slots[GLUE_SLOT_eglQueryContext] = (void *)mock_queryContext;
    g_mali_slots[GLUE_SLOT_eglCreatePbufferSurface] = (void *)mock_createPbufferSurface;
    g_mali_slots[GLUE_SLOT_eglQuerySurface] = (void *)mock_querySurface;

    /* T1: Alight Motion / MediaCodec pattern: EGL_RECORDABLE_ANDROID = EGL_TRUE stripped cleanly */
    {
        const EGLint attribs[] = {
            EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
            EGL_RECORDABLE_ANDROID, EGL_TRUE,
            EGL_NONE
        };
        memset(cfgs, 0, sizeof(cfgs));
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 4, &n);
        CHECK(ok == EGL_TRUE && n == 2, "T1 EGL_RECORDABLE_ANDROID=EGL_TRUE succeeds (ok=%d n=%d)", ok, n);
        CHECK(g_last_saw_recordable == 0, "T1 blob did not receive EGL_RECORDABLE_ANDROID");
        CHECK(g_last_saw_red_size == 8 && g_last_attrib_pairs == 5,
              "T1 standard attributes preserved (red=%d pairs=%d)", g_last_saw_red_size, g_last_attrib_pairs);
        /* RC-53 reordering must still promote RGBA8888 before RGB565 */
        CHECK(cfgs[0] == (EGLConfig)&k_cfg_rgba8888 && cfgs[1] == (EGLConfig)&k_cfg_rgb565,
              "T1 RC-53 RGBA8888-first ordering preserved");
    }

    /* T2: Both EGL_RECORDABLE_ANDROID=EGL_FALSE and EGL_FRAMEBUFFER_TARGET_ANDROID=EGL_DONT_CARE */
    {
        const EGLint attribs[] = {
            EGL_FRAMEBUFFER_TARGET_ANDROID, EGL_DONT_CARE,
            EGL_RED_SIZE, 8,
            EGL_RECORDABLE_ANDROID, EGL_FALSE,
            EGL_NONE
        };
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 4, &n);
        CHECK(ok == EGL_TRUE && n == 2, "T2 both Android attribs stripped (ok=%d n=%d)", ok, n);
        CHECK(g_last_saw_recordable == 0 && g_last_saw_fb_target == 0, "T2 neither Android attrib reached blob");
        CHECK(g_last_saw_red_size == 8 && g_last_attrib_pairs == 1, "T2 remaining pair intact");
    }

    /* T3: Pbuffer-only path (glue_attribs_exclude_window==1) ALSO strips EGL_RECORDABLE_ANDROID */
    {
        const EGLint attribs[] = {
            EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
            EGL_RECORDABLE_ANDROID, EGL_TRUE,
            EGL_RED_SIZE, 8,
            EGL_NONE
        };
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 2, &n);
        CHECK(ok == EGL_TRUE && n == 2, "T3 pbuffer-only path strips EGL_RECORDABLE_ANDROID");
        CHECK(g_last_saw_surface_type == EGL_PBUFFER_BIT && g_last_saw_recordable == 0,
              "T3 pbuffer surface type preserved & recordable stripped");
    }

    /* T4: INVALID value for EGL_RECORDABLE_ANDROID (e.g. 42) must NOT be stripped -> blob rejects */
    {
        const EGLint attribs[] = {
            EGL_RED_SIZE, 8,
            EGL_RECORDABLE_ANDROID, 42,
            EGL_NONE
        };
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 4, &n);
        CHECK(ok == EGL_FALSE && g_last_saw_recordable == 1,
              "T4 invalid EGL_RECORDABLE_ANDROID value forwarded so driver raises EGL_BAD_ATTRIBUTE");
    }

    /* T5: INVALID value for EGL_FRAMEBUFFER_TARGET_ANDROID (-2) must NOT be stripped */
    {
        const EGLint attribs[] = {
            EGL_FRAMEBUFFER_TARGET_ANDROID, -2,
            EGL_NONE
        };
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 4, &n);
        CHECK(ok == EGL_FALSE && g_last_saw_fb_target == 1,
              "T5 invalid EGL_FRAMEBUFFER_TARGET_ANDROID value forwarded to driver");
    }

    /* T6: Unknown non-Android attribute (0x3999) must NOT be stripped */
    {
        const EGLint attribs[] = {
            EGL_RECORDABLE_ANDROID, EGL_TRUE,
            0x3999, 1,
            EGL_NONE
        };
        n = 0;
        EGLBoolean ok = eglChooseConfig(dpy, attribs, cfgs, 4, &n);
        CHECK(ok == EGL_FALSE && g_last_saw_unknown == 0x3999,
              "T6 unknown attribute 0x3999 still reaches driver and fails cleanly");
    }

    /* T7: NULL attrib_list and empty {EGL_NONE} still work cleanly */
    {
        const EGLint empty[] = { EGL_NONE };
        n = 0;
        CHECK(eglChooseConfig(dpy, NULL, cfgs, 4, &n) == EGL_TRUE && n == 2, "T7 NULL attrib_list works");
        n = 0;
        CHECK(eglChooseConfig(dpy, empty, cfgs, 4, &n) == EGL_TRUE && n == 2, "T7 empty attrib_list works");
    }

    /* T8: Only Android attributes -> becomes {EGL_NONE} and succeeds */
    {
        const EGLint only_android[] = { EGL_RECORDABLE_ANDROID, EGL_TRUE, EGL_NONE };
        n = 0;
        CHECK(eglChooseConfig(dpy, only_android, cfgs, 4, &n) == EGL_TRUE && n == 2,
              "T8 Android-only attrib_list reduces to {EGL_NONE} and succeeds");
        CHECK(g_last_attrib_pairs == 0, "T8 blob saw 0 pairs");
    }

    if (g_fails != 0) {
        fprintf(stderr, "FAILED: %d checks\n", g_fails);
        return 1;
    }
    printf("ALL 8 C EGL ATTRIB TESTS PASSED\n");
    return 0;
}
"""


def find_egl_include_dir() -> str | None:
    if Path("/usr/include/EGL/egl.h").is_file():
        return "/usr/include"
    aosp = Path(os.environ.get("AOSP_ROOT", "/build/aosp17"))
    cand = aosp / "frameworks/native/opengl/include"
    if (cand / "EGL/egl.h").is_file():
        return str(cand)
    return None


def run_c_suite(glue_src: str) -> tuple[bool, str]:
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("No host C compiler (gcc/clang) found")
    egl_inc = find_egl_include_dir()
    if not egl_inc:
        raise RuntimeError("No EGL/egl.h include dir found")
    with tempfile.TemporaryDirectory(prefix="r5q_egl_") as td_s:
        td = Path(td_s)
        (td / "glue_slots.h").write_text(SLOTS)
        (td / "glue_diag.h").write_text((GLUE_DIR / "glue_diag.h").read_text())
        (td / "glue_mesa_cache_guard.h").write_text((GLUE_DIR / "glue_mesa_cache_guard.h").read_text())
        (td / "glue_display.c").write_text(glue_src)
        (td / "driver.c").write_text(DRIVER)
        exe = td / "test_r5q_egl"
        cmd = [
            cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(td),
            *(["-I", egl_inc] if egl_inc != "/usr/include" else []),
            str(td / "glue_display.c"), str(td / "driver.c"),
            "-lpthread", "-o", str(exe),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            return False, f"compile failed:\n{r.stderr}"
        r2 = subprocess.run([str(exe)], capture_output=True, text=True)
        return r2.returncode == 0, (r2.stdout + r2.stderr).strip()


def extract_method(java_src: str, method_name: str) -> str:
    m = re.search(rf"public\s+ParceledListSlice<[^>]+>\s+{re.escape(method_name)}\s*\(", java_src)
    if not m:
        raise AssertionError(f"method {method_name} not found")
    start = java_src.find("{", m.end())
    depth = 0
    for i in range(start, len(java_src)):
        if java_src[i] == "{":
            depth += 1
        elif java_src[i] == "}":
            depth -= 1
            if depth == 0:
                return java_src[m.start() : i + 1]
    raise AssertionError(f"unbalanced braces in {method_name}")


def run_java_suite(ama_src: str) -> tuple[bool, str]:
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        raise RuntimeError("javac/java required")
    body_start = extract_method(ama_src, "getHistoricalProcessStartReasons")
    body_exit = extract_method(ama_src, "getHistoricalProcessExitReasons")
    if "return null;" in body_start:
        return False, "getHistoricalProcessStartReasons still returns null!"
    with tempfile.TemporaryDirectory(prefix="r5q_ama_") as td_s:
        td = Path(td_s)
        harness = f"""
import java.util.*;

public class TestR5qStartReasons {{
    static class RemoteException extends Exception {{}}
    static class ApplicationStartInfo {{
        public int getReason() {{ return 1; }}
    }}
    static class ApplicationExitInfo {{}}
    static class ParceledListSlice<T> {{
        private final List<T> mList;
        ParceledListSlice(List<T> list) {{ mList = list; }}
        public List<T> getList() {{ return mList; }}
        public static <T> ParceledListSlice<T> emptyList() {{
            return new ParceledListSlice<>(Collections.emptyList());
        }}
    }}
    static List<String> logs = new ArrayList<>();
    void logBridged(String m, String msg) {{ logs.add("BRIDGED:" + m + ":" + msg); }}
    void logStub(String m, String msg) {{ logs.add("STUB:" + m + ":" + msg); }}

    {body_start}

    {body_exit}

    public static void main(String[] args) throws Exception {{
        TestR5qStartReasons t = new TestR5qStartReasons();
        ParceledListSlice<ApplicationStartInfo> starts =
                t.getHistoricalProcessStartReasons("com.google.android.apps.docs.editors.docs", 16, 0);
        if (starts == null) throw new AssertionError("starts slice is null (Google Docs NPE regression!)");
        if (starts.getList() == null) throw new AssertionError("starts.getList() is null");
        if (!starts.getList().isEmpty()) throw new AssertionError("starts list not empty");
        // Verify iterating ApplicationStartInfo.getReason() succeeds cleanly
        int count = 0;
        for (ApplicationStartInfo info : starts.getList()) {{
            count += info.getReason();
        }}
        if (count != 0) throw new AssertionError("unexpected count");
        ParceledListSlice<ApplicationExitInfo> exits =
                t.getHistoricalProcessExitReasons("com.google.android.apps.docs.editors.docs", 0, 16, 0);
        if (exits == null || exits.getList() == null || !exits.getList().isEmpty()) {{
            throw new AssertionError("exits parity broken");
        }}
        if (!logs.stream().anyMatch(s -> s.startsWith("BRIDGED:getHistoricalProcessStartReasons:"))) {{
            throw new AssertionError("expected logBridged telemetry, got " + logs);
        }}
        System.out.println("ALL JAVA START_REASONS TESTS PASSED");
    }}
}}
"""
        src_p = td / "TestR5qStartReasons.java"
        src_p.write_text(harness)
        r = subprocess.run([javac, str(src_p)], capture_output=True, text=True)
        if r.returncode != 0:
            return False, f"javac failed:\n{r.stderr}"
        r2 = subprocess.run([java, "-cp", str(td), "TestR5qStartReasons"], capture_output=True, text=True)
        return r2.returncode == 0, (r2.stdout + r2.stderr).strip()


def run_mutations(glue_src: str, ama_src: str) -> None:
    c_mutants = [
        (
            "M1_drop_recordable_filter",
            glue_src.replace(
                "attr == EGL_RECORDABLE_ANDROID || attr == EGL_FRAMEBUFFER_TARGET_ANDROID",
                "attr == EGL_FRAMEBUFFER_TARGET_ANDROID",
                1,
            ),
        ),
        (
            "M2_drop_fb_target_filter",
            glue_src.replace(
                "attr == EGL_RECORDABLE_ANDROID || attr == EGL_FRAMEBUFFER_TARGET_ANDROID",
                "attr == EGL_RECORDABLE_ANDROID",
                1,
            ),
        ),
        (
            "M3_strip_invalid_bool_values",
            glue_src.replace(
                "if (!glue_is_valid_egl_bool_or_dont_care(val)) {\n                return attrib_list;\n            }",
                "/* mutant: allow invalid values */",
                1,
            ),
        ),
        (
            "M4_bypass_filter_in_chooseConfig",
            glue_src.replace(
                "return fn(dpy, eff_attribs, configs, config_size, num_config);",
                "return fn(dpy, attrib_list, configs, config_size, num_config);",
                1,
            ),
        ),
        (
            "M5_bypass_filter_in_window_path",
            glue_src.replace(
                "if (!fn(dpy, eff_attribs, all, GLUE_MAX_CONFIGS, &total))",
                "if (!fn(dpy, attrib_list, all, GLUE_MAX_CONFIGS, &total))",
                1,
            ),
        ),
        (
            "M6_drop_dont_care_validity",
            glue_src.replace(
                "return val == EGL_TRUE || val == EGL_FALSE || val == EGL_DONT_CARE;",
                "return val == EGL_TRUE || val == EGL_FALSE;",
                1,
            ),
        ),
    ]
    for name, msrc in c_mutants:
        assert msrc != glue_src, f"mutant {name} failed to apply"
        ok, _ = run_c_suite(msrc)
        if ok:
            raise AssertionError(f"SURVIVED C MUTANT: {name}")
        print(f"  [KILLED] {name}")

    j_mutants = [
        (
            "M7_return_null_start_reasons",
            ama_src.replace(
                'logBridged("getHistoricalProcessStartReasons",\n                packageName + " -> empty (OH keeps no start history)");\n        return ParceledListSlice.emptyList();',
                'logStub("getHistoricalProcessStartReasons", "No OH equivalent");\n        return null;',
                1,
            ),
        ),
        (
            "M8_logStub_instead_of_logBridged",
            ama_src.replace(
                'logBridged("getHistoricalProcessStartReasons",',
                'logStub("getHistoricalProcessStartReasons",',
                1,
            ),
        ),
    ]
    for name, msrc in j_mutants:
        assert msrc != ama_src, f"mutant {name} failed to apply"
        ok, _ = run_java_suite(msrc)
        if ok:
            raise AssertionError(f"SURVIVED JAVA MUTANT: {name}")
        print(f"  [KILLED] {name}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    if not (shutil.which("clang") or shutil.which("gcc")):
        hostreq.skip(NAME, "no C compiler")
    if not find_egl_include_dir():
        hostreq.skip(NAME, "no EGL/egl.h header")
    if not (shutil.which("javac") and shutil.which("java")):
        hostreq.skip(NAME, "no javac/java")
    glue_src = GLUE_DISPLAY.read_text()
    ama_src = AMA_JAVA.read_text()

    ok_c, out_c = run_c_suite(glue_src)
    print(out_c)
    if not ok_c:
        return 1

    ok_j, out_j = run_java_suite(ama_src)
    print(out_j)
    if not ok_j:
        return 1

    if args.selftest_mutations:
        print("=== Running r5q mutation self-tests (8 mutants) ===")
        run_mutations(glue_src, ama_src)
        print("ALL 8/8 MUTANTS KILLED")

    print(f"PASS: {NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
