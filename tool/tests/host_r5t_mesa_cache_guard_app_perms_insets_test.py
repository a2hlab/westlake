#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers src/framework/gpu-mali/egl-glue/glue_mesa_cache_guard.h
# host-suite: covers src/framework/gpu-mali/egl-glue/glue_display.c
# host-suite: covers src/framework/app-bridge/package-manager/java/AppDefinedPermissionPolicy.java
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java
# host-suite: covers src/framework/app-bridge/window/java/WindowSessionAdapter.java
# host-suite: covers src/framework/app-bridge/window/java/WindowManagerAdapter.java
"""Host + mutation test suite for Round r5t fundamental platform fixes:
  1. Native EGL glue (glue_mesa_cache_guard.h + glue_display.c): protect
     MESA_SHADER_CACHE_DIR against OHOS libEGL_mesa.so:eglGetDisplay clobbering
     it to /data/storage/el2/base/cache/ with overwrite=1.
  2. App-defined install-time normal & signature permissions
     (AppDefinedPermissionPolicy.java + AndroidPackageResolver.definedPermissionLevels
      + PackageManagerAdapter.checkPermission / checkPermissionWithUid), with zero
     P27 weakening (framework/OH-mapped/dangerous/internal/spoofed perms denied).
  3. WindowManagerAdapter.getWindowInsets() null-token default-display fallback
     via WindowSessionAdapter.activeMainSessionId() (preserving strict resolution
     for non-null tokens and non-default displays).

Run: python3 tool/tests/host_r5t_mesa_cache_guard_app_perms_insets_test.py [--selftest-mutations]
"""
import argparse
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GUARD_H = "src/framework/gpu-mali/egl-glue/glue_mesa_cache_guard.h"
GLUE_DISP = "src/framework/gpu-mali/egl-glue/glue_display.c"
POLICY_JAVA = "src/framework/app-bridge/package-manager/java/AppDefinedPermissionPolicy.java"
APR_JAVA = "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
PMA_JAVA = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
WSA_JAVA = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"
WMA_JAVA = "src/framework/app-bridge/window/java/WindowManagerAdapter.java"

C_DRIVER = r'''
#define _GNU_SOURCE 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glue_mesa_cache_guard.h"

static int g_checks = 0;
static int g_fails = 0;

#define CHECK(cond, marker) do {                                  \
    g_checks++;                                                   \
    if (!(cond)) {                                                \
        g_fails++;                                                \
        fprintf(stderr, "FAIL %s (line %d)\n", marker, __LINE__); \
    }                                                             \
} while (0)

struct fake_env {
    int set_present;
    char val[1024];
    int setenv_calls;
    int last_overwrite;
    int fail_setenv;
    int log_calls;
    char last_log[256];
};

static struct fake_env g_env;

static void reset_env(const char *initial)
{
    memset(&g_env, 0, sizeof(g_env));
    g_env.last_overwrite = -1;
    if (initial != NULL) {
        g_env.set_present = 1;
        snprintf(g_env.val, sizeof(g_env.val), "%s", initial);
    }
}

static char *fake_getenv(const char *name)
{
    if (strcmp(name, "MESA_SHADER_CACHE_DIR") != 0 || !g_env.set_present) {
        return NULL;
    }
    return g_env.val;
}

static int fake_setenv(const char *name, const char *value, int overwrite)
{
    g_env.setenv_calls++;
    g_env.last_overwrite = overwrite;
    if (g_env.fail_setenv) {
        return -1;
    }
    if (strcmp(name, "MESA_SHADER_CACHE_DIR") == 0) {
        if (overwrite || !g_env.set_present) {
            g_env.set_present = 1;
            snprintf(g_env.val, sizeof(g_env.val), "%s", value);
        }
    }
    return 0;
}

static void fake_log(const char *msg)
{
    g_env.log_calls++;
    if (msg != NULL) {
        snprintf(g_env.last_log, sizeof(g_env.last_log), "%s", msg);
    }
}

int main(void)
{
    struct glue_mesa_cache_ops ops = {
        .getenv_fn = fake_getenv,
        .setenv_fn = fake_setenv,
        .log_fn = fake_log,
    };
    struct glue_mesa_cache_saved saved;
    const char *app_dir = "/data/app/el2/100/base/com.google.android.youtube/cache";
    int rc;

    /* 1. Driver clobbers to /data/storage/el2/base/cache/ -> restored with overwrite=1 */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1 && saved.active == 1, "c-save-valid");
    snprintf(g_env.val, sizeof(g_env.val), "/data/storage/el2/base/cache/");
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 1, "c-restore-clobber-slash");
    CHECK(strcmp(g_env.val, app_dir) == 0, "c-restore-value-exact");
    CHECK(g_env.setenv_calls == 1 && g_env.last_overwrite == 1, "c-restore-overwrite-1");
    CHECK(g_env.log_calls == 1 && strstr(g_env.last_log, "MESA_SHADER_CACHE_DIR") != NULL, "c-restore-logged");

    /* 2. Driver clobbers to /data/storage/el2/base/cache (no trailing slash) -> restored */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-save-noslash");
    snprintf(g_env.val, sizeof(g_env.val), "/data/storage/el2/base/cache");
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 1 && strcmp(g_env.val, app_dir) == 0, "c-restore-clobber-noslash");

    /* 3. Driver clears env (NULL) -> restored */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-save-cleared");
    g_env.set_present = 0;
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 1 && g_env.set_present == 1 && strcmp(g_env.val, app_dir) == 0, "c-restore-cleared");

    /* 4. Non-Mesa driver leaves env unchanged (DAYU600 Mali) -> strict no-op */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-save-mali");
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 0 && g_env.setenv_calls == 0 && g_env.log_calls == 0, "c-mali-noop");

    /* 5. Driver sets another non-clobber custom dir -> untouched */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-save-custom");
    snprintf(g_env.val, sizeof(g_env.val), "/data/app/el2/100/base/other/cache");
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 0 && g_env.setenv_calls == 0 &&
          strcmp(g_env.val, "/data/app/el2/100/base/other/cache") == 0, "c-nonclobber-preserved");

    /* 6. Invalid initial values rejected (unset, empty, relative, root, traversal, OHOS clobber) */
    reset_env(NULL);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0 && saved.active == 0, "c-reject-unset");
    reset_env("");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-empty");
    reset_env("relative/cache");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-relative");
    reset_env("/");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-root");
    reset_env("/data/app/../etc");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-traversal");
    reset_env("/data/storage/el2/base/cache/");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-clobber-input");
    reset_env("/data/storage/el2/base/cache");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 0, "c-reject-clobber-noslash-input");
    /* Legitimate directory name containing '..' inside a component like "a..b" is allowed */
    reset_env("/data/app/el2/100/base/com.foo..bar/cache");
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-allow-nonsegment-dots");

    /* 7. setenv failure returns 0 and suppresses log */
    reset_env(app_dir);
    CHECK(glue_mesa_cache_save_with_ops(&ops, &saved) == 1, "c-save-failenv");
    snprintf(g_env.val, sizeof(g_env.val), "/data/storage/el2/base/cache/");
    g_env.fail_setenv = 1;
    rc = glue_mesa_cache_restore_with_ops(&ops, &saved);
    CHECK(rc == 0 && g_env.log_calls == 0, "c-setenv-fail-no-log");

    /* 8. NULL safety and POSIX wrapper end-to-end */
    CHECK(glue_mesa_cache_save_with_ops(NULL, &saved) == 0, "c-null-ops-save");
    CHECK(glue_mesa_cache_save_with_ops(&ops, NULL) == 0, "c-null-saved");
    CHECK(glue_mesa_cache_restore_with_ops(NULL, &saved) == 0, "c-null-ops-restore");
    CHECK(glue_mesa_cache_restore_with_ops(&ops, NULL) == 0, "c-null-saved-restore");

    setenv("MESA_SHADER_CACHE_DIR", app_dir, 1);
    CHECK(glue_mesa_cache_save(&saved) == 1, "c-posix-save");
    setenv("MESA_SHADER_CACHE_DIR", "/data/storage/el2/base/cache/", 1);
    CHECK(glue_mesa_cache_restore(&saved, fake_log) == 1, "c-posix-restore");
    CHECK(strcmp(getenv("MESA_SHADER_CACHE_DIR"), app_dir) == 0, "c-posix-restored-val");

    printf("C_CHECKS passed=%d failed=%d\n", g_checks - g_fails, g_fails);
    return g_fails ? 1 : 0;
}
'''

