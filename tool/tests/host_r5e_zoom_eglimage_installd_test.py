#!/usr/bin/env python3
"""Host + mutation test suite for r5e:
  Fix 1 (Zoom #39): AppSchedulerBridge.buildIntentFromWant() sets BOTH
      FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_RESET_TASK_IF_NEEDED on OH-native
      MAIN+LAUNCHER starts (eliminating the dead (flags & NEW_TASK) == 0 guard).
  Fix 2 (NetShort #10): egl-glue glue_image.c translates
      eglCreateImageKHR(..., EGL_NATIVE_BUFFER_ANDROID, ANativeWindowBuffer*, ...)
      backed by an 'OHGB' Gralloc5 dmabuf handle to EGL_LINUX_DMA_BUF_EXT across
      single-plane RGB and multi-plane YUV formats, while failing closed on
      malformed buffers/contexts and forwarding non-Android targets untouched.
  Fix 3 (Omi #81): installd_operator.short-android-bundle.cpp.patch admits valid
      3..6 char dot-separated Android package names (e.g. "sg.omi") in
      InstalldOperator::IsValidBundleName while rejecting traversal, single-word
      names, bad identifier starts, and oversize names.

Run:
  python3 tool/tests/host_r5e_zoom_eglimage_installd_test.py [--selftest-mutations]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP_SCHED = ROOT / "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
GLUE_IMAGE = ROOT / "src/framework/gpu-mali/egl-glue/glue_image.c"
GLUE_DISPLAY = ROOT / "src/framework/gpu-mali/egl-glue/glue_display.c"
GLUE_WINDOW = ROOT / "src/framework/gpu-mali/egl-glue/glue_window.c"
GEN_THUNKS = ROOT / "src/framework/gpu-mali/egl-glue/gen_thunks.sh"
COMPILE_GLUE = ROOT / "build/inner/gpu/compile_egl_glue.sh"
OH_GRALLOC_H = ROOT / "src/framework/app-bridge/gralloc/common/oh_gralloc_format.h"
OH_GRALLOC_CPP = ROOT / "src/framework/app-bridge/gralloc/common/oh_gralloc_format.cpp"
INSTALLD_PATCH = (
    ROOT
    / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.short-android-bundle.cpp.patch"
)
APPLY_PATCHES = ROOT / "build/inner/apply_ohos_patches.sh"


def extract_brace_block(src: str, anchor: str) -> str:
    idx = src.find(anchor)
    if idx < 0:
        raise AssertionError(f"anchor not found: {anchor!r}")
    start = src.find("{", idx)
    if start < 0:
        raise AssertionError(f"opening brace not found after {anchor!r}")
    depth = 0
    for i in range(start, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[idx : i + 1]
    raise AssertionError(f"unterminated brace block for {anchor!r}")


def run_fix1_java_test(app_sched_src: str, work: Path) -> None:
    """Compile and execute the real buildIntentFromWant RC-62/r5e + restoreAndroidIntentFlags logic."""
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        raise RuntimeError("javac/java required for Fix 1 host test")

    restore_method = extract_brace_block(
        app_sched_src, "static int restoreAndroidIntentFlags("
    )
    # Extract the RC-62/r5e block inside buildIntentFromWant
    rc62_start = app_sched_src.find("boolean isAdapterCallerForMain =")
    rc62_end = app_sched_src.find("if (paramsObj != null) {", rc62_start)
    if rc62_start < 0 or rc62_end < 0:
        raise AssertionError("could not locate isAdapterCallerForMain block in AppSchedulerBridge.java")
    rc62_block = app_sched_src[rc62_start:rc62_end]

    # Stub minimal android/org.json/adapter types so the real extracted source runs verbatim.
    stub_src = work / "fix1_src"
    for rel, code in [
        (
            "android/content/Intent.java",
            """package android.content;
import java.util.*;
public class Intent {
    public static final String ACTION_MAIN = "android.intent.action.MAIN";
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER";
    public static final String CATEGORY_HOME = "android.intent.category.HOME";
    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;
    public static final int FLAG_ACTIVITY_RESET_TASK_IF_NEEDED = 0x00200000;
    public static final int FLAG_ACTIVITY_CLEAR_TASK = 0x00008000;
    public static final int FLAG_GRANT_READ_URI_PERMISSION = 0x00000001;
    public static final int FLAG_GRANT_WRITE_URI_PERMISSION = 0x00000002;
    public static final int FLAG_GRANT_PERSISTABLE_URI_PERMISSION = 0x00000040;
    public static final int FLAG_GRANT_PREFIX_URI_PERMISSION = 0x00000080;
    private String action;
    private int flags;
    private final Set<String> cats = new LinkedHashSet<>();
    public String getAction() { return action; }
    public void setAction(String a) { action = a; }
    public int getFlags() { return flags; }
    public void setFlags(int f) { flags = f; }
    public void addFlags(int f) { flags |= f; }
    public boolean hasCategory(String c) { return cats.contains(c); }
    public void addCategory(String c) { cats.add(c); }
    public void removeCategory(String c) { cats.remove(c); }
}
""",
        ),
        (
            "org/json/JSONObject.java",
            """package org.json;