JAVA_PERMS_TEST = r'''
package adapter.packagemanager;

import android.content.pm.PackageParser;
import java.util.*;

public final class R5tAppPermsTest {
    static final int NORMAL = 0;
    static final int DANGEROUS = 1;
    static final int SIGNATURE = 2;
    static final int SIGNATURE_OR_SYSTEM = 3;
    static final int INTERNAL = 4;
    static final int FLAG_PRIVILEGED = 0x10;

    static int passed = 0;
    static void check(boolean ok, String marker) {
        if (!ok) throw new AssertionError(marker);
        passed++;
    }

    static class FakeHost implements AppDefinedPermissionPolicy.Host {
        Map<String, Integer> fw = new HashMap<>();
        Set<String> ohMapped = new HashSet<>();
        Map<String, List<String>> req = new HashMap<>();
        Map<String, Map<String, Integer>> defs = new HashMap<>();
        Set<String> sigPairs = new HashSet<>();
        Map<String, String[]> siblings = new HashMap<>();

        void matchSig(String a, String b) {
            sigPairs.add(a + ":" + b);
            sigPairs.add(b + ":" + a);
        }

        public Map<String, Integer> frameworkPermissionLevels() { return fw; }
        public boolean hasOhCounterpart(String p) { return ohMapped.contains(p); }
        public List<String> requestedPermissions(String pkg) { return req.get(pkg); }
        public Map<String, Integer> definedPermissionLevels(String pkg) { return defs.get(pkg); }
        public boolean signaturesMatch(String a, String b) { return sigPairs.contains(a + ":" + b); }
        public String[] siblingPackages(String pkg) { return siblings.get(pkg); }
    }

    static PackageParser.Permission mkPerm(String name, int level, boolean tree) {
        PackageParser.Permission p = new PackageParser.Permission();
        p.info.name = name;
        p.info.protectionLevel = level;
        p.tree = tree;
        return p;
    }

    public static void main(String[] args) {
        FakeHost h = new FakeHost();
        h.fw.put("android.permission.INTERNET", NORMAL);
        h.fw.put("android.permission.CAMERA", DANGEROUS);
        h.fw.put("android.permission.PACKAGE_USAGE_STATS", SIGNATURE | FLAG_PRIVILEGED);
        h.fw.put("android.permission.DUMP", SIGNATURE);
        h.fw.put("custom.fw.NON_ANDROID_PREFIX_FW_PERM", SIGNATURE);
        h.ohMapped.add("android.permission.CAMERA");
        h.ohMapped.add("com.vendor.OH_MAPPED_CUSTOM");

        String GMS = "com.google.android.gms";
        String GSF = "com.google.android.gsf";
        String YT = "com.google.android.youtube";
        String KLOOK = "com.klook";
        String EVIL = "com.evil.spoof";
        String SIB_A = "com.vendor.a";
        String SIB_B = "com.vendor.b";
        String SIB_C = "com.vendor.untrusted";

        Map<String, Integer> gmsDefs = new HashMap<>();
        gmsDefs.put("com.google.android.c2dm.permission.SEND", SIGNATURE_OR_SYSTEM);
        gmsDefs.put("com.google.android.c2dm.permission.RECEIVE", NORMAL);
        gmsDefs.put("com.google.android.providers.gsf.permission.READ_GSERVICES", NORMAL);
        gmsDefs.put("com.google.android.providers.gsf.permission.WRITE_GSERVICES", SIGNATURE);
        gmsDefs.put("com.google.android.gms.permission.AD_ID", NORMAL);
        h.defs.put(GMS, gmsDefs);

        Map<String, Integer> gsfDefs = new HashMap<>();
        gsfDefs.put("com.google.android.c2dm.permission.SEND", SIGNATURE_OR_SYSTEM);
        gsfDefs.put("com.google.android.c2dm.permission.RECEIVE", NORMAL);
        gsfDefs.put("com.google.android.providers.gsf.permission.READ_GSERVICES", NORMAL);
        gsfDefs.put("com.google.android.providers.gsf.permission.WRITE_GSERVICES", SIGNATURE);
        h.defs.put(GSF, gsfDefs);

        Map<String, Integer> klookDefs = new HashMap<>();
        klookDefs.put(KLOOK + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION", SIGNATURE);
        klookDefs.put(KLOOK + ".CUSTOM_NORMAL", NORMAL);
        klookDefs.put(KLOOK + ".CUSTOM_DANGEROUS", DANGEROUS);
        klookDefs.put(KLOOK + ".CUSTOM_INTERNAL", INTERNAL);
        h.defs.put(KLOOK, klookDefs);

        // Evil app attempts to spoof c2dm.SEND, CAMERA, and custom.fw.* as NORMAL!
        Map<String, Integer> evilDefs = new HashMap<>();
        evilDefs.put("com.google.android.c2dm.permission.SEND", NORMAL);
        evilDefs.put("android.permission.CAMERA", NORMAL);
        evilDefs.put("android.permission.UNLISTED_AOSP_PERM", NORMAL);
        evilDefs.put("com.android.permission.INTERNAL_PRIV", NORMAL);
        evilDefs.put("custom.fw.NON_ANDROID_PREFIX_FW_PERM", NORMAL);
        evilDefs.put("com.vendor.OH_MAPPED_CUSTOM", NORMAL);
        h.defs.put(EVIL, evilDefs);

        Map<String, Integer> sibADefs = new HashMap<>();
        sibADefs.put("com.vendor.SIBLING_SIG", SIGNATURE);
        sibADefs.put("com.vendor.SIBLING_NORMAL", NORMAL);
        h.defs.put(SIB_A, sibADefs);
        h.siblings.put(SIB_B, new String[] { SIB_A, SIB_B });
        h.siblings.put(SIB_C, new String[] { SIB_A, SIB_C });
        h.matchSig(SIB_A, SIB_B);

        h.req.put(GMS, Arrays.asList(
                "com.google.android.c2dm.permission.SEND",
                "com.google.android.providers.gsf.permission.WRITE_GSERVICES"));
        h.req.put(GSF, Arrays.asList(
                "com.google.android.c2dm.permission.SEND",
                "com.google.android.providers.gsf.permission.WRITE_GSERVICES"));
        h.req.put(YT, Arrays.asList(
                "com.google.android.providers.gsf.permission.READ_GSERVICES",
                "com.google.android.c2dm.permission.RECEIVE",
                "com.google.android.gms.permission.AD_ID",
                "com.google.android.providers.gsf.permission.WRITE_GSERVICES",
                "com.google.android.c2dm.permission.SEND"));
        h.req.put(KLOOK, Arrays.asList(
                KLOOK + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
                KLOOK + ".CUSTOM_NORMAL",
                KLOOK + ".CUSTOM_DANGEROUS",
                KLOOK + ".CUSTOM_INTERNAL",
                KLOOK + ".UNDEFINED"));
        h.req.put(EVIL, Arrays.asList(
                "com.google.android.c2dm.permission.SEND",
                "android.permission.CAMERA",
                "android.permission.UNLISTED_AOSP_PERM",
                "com.android.permission.INTERNAL_PRIV",
                "custom.fw.NON_ANDROID_PREFIX_FW_PERM",
                "com.vendor.OH_MAPPED_CUSTOM",
                KLOOK + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"));
        h.req.put(SIB_B, Arrays.asList("com.vendor.SIBLING_SIG", "com.vendor.SIBLING_NORMAL"));
        h.req.put(SIB_C, Arrays.asList("com.vendor.SIBLING_SIG", "com.vendor.SIBLING_NORMAL"));

        AppDefinedPermissionPolicy pol = new AppDefinedPermissionPolicy(h);

        // Positive cases
        check(pol.grantsToPackage("com.google.android.c2dm.permission.SEND", GMS), "gms-c2dm-send");
        check(pol.grantsToPackage("com.google.android.c2dm.permission.SEND", GSF), "gsf-c2dm-send");
        check(pol.grantsToPackage("com.google.android.providers.gsf.permission.WRITE_GSERVICES", GMS), "gms-write-gservices");
        check(pol.grantsToPackage("com.google.android.providers.gsf.permission.READ_GSERVICES", YT), "yt-read-gservices");
        check(pol.grantsToPackage("com.google.android.c2dm.permission.RECEIVE", YT), "yt-c2dm-receive");
        check(pol.grantsToPackage("com.google.android.gms.permission.AD_ID", YT), "yt-ad-id");
        check(pol.grantsToPackage(KLOOK + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION", KLOOK), "klook-androidx-sig");
        check(pol.grantsToPackage(KLOOK + ".CUSTOM_NORMAL", KLOOK), "klook-custom-normal");
        check(pol.grantsToPackage("com.vendor.SIBLING_SIG", SIB_B), "sibling-sig-match");
        check(pol.grantsToPackage("com.vendor.SIBLING_NORMAL", SIB_B), "sibling-normal");

        // Negative / P27 security cases
        check(!pol.grantsToPackage("com.google.android.c2dm.permission.SEND", YT), "yt-c2dm-send-denied");
        check(!pol.grantsToPackage("com.google.android.c2dm.permission.SEND", EVIL), "evil-c2dm-spoof-denied");
        check(!pol.grantsToPackage("com.google.android.providers.gsf.permission.WRITE_GSERVICES", YT), "yt-write-gservices-denied");
        check(!pol.grantsToPackage("com.google.android.providers.gsf.permission.READ_GSERVICES", KLOOK), "unrequested-denied");
        check(!pol.grantsToPackage(KLOOK + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION", EVIL), "foreign-androidx-sig-denied");
        check(!pol.grantsToPackage(KLOOK + ".CUSTOM_DANGEROUS", KLOOK), "custom-dangerous-denied");
        check(!pol.grantsToPackage(KLOOK + ".CUSTOM_INTERNAL", KLOOK), "custom-internal-denied");
        check(!pol.grantsToPackage(KLOOK + ".UNDEFINED", KLOOK), "undefined-denied");
        check(!pol.grantsToPackage("com.vendor.SIBLING_SIG", SIB_C), "sibling-sig-mismatch-denied");
        check(!pol.grantsToPackage("android.permission.CAMERA", EVIL), "android-ns-spoof-denied");
        check(!pol.grantsToPackage("android.permission.UNLISTED_AOSP_PERM", EVIL), "unlisted-android-ns-denied");
        check(!pol.grantsToPackage("com.android.permission.INTERNAL_PRIV", EVIL), "com-android-ns-denied");
        check(!pol.grantsToPackage("custom.fw.NON_ANDROID_PREFIX_FW_PERM", EVIL), "fw-table-spoof-denied");
        check(!pol.grantsToPackage("com.vendor.OH_MAPPED_CUSTOM", EVIL), "oh-mapped-denied");
        check(!pol.grantsToPackage(null, KLOOK) && !pol.grantsToPackage("", KLOOK), "null-empty-perm-denied");
        check(!pol.grantsToPackage(KLOOK + ".CUSTOM_NORMAL", null) && !pol.grantsToPackage(KLOOK + ".CUSTOM_NORMAL", ""), "null-empty-pkg-denied");

        // Fail closed when framework-res map is empty (cannot distinguish framework perms!)
        FakeHost emptyFw = new FakeHost();
        emptyFw.defs.put(KLOOK, klookDefs);
        emptyFw.req.put(KLOOK, h.req.get(KLOOK));
        AppDefinedPermissionPolicy emptyPol = new AppDefinedPermissionPolicy(emptyFw);
        check(!emptyPol.grantsToPackage(KLOOK + ".CUSTOM_NORMAL", KLOOK), "empty-fw-fail-closed");

        // Google prefix spoofing even if GMS/GSF are absent from host defs!
        FakeHost noGms = new FakeHost();
        noGms.fw.putAll(h.fw);
        noGms.defs.put(EVIL, evilDefs);
        noGms.req.put(EVIL, h.req.get(EVIL));
        AppDefinedPermissionPolicy noGmsPol = new AppDefinedPermissionPolicy(noGms);
        check(!noGmsPol.grantsToPackage("com.google.android.c2dm.permission.SEND", EVIL), "evil-c2dm-no-gms-denied");

        // Strict mergeDefinition in all orders
        Map<String, Integer> m = new HashMap<>();
        AppDefinedPermissionPolicy.mergeDefinition(m, "A", NORMAL);
        AppDefinedPermissionPolicy.mergeDefinition(m, "A", SIGNATURE);
        AppDefinedPermissionPolicy.mergeDefinition(m, "B", SIGNATURE);
        AppDefinedPermissionPolicy.mergeDefinition(m, "B", NORMAL);
        AppDefinedPermissionPolicy.mergeDefinition(m, "C", SIGNATURE);
        AppDefinedPermissionPolicy.mergeDefinition(m, "C", DANGEROUS);
        AppDefinedPermissionPolicy.mergeDefinition(m, "D", DANGEROUS);
        AppDefinedPermissionPolicy.mergeDefinition(m, "D", SIGNATURE);
        AppDefinedPermissionPolicy.mergeDefinition(m, "E", NORMAL);
        AppDefinedPermissionPolicy.mergeDefinition(m, "E", INTERNAL);
        check(m.get("A") == SIGNATURE && m.get("B") == SIGNATURE
                && m.get("C") == DANGEROUS && m.get("D") == DANGEROUS
                && m.get("E") == INTERNAL, "merge-strict-order");

        // Real AndroidPackageResolver.definedPermissionLevels: skips tree entries & merges strictly
        PackageParser.Package p = new PackageParser.Package();
        p.packageName = "com.test.app";
        p.permissions.add(mkPerm("com.test.TREE_ONLY", NORMAL, true));
        p.permissions.add(mkPerm("com.test.DUP", NORMAL, false));
        p.permissions.add(mkPerm("com.test.DUP", SIGNATURE, false));
        p.permissions.add(mkPerm("com.test.OK_NORMAL", NORMAL, false));
        ResolverFixture.PARSED.put("com.test.app", p);
        Map<String, Integer> got = ResolverFixture.definedPermissionLevels("com.test.app");
        check(got != null && !got.containsKey("com.test.TREE_ONLY"), "resolver-skips-tree");
        check(Integer.valueOf(SIGNATURE).equals(got.get("com.test.DUP")), "resolver-strict-merge");
        check(Integer.valueOf(NORMAL).equals(got.get("com.test.OK_NORMAL")), "resolver-ok-normal");
        check(ResolverFixture.definedPermissionLevels("com.absent") == null, "resolver-absent-null");

        System.out.println("JAVA_PERMS passed=" + passed + " failed=0");
    }
}
'''

JAVA_INSETS_TEST = r'''
package adapter.window;

import android.os.IBinder;
import android.view.Display;
import android.view.InsetsState;
import android.view.WindowManager;

public final class R5tInsetsTest {
    static int passed = 0;
    static void check(boolean ok, String marker) {
        if (!ok) throw new AssertionError(marker);
        passed++;
    }

    public static void main(String[] args) throws Exception {
        WindowSessionAdapter wsa = new WindowSessionAdapter();
        WindowSessionAdapter.setFixtureInstance(wsa);
        WindowManagerAdapter wma = new WindowManagerAdapter();

        // 1. No windows yet -> null token leaves outInsetsState untouched (sources=0)
        InsetsState st0 = new InsetsState();
        wma.getWindowInsets(Display.DEFAULT_DISPLAY, null, st0);
        check(st0.sourceSize() == 0, "insets-empty-no-windows");

        // 2. Only a dialog (TYPE_APPLICATION = 2) -> null token falls back to dialog session
        IBinder dlgWin = new IBinder("dlgWin");
        IBinder actTok = new IBinder("actTok");
        wsa.addFixtureWindow(dlgWin, 77, WindowManager.LayoutParams.TYPE_APPLICATION, actTok);
        InsetsState stDlg = new InsetsState();
        wma.getWindowInsets(Display.DEFAULT_DISPLAY, null, stDlg);
        check(stDlg.sourceSize() == 2 && stDlg.fromSession == 77, "insets-null-fallback-dialog");

        // 3. Main app window (TYPE_BASE_APPLICATION = 1) added -> null token prefers main window
        IBinder mainWin = new IBinder("mainWin");
        wsa.addFixtureWindow(mainWin, 88, WindowManager.LayoutParams.TYPE_BASE_APPLICATION, actTok);
        InsetsState stMain = new InsetsState();
        wma.getWindowInsets(Display.DEFAULT_DISPLAY, null, stMain);
        check(stMain.sourceSize() == 2 && stMain.fromSession == 88, "insets-null-prefers-main");

        // 4. Explicit known non-null token resolves its exact window (dialog 77, NOT main 88)
        InsetsState stExact = new InsetsState();
        wma.getWindowInsets(Display.DEFAULT_DISPLAY, dlgWin, stExact);
        check(stExact.sourceSize() == 2 && stExact.fromSession == 77, "insets-explicit-known-token");

        // 5. Explicit UNKNOWN non-null token MUST NOT fall back to activeMainSessionId()
        InsetsState stUnknown = new InsetsState();
        wma.getWindowInsets(Display.DEFAULT_DISPLAY, new IBinder("unknown"), stUnknown);
        check(stUnknown.sourceSize() == 0 && stUnknown.fromSession == -1, "insets-explicit-unknown-not-fallback");

        // 6. Non-default display with null token MUST NOT borrow default display's main window
        InsetsState stSecDisplay = new InsetsState();
        wma.getWindowInsets(2, null, stSecDisplay);
        check(stSecDisplay.sourceSize() == 0 && stSecDisplay.fromSession == -1, "insets-nondefault-display-denied");

        System.out.println("JAVA_INSETS passed=" + passed + " failed=0");
    }
}
'''