import java.util.*;
public class JSONObject {
    private final Map<String, Object> m = new HashMap<>();
    public JSONObject put(String k, Object v) { m.put(k, v); return this; }
    public boolean has(String k) { return m.containsKey(k); }
    public int optInt(String k, int d) {
        Object v = m.get(k);
        return (v instanceof Number) ? ((Number) v).intValue() : d;
    }
    public boolean optBoolean(String k, boolean d) {
        Object v = m.get(k);
        return (v instanceof Boolean) ? (Boolean) v : d;
    }
}
""",
        ),
        (
            "adapter/packagemanager/AndroidPackageResolver.java",
            """package adapter.packagemanager;
import java.util.*;
public class AndroidPackageResolver {
    public static final int LAUNCHER_FLAG_MAIN_LAUNCHER = 1;
    public static final int LAUNCHER_FLAG_HOME = 2;
    public static final Map<String, Integer> FLAGS = new HashMap<>();
    public static int queryActivityLauncherFlags(String pkg, String cls) {
        return FLAGS.getOrDefault(pkg + "/" + cls, 0);
    }
}
""",
        ),
        (
            "TestFix1.java",
            f"""import android.content.Intent;
import org.json.JSONObject;
import adapter.packagemanager.AndroidPackageResolver;

public class TestFix1 {{
    static final String WANT_PARAM_ANDROID_LAUNCH_FLAGS = "__android_launch_flags";
    static final String WANT_PARAM_ANDROID_ADAPTER_APP = "__android_adapter_app";
    private static final int OH_FLAG_AUTH_READ_URI_PERMISSION = 0x00000001;
    private static final int OH_FLAG_AUTH_WRITE_URI_PERMISSION = 0x00000002;
    private static final int OH_FLAG_AUTH_PERSISTABLE_URI_PERMISSION = 0x00000040;
    private static final int OH_FLAG_AUTH_PREFIX_URI_PERMISSION = 0x00000080;
    private static final int OH_FLAG_ABILITY_CLEAR_MISSION = 0x00008000;
    static void probeLog(String s) {{}}

    {restore_method}

    static Intent runBuild(String bundle, String fqn, String defaultClassName,
                           String actIn, String uri, String type, int ohFlags,
                           JSONObject paramsObj, boolean seedHomeCat) {{
        Intent intent = new Intent();
        if (actIn != null && !actIn.isEmpty()) intent.setAction(actIn);
        if (seedHomeCat) intent.addCategory(Intent.CATEGORY_HOME);
        int aFlags = restoreAndroidIntentFlags(ohFlags, paramsObj);
        if (aFlags != 0) intent.setFlags(aFlags);
        {rc62_block}
        return intent;
    }}

    static void check(boolean cond, String msg) {{
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }}