def extract_method(src: str, sig: str) -> str:
    start = src.index(sig)
    brace = src.index("{", start)
    depth = 0
    for end in range(brace, len(src)):
        c = src[end]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start:end + 1] + "\n"
    raise ValueError("unterminated method: " + sig)


def pick_cc():
    san = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    cands = [shutil.which(n) for n in ("gcc", "clang", "cc")]
    cands = [c for c in cands if c]
    if not cands:
        raise RuntimeError("no C compiler found")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "probe.c"
        p.write_text("int main(void){return 0;}\n")
        for cc in cands:
            exe = Path(td) / "probe"
            r = subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror"] + san + [str(p), "-o", str(exe)],
                               capture_output=True, text=True)
            if r.returncode == 0 and subprocess.run([str(exe)], capture_output=True).returncode == 0:
                return cc, san
    return cands[0], []


def verify_static_wiring(texts):
    fails = []
    gd = texts[GLUE_DISP]
    if '#include "glue_mesa_cache_guard.h"' not in gd:
        fails.append("wire-glue-include")
    for fn_name, sig in (
        ("eglGetDisplay", "EGLAPI EGLDisplay EGLAPIENTRY eglGetDisplay("),
        ("glue_platform_display", "static EGLDisplay glue_platform_display("),
    ):
        body = extract_method(gd, sig)
        i_save = body.find("glue_mesa_cache_save(&cache_saved);")
        i_call = body.find("g_mali_slots[GLUE_SLOT_eglGetDisplay]")
        i_rest = body.find("glue_mesa_cache_restore(&cache_saved, glue_mesa_cache_log)")
        if not (0 <= i_save < i_call < i_rest):
            fails.append(f"wire-{fn_name}-order")

    pma = texts[PMA_JAVA]
    for fn_name, sig in (
        ("checkPermission", "    public int checkPermission(String permName, String pkgName, int userId)"),
        ("checkPermissionWithUid", "    private int checkPermissionWithUid(String permName, String pkgName, int userId, int knownUid)"),
    ):
        body = extract_method(pma, sig)
        i_norm = body.find("PERMISSION_GRANTED")
        i_null = body.find("if (permName == null)")
        i_app = body.find("if (appDefinedPermissionGrantedFor(permName, pkgName))")
        i_map = body.find("PermissionMapper.mapToOHAll(permName)")
        if not (0 <= i_norm < i_null < i_app < i_map):
            fails.append(f"wire-pma-{fn_name}-order")
    helper = extract_method(pma, "    private boolean appDefinedPermissionGrantedFor(String perm, String pkg)")
    if "appDefinedPermissions().grantsToPackage(perm, pkg)" not in helper or "catch (Throwable t)" not in helper:
        fails.append("wire-pma-helper-guard")
    return fails


def run_all(cc, san_flags, jdk, texts):
    fails = verify_static_wiring(texts)
    with tempfile.TemporaryDirectory(prefix="r5t-") as tmp:
        td = Path(tmp)
        # 1. C11 host test of glue_mesa_cache_guard.h
        (td / "glue_mesa_cache_guard.h").write_text(texts[GUARD_H])
        (td / "driver.c").write_text(C_DRIVER)
        exe = td / "driver"
        rc = subprocess.run(
            [cc, "-std=c11", "-Wall", "-Wextra", "-Werror"] + san_flags
            + ["-I", str(td), str(td / "driver.c"), "-o", str(exe)],
            capture_output=True, text=True, timeout=60,
        )
        if rc.returncode != 0:
            fails.append("c-compile:" + rc.stderr[-400:])
        else:
            rr = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            if rr.returncode != 0:
                fails.append("c-run:" + (rr.stderr or rr.stdout).strip())

        # 2. Java test of AppDefinedPermissionPolicy + AndroidPackageResolver.definedPermissionLevels
        src = td / "jsrc"
        (src / "android/content/pm").mkdir(parents=True)
        (src / "adapter/packagemanager").mkdir(parents=True)
        (src / "android/content/pm/PermissionInfo.java").write_text(
            "package android.content.pm;\n"
            "public class PermissionInfo { public String name; public int protectionLevel; }\n"
        )
        (src / "android/content/pm/PackageParser.java").write_text(
            "package android.content.pm;\n"
            "import java.util.*;\n"
            "public class PackageParser {\n"
            "    public static final class Permission {\n"
            "        public final PermissionInfo info = new PermissionInfo();\n"
            "        public boolean tree;\n"
            "    }\n"
            "    public static final class Package {\n"
            "        public String packageName;\n"
            "        public final ArrayList<Permission> permissions = new ArrayList<>();\n"
            "    }\n"
            "}\n"
        )
        (src / "adapter/packagemanager/AppDefinedPermissionPolicy.java").write_text(texts[POLICY_JAVA])
        def_method = extract_method(texts[APR_JAVA], "    public static java.util.Map<String, Integer> definedPermissionLevels(String pkgName)")
        (src / "adapter/packagemanager/ResolverFixture.java").write_text(
            "package adapter.packagemanager;\n"
            "import android.content.pm.PackageParser;\n"
            "import java.util.*;\n"
            "public final class ResolverFixture {\n"
            "    static final Map<String, PackageParser.Package> PARSED = new HashMap<>();\n"
            "    private static PackageParser.Package getParsedPackage(String pkg) { return PARSED.get(pkg); }\n"
            + def_method +
            "}\n"
        )
        (src / "adapter/packagemanager/R5tAppPermsTest.java").write_text(JAVA_PERMS_TEST)

        # 3. Java test of WindowSessionAdapter.activeMainSessionId + WindowManagerAdapter.getWindowInsets
        (src / "android/os").mkdir(parents=True)
        (src / "android/view").mkdir(parents=True)
        (src / "adapter/core").mkdir(parents=True)
        (src / "adapter/window").mkdir(parents=True)
        (src / "android/os/IBinder.java").write_text(
            "package android.os; public class IBinder { public final String id; public IBinder(String id){this.id=id;} }\n"
        )
        (src / "android/os/RemoteException.java").write_text(
            "package android.os; public class RemoteException extends Exception {}\n"
        )
        (src / "android/view/Display.java").write_text(
            "package android.view; public class Display { public static final int DEFAULT_DISPLAY = 0; }\n"
        )
        (src / "android/view/InsetsState.java").write_text(
            "package android.view;\n"
            "public class InsetsState {\n"
            "    public int fromSession = -1;\n"
            "    private int sources = 0;\n"
            "    public void set(InsetsState o) { this.fromSession = o.fromSession; this.sources = o.sources; }\n"
            "    public int sourceSize() { return sources; }\n"
            "    public static InsetsState of(int sid, int n) { InsetsState s = new InsetsState(); s.fromSession = sid; s.sources = n; return s; }\n"
            "}\n"
        )
        (src / "android/view/WindowManager.java").write_text(
            "package android.view;\n"
            "import android.os.IBinder;\n"
            "public class WindowManager {\n"
            "    public static class LayoutParams {\n"
            "        public static final int TYPE_BASE_APPLICATION = 1;\n"
            "        public static final int TYPE_APPLICATION = 2;\n"
            "        public int type;\n"
            "        public IBinder token;\n"
            "    }\n"
            "}\n"
        )
        (src / "adapter/core/AdapterLog.java").write_text(
            "package adapter.core; public class AdapterLog { public static void w(String t, String m){} }\n"
        )
        m_sid_tok = extract_method(texts[WSA_JAVA], "    public int sessionIdForToken(IBinder token)")
        m_active = extract_method(texts[WSA_JAVA], "    public int activeMainSessionId()")
        m_get_insets = extract_method(texts[WMA_JAVA], "    public void getWindowInsets(int displayId, IBinder token, InsetsState outInsetsState)").replace("@Override", "")
        (src / "adapter/window/WindowSessionAdapter.java").write_text(
            "package adapter.window;\n"
            "import android.os.IBinder;\n"
            "import android.view.InsetsState;\n"
            "import android.view.WindowManager;\n"
            "import java.util.*;\n"
            "public class WindowSessionAdapter {\n"
            "    static final class WindowSessionRecord { int sessionId; WindowManager.LayoutParams lastAttrs; }\n"
            "    private static WindowSessionAdapter sInst;\n"
            "    static void setFixtureInstance(WindowSessionAdapter w) { sInst = w; }\n"
            "    public static WindowSessionAdapter getInstance() { return sInst; }\n"
            "    private final Map<IBinder, WindowSessionRecord> mByWindow = new LinkedHashMap<>();\n"
            "    void addFixtureWindow(IBinder win, int sid, int type, IBinder tok) {\n"
            "        WindowSessionRecord r = new WindowSessionRecord();\n"
            "        r.sessionId = sid;\n"
            "        r.lastAttrs = new WindowManager.LayoutParams();\n"
            "        r.lastAttrs.type = type;\n"
            "        r.lastAttrs.token = tok;\n"
            "        mByWindow.put(win, r);\n"
            "    }\n"
            "    private static boolean isMainAppWindow(int t) { return t == WindowManager.LayoutParams.TYPE_BASE_APPLICATION; }\n"
            "    public InsetsState buildBarInsetsState(int sid, String who) { return InsetsState.of(sid, 2); }\n"
            + m_sid_tok + m_active +
            "}\n"
        )
        (src / "adapter/window/WindowManagerAdapter.java").write_text(
            "package adapter.window;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.IBinder;\n"
            "import android.os.RemoteException;\n"
            "import android.view.Display;\n"
            "import android.view.InsetsState;\n"
            "public class WindowManagerAdapter {\n"
            "    private static final String TAG = \"WM\";\n"
            "    private void logBridged(String m, String d) {}\n"
            + m_get_insets +
            "}\n"
        )
        (src / "adapter/window/R5tInsetsTest.java").write_text(JAVA_INSETS_TEST)

        cls = td / "classes"
        jfiles = [str(p) for p in sorted(src.rglob("*.java"))]
        jc = subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(cls), *jfiles],
                            capture_output=True, text=True, timeout=60)
        if jc.returncode != 0:
            fails.append("javac:" + jc.stderr[-600:])
            return fails

        for main_cls in ("adapter.packagemanager.R5tAppPermsTest", "adapter.window.R5tInsetsTest"):
            jr = subprocess.run([str(jdk / "java"), "-cp", str(cls), main_cls],
                                capture_output=True, text=True, timeout=60)
            if jr.returncode != 0:
                fails.append(f"{main_cls}:" + (jr.stderr or jr.stdout).strip())
    return fails