    public static void main(String[] args) {{
        AndroidPackageResolver.FLAGS.put(
            "us.zoom.videomeetings/com.zipow.videobox.LauncherActivity",
            AndroidPackageResolver.LAUNCHER_FLAG_MAIN_LAUNCHER);
        AndroidPackageResolver.FLAGS.put(
            "com.example.home/com.example.HomeActivity",
            AndroidPackageResolver.LAUNCHER_FLAG_MAIN_LAUNCHER | AndroidPackageResolver.LAUNCHER_FLAG_HOME);

        // 1. Zoom cold launch via `aa start` (empty action, ohFlags=0)
        Intent z1 = runBuild("us.zoom.videomeetings", "com.zipow.videobox.LauncherActivity",
            "com.zipow.videobox.LauncherActivity", "", "", "", 0, null, false);
        check(Intent.ACTION_MAIN.equals(z1.getAction()), "Zoom aa start sets ACTION_MAIN");
        check(z1.hasCategory(Intent.CATEGORY_LAUNCHER), "Zoom aa start sets CATEGORY_LAUNCHER");
        check((z1.getFlags() & Intent.FLAG_ACTIVITY_NEW_TASK) != 0, "Zoom aa start has NEW_TASK");
        check((z1.getFlags() & Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED) != 0,
              "Zoom aa start MUST have RESET_TASK_IF_NEEDED (flags=0x" + Integer.toHexString(z1.getFlags()) + ")");

        // 2. Zoom launch via OH desktop (ACTION_MAIN + entity.system.home -> CATEGORY_HOME stripped)
        Intent z2 = runBuild("us.zoom.videomeetings", "com.zipow.videobox.LauncherActivity",
            "com.zipow.videobox.LauncherActivity", Intent.ACTION_MAIN, "", "", 0, null, true);
        check(!z2.hasCategory(Intent.CATEGORY_HOME), "Non-home launcher drops synthetic CATEGORY_HOME");
        check((z2.getFlags() & (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED))
              == (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED),
              "OH desktop launch has 0x10200000");

        // 3. Real HOME launcher keeps CATEGORY_HOME and still gets 0x10200000
        Intent h = runBuild("com.example.home", "com.example.HomeActivity",
            "com.example.HomeActivity", Intent.ACTION_MAIN, "", "", 0, null, true);
        check(h.hasCategory(Intent.CATEGORY_HOME), "Real HOME app retains CATEGORY_HOME");
        check((h.getFlags() & Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED) != 0, "HOME app has RESET_TASK_IF_NEEDED");

        // 4. Non-launcher secondary activity does NOT get RESET_TASK_IF_NEEDED
        Intent sec = runBuild("us.zoom.videomeetings", "com.zipow.videobox.SecondaryActivity",
            "com.zipow.videobox.SecondaryActivity", "", "", "", 0, null, false);
        check(sec.getFlags() == Intent.FLAG_ACTIVITY_NEW_TASK,
              "Non-launcher keeps NEW_TASK only, got 0x" + Integer.toHexString(sec.getFlags()));

        // 5. Adapter caller preserves exact carried flags without adding RESET_TASK_IF_NEEDED
        JSONObject adp = new JSONObject()
            .put(WANT_PARAM_ANDROID_ADAPTER_APP, true)
            .put(WANT_PARAM_ANDROID_LAUNCH_FLAGS, Intent.FLAG_ACTIVITY_NEW_TASK);
        Intent a = runBuild("us.zoom.videomeetings", "com.zipow.videobox.LauncherActivity",
            "com.zipow.videobox.LauncherActivity", Intent.ACTION_MAIN, "", "", 0, adp, false);
        check(a.getFlags() == Intent.FLAG_ACTIVITY_NEW_TASK,
              "Adapter caller keeps carried flags untouched, got 0x" + Integer.toHexString(a.getFlags()));

        // 6. URI deep-link to LauncherActivity does NOT inject RESET_TASK_IF_NEEDED
        Intent dl = runBuild("us.zoom.videomeetings", "com.zipow.videobox.LauncherActivity",
            "com.zipow.videobox.LauncherActivity", Intent.ACTION_VIEW, "zoomus://join", "", 0, null, false);
        check(dl.getFlags() == Intent.FLAG_ACTIVITY_NEW_TASK,
              "Deep-link keeps NEW_TASK only, got 0x" + Integer.toHexString(dl.getFlags()));

        System.out.println("FIX1_JAVA_PASS");
    }}
}}
""",
        ),
    ]:
        p = stub_src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code)

    classes = work / "fix1_classes"
    classes.mkdir(parents=True, exist_ok=True)
    java_files = [str(p) for p in stub_src.rglob("*.java")]
    r = subprocess.run([javac, "-d", str(classes), *java_files], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"Fix 1 javac failed:\n{r.stderr}")
    r = subprocess.run([java, "-cp", str(classes), "TestFix1"], capture_output=True, text=True)
    if r.returncode != 0 or "FIX1_JAVA_PASS" not in r.stdout:
        raise AssertionError(f"Fix 1 java failed:\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")


def check_gralloc_constant_parity(glue_image_src: str) -> None:
    """Prove glue_image.c OHGB_* constants match oh_gralloc_format.h/.cpp."""
    h_txt = OH_GRALLOC_H.read_text()
    expected = {
        "OHGB_HANDLE_MAGIC": r"kHandleMagic\s*=\s*(0x[0-9A-Fa-f]+)",
        "OHGB_HANDLE_VERSION": r"kHandleVersion\s*=\s*(\d+)",
        "OHGB_FMT_RGB_565": r"kOhFmtRgb565\s*=\s*(\d+)",
        "OHGB_FMT_RGBX_8888": r"kOhFmtRgbx8888\s*=\s*(\d+)",
        "OHGB_FMT_RGBA_8888": r"kOhFmtRgba8888\s*=\s*(\d+)",
        "OHGB_FMT_RGB_888": r"kOhFmtRgb888\s*=\s*(\d+)",
        "OHGB_FMT_BGRA_8888": r"kOhFmtBgra8888\s*=\s*(\d+)",
        "OHGB_FMT_YCBCR_420_SP": r"kOhFmtYcbcr420Sp\s*=\s*(\d+)",
        "OHGB_FMT_YCRCB_420_SP": r"kOhFmtYcrcb420Sp\s*=\s*(\d+)",
        "OHGB_FMT_YCRCB_420_P": r"kOhFmtYcrcb420P\s*=\s*(\d+)",
        "OHGB_FMT_RGBA_1010102": r"kOhFmtRgba1010102\s*=\s*(\d+)",
        "OHGB_FMT_YCBCR_P010": r"kOhFmtYcbcrP010\s*=\s*(\d+)",
        "OHGB_FMT_BLOB": r"kOhFmtBlob\s*=\s*(\d+)",
        "OHGB_FMT_RGBA16_FLOAT": r"kOhFmtRgba16Float\s*=\s*(\d+)",
    }
    for macro, pat in expected.items():
        mh = re.search(pat, h_txt)
        mg = re.search(rf"#define\s+{macro}\s+(0x[0-9A-Fa-f]+|\d+)", glue_image_src)
        if not mh or not mg:
            raise AssertionError(f"missing constant {macro}")
        if int(mh.group(1), 0) != int(mg.group(1), 0):
            raise AssertionError(
                f"constant drift on {macro}: glue={mg.group(1)} oh_gralloc={mh.group(1)}"
            )


def check_glue_wiring() -> None:
    if "eglCreateImageKHR" not in GEN_THUNKS.read_text():
        raise AssertionError("gen_thunks.sh TYPED missing eglCreateImageKHR")
    if '"eglCreateImageKHR"' not in GLUE_DISPLAY.read_text():
        raise AssertionError("glue_display.c k_glue_entries missing eglCreateImageKHR")
    if "glue_set_error" not in GLUE_WINDOW.read_text():
        raise AssertionError("glue_window.c missing glue_set_error")
    cg = COMPILE_GLUE.read_text()
    if "glue_image.c" not in cg or "eglCreateImageKHR" not in cg:
        raise AssertionError("compile_egl_glue.sh missing glue_image.c or gate 4 eglCreateImageKHR")


def run_fix2_c_test(glue_image_src: str, work: Path) -> None:
    """Compile the real glue_image.c against standalone host headers and run comprehensive tests."""
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        raise RuntimeError("C compiler required for Fix 2 host test")

    check_gralloc_constant_parity(glue_image_src)

    inc = work / "fix2_inc"
    for rel, content in [
        (
            "EGL/egl.h",
            """#pragma once