MUTATIONS = (
    (
        "M1-mesa-skip-restore",
        GUARD_H,
        "    if (after != NULL && !glue_mesa_is_ohos_clobber_dir(after)) {\n        return 0;\n    }",
        "    if (after != NULL) {\n        return 0;\n    }",
    ),
    (
        "M2-mesa-overwrite-0",
        GUARD_H,
        '    if (ops->setenv_fn(GLUE_MESA_SHADER_CACHE_ENV, saved->dir, 1) == 0) {',
        '    if (ops->setenv_fn(GLUE_MESA_SHADER_CACHE_ENV, saved->dir, 0) == 0) {',
    ),
    (
        "M3-mesa-allow-traversal",
        GUARD_H,
        "    if (glue_mesa_has_parent_traversal(val)) {\n        return 0;\n    }",
        "    if (0 && glue_mesa_has_parent_traversal(val)) {\n        return 0;\n    }",
    ),
    (
        "M4-mesa-always-restore-mali",
        GUARD_H,
        "    if (after != NULL && !glue_mesa_is_ohos_clobber_dir(after)) {\n        return 0;\n    }",
        "    (void)after;",
    ),
    (
        "M5-mesa-drop-platform-display-guard",
        GLUE_DISP,
        "        EGLDisplay dpy = ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(\n"
        "                (EGLNativeDisplayType)native_display);\n"
        "        (void)glue_mesa_cache_restore(&cache_saved, glue_mesa_cache_log);",
        "        EGLDisplay dpy = ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(\n"
        "                (EGLNativeDisplayType)native_display);",
    ),
    (
        "M6-perm-allow-evil-google-definer",
        POLICY_JAVA,
        "        if (googleScoped) {\n"
        "            for (String g : GOOGLE_AUTHORITATIVE_DEFINERS) {\n"
        "                definers.add(g);\n"
        "            }\n"
        "        } else {",
        "        if (false && googleScoped) {\n"
        "            for (String g : GOOGLE_AUTHORITATIVE_DEFINERS) {\n"
        "                definers.add(g);\n"
        "            }\n"
        "        } else {",
    ),
    (
        "M7-perm-allow-empty-framework",
        POLICY_JAVA,
        "        if (fw == null || fw.isEmpty() || fw.containsKey(permission)) {",
        "        if (fw != null && fw.containsKey(permission)) {",
    ),
    (
        "M8-perm-skip-reserved-ns",
        POLICY_JAVA,
        "        if (host.hasOhCounterpart(permission) || isReservedFrameworkNamespace(permission)) {",
        "        if (host.hasOhCounterpart(permission)) {",
    ),
    (
        "M9-perm-grant-dangerous",
        POLICY_JAVA,
        "            if (base == PROTECTION_SIGNATURE || base == PROTECTION_SIGNATURE_OR_SYSTEM) {",
        "            if (base == PROTECTION_SIGNATURE || base == PROTECTION_SIGNATURE_OR_SYSTEM || base == 1) {",
    ),
    (
        "M10-perm-skip-sig-match",
        POLICY_JAVA,
        "            if (!targetPackage.equals(definer) && !host.signaturesMatch(targetPackage, definer)) {",
        "            if (false && !targetPackage.equals(definer) && !host.signaturesMatch(targetPackage, definer)) {",
    ),
    (
        "M11-perm-skip-requested-check",
        POLICY_JAVA,
        "        if (!requests(targetPackage, permission)) {\n            return false;\n        }",
        "        if (false && !requests(targetPackage, permission)) {\n            return false;\n        }",
    ),
    (
        "M12-perm-merge-last-wins",
        POLICY_JAVA,
        "        if (nextRank > prevRank) {\n            out.put(name, protectionLevel);\n        }",
        "        out.put(name, protectionLevel);",
    ),
    (
        "M13-resolver-include-tree",
        APR_JAVA,
        "            if (p != null && !p.tree && p.info != null && p.info.name != null && !p.info.name.isEmpty()) {",
        "            if (p != null && p.info != null && p.info.name != null && !p.info.name.isEmpty()) {",
    ),
    (
        "M14-pma-drop-hook",
        PMA_JAVA,
        "        if (appDefinedPermissionGrantedFor(permName, pkgName)) {\n"
        "            logBridged(\"checkPermission\", permName + \" for \" + pkgName\n"
        "                    + \" -> GRANTED (app-defined install-time permission)\");\n"
        "            return android.content.pm.PackageManager.PERMISSION_GRANTED;\n"
        "        }\n"
        "        logBridged(\"checkPermission\", permName + \" for \" + pkgName);\n"
        "        String[] ohPerms = PermissionMapper.mapToOHAll(permName);\n"
        "        if (ohPerms == null || ohPerms.length == 0) {\n"
        "            return android.content.pm.PackageManager.PERMISSION_DENIED;\n"
        "        }\n"
        "        return checkMappedOhPermissions(permName, pkgName, ohPerms, -1);",
        "        logBridged(\"checkPermission\", permName + \" for \" + pkgName);\n"
        "        String[] ohPerms = PermissionMapper.mapToOHAll(permName);\n"
        "        if (ohPerms == null || ohPerms.length == 0) {\n"
        "            return android.content.pm.PackageManager.PERMISSION_DENIED;\n"
        "        }\n"
        "        return checkMappedOhPermissions(permName, pkgName, ohPerms, -1);",
    ),
    (
        "M15-insets-fallback-for-unknown-nonnull",
        WMA_JAVA,
        "            if (token != null) {\n"
        "                sessionId = wsa.sessionIdForToken(token);\n"
        "            } else if (displayId == Display.DEFAULT_DISPLAY) {\n"
        "                sessionId = wsa.activeMainSessionId();\n"
        "            }",
        "            sessionId = wsa.sessionIdForToken(token);\n"
        "            if (sessionId < 0 && displayId == Display.DEFAULT_DISPLAY) {\n"
        "                sessionId = wsa.activeMainSessionId();\n"
        "            }",
    ),
    (
        "M16-insets-ignore-display-id",
        WMA_JAVA,
        "            } else if (displayId == Display.DEFAULT_DISPLAY) {",
        "            } else {",
    ),
    (
        "M17-insets-first-instead-of-main",
        WSA_JAVA,
        "            if (a != null && isMainAppWindow(a.type)) return r.sessionId;",
        "            if (a != null) return r.sessionId;",
    ),
)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest-mutations", action="store_true")
    opts = ap.parse_args()

    cc, san = pick_cc()
    jdk = hostreq.jdk_bin(__file__)
    print(f"HOST {platform.node()} cc={cc} san={bool(san)} jdk={jdk}", flush=True)

    files = (GUARD_H, GLUE_DISP, POLICY_JAVA, APR_JAVA, PMA_JAVA, WSA_JAVA, WMA_JAVA)
    texts = {f: (ROOT / f).read_text() for f in files}
    fails = run_all(cc, san, jdk, texts)
    if fails:
        for f in fails:
            print("FAIL", f)
        return 1
    print("PASS r5t-baseline (C11 ASan/UBSan + AppDefinedPermissionPolicy + WindowInsets)", flush=True)

    if opts.selftest_mutations:
        killed = 0
        for label, rel, old, new in MUTATIONS:
            if texts[rel].count(old) != 1:
                print(f"MUTATION BADPAT {label} count={texts[rel].count(old)}")
                continue
            mut = dict(texts)
            mut[rel] = texts[rel].replace(old, new, 1)
            mf = run_all(cc, san, jdk, mut)
            if mf:
                killed += 1
                print(f"MUTATION KILLED   {label}  <- {mf[0].splitlines()[0][:100]}")
            else:
                print(f"MUTATION SURVIVED {label}")
        print(f"MUTANTS {killed}/{len(MUTATIONS)} KILLED")
        if killed != len(MUTATIONS):
            return 1

    print("host_r5t_mesa_cache_guard_app_perms_insets_test: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