#include <stdint.h>
typedef void *EGLDisplay;
typedef void *EGLContext;
typedef void *EGLClientBuffer;
typedef void *EGLImageKHR;
typedef int32_t EGLint;
typedef unsigned int EGLenum;
typedef unsigned int EGLBoolean;
#define EGLAPI
#define EGLAPIENTRY
#define EGL_FALSE 0
#define EGL_TRUE 1
#define EGL_NONE 0x3038
#define EGL_HEIGHT 0x3056
#define EGL_WIDTH 0x3057
#define EGL_SUCCESS 0x3000
#define EGL_BAD_CONTEXT 0x3006
#define EGL_BAD_PARAMETER 0x300C
#define EGL_NO_CONTEXT ((EGLContext)0)
#define EGL_NO_IMAGE_KHR ((EGLImageKHR)0)
""",
        ),
        (
            "EGL/eglext.h",
            """#pragma once
#include <EGL/egl.h>
#define EGL_NATIVE_BUFFER_ANDROID 0x3140
#define EGL_IMAGE_PRESERVED_KHR 0x30D2
#define EGL_LINUX_DMA_BUF_EXT 0x3270
#define EGL_LINUX_DRM_FOURCC_EXT 0x3271
#define EGL_DMA_BUF_PLANE0_FD_EXT 0x3272
#define EGL_DMA_BUF_PLANE0_OFFSET_EXT 0x3273
#define EGL_DMA_BUF_PLANE0_PITCH_EXT 0x3274
#define EGL_DMA_BUF_PLANE1_FD_EXT 0x3275
#define EGL_DMA_BUF_PLANE1_OFFSET_EXT 0x3276
#define EGL_DMA_BUF_PLANE1_PITCH_EXT 0x3277
#define EGL_DMA_BUF_PLANE2_FD_EXT 0x3278
#define EGL_DMA_BUF_PLANE2_OFFSET_EXT 0x3279
#define EGL_DMA_BUF_PLANE2_PITCH_EXT 0x327A
#define EGL_PROTECTED_CONTENT_EXT 0x32C0
EGLAPI EGLImageKHR EGLAPIENTRY eglCreateImageKHR(EGLDisplay, EGLContext, EGLenum, EGLClientBuffer, const EGLint *);
""",
        ),
        (
            "cutils/native_handle.h",
            """#pragma once
typedef struct native_handle {
    int version;
    int numFds;
    int numInts;
    int data[];
} native_handle_t;
""",
        ),
        (
            "nativebase/nativebase.h",
            """#pragma once
#include <stdint.h>
#include <cutils/native_handle.h>
#define ANDROID_NATIVE_MAKE_CONSTANT(a,b,c,d) (((unsigned)(a)<<24)|((unsigned)(b)<<16)|((unsigned)(c)<<8)|(unsigned)(d))
#define ANDROID_NATIVE_BUFFER_MAGIC ANDROID_NATIVE_MAKE_CONSTANT('_','b','f','r')
typedef struct android_native_base_t {
    int magic;
    int version;
    void *reserved[4];
    void (*incRef)(struct android_native_base_t *);
    void (*decRef)(struct android_native_base_t *);
} android_native_base_t;
typedef struct ANativeWindowBuffer {
    struct android_native_base_t common;
    int width;
    int height;
    int stride;
    int format;
    int usage_deprecated;
    uintptr_t layerCount;
    void *reserved[1];
    const native_handle_t *handle;
    uint64_t usage;
    void *reserved_proc[8 - (sizeof(uint64_t) / sizeof(void *))];
} ANativeWindowBuffer;
""",
        ),
        (
            "glue_slots.h",
            """#pragma once
#define GLUE_SLOT_COUNT 1
#define GLUE_SLOT_eglCreateImageKHR 0
extern void *g_mali_slots[GLUE_SLOT_COUNT];
""",
        ),
        (
            "glue_diag.h",
            """#pragma once
#define GLUE_LV_INFO 4
#define GLUE_LV_WARN 5
#define GLUE_LV_ERROR 6
void glue_log(int level, const char *fmt, ...);
""",
        ),
    ]:
        p = inc / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    src_c = work / "glue_image.c"
    src_c.write_text(glue_image_src)

    driver_c = work / "driver_fix2.c"
    driver_c.write_text(
        r"""#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <cutils/native_handle.h>
#include <nativebase/nativebase.h>
#include "glue_slots.h"
#include "glue_diag.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static EGLint g_err = EGL_SUCCESS;
void glue_set_error(EGLint e) { g_err = e; }
void glue_clear_error(void) { g_err = EGL_SUCCESS; }
void glue_log(int level, const char *fmt, ...) { (void)level; (void)fmt; }

static int g_blob_calls;
static EGLenum g_last_target;
static EGLClientBuffer g_last_buf;
static EGLint g_last_attribs[64];
static int g_last_nattribs;
static EGLImageKHR g_next_ret = (EGLImageKHR)(uintptr_t)0x9001;

static EGLImageKHR mock_create_image(EGLDisplay d, EGLContext c, EGLenum target,
                                     EGLClientBuffer buf, const EGLint *attribs)
{
    (void)d; (void)c;
    g_blob_calls++;
    g_last_target = target;
    g_last_buf = buf;
    g_last_nattribs = 0;
    if (attribs) {
        for (int i = 0; i < 62; i += 2) {
            g_last_attribs[i] = attribs[i];
            if (attribs[i] == EGL_NONE) { g_last_nattribs = i + 1; break; }
            g_last_attribs[i + 1] = attribs[i + 1];
        }
    }
    return g_next_ret;
}

void *g_mali_slots[1] = { (void *)mock_create_image };

static int find_attr(EGLint key, EGLint *out) {
    for (int i = 0; i + 1 < g_last_nattribs && g_last_attribs[i] != EGL_NONE; i += 2) {
        if (g_last_attribs[i] == key) { *out = g_last_attribs[i + 1]; return 1; }
    }
    return 0;
}

static int g_fails;
#define CHECK(c, msg) do { if (!(c)) { fprintf(stderr, "FAIL: %s\n", msg); g_fails++; } } while (0)

static native_handle_t *make_ohgb(int fd, int w, int h, int stride_b, int size, int fmt, int reserve_ints) {
    int total_ints = 50 + (reserve_ints > 0 ? reserve_ints : 0);
    size_t sz = sizeof(native_handle_t) + (size_t)(1 + total_ints) * sizeof(int);
    native_handle_t *nh = calloc(1, sz);
    nh->version = (int)sizeof(native_handle_t);
    nh->numFds = 1;
    nh->numInts = total_ints;
    nh->data[0] = fd;
    int *ints = &nh->data[1];
    ints[0] = 0x4F484742;
    ints[1] = 1;
    ints[2] = w;
    ints[3] = h;
    ints[4] = w;
    ints[5] = stride_b;
    ints[6] = size;
    ints[7] = fmt;
    ints[16] = reserve_ints;
    ints[17] = 0;
    return nh;
}

static void stamp_anwb(ANativeWindowBuffer *b, const native_handle_t *h) {
    memset(b, 0, sizeof(*b));
    b->common.magic = ANDROID_NATIVE_BUFFER_MAGIC;
    b->common.version = (int)sizeof(ANativeWindowBuffer);
    b->handle = h;
}

#define FOURCC(a,b,c,d) ((EGLint)((uint32_t)(a)|((uint32_t)(b)<<8)|((uint32_t)(c)<<16)|((uint32_t)(d)<<24)))

int main(void) {
    EGLDisplay dpy = (EGLDisplay)(uintptr_t)0x1;
    EGLint v = 0;

    // 1. RGBA_8888 with EGL_IMAGE_PRESERVED_KHR stripped & EGL_PROTECTED_CONTENT_EXT forwarded
    native_handle_t *h_rgba = make_ohgb(42, 720, 1280, 2880, 2880 * 1280, 12, 0);
    ANativeWindowBuffer b_rgba;
    stamp_anwb(&b_rgba, h_rgba);
    const EGLint in_attrs[] = { EGL_IMAGE_PRESERVED_KHR, EGL_TRUE, EGL_PROTECTED_CONTENT_EXT, EGL_FALSE, EGL_NONE };
    g_blob_calls = 0;
    EGLImageKHR img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_rgba, in_attrs);
    CHECK(img == g_next_ret && g_blob_calls == 1, "RGBA8888 returns blob EGLImage");
    CHECK(g_last_target == EGL_LINUX_DMA_BUF_EXT && g_last_buf == NULL, "RGBA8888 translated to EGL_LINUX_DMA_BUF_EXT");
    CHECK(find_attr(EGL_WIDTH, &v) && v == 720, "width=720");
    CHECK(find_attr(EGL_HEIGHT, &v) && v == 1280, "height=1280");
    CHECK(find_attr(EGL_LINUX_DRM_FOURCC_EXT, &v) && v == FOURCC('A','B','2','4'), "fourcc=AB24");
    CHECK(find_attr(EGL_DMA_BUF_PLANE0_FD_EXT, &v) && v == 42, "plane0 fd=42");
    CHECK(find_attr(EGL_DMA_BUF_PLANE0_OFFSET_EXT, &v) && v == 0, "plane0 offset=0");
    CHECK(find_attr(EGL_DMA_BUF_PLANE0_PITCH_EXT, &v) && v == 2880, "plane0 pitch=2880");
    CHECK(!find_attr(EGL_IMAGE_PRESERVED_KHR, &v), "EGL_IMAGE_PRESERVED_KHR stripped for Mesa DMA_BUF");
    CHECK(find_attr(EGL_PROTECTED_CONTENT_EXT, &v) && v == EGL_FALSE, "EGL_PROTECTED_CONTENT_EXT preserved");
    free(h_rgba);

    // 2. NV12 2-plane YUV with 16-row alignment (h=1080 -> aligned 1088)
    int nv12_stride = 1920, nv12_h = 1080, nv12_rows = 1088;
    int nv12_size = nv12_stride * nv12_rows + nv12_stride * (nv12_rows / 2);
    native_handle_t *h_nv12 = make_ohgb(77, 1920, nv12_h, nv12_stride, nv12_size, 24, 2);
    ANativeWindowBuffer b_nv12;
    stamp_anwb(&b_nv12, h_nv12);
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_nv12, NULL);
    CHECK(img == g_next_ret && g_blob_calls == 1, "NV12 translated ok");
    CHECK(find_attr(EGL_LINUX_DRM_FOURCC_EXT, &v) && v == FOURCC('N','V','1','2'), "fourcc=NV12");
    CHECK(find_attr(EGL_DMA_BUF_PLANE1_FD_EXT, &v) && v == 77, "NV12 plane1 fd=77");
    CHECK(find_attr(EGL_DMA_BUF_PLANE1_OFFSET_EXT, &v) && v == nv12_stride * nv12_rows, "NV12 plane1 offset exact");
    CHECK(find_attr(EGL_DMA_BUF_PLANE1_PITCH_EXT, &v) && v == nv12_stride, "NV12 plane1 pitch=1920");
    free(h_nv12);

    // 3. YV12 3-plane YUV
    int yv_s = 640, yv_h = 480, yv_cs = 320, yv_sz = yv_s * yv_h + 2 * yv_cs * (yv_h / 2);
    native_handle_t *h_yv12 = make_ohgb(88, 640, yv_h, yv_s, yv_sz, 29, 0);
    ANativeWindowBuffer b_yv12;
    stamp_anwb(&b_yv12, h_yv12);
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_yv12, NULL);
    CHECK(img == g_next_ret && g_blob_calls == 1, "YV12 translated ok");
    CHECK(find_attr(EGL_LINUX_DRM_FOURCC_EXT, &v) && v == FOURCC('Y','V','1','2'), "fourcc=YV12");
    CHECK(find_attr(EGL_DMA_BUF_PLANE2_OFFSET_EXT, &v) && v == yv_s * yv_h + yv_cs * (yv_h / 2), "YV12 plane2 offset");
    free(h_yv12);

    // 4. Non-ANDROID target forwarded untouched
    g_blob_calls = 0;
    EGLClientBuffer dummy_oh = (EGLClientBuffer)(uintptr_t)0xdead;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, 0x3493 /* EGL_NATIVE_BUFFER_OHOS */, dummy_oh, NULL);
    CHECK(img == g_next_ret && g_blob_calls == 1 && g_last_target == 0x3493 && g_last_buf == dummy_oh,
          "non-Android target forwarded unchanged");

    // 5. Negative controls (fail closed, blob NOT called)
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, (EGLContext)(uintptr_t)0x5, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_rgba, NULL);
    CHECK(img == EGL_NO_IMAGE_KHR && g_err == EGL_BAD_CONTEXT && g_blob_calls == 0, "non-null ctx -> EGL_BAD_CONTEXT");

    g_blob_calls = 0;
    ANativeWindowBuffer bad_magic;
    memset(&bad_magic, 0, sizeof(bad_magic));
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&bad_magic, NULL);
    CHECK(img == EGL_NO_IMAGE_KHR && g_err == EGL_BAD_PARAMETER && g_blob_calls == 0, "bad ANWB magic -> EGL_BAD_PARAMETER");

    native_handle_t *h_bad = make_ohgb(42, 64, 64, 256, 64 * 256, 12, 0);
    h_bad->data[1] = 0x11111111; // corrupt 'OHGB' magic
    ANativeWindowBuffer b_bad;
    stamp_anwb(&b_bad, h_bad);
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_bad, NULL);
    CHECK(img == EGL_NO_IMAGE_KHR && g_err == EGL_BAD_PARAMETER && g_blob_calls == 0, "corrupt OHGB magic -> EGL_BAD_PARAMETER");
    free(h_bad);

    native_handle_t *h_badfd = make_ohgb(-1, 64, 64, 256, 64 * 256, 12, 0);
    stamp_anwb(&b_bad, h_badfd);
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_bad, NULL);
    CHECK(img == EGL_NO_IMAGE_KHR && g_err == EGL_BAD_PARAMETER && g_blob_calls == 0, "negative fd -> EGL_BAD_PARAMETER");
    free(h_badfd);

    native_handle_t *h_badfmt = make_ohgb(9, 64, 64, 256, 64 * 256, 999, 0);
    stamp_anwb(&b_bad, h_badfmt);
    g_blob_calls = 0;
    img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID, (EGLClientBuffer)&b_bad, NULL);
    CHECK(img == EGL_NO_IMAGE_KHR && g_err == EGL_BAD_PARAMETER && g_blob_calls == 0, "unknown oh_format -> EGL_BAD_PARAMETER");
    free(h_badfmt);

    if (g_fails != 0) return 1;
    printf("FIX2_C_PASS\n");
    return 0;
}
"""
    )

    out_bin = work / "test_fix2"
    cmd = [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", str(inc), str(src_c), str(driver_c), "-o", str(out_bin)]
    # Enable ASan+UBSan when available on host
    san_cmd = [cc, "-std=c11", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
               "-Wall", "-Wextra", "-Werror", "-I", str(inc), str(src_c), str(driver_c), "-o", str(out_bin)]
    r = subprocess.run(san_cmd, capture_output=True, text=True)
    if r.returncode != 0:
        r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"Fix 2 compile failed:\n{r.stderr}")
    r = subprocess.run([str(out_bin)], capture_output=True, text=True)
    if r.returncode != 0 or "FIX2_C_PASS" not in r.stdout:
        raise AssertionError(f"Fix 2 run failed:\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")


def run_fix3_cpp_test(patch_src: str, work: Path) -> None:
    """Extract the added C++ block from installd_operator.short-android-bundle.cpp.patch and compile+test it."""
    cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        raise RuntimeError("C++ compiler required for Fix 3 host test")

    ap = APPLY_PATCHES.read_text()
    i1 = ap.find("installd_operator.cpp.patch")
    i2 = ap.find("installd_operator.short-android-bundle.cpp.patch")
    if i1 < 0 or i2 < 0 or i2 <= i1:
        raise AssertionError("apply_ohos_patches.sh must apply installd_operator.short-android-bundle.cpp.patch after installd_operator.cpp.patch")

    # Reconstruct IsValidBundleName body by applying patch lines to the stock size-check block
    added_lines = []
    for line in patch_src.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added_lines.append(line[1:])
        elif line.startswith(" ") and added_lines:
            # Stop after the closing brace of the size-check block
            if line.strip().startswith("char head ="):
                break
            added_lines.append(line[1:])
    body = "\n".join(added_lines)

    cpp = work / "test_fix3.cpp"
    cpp.write_text(
        f"""#include <cctype>
#include <cstdio>
#include <string>

namespace Constants {{
constexpr size_t MIN_BUNDLE_NAME = 7;
constexpr size_t MAX_BUNDLE_NAME = 128;
}}
#define BMS_TAG_INSTALLD 0
#define LOG_NOFUNC_E(tag, ...) ((void)0)

static bool IsFileNameValid(const std::string &name) {{
    if (name.find("..") != std::string::npos) return false;
    if (name.find('/') != std::string::npos || name.find('\\\\') != std::string::npos) return false;
    return true;
}}

static bool IsValidBundleName(const std::string &bundleName) {{
    if (bundleName.empty() || !IsFileNameValid(bundleName)) {{
        return false;
    }}
    std::string tempBundleName = bundleName;
    {body}
    char head = tempBundleName.at(0);
    if (!isalpha(static_cast<unsigned char>(head))) {{
        return false;
    }}
    for (const auto &c : tempBundleName) {{
        if (!isalnum(static_cast<unsigned char>(c)) && (c != '.') && (c != '_')) {{
            return false;
        }}
    }}
    return true;
}}

int main() {{
    const char *good[] = {{
        "sg.omi", "a.b", "de.db", "tv.vk", "com.x", "a._1",
        "com.google.android.gms", "us.zoom.videomeetings",
    }};
    for (const char *s : good) {{
        if (!IsValidBundleName(s)) {{
            fprintf(stderr, "FAIL: expected VALID for %s\\n", s);
            return 1;
        }}
    }}
    const char *bad[] = {{
        "", "a", "ab", "abc", "abcdef",
        ".a.b", "a.b.", "a..b", "1a.b", "a.1b",
        "../a", "a/b", "sg.o-i", "a.", ".a", "_a.b",
    }};
    for (const char *s : bad) {{
        if (IsValidBundleName(s)) {{
            fprintf(stderr, "FAIL: expected INVALID for %s\\n", s);
            return 1;
        }}
    }}
    std::string max_ok = "com." + std::string(124, 'a');
    std::string over = "com." + std::string(125, 'a');
    if (!IsValidBundleName(max_ok) || IsValidBundleName(over)) {{
        fprintf(stderr, "FAIL: max length boundary check failed\\n");
        return 1;
    }}
    printf("FIX3_CPP_PASS\\n");
    return 0;
}}
"""
    )
    out_bin = work / "test_fix3"
    r = subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(out_bin)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"Fix 3 compile failed:\n{r.stderr}")
    r = subprocess.run([str(out_bin)], capture_output=True, text=True)
    if r.returncode != 0 or "FIX3_CPP_PASS" not in r.stdout:
        raise AssertionError(f"Fix 3 run failed:\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")


def run_all(app_sched_src: str, glue_image_src: str, installd_patch_src: str) -> None:
    with tempfile.TemporaryDirectory(prefix="host_r5e_") as td:
        work = Path(td)
        run_fix1_java_test(app_sched_src, work)
        check_glue_wiring()
        run_fix2_c_test(glue_image_src, work)
        run_fix3_cpp_test(installd_patch_src, work)


def run_mutations() -> None:
    app_orig = APP_SCHED.read_text()
    img_orig = GLUE_IMAGE.read_text()
    pat_orig = INSTALLD_PATCH.read_text()

    mutations = [
        (
            "fix1_reintroduce_dead_new_task_guard",
            "app",
            "intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK\n                            | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);",
            "if ((intent.getFlags() & Intent.FLAG_ACTIVITY_NEW_TASK) == 0) { intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED); }",
        ),
        (
            "fix1_drop_reset_task_flag",
            "app",
            "| Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);",
            ");",
        ),
        (
            "fix2_bypass_android_native_buffer_intercept",
            "img",
            "if (target != EGL_NATIVE_BUFFER_ANDROID) {",
            "if (1 || target != EGL_NATIVE_BUFFER_ANDROID) {",
        ),
        (
            "fix2_keep_preserved_attr_on_dmabuf",
            "img",
            "if (k == EGL_IMAGE_PRESERVED_KHR) {",
            "if (k == EGL_IMAGE_PRESERVED_KHR) { attribs[n++] = k; attribs[n++] = v; }",
        ),
        (
            "fix2_drop_yuv_plane1",
            "img",
            "if (planes >= 2) {",
            "if (0 && planes >= 2) {",
        ),
        (
            "fix2_skip_ohgb_magic_check",
            "img",
            "if (ints[OHGB_INT_MAGIC] != OHGB_HANDLE_MAGIC ||",
            "if (0 && ints[OHGB_INT_MAGIC] != OHGB_HANDLE_MAGIC ||",
        ),
        (
            "fix2_allow_non_null_ctx",
            "img",
            "if (ctx != EGL_NO_CONTEXT) {",
            "if (0 && ctx != EGL_NO_CONTEXT) {",
        ),
        (
            "fix3_revert_short_pkg_floor",
            "pat",
            "+    constexpr size_t kMinAndroidBundleName = 3;",
            "+    constexpr size_t kMinAndroidBundleName = 7;",
        ),
        (
            "fix3_allow_single_word_no_dot",
            "pat",
            "+            if (dotCount == 0) {",
            "+            if (0 && dotCount == 0) {",
        ),
        (
            "fix3_allow_digit_segment_head",
            "pat",
            "+                        (segStart > 0 && !isalpha(segHead) && segHead != '_')) {",
            "+                        (0 && segStart > 0 && !isalpha(segHead) && segHead != '_')) {",
        ),
    ]

    killed = 0
    for name, target, before, after in mutations:
        a, g, p = app_orig, img_orig, pat_orig
        if target == "app":
            assert before in a, f"mutation anchor missing: {name}"
            a = a.replace(before, after, 1)
        elif target == "img":
            assert before in g, f"mutation anchor missing: {name}"
            g = g.replace(before, after, 1)
        else:
            assert before in p, f"mutation anchor missing: {name}"
            p = p.replace(before, after, 1)
        try:
            run_all(a, g, p)
        except AssertionError:
            killed += 1
            print(f"KILLED {name}")
        else:
            raise AssertionError(f"SURVIVED mutation: {name}")
    print(f"MUTATIONS: {killed}/{len(mutations)} KILLED")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    run_all(APP_SCHED.read_text(), GLUE_IMAGE.read_text(), INSTALLD_PATCH.read_text())
    print("host_r5e_zoom_eglimage_installd_test: ALL 3 FIXES PASS")
    if args.selftest_mutations:
        run_mutations()


if __name__ == "__main__":
    main()
